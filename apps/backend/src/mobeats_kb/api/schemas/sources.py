"""Pydantic schemas for POST /projects/{project_id}/sources (B3.2 + B3.6).

Reconciliation note (design §2.1 is the source of truth):
  - Response is 201 + {source_id, job_id, status="queued"}
    (NOT 202+status_url — that was the old spec; design/tasks confirm 201)

B3.6 (Fase 4): config is now a typed SourceConfig discriminated union
(Field(discriminator="type")). Unknown types or missing required fields raise
ValidationError → RequestValidationError → 422 application/problem+json.

The domain entity Source.config remains dict[str, object] OPAQUE — the handler
calls config.model_dump() before enqueueing/persisting so the domain never
receives a Pydantic model (requirement: config-opaco-en-la-entidad).
"""

from __future__ import annotations

from pydantic import BaseModel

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
