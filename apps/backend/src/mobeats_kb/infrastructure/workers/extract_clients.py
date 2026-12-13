"""``extract_source_clients`` worker body (design D6, D7, D11).

The arq job in ``adapters/queue/worker_settings.py`` is only the registration and the
arq boundary; this module composes the use case from the worker ``ctx`` and decides what
the job reports.

``ctx`` keys: ``fast_llm`` (the cheap tool-calling model, set by ``_worker_startup``) and
either ``client_catalog`` (a ready ``ClientCatalogRepositoryPort``; tests inject one) or
``engine`` (the app-role ``AsyncEngine`` the repository is built on).

RETRY, THE SAME WAY INGESTION DOES IT
-------------------------------------
Only an unavailable LLM is retried. This module cannot raise ``arq.Retry`` (``arq`` may only
be imported inside ``infrastructure/adapters/queue/``), so it raises its own
``ClientExtractionRetryRequested`` and ``worker_settings`` translates it. Every other
outcome returns normally: ``done``, ``skipped`` and the two terminal failures (the failure is
the ``client_extractions`` row, not a dead-letter entry). An unexpected exception propagates
and, like every non-retry exception, is final after one attempt.
"""

from __future__ import annotations

import logging
from typing import Any

from mobeats_kb.application.use_cases.extract_source_clients import (
    DEFAULT_LLM_TIMEOUT_S,
    OUTCOME_RETRYABLE,
    ExtractSourceClientsUseCase,
)

logger = logging.getLogger("mobeats_kb.worker.extract_clients")

#: The arq function name. arq resolves jobs BY NAME: this is the contract between the ingest
#: hook (which enqueues it) and ``WorkerSettings.functions`` (which registers it).
EXTRACT_CLIENTS_TASK = "extract_source_clients"


class ClientExtractionRetryRequested(Exception):
    """The extraction asks the queue to run it again after ``defer_seconds``.

    Not ``arq.Retry`` for the same reason as ``IngestRetryRequested``: the arq import
    boundary. ``worker_settings._extract_source_clients_impl`` translates it.
    """

    def __init__(self, defer_seconds: int) -> None:
        super().__init__(f"client extraction retry requested in {defer_seconds}s")
        self.defer_seconds = defer_seconds


def build_catalog(ctx: dict[str, Any]) -> Any:
    catalog = ctx.get("client_catalog")
    if catalog is not None:
        return catalog
    engine = ctx.get("engine")
    if engine is None:
        raise RuntimeError(
            "run_extract_source_clients: neither ctx['client_catalog'] nor ctx['engine'] is set — "
            "worker startup must set ctx['engine']. Check _worker_startup."
        )
    from mobeats_kb.infrastructure.persistence.postgres.client_catalog_repository import (
        PostgresClientCatalogRepository,
    )

    return PostgresClientCatalogRepository(engine)


async def run_extract_source_clients(
    ctx: dict[str, Any],
    *,
    org_id: str,
    source_id: str,
    job_try: int = 1,
    max_tries: int = 1,
    enabled: bool = True,
    llm_timeout_s: float = DEFAULT_LLM_TIMEOUT_S,
) -> dict[str, Any]:
    """Run one extraction for a source; see the module docstring for what it raises."""
    if not org_id:
        raise ValueError("run_extract_source_clients: org_id is required")
    if not enabled:
        logger.info("client extraction disabled (CLIENT_EXTRACTION_ENABLED=false): skipped")
        return {"status": "skipped", "source_id": source_id, "org_id": org_id}

    fast_llm = ctx.get("fast_llm")
    if fast_llm is None:
        raise RuntimeError(
            "run_extract_source_clients: ctx['fast_llm'] is None — "
            "worker startup must set it. Check _worker_startup."
        )
    use_case = ExtractSourceClientsUseCase(
        catalog=build_catalog(ctx), llm=fast_llm, llm_timeout_s=llm_timeout_s
    )
    result = await use_case.execute(
        org_id=org_id, source_id=source_id, job_try=job_try, max_tries=max_tries
    )
    if result.outcome == OUTCOME_RETRYABLE and result.retry_defer_seconds is not None:
        logger.warning(
            "client extraction: LLM unavailable, retry requested: org_id=%s source_id=%s "
            "try=%d/%d defer=%ds",
            org_id,
            source_id,
            job_try,
            max_tries,
            result.retry_defer_seconds,
        )
        raise ClientExtractionRetryRequested(result.retry_defer_seconds)
    logger.info(
        "client extraction %s: org_id=%s source_id=%s accepted=%d rejected=%d",
        result.outcome,
        org_id,
        source_id,
        result.accepted,
        result.rejected,
    )
    return {
        "status": result.outcome,
        "source_id": source_id,
        "org_id": org_id,
        "accepted": result.accepted,
        "rejected": result.rejected,
    }
