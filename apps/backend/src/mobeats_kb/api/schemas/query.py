"""Pydantic schemas for POST /query (B3.2 + F6).

Reconciliation note (design §2.1 is the source of truth):
  - QueryRequest field is "question" (NOT "query_text" — old spec)
  - QueryResponse has status="not_implemented_until_b5" (NOT job_id:null — old spec)
  - The response shape is the STABLE contract; B5 fills in the real RAG logic
    without changing the schema.
  - F6 adds confidence (float | None, default None) — additive; B3 tests that build
    QueryResponse without it continue to pass (backward compatible default).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """Request body for POST /query.

    Args:
        project_id: The project to query against (used for RBAC and RAG scope).
        question: The natural language question to answer (design §2.1 field name).
        top_k: Number of source chunks to retrieve (default 10, bounded 1..100).
    """

    project_id: str
    question: str
    # Bounded so an invalid value is rejected at the edge (422) instead of reaching
    # the SQL `LIMIT :k`: top_k <= 0 would make Postgres raise "LIMIT must not be
    # negative" -> an unhandled 500; an unbounded large value is an over-retrieval cost.
    top_k: int = Field(default=10, gt=0, le=100)


class QueryResponse(BaseModel):
    """Response body for 200 OK on POST /query.

    B3 returns the stable contract shape with placeholder values.
    F6 wires the real RAG pipeline and adds confidence.

    Fields:
        answer: The generated answer (None until F6 real pipeline).
        sources: List of source chunks used (empty until F6).
        status: Lifecycle status — "ok" in F6.
        confidence: Reranker confidence score (float | None); 0.0 means no context
            was found; None means the pipeline did not compute a score.
            Additive field — defaults to None for backward compatibility with B3.
    """

    answer: str | None = None
    sources: list[dict[str, Any]] = []
    status: str = "not_implemented_until_b5"
    confidence: float | None = None
