"""Tests for rag/graph.py — route functions and build_graph factory.

TDD cycle (F5):
  RED  — these tests fail because graph.py does not exist yet.
  GREEN — create src/mobeats_kb/rag/graph.py.

No Docker. All ports are faked via AsyncMock / simple callables.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD
from tests.support.llm_stream import scripted_stream

# ---------------------------------------------------------------------------
# Route function tests
# ---------------------------------------------------------------------------


def test_route_by_intent_is_gone():
    """With the analyzer and the embedder joined before the retriever, the edge into
    the retriever is unconditional: a route function that always answered
    "retriever" decided nothing (rag-graph §route-functions-son-puras-y-deterministas)."""
    import mobeats_kb.rag.graph as graph_module

    assert not hasattr(graph_module, "route_by_intent")


def test_route_after_rerank_query_goes_to_generator():
    from mobeats_kb.rag.graph import route_after_rerank

    state = {"intent": "query", "reranked_chunks": []}
    assert route_after_rerank(state) == "generator"


def test_route_after_rerank_validate_goes_to_validator():
    from mobeats_kb.rag.graph import route_after_rerank

    state = {"intent": "validate", "reranked_chunks": []}
    assert route_after_rerank(state) == "validator"


def test_route_after_rerank_unknown_intent_raises_value_error():
    from mobeats_kb.rag.graph import route_after_rerank

    state = {"intent": "unknown_intent"}
    with pytest.raises(ValueError, match="unknown_intent"):
        route_after_rerank(state)


def test_route_after_rerank_aggregate_goes_to_aggregate_guard():
    """intent='aggregate' ALWAYS routes to the guard node — tabularity is unknown
    at this point (design D2: only knowable AFTER a DB lookup, which a pure route
    function cannot perform); the guard node decides decline/proceed downstream."""
    from mobeats_kb.rag.graph import route_after_rerank

    state = {"intent": "aggregate", "reranked_chunks": []}
    assert route_after_rerank(state) == "aggregate_guard"


def test_route_after_guard_decline_goes_to_aggregate_decline():
    from mobeats_kb.rag.graph import route_after_guard

    state = {"guard_decision": "decline"}
    assert route_after_guard(state) == "aggregate_decline"


def test_route_after_guard_proceed_goes_to_generator():
    from mobeats_kb.rag.graph import route_after_guard

    state = {"guard_decision": "proceed"}
    assert route_after_guard(state) == "generator"


def test_route_after_guard_unknown_decision_raises_value_error():
    from mobeats_kb.rag.graph import route_after_guard

    state = {"guard_decision": "something_else"}
    with pytest.raises(ValueError, match="something_else"):
        route_after_guard(state)


# ---------------------------------------------------------------------------
# build_graph factory tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("followup", [False, True])
def test_build_graph_returns_compiled_graph(followup):
    from mobeats_kb.rag.graph import build_graph

    llm = AsyncMock()
    embedding = AsyncMock()
    search = AsyncMock()
    retrieval = AsyncMock()

    graph = build_graph(
        llm=llm, embedding=embedding, search=search, retrieval=retrieval, followup=followup
    )
    # compiled LangGraph graphs expose .ainvoke
    assert hasattr(graph, "ainvoke")
    assert set(graph.nodes) - {"__start__"} == {
        "query_analyzer",
        "semantic_retrieval",
        "lexical_retrieval",
        "reranker",
        "generator",
        "validator",
        "aggregate_guard",
        "aggregate_decline",
        "client_inventory",
    }


@pytest.mark.asyncio
async def test_build_graph_ainvoke_query_path_returns_answer():
    """Full happy path: intent=query -> retriever -> reranker -> generator.

    Fake ports:
    - llm.generate_tool returns {"intent": "query"} (query_analyzer call)
    - retrieval.semantic_search returns a list[RetrievedChunk]
    - search.lexical_search returns []  (no lexical hits — simpler)
    - llm.generate returns "answer text" (generator call)

    Expected result has 'answer' str, 'sources' list, intent=="query".
    """
    from mobeats_kb.rag.graph import build_graph

    chunk = RetrievedChunk(
        chunk_id="c1",
        text="chunk text",
        source_url="s3://bucket/doc.pdf",
        chunk_index=0,
        score=0.9,
    )

    from mobeats_kb.ports.llm_port import LLMResult

    llm = AsyncMock()
    # generate_tool is called by query_analyzer; branch by tool name
    llm.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    llm.generate = AsyncMock(return_value="answer text")
    # The generator node consumes stream_with_usage (streaming-e-hilo-de-conversacion).
    llm.stream_with_usage = scripted_stream(LLMResult(text="answer text"))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))

    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[chunk])

    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(llm=llm, embedding=embedding, search=search, retrieval=retrieval)
    result = await graph.ainvoke(
        {
            "question": "what is X?",
            "collection_ids": ("proj-1",),
            "org_id": "org-1",
            "top_k": 5,
        }
    )

    assert isinstance(result.get("answer"), str)
    assert result["answer"] == "answer text"
    assert isinstance(result.get("sources"), list)
    assert result.get("intent") == "query"


@pytest.mark.asyncio
async def test_build_graph_ainvoke_validate_path_returns_is_valid():
    """Validate path: intent=validate -> retriever -> reranker -> validator.

    llm.generate_tool is called TWICE:
    1. By query_analyzer: tools[0]["name"] == "analyze_query"  -> {"intent": "validate"}
    2. By validator:      tools[0]["name"] == "validate"       -> {"is_valid": True, "issues": []}

    Use a side_effect that branches on the tool name in kwargs.
    """
    from mobeats_kb.rag.graph import build_graph

    def _tool_side_effect(*args, **kwargs):
        tools = kwargs.get("tools", [])
        tool_name = tools[0]["name"] if tools else ""
        if tool_name == "analyze_query":
            return {"intent": "validate", "filters": {}}
        if tool_name == "validate":
            return {"is_valid": True, "issues": [], "suggestions": []}
        return {}

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(side_effect=_tool_side_effect)
    llm.generate = AsyncMock(return_value="should not be called on validate path")

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))

    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[])

    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(llm=llm, embedding=embedding, search=search, retrieval=retrieval)
    result = await graph.ainvoke(
        {
            "question": "validate this",
            "test_case": {"title": "TC-1", "steps": []},
            "collection_ids": ("proj-1",),
            "org_id": "org-1",
            "top_k": 5,
        }
    )

    assert isinstance(result.get("is_valid"), bool)
    assert result["is_valid"] is True
    assert isinstance(result.get("issues"), list)


# ---------------------------------------------------------------------------
# Per-node LLM routing (cost optimization: generator + query_analyzer on a
# cheaper "fast" model; validator stays on the primary/strict model).
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_build_graph_per_node_llm_uses_fast_for_query_analyzer_and_generator():
    """query_analyzer + generator use the fast llm; the primary llm is NOT touched."""
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.rag.graph import build_graph

    chunk = RetrievedChunk(
        chunk_id="c1", text="t", source_url="s3://b/d.pdf", chunk_index=0, score=0.9
    )

    primary = AsyncMock()
    primary.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    primary.stream_with_usage = scripted_stream(LLMResult(text="PRIMARY"))

    fast = AsyncMock()
    fast.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    fast.stream_with_usage = scripted_stream(LLMResult(text="FAST"))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[chunk])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(
        llm=primary,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        query_analyzer_llm=fast,
        generator_llm=fast,
    )
    result = await graph.ainvoke(
        {"question": "q", "collection_ids": ("p",), "org_id": "o", "top_k": 5}
    )

    assert result["answer"] == "FAST"
    fast.stream_with_usage.assert_called()  # generator used the fast llm
    primary.stream_with_usage.assert_not_called()
    fast.generate_tool.assert_awaited()  # analyzer used the fast llm
    primary.generate_tool.assert_not_awaited()


@pytest.mark.asyncio
async def test_build_graph_per_node_llm_keeps_validator_on_primary():
    """query_analyzer uses fast; validator stays on the primary llm (default)."""
    from mobeats_kb.rag.graph import build_graph

    primary = AsyncMock()
    primary.generate_tool = AsyncMock(
        return_value={"is_valid": True, "issues": [], "suggestions": []}
    )

    fast = AsyncMock()
    fast.generate_tool = AsyncMock(return_value={"intent": "validate", "filters": {}})

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(
        llm=primary,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        query_analyzer_llm=fast,  # validator_llm defaults to llm (primary)
    )
    result = await graph.ainvoke(
        {
            "question": "v",
            "test_case": {"title": "TC"},
            "collection_ids": ("p",),
            "org_id": "o",
            "top_k": 5,
        }
    )

    assert result["is_valid"] is True
    assert fast.generate_tool.await_count == 1  # analyzer only
    assert primary.generate_tool.await_count == 1  # validator only
    fast_tools = [c.kwargs["tools"][0]["name"] for c in fast.generate_tool.await_args_list]
    primary_tools = [c.kwargs["tools"][0]["name"] for c in primary.generate_tool.await_args_list]
    assert fast_tools == ["analyze_query"]
    assert primary_tools == ["validate"]


# ---------------------------------------------------------------------------
# Aggregate guard wiring (tabular-aggregation-guard, D2/D3/D6)
# ---------------------------------------------------------------------------


class _FakeSourceFormatReader:
    def __init__(self, content_types: dict[str, str]) -> None:
        self._content_types = content_types

    async def get_content_types(self, source_ids):
        return self._content_types


_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.mark.asyncio
async def test_build_graph_aggregate_over_tabular_source_declines():
    """Full graph: intent=aggregate + tabular source -> the decline response shape."""
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.rag.graph import build_graph

    chunk = RetrievedChunk(
        chunk_id="c1",
        text="Sheet1 | Debe: 100 | Haber: 0",
        source_url="s3://bucket/cta-cte.xlsx",
        chunk_index=0,
        score=0.9,
        source_id="src-xlsx-1",
    )

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(return_value={"intent": "aggregate", "filters": {}})
    # Post-apply-review W6: NO node calls llm.generate() — the generator node calls
    # stream_with_usage() (llm_port.py). Asserting generate.assert_not_called() was
    # vacuous: it would pass unconditionally even if the decline path were rewired
    # straight to the generator, because nothing ever calls that method regardless.
    llm.stream_with_usage = scripted_stream(LLMResult(text="should not be called on decline path"))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[chunk])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    source_format_reader = _FakeSourceFormatReader({"src-xlsx-1": _XLSX_MIME})

    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=source_format_reader,
    )
    result = await graph.ainvoke(
        {"question": "total de débitos", "collection_ids": ("p",), "org_id": "o", "top_k": 5}
    )

    assert result["sources"] == []
    assert result["confidence"] is None
    assert "fila" in result["answer"].lower()
    llm.stream_with_usage.assert_not_called()


@pytest.mark.asyncio
async def test_build_graph_aggregate_over_non_tabular_source_proceeds_to_generator():
    """Full graph: intent=aggregate + NON-tabular source -> generator answers
    (recorded exposure — this change deliberately does not guard non-tabular sources)."""
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.rag.graph import build_graph

    chunk = RetrievedChunk(
        chunk_id="c1",
        text="meeting transcript excerpt",
        source_url="s3://bucket/meeting.txt",
        chunk_index=0,
        score=0.9,
        source_id="src-txt-1",
    )

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(return_value={"intent": "aggregate", "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text="generator answer"))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[chunk])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    source_format_reader = _FakeSourceFormatReader({"src-txt-1": "text/plain"})

    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=source_format_reader,
    )
    result = await graph.ainvoke(
        {"question": "how many meetings in Q3", "collection_ids": ("p",), "org_id": "o", "top_k": 5}
    )

    assert result["answer"] == "generator answer"


@pytest.mark.asyncio
async def test_build_graph_aggregate_guard_disabled_bypasses_guard_entirely():
    """aggregate_guard_enabled=False -> even a tabular source is answered by the
    generator (D6 kill switch — no code change to graph logic needed to disable)."""
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.rag.graph import build_graph

    chunk = RetrievedChunk(
        chunk_id="c1",
        text="Sheet1 | Debe: 100",
        source_url="s3://bucket/cta-cte.xlsx",
        chunk_index=0,
        score=0.9,
        source_id="src-xlsx-1",
    )

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(return_value={"intent": "aggregate", "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text="generator answer"))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[chunk])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    # Even though this reader WOULD decline (tabular), the flag bypasses the guard node.
    source_format_reader = _FakeSourceFormatReader({"src-xlsx-1": _XLSX_MIME})

    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=source_format_reader,
        aggregate_guard_enabled=False,
    )
    result = await graph.ainvoke(
        {"question": "total de débitos", "collection_ids": ("p",), "org_id": "o", "top_k": 5}
    )

    assert result["answer"] == "generator answer"


def test_build_graph_defaults_all_nodes_to_single_llm():
    """Backward-compat: when no per-node llm is given, all nodes share `llm`."""
    from mobeats_kb.rag.graph import build_graph

    llm = AsyncMock()
    graph = build_graph(llm=llm, embedding=AsyncMock(), search=AsyncMock(), retrieval=AsyncMock())
    assert hasattr(graph, "ainvoke")


@pytest.mark.asyncio
async def test_build_graph_generator_usage_reflects_fast_model():
    """Cost-badge chain: the generator on the fast model emits THAT model id into usage.

    Proves result['usage']['model'] is the fast (Haiku) id — the badge cannot show the
    primary/Sonnet id when the generator actually ran on the fast model.
    """
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.rag.graph import build_graph

    chunk = RetrievedChunk(
        chunk_id="c1", text="t", source_url="s3://b/d.pdf", chunk_index=0, score=0.9
    )

    primary = AsyncMock()
    primary.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    primary.stream_with_usage = scripted_stream(
        LLMResult(
            text="SONNET",
            model="us.anthropic.claude-sonnet-4-6",
            input_tokens=999,
            output_tokens=999,
        )
    )

    fast = AsyncMock()
    fast.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    fast.stream_with_usage = scripted_stream(
        LLMResult(
            text="FAST",
            model="us.anthropic.claude-haiku-4-5",
            input_tokens=100,
            output_tokens=50,
        )
    )

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[chunk])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(
        llm=primary,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        query_analyzer_llm=fast,
        generator_llm=fast,
    )
    result = await graph.ainvoke(
        {"question": "q", "collection_ids": ("p",), "org_id": "o", "top_k": 5}
    )

    # The badge id is the generator's ACTUAL model (Haiku), never the primary Sonnet.
    assert result["usage"]["model"] == "us.anthropic.claude-haiku-4-5"
    assert result["usage"]["input_tokens"] == 100
    assert result["usage"]["output_tokens"] == 50


# ---------------------------------------------------------------------------
# Fan-out / fan-in (query-latency-baseline): query_analyzer and embedder run
# concurrently from START (later replaced by the composite retrieval branch).
# ---------------------------------------------------------------------------

_QUERY_STATE = {"question": "q", "collection_ids": ("p",), "org_id": "o", "top_k": 5}


def _answering_llm(generate_tool):
    from mobeats_kb.ports.llm_port import LLMResult

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(side_effect=generate_tool)
    llm.stream_with_usage = scripted_stream(LLMResult(text="answer"))
    return llm


def _ports_with_embed(embed):
    from mobeats_kb.domain.value_objects.embedding import Embedding

    embedding = AsyncMock()
    embedding.embed = AsyncMock(side_effect=embed)
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(
        return_value=[
            RetrievedChunk(chunk_id="c1", text="t", source_url="s3://b/d", chunk_index=0, score=0.9)
        ]
    )
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])
    return embedding, retrieval, search, Embedding(values=(0.1,) * 8)


@pytest.mark.asyncio
async def test_build_graph_runs_query_analyzer_and_embedder_concurrently():
    """Crossed events on a first turn: the embedding only starts once the analyzer has
    started, and the analyzer only finishes once the SEMANTIC SEARCH was called.

    Run in series (either order), one side waits forever and ``wait_for`` raises
    ``TimeoutError``; with the semantic branch concurrent with the analyzer, both
    release each other. Since bm25-terminos-de-busqueda the guarantee covers the
    semantic branch only: the lexical search waits for the analyzer
    (``test_lexical_search_starts_only_after_the_analyzer_finished``).
    """
    import asyncio

    from mobeats_kb.rag.graph import build_graph

    analyzer_started = asyncio.Event()
    semantic_searched = asyncio.Event()

    async def _generate_tool(*_a, **_k):
        analyzer_started.set()
        await semantic_searched.wait()
        return {"intent": "query", "filters": {}}

    vector_holder = []

    async def _embed(_question):
        await analyzer_started.wait()
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)

    async def _semantic(*_a, **_k):
        semantic_searched.set()
        return [
            RetrievedChunk(chunk_id="c1", text="t", source_url="s3://b/d", chunk_index=0, score=0.9)
        ]

    retrieval.semantic_search = AsyncMock(side_effect=_semantic)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    result = await asyncio.wait_for(graph.ainvoke(dict(_QUERY_STATE)), timeout=2)

    assert result["answer"] == "answer"


class _EmbedBranchError(Exception):
    """Test-local embed failure: only its class has to survive the graph."""


@pytest.mark.asyncio
@pytest.mark.parametrize("failing_branch", ["embedder", "query_analyzer"])
async def test_build_graph_propagates_the_failing_branch_error(failing_branch):
    """A failure in either entry branch fails the invocation with THAT exception class."""
    from mobeats_kb.ports.llm_port import LLMUnavailableError
    from mobeats_kb.rag.graph import build_graph

    vector_holder = []

    async def _generate_tool(*_a, **_k):
        if failing_branch == "query_analyzer":
            raise LLMUnavailableError("llm down")
        return {"intent": "query", "filters": {}}

    async def _embed(_question):
        if failing_branch == "embedder":
            raise _EmbedBranchError("embedding down")
        return vector_holder[0]

    expected = _EmbedBranchError if failing_branch == "embedder" else LLMUnavailableError
    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    with pytest.raises(expected):
        await graph.ainvoke(dict(_QUERY_STATE))


# ---------------------------------------------------------------------------
# bm25-terminos-de-busqueda: the lexical leg is its own node and ALWAYS runs after
# the analyzer, because BM25 searches the analyzer's ``lexical_query``. The
# semantic leg keeps overlapping the analyzer on a first turn (test above); the
# reranker runs once, behind a barrier over both legs.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("followup", [False, True], ids=["first-turn", "follow-up"])
async def test_lexical_search_starts_only_after_the_analyzer_finished(followup):
    """The analyzer sleeps before returning, so a lexical leg wired from START (or
    from anything but the analyzer) would be called while it is still in flight."""
    from mobeats_kb.rag.graph import build_graph

    events: list[str] = []
    vector_holder = []

    async def _generate_tool(*_a, **_k):
        events.append("analyzer_start")
        await asyncio.sleep(0.05)
        events.append("analyzer_end")
        return {"intent": "query", "filters": {}}

    async def _embed(_text):
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)

    async def _lexical(*_a, **_k):
        events.append("lexical_start")
        return []

    search.lexical_search = AsyncMock(side_effect=_lexical)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        followup=followup,
    )

    result = await graph.ainvoke(dict(_FOLLOWUP_STATE if followup else _QUERY_STATE))

    assert events == ["analyzer_start", "analyzer_end", "lexical_start"]
    assert result["answer"] == "answer"


@pytest.mark.asyncio
async def test_followup_runs_both_searches_concurrently():
    """On a follow-up both legs wait for the analyzer and then run in the SAME
    superstep: each search blocks on a 2-party barrier, so legs run in series
    deadlock and ``wait_for`` raises ``TimeoutError``."""
    from mobeats_kb.rag.graph import build_graph

    barrier = asyncio.Barrier(2)
    vector_holder = []

    async def _embed(_text):
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)

    async def _semantic(*_a, **_k):
        await barrier.wait()
        return [
            RetrievedChunk(chunk_id="c1", text="t", source_url="s3://b/d", chunk_index=0, score=0.9)
        ]

    async def _lexical(*_a, **_k):
        await barrier.wait()
        return []

    retrieval.semantic_search = AsyncMock(side_effect=_semantic)
    search.lexical_search = AsyncMock(side_effect=_lexical)

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}, "standalone_question": _REWRITE}

    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        followup=True,
    )

    result = await asyncio.wait_for(graph.ainvoke(dict(_FOLLOWUP_STATE)), timeout=2)

    assert result["answer"] == "answer"


@pytest.mark.asyncio
@pytest.mark.parametrize("followup", [False, True], ids=["first-turn", "follow-up"])
async def test_reranker_runs_once_after_both_searches_and_fuses_them(followup):
    """One barrier over the two legs: the reranker sees BOTH hit lists and the
    intent routing (here, the generator) runs exactly once."""
    from mobeats_kb.rag.graph import build_graph

    vector_holder = []

    async def _embed(_text):
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    search.lexical_search = AsyncMock(
        return_value=[{"id": "lx1", "text": "lex", "source_url": "s3://b/l", "chunk_index": 0}]
    )

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}}

    llm = _answering_llm(_generate_tool)
    graph = build_graph(
        llm=llm, embedding=embedding, search=search, retrieval=retrieval, followup=followup
    )

    result = await graph.ainvoke(dict(_FOLLOWUP_STATE if followup else _QUERY_STATE))

    assert {c.chunk_id for c in result["reranked_chunks"]} == {"c1", "lx1"}
    assert len(llm.stream_with_usage.call_args_list) == 1
    assert result["answer"] == "answer"


@pytest.mark.asyncio
@pytest.mark.parametrize("failing_branch", ["semantic_retrieval", "query_analyzer"])
async def test_build_graph_cancels_the_sibling_branch_when_one_fails(failing_branch):
    """One branch fails while the other is blocked forever: the failure propagates
    with its own class, and the blocked sibling is cancelled instead of left running.

    The failing branch raises only after the sibling is in flight, so the
    cancellation cannot be skipped by a sibling that never started.
    """
    import asyncio

    from mobeats_kb.ports.llm_port import LLMUnavailableError
    from mobeats_kb.rag.graph import build_graph

    never = asyncio.Event()
    sibling_started = asyncio.Event()
    cancelled: list[str] = []

    async def _blocked(name: str) -> None:
        sibling_started.set()
        try:
            await never.wait()
        except asyncio.CancelledError:
            cancelled.append(name)
            raise

    async def _generate_tool(*_a, **_k):
        if failing_branch == "query_analyzer":
            await sibling_started.wait()
            raise LLMUnavailableError("llm down")
        await _blocked("query_analyzer")
        return {"intent": "query", "filters": {}}

    vector_holder = []

    async def _embed(_question):
        if failing_branch == "semantic_retrieval":
            await sibling_started.wait()
            raise _EmbedBranchError("embedding down")
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)

    async def _semantic(*_a, **_k):
        await _blocked("semantic_retrieval")
        return []

    retrieval.semantic_search = AsyncMock(side_effect=_semantic)
    expected = _EmbedBranchError if failing_branch == "semantic_retrieval" else LLMUnavailableError
    sibling = "query_analyzer" if failing_branch == "semantic_retrieval" else "semantic_retrieval"
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    with pytest.raises(expected):
        await asyncio.wait_for(graph.ainvoke(dict(_QUERY_STATE)), timeout=2)

    assert cancelled == [sibling]


@pytest.mark.asyncio
async def test_build_graph_retrieval_branch_embeds_searches_and_reranks_once():
    """embed -> both searches -> rerank, each once; the searches get embed's vector."""
    from mobeats_kb.rag.graph import build_graph

    calls: list[str] = []
    vector_holder = []

    async def _embed(_question):
        calls.append("embed")
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    seen_vectors: list[object] = []

    async def _semantic(qvec, *_a, **_k):
        calls.append("semantic")
        seen_vectors.append(qvec)
        return [
            RetrievedChunk(chunk_id="c1", text="t", source_url="s3://b/d", chunk_index=0, score=0.9)
        ]

    async def _lexical(*_a, **_k):
        calls.append("lexical")
        return []

    retrieval.semantic_search = AsyncMock(side_effect=_semantic)
    search.lexical_search = AsyncMock(side_effect=_lexical)

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}}

    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    result = await graph.ainvoke(dict(_QUERY_STATE))

    assert calls[0] == "embed"
    assert sorted(calls) == ["embed", "lexical", "semantic"]
    assert seen_vectors == [vector.values]
    assert result["query_embedding"] == vector.values
    assert [c.chunk_id for c in result["reranked_chunks"]] == ["c1"]
    assert result["confidence"] is not None


