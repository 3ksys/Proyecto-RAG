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
- Error mapping (fail-explicit, never fail-open):
    ``anthropic.RateLimitError``    → ``LLMUnavailableError``
    ``anthropic.APITimeoutError``   → ``LLMUnavailableError``
    any other ``anthropic.APIError``→ ``LLMResponseError``
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from anthropic import AsyncAnthropic
import anthropic as _anthropic_errors

from mobeats_kb.infrastructure.adapters.llm.exceptions import (
    LLMResponseError,
    LLMUnavailableError,
)
from mobeats_kb.ports.llm_port import LLMPort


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
        try:
            resp = await self._client.messages.create(
                model=self._model,
                system=self._system_with_cache(system),
                messages=messages,
                max_tokens=max_tokens if max_tokens is not None else self._max_tokens,
                temperature=temperature,
            )
        except _anthropic_errors.RateLimitError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        except _anthropic_errors.APITimeoutError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        except _anthropic_errors.APIError as exc:
            raise LLMResponseError(str(exc)) from exc

        return "".join(
            block.text for block in resp.content if block.type == "text"
        )

    async def stream(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
    ) -> AsyncIterator[str]:
        """Stream a text completion token by token via server-sent events."""
        try:
            async with self._client.messages.stream(
                model=self._model,
                system=self._system_with_cache(system),
                messages=messages,
                max_tokens=max_tokens,
            ) as stream:
                async for text in stream.text_stream:
                    yield text
        except _anthropic_errors.RateLimitError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        except _anthropic_errors.APITimeoutError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        except _anthropic_errors.APIError as exc:
            raise LLMResponseError(str(exc)) from exc

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        """Generate structured output via Anthropic tool use.

        Returns the ``input`` dict of the first ``tool_use`` block.
        Raises ``LLMResponseError`` if the response contains no ``tool_use`` block.
        """
        try:
            resp = await self._client.messages.create(
                model=self._model,
                system=self._system_with_cache(system),
                messages=messages,
                max_tokens=self._max_tokens,
                tools=tools,
                tool_choice=tool_choice,
            )
        except _anthropic_errors.RateLimitError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        except _anthropic_errors.APITimeoutError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        except _anthropic_errors.APIError as exc:
            raise LLMResponseError(str(exc)) from exc

        for block in resp.content:
            if block.type == "tool_use":
                return block.input  # type: ignore[return-value]

        raise LLMResponseError(
            "generate_tool: no tool_use block found in response. "
            f"Got content types: {[b.type for b in resp.content]}"
        )
