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


class TestQueryRequestConversationId:
    """The optional ``conversation_id`` INPUT field (task 6.1, spec `post-query`).

    Two properties, and the second one is the reason a bare ``str | None`` is not
    enough on its own: the spec says the field "MUST ser un UUID valido; un valor
    mal formado MUST responder 422". Without validation at the edge, a malformed
    value reaches ``WHERE id = :conversation_id``, asyncpg fails to coerce it, and
    the caller gets a 500 with a traceback instead of a 422.
    """

    def test_query_request_conversation_id_defaults_to_none(self) -> None:
        """Additive field — every existing caller that omits it keeps working."""
        from mobeats_kb.api.schemas.query import QueryRequest

        req = QueryRequest(project_id="proj-1", question="what is a chord?")
        assert req.conversation_id is None

    def test_query_request_accepts_a_canonical_uuid_conversation_id(self) -> None:
        from mobeats_kb.api.schemas.query import QueryRequest

        cid = "11111111-1111-1111-1111-111111111111"
        req = QueryRequest(project_id="proj-1", question="q", conversation_id=cid)
        assert req.conversation_id == cid

    def test_query_request_conversation_id_stays_a_string_not_a_uuid_object(self) -> None:
        """The declared type is ``str | None`` (task 6.1), so the router can hand the
        value straight to the port without an extra ``str()`` and the OpenAPI type
        stays ``string`` for every existing client."""
        from mobeats_kb.api.schemas.query import QueryRequest

        cid = "11111111-1111-1111-1111-111111111111"
        req = QueryRequest(project_id="proj-1", question="q", conversation_id=cid)
        assert isinstance(req.conversation_id, str)

    def test_query_request_rejects_a_malformed_conversation_id(self) -> None:
        """A non-UUID value MUST be refused at the edge (422), never forwarded to SQL."""
        import pytest as _pytest
        from pydantic import ValidationError

        from mobeats_kb.api.schemas.query import QueryRequest

        with _pytest.raises(ValidationError) as exc_info:
            QueryRequest(project_id="proj-1", question="q", conversation_id="not-a-uuid")
        assert "conversation_id" in str(exc_info.value)

    def test_query_request_rejects_an_empty_conversation_id(self) -> None:
        """An empty string is NOT the same as "absent": absent means "start a new
        conversation", while "" is a client bug that would otherwise reach SQL."""
        import pytest as _pytest
        from pydantic import ValidationError

        from mobeats_kb.api.schemas.query import QueryRequest

        with _pytest.raises(ValidationError):
            QueryRequest(project_id="proj-1", question="q", conversation_id="")

    def test_query_request_accepts_a_non_canonical_uuid_spelling(self) -> None:
        """DECLARED, not accidental: an unhyphenated or upper-case spelling of a real
        id is accepted, because asyncpg normalizes a UUID client-side before the
        comparison and the row still matches. It is safe here for one specific
        reason — the canonical id handed back to the client is ALWAYS the
        ``id::text`` read back from the database (``find_own`` /
        ``RETURNING id::text``, RISK-001), never this raw string echoed."""
        from mobeats_kb.api.schemas.query import QueryRequest

        req = QueryRequest(
            project_id="proj-1", question="q", conversation_id="11111111111111111111111111111111"
        )
        assert req.conversation_id == "11111111111111111111111111111111"


class TestQueryResponseConversationFields:
    """``conversation_id`` and ``message_id`` on the OUTPUT (task 6.2).

    Additive with a ``None`` default for schema compatibility, but the CONTRACT is
    stronger than the type: a 200 always populates both, including the turn whose
    ``answer`` is null.
    """

    def test_query_response_conversation_fields_default_to_none(self) -> None:
        from mobeats_kb.api.schemas.query import QueryResponse

        resp = QueryResponse(answer="a", sources=[], status="ok")
        assert resp.conversation_id is None
        assert resp.message_id is None

    def test_query_response_round_trips_both_new_ids(self) -> None:
        from mobeats_kb.api.schemas.query import QueryResponse

        resp = QueryResponse(
            answer="a",
            sources=[],
            status="ok",
            conversation_id="11111111-1111-1111-1111-111111111111",
            message_id="22222222-2222-2222-2222-222222222222",
        )
        data = resp.model_dump()
        assert data["conversation_id"] == "11111111-1111-1111-1111-111111111111"
        assert data["message_id"] == "22222222-2222-2222-2222-222222222222"

    def test_query_response_serializes_absent_new_ids_as_null_not_omitted(self) -> None:
        from mobeats_kb.api.schemas.query import QueryResponse

        data = QueryResponse(answer="a", sources=[], status="ok").model_dump()
        assert "conversation_id" in data
        assert "message_id" in data
        assert data["conversation_id"] is None
        assert data["message_id"] is None

    def test_pydantic_stub_status_default_survives_the_new_fields(self) -> None:
        """The ``not_implemented_until_b5`` default is a MODEL default and MUST stay
        exactly where it is (pinned twice: ``test_query_schema.py`` above and
        ``test_endpoint_schemas.py::test_query_response_defaults_contract``).

        It is ALSO the phase's sharpest trap: the handler overrides it with
        ``status="ok"``, so a return path that forgets ``status`` answers 200 with a
        body claiming the endpoint is not implemented — and this default-shape test
        keeps passing, because it tests the MODEL. The handler-side assertion lives
        in ``tests/unit/test_query_router_conversation.py``.
        """
        from mobeats_kb.api.schemas.query import QueryResponse

        assert QueryResponse().status == "not_implemented_until_b5"
        assert QueryResponse().conversation_id is None
        assert QueryResponse().message_id is None
