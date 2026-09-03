"""RBAC dependency factories — require(Action) and require_org(Action) (B3.2,
design §3, §7 S3, G6).

``require(permission)`` is a dependency FACTORY: it takes the
``permission_key`` the operation requires (or ``None`` for pure content reads)
and returns a FastAPI dependency that composes authentication
(B2 get_current_claims) with authorization (RbacService over the request's
``AccessProfile``) in a single declarative line per endpoint::

    claims: Claims = Depends(require("gestionar_fuentes_propias"))

``require_org(permission)`` (identity-authz-and-areas, design 7 S3) is the same
shape for endpoints scoped to the ORGANIZATION rather than a collection --
authorizes against an ADMIN named permission and never resolves a
``project_id``::

    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios"))

``require_admin_subject()`` is the third form: collection-scoped like
``require()``, but it demands the ADMIN subject instead of a named permission.
It exists only for the three endpoints none of the 11 keys of the requirement
covers -- the declared, reversible hole, documented on
``RbacService.authorize_admin_subject``.

The generalized invariant this module now enforces: **every protected
endpoint uses ``require()``, ``require_org()`` or ``require_admin_subject()``**
-- ``tests/unit/test_require_dependency.py`` guards it. Las tres son decisiones
de autorizacion validas; lo que el guardrail prohibe es que un endpoint
protegido no use NINGUNA.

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

from mobeats_kb.api.middleware.auth import get_current_access_profile, get_current_claims
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.ids import ProjectId
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile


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


def require(permission: str | None = None) -> Callable[..., Awaitable[Claims]]:
    """Dependency factory: auth + autorizacion sobre UNA coleccion, en una linea.

    Uso::

        @router.post("/projects/{project_id}/sources", status_code=201)
        async def create_source(
            project_id: str,
            claims: Claims = Depends(require("gestionar_fuentes_propias")),
        ) -> ...:
            ...

    PR2b: el parametro paso de ``action`` (un tier del enum ``Role``) a
    ``permission`` (un ``permission_key`` nombrado del catalogo de
    ``domain/value_objects/access.py``), y ``None`` significa "solo lectura de
    contenido": el conjunto resuelto de colecciones YA es la decision completa.
    No es el tier mas bajo de una escalera -- es la ausencia de un eje. Ver el
    docstring de ``RbacService`` para por que la escalera no podia sobrevivir.

    La dependencia devuelta ``_dep``:
    1. Resuelve ``Claims`` via ``get_current_claims`` (B2) -- 401 si el token
       falta o es invalido.
    2. Resuelve el ``AccessProfile`` del request via
       ``get_current_access_profile`` -- el conjunto de colecciones y los
       permisos nombrados, leidos de POSTGRES por request y nunca del token
       (ADR-038).
    3. Resuelve el ``project_id`` del path o del body.
    4. Llama ``rbac.authorize(...)`` -- 403 si la coleccion no esta en el
       conjunto resuelto, o si falta el permiso nombrado.
    5. Devuelve los ``Claims`` verificados al handler.

    FAIL-CLOSED (design 3): cualquier excepcion de la cadena propaga. NO hay
    ningun try/except que pueda tragarse una falla y dejar pasar el request.

    Args:
        permission: el ``permission_key`` que la operacion exige, o ``None`` si
            es solo lectura de contenido.

    Returns:
        Una dependencia async de FastAPI que resuelve a ``Claims``.
    """

    async def _dep(
        request: Request,
        claims: Claims = Depends(get_current_claims),
        profile: AccessProfile = Depends(get_current_access_profile),
        rbac: RbacService = Depends(get_rbac_service),
    ) -> Claims:
        """Dependencia interna -- resuelve project_id y autoriza.

        SECURITY MODEL (design 7 S3 -- fail-closed INCONDICIONAL):
        El ``project_id`` SIEMPRE debe estar presente para un endpoint protegido
        por ``require()`` -- del path param (``/projects/{project_id}/...``) o
        como campo REQUERIDO del body model. Cuando falta en el body, quien
        contesta es ESTA funcion, con 403: FastAPI resuelve las sub-dependencies
        ANTES de validar el body contra el modelo Pydantic, asi que Pydantic no
        llega a correr. Ver la nota de orden corregido en el docstring del
        modulo, que es la fuente de verdad.

        ``_resolve_project_id`` devuelve ``None`` cuando el body no trae la key
        O cuando el endpoint simplemente no tiene ningun project_id que
        resolver. Esa rama lanza ``ForbiddenError`` INCONDICIONALMENTE: un
        endpoint que necesita alcance de organizacion usa ``require_org()``,
        nunca ``require()`` con project_id opcional.

        El GUARDRAIL ``test_no_protected_endpoint_allows_optional_project_id``
        sigue existiendo y sigue fallando si CUALQUIER endpoint protegido por
        ``require()`` no exige project_id -- pero ya no es la UNICA capa: es
        defensa en profundidad sobre una funcion que tambien es fail-closed por
        si misma.

        EMPTY-``sub`` GUARD (conversation-domain-backend, design Decision 6).
        Rechazado ACA, antes de autorizar y por lo tanto antes de que cualquier
        handler abra su transaccion. Mismo tratamiento que
        ``_resolve_project_id`` le da a ``project_id=""``: una identidad falsy no
        es "ausente", es invalida, y lo que hay que evitar es arrastrarla al SQL.

        POR QUE EN EL BORDE Y NO EN RLS: con un ``sub`` vacio las politicas de
        conversaciones siguen cerrando --``NULLIF(current_setting(
        'app.current_user_id', true), '')`` es NULL y no matchea nada-- pero el
        llamante recibiria un 404 sobre una conversacion que SI es suya, o un
        500 por violacion de ``WITH CHECK`` en una escritura. Ninguna de las dos
        respuestas es verdadera. RLS contiene; el borde es lo que falla FUERTE.

        POR QUE EN ``require`` Y NO POR ROUTER: una guarda cubre ``/query``, las
        rutas de conversaciones y todo endpoint protegido que se agregue
        despues. Cinco copias por router hoy son N manana, y quien se olvide de
        una embarca un artefacto de RLS en vez de un 403.
        """
        if not claims.sub:
            raise ForbiddenError("Forbidden")

        project_id = await _resolve_project_id(request)
        if project_id is None:
            # Fail-OPEN historico, cerrado en identity-authz-and-areas 7 S3:
            # sin project_id no se tomo ninguna decision de autorizacion sobre
            # una coleccion, asi que esto MUST rechazar -- nunca caer a un
            # handler con claims no autorizados. Un endpoint sin coleccion en
            # scope pertenece a require_org(), no a require().
            raise ForbiddenError("Forbidden")
        # Lanza ForbiddenError (-> 403 via el error handler) si la coleccion no
        # esta en el conjunto resuelto, o si falta el permiso nombrado.
        rbac.authorize(
            profile=profile,
            collection_id=str(ProjectId(project_id)),
            permission=permission,
        )
        return claims

    return _dep


def require_admin_subject() -> Callable[..., Awaitable[Claims]]:
    """Dependency factory: coleccion en el conjunto resuelto **y** sujeto ADMIN.

    EL HUECO DECLARADO DEL MODELO NUEVO, FAIL-CLOSED Y REVERSIBLE
    --------------------------------------------------------------
    Existe para los TRES endpoints que ninguno de los 11 ``permission_key`` del
    requerimiento nombra: ``DELETE /projects/{id}/sources/{id}``,
    ``POST /documents/generate`` y ``POST /validate/test-case``. La razon
    completa --incluida la medicion de que los dos ultimos no tienen llamador de
    producto, y por que no se invento un 12.o permiso-- esta en el docstring de
    ``RbacService.authorize_admin_subject``.

    Es una TERCERA forma de decision de autorizacion, no un ``require()`` con un
    flag. Escrita asi, ``grep require_admin_subject`` devuelve exactamente los
    tres endpoints del hueco: un booleano en la firma de ``require()`` los
    volveria indistinguibles del resto en una auditoria.

    El guardrail generalizado (``tests/unit/test_require_dependency.py``) acepta
    las tres --``require()``, ``require_org()`` y ``require_admin_subject()``-- y
    sigue exigiendo que ningun endpoint protegido use NINGUNA.

    Returns:
        Una dependencia async de FastAPI que resuelve a ``Claims``.
    """

    async def _dep(
        request: Request,
        claims: Claims = Depends(get_current_claims),
        profile: AccessProfile = Depends(get_current_access_profile),
        rbac: RbacService = Depends(get_rbac_service),
    ) -> Claims:
        if not claims.sub:
            raise ForbiddenError("Forbidden")
        project_id = await _resolve_project_id(request)
        if project_id is None:
            raise ForbiddenError("Forbidden")
        rbac.authorize_admin_subject(
            profile=profile,
            collection_id=str(ProjectId(project_id)),
        )
        return claims

    return _dep


def require_org(permission: str) -> Callable[..., Awaitable[Claims]]:
    """Dependency factory: autorizar contra un permiso de ADMINISTRACION del llamante.

    Uso::

        @router.get("/users")
        async def list_users(
            claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios")),
        ) -> ...:
            ...

    A diferencia de ``require(permission)``, esta dependencia MUST NOT resolver
    ni exigir un ``project_id`` en ningun lado del request -- existe justamente
    para los endpoints que no tienen ninguna coleccion en scope (design 7 S3,
    spec api-endpoints require-org-para-endpoints-de-alcance-organizacion).

    PR2b: el parametro paso de ``action`` (un tier del enum) al
    ``permission_key`` de administracion concreto que la operacion exige, y el
    sujeto paso del "grant de alcance ``org``" de ``role_grants`` --tabla que
    2b.4 dropea-- al ``AccessProfile`` resuelto en Postgres. Tener el permiso de
    administracion ES el hecho de membresia: MUST NOT mirar ``collection_ids``,
    porque un administrador recien creado, sin ninguna carpeta concedida, tiene
    que poder entrar a la pantalla de usuarios.

    Todo endpoint protegido de este cambio MUST usar ``require()``,
    ``require_org()`` o ``require_admin_subject()`` -- nunca ninguna (el
    guardrail generalizado, ``tests/unit/test_require_dependency.py``, lo
    asegura).

    La dependencia devuelta ``_dep``:
    1. Resuelve ``Claims`` via ``get_current_claims`` (401 si el token falta o
       es invalido).
    2. Resuelve el ``AccessProfile`` del request.
    3. Llama ``rbac.authorize_org(...)`` -- 403 si el sujeto no es Admin o si no
       tiene concedido ese permiso.
    4. Devuelve los ``Claims`` verificados.

    FAIL-CLOSED, misma postura que ``require()``: un ``claims.sub`` vacio se
    rechaza antes de intentar autorizar (la misma guarda de borde, documentada
    largo en ``require()`` arriba -- aplica igual aca).

    Args:
        permission: uno de los ``ADMIN_PERMISSION_KEYS`` de
            ``domain/value_objects/access.py``.

    Returns:
        Una dependencia async de FastAPI que resuelve a ``Claims``.
    """

    async def _dep(
        claims: Claims = Depends(get_current_claims),
        profile: AccessProfile = Depends(get_current_access_profile),
        rbac: RbacService = Depends(get_rbac_service),
    ) -> Claims:
        if not claims.sub:
            raise ForbiddenError("Forbidden")
        rbac.authorize_org(profile=profile, permission=permission)
        return claims

    return _dep