@pytest.mark.asyncio
async def test_build_graph_generator_runs_once_after_the_join():
    """The generator is called exactly once, with the reranked chunks in its prompt."""
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.rag.graph import build_graph

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}}

    vector_holder = []

    async def _embed(_question):
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    retrieval.semantic_search = AsyncMock(
        return_value=[
            RetrievedChunk(
                chunk_id="c1",
                text="the reranked chunk text",
                source_url="s3://b/d",
                chunk_index=0,
                score=0.9,
            )
        ]
    )
    llm = _answering_llm(_generate_tool)
    llm.stream_with_usage = scripted_stream(LLMResult(text="answer"))
    graph = build_graph(llm=llm, embedding=embedding, search=search, retrieval=retrieval)

    result = await graph.ainvoke(dict(_QUERY_STATE))
    prompts = [
        call.kwargs["messages"][0]["content"] for call in llm.stream_with_usage.call_args_list
    ]

    assert result["answer"] == "answer"
    assert len(prompts) == 1
    assert "the reranked chunk text" in prompts[0]


# ---------------------------------------------------------------------------
# streaming-e-hilo-de-conversacion: a follow-up with history runs the analyzer
# BEFORE the retrieval (the retrieval consumes its rewrite); a first question keeps
# the two-entry parallel topology and pays no rewrite (rag-graph §build-graph-...,
# §query-analyzer-y-embedder-corren-concurrentes).
# ---------------------------------------------------------------------------

