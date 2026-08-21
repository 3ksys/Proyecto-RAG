"""RBAC dependency factory — require(Action) (B3.2, design §3, G6).

``require(action)`` is a dependency FACTORY: it takes a required action and
returns a FastAPI dependency that composes authentication (B2 get_current_claims)
with authorization (B2 RbacService) in a single declarative line per endpoint::

    claims: Claims = Depends(require(Action.WRITE))

Design decisions (design §3):
- Fail-closed: any failure in auth or RBAC raises a 401/403 exception. NEVER
  falls through to a default 200.
- project_id resolution: _resolve_project_id reads from the path param
  ``project_id`` if it exists; otherwise from the parsed JSON body.
  If neither is present the endpoint's Pydantic model validation raises 422
  BEFORE this dependency is evaluated (Pydantic validates body params before
  dependency body is executed).
- RbacService is pure (no I/O) → get_rbac_service returns a singleton via
  lru_cache. It is injectable via dependency_overrides in tests.

Import-linter constraint: this file is in ``api/`` — it may import from
``application/`` and ``domain/`` but NEVER from ``infrastructure/``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import lru_cache

from fastapi import Depends, Request

from mobeats_kb.api.middleware.auth import get_current_claims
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
    3. None — if neither is present the caller handles 422 via Pydantic
       (the body model declares project_id as required, so Pydantic raises
       RequestValidationError before this dependency body is even reached).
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
    #       This is different from a MISSING key: if the key is absent, Pydantic
    #       raises RequestValidationError (422) before _dep runs (body is invalid).
    #       An empty-string value passes Pydantic validation (it IS a str) but is
    #       not a valid project identifier, so we treat it as a forbidden access.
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

        SECURITY MODEL (design §3 — "422 antes que RBAC" + guardrail):
        El ``project_id`` SIEMPRE debe estar presente — del path param
        (``/projects/{project_id}/...``) o como campo REQUERIDO del body model.
        Cuando falta en el body, FastAPI/Pydantic devuelve 422 (validación del
        campo requerido) ANTES de ejecutar el handler — el orden correcto del
        design §3 (validar la forma del request antes de autorizar).

        ``_resolve_project_id`` devuelve ``None`` SÓLO cuando el body no trae la
        key (caso que Pydantic ya convierte en 422) — por eso NO se lanza aquí:
        hacerlo degradaría ese 422 a un 403 confuso. El caso ``project_id=""``
        (falsy) sí se rechaza con 403 en ``_resolve_project_id`` (evita el 500
        de ``ProjectId("")``).

        La garantía fail-closed NO descansa en esta rama: descansa en el
        GUARDRAIL ``test_no_protected_endpoint_allows_optional_project_id``, que
        falla si CUALQUIER endpoint protegido no exige project_id (path o body
        requerido). Así, un endpoint futuro con project_id opcional —el único
        caso donde ``None`` llegaría a un handler sin RBAC— NO puede mergearse.

        EMPTY-``sub`` GUARD (conversation-domain-backend, design Decision 6).
        Rejected HERE, before ``rbac.authorize`` and therefore before any
        handler opens its transaction. Same treatment ``_resolve_project_id``
        gives ``project_id=""`` right above: a falsy identity is not "absent",
        it is invalid, and carrying it forward into SQL is what has to be
        prevented.

        WHY THE EDGE AND NOT RLS: with an empty ``sub`` the conversation
        policies still fail closed — ``NULLIF(current_setting(
        'app.current_user_sub', true), '')`` is NULL and matches nothing — but
        the caller would then get a 404 on a conversation that really is theirs,
        or a 500 from a ``WITH CHECK`` violation on a write. Neither answer is
        true. RLS contains; the edge is what fails LOUDLY.

        WHY IN ``require`` AND NOT PER ROUTER: one guard covers ``/query``, the
        three conversation routes and every protected endpoint added later. Four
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
        if project_id is not None:
            # Raises ForbiddenError (→ 403 via error handler) on authorization failure.
            rbac.authorize(claims, action, ProjectId(project_id))
        # project_id is None ⟹ body sin la key requerida ⟹ Pydantic ya emitió 422
        # (design §3). El guardrail test garantiza que ningún endpoint protegido
        # permita project_id opcional, así esta rama nunca alcanza un handler sin RBAC.
        return claims

    return _dep
