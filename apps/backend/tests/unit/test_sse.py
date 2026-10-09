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
