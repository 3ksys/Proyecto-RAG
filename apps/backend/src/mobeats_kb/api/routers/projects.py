"""Router for GET /collections: name+id de cada COLECCION del acceso resuelto.

Dos correcciones sobre lo que esta linea decia antes — "returns name+id for
projects in the token claims" — y las dos importaban:

* LA FUENTE NO ES EL TOKEN. Es ``AccessProfile.collection_ids``, resuelto en
  Postgres por request (ADR-038). Leia ``claims.project_ids`` hasta PR2b; el
  docstring de ``list_collections`` ya contaba el cambio y por que no podia
  esperar a 2b.4, mientras esta linea seguia anunciando la fuente vieja.
* NO SON "projects". El SQL de abajo consulta ``collections``, y desde PR4
  ``project`` nombra OTRA cosa en este backend (``personal_projects``, el
  agrupador personal). La ruta era ``/projects`` porque renombrarla era la
  Decision 5 — ADR-040 rename-restante (esta PR3a) la resuelve: la ruta, el
  handler, el modelo de respuesta y el tag OpenAPI pasan a "colección". El
  MODULO se queda con este nombre de archivo (``projects.py``) por ahora:
  renombrar el archivo es un cambio de import path sin beneficio funcional,
  fuera del alcance de esta PR.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.middleware.auth import (
    get_current_access_profile,
    get_current_claims,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile

router = APIRouter()


class CollectionInfo(BaseModel):
    id: str
    name: str
    #: True cuando la coleccion tiene carpeta de Drive vinculada y por lo tanto
    #: es sincronizable. EL CRITERIO ES EL DEL MOTOR, no uno propio: identidad de
    #: unidad Y carpeta resueltas, las dos no nulas — el mismo predicado de
    #: ``_SELECT_COLLECTION_LINK`` en ``drive_sync_repository``. El "vinculado
    #: legacy" (``drive_link`` guardado sin identidad resuelta) NO cuenta: no hay
    #: carpeta que listar, asi que una pantalla que lo ofreciera mostraria una
    #: coleccion que nunca va a tener un solo evento.
    #:
    #: Es el UNICO dato de Drive que sale de aca: ni el id de unidad, ni el de
    #: carpeta, ni nada de la credencial.
    has_linked_drive_folder: bool


@router.get(
    "/collections",
    response_model=list[CollectionInfo],
    summary="List collections accessible to the current user",
    tags=["collections"],
)
async def list_collections(
    claims: Claims = Depends(get_current_claims),
    access: AccessProfile = Depends(get_current_access_profile),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> list[CollectionInfo]:
    """Return id + name + Drive-link flag for each collection in the RESOLVED set.

    EL BOOLEANO SE DERIVA EN ESTA MISMA CONSULTA, no en una por coleccion: las
    tres columnas viven en ``collections``, asi que pedirlo aparte seria N+1
    peticiones para dibujar un desplegable. No hay columna nueva ni migracion:
    es una proyeccion.

    PR2b: leia ``claims.project_ids``, o sea el conjunto que el token cargaba.
    Ahora lee ``AccessProfile.collection_ids``, resuelto en Postgres por request
    (ADR-038) — la MISMA fuente que autoriza los otros 13 endpoints. Que sea la
    misma es lo que impide que este listado muestre una carpeta que
    ``require()`` despues rechaza.

    POR QUE NO PODIA ESPERAR A 2b.4: cuando ``role_grants`` se dropea,
    ``claims.project_ids`` queda en ``()`` para todo el mundo. Este endpoint no
    habria fallado — habria devuelto ``[]``, o sea "no tenes ninguna carpeta",
    en silencio y con 200.
    """
    if not access.collection_ids:
        return []

    ids = list(access.collection_ids)

    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            result = await conn.execute(
                text(
                    "SELECT id, name, "
                    "(drive_id IS NOT NULL AND drive_folder_id IS NOT NULL) "
                    "FROM collections WHERE id = ANY(:ids)"
                ),
                {"ids": ids},
            )
            rows = result.fetchall()

    return [
        CollectionInfo(id=str(row[0]), name=str(row[1]), has_linked_drive_folder=bool(row[2]))
        for row in rows
    ]
