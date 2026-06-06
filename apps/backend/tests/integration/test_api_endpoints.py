"""Integration tests for the 4 PRD endpoints (B3.2, Fase 3.5).

TestClient over the REAL production app (api/main.py) with:
  - Mock AuthPort injected via dependency_overrides (JWT validation skipped;
    test-controlled Claims injected directly)
  - Mock QueuePort injected via dependency_overrides (no Valkey needed)

ALL error responses MUST be application/problem+json with EXACTLY the 5 RFC 7807
fields: {"type", "title", "status", "detail", "instance"} — closed form, no leaks.

Reconciliation applied (design §2.1 is source of truth):
  - POST /sources: 201 + {source_id, job_id, status="queued"}
  - POST /query: 200 + {answer: null, sources: [], status: "not_implemented_until_b5"}
  - POST /validate/test-case: 200 + {is_valid: null, issues: [], status: "not_implemented_until_b5"}
  - POST /documents/generate: 202 + {job_id, status_url}
  - invisible project (non-member): 403 (NOT 404 — security decision, no existence oracle)

Traces to:
  spec api-endpoints (all scenarios, post-reconciliation)
  design §2.1/§2.2/§3 (require factory, response shapes)
  tasks.md Fase 3 (3.5)
"""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port, get_queue_port
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.queue_port import QueuePort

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

    sources.py (B3.11) now calls ``Depends(get_sessionmaker)`` to INSERT the Source
    row before enqueueing. Unit/integration tests that mock auth + queue but have no
    testcontainer must also override ``get_sessionmaker`` with a mock that accepts
    the INSERT without opening a real Postgres connection.

    The mock mimics the async context-manager protocol used in sources.py:
        async with sm() as session:
            async with session.begin():
                conn = await session.connection()
                await conn.execute(...)
    All awaitable calls are no-ops; ``execute`` returns a MagicMock (ignored).
    """
    mock_conn = AsyncMock()
    mock_conn.execute = AsyncMock()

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


@pytest.fixture
def client(mock_queue: _MockQueuePort) -> TestClient:
    """TestClient with analyst claims + mock QueuePort + mock sessionmaker. No real Valkey/Postgres."""
    from mobeats_kb.api.main import app

    analyst_claims = _make_claims()
    mock_auth = _make_auth_mock(analyst_claims)
    mock_sm = _make_mock_sessionmaker()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    app.dependency_overrides[get_sessionmaker] = lambda: mock_sm
    tc = TestClient(app, raise_server_exceptions=False)
    yield tc
    app.dependency_overrides.clear()


@pytest.fixture
def viewer_client(mock_queue: _MockQueuePort) -> TestClient:
    """TestClient with viewer claims (READ only)."""
    from mobeats_kb.api.main import app

    viewer_claims = _make_claims(roles={_PROJECT_ID: "viewer"})
    mock_auth = _make_auth_mock(viewer_claims)
    mock_sm = _make_mock_sessionmaker()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    app.dependency_overrides[get_sessionmaker] = lambda: mock_sm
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
# POST /projects/{project_id}/sources
# ---------------------------------------------------------------------------


def test_post_sources_analyst_returns_201(client: TestClient) -> None:
    """Analyst role → POST /sources → 201 with {source_id, job_id, status='queued'}.

    RECONCILIATION: response is 201 + body with source_id, job_id, status="queued"
    (NOT 202+status_url — design §2.1 is the source of truth).
    """
    resp = client.post(
        f"/projects/{_PROJECT_ID}/sources",
        json={"name": "Test Source", "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"}},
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

    B3.6 update: config must be a valid SourceConfig to avoid early 422.
    Auth dependency runs after body validation — use a valid config so the
    request reaches the auth layer (where the mock raises AuthError → 401).
    """
    resp = no_auth_client.post(
        f"/projects/{_PROJECT_ID}/sources",
        json={"name": "Test Source", "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"}},
        headers=_BEARER,  # header present but token rejected by mock
    )
    _assert_problem_json(resp, 401)


