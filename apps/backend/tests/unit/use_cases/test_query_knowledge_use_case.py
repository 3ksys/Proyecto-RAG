"""Tests for application/use_cases/query_knowledge.py — QueryKnowledgeUseCase.

TDD cycle (F5):
  RED  — these tests fail because the stub doesn't match the new contract.
  GREEN — replace the stub with a real implementation that uses build_graph.

Patch target: mobeats_kb.application.use_cases.query_knowledge.build_graph

streaming-e-hilo-de-conversacion: ``execute`` consumes ``stream`` (the graph's
``astream(stream_mode=["custom", "values"])``), so the patched graphs below answer
``astream`` and make ``ainvoke`` fail.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.support.llm_stream import scripted_stream


def _graph_streaming(
    final_state: dict[str, Any],
    *,
    custom: Sequence[dict[str, Any]] = (),
    capture: dict[str, Any] | None = None,
) -> MagicMock:
    """A compiled-graph stand-in that serves ``astream`` -- and refuses ``ainvoke``.

    Emits the ``custom`` events, an intermediate ``values`` snapshot (the input) and
    then ``final_state`` as the LAST ``values`` chunk, like LangGraph does.
    """

    async def _astream(state: dict[str, Any], stream_mode: Any = None, **_kwargs: Any):
        if capture is not None:
            capture.update(state)
            capture["__stream_mode__"] = stream_mode
        for event in custom:
            yield ("custom", event)
        yield ("values", dict(state))
        yield ("values", final_state)

    graph = MagicMock()
    graph.astream = MagicMock(side_effect=_astream)
    graph.ainvoke = AsyncMock(side_effect=AssertionError("the use case must consume astream"))
    return graph


# ---------------------------------------------------------------------------
# Constructor
# ---------------------------------------------------------------------------


def test_query_knowledge_use_case_accepts_retrieval_port():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    llm = MagicMock()
    embedding = MagicMock()
    search = MagicMock()
    retrieval = MagicMock()

    uc = QueryKnowledgeUseCase(embedding=embedding, search=search, llm=llm, retrieval=retrieval)

    assert uc._embedding is embedding
    assert uc._search is search
    assert uc._llm is llm
    assert uc._retrieval is retrieval


# ---------------------------------------------------------------------------
# execute — happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_knowledge_use_case_returns_answer_sources_and_confidence():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    fake_result = {
        "answer": "resp",
        "sources": [{"source_url": "s3://b/d.pdf", "chunk_index": 2}],
        "confidence": 0.82,
    }

    fake_graph = _graph_streaming(fake_result)

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=fake_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        result = await uc.execute(
            question="what is X?",
            collection_ids=("proj-1",),
            org_id="org-1",
            top_k=10,
        )

    assert result["answer"] == "resp"
    assert result["sources"] == [{"source_url": "s3://b/d.pdf", "chunk_index": 2}]
    assert result["confidence"] == 0.82
    assert result["usage"] is None  # fake_result has no "usage" key


@pytest.mark.asyncio
async def test_query_knowledge_use_case_propagates_none_confidence():
    """Confidence=None from the graph MUST be returned as None (NOT 0.0)."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    fake_result = {"answer": "no answer", "sources": [], "confidence": None}

    fake_graph = _graph_streaming(fake_result)

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=fake_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        result = await uc.execute(
            question="something",
            collection_ids=("proj-1",),
            org_id="org-1",
        )

    assert result["confidence"] is None


