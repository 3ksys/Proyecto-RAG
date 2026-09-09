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

from pydantic import BaseModel, Field

from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.source_config import SourceConfig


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
            One of: `parse_failed | no_text_extracted | enqueue_failed |
            invalid_job_payload | unknown | None`. Computed by
            `api/routers/sources.py::_failure_code` from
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
