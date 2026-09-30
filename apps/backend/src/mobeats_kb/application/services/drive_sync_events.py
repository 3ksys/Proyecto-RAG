"""The CLOSED vocabulary of Drive sync events, and the guard that keeps it closed.

drive-sync-event-log, design D2 / D13. Spec requirement:
`vocabulario-cerrado-de-eventos-verificado-en-tres-capas`.

This module is the SINGLE OWNER of the code set. Three other mechanisms mirror it
and each one is independent by design (D2):

  1. this module's import-time guard (below) — a code with no severity or no
     declared payload keys makes the process fail to start;
  2. `CHECK (code IN (...))` in `drive_sync_file_events` — adding a code demands
     a migration, which is a virtue for a vocabulary that wants to be stable;
  3. `tests/unit/lib/driveSyncEventsWireContract.test.ts` — reads THIS file and
     asserts exact set equality against the `DriveSyncEventCode` union of
     `types/api.ts`, the same instrument as `usersWireContract.test.ts`;
  4. `Record<DriveSyncEventCode, string>` in `lib/driveSyncEventCopy.ts` —
     omitting one copy key is a compile error.

IDENTIFIERS ARE ENGLISH snake_case, COPY IS SPANISH
---------------------------------------------------
Same rule `lib/syncStatus.ts` already states: the wire identifier is English and
the Spanish is the ACCESSIBLE LABEL, never the serialized value. The Spanish copy
lives in the frontend, not here. `collections.drive_sync_state` uses Spanish
values and that is DECLARED DRIFT (spec, Q4) — it MUST NOT be cited as precedent.

THE GUARD COMPARES AGAINST THE LIST, NEVER AGAINST AN INTEGER
--------------------------------------------------------------
There is deliberately no `len(EVENT_CODES) == 25` anywhere. D13's own heading
said "24 codes" while its table enumerated 25, and a guard wired to that integer
would have failed against CORRECT code: the natural reaction to that red is to
delete a code rather than fix the number. What the guard checks instead is
COHERENCE BETWEEN THE MAPS — every code declared on both sides, no leftover keys,
no duplicates. That property stays true when a legitimate 26th code is added and
false exactly when the vocabulary degrades.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final, Literal

if TYPE_CHECKING:
    from collections.abc import Mapping

Severity = Literal["info", "warning", "error"]

#: The closed set, in the family order of the spec table. The tuple (not a set)
#: is what makes the order reviewable in a diff and reusable verbatim by the
#: migration's `CHECK` and by the cross-language contract test.
EVENT_CODES: tuple[str, ...] = (
    # Descubrimiento
    "discovered_initial",
    "discovered_feed",
    "unattributed",
    "tombstoned_skipped",
    # Carpeta
    "folder_listing",
    "folder_active",
    "folder_listing_failed",
    "folder_deferred_lock",
    # Despacho
    "dispatched",
    "skipped_same_hash",
    "repoint_failed",
    "name_collision",
    "budget_starved",
    # Gobierno
    "suspended",
    "lifted",
    "removed_in_drive",
    "access_lost",
    "undetermined",
    "cursor_held",
    "cut_deferred_in_flight",
    # Fallo terminal
    "fetch_failed",
    "export_unsupported",
    "too_large",
    "change_isolated",
    # Chunks
    "chunks_archived",
    "chunks_purged",
)

#: Row width is bounded BY DECLARATION because retention is unlimited (D3): with
#: no purge what hurts is `bytes x rows`, not rows. The emitter truncates to this
#: length and the table repeats it as a `CHECK` — belt and braces, because the
#: emitter is the one that can be bypassed by a future call site.
MESSAGE_MAX_LENGTH: Final[int] = 2000

#: How loud each code is. `unattributed` is a WARNING and `access_lost` an ERROR
#: on purpose: the first one is today's silent hole (a file under no linked
#: folder leaves no trace at all) and the second one is the operator's cue that a
#: document stopped being reachable, not a routine transition.
EVENT_SEVERITY: dict[str, Severity] = {
    # Descubrimiento
    "discovered_initial": "info",
    "discovered_feed": "info",
    "unattributed": "warning",
    "tombstoned_skipped": "info",
    # Carpeta
    "folder_listing": "info",
    "folder_active": "info",
    "folder_listing_failed": "error",
    "folder_deferred_lock": "info",
    # Despacho
    "dispatched": "info",
    "skipped_same_hash": "info",
    "repoint_failed": "warning",
    "name_collision": "warning",
    "budget_starved": "warning",
    # Gobierno
    "suspended": "warning",
    "lifted": "info",
    "removed_in_drive": "warning",
    "access_lost": "error",
    "undetermined": "warning",
    "cursor_held": "info",
    "cut_deferred_in_flight": "info",
    # Fallo terminal
    "fetch_failed": "error",
    "export_unsupported": "error",
    "too_large": "error",
    "change_isolated": "error",
    # Chunks
    "chunks_archived": "info",
    "chunks_purged": "info",
}

#: The codes emitted WITH a `file_id` -- 20 of the 26 -- and therefore the ones
#: that carry `file_name` (spec `drive-sync-event-log`
#: §todo-evento-de-archivo-guarda-el-nombre-que-el-archivo-tenia-al-emitirse).
#: Declared here, next to the vocabulary, so the test of the payload
#: declaration and the emission test read ONE set instead of each copying it.
#:
#: Derived by subtracting the six codes that have NO file, because those are
#: the exception: a 26th code is a file event unless someone says otherwise,
#: and the emission test then demands a scenario that names its file.
FILELESS_EVENT_CODES: frozenset[str] = frozenset(
    {
        "folder_listing",
        "folder_active",
        "folder_listing_failed",
        "folder_deferred_lock",
        "budget_starved",
        "cursor_held",
    }
)
FILE_EVENT_CODES: frozenset[str] = frozenset(EVENT_CODES) - FILELESS_EVENT_CODES

#: THE CLOSED SET OF DIAGNOSTICS OF THE REMOVAL FAMILY, and why the message of
#: those three codes is NOT `str(error)`.
#:
#: `HttpDriveAdapter._translate` builds every typed Drive error as
#: `f"... {body}"` with `body = response.text[:300]` -- up to 300 bytes
#: VERBATIM of whatever Google answered. Those three codes are the only ones
#: whose message came from a Drive error, and the endpoint publishes `message`
#: with NO transformation whatsoever to any caller that has the collection in
#: its resolved set: no named permission, no admin role. The only truncation
#: anywhere in that path is to 2000 characters, seven times larger than the 300
#: that already arrive, so it cuts nothing.
#:
#: The mould is `api/routers/sources.py`, which maps a raw diagnostic onto a
#: CLOSED set (`orphaned`, `drive_fetch_failed`, ..., `unknown`) and never
#: publishes the text. Note that KNOWING what Google's body contains is not
#: required to make this call: classifying instead of publishing is right
#: whether or not it happens to carry anything sensitive today -- and nothing
#: stops Google from putting a mailbox, an internal group or a quota detail in
#: it tomorrow.
#:
#: The full error is NOT lost: it goes to the server log at the emission site,
#: which is where an operator debugging one file already looks.
#:
#: Keyed by CODE and not by exception type, because the code is already derived
#: from the verdict in `_apply_removed_verdict`: one derivation, not two that
#: can drift.
REMOVAL_DIAGNOSTICS: dict[str, str] = {
    "removed_in_drive": "Drive ya no encuentra el archivo.",
    "access_lost": "Drive nego el acceso al archivo.",
    "undetermined": (
        "Drive no contesto de forma concluyente; la decision queda para la corrida siguiente."
    ),
}

#: The OTHER published diagnostic of `removed_in_drive`: the trashed branch,
#: which writes `REMOVED_STATE` on its own without going through the verdict.
#: It never carried Drive text, so it is not part of the finding -- it lives
#: here so that ALL published copy of this family has one home.
TRASHED_DIAGNOSTIC: str = "El archivo esta en la papelera de Drive."

#: THE CLOSED SET OF DIAGNOSTICS OF `change_isolated`, one per stage
#: (spec `drive-sync-event-log`
#: §el-evento-change-isolated-publica-un-diagnostico-cerrado).
#:
#: Same reasoning as `REMOVAL_DIAGNOSTICS`: the error that triggers the
#: isolation is a typed Drive error whose text carries up to 300 bytes of
#: Google's body, so the published `message` is picked from this map by stage
#: and NEVER built from `str(error)`. The full error goes to the server log at
#: the emission site only.
#:
#: Keyed by STAGE, not by exception type, because the stage is what the
#: operator needs to know: `fetch` is the file's own `get_file`, `attribution`
#: is the resolution of its parent folders.
#:
#: Neither copy claims the file is outside every linked folder: that is
#: unknown, because attribution is exactly what failed.
ISOLATION_DIAGNOSTICS: dict[str, str] = {
    "fetch": "Drive no entrego el archivo; el cambio se omite hasta que vuelva a cambiar.",
    "attribution": (
        "No se pudo resolver la carpeta del archivo; el cambio se omite hasta que vuelva a cambiar."
    ),
}

#: How many consecutive FAILED corpus runs of one drive make it alert
#: (drive-sync-aislar-cambio-y-alertar, design D8). ONE owner for the number:
#: the API computes `run_health[].alerting` from it and the sync worker logs
#: `drive_sync_consecutive_failures` from it, so the screen and the log can
#: never disagree about when a drive is failing. It lives in the application
#: layer because both `api` and `infrastructure.workers` may import it.
#:
#: Two, not one: a single failed run is routine (a transient 5xx, a deploy),
#: and the next tick usually recovers it.
CONSECUTIVE_FAILURES_ALERT_THRESHOLD: Final[int] = 2

#: How many `ok` corpus runs of one drive WITHOUT the cursor moving make it
#: alert (correction RESILIENCE-001). A cursor held indefinitely records `ok`
#: runs forever, so the failure streak never sees the outage; this is what does.
#: Same single owner as the streak threshold: the API computes
#: `run_health[].held_alerting` from it and the worker logs
#: `drive_sync_cursor_held_too_long` from it.
#:
#: Four, roughly one hour at the 15-minute cron: one or two ticks held by an
#: in-flight deferral are the system behaving, not an outage.
CURSOR_HELD_ALERT_RUNS: Final[int] = 4

#: The payload keys each code MAY carry, and NOTHING ELSE (spec:
#: "el payload MUST limitarse a claves declaradas por código").
#:
#: These are the EXTRA facts only. `org_id`, `run_id`, `collection_id`,
#: `file_id`, `source_id`, `code`, `severity` and `occurred_at` are COLUMNS of
#: `drive_sync_file_events`, so repeating them in the jsonb would pay for the
#: same fact twice on every row of a table with unlimited retention.
#:
#: An EMPTY frozenset is a real declaration, not an omission: it says "the
#: columns and the message already carry everything this code knows". The guard
#: below distinguishes the two cases because it tests key PRESENCE in the map.
#:
#: File content and full exception tracebacks are forbidden by the same spec
#: clause; what survives of an error is the truncated `message`.
#:
#: `file_name` is declared by every code in `FILE_EVENT_CODES`: the name the
#: file had WHEN the event was emitted. It is the one fact that is not a column
#: and that the log cannot reconstruct later, because a rename overwrites the
#: only other place the name lives (`drive_file_state.relative_path`). An
#: emission site with no name to give omits the key; it never writes the
#: `file_id` in its place.
EVENT_PAYLOAD_KEYS: dict[str, frozenset[str]] = {
    # Descubrimiento
    "discovered_initial": frozenset({"file_name", "mime_type"}),
    "discovered_feed": frozenset({"file_name", "mime_type"}),
    "unattributed": frozenset({"file_name", "parents"}),
    "tombstoned_skipped": frozenset({"file_name", "state"}),
    # Carpeta
    "folder_listing": frozenset({"folder_id"}),
    "folder_active": frozenset({"folder_id", "listed"}),
    "folder_listing_failed": frozenset({"folder_id"}),
    "folder_deferred_lock": frozenset({"attempts"}),
    # Despacho
    "dispatched": frozenset({"file_name", "content_hash"}),
    "skipped_same_hash": frozenset({"file_name", "content_hash"}),
    "repoint_failed": frozenset({"file_name"}),
    "name_collision": frozenset({"file_name", "requested_name", "final_name"}),
    "budget_starved": frozenset({"corpora_in_tick"}),
    # Gobierno
    "suspended": frozenset({"file_name", "from_collection_id", "to_collection_id"}),
    "lifted": frozenset({"file_name", "to_collection_id"}),
    "removed_in_drive": frozenset({"file_name"}),
    "access_lost": frozenset({"file_name"}),
    "undetermined": frozenset({"file_name"}),
    "cursor_held": frozenset({"drive_id"}),
    "cut_deferred_in_flight": frozenset({"file_name", "reason"}),
    # Fallo terminal
    "fetch_failed": frozenset({"file_name"}),
    "export_unsupported": frozenset({"file_name", "mime_type"}),
    "too_large": frozenset({"file_name", "size", "limit"}),
    # `file_name` only at the attribution stage: at the fetch stage Drive never
    # delivered the file, so there is no name to give (the key is omitted).
    "change_isolated": frozenset({"file_name", "stage", "error_class"}),
    # Chunks
    "chunks_archived": frozenset({"file_name", "archived"}),
    "chunks_purged": frozenset({"file_name", "purged"}),
}


# ---------------------------------------------------------------------------
# Import-time guard (D2, foot 1) — fail LOUDLY, at import, naming the code.
#
# Modelled on `api/schemas/sources.py`, whose guard raises when the state machine
# grows a live state nobody projected. The alternative there was a `.get()`
# quietly publishing a lie; the alternative HERE is an event row whose severity
# defaults to something nobody chose, or a copy key dangling off an identifier no
# branch emits.
#
# Three checks, none of them a count:
#   - duplicates, because `set()` swallows them and would make the next two pass;
#   - codes with no declaration, in either map;
#   - keys in either map that the code list does not have.
# ---------------------------------------------------------------------------

_DUPLICATED = sorted({code for code in EVENT_CODES if EVENT_CODES.count(code) > 1})
if _DUPLICATED:  # pragma: no cover - guarded by a unit test
    raise RuntimeError(f"drive sync event codes listed more than once: {_DUPLICATED}")

_UNDECLARED = sorted(
    (set(EVENT_CODES) - set(EVENT_SEVERITY)) | (set(EVENT_CODES) - set(EVENT_PAYLOAD_KEYS))
)
if _UNDECLARED:  # pragma: no cover - guarded by a unit test
    raise RuntimeError(
        f"drive sync event codes with no severity/payload declaration: {_UNDECLARED}"
    )

_UNKNOWN = sorted(
    (set(EVENT_SEVERITY) - set(EVENT_CODES)) | (set(EVENT_PAYLOAD_KEYS) - set(EVENT_CODES))
)
if _UNKNOWN:  # pragma: no cover - guarded by a unit test
    raise RuntimeError(f"drive sync event declarations for codes that do not exist: {_UNKNOWN}")


def resolve_event_file_name(
    payload: Mapping[str, Any], state_relative_path: str | None
) -> str | None:
    """The name the log shows for one event: payload, then state, then nothing.

    Spec `api-endpoints` §la-bitacora-publica-el-nombre-de-cada-archivo:

    1. ``payload["file_name"]`` -- the name AT THE MOMENT of the event. A rename
       does not rewrite history, and the log is history;
    2. the last segment of the state's ``relative_path`` -- the CURRENT name.
       It only reaches events written before the engine recorded the name;
    3. ``None``. Never the ``file_id``: the client already shows the ID when
       there is no name, and an ID dressed as a name is indistinguishable from
       a real one.

    A payload name that is empty or not a string falls through to the state:
    the payload is JSON a past version of the engine wrote, not a type this
    function can trust.
    """
    name = payload.get("file_name")
    if isinstance(name, str) and name:
        return name
    if state_relative_path:
        return state_relative_path.rsplit("/", 1)[-1] or None
    return None
