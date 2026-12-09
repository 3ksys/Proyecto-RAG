"""Integration tests: RLS multi-tenant isolation against a REAL Postgres (B2 §6).

THE most critical data-isolation point of B2 (R7: cross-tenant leakage). RLS is a
Postgres-specific feature, so these tests run against a REAL Postgres via
``testcontainers`` (no sqlite, no fake). The fixture applies the Alembic migration
with ``alembic upgrade head`` after the container starts, then exercises the
policies as the app role ``mobeats_app`` (which has NO BYPASSRLS).

Strict TDD: these tests were written BEFORE the migration existed (RED → GREEN).
They cover spec ``rls-multitenancy``:
  - tablas-usuarios-y-colecciones          (schema of users/collections)
  - politicas-rls-por-org-y-coleccion      (RLS enabled + per-org filtering)
  - app-conecta-sin-bypassrls              (mobeats_app no BYPASSRLS, owner != app)
  - propagacion-de-tenant-desde-claims     (SET LOCAL GUC before query)
  - aislamiento-cross-tenant               (2-orgs count=3 not 5; JOIN isolation)

Plus the REAL R7 vector (design §6.4): the GUC set with ``SET LOCAL`` does NOT leak
to the next transaction on a reused pooled connection.

Requires a running Docker daemon. Skips cleanly if Docker/Postgres is unavailable.
"""

from __future__ import annotations

import asyncio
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

from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

pytestmark = pytest.mark.integration

# Postgres 16 + pgvector binaries (pgvector/pgvector:pg16). We use a standalone image
# rather than the CNPG one (ghcr.io/cloudnative-pg/postgresql:16) because that image
# runs UNDER the CloudNativePG operator (custom entrypoint) and does not boot
# standalone via POSTGRES_USER/PASSWORD/DB — it exits immediately. The pgvector image
# is required because `alembic upgrade head` now includes the B4 migration
# (CREATE EXTENSION vector + vector(1024) column). RLS is identical across PG16 images.
_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
# Password the migration assigns to the runtime app role (dev/test only; in prod
# it comes from the Secret mobeats-kb-postgres-secret). Must match the migration.
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/

# Base-seed orgs (3+2 users / 2+1 collections) — seeded ONCE per module.
ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())

# PR2b (2b.4): SALIO `_INSERT_COLLECTION_GRANT_SQL`.
#
# El seed escribia un grant de coleccion en `role_grants`, la tabla que esta
# unidad dropea. El vector de integridad cross-tenant que vivia ahi ya se mudo
# a `level_area_access` en la unidad 2b.2 —los dos tests CRITICAL de mas
# abajo— y el seed gana en su lugar un area y su Nivel 1 por organizacion
# (`_seed_area_with_level`), que es el sujeto que el modelo nuevo usa.

# The SECOND repointing of the two CRITICAL cross-tenant vectors (Decision 4 of
# `openspec/changes/areas-niveles-proyectos-mvp1/tasks.md`). PR1 moved them from
# `project_roles` to `role_grants`; PR2b moves them to `level_area_access`,
# whose two COMPOSITE FKs — `(subject_level_id, org_id) -> area_levels(id, org_id)`
# and `(area_id, org_id) -> areas(id, org_id)` — carry the SAME property. The
# property under test was never the table's: it is the composite FK's.
#
# `id` is named explicitly (no DEFAULT on the column); `granted_at` has one and is
# deliberately not named. `subject_kind='level'` is the shape the negative case
# needs: an `admin` row has `subject_level_id IS NULL`, so it could not exercise
# the level axis at all.
_INSERT_LEVEL_AREA_ACCESS_SQL = (
    "INSERT INTO level_area_access "
    "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
    "VALUES (:id, :org, 'level', :lvl, :area, :sens)"
)


def _async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    """Block until Postgres genuinely accepts asyncpg connections (bounded).

    Postgres logs "database system is ready to accept connections" TWICE — once
    for the temporary initdb server, then again on the real start. ``wait_for_logs``
    matches the FIRST, so an immediate asyncpg connect can hit the post-initdb
    restart and raise ``connection_lost`` — and asyncpg may then retry without a
    bounded timeout (observed: a full-suite run hung for 4+ hours). This polls a
    real ``SELECT 1`` with a hard cap (~30s) so a not-yet-ready server is tolerated
    but a genuinely dead one fails fast instead of hanging.
    """
    last: Exception | None = None
    for _ in range(attempts):
        engine = create_async_engine(url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001 - bounded retry over the startup race
            last = exc
            await asyncio.sleep(delay)
        finally:
            await engine.dispose()
    raise RuntimeError(f"Postgres not connectable after {attempts} attempts: {last}")


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    """Provide Postgres and apply the migration with the REAL alembic runner.

    Postgres comes from a testcontainer locally, or from ``KB_TEST_POSTGRES_HOST``
    when CI provides one (the K8s-executor runner has no Docker daemon). The
    migration creates the ``mobeats_app`` runtime role (no BYPASSRLS).

    NOTE: ``test_preexisting_role_with_bypassrls_is_corrected_by_migration`` below
    can NOT use this fixture — it needs a cluster where the role does not yet exist.
    """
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
    """An async connection as the RLS-bound app role ``mobeats_app`` (no BYPASSRLS).

    NullPool → each connection is a fresh physical connection, so the pool-leak
    test can reuse THIS connection across two transactions deterministically.
    """
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _insert_org(conn: AsyncConnection, org_id: str, name: str) -> None:
    """Insert an org as the owner; the GUC must equal the org id (FORCE RLS)."""
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": name},
    )


async def _seed_area_with_level(
    conn: AsyncConnection, *, org_id: str, created: dict[str, list[str]], suffix: str
) -> None:
    """Seed one ``areas`` row plus its Nivel 1 for ``org_id`` (PR2b).

    The GUC is already set to ``org_id`` by ``_insert_org`` — both tables are
    FORCE RLS, so even the owner needs it. ``level_number=1`` is arbitrary and
    functionally irrelevant here: nothing in these tests reads the number, only
    the composite FK target ``(id, org_id)``.
    """
    area_id, level_id = str(uuid.uuid4()), str(uuid.uuid4())
    created[f"area_{suffix}"].append(area_id)
    created[f"level_{suffix}"].append(level_id)
    await conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": area_id, "org": org_id, "n": f"Area {suffix.upper()}"},
    )
    await conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :org, :a, 1)"
        ),
        {"id": level_id, "org": org_id, "a": area_id},
    )


