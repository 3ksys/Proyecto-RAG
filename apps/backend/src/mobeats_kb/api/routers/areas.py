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

import logging
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Row, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import get_drive_port, get_queue_port
from mobeats_kb.api.dependencies.rbac import require_org
from mobeats_kb.api.schemas.areas import (
    AreaDetailFolderOut,
    AreaDetailResponse,
    AreaFolderOut,
    AreaLevelOut,
    AreaOut,
    AreaSubareaOut,
    CreateAreaRequest,
    CreateAreaResponse,
    CreateSubareaRequest,
    DriveFolderAlreadyLinkedProblem,
    ListAreasResponse,
    PatchAreaRequest,
    PatchAreaResponse,
    PatchLevelAliasRequest,
    PatchLevelAliasResponse,
    PatchSubareaRequest,
    PutFolderLinkRequest,
    PutFolderLinkResponse,
    SubareaWriteOut,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.settings import Settings, get_settings
from mobeats_kb.application.services.area_deletion import (
    AREA_IN_USE_PRIORITY,
    AreaInUseCode,
    AreaInUseError,
    reason_for_violated_constraint,
)
from mobeats_kb.application.services.drive_folder_link import DriveFolderAlreadyLinkedError
from mobeats_kb.application.use_cases.verify_drive_link import VerifyDriveLinkUseCase
from mobeats_kb.domain.value_objects.access import (
    PLATFORM_PERMISSION_KEYS,
    SENSITIVITY_BY_MATRIX_CODE,
    Sensitivity,
)
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
    INVALIDATE_FOLDER_SUBTREE_SQL,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.drive_port import (
    DriveAccessDenied,
    DriveCredentialError,
    DriveError,
    DriveLinkNotParseable,
    DriveNotFound,
    DrivePort,
    DriveUnavailable,
)
from mobeats_kb.ports.queue_port import QueuePort

logger = logging.getLogger(__name__)

router = APIRouter()

_DUPLICATE_AREA_NAME_DETAIL = "An area with this name already exists in this organization."
_DUPLICATE_SUBAREA_NAME_DETAIL = "A subarea with this name already exists under this area."
_MANAGE_AREAS = "crear_editar_eliminar_areas"
_MANAGE_SUBAREAS = "crear_editar_subareas"
_LINK_DRIVE_FOLDERS = "vincular_carpetas_drive"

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
# PR6-A-BE: el "estado de conexion de carpetas" que
# `get-areas-catalogo-asignable-con-niveles-y-subareas` agrega. Una carpeta
# esta vinculada cuando `drive_link IS NOT NULL` -- el mismo predicado que
# `areas-folders-levels` usa para "vinculada" -- asi que no hace falta una
# columna booleana que pueda divergir de el.
_LIST_FOLDERS_LINKED_COUNT_SQL = text(
    "SELECT area_id, COUNT(*) AS linked_count FROM collections "
    "WHERE sensitivity IS NOT NULL AND drive_link IS NOT NULL "
    "GROUP BY area_id"
)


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
        folder_count_rows = (await conn.execute(_LIST_FOLDERS_LINKED_COUNT_SQL)).all()

    levels_by_area = _group_by_area(level_rows)
    subareas_by_area = _group_by_area(subarea_rows)
    linked_count_by_area = {str(row.area_id): int(row.linked_count) for row in folder_count_rows}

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
            folders_linked_count=linked_count_by_area.get(str(area.id), 0),
        )
        for area in area_rows
    ]
    return ListAreasResponse(areas=areas)


# ---------------------------------------------------------------------------
# PR6-A-BE — superficie de escritura: POST/PATCH/DELETE /areas,
# POST/PATCH/DELETE /areas/{area_id}/subareas y /subareas/{id},
# PUT /areas/{area_id}/folders/{sensitivity}/link
# ---------------------------------------------------------------------------

_INSERT_AREA_SQL = text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org_id, :name)")
_INSERT_LEVEL_SQL = text(
    "INSERT INTO area_levels (id, org_id, area_id, level_number) "
    "VALUES (:id, :org_id, :area_id, :level_number)"
)
_INSERT_FOLDER_SQL = text(
    "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
    "VALUES (:id, :org_id, :name, :area_id, :sensitivity)"
)
# PR6-B-BE (get-configuracion-de-un-nivel): un Nivel recien creado MUST leer
# sus 5 permisos de plataforma en `true` por default
# (`test_get_level_config_returns_defaults_for_a_fresh_level`). El modelo de
# `platform_permission_grants` es "fila presente = habilitado" (fail-closed
# por AUSENCIA), asi que sin esta siembra un Nivel nuevo leeria los 5 en
# `false` -- contradiciendo el escenario normativo. Espeja exactamente lo que
# `access_matrix.py` hace para la semilla inicial de organizacion, ahora
# tambien para cada Area creada DESPUES de esa siembra via `POST /areas`.
_INSERT_LEVEL_PLATFORM_PERMISSION_SQL = text(
    "INSERT INTO platform_permission_grants "
    "(id, org_id, subject_kind, subject_level_id, permission_key) "
    "VALUES (:id, :org_id, 'level', :level_id, :key)"
)
# admin-acceso-completo-y-shell (design D9; level-access-grants
# §el-alta-de-un-area-siembra-los-grants-del-admin-en-las-tres-sensibilidades):
# el Area nueva MUST entrar en el conjunto resuelto del Admin, y el acceso sale
# de FILAS de sujeto Admin, nunca de un atajo `if is_admin`. Misma forma que
# `_INSERT_ADMIN_ACCESS_SQL` de `roles_permissions.py`, declarada aca como
# constante propia: no se importa la privada de otro router.
#
# Los ids son `uuid4`, como toda fila que `create_area` escribe, y NO el
# generador de la semilla (`access_matrix.py`): ese esta indexado por NOMBRE,
# asi que renombrar un Area y crear otra con el nombre viejo repetiria el id; el
# `ON CONFLICT` apunta al indice parcial y no a la PK, la PK revienta y el
# `except IntegrityError` de abajo lo traduciria a 409 "nombre repetido". Y el
# namespace del completado (`e4f5a6b7c8d9`) tampoco: su `downgrade` borraria
# filas que no inserto.
_INSERT_ADMIN_GRANT_SQL = text(
    "INSERT INTO level_area_access "
    "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
    "VALUES (:id, :org_id, 'admin', NULL, :area_id, :sensitivity) "
    "ON CONFLICT (org_id, area_id, sensitivity) WHERE subject_kind = 'admin' "
    "DO NOTHING"
)
_SELECT_AREA_SQL = text("SELECT id, name FROM areas WHERE id = :id")
_UPDATE_AREA_NAME_SQL = text("UPDATE areas SET name = :name WHERE id = :id")
# areas-folders-levels §nivel-con-nombre-fijo-y-alias-editable: SOLO el alias
# es mutable. `level_number` es la identidad estable del Nivel y no hay
# columna `name` en `area_levels` en absoluto — el nombre se DERIVA del
# numero en el cliente, asi que no hay nada que este UPDATE pudiera tocar
# aunque quisiera.
_SELECT_LEVEL_SQL = text(
    "SELECT id FROM area_levels WHERE area_id = :area_id AND level_number = :level_number"
)
_UPDATE_LEVEL_ALIAS_SQL = text(
    "UPDATE area_levels SET alias = :alias "
    "WHERE area_id = :area_id AND level_number = :level_number"
)
# --- DELETE /areas/{area_id} (api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso) ---
#
# Los bloqueos van ANTES de evaluar los ejes. Quien crearia un vinculo toma
# `FOR KEY SHARE` sobre una de estas filas (un usuario sobre un Nivel o una
# subarea, un documento sobre una carpeta, un grant o una conversacion sobre el
# Area), asi que espera a esta transaccion en vez de correr contra la
# evaluacion. Las subareas se bloquean aunque el brief original nombraba solo
# Area, Niveles y carpetas: sin ese bloqueo, asignar un usuario a una subarea
# en carrera terminaria en el `en_uso` generico y no en `subarea_con_usuarios`.
# `FOR UPDATE` exige el privilegio UPDATE, que `mobeats_app` tiene sobre las
# cuatro tablas (renombre, alias, link).
_LOCK_AREA_SQL = text("SELECT id FROM areas WHERE id = :area_id FOR UPDATE")
_LOCK_AREA_LEVELS_SQL = text("SELECT id FROM area_levels WHERE area_id = :area_id FOR UPDATE")
_LOCK_AREA_SUBAREAS_SQL = text("SELECT id FROM subareas WHERE area_id = :area_id FOR UPDATE")
_LOCK_AREA_FOLDERS_SQL = text(
    "SELECT id FROM collections WHERE area_id = :area_id AND sensitivity IS NOT NULL FOR UPDATE"
)