_REWRITE = "¿cuál es el segundo paso del alta?"

_FOLLOWUP_STATE = {
    "question": "¿y el segundo?",
    "retrieval_question": "¿y el segundo?",
    "history": [
        {
            "question": "¿Cómo es el alta?",
            "answer": "Tiene tres pasos.",
            "source_collection_ids": (),
            "cited_sources": (),
        }
    ],
    "collection_ids": ("p",),
    "org_id": "o",
    "top_k": 5,
}


def _entry_and_retrieval_edges(graph) -> set[tuple[str, str]]:
    return {
        (e.source, e.target)
        for e in graph.get_graph().edges
        if e.target in {"query_analyzer", "semantic_retrieval", "lexical_retrieval"}
    }


@pytest.mark.asyncio
async def test_followup_topology_runs_the_analyzer_before_retrieval():
    """``followup=True``: the analyzer's end precedes the embedding's start, and the
    embedding receives the rewritten question."""
    from mobeats_kb.rag.graph import build_graph

    events: list[str] = []
    embedded: list[str] = []
    vector_holder = []

    async def _generate_tool(*_a, **_k):
        events.append("analyzer_start")
        await asyncio.sleep(0.05)
        events.append("analyzer_end")
        return {"intent": "query", "filters": {}, "standalone_question": _REWRITE}

    async def _embed(text):
        events.append("embed_start")
        embedded.append(text)
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        followup=True,
    )

    result = await graph.ainvoke(dict(_FOLLOWUP_STATE))

    assert events == ["analyzer_start", "analyzer_end", "embed_start"]
    assert embedded == [_REWRITE]
    assert result["answer"] == "answer"
    assert _entry_and_retrieval_edges(graph) == {
        ("__start__", "query_analyzer"),
        ("query_analyzer", "semantic_retrieval"),
        ("query_analyzer", "lexical_retrieval"),
    }


