"""Router for POST /query (B3.2 + F6 — real RAG pipeline).

F6 wires the real RAG pipeline via the composition root pattern (same as sources.py):
  1. Authorize READ on the project (require(Action.READ)).
  2. Open a transaction, set the tenant GUC BEFORE any retrieval SQL (RLS — §0.1).
  3. Build PgVectorRetrievalAdapter from the open connection (per-request).
  4. Execute QueryKnowledgeUseCase (LangGraph RAG graph).
  5. Map result dict → QueryResponse and return 200 OK.

SECURITY INVARIANT (design §0.1):
  org_id ALWAYS from claims (NEVER from the request body).
  set_tenant_guc(conn, claims) MUST be called BEFORE PgVectorRetrievalAdapter.semantic_search
  is invoked (the adapter does NOT set the GUC — the router is the composition root).

HEXAGONAL BOUNDARY:
  The router (api/) MAY import infrastructure adapters — it is the composition root.
  rag/ and application/ MUST NOT import infrastructure.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import get_embedding_adapter, get_llm_adapter, get_search_adapter
from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.query import QueryRequest, QueryResponse
from mobeats_kb.application.services.rbac import Action
from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase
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
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    llm: LLMPort = Depends(get_llm_adapter),
    embedding: EmbeddingPort = Depends(get_embedding_adapter),
    search: SearchPort = Depends(get_search_adapter),
) -> QueryResponse:
    """Query the knowledge base for a project via the real RAG pipeline (F6).

    Composition root pattern (mirrors sources.py):
      1. Open one transaction per request (async with sm() / session.begin()).
      2. Set tenant GUC BEFORE any SQL (design §0.1 — RLS enforcement).
      3. Build PgVectorRetrievalAdapter on the open connection (per-request instance
         that holds the live transaction connection).
      4. Execute QueryKnowledgeUseCase — LangGraph graph (query_analyzer → retriever
         → reranker → generator).
      5. Map result to QueryResponse and return 200 OK.

    Security:
      - org_id ALWAYS from claims (never from the request body).
      - project_id from the request body; RBAC already validated READ permission.

    Action: READ (viewer can query).
    """
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE retrieval
            retrieval = PgVectorRetrievalAdapter(conn)  # per-request (holds the txn conn)
            uc = QueryKnowledgeUseCase(
                embedding=embedding,
                search=search,
                llm=llm,
                retrieval=retrieval,
            )
            result = await uc.execute(
                question=body.question,
                project_id=body.project_id,
                org_id=claims.org_id,
                top_k=body.top_k,
            )

    return QueryResponse(
        answer=result["answer"],
        sources=result["sources"],
        confidence=result["confidence"],
        status="ok",
    )
