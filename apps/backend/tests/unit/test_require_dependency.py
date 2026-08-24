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

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from mobeats_kb.application.services.rbac import Action, RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.ports.auth_port import Claims
from tests.conftest import make_identity_override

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
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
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
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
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
    from pydantic import BaseModel

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import get_rbac_service, require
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
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    test_app.dependency_overrides[get_rbac_service] = lambda: mock_rbac

    client = TestClient(test_app, raise_server_exceptions=False)
    resp = client.post(
        "/query-body-test", json={"project_id": pid, "question": "test"}, headers=_BEARER
    )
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
        project_id: str  # required
        question: str = "test"

    @test_app.post("/query")
    async def ep(
        body: BodyWithProject,
        claims: Claims = Depends(require(Action.READ)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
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
        project_id: str  # valid str; empty string passes Pydantic but is an invalid VO
        question: str = "test"

    @test_app.post("/query-empty-pid")
    async def ep(
        body: BodyWithProject,
        claims: Claims = Depends(require(Action.READ)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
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
        project_id: str
        template: str = "report"

    @test_app.post("/documents/generate-test")
    async def ep(
        body: GenerateBody,
        claims: Claims = Depends(require(Action.WRITE)),
    ) -> dict[str, Any]:
        return {"ok": True}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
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

    `set_tenant_guc` MUST execute THREE statements, and the third MUST set
    `app.current_user_id` from `claims.sub`:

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

    assert len(spy.calls) == 3, (
        f"set_tenant_guc MUST execute THREE statements (org_id, project_ids, user_sub); "
        f"got {len(spy.calls)}: {[sql for sql, _ in spy.calls]!r}"
    )

    user_sub_idxs = [i for i, (sql, _) in enumerate(spy.calls) if "app.current_user_id" in sql]
    assert user_sub_idxs == [2], (
        f"exactly ONE statement must name app.current_user_id, and it must be the third; "
        f"found it at {user_sub_idxs!r} of {[sql for sql, _ in spy.calls]!r}"
    )

    third_sql, third_params = spy.calls[2]
    assert "set_config(" in third_sql, (
        f"the user_sub GUC MUST be set with set_config(..., true) — the SET LOCAL form. Got: {third_sql!r}"
    )
    assert ", true)" in third_sql, (
        f"set_config's third argument MUST be true (SET LOCAL semantics). A global SET leaks the "
        f"caller's identity onto the next transaction of a pooled connection (R7). Got: {third_sql!r}"
    )
    assert not third_sql.strip().upper().startswith("SET "), (
        f"MUST NOT be a session-global SET statement. Got: {third_sql!r}"
    )
    assert third_params == {"sub": sub}, (
        f"claims.sub MUST travel as a bound parameter named 'sub'. Got: {third_params!r}"
    )
    assert sub not in third_sql, (
        f"the sub literal MUST NOT appear in the statement text (that would be string "
        f"interpolation, not binding). Statement: {third_sql!r}"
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

    @test_app.get("/projects/{project_id}/conversations-probe")
    async def probe(
        project_id: str,
        _claims: Claims = Depends(require(Action.READ)),
        sm: Any = Depends(get_sessionmaker),
    ) -> dict[str, Any]:
        sm()  # the composition root's step 2 — opening the request transaction
        return {"ok": True}

    @test_app.delete("/projects/{project_id}/conversations-probe")
    async def delete_probe(
        project_id: str,
        _claims: Claims = Depends(require(Action.READ)),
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

    Same shape as the treatment `_resolve_project_id` already gives
    `project_id=""`: a falsy identity is not "absent", it is invalid, and it is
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

    probe_path = f"/projects/{_VALID_PROJECT}/conversations-probe"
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

    resp = client.get(f"/projects/{_VALID_PROJECT}/conversations-probe", headers=_BEARER)

    assert spy.calls == ["session-factory-invoked"], (
        f"a non-empty `sub` MUST pass the guard and reach the transaction boundary; "
        f"factory calls: {spy.calls!r}"
    )
    # The spy raises once reached, so the response is the generic 500 — asserted
    # so this test cannot be mistaken for a happy-path assertion.
    assert resp.status_code == 500, (
        f"the spy raises on purpose once reached; expected 500, got {resp.status_code}"
    )
