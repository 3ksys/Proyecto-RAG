"""LLMPort - abstract interface for language model completions.

Local/AWS: Claude API or Bedrock. Protocol: Claude Messages API.

Exception hierarchy (part of the port CONTRACT — what the port can raise):
    LLMError(Exception)                  # base
      LLMUnavailableError(LLMError)      # rate limit, timeout, network
      LLMResponseError(LLMError)         # invalid / unexpected response

These are defined here so RAG nodes and tests can reference them without
importing anything from infrastructure.
"""

from __future__ import annotations

import abc
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LLMResult:
    """Value object returned by generate_with_usage().

    Carries the generated text plus optional token usage metadata from the LLM
    provider. Adapters that cannot report usage leave ``model``, ``input_tokens``,
    and ``output_tokens`` as ``None``.

    Attributes:
        text: The generated text (concatenated from all text blocks).
        model: The model id used for generation (as returned by the provider).
        input_tokens: Number of input tokens consumed, or ``None`` if not reported.
        output_tokens: Number of output tokens generated, or ``None`` if not reported.
    """

    text: str
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class LLMDelta:
    """One incremental text fragment of ``stream_with_usage()``.

    The concatenation of every delta's ``text`` equals the ``text`` of the
    ``LLMResult`` that closes the stream.
    """

    text: str


class LLMError(Exception):
    """Base exception for all LLM adapter failures."""


class LLMUnavailableError(LLMError):
    """The LLM service is temporarily unavailable.

    Raised on: ``anthropic.RateLimitError``, ``anthropic.APITimeoutError``,
    and other transient connection/availability failures.
    """


class LLMResponseError(LLMError):
    """The LLM returned an unexpected or invalid response.

    Raised on: ``anthropic.APIError`` (generic), or when a ``generate_tool``
    call returns a response with no ``tool_use`` block.
    """


class LLMPort(abc.ABC):
    """Abstract interface for language model text generation."""

    @abc.abstractmethod
    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        """Generate a text completion."""
        ...

    async def generate_with_usage(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> LLMResult:
        """Generate a text completion and return usage metadata alongside the text.

        Variante usage-aware usada por el nodo generator para mostrar tokens+costo
        en el chat; adapters que pueden reportar usage la overridean.

        Default implementation delegates to ``generate()`` and wraps the result
        in an ``LLMResult`` with ``model``, ``input_tokens``, and ``output_tokens``
        set to ``None``. Adapters that can report token usage (e.g. BedrockAdapter,
        ClaudeAdapter) should override this method.

        Args:
            system: System prompt string.
            messages: List of message dicts with ``role`` and ``content`` keys.
            max_tokens: Maximum tokens to generate (default 2048).
            temperature: Sampling temperature (default 0.0).

        Returns:
            An ``LLMResult`` with the generated text and optional usage info.
        """
        text = await self.generate(system, messages, max_tokens, temperature)
        return LLMResult(text=text)

    async def stream_with_usage(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> AsyncGenerator[LLMDelta | LLMResult, None]:
        """Stream a completion: zero or more ``LLMDelta`` and, LAST and always, one ``LLMResult``.

        The ``LLMResult`` has the same shape as ``generate_with_usage()`` (text plus
        usage), and its ``text`` is the concatenation of the deltas. A provider error
        raises the ``LLMError`` family and no ``LLMResult`` follows it.

        Default implementation (adapters without native streaming, e.g. Ollama and
        Vertex): ``generate_with_usage()`` emitted as ONE delta followed by the
        result. It does not improve time-to-first-token, but it honours the
        contract. Bedrock and Claude override it with the SDK's native stream.

        ``max_tokens=None`` means "the implementation's default". Typed as an
        ``AsyncGenerator`` (not a bare ``AsyncIterator``) so consumers can close it
        with ``contextlib.aclosing`` -- which releases the provider stream.
        """
        kwargs: dict[str, Any] = {"temperature": temperature}
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        result = await self.generate_with_usage(system=system, messages=messages, **kwargs)
        if result.text:
            yield LLMDelta(text=result.text)
        yield result

    @abc.abstractmethod
    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        """Generate a structured output via tool use.

        Returns the ``input`` dict of the first ``tool_use`` block in the
        response. Raises ``LLMResponseError`` (from
        ``mobeats_kb.ports.llm_port``) if the response contains
        no ``tool_use`` block.

        Used by: ``rag/nodes/query_analyzer`` and ``rag/nodes/validator``.
        The nodes depend on this PORT method (not on the concrete adapter),
        so it MUST be declared here in the ABC.
        """
        ...