#: Un predicado `EXISTS` por eje. El ORDEN no vive aca sino en
#: `AREA_IN_USE_PRIORITY`: la consulta de abajo se arma recorriendo esa tupla,
#: asi que hay una sola fuente de la prioridad.
_AREA_IN_USE_PREDICATES: dict[AreaInUseCode, str] = {
    # Eje 1: un usuario tiene como Nivel uno de los Niveles de esta Area.
    AreaInUseCode.USUARIO_ASIGNADO: (
        "EXISTS (SELECT 1 FROM users u JOIN area_levels lv ON lv.id = u.level_id "
        "WHERE lv.area_id = :area_id)"
    ),
    # Los grants de `level_area_access` NO son un eje (areas-accesos-no-bloquean-
    # borrado): son configuracion, no contenido, y se borran con el Area.
    # Eje 2: un usuario tiene como subarea una subarea de esta Area.
    AreaInUseCode.SUBAREA_CON_USUARIOS: (
        "EXISTS (SELECT 1 FROM users u JOIN subareas s ON s.id = u.subarea_id "
        "WHERE s.area_id = :area_id)"
    ),
    # Eje 3: una carpeta con link guardado, VERIFICADO O NO. Mas amplio que
    # `folders_linked_count` a proposito: un link degradado tambien bloquea.
    AreaInUseCode.CARPETA_DRIVE: (
        "EXISTS (SELECT 1 FROM collections c WHERE c.area_id = :area_id "
        "AND c.sensitivity IS NOT NULL AND c.drive_link IS NOT NULL)"
    ),
    # Eje 4: documentos, SIN filtrar `deleted_at`: un borrado logico sigue
    # referenciando la carpeta y no existe ruta de purga.
    AreaInUseCode.DOCUMENTOS: (
        "EXISTS (SELECT 1 FROM sources s WHERE s.collection_id IN (SELECT id FROM area_folders))"
    ),
    # Eje 5: estado o historial de sincronizacion, incluida la carpeta de ORIGEN
    # de un documento suspendido (`suspended_from_collection_id`).
    AreaInUseCode.SINCRONIZACION: (
        "EXISTS (SELECT 1 FROM drive_folder_map m "
        "WHERE m.collection_id IN (SELECT id FROM area_folders)) "
        "OR EXISTS (SELECT 1 FROM drive_file_state f "
        "WHERE f.collection_id IN (SELECT id FROM area_folders) "
        "OR f.suspended_from_collection_id IN (SELECT id FROM area_folders)) "
        "OR EXISTS (SELECT 1 FROM drive_sync_runs r "
        "WHERE r.collection_id IN (SELECT id FROM area_folders)) "
        "OR EXISTS (SELECT 1 FROM drive_sync_file_events e "
        "WHERE e.collection_id IN (SELECT id FROM area_folders))"
    ),
    # Eje 6: conversaciones que nombran una carpeta o tienen al Area como scope.
    # Bajo RLS esta consulta ve SOLO las del llamante; las ajenas las atrapa la
    # FK en el DELETE (red de seguridad, `reason_for_violated_constraint`).
    AreaInUseCode.CONVERSACIONES: (
        "EXISTS (SELECT 1 FROM conversations cv "
        "WHERE cv.collection_id IN (SELECT id FROM area_folders) OR cv.area_id = :area_id)"
    ),
}

