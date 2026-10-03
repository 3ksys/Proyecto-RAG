"""IdentityResolverPort — resolves WHO is calling and WHAT they can do (design §3).

The token now proves ONLY "who is calling" (signature + iss/aud/exp/email_
verified); "who can do what" is resolved from Postgres on every request, at
the exact point where the old custom-claims Claims used to be built
(``api/middleware/auth.py``, between ``verify_token`` and
``request.state.claims = claims``). ``set_tenant_guc``/``RbacService``/the
eight existing routers do not change — this port only decides what goes INTO
``Claims.org_id`` and the caller's ``AccessProfile`` before they reach those.
"""

from __future__ import annotations

import abc
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from mobeats_kb.domain.value_objects.access import Sensitivity


@dataclass(frozen=True)
class LevelRef:
    """El sujeto Area+Nivel del usuario, ya resuelto a datos legibles.

    ``level_number`` (1/2/3) es la IDENTIDAD estable del Nivel; el nombre se
    deriva del numero y es de solo lectura (§3). ``alias`` es opcional, editable
    y SIN efecto funcional: es dato de apoyo para el selector del alta de
    usuario, y nada lo lee para decidir acceso.
    """

    area_id: str
    area_name: str
    level_number: int
    alias: str | None


@dataclass(frozen=True)
class AreaAccess:
    """Un area a la que el sujeto llega, con las sensibilidades que tiene.

    DISPERSO tambien en el cable: solo aparecen las areas con al menos una
    sensibilidad. Con ~100 areas, mandar las 300 celdas serian 300 booleanos de
    los cuales ~88% dirian "no" — la misma redundancia que el modelo de datos
    rechaza al no materializar filas ``false``.

    ``is_own_area`` (PR6-C, Home V2): marca la UNICA area (si la hay) que es la
    del Nivel del sujeto, no una a la que llego por acceso cruzado. Spec:
    level-access-grants §la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad.
    Siempre ``False`` para el Admin (no tiene Nivel), y ``True`` en exactamente
    el elemento cuya area es la del Nivel del sujeto Area+Nivel — incluso si ese
    elemento tiene el conjunto de sensibilidades vacio, porque la marca de
    propiedad es un eje independiente del acceso otorgado.
    """

    area_id: str
    area_name: str
    sensitivities: tuple[str, ...]
    is_own_area: bool = False


