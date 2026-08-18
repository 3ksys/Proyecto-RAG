"""Unit tests for the query_analyzer RAG node — B5 F4 (query_analyzer).

Strict TDD RED cycle: tests written BEFORE the implementation.
Tests verify the make_query_analyzer factory and the returned async node.

Node contract:
  - Calls llm.generate_tool() with a tool named "analyze_query"
  - Returns {"intent": ..., "filters": ...}
  - Propagates LLMUnavailableError / LLMResponseError (fail-closed)
  - Defaults filters to {} when the LLM omits the key
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from mobeats_kb.ports.llm_port import LLMPort, LLMUnavailableError
from mobeats_kb.rag.state import RAGState

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_state(question: str = "¿Qué es un acorde?") -> RAGState:
    return RAGState(question=question)


def _make_llm(return_value: dict | None = None, side_effect: Exception | None = None) -> AsyncMock:
    """Return an AsyncMock that satisfies the LLMPort spec."""
    mock = AsyncMock(spec=LLMPort)
    if side_effect is not None:
        mock.generate_tool.side_effect = side_effect
    else:
        mock.generate_tool.return_value = return_value if return_value is not None else {}
    return mock


# ===========================================================================
# Requirement: make-query-analyzer-returns-async-callable
# ===========================================================================


def test_make_query_analyzer_returns_async_callable():
    """make_query_analyzer returns a coroutine function (async node)."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm(return_value={"intent": "query"})
    node = make_query_analyzer(llm)
    assert asyncio.iscoroutinefunction(node)


# ===========================================================================
# Requirement: query-analyzer-classifies-query-intent
# ===========================================================================


@pytest.mark.asyncio
async def test_query_analyzer_classifies_query_intent():
    """Node returns intent='query' and filters={} when LLM returns both."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm(return_value={"intent": "query", "filters": {}})
    node = make_query_analyzer(llm)

    result = await node(_make_state("¿Qué es un acorde?"))

    assert result["intent"] == "query"
    assert result["filters"] == {}
    llm.generate_tool.assert_called_once()

    # Verify the analyze_query tool CONTRACT (not just that generate_tool was called).
    call_kwargs = llm.generate_tool.call_args.kwargs
    tools = call_kwargs["tools"]
    tool = next((t for t in tools if t["name"] == "analyze_query"), None)
    assert tool is not None, (
        f"Expected a tool named 'analyze_query', got: {[t['name'] for t in tools]}"
    )

    # The intent enum is the contract that constrains the LLM to query|validate, and
    # `required: [intent]` is what makes the node's direct result["intent"] access safe.
    # Untested, these could silently break (lose the enum, drop required) and ship green.
    schema = tool["input_schema"]
    assert schema["properties"]["intent"]["enum"] == ["query", "validate", "aggregate"]
    assert schema["properties"]["filters"]["type"] == "object"
    assert schema["required"] == ["intent"]

    # tool_choice MUST FORCE the analyze_query tool. Without forcing, the model may answer
    # in plain text and the adapter raises LLMResponseError (or result["intent"] KeyErrors).
    # This is the single most important query_analyzer invariant — pin it so a regression
    # that drops/weakens forcing fails RED (adversarial review HIGH finding).
    assert call_kwargs["tool_choice"] == {"type": "tool", "name": "analyze_query"}


# ===========================================================================
# Requirement: query-analyzer-classifies-validate-intent
# ===========================================================================


@pytest.mark.asyncio
async def test_query_analyzer_classifies_validate_intent():
    """Node returns intent='validate' and extracts filters from LLM result."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm(return_value={"intent": "validate", "filters": {"source_type": "spec"}})
    node = make_query_analyzer(llm)

    result = await node(_make_state("Valida la documentación de la API"))

    assert result["intent"] == "validate"
    assert result["filters"] == {"source_type": "spec"}


# ===========================================================================
# Requirement: query-analyzer-propagates-llm-unavailable-error
# ===========================================================================


