"""Integration: el esquema del modelo de acceso MVP1 (unidad 2a.1, Migracion 2).

Spec: rls-multitenancy §toda-tabla-nueva-de-tenant-nace-con-rls-y-fks-compuestas
Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
Design: `design.md`, "Migracion 2 (PR2a) — areas, niveles, grants".

Strict TDD: escritos ANTES de la migracion (RED -> GREEN). Corren contra un
Postgres REAL via testcontainers, porque RLS y las FKs compuestas son
propiedades del motor y ningun doble las tiene.

LO QUE ESTE MODULO NO HACE
--------------------------
No verifica "las tablas existen" y para. Las tres propiedades que de verdad
sostienen el modelo son otras, y cada una tiene su test:

1. RLS ENABLE **y** FORCE. Solo ``ENABLE`` deja al owner sin filtrar, que es
   como se escribe una tabla de tenant que parece aislada y no lo esta.
2. Fail-closed sin GUC: sin ``app.current_org_id`` la lectura devuelve 0 filas
   y NO lanza. Si lanzara, alguien "arreglaria" el error abriendo la politica.
3. Ninguna FK nueva hacia una tabla de tenant es simple. Una FK simple sobre
   ``area_id`` permite apuntar a un area de OTRA organizacion: el mismo vector
   cross-tenant que los 2 tests CRITICAL cubren para ``role_grants``.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.domain.value_objects.access import Sensitivity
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
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/

#: El objetivo del downgrade es la revision EXPLICITA anterior, jamas ``-1``.
#: ``-1`` significa "revertir lo que hoy sea head", asi que la primera
#: migracion no relacionada que aterrice arriba hace que este test revierta ESA
#: y falle apuntando a algo que no esta roto. Ya paso una vez en este repo.
_DOWN_REVISION = "a4b5c6d7e8f9"

#: Las 4 tablas que la Migracion 2 agrega. Escrita UNA vez: los tres tests de
#: abajo la recorren entera, asi que agregar una tabla al DDL y olvidarla aca
#: es lo unico que puede dejar una tabla nueva sin cubrir.
_NEW_TENANT_TABLES = (
    "subareas",
    "area_levels",
    "level_area_access",
    "platform_permission_grants",
)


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


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


async def _seed_org_with_area(conn: AsyncConnection) -> tuple[str, str, str]:
    """Crear org + area + su Nivel 1. Devuelve ``(org_id, area_id, level_id)``."""
    org_id, area_id, level_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    await _set_org(conn, org_id)
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"), {"id": org_id, "n": "Org"}
    )
    await conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
        {"id": area_id, "o": org_id, "n": f"Area {area_id[:8]}"},
    )
    await conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :o, :a, 1)"
        ),
        {"id": level_id, "o": org_id, "a": area_id},
    )
    return org_id, area_id, level_id


# --------------------------------------------------------------------------- #
# rls-multitenancy: RLS habilitada Y forzada, fail-closed, FKs compuestas       #
# --------------------------------------------------------------------------- #


async def test_new_mvp1_tables_have_rls_enabled_and_forced(app_conn: AsyncConnection) -> None:
    """Spec: ``relrowsecurity`` y ``relforcerowsecurity`` son ``true`` en las 4 tablas.

    ``FORCE`` es la mitad que se olvida: sin el, el OWNER de la tabla lee todo,
    y las semillas y migraciones corren justamente como owner.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
                "WHERE relname = ANY(:names)"
            ),
            {"names": list(_NEW_TENANT_TABLES)},
        )
    ).fetchall()

    seen = {r.relname: (r.relrowsecurity, r.relforcerowsecurity) for r in rows}
    assert set(seen) == set(_NEW_TENANT_TABLES), f"tabla nueva sin crear: {sorted(seen)}"
    for table, flags in seen.items():
        assert flags == (True, True), f"{table} tiene RLS {flags}, se esperaba (True, True)"


