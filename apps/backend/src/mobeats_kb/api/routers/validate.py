"""Router for POST /validate/test-case (B3.2, design §2.1).

Returns the stable contract shape with placeholder values.
The real test case validator is B5; this endpoint ensures B6 can develop
against the definitive schema now.

RECONCILIATION (design §2.1 is the source of truth):
  - Response: 200 + {is_valid: null, issues: [], status: "not_implemented_until_b5"}
    (NOT "valid": true — old spec; field name is "is_valid" per design)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.validate import ValidateRequest, ValidateResponse
from mobeats_kb.application.services.rbac import Action
from mobeats_kb.ports.auth_port import Claims

router = APIRouter()


@router.post(
    "/validate/test-case",
    status_code=200,
    response_model=ValidateResponse,
    summary="Validate a test case against project knowledge",
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {"model": ProblemDetail, "description": "Forbidden — insufficient role or not a member"},
        422: {"model": ProblemDetail, "description": "Invalid request body"},
    },
)
async def validate_test_case(
    body: ValidateRequest,
    claims: Claims = Depends(require(Action.WRITE)),
) -> ValidateResponse:
    """Validate a test case against the project knowledge base.

    In B3, returns the stable contract shape (is_valid=None, issues=[]).
    B5 wires the real validator into this endpoint without changing the schema.

    Action: WRITE (validation is classified as a write operation per G6 matrix).
    project_id: resolved from the request body.

    RECONCILIATION: response field is "is_valid" (not "valid") per design §2.1.
    """
    # B3 stub: return the contract shape.
    # B5 will call the validation use case here.
    return ValidateResponse(
        is_valid=None,
        issues=[],
        status="not_implemented_until_b5",
    )
