"""Tests RED→GREEN para los spans inline de nodos RAG (B7 F2, tareas 2.4-2.9).

Cubre los 5 nodos: query_analyzer, retriever, reranker, generator, validator.
Cada nodo tiene:
  - Test de span con atributos esperados (requiere span_exporter fixture).
  - Test de no-op sin TracerProvider (sin fixture, solo valida que no lanza).

Fixture span_exporter provisto por tests/unit/observability/conftest.py.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from tests.support.llm_stream import scripted_stream

# ---------------------------------------------------------------------------
# Helpers compartidos
# ---------------------------------------------------------------------------

_CHUNK = RetrievedChunk(
    chunk_id="chunk-1",
    text="texto de prueba",
    source_url="https://example.com/doc",
    chunk_index=0,
    score=0.85,
)

_EMBEDDING = Embedding(values=tuple([0.1] * 8))


def _make_llm_mock(intent: str = "query") -> MagicMock:
    from mobeats_kb.ports.llm_port import LLMResult

    llm = MagicMock()
    llm.generate_tool = AsyncMock(return_value={"intent": intent, "filters": {}})
    llm.generate = AsyncMock(return_value="respuesta generada")
    # The generator node consumes stream_with_usage (streaming-e-hilo-de-conversacion).
    llm.stream_with_usage = scripted_stream(LLMResult(text="respuesta generada"))
    return llm


def _make_retriever_ports(
    semantic_result: list[RetrievedChunk] | None = None,
    lexical_result: list[dict[str, Any]] | None = None,
) -> tuple[MagicMock, MagicMock, MagicMock]:
    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=_EMBEDDING)
    embedding._model = "bge-m3"

    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(return_value=semantic_result or [_CHUNK])

    search = MagicMock()
    search.lexical_search = AsyncMock(return_value=lexical_result or [])

    return embedding, retrieval, search


# ---------------------------------------------------------------------------
# query_analyzer
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_analyzer_emits_rag_query_analyzer_span_with_intent(
    span_exporter: Any,
) -> None:
    """query_analyzer emite span rag.query_analyzer con rag.node y rag.intent."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm_mock(intent="query")
    node = make_query_analyzer(llm)

    state: dict[str, Any] = {
        "question": "¿Cuál es la política de reembolso?",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    qa_spans = [s for s in spans if s.name == "rag.query_analyzer"]
    assert len(qa_spans) == 1, f"Esperaba 1 span rag.query_analyzer, got {[s.name for s in spans]}"

    span = qa_spans[0]
    assert span.attributes["rag.node"] == "query_analyzer"
    assert span.attributes["rag.intent"] == "query"


@pytest.mark.asyncio
async def test_query_analyzer_span_marks_the_rewrite_without_its_text(
    span_exporter: Any,
) -> None:
    """custom-spans-llm-rag §el-span-del-turno-mide-hilo-streaming-y-desenlace: a
    follow-up's rewrite is marked ``rag.rewrite.applied`` with the history's size, and
    no attribute carries the rewrite, the question or any history text."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    rewrite = "segundo paso del alta"
    history = [
        {"question": "historia-q1", "answer": "historia-a1-xx"},
        {"question": "historia-q2", "answer": "historia-a2"},
    ]
    llm = _make_llm_mock(intent="query")
    llm.generate_tool = AsyncMock(
        return_value={"intent": "query", "filters": {}, "standalone_question": rewrite}
    )

    await make_query_analyzer(llm)(
        {"question": "¿y el segundo?", "retrieval_question": "¿y el segundo?", "history": history}  # type: ignore[arg-type]
    )

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.query_analyzer")
    attributes = dict(span.attributes or {})
    assert attributes.get("rag.rewrite.applied") is True
    assert attributes.get("rag.history.turns") == 2
    assert attributes.get("rag.history.chars") == sum(
        len(t["question"]) + len(t["answer"]) for t in history
    )
    rendered = repr(attributes)
    for secret in (rewrite, "¿y el segundo?", *[v for t in history for v in t.values()]):
        assert secret not in rendered, f"rag.query_analyzer leaks {secret!r}: {rendered}"


@pytest.mark.asyncio
async def test_query_analyzer_ignores_a_rewrite_over_the_limit_and_marks_it(
    span_exporter: Any,
) -> None:
    """The 1000-char limit is enforced IN THE NODE, not only in the tool schema: a
    provider that does not honour ``maxLength`` must not feed a 1001-char rewrite to
    both retrieval branches. It is ignored (the question as typed is searched) and
    the span says so -- with a flag, never the text. 1000 chars exactly is accepted."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    history = [{"question": "historia-q1", "answer": "historia-a1"}]
    state = {"question": "¿y el segundo?", "retrieval_question": "¿y el segundo?"}

    for rewrite, accepted in (("r" * 1001, False), ("r" * 1000, True)):
        span_exporter.clear()
        llm = _make_llm_mock(intent="query")
        llm.generate_tool = AsyncMock(
            return_value={"intent": "query", "filters": {}, "standalone_question": rewrite}
        )

        update = await make_query_analyzer(llm)({**state, "history": history})  # type: ignore[arg-type]

        span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.query_analyzer")
        attributes = dict(span.attributes or {})
        if accepted:
            assert update.get("retrieval_question") == rewrite
            assert attributes.get("rag.rewrite.too_long") is False
        else:
            assert "retrieval_question" not in update, "an over-limit rewrite MUST be ignored"
            assert attributes.get("rag.rewrite.too_long") is True
            assert attributes.get("rag.rewrite.applied") is False
        assert rewrite not in repr(attributes)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state_extra", "tool_extra"),
    [
        ({}, {"standalone_question": "ignorada sin historial"}),
        ({"history": [{"question": "q", "answer": "a"}]}, {"standalone_question": "¿y eso?"}),
        ({"history": [{"question": "q", "answer": "a"}]}, {}),
    ],
    ids=["first-question", "rewrite-equal-to-question", "no-rewrite"],
)
async def test_query_analyzer_span_marks_no_rewrite_when_nothing_changed(
    span_exporter: Any, state_extra: dict[str, Any], tool_extra: dict[str, Any]
) -> None:
    """``rag.rewrite.applied`` is true ONLY when the retrieval text differs from the
    question: a first question, a rewrite identical to the question, and an absent
    rewrite are all ``False``; a first question reports zero history."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm_mock(intent="query")
    llm.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}, **tool_extra})

    await make_query_analyzer(llm)({"question": "¿y eso?", **state_extra})  # type: ignore[arg-type]

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.query_analyzer")
    attributes = dict(span.attributes or {})
    assert attributes.get("rag.rewrite.applied") is False
    assert attributes.get("rag.history.turns") == len(state_extra.get("history", []))
    if not state_extra:
        assert attributes.get("rag.history.chars") == 0


@pytest.mark.asyncio
async def test_query_analyzer_works_without_tracer_provider() -> None:
    """query_analyzer sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm_mock(intent="query")
    node = make_query_analyzer(llm)

    state: dict[str, Any] = {
        "question": "¿Cuál es la política de reembolso?",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
    }
    result = await node(state)  # type: ignore[arg-type]
    assert result["intent"] == "query"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool_extra", "applied", "dropped", "count", "filtered"),
    [
        ({"search_terms": "ripio wallet cripto"}, True, 2, 1, 0),
        ({"search_terms": "wallet"}, False, 1, 0, 0),
        ({}, False, 0, 0, 0),
        ({"search_terms": "   "}, False, 0, 0, 0),
        ({"search_terms": "documentación proyecto Ripio"}, True, 0, 1, 2),
        ({"search_terms": "documentación ripio wallet DOCUMENTACION"}, True, 1, 1, 2),
        ({"search_terms": "info Ripio"}, True, 1, 1, 0),
        ({"search_terms": "documentación proyecto"}, False, 0, 0, 2),
    ],
    ids=[
        "partly-dropped",
        "all-dropped",
        "absent",
        "blank",
        "request-words-filtered",
        "filtered-and-dropped-each-repeat-counted",
        "absent-request-word-is-dropped-not-filtered",
        "all-filtered",
    ],
)
async def test_query_analyzer_span_marks_the_search_terms_without_their_text(
    span_exporter: Any,
    tool_extra: dict[str, Any],
    applied: bool,
    dropped: int,
    count: int,
    filtered: int,
) -> None:
    """custom-spans-llm-rag (bm25-terminos-de-busqueda, bm25-filtro-palabras-de-pedido):
    ``rag.search_terms.applied`` says whether a ``lexical_query`` was written,
    ``rag.search_terms.dropped`` how many tokens the guard rejected for not being in
    the retrieved text, ``rag.search_terms.filtered`` how many it removed as request
    words, ``rag.search_terms.count`` how many tokens the written ``lexical_query``
    has, and no attribute carries the terms or the question."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm_mock(intent="query")
    llm.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}, **tool_extra})

    question = "¿Qué documentación tenemos del proyecto Ripio?"
    await make_query_analyzer(llm)({"question": question})  # type: ignore[arg-type]

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.query_analyzer")
    attributes = dict(span.attributes or {})
    assert attributes.get("rag.search_terms.applied") is applied
    assert attributes.get("rag.search_terms.dropped") == dropped
    assert attributes.get("rag.search_terms.count") == count
    assert attributes.get("rag.search_terms.filtered") == filtered
    rendered = repr(attributes).casefold()
    for secret in ("ripio", "wallet", "documentación", "documentacion", "proyecto", "info"):
        assert secret not in rendered, f"rag.query_analyzer leaks {secret!r}: {rendered}"


# ---------------------------------------------------------------------------
# retriever (semantic) + lexical retriever
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_emits_rag_retriever_span_with_hit_counts(
    span_exporter: Any,
) -> None:
    """The semantic node emits rag.retriever with its hit count and embed_model; the
    lexical node's count lives on ITS span (rag.lexical_search) since
    bm25-terminos-de-busqueda split the two legs into separate graph nodes."""
    from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever
    from mobeats_kb.rag.nodes.retriever import make_semantic_retriever

    sem_hits = [_CHUNK] * 5
    lex_hits = [
        {
            "id": f"lex-{i}",
            "text": f"text {i}",
            "source_url": "",
            "chunk_index": i,
            "org_id": "o",
            "collection_ids": ("p",),
        }
        for i in range(3)
    ]
    embedding, retrieval, search = _make_retriever_ports(
        semantic_result=sem_hits,
        lexical_result=lex_hits,
    )

    state: dict[str, Any] = {
        "question": "¿Cómo configuro el SSO?",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 10,
        "query_embedding": _EMBEDDING.values,
    }
    await make_semantic_retriever(embedding, retrieval)(state)  # type: ignore[arg-type]
    await make_lexical_retriever(search)(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    ret_spans = [s for s in spans if s.name == "rag.retriever"]
    assert len(ret_spans) == 1, f"Esperaba 1 span rag.retriever, got {[s.name for s in spans]}"

    span = ret_spans[0]
    assert span.attributes["rag.node"] == "retriever"
    assert span.attributes["rag.semantic_hits_count"] == 5
    assert span.attributes["rag.embed_model"] != ""
    assert "rag.lexical_hits_count" not in span.attributes

    lexical = next(s for s in spans if s.name == "rag.lexical_search")
    assert lexical.attributes["rag.node"] == "lexical_retriever"
    assert lexical.attributes["rag.hits_count"] == 3


@pytest.mark.asyncio
async def test_retriever_works_without_tracer_provider() -> None:
    """Both search nodes run without a TracerProvider (no-op, R3)."""
    from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever
    from mobeats_kb.rag.nodes.retriever import make_semantic_retriever

    embedding, retrieval, search = _make_retriever_ports()

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("p",),
        "org_id": "o",
        "top_k": 5,
        "query_embedding": _EMBEDDING.values,
    }
    semantic = await make_semantic_retriever(embedding, retrieval)(state)  # type: ignore[arg-type]
    lexical = await make_lexical_retriever(search)(state)  # type: ignore[arg-type]
    assert semantic == {"semantic_hits": [_CHUNK]}
    assert lexical == {"lexical_hits": []}


# ---------------------------------------------------------------------------
# lexical retriever — "the index cannot answer" vs "BM25 found nothing"
#
# Both outcomes leave ``rag.hits_count == 0`` on rag.lexical_search, so that
# attribute alone CANNOT tell an operator whether the hybrid half is broken or
# simply quiet. These two tests are a pair: neither one is meaningful without the
# other, because what is under test is the DIFFERENCE between them.
#
# bm25-terminos-de-busqueda moved the degradation attributes from rag.retriever to
# rag.lexical_search: the lexical leg is its own graph node now, and its span is the
# node's span.
# ---------------------------------------------------------------------------


def _lexical_state(**overrides: Any) -> dict[str, Any]:
    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 5,
    }
    state.update(overrides)
    return state


@pytest.mark.asyncio
async def test_retriever_names_the_cause_when_the_lexical_branch_degrades(
    span_exporter: Any,
) -> None:
    """A degraded lexical branch MUST carry a machine-readable REASON on its span.

    ``rag.lexical_degraded`` alone collapses two operationally opposite
    conditions: a transient infra failure (retry / wait) and a stale index
    mapping (recreate + re-index; retrying never helps).
    """
    from mobeats_kb.ports.search_port import StaleSearchIndexError
    from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever

    _, _, search = _make_retriever_ports()
    search.lexical_search = AsyncMock(
        side_effect=StaleSearchIndexError("index 'mobeats-kb-chunks' has no collection_id ...")
    )

    result = await make_lexical_retriever(search)(_lexical_state())  # type: ignore[arg-type]

    assert result == {"lexical_hits": []}
    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.lexical_search")
    assert span.attributes["rag.lexical_degraded"] is True
    assert span.attributes["rag.lexical_degraded_reason"] == "StaleSearchIndexError", (
        "the reason MUST identify the failure family, not just that one occurred; "
        f"got {span.attributes.get('rag.lexical_degraded_reason')!r}"
    )
    assert span.attributes["rag.hits_count"] == 0


@pytest.mark.asyncio
async def test_retriever_reports_no_degradation_when_bm25_simply_found_nothing(
    span_exporter: Any,
) -> None:
    """A genuine empty lexical result MUST NOT look degraded."""
    from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever

    _, _, search = _make_retriever_ports(lexical_result=[])

    await make_lexical_retriever(search)(_lexical_state())  # type: ignore[arg-type]

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.lexical_search")
    assert span.attributes["rag.hits_count"] == 0
    assert "rag.lexical_degraded" not in span.attributes, (
        "an ordinary empty BM25 result MUST NOT be reported as a degradation"
    )
    assert "rag.lexical_degraded_reason" not in span.attributes


@pytest.mark.asyncio
async def test_retriever_publishes_the_collection_scope_size(
    span_exporter: Any,
) -> None:
    """The THIRD cause of zero hits — an empty scope — MUST be readable on BOTH legs.

    A subject with no folder enabled resolves to an empty collection set, which
    matches nothing by construction. That zero is neither a degradation nor a
    miss, and without the scope size in the trace it is indistinguishable from
    either. The legs are separate nodes now, so each span carries it.
    """
    from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever
    from mobeats_kb.rag.nodes.retriever import make_semantic_retriever

    embedding, retrieval, search = _make_retriever_ports(lexical_result=[])
    state = _lexical_state(collection_ids=(), query_embedding=_EMBEDDING.values)

    await make_semantic_retriever(embedding, retrieval)(state)  # type: ignore[arg-type]
    await make_lexical_retriever(search)(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    for name in ("rag.retriever", "rag.lexical_search"):
        span = next(s for s in spans if s.name == name)
        assert span.attributes["rag.collection_scope_size"] == 0, name


# ---------------------------------------------------------------------------
# one span per search branch (query-latency-baseline)
#
# The latency of a /query has to be attributable per step: whether pgvector or
# OpenSearch was slow.
# ---------------------------------------------------------------------------

_SEARCH_SPANS = ("rag.semantic_search", "rag.lexical_search")
_SEARCH_DELAY_S = 0.05
_FAKE_TOOK_MS = 7


def _slow_search_ports(
    *, lexical_error: Exception | None = None
) -> tuple[MagicMock, MagicMock, MagicMock]:
    """Search ports that take 50 ms each, so a concurrent pair overlaps measurably."""
    import asyncio

    from opentelemetry import trace

    embedding, retrieval, search = _make_retriever_ports()

    async def _semantic(*_a: Any, **_k: Any) -> list[RetrievedChunk]:
        await asyncio.sleep(_SEARCH_DELAY_S)
        return [_CHUNK, _CHUNK]

    async def _lexical(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        await asyncio.sleep(_SEARCH_DELAY_S)
        if lexical_error is not None:
            raise lexical_error
        # Mirrors OpenSearchAdapter.lexical_search: an int took on the CURRENT
        # span (rag.lexical_search), written only on success.
        trace.get_current_span().set_attribute("opensearch.took_ms", _FAKE_TOOK_MS)
        return [{"id": "lex-1", "text": "t", "source_url": "", "chunk_index": 0}]

    retrieval.semantic_search = AsyncMock(side_effect=_semantic)
    search.lexical_search = AsyncMock(side_effect=_lexical)
    return embedding, retrieval, search


def _retriever_state(**overrides: Any) -> dict[str, Any]:
    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 5,
        "query_embedding": _EMBEDDING.values,
    }
    state.update(overrides)
    return state


@pytest.mark.asyncio
async def test_retriever_emits_search_spans_parented_and_overlapping(
    span_exporter: Any,
) -> None:
    """On a follow-up the two search legs run in the same superstep, so their spans
    overlap; rag.semantic_search is a child of rag.retriever and rag.lexical_search,
    the lexical node's own span, is a sibling of rag.retriever under rag.pipeline.

    Runs the REAL graph: overlap here is a property of the topology, not of a
    gather inside one node.
    """
    from opentelemetry import trace

    from mobeats_kb.rag.graph import build_graph

    embedding, retrieval, search = _slow_search_ports()
    graph = build_graph(
        llm=_make_llm_mock(), embedding=embedding, search=search, retrieval=retrieval, followup=True
    )
    tracer = trace.get_tracer("mobeats_kb.rag.pipeline")
    with tracer.start_as_current_span("rag.pipeline") as pipeline:
        await graph.ainvoke(
            _retriever_state(
                retrieval_question="q",
                history=[
                    {
                        "question": "h",
                        "answer": "a",
                        "source_collection_ids": (),
                        "cited_sources": (),
                    }
                ],
            )
        )

    spans = span_exporter.get_finished_spans()
    retriever_span = next(s for s in spans if s.name == "rag.retriever")
    semantic = next(s for s in spans if s.name == "rag.semantic_search")
    lexical = next(s for s in spans if s.name == "rag.lexical_search")

    assert semantic.parent is not None
    assert semantic.parent.span_id == retriever_span.context.span_id
    for node_span in (retriever_span, lexical):
        assert node_span.parent is not None
        assert node_span.parent.span_id == pipeline.get_span_context().span_id, node_span.name
    assert semantic.start_time < lexical.end_time
    assert lexical.start_time < semantic.end_time
    assert semantic.attributes["rag.hits_count"] == 2
    assert lexical.attributes["rag.hits_count"] == 1


@pytest.mark.asyncio
async def test_lexical_search_span_is_exported_when_lexical_degrades(
    span_exporter: Any,
) -> None:
    """A failed lexical attempt still exports its span, and the degradation is
    recorded ON it (not on rag.retriever, which no longer runs the lexical leg)."""
    from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever

    _, _, search = _slow_search_ports(
        lexical_error=RuntimeError("OpenSearch 403 signature does not match")
    )
    result = await make_lexical_retriever(search)(_retriever_state())  # type: ignore[arg-type]

    assert result == {"lexical_hits": []}
    spans = span_exporter.get_finished_spans()
    lexical = [s for s in spans if s.name == "rag.lexical_search"]
    assert len(lexical) == 1, f"rag.lexical_search not exported; got {[s.name for s in spans]}"
    assert lexical[0].attributes["rag.lexical_degraded"] is True
    assert lexical[0].attributes["rag.lexical_degraded_reason"] == "RuntimeError"
    assert "opensearch.took_ms" not in lexical[0].attributes


@pytest.mark.asyncio
async def test_search_spans_never_carry_a_collection_id(span_exporter: Any) -> None:
    """No search-span attribute value contains a collection id, the org id, the
    question or the lexical query."""
    from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever
    from mobeats_kb.rag.nodes.retriever import make_semantic_retriever

    secrets = (
        "col-secret-1",
        "col-secret-2",
        "org-secret-9",
        "pregunta-secreta-xyz",
        "terminos-secretos-4b",
    )
    embedding, retrieval, search = _slow_search_ports()
    state = _retriever_state(
        question=secrets[3],
        collection_ids=secrets[:2],
        org_id=secrets[2],
        lexical_query=secrets[4],
    )
    await make_semantic_retriever(embedding, retrieval)(state)  # type: ignore[arg-type]
    await make_lexical_retriever(search)(state)  # type: ignore[arg-type]

    assert search.lexical_search.call_args.args[1] == secrets[4]
    spans = span_exporter.get_finished_spans()
    search_spans = [s for s in spans if s.name in (*_SEARCH_SPANS, "rag.retriever")]
    assert {s.name for s in search_spans} == {*_SEARCH_SPANS, "rag.retriever"}
    for search_span in search_spans:
        rendered = repr(dict(search_span.attributes or {}))
        for secret in secrets:
            assert secret not in rendered, f"{search_span.name} leaks {secret!r}: {rendered}"


_PIPELINE_SPANS = frozenset(
    {
        "rag.query_analyzer",
        "rag.embedder",
        "rag.retriever",
        "rag.semantic_search",
        "rag.lexical_search",
        "rag.reranker",
        "rag.generator",
    }
)


@pytest.mark.asyncio
@pytest.mark.parametrize("followup", [False, True], ids=["first-question", "follow-up"])
async def test_no_pipeline_span_carries_the_question_or_a_collection_id(
    span_exporter: Any, followup: bool
) -> None:
    """No rag.* span of a full /query run carries the question or a scoped collection id.

    Runs the REAL graph with fake ports, so every node opens its own span. The
    search-span test above only covers the two search branches; a question written
    on ``rag.embedder`` or ``rag.retriever`` would leak the user's text into every
    exported trace and no other test would notice.

    The follow-up run (streaming-e-hilo-de-conversacion) also covers the new
    attributes: the rewrite and the history's texts MUST NOT leak either, while
    ``rag.rewrite.applied`` and ``rag.history.*`` are actually written (so the scan
    reads them instead of passing over their absence).
    """
    from mobeats_kb.rag.graph import build_graph

    question = "pregunta-centinela-qlb-7f3a"
    collection_ids = ("col-centinela-1", "col-centinela-2")
    secrets: tuple[str, ...] = (question, *collection_ids)
    state: dict[str, Any] = {
        "question": question,
        "collection_ids": collection_ids,
        "org_id": "org-1",
        "top_k": 5,
    }
    llm = _make_llm_mock()
    # bm25-terminos-de-busqueda: the analyzer's search terms become lexical_query and
    # reach BM25; they MUST NOT leak into any span either.
    lexical_query = "qlb 7f3a"
    llm.generate_tool = AsyncMock(
        return_value={"intent": "query", "filters": {}, "search_terms": lexical_query}
    )
    if followup:
        rewrite = "reescritura-centinela-9c1d"
        history = [
            {
                "question": "historia-q-centinela",
                "answer": "historia-a-centinela",
                "source_collection_ids": (),
                "cited_sources": (),
            }
        ]
        state.update(retrieval_question=question, history=history)
        lexical_query = "reescritura 9c1d"
        llm.generate_tool = AsyncMock(
            return_value={
                "intent": "query",
                "filters": {},
                "standalone_question": rewrite,
                "search_terms": lexical_query,
            }
        )
        secrets = (*secrets, rewrite, history[0]["question"], history[0]["answer"])
    secrets = (*secrets, lexical_query)

    embedding, retrieval, search = _slow_search_ports()
    graph = build_graph(
        llm=llm, embedding=embedding, search=search, retrieval=retrieval, followup=followup
    )
    await graph.ainvoke(state)

    spans = [s for s in span_exporter.get_finished_spans() if s.name.startswith("rag.")]
    assert _PIPELINE_SPANS <= {s.name for s in spans}
    analyzer = next(s for s in spans if s.name == "rag.query_analyzer")
    assert (analyzer.attributes or {}).get("rag.rewrite.applied") is followup
    assert (analyzer.attributes or {}).get("rag.history.turns") == (1 if followup else 0)
    assert (analyzer.attributes or {}).get("rag.search_terms.applied") is True
    assert search.lexical_search.call_args.args[1] == lexical_query
    # The scenario's GIVEN: the lexical adapter DID write opensearch.took_ms, so the
    # leak scan below covers that attribute instead of passing over its absence.
    lexical = next(s for s in spans if s.name == "rag.lexical_search")
    assert (lexical.attributes or {}).get("opensearch.took_ms") == _FAKE_TOOK_MS, (
        f"rag.lexical_search MUST carry opensearch.took_ms; got {dict(lexical.attributes or {})}"
    )
    for span in spans:
        rendered = repr(dict(span.attributes or {})) + repr(
            [dict(event.attributes or {}) for event in span.events]
        )
        for secret in secrets:
            assert secret not in rendered, f"{span.name} leaks {secret!r}: {rendered}"


# ---------------------------------------------------------------------------
# embedder
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_embedder_works_without_tracer_provider() -> None:
    """embedder sin TracerProvider no lanza (no-op)."""
    from mobeats_kb.rag.nodes.embedder import make_embedder

    embedding, _retrieval, _search = _make_retriever_ports()
    result = await make_embedder(embedding)({"question": "q"})  # type: ignore[arg-type]

    assert set(result) == {"query_embedding"}


# ---------------------------------------------------------------------------
# reranker
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reranker_emits_rag_reranker_span_with_rrf_and_confidence(
    span_exporter: Any,
) -> None:
    """reranker emite span rag.reranker con rrf_k=60, fused_unique_count y confidence."""
    from mobeats_kb.rag.nodes.reranker import make_reranker

    # 4 semantic + 3 lexical, 2 solapados -> 5 únicos
    sem_hits = [
        RetrievedChunk(chunk_id=f"c{i}", text="t", source_url="", chunk_index=i, score=0.9)
        for i in range(4)
    ]
    lex_hits = [
        {
            "id": f"c{i}",
            "text": "t",
            "source_url": "",
            "chunk_index": i,
            "org_id": "o",
            "collection_ids": ("p",),
        }
        for i in range(2, 5)  # ids c2, c3, c4 — c2 y c3 solapan con sem
    ]

    node = make_reranker()
    state: dict[str, Any] = {
        "semantic_hits": sem_hits,
        "lexical_hits": lex_hits,
        "top_k": 10,
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    rr_spans = [s for s in spans if s.name == "rag.reranker"]
    assert len(rr_spans) == 1, f"Esperaba 1 span rag.reranker, got {[s.name for s in spans]}"

    span = rr_spans[0]
    assert span.attributes["rag.node"] == "reranker"
    assert span.attributes["rag.rrf_k"] == 60
    fused = span.attributes["rag.fused_unique_count"]
    assert fused == 5, f"Esperaba 5 chunks únicos, got {fused}"
    conf = span.attributes["rag.confidence"]
    assert 0.0 <= conf <= 1.0


@pytest.mark.asyncio
async def test_reranker_works_without_tracer_provider() -> None:
    """reranker sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.reranker import make_reranker

    node = make_reranker()
    state: dict[str, Any] = {
        "semantic_hits": [_CHUNK],
        "lexical_hits": [],
        "top_k": 5,
    }
    result = await node(state)  # type: ignore[arg-type]
    assert "reranked_chunks" in result
    assert "confidence" in result


