"""Lexical retriever node — the OpenSearch/BM25 half of the hybrid retrieval.

Factory: make_lexical_retriever(search) -> async node callable.

WHY ITS OWN NODE (bm25-terminos-de-busqueda, ticket #55910). BM25 searches the
query_analyzer's ``lexical_query`` (the guarded search terms) when present, else
``retrieval_text(state)``. LangGraph runs in BSP supersteps and a node only sees
the writes of earlier supersteps, so this node MUST come after the analyzer, on
EVERY turn; the semantic branch keeps overlapping the analyzer on a first turn.
The measured cost is in the spec delta: lexical is the SLOW leg (span p50 1.46 s
on first turns), and it now starts after the analyzer instead of with it.

WHAT IT SEARCHES vs WHERE. The text changes; the filters never do. They contain
EXACTLY {org_id, collection_id}: OpenSearch has no RLS, so this filter is the ONLY
tenant/folder boundary on this branch. ``state["collection_ids"]`` is read ONCE
here, from the same graph state the semantic node reads.

B8: BEST-EFFORT. If OpenSearch fails, the node degrades to ``lexical_hits=[]``
instead of failing the query; pgvector is the main path and its failure still
propagates. The degradation is recorded on this node's own span,
``rag.lexical_search`` (it lived on ``rag.retriever`` while both legs were one node).

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD, StaleSearchIndexError
from mobeats_kb.rag.state import RAGState, retrieval_text

_TRACER_NAME = __name__
_logger = logging.getLogger(__name__)


def make_lexical_retriever(search: Any) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return the BM25 search node.

    Args:
        search: A SearchPort implementation — called as
            ``await search.lexical_search(index_name, query, size=n, filters=...)``.

    Returns:
        An async node returning ONLY {"lexical_hits": ...}.
    """

    async def lexical_retriever(state: RAGState) -> dict[str, Any]:
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.lexical_search") as span:
            span.set_attribute("rag.node", "lexical_retriever")
            # READ ONCE: the scope this node filters by.
            scope: tuple[str, ...] = tuple(state["collection_ids"])
            # The guarded search terms when the analyzer wrote any, else the text
            # both branches retrieve by (a follow-up's rewrite, else the question).
            query = state.get("lexical_query") or retrieval_text(state)
            try:
                hits: list[dict[str, Any]] = await search.lexical_search(
                    "mobeats-kb-chunks",
                    query,
                    size=state["top_k"],
                    filters={
                        "org_id": state["org_id"],
                        COLLECTION_FILTER_FIELD: list(scope),
                    },
                )
            except Exception as exc:  # noqa: BLE001 — degradación intencional best-effort (B8)
                hits = []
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
                    _logger.warning("lexical_search failed — degrading to semantic-only: %s", exc)
            # Sizes only: no collection or org id, no question, no search terms.
            span.set_attribute("rag.hits_count", len(hits))
            # The THIRD reason a lexical count can be 0, neither a failure nor a
            # miss: the subject resolved to no collection at all, so `terms: []`
            # matched nothing by construction.
            span.set_attribute("rag.collection_scope_size", len(scope))
            return {"lexical_hits": hits}

    return lexical_retriever
