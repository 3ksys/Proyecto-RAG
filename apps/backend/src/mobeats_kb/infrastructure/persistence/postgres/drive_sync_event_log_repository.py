"""SQLAlchemy implementation of ``DriveSyncEventLogPort``.

INFRA-ONLY. Imports sqlalchemy; MUST NOT be imported from domain/, application/
or ports/.

``drive-sync-event-log``, design **D3** (bounded row width), **D4** (keyset
reading) and **D10** (append-only by privilege).

TWO ROLES, ONE CLASS
---------------------
The engine handed in decides the reach, exactly like ``PostgresDriveSyncRepository``:
constructed with the ``mobeats_drive_sync`` engine it can ``emit`` and
``record_run``; constructed with the app engine it can only ``list_events``.
Nothing in this file enforces that — the migration's asymmetric grants do, which
is the point of D10: append-only is a privilege, not a convention that lives in
Python.

ONE TRANSACTION, ONE TENANT, ``SET LOCAL``
-------------------------------------------
Every method opens its own transaction and names the tenant with
``set_config('app.current_org_id', ..., true)``. ``true`` is SET LOCAL
semantics, so a pooled connection cannot inherit the previous tenant. The GUC is
not optional decoration here: ``tenant_isolation_*`` carries ``WITH CHECK``, so
an ``INSERT`` in a transaction that never named its org is REFUSED.

WHY ``emit`` BUILDS ITS OWN VALUES LIST
----------------------------------------
One multi-row ``INSERT`` per batch is normative (spec, foot 2 of the retention
requirement): the initial listing of a folder emits one event per file, and a
round trip per file makes the log the bottleneck of the sync it describes.
Writing the value tuples explicitly — rather than relying on a driver's
``executemany`` — is what makes "one statement" OBSERVABLE, and therefore
testable, instead of a property of whatever the driver decided to batch today.

The interpolation is placeholder NAMES generated from an index. Every runtime
value travels as a bound parameter; nothing a caller controls reaches the SQL
text.

WHAT THIS ADAPTER DELIBERATELY DOES NOT VALIDATE
-------------------------------------------------
It does not check the code against ``EVENT_CODES`` and it does not derive the
severity. The closed vocabulary has four independent feet (D2) and one of them
is the table's own ``CHECK``; an adapter that rejected an unknown code first
would make that foot unreachable — and with it the rollback test that injects a
code outside the set to prove the file transition does not persist without its
event (task 4.7).
"""

from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa

from mobeats_kb.application.services.drive_sync_events import (
    MESSAGE_MAX_LENGTH,
    resolve_event_file_name,
)
from mobeats_kb.ports.drive_sync_event_log_port import (
    CorpusRunHealth,
    DriveSyncEvent,
    DriveSyncEventLogPort,
    DriveSyncEventPage,
    DriveSyncEventRecord,
    DriveSyncRun,
    EventCursor,
    encode_cursor,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

_SET_ORG = sa.text("SELECT set_config('app.current_org_id', :org, true)")

#: The columns of one event row, in the order the value tuples below repeat.
#: Written once so the two halves cannot drift: a column added here with no
#: placeholder there is a syntax error at the first call, not a silent NULL.
_EVENT_COLUMNS = (
    "org_id",
    "run_id",
    "collection_id",
    "file_id",
    "source_id",
    "code",
    "severity",
    "message",
    "payload",
)

#: The cast each column needs. ``uuid`` columns get an explicit ``CAST`` because
#: the ids travel as ``str`` throughout this codebase and asyncpg would demand a
#: ``uuid.UUID`` object for an inferred ``uuid`` parameter.
_EVENT_CASTS = {
    "org_id": "uuid",
    "run_id": "uuid",
    "collection_id": "uuid",
    "source_id": "uuid",
    "payload": "jsonb",
}

_INSERT_RUN = sa.text(
    """
    INSERT INTO drive_sync_runs
        (org_id, run_id, kind, drive_id, collection_id, started_at, finished_at,
         outcome, drained, dispatched, skipped, failed, listed, events_emitted, error_code)
    VALUES
        (CAST(:org_id AS uuid), CAST(:run_id AS uuid), :kind, :drive_id,
         CAST(:collection_id AS uuid), COALESCE(:started_at, now()), :finished_at,
         :outcome, :drained, :dispatched, :skipped, :failed, :listed, :events_emitted,
         :error_code)
    """
)


#: The listing, written as constants that ``_compose_listing`` concatenates. The
#: composition is of MODULE CONSTANTS only — no caller value ever reaches the
#: SQL text — and it exists because the optional clauses would otherwise have to
#: be expressed as ``(:param IS NULL OR ...)``, which hides the boundary from
#: the planner and gives up the index on the one query that must never degrade.
_SELECT_EVENTS = (
    "SELECT id::text AS id, seq, org_id::text AS org_id, run_id::text AS run_id, "
    "collection_id::text AS collection_id, file_id, source_id::text AS source_id, "
    "code, severity, occurred_at, message, payload "
    "FROM drive_sync_file_events "
)

#: THE ORDINARY SCOPE: one branch PER COLLECTION of the set, merged into one
#: keyset sequence (``bitacora-seleccion-multiple``, D4). The shape is
#:
#:     SELECT e.* FROM unnest(:ids) AS scope(scope_id)
#:     CROSS JOIN LATERAL (<one collection, ORDER BY ... LIMIT>) AS e
#:     ORDER BY e.occurred_at DESC, e.seq DESC LIMIT :limit
#:
#: and it is a correct merge because the global prefix before the cursor is
#: the union of the per-branch prefixes: each branch contributes at most
#: ``limit`` rows and the outer query keeps the first ``limit`` of the union.
#: ``seq`` is ONE identity for the whole table, so ``(occurred_at, seq)`` is a
#: total order ACROSS collections and needs no third tie-break.
#:
#: NEVER ``collection_id = ANY(:ids)``: that is one index range per id handed
#: to a single scan, and the ``ORDER BY ... LIMIT`` above it then has to sort
#: every matching row of every collection — the table, as it grows. The
#: ``LATERAL`` keeps the per-collection walk of
#: ``ix_drive_sync_file_events_listing`` that stops after ``limit`` rows, and
#: the only sort left is of N x ``limit`` rows (measured, see the two
#: ``EXPLAIN ANALYZE`` tests of the listing).
#:
#: ``scope_id`` and not ``collection_id``, so no reference inside the branch
#: can be ambiguous between the scope and the table.
_FROM_SCOPE = (
    "SELECT e.* FROM unnest(CAST(:collection_ids AS uuid[])) AS scope(scope_id) "
    "CROSS JOIN LATERAL ("
)
_WHERE_SCOPE = "WHERE collection_id = scope.scope_id"

#: The outer half of the merge. ``seq`` is here for the same reason it is in
#: every branch: two collections tie on the instant as easily as two rows of
#: one batch do.
_MERGE_SCOPE = ") AS e ORDER BY e.occurred_at DESC, e.seq DESC LIMIT :limit"

#: THE BUCKET WITH NO COLLECTION, AND WHY IT IS A SEPARATE PREDICATE.
#: Three of the 25 codes are emitted with a NULL ``collection_id`` because they
#: have no collection to belong to: ``unattributed`` (a file outside every
#: linked folder), ``cursor_held`` and ``budget_starved`` (both per drive). In
#: SQL an equality against ``NULL`` is NEVER true, so while the listing was a
#: single ``WHERE collection_id = :collection_id`` those three were written,
#: charged the unlimited retention, and returned by NO query of the product.
#:
#: IT IS A SEPARATE SCOPE AND NOT AN ``OR``, for two measured reasons:
#:
#: - ``OR collection_id IS NULL`` costs the index. Measured on 60k rows:
#:   1116 buffers / 38,4 ms (Parallel Seq Scan) against 5 buffers / 0,12 ms
#:   (Index Scan). That is exactly the degradation the comment above refuses;
#: - mixing them would flood page one of EVERY collection with events about
#:   files that belong to none. ``unattributed`` fires once per file per feed
#:   change, so on a shared drive with unlinked content it is the highest
#:   volume code there is. A log whose first page is somebody else's noise is
#:   the log nobody reads.
_WHERE_NO_COLLECTION = "WHERE collection_id IS NULL"

_AND_FILE = " AND file_id = :file_id"

#: The keyset boundary. A ROW comparison, not ``occurred_at < :before_at``: a
#: whole batch shares the instant, so comparing the instant alone drops every
#: sibling of the cursor row — the second page silently loses them.
_AND_BEFORE = " AND (occurred_at, seq) < (:before_at, :before_seq)"

#: ``seq`` is in the ORDER BY for the same reason it is in the predicate, and
#: dropping it here is the subtler mutant: with tied instants the server is then
#: free to return any order, so the row the cursor names is not the row the
#: reader believes it named.
_ORDER_BY_KEYSET = " ORDER BY occurred_at DESC, seq DESC LIMIT :limit"


#: THE FALLBACK NAME OF EVENTS WRITTEN BEFORE THE ENGINE RECORDED ONE (spec
#: `api-endpoints` §la-bitacora-publica-el-nombre-de-cada-archivo).
#:
#: ONE statement per page, and only when some event of the page has no name:
#: the ``file_id`` list is bounded by the page size, which the schema caps.
#: ``DISTINCT ON`` because the unique key is ``(org_id, drive_id, file_id)`` and
#: events carry no ``drive_id``: the same file id in two drives of the org is
#: two rows, and the most recently seen one names it.
#:
#: The org is NOT in the text: RLS scopes it through the GUC this same
#: transaction already set, exactly like the listing. The plan measured for
#: this statement is recorded in the change's ``apply-progress.md``.
_SELECT_STATE_PATHS = sa.text(
    "SELECT DISTINCT ON (file_id) file_id, relative_path "
    "FROM drive_file_state "
    "WHERE file_id = ANY(:file_ids) "
    "ORDER BY file_id, last_seen_at DESC"
)


def _compose_listing(
    *,
    collection_ids: Sequence[str],
    limit: int,
    unattributed: bool,
    file_id: str | None,
    before: EventCursor | None,
) -> tuple[str, dict[str, Any]]:
    """The listing SQL and its parameters, built from module constants only.

    It is a MODULE FUNCTION rather than a method so a test can ``EXPLAIN`` the
    very string ``list_events`` executes. Measuring the index instead of the
    query is a mistake this cycle already made once: a page-boundary test passed
    because it asserted against the index and not against the statement.

    ``collection_ids`` becomes one ``LATERAL`` branch per collection (see
    ``_FROM_SCOPE``); ``_AND_FILE`` and ``_AND_BEFORE`` go INSIDE every branch,
    so each one walks its index straight to the boundary. The ids are bound as
    ``uuid.UUID`` objects: asyncpg reads the type off ``CAST($n AS uuid[])``
    and rejects a ``'{a,b}'`` literal (``retrieval_adapter._uuid_scope``).

    With ``unattributed`` the statement is the bucket's own, WITHOUT
    ``LATERAL``: it is org-wide and does not depend on the selection, which
    stays the caller's authorization scope and is therefore not read here.

    An EMPTY set raises in both modes, before any statement exists: an empty
    ``unnest`` is a valid query that returns zero rows, so answering it would
    be a 200 saying "there are no events". Deduplication is NOT done here; it
    lives in one place, the authorization service.
    """
    if not collection_ids:
        raise ValueError(
            "the listing needs at least one collection: an empty set authorizes nothing"
        )
    if unattributed:
        clauses = [_SELECT_EVENTS, _WHERE_NO_COLLECTION]
        closing = _ORDER_BY_KEYSET
        parameters: dict[str, Any] = {"limit": limit}
    else:
        clauses = [_FROM_SCOPE, _SELECT_EVENTS, _WHERE_SCOPE]
        closing = _ORDER_BY_KEYSET + _MERGE_SCOPE
        parameters = {
            "collection_ids": [uuid.UUID(str(cid)) for cid in collection_ids],
            "limit": limit,
        }
    if file_id is not None:
        clauses.append(_AND_FILE)
        parameters["file_id"] = file_id
    if before is not None:
        # The cursor travels DECODED and as a bound parameter, never
        # interpolated: it is caller input, and a row comparison against two
        # typed parameters is also what lets the planner walk the listing index
        # straight to the boundary.
        clauses.append(_AND_BEFORE)
        parameters["before_at"] = before.occurred_at
        parameters["before_seq"] = before.seq
    clauses.append(closing)
    return "".join(clauses), parameters


#: THE RUN HEALTH (change drive-sync-aislar-cambio-y-alertar, design D7/D8). ONE
#: body, TWO scopes, composed from module constants the way ``_compose_listing``
#: is, so the API and the worker cannot disagree about a streak.
#:
#: - The org is NOT in the text: RLS scopes it through the GUC, like every
#:   statement of this package, and the policy on ``drive_sync_runs`` has no
#:   ``TO`` clause, so the sweep role reads under the same predicate.
#: - ``kind = 'corpus'`` is a LITERAL, never a parameter: only a literal lets the
#:   planner match the partial index ``ix_drive_sync_runs_corpus_health``.
#: - The last run and the streak only look at ``ok`` and ``failed``: a held lock
#:   (``skipped_locked``) or a ``deferred`` run neither counts nor resets it.
#: - THE HELD CURSOR (correction RESILIENCE-001): ``held_runs`` counts the ``ok``
#:   corpus runs that STARTED after the cursor last moved. The run that moves it
#:   writes ``last_drained_at = now()`` at the END of its drain, after its own
#:   ``started_at``, so it is not counted; the comparison is strict. A cursor
#:   that never drained counts from its ``created_at``: holding from the first
#:   run is the same outage. No cursor row gives ``NULL`` and therefore ``0``.
#: - The cursor read NAMES the tenant, unlike the runs: the sweep role reads
#:   ``drive_sync_cursor`` cross-tenant by design (policy
#:   ``drive_sync_read_cursors`` is ``USING (true)``), so RLS alone would let it
#:   read another org's cursor on the same ``drive_id``. The predicate is the
#:   same GUC expression the tenant policy uses, so the org stays out of the
#:   parameters.
_RUN_HEALTH_SCOPE_COLLECTIONS = (
    "WITH scope AS (SELECT c.drive_id, array_agg(c.id::text ORDER BY c.id) AS collection_ids "
    "FROM collections c WHERE c.id = ANY(CAST(:collection_ids AS uuid[])) "
    "AND c.drive_id IS NOT NULL GROUP BY c.drive_id) "
)
_RUN_HEALTH_SCOPE_DRIVE = (
    "WITH scope AS (SELECT CAST(:drive_id AS text) AS drive_id, ARRAY[]::text[] AS collection_ids) "
)
_RUN_HEALTH_BODY = (
    "SELECT s.drive_id, s.collection_ids, lr.run_id::text AS last_run_id, "
    "lr.started_at AS last_run_at, lr.outcome AS last_outcome, "
    "lr.error_code AS last_error_code, st.n AS consecutive_failures, "
    "st.since AS failing_since, hr.n AS held_runs, cur.since AS cursor_held_since "
    "FROM scope s "
    "CROSS JOIN LATERAL (SELECT run_id, started_at, outcome, error_code "
    "FROM drive_sync_runs WHERE kind = 'corpus' AND drive_id = s.drive_id "
    "AND outcome IN ('ok', 'failed') ORDER BY started_at DESC LIMIT 1) lr "
    "CROSS JOIN LATERAL (SELECT count(*)::int AS n, min(started_at) AS since "
    "FROM drive_sync_runs WHERE kind = 'corpus' AND drive_id = s.drive_id "
    "AND outcome = 'failed' AND started_at > COALESCE("
    "(SELECT max(started_at) FROM drive_sync_runs WHERE kind = 'corpus' "
    "AND drive_id = s.drive_id AND outcome = 'ok'), '-infinity'::timestamptz)) st "
    "LEFT JOIN LATERAL (SELECT COALESCE(c.last_drained_at, c.created_at) AS since "
    "FROM drive_sync_cursor c WHERE c.drive_id = s.drive_id "
    "AND c.org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid) cur ON true "
    "CROSS JOIN LATERAL (SELECT count(*)::int AS n "
    "FROM drive_sync_runs WHERE kind = 'corpus' AND drive_id = s.drive_id "
    "AND outcome = 'ok' AND started_at > cur.since) hr "
    "ORDER BY s.drive_id"
)


def _compose_run_health(
    *, collection_ids: Sequence[str] | None = None, drive_id: str | None = None
) -> tuple[str, dict[str, Any]]:
    """The run-health SQL for exactly ONE scope, and its parameters.

    A module function, like ``_compose_listing``, so a test can ``EXPLAIN`` the
    very string the adapter executes. The collection ids travel as
    ``uuid.UUID`` objects for the same asyncpg reason.

    An EMPTY collection set raises before any statement exists: an empty
    ``ANY`` is a valid query that answers "no runs", which is a lie.
    """
    if (collection_ids is None) == (drive_id is None):
        raise ValueError("run health takes exactly one scope: collection_ids or drive_id")
    if drive_id is not None:
        return _RUN_HEALTH_SCOPE_DRIVE + _RUN_HEALTH_BODY, {"drive_id": drive_id}
    if not collection_ids:
        raise ValueError(
            "run health needs at least one collection: an empty set authorizes nothing"
        )
    return _RUN_HEALTH_SCOPE_COLLECTIONS + _RUN_HEALTH_BODY, {
        "collection_ids": [uuid.UUID(str(cid)) for cid in collection_ids]
    }


def _to_run_health(row: Any) -> CorpusRunHealth:
    return CorpusRunHealth(
        drive_id=row.drive_id,
        collection_ids=tuple(row.collection_ids),
        consecutive_failures=row.consecutive_failures,
        failing_since=row.failing_since,
        last_error_code=row.last_error_code,
        last_run_id=row.last_run_id,
        last_run_at=row.last_run_at,
        last_outcome=row.last_outcome,
        held_runs=row.held_runs,
        cursor_held_since=row.cursor_held_since,
    )


def _payload(row: Any) -> dict[str, Any]:
    """``payload`` arrives as JSON TEXT from asyncpg for an untyped ``jsonb``.

    Parsed here rather than handed to the caller as a string that looks like a
    dict in a log line and is not one.
    """
    return json.loads(row.payload) if isinstance(row.payload, str) else dict(row.payload)


def _to_record(
    row: Any, payload: dict[str, Any], state_paths: dict[str, str]
) -> DriveSyncEventRecord:
    """One row of the listing as the port's projection, with its resolved name."""
    state_path = state_paths.get(row.file_id) if row.file_id is not None else None
    return DriveSyncEventRecord(
        id=row.id,
        seq=row.seq,
        org_id=row.org_id,
        run_id=row.run_id,
        collection_id=row.collection_id,
        file_id=row.file_id,
        source_id=row.source_id,
        code=row.code,
        severity=row.severity,
        occurred_at=row.occurred_at,
        message=row.message,
        payload=payload,
        file_name=resolve_event_file_name(payload, state_path),
    )


def _placeholder(column: str, index: int) -> str:
    """``:name_7`` wrapped in the cast its column needs."""
    cast = _EVENT_CASTS.get(column)
    return f"CAST(:{column}_{index} AS {cast})" if cast else f":{column}_{index}"


def _truncate(message: str | None) -> str | None:
    """Cut a message to the declared maximum, keeping the PREFIX.

    The database repeats the bound as a ``CHECK``, but that is the second line
    of defence and it is a harsh one: it would reject this ``INSERT``, and since
    every call site emits BEFORE writing its transition and the emitter has no
    ``try/except`` (D9), the transition that follows is never reached. Cutting
    here means a long message costs a truncation, never a lost transition.

    The transaction is NOT shared with the transition -- see D9. Saying that it
    was is the claim this docstring used to make.
    """
    if message is None:
        return None
    return message[:MESSAGE_MAX_LENGTH]


def _build_event_insert(events: Sequence[DriveSyncEvent]) -> tuple[sa.TextClause, dict[str, Any]]:
    """One statement with N value tuples, plus the parameters that fill them."""
    tuples: list[str] = []
    parameters: dict[str, Any] = {}
    for index, event in enumerate(events):
        tuples.append(
            "(" + ", ".join(_placeholder(column, index) for column in _EVENT_COLUMNS) + ")"
        )
        parameters[f"org_id_{index}"] = event.org_id
        parameters[f"run_id_{index}"] = event.run_id
        parameters[f"collection_id_{index}"] = event.collection_id
        parameters[f"file_id_{index}"] = event.file_id
        parameters[f"source_id_{index}"] = event.source_id
        parameters[f"code_{index}"] = event.code
        parameters[f"severity_{index}"] = event.severity
        parameters[f"message_{index}"] = _truncate(event.message)
        # `json.dumps` and not the dict itself: handed straight to the driver for
        # a `jsonb` column, a dict becomes `str(dict)` — single quotes no JSON
        # parser accepts.
        parameters[f"payload_{index}"] = json.dumps(dict(event.payload))
    statement = (
        f"INSERT INTO drive_sync_file_events ({', '.join(_EVENT_COLUMNS)}) "  # noqa: S608
        f"VALUES {', '.join(tuples)}"
    )
    return sa.text(statement), parameters


class PostgresDriveSyncEventLogRepository(DriveSyncEventLogPort):
    """Append-only persistence of the Drive sync log.

    Args:
        engine: the async engine whose ROLE decides what is possible.
            ``mobeats_drive_sync`` to write, the app engine to read.
    """

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def _tenant_connection(self, conn: AsyncConnection, org_id: str) -> None:
        """Name the tenant for THIS transaction. SET LOCAL, never global."""
        await conn.execute(_SET_ORG, {"org": org_id})

    async def emit(self, events: Sequence[DriveSyncEvent]) -> None:
        """Append the whole batch in ONE statement, inside one transaction."""
        if not events:
            return
        orgs = {event.org_id for event in events}
        if len(orgs) != 1:
            raise ValueError(
                f"emit received events of {len(orgs)} orgs in one batch: a transaction names "
                "exactly one tenant, so the rest would be refused by WITH CHECK row by row"
            )
        statement, parameters = _build_event_insert(events)
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, events[0].org_id)
            await conn.execute(statement, parameters)

    async def record_run(self, run: DriveSyncRun) -> None:
        """Append the summary row of one run.

        ``started_at`` falls back to the SERVER's ``now()`` rather than to a
        clock read in this process: every other timestamp of the log is written
        by the database, and mixing two clocks on one timeline is how a run
        appears to finish before it started.
        """
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, run.org_id)
            await conn.execute(
                _INSERT_RUN,
                {
                    "org_id": run.org_id,
                    "run_id": run.run_id,
                    "kind": run.kind,
                    "drive_id": run.drive_id,
                    "collection_id": run.collection_id,
                    "started_at": run.started_at,
                    "finished_at": run.finished_at,
                    "outcome": run.outcome,
                    "drained": run.drained,
                    "dispatched": run.dispatched,
                    "skipped": run.skipped,
                    "failed": run.failed,
                    "listed": run.listed,
                    "events_emitted": run.events_emitted,
                    "error_code": run.error_code,
                },
            )

    async def list_events(
        self,
        *,
        org_id: str,
        collection_ids: Sequence[str],
        limit: int,
        before: EventCursor | None = None,
        file_id: str | None = None,
        unattributed: bool = False,
    ) -> DriveSyncEventPage:
        """One keyset page, newest first.

        ``limit + 1`` rows are asked for and the extra one is thrown away: it is
        the ONLY cheap way to know whether a continuation exists. The
        alternative is a ``COUNT(*)`` over the largest table of the system —
        exactly the query D4 refuses to write — and the alternative to THAT is a
        cursor that is never null, which makes "no more" indistinguishable from
        "broken" for the reader.

        The org is scoped by RLS through the GUC, like every other statement in
        this package; the collections are scoped by the predicate of each
        ``LATERAL`` branch, and nothing else scopes them, which is why that has
        a test of its own.

        ``unattributed`` swaps the branches for ``IS NULL`` — see
        ``_WHERE_NO_COLLECTION`` for why the two scopes do not share one query.
        ``collection_ids`` is still required in that mode: it is the caller's
        RBAC scope, authorized whole before this call.
        """
        statement, parameters = _compose_listing(
            collection_ids=collection_ids,
            limit=limit + 1,
            unattributed=unattributed,
            file_id=file_id,
            before=before,
        )

        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            rows = (await conn.execute(sa.text(statement), parameters)).fetchall()
            page = rows[:limit]
            payloads = [_payload(row) for row in page]
            # Only the files whose event recorded no name, and only if there are
            # any: with every name present the state is not read at all. Same
            # transaction, so the same tenant GUC scopes it.
            unnamed = sorted(
                {
                    row.file_id
                    for row, payload in zip(page, payloads, strict=True)
                    if row.file_id is not None and resolve_event_file_name(payload, None) is None
                }
            )
            state_paths: dict[str, str] = {}
            if unnamed:
                result = await conn.execute(_SELECT_STATE_PATHS, {"file_ids": unnamed})
                state_paths = {found.file_id: found.relative_path for found in result}

        events = tuple(
            _to_record(row, payload, state_paths)
            for row, payload in zip(page, payloads, strict=True)
        )
        next_cursor = (
            encode_cursor(EventCursor(occurred_at=page[-1].occurred_at, seq=page[-1].seq))
            if len(rows) > limit and page
            else None
        )
        return DriveSyncEventPage(events=events, next_cursor=next_cursor)

    async def corpus_run_health(
        self, *, org_id: str, collection_ids: Sequence[str]
    ) -> tuple[CorpusRunHealth, ...]:
        """One entry per drive of the authorized set; ONE statement, under the tenant GUC."""
        statement, parameters = _compose_run_health(collection_ids=collection_ids)
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            rows = (await conn.execute(sa.text(statement), parameters)).fetchall()
        return tuple(_to_run_health(row) for row in rows)

    async def corpus_failure_streak(self, *, org_id: str, drive_id: str) -> CorpusRunHealth | None:
        """The same body for one drive; ``None`` when the drive has no ok/failed corpus run."""
        statement, parameters = _compose_run_health(drive_id=drive_id)
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (await conn.execute(sa.text(statement), parameters)).first()
        return None if row is None else _to_run_health(row)
