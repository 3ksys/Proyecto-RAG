"""Unit tests for QueryResponse schema additions (F6 — confidence field).

Spec: query-answering (additive fields, B3 backward compat)
Design: §7 (router wires confidence from reranker → response)
Tasks: F6 schema unit tests

TDD Protocol: RED → write tests first, then GREEN by adding confidence field.
"""

from __future__ import annotations

from mobeats_kb.api.schemas.query import QueryResponse, UsageInfo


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


class TestQueryResponseUsage:
    """Tests for the additive usage field on QueryResponse (B8-usage)."""

    def test_query_response_without_usage_defaults_to_none(self) -> None:
        """QueryResponse without usage arg → usage=None (backward compat)."""
        resp = QueryResponse(answer="answer", sources=[], status="ok")
        assert resp.usage is None

    def test_query_response_without_usage_serializes_as_null(self) -> None:
        """QueryResponse without usage → model_dump has 'usage': None (not omitted)."""
        resp = QueryResponse(answer="answer", sources=[], status="ok")
        data = resp.model_dump()
        assert "usage" in data
        assert data["usage"] is None

    def test_query_response_with_usage_dict_coerces_to_usage_info(self) -> None:
        """QueryResponse with usage as dict → Pydantic coerces it to UsageInfo."""
        usage_dict = {
            "input_tokens": 2000,
            "output_tokens": 500,
            "total_tokens": 2500,
            "cost_usd": 0.0135,
            "model": "us.anthropic.claude-sonnet-4-6",
        }
        resp = QueryResponse(answer="answer", sources=[], status="ok", usage=usage_dict)
        assert isinstance(resp.usage, UsageInfo)
        assert resp.usage.total_tokens == 2500
        assert resp.usage.input_tokens == 2000
        assert resp.usage.output_tokens == 500
        assert resp.usage.cost_usd == 0.0135
        assert resp.usage.model == "us.anthropic.claude-sonnet-4-6"

    def test_query_response_usage_serializes_correctly(self) -> None:
        """model_dump()['usage']['total_tokens'] is the correct integer."""
        usage_dict = {
            "input_tokens": 100,
            "output_tokens": 50,
            "total_tokens": 150,
            "cost_usd": 0.001050,
            "model": None,
        }
        resp = QueryResponse(answer="ans", sources=[], status="ok", usage=usage_dict)
        data = resp.model_dump()
        assert data["usage"]["total_tokens"] == 150
        assert data["usage"]["model"] is None

    def test_usage_info_model_defaults_to_none(self) -> None:
        """UsageInfo model field defaults to None (optional)."""
        ui = UsageInfo(input_tokens=10, output_tokens=5, total_tokens=15, cost_usd=0.0)
        assert ui.model is None

    def test_b3_subset_unaffected_by_usage_field(self) -> None:
        """B3 pattern: QueryResponse(answer=None, sources=[], status='not_impl') still valid."""
        resp = QueryResponse(answer=None, sources=[], status="not_implemented_until_b5")
        assert resp.answer is None
        assert resp.sources == []
        assert resp.status == "not_implemented_until_b5"
        assert resp.confidence is None
        assert resp.usage is None


class TestQueryResponseRetrievalAgreement:
    """Tests for the additive retrieval_agreement field (tabular-aggregation-guard D4).

    Spec: query-answering §query-response-expone-confidence.
    `confidence` is KEPT (deprecated); `retrieval_agreement` is the new, correctly
    named field carrying the identical value.
    """

    def test_query_response_without_retrieval_agreement_still_constructs(self) -> None:
        """Additive default None — existing callers that omit it keep working."""
        resp = QueryResponse(answer="a", sources=[], status="ok")
        assert resp.retrieval_agreement is None

    def test_query_response_retrieval_agreement_round_trips_via_model_dump(self) -> None:
        resp = QueryResponse(answer="a", sources=[], status="ok", retrieval_agreement=0.75)
        data = resp.model_dump()
        assert data["retrieval_agreement"] == 0.75

    def test_query_response_confidence_and_retrieval_agreement_are_independent_fields(
        self,
    ) -> None:
        """Both fields can carry the SAME value simultaneously (D4: additive, not a rename)."""
        resp = QueryResponse(
            answer="a", sources=[], status="ok", confidence=0.6, retrieval_agreement=0.6
        )
        data = resp.model_dump()
        assert data["confidence"] == 0.6
        assert data["retrieval_agreement"] == 0.6

    def test_confidence_docstring_discloses_retrieval_agreement_not_answer_correctness(
        self,
    ) -> None:
        """The field's docs must state retrieval-fusion agreement and must NOT claim
        answer correctness, context sufficiency, or arithmetic validity (D4/design's
        corrected disclaimer, stronger than the original F6 docstring)."""
        field = QueryResponse.model_fields["confidence"]
        description = (field.description or "").lower()
        assert "retrieval" in description or "fusion" in description
        # The disclaimer MUST explicitly deny answer-correctness/context-sufficiency
        # claims (negated), not merely omit the words entirely.
        assert "does not measure answer correctness" in description
        assert "context sufficiency" in description

    def test_retrieval_agreement_docstring_discloses_retrieval_fusion_semantics(self) -> None:
        field = QueryResponse.model_fields["retrieval_agreement"]
        description = (field.description or "").lower()
        assert "retrieval" in description or "fusion" in description
        assert "does not measure answer correctness" in description
