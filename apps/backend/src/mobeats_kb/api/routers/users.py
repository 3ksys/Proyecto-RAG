"""Router for the ``/users`` routes (design §7 S3/S3b, spec api-endpoints).

    GET    /users                  — admin management listing (require_org)
    POST   /users                  — create a pending user with its subject (require_org)
    PATCH  /users/{user_id}        — assign/clear the subject of an existing row (require_org)
    PUT    /users/{user_id}/admin  — promote to / demote from Admin (inline Admin-subject gate)
    DELETE /users/{user_id}        — delete a PENDING user only (require_org)
    PUT    /users/{user_id}/deactivation — deactivate / reactivate (require_org)
    POST   /users/{user_id}/invitation — resend a pending user's invitation (require_org)
    GET    /users/directory        — recipient picker (authenticated only, R10)

``PUT /users/{user_id}/admin`` NO USA ``require_org``, Y TAMPOCO ES UN DESCUIDO
------------------------------------------------------------------------------
Dar o quitar el rol de administrador depende SOLO de ser el sujeto Admin, sin
ninguna de las 6 claves de administracion (``asignar-rol-administrador`` D1).
``require_org("configurar_roles_y_permisos")`` es hoy equivalente, pero esa
equivalencia depende de que la clave minima siga siendo incondicional; si se
volviera destildable, el gate se volveria destildable en silencio. Por eso el
chequeo es inline (mismo molde que ``GET /admin/permissions``) y la ruta figura
razonada en ``_NO_AUTHORIZATION_DECISION``.

``PATCH`` GATEA CON OTRO PERMISO QUE ``POST``, Y NO ES UN DESCUIDO
------------------------------------------------------------------
``POST``/``GET`` exigen ``crear_editar_desactivar_usuarios``; ``PATCH`` exige
``asignar_area_subarea_nivel``. Son dos de los 6 permisos de administracion del
catalogo (``domain/value_objects/access.py``) y el requerimiento los enumera por
separado: dar de alta a alguien y decidir a que Area y Nivel accede son dos
decisiones distintas, y colapsarlas en un permiso volveria imposible conceder
una sin la otra.

TWO SURFACES, TWO AUTHORIZATION LEVELS — MECHANICAL SEPARATION, NOT A SHARED
PARAMETER (design §7 S3b)
-----------------------------------------------------------------------------
``GET /users`` and ``GET /users/directory`` are separate endpoints with
separate FastAPI dependencies on purpose. A single endpoint gated by a query
parameter that changes the AUTHORIZATION LEVEL is exactly the kind of branch a
future refactor deletes without noticing — the two endpoints below cannot be
collapsed into one by a mechanical change, they would have to be deliberately
merged AND have someone re-derive the authorization split by hand. Same "molde"
as ``GET /collections`` (``api/routers/projects.py``) for the directory:
authenticated, not nested under a collection_id, so it does not touch the
``require()`` guardrail either.

THAT ARGUMENT USED TO NAME ``?purpose=recipients`` AS ITS EXAMPLE, AND PR5 ADDED
A ``purpose`` PARAMETER — so the distinction has to be stated rather than left
looking like a contradiction. What the paragraph rejects is a parameter that
decides WHO MAY CALL. ``/users/directory``'s ``purpose`` decides WHICH ROWS COME
BACK, under one authorization level that never varies with it, and it only ever
NARROWS: ``share_recipients`` is a strict subset of the default listing. The
failure mode the rejection protects against — a refactor collapsing two
authorization levels into one — is not reachable through a parameter that has no
authorization branch to collapse.

``GET /users`` and ``POST /users`` are NOT nested under ``/projects/{project_id}``
— they are org-scoped resources, so
``require_org("crear_editar_desactivar_usuarios")`` is what
authorizes them; nesting under a project would be a category error (design
§7 S3's "Colisión con el test guardián" table — nesting is the REJECTED option).

HEXAGONAL BOUNDARY: this module is in ``api/`` — the composition root — so it
MAY talk directly to the database via the shared sessionmaker + set_tenant_guc,
same pattern as ``api/routers/projects.py`` and ``api/routers/conversations.py``.
There is no dedicated port/adapter for ``users`` yet — the handlers below, and
``api/user_invitations.py`` (the invitation claim and its error record, shared by
``POST /users`` and the resend), are the only writers/readers of that table
outside ``identity_adapter.py`` and the CLI scripts, and the queries are simple
enough (no scope-resolution logic) that a bespoke repository would be one extra
layer with a single caller each. (This used to say ``users``/``role_grants``: PR2b
dropped that table, and this module no longer touches it at all.)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import Row, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import get_invitation_mailer
from mobeats_kb.api.dependencies.rbac import require_org
from mobeats_kb.api.middleware.auth import get_current_access_profile, get_current_claims
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.users import (
    AssignUserSubjectRequest,
    CreateUserInvitation,
    CreateUserRequest,
    CreateUserResponse,
    DeactivationRequest,
    InvitationState,
    ListUsersDirectoryResponse,
    ListUsersResponse,
    RenameUserRequest,
    ResendInvitationResponse,
    SetAdminRoleRequest,
    UserDirectoryItem,
    UserManagementItem,
    UserManagementProblem,
    UserSubjectOut,
)
from mobeats_kb.api.settings import Settings, get_settings
from mobeats_kb.api.user_invitations import (
    ClaimedInvitation,
    claim_resend,
    send_claimed_invitation,
)
from mobeats_kb.application.services.admin_role_audit import (
    log_admin_role_change,
    revocation_floor,
)
from mobeats_kb.application.services.email_domain import allowed_email_domain, sorted_domains
from mobeats_kb.application.services.invitation_throttle import invitation_now, sends_in_window
from mobeats_kb.application.services.user_lifecycle_audit import log_user_lifecycle_change
from mobeats_kb.application.services.user_management_errors import (
    UserManagementError,
    UserManagementErrorCode,
)
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile
from mobeats_kb.ports.invitation_mailer_port import InvitationMailerPort

router = APIRouter()

_DUPLICATE_EMAIL_DETAIL = "A user with this email already exists."

_AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ProblemDetail, "description": "Not authenticated"},
    403: {
        "model": ProblemDetail,
        "description": "Forbidden — caller holds no sufficient org-scoped grant",
    },
}

# PR2b: el listado de gestion devuelve el SUJETO, no el `role` del enum
# retirado. `users` guarda `is_admin`/`level_id`/`subarea_id` y NO `area_id`: el
# Area se DERIVA del Nivel o de la Sub-area, porque dos fuentes para el mismo
# hecho divergen. `COALESCE` en ese orden y no al reves: el Nivel es la
# identidad funcional del sujeto (es lo que decide el acceso), la Sub-area es
# informativa (§1, UC-A3), asi que si por algun motivo discreparan, la que manda
# es la del Nivel.
#
# LEFT JOIN en los tres y no INNER: un usuario SIN sujeto asignado todavia es el
# estado normal de un alta self-service (PR2a cerro su fail-open), y un INNER lo
# haria DESAPARECER del listado de gestion — o sea que el Admin no podria verlo
# para asignarle Area y Nivel, que es exactamente lo que tiene que hacer con el.
_LIST_USERS_SQL = text(
    """
    SELECT u.id, u.email, u.display_name, u.status, u.is_admin,
           u.level_id, lv.level_number, lv.alias AS level_alias,
           u.subarea_id, sa.name AS subarea_name,
           COALESCE(lv.area_id, sa.area_id) AS area_id,
           ar.name                          AS area_name,
           u.invitation_last_sent_at, u.invitation_recent_sends, u.invitation_last_error
      FROM users u
      LEFT JOIN area_levels lv ON lv.id = u.level_id
      LEFT JOIN subareas    sa ON sa.id = u.subarea_id
      LEFT JOIN areas       ar ON ar.id = COALESCE(lv.area_id, sa.area_id)
     ORDER BY u.email
    """
)
_EXISTING_EMAIL_SQL = text("SELECT id FROM users WHERE email = :email")
# Verificacion de COHERENCIA del sujeto, no de existencia.
#
# Las FKs compuestas `(level_id, org_id)` y `(subarea_id, org_id)` ya garantizan
# que el Nivel y la Sub-area son de la organizacion del llamante. Lo que NINGUNA
# constraint garantiza es que el Nivel y la Sub-area pertenezcan a la MISMA
# Area, ni que esa Area sea la que el cuerpo declara: `area_levels` y `subareas`
# apuntan a `areas` por separado. Sin esta consulta, un alta con el Nivel 2 de
# Tecnologia y la Sub-area de Marketing se aceptaria y quedaria una fila cuyo
# sujeto no significa nada — el tipo de estado que despues nadie sabe como
# interpretar.
#
# Devuelve una fila con las dos areas resueltas; el handler compara. Un `area_id`
# o `level_id` inexistente da 0 filas, que tambien es 422 (y no 500 por FK).
#
# `LEFT JOIN subareas` Y NO `JOIN`, Y NO ES COSMETICO
# ----------------------------------------------------
# La Sub-area es OPCIONAL (informativa y no filtrante, §1). Con `JOIN`, un
# cuerpo sin Sub-area pasaba `NULL` y la consulta devolvia 0 filas, o sea 422
# para un cuerpo perfectamente valido. Peor: `subareas` nace vacia y no tiene
# ningun escritor, asi que con `JOIN` el endpoint respondia 422 a CUALQUIER alta
# de Miembro en todo despliegue.
#
# Lo que el `LEFT JOIN` obliga a distinguir en el handler: la fila vuelve con
# `subarea_area_id`/`subarea_name` en NULL tanto cuando el cuerpo NO pidio
# Sub-area como cuando pidio una que no existe. Sin esa distincion, un id
# inventado llegaria al INSERT y saldria como violacion de FK -- un 500 por un
# cuerpo malo. Cada uno de los dos casos tiene su test.
_SUBJECT_COHERENCE_SQL = text(
    """
    SELECT lv.area_id AS level_area_id, lv.level_number, lv.alias AS level_alias,
           sa.area_id AS subarea_area_id, sa.name AS subarea_name,
           ar.name AS area_name
      FROM area_levels lv
      LEFT JOIN subareas sa ON sa.id = :subarea_id
      JOIN areas       ar ON ar.id = :area_id
     WHERE lv.id = :level_id
    """
)
# The signup CLAIMS its invitation in the same INSERT when sending is on (D4):
# `:claimed_at` and `:recent_sends = [claimed_at]`, so the first send counts as 1 of
# 5 and starts the 60 s cooldown whatever its result. With sending off both are
# empty: NULL and `{}`, the column defaults.
_INSERT_USER_SQL = text(
    "INSERT INTO users (id, org_id, email, display_name, status, "
    "is_admin, level_id, subarea_id, invitation_last_sent_at, invitation_recent_sends) "
    "VALUES (:id, :org_id, :email, :display_name, 'pending', "
    ":is_admin, :level_id, :subarea_id, CAST(:claimed_at AS timestamptz), "
    "CAST(:recent_sends AS timestamptz[]))"
)
# PR2b: SALIO `_INSERT_ORG_GRANT_SQL`.
#
# El alta escribia un `role_grants` de alcance `org` con el `role` del enum. Ese
# grant era la autoridad de los 13 endpoints; ahora la autoridad es el SUJETO del
# usuario, que son columnas de `users` y se escriben en el mismo INSERT. No hay
# segunda fila que escribir, asi que tampoco hay dos escrituras que puedan
# divergir.
#
# Lo que se pierde con el, y esta bien que se pierda: el argumento sobre
# `granted_via` explicito ("apoyarse en un DEFAULT para un valor de PROCEDENCIA
# es fragil de una manera silenciosa"). Sigue siendo correcto y sigue aplicando
# a `level_area_access.granted_by`, pero esa columna la escribe la semilla y la
# pantalla de configuracion de accesos (2b.6 / UC-R2), no este endpoint.
# El objetivo del PATCH: identidad + TIPO de sujeto.
#
# `is_admin` viaja aunque el endpoint no lo escriba nunca, porque es lo que
# decide si el cuerpo es aplicable: asignarle un Nivel a un Admin viola
# `users_subject_shape` en la base, o sea un 500 por algo que se puede ver
# antes. Los otros tres campos son para poder devolver la fila completa con la
# MISMA forma que `GET /users` sin un segundo request.
#
# RLS hace el trabajo del `WHERE org_id`: sin la GUC del tenant la consulta
# devuelve 0 filas, que es el mismo 404 que un id inexistente — y eso es
# deliberado, porque distinguirlos seria un oraculo de existencia cross-tenant.
#
# `FOR UPDATE` (RESILIENCE-001 del 4R de asignar-rol-administrador). Sin lock,
# una promocion concurrente (`PUT /users/{user_id}/admin`) que confirma entre
# esta lectura y el UPDATE deja al PATCH escribiendo un Nivel sobre un Admin:
# `users_subject_shape` lo rechaza y la respuesta es 500. Con el lock el PATCH
# espera aca, re-lee la version confirmada y da el 422 de "es administrador".
# El unico lector de esta consulta es el PATCH; si aparece otro que no escriba,
# que use una variante sin lock. Sin riesgo de deadlock: el PATCH bloquea UNA
# sola fila de `users` y no espera ninguna otra.
_SELECT_USER_SQL = text(
    "SELECT id, email, display_name, status, is_admin, invitation_last_sent_at, "
    "invitation_recent_sends, invitation_last_error FROM users WHERE id = :id FOR UPDATE"
)
# La escritura nombra EXACTAMENTE las dos columnas del sujeto de Miembro.
#
# NO nombra `is_admin` ni `status`, y esa ausencia es la garantia: el tipo de
# sujeto no puede cambiar por el PATCH ni por accidente, porque esta escritura no
# lo nombra. El unico escritor del tipo es `_UPDATE_ADMIN_ROLE_SQL`, detras de
# `PUT /users/{user_id}/admin` (gate de sujeto Admin, guarda del ultimo Admin
# activo y auditoria). Un `UPDATE ... SET is_admin = :is_admin` aca, con un
# default, hubiera sido un cambio de tipo silencioso a un `None` de distancia.
_UPDATE_USER_SUBJECT_SQL = text(
    "UPDATE users SET level_id = :level_id, subarea_id = :subarea_id WHERE id = :id"
)
# ---------------------------------------------------------------------------
# PUT /users/{user_id}/admin — cambio de TIPO de sujeto (asignar-rol-administrador)
# ---------------------------------------------------------------------------
#
# LA GUARDA DEL ULTIMO ADMIN ACTIVO BLOQUEA LAS FILAS, NO LAS CUENTA EN SQL.
# `SELECT count(*) ... FOR UPDATE` es ilegal en Postgres (FOR UPDATE no admite
# agregados), asi que se seleccionan los ids con el lock y se cuenta en Python
# (design V4). Admin activo = `is_admin AND status = 'active'`: un `pending` (el
# del bootstrap, que nunca entro) no cuenta.
#
# POR QUE ESTE LOCK Y NO UN ADVISORY LOCK (design D2). Cualquier escritor que
# haga UPDATE sobre una fila Admin —incluido uno futuro que no conozca esta
# convencion— se serializa con la guarda solo por el lock de fila. Con dos quitas
# cruzadas (A quita a B, B quita a A), T2 espera en la primera fila; cuando T1
# confirma, READ COMMITTED re-evalua el WHERE de T2 sobre la version nueva, B ya
# no vuelve, y T2 cuenta cero Admins distintos de A: 409. `ORDER BY id` fija el
# orden de adquisicion, asi que no hay deadlock.
#
# SIN `WHERE org_id`: RLS hace ese trabajo en todo este modulo. Bajo el GUC del
# request, los Admins de otra organizacion ni se cuentan ni se bloquean (V7).
_LOCK_ACTIVE_ADMINS_SQL = text(
    "SELECT id FROM users WHERE is_admin AND status = 'active' ORDER BY id FOR UPDATE"
)
# El objetivo, bloqueado DESPUES del conjunto Admin (orden uniforme en toda
# llamada). Cubre el objetivo `pending` o Miembro, que el primer SELECT no
# devuelve, y dos promociones simultaneas del mismo Miembro: la segunda ve el
# estado nuevo y es un no-op. Trae las columnas del listado para que un no-op
# devuelva la fila actual con la MISMA forma que `GET /users`.
#
# `FOR UPDATE OF u`: Postgres no permite bloquear el lado anulable de un LEFT
# JOIN, y lo unico que hay que bloquear es la fila del usuario.
_SELECT_USER_FOR_UPDATE_SQL = text(
    """
    SELECT u.id, u.email, u.display_name, u.status, u.is_admin,
           u.level_id, lv.level_number, lv.alias AS level_alias,
           u.subarea_id, sa.name AS subarea_name,
           COALESCE(lv.area_id, sa.area_id) AS area_id,
           ar.name                          AS area_name,
           u.invitation_last_sent_at, u.invitation_recent_sends, u.invitation_last_error
      FROM users u
      LEFT JOIN area_levels lv ON lv.id = u.level_id
      LEFT JOIN subareas    sa ON sa.id = u.subarea_id
      LEFT JOIN areas       ar ON ar.id = COALESCE(lv.area_id, sa.area_id)
     WHERE u.id = :id
       FOR UPDATE OF u
    """
)
# UNA escritura para los dos sentidos (design D7). Limpia Nivel Y Sub-area
# tambien al degradar: el CHECK `users_subject_shape` cubre el Nivel de un Admin
# pero no la Sub-area, asi que "Sin asignar" se cumple aunque la fila venga
# tocada a mano. `status` no se nombra: no cambia.
#
# `tokens_valid_from = :floor` y NUNCA `now()`: ver `revocation_floor` (`admin_role_audit`).
_UPDATE_ADMIN_ROLE_SQL = text(
    "UPDATE users SET is_admin = :is_admin, level_id = NULL, subarea_id = NULL, "
    "tokens_valid_from = :floor WHERE id = :id"
)


class LastActiveAdminError(Exception):
    """Quitar el rol dejaria a la organizacion sin ningun Admin activo (409)."""


@dataclass(frozen=True)
class RoleChangeOutcome:
    """Lo que devuelve ``apply_admin_role_change``: la fila y el "antes" para el log."""

    row: UserManagementItem
    changed: bool
    before_is_admin: bool
    before_level_id: str | None
    before_subarea_id: str | None


async def apply_admin_role_change(
    conn: AsyncConnection, *, target_id: str, make_admin: bool
) -> RoleChangeOutcome:
    """El nucleo transaccional del cambio de tipo. NO hace commit (design D9).

    El llamador abre la transaccion y pone el GUC; esta funcion bloquea, aplica
    la guarda y escribe. Sin commit adentro para que el handler loguee DESPUES
    de confirmar, y para que el test de concurrencia pueda dejar T1 abierta con
    los locks tomados mientras lanza T2.

    La guarda no necesita al actor: su predicado es "queda un Admin activo
    distinto del OBJETIVO". La autodegradacion es ese mismo predicado con
    objetivo = actor. Promover no pasa por la guarda.

    404 (``HTTPException``) si el objetivo no existe o es de otra organizacion
    (RLS: el mismo 404, sin oraculo); ``LastActiveAdminError`` si la quita
    dejaria cero Admins activos.
    """
    active_admin_ids = [str(row.id) for row in (await conn.execute(_LOCK_ACTIVE_ADMINS_SQL)).all()]
    target = (await conn.execute(_SELECT_USER_FOR_UPDATE_SQL, {"id": target_id})).first()
    if target is None:
        raise HTTPException(404, detail="No such user.")

    before_is_admin = bool(target.is_admin)
    before_level_id = _as_str(target.level_id)
    before_subarea_id = _as_str(target.subarea_id)
    current = UserManagementItem(
        id=str(target.id),
        email=str(target.email),
        display_name=str(target.display_name),
        status=str(target.status),
        subject=_subject_of(target),
        invitation=_invitation_state_of(target, status=str(target.status), now=invitation_now()),
    )
    if before_is_admin == make_admin:
        # No-op idempotente: ni escritura, ni piso, ni log.
        return RoleChangeOutcome(
            row=current,
            changed=False,
            before_is_admin=before_is_admin,
            before_level_id=before_level_id,
            before_subarea_id=before_subarea_id,
        )

    if before_is_admin and not make_admin:
        others = [admin_id for admin_id in active_admin_ids if admin_id != current.id]
        if not others:
            raise LastActiveAdminError(current.id)

    await conn.execute(
        _UPDATE_ADMIN_ROLE_SQL,
        {"id": current.id, "is_admin": make_admin, "floor": revocation_floor()},
    )
    return RoleChangeOutcome(
        row=current.model_copy(update={"subject": UserSubjectOut(is_admin=make_admin)}),
        changed=True,
        before_is_admin=before_is_admin,
        before_level_id=before_level_id,
        before_subarea_id=before_subarea_id,
    )


# ---------------------------------------------------------------------------
# DELETE /users/{user_id} — cancelar la invitacion de un `pending`
# (usuarios-invitacion-y-borrado D2/D5)
# ---------------------------------------------------------------------------
#
# DOS GUARDAS SOBRE EL MISMO HECHO, Y NINGUNA SOBRA. El `SELECT ... FOR UPDATE`
# bloquea la fila ANTES de decidir: si el primer login la retiene, el DELETE
# espera, re-lee un `active` y da 409. El `DELETE ... WHERE status = 'pending'`
# es la segunda: aunque alguien quitara el lock, un `active` no se borra nunca.
# Quitar una sola puede ser indistinguible desde afuera; quitar las dos borra
# usuarios activos (mutantes M5-M7).
#
# Solo `status`: el chequeo de estado no necesita mas, y la respuesta es 204.
_SELECT_USER_STATUS_FOR_UPDATE_SQL = text("SELECT status FROM users WHERE id = :id FOR UPDATE")
_DELETE_PENDING_USER_SQL = text("DELETE FROM users WHERE id = :id AND status = 'pending'")
#: SQLSTATE de una FK que impide el borrado (`foreign_key_violation`).
_FOREIGN_KEY_VIOLATION = "23503"


@dataclass(frozen=True)
class LifecycleOutcome:
    """What a lifecycle core returns: the statuses for the audit line, and the row.

    ``after_status`` is ``"absent"`` after a delete, which answers 204.
    """

    target_id: str
    before_status: str
    after_status: str
    changed: bool


@dataclass(frozen=True)
class DeactivationOutcome(LifecycleOutcome):
    """A ``LifecycleOutcome`` plus the row, in the listing shape the route answers."""

    row: UserManagementItem


def _forbid_self_action(*, target_id: str, actor_id: str) -> None:
    """422 ``self_action_forbidden`` if the target is the caller. FIRST check, before SQL.

    Nobody deletes, deactivates or reactivates themselves: the first two would
    lock the caller out mid-request, and reactivating oneself is meaningless.
    """
    if target_id.lower() == actor_id.lower():
        raise UserManagementError(UserManagementErrorCode.SELF_ACTION_FORBIDDEN)


def _sqlstate(exc: IntegrityError) -> str | None:
    orig = exc.orig
    state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return None if state is None else str(state)


async def delete_pending_user(
    conn: AsyncConnection, *, target_id: str, actor_id: str
) -> LifecycleOutcome:
    """El nucleo transaccional del borrado de un ``pending``. NO hace commit.

    Mismo molde que ``apply_admin_role_change``: el llamador abre la transaccion
    y pone el GUC; esta funcion verifica, bloquea y borra. Sin commit adentro
    para que el handler audite DESPUES de confirmar, y para que el test de la
    carrera pueda dejar la transaccion abierta con el lock tomado.

    Orden: self (422) -> existe (404) -> estado (409). Un ``pending`` nunca
    inicio sesion, asi que no tiene datos propios; si igual una FK lo
    referencia, es 409 ``user_referenced`` -- nunca 500 ni cascada.
    """
    _forbid_self_action(target_id=target_id, actor_id=actor_id)
    target = (await conn.execute(_SELECT_USER_STATUS_FOR_UPDATE_SQL, {"id": target_id})).first()
    if target is None:
        # Inexistente o de otra organizacion (RLS): el mismo 404, sin `code`.
        raise HTTPException(404, detail="No such user.")
    if str(target.status) != "pending":
        raise UserManagementError(UserManagementErrorCode.USER_NOT_PENDING)
    try:
        deleted = await conn.execute(_DELETE_PENDING_USER_SQL, {"id": target_id})
    except IntegrityError as exc:
        if _sqlstate(exc) == _FOREIGN_KEY_VIOLATION:
            raise UserManagementError(UserManagementErrorCode.USER_REFERENCED) from exc
        raise
    if deleted.rowcount != 1:
        # Inalcanzable mientras el lock de arriba exista: es la segunda guarda.
        raise UserManagementError(UserManagementErrorCode.USER_NOT_PENDING)
    return LifecycleOutcome(
        target_id=target_id, before_status="pending", after_status="absent", changed=True
    )


# ---------------------------------------------------------------------------
# PUT /users/{user_id}/deactivation — desactivar y reactivar (D2/D5)
# ---------------------------------------------------------------------------
#
# DESACTIVAR sube el piso con `revocation_floor()` (reloj de la app, segundo
# siguiente) y NUNCA con `now()` de la base: el `iat` lo pone el proceso, y el
# piso de `PUT /users/{id}/admin` es el mismo (design C1). `status = 'inactive'`
# ya corta el proximo request por si solo; el piso es lo que mantiene muerto un
# token viejo DESPUES de reactivar. `GREATEST`, igual que el logout
# (`api/routers/auth.py`): un pod con el reloj atrasado NO puede BAJAR un piso que
# otro escritor ya subio (`GREATEST` ignora NULL, asi que un piso nulo queda en
# `:floor`).
_DEACTIVATE_USER_SQL = text(
    "UPDATE users SET status = 'inactive', "
    "tokens_valid_from = GREATEST(tokens_valid_from, :floor) WHERE id = :id "
    "RETURNING status"
)
# REACTIVAR vuelve a `pending` a quien nunca inicio sesion: `active` sin
# `idp_subject` viola `users_active_requires_idp_subject` (un 500), y ademas es
# la verdad -- nunca entro. Su primer login lo activa por el camino de siempre.
# `tokens_valid_from` NO se nombra: el piso nunca baja.
_REACTIVATE_USER_SQL = text(
    "UPDATE users SET status = CASE WHEN idp_subject IS NULL THEN 'pending' ELSE 'active' END "
    "WHERE id = :id RETURNING status"
)


async def apply_deactivation_change(
    conn: AsyncConnection, *, target_id: str, actor_id: str, deactivate: bool
) -> DeactivationOutcome:
    """El nucleo transaccional de desactivar/reactivar. NO hace commit.

    ORDEN DE LOCKS: el conjunto de Admins activos PRIMERO y el objetivo DESPUES,
    el mismo orden que ``apply_admin_role_change``. Con el orden inverso, una
    desactivacion y un cambio de rol sobre el mismo usuario se bloquean en
    cruz (deadlock): uno tendria el objetivo esperando el conjunto, el otro el
    conjunto esperando el objetivo.

    Orden de verificaciones: self (422) -> existe (404) -> no-op (200 sin
    escritura, sin piso, sin auditoria) -> ultimo Admin activo (409). La guarda
    solo aplica a desactivar a un Admin ``active``: un ``pending`` no cuenta
    como Admin activo (igual que en el cambio de rol).
    """
    _forbid_self_action(target_id=target_id, actor_id=actor_id)
    active_admin_ids = [str(row.id) for row in (await conn.execute(_LOCK_ACTIVE_ADMINS_SQL)).all()]
    target = (await conn.execute(_SELECT_USER_FOR_UPDATE_SQL, {"id": target_id})).first()
    if target is None:
        raise HTTPException(404, detail="No such user.")

    now = invitation_now()
    current = UserManagementItem(
        id=str(target.id),
        email=str(target.email),
        display_name=str(target.display_name),
        status=str(target.status),
        subject=_subject_of(target),
        invitation=_invitation_state_of(target, status=str(target.status), now=now),
    )
    before_status = current.status
    if (before_status == "inactive") == deactivate:
        # Ya en el estado pedido: ni escritura, ni piso, ni log.
        return DeactivationOutcome(
            target_id=current.id,
            before_status=before_status,
            after_status=before_status,
            changed=False,
            row=current,
        )

    if deactivate:
        if bool(target.is_admin) and before_status == "active":
            others = [admin_id for admin_id in active_admin_ids if admin_id != current.id]
            if not others:
                raise UserManagementError(UserManagementErrorCode.LAST_ACTIVE_ADMIN)
        after_status = (
            await conn.execute(
                _DEACTIVATE_USER_SQL, {"id": current.id, "floor": revocation_floor()}
            )
        ).scalar_one()
    else:
        after_status = (await conn.execute(_REACTIVATE_USER_SQL, {"id": current.id})).scalar_one()

    return DeactivationOutcome(
        target_id=current.id,
        before_status=before_status,
        after_status=str(after_status),
        changed=True,
        row=current.model_copy(
            update={
                "status": str(after_status),
                # A reactivated never-logged-in user is `pending` again: its stored
                # invitation state is back in force. Any other result has none.
                "invitation": _invitation_state_of(target, status=str(after_status), now=now),
            }
        ),
    )


_DIRECTORY_SQL = text(
    "SELECT id, display_name, email FROM users WHERE status = 'active' ORDER BY display_name"
)
# PR5 — EL MISMO ENDPOINT EN MODO BUSCADOR DE DESTINATARIOS.
#
# `conversation-sharing-area-level §el-buscador-de-destinatarios-filtra-server-side`
# y el delta de `api-endpoints`: el filtro `Area = X AND Nivel = Y` MUST correr
# EN EL SERVIDOR, y el listado completo de usuarios de otras areas y niveles
# MUST NOT viajar al navegador *"ni siquiera marcado como no elegible"*. Un
# filtro del lado del cliente satisface al picker y le regala el organigrama a
# cualquiera que abra la pestania de red.
#
# EL AREA Y EL NIVEL SALEN DEL LLAMANTE, NO DE PARAMETROS DEL CLIENTE. El spec de
# la capability describe el escenario del frontend diciendo que la peticion
# "lleva el area y el nivel como parametros del servidor"; el delta de
# `api-endpoints` —que es el que norma el MECANISMO— dice "filtrarse server-side
# por Area y Nivel DEL LLAMANTE". Se implementa lo segundo: un filtro que el
# cliente elige es un filtro que el cliente puede cambiar, y entonces no filtra
# nada. La contradiccion queda reportada, no resuelta en silencio.
#
# `me` SE RESUELVE EN LA MISMA SENTENCIA, y no en una consulta previa cuyo
# resultado despues se pasa como parametro: dos consultas dejan una ventana en la
# que el sujeto leido y el comparado pueden diferir, y sobre todo dejan al
# llamante la obligacion de no confundirse de valor. Aca el motor compara la
# fila del llamante contra las candidatas y no hay ningun valor intermedio que
# alguien pueda pasar mal.
#
# `u.id <> me.id`: uno no es destinatario de si mismo. Compartirse una
# conversacion produce una segunda copia de algo que ya se tiene, con
# `shared_by_user_id` apuntando al propio dueño.
#
# JOIN y no LEFT JOIN en los dos lados: sin Nivel no hay sujeto que comparar, ni
# del lado del llamante (un Admin no puede compartir) ni del lado de la
# candidata (un usuario sin asignar todavia no es destinatario de nadie). Cero
# filas es la respuesta correcta y fail-closed para los dos casos.
_DIRECTORY_SHARE_RECIPIENTS_SQL = text(
    """
    SELECT u.id, u.display_name, u.email
      FROM users u
      JOIN area_levels lv    ON lv.id = u.level_id
      JOIN users me          ON me.id = :caller_id
      JOIN area_levels me_lv ON me_lv.id = me.level_id
     WHERE u.status = 'active'
       AND NOT u.is_admin
       AND u.id <> me.id
       AND lv.area_id      = me_lv.area_id
       AND lv.level_number = me_lv.level_number
     ORDER BY u.display_name
    """
)


def _subject_of(row: Row[Any]) -> UserSubjectOut:
    """Proyectar una fila de ``_LIST_USERS_SQL`` a su sujeto.

    REEMPLAZA a ``_role_for_grants``, que resumia los grants de un usuario en un
    unico ``role`` del enum. Ese resumen no tiene traduccion: el modelo nuevo no
    tiene un valor escalar que responda "que es esta persona", tiene un sujeto
    con forma —Admin, o Area+Sub-area+Nivel, o todavia ninguno.

    Escrita como funcion y no inline en la comprension de abajo porque
    ``POST /users`` arma el MISMO objeto: dos construcciones a mano del mismo
    payload divergen, y la forma de la divergencia seria que crear un usuario y
    listarlo devuelvan formas distintas del mismo hecho.
    """
    # Acceso DIRECTO a los atributos, sin `getattr(row, k, None)`. Un default
    # convertiria un typo en el SELECT de arriba en un sujeto silenciosamente
    # vacio: el usuario apareceria "sin Area ni Nivel" en la pantalla de
    # gestion y nadie sabria que la consulta esta mal. Sin default, el mismo
    # typo es un AttributeError en el primer request.
    if bool(row.is_admin):
        # `users_subject_shape` garantiza que un Admin no tiene Nivel, pero NO
        # dice nada de la Sub-area. Se normaliza a None igual: un Admin no es de
        # un area, y devolver una Sub-area residual seria afirmar que si.
        return UserSubjectOut(is_admin=True)
    return UserSubjectOut(
        is_admin=False,
        area_id=_as_str(row.area_id),
        area_name=_as_str(row.area_name),
        subarea_id=_as_str(row.subarea_id),
        subarea_name=_as_str(row.subarea_name),
        level_id=_as_str(row.level_id),
        level_number=None if row.level_number is None else int(row.level_number),
        level_alias=_as_str(row.level_alias),
    )


def _invitation_state_of(row: Row[Any], *, status: str, now: datetime) -> InvitationState | None:
    """The ``invitation`` of a listing row: an object for ``pending``, else ``None``.

    ``status`` is passed and not read from ``row`` because a lifecycle change
    answers the status AFTER its write, which the locked row does not show yet.
    ``sends_last_24h`` counts at ``now`` (app clock): the stored list keeps sends
    older than 24 h until the next claim prunes it.
    """
    if status != "pending":
        return None
    return InvitationState(
        last_sent_at=row.invitation_last_sent_at,
        sends_last_24h=sends_in_window(now, row.invitation_recent_sends or ()),
        last_error=_as_str(row.invitation_last_error),
    )


def _as_str(value: object) -> str | None:
    """``str(uuid)`` sin convertir ``None`` en el literal ``"None"``.

    El modo de falla que cierra: ``str(None)`` es ``"None"``, una cadena
    perfectamente valida que Pydantic acepta en un ``str | None`` y que el
    frontend dibujaria como texto. Un usuario sin sujeto mostraria "None" como
    nombre de area.
    """
    return None if value is None else str(value)


@router.get(
    "/users",
    response_model=ListUsersResponse,
    summary="List every user of the caller's organization, with its subject and status",
    tags=["users"],
    responses=_AUTH_RESPONSES,
)
async def list_users(
    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    mailer: InvitationMailerPort = Depends(get_invitation_mailer),
) -> ListUsersResponse:
    """spec api-endpoints §get-users-gestion-de-org-admin.

    Listado de gestion — email, status, display_name y el SUJETO de cada
    usuario. NUNCA ``idp_subject`` (privacy-barred en todas las proyecciones).

    PR2b: salio el campo ``role`` y salio ``grants[]``. Los dos se leian de
    ``role_grants``, que 2b.4 dropea, y ninguno de los dos es "renombrable": el
    modelo nuevo no tiene un escalar que responda "que es esta persona", tiene
    un sujeto con forma. Es un cambio de contrato de API declarado en el delta.

    UNA sola consulta, no dos. La version anterior hacia un segundo round-trip
    (``_GRANTS_FOR_USERS_SQL``) porque los grants eran una relacion 1-a-N; el
    sujeto es 1-a-1, asi que entra en el JOIN. Ademas desaparece el
    ``if user_ids else []``, que existia solo para no mandar
    ``ANY(ARRAY[]::uuid[])``.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        user_rows = (await conn.execute(_LIST_USERS_SQL)).all()

    # ONE instant for the whole listing: two rows counted at different instants
    # could disagree about the same boundary.
    now = invitation_now()
    items = [
        UserManagementItem(
            id=str(row.id),
            email=str(row.email),
            display_name=str(row.display_name),
            status=str(row.status),
            subject=_subject_of(row),
            invitation=_invitation_state_of(row, status=str(row.status), now=now),
        )
        for row in user_rows
    ]
    return ListUsersResponse(users=items, invitations_enabled=mailer.enabled)


