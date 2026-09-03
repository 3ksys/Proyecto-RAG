"""Router for the three ``/users`` routes (design §7 S3/S3b, spec api-endpoints).

    GET  /users            — admin management listing (require_org(ADMIN))
    POST /users             — create a pending user + grant (require_org(ADMIN))
    GET  /users/directory   — recipient picker (authenticated only, R10)

TWO SURFACES, TWO AUTHORIZATION LEVELS — MECHANICAL SEPARATION, NOT A SHARED
PARAMETER (design §7 S3b)
-----------------------------------------------------------------------------
``GET /users`` and ``GET /users/directory`` are separate endpoints with
separate FastAPI dependencies on purpose. A single endpoint gated by a query
parameter (e.g. ``?purpose=recipients``) that changes the authorization level
is exactly the kind of branch a future refactor deletes without noticing —
the two endpoints below cannot be collapsed into one by a mechanical change,
they would have to be deliberately merged AND have someone re-derive the
authorization split by hand. Same "molde" as ``GET /projects``
(``api/routers/projects.py``) for the directory: authenticated, not nested
under a project_id, so it does not touch the ``require()`` guardrail either.

``GET /users`` and ``POST /users`` are NOT nested under ``/projects/{project_id}``
— they are org-scoped resources, so
``require_org("crear_editar_desactivar_usuarios")`` is what
authorizes them; nesting under a project would be a category error (design
§7 S3's "Colisión con el test guardián" table — nesting is the REJECTED option).

HEXAGONAL BOUNDARY: this module is in ``api/`` — the composition root — so it
MAY talk directly to the database via the shared sessionmaker + set_tenant_guc,
same pattern as ``api/routers/projects.py`` and ``api/routers/conversations.py``.
There is no dedicated port/adapter for ``users`` yet — the handlers below are
the first and only writers/readers of that table outside ``identity_adapter.py``
and the CLI scripts, and the queries are simple enough (no scope-resolution
logic) that a bespoke repository would be one extra layer with a single caller
each. (This used to say ``users``/``role_grants``: PR2b dropped that table, and
this module no longer touches it at all.)
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Row, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies.rbac import require_org
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.users import (
    CreateUserRequest,
    CreateUserResponse,
    ListUsersDirectoryResponse,
    ListUsersResponse,
    UserDirectoryItem,
    UserManagementItem,
    UserSubjectOut,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims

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
           ar.name                          AS area_name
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
# Devuelve una fila con las dos areas resueltas; el handler compara. Un `level_id`
# o `subarea_id` inexistente da 0 filas, que tambien es 422 (y no 500 por FK).
_SUBJECT_COHERENCE_SQL = text(
    """
    SELECT lv.area_id AS level_area_id, lv.level_number, lv.alias AS level_alias,
           sa.area_id AS subarea_area_id, sa.name AS subarea_name,
           ar.name AS area_name
      FROM area_levels lv
      JOIN subareas sa ON sa.id = :subarea_id
      JOIN areas    ar ON ar.id = :area_id
     WHERE lv.id = :level_id
    """
)
_INSERT_USER_SQL = text(
    "INSERT INTO users (id, org_id, email, display_name, status, "
    "is_admin, level_id, subarea_id) "
    "VALUES (:id, :org_id, :email, :display_name, 'pending', "
    ":is_admin, :level_id, :subarea_id)"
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
_DIRECTORY_SQL = text(
    "SELECT id, display_name, email FROM users WHERE status = 'active' ORDER BY display_name"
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

    items = [
        UserManagementItem(
            id=str(row.id),
            email=str(row.email),
            display_name=str(row.display_name),
            status=str(row.status),
            subject=_subject_of(row),
        )
        for row in user_rows
    ]
    return ListUsersResponse(users=items)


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
                "area/subarea/level, a member missing one of the three, or a "
                "level and subarea that do not belong to the declared area"
            ),
        },
    },
)
async def create_user(
    body: CreateUserRequest,
    claims: Claims = Depends(require_org("crear_editar_desactivar_usuarios")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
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
    """
    display_name = f"{body.first_name.strip()} {body.last_name.strip()}"
    user_id = str(uuid.uuid4())
    subject = UserSubjectOut(is_admin=True)
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            if not body.is_admin:
                subject = await _verified_member_subject(conn, body)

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
                },
            )
    except IntegrityError as exc:
        # Belt-and-suspenders for a concurrent duplicate-email INSERT that
        # slips past the pre-check SELECT above — MUST still be 409, never a
        # 500 leaking a raw constraint-violation traceback.
        raise HTTPException(409, detail=_DUPLICATE_EMAIL_DETAIL) from exc

    return CreateUserResponse(
        id=user_id,
        email=body.email,
        display_name=display_name,
        status="pending",
        subject=subject,
    )


