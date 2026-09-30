"""Unit: the shared admin-role audit line and revocation floor (spec `api-endpoints`).

Requirement ``la-linea-de-auditoria-de-cambio-de-rol-tiene-una-sola-forma-para-sus-tres-origenes``:
the three writers (``PUT /users/{id}/admin``, ``POST /users`` and the bootstrap
CLI) share ONE formatter and ONE floor, so they live in
``application/services/admin_role_audit.py`` and not in the router.

The audit line is read from the REAL root handler that ``configure_logging``
builds on ``sys.stdout`` (read through ``capsys``), never from ``caplog``:
``caplog`` installs its own level-0 handler, so an ``.info`` -> ``.debug``
demotion would still be captured and the test would survive it.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from mobeats_kb.application.services import admin_role_audit

if TYPE_CHECKING:
    from collections.abc import Iterator

_AUDIT_MARKER = "admin_role_changed:"


@pytest.mark.parametrize(
    ("clock", "expected"),
    [
        # A fraction rounds UP to the next whole second...
        (1_800_000_000.4, 1_800_000_001),
        # ...and an exact second still moves to the NEXT one: `floor(t) + 1`, not
        # `ceil(t)`. With `ceil`, a token issued in second X would pass a floor of X.
        (1_800_000_000.0, 1_800_000_001),
    ],
)
def test_revocation_floor_is_the_next_whole_second(
    monkeypatch: pytest.MonkeyPatch, clock: float, expected: int
) -> None:
    monkeypatch.setattr(admin_role_audit, "_app_clock", lambda: clock)

    floor = admin_role_audit.revocation_floor()

    assert floor == datetime.fromtimestamp(expected, tz=UTC), floor
    assert floor.tzinfo is not None
    assert floor.microsecond == 0


@pytest.fixture
def restore_root_logging() -> Iterator[None]:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        yield
    finally:
        from mobeats_kb.api.logging_config import _reset_log_configured_for_tests

        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
        _reset_log_configured_for_tests()


def _start_real_logging(capsys: pytest.CaptureFixture[str]) -> None:
    """Production ``configure_logging`` on the root logger, INSIDE the test body.

    Not in a fixture: ``configure_logging`` binds its handler to the
    ``sys.stdout`` of the moment, and pytest swaps a different capture stream in
    for the call phase than the one active during fixture setup. Configured in a
    fixture, the line goes to a stream ``capsys`` no longer reads (measured: the
    control passed in setup and the call saw ``[]``).
    """
    from mobeats_kb.api.logging_config import (
        _reset_log_configured_for_tests,
        configure_logging,
    )

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.WARNING)
    _reset_log_configured_for_tests()
    configure_logging("INFO")
    # Positive control: an empty capture must mean "not emitted", not "blind".
    logging.getLogger("mobeats_kb.audit").info("audit-capture-control")
    assert "audit-capture-control" in capsys.readouterr().out


@pytest.mark.usefixtures("restore_root_logging")
def test_audit_line_renders_absent_none_and_bootstrap_cli(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _start_real_logging(capsys)
    admin_role_audit.log_admin_role_change(
        org_id="org-1",
        actor_id=None,
        target_id="user-1",
        before_is_admin=None,
        after_is_admin=True,
        before_level_id=None,
        before_subarea_id=None,
        via="bootstrap_cli",
    )

    lines = [line for line in capsys.readouterr().out.splitlines() if _AUDIT_MARKER in line]
    assert len(lines) == 1, lines
    assert " INFO mobeats_kb.audit " in lines[0], lines[0]
    fields = dict(pair.split("=", 1) for pair in lines[0].split(_AUDIT_MARKER, 1)[1].split())
    assert fields == {
        "org_id": "org-1",
        "actor_id": "none",
        "target_id": "user-1",
        "before_is_admin": "absent",
        "after_is_admin": "true",
        "before_level_id": "none",
        "before_subarea_id": "none",
        "via": "bootstrap_cli",
    }
