"""Unit tests for the require(permission) dependency factory (B3.2, Fase 3.1).

Strict TDD — RED first. Tests are written before the implementation.
All tests MUST FAIL on first run (require + get_rbac_service do not exist yet).

Traces to:
  spec api-endpoints §dependency-require-action (all scenarios)
  design §3 (require factory, _resolve_collection_id, fail-closed, get_rbac_service)
  tasks.md Fase 3 (3.1)
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Annotated, Any, get_origin
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Depends, FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel

from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.ports.auth_port import Claims
from tests.conftest import make_identity_override

# PR2b: el enum `Action` se retiro con la matriz `rol x accion`. Los tests que
# ejercitan `require()`/`require_org()` mockean `RbacService`, asi que el valor
# que se le pasa a la factory es opaco para ellos: lo unico que importa es que
# sea el TIPO que la firma declara. Se usan `permission_key` reales del catalogo
# en vez de literales inventados para que un renombre del catalogo rompa aca
# tambien, en vez de dejar tests verdes contra claves que ya no existen.
_WRITE_PERMISSION = "gestionar_fuentes_propias"
_READ_PERMISSION = None  # lectura de contenido: NINGUN permiso nombrado
_ADMIN_PERMISSION = "crear_editar_desactivar_usuarios"

# ---------------------------------------------------------------------------
# Helpers — build Claims + mock RbacService
# ---------------------------------------------------------------------------

_VALID_PROJECT = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer some.valid.token"}


def _claims(
    *,
    project_ids: tuple[str, ...] | None = None,
    roles: dict[str, str] | None = None,
) -> Claims:
    pids = project_ids if project_ids is not None else (_VALID_PROJECT,)
    r = roles if roles is not None else {_VALID_PROJECT: "analyst"}
    return Claims(
        sub="user-1",
        org_id=str(uuid.uuid4()),
        project_ids=pids,
        roles=r,
        jti="jti-1",
        exp=9999999999,
    )


def _make_app(
    *,
    action: str | None,
    claims_to_return: Claims | None,
    rbac_side_effect: Exception | None = None,
    route_path: str = "/test/{collection_id}",
    use_body_collection_id: bool = False,
) -> FastAPI:
    """Build a minimal FastAPI app that exercises require(action) via TestClient.

    - claims_to_return: what get_current_claims will return (or None → 401)
    - rbac_side_effect: if set, rbac.authorize will raise this exception
    - route_path: path template (use /test/{collection_id} for path-param resolution,
                  /test for body-resolution)
    - use_body_collection_id: if True the endpoint reads collection_id from the body JSON
    """
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import require
    from mobeats_kb.api.error_handlers import register_exception_handlers

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    if claims_to_return is not None:
        mock_auth.verify_token.return_value = claims_to_return
    else:
        from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError as AE

        mock_auth.verify_token.side_effect = AE("no token")

    mock_rbac = MagicMock(spec=RbacService)
    if rbac_side_effect is not None:
        mock_rbac.authorize.side_effect = rbac_side_effect

    from mobeats_kb.api.dependencies.rbac import get_rbac_service

    if use_body_collection_id:

        @test_app.post(route_path)
        async def endpoint(
            body: dict[str, Any],
            claims: Claims = Depends(require(action)),
        ) -> dict[str, Any]:
            return {"ok": True, "sub": claims.sub}
    else:

        @test_app.post(route_path)
        async def endpoint(  # type: ignore[no-redef]
            collection_id: str,
            claims: Claims = Depends(require(action)),
        ) -> dict[str, Any]:
            return {"ok": True, "sub": claims.sub}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac
    return test_app


# ---------------------------------------------------------------------------
# Scenario: require(WRITE) with sufficient role returns Claims
# spec §dependency-require-action: "authorized → returns Claims"
# ---------------------------------------------------------------------------


def test_require_write_with_sufficient_role_returns_claims() -> None:
    """analyst on a project → require(WRITE) returns the Claims to the handler."""
    c = _claims()
    app = _make_app(action=_WRITE_PERMISSION, claims_to_return=c)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(f"/test/{_VALID_PROJECT}", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["ok"] is True
    assert resp.json()["sub"] == "user-1"


# ---------------------------------------------------------------------------
# Scenario: a refusal raised by RbacService is rendered as problem+json 403
# ---------------------------------------------------------------------------


def test_require_renders_a_service_refusal_as_problem_json_403() -> None:
    """A ``ForbiddenError`` from the service surfaces as a 5-field problem+json 403.

    RENAMED (was ``test_require_write_viewer_role_raises_403``). THE OLD NAME
    LIED, and it lied in the way this repo has measured three times already:
    the assertion passed with the correct implementation AND with an incorrect
    one. Nothing here decides authorization. The 403 is produced by
    ``rbac_side_effect`` on a ``MagicMock(spec=RbacService)`` that this very
    test injects, so it would stay green under the new gate, under the retired
    ``Action`` ladder, and under no gate at all. The ``roles={"viewer"}`` map it
    used to build was decoration on top of that: production stopped reading
    ``claims.roles`` when PR2b moved the decision to the ``AccessProfile``.

    WHAT IT DOES PROVE, WHICH IS WHY IT IS KEPT INSTEAD OF DELETED: the
    RENDERING contract. ``require()`` never swallows a service refusal, and the
    registered exception handler turns it into RFC 7807
    ``application/problem+json`` with exactly the five keys - never a bare 500
    and never a leaky body. That is a real, falsifiable property; it is simply
    not the authorization gate.

    The gate itself is covered elsewhere:
    ``test_require_passes_the_named_permission_through`` (below) for the
    dependency's half, and
    ``tests/unit/test_rbac_service.py::test_collection_in_set_without_permission_is_forbidden``
    for the decision itself, against the real service.
    """
    app = _make_app(
        action=_WRITE_PERMISSION,
        claims_to_return=_claims(),
        rbac_side_effect=ForbiddenError("Forbidden"),
    )
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(f"/test/{_VALID_PROJECT}", headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    # Must be RFC 7807 application/problem+json
    assert "application/problem+json" in resp.headers.get("content-type", "")
    body = resp.json()
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have exactly {_RFC7807_KEYS}, got {set(body.keys())!r}"
    )


# ---------------------------------------------------------------------------
# Scenario: require(P) forwards P to the real authorization gate
# ---------------------------------------------------------------------------


def test_require_passes_the_named_permission_through() -> None:
    """``require(P)`` MUST hand ``P`` to ``RbacService.authorize``.

    THIS IS THE HOLE THE TEST ABOVE LEFT ONCE IT STOPPED CLAIMING TO BE A GATE,
    and it was a real one: every other test in this file drives the mock's
    verdict directly, so ``require()`` could call ``rbac.authorize(...,
    permission=None)`` - silently downgrading every write endpoint to a content
    read - and the whole file would stay green.

    ``require_scope()`` already had exactly this guard
    (``test_require_scope_passes_the_named_permission_through``, with the same
    argument written out: "moving an endpoint to the other factory would strip
    its permission in silence"). ``require()`` did not, and it is the factory
    that guards most of the surface.

    The refusal this permission triggers is NOT re-tested here: it belongs to
    the service, and
    ``tests/unit/test_rbac_service.py::test_collection_in_set_without_permission_is_forbidden``
    already proves it against the real ``RbacService``.
    """
    from mobeats_kb.api.dependencies.rbac import get_rbac_service

    app = _make_app(action=_WRITE_PERMISSION, claims_to_return=_claims())
    rbac = app.dependency_overrides[get_rbac_service]()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(f"/test/{_VALID_PROJECT}", headers=_BEARER)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    rbac.authorize.assert_called_once()
    assert rbac.authorize.call_args.kwargs["permission"] == _WRITE_PERMISSION, (
        "require(P) must forward P to rbac.authorize; got "
        f"{rbac.authorize.call_args.kwargs.get('permission')!r}"
    )


# ---------------------------------------------------------------------------
# Scenario: require(READ) with viewer role is allowed
# spec §dependency-require-action: "viewer → READ allowed"
# ---------------------------------------------------------------------------


def test_require_read_viewer_allowed() -> None:
    """viewer can READ — require(READ) returns Claims without raising."""
    c = _claims(roles={_VALID_PROJECT: "viewer"})
    # No side effect → rbac.authorize returns None (authorized)
    app = _make_app(action=_READ_PERMISSION, claims_to_return=c)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(f"/test/{_VALID_PROJECT}", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# Scenario: user not a member of the project → 403
# spec §dependency-require-action: "non-member → ForbiddenError → 403"
# ---------------------------------------------------------------------------


def test_require_non_member_raises_403() -> None:
    """User not member of the requested project → require must propagate 403."""
    other_project = str(uuid.uuid4())
    c = _claims(project_ids=(other_project,), roles={other_project: "analyst"})
    app = _make_app(
        action=_WRITE_PERMISSION,
        claims_to_return=c,
        rbac_side_effect=ForbiddenError("Forbidden"),
    )
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(f"/test/{_VALID_PROJECT}", headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# Scenario: collection_id resolved from path parameter
# design §3: "_resolve_collection_id: path param collection_id if it exists"
# ---------------------------------------------------------------------------


def test_require_resolves_project_id_from_path() -> None:
    """require extracts collection_id from the path parameter /test/{collection_id}."""
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from mobeats_kb.ports.identity_port import AccessProfile

    pid = str(uuid.uuid4())
    captured_pid: list[Any] = []

    c = _claims(project_ids=(pid,))

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    def capture_authorize(
        *, profile: AccessProfile, collection_id: str, permission: str | None = None
    ) -> None:
        # PR2b: `authorize` paso a keyword-only y sus parametros cambiaron de
        # `(claims, action, project_id)` a `(profile, collection_id, permission)`.
        # El doble tiene que declarar la firma NUEVA: con la vieja, el mock
        # levantaba un TypeError que el handler de errores convertia en 500 -- o
        # sea que el test fallaba por la forma de la llamada, no por el
        # project_id que dice verificar.
        del profile, permission
        captured_pid.append(str(collection_id))
        # authorized → no exception

    mock_rbac.authorize.side_effect = capture_authorize

    @test_app.post("/test/{collection_id}")
    async def ep(
        collection_id: str,
        claims: Claims = Depends(require()),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post(f"/test/{pid}", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert captured_pid == [pid], (
        f"require must pass collection_id={pid!r} from path to rbac.authorize, got {captured_pid!r}"
    )


# ---------------------------------------------------------------------------
# Scenario: collection_id resolved from request body
# design §3: "if no path param, from body parsed"
# ---------------------------------------------------------------------------


def test_require_resolves_project_id_from_body() -> None:
    """require extracts collection_id from JSON body when not in path params.

    The endpoint declares a Pydantic body model with collection_id (required).
    require() reads the raw request body (before Pydantic processes it) to
    extract the collection_id for RBAC. The Pydantic model handles the rest.
    """

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from mobeats_kb.ports.identity_port import AccessProfile

    pid = str(uuid.uuid4())
    captured_pid: list[Any] = []

    c = _claims(project_ids=(pid,))

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    def capture_authorize(
        *, profile: AccessProfile, collection_id: str, permission: str | None = None
    ) -> None:
        # PR2b: `authorize` paso a keyword-only y sus parametros cambiaron de
        # `(claims, action, project_id)` a `(profile, collection_id, permission)`.
        # El doble tiene que declarar la firma NUEVA: con la vieja, el mock
        # levantaba un TypeError que el handler de errores convertia en 500 -- o
        # sea que el test fallaba por la forma de la llamada, no por el
        # project_id que dice verificar.
        del profile, permission
        captured_pid.append(str(collection_id))

    mock_rbac.authorize.side_effect = capture_authorize

    # NOTE (corrected 2026-08-25, READ-007): this endpoint declares NO body
    # model at all — `require()` reads `collection_id` straight off the raw request
    # JSON, which is the whole point of the assertion below. There used to be an
    # unused `BodyWithProject` here plus a note explaining that the dependency
    # was declared AFTER the body "so that FastAPI resolves the body parameter
    # first". Neither was true of this endpoint: there was no body parameter to
    # order against, and the ordering it described is the one the module
    # docstring of `api/dependencies/rbac.py` was corrected to refute.
    @test_app.post("/query-body-test")
    async def ep(
        claims: Claims = Depends(require()),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post(
        "/query-body-test", json={"collection_id": pid, "question": "test"}, headers=_BEARER
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert captured_pid == [pid], (
        f"require must pass collection_id={pid!r} from body to rbac.authorize, got {captured_pid!r}"
    )


# ---------------------------------------------------------------------------
# Scenario: no auth header → 401 (fail-closed, AuthError propagates)
# spec §dependency-require-action: "no auth header → AuthError → 401"
# design §3: "fail-closed: any failure → 401/403, NEVER 200"
# ---------------------------------------------------------------------------


def test_require_no_auth_header_returns_401() -> None:
    """Missing Authorization header → require must propagate 401, never 200."""
    app = _make_app(action=_WRITE_PERMISSION, claims_to_return=None)  # None → 401
    client = TestClient(app, raise_server_exceptions=False)
    # No Authorization header at all
    resp = client.post(f"/test/{_VALID_PROJECT}")
    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# Scenario: collection_id missing from body → 403 (require() rejects, Pydantic
# never runs)
#
# (Corrected 2026-08-25, READ-006: this banner said "→ 422 (Pydantic
# validation, before RBAC)" and cited design §3's "422 antes que RBAC" as if it
# still held, directly above a test whose own name, docstring and assertion all
# say 403. The banner is the first thing read when scanning this file, so the
# stale line was the one likeliest to be believed.)
# ---------------------------------------------------------------------------


def test_require_missing_project_id_in_body_returns_403_not_422() -> None:
    """Body without a ``collection_id`` key → 403 fail-closed from require()
    itself, NOT 422 from Pydantic.

    CORRECTED BEHAVIOR (discovered while implementing identity-authz-and-areas
    S3/5.1-5.2, contradicts this test's OWN previous name and assertion, and
    the module docstrings' old "422 antes que RBAC" / "Pydantic validates
    body params before dependency body is executed" claim): FastAPI resolves
    an endpoint's ``Depends()`` sub-dependencies BEFORE it validates the
    request body against the Pydantic model
    (``fastapi/dependencies/utils.py``'s ``solve_dependencies()``: the
    sub-dependency loop runs, THEN ``request_body_to_args``). That ordering
    was ALWAYS true — it stayed invisible only because the historical
    fail-open branch never raised when ``collection_id`` resolved to ``None``;
    it silently returned claims and let Pydantic's 422 "win" a race it was
    never actually running concurrently with. Task 5.2 makes require()
    unconditionally fail-closed on ``collection_id is None``, which exposes the
    real order: this request never reaches Pydantic's body validation at
    all, and require() itself provides the fail-closed 403.

    This test previously asserted 422 and was named accordingly
    (``test_require_missing_project_id_in_body_returns_422``); renamed and
    re-asserted here rather than silently left green under a name that would
    now be lying about what it verifies.
    """
    from pydantic import BaseModel

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
    from mobeats_kb.api.error_handlers import register_exception_handlers

    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    class BodyWithProject(BaseModel):
        collection_id: str  # required
        question: str = "test"

    @test_app.post("/query")
    async def ep(
        body: BodyWithProject,
        claims: Claims = Depends(require()),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    # POST with body that is missing collection_id → require() rejects first (403)
    resp = client.post("/query", json={"question": "hello"}, headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")
    # rbac.authorize must NOT have been called — require() raised before it
    mock_rbac.authorize.assert_not_called()


# ---------------------------------------------------------------------------
# Finding [HIGH]: collection_id="" in body → must return 403 (fail-closed), NOT 500
# design §3: "fail-closed: any failure in the chain → 401/403, NEVER a 500"
# Reproduces the chain: _resolve_collection_id returns "" → CollectionId("") raises
# ValueError → unhandled → 500 (before the fix).
# After fix: _resolve_collection_id treats empty-string collection_id as absent/invalid
# and either returns None (→ fail-closed 403 in _dep) or the fix intercepts the
# ValueError and raises ForbiddenError directly.
# ---------------------------------------------------------------------------


def test_require_empty_string_project_id_in_body_returns_403_not_500() -> None:
    """collection_id='' in body → fail-closed 403, NOT 500.

    BEFORE FIX: _resolve_collection_id returns "" (key present, value is falsy but
    not None). Then require._dep enters `if collection_id is not None:` and calls
    CollectionId("") which raises ValueError. That ValueError is not an AuthError
    or ForbiddenError, so it escapes to the generic Exception handler → HTTP 500.

    AFTER FIX: the dependency chain must catch this and return 403 problem+json
    (fail-closed, design §3). The response body MUST be RFC 7807 problem+json
    with EXACTLY the 5 keys {type, title, status, detail, instance}.
    """
    from pydantic import BaseModel

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
    from mobeats_kb.api.error_handlers import register_exception_handlers

    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    class BodyWithProject(BaseModel):
        collection_id: str  # valid str; empty string passes Pydantic but is an invalid VO
        question: str = "test"

    @test_app.post("/query-empty-pid")
    async def ep(
        body: BodyWithProject,
        claims: Claims = Depends(require()),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    # collection_id="" is a valid str for Pydantic (not 422), but is semantically invalid
    resp = client.post(
        "/query-empty-pid",
        json={"collection_id": "", "question": "hello"},
        headers=_BEARER,
    )

    # MUST be 403 (fail-closed), not 500 (unhandled ValueError)
    assert resp.status_code == 403, (
        f"collection_id='' MUST return 403 (fail-closed), got {resp.status_code}: {resp.text}"
    )
    ct = resp.headers.get("content-type", "")
    assert "application/problem+json" in ct, (
        f"Error response MUST be application/problem+json, got: {ct}"
    )
    body_json = resp.json()
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(body_json.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have exactly {_RFC7807_KEYS}, got {set(body_json.keys())!r}"
    )
    assert body_json["status"] == 403
    # rbac.authorize must NOT be called with an invalid (empty) collection_id
    mock_rbac.authorize.assert_not_called()


def test_require_empty_string_project_id_in_body_for_generate_returns_403() -> None:
    """collection_id='' in /documents/generate body → 403, NOT 500.

    Verifies the fix applies to all body-based endpoints (generate uses WRITE action).
    """
    from pydantic import BaseModel

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
    from mobeats_kb.api.error_handlers import register_exception_handlers

    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    class GenerateBody(BaseModel):
        collection_id: str
        template: str = "report"

    @test_app.post("/documents/generate-test")
    async def ep(
        body: GenerateBody,
        claims: Claims = Depends(require(_WRITE_PERMISSION)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post(
        "/documents/generate-test",
        json={"collection_id": "", "template": "report"},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        f"collection_id='' on WRITE endpoint MUST return 403 (fail-closed), "
        f"got {resp.status_code}: {resp.text}"
    )
    assert "application/problem+json" in resp.headers.get("content-type", "")
    mock_rbac.authorize.assert_not_called()


# ---------------------------------------------------------------------------
# identity-authz-and-areas (tasks.md 5.1/5.2) — the guard generalizes.
#
# Finding 1 [MEDIUM — seguridad], historical: _dep era FAIL-OPEN cuando
# _resolve_collection_id devuelve None (sin path param ni body field). Cerrado
# solo por el guardrail de abajo, nunca por la propia función — y S3 agrega
# endpoints de alcance ORG (GET /users, POST /users) que no tienen NINGÚN
# collection_id, así que "inalcanzable hoy" deja de ser cierto en cuanto existen.
#
# 5.1 (RED, mutación nombrada): el test siguiente ejercita ``require()._dep``
# directamente (no solo la introspección estática del guardrail) contra un
# endpoint sin collection_id en path ni en el body — el caso exacto que la rama
# fail-open dejaba pasar. Restaurar la rama vieja (``return claims`` en vez de
# ``raise ForbiddenError``) DEBE volver este test rojo.
#
# 5.2 (GREEN): api/dependencies/rbac.py ahora lanza ForbiddenError
# incondicionalmente. RbacService.authorize NO debe ser llamado (el raise
# ocurre antes).
#
# El guardrail se generaliza al invariante real: todo endpoint protegido usa
# require() **o** require_org() — nunca ninguno de los dos, y los de
# require() siguen debiendo exigir collection_id.
# ---------------------------------------------------------------------------


def test_require_with_collection_id_none_raises_forbidden_unconditionally() -> None:
    """spec api-endpoints §dependency-require-action:
    'require con collection_id ausente rechaza incondicionalmente'.

    An endpoint protected by ``require(permission)`` whose body has NO
    ``collection_id`` key at all (and no ``{collection_id}`` path param) resolves
    ``collection_id`` to ``None``. ``require()`` MUST raise ``ForbiddenError``
    (→ 403) — it must NEVER return the claims unauthorized.

    NAMED MUTATION (tasks.md 5.1): restoring the historical branch —
    ``if collection_id is not None: rbac.authorize(...); return claims`` (i.e.
    silently returning claims when ``collection_id is None`` instead of
    raising) turns this test GREEN→RED. If it stayed green under that
    mutation the test would not be discriminating anything.
    """
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
    from mobeats_kb.api.error_handlers import register_exception_handlers

    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    # Deliberately NO {collection_id} path param and a body model with no
    # collection_id field at all — the exact shape _resolve_collection_id cannot
    # resolve anything from.
    @test_app.post("/test-no-project-id-anywhere")
    async def endpoint(
        body: dict[str, Any],
        claims: Claims = Depends(require()),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post(
        "/test-no-project-id-anywhere",
        json={"unrelated": "value"},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        f"collection_id resolving to None MUST raise ForbiddenError unconditionally "
        f"(never return claims unauthorized), got {resp.status_code}: {resp.text}"
    )
    assert "application/problem+json" in resp.headers.get("content-type", "")
    body_json = resp.json()
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(body_json.keys()) == _RFC7807_KEYS
    mock_rbac.authorize.assert_not_called()


# ---------------------------------------------------------------------------
# ADR-040 rename-restante, task 3.1/3.2 — rbac-authorization hazard #1
# (spec rbac-authorization §el-resolver-de-collection-id-no-comparte-clave-
# de-path-con-otra-ruta): ``/personal-projects/{project_id}`` uses the LITERAL
# path-param key ``project_id``. Before this rename, ``_resolve_project_id``
# read that exact key, so a personal-project route wired to ``require()``
# (never done today — the 7 routes use ``require_scope()``) would have been
# authorized by COLLECTION membership against a project id that names a
# different resource. Renaming the path segment AND the resolver together
# (``collection_id`` everywhere) is what makes the two path-param names
# distinct, so no route can feed the collection resolver by name collision.
# ---------------------------------------------------------------------------


def test_collection_id_resolver_key_does_not_collide_with_personal_project_routes() -> None:
    """RED-first pin (task 3.1): the collection resolver's key is NOT present
    on a personal-project route's path params.

    spec rbac-authorization §el-resolver-de-collection-id-no-comparte-clave-
    de-path-con-otra-ruta, scenario "el resolver de coleccion no encuentra un
    match en una ruta de proyecto personal".

    Exercises ``_resolve_collection_id`` directly against a ``Request``-shaped
    stand-in whose ``path_params`` carry ONLY ``project_id`` — exactly the
    shape ``/personal-projects/{project_id}`` produces — and whose body does
    not parse (so the JSON-body branch cannot supply a value either). The
    resolver MUST return ``None``: it looks for ``collection_id`` and nothing
    on this request is named that.
    """
    from mobeats_kb.api.dependencies.rbac import _resolve_collection_id

    class _FakeRequest:
        path_params = {"project_id": str(uuid.uuid4())}

        async def json(self) -> Any:
            raise ValueError("no body on a GET")

    result = asyncio.run(_resolve_collection_id(_FakeRequest()))  # type: ignore[arg-type]
    assert result is None, (
        "the collection resolver MUST NOT extract a value from a path param named "
        f"'project_id' — got {result!r}. If this is not None, the resolver is reading "
        "by a name that a personal-project route also uses, which is exactly the "
        "latent collision this test pins."
    )


def test_a_hypothetical_require_gated_personal_project_route_cannot_authorize_by_name_collision() -> (
    None
):
    """Regression control (task 3.1): even if a FUTURE personal-project route
    used ``require()`` instead of ``require_scope()``, it could not be
    authorized by accident against a collection sharing the same id.

    spec rbac-authorization §el-resolver-de-collection-id-no-comparte-clave-
    de-path-con-otra-ruta, scenario "una ruta futura de proyecto personal con
    require() no queda autorizada por coleccion".

    Builds a hypothetical ``/personal-projects/{project_id}`` endpoint wired
    to ``require()`` (never done in production — the 7 real routes use
    ``require_scope()``, see ``api/routers/personal_projects.py``) and drives
    it with a real personal-project id. Because the path-param is named
    ``project_id`` and the resolver only reads ``collection_id``, the resolver
    returns ``None`` and ``require()`` rejects UNCONDITIONALLY (design §7 S3)
    — it never reaches ``rbac.authorize`` at all, so there is no collection
    set for a same-shaped id to accidentally match against.
    """
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
    from mobeats_kb.api.error_handlers import register_exception_handlers

    personal_id = str(uuid.uuid4())
    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c
    mock_rbac = MagicMock(spec=RbacService)

    @test_app.get("/personal-projects/{project_id}")
    async def hypothetical_endpoint(
        project_id: str,
        claims: Claims = Depends(require()),
    ) -> dict[str, Any]:
        del project_id
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.get(f"/personal-projects/{personal_id}", headers=_BEARER)

    assert resp.status_code == 403, (
        "a hypothetical require()-gated personal-project route MUST reject "
        f"unconditionally (collection_id resolves to None), got {resp.status_code}: "
        f"{resp.text}"
    )
    mock_rbac.authorize.assert_not_called()


# ---------------------------------------------------------------------------
# Module-level guardrail introspection helpers — shared by the guardrail test
# itself and by the direct unit check that require_org() is recognized as a
# valid authorization decision (spec §require-org-para-endpoints-de-
# alcance-organizacion).
# ---------------------------------------------------------------------------


def _walk_dependant(dependant: Any) -> Any:
    """Yield every (sub-)dependency in a route's dependency tree."""
    stack = list(dependant.dependencies)
    while stack:
        dep = stack.pop()
        yield dep
        stack.extend(dep.dependencies)


def _has_dependency_qualname_prefix(route: Any, prefix: str) -> bool:
    """True if some dependency's ``__qualname__`` starts with ``prefix`` and is a ``_dep``.

    Las TRES factories devuelven closures cuyo ``__qualname__`` es
    ``"require.<locals>._dep"``, ``"require_org.<locals>._dep"`` o
    ``"require_admin_subject.<locals>._dep"``. El ``.`` final de cada prefijo es
    deliberado: es lo que impide que ``"require_org.<locals>._dep"`` y
    ``"require_admin_subject.<locals>._dep"`` matcheen tambien el prefijo
    ``"require."``, que los volveria indistinguibles del primero.
    """
    for dep in _walk_dependant(route.dependant):
        qn = getattr(getattr(dep, "call", None), "__qualname__", "")
        if qn.startswith(prefix) and "_dep" in qn:
            return True
    return False


def _uses_require(route: Any) -> bool:
    return _has_dependency_qualname_prefix(route, "require.")


def _uses_require_org(route: Any) -> bool:
    return _has_dependency_qualname_prefix(route, "require_org.")


def _uses_require_admin_subject(route: Any) -> bool:
    return _has_dependency_qualname_prefix(route, "require_admin_subject.")


def _uses_require_scope(route: Any) -> bool:
    return _has_dependency_qualname_prefix(route, "require_scope.")


def _uses_require_admin_subject_many(route: Any) -> bool:
    # The trailing dot keeps it apart from ``"require_admin_subject."``, the same
    # way ``"require."`` keeps ``require()`` apart from ``require_scope()``.
    return _has_dependency_qualname_prefix(route, "require_admin_subject_many.")


def _uses_require_content_reader(route: Any) -> bool:
    # inventario-documentos-por-cliente D16: the SIXTH factory. Its own prefix, so it
    # is never taken for ``"require."`` or ``"require_scope."``.
    return _has_dependency_qualname_prefix(route, "require_content_reader.")


def _is_protected(route: Any) -> bool:
    """spec §require-org-para-endpoints-de-alcance-organizacion: el invariante
    REAL es 'una de las CINCO decisiones de autorizacion', ninguna obligatoria
    por si sola.

    PR2b agrego la tercera, ``require_admin_subject()``, para los endpoints
    que ningun ``permission_key`` del requerimiento cubre;
    admin-acceso-completo-y-shell la extendio a las superficies de fuentes y
    de bitacora, y hoy la usan 7 (ver su docstring en ``rbac.py``). PR3c agrega la
    cuarta, ``require_scope()``, para los endpoints cuyo eje es el SCOPE de
    consulta (un area, o General) y no una coleccion escalar.
    bitacora-seleccion-multiple agrega la quinta, ``require_admin_subject_many()``,
    para la bitacora sobre VARIAS colecciones (``GET /drive-sync-events``). El
    invariante NO se debilita —sigue prohibiendo que un endpoint protegido no
    use NINGUNA— y se generaliza, que es la misma operacion que S3 hizo al
    agregar ``require_org()``.

    POR QUE FACTORIES SEPARADAS Y NO FLAGS EN ``require()``: con booleanos, los
    endpoints del hueco declarado y los de scope quedarian indistinguibles del
    resto en una auditoria. Asi, ``grep require_admin_subject`` y
    ``grep require_scope`` devuelven exactamente los suyos.

    OJO CON EL PREFIJO: ``_uses_require`` matchea ``"require."``, no
    ``"require"``. ``require_scope.<locals>._dep`` NO debe contar como
    ``require()`` — si contara, el guardrail de collection_id acusaria a los
    endpoints de scope de no exigir algo que esa factory no tiene por diseno.
    Fijado por ``test_require_scope_is_not_mistaken_for_require_by_the_guardrail``.
    """
    return (
        _uses_require(route)
        or _uses_require_org(route)
        or _uses_require_admin_subject(route)
        or _uses_require_scope(route)
        or _uses_require_admin_subject_many(route)
        or _uses_require_content_reader(route)
    )


# Routes that legitimately carry NO authorization decision. This set is the
# ONLY escape hatch from the invariant in
# `test_every_route_carries_an_authorization_decision`, so every entry states
# WHY — an unexplained entry is indistinguishable from a forgotten guard.
#
# Keyed by (method, path). A route not protected by require()/require_org()
# and not listed here FAILS, which is the point: adding an unguarded endpoint
# has to be a visible, reviewable act rather than a silent omission.
_NO_AUTHORIZATION_DECISION: dict[tuple[str, str], str] = {
    ("GET", "/collections"): (
        "Authorization is INTRINSIC, not absent: the handler returns only the ids already "
        "in AccessProfile.collection_ids, which identity resolution computed (ADR-038; "
        "PR2b moved this off claims.project_ids). There is no wider set for it to leak, "
        "so a guard would have nothing to decide. Route renamed from /projects to "
        "/collections in ADR-040 rename-restante PR3a."
    ),
    ("GET", "/me"): (
        "Returns the caller's OWN identity and nothing else. An authorization decision "
        "here could only compare the caller against themselves."
    ),
    ("GET", "/users/directory"): (
        "R10 recipient picker. A viewer MUST be able to pick someone to share with, so it "
        "cannot demand ADMIN; its protection is the narrowed payload (no role/status/"
        "idp_subject), verified by test_get_users_directory_payload_omits_role_status_idp_subject."
    ),
    ("POST", "/auth/session"): (
        "This endpoint PRODUCES the credential every guard checks, so it cannot depend "
        "on one — an authorization decision here would have nothing to authorize "
        "against. What authenticates the caller is the authorization code plus the PKCE "
        "verifier, which only the browser that started this login holds, and the "
        "backend validates the resulting ID token before resolving anybody. It is also "
        "the narrowest possible unguarded surface: it returns a session token or a 401, "
        "and it reads no tenant data. See api/routers/auth.py's module docstring."
    ),
    ("DELETE", "/auth/session"): (
        "The logout. It acts ONLY on the caller's own row, like GET /me: it raises the "
        "revocation floor (tokens_valid_from) of WHERE id = claims.sub and nothing else, so an "
        "authorization decision here could only compare the caller against themselves. It IS "
        "authenticated (get_current_claims, so a missing or revoked token is a 401 and the "
        "handler never runs). The single-row radius is pinned by "
        "test_delete_auth_session_touches_only_the_callers_row "
        "(tests/integration/test_auth_session_revocation.py)."
    ),
    ("GET", "/health"): (
        "Liveness/readiness probe. Reached by the kubelet with no token at all, so it "
        "sits before authentication, let alone authorization."
    ),
    ("GET", "/admin/permissions"): (
        "PR6-B-BE (spec api-endpoints §get-permisos-de-administracion). Deliberately NOT "
        "require_org(configurar_roles_y_permisos): the minimum admin permission (design "
        "D5) exists precisely so an Admin who unchecked every OTHER admin permission can "
        "still reach this screen to re-enable them. Gating the READ behind that same "
        "named permission would recreate the total lockout the minimum exists to "
        "prevent. Its real guard is inline in the handler: an authenticated, non-fail-"
        "open `profile.is_admin` check (ForbiddenError -> 403 for any non-Admin "
        "subject), verified by test_get_admin_permissions_rejects_a_non_admin_subject."
    ),
    ("PUT", "/users/{user_id}/admin"): (
        "asignar-rol-administrador D1 (spec api-endpoints §put-users-admin-cambia-el-tipo-"
        "de-sujeto). Giving or removing the Admin role depends ONLY on being the Admin "
        "subject, never on one of the 6 admin keys, the minimum included. "
        "require_org(configurar_roles_y_permisos) is behaviourally equivalent today, but "
        "only because the minimum key is unconditional; if it could ever be unticked, a "
        "factory gate could be unticked with it, silently. Same shape as GET "
        "/admin/permissions: the real guard is inline in the handler, an authenticated, "
        "non-fail-open `profile.is_admin` check (ForbiddenError -> 403) that runs BEFORE "
        "any session opens, verified by "
        "test_put_admin_role_non_admin_gets_403_before_touching_the_database and "
        "test_put_admin_role_member_with_every_platform_permission_gets_403_and_row_unchanged; "
        "the absence of require_org is pinned by test_put_admin_role_route_depends_on_no_require_org."
    ),
}


def _body_model(route: Any) -> Any:
    # FastAPI + Pydantic v2: the body model is at body_field.field_info.annotation.
    # (Older layouts exposed body_field.type_; try both for resilience.)
    body_field = getattr(route, "body_field", None)
    if body_field is None:
        return None
    fi = getattr(body_field, "field_info", None)
    return getattr(fi, "annotation", None) or getattr(body_field, "type_", None)


def _requires_collection_id(route: Any) -> bool:
    # 1. Path param /collections/{collection_id}/...
    if "{collection_id}" in route.path:
        return True
    # 2. A REQUIRED field named collection_id in the request body model.
    model = _body_model(route)
    field = getattr(model, "model_fields", {}).get("collection_id")
    return field is not None and field.is_required()


def test_no_protected_endpoint_allows_optional_project_id() -> None:
    """GUARDRAIL (design §3, §7 S3 + B3.2/S3 review): TODO endpoint protegido
    por una factory que autoriza sobre UNA coleccion --``require()`` o
    ``require_admin_subject()``-- DEBE exigir collection_id, como path param
    (/collections/{collection_id}/...) o como campo REQUERIDO de su body
    model. ``require_org()`` y ``require_scope()`` NUNCA necesitan
    collection_id: su eje es la organizacion o el scope de consulta, y eso es
    exactamente lo que los distingue.

    POR QUÉ existe este guardrail (decisión B del review B3.2, generalizada
    en S3): require()._dep autorizaba SÓLO cuando _resolve_collection_id
    devolvía un valor; si devolvía None, retornaba claims SIN llamar
    rbac.authorize (el handler correría sin RBAC = fail-open). S3 cerró esa
    rama en ``require()``, y ``require_admin_subject()`` la cierra igual
    (``collection_id is None`` -> 403). Este guardrail es la defensa en
    profundidad: una ruta de coleccion sin collection_id obligatorio vive de
    que esa rama siga cerrada.

    POR QUÉ CUBRE ``require_admin_subject()`` (corrección post-4R de
    admin-acceso-completo-y-shell, READABILITY-002): ``require()`` se quedó sin
    llamadores de producción cuando las rutas de fuentes y la bitácora pasaron
    a ``require_admin_subject()``. Escaneando solo ``require()``, este test
    corría sobre CERO rutas y pasaba igual. Por eso el conteo mínimo se ancla
    sobre el SUBCONJUNTO que se verifica, no sobre el total de protegidas: un
    total grande con un subconjunto vacío es exactamente la forma en que este
    test ya estuvo verde sin verificar nada.

    LO QUE ESTE TEST **NO** VERIFICA: el invariante más amplio de "todo
    endpoint protegido usa alguna de las cuatro factories". No puede: deriva
    ``protected`` de ``_is_protected``, o sea de la propiedad misma, así que
    un endpoint que no use ninguna queda FUERA del conjunto escaneado en vez
    de aparecer como ofensor. Ese invariante lo verifica
    ``test_every_route_carries_an_authorization_decision``.

    ``_requires_collection_id`` busca literalmente el segmento
    ``{collection_id}`` y el campo de body ``collection_id`` (ADR-040
    rename-restante, task 3.7).

    Traza a: design §7 S3 (generalización del guardrail), review adversarial
    B3.2 (fail-open latente de require cuando collection_id is None).
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    protected = [r for r in app.routes if isinstance(r, APIRoute) and _is_protected(r)]
    collection_scoped = [r for r in protected if _uses_require(r) or _uses_require_admin_subject(r)]

    # No-vacuidad, anclada en el SUBCONJUNTO verificado. 7 = las rutas de
    # ``require_admin_subject()``: las cinco de fuentes (GET/POST /sources,
    # POST /sources/upload, GET /sources/formats, DELETE /sources/{id}) y las
    # dos del hueco declarado (POST /documents/generate, POST
    # /validate/test-case). La bitácora ya no cuenta: pasó a
    # ``require_admin_subject_many()`` (bitacora-seleccion-multiple), cuya lista
    # requerida verifica ``test_every_multi_collection_route_requires_a_collection_id_list``.
    # ``require()`` no tiene llamadores hoy y no aporta ninguna.
    assert len(collection_scoped) >= 7, (
        f"Guardrail found only {len(collection_scoped)} collection-scoped protected routes "
        "(require() or require_admin_subject()); expected >= 7 (the sources surface, "
        "/documents/generate, /validate/test-case). Either the detection is broken or "
        "routes moved to another factory — fix the guardrail before trusting it."
    )

    offenders = [r.path for r in collection_scoped if not _requires_collection_id(r)]
    assert not offenders, (
        "FAIL-OPEN RISK (design §3): these endpoints authorize against ONE collection "
        "(require() or require_admin_subject()) but do NOT require a collection_id "
        f"(path param or required body field): {offenders}. Both factories reject a "
        "missing collection_id today, but a route like this lives on that branch staying "
        "closed. Make collection_id mandatory (path param or required body field), or "
        "switch to require_org()/require_scope() if the route's axis is not a collection."
    )


def _declares_required_collection_id_list(route: Any) -> bool:
    """The route declares ``collection_id`` as a REQUIRED query parameter of type list.

    Two shapes count: a plain query parameter named ``collection_id``, or a field
    of a Pydantic query model (``query: Annotated[Model, Query()]``), which is
    how ``GET /drive-sync-events`` declares it.
    """
    for param in route.dependant.query_params:
        fields = getattr(param.field_info.annotation, "model_fields", None)
        if fields is not None:
            field = fields.get("collection_id")
        elif (param.alias or param.name) == "collection_id":
            field = param.field_info
        else:
            continue
        if field is not None and field.is_required() and get_origin(field.annotation) is list:
            return True
    return False


def _multi_collection_routes(app: Any) -> list[Any]:
    from fastapi.routing import APIRoute

    return [
        r for r in app.routes if isinstance(r, APIRoute) and _uses_require_admin_subject_many(r)
    ]


def _multi_collection_list_offenders(app: Any) -> list[str]:
    return [
        r.path
        for r in _multi_collection_routes(app)
        if not _declares_required_collection_id_list(r)
    ]


def test_every_multi_collection_route_requires_a_collection_id_list() -> None:
    """GUARDRAIL (spec api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin):
    toda ruta con ``require_admin_subject_many()`` MUST declarar ``collection_id``
    como parametro de query REQUERIDO de tipo lista.

    Hermano de ``test_no_protected_endpoint_allows_optional_project_id``, para la
    quinta factory. La factory ya rechaza la lista vacia con 403; este guard es
    la defensa en profundidad del mismo argumento: una ruta que no declara la
    lista vive de que esa rama siga cerrada, y ademas no la publica en OpenAPI.

    Dos mitades, porque una sola no prueba nada: en produccion encuentra al
    menos una ruta (piso ``>= 1``: un filtro que no matchea nada pasa siempre),
    y sobre una app de fixture el detector REPORTA las rutas mal declaradas.
    """
    from mobeats_kb.api.dependencies.rbac import require_admin_subject_many
    from mobeats_kb.api.main import app

    routes = _multi_collection_routes(app)
    assert len(routes) >= 1, (
        "anti-vacuity: no route uses require_admin_subject_many(); GET /drive-sync-events "
        "should. Fix the detection before trusting this guardrail."
    )
    assert _multi_collection_list_offenders(app) == [], (
        "these routes authorize with require_admin_subject_many() but do NOT declare "
        f"collection_id as a required list query parameter: {_multi_collection_list_offenders(app)}"
    )

    fixture = FastAPI()

    @fixture.get("/multi/missing")
    async def _missing(authorized: Any = Depends(require_admin_subject_many())) -> None:
        del authorized

    @fixture.get("/multi/scalar")
    async def _scalar(
        collection_id: Annotated[str, Query()],
        authorized: Any = Depends(require_admin_subject_many()),
    ) -> None:
        del collection_id, authorized

    # A list, but OPTIONAL: the annotation alone is ``list[str]``, so only the
    # ``is_required()`` half of the detector can report it. Without this route,
    # dropping that half would leave the guard green.
    @fixture.get("/multi/optional")
    async def _optional(
        collection_id: Annotated[list[str], Query()] = [],  # noqa: B006 — fixture, never invoked
        authorized: Any = Depends(require_admin_subject_many()),
    ) -> None:
        del collection_id, authorized

    @fixture.get("/multi/ok")
    async def _ok(
        collection_id: Annotated[list[str], Query()],
        authorized: Any = Depends(require_admin_subject_many()),
    ) -> None:
        del collection_id, authorized

    assert sorted(_multi_collection_list_offenders(fixture)) == [
        "/multi/missing",
        "/multi/optional",
        "/multi/scalar",
    ]


def test_every_route_carries_an_authorization_decision() -> None:
    """GUARDRAIL (spec api-endpoints §require-org-para-endpoints-de-alcance-organizacion):
    "todo endpoint protegido MUST usar ``require()`` **o** ``require_org()``".

    THIS is the test that verifies that MUST, and it exists because the
    neighbouring guardrail CANNOT. That one derives its route set from
    ``_is_protected``, i.e. from the very property it then checks — so an
    endpoint using NEITHER guard is not reported as an offender, it is simply
    absent from the set it scans. A circular filter cannot detect the case it
    filters out. (Its docstring used to claim it verified this wider
    invariant; that claim was corrected when this test was added.)

    Direction matters: this one walks EVERY route and subtracts an explicit,
    reasoned allowlist. The default for a new endpoint is therefore FAILURE,
    not silence.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    api_routes = [r for r in app.routes if isinstance(r, APIRoute)]

    # Non-vacuity, same convention as the sibling guardrail: an empty scan
    # would make the assertion below pass while checking nothing.
    assert len(api_routes) >= 14, (
        f"Route introspection found only {len(api_routes)} APIRoutes — the app failed to "
        "build or the introspection broke. Fix that before trusting this guardrail."
    )

    unguarded = sorted(
        f"{method} {route.path}"
        for route in api_routes
        if not _is_protected(route)
        for method in route.methods
        if (method, route.path) not in _NO_AUTHORIZATION_DECISION
    )
    assert not unguarded, (
        "These routes carry NO authorization decision — neither require() nor "
        f"require_org() — and are not in the reasoned allowlist: {unguarded}. Either "
        "guard them, or add them to _NO_AUTHORIZATION_DECISION with the reason why "
        "authentication alone is sufficient. Do NOT add an entry to silence this test "
        "without that reason: the allowlist is the only place an endpoint can legally "
        "have no guard, so an unexplained entry is a fail-open with a comment on it."
    )

    # The allowlist must not rot. A stale entry pre-approves whatever claims
    # that path next. This is not hypothetical: POST /auth/logout WAS listed
    # here (self-referential shape, same as GET /me) until identity-authz-
    # and-areas §5 removed the endpoint outright — Google publishes no
    # end_session_endpoint and its ID tokens carry no `jti`, so server-side
    # logout via a jti-keyed blacklist cannot exist once Google is the IdP.
    # This very assertion is what forced that entry out at the same time,
    # instead of leaving a blanket exemption behind for a route that no
    # longer exists.
    live = {(method, route.path) for route in api_routes for method in route.methods}
    stale = sorted(f"{m} {p}" for (m, p) in _NO_AUTHORIZATION_DECISION if (m, p) not in live)
    assert not stale, (
        f"_NO_AUTHORIZATION_DECISION lists routes that no longer exist: {stale}. Remove "
        "them — a stale exemption pre-approves whatever takes that path next."
    )


def test_guard_accepts_require_org_as_valid_authorization_decision() -> None:
    """spec api-endpoints §require-org-para-endpoints-de-alcance-organizacion:
    'el guardián acepta require_org como decisión de autorización válida'.

    An ad hoc endpoint protected ONLY by ``require_org()`` — no
    ``{collection_id}`` path param, no ``collection_id`` body field, nothing —
    MUST be recognized by the guardrail's introspection as PROTECTED, and
    MUST NOT be flagged as a fail-open offender: require_org() is one of the
    four valid authorization decisions, and only the collection-scoped ones
    (require() and require_admin_subject()) are held to the collection_id
    requirement.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.dependencies.rbac import require_org

    test_app = FastAPI()

    @test_app.post("/org-scoped-probe")
    async def endpoint(
        claims: Claims = Depends(require_org(_ADMIN_PERMISSION)),
    ) -> dict[str, Any]:
        return {"ok": True}

    route = next(
        r for r in test_app.routes if isinstance(r, APIRoute) and r.path == "/org-scoped-probe"
    )

    assert _uses_require_org(route), "require_org()-protected route must be detected as such"
    assert not _uses_require(route), "require_org() must NOT be mistaken for require()"
    assert _is_protected(route), (
        "the guardian must recognize require_org() as protected, not flag it as a bypass"
    )
    # And the collection_id requirement — which DOES apply to require() and
    # require_admin_subject() routes — must never be evaluated against a
    # require_org() route. Same filter as the guardrail above.
    collection_scoped = _uses_require(route) or _uses_require_admin_subject(route)
    require_protected_offenders = (
        [route.path] if collection_scoped and not _requires_collection_id(route) else []
    )
    assert require_protected_offenders == [], (
        "a require_org()-protected route must never be flagged as a collection_id offender"
    )


def test_guard_recognizes_require_content_reader_by_its_own_prefix() -> None:
    """spec api-endpoints, sexta factory (inventario-documentos-por-cliente, D16).

    ``require_content_reader()`` protects a route with NO ``collection_id`` anywhere in
    the request (the collection comes from the authorized row), so the guardrail MUST:

    - recognize it as protected (else ``GET /sources/{source_id}/download`` is reported
      by ``test_every_route_carries_an_authorization_decision`` as unguarded);
    - NOT take it for ``require()``, ``require_scope()`` or ``require_admin_subject()``
      (the trailing dot of each prefix is what keeps them apart);
    - NOT count it for the collection-scoped guardrail, which would flag it for lacking
      a ``collection_id`` that it must not have.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.dependencies.rbac import require_content_reader

    test_app = FastAPI()

    @test_app.get("/content-reader-probe/{source_id}")
    async def endpoint(
        source_id: str,
        reader: Any = Depends(require_content_reader()),
    ) -> dict[str, Any]:
        return {"ok": True}

    route = next(
        r
        for r in test_app.routes
        if isinstance(r, APIRoute) and r.path == "/content-reader-probe/{source_id}"
    )

    assert _uses_require_content_reader(route)
    assert _is_protected(route)
    assert not _uses_require(route)
    assert not _uses_require_scope(route)
    assert not _uses_require_admin_subject(route)
    assert not _uses_require_admin_subject_many(route)


# ---------------------------------------------------------------------------
# require_org(action) — authorizes against the caller's ORG-scoped grant,
# never resolves collection_id (spec §require-org-para-endpoints-de-alcance-
# organizacion).
# ---------------------------------------------------------------------------


def _app_with_require_org(
    *,
    action: str,
    is_admin: bool,
    admin_permissions: tuple[str, ...] = (),
    sub: str = "user-1",
) -> FastAPI:
    """Build a minimal app exercising require_org(permission) via TestClient.

    Overrides get_identity_resolver directly (not make_identity_override's
    passthrough) so the resolved identity carries the exact ``AccessProfile``
    this test wants to exercise.

    PR2b: el sujeto pasó de ``org_role: str | None`` (el rol del grant de
    alcance ``org``, de ``role_grants``) a ``is_admin`` + ``admin_permissions``
    (el ``AccessProfile`` resuelto). No es un renombre del parametro: el eje
    viejo tenia UN valor ordenado por usuario y el nuevo tiene un booleano de
    tipo de sujeto mas un conjunto disperso de permisos, asi que
    "insuficiente" dejo de significar "un tier mas abajo" y pasa a significar
    "esa clave no esta en el conjunto".
    """
    del sub
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import require_org
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity

    test_app = FastAPI()
    register_exception_handlers(test_app)

    c = _claims(project_ids=(), roles={})
    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    class _SubjectResolver:
        async def resolve(
            self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
        ) -> ResolvedIdentity:
            del email, sub, iat, raw
            return ResolvedIdentity(
                user_id="user-1",
                org_id=c.org_id,
                status="active",
                email="org-role@test.invalid",
                display_name="Org Role Test",
                access=AccessProfile(
                    is_admin=is_admin,
                    admin_permissions=admin_permissions,
                ),
            )

    @test_app.post("/org-only")
    async def endpoint(
        claims: Claims = Depends(require_org(action)),
    ) -> dict[str, Any]:
        return {"ok": True, "sub": claims.sub}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = lambda: _SubjectResolver()
    return test_app


def test_require_org_authorizes_without_project_id() -> None:
    """spec api-endpoints §require-org-para-endpoints-de-alcance-organizacion:
    'require_org autoriza sin mirar project_id'.

    El sujeto Admin con el permiso de administracion concedido pasa
    ``require_org(...)`` sin NINGUN project_id en el request — el endpoint no
    declara ni path param ``{project_id}`` ni campo ``project_id`` en el body.

    (Reapuntado en PR2b: el cuerpo del test cambia de sujeto —de un grant de
    alcance ``org`` con rol ``org_admin`` al sujeto Admin con su
    ``permission_key``— y conserva el nombre porque conserva la propiedad, tal
    como el delta lo autoriza: "si el nombre se conserva, MUST actualizarse su
    cuerpo".)
    """
    app = _app_with_require_org(
        action=_ADMIN_PERMISSION,
        is_admin=True,
        admin_permissions=(_ADMIN_PERMISSION,),
    )
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post("/org-only", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["ok"] is True


def test_require_org_without_org_grant_raises_403() -> None:
    """Un llamante que NO es el sujeto Admin MUST ser rechazado.

    Antes: ``org_role=None`` mapeaba a ``Role.NONE`` (permisos vacios). Ahora:
    ``is_admin=False``, y la disyuncion de sujetos de ``is_permission_granted``
    lo rechaza aunque la clave estuviera en su conjunto. Nunca un pase
    implicito.
    """
    app = _app_with_require_org(
        action=_ADMIN_PERMISSION,
        is_admin=False,
        admin_permissions=(_ADMIN_PERMISSION,),
    )
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post("/org-only", headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")


def test_require_org_with_insufficient_org_role_raises_403() -> None:
    """Un Admin al que le falta ESE permiso no satisface ``require_org(...)``.

    Antes lo probaba un grant ``viewer`` contra ``ADMIN``, o sea "un tier mas
    abajo". Ese encuadre ya no existe: aca el sujeto es el correcto y lo que
    falta es la CLAVE. Es una propiedad mas fuerte que la vieja, porque no
    depende de que exista un orden entre permisos — depende de que la concesion
    sea dispersa.
    """
    app = _app_with_require_org(
        action=_ADMIN_PERMISSION,
        is_admin=True,
        admin_permissions=("vincular_carpetas_drive",),
    )
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post("/org-only", headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"


# ===========================================================================
# conversation-domain-backend (lote #2b-1), Fase 3 — U3
#
# Two additions, both unit-level, both about the SAME invariant seen from two
# sides: WHO the caller is has to reach Postgres for RLS to be able to filter
# by person, and an EMPTY caller identity has to be refused at the HTTP edge
# instead of quietly turning into a 0-row read.
#
# WHY `set_tenant_guc`'s test lives in THIS file and not next to the helper:
# `tasks.md` Fase 3 assigns it here, and the change's file ledger opens exactly
# three files for U3 (`tenant_guc.py`, `api/dependencies/rbac.py`, and this
# test). Its natural home would be a persistence-side unit test; the two tests
# below are kept adjacent instead because they are the two halves of one
# decision (design Decisions 5 and 6) and reading them together is what makes
# the split — the GUC is set for EVERY caller including the worker, the 403 is
# raised only at the HTTP edge — legible.
# ===========================================================================


class _StatementSpyConnection:
    """Records every statement and bound-parameter dict handed to ``execute``.

    Duck-typed against ``AsyncConnection``: ``set_tenant_guc`` only ever calls
    ``await connection.execute(clause, params)``, and its parameter is typed
    under ``TYPE_CHECKING`` only, so no real engine, driver or container is
    needed to observe exactly what it would send.
    """

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    async def execute(self, statement: Any, parameters: Any = None) -> None:
        self.calls.append((str(statement), parameters))


async def test_set_tenant_guc_sets_current_user_id_as_set_local() -> None:
    """spec conversation-persistence §guc-app-current-user-id-aterriza-con-politica-que-lo-consume.

    `set_tenant_guc` MUST execute DOS statements, y la SEGUNDA MUST setear
    `app.current_user_id` desde `claims.sub`.

    (Eran TRES hasta PR2b. `app.current_project_ids` se retiro en la unidad
    2b.4: se seteaba en TODO request, NINGUNA politica lo leia, y su valor salia
    de `claims.project_ids`, que dejo de ser un eje de autorizacion. Lo encontro
    `test_no_production_module_authorizes_on_claims_project_ids`, no una
    revision de codigo.)

    - via `set_config(..., true)` — the function form of SET LOCAL, so the value
      dies with the transaction. A session-global `SET` is the R7 vector the
      helper exists to avoid: the next request on a reused pooled connection
      would inherit the previous caller's IDENTITY, and every conversation
      policy compares against exactly that GUC.
    - as a BOUND parameter. The `sub` is an issuer-controlled string; the test
      asserts the literal never appears in the SQL text, which is what rules out
      interpolation rather than merely preferring against it.
    """
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc

    sub = "auth0|owner-a-7f3d"
    claims = Claims(
        sub=sub,
        org_id=str(uuid.uuid4()),
        project_ids=(_VALID_PROJECT,),
        roles={_VALID_PROJECT: "analyst"},
        jti="jti-guc",
        exp=9999999999,
    )
    spy = _StatementSpyConnection()

    await set_tenant_guc(spy, claims)  # type: ignore[arg-type]

    assert len(spy.calls) == 2, (
        f"set_tenant_guc MUST execute DOS statements (org_id, user_sub); "
        f"got {len(spy.calls)}: {[sql for sql, _ in spy.calls]!r}"
    )
    # Y NINGUNA de las dos puede ser el GUC retirado. Sin esta asercion, un
    # `== 2` se satisface tambien si alguien saca el de usuario y deja el de
    # project_ids: el conteo seria el mismo y el test verde, con las politicas
    # de conversaciones leyendo cero filas.
    assert not [sql for sql, _ in spy.calls if "app.current_project_ids" in sql], (
        "`app.current_project_ids` se retiro en PR2b y NO debe volver: "
        f"{[sql for sql, _ in spy.calls]!r}"
    )

    user_sub_idxs = [i for i, (sql, _) in enumerate(spy.calls) if "app.current_user_id" in sql]
    assert user_sub_idxs == [1], (
        f"exactly ONE statement must name app.current_user_id, and it must be the second; "
        f"found it at {user_sub_idxs!r} of {[sql for sql, _ in spy.calls]!r}"
    )

    # `spy.calls[1]`, no `[2]`: `app.current_project_ids` era la segunda de
    # tres y se retiro en PR2b, asi que el GUC de usuario paso a ser la
    # ULTIMA de dos. El indice se DERIVA de `user_sub_idxs` de arriba en vez
    # de repetirse a mano, para que las dos aserciones no puedan discrepar.
    user_guc_sql, user_guc_params = spy.calls[user_sub_idxs[0]]
    assert "set_config(" in user_guc_sql, (
        f"the user_sub GUC MUST be set with set_config(..., true) — the SET LOCAL form. Got: {user_guc_sql!r}"
    )
    assert ", true)" in user_guc_sql, (
        f"set_config's third argument MUST be true (SET LOCAL semantics). A global SET leaks the "
        f"caller's identity onto the next transaction of a pooled connection (R7). Got: {user_guc_sql!r}"
    )
    assert not user_guc_sql.strip().upper().startswith("SET "), (
        f"MUST NOT be a session-global SET statement. Got: {user_guc_sql!r}"
    )
    assert user_guc_params == {"sub": sub}, (
        f"claims.sub MUST travel as a bound parameter named 'sub'. Got: {user_guc_params!r}"
    )
    assert sub not in user_guc_sql, (
        f"the sub literal MUST NOT appear in the statement text (that would be string "
        f"interpolation, not binding). Statement: {user_guc_sql!r}"
    )


class _ExplodingSessionFactory:
    """A session factory that records every call and refuses to open anything.

    THE POINT OF SPYING THE FACTORY RATHER THAN THE STATEMENTS: the requirement
    is "reject BEFORE opening the transaction", and a statement-level spy can
    only ever prove "no business statement ran" — a weaker claim that is also
    true when the transaction opened and rolled back empty. Calling the
    sessionmaker is the exact moment the transaction boundary starts, so a spy
    here proves literally what the scenario name says. It is also a UNIT test,
    so unlike the connection-level corroboration it cannot skip itself away when
    Docker is down.
    """

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self) -> object:
        self.calls.append("session-factory-invoked")
        raise RuntimeError("the transaction MUST NOT have been opened")


def _app_with_session_spy(claims: Claims, spy: _ExplodingSessionFactory) -> FastAPI:
    """Minimal app whose handler opens a transaction the way every real router does."""
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = claims
    mock_rbac = MagicMock(spec=RbacService)

    @test_app.get("/collections/{collection_id}/conversations-probe")
    async def probe(
        collection_id: str,
        _claims: Claims = Depends(require()),
        sm: Any = Depends(get_sessionmaker),
    ) -> dict[str, Any]:
        sm()  # the composition root's step 2 — opening the request transaction
        return {"ok": True}

    @test_app.delete("/collections/{collection_id}/conversations-probe")
    async def delete_probe(
        collection_id: str,
        _claims: Claims = Depends(require()),
        sm: Any = Depends(get_sessionmaker),
    ) -> dict[str, Any]:
        # conversation-hard-delete: the SAME guard, exercised through a DELETE
        # method — require() does not branch on HTTP method, so this proves
        # that explicitly rather than only by construction.
        sm()
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac
    test_app.dependency_overrides[get_sessionmaker] = lambda: spy
    return test_app


def test_empty_sub_claim_returns_403_before_opening_transaction() -> None:
    """spec conversation-endpoints §guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion.

    A verified token whose `sub` is the empty string MUST be refused with 403
    problem+json, and the refusal MUST happen BEFORE the request transaction is
    opened.

    WHY THE EDGE AND NOT RLS: with an empty `sub` the policies still fail closed
    — `NULLIF(current_setting('app.current_user_id', true), '')` is NULL and
    matches no row — but the caller would then see a 404 on a conversation that
    really is theirs, or a 500 from a WITH CHECK violation on a write. Neither
    tells the truth. The noisy failure belongs at the edge, in ONE place, so it
    covers `/query`, the four conversation routes, and every protected endpoint
    added later.

    Same shape as the treatment `_resolve_collection_id` already gives
    `collection_id=""`: a falsy identity is not "absent", it is invalid, and it is
    refused rather than carried forward into SQL.
    """
    spy = _ExplodingSessionFactory()
    claims = Claims(
        sub="",  # the whole point
        org_id=str(uuid.uuid4()),
        project_ids=(_VALID_PROJECT,),
        roles={_VALID_PROJECT: "analyst"},
        jti="jti-empty-sub",
        exp=9999999999,
    )
    client = TestClient(_app_with_session_spy(claims, spy), raise_server_exceptions=False)

    probe_path = f"/collections/{_VALID_PROJECT}/conversations-probe"
    for method in ("get", "delete"):
        # conversation-hard-delete extends this test to the fourth route: the
        # guard lives in require() and does not branch on HTTP method, so it
        # MUST refuse a DELETE exactly like it refuses a GET.
        resp = getattr(client, method)(probe_path, headers=_BEARER)

        assert resp.status_code == 403, (
            f"{method.upper()}: an empty `sub` claim MUST be refused with 403, got "
            f"{resp.status_code}: {resp.text}"
        )
        assert "application/problem+json" in resp.headers.get("content-type", ""), (
            f"{method.upper()}: the refusal MUST be RFC 7807, got content-type "
            f"{resp.headers.get('content-type')!r}"
        )
        assert set(resp.json().keys()) == {"type", "title", "status", "detail", "instance"}

    assert spy.calls == [], (
        f"the transaction MUST NOT be opened before the guard rejects, for GET or DELETE: the "
        f"session factory was invoked {len(spy.calls)} time(s)"
    )


def test_non_empty_sub_claim_reaches_the_session_factory() -> None:
    """Triangulation for the test above — it proves the spy is REACHABLE.

    Without this companion, `spy.calls == []` would also hold if the handler
    simply never touched the session factory, and the guard test would pass for
    a reason that has nothing to do with the guard. Here the `sub` is non-empty,
    so the guard MUST let the request through and the factory MUST be invoked
    exactly once.
    """
    spy = _ExplodingSessionFactory()
    claims = _claims()  # sub="user-1"
    client = TestClient(_app_with_session_spy(claims, spy), raise_server_exceptions=False)

    resp = client.get(f"/collections/{_VALID_PROJECT}/conversations-probe", headers=_BEARER)

    assert spy.calls == ["session-factory-invoked"], (
        f"a non-empty `sub` MUST pass the guard and reach the transaction boundary; "
        f"factory calls: {spy.calls!r}"
    )
    # The spy raises once reached, so the response is the generic 500 — asserted
    # so this test cannot be mistaken for a happy-path assertion.
    assert resp.status_code == 500, (
        f"the spy raises on purpose once reached; expected 500, got {resp.status_code}"
    )


# =========================================================================== #
# PR3c, unidad 3.4 — `require_scope()`, la CUARTA factory                     #
#                                                                             #
# spec general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed#
#                                                                             #
# `require()` NO se relaja: su rama `collection_id is None` sigue siendo        #
# fail-closed INCONDICIONAL y su guardrail sigue exigiendo collection_id a todo #
# endpoint que la use. Lo que se agrega es el hermano explicito para los       #
# endpoints cuyo scope es una CONVERSACION (un area, o General) y no una       #
# coleccion escalar — el mismo precedente que `require_org()` fijo para los    #
# endpoints sin coleccion en scope.                                            #
# =========================================================================== #

_SCOPE_AREA = str(uuid.uuid4())


def _scope_claims(*, sub: str = "user-1", access: Any = None) -> Claims:
    """Claims con el `AccessProfile` NUEVO declarado explicitamente.

    `kb_access` gana sobre la traduccion del rol viejo que hace
    `_legacy_access_profile` — ver su docstring: la traduccion existe para no
    editar decenas de tests viejos, no para ganarle a uno que dice
    explicitamente que sujeto quiere probar.
    """
    claims = Claims(
        sub=sub,
        org_id=str(uuid.uuid4()),
        project_ids=(),
        roles={},
        jti="jti-scope",
        exp=9999999999,
    )
    if access is not None:
        object.__setattr__(claims, "kb_access", access)
    return claims


def _make_scope_app(
    *,
    permission: str | None = None,
    claims_to_return: Claims | None = None,
    authorize_scope_return: tuple[str, ...] = (),
    authorize_scope_side_effect: Exception | None = None,
) -> tuple[FastAPI, MagicMock]:
    """App minima que ejercita `require_scope(permission)` y expone lo que devuelve.

    Devuelve tambien el mock de `RbacService` para poder aseverar CON QUE scope
    se llamo — que es la mitad que un 200 no prueba.
    """
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import AuthorizedScope, get_rbac_service, require_scope
    from mobeats_kb.api.error_handlers import register_exception_handlers

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = claims_to_return or _scope_claims()

    mock_rbac = MagicMock(spec=RbacService)
    if authorize_scope_side_effect is not None:
        mock_rbac.authorize_scope.side_effect = authorize_scope_side_effect
    else:
        mock_rbac.authorize_scope.return_value = authorize_scope_return

    @test_app.post("/scoped")
    async def endpoint(
        body: dict[str, Any],
        authorized: AuthorizedScope = Depends(require_scope(permission)),
    ) -> dict[str, Any]:
        del body
        return {
            "sub": authorized.claims.sub,
            "scope_kind": authorized.scope.kind,
            "area_ids": list(authorized.scope.area_ids),
            "collection_ids": list(authorized.collection_ids),
            "is_admin": authorized.profile.is_admin,
            "platform_permissions": list(authorized.profile.platform_permissions),
        }

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac
    return test_app, mock_rbac


_SCOPE_AREA_B = str(uuid.uuid4())


def test_require_scope_authorizes_a_declared_selection() -> None:
    """The selection declared in the body reaches `authorize_scope` as is, in order.

    consulta-multi-area-coleccion D2: `scope_kind: "selection"` plus `entries`,
    a whole area (`sensitivities: null`) and an explicit folder subset.
    """
    from mobeats_kb.domain.value_objects.access import Sensitivity
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry

    app, rbac = _make_scope_app(authorize_scope_return=("col-1", "col-2"))
    with TestClient(app) as client:
        response = client.post(
            "/scoped",
            json={
                "scope_kind": "selection",
                "entries": [
                    {"area_id": _SCOPE_AREA, "sensitivities": None},
                    {"area_id": _SCOPE_AREA_B, "sensitivities": ["confidencial"]},
                ],
            },
            headers=_BEARER,
        )

    assert response.status_code == 200, response.text
    assert response.json()["scope_kind"] == "selection"
    assert response.json()["area_ids"] == [_SCOPE_AREA, _SCOPE_AREA_B]
    assert rbac.authorize_scope.call_args.kwargs["scope"] == ConversationScope.selection(
        (
            ScopeEntry(area_id=_SCOPE_AREA, sensitivities=None),
            ScopeEntry(area_id=_SCOPE_AREA_B, sensitivities=frozenset({Sensitivity.CONFIDENCIAL})),
        )
    )


def test_require_scope_hands_the_authorized_set_to_the_handler() -> None:
    """LA RAZON POR LA QUE ESTA FACTORY DEVUELVE UN OBJETO Y NO SOLO `Claims`.

    El conjunto que el handler usa MUST ser EXACTAMENTE el que se autorizo. Si
    la dependencia solo devolviera `claims`, el handler tendria que rearmarlo
    desde `profile.collection_ids` — el propio comentario de `query.py` ya
    advertia que eso seria "autorizar por alcance en el handler", que es el eje
    que el design separa a proposito.
    """
    app, _ = _make_scope_app(authorize_scope_return=("col-A", "col-B"))
    with TestClient(app) as client:
        response = client.post("/scoped", json={"scope_kind": "general"}, headers=_BEARER)

    assert response.status_code == 200, response.text
    assert response.json()["collection_ids"] == ["col-A", "col-B"]


def test_authorized_scope_exposes_the_resolved_profile() -> None:
    """`AuthorizedScope.profile` MUST be the SAME `AccessProfile` `_dep` already

    resolved to authorize — not a second lookup, not omitted.

    `require_scope()`'s `_dep` receives `profile: AccessProfile =
    Depends(get_current_access_profile)` and uses it to call
    `rbac.authorize_scope(profile=profile, ...)`, but used to DISCARD it when
    building `AuthorizedScope(claims=..., scope=..., collection_ids=...)`. A
    caller that needs the profile (e.g. to gate a platform permission like
    `ver_consumo`) had no way to reach it without re-resolving `AccessProfile`
    a second time in the handler — a second source of the same truth this
    dependency exists to avoid. This proves the field is populated with the
    Admin subject, whose `platform_permissions` is always empty by the
    subjects-are-disjoint invariant (`is_permission_granted`).
    """
    from mobeats_kb.ports.identity_port import AccessProfile

    admin_access = AccessProfile(is_admin=True, collection_ids=(), admin_permissions=())
    app, _ = _make_scope_app(claims_to_return=_scope_claims(access=admin_access))
    with TestClient(app) as client:
        response = client.post("/scoped", json={"scope_kind": "general"}, headers=_BEARER)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_admin"] is True
    assert body["platform_permissions"] == []


def test_require_scope_rejects_an_unknown_discriminator_with_403_not_500() -> None:
    """UN SCOPE IRRESOLUBLE SE RECHAZA, y por el camino de autorizacion.

    Spec: "Un request cuyo scope no se pueda resolver MUST rechazarse". El
    `ValidationError` del valor MUST NO escaparse como 500: un discriminador
    desconocido es una decision de autorizacion negativa, no un fallo del
    servidor. Y MUST NOT degradar a General, que los uniria del lado permisivo.
    """
    app, rbac = _make_scope_app()
    with TestClient(app) as client:
        response = client.post("/scoped", json={"scope_kind": "organizacion"}, headers=_BEARER)

    assert response.status_code == 403, response.text
    rbac.authorize_scope.assert_not_called()


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"scope_kind": "area", "area_id": _SCOPE_AREA}, id="legacy-area-kind"),
        pytest.param({"scope_kind": "selection"}, id="selection-without-entries"),
        pytest.param({"scope_kind": "selection", "entries": []}, id="empty-selection"),
        pytest.param(
            {"scope_kind": "general", "entries": [{"area_id": _SCOPE_AREA, "sensitivities": None}]},
            id="general-with-entries",
        ),
        pytest.param(
            {"scope_kind": "selection", "entries": [{"area_id": _SCOPE_AREA, "sensitivities": []}]},
            id="entry-without-folders",
        ),
        pytest.param(
            {
                "scope_kind": "selection",
                "entries": [{"area_id": _SCOPE_AREA, "sensitivities": ["secreto"]}],
            },
            id="unknown-sensitivity",
        ),
        pytest.param(
            {
                "scope_kind": "selection",
                "entries": [
                    {"area_id": _SCOPE_AREA, "sensitivities": None},
                    {"area_id": _SCOPE_AREA, "sensitivities": ["confidencial"]},
                ],
            },
            id="repeated-area",
        ),
        pytest.param(
            {
                "scope_kind": "selection",
                "entries": [{"area_id": f"a-{i}", "sensitivities": None} for i in range(101)],
            },
            id="101-entries",
        ),
        pytest.param({"scope_kind": "selection", "entries": "nope"}, id="entries-not-a-list"),
    ],
)
def test_require_scope_rejects_an_illegal_scope_shape_with_403(body: dict[str, Any]) -> None:
    """Every illegal shape is a 403 in the dependency, never a 422 nor a 500.

    query-scope-selection §el-alcance-es-general-o-una-seleccion-de-entradas-por-area,
    and `scope_kind: "area"` is no longer legal (D2). `authorize_scope` is never
    reached: the shape is refused before any authorization decision.
    """
    app, rbac = _make_scope_app()
    with TestClient(app) as client:
        response = client.post("/scoped", json=body, headers=_BEARER)

    assert response.status_code == 403, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    rbac.authorize_scope.assert_not_called()