async def test_new_mvp1_tables_fail_closed_without_guc(
    owner_conn: AsyncConnection, app_conn: AsyncConnection
) -> None:
    """Spec: sin ``app.current_org_id`` la lectura devuelve 0 filas y NO lanza.

    Sembramos una fila real primero: contar 0 sobre una tabla vacia es un test
    que no puede fallar. El control positivo —la MISMA lectura con el GUC
    puesto devuelve 1— es lo que distingue "fail-closed" de "tabla vacia".
    """
    org_id, area_id, level_id = await _seed_org_with_area(owner_conn)
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :o, 'level', :lvl, :a, :s)"
        ),
        {
            "id": str(uuid.uuid4()),
            "o": org_id,
            "lvl": level_id,
            "a": area_id,
            "s": Sensitivity.RESTRINGIDO.value,
        },
    )
    await owner_conn.commit()

    blind = (
        await app_conn.execute(
            sa.text("SELECT count(*) FROM level_area_access WHERE org_id = :o"), {"o": org_id}
        )
    ).scalar_one()
    assert blind == 0

    await _set_org(app_conn, org_id)
    visible = (
        await app_conn.execute(
            sa.text("SELECT count(*) FROM level_area_access WHERE org_id = :o"), {"o": org_id}
        )
    ).scalar_one()
    assert visible == 1, "el 0 de arriba seria vacuo si la fila tampoco se ve CON el GUC"


