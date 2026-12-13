"""ValkeyRateLimiter - ``RateLimitPort`` over fixed windows in Valkey/Redis.

One counter per (scope, org, subject, window, window-index). The window index is
``floor(now / seconds)`` and the key expires after ``seconds``, so a counter lives at most one
window past its last hit and a window needs no cleanup job. ``INCR`` + ``EXPIRE`` of every
window travel in ONE ``MULTI`` pipeline: a crash between the two cannot leave a counter
without a TTL.

Fixed windows allow a burst of up to 2x the limit across a boundary. That is accepted: the
limit bounds mass extraction by a stolen token, it is not a billing meter (design D21).

Keys carry ids only (``org_id``, ``subject_id``), never document names or paths.

The client is injected: the app reuses the Valkey connection pool it already owns for the
queue (``app.state.arq_pool``, an ``ArqRedis``, which IS a ``redis.asyncio.Redis``), so this
adds no connection and no setting.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Callable, Sequence

from redis.asyncio import Redis
from redis.exceptions import RedisError

from mobeats_kb.ports.rate_limit_port import (
    RateLimitDecision,
    RateLimiterUnavailableError,
    RateLimitPort,
    RateWindow,
)

#: Upper bound on one round trip. The limiter sits on the request path and is fail-open, so
#: waiting on a hung Valkey would turn a degraded dependency into a slow endpoint.
_DEFAULT_TIMEOUT_S = 0.5


class ValkeyRateLimiter(RateLimitPort):
    """Fixed-window counters in Valkey, one ``MULTI`` round trip per hit.

    Args:
        client: an async Redis/Valkey client (never closed by this adapter).
        clock: seconds since the epoch; injectable so a test controls window boundaries.
        timeout_s: the round trip budget; past it the adapter raises
            ``RateLimiterUnavailableError``.
    """

    def __init__(
        self,
        client: Redis,
        *,
        clock: Callable[[], float] = time.time,
        timeout_s: float = _DEFAULT_TIMEOUT_S,
    ) -> None:
        self._client = client
        self._clock = clock
        self._timeout_s = timeout_s

    async def hit(
        self,
        *,
        scope: str,
        org_id: str,
        subject_id: str,
        windows: Sequence[RateWindow],
    ) -> RateLimitDecision:
        now = self._clock()
        keys = [
            f"kb:ratelimit:{scope}:{org_id}:{subject_id}:{w.name}:{int(now // w.seconds)}"
            for w in windows
        ]
        try:
            counts = await asyncio.wait_for(self._count(keys, windows), timeout=self._timeout_s)
        except (RedisError, OSError, TimeoutError) as exc:
            raise RateLimiterUnavailableError(
                f"rate limiter backend failed: {type(exc).__name__}"
            ) from exc

        retry_after = 0
        for window, count in zip(windows, counts, strict=True):
            if count > window.limit:
                remaining = window.seconds - (now % window.seconds)
                retry_after = max(retry_after, math.ceil(remaining))
        if retry_after:
            return RateLimitDecision(allowed=False, retry_after_s=max(retry_after, 1))
        return RateLimitDecision(allowed=True, retry_after_s=0)

    async def _count(self, keys: Sequence[str], windows: Sequence[RateWindow]) -> list[int]:
        async with self._client.pipeline(transaction=True) as pipe:
            for key, window in zip(keys, windows, strict=True):
                pipe.incr(key)
                pipe.expire(key, window.seconds)
            results = await pipe.execute()
        # results alternate INCR, EXPIRE, INCR, EXPIRE, ...
        return [int(results[i]) for i in range(0, len(results), 2)]
