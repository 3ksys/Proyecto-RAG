"""RateLimitPort - fixed-window request counting per (org, subject), outside the process.

First rate limiter of the backend (inventario-documentos-por-cliente, D21). It exists to bound
how much a stolen token can drain through ``GET /sources/{id}/download``; the real control is
auth + RBAC, so a limiter that cannot be reached is NOT a reason to refuse the request: the
caller treats ``RateLimiterUnavailableError`` as "degraded, let it through" and says so in
telemetry.

Hexagonal rule: no redis/valkey import here. The adapter is
``infrastructure/adapters/cache/valkey_rate_limiter.py``.
"""

from __future__ import annotations

import abc
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class RateWindow:
    """One fixed window: at most ``limit`` hits per ``seconds``.

    Attributes:
        name: short label that is part of the counter key (``minute``, ``hour``).
        limit: hits allowed inside one window (>= 1).
        seconds: window length in seconds (>= 1).
    """

    name: str
    limit: int
    seconds: int


@dataclass(frozen=True)
class RateLimitDecision:
    """The outcome of counting one hit.

    Attributes:
        allowed: ``False`` once ANY window is over its limit.
        retry_after_s: whole seconds until the denying window closes (the longest one when
            several deny); ``0`` when ``allowed``. Always >= 1 when denied.
    """

    allowed: bool
    retry_after_s: int


class RateLimiterUnavailableError(Exception):
    """The counting backend could not be reached or did not answer in time."""


class RateLimitPort(abc.ABC):
    """Count a hit against every window of a (scope, org, subject) key."""

    @abc.abstractmethod
    async def hit(
        self,
        *,
        scope: str,
        org_id: str,
        subject_id: str,
        windows: Sequence[RateWindow],
    ) -> RateLimitDecision:
        """Count ONE hit in every window and report whether the caller is over any limit.

        A denied hit is still counted (the caller is already blocked for the rest of the
        window, and a flood does not get cheaper by being refused).

        Raises:
            RateLimiterUnavailableError: the backend failed or timed out. The caller decides
                whether to fail open; this port never decides it.
        """
        ...
