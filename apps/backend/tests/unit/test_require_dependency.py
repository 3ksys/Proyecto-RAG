"""Unit tests for the require(Action) dependency factory (B3.2, Fase 3.1).

Strict TDD — RED first. Tests are written before the implementation.
All tests MUST FAIL on first run (require + get_rbac_service do not exist yet).

Traces to:
  spec api-endpoints §dependency-require-action (all scenarios)
  design §3 (require factory, _resolve_project_id, fail-closed, get_rbac_service)
  tasks.md Fase 3 (3.1)
"""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from mobeats_kb.application.services.rbac import Action, RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError
from mobeats_kb.ports.auth_port import Claims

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
    action: str,
    claims_to_return: Claims | None,
    rbac_side_effect: Exception | None = None,
    route_path: str = "/test/{project_id}",
    use_body_project_id: bool = False,
) -> FastAPI:
    """Build a minimal FastAPI app that exercises require(action) via TestClient.

    - claims_to_return: what get_current_claims will return (or None → 401)
    - rbac_side_effect: if set, rbac.authorize will raise this exception
    - route_path: path template (use /test/{project_id} for path-param resolution,
                  /test for body-resolution)
    - use_body_project_id: if True the endpoint reads project_id from the body JSON
    """
    from mobeats_kb.api.dependencies.rbac import require
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.middleware.auth import get_current_claims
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

    if use_body_project_id:
        @test_app.post(route_path)
        async def endpoint(
            body: dict[str, Any],
            claims: Claims = Depends(require(action)),
        ) -> dict[str, Any]:
            return {"ok": True, "sub": claims.sub}
    else:
        @test_app.post(route_path)
        async def endpoint(  # type: ignore[no-redef]
            project_id: str,
            claims: Claims = Depends(require(action)),
        ) -> dict[str, Any]:
            return {"ok": True, "sub": claims.sub}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac
    return test_app


# ---------------------------------------------------------------------------
# Scenario: require(WRITE) with sufficient role returns Claims
# spec §dependency-require-action: "authorized → returns Claims"
# ---------------------------------------------------------------------------