@pytest.fixture(scope="module")
async def seeded(owner_engine_url: str) -> dict[str, list[str]]:
    """Seed org A (3 users, 2 collections) and org B (2 users, 1 collection) ONCE.

    Inserts run as the OWNER with the GUC set per-org because FORCE RLS applies
    even to the table owner. Module-scoped so the row counts (3 / 2) stay stable
    across the read-only isolation tests; mutating tests use their OWN org ids.
    """
    engine = create_async_engine(owner_engine_url)
    created: dict[str, list[str]] = {
        "users_a": [],
        "users_b": [],
        "coll_a": [],
        "coll_b": [],
        # PR2b: the subject/object axis the two repointed CRITICAL vectors need.
        # One area and its Nivel 1 per org — the MINIMUM that lets a negative case
        # differ from its positive control in exactly one field.
        "area_a": [],
        "area_b": [],
        "level_a": [],
        "level_b": [],
    }
    async with engine.begin() as conn:
        await _insert_org(conn, ORG_A, "Org A")
        await _seed_area_with_level(conn, org_id=ORG_A, created=created, suffix="a")
        for _ in range(3):
            uid = str(uuid.uuid4())
            created["users_a"].append(uid)
            await conn.execute(
                sa.text(
                    "INSERT INTO users (id, org_id, email, display_name) "
                    "VALUES (:id, :org, :email, :dn)"
                ),
                {"id": uid, "org": ORG_A, "email": f"{uid}@a.test", "dn": "A user"},
            )
        for _ in range(2):
            cid = str(uuid.uuid4())
            created["coll_a"].append(cid)
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": cid, "org": ORG_A, "n": "Collection A"},
            )

    async with engine.begin() as conn:
        await _insert_org(conn, ORG_B, "Org B")
        await _seed_area_with_level(conn, org_id=ORG_B, created=created, suffix="b")
        for _ in range(2):
            uid = str(uuid.uuid4())
            created["users_b"].append(uid)
            await conn.execute(
                sa.text(
                    "INSERT INTO users (id, org_id, email, display_name) "
                    "VALUES (:id, :org, :email, :dn)"
                ),
                {"id": uid, "org": ORG_B, "email": f"{uid}@b.test", "dn": "B user"},
            )
        cid = str(uuid.uuid4())
        created["coll_b"].append(cid)
        await conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": cid, "org": ORG_B, "n": "Collection B"},
        )
    await engine.dispose()
    return created


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    """Set the tenant GUC LOCAL to the current transaction."""
    await conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"),
        {"o": org_id},
    )


# ---------------------------------------------------------------------------- #
# 6.1 — schema + RLS enabled + app role without BYPASSRLS                       #
# ---------------------------------------------------------------------------- #


async def test_tables_exist_after_migration(app_conn: AsyncConnection) -> None:
    """orgs/users/collections exist after ``alembic upgrade head``.

    Spec ``tablas-usuarios-y-colecciones``: the pinned query is over
    ``('users','collections')`` and MUST return exactly 2 rows. ``orgs`` is
    asserted alongside because it is a tenant table this module also covers and
    dropping it from the set would silently narrow the check.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' "
                "AND tablename IN ('users','collections')"
            )
        )
    ).fetchall()
    assert {r[0] for r in rows} == {"users", "collections"}
    assert len(rows) == 2

    orgs = (
        await app_conn.execute(
            sa.text("SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename='orgs'")
        )
    ).scalar_one()
    assert orgs == 1


async def test_legacy_project_tables_are_gone(app_conn: AsyncConnection) -> None:
    """Spec ``tablas-usuarios-y-colecciones``: the old names MUST NOT exist.

    ``projects`` is not merely renamed out of sight — the name has to be FREE,
    because the MVP1 personal grouper (capability ``personal-projects``) claims
    it later. A leftover table would make that later ``CREATE TABLE projects``
    fail, and would leave two things called "project" meaning different axes.
    """
    count = (
        await app_conn.execute(
            sa.text(
                "SELECT count(*) FROM pg_tables WHERE schemaname='public' "
                "AND tablename IN ('project_roles','projects')"
            )
        )
    ).scalar_one()
    assert count == 0


async def test_role_grants_table_is_gone(app_conn: AsyncConnection) -> None:
    """PR2b (2b.4): la tabla `role_grants` MUST NOT existir tras las migraciones.

    ESTE TEST REEMPLAZA A `test_role_grants_has_no_role_column`, QUE EL PLAN
    TRAIA ESCRITO Y ERA VACUO. Con la TABLA borrada, "la columna `role` no
    existe" es trivialmente cierto: ese test no podia fallar, y un test que no
    puede fallar es la clase de defecto que este ciclo ya midio tres veces.
    Aseverar la ausencia de la TABLA si puede fallar — de hecho falla si alguien
    revierte la migracion.

    Se asevera ademas que NINGUN objeto del modelo viejo sobrevivio: ni la
    politica, ni los tres indices unicos parciales. Un `DROP TABLE` los arrastra
    a todos, asi que la asercion es sobre el EFECTO y no sobre la sintaxis del
    DDL: si manana alguien cambia el `DROP TABLE` por un `RENAME`, este test lo
    dice en vez de quedar verde porque la palabra "drop" sigue en el archivo.
    """
    tables = (
        await app_conn.execute(
            sa.text(
                "SELECT count(*) FROM pg_tables WHERE schemaname='public' "
                "AND tablename = 'role_grants'"
            )
        )
    ).scalar_one()
    assert tables == 0, "`role_grants` sigue existiendo despues de la migracion de 2b.4"

    policies = (
        await app_conn.execute(
            sa.text("SELECT count(*) FROM pg_policies WHERE tablename = 'role_grants'")
        )
    ).scalar_one()
    assert policies == 0, "quedo una politica huerfana de `role_grants`"

    indexes = (
        await app_conn.execute(
            sa.text(
                "SELECT count(*) FROM pg_indexes WHERE schemaname='public' "
                "AND indexname IN "
                "('role_grants_org_uq','role_grants_collection_uq','role_grants_area_uq')"
            )
        )
    ).scalar_one()
    assert indexes == 0, "quedo un indice huerfano de `role_grants`"


async def test_users_table_schema(app_conn: AsyncConnection) -> None:
    """users has id/org_id (uuid) + email/display_name (text) + created_at (tz)."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_name='users'"
            )
        )
    ).fetchall()
    cols = dict(rows)
    assert cols["id"] == "uuid"
    assert cols["org_id"] == "uuid"
    assert cols["email"] == "text"
    assert cols["display_name"] == "text"
    assert "timestamp" in cols["created_at"]


