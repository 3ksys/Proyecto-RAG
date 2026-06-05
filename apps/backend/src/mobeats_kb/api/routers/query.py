"""Router for POST /query (B3.2, design §2.1).

Returns the stable contract shape with placeholder values.
The real RAG pipeline is B5; this endpoint ensures B6 (frontend) can develop
against the definitive schema without waiting for the RAG implementation.

RECONCILIATION (design §2.1 is the source of truth):
  - Request field: "question" (NOT "query_text" — old spec)
  - Response: 200 + {answer: null, sources: [], status: "not_implemented_until_b5"}
    (NOT 501 — the endpoint is live with a stable contract)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.query import QueryRequest, QueryResponse
from mobeats_kb.application.services.rbac import Action
from mobeats_kb.ports.auth_port import Claims

router = APIRouter()


@router.post(
    "/query",
    status_code=200,
    response_model=QueryResponse,
    summary="Query the project knowledge base",
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {"model": ProblemDetail, "description": "Forbidden — insufficient role or not a member"},
        422: {"model": ProblemDetail, "description": "Invalid request body"},
    },
)
async def query_knowledge_base(
    body: QueryRequest,
    claims: Claims = Depends(require(Action.READ)),
) -> QueryResponse:
    """Query the knowledge base for a project.

    In B3, returns the stable contract shape (answer=None, sources=[]).
    B5 wires the real RAG pipeline into this endpoint without changing the schema.

    Action: READ (viewer can query).
    project_id: resolved from the request body.
    """
    # B3 stub: return the contract shape.
    # B5 will call the RAG use case here.
    return QueryResponse(
        answer=None,
        sources=[],
        status="not_implemented_until_b5",
    )