#: UNA consulta para los seis ejes: `CASE` evalua las ramas en orden y devuelve
#: el primer `code` que aplica, o NULL si ninguno. `area_folders` son las 3
#: carpetas fijas del Area, que usan los ejes 4-6.
#:
#: El `noqa: S608` es por la composicion: todo lo interpolado son constantes de
#: este modulo y valores de un `StrEnum` cerrado, nunca entrada del cliente; el
#: unico dato del request, `:area_id`, viaja como parametro ligado.
_AREA_IN_USE_BRANCHES = " ".join(
    f"WHEN {_AREA_IN_USE_PREDICATES[code]} THEN '{code.value}'" for code in AREA_IN_USE_PRIORITY
)
_AREA_IN_USE_SQL = text(
    "WITH area_folders AS (SELECT id FROM collections "  # noqa: S608 - ver arriba
    "WHERE area_id = :area_id AND sensitivity IS NOT NULL) "
    f"SELECT CASE {_AREA_IN_USE_BRANCHES} END AS reason"
)
_DELETE_PLATFORM_GRANTS_FOR_AREA_LEVELS_SQL = text(
    "DELETE FROM platform_permission_grants "
    "WHERE subject_level_id IN (SELECT id FROM area_levels WHERE area_id = :area_id)"
)
#: Los grants cuyo SUJETO es un Nivel de esta Area, hacia si misma o hacia OTRA
#: Area. Sin este DELETE, borrar `area_levels` viola la FK
#: `level_area_access (subject_level_id, org_id) -> area_levels` y la red de
#: seguridad lo convierte en un 409 `en_uso` que nadie puede resolver.
_DELETE_LEVEL_ACCESS_OF_AREA_LEVELS_SQL = text(
    "DELETE FROM level_area_access "
    "WHERE subject_level_id IN (SELECT id FROM area_levels WHERE area_id = :area_id)"
)
#: Los grants cuyo DESTINO es esta Area, de CUALQUIER sujeto: el Admin y los
#: Niveles de OTRAS Areas. Esto ultimo borra configuracion de otra Area (su
#: acceso hacia la borrada), y es declarado: el dialogo de confirmacion lo avisa.
_DELETE_LEVEL_ACCESS_TARGETING_AREA_SQL = text(
    "DELETE FROM level_area_access WHERE area_id = :area_id"
)
# Sin usuarios a esta altura: el eje 2 (`subarea_con_usuarios`) ya lo verifico
# con la subarea bloqueada. Antes de este DELETE, cualquier subarea terminaba
# en 500 por la FK `subareas -> areas`.
_DELETE_AREA_SUBAREAS_SQL = text("DELETE FROM subareas WHERE area_id = :area_id")
_DELETE_AREA_LEVELS_SQL = text("DELETE FROM area_levels WHERE area_id = :area_id")
_DELETE_AREA_FOLDERS_SQL = text(
    "DELETE FROM collections WHERE area_id = :area_id AND sensitivity IS NOT NULL"
)
_DELETE_AREA_SQL = text("DELETE FROM areas WHERE id = :area_id")

_INSERT_SUBAREA_SQL = text(
    "INSERT INTO subareas (id, org_id, area_id, name) VALUES (:id, :org_id, :area_id, :name)"
)
_SELECT_SUBAREA_SQL = text("SELECT id, area_id, name FROM subareas WHERE id = :id")
_UPDATE_SUBAREA_NAME_SQL = text("UPDATE subareas SET name = :name WHERE id = :id")
_CLEAR_USER_SUBAREA_REFERENCE_SQL = text(
    "UPDATE users SET subarea_id = NULL WHERE subarea_id = :id"
)
_DELETE_SUBAREA_SQL = text("DELETE FROM subareas WHERE id = :id")

_SELECT_FOLDER_SQL = text(
    "SELECT id, area_id, sensitivity, drive_link FROM collections "
    "WHERE area_id = :area_id AND sensitivity = :sensitivity"
)
#: El UPDATE escribe el link Y la identidad resuelta JUNTOS, en una sola
#: sentencia. Partirlo en dos dejaria una ventana en la que la fila tiene link
#: sin identidad -- el estado intermedio que `areas-folders-levels`
#: §una-carpeta-vinculada-tiene-identidad-de-drive-resuelta declara que MUST NOT
#: existir.
#:
#: Cuando la verificacion se degrado (D25) el parametro de identidad viaja en
#: NULL y LIMPIA la identidad anterior a proposito: el link cambio y no pudimos
#: probar que el nuevo sirva, asi que la identidad vieja ya no describe a esta
#: carpeta. Dejarla seria peor que no tenerla -- apuntaria al corpus equivocado.
#: Devuelve la identidad ANTERIOR, y ese `RETURNING` es lo que hace posible
#: invalidar el mapa de carpetas viejo (correccion del review C-3). El `FROM`
#: sobre una subconsulta de la misma fila lee el valor de ANTES del UPDATE, asi
#: que la sentencia sigue siendo una sola: leerlo en una consulta aparte abriria
#: una ventana en la que otro `PUT` concurrente ya lo movio.
_UPDATE_FOLDER_LINK_SQL = text(
    "UPDATE collections AS c SET drive_link = :drive_link, drive_id = :drive_id, "
    "drive_folder_id = :drive_folder_id, drive_link_verified_at = :verified_at, "
    "drive_sync_state = :sync_state "
    "FROM (SELECT drive_folder_id FROM collections WHERE id = :id) AS previous "
    "WHERE c.id = :id "
    "RETURNING previous.drive_folder_id AS previous_folder_id"
)

#: Estado de carpeta recien vinculada (tasks §0.2 / design D23). El vocabulario
#: de ESTE campo es espanol porque lo nombra el spec, que es autoritativo sobre
#: nombres de estado; el de `drive_file_state.state` es ingles porque el spec no
#: lo nombra. La mezcla esta declarada, no es un descuido.
_DRIVE_SYNC_STATE_PENDING = "pendiente"

#: El indice parcial de `b1c2d3e4f5a6`. Se matchea por NOMBRE y no por texto del
#: mensaje: un `except IntegrityError` a secas convertiria en 409 cualquier otra
#: violacion de integridad de esta sentencia, que es como un 500 legitimo se
#: disfraza de conflicto de negocio.
_DRIVE_FOLDER_UNIQUE_INDEX = "ux_collections_drive_folder"

#: DONDE ya esta vinculada la carpeta de Drive (vincular-carpeta-mensaje-de-
#: duplicado). Corre en una transaccion NUEVA despues del rollback, bajo el mismo
#: GUC de tenant: el indice es por `(org_id, drive_folder_id)`, asi que RLS deja
#: ver exactamente la fila que lo violo. `c.id <> :id` excluye la propia por si
#: una carrera la dejo con ese mismo `drive_folder_id`.
#:
#: Nombrar el Area NO es una fuga: la ruta exige `vincular_carpetas_drive`, un
#: permiso de administracion de la org, y ese llamante ya ve todas las Areas y
#: sus carpetas por `GET /areas` y `GET /areas/{area_id}`. (Este comentario decia
#: lo contrario, "podria pertenecer a un Area que este llamante no tiene permiso
#: de ver"; no se sostiene para un permiso de alcance organizacion.)
_SELECT_DRIVE_FOLDER_OWNER_SQL = text(
    "SELECT a.name AS area_name, c.sensitivity AS sensitivity "
    "FROM collections AS c JOIN areas AS a ON a.id = c.area_id "
    "WHERE c.drive_folder_id = :drive_folder_id AND c.id <> :id "
    "LIMIT 1"
)