def test_post_sources_without_header_returns_401(client: TestClient) -> None:
    """Missing Authorization header entirely → 401 problem+json.

    B3.6 update: config must be a valid SourceConfig to avoid early 422.
    """
    resp = client.post(
        f"/projects/{_PROJECT_ID}/sources",
        json={"name": "Test Source", "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"}},
        # No headers → no Bearer token
    )
    assert resp.status_code == 401
    ct = resp.headers.get("content-type", "")
    assert _PROBLEM_CONTENT_TYPE in ct


def test_post_sources_viewer_returns_403(viewer_client: TestClient) -> None:
    """Viewer role → POST /sources (WRITE) → 403 problem+json.

    The 'instance' field intentionally contains the request URL (RFC 7807 §3.1).
    The security constraint is that 'detail' and 'title' MUST NOT leak role/action.

    B3.6 update: config must be a valid SourceConfig. Body validation runs
    before RBAC — use a valid config so the request reaches the RBAC layer.
    """
    resp = viewer_client.post(
        f"/projects/{_PROJECT_ID}/sources",
        json={"name": "Test Source", "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"}},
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


def test_post_sources_invalid_body_returns_422(client: TestClient) -> None:
    """Missing required 'name' field → 422 problem+json."""
    resp = client.post(
        f"/projects/{_PROJECT_ID}/sources",
        json={"config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"}},  # name is missing
        headers=_BEARER,
    )
    _assert_problem_json(resp, 422)


def test_post_sources_invalid_config_returns_422(client: TestClient) -> None:
    """Invalid SourceConfig (google_drive missing folder_id) → 422 application/problem+json.

    B3.6 / AD-003: the SourceConfig discriminated union validates config fields.
    An invalid config raises RequestValidationError → RFC 7807 handler returns
    422 application/problem+json (design §6, spec requirement config-invalido-retorna-422-via-http).
    """
    resp = client.post(
        f"/projects/{_PROJECT_ID}/sources",
        json={
            "name": "Test Source",
            "config": {"type": "google_drive"},  # folder_id is missing
        },
        headers=_BEARER,
    )
    body = _assert_problem_json(resp, 422)
    # detail should describe the validation error (field-level info is OK for 422 — not an auth oracle)
    assert body["detail"] is not None, "422 must include detail describing the validation error"


def test_post_sources_unknown_type_returns_422(client: TestClient) -> None:
    """Unknown source type in config → 422 application/problem+json.

    B3.6: an unknown 'type' value is rejected by the discriminated union discriminator.
    """
    resp = client.post(
        f"/projects/{_PROJECT_ID}/sources",
        json={
            "name": "Test Source",
            "config": {"type": "rss_feed", "url": "https://example.com/feed.xml"},
        },
        headers=_BEARER,
    )
    _assert_problem_json(resp, 422)


def test_post_sources_invisible_project_returns_403(mock_queue: _MockQueuePort) -> None:
    """project_id not in user's project_ids → 403 problem+json (NOT 404).

    Security decision (RECONCILIATION from spec §proyecto-inexistente-retorna-404):
    RbacService gives ForbiddenError (not NotFoundError) for non-member projects.
    This is intentional: returning 404 would be an existence oracle (leaks whether
    the project exists in another org). 403 is safe — it says "you don't have
    access" without confirming existence.

    CONFIRMED: 403 is the correct status code (design §3, RECONCILIATION §5).
    """
    from mobeats_kb.api.main import app

    # User is only a member of _PROJECT_ID, NOT _OTHER_PROJECT_ID
    claims = _make_claims(project_ids=(_PROJECT_ID,), roles={_PROJECT_ID: "analyst"})
    mock_auth = _make_auth_mock(claims)

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_queue_port] = lambda: mock_queue
    tc = TestClient(app, raise_server_exceptions=False)

    try:
        resp = tc.post(
            f"/projects/{_OTHER_PROJECT_ID}/sources",
            # B3.6 update: config must be valid SourceConfig so body validation
            # passes and the request reaches the RBAC layer (non-member → 403).
            json={"name": "Invisible", "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"}},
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
    assert "not found" not in detail, (
        "403 detail MUST NOT say 'not found' — no existence oracle"
    )
    assert "does not exist" not in detail, (
        "403 detail MUST NOT reveal project non-existence"
    )
    assert "not found" not in title


