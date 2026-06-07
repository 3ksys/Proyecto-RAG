"""Unit tests for QueryResponse schema additions (F6 — confidence field).

Spec: query-answering (additive fields, B3 backward compat)
Design: §7 (router wires confidence from reranker → response)
Tasks: F6 schema unit tests

TDD Protocol: RED → write tests first, then GREEN by adding confidence field.
"""

from __future__ import annotations

from mobeats_kb.api.schemas.query import QueryResponse


class TestQueryResponseConfidence:
    """Test the additive confidence field on QueryResponse."""

    def test_query_response_confidence_defaults_to_none(self) -> None:
        """QueryResponse without confidence arg → confidence=None (backward compat)."""
        resp = QueryResponse(answer="some answer", sources=[], status="ok")
        assert resp.confidence is None

    def test_query_response_serializes_confidence(self) -> None:
        """QueryResponse with confidence=0.85 → JSON has confidence=0.85."""
        resp = QueryResponse(answer="answer", sources=[], status="ok", confidence=0.85)
        data = resp.model_dump()
        assert data["confidence"] == 0.85

    def test_query_response_serializes_none_confidence_as_null(self) -> None:
        """QueryResponse without confidence → serialized as null (not omitted)."""
        resp = QueryResponse(answer="answer", sources=[], status="ok")
        data = resp.model_dump()
        assert "confidence" in data
        assert data["confidence"] is None

    def test_query_response_b3_subset_still_valid(self) -> None:
        """B3 pattern: QueryResponse(answer=None, sources=[], status='not_impl') still valid.

        The B3 contract tests build QueryResponse without confidence — must not break.
        """
        resp = QueryResponse(answer=None, sources=[], status="not_implemented_until_b5")
        assert resp.answer is None
        assert resp.sources == []
        assert resp.status == "not_implemented_until_b5"
        assert resp.confidence is None  # default

    def test_query_response_confidence_zero_float(self) -> None:
        """confidence=0.0 is valid (no-context path from reranker)."""
        resp = QueryResponse(answer=None, sources=[], status="ok", confidence=0.0)
        assert resp.confidence == 0.0