@dataclass(frozen=True)
class AccessProfile:
    """Todo lo que el modelo MVP1 resuelve para un sujeto, en un solo objeto.

    UN objeto y no cinco campos sueltos en ``ResolvedIdentity``: los cinco se
    calculan juntos, del mismo recorrido, y separarlos abre la puerta a que uno
    quede desactualizado respecto de los otros — que es exactamente la
    divergencia que ``_effective_permissions`` existe para impedir en el eje
    viejo.

    ``collection_ids`` VIVE aca y NO viaja en el payload de ``/me`` (D7). Es el
    otro consumidor de la misma resolucion: lo que filtra el retrieval. Que los
    dos salgan del MISMO objeto es la garantia estructural de que ``/me`` no
    puede mostrar una sensibilidad que el filtro SQL no aplique.

    ``area_collection_ids`` ES LA MISMA RESOLUCION EN LA FORMA QUE UN SCOPE DE
    AREA NECESITA, Y TAMPOCO VIAJA EN ``/me`` (PR3c, unidad 3.5)
    ---------------------------------------------------------------------------
    ``collection_ids`` es la union —el conjunto del modo General— y no dice a
    que area pertenece cada id. Una consulta a UN area necesita justamente esa
    particion, y derivarla en el consumidor obligaria a leer ``collections``
    otra vez: una SEGUNDA fuente de la misma verdad, que es la divergencia que
    este objeto existe para impedir. Los dos campos salen del mismo recorrido
    de ``resolve_access`` y ``collection_ids`` se DERIVA del mapa, asi que no
    pueden discrepar.

    Va en el MISMO objeto y NO dentro de ``AreaAccess``, a proposito:
    ``AreaAccess`` es lo que ``/me`` serializa, y meter ahi los ids de
    coleccion los pondria en el cable — exactamente lo que D7 prohibe.

    Una clave AUSENTE significa "sin ninguna sensibilidad concedida en esa
    area" (el consumidor MUST responder 403); una clave presente con ``()``
    significa "concedida pero sin ninguna coleccion clasificada dentro" (MUST
    responder 200 con 0 chunks). Colapsar las dos convierte un scope vacio
    legitimo en un rechazo.

    Todos los campos tienen default VACIO, al reves que ``email`` y
    ``display_name``. La razon es que aca el default seguro existe y alla no:
    un perfil vacio es "sin acceso" (fail-closed), mientras que un
    ``display_name`` vacio es la UI saludando a una persona con un UUID. Un
    resolver que se olvide de poblarlo deniega, no filtra.
    """

    is_admin: bool = False
    level: LevelRef | None = None
    area_access: tuple[AreaAccess, ...] = ()
    platform_permissions: tuple[str, ...] = ()
    admin_permissions: tuple[str, ...] = ()
    collection_ids: tuple[str, ...] = ()
    # `field(default_factory=dict)`, no `= {}`: un default mutable compartido
    # entre instancias es la forma de que el perfil de un request contamine al
    # del siguiente. Default VACIO = "sin acceso" (fail-closed), igual que los
    # otros cinco.
    area_collection_ids: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    # consulta-multi-area-coleccion (design D4): la MISMA resolucion por carpeta
    # `(area_id, sensibilidad)`, clave solo para las concedidas (presente con
    # `()` si no hay coleccion clasificada). La lee la re-autorizacion de una
    # entrada de carpetas explicitas. NO viaja en `/me` (D7), por la misma razon
    # que `area_collection_ids`.
    folder_collection_ids: Mapping[tuple[str, Sensitivity], tuple[str, ...]] = field(
        default_factory=dict
    )


@dataclass(frozen=True)
class ResolvedIdentity:
    """The output of identity resolution — what ``get_current_claims`` needs.

    ``user_id`` becomes ``Claims.sub`` (the KB's own id, NOT the OIDC subject
    — design §5's declared name debt). ``status`` is not carried by ``Claims``
    (adding it there for the sole benefit of ``GET /me`` would be the same
    "field with one reader" smell as ``app.current_project_ids``); callers
    that need it read it from the same resolution result, not from ``Claims``.

    ``project_ids``, ``roles`` Y ``org_role`` SE RETIRARON (PR2b, unidad 2b.4)
    ---------------------------------------------------------------------------
    Los tres salian de ``role_grants``, la tabla que esta unidad dropea, y los
    tres eran el eje de autorizacion VIEJO. Ya no tienen productor ni lector:
    ``require()``/``require_org()``/``require_admin_subject()`` deciden contra
    ``access`` (abajo), que se resuelve en la misma transaccion.

    ``org_role`` merece su parrafo porque su razon de existir era buena y ya no
    aplica: guardaba el rol del grant de alcance ``org`` en CRUDO, porque la
    expansion a ``{collection_id: role}`` destruia el alcance del que venia cada
    grant. El modelo nuevo no expande nada —un grant nombra
    ``(area, sensibilidad)`` y la coleccion se identifica por esa pareja— asi
    que no hay informacion que rescatar del crudo.

    ``Claims.project_ids``/``Claims.roles`` SIGUEN EXISTIENDO, y es deuda con
    destino declarado. Ya no salen de la base (nada las resuelve) sino del TOKEN
    tal como el adapter lo parseo, y NINGUN modulo de produccion las lee para
    autorizar — lo asevera
    ``test_no_production_module_authorizes_on_claims_project_ids``. Retirarlas
    del dataclass es un barrido mecanico de 29 archivos y ~49 sitios de
    construccion que enterraria el cambio de autorizacion en churn; va en su
    propia unidad.

    ``email`` is DISPLAY data with exactly one reader, ``GET /me`` — the same
    shape as ``status``, and it lives here for the same reason: on ``Claims`` it
    would be the "field with one reader" smell, and ``Claims`` is a
    permission-bearing object that display data has no business joining.

    It is REQUIRED, not defaulted to ``""``, and that is the point. Its whole job
    is to be the display source the session token cannot provide: that token
    carries iss/aud/sub/jti/iat/exp and no ``email`` (design D4), with ``sub`` =
    ``users.id``. A default would let a resolver that forgets to populate it
    compile and ship, and the symptom would not be an error — it is the UI
    silently greeting a person with their internal UUID, the exact regression
    this field exists to close (measured in dev, 2026-08-28). Required means mypy
    names every construction site that misses it.

    ``display_name`` is the SAME shape and the SAME reason as ``email`` — the
    columns just landed in two different migrations. ``users.display_name`` is
    ``text NOT NULL`` (``20260603_0001:75``) and was already populated for every
    user; what it was missing was a column-level GRANT for ``mobeats_identity``
    (self-service-tekiio-provisioning Phase 1). REQUIRED, not defaulted to
    ``""``, for the identical reason ``email`` is: mypy does not type the test
    doubles that construct this class, so a default would let a resolver that
    forgets to populate it compile and ship, and the symptom would be the UI
    silently falling back to something worse (the email's local part, or the
    internal UUID), not an error.
    """

    user_id: str
    org_id: str
    status: str
    email: str
    display_name: str
    # areas-niveles-proyectos-mvp1: el UNICO eje de autorizacion desde PR2b.
    # PR2a lo agrego de forma aditiva —convivia con `project_ids`/`roles`
    # mientras `role_grants` seguia siendo la autoridad de los 13 endpoints— y
    # 2b.4 retiro el otro. El default vacio es fail-closed a proposito: un
    # resolver que se olvide de poblarlo DENIEGA, no filtra.
    access: AccessProfile = field(default_factory=AccessProfile)


