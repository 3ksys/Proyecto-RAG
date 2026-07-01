"""Use case: Query the knowledge base with a natural language question.

Orchestrates the full RAG pipeline by building a LangGraph compiled graph
and invoking it with the question + context.

Depends only on ports and rag/ (via build_graph). MUST NOT import infrastructure
or any vendor SDK (anthropic, etc.).
"""

from __future__ import annotations

from typing import Any

from mobeats_kb.application.services.pricing import estimate_generation_cost_usd
from mobeats_kb.rag.graph import build_graph


class QueryKnowledgeUseCase:
    """Retrieve relevant chunks and synthesize an answer via the RAG graph.

    Flow (delegated to build_graph):
    1. query_analyzer — classify intent, extract filters (LLM tool call).
    2. retriever — hybrid semantic + lexical search in parallel.
    3. reranker — Reciprocal Rank Fusion + confidence.
    4. generator — grounded answer synthesis with citations.

    Confidence is propagated as-is from the reranker (None if graph doesn't set it;
    0.0 if the reranker finds no chunks). We do NOT convert None -> 0.0 here.
    """

    def __init__(
        self,
        embedding: Any,
        search: Any,
        llm: Any,
        retrieval: Any,
        fast_llm: Any | None = None,
    ) -> None:
        self._embedding = embedding
        self._search = search
        self._llm = llm
        self._retrieval = retrieval
        # Cost optimization: query_analyzer + generator run on the cheaper fast_llm when
        # provided; otherwise they fall back to the primary llm (no split).
        self._fast_llm = fast_llm if fast_llm is not None else llm

    async def execute(
        self,
        *,
        question: str,
        project_id: str,
        org_id: str,
        top_k: int = 10,
    ) -> dict[str, Any]:
        """Execute a RAG query.

        Args:
            question:   Natural language question.
            project_id: Project to search within.
            org_id:     Organization identifier (multi-tenant isolation).
            top_k:      Number of chunks to retrieve and rerank.

        Returns:
            Dict with keys: answer (str|None), sources (list[dict]), confidence (float|None).
        """
        graph = build_graph(
            llm=self._llm,
            embedding=self._embedding,
            search=self._search,
            retrieval=self._retrieval,
            query_analyzer_llm=self._fast_llm,
            generator_llm=self._fast_llm,
        )
        result = await graph.ainvoke(
            {
                "question": question,
                "project_id": project_id,
                "org_id": org_id,
                "top_k": top_k,
            }
        )
        usage_raw = result.get("usage")
        usage: dict[str, Any] | None = None
        if usage_raw and usage_raw.get("input_tokens") is not None:
            it: int = usage_raw["input_tokens"]
            ot: int = usage_raw["output_tokens"]
            cost = estimate_generation_cost_usd(usage_raw.get("model"), it, ot)
            usage = {
                "input_tokens": it,
                "output_tokens": ot,
                "total_tokens": it + ot,
                "cost_usd": round(cost, 6),
                "model": usage_raw.get("model"),
            }
        return {
            "answer": result.get("answer"),
            "sources": result.get("sources", []),
            "confidence": result.get("confidence"),
            "usage": usage,
        }
