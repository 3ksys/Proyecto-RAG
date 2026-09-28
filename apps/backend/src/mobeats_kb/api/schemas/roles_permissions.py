"""Pydantic schemas for the Roles y Permisos write surface (PR6-B-BE, 6 units).

Spec: api-endpoints
  §put-content-access-otorga-o-revoca-una-celda-de-un-nivel (B-BE.1)
  §put-content-access-del-admin-otorga-o-revoca-una-celda (B-BE.2)
  §put-platform-permissions-de-un-nivel (B-BE.3)
  §put-admin-permissions-globales-al-rol (B-BE.4)
  §get-configuracion-de-un-nivel (B-BE.5)
  §get-permisos-de-administracion (B-BE.6)

WHY `extra="forbid"` ON BOTH WRITE REQUESTS
--------------------------------------------
The two write requests (platform permissions and admin permissions) declare
the exact catalog of ``domain/value_objects/access.py`` as REQUIRED fields.
An unknown key — or a key naming a permission from the OTHER subject's axis
(an admin key on the level endpoint, or `MINIMUM_ADMIN_PERMISSION_KEY` on the
admin endpoint) — MUST be rejected as 422, not silently dropped: silently
ignoring it would let a client believe it changed something it did not.

WHY `AdminPermissionsRequest` HAS 5 FIELDS AND THE RESPONSE HAS 6
--------------------------------------------------------------------
The minimum admin permission (`MINIMUM_ADMIN_PERMISSION_KEY`,
`configurar_roles_y_permisos`) is a CONSTANT of the resolver (design D5), never
a destildable row. The request schema therefore has NO field for it — there is
no way to even NAME it in the payload, which is what makes the guard
structural rather than a runtime check. The response, however, echoes the full
six-key catalog (the screen shows all six, the minimum visually disabled).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ContentAccessRequest(BaseModel):
    """``PUT .../content-access/...`` — the single field the endpoint accepts.

    `granted: true` MUST create the row if absent (idempotent no-op if
    present); `granted: false` MUST delete the row if present (idempotent
    no-op if absent). The row is NEVER written as `false` — see
    `level-access-grants` §MUST-NOT-materializarse-filas-en-false.
    """

    granted: bool


class ContentAccessResponse(BaseModel):
    """Echoes the (area, sensitivity) pair and the resulting state."""

    area_id: str
    sensitivity: str
    granted: bool


class PlatformPermissionsState(BaseModel):
    """The 5 platform permissions of `PLATFORM_PERMISSION_KEYS`, in catalog order.

    Shared shape between the PUT request and the PUT/GET responses: the write
    contract IS the read contract, so the three MUST agree on field names.
    """

    crear_proyectos: bool
    compartir_conversaciones: bool
    gestionar_fuentes_propias: bool
    marcar_no_relevante: bool
    ver_consumo: bool


class PlatformPermissionsRequest(PlatformPermissionsState):
    """``PUT .../platform-permissions`` — exactly the 5 keys, `extra="forbid"`.

    A body naming an admin permission (e.g. `configurar_roles_y_permisos`) is
    an UNKNOWN field for this model and is therefore rejected the same way as
    any other unrecognized key: 422, via Pydantic's own `extra="forbid"`, with
    no custom cross-axis check needed — the schema IS the guard (§6.4,
    sujetos disjuntos).
    """

    model_config = ConfigDict(extra="forbid")


class PlatformPermissionsResponse(PlatformPermissionsState):
    """The resulting state after the write — same 5 keys."""


class SensitivityAccessState(BaseModel):
    """The 3 fixed sensitivities of an Area (D9), as independent booleans.

    No hierarchy (§3): `restringido: true` does NOT imply `publico_interno:
    true`. Fresh state (no rows) is all `false` — the fail-closed default of
    `level_area_access`.
    """

    publico_interno: bool
    restringido: bool
    confidencial: bool


class OtherAreaAccessOut(BaseModel):
    """One row of the paginated "other areas" table (`areas-folders-levels`
    §la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas`).
    """

    area_id: str
    area_name: str
    access: SensitivityAccessState


class GetLevelConfigResponse(BaseModel):
    """``GET /areas/{area_id}/levels/{level_number}`` — the whole config screen
    for one Level in one request: its 5 platform permissions, its own-area
    content access, and the paginated/searchable "other areas" table.
    """

    level_id: str
    area_id: str
    # The screen's title. Carried here, not read from `GET /areas/{id}`: that
    # endpoint is gated by the uncheckable `crear_editar_eliminar_areas`.
    area_name: str
    level_number: int
    platform_permissions: PlatformPermissionsState
    own_access: SensitivityAccessState
    other_areas: list[OtherAreaAccessOut]
    page: int
    page_size: int
    total: int


class AdminPermissionsRequest(BaseModel):
    """``PUT /admin/permissions`` — the 5 destildable admin permissions.

    `MINIMUM_ADMIN_PERMISSION_KEY` (`configurar_roles_y_permisos`) is
    DELIBERATELY absent: design D5 makes it a resolver constant, never a
    field a client can name. `extra="forbid"` turns naming it into a 422
    the same way any other unknown key would be, per
    §un-payload-que-intenta-nombrar-el-permiso-minimo-es-422.
    """

    model_config = ConfigDict(extra="forbid")

    crear_editar_eliminar_areas: bool
    vincular_carpetas_drive: bool
    crear_editar_subareas: bool
    crear_editar_desactivar_usuarios: bool
    asignar_area_subarea_nivel: bool


class AdminPermissionsResponse(BaseModel):
    """``PUT``/``GET /admin/permissions`` response — the FULL 6-key catalog.

    `configurar_roles_y_permisos` IS present here (unlike the request): the
    screen renders it visually disabled, always checked, never absent — it is
    the resolver's constant, echoed for display.
    """

    crear_editar_eliminar_areas: bool
    vincular_carpetas_drive: bool
    crear_editar_subareas: bool
    configurar_roles_y_permisos: bool
    crear_editar_desactivar_usuarios: bool
    asignar_area_subarea_nivel: bool