def test_require_scope_on_a_follow_up_ignores_a_legal_body_selection() -> None:
    """P5: with `conversation_id`, a LEGAL body scope is neither authorized nor used.

    The dependency authorizes the innocuous General instead (design D3, step 0):
    a body naming an area the caller has no grant on MUST NOT reject the
    follow-up, and the persisted scope is re-authorized later, at step 4c.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    app, rbac = _make_scope_app()
    with TestClient(app) as client:
        response = client.post(
            "/scoped",
            json={
                "conversation_id": str(uuid.uuid4()),
                "scope_kind": "selection",
                "entries": [{"area_id": _SCOPE_AREA, "sensitivities": None}],
            },
            headers=_BEARER,
        )

    assert response.status_code == 200, response.text
    assert rbac.authorize_scope.call_args.kwargs["scope"] == ConversationScope.general()


def test_require_scope_on_a_follow_up_still_rejects_an_illegal_shape() -> None:
    """The parse runs before knowing whether the scope will be used: still 403."""
    app, rbac = _make_scope_app()
    with TestClient(app) as client:
        response = client.post(
            "/scoped",
            json={"conversation_id": str(uuid.uuid4()), "scope_kind": "area", "area_id": "x"},
            headers=_BEARER,
        )

    assert response.status_code == 403, response.text
    rbac.authorize_scope.assert_not_called()


def test_require_scope_with_no_declared_scope_falls_back_to_general() -> None:
    """AUSENTE NO ES IRRESOLUBLE, y la direccion del default esta razonada.

    Un request que no declara scope —los endpoints de conversacion, cuyo scope
    vive en la fila y no en el request— resuelve a General, que es SIEMPRE
    autorizable (UC-A5) y cuyo conjunto es el propio del llamante: no concede
    nada que no tuviera. Es la MISMA direccion que la migracion `b5c6d7e8f9a0`
    eligio para el DEFAULT de la columna, y por la misma razon escrita alli:
    "una conversacion cuyo scope nadie declaro no deberia reclamar en silencio
    un area que no tiene".

    NO es el fail-open que S3 cerro en `require()`: alli la rama devolvia
    `claims` SIN llamar a `rbac` en absoluto. Aca se autoriza, con el scope mas
    conservador que existe. `authorize_scope` SI se llama — eso es lo que este
    test fija.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    app, rbac = _make_scope_app()
    with TestClient(app) as client:
        response = client.post("/scoped", json={"question": "hola"}, headers=_BEARER)

    assert response.status_code == 200, response.text
    assert response.json()["scope_kind"] == "general"
    rbac.authorize_scope.assert_called_once()
    assert rbac.authorize_scope.call_args.kwargs["scope"] == ConversationScope.general()