@pytest.mark.asyncio
async def test_first_question_keeps_the_parallel_topology_and_no_rewrite():
    """``followup=False`` (the default): two entry nodes from START, the embedding
    starts while the analyzer is still running, and the tool schema carries no
    ``standalone_question``."""
    from mobeats_kb.rag.graph import build_graph

    events: list[str] = []
    vector_holder = []
    schemas: list[dict] = []

    async def _generate_tool(*_a, tools, **_k):
        schemas.append(tools[0]["input_schema"]["properties"])
        events.append("analyzer_start")
        await asyncio.sleep(0.05)
        events.append("analyzer_end")
        return {"intent": "query", "filters": {}}

    async def _embed(_text):
        events.append("embed_start")
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    result = await graph.ainvoke(dict(_QUERY_STATE))

    assert events.index("embed_start") < events.index("analyzer_end")
    assert "standalone_question" not in schemas[0]
    assert "retrieval_question" not in result
    assert _entry_and_retrieval_edges(graph) == {
        ("__start__", "query_analyzer"),
        ("__start__", "semantic_retrieval"),
        ("query_analyzer", "lexical_retrieval"),
    }


@pytest.mark.asyncio
async def test_rewritten_question_survives_the_state_merge_and_feeds_retrieval():
    """The analyzer's ``retrieval_question`` reaches ``embed`` AND ``lexical_search``
    through the graph's state merge (an undeclared key would be dropped silently, the
    ``guard_degraded`` defect); the final ``question`` is still the original."""
    from mobeats_kb.rag.graph import build_graph

    vector_holder = []
    embedded: list[str] = []

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}, "standalone_question": _REWRITE}

    async def _embed(text):
        embedded.append(text)
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        followup=True,
    )

    result = await graph.ainvoke(dict(_FOLLOWUP_STATE))

    assert embedded == [_REWRITE]
    assert search.lexical_search.call_args.args[1] == _REWRITE
    assert result["question"] == "¿y el segundo?"
    assert result["retrieval_question"] == _REWRITE


