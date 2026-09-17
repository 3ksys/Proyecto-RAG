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

import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any, Protocol

from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.use_cases.sync_drive_corpus import (
    InitialSyncResult,
    SyncDriveCorpusUseCase,
)
from mobeats_kb.ports.drive_sync_repository_port import CorpusLockUnavailable

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from mobeats_kb.application.use_cases.sync_drive_corpus import SyncRunResult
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
    rescued = listed = 0
    per_corpus: list[dict[str, Any]] = []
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
        for org_id, collection_id in await runtime.list_pending_initial_syncs():
            try:
                initial = await runtime.run_initial(org_id, collection_id)
            except Exception:
                failed += 1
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
            if initial.deferred:
                logger.info(
                    "drive_sync: initial sync deferred, el lock del corpus siguio tomado. "
                    "collection_id=%s",
                    collection_id,
                )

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
        # The rescue, counted apart from the sweep (C-1): a tick that rescued a
        # folder and a tick that had nothing to rescue must not look alike, or
        # the backstop is unobservable again.
        "initial_rescued": rescued,
        "initial_listed": listed,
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
