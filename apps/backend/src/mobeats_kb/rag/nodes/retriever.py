"""Retriever node — fetches semantic and lexical hits in parallel.

Design §4 (B5.3 hybrid-search-fusion) + D2 (areas-niveles-proyectos-mvp1 PR3):
  - make_retriever(embedding, retrieval, search) -> Callable[[RAGState], Awaitable[dict]]
  - The returned async node captures ports by closure (hexagonal injection).
  - The query vector comes from ``state["query_embedding"]``, set by the embedder
    step right before this one inside the composite ``retrieval`` node, which runs
    concurrently with the query_analyzer (paralelo-retrieval-y-conteo-fuentes).
    This node NEVER embeds; ``embedding`` is kept only for the ``rag.embed_model``
    span attribute.
  - Both searches run concurrently via asyncio.gather (never sequential awaits).
  - Filters for lexical search contain EXACTLY {org_id, collection_id} (no extras).
  - Returns a PARTIAL state update: only {"semantic_hits": ..., "lexical_hits": ...}.

THE OLD INVARIANT "EXACTLY {org_id, project_id}" IS GONE, AND WHAT REPLACED IT
-------------------------------------------------------------------------------
It said the lexical filter carried a SCALAR collection. The scope is now a SET
(``state["collection_ids"]``), because the sensitivity axis is a property of the
collection: the 3 fixed folders of an Area ARE 3 collections, so "which
sensitivities may this subject read here" is already encoded in WHICH ids are in
the set.

The invariant that took its place is STRONGER, and it is the one this node
exists to hold: **both branches receive the SAME scope object.** Not "the same
value" — the same expression, read once from the state, passed to both. That is
what makes it structurally impossible to filter the semantic branch and forget
the lexical one, which is the failure that would look covered from the outside:
pgvector would return a narrowed set, OpenSearch a wide one, and the fused
result would leak whatever BM25 matched. There is no RLS on OpenSearch to catch
it.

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

from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD, StaleSearchIndexError
from mobeats_kb.rag.state import RAGState, retrieval_text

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
        embedding: An EmbeddingPort implementation — NOT called here (the embedder node
            computes the vector); read only for the ``rag.embed_model`` span attribute.
        retrieval: A RetrievalPort implementation — called as
            ``await retrieval.semantic_search(vector, collection_ids, top_k)``.
        search:    A SearchPort implementation — called as
            ``await search.lexical_search(index_name, query, size=n, filters=...)``.

    Returns:
        An ``async def retriever(state: RAGState) -> dict`` node compatible with
        LangGraph's partial-update contract.
    """

    async def retriever(state: RAGState) -> dict[str, Any]:
        """Retrieve semantic + lexical hits for the retrieval text in parallel.

        The semantic branch uses ``state["query_embedding"]`` (set by the embedder
        node from ``retrieval_text(state)``); the lexical branch searches that same
        text — a follow-up's rewrite, else the question. The filters never depend
        on it.

        Partial update — returns ONLY {"semantic_hits": ..., "lexical_hits": ...}.
        LangGraph merges this dict into the existing graph state without overwriting
        other keys (intent, answer, confidence, etc.).
        """
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.retriever") as span:
            span.set_attribute("rag.node", "retriever")

            # 1. The question's vector — computed by the embedder node, concurrently
            #    with the query_analyzer. Re-embedding here would put the call back in
            #    series and pay for it twice.
            qvec = state["query_embedding"]

            # 2. Fan-out: semantic vector search + lexical BM25 search in parallel.
            #    Filters for lexical search contain EXACTLY {org_id, collection_id} —
            #    no extras. (Design §4: multi-tenant isolation; OpenSearch has no RLS,
            #    so this filter is the ONLY tenant/folder boundary on this branch.)
            #
            #    READ ONCE, USED TWICE. `scope` is resolved here and handed to both
            #    branches below. Reading `state["collection_ids"]` a second time inside
            #    each branch would be the same value today and two places to change
            #    tomorrow — and the branch somebody forgets is the lexical one, which
            #    fails without raising.
            scope: tuple[str, ...] = tuple(state["collection_ids"])

            #    B8: lexical (OpenSearch/BM25) es BEST-EFFORT. Si falla (p.ej. el bug de firma
            #    SigV4 async de opensearch-py), degradamos a semantic-only (lexical_hits=[]) en
            #    vez de tirar toda la query. Semantic (pgvector) es el camino principal; SU fallo
            #    SÍ propaga (no hay retrieval sin él).
            #
            #    ONE SPAN PER BRANCH, OPENED INSIDE THE BRANCH (query-latency-baseline).
            #    `gather` runs each coroutine in a task that copies the current context,
            #    so both spans are direct children of rag.retriever and overlap in time.
            #    A single span around the whole `gather` would hide which search was
            #    slow. The spans carry only `rag.hits_count`: no collection or org id,
            #    no question (same rule as rag.pipeline).
            tracer = trace.get_tracer(_TRACER_NAME)

            async def _semantic() -> list[Any]:
                with tracer.start_as_current_span("rag.semantic_search") as search_span:
                    hits: list[Any] = await retrieval.semantic_search(qvec, scope, state["top_k"])
                    search_span.set_attribute("rag.hits_count", len(hits))
                    return hits

            async def _safe_lexical() -> list[dict[str, Any]]:
                with tracer.start_as_current_span("rag.lexical_search") as search_span:
                    hits = await _lexical_or_degrade()
                    search_span.set_attribute("rag.hits_count", len(hits))
                    return hits

            async def _lexical_or_degrade() -> list[dict[str, Any]]:
                try:
                    hits: list[dict[str, Any]] = await search.lexical_search(
                        "mobeats-kb-chunks",
                        retrieval_text(state),
                        size=state["top_k"],
                        filters={
                            "org_id": state["org_id"],
                            COLLECTION_FILTER_FIELD: list(scope),
                        },
                    )
                    return hits
                except Exception as exc:  # noqa: BLE001 — degradación intencional best-effort (B8)
                    span.set_attribute("rag.lexical_degraded", True)
                    # WHY THE REASON IS ITS OWN ATTRIBUTE. `rag.lexical_degraded`
                    # answers "did the lexical half work?" but not "will this clear
                    # on its own?", and the two failure families answer that
                    # oppositely: a 403/timeout is transient, a stale index mapping
                    # is a data migration that no retry ever performs.
                    span.set_attribute("rag.lexical_degraded_reason", type(exc).__name__)
                    if isinstance(exc, StaleSearchIndexError):
                        # ERROR, not WARNING: this one does not recover by itself and
                        # blocks half the retrieval until somebody acts. The level is
                        # load-bearing rather than cosmetic — OTel is OFF by default
                        # in the chart (dev exports to signoz-dev, but traces are
                        # sampled reading, not alerting), so wherever the span
                        # attributes above are a no-op this log line is the ONLY
                        # signal that reaches an operator. `exc` carries the
                        # remediation and the runbook path.
                        _logger.error(
                            "lexical_search cannot use the index — semantic-only until it is "
                            "re-indexed. This does NOT recover on retry: %s",
                            exc,
                        )
                    else:
                        _logger.warning(
                            "lexical_search failed — degrading to semantic-only: %s", exc
                        )
                    return []

            semantic_hits, lexical_hits = await asyncio.gather(_semantic(), _safe_lexical())

            span.set_attribute("rag.semantic_hits_count", len(semantic_hits))
            span.set_attribute("rag.lexical_hits_count", len(lexical_hits))
            # The THIRD reason a lexical count can be 0, and the only one that is
            # neither a failure nor a miss: the subject resolved to no collection at
            # all, so `terms: []` matched nothing by construction. Without this, a
            # trace reader cannot separate "no access anywhere" from "BM25 found
            # nothing" — and the first is an authorization outcome, not a retrieval
            # one.
            span.set_attribute("rag.collection_scope_size", len(scope))
            span.set_attribute("rag.embed_model", getattr(embedding, "_model", "bge-m3"))

            # 3. Partial state update — caller (LangGraph) merges into the full state.
            return {
                "semantic_hits": semantic_hits,
                "lexical_hits": lexical_hits,
            }

    return retriever
