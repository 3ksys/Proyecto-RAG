"""Wire schemas of the Drive sync log listing.

``drive-sync-event-log``, design **D4** (keyset pagination, opaque cursor, NO
total) and **D2** (the vocabulary has ONE owner). Spec: ``api-endpoints``
§``get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset``.

THE BOUNDS ARE READ FROM ``Settings``, NOT WRITTEN AGAIN HERE
--------------------------------------------------------------
``PAGE_SIZE_DEFAULT`` and ``PAGE_SIZE_MAX`` come from the DEFAULTS declared on
:class:`Settings` (``drive_sync_event_page_size`` / ``_page_max``, cluster 4),
read off the model field rather than off a live ``get_settings()`` instance.
Two reasons, and they pull the same way:

- A Pydantic constraint is fixed when the class is defined, so it cannot follow
  an environment variable anyway. Sourcing it from the field default at least
  makes the schema and the configuration IMPOSSIBLE to drift apart in code.
- Reading ``get_settings()`` at import time would make the shape of the API
  depend on the environment of whoever imported it first — including the test
  process, where ``get_settings`` is cached and overridden.

DECLARED CONSEQUENCE: lowering ``DRIVE_SYNC_EVENT_PAGE_MAX`` in the environment
does NOT tighten this ceiling. The environment knob still decides what the
screen asks for; the schema decides what a client cannot exceed. If a deployment
ever needs a smaller HARD ceiling, it needs a check in the handler, not a
narrower literal here.

THE CEILING IS REFUSED, NEVER CLAMPED
--------------------------------------
``le=PAGE_SIZE_MAX`` answers 422. Clamping ``limit=10_000`` down to 200 would
return a page nobody asked for and report success — the same shape of lie D4
refuses for a malformed cursor.

WHAT THE RESPONSE DELIBERATELY DOES NOT CARRY
-----------------------------------------------
No total and no estimate (D4): a ``COUNT(*)`` over the largest table of the
system is exactly the query that degrades, and an estimate is a number that
lies. The page plus ``next_cursor`` is the whole contract, and ``next_cursor``
is ``None`` when the log is exhausted.

No credential identifier and no service-account configuration either, with the
same criterion as the sources listing: the field set below is CLOSED, so
publishing one more fact has to be an edit to this file rather than a value that
leaked in with a row.

Facts added by that route since: ``file_name`` on each event, resolved by the
reader (spec `api-endpoints` §la-bitacora-publica-el-nombre-de-cada-archivo),
and ``sync_schedule`` on the page (§la-bitacora-publica-la-frecuencia-del-
sincronizador) -- a description of the CRON, not of the log, so it carries no
count either. And ``run_health`` (§la-bitacora-publica-la-salud-de-las-corridas-
de-corpus): one entry per drive of the selection, read from ``drive_sync_runs``;
its ``consecutive_failures`` is a streak length, not a total of the log.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from mobeats_kb.api.settings import Settings
from mobeats_kb.application.services.drive_sync_events import Severity
from mobeats_kb.ports.drive_sync_event_log_port import DriveSyncEventRecord

__all__ = [
    "COLLECTION_IDS_MAX",
    "PAGE_SIZE_DEFAULT",
    "PAGE_SIZE_MAX",
    "DriveSyncEventOut",
    "DriveSyncEventPageResponse",
    "DriveSyncEventsQuery",
    "DriveSyncRunHealthOut",
    "DriveSyncScheduleOut",
    "Severity",
]

#: What the screen gets when it asks for nothing.
PAGE_SIZE_DEFAULT: Final[int] = int(Settings.model_fields["drive_sync_event_page_size"].default)

#: What a client cannot exceed no matter what it asks for.
PAGE_SIZE_MAX: Final[int] = int(Settings.model_fields["drive_sync_event_page_max"].default)

#: The hard ceiling of collection ids per request (bitacora-seleccion-multiple
#: D3). The cost is N x (``limit`` + 1) rows: with 50 and ``PAGE_SIZE_MAX`` it is
#: 10,050 rows in the worst case, and the URL stays around 2.6 KB, far from the
#: 8 KB line buffer of ingress-nginx. The frontend repeats this number next to
#: its page size and never sends more.
COLLECTION_IDS_MAX: Final[int] = 50


class DriveSyncEventsQuery(BaseModel):
    """The query string of the listing, validated before anything reaches SQL.

    ``before`` is the OPAQUE cursor and is typed ``str`` on purpose: decoding it
    is not a schema concern, because a decode failure has to answer 422 with a
    message that names the cursor, and a Pydantic validator would report it as a
    generic field error indistinguishable from the ceiling being exceeded.
    """

    model_config = ConfigDict(extra="forbid")

    #: DECLARED because of ``extra="forbid"``: without the field, every request
    #: would be 422. The handler does NOT read it -- it lists the set that
    #: ``require_admin_subject_many()`` authorized, deduplicated. It is here for
    #: the ceiling and for OpenAPI. No ``min_length``: an empty list is refused
    #: with 403 by the dependency BEFORE this model is validated, so the branch
    #: would be unreachable and no mutant could kill it.
    collection_id: list[str] = Field(
        max_length=COLLECTION_IDS_MAX,
        description=(
            "The collections to list, as a repeated parameter: "
            "`?collection_id=a&collection_id=b`. Every id MUST be in the caller's "
            "resolved set (403 otherwise, never a silent intersection); a repeated id "
            f"counts once. At most {COLLECTION_IDS_MAX} per request (422 above)."
        ),
    )
    limit: int = Field(
        default=PAGE_SIZE_DEFAULT,
        ge=1,
        le=PAGE_SIZE_MAX,
        description="Page size. Refused above the hard ceiling, never clamped.",
    )
    before: str | None = Field(
        default=None,
        description="Opaque continuation cursor returned by a previous page.",
    )
    file_id: str | None = Field(
        default=None,
        description="Drive file identifier: narrows the page to that file's history.",
    )
    unattributed: bool = Field(
        default=False,
        description=(
            "Ask for the events with NO collection instead of the collection's own: "
            "`unattributed`, `cursor_held` and `budget_starved`. The selection stays "
            "the authorization scope and is authorized in full."
        ),
    )


class DriveSyncEventOut(BaseModel):
    """One published event. A CLOSED field set (see the module docstring)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    code: str
    severity: Severity
    occurred_at: datetime
    collection_id: str | None
    file_id: str | None
    source_id: str | None
    message: str | None
    payload: dict[str, Any]
    #: The file's name, resolved by the reader: the one the event recorded,
    #: else the current state name, else ``null`` -- never the ``file_id``.
    file_name: str | None

    @classmethod
    def from_record(cls, record: DriveSyncEventRecord) -> DriveSyncEventOut:
        """Project the stored row onto the wire.

        ``seq`` is NOT projected. It exists as the monotonic tie-break of the
        keyset and travels only inside the opaque cursor: a client that could
        read it would start depending on it, and then the page boundary would
        stop being ours to change.
        """
        return cls(
            id=record.id,
            run_id=record.run_id,
            code=record.code,
            severity=record.severity,
            occurred_at=record.occurred_at,
            collection_id=record.collection_id,
            file_id=record.file_id,
            source_id=record.source_id,
            message=record.message,
            payload=dict(record.payload),
            file_name=record.file_name,
        )


