"""RAG graph builder — wires all nodes into a compiled LangGraph StateGraph.

Design §5/§6 (B5 F5):
  - build_graph(**ports) -> CompiledStateGraph
  - query_analyzer and the composite semantic_retrieval node (embedder -> semantic
    retriever) both start from START on a first turn and run concurrently
    (paralelo-retrieval-y-conteo-fuentes — LangGraph is BSP, so the semantic search
    must be one task of the first superstep to overlap the analyzer).
  - lexical_retrieval (BM25) ALWAYS runs after query_analyzer, because it searches
    the analyzer's ``lexical_query`` (bm25-terminos-de-busqueda).
  - reranker runs once, behind a barrier over [semantic_retrieval,
    lexical_retrieval]. It is also the ONE barrier the intent routing leaves from:
    the analyzer is necessarily finished by then, because lexical_retrieval waits
    for it. (It replaced the writes-nothing ``join_analysis_and_retrieval`` node.)
    There is no route_by_intent: a route function that always answered
    "retriever" decided nothing (query-latency-baseline).
  - route_after_rerank (from the reranker): "query" -> generator, "validate" ->
    validator, "aggregate" -> aggregate_guard, "inventory" -> client_inventory.

LangGraph 1.0 API (langgraph>=1.0,<2.0):
  from langgraph.graph import END, StateGraph, START
  g.add_edge(START, ...) — NOT set_entry_point.
  g.add_edge([a, b], c) — join: c runs once, after BOTH a and b finished.
  g.add_conditional_edges(node, route_fn, mapping_dict).

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
Only ports are injected by the composition root (api/routers/). langgraph IS
allowed here — it is rag's own orchestration framework.
"""

from __future__ import annotations

import logging
from collections.abc import Hashable, Sequence
from typing import Any

from langgraph.graph import END, START, StateGraph

from mobeats_kb.ports.client_inventory_port import ClientInventoryReaderPort, InventoryResult
from mobeats_kb.rag.nodes.aggregate_decline import make_aggregate_decline
from mobeats_kb.rag.nodes.aggregate_guard import make_aggregate_guard
from mobeats_kb.rag.nodes.client_inventory import make_client_inventory
from mobeats_kb.rag.nodes.generator import make_generator
from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever
from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer
from mobeats_kb.rag.nodes.reranker import make_reranker
from mobeats_kb.rag.nodes.retrieval import make_semantic_retrieval_branch
from mobeats_kb.rag.nodes.validator import make_validator
from mobeats_kb.rag.state import RAGState

_logger = logging.getLogger(__name__)


class _MissingInventoryReader(ClientInventoryReaderPort):
    """Stands in for the reader when the inventory is off: the node is then unreachable
    (the edge mapping sends its routing value to the generator), so this never runs. If
    it ever does, it fails loudly instead of answering an empty inventory."""

    async def read(
        self, collection_ids: Sequence[str], client_mention: str | None
    ) -> InventoryResult:
        raise RuntimeError("client_inventory ran without a ClientInventoryReaderPort")


def route_after_rerank(state: RAGState) -> str:
    """Route after reranker based on intent.

    - "query"     -> "generator"       (synthesize an answer from chunks)
    - "validate"  -> "validator"       (validate the test case against chunks)
    - "aggregate" -> "aggregate_guard" (tabular-aggregation-guard D2/D3 — tabularity
      is only knowable AFTER a DB lookup, which this PURE function cannot perform;
      the guard node resolves it and route_after_guard decides decline/proceed)
    - "inventory" -> "client_inventory" (inventario-documentos-por-cliente D1: SQL over
      the turn's scope, no generator). UNCONDITIONAL: the ``inventory_enabled`` kill
      switch is applied by the edge MAPPING in ``build_graph``, like the aggregate one.
    - anything else -> ValueError (fail-closed; unknown intent is a logic error)

    Args:
        state: Current RAGState (must contain "intent" key).

    Returns:
        "generator", "validator", "aggregate_guard", or "client_inventory".

    Raises:
        ValueError: If intent is not "query", "validate", "aggregate", or "inventory".
    """
    intent: str = state["intent"]
    if intent == "query":
        return "generator"
    if intent == "validate":
        return "validator"
    if intent == "aggregate":
        return "aggregate_guard"
    if intent == "inventory":
        return "client_inventory"
    raise ValueError(
        f"Unknown intent '{intent}': expected 'query', 'validate', 'aggregate', or 'inventory'. "
        "This is a logic error — check the query_analyzer node output."
    )


