"""stream_with_usage() failure and cancellation contract, shared by the native adapters.

Claude (Anthropic API) and Bedrock speak the same Messages API and stream through the
same SDK classes, so the contract is asserted once, parametrized by adapter:

- A provider error raised in the MIDDLE of the stream maps to the ``LLMError``
  family, after the deltas already produced, and NO ``LLMResult`` follows it.
- A consumer that stops iterating closes the SDK stream (the HTTP connection).

The SDK transport is faked below the real ``AsyncMessageStream``
(``tests/support/anthropic_stream.py``).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import aclosing
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import anthropic
import httpx
import pytest

from mobeats_kb.infrastructure.adapters.llm.bedrock_adapter import BedrockAdapter
from mobeats_kb.infrastructure.adapters.llm.claude_adapter import ClaudeAdapter
from mobeats_kb.ports.llm_port import (
    LLMDelta,
    LLMError,
    LLMResponseError,
    LLMResult,
    LLMUnavailableError,
)
from tests.support.anthropic_stream import (
    FakeRawStream,
    fake_messages_stream,
    overloaded_error,
    text_events,
)

_REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def _client() -> MagicMock:
    """An SDK client whose blocking create() answers: streaming MUST NOT fall back to it."""
    client = MagicMock()
    client.messages.create = AsyncMock(
        return_value=SimpleNamespace(content=[SimpleNamespace(type="text", text="blocking")])
    )
    return client


def _make_claude() -> Any:
    with patch("mobeats_kb.infrastructure.adapters.llm.claude_adapter.AsyncAnthropic") as cls:
        cls.return_value = _client()
        return ClaudeAdapter(api_key="sk-test", model="claude-sonnet-4-6", max_tokens=512)


def _make_bedrock() -> Any:
    with patch(
        "mobeats_kb.infrastructure.adapters.llm.bedrock_adapter.AsyncAnthropicBedrock"
    ) as cls:
        cls.return_value = _client()
        return BedrockAdapter(region="us-east-1", model="bedrock-model", max_tokens=512)


_ADAPTERS = {"bedrock": _make_bedrock, "claude": _make_claude}


@pytest.fixture(params=sorted(_ADAPTERS))
def adapter(request: pytest.FixtureRequest) -> Iterator[Any]:
    yield _ADAPTERS[request.param]()


def _status_error(error_type: str) -> anthropic.APIStatusError:
    body = {"type": "error", "error": {"type": error_type, "message": "boom"}}
    return anthropic.APIStatusError(
        str(body), response=httpx.Response(200, request=_REQUEST), body=body
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "expected"),
    [
        pytest.param(overloaded_error(), LLMUnavailableError, id="overloaded-sse-event"),
        pytest.param(
            anthropic.RateLimitError(
                "slow down", response=httpx.Response(429, request=_REQUEST), body=None
            ),
            LLMUnavailableError,
            id="rate-limit",
        ),
        pytest.param(
            httpx.ReadError("connection reset", request=_REQUEST),
            LLMUnavailableError,
            id="connection-dropped",
        ),
        pytest.param(_status_error("api_error"), LLMResponseError, id="api-error-sse-event"),
    ],
)
async def test_stream_with_usage_maps_a_mid_stream_provider_error(
    adapter: Any, error: BaseException, expected: type[LLMError]
) -> None:
    """One delta arrives, then the provider fails: the LLMError propagates, no LLMResult."""
    events = text_events("Hola ", "mundo", input_tokens=5, output_tokens=2)
    # message_start, content_block_start, the first delta -> then the error.
    raw = FakeRawStream(events, fail_after=3, error=error)
    adapter._client.messages.stream = fake_messages_stream(raw)

    received: list[Any] = []
    with pytest.raises(expected):
        async for item in adapter.stream_with_usage(system="s", messages=[]):
            received.append(item)

    assert received == [LLMDelta(text="Hola ")]
    assert not any(isinstance(item, LLMResult) for item in received)
    assert raw.closed


@pytest.mark.asyncio
async def test_stream_with_usage_maps_an_error_while_opening_the_stream(adapter: Any) -> None:
    """Triangulation: a failure before any event (opening the stream) maps the same way."""
    adapter._client.messages.stream = MagicMock(
        side_effect=anthropic.APITimeoutError(request=_REQUEST)
    )

    with pytest.raises(LLMUnavailableError):
        async for _item in adapter.stream_with_usage(system="s", messages=[]):
            pass


@pytest.mark.asyncio
async def test_abandoning_stream_with_usage_closes_the_sdk_stream(adapter: Any) -> None:
    """The consumer takes one delta and closes the iterator: the SDK stream is closed."""
    raw = FakeRawStream(text_events("a", "b", "c", input_tokens=1, output_tokens=3))
    adapter._client.messages.stream = fake_messages_stream(raw)

    async with aclosing(adapter.stream_with_usage(system="s", messages=[])) as stream:
        first = await anext(stream)
        assert first == LLMDelta(text="a")
        assert not raw.closed  # still open while the consumer holds it

    assert raw.closed
    # It stopped where the consumer stopped: the remaining deltas were never pulled.
    assert raw.emitted < len(text_events("a", "b", "c", input_tokens=1, output_tokens=3))
