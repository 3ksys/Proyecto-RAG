"""Unit tests for LLMPort — value object LLMResult and default generate_with_usage.

Tests verify:
  (a) LLMResult(text="x") has model/input_tokens/output_tokens defaulting to None.
  (b) A minimal concrete subclass: generate_with_usage() delegates to generate()
      and wraps the result in LLMResult with tokens=None.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest

from mobeats_kb.ports.llm_port import LLMPort, LLMResult


# ---------------------------------------------------------------------------
# Minimal concrete subclass (only implements the 3 abstract methods)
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

    def stream(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
    ) -> AsyncIterator[str]:
        raise NotImplementedError  # pragma: no cover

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