async def test_new_mvp1_foreign_keys_are_composite_with_org_id(app_conn: AsyncConnection) -> None:
    """Spec: ninguna FK nueva hacia una tabla de tenant es simple.

    Se enumeran las FKs de las tablas nuevas (mas las columnas nuevas de
    ``users`` y ``conversations``) hacia ``areas``/``area_levels``/``subareas``,
    y cada una MUST llevar ``org_id`` en LOS DOS lados. Las FKs hacia ``orgs``
    quedan fuera a proposito: ``orgs`` es la raiz del tenant, su PK ya ES el
    ``org_id``, asi que exigirle una segunda columna no tiene sentido.

    SE RESUELVEN LOS ``attnum`` A NOMBRES, Y ESO ES LO QUE HACE AL TEST DECIR LO
    QUE SU NOMBRE PROMETE. Antes solo se comparaban ARIDADES (``len(conkey) >= 2``
    y ``len(confkey) == len(conkey)``), o sea "es compuesta", que NO es "lleva
    ``org_id``": cambiar ``(subject_level_id, org_id)`` por
    ``(subject_level_id, area_id)`` en la migracion deja la aridad en 2 de los dos
    lados y sobrevivia entero. Bajar al catalogo por el nombre de columna es la
    misma tecnica que ``test_personal_projects_migration.py`` ya usa con
    ``confdelsetcols``.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                """
                SELECT con.conname,
                       src.relname AS src_table,
                       tgt.relname AS tgt_table,
                       con.conkey,
                       con.confkey,
                       (SELECT array_agg(att.attname ORDER BY k.ord)
                          FROM unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord)
                          JOIN pg_attribute att
                            ON att.attrelid = con.conrelid
                           AND att.attnum = k.attnum) AS src_cols,
                       (SELECT array_agg(att.attname ORDER BY k.ord)
                          FROM unnest(con.confkey) WITH ORDINALITY AS k(attnum, ord)
                          JOIN pg_attribute att
                            ON att.attrelid = con.confrelid
                           AND att.attnum = k.attnum) AS tgt_cols
                FROM pg_constraint con
                JOIN pg_class src ON src.oid = con.conrelid
                JOIN pg_class tgt ON tgt.oid = con.confrelid
                WHERE con.contype = 'f'
                  AND src.relname = ANY(:srcs)
                  AND tgt.relname = ANY(:tgts)
                """
            ),
            {
                "srcs": [*_NEW_TENANT_TABLES, "users", "conversations"],
                "tgts": ["areas", "area_levels", "subareas", "users", "collections"],
            },
        )
    ).fetchall()

    # Sin esta linea el test PASA con la Migracion 2 ausente: las FKs viejas de
    # `conversations` ya son compuestas, asi que el bucle de abajo no tendria
    # nada que reprobar. Verificado: en el RED de esta unidad era el UNICO test
    # del modulo que pasaba, y pasaba por esa razon.
    sources = {row.src_table for row in rows}
    assert set(_NEW_TENANT_TABLES) <= sources, (
        f"tablas nuevas sin ninguna FK hacia una tabla de tenant: "
        f"{sorted(set(_NEW_TENANT_TABLES) - sources)}"
    )
    for row in rows:
        assert len(row.conkey) >= 2, (
            f"{row.conname} ({row.src_table} -> {row.tgt_table}) es una FK SIMPLE; "
            "una FK simple permite apuntar a una fila de OTRA organizacion"
        )
        assert len(row.confkey) == len(row.conkey)
        # La aridad sola es "es compuesta", no "lleva org_id". Sin estas dos
        # aserciones, una FK compuesta por DOS columnas equivocadas
        # —p. ej. (subject_level_id, area_id)— pasa igual, y el tenant deja de
        # estar en el par sin que nada se ponga rojo.
        assert "org_id" in row.src_cols, (
            f"{row.conname} ({row.src_table} -> {row.tgt_table}) es compuesta pero "
            f"NO incluye org_id del lado origen: {list(row.src_cols)}"
        )
        assert "org_id" in row.tgt_cols, (
            f"{row.conname} ({row.src_table} -> {row.tgt_table}) es compuesta pero "
            f"NO incluye org_id del lado destino: {list(row.tgt_cols)}"
        )


# --------------------------------------------------------------------------- #
# level-access-grants: la forma del sujeto y la biyeccion (area, sensibilidad)  #
# --------------------------------------------------------------------------- #


async def test_level_area_access_rejects_a_row_whose_subject_shape_is_wrong(
    owner_conn: AsyncConnection,
) -> None:
    """``subject_kind='admin'`` con ``subject_level_id`` es una fila imposible.

    El CHECK de forma es lo que hace que "el sujeto es un Nivel O el Admin" sea
    una propiedad del motor y no una convencion que el codigo respeta por
    costumbre.
    """
    org_id, area_id, level_id = await _seed_org_with_area(owner_conn)

    with pytest.raises(IntegrityError) as excinfo:
        await owner_conn.execute(
            sa.text(
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'admin', :lvl, :a, :s)"
            ),
            {
                "id": str(uuid.uuid4()),
                "o": org_id,
                "lvl": level_id,
                "a": area_id,
                "s": Sensitivity.CONFIDENCIAL.value,
            },
        )
    assert "level_area_access_subject_shape" in str(excinfo.value)
    await owner_conn.rollback()


async def test_collections_sensitivity_is_unique_per_area(owner_conn: AsyncConnection) -> None:
    """D1: ``(area_id, sensitivity)`` es BIYECTIVO con una coleccion.

    Sin este indice, dos carpetas ``Confidencial`` en la misma area harian que
    el par que la UI usa como clave del checkbox dejara de identificar UNA
    coleccion, y el resolver devolveria las dos.
    """
    org_id, area_id, _level = await _seed_org_with_area(owner_conn)
    insert = sa.text(
        "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
        "VALUES (:id, :o, :n, :a, :s)"
    )
    params = {"o": org_id, "a": area_id, "s": Sensitivity.CONFIDENCIAL.value}
    await owner_conn.execute(insert, {**params, "id": str(uuid.uuid4()), "n": "Confidencial"})

    with pytest.raises(IntegrityError) as excinfo:
        await owner_conn.execute(
            insert, {**params, "id": str(uuid.uuid4()), "n": "Confidencial bis"}
        )
    assert "collections_area_sensitivity_uq" in str(excinfo.value)
    await owner_conn.rollback()


async def test_a_user_without_subject_is_allowed_but_admin_with_level_is_not(
    owner_conn: AsyncConnection,
) -> None:
    """El usuario SIN sujeto es un estado VALIDO — y es el que 2a.6 necesita.

    ``identity-provisioning`` exige que un usuario auto-aprovisionado quede
    "sin Area, sin Nivel y sin marca de administrador". Un CHECK que obligara a
    ser admin O tener nivel volveria imposible ese estado, y con el la unica
    forma de cerrar el fail-open — ademas de romper la propia migracion sobre
    cualquier fila de ``users`` preexistente. Lo que SI MUST ser imposible es
    la combinacion contradictoria: admin CON nivel (§3, tipos mutuamente
    excluyentes).
    """
    org_id, _area, level_id = await _seed_org_with_area(owner_conn)

    await owner_conn.execute(
        sa.text(
            "INSERT INTO users (id, org_id, email, display_name) VALUES (:id, :o, :e, 'Sin sujeto')"
        ),
        {"id": str(uuid.uuid4()), "o": org_id, "e": f"{uuid.uuid4()}@t.test"},
    )
    unassigned = (
        await owner_conn.execute(
            sa.text("SELECT is_admin, level_id FROM users WHERE org_id = :o AND display_name = :d"),
            {"o": org_id, "d": "Sin sujeto"},
        )
    ).first()
    assert unassigned is not None
    assert unassigned.is_admin is False
    assert unassigned.level_id is None

    with pytest.raises(IntegrityError) as excinfo:
        await owner_conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name, is_admin, level_id) "
                "VALUES (:id, :o, :e, 'Contradictorio', true, :lvl)"
            ),
            {"id": str(uuid.uuid4()), "o": org_id, "e": f"{uuid.uuid4()}@t.test", "lvl": level_id},
        )
    assert "users_subject_shape" in str(excinfo.value)
    await owner_conn.rollback()


async def test_conversations_scope_kind_check_admits_only_general_and_selection(
    owner_conn: AsyncConnection,
) -> None:
    """``scope_kind='area'`` ya no es una forma legal (consulta-multi-area-coleccion).

    Re-apuntado desde ``test_conversations_scope_shape_ties_area_id_to_scope_kind``:
    ``a6b7c8d9e0f1`` retiro ``conversations.area_id`` y ``conversations_scope_shape``
    (el area vive en ``conversation_scope_entries``, D7), asi que la forma que
    ese test protegia ya no existe. Lo que queda por proteger es el conjunto de
    ``scope_kind``: ``'area'`` MUST ser rechazado por el CHECK nuevo. Control
    positivo incluido: la MISMA fila con ``'selection'`` inserta bien, asi que el
    rechazo no puede atribuirse a la forma general de la fila.
    """
    org_id, area_id, _level = await _seed_org_with_area(owner_conn)
    user_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("INSERT INTO users (id, org_id, email, display_name) VALUES (:id, :o, :e, 'U')"),
        {"id": user_id, "o": org_id, "e": f"{uuid.uuid4()}@t.test"},
    )
    await owner_conn.commit()
    await _set_org(owner_conn, org_id)

    with pytest.raises(IntegrityError) as excinfo:
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
                "VALUES (:id, :o, :u, 'T', 'area')"
            ),
            {"id": str(uuid.uuid4()), "o": org_id, "u": user_id},
        )
    assert "conversations_scope_kind_check" in str(excinfo.value)
    await owner_conn.rollback()

    await _set_org(owner_conn, org_id)
    del area_id
    await owner_conn.execute(
        sa.text(
            "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :o, :u, 'T', 'selection')"
        ),
        {"id": str(uuid.uuid4()), "o": org_id, "u": user_id},
    )
    await owner_conn.rollback()


# --------------------------------------------------------------------------- #
# Contrato de rollback y coherencia entre el DDL y el catalogo de dominio       #
# --------------------------------------------------------------------------- #


def _run_alembic(target: str, database_url: str, verb: str) -> subprocess.CompletedProcess[str]:
    """Correr ``alembic <verb> <target>`` como lo corre produccion: un subproceso.

    No la API de Python: ``env.py`` construye ``Settings()`` en tiempo de
    import, y este es el comando exacto que ejecuta un operador.
    """
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        check=False,
    )


async def test_mvp1_migration_downgrade_removes_everything_and_upgrade_restores(
    owner_engine_url: str,
) -> None:
    """El ``downgrade()`` se EJECUTA, no se declara.

    Un ``downgrade()`` que nadie corre es prosa: la primera vez que hace falta
    es tambien la primera vez que se descubre que no funciona. Este test lo
    corre de verdad y vuelve a subir, porque el contenedor es de modulo y los
    demas tests necesitan el esquema completo.
    """
    down = _run_alembic(_DOWN_REVISION, owner_engine_url, "downgrade")
    assert down.returncode == 0, f"downgrade fallo:\n{down.stdout}\n{down.stderr}"

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            leftovers = (
                await conn.execute(
                    sa.text(
                        "SELECT tablename FROM pg_tables WHERE schemaname='public' "
                        "AND tablename = ANY(:names)"
                    ),
                    {"names": list(_NEW_TENANT_TABLES)},
                )
            ).fetchall()
            assert not leftovers, f"tablas sobrevivientes: {[r[0] for r in leftovers]}"

            # El indice y las columnas NO caen con las tablas: se dropean
            # explicitamente o quedan como residuo. Es justo lo que un
            # downgrade que "solo dropea tablas" deja atras.
            idx = (
                await conn.execute(
                    sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"),
                    {"i": "collections_area_sensitivity_uq"},
                )
            ).fetchall()
            assert not idx, "collections_area_sensitivity_uq sobrevivio al downgrade"

            cols = (
                await conn.execute(
                    sa.text(
                        "SELECT table_name, column_name FROM information_schema.columns "
                        "WHERE table_schema='public' AND ("
                        "  (table_name='collections'  AND column_name='sensitivity') "
                        "OR(table_name='users'        AND column_name IN "
                        "     ('is_admin','level_id','subarea_id')) "
                        "OR(table_name='conversations' AND column_name IN "
                        "     ('scope_kind','area_id')))"
                    )
                )
            ).fetchall()
            assert not cols, f"columnas sobrevivientes: {[tuple(c) for c in cols]}"
    finally:
        await engine.dispose()

    up = _run_alembic("head", owner_engine_url, "upgrade")
    assert up.returncode == 0, f"re-upgrade fallo:\n{up.stdout}\n{up.stderr}"


async def test_the_ddl_check_and_the_domain_catalog_agree_on_the_sensitivity_literals(
    app_conn: AsyncConnection,
) -> None:
    """Los literales del CHECK y los de ``Sensitivity`` MUST coincidir.

    La migracion repite los tres literales a proposito —una migracion es
    historia inmutable y no puede importar codigo que cambia— asi que lo unico
    que ata las dos copias es este test. Sin el, agregar una sensibilidad al
    enum dejaria un valor que el dominio acepta y el CHECK rechaza: la fila no
    se escribe, el resolver nunca la ve, y el checkbox de la UI queda
    decorativo sin que ningun error lo diga.
    """
    definitions = (
        await app_conn.execute(
            sa.text(
                "SELECT con.conname, pg_get_constraintdef(con.oid) AS condef "
                "FROM pg_constraint con JOIN pg_class rel ON rel.oid = con.conrelid "
                "WHERE con.contype = 'c' AND rel.relname = ANY(:tables)"
            ),
            {"tables": ["collections", "level_area_access"]},
        )
    ).fetchall()

    sensitivity_checks = [row.condef for row in definitions if "sensitivity" in row.condef]
    assert len(sensitivity_checks) == 2, (
        "se esperaban DOS CHECK de sensibilidad (collections y level_area_access), "
        f"se encontraron {len(sensitivity_checks)}: {sensitivity_checks}"
    )
    for definition in sensitivity_checks:
        for member in Sensitivity:
            assert f"'{member.value}'" in definition, (
                f"el literal {member.value!r} del catalogo de dominio no esta en el CHECK: "
                f"{definition}"
            )


async def test_a_conversation_created_without_declaring_a_scope_defaults_to_general(
    owner_conn: AsyncConnection,
) -> None:
    """El DEFAULT es ``'general'``, y NO es un detalle de estilo.

    Con ``DEFAULT 'area'`` —lo que escribe el design— el CHECK de forma exige
    ``area_id NOT NULL`` y TODO INSERT que no nombre las dos columnas nuevas es
    rechazado: el unico camino de creacion que existe hoy, tanto en produccion
    como en 56 tests de integracion. Medido: esa version de la migracion los
    puso a los 56 en rojo con
    ``violates check constraint "conversations_scope_shape"``.

    El codigo que puebla el scope es la unidad 3.5, en PR3. Hasta entonces
    'general' es lo unico que describe la verdad —la conversacion no tiene
    area— y ademas es la direccion segura: en General el conjunto puede ser
    vacio y eso degrada a 0 chunks sin error.
    """
    org_id, _area, _level = await _seed_org_with_area(owner_conn)
    user_id = str(uuid.uuid4())
    conversation_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("INSERT INTO users (id, org_id, email, display_name) VALUES (:id, :o, :e, 'U')"),
        {"id": user_id, "o": org_id, "e": f"{uuid.uuid4()}@t.test"},
    )
    # Un INSERT que no nombra `scope_kind` (desde `a6b7c8d9e0f1` tampoco existe
    # `area_id`): el DEFAULT es lo que se mide.
    await owner_conn.execute(
        sa.text(
            "INSERT INTO conversations (id, org_id, owner_user_id, title) "
            "VALUES (:id, :o, :u, 'Sin scope declarado')"
        ),
        {"id": conversation_id, "o": org_id, "u": user_id},
    )

    row = (
        await owner_conn.execute(
            sa.text(
                "SELECT c.scope_kind, (SELECT count(*) FROM conversation_scope_entries e "
                "WHERE e.conversation_id = c.id) AS entries FROM conversations c WHERE c.id = :id"
            ),
            {"id": conversation_id},
        )
    ).first()
    assert row is not None
    assert row.scope_kind == "general"
    assert row.entries == 0, "a General conversation MUST NOT have scope entries"
    await owner_conn.rollback()