async def test_collections_table_schema(app_conn: AsyncConnection) -> None:
    """Spec ``tablas-usuarios-y-colecciones``: ``collections`` keeps the shape ``projects`` had.

    Inherits the INTENT of the retired ``test_project_roles_table_schema``: the
    thing worth pinning is not the old grant table but the tuple that makes the
    child tables' composite FKs legal. ``UNIQUE (id, org_id)`` is asserted
    explicitly because a rename that lost it would leave every
    ``FOREIGN KEY (x, org_id) REFERENCES collections(id, org_id)`` uncreatable
    — and the failure would surface far from here.
    """
    cols = dict(
        (
            await app_conn.execute(
                sa.text(
                    "SELECT column_name, is_nullable FROM information_schema.columns "
                    "WHERE table_name='collections'"
                )
            )
        ).fetchall()
    )
    assert {"id", "org_id", "name", "created_at", "area_id"}.issubset(set(cols))
    assert cols["org_id"] == "NO", "collections.org_id must stay NOT NULL"
    assert cols["area_id"] == "YES", "collections.area_id stays nullable"

    # UNIQUE (id, org_id) — the tuple the composite FKs of chunks / sources /
    # conversations target. (`role_grants` estaba en esta lista hasta PR2b.)
    uniques = (
        await app_conn.execute(
            sa.text(
                "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "WHERE t.relname='collections' AND c.contype='u'"
            )
        )
    ).fetchall()
    unique_defs = {" ".join(row[0].split()) for row in uniques}
    assert "UNIQUE (id, org_id)" in unique_defs, f"got {unique_defs!r}"

    # Composite FK (area_id, org_id) -> areas(id, org_id): the area axis cannot
    # cross organizations.
    fks = (
        await app_conn.execute(
            sa.text(
                "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "WHERE t.relname='collections' AND c.contype='f'"
            )
        )
    ).fetchall()
    fk_defs = {" ".join(row[0].split()) for row in fks}
    assert any(
        "FOREIGN KEY (area_id, org_id) REFERENCES areas(id, org_id)" in d for d in fk_defs
    ), f"the composite area FK must survive the rename; got {fk_defs!r}"


# The three composite FKs that point at ``collections(id, org_id)``.
# ``project_roles`` had a fourth and was retired with the rename migration.
#
# PR3 (decision N1) finishes what PR1 started: the CHILD columns of ``chunks``
# and ``sources`` were still named ``project_id`` while their FK already pointed
# at ``collections``, so the name asserted a table that no longer existed. They
# are now ``collection_id`` on both tables, which is why this tuple no longer
# carries two different spellings of the same axis.
# drive-shared-drive-sync adds THREE more, and this test is what found out:
# it asserts an EXHAUSTIVE list, so a new composite FK to `collections` fails
# here before it can land unreviewed. `drive_file_state` contributes two --
# `collection_id` (where the document lives) and `suspended_from_collection_id`
# (where it came from, so a lift has something to compare against).
_COMPOSITE_FKS_TO_COLLECTIONS: tuple[tuple[str, str], ...] = (
    ("chunks", "collection_id"),
    ("sources", "collection_id"),
    # `("conversations", "collection_id")` salio con la columna en `a6b7c8d9e0f1`
    # (consulta-multi-area-coleccion D7): el alcance de una conversacion nombra
    # AREAS (`conversation_scope_entries`, FK compuesta a `areas`, cubierta por
    # `test_query_scope_selection_foreign_keys_are_composite_with_org_id`), y la
    # procedencia por turno es un `uuid[]` sin FK por diseno (D5).
    ("drive_folder_map", "collection_id"),
    ("drive_file_state", "collection_id"),
    ("drive_file_state", "suspended_from_collection_id"),
    # La bitacora del sync (drive-sync-event-log). Las dos entran al inventario
    # porque este assert es EXHAUSTIVO a proposito: una FK hacia `collections`
    # que nadie declaro aca es, hasta que se declare, una FK que nadie reviso
    # como compuesta. `collection_id` es NULLABLE en las dos (el caso
    # `unattributed` y la corrida de corpus), y con MATCH SIMPLE una FK con una
    # columna NULL no se valida -- que es el comportamiento buscado.
    ("drive_sync_file_events", "collection_id"),
    ("drive_sync_runs", "collection_id"),
    # `("role_grants", "collection_id")` salio con la tabla en PR2b (2b.4). Su
    # propiedad —toda FK hacia una tabla de tenant es COMPUESTA con `org_id`— la
    # cubre ahora `test_new_mvp1_foreign_keys_are_composite_with_org_id`
    # (`test_mvp1_access_model.py`) sobre `level_area_access` y las otras tres
    # tablas nuevas.
)


