"""E2E integration tests for POST /validate/test-case endpoint (F6 — real pipeline).

Spec: test-case-validation (all requirements)
Design: §7 (composition root wiring, RLS, auth, WRITE action)
Tasks: F6 — test_validate_endpoint.py (NEW)

STRICT TDD: these tests were written FIRST (RED) before validate.py was wired (GREEN).

Infrastructure:
  - Postgres: pgvector/pgvector:pg16 + alembic upgrade head + mobeats_app role (RLS)
  - Real RS256 JWT via make_jwt_token + fake_jwks (conftest B2, no real Keycloak)
  - Fake LLM: duck-typed adapter; for validate intent, generate_tool returns validator result
  - Fake Embedding: returns fixed 1024-dim zero vector
  - Fake Search: always returns empty lexical results

Action: WRITE — viewers (READ only) get 403.

RLS enforcement:
  Same invariant as /query: set_tenant_guc BEFORE semantic_search.
  org-A JWT → org-B chunks not returned.

TESTCONTAINERS_RYUK_DISABLED=true (Docker Desktop Windows gotcha).

Run command (verify phase — do NOT run manually with other containers):
    TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_validate_endpoint.py -v -o addopts=""
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.httpx_mock(assert_all_responses_were_requested=False),
]

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105

_BACKEND_DIR = Path(__file__).resolve().parents[2]

_ISSUER = "https://idp.test/realms/mobeats"
_AUDIENCE = "mobeats-backend"
_JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"

_ORG_A = str(uuid.uuid4())
_ORG_B = str(uuid.uuid4())

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    last: Exception | None = None
    for _ in range(attempts):
        engine = create_async_engine(url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001
            last = exc
            await asyncio.sleep(delay)
        finally:
            await engine.dispose()
    raise RuntimeError(f"Postgres not connectable after {attempts} attempts: {last}")


def _unit_vector(dim: int, hot_index: int) -> list[float]:
    v = [0.0] * dim
    v[hot_index] = 1.0
    return v


def _format_pgvector(values: list[float]) -> str:
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


async def _insert_base_data(
    conn: AsyncConnection,
    org_id: str,
    org_name: str,
) -> tuple[str, str, str]:
    proj_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"),
        {"o": org_id},
    )
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": org_name},
    )
    await conn.execute(
        sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": proj_id, "org": org_id, "n": f"Project of {org_name}"},
    )
    await conn.execute(
        sa.text(
            "INSERT INTO sources (id, org_id, project_id, name, source_type) "
            "VALUES (:id, :org, :proj, :name, 'manual')"
        ),
        {"id": source_id, "org": org_id, "proj": proj_id, "name": f"Source of {org_name}"},
    )
    return org_id, proj_id, source_id


async def _insert_chunk(
    conn: AsyncConnection,
    *,
    chunk_id: str,
    org_id: str,
    project_id: str,
    source_id: str,
    text: str,
    source_url: str,
    chunk_index: int,
    embedding: list[float],
) -> None:
    embedding_literal = _format_pgvector(embedding)
    await conn.execute(
        sa.text(
            "INSERT INTO chunks "
            "(id, org_id, project_id, source_id, text, source_type, source_url, "
            "chunk_index, language, version, embedding) "
            "VALUES (:id, :org, :proj, :src, :text, 'manual', :url, "
            ":cidx, 'en', 1, CAST(:emb AS vector))"
        ),
        {
            "id": chunk_id,
            "org": org_id,
            "proj": project_id,
            "src": source_id,
            "text": text,
            "url": source_url,
            "cidx": chunk_index,
            "emb": embedding_literal,
        },
    )


# ---------------------------------------------------------------------------
# Fake adapters
# ---------------------------------------------------------------------------


class _FakeLLMValidate:
    """LLMPort fake for validate endpoint tests.

    generate_tool() call 1 (query_analyzer): returns {"intent": "validate", "filters": {}}
    generate_tool() call 2 (validator node): returns is_valid=True, issues=[], suggestions=[]
    """

    def __init__(self) -> None:
        self._call_count = 0

    async def generate(self, system: str, messages: list[dict[str, str]], **kwargs: Any) -> str:
        return "Validation answer."

    async def generate_with_usage(
        self, system: str, messages: list[dict[str, str]], **kwargs: Any
    ) -> Any:
        # The generator node (B8-usage) calls THIS, not generate(). Delegate and wrap
        # in LLMResult with no usage metadata, same as LLMPort's default.
        # NOTE: deliberately does NOT touch _call_count — that counter sequences the
        # generate_tool() calls (query_analyzer then validator) and must stay untouched.
        from mobeats_kb.ports.llm_port import LLMResult

        return LLMResult(text=await self.generate(system, messages))

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        self._call_count += 1
        if self._call_count == 1:
            # query_analyzer call
            return {"intent": "validate", "filters": {}}
        # validator node call
        return {
            "is_valid": True,
            "issues": [],
            "suggestions": ["All steps look good."],
            "confidence": 0.8,
        }

    async def stream(self, system: str, messages: list[dict[str, str]], **kwargs: Any):
        yield "Validation answer."


class _FakeEmbeddingValidate:
    async def embed(self, text: str, model: str = "bge-m3") -> Any:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return Embedding(values=tuple(_unit_vector(1024, 0)), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Any]:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return [Embedding(values=tuple(_unit_vector(1024, 0)), model=model) for _ in texts]


class _FakeSearchValidate:
    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        pass

    async def delete(self, index_name: str, doc_id: str) -> None:
        pass

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        return 0

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return []


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------


def _build_real_auth_adapter() -> Any:
    from fakeredis import aioredis as fake_aioredis

    from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
    from mobeats_kb.infrastructure.adapters.auth.valkey_blacklist_adapter import (
        ValkeyBlacklistAdapter,
    )

    fake_redis = fake_aioredis.FakeRedis(decode_responses=True)
    blacklist = ValkeyBlacklistAdapter(redis=fake_redis)
    return OIDCAuthAdapter(
        issuer=_ISSUER,
        audience=_AUDIENCE,
        jwks_uri=_JWKS_URI,
        blacklist=blacklist,
    )


def _mint_token(
    make_jwt: Callable[..., str],
    org_id: str,
    project_id: str,
    role: str = "analyst",
) -> str:
    import time as _time

    claims = {
        "sub": "user-validate-e2e",
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "org_id": org_id,
        "project_ids": [project_id],
        "roles_json": f'{{"{project_id}": "{role}"}}',
        "jti": f"jti-validate-{uuid.uuid4()}",
        "exp": int(_time.time()) + 3600,
    }
    return make_jwt(claims)


# ---------------------------------------------------------------------------
# Module-scoped Postgres testcontainer
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container_validate() -> Iterator[tuple[str, int]]:
    """Start a real pgvector Postgres container, run alembic upgrade head."""
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        container = (
            DockerContainer(_PG_IMAGE)
            .with_exposed_ports(5432)
            .with_env("POSTGRES_USER", _OWNER_USER)
            .with_env("POSTGRES_PASSWORD", _OWNER_PASSWORD)
            .with_env("POSTGRES_DB", _DB_NAME)
        )
        container.start()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    try:
        from testcontainers.core.waiting_utils import wait_for_logs

        wait_for_logs(
            container,
            r"database system is ready to accept connections",
            timeout=60,
        )
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(5432))

        owner_url = _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)
        asyncio.run(_connect_with_retry(owner_url))

        env = {**os.environ, "DATABASE_URL": owner_url}
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(_BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            pytest.fail(
                f"alembic upgrade head failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
            )

        yield host, port
    finally:
        container.stop()


@pytest.fixture(scope="module")
def owner_engine_url_validate(pg_container_validate: tuple[str, int]) -> str:
    host, port = pg_container_validate
    return _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)


@pytest.fixture(scope="module")
def app_engine_url_validate(pg_container_validate: tuple[str, int]) -> str:
    host, port = pg_container_validate
    return _async_url(host, port, _APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
async def seeded_validate(owner_engine_url_validate: str) -> dict[str, Any]:
    """Seed org-A and org-B with chunks for validate RLS tests."""
    engine = create_async_engine(owner_engine_url_validate, poolclass=sa.pool.NullPool)
    ids: dict[str, Any] = {}

    async with engine.begin() as conn:
        _, proj_a, source_a = await _insert_base_data(conn, _ORG_A, "Org A (validate E2E)")
        ids.update({"org_a": _ORG_A, "proj_a": proj_a, "source_a": source_a})

        chunk_a_id = str(uuid.uuid4())
        await _insert_chunk(
            conn,
            chunk_id=chunk_a_id,
            org_id=_ORG_A,
            project_id=proj_a,
            source_id=source_a,
            text="Org A test case reference knowledge.",
            source_url=f"https://example.com/org-a/{source_a}/ref.pdf",
            chunk_index=0,
            embedding=_unit_vector(1024, 0),
        )
        ids["source_url_a"] = f"https://example.com/org-a/{source_a}/ref.pdf"

    async with engine.begin() as conn:
        _, proj_b, source_b = await _insert_base_data(conn, _ORG_B, "Org B (validate E2E)")
        ids.update({"org_b": _ORG_B, "proj_b": proj_b, "source_b": source_b})

        chunk_b_id = str(uuid.uuid4())
        await _insert_chunk(
            conn,
            chunk_id=chunk_b_id,
            org_id=_ORG_B,
            project_id=proj_b,
            source_id=source_b,
            text="Org B reference — must NOT be visible to org A.",
            source_url=f"https://example.com/org-b/{source_b}/ref.pdf",
            chunk_index=0,
            embedding=_unit_vector(1024, 1),
        )
        ids["source_url_b"] = f"https://example.com/org-b/{source_b}/ref.pdf"

    await engine.dispose()
    return ids


# ---------------------------------------------------------------------------
# Shared test client helper
# ---------------------------------------------------------------------------


def _make_test_client(
    *,
    auth_adapter: Any,
    app_sm: async_sessionmaker[AsyncSession],
    fake_llm: Any | None = None,
    fake_embedding: Any | None = None,
    fake_search: Any | None = None,
) -> TestClient:
    from mobeats_kb.api.dependencies import (
        get_auth_port,
        get_embedding_adapter,
        get_fast_llm_adapter,
        get_llm_adapter,
        get_search_adapter,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

    llm = fake_llm or _FakeLLMValidate()
    emb = fake_embedding or _FakeEmbeddingValidate()
    search = fake_search or _FakeSearchValidate()

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_sessionmaker] = lambda: app_sm
    app.dependency_overrides[get_llm_adapter] = lambda: llm
    app.dependency_overrides[get_fast_llm_adapter] = lambda: llm
    app.dependency_overrides[get_embedding_adapter] = lambda: emb
    app.dependency_overrides[get_search_adapter] = lambda: search
    return TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_validate_endpoint_returns_401_without_jwt(
    fake_jwks: dict[str, Any],
    app_engine_url_validate: str,
) -> None:
    """POST /validate/test-case without Authorization → 401 problem+json."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={"project_id": str(uuid.uuid4()), "test_case": {"steps": []}},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")