@pytest.mark.asyncio
async def test_query_analyzer_propagates_llm_unavailable_error():
    """Node lets LLMUnavailableError bubble up (fail-closed — do NOT catch)."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm(side_effect=LLMUnavailableError("rate limit"))
    node = make_query_analyzer(llm)

    with pytest.raises(LLMUnavailableError):
        await node(_make_state())


# ===========================================================================
# Requirement: query-analyzer-defaults-filters-to-empty-dict
# ===========================================================================


@pytest.mark.asyncio
async def test_query_analyzer_defaults_filters_to_empty_dict():
    """When LLM omits 'filters' key, node defaults to {} (not KeyError)."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm(return_value={"intent": "query"})  # no "filters" key
    node = make_query_analyzer(llm)

    result = await node(_make_state())

    assert result["filters"] == {}
    assert result["intent"] == "query"


# ===========================================================================
# Requirement: aggregate-intent-is-a-fourth-classifiable-value
# (spec: aggregate-query-guard)
# ===========================================================================


@pytest.mark.asyncio
async def test_query_analyzer_classifies_aggregate_intent():
    """Node returns intent='aggregate' when the fakeed analyzer seam classifies it so."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm(return_value={"intent": "aggregate", "filters": {}})
    node = make_query_analyzer(llm)

    result = await node(_make_state("¿Cuál es el total de débitos del período?"))

    assert result["intent"] == "aggregate"


@pytest.mark.asyncio
async def test_query_analyzer_classifies_query_for_aggregate_sounding_single_cell_lookup():
    """A question containing an aggregate-sounding word but identifying ONE record is
    classified 'query' when the analyzer seam is faked to do so — this is the analyzer's
    responsibility (the tiebreak lives in the prompt), the node just passes it through.
    """
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm(return_value={"intent": "query", "filters": {}})
    node = make_query_analyzer(llm)

    result = await node(_make_state("¿Cuál es el total en la fila con Registro 45?"))

    assert result["intent"] == "query"


# ===========================================================================
# Post-apply-review W5: the anti-over-refusal TIEBREAK is the ONLY production
# mechanism keeping aggregate-sounding single-record questions out of the
# refusal path. The near-miss suite injects the analyzer's result directly (by
# design — intent detection cannot be tested against a live model), so it
# cannot catch this prompt text being weakened or deleted. Pin the load-bearing
# sentences (not the whole prompt verbatim, so wording polish does not break
# this test — deleting the tiebreak's SUBSTANCE must).
# ===========================================================================


@pytest.mark.asyncio
async def test_query_analyzer_prompt_pins_the_under_refusal_tiebreak():
    """The system prompt sent to the LLM MUST contain the mandatory tiebreak:
    an undecidable aggregate-vs-specific-lookup question classifies as 'query',
    never 'aggregate'. This is the ONLY thing standing between "total" appearing
    in a single-record question and that question being wrongly refused."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm(return_value={"intent": "query", "filters": {}})
    node = make_query_analyzer(llm)

    await node(_make_state("¿Cuál es el total en la fila con Registro 45?"))

    system_prompt = llm.generate_tool.call_args.kwargs["system"]
    assert "tiebreak" in system_prompt.lower(), (
        "The mandatory under-refusal tiebreak sentence appears to have been removed "
        "from the analyzer's system prompt."
    )
    assert (
        "'query', never 'aggregate'" in system_prompt
        or "'query', never 'aggregate'" in system_prompt
    ), (
        "The tiebreak's DIRECTION (undecidable -> 'query', never 'aggregate') must survive "
        "verbatim — this is the exact clause that prevents over-refusal."
    )
    assert "under-refusal" in system_prompt.lower(), (
        "The tiebreak's RATIONALE (under-refusal is the safer failure mode) must survive — "
        "without it, a future edit could silently invert the tiebreak's direction."
    )
