"""B3 Final E2E Test — Fase 12 / B3.12.

Exercises the FULL real path:
    HTTP (TestClient + JWT real RS256) -> router -> require(Action) ->
    QueuePort (inline override that calls run_ingest_source with real ctx) ->
    Postgres (testcontainer) + MinIO (testcontainer) -> chunks under RLS.

All 7 contract scenarios from the B3 spec §test-e2e:
  1. test_e2e_post_sources_pdf_produces_chunks_in_db
  2. test_e2e_ingested_chunks_isolated_by_rls
  3. test_e2e_viewer_cannot_post_sources
  4. test_e2e_invalid_config_returns_422
  5. test_e2e_query_returns_contract
  6. test_e2e_generate_returns_job_id
  7. test_e2e_validate_returns_contract

IMPORTANT DESIGN NOTES:

Authentication:
  - real RS256 JWT tokens via ``make_jwt_token`` + ``fake_jwks`` (conftest B2).
  - JWKS intercepted by pytest-httpx (no real Keycloak / network).
  - ``get_auth_port`` is overridden via ``dependency_overrides`` to use a real
    ``OIDCAuthAdapter`` (identity-authz-and-areas §5: no more blacklist wiring —
    revocation is Postgres-side now).

Queue (inline pipeline execution):
  - ``get_queue_port`` is overridden with ``InlineExecutingQueuePort``.
  - On ``ingest_source`` enqueue, it calls ``run_ingest_source`` synchronously
    using a real worker ctx (real Postgres + real MinIO).
  - This is NOT a mock — it exercises the actual pipeline code end-to-end.

Lifespan:
  - ``TestClient(app, raise_server_exceptions=False)`` WITHOUT the ``with`` context
    manager does NOT trigger the app lifespan (no ArqRedis pool connect attempt).
  - This is the same pattern used by ``test_api_endpoints.py`` and is intentional.

RLS isolation:
  - After ingestion, chunks are queried via the app user (mobeats_app) with the GUC
    set to org-B — must return 0 rows (real RLS enforcement).

TESTCONTAINERS_RYUK_DISABLED=true (Windows Docker Desktop).
Module-scoped containers shared across the 7 tests (reduces startup overhead).

Strict TDD: these tests were specified BEFORE this file was created (Fase 12).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.ports.llm_port import LLMPort
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)
from tests.support.s3_endpoint import MINIO_IMAGE, TEST_BUCKET, s3_endpoint

pytestmark = [
    pytest.mark.integration,
    pytest.mark.httpx_mock(assert_all_responses_were_requested=False),
]

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:pg16"  # pgvector binaries required (B4 migration uses vector type)
_PG_OWNER_USER = "postgres"
_PG_OWNER_PASSWORD = "postgres"  # noqa: S105 — throwaway test container credential
_PG_APP_USER = "mobeats_app"
_PG_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 — throwaway test container credential
_PG_DB = "mobeats_kb"

#: Same shared constant as the fixture, for the reason stated below about
#: ``_BUCKET``: a redeclared copy drifts from what actually starts.
_MINIO_IMAGE = MINIO_IMAGE
_MINIO_USER = "minioadmin"
_MINIO_PASSWORD = "minioadmin"  # noqa: S105 — throwaway test container credential
_MINIO_PORT = 9000
# Apunta a la constante compartida a propósito: si este módulo la redeclarara,
# podría driftear del bucket que la fixture crea realmente.
_BUCKET = TEST_BUCKET

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"

# OIDC settings matching conftest B2 make_jwt_token / fake_jwks defaults.
_ISSUER = "https://idp.test/realms/mobeats"
_AUDIENCE = "mobeats-backend"
_GOOGLE_WORKSPACE_HD = "mobeats.io"  # identity-authz-and-areas §5
# DEFAULT_JWKS_URI from conftest (where fake_jwks serves the JWKS document)
_JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"

# Stable test UUIDs (module-level, shared by seeded tenants)
_ORG_A_ID = str(uuid.uuid4())
_ORG_B_ID = str(uuid.uuid4())
_PROJECT_1_ID = str(uuid.uuid4())
_USER_SUB = "user-e2e-1"

# Ids the no-op sessionmaker's canned RETURNING rows hand back (#2b-1), so a
# mocked POST /query reports real strings instead of a MagicMock repr.
_NOOP_CONVERSATION_ID = str(uuid.uuid4())
_NOOP_MESSAGE_ID = str(uuid.uuid4())

# ---------------------------------------------------------------------------
# Async helpers
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Module-scoped Postgres testcontainer
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container_e2e() -> Iterator[PostgresEndpoint]:
    """Provide Postgres, run alembic upgrade head, seed base tenants.

    Postgres comes from a testcontainer locally, o de ``KB_TEST_POSTGRES_HOST``
    cuando CI lo provee (el runner no tiene daemon Docker).
    """
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_PG_OWNER_USER,
        owner_password=_PG_OWNER_PASSWORD,
        db_name=_PG_DB,
    ) as endpoint:
        owner_url = endpoint.owner_url()
        run_alembic_upgrade(owner_url)
        asyncio.run(_seed_base_tenants(owner_url))
        yield endpoint


@pytest.fixture(scope="module")
def pg_owner_url(pg_container_e2e: PostgresEndpoint) -> str:
    return pg_container_e2e.owner_url()


@pytest.fixture(scope="module")
def pg_app_url(pg_container_e2e: PostgresEndpoint) -> str:
    return pg_container_e2e.async_url(_PG_APP_USER, _PG_APP_PASSWORD)


# ---------------------------------------------------------------------------
# Module-scoped MinIO testcontainer
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def minio_e2e() -> Iterator[dict[str, Any]]:
    """Provide MinIO con el bucket raw creado. Yields {endpoint_url, access_key, secret_key, bucket_raw}.

    Testcontainer en local, o ``KB_TEST_S3_ENDPOINT_URL`` cuando CI lo provee.
    """
    with s3_endpoint(image=_MINIO_IMAGE) as payload:
        yield payload


# ---------------------------------------------------------------------------
# DB seed + query helpers
# ---------------------------------------------------------------------------


async def _seed_base_tenants(owner_url: str) -> None:
    """Insert org-A, org-B, project-1 (org-A) for shared use across tests."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": _ORG_A_ID},
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": _ORG_A_ID, "n": "E2E Org A"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": _PROJECT_1_ID, "org": _ORG_A_ID, "n": "E2E Project 1"},
            )
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": _ORG_B_ID},
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": _ORG_B_ID, "n": "E2E Org B"},
            )
    finally:
        await engine.dispose()


