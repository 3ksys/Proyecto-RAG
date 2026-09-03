"""Router for ``GET /areas`` — el catalogo ASIGNABLE de Areas (PR3b, unidad 1).

Spec: api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas

    GET /areas — Areas de la organizacion, cada una con sus Niveles y sus
                 Sub-areas (``require_org("asignar_area_subarea_nivel")``)

POR QUE ESTE ENDPOINT ES EL QUE FALTABA
----------------------------------------
``POST /users`` acepta el par ``(Area, Nivel)`` y ``PATCH /users/{id}`` lo
asigna a una fila que ya existe, pero **ninguno de los dos tenia de donde
sacar las opciones**: la pantalla de gestion podia crear usuarios y no podia
darles acceso. Sin este endpoint el camino completo sigue roto.

LA ELECCION DEL PERMISO, Y EL PISO QUE LA FIJA
-----------------------------------------------
``asignar_area_subarea_nivel``, uno de los 6 de ``ADMIN_PERMISSION_KEYS``. El
razonamiento, y no es la unica opcion defendible:

- **No puede ser mas restrictivo que ``asignar_area_subarea_nivel``**, porque
  quien asigna el sujeto de un usuario NECESITA ver las Areas: es exactamente
  la persona que elige Area y Nivel. Gatearlo con
  ``crear_editar_eliminar_areas`` (el permiso de ADMINISTRAR el catalogo)
  dejaria sin opciones a un administrador que solo asigna, que es el caso de
  uso central. ``test_areas_router.py`` fija ese piso con un test.
- **Y no es "leer el catalogo es inocuo, dejemoslo autenticado".** La lista de
  Areas y Sub-areas de una organizacion es su organigrama: quien no puede
  asignar sujeto no tiene ninguna razon para enumerarlo. El modelo es
  fail-closed y ``require_org`` exige ADEMAS el sujeto Admin.

ASIMETRIA CONOCIDA Y DECLARADA — el alta necesita DOS permisos
---------------------------------------------------------------
``POST /users`` acepta el par ``(Area, Nivel)`` gateado con
``crear_editar_desactivar_usuarios``, que es una clave DISTINTA. O sea que un
administrador con la gestion de usuarios pero SIN la de asignacion puede
MANDAR un sujeto en el alta y no puede LEER el catalogo para elegirlo: en
practica, el alta con sujeto exige las dos claves.

No se resuelve aca inventando una autorizacion "una de dos"
(``require_org`` toma UNA clave, y agregar una cuarta factory de autorizacion
es una decision de diseno con su propio requirement — la deuda Q4 de PR3 ya
cuenta las que hay). Lo que se hace en su lugar es que el frontend DEGRADE
explicitamente: si ``/areas`` responde 403, los campos de Miembro dicen que
falta el permiso, en vez de mostrar tres selectores vacios. La alternativa
—que ``POST /users`` exija tambien la clave de asignacion cuando el cuerpo
trae sujeto— cambia el contrato de un endpoint ya especificado y necesita su
propio delta.

TRES CONSULTAS Y NO UN JOIN, Y ES LA DECISION DE FONDO DE ESTE MODULO
----------------------------------------------------------------------
``area_levels`` y ``subareas`` son DOS relaciones 1-a-N sobre la MISMA Area.
Una sola consulta con los dos JOIN devuelve su PRODUCTO CARTESIANO: con 3
Niveles y 2 Sub-areas, 6 filas por Area, cada Nivel repetido dos veces y cada
Sub-area tres. Deduplicar eso en Python es mas codigo que las dos consultas que
lo evitan, y el defecto es invisible mientras haya 0 o 1 Sub-area — que es el
estado de TODO despliegue hoy, porque ``subareas`` todavia no tiene escritor.
Es decir: un JOIN cartesiano pasaria hoy y se rompería el dia que alguien cree
la segunda Sub-area de un Area.

Es exactamente lo contrario de lo que hizo ``GET /users`` al pasar a UNA
consulta: ahi el sujeto es 1-a-1 y el JOIN es correcto. La regla no es "menos
round-trips", es "un JOIN por relacion 1-a-1, una consulta por relacion 1-a-N".

Las tres van en la MISMA transaccion, despues de ``set_tenant_guc``: tres
consultas en una transaccion ven el mismo snapshot, asi que un Area creada
entre la primera y la tercera no puede producir hijos sin padre.

HEXAGONAL BOUNDARY: este modulo esta en ``api/`` —la raiz de composicion— asi
que PUEDE hablar con la base via el sessionmaker compartido + ``set_tenant_guc``,
igual que ``api/routers/users.py`` y ``api/routers/projects.py``. No hay puerto
ni adaptador para ``areas``: son tres SELECT sin ninguna logica de resolucion.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies.rbac import require_org
from mobeats_kb.api.schemas.areas import (
    AreaLevelOut,
    AreaOut,
    AreaSubareaOut,
    ListAreasResponse,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims

router = APIRouter()

_AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ProblemDetail, "description": "Not authenticated"},
    403: {
        "model": ProblemDetail,
        "description": "Forbidden — el llamante no tiene `asignar_area_subarea_nivel`",
    },
}

# Sin `WHERE org_id`: RLS hace ese trabajo (`tenant_isolation_areas`), igual que
# en `_LIST_USERS_SQL`. Repetirlo aca daria una segunda fuente para el mismo
# filtro, y la peor forma de divergencia seria que el WHERE fuera mas laxo que
# la politica y nadie lo notara porque la politica lo tapa.
_LIST_AREAS_SQL = text("SELECT id, name FROM areas ORDER BY name")
# `ORDER BY level_number` y no por `alias`: el numero es la identidad estable
# del Nivel (§3) y el alias es opcional, asi que ordenar por alias pondria
# primero a los que no tienen ninguno y el orden cambiaria al renombrar uno.
_LIST_LEVELS_SQL = text(
    "SELECT id, area_id, level_number, alias FROM area_levels ORDER BY area_id, level_number"
)
_LIST_SUBAREAS_SQL = text("SELECT id, area_id, name FROM subareas ORDER BY area_id, name")


def _group_by_area(rows: Sequence[Row[Any]]) -> dict[str, list[Row[Any]]]:
    """Indexar filas hijas por su ``area_id``, preservando el orden del SELECT.

    ``defaultdict`` para AGRUPAR, pero la lectura de abajo usa ``.get(id, [])``:
    la diferencia importa. Un ``grouped[area.id]`` sobre un ``defaultdict``
    crearia la entrada al leerla, y una fila hija cuya Area NO vino —lo que RLS
    produciria si las politicas de las tres tablas divergieran— fabricaria un
    Area sin nombre en el payload. Se prefiere un hijo de menos que un Area
    inventada: el ciclo MUST recorrer las AREAS, nunca las claves del grupo.
    """
    grouped: dict[str, list[Row[Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.area_id)].append(row)
    return grouped


@router.get(
    "/areas",
    response_model=ListAreasResponse,
    summary="List the caller's organization Areas, each with its Levels and Subareas",
    tags=["areas"],
    responses=_AUTH_RESPONSES,
)
async def list_areas(
    claims: Claims = Depends(require_org("asignar_area_subarea_nivel")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListAreasResponse:
    """spec api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas.

    El catalogo que los tres selectores de la pantalla de Usuarios necesitan
    —Area, Nivel y Sub-area— en UN request, porque los tres estan encadenados:
    el Nivel elegible depende del Area, y la Sub-area tambien.

    Devuelve **lo que hay**, nunca lo que el modelo promete. Los Niveles son
    fijos (3 por Area, creados con el Area), y aun asi un Area con dos Niveles
    en la base devuelve dos: sintetizar el tercero produciria un ``level_id``
    inexistente que ``POST /users`` rechaza con 422 ``unknown area or level``.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        area_rows = (await conn.execute(_LIST_AREAS_SQL)).all()
        level_rows = (await conn.execute(_LIST_LEVELS_SQL)).all()
        subarea_rows = (await conn.execute(_LIST_SUBAREAS_SQL)).all()

    levels_by_area = _group_by_area(level_rows)
    subareas_by_area = _group_by_area(subarea_rows)

    areas = [
        AreaOut(
            id=str(area.id),
            name=str(area.name),
            levels=[
                AreaLevelOut(
                    id=str(level.id),
                    level_number=int(level.level_number),
                    alias=None if level.alias is None else str(level.alias),
                )
                for level in levels_by_area.get(str(area.id), [])
            ],
            subareas=[
                AreaSubareaOut(id=str(subarea.id), name=str(subarea.name))
                for subarea in subareas_by_area.get(str(area.id), [])
            ],
        )
        for area in area_rows
    ]
    return ListAreasResponse(areas=areas)
