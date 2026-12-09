"""Integration: the health of the corpus runs, read from ``drive_sync_runs`` (real Postgres).

Change ``drive-sync-aislar-cambio-y-alertar``, design D7/D8 and its SQL; specs
``api-endpoints`` §la-bitacora-publica-la-salud-de-las-corridas-de-corpus and
``drive-sync`` §la-corrida-de-corpus-avisa-desde-la-segunda-falla-seguida.

ONE BODY, TWO SCOPES
--------------------
``corpus_run_health`` (the API, app role) scopes by the authorized collections
and groups them per drive; ``corpus_failure_streak`` (the worker, sweep role)
scopes by one drive. Both run the SAME composed body, and the last test here
proves the two readings agree -- including that the sweep role, under the
tenant GUC the repository sets, sees the rows at all.

The streak is "failed corpus runs after the latest ok one". ``skipped_locked``
and ``deferred`` rows neither count nor reset it. Runs are seeded through the
real writer (``record_run`` as the sweep role) with explicit ``started_at``, so
the order is the one the test states and never an accident of ``now()``.

READ THE RESULT OF THIS FILE AS::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_run_health.py --no-cov

reporting ``N passed / 0 skipped``. A skipped integration test is
indistinguishable from one that passes.

Every test owns its drive ids, so no test counts another test's runs.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.drive_sync_event_log_repository import (
    PostgresDriveSyncEventLogRepository,
    _compose_run_health,
)
from mobeats_kb.ports.drive_sync_event_log_port import CorpusRunHealth, DriveSyncRun
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_SWEEP_USER = "mobeats_drive_sync"
_SWEEP_PASSWORD = "drive_sync_dev"  # noqa: S105 - throwaway test container credential

ORG = str(uuid.uuid4())
OTHER_ORG = str(uuid.uuid4())
_T0 = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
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


@pytest.fixture(scope="module")
async def seeded_orgs(pg_container: PostgresEndpoint) -> tuple[str, str]:
    """Two orgs, and a LOGIN for the sweep role that ships ``NOLOGIN``."""
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(f"ALTER ROLE {_SWEEP_USER} LOGIN PASSWORD '{_SWEEP_PASSWORD}'")  # noqa: S608
        )
        for org_id in (ORG, OTHER_ORG):
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org_id, "n": f"Org {org_id[:8]}"},
            )
    await engine.dispose()
    return ORG, OTHER_ORG


@pytest.fixture
async def app_engine(
    pg_container: PostgresEndpoint, seeded_orgs: tuple[str, str]
) -> AsyncIterator[AsyncEngine]:
    assert seeded_orgs
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@pytest.fixture
async def sweep_engine(
    pg_container: PostgresEndpoint, seeded_orgs: tuple[str, str]
) -> AsyncIterator[AsyncEngine]:
    assert seeded_orgs
    engine = create_async_engine(
        pg_container.async_url(_SWEEP_USER, _SWEEP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@pytest.fixture
def reader(app_engine: AsyncEngine) -> PostgresDriveSyncEventLogRepository:
    """The API's reading: app role, ``SELECT`` only."""
    return PostgresDriveSyncEventLogRepository(app_engine)


@pytest.fixture
def sweep(sweep_engine: AsyncEngine) -> PostgresDriveSyncEventLogRepository:
    """The worker's log adapter: sweep role, the one that writes the runs."""
    return PostgresDriveSyncEventLogRepository(sweep_engine)


def _drive() -> str:
    return f"0A{uuid.uuid4().hex[:12]}"


async def _collection(pg_container: PostgresEndpoint, drive_id: str, *, org_id: str = ORG) -> str:
    collection_id = str(uuid.uuid4())
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO collections (id, org_id, name, drive_id, drive_folder_id) "
                "VALUES (:id, :org, :n, :drive, :folder)"
            ),
            {
                "id": collection_id,
                "org": org_id,
                "n": f"Carpeta {collection_id[:8]}",
                "drive": drive_id,
                "folder": f"folder-{collection_id[:8]}",
            },
        )
    await engine.dispose()
    return collection_id