async def _verified_member_subject(
    conn: AsyncConnection, body: CreateUserRequest
) -> UserSubjectOut:
    """Resolver y VERIFICAR el sujeto de un Miembro contra la base.

    Lo que las constraints ya cubren y esto NO repite: las FKs compuestas
    ``(level_id, org_id)`` y ``(subarea_id, org_id)`` garantizan que el Nivel y
    la Sub-area son de la organizacion del llamante.

    Lo que NINGUNA constraint cubre, y por eso existe esta funcion:
    ``area_levels`` y ``subareas`` apuntan a ``areas`` por SEPARADO, asi que un
    alta con el Nivel 2 de Tecnologia y la Sub-area de Marketing pasa las dos
    FKs y queda una fila cuyo sujeto no significa nada. Se rechaza con 422, no
    con 500: el cuerpo es incoherente, no el servidor.

    Devuelve el sujeto YA RESUELTO (con los nombres del area y de la sub-area, y
    el numero del Nivel) para que la respuesta del alta tenga la misma forma que
    una fila del listado sin pagar un segundo request. La alternativa —devolver
    solo los ids que el cliente ya mando— dejaria al cliente adivinando si el
    servidor entendio lo mismo que el.
    """
    row = (
        await conn.execute(
            _SUBJECT_COHERENCE_SQL,
            {
                "level_id": body.level_id,
                "subarea_id": body.subarea_id,
                "area_id": body.area_id,
            },
        )
    ).first()
    if row is None:
        # 0 filas = alguno de los tres ids no existe (o no es visible bajo RLS,
        # que para el llamante es lo mismo). 422 y no 404: lo que esta mal es el
        # cuerpo, y un 404 sobre `POST /users` diria que el endpoint no existe.
        raise HTTPException(422, detail="unknown area, subarea or level")
    if str(row.level_area_id) != body.area_id or str(row.subarea_area_id) != body.area_id:
        raise HTTPException(
            422,
            detail="the level and the subarea must both belong to the declared area",
        )
    return UserSubjectOut(
        is_admin=False,
        area_id=body.area_id,
        area_name=str(row.area_name),
        subarea_id=body.subarea_id,
        subarea_name=str(row.subarea_name),
        level_id=body.level_id,
        level_number=int(row.level_number),
        level_alias=_as_str(row.level_alias),
    )


@router.get(
    "/users/directory",
    response_model=ListUsersDirectoryResponse,
    summary="List active users as {id, display_name, email} — recipient picker",
    tags=["users"],
    responses={401: {"model": ProblemDetail, "description": "Not authenticated"}},
)
async def list_users_directory(
    claims: Claims = Depends(get_current_claims),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListUsersDirectoryResponse:
    """spec api-endpoints §get-users-directory-solo-autenticado-sin-datos-sensibles (R10).

    Authenticated only — deliberately NOT ``require()`` nor ``require_org()``:
    a viewer must be able to pick a share recipient, so this cannot demand
    ADMIN, and it must never be confused with ``GET /users`` (see module
    docstring). ``UserDirectoryItem`` declares ONLY id/display_name/email —
    role, status and idp_subject are omitted BY CONSTRUCTION, not by
    discipline.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        rows = (await conn.execute(_DIRECTORY_SQL)).all()

    return ListUsersDirectoryResponse(
        users=[
            UserDirectoryItem(
                id=str(row.id), display_name=str(row.display_name), email=str(row.email)
            )
            for row in rows
        ]
    )
