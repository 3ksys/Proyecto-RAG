"""Router for the Roles y Permisos write surface (PR6-B-BE, 6 units).

Spec: api-endpoints
  §put-content-access-otorga-o-revoca-una-celda-de-un-nivel (B-BE.1)
  §put-content-access-del-admin-otorga-o-revoca-una-celda (B-BE.2)
  §put-platform-permissions-de-un-nivel (B-BE.3)
  §put-admin-permissions-globales-al-rol (B-BE.4)
  §get-configuracion-de-un-nivel (B-BE.5)
  §get-permisos-de-administracion (B-BE.6)

    PUT /areas/{area_id}/levels/{level_number}/content-access/{target_area_id}/{sensitivity}
    PUT /admin/content-access/{target_area_id}/{sensitivity}
    PUT /areas/{area_id}/levels/{level_number}/platform-permissions
    PUT /admin/permissions
    GET /areas/{area_id}/levels/{level_number}
    GET /admin/permissions

ONE GATE FOR FIVE OF THE SIX, A DIFFERENT ONE FOR THE SIXTH
--------------------------------------------------------------
Every endpoint here EXCEPT ``GET /admin/permissions`` authorizes with
``require_org(configurar_roles_y_permisos)`` (D5's own minimum permission).
``GET /admin/permissions`` MUST NOT require it: the whole point of the
minimum is that an Admin who unchecked everything else can still reach the
screen that lets them re-enable it. Requiring ``configurar_roles_y_permisos``
to READ that screen would reopen exactly the total lockout the minimum
exists to prevent (`get-permisos-de-administracion`, the requirement's own
prose). It is therefore NOT protected by ``require_org()`` — a plain
``is_admin`` check, inline, is the correct decision here, and is declared as
such in ``tests/unit/test_require_dependency.py``'s reasoned allowlist rather
than misusing a factory whose contract does not fit.

WHY THIS FILE AND NOT ``areas.py``
-------------------------------------
``areas.py`` owns the Area/Subarea/Folder CRUD surface (PR6-A-BE). This
surface writes to a DIFFERENT pair of tables (`level_area_access`,
`platform_permission_grants`) under a DIFFERENT permission
(`configurar_roles_y_permisos` vs `crear_editar_eliminar_areas` /
`crear_editar_subareas` / `vincular_carpetas_drive`) and answers a different
screen (`roles-permissions`, not `areas`). Splitting keeps each router's
blast radius aligned with its own gate.

HEXAGONAL BOUNDARY: same as ``areas.py`` — this module lives in ``api/``, the
composition root, and talks to Postgres directly via the shared sessionmaker
+ ``set_tenant_guc``. No port/adapter: it is direct SQL, same pattern already
established for the sibling router.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies.rbac import require_org
from mobeats_kb.api.middleware.auth import get_current_access_profile, get_current_claims
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.roles_permissions import (
    AdminPermissionsRequest,
    AdminPermissionsResponse,
    ContentAccessRequest,
    ContentAccessResponse,
    GetLevelConfigResponse,
    OtherAreaAccessOut,
    PlatformPermissionsRequest,
    PlatformPermissionsResponse,
    PlatformPermissionsState,
    SensitivityAccessState,
)
from mobeats_kb.application.services.access_resolution import (
    resolve_admin_permissions,
    resolve_platform_permissions,
)
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    PLATFORM_PERMISSION_KEYS,
    SENSITIVITY_BY_MATRIX_CODE,
    MatrixSensitivityCode,
    Sensitivity,
)
from mobeats_kb.infrastructure.persistence.postgres.integrity_errors import (
    is_foreign_key_violation_of,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile

router = APIRouter()

_CONFIGURE_ROLES = "configurar_roles_y_permisos"

_AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ProblemDetail, "description": "Not authenticated"},
    403: {
        "model": ProblemDetail,
        "description": "Forbidden — el llamante no tiene `configurar_roles_y_permisos`",
    },
}

_OTHER_AREAS_PAGE_SIZE = 20

# ---------------------------------------------------------------------------
# SQL — reads shared by more than one handler
# ---------------------------------------------------------------------------

_SELECT_AREA_SQL = text("SELECT id, name FROM areas WHERE id = :id")
_SELECT_LEVEL_BY_AREA_AND_NUMBER_SQL = text(
    "SELECT id, area_id FROM area_levels WHERE area_id = :area_id AND level_number = :number"
)

# level_area_access — level subject
_INSERT_LEVEL_ACCESS_SQL = text(
    "INSERT INTO level_area_access "
    "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
    "VALUES (:id, :org_id, 'level', :level_id, :area_id, :sensitivity) "
    "ON CONFLICT (subject_level_id, area_id, sensitivity) WHERE subject_level_id IS NOT NULL "
    "DO NOTHING"
)
_DELETE_LEVEL_ACCESS_SQL = text(
    "DELETE FROM level_area_access "
    "WHERE subject_level_id = :level_id AND area_id = :area_id AND sensitivity = :sensitivity"
)

# level_area_access — admin subject (global, no per-user row)
_INSERT_ADMIN_ACCESS_SQL = text(
    "INSERT INTO level_area_access "
    "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
    "VALUES (:id, :org_id, 'admin', NULL, :area_id, :sensitivity) "
    "ON CONFLICT (org_id, area_id, sensitivity) WHERE subject_kind = 'admin' "
    "DO NOTHING"
)
_DELETE_ADMIN_ACCESS_SQL = text(
    "DELETE FROM level_area_access "
    "WHERE subject_kind = 'admin' AND org_id = :org_id "
    "AND area_id = :area_id AND sensitivity = :sensitivity"
)

# platform_permission_grants — level subject
_INSERT_LEVEL_PERMISSION_SQL = text(
    "INSERT INTO platform_permission_grants "
    "(id, org_id, subject_kind, subject_level_id, permission_key) "
    "VALUES (:id, :org_id, 'level', :level_id, :key) "
    "ON CONFLICT (subject_level_id, permission_key) WHERE subject_level_id IS NOT NULL "
    "DO NOTHING"
)
_DELETE_LEVEL_PERMISSION_SQL = text(
    "DELETE FROM platform_permission_grants WHERE subject_level_id = :level_id AND "
    "permission_key = :key"
)
_SELECT_LEVEL_PERMISSIONS_SQL = text(
    "SELECT permission_key FROM platform_permission_grants WHERE subject_level_id = :level_id"
)

# platform_permission_grants — admin subject (global)
_INSERT_ADMIN_PERMISSION_SQL = text(
    "INSERT INTO platform_permission_grants "
    "(id, org_id, subject_kind, subject_level_id, permission_key) "
    "VALUES (:id, :org_id, 'admin', NULL, :key) "
    "ON CONFLICT (org_id, permission_key) WHERE subject_kind = 'admin' "
    "DO NOTHING"
)
_DELETE_ADMIN_PERMISSION_SQL = text(
    "DELETE FROM platform_permission_grants "
    "WHERE subject_kind = 'admin' AND org_id = :org_id AND permission_key = :key"
)

# GET /areas/{area_id}/levels/{level_number} — the Level plus its area's name,
# in ONE lookup. The screen titles itself with that name; it cannot read it from
# `GET /areas/{id}`, which is gated by the uncheckable `crear_editar_eliminar_areas`.
_SELECT_LEVEL_WITH_AREA_NAME_SQL = text(
    "SELECT al.id, a.name AS area_name FROM area_levels al "
    "JOIN areas a ON a.id = al.area_id "
    "WHERE al.area_id = :area_id AND al.level_number = :number"
)

# GET /areas/{area_id}/levels/{level_number} — own-area access
_SELECT_LEVEL_OWN_ACCESS_SQL = text(
    "SELECT sensitivity FROM level_area_access "
    "WHERE subject_level_id = :level_id AND area_id = :area_id"
)

# GET /areas/{area_id}/levels/{level_number} — paginated "other areas" table.
# LEFT JOIN so every OTHER area appears even with zero grants (a fresh Level
# has none): the table renders every area with its checkboxes, mostly unchecked,
# not just the ones this Level already reaches.
_SELECT_OTHER_AREAS_PAGE_SQL = text(
    "SELECT a.id AS area_id, a.name AS area_name, "
    "COALESCE(array_agg(laa.sensitivity) FILTER (WHERE laa.sensitivity IS NOT NULL), "
    "ARRAY[]::text[]) AS sensitivities "
    "FROM areas a "
    "LEFT JOIN level_area_access laa "
    "  ON laa.area_id = a.id AND laa.subject_level_id = :level_id "
    "WHERE a.id != :area_id "
    "AND (CAST(:search_pattern AS text) IS NULL OR a.name ILIKE :search_pattern) "
    "GROUP BY a.id, a.name "
    "ORDER BY a.name "
    "LIMIT :limit OFFSET :offset"
)
_COUNT_OTHER_AREAS_SQL = text(
    "SELECT COUNT(*) FROM areas a "
    "WHERE a.id != :area_id "
    "AND (CAST(:search_pattern AS text) IS NULL OR a.name ILIKE :search_pattern)"
)


#: The foreign keys whose violation at INSERT means "a row this write references
#: was deleted after we read it": ``DELETE /areas/{area_id}`` committed between
#: the unlocked SELECTs and the INSERT, or while the INSERT's foreign-key check
#: waited on its ``FOR UPDATE``. Names assigned by Postgres (``b5c6d7e8f9a0``);
#: the race tests of ``test_area_deletion.py`` prove they match the real
#: database. Locking the SELECTs instead (``FOR KEY SHARE``) was rejected: for
#: an own-area target it deadlocks against the delete, which locks the Area
#: before its Levels while this write would lock the Level before the Area.
_VANISHED_LEVEL_ACCESS_REFERENCES = frozenset(
    {
        "level_area_access_area_id_org_id_fkey",
        "level_area_access_subject_level_id_org_id_fkey",
    }
)
_VANISHED_PLATFORM_GRANT_REFERENCES = frozenset(
    {"platform_permission_grants_subject_level_id_org_id_fkey"}
)


def _sensitivity_from_path(sensitivity: MatrixSensitivityCode) -> Sensitivity:
    """Resolve an already-validated `P`/`R`/`C` path segment.

    The path param is typed ``MatrixSensitivityCode`` (a ``Literal``), so any
    other value is a 422 from edge validation that names the field -- the same
    contract as `PUT .../folders/{sensitivity}/link`.
    """
    return SENSITIVITY_BY_MATRIX_CODE[sensitivity]


def _access_state(sensitivities: set[str]) -> SensitivityAccessState:
    return SensitivityAccessState(
        publico_interno=Sensitivity.PUBLICO_INTERNO.value in sensitivities,
        restringido=Sensitivity.RESTRINGIDO.value in sensitivities,
        confidencial=Sensitivity.CONFIDENCIAL.value in sensitivities,
    )


def _platform_state(granted_keys: set[str]) -> PlatformPermissionsState:
    granted = resolve_platform_permissions(granted_keys=granted_keys)
    return PlatformPermissionsState(**{key: key in granted for key in PLATFORM_PERMISSION_KEYS})


def _admin_state(granted_keys: set[str]) -> AdminPermissionsResponse:
    granted = resolve_admin_permissions(granted_keys=granted_keys, is_admin=True)
    return AdminPermissionsResponse(**{key: key in granted for key in ADMIN_PERMISSION_KEYS})


# ---------------------------------------------------------------------------
# B-BE.1 — PUT content-access of a Level
# ---------------------------------------------------------------------------


@router.put(
    "/areas/{area_id}/levels/{level_number}/content-access/{target_area_id}/{sensitivity}",
    response_model=ContentAccessResponse,
    summary="Grant or revoke one content-access cell of a Level",
    tags=["roles-permissions"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such area/level/target area"},
        422: {"model": ProblemDetail, "description": "sensitivity must be one of P, R, C"},
    },
)
async def put_level_content_access(
    area_id: uuid.UUID,
    level_number: int,
    target_area_id: uuid.UUID,
    sensitivity: MatrixSensitivityCode,
    body: ContentAccessRequest,
    claims: Claims = Depends(require_org(_CONFIGURE_ROLES)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ContentAccessResponse:
    """spec api-endpoints §put-content-access-otorga-o-revoca-una-celda-de-un-nivel."""
    sensitivity_enum = _sensitivity_from_path(sensitivity)

    # `try` OUTSIDE `session.begin()`: when the `except` runs the transaction
    # has already rolled back, so nothing was written.
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            level = (
                await conn.execute(
                    _SELECT_LEVEL_BY_AREA_AND_NUMBER_SQL,
                    {"area_id": str(area_id), "number": level_number},
                )
            ).first()
            if level is None:
                raise HTTPException(404, detail="No such area/level.")
            target = (await conn.execute(_SELECT_AREA_SQL, {"id": str(target_area_id)})).first()
            if target is None:
                raise HTTPException(404, detail="No such target area.")

            params = {
                "id": str(uuid.uuid4()),
                "org_id": claims.org_id,
                "level_id": str(level.id),
                "area_id": str(target_area_id),
                "sensitivity": sensitivity_enum.value,
            }
            if body.granted:
                await conn.execute(_INSERT_LEVEL_ACCESS_SQL, params)
            else:
                await conn.execute(
                    _DELETE_LEVEL_ACCESS_SQL,
                    {
                        "level_id": str(level.id),
                        "area_id": str(target_area_id),
                        "sensitivity": sensitivity_enum.value,
                    },
                )
    except IntegrityError as exc:
        if not is_foreign_key_violation_of(exc, _VANISHED_LEVEL_ACCESS_REFERENCES):
            raise  # an unforeseen integrity defect: a legitimate 500
        raise HTTPException(404, detail="No such area/level/target area.") from exc

    return ContentAccessResponse(
        area_id=str(target_area_id), sensitivity=sensitivity_enum.value, granted=body.granted
    )


# ---------------------------------------------------------------------------
# B-BE.2 — PUT content-access of the Admin (global to the role)
# ---------------------------------------------------------------------------


@router.put(
    "/admin/content-access/{target_area_id}/{sensitivity}",
    response_model=ContentAccessResponse,
    summary="Grant or revoke one content-access cell of the Admin role (global)",
    tags=["roles-permissions"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such target area"},
        422: {"model": ProblemDetail, "description": "sensitivity must be one of P, R, C"},
    },
)
async def put_admin_content_access(
    target_area_id: uuid.UUID,
    sensitivity: MatrixSensitivityCode,
    body: ContentAccessRequest,
    claims: Claims = Depends(require_org(_CONFIGURE_ROLES)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ContentAccessResponse:
    """spec api-endpoints §put-content-access-del-admin-otorga-o-revoca-una-celda.

    Writes `subject_kind = 'admin'`, `subject_level_id = NULL` — there is no
    per-user row to target, which IS the mechanism that makes this global to
    every administrator at once (`level-access-grants`
    §el-admin-es-un-sujeto-de-la-misma-tabla-de-grants).
    """
    sensitivity_enum = _sensitivity_from_path(sensitivity)

    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            target = (await conn.execute(_SELECT_AREA_SQL, {"id": str(target_area_id)})).first()
            if target is None:
                raise HTTPException(404, detail="No such target area.")

            params = {
                "id": str(uuid.uuid4()),
                "org_id": claims.org_id,
                "area_id": str(target_area_id),
                "sensitivity": sensitivity_enum.value,
            }
            if body.granted:
                await conn.execute(_INSERT_ADMIN_ACCESS_SQL, params)
            else:
                await conn.execute(
                    _DELETE_ADMIN_ACCESS_SQL,
                    {
                        "org_id": claims.org_id,
                        "area_id": str(target_area_id),
                        "sensitivity": sensitivity_enum.value,
                    },
                )
    except IntegrityError as exc:
        if not is_foreign_key_violation_of(exc, _VANISHED_LEVEL_ACCESS_REFERENCES):
            raise  # an unforeseen integrity defect: a legitimate 500
        raise HTTPException(404, detail="No such target area.") from exc

    return ContentAccessResponse(
        area_id=str(target_area_id), sensitivity=sensitivity_enum.value, granted=body.granted
    )


# ---------------------------------------------------------------------------
# B-BE.3 — PUT platform-permissions of a Level
# ---------------------------------------------------------------------------


@router.put(
    "/areas/{area_id}/levels/{level_number}/platform-permissions",
    response_model=PlatformPermissionsResponse,
    summary="Set the exact 5 platform permissions of a Level",
    tags=["roles-permissions"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such area/level"},
        422: {"model": ProblemDetail, "description": "Body MUST have exactly the 5 keys"},
    },
)
async def put_level_platform_permissions(
    area_id: uuid.UUID,
    level_number: int,
    body: PlatformPermissionsRequest,
    claims: Claims = Depends(require_org(_CONFIGURE_ROLES)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> PlatformPermissionsResponse:
    """spec api-endpoints §put-platform-permissions-de-un-nivel.

    `extra="forbid"` on `PlatformPermissionsRequest` already rejects an
    incomplete body (a missing required key is a 422 from Pydantic) and any
    admin-axis key (an unknown field for this model) — no extra runtime check
    needed for either of the requirement's two 422 scenarios.
    """
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            level = (
                await conn.execute(
                    _SELECT_LEVEL_BY_AREA_AND_NUMBER_SQL,
                    {"area_id": str(area_id), "number": level_number},
                )
            ).first()
            if level is None:
                raise HTTPException(404, detail="No such area/level.")

            for key in PLATFORM_PERMISSION_KEYS:
                value = getattr(body, key)
                params = {
                    "id": str(uuid.uuid4()),
                    "org_id": claims.org_id,
                    "level_id": str(level.id),
                    "key": key,
                }
                if value:
                    await conn.execute(_INSERT_LEVEL_PERMISSION_SQL, params)
                else:
                    await conn.execute(
                        _DELETE_LEVEL_PERMISSION_SQL, {"level_id": str(level.id), "key": key}
                    )

            rows = (
                await conn.execute(_SELECT_LEVEL_PERMISSIONS_SQL, {"level_id": str(level.id)})
            ).all()
    except IntegrityError as exc:
        if not is_foreign_key_violation_of(exc, _VANISHED_PLATFORM_GRANT_REFERENCES):
            raise  # an unforeseen integrity defect: a legitimate 500
        raise HTTPException(404, detail="No such area/level.") from exc

    granted_keys = {row.permission_key for row in rows}
    state = _platform_state(granted_keys)
    return PlatformPermissionsResponse(**state.model_dump())


# ---------------------------------------------------------------------------
# B-BE.4 — PUT admin-permissions (global to the role)
# ---------------------------------------------------------------------------


@router.put(
    "/admin/permissions",
    response_model=AdminPermissionsResponse,
    summary="Set the 5 destildable admin permissions — global to the Admin role",
    tags=["roles-permissions"],
    responses={
        **_AUTH_RESPONSES,
        422: {"model": ProblemDetail, "description": "Body MUST NOT name the minimum permission"},
    },
)
async def put_admin_permissions(
    body: AdminPermissionsRequest,
    claims: Claims = Depends(require_org(_CONFIGURE_ROLES)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> AdminPermissionsResponse:
    """spec api-endpoints §put-admin-permissions-globales-al-rol.

    `AdminPermissionsRequest` has NO field for `MINIMUM_ADMIN_PERMISSION_KEY`
    (design D5) — naming it is therefore an unknown key, rejected by
    `extra="forbid"` as 422 BEFORE this handler ever runs. The minimum is
    NEVER written to `platform_permission_grants`: `resolve_admin_permissions`
    adds it back unconditionally when reading, which is the sole reason a
    row for it never needs to exist.
    """
    _writable_keys = tuple(k for k in ADMIN_PERMISSION_KEYS if hasattr(body, k))
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

        for key in _writable_keys:
            value = getattr(body, key)
            params = {"id": str(uuid.uuid4()), "org_id": claims.org_id, "key": key}
            if value:
                await conn.execute(_INSERT_ADMIN_PERMISSION_SQL, params)
            else:
                await conn.execute(
                    _DELETE_ADMIN_PERMISSION_SQL, {"org_id": claims.org_id, "key": key}
                )

    return AdminPermissionsResponse(
        **{key: getattr(body, key) for key in _writable_keys},
        configurar_roles_y_permisos=True,
    )


# ---------------------------------------------------------------------------
# B-BE.5 — GET the whole config screen of a Level
# ---------------------------------------------------------------------------


@router.get(
    "/areas/{area_id}/levels/{level_number}",
    response_model=GetLevelConfigResponse,
    summary="Read a Level's platform permissions, own-area access, and other-areas table",
    tags=["roles-permissions"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such area/level"},
    },
)
async def get_level_config(
    area_id: uuid.UUID,
    level_number: int,
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    claims: Claims = Depends(require_org(_CONFIGURE_ROLES)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> GetLevelConfigResponse:
    """spec api-endpoints §get-configuracion-de-un-nivel."""
    search_pattern = f"%{search}%" if search else None
    offset = (page - 1) * _OTHER_AREAS_PAGE_SIZE

    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

        level = (
            await conn.execute(
                _SELECT_LEVEL_WITH_AREA_NAME_SQL,
                {"area_id": str(area_id), "number": level_number},
            )
        ).first()
        if level is None:
            raise HTTPException(404, detail="No such area/level.")

        permission_rows = (
            await conn.execute(_SELECT_LEVEL_PERMISSIONS_SQL, {"level_id": str(level.id)})
        ).all()
        own_access_rows = (
            await conn.execute(
                _SELECT_LEVEL_OWN_ACCESS_SQL,
                {"level_id": str(level.id), "area_id": str(area_id)},
            )
        ).all()
        other_rows = (
            await conn.execute(
                _SELECT_OTHER_AREAS_PAGE_SQL,
                {
                    "level_id": str(level.id),
                    "area_id": str(area_id),
                    "search_pattern": search_pattern,
                    "limit": _OTHER_AREAS_PAGE_SIZE,
                    "offset": offset,
                },
            )
        ).all()
        total = (
            await conn.execute(
                _COUNT_OTHER_AREAS_SQL,
                {"area_id": str(area_id), "search_pattern": search_pattern},
            )
        ).scalar_one()

    granted_keys = {row.permission_key for row in permission_rows}
    own_sensitivities = {row.sensitivity for row in own_access_rows}

    other_areas = [
        OtherAreaAccessOut(
            area_id=str(row.area_id),
            area_name=str(row.area_name),
            access=_access_state(set(row.sensitivities)),
        )
        for row in other_rows
    ]

    return GetLevelConfigResponse(
        level_id=str(level.id),
        area_id=str(area_id),
        area_name=str(level.area_name),
        level_number=level_number,
        platform_permissions=_platform_state(granted_keys),
        own_access=_access_state(own_sensitivities),
        other_areas=other_areas,
        page=page,
        page_size=_OTHER_AREAS_PAGE_SIZE,
        total=int(total),
    )


# ---------------------------------------------------------------------------
# B-BE.6 — GET /admin/permissions — Admin-subject-only, NOT require_org()
# ---------------------------------------------------------------------------


@router.get(
    "/admin/permissions",
    response_model=AdminPermissionsResponse,
    summary="Read the 6 admin permissions — reachable by any Admin, no named permission required",
    tags=["roles-permissions"],
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {"model": ProblemDetail, "description": "Forbidden — el llamante no es Admin"},
    },
)
async def get_admin_permissions(
    claims: Claims = Depends(get_current_claims),
    profile: AccessProfile = Depends(get_current_access_profile),
) -> AdminPermissionsResponse:
    """spec api-endpoints §get-permisos-de-administracion.

    DELIBERATELY NOT `require_org(configurar_roles_y_permisos)`: the whole
    point of the minimum permission (design D5) is that an Admin who
    unchecked every OTHER admin permission still has a way back into this
    screen. Gating the READ with the same named permission the WRITE uses
    would make the minimum meaningless — an Admin who disabled everything
    else would also lock themselves out of re-enabling it. `is_admin` alone
    is the correct — and the ONLY — condition; no `collection_ids` or
    per-permission check belongs here (§6.4, admin is a subject axis, not a
    collection axis).

    `profile.admin_permissions` is ALREADY the output of
    `resolve_admin_permissions` (`infrastructure/persistence/postgres/
    identity_adapter.py`), which unconditionally includes the minimum for
    any Admin — no second DB read needed here, this handler only re-shapes
    the tuple the request already resolved.
    """
    del claims  # required to force get_current_claims to run; not read directly
    if not profile.is_admin:
        raise ForbiddenError("Forbidden")

    granted = set(profile.admin_permissions)
    return AdminPermissionsResponse(**{key: key in granted for key in ADMIN_PERMISSION_KEYS})