async def test_composite_fks_survive_rename(app_conn: AsyncConnection) -> None:
    """The rename preserves every composite FK and index — VERIFIED, not assumed.

    ``design.md:139-146`` states that in PostgreSQL ``ALTER TABLE ... RENAME TO``
    preserves the foreign keys that point at the table (they bind the relation's
    OID, not its name) and ``RENAME COLUMN`` preserves the constraints and
    indexes that name the column (they follow ``attnum``). That claim is the
    entire reason ``ADR-040:97-99`` was corrected and the reason PR1 does NOT
    drop and recreate five composite FKs — which would open a window with no
    cross-tenant integrity at all.

    It was labelled NOT VERIFIED BY EXECUTION. This is the execution. A
    documented engine property that nobody ran is indistinguishable from a
    documented engine property that is wrong.

    Three separate claims, three separate assertions:

    1. every composite FK still targets ``collections(id, org_id)`` and still
       carries ``org_id`` on BOTH sides;
    2. the renamed index and policy exist under their NEW names;
    3. nothing is left in the catalog under a ``projects``-flavoured name — the
       part Postgres does NOT do by itself, so it is the part that can silently
       not have been done.
    """
    # --- 1. the composite FKs -------------------------------------------- #
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT t.relname, c.conname, pg_get_constraintdef(c.oid) "
                "FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "JOIN pg_class r ON r.oid = c.confrelid "
                "WHERE c.contype = 'f' AND r.relname = 'collections'"
            )
        )
    ).fetchall()
    # Keyed by (table, definition), NOT by table alone: a dict keyed by table
    # silently collapses two FKs on the same relation into one, and
    # `drive_file_state` has exactly that shape. Under the old shape one of its
    # two constraints would have gone unasserted while the count still matched.
    found = {(row[0], " ".join(row[2].split())) for row in rows}

    expected_fks = {
        (table, f"FOREIGN KEY ({column}, org_id) REFERENCES collections(id, org_id)")
        for table, column in _COMPOSITE_FKS_TO_COLLECTIONS
    }
    missing = expected_fks - found
    assert not missing, (
        f"these composite FKs to collections are gone or no longer composite: {sorted(missing)!r}"
    )
    assert found == expected_fks, (
        f"unexpected reference to collections: {sorted(found - expected_fks)!r}"
    )

    # --- 2. the renamed index and policy exist under the NEW names -------- #
    index = (
        await app_conn.execute(
            sa.text("SELECT indexdef FROM pg_indexes WHERE indexname = 'collections_area_idx'")
        )
    ).first()
    assert index is not None, "collections_area_idx not found (ALTER INDEX ... RENAME did not run)"
    assert "collections" in index[0].lower()

    policy_rows = (
        await app_conn.execute(
            sa.text(
                "SELECT policyname, cmd, roles::text FROM pg_policies "
                "WHERE tablename = 'collections'"
            )
        )
    ).fetchall()
    policies = {row[0] for row in policy_rows}
    # The sweep role's read of `pendiente` folders (drive-shared-drive-sync,
    # review correction C-1) is the SECOND policy this table carries, and it was
    # added deliberately — this guard fired on it, which is what it is for.
    assert policies == {"tenant_isolation_collections", "drive_sync_read_pending_folders"}, (
        f"collections must carry exactly the isolation policy and the sweep read; got {policies!r}"
    )

    # AND THE SHAPE OF THE SECOND ONE, which is where the danger actually is.
    # Permissive policies combine with OR, so a policy on `collections` WITHOUT a
    # `TO` clause would apply to `mobeats_app` as well and hand every tenant a
    # read of every other org's linked folders — a cross-tenant leak introduced
    # by a line that looks like it only adds a capability. Asserting the name
    # alone cannot see that.
    sweep_policy = next(row for row in policy_rows if row[0] == "drive_sync_read_pending_folders")
    assert sweep_policy[1] == "SELECT", "the sweep role MUST NOT be able to write collections"
    assert sweep_policy[2] == "{mobeats_drive_sync}", (
        "a policy on collections without a TO clause applies to the app role too, and "
        f"ORs away tenant isolation; got roles={sweep_policy[2]!r}"
    )

    # --- 3. nothing left under the old name ------------------------------- #
    # This is the half Postgres does NOT do on its own, so it is the half that
    # can silently not have happened: a rename that skipped a constraint looks
    # exactly like one that renamed it.
    stale_constraints = {
        row[0]
        for row in (
            await app_conn.execute(
                sa.text(
                    "SELECT c.conname FROM pg_constraint c "
                    "JOIN pg_class t ON t.oid = c.conrelid "
                    "WHERE t.relname = 'collections' AND c.conname LIKE 'projects%'"
                )
            )
        ).fetchall()
    }
    assert not stale_constraints, (
        f"constraints on collections still named after the old table: {stale_constraints!r}"
    )

    stale_indexes = {
        row[0]
        for row in (
            await app_conn.execute(
                sa.text(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE tablename = 'collections' AND indexname LIKE 'projects%'"
                )
            )
        ).fetchall()
    }
    assert not stale_indexes, f"indexes still named after the old table: {stale_indexes!r}"


async def test_chunks_and_sources_name_the_collection_axis_collection_id(
    app_conn: AsyncConnection,
) -> None:
    """PR3 / decision N1: the content axis of ``chunks`` and ``sources`` is ``collection_id``.

    Why this is its own test and not one more assertion inside
    ``test_composite_fks_survive_rename``: that one proves the FK still points at
    ``collections(id, org_id)``, and it proved exactly that BEFORE this rename
    too, with the column called ``project_id``. A FK definition cannot detect a
    lying column name — ``FOREIGN KEY (project_id, org_id) REFERENCES
    collections(id, org_id)`` is a perfectly valid constraint. So the property
    this test pins is the one the other one structurally cannot see: that no
    column called ``project_id`` survives on either table.

    The negative half is the load-bearing one. Adding ``collection_id`` while
    leaving ``project_id`` behind would satisfy every positive assertion in this
    module and leave two columns for one axis, which is the shape that makes a
    later reader pick the wrong one.

    ``conversations`` is deliberately NOT in this check: it carries BOTH
    ``collection_id`` (the content axis) and a nullable ``project_id`` (the
    PERSONAL grouper PR4 fills), and there the two names mean two different
    things (``conversation-persistence
    §conversations-admite-conversacion-sin-coleccion-y-agrupador-personal-opcional``).
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT table_name, column_name, is_nullable "
                "FROM information_schema.columns "
                "WHERE table_name IN ('chunks', 'sources') "
                "  AND column_name IN ('collection_id', 'project_id')"
            )
        )
    ).fetchall()
    found = {(row[0], row[1]): row[2] for row in rows}

    for table in ("chunks", "sources"):
        assert (table, "collection_id") in found, (
            f"{table} must name its content axis `collection_id`; columns found: {sorted(found)!r}"
        )
        assert found[(table, "collection_id")] == "NO", (
            f"{table}.collection_id must stay NOT NULL — a chunk with no collection "
            "would be unreachable by the retrieval filter AND invisible to any "
            "authorization decision, which is worse than absent."
        )
        assert (table, "project_id") not in found, (
            f"{table} still carries a `project_id` column. The rename left TWO "
            "columns for one axis; drop the old one or the next reader picks it."
        )


async def test_rls_enabled_on_tenant_tables(app_conn: AsyncConnection) -> None:
    """rowsecurity = t on orgs/users/collections/level_area_access.

    (`orgs` IS a tenant table. PR2b cambio el cuarto elemento: `role_grants` se
    dropeo y `level_area_access` es la tabla de grants que la reemplaza, asi que
    el conjunto sigue cubriendo las cuatro tablas que este modulo vigila.)
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename, rowsecurity FROM pg_tables "
                "WHERE tablename IN ('orgs','users','collections','level_area_access')"
            )
        )
    ).fetchall()
    flags = dict(rows)
    assert flags["orgs"] is True
    assert flags["users"] is True
    assert flags["collections"] is True
    assert flags["level_area_access"] is True