@pytest.mark.asyncio
async def test_search_terms_reach_lexical_search_on_a_first_turn():
    """Ticket #55910 end to end: on a first turn the analyzer's guarded
    ``search_terms`` reach BM25 through the state merge (an undeclared
    ``lexical_query`` would be dropped silently), while ``embed`` still gets the full
    question and the lexical filters are unchanged."""
    from mobeats_kb.rag.graph import build_graph

    vector_holder = []
    embedded: list[str] = []

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}, "search_terms": "ripio"}

    async def _embed(text):
        embedded.append(text)
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    result = await graph.ainvoke({**_QUERY_STATE, "question": "documentación de ripio"})

    assert embedded == ["documentación de ripio"]
    assert search.lexical_search.call_args.args[1] == "ripio"
    assert search.lexical_search.call_args.kwargs["filters"] == {
        "org_id": "o",
        COLLECTION_FILTER_FIELD: ["p"],
    }
    assert result["lexical_query"] == "ripio"


@pytest.mark.asyncio
async def test_search_terms_reach_lexical_search_on_a_follow_up():
    """On a follow-up the terms are checked against the rewrite and reach BM25;
    ``embed`` gets the whole rewrite."""
    from mobeats_kb.rag.graph import build_graph

    vector_holder = []
    embedded: list[str] = []

    async def _generate_tool(*_a, **_k):
        return {
            "intent": "query",
            "filters": {},
            "standalone_question": _REWRITE,
            "search_terms": "segundo paso alta Ripio",
        }

    async def _embed(text):
        embedded.append(text)
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        followup=True,
    )

    result = await graph.ainvoke(dict(_FOLLOWUP_STATE))

    assert embedded == [_REWRITE]
    assert search.lexical_search.call_args.args[1] == "segundo paso alta"
    assert result["lexical_query"] == "segundo paso alta"


