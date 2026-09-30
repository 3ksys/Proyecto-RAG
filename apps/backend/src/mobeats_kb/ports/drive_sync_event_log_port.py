"""DriveSyncEventLogPort — the write and read contract of the sync event log.

``drive-sync-event-log``, design **D4** (keyset pagination), **D9** (the event is
emitted BEFORE its transition, with the same role and the same GUC -- NOT in the
same transaction: no shared unit of work exists) and **D10** (the log is the
voice of the engine; the API only reads). Specs: ``api-endpoints``
§``get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset`` and
``drive-sync-event-log`` §``retencion-sin-limite-con-ancho-acotado-y-senal-de-deterioro``.

THREE METHODS, TWO DIRECTIONS, ONE ASYMMETRY
---------------------------------------------
``emit`` and ``record_run`` are WRITES and only the sweep role holds the grant;
``list_events`` is a READ and the app role holds only ``SELECT``. The asymmetry
lives in Postgres privileges (migration ``d3e4f5a6b7c8``), not here — this port
merely stops being able to express an UPDATE or a DELETE, because none exists.

Two more READS were added later (``corpus_run_health``, ``corpus_failure_streak``,
change drive-sync-aislar-cambio-y-alertar, design D7): they read
``drive_sync_runs``, which is part of the log, so they live here instead of on a
second port. Both roles hold ``SELECT`` on that table.

``emit`` TAKES A SEQUENCE, AND THAT IS THE POINT
-------------------------------------------------
The initial listing of a folder emits ONE event per file. A port whose ``emit``
took a single event would force N round trips on the very path that can have
thousands, and no adapter could fix it: the shape of the contract would already
have decided. Taking a sequence is what lets the adapter write ONE multi-row
``INSERT`` per batch (spec, foot 2 of the retention requirement).

SEVERITY TRAVELS ON THE EVENT AND IS NOT LOOKED UP HERE
--------------------------------------------------------
``ports/`` sits BELOW ``application/`` in the layer contract, so this module
cannot import ``EVENT_SEVERITY`` — and deliberately should not. Call sites in
``application/`` build the event with ``severity=EVENT_SEVERITY[code]``, which
keeps the vocabulary module the single owner (D2) while leaving the adapter free
of any validation that would swallow an unknown code before the database's own
``CHECK`` sees it. That matters for a test that already exists downstream
(task 4.7): a code injected outside the closed set MUST die at the table, and
the transition MUST roll back with it. A port that pre-validated the code would
make that mechanism unreachable.

THE CURSOR IS A PAIR, OPAQUE ON THE WIRE, AND NEVER DEGRADES
--------------------------------------------------------------
``occurred_at`` is written by the database as ``now()``, the instant of the
TRANSACTION, so every row of one batch shares it to the microsecond. Ordering by
the instant alone leaves the page boundary ambiguous — the reader repeats or
drops the rest of the batch. ``seq bigint GENERATED ALWAYS AS IDENTITY`` is the
monotonic tie-break and exists for nothing else, which is why the cursor carries
both and the listing index is ``(org_id, collection_id, occurred_at DESC, seq DESC)``.

``decode_cursor`` RAISES on anything it cannot read. It has no fallback branch,
and that is the whole design: degrading a malformed cursor to "from the
beginning" answers page 40 with page 1 and reports success — a plausible, false
answer nobody can detect. An error is strictly better than a lie.
"""

from __future__ import annotations

import abc
import base64
import binascii
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

#: Separator between the two halves of the decoded cursor. A character that
#: cannot appear in an ISO-8601 instant, so splitting can never be ambiguous.
_CURSOR_SEPARATOR = "|"


class InvalidEventCursor(ValueError):
    """The ``before`` cursor could not be read.

    A distinct type — not a bare ``ValueError`` — because the API layer maps it
    to 422, and a handler that caught ``ValueError`` broadly would also catch
    unrelated failures and answer 422 for them.
    """