async def _runs(
    sweep: PostgresDriveSyncEventLogRepository,
    drive_id: str,
    *outcomes: str,
    org_id: str = ORG,
    kind: str = "corpus",
    offset_minutes: int = 0,
) -> list[DriveSyncRun]:
    """One run per outcome, one minute apart, in the order given."""
    written: list[DriveSyncRun] = []
    for index, outcome in enumerate(outcomes):
        started = _T0 + timedelta(minutes=offset_minutes + index)
        run = DriveSyncRun(
            org_id=org_id,
            run_id=str(uuid.uuid4()),
            kind=kind,
            drive_id=drive_id,
            started_at=started,
            finished_at=started + timedelta(seconds=30),
            outcome=outcome,
            error_code=f"Error{index}" if outcome == "failed" else None,
        )
        await sweep.record_run(run)
        written.append(run)
    return written


async def _only(
    reader: PostgresDriveSyncEventLogRepository, collection_ids: list[str]
) -> CorpusRunHealth:
    health = await reader.corpus_run_health(org_id=ORG, collection_ids=collection_ids)
    assert len(health) == 1, health
    return health[0]


# --------------------------------------------------------------------------- #
# The streak
# --------------------------------------------------------------------------- #


async def test_run_health_counts_failed_runs_since_the_latest_ok(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """``ok, failed, failed``: two in a row, since the first failed one."""
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    _ok, first, last = await _runs(sweep, drive_id, "ok", "failed", "failed")

    entry = await _only(reader, [collection])

    assert entry.drive_id == drive_id
    assert entry.collection_ids == (collection,)
    assert entry.consecutive_failures == 2
    assert entry.failing_since == first.started_at
    assert entry.last_outcome == "failed"
    assert entry.last_run_id == last.run_id
    assert entry.last_run_at == last.started_at
    assert entry.last_error_code == last.error_code


async def test_run_health_ignores_skipped_locked_runs_in_the_streak(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """A held lock and a deferred run neither count nor reset the streak.

    ``failed, skipped_locked, failed, deferred``: the streak is 2, and the last
    run is the second ``failed`` -- the newer ``deferred`` row is not a run with
    an outcome the card can report.
    """
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    first, _locked, second, _deferred = await _runs(
        sweep, drive_id, "failed", "skipped_locked", "failed", "deferred"
    )

    entry = await _only(reader, [collection])

    assert entry.consecutive_failures == 2
    assert entry.failing_since == first.started_at
    assert entry.last_run_id == second.run_id
    assert entry.last_outcome == "failed"


async def test_run_health_resets_after_an_ok_run(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """``failed, failed, ok``: no streak, and the last run is the ok one."""
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    *_, ok = await _runs(sweep, drive_id, "failed", "failed", "ok")

    entry = await _only(reader, [collection])

    assert entry.consecutive_failures == 0
    assert entry.failing_since is None
    assert entry.last_outcome == "ok"
    assert entry.last_run_id == ok.run_id
    assert entry.last_error_code is None


# --------------------------------------------------------------------------- #
# The scope
# --------------------------------------------------------------------------- #


async def test_run_health_is_one_entry_per_drive_with_its_collections(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """Two collections of drive A and one of drive B: two entries, ordered by drive."""
    drive_a, drive_b = sorted([_drive(), _drive()])
    a1 = await _collection(pg_container, drive_a)
    a2 = await _collection(pg_container, drive_a)
    b1 = await _collection(pg_container, drive_b)
    await _runs(sweep, drive_a, "failed")
    await _runs(sweep, drive_b, "ok")

    health = await reader.corpus_run_health(org_id=ORG, collection_ids=[b1, a2, a1])

    assert [entry.drive_id for entry in health] == [drive_a, drive_b]
    assert health[0].collection_ids == tuple(sorted([a1, a2]))
    assert health[0].consecutive_failures == 1
    assert health[1].collection_ids == (b1,)
    assert health[1].consecutive_failures == 0


async def test_run_health_omits_drives_without_corpus_runs(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """A drive with only an initial run and a held lock has no corpus outcome: no entry."""
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    await _runs(sweep, drive_id, "failed", kind="initial")
    await _runs(sweep, drive_id, "skipped_locked", offset_minutes=5)

    health = await reader.corpus_run_health(org_id=ORG, collection_ids=[collection])

    assert health == ()


async def test_run_health_is_tenant_scoped(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """Another org failing on the SAME ``drive_id`` does not count, for either reader."""
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    await _collection(pg_container, drive_id, org_id=OTHER_ORG)
    _ok, own_failure = await _runs(sweep, drive_id, "ok", "failed")
    await _runs(sweep, drive_id, "failed", "failed", org_id=OTHER_ORG, offset_minutes=10)

    entry = await _only(reader, [collection])
    streak = await sweep.corpus_failure_streak(org_id=ORG, drive_id=drive_id)

    assert entry.consecutive_failures == 1
    assert entry.last_run_id == own_failure.run_id
    assert streak is not None
    assert streak.consecutive_failures == 1
    assert streak.last_run_id == own_failure.run_id


async def test_run_health_refuses_an_empty_collection_set(
    reader: PostgresDriveSyncEventLogRepository,
) -> None:
    """An empty set authorizes nothing: answering it with ``()`` would be a lie."""
    with pytest.raises(ValueError, match="at least one collection"):
        await reader.corpus_run_health(org_id=ORG, collection_ids=[])


# --------------------------------------------------------------------------- #
# The plan
# --------------------------------------------------------------------------- #


def _nodes(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield node
    for child in node.get("Plans", []):
        yield from _nodes(child)


async def _explain(
    pg_container: PostgresEndpoint, org_id: str, sql: str, parameters: dict[str, Any]
) -> dict[str, Any]:
    """The executed plan of ``sql`` as the READING role, under the tenant GUC."""
    app = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    async with app.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        raw = (
            await conn.execute(sa.text(f"EXPLAIN (ANALYZE, FORMAT JSON) {sql}"), parameters)
        ).scalar_one()
    await app.dispose()
    document = json.loads(raw) if isinstance(raw, str) else raw
    plan: dict[str, Any] = document[0]["Plan"]
    return plan


async def test_run_health_query_uses_the_partial_corpus_index(
    pg_container: PostgresEndpoint, seeded_orgs: tuple[str, str]
) -> None:
    """The composed SQL of BOTH scopes reads ``drive_sync_runs`` only through the partial index.

    Its own org with real volume (100 drives x 60 runs, a third of them
    ``initial``), so the planner has a choice to make and a ``Seq Scan`` is
    what a missing ``kind = 'corpus'`` literal would buy.
    """
    assert seeded_orgs
    plan_org = str(uuid.uuid4())
    drives = [f"0Aplan{index:03d}" for index in range(100)]
    owner = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with owner.begin() as conn:
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'org del plan de salud')"),
            {"id": plan_org},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO drive_sync_runs (org_id, run_id, kind, drive_id, started_at, outcome) "
                "SELECT CAST(:org AS uuid), gen_random_uuid(), "
                "CASE WHEN g % 3 = 0 THEN 'initial' ELSE 'corpus' END, "
                "'0Aplan' || lpad((g % 100)::text, 3, '0'), "
                "now() - (g || ' minutes')::interval, "
                "CASE WHEN g % 4 = 0 THEN 'failed' ELSE 'ok' END "
                "FROM generate_series(1, 6000) g"
            ),
            {"org": plan_org},
        )
        await conn.execute(sa.text("ANALYZE drive_sync_runs"))
    await owner.dispose()
    collection = await _collection(pg_container, drives[7], org_id=plan_org)

    for sql, parameters in (
        _compose_run_health(collection_ids=[collection]),
        _compose_run_health(drive_id=drives[7]),
    ):
        plan = await _explain(pg_container, plan_org, sql, parameters)
        rendered = json.dumps(plan, indent=1)
        on_runs = [node for node in _nodes(plan) if node.get("Relation Name") == "drive_sync_runs"]
        assert on_runs, rendered
        assert {node.get("Index Name") for node in on_runs} == {_RUNS_INDEX}, rendered


# --------------------------------------------------------------------------- #
# The worker reads what the API reads
# --------------------------------------------------------------------------- #


async def test_failure_streak_as_the_sweep_role_matches_the_api_reading(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """The sweep role, under the GUC its repository sets, sees the same streak as the API.

    This is the proof the tasks asked for instead of an assumption: the worker
    reads with ``mobeats_drive_sync``, whose RLS policy on ``drive_sync_runs``
    has no ``TO`` clause and filters by the tenant GUC. If that role saw zero
    rows the streak would be ``None`` and the alert could never fire.
    """
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    await _cursor(pg_container, drive_id, last_drained_at=_T0 - timedelta(minutes=1))
    await _runs(sweep, drive_id, "ok", "failed", "skipped_locked", "failed")

    api = await _only(reader, [collection])
    worker = await sweep.corpus_failure_streak(org_id=ORG, drive_id=drive_id)

    assert worker is not None, "the sweep role read no corpus run at all"
    assert worker.consecutive_failures == 2, "non-vacuity: the seeded streak is 2"
    assert worker.held_runs == 1, "non-vacuity: the sweep role read the cursor"
    assert worker.collection_ids == (), "the worker scope names no collection"
    assert replace(worker, collection_ids=api.collection_ids) == api


class _StreakOnlyRuntime:
    """The one method of the worker runtime the alert reads, over the REAL repository."""

    def __init__(self, repository: PostgresDriveSyncEventLogRepository) -> None:
        self._repository = repository

    async def failure_streak(self, org_id: str, drive_id: str) -> CorpusRunHealth | None:
        return await self._repository.corpus_failure_streak(org_id=org_id, drive_id=drive_id)


async def test_the_worker_alert_fires_on_the_real_streak_of_two_failed_runs(
    sweep: PostgresDriveSyncEventLogRepository, caplog: pytest.LogCaptureFixture
) -> None:
    """Runtime harness of the alert: two failed corpus runs seeded, one ERROR line read back."""
    from mobeats_kb.infrastructure.workers.sync_drive import _alert_on_failure_streak

    drive_id = _drive()
    first, _second = await _runs(sweep, drive_id, "failed", "failed")
    caplog.set_level(logging.DEBUG, logger="mobeats_kb.worker.drive_sync")

    await _alert_on_failure_streak(_StreakOnlyRuntime(sweep), ORG, drive_id)  # type: ignore[arg-type]

    alerts = [
        record
        for record in caplog.records
        if record.getMessage().startswith("drive_sync_consecutive_failures")
    ]
    assert [record.levelno for record in alerts] == [logging.ERROR]
    assert "consecutive_failures=2" in alerts[0].getMessage()
    assert f"failing_since={first.started_at}" in alerts[0].getMessage()


# --------------------------------------------------------------------------- #
# Correction RESILIENCE-001 -- the held cursor, counted and visible
# --------------------------------------------------------------------------- #
#
# A cursor held indefinitely records `ok` runs forever, so the failure streak
# never sees it. `held_runs` is the count of `ok` corpus runs that STARTED after
# the cursor last moved (`drive_sync_cursor.last_drained_at`), and
# `cursor_held_since` is that instant. The run that advances the cursor sets
# `last_drained_at` at the END of its drain, after its own `started_at`, so it
# is never counted by its own drain.


async def _cursor(
    pg_container: PostgresEndpoint,
    drive_id: str,
    *,
    last_drained_at: datetime | None,
    created_at: datetime = _T0 - timedelta(hours=1),
    org_id: str = ORG,
) -> None:
    """Seed the corpus cursor as the owner, with the instants the test states."""
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO drive_sync_cursor (org_id, drive_id, page_token, last_drained_at, "
                "created_at) VALUES (:org, :drive, 'token-1', :drained, :created)"
            ),
            {
                "org": org_id,
                "drive": drive_id,
                "drained": last_drained_at,
                "created": created_at,
            },
        )
    await engine.dispose()


async def test_held_runs_count_only_ok_corpus_runs_after_the_last_drain(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """Only ``ok`` CORPUS runs that started after ``last_drained_at`` count.

    Before the drain: one ``ok`` (the one that moved the cursor, not counted).
    After it: ``ok``, ``skipped_locked``, ``deferred``, ``failed``, ``ok`` and an
    ``initial`` ``ok``. Two of those are held ``ok`` corpus runs; every other
    outcome and the other kind would each move the count if they were read.
    """
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    drained_at = _T0 + timedelta(seconds=30)
    await _cursor(pg_container, drive_id, last_drained_at=drained_at)
    await _runs(sweep, drive_id, "ok")
    await _runs(
        sweep,
        drive_id,
        "ok",
        "skipped_locked",
        "deferred",
        "failed",
        "ok",
        offset_minutes=1,
    )
    await _runs(sweep, drive_id, "ok", kind="initial", offset_minutes=20)

    entry = await _only(reader, [collection])

    assert entry.held_runs == 2
    assert entry.cursor_held_since == drained_at
    assert entry.consecutive_failures == 0, "the later ok run reset the streak"


async def test_held_runs_reset_when_a_run_advances_the_cursor(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """Three held runs, then the cursor moves: zero again.

    The last run started EXACTLY at the new ``last_drained_at``. That is the
    run that drained, so it is not held: the comparison is strict.
    """
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    *_, advancing = await _runs(sweep, drive_id, "ok", "ok", "ok", "ok")
    await _cursor(pg_container, drive_id, last_drained_at=advancing.started_at)

    entry = await _only(reader, [collection])

    assert entry.held_runs == 0
    assert entry.cursor_held_since == advancing.started_at


async def test_held_runs_is_zero_without_a_cursor(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """No cursor row: nothing is held, and there is no instant to report."""
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    await _runs(sweep, drive_id, "ok", "ok", "ok", "ok", "ok")

    entry = await _only(reader, [collection])

    assert entry.held_runs == 0
    assert entry.cursor_held_since is None


async def test_a_never_drained_cursor_is_held_since_its_creation(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """A cursor whose first corpus run already held has ``last_drained_at`` NULL.

    It is the same outage from the very first run, so it counts from the
    cursor's creation instead of reading as "never held".
    """
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    created_at = _T0 - timedelta(minutes=5)
    await _cursor(pg_container, drive_id, last_drained_at=None, created_at=created_at)
    await _runs(sweep, drive_id, "ok", "ok", "ok", "ok")

    entry = await _only(reader, [collection])

    assert entry.held_runs == 4
    assert entry.cursor_held_since == created_at


async def test_held_runs_read_the_own_org_cursor_for_both_roles(
    pg_container: PostgresEndpoint,
    reader: PostgresDriveSyncEventLogRepository,
    sweep: PostgresDriveSyncEventLogRepository,
    sweep_engine: AsyncEngine,
) -> None:
    """Another org's cursor on the SAME ``drive_id`` is never the one read.

    The sweep role reads cursors cross-tenant on purpose (policy
    ``drive_sync_read_cursors`` is ``USING (true)``), so the GUC alone does not
    scope that table for it: the statement names the tenant. The other org's
    cursor moved AFTER every run, so reading it would answer 0.
    """
    drive_id = _drive()
    collection = await _collection(pg_container, drive_id)
    await _collection(pg_container, drive_id, org_id=OTHER_ORG)
    # The other org's cursor goes in FIRST, so an unscoped read meets it first.
    await _cursor(
        pg_container,
        drive_id,
        last_drained_at=_T0 + timedelta(hours=1),
        org_id=OTHER_ORG,
    )
    await _cursor(pg_container, drive_id, last_drained_at=_T0 - timedelta(minutes=1))
    await _runs(sweep, drive_id, "ok", "ok", "ok")
    await _runs(sweep, drive_id, "ok", org_id=OTHER_ORG, offset_minutes=90)

    entry = await _only(reader, [collection])
    worker = await sweep.corpus_failure_streak(org_id=ORG, drive_id=drive_id)
    # The statement itself, as the sweep role: ONE row. Two cursors joined would
    # be two rows, and `.first()` would pick one by heap order -- a pass by luck.
    statement, parameters = _compose_run_health(drive_id=drive_id)
    async with sweep_engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        rows = (await conn.execute(sa.text(statement), parameters)).fetchall()

    assert entry.held_runs == 3
    assert worker is not None
    assert worker.held_runs == 3
    assert worker.cursor_held_since == _T0 - timedelta(minutes=1)
    assert [(row.held_runs, row.cursor_held_since) for row in rows] == [
        (3, _T0 - timedelta(minutes=1))
    ]


async def test_the_worker_held_cursor_alert_fires_on_the_real_count(
    pg_container: PostgresEndpoint,
    sweep: PostgresDriveSyncEventLogRepository,
) -> None:
    """Runtime harness: four held ok runs seeded, one ERROR line on the ROOT logger.

    Read off the root logger's real handler chain, not ``caplog``: a
    ``.error`` downgraded to ``.debug`` would still reach ``caplog``.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import _alert_on_held_cursor

    drive_id = _drive()
    drained_at = _T0 - timedelta(minutes=1)
    await _cursor(pg_container, drive_id, last_drained_at=drained_at)
    await _runs(sweep, drive_id, "ok", "ok", "ok", "ok")
    seen: list[logging.LogRecord] = []

    class _Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            seen.append(record)

    handler = _Collect(level=logging.ERROR)
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        await _alert_on_held_cursor(_StreakOnlyRuntime(sweep), ORG, drive_id)  # type: ignore[arg-type]
    finally:
        root.removeHandler(handler)

    alerts = [r for r in seen if r.getMessage().startswith("drive_sync_cursor_held_too_long")]
    assert [record.levelno for record in alerts] == [logging.ERROR]
    assert "held_runs=4" in alerts[0].getMessage()
    assert f"since={drained_at}" in alerts[0].getMessage()