@pytest.mark.asyncio
async def test_execute_builds_rag_state_with_correct_fields():
    """The initial state MUST have question/retrieval_question/history/collection_ids/org_id/top_k."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    captured_state: dict = {}
    fake_graph = _graph_streaming(
        {"answer": "x", "sources": [], "confidence": 0.5}, capture=captured_state
    )

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=fake_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        await uc.execute(
            question="my question",
            collection_ids=("p-123",),
            org_id="o-456",
            top_k=7,
        )

    assert captured_state["question"] == "my question"
    assert tuple(captured_state["collection_ids"]) == ("p-123",)
    assert "project_id" not in captured_state, (
        "el scope escalar salio de RAGState (PR3). Si vuelve a aparecer, hay DOS "
        "ortografias del scope en el estado y la que nadie filtra es la vieja."
    )
    assert captured_state["org_id"] == "o-456"
    assert captured_state["top_k"] == 7
    # streaming-e-hilo-de-conversacion: the retrieval text starts as the question
    # (only the analyzer of a follow-up rewrites it), and a first question has no history.
    assert captured_state["retrieval_question"] == "my question"
    assert captured_state["history"] == []
    assert captured_state["__stream_mode__"] == ["custom", "values"]


# ---------------------------------------------------------------------------
# execute — usage propagation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_knowledge_use_case_propagates_usage_with_cost():
    """When graph returns usage with tokens, the use case computes cost and total_tokens."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    fake_result = {
        "answer": "resp with usage",
        "sources": [],
        "confidence": 0.9,
        "usage": {
            "model": "us.anthropic.claude-sonnet-4-6",
            "input_tokens": 2000,
            "output_tokens": 500,
        },
    }

    fake_graph = _graph_streaming(fake_result)

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=fake_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        result = await uc.execute(
            question="test usage",
            collection_ids=("proj-1",),
            org_id="org-1",
        )

    assert result["usage"] is not None
    assert result["usage"]["total_tokens"] == 2500
    assert result["usage"]["input_tokens"] == 2000
    assert result["usage"]["output_tokens"] == 500
    assert result["usage"]["model"] == "us.anthropic.claude-sonnet-4-6"
    # 2000 in * 3/1M + 500 out * 15/1M = 0.006 + 0.0075 = 0.0135
    import pytest as _pytest

    assert result["usage"]["cost_usd"] == _pytest.approx(0.0135)


# ---------------------------------------------------------------------------
# Per-node LLM (cost optimization): fast_llm drives query_analyzer + generator
# ---------------------------------------------------------------------------


def test_query_knowledge_use_case_accepts_fast_llm():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    llm = MagicMock()
    fast = MagicMock()
    uc = QueryKnowledgeUseCase(
        embedding=MagicMock(), search=MagicMock(), llm=llm, retrieval=MagicMock(), fast_llm=fast
    )
    assert uc._fast_llm is fast


def test_query_knowledge_use_case_fast_llm_defaults_to_llm():
    """When no fast_llm is given, the primary llm is used for every node (no split)."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    llm = MagicMock()
    uc = QueryKnowledgeUseCase(
        embedding=MagicMock(), search=MagicMock(), llm=llm, retrieval=MagicMock()
    )
    assert uc._fast_llm is llm


@pytest.mark.asyncio
async def test_query_knowledge_passes_fast_llm_to_analyzer_and_generator():
    """execute() must wire query_analyzer_llm + generator_llm = fast_llm; llm stays primary."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    llm = MagicMock()
    fast = MagicMock()
    captured: dict = {}

    def _fake_build_graph(**kwargs):
        captured.update(kwargs)
        return _graph_streaming({"answer": "x", "sources": [], "confidence": 0.5})

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        side_effect=_fake_build_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=llm,
            retrieval=MagicMock(),
            fast_llm=fast,
        )
        await uc.execute(question="q", collection_ids=("p",), org_id="o")

    assert captured["llm"] is llm
    assert captured["query_analyzer_llm"] is fast
    assert captured["generator_llm"] is fast


