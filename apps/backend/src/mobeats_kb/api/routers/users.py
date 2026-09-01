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
— they are org-scoped resources, so ``require_org(Action.ADMIN)`` is what
authorizes them; nesting under a project would be a category error (design
§7 S3's "Colisión con el test guardián" table — nesting is the REJECTED option).

HEXAGONAL BOUNDARY: this module is in ``api/`` — the composition root — so it
MAY talk directly to the database via the shared sessionmaker + set_tenant_guc,
same pattern as ``api/routers/projects.py`` and ``api/routers/conversations.py``.
There is no dedicated port/adapter for ``users``/``role_grants`` yet — the two
handlers below are the first and only writers/readers of those tables outside
``identity_adapter.py`` and the CLI scripts, and the queries are simple enough
(no scope-resolution logic) that a bespoke repository would be one extra layer
with a single caller each.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies.rbac import require_org
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.users import (
    CreateUserRequest,
    CreateUserResponse,
    ListUsersDirectoryResponse,
    ListUsersResponse,
    RoleGrantOut,
    UserDirectoryItem,
    UserManagementItem,
)
from mobeats_kb.application.services.rbac import Action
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

_LIST_USERS_SQL = text("SELECT id, email, display_name, status FROM users ORDER BY email")
# area_id (identity-authz-and-areas S4, already shipped ahead of this batch on
# this branch) is read alongside collection_id — exactly one of the two is
# non-NULL per row for scope_type in {'area', 'collection'} (role_grants_scope_shape),
# never both. Reading only collection_id here would silently misreport every
# area-scoped grant as scope_id=None.
_GRANTS_FOR_USERS_SQL = text(
    "SELECT user_id, scope_type, collection_id, area_id, role FROM role_grants "
    "WHERE user_id = ANY(:user_ids)"
)
_EXISTING_EMAIL_SQL = text("SELECT id FROM users WHERE email = :email")
_INSERT_USER_SQL = text(
    "INSERT INTO users (id, org_id, email, display_name, status) "
    "VALUES (:id, :org_id, :email, :display_name, 'pending')"
)
# `granted_via` va EXPLÍCITO, aunque el DEFAULT de la columna diera el mismo valor.
#
# Dos razones, y la segunda es la que importa. La primera: `design.md` D3 y el docstring
# de la migración `f3a4b5c6d7e8` YA afirmaban que este INSERT lo escribe explícitamente,
# y no lo hacía — una contradicción entre prosa y código que `sdd-verify` encontró, y que
# se cierra volviendo la prosa verdadera en vez de corrigiéndola a la baja.
#
# La segunda: apoyarse en un DEFAULT para un valor de PROCEDENCIA es frágil de una manera
# silenciosa. Si algún día el DEFAULT cambia, este endpoint cambia de significado sin que
# nadie lo edite y sin que ningún test lo note. El valor que este escritor quiere decir es
# 'admin' porque un admin lo creó; decirlo es lo que lo hace independiente del default.
_INSERT_ORG_GRANT_SQL = text(
    "INSERT INTO role_grants (id, org_id, user_id, scope_type, role, granted_by, granted_via) "
    "VALUES (:grant_id, :org_id, :user_id, 'org', :role, :granted_by, 'admin')"
)
_DIRECTORY_SQL = text(
    "SELECT id, display_name, email FROM users WHERE status = 'active' ORDER BY display_name"
)


def _role_for_grants(grants: list[RoleGrantOut]) -> str:
    """The caller-facing 'role' summary for a management row (module docstring).

    Mirrors ``ResolvedIdentity.org_role``/``require_org()``'s own semantics:
    the ORG-scoped grant if one exists, never inferred from collection-scoped
    grants. ``"none"`` when the user holds no org-scoped grant at all — the
    same value ``RbacService.authorize_org`` falls back to internally.
    """
    for grant in grants:
        if grant.scope_type == "org":
            return grant.role
    return "none"


@router.get(
    "/users",
    response_model=ListUsersResponse,
    summary="List every user of the caller's organization, with role and status",
    tags=["users"],
    responses=_AUTH_RESPONSES,
)
async def list_users(
    claims: Claims = Depends(require_org(Action.ADMIN)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListUsersResponse:
    """spec api-endpoints §get-users-gestion-de-org-admin.

    Admin-only management listing — email, status, display_name, and every
    grant, per user. NEVER ``idp_subject`` (privacy-barred everywhere).
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        user_rows = (await conn.execute(_LIST_USERS_SQL)).all()
        user_ids = [row.id for row in user_rows]
        grant_rows = (
            (await conn.execute(_GRANTS_FOR_USERS_SQL, {"user_ids": user_ids})).all()
            if user_ids
            else []
        )

    grants_by_user: dict[str, list[RoleGrantOut]] = {str(uid): [] for uid in user_ids}
    for row in grant_rows:
        # Exactly one of collection_id/area_id is non-NULL for a non-org grant
        # (role_grants_scope_shape) — same "pick whichever is set" pattern
        # identity_adapter.py's _fetch_grants already uses.
        scope_id = row.collection_id if row.collection_id is not None else row.area_id
        grants_by_user.setdefault(str(row.user_id), []).append(
            RoleGrantOut(
                scope_type=str(row.scope_type),
                scope_id=str(scope_id) if scope_id is not None else None,
                role=str(row.role),
            )
        )

    items = [
        UserManagementItem(
            id=str(row.id),
            email=str(row.email),
            display_name=str(row.display_name),
            status=str(row.status),
            role=_role_for_grants(grants_by_user[str(row.id)]),
            grants=grants_by_user[str(row.id)],
        )
        for row in user_rows
    ]
    return ListUsersResponse(users=items)


@router.post(
    "/users",
    status_code=201,
    response_model=CreateUserResponse,
    summary="Create a pending user and its role grant",
    tags=["users"],
    responses={
        **_AUTH_RESPONSES,
        409: {"model": ProblemDetail, "description": "A user with this email already exists"},
        422: {"model": ProblemDetail, "description": "Invalid email or role"},
    },
)
async def create_user(
    body: CreateUserRequest,
    claims: Claims = Depends(require_org(Action.ADMIN)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> CreateUserResponse:
    """spec api-endpoints §post-users-crea-usuario-pending-con-rol.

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
    """
    display_name = body.email.split("@", 1)[0]
    user_id = str(uuid.uuid4())
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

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
                },
            )
            await conn.execute(
                _INSERT_ORG_GRANT_SQL,
                {
                    "grant_id": str(uuid.uuid4()),
                    "org_id": claims.org_id,
                    "user_id": user_id,
                    "role": body.role,
                    "granted_by": claims.sub,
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
        role=body.role,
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