@pytest.mark.asyncio
async def test_astream_and_ainvoke_reach_the_same_final_state():
    """The compiled graph reaches the same final state through ainvoke and through astream.

    The use case consumes ``astream(stream_mode=["custom", "values"])`` (its last
    ``values`` chunk) while ``ainvoke`` was the historical path: they MUST agree.
    """
    from mobeats_kb.ports.llm_port import LLMResult
    from mobeats_kb.rag.graph import build_graph

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}}

    def _graph():
        embedding, retrieval, search, vector = _ports_with_embed(None)
        embedding.embed = AsyncMock(return_value=vector)
        llm = _answering_llm(_generate_tool)
        llm.stream_with_usage = scripted_stream(
            LLMResult(text="a b", model="m", input_tokens=3, output_tokens=2), deltas=["a ", "b"]
        )
        return build_graph(llm=llm, embedding=embedding, search=search, retrieval=retrieval)

    invoked = await _graph().ainvoke(dict(_QUERY_STATE))
    streamed: dict = {}
    custom: list = []
    async for mode, chunk in _graph().astream(dict(_QUERY_STATE), stream_mode=["custom", "values"]):
        if mode == "values":
            streamed = chunk
        else:
            custom.append(chunk)

    assert streamed == invoked
    assert invoked["answer"] == "a b"
    assert [event["type"] for event in custom] == ["sources", "delta", "delta"]


