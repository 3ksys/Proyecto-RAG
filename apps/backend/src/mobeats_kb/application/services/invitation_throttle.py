"""Invitation resend throttle, pure part (usuarios-invitacion-y-borrado, D4).

Spec: ``user-invitations`` §el-reenvio-se-limita-por-ventana-deslizante.

The AUTHORITATIVE check is the claim SQL of D4 — one conditional ``UPDATE`` on the
locked row, so two concurrent resends claim exactly once. These functions encode the
SAME boundaries. Only ``retry_after`` runs at request time: it answers what the SQL
cannot, how long the caller must wait when the claim was refused (the 429's
``retry_after_seconds`` and ``Retry-After``). Which sends a claim keeps is decided
by the SQL itself, which prunes the list in the same ``UPDATE``;
``sends_after_claim`` is NOT called by the request path — it is the pure reference
of that prune, pinned by its unit test. Any change to a boundary here MUST be
mirrored in the SQL, and the reverse.

Boundaries:

- cooldown: claimable when ``last_sent_at <= now - 60 s``; exactly 60 s is allowed.
- window: a send counts while ``sent_at > now - 24 h``; claimable while fewer than
  ``5`` count. Failed sends count too (D4: the limit is anti-abuse).

``now`` comes from the app clock, like ``revocation_floor``, never from Postgres.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from mobeats_kb.application.services.user_management_errors import UserManagementErrorCode

INVITATION_COOLDOWN = timedelta(seconds=60)
INVITATION_WINDOW = timedelta(hours=24)
INVITATION_MAX_SENDS_PER_WINDOW = 5

#: The app clock every invitation instant comes from: the claim's ``:now``, the
#: ``Retry-After`` wait and ``sends_last_24h`` of ``GET /users``. Read on every call,
#: never captured as a default, so tests freeze it with ``monkeypatch.setattr``.
_app_clock: Callable[[], float] = time.time


def invitation_now() -> datetime:
    """The current instant of the app clock, in UTC (never Postgres ``now()``)."""
    return datetime.fromtimestamp(_app_clock(), tz=UTC)


def sends_in_window(now: datetime, recent_sends: Sequence[datetime]) -> int:
    """How many sends still count at ``now`` (``sends_last_24h`` of ``GET /users``)."""
    return len(_sends_in_window(now, recent_sends))


def _sends_in_window(now: datetime, recent_sends: Sequence[datetime]) -> list[datetime]:
    return sorted(s for s in recent_sends if s > now - INVITATION_WINDOW)


def _whole_seconds_until(now: datetime, moment: datetime) -> int:
    """Seconds to wait until ``moment``, rounded UP: retrying at the floor is refused."""
    return max(1, math.ceil((moment - now).total_seconds()))


def sends_after_claim(now: datetime, recent_sends: Sequence[datetime]) -> tuple[datetime, ...]:
    """The send list a claim at ``now`` leaves: the last 24 h, oldest first, plus ``now``.

    Reference only: the claim SQL (``api/user_invitations.py``) does this prune itself.
    """
    return (*_sends_in_window(now, recent_sends), now)


def retry_after(
    now: datetime, last_sent_at: datetime | None, recent_sends: Sequence[datetime]
) -> tuple[UserManagementErrorCode, int] | None:
    """``None`` when a send at ``now`` is allowed; otherwise the limit and the wait.

    When BOTH limits refuse, the longer wait wins (ties go to the daily limit):
    retrying after the shorter one would be refused again by the other.
    """
    refusals: list[tuple[int, UserManagementErrorCode]] = []

    window = _sends_in_window(now, recent_sends)
    if len(window) >= INVITATION_MAX_SENDS_PER_WINDOW:
        frees_at = window[-INVITATION_MAX_SENDS_PER_WINDOW] + INVITATION_WINDOW
        refusals.append(
            (_whole_seconds_until(now, frees_at), UserManagementErrorCode.INVITATION_DAILY_LIMIT)
        )

    if last_sent_at is not None and last_sent_at > now - INVITATION_COOLDOWN:
        refusals.append(
            (
                _whole_seconds_until(now, last_sent_at + INVITATION_COOLDOWN),
                UserManagementErrorCode.INVITATION_COOLDOWN,
            )
        )

    if not refusals:
        return None
    seconds, code = max(refusals, key=lambda refusal: refusal[0])
    return code, seconds