@pytest.mark.asyncio
async def test_query_knowledge_usage_cost_uses_haiku_rates():
    """End-to-end badge: a Haiku model id in usage → cost computed at Haiku rates (1/5),
    NOT the Sonnet default — this is the whole point of moving the generator to Haiku."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    fake_result = {
        "answer": "resp",
        "sources": [],
        "confidence": 0.9,
        "usage": {
            "model": "us.anthropic.claude-haiku-4-5",
            "input_tokens": 100,
            "output_tokens": 50,
        },
    }
    fake_graph = _graph_streaming(fake_result)

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=fake_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
        )
        result = await uc.execute(question="q", collection_ids=("p",), org_id="o")

    assert result["usage"]["model"] == "us.anthropic.claude-haiku-4-5"
    assert result["usage"]["total_tokens"] == 150
    # 100 in * 1/1M + 50 out * 5/1M = 0.0001 + 0.00025 = 0.00035 (Haiku rates, not Sonnet)
    import pytest as _pytest

    assert result["usage"]["cost_usd"] == _pytest.approx(0.00035)


# ---------------------------------------------------------------------------
# Aggregate guard wiring — optional source_format port + flag (tabular-aggregation-guard D6)
# ---------------------------------------------------------------------------


def test_query_knowledge_use_case_accepts_source_format_reader():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    reader = MagicMock()
    uc = QueryKnowledgeUseCase(
        embedding=MagicMock(),
        search=MagicMock(),
        llm=MagicMock(),
        retrieval=MagicMock(),
        source_format_reader=reader,
    )
    assert uc._source_format_reader is reader


def test_query_knowledge_use_case_source_format_reader_defaults_to_none():
    """Defaulted like fast_llm — construction must not require it (backward compat)."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    uc = QueryKnowledgeUseCase(
        embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
    )
    assert uc._source_format_reader is None


def test_query_knowledge_use_case_aggregate_guard_enabled_defaults_to_true():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    uc = QueryKnowledgeUseCase(
        embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
    )
    assert uc._aggregate_guard_enabled is True


def test_query_knowledge_use_case_accepts_aggregate_guard_enabled_false():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    uc = QueryKnowledgeUseCase(
        embedding=MagicMock(),
        search=MagicMock(),
        llm=MagicMock(),
        retrieval=MagicMock(),
        aggregate_guard_enabled=False,
    )
    assert uc._aggregate_guard_enabled is False


