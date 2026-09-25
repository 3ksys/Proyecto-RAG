"""Unit: the published Drive sync schedule (spec `api-endpoints`).

Requirement ``la-bitacora-publica-la-frecuencia-del-sincronizador``: the log
screen says how often the automatic sync runs, and ``enabled`` is true only
under the two conditions with which the cron actually does work. The cron side
of the "same constant" contract is pinned in ``test_drive_sync_worker.py``.
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.drive_sync_schedule import (
    DRIVE_SYNC_CRON_MINUTES,
    drive_sync_is_scheduled,
)


@pytest.mark.parametrize(
    ("enabled", "sweep_dsn", "expected"),
    [
        (True, "postgresql+asyncpg://sweep@db/kb", True),
        (True, "", False),
        (False, "postgresql+asyncpg://sweep@db/kb", False),
        (False, "", False),
    ],
)
def test_sync_schedule_enabled_requires_the_flag_and_the_sweep_dsn(
    enabled: bool, sweep_dsn: str, expected: bool
) -> None:
    """`enabled` es verdadero sólo con el flag encendido Y el DSN de barrido no vacío."""
    assert drive_sync_is_scheduled(enabled=enabled, sweep_dsn=sweep_dsn) is expected


def test_the_published_minutes_are_the_quarter_hours_offset_by_five() -> None:
    """The value the screen renders; the offset rationale lives in `worker_settings.py`."""
    assert sorted(DRIVE_SYNC_CRON_MINUTES) == [5, 20, 35, 50]
