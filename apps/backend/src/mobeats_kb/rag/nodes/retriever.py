"""Retriever node — fetches semantic and lexical hits in parallel.

Design §4 (B5.3 hybrid-search-fusion):
  - make_retriever(embedding, retrieval, search) -> Callable[[RAGState], Awaitable[dict]]
  - The returned async node captures ports by closure (hexagonal injection).
  - Both searches run concurrently via asyncio.gather (never sequential awaits).
  - Filters for lexical search contain EXACTLY {org_id, project_id} (no extras).
  - Returns a PARTIAL state update: only {"semantic_hits": ..., "lexical_hits": ...}.

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
Only ports are imported (via type annotations). Actual port ABC imports are
avoided at runtime — only the return values are used (duck-typing).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from mobeats_kb.rag.state import RAGState

if TYPE_CHECKING:
    from mobeats_kb.ports.embedding_port import EmbeddingPort
    from mobeats_kb.ports.retrieval_port import RetrievalPort
    from mobeats_kb.ports.search_port import SearchPort


def make_retriever(
    embedding: Any,
    retrieval: Any,
    search: Any,
) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Factory that captures port adapters by closure and returns a RAG node.

    Args:
        embedding: An EmbeddingPort implementation — called as ``await embedding.embed(text)``.
        retrieval: A RetrievalPort implementation — called as
            ``await retrieval.semantic_search(vector, project_id, top_k)``.
        search:    A SearchPort implementation — called as
            ``await search.lexical_search(index_name, query, size=n, filters=...)``.

    Returns:
        An ``async def retriever(state: RAGState) -> dict`` node compatible with
        LangGraph's partial-update contract.
    """

    async def retriever(state: RAGState) -> dict[str, Any]:
        """Retrieve semantic + lexical hits for ``state["question"]`` in parallel.

        Partial update — returns ONLY {"semantic_hits": ..., "lexical_hits": ...}.
        LangGraph merges this dict into the existing graph state without overwriting
        other keys (intent, answer, confidence, etc.).
        """
        # 1. Embed the query — single embed call shared across both search paths.
        embedding_result = await embedding.embed(state["question"])
        # embedding_result.values is tuple[float, ...] (Sequence[float]) per Embedding VO.
        qvec = embedding_result.values

        # 2. Fan-out: semantic vector search + lexical BM25 search in parallel.
        #    Filters for lexical search contain EXACTLY {org_id, project_id} — no extras.
        #    (Design §4: multi-tenant isolation; no RLS GUC needed for OpenSearch.)
        semantic_hits, lexical_hits = await asyncio.gather(
            retrieval.semantic_search(qvec, state["project_id"], state["top_k"]),
            search.lexical_search(
                "mobeats-kb-chunks",
                state["question"],
                size=state["top_k"],
                filters={
                    "org_id": state["org_id"],
                    "project_id": state["project_id"],
                },
            ),
        )

        # 3. Partial state update — caller (LangGraph) merges into the full state.
        return {
            "semantic_hits": semantic_hits,
            "lexical_hits": lexical_hits,
        }

    return retriever