def route_after_guard(state: RAGState) -> str:
    """Route after the aggregate_guard node based on its decision.

    Design D3: the conjunction (aggregate intent AND a tabular retrieved source)
    is decided by the aggregate_guard node BEFORE this function runs; this
    function stays pure (no I/O), just like every other route function.

    - "decline" -> "aggregate_decline" (static refusal response)
    - "proceed" -> "generator"         (answer normally — non-tabular or unknown format)
    - anything else -> ValueError (fail-closed; unknown decision is a logic error)

    Args:
        state: Current RAGState (must contain "guard_decision" key, set by
            the aggregate_guard node).

    Returns:
        "aggregate_decline" or "generator".

    Raises:
        ValueError: If guard_decision is not "decline" or "proceed".
    """
    decision: str = state["guard_decision"]
    if decision == "decline":
        return "aggregate_decline"
    if decision == "proceed":
        return "generator"
    raise ValueError(
        f"Unknown guard_decision '{decision}': expected 'decline' or 'proceed'. "
        "This is a logic error — check the aggregate_guard node output."
    )


def build_graph(
    *,
    llm: Any,
    embedding: Any,
    search: Any,
    retrieval: Any,
    query_analyzer_llm: Any | None = None,
    generator_llm: Any | None = None,
    validator_llm: Any | None = None,
    source_format_reader: Any | None = None,
    aggregate_guard_enabled: bool = True,
    client_inventory_reader: ClientInventoryReaderPort | None = None,
    inventory_enabled: bool = False,
    followup: bool = False,
) -> Any:
    """Build and compile the RAG LangGraph StateGraph.

    Nine nodes:
      query_analyzer    — classify intent + extract filters + guarded search terms
                          (one LLM tool call)
      semantic_retrieval — composite node: embedder (question vector) -> semantic
                          retriever (pgvector), reusing both node factories
      lexical_retrieval — BM25 search by ``lexical_query``, else the retrieval text
      reranker          — Reciprocal Rank Fusion + confidence; the barrier the
                          intent routing leaves from
      generator        — grounded answer synthesis (query intent, or aggregate
                          intent over a non-tabular / unresolvable source)
      validator         — test-case validation against chunks (validate intent)
      aggregate_guard   — tabular-aggregation-guard D2/D3: resolves source
                          content types and decides decline/proceed
      aggregate_decline — static refusal response (tabular-aggregation-guard D3)
      client_inventory  — inventario-documentos-por-cliente D1: SQL listing of the client
                          documents of the turn's scope, no LLM

    Edges:
      START -> query_analyzer
      START -> semantic_retrieval           (followup=False: both entries, in parallel)
      query_analyzer -> semantic_retrieval  (followup=True: it embeds the rewrite)
      query_analyzer -> lexical_retrieval   (always: BM25 searches the analyzer's terms)
      [semantic_retrieval, lexical_retrieval] -> reranker   (runs once, after BOTH)
      reranker --(conditional: route_after_rerank)-->
          generator | validator | aggregate_guard* | client_inventory**
      aggregate_guard --(conditional: route_after_guard)--> aggregate_decline | generator
      generator -> END
      validator -> END
      aggregate_decline -> END
      client_inventory -> END

      * D6 kill switch: the conditional-edge MAPPING (not the pure route function)
        sends "aggregate_guard" straight to "generator" when aggregate_guard_enabled
        is False — route_after_rerank always returns the same string either way.
      ** Same pattern for ``inventory_enabled``: False maps "client_inventory" to
        "generator", so an ``inventory`` classification is answered as it was before.

    Args:
        llm:       LLMPort implementation (injected by composition root). Used for any
                   node whose per-node llm below is not given.
        embedding: EmbeddingPort implementation.
        search:    SearchPort implementation.
        retrieval: RetrievalPort implementation.
        query_analyzer_llm: Optional LLMPort for the query_analyzer node (defaults to llm).
        generator_llm:      Optional LLMPort for the generator node (defaults to llm).
        validator_llm:      Optional LLMPort for the validator node (defaults to llm).
        source_format_reader: Optional SourceFormatReaderPort for the aggregate_guard
            node (defaults to None — safe as long as aggregate_guard_enabled is False,
            or no query ever classifies as "aggregate"; the composition root always
            supplies a real adapter in production).
        aggregate_guard_enabled: D6 kill switch (defaults to Settings.aggregate_guard_enabled
            at the composition root). When False, "aggregate" intent bypasses the guard
            entirely and reaches the generator directly — no CODE change, no image
            rebuild. W1 correction (post-apply-review): this DOES require an env-var
            change (AGGREGATE_GUARD_ENABLED, plumbed into the Helm ConfigMap) PLUS a
            pod restart — get_settings() is @lru_cache(maxsize=1), so a running pod
            never observes the new value without restarting. "No redeploy" was the
            wrong claim; "no code change / no rebuild, restart required" is the true
            one.
        client_inventory_reader: Optional ClientInventoryReaderPort for the client_inventory
            node. REQUIRED when ``inventory_enabled`` is True: the combination without a
            reader raises ``ValueError`` here, never when a question is routed.
        inventory_enabled: Kill switch of the inventory intent (``QueryTuning.inventory_enabled``,
            resolved once per request by the caller). Defaults to False so every caller that
            does not know the inventory (validate_test_case, older tests) keeps today's
            behavior. False routes an ``inventory`` classification to the generator.
        followup: True for a follow-up WITH history (the caller decides, from the
            history it loaded): the analyzer runs first and may rewrite the question
            into ``retrieval_question``, which both legs then use. False (default):
            the analyzer and the semantic leg run concurrently and nothing is
            rewritten. The lexical leg waits for the analyzer in both cases.

    Returns:
        A compiled LangGraph CompiledStateGraph ready for ainvoke.
    """
    if inventory_enabled and client_inventory_reader is None:
        raise ValueError(
            "inventory_enabled=True requires a client_inventory_reader: without it an "
            "'inventory' question would fail only when it is routed."
        )

    # Per-node LLM (cost optimization): a node without an explicit llm falls back to
    # `llm`. Backward-compatible — a single injected model still drives every node.
    # Enables e.g. a cheaper "fast" model for query_analyzer + generator while the
    # validator (the strict safety-net) stays on the primary model.
    query_analyzer_llm = query_analyzer_llm if query_analyzer_llm is not None else llm
    generator_llm = generator_llm if generator_llm is not None else llm
    validator_llm = validator_llm if validator_llm is not None else llm

    # W1 (post-apply-review): log the kill switch's state ONCE per graph build so an
    # operator can grep pod logs to confirm which mode a given pod is actually running
    # — this is also the verification signal for "did my restart pick up the env change".
    _logger.info("aggregate_guard_enabled=%s", aggregate_guard_enabled)
    _logger.info("inventory_enabled=%s", inventory_enabled)

    g: StateGraph[RAGState, None, RAGState, RAGState] = StateGraph(RAGState)

    # Call the node factories with KEYWORD args: their parameter orders differ
    # (make_semantic_retrieval_branch is embedding-first; make_validator is llm-first),
    # so positional wiring here would be an order-sensitive footgun. Keywords make the
    # wiring explicit and rename-/reorder-proof (build_graph itself is keyword-only for
    # the same reason).
    #
    # Cada add_node lleva un ignore [call-overload]: los factories devuelven un
    # ``Callable[[RAGState], Awaitable[dict]]``. mypy NO logra ligar el TypeVar
    # contravariante ``NodeInputT`` (acotado al Protocol StateLike de langgraph)
    # cuando el nodo llega como valor ``Callable`` en lugar de un ``async def``
    # declarado directamente — limitación de los stubs de langgraph 1.0, no del
    # código. En runtime los nodos son async callables válidos sobre RAGState.
    g.add_node("query_analyzer", make_query_analyzer(query_analyzer_llm))  # type: ignore[call-overload]
    g.add_node(  # type: ignore[call-overload]
        "semantic_retrieval",
        make_semantic_retrieval_branch(embedding=embedding, retrieval=retrieval),
    )
    g.add_node("lexical_retrieval", make_lexical_retriever(search))  # type: ignore[call-overload]
    g.add_node("reranker", make_reranker())  # type: ignore[call-overload]
    g.add_node("generator", make_generator(generator_llm))  # type: ignore[call-overload]
    g.add_node(  # type: ignore[call-overload]
        "validator",
        make_validator(llm=validator_llm, embedding=embedding, retrieval=retrieval, search=search),
    )
    g.add_node(  # type: ignore[call-overload]
        "aggregate_guard", make_aggregate_guard(source_format_reader)
    )
    g.add_node("aggregate_decline", make_aggregate_decline())  # type: ignore[call-overload]
    g.add_node(  # type: ignore[call-overload]
        "client_inventory",
        make_client_inventory(client_inventory_reader or _MissingInventoryReader()),
    )

    # Fan-out / fan-in. LangGraph is BSP: a superstep ends when all its tasks ended,
    # and a node sees only the writes of earlier supersteps.
    #
    # SEMANTIC LEG (paralelo-retrieval-y-conteo-fuentes). On a first turn it starts
    # from START, in the SAME superstep as the analyzer, which is why the embedding
    # and the pgvector search are ONE composite node: a separate search node would
    # wait for the analyzer. On a follow-up (streaming-e-hilo-de-conversacion, D3)
    # it embeds the analyzer's rewrite, so it MUST run after it.
    #
    # LEXICAL LEG (bm25-terminos-de-busqueda). BM25 searches the analyzer's
    # ``lexical_query``, so it runs after the analyzer on EVERY turn. On a first
    # turn that means superstep 2, i.e. after max(analyzer, semantic leg): BSP does
    # not let it start the moment the analyzer ends. On a follow-up both legs share
    # superstep 2 and run concurrently.
    #
    # ONE BARRIER. The list edge makes the reranker run once, after BOTH legs. The
    # intent routing leaves from the reranker: ``intent`` is already in the state,
    # because the lexical leg only started after the analyzer finished. A failure
    # in any branch fails the invocation with that branch's exception and cancels
    # the siblings of its superstep.
    g.add_edge(START, "query_analyzer")
    if followup:
        g.add_edge("query_analyzer", "semantic_retrieval")
    else:
        g.add_edge(START, "semantic_retrieval")
    g.add_edge("query_analyzer", "lexical_retrieval")
    g.add_edge(["semantic_retrieval", "lexical_retrieval"], "reranker")
    # D6 kill switch: the MAPPING (not route_after_rerank itself) decides whether the
    # "aggregate_guard" routing value actually reaches the guard node or bypasses it
    # straight to the generator — route_after_rerank stays pure either way.
    _after_rerank_mapping: dict[Hashable, str] = {
        "generator": "generator",
        "validator": "validator",
        "aggregate_guard": "aggregate_guard" if aggregate_guard_enabled else "generator",
        "client_inventory": "client_inventory" if inventory_enabled else "generator",
    }
    g.add_conditional_edges("reranker", route_after_rerank, _after_rerank_mapping)
    g.add_conditional_edges(
        "aggregate_guard",
        route_after_guard,
        {"aggregate_decline": "aggregate_decline", "generator": "generator"},
    )
    g.add_edge("generator", END)
    g.add_edge("validator", END)
    g.add_edge("aggregate_decline", END)
    g.add_edge("client_inventory", END)

    return g.compile()