@router.post(
    "/users",
    status_code=201,
    response_model=CreateUserResponse,
    summary="Create a pending user with its subject: Area+Subarea+Level, or the admin flag",
    tags=["users"],
    responses={
        **_AUTH_RESPONSES,
        409: {"model": ProblemDetail, "description": "A user with this email already exists"},
        422: {
            "model": ProblemDetail,
            "description": (
                "Invalid body: blank name/email, an administrator carrying an "
                "area/subarea/level, an incomplete (area, level) pair, a subarea "
                "without that pair, a level/subarea that does not belong to "
                "the declared area, or an email outside the Workspace domains "
                "(code email_domain_not_allowed, with allowed_domains)"
            ),
        },
    },
)
async def create_user(
    body: CreateUserRequest,
    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    settings: Settings = Depends(get_settings),
    mailer: InvitationMailerPort = Depends(get_invitation_mailer),
) -> CreateUserResponse:
    """spec api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin.

    Creates the row as ``status='pending'`` with ``idp_subject = NULL`` —
    NEVER ``active`` at creation (identity-provisioning's
    ``users_active_requires_idp_subject`` CHECK makes an ``active`` row
    without a subject impossible at the database layer; this handler simply
    never attempts it). Activation happens on first login (D6), not here.

    A pre-check SELECT (same pattern as ``scripts/bootstrap_admin.py``)
    answers the common case with 409 instead of a constraint violation; the
    ``IntegrityError`` catch below is defense-in-depth against the race
    between that check and the INSERT (``users.email`` is globally UNIQUE) —
    the spec's requirement is "409, not 500" unconditionally, not "409 only
    when checked sequentially."

    PR2b — DOS COSAS CAMBIAN, Y LAS DOS SON DE CONTRATO
    ----------------------------------------------------
    1. El cuerpo ya no es ``{email, role}``: es nombre, apellido, email y la
       disyuncion Admin / Area+Sub-area+Nivel (UC-R1). La FORMA la valida
       ``CreateUserRequest`` (Pydantic, 422); la COHERENCIA la valida este
       handler contra la base, porque ninguna constraint puede verla.
    2. Ya no escribe un segundo INSERT en ``role_grants``. El sujeto son
       columnas de ``users``, asi que las dos escrituras se volvieron una: no
       queda ninguna pareja de filas que pueda divergir.

    ``display_name`` se DERIVA de nombre + apellido. Antes salia del local-part
    del email porque era el unico dato que el cuerpo traia; ahora que el alta
    pide los dos nombres, seguir usando el email seria saludar a la gente con su
    usuario de correo teniendo el nombre a la vista.

    EL DOMINIO VA ANTES DE ABRIR LA SESION (usuarios-invitacion-y-borrado D6)
    -------------------------------------------------------------------------
    Un email fuera de ``google_workspace_hds`` es una fila con la que esa
    persona nunca va a poder entrar. Y va ANTES del chequeo de duplicado: si
    corriera despues, un email fuera de dominio que ya tiene fila responderia
    409 y uno que no la tiene 422 -- un oraculo de existencia. Antes, los dos
    reciben el mismo 422. La regla no toca filas existentes.

    LA INVITACION SALE DESPUES DEL COMMIT Y NUNCA CAMBIA EL 201 (D7)
    -----------------------------------------------------------------
    Con el envio prendido, el ``INSERT`` reclama (cuenta como 1 de 5); despues
    del commit se envia y un fallo se registra en una transaccion corta
    (``api/user_invitations.py``). La respuesta lleva
    ``invitation.status`` en ``sent``/``failed``/``disabled``: el usuario ya
    existe, asi que ningun resultado del envio lo convierte en error.
    """
    if not allowed_email_domain(body.email, settings.google_workspace_hds):
        raise UserManagementError(
            UserManagementErrorCode.EMAIL_DOMAIN_NOT_ALLOWED,
            allowed_domains=sorted_domains(settings.google_workspace_hds),
        )

    # The SAME value `CreateUserRequest` capped at `DISPLAY_NAME_MAX_LENGTH`.
    display_name = body.derived_display_name()
    user_id = str(uuid.uuid4())
    subject = UserSubjectOut(is_admin=True)
    claimed_at = invitation_now() if mailer.enabled else None
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            if not body.is_admin:
                # El sujeto es OPCIONAL: sin Nivel no hay nada que verificar, y
                # correr la consulta con tres NULL devolveria 0 filas, o sea un
                # 422 para todo alta sin sujeto. `level_id` es el centinela
                # correcto y no `area_id`: `_validate_member_subject_shape` ya
                # garantizo que los dos van juntos, y el Nivel es lo que el
                # INSERT persiste.
                subject = (
                    UserSubjectOut(is_admin=False)
                    if body.level_id is None
                    else await _verified_subject(
                        conn,
                        area_id=body.area_id,
                        subarea_id=body.subarea_id,
                        level_id=body.level_id,
                    )
                )

            existing = (await conn.execute(_EXISTING_EMAIL_SQL, {"email": body.email})).first()
            if existing is not None:
                raise HTTPException(409, detail=_DUPLICATE_EMAIL_DETAIL)

            await conn.execute(
                _INSERT_USER_SQL,
                {
                    "id": user_id,
                    "org_id": claims.org_id,
                    "email": body.email,
                    "display_name": display_name,
                    "is_admin": body.is_admin,
                    "level_id": body.level_id,
                    "subarea_id": body.subarea_id,
                    "claimed_at": claimed_at,
                    "recent_sends": [] if claimed_at is None else [claimed_at],
                },
            )
    except IntegrityError as exc:
        # Belt-and-suspenders for a concurrent duplicate-email INSERT that
        # slips past the pre-check SELECT above — MUST still be 409, never a
        # 500 leaking a raw constraint-violation traceback.
        raise HTTPException(409, detail=_DUPLICATE_EMAIL_DETAIL) from exc

    if body.is_admin:
        # Dar el rol en el alta deja el mismo rastro que darlo despues por
        # `PUT /users/{id}/admin` (D8). Fuera del `try`: la transaccion ya
        # confirmo, y un alta de Miembro no se audita.
        log_admin_role_change(
            org_id=claims.org_id,
            actor_id=claims.sub,
            target_id=user_id,
            before_is_admin=None,
            after_is_admin=True,
            before_level_id=None,
            before_subarea_id=None,
            via="post_users",
        )

    invitation_status: Literal["sent", "failed", "disabled"] = "disabled"
    if claimed_at is not None:
        # The transaction committed: the row exists for anyone who looks.
        outcome = await send_claimed_invitation(
            mailer=mailer,
            sm=sm,
            claims=claims,
            claim=ClaimedInvitation(
                user_id=user_id,
                email=body.email,
                recipient_name=display_name,
                claimed_at=claimed_at,
            ),
            app_url=settings.frontend_origin,
            via="post_users",
        )
        invitation_status = outcome.status

    return CreateUserResponse(
        id=user_id,
        email=body.email,
        display_name=display_name,
        status="pending",
        subject=subject,
        invitation=CreateUserInvitation(status=invitation_status),
    )


