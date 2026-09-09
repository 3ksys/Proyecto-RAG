"""E2E integration tests for POST /validate/test-case endpoint (F6 — real pipeline).

Spec: test-case-validation (all requirements)
Design: §7 (composition root wiring, RLS, auth, WRITE action)
Tasks: F6 — test_validate_endpoint.py (NEW)

STRICT TDD: these tests were written FIRST (RED) before validate.py was wired (GREEN).

Infrastructure:
  - Postgres: pgvector/pgvector:pg16 + alembic upgrade head + mobeats_app role (RLS)
  - Real RS256 JWT via make_jwt_token + fake_jwks (conftest B2, no real Keycloak)
  - Fake LLM: adapter que hereda de LLMPort; para intent validate, generate_tool devuelve el resultado del validator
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

import uuid
from collections.abc import Callable, Iterator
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

from mobeats_kb.ports.llm_port import LLMPort
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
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

_ISSUER = "https://idp.test/realms/mobeats"
_AUDIENCE = "mobeats-backend"
_GOOGLE_WORKSPACE_HD = "mobeats.io"  # identity-authz-and-areas §5
_JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"

_ORG_A = str(uuid.uuid4())
_ORG_B = str(uuid.uuid4())

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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
        sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": proj_id, "org": org_id, "n": f"Project of {org_name}"},
    )
    await conn.execute(
        sa.text(
            "INSERT INTO sources (id, org_id, collection_id, name, source_type) "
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
            "(id, org_id, collection_id, source_id, text, source_type, source_url, "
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


class _FakeLLMValidate(LLMPort):
    """LLMPort fake para los tests de validate (hereda: generate_with_usage viene del puerto).

    generate_tool() call 1 (query_analyzer): returns {"intent": "validate", "filters": {}}
    generate_tool() call 2 (validator node): returns is_valid=True, issues=[], suggestions=[]
    """

    def __init__(self) -> None:
        self._call_count = 0

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        return "Validation answer."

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
    """Build a real OIDCAuthAdapter with test OIDC settings.

    identity-authz-and-areas §5: no more blacklist wiring (fakeredis import
    dropped along with it) — revocation is Postgres-side now.
    """
    from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter

    return OIDCAuthAdapter(
        issuer=_ISSUER,
        audience=_AUDIENCE,
        jwks_uri=_JWKS_URI,
        google_workspace_hds=(_GOOGLE_WORKSPACE_HD,),
    )


def _mint_token(
    make_jwt: Callable[..., str],
    org_id: str,
    project_id: str,
    role: str = "org_admin",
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
        "iat": int(_time.time()),
        "email_verified": True,
        "hd": _GOOGLE_WORKSPACE_HD,
    }
    return make_jwt(claims)


# ---------------------------------------------------------------------------
# Module-scoped Postgres testcontainer
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container_validate() -> Iterator[PostgresEndpoint]:
    """Provide Postgres and run alembic upgrade head.

    Postgres comes from a testcontainer locally, or from ``KB_TEST_POSTGRES_HOST``
    when CI provides one (the K8s-executor runner has no Docker daemon).
    """
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_engine_url_validate(pg_container_validate: PostgresEndpoint) -> str:
    return pg_container_validate.owner_url()


@pytest.fixture(scope="module")
def app_engine_url_validate(pg_container_validate: PostgresEndpoint) -> str:
    return pg_container_validate.async_url(_APP_USER, _APP_PASSWORD)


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
        get_identity_resolver,
        get_llm_adapter,
        get_search_adapter,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from tests.conftest import make_legacy_token_identity_override

    llm = fake_llm or _FakeLLMValidate()
    emb = fake_embedding or _FakeEmbeddingValidate()
    search = fake_search or _FakeSearchValidate()

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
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
            json={"collection_id": str(uuid.uuid4()), "test_case": {"steps": []}},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")


def test_validate_endpoint_returns_403_for_member_with_write_capability(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_validate: dict[str, Any],
    app_engine_url_validate: str,
) -> None:
    """Un Miembro CON capacidad de escritura → POST /validate/test-case → 403.

    EL NEGATIVO DISCRIMINANTE, Y POR QUE NO ALCANZA UN ``viewer``
    -------------------------------------------------------------
    El endpoint exige el sujeto Admin (``require_admin_subject()``), no un
    permiso nombrado: ninguno de los 11 ``permission_key`` del requerimiento
    nombra la validacion de casos de prueba. Ver
    ``RbacService.authorize_admin_subject``.

    Este test estaba escrito con ``role="viewer"`` y su nombre afirmaba el eje
    de roles (*"Viewer role has READ only ... (WRITE) → 403"*), que se retiro
    entero del contrato de identidad. Peor que estar desactualizado: **no podia
    fallar**. Un ``viewer`` es rechazado por el gate viejo (no tenia
    ``Action.WRITE``) Y por el nuevo (no es Admin), asi que su 403 seguia verde
    bajo los dos modelos y no distinguia uno del otro.

    ``project_manager`` es el sujeto que SI discrimina: la traduccion legacy de
    ``tests/conftest.py::_legacy_access_profile`` lo mapea a un Miembro con los
    5 permisos de plataforma y ``is_admin=False``. Ese sujeto **pasaba** el gate
    viejo y **no pasa** el nuevo. Evidencia de mutacion: con el gate cambiado a
    ``require("gestionar_fuentes_propias")`` este test se pone ROJO (403 → 200).
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_validate["proj_a"]
    # `project_manager`, NO `viewer`: ver el docstring. El rol viaja en el token
    # pero NO autoriza — lo que autoriza es el `AccessProfile` al que
    # `_legacy_access_profile` lo traduce (Miembro + 5 permisos de plataforma).
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="project_manager")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={"collection_id": proj_a, "test_case": {"steps": []}},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 403, (
        f"Expected 403: un Miembro con capacidad de escritura no alcanza el "
        f"sujeto Admin que exige /validate/test-case. "
        f"Got {resp.status_code}: {resp.text}"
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
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="org_admin")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={"collection_id": proj_a, "test_case": "not a dict — should be 422"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 422, (
        f"Expected 422 (string test_case fails Pydantic dict validation), "
        f"got {resp.status_code}: {resp.text}"
    )


def test_validate_endpoint_returns_200_for_admin_subject(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_validate: dict[str, Any],
    app_engine_url_validate: str,
) -> None:
    """Sujeto ADMIN → POST /validate/test-case → 200 con is_valid, issues, status=ok.

    El docstring anterior decia *"with analyst (WRITE) JWT"* y era falso en las
    dos mitades: el token que este test mintea es ``role="org_admin"`` (no
    ``analyst``), y lo que lo deja pasar es el sujeto Admin al que ese rol se
    traduce, no un ``Action.WRITE`` que ya no existe.
    """
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    auth_adapter = _build_real_auth_adapter()
    proj_a = seeded_validate["proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="org_admin")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={
                "collection_id": proj_a,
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
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="org_admin")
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
                json={"collection_id": proj_a, "test_case": {"title": "GUC order test"}},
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
    token = _mint_token(make_jwt_token, _ORG_A, proj_a, role="org_admin")
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_validate, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/validate/test-case",
            json={"collection_id": proj_a, "test_case": {"title": "RLS test"}},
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
