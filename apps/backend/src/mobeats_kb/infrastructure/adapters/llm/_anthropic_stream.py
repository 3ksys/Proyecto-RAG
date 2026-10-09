"""Native ``stream_with_usage`` over the Anthropic Messages streaming API.

ONE implementation shared by ``ClaudeAdapter`` (``AsyncAnthropic``) and
``BedrockAdapter`` (``AsyncAnthropicBedrock``): both clients expose the same
``messages.stream(...)`` and the same event semantics, so the streaming loop, the
usage accounting and the error mapping live here once instead of being mirrored.

Usage: ``message_start`` reports the input tokens and the FINAL ``message_delta``
reports the output tokens (and may restate input/cache tokens). The SDK accumulates
both into ``get_final_message().usage``, which is read only after the text stream
ends.

Errors: a provider failure in the middle of the stream arrives as an SSE ``error``
event that the SDK raises as ``APIStatusError`` against the 200 response that
opened the stream, so its kind is read from ``.type``, not from the status code.

Confinement rule (import-linter): ``anthropic`` is imported only inside
``infrastructure/adapters/llm/``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import anthropic
import httpx

from mobeats_kb.ports.llm_port import (
    LLMDelta,
    LLMError,
    LLMResponseError,
    LLMResult,
    LLMUnavailableError,
)

# Transient provider conditions reported inside a stream (SSE ``error`` events).
_TRANSIENT_ERROR_TYPES = frozenset({"overloaded_error", "rate_limit_error"})
# Anthropic's "overloaded" status when it is reported as the HTTP status instead.
_OVERLOADED_STATUS = 529


def map_stream_error(exc: anthropic.APIError | httpx.TransportError) -> LLMError:
    """Map an SDK/transport failure of a stream to the port's ``LLMError`` family.

    Same split as ``generate()``: transient -> ``LLMUnavailableError``, any other
    provider error -> ``LLMResponseError``. Streams add two transient cases that a
    blocking call reports differently: an ``overloaded_error``/``rate_limit_error``
    SSE event (a 200 response, so no status-code subclass), and a connection that
    drops mid-body (a raw ``httpx`` transport error the SDK does not wrap).
    """
    transient = (
        isinstance(exc, httpx.TransportError)
        or isinstance(exc, anthropic.RateLimitError | anthropic.APIConnectionError)
        or (
            isinstance(exc, anthropic.APIStatusError)
            and (exc.status_code == _OVERLOADED_STATUS or exc.type in _TRANSIENT_ERROR_TYPES)
        )
    )
    return LLMUnavailableError(str(exc)) if transient else LLMResponseError(str(exc))


async def stream_with_usage(
    client: Any,
    *,
    model: str,
    system: list[dict[str, Any]],
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
) -> AsyncIterator[LLMDelta | LLMResult]:
    """Yield one ``LLMDelta`` per text delta, then the ``LLMResult`` with the final usage.

    Leaving the ``async with`` -- normally, on error, or because the consumer
    closed this generator -- closes the SDK stream and its HTTP connection.
    """
    parts: list[str] = []
    try:
        async with client.messages.stream(
            model=model,
            system=system,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
        ) as stream:
            async for text in stream.text_stream:
                if not text:
                    continue
                parts.append(text)
                yield LLMDelta(text=text)
            final = await stream.get_final_message()
    except (anthropic.APIError, httpx.TransportError) as exc:
        raise map_stream_error(exc) from exc

    usage = getattr(final, "usage", None)
    yield LLMResult(
        text="".join(parts),
        model=model,
        input_tokens=getattr(usage, "input_tokens", None),
        output_tokens=getattr(usage, "output_tokens", None),
    )
