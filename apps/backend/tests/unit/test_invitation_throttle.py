"""Invitation resend throttle, pure part (usuarios-invitacion-y-borrado, D4).

Spec: ``user-invitations`` §el-reenvio-se-limita-por-ventana-deslizante.

Boundaries mirror the claim SQL of D4 exactly, because the 429's ``retry_after`` is
computed here over the row the claim refused:

- cooldown: claimable when ``last_sent_at <= now - 60 s`` (60 s is ALLOWED).
- window: a send counts while ``sent_at > now - 24 h`` (exactly 24 h ago no longer
  counts); claimable while fewer than 5 count.

Each window fixture carries a send from 25 MINUTES ago, so a ``24 hours`` ->
``24 minutes`` mutant changes the answer instead of passing by coincidence.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from mobeats_kb.application.services.invitation_throttle import (
    retry_after,
    sends_after_claim,
)
from mobeats_kb.application.services.user_management_errors import UserManagementErrorCode

NOW = datetime(2026, 10, 23, 12, 0, 0, tzinfo=UTC)


def _ago(**delta: float) -> datetime:
    return NOW - timedelta(**delta)


def test_retry_after_returns_cooldown_within_60_seconds() -> None:
    assert retry_after(NOW, _ago(seconds=59), [_ago(seconds=59)]) == (
        UserManagementErrorCode.INVITATION_COOLDOWN,
        1,
    )
    assert retry_after(NOW, _ago(seconds=10), [_ago(seconds=10)]) == (
        UserManagementErrorCode.INVITATION_COOLDOWN,
        50,
    )
    # A fractional remainder rounds UP: retrying after the floor would be refused.
    assert retry_after(NOW, _ago(seconds=10.5), [_ago(seconds=10.5)]) == (
        UserManagementErrorCode.INVITATION_COOLDOWN,
        50,
    )


def test_retry_after_allows_a_send_at_exactly_60_seconds() -> None:
    assert retry_after(NOW, _ago(seconds=60), [_ago(seconds=60)]) is None
    assert retry_after(NOW, _ago(seconds=61), [_ago(seconds=61)]) is None
    assert retry_after(NOW, None, []) is None


def test_retry_after_returns_daily_limit_at_five_sends_in_24_hours() -> None:
    four = [_ago(hours=23), _ago(hours=12), _ago(hours=3), _ago(minutes=25)]
    five = [*four, _ago(seconds=90)]

    # The oldest counted send (23 h ago) leaves the window in 1 h.
    assert retry_after(NOW, _ago(seconds=90), five) == (
        UserManagementErrorCode.INVITATION_DAILY_LIMIT,
        3600,
    )
    # Four counted sends: the fifth is still allowed (`< 5`, not `<= 5`).
    assert retry_after(NOW, _ago(seconds=90), [*four[1:], _ago(seconds=90)]) is None


def test_retry_after_reports_the_longer_wait_when_both_limits_apply() -> None:
    """Retrying after the shorter wait would be refused again by the other limit."""
    five = [_ago(hours=23, minutes=59, seconds=50), _ago(hours=12), _ago(hours=3), _ago(minutes=25)]

    # Cooldown 50 s vs. window 10 s -> cooldown.
    assert retry_after(NOW, _ago(seconds=10), [*five, _ago(seconds=10)]) == (
        UserManagementErrorCode.INVITATION_COOLDOWN,
        50,
    )
    # Cooldown 50 s vs. window 1 h -> daily limit.
    five[0] = _ago(hours=23)
    assert retry_after(NOW, _ago(seconds=10), [*five, _ago(seconds=10)]) == (
        UserManagementErrorCode.INVITATION_DAILY_LIMIT,
        3600,
    )


def test_retry_after_forgets_sends_older_than_24_hours() -> None:
    sends = [
        _ago(hours=24, seconds=1),
        _ago(hours=24),
        _ago(hours=5),
        _ago(minutes=25),
        _ago(seconds=61),
    ]

    # Only three sends are inside the window: allowed.
    assert retry_after(NOW, _ago(seconds=61), sends) is None
    # The claim keeps the sends of the last 24 h, oldest first, plus the new one.
    assert sends_after_claim(NOW, list(reversed(sends))) == (
        _ago(hours=5),
        _ago(minutes=25),
        _ago(seconds=61),
        NOW,
    )