# ---------------------------------------------------------------------------
# generator
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generator_emits_rag_generator_span(span_exporter: Any) -> None:
    """generator emite span rag.generator con rag.node = 'generator'."""
    from mobeats_kb.rag.nodes.generator import make_generator

    llm = _make_llm_mock()
    node = make_generator(llm)

    state: dict[str, Any] = {
        "question": "¿Qué es SSO?",
        "reranked_chunks": [_CHUNK],
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    gen_spans = [s for s in spans if s.name == "rag.generator"]
    assert len(gen_spans) == 1, f"Esperaba 1 span rag.generator, got {[s.name for s in spans]}"

    span = gen_spans[0]
    assert span.attributes["rag.node"] == "generator"


@pytest.mark.asyncio
async def test_llm_span_opened_with_start_span_nests_under_rag_generator(
    span_exporter: Any,
) -> None:
    """An adapter that opens llm.generate with start_span (not current) nests under rag.generator.

    The node consumes ``stream_with_usage`` INSIDE its ``rag.generator`` span, so the
    adapter's span takes it as parent when the stream opens, although the adapter
    never makes its own span current.
    """
    from collections.abc import AsyncIterator

    from opentelemetry import trace

    from mobeats_kb.ports.llm_port import LLMDelta, LLMPort, LLMResult
    from mobeats_kb.rag.nodes.generator import make_generator

    class _StartSpanLLM(LLMPort):
        async def generate(self, *args: Any, **kwargs: Any) -> str:
            return "blocking"

        async def generate_tool(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            raise AssertionError("not used by the generator")

        async def stream_with_usage(
            self, *args: Any, **kwargs: Any
        ) -> AsyncIterator[LLMDelta | LLMResult]:
            span = trace.get_tracer("test.llm").start_span("llm.generate")
            try:
                yield LLMDelta(text="respuesta")
            finally:
                span.end()
            yield LLMResult(text="respuesta")

    node = make_generator(_StartSpanLLM())
    await node({"question": "¿Qué es SSO?", "reranked_chunks": [_CHUNK]})  # type: ignore[typeddict-item]

    spans = span_exporter.get_finished_spans()
    generator = next(s for s in spans if s.name == "rag.generator")
    llm_spans = [s for s in spans if s.name == "llm.generate"]
    assert len(llm_spans) == 1, f"expected one llm.generate span, got {[s.name for s in spans]}"
    assert llm_spans[0].parent is not None
    assert llm_spans[0].parent.span_id == generator.context.span_id


@pytest.mark.asyncio
async def test_generator_works_without_tracer_provider() -> None:
    """generator sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.generator import make_generator

    llm = _make_llm_mock()
    node = make_generator(llm)

    state: dict[str, Any] = {
        "question": "¿Qué es SSO?",
        "reranked_chunks": [_CHUNK],
    }
    result = await node(state)  # type: ignore[arg-type]
    assert "answer" in result
    assert "sources" in result


# ---------------------------------------------------------------------------
# validator
# ---------------------------------------------------------------------------


def _make_validator_llm(is_valid: bool | None = True, issues: list[str] | None = None) -> MagicMock:
    llm = MagicMock()
    llm.generate_tool = AsyncMock(
        return_value={
            "is_valid": is_valid,
            "issues": issues or [],
            "suggestions": [],
        }
    )
    return llm


@pytest.mark.asyncio
async def test_validator_emits_rag_validator_span_valid_no_issues(
    span_exporter: Any,
) -> None:
    """validator emite span rag.validator con is_valid=True y issues_count=0."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = _make_validator_llm(is_valid=True, issues=[])
    node = make_validator(llm=llm, embedding=MagicMock(), retrieval=MagicMock(), search=MagicMock())

    state: dict[str, Any] = {
        "test_case": {"title": "TC-1", "steps": []},
        "reranked_chunks": [_CHUNK],
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    val_spans = [s for s in spans if s.name == "rag.validator"]
    assert len(val_spans) == 1, f"Esperaba 1 span rag.validator, got {[s.name for s in spans]}"

    span = val_spans[0]
    assert span.attributes["rag.node"] == "validator"
    assert span.attributes["rag.is_valid"] is True
    assert span.attributes["rag.issues_count"] == 0


@pytest.mark.asyncio
async def test_validator_emits_rag_validator_span_invalid_with_issues(
    span_exporter: Any,
) -> None:
    """validator emite is_valid=False e issues_count=2 cuando hay problemas."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = _make_validator_llm(is_valid=False, issues=["hallucination detected", "source missing"])
    node = make_validator(llm=llm, embedding=MagicMock(), retrieval=MagicMock(), search=MagicMock())

    state: dict[str, Any] = {
        "test_case": {"title": "TC-2", "steps": []},
        "reranked_chunks": [_CHUNK],
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    val_spans = [s for s in spans if s.name == "rag.validator"]
    assert len(val_spans) == 1

    span = val_spans[0]
    assert span.attributes["rag.is_valid"] is False
    assert span.attributes["rag.issues_count"] == 2


@pytest.mark.asyncio
async def test_validator_skips_is_valid_when_none(span_exporter: Any) -> None:
    """validator NO setea rag.is_valid si el resultado retorna None."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = _make_validator_llm(is_valid=None, issues=[])
    node = make_validator(llm=llm, embedding=MagicMock(), retrieval=MagicMock(), search=MagicMock())

    state: dict[str, Any] = {
        "test_case": {"title": "TC-3", "steps": []},
        "reranked_chunks": [],
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    val_spans = [s for s in spans if s.name == "rag.validator"]
    assert len(val_spans) == 1

    span = val_spans[0]
    assert "rag.is_valid" not in span.attributes


@pytest.mark.asyncio
async def test_validator_works_without_tracer_provider() -> None:
    """validator sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = _make_validator_llm(is_valid=True, issues=[])
    node = make_validator(llm=llm, embedding=MagicMock(), retrieval=MagicMock(), search=MagicMock())

    state: dict[str, Any] = {
        "test_case": {"title": "TC-1", "steps": []},
        "reranked_chunks": [_CHUNK],
    }
    result = await node(state)  # type: ignore[arg-type]
    assert "is_valid" in result
    assert "issues" in result
