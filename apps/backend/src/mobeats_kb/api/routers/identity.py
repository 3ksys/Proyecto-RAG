"""Router for GET /me — identity resolved from the database (design §3, §7 S1).

Spec: identity-provisioning
  §get-me-resuelve-identidad-permisos-y-colecciones-desde-la-base
Spec: level-access-grants
  §la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad

MUST autorizar solo con ``Depends(get_current_claims)`` — sin ``require()``.
There is no resource to authorize against: the caller can always see their
own resolved identity. Same molde as ``GET /collections``
(``api/routers/projects.py``): authenticated, not nested under a
``collection_id``, so it does not touch the ``require()`` guardrail either.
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

    ``is_own_area`` (PR6-C): marca la UNICA area que es la del Nivel del
    sujeto, para el badge "Tu area" de la Home nueva. Spec: level-access-grants
    §la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad. Siempre
    ``False`` para el Admin.
    """

    area_id: str
    area_name: str
    sensitivities: list[str]
    is_own_area: bool


class MeResponse(BaseModel):
    """Response body for ``GET /me`` — everything resolved from the database.

    Todo sale de la base a la hora del request, NUNCA de los custom claims
    (ahora ignorados) del token — el punto entero de adelantar ``/me`` a S1
    (design §7) y lo que ADR-038 fija.

    UN SOLO EJE: ``project_ids``/``roles`` SE RETIRARON (PR2b)
    -----------------------------------------------------------
    PR2a los dejo convivir a proposito con los campos del modelo nuevo, porque
    ``role_grants`` era todavia la autoridad de los 13 endpoints con
    ``require()`` y retirarlos entonces habria dejado al frontend sin la unica
    fuente de permisos que consumia, a cambio de nada.

    Esa razon caduco en esta unidad: los 13 endpoints ya autorizan contra el
    ``AccessProfile``, asi que los dos campos no tenian ningun lector que los
    necesitara — y dejarlos habria sido peor que retirarlos, porque tras el drop
    de 2b.4 se habrian vaciado en silencio: ``project_ids: []`` con 200, que un
    cliente lee como "esta persona no tiene acceso a nada" en vez de como "este
    campo ya no significa nada".

    Es un cambio de contrato de API, declarado en ``design.md:271``
    ("RETIRADOS en PR2b: project_ids, roles").
    """

    org_id: str
    status: str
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
                is_own_area=entry.is_own_area,
            )
            for entry in access.area_access
        ],
        platform_permissions=list(access.platform_permissions),
        admin_permissions=list(access.admin_permissions),
    )
