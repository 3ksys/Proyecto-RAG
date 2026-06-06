"""arq worker entrypoint for the Mobeats Knowledge Platform worker pod.

The Helm chart (charts/mobeats-kb/templates/worker-deployment.yaml:25)
points to this module as:
    mobeats_kb.infrastructure.workers.main.WorkerSettings

This module re-exports WorkerSettings from the adapter package so the chart
does not need to know the internal adapter path. WorkerSettings itself lives
in infrastructure/adapters/queue/worker_settings.py — arq is only imported
inside that package (import-linter boundary, ADR-019).

Do NOT move WorkerSettings here — keep it in adapters/queue/ so the
hexagonal boundary is maintained.
"""

from __future__ import annotations

from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings

__all__ = ["WorkerSettings"]