def test_validate_endpoint_returns_403_for_viewer_role(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_validate: dict[str, Any],
    app_engine_url_validate: str,
) -> None:
    """Viewer role has READ only — POST /validate/test-case (WRITE) → 403."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_validate["proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="viewer")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={"project_id": proj_a, "test_case": {"steps": []}},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 403, (
        f"Expected 403 for viewer (WRITE required for validate), got {resp.status_code}: {resp.text}"
    )
    assert "application/problem+json" in resp.headers.get("content-type", "")


def test_validate_endpoint_returns_422_for_non_dict_test_case(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_validate: dict[str, Any],
    app_engine_url_validate: str,
) -> None:
    """test_case as a string (not dict) → 422 from Pydantic validation.

    ValidateRequest.test_case is dict[str, Any]. A string body fails Pydantic validation
    and yields 422 Unprocessable Entity before the handler runs (fail-closed).
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_validate["proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="analyst")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={"project_id": proj_a, "test_case": "not a dict — should be 422"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 422, (
        f"Expected 422 (string test_case fails Pydantic dict validation), "
        f"got {resp.status_code}: {resp.text}"
    )


def test_validate_endpoint_returns_200_with_valid_result(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_validate: dict[str, Any],
    app_engine_url_validate: str,
) -> None:
    """POST /validate/test-case with analyst (WRITE) JWT → 200 with is_valid, issues, status=ok."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_validate["proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="analyst")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={
                "project_id": proj_a,
                "test_case": {"title": "Login test", "steps": ["Open browser"]},
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["status"] == "ok", f"Expected status='ok', got: {body.get('status')}"
    assert "is_valid" in body, f"Expected 'is_valid' field, got: {body}"
    assert "issues" in body, f"Expected 'issues' field, got: {body}"
    assert isinstance(body["issues"], list), f"Expected issues to be a list, got: {body['issues']}"


def test_validate_endpoint_calls_set_tenant_guc_before_use_case(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_validate: dict[str, Any],
    app_engine_url_validate: str,
) -> None:
    """Security invariant: set_tenant_guc MUST be called before the use case runs.

    We patch set_tenant_guc and PgVectorRetrievalAdapter.semantic_search to record
    call order. GUC must be set BEFORE semantic_search.
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_validate["proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="analyst")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    call_order: list[str] = []

    async def spy_set_tenant_guc(conn: Any, claims: Any) -> None:
        call_order.append("set_tenant_guc")
        from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import (
            set_tenant_guc as real_guc,
        )

        await real_guc(conn, claims)

    async def spy_semantic_search(
        self: Any, query_vector: Any, project_id: str, top_k: int = 10
    ) -> list:  # type: ignore[return]
        call_order.append("semantic_search")
        return []

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        with (
            patch(
                "mobeats_kb.api.routers.validate.set_tenant_guc",
                side_effect=spy_set_tenant_guc,
            ),
            patch(
                "mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter.PgVectorRetrievalAdapter.semantic_search",
                new=spy_semantic_search,
            ),
        ):
            resp = client.post(
                "/validate/test-case",
                json={"project_id": proj_a, "test_case": {"title": "GUC order test"}},
                headers={"Authorization": f"Bearer {token}"},
            )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert "set_tenant_guc" in call_order, "set_tenant_guc was never called"
    assert "semantic_search" in call_order, "semantic_search was never called"
    guc_idx = call_order.index("set_tenant_guc")
    search_idx = call_order.index("semantic_search")
    assert guc_idx < search_idx, (
        f"set_tenant_guc (idx={guc_idx}) MUST be before semantic_search (idx={search_idx}). "
        f"Order: {call_order}"
    )


def test_validate_endpoint_rls_org_a_cannot_see_org_b_chunks(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_validate: dict[str, Any],
    app_engine_url_validate: str,
) -> None:
    """RLS: org-A JWT → /validate → answer context must not include org-B chunks.

    We use the same RLS pattern as test_rls_org_a_cannot_see_org_b_chunks_via_http_path
    in test_query_endpoint.py: org-A and org-B chunks are seeded with different embeddings;
    the fake embedding returns org-A's vector; RLS ensures org-B rows are invisible.

    For validate, we check the response does not contain org-B's source_url anywhere.
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_validate["proj_a"]
    source_url_b = seeded_validate["source_url_b"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="analyst")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={"project_id": proj_a, "test_case": {"title": "RLS test"}},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    # The response body should not reference org-B's source_url anywhere
    response_text = resp.text
    assert source_url_b not in response_text, (
        f"RLS VIOLATION: org-B's source_url '{source_url_b}' appeared in the validate response "
        f"for an org-A request. Full response: {response_text}"
    )
