"""Integration: migration ``f5a6b7c8d9e0`` — ``change_isolated`` enters the log vocabulary.

Change ``drive-sync-aislar-cambio-y-alertar``, tasks 1.3 / 1.5 / 1.7. Spec
``drive-sync-event-log``
§``la-migracion-de-change-isolated-es-reversible-como-el-dueno-no-superusuario``.

WHY THE MIGRATION RUNS AS ``rls_owner_url`` AND NOT AS ``postgres``
-------------------------------------------------------------------
In ``dev`` migrations run as the RDS master: owner of the tables,
``rds_superuser``, with NEITHER superuser NOR ``BYPASSRLS``. ``FORCE ROW LEVEL
SECURITY`` filters it, so a plain ``DELETE ... WHERE code = 'change_isolated'``
in the downgrade deletes ZERO rows and the restored 25-code ``CHECK`` then fails
on the rows it could not see. The container's superuser bypasses RLS and hides
exactly that failure, so every migration run here goes as ``rls_owner_url``
(``tests/integration/conftest.py``) and every VERIFICATION reads with the
superuser, which sees the whole table.

THE DOWNGRADE IS EXERCISED ONCE, BY A MODULE FIXTURE
----------------------------------------------------
``downgraded`` seeds ``change_isolated`` rows in TWO orgs (one org would leave
alive a mutant that deletes under one GUC), steps down to ``e4f5a6b7c8d9`` as
the non-superuser owner, captures the resulting schema and rows, and upgrades
back to ``head`` before any assertion runs. The fixture never asserts on the
downgrade's outcome itself: each test does, so a mutant of the migration turns
tests FAILED with the alembic output in the message, not ERROR in a fixture.

Read this file's result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_change_isolated_migration.py --no-cov

reporting ``N passed / 0 skipped``, or do not read it as a result at all.

Strict TDD: written BEFORE the migration existed (RED -> GREEN).
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_VERSIONS_DIR = _BACKEND_DIR / "src/mobeats_kb/infrastructure/persistence/postgres/versions"

# The revision under test and the one right before it. Explicit, never a
# relative `-1`: a relative step silently follows whatever lands on top next.
_REVISION = "f5a6b7c8d9e0"
_DOWN_REVISION = "e4f5a6b7c8d9"

#: The revision that FROZE the 25-code list this downgrade must restore. Read
#: from that migration instead of retyped here, because "the previous CHECK" is
#: by definition whatever that revision wrote.
_EVENT_LOG_MIGRATION = _VERSIONS_DIR / "20260918_0001_d3e4f5a6b7c8_drive_sync_event_log.py"

#: Postgres names an inline column CHECK `<table>_<column>_check`. The upgrade
#: drops and re-adds the constraint, and it MUST keep this name: the drop has no
#: `IF EXISTS`, so a future migration relies on finding it under this name.
_CODE_CHECK_NAME = "drive_sync_file_events_code_check"

_FILE_INDEX = "ix_drive_sync_file_events_file"
_RUNS_INDEX = "ix_drive_sync_runs_corpus_health"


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


def _run_alembic(target: str, database_url: str, *, verb: str) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <verb> <target>`` the way production does (each migration
    module carries its own copy, as ``test_admin_grants_backfill_migration.py``)."""
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=180,
    )


