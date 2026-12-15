"""Integration: el sujeto opcional del alta y `PATCH /users/{id}` contra Postgres REAL.

Spec: api-endpoints
  §post-users-crea-usuario-pending-con-area-y-nivel-o-admin
  §patch-users-asigna-el-sujeto-de-un-usuario-existente

POR QUE ESTE ARCHIVO EXISTE AUNQUE `tests/unit/test_users_router.py` YA CUBRE
LAS MISMAS RAMAS
-----------------------------------------------------------------------------
Los tests unitarios corren contra un `_SpyConnection`: verifican QUE SQL se
manda y con que parametros, pero NUNCA que ese SQL sea valido. Un nombre de
columna mal escrito en `_UPDATE_USER_SUBJECT_SQL`, un `LEFT JOIN` que no
compila, o un CHECK que rechaza la escritura pasan las 26 aserciones unitarias
sin una sola falla. Lo que este modulo agrega es exactamente eso y nada mas:

1. el `LEFT JOIN subareas` devuelve fila con las columnas en NULL cuando el
   cuerpo no trae Sub-area — la propiedad de la que depende el sujeto opcional,
   y es del MOTOR, no del handler;
2. el `UPDATE` persiste, y `users_subject_shape` no lo rechaza;
3. un usuario SIN sujeto sigue apareciendo en `GET /users` — el `LEFT JOIN` de
   `_LIST_USERS_SQL` esta puesto a proposito, y si se filtrara, el unico que
   puede asignarle sujeto no lo veria;
4. la incoherencia cross-area se rechaza **con las FKs compuestas satisfechas**:
   el Nivel y la Sub-area son los dos de la organizacion correcta, asi que
   ninguna constraint se opone. Contra un doble esa propiedad no se puede
   afirmar — habria que creerle al fixture.

Patron de fixtures: el mismo de `dup_client` en `test_api_endpoints.py` y de
`test_mvp1_access_model.py` (testcontainers + `alembic upgrade head`, siembra
con el rol owner, requests con el rol de la app).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker, create_async_engine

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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BEARER = {"Authorization": "Bearer some.valid.token"}

_ORG_ID = str(uuid.uuid4())
_ADMIN_ID = str(uuid.uuid4())
#: El usuario que nace SIN sujeto — el estado de un alta self-service.
_UNASSIGNED_ID = str(uuid.uuid4())
_AREA_ID = str(uuid.uuid4())
_FOREIGN_AREA_ID = str(uuid.uuid4())
_LEVEL_ID = str(uuid.uuid4())
_SUBAREA_ID = str(uuid.uuid4())
#: Sub-area de OTRA area, con la MISMA org: las dos FKs compuestas la aceptan.
_FOREIGN_SUBAREA_ID = str(uuid.uuid4())


async def _seed(owner_url: str) -> None:
    """Org + dos Areas + un Nivel + dos Sub-areas + dos usuarios.

    La Sub-area foranea es el corazon del test 4: pertenece a la MISMA
    organizacion, asi que `(subarea_id, org_id)` la valida sin objetar. Lo unico
    que la rechaza es la comparacion de `area_id` que hace el handler.
    """
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
                {"id": _ORG_ID, "n": "Org Sujeto"},
            )
            for area_id, name in ((_AREA_ID, "Tecnologia"), (_FOREIGN_AREA_ID, "Marketing")):
                await conn.execute(
                    sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
                    {"id": area_id, "o": _ORG_ID, "n": name},
                )
            await conn.execute(
                sa.text(
                    "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                    "VALUES (:id, :o, :a, 2, 'Jefatura')"
                ),
                {"id": _LEVEL_ID, "o": _ORG_ID, "a": _AREA_ID},
            )
            for subarea_id, area_id, name in (
                (_SUBAREA_ID, _AREA_ID, "Plataforma"),
                (_FOREIGN_SUBAREA_ID, _FOREIGN_AREA_ID, "Contenidos"),
            ):
                await conn.execute(
                    sa.text(
                        "INSERT INTO subareas (id, org_id, area_id, name) VALUES (:id, :o, :a, :n)"
                    ),
                    {"id": subarea_id, "o": _ORG_ID, "a": area_id, "n": name},
                )
            for user_id, email, display_name, is_admin in (
                (_ADMIN_ID, "admin@sujeto.test", "Admin Sujeto", True),
                (_UNASSIGNED_ID, "sin.sujeto@sujeto.test", "Sin Sujeto", False),
            ):
                await conn.execute(
                    sa.text(
                        "INSERT INTO users "
                        "(id, org_id, email, display_name, status, is_admin, idp_subject) "
                        "VALUES (:id, :o, :e, :d, 'active', :adm, :idp)"
                    ),
                    {
                        "id": user_id,
                        "o": _ORG_ID,
                        "e": email,
                        "d": display_name,
                        "adm": is_admin,
                        # `users_active_requires_idp_subject` hace IMPOSIBLE una
                        # fila `active` sin sujeto de IdP: la activacion es del
                        # primer login (D6). La semilla lo respeta en vez de
                        # sembrar `pending`, porque el objetivo del PATCH tiene
                        # que ser un usuario REAL y activo. (Lo aprendi por la
                        # via caraya: la primera version de esta semilla
                        # escribia `active` sin `idp_subject` y las 5 fixtures
                        # murieron con CheckViolationError.)
                        "idp": f"idp|{user_id}",
                    },
                )
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def subject_pg_container() -> Iterator[PostgresEndpoint]:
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
def subject_app_engine_url(subject_pg_container: PostgresEndpoint) -> str:
    return subject_pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def subject_app_conn(subject_app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(subject_app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


class _AdminResolver:
    """``get_identity_resolver`` que devuelve el sujeto Admin con sus 6 permisos.

    El resolver REAL leeria `platform_permission_grants`, que la semilla del
    modelo de acceso puebla; se sustituye porque lo que este modulo verifica es
    el SQL de negocio contra el motor, no la resolucion de identidad (que tiene
    sus propios tests en `test_access_matrix_seed.py`). La base sigue siendo
    real para todo lo demas.
    """

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return ResolvedIdentity(
            user_id=_ADMIN_ID,
            org_id=_ORG_ID,
            status="active",
            email="admin@sujeto.test",
            display_name="Admin Sujeto",
            access=AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS),
        )


@pytest.fixture
def subject_client(subject_app_engine_url: str) -> Iterator[TestClient]:
    """TestClient sobre la app real, con sessionmaker REAL y sujeto Admin."""
    from mobeats_kb.api.main import app

    engine = create_async_engine(subject_app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = Claims(
        sub=_ADMIN_ID,
        org_id=_ORG_ID,
        project_ids=(),
        roles={},
        jti="jti-subject",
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


async def _read_subject_columns(conn: AsyncConnection, user_id: str) -> tuple[Any, Any, bool]:
    async with conn.begin():
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        row = (
            await conn.execute(
                sa.text("SELECT level_id, subarea_id, is_admin FROM users WHERE id = :id"),
                {"id": user_id},
            )
        ).first()
    assert row is not None, f"el usuario {user_id} tiene que existir en la base"
    return row.level_id, row.subarea_id, bool(row.is_admin)


async def test_post_users_without_a_subject_persists_and_stays_visible_in_the_listing(
    subject_client: TestClient, subject_app_conn: AsyncConnection
) -> None:
    """Alta sin sujeto -> 201, la fila queda sin Nivel, y `GET /users` la MUESTRA.

    La segunda mitad es la que no se puede afirmar contra un doble: el
    `LEFT JOIN` de `_LIST_USERS_SQL` esta puesto a proposito, y si fuera un
    `INNER` este usuario DESAPARECERIA del listado de gestion — o sea que el
    unico que puede asignarle Area y Nivel no lo veria. Un alta que crea filas
    invisibles es peor que una que falla.
    """
    email = f"nuevo.{uuid.uuid4().hex[:8]}@sujeto.test"
    resp = subject_client.post(
        "/users",
        json={"first_name": "Nuevo", "last_name": "Sin Sujeto", "email": email},
        headers=_BEARER,
    )
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    created_id = resp.json()["id"]
    assert resp.json()["subject"]["level_id"] is None

    level_id, subarea_id, is_admin = await _read_subject_columns(subject_app_conn, created_id)
    assert level_id is None
    assert subarea_id is None
    assert is_admin is False

    listing = subject_client.get("/users", headers=_BEARER)
    assert listing.status_code == 200, listing.text
    rows = {row["id"]: row for row in listing.json()["users"]}
    assert created_id in rows, (
        "un usuario SIN sujeto MUST seguir apareciendo en GET /users: si se "
        "filtrara, el unico que puede asignarle sujeto no lo veria"
    )
    assert rows[created_id]["subject"] == {
        "is_admin": False,
        "area_id": None,
        "area_name": None,
        "subarea_id": None,
        "subarea_name": None,
        "level_id": None,
        "level_number": None,
        "level_alias": None,
    }


async def test_post_users_with_the_pair_and_no_subarea_is_accepted_by_the_engine(
    subject_client: TestClient, subject_app_conn: AsyncConnection
) -> None:
    """Par completo sin Sub-area -> 201, contra el `LEFT JOIN` REAL.

    Esta es la propiedad del MOTOR de la que depende que la Sub-area sea
    opcional: con `JOIN subareas` un `subarea_id` NULL devuelve cero filas y
    este mismo cuerpo era 422. Ningun doble puede afirmarlo — el spy devuelve
    las filas que el test le puso.
    """
    email = f"conpar.{uuid.uuid4().hex[:8]}@sujeto.test"
    resp = subject_client.post(
        "/users",
        json={
            "first_name": "Con",
            "last_name": "Par",
            "email": email,
            "area_id": _AREA_ID,
            "level_id": _LEVEL_ID,
        },
        headers=_BEARER,
    )
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    assert resp.json()["subject"] == {
        "is_admin": False,
        "area_id": _AREA_ID,
        "area_name": "Tecnologia",
        "subarea_id": None,
        "subarea_name": None,
        "level_id": _LEVEL_ID,
        "level_number": 2,
        "level_alias": "Jefatura",
    }

    level_id, subarea_id, _is_admin = await _read_subject_columns(
        subject_app_conn, resp.json()["id"]
    )
    assert str(level_id) == _LEVEL_ID
    assert subarea_id is None


async def test_patch_users_assigns_the_subject_and_the_row_is_persisted(
    subject_client: TestClient, subject_app_conn: AsyncConnection
) -> None:
    """La via de desbloqueo, de punta a punta: el UPDATE persiste y el CHECK no lo rechaza.

    `users_subject_shape` es `NOT (is_admin AND level_id IS NOT NULL)`, asi que
    escribir un Nivel sobre un Miembro tiene que ser aceptado. Verificarlo
    requiere el motor: contra un doble, un CHECK que lo rechazara seria
    invisible y el 500 aparecerian en produccion.
    """
    resp = subject_client.patch(
        f"/users/{_UNASSIGNED_ID}",
        json={"area_id": _AREA_ID, "subarea_id": _SUBAREA_ID, "level_id": _LEVEL_ID},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["subject"] == {
        "is_admin": False,
        "area_id": _AREA_ID,
        "area_name": "Tecnologia",
        "subarea_id": _SUBAREA_ID,
        "subarea_name": "Plataforma",
        "level_id": _LEVEL_ID,
        "level_number": 2,
        "level_alias": "Jefatura",
    }

    level_id, subarea_id, is_admin = await _read_subject_columns(subject_app_conn, _UNASSIGNED_ID)
    assert str(level_id) == _LEVEL_ID, "el UPDATE tiene que haber PERSISTIDO, no solo respondido"
    assert str(subarea_id) == _SUBAREA_ID
    assert is_admin is False, "la asignacion de sujeto MUST NOT tocar el tipo"


async def test_patch_users_rejects_a_foreign_subarea_with_both_composite_fks_satisfied(
    subject_client: TestClient, subject_app_conn: AsyncConnection
) -> None:
    """El eje que NINGUNA constraint cubre, probado con las constraints CONFORMES.

    `_FOREIGN_SUBAREA_ID` es de la MISMA organizacion, asi que
    `(subarea_id, org_id)` la acepta; su `area_id` es otro, y `area_levels` y
    `subareas` apuntan a `areas` por SEPARADO. Sin la comparacion del handler
    esta fila entra y queda un sujeto que no significa nada.

    El estado previo se LEE en el momento en vez de asumirse, asi que el test no
    depende del orden de ejecucion (este repo corre con `pytest-randomly`).
    Comparar la fila contra su estado anterior —cualquiera que sea— prueba que
    el 422 no escribio NADA, y no solo que respondio 422.
    """
    before = await _read_subject_columns(subject_app_conn, _UNASSIGNED_ID)

    resp = subject_client.patch(
        f"/users/{_UNASSIGNED_ID}",
        json={
            "area_id": _AREA_ID,
            "subarea_id": _FOREIGN_SUBAREA_ID,
            "level_id": _LEVEL_ID,
        },
        headers=_BEARER,
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert resp.status_code != 500, "un cuerpo incoherente es 422, no una violacion de FK"

    after = await _read_subject_columns(subject_app_conn, _UNASSIGNED_ID)
    assert after == before, "el 422 MUST NO haber escrito nada"


async def test_patch_users_rejects_a_level_from_another_area(
    subject_client: TestClient, subject_app_conn: AsyncConnection
) -> None:
    """El OTRO eje que ninguna constraint cubre: el nivel contra el area declarada.

    `area_levels` y `subareas` apuntan a `areas` por separado, asi que el par
    `(level_id, org_id)` acepta un nivel de CUALQUIER area de la organizacion.
    Solo el handler compara `lv.area_id` contra el `area_id` del cuerpo.

    Este test existe porque la guarda NO tenia matador: mutando su `raise` a
    `pass` la suite quedaba en 31 passed. Y el primer intento de mutacion la
    habia reportado muerta por borrar el `raise` dejando un `if` vacio — murio de
    IndentationError, exit 2. **Una mutacion que muere por sintaxis no prueba
    nada sobre la cobertura**, y el codigo de salida es lo unico que lo distingue.

    `_LEVEL_ID` pertenece a Tecnologia; el cuerpo declara Marketing. No hace
    falta sembrar un nivel mas: el cruce ya esta con lo que hay.

    Se compara la fila contra su estado ANTERIOR, leido en el momento, para
    probar que el 422 no escribio nada y no solo que respondio 422.
    """
    before = await _read_subject_columns(subject_app_conn, _UNASSIGNED_ID)

    resp = subject_client.patch(
        f"/users/{_UNASSIGNED_ID}",
        json={"area_id": _FOREIGN_AREA_ID, "level_id": _LEVEL_ID},
        headers=_BEARER,
    )

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert resp.status_code != 500, "un cuerpo incoherente es 422, no una violacion de FK"

    after = await _read_subject_columns(subject_app_conn, _UNASSIGNED_ID)
    assert after == before, "el 422 MUST NO haber escrito nada"


async def test_patch_users_clearing_the_subject_persists_the_nulls(
    subject_client: TestClient, subject_app_conn: AsyncConnection
) -> None:
    """`{}` retira el sujeto, y los NULL quedan escritos en la base.

    Sin esta rama una asignacion equivocada no se revierte por API. Corre al
    final del modulo porque deja la fila en su estado inicial.
    """
    resp = subject_client.patch(f"/users/{_UNASSIGNED_ID}", json={}, headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["subject"]["level_id"] is None

    level_id, subarea_id, _is_admin = await _read_subject_columns(subject_app_conn, _UNASSIGNED_ID)
    assert level_id is None
    assert subarea_id is None
