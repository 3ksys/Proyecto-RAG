"""GET /drive-sync-events — the Drive sync log of one or more collections, read-only.

``drive-sync-event-log``, design **D4** (keyset pagination, opaque cursor, no
total), **D10** (the log is the voice of the ENGINE; the API only reads) and
**D12** (RBAC). Spec: ``api-endpoints``
§``get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset``.

RBAC: ``require_admin_subject_many()``, THE ADMIN SUBJECT OVER EVERY ID
------------------------------------------------------------------------
EVERY collection of ``?collection_id=a&collection_id=b`` in the caller's
resolved set AND the Admin subject (bitacora-seleccion-multiple, design D2;
api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin).
It is the sources screen's gate applied to a set: a foreign id, a blank id or
an empty list is 403, NEVER a silent intersection that lists the rest. No named
permission was invented (``ver_bitacora_de_sincronizacion`` stays rejected),
and the unattributed bucket stays Admin-only.

THE ROUTE IS BARE, AND REPLACES THE COLLECTION-SCOPED ONE (D1)
---------------------------------------------------------------
It used to be ``/collections/{collection_id}/drive-sync-events``, collection-
scoped "so that the guardrail covers it". That was a MEANS: the end -- no
collection route left without a guard -- is now held by guards of its own,
changed in the same commit as this route: ``_is_protected`` recognizes the
fifth factory, ``test_every_multi_collection_route_requires_a_collection_id_list``
demands the required list, and the sources/sync-log guard finds this route by
the ``drive-sync-events`` segment anywhere in the path. The old route is
retired, not kept next to this one: two routes for the same read would be two
ways of authorizing it.

THE ORDER OF ANSWERS IS 401 -> 403 -> 422
------------------------------------------
The dependency runs before the query model is validated, so the ceiling of
``COLLECTION_IDS_MAX`` ids, the ``limit`` and the cursor answer 422 only to a
caller who is already authorized: the shape of a request is not revealed to anyone else.

A MALFORMED CURSOR IS 422, AND NEVER "FROM THE BEGINNING"
----------------------------------------------------------
``decode_cursor`` raises and this handler maps that to a validation error over
the ``before`` query parameter. Degrading to the first page answers page 40 with
page 1 and reports success: a plausible, false answer the caller cannot detect.

WHY THE 422 IS A ``RequestValidationError`` AND NOT ``HTTPException(422)``
---------------------------------------------------------------------------
``_http_exception_handler`` deliberately SUPPRESSES ``exc.detail`` (it may carry
internal paths, ids or table names) and 422 is absent from its whitelist, so an
``HTTPException(422, detail="...")`` reaches the client as a bare "HTTP Error".
A caller could then not tell a bad cursor from a bad ``limit`` — and neither
could a test, which is how a "malformed cursor returns 422" test passes for the
wrong reason. Raising the validation error routes it to
``_validation_error_handler``, whose detail is specific BY DESIGN because it
tells the client what to fix, and the message here names the parameter and
carries no value the caller did not send.

THE CURSOR TRAVELS DECODED
---------------------------
What crosses the port is ``EventCursor``, the typed pair — never the opaque
string. It is caller input that ends up in a ``WHERE``, and the adapter binds
the two halves as parameters (see the repository's ``_AND_BEFORE``), so no part
of it is ever interpolated into SQL text.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError

from mobeats_kb.api.dependencies import get_drive_sync_event_log
from mobeats_kb.api.dependencies.rbac import AuthorizedCollections, require_admin_subject_many
from mobeats_kb.api.schemas.drive_sync_events import (
    COLLECTION_IDS_MAX,
    DriveSyncEventOut,
    DriveSyncEventPageResponse,
    DriveSyncEventsQuery,
    DriveSyncRunHealthOut,
    DriveSyncScheduleOut,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.drive_sync_events import (
    CONSECUTIVE_FAILURES_ALERT_THRESHOLD,
    CURSOR_HELD_ALERT_RUNS,
)
from mobeats_kb.application.services.drive_sync_schedule import (
    DRIVE_SYNC_CRON_MINUTES,
    drive_sync_is_scheduled,
)
from mobeats_kb.ports.drive_sync_event_log_port import (
    CorpusRunHealth,
    DriveSyncEventLogPort,
    EventCursor,
    InvalidEventCursor,
    decode_cursor,
)

router = APIRouter()


def _sync_schedule() -> DriveSyncScheduleOut:
    """The schedule the worker keeps, from the constant it registers the cron with.

    The minutes come from ``application/services/drive_sync_schedule.py`` and
    NOT from ``worker_settings``, which this process cannot import (it pulls in
    ``arq``). ``enabled`` evaluates the same two settings ``run_drive_sync``
    does; API and worker read the same ConfigMap and Secret in the chart, so the
    answer here is the worker's.
    """
    settings = get_settings()
    return DriveSyncScheduleOut(
        enabled=drive_sync_is_scheduled(
            enabled=settings.drive_sync_enabled,
            sweep_dsn=settings.drive_sync_database_url,
        ),
        minutes_past_hour=sorted(DRIVE_SYNC_CRON_MINUTES),
    )


def _run_health_out(health: CorpusRunHealth) -> DriveSyncRunHealthOut:
    """Project one drive's health, with ``alerting`` decided HERE (design D8).

    The threshold is the constant the worker logs at, so the screen and the
    ERROR line can never disagree about what "failing" means. ``last_outcome``
    is validated by the schema's ``Literal``: the adapter reads only ``ok`` and
    ``failed`` rows, and anything else is a 500, never a silent pass-through.

    Two causes, each with its own constant (correction RESILIENCE-001): the
    failure streak, and a cursor held for ``CURSOR_HELD_ALERT_RUNS`` ok runs.
    ``alerting`` is EITHER, so an indefinite hold that records ``ok`` is no
    longer a silent outage.
    """
    failures_alerting = health.consecutive_failures >= CONSECUTIVE_FAILURES_ALERT_THRESHOLD
    held_alerting = health.held_runs >= CURSOR_HELD_ALERT_RUNS
    return DriveSyncRunHealthOut.model_validate(
        {
            "drive_id": health.drive_id,
            "collection_ids": list(health.collection_ids),
            "consecutive_failures": health.consecutive_failures,
            "failing_since": health.failing_since,
            "last_error_code": health.last_error_code,
            "last_run_id": health.last_run_id,
            "last_run_at": health.last_run_at,
            "last_outcome": health.last_outcome,
            "held_runs": health.held_runs,
            "cursor_held_since": health.cursor_held_since,
            "failures_alerting": failures_alerting,
            "held_alerting": held_alerting,
            "alerting": failures_alerting or held_alerting,
        }
    )


def _decoded(before: str | None) -> EventCursor | None:
    """Decode the opaque cursor, or answer 422. There is no third branch."""
    if before is None:
        return None
    try:
        return decode_cursor(before)
    except InvalidEventCursor as exc:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ("query", "before"),
                    "msg": (
                        "cursor is not readable; it must be a continuation cursor "
                        "returned by a previous page"
                    ),
                    "input": None,
                }
            ]
        ) from exc


@router.get(
    "/drive-sync-events",
    response_model=DriveSyncEventPageResponse,
    summary="List the Drive sync log of one or more collections (read-only, keyset paginated)",
    tags=["drive-sync-events"],
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": (
                "Forbidden — an empty selection, a blank id, an id outside the caller's "
                "resolved set, or a subject that is not the Admin"
            ),
        },
        422: {
            "model": ProblemDetail,
            "description": (
                f"More than {COLLECTION_IDS_MAX} collection ids, page size above the "
                "ceiling, or a cursor "
                "that does not decode"
            ),
        },
    },
)
async def list_drive_sync_events(
    query: Annotated[DriveSyncEventsQuery, Query()],
    authorized: Annotated[AuthorizedCollections, Depends(require_admin_subject_many())],
    log: Annotated[DriveSyncEventLogPort, Depends(get_drive_sync_event_log)],
) -> DriveSyncEventPageResponse:
    """Return one keyset page of the selected collections' sync log, newest first.

    ONE sequence over every selected collection, ordered by ``(occurred_at,
    seq)`` descending, with the same opaque cursor; with a single collection the
    pages are the ones the retired route answered.

    Security:
      - RBAC: ``require_admin_subject_many()`` — every id in the caller's
        resolved set AND the Admin subject. The port receives
        ``authorized.collection_ids`` (deduplicated, in order), NEVER
        ``query.collection_id``: the raw query would list every event of a
        repeated id twice.
      - RLS: the adapter names the tenant with ``set_config('app.current_org_id',
        ..., true)`` inside its own transaction. Without the GUC the policy sees
        ``NULLIF('', '')::uuid = NULL`` and returns 0 rows — fail-closed.
      - The collections are scoped by the per-branch predicate of the query and
        by nothing else, which is why they have integration tests of their own
        (``test_drive_sync_events_are_scoped_to_the_callers_collection``,
        ``test_the_listing_never_returns_a_collection_that_was_not_asked_for``).

    ``unattributed=true`` answers with THE OTHER BUCKET — the events whose
    ``collection_id`` is NULL, which is the only way to reach ``unattributed``,
    ``cursor_held`` and ``budget_starved``. That query does not read the
    selection; the selection stays the authorization scope and is authorized in
    full, so a foreign id is 403 here too.

    Response shape (D4): ``{events: [...], next_cursor: str | null,
    sync_schedule: {enabled, minutes_past_hour}, run_health: [...]}`` and NO total.

    ``run_health`` is ONE extra read over ``authorized.collection_ids`` -- the
    same set the listing receives, NEVER ``query.collection_id`` -- and it
    ignores ``before``, ``file_id`` and ``unattributed`` on purpose: it
    describes the drive, not the page (api-endpoints
    §la-bitacora-publica-la-salud-de-las-corridas-de-corpus). Same gate, no new
    permission; the org comes from RLS through the adapter's GUC. A ``COUNT(*)``
    over the largest table of the system is exactly the query that degrades,
    and an estimate would be a number that lies; the screen says "older /
    newer" with the cursor, never "1 - 50 of 12,480".
    """
    page = await log.list_events(
        org_id=authorized.claims.org_id,
        collection_ids=authorized.collection_ids,
        limit=query.limit,
        before=_decoded(query.before),
        file_id=query.file_id,
        unattributed=query.unattributed,
    )
    health = await log.corpus_run_health(
        org_id=authorized.claims.org_id,
        collection_ids=authorized.collection_ids,
    )
    return DriveSyncEventPageResponse(
        events=[DriveSyncEventOut.from_record(record) for record in page.events],
        next_cursor=page.next_cursor,
        sync_schedule=_sync_schedule(),
        run_health=[_run_health_out(entry) for entry in health],
    )