@dataclass(frozen=True, slots=True)
class DriveSyncEvent:
    """One row to append to ``drive_sync_file_events``.

    ``collection_id``, ``file_id`` and ``source_id`` are optional, each for a
    different reason the schema already encodes: a file outside every linked
    folder has no collection (the ``unattributed`` case), folder-level events
    have no file, and the interval between the intention and the source has no
    source yet. With ``MATCH SIMPLE`` a composite FK with a NULL column is not
    validated, which is exactly what those three need.

    ``payload`` carries ONLY the extra facts declared per code
    (``EVENT_PAYLOAD_KEYS``). Anything that is already a column stays out of it:
    with unlimited retention, repeating a fact is paying for it twice on every
    row forever.
    """

    org_id: str
    run_id: str
    code: str
    severity: str
    collection_id: str | None = None
    file_id: str | None = None
    source_id: str | None = None
    message: str | None = None
    payload: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class DriveSyncRun:
    """The coarse-grained summary of one run (D1).

    Not a row of the event table, because they answer different questions: the
    log says what happened to each file, the run says how the tick as a whole
    went. ``events_emitted`` is the operational signal D3 leans on — nobody has
    measured a real folder yet, and the first initial run measures itself.
    """

    org_id: str
    run_id: str
    kind: str
    drive_id: str | None = None
    collection_id: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    outcome: str | None = None
    drained: int = 0
    dispatched: int = 0
    skipped: int = 0
    failed: int = 0
    listed: int = 0
    events_emitted: int = 0
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class CorpusRunHealth:
    """How the corpus runs of ONE drive are going (change drive-sync-aislar-cambio-y-alertar).

    Read from ``drive_sync_runs`` only, never from the events: a run that fails
    before emitting anything still has its summary row.

    - ``consecutive_failures`` counts the ``failed`` corpus runs after the
      latest ``ok`` one; ``skipped_locked`` and ``deferred`` rows neither count
      nor reset it. ``failing_since`` is the start of the oldest of them, and
      ``None`` without a streak.
    - ``last_run_*`` is the latest ``ok`` or ``failed`` corpus run of the drive;
      ``last_outcome`` is one of those two. ``last_error_code`` is that run's
      error CLASS, never raw text.
    - ``collection_ids`` are the collections of the caller's selection this
      drive covers. The worker's per-drive read names none: it is empty there.
    - ``held_runs`` counts the ``ok`` corpus runs that STARTED after the cursor
      last moved, and ``cursor_held_since`` is that instant (``last_drained_at``,
      or the cursor's creation when it never drained). A cursor held
      indefinitely records ``ok`` runs, so the streak never sees it; this is
      what does (correction RESILIENCE-001). No cursor row: ``0`` and ``None``.
    """

    drive_id: str
    collection_ids: tuple[str, ...]
    consecutive_failures: int
    failing_since: datetime | None
    last_error_code: str | None
    last_run_id: str
    last_run_at: datetime
    last_outcome: str
    held_runs: int
    cursor_held_since: datetime | None


@dataclass(frozen=True, slots=True)
class DriveSyncEventRecord:
    """One row read back from the log.

    ``seq`` is exposed because the PAGE needs it to build the next cursor. It is
    not published to the client on its own: the cursor is opaque precisely so
    nobody starts depending on the tie-break.
    """

    id: str
    seq: int
    org_id: str
    run_id: str
    collection_id: str | None
    file_id: str | None
    source_id: str | None
    code: str
    severity: str
    occurred_at: datetime
    message: str | None
    payload: Mapping[str, Any]
    #: The name the log shows for the file, RESOLVED by the reader: the one the
    #: event recorded, else the current state name, else ``None``
    #: (``resolve_event_file_name``). Not a column: events written before the
    #: name was recorded have none, and the state is where the fallback lives.
    file_name: str | None = None


