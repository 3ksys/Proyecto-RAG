"""Retry a `failed` source: one use case for the endpoint and the operator command.

Spec: ``ingestion-pipeline`` §reintento-de-fuente-fallida-con-lista-cerrada-de-codigos,
used by ``api-endpoints`` §post-retry-reencola-una-fuente-fallida-reintentable and by
``infrastructure/ops/reenqueue_failed_sources.py``.

FLOW
----
1. Read the candidate (``find_retry_candidate``), writing nothing. No row -> not found
   (the endpoint's 404). Not ``failed``, or a failure code outside
   ``RETRYABLE_FAILURE_CODES`` -> refused, still without a single write (409).
2. Flip it ``failed -> queued`` CONDITIONALLY (``requeue_failed``). ``None`` means the
   row stopped being a live ``failed`` source of that collection since the read: the
   race is lost -> refused.
3. Race guard: the flip returns the diagnostic it REMOVED, which may differ from the one
   read in step 1 if another actor failed the source again in between. That one is
   re-classified; if it is not retryable, the diagnostic is restored and the retry is
   refused. Steps 2-3 share one transaction, committed BEFORE the enqueue — the worker
   (or an inline test queue) must see ``queued``.
4. Enqueue the ingest job with the payload rebuilt from the row (the one upload and the
   Drive sync send). If the enqueue fails, put the source back to ``failed`` with its
   PREVIOUS diagnostic in a new transaction and report the failure.

TRANSACTIONS WITHOUT INFRASTRUCTURE
-----------------------------------
``SourceRepositoryPort`` runs inside a transaction its caller owns. This use case needs
several, in a fixed order, so it receives a ``repository_scope``: a callable returning an
async context manager that opens one transaction (tenant context already set), yields a
repository bound to it, commits on a clean exit and rolls back on an exception. The
composition root (the router, the command) builds it; nothing here imports SQLAlchemy.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any, Protocol

from mobeats_kb.application.services.failure_codes import failure_code, is_retryable
from mobeats_kb.ports.source_repository_port import RequeuedSource, SourceRepositoryPort

logger = logging.getLogger(__name__)

#: The job every source is ingested by — the same one upload and the Drive sync enqueue.
INGEST_TASK = "ingest_source"

RepositoryScope = Callable[[], AbstractAsyncContextManager[SourceRepositoryPort]]


class IngestJobQueue(Protocol):
    """The one ``QueuePort`` method a retry needs; ``QueuePort`` satisfies it."""

    async def enqueue(
        self, task_name: str, payload: dict[str, Any], queue: str = "default"
    ) -> str: ...


class SourceNotFoundError(Exception):
    """No live source with that id in that collection (absent, deleted, foreign)."""


class SourceNotRetryableError(Exception):
    """The source exists but may not be retried: not ``failed``, or a non-retryable code.

    ``status`` is the status that made it ineligible (``failed`` when the code did);
    ``failure_code`` is the classified code when the source is ``failed``, else ``None``.
    """

    def __init__(self, *, status: str, failure_code: str | None) -> None:
        self.status = status
        self.failure_code = failure_code
        if status != "failed":
            reason = f"status is {status}, not failed"
        else:
            reason = f"failure code {failure_code} is not retryable"
        super().__init__(reason)
        self.reason = reason


class RetryEnqueueError(Exception):
    """The flip was committed but the enqueue failed; the source was put back to failed."""


@dataclass(frozen=True)
class RetryAccepted:
    source_id: str
    job_id: str
    previous_failure_code: str | None


def build_ingest_payload(source: RequeuedSource) -> dict[str, Any]:
    """The payload upload and the Drive sync enqueue, rebuilt from the stored row.

    The stored diagnostic (``config.error``) is not part of the original payload, so it
    is left out even if a caller hands in a config that still carries it.
    """
    return {
        "org_id": source.org_id,
        "project_ids": [source.collection_id],
        "source_id": source.id,
        "source_type": source.source_type,
        "config": {k: v for k, v in source.config.items() if k != "error"},
        "storage_key": source.storage_key,
    }


class RetryFailedSourceUseCase:
    def __init__(self, *, repository_scope: RepositoryScope, queue: IngestJobQueue) -> None:
        self._scope = repository_scope
        self._queue = queue

    async def execute(self, *, collection_id: str, source_id: str) -> RetryAccepted:
        """Retry one source; see the module docstring for the flow and the errors."""
        async with self._scope() as repo:
            candidate = await repo.find_retry_candidate(source_id, collection_id)
        if candidate is None:
            raise SourceNotFoundError(source_id)
        if candidate.status != "failed":
            raise SourceNotRetryableError(status=candidate.status, failure_code=None)
        read_code = failure_code(candidate.status, candidate.diagnostic)
        if not is_retryable(read_code):
            raise SourceNotRetryableError(status="failed", failure_code=read_code)

        async with self._scope() as repo:
            requeued = await repo.requeue_failed(candidate.id, collection_id)
            if requeued is not None:
                previous_code = failure_code("failed", requeued.previous_diagnostic)
                if not is_retryable(previous_code):
                    await repo.restore_failed(requeued.id, requeued.previous_diagnostic)
        # Committed: from here on the row is `queued` (or restored, below).
        if requeued is None:
            # Lost the race: the row is no longer a live `failed` source of this
            # collection. Same answer as "not failed" — nothing was written.
            raise SourceNotRetryableError(status="not failed at write time", failure_code=None)
        if not is_retryable(previous_code):
            raise SourceNotRetryableError(status="failed", failure_code=previous_code)

        try:
            job_id = await self._queue.enqueue(INGEST_TASK, build_ingest_payload(requeued))
        except Exception as exc:
            async with self._scope() as repo:
                await repo.restore_failed(requeued.id, requeued.previous_diagnostic)
            raise RetryEnqueueError(
                f"enqueue failed for source {requeued.id}; restored to failed"
            ) from exc

        # The audit line (api-endpoints §post-retry): ids and the previous CODE only —
        # never the raw diagnostic, the document name or anything from `config`.
        logger.info(
            "retry_failed_source: accepted org_id=%s collection_id=%s source_id=%s "
            "previous_failure_code=%s job_id=%s",
            requeued.org_id,
            requeued.collection_id,
            requeued.id,
            previous_code,
            job_id,
        )
        return RetryAccepted(
            source_id=requeued.id, job_id=job_id, previous_failure_code=previous_code
        )