async def _verified_subject(
    conn: AsyncConnection, *, area_id: str | None, subarea_id: str | None, level_id: str
) -> UserSubjectOut:
    """Resolver y VERIFICAR el sujeto de un Miembro contra la base.

    UNA sola funcion para ``POST /users`` y ``PATCH /users/{id}``, y toma los
    tres ids en vez del modelo del request precisamente para eso: la coherencia
    cross-area es la MISMA propiedad en el alta y en la asignacion, y dos copias
    divergirian — la forma de la divergencia seria que la asignacion aceptara
    una fila que el alta declara imposible.

    Lo que las constraints ya cubren y esto NO repite: las FKs compuestas
    ``(level_id, org_id)`` y ``(subarea_id, org_id)`` garantizan que el Nivel y
    la Sub-area son de la organizacion del llamante.

    Lo que NINGUNA constraint cubre, y por eso existe esta funcion:
    ``area_levels`` y ``subareas`` apuntan a ``areas`` por SEPARADO, asi que un
    sujeto con el Nivel 2 de Tecnologia y la Sub-area de Marketing pasa las dos
    FKs y queda una fila cuyo sujeto no significa nada. Se rechaza con 422, no
    con 500: el cuerpo es incoherente, no el servidor.

    ``level_id`` es ``str`` y no ``str | None`` a proposito: el llamante decide
    si hay sujeto que verificar. Con un ``None`` aceptable aca, esta funcion
    tendria una rama "no verifiques nada" y el 422 permanente de un sujeto vacio
    volveria a ser expresable.

    Devuelve el sujeto YA RESUELTO (con los nombres del area y de la sub-area, y
    el numero del Nivel) para que la respuesta tenga la misma forma que una fila
    del listado sin pagar un segundo request. La alternativa —devolver solo los
    ids que el cliente ya mando— dejaria al cliente adivinando si el servidor
    entendio lo mismo que el.
    """
    row = (
        await conn.execute(
            _SUBJECT_COHERENCE_SQL,
            {"level_id": level_id, "subarea_id": subarea_id, "area_id": area_id},
        )
    ).first()
    if row is None:
        # 0 filas = el Area o el Nivel no existen (o no son visibles bajo RLS,
        # que para el llamante es lo mismo). La Sub-area ya NO cae aca: entra por
        # `LEFT JOIN`, asi que su ausencia devuelve fila con columnas en NULL.
        # 422 y no 404: lo que esta mal es el cuerpo, y un 404 diria que el
        # endpoint no existe.
        raise HTTPException(422, detail="unknown area or level")
    if str(row.level_area_id) != area_id:
        raise HTTPException(422, detail="the level must belong to the declared area")
    if subarea_id is not None:
        if str(row.subarea_area_id) != area_id:
            raise HTTPException(422, detail="the subarea must belong to the declared area")
    return UserSubjectOut(
        is_admin=False,
        area_id=area_id,
        area_name=str(row.area_name),
        subarea_id=subarea_id,
        subarea_name=_as_str(row.subarea_name),
        level_id=level_id,
        level_number=int(row.level_number),
        level_alias=_as_str(row.level_alias),
    )


