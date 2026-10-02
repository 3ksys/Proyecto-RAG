"""PostgresIdentityAdapter — the two-step egg-and-chicken resolver (design §3, §4).

Step (A) reads ``users`` as ``mobeats_identity`` — NO org GUC set, the
``identity_lookup_users`` policy is what allows this ONE narrow read (six
columns, one table). Step (B), once ``org_id`` is known, switches to
``mobeats_app`` WITH the org GUC set, under the ordinary RLS every other
query in this codebase already runs under — grants and collections are read
there, and the pending activation UPDATE happens there too.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError

from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.access_resolution import (
    AreaSensitivityGrant,
    ClassifiedCollection,
    resolve_access,
    resolve_admin_permissions,
    resolve_platform_permissions,
)
from mobeats_kb.domain.value_objects.access import Sensitivity
from mobeats_kb.ports.identity_port import (
    AccessProfile,
    AreaAccess,
    IdentityResolutionError,
    IdentityResolverPort,
    LevelRef,
    ResolvedIdentity,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

logger = logging.getLogger(__name__)

# SQLSTATE 23505, `unique_violation`. The ONLY integrity failure that means "the
# first-login race" — every other one (23503 `foreign_key_violation`, 23514
# `check_violation`, 23502 `not_null_violation`) means the write was WRONG, and
# re-running the existing-user path for those turns a misconfiguration into a
# generic 401 that is byte-identical to the feature being switched off.
_UNIQUE_VIOLATION = "23505"


def _sqlstate(exc: DBAPIError) -> str | None:
    """The Postgres SQLSTATE behind a SQLAlchemy DBAPI error, or ``None``.

    Verified against the installed driver rather than assumed: SQLAlchemy's
    asyncpg dialect copies asyncpg's ``sqlstate`` onto the adapted DBAPI error
    AND mirrors it as ``pgcode``, psycopg2's spelling
    (``dialects/postgresql/asyncpg.py``, ``_handle_exception``). Measured on
    this container image: a foreign-key violation arrives as
    ``IntegrityError`` with ``sqlstate == '23503'`` and a unique violation with
    ``'23505'`` — the same Python class, told apart only by this code.

    Reading BOTH attributes is what keeps the discrimination working if the URL
    ever moves off ``+asyncpg``; returning ``None`` when neither is present is
    deliberate, and every caller MUST treat ``None`` as "not the case I know
    how to recover from". An unrecognised failure that propagates is visible;
    one that is silently recovered is not.
    """
    orig = exc.orig
    code = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return str(code) if code is not None else None


_LOOKUP_SQL = sa.text(
    "SELECT id, org_id, status, idp_subject, tokens_valid_from, display_name "
    "FROM users WHERE email = :email"
)

# Per-request counterpart, keyed by the KB's own id (the session token's `sub`).
# `idp_subject` is deliberately NOT selected: there is nothing to compare it against
# on this path — the session token carries no IdP subject — and selecting a column
# only to ignore it invites a future reader to "use" it.
#
# `email` and `display_name` ARE selected, unlike `idp_subject`, and the difference
# is that both have a reader: `GET /me` is the display source for the greeting and
# the user menu, and the session token carries neither claim (design D4), so this
# query is the only place the per-request path can get them. Both columns are
# inside `mobeats_identity`'s column GRANT — `email` since
# `20260824_0002_..._identity_schema_and_role_grants.py`, `display_name` since
# self-service-tekiio-provisioning's Phase 1 migration.
_LOOKUP_BY_ID_SQL = sa.text(
    "SELECT org_id, status, email, tokens_valid_from, display_name FROM users WHERE id = :id"
)

_SET_ORG_GUC_SQL = sa.text("SELECT set_config('app.current_org_id', :org, true)")

_ACTIVATE_PENDING_SQL = sa.text(
    "UPDATE users SET status = 'active', idp_subject = :sub, activated_at = now() "
    "WHERE id = :id AND status = 'pending' "
    "RETURNING id"
)

_REREAD_STATUS_SQL = sa.text("SELECT status, idp_subject FROM users WHERE id = :id")

# PR2b (2b.4): SALIERON `_GRANTS_SQL` y `_ORG_COLLECTIONS_SQL`.
#
# La primera leia `role_grants`, la tabla que esta unidad dropea. La segunda
# existia solo para EXPANDIR un grant de alcance `org` o `area` al conjunto
# de colecciones, y esa expansion no tiene lugar en el modelo nuevo: un
# grant ya nombra `(area, sensibilidad)` y la coleccion se identifica por esa
# MISMA pareja (`collections_area_sensitivity_uq` la vuelve biyectiva). Son
# dos consultas menos en el camino que TODO request protegido recorre.

# ---------------------------------------------------------------------------
# areas-niveles-proyectos-mvp1 (PR2a) — el modelo de acceso NUEVO.
#
# Convive con las consultas de arriba a proposito: hasta PR2b `role_grants`
# sigue siendo la autoridad de los 13 endpoints con `require()`, asi que
# retirar el eje viejo aca dejaria la autorizacion sin sujeto en el medio de la
# cadena. PR2b borra el viejo; este PR solo agrega el nuevo.
#
# Todas se leen bajo el GUC de org ya seteado (RLS ordinaria, rol
# `mobeats_app`), en la MISMA transaccion que el resto de la resolucion.
# ---------------------------------------------------------------------------

_USER_SUBJECT_SQL = sa.text("SELECT is_admin, level_id FROM users WHERE id = :id")

_LEVEL_REF_SQL = sa.text(
    "SELECT al.area_id, al.level_number, al.alias, a.name AS area_name "
    "FROM area_levels al JOIN areas a ON a.id = al.area_id AND a.org_id = al.org_id "
    "WHERE al.id = :level_id"
)

# El filtro por sujeto va en SQL y no en Python: es un predicado indexado
# (`level_area_access_level_uq` / `level_area_access_admin_uq`), y resolverlo en
# memoria obligaria a traer la matriz entera de la organizacion para descartar
# casi todo. `CAST(:level_id AS uuid) IS NOT NULL` deja la rama de nivel inerte para un
# Admin sin nivel, en vez de compararla contra NULL.
_ACCESS_GRANTS_SQL = sa.text(
    "SELECT area_id, sensitivity FROM level_area_access "
    "WHERE org_id = :org AND ("
    "   (CAST(:level_id AS uuid) IS NOT NULL AND subject_level_id = CAST(:level_id AS uuid)) "
    "OR (:is_admin AND subject_kind = 'admin'))"
)

_PERMISSION_GRANTS_SQL = sa.text(
    "SELECT permission_key, subject_kind FROM platform_permission_grants "
    "WHERE org_id = :org AND ("
    "   (CAST(:level_id AS uuid) IS NOT NULL AND subject_level_id = CAST(:level_id AS uuid)) "
    "OR (:is_admin AND subject_kind = 'admin'))"
)

# `sensitivity IS NOT NULL` es fail-closed, no una optimizacion: una coleccion
# sin clasificar no cae en ninguna de las 3 carpetas, asi que ningun grant puede
# nombrarla y nadie la ve hasta que un Admin la clasifique.
_CLASSIFIED_COLLECTIONS_SQL = sa.text(
    "SELECT id, area_id, sensitivity FROM collections "
    "WHERE org_id = :org AND sensitivity IS NOT NULL AND area_id IS NOT NULL"
)

_AREA_NAMES_SQL = sa.text("SELECT id, name FROM areas WHERE org_id = :org")

# ---------------------------------------------------------------------------
# CERO-ACCESO: tres causas, un solo observable.
#
# `area_access` vacio en `/me` lo producen tres situaciones operativamente
# DISTINTAS, y sin clasificarlas el operador no puede saber cual esta viendo:
#
#   `no_subject_assigned`    — el usuario todavia no tiene Area+Nivel. ESPERABLE
#                              y masivo al principio (UC-R1 asigna el sujeto
#                              DESPUES de crear la fila), asi que se registra a
#                              nivel DEBUG: emitirlo como incidente entrenaria
#                              al operador a ignorar la senal.
#   `org_not_seeded`         — la organizacion no tiene NI UNA fila de grant:
#                              `seed_access_matrix.py` no se corrio tras la
#                              Migracion 2. Nadie tiene acceso, Admins
#                              incluidos. INCIDENTE.
#   `subject_row_invisible`  — no hay fila de `users` bajo el GUC de org, o sea
#                              que la resolucion privilegiada vio la fila y RLS
#                              no. INCIDENTE.
#
# La etiqueta viaja como campo `zero_access_cause` del record, no como subcadena
# del mensaje: un operador filtra por campo, y la prosa la reescribe cualquiera.
# ---------------------------------------------------------------------------

ZERO_ACCESS_CAUSES: tuple[str, ...] = (
    "no_subject_assigned",
    "org_not_seeded",
    "subject_row_invisible",
)

# Solo se consulta cuando el acceso resuelto ES vacio, que es lo que distingue
# `no_subject_assigned` (org sana) de `org_not_seeded` (org sin sembrar). En el
# camino con acceso no se paga nada, y en el camino vacio es un EXISTS sobre el
# indice de org.
_ORG_HAS_ANY_CONTENT_GRANT_SQL = sa.text(
    "SELECT EXISTS (SELECT 1 FROM level_area_access WHERE org_id = :org) AS present"
)

# ---------------------------------------------------------------------------
# CORPUS INALCANZABLE: la CUARTA causa, y vive en OTRO campo a proposito.
#
# Las tres de arriba comparten un estado: `area_access == []`. Esta no. Aca el
# sujeto tiene Area+Nivel y grants —`/me` devuelve accesos, el gate del
# frontend lo deja entrar, la UI se ve sana— y el conjunto de colecciones
# autorizadas es VACIO igual. `resolve_access` construye los dos conjuntos por
# caminos INDEPENDIENTES (`area_sensitivities` de los grants;
# `collection_ids` de la interseccion con las colecciones CLASIFICADAS), asi
# que "grants no vacios + cero colecciones" es alcanzable, y su docstring lo
# declara estado legal de primera clase. Observable: `POST /query` responde 200
# con 0 chunks y `GET /collections` devuelve []. Cero logs, cero movimiento en la
# tasa de error, y todo el corpus previo desaparecido.
#
#   `org_has_no_classified_collections`
#       — la organizacion no tiene NI UNA coleccion con `(area_id, sensitivity)`.
#         Es lo que deja la Migracion 2 sobre un entorno que ya tenia
#         colecciones y fuentes: la columna nace NULL y sin backfill. NADIE
#         recupera nada, Admins incluidos. INCIDENTE.
#   `granted_areas_have_no_classified_collections`
#       — la organizacion SI tiene carpetas clasificadas; las areas de ESTE
#         sujeto no. Es el Miembro que `general-query-scope
#         §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error` declara
#         de primera clase: configuracion LEGAL, no error. DEBUG.
#
# POR QUE NO ES UNA CUARTA ENTRADA DE `ZERO_ACCESS_CAUSES`
# ---------------------------------------------------------
# Dos razones independientes:
#
# 1. Semantica. El requirement `level-access-grants
#    §el-estado-cero-acceso-distingue-sus-tres-causas-en-los-logs` gobierna "un
#    acceso resuelto VACIO", o sea `area_sensitivities == {}`. Este estado tiene
#    `area_sensitivities` NO vacio: esta FUERA de su dominio. Y el triage es
#    opuesto — alla la accion es sobre la identidad (asignar un Nivel, correr la
#    semilla), aca es sobre el contenido (clasificar colecciones).
# 2. Contrato. Ese mismo requirement exige EXACTAMENTE tres etiquetas y su
#    escenario "las tres etiquetas son distintas" lo verifica. Agregar la cuarta
#    ahi lo falsifica.
#
# Un operador filtra por campo: `zero_access_cause` responde "por que esta
# persona no tiene identidad" y `empty_corpus_cause` responde "por que esta
# persona, que SI tiene identidad, no alcanza contenido". Colapsarlos es
# exactamente el silencio que la clasificacion de arriba existe para romper.
# ---------------------------------------------------------------------------

EMPTY_CORPUS_CAUSES: tuple[str, ...] = (
    "org_has_no_classified_collections",
    "granted_areas_have_no_classified_collections",
)

# El WHERE es el de `_CLASSIFIED_COLLECTIONS_SQL`, palabra por palabra. Si los
# dos divergen, esta consulta responde "la org tiene carpetas" sobre filas que
# el resolver descarta, y el incidente se degrada a la rama silenciosa — el
# mismo modo de falla que se esta cerrando, reintroducido por una copia.
_ORG_HAS_ANY_CLASSIFIED_COLLECTION_SQL = sa.text(
    "SELECT EXISTS ("
    "SELECT 1 FROM collections "
    "WHERE org_id = :org AND sensitivity IS NOT NULL AND area_id IS NOT NULL"
    ") AS present"
)

# El COMPLEMENTO exacto del anterior: lo que el resolver descarta. El numero no
# es decorativo — es el tamano del corpus que dejo de existir para todo el
# mundo, y es lo que convierte "algo esta mal" en "hay 47 colecciones que
# clasificar".
_UNCLASSIFIED_COLLECTIONS_COUNT_SQL = sa.text(
    "SELECT count(*) FROM collections "
    "WHERE org_id = :org AND (sensitivity IS NULL OR area_id IS NULL)"
)

# Self-service auto-provisioning (design D1-D3). `status='active'` directly, never
# `pending`: the subject was already verified by the crypto layer BEFORE this row
# exists, so `pending` — which encodes "invited, not yet proven" — does not apply.
# `tokens_valid_from=to_timestamp(:iat)`, NEVER the column's `DEFAULT now()` (D2):
# deriving the floor from the token's own `iat` removes the dependency on the
# database clock and the app process clock agreeing, which nothing can guarantee.
_INSERT_PROVISIONED_USER_SQL = sa.text(
    "INSERT INTO users "
    "(id, org_id, email, display_name, status, idp_subject, activated_at, tokens_valid_from) "
    "VALUES (:id, :org, :email, :display_name, 'active', :sub, now(), to_timestamp(:iat))"
)

# EL GRANT POR DEFAULT SE RETIRA — areas-niveles-proyectos-mvp1, unidad 2a.6.
#
# Aca vivia `_INSERT_SELF_SERVICE_GRANT_SQL`, que escribia
# `scope_type='org'`, `role='viewer'`. Ese grant expande DINAMICAMENTE a toda
# coleccion del org (`_ORG_COLLECTIONS_SQL` no tiene fecha de corte), o sea que
# alcanzaba tambien a las colecciones creadas DESPUES del aprovisionamiento.
#
# El spec declaraba explicitamente que el default era seguro "SOLO hasta que
# exista contenido restringido (...) El disparador es la PRIMERA ingesta
# restringida, no una fecha". Este cambio ES ese disparador: la Migracion 2
# introduce `collections.sensitivity`. Si el default sobreviviera junto al eje
# de sensibilidad, cada cuenta de Google Workspace del dominio permitido leeria
# `Confidencial` desde su primer request.
#
# El invariante queda satisfecho POR ELIMINACION DE SU CAUSA, no por
# implementar el modelo: ya no hay un default que expanda. Un usuario recien
# aprovisionado consulta en modo General sobre un conjunto vacio y recibe 0
# chunks sin error. La friccion es deliberada — alguien tiene que asignarle
# Area y Nivel (UC-R1), no un efecto de loguearse. Esa asignacion (`PATCH`) NO se
# audita: `mobeats_kb.audit` cubre solo el cambio de TIPO de sujeto (D8).
#
# `granted_via='self_service'` NO desaparece del esquema: sigue siendo la unica
# forma de distinguir el origen de los grants que un Admin le asigne despues,
# sin depender de la coincidencia implicita `granted_by IS NULL` que el
# bootstrap CLI tambien produce por otra razon.
#
# El comentario se conserva en vez de borrar la constante en silencio: sin el,
# un lector futuro no encuentra rastro del default y lo reintroduce como "falta
# el grant inicial".


class PostgresIdentityAdapter(IdentityResolverPort):
    """Resolve a caller to a KB identity + effective permissions, from Postgres.

    TWO entry points, for two moments with different properties:

    - ``resolve(email=...)`` runs ONCE per login, where the IdP-verified email and
      subject exist. It is the only one that may WRITE (activating a ``pending``
      row).
    - ``resolve_by_user_id(...)`` runs on EVERY subsequent request, keyed by the
      session token's ``sub``. Read-only.

    Both compute permissions through ``_effective_permissions``, deliberately the
    single implementation: two copies of "what can this person see" are free to
    drift, and the symptom of that drift is somebody reaching a collection that is
    not theirs.
    """

    def __init__(
        self,
        identity_sessionmaker: async_sessionmaker[AsyncSession],
        app_sessionmaker: async_sessionmaker[AsyncSession],
    ) -> None:
        self._identity_sessionmaker = identity_sessionmaker
        self._app_sessionmaker = app_sessionmaker

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, object] | None = None
    ) -> ResolvedIdentity:
        """Resolve an existing user, or auto-provision one (design D1).

        Dispatcher (self-service-tekiio-provisioning D1): the entire
        pre-existing behaviour moved VERBATIM into ``_resolve_existing`` below —
        this method's own jobs are refusing an email it cannot key on, and
        deciding what happens on ``CODE_UNKNOWN_USER``. Any OTHER rejection
        (`inactive`, subject mismatch, stale/missing `iat`) re-raises unchanged;
        provisioning is reachable ONLY through the "no row for this email"
        branch, never through a rejection that already found a row.
        """
        # A BLANK email is a refusal, and the premise is verified rather than
        # defensive: `oidc_adapter._REQUIRED_STANDARD_CLAIMS` is
        # ("exp", "iss", "aud", "sub") — `email` is NOT required at the crypto
        # layer — and `_require_email_verified` only checks that
        # `email_verified` is TRUTHY, never that there is an email for it to
        # vouch for. `auth.py` then does `str(claims.raw.get("email", ""))`, so
        # an absent claim arrives here as "".
        #
        # Without this, `_provision`'s only validation was `iat is None`:
        # `display_name` fell back to `email.split("@", 1)[0]` = "", and
        # `users.email NOT NULL UNIQUE` / `display_name NOT NULL` are both
        # satisfied by '', so a PERMANENT account was created under the empty
        # email. The second order is what makes it unrecoverable: a second such
        # login collides on the '' unique index, the race recovery finds that
        # row `active` with a DIFFERENT `idp_subject`, and that person is 401
        # forever with no lever to fix it.
        #
        # IN `resolve()`, NOT IN `_provision`, for two reasons. It has to cover
        # the LOOKUP by '' as well as the INSERT — once such a row exists (from
        # this bug or any other source) `_resolve_existing` would happily match
        # it. And this is the port method, the ONE boundary every caller
        # crosses; `_provision` is one of two branches underneath it.
        #
        # The default `CODE_INVALID_TOKEN` is the correct code and is left
        # implicit for that reason: the token IS unusable. `access_check_failed`
        # would send an operator looking for a missing `users` row that was
        # never the problem.
        if not email.strip():
            raise IdentityResolutionError(
                "token carries no email claim: identity resolution keys on email, and "
                "'email_verified' alone does not supply one"
            )

        try:
            return await self._resolve_existing(email=email, sub=sub, iat=iat)
        except IdentityResolutionError as exc:
            if exc.code != IdentityResolutionError.CODE_UNKNOWN_USER:
                raise
            # Feature gate (D1): empty `self_service_org_id` means "off", and a
            # bare `raise` here re-raises the SAME exception instance `exc` —
            # byte-identical to today's rejection, not a new one that happens
            # to carry the same message.
            if not get_settings().self_service_org_id.strip():
                raise
            return await self._provision(email=email, sub=sub, iat=iat, raw=raw)

    async def _resolve_existing(self, *, email: str, sub: str, iat: int | None) -> ResolvedIdentity:
        """The pre-provisioning `resolve()` body, extracted verbatim (design D1).

        Every existing caller of `resolve()` that ends up here behaves EXACTLY
        as before this change — this extraction is a pure refactor, not a
        behaviour change, which is what lets `resolve()`'s dispatcher reuse
        these guards instead of reimplementing them for the race-recovery path
        (`_provision`'s `IntegrityError` handler calls back into this same
        method).
        """
        user_id, org_id, status, idp_subject, tokens_valid_from, display_name = await self._lookup(
            email
        )

        if status == "inactive":
            raise IdentityResolutionError(
                "user is inactive", code=IdentityResolutionError.CODE_INACTIVE_ACCOUNT
            )
        # POSITIVE match required, symmetric with the sibling guard in
        # `_activate_pending` below (RISK-001). The earlier
        # `idp_subject is not None and idp_subject != sub` form short-circuited on
        # a NULL `idp_subject`, so an `active` row with no subject recorded
        # resolved for ANY token subject — fail-OPEN. `users` now also carries
        # `users_active_requires_idp_subject`, which makes that row unstorable;
        # this branch is the code half of the two-layer defence, kept because the
        # code layer is the one a future writer forgets.
        if status == "active" and idp_subject != sub:
            raise IdentityResolutionError("subject does not match the activated user")
        if tokens_valid_from is not None:
            # FAIL-CLOSED on a missing `iat`. SECOND layer, not the only one:
            # `oidc_adapter.py` sets `require_iat: True` (:190), so a token with
            # no `iat` is already rejected at the crypto layer and this branch is
            # unreachable through the production verifier today.
            #
            # IT STAYS ANYWAY, and the reason is not symmetry. `tokens_valid_from`
            # is `NOT NULL DEFAULT now()`, so a revocation floor ALWAYS exists for
            # every person; `iat` is the only thing to compare it against. If this
            # branch were dropped, relaxing that one decode option — a plausible
            # change, since `require_iat` is not universal across IdPs — would
            # silently turn per-person revocation into a no-op for any token that
            # simply omits the claim. Revocation would stop working with no error
            # anywhere. This layer is what makes that a rejection instead.
            #
            # (Corrected 2026-08-25, READ-001: this comment used to justify itself
            # by saying `oidc_adapter.py` sets `require_iat: False` and that
            # "Cognito always emits iat" — the first is the opposite of what that
            # file does, the second names an IdP this change is migrating AWAY
            # from. It was the sole written rationale for the raise below, so a
            # reader who checked the named file would find the premise gone and
            # conclude the guard was vestigial.)
            self._require_iat_after_revocation_floor(iat, tokens_valid_from)

        async with self._app_sessionmaker() as session, session.begin():
            connection = await session.connection()
            await connection.execute(_SET_ORG_GUC_SQL, {"org": org_id})

            if status == "pending":
                status = await self._activate_pending(connection, user_id, sub)

            access = await self._access_profile(connection, user_id, org_id)

        return ResolvedIdentity(
            user_id=user_id,
            org_id=org_id,
            status=status,
            # The IdP-verified email this resolution keyed on — the same value the
            # `users` row holds, since the lookup found the row BY it.
            email=email,
            # From the ROW, not from the token: for an EXISTING user this MUST NOT
            # come from the Google `name` claim (design D1/D8) — otherwise an
            # admin-set display name would be silently overwritten on every login.
            # Only `_provision` below writes this column from the token.
            display_name=display_name,
            access=access,
        )

    async def _provision(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, object] | None
    ) -> ResolvedIdentity:
        """Auto-provision a Workspace subject with no existing row (design D1-D3).

        El grant por default se RETIRO en la unidad 2a.6 de
        areas-niveles-proyectos-mvp1: la fila de `users` se crea sin ningun
        acceso y sin sujeto asignado. Ver el bloque de comentario que reemplazo
        a `_INSERT_SELF_SERVICE_GRANT_SQL` para la razon completa.

        Reached ONLY from `resolve()`'s dispatcher, ONLY after `_resolve_existing`
        raised `CODE_UNKNOWN_USER` with the self-service feature gate on. There is
        no other entry point: `resolve_by_user_id` MUST NOT provision (spec
        `resolucion-de-identidad-por-id-de-usuario`, MODIFIED) — a session token's
        `sub` proves nothing about a user that does not yet exist, unlike the
        Google `sub` this method receives, which was verified moments earlier by
        the crypto layer that calls `resolve()`.

        `iat is None` is a REFUSAL, not a fall-through to the column's
        `DEFAULT now()` (design D2, spec
        `el-piso-de-revocacion-de-un-usuario-nuevo-sale-del-token`): without an
        `iat` there is nothing to derive `tokens_valid_from` from, and accepting
        one would leave the new user's revocation floor set by the DATABASE's
        clock instead of the token's own — precisely the two-clocks dependency
        this design decision removes.
        """
        if iat is None:
            raise IdentityResolutionError(
                "cannot provision without iat: no token issued-at to derive tokens_valid_from from"
            )

        org_id = get_settings().self_service_org_id.strip()
        # Google `name` claim if present, else the email's local part — same
        # fallback `POST /users` already uses (`users.py:198`). `users.display_name`
        # is `text NOT NULL`, so a value is mandatory, never `None`.
        display_name = str((raw or {}).get("name", "")).strip() or email.split("@", 1)[0]
        user_id = str(uuid.uuid4())

        try:
            async with self._app_sessionmaker() as session, session.begin():
                connection = await session.connection()
                await connection.execute(_SET_ORG_GUC_SQL, {"org": org_id})
                await connection.execute(
                    _INSERT_PROVISIONED_USER_SQL,
                    {
                        "id": user_id,
                        "org": org_id,
                        "email": email,
                        "display_name": display_name,
                        "sub": sub,
                        "iat": iat,
                    },
                )
                # NINGUN grant por default (unidad 2a.6 — ver el bloque que
                # reemplazo a `_INSERT_SELF_SERVICE_GRANT_SQL` arriba). La fila
                # de `users` entra SIN sujeto: `is_admin` toma su DEFAULT
                # `false` y `level_id`/`subarea_id` quedan NULL, que es un
                # estado valido gracias a `users_subject_shape`.
                #
                # SAME transaction as the INSERT above (spec's own MUST): a
                # second transaction here would be a second implementation of
                # "what can this person see", the exact divergence
                # `_effective_permissions` exists to prevent.
                access = await self._access_profile(connection, user_id, org_id)
        except IntegrityError as exc:
            # ONLY a UNIQUE violation is the race. This used to catch every
            # `IntegrityError`, and the cost was concrete rather than
            # hypothetical: a `SELF_SERVICE_ORG_ID` that parses as a UUID but
            # names no `orgs` row violates `users.org_id`'s FK (23503) on this
            # very INSERT, the handler swallowed it, `_resolve_existing` found
            # no row, and the caller got `access_check_failed` — byte-identical
            # to the feature being OFF. `settings.py`'s boot validator
            # deliberately does NOT check that the org exists, on the stated
            # grounds that a bad value "would fail the provisioning INSERT at
            # the FIRST self-service login"; this handler was erasing exactly
            # that signal.
            if _sqlstate(exc) != _UNIQUE_VIOLATION:
                # LOGGED, not just re-raised. An unmapped error on an auth path
                # leaves through Starlette's outermost `ServerErrorMiddleware`,
                # ABOVE the CORS middleware, so the browser reports an opaque
                # "CORS error" (see `_activate_pending`'s docstring). The log
                # line is the only place the real cause is named.
                logger.exception(
                    "self-service provisioning INSERT failed with a NON-unique integrity "
                    "error (SQLSTATE %s). This is NOT the first-login race: check that "
                    "SELF_SERVICE_ORG_ID (%s) names an existing row in `orgs`.",
                    _sqlstate(exc),
                    org_id,
                )
                raise
            # The race, on EITHER of two unique indexes (`users.email`,
            # `users.idp_subject` — spec's "la carrera de primer login, en los
            # DOS índices únicos"). WHICH one fired is not deterministic
            # (Postgres constraint evaluation order), so recovery MUST NOT
            # branch on it: re-run the SAME existing-user path `resolve()`
            # would have taken, ONE attempt, no loop. The winner of the race is
            # not necessarily another self-service login — it can be an admin's
            # concurrent `POST /users`, which leaves a `pending` row that
            # `_resolve_existing` activates, not a second provisioning attempt.
            #
            # Logged at INFO because it is EXPECTED and self-healing, but it is
            # also the only trace that two logins collided — and the recovery
            # can itself end in a rejection (an `inactive` winner), which would
            # otherwise look like a first login that inexplicably failed.
            logger.info(
                "self-service provisioning lost the first-login race (SQLSTATE %s); "
                "re-running the existing-user path",
                _sqlstate(exc),
            )
            return await self._resolve_existing(email=email, sub=sub, iat=iat)

        return ResolvedIdentity(
            user_id=user_id,
            org_id=org_id,
            status="active",
            email=email,
            display_name=display_name,
            access=access,
        )

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        """Per-request resolution by the KB's own user id. See the port for the contract.

        READ-ONLY, deliberately. The `pending` -> `active` activation that `resolve`
        performs is absent here, and a `pending` row is a REJECTION: activating would
        need an `idp_subject` that the session token does not carry, so it belongs to
        the login. That also means this path — which runs on every request of every
        user — cannot fail on a write.
        """
        org_id, status, email, tokens_valid_from, display_name = await self._lookup_by_id(user_id)

        # Only `active` passes. `pending` is rejected rather than activated (see the
        # docstring), so the condition is deliberately NOT the mirror image of
        # `resolve`'s `status == "inactive"` check — that one has a third state to
        # fall through to, this one does not.
        if status != "active":
            raise IdentityResolutionError(
                f"user is {status!r}, not active",
                code=IdentityResolutionError.CODE_INACTIVE_ACCOUNT,
            )

        if tokens_valid_from is not None:
            # Same fail-closed reasoning as `resolve`: `tokens_valid_from` is NOT NULL
            # DEFAULT now(), so a revocation floor always exists and `iat` is the only
            # thing to compare it against. Treating a missing `iat` as "nothing to
            # check" would turn per-person revocation into something a caller evades
            # by omitting a claim.
            self._require_iat_after_revocation_floor(iat, tokens_valid_from)

        async with self._app_sessionmaker() as session, session.begin():
            connection = await session.connection()
            # The GUC is transaction-local (`set_config(..., true)`), so this needs a
            # transaction even though nothing is written.
            await connection.execute(_SET_ORG_GUC_SQL, {"org": org_id})
            access = await self._access_profile(connection, user_id, org_id)

        return ResolvedIdentity(
            user_id=user_id,
            org_id=org_id,
            status=status,
            # From the `users` row, NOT from the token: the session token carries no
            # `email` at all (design D4). This is the only source on this path.
            email=email,
            # Same source, same reason as `email` just above.
            display_name=display_name,
            access=access,
        )

    @staticmethod
    def _require_iat_after_revocation_floor(iat: int | None, tokens_valid_from: datetime) -> None:
        """Reject a token issued before the revocation floor. ONE implementation.

        RDBL-004 from the 4R: this was copy-pasted into both `resolve` and
        `resolve_by_user_id`, TEXTUALLY IDENTICAL, while the grants logic 70 lines away had
        been extracted precisely because the spec forbids two paths that can diverge. The
        duplication had already cost something concrete rather than hypothetical: a
        mutation-testing script mutated the copy in the EMAIL path while running only the
        by-id tests, and reported a false "survived" on a guard it never touched.

        FAIL-CLOSED on a missing `iat`, and that is the load-bearing part.
        `tokens_valid_from` is `NOT NULL DEFAULT now()`, so a revocation floor ALWAYS exists
        for every person, and `iat` is the only thing to compare it against. If a missing
        `iat` were treated as "nothing to check", per-person revocation would become
        something a caller evades by omitting a claim.

        A second layer, not the only one: `oidc_adapter.py` sets `require_iat: True` and the
        session token adapter requires `iat` too, so a token with none is already rejected
        at the crypto layer. It stays because relaxing that one decode option — plausible,
        since `require_iat` is not universal across IdPs — would otherwise silently turn
        revocation into a no-op with no error anywhere.
        """
        if iat is None:
            raise IdentityResolutionError("token has no iat to check against tokens_valid_from")
        if iat < int(tokens_valid_from.timestamp()):
            raise IdentityResolutionError("token issued before tokens_valid_from")

    async def _access_profile(
        self, connection: AsyncConnection, user_id: str, org_id: str
    ) -> AccessProfile:
        """El perfil de acceso del modelo MVP1: sujeto, areas, permisos, colecciones.

        Cinco lecturas cortas y UNA resolucion. Las cinco caben en la
        transaccion que el llamador ya abrio, asi que no agregan un round trip
        de conexion; y la resolucion es la funcion PURA de
        ``access_resolution``, la misma que alimenta el filtro del retrieval.
        Una funcion, dos consumidores: es lo que impide que ``/me`` muestre una
        sensibilidad que la consulta no aplica.
        """
        subject = (await connection.execute(_USER_SUBJECT_SQL, {"id": user_id})).first()
        if subject is None:
            # RLS ya filtro por org, asi que "no hay fila" aca significa que el
            # usuario no pertenece a la org resuelta. Perfil vacio = sin
            # acceso, que es la direccion segura, y se conserva.
            #
            # Lo que NO se conserva es el silencio. La resolucion de identidad ya
            # encontro la fila con el rol privilegiado; llegar aca y no verla
            # significa que la fila y el GUC discrepan. Devuelto mudo, este
            # incidente era indistinguible del usuario nuevo que todavia no tiene
            # Nivel — el mismo `area_access: []` para dos causas que piden
            # acciones opuestas.
            logger.error(
                "zero-access (%s): no `users` row visible for user_id=%s under "
                "org_id=%s. The privileged resolution found the row and RLS did "
                "not, so the access profile is EMPTY for a reason that is NOT "
                "'this person has no Area+Level yet'.",
                "subject_row_invisible",
                user_id,
                org_id,
                extra={"zero_access_cause": "subject_row_invisible"},
            )
            return AccessProfile()

        is_admin = bool(subject.is_admin)
        level_id = str(subject.level_id) if subject.level_id is not None else None

        level: LevelRef | None = None
        if level_id is not None:
            level_row = (await connection.execute(_LEVEL_REF_SQL, {"level_id": level_id})).first()
            if level_row is not None:
                level = LevelRef(
                    area_id=str(level_row.area_id),
                    area_name=str(level_row.area_name),
                    level_number=int(level_row.level_number),
                    alias=None if level_row.alias is None else str(level_row.alias),
                )

        subject_params = {"org": org_id, "level_id": level_id, "is_admin": is_admin}
        grant_rows = (await connection.execute(_ACCESS_GRANTS_SQL, subject_params)).fetchall()
        permission_rows = (
            await connection.execute(_PERMISSION_GRANTS_SQL, subject_params)
        ).fetchall()
        collection_rows = (
            await connection.execute(_CLASSIFIED_COLLECTIONS_SQL, {"org": org_id})
        ).fetchall()
        area_names = {
            str(row.id): str(row.name)
            for row in (await connection.execute(_AREA_NAMES_SQL, {"org": org_id})).fetchall()
        }

        resolved = resolve_access(
            grants=tuple(
                AreaSensitivityGrant(
                    area_id=str(row.area_id), sensitivity=Sensitivity(row.sensitivity)
                )
                for row in grant_rows
            ),
            collections=tuple(
                ClassifiedCollection(
                    collection_id=str(row.id),
                    area_id=str(row.area_id),
                    sensitivity=Sensitivity(row.sensitivity),
                )
                for row in collection_rows
            ),
        )

        # `permission_key` se separa por SUJETO, no solo por catalogo: una fila
        # de Nivel no aporta un permiso de administracion aunque alguien la
        # escriba a mano en la base (§6.4 lo declara escalada de privilegios), y
        # una fila de Admin no aporta permisos de plataforma.
        level_keys = tuple(r.permission_key for r in permission_rows if r.subject_kind == "level")
        admin_keys = tuple(r.permission_key for r in permission_rows if r.subject_kind == "admin")

        # `elif`, y NO dos `if`. Sin grants, `collection_ids` sale vacio POR
        # CONSTRUCCION, asi que con dos ramas independientes todo usuario de
        # cero-acceso emitiria ademas un incidente de corpus inalcanzable: dos
        # senales para un solo estado, y la segunda nombrando una causa que no
        # es la suya. Las dos familias son excluyentes y esto es lo que lo hace
        # cierto en el codigo en vez de por coincidencia.
        if not resolved.area_sensitivities:
            await self._report_zero_access(connection, user_id=user_id, org_id=org_id)
        elif not resolved.collection_ids:
            await self._report_empty_corpus(connection, user_id=user_id, org_id=org_id)

        return AccessProfile(
            is_admin=is_admin,
            level=level,
            area_access=tuple(
                AreaAccess(
                    area_id=area_id,
                    area_name=area_names.get(area_id, ""),
                    # Ordenadas por el orden del ENUM, no por el de la base: un
                    # payload cuyo orden depende del plan de consulta convierte
                    # una asercion de igualdad en una loteria.
                    sensitivities=tuple(
                        member.value for member in Sensitivity if member in sensitivities
                    ),
                    # PR6-C: `True` solo para el area del Nivel del sujeto, nunca
                    # para un acceso cruzado. El Admin no tiene `level`, asi que
                    # esta comparacion es `False` para el en todos los elementos
                    # por construccion, sin una rama `if is_admin` separada.
                    is_own_area=level is not None and area_id == level.area_id,
                )
                for area_id, sensitivities in sorted(resolved.area_sensitivities.items())
            ),
            platform_permissions=resolve_platform_permissions(granted_keys=level_keys),
            admin_permissions=resolve_admin_permissions(granted_keys=admin_keys, is_admin=is_admin),
            collection_ids=resolved.collection_ids,
            # LOS DOS SALEN DEL MISMO `resolved`, y ese es el punto. Armar el
            # mapa por area aca —con una segunda consulta, o particionando
            # `collection_ids` contra otra lectura de `collections`— seria la
            # segunda fuente de la misma verdad que `resolve_access` existe
            # para impedir: `/me` podria mostrar una sensibilidad que el filtro
            # de una consulta por area no aplica.
            area_collection_ids=resolved.area_collection_ids,
            # Mismo `resolved`, misma razon: la re-autorizacion de una entrada de
            # carpetas explicitas lee ESTE mapa (consulta-multi-area-coleccion D4).
            folder_collection_ids=resolved.folder_collection_ids,
        )

    @staticmethod
    async def _report_zero_access(
        connection: AsyncConnection, *, user_id: str, org_id: str
    ) -> None:
        """Clasificar y registrar un acceso resuelto VACIO. Nunca lanza.

        Se llama SOLO cuando el acceso resuelto es vacio, asi que el EXISTS no
        entra en el camino de un usuario con acceso.

        La distincion es la unica razon de este metodo: sin ella, una
        organizacion a la que nadie le corrio la semilla se ve exactamente igual
        que doscientas cuentas nuevas esperando que un Admin les asigne un
        Nivel, y el operador diagnostica una por una en vez de correr un script.

        El caso esperable va a DEBUG a proposito: es masivo al principio, y
        emitirlo al nivel de un incidente entrena a ignorar la senal — que es
        como se pierde la unica que importa.
        """
        org_is_seeded = bool(
            (await connection.execute(_ORG_HAS_ANY_CONTENT_GRANT_SQL, {"org": org_id})).scalar_one()
        )

        if not org_is_seeded:
            logger.error(
                "zero-access (%s): org_id=%s has NO rows in `level_area_access` at "
                "all, so EVERY user of this organisation resolves with no access, "
                "Admins included. `scripts/seed_access_matrix.py` was most likely "
                "never run after the MVP1 access-model migration. Symptom on each "
                "account (user_id=%s here) is identical to a user awaiting an "
                "Area+Level assignment, which is why this line exists.",
                "org_not_seeded",
                org_id,
                user_id,
                extra={"zero_access_cause": "org_not_seeded"},
            )
            return

        logger.debug(
            "zero-access (%s): user_id=%s in org_id=%s resolved no area access. The "
            "organisation IS seeded, so this is the EXPECTED state of a user who "
            "has no Area+Level subject yet — an Admin has to assign one.",
            "no_subject_assigned",
            user_id,
            org_id,
            extra={"zero_access_cause": "no_subject_assigned"},
        )

    @staticmethod
    async def _report_empty_corpus(
        connection: AsyncConnection, *, user_id: str, org_id: str
    ) -> None:
        """Clasificar y registrar un sujeto CON accesos y SIN corpus. Nunca lanza.

        Se llama SOLO cuando los grants no son vacios y el conjunto de
        colecciones SI, asi que el EXISTS no entra en el camino de un usuario
        que recupera algo.

        Es la unica senal de este estado que existe. `/me` devuelve accesos, el
        gate del frontend deja entrar, `POST /query` responde 200, el span dice
        `rag.chunks_retrieved=0` — que es tambien lo que dice una pregunta sin
        respuesta— y la tasa de error no se mueve. Sin esta linea, "el corpus
        entero es invisible" y "no encontre nada sobre eso" son el MISMO
        observable.

        LA RAMA ESPERABLE VA A DEBUG, y no es un detalle de volumen: el conjunto
        vacio es una configuracion LEGAL (`general-query-scope
        §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error` declara de
        primera clase al Miembro cuyo Nivel no tiene ninguna carpeta
        habilitada). Registrarla como incidente convertiria en alarma un estado
        que el producto declara valido, y entrenaria al operador a ignorar la
        etiqueta — que es como se pierde la unica que importa.
        """
        org_has_classified_collections = bool(
            (
                await connection.execute(_ORG_HAS_ANY_CLASSIFIED_COLLECTION_SQL, {"org": org_id})
            ).scalar_one()
        )

        if org_has_classified_collections:
            logger.debug(
                "empty-corpus (%s): user_id=%s in org_id=%s has content grants but NO "
                "classified collection falls inside them. The organisation DOES have "
                "classified collections elsewhere, so this is the EXPECTED state of a "
                "Member whose Level has no enabled folder in the areas it was granted.",
                "granted_areas_have_no_classified_collections",
                user_id,
                org_id,
                extra={"empty_corpus_cause": "granted_areas_have_no_classified_collections"},
            )
            return

        unclassified = int(
            (
                await connection.execute(_UNCLASSIFIED_COLLECTIONS_COUNT_SQL, {"org": org_id})
            ).scalar_one()
        )
        logger.error(
            "empty-corpus (%s): org_id=%s has content grants but NOT ONE collection with "
            "both `area_id` and `sensitivity` set, so EVERY subject of this organisation "
            "retrieves 0 chunks while `/me` reports a healthy access profile (user_id=%s "
            "here). %d unclassified collections are invisible to everyone, Admins "
            "included. `collections.sensitivity` is added NULL and never backfilled, and "
            "no endpoint writes it: run `scripts/classify_collection.py --report` to list "
            "them and then classify each one.",
            "org_has_no_classified_collections",
            org_id,
            user_id,
            unclassified,
            extra={"empty_corpus_cause": "org_has_no_classified_collections"},
        )

    async def _lookup(self, email: str) -> tuple[str, str, str, str | None, datetime | None, str]:
        """Step (A): read the row as ``mobeats_identity``, no GUC set."""
        async with self._identity_sessionmaker() as session:
            row = (await session.execute(_LOOKUP_SQL, {"email": email})).first()
        if row is None:
            raise IdentityResolutionError(
                "no user for this email", code=IdentityResolutionError.CODE_UNKNOWN_USER
            )
        return (
            str(row.id),
            str(row.org_id),
            str(row.status),
            row.idp_subject,
            row.tokens_valid_from,
            str(row.display_name),
        )

    async def _lookup_by_id(self, user_id: str) -> tuple[str, str, str, datetime | None, str]:
        """Per-request read as ``mobeats_identity``, no GUC set — mirrors ``_lookup``.

        A malformed id is a rejection, not a 500, and the parse happens HERE, in
        Python, BEFORE the query. That ordering is the whole point.

        This used to wrap the session in ``except DBAPIError`` and re-raise
        ``IdentityResolutionError("user id is not a valid identifier")``.
        ``OperationalError``, ``InterfaceError`` and ``ProgrammingError`` are all
        ``DBAPIError`` subclasses, so — measured against this driver, not assumed —
        a statement timeout (57014), a connection terminated mid-statement (08003,
        a failover) and an insufficient privilege all took that branch. On a path
        that runs on EVERY authenticated request, that turned a degraded database
        into a mass 401: the frontend clears the session on a 401, so the whole
        user base is logged out, while the 5xx rate an alert keys on stays flat and
        the only log line names a malformed identifier — pointing the responder at
        the token instead of the database.

        (Only a STATEMENT failure reached that handler. A connect failure —
        refused, bad password, unknown database — surfaces as the raw asyncpg
        exception, which SQLAlchemy never wraps as a ``DBAPIError``, so it already
        propagated. The silent class was the degraded one, which is the harder one
        to diagnose.)

        Parsing first removes the ambiguity instead of trying to classify it after
        the fact: a malformed ``sub`` never reaches the database, and a database
        failure has nothing to be confused with. The NORMALISED uuid is what goes
        to the query — ``uuid.UUID`` accepts spellings Postgres does not (braces,
        the ``urn:uuid:`` prefix), and passing the raw string through would send
        one of those straight back into the cast error this guard exists to
        prevent.
        """
        try:
            normalised_id = str(uuid.UUID(user_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise IdentityResolutionError("user id is not a valid identifier") from exc

        async with self._identity_sessionmaker() as session:
            row = (await session.execute(_LOOKUP_BY_ID_SQL, {"id": normalised_id})).first()
        if row is None:
            raise IdentityResolutionError(
                "no user for this id", code=IdentityResolutionError.CODE_UNKNOWN_USER
            )
        return (
            str(row.org_id),
            str(row.status),
            str(row.email),
            row.tokens_valid_from,
            str(row.display_name),
        )

    async def _activate_pending(self, connection: AsyncConnection, user_id: str, sub: str) -> str:
        """Conditional activation (R2): idempotent under concurrency.

        ``UPDATE ... WHERE status = 'pending' RETURNING id`` is the ONLY write.
        If it affects zero rows, another concurrent request won the race — this
        one MUST re-read rather than assume failure (identity-provisioning
        §activacion-idempotente-de-usuario-pending-bajo-concurrencia).

        A UNIQUE VIOLATION HERE IS A REJECTION, NOT A CRASH (RISK-002)
        ----------------------------------------------------------------
        ``users.idp_subject`` is globally ``UNIQUE`` (``20260824_0002``). This
        UPDATE writes it, so a subject already bound to ANOTHER row raises
        ``IntegrityError`` (SQLSTATE 23505). Unmapped, that escapes as a 500 —
        and ``api/error_handlers.py`` documents exactly what a 500 costs on this
        path: the ``Exception`` catch-all runs in Starlette's OUTERMOST
        ``ServerErrorMiddleware``, ABOVE the CORS middleware, so the response
        carries no ``Access-Control-Allow-Origin`` and the browser reports an
        opaque "CORS error" instead of the real failure. The user sees the auth
        break with no usable signal, and it is a 500 on an AUTHENTICATION path,
        where every other outcome is a deliberate 401.

        Semantically it IS a rejection: "this OIDC subject already belongs to a
        different KB user". Mapped to ``IdentityResolutionError`` it joins every
        other refusal in this class — same generic 401 body, no auth oracle.
        """
        try:
            activated = (
                await connection.execute(_ACTIVATE_PENDING_SQL, {"id": user_id, "sub": sub})
            ).first()
        except IntegrityError as exc:
            raise IdentityResolutionError(
                "idp_subject is already bound to a different user"
            ) from exc
        if activated is not None:
            return "active"

        reread = (await connection.execute(_REREAD_STATUS_SQL, {"id": user_id})).first()
        if reread is None:
            raise IdentityResolutionError("user disappeared during activation")
        if reread.status == "active" and reread.idp_subject == sub:
            return "active"
        if reread.status == "active":
            raise IdentityResolutionError("subject does not match the activated user")
        raise IdentityResolutionError(f"user is {reread.status!r} after activation race")
