"""Semantic retriever node — the pgvector half of the hybrid retrieval.

Design §4 (B5.3 hybrid-search-fusion) + D2 (areas-niveles-proyectos-mvp1 PR3):
  - make_semantic_retriever(embedding, retrieval) -> Callable[[RAGState], Awaitable[dict]]
  - The returned async node captures ports by closure (hexagonal injection).
  - The query vector comes from ``state["query_embedding"]``, set by the embedder
    step right before this one inside the composite ``semantic_retrieval`` node,
    which runs concurrently with the query_analyzer on a first turn
    (paralelo-retrieval-y-conteo-fuentes). This node NEVER embeds; ``embedding`` is
    kept only for the ``rag.embed_model`` span attribute.
  - Returns a PARTIAL state update: only {"semantic_hits": ...}.

WHY THE LEXICAL HALF IS NOT HERE ANYMORE (bm25-terminos-de-busqueda)
--------------------------------------------------------------------
BM25 now searches the query_analyzer's ``lexical_query``, so it MUST run after the
analyzer, on every turn. Kept in this node, it would have dragged the semantic
search behind the analyzer too. The lexical leg is its own graph node
(``lexical_retriever.py``) and the reranker joins both behind one barrier.

THE SCOPE INVARIANT, NOW ACROSS TWO NODES
-----------------------------------------
The scope is a SET (``state["collection_ids"]``), because the sensitivity axis is
a property of the collection. Both branches MUST filter by the same set: pgvector
would return a narrowed set, OpenSearch a wide one, and the fused result would
leak whatever BM25 matched — there is no RLS on OpenSearch to catch it. Each node
reads ``state["collection_ids"]`` exactly ONCE, from the same graph state, and
hands that one value to its search; neither derives the scope from anything else
(``test_retriever_passes_the_same_scope_to_both_searches``).

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
Only ports are used, by duck-typing.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.rag.state import RAGState

_TRACER_NAME = __name__


def make_semantic_retriever(
    embedding: Any,
    retrieval: Any,
) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Factory that captures the ports by closure and returns the semantic search node.

    Args:
        embedding: An EmbeddingPort implementation — NOT called here (the embedder node
            computes the vector); read only for the ``rag.embed_model`` span attribute.
        retrieval: A RetrievalPort implementation — called as
            ``await retrieval.semantic_search(vector, collection_ids, top_k)``.

    Returns:
        An ``async def retriever(state: RAGState) -> dict`` node compatible with
        LangGraph's partial-update contract.
    """

    async def retriever(state: RAGState) -> dict[str, Any]:
        """Search pgvector with ``state["query_embedding"]`` (set by the embedder from
        ``retrieval_text(state)``). Returns ONLY {"semantic_hits": ...}."""
        tracer = trace.get_tracer(_TRACER_NAME)
        with tracer.start_as_current_span("rag.retriever") as span:
            span.set_attribute("rag.node", "retriever")

            # The question's vector — computed by the embedder step. Re-embedding
            # here would put the call back in series and pay for it twice.
            qvec = state["query_embedding"]
            # READ ONCE: the scope this node searches by.
            scope: tuple[str, ...] = tuple(state["collection_ids"])

            # Its own child span (query-latency-baseline), so a trace attributes the
            # pgvector time separately from the node. Only ``rag.hits_count``: no
            # collection or org id, no question.
            with tracer.start_as_current_span("rag.semantic_search") as search_span:
                semantic_hits: list[Any] = await retrieval.semantic_search(
                    qvec, scope, state["top_k"]
                )
                search_span.set_attribute("rag.hits_count", len(semantic_hits))

            span.set_attribute("rag.semantic_hits_count", len(semantic_hits))
            # An empty scope matches nothing by construction: without its size a
            # trace reader cannot separate "no access anywhere" (an authorization
            # outcome) from "nothing similar" (a retrieval one).
            span.set_attribute("rag.collection_scope_size", len(scope))
            span.set_attribute("rag.embed_model", getattr(embedding, "_model", "bge-m3"))

            return {"semantic_hits": semantic_hits}

    return retriever
