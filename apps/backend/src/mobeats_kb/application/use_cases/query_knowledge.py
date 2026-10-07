"""Use case: Query the knowledge base with a natural language question.

Orchestrates the full RAG pipeline by building a LangGraph compiled graph
and invoking it with the question + context.

Depends only on ports and rag/ (via build_graph). MUST NOT import infrastructure
or any vendor SDK (anthropic, etc.).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from mobeats_kb.application.services.pricing import estimate_generation_cost_usd
from mobeats_kb.rag.graph import build_graph


class QueryKnowledgeUseCase:
    """Retrieve relevant chunks and synthesize an answer via the RAG graph.

    Flow (delegated to build_graph):
    1. query_analyzer  — classify intent, extract filters (LLM tool call). Intent
       may be "query", "validate", or "aggregate" (tabular-aggregation-guard).
       CONCURRENTLY with it, the composite retrieval node runs, in order
       (paralelo-retrieval-y-conteo-fuentes):
    2. embedder        — embeds the question. The vector stays in the graph state:
       the dict this use case returns is an explicit whitelist and never carries it.
    3. retriever       — hybrid semantic + lexical search in parallel.
    4. reranker        — Reciprocal Rank Fusion + confidence. Routing by intent
       starts only once BOTH the query_analyzer and this branch finished.
    5. aggregate_guard — (aggregate intent only) resolves retrieved sources'
       content types and decides decline/proceed; a zero-cost no-op for every
       other intent (the port is never called).
    6. generator OR aggregate_decline — grounded answer synthesis with
       citations, OR the static refusal response when the guard declines.

    Confidence is propagated as-is from the reranker (None if graph doesn't set it;
    0.0 if the reranker finds no chunks). We do NOT convert None -> 0.0 here.

    READ-006 (post-apply-review): a THIRD confidence state exists beyond the two
    above — None ALSO results, deliberately, when the graph resolves through the
    aggregate-over-tabular-source refusal path (aggregate_decline overrides the
    reranker's computed value to None). This is NOT the same case as "reranker
    found no chunks" (which is 0.0): here retrieval may have returned many
    relevant hits — the failure is that an aggregate answer needs every row and
    only a sample was retrieved. `None` therefore has two distinct causes
    (graph never set it vs. the refusal path explicitly overriding it), both of
    which correctly stay `None`, never `0.0`.

    Constructor params: `embedding`/`search`/`llm`/`retrieval` are the four
    ports the pipeline always needs. `fast_llm` (optional, defaults to `llm`)
    lets query_analyzer + generator run on a cheaper model. `source_format_reader`
    (optional, defaults to None) and `aggregate_guard_enabled` (defaults to
    True) are the tabular-aggregation-guard's port + D6 kill switch — both
    defaulted the same way `fast_llm` is, so existing callers that omit them
    are unaffected.
    """

    def __init__(
        self,
        embedding: Any,
        search: Any,
        llm: Any,
        retrieval: Any,
        fast_llm: Any | None = None,
        source_format_reader: Any | None = None,
        aggregate_guard_enabled: bool = True,
    ) -> None:
        self._embedding = embedding
        self._search = search
        self._llm = llm
        self._retrieval = retrieval
        # Cost optimization: query_analyzer + generator run on the cheaper fast_llm when
        # provided; otherwise they fall back to the primary llm (no split).
        self._fast_llm = fast_llm if fast_llm is not None else llm
        # tabular-aggregation-guard D2/D6: optional port + kill switch, defaulted like
        # fast_llm above — construction never requires them (backward compatible).
        self._source_format_reader = source_format_reader
        self._aggregate_guard_enabled = aggregate_guard_enabled

    async def execute(
        self,
        *,
        question: str,
        collection_ids: Sequence[str],
        org_id: str,
        top_k: int = 10,
    ) -> dict[str, Any]:
        """Execute a RAG query.

        Args:
            question:       Natural language question.
            collection_ids: The caller's RESOLVED scope — the set of collections
                            BOTH retrieval branches filter by. Keyword-only and
                            REQUIRED on purpose: a default would let a caller
                            build a query with no scope, and the safe default
                            (empty) silently returns nothing while the unsafe
                            one returns everything. Neither belongs in a
                            signature.
            org_id:         Organization identifier (multi-tenant isolation).
            top_k:          Number of chunks to retrieve and rerank.

        Returns:
            Dict with keys: answer (str|None), sources (list[dict]), confidence (float|None),
            usage, and source_collection_ids (tuple[str, ...] | None — server-only).
        """
        graph = build_graph(
            llm=self._llm,
            embedding=self._embedding,
            search=self._search,
            retrieval=self._retrieval,
            query_analyzer_llm=self._fast_llm,
            generator_llm=self._fast_llm,
            source_format_reader=self._source_format_reader,
            aggregate_guard_enabled=self._aggregate_guard_enabled,
        )
        result = await graph.ainvoke(
            {
                "question": question,
                "collection_ids": tuple(collection_ids),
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
        provenance = result.get("source_collection_ids")
        return {
            "answer": result.get("answer"),
            "sources": result.get("sources", []),
            # The turn's server-side provenance (design D5), passed through as the
            # graph produced it. ``None`` when no node produced it: the router then
            # persists NULL (uncertain -> hidden) for a cited answer, never '{}'.
            "source_collection_ids": tuple(provenance) if provenance is not None else None,
            "confidence": result.get("confidence"),
            "usage": usage,
        }
