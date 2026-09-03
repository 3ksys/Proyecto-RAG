"""Router for GET /me — identity resolved from the database (design §3, §7 S1).

Spec: identity-provisioning
  §get-me-resuelve-identidad-permisos-y-colecciones-desde-la-base
Spec: level-access-grants
  §la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad

MUST autorizar solo con ``Depends(get_current_claims)`` — sin ``require()``.
There is no resource to authorize against: the caller can always see their
own resolved identity. Same molde as ``GET /projects``
(``api/routers/projects.py``): authenticated, not nested under a
``project_id``, so it does not touch the ``require()`` guardrail either.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from mobeats_kb.api.middleware.auth import (
    get_current_access_profile,
    get_current_claims,
    get_current_identity_display_name,
    get_current_identity_email,
    get_current_identity_status,
)
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile

router = APIRouter()


class LevelRefResponse(BaseModel):
    """El sujeto Area+Nivel del usuario. ``null`` cuando todavia no tiene uno.

    Un usuario sin Nivel NO es un error: UC-R1 asigna el sujeto DESPUES de
    crear la fila, y desde este cambio el aprovisionamiento self-service
    tampoco asigna ninguno.
    """

    area_id: str
    area_name: str
    level_number: int
    alias: str | None = None


class AreaAccessResponse(BaseModel):
    """Un area alcanzable, con las sensibilidades concretas que el sujeto tiene.

    DISPERSO: solo viajan las areas con al menos una sensibilidad. Con ~100
    areas, mandar la matriz completa serian 300 booleanos de los cuales ~88%
    dirian "no" — la misma redundancia que el modelo de datos rechaza al no
    materializar filas ``false``.

    Los ``collection_id`` NO viajan (D7). El cliente elige un AREA o el modo
    General, nunca una coleccion; el conjunto de colecciones existe y es lo que
    filtra el retrieval, pero del lado del servidor.
    """

    area_id: str
    area_name: str
    sensitivities: list[str]


class MeResponse(BaseModel):
    """Response body for ``GET /me`` — everything resolved from the database.

    ``project_ids``/``roles`` reflect ``role_grants`` at request time, NOT
    whatever the token's (now-ignored) custom claims say — the whole point of
    adelantar ``/me`` to S1 (design §7).

    LOS DOS EJES CONVIVEN, Y ES DELIBERADO (PR2a)
    ---------------------------------------------
    ``project_ids``/``roles`` (eje viejo, ``role_grants``) siguen aca junto a
    los campos del modelo nuevo. ``role_grants`` es todavia la autoridad de los
    13 endpoints con ``require()`` hasta PR2b, asi que retirarlos ahora dejaria
    al frontend sin la unica fuente de permisos que hoy consume, a cambio de
    nada. Se retiran en PR2b, con el mismo commit que migra esos endpoints y
    ``authStore``.
    """

    org_id: str
    status: str
    project_ids: list[str]
    roles: dict[str, str]
    email: str
    display_name: str
    # areas-niveles-proyectos-mvp1 (PR2a) — el modelo de acceso nuevo.
    is_admin: bool
    level: LevelRefResponse | None
    area_access: list[AreaAccessResponse]
    platform_permissions: list[str]
    admin_permissions: list[str]


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Return the caller's own identity, resolved from the database",
    tags=["identity"],
)
async def get_me(
    claims: Claims = Depends(get_current_claims),
    status: str = Depends(get_current_identity_status),
    email: str = Depends(get_current_identity_email),
    display_name: str = Depends(get_current_identity_display_name),
    access: AccessProfile = Depends(get_current_access_profile),
) -> MeResponse:
    return MeResponse(
        org_id=claims.org_id,
        status=status,
        project_ids=list(claims.project_ids),
        roles=dict(claims.roles),
        email=email,
        display_name=display_name,
        is_admin=access.is_admin,
        level=(
            None
            if access.level is None
            else LevelRefResponse(
                area_id=access.level.area_id,
                area_name=access.level.area_name,
                level_number=access.level.level_number,
                alias=access.level.alias,
            )
        ),
        area_access=[
            AreaAccessResponse(
                area_id=entry.area_id,
                area_name=entry.area_name,
                sensitivities=list(entry.sensitivities),
            )
            for entry in access.area_access
        ],
        platform_permissions=list(access.platform_permissions),
        admin_permissions=list(access.admin_permissions),
    )
