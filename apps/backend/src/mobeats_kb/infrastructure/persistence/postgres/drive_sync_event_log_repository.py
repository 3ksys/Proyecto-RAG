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
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa

from mobeats_kb.application.services.drive_sync_events import MESSAGE_MAX_LENGTH
from mobeats_kb.ports.drive_sync_event_log_port import (
    DriveSyncEvent,
    DriveSyncEventLogPort,
    DriveSyncEventPage,
    DriveSyncRun,
    EventCursor,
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


def _placeholder(column: str, index: int) -> str:
    """``:name_7`` wrapped in the cast its column needs."""
    cast = _EVENT_CASTS.get(column)
    return f"CAST(:{column}_{index} AS {cast})" if cast else f":{column}_{index}"


def _truncate(message: str | None) -> str | None:
    """Cut a message to the declared maximum, keeping the PREFIX.

    The database repeats the bound as a ``CHECK``, but that is the second line
    of defence and it is a harsh one: it would reject the whole transaction, and
    with it the file transition that shares it (D9), over a diagnostic string.
    Cutting here means a long message costs a truncation, never a lost
    transition.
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
        collection_id: str,
        limit: int,
        before: EventCursor | None = None,
        file_id: str | None = None,
    ) -> DriveSyncEventPage:
        """The keyset page. Lands with units 3.5 / 3.6 / 3.7."""
        raise NotImplementedError