def test_require_scope_rejects_an_empty_sub_before_authorizing() -> None:
    """LA GUARDA DE BORDE DE D6, REPETIDA EN LA CUARTA FACTORY.

    Las otras tres la tienen. Si esta se la saltea, un `sub` vacio llega al SQL
    y el llamante recibe un 404 sobre una conversacion que SI es suya, o un 500
    por violacion de `WITH CHECK` en una escritura. RLS contiene; el borde es lo
    que falla FUERTE.
    """
    app, rbac = _make_scope_app(claims_to_return=_scope_claims(sub=""))
    with TestClient(app) as client:
        response = client.post("/scoped", json={"scope_kind": "general"}, headers=_BEARER)

    assert response.status_code == 403, response.text
    rbac.authorize_scope.assert_not_called()


def test_require_scope_propagates_the_services_refusal() -> None:
    """Un area ajena -> 403, sin que la dependencia se lo trague."""
    app, _ = _make_scope_app(authorize_scope_side_effect=ForbiddenError("Forbidden"))
    with TestClient(app) as client:
        response = client.post(
            "/scoped",
            json={
                "scope_kind": "selection",
                "entries": [{"area_id": _SCOPE_AREA, "sensitivities": None}],
            },
            headers=_BEARER,
        )

    assert response.status_code == 403, response.text