# ---------------------------------------------------------------------------
# client_inventory wiring (inventario-documentos-por-cliente, D1/D3)
# ---------------------------------------------------------------------------


def test_route_after_rerank_inventory_goes_to_client_inventory():
    """Unconditional: the kill switch is applied by the edge MAPPING, never here."""
    from mobeats_kb.rag.graph import route_after_rerank

    assert route_after_rerank({"intent": "inventory"}) == "client_inventory"


class _RecordingInventoryReader:
    def __init__(self) -> None:
        self.calls: list[tuple[tuple[str, ...], str | None]] = []

    async def read(self, collection_ids, client_mention):
        from mobeats_kb.ports.client_inventory_port import InventoryResult

        self.calls.append((tuple(collection_ids), client_mention))
        return InventoryResult(clients=(), catalog_incomplete=False)


def _inventory_graph(*, enabled: bool, reader, tool_result: dict | None = None):
    from mobeats_kb.rag.graph import build_graph

    async def _generate_tool(*_a, **_k):
        return tool_result or {"intent": "inventory", "filters": {}}

    embedding, retrieval, search, vector = _ports_with_embed(None)
    embedding.embed = AsyncMock(return_value=vector)
    llm = _answering_llm(_generate_tool)
    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        client_inventory_reader=reader,
        inventory_enabled=enabled,
    )
    return graph, llm


