"""BedrockAdapter — implements LLMPort via Claude on Amazon Bedrock (B8 / AWS).

AWS-native sibling of ``ClaudeAdapter``. Claude on Bedrock speaks the SAME
Anthropic Messages API, so this adapter is a near-mirror of ``ClaudeAdapter``;
the only differences are:

- Client: ``anthropic.AsyncAnthropicBedrock`` instead of ``AsyncAnthropic``.
  Authentication is the standard AWS credential chain (IRSA on EKS, the instance
  profile, ``AWS_PROFILE`` / env vars in local dev) — NO API key is ever passed.
  The pod's IAM role needs ``bedrock:InvokeModel`` (+ ``...WithResponseStream``).
- Model id: a Bedrock model id or cross-region inference profile, NOT the
  Anthropic public alias. Set it via ``BEDROCK_MODEL_ID`` (settings) per the
  models enabled in your account ("request model access" in the Bedrock console).
  For Claude 4.x you typically use a regional inference profile such as
  ``us.anthropic.claude-sonnet-4-...``; the default below targets Claude 3.5
  Sonnet v2 (stable, widely available) and is meant to be overridden in B8.

Confinement rule (import-linter): ``anthropic`` is ONLY imported here, inside
``infrastructure/adapters/llm/``. The Bedrock client uses ``boto3``/``botocore``
internally; both are already confined to infrastructure by the same forbidden
contract, so this adapter adds NO new import-linter contract and NO new
dependency (anthropic + boto3 are already installed).

Features (identical contract to ClaudeAdapter):
- ``generate()``: concatenates ``type="text"`` blocks; ignores ``tool_use``.
  Passes ``system`` as a list of blocks with ``cache_control: {type: ephemeral}``
  (prompt caching — reduces latency/cost on repeated requests with the same
  system prompt).
- ``generate_tool()``: calls the Messages API with ``tools`` and ``tool_choice``;
  returns the ``.input`` dict of the first ``tool_use`` block.
  Raises ``LLMResponseError`` if no ``tool_use`` block is present.
- ``stream_with_usage()``: native ``messages.stream`` (needs
  ``bedrock:InvokeModelWithResponseStream``), shared with ClaudeAdapter in
  ``_anthropic_stream``.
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
from anthropic import AsyncAnthropicBedrock
from opentelemetry import trace

from mobeats_kb.infrastructure.adapters.llm import _anthropic_stream
from mobeats_kb.ports.llm_port import (
    LLMDelta,
    LLMPort,
    LLMResponseError,
    LLMResult,
    LLMUnavailableError,
)

_TRACER_NAME = "mobeats_kb.llm.bedrock"


class BedrockAdapter(LLMPort):
    """Claude-on-Amazon-Bedrock adapter for the LLMPort ABC.

    Args:
        region: AWS region serving the Bedrock model (e.g. ``"us-east-1"``).
        model: Bedrock model id / inference profile (e.g.
            ``"anthropic.claude-3-5-sonnet-20241022-v2:0"`` or
            ``"us.anthropic.claude-sonnet-4-..."``).
        max_tokens: Default maximum tokens in the response (default: 2048).

    Authentication is NOT passed here — ``AsyncAnthropicBedrock`` resolves AWS
    credentials via the standard boto3 chain (IRSA / instance profile / env).
    """

    def __init__(
        self,
        *,
        region: str,
        model: str = "anthropic.claude-3-5-sonnet-20241022-v2:0",
        max_tokens: int = 2048,
    ) -> None:
        self._client = AsyncAnthropicBedrock(aws_region=region)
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

    async def generate_with_usage(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> LLMResult:
        """Generate a text completion and return token usage alongside the text.

        This is the single source of truth for invoking the Bedrock Messages API.
        ``generate()`` delegates here — there is NO duplicated SDK call logic.

        Returns:
            ``LLMResult`` with concatenated text blocks, the model id, and
            ``input_tokens`` / ``output_tokens`` from the response (or ``None``
            if the response carries no usage object).
        """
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
                input_tokens: int | None = None
                output_tokens: int | None = None
                if usage is not None:
                    input_tokens = getattr(usage, "input_tokens", None)
                    output_tokens = getattr(usage, "output_tokens", None)
                    if input_tokens is not None:
                        span.set_attribute("llm.input_tokens", input_tokens)
                    if output_tokens is not None:
                        span.set_attribute("llm.output_tokens", output_tokens)
                    cache_read = getattr(usage, "cache_read_input_tokens", None)
                    if cache_read is not None:
                        span.set_attribute("llm.cache_read_input_tokens", cache_read)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                text = "".join(block.text for block in resp.content if block.type == "text")
                return LLMResult(
                    text=text,
                    model=self._model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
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

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> str:
        """Generate a text completion; returns concatenated text blocks.

        Delegates to ``generate_with_usage`` — single source of truth for the
        Bedrock SDK call. Strips usage metadata and returns only the text string.
        """
        result = await self.generate_with_usage(
            system=system,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return result.text

    def stream_with_usage(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> AsyncGenerator[LLMDelta | LLMResult, None]:
        """Stream natively (``messages.stream``): deltas, then the result with the final usage.

        Same implementation as ``ClaudeAdapter`` (``_anthropic_stream``). Returns the
        shared generator itself: a re-yielding wrapper would not close it (nor the SDK
        stream) when the consumer closes the wrapper.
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