def test_require_scope_passes_the_named_permission_through() -> None:
    """Autorizar por scope NO reemplaza al permiso nombrado.

    Sin esto, mover un endpoint de `require("compartir_conversaciones")` a
    `require_scope()` le quitaria su permiso en silencio.
    """
    app, rbac = _make_scope_app(permission="compartir_conversaciones")
    with TestClient(app) as client:
        response = client.post("/scoped", json={"scope_kind": "general"}, headers=_BEARER)

    assert response.status_code == 200, response.text
    assert rbac.authorize_scope.call_args.kwargs["permission"] == "compartir_conversaciones"


def test_require_scope_never_resolves_a_collection_id() -> None:
    """LO QUE DISTINGUE A LA CUARTA FACTORY, y por que el guardrail no le exige
    collection_id.

    `require_scope()` MUST NOT resolver ni exigir un identificador de coleccion
    —igual que `require_org()`—: su eje es el scope, no la carpeta. Si lo
    resolviera, un body con `collection_id` cambiaria la decision y volveriamos a
    tener los dos ejes conflados, que es exactamente lo que este cambio separa.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    app, rbac = _make_scope_app()
    with TestClient(app) as client:
        response = client.post(
            "/scoped",
            json={"collection_id": str(uuid.uuid4()), "question": "hola"},
            headers=_BEARER,
        )

    assert response.status_code == 200, response.text
    assert rbac.authorize_scope.call_args.kwargs["scope"] == ConversationScope.general()
    rbac.authorize.assert_not_called()


def test_require_scope_is_not_mistaken_for_require_by_the_guardrail() -> None:
    """EL FALSO POSITIVO QUE UN PREFIJO DE QUALNAME PRODUCE.

    `_uses_require` matchea el prefijo `"require."`. `require_scope`
    qualifica como `"require_scope.<locals>._dep"`, que NO empieza con
    `"require."` — pero es la clase de coincidencia que se rompe sola si
    alguien cambia el prefijo por un `startswith("require")`. Fijado con un
    test para que la rotura sea visible en vez de convertir a `require_scope`
    en un endpoint que el guardrail acusa de no exigir collection_id.
    """
    from mobeats_kb.api.dependencies.rbac import require, require_scope

    assert require_scope().__qualname__.startswith("require_scope.")
    assert not require_scope().__qualname__.startswith("require.")
    assert require().__qualname__.startswith("require.")


def test_the_guardrail_accepts_require_scope_as_a_valid_authorization_decision() -> None:
    """El invariante se GENERALIZA a cuatro; no se debilita.

    Sigue prohibiendo que un endpoint protegido no use NINGUNA de las cuatro.
    Lo que cambia es el conjunto de las validas, la misma operacion que S3 hizo
    al agregar `require_org()` y PR2b al agregar `require_admin_subject()`.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope

    probe = FastAPI()

    @probe.post("/probe")
    async def _handler(
        authorized: AuthorizedScope = Depends(require_scope()),
    ) -> dict[str, bool]:
        del authorized
        return {"ok": True}

    route = next(r for r in probe.routes if isinstance(r, APIRoute) and r.path == "/probe")

    assert _uses_require_scope(route)
    assert _is_protected(route), (
        "el guardrail generalizado MUST aceptar require_scope() como decision de "
        "autorizacion valida; si no, todo endpoint que la use se reporta como sin guarda"
    )
    assert not _uses_require(route), (
        "require_scope() MUST NOT contarse como require(): el guardrail le exigiria "
        "collection_id, que es justamente lo que esta factory no tiene"
    )


