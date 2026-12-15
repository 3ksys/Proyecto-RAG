"""Unit tests for the Valkey fixed-window rate limiter (B4, unit 4.4).

Spec: ``source-download §limite-de-tasa-por-usuario-en-valkey``. Design D21.

Driven against ``fakeredis`` (a real Redis protocol implementation in process), so the
counting and the key shape are the REAL ones; only the network is absent. The route-level
scenarios (429 body, ``Retry-After`` header, fail-open at the endpoint) live with the route
in ``test_source_download_route.py``.
"""

from __future__ import annotations

import fakeredis.aioredis
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from mobeats_kb.api.settings import Settings
from mobeats_kb.infrastructure.adapters.cache.valkey_rate_limiter import ValkeyRateLimiter
from mobeats_kb.ports.rate_limit_port import (
    RateLimiterUnavailableError,
    RateLimitPort,
    RateWindow,
)

#: 20 s past a minute boundary AND 20 s past an hour boundary (997_200 = 277 * 3600), so the
#: minute window closes in 40 s and the hour window in 3580 s, whatever the test adds below.
_BASE = 997_220.0

_MINUTE = RateWindow(name="minute", limit=30, seconds=60)
_HOUR = RateWindow(name="hour", limit=300, seconds=3600)


class _Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _limiter(clock: _Clock | None = None) -> tuple[ValkeyRateLimiter, fakeredis.aioredis.FakeRedis]:
    client = fakeredis.aioredis.FakeRedis()
    return ValkeyRateLimiter(client, clock=clock or _Clock(_BASE)), client


async def _hit(limiter: RateLimitPort, *, org: str = "org-1", user: str = "u-1"):  # type: ignore[no-untyped-def]
    return await limiter.hit(
        scope="source_download", org_id=org, subject_id=user, windows=(_MINUTE, _HOUR)
    )


async def test_the_31st_hit_of_the_minute_is_denied_with_a_positive_retry_after() -> None:
    limiter, _client = _limiter(_Clock(_BASE))

    for n in range(30):
        decision = await _hit(limiter)
        assert decision.allowed is True, f"hit {n + 1} of 30 must pass"

    denied = await _hit(limiter)

    assert denied.allowed is False
    # 20 s into a 60 s window: it closes in 40 s.
    assert denied.retry_after_s == 40
    assert isinstance(denied.retry_after_s, int)


async def test_the_hour_window_denies_independently_of_the_minute() -> None:
    clock = _Clock(_BASE)
    limiter, _client = _limiter(clock)

    # 300 hits spread over distinct minutes: the minute counter never passes 30.
    for n in range(300):
        clock.now = _BASE + (n // 20) * 60
        assert (await _hit(limiter)).allowed is True, f"hit {n + 1}"

    clock.now = _BASE + 15 * 60
    denied = await _hit(limiter)

    assert denied.allowed is False
    assert denied.retry_after_s > 60, "the hour window, not the minute one, is what denies"


async def test_the_window_rolls_over() -> None:
    clock = _Clock(_BASE)
    limiter, _client = _limiter(clock)
    for _ in range(31):
        await _hit(limiter)
    assert (await _hit(limiter)).allowed is False

    clock.now += 61  # next minute window

    assert (await _hit(limiter)).allowed is True


async def test_the_limit_is_keyed_by_org_and_by_user() -> None:
    limiter, client = _limiter()
    for _ in range(31):
        await _hit(limiter, org="org-1", user="u-1")
    assert (await _hit(limiter, org="org-1", user="u-1")).allowed is False

    # Same org, other user: unaffected.
    assert (await _hit(limiter, org="org-1", user="u-2")).allowed is True
    # Same user id, other org: unaffected (a user id is only unique within its org's keys).
    assert (await _hit(limiter, org="org-2", user="u-1")).allowed is True

    keys = {k.decode() for k in await client.keys("*")}
    assert any("org-1" in k and "u-1" in k for k in keys)
    assert any("org-1" in k and "u-2" in k for k in keys)
    assert any("org-2" in k and "u-1" in k for k in keys)


async def test_every_counter_expires() -> None:
    """A counter without a TTL would live forever: the keyspace must clean itself."""
    limiter, client = _limiter()
    await _hit(limiter)

    for key in await client.keys("*"):
        assert await client.ttl(key) > 0, f"{key!r} has no TTL"


async def test_the_limiter_signals_unavailable_when_valkey_fails() -> None:
    class _Down:
        def pipeline(self, *_a, **_k):  # type: ignore[no-untyped-def]
            raise RedisConnectionError("valkey down")

    limiter = ValkeyRateLimiter(_Down(), clock=_Clock(_BASE))  # type: ignore[arg-type]

    with pytest.raises(RateLimiterUnavailableError):
        await _hit(limiter)


async def test_the_limiter_signals_unavailable_when_valkey_hangs() -> None:
    import asyncio

    class _Hanging:
        def pipeline(self, *_a, **_k):  # type: ignore[no-untyped-def]
            return self

        def incr(self, *_a, **_k):  # type: ignore[no-untyped-def]
            return self

        def expire(self, *_a, **_k):  # type: ignore[no-untyped-def]
            return self

        async def __aenter__(self):  # type: ignore[no-untyped-def]
            return self

        async def __aexit__(self, *_a):  # type: ignore[no-untyped-def]
            return False

        async def execute(self):  # type: ignore[no-untyped-def]
            await asyncio.sleep(30)

    limiter = ValkeyRateLimiter(_Hanging(), clock=_Clock(_BASE), timeout_s=0.05)  # type: ignore[arg-type]

    with pytest.raises(RateLimiterUnavailableError):
        await _hit(limiter)


def test_the_limits_are_configurable_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()
    base = get_settings()
    assert base.source_download_limit_per_minute == 30
    assert base.source_download_limit_per_hour == 300

    monkeypatch.setenv("SOURCE_DOWNLOAD_LIMIT_PER_MINUTE", "5")
    monkeypatch.setenv("SOURCE_DOWNLOAD_LIMIT_PER_HOUR", "50")
    get_settings.cache_clear()
    try:
        tuned = get_settings()
        assert tuned.source_download_limit_per_minute == 5
        assert tuned.source_download_limit_per_hour == 50
    finally:
        get_settings.cache_clear()


def test_a_non_positive_limit_is_rejected_at_boot(monkeypatch: pytest.MonkeyPatch) -> None:
    """``0`` would deny every download of every user; it must stop the pod, not the users."""
    from mobeats_kb.api.settings import get_settings

    monkeypatch.setenv("SOURCE_DOWNLOAD_LIMIT_PER_MINUTE", "0")
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError):
            Settings()  # type: ignore[call-arg]
    finally:
        get_settings.cache_clear()
