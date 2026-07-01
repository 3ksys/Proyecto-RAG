"""RAG graph builder — wires all nodes into a compiled LangGraph StateGraph.

Design §5/§6 (B5 F5):
  - build_graph(**ports) -> CompiledStateGraph
  - route_by_intent: both intents go to retriever first.
  - route_after_rerank: "query" -> generator, "validate" -> validator.

LangGraph 1.0 API (langgraph>=1.0,<2.0):
  from langgraph.graph import END, StateGraph, START
  g.add_edge(START, ...) — NOT set_entry_point.
  g.add_conditional_edges(node, route_fn, mapping_dict).

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
Only ports are injected by the composition root (api/routers/). langgraph IS
allowed here — it is rag's own orchestration framework.
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from mobeats_kb.rag.nodes.generator import make_generator
from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer
from mobeats_kb.rag.nodes.reranker import make_reranker
from mobeats_kb.rag.nodes.retriever import make_retriever
from mobeats_kb.rag.nodes.validator import make_validator
from mobeats_kb.rag.state import RAGState


def route_by_intent(state: RAGState) -> str:
    """Route after query_analyzer: ALWAYS go to retriever.

    Both "query" and "validate" intents need retrieved chunks before
    generation/validation can proceed.

    Args:
        state: Current RAGState (must contain "intent" key after query_analyzer).

    Returns:
        "retriever" unconditionally.
    """
    return "retriever"


def route_after_rerank(state: RAGState) -> str:
    """Route after reranker based on intent.

    - "query"    -> "generator"  (synthesize an answer from chunks)
    - "validate" -> "validator"  (validate the test case against chunks)
    - anything else -> ValueError (fail-closed; unknown intent is a logic error)

    Args:
        state: Current RAGState (must contain "intent" key).

    Returns:
        "generator" or "validator".

    Raises:
        ValueError: If intent is not "query" or "validate".
    """
    intent: str = state["intent"]
    if intent == "query":
        return "generator"
    if intent == "validate":
        return "validator"
    raise ValueError(
        f"Unknown intent '{intent}': expected 'query' or 'validate'. "
        "This is a logic error — check the query_analyzer node output."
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
) -> Any:
    """Build and compile the RAG LangGraph StateGraph.

    Five nodes:
      query_analyzer  — classify intent + extract filters (LLM tool call)
      retriever       — hybrid semantic + lexical search (parallel)
      reranker        — Reciprocal Rank Fusion + confidence
      generator       — grounded answer synthesis (query intent)
      validator       — test-case validation against chunks (validate intent)

    Edges:
      START -> query_analyzer
      query_analyzer --(conditional: route_by_intent)--> retriever
      retriever -> reranker
      reranker --(conditional: route_after_rerank)--> generator | validator
      generator -> END
      validator -> END

    Args:
        llm:       LLMPort implementation (injected by composition root). Used for any
                   node whose per-node llm below is not given.
        embedding: EmbeddingPort implementation.
        search:    SearchPort implementation.
        retrieval: RetrievalPort implementation.
        query_analyzer_llm: Optional LLMPort for the query_analyzer node (defaults to llm).
        generator_llm:      Optional LLMPort for the generator node (defaults to llm).
        validator_llm:      Optional LLMPort for the validator node (defaults to llm).

    Returns:
        A compiled LangGraph CompiledStateGraph ready for ainvoke.
    """
    # Per-node LLM (cost optimization): a node without an explicit llm falls back to
    # `llm`. Backward-compatible — a single injected model still drives every node.
    # Enables e.g. a cheaper "fast" model for query_analyzer + generator while the
    # validator (the strict safety-net) stays on the primary model.
    query_analyzer_llm = query_analyzer_llm if query_analyzer_llm is not None else llm
    generator_llm = generator_llm if generator_llm is not None else llm
    validator_llm = validator_llm if validator_llm is not None else llm

    g: StateGraph[RAGState, None, RAGState, RAGState] = StateGraph(RAGState)

    # Call the node factories with KEYWORD args: their parameter orders differ
    # (make_retriever is embedding-first; make_validator is llm-first), so positional
    # wiring here would be an order-sensitive footgun. Keywords make the wiring explicit
    # and rename-/reorder-proof (build_graph itself is keyword-only for the same reason).
    #
    # Cada add_node lleva un ignore [call-overload]: los factories devuelven un
    # ``Callable[[RAGState], Awaitable[dict]]``. mypy NO logra ligar el TypeVar
    # contravariante ``NodeInputT`` (acotado al Protocol StateLike de langgraph)
    # cuando el nodo llega como valor ``Callable`` en lugar de un ``async def``
    # declarado directamente — limitación de los stubs de langgraph 1.0, no del
    # código. En runtime los nodos son async callables válidos sobre RAGState.
    g.add_node("query_analyzer", make_query_analyzer(query_analyzer_llm))  # type: ignore[call-overload]
    g.add_node(  # type: ignore[call-overload]
        "retriever", make_retriever(embedding=embedding, retrieval=retrieval, search=search)
    )
    g.add_node("reranker", make_reranker())  # type: ignore[call-overload]
    g.add_node("generator", make_generator(generator_llm))  # type: ignore[call-overload]
    g.add_node(  # type: ignore[call-overload]
        "validator",
        make_validator(llm=validator_llm, embedding=embedding, retrieval=retrieval, search=search),
    )

    g.add_edge(START, "query_analyzer")
    g.add_conditional_edges("query_analyzer", route_by_intent, {"retriever": "retriever"})
    g.add_edge("retriever", "reranker")
    g.add_conditional_edges(
        "reranker",
        route_after_rerank,
        {"generator": "generator", "validator": "validator"},
    )
    g.add_edge("generator", END)
    g.add_edge("validator", END)

    return g.compile()
