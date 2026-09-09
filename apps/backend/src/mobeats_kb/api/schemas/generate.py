"""Pydantic schemas for POST /documents/generate (B3.2).

The endpoint enqueues a generation job and returns 202 Accepted with the
job_id and a status_url for polling. The actual document generation is B5.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class GenerateRequest(BaseModel):
    """Request body for POST /documents/generate.

    Args:
        collection_id: The collection to generate the document for (RBAC scope).
        template: Template identifier (e.g. "report", "summary").
        parameters: Optional template parameters (schema is open in B3).
    """

    collection_id: str
    template: str = "report"
    parameters: dict[str, Any] = {}


class GenerateResponse(BaseModel):
    """Response body for 202 Accepted on POST /documents/generate.

    Fields:
        job_id: UUID of the enqueued generation job.
        status_url: URL to poll for job status (e.g. "/jobs/{job_id}").
    """

    job_id: str
    status_url: str
