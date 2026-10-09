"""Unit tests for the SSE wire format of ``POST /query/stream`` and its shared problems.

Spec: query-streaming §la-gramatica-del-stream-tiene-exactamente-un-evento-terminal,
      §los-errores-antes-del-200-son-status-http-y-despues-del-200-viajan-en-banda
Design: D1 (grammar, one terminal, ``problem_for`` shared by both paths)
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException

from mobeats_kb.api.sse import SseEncoder, TerminalAlreadySentError
from mobeats_kb.application.services.rbac import ScopeRevokedError
from mobeats_kb.infrastructure.adapters.embedding.exceptions import EmbeddingTimeoutError
from mobeats_kb.ports.conversation_repository_port import ConversationVanishedError
from mobeats_kb.ports.llm_port import LLMResponseError, LLMUnavailableError


def _parse(frame: bytes) -> dict[str, str]:
    """One SSE frame -> its fields. Fails loudly on a multi-line ``data``."""
    text = frame.decode("utf-8")
    assert text.endswith("\n\n"), f"a frame ends with a blank line: {text!r}"
    fields: dict[str, str] = {}
    for line in text[:-2].split("\n"):
        key, _, value = line.partition(": ")
        assert key not in fields, f"field {key!r} repeated -> data spans several lines: {text!r}"
        fields[key] = value
    return fields


@pytest.mark.parametrize("terminal", ["final", "error"])
@pytest.mark.parametrize("after", ["meta", "delta", "final", "error", "ping"])
def test_sse_encoder_refuses_any_event_after_a_terminal(terminal: str, after: str) -> None:
    encoder = SseEncoder()
    encoder.event("meta", {"protocol": 1})
    encoder.event(terminal, {"status": 200})

    with pytest.raises(TerminalAlreadySentError):
        if after == "ping":
            encoder.ping()
        else:
            encoder.event(after, {"text": "late"})


def test_sse_encoder_ids_increase_and_non_terminals_never_close() -> None:
    encoder = SseEncoder()
    ids = [
        _parse(encoder.event(name, {"text": "x"}))["id"]
        for name in ("meta", "sources", "delta", "delta", "final")
    ]
    assert ids == ["1", "2", "3", "4", "5"]
    assert encoder.terminated is True


def test_sse_encoder_emits_single_line_json_for_multibyte_text() -> None:
    text = "Configuración del módulo — paso 2 🎛️\nsegunda línea «ok»"
    frame = SseEncoder().event("delta", {"text": text})

    fields = _parse(frame)
    assert fields["event"] == "delta"
    assert json.loads(fields["data"]) == {"text": text}
    assert "\n" not in fields["data"]


def test_sse_ping_is_a_comment_line() -> None:
    assert SseEncoder().ping() == b": ping\n\n"


# ---------------------------------------------------------------------------
# problem_for: ONE builder for the HTTP handlers and the in-band `error` event
# ---------------------------------------------------------------------------


def _mapped_exceptions() -> list[tuple[str, BaseException]]:
    return [
        ("turn-conflict-409", StarletteHTTPException(409, detail="internal detail")),
        ("vanished-410", ConversationVanishedError("parent row gone")),
        ("llm-unavailable-503", LLMUnavailableError("overloaded")),
        ("llm-response-503", LLMResponseError("bad payload")),
        ("embedding-503", EmbeddingTimeoutError("timeout")),
        ("database-500", DBAPIError("INSERT ...", {}, Exception("conn reset"))),
        ("generic-500", RuntimeError("boom")),
        ("scope-revoked-403", ScopeRevokedError("nothing available")),
    ]


class _Request:
    def __init__(self, path: str) -> None:
        self.url = type("U", (), {"path": path})()


@pytest.mark.asyncio
@pytest.mark.parametrize(("case", "exc"), _mapped_exceptions(), ids=lambda v: str(v)[:24])
async def test_problem_for_is_shared_by_http_handlers_and_stream_error_events(
    case: str, exc: BaseException
) -> None:
    """The HTTP body and the ``error`` event body are byte-identical for the same failure."""
    from mobeats_kb.api.error_handlers import problem_body, problem_for
    from mobeats_kb.api.main import app

    handler: Any = None
    for cls in type(exc).__mro__:
        if cls in app.exception_handlers:
            handler = app.exception_handlers[cls]
            break
    assert handler is not None, f"no handler registered for {type(exc).__name__}"

    http_response = await handler(_Request("/query"), exc)
    stream_body = problem_body(problem_for(exc, instance="/query"))

    assert json.loads(http_response.body) == stream_body, case
    assert http_response.status_code == stream_body["status"]
    assert "boom" not in json.dumps(stream_body) and "conn reset" not in json.dumps(stream_body)


# ---------------------------------------------------------------------------
# Heartbeat: a controllable clock, never a real sleep
# ---------------------------------------------------------------------------


class _VirtualFeed:
    """``next_item`` over a VIRTUAL clock: items arrive at scripted instants.

    ``next_item(timeout)`` returns the next item if it arrives within ``timeout``
    of now (advancing the clock to its arrival) and otherwise advances the clock
    by exactly ``timeout`` and returns ``None`` -- the same contract as
    ``TurnChannel.next_item`` over a real queue, minus the wall clock.
    """

    def __init__(self, arrivals: list[tuple[float, tuple[str, dict[str, Any]]]]) -> None:
        self.now = 0.0
        self._arrivals = list(arrivals)

    async def next_item(self, timeout: float) -> tuple[str, dict[str, Any]] | None:
        if self._arrivals and self._arrivals[0][0] <= self.now + timeout:
            at, item = self._arrivals.pop(0)
            self.now = max(self.now, at)
            return item
        self.now += timeout
        return None


async def _timeline(feed: _VirtualFeed, interval: float) -> list[tuple[float, str]]:
    from mobeats_kb.api.sse import sse_frames

    seen: list[tuple[float, str]] = []
    async for name, _frame in sse_frames(SseEncoder(), {"protocol": 1}, feed.next_item, interval):
        seen.append((feed.now, name or "ping"))
    return seen


@pytest.mark.asyncio
async def test_heartbeat_ping_is_sent_once_per_silent_interval() -> None:
    """interval 5 s, first delta at 12 s: exactly two pings (5, 10), none before 5 s.

    Then the timer RESETS on every frame: after the delta at 12 the next ping is
    at 17, not at 15 -- a fixed schedule would put it at 15.
    """
    feed = _VirtualFeed(
        [
            (12.0, ("delta", {"text": "a"})),
            (19.0, ("final", {"status": "ok"})),
        ]
    )

    timeline = await _timeline(feed, interval=5.0)

    assert timeline == [
        (0.0, "meta"),
        (5.0, "ping"),
        (10.0, "ping"),
        (12.0, "delta"),
        (17.0, "ping"),
        (19.0, "final"),
    ]


@pytest.mark.asyncio
async def test_a_stream_that_never_goes_silent_sends_no_ping() -> None:
    feed = _VirtualFeed(
        [(t, ("delta", {"text": "x"})) for t in (4.0, 8.0, 12.0)] + [(16.0, ("error", {}))]
    )

    timeline = await _timeline(feed, interval=5.0)

    assert [name for _, name in timeline] == ["meta", "delta", "delta", "delta", "error"]


# ---------------------------------------------------------------------------
# No middleware that buffers the body
# ---------------------------------------------------------------------------


def test_query_stream_route_has_no_buffering_middleware() -> None:
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.middleware.gzip import GZipMiddleware

    from mobeats_kb.api.main import app

    assert any(r.path == "/query/stream" for r in app.routes), "the route is registered"
    for middleware in app.user_middleware:
        cls = middleware.cls
        assert cls is not GZipMiddleware, "GZip buffers the body"
        assert not (isinstance(cls, type) and issubclass(cls, BaseHTTPMiddleware)), (
            f"{cls.__name__} is a BaseHTTPMiddleware: it buffers the streamed body"
        )


# ---------------------------------------------------------------------------
# InFlightTurns: the shutdown drain
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_shutdown_drain_waits_for_turns_and_cancels_what_outlives_the_grace() -> None:
    import asyncio

    from mobeats_kb.api.in_flight import InFlightTurns

    in_flight = InFlightTurns()
    finished: list[str] = []
    release = asyncio.Event()

    async def quick() -> None:
        await release.wait()
        finished.append("quick")

    async def endless() -> None:
        await asyncio.Event().wait()

    quick_task = in_flight.spawn(quick())
    endless_task = in_flight.spawn(endless())
    asyncio.get_running_loop().call_soon(release.set)

    await in_flight.drain(0.2)

    assert finished == ["quick"], "a turn that finishes within the grace is waited for"
    assert quick_task.done() and not quick_task.cancelled()
    assert endless_task.cancelled(), "what outlives the grace is cancelled (declared loss)"
    assert len(in_flight) == 0
