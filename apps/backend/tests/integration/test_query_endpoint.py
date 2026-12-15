"""E2E integration tests for POST /query endpoint (F6 — real RAG pipeline with testcontainers).

Spec: query-answering (all requirements)
Design: §7 (composition root wiring, RLS, auth)
Tasks: F6 — test_query_endpoint.py (NEW)

STRICT TDD: these tests were written FIRST (RED) before query.py was wired (GREEN).

Infrastructure:
  - Postgres: pgvector/pgvector:pg16 + alembic upgrade head + mobeats_app role (RLS)
  - OpenSearch: NOT used. Every test injects ``_FakeSearch`` (lexical branch always
    empty), so the BM25 half and its collection filter are not exercised here; the real
    index is covered by test_access_matrix_retrieval.py and test_opensearch_adapter.py
  - Real RS256 JWT via make_jwt_token + fake_jwks (conftest B2, no real Keycloak)
  - Fake LLM: _FakeLLM (hereda de LLMPort) con resultados fijos de tool/generate
  - Fake Embedding: returns the fixed 1024-dim unit vector the seeded chunks carry
  - Fake search (``_FakeSearch``) for lexical_search: always returns []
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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 — throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 — throwaway test container credential

# OIDC settings matching conftest B2 make_jwt_token / fake_jwks defaults
_ISSUER = "https://idp.test/realms/mobeats"
_AUDIENCE = "mobeats-backend"
_GOOGLE_WORKSPACE_HD = "mobeats.io"  # identity-authz-and-areas §5
_JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"

_ORG_A = str(uuid.uuid4())
_ORG_B = str(uuid.uuid4())

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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


async def _insert_source_with_content_type(
    conn: AsyncConnection,
    *,
    org_id: str,
    org_name: str,
    content_type: str,
) -> tuple[str, str, str]:
    """Insert org, project, source WITH config->>'content_type' set.

    Mirrors _insert_base_data but sets `config` so the aggregate guard's format
    lookup (sources.config->>'content_type') resolves to a real value — needed
    to exercise the decline path over the HTTP endpoint (tabular-aggregation-guard,
    Phase 8 integration coverage).
    """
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
            "INSERT INTO sources (id, org_id, collection_id, name, source_type, config) "
            "VALUES (:id, :org, :proj, :name, 'manual', "
            "jsonb_build_object('content_type', CAST(:ct AS text)))"
        ),
        {
            "id": source_id,
            "org": org_id,
            "proj": proj_id,
            "name": f"Source of {org_name}",
            "ct": content_type,
        },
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
# Fake adapters (LLM / Embedding / Search)
# ---------------------------------------------------------------------------


class _FakeLLM(LLMPort):
    """LLMPort para los E2E del endpoint de query (hereda: generate_with_usage viene del puerto).

    generate_tool() -> always returns {"intent": "query", "filters": {}}.
    generate()      -> returns a fixed answer string.
    """

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        return "This is the answer from the fake LLM."

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        return {"intent": "query", "filters": {}}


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


class _AggregateFakeLLM(LLMPort):
    """LLMPort that always classifies intent='aggregate' — tabular-aggregation-guard.

    generate/generate_with_usage MUST NEVER be called on the decline path — the
    tests below assert that.
    """

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        raise AssertionError("generate() must not be called on the decline path")

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        return {"intent": "aggregate", "filters": {}}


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
        "iat": int(_time.time()),
        "email_verified": True,
        "hd": _GOOGLE_WORKSPACE_HD,
    }
    return make_jwt(claims)


# ---------------------------------------------------------------------------
# Module-scoped Postgres testcontainer (shared across all tests)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container_query() -> Iterator[PostgresEndpoint]:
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
def owner_engine_url_query(pg_container_query: PostgresEndpoint) -> str:
    return pg_container_query.owner_url()


@pytest.fixture(scope="module")
def app_engine_url_query(pg_container_query: PostgresEndpoint) -> str:
    return pg_container_query.async_url(_APP_USER, _APP_PASSWORD)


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

    # A REAL project row of org-A with NO chunks (#2b-1). Needed because
    # `/query` now INSERTs into `conversations`, whose
    # `FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)` requires
    # the project to EXIST — the same FK `sources` and `chunks` have carried since
    # `20260605_0001`. The no-context test used to stand in a random UUID for
    # "a project with no chunks"; that shortcut only worked while nothing wrote a
    # row referencing `projects`.
    async with engine.begin() as conn:
        empty_proj_a = str(uuid.uuid4())
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_A}
        )
        await conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": empty_proj_a, "org": _ORG_A, "n": "Org A project with no chunks"},
        )
        ids["empty_proj_a"] = empty_proj_a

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
        get_identity_resolver,
        get_llm_adapter,
        get_search_adapter,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from tests.conftest import make_legacy_token_identity_override

    llm = fake_llm or _FakeLLM()
    emb = fake_embedding or _FakeEmbedding()
    search = fake_search or _FakeSearch()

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
            json={"scope_kind": "general", "question": "What?"},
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
            json={"scope_kind": "general", "question": "What is in the knowledge base?"},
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
            json={"scope_kind": "general", "question": "What is in the knowledge base?"},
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


def test_post_query_with_read_only_subject_returns_200(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """A subject with NO write permission still queries: 200, not 403.

    Renombrado desde ``test_post_query_with_viewer_role_returns_200``. The
    original spec asked explicitly that it NOT be renamed; that instruction is
    superseded by the retirement of the ``Role`` enum -- "viewer" no longer names
    anything in this system, and the property the test pins is about a subject
    that can only READ.

    D3 is what this protects: ``/query`` writes its own turn and still demands no
    named write permission. Promoting it would leave a read-only subject unable
    to query at all.
    """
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
            json={"scope_kind": "general", "question": "What?"},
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
            json={"scope_kind": "general", "question": "What is in the knowledge base?"},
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
            json={"scope_kind": "general", "question": "What is in the knowledge base?"},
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
    # An org-A project that EXISTS as a row and has NO chunks — which is what this
    # test's name and docstring have always claimed to exercise.
    #
    # It used to send a random UUID that existed nowhere. That produced 0 chunks
    # for the right reason and 200 for the wrong one: nothing in the request wrote
    # a row referencing `projects`. Since #2b-1, `/query` INSERTs into
    # `conversations`, whose `FOREIGN KEY (project_id, org_id)` refuses a project
    # that does not exist, so the shortcut turned this into a 500 (W8).
    #
    # `test_query_with_nonexistent_project_id_returns_403` below now owns that
    # random-UUID input as its own case: since the `query-project-existence-check`
    # fix, a `project_id` absent from `projects` is rejected with 403 BEFORE the
    # FK is ever reached — not the 500 this test used to produce by accident.
    empty_proj = seeded_query["empty_proj_a"]
    token = _mint_token(make_jwt_token, _ORG_A, empty_proj)
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        resp = client.post(
            "/query",
            json={"scope_kind": "general", "question": "Anything?"},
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


# `test_query_with_nonexistent_project_id_returns_403` LIVED HERE and is retired
# with the check it pinned (PR3c unidad 3.5).
#
# It asserted that a `project_id` present in `claims.project_ids` but ABSENT from
# `collections` is refused with 403, by the `SELECT 1 FROM collections` probe
# that step 6 used to run. That probe existed because the axis came from the
# TOKEN, which can name a deleted row.
#
# THE INPUT IT DESCRIBED CANNOT REACH AUTHORIZATION ANY MORE. The axis is the
# declared SCOPE, and the set is derived from the database on every request
# (`AccessProfile`), so an id that is not a row cannot enter the authorized set
# at all -- the class closes by DERIVATION rather than by a later check. The
# body no longer carries a collection identifier for the endpoint to verify, so
# there is no input that reproduces the scenario: the same request today is a
# General query, which UC-A5 declares always available and which answers 200
# with whatever the resolved set retrieves.
#
# WHAT REPLACED ITS COVERAGE, and it is strictly more:
#   * `test_query_persists_turn.py::test_post_query_with_phantom_area_id_returns_403_and_writes_nothing`
#     -- the 403 plus the non-oracle property (an area that is a row without a
#     grant answers BYTE-IDENTICALLY to one that is not a row);
#   * `..._persists_turn.py::test_phantom_area_id_rejected_before_retrieval_and_llm`
#     -- the cost guard, refused before a search or a generated token is spent.
#
# NO LIVE SPEC CITES THIS TEST BY NAME (grepped across `openspec/` outside
# `archive/` before removing it), so nothing is left dangling.


def test_set_tenant_guc_called_before_semantic_search(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    seeded_query: dict[str, Any],
    app_engine_url_query: str,
) -> None:
    """Security invariant: set_tenant_guc MUST be called before semantic_search.

    We patch set_tenant_guc and PgVectorRetrievalAdapter.semantic_search to record
    call order. The GUC must be set BEFORE semantic_search is ever called.

    Body modified for T0/T1/T2 (streaming-e-hilo-de-conversacion D4): the order is
    taken INSIDE T1 -- the GUC must have been armed on the very connection the
    retrieval adapter searches on. A GUC armed only in another transaction (T0)
    dies at its COMMIT and protects nothing here.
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
    guc_connections: list[Any] = []
    search_connections: list[Any] = []

    async def spy_set_tenant_guc(conn: Any, claims: Any) -> None:
        call_order.append("set_tenant_guc")
        guc_connections.append(conn)
        # Still call the real one to set the GUC
        from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import (
            set_tenant_guc as real_guc,
        )

        await real_guc(conn, claims)

    async def spy_semantic_search(
        self: Any, query_vector: Any, project_id: str, top_k: int = 10
    ) -> list:  # type: ignore[return]
        call_order.append("semantic_search")
        search_connections.append(self._conn)
        return []

    client = _make_test_client(auth_adapter=auth_adapter, app_sm=app_sm)
    try:
        with (
            patch(
                "mobeats_kb.api.query_turn.set_tenant_guc",
                side_effect=spy_set_tenant_guc,
            ),
            patch(
                "mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter.PgVectorRetrievalAdapter.semantic_search",
                new=spy_semantic_search,
            ),
        ):
            resp = client.post(
                "/query",
                json={"scope_kind": "general", "question": "Order test?"},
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
    assert search_connections, "semantic_search ran on no connection"
    assert all(any(c is g for g in guc_connections[:search_idx]) for c in search_connections), (
        "T1: the GUC MUST be armed on the same connection the retrieval searches on"
    )


# ---------------------------------------------------------------------------
# tabular-aggregation-guard — Phase 8 integration coverage
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "content_type",
    [
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # XLSX
        "application/json",  # JSON
    ],
    ids=["xlsx", "json"],
)
def test_aggregate_query_over_tabular_source_declines_via_http(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
    owner_engine_url_query: str,
    app_engine_url_query: str,
    content_type: str,
) -> None:
    """Defect 1 reproduction: an aggregate question over a TABULAR source (XLSX OR
    JSON — the defect affects every tabular source, not just XLSX) declines with
    the explicit refusal shape via the real HTTP path. `confidence` is still
    present in the response body (additive field, D4)."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    org_id = str(uuid.uuid4())
    engine = create_async_engine(owner_engine_url_query, poolclass=sa.pool.NullPool)
    async_helper = _run_sync

    async def _seed() -> tuple[str, str]:
        async with engine.begin() as conn:
            _, proj_id, source_id = await _insert_source_with_content_type(
                conn, org_id=org_id, org_name="Tabular decline org", content_type=content_type
            )
            chunk_id = str(uuid.uuid4())
            await _insert_chunk(
                conn,
                chunk_id=chunk_id,
                org_id=org_id,
                project_id=proj_id,
                source_id=source_id,
                text="Sheet1 | Debe: 100 | Haber: 0",
                source_url="https://example.com/cta-cte.xlsx",
                chunk_index=0,
                embedding=_unit_vector(1024, 0),
            )
        return proj_id, source_id

    proj_id, _source_id = async_helper(_seed())
    async_helper(engine.dispose())

    auth_adapter = _build_real_auth_adapter()
    token = _mint_token(make_jwt_token, org_id, proj_id)
    app_sm = async_sessionmaker(
        create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool),
        expire_on_commit=False,
    )

    client = _make_test_client(
        auth_adapter=auth_adapter,
        app_sm=app_sm,
        fake_llm=_AggregateFakeLLM(),
        fake_embedding=_FakeEmbedding(),
    )
    try:
        resp = client.post(
            "/query",
            json={"scope_kind": "general", "question": "¿Cuál es el total de débitos del período?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["sources"] == []
    assert body["confidence"] is None
    assert "confidence" in body  # additive field still present in the body (D4)
    assert "retrieval_agreement" in body
    assert body["retrieval_agreement"] is None
    assert "fila" in body["answer"].lower() or "row" in body["answer"].lower()


def test_query_without_tenant_guc_cannot_read_source_formats(
    owner_engine_url_query: str,
    app_engine_url_query: str,
) -> None:
    """RLS/RBAC binding item (design's Multi-tenancy section): without the tenant
    GUC set, PostgresSourceFormatReader.get_content_types returns {} (0 rows) even
    though the source exists — RLS fails closed, which the guard maps to
    'unknown -> proceed', never to a leak and never to an incorrect refusal.

    Seeding uses the OWNER role (BYPASSRLS, needed to insert without a tenant
    context). The read-without-GUC assertion uses the APP role (`mobeats_app`,
    no BYPASSRLS) — the SAME role the API runtime uses — on a completely fresh
    connection that never calls set_tenant_guc.
    """
    from mobeats_kb.infrastructure.persistence.postgres.source_format_reader import (
        PostgresSourceFormatReader,
    )

    org_id = str(uuid.uuid4())
    owner_engine = create_async_engine(owner_engine_url_query, poolclass=sa.pool.NullPool)
    app_engine = create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool)

    async def _seed() -> str:
        async with owner_engine.begin() as conn:
            _, _proj_id, source_id = await _insert_source_with_content_type(
                conn,
                org_id=org_id,
                org_name="No-GUC org",
                content_type="application/json",
            )
        return source_id

    async def _read_without_guc(source_id: str) -> dict[str, str]:
        # A FRESH app-role connection with NO tenant GUC set at all.
        async with app_engine.connect() as bare_conn:
            reader = PostgresSourceFormatReader(bare_conn)
            return await reader.get_content_types([source_id])

    source_id = _run_sync(_seed())
    result = _run_sync(_read_without_guc(source_id))
    _run_sync(owner_engine.dispose())
    _run_sync(app_engine.dispose())

    assert result == {}, f"Without the tenant GUC, RLS must fail closed (0 rows) — got: {result}"


def _run_sync(coro: Any) -> Any:
    """Run a coroutine to completion from a sync test function (pytest-asyncio's
    event loop is per-async-test; these two tests are intentionally sync so the
    ad hoc seeding engine and the TestClient's own sync HTTP call share a single,
    simple call stack — mirrors the sync-test + async-helper pattern already used
    by `test_query_without_context_returns_no_info_declaration_and_zero_confidence`
    elsewhere in this file for one-off setup)."""
    import asyncio

    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# admin-acceso-completo-y-shell — el Admin consulta un area creada por la UI
# ---------------------------------------------------------------------------


def test_admin_can_query_an_area_created_by_post_areas(
    owner_engine_url_query: str,
    app_engine_url_query: str,
) -> None:
    """level-access-grants §el-alta-de-un-area-siembra-los-grants-del-admin-en-las-tres-sensibilidades.

    Scenario "el Admin consulta en el chat un area creada por la UI". El area
    nace por ``POST /areas`` (no sembrada a mano), la carpeta recibe un chunk, y
    el Admin consulta con una seleccion de esa area completa. El perfil del Admin sale de
    ``PostgresIdentityAdapter._access_profile`` contra la base
    (``tests/support/admin_subject.py``): si ``POST /areas`` no sembrara sus
    filas —o la resolucion las ignorara— el area no estaria en su
    ``area_collection_ids`` y la consulta daria 403.
    """
    from unittest.mock import AsyncMock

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
    from mobeats_kb.ports.auth_port import Claims
    from tests.support.admin_subject import DbBackedAdminResolver, insert_admin_user

    org_id = str(uuid.uuid4())
    owner_engine = create_async_engine(owner_engine_url_query, poolclass=sa.pool.NullPool)
    app_engine = create_async_engine(app_engine_url_query, poolclass=sa.pool.NullPool)
    app_sm = async_sessionmaker(app_engine, expire_on_commit=False)

    async def _seed_org() -> str:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'Org Admin Query')"),
                {"id": org_id},
            )
        return await insert_admin_user(owner_engine, org_id=org_id)

    admin_id = _run_sync(_seed_org())

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = Claims(
        sub=admin_id,
        org_id=org_id,
        project_ids=(),
        roles={},
        jti=f"jti-{admin_id}",
        exp=9_999_999_999,
    )
    llm, emb, search = _FakeLLM(), _FakeEmbedding(), _FakeSearch()
    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = lambda: DbBackedAdminResolver(
        app_sessionmaker=app_sm,
        user_id=admin_id,
        org_id=org_id,
        admin_permissions=("crear_editar_eliminar_areas",),
    )
    app.dependency_overrides[get_sessionmaker] = lambda: app_sm
    app.dependency_overrides[get_llm_adapter] = lambda: llm
    app.dependency_overrides[get_fast_llm_adapter] = lambda: llm
    app.dependency_overrides[get_embedding_adapter] = lambda: emb
    app.dependency_overrides[get_search_adapter] = lambda: search
    client = TestClient(app, raise_server_exceptions=False)
    bearer = {"Authorization": "Bearer some.valid.token"}

    try:
        created = client.post("/areas", json={"name": "Operaciones"}, headers=bearer)
        assert created.status_code == 201, created.text
        area = created.json()
        folder_id = next(f["id"] for f in area["folders"] if f["sensitivity"] == "restringido")

        source_id = str(uuid.uuid4())
        source_url = f"https://example.com/admin-query/{source_id}/doc.pdf"

        async def _seed_chunk() -> None:
            async with owner_engine.begin() as conn:
                await conn.execute(
                    sa.text(
                        "INSERT INTO sources (id, org_id, collection_id, name, source_type) "
                        "VALUES (:id, :org, :col, 'Admin query source', 'manual')"
                    ),
                    {"id": source_id, "org": org_id, "col": folder_id},
                )
                await _insert_chunk(
                    conn,
                    chunk_id=str(uuid.uuid4()),
                    org_id=org_id,
                    project_id=folder_id,
                    source_id=source_id,
                    text="Operaciones: el procedimiento de cierre mensual.",
                    source_url=source_url,
                    chunk_index=0,
                    embedding=_unit_vector(1024, 0),
                )

        _run_sync(_seed_chunk())

        resp = client.post(
            "/query",
            json={
                # consulta-multi-area-coleccion D2: a one-entry selection of the
                # whole area replaces the retired `scope_kind: "area"`.
                "scope_kind": "selection",
                "entries": [{"area_id": area["id"], "sensitivities": None}],
                "question": "Como es el cierre mensual?",
            },
            headers=bearer,
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()
        _run_sync(owner_engine.dispose())
        _run_sync(app_engine.dispose())

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    source_urls = [s.get("source_url", "") for s in resp.json().get("sources", [])]
    assert source_url in source_urls, (
        f"the Admin's query did not retrieve the chunk of the new area: {source_urls}"
    )
