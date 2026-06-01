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