class IdentityResolutionError(Exception):
    """Raised when identity resolution rejects the caller — maps to HTTP 401.

    Covers every D6 rejection path: ``inactive``, subject mismatch on an
    already-``active`` row, and a token whose ``iat`` is older than
    ``tokens_valid_from`` (design §5's per-token revocation).

    "No row for the email" is NO LONGER on that list unconditionally, and the
    change is the point of self-service-tekiio-provisioning: with the feature
    gate configured, that branch PROVISIONS rather than rejects. It is still a
    rejection when the gate is empty (the feature-off default), and it is still
    a rejection on the by-id path, which cannot provision at all. Two rejections
    joined the list instead: a blank ``email`` (nothing to key the lookup on) and
    a provisioning attempt with no ``iat`` (nothing to derive the revocation
    floor from).

    Deliberately a PLAIN exception (not a subclass of the infrastructure-layer
    ``AuthError``): this is a port, and ports MUST NOT import from
    ``infrastructure`` (the same constraint ``api/dependencies/rbac.py``
    documents for ``api/``). ``api/error_handlers.py`` registers its own
    401 mapping for this type, same shape as ``_auth_error_handler``.
    """

    # Machine-readable causes (design D11). These exist so ONE caller —
    # ``POST /auth/session`` — can tell the browser which of the four login
    # messages to show, WITHOUT anybody parsing ``message`` strings. The
    # middleware deliberately ignores them: a caller that merely presents a token
    # has proven nothing, so its handler keeps returning a generic 401.
    CODE_UNKNOWN_USER = "access_check_failed"
    CODE_INACTIVE_ACCOUNT = "inactive_account"
    # S105 suppressed: ruff's heuristic fires on the NAME containing "TOKEN". This is
    # a message-selection key sent to the browser on purpose, the opposite of a secret.
    CODE_INVALID_TOKEN = "invalid_token"  # noqa: S105

    def __init__(self, message: str, *, code: str = CODE_INVALID_TOKEN) -> None:
        super().__init__(message)
        self.message = message
        # Defaults to the most conservative of the three: a rejection whose cause
        # was not classified says "the token is not usable", never "your account is
        # disabled" — inventing the more specific message would be a guess shown to
        # a person as fact.
        self.code = code

    def __str__(self) -> str:
        return self.message