async def test_force_rls_active_on_tenant_tables(app_conn: AsyncConnection) -> None:
    """relforcerowsecurity = t — FORCE RLS so even the table owner is filtered."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT relname, relforcerowsecurity FROM pg_class "
                "WHERE relname IN ('orgs','users','collections','level_area_access')"
            )
        )
    ).fetchall()
    forced = dict(rows)
    assert forced["orgs"] is True
    assert forced["users"] is True
    assert forced["collections"] is True
    assert forced["level_area_access"] is True


async def test_app_role_has_no_bypassrls(app_conn: AsyncConnection) -> None:
    """mobeats_app must NOT have BYPASSRLS (rolbypassrls = f) — the R7 guard."""
    row = (
        await app_conn.execute(
            sa.text("SELECT rolbypassrls FROM pg_roles WHERE rolname = :n"),
            {"n": _APP_USER},
        )
    ).fetchone()
    assert row is not None, "mobeats_app role does not exist"
    assert row[0] is False


async def test_app_role_is_not_superuser(app_conn: AsyncConnection) -> None:
    """mobeats_app must not be a superuser (superusers also bypass RLS)."""
    row = (
        await app_conn.execute(
            sa.text("SELECT rolsuper FROM pg_roles WHERE rolname = :n"),
            {"n": _APP_USER},
        )
    ).fetchone()
    assert row is not None
    assert row[0] is False


async def test_table_owner_is_not_app_role(app_conn: AsyncConnection) -> None:
    """The tables are owned by the migration role, never by mobeats_app."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename, tableowner FROM pg_tables "
                "WHERE tablename IN ('orgs','users','collections','level_area_access')"
            )
        )
    ).fetchall()
    assert {r[0] for r in rows} == {"orgs", "users", "collections", "level_area_access"}
    for _name, owner in rows:
        assert owner != _APP_USER


# ---------------------------------------------------------------------------- #
# 6.2 — cross-tenant isolation + GUC propagation + pool reset                   #
# ---------------------------------------------------------------------------- #


