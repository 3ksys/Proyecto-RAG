"""RBAC dependency factories — require(Action) and require_org(Action) (B3.2,
design §3, §7 S3, G6).

``require(permission)`` is a dependency FACTORY: it takes the
``permission_key`` the operation requires (or ``None`` for pure content reads)
and returns a FastAPI dependency that composes authentication
(B2 get_current_claims) with authorization (RbacService over the request's
``AccessProfile``) in a single declarative line per endpoint::

    claims: Claims = Depends(require("<permission_key>"))

It has NO production caller today (admin-acceso-completo-y-shell): its last
users, the sources and drive-sync-events routes, moved to
``require_admin_subject()``. It stays because ``api-endpoints
§dependency-require-action`` norms it and ``tests/unit/test_require_dependency.py``
exercises it; removing it "because nobody uses it" would leave those scenarios
dangling.

``require_org(permission)`` (identity-authz-and-areas, design 7 S3) is the same
shape for endpoints scoped to the ORGANIZATION rather than a collection --
authorizes against an ADMIN named permission and never resolves a
``collection_id``::

    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios"))

``require_admin_subject()`` is the third form: collection-scoped like
``require()``, but it demands the ADMIN subject instead of a named permission.
It protects SEVEN endpoints: the five routes of the sources surface
(``api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin``)
and the two of the declared, reversible hole (``POST /documents/generate``,
``POST /validate/test-case``) -- see ``RbacService.authorize_admin_subject``.
The sync log left it for ``require_admin_subject_many()`` (below).

``require_scope(permission)`` (general-query-scope, PR3c unidad 3.4) is the
FOURTH form, and the first one that hands the handler a VALUE rather than just
``Claims`` (``require_admin_subject_many()``, below, is the other). Its axis
is the query SCOPE -- one Area (its enabled folders) or General (every Area
the subject reaches) -- which is 0..N collections, not the scalar one
``require()`` decides on. Like ``require_org()`` it MUST NOT resolve
or demand a ``collection_id`` anywhere in the request::

    authorized: AuthorizedScope = Depends(require_scope())

``require_admin_subject_many()`` (bitacora-seleccion-multiple, design D2) is the
FIFTH form: ``require_admin_subject()`` applied to EVERY id of a query-string
list, returning the authorized set (``AuthorizedCollections``) the same way
``require_scope()`` does -- so TWO of the five hand the handler a value::

    authorized: AuthorizedCollections = Depends(require_admin_subject_many())

The generalized invariant this module now enforces: **every protected
endpoint uses ``require()``, ``require_org()``, ``require_admin_subject()``,
``require_scope()`` or ``require_admin_subject_many()``** --
``tests/unit/test_require_dependency.py`` guards it.
Las CINCO son decisiones de autorizacion validas; lo que el guardrail prohibe
es que un endpoint protegido no use NINGUNA.

Design decisions (design §3, §7 S3):
- Fail-closed: any failure in auth or RBAC raises a 401/403 exception. NEVER
  falls through to a default 200. ``require()``'s ``collection_id is None``
  branch is UNCONDITIONALLY fail-closed (S3) — it no longer relies on every
  caller happening to make ``collection_id`` mandatory.
- collection_id resolution: _resolve_collection_id reads from the path param
  ``collection_id`` if it exists; otherwise from the parsed JSON body.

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
  S3 because the old fail-open branch never raised on ``collection_id is
  None`` — it silently returned claims and let Pydantic's 422 win a race it
  was never actually running concurrently with. Now that this branch raises
  unconditionally, a request that omits ``collection_id`` entirely from a
  body-validated endpoint (``/query``, ``/documents/generate``,
  ``/validate/test-case``) gets **403 fail-closed from require(), not 422
  from Pydantic** — the dependency never reaches the point where Pydantic
  would have run. This is a real, narrow behavior change for those three
  endpoints (previously 422, now 403, for a body that omits the
  ``collection_id`` key specifically) — see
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
from dataclasses import dataclass
from functools import lru_cache

from fastapi import Depends, Request

from mobeats_kb.api.middleware.auth import get_current_access_profile, get_current_claims
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.exceptions import ForbiddenError, ValidationError
from mobeats_kb.domain.value_objects.ids import CollectionId
from mobeats_kb.domain.value_objects.scope import ConversationScope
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


async def _resolve_collection_id(request: Request) -> str | None:
    """Extract the ``collection_id`` from the request path params or JSON body.

    Resolution order (design §3):
    1. Path parameter ``collection_id`` — present on routes like
       ``/collections/{collection_id}/sources``.
    2. JSON body field ``collection_id`` — present on routes like ``/query``,
       ``/documents/generate``, ``/validate/test-case``.
    3. None — if neither is present, ``require()`` (design §7 S3) now rejects
       unconditionally with ``ForbiddenError`` (403) BEFORE Pydantic's body
       validation ever runs — see the corrected ordering note on the module
       docstring above. This is NOT the same as Pydantic's 422: a body that
       merely fails OTHER field validations (wrong type, extra required
       field) while still carrying a truthy ``collection_id`` key reaches
       Pydantic normally, since this function already returned a value.
    """
    # 1. Path parameter
    path_pid = request.path_params.get("collection_id")
    if path_pid:
        return str(path_pid)

    # 2. JSON body.
    #    Two distinct cases (fail-closed, design §3):
    #    a) Key PRESENT + truthy value → extract and return as the collection_id.
    #    b) Key PRESENT + falsy value (e.g. "" or 0) → key exists but value is
    #       semantically invalid. We raise ForbiddenError HERE instead of returning
    #       a falsy string that would crash CollectionId("") with ValueError → 500.
    #
    #    WHY THE FALSY CASE IS ITS OWN BRANCH AND NOT JUST `return None`:
    #    both end in a 403, but they end there by DIFFERENT routes, and the
    #    difference is what keeps `CollectionId("")` from ever being constructed.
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
        if isinstance(body, dict) and "collection_id" in body:
            pid_value = body["collection_id"]
            if pid_value:
                return str(pid_value)
            # Key present but falsy (e.g. "") — fail-closed immediately.
            raise ForbiddenError("Forbidden")
    except ForbiddenError:
        raise  # let the specific error propagate, don't swallow it
    except Exception:  # noqa: BLE001,S110 — body no parsea → sin collection_id; RBAC fail-closed abajo
        # Swallow deliberado: si el body no parsea, caemos a ``return None`` y RBAC decide.
        pass

    return None


def require(permission: str | None = None) -> Callable[..., Awaitable[Claims]]:
    """Dependency factory: auth + autorizacion sobre UNA coleccion, en una linea.

    Uso::

        @router.get("/collections/{collection_id}/things")
        async def list_things(
            collection_id: str,
            claims: Claims = Depends(require("<permission_key>")),
        ) -> ...:
            ...

    Sin llamador de produccion hoy: ver el docstring del modulo.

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
    3. Resuelve el ``collection_id`` del path o del body.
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
        """Dependencia interna -- resuelve collection_id y autoriza.

        SECURITY MODEL (design 7 S3 -- fail-closed INCONDICIONAL):
        El ``collection_id`` SIEMPRE debe estar presente para un endpoint protegido
        por ``require()`` -- del path param (``/collections/{collection_id}/...``) o
        como campo REQUERIDO del body model. Cuando falta en el body, quien
        contesta es ESTA funcion, con 403: FastAPI resuelve las sub-dependencies
        ANTES de validar el body contra el modelo Pydantic, asi que Pydantic no
        llega a correr. Ver la nota de orden corregido en el docstring del
        modulo, que es la fuente de verdad.

        ``_resolve_collection_id`` devuelve ``None`` cuando el body no trae la key
        O cuando el endpoint simplemente no tiene ningun collection_id que
        resolver. Esa rama lanza ``ForbiddenError`` INCONDICIONALMENTE: un
        endpoint que necesita alcance de organizacion usa ``require_org()``,
        nunca ``require()`` con collection_id opcional.

        El GUARDRAIL ``test_no_protected_endpoint_allows_optional_project_id``
        sigue existiendo y sigue fallando si CUALQUIER endpoint protegido por
        ``require()`` no exige collection_id -- pero ya no es la UNICA capa: es
        defensa en profundidad sobre una funcion que tambien es fail-closed por
        si misma.

        EMPTY-``sub`` GUARD (conversation-domain-backend, design Decision 6).
        Rechazado ACA, antes de autorizar y por lo tanto antes de que cualquier
        handler abra su transaccion. Mismo tratamiento que
        ``_resolve_collection_id`` le da a ``collection_id=""``: una identidad falsy no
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

        collection_id = await _resolve_collection_id(request)
        if collection_id is None:
            # Fail-OPEN historico, cerrado en identity-authz-and-areas 7 S3:
            # sin collection_id no se tomo ninguna decision de autorizacion sobre
            # una coleccion, asi que esto MUST rechazar -- nunca caer a un
            # handler con claims no autorizados. Un endpoint sin coleccion en
            # scope pertenece a require_org(), no a require().
            raise ForbiddenError("Forbidden")
        # Lanza ForbiddenError (-> 403 via el error handler) si la coleccion no
        # esta en el conjunto resuelto, o si falta el permiso nombrado.
        rbac.authorize(
            profile=profile,
            collection_id=str(CollectionId(collection_id)),
            permission=permission,
        )
        return claims

    return _dep


@dataclass(frozen=True)
class AuthorizedScope:
    """Lo que ``require_scope()`` entrega al handler: la identidad Y el conjunto.

    POR QUE ESTA FACTORY DEVUELVE UN OBJETO Y LAS DE SI/NO DEVUELVEN ``Claims``
    ---------------------------------------------------------------------------
    ``require()``, ``require_org()`` y ``require_admin_subject()`` contestan
    si/no y el handler ya sabe sobre que coleccion opera: viene en el path.
    (``require_admin_subject_many()`` es la otra que devuelve un objeto,
    ``AuthorizedCollections``, por la misma razon que esta.) Esta contesta
    si/no **y con que conjunto**, porque un scope son de 0 a N colecciones
    que nadie escribio en la URL. Devolver solo ``claims`` obligaria al
    handler a rearmar ese conjunto desde ``profile.collection_ids``, y el
    comentario que vivia en
    ``api/routers/query.py`` ya advertia por que eso es exactamente lo que no
    hay que hacer: "seria autorizar por alcance en el handler, que es el eje que
    el design separa a proposito". Con el conjunto viniendo de la misma llamada
    que lo autorizo, esa divergencia no tiene donde ocurrir.

    Attributes:
        claims: la identidad verificada, igual que devuelven las de si/no.
        scope: el scope AUTORIZADO — General o una seleccion. En una
            REPREGUNTA (body con ``conversation_id``) es siempre General: el
            alcance del body no se autoriza ni se usa (P5) y el handler NO lo
            lee; el que manda es el persistido, re-autorizado en el paso 4c
            (``RbacService.reauthorize_persisted_scope``).
        collection_ids: las colecciones que este request puede leer. Vacio
            significa 0 chunks, NUNCA "sin filtro".
        profile: el ``AccessProfile`` YA resuelto para autorizar este mismo
            request (``profile.is_admin``, ``platform_permissions``,
            ``admin_permissions``). ``_dep`` lo recibia via
            ``Depends(get_current_access_profile)`` y lo usaba para llamar
            ``rbac.authorize_scope(...)`` pero lo DESCARTABA aca — un handler
            que necesitara, por ejemplo, gatear un campo de respuesta por un
            permiso de plataforma (``ver_consumo``) no tenia forma de
            alcanzarlo sin volver a resolver el perfil, una SEGUNDA fuente de
            la misma verdad que este objeto existe para evitar (mismo
            argumento que ``collection_ids`` arriba).
    """

    claims: Claims
    scope: ConversationScope
    collection_ids: tuple[str, ...]
    profile: AccessProfile


async def _resolve_conversation_scope(request: Request) -> ConversationScope:
    """Resolver el scope que este request AUTORIZA. Fail-closed ante lo ilegible.

    Orden de resolucion:

    1. Campo ``scope_kind`` del body JSON (mas ``entries`` para una seleccion,
       consulta-multi-area-coleccion D2). Toda forma ilegal —discriminador
       desconocido o el ``"area"`` anterior, seleccion vacia, General con
       entradas, entrada sin carpetas o con una fuera del enum, area repetida,
       mas de ``MAX_SCOPE_ENTRIES``— se rechaza con ``ForbiddenError``, no con
       ``ValidationError``: un scope irresoluble es una decision de
       autorizacion negativa, no un fallo del servidor, y dejar escapar el
       ``ValidationError`` lo convertiria en un 500. El parseo corre SIEMPRE,
       tambien en una repregunta: todavia no se sabe si el alcance se usara.

    2. Sin ``scope_kind`` en el body -> **General** (y unas ``entries`` sin
       discriminador son General con entradas: forma ilegal, 403).

    3. **Repregunta** (body con ``conversation_id`` no nulo) -> se autoriza
       **General**, nunca el alcance del body (P5, design D3 paso 0): un
       alcance de forma legal que nombre un area ajena MUST NOT rechazar la
       repregunta, y lo que se autorice aca MUST NOT usarse para el retrieval.
       General es el inocuo: su conjunto es el propio del llamante. El alcance
       que manda es el PERSISTIDO, re-autorizado por el handler en el paso 4c.

    POR QUE EL DEFAULT ES GENERAL Y NO UN RECHAZO, Y POR QUE NO ES EL FAIL-OPEN
    QUE S3 CERRO
    ---------------------------------------------------------------------------
    Los endpoints de conversacion no declaran scope en el request: el scope de
    una conversacion vive en su FILA (``scope_kind``/``area_id``), no en la URL
    ni en el body, y a la altura de una dependencia todavia no hay transaccion
    con la que leerla. La alternativa —rechazar— dejaria sin guarda posible a
    los cinco endpoints, y la alternativa de leer la fila aca convertiria una
    dependencia en un consumidor de base de datos.

    General es la eleccion CONSERVADORA, no la permisiva, y es la MISMA que la
    migracion ``b5c6d7e8f9a0`` tomo para el DEFAULT de la columna, con la razon
    escrita alli: "una conversacion cuyo scope nadie declaro no deberia
    reclamar en silencio un area que no tiene". Su conjunto autorizado es
    ``profile.collection_ids``, o sea EXACTAMENTE lo que el llamante ya tenia
    resuelto: no concede nada nuevo, y para un sujeto sin grants es vacio.

    Y NO es el fail-open que ``require()`` cerro en S3: alla la rama devolvia
    ``claims`` sin llamar a ``rbac`` en absoluto. Aca ``authorize_scope``
    SIEMPRE corre —incluida la puerta del permiso nombrado—; lo unico que el
    default elige es cual de los dos scopes legales se autoriza.

    LA GUARDA CONTRA EL ABUSO DE ESE DEFAULT YA EXISTE (A3)
    ---------------------------------------------------------------------------
    Es ``test_require_scope_routes_declare_a_scope_or_are_allowlisted``
    (``tests/unit/test_require_scope_scope_declaration.py``): toda ruta
    protegida por ``require_scope()`` declara ``scope_kind`` en su request o
    figura en una lista razonada —con una razon escrita por entrada, igual que
    ``_NO_AUTHORIZATION_DECISION``—, de modo que poner un endpoint de contenido
    en esta factory sin declarar su scope es un acto visible y revisable en vez
    de una omision silenciosa.

    ESTE PARRAFO DECIA QUE EL GUARDRAIL NO SE PODIA ESCRIBIR, y tenia razon
    cuando se escribio: ``require_scope()`` tenia CERO call sites, asi que el
    test habria recorrido un conjunto vacio y habria pasado sin poder fallar —
    verde por vacuidad, la clase de test que este repo ya midio tres veces. A3
    le da a la factory sus rutas de conversacion, y el guardrail entra con
    ellas; su asercion de conjunto no vacio, y de igualdad exacta contra un
    inventario declarado, es lo que impide que la vacuidad vuelva.
    """
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 — body ausente o ilegible: no declara scope
        # Swallow deliberado y ACOTADO: "no hay body" no es "el scope es
        # invalido". Un body que SI parsea y trae una forma ilegal cae en el
        # bloque de abajo, que rechaza.
        return ConversationScope.general()

    if not isinstance(body, dict):
        return ConversationScope.general()

    try:
        declared = ConversationScope.from_wire(
            kind=body["scope_kind"] if "scope_kind" in body else "general",
            entries=body.get("entries"),
        )
    except ValidationError as exc:
        # Traducido a 403 a proposito. El mensaje generico es el mismo que el de
        # RbacService: la forma exacta del scope pedido no vuelve al llamante.
        raise ForbiddenError("Forbidden") from exc

    if body.get("conversation_id") is not None:
        # Repregunta: el body ya paso el parseo de forma, pero no se autoriza
        # ni se usa (paso 3 del docstring).
        return ConversationScope.general()
    return declared


def require_scope(permission: str | None = None) -> Callable[..., Awaitable[AuthorizedScope]]:
    """Dependency factory: autorizar por SCOPE de consulta — la CUARTA forma.

    Uso::

        @router.post("/query")
        async def query(
            body: QueryRequest,
            authorized: AuthorizedScope = Depends(require_scope()),
        ) -> ...:
            ...

    EL HERMANO EXPLICITO, Y ``require()`` NO SE RELAJA
    ---------------------------------------------------
    ``general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed``
    lo exige literalmente: *"``require()`` MUST NOT relajarse para aceptar un
    scope ausente: su fail-closed incondicional y su guardrail
    ``test_no_protected_endpoint_allows_optional_project_id`` MUST permanecer
    intactos. Los endpoints con scope de conversacion MUST usar una dependencia
    hermana explicita, del mismo modo que ``require_org()`` es el precedente
    para los endpoints sin coleccion en scope."*

    Esta factory es esa hermana. Como ``require_org()``, MUST NOT resolver ni
    exigir un ``collection_id`` en ningun lado del request: su eje es el scope, no
    la carpeta. Resolverlo volveria a conflar los dos ejes que este cambio
    separa.

    La dependencia devuelta ``_dep``:
    1. Rechaza un ``claims.sub`` vacio — la MISMA guarda de borde de D6 que las
       otras cuatro tienen, y por la misma razon (documentada largo en
       ``require()``): una identidad falsy en el SQL produce un 404 sobre una
       conversacion propia o un 500 de ``WITH CHECK``, y ninguna de las dos
       respuestas es verdadera.
    2. Resuelve el scope del request (``_resolve_conversation_scope``).
    3. Llama ``rbac.authorize_scope(...)`` — 403 si CUALQUIER entrada de la
       seleccion no esta autorizada (P3), o si falta el permiso nombrado. Un
       scope que resuelve VACIO se acepta y devuelve 0 chunks: scope
       irresoluble y scope vacio MUST NOT colapsarse.
    4. Devuelve ``AuthorizedScope`` con el conjunto que se autorizo.

    FAIL-CLOSED, misma postura que las otras cuatro: ninguna excepcion de la
    cadena se traga.

    Args:
        permission: el ``permission_key`` que la operacion exige, o ``None`` si
            es solo lectura de contenido.

    Returns:
        Una dependencia async de FastAPI que resuelve a ``AuthorizedScope``.
    """

    async def _dep(
        request: Request,
        claims: Claims = Depends(get_current_claims),
        profile: AccessProfile = Depends(get_current_access_profile),
        rbac: RbacService = Depends(get_rbac_service),
    ) -> AuthorizedScope:
        if not claims.sub:
            raise ForbiddenError("Forbidden")
        scope = await _resolve_conversation_scope(request)
        collection_ids = rbac.authorize_scope(profile=profile, scope=scope, permission=permission)
        return AuthorizedScope(
            claims=claims, scope=scope, collection_ids=collection_ids, profile=profile
        )

    return _dep


def require_admin_subject() -> Callable[..., Awaitable[Claims]]:
    """Dependency factory: coleccion en el conjunto resuelto **y** sujeto ADMIN.

    LOS SIETE ENDPOINTS QUE LA USAN
    -------------------------------
    - Las CINCO rutas de la superficie de Gestion de fuentes
      (admin-acceso-completo-y-shell, design D2):
      ``GET``/``POST /collections/{id}/sources``, ``POST .../sources/upload``,
      ``GET .../sources/formats`` y ``DELETE .../sources/{id}``. La bitacora,
      que tambien es solo del Admin, paso a ``require_admin_subject_many()``
      (bitacora-seleccion-multiple D2). Las dos pantallas son solo del Admin por
      decision del usuario (``api-endpoints
      §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin``), y
      ``tests/unit/test_sources_routes_require_admin_subject.py`` lo fija sobre
      ``app.routes``.
    - Los DOS del hueco declarado, fail-closed y reversible:
      ``POST /documents/generate`` y ``POST /validate/test-case``, que ninguno
      de los 11 ``permission_key`` del requerimiento nombra. La razon completa
      esta en el docstring de ``RbacService.authorize_admin_subject``.

    Es una TERCERA forma de decision de autorizacion, no un ``require()`` con un
    flag. Escrita asi, ``grep require_admin_subject`` devuelve exactamente esos
    siete endpoints: un booleano en la firma de ``require()`` los volveria
    indistinguibles del resto en una auditoria.

    El guardrail generalizado (``tests/unit/test_require_dependency.py``) acepta
    las CINCO --``require()``, ``require_org()``, ``require_admin_subject()``,
    ``require_scope()`` y ``require_admin_subject_many()``-- y sigue prohibiendo
    que un endpoint protegido no use NINGUNA.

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
        collection_id = await _resolve_collection_id(request)
        if collection_id is None:
            raise ForbiddenError("Forbidden")
        rbac.authorize_admin_subject(
            profile=profile,
            collection_id=str(CollectionId(collection_id)),
        )
        return claims

    return _dep


