"""Drive sync schedule — the one owner of the minutes the sync cron ticks on.

Spec `api-endpoints` §la-bitacora-publica-la-frecuencia-del-sincronizador.

WHY A PURE MODULE UNDER ``application/``
----------------------------------------
Two consumers need the same minutes: the arq cron that runs the sync
(``infrastructure/adapters/queue/worker_settings.py``) and the log endpoint
that tells the user how often it runs (``api/routers/drive_sync_events.py``).
The API MUST NOT import ``worker_settings``: that module imports ``arq`` and
the whole worker composition, which import-linter confines to the queue
package. So the constant lives here, with no dependency at all, and both sides
import it — a change to the schedule cannot leave the screen stating a
frequency the worker does not keep.

The rationale for WHICH minutes (offset five minutes from the janitor because
of ``max_jobs = 1``) lives next to the cron registration, where it constrains
the choice.
"""

from __future__ import annotations

DRIVE_SYNC_CRON_MINUTES: frozenset[int] = frozenset({5, 20, 35, 50})
"""Minutes past each hour on which the Drive sync cron runs."""


def drive_sync_is_scheduled(*, enabled: bool, sweep_dsn: str) -> bool:
    """Whether the cron actually does work: the policy flag AND the sweep DSN.

    Mirrors the two early returns of ``run_drive_sync``: with the flag off the
    tick is ``disabled``, and without ``DRIVE_SYNC_DATABASE_URL`` it is
    ``unconfigured``. Either way nothing syncs, so the screen says it is off.
    """
    return enabled and bool(sweep_dsn)