@router.patch(
    "/users/{user_id}",
    response_model=UserManagementItem,
    summary="Assign or clear the Area+Level (and optional Subarea) of an existing user",
    tags=["users"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such user for this organization"},
        422: {
            "model": ProblemDetail,
            "description": (
                "Invalid body: an incomplete (area, level) pair, a subarea without "
                "that pair, a level/subarea that does not belong to the declared "
                "area, an unknown id, a target that is an administrator, or a "
                "user_id that is not a UUID"
            ),
        },
    },
)
async def assign_user_subject(
    user_id: uuid.UUID,
    body: AssignUserSubjectRequest,
    claims: Claims = Depends(require_org("asignar_area_subarea_nivel")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> UserManagementItem:
    """spec api-endpoints §patch-users-asigna-el-sujeto-de-un-usuario-existente.

    LO QUE ESTE ENDPOINT DESBLOQUEA
    --------------------------------
    ``POST /users`` solo crea filas NUEVAS. Un usuario auto-aprovisionado queda
    sin Area, sin Nivel y sin marca de administrador (PR2a cerro su fail-open),
    y desde que el sujeto del alta es OPCIONAL ese estado es tambien el de un
    usuario creado a mano. Sin esta ruta, "sin sujeto" es un estado del que NO
    SE SALE por API: la fila existe, no tiene ningun acceso, y ninguna pantalla
    podia cambiarlo porque no habia endpoint que escribiera el sujeto de una
    fila existente.

    EL ORDEN DE LAS TRES VERIFICACIONES, Y POR QUE ES ESE
    ------------------------------------------------------
    1. **Existe el objetivo?** 404 primero: un PATCH a un usuario que no existe
       es 404 sea el cuerpo valido o no. Lo que falta es el recurso de la URL.
    2. **Es un Admin?** 422 antes de tocar la base: Admin y Miembro son tipos
       mutuamente excluyentes, y el UPDATE violaria ``users_subject_shape``
       — un 500 por algo visible de antemano.
    3. **Es coherente el sujeto?** La MISMA funcion que el alta
       (``_verified_subject``), porque es la misma propiedad: el Nivel y la
       Sub-area tienen que ser de la Area declarada, y ninguna constraint lo
       cubre (``area_levels`` y ``subareas`` apuntan a ``areas`` por separado).

    La forma del cuerpo —par completo o ninguno, Sub-area opcional pero nunca
    sola— la valida ``AssignUserSubjectRequest``, que hereda el predicado del
    alta en vez de repetirlo.

    Devuelve ``UserManagementItem``, la MISMA forma que una fila de
    ``GET /users``: la pantalla que acaba de asignar y la que lista leen la
    misma estructura, asi que no hay dos formas del mismo hecho que puedan
    divergir.

    ``user_id`` es ``uuid.UUID`` en la firma para que un id mal formado sea un
    422 en el borde y no un ``DataError`` (500) contra la columna ``uuid``; hacia
    SQL viaja como texto canonico, igual que antes.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

        target = (await conn.execute(_SELECT_USER_SQL, {"id": str(user_id)})).first()
        if target is None:
            # Inexistente o invisible bajo RLS: el mismo 404 a proposito.
            raise HTTPException(404, detail="No such user.")
        if bool(target.is_admin):
            raise HTTPException(
                422,
                detail=(
                    "this user is an administrator; an administrator takes no "
                    "area, subarea or level"
                ),
            )

        subject = (
            UserSubjectOut(is_admin=False)
            if body.level_id is None
            else await _verified_subject(
                conn,
                area_id=body.area_id,
                subarea_id=body.subarea_id,
                level_id=body.level_id,
            )
        )

        await conn.execute(
            _UPDATE_USER_SUBJECT_SQL,
            {"id": str(user_id), "level_id": body.level_id, "subarea_id": body.subarea_id},
        )

    return UserManagementItem(
        id=str(target.id),
        email=str(target.email),
        display_name=str(target.display_name),
        status=str(target.status),
        subject=subject,
        invitation=_invitation_state_of(target, status=str(target.status), now=invitation_now()),
    )


@router.put(
    "/users/{user_id}/admin",
    response_model=UserManagementItem,
    summary="Promote a user to administrator or remove the role (Admin subject only)",
    tags=["users"],
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {"model": ProblemDetail, "description": "Forbidden — el llamante no es Admin"},
        404: {"model": ProblemDetail, "description": "No such user for this organization"},
        409: {
            "model": ProblemDetail,
            "description": "Removing the role would leave the organization without an active Admin",
        },
        422: {
            "model": ProblemDetail,
            "description": "Invalid body, or a user_id that is not a UUID",
        },
    },
)
async def set_admin_role(
    user_id: uuid.UUID,
    body: SetAdminRoleRequest,
    claims: Claims = Depends(get_current_claims),
    profile: AccessProfile = Depends(get_current_access_profile),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> UserManagementItem:
    """spec api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto.

    EL GATE VA ANTES DE ABRIR LA SESION. Un sujeto no Admin recibe 403 sin que
    se lea ni se escriba nada: el spec lo pide "antes de cualquier lectura o
    escritura de la base", y ``test_put_admin_role_non_admin_gets_403_before_touching_the_database``
    lo fija con un sessionmaker que falla al abrirse.

    El resto es ``apply_admin_role_change`` dentro de UNA transaccion, bajo el
    GUC del request (RLS acota la guarda a la propia organizacion). El 409 sale
    del ``LastActiveAdminError`` DESPUES de salir del bloque, o sea con la
    transaccion ya revertida: no queda nada escrito.

    ``user_id`` es ``uuid.UUID`` por la misma razon que en el ``PATCH``: un id
    mal formado es 422 en el borde, nunca un ``DataError`` (500) en SQL.
    """
    if not profile.is_admin:
        raise ForbiddenError("Forbidden")

    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
            outcome = await apply_admin_role_change(
                conn, target_id=str(user_id), make_admin=body.is_admin
            )
    except LastActiveAdminError as exc:
        raise HTTPException(
            409, detail="removing the role would leave the organization without an active Admin"
        ) from exc

    if outcome.changed:
        # Ya fuera de `session.begin()`: la transaccion confirmo.
        log_admin_role_change(
            org_id=claims.org_id,
            actor_id=claims.sub,
            target_id=outcome.row.id,
            before_is_admin=outcome.before_is_admin,
            after_is_admin=body.is_admin,
            before_level_id=outcome.before_level_id,
            before_subarea_id=outcome.before_subarea_id,
            via="put_admin_role",
        )
    return outcome.row


_LIFECYCLE_RESPONSES: dict[int | str, dict[str, object]] = {
    **_AUTH_RESPONSES,
    404: {"model": ProblemDetail, "description": "No such user for this organization"},
}


@router.delete(
    "/users/{user_id}",
    status_code=204,
    summary="Delete a pending user (cancel the invitation); any other status is 409 "
    "user_not_pending",
    tags=["users"],
    responses={
        **_LIFECYCLE_RESPONSES,
        409: {
            "model": UserManagementProblem,
            "description": "The user is not pending (user_not_pending), or a foreign key "
            "references it (user_referenced)",
        },
        422: {
            "model": UserManagementProblem,
            "description": "The target is the caller (self_action_forbidden), or a user_id "
            "that is not a UUID",
        },
    },
)
async def delete_user(
    user_id: uuid.UUID,
    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> Response:
    """spec api-endpoints §delete-users-elimina-solo-un-usuario-pending.

    Borra FISICAMENTE la fila, y solo si esta ``pending``: es cancelar una
    invitacion. Un ``active`` o ``inactive`` no se borra por API, se desactiva
    (``PUT /users/{user_id}/deactivation``). Borrar un ``pending`` NO bloquea su
    ingreso si el self-service esta activo: es declarado, no un defecto
    (``identity-provisioning §borrar-un-pending-no-bloquea-su-login-con-self-service``).

    Figura en ``DESTRUCTIVE_ROUTE_INVENTORY`` con contencion por CAPACIDAD.
    ``user_id`` es ``uuid.UUID`` para que un id mal formado sea 422 en el borde.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        outcome = await delete_pending_user(conn, target_id=str(user_id), actor_id=claims.sub)
    # Ya fuera de `session.begin()`: la transaccion confirmo.
    log_user_lifecycle_change(
        org_id=claims.org_id,
        actor_id=claims.sub,
        target_id=outcome.target_id,
        action="deleted",
        before_status=outcome.before_status,
        after_status=outcome.after_status,
    )
    return Response(status_code=204)


@router.put(
    "/users/{user_id}/deactivation",
    response_model=UserManagementItem,
    summary="Deactivate a user (cutting its sessions) or reactivate it",
    tags=["users"],
    responses={
        **_LIFECYCLE_RESPONSES,
        409: {
            "model": UserManagementProblem,
            "description": "Deactivating would leave no active Admin (last_active_admin)",
        },
        422: {
            "model": UserManagementProblem,
            "description": "The target is the caller (self_action_forbidden), an invalid body, "
            "or a user_id that is not a UUID",
        },
    },
)
async def set_user_deactivation(
    user_id: uuid.UUID,
    body: DeactivationRequest,
    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> UserManagementItem:
    """spec api-endpoints §put-users-deactivation-desactiva-y-reactiva.

    Una ruta propia y no ``PATCH /users/{id}`` con ``status``: el ``PATCH``
    garantiza por construccion que no nombra ``status`` (design D5). Responde la
    fila con la MISMA forma que ``GET /users``. Pedir el estado actual es un
    no-op idempotente: 200 sin escritura.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        outcome = await apply_deactivation_change(
            conn, target_id=str(user_id), actor_id=claims.sub, deactivate=body.deactivated
        )
    if outcome.changed:
        # Ya fuera de `session.begin()`: la transaccion confirmo. Un no-op no se audita.
        log_user_lifecycle_change(
            org_id=claims.org_id,
            actor_id=claims.sub,
            target_id=outcome.target_id,
            action="deactivated" if body.deactivated else "reactivated",
            before_status=outcome.before_status,
            after_status=outcome.after_status,
        )
    return outcome.row


# La escritura del renombre nombra EXACTAMENTE una columna (edit-user-display-name).
#
# NO nombra `status`, el sujeto, `tokens_valid_from`, `idp_subject` ni las
# columnas de invitacion, y esa ausencia es la garantia: renombrar no cambia
# acceso ni sesion. En particular el piso de revocacion NO se mueve -- un
# renombre no es motivo para cortarle la sesion a nadie, ni siquiera a uno mismo.
_RENAME_USER_SQL = text("UPDATE users SET display_name = :display_name WHERE id = :id")


@router.put(
    "/users/{user_id}/display-name",
    response_model=UserManagementItem,
    summary="Rename a user (display_name only)",
    tags=["users"],
    responses={
        **_LIFECYCLE_RESPONSES,
        422: {
            "model": ProblemDetail,
            "description": "An invalid body (missing, blank after stripping, longer than "
            "200 characters, not a string, or an extra field) or a user_id that is not a UUID",
        },
    },
)
async def rename_user(
    user_id: uuid.UUID,
    body: RenameUserRequest,
    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> UserManagementItem:
    """spec api-endpoints §put-users-display-name-edita-el-nombre-de-un-usuario.

    Una ruta PROPIA y no ``PATCH /users/{id}``: ese ``PATCH`` limpia el sujeto
    ante un cuerpo vacio o parcial, rechaza objetivos Admin y lo gatea otra
    clave. Este lo gatea la misma clave que crea, desactiva y borra.

    Se permite sobre cualquier estado, sobre un Admin y sobre uno mismo:
    renombrar no cambia acceso ni sesion, asi que no hay guarda de "uno mismo"
    ni de "ultimo Admin".

    Orden: GUC -> la fila con ``FOR UPDATE`` (ausente o invisible por RLS -> el
    mismo 404 sin ``code`` que las demas rutas de usuarios) -> no-op si el valor
    ya recortado es IDENTICO (comparacion exacta, con mayusculas: 200 sin
    escritura y sin auditoria) -> ``UPDATE`` de una sola columna. La auditoria
    sale despues del commit y solo si hubo escritura.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        target = (await conn.execute(_SELECT_USER_FOR_UPDATE_SQL, {"id": str(user_id)})).first()
        if target is None:
            raise HTTPException(404, detail="No such user.")
        status = str(target.status)
        row = UserManagementItem(
            id=str(target.id),
            email=str(target.email),
            display_name=body.display_name,
            status=status,
            subject=_subject_of(target),
            invitation=_invitation_state_of(target, status=status, now=invitation_now()),
        )
        changed = str(target.display_name) != body.display_name
        if changed:
            await conn.execute(_RENAME_USER_SQL, {"id": row.id, "display_name": body.display_name})
    if changed:
        # Ya fuera de `session.begin()`: la transaccion confirmo. Un no-op no se audita.
        # Ids y estados solamente: ni el nombre anterior ni el nuevo (sin PII).
        log_user_lifecycle_change(
            org_id=claims.org_id,
            actor_id=claims.sub,
            target_id=row.id,
            action="renamed",
            before_status=status,
            after_status=status,
        )
    return row


@router.post(
    "/users/{user_id}/invitation",
    response_model=ResendInvitationResponse,
    summary="Resend the invitation of a pending user, to the email of its row",
    tags=["users"],
    responses={
        **_LIFECYCLE_RESPONSES,
        409: {
            "model": UserManagementProblem,
            "description": "Sending is off (invitations_disabled), or the user is not "
            "pending (user_not_pending)",
        },
        422: {
            "model": UserManagementProblem,
            "description": "The row's email is outside the Workspace domains "
            "(email_domain_not_allowed), or a user_id that is not a UUID",
        },
        429: {
            "model": UserManagementProblem,
            "description": "Less than 60 s since the last send (invitation_cooldown) or 5 "
            "sends in the last 24 h (invitation_daily_limit); with Retry-After",
        },
    },
)
async def resend_invitation(
    user_id: uuid.UUID,
    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    settings: Settings = Depends(get_settings),
    mailer: InvitationMailerPort = Depends(get_invitation_mailer),
) -> ResendInvitationResponse:
    """spec api-endpoints §post-users-invitation-reenvia-la-invitacion-de-un-pending.

    NO BODY, ON PURPOSE: the recipient is ALWAYS the email stored in the row, so
    the request has nothing to say about it; any JSON sent is ignored.

    Order: sending off (409, before touching the database, nothing claimed) ->
    in ONE transaction: lock + exists (404) + ``pending`` (409) + domain of the
    row's email (422) + claim (429) -> COMMIT -> send -> record -> 200. Not
    idempotent (every success sends), hence ``POST``.
    """
    if not mailer.enabled:
        raise UserManagementError(UserManagementErrorCode.INVITATIONS_DISABLED)

    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        claim = await claim_resend(
            conn,
            target_id=str(user_id),
            now=invitation_now(),
            allowed_domains=settings.google_workspace_hds,
        )
    # Ya fuera de `session.begin()`: el reclamo confirmo.
    outcome = await send_claimed_invitation(
        mailer=mailer,
        sm=sm,
        claims=claims,
        claim=claim,
        app_url=settings.frontend_origin,
        via="resend",
    )
    return ResendInvitationResponse(
        status=outcome.status, error=None if outcome.error is None else outcome.error.value
    )


@router.get(
    "/users/directory",
    response_model=ListUsersDirectoryResponse,
    summary="List active users as {id, display_name, email} — recipient picker",
    tags=["users"],
    responses={401: {"model": ProblemDetail, "description": "Not authenticated"}},
)
async def list_users_directory(
    purpose: Literal["directory", "share_recipients"] = Query(
        "directory",
        description=(
            "`share_recipients` filters the payload server-side to the caller's own "
            "area and level — the share modal's recipient search (UC-R3)."
        ),
    ),
    claims: Claims = Depends(get_current_claims),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListUsersDirectoryResponse:
    """spec api-endpoints §get-users-directory-solo-autenticado-sin-datos-sensibles (R10).

    Authenticated only — deliberately NOT ``require()`` nor ``require_org()``:
    a Miembro must be able to pick a share recipient, so this cannot demand
    ADMIN, and it must never be confused with ``GET /users`` (see module
    docstring). ``UserDirectoryItem`` declares ONLY id/display_name/email —
    role, status and idp_subject are omitted BY CONSTRUCTION, not by
    discipline.

    ``purpose`` IS A MODE, NOT A FLAG, AND IT DEFAULTS TO THE OLD BEHAVIOUR.
    The delta writes the requirement as conditional — *"el directorio MUST
    filtrarse server-side por Area y Nivel del llamante CUANDO se lo usa para
    elegir destinatario"* — and keeps its two pre-existing scenarios ("any
    authenticated user gets 200", "the payload omits role/status/idp_subject")
    unchanged. Filtering unconditionally would have quietly rewritten both:
    the second one uses "un token valido cualquiera", and an Admin caller has
    no Nivel, so under an unconditional filter that test would assert over an
    EMPTY list and pass while verifying nothing.

    ``Literal`` and not ``str``: an unknown value is a 422 from FastAPI rather
    than a silent fall-through to the unfiltered branch. A typo in the query
    string MUST NOT be the way the full directory leaks.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        if purpose == "share_recipients":
            rows = (
                await conn.execute(_DIRECTORY_SHARE_RECIPIENTS_SQL, {"caller_id": claims.sub})
            ).all()
        else:
            rows = (await conn.execute(_DIRECTORY_SQL)).all()

    return ListUsersDirectoryResponse(
        users=[
            UserDirectoryItem(
                id=str(row.id), display_name=str(row.display_name), email=str(row.email)
            )
            for row in rows
        ]
    )