# ---------------------------------------------------------------------------
# PR3c unidad 3.4 -- the `require_scope()` guardrail, finally writable
#
# Spec: `query-answering`
#   §Scenario: el guardrail de scope declarado deja de ser verde por vacuidad
# Spec: `conversation-endpoints` §rutas-de-conversacion-propia-sin-coleccion-en-el-path
# Spec: `conversation-endpoints`
#   §toda-ruta-de-require-scope-declara-su-scope-o-esta-en-una-lista-razonada
# ---------------------------------------------------------------------------

#: Routes protected by ``require_scope()`` that do NOT declare a scope in the
#: request, each with the reason why that is correct rather than an omission.
#:
#: This list is the whole point of the guardrail. ``_resolve_conversation_scope``
#: defaults an undeclared scope to General -- deliberately, and argued at length
#: in ``api/dependencies/rbac.py``: the conversation endpoints cannot declare a
#: scope, because a conversation's scope lives in its ROW and a dependency has no
#: transaction with which to read it. General is the CONSERVATIVE choice there
#: (its set is exactly ``profile.collection_ids``, i.e. what the caller already
#: had), not a permissive one. But a default that is right for those routes is
#: silent for a content endpoint that simply forgot to declare, so putting one
#: here has to be a visible, reviewable act instead of an omission nobody sees.
_REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE: dict[tuple[str, str], str] = {
    ("GET", "/conversations"): (
        "The person-scoped conversation listing has no body to declare a scope in, and "
        "there is nothing for it to declare: its axis is the PERSON, and its boundary is "
        "RLS comparing owner_user_id against app.current_user_id. It uses require_scope() "
        "because the other three factories are wrong here -- require() fail-closes without "
        "a collection_id (and relaxing it is forbidden by general-query-scope), and "
        "require_org() is admin-only and would lock a Member's own history behind an "
        "administration permission. The undeclared scope resolves to General, whose "
        "authorized set this handler deliberately does not use as a filter."
    ),
}

