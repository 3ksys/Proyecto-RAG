"""Unit tests for LLMPort — value object LLMResult and default generate_with_usage.

Tests verify:
  (a) LLMResult(text="x") has model/input_tokens/output_tokens defaulting to None.
  (b) A minimal concrete subclass: generate_with_usage() delegates to generate()
      and wraps the result in LLMResult with tokens=None.
  (c) The default stream_with_usage() emits ONE delta and then the LLMResult, and
      no class of the port surface keeps the retired stream().
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.infrastructure.adapters.llm.bedrock_adapter import BedrockAdapter
from mobeats_kb.infrastructure.adapters.llm.claude_adapter import ClaudeAdapter
from mobeats_kb.infrastructure.adapters.llm.ollama_llm_adapter import OllamaLLMAdapter
from mobeats_kb.infrastructure.adapters.llm.vertex_gemini_adapter import VertexGeminiAdapter
from mobeats_kb.ports.llm_port import LLMDelta, LLMPort, LLMResult

# ---------------------------------------------------------------------------
# Minimal concrete subclass (only implements the abstract methods)
# ---------------------------------------------------------------------------


class _MinimalLLM(LLMPort):
    """Minimal LLMPort implementation for testing the default generate_with_usage."""

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        return "hola"

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        raise NotImplementedError  # pragma: no cover


# ===========================================================================
# Requirement: llm-result-value-object-defaults
# ===========================================================================


def test_llm_result_text_only_has_none_fields():
    """LLMResult(text='x') has model/input_tokens/output_tokens defaulting to None."""
    result = LLMResult(text="x")
    assert result.text == "x"
    assert result.model is None
    assert result.input_tokens is None
    assert result.output_tokens is None


def test_llm_result_is_immutable():
    """LLMResult is frozen=True — assignment must raise."""
    result = LLMResult(text="x")
    with pytest.raises((AttributeError, TypeError)):
        result.text = "y"  # type: ignore[misc]


def test_llm_result_with_all_fields():
    """LLMResult with all fields stores them correctly."""
    result = LLMResult(
        text="respuesta",
        model="us.anthropic.claude-sonnet-4-6",
        input_tokens=100,
        output_tokens=50,
    )
    assert result.text == "respuesta"
    assert result.model == "us.anthropic.claude-sonnet-4-6"
    assert result.input_tokens == 100
    assert result.output_tokens == 50


# ===========================================================================
# Requirement: generate-with-usage-default-delegates-to-generate
# ===========================================================================


@pytest.mark.asyncio
async def test_generate_with_usage_default_returns_llm_result_with_text():
    """Default generate_with_usage delegates to generate() and wraps in LLMResult."""
    llm = _MinimalLLM()
    result = await llm.generate_with_usage(
        system="s",
        messages=[{"role": "user", "content": "q"}],
    )
    assert isinstance(result, LLMResult)
    assert result.text == "hola"


@pytest.mark.asyncio
async def test_generate_with_usage_default_has_none_tokens():
    """Default generate_with_usage returns LLMResult with input/output tokens = None."""
    llm = _MinimalLLM()
    result = await llm.generate_with_usage(
        system="s",
        messages=[{"role": "user", "content": "q"}],
    )
    assert result.input_tokens is None
    assert result.output_tokens is None
    assert result.model is None


# ===========================================================================
# Requirement: stream-with-usage-entrega-texto-incremental-y-usage-al-final
# ===========================================================================


class _UsageLLM(_MinimalLLM):
    """Only generate_with_usage is implemented: the stream default must use it."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def generate_with_usage(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> LLMResult:
        self.calls.append(
            {
                "system": system,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
        )
        return LLMResult(text="hola", model="m-1", input_tokens=12, output_tokens=3)


@pytest.mark.asyncio
async def test_default_stream_with_usage_emits_a_single_delta_then_the_result():
    """The port default is generate_with_usage emitted as ONE delta, then the result."""
    llm = _UsageLLM()
    items = [
        item
        async for item in llm.stream_with_usage(
            system="s", messages=[{"role": "user", "content": "q"}], temperature=0.4
        )
    ]
    assert items == [
        LLMDelta(text="hola"),
        LLMResult(text="hola", model="m-1", input_tokens=12, output_tokens=3),
    ]
    # Same arguments reach generate_with_usage; an omitted max_tokens keeps its default.
    assert llm.calls == [
        {
            "system": "s",
            "messages": [{"role": "user", "content": "q"}],
            "max_tokens": 2048,
            "temperature": 0.4,
        }
    ]


@pytest.mark.asyncio
async def test_default_stream_with_usage_forwards_an_explicit_max_tokens():
    """Triangulation: an explicit max_tokens is forwarded, not replaced by the default."""
    llm = _UsageLLM()
    items = [item async for item in llm.stream_with_usage(system="s", messages=[], max_tokens=77)]
    assert llm.calls[0]["max_tokens"] == 77
    assert isinstance(items[-1], LLMResult)


@pytest.mark.parametrize(
    "cls",
    [LLMPort, BedrockAdapter, ClaudeAdapter, OllamaLLMAdapter, VertexGeminiAdapter],
    ids=lambda c: c.__name__,
)
def test_llm_port_and_adapters_retire_stream_and_expose_stream_with_usage(cls: type) -> None:
    """stream() had no caller and no usage: it is gone from the port and all 4 adapters."""
    assert not hasattr(cls, "stream"), f"{cls.__name__} still defines stream()"
    assert callable(getattr(cls, "stream_with_usage", None))
