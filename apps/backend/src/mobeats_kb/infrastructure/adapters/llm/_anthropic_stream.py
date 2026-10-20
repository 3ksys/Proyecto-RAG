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

Span: ``llm.generate`` (same attributes as ``generate()`` plus ``llm.ttft_ms``) is
opened with ``start_span`` and NOT made current. A span made current across a
``yield`` stays attached to the context while the CONSUMER runs (its own spans
would nest under the LLM call), and detaching it fails if the generator is closed
from another context. It still nests under the span that is current when the
stream opens (``rag.generator``), and it is ended in ``finally`` -- also when the
consumer abandons the stream.

Confinement rule (import-linter): ``anthropic`` is imported only inside
``infrastructure/adapters/llm/``.
"""

from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from typing import Any

import anthropic
import httpx
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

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
    tracer_name: str,
    model: str,
    system: list[dict[str, Any]],
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
) -> AsyncGenerator[LLMDelta | LLMResult, None]:
    """Yield one ``LLMDelta`` per text delta, then the ``LLMResult`` with the final usage.

    Leaving the ``async with`` -- normally, on error, or because the consumer
    closed this generator -- closes the SDK stream and its HTTP connection.
    """
    span = trace.get_tracer(tracer_name).start_span("llm.generate")
    span.set_attribute("llm.model", model)
    t0 = time.perf_counter()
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
                if not parts:
                    span.set_attribute("llm.ttft_ms", (time.perf_counter() - t0) * 1000)
                parts.append(text)
                yield LLMDelta(text=text)
            final = await stream.get_final_message()
        result = _result(model, "".join(parts), getattr(final, "usage", None), span)
    except (anthropic.APIError, httpx.TransportError) as exc:
        _record_failure(span, exc)
        raise map_stream_error(exc) from exc
    except Exception as exc:
        _record_failure(span, exc)
        raise
    finally:
        span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
        span.end()
    yield result


def _result(model: str, text: str, usage: Any, span: trace.Span) -> LLMResult:
    """The closing ``LLMResult``; writes the usage onto the span like ``generate()`` does."""
    input_tokens = getattr(usage, "input_tokens", None)
    output_tokens = getattr(usage, "output_tokens", None)
    if input_tokens is not None:
        span.set_attribute("llm.input_tokens", input_tokens)
    if output_tokens is not None:
        span.set_attribute("llm.output_tokens", output_tokens)
    cache_read = getattr(usage, "cache_read_input_tokens", None)
    if cache_read is not None:
        span.set_attribute("llm.cache_read_input_tokens", cache_read)
    return LLMResult(text=text, model=model, input_tokens=input_tokens, output_tokens=output_tokens)


def _record_failure(span: trace.Span, exc: BaseException) -> None:
    span.record_exception(exc)
    span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
