"""Unit tests for RFC 7807 error handlers (B3.1 — Fase 2.1, RED first).

ALL tests in this file verify that error responses use RFC 7807
``application/problem+json`` format with the required fields
(type / title / status / detail / instance).

The handlers under test live in ``api/error_handlers.py``. B2 emits
``{"detail": "..."}`` plain JSON. These tests MUST FAIL (RED) until the
handlers are migrated to RFC 7807 in task 2.2.

After task 2.2 these tests are the GREEN gate.

Traces to: spec ``fastapi-rfc7807`` (all scenarios), design §1.2.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
from mobeats_kb.ports.auth_port import AuthPort, Claims
from tests.conftest import make_identity_override

# ---------------------------------------------------------------------------
# App fixture shared across all tests
# ---------------------------------------------------------------------------

PROBLEM_CONTENT_TYPE = "application/problem+json"


def _make_claims(
    *,
    sub: str = "user-1",
    org_id: str = "550e8400-e29b-41d4-a716-446655440000",
    project_ids: tuple[str, ...] = ("6ba7b810-9dad-11d1-80b4-00c04fd430c8",),
    roles: dict[str, str] | None = None,
    jti: str = "jti-1",
    exp: int = 9999999999,
) -> Claims:
    return Claims(
        sub=sub,
        org_id=org_id,
        project_ids=project_ids,
        roles=roles if roles is not None else {"proj-A": "analyst"},
        jti=jti,
        exp=exp,
    )


@pytest.fixture
def mock_auth() -> AsyncMock:
    return AsyncMock(spec=AuthPort)


@pytest.fixture
def app(mock_auth: AsyncMock) -> FastAPI:
    """Minimal FastAPI test app with: protected endpoint, forbidden endpoint,
    a 422-triggering endpoint (POST with a required body field), a 500-triggering
    endpoint, and a dummy endpoint that raises HTTPException(403) with a sensitive
    detail — used to test E2E leak-closure via _http_exception_handler (Finding 6).
    """
    from fastapi import HTTPException
    from pydantic import BaseModel

    test_app = FastAPI()
    register_exception_handlers(test_app)

    class _Body(BaseModel):
        required_field: str  # missing → 422

    @test_app.get("/protected")
    async def protected(claims: Claims = Depends(get_current_claims)) -> dict[str, str]:
        return {"ok": "true"}

    @test_app.get("/forbidden")
    async def forbidden(claims: Claims = Depends(get_current_claims)) -> dict[str, str]:
        raise ForbiddenError("role viewer cannot delete in proj-A")

    @test_app.post("/with-body")
    async def with_body(body: _Body) -> dict[str, str]:
        return {"field": body.required_field}

    @test_app.get("/boom")
    async def boom() -> None:  # type: ignore[return]
        raise RuntimeError("Something went very wrong internally")

    # web-source-upload-and-delete (413 whitelist + StorageError catch-all):
    # a StorageError raised by the upload/delete endpoints must render the
    # generic 500 RFC7807 problem via the Exception catch-all — never the
    # StarletteHTTPException path's title="HTTP Error" fallback.
    @test_app.get("/storage-boom")
    async def storage_boom() -> None:  # type: ignore[return]
        from mobeats_kb.ports.storage_port import StorageError

        raise StorageError("MinIO connection refused at internal-host:9000")

    # Finding 6: dummy endpoint that raises HTTPException(403) with a sensitive detail
    # (ONLY in the test app — never in production).  Exercises _http_exception_handler
    # via the full HTTP stack so the oracle-closure is end-to-end, not just unit.
    @test_app.get("/rbac-http-403")
    async def rbac_http_403(
        claims: Claims = Depends(get_current_claims),
    ) -> dict[str, str]:
        raise HTTPException(
            403,
            detail="user X lacks DELETE on project secret-9f3",
        )

    # conversation-hard-delete, U4: a bare HTTPException(409) for comparison —
    # the turn_index double-submit conflict on POST /query goes through this
    # exact path (inline `except ConversationTurnConflictError: raise
    # HTTPException(409, ...)`), so its `type` is ALWAYS "about:blank".
    @test_app.get("/bare-409")
    async def bare_409() -> dict[str, str]:
        raise HTTPException(409, detail="a turn with this turn_index already exists")

    # A conversation hard-deleted mid-generation (SQLSTATE 23503 on the
    # composite FK). Deliberately NOT caught inline anywhere in this fixture
    # app — the same shape query.py's real router leaves it in, so the
    # DEDICATED handler registered by register_exception_handlers is what
    # answers, exactly like DuplicateSourceNameError / StaleOverwriteConflictError.
    @test_app.get("/conversation-vanished")
    async def conversation_vanished() -> None:  # type: ignore[return]
        from mobeats_kb.ports.conversation_repository_port import (
            ConversationVanishedError,
        )

        raise ConversationVanishedError(
            "the parent conversation was hard-deleted before the turn INSERT"
        )

    # consulta-multi-area-coleccion, unit 1.6: a follow-up whose persisted
    # selection kept no available part. Raised with an internal reason that
    # MUST NOT reach the body.
    @test_app.get("/scope-revoked")
    async def scope_revoked() -> None:  # type: ignore[return]
        from mobeats_kb.application.services.rbac import ScopeRevokedError

        raise ScopeRevokedError("area 9f3 lost confidencial for user X")

    # An Area that cannot be deleted (areas-eliminar-y-ordenar, D2). Raised
    # uncaught, as the real DELETE /areas/{area_id} leaves it, so the DEDICATED
    # handler registered by register_exception_handlers is what answers.
    @test_app.get("/area-in-use/{code}")
    async def area_in_use(code: str) -> None:  # type: ignore[return]
        from mobeats_kb.application.services.area_deletion import (
            AreaInUseCode,
            AreaInUseError,
        )

        raise AreaInUseError(AreaInUseCode(code))

    # A Drive link rejected by PUT .../folders/{sensitivity}/link
    # (lote-chico-rutas-y-errores, U5). Raised uncaught, as the real router
    # leaves it, so the DEDICATED handler is what answers.
    @test_app.get("/drive-link-rejected/{code}")
    async def drive_link_rejected(code: str) -> None:  # type: ignore[return]
        from mobeats_kb.application.services.drive_link_rejection import (
            DriveLinkRejectedCode,
            DriveLinkRejectedError,
        )

        raise DriveLinkRejectedError(DriveLinkRejectedCode(code))

    # A Drive folder already linked to another folder of the org
    # (vincular-carpeta-mensaje-de-duplicado). `/known` carries the place where
    # it is linked; `/unknown` is the race in which the lookup found nothing.
    @test_app.get("/drive-folder-already-linked/{variant}")
    async def drive_folder_already_linked(variant: str) -> None:  # type: ignore[return]
        from mobeats_kb.application.services.drive_folder_link import (
            DriveFolderAlreadyLinkedError,
        )

        if variant == "known":
            raise DriveFolderAlreadyLinkedError(area_name="Ventas", sensitivity="confidencial")
        raise DriveFolderAlreadyLinkedError(area_name=None, sensitivity=None)

    # A user-management rejection (usuarios-invitacion-y-borrado, D3). Raised
    # uncaught, as the real /users routes leave it. EVERY extension value is
    # passed for EVERY code, so a handler that decided the members by presence
    # instead of by `code` would leak them onto the wrong rows of the table.
    @test_app.get("/user-management-error/{code}")
    async def user_management_error(code: str) -> None:  # type: ignore[return]
        from mobeats_kb.application.services.user_management_errors import (
            UserManagementError,
            UserManagementErrorCode,
        )

        raise UserManagementError(
            UserManagementErrorCode(code),
            allowed_domains=("tekiio.com", "tekiio.com.ar"),
            retry_after_seconds=50,
        )

    # The same rejection on a path that carries a user id, for an email the
    # caller sent: neither may come back in any member.
    @test_app.post("/users-fixture/{user_id}/invitation")
    async def user_management_error_with_id(user_id: str) -> None:  # type: ignore[return]
        from mobeats_kb.application.services.user_management_errors import (
            UserManagementError,
            UserManagementErrorCode,
        )

        del user_id
        raise UserManagementError(
            UserManagementErrorCode.EMAIL_DOMAIN_NOT_ALLOWED, allowed_domains=("tekiio.com",)
        )

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    return test_app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


_VALID_BEARER = {"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.payload.sig"}


# ---------------------------------------------------------------------------
# Helper to assert problem+json shape
# ---------------------------------------------------------------------------


def _assert_problem_json(response: Any, expected_status: int) -> dict[str, Any]:
    """Assert Content-Type contains application/problem+json and return parsed body."""
    assert expected_status == response.status_code, (
        f"Expected status {expected_status}, got {response.status_code}. Body: {response.text}"
    )
    content_type = response.headers.get("content-type", "")
    assert PROBLEM_CONTENT_TYPE in content_type, (
        f"Expected Content-Type to contain '{PROBLEM_CONTENT_TYPE}', "
        f"got '{content_type}'. Body: {response.text}"
    )
    body = response.json()
    return body


# ---------------------------------------------------------------------------
# 401 — auth errors
# ---------------------------------------------------------------------------


def test_401_returns_problem_json(client: TestClient, mock_auth: AsyncMock) -> None:
    """AuthenticationError → 401 with application/problem+json Content-Type."""
    mock_auth.verify_token.side_effect = AuthenticationError("bad signature")
    body = _assert_problem_json(
        client.get("/protected", headers=_VALID_BEARER), expected_status=401
    )
    assert "type" in body
    assert "title" in body
    assert "status" in body
    assert body["status"] == 401


def test_401_has_www_authenticate_header(client: TestClient, mock_auth: AsyncMock) -> None:
    """401 response MUST carry WWW-Authenticate: Bearer (RFC 6750)."""
    mock_auth.verify_token.side_effect = AuthenticationError("expired")
    response = client.get("/protected", headers=_VALID_BEARER)
    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


def test_auth_401_body_does_not_leak_reason(client: TestClient, mock_auth: AsyncMock) -> None:
    """Multiple AuthError causes → ALL return same generic detail (no oracle).

    The spec requires: detail == "Invalid or missing credentials" regardless of
    the internal reason (expired, revoked, bad signature, …).

    CLOSED-FORM assertion (Finding 1): the body MUST have EXACTLY the 5 RFC 7807
    fields — no more, no less.  A handler that added an extra field (e.g. a future
    ``reason`` or ``jti`` field) would FAIL this test while passing the old
    ``.get()`` check.
    """
    generic_detail = "Invalid or missing credentials"
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    causes = [
        AuthenticationError("token validation failed: signature mismatch in module jose"),
        AuthenticationError("Token expired at 2020-01-01"),
        # identity-authz-and-areas §5: BlacklistUnavailableError retired along
        # with the Valkey blacklist — AuthenticationError alone still proves
        # every AuthError cause gets the same generic detail (no oracle).
        AuthenticationError("identity resolution failed: Postgres unavailable"),
    ]
    for exc in causes:
        mock_auth.verify_token.side_effect = exc
        response = client.get("/protected", headers=_VALID_BEARER)
        assert response.status_code == 401, f"Expected 401 for {exc!r}"
        body = response.json()
        assert body.get("detail") == generic_detail, (
            f"detail MUST be generic for {exc!r}, got {body.get('detail')!r}"
        )
        # CLOSED-FORM: exactly 5 RFC 7807 fields — no extras that could carry oracle data
        assert set(body.keys()) == _RFC7807_KEYS, (
            f"401 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r} "
            f"for cause {exc!r}"
        )
        # Ensure internal reason not leaked anywhere in the body
        body_str = str(body)
        assert "jose" not in body_str.lower()
        assert "valkey" not in body_str.lower()
        assert "mismatch" not in body_str.lower()


# ---------------------------------------------------------------------------
# Finding 1 (CRITICAL) — GAP DEMONSTRATION
# This test makes the regression VISIBLE: it shows that .get("detail") alone
# does NOT protect against extra fields, and that the closed-form key-set check
# is what actually enforces the contract.
# ---------------------------------------------------------------------------


def test_closed_form_catches_extra_field_that_get_does_not(
    client: TestClient, mock_auth: AsyncMock
) -> None:
    """RED-evidence: demonstrates that body.get("detail") == "Forbidden" passes
    even when the body contains an EXTRA field (e.g. ``role``), whereas the
    closed-form ``set(body.keys()) == RFC7807_KEYS`` would catch it.

    This test uses a mock body that SIMULATES what a future handler might return
    (extra field injected) and verifies that:
    1. The old ``.get()`` check would pass (UNSAFE — finds the right detail).
    2. The closed-form check fails (SAFE — detects the extra field).

    Because the REAL handler today emits exactly 5 fields, the test uses a
    manually-constructed dict to prove the gap rather than patching the handler
    (patching would be circular — we would prove nothing about the real code).

    The presence of this test documents WHY the closed-form assertions are
    necessary in every no-leak test above.
    """
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    # Simulate a body that a future handler might emit with an extra field.
    body_with_extra = {
        "type": "about:blank",
        "title": "Forbidden",
        "status": 403,
        "detail": "Forbidden",
        "instance": "/test",
        "role": "org_admin",  # <-- extra field leaking RBAC data
    }

    # Old check (UNSAFE): passes silently even with the leaking ``role`` field.
    assert body_with_extra.get("detail") == "Forbidden"  # would have passed in B2 migration

    # Closed-form check (SAFE): correctly fails because of the extra ``role`` key.
    assert set(body_with_extra.keys()) != _RFC7807_KEYS, (
        "Closed-form check MUST detect the extra 'role' field — this is the gap "
        "that the old .get() check missed."
    )


# ---------------------------------------------------------------------------
# 403 — forbidden
# ---------------------------------------------------------------------------


def test_403_returns_problem_json(client: TestClient, mock_auth: AsyncMock) -> None:
    """ForbiddenError → 403 with application/problem+json Content-Type."""
    mock_auth.verify_token.return_value = _make_claims()
    body = _assert_problem_json(
        client.get("/forbidden", headers=_VALID_BEARER), expected_status=403
    )
    assert "type" in body
    assert "title" in body
    assert "status" in body
    assert body["status"] == 403


def test_forbidden_403_body_no_role_leak(client: TestClient, mock_auth: AsyncMock) -> None:
    """403 body MUST NOT name the role, action, or project_id (no RBAC oracle).

    The spec requires detail == "Forbidden" — no internal reason leaked.

    CLOSED-FORM assertion (Finding 1): the body MUST have EXACTLY the 5 RFC 7807
    fields.  The ForbiddenError message contains "viewer", "delete", and "proj-A"
    — if any of those were added as extra fields they would be caught here.
    """
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    mock_auth.verify_token.return_value = _make_claims()
    response = client.get("/forbidden", headers=_VALID_BEARER)
    assert response.status_code == 403
    body = response.json()
    detail = body.get("detail", "")
    assert detail == "Forbidden", f"Expected 'Forbidden', got {detail!r}"
    # CLOSED-FORM: exactly 5 RFC 7807 fields — no extras that could carry RBAC oracle data
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    body_str = str(body).lower()
    # Literal values from the ForbiddenError message — these are the REAL scenario values
    assert "viewer" not in body_str
    assert "delete" not in body_str
    assert "proj-a" not in body_str


# ---------------------------------------------------------------------------
# 422 — validation errors
# ---------------------------------------------------------------------------


def test_422_returns_problem_json(client: TestClient) -> None:
    """RequestValidationError → 422 with application/problem+json."""
    body = _assert_problem_json(
        client.post("/with-body", json={}),  # missing required_field
        expected_status=422,
    )
    assert body.get("status") == 422
    assert "title" in body
    assert "detail" in body
    # The 422 detail MAY be specific (it's client-side input, not an oracle)
    assert body["detail"]  # non-empty


# ---------------------------------------------------------------------------
# 500 — internal server error
# ---------------------------------------------------------------------------


def test_500_returns_generic_problem_json(client: TestClient) -> None:
    """Unhandled Exception (RuntimeError) → 500 application/problem+json without
    stack trace in the body.
    """
    body = _assert_problem_json(
        client.get("/boom"),
        expected_status=500,
    )
    assert body.get("status") == 500
    assert "Traceback" not in str(body)
    assert "RuntimeError" not in str(body)
    # Internal message must not leak
    assert "Something went very wrong" not in str(body)


# ---------------------------------------------------------------------------
# Required fields contract
# ---------------------------------------------------------------------------


def test_problem_json_has_required_fields(client: TestClient, mock_auth: AsyncMock) -> None:
    """Every RFC 7807 response MUST have type / title / status / detail / instance."""
    mock_auth.verify_token.side_effect = AuthenticationError("bad sig")
    response = client.get("/protected", headers=_VALID_BEARER)
    assert response.status_code == 401
    body = response.json()
    for field in ("type", "title", "status", "detail", "instance"):
        assert field in body, f"Required RFC 7807 field '{field}' missing from 401 body: {body}"
    assert isinstance(body["status"], int)
    assert isinstance(body["instance"], str)


# ---------------------------------------------------------------------------
# Finding B3.1-adversarial-1 (HIGH): _http_exception_handler leaks exc.detail
# verbatim for any status != 401, reopening the auth/RBAC/resource oracle
# closed by B2. Tests written RED-first; GREEN after the fix in error_handlers.py.
# ---------------------------------------------------------------------------


def test_http_exception_403_detail_is_generic(client: TestClient) -> None:
    """HTTPException(403, detail='user bob lacks DELETE on project 9f3-internal-secret')
    MUST NOT surface the internal detail to the client.

    The RBAC handler (_forbidden_error_handler) sanitises ForbiddenError; but any
    code that raises HTTPException(403, detail=<sensitive>) directly would bypass it.
    The _http_exception_handler MUST apply the same whitelist as 401.
    """
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from mobeats_kb.api.error_handlers import _http_exception_handler

    class _FakeRequest:
        url = type("URL", (), {"path": "/collections/9f3-internal-secret/sources"})()

    exc = StarletteHTTPException(
        403,
        detail="user bob lacks DELETE on project 9f3-internal-secret",
    )

    import asyncio

    response = asyncio.run(
        _http_exception_handler(_FakeRequest(), exc)  # type: ignore[arg-type]
    )
    import json

    body = json.loads(response.body.decode())
    detail = body.get("detail", "")
    # The `instance` field legitimately reflects the request path (RFC 7807 §3.3),
    # which the client controls and already knows. The check is on `detail` only —
    # that is the field _http_exception_handler constructs from exc.detail.
    assert "9f3-internal-secret" not in detail, (
        "HTTPException(403) exc.detail MUST NOT appear in response detail field — "
        f"got detail={detail!r}"
    )
    assert "bob" not in detail, f"Username leaked in 403 response detail field — got: {detail!r}"
    assert "DELETE" not in detail, (
        f"Action name leaked in 403 response detail field — got: {detail!r}"
    )
    # detail must be the generic whitelist value
    assert detail == "Forbidden", f"Expected generic 'Forbidden' detail, got: {detail!r}"


def test_http_exception_404_detail_is_generic(client: TestClient) -> None:
    """HTTPException(404, detail='source /var/internal/db/row/42 not found for org acme-corp')
    MUST return a generic detail, not the internal path/org info.
    """
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from mobeats_kb.api.error_handlers import _http_exception_handler

    class _FakeRequest:
        url = type("URL", (), {"path": "/collections/proj-1/sources/42"})()

    exc = StarletteHTTPException(
        404,
        detail="source /var/internal/db/row/42 not found for org acme-corp",
    )

    import asyncio

    response = asyncio.run(
        _http_exception_handler(_FakeRequest(), exc)  # type: ignore[arg-type]
    )
    body_text = response.body.decode()
    assert "/var/internal" not in body_text, (
        "Internal path leaked in 404 response body — got: {body_text!r}"
    )
    assert "acme-corp" not in body_text, "Org name leaked in 404 response body — got: {body_text!r}"


def test_http_exception_409_detail_is_generic(client: TestClient) -> None:
    """HTTPException(409, detail='duplicate key on internal_table.secret_column')
    MUST NOT expose internal table or column names.
    """
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from mobeats_kb.api.error_handlers import _http_exception_handler

    class _FakeRequest:
        url = type("URL", (), {"path": "/collections/proj-1/sources"})()

    exc = StarletteHTTPException(
        409,
        detail="duplicate key on internal_table.secret_column",
    )

    import asyncio

    response = asyncio.run(
        _http_exception_handler(_FakeRequest(), exc)  # type: ignore[arg-type]
    )
    body_text = response.body.decode()
    assert "internal_table" not in body_text, (
        "Internal table name leaked in 409 response body — got: {body_text!r}"
    )
    assert "secret_column" not in body_text, (
        "Column name leaked in 409 response body — got: {body_text!r}"
    )


# ---------------------------------------------------------------------------
# 409 — an Area that cannot be deleted (areas-eliminar-y-ordenar, D2)
# ---------------------------------------------------------------------------

_AREA_IN_USE_CODES = [
    "usuario_asignado",
    "subarea_con_usuarios",
    "carpeta_drive",
    "documentos",
    "sincronizacion",
    "conversaciones",
    "en_uso",
]


@pytest.mark.parametrize("code", _AREA_IN_USE_CODES)
def test_area_in_use_error_maps_to_409_with_its_type_and_code(
    client: TestClient, code: str
) -> None:
    """spec api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso,
    Scenario: el 409 lleva el type propio y un code del conjunto cerrado por HTTP.

    The registration of this handler carries ``# type: ignore[arg-type]``, so
    mypy does not verify it: deleting it, or moving it behind the catch-all,
    would turn every rejected delete into a generic 500 the frontend cannot
    explain. This test is what pins it.

    The ``code`` list is written out literally, not derived from the enum, so
    that renaming a wire value fails here instead of moving with the test.
    """
    response = client.get(f"/area-in-use/{code}")
    body = _assert_problem_json(response, 409)

    assert body["type"] == "https://mobeats.io/problems/area-in-use", body
    assert body["title"] == "Conflict", body
    assert body["status"] == 409, body
    assert body["code"] == code, body
    assert body["detail"] == "The area is linked to other data and cannot be deleted.", body
    assert body["instance"] == f"/area-in-use/{code}", body
    # No counts, no ids, no constraint names: the member set is exactly the
    # RFC 7807 core plus `code`, and nothing in it is a number.
    assert set(body) == {"type", "title", "status", "detail", "instance", "code"}, body
    public = {key: value for key, value in body.items() if key not in {"status", "instance"}}
    assert not any(ch.isdigit() for ch in str(public)), body
    assert "fkey" not in response.text, body


# ---------------------------------------------------------------------------
# 422/503 — a Drive link rejected by PUT .../folders/{sensitivity}/link
# (lote-chico-rutas-y-errores, U5)
# ---------------------------------------------------------------------------

#: Written out literally, like `_AREA_IN_USE_CODES`: a renamed wire value MUST
#: fail here instead of moving with the test. 422 = the link is wrong and the
#: client can fix it; 503 = we could not find out, and the link may be fine.
_DRIVE_LINK_REJECTED = [
    ("not_parseable", 422),
    ("not_found", 422),
    ("access_denied", 422),
    ("credential_error", 503),
    ("unavailable", 503),
]


@pytest.mark.parametrize(("code", "expected_status"), _DRIVE_LINK_REJECTED)
def test_drive_link_rejected_error_maps_to_its_status_type_and_code(
    client: TestClient, code: str, expected_status: int
) -> None:
    """spec api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive,
    Scenario: el rechazo de Drive lleva un type propio y un code cerrado.

    A DEDICATED handler, not ``HTTPException``: ``_http_exception_handler``
    replaces the detail of every 422/503 with ``"HTTP Error"`` and forces
    ``type="about:blank"``, so the Admin could not tell WHY the link was
    refused. Its registration carries ``# type: ignore[arg-type]``: this test is
    what pins it.
    """
    response = client.get(f"/drive-link-rejected/{code}")
    body = _assert_problem_json(response, expected_status)

    assert body["type"] == "https://mobeats.io/problems/drive-link-rejected", body
    assert body["status"] == expected_status, body
    assert body["code"] == code, body
    assert body["detail"] and body["detail"] != "HTTP Error", body
    assert body["instance"] == f"/drive-link-rejected/{code}", body
    assert set(body) == {"type", "title", "status", "detail", "instance", "code"}, body


# ---------------------------------------------------------------------------
# vincular-carpeta-mensaje-de-duplicado — 409 with its own type and the place
# ---------------------------------------------------------------------------

_DRIVE_FOLDER_ALREADY_LINKED_TYPE = "https://mobeats.io/problems/drive-folder-already-linked"
_DRIVE_FOLDER_ALREADY_LINKED_DETAIL = (
    "That Drive folder is already linked to another folder of this organization."
)


def test_drive_folder_already_linked_error_maps_to_409_naming_the_area_and_sensitivity(
    client: TestClient,
) -> None:
    """spec api-endpoints §put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada.

    The registration carries ``# type: ignore[arg-type]`` like its siblings, so
    mypy does not verify it: deleting it, or moving it behind the catch-all, turns
    the conflict into a 500 (or, raised as ``HTTPException``, into the masked
    ``"Conflict."`` with ``about:blank``). This test is what pins it.
    """
    response = client.get("/drive-folder-already-linked/known")
    body = _assert_problem_json(response, 409)

    assert body["type"] == _DRIVE_FOLDER_ALREADY_LINKED_TYPE, body
    assert body["title"] == "Conflict", body
    assert body["detail"] == _DRIVE_FOLDER_ALREADY_LINKED_DETAIL, body
    assert body["linked_area_name"] == "Ventas", body
    assert body["linked_sensitivity"] == "confidencial", body
    assert body["instance"] == "/drive-folder-already-linked/known", body
    assert set(body) == {
        "type",
        "title",
        "status",
        "detail",
        "instance",
        "linked_area_name",
        "linked_sensitivity",
    }, body


def test_drive_folder_already_linked_error_without_a_place_omits_the_extension_members(
    client: TestClient,
) -> None:
    """The race: the lookup after the rollback found no other folder. Same ``type``
    and ``detail``; the two members are ABSENT, not null, like ``code``."""
    response = client.get("/drive-folder-already-linked/unknown")
    body = _assert_problem_json(response, 409)

    assert body["type"] == _DRIVE_FOLDER_ALREADY_LINKED_TYPE, body
    assert body["detail"] == _DRIVE_FOLDER_ALREADY_LINKED_DETAIL, body
    assert set(body) == {"type", "title", "status", "detail", "instance"}, body


# ---------------------------------------------------------------------------
# usuarios-invitacion-y-borrado, D3 — user-management rejections with a closed code
# ---------------------------------------------------------------------------

_USER_MANAGEMENT_TYPE = "https://mobeats.io/problems/user-management"
_PROBLEM_CORE = {"type", "title", "status", "detail", "instance", "code"}

#: The table of the spec, written out literally: a renamed wire value or a moved
#: status MUST fail here instead of moving with the test. Third column: the
#: extension members that row carries; every other one MUST be ABSENT.
_USER_MANAGEMENT_CODES: list[tuple[str, int, set[str]]] = [
    ("email_domain_not_allowed", 422, {"allowed_domains"}),
    ("self_action_forbidden", 422, set()),
    ("user_not_pending", 409, set()),
    ("user_referenced", 409, set()),
    ("last_active_admin", 409, set()),
    ("invitations_disabled", 409, set()),
    ("invitation_cooldown", 429, {"retry_after_seconds"}),
    ("invitation_daily_limit", 429, {"retry_after_seconds"}),
]


@pytest.mark.parametrize(("code", "expected_status", "extensions"), _USER_MANAGEMENT_CODES)
def test_user_management_error_maps_each_code_to_its_status_and_extensions(
    client: TestClient, code: str, expected_status: int, extensions: set[str]
) -> None:
    """spec api-endpoints §los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado,
    Scenario: cada code tiene su status, su detail fijo y solo sus extensiones.

    The route passes EVERY extension value for EVERY code: the members that
    appear MUST be decided by ``code``, and the absent ones MUST be absent, not
    ``null`` (an inapplicable member rendered as null still changes the shape).
    Like its siblings, the registration carries ``# type: ignore[arg-type]``, so
    this test is what pins it.
    """
    response = client.get(f"/user-management-error/{code}")
    body = _assert_problem_json(response, expected_status)

    assert body["type"] == _USER_MANAGEMENT_TYPE, body
    assert body["status"] == expected_status, body
    assert body["code"] == code, body
    assert set(body) == _PROBLEM_CORE | extensions, body
    assert isinstance(body["detail"], str) and body["detail"], body
    assert body["detail"] not in {
        "HTTP Error",
        "Conflict.",
        "Too many requests. Please retry later.",
    }

    if "allowed_domains" in extensions:
        assert body["allowed_domains"] == ["tekiio.com", "tekiio.com.ar"], body
    if "retry_after_seconds" in extensions:
        assert body["retry_after_seconds"] == 50, body
        assert response.headers.get("retry-after") == "50", response.headers
    else:
        assert "retry-after" not in response.headers, response.headers


def test_user_management_error_details_are_fixed_and_distinct_per_code(
    client: TestClient,
) -> None:
    """One fixed English ``detail`` per ``code``: the same code always answers the
    same text, and no two codes share one (the frontend reads ``code``; the
    ``detail`` is for API clients that do not)."""
    details = {
        code: client.get(f"/user-management-error/{code}").json()["detail"]
        for code, _status, _ext in _USER_MANAGEMENT_CODES
    }
    assert len(set(details.values())) == len(details), details
    again = client.get("/user-management-error/user_not_pending").json()["detail"]
    assert again == details["user_not_pending"]


def test_user_management_error_detail_never_contains_ids_or_emails(client: TestClient) -> None:
    """spec api-endpoints §Scenario: el detail no filtra ids ni emails.

    The rejection answers a request whose path carries a user id and whose body
    carries ``x@gmail.com``. Neither may come back in ANY member — ``instance``
    included, which is why the handler reports the route TEMPLATE there and not
    the concrete path.
    """
    user_id = "6f1c2a9e-3b4d-4e5f-8a7b-9c0d1e2f3a4b"
    response = client.post(f"/users-fixture/{user_id}/invitation", json={"email": "x@gmail.com"})
    body = _assert_problem_json(response, 422)

    assert body["code"] == "email_domain_not_allowed", body
    assert "x@gmail.com" not in response.text, body
    assert "gmail" not in response.text, body
    assert user_id not in response.text, body
    assert body["instance"] == "/users-fixture/{user_id}/invitation", body


# ---------------------------------------------------------------------------
# conversation-hard-delete, U4 — 410 Gone, distinguishable from a bare 409
# ---------------------------------------------------------------------------


def test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409(
    client: TestClient,
) -> None:
    """spec (query-answering) §Scenario: 409 y 410 son distinguibles en el mismo endpoint.

    The other half of this scenario — that the router does not catch
    ``ConversationVanishedError`` inline — is
    ``test_query_conflict_and_gone_are_distinguishable`` in
    ``tests/unit/test_query_router_conversation.py``. THIS test proves the
    half that needs a REAL FastAPI exception-handler dispatch: a bare
    ``HTTPException(409, ...)`` (the turn_index double-submit's own mapping)
    and a ``ConversationVanishedError`` (the vanished-parent mapping) MUST NOT
    share a ``type`` — collapsing them would make "may I retry?" unanswerable
    from the response alone, which is the whole reason design D3 keeps the
    two statuses apart in the first place.

    A DEDICATED handler is required at all: ``_http_exception_handler`` (the
    generic ``StarletteHTTPException`` handler every bare ``HTTPException``
    goes through) forces ``type="about:blank"`` unconditionally — confirmed
    by ``test_http_exception_409_detail_is_generic`` above and re-confirmed
    here for the SAME shape at 410. Reusing it for ``ConversationVanishedError``
    would make the two responses indistinguishable except by ``status``,
    which contradicts the scenario's explicit "AND los dos cuerpos ... tienen
    type distinto" clause.
    """
    conflict = client.get("/bare-409")
    assert conflict.status_code == 409, conflict.text
    conflict_body = _assert_problem_json(conflict, 409)

    gone = client.get("/conversation-vanished")
    assert gone.status_code == 410, gone.text
    gone_body = _assert_problem_json(gone, 410)

    assert conflict_body["type"] == "about:blank", (
        f"setup: a bare HTTPException(409) must keep the generic type; got "
        f"{conflict_body['type']!r}"
    )
    assert gone_body["type"] != "about:blank", (
        f"the vanished-parent 410 MUST carry a DISTINCT, non-generic `type` — got {gone_body!r}"
    )
    assert gone_body["type"] != conflict_body["type"], (
        f"409 and 410 MUST be distinguishable by `type`, not merely by `status`; "
        f"got the SAME type {gone_body['type']!r} for both"
    )


def test_scope_revoked_error_maps_to_403_with_its_own_type(
    client: TestClient, mock_auth: AsyncMock
) -> None:
    """query-scope-selection §revocacion-entre-turnos-degrada-y-avisa (Rechazo).

    A follow-up with NO available part is a 403 in problem+json whose ``type``
    is its OWN, distinct from the generic 403 of an illegal shape or a foreign
    entry — that is what lets the client show the clear P4 message instead of
    the generic "forbidden". The body MUST NOT echo the internal reason.
    """
    mock_auth.verify_token.return_value = _make_claims()
    generic = _assert_problem_json(
        client.get("/forbidden", headers=_VALID_BEARER), expected_status=403
    )
    revoked = _assert_problem_json(client.get("/scope-revoked"), expected_status=403)

    assert revoked["type"] == "https://mobeats.io/problems/scope-revoked"
    assert revoked["type"] != generic["type"], (
        f"the revocation 403 MUST be distinguishable by `type`; both are {generic['type']!r}"
    )
    assert revoked["status"] == 403
    assert "9f3" not in str(revoked) and "confidencial" not in str(revoked), (
        f"the internal reason leaked into the body: {revoked!r}"
    )


def test_http_exception_413_is_whitelisted_with_generic_detail(client: TestClient) -> None:
    """HTTPException(413) MUST use the RFC 7807 whitelist — not the "HTTP Error"
    fallback title, and not the raw exc.detail (which may name the exact byte
    count / limit, oracle data the client should not need).

    web-source-upload-and-delete (design.md corrections table): the upload cap
    is enforced by raising HTTPException(413, ...) from the router; before this
    fix, api/error_handlers.py's whitelist jumped 410 -> 415 with no 413 entry,
    so this rendered {"title": "HTTP Error", "detail": "HTTP Error"} instead of
    a proper "Payload Too Large" problem.
    """
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from mobeats_kb.api.error_handlers import _http_exception_handler

    class _FakeRequest:
        url = type("URL", (), {"path": "/collections/proj-1/sources/upload"})()

    exc = StarletteHTTPException(
        413,
        detail="body exceeded the configured 26214400-byte limit for org acme-corp",
    )

    import asyncio

    response = asyncio.run(
        _http_exception_handler(_FakeRequest(), exc)  # type: ignore[arg-type]
    )
    import json

    body = json.loads(response.body.decode())
    assert response.status_code == 413
    assert body.get("title") != "HTTP Error", f"413 must have a real title, got: {body!r}"
    assert body.get("detail") != "HTTP Error", f"413 must have a real detail, got: {body!r}"
    # SECURITY: the internal byte limit / org name must not leak in the generic detail.
    detail = body.get("detail", "")
    assert "26214400" not in detail
    assert "acme-corp" not in detail
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"413 body MUST have exactly {_RFC7807_KEYS}, got {set(body.keys())!r}"
    )


def test_storage_error_renders_generic_500_not_http_error_title(client: TestClient) -> None:
    """A raised StorageError (Exception subclass, not HTTPException) MUST hit the
    500 catch-all with the generic detail — never the StarletteHTTPException
    path's "HTTP Error" fallback title (which only applies to HTTPException
    instances with an unwhitelisted status code, a different code path).
    """
    response = client.get("/storage-boom")
    body = _assert_problem_json(response, expected_status=500)
    assert body.get("title") != "HTTP Error"
    assert body.get("detail") != "HTTP Error"
    assert "MinIO" not in str(body)
    assert "internal-host" not in str(body)


def test_http_exception_dict_detail_not_str_coerced(client: TestClient) -> None:
    """HTTPException(404, detail={'nested':'dict','secret':'leak'}) MUST NOT be
    str()-ified verbatim — that exposes the dict content as a string oracle.

    The handler MUST use the whitelist mapping, never str(exc.detail).
    """
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from mobeats_kb.api.error_handlers import _http_exception_handler

    class _FakeRequest:
        url = type("URL", (), {"path": "/some/path"})()

    exc = StarletteHTTPException(
        404,
        detail={"nested": "dict", "secret": "leak"},
    )

    import asyncio

    response = asyncio.run(
        _http_exception_handler(_FakeRequest(), exc)  # type: ignore[arg-type]
    )
    body_text = response.body.decode()
    assert "leak" not in body_text, "dict detail was str()-ified and leaked — got: {body_text!r}"
    assert "secret" not in body_text.replace('"status"', ""), (
        "dict key 'secret' leaked in response body — got: {body_text!r}"
    )


# ---------------------------------------------------------------------------
# Backward-incompatibility assertion: the OLD plain {"detail": ...} shape is GONE
# ---------------------------------------------------------------------------


def test_b2_401_body_no_longer_plain_detail(client: TestClient, mock_auth: AsyncMock) -> None:
    """The B2 shape {"detail": "Unauthorized"} MUST NOT be emitted anymore.

    After migration the body is RFC 7807 — it still HAS a 'detail' key, but also
    has 'type', 'title', 'status', 'instance'. A body with ONLY {"detail": ...}
    (no other RFC 7807 fields) is the OLD format that must be gone.

    Finding 4: the Content-Type MUST be application/problem+json — a body with 5
    RFC 7807 fields served as plain application/json would still signal "old B2
    format" to the client (wrong media type contract).
    """
    mock_auth.verify_token.side_effect = AuthenticationError("bad sig")
    response = client.get("/protected", headers=_VALID_BEARER)
    assert response.status_code == 401
    # Finding 4: Content-Type MUST signal problem+json, not generic application/json
    assert "application/problem+json" in response.headers.get("content-type", ""), (
        "RFC 7807 requires Content-Type: application/problem+json — "
        f"got {response.headers.get('content-type', '')!r}"
    )
    body = response.json()
    # The body MUST have the additional RFC 7807 fields (not just "detail")
    assert "type" in body, "RFC 7807 'type' field missing — body still in old B2 plain format"
    assert "title" in body, "RFC 7807 'title' field missing — body still in old B2 plain format"
    assert "status" in body, "RFC 7807 'status' field missing — body still in old B2 plain format"
    assert "instance" in body, (
        "RFC 7807 'instance' field missing — body still in old B2 plain format"
    )


# ---------------------------------------------------------------------------
# Finding 6: E2E oracle-closure for _http_exception_handler via the real HTTP
# stack.  The unit tests above (test_http_exception_403_detail_is_generic etc.)
# call the handler function directly with a _FakeRequest — they do NOT go through
# FastAPI's routing, middleware, and exception-handler dispatch chain.  This test
# mounts a dummy endpoint (ONLY in the test app — never in production) that raises
# HTTPException(403) with a sensitive detail and verifies via TestClient that the
# REAL HTTP round-trip sanitises the response correctly.
# ---------------------------------------------------------------------------


def test_http_exception_403_e2e_does_not_leak_sensitive_detail(
    client: TestClient, mock_auth: AsyncMock
) -> None:
    """HTTPException(403, detail='user X lacks DELETE on project secret-9f3') raised
    by an endpoint handler MUST NOT reach the client — the full HTTP stack
    (_http_exception_handler → ProblemDetail → JSONResponse) sanitises it.

    The dummy endpoint /rbac-http-403 is defined in the ``app`` fixture (test-only).
    This exercises the handler via the REAL FastAPI dispatch, not a direct function
    call — closing the oracle E2E.
    """
    mock_auth.verify_token.return_value = _make_claims()
    response = client.get("/rbac-http-403", headers=_VALID_BEARER)

    assert response.status_code == 403
    assert "application/problem+json" in response.headers.get("content-type", ""), (
        "E2E 403 MUST be application/problem+json"
    )
    body = response.json()
    detail = body.get("detail", "")
    assert detail == "Forbidden", (
        f"E2E HTTPException(403) detail MUST be sanitised to 'Forbidden', got {detail!r}"
    )
    body_str = str(body)
    assert "secret-9f3" not in body_str, "Internal project id leaked in E2E 403 response"
    assert "user X" not in body_str, "Username leaked in E2E 403 response"
    assert "DELETE" not in body_str, "Action name leaked in E2E 403 response"
    # CLOSED-FORM: exactly 5 RFC 7807 keys in the E2E response
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"E2E 403 body MUST have exactly {_RFC7807_KEYS}, got {set(body.keys())!r}"
    )
