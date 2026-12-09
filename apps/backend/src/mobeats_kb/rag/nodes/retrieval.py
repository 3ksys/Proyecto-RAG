"""semantic_retrieval — composite RAG node: embedder -> semantic retriever, in one task.

Factory: make_semantic_retrieval_branch(embedding, retrieval) -> async node callable.

WHY ONE NODE AND NOT TWO (paralelo-retrieval-y-conteo-fuentes). LangGraph runs
in BSP supersteps: a step ends only when EVERY task of that step finished
(``langgraph/pregel/_runner.py``, ``PregelRunner.atick``). With the embedder and
the semantic retriever as separate nodes, the search would land in step 2 and
wait for the query_analyzer of step 1. Run as a single task of step 1, the
embedding AND the pgvector search overlap the analyzer on a first turn.

WHAT IS NOT HERE (bm25-terminos-de-busqueda). The lexical search and the rerank
used to live in this node too. BM25 now searches the analyzer's ``lexical_query``,
so it is its own node after the analyzer (``lexical_retriever.py``), and the
reranker is its own node behind a barrier over both legs (``graph.py``).

Nothing in this branch reads ``intent``, ``filters`` or ``lexical_query``: it
reads ``question``/``retrieval_question`` (through the embedder),
``collection_ids`` and ``top_k``.

No span of its own: the two reused factories keep opening ``rag.embedder`` and
``rag.retriever`` (with its ``rag.semantic_search`` child).

Hexagonal rule: depends ONLY on the injected ports. MUST NOT import
mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, cast

from mobeats_kb.rag.nodes.embedder import make_embedder
from mobeats_kb.rag.nodes.retriever import make_semantic_retriever
from mobeats_kb.rag.state import RAGState


def make_semantic_retrieval_branch(
    *,
    embedding: Any,
    retrieval: Any,
) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async node that embeds and then searches pgvector, once each.

    The search step receives the state plus the embedder's update, and the node
    returns the union of both partial updates (``query_embedding``,
    ``semantic_hits``).

    Args:
        embedding: EmbeddingPort implementation.
        retrieval: RetrievalPort implementation (semantic search).

    Returns:
        An async callable suitable for use as a LangGraph node.
    """
    steps = (
        make_embedder(embedding),
        make_semantic_retriever(embedding=embedding, retrieval=retrieval),
    )

    async def semantic_retrieval(state: RAGState) -> dict[str, Any]:
        update: dict[str, Any] = {}
        for step in steps:
            update.update(await step(cast(RAGState, {**state, **update})))
        return update

    return semantic_retrieval
