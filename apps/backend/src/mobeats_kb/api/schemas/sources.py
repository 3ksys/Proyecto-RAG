"""Pydantic schemas for sources endpoints (B3.2 + B3.6 + Phase 2).

Reconciliation note (design §2.1 is the source of truth):
  - POST response is 201 + {source_id, job_id, status="queued"}
    (NOT 202+status_url — that was the old spec; design/tasks confirm 201)
  - GET /projects/{id}/sources response is {sources: list[SourceSummary]}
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

from mobeats_kb.api.schemas.source_config import SourceConfig


class CreateSourceRequest(BaseModel):
    """Request body for POST /projects/{project_id}/sources.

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
    """Response body for 201 Created on POST /projects/{project_id}/sources.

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
            specific row can be targeted for deletion. Appended LAST to
            `_LIST_SOURCES_SQL` in api/routers/sources.py so every existing
            positional row mapping (name, type, status, chunk_count) shifts
            by nothing.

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


class ListSourcesResponse(BaseModel):
    """Response body for GET /projects/{project_id}/sources (Phase 2, R-GS-02/R-GS-06).

    Fields:
        sources: List of source summaries for the project. Empty list when the
                 project has no ingested (non-deleted) sources.
    """

    sources: list[SourceSummary]
