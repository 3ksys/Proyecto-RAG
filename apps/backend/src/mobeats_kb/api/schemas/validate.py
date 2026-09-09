"""Pydantic schemas for POST /validate/test-case (B3.2 + F6).

Reconciliation note (design §2.1 is the source of truth):
  - ValidateResponse field is "is_valid" (NOT "valid" — old spec)
  - ValidateResponse has status="not_implemented_until_b5" (B3); F6 uses "ok"
  - The response shape is the STABLE contract; F6 wires the real validator.
  - F6 adds suggestions (list[str] | None, default None) and
    confidence (float | None, default None) — both additive; B3 tests that build
    ValidateResponse without them continue to pass.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ValidateRequest(BaseModel):
    """Request body for POST /validate/test-case.

    Args:
        collection_id: The collection context for RBAC authorization.
        test_case: The test case payload to validate — MUST be a dict.
            Pydantic enforces this at parse time; a string body yields 422.
    """

    collection_id: str
    test_case: dict[str, Any] = {}


class ValidateResponse(BaseModel):
    """Response body for 200 OK on POST /validate/test-case.

    B3 returns the stable contract shape with placeholder values.
    F6 wires the real validator and adds suggestions + confidence.

    Fields:
        is_valid: Validation result (None when no pipeline ran).
        issues: List of validation issues found.
        status: Lifecycle status — "ok" in F6.
        suggestions: Optional improvement suggestions from the LLM validator.
            Additive field — defaults to None for backward compatibility with B3.
        confidence: Reranker confidence score (float | None); 0.0 = no context.
            Additive field — defaults to None for backward compatibility with B3.

    RECONCILIATION: field name is "is_valid" per design §2.1 (the old spec used
    "valid": True — that was incorrect and has been aligned to the design).
    """

    is_valid: bool | None = None
    issues: list[Any] = []
    status: str = "not_implemented_until_b5"
    suggestions: list[str] | None = None
    confidence: float | None = None