@dataclass(frozen=True, slots=True)
class DriveSyncEventPage:
    """One page plus the cursor that continues it, and NO total.

    The absence is the decision (D4). A ``COUNT(*)`` over the largest table of
    the system is exactly the query that degrades, and an estimate would be a
    number that lies; the UI says "older / newer" with ``next_cursor``, never
    "1 - 50 of 12,480". ``next_cursor`` is ``None`` when there is no more.
    """

    events: tuple[DriveSyncEventRecord, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class EventCursor:
    """The decoded page boundary: an instant and its monotonic tie-break."""

    occurred_at: datetime
    seq: int


def encode_cursor(cursor: EventCursor) -> str:
    """Render the pair as an opaque, URL-safe token.

    Base64 and not a plain ``"<instant>|<seq>"`` because opacity is what keeps
    the pair an implementation detail. A client that can read ``seq`` starts to
    depend on it, and then the page boundary stops being ours to change.

    The ``=`` padding is stripped: it survives a query string but gets
    percent-encoded by some clients and not others, so two encodings of the same
    cursor would travel as different strings. ``decode_cursor`` puts it back.
    """
    raw = f"{cursor.occurred_at.isoformat()}{_CURSOR_SEPARATOR}{cursor.seq}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(raw: str) -> EventCursor:
    """Read an opaque cursor back, or RAISE.

    Every failure below is the same failure: the caller named a boundary this
    server cannot honour. The one thing this function must never do is pick
    another boundary on its behalf — "from the beginning" is a plausible answer
    to a question nobody asked, and the caller has no way to notice.

    Raises:
        InvalidEventCursor: the value is not a cursor this server produced.
    """
    padded = raw + "=" * (-len(raw) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        raise InvalidEventCursor(f"cursor is not readable: {raw!r}") from exc

    parts = decoded.split(_CURSOR_SEPARATOR)
    if len(parts) != 2:
        raise InvalidEventCursor(f"cursor does not carry an instant and a sequence: {raw!r}")

    instant, sequence = parts
    try:
        occurred_at = datetime.fromisoformat(instant)
    except ValueError as exc:
        raise InvalidEventCursor(f"cursor instant is not an ISO-8601 datetime: {raw!r}") from exc
    if occurred_at.tzinfo is None:
        # `occurred_at` is `timestamptz`. A naive instant would be compared under
        # whatever timezone the server happens to carry, which moves the page
        # boundary with a setting nobody in this codebase sets deliberately.
        raise InvalidEventCursor(f"cursor instant carries no timezone: {raw!r}")
    try:
        seq = int(sequence)
    except ValueError as exc:
        raise InvalidEventCursor(f"cursor sequence is not an integer: {raw!r}") from exc

    return EventCursor(occurred_at=occurred_at, seq=seq)


class DriveSyncEventLogPort(abc.ABC):
    """Append-only persistence of the Drive sync log."""

    @abc.abstractmethod
    async def emit(self, events: Sequence[DriveSyncEvent]) -> None:
        """Append a WHOLE batch in ONE round trip.

        The implementation MUST issue a single multi-row ``INSERT`` rather than
        one statement per event: the initial listing of a folder emits one event
        per file, and a round trip per file turns the log into the bottleneck of
        the sync it is supposed to describe.

        Every event of one call MUST belong to the same org: the transaction
        names exactly one tenant with ``set_config('app.current_org_id', ...)``,
        and a mixed batch would be refused row by row by ``WITH CHECK`` — a
        confusing way to learn about a caller bug.

        An empty sequence writes nothing and opens no transaction.
        """
        ...

    @abc.abstractmethod
    async def record_run(self, run: DriveSyncRun) -> None:
        """Append the summary row of one run (D1, coarse grain)."""
        ...

    @abc.abstractmethod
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
        """One page of the log, newest first, by KEYSET (D4).

        ``collection_ids`` is a SET of collections, already authorized and
        already free of repeats by the caller (``bitacora-seleccion-multiple``,
        D4): deduplication lives in ONE place, the authorization service, and
        not here. The page is ONE sequence over every collection of the set,
        ordered by the same global ``(occurred_at, seq)`` key, so the cursor is
        the same and continues across collections. With one collection the
        pages are exactly those of the scalar port this replaced. An EMPTY set
        MUST raise ``ValueError``: answering it with zero rows would be a 200
        that says "there are no events", which is a lie.

        The order MUST be ``(occurred_at DESC, seq DESC)`` — the same composite
        key as the listing index — and the boundary MUST be a row comparison
        against the cursor, never an ``OFFSET``. Under the concurrent inserts
        that are this table's normal state, ``OFFSET`` skips and duplicates rows
        between pages; the keyset cannot.

        ``last_seen_at`` of ``drive_file_state`` MUST NOT be the axis (D11): it
        is also the fairness key of dispatch and the engine moves it with nothing
        else happening, so ordering by it would produce a chronology that lies.

        ``file_id`` narrows the page to the history of ONE file, with the same
        response shape and the same pagination. It is the natural question from
        the sources screen and ``ix_drive_sync_file_events_file`` makes it cheap.

        ``unattributed`` asks for THE OTHER BUCKET: the events whose
        ``collection_id`` is NULL. Three of the 25 codes are emitted that way
        because they have no collection to belong to — ``unattributed`` (a file
        outside every linked folder), ``cursor_held`` and ``budget_starved``
        (both per drive) — and in SQL an equality against ``NULL`` is never
        true, so a listing with only the collection predicate cannot return a
        single one of them, ever. It MUST be a separate scope and never an
        ``OR``: measured, the ``OR`` gives up the listing index (1116 buffers
        against 5), and it would put events about files that belong to NO
        collection on page one of EVERY collection.

        ``collection_ids`` stays REQUIRED in that mode. It is not read by the
        predicate; it is the caller's RBAC scope, authorized WHOLE even though
        the bucket is org-wide and does not depend on the selection.

        Keyword-only on purpose: four scalars in a row is how a caller swaps two
        of them and the listing quietly answers a different question.
        """
        ...

    @abc.abstractmethod
    async def corpus_run_health(
        self, *, org_id: str, collection_ids: Sequence[str]
    ) -> tuple[CorpusRunHealth, ...]:
        """One entry per distinct drive of the AUTHORIZED collections, ordered by drive.

        The API's reading (spec ``api-endpoints``
        §la-bitacora-publica-la-salud-de-las-corridas-de-corpus). A drive with
        no ``ok`` or ``failed`` corpus run has no entry. The org is scoped by
        RLS through the GUC the adapter sets; the collections by the set, which
        the caller already authorized. An EMPTY set MUST raise ``ValueError``,
        for the same reason ``list_events`` does: ``()`` would say "no runs".
        """
        ...

    @abc.abstractmethod
    async def corpus_failure_streak(self, *, org_id: str, drive_id: str) -> CorpusRunHealth | None:
        """The same reading for ONE drive, for the worker's alert; ``None`` without runs.

        Same body as ``corpus_run_health`` with a per-drive scope, so the worker
        and the screen cannot disagree about the streak. ``collection_ids`` is
        empty: the worker names no selection.
        """
        ...
