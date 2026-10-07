"""Tests for rag/graph.py — route functions and build_graph factory.

TDD cycle (F5):
  RED  — these tests fail because graph.py does not exist yet.
  GREEN — create src/mobeats_kb/rag/graph.py.

No Docker. All ports are faked via AsyncMock / simple callables.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.ports.retrieval_port import RetrievedChunk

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


def test_build_graph_returns_compiled_graph():
    from mobeats_kb.rag.graph import build_graph

    llm = AsyncMock()
    embedding = AsyncMock()
    search = AsyncMock()
    retrieval = AsyncMock()

    graph = build_graph(llm=llm, embedding=embedding, search=search, retrieval=retrieval)
    # compiled LangGraph graphs expose .ainvoke
    assert hasattr(graph, "ainvoke")
    assert set(graph.nodes) - {"__start__"} == {
        "query_analyzer",
        "embedder",
        "retriever",
        "reranker",
        "generator",
        "validator",
        "aggregate_guard",
        "aggregate_decline",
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
    # generate_with_usage is called by the generator node (B8-usage feature)
    llm.generate_with_usage = AsyncMock(return_value=LLMResult(text="answer text"))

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
    primary.generate_with_usage = AsyncMock(return_value=LLMResult(text="PRIMARY"))

    fast = AsyncMock()
    fast.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    fast.generate_with_usage = AsyncMock(return_value=LLMResult(text="FAST"))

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
    fast.generate_with_usage.assert_awaited()  # generator used the fast llm
    primary.generate_with_usage.assert_not_awaited()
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
    # generate_with_usage() (llm_port.py). Asserting generate.assert_not_called() was
    # vacuous: it would pass unconditionally even if the decline path were rewired
    # straight to the generator, because nothing ever calls that method regardless.
    llm.generate_with_usage = AsyncMock(return_value="should not be called on decline path")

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
    llm.generate_with_usage.assert_not_called()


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
    llm.generate_with_usage = AsyncMock(return_value=LLMResult(text="generator answer"))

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
    llm.generate_with_usage = AsyncMock(return_value=LLMResult(text="generator answer"))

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
    primary.generate_with_usage = AsyncMock(
        return_value=LLMResult(
            text="SONNET",
            model="us.anthropic.claude-sonnet-4-6",
            input_tokens=999,
            output_tokens=999,
        )
    )

    fast = AsyncMock()
    fast.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    fast.generate_with_usage = AsyncMock(
        return_value=LLMResult(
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
# concurrently from START, and the retriever joins on both.
# ---------------------------------------------------------------------------

_QUERY_STATE = {"question": "q", "collection_ids": ("p",), "org_id": "o", "top_k": 5}


def _answering_llm(generate_tool):
    from mobeats_kb.ports.llm_port import LLMResult

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(side_effect=generate_tool)
    llm.generate_with_usage = AsyncMock(return_value=LLMResult(text="answer"))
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
    """Crossed events: each entry node only finishes once the OTHER one has started.

    The analyzer waits for an event only the embedding sets, and the embedding waits
    for one only the analyzer sets. Run in series, the first one waits forever and
    ``wait_for`` raises ``TimeoutError``; run concurrently, both release each other.
    """
    import asyncio

    from mobeats_kb.rag.graph import build_graph

    analyzer_started = asyncio.Event()
    embed_started = asyncio.Event()

    async def _generate_tool(*_a, **_k):
        analyzer_started.set()
        await embed_started.wait()
        return {"intent": "query", "filters": {}}

    vector_holder = []

    async def _embed(_question):
        embed_started.set()
        await analyzer_started.wait()
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    result = await asyncio.wait_for(graph.ainvoke(dict(_QUERY_STATE)), timeout=2)

    assert result["answer"] == "answer"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("analyzer_delay", "embed_delay"),
    [(0.0, 0.05), (0.05, 0.0)],
    ids=["embedding-slower", "analyzer-slower"],
)
async def test_build_graph_retriever_waits_for_both_query_analyzer_and_embedder(
    analyzer_delay, embed_delay
):
    """The retriever runs ONCE, and only after both entry nodes finished — whichever is slower."""
    import asyncio

    from mobeats_kb.rag.graph import build_graph

    order: list[str] = []

    async def _generate_tool(*_a, **_k):
        await asyncio.sleep(analyzer_delay)
        order.append("analyzer_done")
        return {"intent": "query", "filters": {}}

    vector_holder = []

    async def _embed(_question):
        await asyncio.sleep(embed_delay)
        order.append("embed_done")
        return vector_holder[0]

    embedding, retrieval, search, vector = _ports_with_embed(_embed)
    vector_holder.append(vector)

    async def _semantic(*_a, **_k):
        order.append("semantic_search")
        return []

    retrieval.semantic_search = AsyncMock(side_effect=_semantic)
    graph = build_graph(
        llm=_answering_llm(_generate_tool),
        embedding=embedding,
        search=search,
        retrieval=retrieval,
    )

    await graph.ainvoke(dict(_QUERY_STATE))

    assert order.count("semantic_search") == 1
    assert order.index("semantic_search") > order.index("analyzer_done")
    assert order.index("semantic_search") > order.index("embed_done")
    embedding.embed.assert_awaited_once()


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
