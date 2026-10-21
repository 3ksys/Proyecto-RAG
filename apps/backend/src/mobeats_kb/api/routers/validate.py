"""Router for POST /validate/test-case (B3.2 + F6 — real validation pipeline).

F6 wires the real RAG validation pipeline via the composition root pattern (same as query.py):
  1. Authorize the ADMIN subject on the collection (require_admin_subject()).
     Declared hole: none of the 11 named permissions covers validating a
     test case. Fail-closed and reversible -- see
     ``RbacService.authorize_admin_subject``.
  2. Open a transaction, set the tenant GUC BEFORE any retrieval SQL (RLS — §0.1).
  3. Build PgVectorRetrievalAdapter from the open connection (per-request).
  4. Execute ValidateTestCaseUseCase (LangGraph RAG graph, validator node).
  5. Map result dict → ValidateResponse and return 200 OK.

SECURITY INVARIANT (design §0.1):
  org_id ALWAYS from claims (NEVER from the request body).
  set_tenant_guc(conn, claims) MUST be called BEFORE any retrieval SQL.

HEXAGONAL BOUNDARY:
  The router (api/) MAY import infrastructure adapters — it is the composition root.
  rag/ and application/ MUST NOT import infrastructure.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import (
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_llm_adapter,
    get_search_adapter,
)
from mobeats_kb.api.dependencies.rbac import require_admin_subject
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.validate import ValidateRequest, ValidateResponse
from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase
from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
    PgVectorRetrievalAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.search_port import SearchPort

router = APIRouter()

_PIPELINE_TRACER_NAME = "mobeats_kb.rag.pipeline"


@router.post(
    "/validate/test-case",
    status_code=200,
    response_model=ValidateResponse,
    summary="Validate a test case against project knowledge",
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — insufficient role or not a member",
        },
        422: {"model": ProblemDetail, "description": "Invalid request body"},
    },
)
async def validate_test_case(
    body: ValidateRequest,
    claims: Claims = Depends(require_admin_subject()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    llm: LLMPort = Depends(get_llm_adapter),
    fast_llm: LLMPort = Depends(get_fast_llm_adapter),
    embedding: EmbeddingPort = Depends(get_embedding_adapter),
    search: SearchPort = Depends(get_search_adapter),
) -> ValidateResponse:
    """Validate a test case against the project knowledge base via the real pipeline (F6).

    Composition root pattern (mirrors query.py):
      1. Open one transaction per request.
      2. Set tenant GUC BEFORE any SQL (design §0.1 — RLS enforcement).
      3. Build PgVectorRetrievalAdapter on the open connection.
      4. Execute ValidateTestCaseUseCase — LangGraph graph (query_analyzer → retriever
         → reranker → validator).
      5. Map result to ValidateResponse and return 200 OK.

    Security:
      - org_id ALWAYS from claims (never from the request body).
      - collection_id from the request body; RBAC already validated WRITE permission.

    Action: WRITE (validation is classified as a write operation per G6 matrix).

    RECONCILIATION: response field is "is_valid" (not "valid") per design §2.1.
    """
    with trace.get_tracer(_PIPELINE_TRACER_NAME).start_as_current_span("rag.pipeline") as span:
        # ATTRIBUTE NAME "project.id" DOES NOT CHANGE (custom-spans-llm-rag
        # §span-raiz-rag-pipeline-en-query-router; ADR-040 rename-restante did
        # not touch observability attribute names) — only the VALUE's source
        # moves from body.project_id to body.collection_id, since the field
        # itself was renamed (task 3.4).
        span.set_attribute("project.id", body.collection_id)
        span.set_attribute("org.id", claims.org_id)  # NUNCA del body — invariante de seguridad

        t0 = time.perf_counter()
        async with sm() as session:
            async with session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, claims)  # RLS — BEFORE retrieval
                retrieval = PgVectorRetrievalAdapter(conn)  # per-request (holds the txn conn)
                uc = ValidateTestCaseUseCase(
                    embedding=embedding,
                    search=search,
                    llm=llm,
                    retrieval=retrieval,
                    fast_llm=fast_llm,
                )
                # Conjunto de un elemento: `require_admin_subject()` ya
                # verifico que la coleccion esta en el conjunto resuelto del
                # llamante, asi que `{body.collection_id}` ES el alcance
                # autorizado. Misma nota que en `query.py` sobre la unidad 3.5.
                result = await uc.execute(
                    test_case=body.test_case,
                    collection_ids=(body.collection_id,),
                    org_id=claims.org_id,
                )
        span.set_attribute("rag.retrieval_latency_ms", (time.perf_counter() - t0) * 1000)
        # rag.chunks_retrieved: NO se emite en /validate — ValidateTestCaseUseCase.execute()
        # retorna solo {is_valid, issues, suggestions, confidence} y nunca expone
        # reranked_chunks.  Emitirlo siempre como 0 sería una métrica engañosa.
        # rag.faithfulness_score: NO se emite — faithfulness offline-only (R6, ADR-036;
        # la juzga la herramienta de operador evaluate_answers, no el hot path)

    return ValidateResponse(
        is_valid=result["is_valid"],
        issues=result["issues"],
        suggestions=result["suggestions"],
        confidence=result["confidence"],
        status="ok",
    )