class DriveSyncScheduleOut(BaseModel):
    """How often the automatic Drive sync runs, as the screen needs to say it.

    ``minutes_past_hour`` is the cron's own constant, sorted ascending: the
    screen derives the sentence from it and never writes a frequency of its
    own. ``enabled`` is true only when the cron actually does work.
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    minutes_past_hour: list[int]


class DriveSyncRunHealthOut(BaseModel):
    """How the corpus runs of ONE drive of the selection are going.

    Spec ``api-endpoints`` §la-bitacora-publica-la-salud-de-las-corridas-de-corpus
    (change drive-sync-aislar-cambio-y-alertar, D7-D9). It describes the DRIVE,
    not the page, so it is the same on every page, filter and bucket.

    ``alerting`` is computed by the SERVER from the constant the worker logs at
    (D8): the threshold has one owner, and the screen never writes a number of
    its own. ``last_error_code`` is an error CLASS name, never raw text.
    ``last_run_id`` lets the screen count the page events of THAT run (D9).

    Correction RESILIENCE-001: ``held_runs`` / ``cursor_held_since`` describe a
    cursor that stopped moving while the runs record ``ok``. Each cause has its
    OWN server-computed boolean -- ``failures_alerting`` and ``held_alerting`` --
    and ``alerting`` is their OR, so the screen can say WHICH cause without
    writing either threshold.
    """

    model_config = ConfigDict(extra="forbid")

    drive_id: str
    collection_ids: list[str]
    consecutive_failures: int
    failing_since: datetime | None
    last_error_code: str | None
    last_run_id: str
    last_run_at: datetime
    last_outcome: Literal["ok", "failed"]
    held_runs: int
    cursor_held_since: datetime | None
    failures_alerting: bool
    held_alerting: bool
    alerting: bool


class DriveSyncEventPageResponse(BaseModel):
    """One page and its continuation cursor. NO total, by decision (D4)."""

    model_config = ConfigDict(extra="forbid")

    events: list[DriveSyncEventOut]
    next_cursor: str | None
    sync_schedule: DriveSyncScheduleOut
    run_health: list[DriveSyncRunHealthOut]