#: areas-niveles-proyectos-mvp1 PR4 — the personal grouping. Same reason on all
#: seven routes, written once and applied by the loop below rather than pasted
#: seven times: a copied paragraph is where one of them would quietly acquire a
#: DIFFERENT reason nobody re-read.
_PERSONAL_PROJECT_REASON = (
    "A personal project has no content scope to declare. Its axis is the PERSON, and its "
    "boundary is RLS comparing owner_user_id against app.current_user_id -- the same shape "
    "as GET /conversations, which is why it lands in the same allowlist. The other three "
    "factories are mechanically wrong here: require() fail-closes without a collection_id (and "
    "relaxing it is forbidden by general-query-scope); require_org() demands the ADMIN "
    "subject, and is_permission_granted() returns `not is_admin and ...` for a platform key, "
    "so an Admin can never hold crear_proyectos and a Member is not an Admin -- 403 in both "
    "directions; require_admin_subject() is admin + collection. That same disjoint-axes rule "
    "is why creating does NOT use require_scope('crear_proyectos'): it would refuse the Admin, "
    "who MAY create. Creating uses require_scope() with no named permission plus the local "
    "predicate _can_create_personal_project (Admin OR crear_proyectos), one of the enumerated "
    "exceptions of rbac-authorization. The undeclared scope resolves to General, whose "
    "authorized set NONE of these handlers uses as a filter: a personal project has no "
    "collection_id at all, so there is nothing for that set to filter."
)
_REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE.update(
    dict.fromkeys(
        (
            ("POST", "/personal-projects"),
            ("GET", "/personal-projects"),
            ("GET", "/personal-projects/{project_id}"),
            ("PATCH", "/personal-projects/{project_id}"),
            ("DELETE", "/personal-projects/{project_id}"),
            ("PUT", "/personal-projects/{project_id}/conversations/{conversation_id}"),
            ("DELETE", "/personal-projects/{project_id}/conversations/{conversation_id}"),
        ),
        _PERSONAL_PROJECT_REASON,
    )
)