def _violated_constraint(exc: IntegrityError) -> str | None:
    """El nombre de la restriccion que se violo, o None.

    SE CAMINA LA CADENA DE CAUSAS, y no es defensa decorativa: SQLAlchemy envuelve
    el error de asyncpg en su propio ``IntegrityError`` de DBAPI, asi que
    ``exc.orig`` NO es el ``UniqueViolationError`` y no tiene ``constraint_name``
    — el dato vive un nivel mas abajo. Leerlo directo de ``exc.orig`` devuelve
    None siempre y la rama que lo consulta queda muerta en silencio (medido: la
    primera version de esta correccion respondia 500).

    Por el NOMBRE y no por el texto del mensaje: el nombre es un identificador que
    este repo controla y que una migracion puede renombrar a la vista; el mensaje
    es prosa de Postgres, traducible y versionada.
    """
    cause: BaseException | None = exc.orig
    while cause is not None:
        name = getattr(cause, "constraint_name", None)
        if name:
            return str(name)
        cause = cause.__cause__
    return None


#: SQLSTATE de una violacion de FK. Es la unica clase de `IntegrityError` que el
#: borrado de un Area traduce a 409; cualquier otra sigue siendo un 500.
_FOREIGN_KEY_VIOLATION = "23503"


def _sqlstate(exc: IntegrityError) -> str | None:
    """El SQLSTATE del error, caminando la cadena de causas.

    Misma razon que ``_violated_constraint``: el dato vive en el error de
    asyncpg (``sqlstate``) o en el adaptador de SQLAlchemy (``pgcode``), un
    nivel por debajo de ``exc.orig`` segun la version, asi que se busca en toda
    la cadena en vez de suponer donde esta.
    """
    cause: BaseException | None = exc.orig
    while cause is not None:
        for attribute in ("sqlstate", "pgcode"):
            value = getattr(cause, attribute, None)
            if value:
                return str(value)
        cause = cause.__cause__
    return None


#: Nombre de la funcion arq que el clúster F registra en `worker_settings.py`.
#: El clúster C es su UNICO productor; si el nombre cambia, cambia en los dos
#: lados o el job se encola a una cola que nadie consume -- y arq no avisa.
_INITIAL_SYNC_TASK = "initial_sync"

#: Traduccion TIPO -> HTTP. La distincion no es cosmetica y por eso no colapsa a
#: un solo codigo:
#:
#: - 422 = "el link que mandaste no sirve". El cliente puede arreglarlo.
#: - 503 = "nosotros no pudimos averiguarlo". El cliente NO puede arreglarlo, y
#:   decirle 422 lo mandaria a revisar un link que probablemente este perfecto.
#:
#: `DriveUnavailable` es INDETERMINADO (5xx/timeout/cuota): un indeterminado
#: reportado como "link invalido" es una afirmacion que no tenemos.
_DRIVE_ERROR_RESPONSES: dict[type[DriveError], tuple[int, str]] = {
    DriveLinkNotParseable: (422, "El link no es un link de carpeta de Google Drive."),
    DriveNotFound: (422, "La carpeta no existe o no es visible para la cuenta de servicio."),
    DriveAccessDenied: (422, "La cuenta de servicio no tiene acceso de lectura a esa carpeta."),
    DriveCredentialError: (503, "No se pudo verificar el link: la credencial de Drive falló."),
    DriveUnavailable: (503, "No se pudo verificar el link: Drive no respondió. Reintentá."),
}


def _drive_error_response(exc: DriveError) -> tuple[int, str]:
    """Return ``(status, detail)`` for a Drive failure, fail-CLOSED by default.

    Lookup is by EXACT type, never by ``isinstance``: ninguna de las hojas de la
    taxonomia hereda de otra hoja, asi que una cadena de ``isinstance`` solo
    podria introducir el error que los tipos existen para impedir (tragarse un
    403 dentro de un ``except DriveNotFound``). Un tipo desconocido cae en 503,
    no en 422: afirmar "tu link esta mal" sobre una causa que no reconocemos
    seria inventar un diagnostico.
    """
    return _DRIVE_ERROR_RESPONSES.get(type(exc), (503, "No se pudo verificar el link de Drive."))


# A-FE.7 — GET /areas/{area_id} (api-endpoints §get-detalle-de-area).
_SELECT_AREA_FOLDERS_SQL = text(
    "SELECT id, sensitivity, drive_link FROM collections "
    "WHERE area_id = :area_id AND sensitivity IS NOT NULL"
)
_SELECT_SUBAREAS_FOR_AREA_SQL = text(
    "SELECT id, name FROM subareas WHERE area_id = :area_id ORDER BY name"
)