# ---------------------------------------------------------------------------
# POST /query
# ---------------------------------------------------------------------------


def test_post_query_viewer_returns_200_contract(viewer_client: TestClient) -> None:
    """Viewer can READ — query returns 200 with the stable contract shape.

    RECONCILIATION: request field is "question" (NOT "query_text" — design §2.1).
    Response shape: {answer: null, sources: [], status: "not_implemented_until_b5"}.
    """
    resp = viewer_client.post(
        "/query",
        json={"project_id": _PROJECT_ID, "question": "What is the project?"},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["answer"] is None, f"Expected answer=None in B3, got: {body['answer']}"
    assert body["sources"] == [], f"Expected sources=[] in B3, got: {body['sources']}"
    assert body["status"] == "not_implemented_until_b5", (
        f"Expected status='not_implemented_until_b5', got: {body['status']}"
    )


def test_post_query_no_auth_returns_401(no_auth_client: TestClient) -> None:
    """No auth → POST /query → 401 problem+json."""
    resp = no_auth_client.post(
        "/query",
        json={"project_id": _PROJECT_ID, "question": "test"},
        headers=_BEARER,
    )
    _assert_problem_json(resp, 401)


# ---------------------------------------------------------------------------
# POST /documents/generate
# ---------------------------------------------------------------------------


def test_post_documents_generate_analyst_returns_202(client: TestClient) -> None:
    """Analyst → POST /documents/generate → 202 with job_id and status_url."""
    resp = client.post(
        "/documents/generate",
        json={"project_id": _PROJECT_ID, "template": "report"},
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


def test_post_documents_generate_viewer_returns_403(viewer_client: TestClient) -> None:
    """Viewer → POST /documents/generate (WRITE) → 403 problem+json."""
    resp = viewer_client.post(
        "/documents/generate",
        json={"project_id": _PROJECT_ID, "template": "report"},
        headers=_BEARER,
    )
    body = _assert_problem_json(resp, 403)
    # CLOSED FORM: detail and title must NOT leak role/action names.
    detail = str(body.get("detail", "")).lower()
    title = str(body.get("title", "")).lower()
    assert "viewer" not in detail, f"403 detail must not leak role: {detail}"
    assert "write" not in detail, f"403 detail must not leak action: {detail}"
    assert "viewer" not in title
    assert "write" not in title


# ---------------------------------------------------------------------------
# POST /validate/test-case
# ---------------------------------------------------------------------------


def test_post_validate_test_case_analyst_returns_200_contract(client: TestClient) -> None:
    """Analyst → POST /validate/test-case → 200 with is_valid=None contract.

    RECONCILIATION: response field is "is_valid" (NOT "valid" — design §2.1).
    Response shape: {is_valid: null, issues: [], status: "not_implemented_until_b5"}.
    """
    resp = client.post(
        "/validate/test-case",
        json={"project_id": _PROJECT_ID, "test_case": {"steps": []}},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["is_valid"] is None, (
        f"Expected is_valid=None in B3 (RECONCILIATION: not 'valid'), got: {body}"
    )
    assert body["issues"] == [], f"Expected issues=[] in B3, got: {body['issues']}"
    assert body["status"] == "not_implemented_until_b5", (
        f"Expected status='not_implemented_until_b5', got: {body['status']}"
    )


def test_post_validate_no_auth_returns_401(no_auth_client: TestClient) -> None:
    """No auth → POST /validate/test-case → 401 problem+json."""
    resp = no_auth_client.post(
        "/validate/test-case",
        json={"project_id": _PROJECT_ID, "test_case": {}},
        headers=_BEARER,
    )
    _assert_problem_json(resp, 401)