async def _seed_source(
    owner_url: str,
    org_id: str,
    project_id: str,
    source_id: str,
    source_type: str = "manual",
    status: str = "queued",
) -> None:
    """Insert a source row so the worker can update its status."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status) "
                    "VALUES (:id, :org, :proj, :name, :stype, :status) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {
                    "id": source_id,
                    "org": org_id,
                    "proj": project_id,
                    "name": "E2E Test Source",
                    "stype": source_type,
                    "status": status,
                },
            )
    finally:
        await engine.dispose()


async def _get_chunks_metadata(owner_url: str, org_id: str, source_id: str) -> list[dict[str, Any]]:
    """Return metadata for all active chunks of a source (owner-level query)."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            rows = (
                await conn.execute(
                    sa.text(
                        "SELECT id, org_id, collection_id, source_id, chunk_index "
                        "FROM chunks WHERE source_id = :sid AND deleted_at IS NULL "
                        "ORDER BY chunk_index"
                    ),
                    {"sid": source_id},
                )
            ).fetchall()
            return [dict(r._mapping) for r in rows]
    finally:
        await engine.dispose()


async def _count_chunks_app_user(app_url: str, querying_org_id: str, source_id: str) -> int:
    """Count chunks using mobeats_app role with GUC=querying_org_id (real RLS)."""
    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": querying_org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT count(*) FROM chunks WHERE source_id = :sid"),
                    {"sid": source_id},
                )
            ).fetchone()
            return int(row[0]) if row else 0
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Storage adapter + worker ctx helpers
# ---------------------------------------------------------------------------