async def test_query_without_guc_returns_zero_rows(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """No GUC set → current_setting(...,true) is NULL → policy returns 0 rows."""
    async with app_conn.begin():
        # Deliberately do NOT set the GUC.
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count == 0


async def test_rls_users_filtered_by_org_id(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """GUC=org A → SELECT users sees ONLY org A rows (org B invisible)."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        rows = (await app_conn.execute(sa.text("SELECT org_id FROM users"))).fetchall()
    assert rows, "expected org A users"
    assert all(str(r[0]) == ORG_A for r in rows)


async def test_rls_collections_filtered_by_org_id(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """GUC=org A → 2 collections of org A, not the 1 of org B."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        rows = (await app_conn.execute(sa.text("SELECT org_id FROM collections"))).fetchall()
    assert len(rows) == 2
    assert all(str(r[0]) == ORG_A for r in rows)


async def test_rls_level_area_access_filtered_by_org(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """GUC=org A → solo las filas de `level_area_access` de org A.

    Reapuntado de `test_rls_role_grants_filtered_by_org` con el drop de
    `role_grants` (2b.4). La propiedad es la misma —la politica por `org_id`
    filtra la tabla de grants— y el sujeto cambio de tabla.

    NO-VACUIDAD: el seed de este modulo no escribe filas de `level_area_access`
    (los dos tests CRITICAL las insertan y REVIERTEN), asi que este test siembra
    la suya y la revierte igual. Sin eso, `rows` seria vacio y `all(...)` sobre
    una lista vacia es `True`: el test pasaria sin haber filtrado nada, que es
    exactamente la forma de un test que no puede fallar.
    """
    async with app_conn.begin() as trans:
        await _set_org(app_conn, ORG_A)
        await app_conn.execute(
            sa.text(_INSERT_LEVEL_AREA_ACCESS_SQL),
            {
                "id": str(uuid.uuid4()),
                "org": ORG_A,
                "lvl": seeded["level_a"][0],
                "area": seeded["area_a"][0],
                "sens": "publico_interno",
            },
        )
        rows = (await app_conn.execute(sa.text("SELECT org_id FROM level_area_access"))).fetchall()
        await trans.rollback()
    assert rows, "se esperaba al menos la fila de org A que este test acaba de sembrar"
    assert all(str(r[0]) == ORG_A for r in rows)


async def test_cross_tenant_isolation_users(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """Org A has 3 users, org B has 2 → with GUC=org A, count is 3, NOT 5 (R7)."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count == 3


async def test_cross_tenant_isolation_reverse(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """Symmetry: with GUC=org B, count is 2 (org A's 3 are invisible)."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count == 2


async def test_cross_tenant_join_isolation(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """Un JOIN entre dos tablas de tenant con GUC=org A no devuelve filas de org B.

    Reapuntado en 2b.4, y NO al eje obvio. El JOIN era
    `users JOIN role_grants ON users.id = role_grants.user_id`, y
    `level_area_access` **no tiene `user_id`**: su sujeto es un NIVEL o la marca
    Admin, no una persona. O sea que el JOIN viejo no es expresable sobre la
    tabla nueva, tal como el delta de `rls-multitenancy` lo declaro.

    Lo que SI es expresable —y es la misma propiedad— es el JOIN por el eje que
    el modelo nuevo si tiene: `users.level_id -> area_levels.id`. Dos tablas de
    tenant, dos politicas independientes, y ninguna fila de la otra org.

    NO-VACUIDAD, y no basta con la trivial. El seed de este modulo crea TODOS los
    usuarios de las DOS orgs con `level_id IS NULL`, asi que hay dos agujeros
    distintos:

    1. Vacuidad trivial: sin asignar ningun Nivel el JOIN devuelve cero filas y
       `all(...)` sobre la lista vacia es `True`.
    2. **No-discriminacion**, que es el defecto grave: si el UNICO usuario con
       Nivel es de org A, el `INNER JOIN` excluye a los de org B porque tienen
       `level_id NULL`, NO porque RLS los filtre. Con RLS apagada del todo la
       asercion seguiria verde. Los ejes "organizacion" y "tener Nivel" estarian
       perfectamente correlacionados en el fixture y la asercion no podria
       separarlos.

    Por eso este test siembra tambien la FILA NEGATIVA: un usuario de org B con
    el Nivel de org B. Esa fila satisface el JOIN, y lo unico que la deja fuera
    del resultado es la politica RLS por `org_id`. Verificado: el MISMO SELECT
    sobre la conexion `owner` (que bypassea RLS) contra este mismo estado
    sembrado devuelve 2 filas de 2 orgs distintas.

    El UPDATE de la fila negativa corre bajo `GUC = org B` a proposito: bajo
    `GUC = org A` la propia RLS lo filtraria y afectaria CERO filas EN SILENCIO,
    recreando la no-discriminacion sin que nada lo dijera. De ahi el `assert`
    sobre su `rowcount`: es lo unico que distingue "sembre la fila negativa" de
    "RLS me la filtro y no me entere". `_set_org` usa `set_config(..., true)`
    (LOCAL a la transaccion) y se puede llamar mas de una vez: cada llamada
    cambia el valor para el resto de la transaccion.
    """
    async with app_conn.begin() as trans:
        # Fila NEGATIVA: usuario de org B con Nivel de org B. Debe existir para
        # que RLS tenga algo real que filtrar.
        await _set_org(app_conn, ORG_B)
        negative = await app_conn.execute(
            sa.text("UPDATE users SET level_id = :lvl WHERE id = :uid"),
            {"lvl": seeded["level_b"][0], "uid": seeded["users_b"][0]},
        )
        assert negative.rowcount == 1, (
            "la fila negativa de org B no se sembro (rowcount != 1): sin ella el JOIN "
            "excluiria a org B por `level_id NULL` y no por RLS, y el test volveria a "
            "no poder fallar"
        )

        await _set_org(app_conn, ORG_A)
        await app_conn.execute(
            sa.text("UPDATE users SET level_id = :lvl WHERE id = :uid"),
            {"lvl": seeded["level_a"][0], "uid": seeded["users_a"][0]},
        )
        rows = (
            await app_conn.execute(
                sa.text("SELECT u.org_id FROM users u JOIN area_levels al ON al.id = u.level_id")
            )
        ).fetchall()
        await trans.rollback()
    assert rows, "se esperaba al menos un usuario de org A con Nivel para que el JOIN no sea vacuo"
    assert all(str(r[0]) == ORG_A for r in rows)
    # Discriminacion: hay DOS filas que satisfacen el JOIN (una por org) y RLS
    # deja pasar exactamente una. Con la politica relajada aparecerian las 2.
    assert len(rows) == 1, (
        "RLS debe dejar pasar SOLO la fila de org A; 2 filas significan que la fila "
        "negativa de org B se filtro por el JOIN y no por la politica"
    )


async def test_insert_other_org_rejected_by_with_check(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """WITH CHECK: inserting a row whose org_id != GUC is rejected by the policy."""
    with pytest.raises(Exception) as excinfo:  # asyncpg raises a policy-violation error
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO users (id, org_id, email, display_name) "
                    "VALUES (:id, :org, :e, :dn)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": ORG_B,  # mismatches the GUC (org A)
                    "e": f"{uuid.uuid4()}@x.test",
                    "dn": "x",
                },
            )
    msg = str(excinfo.value).lower()
    assert "policy" in msg or "row-level security" in msg or "row level security" in msg


async def test_update_moving_row_to_other_org_rejected_by_with_check(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """WITH CHECK on UPDATE: moving an OWN row to another org is rejected.

    The INSERT vector is covered above; UPDATE is a DISTINCT WITH CHECK path. With
    GUC=org A, ``UPDATE users SET org_id = <org B>`` on an org-A row would smuggle a
    row out of the tenant — the policy's WITH CHECK must reject the post-image whose
    org_id != GUC.
    """
    with pytest.raises(Exception) as excinfo:  # asyncpg policy-violation error
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text("UPDATE users SET org_id = :other WHERE id = :id"),
                {"other": ORG_B, "id": seeded["users_a"][0]},
            )
    msg = str(excinfo.value).lower()
    assert "policy" in msg or "row-level security" in msg or "row level security" in msg


async def _insert_level_area_access_rolled_back(
    app_conn: AsyncConnection, *, org_id: str, level_id: str, area_id: str
) -> None:
    """POSITIVE CONTROL: the same row shape, all inside one org, MUST insert.

    Without this, "the INSERT was rejected" proves nothing about the ORG axis.
    ``level_area_access`` is unusually fertile ground for that failure: it carries
    ``level_area_access_subject_shape``, a ``subject_kind`` CHECK, a ``sensitivity``
    NOT NULL with its own CHECK and TWO partial unique indexes, so a badly built
    row has at least five ways to be refused while never touching the tenant
    boundary. This repo has already measured five tests that passed for a reason
    other than their name. The transaction is rolled back so the module-scoped
    seed keeps its row counts.
    """
    async with app_conn.begin() as trans:
        await _set_org(app_conn, org_id)
        await app_conn.execute(
            sa.text(_INSERT_LEVEL_AREA_ACCESS_SQL),
            {
                "id": str(uuid.uuid4()),
                "org": org_id,
                "lvl": level_id,
                "area": area_id,
                "sens": "restringido",
            },
        )
        await trans.rollback()


async def test_level_area_access_cross_org_subject_level_rejected(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """CRITICAL integrity vector: a ``level_area_access`` row whose ``org_id`` matches
    the GUC but whose ``subject_level_id`` belongs to ANOTHER org MUST be rejected.

    SECOND repointing (Decision 4 of the change's ``tasks.md``). The vector started on
    ``project_roles``, moved to ``role_grants`` in PR1, and lands here in PR2b because
    ``role_grants`` is dropped by unit 2b.4. ADR-040 Enmienda 1 pto. 2: the test MOVES,
    it is not deleted. The property under test never belonged to any of the three
    tables — it belongs to the COMPOSITE FK
    ``(subject_level_id, org_id) -> area_levels (id, org_id)``.

    The vector: an attacker authenticated as org A (GUC = org A) INSERTs a grant with
    ``org_id = org A`` (passes any naive ``org_id = GUC`` check) whose SUBJECT is org
    B's Nivel. FK validation runs as the constraint owner and is NOT subject to
    ``area_levels`` RLS, so org B's rows are visible to the FK. Without the ``org_id``
    half of that FK the row would be accepted, and org B's Nivel would hold access to
    org A's content.

    Positive and negative differ in EXACTLY ONE field — ``subject_level_id`` — so a
    green negative can only be explained by that composite FK.
    """
    # 1. Positive control: identical shape, single org -> accepted.
    await _insert_level_area_access_rolled_back(
        app_conn,
        org_id=ORG_A,
        level_id=seeded["level_a"][0],
        area_id=seeded["area_a"][0],
    )

    # 2. Negative: ONLY the subject Nivel changes, to org B's.
    with pytest.raises(Exception) as excinfo:  # FK or policy violation - both are deny
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(_INSERT_LEVEL_AREA_ACCESS_SQL),
                {
                    # A fresh id, and no seeded row for this tuple, so neither the PK
                    # nor `level_area_access_level_uq` can be what refuses this row.
                    "id": str(uuid.uuid4()),
                    "org": ORG_A,  # forged org_id matches the GUC -> naive check passes
                    "lvl": seeded["level_b"][0],  # Nivel of org B
                    "area": seeded["area_a"][0],  # own area - only ONE field crosses
                    "sens": "restringido",
                },
            )
    msg = str(excinfo.value).lower()
    # Assert the NAME of the offended constraint, not merely "something raised":
    # only a composite FK that carries org_id proves the org axis is what refused.
    # `subject_shape`, the `subject_kind`/`sensitivity` CHECKs and the two partial
    # unique indexes would each satisfy a bare `pytest.raises` while proving nothing.
    assert "level_area_access_subject_level_id_org_id_fkey" in msg, (
        "the rejection must come from the composite (subject_level_id, org_id) FK - any "
        f"other constraint would mean the test stopped covering the org axis: {msg}"
    )


async def test_level_area_access_cross_org_area_rejected(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """Variant: own Nivel (org A) granted access to ANOTHER org's area must be rejected.

    Second repointing of the other CRITICAL vector, whose ``role_grants`` incarnation
    asserted the ``(collection_id, org_id)`` FK. Here it covers the OTHER composite FK
    of the same table, ``(area_id, org_id) -> areas (id, org_id)`` — the OBJECT axis
    rather than the subject axis.

    Two FKs, two tests, one killer each: relaxing either FK to a simple one leaves
    exactly one of these two red. That is what makes unit 2b.3's mutation round
    informative instead of decorative, and it is why the two negatives cross on
    DIFFERENT axes instead of both crossing on everything (a negative that violates
    both FKs at once is rescued by whichever one is left standing, so it survives the
    mutation of the other and reports nothing).

    Positive and negative differ in EXACTLY ONE field — the ``area_id``.
    """
    # 1. Positive control: same Nivel, same org, an org-A area -> accepted.
    await _insert_level_area_access_rolled_back(
        app_conn,
        org_id=ORG_A,
        level_id=seeded["level_a"][0],
        area_id=seeded["area_a"][0],
    )

    # 2. Negative: ONLY the area changes, to one of org B.
    with pytest.raises(Exception) as excinfo:  # FK or policy violation - both are deny
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(_INSERT_LEVEL_AREA_ACCESS_SQL),
                {
                    "id": str(uuid.uuid4()),
                    "org": ORG_A,
                    "lvl": seeded["level_a"][0],  # own Nivel
                    "area": seeded["area_b"][0],  # area of org B
                    "sens": "restringido",
                },
            )
    msg = str(excinfo.value).lower()
    assert "level_area_access_area_id_org_id_fkey" in msg, (
        "the rejection must come from the composite (area_id, org_id) FK - any "
        f"other constraint would mean the test stopped covering the org axis: {msg}"
    )


async def test_org_id_guc_set_before_query(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """``set_tenant_guc`` (persistence helper) sets the LOCAL GUC in the txn.

    After calling the helper the GUC is readable within the SAME transaction, and
    the subsequent query is scoped to org A — proving the SET LOCAL fired before
    the query (spec §propagacion-de-tenant §Scenario GUC set before query).
    """
    claims = Claims(sub="u1", org_id=ORG_A, project_ids=(), roles={}, jti="j1", exp=0)
    async with app_conn.begin():
        await set_tenant_guc(app_conn, claims)
        guc = (
            await app_conn.execute(sa.text("SELECT current_setting('app.current_org_id', true)"))
        ).scalar_one()
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert guc == ORG_A
    assert count == 3


async def test_guc_does_not_leak_across_pooled_connections(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """THE real R7 vector: SET LOCAL does not survive into the next transaction.

    Reuse the SAME physical connection (NullPool engine, one connection): txn-1
    sets GUC=org A and commits; txn-2 sets NO GUC on the same connection. If the
    GUC leaked, txn-2 would still see org A's 3 rows. It MUST see 0 — SET LOCAL is
    reset at COMMIT (design §6.4).
    """
    # txn-1: scoped to org A, commit.
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count_a = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count_a == 3

    # txn-2 on the SAME connection: no GUC. The local setting must have reset.
    async with app_conn.begin():
        leaked_guc = (
            await app_conn.execute(sa.text("SELECT current_setting('app.current_org_id', true)"))
        ).scalar_one()
        count_after = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert leaked_guc in (None, ""), f"GUC leaked across transactions: {leaked_guc!r}"
    assert count_after == 0, "RLS leaked org A rows into a GUC-less transaction (R7)"


async def test_guc_does_not_leak_after_rollback(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """R7 (ROLLBACK path): SET LOCAL is reset on ROLLBACK too, not only on COMMIT.

    A request that ends in an exception rolls back. SET LOCAL must be discarded on
    ROLLBACK exactly as on COMMIT — otherwise a failed org-A request could leave its
    GUC on a pooled connection and contaminate the next request.
    """
    # txn-1: scope to org A, then force a ROLLBACK by raising inside the block.
    with pytest.raises(RuntimeError):
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(sa.text("SELECT count(*) FROM users"))
            raise RuntimeError("simulated request failure → rollback")

    # txn-2 on the SAME physical connection: no GUC. Must see 0 (no leak after rollback).
    async with app_conn.begin():
        leaked_guc = (
            await app_conn.execute(sa.text("SELECT current_setting('app.current_org_id', true)"))
        ).scalar_one()
        count_after = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert leaked_guc in (None, ""), f"GUC leaked after rollback: {leaked_guc!r}"
    assert count_after == 0, "RLS leaked org A rows after a rolled-back transaction (R7)"


async def test_guc_directional_no_positive_leak_across_tenants(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """R7 (positive-leak direction): org A's GUC never contaminates an org-B request.

    Stronger than the count==0 assertion: txn-1 is org A (sees 3), txn-2 reuses the
    SAME connection with NO re-set (sees 0 — the fail-safe), and txn-3 explicitly
    scopes to org B (sees exactly 2 and NEVER the 3 of A). Proves request N's tenant
    cannot bleed into request N+1 of a DIFFERENT tenant on a reused connection.
    """
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count_a = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count_a == 3

    async with app_conn.begin():
        count_none = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count_none == 0, "org A's GUC leaked into a GUC-less transaction"

    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        rows_b = (await app_conn.execute(sa.text("SELECT org_id FROM users"))).fetchall()
    assert len(rows_b) == 2, "org B must see exactly its 2 users"
    assert all(str(r[0]) == ORG_B for r in rows_b), "org A rows leaked into org B's view"


@pytest.mark.requires_docker_cluster
async def test_preexisting_role_with_bypassrls_is_corrected_by_migration() -> None:
    """The migration MUST be fail-closed about the app role's attributes.

    If ``mobeats_app`` already exists in the cluster (created out-of-band) WITH
    BYPASSRLS, the idempotent ``IF NOT EXISTS`` CREATE ROLE would skip creation and
    silently leave a role that BYPASSES RLS → total cross-tenant leak. This spins up
    a dedicated container, pre-creates the role WITH BYPASSRLS BEFORE the migration,
    runs the migration, and asserts the role ended up WITHOUT BYPASSRLS (and not a
    superuser). The shared module fixture cannot cover this — there the role never
    pre-exists.
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        container = (
            DockerContainer(_PG_IMAGE)
            .with_exposed_ports(5432)
            .with_env("POSTGRES_USER", _OWNER_USER)
            .with_env("POSTGRES_PASSWORD", _OWNER_PASSWORD)
            .with_env("POSTGRES_DB", _DB_NAME)
        )
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    try:
        wait_for_logs(
            container,
            r"database system is ready to accept connections",
            timeout=60,
        )
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(5432))
        owner_url = _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)

        # wait_for_logs matched the initdb "ready" line; the server then restarts.
        # Wait (bounded) for the REAL server before the first asyncpg connect, or it
        # hits the restart and raises connection_lost (and can hang). See helper.
        await _connect_with_retry(owner_url)

        # Pre-create the role WITH BYPASSRLS, out-of-band, BEFORE the migration runs.
        engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
        async with engine.begin() as conn:
            await conn.execute(
                sa.text(f"CREATE ROLE {_APP_USER} LOGIN BYPASSRLS PASSWORD '{_APP_PASSWORD}'")
            )
        await engine.dispose()

        # Run the real migration as the owner. subprocess.run is blocking, but the
        # alembic CLI is a one-shot child process and there is no event-loop work to
        # interleave here — the same pattern the module fixture uses (ASYNC221 noqa).
        env = {**os.environ, "DATABASE_URL": owner_url}
        result = subprocess.run(  # noqa: S603, ASYNC221
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(_BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            pytest.fail(
                "alembic upgrade head failed on pre-existing role:\n"
                f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
            )

        # The migration MUST have stripped BYPASSRLS / superuser from the role.
        engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text("SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = :n"),
                    {"n": _APP_USER},
                )
            ).fetchone()
        await engine.dispose()
        assert row is not None, "mobeats_app role missing after migration"
        assert row[0] is False, "migration failed to strip BYPASSRLS from a pre-existing role (R7)"
        assert row[1] is False, "migration left a superuser app role (R7)"
    finally:
        container.stop()


# ``test_persisted_role_none_grants_no_access`` was RETIRED with ``project_roles``,
# not repointed, and the distinction matters (ADR-040 Enmienda 1 pto. 2 forbids
# deleting a test without an equivalent replacement).
#
# What it asserted was that ``project_roles.role`` ACCEPTS the literal ``'none'`` —
# the persistence half of the ``Role`` value object's sixth member. That property
# is UNREPRESENTABLE in ``role_grants``: its CHECK is
# ``role IN ('org_admin','project_manager','analyst','qa','viewer')`` and has never
# admitted ``'none'`` (20260824_0002:226-227). So there is no row to move the test
# onto — the subject of the assertion, not just its table, ceases to exist. No live
# requirement cited it (verified by grep over ``openspec/specs/``), so no MUST is
# left dangling. The enum ``Role`` itself is retired in PR2b, where the authorization
# half of the same claim is replaced by the named-permission model.
