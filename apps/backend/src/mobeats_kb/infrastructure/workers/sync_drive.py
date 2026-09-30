"""The two entry points that make the Drive sync engine actually run.

WHY THIS MODULE EXISTS
----------------------
Until it did, ``SyncDriveCorpusUseCase`` had no production consumer at all: the
engine, its repository, its writer and its adapters were reachable only from
tests, and ``areas.py`` enqueued a job named ``initial_sync`` that no worker
knew about. arq does not warn about that — an unknown function name is accepted,
stored and never run — so the whole feature was inert with every test green.
This module is the composition root that closes both holes:

* :func:`run_drive_sync` — the cron. Rescues every linked folder still
  ``pendiente``, then sweeps the cursors of every corpus and runs one
  tenant-scoped pass over each.
* :func:`initial_sync` — the job ``areas.py`` enqueues when a folder is linked.
  Registered under EXACTLY that name; the unit test compares both sides against
  the same symbol so a rename cannot silently unplug it.

THE TWO-ROLE DANCE (tasks §0.8)
-------------------------------
``mobeats_drive_sync`` NEVER writes. It answers the cron's TWO discovery
questions across tenants, each through its own narrow policy, and nothing else:

* *which corpora have work?* — ``drive_sync_cursor`` (D20).
* *which linked folders never finished their first listing?* — ``collections``
  restricted to ``pendiente`` rows with resolved identity, and to five id-like
  columns (review C-1). The second question CANNOT be derived from the first: the
  cursor of a corpus is created BY the initial sync, so a folder that never got
  there has none — and that is exactly the folder to rescue.

Everything after those answers — the feed, the state machine, ``sources``, the
chunks — runs through the APPLICATION role with ``app.current_org_id`` set for
that org and that transaction only.

So the sweep engine is built here, used for one statement, and disposed; the
per-corpus work gets a fresh repository and a fresh writer bound to one org.
Wiring it backwards is not a silent bug: ``tenant_isolation_*`` carries no ``TO``
clause, so its ``WITH CHECK`` refuses any write the sweep role attempts.

WHY THE POLICY FLAG AND THE DSN ARE DIFFERENT QUESTIONS (D25)
-------------------------------------------------------------
``DRIVE_SYNC_ENABLED`` is policy and gates BOTH triggers, the cron and the job.
``DRIVE_SYNC_DATABASE_URL`` is capacity and gates ONLY the cron, because only
the cron reads across tenants; the initial sync is told its org in the payload.
Conflating them is what produced the half-lever this cycle already corrected
once: with the DSN as the lever, the cron went inert and the ``PUT`` kept
enqueueing.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol

from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.drive_sync_events import (
    CONSECUTIVE_FAILURES_ALERT_THRESHOLD,
    CURSOR_HELD_ALERT_RUNS,
)
from mobeats_kb.application.use_cases.sync_drive_corpus import (
    InitialSyncResult,
    SyncDriveCorpusUseCase,
)
from mobeats_kb.ports.drive_sync_event_log_port import DriveSyncRun
from mobeats_kb.ports.drive_sync_repository_port import CorpusLockUnavailable

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from mobeats_kb.application.use_cases.sync_drive_corpus import SyncRunResult
    from mobeats_kb.ports.drive_sync_event_log_port import (
        CorpusRunHealth,
        DriveSyncEventLogPort,
    )
    from mobeats_kb.ports.drive_sync_repository_port import DriveSyncRepositoryPort

logger = logging.getLogger("mobeats_kb.worker.drive_sync")


class DriveSyncRuntime(Protocol):
    """Everything the two jobs need that touches the world outside the process.

    A protocol and not a bag of factories: the jobs are POLICY (is the sync on?
    does a held lock abort the sweep?) and that policy has to be testable
    without Postgres, Redis, S3, OpenSearch and Google all being up. The
    production implementation below is the only place the five adapters meet.
    """

    async def list_corpora(self) -> list[tuple[str, str]]:
        """``(org_id, drive_id)`` of every corpus with a cursor. Cross-tenant."""
        ...

    async def list_pending_initial_syncs(self) -> list[tuple[str, str]]:
        """``(org_id, collection_id)`` of every folder still ``pendiente``.

        A SECOND discovery question, because the first one cannot answer it: a
        folder that never completed its initial sync has no cursor, so
        ``list_corpora`` cannot see it (C-1).
        """
        ...

    async def run_corpus(
        self, org_id: str, drive_id: str, *, corpora_in_tick: int = 1, run_id: str
    ) -> SyncRunResult:
        """One drain+dispatch pass over one corpus, tenant-scoped.

        ``corpora_in_tick`` travels from the sweep into the engine because the
        dispatch ceiling is read off the SHARED default queue and the engine
        only ever sees one corpus (C-8).

        ``run_id`` is minted by the SWEEP and not by the engine, and it is
        required rather than optional: the summary row is written out here,
        including when the engine raised, and an id minted after the fact would
        name a run no event carries.
        """
        ...

    async def run_initial(
        self, org_id: str, collection_id: str, *, run_id: str
    ) -> InitialSyncResult:
        """The initial listing of one freshly linked folder, tenant-scoped."""
        ...

    def events_emitted_so_far(self) -> int:
        """How many events the LAST run this runtime started has emitted.

        It exists for ONE case: the summary row of a run whose engine RAISED.
        `SyncRunResult`/`InitialSyncResult` only exist on the happy path, so
        reading the count off them meant every failed run persisted
        `events_emitted = 0` — a FALSE value, in an append-only table with no
        purge, that nobody can correct afterwards. D3 reopens the unlimited
        retention on "a single run with `events_emitted` > 50,000", and the
        reachable, most expensive way to produce that burst is precisely a large
        initial listing that blows up halfway, after emitting one event per
        file. As it was, that trigger could never fire.

        NOT a coroutine: it reads a counter the engine already holds in memory.

        Returns 0 when no run was started, which is the honest answer.
        """
        ...

    async def record_run(self, run: DriveSyncRun) -> None:
        """Append the summary row of one run, in its OWN transaction (D1/D9).

        Its own transaction because it SUMMARISES: it is not part of any state
        transition, so binding it to one would make a run that finished its work
        fail over a counter.
        """
        ...

    async def failure_streak(self, org_id: str, drive_id: str) -> CorpusRunHealth | None:
        """The corpus-run health of one drive, read AFTER a failed run was recorded.

        The same composed body the API reads (design D7), so the worker's alert
        and the screen's banner cannot disagree. ``None`` when there is nothing
        to read: no ok/failed corpus run, or the log is off.
        """
        ...

    async def aclose(self) -> None:
        """Release the long-lived clients this runtime opened."""
        ...


class _ProductionRuntime:
    """The real wiring: five adapters, and one engine per role.

    The Drive adapter is built PER RUN rather than once per worker. It owns an
    ``httpx.AsyncClient`` and a cached impersonated token, and the cron ticks
    every fifteen minutes: a client kept alive across that gap buys one saved
    token mint and pays with idle sockets that the other end may have closed
    long ago. Building it here also keeps its lifetime visible — it is opened
    and closed by the same ``try/finally`` that owns the run.
    """

    def __init__(self, ctx: dict[str, Any]) -> None:
        from mobeats_kb.infrastructure.adapters.drive.http_drive_adapter import HttpDriveAdapter
        from mobeats_kb.infrastructure.adapters.drive.wif_credentials import (
            DriveWifConfig,
            WifDriveCredentials,
        )
        from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

        self._settings = get_settings()
        #: El motor de la ULTIMA corrida, guardado solo para poder leerle el
        #: contador de eventos cuando levanto. Ver `events_emitted_so_far`.
        self._last_engine: SyncDriveCorpusUseCase | None = None
        self._drive = HttpDriveAdapter(
            WifDriveCredentials(
                DriveWifConfig(
                    project_number=self._settings.drive_wif_project_number,
                    pool_id=self._settings.drive_wif_pool_id,
                    provider_id=self._settings.drive_wif_provider_id,
                    service_account_email=self._settings.drive_service_account_email,
                )
            )
        )
        # The worker's own pool, built once in `_worker_startup`. A second pool
        # here would be a second connection to Valkey per tick for no gain.
        #
        # DELIBERATELY UNANNOTATED. Naming its `ArqRedis` type here would import
        # arq outside `infrastructure/adapters/queue/`, and that boundary is
        # enforced by `test_arq_not_imported_outside_adapter` — which is exactly
        # what caught the first draft of this line. The adapter is the only
        # thing in this process allowed to know what an arq pool is.
        self._queue = ArqQueueAdapter(ctx["redis"])
        # Built once at startup too, and deliberately the SAME instances the
        # ingest pipeline uses: the purge has to hit the index the pipeline
        # writes to, and the raw copy has to land in the bucket the ingest job
        # will read from.
        self._search = ctx["search_port"]
        self._storage = ctx["storage"]

    def _use_case(self, org_id: str) -> SyncDriveCorpusUseCase:
        """One engine per corpus, bound to ONE tenant.

        A fresh repository per corpus is not incidental: it is what holds the
        corpus lock (the lock's transaction outlives ``acquire_corpus_lock``),
        so sharing one instance across corpora would make the second
        acquisition raise on the first one's held transaction.
        """
        from mobeats_kb.api.schemas.formats import resolve_max_bytes
        from mobeats_kb.infrastructure.persistence.postgres.drive_source_writer import (
            PostgresDriveSourceWriter,
        )
        from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
            PostgresDriveSyncRepository,
        )
        from mobeats_kb.infrastructure.persistence.postgres.session import get_engine

        app_engine = get_engine()
        settings = self._settings
        return SyncDriveCorpusUseCase(
            drive=self._drive,
            repository=PostgresDriveSyncRepository(app_engine),
            source_writer=PostgresDriveSourceWriter(app_engine, org_id=org_id),
            queue=self._queue,
            search=self._search,
            storage=self._storage,
            # THE LOG WRITER IS NOT ON THE APP ENGINE, AND THAT IS D10 BITING.
            # `mobeats_app` holds only `SELECT` on the two log tables: append-only
            # is a PRIVILEGE, so the only role that can write the log is the sweep
            # role. The consequence is worth naming because it couples two things
            # D25 deliberately separated: `DRIVE_SYNC_DATABASE_URL` used to gate
            # only the cron, and now the log of the `initial_sync` job depends on
            # it too. Without the DSN the log turns itself off — LOUDLY, one line
            # per engine built — instead of failing every write with a permission
            # error that would abort real transitions.
            event_log=self._event_log_repository(),
            event_log_enabled=self._event_log_enabled(),
            raw_bucket=self._settings.storage_bucket_raw,
            # THE SAME function the upload endpoint enforces (C-2). Bound here
            # and injected because `api/schemas/formats` sits ABOVE the
            # application layer: the engine may not import it, and a constant
            # copied down would be a second definition of the upload policy,
            # free to drift from `Settings` with nothing to notice.
            max_bytes_for=lambda content_type: resolve_max_bytes(content_type, settings),
            max_in_flight=self._settings.drive_sync_max_in_flight,
            max_ancestor_hops=self._settings.drive_sync_max_ancestor_hops,
            lock_retries=self._settings.drive_sync_lock_retries,
        )

    def _event_log_enabled(self) -> bool:
        """Whether this process can write the log at all, and say why if it cannot."""
        if not self._settings.drive_sync_event_log_enabled:
            return False
        if not self._settings.drive_sync_database_url:
            logger.warning(
                "drive_sync_event_log: apagado porque DRIVE_SYNC_DATABASE_URL no esta "
                "configurada. El rol de aplicacion solo tiene SELECT sobre la bitacora "
                "(D10), asi que sin ese DSN no hay ningun rol capaz de escribirla."
            )
            return False
        return True

    def _event_log_repository(self) -> DriveSyncEventLogPort:
        """The log adapter on the SWEEP engine, or an unusable one when there is none.

        It is built per engine rather than kept alive, exactly like
        ``_sweep_repository``: the cron ticks every fifteen minutes and a pool
        held across that gap buys nothing. When the DSN is absent the adapter is
        still constructed — with the app engine it can never write, which is
        precisely why ``_event_log_enabled`` has already returned ``False`` and
        the emitter never calls it.
        """
        import sqlalchemy as sa
        from sqlalchemy.ext.asyncio import create_async_engine

        from mobeats_kb.infrastructure.persistence.postgres.drive_sync_event_log_repository import (  # noqa: E501
            PostgresDriveSyncEventLogRepository,
        )
        from mobeats_kb.infrastructure.persistence.postgres.session import get_engine

        dsn = self._settings.drive_sync_database_url
        engine = create_async_engine(dsn, poolclass=sa.pool.NullPool) if dsn else get_engine()
        return PostgresDriveSyncEventLogRepository(engine)

    async def record_run(self, run: DriveSyncRun) -> None:
        """Write the summary row with the sweep role, in its own transaction."""
        if not self._event_log_enabled():
            return
        await self._event_log_repository().record_run(run)

    async def failure_streak(self, org_id: str, drive_id: str) -> CorpusRunHealth | None:
        """Read the streak with the sweep role; with the log off there is none to read.

        The sweep role holds ``SELECT`` on ``drive_sync_runs`` and its RLS policy
        has no ``TO`` clause, so the tenant GUC the repository sets is what
        scopes it -- measured by
        ``test_failure_streak_as_the_sweep_role_matches_the_api_reading``.
        """
        if not self._event_log_enabled():
            return None
        return await self._event_log_repository().corpus_failure_streak(
            org_id=org_id, drive_id=drive_id
        )

    @asynccontextmanager
    async def _sweep_repository(self) -> AsyncIterator[DriveSyncRepositoryPort]:
        """A repository on the SWEEP engine, alive for one statement.

        No GUC is set anywhere in here: visibility comes from the policies
        granted to ``mobeats_drive_sync`` and from nothing else. The very same
        statements through the app engine return zero rows — the power is in the
        role. The engine is built and disposed per call because the cron ticks
        every fifteen minutes and a pool kept open across that gap buys nothing.
        """
        import sqlalchemy as sa
        from sqlalchemy.ext.asyncio import create_async_engine

        from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
            PostgresDriveSyncRepository,
        )

        engine = create_async_engine(
            self._settings.drive_sync_database_url, poolclass=sa.pool.NullPool
        )
        try:
            yield PostgresDriveSyncRepository(engine)
        finally:
            await engine.dispose()

    async def list_corpora(self) -> list[tuple[str, str]]:
        """Cross-tenant read #1: which corpora already have a cursor."""
        async with self._sweep_repository() as repository:
            cursors = await repository.list_cursors()
        return [(cursor.org_id, cursor.drive_id) for cursor in cursors]

    async def list_pending_initial_syncs(self) -> list[tuple[str, str]]:
        """Cross-tenant read #2: which linked folders never finished listing.

        It CANNOT be derived from the cursors (C-1): the cursor of a corpus is
        created by ``run_initial_sync`` itself, so a folder that never got that
        far has none — and that is precisely the folder this rescues.
        """
        async with self._sweep_repository() as repository:
            return await repository.list_pending_initial_syncs()

    async def run_corpus(
        self, org_id: str, drive_id: str, *, corpora_in_tick: int = 1, run_id: str
    ) -> SyncRunResult:
        engine = self._use_case(org_id)
        self._last_engine = engine
        return await engine.run(org_id, drive_id, corpora_in_tick=corpora_in_tick, run_id=run_id)

    async def run_initial(
        self, org_id: str, collection_id: str, *, run_id: str
    ) -> InitialSyncResult:
        engine = self._use_case(org_id)
        self._last_engine = engine
        return await engine.run_initial_sync(org_id, collection_id, run_id=run_id)

    def events_emitted_so_far(self) -> int:
        """The counter of the engine built for the LAST run, or 0 if none was.

        The reference is kept ON PURPOSE even though `_use_case` deliberately
        builds a fresh engine per corpus (a shared repository would deadlock on
        the corpus lock): what is retained is the object that already ran, only
        to read a number off it after it raised. It is replaced on the next run,
        and `_open_run` resets the counter, so it can never report a previous
        run's total as this one's.
        """
        return self._last_engine.events_emitted if self._last_engine is not None else 0

    async def aclose(self) -> None:
        await self._drive.aclose()


def _build_runtime(ctx: dict[str, Any]) -> DriveSyncRuntime:
    return _ProductionRuntime(ctx)


async def _record(runtime: DriveSyncRuntime, run: DriveSyncRun) -> None:
    """Write one summary row, and let a failure of the SUMMARY stay a summary.

    THE ONE PLACE IN THIS CHANGE WITH A `try/except`, and the asymmetry is the
    point. D9 forbids swallowing the failure of a FILE event because that event
    is the evidence of a transition, and losing it silently is the forgetting
    the whole capability exists to remove. This row is not evidence of anything:
    it summarises a run whose events are already durable. Letting it abort the
    tick would mean a counter can undo work that already succeeded.

    The timestamps come from THIS process for both ends of the run, not from the
    server. The adapter prefers the server clock for ``started_at`` and that
    preference is right for a row written at the start; this one is written at
    the END, so a server ``now()`` would report a run that started when it
    finished. One process clock for both ends is internally consistent, and the
    authoritative chronology of the log remains ``occurred_at`` (D11).
    """
    try:
        await runtime.record_run(run)
    except Exception:
        logger.exception(
            "drive_sync: no se pudo escribir el resumen de la corrida run_id=%s; "
            "los eventos de esa corrida ya estan persistidos y se consultan por run_id",
            run.run_id,
        )


async def _read_health(
    runtime: DriveSyncRuntime, org_id: str, drive_id: str
) -> CorpusRunHealth | None:
    """The drive's run health, or ``None`` when it cannot be read or there is none.

    The ONE read both alerts use, so they share its failure mode: a read that
    raises is logged with its traceback and never aborts the tick. With the
    event log off the runtime answers ``None`` without building a repository.
    """
    try:
        return await runtime.failure_streak(org_id, drive_id)
    except Exception:
        logger.exception(
            "drive_sync_failure_streak_unreadable: no se pudo leer la salud de las "
            "corridas de corpus; el tick sigue. org_id=%s drive_id=%s",
            org_id,
            drive_id,
        )
        return None


async def _alert_on_held_cursor(runtime: DriveSyncRuntime, org_id: str, drive_id: str) -> None:
    """After an OK corpus run: log ERROR once the cursor is held for too many runs.

    Correction RESILIENCE-001. A cursor held indefinitely (an attribution that
    keeps failing on a tracked file, a persistent ``DriveUnavailable`` on an
    untracked one) records ``ok`` runs forever, so the failure streak never
    fires. ``CURSOR_HELD_ALERT_RUNS`` is the SAME constant the API turns into
    ``run_health[].held_alerting``. Called only after `_record` wrote the ok
    row, so the count includes this run; at most one line per ok run.
    """
    health = await _read_health(runtime, org_id, drive_id)
    if health is None or health.held_runs < CURSOR_HELD_ALERT_RUNS:
        return
    logger.error(
        "drive_sync_cursor_held_too_long: held_runs=%d since=%s org_id=%s drive_id=%s",
        health.held_runs,
        health.cursor_held_since,
        org_id,
        drive_id,
    )


async def _alert_on_failure_streak(runtime: DriveSyncRuntime, org_id: str, drive_id: str) -> None:
    """After a FAILED corpus run: log ERROR once the streak reaches the shared threshold.

    Spec `drive-sync` §la-corrida-de-corpus-avisa-desde-la-segunda-falla-seguida.
    The threshold is `CONSECUTIVE_FAILURES_ALERT_THRESHOLD`, the SAME constant
    the API turns into `run_health[].alerting` (design D8). The ERROR line is
    the operator's hook: there is no external alert channel (declared
    divergence with PRD §7.3).

    Called only after `_record` wrote the failed row, so the streak includes
    this run. Like `_record`, it never aborts the tick: a failed read is logged
    with its traceback and the sweep goes on.
    """
    health = await _read_health(runtime, org_id, drive_id)
    if health is None or health.consecutive_failures < CONSECUTIVE_FAILURES_ALERT_THRESHOLD:
        return
    logger.error(
        "drive_sync_consecutive_failures: org_id=%s drive_id=%s consecutive_failures=%d "
        "failing_since=%s last_error_code=%s",
        org_id,
        drive_id,
        health.consecutive_failures,
        health.failing_since,
        health.last_error_code,
    )


async def run_drive_sync(
    ctx: dict[str, Any],
    *,
    runtime_factory: Callable[[dict[str, Any]], DriveSyncRuntime] = _build_runtime,
) -> dict[str, Any]:
    """One cron tick: sweep the cursors, then drain and dispatch each corpus.

    ONE CORPUS CANNOT TAKE THE TICK DOWN WITH IT. Both failure modes are caught
    per corpus and both are caught for different reasons:

    * ``CorpusLockUnavailable`` is not a failure at all. Another run is draining
      that corpus, and the spec says the cron exits instead of waiting; the next
      tick is the retry. Aborting the sweep here would let one busy corpus
      starve every other tenant on the same tick.
    * anything else IS a failure, and it is logged and counted. Letting it
      escape would skip every corpus after it and hand arq a failed cron.

    The cursor of a failed corpus does not move — ``_drain`` advances it only
    after the whole page loop returns, so an exception leaves it exactly where
    it was and the next run sees the same changes again.

    Returns a small summary, like the janitor's, so ``logs:worker-dev`` is
    readable without correlating log lines.
    """
    settings = get_settings()
    if not settings.drive_sync_enabled:
        # POLICY. Nothing is built: no httpx client, no WIF token, no Redis
        # call. "Makes no Drive call" is structural rather than a count of zero.
        logger.info("drive_sync: skipped — DRIVE_SYNC_ENABLED is off")
        return {"status": "disabled", "drained": 0, "dispatched": 0, "skipped": 0, "failed": 0}
    if not settings.drive_sync_database_url:
        # CAPACITY. The role ships NOLOGIN, so an unwired environment is the
        # expected state and not a cron that fails every fifteen minutes.
        logger.info("drive_sync: skipped — DRIVE_SYNC_DATABASE_URL is not configured")
        return {"status": "unconfigured", "drained": 0, "dispatched": 0, "skipped": 0, "failed": 0}

    runtime = runtime_factory(ctx)
    drained = dispatched = skipped = failed = 0
    rescued = listed = emitted = initial_emitted = 0
    per_corpus: list[dict[str, Any]] = []
    # BOUND BEFORE THE `try`, AND THE BINDING IS LOAD-BEARING (SFV-002). The
    # `return` below reads `len(corpora)`, so a `list_corpora()` that raises
    # after the `except` was added would leave this name unbound and turn a
    # degraded tick into an `UnboundLocalError` — a different failure wearing
    # the same clothes.
    corpora: list[tuple[str, str]] = []
    try:
        # THE RESCUE RUNS FIRST, AND THE ORDER IS THE REQUIREMENT (review C-1).
        #
        # Three code paths promise "la carpeta queda pendiente y el cron la
        # recoge" — the deferred-lock branch of the initial sync, the
        # failed-enqueue handler of the PUT, and the flag-off rollout — and
        # nothing here delivered it: the sweep only ever did `list_corpora()` +
        # `run_corpus()`, and no query anywhere selected collections by
        # `drive_sync_state`.
        #
        # It cannot hang off the cursors, because the cursor of a corpus is
        # created BY the initial sync: the folder that needs rescuing is exactly
        # the one with no cursor. And it runs BEFORE the corpus sweep because
        # `run_initial_sync` creates that cursor, so a folder rescued now is
        # already drained and dispatched in this same tick instead of waiting
        # fifteen more minutes.
        #
        # The dispatch ceiling is untouched by this: `run_initial_sync` only
        # writes `pending` rows (D23) and the dispatcher every file goes through
        # is the same one, with the same D16 budget.
        #
        # SFV-002: THE TWO STARTUP QUERIES DEGRADE SEPARATELY, AND THEREFORE
        # EACH CARRIES ITS OWN `except`. They used to sit inside a `try` that
        # had only a `finally`, so either of them raising aborted the WHOLE
        # tick: no rescue, no sweep, not a single corpus run. The obvious case
        # is code deployed before `alembic upgrade head`. A single `except`
        # around both would not close it either — it would stop the sweep for a
        # failure that has nothing to do with it, which is the same defect one
        # size smaller.
        try:
            pending_initial = await runtime.list_pending_initial_syncs()
        except Exception:
            failed += 1
            pending_initial = []
            logger.exception(
                "drive_sync: no se pudo listar las carpetas pendientes de sync inicial; "
                "el rescate se saltea y el barrido de corpus sigue igual"
            )
        for org_id, collection_id in pending_initial:
            initial_run_id = str(uuid.uuid4())
            started_at = datetime.now(UTC)
            try:
                initial = await runtime.run_initial(org_id, collection_id, run_id=initial_run_id)
            except asyncio.CancelledError:
                # ABOVE the generic branch and its own, because
                # `CancelledError` inherits from `BaseException` and
                # `except Exception` cannot see it wherever it sits. The trigger
                # is real: the rescue runs inside `cron(..., timeout=600)`.
                #
                # Same mould as `infrastructure/workers/ingest.py`, whose
                # dedicated branch exists because a job cancelled after 8 h 29 m
                # left a Source `queued` forever.
                #
                # The row is BEST-EFFORT and the exception PROPAGATES: swallowing
                # it would turn a cancelled tick into a successful one, and both
                # arq's and asyncio's cancellation accounting key off it. The
                # `suppress` is there so a failed cleanup never REPLACES the
                # `CancelledError` with a different exception.
                logger.error(
                    "drive_sync: initial sync CANCELLED for org_id=%s collection_id=%s; "
                    "el motor devolvio la carpeta a pendiente y el tick siguiente la reintenta",
                    org_id,
                    collection_id,
                )
                with contextlib.suppress(Exception, asyncio.CancelledError):
                    await _record(
                        runtime,
                        DriveSyncRun(
                            org_id=org_id,
                            run_id=initial_run_id,
                            kind="initial",
                            collection_id=collection_id,
                            started_at=started_at,
                            finished_at=datetime.now(UTC),
                            outcome="failed",
                            error_code="CancelledError",
                            events_emitted=runtime.events_emitted_so_far(),
                        ),
                    )
                raise
            except Exception as exc:
                failed += 1
                await _record(
                    runtime,
                    DriveSyncRun(
                        org_id=org_id,
                        run_id=initial_run_id,
                        kind="initial",
                        collection_id=collection_id,
                        started_at=started_at,
                        finished_at=datetime.now(UTC),
                        outcome="failed",
                        error_code=type(exc).__name__,
                        events_emitted=runtime.events_emitted_so_far(),
                    ),
                )
                # El texto DICE lo que pasa, no lo que uno quisiera. Cuando
                # este mensaje afirmaba "la carpeta sigue pendiente" era FALSO
                # para el camino que mas lo dispara —una excepcion durante el
                # listado dejaba la carpeta en `listando`, invisible para el
                # rescate—, o sea una linea de log que juraba que el caso
                # estaba contemplado. El motor ahora restituye `pendiente` al
                # fallar el listado, y por eso el mensaje puede afirmarlo: son
                # UNA sola promesa, y si alguna vez se separan, este comentario
                # es donde se nota.
                logger.exception(
                    "drive_sync: initial sync FAILED for org_id=%s collection_id=%s; "
                    "el motor devolvio la carpeta a pendiente y el tick siguiente la reintenta",
                    org_id,
                    collection_id,
                )
                continue
            rescued += 1
            listed += initial.listed
            initial_emitted += initial.events_emitted
            await _record(
                runtime,
                DriveSyncRun(
                    org_id=org_id,
                    run_id=initial_run_id,
                    kind="initial",
                    collection_id=collection_id,
                    started_at=started_at,
                    finished_at=datetime.now(UTC),
                    outcome="deferred" if initial.deferred else "ok",
                    listed=initial.listed,
                    events_emitted=initial.events_emitted,
                ),
            )
            if initial.deferred:
                logger.info(
                    "drive_sync: initial sync deferred, el lock del corpus siguio tomado. "
                    "collection_id=%s",
                    collection_id,
                )

        try:
            corpora = await runtime.list_corpora()
        except Exception:
            failed += 1
            logger.exception(
                "drive_sync: no se pudo listar los corpus con cursor; el barrido se "
                "saltea y el tick termina reportando el fallo en vez de propagarlo"
            )
        # The dispatch ceiling is read off the SHARED default queue, so the
        # engine cannot know how many ways it has to be split. This is the one
        # place that does (C-8).
        corpora_in_tick = max(1, len(corpora))
        for org_id, drive_id in corpora:
            corpus_run_id = str(uuid.uuid4())
            started_at = datetime.now(UTC)
            try:
                result = await runtime.run_corpus(
                    org_id, drive_id, corpora_in_tick=corpora_in_tick, run_id=corpus_run_id
                )
            except CorpusLockUnavailable:
                skipped += 1
                logger.info(
                    "drive_sync: corpus skipped, another run holds its lock — "
                    "org_id=%s drive_id=%s",
                    org_id,
                    drive_id,
                )
                # `skipped_locked` and NOT `failed`: the cursor IS the mutex
                # (D21), so another run holding it is the system behaving. A row
                # that called this a failure would make a healthy tick look sick.
                await _record(
                    runtime,
                    DriveSyncRun(
                        org_id=org_id,
                        run_id=corpus_run_id,
                        kind="corpus",
                        drive_id=drive_id,
                        started_at=started_at,
                        finished_at=datetime.now(UTC),
                        outcome="skipped_locked",
                    ),
                )
                continue
            except asyncio.CancelledError:
                # ABOVE the generic branch and its own, because
                # `CancelledError` inherits from `BaseException` and
                # `except Exception` cannot see it wherever it sits. The trigger
                # is real: the whole tick runs inside `cron(..., timeout=600)`.
                #
                # Same mould as `infrastructure/workers/ingest.py`, whose
                # dedicated branch exists because a job cancelled after 8 h 29 m
                # left a Source `queued` forever.
                #
                # The row is BEST-EFFORT and the exception PROPAGATES: swallowing
                # it would turn a cancelled tick into a successful one, and both
                # arq's and asyncio's cancellation accounting key off it. The
                # `suppress` is there so a failed cleanup never REPLACES the
                # `CancelledError` with a different exception.
                logger.error(
                    "drive_sync: run CANCELLED for org_id=%s drive_id=%s; el cursor no "
                    "avanzo y el tick siguiente ve los mismos cambios",
                    org_id,
                    drive_id,
                )
                with contextlib.suppress(Exception, asyncio.CancelledError):
                    await _record(
                        runtime,
                        DriveSyncRun(
                            org_id=org_id,
                            run_id=corpus_run_id,
                            kind="corpus",
                            drive_id=drive_id,
                            started_at=started_at,
                            finished_at=datetime.now(UTC),
                            outcome="failed",
                            error_code="CancelledError",
                            events_emitted=runtime.events_emitted_so_far(),
                        ),
                    )
                raise
            except Exception as exc:
                failed += 1
                logger.exception(
                    "drive_sync: run FAILED for org_id=%s drive_id=%s; the cursor did not "
                    "advance and the next tick sees the same changes",
                    org_id,
                    drive_id,
                )
                # `drained` AND `dispatched` OF A FAILED RUN ARE ZERO, AND THAT
                # IS A DECLARED SEMANTIC RATHER THAN A MEASUREMENT: the engine
                # raised before returning them, so this layer does not have
                # them. What the row does assert is that the run happened and
                # how it ended — and since the `run_id` was minted HERE, the
                # events it did emit are one query away.
                #
                # `events_emitted` IS NO LONGER IN THAT GROUP, and the
                # difference is not cosmetic. It used to be zero for the same
                # reason, and that zero was a FALSE value persisted into an
                # append-only table with no purge: D3 reopens the unlimited
                # retention on "a single run with `events_emitted` > 50,000",
                # and the reachable, most expensive way to produce that burst is
                # a large initial listing that blows up halfway, AFTER emitting
                # one event per file. The trigger could not fire on the very
                # case it exists for. The counter lives in the ENGINE, so it
                # survives the engine raising.
                await _record(
                    runtime,
                    DriveSyncRun(
                        org_id=org_id,
                        run_id=corpus_run_id,
                        kind="corpus",
                        drive_id=drive_id,
                        started_at=started_at,
                        finished_at=datetime.now(UTC),
                        outcome="failed",
                        error_code=type(exc).__name__,
                        events_emitted=runtime.events_emitted_so_far(),
                    ),
                )
                # ONLY HERE, after the failed row is written: never after an ok
                # run, a held lock or a cancellation (spec, drive-sync). An ok
                # run reads the same health for the HELD cursor instead.
                await _alert_on_failure_streak(runtime, org_id, drive_id)
                continue
            drained += result.drained
            dispatched += result.dispatched
            emitted += result.events_emitted
            await _record(
                runtime,
                DriveSyncRun(
                    org_id=org_id,
                    run_id=corpus_run_id,
                    kind="corpus",
                    drive_id=drive_id,
                    started_at=started_at,
                    finished_at=datetime.now(UTC),
                    outcome="ok",
                    drained=result.drained,
                    dispatched=result.dispatched,
                    # The changes this run ISOLATED (change_isolated). Only an
                    # ok row has them: a failed one records 0, declared, like
                    # `drained`.
                    skipped=result.isolated,
                    events_emitted=result.events_emitted,
                ),
            )
            # After the ok row, so the held count includes this run. The failure
            # streak is still never logged here: an ok run ends it.
            await _alert_on_held_cursor(runtime, org_id, drive_id)
            per_corpus.append(
                {
                    "org_id": org_id,
                    "drive_id": drive_id,
                    "drained": result.drained,
                    "dispatched": result.dispatched,
                    # POR CORPUS por el mismo motivo que los dos de arriba
                    # (C-8): un corpus que emite la rafaga entera y el resto
                    # nada da EXACTAMENTE el mismo total que un tick parejo.
                    "events_emitted": result.events_emitted,
                    "isolated": result.isolated,
                }
            )
    finally:
        await runtime.aclose()

    return {
        "status": "failed" if failed else "ok",
        "corpora": len(corpora),
        "drained": drained,
        "dispatched": dispatched,
        "skipped": skipped,
        "failed": failed,
        # The rescue, counted apart from the sweep (C-1): a tick that rescued a
        # folder and a tick that had nothing to rescue must not look alike, or
        # the backstop is unobservable again.
        "initial_rescued": rescued,
        "initial_listed": listed,
        # LA SEÑAL DE D3, Y SU UNICO CONSUMIDOR. Un barrido de
        # `drive_sync_runs` devolvia solo la migracion, el adaptador que
        # escribe, el docstring del puerto, tests y documentos: ni un endpoint,
        # ni una consulta, ni un lector. Una columna que nadie lee no puede
        # sostener la decision de retencion que se apoya en ella, y el resumen
        # del cron es lo unico que llega al log del worker sin abrir una
        # consulta.
        "events_emitted": emitted,
        # El rescate va POR SEPARADO, mismo motivo que `initial_listed` (C-1):
        # el listado inicial emite UN evento por archivo, asi que es el mayor
        # emisor que hay, y sumarlo al barrido esconderia exactamente la rafaga
        # que D3 quiere ver.
        "initial_events_emitted": initial_emitted,
        # PER CORPUS, not only the totals (C-8). One corpus taking the whole
        # budget and the rest taking nothing produces exactly the same totals as
        # a fair tick, so aggregated counters cannot tell starvation from health.
        "per_corpus": per_corpus,
    }


async def initial_sync(
    ctx: dict[str, Any],
    *,
    org_id: str,
    project_ids: list[str],
    collection_id: str,
    runtime_factory: Callable[[dict[str, Any]], DriveSyncRuntime] = _build_runtime,
) -> dict[str, Any]:
    """List a freshly linked folder. THE NAME OF THIS FUNCTION IS A CONTRACT.

    ``areas.py`` enqueues ``initial_sync`` by string when a link is saved
    (``_INITIAL_SYNC_TASK``), and arq resolves job functions by name. A rename
    on either side does not raise anywhere: the job is accepted, stored, and
    never executed.

    It is an ENTRY POINT and not a second engine. ``run_initial_sync`` already
    implements the token-before-listing order (D23) and the bounded retry
    against the corpus lock (D24); re-listing anything here would be a second
    implementation of the initial sync, free to drift from the tested one.

    ``project_ids`` is part of the tenant-context payload every job carries
    (design §4.3). The engine scopes by ``org_id`` plus the collection's own
    row, so nothing here reads it — it is accepted rather than dropped so the
    job signature keeps matching what the producer sends.
    """
    settings = get_settings()
    if not settings.drive_sync_enabled:
        # A job already in the queue when the lever was pulled must not run. A
        # lever that only stops NEW work leaves the backlog running against the
        # engine it just turned off.
        logger.info(
            "initial_sync: skipped — DRIVE_SYNC_ENABLED is off. collection_id=%s", collection_id
        )
        return {"status": "disabled", "listed": 0, "deferred": False}

    runtime = runtime_factory(ctx)
    run_id = str(uuid.uuid4())
    started_at = datetime.now(UTC)
    try:
        result = await runtime.run_initial(org_id, collection_id, run_id=run_id)
    except asyncio.CancelledError:
        # Same reasoning as the two branches of `run_drive_sync`, and the most
        # likely of the three to fire: this job carries `job_timeout = 1800`.
        # `CancelledError` inherits from `BaseException`, so the generic branch
        # below never sees it and the run used to vanish without a row.
        logger.error(
            "initial_sync CANCELLED by job_timeout: org_id=%s collection_id=%s",
            org_id,
            collection_id,
        )
        with contextlib.suppress(Exception, asyncio.CancelledError):
            await _record(
                runtime,
                DriveSyncRun(
                    org_id=org_id,
                    run_id=run_id,
                    kind="initial",
                    collection_id=collection_id,
                    started_at=started_at,
                    finished_at=datetime.now(UTC),
                    outcome="failed",
                    error_code="CancelledError",
                    events_emitted=runtime.events_emitted_so_far(),
                ),
            )
        raise
    except Exception as exc:
        await _record(
            runtime,
            DriveSyncRun(
                org_id=org_id,
                run_id=run_id,
                kind="initial",
                collection_id=collection_id,
                started_at=started_at,
                finished_at=datetime.now(UTC),
                outcome="failed",
                error_code=type(exc).__name__,
                events_emitted=runtime.events_emitted_so_far(),
            ),
        )
        raise
    finally:
        await runtime.aclose()

    await _record(
        runtime,
        DriveSyncRun(
            org_id=org_id,
            run_id=run_id,
            kind="initial",
            collection_id=collection_id,
            started_at=started_at,
            finished_at=datetime.now(UTC),
            outcome="deferred" if result.deferred else "ok",
            listed=result.listed,
            events_emitted=result.events_emitted,
        ),
    )

    if result.deferred:
        # NOT an error: the corpus lock stayed held for the whole retry budget,
        # the folder is left `pendiente` and the cron picks it up. The worst
        # case is one tick of delay (D24).
        logger.info(
            "initial_sync: deferred to the cron, the corpus lock stayed held. collection_id=%s",
            collection_id,
        )
    return {"status": "ok", "listed": result.listed, "deferred": result.deferred}
