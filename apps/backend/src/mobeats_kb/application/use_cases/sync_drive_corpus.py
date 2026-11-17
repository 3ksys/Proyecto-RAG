"""SyncDriveCorpusUseCase — the Drive sync engine (D15/D16/D23).

TWO DECOUPLED STAGES, AND THE REASON THEY ARE DECOUPLED
-------------------------------------------------------
1. **Drain** reads the change feed, writes INTENTION (``drive_file_state`` rows
   in ``pending``) and advances the cursor.
2. **Dispatch** takes at most N of those pending rows, materializes the bytes
   into S3 under the canonical raw key and enqueues the ordinary
   ``ingest_source`` job.

A single pass that enqueued everything the page brought would leave only two
options, both bad: cap the batch and lose cursor progress, or enqueue without a
ceiling and walk straight into R5 — with ``max_jobs = 1`` the row at position
*k* waits for the *k-1* before it, and past the janitor's staleness window a
perfectly healthy source gets reconciled as orphaned.

THE ENGINE NEVER TOUCHES THE INGEST PIPELINE (D14)
---------------------------------------------------
It writes the raw object under ``build_raw_storage_key`` — byte-identical to
what the manual upload endpoint writes — and enqueues the SAME job name with
the SAME payload shape. ``infrastructure/workers/ingest.py`` and
``IngestDocumentUseCase`` are unchanged, so both delete-fences, the ADR-021
reingestion and the ``storage_key`` contract keep holding by construction
rather than by review.

THE TWO DECISIONS WITH A SECURITY EDGE
---------------------------------------
``_on_removed_signal`` disambiguates the feed's ambiguous ``removed=True`` into
gone / access lost / indeterminate (D10), and ``_route_tracked_file`` suspends a
document whose attributed collection moved (D9). Both VERDICTS are
pure functions in ``application/services/drive_file_transitions.py``; what lives
here is only the I/O around them. The asymmetry that shapes both: cutting
content that merely became unreadable destroys a corpus over a permission
change (R1), and reclassifying a document automatically moves its audience
without anybody deciding it (M2, out of scope).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import random
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from mobeats_kb.application.services.drive_file_transitions import (
    LIVE_STATES,
    REMOVED_STATE,
    classify_removed_signal,
    hash_to_carry,
    should_lift,
    should_suspend,
)
from mobeats_kb.application.services.drive_sync_events import (
    EVENT_SEVERITY,
    ISOLATION_DIAGNOSTICS,
    REMOVAL_DIAGNOSTICS,
    TRASHED_DIAGNOSTIC,
)
from mobeats_kb.application.services.source_naming import suggest_available_name
from mobeats_kb.application.services.upload_policy import (
    build_raw_storage_key,
    sanitize_filename,
)
from mobeats_kb.ports.drive_port import (
    DriveCredentialError,
    DriveError,
    DriveExportTooLarge,
    DriveUnavailable,
)
from mobeats_kb.ports.drive_sync_event_log_port import DriveSyncEvent
from mobeats_kb.ports.drive_sync_repository_port import (
    CorpusLockUnavailable,
    DriveFileState,
    DriveFolderMapping,
)
from mobeats_kb.ports.search_port import DEFAULT_INDEX

if TYPE_CHECKING:
    from mobeats_kb.ports.drive_port import DriveChange, DriveFile, DrivePort
    from mobeats_kb.ports.drive_source_writer_port import DriveSourceWriterPort
    from mobeats_kb.ports.drive_sync_event_log_port import DriveSyncEventLogPort
    from mobeats_kb.ports.drive_sync_repository_port import DriveSyncRepositoryPort
    from mobeats_kb.ports.queue_port import QueuePort
    from mobeats_kb.ports.search_port import SearchPort
    from mobeats_kb.ports.storage_port import StoragePort

logger = logging.getLogger(__name__)

#: The MIME a Drive folder reports. A folder in the feed is a MAP event, never
#: content: it can invalidate cached attribution, but it is never ingested.
FOLDER_MIME = "application/vnd.google-apps.folder"

#: Sentinel prefix for a diagnostic written when Drive refused to hand over a
#: file's CONTENT. Its consumer is ``failure_code`` in
#: ``application/services/failure_codes.py``, which maps it to the closed-set code
#: ``drive_fetch_failed``; that code's user-facing copy lives in
#: ``FAILURE_REASON_COPY`` (``components/molecules/SourceList.tsx``). NOTHING
#: enforces that three-way pairing automatically — the raw text after the
#: prefix never crosses into a response, so a missing copy entry degrades
#: silently to the generic fallback.
DRIVE_FETCH_FAILURE_PREFIX = "drive_fetch_failed: "

#: Sentinel prefix for a file the engine REFUSED to materialize because it
#: exceeds the ingestion ceiling. Its own code rather than
#: ``drive_fetch_failed``: that copy tells the user to upload the file by hand,
#: and the manual path enforces the SAME cap, so the advice could not work — the
#: defect RELI-001 already closed once for ``storage_failed``. Consumer:
#: ``failure_code`` in ``application/services/failure_codes.py``, paired by hand with
#: ``FAILURE_REASON_COPY`` in ``components/molecules/SourceList.tsx``.
DRIVE_TOO_LARGE_FAILURE_PREFIX = "drive_too_large: "

#: The job every source of this product is ingested by — manual upload included.
INGEST_TASK = "ingest_source"

_SOURCE_TYPE = "google_drive"

#: Prefix every Google-native (non-binary) MIME shares.
_NATIVE_MIME_PREFIX = "application/vnd.google-apps."

#: D18 — natives are exported to MIMEs the pipeline ALREADY parses. Zero new
#: parsers. `text/markdown` would chunk better, but it is a newer export and the
#: whole route is without real evidence (R3), so the export with mileage and a
#: proven parser wins. Markdown stays an optimization, not an opening bet.
NATIVE_EXPORT_MIMES: dict[str, str] = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ),
    "application/vnd.google-apps.presentation": "application/pdf",
}

#: Extension per export MIME, so an exported native stops being extensionless.
_EXPORT_EXTENSIONS: dict[str, str] = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/pdf": ".pdf",
}


class UnsupportedNativeMime(Exception):
    """A Google-native type with no export in D18's map.

    Its own type and not a ``None`` return: the caller has to DECIDE something
    (create the source failed), and a ``None`` mixed with "no content" would be
    the kind of ambiguity the Drive error taxonomy exists to avoid.
    """

    def __init__(self, mime_type: str) -> None:
        super().__init__(f"Google-native MIME without a registered export: {mime_type}")
        self.mime_type = mime_type


class ContentTooLarge(Exception):
    """The file exceeds the ingestion ceiling for its destination format.

    NOT a ``DriveError``: Drive answered perfectly well, WE are the ones
    refusing. Routing it through the Drive error taxonomy would let it reach
    ``classify_removed_signal``, whose default is UNDETERMINED — and undetermined
    means "leave the row pending and ask again", which is precisely the loop this
    ceiling exists to break.
    """

    def __init__(self, *, size: int, limit: int, content_type: str) -> None:
        super().__init__(
            f"{size} bytes exceed the {limit}-byte ingestion ceiling for {content_type}"
        )
        self.size = size
        self.limit = limit
        self.content_type = content_type


#: Base of D24's exponential backoff. Over 5 attempts the accumulated wait is
#: around 31 s, which covers the BOUNDED lock of D21 (one `changes.list` call
#: plus upserts) with room to spare.
_BACKOFF_BASE_SECONDS = 2.0

#: Jitter, so the folder's two triggers — the PUT and the cron — do not retry in
#: phase against the same lock.
_BACKOFF_JITTER = 0.25


def _backoff_seconds(attempt: int) -> float:
    """Wait before retry ``attempt`` (0-based), jittered.

    ``random`` and not ``secrets``: this schedules a retry, it does not protect
    anything. An attacker who could predict the jitter of a background sync
    would learn when a job retries, which is not a secret — and ``secrets`` here
    would only make the non-cryptographic intent harder to read.
    """
    jitter = 1.0 + random.random() * _BACKOFF_JITTER  # noqa: S311 - scheduling, not secrecy
    return _BACKOFF_BASE_SECONDS**attempt * jitter


def _is_file_change(change: DriveChange) -> bool:
    """Only a change of a FILE, with an id, can be drained.

    Both halves are needed. ``change_type`` is the port's contract: a
    ``"drive"`` change is about the shared drive and is skipped whatever id the
    adapter mapped. The blank-id half covers any entry without ``fileId``: its
    only destinations are ``get_file`` and ``_on_removed_signal``, and with an
    empty id neither can say anything about content.
    """
    return change.change_type == "file" and bool(change.file_id.strip())


@dataclass(frozen=True, slots=True)
class SyncRunResult:
    """What one run did, in the two units that matter separately (D15).

    ``run_id`` and ``events_emitted`` travel OUT of the engine because the
    summary row of the run (D1) is written by the caller, in its own
    transaction, after the run has finished. The id is the correlation every
    event of this tick carries, so the summary and the events it summarises can
    be joined; ``events_emitted`` is D3's volume signal — nobody has measured a
    real folder yet, and the first run measures itself.

    ``isolated`` is how many changes of THIS run were isolated
    (``change_isolated``): a Drive error on one file that no longer aborts the
    run. The caller writes it into the ``skipped`` column of an ``ok`` summary.
    """

    drained: int = 0
    dispatched: int = 0
    run_id: str = ""
    events_emitted: int = 0
    isolated: int = 0


@dataclass(frozen=True, slots=True)
class InitialSyncResult:
    """What the initial listing of ONE linked folder did.

    ``deferred`` is not a failure: it means the corpus lock stayed held for the
    whole retry budget, the folder was left ``pendiente``, and the cron is the
    backstop that picks it up. The worst case is one tick of delay, not a folder
    that never syncs (D24).
    """

    listed: int = 0
    deferred: bool = False
    run_id: str = ""
    events_emitted: int = 0


@dataclass(frozen=True, slots=True)
class _Attribution:
    """Which linked folder owns a file, and the path that gets stored."""

    collection_id: str
    relative_path: str


@dataclass(frozen=True, slots=True)
class _FolderInfo:
    name: str
    parent_folder_id: str | None


class SyncDriveCorpusUseCase:
    """Drain the change feed of one corpus and dispatch its pending files.

    Args:
        drive: read-only Drive port.
        repository: the sync state, built on the APPLICATION engine — every
            write here is tenant-scoped (tasks §0.8).
        source_writer: the only door into ``sources``, also application-role.
        queue: where ``ingest_source`` is enqueued, and where the in-flight
            depth is read from (D16).
        search: the index the cut has to purge. NOT optional, unlike the ingest
            pipeline's best-effort port: there, a failed index write degrades
            retrieval to semantic-only; HERE a missing purge leaves content
            answering BM25 queries after the document was supposed to leave
            retrieval. The two directions are not symmetric.
        storage: raw bucket.
        event_log: the Drive sync log (D9/D10). REQUIRED and not defaulted to a
            no-op, for the same reason ``max_bytes_for`` is required: a default
            here would be a silent forgetting path, and forgetting exactly when
            something goes wrong is the defect this log exists to remove. The
            availability lever is ``event_log_enabled``, which is a CONFIGURED
            decision somebody can read off an environment, not an omission at a
            call site nobody notices.
        event_log_enabled: ``DRIVE_SYNC_EVENT_LOG_ENABLED``. The ONLY rollback
            lever of the log, and deliberately not a ``try/except`` around the
            emitter (D9): "off means zero rows and the run still finishes" is
            testable, while an ``except`` can only be tested by injecting the
            failure the design argues cannot happen.
        raw_bucket: the bucket name the raw copy lands in.
        max_bytes_for: the ingestion ceiling for a destination content type.
            REQUIRED rather than defaulted, because a default here would be a
            second definition of the upload policy, free to drift from
            ``Settings`` without anything noticing. Production passes
            ``resolve_max_bytes`` bound to the live settings, which is the SAME
            function the HTTP upload path enforces — the point of the injection
            is that the two paths cannot disagree about how big is too big.
            It is a callable and not a number because ``api/schemas/formats``
            lives ABOVE this layer: importing it here would break the hexagonal
            contract that ``application`` never imports ``api``.
        max_in_flight: D16's ceiling. Default 20 is STILL UNMEASURED — task 4.6
            closed WITHOUT measuring it, because the quantity needed is the p95
            of the whole per-document chain (real Drive fetch, parse, chunk and
            EMBED) and no representative corpus was available. See the comment
            on ``drive_sync_max_in_flight`` in ``api/settings.py``. The invariant
            it has to satisfy is pinned by
            ``test_drive_sync_in_flight_ceiling_stays_below_the_janitor_staleness_window``,
            against an ASSUMED p95.
        max_ancestor_hops: depth bound of the ancestor walk, so a cycle or a
            pathological hierarchy cannot hang a run.
        lock_retries: how many times the initial sync retries against a held
            corpus lock before leaving the folder ``pendiente`` for the cron.
        sleep: injected so the retry POLICY can be tested without a clock.
        new_source_id: injected so a test can pin the id the engine mints.
    """

    def __init__(
        self,
        *,
        drive: DrivePort,
        repository: DriveSyncRepositoryPort,
        source_writer: DriveSourceWriterPort,
        queue: QueuePort,
        search: SearchPort,
        storage: StoragePort,
        event_log: DriveSyncEventLogPort,
        event_log_enabled: bool = True,
        raw_bucket: str,
        max_bytes_for: Callable[[str], int],
        max_in_flight: int = 20,
        max_ancestor_hops: int = 10,
        lock_retries: int = 5,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        new_source_id: Callable[[], str] = lambda: str(uuid.uuid4()),
    ) -> None:
        self._drive = drive
        self._repository = repository
        self._source_writer = source_writer
        self._queue = queue
        self._search = search
        self._storage = storage
        self._event_log = event_log
        self._event_log_enabled = event_log_enabled
        self._raw_bucket = raw_bucket
        self._max_bytes_for = max_bytes_for
        self._max_in_flight = max_in_flight
        self._max_ancestor_hops = max_ancestor_hops
        self._lock_retries = lock_retries
        self._sleep = sleep
        self._new_source_id = new_source_id
        self._folder_cache: dict[str, _FolderInfo] = {}
        #: Set by an INDETERMINATE verdict during the drain. It is the mechanism
        #: that makes "the decision is postponed to the next run" true instead of
        #: a figure of speech: without holding the cursor, that `removed` signal
        #: would never be reported again and the postponed decision would never
        #: be taken.
        self._cursor_deferred = False
        #: Correlation of the CURRENT run. Every event this object emits carries
        #: it, and the summary row the caller writes at the end carries the same
        #: one, which is what lets "what did that tick do?" be one query instead
        #: of a timestamp range somebody eyeballs.
        self._run_id = str(uuid.uuid4())
        #: How many events THIS run emitted. D3's volume signal, and the number
        #: that decides whether unlimited retention ever needs reopening.
        self._events_emitted = 0
        #: How many changes THIS run isolated. Reset with the run, like the
        #: counter above, so a reused engine never reports a previous run's.
        self._isolated = 0

    # ------------------------------------------------------------ log ------ #

    @property
    def events_emitted(self) -> int:
        """How many events the CURRENT run has emitted so far.

        Public because the caller that writes the summary row needs it WHEN THE
        ENGINE RAISED, and that is the case the number exists for: D3 reopens
        the unlimited retention on "a single run with `events_emitted` > 50,000",
        and the reachable, most expensive way to produce that burst is a large
        initial listing that blows up halfway -- after emitting one event per
        file. Read off the result object alone, that run persisted a FALSE zero
        into an append-only table with no purge, so nobody could ever correct it
        and the trigger could never fire.

        It is the counter of the run `_open_run` last opened: that method resets
        it, so a value read after a failure belongs to the run that failed.
        """
        return self._events_emitted

    def _open_run(self, run_id: str | None) -> None:
        """Adopt the caller's correlation id, or mint one, and reset the counter.

        The caller may name the run because it is the caller that writes the
        summary row, INCLUDING when the engine raised: a run that failed still
        emitted events, and a summary minted after the fact would carry an id no
        event has. Minting here when nothing was handed in keeps every direct
        engine test correlated without making them say so.
        """
        self._run_id = run_id or str(uuid.uuid4())
        self._events_emitted = 0
        self._isolated = 0

    def _event(
        self,
        code: str,
        org_id: str,
        *,
        collection_id: str | None = None,
        file_id: str | None = None,
        source_id: str | None = None,
        message: str | None = None,
        **payload: Any,
    ) -> DriveSyncEvent:
        """Build one event, with the severity the VOCABULARY declares for its code.

        ``EVENT_SEVERITY[code]`` and never a literal at the call site: with 25
        codes and 27 sites, a hand-written severity is a divergence nobody sees
        until somebody filters by it and the row is not there. ``ports/`` sits
        below ``application/`` in the layer contract and cannot do this lookup
        itself, so this is where the single owner of the vocabulary is read.

        The lookup is by a code that is a LITERAL at every call site, so it can
        never raise on an unknown one — which matters: an emitter that rejected
        an unknown code would make the table's own ``CHECK`` unreachable, and
        that ``CHECK`` is the mechanism the rollback test uses.
        """
        return DriveSyncEvent(
            org_id=org_id,
            run_id=self._run_id,
            code=code,
            severity=EVENT_SEVERITY[code],
            collection_id=collection_id,
            file_id=file_id,
            source_id=source_id,
            message=message,
            payload=payload,
        )

    @staticmethod
    def _file_name(state: DriveFileState, file: DriveFile | None = None) -> dict[str, str]:
        """The ``file_name`` payload of a file event, or nothing when there is no name.

        Spec `drive-sync-event-log`
        §todo-evento-de-archivo-guarda-el-nombre-que-el-archivo-tenia-al-emitirse:
        the Drive name when this emission point holds the Drive file of the
        change, otherwise the last segment of the path on the state row (the
        name the engine saw last). That fallback can be stale when a rename and
        a removal arrive in the same change; there is no other source short of
        another Drive call, and the one that just failed is the reason we are
        here.

        EMPTY MEANS OMITTED, NEVER THE ``file_id``. The endpoint falls back to
        the ID on its own when the name is missing, and a ``file_id`` written as
        a name would be indistinguishable from a real one. ``_fail_drive_fetch``
        does fall back to the ID, but that is the name of a SOURCE, which must
        have one.

        Returned as a mapping to splat into ``_event`` so the omission is one
        expression at every site instead of an ``if`` per site.
        """
        name = file.name if file is not None and file.name else ""
        if not name:
            name = state.relative_path.rsplit("/", 1)[-1]
        return {"file_name": name} if name else {}

    async def _emit(self, *events: DriveSyncEvent) -> None:
        """Append these events, or do nothing at all because the log is OFF.

        THERE IS NO ``try/except`` HERE, AND THAT IS THE DECISION (D9). A log
        that drops events when the write fails drops them exactly when somebody
        is reading it, which reintroduces — silently, and therefore in the most
        expensive way — the forgetting this capability exists to remove. A
        failure propagates, and the state transition this event describes does
        not get written, because every call site emits BEFORE it writes.

        The events of one call go in ONE batch: the adapter turns a batch into a
        single multi-row ``INSERT``, and the initial listing of a folder emits
        one event per file.
        """
        if not self._event_log_enabled or not events:
            return
        await self._event_log.emit(events)
        self._events_emitted += len(events)

    # ---------------------------------------------------------------- run -- #

    async def run(
        self,
        org_id: str,
        drive_id: str,
        *,
        corpora_in_tick: int = 1,
        run_id: str | None = None,
    ) -> SyncRunResult:
        """One cron tick over one corpus: drain, then dispatch.

        ``corpora_in_tick`` is how many corpora this tick has to serve, and it
        is the caller's to know: the in-flight ceiling is read off the DEFAULT
        QUEUE, which is shared by every tenant and every job type, while this
        object only ever sees one corpus. See ``_dispatch`` for what it buys.
        The default of 1 is the single-corpus case, where dividing by anything
        else would be wrong.
        """
        self._open_run(run_id)
        self._folder_cache.clear()
        drained = await self._drain(org_id, drive_id)
        dispatched = await self._dispatch(org_id, drive_id, corpora_in_tick=corpora_in_tick)
        return SyncRunResult(
            drained=drained,
            dispatched=dispatched,
            run_id=self._run_id,
            events_emitted=self._events_emitted,
            isolated=self._isolated,
        )

    async def run_initial_sync(
        self, org_id: str, collection_id: str, *, run_id: str | None = None
    ) -> InitialSyncResult:
        """List a freshly linked folder and write intention for what is in it.

        CALLER INVARIANT: THE FOLDER MUST ALREADY BE ``pendiente`` ON ENTRY.
        ``_take_start_token`` writes nothing when it raises, so on that path the
        folder keeps whatever state it came in with. That is safe today only
        because both entry points enter from ``pendiente`` — the cron rescue
        selects on it (``list_pending_initial_syncs``) and the ``PUT`` writes it
        before enqueueing the arq job. A third caller entering from any other
        state would strand the folder there silently, with no way back: it is
        the same dead end SFV-001 closed for ``listando``, and the reason the
        invariant is written here instead of being left implicit.

        THIS IS A VARIANT OF *DRAIN*, NOT OF *DISPATCH* (D23). It writes
        ``pending`` rows and stops; the dispatcher — and its ceiling — is the
        same one the cron uses, so there is no parallel path that could slip
        past D16.

        ``changes.list`` only reports what changed AFTER the cursor, so the
        content that already sat in the folder when it was linked never appears
        in the feed. A purely cursor-driven engine would leave every newly
        linked folder empty forever.

        ORDER IS THE REQUIREMENT, not an implementation detail: the start page
        token is taken and the cursor inserted BEFORE the listing begins. Listing
        first would lose every change that happens during the listing —
        permanently: it is not in the listing (already passed that point) and not
        in the feed (the token is later). The other way round the overlap is
        harmless, because the hash dedupe and the state upsert are idempotent. An
        overlap gets absorbed; a hole is never detected.
        """
        self._open_run(run_id)
        self._folder_cache.clear()
        link = await self._repository.get_linked_folder_of_collection(org_id, collection_id)
        if link is None:
            # Not linked, or linked-legacy without resolved identity (D13).
            # There is no folder id to list; re-saving the link is what fixes it.
            return self._initial_result()
        drive_id, folder_id = link

        if not await self._take_start_token(org_id, drive_id, collection_id):
            return self._initial_result(deferred=True)

        # `listando` IS A DEAD END UNLESS SOMETHING WRITES THE WAY BACK. The
        # listing takes minutes over the network, and the whole catalogue of
        # ordinary failures lives inside it: a 5xx from Drive, a timeout, an
        # exhausted quota, an OOM of the worker halfway through the BFS. Without
        # this handler the folder stays `listando` FOREVER, because the rescue
        # query selects `drive_sync_state = 'pendiente'` and nothing anywhere
        # moves a folder out of `listando` — its content that predates the link
        # would then never be listed, which is the one hole the initial sync
        # exists to close.
        #
        # IT IS AN `except` WITH RE-`raise`, AND THE `activa` WRITE STAYS
        # OUTSIDE THE BLOCK. Measured, because the obvious shortcut is nearly
        # right: a `finally` around the listing ALONE behaves the same (it
        # writes `pendiente`, and the `activa` below then lands on top), it
        # only costs one redundant write per happy path. What is NOT the same
        # is a `finally` that also wraps the `activa` write — that leaves the
        # folder `pendiente` on success and the cron re-lists it on every tick
        # forever. The listing is idempotent, so no count changes and a green
        # suite would never show it; the guard is
        # `test_a_successful_initial_sync_does_not_come_back_from_the_rescue_query`,
        # verified red against exactly that shape.
        #
        # And the exception PROPAGATES. The cron already handles it per folder
        # and does not abort the tick; what was missing was the state, not the
        # handling — which is exactly what makes its "el tick siguiente la
        # reintenta" true instead of aspirational.
        #
        # THE ORDER OF EACH FOLDER EVENT AGAINST ITS STATE WRITE IS DECIDED ONE
        # BY ONE, BY WHICH STATE IS SAFE TO BE LEFT IN. It is not a single rule
        # for the three, and the previous comment here got exactly one of them
        # backwards -- while NAMING the defect it was committing.
        #
        # `folder_listing` EMITS FIRST, and it is the only one that does.
        # `listando` is a DEAD END: the one write that restores `pendiente` is
        # the `except` below, and the rescue query selects `pendiente` and
        # nothing else. `_emit` has no `try/except` by design (D9), so with the
        # state written first a failing log left the folder in `listando`
        # FOREVER, invisible to the backstop -- which is SFV-001 itself, not a
        # defence against it. Emitting first fails safe: the state write is
        # simply never reached and the folder stays `pendiente`.
        #
        # `folder_active` and `folder_listing_failed` KEEP the write-then-emit
        # order, and for them the old reasoning is right: the state they write
        # is safe to be stranded in, so a failing log there costs an event, not
        # a folder.
        #
        # Folder states are not `drive_file_state` transitions, so nothing in
        # D9's invariant covers any of the three either way.
        # Guard: `test_a_failing_folder_listing_event_never_leaves_the_folder_in_listando`.
        await self._emit(
            self._event("folder_listing", org_id, collection_id=collection_id, folder_id=folder_id)
        )
        await self._repository.set_folder_sync_state(org_id, collection_id, "listando")
        try:
            listed = await self._list_folder_breadth_first(
                org_id, drive_id, collection_id, folder_id
            )
        except asyncio.CancelledError:
            # MUST stay ABOVE the generic branch and MUST be its own, because
            # `CancelledError` inherits from `BaseException`: `except Exception`
            # below cannot see it no matter where it sits. The comment above
            # claimed to cover "a timeout" and "an OOM of the worker halfway
            # through the BFS" and covered NEITHER — the job `initial_sync`
            # carries `job_timeout = 1800` and the cron rescue runs inside
            # `cron(..., timeout=600)`, so both triggers are real.
            #
            # Same mould as `infrastructure/workers/ingest.py`, whose dedicated
            # branch exists because a job cancelled after 8 h 29 m left a Source
            # `queued` forever. Here the stranded state is `listando`, which is
            # worse: the rescue query selects `pendiente` and nothing ever moves
            # a folder out of `listando`.
            #
            # BEST-EFFORT BY CONSTRUCTION. We are already inside a cancellation,
            # so this write gets the unwind window and no more; `suppress`
            # covers the case where the write is itself cancelled, because a
            # failed cleanup must never REPLACE the `CancelledError` with a
            # different exception.
            #
            # NO EVENT IS EMITTED HERE, and that is deliberate rather than an
            # omission: the state is what the rescue reads, and a second round
            # trip inside an unwind window buys a log line at the risk of losing
            # the write that actually frees the folder. The cancellation is
            # visible in the worker log and `folder_listing` already recorded
            # that the listing started.
            logger.error(
                "drive_sync_initial CANCELLED: la carpeta vuelve a `pendiente` para que "
                "el rescate la vea. org_id=%s collection_id=%s",
                org_id,
                collection_id,
            )
            with contextlib.suppress(Exception, asyncio.CancelledError):
                await self._repository.set_folder_sync_state(org_id, collection_id, "pendiente")
            raise
        except Exception:
            await self._repository.set_folder_sync_state(org_id, collection_id, "pendiente")
            await self._emit(
                self._event(
                    "folder_listing_failed",
                    org_id,
                    collection_id=collection_id,
                    folder_id=folder_id,
                )
            )
            raise
        await self._repository.set_folder_sync_state(org_id, collection_id, "activa")
        await self._emit(
            self._event(
                "folder_active",
                org_id,
                collection_id=collection_id,
                folder_id=folder_id,
                listed=listed,
            )
        )
        return self._initial_result(listed=listed)

    def _initial_result(self, *, listed: int = 0, deferred: bool = False) -> InitialSyncResult:
        """The initial-sync result, with the run correlation filled in once.

        Written once because ``run_initial_sync`` has three exits and the two
        fields that correlate it with its events are the ones an added exit
        would forget — silently, because an empty ``run_id`` still serialises.
        """
        return InitialSyncResult(
            listed=listed,
            deferred=deferred,
            run_id=self._run_id,
            events_emitted=self._events_emitted,
        )

    async def _take_start_token(self, org_id: str, drive_id: str, collection_id: str) -> bool:
        """Take the cursor token under the lock, and RELEASE IT BEFORE LISTING.

        The lock covers only this (D21). Listing a large folder takes minutes;
        a lock spanning it would turn D24's wait window from seconds into
        minutes, and no reasonable retry budget covers that.

        Returns ``False`` when the retry budget ran out — the folder is left
        ``pendiente``, which is a state, not an error.
        """
        for attempt in range(self._lock_retries):
            try:
                await self._repository.acquire_corpus_lock(org_id, drive_id)
            except CorpusLockUnavailable:
                if attempt == self._lock_retries - 1:
                    await self._repository.set_folder_sync_state(org_id, collection_id, "pendiente")
                    logger.info(
                        "drive_initial_sync_deferred: el lock del corpus siguio tomado tras %s "
                        "intentos; la carpeta queda pendiente y la retoma el cron. "
                        "collection_id=%s",
                        self._lock_retries,
                        collection_id,
                    )
                    await self._emit(
                        self._event(
                            "folder_deferred_lock",
                            org_id,
                            collection_id=collection_id,
                            attempts=self._lock_retries,
                        )
                    )
                    return False
                await self._sleep(_backoff_seconds(attempt))
                continue

            try:
                token = await self._drive.get_start_page_token(drive_id)
                await self._repository.create_cursor_if_absent(org_id, drive_id, token)
            finally:
                await self._repository.release_corpus_lock(org_id, drive_id)
            return True
        return False

    async def _list_folder_breadth_first(
        self, org_id: str, drive_id: str, collection_id: str, folder_id: str
    ) -> int:
        """Breadth-first listing of the linked folder (Q6).

        Drive offers no recursive query: filtering by ``parents`` returns ONE
        level, so the recursion is the caller's job. Depth is bounded by the same
        hop ceiling the ancestor walk uses, for the same reason — a pathological
        hierarchy must not hang a run.

        THE REJECTED ALTERNATIVE GOES HERE, AND IT IS NOT BUILT: listing the
        whole shared drive once and filtering by ancestor. It only wins when the
        linked folder is most of the unit, and that cannot be asserted without
        measuring the real size of the customer's folder. It is an optimization,
        not a correctness fix; BFS is correct in every case.
        """
        root = await self._folder_info(folder_id)
        # The linked folder maps to itself with NO edge upward: that is how the
        # ancestor walk recognises the corpus boundary later, without asking
        # `collections` again.
        await self._repository.upsert_folder_mapping(
            DriveFolderMapping(
                org_id=org_id,
                folder_id=folder_id,
                collection_id=collection_id,
                parent_folder_id=None,
            )
        )

        frontier = [(folder_id, root.name)]
        listed = 0
        for _ in range(self._max_ancestor_hops):
            if not frontier:
                break
            next_frontier: list[tuple[str, str]] = []
            for current_id, prefix in frontier:
                page_token: str | None = None
                while True:
                    page = await self._drive.list_folder_children(drive_id, current_id, page_token)
                    # THE PAGE IS PLANNED FIRST AND WRITTEN AFTERWARDS, so the
                    # whole page's events travel in ONE batch and the adapter
                    # can turn them into a single multi-row INSERT (spec, foot 2
                    # of the retention requirement). A folder with thousands of
                    # files is exactly the path that must not pay a round trip
                    # per file just to describe itself.
                    planned: list[tuple[DriveFile, DriveFileState]] = []
                    for child in page.files:
                        child_path = f"{prefix}/{child.name}"
                        if child.mime_type == FOLDER_MIME:
                            next_frontier.append((child.file_id, child_path))
                            await self._repository.upsert_folder_mapping(
                                DriveFolderMapping(
                                    org_id=org_id,
                                    folder_id=child.file_id,
                                    collection_id=collection_id,
                                    parent_folder_id=current_id,
                                )
                            )
                            continue
                        row = await self._plan_initial_intention(
                            org_id, drive_id, collection_id, child, child_path
                        )
                        if row is not None:
                            planned.append((child, row))
                    listed += await self._write_initial_intentions(org_id, planned)
                    if page.next_page_token:
                        page_token = page.next_page_token
                        continue
                    break
            frontier = next_frontier
        return listed

    async def _plan_initial_intention(
        self,
        org_id: str,
        drive_id: str,
        collection_id: str,
        file: DriveFile,
        relative_path: str,
    ) -> DriveFileState | None:
        """The ``pending`` row this listed file needs, or ``None`` to leave it alone.

        The initial sync is re-entrant from two triggers (the PUT and the cron)
        and can overlap a run that is already dispatching. A row that is no
        longer ``pending`` is left ALONE: re-marking an ``ingested`` file as
        pending here would re-materialize content nobody changed, and re-marking
        a ``suspended`` or ``tombstoned`` one would resurrect it.

        IT DECIDES AND DOES NOT WRITE. The write moved to
        ``_write_initial_intentions`` so a whole Drive page can be emitted in
        one batch; splitting the decision from the write is what makes that
        possible without asking the feed twice.
        """
        existing = await self._repository.get_file_state(org_id, drive_id, file.file_id)
        if existing is not None and existing.state != "pending":
            return None
        return DriveFileState(
            org_id=org_id,
            drive_id=drive_id,
            file_id=file.file_id,
            collection_id=collection_id,
            state="pending",
            relative_path=relative_path,
            source_id=None if existing is None else existing.source_id,
            content_hash=None if existing is None else existing.content_hash,
            export_mime=None if existing is None else existing.export_mime,
        )

    async def _write_initial_intentions(
        self, org_id: str, planned: list[tuple[DriveFile, DriveFileState]]
    ) -> int:
        """Emit the page discovery events in ONE batch, then write its rows.

        The order is the invariant of D9 at page granularity: the emitter has
        no ``try/except``, so a failed event write propagates and NONE of these
        rows is written. The page is then re-listed by the next run -- the
        listing is idempotent and the upserts absorb the overlap, which is the
        same trade ``run_initial_sync`` already makes for its token ordering.
        """
        if not planned:
            return 0
        await self._emit(
            *[
                self._event(
                    "discovered_initial",
                    org_id,
                    collection_id=row.collection_id,
                    file_id=row.file_id,
                    file_name=file.name,
                    mime_type=file.mime_type,
                )
                for file, row in planned
            ]
        )
        for _file, row in planned:
            await self._repository.upsert_file_state(row)
        return len(planned)

    # -------------------------------------------------------------- drain -- #

    async def _drain(self, org_id: str, drive_id: str) -> int:
        """Read the feed and write intention. The cursor moves ONLY at the end.

        "Only at the end" is the whole requirement: advancing per page would
        mean a failure halfway through leaves a cursor that already skipped the
        changes the failed page carried, and they would never be seen again.
        """
        cursor = await self._repository.get_cursor(org_id, drive_id)
        if cursor is None:
            # No cursor yet means nobody linked a folder of this corpus, or the
            # initial sync has not run. Taking a fresh token HERE would start
            # "from now" and silently skip the pre-existing content the initial
            # sync exists to ingest (D23).
            return 0

        await self._repository.acquire_corpus_lock(org_id, drive_id)
        self._cursor_deferred = False
        try:
            page_token = cursor.page_token
            drained = 0
            while True:
                page = await self._drive.list_changes(drive_id, page_token)
                for change in page.changes:
                    if not _is_file_change(change):
                        # A change of the SHARED DRIVE itself (`changeType:
                        # "drive"`: rename, members, settings) carries no
                        # `fileId`. Treating it as a file asked Drive for
                        # `/files/` and the 400 aborted every run of the corpus
                        # without advancing the cursor (2026-09-29). It says
                        # nothing about content, so it is skipped and the
                        # cursor moves past it with the rest of the batch.
                        logger.info(
                            "drive_sync_change_skipped: el cambio no es de un archivo y no "
                            "se procesa. org_id=%s drive_id=%s change_type=%s removed=%s",
                            org_id,
                            drive_id,
                            change.change_type,
                            change.removed,
                        )
                        continue
                    if await self._drain_change(org_id, drive_id, change.file_id, change):
                        drained += 1
                if page.next_page_token:
                    page_token = page.next_page_token
                    continue
                final_token = page.new_start_page_token or page_token
                break
            if self._cursor_deferred:
                # An INDETERMINATE verdict is in this batch. Advancing would
                # discard the only signal that says "somebody has to decide
                # about this file", and nothing would ever raise it again. The
                # overlap the next run pays for is absorbed by the idempotent
                # upserts and by the hash dedupe (D23); a hole is never detected.
                logger.info(
                    "drive_sync_cursor_held: un veredicto indeterminado deja el cursor "
                    "quieto para que la corrida siguiente vuelva a ver el cambio. "
                    "org_id=%s drive_id=%s",
                    org_id,
                    drive_id,
                )
                await self._emit(self._event("cursor_held", org_id, drive_id=drive_id))
                return drained
            await self._repository.advance_cursor(org_id, drive_id, final_token)
            return drained
        finally:
            await self._repository.release_corpus_lock(org_id, drive_id)

    async def _drain_change(self, org_id: str, drive_id: str, file_id: str, change: Any) -> bool:
        if change.removed:
            await self._on_removed_signal(org_id, drive_id, file_id)
            return False

        file = change.file
        if file is None:
            # THE FIRST OF THE TWO GUARDED DRIVE CALLS (design D1). The `try`
            # wraps this call and nothing else: a wider one would swallow the
            # repository, `_emit` and `_cut_chunks` failures that MUST keep
            # aborting the drain, and could not tell which stage failed.
            try:
                file = await self._drive.get_file(file_id)
            except DriveCredentialError:
                raise
            except DriveError as exc:
                await self._on_own_fetch_failure(org_id, drive_id, file_id, exc)
                return False

        if file.mime_type == FOLDER_MIME:
            await self._on_folder_change(org_id, file)
            return False

        return await self._record_intention(org_id, drive_id, file)

    async def _record_intention(self, org_id: str, drive_id: str, file: DriveFile) -> bool:
        """Decide what one changed file means for the row that tracks it."""
        existing = await self._repository.get_file_state(org_id, drive_id, file.file_id)
        # THE STATE IS READ BEFORE THE ATTRIBUTION IS RESOLVED, and the order is
        # a requirement rather than a style: a SUSPENDED row must be re-resolved
        # against the API and never against `drive_folder_map` (D26), so what the
        # row says decides HOW the walk is allowed to answer.
        is_suspended = existing is not None and existing.state == "suspended"
        # THE SECOND GUARDED DRIVE CALL (D1/D2). It lives HERE and not in
        # `_drain_change` because `_on_removed_signal`'s 200 branch also comes
        # through this method, so one guard covers both entrances.
        try:
            attribution = await self._attribute(org_id, file, use_cache=not is_suspended)
        except DriveCredentialError:
            raise
        except DriveError as exc:
            await self._on_attribution_failure(org_id, drive_id, existing, file, exc)
            return False

        if existing is not None:
            return await self._route_tracked_file(existing, attribution, file)

        if attribution is None:
            # "se ignora sin error y sin dejar estado" — a file living in the
            # unit but outside every linked corpus is not a failure. This holds
            # ONLY for a file nobody ever tracked; one that LOSES its attribution
            # suspends, and that branch is in `_route_tracked_file`.
            #
            # IT IS NOT A FAILURE AND IT IS NOT INVISIBLE EITHER. Until this
            # event existed the branch wrote nothing, logged nothing and raised
            # nothing: the file simply was not in the corpus and no one could
            # find out. `warning` and not `info` because the ordinary reason to
            # land here is a folder somebody forgot to link.
            #
            # NO STATE ROW IS WRITTEN, and that half is as normative as the
            # event: writing one would turn a file outside every linked corpus
            # into a row the dispatcher materializes.
            await self._emit(
                self._event(
                    "unattributed",
                    org_id,
                    file_id=file.file_id,
                    file_name=file.name,
                    parents=list(file.parents),
                )
            )
            return False

        await self._emit(
            self._event(
                "discovered_feed",
                org_id,
                collection_id=attribution.collection_id,
                file_id=file.file_id,
                file_name=file.name,
                mime_type=file.mime_type,
            )
        )
        await self._repository.upsert_file_state(
            DriveFileState(
                org_id=org_id,
                drive_id=drive_id,
                file_id=file.file_id,
                collection_id=attribution.collection_id,
                state="pending",
                relative_path=attribution.relative_path,
            )
        )
        return True

    async def _route_tracked_file(
        self, existing: DriveFileState, attribution: _Attribution | None, file: DriveFile
    ) -> bool:
        """Where a file the engine ALREADY tracks goes, given its fresh attribution.

        Four outcomes, in the order they are asked, because the order is what
        keeps the dangerous one from swallowing the others:

        1. ``tombstoned`` — a human deleted this source. Nothing here re-decides
           anything about it; without this branch the next feed event re-ingests
           what somebody explicitly removed (design D9, rule 3).
        2. ``suspended`` — only a LIFT moves it, and only when the attribution
           re-resolved AGAINST THE API says it is back where its chunks belong.
           Falling through to the ordinary path would re-ingest a document that
           is waiting for a human, which is the direction that over-exposes.
        3. the attributed collection changed — SUSPEND (D9/D17).
        4. anything else — the ordinary "write the intention" path.
        """
        resolved = None if attribution is None else attribution.collection_id

        if existing.state not in LIVE_STATES:
            logger.info(
                "drive_sync_tombstoned_file_ignored: file_id=%s — la borro un humano",
                existing.file_id,
            )
            await self._emit(
                self._event(
                    "tombstoned_skipped",
                    existing.org_id,
                    collection_id=existing.collection_id,
                    file_id=existing.file_id,
                    source_id=existing.source_id,
                    state=existing.state,
                    **self._file_name(existing, file),
                )
            )
            return False

        if existing.state == "suspended":
            if not should_lift(
                suspended_from=existing.suspended_from_collection_id, resolved_collection=resolved
            ):
                return False
            await self._lift_suspension(existing, attribution, file)
            return True

        if should_suspend(
            current_state=existing.state,
            source_id=existing.source_id,
            owning_collection=existing.collection_id,
            resolved_collection=resolved,
        ):
            await self._suspend(existing, resolved, file)
            return False

        # Every "lost attribution" case was already routed to the suspension
        # above, so a tracked file that reaches here always has one.
        assert attribution is not None  # noqa: S101 - `should_suspend` is True for None
        # THE SECOND CALL SITE OF `discovered_feed` (tasks 0.3). The upsert
        # below is a state transition like any other, and the design's "one
        # code, one def" was an assumption no artifact made normative: two
        # branches produce the same fact, so both emit it. Without this one,
        # `test_every_state_transition_has_its_file_event` fails by
        # construction.
        await self._emit(
            self._event(
                "discovered_feed",
                existing.org_id,
                collection_id=attribution.collection_id,
                file_id=existing.file_id,
                source_id=existing.source_id,
                file_name=file.name,
                mime_type=file.mime_type,
            )
        )
        await self._repository.upsert_file_state(
            replace(
                existing,
                collection_id=attribution.collection_id,
                state="pending",
                relative_path=attribution.relative_path,
                content_hash=hash_to_carry(
                    previous_state=existing.state, content_hash=existing.content_hash
                ),
            )
        )
        return True

    async def _suspend(
        self, existing: DriveFileState, resolved: str | None, file: DriveFile
    ) -> None:
        """Take a moved document out of retrieval and park it for a human (D9/D17).

        WHAT IT WRITES AND WHAT IT REFUSES TO WRITE:

        - ``drive_file_state.state = 'suspended'`` plus
          ``suspended_from_collection_id``, which is the only record of where the
          chunks belong — and therefore the only thing the lift can compare
          against. IT IS WRITTEN ONCE AND NEVER OVERWRITTEN (review C-7): on a
          row that already carries an origin, ``existing.collection_id`` is the
          DESTINATION of the previous suspension, not where the chunks are.
          Overwriting it points a later lift at the wrong collection, the
          ``repoint`` guarded by ``collection_id`` matches no row, and the
          engine tombstones the file with a log that says a human deleted it.
          The path is ordinary: suspend, lose access (403 keeps the origin while
          leaving ``suspended``), then get the access back with the file in a
          third linked folder.
        - ``collection_id`` follows the file to its new folder when there is one.
          When the file left every linked folder there IS no destination, so the
          row keeps the collection it came from; the source still lives there.
        - NOT ``sources.collection_id``: that is the automatic reclassification
          M2, explicitly out of scope, and it would drag the chunks into an
          audience nobody decided on.
        - NOT ``sources.status``: C2. The ingestion did complete.
        - NOT the raw object: R2. The copy is what makes this reversible.

        ``relative_path`` is left as it was on purpose: it describes where the
        INGESTED content came from, which is what a human looking at the
        suspended source needs to recognise it. That is also why ``file`` is
        passed down: the events of this move name the file as Drive calls it
        NOW, and the state's path would record the name before a rename.

        DEFERRING IS NOT A WEAKER OUTCOME (review C-6). When the ingest job this
        row handed off has not landed, the document spends one more tick in the
        collection it was ALREADY in, so deferring cannot make the exposure
        worse than the state it is correcting. Suspending anyway would archive
        nothing and let the job write the chunks afterwards — a document marked
        ``suspended_by_move`` answering queries, invisibly and for ever.
        """
        if not await self._cut_chunks(existing, file):
            await self._defer_for_in_flight_job(existing, "la suspension por movimiento", file)
            return
        await self._emit(
            self._event(
                "suspended",
                existing.org_id,
                collection_id=existing.collection_id,
                file_id=existing.file_id,
                source_id=existing.source_id,
                from_collection_id=existing.collection_id,
                to_collection_id=resolved,
                **self._file_name(existing, file),
            )
        )
        await self._repository.upsert_file_state(
            replace(
                existing,
                state="suspended",
                collection_id=resolved or existing.collection_id,
                suspended_from_collection_id=(
                    existing.suspended_from_collection_id or existing.collection_id
                ),
            )
        )
        logger.info(
            "drive_sync_suspended_by_move: file_id=%s from=%s to=%s — espera accion humana",
            existing.file_id,
            existing.collection_id,
            resolved,
        )

    async def _lift_suspension(
        self, existing: DriveFileState, attribution: _Attribution | None, file: DriveFile
    ) -> None:
        """Put a returned document back through the ORDINARY path (D26).

        NOT an undelete. Clearing ``deleted_at`` would be a write path with no
        precedent in this repo, contrary to ADR-021's soft-delete-only
        discipline, and it would leave OpenSearch without the documents that
        ``delete_by_term`` removed — the hybrid RAG would silently degrade to
        semantic-only. So the row goes back to ``pending`` and the dispatcher
        every other file uses re-materializes it: same source id, ADR-021
        reingestion, zero new mechanisms.

        ``content_hash`` is dropped by ``hash_to_carry``, and that is what makes
        the lift actually reinstate the document: keeping it would send the
        dispatcher into the "same bytes, nothing to do" branch and leave the
        document out of retrieval with every state claiming it is fine.
        """
        assert attribution is not None  # noqa: S101 - `should_lift` is False without one
        await self._emit(
            self._event(
                "lifted",
                existing.org_id,
                collection_id=attribution.collection_id,
                file_id=existing.file_id,
                source_id=existing.source_id,
                to_collection_id=attribution.collection_id,
                **self._file_name(existing, file),
            )
        )
        await self._repository.upsert_file_state(
            replace(
                existing,
                state="pending",
                collection_id=attribution.collection_id,
                relative_path=attribution.relative_path,
                suspended_from_collection_id=None,
                content_hash=hash_to_carry(
                    previous_state=existing.state, content_hash=existing.content_hash
                ),
            )
        )
        logger.info(
            "drive_sync_suspension_lifted: file_id=%s volvio a %s; se reingesta por el "
            "camino de siempre",
            existing.file_id,
            attribution.collection_id,
        )

    # --------------------------------------------------------- dispatch --- #

    async def _dispatch(self, org_id: str, drive_id: str, *, corpora_in_tick: int = 1) -> int:
        """Dispatch at most this corpus's SHARE of the remaining capacity (D16).

        ``max(0, ceiling - current_depth)`` and not ``ceiling``: a per-run
        ceiling bounds nothing once runs pile up. With ``max_jobs = 1``, 50 big
        documents do not fit in the 15 minutes between ticks, and a per-run
        ceiling would add 50 more on top of a queue that never drained — the
        backlog grows without bound and R5 comes back through the side door.
        The quantity that decides the wait is the queue that is PENDING, not the
        one this run dispatched.

        The depth is read even when there is nothing pending. That costs one
        cheap Redis call and buys the property that the budget can never be
        computed from a stale assumption about the queue.

        AND THE REMAINDER IS SPLIT BETWEEN THE CORPORA OF THE TICK (review C-8).
        That ceiling is global — the depth counts the default queue, every
        tenant and every job type — while the sweep visits corpora in the fixed
        order of ``ORDER BY drive_id``. Handing the whole remainder to whoever
        is visited first meant every later corpus computed ``budget = 0``
        indefinitely, with the cron summary still reporting ``ok``. Dividing
        turns monopoly into proportional degradation. The first corpus still
        gets the largest share, because it is evaluated against the emptiest
        queue; that is slower for the others, never zero for them.

        THE FLOOR APPLIES ONLY WHERE THERE IS CAPACITY, and the distinction is
        load-bearing. ``max(1, budget // n)`` written flat would dispatch one
        job per corpus with the queue already AT the ceiling — breaking the very
        invariant D16 exists for, once per corpus. With no global capacity the
        share is zero; the floor only rescues the case where the remainder is
        real but the integer division rounds it away.
        """
        budget = max(0, self._max_in_flight - await self._queue.depth())
        if budget > 0 and corpora_in_tick > 1:
            budget = max(1, budget // corpora_in_tick)
        if budget == 0:
            # Named in the log, because starvation used to leave no trace at
            # all: the summary added up and looked healthy.
            logger.info(
                "drive_sync_no_budget: la cola esta en el techo, este corpus no despacha "
                "nada en este tick. org_id=%s drive_id=%s corpora_in_tick=%d",
                org_id,
                drive_id,
                corpora_in_tick,
            )
            await self._emit(self._event("budget_starved", org_id, corpora_in_tick=corpora_in_tick))
            return 0
        pending = await self._repository.list_pending_file_states(org_id, drive_id, budget)
        dispatched = 0
        for state in pending:
            if await self._dispatch_one(state):
                dispatched += 1
        return dispatched

    async def _dispatch_one(self, state: DriveFileState) -> bool:
        """Materialize one file and hand it to the ordinary ingest job (D14).

        EVERY Drive failure is caught here, and that is not defensive padding:
        without it a single unreadable file propagates out of ``_dispatch`` and
        aborts the whole tick, leaving every other pending file of the corpus
        undispatched with an ERROR line as the only symptom.
        """
        try:
            file = await self._drive.get_file(state.file_id)
        except DriveError as exc:
            await self._handle_fetch_failure(state, exc)
            return False

        try:
            data, content_type, export_mime = await self._fetch_content(file)
        except UnsupportedNativeMime as exc:
            await self._fail_unsupported(state, file, exc)
            return False
        except ContentTooLarge as exc:
            await self._fail_too_large(state, file, exc)
            return False
        except DriveError as exc:
            await self._handle_fetch_failure(state, exc, file)
            return False

        # THE DEDUPE KEY IS THE HASH OF THE EXPORTED CONTENT, NEVER `modifiedTime`
        # (D7). Opening and re-saving a Google Doc moves `modifiedTime` with zero
        # real change, and re-ingesting costs re-embedding the whole document.
        # The bytes have to be fetched to hash them; what is skipped is the S3
        # write, the source write and the queue, which is where the cost is.
        content_hash = hashlib.sha256(data).hexdigest()
        if state.source_id is not None and state.content_hash == content_hash:
            # Same bytes: no reingestion. The DISPLAY name is still synced,
            # because a rename in Drive changes the name and not the content, and
            # the source has to follow it (spec `reingestion`). The update is
            # idempotent, so it is issued unconditionally rather than guarded by
            # a comparison against a name this layer would have to re-read.
            await self._source_writer.rename_drive_source(
                org_id=state.org_id,
                source_id=state.source_id,
                collection_id=state.collection_id,
                name=self._display_name(file, export_mime),
            )
            await self._emit(
                self._event(
                    "skipped_same_hash",
                    state.org_id,
                    collection_id=state.collection_id,
                    file_id=state.file_id,
                    source_id=state.source_id,
                    content_hash=content_hash,
                    **self._file_name(state, file),
                )
            )
            await self._repository.upsert_file_state(
                replace(state, state="ingested", export_mime=export_mime)
            )
            return False

        display_name = self._display_name(file, export_mime)
        if state.source_id is None:
            display_name = await self._free_name(state, display_name, file)
        filename = self._storage_filename(file, export_mime)
        source_id = state.source_id or self._new_source_id()
        storage_key = build_raw_storage_key(state.org_id, source_id, filename)
        config = self._build_config(state, file, filename, content_type)

        if state.source_id is None:
            # Same ordering as the manual create path (sources.py, D4): the bytes
            # land BEFORE the row exists, so there is never a `sources` row whose
            # object never landed. The accepted mirror failure is an orphaned S3
            # object belonging to no row.
            await self._storage.put_object(self._raw_bucket, storage_key, data, content_type)
            await self._source_writer.create_source(
                org_id=state.org_id,
                collection_id=state.collection_id,
                source_id=source_id,
                name=display_name,
                storage_key=storage_key,
                config=config,
            )
        else:
            # Reingestion reuses the SAME `source_id` (ADR-021 / spec
            # `reingestion`): the row is repointed and re-queued, and the
            # already-tested worker branch does the soft-delete of the old chunks
            # plus the version bump. The ordering is the mirror image of create,
            # for the same reason the overwrite path uses it: no byte may be
            # written for a target a concurrent DELETE already purged.
            repointed = await self._source_writer.repoint_drive_source(
                org_id=state.org_id,
                source_id=source_id,
                collection_id=state.collection_id,
                name=display_name,
                storage_key=storage_key,
                config=config,
            )
            if not repointed:
                # The row is gone or is not a Drive source. NOT a fallback to
                # create: a human deleted it, and resurrecting it here would undo
                # that decision on the next feed event.
                logger.info(
                    "drive_sync_repoint_missed: la fuente ya no es repointable, "
                    "no se recrea. source_id=%s file_id=%s",
                    source_id,
                    state.file_id,
                )
                await self._emit(
                    self._event(
                        "repoint_failed",
                        state.org_id,
                        collection_id=state.collection_id,
                        file_id=state.file_id,
                        source_id=state.source_id,
                        **self._file_name(state, file),
                    )
                )
                await self._repository.upsert_file_state(replace(state, state="tombstoned"))
                return False
            await self._storage.put_object(self._raw_bucket, storage_key, data, content_type)

        await self._queue.enqueue(
            INGEST_TASK,
            {
                "org_id": state.org_id,
                "project_ids": [state.collection_id],
                "source_id": source_id,
                "source_type": _SOURCE_TYPE,
                "config": config,
                "storage_key": storage_key,
            },
        )
        await self._emit(
            self._event(
                "dispatched",
                state.org_id,
                collection_id=state.collection_id,
                file_id=state.file_id,
                source_id=source_id,
                content_hash=content_hash,
                # The DRIVE name, not `display_name`: the column says FILE, and
                # the display name can carry the export extension or a collision
                # suffix. The source's final name travels in `name_collision`.
                **self._file_name(state, file),
            )
        )
        await self._repository.upsert_file_state(
            replace(
                state,
                state="ingested",
                source_id=source_id,
                content_hash=content_hash,
                export_mime=export_mime,
            )
        )
        return True

    async def _free_name(self, state: DriveFileState, name: str, file: DriveFile) -> str:
        """Resolve a name collision by SUFFIX, with no confirmation trip.

        Only asked for a file the engine has never seen: for a known ``file_id``
        the question is not even posed (spec ``source-duplicate-detection`` — the
        correspondence is by file identity, never by name).

        The engine is not an HTTP caller. The live policy already mandates the
        version suffix for every non-``manual`` type; what it describes is the
        409-and-resubmit round trip, and the sync has nobody to make that trip
        with. So it picks the suffix itself — reusing ``suggest_available_name``
        verbatim, so the name it picks and the name the HTTP path would pick
        cannot disagree about what is free.

        Overwrite is NEVER offered: replacing a manual source with Drive content
        would destroy content a human uploaded by hand.

        With all 99 candidates taken the fallback keeps the collision rather than
        dropping the file — a collision must not abort the run nor leave the file
        un-ingested, and two similarly named sources are a far smaller problem
        than a document silently missing from the corpus.
        """
        collection_id = state.collection_id
        existing = await self._source_writer.find_active_by_name(collection_id, name)
        if existing is None:
            return name
        suggested = await suggest_available_name(self._source_writer, collection_id, name)
        if suggested is None:
            logger.warning(
                "drive_sync_name_collision_unresolved: los 99 sufijos estan tomados en "
                "collection_id=%s; la fuente se crea con el nombre colisionado",
                collection_id,
            )
        final_name = name if suggested is None else suggested
        # The event carries BOTH names because the whole point of it is the
        # DIFFERENCE: an operator who only learns that there was a collision
        # still does not know what the source they are looking for is called.
        # It is emitted even when the 99 suffixes are taken and the name stays
        # the same, because that case is the one worth finding.
        await self._emit(
            self._event(
                "name_collision",
                state.org_id,
                collection_id=collection_id,
                file_id=state.file_id,
                requested_name=name,
                final_name=final_name,
                **self._file_name(state, file),
            )
        )
        return final_name

    async def _handle_fetch_failure(
        self, state: DriveFileState, exc: DriveError, file: DriveFile | None = None
    ) -> None:
        """Route a Drive failure at DISPATCH time into one of three outcomes.

        The split is by what the error MEANS, and the first branch is the one
        the spec text does not anticipate:

        - **404 / 403 are GOVERNANCE facts, not ingestion failures.** They go
          through the SAME verdict function the feed path uses
          (``classify_removed_signal``), so a file that disappeared between the
          feed and the dispatch is recorded ``removed`` (published
          ``removed_in_drive``) and one we lost access to is ``access_lost``.
          ``sources.status`` is NOT touched: writing a sync fact into the
          ingestion column is exactly what tasks 0.4 C2 resolved against, and
          the projection publishes the governance state anyway because it wins
          over ``ingestion_error``.
        - **A refused export is terminal.** Nothing about it improves by
          retrying the same file forever, and the Admin needs to see WHICH file
          and WHY, so the source is created/marked ``failed`` with a
          closed-set diagnostic — the same treatment an unsupported native
          mime already gets.
        - **Everything else is UNDETERMINED.** A 5xx, a timeout, a quota
          answer or a credential we could not build is not a negative answer.
          Nothing is written and the row stays ``pending``, so the next run
          asks again. Turning a key rotation into a deletion is the one
          mistake here that cannot be undone.
        """
        if isinstance(exc, DriveExportTooLarge):
            await self._fail_drive_fetch(state, exc, file)
            return
        # `_apply_removed_verdict` owns the 404/403/undetermined three-way and
        # the chunk cut. Reused rather than re-expressed: two copies of the
        # rule that decides when content leaves retrieval is how they drift.
        #
        # ONE ASYMMETRY WORTH NAMING: on an UNDETERMINED verdict that helper
        # also raises `_cursor_deferred`, and here that flag does nothing —
        # `_drain` resets it at the top of the next run, and the drain already
        # finished by the time dispatch runs. The retry at THIS stage comes from
        # the row staying `pending`, which the dispatcher re-selects next tick.
        # Nothing leaks across runs; the flag is simply inert on this path.
        await self._apply_removed_verdict(state, exc, file)

    async def _fail_drive_fetch(
        self, state: DriveFileState, exc: DriveError, file: DriveFile | None = None
    ) -> None:
        """Record a terminal fetch failure as a `failed` source, writing nothing else.

        Mirrors ``_fail_unsupported`` deliberately, including the ``ingested``
        file state: ``ingested`` means *the engine handed this off*, not
        *ingestion succeeded*. Leaving it ``pending`` would burn one slot of
        the in-flight ceiling on every run retrying a fetch that fails the same
        way. No S3 object and no queue job, for the reason
        ``_fail_unsupported`` already states: enqueuing for an object that was
        never written leaves the row ``queued`` forever, indistinguishable from
        a slow queue.

        THE FAILURE IS WRITTEN WHETHER OR NOT THE SOURCE ALREADY EXISTS (review
        C-5). The write used to sit inside ``if source_id is None``, so a file
        that had already been ingested got nothing: ``sources.status`` stayed
        ``completed`` and the projection published ``synced`` over a file the
        engine could not fetch — while this very function logged "la fuente
        queda failed". A diagnostic that only appears for files nobody had
        ingested yet is the opposite of what an Admin needs.
        """
        source_id = state.source_id
        diagnostic = f"{DRIVE_FETCH_FAILURE_PREFIX}{exc}"
        if source_id is None:
            source_id = self._new_source_id()
            await self._source_writer.create_source(
                org_id=state.org_id,
                collection_id=state.collection_id,
                source_id=source_id,
                name=state.relative_path.rsplit("/", 1)[-1] or state.file_id,
                storage_key=None,
                config={
                    "type": _SOURCE_TYPE,
                    "file_id": state.file_id,
                    "drive_id": state.drive_id,
                    "relative_path": state.relative_path,
                    "error": diagnostic,
                },
                status="failed",
            )
        else:
            await self._mark_source_failed(state, source_id, diagnostic)
        logger.warning(
            "drive_sync_fetch_failed: %s (file_id=%s) — la fuente queda failed",
            exc,
            state.file_id,
        )
        # BEFORE the state write, which is what makes "no transition without its
        # event" hold: the emitter has no `try/except`, so a failed event write
        # propagates and the row below is never reached (D9).
        await self._emit(
            self._event(
                "fetch_failed",
                state.org_id,
                collection_id=state.collection_id,
                file_id=state.file_id,
                source_id=source_id,
                message=diagnostic,
                **self._file_name(state, file),
            )
        )
        await self._repository.upsert_file_state(
            replace(state, state="ingested", source_id=source_id, export_mime=None)
        )

    async def _mark_source_failed(
        self, state: DriveFileState, source_id: str, diagnostic: str
    ) -> None:
        """Write the terminal diagnostic onto a source row that already exists.

        A miss is LOGGED rather than swallowed: the only ways the update matches
        nothing are a source a human deleted and a row that is not a Drive
        source, and both are worth seeing when the next question is "why does
        this file say it is fine?".
        """
        marked = await self._source_writer.fail_drive_source(
            org_id=state.org_id, source_id=source_id, error=diagnostic
        )
        if not marked:
            logger.info(
                "drive_sync_fail_missed: la fuente ya no existe o no es de Drive, "
                "no se pudo marcar failed. source_id=%s file_id=%s",
                source_id,
                state.file_id,
            )

    async def _fetch_content(self, file: DriveFile) -> tuple[bytes, str, str | None]:
        """Return ``(bytes, content_type, export_mime)`` for one Drive item.

        A Google-native file has no bytes to download: it only exists as an
        export. Everything else is downloaded as-is.

        THE SIZE CEILING OF THE HTTP PATH APPLIES HERE TOO (review C-2). This
        path enqueues the SAME ``ingest_source`` job the upload endpoint does,
        and it used to skip both of that endpoint's limits: the global
        ``upload_max_bytes`` (a 413) and the per-format ceiling. With
        ``max_jobs = 1`` and one worker shared across tenants, one oversized file
        takes everybody's ingestion down — and because the row stayed ``pending``
        it was first in line on the next tick: an OOM loop every fifteen minutes.

        THE CHECK IS MADE TWICE, AND NEITHER IS REDUNDANT:

        - before the download, off ``DriveFile.size``, so the bytes never enter
          the process at all. This is the one that actually protects memory.
        - after the transfer, off ``len(data)``. A Google-native reports NO size
          (it only exists as an export), so for that whole class the exported
          bytes are the only cota there is. It also catches a binary whose
          metadata lied about its size.

        Raises:
            UnsupportedNativeMime: a native type with no export in D18's map.
            ContentTooLarge: the file exceeds the ceiling for its destination.
        """
        if not file.mime_type.startswith(_NATIVE_MIME_PREFIX):
            self._enforce_size_ceiling(file.mime_type, file.size)
            data, content_type = await self._drive.download(file.file_id)
            self._enforce_size_ceiling(content_type, len(data))
            return data, content_type, None

        export_mime = NATIVE_EXPORT_MIMES.get(file.mime_type)
        if export_mime is None:
            raise UnsupportedNativeMime(file.mime_type)
        data, content_type = await self._drive.export(file.file_id, export_mime)
        # The cap of the DESTINATION format, not of the Google-native source:
        # what gets ingested is the export, and that is what `xlsx_max_upload_bytes`
        # and friends describe.
        self._enforce_size_ceiling(export_mime, len(data))
        return data, content_type, export_mime

    def _enforce_size_ceiling(self, content_type: str, size: int | None) -> None:
        """Raise when ``size`` is over the ceiling. A ``None`` size decides nothing.

        ``None`` is NOT a pass: it means the metadata does not carry the size,
        which is the normal state of every Google-native file. The caller's
        post-transfer check is what covers that case, so this one simply has
        nothing to say.
        """
        if size is None:
            return
        limit = self._max_bytes_for(content_type)
        if size > limit:
            raise ContentTooLarge(size=size, limit=limit, content_type=content_type)

    async def _fail_unsupported(
        self, state: DriveFileState, file: DriveFile, exc: UnsupportedNativeMime
    ) -> None:
        """Create the source already ``failed`` instead of ingesting an empty doc.

        The Admin needs to see WHICH file and WHY. The alternative — skipping it
        — is invisible: nothing in the product would ever say that a file in a
        linked folder is not in the corpus.

        Nothing is enqueued and nothing is written to S3: enqueuing a job for an
        object that was never written would leave the row ``queued`` forever,
        indistinguishable from a slow queue.

        The file state goes to ``ingested`` and not ``pending``. ``ingested``
        already means "the engine handed this off", not "ingestion succeeded" —
        the ordinary path sets it before the ingest job even runs. Leaving it
        ``pending`` would burn one slot of the ceiling on every run retrying an
        export that does not exist. The published status is ``ingestion_error``
        either way, because the projection reads ``sources.status`` (tasks §0.1).

        AND IT IS WRITTEN FOR AN ALREADY-INGESTED FILE TOO (review C-5), for the
        same reason and by the same helper as ``_fail_drive_fetch``: a document
        that somebody converts to a native type without an export cannot stay
        ``completed``, because the indexed bytes no longer correspond to what is
        in Drive and nothing in the product would say so.
        """
        filename = sanitize_filename(file.name)
        source_id = state.source_id or self._new_source_id()
        config = self._build_config(state, file, filename, file.mime_type)
        config["error"] = str(exc)
        if state.source_id is None:
            await self._source_writer.create_source(
                org_id=state.org_id,
                collection_id=state.collection_id,
                source_id=source_id,
                name=file.name,
                storage_key=None,
                config=config,
                status="failed",
            )
        else:
            await self._mark_source_failed(state, source_id, str(exc))
        logger.warning(
            "drive_sync_unsupported_native_mime: %s (file_id=%s) — la fuente queda failed",
            exc,
            file.file_id,
        )
        await self._emit(
            self._event(
                "export_unsupported",
                state.org_id,
                collection_id=state.collection_id,
                file_id=state.file_id,
                source_id=source_id,
                message=str(exc),
                mime_type=file.mime_type,
                **self._file_name(state, file),
            )
        )
        await self._repository.upsert_file_state(
            replace(state, state="ingested", source_id=source_id, export_mime=None)
        )

    async def _fail_too_large(
        self, state: DriveFileState, file: DriveFile, exc: ContentTooLarge
    ) -> None:
        """Refuse the file TERMINALLY instead of leaving it pending (review C-2).

        Terminal is the whole point. Leaving the row ``pending`` is what turned
        one oversized file into an OOM loop: ``_SELECT_PENDING`` orders by
        ``last_seen_at``, so the file that just killed the worker is first in
        line on the next tick, for ever. Nothing about its size improves by
        asking again.

        Same shape as ``_fail_unsupported`` — no S3 object and no queue job,
        because enqueuing for an object that was never written leaves the row
        ``queued`` for ever, indistinguishable from a slow queue.
        """
        filename = sanitize_filename(file.name)
        source_id = state.source_id or self._new_source_id()
        config = self._build_config(state, file, filename, file.mime_type)
        config["error"] = f"{DRIVE_TOO_LARGE_FAILURE_PREFIX}{exc}"
        if state.source_id is None:
            await self._source_writer.create_source(
                org_id=state.org_id,
                collection_id=state.collection_id,
                source_id=source_id,
                name=file.name,
                storage_key=None,
                config=config,
                status="failed",
            )
        else:
            await self._mark_source_failed(state, source_id, config["error"])
        logger.warning(
            "drive_sync_content_too_large: %s (file_id=%s) — la fuente queda failed",
            exc,
            file.file_id,
        )
        await self._emit(
            self._event(
                "too_large",
                state.org_id,
                collection_id=state.collection_id,
                file_id=state.file_id,
                source_id=source_id,
                message=config["error"],
                size=exc.size,
                limit=exc.limit,
                **self._file_name(state, file),
            )
        )
        await self._repository.upsert_file_state(
            replace(state, state="ingested", source_id=source_id, export_mime=None)
        )

    def _display_name(self, file: DriveFile, export_mime: str | None) -> str:
        """The name a human sees, with the export's extension when there is one.

        A Google Doc carries no extension in Drive. Without adding it the source
        shows up as ``Acta de reunion`` — and the extension is exactly the datum
        a human uses to tell whether the file in the list is the one they know.

        NOT sanitized, and that is the point of having two functions: this one
        feeds ``sources.name`` (a label, which is where the collision suffix
        lands) while ``_storage_filename`` feeds the raw key and
        ``config.filename``. Conflating them would push ``" (2)"`` — a space and
        two parentheses — into the S3 key, and the key contract
        (``build_raw_storage_key`` MUST receive the sanitized basename) is what
        keeps the DELETE purge and the ingest worker pointing at the same object.
        """
        name = file.name
        if export_mime is None:
            return name
        suffix = _EXPORT_EXTENSIONS.get(export_mime, "")
        if suffix and not name.lower().endswith(suffix):
            return f"{name}{suffix}"
        return name

    def _storage_filename(self, file: DriveFile, export_mime: str | None) -> str:
        """The sanitized basename the raw object is stored under.

        Two Drive files with the same name never collide in S3 anyway — the key
        carries the ``source_id`` — so the display suffix has no business here.
        """
        return sanitize_filename(self._display_name(file, export_mime))

    def _build_config(
        self, state: DriveFileState, file: DriveFile, name: str, content_type: str
    ) -> dict[str, Any]:
        """The ``config`` jsonb of a sync-created source.

        ``filename`` and ``content_type`` are NOT decoration: the ingest worker
        reads both out of ``config`` to pick a parser and to derive the legacy
        key fallback. A Drive source without them would reach the pipeline as
        ``application/octet-stream`` named ``document``.
        """
        return {
            "type": _SOURCE_TYPE,
            "folder_id": file.parents[0] if file.parents else "",
            "file_id": file.file_id,
            "drive_id": state.drive_id,
            "relative_path": state.relative_path,
            "filename": name,
            "content_type": content_type,
        }

    # ------------------------------------------------------- attribution -- #

    async def _attribute(
        self, org_id: str, file: DriveFile, *, use_cache: bool = True
    ) -> _Attribution | None:
        """Walk up to the linked ancestor folder, or return None.

        ``use_cache=False`` RESOLVES THE WHOLE CHAIN AGAINST THE API, and it is a
        precondition of the automatic lift, not a tuning knob (D26). A folder
        that was re-parented under another sensitivity keeps resolving to its old
        collection in ``drive_folder_map`` until something invalidates it; a lift
        that believed that entry would restore a Confidential document as Publico
        interno. It is the ONE way this cycle can over-expose a document.
        The walk still writes what it learns, so the run that refuses the lift
        also repairs the stale entry for everybody else.

        THE WALK CANNOT STOP AT THE FIRST CACHE HIT, and that is not an
        oversight. The map answers "which collection", but the stored path has
        to start at the LINKED folder's own name (spec
        §ruta-relativa-almacenada-completa), so the walk keeps going until it
        reaches the boundary. What the cache buys is the per-hop
        ``collections`` query, not the walk itself.

        THAT LIMITATION IS STRUCTURAL AND WORTH NAMING: ``drive_folder_map`` has
        no name (or path-prefix) column, so "cache the map so ancestors resolve
        only for unknown parents" and "store the complete relative path" cannot
        both be served from the cache alone. Within one run the names cost one
        ``files.get`` per distinct folder thanks to the memo below; across runs
        they are fetched again.

        The BOUNDARY is marked in the map by ``parent_folder_id IS NULL``: the
        linked folder maps to itself with no edge upward, which is what lets a
        later walk stop without asking ``collections`` again.
        """
        if not file.parents:
            return None

        segments = [file.name]
        walked: list[tuple[str, str | None]] = []
        folder_id: str | None = file.parents[0]
        collection_id: str | None = None

        for _ in range(self._max_ancestor_hops):
            if folder_id is None:
                break
            info = await self._folder_info(folder_id)
            segments.append(info.name)

            mapping = (
                await self._repository.get_folder_mapping(org_id, folder_id) if use_cache else None
            )
            if mapping is not None:
                collection_id = mapping.collection_id
                if mapping.parent_folder_id is None:
                    break
                folder_id = mapping.parent_folder_id
                continue

            linked = await self._repository.find_collection_for_linked_folder(org_id, folder_id)
            if linked is not None:
                collection_id = linked
                walked.append((folder_id, None))
                break

            walked.append((folder_id, info.parent_folder_id))
            folder_id = info.parent_folder_id
        else:
            # Hops exhausted WITHOUT reaching the boundary. Even when a cache hit
            # already named a collection, the path is incomplete, so the file is
            # treated as unattributed rather than stored with a truncated path.
            collection_id = None

        if collection_id is None:
            return None

        for cached_folder_id, parent_folder_id in walked:
            await self._repository.upsert_folder_mapping(
                DriveFolderMapping(
                    org_id=org_id,
                    folder_id=cached_folder_id,
                    collection_id=collection_id,
                    parent_folder_id=parent_folder_id,
                )
            )
        return _Attribution(
            collection_id=collection_id,
            relative_path="/".join(reversed(segments)),
        )

    async def _folder_info(self, folder_id: str) -> _FolderInfo:
        """Name and parent of a folder, memoized for the CURRENT RUN ONLY.

        Run-scoped and not longer-lived on purpose: a folder's name and parent
        are exactly what a move changes, and a memo that outlived the run would
        be the stale-ancestor hazard that D26 names as the ONE way the automatic
        lift can over-expose a document.
        """
        cached = self._folder_cache.get(folder_id)
        if cached is not None:
            return cached
        item = await self._drive.get_file(folder_id)
        info = _FolderInfo(
            name=item.name,
            parent_folder_id=item.parents[0] if item.parents else None,
        )
        self._folder_cache[folder_id] = info
        return info

    # ------------------------------------------------------------ seams --- #

    async def _on_removed_signal(self, org_id: str, drive_id: str, file_id: str) -> None:
        """``removed=True`` is AMBIGUOUS — deleted, trashed, or access lost (D10).

        The feed carries the signal and no verdict, so the verdict is asked for:
        one ``files.get``, whose FAILURE MODE is the answer. A 404 is the only
        branch that cuts content; a 403 records that we lost access and writes
        nothing else; anything else is indeterminate and postpones the decision.

        An untracked file is not a decision at all — it returns before the
        network call, which also keeps a big shared unit from paying one
        ``files.get`` per change on files that live outside every linked folder.
        """
        existing = await self._repository.get_file_state(org_id, drive_id, file_id)
        if existing is None:
            return
        if existing.state not in LIVE_STATES:
            # `tombstoned`: a human deleted that source. The feed MUST NOT
            # resurrect it, and it MUST NOT re-decide anything about it either.
            return

        try:
            file = await self._drive.get_file(file_id)
        except DriveError as exc:
            await self._apply_removed_verdict(existing, exc)
            return

        # HTTP 200 — the file is still readable, so `removed` meant it left THIS
        # corpus, not that it vanished. Two very different reasons, and telling
        # them apart is what `trashed` is for (no artifact of the cycle norms it,
        # so the decision is recorded here):
        #
        # - IN THE BIN: a person deleted it. It still answers `files.get`, but
        #   re-attributing it would resolve to the SAME folder and re-ingest it —
        #   sending something to the bin would keep it in the corpus, the exact
        #   opposite of what the person did. It is treated as the 404 is, which
        #   is what makes it reversible: the raw copy stays, and restoring it in
        #   Drive brings it back through the feed.
        # - MOVED OUT of the unit: no disappearance to act on, and no longer in
        #   the governed folder either. Re-attribution decides, exactly as for
        #   any other move (design, diagram 3, branch `else 200`). Without this
        #   the document would stay `ingested` and answering queries forever.
        if file.trashed:
            if not await self._cut_chunks(existing, file):
                await self._defer_for_in_flight_job(
                    existing, "la salida del corpus por papelera", file
                )
                return
            # THE SECOND CALL SITE OF `removed_in_drive` (tasks 0.3). This
            # branch writes `REMOVED_STATE` on its own, without going through
            # the verdict, so without its own emission that transition would
            # have no event at all.
            await self._emit(
                self._event(
                    "removed_in_drive",
                    existing.org_id,
                    collection_id=existing.collection_id,
                    file_id=existing.file_id,
                    source_id=existing.source_id,
                    # Copy fija y declarada en el mismo modulo que la de los tres
                    # veredictos: esta rama NUNCA publico texto de Drive, pero
                    # dejarla suelta dejaba la copia publicada en dos lugares.
                    message=TRASHED_DIAGNOSTIC,
                    **self._file_name(existing, file),
                )
            )
            await self._repository.upsert_file_state(replace(existing, state=REMOVED_STATE))
            logger.info(
                "drive_sync_file_trashed: file_id=%s sale del corpus; la copia cruda se conserva",
                file_id,
            )
            return
        await self._record_intention(org_id, drive_id, file)

    async def _apply_removed_verdict(
        self, existing: DriveFileState, error: DriveError, file: DriveFile | None = None
    ) -> None:
        """Act on the three-way verdict, and on exactly one of the three.

        ``file`` is present only when the verdict comes from a DISPATCH whose
        ``get_file`` succeeded; from the feed there is no file, and the events
        take the name from the state row.
        """
        verdict = classify_removed_signal(error)
        if verdict.defers_the_run:
            await self._hold_undetermined(existing, error, file)
            return

        if verdict.cuts_content and not await self._cut_chunks(existing, file):
            # Same window as the suspension (C-6): the row says `ingested`
            # because the job was HANDED OFF, not because it finished. Writing
            # `removed` now and letting the job index the chunks afterwards is
            # how a document Drive says is gone keeps answering queries.
            await self._defer_for_in_flight_job(existing, "el corte por desaparicion", file)
            return
        if verdict.next_state is not None:
            # ONE function, THREE verdicts, and exactly one of the three is
            # acted on -- which is why the code is derived from the verdict here
            # instead of being emitted by three separate call sites. The design
            # table lined 7 codes up against 6 symbols and was off by one row;
            # the tree says the removal family lives in this `def`.
            code = "removed_in_drive" if verdict.cuts_content else "access_lost"
            # LOGGED, NOT PUBLISHED, same as the branch above: `str(error)`
            # carries Google's response body verbatim and `message` reaches
            # every caller scoped to the collection.
            logger.warning(
                "drive_sync_removed_verdict: %s para file_id=%s — %s",
                code,
                existing.file_id,
                error,
            )
            await self._emit(
                self._event(
                    code,
                    existing.org_id,
                    collection_id=existing.collection_id,
                    file_id=existing.file_id,
                    source_id=existing.source_id,
                    message=REMOVAL_DIAGNOSTICS[code],
                    **self._file_name(existing, file),
                )
            )
            await self._repository.upsert_file_state(replace(existing, state=verdict.next_state))

    # ------------------------------------------------------- isolation -- #

    async def _on_own_fetch_failure(
        self, org_id: str, drive_id: str, file_id: str, error: DriveError
    ) -> None:
        """The file's own ``get_file`` failed: the ``fetch`` row of the isolation matrix.

        The tracked lookup is a repository read done only AFTER the Drive call
        failed, so the ordinary path pays nothing for it. A tracked live file
        keeps going through the removal verdict: its own 404 IS the file being
        gone. A tombstone is not re-decided. An untracked file holds on a
        transient error and is isolated on any other one.
        """
        existing = await self._repository.get_file_state(org_id, drive_id, file_id)
        if existing is None:
            if isinstance(error, DriveUnavailable):
                self._hold(org_id, drive_id, file_id, "fetch", error)
                return
            await self._isolate(org_id, file_id, "fetch", error)
            return
        if existing.state not in LIVE_STATES:
            return
        await self._apply_removed_verdict(existing, error)

    async def _on_attribution_failure(
        self,
        org_id: str,
        drive_id: str,
        existing: DriveFileState | None,
        file: DriveFile,
        error: DriveError,
    ) -> None:
        """``_attribute`` failed: the ``attribution`` row of the isolation matrix.

        A TRACKED LIVE FILE IS NEVER CUT HERE (D3). A 404 on a PARENT folder
        says nothing about the file itself; the removal verdict would read it
        as GONE and take a live document out of retrieval (R1). It is held as
        undetermined instead, and decided by a later run.
        """
        if existing is None:
            if isinstance(error, DriveUnavailable):
                self._hold(org_id, drive_id, file.file_id, "attribution", error)
                return
            await self._isolate(org_id, file.file_id, "attribution", error, file)
            return
        if existing.state not in LIVE_STATES:
            await self._route_tracked_file(existing, None, file)
            return
        await self._hold_undetermined(existing, error, file)
        self._hold(org_id, drive_id, file.file_id, "attribution", error)

    def _hold(
        self, org_id: str, drive_id: str, file_id: str, stage: str, error: DriveError
    ) -> None:
        """Keep the cursor where it is, so the same change comes back next run (D6)."""
        self._cursor_deferred = True
        logger.warning(
            "drive_sync_change_deferred: el cambio queda retenido y la corrida siguiente lo "
            "vuelve a ver. org_id=%s drive_id=%s file_id=%s stage=%s error_class=%s error=%s",
            org_id,
            drive_id,
            file_id,
            stage,
            type(error).__name__,
            error,
        )

    async def _isolate(
        self,
        org_id: str,
        file_id: str,
        stage: str,
        error: DriveError,
        file: DriveFile | None = None,
    ) -> None:
        """Drop ONE change and let the run go on: ``change_isolated``, and the cursor advances.

        THE MESSAGE IS THE CLOSED-SET DIAGNOSTIC OF THE STAGE, NEVER
        ``str(error)``: the typed Drive error carries up to 300 bytes of
        Google's body, and ``message`` is published. The full error goes to the
        ERROR line below, which only the server log sees.

        No ``collection_id``: attribution is exactly what is unknown, so the
        event lands in the bucket with no collection. The file comes back with
        its next change in Drive.
        """
        logger.error(
            "drive_sync_change_isolated: el cambio se omite hasta que el archivo vuelva a "
            "cambiar en Drive. org_id=%s file_id=%s stage=%s error=%s",
            org_id,
            file_id,
            stage,
            error,
        )
        name = {"file_name": file.name} if file is not None and file.name else {}
        await self._emit(
            self._event(
                "change_isolated",
                org_id,
                file_id=file_id,
                message=ISOLATION_DIAGNOSTICS[stage],
                stage=stage,
                error_class=type(error).__name__,
                **name,
            )
        )
        self._isolated += 1

    async def _hold_undetermined(
        self, existing: DriveFileState, error: DriveError, file: DriveFile | None = None
    ) -> None:
        """Postpone the decision about a tracked file: ``undetermined``, touch, hold.

        Extracted from ``_apply_removed_verdict`` (design D4) because a failed
        ATTRIBUTION of a tracked file lands here too (D3): sharing one body is
        what keeps the closed-set message and the touch from drifting apart.
        """
        self._cursor_deferred = True
        # THE ONE THING AN UNDETERMINED VERDICT DOES WRITE, AND WHY IT IS NOT
        # "nothing" (review finding C-4). The verdict forbids touching the
        # STATE, not recording that the file was looked at. `_SELECT_PENDING`
        # orders by `last_seen_at`, so a branch that wrote literally nothing
        # left this row first in the pending queue for ever: with a budget of
        # one it consumed the whole tick, every tick, and no other file of
        # the corpus was ever dispatched again. Refreshing the timestamp
        # sends it to the back on its own — the file is still retried, just
        # when its turn comes round, and no attempt counter or migration is
        # needed to get there.
        # THE MESSAGE IS THE CLOSED-SET DIAGNOSTIC, NEVER `str(error)`. The
        # typed Drive error carries up to 300 bytes VERBATIM of Google's
        # response body (`HttpDriveAdapter._translate`), and this field is
        # published with no transformation to any caller that has the
        # collection in its resolved set -- no named permission, no admin
        # role. `REMOVAL_DIAGNOSTICS` carries the full reasoning; the raw
        # error goes to the `logger.warning` below, which is where an
        # operator debugging one file already looks.
        await self._emit(
            self._event(
                "undetermined",
                existing.org_id,
                collection_id=existing.collection_id,
                file_id=existing.file_id,
                source_id=existing.source_id,
                message=REMOVAL_DIAGNOSTICS["undetermined"],
                **self._file_name(existing, file),
            )
        )
        await self._repository.touch_file_state(
            existing.org_id, existing.drive_id, existing.file_id
        )
        logger.warning(
            "drive_sync_removed_signal_undetermined: %s no contesta por %s; "
            "no se toca el contenido y la decision queda para la corrida siguiente",
            existing.file_id,
            error,
        )

    async def _defer_for_in_flight_job(
        self, state: DriveFileState, reason: str, file: DriveFile | None = None
    ) -> None:
        """Leave the row exactly as it is and make sure the decision comes back.

        Holding the cursor is what turns "postponed" from a figure of speech into
        a fact — the same mechanism an UNDETERMINED verdict uses. Without it the
        drain would advance past the change that asked for the cut and nothing
        would ever raise it again, which is strictly worse than the defect being
        fixed. The timestamp is refreshed for the same fairness reason as C-4.
        """
        self._cursor_deferred = True
        await self._emit(
            self._event(
                "cut_deferred_in_flight",
                state.org_id,
                collection_id=state.collection_id,
                file_id=state.file_id,
                source_id=state.source_id,
                reason=reason,
                **self._file_name(state, file),
            )
        )
        await self._repository.touch_file_state(state.org_id, state.drive_id, state.file_id)
        logger.info(
            "drive_sync_cut_deferred: el job de ingesta todavia no aterrizo, %s se pospone "
            "al tick siguiente. file_id=%s source_id=%s",
            reason,
            state.file_id,
            state.source_id,
        )

    async def _cut_chunks(self, state: DriveFileState, file: DriveFile | None = None) -> bool:
        """Take a document out of retrieval, in BOTH stores and in THIS order.

        Postgres first, OpenSearch second — the same ordering the DELETE
        endpoint uses (D6), so the index purge always happens behind a write
        that RLS already authorised.

        A failure of either half propagates on purpose. It aborts the drain, the
        cursor stays where it was, and the next run sees the same change again.
        The alternative —swallowing it— would leave a document that the state
        machine believes is out of retrieval and that BM25 still answers with:
        the leak family of RISK-001, and invisible.

        The raw object in S3 is NOT touched (R2/D8): the copy is what makes the
        decision reversible, and purging it is exclusively a human action.

        IT IS ALSO THE GATE AGAINST AN IN-FLIGHT INGESTION (review C-6), and it
        lives here rather than in each caller so no future caller can forget it.

        Returns:
            ``True`` when the caller may go on and write the new state, ``False``
            when the whole decision has to wait for the next tick because the
            ingest job this row handed off has not landed. See
            ``DriveSourceWriterPort.is_ingestion_in_flight``.
        """
        if state.source_id is None:
            # Nothing was ever ingested for this file, so there is nothing to
            # cut. Reached by a row that was still `pending` when it disappeared.
            return True
        if await self._source_writer.is_ingestion_in_flight(
            org_id=state.org_id, source_id=state.source_id
        ):
            return False
        archived = await self._source_writer.soft_delete_source_chunks(
            org_id=state.org_id, source_id=state.source_id
        )
        purged = await self._search.delete_by_term(DEFAULT_INDEX, "source_id", state.source_id)
        logger.info(
            "drive_sync_chunks_cut: source_id=%s chunks=%d docs=%d (la copia cruda se conserva)",
            state.source_id,
            archived,
            purged,
        )
        # TWO events and not one with two numbers. Equal counts are the normal
        # case; UNEQUAL counts are the RISK-001 family -- content out of one
        # store and alive in the other -- and a single aggregated code could not
        # express the asymmetry it exists to reveal.
        await self._emit(
            self._event(
                "chunks_archived",
                state.org_id,
                collection_id=state.collection_id,
                file_id=state.file_id,
                source_id=state.source_id,
                archived=archived,
                **self._file_name(state, file),
            ),
            self._event(
                "chunks_purged",
                state.org_id,
                collection_id=state.collection_id,
                file_id=state.file_id,
                source_id=state.source_id,
                purged=purged,
                **self._file_name(state, file),
            ),
        )
        return True

    async def _on_folder_change(self, org_id: str, folder: DriveFile) -> None:
        """A folder in the feed invalidates the attribution it cached.

        The subtree goes too: ``parent_folder_id`` is the edge that makes that
        expressible, and without it a nested file would keep resolving to the
        old collection —and therefore to the old sensitivity— indefinitely.
        Re-resolution is lazy: the next file that names one of these folders
        pays for it.
        """
        await self._repository.invalidate_folder_subtree(org_id, folder.file_id)
        logger.debug("drive_sync_folder_change: org_id=%s folder_id=%s", org_id, folder.file_id)
