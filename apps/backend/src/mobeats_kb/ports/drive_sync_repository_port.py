"""DriveSyncRepositoryPort — persistence contract of the Drive sync state.

Three concerns, one port, because they are always read and written by the same
actor inside the same per-org transaction: the cursor of a corpus, the
folder -> collection map, and the state of each file.

WHY THIS PORT OWNS ITS TRANSACTION AND THE OTHERS DO NOT
--------------------------------------------------------
``SourceRepositoryPort`` receives a connection: its caller is an HTTP request
that already owns a transaction and already set the tenant GUC. The sync has no
request. Its caller is a cron, and the shape the design fixes (D20, tasks 1.14)
is ONE TRANSACTION PER ORG with ``set_config('app.current_org_id', ..., true)``
— the reconciler's two-role dance. Handing the transaction to the caller would
make "did somebody set the GUC?" a convention to remember; here it is the
implementation's own invariant.

``list_cursors`` and ``list_pending_initial_syncs`` are the TWO cross-tenant
reads, and both deliberately take no ``org_id``: their visibility comes from two
narrow Postgres policies granted to ``mobeats_drive_sync``, not from SQL. With
the app role the same calls return zero rows, which is the fail-closed behaviour
the spec asks for.

They are two because a folder that never completed its initial sync has no
cursor at all, so the first read cannot see it (review C-1).

The state names here are the INTERNAL ones (tasks §0.1). The closed set the API
publishes (``SyncStatus``) is a projection of these, resolved in the response
serializer — not a rename.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from datetime import datetime

# The internal file states. Kept here, next to the contract that carries them,
# so a caller can validate without importing infrastructure or re-typing the
# literals. Mirrors the CHECK constraint of ``drive_file_state``.
FILE_STATES: tuple[str, ...] = (
    "pending",
    "ingested",
    "suspended",
    "removed",
    "access_lost",
    "tombstoned",
)

# The folder-level states (D23). Spanish because the spec names them and the
# spec is authoritative over state names; the file states are English because
# the spec does not name them. The mix is declared, not accidental.
FOLDER_SYNC_STATES: tuple[str, ...] = ("pendiente", "listando", "activa")


class CorpusLockUnavailable(Exception):
    """Somebody else is draining this corpus right now.

    NOT an error of the run: D21 makes the cursor row the natural mutex, so
    finding it taken means the system is behaving. The caller decides what to
    do — the cron skips (it will tick again), the initial sync RETRIES within a
    bounded budget (D24), because dropping it silently returns exactly the
    problem the enqueue solves.
    """


@dataclass(frozen=True, slots=True)
class DriveSyncCursor:
    """Where the change feed of one corpus stands, for one tenant.

    It used to carry ``last_dispatched_at`` and ``consecutive_failures`` too.
    Both were RETIRED (design D6 of ``drive-sync-event-log``): they were
    declared, read and reset to zero, and never written or incremented, so the
    only value the "health" counter could ever report was "fine". The event log
    answers both questions better and with history — consecutive failures is a
    ``count(*)`` over ``drive_sync_runs`` since the last ``ok``, and the last
    dispatch is a ``max(occurred_at)`` over ``code = 'dispatched'``.
    """

    org_id: str
    drive_id: str
    page_token: str
    last_drained_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class DriveFolderMapping:
    """One resolved edge of the ancestor cache.

    ``parent_folder_id`` is what lets a moved folder invalidate its cached
    descendants. Without the edge, a nested file keeps resolving to the old
    collection — and therefore to the old sensitivity — indefinitely.
    """

    org_id: str
    folder_id: str
    collection_id: str
    parent_folder_id: str | None = None


@dataclass(frozen=True, slots=True)
class DriveFileState:
    """The row of the per-file state machine.

    ``source_id`` is None while the row is ``pending``: the intention is written
    by the drain stage before the source exists (D15).

    ``suspended_from_collection_id`` records where the document came FROM. A
    suspension never mutates ``sources.collection_id`` (that would be the
    automatic reclassification M2, out of scope), so the lift has to compare
    against something, and this is it.

    ``relative_path`` is stored COMPLETE, classified first segment included
    (D19). The trimming happens in the response serializer, because other
    readers consume the same row.
    """

    org_id: str
    drive_id: str
    file_id: str
    collection_id: str
    state: str
    relative_path: str = ""
    source_id: str | None = None
    content_hash: str | None = None
    export_mime: str | None = None
    suspended_from_collection_id: str | None = None


class DriveSyncRepositoryPort(abc.ABC):
    """Abstract persistence of the Drive sync state."""

    @abc.abstractmethod
    async def list_cursors(self) -> list[DriveSyncCursor]:
        """Every cursor the caller's role is allowed to see.

        Cross-tenant ONLY for ``mobeats_drive_sync``; zero rows for any other
        role, because the tenant policy has no GUC to match against.
        """
        ...

    @abc.abstractmethod
    async def list_pending_initial_syncs(self) -> list[tuple[str, str]]:
        """``(org_id, collection_id)`` of every linked folder still ``pendiente``.

        THE SECOND CROSS-TENANT READ, and it exists because the first one cannot
        answer this question (review C-1). ``list_cursors`` finds corpora that
        already have a cursor, and a corpus only gets one when
        ``run_initial_sync`` runs. A folder that never completed its first sync
        therefore has NO cursor and is invisible to the sweep — which is exactly
        the folder that needs rescuing, and the state the ordinary rollout
        produces: link with ``DRIVE_SYNC_ENABLED`` off (identity persisted,
        ``pendiente``, nothing enqueued), then turn the flag on.

        Takes no ``org_id`` for the same reason ``list_cursors`` does not: its
        visibility comes from the narrow Postgres policy granted to
        ``mobeats_drive_sync`` (``drive_sync_read_pending_folders``), which is
        restricted BY ROW to ``pendiente`` folders with resolved identity and BY
        COLUMN to four ids. With the app role the same call returns zero rows.
        """
        ...

    @abc.abstractmethod
    async def get_cursor(self, org_id: str, drive_id: str) -> DriveSyncCursor | None:
        """The cursor of one corpus, read inside that org's transaction."""
        ...

    @abc.abstractmethod
    async def create_cursor_if_absent(self, org_id: str, drive_id: str, page_token: str) -> bool:
        """Insert the cursor only if it is not already there. Returns whether it inserted.

        Never overwrites an existing token: doing so would silently discard every
        change since the previous run. An overlap is absorbed by the hash dedupe;
        a hole is never detected (D23).
        """
        ...

    @abc.abstractmethod
    async def advance_cursor(self, org_id: str, drive_id: str, page_token: str) -> None:
        """Move the cursor forward after a SUCCESSFUL drain."""
        ...

    @abc.abstractmethod
    async def acquire_corpus_lock(self, org_id: str, drive_id: str) -> None:
        """Take the corpus mutex for the DRAIN stage only (D21).

        The lock deliberately does NOT cover dispatch: downloads, exports and
        ``put_object`` take minutes, and a lock that spanned them would turn
        D24's retry window from seconds into minutes — no reasonable retry
        budget covers that.

        Raises:
            CorpusLockUnavailable: another run holds it.
        """
        ...

    @abc.abstractmethod
    async def release_corpus_lock(self, org_id: str, drive_id: str) -> None:
        """Release the corpus mutex. Idempotent: releasing twice is not an error."""
        ...

    @abc.abstractmethod
    async def upsert_folder_mapping(self, mapping: DriveFolderMapping) -> None:
        """Insert or refresh one folder -> collection edge."""
        ...

    @abc.abstractmethod
    async def get_folder_mapping(self, org_id: str, folder_id: str) -> DriveFolderMapping | None:
        """The cached resolution of a folder, or None when it was never resolved."""
        ...

    @abc.abstractmethod
    async def invalidate_folder_subtree(self, org_id: str, folder_id: str) -> None:
        """Drop the cached resolution of a folder AND of everything under it.

        Called for ANY folder event in the feed, not only for a detected move:
        the feed does not say what changed, and telling a move from a rename
        would cost a ``files.get`` per folder event to save a lazy
        re-resolution that is already cheap. Conservative in the right
        direction — the expensive mistake is the STALE entry, because it
        resolves a document to a sensitivity it no longer has.

        ``parent_folder_id`` is the edge that makes "everything under it"
        expressible at all.
        """
        ...

    @abc.abstractmethod
    async def find_collection_for_linked_folder(self, org_id: str, folder_id: str) -> str | None:
        """The collection whose ``drive_folder_id`` IS this folder, or None.

        This is the STOP condition of the ancestor walk, and it is deliberately
        a different question from ``get_folder_mapping``: the map answers "which
        collection does this folder resolve to" (cache, populated by previous
        walks), while this one answers "is this folder itself a linked one"
        (truth, read from ``collections``). Collapsing them would let a stale
        cache entry define the corpus boundary.
        """
        ...

    @abc.abstractmethod
    async def get_linked_folder_of_collection(
        self, org_id: str, collection_id: str
    ) -> tuple[str, str] | None:
        """``(drive_id, folder_id)`` of a linked collection, or None.

        None covers BOTH "never linked" and D13's *linked legacy* state
        (``drive_link IS NOT NULL AND drive_id IS NULL``), and collapsing them
        here is deliberate: for the sync engine they are the same fact — there
        is no resolved folder identity to list. Re-saving the link is what
        resolves it, and that path already exists.
        """
        ...

    @abc.abstractmethod
    async def set_folder_sync_state(self, org_id: str, collection_id: str, state: str) -> None:
        """Move a linked folder between ``pendiente`` / ``listando`` / ``activa``.

        Folder-level state exists, file-level "initial in progress" does not: a
        ``pending`` row written by the initial sync is INDISTINGUISHABLE from
        one written by the feed, and keeping them distinguishable would be
        redundant state free to desynchronize.
        """
        ...

    @abc.abstractmethod
    async def upsert_file_state(self, state: DriveFileState) -> None:
        """Insert or update the state of one file, keyed by ``(org, drive, file)``."""
        ...

    @abc.abstractmethod
    async def get_file_state(
        self, org_id: str, drive_id: str, file_id: str
    ) -> DriveFileState | None:
        """The state of one file, or None when it was never seen."""
        ...

    @abc.abstractmethod
    async def touch_file_state(self, org_id: str, drive_id: str, file_id: str) -> None:
        """Refresh ``last_seen_at`` WITHOUT changing a single other column.

        It exists for the one branch that must record "we looked at this file
        and decided nothing": an UNDETERMINED verdict. Writing no row at all
        looks harmless and is not — ``list_pending_file_states`` orders by
        ``last_seen_at``, so a file that never gets touched stays FIRST in the
        pending queue for ever and consumes the whole dispatch budget on every
        tick, starving every other file of the corpus.

        Deliberately not expressed as ``upsert_file_state(existing)``: that
        would write back a row read before the network call, so any concurrent
        change to it would be silently reverted. Refreshing one timestamp
        cannot clobber anything.
        """
        ...

    @abc.abstractmethod
    async def list_pending_file_states(
        self, org_id: str, drive_id: str, limit: int
    ) -> list[DriveFileState]:
        """The files waiting to be dispatched, bounded (D15/D16).

        Ordered by ``last_seen_at`` so the oldest intention goes first. That
        ordering is what makes ``touch_file_state`` a fairness mechanism rather
        than bookkeeping.
        """
        ...
