"""Tests for application/use_cases/query_knowledge.py — QueryKnowledgeUseCase.

TDD cycle (F5):
  RED  — these tests fail because the stub doesn't match the new contract.
  GREEN — replace the stub with a real implementation that uses build_graph.

Patch target: mobeats_kb.application.use_cases.query_knowledge.build_graph
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.support.llm_stream import scripted_stream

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

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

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

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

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
    """The state dict passed to ainvoke MUST have question/collection_ids/org_id/top_k."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    captured_state: dict = {}

    async def _fake_ainvoke(state):
        captured_state.update(state)
        return {"answer": "x", "sources": [], "confidence": 0.5}

    fake_graph = MagicMock()
    fake_graph.ainvoke = _fake_ainvoke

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

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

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
        g = MagicMock()
        g.ainvoke = AsyncMock(return_value={"answer": "x", "sources": [], "confidence": 0.5})
        return g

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
    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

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
        g = MagicMock()
        g.ainvoke = AsyncMock(return_value={"answer": "x", "sources": [], "confidence": 0.5})
        return g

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