@pytest.mark.asyncio
async def test_execute_passes_source_format_reader_and_flag_to_build_graph():
    """execute() must wire source_format_reader + aggregate_guard_enabled into build_graph."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    reader = MagicMock()
    captured: dict = {}

    def _fake_build_graph(**kwargs):
        captured.update(kwargs)
        return _graph_streaming({"answer": "x", "sources": [], "confidence": 0.5})

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        side_effect=_fake_build_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
            source_format_reader=reader,
            aggregate_guard_enabled=False,
        )
        await uc.execute(question="q", collection_ids=("p",), org_id="o")

    assert captured["source_format_reader"] is reader
    assert captured["aggregate_guard_enabled"] is False


# ---------------------------------------------------------------------------
# query-latency-baseline: the question's vector is graph-internal state
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_use_case_result_never_carries_the_query_embedding():
    """``query_embedding`` lives in the graph state only: it MUST NOT leave the use case.

    Runs the REAL graph (no ``build_graph`` patch) with fake ports, so the embedder
    node really writes the vector into the state. A use case that returned the graph
    result wholesale would put 1024 floats into every ``/query`` response.
    """
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase
    from mobeats_kb.domain.value_objects.embedding import Embedding
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.ports.retrieval_port import RetrievedChunk

    marker = 0.123456
    vector = Embedding(values=(marker,) * 16)
    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=vector)
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(
        return_value=[
            RetrievedChunk(chunk_id="c1", text="t", source_url="s3://b/d", chunk_index=0, score=0.9)
        ]
    )
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])
    llm = AsyncMock()
    llm.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text="answer"))

    uc = QueryKnowledgeUseCase(embedding=embedding, search=search, llm=llm, retrieval=retrieval)
    result = await uc.execute(question="q", collection_ids=("p",), org_id="o", top_k=5)

    embedding.embed.assert_awaited_once()  # the vector WAS computed inside the graph
    assert result["answer"] == "answer"
    assert "query_embedding" not in result
    assert str(round(marker, 4)) not in repr(result)


# ---------------------------------------------------------------------------
# streaming-e-hilo-de-conversacion: stream() -- the turn's event stream
# (query-answering §el-use-case-expone-un-stream-de-eventos-del-turno)
# ---------------------------------------------------------------------------

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _real_graph_ports(
    *,
    intent: str = "query",
    fragments: Sequence[str] = ("Do, Mi ", "y Sol."),
    error: BaseException | None = None,
    source_id: str = "",
) -> dict[str, Any]:
    """Deterministic fake ports for the REAL graph (no build_graph patch)."""
    from mobeats_kb.domain.value_objects.embedding import Embedding
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.ports.retrieval_port import RetrievedChunk

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=Embedding(values=(0.1,) * 8))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(
        return_value=[
            RetrievedChunk(
                chunk_id="c1",
                text="Do mayor: Do, Mi, Sol",
                source_url="/docs/acordes",
                chunk_index=3,
                score=0.9,
                source_id=source_id,
            )
        ]
    )
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])
    llm = AsyncMock()
    llm.generate_tool = AsyncMock(return_value={"intent": intent, "filters": {}})
    llm.stream_with_usage = scripted_stream(
        LLMResult(text="".join(fragments), model="m-1", input_tokens=40, output_tokens=6),
        deltas=list(fragments),
        error=error,
    )
    return {"embedding": embedding, "search": search, "llm": llm, "retrieval": retrieval}


async def _collect(uc: Any, **kwargs: Any) -> list[Any]:
    return [
        event
        async for event in uc.stream(
            question="¿qué notas tiene Do mayor?", collection_ids=("p",), org_id="o", **kwargs
        )
    ]


@pytest.mark.asyncio
async def test_use_case_stream_yields_sources_then_deltas_then_completed():
    """Generator path: Sources, Delta, Delta, Completed; the deltas ARE the final answer."""
    from mobeats_kb.application.use_cases.query_knowledge import (
        Completed,
        Delta,
        QueryKnowledgeUseCase,
        Sources,
    )

    uc = QueryKnowledgeUseCase(**_real_graph_ports())
    events = await _collect(uc)

    assert [type(e) for e in events] == [Sources, Delta, Delta, Completed]
    final = events[-1].state
    assert "".join(e.text for e in events if isinstance(e, Delta)) == final["answer"]
    assert events[0].sources == final["sources"]
    assert final["sources"] == [
        {"source_url": "/docs/acordes", "chunk_index": 3, "text": "Do mayor: Do, Mi, Sol"}
    ]
    assert final["usage"]["input_tokens"] == 40  # the shaped result, as execute returns it


@pytest.mark.asyncio
async def test_use_case_stream_aggregate_decline_yields_only_completed():
    """An aggregate over a tabular source never reaches the LLM: only Completed."""
    from mobeats_kb.application.use_cases.query_knowledge import Completed, QueryKnowledgeUseCase

    reader = AsyncMock()
    reader.get_content_types = AsyncMock(return_value={"src-xlsx-1": _XLSX_MIME})
    ports = _real_graph_ports(intent="aggregate", source_id="src-xlsx-1")
    uc = QueryKnowledgeUseCase(**ports, source_format_reader=reader)

    events = await _collect(uc)

    assert [type(e) for e in events] == [Completed]
    assert events[0].state["sources"] == []
    assert events[0].state["confidence"] is None
    ports["llm"].stream_with_usage.assert_not_called()


@pytest.mark.asyncio
async def test_execute_and_stream_yield_the_same_final_state():
    """Same deterministic ports: execute() returns exactly the state stream() completes with."""
    from mobeats_kb.application.use_cases.query_knowledge import Completed, QueryKnowledgeUseCase

    executed = await QueryKnowledgeUseCase(**_real_graph_ports()).execute(
        question="¿qué notas tiene Do mayor?", collection_ids=("p",), org_id="o"
    )
    events = await _collect(QueryKnowledgeUseCase(**_real_graph_ports()))
    completed = events[-1]

    assert isinstance(completed, Completed)
    assert completed.state == executed
    for key in ("answer", "sources", "confidence", "usage"):
        assert completed.state[key] == executed[key], key
    assert executed["answer"] == "Do, Mi y Sol."


@pytest.mark.asyncio
async def test_use_case_stream_propagates_a_pipeline_exception_with_its_class():
    """A provider failure mid-answer propagates as itself, after the events already produced."""
    from mobeats_kb.application.use_cases.query_knowledge import (
        Delta,
        QueryKnowledgeUseCase,
        Sources,
    )
    from mobeats_kb.ports.llm_port import LLMUnavailableError

    uc = QueryKnowledgeUseCase(
        **_real_graph_ports(fragments=("Do, Mi ",), error=LLMUnavailableError("overloaded"))
    )
    received: list[Any] = []

    with pytest.raises(LLMUnavailableError):
        async for event in uc.stream(question="q", collection_ids=("p",), org_id="o"):
            received.append(event)

    assert [type(e) for e in received] == [Sources, Delta]


@pytest.mark.asyncio
async def test_use_case_stream_passes_the_history_and_selects_the_followup_topology():
    """With history, the graph is built for a follow-up and the turns reach the initial state."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    built: dict[str, Any] = {}
    state: dict[str, Any] = {}

    def _fake_build_graph(**kwargs: Any) -> MagicMock:
        built.update(kwargs)
        return _graph_streaming({"answer": "x", "sources": [], "confidence": 0.5}, capture=state)

    history = [{"question": "¿cómo doy de alta?", "answer": "En tres pasos."}]
    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        side_effect=_fake_build_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
        )
        _ = [
            e
            async for e in uc.stream(
                question="¿y el segundo?", collection_ids=("p",), org_id="o", history=history
            )
        ]

    assert built["followup"] is True
    assert state["history"] == history
    assert state["retrieval_question"] == "¿y el segundo?"


