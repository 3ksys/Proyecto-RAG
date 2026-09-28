"""GET /collections/{collection_id}/drive-sync-events — the Drive sync log, read-only.

``drive-sync-event-log``, design **D4** (keyset pagination, opaque cursor, no
total), **D10** (the log is the voice of the ENGINE; the API only reads) and
**D12** (RBAC). Spec: ``api-endpoints``
§``get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset``.

RBAC: ``require_admin_subject()``, THE SAME GATE AS THE SOURCES SCREEN
----------------------------------------------------------------------
The collection in the caller's resolved set AND the Admin subject
(admin-acceso-completo-y-shell, design D2/D6; api-endpoints
§la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin). D12 of
drive-sync-event-log chose "the same scope as the sources listing" and rejected
``require_admin_subject()`` as STRICTER than that screen; the rule still holds,
the premise changed: both screens are Admin-only now, by decision of the user.
No named permission was invented (``ver_bitacora_de_sincronizacion`` stays
rejected). It also closes the unattributed bucket: ``unattributed=true``
returns ORG-scoped events, which any subject with ONE collection used to read.

THE ROUTE IS COLLECTION-SCOPED AND NOT BARE, ON PURPOSE
--------------------------------------------------------
``{collection_id}`` in the path is the condition under which the guardrail
``test_no_protected_endpoint_allows_optional_project_id`` covers this route for
free (same argument as the docstring of ``sources.get_supported_formats``). A bare route would
either be public — leaking Drive file names — or the app's first
auth-without-RBAC route.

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
from mobeats_kb.api.dependencies.rbac import require_admin_subject
from mobeats_kb.api.schemas.drive_sync_events import (
    DriveSyncEventOut,
    DriveSyncEventPageResponse,
    DriveSyncEventsQuery,
    DriveSyncScheduleOut,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.drive_sync_schedule import (
    DRIVE_SYNC_CRON_MINUTES,
    drive_sync_is_scheduled,
)
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.drive_sync_event_log_port import (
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
    "/collections/{collection_id}/drive-sync-events",
    response_model=DriveSyncEventPageResponse,
    summary="List the Drive sync log of a collection (read-only, keyset paginated)",
    tags=["drive-sync-events"],
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — the collection is not in the caller's scope",
        },
        422: {
            "model": ProblemDetail,
            "description": "Page size above the ceiling, or a cursor that does not decode",
        },
    },
)
async def list_drive_sync_events(
    collection_id: str,
    query: Annotated[DriveSyncEventsQuery, Query()],
    claims: Annotated[Claims, Depends(require_admin_subject())],
    log: Annotated[DriveSyncEventLogPort, Depends(get_drive_sync_event_log)],
) -> DriveSyncEventPageResponse:
    """Return one keyset page of the collection's sync log, newest first.

    Security:
      - RBAC: ``require_admin_subject()`` — the collection in the caller's
        resolved set AND the Admin subject, same as the sources listing.
      - RLS: the adapter names the tenant with ``set_config('app.current_org_id',
        ..., true)`` inside its own transaction. Without the GUC the policy sees
        ``NULLIF('', '')::uuid = NULL`` and returns 0 rows — fail-closed.
      - The collection is scoped by the ``WHERE`` of the query and by nothing
        else, which is why it has an integration test of its own
        (``test_drive_sync_events_are_scoped_to_the_callers_collection``).

    ``unattributed=true`` answers with THE OTHER BUCKET — the events whose
    ``collection_id`` is NULL, which is the only way to reach ``unattributed``,
    ``cursor_held`` and ``budget_starved``. The collection in the path is not
    read by that query; it stays the authorization scope, which is what keeps
    this route collection-scoped and therefore covered by
    ``test_no_protected_endpoint_allows_optional_project_id``.

    Response shape (D4): ``{events: [...], next_cursor: str | null,
    sync_schedule: {enabled, minutes_past_hour}}`` and NO total. A ``COUNT(*)``
    over the largest table of the system is exactly the query that degrades,
    and an estimate would be a number that lies; the screen says "older /
    newer" with the cursor, never "1 - 50 of 12,480".
    """
    page = await log.list_events(
        org_id=claims.org_id,
        collection_ids=(collection_id,),
        limit=query.limit,
        before=_decoded(query.before),
        file_id=query.file_id,
        unattributed=query.unattributed,
    )
    return DriveSyncEventPageResponse(
        events=[DriveSyncEventOut.from_record(record) for record in page.events],
        next_cursor=page.next_cursor,
        sync_schedule=_sync_schedule(),
    )
