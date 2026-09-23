"""Integration tests for the 4 PRD endpoints (B3.2, Fase 3.5 + F6 update).

TestClient over the REAL production app (api/main.py) with:
  - Mock AuthPort injected via dependency_overrides (JWT validation skipped;
    test-controlled Claims injected directly)
  - Mock QueuePort injected via dependency_overrides (no Valkey needed)
  - Fake LLM/Embedding/Search adapters (F6: /query and /validate now run the real pipeline)

ALL error responses MUST be application/problem+json with EXACTLY the 5 RFC 7807
fields: {"type", "title", "status", "detail", "instance"} — closed form, no leaks.

Reconciliation applied (design §2.1 is source of truth, F6 updates /query and /validate):
  - POST /sources: 201 + {source_id, job_id, status="queued"}
  - POST /query: 200 + {answer: str|null, sources: [], confidence: null, status: "ok"}
  - POST /validate/test-case: 200 + {is_valid: bool|null, issues: [], status: "ok"}
  - POST /documents/generate: 202 + {job_id, status_url}
  - invisible project (non-member): 403 (NOT 404 — security decision, no existence oracle)

F6 note: /query and /validate now run the REAL use case + LangGraph pipeline.
The fixtures inject fake LLM/embedding/search adapters and the existing mock sessionmaker
so no real Postgres/OpenSearch/Ollama/Anthropic is needed. The mock sessionmaker returns
an empty list from PgVectorRetrievalAdapter.semantic_search (0 rows → confidence 0.0).

Traces to:
  spec api-endpoints (all scenarios, post-reconciliation + F6)
  design §2.1/§2.2/§3 (require factory, response shapes)
  tasks.md Fase 3 (3.5) + F6
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_llm_adapter,
    get_queue_port,
    get_search_adapter,
)
from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import CollectionId, OrgId, SourceId
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.queue_port import QueuePort
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
_PROBLEM_CONTENT_TYPE = "application/problem+json"

# UUIDs for consistent test data
_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())
_OTHER_PROJECT_ID = str(uuid.uuid4())  # project not visible to the user

# Ids the mock sessionmaker's canned RETURNING rows hand back (#2b-1). Fixed
# values so the /query contract test can assert the exact ids the endpoint
# reported instead of settling for "some string".
_MOCK_CONVERSATION_ID = str(uuid.uuid4())
_MOCK_MESSAGE_ID = str(uuid.uuid4())
_MOCK_TURN_INDEX = 0


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_claims(
    *,
    project_ids: tuple[str, ...] | None = None,
    roles: dict[str, str] | None = None,
    org_id: str | None = None,
) -> Claims:
    pids = project_ids if project_ids is not None else (_PROJECT_ID,)
    r = roles if roles is not None else {_PROJECT_ID: "analyst"}
    return Claims(
        sub="user-1",
        org_id=org_id or _ORG_ID,
        project_ids=pids,
        roles=r,
        jti="jti-1",
        exp=9999999999,
    )


# ---------------------------------------------------------------------------
# F6 Fake RAG adapters (LLM / Embedding / Search)
# These are injected via dependency_overrides so the real pipeline executes
# without any real Anthropic/Ollama/OpenSearch connections.
# ---------------------------------------------------------------------------

_QUERY_TOOL_RETURN: dict[str, Any] = {"intent": "query", "filters": {}}
_VALIDATE_TOOL_RETURN: dict[str, Any] = {"intent": "validate", "filters": {}}
_GENERATOR_RETURN = "Test answer from fake LLM."
_VALIDATOR_TOOL_RETURN: dict[str, Any] = {
    "is_valid": True,
    "issues": [],
    "suggestions": [],
    "confidence": 0.0,
}


class _FakeLLMAdapter(LLMPort):
    """LLMPort para los tests de integración de endpoints (hereda del puerto).

    generate_tool():
      - First call (query_analyzer): returns {"intent": "query"} for /query requests
        and {"intent": "validate"} for /validate requests. Since the test fixture
        does NOT distinguish, we return {"intent": "query"} for all — the graph will
        route to the generator node, which calls generate().
      - Second call (validator node): would return the validator tool result.
    generate(): returns a fixed answer string.
    """

    def __init__(self, *, tool_return: dict[str, Any] | None = None) -> None:
        self._tool_return = tool_return if tool_return is not None else _QUERY_TOOL_RETURN

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        return _GENERATOR_RETURN

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        return self._tool_return

    async def stream(self, system: str, messages: list[dict[str, str]], **kwargs: Any):
        yield _GENERATOR_RETURN


class _FakeEmbeddingAdapter:
    """Duck-typed EmbeddingPort — returns a fixed 1024-dim zero vector."""

    async def embed(self, text: str, model: str = "bge-m3") -> Any:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return Embedding(values=tuple([0.0] * 1024), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Any]:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return [Embedding(values=tuple([0.0] * 1024), model=model) for _ in texts]


class _FakeSearchAdapter:
    """Duck-typed SearchPort — returns empty list for lexical_search (no OpenSearch needed)."""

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


def _make_fake_llm(*, tool_return: dict[str, Any] | None = None) -> _FakeLLMAdapter:
    return _FakeLLMAdapter(tool_return=tool_return)


_fake_llm_query = _FakeLLMAdapter(tool_return=_QUERY_TOOL_RETURN)
_fake_llm_validate = _FakeLLMAdapter(
    tool_return={
        "is_valid": True,
        "issues": [],
        "suggestions": [],
        "confidence": 0.0,
    }
)
_fake_embedding = _FakeEmbeddingAdapter()
_fake_search = _FakeSearchAdapter()


class _MockQueuePort(QueuePort):
    """Test double for QueuePort — records calls, returns deterministic job IDs."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def enqueue(
        self,
        task_name: str,
        payload: dict[str, Any],
        queue: str = "default",
    ) -> str:
        job_id = f"test-job-{uuid.uuid4()}"
        self.calls.append({"task_name": task_name, "payload": payload, "job_id": job_id})
        return job_id

    async def get_status(self, job_id: str) -> dict[str, Any]:
        return {"status": "queued", "job_id": job_id}

    # `QueuePort.depth` es abstracto desde D16 (drive-shared-drive-sync): sin
    # el metodo, este doble ni siquiera se puede instanciar. Devuelve 0 porque
    # ninguna ruta de este test lee la profundidad; si alguna empezara a
    # leerla, el 0 seria una respuesta y no un olvido, asi que el dia que eso
    # pase el assert que falle va a apuntar aca.
    async def depth(self, queue: str = "default") -> int:
        return 0


