"""retrieval — composite RAG node: embedder -> retriever -> reranker, in one task.

Factory: make_retrieval_branch(embedding, retrieval, search) -> async node callable.

WHY ONE NODE AND NOT THREE (paralelo-retrieval-y-conteo-fuentes). LangGraph runs
in BSP supersteps: a step ends only when EVERY task of that step finished
(``langgraph/pregel/_runner.py``, ``PregelRunner.atick``). With the embedder,
retriever and reranker as separate nodes, the retriever lands in step 2 and
waits for the query_analyzer of step 1, so only the embedding overlapped the
analyzer's LLM call. Run as a single task of step 1, the whole retrieval
(embedding, both searches and the rerank) overlaps the analyzer, and the
``join_analysis_and_retrieval`` node joins the two branches afterwards.

Nothing in this branch reads ``intent`` or ``filters``: the retriever reads
``query_embedding``, ``collection_ids``, ``org_id``, ``question`` and ``top_k``;
the reranker reads the hits and ``top_k``. ``intent`` is consulted only after
the join (rag-graph §query-analyzer-y-embedder-corren-concurrentes).

No span of its own: the three reused factories keep opening ``rag.embedder``,
``rag.retriever`` and ``rag.reranker``, so the trace shape does not change.

Hexagonal rule: depends ONLY on the injected ports. MUST NOT import
mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, cast

from mobeats_kb.rag.nodes.embedder import make_embedder
from mobeats_kb.rag.nodes.reranker import make_reranker
from mobeats_kb.rag.nodes.retriever import make_retriever
from mobeats_kb.rag.state import RAGState


def make_retrieval_branch(
    *,
    embedding: Any,
    retrieval: Any,
    search: Any,
) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async node that embeds, searches and reranks, once each, in order.

    Each step receives the state plus the updates of the steps before it, and the
    node returns the union of the three partial updates (``query_embedding``,
    ``semantic_hits``, ``lexical_hits``, ``reranked_chunks``, ``confidence``).

    Args:
        embedding: EmbeddingPort implementation.
        retrieval: RetrievalPort implementation (semantic search).
        search:    SearchPort implementation (lexical search).

    Returns:
        An async callable suitable for use as a LangGraph node.
    """
    steps = (
        make_embedder(embedding),
        make_retriever(embedding=embedding, retrieval=retrieval, search=search),
        make_reranker(),
    )

    async def retrieval_branch(state: RAGState) -> dict[str, Any]:
        update: dict[str, Any] = {}
        for step in steps:
            update.update(await step(cast(RAGState, {**state, **update})))
        return update

    return retrieval_branch
