"""RBAC dependency factories — require(Action) and require_org(Action) (B3.2,
design §3, §7 S3, G6).

``require(action)`` is a dependency FACTORY: it takes a required action and
returns a FastAPI dependency that composes authentication (B2 get_current_claims)
with authorization (B2 RbacService) in a single declarative line per endpoint::

    claims: Claims = Depends(require(Action.WRITE))

``require_org(action)`` (identity-authz-and-areas, design §7 S3) is the same
shape for endpoints scoped to the ORGANIZATION rather than a project —
authorizes against the caller's org-scoped grant and never resolves a
``project_id``::

    claims: Claims = Depends(require_org(Action.ADMIN))

The generalized invariant this module now enforces: **every protected
endpoint uses ``require()`` or ``require_org()``** —
``tests/unit/test_require_dependency.py`` guards it.

Design decisions (design §3, §7 S3):
- Fail-closed: any failure in auth or RBAC raises a 401/403 exception. NEVER
  falls through to a default 200. ``require()``'s ``project_id is None``
  branch is UNCONDITIONALLY fail-closed (S3) — it no longer relies on every
  caller happening to make ``project_id`` mandatory.
- project_id resolution: _resolve_project_id reads from the path param
  ``project_id`` if it exists; otherwise from the parsed JSON body.

  **CORRECTED ORDERING NOTE (discovered while implementing S3, contradicts
  the module's OLD claim of "422 antes que RBAC"):** FastAPI's
  ``solve_dependencies()`` resolves an endpoint's sub-dependencies —
  including this one — BEFORE it validates the request body against the
  Pydantic model (``fastapi/dependencies/utils.py``: the ``for sub_dependant
  in dependant.dependencies`` loop runs before the later
  ``request_body_to_args`` call). The comment that used to live here claimed
  the opposite ("Pydantic validates body params before dependency body is
  executed"), and design §3's "422 antes que RBAC" repeats the same claim.
  That was ALWAYS the real execution order; it was merely invisible before
  S3 because the old fail-open branch never raised on ``project_id is
  None`` — it silently returned claims and let Pydantic's 422 win a race it
  was never actually running concurrently with. Now that this branch raises
  unconditionally, a request that omits ``project_id`` entirely from a
  body-validated endpoint (``/query``, ``/documents/generate``,
  ``/validate/test-case``) gets **403 fail-closed from require(), not 422
  from Pydantic** — the dependency never reaches the point where Pydantic
  would have run. This is a real, narrow behavior change for those three
  endpoints (previously 422, now 403, for a body that omits the
  ``project_id`` key specifically) — see
  ``test_require_missing_project_id_in_body_returns_403_not_422`` and the
  apply-progress report for identity-authz-and-areas Phase 5 for the full
  account. It is arguably the SAFER ordering (no request-shape information
  leaks before authorization), and no existing test outside this one
  exercised this exact scenario.
- RbacService is pure (no I/O) → get_rbac_service returns a singleton via
  lru_cache. It is injectable via dependency_overrides in tests.

Import-linter constraint: this file is in ``api/`` — it may import from
``application/`` and ``domain/`` but NEVER from ``infrastructure/``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import lru_cache

from fastapi import Depends, Request

from mobeats_kb.api.middleware.auth import get_current_claims, get_current_org_role
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.ids import ProjectId
from mobeats_kb.ports.auth_port import Claims


@lru_cache(maxsize=1)
def get_rbac_service() -> RbacService:
    """Return the singleton RbacService (pure, no I/O — safe to cache globally).

    Injectable via ``dependency_overrides`` in tests — the lru_cache is cleared
    between test runs by resetting the override, not by calling cache_clear
    (the override intercepts the DI resolution before the cached function runs).
    """
    return RbacService()


async def _resolve_project_id(request: Request) -> str | None:
    """Extract the ``project_id`` from the request path params or JSON body.

    Resolution order (design §3):
    1. Path parameter ``project_id`` — present on routes like
       ``/projects/{project_id}/sources``.
    2. JSON body field ``project_id`` — present on routes like ``/query``,
       ``/documents/generate``, ``/validate/test-case``.
    3. None — if neither is present, ``require()`` (design §7 S3) now rejects
       unconditionally with ``ForbiddenError`` (403) BEFORE Pydantic's body
       validation ever runs — see the corrected ordering note on the module
       docstring above. This is NOT the same as Pydantic's 422: a body that
       merely fails OTHER field validations (wrong type, extra required
       field) while still carrying a truthy ``project_id`` key reaches
       Pydantic normally, since this function already returned a value.
    """
    # 1. Path parameter
    path_pid = request.path_params.get("project_id")
    if path_pid:
        return str(path_pid)

    # 2. JSON body.
    #    Two distinct cases (fail-closed, design §3):
    #    a) Key PRESENT + truthy value → extract and return as the project_id.
    #    b) Key PRESENT + falsy value (e.g. "" or 0) → key exists but value is
    #       semantically invalid. We raise ForbiddenError HERE instead of returning
    #       a falsy string that would crash ProjectId("") with ValueError → 500.
    #
    #    WHY THE FALSY CASE IS ITS OWN BRANCH AND NOT JUST `return None`:
    #    both end in a 403, but they end there by DIFFERENT routes, and the
    #    difference is what keeps `ProjectId("")` from ever being constructed.
    #    A missing key falls through to `return None` and `_dep` rejects it; a
    #    falsy value must not reach the `if pid_value:` check's else-path and be
    #    returned as `""`.
    #
    #    (Corregido 2026-08-25, READ-003: acá decía "if the key is absent,
    #    Pydantic raises RequestValidationError (422) before _dep runs". Es
    #    falso, y lo contradecía el docstring de esta misma función, justo
    #    arriba: FastAPI resuelve las sub-dependencies ANTES de validar el
    #    body, así que una key ausente termina en 403 desde `_dep`, no en 422
    #    desde Pydantic. La mitad "falsy vs missing" del argumento sigue siendo
    #    real y es la que quedó; la mitad sobre quién contesta era la falsa.)
    try:
        body = await request.json()
        if isinstance(body, dict) and "project_id" in body:
            pid_value = body["project_id"]
            if pid_value:
                return str(pid_value)
            # Key present but falsy (e.g. "") — fail-closed immediately.
            raise ForbiddenError("Forbidden")
    except ForbiddenError:
        raise  # let the specific error propagate, don't swallow it
    except Exception:  # noqa: BLE001,S110 — body no parsea → sin project_id; RBAC fail-closed abajo
        # Swallow deliberado: si el body no parsea, caemos a ``return None`` y RBAC decide.
        pass

    return None


def require(action: str) -> Callable[..., Awaitable[Claims]]:
    """Dependency factory: compose auth + RBAC in one declarative line.

    Usage::

        @router.post("/projects/{project_id}/sources", status_code=201)
        async def create_source(
            project_id: str,
            claims: Claims = Depends(require(Action.WRITE)),
        ) -> ...:
            ...

    The returned dependency ``_dep``:
    1. Resolves ``Claims`` via ``get_current_claims`` (B2) — raises 401 if
       the token is missing/invalid.
    2. Resolves ``project_id`` from path or body.
    3. Calls ``rbac.authorize(claims, action, ProjectId(project_id))`` — raises
       ForbiddenError (→ 403) if the user is not a member or lacks the role.
    4. Returns the verified ``Claims`` to the endpoint handler.

    FAIL-CLOSED (design §3): any exception in the chain propagates immediately.
    There is NO try/except that could silently swallow a failure and let a
    request through.

    Args:
        action: One of ``Action.READ``, ``Action.WRITE``, ``Action.DELETE``,
            ``Action.ADMIN`` (from ``application.services.rbac``).

    Returns:
        An async FastAPI dependency that resolves to ``Claims``.
    """

    async def _dep(
        request: Request,
        claims: Claims = Depends(get_current_claims),
        rbac: RbacService = Depends(get_rbac_service),
    ) -> Claims:
        """Inner async dependency — resolves project_id and authorizes.

        SECURITY MODEL (design §7 S3 — fail-closed UNCONDITIONALLY):
        El ``project_id`` SIEMPRE debe estar presente para un endpoint
        protegido por ``require()`` — del path param
        (``/projects/{project_id}/...``) o como campo REQUERIDO del body model.
        Cuando falta en el body, quien contesta es ESTA función, con 403:
        FastAPI resuelve las sub-dependencies ANTES de validar el body contra el
        modelo Pydantic, así que Pydantic no llega a correr. Ver la nota de orden
        corregido en el docstring del módulo, que es la fuente de verdad.

        (Corregido 2026-08-25, READ-002: este párrafo seguía afirmando lo
        contrario —"FastAPI/Pydantic devuelve 422 … ANTES de ejecutar esta
        dependency — el orden correcto del design §3"— que es exactamente la
        creencia que el docstring del módulo fue corregido para refutar. Un
        docstring interno contradiciendo al de su propio módulo, sobre el orden
        de ejecución del que depende el código de estado que ve el usuario, es
        peor que no tener ninguno: los dos parecen autoridad.)

        ``_resolve_project_id`` devuelve ``None`` cuando el body no trae la key
        O cuando el endpoint simplemente no tiene ningún project_id que
        resolver. **Previamente** esta rama hacía ``return claims`` sin llamar
        ``rbac.authorize`` — fail-OPEN, cerrado solo por el guardrail de abajo,
        nunca por esta función. S3 agrega endpoints de alcance ORG (``GET
        /users``, sin project_id en ningún lado), así que "inalcanzable hoy"
        deja de ser cierto en el momento en que existen. Ahora ``project_id is
        None`` lanza ``ForbiddenError`` INCONDICIONALMENTE, sin excepción: un
        endpoint que necesita alcance de organización usa ``require_org()``,
        nunca ``require()`` con project_id opcional.

        El GUARDRAIL ``test_no_protected_endpoint_allows_optional_project_id``
        sigue existiendo y sigue fallando si CUALQUIER endpoint protegido por
        ``require()`` no exige project_id (path o body requerido) — pero ya no
        es la ÚNICA capa: es defensa en profundidad sobre una función que ahora
        también es fail-closed por sí misma.

        EMPTY-``sub`` GUARD (conversation-domain-backend, design Decision 6).
        Rejected HERE, before ``rbac.authorize`` and therefore before any
        handler opens its transaction. Same treatment ``_resolve_project_id``
        gives ``project_id=""`` right above: a falsy identity is not "absent",
        it is invalid, and carrying it forward into SQL is what has to be
        prevented.

        WHY THE EDGE AND NOT RLS: with an empty ``sub`` the conversation
        policies still fail closed — ``NULLIF(current_setting(
        'app.current_user_id', true), '')`` is NULL and matches nothing — but
        the caller would then get a 404 on a conversation that really is theirs,
        or a 500 from a ``WITH CHECK`` violation on a write. Neither answer is
        true. RLS contains; the edge is what fails LOUDLY.

        WHY IN ``require`` AND NOT PER ROUTER: one guard covers ``/query``, the
        four conversation routes and every protected endpoint added later. Five
        per-router copies today is N tomorrow, and whoever forgets one ships an
        RLS artefact instead of a 403.

        WHY NOT INSIDE ``set_tenant_guc``: the ingest worker builds
        ``Claims(sub="worker", ...)`` and shares that helper. Raising there would
        couple a background worker to an HTTP status code. (Hardening the token
        verifier instead — rejecting an empty ``sub`` in ``OidcAdapter`` — is
        correct in principle but moves the 401/403 boundary for every existing
        token and test fixture: a wider blast radius than this change needs, and
        recorded as future work rather than done here.)
        """
        if not claims.sub:
            raise ForbiddenError("Forbidden")

        project_id = await _resolve_project_id(request)
        if project_id is None:
            # identity-authz-and-areas (design §7 S3): this branch used to
            # `return claims` — fail-OPEN, reachable only because every
            # endpoint using require() happened to make project_id mandatory
            # (path param or required body field), enforced by the guardrail
            # test rather than by this function itself. S3 adds endpoints
            # scoped to the ORG (no project_id anywhere), so "inalcanzable
            # hoy" stops being true the moment they exist. require() is now
            # fail-closed UNCONDITIONALLY: no project_id means no project-scoped
            # authorization decision was made, so this MUST reject — never
            # fall through to a handler with unauthorized claims. An endpoint
            # with no project in scope belongs on require_org(), not require().
            raise ForbiddenError("Forbidden")
        # Raises ForbiddenError (→ 403 via error handler) on authorization failure.
        rbac.authorize(claims, action, ProjectId(project_id))
        return claims

    return _dep


def require_org(action: str) -> Callable[..., Awaitable[Claims]]:
    """Dependency factory: authorize against the caller's ORG-scoped grant.

    Usage::

        @router.get("/users")
        async def list_users(
            claims: Claims = Depends(require_org(Action.ADMIN)),
        ) -> ...:
            ...

    Unlike ``require(action)``, this dependency MUST NOT resolve or require a
    ``project_id`` anywhere in the request — it exists precisely for
    endpoints that have no collection/project in scope at all (design §7 S3,
    spec api-endpoints §require-org-para-endpoints-de-alcance-organizacion).
    Every endpoint protected by this change MUST use ``require()`` **or**
    ``require_org()`` — never neither (the generalized guardrail,
    ``tests/unit/test_require_dependency.py``, enforces this invariant).

    The returned dependency ``_dep``:
    1. Resolves ``Claims`` via ``get_current_claims`` (401 on missing/invalid token).
    2. Resolves the caller's org-scoped role via ``get_current_org_role``.
    3. Calls ``rbac.authorize_org(org_role, action)`` — raises ForbiddenError
       (→ 403) if the caller holds no org-scoped grant, or the grant's role
       lacks the permission.
    4. Returns the verified ``Claims`` to the endpoint handler.

    FAIL-CLOSED, same posture as ``require()``: an empty ``claims.sub`` is
    rejected before authorization is even attempted (same edge guard,
    documented at length on ``require()`` above — it applies equally here).

    Args:
        action: One of ``Action.READ``, ``Action.WRITE``, ``Action.DELETE``,
            ``Action.ADMIN`` (from ``application.services.rbac``).

    Returns:
        An async FastAPI dependency that resolves to ``Claims``.
    """

    async def _dep(
        claims: Claims = Depends(get_current_claims),
        org_role: str | None = Depends(get_current_org_role),
        rbac: RbacService = Depends(get_rbac_service),
    ) -> Claims:
        if not claims.sub:
            raise ForbiddenError("Forbidden")
        rbac.authorize_org(org_role, action)
        return claims

    return _dep