@pytest.fixture
def mock_queue() -> _MockQueuePort:
    return _MockQueuePort()


def _make_auth_mock(claims: Claims | None) -> AsyncMock:
    mock = AsyncMock(spec=AuthPort)
    if claims is not None:
        mock.verify_token.return_value = claims
    else:
        from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError

        mock.verify_token.side_effect = AuthError("no token")
    return mock


def _make_mock_sessionmaker() -> Any:
    """Return a no-op async_sessionmaker mock for tests that do not need a real DB.

    F6 update: the mock now also supports PgVectorRetrievalAdapter.semantic_search,
    which calls ``(await conn.execute(sql, params)).fetchall()``.
    The result mock's ``fetchall()`` returns [] (empty chunk list → confidence=0.0).

    sources.py (B3.11) also calls ``Depends(get_sessionmaker)`` to INSERT the Source
    row before enqueueing. The mock accepts INSERT without opening a real Postgres
    connection.

    source-duplicate-detection update: ``create_source``/``upload_source`` now run
    ``find_active_by_name`` (``SQLASourceRepository``), which calls
    ``result.fetchone()`` — a bare ``MagicMock()`` would return a truthy,
    non-``None`` value there, making EVERY mocked create look like a duplicate
    conflict. ``fetchone()`` is stubbed to return ``None`` (no conflict) so the
    existing create-success assertions in this suite keep meaning what they always
    meant; tests that need a REAL conflict use the real-Postgres fixtures below
    instead (Design §Testing Strategy #13 — this mock cannot express "a row
    already exists").

    conversation-domain-backend update (#2b-1): ``POST /query`` now PERSISTS its
    turn, so the handler runs ``insert_conversation`` and ``insert_message``
    against this mock and both read a ``RETURNING`` row out of the result. A
    blanket ``fetchone() -> None`` therefore made ``insert_conversation`` raise
    its empty-RETURNING guard and turned every mocked ``/query`` into a 500 (that
    guard is deliberate — without it a dropped ``turn_index`` aggregate would
    make the turn INSERT a silent no-op answering 200 with an empty message id).
    ``fetchone()`` is now chosen PER STATEMENT: a canned row for the two
    conversation INSERTs and the parent touch, and ``None`` for everything else —
    so the duplicate-detection contract two paragraphs up is untouched (its
    query reads ``sources``, names no conversation table, and still sees
    ``None``), and a conversation RESOLVE still finds nothing, which is the
    honest answer for a mock that holds no rows.

    The mock mimics the async context-manager protocol used in sources.py:
        async with sm() as session:
            async with session.begin():
                conn = await session.connection()
                await conn.execute(...)
    """
    # execute result: fetchall() returns [] (empty chunk set for all SQL queries);
    # fetchone() returns None (no pre-existing duplicate under this mock).
    mock_execute_result = MagicMock()
    mock_execute_result.fetchall = MagicMock(return_value=[])
    mock_execute_result.fetchone = MagicMock(return_value=None)

    def _result_for(statement: Any) -> MagicMock:
        sql = str(statement).lower()
        if "returning" not in sql:
            return mock_execute_result
        result = MagicMock()
        result.fetchall = MagicMock(return_value=[])
        if "conversation_messages" in sql:
            result.fetchone = MagicMock(return_value=(_MOCK_MESSAGE_ID, _MOCK_TURN_INDEX))
        elif "conversations" in sql:
            result.fetchone = MagicMock(return_value=(_MOCK_CONVERSATION_ID,))
        else:
            result.fetchone = MagicMock(return_value=None)
        return result

    mock_conn = AsyncMock()
    mock_conn.execute = AsyncMock(side_effect=lambda statement, *a, **kw: _result_for(statement))

    mock_session = AsyncMock()
    mock_session.connection = AsyncMock(return_value=mock_conn)

    # session.begin() must work as an async context manager
    mock_begin_ctx = AsyncMock()
    mock_begin_ctx.__aenter__ = AsyncMock(return_value=None)
    mock_begin_ctx.__aexit__ = AsyncMock(return_value=False)
    mock_session.begin = MagicMock(return_value=mock_begin_ctx)

    # sm() must work as an async context manager yielding mock_session
    mock_session_ctx = AsyncMock()
    mock_session_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_ctx.__aexit__ = AsyncMock(return_value=False)

    mock_sm = MagicMock(return_value=mock_session_ctx)
    return mock_sm


def _apply_rag_overrides(app: Any) -> None:
    """Inject fake LLM/embedding/search adapters so /query and /validate execute
    the real pipeline without any real Anthropic/Ollama/OpenSearch connections.

    The mock sessionmaker (already injected) makes PgVectorRetrievalAdapter.semantic_search
    return an empty result set — confidence=0.0, sources=[].
    """
    app.dependency_overrides[get_llm_adapter] = lambda: _fake_llm_query
    app.dependency_overrides[get_fast_llm_adapter] = lambda: _fake_llm_query
    app.dependency_overrides[get_embedding_adapter] = lambda: _fake_embedding
    app.dependency_overrides[get_search_adapter] = lambda: _fake_search


@pytest.fixture
def client(mock_queue: _MockQueuePort) -> TestClient:
    """TestClient with analyst claims + mock QueuePort + mock sessionmaker + fake RAG adapters."""
    from mobeats_kb.api.main import app

    analyst_claims = _make_claims()
    mock_auth = _make_auth_mock(analyst_claims)
    mock_sm = _make_mock_sessionmaker()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    app.dependency_overrides[get_sessionmaker] = lambda: mock_sm
    _apply_rag_overrides(app)
    tc = TestClient(app, raise_server_exceptions=False)
    yield tc
    app.dependency_overrides.clear()