@dataclass(frozen=True)
class AuthorizedCollections:
    """Lo que ``require_admin_subject_many()`` entrega: la identidad Y el conjunto.

    Mismo molde que ``AuthorizedScope``: con la decision y el conjunto saliendo
    de la misma llamada, el handler no tiene como listar otro conjunto que el
    autorizado (por ejemplo, la query cruda con sus repetidos).

    Attributes:
        claims: la identidad verificada.
        collection_ids: las colecciones autorizadas, sin repetidos y en el orden
            pedido. Nunca vacio: la lista vacia es 403.
    """

    claims: Claims
    collection_ids: tuple[str, ...]


def require_admin_subject_many() -> Callable[..., Awaitable[AuthorizedCollections]]:
    """Dependency factory: CADA coleccion de la lista en el conjunto resuelto **y** sujeto ADMIN.

    La QUINTA forma de decision de autorizacion (bitacora-seleccion-multiple,
    design D2). La usa una ruta: ``GET /drive-sync-events?collection_id=a&collection_id=b``
    (``api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin``).

    POR QUE UNA FACTORY SEPARADA Y NO UN FLAG DE ``require_admin_subject()``
    -------------------------------------------------------------------------
    El mismo argumento que separa a las otras cuatro: con un booleano, la ruta
    multi-coleccion quedaria indistinguible de las de una coleccion en una
    auditoria. Asi, ``grep require_admin_subject_many`` devuelve exactamente la
    suya, y el guardrail la reconoce por su propio prefijo de nombre
    (``"require_admin_subject_many."``, que no se confunde con
    ``"require_admin_subject."``).

    LO QUE LEE, Y LO QUE NO
    ------------------------
    - La lista sale **solo** de ``request.query_params.getlist("collection_id")``:
      ni del path ni del cuerpo. La ruta no tiene ``{collection_id}``, y leer el
      cuerpo de un ``GET`` seria un segundo canal que nadie declara.
    - **No** construye ``CollectionId``. ``CollectionId("")`` lanza ``ValueError``,
      que la app responde 500; un ``collection_id=`` en blanco se rechaza por
      pertenencia en el servicio, con el 403 generico.

    ORDEN DE RESPUESTAS: 401 -> 403 -> 422
    ---------------------------------------
    FastAPI resuelve esta sub-dependencia ANTES de validar el modelo de query de
    la ruta (ver la nota de orden del docstring del modulo), asi que la lista
    vacia, un id en blanco o ajeno y un no Admin responden 403 antes de que el
    tope de 50 ids, el ``limit`` o el cursor produzcan un 422. La forma del
    request no se le revela a quien no esta autorizado.

    Toda ruta que la use MUST declarar ``collection_id`` como parametro de query
    requerido de tipo lista (``test_every_multi_collection_route_requires_a_collection_id_list``).

    Returns:
        Una dependencia async de FastAPI que resuelve a ``AuthorizedCollections``.
    """

    async def _dep(
        request: Request,
        claims: Claims = Depends(get_current_claims),
        profile: AccessProfile = Depends(get_current_access_profile),
        rbac: RbacService = Depends(get_rbac_service),
    ) -> AuthorizedCollections:
        if not claims.sub:
            raise ForbiddenError("Forbidden")
        collection_ids = rbac.authorize_admin_subject_many(
            profile=profile,
            collection_ids=request.query_params.getlist("collection_id"),
        )
        return AuthorizedCollections(claims=claims, collection_ids=collection_ids)

    return _dep


