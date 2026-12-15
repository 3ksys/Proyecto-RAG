"""ClaudeAdapter — implements LLMPort via the Anthropic Messages API (B5.1).

Confinement rule (import-linter): ``anthropic`` is ONLY imported here,
inside ``infrastructure/adapters/llm/``. No other layer (domain, application,
ports, rag/) may import ``anthropic``.

Features:
- ``generate()``: concatenates ``type="text"`` blocks; ignores ``tool_use``.
  Passes ``system`` as a list of blocks with ``cache_control: {type: ephemeral}``
  (prompt caching — reduces latency/cost on repeated requests with the same
  system prompt, per PRD §6.3 / R3).
- ``generate_tool()``: calls the Messages API with ``tools`` and ``tool_choice``;
  returns the ``.input`` dict of the first ``tool_use`` block.
  Raises ``LLMResponseError`` if no ``tool_use`` block is present.
- ``stream_with_usage()``: native ``messages.stream``; shared with BedrockAdapter
  in ``_anthropic_stream`` (deltas, final usage, mid-stream error mapping).
- Error mapping (fail-explicit, never fail-open):
    ``anthropic.RateLimitError``    → ``LLMUnavailableError``
    ``anthropic.APITimeoutError``   → ``LLMUnavailableError``
    any other ``anthropic.APIError``→ ``LLMResponseError``
"""

from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from typing import Any

import anthropic as _anthropic_errors
from anthropic import AsyncAnthropic
from opentelemetry import trace

from mobeats_kb.infrastructure.adapters.llm import _anthropic_stream
from mobeats_kb.ports.llm_port import (
    LLMDelta,
    LLMPort,
    LLMResponseError,
    LLMResult,
    LLMUnavailableError,
)

_TRACER_NAME = "mobeats_kb.llm.claude"


class ClaudeAdapter(LLMPort):
    """Anthropic Claude adapter for the LLMPort ABC.

    Args:
        api_key: Anthropic API key (from settings.anthropic_api_key.get_secret_value()).
        model: Model name (default: ``"claude-sonnet-4-6"``).
        max_tokens: Default maximum tokens in the response (default: 2048).
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "claude-sonnet-4-6",
        max_tokens: int = 2048,
    ) -> None:
        self._client = AsyncAnthropic(api_key=api_key)
        self._model = model
        self._max_tokens = max_tokens

    def _system_with_cache(self, system: str) -> list[dict[str, Any]]:
        """Wrap system string as an ephemeral-cached block for the Messages API."""
        return [
            {
                "type": "text",
                "text": system,
                "cache_control": {"type": "ephemeral"},
            }
        ]

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> str:
        """Generate a text completion; returns concatenated text blocks."""
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("llm.generate") as span:
            span.set_attribute("llm.model", self._model)
            t0 = time.perf_counter()
            try:
                resp = await self._client.messages.create(
                    model=self._model,
                    # dicts con forma de TextBlockParam / MessageParam del SDK anthropic
                    system=self._system_with_cache(system),  # type: ignore[arg-type]
                    messages=messages,  # type: ignore[arg-type]
                    max_tokens=max_tokens if max_tokens is not None else self._max_tokens,
                    temperature=temperature,
                )
                usage = getattr(resp, "usage", None)
                if usage is not None:
                    span.set_attribute("llm.input_tokens", usage.input_tokens)
                    span.set_attribute("llm.output_tokens", usage.output_tokens)
                    cache_read = getattr(usage, "cache_read_input_tokens", None)
                    if cache_read is not None:
                        span.set_attribute("llm.cache_read_input_tokens", cache_read)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                return "".join(block.text for block in resp.content if block.type == "text")
            except _anthropic_errors.RateLimitError as exc:
                span.record_exception(exc)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                raise LLMUnavailableError(str(exc)) from exc
            except _anthropic_errors.APITimeoutError as exc:
                span.record_exception(exc)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                raise LLMUnavailableError(str(exc)) from exc
            except _anthropic_errors.APIError as exc:
                span.record_exception(exc)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                raise LLMResponseError(str(exc)) from exc

    def stream_with_usage(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> AsyncGenerator[LLMDelta | LLMResult, None]:
        """Stream natively (``messages.stream``): deltas, then the result with the final usage.

        Returns the shared generator itself instead of re-yielding from it: a
        wrapping ``async for`` would NOT close the inner generator when the consumer
        closes the outer one, leaving the SDK stream (and its connection) open.
        """
        return _anthropic_stream.stream_with_usage(
            self._client,
            tracer_name=_TRACER_NAME,
            model=self._model,
            system=self._system_with_cache(system),
            messages=messages,
            max_tokens=max_tokens if max_tokens is not None else self._max_tokens,
            temperature=temperature,
        )

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        """Generate structured output via Anthropic tool use.

        Returns the ``input`` dict of the first ``tool_use`` block.
        Raises ``LLMResponseError`` if the response contains no ``tool_use`` block, or if
        it was truncated at ``max_tokens`` (the SDK then yields an empty ``input``).
        """
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("llm.generate") as span:
            span.set_attribute("llm.model", self._model)
            t0 = time.perf_counter()
            try:
                resp = await self._client.messages.create(
                    model=self._model,
                    # dicts con forma de TextBlockParam / MessageParam / ToolParam del SDK anthropic
                    system=self._system_with_cache(system),  # type: ignore[arg-type]
                    messages=messages,  # type: ignore[arg-type]
                    max_tokens=self._max_tokens,
                    tools=tools,  # type: ignore[arg-type]
                    tool_choice=tool_choice,
                )
                usage = getattr(resp, "usage", None)
                if usage is not None:
                    span.set_attribute("llm.input_tokens", usage.input_tokens)
                    span.set_attribute("llm.output_tokens", usage.output_tokens)
                    cache_read = getattr(usage, "cache_read_input_tokens", None)
                    if cache_read is not None:
                        span.set_attribute("llm.cache_read_input_tokens", cache_read)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
            except _anthropic_errors.RateLimitError as exc:
                span.record_exception(exc)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                raise LLMUnavailableError(str(exc)) from exc
            except _anthropic_errors.APITimeoutError as exc:
                span.record_exception(exc)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                raise LLMUnavailableError(str(exc)) from exc
            except _anthropic_errors.APIError as exc:
                span.record_exception(exc)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                raise LLMResponseError(str(exc)) from exc

            if getattr(resp, "stop_reason", None) == "max_tokens":
                # The SDK drops the partial tool JSON and hands back ``input = {}``; returning
                # it would look like a valid empty result and hide the real cause.
                raise LLMResponseError(
                    "generate_tool: output truncated at max_tokens "
                    f"({self._max_tokens}); the tool input is incomplete"
                )

            for block in resp.content:
                if block.type == "tool_use":
                    return block.input

            raise LLMResponseError(
                "generate_tool: no tool_use block found in response. "
                f"Got content types: {[b.type for b in resp.content]}"
            )
