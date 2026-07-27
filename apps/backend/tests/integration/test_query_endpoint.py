"""E2E integration tests for POST /query endpoint (F6 — real RAG pipeline with testcontainers).

Spec: query-answering (all requirements)
Design: §7 (composition root wiring, RLS, auth)
Tasks: F6 — test_query_endpoint.py (NEW)

STRICT TDD: these tests were written FIRST (RED) before query.py was wired (GREEN).

Infrastructure:
  - Postgres: pgvector/pgvector:pg16 + alembic upgrade head + mobeats_app role (RLS)
  - OpenSearch: opensearch_container fixture from conftest.py (module-scoped)
  - Real RS256 JWT via make_jwt_token + fake_jwks (conftest B2, no real Keycloak)
  - Fake LLM: duck-typed _FakeLLM that returns fixed tool/generate results
  - Fake Embedding: returns fixed 1024-dim zero vector
  - Real OpenSearch adapter (testcontainer) for lexical_search (returns empty — no indexed docs)
  - Real Postgres sessionmaker (testcontainer) for PgVectorRetrievalAdapter

Patterns reused:
  - Container startup: mirrors test_pgvector_retrieval.py (wait_for_logs + _connect_with_retry)
  - JWT minting + dependency_overrides: mirrors test_b3_e2e.py
  - Org/project/source/chunk seeding: mirrors test_pgvector_retrieval.py _insert_base_data/_insert_chunk

RLS enforcement:
  The router calls set_tenant_guc(conn, claims) BEFORE PgVectorRetrievalAdapter.semantic_search.
  Without the GUC, Postgres returns 0 rows (fail-closed). The E2E tests verify this by:
  1. Seeding org-A and org-B chunks in separate transactions.
  2. Using an org-A JWT → sources should only contain org-A's source_url (not org-B's).

TESTCONTAINERS_RYUK_DISABLED=true (Docker Desktop Windows gotcha).

Run command (verify phase — do NOT run manually with other containers):
    TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_query_endpoint.py -v -o addopts=""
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
_OWNER_PASSWORD = "postgres"  # noqa: S105 — throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 — throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/

# OIDC settings matching conftest B2 make_jwt_token / fake_jwks defaults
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
    """Poll until Postgres accepts asyncpg connections (bounded ~30 s)."""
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


def _format_pgvector(values: list[float]) -> str:
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


def _unit_vector(dim: int, hot_index: int) -> list[float]:
    v = [0.0] * dim
    v[hot_index] = 1.0
    return v


async def _insert_base_data(
    conn: AsyncConnection,
    org_id: str,
    org_name: str,
) -> tuple[str, str, str]:
    """Insert org, project, source. Returns (org_id, proj_id, source_id)."""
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
    """Insert a chunk row directly via owner connection (bypasses RLS)."""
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
# Fake adapters (LLM / Embedding / Search)
# ---------------------------------------------------------------------------


class _FakeLLM:
    """Duck-typed LLMPort for query endpoint E2E tests.

    generate_tool() -> always returns {"intent": "query", "filters": {}}.
    generate()      -> returns a fixed answer string.
    """

    async def generate(self, system: str, messages: list[dict[str, str]], **kwargs: Any) -> str:
        return "This is the answer from the fake LLM."

    async def generate_with_usage(
        self, system: str, messages: list[dict[str, str]], **kwargs: Any
    ) -> Any:
        # The generator node (B8-usage) calls THIS, not generate(). Delegate and wrap
        # in LLMResult with no usage metadata, same as LLMPort's default.
        from mobeats_kb.ports.llm_port import LLMResult

        return LLMResult(text=await self.generate(system, messages))

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        return {"intent": "query", "filters": {}}

    async def stream(self, system: str, messages: list[dict[str, str]], **kwargs: Any):
        yield "This is the answer from the fake LLM."


class _FakeEmbedding:
    """Duck-typed EmbeddingPort — always returns a fixed 1024-dim zero vector.

    For RLS tests we need the embedding to match seeded chunks' embedding.
    The seeded chunks use _unit_vector(1024, 0), so we use a vector close to that.
    For exact matching, use _unit_vector(1024, 0) = [1.0, 0.0, ...].
    """

    def __init__(self, vector: list[float] | None = None) -> None:
        self._vector = vector if vector is not None else _unit_vector(1024, 0)

    async def embed(self, text: str, model: str = "bge-m3") -> Any:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return Embedding(values=tuple(self._vector), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Any]:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return [Embedding(values=tuple(self._vector), model=model) for _ in texts]


class _FakeSearch:
    """Duck-typed SearchPort — always returns empty lexical results."""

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
# Auth helpers (reuse B3 E2E pattern)
# ---------------------------------------------------------------------------


def _build_real_auth_adapter() -> Any:
    """Build a real OIDCAuthAdapter using fakeredis + test OIDC settings."""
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
    """Mint a valid RS256 JWT for the given org/project/role."""
    import time as _time

    claims = {
        "sub": "user-query-e2e",
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "org_id": org_id,
        "project_ids": [project_id],
        "roles_json": f'{{"{project_id}": "{role}"}}',
        "jti": f"jti-query-{uuid.uuid4()}",
        "exp": int(_time.time()) + 3600,
    }
    return make_jwt(claims)


# ---------------------------------------------------------------------------
# Module-scoped Postgres testcontainer (shared across all tests)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container_query() -> Iterator[tuple[str, int]]:
    """Start a real pgvector Postgres container, run alembic upgrade head.

    Yields (host, port). Same pattern as test_pgvector_retrieval.py.
    """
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
def owner_engine_url_query(pg_container_query: tuple[str, int]) -> str:
    host, port = pg_container_query
    return _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)


@pytest.fixture(scope="module")
def app_engine_url_query(pg_container_query: tuple[str, int]) -> str:
    host, port = pg_container_query
    return _async_url(host, port, _APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
async def seeded_query(owner_engine_url_query: str) -> dict[str, Any]:
    """Seed org-A and org-B with orgs, projects, sources, and chunks.

    Org-A gets one chunk with embedding = unit_vector(1024, 0).
    Org-B gets one chunk with a DIFFERENT embedding = unit_vector(1024, 1).
    The fake embedding adapter returns unit_vector(1024, 0), so cosine similarity
    with org-A's chunk will be 1.0 and with org-B's chunk will be 0.0.
    """
    engine = create_async_engine(owner_engine_url_query, poolclass=sa.pool.NullPool)
    ids: dict[str, Any] = {}

    async with engine.begin() as conn:
        _, proj_a, source_a = await _insert_base_data(conn, _ORG_A, "Org A (query E2E)")
        ids.update({"org_a": _ORG_A, "proj_a": proj_a, "source_a": source_a})

        chunk_a_id = str(uuid.uuid4())
        await _insert_chunk(
            conn,
            chunk_id=chunk_a_id,
            org_id=_ORG_A,
            project_id=proj_a,
            source_id=source_a,
            text="Org A knowledge chunk about the knowledge base.",
            source_url=f"https://example.com/org-a/{source_a}/doc.pdf",
            chunk_index=0,
            embedding=_unit_vector(1024, 0),
        )
        ids["chunk_a_id"] = chunk_a_id
        ids["source_url_a"] = f"https://example.com/org-a/{source_a}/doc.pdf"

    async with engine.begin() as conn:
        _, proj_b, source_b = await _insert_base_data(conn, _ORG_B, "Org B (query E2E)")
        ids.update({"org_b": _ORG_B, "proj_b": proj_b, "source_b": source_b})

        chunk_b_id = str(uuid.uuid4())
        await _insert_chunk(
            conn,
            chunk_id=chunk_b_id,
            org_id=_ORG_B,
            project_id=proj_b,
            source_id=source_b,
            text="Org B knowledge chunk — must NOT be visible to org A.",
            source_url=f"https://example.com/org-b/{source_b}/doc.pdf",
            chunk_index=0,
            embedding=_unit_vector(1024, 1),  # different from org-A's hot index
        )
        ids["chunk_b_id"] = chunk_b_id
        ids["source_url_b"] = f"https://example.com/org-b/{source_b}/doc.pdf"

    await engine.dispose()
    return ids


# ---------------------------------------------------------------------------
# Shared app-level fixture
# ---------------------------------------------------------------------------


def _make_test_client(
    *,
    auth_adapter: Any,
    app_sm: async_sessionmaker[AsyncSession],
    fake_llm: _FakeLLM | None = None,
    fake_embedding: _FakeEmbedding | None = None,
    fake_search: _FakeSearch | None = None,
) -> TestClient:
    """Build a TestClient with all dependency overrides applied."""
    from mobeats_kb.api.dependencies import (
        get_auth_port,
        get_embedding_adapter,
        get_fast_llm_adapter,
        get_llm_adapter,
        get_search_adapter,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

    llm = fake_llm or _FakeLLM()
    emb = fake_embedding or _FakeEmbedding()
    search = fake_search or _FakeSearch()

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


def test_post_query_without_token_returns_401(
    fake_jwks: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """POST /query without Authorization header → 401 problem+json."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/query",
            json={"project_id": str(uuid.uuid4()), "question": "What?"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")


def test_post_query_does_not_return_not_implemented_stub(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """POST /query with valid JWT → response does NOT contain not_implemented_until_b5."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_query["proj_a"]
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )
    token = _mint_token(make_jwt_token, _ORG_A, proj_a)

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/query",
            json={"project_id": proj_a, "question": "What is in the knowledge base?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body.get("status") != "not_implemented_until_b5", (
        "The stub status MUST NOT appear in F6 — /query is now wired to the real pipeline"
    )
    assert body.get("status") == "ok", f"Expected status='ok', got: {body.get('status')}"


def test_post_query_with_analyst_jwt_returns_200_with_answer_sources_confidence(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """POST /query with analyst JWT → 200 with answer, sources, confidence fields."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_query["proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="analyst")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/query",
            json={"project_id": proj_a, "question": "What is in the knowledge base?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "answer" in body, f"Missing 'answer' field: {body}"
    assert "sources" in body, f"Missing 'sources' field: {body}"
    assert "confidence" in body, f"Missing 'confidence' field: {body}"
    assert body["status"] == "ok"


def test_post_query_with_viewer_role_returns_200(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """Viewer role has READ permission → POST /query → 200 (not 403)."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_query["proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="viewer")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/query",
            json={"project_id": proj_a, "question": "What?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, (
        f"Viewer with READ permission should be able to query. Got {resp.status_code}: {resp.text}"
    )


def test_rls_org_a_cannot_see_org_b_chunks_via_http_path(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """RLS: org-A JWT → /query → sources MUST NOT contain org-B's source_url.

    Seed: org-A chunks use unit_vector(1024, 0); org-B chunks use unit_vector(1024, 1).
    Fake embedding returns unit_vector(1024, 0) → cosine similarity 1.0 to org-A,
    but GUC is set to org-A → org-B chunks are invisible via RLS.
    Even if org-B embedding were "closer", RLS ensures 0 rows cross-tenant.
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_query["proj_a"]
    source_url_b = seeded_query["source_url_b"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a)
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/query",
            json={"project_id": proj_a, "question": "What is in the knowledge base?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    sources = body.get("sources", [])
    source_urls = [s.get("source_url", "") for s in sources if isinstance(s, dict)]
    assert source_url_b not in source_urls, (
        f"RLS VIOLATION: org-A's query returned org-B's source_url '{source_url_b}'. "
        f"Sources returned: {sources}"
    )


def test_rls_org_a_sees_own_chunks_correctly(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """RLS: org-A JWT → /query → confidence > 0, sources contain org-A's source_url.

    The fake embedding returns unit_vector(1024, 0) which matches org-A's chunk
    embedding exactly → cosine similarity = 1.0 → confidence > 0.
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_query["proj_a"]
    source_url_a = seeded_query["source_url_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a)
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/query",
            json={"project_id": proj_a, "question": "What is in the knowledge base?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    confidence = body.get("confidence")
    sources = body.get("sources", [])

    assert confidence is not None, "Expected confidence to be set (not None)"
    assert confidence > 0, (
        f"Expected confidence > 0 when org-A chunk matches the query embedding. Got: {confidence}"
    )
    source_urls = [s.get("source_url", "") for s in sources if isinstance(s, dict)]
    assert source_url_a in source_urls, (
        f"Expected org-A's source_url '{source_url_a}' in sources. Got: {source_urls}"
    )


def test_query_without_context_returns_no_info_declaration_and_zero_confidence(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """POST /query against a project with NO chunks → confidence=0.0, sources=[].

    We create a new project (no chunks seeded) and query it.
    The fake embedding returns unit_vector(1024, 0) but there are no chunks in
    the project → semantic_search returns [] → confidence=0.0.
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    # Use org_a but a DIFFERENT project ID that has no chunks
    # Create a standalone project with no chunks by using the seeded org but different proj_id
    # The token has access to proj_a but we query a totally empty project (proj_a has chunks,
    # so we use a separate org seeded with proj_b from seeded_query but token org_a)
    # Actually, simpler: use seeded proj_a but force a different project_id in the request body
    # that does not exist in the DB → 0 rows.
    nonexistent_proj = str(uuid.uuid4())
    token = _mint_token(make_jwt_token, _ORG_A, nonexistent_proj)
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/query",
            json={"project_id": nonexistent_proj, "question": "Anything?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body.get("sources") == [], (
        f"Expected empty sources when project has no chunks. Got: {body.get('sources')}"
    )
    assert body.get("confidence") == 0.0, (
        f"Expected confidence=0.0 when no chunks found. Got: {body.get('confidence')}"
    )


def test_set_tenant_guc_called_before_semantic_search(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """Security invariant: set_tenant_guc MUST be called before semantic_search.

    We patch set_tenant_guc and PgVectorRetrievalAdapter.semantic_search to record
    call order. The GUC must be set BEFORE semantic_search is ever called.
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_query["proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a)
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    call_order: list[str] = []

    async def spy_set_tenant_guc(conn: Any, claims: Any) -> None:
        call_order.append("set_tenant_guc")
        # Still call the real one to set the GUC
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
                "mobeats_kb.api.routers.query.set_tenant_guc",
                side_effect=spy_set_tenant_guc,
            ),
            patch(
                "mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter.PgVectorRetrievalAdapter.semantic_search",
                new=spy_semantic_search,
            ),
        ):
            resp = client.post(
                "/query",
                json={"project_id": proj_a, "question": "Order test?"},
                headers={"Authorization": f"Bearer {token}"},
            )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert "set_tenant_guc" in call_order, (
        "set_tenant_guc was never called — GUC not set before retrieval"
    )
    assert "semantic_search" in call_order, (
        "semantic_search was never called — retrieval node did not run"
    )
    guc_idx = call_order.index("set_tenant_guc")
    search_idx = call_order.index("semantic_search")
    assert guc_idx < search_idx, (
        f"set_tenant_guc (idx={guc_idx}) MUST be called BEFORE semantic_search (idx={search_idx}). "
        f"Call order: {call_order}"
    )
