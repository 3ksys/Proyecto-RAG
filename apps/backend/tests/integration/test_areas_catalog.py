"""Integration: ``GET /areas`` contra Postgres REAL (PR3b, unidad 1).

Spec: api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas

POR QUE ESTE ARCHIVO EXISTE AUNQUE ``tests/unit/test_areas_router.py`` YA CUBRE
EL CONTRATO
------------------------------------------------------------------------------
Los tests unitarios corren contra un ``_SpyConnection``: verifican QUE filas
agrupa el handler, pero NUNCA que el SQL sea valido ni que la forma de la
consulta sea la correcta. Lo que este modulo agrega, y nada mas:

1. **No hay producto cartesiano.** ``levels`` y ``subareas`` son DOS relaciones
   1-a-N sobre la misma Area, asi que una unica consulta con los dos JOIN
   devolveria ``3 x 2 = 6`` filas por Area, con cada Nivel repetido tantas
   veces como Sub-areas haya. Contra un doble esa consulta pasa: el spy
   devuelve las filas que el test le puso. Contra el motor, no.
2. **RLS aisla las tres tablas.** El catalogo lo lee el rol de la aplicacion
   con la GUC del tenant; que las politicas de ``areas``, ``area_levels`` y
   ``subareas`` esten TODAS puestas es una propiedad del motor, y si una
   faltara, el catalogo filtraria Areas de otra organizacion. Los unit tests no
   pueden verlo — el spy no aplica RLS.
3. El SQL compila: un nombre de columna mal escrito pasa las 7 aserciones
   unitarias sin una sola falla.

Patron de fixtures: el mismo de ``tests/integration/test_users_subject_assignment.py``.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.domain.value_objects.access import ADMIN_PERMISSION_KEYS
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BEARER = {"Authorization": "Bearer some.valid.token"}

_ORG_ID = str(uuid.uuid4())
#: La organizacion VECINA. Su Area no MUST aparecer en el catalogo del llamante.
_OTHER_ORG_ID = str(uuid.uuid4())
_ADMIN_ID = str(uuid.uuid4())

_AREA_TECH = str(uuid.uuid4())
_AREA_MKT = str(uuid.uuid4())
_FOREIGN_AREA = str(uuid.uuid4())
_LEVEL_IDS = [str(uuid.uuid4()) for _ in range(3)]
_SUBAREA_IDS = [str(uuid.uuid4()) for _ in range(2)]


async def _seed(owner_url: str) -> None:
    """Dos Areas propias (una con 3 Niveles + 2 Sub-areas) y una de otra org.

    Los 3 Niveles y las 2 Sub-areas de ``Tecnologia`` son el corazon del test 1:
    ``3 x 2 = 6`` es exactamente el numero que delata un JOIN cartesiano, y con
    una sola Sub-area (o ninguna, que es el estado real de todo despliegue hoy)
    el producto cartesiano seria INDISTINGUIBLE del agrupado correcto. La
    semilla escribe las dos Sub-areas justamente para que el defecto sea
    visible.
    """
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for org_id, name in ((_ORG_ID, "Org Catalogo"), (_OTHER_ORG_ID, "Org Vecina")):
                await conn.execute(
                    sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
                    {"id": org_id, "n": name},
                )
            for area_id, org_id, name in (
                (_AREA_TECH, _ORG_ID, "Tecnologia"),
                (_AREA_MKT, _ORG_ID, "Marketing"),
                (_FOREIGN_AREA, _OTHER_ORG_ID, "Area Vecina"),
            ):
                await conn.execute(
                    sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
                    {"id": area_id, "o": org_id, "n": name},
                )
            for index, level_id in enumerate(_LEVEL_IDS):
                await conn.execute(
                    sa.text(
                        "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                        "VALUES (:id, :o, :a, :n, :al)"
                    ),
                    {
                        "id": level_id,
                        "o": _ORG_ID,
                        "a": _AREA_TECH,
                        "n": index + 1,
                        "al": "Jefatura" if index == 1 else None,
                    },
                )
            for subarea_id, name in zip(_SUBAREA_IDS, ("Plataforma", "Datos"), strict=True):
                await conn.execute(
                    sa.text(
                        "INSERT INTO subareas (id, org_id, area_id, name) VALUES (:id, :o, :a, :n)"
                    ),
                    {"id": subarea_id, "o": _ORG_ID, "a": _AREA_TECH, "n": name},
                )
            await conn.execute(
                sa.text(
                    "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                    "VALUES (:id, :o, :a, 1, NULL)"
                ),
                {"id": str(uuid.uuid4()), "o": _OTHER_ORG_ID, "a": _FOREIGN_AREA},
            )
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def catalog_pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        owner_url = endpoint.owner_url()
        run_alembic_upgrade(owner_url)
        asyncio.run(_seed(owner_url))
        yield endpoint


@pytest.fixture(scope="module")
def catalog_app_engine_url(catalog_pg_container: PostgresEndpoint) -> str:
    return catalog_pg_container.async_url(_APP_USER, _APP_PASSWORD)


class _AdminResolver:
    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return ResolvedIdentity(
            user_id=_ADMIN_ID,
            org_id=_ORG_ID,
            status="active",
            email="admin@catalogo.test",
            display_name="Admin Catalogo",
            access=AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS),
        )


@pytest.fixture
def catalog_client(catalog_app_engine_url: str) -> Iterator[TestClient]:
    from mobeats_kb.api.main import app

    engine = create_async_engine(catalog_app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = Claims(
        sub=_ADMIN_ID,
        org_id=_ORG_ID,
        project_ids=(),
        roles={},
        jti="jti-catalog",
        exp=9_999_999_999,
    )
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = lambda: _AdminResolver()
    app.dependency_overrides[get_sessionmaker] = lambda: sm

    tc = TestClient(app, raise_server_exceptions=False)
    try:
        yield tc
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_get_areas_groups_the_two_one_to_many_relations_without_duplicating(
    catalog_client: TestClient,
) -> None:
    """3 Niveles x 2 Sub-areas MUST dar 3 y 2, no 6 y 6.

    El numero es la asercion: con una unica consulta con los dos JOIN, Postgres
    devuelve 6 filas por Area y un agrupador ingenuo emite cada Nivel dos veces
    y cada Sub-area tres. ES el defecto que ningun doble puede exhibir.
    """
    resp = catalog_client.get("/areas", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    areas = {area["name"]: area for area in resp.json()["areas"]}

    tech = areas["Tecnologia"]
    assert len(tech["levels"]) == 3, (
        f"3 Niveles y 2 Sub-areas MUST dar 3 Niveles, no {len(tech['levels'])} "
        "(6 delataria un JOIN cartesiano)"
    )
    assert len(tech["subareas"]) == 2, f"MUST dar 2 Sub-areas, no {len(tech['subareas'])}"
    assert [level["level_number"] for level in tech["levels"]] == [1, 2, 3]
    assert [level["id"] for level in tech["levels"]] == _LEVEL_IDS
    assert [level["alias"] for level in tech["levels"]] == [None, "Jefatura", None]
    assert sorted(subarea["name"] for subarea in tech["subareas"]) == ["Datos", "Plataforma"]

    # El Area sin hijos entra igual, con las dos listas vacias — es el estado
    # real de todo despliegue hoy (`subareas` no tiene ningun escritor).
    assert areas["Marketing"]["levels"] == []
    assert areas["Marketing"]["subareas"] == []


def test_get_areas_rls_hides_another_organizations_area_and_levels(
    catalog_client: TestClient,
) -> None:
    """El catalogo MUST NOT filtrar Areas ni Niveles de otra organizacion.

    Las tres tablas tienen su propia politica de aislamiento. Si a UNA le
    faltara, el catalogo ofreceria como asignable un ``level_id`` de otra
    organizacion — que ``POST /users`` rechazaria por FK compuesta, pero recien
    despues de haberlo mostrado como opcion valida. Un unit test no puede ver
    esto: el spy no aplica RLS.
    """
    resp = catalog_client.get("/areas", headers=_BEARER)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    ids = {area["id"] for area in body["areas"]}
    assert ids == {_AREA_TECH, _AREA_MKT}, f"RLS dejo pasar Areas ajenas: {ids}"
    assert _FOREIGN_AREA not in ids

    # Y ningun Nivel huerfano de la organizacion vecina se colo en ninguna Area
    # propia: el Nivel de `_FOREIGN_AREA` existe en la base.
    all_level_ids = [level["id"] for area in body["areas"] for level in area["levels"]]
    assert sorted(all_level_ids) == sorted(_LEVEL_IDS)