#: areas-niveles-proyectos-mvp1 Addendum 3 — the four routes that STOPPED being
#: nested under ``/collections/{collection_id}/`` and moved from ``require()`` to
#: ``require_scope()``. Same reason on all four, written once and applied by the
#: loop below for the same reason as the personal-project block above.
#:
#: The requirement spells the reason out and this is it verbatim in English: the
#: scope of a conversation lives in its ROW (``scope_kind``/``area_id``), not in
#: the URL and not in a body, and at the height of a dependency there is no
#: transaction with which to read it; its boundary is the OWNER RLS policy, not
#: the scope. ``POST /query`` deliberately does NOT belong here — it declares its
#: scope in the body, which is what the positive control further down pins.
_UNNESTED_CONVERSATION_REASON = (
    "A conversation's scope lives in its ROW (scope_kind/area_id), never in the URL and "
    "never in a body, and a dependency has no transaction with which to read the row. Its "
    "boundary is the owner RLS policy (tenant_owner_isolation_conversations), not the query "
    "scope, so the undeclared scope resolving to General grants nothing: General's set is "
    "exactly profile.collection_ids -- what the caller already had -- and none of these "
    "handlers uses it as a filter. The other three factories are mechanically wrong here, "
    "and A3 is why the route can no longer use the first: require() fail-closes without a "
    "collection_id and these routes no longer carry one, because demanding a collection left "
    "the owner whose authorized set is legitimately EMPTY (§5.3) unable to open, rename or "
    "delete what POST /query had just persisted for them. require_org() and "
    "require_admin_subject() are admin-only and would lock a Member's own history behind an "
    "administration permission."
)
_REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE.update(
    dict.fromkeys(
        (
            ("GET", "/conversations/{conversation_id}"),
            ("PATCH", "/conversations/{conversation_id}"),
            ("DELETE", "/conversations/{conversation_id}"),
            ("POST", "/conversations/{conversation_id}/share"),
            # streaming-e-hilo-de-conversacion D6: the vote on one of your own turns.
            # Same reason as its siblings -- its body carries a vote, never a scope.
            ("PUT", "/conversations/{conversation_id}/messages/{message_id}/feedback"),
        ),
        _UNNESTED_CONVERSATION_REASON,
    )
)

#: The routes that DECLARE their scope, listed explicitly so the inventory below
#: is CLOSED in both directions. Without this half, "the traversed set matches
#: the declared inventory" could not be asserted at all: a new declaring route
#: would slip in unremarked, and the requirement asks for the opposite.
_REQUIRE_SCOPE_DECLARING_ITS_SCOPE: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/query"),
        # streaming-e-hilo-de-conversacion: same QueryRequest, same scope in the body.
        ("POST", "/query/stream"),
    }
)


class _NoScopeBody(BaseModel):
    """Fixture body for the positive control below. MODULE level, not local.

    This file has ``from __future__ import annotations``, so a handler's
    parameter annotation is a STRING that FastAPI resolves against the
    function's ``__globals__``. A model defined inside the test function is not
    there, so ``body_field`` comes out ``None`` and ``_declares_a_scope``
    answers ``False`` for BOTH fixtures -- which is exactly the false green the
    positive control exists to rule out. Measured, not guessed: the first
    version of that test failed on its own accept-case for this reason.
    """

    question: str


class _ScopedBody(BaseModel):
    """The declaring counterpart of ``_NoScopeBody``. Same reason for living here."""

    scope_kind: str | None = None
    question: str


def _declares_a_scope(route: Any) -> bool:
    """True when the route's body model can carry a ``scope_kind``.

    Read off the BODY MODEL and not off the handler's parameters: the scope is
    resolved by ``_resolve_conversation_scope`` from the raw JSON body, so what
    matters is whether a client has a documented field to declare it in. A
    handler-signature check would pass for an endpoint whose OpenAPI never
    mentions the field, which is the same as not being declarable.
    """
    model = _body_model(route)
    return "scope_kind" in getattr(model, "model_fields", {})


def _require_scope_routes(app: Any) -> list[tuple[str, str, Any]]:
    """``(method, path, route)`` for every ``require_scope()`` route of ``app``.

    Extracted from the guardrail body so the two fixture controls below can run
    the SAME reader over a deliberately broken app. Inlined, the empty-reason
    branch would have no killer at all.
    """
    from fastapi.routing import APIRoute

    return [
        (method, r.path, r)
        for r in app.routes
        if isinstance(r, APIRoute) and _uses_require_scope(r)
        for method in sorted(r.methods)
        if method not in {"HEAD", "OPTIONS"}
    ]


def _live_require_scope_route_keys(app: Any) -> set[tuple[str, str]]:
    """``(method, path)`` for every route CURRENTLY protected by ``require_scope()``."""
    return {(m, p) for m, p, _ in _require_scope_routes(app)}


def _stale_allowlist_entries(
    app: Any, allowlist: dict[tuple[str, str], str] | None = None
) -> list[tuple[str, str]]:
    """Entries of ``allowlist`` that no longer name a live ``require_scope()`` route.

    Extracted from the inline check inside
    ``test_require_scope_routes_declare_a_scope_or_are_allowlisted`` so the
    negative scenario (C1: "una entrada rancia de la lista falla el
    guardrail") can pin it in isolation, against a fixture app, instead of only
    ever running it against the real one -- which can never exercise the
    stale branch on purpose.
    """
    entries = _REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE if allowlist is None else allowlist
    live = _live_require_scope_route_keys(app)
    return sorted(key for key in entries if key not in live)


def _declaring_routes_missing_from_inventory(
    app: Any, declaring_inventory: frozenset[tuple[str, str]] | None = None
) -> list[tuple[str, str]]:
    """``require_scope()`` routes that DECLARE their scope but are absent from
    ``declaring_inventory``.

    Extracted from the set-equality check inside
    ``test_require_scope_routes_declare_a_scope_or_are_allowlisted`` for the
    same reason as ``_stale_allowlist_entries``: C1's killer scenario needs a
    fixture app carrying exactly one declaring-but-unregistered route, which a
    total (as opposed to a set) could satisfy by coincidence.
    """
    inventory = (
        _REQUIRE_SCOPE_DECLARING_ITS_SCOPE if declaring_inventory is None else declaring_inventory
    )
    return sorted(
        (method, path)
        for method, path, route in _require_scope_routes(app)
        if _declares_a_scope(route) and (method, path) not in inventory
    )


def _scope_declaration_offenders(
    app: Any, allowlist: dict[tuple[str, str], str] | None = None
) -> list[tuple[str, str]]:
    """Every ``require_scope()`` route that neither declares a scope nor carries
    an allowlist entry WITH A NON-EMPTY REASON.

    An entry whose reason is blank is not a decision, it is a silencer, and
    whitespace counts as blank on purpose: ``" "`` would otherwise be the
    cheapest way to turn this guardrail off for one route.
    """
    entries = _REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE if allowlist is None else allowlist
    offenders: list[tuple[str, str]] = []
    for method, path, route in _require_scope_routes(app):
        if _declares_a_scope(route):
            continue
        reason = entries.get((method, path))
        if reason is None or not reason.strip():
            offenders.append((method, path))
    return offenders


