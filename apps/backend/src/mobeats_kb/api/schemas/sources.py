"""Pydantic schemas for sources endpoints (B3.2 + B3.6 + Phase 2).

Reconciliation note (design §2.1 is the source of truth):
  - POST response is 201 + {source_id, job_id, status="queued"}
    (NOT 202+status_url — that was the old spec; design/tasks confirm 201)
  - GET /collections/{id}/sources response is {sources: list[SourceSummary]}
    (Phase 2, R-GS-02/R-GS-06)

B3.6 (Fase 4): config is now a typed SourceConfig discriminated union
(Field(discriminator="type")). Unknown types or missing required fields raise
ValidationError → RequestValidationError → 422 application/problem+json.

The domain entity Source.config remains dict[str, object] OPAQUE — the handler
calls config.model_dump() before enqueueing/persisting so the domain never
receives a Pydantic model (requirement: config-opaco-en-la-entidad).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.source_config import SourceConfig
from mobeats_kb.application.services.drive_file_transitions import (
    LIVE_STATES,
    REMOVED_STATE,
)

# ---------------------------------------------------------------------------
# SyncStatus — the CLOSED set GET /collections/{id}/sources publishes
# (drive-shared-drive-sync, tasks 0.1 + 0.4 C1)
#
# It is a PROJECTION of `drive_file_state.state`, never a rename. The internal
# machine (application/services/drive_file_transitions.py) and the published
# contract are two LAYERS: the design owns the first, the spec owns the second,
# and this module is the single place the two meet.
#
# Seven values, not five. `api-endpoints` says "como minimo" the five it norms
# in prose, and two more are required on top:
#   - `not_synced`, because a source outside Drive governance MUST report a
#     value of the same closed set and never an ambiguous `null`;
#   - `removed_in_drive`, because under the R2 retention policy the raw copy is
#     kept for BOTH a 404 and a move, so the state is the only thing that tells
#     "it was deleted in Drive and we kept the copy" apart from "somebody moved
#     it between folders" — two situations that ask the Admin for different
#     actions (0.4 C1).
# ---------------------------------------------------------------------------

SyncStatus = Literal[
    "not_synced",
    "pending",
    "synced",
    "suspended_by_move",
    "removed_in_drive",
    "access_lost",
    "ingestion_error",
]

#: The same seven as a runtime tuple, in the same order, so a test can assert
#: the whole closed set rather than membership one value at a time.
SYNC_STATUSES: tuple[str, ...] = (
    "not_synced",
    "pending",
    "synced",
    "suspended_by_move",
    "removed_in_drive",
    "access_lost",
    "ingestion_error",
)

#: internal `drive_file_state.state` -> published `SyncStatus`.
#: `tombstoned` is deliberately ABSENT: a human deleted that source, its row is
#: soft-deleted, and there is no live row left to render (tasks 0.1).
_PUBLISHED_BY_FILE_STATE: dict[str, SyncStatus] = {
    "pending": "pending",
    "ingested": "synced",
    "suspended": "suspended_by_move",
    REMOVED_STATE: "removed_in_drive",
    "access_lost": "access_lost",
}

#: The three that describe the document's CURRENT GOVERNANCE, as opposed to the
#: outcome of its last ingestion attempt. They win over `ingestion_error`
#: (tasks 0.1 note 4): a file whose last ingestion failed and which was THEN
#: moved is `suspended_by_move`, because the move is the actionable fact now.
_GOVERNANCE_STATUSES: frozenset[str] = frozenset(
    {"suspended_by_move", "removed_in_drive", "access_lost"}
)

#: Fail LOUDLY at import time if the state machine grows a live state nobody
#: projected. The alternative — the `.get()` below quietly returning
#: `not_synced` — would publish "this source is not under sync" for a file the
#: engine is actively governing, which is the exact class of lying label this
#: cycle exists to remove.
_UNPROJECTED_LIVE_STATES = set(LIVE_STATES) - set(_PUBLISHED_BY_FILE_STATE)
if _UNPROJECTED_LIVE_STATES:  # pragma: no cover - guarded by a unit test
    raise RuntimeError(
        "drive_file_state live states with no published projection: "
        f"{sorted(_UNPROJECTED_LIVE_STATES)}"
    )


def project_sync_status(*, file_state: str | None, ingestion_status: str) -> SyncStatus:
    """Project one source's sync facts onto the closed published set.

    TOTAL by construction: every input returns a member of ``SYNC_STATUSES``.
    Never raises and never returns ``None`` — an ambiguous `null` in this field
    is exactly what the spec forbids.

    Precedence, in the order the branches below read (tasks 0.1 note 4):

    1. **No ``drive_file_state`` row at all -> ``not_synced``.** The presence of
       the row, not ``source_type``, is what decides: a `google_drive` source
       created by hand is not under sync governance either, and saying it is
       would be a claim the engine cannot back. This also means a FAILED manual
       source reports ``not_synced`` and not ``ingestion_error`` — its ingestion
       failure is already named by the `Estado` column, and repeating it here
       would pack two facts into one column (tasks 0.4 C2).
    2. **Governance beats a stale ingestion failure.** Suspended / removed /
       access-lost describe where the document stands NOW; ``failed`` describes
       the last ingestion attempt, which is no longer the actionable datum.
    3. **``ingestion_error`` beats ``synced``/``pending``.** Without this a
       failed source would publish as synchronised (tasks 0.1 note 2).

    Args:
        file_state: ``drive_file_state.state`` for this source, or ``None``
            when no row references it.
        ingestion_status: ``sources.status`` — the INGESTION column, which C2
            keeps free of every sync fact.

    Returns:
        One of ``SYNC_STATUSES``.
    """
    if file_state is None:
        return "not_synced"
    published = _PUBLISHED_BY_FILE_STATE.get(file_state)
    if published in _GOVERNANCE_STATUSES:
        return published
    if ingestion_status == "failed":
        return "ingestion_error"
    if published is None:
        # `tombstoned`, or a state this projection does not know. Unreachable
        # for `tombstoned` (the source row is soft-deleted, so the listing never
        # selects it) and impossible for anything else while the import-time
        # guard above holds. It degrades to the ONE value that asserts no
        # governance fact rather than inventing one.
        return "not_synced"
    return published


def strip_sensitivity_segment(relative_path: str | None) -> str | None:
    """Drop the FIRST segment of a stored Drive path (design D19).

    That first segment IS the sensitivity folder (`Confidencial`, `Restringido`,
    `Publico interno`), and showing it leaks the document's classification to
    somebody who has no business reading it.

    THE TRIM LIVES HERE AND NOT IN THE CLIENT, and that is the whole decision.
    Trimming in the frontend leaves the classified segment travelling inside the
    JSON, so it trims nothing where it matters. It does not live in the query
    either: the same ``drive_file_state`` row feeds other readers (exports,
    citations) that need the complete value, and each of them would have to
    remember. The stored value stays COMPLETE (spec `drive-sync`
    ruta-relativa-almacenada-completa).

    Args:
        relative_path: the stored path, first segment included, or ``None`` for
            a source with no Drive row.

    Returns:
        The path without its first segment; ``None`` when there is no path, and
        ``None`` again when the file sits at the root of the linked folder (the
        path is then the sensitivity folder plus the filename, so what is left
        after the trim is the filename alone — see the tests; a path with NO
        separator at all is the sensitivity folder by itself and yields
        ``None``, never that single classifying segment).
    """
    if not relative_path:
        return None
    _, separator, tail = relative_path.partition("/")
    if not separator or not tail:
        return None
    return tail


class CreateSourceRequest(BaseModel):
    """Request body for POST /collections/{collection_id}/sources.

    Args:
        name: Human-readable name for the source.
        config: Source configuration validated by the SourceConfig discriminated
            union (Fase 4 / B3.6). The 'type' field routes to the correct
            concrete model (GoogleDriveConfig, OpenProjectConfig, etc.).
            Unknown types or missing required fields → 422.
    """

    name: str
    config: SourceConfig


class CreateSourceResponse(BaseModel):
    """Response body for 201 Created on POST /collections/{collection_id}/sources.

    Fields:
        source_id: UUID of the newly created source.
        job_id: UUID of the enqueued ingestion job (via QueuePort).
        status: Initial job status — always "queued" at creation time.
    """

    source_id: str
    job_id: str
    status: str = "queued"


class SourceSummary(BaseModel):
    """Read-only summary of an ingested source for the DocumentsPanel (Phase 2, R-GS-02/R-GS-06).

    Fields:
        name: Human-readable name of the source.
        type: Source type (one of: google_drive, openproject, transcript, video, manual).
             JSON field name is 'type' — populated from the source_type DB column via
             validation_alias so the frontend+backend agree on the key name 'type'.
        status: Ingestion status (queued, processing, completed, failed, pending_transcription).
        chunk_count: Count of non-deleted chunks (chunks.deleted_at IS NULL) for this source.
                     Sources with 0 active chunks appear with chunk_count=0 (LEFT JOIN).
        id: The source's unique identifier (web-source-upload-and-delete), so a
            specific row can be targeted for deletion. Appended to
            `_LIST_SOURCES_SQL` in api/routers/sources.py right after the
            original 4 columns (name, type, status, chunk_count), which keep
            their exact prior positional mapping. No longer the LAST column —
            see `failure_code` below (sources-debt-paydown).
        failure_code: Closed-set classification of a `failed` source's raw
            diagnostic (sources-debt-paydown, design.md D7), or `None` when the
            source is not `failed` or its raw diagnostic predates this field.
            One of the closed set `parse_failed`, `persistence_failed`,
            `storage_failed`, `timeout_failed`, `orphaned`,
            `drive_fetch_failed`, `drive_too_large`, `no_text_extracted`,
            `enqueue_failed`, `invalid_job_payload`, `embedding_throttled`,
            or the fallback `unknown` — or `None`. Computed by
            `application/services/failure_codes.py::failure_code` from
            `s.config->>'error'` — appended LAST to `_LIST_SOURCES_SQL`,
            selecting ONLY that JSONB key so a credential stored alongside it
            in `config` (e.g. `api_key` for `openproject` sources, PRD §11.3)
            never reaches the query result. The raw diagnostic string itself
            is NEVER placed on this model — only its classification (U1).
        format_label: Human-readable label for the ingested file format
            (e.g. "PDF Document", "CSV Document") — a product addition
            requested by the user during the dev smoke test, NOT part of the
            original R-GS-02 scenario and NOT present in the Figma frame for
            this table. Computed by `api/schemas/formats.py::
            label_for_content_type` from `s.config->>'content_type'`
            (appended LAST, after `failure_code`) — the SAME `_FORMAT_META`
            table `GET .../sources/formats` already serves labels from, so
            the two endpoints can never disagree about a source's format.
            `None` when the source carries no `content_type` at all (every
            connector type — google_drive/openproject/transcript/video —
            has none; only `ManualConfig` does, per `source_config.py`).
        sync_status: The source's SYNCHRONISATION state, from the closed set
            `SyncStatus` above (drive-shared-drive-sync). Projected by
            `project_sync_status` from `drive_file_state.state` (index 7 of
            `_LIST_SOURCES_SQL`) and `sources.status`. NEVER `null`: a source
            with no Drive row reports `not_synced`, which is what makes this
            column readable without a second "is it a Drive source?" question.
            This is a DIFFERENT fact from `status` above — `status` is the
            INGESTION column and carries no sync value at all (tasks 0.4 C2),
            which is why the table renders them under two separate headers.
        relative_path: The Drive path of the source WITHOUT its first segment
            (design D19), or `None` for a source with no Drive row / no path.
            The first segment is the sensitivity folder, so the trim happens
            HERE and not in the client: trimming downstream of the wire leaves
            the classification travelling inside the JSON. The stored value in
            `drive_file_state.relative_path` stays complete for the other
            readers of that row.
            Labelled here (backend), NOT as a raw MIME the frontend maps
            itself: `_FORMAT_META` and its "unmapped MIME degrades to
            itself" fallback already live on the backend, and duplicating
            that map in the frontend would create a second, driftable
            source of truth for the exact same fact.

    ALIAS RATIONALE (R-GS-02):
        The DB column is ``source_type`` (to avoid a reserved word collision) but the
        frontend contract specifies the JSON key ``type``. We use ``validation_alias``
        so the field can be constructed from positional row tuples via model_validate
        (the alias is only needed on INPUT from the DB row, not on OUTPUT serialization).
        ``populate_by_name=True`` is set so both ``source_type`` and ``type`` work on
        construction; the serialized JSON always uses the field name ``type``.
    """

    model_config = {"populate_by_name": True}

    name: str
    type: str = Field(validation_alias="source_type")
    status: str
    chunk_count: int
    id: str
    failure_code: str | None = None
    format_label: str | None = None
    sync_status: SyncStatus = "not_synced"
    relative_path: str | None = None


class DuplicateSourceNameProblem(ProblemDetail):
    """409 conflict body for a duplicate source name (source-duplicate-detection).

    Extends the base RFC 7807 ``ProblemDetail`` with 4 extension members the
    UI needs to render the two possible resolutions (design.md D3/D4).
    ``type`` is a STABLE URI the frontend keys on directly (`ApiError.type`
    already survives the client's problem+json parsing —
    ``apps/frontend/lib/api/client.ts``). Los 4 miembros de extensión de abajo
    SÍ los consume el frontend hoy (Commit C, ya entregado):
    ``CreateSourceForm`` los mapea a las props de ``DuplicateNameDialog``.

    Fields:
        existing_source_id: Canonical ``id`` of the conflicting row
            (row-derived — never the client's raw input).
        existing_source_type: The conflicting row's ``source_type``. Not a new
            oracle: already visible to the same caller via
            ``GET .../sources`` (``SourceSummary.id``/``.type``), which
            requires the same tier (design.md D3 "Fuga").
        overwrite_available: Whether the client MAY confirm overwrite for this
            conflict. CONDICIONAL en el endpoint multipart
            (``conflicting.source_type == "manual"``); fijo en ``False`` en el
            endpoint JSON, porque overwrite es multipart-only (design.md D6) —
            eso es la regla, no una pendiente.
        suggested_name: First free ``"<name> (N)"`` candidate, or ``None``
            when all 99 candidates (2..100) are taken (design.md D5).
    """

    type: str = "https://mobeats.io/problems/duplicate-source-name"
    existing_source_id: str
    existing_source_type: str
    overwrite_available: bool
    suggested_name: str | None = None


class StaleOverwriteConflictProblem(ProblemDetail):
    """409 conflict body for a fail-closed overwrite validation failure
    (source-duplicate-detection design.md D7/D8).

    Deliberately NARROWER than ``DuplicateSourceNameProblem``: no
    ``existing_source_id``/``existing_source_type`` (the client's supplied id
    failed validation — echoing an ``existing_source_id`` here could either
    leak a row from another tenant/project when the id happened to parse, or
    be misleading when it did not parse at all) and no ``suggested_name`` (a
    stale conflict is not a "pick a free name" situation — the client asked
    to replace a SPECIFIC row and that intention can no longer be honored,
    not "this name is taken").

    ``overwrite_available`` is ALWAYS ``false`` here — by construction, this
    problem is raised exactly because overwrite could not be honored.
    """

    type: str = "https://mobeats.io/problems/duplicate-source-conflict-stale"
    overwrite_available: bool = False


class ListSourcesResponse(BaseModel):
    """Response body for GET /collections/{collection_id}/sources (Phase 2, R-GS-02/R-GS-06).

    Fields:
        sources: List of source summaries for the project. Empty list when the
                 project has no ingested (non-deleted) sources.
    """

    sources: list[SourceSummary]
