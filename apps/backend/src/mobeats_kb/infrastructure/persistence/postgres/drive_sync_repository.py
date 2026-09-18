"""SQLAlchemy implementation of ``DriveSyncRepositoryPort``.

INFRA-ONLY. Imports sqlalchemy; MUST NOT be imported from domain/, application/
or ports/.

ONE TRANSACTION PER ORG, WITH THE GUC SET LOCAL
------------------------------------------------
Every tenant-scoped method here opens its own transaction and sets
``app.current_org_id`` with ``set_config(..., true)`` — SET LOCAL semantics, so
Postgres discards it at COMMIT/ROLLBACK and a reused pooled connection cannot
inherit the previous tenant (guard R7). A session-global ``SET`` here would
reintroduce exactly the cross-tenant leak the whole RLS design exists to close.

The GUC is an invariant of this class rather than a convention its callers have
to remember, because the caller is a cron that loops over tenants: "did somebody
set the GUC before this statement?" is precisely the question that must not have
to be asked once per loop iteration.

THE TWO CROSS-TENANT READS
---------------------------
``list_cursors`` and ``list_pending_initial_syncs`` run with NO GUC on purpose.
Their visibility comes from two narrow Postgres policies granted only to
``mobeats_drive_sync``: ``drive_sync_read_cursors`` (D20) and
``drive_sync_read_pending_folders`` (review C-1). Constructed with the app
engine, the very same statements return zero rows — the power is in the role, not
in the SQL. That is what keeps a bug in this module from becoming a cross-tenant
read of content.

They are two and not one because the second question cannot be derived from the
first: the cursor of a corpus is created BY the initial sync, so a folder that
never completed one has no cursor and is invisible to ``list_cursors`` — which is
precisely the folder that needs rescuing.

WRITES STAY SCOPED EVEN FOR THE SWEEP ROLE
-------------------------------------------
``tenant_isolation_*`` carries no ``TO`` clause, so it applies to
``mobeats_drive_sync`` as well: its ``WITH CHECK`` refuses any insert or update
that is not inside a named org. A wrong ``WHERE`` in this file cannot write
outside the org the transaction named.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from mobeats_kb.ports.drive_sync_repository_port import (
    CorpusLockUnavailable,
    DriveFileState,
    DriveFolderMapping,
    DriveSyncCursor,
    DriveSyncRepositoryPort,
)

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager as AsyncContextManager

    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

_SET_ORG = sa.text("SELECT set_config('app.current_org_id', :org, true)")

_CURSOR_COLUMNS = (
    "org_id::text AS org_id, drive_id, page_token, last_drained_at, "
    "last_dispatched_at, consecutive_failures"
)

# noqa S608 below: the ONLY interpolated value is `_CURSOR_COLUMNS`, a module
# constant. Every runtime value travels as a bound parameter, never as text.
_SELECT_ALL_CURSORS = sa.text(
    f"SELECT {_CURSOR_COLUMNS} FROM drive_sync_cursor ORDER BY drive_id"  # noqa: S608
)

_SELECT_CURSOR = sa.text(
    f"SELECT {_CURSOR_COLUMNS} FROM drive_sync_cursor WHERE drive_id = :drive_id"  # noqa: S608
)

# ON CONFLICT DO NOTHING is the whole point (D23): the token is taken BEFORE the
# initial listing, and a second trigger must NOT move it backwards or forwards.
_INSERT_CURSOR = sa.text(
    """
    INSERT INTO drive_sync_cursor (org_id, drive_id, page_token)
    VALUES (CAST(:org_id AS uuid), :drive_id, :page_token)
    ON CONFLICT (org_id, drive_id) DO NOTHING
    """
)

_ADVANCE_CURSOR = sa.text(
    """
    UPDATE drive_sync_cursor
       SET page_token = :page_token,
           last_drained_at = now(),
           consecutive_failures = 0
     WHERE drive_id = :drive_id
    """
)

# D21: the cursor ROW is the natural mutex — nobody can drain a corpus without
# taking it, with the same `FOR UPDATE` pattern the repo already uses in fence B.
# NOWAIT rather than a wait: both callers are better off being told immediately.
# The cron will tick again, and the initial sync has its own bounded retry budget
# with backoff (D24); blocking here would only convert a fast "busy" into a slow
# one while holding a connection.
_LOCK_CURSOR = sa.text(
    "SELECT drive_id FROM drive_sync_cursor WHERE drive_id = :drive_id FOR UPDATE NOWAIT"
)

# WHAT THE ROW LOCK CANNOT DO, AND WHY THIS EXISTS (2.42, cluster-D finding 26).
#
# `FOR UPDATE` matching ZERO rows SUCCEEDS. So on the very first run of a corpus
# — before any cursor row exists — the mutex simply is not there: two initial
# syncs both "take" it and both list the same folder. That is the one moment the
# lock is most needed, because the initial listing is the expensive part.
#
# The row lock stays the mechanism (D21); this is the stand-in for the window in
# which the row it locks does not exist yet. It is a TRANSACTION-scoped advisory
# lock, so it lives and dies with exactly the same transaction as the row lock —
# there is no second thing to remember to release.
#
# The key is built in SQL out of two `hashtext` calls instead of a magic number:
# the first namespaces this lock against every other advisory-lock user in the
# database, the second names the corpus. A hash collision in the second half
# would make two unrelated corpora refuse each other for one tick, which is the
# cheap direction to be wrong in.
_TRY_CORPUS_ADVISORY_LOCK = sa.text(
    "SELECT pg_try_advisory_xact_lock(hashtext('drive_sync_corpus_lock'), hashtext(:key))"
)

# The ceiling on how long the lock can be HELD, which is a different question
# from how long a caller waits for it — and the one D24 conflated when it said a
# `lock_timeout` "impide que alguien lo retenga sin techo". `lock_timeout` bounds
# waiting, never holding.
#
# The lock transaction is IDLE for the whole drain: the feed, the downloads and
# the exports all travel on other connections. So the GUC that describes this
# risk is `idle_in_transaction_session_timeout`, and the case it covers is NOT
# the one arq already covers. A SIGKILLed worker drops its TCP connection and
# Postgres rolls back by itself; a worker that loses the NETWORK leaves the
# backend `idle in transaction`, holding the cursor row until a keepalive reaps
# it — which can be hours.
#
# 15 minutes: comfortably above the cron's own 600 s timeout, so it can only
# fire after arq has already given up on the run it would be reaping. That
# relationship is pinned by
# `test_the_corpus_lock_cannot_outlive_the_cron_that_holds_it`; the number on its
# own is not load-bearing.
_LOCK_HOLD_TIMEOUT_MS = 900_000

_SET_LOCK_HOLD_TIMEOUT = sa.text(
    "SELECT set_config('idle_in_transaction_session_timeout', :ms, true)"
)

# 55P03 = lock_not_available. This is the ONE code that means "somebody else is
# draining", and it is matched by code, never by message text.
_LOCK_NOT_AVAILABLE = "55P03"

# The STOP condition of the ancestor walk. Reads `collections`, not the cache:
# the cache says where a folder resolved LAST time, this says which folders are
# linked RIGHT NOW. RLS scopes it to the org named by the transaction's GUC.
#
# THIS QUERY DECIDES A SENSITIVITY, so `LIMIT 1` without an `ORDER BY` was not a
# style question (review RISK-004): with the same folder linked to two
# collections, which audience a file ended up in was whatever the planner
# returned first — not reproducible, and not a bug anybody could file. The real
# fix is the partial unique index `ux_collections_drive_folder`
# (`b1c2d3e4f5a6`), which makes that state impossible; the `ORDER BY` stays as
# defence in depth, so the answer is still deterministic if the index is ever
# dropped.
_SELECT_LINKED_COLLECTION = sa.text(
    "SELECT id::text AS id FROM collections WHERE drive_folder_id = :folder_id ORDER BY id LIMIT 1"
)

_UPSERT_FOLDER_MAP = sa.text(
    """
    INSERT INTO drive_folder_map (org_id, folder_id, collection_id, parent_folder_id)
    VALUES (CAST(:org_id AS uuid), :folder_id, CAST(:collection_id AS uuid), :parent_folder_id)
    ON CONFLICT (org_id, folder_id) DO UPDATE
       SET collection_id    = EXCLUDED.collection_id,
           parent_folder_id = EXCLUDED.parent_folder_id,
           resolved_at      = now()
    """
)

_SELECT_FOLDER_MAP = sa.text(
    """
    SELECT org_id::text AS org_id, folder_id, collection_id::text AS collection_id,
           parent_folder_id
      FROM drive_folder_map
     WHERE folder_id = :folder_id
    """
)

# `UNION` and not `UNION ALL` on purpose: Drive should not produce a folder
# cycle, but the recursion is driven by data we do not control, and `UNION`
# deduplicates, so a cycle terminates instead of spinning forever inside a
# transaction that holds a lock.
#
# PUBLIC, and it is the only statement in this module that is (review C-3). The
# `PUT` that re-points a link has to invalidate the old and the new subtree
# inside the transaction that persists the identity, and it owns its own
# connection so it cannot go through this class. Exporting the statement keeps
# ONE definition of "drop this folder and everything under it": a second copy of
# a recursive delete in `areas.py` is exactly how the two drift while both look
# right.
INVALIDATE_FOLDER_SUBTREE_SQL = sa.text(
    """
    WITH RECURSIVE subtree AS (
        SELECT folder_id FROM drive_folder_map WHERE folder_id = :folder_id
        UNION
        SELECT m.folder_id
          FROM drive_folder_map m
          JOIN subtree s ON m.parent_folder_id = s.folder_id
    )
    DELETE FROM drive_folder_map WHERE folder_id IN (SELECT folder_id FROM subtree)
    """
)

# `drive_id IS NOT NULL AND drive_folder_id IS NOT NULL` is the whole filter:
# D13's "vinculado legacy" (link text without resolved identity) MUST NOT come
# back from here, because there is no folder id to list and the engine would
# otherwise fail on a folder whose only problem is that nobody re-saved its link.
_SELECT_COLLECTION_LINK = sa.text(
    """
    SELECT drive_id, drive_folder_id
      FROM collections
     WHERE id = CAST(:collection_id AS uuid)
       AND drive_id IS NOT NULL
       AND drive_folder_id IS NOT NULL
    """
)

# The SECOND cross-tenant read (review C-1), and like `_SELECT_ALL_CURSORS` it
# carries no `WHERE org_id`: its reach is the policy
# `drive_sync_read_pending_folders`, granted only to `mobeats_drive_sync`. The
# predicate is repeated here anyway — not for security, which the policy owns,
# but so the statement is honest about what it means on its own, and so the app
# role gets the same (empty) answer for the same reason.
#
# `ORDER BY id` makes the rescue order stable across ticks; without it a folder
# could keep landing last on every tick for no reason anybody could see.
_SELECT_PENDING_INITIAL_SYNCS = sa.text(
    """
    SELECT org_id::text AS org_id, id::text AS collection_id
      FROM collections
     WHERE drive_sync_state = 'pendiente'
       AND drive_id IS NOT NULL
       AND drive_folder_id IS NOT NULL
     ORDER BY id
    """
)

_UPDATE_FOLDER_SYNC_STATE = sa.text(
    "UPDATE collections SET drive_sync_state = :state WHERE id = CAST(:collection_id AS uuid)"
)

_FILE_STATE_COLUMNS = (
    "org_id::text AS org_id, drive_id, file_id, collection_id::text AS collection_id, "
    "state, relative_path, source_id::text AS source_id, content_hash, export_mime, "
    "suspended_from_collection_id::text AS suspended_from_collection_id"
)

# The correspondence is by `file_id`, NEVER by name: a rename in Drive has to
# land on the existing row (spec `reingestion`), and two files can share a name.
_UPSERT_FILE_STATE = sa.text(
    """
    INSERT INTO drive_file_state
        (org_id, drive_id, file_id, collection_id, state, relative_path,
         source_id, content_hash, export_mime, suspended_from_collection_id)
    VALUES
        (CAST(:org_id AS uuid), :drive_id, :file_id, CAST(:collection_id AS uuid),
         :state, :relative_path, CAST(:source_id AS uuid), :content_hash, :export_mime,
         CAST(:suspended_from_collection_id AS uuid))
    ON CONFLICT (org_id, drive_id, file_id) DO UPDATE
       SET collection_id                = EXCLUDED.collection_id,
           state                        = EXCLUDED.state,
           relative_path                = EXCLUDED.relative_path,
           source_id                    = EXCLUDED.source_id,
           content_hash                 = EXCLUDED.content_hash,
           export_mime                  = EXCLUDED.export_mime,
           suspended_from_collection_id = EXCLUDED.suspended_from_collection_id,
           last_seen_at                 = now()
    """
)

_SELECT_FILE_STATE = sa.text(
    f"""
    SELECT {_FILE_STATE_COLUMNS} FROM drive_file_state
     WHERE drive_id = :drive_id AND file_id = :file_id
    """  # noqa: S608 - the only interpolation is the module constant _FILE_STATE_COLUMNS
)

# The one write of an UNDETERMINED verdict, and the reason it is its own
# statement instead of a full upsert: a 5xx answer authorises changing NOTHING
# about the file, but it still has to record that the file was LOOKED AT.
# Without it the row keeps the oldest `last_seen_at` of the corpus, `_SELECT_PENDING`
# hands it back first on every tick, and it eats the whole dispatch budget for ever.
_TOUCH_FILE_STATE = sa.text(
    "UPDATE drive_file_state SET last_seen_at = now() "
    "WHERE drive_id = :drive_id AND file_id = :file_id"
)

# Bounded by the caller (D16). `last_seen_at` orders it so the oldest intention
# is dispatched first and nothing starves behind a busy folder.
_SELECT_PENDING = sa.text(
    f"""
    SELECT {_FILE_STATE_COLUMNS} FROM drive_file_state
     WHERE drive_id = :drive_id AND state = 'pending'
     ORDER BY last_seen_at
     LIMIT :limit
    """  # noqa: S608 - the only interpolation is the module constant _FILE_STATE_COLUMNS
)


def _to_cursor(row: Any) -> DriveSyncCursor:
    return DriveSyncCursor(
        org_id=row.org_id,
        drive_id=row.drive_id,
        page_token=row.page_token,
        last_drained_at=row.last_drained_at,
        last_dispatched_at=row.last_dispatched_at,
        consecutive_failures=row.consecutive_failures,
    )


def _to_file_state(row: Any) -> DriveFileState:
    return DriveFileState(
        org_id=row.org_id,
        drive_id=row.drive_id,
        file_id=row.file_id,
        collection_id=row.collection_id,
        state=row.state,
        relative_path=row.relative_path,
        source_id=row.source_id,
        content_hash=row.content_hash,
        export_mime=row.export_mime,
        suspended_from_collection_id=row.suspended_from_collection_id,
    )


class PostgresDriveSyncRepository(DriveSyncRepositoryPort):
    """Persistence of the Drive sync state, one transaction per org.

    Args:
        engine: the async engine whose ROLE decides the reach. The app role for
            tenant-scoped work; ``mobeats_drive_sync`` for the cross-tenant
            cursor sweep.
    """

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._lock_ctx: AsyncContextManager[AsyncConnection] | None = None
        #: The connection the lock transaction lives on, plus the corpus it
        #: named. Kept so a write to the LOCKED ROW can travel on it instead of
        #: queueing behind it — see `_cursor_row_connection`.
        self._lock_conn: AsyncConnection | None = None
        self._lock_corpus: tuple[str, str] | None = None

    async def _tenant_connection(self, conn: AsyncConnection, org_id: str) -> None:
        """Name the tenant for THIS transaction. SET LOCAL, never global."""
        await conn.execute(_SET_ORG, {"org": org_id})

    def _cursor_row_connection(self, org_id: str, drive_id: str) -> AsyncConnection | None:
        """The lock connection, when THIS repository holds the row being written.

        WHY THIS EXISTS (task 4.1, finding 61). `acquire_corpus_lock` takes the
        cursor row with `FOR UPDATE` and keeps that transaction open for the
        whole drain. `_drain` then calls `advance_cursor` — an `UPDATE` of that
        very row — while still holding it. On a SECOND connection that `UPDATE`
        waits for a lock its own caller will not release until the `UPDATE`
        returns: the run blocks against itself until
        `idle_in_transaction_session_timeout` (15 minutes) kills the holder, and
        the cursor NEVER advances, so the corpus re-reads the same changes
        forever. Every engine test ran against `FakeSyncRepository`, which has
        no locks, so no double could reproduce it.

        Routing the write onto the lock's own connection removes the wait
        entirely and makes the advance atomic with the release: the same
        transaction that held the row commits the new token, so a crash before
        the release cannot leave a cursor that moved without the lock ever
        having been given up.

        Returns ``None`` when no lock is held, or when the caller names a
        DIFFERENT corpus than the one locked — in that case the row is not the
        one this transaction holds, and the ordinary path is correct. The org is
        part of the check because the lock connection carries ONE tenant's GUC
        (SET LOCAL) and reusing it for another org would run the statement under
        the wrong tenant.
        """
        if self._lock_conn is None or self._lock_corpus != (org_id, drive_id):
            return None
        return self._lock_conn

    # ---- corpus lock (D21) -------------------------------------------------- #

    async def acquire_corpus_lock(self, org_id: str, drive_id: str) -> None:
        """Hold the cursor row locked until ``release_corpus_lock``.

        This is the one method whose transaction OUTLIVES the call, because a
        row lock that ended with its transaction would not be a lock at all.
        The scope is deliberately the DRAIN only (D21): dispatch does downloads,
        exports and ``put_object``, and a lock spanning those would push D24's
        retry window from seconds to minutes.

        NOWAIT AND NOT THE ``lock_timeout`` D21 WROTE (resolved in 2.42). Both
        callers are better off learning immediately: the cron ticks again, and
        the initial sync already owns a bounded retry budget with backoff (D24)
        — which IS the wait, expressed where it can be tuned and observed. A
        ``lock_timeout`` would turn a fast "busy" into a slow one while pinning a
        connection, and it would sit *underneath* D24's own retries rather than
        replacing them. The other half of D24's sentence — a ceiling on holding
        the lock — is real and is implemented, but by
        ``_LOCK_HOLD_TIMEOUT_MS``; see its comment for why it cannot be a
        ``lock_timeout``.

        THE RESIDUAL WINDOW, STATED RATHER THAN IMPLIED: the advisory lock only
        fires when the cursor row is missing, so a run that took it pre-row and a
        run that took the row lock after that same row appeared can overlap. It
        is reachable only through the initial sync, whose one write under the
        lock is an ``ON CONFLICT DO NOTHING`` insert of the cursor, and a drain
        cannot even start without a cursor. The cost of that overlap is one
        wasted ``getStartPageToken`` call; the cost of closing it would be making
        the advisory lock the primary mutex, which is the alternative D21
        rejected.
        """
        if self._lock_ctx is not None:
            raise RuntimeError("acquire_corpus_lock: this repository already holds a lock")
        ctx = self._engine.begin()
        conn = await ctx.__aenter__()
        try:
            await self._tenant_connection(conn, org_id)
            await conn.execute(_SET_LOCK_HOLD_TIMEOUT, {"ms": str(_LOCK_HOLD_TIMEOUT_MS)})
            locked = (await conn.execute(_LOCK_CURSOR, {"drive_id": drive_id})).fetchone()
            if locked is None:
                held = (
                    await conn.execute(_TRY_CORPUS_ADVISORY_LOCK, {"key": f"{org_id}:{drive_id}"})
                ).scalar()
                if not held:
                    raise CorpusLockUnavailable(
                        f"another run is draining drive_id={drive_id!r} "
                        "(no cursor row yet; refused by the advisory stand-in)"
                    )
        except CorpusLockUnavailable as exc:
            await ctx.__aexit__(type(exc), exc, exc.__traceback__)
            raise
        except sa_exc.DBAPIError as exc:
            await ctx.__aexit__(type(exc), exc, exc.__traceback__)
            if getattr(exc.orig, "sqlstate", None) == _LOCK_NOT_AVAILABLE:
                raise CorpusLockUnavailable(
                    f"another run is draining drive_id={drive_id!r}"
                ) from exc
            raise
        except BaseException as exc:
            await ctx.__aexit__(type(exc), exc, exc.__traceback__)
            raise
        self._lock_ctx = ctx
        self._lock_conn = conn
        self._lock_corpus = (org_id, drive_id)

    async def release_corpus_lock(self, org_id: str, drive_id: str) -> None:
        """Commit the lock transaction. Releasing an unheld lock is a no-op.

        The COMMIT is also what publishes any cursor write routed through
        `_cursor_row_connection`, which is why the two cannot drift apart.
        """
        ctx = self._lock_ctx
        self._lock_ctx = None
        self._lock_conn = None
        self._lock_corpus = None
        if ctx is not None:
            await ctx.__aexit__(None, None, None)

    # ---- cursor ------------------------------------------------------------ #

    async def list_cursors(self) -> list[DriveSyncCursor]:
        async with self._engine.begin() as conn:
            rows = (await conn.execute(_SELECT_ALL_CURSORS)).fetchall()
        return [_to_cursor(row) for row in rows]

    async def list_pending_initial_syncs(self) -> list[tuple[str, str]]:
        async with self._engine.begin() as conn:
            rows = (await conn.execute(_SELECT_PENDING_INITIAL_SYNCS)).fetchall()
        return [(row.org_id, row.collection_id) for row in rows]

    async def get_cursor(self, org_id: str, drive_id: str) -> DriveSyncCursor | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (await conn.execute(_SELECT_CURSOR, {"drive_id": drive_id})).fetchone()
        return _to_cursor(row) if row is not None else None

    async def create_cursor_if_absent(self, org_id: str, drive_id: str, page_token: str) -> bool:
        """Insert the cursor row, or report that somebody else already did.

        Runs on the lock connection when this repository holds the corpus, for
        the same reason `advance_cursor` does: `_take_start_token` calls it
        UNDER the lock, and keeping both cursor writes on one transaction means
        there is exactly one place where "the row is locked by us" can matter.
        """
        locked = self._cursor_row_connection(org_id, drive_id)
        if locked is not None:
            result = await locked.execute(
                _INSERT_CURSOR,
                {"org_id": org_id, "drive_id": drive_id, "page_token": page_token},
            )
            return result.rowcount == 1
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            result = await conn.execute(
                _INSERT_CURSOR,
                {"org_id": org_id, "drive_id": drive_id, "page_token": page_token},
            )
        return result.rowcount == 1

    async def advance_cursor(self, org_id: str, drive_id: str, page_token: str) -> None:
        """Move the cursor of ONE corpus, on the lock's connection when held.

        See `_cursor_row_connection`: on any other connection this statement
        waits for a row lock whose owner is the very caller issuing it.
        """
        locked = self._cursor_row_connection(org_id, drive_id)
        if locked is not None:
            await locked.execute(_ADVANCE_CURSOR, {"drive_id": drive_id, "page_token": page_token})
            return
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            await conn.execute(_ADVANCE_CURSOR, {"drive_id": drive_id, "page_token": page_token})

    # ---- folder map -------------------------------------------------------- #

    async def upsert_folder_mapping(self, mapping: DriveFolderMapping) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, mapping.org_id)
            await conn.execute(
                _UPSERT_FOLDER_MAP,
                {
                    "org_id": mapping.org_id,
                    "folder_id": mapping.folder_id,
                    "collection_id": mapping.collection_id,
                    "parent_folder_id": mapping.parent_folder_id,
                },
            )

    async def get_folder_mapping(self, org_id: str, folder_id: str) -> DriveFolderMapping | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (await conn.execute(_SELECT_FOLDER_MAP, {"folder_id": folder_id})).fetchone()
        if row is None:
            return None
        return DriveFolderMapping(
            org_id=row.org_id,
            folder_id=row.folder_id,
            collection_id=row.collection_id,
            parent_folder_id=row.parent_folder_id,
        )

    async def invalidate_folder_subtree(self, org_id: str, folder_id: str) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            await conn.execute(INVALIDATE_FOLDER_SUBTREE_SQL, {"folder_id": folder_id})

    async def find_collection_for_linked_folder(self, org_id: str, folder_id: str) -> str | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (
                await conn.execute(_SELECT_LINKED_COLLECTION, {"folder_id": folder_id})
            ).fetchone()
        return str(row.id) if row is not None else None

    async def get_linked_folder_of_collection(
        self, org_id: str, collection_id: str
    ) -> tuple[str, str] | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (
                await conn.execute(_SELECT_COLLECTION_LINK, {"collection_id": collection_id})
            ).fetchone()
        if row is None:
            return None
        return (row.drive_id, row.drive_folder_id)

    async def set_folder_sync_state(self, org_id: str, collection_id: str, state: str) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            await conn.execute(
                _UPDATE_FOLDER_SYNC_STATE, {"collection_id": collection_id, "state": state}
            )

    # ---- file state -------------------------------------------------------- #

    async def upsert_file_state(self, state: DriveFileState) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, state.org_id)
            await conn.execute(
                _UPSERT_FILE_STATE,
                {
                    "org_id": state.org_id,
                    "drive_id": state.drive_id,
                    "file_id": state.file_id,
                    "collection_id": state.collection_id,
                    "state": state.state,
                    "relative_path": state.relative_path,
                    "source_id": state.source_id,
                    "content_hash": state.content_hash,
                    "export_mime": state.export_mime,
                    "suspended_from_collection_id": state.suspended_from_collection_id,
                },
            )

    async def touch_file_state(self, org_id: str, drive_id: str, file_id: str) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            await conn.execute(_TOUCH_FILE_STATE, {"drive_id": drive_id, "file_id": file_id})

    async def get_file_state(
        self, org_id: str, drive_id: str, file_id: str
    ) -> DriveFileState | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (
                await conn.execute(_SELECT_FILE_STATE, {"drive_id": drive_id, "file_id": file_id})
            ).fetchone()
        return _to_file_state(row) if row is not None else None

    async def list_pending_file_states(
        self, org_id: str, drive_id: str, limit: int
    ) -> list[DriveFileState]:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            rows = (
                await conn.execute(_SELECT_PENDING, {"drive_id": drive_id, "limit": limit})
            ).fetchall()
        return [_to_file_state(row) for row in rows]