@dataclass(frozen=True)
class AuthorizedContentReader:
    """What ``require_content_reader()`` hands the handler: the identity and the set.

    Same mould as ``AuthorizedScope`` / ``AuthorizedCollections``: the decision and
    the set it was taken against come out of one call, so the handler cannot read a
    wider set than the one resolved for this request.

    Attributes:
        claims: the verified identity.
        collection_ids: the collections the caller may read RIGHT NOW (the full
            resolved set, ADR-038), never the ones a conversation selected.
    """

    claims: Claims
    collection_ids: tuple[str, ...]


def require_content_reader() -> Callable[..., Awaitable[AuthorizedContentReader]]:
    """Dependency factory: authenticated caller plus the collections they may read.

    The SIXTH form of authorization decision
    (inventario-documentos-por-cliente, design D16; api-endpoints
    §get-sources-download-esta-fuera-de-la-superficie-de-gestion-de-fuentes). One
    route uses it: ``GET /sources/{source_id}/download``.

    WHY A FACTORY OF ITS OWN
    ------------------------
    - ``require()`` resolves a ``collection_id`` from the REQUEST. This route has
      none, and must not: with the collection in the path, "collection not granted"
      would be a 403 and "no such source" a 404, which is an existence oracle.
    - ``require_admin_subject()`` demands the Admin. Downloading is content READING,
      open to anyone authorized to see the source (product decision 5).
    - ``require_scope()`` authorizes the SELECTED scope of a turn. Selection is not
      an authorization boundary (D17).
    Written as a flag on one of those, ``grep require_content_reader`` would stop
    returning exactly this route, and the guardrail could not tell it apart.

    WHAT IT DECIDES, AND WHAT IT LEAVES TO THE HANDLER
    --------------------------------------------------
    Only the half that depends on the CALLER: a non-empty ``sub`` (an empty one
    cannot be audited or rate-limited per user, so it is refused here, before the
    handler, with the generic 403 of ``require_admin_subject_many``) and the resolved
    ``profile.collection_ids``. The half that depends on the ROW (live, and its
    collection in that set) needs a read under the org GUC and is
    ``RbacService.can_read_source_content``, called by the handler.

    Raises:
        ForbiddenError: empty ``sub`` (generic message).
        Unauthenticated callers get the 401 of ``get_current_claims`` first.
    """

    async def _dep(
        claims: Claims = Depends(get_current_claims),
        profile: AccessProfile = Depends(get_current_access_profile),
    ) -> AuthorizedContentReader:
        if not claims.sub:
            raise ForbiddenError("Forbidden")
        return AuthorizedContentReader(claims=claims, collection_ids=profile.collection_ids)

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
    ni exigir un ``collection_id`` en ningun lado del request -- existe justamente
    para los endpoints que no tienen ninguna coleccion en scope (design 7 S3,
    spec api-endpoints require-org-para-endpoints-de-alcance-organizacion).

    PR2b: el parametro paso de ``action`` (un tier del enum) al
    ``permission_key`` de administracion concreto que la operacion exige, y el
    sujeto paso del "grant de alcance ``org``" de ``role_grants`` --tabla que
    2b.4 dropea-- al ``AccessProfile`` resuelto en Postgres. Tener el permiso de
    administracion ES el hecho de membresia: MUST NOT mirar ``collection_ids``,
    porque un administrador recien creado, sin ninguna carpeta concedida, tiene
    que poder entrar a la pantalla de usuarios.

    Todo endpoint protegido MUST usar ``require()``, ``require_org()``,
    ``require_admin_subject()``, ``require_scope()`` o
    ``require_admin_subject_many()`` -- nunca ninguna (el guardrail generalizado,
    ``tests/unit/test_require_dependency.py``, lo asegura).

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
