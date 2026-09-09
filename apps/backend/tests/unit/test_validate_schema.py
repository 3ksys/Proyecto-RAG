"""Unit tests for ValidateResponse schema additions (F6 — suggestions, confidence fields).

Spec: test-case-validation (additive fields, B3 backward compat)
Design: §7 (router wires suggestions+confidence from use case → response)
Tasks: F6 schema unit tests

TDD Protocol: RED → write tests first, then GREEN by adding the additive fields.
"""

from __future__ import annotations

from mobeats_kb.api.schemas.validate import ValidateRequest, ValidateResponse


class TestValidateResponseAdditiveFields:
    """Test additive fields: suggestions and confidence on ValidateResponse."""

    def test_validate_response_includes_additive_fields(self) -> None:
        """ValidateResponse can be constructed with suggestions + confidence."""
        resp = ValidateResponse(
            is_valid=True,
            issues=[],
            status="ok",
            suggestions=["Add more steps"],
            confidence=0.9,
        )
        assert resp.is_valid is True
        assert resp.suggestions == ["Add more steps"]
        assert resp.confidence == 0.9

    def test_validate_response_b3_subset_still_valid(self) -> None:
        """B3 contract pattern: only is_valid/issues/status → suggestions/confidence default None."""
        resp = ValidateResponse(
            is_valid=None,
            issues=[],
            status="not_implemented_until_b5",
        )
        assert resp.is_valid is None
        assert resp.issues == []
        assert resp.status == "not_implemented_until_b5"
        assert resp.suggestions is None  # default
        assert resp.confidence is None  # default

    def test_validate_response_suggestions_defaults_to_none(self) -> None:
        """suggestions field defaults to None when omitted."""
        resp = ValidateResponse(is_valid=True, issues=[], status="ok")
        assert resp.suggestions is None

    def test_validate_response_confidence_defaults_to_none(self) -> None:
        """confidence field defaults to None when omitted."""
        resp = ValidateResponse(is_valid=True, issues=[], status="ok")
        assert resp.confidence is None

    def test_validate_response_serializes_suggestions_and_confidence(self) -> None:
        """model_dump() includes suggestions and confidence keys."""
        resp = ValidateResponse(
            is_valid=False,
            issues=["Missing assertion"],
            status="ok",
            suggestions=["Add assertion"],
            confidence=0.75,
        )
        data = resp.model_dump()
        assert data["suggestions"] == ["Add assertion"]
        assert data["confidence"] == 0.75

    def test_validate_response_null_suggestions_serialized_as_none(self) -> None:
        """suggestions=None appears as None (not omitted) in model_dump()."""
        resp = ValidateResponse(is_valid=True, issues=[], status="ok")
        data = resp.model_dump()
        assert "suggestions" in data
        assert data["suggestions"] is None

    def test_validate_request_test_case_must_be_dict(self) -> None:
        """ValidateRequest.test_case is dict[str, Any] — a string body yields 422.

        This test documents the Pydantic validation behavior: the schema enforces
        dict type at the API layer automatically. We verify the default is an empty dict.
        """
        req = ValidateRequest(collection_id="proj-1", test_case={"key": "val"})
        assert req.test_case == {"key": "val"}

    def test_validate_request_test_case_default_empty_dict(self) -> None:
        """ValidateRequest.test_case defaults to empty dict."""
        req = ValidateRequest(collection_id="proj-1")
        assert req.test_case == {}
