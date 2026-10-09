"""Server-Sent Events wire format of ``POST /query/stream`` (design D1).

Spec: query-streaming §la-gramatica-del-stream-tiene-exactamente-un-evento-terminal

THE GRAMMAR::

    meta  (sources)?  delta*  (final | error)        + ": ping" comments anywhere

Every event carries ``id:`` (a per-stream increasing sequence, NOT a resume
token: ``Last-Event-ID`` is ignored on purpose) and ``data:`` as ONE line of
JSON. ``json.dumps`` escapes every newline inside a string, so a delta holding
``"\\n"`` can never split its own ``data`` field across lines; ``ensure_ascii``
is off so accents and emoji travel as UTF-8 rather than ``\\uXXXX`` escapes.

EXACTLY ONE TERMINAL. After ``final`` or ``error`` the encoder REFUSES any
further frame -- including a ping -- with ``TerminalAlreadySentError``. A loud
failure on the server is the point: a second terminal (or a heartbeat after
one) is a client-visible protocol violation that a quiet ``return`` would hide.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

TERMINAL_EVENTS = frozenset({"final", "error"})

_PING = b": ping\n\n"


class TerminalAlreadySentError(RuntimeError):
    """A frame was requested after ``final``/``error`` was already encoded."""


class StreamingDisabledError(Exception):
    """``streaming_enabled`` is off: ``POST /query/stream`` answers 503 before any work (D8)."""


class SseEncoder:
    """Encodes the frames of ONE stream and enforces its single terminal."""

    def __init__(self) -> None:
        self._next_id = 1
        self.terminated = False

    def _guard(self) -> None:
        if self.terminated:
            raise TerminalAlreadySentError("the stream already sent its terminal event")

    def event(self, name: str, data: Mapping[str, Any]) -> bytes:
        """One ``id``/``event``/``data`` frame; ``final``/``error`` close the encoder."""
        self._guard()
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        frame = f"id: {self._next_id}\nevent: {name}\ndata: {payload}\n\n"
        self._next_id += 1
        if name in TERMINAL_EVENTS:
            self.terminated = True
        return frame.encode("utf-8")

    def ping(self) -> bytes:
        """The heartbeat: an SSE comment, invisible to an ``EventSource``-style parser."""
        self._guard()
        return _PING
