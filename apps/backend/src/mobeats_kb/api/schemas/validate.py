"""Pydantic schemas for POST /validate/test-case (B3.2).

Reconciliation note (design §2.1 is the source of truth):
  - ValidateResponse field is "is_valid" (NOT "valid" — old spec)
  - ValidateResponse has status="not_implemented_until_b5"
  - The response shape is the STABLE contract; B5 fills the real validator.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ValidateRequest(BaseModel):
    """Request body for POST /validate/test-case.

    Args:
        project_id: The project context for RBAC authorization.
        test_case: The test case payload to validate (schema is open in B3).
    """

    project_id: str
    test_case: dict[str, Any] = {}


class ValidateResponse(BaseModel):
    """Response body for 200 OK on POST /validate/test-case.

    B3 returns the stable contract shape with placeholder values.
    B5 wires the real validator without changing this schema.

    Fields:
        is_valid: Validation result (None until B5 — the real validator runs there).
        issues: List of validation issues found (empty until B5).
        status: Lifecycle status — "not_implemented_until_b5" in B3.

    RECONCILIATION: field name is "is_valid" per design §2.1 (the old spec used
    "valid": True — that was incorrect and has been aligned to the design).
    """

    is_valid: bool | None = None
    issues: list[Any] = []
    status: str = "not_implemented_until_b5"
