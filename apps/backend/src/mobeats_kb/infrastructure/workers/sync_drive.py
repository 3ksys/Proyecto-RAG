"""The two entry points that make the Drive sync engine actually run.

WHY THIS MODULE EXISTS
----------------------
Until it did, ``SyncDriveCorpusUseCase`` had no production consumer at all: the
engine, its repository, its writer and its adapters were reachable only from
tests, and ``areas.py`` enqueued a job named ``initial_sync`` that no worker
knew about. arq does not warn about that — an unknown function name is accepted,
stored and never run — so the whole feature was inert with every test green.
This module is the composition root that closes both holes:

* :func:`run_drive_sync` — the cron. Sweeps the cursors of every corpus and runs
  one tenant-scoped pass over each.
* :func:`initial_sync` — the job ``areas.py`` enqueues when a folder is linked.
  Registered under EXACTLY that name; the unit test compares both sides against
  the same symbol so a rename cannot silently unplug it.

THE TWO-ROLE DANCE (tasks §0.8)
-------------------------------
``mobeats_drive_sync`` NEVER writes. Its single narrow policy (D20) lets it read
``drive_sync_cursor`` across tenants, which is the only cross-tenant question
the cron has: *which corpora have work?* Everything after that answer — the
feed, the state machine, ``sources``, the chunks — runs through the APPLICATION
role with ``app.current_org_id`` set for that org and that transaction only.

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

import logging
from typing import TYPE_CHECKING, Any, Protocol

from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.use_cases.sync_drive_corpus import (
    InitialSyncResult,
    SyncDriveCorpusUseCase,
)
from mobeats_kb.ports.drive_sync_repository_port import CorpusLockUnavailable

if TYPE_CHECKING:
    from collections.abc import Callable

    from mobeats_kb.application.use_cases.sync_drive_corpus import SyncRunResult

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

    async def run_corpus(
        self, org_id: str, drive_id: str, *, corpora_in_tick: int = 1
    ) -> SyncRunResult:
        """One drain+dispatch pass over one corpus, tenant-scoped.

        ``corpora_in_tick`` travels from the sweep into the engine because the
        dispatch ceiling is read off the SHARED default queue and the engine
        only ever sees one corpus (C-8).
        """
        ...

    async def run_initial(self, org_id: str, collection_id: str) -> InitialSyncResult:
        """The initial listing of one freshly linked folder, tenant-scoped."""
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

    async def list_corpora(self) -> list[tuple[str, str]]:
        """The ONE cross-tenant read, in its own short-lived engine.

        No GUC is set: visibility comes from the policy granted to
        ``mobeats_drive_sync`` and from nothing else. The very same statement
        through the app engine returns zero rows — the power is in the role.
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
            cursors = await PostgresDriveSyncRepository(engine).list_cursors()
        finally:
            await engine.dispose()
        return [(cursor.org_id, cursor.drive_id) for cursor in cursors]

    async def run_corpus(
        self, org_id: str, drive_id: str, *, corpora_in_tick: int = 1
    ) -> SyncRunResult:
        return await self._use_case(org_id).run(org_id, drive_id, corpora_in_tick=corpora_in_tick)

    async def run_initial(self, org_id: str, collection_id: str) -> InitialSyncResult:
        return await self._use_case(org_id).run_initial_sync(org_id, collection_id)

    async def aclose(self) -> None:
        await self._drive.aclose()


def _build_runtime(ctx: dict[str, Any]) -> DriveSyncRuntime:
    return _ProductionRuntime(ctx)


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
    per_corpus: list[dict[str, Any]] = []
    try:
        corpora = await runtime.list_corpora()
        # The dispatch ceiling is read off the SHARED default queue, so the
        # engine cannot know how many ways it has to be split. This is the one
        # place that does (C-8).
        corpora_in_tick = max(1, len(corpora))
        for org_id, drive_id in corpora:
            try:
                result = await runtime.run_corpus(org_id, drive_id, corpora_in_tick=corpora_in_tick)
            except CorpusLockUnavailable:
                skipped += 1
                logger.info(
                    "drive_sync: corpus skipped, another run holds its lock — "
                    "org_id=%s drive_id=%s",
                    org_id,
                    drive_id,
                )
                continue
            except Exception:
                failed += 1
                logger.exception(
                    "drive_sync: run FAILED for org_id=%s drive_id=%s; the cursor did not "
                    "advance and the next tick sees the same changes",
                    org_id,
                    drive_id,
                )
                continue
            drained += result.drained
            dispatched += result.dispatched
            per_corpus.append(
                {
                    "org_id": org_id,
                    "drive_id": drive_id,
                    "drained": result.drained,
                    "dispatched": result.dispatched,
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
    try:
        result = await runtime.run_initial(org_id, collection_id)
    finally:
        await runtime.aclose()

    if result.deferred:
        # NOT an error: the corpus lock stayed held for the whole retry budget,
        # the folder is left `pendiente` and the cron picks it up. The worst
        # case is one tick of delay (D24).
        logger.info(
            "initial_sync: deferred to the cron, the corpus lock stayed held. collection_id=%s",
            collection_id,
        )
    return {"status": "ok", "listed": result.listed, "deferred": result.deferred}
