"""Use case: Query the knowledge base with a natural language question.

Orchestrates the full RAG pipeline by building a LangGraph compiled graph
and running it with the question + context.

``stream()`` is the turn as a stream of events (``Sources``, ``Delta``, one final
``Completed``), read from ``astream(stream_mode=["custom", "values"])``: the
"custom" chunks are what the generator node emits through the graph's stream
writer, and the LAST "values" chunk is the final state. ``execute()`` consumes
``stream()`` and returns the ``Completed`` state, so the JSON and the streamed turn
cannot drift apart (streaming-e-hilo-de-conversacion, design D3).

Depends only on ports and rag/ (via build_graph). MUST NOT import infrastructure
or any vendor SDK (anthropic, etc.).
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing
from dataclasses import dataclass
from typing import Any

from mobeats_kb.application.services.pricing import estimate_generation_cost_usd
from mobeats_kb.rag.graph import build_graph
from mobeats_kb.rag.state import HistoryTurn

# The two graph stream modes the turn needs, in the shape LangGraph expects.
_STREAM_MODES = ["custom", "values"]


@dataclass(frozen=True)
class Sources:
    """The citations of the answer, emitted BEFORE the model starts writing it."""

    sources: list[dict[str, Any]]


@dataclass(frozen=True)
class Delta:
    """One fragment of the answer's text, in order."""

    text: str


@dataclass(frozen=True)
class Completed:
    """The turn's final state: exactly what ``execute()`` returns."""

    state: dict[str, Any]


TurnEvent = Sources | Delta | Completed


class QueryKnowledgeUseCase:
    """Retrieve relevant chunks and synthesize an answer via the RAG graph.

    Flow (delegated to build_graph):
    1. query_analyzer  — classify intent, extract filters (LLM tool call). Intent
       may be "query", "validate", "aggregate" (tabular-aggregation-guard) or
       "inventory" (inventario-documentos-por-cliente).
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
    7. client_inventory — (inventory intent only, when enabled) a deterministic
       Markdown listing of the client documents of the turn's scope, read from SQL:
       no generator, no sources, ``confidence`` None, no ``usage``.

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
    are unaffected. `client_inventory_reader` (defaults to None) and
    `inventory_enabled` (defaults to False) are the client inventory's port and
    kill switch (inventario-documentos-por-cliente D3): a caller that does not
    pass them keeps today's behavior, and both composition roots (T1 and the
    evaluation runner) pass them from the resolved `QueryTuning`.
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
        client_inventory_reader: Any | None = None,
        inventory_enabled: bool = False,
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
        # inventario-documentos-por-cliente D3: same pattern, port + kill switch.
        self._client_inventory_reader = client_inventory_reader
        self._inventory_enabled = inventory_enabled

    async def stream(
        self,
        *,
        question: str,
        collection_ids: Sequence[str],
        org_id: str,
        top_k: int = 10,
        history: Sequence[HistoryTurn] = (),
    ) -> AsyncGenerator[TurnEvent, None]:
        """Run the RAG pipeline as a stream of turn events.

        Yields, in order: ``Sources`` at most once and only on the generator path,
        zero or more ``Delta``, and exactly one final ``Completed`` whose state is
        what ``execute()`` returns. The aggregate-decline, client-inventory and
        validator paths yield only ``Completed``. A pipeline exception propagates as
        itself (never wrapped in an event). Arguments: see ``execute()``; ``history``
        holds the visible prior turns already prepared for a prompt
        (``rag.history.build_history``) -- non-empty selects the follow-up topology
        (the analyzer rewrites first).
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
            client_inventory_reader=self._client_inventory_reader,
            inventory_enabled=self._inventory_enabled,
            followup=bool(history),
        )
        initial_state = {
            "question": question,
            # Retrieval starts on the question as typed; only a follow-up's analyzer
            # overwrites it with the self-contained rewrite.
            "retrieval_question": question,
            "history": list(history),
            "collection_ids": tuple(collection_ids),
            "org_id": org_id,
            "top_k": top_k,
        }
        final: dict[str, Any] | None = None
        async for mode, chunk in graph.astream(initial_state, stream_mode=_STREAM_MODES):
            if mode == "values":
                final = chunk
                continue
            event = _turn_event(chunk)
            if event is not None:
                yield event
        if final is None:  # pragma: no cover - LangGraph always emits the input values
            raise RuntimeError("the RAG graph produced no state")
        yield Completed(_shape_result(final))

    async def execute(
        self,
        *,
        question: str,
        collection_ids: Sequence[str],
        org_id: str,
        top_k: int = 10,
        history: Sequence[HistoryTurn] = (),
    ) -> dict[str, Any]:
        """Execute a RAG query: consume ``stream()`` and return its ``Completed`` state.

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
            history:        Visible prior turns of the thread, prompt-ready; empty
                            for a first question.

        Returns:
            Dict with keys: answer (str|None), sources (list[dict]), confidence (float|None),
            usage, source_collection_ids (tuple[str, ...] | None — server-only) and
            retrieval_question (str — server-only: the follow-up's rewrite, else
            the question as typed).
        """
        events = self.stream(
            question=question,
            collection_ids=collection_ids,
            org_id=org_id,
            top_k=top_k,
            history=history,
        )
        async with aclosing(events):
            async for event in events:
                if isinstance(event, Completed):
                    return event.state
        raise RuntimeError("the turn stream ended without a Completed event")  # pragma: no cover


def _turn_event(chunk: Any) -> Sources | Delta | None:
    """Map a node's custom stream chunk to a turn event; unknown chunks are not turn events."""
    if not isinstance(chunk, dict):
        return None
    if chunk.get("type") == "sources":
        return Sources(sources=list(chunk["sources"]))
    if chunk.get("type") == "delta":
        return Delta(text=chunk["text"])
    return None


def _shape_result(result: dict[str, Any]) -> dict[str, Any]:
    """The graph's final state reduced to the use case's result (an explicit whitelist)."""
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
        # What retrieval searched: a follow-up's self-contained rewrite, else the
        # question as typed (stream() seeds it). Server-only, like
        # source_collection_ids: api/query_turn.py builds every response and stored
        # row field by field and never forwards it (evaluacion-de-respuestas).
        "retrieval_question": result.get("retrieval_question") or result.get("question"),
    }
