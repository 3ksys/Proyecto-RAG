"""Pydantic schemas for POST /query (B3.2).

Reconciliation note (design §2.1 is the source of truth):
  - QueryRequest field is "question" (NOT "query_text" — old spec)
  - QueryResponse has status="not_implemented_until_b5" (NOT job_id:null — old spec)
  - The response shape is the STABLE contract; B5 fills in the real RAG logic
    without changing the schema.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class QueryRequest(BaseModel):
    """Request body for POST /query.

    Args:
        project_id: The project to query against (used for RBAC and RAG scope).
        question: The natural language question to answer (design §2.1 field name).
        top_k: Number of source chunks to retrieve (default 10).
    """

    project_id: str
    question: str
    top_k: int = 10


class QueryResponse(BaseModel):
    """Response body for 200 OK on POST /query.

    B3 returns the stable contract shape with placeholder values.
    B5 wires the real RAG pipeline without changing this schema.

    Fields:
        answer: The generated answer (None until B5).
        sources: List of source chunks used (empty until B5).
        status: Lifecycle status — "not_implemented_until_b5" in B3.
    """

    answer: str | None = None
    sources: list[dict[str, Any]] = []
    status: str = "not_implemented_until_b5"