@pytest.fixture
def admin_subject_client(mock_queue: _MockQueuePort) -> TestClient:
    """TestClient cuyo sujeto resuelto es el ADMIN + fake RAG adapters.

    Lo necesitan los dos endpoints del hueco declarado
    (``/documents/generate`` y ``/validate/test-case``): ninguno de los 11
    ``permission_key`` del requerimiento los nombra, asi que exigen el sujeto
    Admin. ``org_admin`` es el rol viejo que la traduccion de
    ``tests/conftest.py`` mapea a ese sujeto.
    """
    from mobeats_kb.api.main import app

    admin_claims = _make_claims(roles={_PROJECT_ID: "org_admin"})
    mock_auth = _make_auth_mock(admin_claims)
    mock_sm = _make_mock_sessionmaker()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    app.dependency_overrides[get_sessionmaker] = lambda: mock_sm
    _apply_rag_overrides(app)
    tc = TestClient(app, raise_server_exceptions=False)
    yield tc
    app.dependency_overrides.clear()


@pytest.fixture
def member_with_write_capability_client(mock_queue: _MockQueuePort) -> TestClient:
    """TestClient cuyo sujeto resuelto es un MIEMBRO con los 5 permisos de plataforma.

    EL NEGATIVO DISCRIMINANTE, Y POR QUE NO ALCANZA UN ``viewer``
    -------------------------------------------------------------
    Los dos endpoints del hueco declarado (``/documents/generate`` y
    ``/validate/test-case``) exigen el sujeto Admin. Un test que los ejercita
    con un ``viewer`` recibe 403, pero ese 403 **no prueba nada sobre el gate**:
    un ``viewer`` no tenia ``Action.WRITE`` en el modelo viejo tampoco, asi que
    lo rechazan LOS DOS y el test se queda verde bajo cualquiera de ellos.

    ``project_manager`` es el sujeto que SI discrimina. La traduccion legacy de
    ``tests/conftest.py::_legacy_access_profile`` lo mapea a un Miembro con los
    5 ``permission_key`` de plataforma y ``is_admin=False``: o sea capacidad de
    escritura sin ser Admin. Ese sujeto **pasaba** el gate viejo y **no pasa**
    el nuevo, que es exactamente la diferencia que el test tiene que poder ver.
    """
    from mobeats_kb.api.main import app

    member_claims = _make_claims(roles={_PROJECT_ID: "project_manager"})
    mock_auth = _make_auth_mock(member_claims)
    mock_sm = _make_mock_sessionmaker()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    app.dependency_overrides[get_sessionmaker] = lambda: mock_sm
    _apply_rag_overrides(app)
    tc = TestClient(app, raise_server_exceptions=False)
    yield tc
    app.dependency_overrides.clear()


@pytest.fixture
def viewer_client(mock_queue: _MockQueuePort) -> TestClient:
    """TestClient with viewer claims (READ only) + fake RAG adapters."""
    from mobeats_kb.api.main import app

    viewer_claims = _make_claims(roles={_PROJECT_ID: "viewer"})
    mock_auth = _make_auth_mock(viewer_claims)
    mock_sm = _make_mock_sessionmaker()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    app.dependency_overrides[get_sessionmaker] = lambda: mock_sm
    _apply_rag_overrides(app)
    tc = TestClient(app, raise_server_exceptions=False)
    yield tc
    app.dependency_overrides.clear()


@pytest.fixture
def no_auth_client(mock_queue: _MockQueuePort) -> TestClient:
    """TestClient that always returns 401 (no valid JWT)."""
    from mobeats_kb.api.main import app

    mock_auth = _make_auth_mock(None)
    mock_sm = _make_mock_sessionmaker()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    app.dependency_overrides[get_sessionmaker] = lambda: mock_sm
    _apply_rag_overrides(app)
    tc = TestClient(app, raise_server_exceptions=False)
    yield tc
    app.dependency_overrides.clear()