@router.post(
    "/areas",
    status_code=201,
    response_model=CreateAreaResponse,
    summary="Create an Area with its 3 fixed folders and 3 fixed Levels",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        409: {"model": ProblemDetail, "description": _DUPLICATE_AREA_NAME_DETAIL},
    },
)
async def create_area(
    body: CreateAreaRequest,
    claims: Claims = Depends(require_org(_MANAGE_AREAS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> CreateAreaResponse:
    """spec api-endpoints §post-areas-crea-area-con-tres-carpetas-y-tres-niveles.

    Las 3 carpetas, los 3 Niveles y los 3 grants de contenido del sujeto Admin
    (uno por sensibilidad) nacen en la MISMA transaccion que el Area:
    un fallo a mitad de camino (p. ej. el nombre repetido) MUST NOT dejar
    ninguna fila huerfana, por eso todo el alta vive en un solo
    ``session.begin()``.

    El nombre de cada carpeta sigue la MISMA convencion que
    ``application/services/access_matrix.py`` (la semilla): ``f"{name} —
    {sensitivity.value}"``. Dos generadores de carpetas con nombres distintos
    para la misma sensibilidad serian una segunda fuente del mismo hecho.
    """
    area_id = str(uuid.uuid4())
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            await conn.execute(
                _INSERT_AREA_SQL, {"id": area_id, "org_id": claims.org_id, "name": body.name}
            )

            levels: list[AreaLevelOut] = []
            for level_number in (1, 2, 3):
                level_id = str(uuid.uuid4())
                await conn.execute(
                    _INSERT_LEVEL_SQL,
                    {
                        "id": level_id,
                        "org_id": claims.org_id,
                        "area_id": area_id,
                        "level_number": level_number,
                    },
                )
                levels.append(AreaLevelOut(id=level_id, level_number=level_number, alias=None))
                for permission_key in PLATFORM_PERMISSION_KEYS:
                    await conn.execute(
                        _INSERT_LEVEL_PLATFORM_PERMISSION_SQL,
                        {
                            "id": str(uuid.uuid4()),
                            "org_id": claims.org_id,
                            "level_id": level_id,
                            "key": permission_key,
                        },
                    )

            folders: list[AreaFolderOut] = []
            for sensitivity in Sensitivity:
                folder_id = str(uuid.uuid4())
                await conn.execute(
                    _INSERT_FOLDER_SQL,
                    {
                        "id": folder_id,
                        "org_id": claims.org_id,
                        "name": f"{body.name} — {sensitivity.value}",
                        "area_id": area_id,
                        "sensitivity": sensitivity.value,
                    },
                )
                folders.append(
                    AreaFolderOut(id=folder_id, sensitivity=sensitivity.value, drive_link=None)
                )

            # Los grants del Admin, DESPUES de las carpetas y en la MISMA
            # transaccion: un alta rechazada no deja ninguno, y el `WITH CHECK`
            # de la RLS valida la org de cada fila bajo el GUC ya puesto.
            for sensitivity in Sensitivity:
                await conn.execute(
                    _INSERT_ADMIN_GRANT_SQL,
                    {
                        "id": str(uuid.uuid4()),
                        "org_id": claims.org_id,
                        "area_id": area_id,
                        "sensitivity": sensitivity.value,
                    },
                )
    except IntegrityError as exc:
        # `areas_org_id_name_key` — nombre repetido dentro de la organizacion.
        # El rollback de la transaccion ya deshizo el INSERT del Area (y
        # cualquier Nivel/carpeta que hubiera alcanzado a escribir antes del
        # conflicto): no queda fila huerfana.
        raise HTTPException(409, detail=_DUPLICATE_AREA_NAME_DETAIL) from exc

    return CreateAreaResponse(id=area_id, name=body.name, folders=folders, levels=levels)


@router.patch(
    "/areas/{area_id}",
    response_model=PatchAreaResponse,
    summary="Rename an Area — the only mutable field",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such area for this organization"},
        409: {"model": ProblemDetail, "description": _DUPLICATE_AREA_NAME_DETAIL},
    },
)
async def rename_area(
    area_id: str,
    body: PatchAreaRequest,
    claims: Claims = Depends(require_org(_MANAGE_AREAS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> PatchAreaResponse:
    """spec api-endpoints §patch-areas-edita-el-nombre."""
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            existing = (await conn.execute(_SELECT_AREA_SQL, {"id": area_id})).first()
            if existing is None:
                raise HTTPException(404, detail="No such area.")

            await conn.execute(_UPDATE_AREA_NAME_SQL, {"id": area_id, "name": body.name})
    except IntegrityError as exc:
        raise HTTPException(409, detail=_DUPLICATE_AREA_NAME_DETAIL) from exc

    return PatchAreaResponse(id=area_id, name=body.name)


@router.patch(
    "/areas/{area_id}/levels/{level_number}",
    response_model=PatchLevelAliasResponse,
    summary="Edit a Level's alias — the ONLY mutable field",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such Level for this Area"},
        422: {
            "model": ProblemDetail,
            "description": (
                "Body names a field other than alias (e.g. name) — rejected by extra=forbid"
            ),
        },
    },
)
async def patch_level_alias(
    area_id: str,
    level_number: int,
    body: PatchLevelAliasRequest,
    claims: Claims = Depends(require_org(_MANAGE_AREAS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> PatchLevelAliasResponse:
    """spec areas-folders-levels §nivel-con-nombre-fijo-y-alias-editable.

    Los Niveles 1/2/3 de toda Area MUST existir automaticamente y MUST NOT
    poder crearse ni eliminarse -- no hay ninguna ruta POST ni DELETE para
    ellos, y esta es la UNICA ruta de escritura sobre `area_levels`. El
    NUMERO es la identidad estable del Nivel y el NOMBRE se deriva de ese
    numero (solo lectura); el ALIAS es el UNICO campo que este endpoint
    acepta, reforzado por `extra="forbid"` en `PatchLevelAliasRequest`: un
    body que nombre `name` (o cualquier otra clave) es 422 ANTES de que este
    handler corra, no un intento silenciosamente ignorado.

    Editar el alias NO toca ningun grant ni ninguna asignacion de usuario:
    `area_levels.alias` no participa de `level_area_access` ni de
    `platform_permission_grants`, asi que la resolucion de accesos de
    cualquier usuario asignado a este Nivel es identica antes y despues.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

        existing = (
            await conn.execute(
                _SELECT_LEVEL_SQL, {"area_id": area_id, "level_number": level_number}
            )
        ).first()
        if existing is None:
            raise HTTPException(404, detail="No such Level for this Area.")

        await conn.execute(
            _UPDATE_LEVEL_ALIAS_SQL,
            {"area_id": area_id, "level_number": level_number, "alias": body.alias},
        )

    return PatchLevelAliasResponse(id=str(existing.id), level_number=level_number, alias=body.alias)


@router.delete(
    "/areas/{area_id}",
    status_code=204,
    summary="Delete an Area — fail-closed if it is in use, never a silent cascade",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such area for this organization"},
        422: {"model": ProblemDetail, "description": "area_id is not a UUID"},
        409: {
            "model": ProblemDetail,
            "description": (
                "The area is linked to other data. `type` is "
                "`https://mobeats.io/problems/area-in-use`, `detail` is fixed, and the "
                "extension member `code` is one of: "
                + ", ".join(f"`{code.value}`" for code in AreaInUseCode)
                + ". When several reasons apply, `code` is the first in the order "
                "listed (`en_uso` is the fallback for an unforeseen foreign key). "
                "The body carries no counts and no ids."
            ),
        },
    },
)
async def delete_area(
    area_id: uuid.UUID,
    claims: Claims = Depends(require_org(_MANAGE_AREAS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> None:
    """spec api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso.

    FAIL-CLOSED, NUNCA CASCADA A CONTENIDO (decision del usuario, 2026-09-25):
    si el Area esta en uso por CUALQUIERA de los seis ejes de
    ``AREA_IN_USE_PRIORITY`` la respuesta es 409 con el ``code`` del primero que
    aplica, y NO se borra nada. Si ninguno aplica se borra, en la MISMA
    transaccion, el Area, sus 3 carpetas, sus 3 Niveles, los
    ``platform_permission_grants`` de esos Niveles, TODA fila de
    ``level_area_access`` cuyo sujeto es uno de esos Niveles o cuyo destino es
    el Area (Admin y Niveles de otras Areas incluidos), y sus subareas (sin
    usuarios a esta altura: el eje 2 lo garantiza). Los grants son
    configuracion, no contenido (areas-accesos-no-bloquean-borrado, 2026-09-28).

    Tres capas, en este orden:

    1. ``FOR UPDATE`` sobre el Area, sus Niveles, sus subareas y sus carpetas,
       ANTES de evaluar: una escritura concurrente que crearia un vinculo espera.
    2. UNA consulta evalua los seis ejes (``_AREA_IN_USE_SQL``).
    3. RED DE SEGURIDAD: lo que la evaluacion no ve —las conversaciones de otro
       dueño, invisibles bajo RLS, o una FK que nadie previo— lo encuentra la
       integridad referencial en el ``DELETE``. El 23503 se traduce POR NOMBRE
       de restriccion a ``conversaciones`` o ``en_uso``; nunca un 500. El
       ``try`` esta POR FUERA de ``session.begin()`` (como ``create_area``):
       la transaccion ya hizo rollback cuando el ``except`` corre, asi que no
       queda nada borrado.

    ``area_id`` es ``uuid.UUID`` en la firma para que un id mal formado sea un
    422 en el borde y no un ``DataError`` (500) contra la columna ``uuid``; hacia
    SQL viaja como texto canonico (mismo arreglo que ``users.py``). Las demas
    rutas ``/areas/{area_id}`` y ``/subareas/{subarea_id}`` siguen en ``str``:
    deuda declarada, fuera de este cambio.
    """
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            params = {"area_id": str(area_id)}
            if (await conn.execute(_LOCK_AREA_SQL, params)).first() is None:
                raise HTTPException(404, detail="No such area.")
            await conn.execute(_LOCK_AREA_LEVELS_SQL, params)
            await conn.execute(_LOCK_AREA_SUBAREAS_SQL, params)
            await conn.execute(_LOCK_AREA_FOLDERS_SQL, params)

            reason = (await conn.execute(_AREA_IN_USE_SQL, params)).scalar_one()
            if reason is not None:
                raise AreaInUseError(AreaInUseCode(reason))

            await conn.execute(_DELETE_PLATFORM_GRANTS_FOR_AREA_LEVELS_SQL, params)
            await conn.execute(_DELETE_LEVEL_ACCESS_OF_AREA_LEVELS_SQL, params)
            await conn.execute(_DELETE_LEVEL_ACCESS_TARGETING_AREA_SQL, params)
            await conn.execute(_DELETE_AREA_SUBAREAS_SQL, params)
            await conn.execute(_DELETE_AREA_LEVELS_SQL, params)
            await conn.execute(_DELETE_AREA_FOLDERS_SQL, params)
            await conn.execute(_DELETE_AREA_SQL, params)
    except IntegrityError as exc:
        if _sqlstate(exc) != _FOREIGN_KEY_VIOLATION:
            raise  # not a link: a legitimate 500, unchanged
        constraint = _violated_constraint(exc)
        # Server-side only: the constraint name never reaches the client.
        logger.warning(
            "delete_area: foreign key %s blocked the delete of an area the evaluation "
            "considered unused",
            constraint,
        )
        raise AreaInUseError(reason_for_violated_constraint(constraint)) from exc


@router.post(
    "/areas/{area_id}/subareas",
    status_code=201,
    response_model=SubareaWriteOut,
    summary="Create a Subarea under an Area — informative, no access impact",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such area for this organization"},
        409: {"model": ProblemDetail, "description": _DUPLICATE_SUBAREA_NAME_DETAIL},
    },
)
async def create_subarea(
    area_id: str,
    body: CreateSubareaRequest,
    claims: Claims = Depends(require_org(_MANAGE_SUBAREAS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> SubareaWriteOut:
    """spec api-endpoints §subareas-crud-sin-impacto-de-acceso."""
    subarea_id = str(uuid.uuid4())
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            area = (await conn.execute(_SELECT_AREA_SQL, {"id": area_id})).first()
            if area is None:
                raise HTTPException(404, detail="No such area.")

            await conn.execute(
                _INSERT_SUBAREA_SQL,
                {
                    "id": subarea_id,
                    "org_id": claims.org_id,
                    "area_id": area_id,
                    "name": body.name,
                },
            )
    except IntegrityError as exc:
        raise HTTPException(409, detail=_DUPLICATE_SUBAREA_NAME_DETAIL) from exc

    return SubareaWriteOut(id=subarea_id, area_id=area_id, name=body.name)


@router.patch(
    "/subareas/{subarea_id}",
    response_model=SubareaWriteOut,
    summary="Rename a Subarea — the only mutable field (UC-A3)",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such subarea for this organization"},
        409: {"model": ProblemDetail, "description": _DUPLICATE_SUBAREA_NAME_DETAIL},
    },
)
async def rename_subarea(
    subarea_id: str,
    body: PatchSubareaRequest,
    claims: Claims = Depends(require_org(_MANAGE_SUBAREAS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> SubareaWriteOut:
    """spec api-endpoints §subareas-crud-sin-impacto-de-acceso."""
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            existing = (await conn.execute(_SELECT_SUBAREA_SQL, {"id": subarea_id})).first()
            if existing is None:
                raise HTTPException(404, detail="No such subarea.")

            await conn.execute(_UPDATE_SUBAREA_NAME_SQL, {"id": subarea_id, "name": body.name})
    except IntegrityError as exc:
        raise HTTPException(409, detail=_DUPLICATE_SUBAREA_NAME_DETAIL) from exc

    return SubareaWriteOut(id=subarea_id, area_id=str(existing.area_id), name=body.name)


@router.delete(
    "/subareas/{subarea_id}",
    status_code=204,
    summary="Delete a Subarea — clears the user reference, never touches access",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such subarea for this organization"},
    },
)
async def delete_subarea(
    subarea_id: str,
    claims: Claims = Depends(require_org(_MANAGE_SUBAREAS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> None:
    """spec api-endpoints §subareas-crud-sin-impacto-de-acceso.

    Borrar una Sub-area MUST NOT cambiar ningun acceso resuelto: el acceso
    vive en ``users.level_id`` / ``level_area_access``, ninguno de los cuales
    esta indexado por Sub-area. La referencia colgante se evita con un
    UPDATE explicito ANTES del DELETE, en la misma transaccion -- no depende
    de que la FK ``users.subarea_id`` tenga ``ON DELETE SET NULL``.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

        existing = (await conn.execute(_SELECT_SUBAREA_SQL, {"id": subarea_id})).first()
        if existing is None:
            raise HTTPException(404, detail="No such subarea.")

        await conn.execute(_CLEAR_USER_SUBAREA_REFERENCE_SQL, {"id": subarea_id})
        await conn.execute(_DELETE_SUBAREA_SQL, {"id": subarea_id})


@router.put(
    "/areas/{area_id}/folders/{sensitivity}/link",
    response_model=PutFolderLinkResponse,
    summary="Link or change the Drive link of one of an Area's 3 fixed folders",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such area/folder for this organization"},
        409: {
            "model": DriveFolderAlreadyLinkedProblem,
            "description": "That Drive folder is already linked to another folder of the org",
        },
        422: {
            "model": ProblemDetail,
            "description": "sensitivity outside P/R/C, or a link Drive refused",
        },
        503: {
            "model": ProblemDetail,
            "description": "Drive could not be reached — the verdict is unknown, not negative",
        },
    },
)
async def put_folder_link(
    area_id: str,
    sensitivity: str,
    body: PutFolderLinkRequest,
    claims: Claims = Depends(require_org(_LINK_DRIVE_FOLDERS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    drive: DrivePort = Depends(get_drive_port),
    queue: QueuePort = Depends(get_queue_port),
    settings: Settings = Depends(get_settings),
) -> PutFolderLinkResponse:
    """spec api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive.

    MUST **validar que el link sea accesible en Drive antes de persistirlo**
    (D5). Hasta este ciclo este endpoint declaraba lo CONTRARIO -- la
    integracion real con Drive estaba fuera de alcance de
    `areas-folders-levels` y cualquier string no vacio se guardaba sin ninguna
    llamada de red. La consecuencia era un estado que el sistema no podia
    nombrar: "tiene link pero no se sabe si sirve".

    EL ORDEN DE LOS CUATRO PASOS ES NORMATIVO, NO UN DETALLE
    --------------------------------------------------------
    1. `sensitivity` y existencia de la carpeta se validan PRIMERO. La spec lo
       pide textualmente ("esa validacion MUST ocurrir antes de cualquier
       llamada a Drive"), y el motivo es concreto: un 422 que ya sabiamos
       responder no debe costar una llamada a la API de un tercero.
    2. La verificacion contra Drive corre con CERO transacciones abiertas. Hoy
       la unica forma de equivocarse en esto es deliberada: el bloque `async
       with sm() ... session.begin()` de abajo empieza DESPUES. Meter la
       llamada adentro mantendria una transaccion con locks tomada durante un
       round trip de red (design §Diagrama 1).
    3. La persistencia es una sola sentencia: link + identidad juntos, y en la
       MISMA transaccion se invalida el mapa de carpetas de la identidad vieja y
       de la nueva (correccion del review C-3). Sin eso, re-apuntar un link mal
       puesto dejaba ganando la entrada rancia: `_attribute` corta en el acierto
       de cache y ni siquiera llega a preguntar que collection esta vinculada
       hoy, asi que los archivos se seguian ingiriendo con la sensibilidad
       vieja. `invalidate_folder_subtree` existia y tenia un solo llamador — el
       evento de carpeta del feed— que este camino nunca dispara.
    4. El encolado va DESPUES del commit, y su fallo no revierte nada.

    MUST poder invocarse sin restriccion sobre una carpeta ya vinculada, para
    CAMBIAR el link (UC-A2): no hay ninguna verificacion de estado previo.
    """
    sensitivity_enum = SENSITIVITY_BY_MATRIX_CODE.get(sensitivity)
    if sensitivity_enum is None:
        raise HTTPException(422, detail="sensitivity must be one of P, R, C")

    # --- Paso 1: 404 ANTES de gastar una llamada a Drive --------------------- #
    # Esta lectura es una transaccion propia y corta, y se cierra antes del
    # round trip. Se vuelve a resolver la carpeta en el paso 3 -- releer es
    # barato; sostener un lock durante una llamada de red no lo es.
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

        folder = (
            await conn.execute(
                _SELECT_FOLDER_SQL,
                {"area_id": area_id, "sensitivity": sensitivity_enum.value},
            )
        ).first()
    if folder is None:
        raise HTTPException(404, detail="No such area/folder.")

    # --- Paso 2: la red, fuera de toda transaccion --------------------------- #
    verify = VerifyDriveLinkUseCase(drive, enforced=settings.drive_link_validation_enforced)
    try:
        target = await verify.execute(body.drive_link)
    except DriveError as exc:
        status_code, detail = _drive_error_response(exc)
        # El diagnostico crudo de Drive NUNCA viaja al cliente (design §RBAC /
        # `api-endpoints`: la respuesta no expone diagnostico ni configuracion
        # de la credencial). Va al log, donde lo lee quien opera.
        logger.warning(
            "put_folder_link_verification_failed: area_id=%s sensitivity=%s cause=%s: %s",
            area_id,
            sensitivity_enum.value,
            type(exc).__name__,
            exc,
        )
        raise HTTPException(status_code, detail=detail) from exc

    # --- Paso 3: link e identidad, en una sola sentencia --------------------- #
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

            updated = (
                await conn.execute(
                    _UPDATE_FOLDER_LINK_SQL,
                    {
                        "id": folder.id,
                        "drive_link": body.drive_link,
                        "drive_id": target.drive_id if target is not None else None,
                        "drive_folder_id": target.folder_id if target is not None else None,
                        "verified_at": datetime.now(UTC) if target is not None else None,
                        # `pendiente` = vinculada y verificada, todavia sin listar
                        # (tasks §0.2). Con la validacion degradada no hay
                        # identidad, y una carpeta sin identidad no tiene listado
                        # que esperar.
                        "sync_state": _DRIVE_SYNC_STATE_PENDING if target is not None else None,
                    },
                )
            ).first()
            # La carpeta existia en el paso 1 y la red tardo lo suyo: si
            # desaparecio en el medio, esto es un 404 honesto y no un 200 que no
            # escribio nada.
            if updated is None:
                raise HTTPException(404, detail="No such area/folder.")

            # LAS DOS CARPETAS, no solo la vieja (correccion del review C-3). La
            # nueva tambien puede arrastrar entradas rancias —de un vinculo
            # anterior de OTRA collection, o de una caminata que la resolvio
            # antes de que este `PUT` existiera—, y una entrada rancia sobre la
            # carpeta NUEVA atribuye sus archivos a la audiencia equivocada
            # exactamente igual.
            #
            # Va DENTRO de la transaccion que persiste la identidad: si el commit
            # se cae, el mapa tampoco tiene que haber cambiado.
            for stale_folder_id in {
                updated.previous_folder_id,
                target.folder_id if target is not None else None,
            }:
                if stale_folder_id is not None:
                    await conn.execute(
                        INVALIDATE_FOLDER_SUBTREE_SQL, {"folder_id": stale_folder_id}
                    )
    except IntegrityError as exc:
        # `ux_collections_drive_folder` — la MISMA carpeta de Drive ya esta
        # vinculada a otra collection de este org (RISK-004). Sin esta rama el
        # indice convierte una equivocacion corriente del Admin (pegar dos veces
        # el mismo link) en un 500, y un 500 no dice que hacer.
        #
        # El rollback ya deshizo el UPDATE y las invalidaciones: el estado
        # anterior queda intacto, que es lo correcto — no se vinculo nada.
        if _violated_constraint(exc) != _DRIVE_FOLDER_UNIQUE_INDEX:
            raise
        # La violacion exige un `drive_folder_id` no nulo, o sea `target` resuelto.
        folder_id = target.folder_id if target is not None else None
        owner = None
        if folder_id is not None:
            async with sm() as session, session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
                owner = (
                    await conn.execute(
                        _SELECT_DRIVE_FOLDER_OWNER_SQL,
                        {"drive_folder_id": folder_id, "id": folder.id},
                    )
                ).first()
        # Sin fila es la carrera: el conflicto fue real pero ya no se puede ubicar,
        # y el 409 viaja sin los dos miembros de extension.
        raise DriveFolderAlreadyLinkedError(
            area_name=owner.area_name if owner is not None else None,
            sensitivity=owner.sensitivity if owner is not None else None,
        ) from exc

    # --- Paso 4: el atajo. Perderlo NO pierde el vinculo --------------------- #
    # Gateado por DRIVE_SYNC_ENABLED (D25): el flag apaga los DOS disparadores,
    # el cron y este. Un flag que apagara solo el cron seria media palanca de
    # rollback -- el alta seguiria encolando contra un motor apagado.
    if target is not None and settings.drive_sync_enabled:
        try:
            await queue.enqueue(
                _INITIAL_SYNC_TASK,
                {
                    "org_id": claims.org_id,
                    "project_ids": [str(folder.id)],
                    "collection_id": str(folder.id),
                },
            )
        except Exception:
            # Excepcion ANCHA a proposito, y es el requisito, no una omision:
            # "Un fallo del encolado MUST NOT revertir el vinculo ni convertir
            # la respuesta en error". El vinculo ya esta verificado y
            # commiteado; la carpeta queda `pendiente` y el cron la recoge en su
            # siguiente corrida. Acotar el `except` a la excepcion de moda del
            # broker convertiria cualquier otra en un 500 que borraria el
            # trabajo util que YA se hizo.
            logger.warning(
                "put_folder_link_enqueue_failed: el vinculo quedo persistido y la carpeta "
                "pendiente; el cron la recoge. collection_id=%s",
                folder.id,
                exc_info=True,
            )

    return PutFolderLinkResponse(
        id=str(folder.id),
        area_id=area_id,
        sensitivity=sensitivity_enum.value,
        drive_link=body.drive_link,
    )


@router.get(
    "/areas/{area_id}",
    response_model=AreaDetailResponse,
    summary="Detail of one Area — its 3 folders with real link state, and its subareas",
    tags=["areas"],
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ProblemDetail, "description": "No such area for this organization"},
    },
)
async def get_area_detail(
    area_id: str,
    claims: Claims = Depends(require_org(_MANAGE_AREAS)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> AreaDetailResponse:
    """spec api-endpoints §get-detalle-de-area.

    Cierra la referencia colgada que la propia fase de spec de PR6 dejo:
    `get-areas-catalogo-asignable-con-niveles-y-subareas` excluye a proposito
    el link y la sensibilidad de cada carpeta y las difiere a "el endpoint de
    detalle de Area" -- este es ese endpoint.

    Gateado con `crear_editar_eliminar_areas` (NO `asignar_area_subarea_nivel`,
    la clave de `GET /areas`): es el permiso de la superficie que esta lectura
    alimenta -- la pantalla de administracion de Areas -- siguiendo el mismo
    precedente que `get-areas` (gatear con el permiso de la operacion a la que
    alimenta, no con uno de lectura generico).

    Las 3 carpetas se recorren en el orden de `Sensitivity` (P, R, C) -- el
    MISMO orden en que `POST /areas` las crea y en que el frontend las dibuja
    (`AreaDetail.tsx`'s `FIXED_FOLDERS`) -- para que un cliente no tenga que
    reordenar por su cuenta.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL

        area = (await conn.execute(_SELECT_AREA_SQL, {"id": area_id})).first()
        if area is None:
            raise HTTPException(404, detail="No such area.")

        folder_rows = (await conn.execute(_SELECT_AREA_FOLDERS_SQL, {"area_id": area_id})).all()
        subarea_rows = (
            await conn.execute(_SELECT_SUBAREAS_FOR_AREA_SQL, {"area_id": area_id})
        ).all()

    folders_by_sensitivity = {str(row.sensitivity): row for row in folder_rows}
    folders = [
        AreaDetailFolderOut(
            id=str(folders_by_sensitivity[sensitivity.value].id),
            sensitivity=sensitivity.value,
            drive_link=(
                None
                if folders_by_sensitivity[sensitivity.value].drive_link is None
                else str(folders_by_sensitivity[sensitivity.value].drive_link)
            ),
            linked=folders_by_sensitivity[sensitivity.value].drive_link is not None,
        )
        for sensitivity in Sensitivity
        if sensitivity.value in folders_by_sensitivity
    ]
    subareas = [AreaSubareaOut(id=str(row.id), name=str(row.name)) for row in subarea_rows]

    return AreaDetailResponse(
        id=str(area.id), name=str(area.name), folders=folders, subareas=subareas
    )
