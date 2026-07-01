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
import logging
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from opentelemetry import trace

from mobeats_kb.rag.state import RAGState

_TRACER_NAME = __name__
_logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    pass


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
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.retriever") as span:
            span.set_attribute("rag.node", "retriever")

            # 1. Embed the query — single embed call shared across both search paths.
            embedding_result = await embedding.embed(state["question"])
            # embedding_result.values is tuple[float, ...] (Sequence[float]) per Embedding VO.
            qvec = embedding_result.values

            # 2. Fan-out: semantic vector search + lexical BM25 search in parallel.
            #    Filters for lexical search contain EXACTLY {org_id, project_id} — no extras.
            #    (Design §4: multi-tenant isolation; no RLS GUC needed for OpenSearch.)
            #    B8: lexical (OpenSearch/BM25) es BEST-EFFORT. Si falla (p.ej. el bug de firma
            #    SigV4 async de opensearch-py), degradamos a semantic-only (lexical_hits=[]) en
            #    vez de tirar toda la query. Semantic (pgvector) es el camino principal; SU fallo
            #    SÍ propaga (no hay retrieval sin él).
            async def _safe_lexical() -> list[dict[str, Any]]:
                try:
                    hits: list[dict[str, Any]] = await search.lexical_search(
                        "mobeats-kb-chunks",
                        state["question"],
                        size=state["top_k"],
                        filters={
                            "org_id": state["org_id"],
                            "project_id": state["project_id"],
                        },
                    )
                    return hits
                except Exception as exc:  # noqa: BLE001 — degradación intencional best-effort (B8)
                    span.set_attribute("rag.lexical_degraded", True)
                    _logger.warning("lexical_search failed — degrading to semantic-only: %s", exc)
                    return []

            semantic_hits, lexical_hits = await asyncio.gather(
                retrieval.semantic_search(qvec, state["project_id"], state["top_k"]),
                _safe_lexical(),
            )

            span.set_attribute("rag.semantic_hits_count", len(semantic_hits))
            span.set_attribute("rag.lexical_hits_count", len(lexical_hits))
            span.set_attribute("rag.embed_model", getattr(embedding, "_model", "bge-m3"))

            # 3. Partial state update — caller (LangGraph) merges into the full state.
            return {
                "semantic_hits": semantic_hits,
                "lexical_hits": lexical_hits,
            }

    return retriever