def test_require_scope_routes_declare_a_scope_or_are_allowlisted() -> None:
    """GUARDRAIL: a ``require_scope()`` route declares its scope, or says why not.

    WHY THIS COULD NOT BE WRITTEN UNTIL NOW, AND WHY WRITING IT ANYWAY WOULD HAVE
    BEEN WORSE THAN NOT HAVING IT
    ---------------------------------------------------------------------------
    ``require_scope()`` had ZERO call sites from the moment unidad 3.4 created
    it until unidad 3.5 gave it ``POST /query``. This loop would have walked an
    EMPTY set and passed without being able to fail -- a guardrail that protects
    nothing and additionally ASSERTS that it does. This repo has measured that
    exact class three times (three tests that could not fail, found by mutation
    and by a review lens, never by a green suite), so the debt was documented in
    ``rbac.py``'s docstring instead, citing no test that did not exist.

    ``query-answering`` therefore requires it in the SAME COMMIT as the first
    call site, and its scenario requires the traversed set to be NON-EMPTY. That
    non-vacuity assertion is the first one below and it is not ceremony: it is
    the only thing standing between this guardrail and the defect it exists to
    catch.

    ADDENDUM 3 TOOK THE SET FROM NINE ROUTES TO THIRTEEN, AND THE REQUIREMENT
    SAYS SIX. THE CODE WINS, AND SAYING SO IS THE POINT
    ---------------------------------------------------------------------------
    ``conversation-endpoints
    §toda-ruta-de-require-scope-declara-su-scope-o-esta-en-una-lista-razonada``
    reads *"A3 lleva los endpoints de require_scope() de uno a SEIS"* and its
    scenario asks for exactly six entries. Measured against the app that number
    is wrong twice over: it counts ``GET /conversations`` + the four routes A3
    unnests + ``POST /query``, and MISSES the SEVEN ``personal-projects`` routes
    PR4 registered on this same factory — so the set was already NINE before A3,
    not one, and it is THIRTEEN after. Hard-coding six would make this guardrail
    RED against a correct app, which is worse than one that is vacuous.

    What the requirement actually asks for — *"que el conjunto recorrido no
    esta vacio y que su tamano coincide con el inventario declarado"* — is
    enforced below by EXACT SET EQUALITY against the declared inventory, which
    is strictly stronger than any single number and does not rot the way a
    number does.
    """
    from mobeats_kb.api.main import app

    scoped = _require_scope_routes(app)

    assert scoped, (
        "NON-VACUITY: require_scope() has no call sites, so this guardrail just walked "
        "an empty set and would pass for any implementation whatsoever. Either the "
        "introspection broke, or the factory lost its endpoints -- do not read this "
        "test as green until at least POST /query is in the set."
    )
    assert ("POST", "/query") in [(m, p) for m, p, _ in scoped], (
        "POST /query is require_scope()'s first and defining call site "
        f"(query-answering, unidad 3.5); the set found was {[(m, p) for m, p, _ in scoped]!r}"
    )

    offenders = _scope_declaration_offenders(app)
    assert not offenders, (
        "these endpoints authorize with require_scope() but declare no scope in the "
        f"request: {offenders}. An undeclared scope silently resolves to General, which "
        "is the WIDEST set the caller can reach -- correct for the conversation routes "
        "(their scope lives in the row) and almost certainly wrong for a content "
        "endpoint. Declare `scope_kind` in the body model, or add the route to "
        "_REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE with the reason why."
    )

    live = _live_require_scope_route_keys(app)
    stale = [f"{m} {p}" for (m, p) in _stale_allowlist_entries(app)]
    assert not stale, (
        f"_REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE lists routes that are no longer "
        f"protected by require_scope(): {stale}. Remove them, or the allowlist keeps "
        "excusing something that stopped existing."
    )

    # THE SIZE OF THE TRAVERSED SET MATCHES THE DECLARED INVENTORY, asserted as
    # exact SET equality and not as a count. A count would let one route leave
    # and another arrive on the same commit without anybody noticing; a set
    # cannot. The two halves of the inventory are the allowlisted routes and the
    # declaring ones, and A3 is the reason the second half needed writing down:
    # until it existed, "the inventory" was only the allowlist, so a NEW route
    # that declared its scope was invisible to this assertion.
    declared = set(_REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE) | set(
        _REQUIRE_SCOPE_DECLARING_ITS_SCOPE
    )
    assert live == declared, (
        f"the traversed set and the DECLARED inventory of require_scope() routes MUST be "
        f"identical, so neither an undeclared newcomer nor a stale entry can hide behind a "
        f"matching total. registered={sorted(live)!r} declared={sorted(declared)!r}"
    )
    assert not (
        set(_REQUIRE_SCOPE_DECLARING_ITS_SCOPE) & set(_REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE)
    ), (
        "a route cannot both declare its scope and be excused for not declaring it; an "
        "overlap means one of the two halves carries a reason nobody re-reads"
    )


def test_the_scope_guardrail_would_catch_an_undeclared_content_endpoint() -> None:
    """POSITIVE CONTROL: the guardrail above can actually FAIL.

    Every assertion in it is over the LIVE app, where the answer is currently
    "clean". A guard that only ever sees a clean input is indistinguishable from
    one whose predicate is broken -- the failure mode the non-vacuity assertion
    guards against at the set level, applied here at the predicate level. This
    builds the offending shape on purpose and checks the predicate refuses it.
    """
    from fastapi import Depends, FastAPI
    from fastapi.routing import APIRoute

    from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope

    app = FastAPI()

    @app.post("/undeclared")
    async def _undeclared(
        body: _NoScopeBody,
        authorized: AuthorizedScope = Depends(require_scope()),
    ) -> dict[str, str]:
        return {}

    @app.post("/declared")
    async def _declared(
        body: _ScopedBody,
        authorized: AuthorizedScope = Depends(require_scope()),
    ) -> dict[str, str]:
        return {}

    routes = {r.path: r for r in app.routes if isinstance(r, APIRoute)}

    assert not _declares_a_scope(routes["/undeclared"]), (
        "the predicate MUST refuse a require_scope() route whose body cannot carry a "
        "scope_kind — otherwise the guardrail is green for every input"
    )
    assert _declares_a_scope(routes["/declared"]), (
        "and it MUST accept one that can, or it would be green by always failing, "
        "which is the same uselessness with the opposite sign"
    )


def test_an_undeclared_require_scope_route_fails_the_guardrail() -> None:
    """spec Scenario: una ruta de require_scope sin scope y sin entrada en la lista falla.

    The control WITHOUT WHICH THE LIST CAN GROW BY ITSELF: if the guardrail were
    implemented by reading the allowlist as the source of truth instead of
    reading the APP, it could never fail. The test above pins the PREDICATE; this
    one pins the OFFENDER FUNCTION built on top of it, which is the part the
    guardrail actually calls.
    """
    from fastapi import Depends, FastAPI

    from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope

    app = FastAPI()

    @app.post("/fixture/undeclared-scope")
    async def _undeclared(
        body: _NoScopeBody,
        authorized: AuthorizedScope = Depends(require_scope()),
    ) -> dict[str, str]:
        return {}

    assert _scope_declaration_offenders(app, {}) == [("POST", "/fixture/undeclared-scope")], (
        "a require_scope() route that declares no scope and has no allowlist entry MUST be "
        "reported by method and path -- if it is not, the guardrail is walking the allowlist "
        "instead of the app"
    )


def test_an_allowlist_entry_without_a_reason_fails_the_guardrail() -> None:
    """spec Scenario: una entrada de la lista con razon vacia falla el guardrail.

    The allowlist exists so that putting a content endpoint on this factory is a
    VISIBLE, REVIEWABLE act. An entry with no reason is not a decision, it is a
    silencer, and it would be the cheapest possible way to turn the guardrail off
    for exactly the route somebody did not want reviewed.

    Whitespace counts as empty deliberately: without ``.strip()`` a single space
    silences the route and reads as a reason in a diff.
    """
    from fastapi import Depends, FastAPI

    from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope

    app = FastAPI()

    @app.post("/fixture/reasonless")
    async def _reasonless(
        body: _NoScopeBody,
        authorized: AuthorizedScope = Depends(require_scope()),
    ) -> dict[str, str]:
        return {}

    key = ("POST", "/fixture/reasonless")

    assert _scope_declaration_offenders(app, {key: "a real, written reason"}) == [], (
        "with a real reason the route IS allowlisted and MUST NOT be reported -- otherwise "
        "the assertions below would pass for the wrong reason"
    )
    for blank in ("", "   ", "\t\n"):
        assert _scope_declaration_offenders(app, {key: blank}) == [key], (
            f"an allowlist entry whose reason is {blank!r} MUST NOT silence the guardrail"
        )


def test_a_stale_allowlist_entry_fails_the_guardrail() -> None:
    """spec conversation-endpoints Scenario: una entrada rancia de la lista falla
    el guardrail (C1).

    KILLER MUTATION: replacing ``_stale_allowlist_entries``'s body with
    ``return []`` (or inverting its membership test from ``not in live`` to
    ``in live``) makes this test's assertion go from ``[("POST", "/gone")]`` to
    ``[]`` -- a loud failure, not a silent pass. Without a fixture-level test,
    the ONLY place that logic runs is against the real app, where every entry
    happens to be live -- so a mutant that always returns ``[]`` would be
    indistinguishable from the correct implementation until somebody actually
    removed a route.

    The fixture also carries one entry that IS still live, so the assertion
    below cannot be satisfied by a mutant that reports every entry as stale.
    """
    from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope

    app = FastAPI()

    @app.post("/still/here")
    async def _still_here(
        body: _NoScopeBody,
        authorized: AuthorizedScope = Depends(require_scope()),
    ) -> dict[str, str]:
        return {}

    allowlist = {
        ("POST", "/gone"): "used to exist, no longer registered",
        ("POST", "/still/here"): "deliberately excused, still live",
    }
    stale = _stale_allowlist_entries(app, allowlist)
    assert stale == [("POST", "/gone")], (
        f"an allowlist entry naming a route the app no longer protects with "
        f"require_scope() MUST be reported as stale, and a live entry MUST NOT be; "
        f"got {stale!r}"
    )


def test_a_declaring_route_missing_from_the_inventory_fails_the_guardrail() -> None:
    """spec conversation-endpoints Scenario: una ruta que declara su scope pero
    no está en el inventario falla el guardrail (C1).

    KILLER MUTATION: implementing the inventory check as a COUNT
    (``len(scoped) == len(declared)``) instead of set membership survives a
    mutant that swaps this fixture's route for a DIFFERENT undeclared one while
    keeping the size the same -- exactly the defect the spec scenario calls out
    ("con un total, que entre una y se vaya otra en el mismo commit deja el
    numero intacto"). Asserting the EXACT tuple, as below, is what a
    count-based implementation cannot fake.
    """
    from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope

    app = FastAPI()

    @app.post("/fixture/declares-but-unregistered")
    async def _declares(
        body: _ScopedBody,
        authorized: AuthorizedScope = Depends(require_scope()),
    ) -> dict[str, str]:
        return {}

    # Empty inventory: unambiguous case, count and set membership agree.
    missing = _declaring_routes_missing_from_inventory(app, frozenset())
    assert missing == [("POST", "/fixture/declares-but-unregistered")], (
        f"a require_scope() route that DECLARES its scope but is absent from the "
        f"declaring inventory MUST be reported by its exact method and path; got {missing!r}"
    )

    # SWAP case: the inventory has exactly ONE entry -- the same COUNT as the
    # one live declaring route -- but it names a DIFFERENT path. A count-based
    # implementation (`len(declaring) == len(inventory)`) would read this as
    # "nothing missing" and return []; only set membership catches it.
    decoy_inventory = frozenset({("POST", "/some/other/declaring/route")})
    swapped = _declaring_routes_missing_from_inventory(app, decoy_inventory)
    assert swapped == [("POST", "/fixture/declares-but-unregistered")], (
        f"the inventory names a DIFFERENT route of the same count -- the live declaring "
        f"route is still missing from it and MUST be reported; got {swapped!r}"
    )


def test_a_new_route_registered_in_the_inventory_keeps_the_guardrail_green() -> None:
    """spec conversation-endpoints Scenario: control positivo -- agregar una ruta
    a la factory y al inventario deja el guardrail verde (C1).

    KILLER MUTATION: a guardrail implementation that ALWAYS fails (e.g. an
    offender function hardcoded to return a non-empty list) satisfies every
    negative scenario above trivially. Only this positive control can catch
    that mutant, because it is the one case where the correct answer is "no
    offenders at all".
    """
    from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope

    app = FastAPI()

    @app.post("/fixture/declares-and-registered")
    async def _declares(
        body: _ScopedBody,
        authorized: AuthorizedScope = Depends(require_scope()),
    ) -> dict[str, str]:
        return {}

    key = ("POST", "/fixture/declares-and-registered")

    assert _declaring_routes_missing_from_inventory(app, frozenset({key})) == [], (
        "a declaring route that IS registered in the declaring inventory MUST NOT be "
        "reported as missing"
    )
    assert _scope_declaration_offenders(app, {}) == [], (
        "a route that declares its own scope is never an offender, regardless of the allowlist"
    )
    assert _stale_allowlist_entries(app, {}) == [], (
        "an empty allowlist against an app with only a declaring route has no stale entries"
    )


def test_require_admin_subject_with_collection_id_none_raises_forbidden_unconditionally() -> None:
    """spec api-endpoints §dependency-require-action, admin-subject variant.

    SISTER TEST of ``test_require_with_collection_id_none_raises_forbidden_
    unconditionally`` above, for the OTHER guard. ``require_admin_subject()``
    has its own copy of the same fail-closed branch, and it gates three
    admin-only endpoints: ``DELETE /collections/{collection_id}/sources/
    {source_id}`` (``sources.py``), ``POST /documents/generate``
    (``generate.py``) and ``POST /validate/test-case`` (``validate.py``).

    WHY THIS EXISTS: a mutation run during the ADR-040 rename-restante gates
    replaced that branch with ``if False:`` and the mutant SURVIVED the whole
    unit suite — 100 passed. The branch in ``require()`` was killed by three
    tests; the identical branch in ``require_admin_subject()`` was covered by
    none. The code was correct; nothing would have caught it breaking.

    The branch is REACHABLE, which is what makes the gap matter: both body
    schemas declare ``collection_id: str`` (required), but this dependency
    reads the RAW request body before Pydantic validates the endpoint model,
    so a body with no ``collection_id`` reaches the guard and MUST get 403 —
    not 422, and never a fall-through to an unauthorized handler.

    NAMED MUTATION: turning the branch into ``if False:`` (or restoring a
    historical ``if collection_id is not None: authorize(...)`` shape) MUST
    turn this test RED. If it stays green, it discriminates nothing.
    """
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require_admin_subject
    from mobeats_kb.api.error_handlers import register_exception_handlers

    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    # No {collection_id} path param and a free-form body: the exact shape
    # _resolve_collection_id cannot resolve anything from.
    @test_app.post("/test-admin-subject-no-collection-id-anywhere")
    async def endpoint(
        body: dict[str, Any],
        claims: Claims = Depends(require_admin_subject()),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post(
        "/test-admin-subject-no-collection-id-anywhere",
        json={"unrelated": "value"},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        f"require_admin_subject with collection_id resolving to None MUST raise "
        f"ForbiddenError unconditionally, got {resp.status_code}: {resp.text}"
    )
    assert "application/problem+json" in resp.headers.get("content-type", "")
    body_json = resp.json()
    assert set(body_json.keys()) == {"type", "title", "status", "detail", "instance"}
    # The decisive assertion: the guard must reject BEFORE any authorization
    # call. Without it the test would still pass on a mutant that fell through
    # to authorize_admin_subject() and got refused there for another reason.
    mock_rbac.authorize_admin_subject.assert_not_called()
