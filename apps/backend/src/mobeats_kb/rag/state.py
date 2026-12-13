"""RAGState — shared TypedDict for all LangGraph RAG nodes.

Brought forward from F4 to F3 because F3 nodes (retriever, reranker) already
annotate ``state: RAGState``. The full set of keys covers the complete pipeline
through F4 (generator, validator); unused keys are ``total=False`` so nodes can
return partial updates safely.

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from typing_extensions import TypedDict


class HistoryTurn(TypedDict):
    """One prior VISIBLE turn of the thread, as it enters a prompt.

    ``answer`` is already truncated and stripped of citation markers
    (``rag.history.build_history``). Built by the caller from turns the reader can
    still see (D8); a node never fetches history itself.

    ``source_collection_ids`` is that turn's persisted provenance. The generator
    adds it to the new turn's provenance: an answer placed in the prompt can be
    restated, so the new turn MUST stay hidden from whoever cannot read it. It
    never enters a prompt and never leaves the server.

    ``cited_sources`` are the names that turn's answer cited, read from the
    reader-visible persisted answer before its markers were stripped. Analyzer-only:
    they enter the analyzer's quoted history block so a follow-up rewrite can name
    the document, and never the generator's messages.
    """

    question: str
    answer: str
    source_collection_ids: tuple[str, ...]
    cited_sources: tuple[str, ...]


class RAGState(TypedDict, total=False):
    """Shared state bag passed through every LangGraph RAG node.

    All keys are optional (``total=False``) — nodes perform PARTIAL updates
    by returning only the keys they produce.  LangGraph merges the returned
    dict into the existing state.

    F3 keys (retriever + reranker):
        question:       Raw user question string, AS TYPED: the generator sees it and
                        it is what gets persisted.
        retrieval_question: The text that feeds the embedding and the lexical
                        search. The caller initialises it to ``question``; the
                        query_analyzer overwrites it ONLY on a follow-up with history
                        and a non-empty rewrite. It MUST NOT influence
                        ``collection_ids`` or any filter: an injection through the
                        history can change WHAT is searched, never WHERE.
        lexical_query:  The words BM25 searches by (bm25-terminos-de-busqueda): the
                        query_analyzer's ``search_terms`` after its deterministic
                        guard kept only the tokens present in the retrieval text.
                        The caller does NOT initialise it: ABSENT means "BM25
                        searches ``retrieval_text(state)``", so a pre-filled
                        question would silently bypass a follow-up's rewrite. Only
                        the lexical branch reads it; the embedding never does. Like
                        ``retrieval_question``, it MUST NOT influence any filter.
        client_mention: The client name an ``inventory`` question asked about, after the
                        query_analyzer's guard kept only the words present in the retrieved
                        text (inventario-documentos-por-cliente). Written ONLY for intent
                        ``inventory``; ABSENT means "list every client". The caller does NOT
                        initialise it, and only ``client_inventory`` reads it. MUST be declared
                        here: langgraph silently drops an undeclared key, and the inventory
                        would then list every client instead of the asked one. Never in a
                        span, response or persisted row.
        history:        Prior visible turns (ascending), each a ``HistoryTurn``;
                        ``[]`` on a new question. Graph-internal: MUST NOT travel in
                        any response nor be persisted.
        collection_ids: The caller's RESOLVED scope — the tuple of collections
                        both retrieval branches filter by (design D2). MUST be
                        declared here: langgraph silently DROPS any key a node
                        returns that this TypedDict does not declare, and a
                        dropped scope key would make the retriever read `[]`,
                        i.e. return 0 chunks for everyone. (That exact class of
                        bug already happened once here with `guard_degraded`.)

                        REPLACES the old `project_id: str` key, which is GONE
                        rather than kept alongside. Once the retriever started
                        reading the set, NOTHING read the scalar — a grep for
                        `state["project_id"]` across `src/` returns nothing — so
                        keeping it would have left a second, UNFILTERED spelling
                        of the scope in the state for the next reader to pick
                        up. A dead axis next to a live one is how the two
                        diverge.
        org_id:         UUID string of the tenant (RLS / lexical filter).
        top_k:          Maximum number of results to retrieve/rerank.
        intent:         Query intent classification result (F4 query-analyzer).
        filters:        Extra structured filters for retrieval (F4 query-analyzer).
        query_embedding: The question's vector (set by embedder, read by retriever).
                        Graph-internal: MUST NOT travel in any response nor be
                        persisted. ``Embedding.values`` as-is — a read-only float32
                        memoryview, the width pgvector compares against.
        semantic_hits:  list[RetrievedChunk] from vector search (set by retriever).
        lexical_hits:   list[dict] from BM25 search (set by retriever).
        reranked_chunks: list[RetrievedChunk] ordered by RRF score (set by reranker).
        answer:         Generated answer string (set by generator, F4).
        sources:        list[dict] citation records for the answer (set by generator):
                        ``{"source_url": str, "chunk_index": int, "text": str}``, where
                        ``text`` is the exact chunk text the model received. ``[]`` on
                        the decline path. Ships to the client verbatim: no internal ids.
        source_collection_ids: sorted, unique collections the cited chunks came from
                        (set by generator and aggregate_decline; consulta-multi-area-
                        coleccion D5). SERVER-ONLY: persisted on the turn, never in
                        ``sources`` nor in any response. MUST stay declared here --
                        langgraph drops an undeclared key between nodes.
        confidence:     Float in [0,1] — RRF-based confidence (set by reranker).
        usage:          Token usage from the generation step, set by the generator node.
                        Shape: ``{"model": str|None, "input_tokens": int, "output_tokens": int}``.
                        Absent when the LLM adapter does not report token counts.
        test_case:      Dict of the test-case fixture for the validator node (F4).
        is_valid:       Bool result from the validator node (F4).
        issues:         list[str] of validation issue descriptions (F4).
        suggestions:    list[str] of improvement suggestions from the validator (F4).
        guard_decision: "decline" | "proceed" — set by the aggregate_guard node
                        (tabular-aggregation-guard D3). Only meaningful when
                        intent == "aggregate"; absent otherwise.
        source_formats: list[str] of distinct content types resolved for the
                        retrieved chunks' sources, set by the aggregate_guard
                        node. Empty when the guard did not run or found nothing.
        guard_degraded: bool — set by the aggregate_guard node. True ONLY when
                        the SourceFormatReaderPort lookup raised (D3 fail-open):
                        the guard degrades to "proceed" rather than manufacture
                        a refusal. MUST be declared here — langgraph silently
                        drops any key a node returns that is not declared in
                        this TypedDict (post-apply-review CRITICAL fix: this
                        key was previously dropped from the graph's final
                        state on every request, leaving the `rag.guard_degraded`
                        span attribute as the only surviving signal, which is a
                        no-op whenever otel_enabled=False — the code and chart
                        default; only dev exports traces, to signoz-dev).
    """

    question: str
    retrieval_question: str
    lexical_query: str
    client_mention: str
    history: list[HistoryTurn]
    collection_ids: tuple[str, ...]
    org_id: str
    top_k: int
    intent: str
    filters: dict[str, Any]
    query_embedding: Sequence[float]
    semantic_hits: list[Any]
    lexical_hits: list[Any]
    reranked_chunks: list[Any]
    answer: str | None
    sources: list[dict[str, Any]]
    source_collection_ids: tuple[str, ...]
    confidence: float | None
    usage: dict[str, Any]
    test_case: dict[str, Any]
    is_valid: bool | None
    issues: list[str]
    suggestions: list[str] | None
    guard_decision: str
    source_formats: list[str]
    guard_degraded: bool


def retrieval_text(state: RAGState) -> str:
    """The text both retrieval branches search by: the follow-up's rewrite
    (``retrieval_question``) when present, else the question as typed.

    ONE helper for the embedder and the lexical search, so the two branches cannot
    search by different texts. It only selects WHAT is searched: the scope filter
    (``collection_ids``) never depends on it.
    """
    return state.get("retrieval_question") or state["question"]
