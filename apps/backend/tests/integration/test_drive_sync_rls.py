"""Integration tests: RLS on the three tables the Drive sync introduces.

Spec ``rls-multitenancy`` §``rls-en-las-tablas-nuevas-del-sync-de-drive``:
RLS ENABLED **and** FORCED, isolation policy by ``org_id``, composite FKs, and
fail-closed behaviour (0 rows, not an exception) when the GUC is absent.

WHAT IS ASSERTED BY CATALOGUE AND WHAT BY BEHAVIOUR
---------------------------------------------------
Behaviour decides wherever it can. ``FORCE ROW LEVEL SECURITY`` is the one
property that cannot be observed behaviourally here — the owner in this
container is ``postgres``, a SUPERUSER bypasses RLS regardless of FORCE, so a
"connect as owner and see nothing" test would stay green with FORCE removed.
``relforcerowsecurity`` is therefore read straight off ``pg_class``. Same
reasoning as ``test_personal_projects_migration.py``.

C2 IS PINNED HERE, NOT ONLY IN PROSE
------------------------------------
``design.md`` asked to widen the ``CHECK`` of ``sources.status`` with
``'suspended'``. That was resolved AGAINST the design (tasks §0.4 C2): the
suspension is a fact about sync and lives in ``drive_file_state.state``, while
``sources.status`` keeps describing INGESTION. A test asserts the check
constraint is untouched, because "we decided not to do it" leaves nothing a
grep can find.

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
Read this file's result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_rls.py --no-cov

reporting ``N passed / 0 skipped``, or do not read it as a result at all.

Strict TDD: written BEFORE the migration existed (RED -> GREEN).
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
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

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

# The revision under test and the one right before it, so the downgrade test
# targets an EXPLICIT revision instead of a relative step (a relative `-1` would
# silently follow whatever lands on top of this one next).
_REVISION = "a0b1c2d3e4f5"
_DOWN_REVISION = "f9a0b1c2d3e4"

# Las dos ultimas las agrega `drive-sync-event-log` (D3). Entran a ESTA tupla
# a proposito: los cuatro MUST de `rls-en-las-tablas-nuevas-del-sync-de-drive`
# se afirman recorriendola, asi que una tabla nueva que no este aca es una
# tabla que ningun test de este modulo alcanza.
_DRIVE_TABLES = (
    "drive_sync_cursor",
    "drive_folder_map",
    "drive_file_state",
    "drive_sync_file_events",
    "drive_sync_runs",
)
# The tenant tables a composite FK must point at with org_id in the tuple.
_TENANT_TARGETS = ("collections", "sources", "area_folders")

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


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
    """Connection as ``mobeats_app`` (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


def _run_alembic(target: str, database_url: str, *, verb: str) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <verb> <target>`` the way production does."""
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=180,
    )


@pytest.fixture(scope="module")
async def seeded(owner_engine_url: str) -> dict[str, str]:
    """One org + one collection + one file-state row per org.

    Seeded as the OWNER with the GUC set per org, because FORCE RLS applies to
    the owner too. Exactly one row per org so a leak is a count of 2, which no
    off-by-one can produce accidentally.
    """
    created: dict[str, str] = {}
    engine = create_async_engine(owner_engine_url)
    for org_id, label in ((ORG_A, "a"), (ORG_B, "b")):
        collection_id = str(uuid.uuid4())
        created[f"collection_{label}"] = collection_id
        async with engine.begin() as conn:
            await _set_org(conn, org_id)
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org_id, "n": f"Org {label.upper()}"},
            )
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": collection_id, "org": org_id, "n": f"Folder {label.upper()}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_cursor (id, org_id, drive_id, page_token) "
                    "VALUES (:id, :org, :drive, :tok)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "drive": f"0AF{label}",
                    "tok": f"token-{label}",
                },
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_folder_map (id, org_id, folder_id, collection_id) "
                    "VALUES (:id, :org, :folder, :coll)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "folder": f"folder-{label}",
                    "coll": collection_id,
                },
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_file_state "
                    "(id, org_id, drive_id, file_id, collection_id, state, relative_path) "
                    "VALUES (:id, :org, :drive, :file, :coll, 'pending', :path)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "drive": f"0AF{label}",
                    "file": f"file-{label}",
                    "coll": collection_id,
                    "path": f"Confidencial/{label}.docx",
                },
            )
            # Una corrida y UN evento por org. La bitacora entra al seed porque
            # el test de fail-closed cuenta filas: sobre una tabla vacia, el
            # cero que afirma no prueba nada.
            run_id = str(uuid.uuid4())
            created[f"run_{label}"] = run_id
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_runs "
                    "(id, org_id, run_id, kind, drive_id, collection_id, started_at) "
                    "VALUES (:id, :org, :run, 'corpus', :drive, :coll, now())"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "run": run_id,
                    "drive": f"0AF{label}",
                    "coll": collection_id,
                },
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_file_events "
                    "(id, org_id, run_id, collection_id, file_id, code, severity) "
                    "VALUES (:id, :org, :run, :coll, :file, 'dispatched', 'info')"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "run": run_id,
                    "coll": collection_id,
                    "file": f"file-{label}",
                },
            )
    await engine.dispose()
    return created


async def test_new_drive_sync_tables_have_rls_enabled_and_forced(
    app_conn: AsyncConnection,
) -> None:
    """``relrowsecurity`` AND ``relforcerowsecurity`` are true on all three.

    ENABLE alone is not enough: without FORCE the table owner — which is the
    migration role, and in some deployments the same role the app connects as —
    reads every tenant.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
                "WHERE relname = ANY(:names) AND relkind = 'r'"
            ),
            {"names": list(_DRIVE_TABLES)},
        )
    ).fetchall()

    found = {row[0]: (row[1], row[2]) for row in rows}
    assert set(found) == set(_DRIVE_TABLES)
    for table, (enabled, forced) in found.items():
        assert enabled is True, f"{table} has no RLS"
        assert forced is True, f"{table} does not FORCE RLS"


