"""Integration: clasificar una coleccion existente, contra Postgres real.

Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
Spec: areas-folders-levels §area-con-tres-carpetas-y-tres-niveles-creados-automaticamente

POR QUE ESTO EXISTE
-------------------
`collections.sensitivity` nace NULL y sin backfill, el resolver descarta toda
coleccion sin clasificar, y NINGUN endpoint escribe esa columna: el unico
escritor de `sensitivity` en todo `src/` y `scripts/` es el INSERT de la semilla,
que crea colecciones NUEVAS y nunca actualiza las existentes. O sea que el corpus
que existia antes del eje de sensibilidad no se puede recuperar por producto.

POR QUE UN SCRIPT Y NO UN ENDPOINT
-----------------------------------
`areas-folders-levels §area-con-tres-carpetas-...` tiene un MUST vivo: "se
intenta ... cambiar su sensibilidad via API -> la operacion es rechazada con un
error explicito". Un endpoint que escriba `sensitivity` lo falsifica
directamente. Ademas `sensitivity` decide quien ve que: escribirla es del mismo
nivel de privilegio que `seed_access_matrix.py` y `bootstrap_admin.py`, que son
scripts por la misma razon.

Y HAY UN LIMITE ESTRUCTURAL QUE SE MIDE ACA, NO SE RAZONA
-----------------------------------------------------------
`collections_area_sensitivity_uq` es UNIQUE sobre `(org_id, area_id,
sensitivity)` con `WHERE sensitivity IS NOT NULL`, y la semilla crea las 3
carpetas de cada area. Entonces "clasificar en el lugar" solo funciona mientras
la carpeta destino NO exista todavia: en un area ya sembrada, el par esta
tomado y la base rechaza la operacion. Eso no es un bug del script — es el
modelo diciendo que ahi la remediacion ya no es clasificar sino MOVER contenido,
que es una decision humana y no un `UPDATE`.
`test_adopting_a_folder_that_already_exists_is_refused_by_the_unique_index` es
la medicion de ese limite.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.application.services.collection_classification import (
    classification_statement,
    diagnosis_statement,
    report_statement,
)
from mobeats_kb.domain.value_objects.access import Sensitivity
from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    _CLASSIFIED_COLLECTIONS_SQL,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture
async def owner_conn(pg_container: PostgresEndpoint) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _use_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


async def _new_org(conn: AsyncConnection, name: str) -> str:
    org_id = str(uuid.uuid4())
    await _use_org(conn, org_id)
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"), {"id": org_id, "n": name}
    )
    await conn.commit()
    return org_id


async def _new_area(conn: AsyncConnection, *, org_id: str, name: str) -> str:
    area_id = str(uuid.uuid4())
    await _use_org(conn, org_id)
    await conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
        {"id": area_id, "o": org_id, "n": name},
    )
    await conn.commit()
    return area_id


async def _new_collection(
    conn: AsyncConnection,
    *,
    org_id: str,
    name: str,
    area_id: str | None = None,
    sensitivity: str | None = None,
) -> str:
    collection_id = str(uuid.uuid4())
    await _use_org(conn, org_id)
    await conn.execute(
        sa.text(
            "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
            "VALUES (:id, :o, :n, :a, :s)"
        ),
        {"id": collection_id, "o": org_id, "n": name, "a": area_id, "s": sensitivity},
    )
    await conn.commit()
    return collection_id


async def _new_source(conn: AsyncConnection, *, org_id: str, collection_id: str, name: str) -> str:
    source_id = str(uuid.uuid4())
    await _use_org(conn, org_id)
    await conn.execute(
        sa.text(
            "INSERT INTO sources (id, org_id, collection_id, name, source_type) "
            "VALUES (:id, :o, :c, :n, 'manual')"
        ),
        {"id": source_id, "o": org_id, "c": collection_id, "n": name},
    )
    await conn.commit()
    return source_id


async def _classify(
    conn: AsyncConnection,
    *,
    org_id: str,
    collection_id: str,
    area_id: str,
    sensitivity: Sensitivity,
) -> list[str]:
    sql, params = classification_statement(
        org_id=org_id,
        collection_id=collection_id,
        area_id=area_id,
        sensitivity=sensitivity,
    )
    await _use_org(conn, org_id)
    rows = (await conn.execute(sa.text(sql), params)).fetchall()
    await conn.commit()
    return [str(row.id) for row in rows]


async def _resolver_sees(conn: AsyncConnection, org_id: str) -> set[str]:
    """Lo que el resolver de accesos considera CLASIFICADO, con SU propio WHERE.

    Se importa la constante del adapter en vez de reescribir el predicado: un
    test que re-deletrea el WHERE pasa aunque el resolver cambie el suyo, y esa
    divergencia es justamente el defecto que se esta cerrando.
    """
    await _use_org(conn, org_id)
    rows = (await conn.execute(_CLASSIFIED_COLLECTIONS_SQL, {"org": org_id})).fetchall()
    return {str(row.id) for row in rows}


async def test_classifying_an_unclassified_collection_makes_it_visible_to_the_resolver(
    owner_conn: AsyncConnection,
) -> None:
    """El camino feliz, medido contra el predicado real del resolver."""
    org_id = await _new_org(owner_conn, "Org con corpus previo")
    area_id = await _new_area(owner_conn, org_id=org_id, name="Tecnologia")
    collection_id = await _new_collection(owner_conn, org_id=org_id, name="Corpus historico")

    assert collection_id not in await _resolver_sees(owner_conn, org_id)

    updated = await _classify(
        owner_conn,
        org_id=org_id,
        collection_id=collection_id,
        area_id=area_id,
        sensitivity=Sensitivity.CONFIDENCIAL,
    )

    assert updated == [collection_id]
    assert collection_id in await _resolver_sees(owner_conn, org_id)


async def test_an_already_classified_collection_cannot_be_reclassified(
    owner_conn: AsyncConnection,
) -> None:
    """La ventana que el MUST de la API cierra por la puerta.

    `areas-folders-levels` exige que cambiar la sensibilidad de una carpeta sea
    rechazado. Si el camino de remediacion pudiera hacerlo, "no hay endpoint"
    seria una propiedad de la superficie HTTP y no del sistema: bastaria correr
    el script para degradar `Confidencial` a `Publico interno` y publicarle el
    corpus a la organizacion entera.
    """
    org_id = await _new_org(owner_conn, "Org con carpeta ya clasificada")
    area_id = await _new_area(owner_conn, org_id=org_id, name="Tecnologia")
    collection_id = await _new_collection(
        owner_conn,
        org_id=org_id,
        name="Tecnologia - Confidencial",
        area_id=area_id,
        sensitivity=Sensitivity.CONFIDENCIAL.value,
    )

    updated = await _classify(
        owner_conn,
        org_id=org_id,
        collection_id=collection_id,
        area_id=area_id,
        sensitivity=Sensitivity.PUBLICO_INTERNO,
    )

    assert updated == [], "una coleccion ya clasificada NO se puede reclasificar"

    await _use_org(owner_conn, org_id)
    still = (
        await owner_conn.execute(
            sa.text("SELECT sensitivity FROM collections WHERE id = :id"), {"id": collection_id}
        )
    ).scalar_one()
    assert still == Sensitivity.CONFIDENCIAL.value


async def test_adopting_a_folder_that_already_exists_is_refused_by_the_unique_index(
    owner_conn: AsyncConnection,
) -> None:
    """EL LIMITE ESTRUCTURAL, medido: en un area ya sembrada no se puede clasificar.

    `collections_area_sensitivity_uq` hace biyectivo `(area, sensibilidad)`. La
    semilla crea las 3 carpetas de cada area, asi que despues de sembrar el par
    esta TOMADO y la base rechaza la adopcion. La consecuencia practica es la
    que el runbook del script tiene que decir en voz alta: ahi la remediacion ya
    no es un `UPDATE` de metadatos, es mover contenido entre carpetas con
    permisos distintos — una decision humana, no un flag.
    """
    org_id = await _new_org(owner_conn, "Org ya sembrada")
    area_id = await _new_area(owner_conn, org_id=org_id, name="Tecnologia")
    await _new_collection(
        owner_conn,
        org_id=org_id,
        name="Tecnologia - Publico interno",
        area_id=area_id,
        sensitivity=Sensitivity.PUBLICO_INTERNO.value,
    )
    legacy_id = await _new_collection(owner_conn, org_id=org_id, name="Corpus historico")

    with pytest.raises(IntegrityError) as excinfo:
        await _classify(
            owner_conn,
            org_id=org_id,
            collection_id=legacy_id,
            area_id=area_id,
            sensitivity=Sensitivity.PUBLICO_INTERNO,
        )
    await owner_conn.rollback()

    assert "collections_area_sensitivity_uq" in str(excinfo.value)

    # Y la coleccion sigue sin clasificar: el rechazo no dejo un estado a medias.
    await _use_org(owner_conn, org_id)
    sensitivity = (
        await owner_conn.execute(
            sa.text("SELECT sensitivity FROM collections WHERE id = :id"), {"id": legacy_id}
        )
    ).scalar_one()
    assert sensitivity is None


async def test_classification_cannot_reach_a_collection_of_another_organisation(
    owner_conn: AsyncConnection,
) -> None:
    """`org_id` en el WHERE, no solo el GUC.

    El script corre como owner y el owner sortea RLS en todo lo que no tenga
    `FORCE`. Que el predicado de organizacion viaje en la sentencia es lo que
    impide que un `--org-id` mal tipeado clasifique el corpus del vecino.
    """
    victim_org = await _new_org(owner_conn, "Org victima")
    attacker_org = await _new_org(owner_conn, "Org atacante")
    area_id = await _new_area(owner_conn, org_id=attacker_org, name="Tecnologia")
    victim_collection = await _new_collection(owner_conn, org_id=victim_org, name="Corpus ajeno")

    updated = await _classify(
        owner_conn,
        org_id=attacker_org,
        collection_id=victim_collection,
        area_id=area_id,
        sensitivity=Sensitivity.PUBLICO_INTERNO,
    )

    assert updated == []


async def test_the_report_lists_what_the_resolver_discards_ordered_by_content_size(
    owner_conn: AsyncConnection,
) -> None:
    """El reporte es lo que convierte "algo esta mal" en una lista de decisiones.

    Ordenado por cantidad de fuentes DESC a proposito: la coleccion con mas
    contenido es la que mas dano esta haciendo mientras siga invisible, y es la
    primera que el operador tiene que clasificar.
    """
    org_id = await _new_org(owner_conn, "Org para el reporte")
    area_id = await _new_area(owner_conn, org_id=org_id, name="Tecnologia")

    classified = await _new_collection(
        owner_conn,
        org_id=org_id,
        name="Tecnologia - Publico interno",
        area_id=area_id,
        sensitivity=Sensitivity.PUBLICO_INTERNO.value,
    )
    small = await _new_collection(owner_conn, org_id=org_id, name="Corpus chico")
    big = await _new_collection(owner_conn, org_id=org_id, name="Corpus grande")
    # Clasificada pero SIN area: el resolver tambien la descarta, asi que el
    # reporte tiene que listarla. Un predicado que mirara solo `sensitivity`
    # la dejaria invisible en las dos puntas.
    arealess = await _new_collection(
        owner_conn,
        org_id=org_id,
        name="Sin area",
        sensitivity=Sensitivity.RESTRINGIDO.value,
    )

    await _new_source(owner_conn, org_id=org_id, collection_id=small, name="uno")
    for index in range(3):
        await _new_source(owner_conn, org_id=org_id, collection_id=big, name=f"grande-{index}")

    sql, params = report_statement(org_id=org_id)
    await _use_org(owner_conn, org_id)
    rows = (await owner_conn.execute(sa.text(sql), params)).fetchall()

    assert [str(row.id) for row in rows] == [big, small, arealess]
    assert [row.source_count for row in rows] == [3, 1, 0]
    assert classified not in {str(row.id) for row in rows}


async def test_the_diagnosis_reads_the_row_the_update_refused_to_touch(
    owner_conn: AsyncConnection,
) -> None:
    """Cero filas actualizadas tiene tres causas; el script tiene que decir cual.

    "No existe", "es de otra org" y "ya esta clasificada" producen el MISMO
    resultado vacio. Sin la lectura de diagnostico, el operador ve `0 rows` y no
    sabe si tipeo mal el id o si acaba de intentar una reclasificacion.
    """
    org_id = await _new_org(owner_conn, "Org para el diagnostico")
    area_id = await _new_area(owner_conn, org_id=org_id, name="Tecnologia")
    collection_id = await _new_collection(
        owner_conn,
        org_id=org_id,
        name="Tecnologia - Restringido",
        area_id=area_id,
        sensitivity=Sensitivity.RESTRINGIDO.value,
    )

    sql, params = diagnosis_statement(org_id=org_id, collection_id=collection_id)
    await _use_org(owner_conn, org_id)
    row = (await owner_conn.execute(sa.text(sql), params)).first()

    assert row is not None
    assert row.sensitivity == Sensitivity.RESTRINGIDO.value
    assert str(row.area_id) == area_id

    missing_sql, missing_params = diagnosis_statement(
        org_id=org_id, collection_id=str(uuid.uuid4())
    )
    assert (await owner_conn.execute(sa.text(missing_sql), missing_params)).first() is None
