"""A fake anthropic streaming TRANSPORT driven through the SDK's REAL stream classes.

Only the raw SSE event source is faked. ``AsyncMessageStreamManager`` and
``AsyncMessageStream`` are the installed SDK's own, so the test exercises the real
accumulation semantics the adapters depend on:

- ``message_start`` carries the input tokens; ``message_delta`` (the LAST event
  before ``message_stop``) carries the output tokens and, in newer API versions,
  may also restate input/cache tokens. ``get_final_message().usage`` is the
  accumulation of both.
- A provider error in the middle of a stream arrives as an SSE ``error`` event,
  which the SDK raises as ``APIStatusError`` built against the 200 response that
  opened the stream; its kind lives in ``.type`` (e.g. ``"overloaded_error"``).
- Leaving the ``async with`` closes the raw stream (the HTTP connection).

Shared by the Claude and Bedrock adapter tests: both speak the same Messages API.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Sequence
from typing import Any
from unittest.mock import MagicMock

import anthropic
import httpx
from anthropic.lib.streaming import AsyncMessageStreamManager
from anthropic.types import (
    Message,
    MessageDeltaUsage,
    RawContentBlockDeltaEvent,
    RawContentBlockStartEvent,
    RawContentBlockStopEvent,
    RawMessageDeltaEvent,
    RawMessageStartEvent,
    RawMessageStopEvent,
    TextBlock,
    TextDelta,
    Usage,
)
from anthropic.types.raw_message_delta_event import Delta

_REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def text_events(
    *texts: str,
    input_tokens: int,
    output_tokens: int,
    final_input_tokens: int | None = None,
    cache_read_input_tokens: int | None = None,
) -> list[Any]:
    """The SSE events of one text answer, in the order the API sends them.

    ``message_start`` reports ``input_tokens`` and a provisional single output
    token; the real output count arrives ONLY in the final ``message_delta``
    (together with ``final_input_tokens``/``cache_read_input_tokens`` if given).
    """
    events: list[Any] = [
        RawMessageStartEvent(
            type="message_start",
            message=Message(
                id="msg_fake",
                type="message",
                role="assistant",
                content=[],
                model="fake-model",
                stop_reason=None,
                stop_sequence=None,
                usage=Usage(input_tokens=input_tokens, output_tokens=1),
            ),
        ),
        RawContentBlockStartEvent(
            type="content_block_start", index=0, content_block=TextBlock(type="text", text="")
        ),
    ]
    events += [
        RawContentBlockDeltaEvent(
            type="content_block_delta", index=0, delta=TextDelta(type="text_delta", text=text)
        )
        for text in texts
    ]
    events += [
        RawContentBlockStopEvent(type="content_block_stop", index=0),
        RawMessageDeltaEvent(
            type="message_delta",
            delta=Delta(stop_reason="end_turn", stop_sequence=None),
            usage=MessageDeltaUsage(
                output_tokens=output_tokens,
                input_tokens=final_input_tokens,
                cache_read_input_tokens=cache_read_input_tokens,
            ),
        ),
        RawMessageStopEvent(type="message_stop"),
    ]
    return events


def overloaded_error() -> anthropic.APIStatusError:
    """What the SDK raises for an ``overloaded_error`` SSE event mid-stream."""
    body = {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}
    return anthropic.APIStatusError(
        str(body), response=httpx.Response(200, request=_REQUEST), body=body
    )


class FakeRawStream:
    """The raw SSE event source under ``AsyncMessageStream``.

    Args:
        events: The events to emit, in order.
        fail_after: If given, raise ``error`` after emitting this many events.
        error: The exception raised at ``fail_after``.
        delay_before_first_text_s: Busy-wait this long before the first text
            delta. A busy-wait, not ``asyncio.sleep``: the Windows event loop may
            wake a sleep up to one clock tick (~15.6 ms) EARLY, which would make a
            ``ttft >= delay`` assertion flaky.
    """

    def __init__(
        self,
        events: Sequence[Any],
        *,
        fail_after: int | None = None,
        error: BaseException | None = None,
        delay_before_first_text_s: float = 0.0,
    ) -> None:
        self._events = list(events)
        self._fail_after = fail_after
        self._error = error
        self._delay = delay_before_first_text_s
        self.response = httpx.Response(200, request=_REQUEST)
        self.closed = False
        self.emitted = 0

    def __aiter__(self) -> AsyncIterator[Any]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[Any]:
        delayed = False
        for event in self._events:
            if self._fail_after is not None and self.emitted == self._fail_after:
                assert self._error is not None
                raise self._error
            if event.type == "content_block_delta" and not delayed:
                delayed = True
                deadline = time.perf_counter() + self._delay
                while time.perf_counter() < deadline:
                    pass
            self.emitted += 1
            yield event

    async def close(self) -> None:
        self.closed = True


def fake_messages_stream(raw: FakeRawStream) -> MagicMock:
    """A stand-in for ``client.messages.stream``: records kwargs, wraps ``raw`` in the real manager."""

    def _open(**_kwargs: Any) -> AsyncMessageStreamManager[Any]:
        async def _request() -> FakeRawStream:
            return raw

        return AsyncMessageStreamManager(_request())  # type: ignore[arg-type]

    return MagicMock(side_effect=_open)