async def test_new_drive_sync_tables_fail_closed_without_guc(
    app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """No ``app.current_org_id`` => 0 rows, and NOT an exception.

    Seeded rows exist (the isolation test below proves it), so a zero here is
    the policy filtering, not an empty table. Failing closed matters because a
    crash would be noticed while a silent "everything" would not.
    """
    assert seeded  # the fixture really ran
    for table in _DRIVE_TABLES:
        count = (
            await app_conn.execute(sa.text(f"SELECT count(*) FROM {table}"))  # noqa: S608
        ).scalar_one()
        assert count == 0, f"{table} leaked {count} rows with no tenant GUC"


async def test_rls_drive_file_state_filtered_by_org(
    app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """With the GUC set, the app role sees ITS org and only its org.

    Both orgs hold exactly one row, so "1" is the only correct answer and "2"
    is the leak this whole mechanism exists to prevent.
    """
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        rows = (
            await app_conn.execute(sa.text("SELECT org_id::text, file_id FROM drive_file_state"))
        ).fetchall()
    assert [(ORG_A, "file-a")] == [(row[0], row[1]) for row in rows]

    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        rows = (
            await app_conn.execute(sa.text("SELECT org_id::text, file_id FROM drive_file_state"))
        ).fetchall()
    assert [(ORG_B, "file-b")] == [(row[0], row[1]) for row in rows]


async def test_rls_drive_sync_event_log_filtered_by_org(
    app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """La bitacora no se lee cross-tenant.

    Es la MISMA propiedad que el test de estado por archivo, y va en su propio
    verificador por una razon concreta: son dos policies distintas, escritas en
    dos `CREATE POLICY` distintos, y la segunda es una copia de la primera. El
    lugar donde un predicado se degrada es justamente la copia.

    Cada org tiene exactamente un evento, asi que "1" es la unica respuesta
    correcta y "2" es la fuga.
    """
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        rows = (
            await app_conn.execute(
                sa.text("SELECT org_id::text, file_id FROM drive_sync_file_events")
            )
        ).fetchall()
    assert [(ORG_A, "file-a")] == [(row[0], row[1]) for row in rows]

    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        rows = (
            await app_conn.execute(
                sa.text("SELECT org_id::text, file_id FROM drive_sync_file_events")
            )
        ).fetchall()
    assert [(ORG_B, "file-b")] == [(row[0], row[1]) for row in rows]


async def test_new_drive_sync_foreign_keys_are_composite_with_org_id(
    app_conn: AsyncConnection,
) -> None:
    """Every FK from a new table into a tenant table carries ``org_id``.

    A single-column ``collection_id`` FK would let a row of org A point at a
    collection of org B: FK validation is NOT subject to RLS, so the policy
    predicate cannot close this. Only the constraint can.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                """
                SELECT c.conname,
                       src.relname  AS source_table,
                       tgt.relname  AS target_table,
                       (SELECT array_agg(a.attname ORDER BY k.ord)
                          FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord)
                          JOIN pg_attribute a
                            ON a.attrelid = c.conrelid AND a.attnum = k.attnum) AS cols
                  FROM pg_constraint c
                  JOIN pg_class src ON src.oid = c.conrelid
                  JOIN pg_class tgt ON tgt.oid = c.confrelid
                 WHERE c.contype = 'f'
                   AND src.relname = ANY(:sources)
                   AND tgt.relname = ANY(:targets)
                """
            ),
            {"sources": list(_DRIVE_TABLES), "targets": list(_TENANT_TARGETS)},
        )
    ).fetchall()

    # No-vacuidad, y ahora por NOMBRE: la tabla que no aparezca aca es una
    # tabla cuyas FKs este test no mira, y un piso numerico (`>= 3`) no lo
    # delata — se cumple igual con la bitacora entera afuera. El cursor no
    # figura porque es del corpus y deliberadamente no tiene FK de tenant.
    with_tenant_fks = {row[1] for row in rows}
    assert with_tenant_fks == {
        "drive_folder_map",
        "drive_file_state",
        "drive_sync_file_events",
        "drive_sync_runs",
    }, f"el catalogo devolvio {sorted(with_tenant_fks)}"
    for name, source_table, target_table, cols in rows:
        assert "org_id" in cols, f"{source_table}.{name} -> {target_table} is not tenant-bound"
        assert len(cols) >= 2, f"{source_table}.{name} -> {target_table} is a simple FK"


async def test_drive_file_state_rejects_a_collection_from_another_org(
    app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """The composite FK is enforced, not merely declared.

    The catalogue test above proves the SHAPE; this proves the BEHAVIOUR — an
    org-A row naming an org-B collection is refused by Postgres.
    """
    with pytest.raises(sa.exc.DBAPIError):
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO drive_file_state "
                    "(id, org_id, drive_id, file_id, collection_id, state) "
                    "VALUES (:id, :org, '0AFa', 'cross-tenant', :coll, 'pending')"
                ),
                {"id": str(uuid.uuid4()), "org": ORG_A, "coll": seeded["collection_b"]},
            )


async def test_sources_status_check_still_excludes_suspended(
    app_conn: AsyncConnection,
) -> None:
    """C2: ``sources.status`` does NOT grow a ``'suspended'`` value.

    ``design.md`` proposed widening this CHECK so "the badge would not lie".
    Resolved against it: when a document is suspended the INGESTION did
    complete — the chunks were cut by a sync-level decision. Putting a sync fact
    inside the ingestion column reintroduces exactly the defect that splitting
    ``Estado`` from ``Sincronización`` exists to close.

    This is the only artefact that can fail if somebody later "completes" the
    design by adding the value.
    """
    definition = (
        await app_conn.execute(
            sa.text(
                "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "WHERE t.relname = 'sources' AND c.contype = 'c' "
                "AND pg_get_constraintdef(c.oid) LIKE '%status%'"
            )
        )
    ).scalar_one()
    assert "suspended" not in definition
    assert "'completed'" in definition


async def test_collections_carries_the_resolved_drive_identity_and_sync_state(
    app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """D13: the corpus identity is persisted, not re-derived from the link text.

    ``drive_link IS NOT NULL AND drive_id IS NULL`` is the legacy state the
    migration leaves untouched on purpose (no network backfill inside Alembic),
    so the three columns are nullable and the row seeded without them still
    reads back as unlinked-legacy.
    """
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await app_conn.execute(
            sa.text(
                "UPDATE collections SET drive_link = :link, drive_id = :drive, "
                "drive_folder_id = :folder, drive_link_verified_at = now(), "
                "drive_sync_state = 'pendiente' WHERE id = :id"
            ),
            {
                "link": "https://drive.google.com/drive/folders/folder-a",
                "drive": "0AFa",
                "folder": "folder-a",
                "id": seeded["collection_a"],
            },
        )
        row = (
            await app_conn.execute(
                sa.text(
                    "SELECT drive_id, drive_folder_id, drive_sync_state, "
                    "drive_link_verified_at IS NOT NULL FROM collections WHERE id = :id"
                ),
                {"id": seeded["collection_a"]},
            )
        ).one()
    assert row[0] == "0AFa"
    assert row[1] == "folder-a"
    assert row[2] == "pendiente"
    assert row[3] is True

    with pytest.raises(sa.exc.DBAPIError):
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text("UPDATE collections SET drive_sync_state = 'activo' WHERE id = :id"),
                {"id": seeded["collection_a"]},
            )


async def test_drive_sync_role_reads_cursors_cross_tenant_and_nothing_else(
    owner_engine_url: str, seeded: dict[str, str]
) -> None:
    """D20: ONE narrow policy — cross-tenant ``SELECT`` on the cursor table only.

    The cursor table holds page tokens and drive ids, no content. The check that
    matters is the negative one: the same role, with no GUC, sees ZERO rows of
    ``drive_file_state``, which is where the tenant data lives.

    The role ships ``NOLOGIN`` on purpose (same as ``mobeats_reconciler``), so
    the test grants LOGIN against its throwaway container — which makes the
    asymmetry with production explicit rather than accidental.
    """
    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("ALTER ROLE mobeats_drive_sync LOGIN PASSWORD 'drive_sync_dev'")  # noqa: S608
        )
        attributes = (
            await conn.execute(
                sa.text(
                    "SELECT rolbypassrls, rolsuper FROM pg_roles "
                    "WHERE rolname = 'mobeats_drive_sync'"
                )
            )
        ).one()
    await engine.dispose()
    assert attributes[0] is False, "the sync role MUST NOT bypass RLS"
    assert attributes[1] is False

    sync_url = owner_engine_url.replace(
        f"{_OWNER_USER}:{_OWNER_PASSWORD}@", "mobeats_drive_sync:drive_sync_dev@"
    )
    sync_engine = create_async_engine(sync_url, poolclass=sa.pool.NullPool)
    async with sync_engine.connect() as conn:
        cursors = (
            await conn.execute(sa.text("SELECT org_id::text, drive_id FROM drive_sync_cursor"))
        ).fetchall()
        states = (await conn.execute(sa.text("SELECT count(*) FROM drive_file_state"))).scalar_one()
    await sync_engine.dispose()

    assert {row[0] for row in cursors} == {ORG_A, ORG_B}, "the sweep must see every tenant"
    assert states == 0, "the sync role must not read tenant content without a GUC"


async def test_drive_sync_migration_downgrades_and_reupgrades_cleanly(
    owner_engine_url: str, seeded: dict[str, str]
) -> None:
    """1.13: ``upgrade -> downgrade -> upgrade`` leaves ingested content intact.

    The migration is additive, so the rollback plan of the proposal has to be
    real: a downgrade removes the sync scaffolding and NOT the corpus. The
    collections seeded above are asserted to survive.

    Runs last in the module and re-upgrades, so anything added after it still
    sees the full schema.
    """
    down = _run_alembic(_DOWN_REVISION, owner_engine_url, verb="downgrade")
    assert down.returncode == 0, f"downgrade failed:\n{down.stdout}\n{down.stderr}"

    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        surviving = (
            await conn.execute(
                sa.text(
                    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename = ANY(:names)"
                ),
                {"names": list(_DRIVE_TABLES)},
            )
        ).scalar_one()
        columns = (
            await conn.execute(
                sa.text(
                    "SELECT count(*) FROM information_schema.columns "
                    "WHERE table_name = 'collections' AND column_name = ANY(:cols)"
                ),
                {
                    "cols": [
                        "drive_id",
                        "drive_folder_id",
                        "drive_link_verified_at",
                        "drive_sync_state",
                    ]
                },
            )
        ).scalar_one()
        # The corpus is what must NOT disappear: the two collections are still there.
        await _set_org(conn, ORG_A)
        kept = (
            await conn.execute(
                sa.text("SELECT count(*) FROM collections WHERE id = :id"),
                {"id": seeded["collection_a"]},
            )
        ).scalar_one()
    await engine.dispose()

    assert surviving == 0, "the downgrade left a sync table behind"
    assert columns == 0, "the downgrade left a collections column behind"
    assert kept == 1, "the downgrade destroyed ingested content"

    up = _run_alembic("head", owner_engine_url, verb="upgrade")
    assert up.returncode == 0, f"re-upgrade failed:\n{up.stdout}\n{up.stderr}"

    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        restored = (
            await conn.execute(
                sa.text(
                    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename = ANY(:names)"
                ),
                {"names": list(_DRIVE_TABLES)},
            )
        ).scalar_one()
        revision = (
            await conn.execute(sa.text("SELECT version_num FROM alembic_version"))
        ).scalar_one()
    await engine.dispose()

    assert restored == len(_DRIVE_TABLES)
    assert revision != _DOWN_REVISION


# ---------------------------------------------------------------------------
# Correccion del review 4R — RISK-004: una carpeta, UNA collection por org
# ---------------------------------------------------------------------------


async def test_a_drive_folder_cannot_be_linked_to_two_collections_of_the_same_org(
    app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """La condicion de PARADA de la caminata de ancestros decide una SENSIBILIDAD.

    `_SELECT_LINKED_COLLECTION` resolvia con `LIMIT 1` y sin `ORDER BY` sobre una
    tabla sin unicidad: con la misma carpeta vinculada a dos collections, a que
    audiencia iba a parar cada archivo lo decidia el planner. El indice parcial
    convierte ese estado en IMPOSIBLE, que es mas fuerte que hacerlo
    determinista.

    Las tres mitades van juntas porque cada una descarta una forma de estar mal:
    el duplicado dentro del org se rechaza, la MISMA carpeta en OTRO org se
    acepta —un indice sin `org_id` seria una fuga de aislamiento disfrazada de
    integridad— y varias collections sin vincular conviven, que es el estado
    mayoritario y el que un indice no parcial romperia.
    """
    folder = f"folder-compartida-{uuid.uuid4().hex[:8]}"
    second_in_org_a = str(uuid.uuid4())
    in_org_b = str(uuid.uuid4())

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await app_conn.execute(
            sa.text(
                "INSERT INTO collections (id, org_id, name, drive_folder_id) "
                "VALUES (:id, :org, :n, :f)"
            ),
            {"id": str(uuid.uuid4()), "org": ORG_A, "n": "Primera", "f": folder},
        )

    with pytest.raises(sa.exc.IntegrityError):
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name, drive_folder_id) "
                    "VALUES (:id, :org, :n, :f)"
                ),
                {"id": second_in_org_a, "org": ORG_A, "n": "Segunda", "f": folder},
            )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        await app_conn.execute(
            sa.text(
                "INSERT INTO collections (id, org_id, name, drive_folder_id) "
                "VALUES (:id, :org, :n, :f)"
            ),
            {"id": in_org_b, "org": ORG_B, "n": "De otro org", "f": folder},
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        for _ in range(2):
            await app_conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name, drive_folder_id) "
                    "VALUES (:id, :org, :n, NULL)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": ORG_A,
                    "n": f"Sin vincular {uuid.uuid4().hex[:6]}",
                },
            )


async def test_the_sweep_role_sees_pending_folders_cross_tenant_and_nothing_more(
    owner_engine_url: str, app_engine_url: str, seeded: dict[str, str]
) -> None:
    """La SEGUNDA lectura cross-tenant (C-1), y sus dos cotas.

    El rescate de carpetas `pendiente` no puede colgarse de los cursores —la
    carpeta que hay que rescatar es justo la que no tiene ninguno—, asi que el
    rol del barrido necesita ver `collections`. Lo que se fija aca es que esa
    apertura sea la mas angosta que la pregunta admite:

    - **por filas**: una carpeta `activa` y una sin vincular NO vuelven, aunque
      esten en el mismo org que una `pendiente` que si vuelve;
    - **por columnas**: `name` responde `permission denied` incluso sobre una
      fila que la policy deja ver. Sin el `GRANT` por columnas, el rol podria
      leer el organigrama entero de todos los tenants.

    Y la negativa que sostiene a las dos: con el rol de la APP, la misma
    consulta devuelve CERO filas, porque su unica policy exige un GUC que el
    barrido nunca setea. El poder esta en el rol, no en el SQL.
    """
    pendiente_a = str(uuid.uuid4())
    pendiente_b = str(uuid.uuid4())
    activa_a = str(uuid.uuid4())
    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("ALTER ROLE mobeats_drive_sync LOGIN PASSWORD 'drive_sync_dev'")  # noqa: S608
        )
        for collection_id, org_id, state in (
            (pendiente_a, ORG_A, "pendiente"),
            (pendiente_b, ORG_B, "pendiente"),
            (activa_a, ORG_A, "activa"),
        ):
            await _set_org(conn, org_id)
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name, drive_id, drive_folder_id, "
                    "drive_sync_state) VALUES (:id, :org, :n, :d, :f, :s)"
                ),
                {
                    "id": collection_id,
                    "org": org_id,
                    "n": f"Secreta {collection_id[:8]}",
                    "d": f"0AF{collection_id[:4]}",
                    "f": f"folder-{collection_id[:8]}",
                    "s": state,
                },
            )
    await engine.dispose()

    sync_url = owner_engine_url.replace(
        f"{_OWNER_USER}:{_OWNER_PASSWORD}@", "mobeats_drive_sync:drive_sync_dev@"
    )
    sync_engine = create_async_engine(sync_url, poolclass=sa.pool.NullPool)
    async with sync_engine.connect() as conn:
        visible = (
            await conn.execute(
                sa.text(
                    "SELECT id::text FROM collections "
                    "WHERE drive_sync_state = 'pendiente' "
                    "AND drive_id IS NOT NULL AND drive_folder_id IS NOT NULL"
                )
            )
        ).fetchall()
        with pytest.raises(sa.exc.ProgrammingError):
            await conn.execute(sa.text("SELECT name FROM collections"))
    await sync_engine.dispose()

    ids = {row[0] for row in visible}
    assert {pendiente_a, pendiente_b} <= ids, "el barrido tiene que ver las dos, de los dos orgs"
    assert activa_a not in ids, "una carpeta ya listada no es trabajo pendiente"

    app_engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with app_engine.connect() as conn:
        from_app = (
            await conn.execute(
                sa.text("SELECT count(*) FROM collections WHERE drive_sync_state = 'pendiente'")
            )
        ).scalar_one()
    await app_engine.dispose()
    assert from_app == 0, "sin GUC el rol de la app no ve nada: el poder esta en el rol"
