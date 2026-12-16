"""Tests for rag/nodes/validator.py — make_validator factory.

TDD cycle (F5):
  RED  — these tests fail because validator.py does not exist yet.
  GREEN — create src/mobeats_kb/rag/nodes/validator.py.

No Docker. LLM port is faked via AsyncMock.
"""

from __future__ import annotations

import inspect
from unittest.mock import AsyncMock

import pytest

from mobeats_kb.ports.llm_port import LLMUnavailableError
from mobeats_kb.ports.retrieval_port import RetrievedChunk

# ---------------------------------------------------------------------------
# make_validator — basic shape
# ---------------------------------------------------------------------------


def test_make_validator_returns_async_callable():
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = AsyncMock()
    embedding = AsyncMock()
    retrieval = AsyncMock()
    search = AsyncMock()

    node = make_validator(llm, embedding, retrieval, search)
    assert callable(node)
    assert inspect.iscoroutinefunction(node)


# ---------------------------------------------------------------------------
# Validator node behaviour
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_validator_node_extracts_is_valid_and_issues():
    """generate_tool -> {"is_valid": True, "issues": [], "suggestions": ["x"]}
    -> partial update has those keys mapped correctly.
    """
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(
        return_value={"is_valid": True, "issues": [], "suggestions": ["x"]}
    )
    embedding = AsyncMock()
    retrieval = AsyncMock()
    search = AsyncMock()

    node = make_validator(llm, embedding, retrieval, search)

    chunk = RetrievedChunk(
        chunk_id="c1",
        text="reference text",
        source_url="s3://b/d.pdf",
        chunk_index=0,
        score=0.8,
    )
    state = {
        "test_case": {"title": "TC-1", "steps": ["step A"]},
        "reranked_chunks": [chunk],
    }

    result = await node(state)

    assert result["is_valid"] is True
    assert result["issues"] == []
    assert result["suggestions"] == ["x"]


@pytest.mark.asyncio
async def test_validator_node_calls_generate_tool_with_validate_schema():
    """The tool spec passed to generate_tool MUST have:
    - name == "validate"
    - properties.is_valid + properties.issues
    - tool_choice forces {"type": "tool", "name": "validate"}
    """
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(
        return_value={"is_valid": False, "issues": ["missing step"], "suggestions": []}
    )
    embedding = AsyncMock()
    retrieval = AsyncMock()
    search = AsyncMock()

    node = make_validator(llm, embedding, retrieval, search)

    state = {
        "test_case": {"title": "TC-2"},
        "reranked_chunks": [],
    }
    await node(state)

    call_kwargs = llm.generate_tool.call_args.kwargs
    tools = call_kwargs["tools"]
    tool_choice = call_kwargs["tool_choice"]

    assert len(tools) >= 1
    validate_tool = next((t for t in tools if t["name"] == "validate"), None)
    assert validate_tool is not None, "Expected a tool named 'validate'"

    props = validate_tool["input_schema"]["properties"]
    assert "is_valid" in props
    assert "issues" in props

    assert tool_choice == {"type": "tool", "name": "validate"}


@pytest.mark.asyncio
async def test_validator_propagates_llm_unavailable_error():
    """LLMUnavailableError from generate_tool MUST propagate (fail-closed)."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(side_effect=LLMUnavailableError("llm down"))
    embedding = AsyncMock()
    retrieval = AsyncMock()
    search = AsyncMock()

    node = make_validator(llm, embedding, retrieval, search)

    state = {
        "test_case": {"title": "TC-3"},
        "reranked_chunks": [],
    }

    with pytest.raises(LLMUnavailableError):
        await node(state)


@pytest.mark.asyncio
async def test_validator_node_suggestions_missing_maps_to_none():
    """When generate_tool omits "suggestions" (it is optional, NOT in `required`),
    the node MUST map it to None via .get — not raise KeyError. Pins the optional-field
    contract so a regression to result["suggestions"] (bracket access) fails RED.
    """
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = AsyncMock()
    # No "suggestions" key — only the required is_valid + issues.
    llm.generate_tool = AsyncMock(return_value={"is_valid": True, "issues": []})
    embedding = AsyncMock()
    retrieval = AsyncMock()
    search = AsyncMock()

    node = make_validator(llm, embedding, retrieval, search)

    state = {"test_case": {"title": "TC-4"}, "reranked_chunks": []}
    result = await node(state)

    assert result["is_valid"] is True
    assert result["issues"] == []
    assert result["suggestions"] is None  # graceful default, no KeyError


@pytest.mark.asyncio
async def test_validator_node_maps_is_valid_false_with_issues():
    """spec rag-graph — "validator retorna is_valid=False con lista de issues".

    generate_tool -> {"is_valid": False, "issues": [a, b]} -> the partial update
    carries is_valid False and BOTH issues, verbatim and in order. The happy-path
    test pins ``is_valid=True``/``issues=[]``, which a node hard-coding the
    "valid" answer would also pass.
    """
    from mobeats_kb.rag.nodes.validator import make_validator

    issues = [
        "El acorde de Re mayor no es Re Fa La sino Re Fa# La",
        "Falta citar la fuente",
    ]
    llm = AsyncMock()
    llm.generate_tool = AsyncMock(return_value={"is_valid": False, "issues": issues})

    node = make_validator(llm, AsyncMock(), AsyncMock(), AsyncMock())

    chunk = RetrievedChunk(
        chunk_id="c1",
        text="Re mayor: Re Fa# La",
        source_url="s3://b/acordes.pdf",
        chunk_index=0,
        score=0.8,
    )
    result = await node({"test_case": {"title": "TC-5"}, "reranked_chunks": [chunk]})

    assert result["is_valid"] is False
    assert result["issues"] == issues


@pytest.mark.asyncio
async def test_validator_node_is_valid_missing_maps_to_none():
    """When generate_tool omits the required "is_valid" (model drift, tool-routing
    fallback), the node MUST degrade to is_valid=None ("could not determine") instead
    of raising a raw KeyError. A regression to result["is_valid"] fails RED.
    """
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = AsyncMock()
    # No "is_valid" key, even though the tool schema marks it as required.
    llm.generate_tool = AsyncMock(return_value={"issues": ["Falta citar la fuente"]})

    node = make_validator(llm, AsyncMock(), AsyncMock(), AsyncMock())

    result = await node({"test_case": {"title": "TC-6"}, "reranked_chunks": []})

    assert result["is_valid"] is None
    assert result["issues"] == ["Falta citar la fuente"]


@pytest.mark.asyncio
async def test_validator_node_issues_missing_maps_to_empty_list():
    """When generate_tool omits the required "issues", the node MUST degrade to
    issues=[] instead of raising a raw KeyError. A regression to result["issues"]
    fails RED.
    """
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = AsyncMock()
    # No "issues" key, even though the tool schema marks it as required.
    llm.generate_tool = AsyncMock(return_value={"is_valid": False})

    node = make_validator(llm, AsyncMock(), AsyncMock(), AsyncMock())

    result = await node({"test_case": {"title": "TC-7"}, "reranked_chunks": []})

    assert result["is_valid"] is False
    assert result["issues"] == []