class IdentityResolverPort(abc.ABC):
    """Abstract interface for resolving a verified token identity against Postgres."""

    @abc.abstractmethod
    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        """Resolve ``email`` (verified by the IdP) to a KB identity + permissions.

        Args:
            email: the IdP-verified email from the token payload — the ONLY
                key this looks up by (never ``sub`` — design's D6 table).
            sub: the token's OIDC subject. Compared against ``idp_subject``
                once a row is ``active``; stored on first successful
                ``pending`` activation.
            iat: the token's issued-at timestamp (unix seconds), or ``None``
                if absent. Compared against ``tokens_valid_from``.
            raw: the FULL verified token payload. ``PostgresIdentityAdapter``
                reads this for DISPLAY data on the auto-provisioning path
                ONLY (the Google ``name`` claim, self-service-tekiio-
                provisioning D1) — NEVER for authority. Authorization always
                comes from ``users``/``role_grants``, never from the token;
                only WHETHER a row must already exist changed, not that.

        May PROVISION. When the implementation's self-service gate is configured,
        "no row for ``email``" creates the ``users`` row instead of rejecting
        (self-service-tekiio-provisioning D1-D3). Every OTHER rejection below
        stays a rejection: provisioning is reachable only through the "no row"
        branch, never through one that already found a row.

        The row is created with NO grant and NO subject (areas-niveles-
        proyectos-mvp1, unidad 2a.6). The previous default —an ``org``-scoped
        ``viewer`` grant— expanded dynamically to every collection in the org,
        including ones created later; that stopped being safe the moment
        ``collections.sensitivity`` existed, which is this same change.

        Raises:
            IdentityResolutionError: ``email`` is blank (there is nothing to key
                the lookup on, and the crypto layer does not require the claim —
                ``email_verified`` being truthy does not imply an ``email``
                exists); the row is ``inactive``; the row is ``active`` with a
                DIFFERENT ``idp_subject``; ``iat`` is older than
                ``tokens_valid_from``; ``iat`` is absent on the provisioning
                branch; or there is no row AND the self-service gate is empty,
                which is the feature-off default and the pre-provisioning
                behaviour unchanged.
        """
        ...

    @abc.abstractmethod
    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        """Resolve the KB's OWN user id to an identity + permissions.

        The PER-REQUEST counterpart of ``resolve``. After
        ``google-idp-and-backend-session`` the Bearer on every request is a token
        the BACKEND signed, and it deliberately carries no ``email`` (design D4) —
        it carries ``sub`` = ``users.id``. So resolution splits into two moments
        with different properties: ``resolve`` runs ONCE at login, where the
        IdP-verified email and subject exist; this runs on every request
        afterwards.

        MUST NOT WRITE. ``resolve`` writes on TWO paths — it UPDATEs a ``pending``
        row to ``active``, and (with the self-service gate configured) INSERTs a
        new ``users`` row. Both need an ``idp_subject`` this token does not
        carry, so both belong to the login.
        Keeping the per-request path read-only also removes a write that could
        previously fire on any request from any user.

        A ``user_id`` that is not a well-formed uuid is a REJECTION, decided in
        Python BEFORE any query. That ordering is contractual, not incidental: it
        is what keeps a database failure on this path a 5xx instead of a 401 on
        every authenticated request.

        MUST return the same ``ResolvedIdentity`` shape as ``resolve``, computed by
        the SAME effective-grant logic. Two independent implementations of "what can
        this person see" would be free to diverge, which is the class of defect
        nobody notices until somebody reaches a collection that is not theirs.

        Args:
            user_id: the KB's own ``users.id``, taken from the session token's
                ``sub``.
            iat: the token's issued-at (unix seconds), or ``None`` if absent.
                Compared against ``tokens_valid_from``.

        Raises:
            IdentityResolutionError: no row for ``user_id``, the row is not
                ``active`` (``inactive`` OR ``pending`` — this path cannot
                activate), ``iat`` is older than ``tokens_valid_from``, or ``iat``
                is ``None`` while a ``tokens_valid_from`` floor exists. The last one
                is a REJECTION, not a skipped comparison: treating a missing claim
                as "nothing to check" would make per-person revocation evadable by
                omitting it.
        """
        ...