def test_require_write_with_sufficient_role_returns_claims() -> None:
    """analyst on a project → require(WRITE) returns the Claims to the handler."""
    c = _claims()
    app = _make_app(action=Action.WRITE, claims_to_return=c)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(f"/test/{_VALID_PROJECT}", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["ok"] is True
    assert resp.json()["sub"] == "user-1"


# ---------------------------------------------------------------------------
# Scenario: require(WRITE) with viewer role raises ForbiddenError → 403
# spec §dependency-require-action: "viewer → ForbiddenError"
# ---------------------------------------------------------------------------


def test_require_write_viewer_role_raises_403() -> None:
    """viewer role → require(WRITE) must propagate ForbiddenError → 403."""
    c = _claims(roles={_VALID_PROJECT: "viewer"})
    app = _make_app(
        action=Action.WRITE,
        claims_to_return=c,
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
# Scenario: require(READ) with viewer role is allowed
# spec §dependency-require-action: "viewer → READ allowed"
# ---------------------------------------------------------------------------


def test_require_read_viewer_allowed() -> None:
    """viewer can READ — require(READ) returns Claims without raising."""
    c = _claims(roles={_VALID_PROJECT: "viewer"})
    # No side effect → rbac.authorize returns None (authorized)
    app = _make_app(action=Action.READ, claims_to_return=c)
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
        action=Action.WRITE,
        claims_to_return=c,
        rbac_side_effect=ForbiddenError("Forbidden"),
    )
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(f"/test/{_VALID_PROJECT}", headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# Scenario: project_id resolved from path parameter
# design §3: "_resolve_project_id: path param project_id if it exists"
# ---------------------------------------------------------------------------


def test_require_resolves_project_id_from_path() -> None:
    """require extracts project_id from the path parameter /test/{project_id}."""
    from mobeats_kb.api.dependencies.rbac import require, get_rbac_service
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from mobeats_kb.domain.value_objects.ids import ProjectId

    pid = str(uuid.uuid4())
    captured_pid: list[Any] = []

    c = _claims(project_ids=(pid,))

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    def capture_authorize(claims: Claims, action: str, project_id: ProjectId) -> None:
        captured_pid.append(str(project_id))
        # authorized → no exception

    mock_rbac.authorize.side_effect = capture_authorize

    @test_app.post("/test/{project_id}")
    async def ep(
        project_id: str,
        claims: Claims = Depends(require(Action.READ)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post(f"/test/{pid}", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert captured_pid == [pid], (
        f"require must pass project_id={pid!r} from path to rbac.authorize, got {captured_pid!r}"
    )


# ---------------------------------------------------------------------------
# Scenario: project_id resolved from request body
# design §3: "if no path param, from body parsed"
# ---------------------------------------------------------------------------


def test_require_resolves_project_id_from_body() -> None:
    """require extracts project_id from JSON body when not in path params.

    The endpoint declares a Pydantic body model with project_id (required).
    require() reads the raw request body (before Pydantic processes it) to
    extract the project_id for RBAC. The Pydantic model handles the rest.
    """
    from mobeats_kb.api.dependencies.rbac import require, get_rbac_service
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from mobeats_kb.domain.value_objects.ids import ProjectId
    from pydantic import BaseModel

    pid = str(uuid.uuid4())
    captured_pid: list[Any] = []

    c = _claims(project_ids=(pid,))

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    def capture_authorize(claims: Claims, action: str, project_id: ProjectId) -> None:
        captured_pid.append(str(project_id))

    mock_rbac.authorize.side_effect = capture_authorize

    class BodyWithProject(BaseModel):
        project_id: str
        question: str = "test"

    # NOTE: require(Action.READ) is declared AFTER the body so that FastAPI
    # resolves the body parameter first (Pydantic validates project_id is present),
    # and then the dependency can read it from the raw request JSON.
    @test_app.post("/query-body-test")
    async def ep(
        claims: Claims = Depends(require(Action.READ)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post("/query-body-test", json={"project_id": pid, "question": "test"}, headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert captured_pid == [pid], (
        f"require must pass project_id={pid!r} from body to rbac.authorize, got {captured_pid!r}"
    )


# ---------------------------------------------------------------------------
# Scenario: no auth header → 401 (fail-closed, AuthError propagates)
# spec §dependency-require-action: "no auth header → AuthError → 401"
# design §3: "fail-closed: any failure → 401/403, NEVER 200"
# ---------------------------------------------------------------------------


def test_require_no_auth_header_returns_401() -> None:
    """Missing Authorization header → require must propagate 401, never 200."""
    c = _claims()
    app = _make_app(action=Action.WRITE, claims_to_return=None)  # None → 401
    client = TestClient(app, raise_server_exceptions=False)
    # No Authorization header at all
    resp = client.post(f"/test/{_VALID_PROJECT}")
    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# Scenario: project_id missing from body → 422 (Pydantic validation, before RBAC)
# design §3: "if project_id is missing → 422 (validation) before the RBAC check"
# ---------------------------------------------------------------------------


def test_require_missing_project_id_in_body_returns_422() -> None:
    """Body without project_id field → 422 Pydantic error BEFORE RBAC check."""
    from mobeats_kb.api.dependencies.rbac import require, get_rbac_service
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from pydantic import BaseModel

    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    class BodyWithProject(BaseModel):
        project_id: str  # required
        question: str = "test"

    @test_app.post("/query")
    async def ep(
        body: BodyWithProject,
        claims: Claims = Depends(require(Action.READ)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    # POST with body that is missing project_id → Pydantic 422
    resp = client.post("/query", json={"question": "hello"}, headers=_BEARER)
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")
    # rbac.authorize must NOT have been called
    mock_rbac.authorize.assert_not_called()


# ---------------------------------------------------------------------------
# Finding [HIGH]: project_id="" in body → must return 403 (fail-closed), NOT 500
# design §3: "fail-closed: any failure in the chain → 401/403, NEVER a 500"
# Reproduces the chain: _resolve_project_id returns "" → ProjectId("") raises
# ValueError → unhandled → 500 (before the fix).
# After fix: _resolve_project_id treats empty-string project_id as absent/invalid
# and either returns None (→ fail-closed 403 in _dep) or the fix intercepts the
# ValueError and raises ForbiddenError directly.
# ---------------------------------------------------------------------------


def test_require_empty_string_project_id_in_body_returns_403_not_500() -> None:
    """project_id='' in body → fail-closed 403, NOT 500.

    BEFORE FIX: _resolve_project_id returns "" (key present, value is falsy but
    not None). Then require._dep enters `if project_id is not None:` and calls
    ProjectId("") which raises ValueError. That ValueError is not an AuthError
    or ForbiddenError, so it escapes to the generic Exception handler → HTTP 500.

    AFTER FIX: the dependency chain must catch this and return 403 problem+json
    (fail-closed, design §3). The response body MUST be RFC 7807 problem+json
    with EXACTLY the 5 keys {type, title, status, detail, instance}.
    """
    from mobeats_kb.api.dependencies.rbac import require, get_rbac_service
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from pydantic import BaseModel

    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    class BodyWithProject(BaseModel):
        project_id: str  # valid str; empty string passes Pydantic but is an invalid VO
        question: str = "test"

    @test_app.post("/query-empty-pid")
    async def ep(
        body: BodyWithProject,
        claims: Claims = Depends(require(Action.READ)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    # project_id="" is a valid str for Pydantic (not 422), but is semantically invalid
    resp = client.post(
        "/query-empty-pid",
        json={"project_id": "", "question": "hello"},
        headers=_BEARER,
    )

    # MUST be 403 (fail-closed), not 500 (unhandled ValueError)
    assert resp.status_code == 403, (
        f"project_id='' MUST return 403 (fail-closed), got {resp.status_code}: {resp.text}"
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
    # rbac.authorize must NOT be called with an invalid (empty) project_id
    mock_rbac.authorize.assert_not_called()


def test_require_empty_string_project_id_in_body_for_generate_returns_403() -> None:
    """project_id='' in /documents/generate body → 403, NOT 500.

    Verifies the fix applies to all body-based endpoints (generate uses WRITE action).
    """
    from mobeats_kb.api.dependencies.rbac import require, get_rbac_service
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from pydantic import BaseModel

    c = _claims()

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = c

    mock_rbac = MagicMock(spec=RbacService)

    class GenerateBody(BaseModel):
        project_id: str
        template: str = "report"

    @test_app.post("/documents/generate-test")
    async def ep(
        body: GenerateBody,
        claims: Claims = Depends(require(Action.WRITE)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post(
        "/documents/generate-test",
        json={"project_id": "", "template": "report"},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        f"project_id='' on WRITE endpoint MUST return 403 (fail-closed), "
        f"got {resp.status_code}: {resp.text}"
    )
    assert "application/problem+json" in resp.headers.get("content-type", "")
    mock_rbac.authorize.assert_not_called()


# ---------------------------------------------------------------------------
# Finding 1 [MEDIUM — seguridad]: _dep es FAIL-OPEN cuando _resolve_project_id
# devuelve None (sin path param ni body field). La dependency debe ser
# fail-closed incondicional: si project_id is None → ForbiddenError, NUNCA
# retornar claims sin autorizar.
#
# RED: demuestra el fail-open ACTUAL (sin fix) en un endpoint que no declara
# project_id en path ni en un body model con project_id requerido. El endpoint
# recibe un body sin la key "project_id" → _resolve_project_id retorna None →
# _dep retorna claims SIN autorizar (200, fail-open).
#
# GREEN: después del fix _dep lanza ForbiddenError → 403 (fail-closed).
# RbacService.authorize NO debe ser llamado (el raise ocurre antes).
# ---------------------------------------------------------------------------


def test_no_protected_endpoint_allows_optional_project_id() -> None:
    """GUARDRAIL (design §3 + B3.2 review): TODO endpoint protegido por
    require(Action) DEBE exigir project_id — como path param
    (/projects/{project_id}/...) o como campo REQUERIDO de su body model.

    POR QUÉ existe este guardrail (decisión B del review B3.2):
      require()._dep autoriza SÓLO cuando _resolve_project_id devuelve un valor;
      si devuelve None, retorna claims SIN llamar rbac.authorize (el handler
      correría sin RBAC = fail-open). Para todos los endpoints actuales ese caso
      None es inalcanzable porque project_id es obligatorio (path param, o campo
      Pydantic requerido → 422 antes del handler, design §3). Este test convierte
      ese invariante en ALGO VERIFICADO, no meramente convencional: un endpoint
      futuro que proteja con require() pero deje project_id opcional/ausente
      FALLA acá, antes de poder introducir un bypass de autorización real.

    Traza a: design §3 ("422 antes que RBAC"), review adversarial B3.2
    (fail-open latente de require cuando project_id is None).
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    def _walk(dependant: Any) -> Any:
        """Yield every (sub-)dependency in the route's dependency tree."""
        stack = list(dependant.dependencies)
        while stack:
            dep = stack.pop()
            yield dep
            stack.extend(dep.dependencies)

    def _is_protected(route: APIRoute) -> bool:
        # require(Action) returns a closure whose __qualname__ is "require.<locals>._dep".
        for dep in _walk(route.dependant):
            qn = getattr(getattr(dep, "call", None), "__qualname__", "")
            if qn.startswith("require.") and "_dep" in qn:
                return True
        return False

    def _body_model(route: APIRoute) -> Any:
        # FastAPI + Pydantic v2: the body model is at body_field.field_info.annotation.
        # (Older layouts exposed body_field.type_; try both for resilience.)
        body_field = getattr(route, "body_field", None)
        if body_field is None:
            return None
        fi = getattr(body_field, "field_info", None)
        return getattr(fi, "annotation", None) or getattr(body_field, "type_", None)

    def _requires_project_id(route: APIRoute) -> bool:
        # 1. Path param /projects/{project_id}/...
        if "{project_id}" in route.path:
            return True
        # 2. A REQUIRED field named project_id in the request body model.
        model = _body_model(route)
        field = getattr(model, "model_fields", {}).get("project_id")
        return field is not None and field.is_required()

    protected = [r for r in app.routes if isinstance(r, APIRoute) and _is_protected(r)]

    # Sanity: the introspection MUST find the protected endpoints, otherwise the
    # guardrail would pass vacuously (false green) if require() detection broke.
    assert len(protected) >= 4, (
        f"Guardrail introspection found only {len(protected)} protected routes; "
        "expected >= 4 (sources, query, generate, validate). The require() detection "
        "is broken — fix the guardrail before trusting it."
    )

    offenders = [r.path for r in protected if not _requires_project_id(r)]
    assert not offenders, (
        "FAIL-OPEN RISK (design §3): these endpoints are protected by require(Action) "
        f"but do NOT require a project_id (path param or required body field): {offenders}. "
        "require() would return claims WITHOUT authorizing when project_id resolves to "
        "None. Make project_id mandatory (path param or required body field)."
    )
