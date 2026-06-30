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


def test_route_by_intent_always_goes_to_retriever_query():
    from mobeats_kb.rag.graph import route_by_intent

    state = {"intent": "query", "question": "what is X"}
    assert route_by_intent(state) == "retriever"


def test_route_by_intent_always_goes_to_retriever_validate():
    from mobeats_kb.rag.graph import route_by_intent

    state = {"intent": "validate", "question": "check this"}
    assert route_by_intent(state) == "retriever"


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
            "project_id": "proj-1",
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
            "project_id": "proj-1",
            "org_id": "org-1",
            "top_k": 5,
        }
    )

    assert isinstance(result.get("is_valid"), bool)
    assert result["is_valid"] is True
    assert isinstance(result.get("issues"), list)