@pytest.mark.asyncio
async def test_a_first_question_builds_the_parallel_topology():
    """Triangulation: no history -> followup=False (the analyzer runs beside retrieval)."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    built: dict[str, Any] = {}

    def _fake_build_graph(**kwargs: Any) -> MagicMock:
        built.update(kwargs)
        return _graph_streaming({"answer": "x", "sources": [], "confidence": 0.5})

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        side_effect=_fake_build_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
        )
        await uc.execute(question="q", collection_ids=("p",), org_id="o")

    assert built["followup"] is False


# ---------------------------------------------------------------------------
# evaluacion-de-respuestas: retrieval_question is a server-only result key
# (query-answering §el-resultado-del-use-case-expone-retrieval-question-solo-del-lado-del-servidor)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_use_case_result_carries_the_retrieval_question():
    """The Completed state carries the analyzer's rewrite, else the question as typed.

    REAL graph with fake ports: on a follow-up the analyzer's tool call returns a
    ``standalone_question``, which the graph writes into ``retrieval_question``. A
    first question (no history) is never rewritten, so the key echoes it.
    """
    from mobeats_kb.application.use_cases.query_knowledge import Completed, QueryKnowledgeUseCase

    ports = _real_graph_ports()
    ports["llm"].generate_tool = AsyncMock(
        return_value={
            "intent": "query",
            "filters": {},
            "standalone_question": "segundo paso del alta",
        }
    )
    history = [
        {"question": "¿cómo doy de alta?", "answer": "En tres pasos.", "source_collection_ids": ()}
    ]
    followup = [
        e
        async for e in QueryKnowledgeUseCase(**ports).stream(
            question="¿y el segundo?", collection_ids=("p",), org_id="o", history=history
        )
    ]
    first = [
        e
        async for e in QueryKnowledgeUseCase(**_real_graph_ports()).stream(
            question="q", collection_ids=("p",), org_id="o"
        )
    ]

    assert isinstance(followup[-1], Completed)
    assert followup[-1].state["retrieval_question"] == "segundo paso del alta"
    assert isinstance(first[-1], Completed)
    assert first[-1].state["retrieval_question"] == "q"


# ---------------------------------------------------------------------------
# inventario-documentos-por-cliente: the client_inventory path (design D13)
# ---------------------------------------------------------------------------


class _InventoryReader:
    def __init__(self) -> None:
        self.calls: list[tuple[tuple[str, ...], str | None]] = []

    async def read(self, collection_ids: Any, client_mention: str | None) -> Any:
        from mobeats_kb.ports.client_inventory_port import (
            InventoryClient,
            InventoryDocument,
            InventoryResult,
        )

        self.calls.append((tuple(collection_ids), client_mention))
        doc = InventoryDocument(source_id="s-1", name="BRD.pdf", collection_id="p")
        return InventoryResult(
            clients=(InventoryClient(client_id="k", canonical_name="Ripio", documents=(doc,)),),
            catalog_incomplete=False,
        )


@pytest.mark.asyncio
async def test_use_case_stream_client_inventory_yields_only_completed():
    """An inventory never reaches the generator: only Completed, and no LLM write."""
    from mobeats_kb.application.use_cases.query_knowledge import Completed, QueryKnowledgeUseCase

    reader = _InventoryReader()
    ports = _real_graph_ports(intent="inventory")
    uc = QueryKnowledgeUseCase(**ports, client_inventory_reader=reader, inventory_enabled=True)

    events = await _collect(uc)

    assert [type(e) for e in events] == [Completed]
    state = events[0].state
    assert state["sources"] == []
    assert state["confidence"] is None
    assert state["usage"] is None
    assert state["source_collection_ids"] == ("p",)
    assert "[BRD.pdf](#kb-source/s-1)" in state["answer"]
    ports["llm"].stream_with_usage.assert_not_called()
    assert reader.calls == [(("p",), None)]


@pytest.mark.asyncio
async def test_execute_returns_the_inventory_shape():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    final = {
        "answer": "inventory answer",
        "sources": [],
        "confidence": None,
        "source_collection_ids": ("c-1",),
    }
    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=_graph_streaming(final),
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
        )
        result = await uc.execute(question="q", collection_ids=("c-1",), org_id="o")

    assert result["answer"] == "inventory answer"
    assert result["sources"] == []
    assert result["confidence"] is None
    assert result["usage"] is None
    assert result["source_collection_ids"] == ("c-1",)


@pytest.mark.asyncio
async def test_execute_passes_the_inventory_reader_and_flag_to_build_graph():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    reader = MagicMock()
    captured: dict = {}

    def _fake_build_graph(**kwargs):
        captured.update(kwargs)
        return _graph_streaming({"answer": "x", "sources": [], "confidence": 0.5})

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        side_effect=_fake_build_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
            client_inventory_reader=reader,
            inventory_enabled=True,
        )
        await uc.execute(question="q", collection_ids=("p",), org_id="o")
        default = QueryKnowledgeUseCase(
            embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
        )
        first = dict(captured)
        await default.execute(question="q", collection_ids=("p",), org_id="o")

    assert first["client_inventory_reader"] is reader
    assert first["inventory_enabled"] is True
    # A caller that knows nothing about the inventory keeps today's behavior.
    assert captured["client_inventory_reader"] is None
    assert captured["inventory_enabled"] is False


@pytest.mark.asyncio
async def test_inventory_state_never_leaks_the_client_mention_into_the_result():
    """The result is an explicit whitelist: ``client_mention`` stays graph-internal."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    final = {
        "answer": "a",
        "sources": [],
        "confidence": None,
        "client_mention": "Ripio",
        "source_collection_ids": (),
    }
    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=_graph_streaming(final),
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
        )
        result = await uc.execute(question="q", collection_ids=("p",), org_id="o")

    assert "client_mention" not in result
    assert "Ripio" not in repr(result)
