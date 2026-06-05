"""Pydantic schemas for POST /projects/{project_id}/sources (B3.2).

Reconciliation note (design §2.1 is the source of truth):
  - Response is 201 + {source_id, job_id, status="queued"}
    (NOT 202+status_url — that was the old spec; design/tasks confirm 201)

SourceConfig discriminated union is DEFERRED to Fase 4 (B3.6).
In B3.2, config is a plain dict[str, object] placeholder. The endpoint
validates that config is a JSON object; detailed type validation comes in B3.6.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class CreateSourceRequest(BaseModel):
    """Request body for POST /projects/{project_id}/sources.

    Args:
        name: Human-readable name for the source.
        config: Source configuration dict. In B3.2 this is an opaque dict
            placeholder; Fase 4 (B3.6) replaces it with a typed discriminated
            union (SourceConfig) keyed on the 'type' field.
    """

    name: str
    config: dict[str, Any] = {}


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
