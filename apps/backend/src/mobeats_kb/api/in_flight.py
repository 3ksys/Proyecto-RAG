"""Turns in flight: producer tasks that outlive the HTTP response (design D4).

Spec: query-streaming §una-desconexion-del-cliente-no-pierde-el-turno

WHY A REGISTRY AT ALL
---------------------
The producer of a turn (T1 retrieval + generation, T2 writes) runs in its own
``asyncio`` task, NOT inside the response: Starlette cancels the response's
iterator when the client disconnects, and a producer that lived inside it would
roll back T2 and lose a turn the user already paid for. A task created with
``asyncio.create_task`` is only WEAKLY referenced by the event loop, so a
fire-and-forget producer can be garbage-collected mid-flight; ``InFlightTurns``
holds the STRONG reference until the task finishes, and is what the lifespan
drains on shutdown.

``TurnChannel`` is the producer -> response pipe. It is UNBOUNDED on purpose
(memory is bounded by the size of one answer), and once the consumer is gone it
is ``detached``: the producer keeps working and persisting, and stops enqueueing.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Coroutine
from typing import Any, Literal

logger = logging.getLogger("mobeats_kb.api.in_flight")


#: One frame waiting to be encoded: ``(event name, JSON-able data)``.
StreamItem = tuple[str, dict[str, Any]]

#: ``shutdown``: the lifespan drain cancelled the turn before T2 -- it is LOST.
StreamOutcome = Literal["completed", "error", "disconnected", "shutdown"]

#: Seconds a turn may still need AFTER its ceiling (``turn_max_duration_s``): T2
#: (INSERT + touch + COMMIT) and handing the terminal frame to the client.
TURN_T2_MARGIN_S = 10.0


def shutdown_drain_grace_s(turn_max_duration_s: float) -> float:
    """How long the lifespan drain waits: a WHOLE turn plus its T2 (RESILIENCE-002).

    A turn that started just before SIGTERM ends, at the latest, at its ceiling
    plus T2, so this grace never cancels a turn the ceiling still lets finish.
    Derived, never a second hand-written number: the api pod's budget
    (``--timeout-graceful-shutdown`` in the Dockerfile and
    ``terminationGracePeriodSeconds`` in the chart) is sized above it for the
    longest ceiling the settings accept, and ``tests/unit/test_shutdown_budget.py``
    pins the relation.
    """
    return turn_max_duration_s + TURN_T2_MARGIN_S


_OUTCOME_BY_TERMINAL: dict[str | None, StreamOutcome] = {
    "final": "completed",
    "error": "error",
    None: "disconnected",
}


class InFlightTurns:
    """Strong references to the producer tasks of every turn still running."""

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[Any]] = set()

    def __len__(self) -> int:
        return len(self._tasks)

    def spawn(self, coro: Coroutine[Any, Any, Any]) -> asyncio.Task[Any]:
        """Start ``coro`` as a task the HTTP request does NOT own."""
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def drain(self, grace_s: float) -> None:
        """Wait up to ``grace_s`` seconds for every turn; cancel what is left.

        A cancelled turn is LOST, and that loss is declared (design D4): the same
        thing a SIGTERM did to ``/query`` before this change.
        """
        pending = set(self._tasks)
        if not pending:
            return
        _, still_running = await asyncio.wait(pending, timeout=grace_s)
        for task in still_running:
            logger.warning("shutdown: cancelling a turn still in flight after %.1fs", grace_s)
            task.cancel()
        for task in still_running:
            with contextlib.suppress(BaseException):
                await task


class TurnChannel:
    """The producer -> SSE response pipe of ONE streamed turn."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[StreamItem] = asyncio.Queue()
        self.detached = False
        self.first_delta_sent_at: float | None = None
        self._delivered: str | None = None
        self._consumer_done = asyncio.Event()

    def put(self, name: str, data: dict[str, Any]) -> None:
        """Enqueue one frame; a no-op once the client is gone."""
        if not self.detached:
            self._queue.put_nowait((name, data))

    async def next_item(self, wait_s: float) -> StreamItem | None:
        """The next frame, or ``None`` after ``wait_s`` seconds of silence (a heartbeat)."""
        try:
            return await asyncio.wait_for(self._queue.get(), wait_s)
        except TimeoutError:
            return None

    def frame_sent(self, name: str | None) -> None:
        """The response handed ``name`` to the server (``None`` = a ping)."""
        if name == "delta" and self.first_delta_sent_at is None:
            self.first_delta_sent_at = time.perf_counter()
        if name in ("final", "error"):
            self._delivered = name

    def consumer_finished(self) -> None:
        """The response iterator ended: after its terminal, or because the client left."""
        if self._delivered is None:
            self.detached = True
        self._consumer_done.set()

    async def outcome(self, grace_s: float) -> StreamOutcome:
        """How the stream ended for the client, waiting at most ``grace_s`` for the response.

        A response whose iterator never started (client gone before the first
        byte) never calls ``consumer_finished``; the bounded wait turns that into
        ``disconnected`` instead of a producer that never ends its span.
        """
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._consumer_done.wait(), grace_s)
        if not self._consumer_done.is_set():
            self.detached = True
        return _OUTCOME_BY_TERMINAL[self._delivered]