_BEARER = {"Authorization": "Bearer some.valid.token"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _assert_problem_json(resp: Any, expected_status: int) -> dict[str, Any]:
    """Assert response is RFC 7807 application/problem+json with closed-form keys."""
    assert resp.status_code == expected_status, (
        f"Expected {expected_status}, got {resp.status_code}. Body: {resp.text}"
    )
    ct = resp.headers.get("content-type", "")
    assert _PROBLEM_CONTENT_TYPE in ct, (
        f"Expected Content-Type to contain '{_PROBLEM_CONTENT_TYPE}', got '{ct}'"
    )
    body = resp.json()
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"RFC 7807 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    assert body["status"] == expected_status
    return body


# ---------------------------------------------------------------------------
# POST /collections/{collection_id}/sources
# ---------------------------------------------------------------------------


def test_post_sources_admin_returns_201(admin_subject_client: TestClient) -> None:
    """Admin subject → POST /sources → 201 with {source_id, job_id, status='queued'}.

    Renamed from ``test_post_sources_analyst_returns_201`` (admin-acceso-completo-y-shell,
    api-endpoints §post-collections-sources): the route demands the Admin subject,
    and the analyst -- a Member with the 5 platform permissions -- gets 403 now.

    RECONCILIATION: response is 201 + body with source_id, job_id, status="queued"
    (NOT 202+status_url — design §2.1 is the source of truth).
    """
    client = admin_subject_client
    resp = client.post(
        f"/collections/{_PROJECT_ID}/sources",
        json={
            "name": "Test Source",
            "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        },
        headers=_BEARER,
    )
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "source_id" in body, f"source_id missing: {body}"
    assert "job_id" in body, f"job_id missing: {body}"
    assert body["status"] == "queued", f"Expected status='queued', got: {body['status']}"
    # source_id and job_id must be non-empty strings
    assert body["source_id"], "source_id must be non-empty"
    assert body["job_id"], "job_id must be non-empty"


def test_post_sources_no_auth_returns_401(no_auth_client: TestClient) -> None:
    """No Authorization header → POST /sources → 401 problem+json.

    The auth dependency resolves BEFORE the body is validated (module docstring
    of ``api/dependencies/rbac.py``, "corrected ordering note"), so the 401 would
    arrive even with an invalid body. The config is kept valid on purpose: if
    the auth layer stopped rejecting, the request would fall through to a 2xx
    instead of hiding behind a 422 (the mock raises AuthError → 401).
    """
    resp = no_auth_client.post(
        f"/collections/{_PROJECT_ID}/sources",
        json={
            "name": "Test Source",
            "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        },
        headers=_BEARER,  # header present but token rejected by mock
    )
    _assert_problem_json(resp, 401)


def test_post_sources_without_header_returns_401(client: TestClient) -> None:
    """Missing Authorization header entirely → 401 problem+json.

    Auth resolves before body validation, so the config is not what lets the
    401 through; it is kept valid so a broken auth layer shows up as a 2xx
    rather than a 422.
    """
    resp = client.post(
        f"/collections/{_PROJECT_ID}/sources",
        json={
            "name": "Test Source",
            "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        },
        # No headers → no Bearer token
    )
    assert resp.status_code == 401
    ct = resp.headers.get("content-type", "")
    assert _PROBLEM_CONTENT_TYPE in ct


def test_post_sources_viewer_returns_403(member_with_write_capability_client: TestClient) -> None:
    """A Member WITH ``gestionar_fuentes_propias`` → POST /sources → 403 problem+json.

    admin-acceso-completo-y-shell (api-endpoints §post-collections-sources): the
    subject MUST hold the permission, or the 403 does not tell the new gate (Admin
    subject) from the old one (the named permission). ``project_manager`` maps to
    a Member with all 5 platform permissions. The name is kept because the spec
    cites it.

    The 'instance' field intentionally contains the request URL (RFC 7807 §3.1).
    The security constraint is that 'detail' and 'title' MUST NOT leak role/action.
    """
    resp = member_with_write_capability_client.post(
        f"/collections/{_PROJECT_ID}/sources",
        json={
            "name": "Test Source",
            "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        },
        headers=_BEARER,
    )
    body = _assert_problem_json(resp, 403)
    # CLOSED FORM: detail and title must NOT leak role/action names.
    # NOTE: instance legitimately contains the request URL (RFC 7807 §3.1).
    detail = str(body.get("detail", "")).lower()
    title = str(body.get("title", "")).lower()
    assert "viewer" not in detail, f"403 detail must not leak role: {detail}"
    assert "write" not in detail, f"403 detail must not leak action: {detail}"
    assert "viewer" not in title, f"403 title must not leak role: {title}"
    assert "write" not in title, f"403 title must not leak action: {title}"


def test_post_sources_invalid_body_returns_422(admin_subject_client: TestClient) -> None:
    """Missing required 'name' field → 422 problem+json.

    Admin subject: the authorization dependency resolves BEFORE the body is
    validated, so a non-Admin would get 403 and never reach the 422.
    """
    client = admin_subject_client
    resp = client.post(
        f"/collections/{_PROJECT_ID}/sources",
        json={
            "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"}
        },  # name is missing
        headers=_BEARER,
    )
    _assert_problem_json(resp, 422)


def test_post_sources_invalid_config_returns_422(admin_subject_client: TestClient) -> None:
    """Invalid SourceConfig (google_drive missing folder_id) → 422 application/problem+json.

    Admin subject (api-endpoints §post-collections-sources): with any other subject
    the 403 arrives before the validation.

    B3.6 / AD-003: the SourceConfig discriminated union validates config fields.
    An invalid config raises RequestValidationError → RFC 7807 handler returns
    422 application/problem+json (design §6, spec requirement config-invalido-retorna-422-via-http).
    """
    client = admin_subject_client
    resp = client.post(
        f"/collections/{_PROJECT_ID}/sources",
        json={
            "name": "Test Source",
            "config": {"type": "google_drive"},  # folder_id is missing
        },
        headers=_BEARER,
    )
    body = _assert_problem_json(resp, 422)
    # detail should describe the validation error (field-level info is OK for 422 — not an auth oracle)
    assert body["detail"] is not None, "422 must include detail describing the validation error"


def test_post_sources_unknown_type_returns_422(admin_subject_client: TestClient) -> None:
    """Unknown source type in config → 422 application/problem+json.

    B3.6: an unknown 'type' value is rejected by the discriminated union discriminator.
    Admin subject, for the same reason as the two 422 tests above.
    """
    client = admin_subject_client
    resp = client.post(
        f"/collections/{_PROJECT_ID}/sources",
        json={
            "name": "Test Source",
            "config": {"type": "rss_feed", "url": "https://example.com/feed.xml"},
        },
        headers=_BEARER,
    )
    _assert_problem_json(resp, 422)


def test_post_sources_invisible_project_returns_403(mock_queue: _MockQueuePort) -> None:
    """Collection outside the caller's resolved set → 403 problem+json (NOT 404).

    THE CALLER IS THE ADMIN SUBJECT, ON PURPOSE (post-4R correction of
    admin-acceso-completo-y-shell, RELIABILITY-001): ``require_admin_subject()``
    checks membership in the set AND the Admin subject. With a non-Admin caller
    the 403 comes from the subject check, so this test stayed green with the
    membership check deleted. With the Admin subject, the ONLY thing that can
    produce this 403 is ``RbacService._require_collection_in_set``: being Admin
    does not bypass membership (``RbacService.authorize_admin_subject``).

    Security decision (RECONCILIATION from spec §proyecto-inexistente-retorna-404):
    RbacService gives ForbiddenError (not NotFoundError) for non-member projects.
    This is intentional: returning 404 would be an existence oracle (leaks whether
    the project exists in another org). 403 is safe — it says "you don't have
    access" without confirming existence.

    CONFIRMED: 403 is the correct status code (design §3, RECONCILIATION §5).
    """
    from mobeats_kb.api.main import app

    # Admin subject whose resolved set holds _PROJECT_ID only, NOT _OTHER_PROJECT_ID.
    claims = _make_claims(project_ids=(_PROJECT_ID,), roles={_PROJECT_ID: "org_admin"})
    mock_auth = _make_auth_mock(claims)
    mock_sm = _make_mock_sessionmaker()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    # Same wiring as ``admin_subject_client``: if membership stopped being
    # checked, the handler would run to a 201 instead of failing on a missing
    # dependency, so the red is the 403 going away and nothing else.
    app.dependency_overrides[get_sessionmaker] = lambda: mock_sm
    tc = TestClient(app, raise_server_exceptions=False)

    try:
        resp = tc.post(
            f"/collections/{_OTHER_PROJECT_ID}/sources",
            # A valid config, so that a missing membership check would show up
            # as a 201 and not as a 422. (RBAC resolves before body validation
            # anyway: see the corrected ordering note in rbac.py.)
            json={
                "name": "Invisible",
                "config": {
                    "type": "manual",
                    "filename": "a.pdf",
                    "content_type": "application/pdf",
                },
            },
            headers=_BEARER,
        )
    finally:
        app.dependency_overrides.clear()

    body = _assert_problem_json(resp, 403)
    # SECURITY: detail and title must NOT reveal that the project doesn't exist
    # vs. access denied — that would be an existence oracle.
    # NOTE: instance legitimately contains the request URL (RFC 7807 §3.1).
    detail = str(body.get("detail", "")).lower()
    title = str(body.get("title", "")).lower()
    assert "not found" not in detail, "403 detail MUST NOT say 'not found' — no existence oracle"
    assert "does not exist" not in detail, "403 detail MUST NOT reveal project non-existence"
    assert "not found" not in title


# ---------------------------------------------------------------------------
# POST /query
# ---------------------------------------------------------------------------


def test_post_query_viewer_returns_200_contract(viewer_client: TestClient) -> None:
    """Viewer can READ — query returns 200 with the real pipeline contract shape (F6).

    F6: /query now runs the real RAG pipeline (with fake adapters injected).
    The fake sessionmaker returns 0 rows from PgVectorRetrievalAdapter, so
    sources=[], confidence=0.0 (no-context path). Status is "ok" (no longer stub).

    #2b-1: the endpoint now also persists the turn, so the response carries
    ``conversation_id`` and ``message_id``. A VIEWER reaching 200 here is the
    point of design D3 — the endpoint writes and still authorizes with
    ``Action.READ``, because the row it writes is the asker's own turn. Promoting
    it to a write action would make this exact assertion fail with a 403.
    """
    resp = viewer_client.post(
        "/query",
        json={"scope_kind": "general", "question": "What is the project?"},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["status"] == "ok", f"Expected status='ok' (F6 real pipeline), got: {body['status']}"
    # sources may be empty (no chunks in mock DB); just check it's a list
    assert isinstance(body["sources"], list), (
        f"Expected sources to be a list, got: {body['sources']}"
    )
    # The two ids the turn persistence adds. Asserted as the EXACT canned values
    # so the test proves the endpoint reported what the database returned rather
    # than merely that two non-empty strings appeared.
    assert body["conversation_id"] == _MOCK_CONVERSATION_ID, (
        f"Expected the conversation id read back from the INSERT, got: {body}"
    )
    assert body["message_id"] == _MOCK_MESSAGE_ID, (
        f"Expected the turn id read back from the INSERT, got: {body}"
    )
    # Both confidence fields keep being emitted — `confidence` is deprecated but
    # api/schemas/query.py documents the exact frontend breakage if it stops.
    assert "confidence" in body
    assert "retrieval_agreement" in body


def test_post_query_no_auth_returns_401(no_auth_client: TestClient) -> None:
    """No auth → POST /query → 401 problem+json."""
    resp = no_auth_client.post(
        "/query",
        json={"scope_kind": "general", "question": "test"},
        headers=_BEARER,
    )
    _assert_problem_json(resp, 401)


# ---------------------------------------------------------------------------
# POST /documents/generate
# ---------------------------------------------------------------------------


def test_post_documents_generate_admin_subject_returns_202(
    admin_subject_client: TestClient,
) -> None:
    """Sujeto ADMIN → POST /documents/generate → 202 con job_id y status_url.

    (Reapuntado en PR2b: era ``analyst``. Ninguno de los 11 ``permission_key``
    del requerimiento nombra la generacion de documentos, asi que el endpoint
    exige el sujeto Admin — fail-closed, reversible y DECLARADO. Se midio que
    este endpoint no tiene llamador de producto: cero referencias a
    ``/documents/generate`` en ``apps/frontend/``, asi que la restriccion no
    quita nada que alguien pueda hacer hoy desde la aplicacion. Ver
    ``RbacService.authorize_admin_subject``.)
    """
    resp = admin_subject_client.post(
        "/documents/generate",
        json={"collection_id": _PROJECT_ID, "template": "report"},
        headers=_BEARER,
    )
    assert resp.status_code == 202, f"Expected 202, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "job_id" in body, f"job_id missing: {body}"
    assert "status_url" in body, f"status_url missing: {body}"
    assert body["job_id"], "job_id must be non-empty"
    assert body["status_url"].startswith("/jobs/"), (
        f"status_url must start with /jobs/, got: {body['status_url']}"
    )


def test_post_documents_generate_member_with_write_capability_returns_403(
    member_with_write_capability_client: TestClient,
) -> None:
    """Un Miembro CON capacidad de escritura → POST /documents/generate → 403.

    Es el negativo DISCRIMINANTE del test de arriba, y la eleccion del sujeto es
    la sustancia del test, no un detalle: un Miembro con los 5 permisos de
    plataforma **pasaba** el gate viejo (``Action.WRITE``) y **no pasa** el
    nuevo (sujeto Admin). Los ejes son disjuntos, asi que ningun permiso de
    plataforma acumula hasta Admin.

    Escrito con un ``viewer`` —como estaba antes— el test no probaba el gate:
    un ``viewer`` es rechazado por los DOS modelos, asi que su 403 seguia verde
    con cualquiera de ellos y el nombre del test afirmaba un eje de roles que ya
    no existe. La mutacion que lo demuestra: cambiar el gate de este endpoint
    por ``require("gestionar_fuentes_propias")`` deja este test en ROJO (403 →
    202) y habria dejado el de ``viewer`` en verde.
    """
    resp = member_with_write_capability_client.post(
        "/documents/generate",
        json={"collection_id": _PROJECT_ID, "template": "report"},
        headers=_BEARER,
    )
    body = _assert_problem_json(resp, 403)
    # CLOSED FORM: ni `detail` ni `title` nombran el sujeto ni el permiso — la
    # diferencia entre "no ves esa coleccion" y "no sos Admin" es un oraculo
    # sobre la configuracion de accesos de la organizacion.
    detail = str(body.get("detail", "")).lower()
    title = str(body.get("title", "")).lower()
    for leak in ("admin", "project_manager", "gestionar_fuentes_propias", "write"):
        assert leak not in detail, f"403 detail must not leak `{leak}`: {detail}"
        assert leak not in title, f"403 title must not leak `{leak}`: {title}"


# ---------------------------------------------------------------------------
# POST /validate/test-case
# ---------------------------------------------------------------------------


def test_post_validate_test_case_admin_subject_returns_200_contract(
    admin_subject_client: TestClient,
) -> None:
    """Sujeto ADMIN → POST /validate/test-case → 200 con la forma del pipeline (F6).

    (Reapuntado en PR2b por la misma razon que ``/documents/generate``: ningun
    ``permission_key`` lo nombra, y de ``/validate/test-case`` solo quedan
    DEFINICIONES DE TIPO en el frontend —``types/api.ts``— sin funcion cliente,
    hook ni e2e que lo invoque.)

    F6: /validate now runs the real RAG pipeline (with fake adapters injected).
    The fake LLM returns a validator tool result; status is "ok" (no longer stub).
    RECONCILIATION: response field is "is_valid" (NOT "valid" — design §2.1).
    """
    resp = admin_subject_client.post(
        "/validate/test-case",
        json={"collection_id": _PROJECT_ID, "test_case": {"steps": []}},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["status"] == "ok", f"Expected status='ok' (F6 real pipeline), got: {body}"
    # is_valid comes from the fake LLM tool result (True or None — depends on graph)
    assert "is_valid" in body, f"Expected 'is_valid' field in response, got: {body}"
    assert isinstance(body["issues"], list), f"Expected issues to be a list, got: {body['issues']}"


def test_post_validate_no_auth_returns_401(no_auth_client: TestClient) -> None:
    """No auth → POST /validate/test-case → 401 problem+json."""
    resp = no_auth_client.post(
        "/validate/test-case",
        json={"collection_id": _PROJECT_ID, "test_case": {}},
        headers=_BEARER,
    )
    _assert_problem_json(resp, 401)


# ---------------------------------------------------------------------------
# web-source-upload-and-delete — Phase 11: contract-only extension.
#
# Design §Testing Strategy #13: this suite's `_make_mock_sessionmaker` stubs
# only `fetchall() -> []` and the `client`/`viewer_client`/`no_auth_client`
# fixtures never configure `fetchone()`/`RETURNING` semantics, so it can serve
# ONLY 401/403/415/422 shape cases — every state/ordering assertion for these
# 3 routes already lives on real Postgres in
# tests/unit/test_formats_endpoint.py, tests/integration/test_upload_source_endpoint.py,
# tests/integration/test_delete_source_endpoint.py, and
# tests/integration/test_ingest_delete_race.py (Suggested Work Units 1-3).
# The existing create-source suite above stays untouched (the compat proof).
# ---------------------------------------------------------------------------


def _multipart_upload(
    tc: TestClient,
    *,
    name: str = "Test Upload",
    content_type: str = "application/pdf",
    include_file: bool = True,
    headers: dict[str, str] | None = None,
) -> Any:
    data = {"name": name, "content_type": content_type}
    files: dict[str, Any] = (
        {"file": ("doc.pdf", b"%PDF-1.4 fake content", "application/pdf")}
        if include_file
        # A part that is NOT "file" still forces a genuine multipart body
        # (Content-Type: multipart/form-data; boundary=...) without a "file"
        # part — proving the 422 path, not an unrelated 415/400.
        else {"unrelated": (None, "placeholder")}
    )
    return tc.post(
        f"/collections/{_PROJECT_ID}/sources/upload",
        data=data,
        files=files,
        headers=headers if headers is not None else _BEARER,
    )


def test_post_sources_upload_no_auth_returns_401(no_auth_client: TestClient) -> None:
    """No valid JWT → POST .../sources/upload → 401 problem+json.

    The auth dependency (``require_admin_subject()``) resolves before the
    handler body runs, and the handler takes a bare ``Request`` and parses the
    multipart itself, so a 401 short-circuits before any multipart body is
    ever read.
    """
    resp = _multipart_upload(no_auth_client)
    _assert_problem_json(resp, 401)


def test_post_sources_upload_viewer_returns_403(viewer_client: TestClient) -> None:
    """A Member without permissions (``viewer``) → POST .../sources/upload → 403.

    The route demands the Admin subject (``require_admin_subject()``).
    """
    resp = _multipart_upload(viewer_client)
    body = _assert_problem_json(resp, 403)
    detail = str(body.get("detail", "")).lower()
    title = str(body.get("title", "")).lower()
    assert "viewer" not in detail, f"403 detail must not leak role: {detail}"
    assert "write" not in detail, f"403 detail must not leak action: {detail}"
    assert "viewer" not in title
    assert "write" not in title


def test_post_sources_upload_unsupported_content_type_returns_415(
    admin_subject_client: TestClient,
) -> None:
    """A content_type not in the parser registry → 415, not the 500 catch-all.

    The Admin subject passes the gate and reaches the content_type check (5b in
    the handler) against the REAL injected `get_parser_factory()` registry
    (never overridden by this suite's client fixtures).
    """
    resp = _multipart_upload(admin_subject_client, content_type="application/x-totally-bogus")
    _assert_problem_json(resp, 415)


def test_post_sources_upload_missing_file_part_returns_422(
    admin_subject_client: TestClient,
) -> None:
    """A well-formed multipart body missing the 'file' part → 422, not 500 (Admin subject)."""
    resp = _multipart_upload(admin_subject_client, include_file=False)
    _assert_problem_json(resp, 422)


def test_delete_source_no_auth_returns_401(no_auth_client: TestClient) -> None:
    """No valid JWT → DELETE .../sources/{id} → 401 problem+json."""
    resp = no_auth_client.delete(
        f"/collections/{_PROJECT_ID}/sources/{uuid.uuid4()}",
        headers=_BEARER,
    )
    _assert_problem_json(resp, 401)


def test_delete_source_analyst_returns_403(client: TestClient) -> None:
    """Analyst role (WRITE, not DELETE) → DELETE .../sources/{id} → 403.

    El borrado exige el SUJETO Admin (hueco declarado): ningun permiso de
    plataforma alcanza, por muchos que tenga. No es "un tier mas abajo" — es el
    eje equivocado.
    """
    resp = client.delete(
        f"/collections/{_PROJECT_ID}/sources/{uuid.uuid4()}",
        headers=_BEARER,
    )
    body = _assert_problem_json(resp, 403)
    detail = str(body.get("detail", "")).lower()
    title = str(body.get("title", "")).lower()
    assert "analyst" not in detail
    assert "delete" not in detail
    assert "analyst" not in title
    assert "delete" not in title


def test_get_formats_no_auth_returns_401(no_auth_client: TestClient) -> None:
    """No valid JWT → GET .../sources/formats → 401 problem+json."""
    resp = no_auth_client.get(
        f"/collections/{_PROJECT_ID}/sources/formats",
        headers=_BEARER,
    )
    _assert_problem_json(resp, 401)


# ---------------------------------------------------------------------------
# source-duplicate-detection — Commit B: POST /collections/{id}/sources 409 conflict
# (real Postgres).
#
# `_make_mock_sessionmaker`'s `client`/`viewer_client`/`no_auth_client` fixtures
# above (Design §Testing Strategy #13) cannot express "an existing source
# already occupies this name" — there is nothing to seed. These tests need a
# REAL row to conflict against, so they get their own real-Postgres fixture,
# following the exact pattern of `upload_client` in
# tests/integration/test_upload_source_endpoint.py.
# ---------------------------------------------------------------------------

_DUP_PG_IMAGE = "pgvector/pgvector:pg16"
_DUP_OWNER_USER = "postgres"
_DUP_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DUP_DB_NAME = "mobeats_kb"
_DUP_APP_USER = "mobeats_app"
_DUP_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_DUP_ORG_ID = str(uuid.uuid4())
_DUP_PROJECT_ID = str(uuid.uuid4())


async def _seed_dup_tenant(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _DUP_ORG_ID}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": _DUP_ORG_ID, "n": "Org Dup"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": _DUP_PROJECT_ID, "org": _DUP_ORG_ID, "n": "Project Dup"},
            )
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def dup_pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_DUP_PG_IMAGE,
        owner_user=_DUP_OWNER_USER,
        owner_password=_DUP_OWNER_PASSWORD,
        db_name=_DUP_DB_NAME,
    ) as endpoint:
        owner_url = endpoint.owner_url()
        run_alembic_upgrade(owner_url)
        asyncio.run(_seed_dup_tenant(owner_url))
        yield endpoint


@pytest.fixture(scope="module")
def dup_app_engine_url(dup_pg_container: PostgresEndpoint) -> str:
    return dup_pg_container.async_url(_DUP_APP_USER, _DUP_APP_PASSWORD)


@pytest.fixture
async def dup_app_conn(dup_app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(dup_app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _dup_set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


async def _seed_dup_source(conn: AsyncConnection, *, name: str) -> str:
    """Insert an active `manual` source directly and return its canonical id."""
    source_id = str(uuid.uuid4())
    source = Source(
        id=SourceId(source_id),
        org_id=OrgId(_DUP_ORG_ID),
        project_id=CollectionId(_DUP_PROJECT_ID),
        name=name,
        source_type=SourceType.MANUAL,
        config={"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        created_at=datetime.now(UTC),
    )
    async with conn.begin():
        await _dup_set_org(conn, _DUP_ORG_ID)
        await SQLASourceRepository(conn).insert(source)
    return source_id


async def _count_dup_sources_named(conn: AsyncConnection, name: str) -> int:
    async with conn.begin():
        await _dup_set_org(conn, _DUP_ORG_ID)
        return (
            await conn.execute(
                sa.text(
                    "SELECT count(*) FROM sources WHERE collection_id = :pid "
                    "AND lower(btrim(name)) = lower(btrim(:name)) AND deleted_at IS NULL"
                ),
                {"pid": _DUP_PROJECT_ID, "name": name},
            )
        ).scalar_one()


async def _fetch_dup_source_name(conn: AsyncConnection, source_id: str) -> str:
    async with conn.begin():
        await _dup_set_org(conn, _DUP_ORG_ID)
        return (
            await conn.execute(
                sa.text("SELECT name FROM sources WHERE id = :id"), {"id": source_id}
            )
        ).scalar_one()


@pytest.fixture
def dup_client(dup_app_engine_url: str) -> Iterator[tuple[TestClient, _MockQueuePort]]:
    """TestClient wired to a REAL sessionmaker + Admin-subject claims scoped to `_DUP_PROJECT_ID`.

    ``org_admin`` (the Admin subject): creating a source is Admin-only
    (api-endpoints §post-collections-sources).
    """
    from mobeats_kb.api.main import app

    engine = create_async_engine(dup_app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    queue = _MockQueuePort()
    claims = _make_claims(
        project_ids=(_DUP_PROJECT_ID,), roles={_DUP_PROJECT_ID: "org_admin"}, org_id=_DUP_ORG_ID
    )
    mock_auth = _make_auth_mock(claims)

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: queue
    app.dependency_overrides[get_sessionmaker] = lambda: sm

    tc = TestClient(app, raise_server_exceptions=False)
    try:
        yield tc, queue
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def _dup_manual_config(filename: str = "b.pdf") -> dict[str, Any]:
    return {"type": "manual", "filename": filename, "content_type": "application/pdf"}


async def test_post_sources_duplicate_name_returns_409_conflict_contract(
    dup_client: tuple[TestClient, _MockQueuePort], dup_app_conn: AsyncConnection
) -> None:
    """An active "Informe" exists; POST with "informe" (same normalized name) and no
    resolution confirmation -> 409 with the full conflict contract, no new row.
    """
    client, queue = dup_client
    existing_id = await _seed_dup_source(dup_app_conn, name="Informe")

    resp = client.post(
        f"/collections/{_DUP_PROJECT_ID}/sources",
        json={"name": "informe", "config": _dup_manual_config()},
        headers=_BEARER,
    )
    assert resp.status_code == 409, resp.text
    assert "application/problem+json" in resp.headers.get("content-type", "")
    body = resp.json()
    assert body["type"] == "https://mobeats.io/problems/duplicate-source-name"
    assert body["status"] == 409
    assert body["existing_source_id"] == existing_id
    assert body["existing_source_type"] == "manual"
    assert body["overwrite_available"] is False, "JSON path MUST NEVER offer overwrite (D6)"
    # The suggestion echoes the CALLER's typed casing/spacing ("informe", not
    # the stored row's "Informe") — the user is naming THEIR new source, so
    # the candidate is built from their own input, re-validated by the same
    # find_active_by_name (design.md D5).
    assert body["suggested_name"] == "informe (2)"
    assert queue.calls == [], "a conflict must never enqueue a job"
    assert await _count_dup_sources_named(dup_app_conn, "Informe") == 1, (
        "a conflict must not persist a new row"
    )


async def test_post_sources_suffix_confirmation_creates_with_transformed_name(
    dup_client: tuple[TestClient, _MockQueuePort], dup_app_conn: AsyncConnection
) -> None:
    """Confirming the suggested suffix is just a normal create with `name = suggested_name`."""
    client, queue = dup_client
    await _seed_dup_source(dup_app_conn, name="Reporte Suffix")

    conflict = client.post(
        f"/collections/{_DUP_PROJECT_ID}/sources",
        json={"name": "Reporte Suffix", "config": _dup_manual_config()},
        headers=_BEARER,
    )
    assert conflict.status_code == 409, conflict.text
    suggested = conflict.json()["suggested_name"]
    assert suggested == "Reporte Suffix (2)"

    resubmit = client.post(
        f"/collections/{_DUP_PROJECT_ID}/sources",
        json={"name": suggested, "config": _dup_manual_config()},
        headers=_BEARER,
    )
    assert resubmit.status_code == 201, resubmit.text
    body = resubmit.json()
    assert body["status"] == "queued"
    assert len(queue.calls) == 1
    assert queue.calls[0]["payload"]["source_id"] == body["source_id"]

    persisted_name = await _fetch_dup_source_name(dup_app_conn, body["source_id"])
    assert persisted_name == suggested


async def test_post_sources_conflict_never_offers_overwrite(
    dup_client: tuple[TestClient, _MockQueuePort], dup_app_conn: AsyncConnection
) -> None:
    """A JSON-path conflict MUST report `overwrite_available: false`, and an
    overwrite confirmation smuggled into the JSON body MUST be rejected —
    never reusing the existing `source_id`, never enqueuing against it
    (spec api-endpoints post-projects-sources, task 2.4b).
    """
    client, queue = dup_client
    existing_id = await _seed_dup_source(dup_app_conn, name="Never Overwrite")

    resp = client.post(
        f"/collections/{_DUP_PROJECT_ID}/sources",
        json={
            "name": "Never Overwrite",
            "config": _dup_manual_config(),
            # CreateSourceRequest declares NO overwrite field — pydantic's
            # default extra="ignore" silently drops this. The point of this
            # test is to LOCK IN that silent drop as a verified guarantee,
            # not an accident a future change could undo unnoticed.
            "overwrite_source_id": existing_id,
            "confirm_overwrite": True,
        },
        headers=_BEARER,
    )
    assert resp.status_code == 409, resp.text
    body = resp.json()
    assert body["overwrite_available"] is False
    assert body["existing_source_id"] == existing_id

    assert queue.calls == [], "an overwrite confirmation via JSON must never enqueue a job"
    assert await _count_dup_sources_named(dup_app_conn, "Never Overwrite") == 1, (
        "no new row must be created and the existing row must remain the only match"
    )


# ---------------------------------------------------------------------------
# source-duplicate-detection — Commit D1b: `politica-de-resolucion-por-tipo`
# on the JSON endpoint stays suffix-only regardless of the conflicting type
# (design.md D6, decision 4) — D1b makes overwrite REAL on the multipart
# endpoint only; this endpoint's own conflict branch is untouched by D1b.
# ---------------------------------------------------------------------------


async def test_json_manual_conflict_offers_suffix_only(
    dup_client: tuple[TestClient, _MockQueuePort], dup_app_conn: AsyncConnection
) -> None:
    """The conflicting source IS `manual` — on the multipart endpoint this
    would offer overwrite (D1b); on THIS JSON endpoint it still MUST offer
    only the suffix (design.md D6: no bytes transported, no content to
    overwrite with, even for a manual/manual conflict).
    """
    client, queue = dup_client
    await _seed_dup_source(dup_app_conn, name="Json Manual Conflict")

    resp = client.post(
        f"/collections/{_DUP_PROJECT_ID}/sources",
        json={"name": "Json Manual Conflict", "config": _dup_manual_config()},
        headers=_BEARER,
    )
    assert resp.status_code == 409, resp.text
    body = resp.json()
    assert body["existing_source_type"] == "manual"
    assert body["overwrite_available"] is False, (
        "the JSON endpoint never offers overwrite, even for a manual/manual conflict (D6)"
    )
    assert body["suggested_name"] == "Json Manual Conflict (2)"
    assert queue.calls == []


async def test_non_manual_conflict_offers_suffix_only(
    dup_client: tuple[TestClient, _MockQueuePort], dup_app_conn: AsyncConnection
) -> None:
    """The conflicting source is NOT `manual` (e.g. `google_drive`) — suffix
    only, same as every other JSON-path conflict (design.md D6).
    """
    client, queue = dup_client
    name = f"Non Manual Conflict {uuid.uuid4().hex[:8]}"
    existing_id = str(uuid.uuid4())
    other_source = Source(
        id=SourceId(existing_id),
        org_id=OrgId(_DUP_ORG_ID),
        project_id=CollectionId(_DUP_PROJECT_ID),
        name=name,
        source_type=SourceType.GOOGLE_DRIVE,
        config={"type": "google_drive", "folder_id": "abc123"},
        created_at=datetime.now(UTC),
    )
    async with dup_app_conn.begin():
        await _dup_set_org(dup_app_conn, _DUP_ORG_ID)
        await SQLASourceRepository(dup_app_conn).insert(other_source)

    resp = client.post(
        f"/collections/{_DUP_PROJECT_ID}/sources",
        json={"name": name, "config": {"type": "google_drive", "folder_id": "xyz"}},
        headers=_BEARER,
    )
    assert resp.status_code == 409, resp.text
    body = resp.json()
    assert body["existing_source_id"] == existing_id
    assert body["existing_source_type"] == "google_drive"
    assert body["overwrite_available"] is False
    assert body["suggested_name"] == f"{name} (2)"
    assert queue.calls == []