@pytest.mark.asyncio
async def test_build_graph_inventory_path_resolves_in_client_inventory():
    reader = _RecordingInventoryReader()
    graph, llm = _inventory_graph(enabled=True, reader=reader)

    result = await graph.ainvoke(dict(_QUERY_STATE))

    assert len(reader.calls) == 1
    llm.stream_with_usage.assert_not_called()
    assert result["sources"] == []
    assert result["confidence"] is None
    assert "usage" not in result
    assert result["answer"] == "No hay documentos de clientes en las áreas a las que tenés acceso."


@pytest.mark.asyncio
async def test_build_graph_inventory_disabled_routes_to_the_generator():
    reader = _RecordingInventoryReader()
    graph, llm = _inventory_graph(enabled=False, reader=reader)

    result = await graph.ainvoke(dict(_QUERY_STATE))

    llm.stream_with_usage.assert_called_once()
    assert reader.calls == []
    assert result["answer"] == "answer"


def test_build_graph_rejects_inventory_enabled_without_a_reader():
    from mobeats_kb.rag.graph import build_graph

    with pytest.raises(ValueError, match="client_inventory_reader"):
        build_graph(
            llm=AsyncMock(),
            embedding=AsyncMock(),
            search=AsyncMock(),
            retrieval=AsyncMock(),
            inventory_enabled=True,
        )


def test_build_graph_defaults_keep_inventory_off_and_readerless():
    """A caller that knows nothing about the inventory (validate_test_case, old tests)
    builds a graph that routes an ``inventory`` classification to the generator."""
    from mobeats_kb.rag.graph import build_graph

    graph = build_graph(
        llm=AsyncMock(), embedding=AsyncMock(), search=AsyncMock(), retrieval=AsyncMock()
    )

    assert "client_inventory" in graph.nodes


@pytest.mark.asyncio
async def test_client_mention_survives_the_state_merge_and_reaches_the_inventory_reader():
    """An undeclared ``client_mention`` would be dropped by langgraph and the inventory
    would list every client instead of the asked one, with nothing failing."""
    reader = _RecordingInventoryReader()
    graph, _ = _inventory_graph(
        enabled=True,
        reader=reader,
        tool_result={"intent": "inventory", "filters": {}, "client_mention": "Ripio"},
    )

    result = await graph.ainvoke(
        {**_QUERY_STATE, "question": "¿Qué documentación tenemos del proyecto Ripio?"}
    )

    assert reader.calls == [(("p",), "Ripio")]
    assert result["client_mention"] == "Ripio"


# ---------------------------------------------------------------------------
# rag-graph §confidence: the generator does NOT recompute confidence. Whatever the
# reranker set is what the graph returns. The reranker is replaced by a fake so the
# value is arbitrary (0.75 is not a value the real RRF normalisation would produce
# for these inputs) and only propagation is under test.
# ---------------------------------------------------------------------------


def _fake_reranker(update):
    def _factory():
        async def _reranker(_state):
            return dict(update)

        return _reranker

    return _factory


@pytest.mark.asyncio
async def test_graph_query_path_keeps_the_reranker_confidence_as_float(monkeypatch):
    """spec rag-graph — "grafo en path query incluye confidence float en el state final"."""
    import mobeats_kb.rag.graph as graph_module

    chunk = RetrievedChunk(chunk_id="c1", text="t", source_url="s3://b/d", chunk_index=0, score=0.9)
    monkeypatch.setattr(
        graph_module,
        "make_reranker",
        _fake_reranker({"reranked_chunks": [chunk], "confidence": 0.75}),
    )

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}}

    async def _embed(_question):
        return vector

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    graph = graph_module.build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    result = await graph.ainvoke(dict(_QUERY_STATE))

    assert result["confidence"] == 0.75
    assert type(result["confidence"]) is float
    assert result["answer"] == "answer"


@pytest.mark.asyncio
async def test_graph_query_path_with_no_hits_keeps_zero_confidence(monkeypatch):
    """spec rag-graph — "grafo en path query sin hits retorna confidence=0.0".

    With zero reranked chunks the confidence stays 0.0 and the generator gets the
    question WITHOUT any fragment and cites nothing. That the model then declares
    the lack of context is the grounding prompt's job, and a fake LLM cannot prove
    it: what is pinned here is that nothing in the graph invents context for it.
    """
    import mobeats_kb.rag.graph as graph_module

    monkeypatch.setattr(
        graph_module,
        "make_reranker",
        _fake_reranker({"reranked_chunks": [], "confidence": 0.0}),
    )

    async def _generate_tool(*_a, **_k):
        return {"intent": "query", "filters": {}}

    async def _embed(_question):
        return vector

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    llm = _answering_llm(_generate_tool)
    graph = graph_module.build_graph(
        llm=llm, embedding=embedding, search=search, retrieval=retrieval
    )

    result = await graph.ainvoke(dict(_QUERY_STATE))

    assert result["confidence"] == 0.0
    assert type(result["confidence"]) is float
    assert result["sources"] == []
    assert isinstance(result["answer"], str) and result["answer"]
    messages = llm.stream_with_usage.call_args.kwargs["messages"]
    assert messages[-1]["content"] == _QUERY_STATE["question"]