def _build_storage_adapter(minio: dict[str, Any]):
    """Build a real S3StorageAdapter pointing at the test MinIO."""
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    return S3StorageAdapter(
        endpoint_url=minio["endpoint_url"],
        access_key=minio["access_key"],
        secret_key=minio["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )


def _build_worker_ctx(pg_app_url: str, minio: dict[str, Any]) -> dict[str, Any]:
    """Build the arq-style ctx dict that run_ingest_source expects."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = create_async_engine(pg_app_url, pool_pre_ping=True)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    return {"sessionmaker": sm, "storage": _build_storage_adapter(minio)}


async def _pre_populate_minio(
    minio: dict[str, Any], key: str, data: bytes, content_type: str
) -> None:
    """Pre-upload raw bytes to MinIO (simulates the API file upload step)."""
    adapter = _build_storage_adapter(minio)
    await adapter.put_object(bucket=_BUCKET, key=key, data=data, content_type=content_type)


# ---------------------------------------------------------------------------
# The "Inline Executing Queue": captures + executes run_ingest_source inline.
# ---------------------------------------------------------------------------


class InlineExecutingQueuePort:
    """QueuePort that captures the enqueue payload and immediately runs the pipeline.

    This is NOT a mock — it calls the real ``run_ingest_source`` worker with a
    real worker ctx (real Postgres sessionmaker + real MinIO storage adapter).

    IMPORTANT for ingest_source tasks:
    The endpoint always enqueues with ``storage_key=None`` (sources.py). The worker
    derives the key as ``{org_id}/{source_id}/{filename}``. Since the source_id is
    generated dynamically by the endpoint, this queue:

    1. Receives the payload with the generated source_id.
    2. Pre-populates MinIO at the derived key ``{org_id}/{source_id}/{filename}``
       using ``raw_bytes`` provided at construction time.
    3. Calls ``run_ingest_source`` with the real ctx.

    Step 2 happens INSIDE enqueue() because only then is the source_id known.

    NOTE: The source row INSERT is now done by the endpoint itself (sources.py B3.11).
    The queue no longer needs to seed the sources table — that was the bug.

    For non-ingest_source tasks (e.g. generate_document_stub), only the job_id
    is returned (no pipeline execution).
    """

    def __init__(
        self,
        worker_ctx: dict[str, Any],
        raw_bytes: bytes,
        content_type: str,
        filename: str,
    ) -> None:
        self._ctx = worker_ctx
        self._raw_bytes = raw_bytes
        self._content_type = content_type
        self._filename = filename
        self.captured_payloads: list[dict[str, Any]] = []

    async def enqueue(
        self,
        task_name: str,
        payload: dict[str, Any],
        queue: str = "default",
    ) -> str:
        job_id = f"e2e-job-{uuid.uuid4()}"
        self.captured_payloads.append(
            {"task_name": task_name, "payload": payload, "job_id": job_id}
        )

        if task_name == "ingest_source":
            from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

            org_id = payload.get("org_id", "")
            source_id = payload.get("source_id", "")
            config = payload.get("config", {})
            fname = config.get("filename", self._filename)

            # Step 2: Pre-populate MinIO at the derived storage key.
            # The endpoint enqueues with storage_key=None; the worker derives the
            # key as {org_id}/{source_id}/{filename}. We upload the raw bytes here
            # (inside enqueue) because only NOW is the source_id known.
            derived_key = f"{org_id}/{source_id}/{fname}"
            storage_adapter = self._ctx["storage"]
            await storage_adapter.put_object(
                bucket=_BUCKET,
                key=derived_key,
                data=self._raw_bytes,
                content_type=self._content_type,
            )

            # Step 3: Execute the real pipeline.
            # The sources row was already inserted by the endpoint (B3.11 fix).
            await run_ingest_source(
                self._ctx,
                org_id=org_id,
                project_ids=payload.get("project_ids", []),
                source_id=source_id,
                source_type=payload.get("source_type", "manual"),
                config=config,
                storage_key=payload.get("storage_key"),
            )

        return job_id

    async def get_status(self, job_id: str) -> dict[str, Any]:
        return {"status": "complete", "job_id": job_id}


# ---------------------------------------------------------------------------
# Token payload builders
# ---------------------------------------------------------------------------


def _subject_token(
    make_jwt: Callable[..., str], org_id: str, project_id: str, *, legacy_role: str
) -> str:
    """Firmar un JWT RS256 valido cuyo SUJETO resuelto se deriva de ``legacy_role``.

    PR2b: habia un helper por rol (``_analyst_token``, ``_viewer_token``) porque
    el rol era la decision. Ahora la decision es el sujeto, y el rol viejo solo
    sobrevive en ``roles_json`` como dato de AUTENTICACION que varios tests
    asertan que llega intacto al handler. La traduccion rol -> sujeto vive en
    ``_legacy_access_profile`` (``tests/conftest.py``), en un solo lugar.

    Escrito como UN builder parametrizado en vez de tres copias: las tres solo
    diferian en un literal, y una copia de mas es donde se cuela un ``exp`` o un
    ``hd`` desincronizado que despues se lee como falla de autenticacion.
    """
    import time as _time

    claims = {
        "sub": _USER_SUB,
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "org_id": org_id,
        "project_ids": [project_id],
        "roles_json": f'{{"{project_id}": "{legacy_role}"}}',
        "jti": f"jti-e2e-{uuid.uuid4()}",
        "exp": int(_time.time()) + 3600,
        "iat": int(_time.time()),
        "email_verified": True,
        "hd": _GOOGLE_WORKSPACE_HD,
    }
    return make_jwt(claims)


def _member_subject_token(make_jwt: Callable[..., str], org_id: str, project_id: str) -> str:
    """Un MIEMBRO de area: tiene los 5 permisos de plataforma.

    Entre ellos ``gestionar_fuentes_propias``, que ya NO habilita el alta de
    fuentes: la superficie de fuentes es del sujeto Admin
    (admin-acceso-completo-y-shell). Se llamaba ``_analyst_token``.

    NO sirve para ``/documents/generate`` ni ``/validate/test-case``: esos exigen
    el sujeto Admin, y los dos ejes son DISJUNTOS — un Miembro con los 5
    permisos sigue recibiendo 403. Por eso hay dos helpers y no uno con un flag:
    un flag invita a probar el que no corresponde y leer el 403 como un bug.
    """
    return _subject_token(make_jwt, org_id, project_id, legacy_role="analyst")


def _admin_subject_token(make_jwt: Callable[..., str], org_id: str, project_id: str) -> str:
    """El sujeto ADMIN: tiene los 6 permisos de administracion y NINGUNO de plataforma.

    Lo exigen ``/documents/generate`` y ``/validate/test-case``, porque ninguno
    de los 11 ``permission_key`` del requerimiento los nombra (hueco declarado y
    reversible — ver ``RbacService.authorize_admin_subject``).
    """
    return _subject_token(make_jwt, org_id, project_id, legacy_role="org_admin")


def _viewer_token(make_jwt: Callable[..., str], org_id: str, project_id: str) -> str:
    """Sign a valid RS256 JWT for a viewer on project_id in org_id."""
    import time as _time

    claims = {
        "sub": _USER_SUB,
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "org_id": org_id,
        "project_ids": [project_id],
        "roles_json": f'{{"{project_id}": "viewer"}}',
        "jti": f"jti-e2e-{uuid.uuid4()}",
        "exp": int(_time.time()) + 3600,
        "iat": int(_time.time()),
        "email_verified": True,
        "hd": _GOOGLE_WORKSPACE_HD,
    }
    return make_jwt(claims)


# ---------------------------------------------------------------------------
# Core fixture: production app with real OIDC adapter + inline queue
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


# ---------------------------------------------------------------------------
# F6 Fake RAG adapters (LLM / Embedding / Search) for B3 E2E contract tests
# Tests 5+7 now use these so the real pipeline executes without real infra.
# ---------------------------------------------------------------------------


class _FakeLLMAdapterB3(LLMPort):
    """LLMPort para los tests de contrato B3 E2E (hereda: generate_with_usage viene del puerto).

    generate_tool() returns the provided tool_return dict (defaults to query intent).
    generate() returns a fixed string.
    """

    def __init__(self, *, tool_return: dict[str, Any] | None = None) -> None:
        self._tool_return = (
            tool_return if tool_return is not None else {"intent": "query", "filters": {}}
        )

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        return "B3 E2E fake answer."

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        # Tool-aware (NOT a call counter — order-independent): the validator node calls
        # the "validate" tool and needs is_valid/issues; the query_analyzer calls
        # "analyze_query" and needs the intent payload. A single self._tool_return for
        # BOTH made the validator receive the analyzer's dict -> KeyError on is_valid.
        tool_name = tools[0]["name"] if tools else ""
        if tool_name == "validate":
            return {"is_valid": True, "issues": [], "suggestions": []}
        return self._tool_return

    async def stream(self, system: str, messages: list[dict[str, str]], **kwargs: Any):
        yield "B3 E2E fake answer."


class _FakeEmbeddingAdapterB3:
    """Duck-typed EmbeddingPort — returns a fixed 1024-dim zero vector."""

    async def embed(self, text: str, model: str = "bge-m3") -> Any:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return Embedding(values=tuple([0.0] * 1024), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Any]:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return [Embedding(values=tuple([0.0] * 1024), model=model) for _ in texts]


class _FakeSearchAdapterB3:
    """Duck-typed SearchPort — returns empty list for lexical_search."""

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


class SimpleQueuePort:
    """Minimal QueuePort for tests that only need 201/403/422 responses.

    Does NOT execute any pipeline — just returns a job_id.
    Used by tests 3-7 which don't need actual chunk persistence.
    """

    def __init__(self) -> None:
        self.captured_payloads: list[dict[str, Any]] = []

    async def enqueue(
        self,
        task_name: str,
        payload: dict[str, Any],
        queue: str = "default",
    ) -> str:
        job_id = f"simple-job-{uuid.uuid4()}"
        self.captured_payloads.append(
            {"task_name": task_name, "payload": payload, "job_id": job_id}
        )
        return job_id

    async def get_status(self, job_id: str) -> dict[str, Any]:
        return {"status": "complete", "job_id": job_id}


def _make_noop_sessionmaker() -> Any:
    """Return a no-op sessionmaker mock for tests that do NOT need a real DB.

    Required for tests 3–7 which test auth/RBAC/contract endpoints — the
    POST /sources endpoint has ``Depends(get_sessionmaker)`` in its signature.
    FastAPI resolves ALL dependencies (including independent ones) in parallel,
    so even for 403/422 responses the ``get_sessionmaker`` function is called
    before the handler raises. Without this override, ``get_sessionmaker()``
    calls ``get_settings()`` (which reads the env), caching the default
    ``mobeats-kb-postgres-rw`` URL.  This pollutes the ``get_settings`` lru_cache
    for subsequent tests (e.g. ``test_guc_runtime_wiring``) that expect the cache
    to be empty so they can point it at their own testcontainer URL.

    F6 update: execute result's fetchall() returns [] so PgVectorRetrievalAdapter
    returns an empty chunk list (confidence=0.0) without error.

    conversation-domain-backend update (#2b-1): ``POST /query`` now persists its
    turn, and ``fetchone()`` was never stubbed here at all. On a ``MagicMock``
    that is not an error — the auto-created attribute returns a truthy mock — so
    the endpoint kept answering 200 while reporting
    ``conversation_id="<MagicMock name='mock.fetchone().__getitem__()' ...>"``
    and ``turn_index=1`` (``int()`` of a MagicMock is 1). The query test below
    passed anyway, because it never looked at those fields: green for a reason
    other than its name. ``fetchone()`` is now chosen PER STATEMENT so the ids
    the endpoint reports are real strings the test can assert.

    The mock mimics the async context-manager protocol used in sources.py::create_source:
        async with sm() as session:
            async with session.begin():
                conn = await session.connection()
                await conn.execute(...)
    """
    from typing import Any as _Any
    from unittest.mock import AsyncMock, MagicMock

    # execute result: fetchall() returns [] (empty chunk set)
    mock_execute_result = MagicMock()
    mock_execute_result.fetchall = MagicMock(return_value=[])
    mock_execute_result.fetchone = MagicMock(return_value=None)

    def _result_for(statement: _Any) -> MagicMock:
        sql = str(statement).lower()
        if "returning" not in sql:
            return mock_execute_result
        result = MagicMock()
        result.fetchall = MagicMock(return_value=[])
        if "conversation_messages" in sql:
            result.fetchone = MagicMock(return_value=(_NOOP_MESSAGE_ID, 0))
        elif "conversations" in sql:
            result.fetchone = MagicMock(return_value=(_NOOP_CONVERSATION_ID,))
        else:
            result.fetchone = MagicMock(return_value=None)
        return result

    mock_conn = AsyncMock()
    mock_conn.execute = AsyncMock(side_effect=lambda statement, *a, **kw: _result_for(statement))

    mock_session = AsyncMock()
    mock_session.connection = AsyncMock(return_value=mock_conn)

    mock_begin_ctx = AsyncMock()
    mock_begin_ctx.__aenter__ = AsyncMock(return_value=None)
    mock_begin_ctx.__aexit__ = AsyncMock(return_value=False)
    mock_session.begin = MagicMock(return_value=mock_begin_ctx)

    mock_session_ctx = AsyncMock()
    mock_session_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_ctx.__aexit__ = AsyncMock(return_value=False)

    return MagicMock(return_value=mock_session_ctx)


# ---------------------------------------------------------------------------
# Test 1: POST /sources with a PDF -> chunks in DB
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_e2e_post_sources_pdf_produces_chunks_in_db(
    pg_owner_url: str,
    pg_app_url: str,
    minio_e2e: dict[str, Any],
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
) -> None:
    """E2E: JWT org-A/Admin subject/proj-1 + POST /sources (PDF) -> chunks in DB.

    GIVEN a valid RS256 Admin-subject token (org-A, proj-1) and a PDF file
    WHEN POST /collections/{_PROJECT_1_ID}/sources is called
    THEN:
      - HTTP 201 with source_id, job_id, status="queued"
      - The endpoint INSERT-s the source row into the sources table (B3.11)
      - The inline queue runs run_ingest_source with the real ctx (not a mock)
      - Chunks are persisted in Postgres with org_id=org-A, project_id=proj-1

    DESIGN NOTE: The endpoint generates source_id, inserts the source row, then
    enqueues. The InlineExecutingQueuePort receives the generated source_id,
    pre-populates MinIO, then calls run_ingest_source — all inside enqueue().
    The source row is already in the DB by the time the worker runs (B3.11 fix).

    NOTE ON get_sessionmaker OVERRIDE: we override get_sessionmaker via dependency_overrides
    to return a real async_sessionmaker pointing at the testcontainer Postgres. This is the
    cleanest approach (no env var manipulation needed) — the same dependency that production
    code uses is overridden transparently.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver, get_queue_port
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from tests.conftest import make_legacy_token_identity_override

    pdf_bytes = (_FIXTURES_DIR / "sample.pdf").read_bytes()

    worker_ctx = _build_worker_ctx(pg_app_url, minio_e2e)
    inline_queue = InlineExecutingQueuePort(
        worker_ctx=worker_ctx,
        raw_bytes=pdf_bytes,
        content_type="application/pdf",
        filename="sample.pdf",
    )
    auth_adapter = _build_real_auth_adapter()

    # Build a real async_sessionmaker pointing at the testcontainer app user.
    tc_engine = create_async_engine(pg_app_url, pool_pre_ping=True)
    tc_sm = async_sessionmaker(tc_engine, expire_on_commit=False)

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    app.dependency_overrides[get_queue_port] = lambda: inline_queue
    app.dependency_overrides[get_sessionmaker] = lambda: tc_sm

    try:
        client = TestClient(app, raise_server_exceptions=False)
        token = _admin_subject_token(make_jwt_token, _ORG_A_ID, _PROJECT_1_ID)

        resp = client.post(
            f"/collections/{_PROJECT_1_ID}/sources",
            json={
                "name": "E2E PDF Source",
                "config": {
                    "type": "manual",
                    "filename": "sample.pdf",
                    "content_type": "application/pdf",
                },
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()
        await tc_engine.dispose()

    # Verify HTTP response
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "source_id" in body, f"source_id missing: {body}"
    assert "job_id" in body, f"job_id missing: {body}"
    assert body["status"] == "queued", f"Expected status=queued, got: {body}"

    # The source_id was generated by the endpoint; retrieve from the response
    generated_source_id = body["source_id"]

    # Verify chunks were produced by the inline pipeline
    chunks = await _get_chunks_metadata(pg_owner_url, _ORG_A_ID, generated_source_id)
    assert len(chunks) >= 1, (
        f"Expected >= 1 chunk after PDF ingestion via inline queue, got {len(chunks)}. "
        "The InlineExecutingQueuePort must have called run_ingest_source."
    )

    # Verify tenant isolation metadata
    for chunk in chunks:
        assert str(chunk["org_id"]) == _ORG_A_ID, (
            f"chunk.org_id must be {_ORG_A_ID}, got {chunk['org_id']}"
        )
        assert str(chunk["collection_id"]) == _PROJECT_1_ID, (
            f"chunk.collection_id must be {_PROJECT_1_ID}, got {chunk['collection_id']}"
        )
        assert str(chunk["source_id"]) == generated_source_id

    # Verify chunk_index is consecutive starting from 0.
    # NOTE: sample.pdf produces 1 chunk (564 chars < 512-token budget). The assertion
    # [0] == [0] is structurally valid but vacuous for n=1 — it confirms no negative
    # indices or gaps for a single-chunk source. Multi-chunk consecutiveness is
    # exercised by test_e2e_chunk_index_consecutive_multichunk below.
    indices = sorted(c["chunk_index"] for c in chunks)
    assert indices == list(range(len(indices))), (
        f"chunk_index must be consecutive starting from 0, got {indices}"
    )


# ---------------------------------------------------------------------------
# Test 2: RLS isolation — org-B cannot see org-A's chunks
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_e2e_ingested_chunks_isolated_by_rls(
    pg_owner_url: str,
    pg_app_url: str,
    minio_e2e: dict[str, Any],
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
) -> None:
    """E2E: After ingestion for org-A, a session with GUC=org-B sees 0 chunks (real RLS).

    Uses a fresh source to have deterministic chunk counts independent of test ordering.
    The raw text is large enough (~7 KB) to produce >= 3 chunks, allowing the
    chunk_index consecutive assertion to be non-vacuous (n >= 3, not n=1).

    Same InlineExecutingQueuePort pattern as test 1. get_sessionmaker is overridden
    via dependency_overrides to point at the testcontainer Postgres.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver, get_queue_port
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from tests.conftest import make_legacy_token_identity_override

    # ~132 chars × 54 = ~7128 chars → ~1782 tokens → guaranteed >= 3 chunks at 512 tok/chunk.
    raw_text = (
        b"RLS isolation test: this text belongs to org-A and must NOT be visible "
        b"to org-B via RLS. Row-level security is enforced by the GUC. " * 54
    )

    worker_ctx = _build_worker_ctx(pg_app_url, minio_e2e)
    inline_queue = InlineExecutingQueuePort(
        worker_ctx=worker_ctx,
        raw_bytes=raw_text,
        content_type="text/plain",
        filename="rls_test.txt",
    )
    auth_adapter = _build_real_auth_adapter()

    # Build a real async_sessionmaker pointing at the testcontainer app user.
    tc_engine = create_async_engine(pg_app_url, pool_pre_ping=True)
    tc_sm = async_sessionmaker(tc_engine, expire_on_commit=False)

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    app.dependency_overrides[get_queue_port] = lambda: inline_queue
    app.dependency_overrides[get_sessionmaker] = lambda: tc_sm

    try:
        client = TestClient(app, raise_server_exceptions=False)
        token = _admin_subject_token(make_jwt_token, _ORG_A_ID, _PROJECT_1_ID)

        resp = client.post(
            f"/collections/{_PROJECT_1_ID}/sources",
            json={
                "name": "RLS Test Source",
                "config": {
                    "type": "manual",
                    "filename": "rls_test.txt",
                    "content_type": "text/plain",
                },
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()
        await tc_engine.dispose()

    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"

    # The source_id was generated by the endpoint
    generated_source_id = resp.json()["source_id"]

    # Org-A must see its own chunks (>= 3 due to large raw_text above)
    org_a_count = await _count_chunks_app_user(pg_app_url, _ORG_A_ID, generated_source_id)
    assert org_a_count >= 1, f"org-A must see >= 1 chunk for its own source (got {org_a_count})"

    # Verify chunk_index is consecutive starting from 0 (non-vacuous with >= 3 chunks).
    # This is the primary test for consecutive chunk_index since this source produces
    # multiple chunks; the assertion fails if any index is skipped or repeated.
    rls_chunks = await _get_chunks_metadata(pg_owner_url, _ORG_A_ID, generated_source_id)
    assert len(rls_chunks) >= 3, (
        f"Expected >= 3 chunks for RLS test (text is ~7 KB, > 3 × 512-token budget), "
        f"got {len(rls_chunks)}. Pipeline or chunking did not produce enough chunks."
    )
    indices = sorted(c["chunk_index"] for c in rls_chunks)
    assert indices == list(range(len(indices))), (
        f"chunk_index must be consecutive starting from 0, got {indices}. "
        "If any index is skipped or duplicated the ingestion pipeline is broken."
    )

    # Org-B must see 0 chunks — real RLS isolation enforced by GUC
    org_b_count = await _count_chunks_app_user(pg_app_url, _ORG_B_ID, generated_source_id)
    assert org_b_count == 0, (
        f"org-B MUST see 0 chunks from org-A's source (RLS violation). "
        f"Got {org_b_count} — the GUC-based RLS policy is not working."
    )


# ---------------------------------------------------------------------------
# Test 3: Viewer cannot POST /sources (403)
# ---------------------------------------------------------------------------


def test_e2e_viewer_cannot_post_sources(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
) -> None:
    """E2E: Viewer role -> POST /sources -> 403 application/problem+json.

    The real OIDCAuthAdapter verifies the RS256 JWT. The real RbacService then
    blocks the WRITE action because the viewer role has no WRITE permission.
    Auth and RBAC run BEFORE the queue is ever touched, so SimpleQueuePort suffices.
    """
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver, get_queue_port
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from tests.conftest import make_legacy_token_identity_override

    simple_queue = SimpleQueuePort()
    auth_adapter = _build_real_auth_adapter()
    noop_sm = _make_noop_sessionmaker()

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    app.dependency_overrides[get_queue_port] = lambda: simple_queue
    app.dependency_overrides[get_sessionmaker] = lambda: noop_sm

    try:
        client = TestClient(app, raise_server_exceptions=False)
        token = _viewer_token(make_jwt_token, _ORG_A_ID, _PROJECT_1_ID)

        resp = client.post(
            f"/collections/{_PROJECT_1_ID}/sources",
            json={
                "name": "Viewer Attempt",
                "config": {
                    "type": "manual",
                    "filename": "doc.pdf",
                    "content_type": "application/pdf",
                },
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    ct = resp.headers.get("content-type", "")
    assert "application/problem+json" in ct, (
        f"Expected Content-Type application/problem+json, got {ct}"
    )
    body = resp.json()
    # RFC 7807 closed form: exactly the 5 mandatory keys
    assert {"type", "title", "status", "detail", "instance"} == set(body.keys()), (
        f"RFC 7807 body must have exactly 5 keys, got: {set(body.keys())}"
    )
    assert body["status"] == 403


# ---------------------------------------------------------------------------
# Test 4: Invalid config returns 422
# ---------------------------------------------------------------------------


def test_e2e_invalid_config_returns_422(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
) -> None:
    """E2E: config.type=unknown -> 422 application/problem+json.

    Signed as the Admin subject: the authorization dependency resolves BEFORE
    the body is validated, so any other subject gets 403 from the Admin-only
    sources surface and never reaches the 422 (admin-acceso-completo-y-shell).
    """
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver, get_queue_port
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from tests.conftest import make_legacy_token_identity_override

    simple_queue = SimpleQueuePort()
    auth_adapter = _build_real_auth_adapter()
    noop_sm = _make_noop_sessionmaker()

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    app.dependency_overrides[get_queue_port] = lambda: simple_queue
    app.dependency_overrides[get_sessionmaker] = lambda: noop_sm

    try:
        client = TestClient(app, raise_server_exceptions=False)
        token = _admin_subject_token(make_jwt_token, _ORG_A_ID, _PROJECT_1_ID)

        resp = client.post(
            f"/collections/{_PROJECT_1_ID}/sources",
            json={
                "name": "Invalid Type Source",
                "config": {"type": "unknown_type_xyz"},
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    ct = resp.headers.get("content-type", "")
    assert "application/problem+json" in ct, (
        f"Expected Content-Type application/problem+json, got {ct}"
    )
    body = resp.json()
    assert body["status"] == 422


# ---------------------------------------------------------------------------
# Test 5: POST /query returns 200 with stable contract
# ---------------------------------------------------------------------------


def test_e2e_query_returns_contract(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
) -> None:
    """E2E: analyst + POST /query -> 200 with real pipeline contract (F6).

    F6: /query now runs the real RAG pipeline. We inject:
      - real OIDCAuthAdapter (RS256 JWT verification via fake_jwks)
      - fake LLM/embedding/search adapters (no Anthropic/Ollama/OpenSearch)
      - noop sessionmaker (no real Postgres — empty chunk results)
    The endpoint returns status="ok" (no longer "not_implemented_until_b5").
    """
    from mobeats_kb.api.dependencies import (
        get_auth_port,
        get_embedding_adapter,
        get_fast_llm_adapter,
        get_identity_resolver,
        get_llm_adapter,
        get_queue_port,
        get_search_adapter,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from tests.conftest import make_legacy_token_identity_override

    simple_queue = SimpleQueuePort()
    auth_adapter = _build_real_auth_adapter()
    noop_sm = _make_noop_sessionmaker()

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    app.dependency_overrides[get_queue_port] = lambda: simple_queue
    app.dependency_overrides[get_sessionmaker] = lambda: noop_sm
    app.dependency_overrides[get_llm_adapter] = lambda: _FakeLLMAdapterB3()
    app.dependency_overrides[get_fast_llm_adapter] = lambda: _FakeLLMAdapterB3()
    app.dependency_overrides[get_embedding_adapter] = lambda: _FakeEmbeddingAdapterB3()
    app.dependency_overrides[get_search_adapter] = lambda: _FakeSearchAdapterB3()

    try:
        client = TestClient(app, raise_server_exceptions=False)
        token = _member_subject_token(make_jwt_token, _ORG_A_ID, _PROJECT_1_ID)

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
    assert body["status"] == "ok", (
        f"Expected status='ok' (F6 real pipeline, not stub), got {body['status']}"
    )
    assert "answer" in body, f"Expected 'answer' field in response, got: {body}"
    assert isinstance(body["sources"], list), f"Expected sources to be a list, got: {body}"
    # #2b-1: the turn persistence reports the ids the write block read back. These
    # were already present before this assertion existed — they just carried a
    # MagicMock repr, because nothing looked at them.
    assert body["conversation_id"] == _NOOP_CONVERSATION_ID, (
        f"Expected the conversation id read back from the INSERT, got: {body}"
    )
    assert body["message_id"] == _NOOP_MESSAGE_ID, (
        f"Expected the turn id read back from the INSERT, got: {body}"
    )


# ---------------------------------------------------------------------------
# Test 6: POST /documents/generate returns 202 with job_id
# ---------------------------------------------------------------------------


def test_e2e_generate_returns_job_id(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
) -> None:
    """E2E: analyst + POST /documents/generate -> 202 with job_id and status_url."""
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver, get_queue_port
    from mobeats_kb.api.main import app
    from tests.conftest import make_legacy_token_identity_override

    simple_queue = SimpleQueuePort()
    auth_adapter = _build_real_auth_adapter()

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    app.dependency_overrides[get_queue_port] = lambda: simple_queue

    try:
        client = TestClient(app, raise_server_exceptions=False)
        token = _admin_subject_token(make_jwt_token, _ORG_A_ID, _PROJECT_1_ID)

        resp = client.post(
            "/documents/generate",
            json={"collection_id": _PROJECT_1_ID, "template": "report"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 202, f"Expected 202, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "job_id" in body, f"job_id missing: {body}"
    assert body["job_id"], "job_id must be non-empty"
    assert "status_url" in body, f"status_url missing: {body}"
    assert body["status_url"].startswith("/jobs/"), (
        f"status_url must start with /jobs/, got {body['status_url']}"
    )


# ---------------------------------------------------------------------------
# Test 7: POST /validate/test-case returns 200 with is_valid:null
# ---------------------------------------------------------------------------


def test_e2e_validate_returns_contract(
    fake_jwks: dict[str, Any],
    make_jwt_token: Callable[..., str],
) -> None:
    """E2E: analyst + POST /validate/test-case -> 200 with real pipeline contract (F6).

    F6: /validate now runs the real RAG pipeline. We inject:
      - real OIDCAuthAdapter (RS256 JWT verification via fake_jwks)
      - fake LLM/embedding/search adapters (no Anthropic/Ollama/OpenSearch)
      - noop sessionmaker (no real Postgres — empty chunk results)
    The endpoint returns status="ok" (no longer "not_implemented_until_b5").
    """
    from mobeats_kb.api.dependencies import (
        get_auth_port,
        get_embedding_adapter,
        get_fast_llm_adapter,
        get_identity_resolver,
        get_llm_adapter,
        get_queue_port,
        get_search_adapter,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from tests.conftest import make_legacy_token_identity_override

    simple_queue = SimpleQueuePort()
    auth_adapter = _build_real_auth_adapter()
    noop_sm = _make_noop_sessionmaker()

    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: auth_adapter
    app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    app.dependency_overrides[get_queue_port] = lambda: simple_queue
    app.dependency_overrides[get_sessionmaker] = lambda: noop_sm
    app.dependency_overrides[get_llm_adapter] = lambda: _FakeLLMAdapterB3(
        tool_return={"intent": "validate", "filters": {}}
    )
    app.dependency_overrides[get_fast_llm_adapter] = lambda: _FakeLLMAdapterB3(
        tool_return={"intent": "validate", "filters": {}}
    )
    app.dependency_overrides[get_embedding_adapter] = lambda: _FakeEmbeddingAdapterB3()
    app.dependency_overrides[get_search_adapter] = lambda: _FakeSearchAdapterB3()

    try:
        client = TestClient(app, raise_server_exceptions=False)
        token = _admin_subject_token(make_jwt_token, _ORG_A_ID, _PROJECT_1_ID)

        resp = client.post(
            "/validate/test-case",
            json={"collection_id": _PROJECT_1_ID, "test_case": {"steps": []}},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["status"] == "ok", (
        f"Expected status='ok' (F6 real pipeline, not stub), got {body['status']}"
    )
    assert "is_valid" in body, f"Expected 'is_valid' field in response, got: {body}"
    assert isinstance(body["issues"], list), f"Expected issues to be a list, got: {body}"
