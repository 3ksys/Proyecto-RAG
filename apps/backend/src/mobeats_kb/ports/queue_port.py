"""QueuePort - abstract interface for async task queuing.

Adapter: Arq (async, Redis-backed). See ADR-008.
"""

from __future__ import annotations

import abc
from typing import Any


class QueuePort(abc.ABC):
    """Abstract interface for enqueueing background tasks."""

    @abc.abstractmethod
    async def enqueue(
        self,
        task_name: str,
        payload: dict[str, Any],
        queue: str = "default",
    ) -> str:
        """Enqueue a background task and return the job ID."""
        ...

    @abc.abstractmethod
    async def get_status(self, job_id: str) -> dict[str, Any]:
        """Get the current status of a queued job."""
        ...

    @abc.abstractmethod
    async def depth(self, queue: str = "default") -> int:
        """How many jobs are WAITING in ``queue`` — not how many exist.

        Added for D16 (drive-shared-drive-sync): the Drive sync caps the
        IN-FLIGHT queue depth rather than what one run dispatches, because a
        per-run ceiling bounds nothing when runs pile up — the next tick just
        adds more on top of a queue that never drained, and the janitor's
        staleness window catches healthy sources (R5).

        It is deliberately ABSTRACT rather than a concrete default: a default
        returning 0 would silently switch that ceiling off in any adapter that
        forgot to implement it, and "the queue is empty" is exactly the answer
        that makes the guard invisible when it fails.

        The quantity is the BACKLOG: jobs already picked up by a worker are not
        counted. That is the right one — the wait a newly enqueued job faces is
        produced by the jobs ahead of it that have not started, and jobs in
        progress are bounded by the worker's ``max_jobs`` (1 here).
        """
        ...