def _load_module(path: Path, name: str) -> ModuleType:
    """Import a migration by path: its file name starts with digits."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"no migration at {path}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _frozen_previous_codes() -> tuple[str, ...]:
    codes: tuple[str, ...] = _load_module(_EVENT_LOG_MIGRATION, "_event_log_d3e4")._EVENT_CODES  # noqa: SLF001
    return codes


async def _exec(url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for statement, params in statements:
                await conn.execute(sa.text(statement), params)
    finally:
        await engine.dispose()


async def _rows(url: str, statement: str, params: dict[str, Any] | None = None) -> list[Any]:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            return list((await conn.execute(sa.text(statement), params or {})).fetchall())
    finally:
        await engine.dispose()


async def _code_checks(superuser_url: str) -> list[tuple[str, str]]:
    """Every CHECK on ``drive_sync_file_events`` that constrains ``code``."""
    rows = await _rows(
        superuser_url,
        "SELECT c.conname, pg_get_constraintdef(c.oid) FROM pg_constraint c "
        "JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE t.relname = 'drive_sync_file_events' AND c.contype = 'c' "
        "AND pg_get_constraintdef(c.oid) LIKE '%(code %'",
    )
    return [(str(name), str(definition)) for name, definition in rows]


def _quoted_literals(definition: str) -> set[str]:
    """Everything between an odd and an even quote is a literal of the IN list."""
    return set(definition.split("'")[1::2])


async def _indexes(superuser_url: str) -> dict[str, str]:
    rows = await _rows(
        superuser_url,
        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' "
        "AND tablename IN ('drive_sync_file_events', 'drive_sync_runs')",
    )
    return {str(name): str(definition) for name, definition in rows}


async def _force_rls(superuser_url: str) -> bool:
    rows = await _rows(
        superuser_url,
        "SELECT relforcerowsecurity FROM pg_class "
        "WHERE relname = 'drive_sync_file_events' AND relkind = 'r'",
    )
    return bool(rows[0][0])


async def _version(superuser_url: str) -> str:
    rows = await _rows(superuser_url, "SELECT version_num FROM alembic_version")
    return str(rows[0][0])


_INSERT_EVENT_SQL = (
    "INSERT INTO drive_sync_file_events "
    "(id, org_id, run_id, collection_id, file_id, code, severity, message, payload) "
    "VALUES (:id, :org, :run, NULL, :file, :code, :severity, :msg, CAST(:payload AS jsonb))"
)


async def _seed_org(superuser_url: str, label: str) -> str:
    """One org with one ``change_isolated`` row and one ``dispatched`` row.

    Seeded with the superuser, which bypasses RLS: the seed is not what is
    measured, the migration is. The ``dispatched`` row is the control: the
    downgrade deletes by code, and it MUST leave every other code alone.
    """
    org = str(uuid.uuid4())
    run = str(uuid.uuid4())
    await _exec(
        superuser_url,
        [
            ("INSERT INTO orgs (id, name) VALUES (:id, :n)", {"id": org, "n": f"Iso {label}"}),
            (
                _INSERT_EVENT_SQL,
                {
                    "id": str(uuid.uuid4()),
                    "org": org,
                    "run": run,
                    "file": f"file-iso-{label}",
                    "code": "change_isolated",
                    "severity": "error",
                    "msg": "Drive no entrego el archivo; el cambio se omite hasta que vuelva a cambiar.",
                    "payload": json.dumps({"stage": "fetch", "error_class": "DriveNotFound"}),
                },
            ),
            (
                _INSERT_EVENT_SQL,
                {
                    "id": str(uuid.uuid4()),
                    "org": org,
                    "run": run,
                    "file": f"file-ok-{label}",
                    "code": "dispatched",
                    "severity": "info",
                    "msg": None,
                    "payload": json.dumps({"file_name": f"ok-{label}.docx"}),
                },
            ),
        ],
    )
    return org


@pytest.fixture(scope="module")
async def downgraded(pg_container: PostgresEndpoint, rls_owner_url: str) -> dict[str, Any]:
    """Seed two orgs, step down to ``e4f5a6b7c8d9`` as the owner, capture, go back to head."""
    superuser_url = pg_container.owner_url()

    # The role MUST be the dev shape; otherwise the whole module measures something else.
    shape = await _rows(
        rls_owner_url,
        "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user",
    )
    assert shape == [(False, False)], f"rls_owner is not the RDS-master shape: {shape}"

    orgs = [await _seed_org(superuser_url, "a"), await _seed_org(superuser_url, "b")]
    # Every change_isolated row in the database, not only the seeded ones:
    # another test of this module may have inserted its own before this runs.
    isolated_before = (
        await _rows(
            superuser_url,
            "SELECT count(*) FROM drive_sync_file_events WHERE code = 'change_isolated'",
        )
    )[0][0]

    # A later revision may sit on top of this one: step down to it FIRST so the
    # version recorded below keeps meaning "this module tests f5a6b7c8d9e0".
    to_revision = _run_alembic(_REVISION, rls_owner_url, verb="downgrade")
    at_revision = await _version(superuser_url)
    down = _run_alembic(_DOWN_REVISION, rls_owner_url, verb="downgrade")

    state: dict[str, Any] = {
        "orgs": orgs,
        "isolated_before": isolated_before,
        "to_revision": to_revision,
        "at_revision": at_revision,
        "down": down,
        "version": await _version(superuser_url),
        "isolated": (
            await _rows(
                superuser_url,
                "SELECT count(*) FROM drive_sync_file_events "
                "WHERE code = 'change_isolated' AND org_id = ANY(CAST(:orgs AS uuid[]))",
                {"orgs": orgs},
            )
        )[0][0],
        "dispatched": (
            await _rows(
                superuser_url,
                "SELECT count(*) FROM drive_sync_file_events "
                "WHERE code = 'dispatched' AND org_id = ANY(CAST(:orgs AS uuid[]))",
                {"orgs": orgs},
            )
        )[0][0],
        "checks": await _code_checks(superuser_url),
        "force": await _force_rls(superuser_url),
        "indexes": await _indexes(superuser_url),
    }

    up = _run_alembic("head", rls_owner_url, verb="upgrade")
    assert up.returncode == 0, f"re-upgrade failed:\n{up.stdout}\n{up.stderr}"
    return state


def _assert_downgrade_ran(state: dict[str, Any]) -> None:
    """The precondition every downgrade test shares, with the alembic output on failure."""
    to_revision = state["to_revision"]
    assert to_revision.returncode == 0, (
        f"downgrade to {_REVISION} failed:\n{to_revision.stdout}\n{to_revision.stderr}"
    )
    assert state["at_revision"] == _REVISION, (
        f"this module is not testing {_REVISION} but {state['at_revision']}"
    )
    down = state["down"]
    assert down.returncode == 0, f"downgrade as rls_owner failed:\n{down.stdout}\n{down.stderr}"
    assert state["version"] == _DOWN_REVISION


# --------------------------------------------------------------------------- #
# Upgrade
# --------------------------------------------------------------------------- #


async def test_the_event_log_accepts_change_isolated_after_the_upgrade(
    pg_container: PostgresEndpoint,
) -> None:
    superuser_url = pg_container.owner_url()
    org = str(uuid.uuid4())
    event_id = str(uuid.uuid4())
    await _exec(
        superuser_url,
        [
            ("INSERT INTO orgs (id, name) VALUES (:id, 'Iso accept')", {"id": org}),
            (
                _INSERT_EVENT_SQL,
                {
                    "id": event_id,
                    "org": org,
                    "run": str(uuid.uuid4()),
                    "file": "file-accept",
                    "code": "change_isolated",
                    "severity": "error",
                    "msg": "No se pudo resolver la carpeta del archivo.",
                    "payload": json.dumps(
                        {
                            "file_name": "acuerdo.docx",
                            "stage": "attribution",
                            "error_class": "DriveNotFound",
                        }
                    ),
                },
            ),
        ],
    )

    rows = await _rows(
        superuser_url,
        "SELECT code, collection_id FROM drive_sync_file_events WHERE id = :id",
        {"id": event_id},
    )
    assert rows == [("change_isolated", None)]


async def test_the_code_check_keeps_its_generated_name(pg_container: PostgresEndpoint) -> None:
    """Exactly ONE code CHECK, under its generated name, and it is the one that grew.

    Asserting only the name would pass before the migration existed; asserting
    that THIS constraint lists ``change_isolated`` is what ties the name to the
    upgrade's DROP/ADD.
    """
    checks = await _code_checks(pg_container.owner_url())

    assert [name for name, _ in checks] == [_CODE_CHECK_NAME], checks
    assert "change_isolated" in _quoted_literals(checks[0][1]), checks[0][1]


# --------------------------------------------------------------------------- #
# Downgrade, as the non-superuser owner under FORCE RLS
# --------------------------------------------------------------------------- #


async def test_the_downgrade_deletes_change_isolated_rows_as_the_non_superuser_owner(
    downgraded: dict[str, Any],
) -> None:
    """No ``change_isolated`` row survives, in either org, and the CHECK is the frozen 25.

    Both mutants of task 1.7 die here: without the ``DELETE`` the restored
    ``CHECK`` rejects the seeded rows; without the ``NO FORCE`` the owner is
    filtered and ``row_security = off`` makes Postgres raise. Either way the
    downgrade returns non-zero.
    """
    _assert_downgrade_ran(downgraded)

    assert downgraded["isolated"] == 0, "change_isolated rows survived the downgrade"
    assert downgraded["dispatched"] == len(downgraded["orgs"]), (
        "the downgrade deleted rows of another code"
    )
    # The deleted count is logged, so the destructive step leaves a trace in
    # the migration Job's log.
    assert downgraded["isolated_before"] >= len(downgraded["orgs"])
    logged = f"change_isolated rows deleted: total={downgraded['isolated_before']}"
    assert logged in downgraded["down"].stderr, downgraded["down"].stderr

    checks = downgraded["checks"]
    assert [name for name, _ in checks] == [_CODE_CHECK_NAME], checks
    frozen = _frozen_previous_codes()
    assert "change_isolated" not in frozen
    assert _quoted_literals(checks[0][1]) == set(frozen), checks[0][1]


async def test_the_downgrade_restores_force_rls_on_the_event_log(
    downgraded: dict[str, Any],
) -> None:
    _assert_downgrade_ran(downgraded)
    assert downgraded["force"] is True, "the downgrade left the event log without FORCE RLS"


async def test_the_downgrade_restores_the_file_index_and_drops_the_runs_index(
    downgraded: dict[str, Any],
) -> None:
    _assert_downgrade_ran(downgraded)
    indexes = downgraded["indexes"]

    assert _RUNS_INDEX not in indexes, indexes
    file_index = indexes[_FILE_INDEX]
    assert "(org_id, file_id, occurred_at DESC)" in file_index, file_index
    assert "seq" not in file_index, file_index
