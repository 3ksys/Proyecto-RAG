"""Unit tests for ValkeyBlacklistAdapter (Fase 3 — Strict TDD, RED first).

Covers the ``add``/``is_revoked`` methods of the BLACKLIST adapter (NOT
``revoke``, which lives on ``AuthPort`` and is tested in Fase 4). Backed by
``fakeredis.aioredis`` for the happy path + TTL, and a fake client that raises
``ConnectionError`` for the FAIL-CLOSED scenario (the critical R2 mitigation).

Traces to spec ``jwt-revocation``:
- §insercion-en-blacklist-con-ttl       → test_add_sets_key_with_ttl,
                                           test_add_expired_token_no_insert,
                                           test_add_key_has_correct_prefix
- §consulta-de-blacklist-en-verify-token → test_is_revoked_true_when_present,
                                           test_non_revoked_token_passes_blacklist_check
- §fail-closed-ante-valkey-no-disponible → test_valkey_unavailable_fail_closed,
                                           test_valkey_unavailable_add_raises
"""

from __future__ import annotations

import time

import fakeredis.aioredis
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError
from redis.exceptions import TimeoutError as RedisTimeoutError

from mobeats_kb.infrastructure.adapters.auth.exceptions import BlacklistUnavailableError
from mobeats_kb.infrastructure.adapters.auth.valkey_blacklist_adapter import (
    ValkeyBlacklistAdapter,
)

_PREFIX = "jwt:blacklist:"


@pytest.fixture
def fake_redis() -> fakeredis.aioredis.FakeRedis:
    """An in-memory async fake of Valkey/Redis (happy path + TTL)."""
    return fakeredis.aioredis.FakeRedis(decode_responses=True)


@pytest.fixture
def adapter(fake_redis: fakeredis.aioredis.FakeRedis) -> ValkeyBlacklistAdapter:
    """Adapter wired to the in-memory fake."""
    return ValkeyBlacklistAdapter(redis=fake_redis)


class _RaisingRedis:
    """Fake Valkey client whose every operation raises a configurable error.

    Drives the FAIL-CLOSED contract: the adapter must PROPAGATE the failure as
    ``BlacklistUnavailableError`` — never swallow it and return ``False``.

    The exception to raise is injected so a single fake can exercise EVERY
    failure mode the spec enumerates ("conexión rechazada, timeout") plus the
    generic ``RedisError`` and the raw ``OSError`` families that the adapter's
    capture surface lists — blinding the catch tuple against silent refactors.
    """

    def __init__(self, exc: BaseException) -> None:
        self._exc = exc

    async def exists(self, *args: object, **kwargs: object) -> int:
        raise self._exc

    async def set(self, *args: object, **kwargs: object) -> None:
        raise self._exc


# Every failure mode that MUST translate to BlacklistUnavailableError. Covers
# the spec's named modes ("conexión rechazada, timeout") AND the rest of the
# adapter's ``_VALKEY_ERRORS`` tuple, so trimming that tuple breaks a test.
# NOTE: redis.TimeoutError / redis.RedisError are NOT subclasses of OSError nor
# of redis.ConnectionError — they are only caught because they are listed
# literally. Without this parametrization a refactor could drop them silently.
_FAIL_CLOSED_MODES = [
    pytest.param(RedisConnectionError("connection refused"), id="redis-connection-error"),
    pytest.param(RedisTimeoutError("timed out"), id="redis-timeout-error"),
    pytest.param(RedisError("generic redis failure"), id="redis-generic-error"),
    pytest.param(OSError("connection refused"), id="os-error"),
    pytest.param(ConnectionRefusedError("refused"), id="connection-refused-error"),
]

# A failure OUTSIDE the redis/OSError families (e.g. a cluster-mode exception or
# a non-standard pool error). The adapter MUST still fail closed: an unavailable
# blacklist denies, so the adapter — not the downstream middleware — owns the
# guarantee that NOTHING leaks out as a raw, non-AuthError type.
_UNKNOWN_FAILURE_MODES = [
    pytest.param(RuntimeError("non-redis pool failure"), id="runtime-error"),
    pytest.param(ValueError("unexpected client state"), id="value-error"),
]


# --------------------------------------------------------------------------- #
# add() — insertion with TTL                                                  #
# --------------------------------------------------------------------------- #


async def test_add_sets_key_with_ttl(
    adapter: ValkeyBlacklistAdapter,
    fake_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    """TTL ≈ exp - now (between 895 and 900 for exp = now + 900)."""
    jti = "tok-abc"
    exp = int(time.time()) + 900

    await adapter.add(jti, exp)

    ttl = await fake_redis.ttl(f"{_PREFIX}{jti}")
    assert 895 <= ttl <= 900


async def test_add_expired_token_no_insert(
    adapter: ValkeyBlacklistAdapter,
    fake_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    """exp already in the past → MUST NOT insert (token expired naturally)."""
    jti = "tok-old"
    exp = int(time.time()) - 60

    await adapter.add(jti, exp)

    assert await fake_redis.exists(f"{_PREFIX}{jti}") == 0


async def test_add_key_has_correct_prefix(
    adapter: ValkeyBlacklistAdapter,
    fake_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    """The key is namespaced as ``jwt:blacklist:{jti}``, not just ``{jti}``."""
    jti = "unique-id-123"
    exp = int(time.time()) + 900

    await adapter.add(jti, exp)

    assert await fake_redis.exists(f"{_PREFIX}{jti}") == 1
    # bare jti must NOT be a key
    assert await fake_redis.exists(jti) == 0


# --------------------------------------------------------------------------- #
# is_revoked() — presence query                                               #
# --------------------------------------------------------------------------- #


async def test_is_revoked_true_when_present(
    adapter: ValkeyBlacklistAdapter,
    fake_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    """jti present in the blacklist → is_revoked returns True."""
    jti = "tok-revoked"
    await fake_redis.set(f"{_PREFIX}{jti}", "1", ex=900)

    assert await adapter.is_revoked(jti) is True


async def test_non_revoked_token_passes_blacklist_check(
    adapter: ValkeyBlacklistAdapter,
) -> None:
    """Empty blacklist → is_revoked returns False (token not revoked)."""
    assert await adapter.is_revoked("tok-active") is False


# --------------------------------------------------------------------------- #
# FAIL-CLOSED (R2) — Valkey down must PROPAGATE, never return False            #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("exc", _FAIL_CLOSED_MODES)
async def test_valkey_unavailable_fail_closed(exc: BaseException) -> None:
    """is_revoked on a down Valkey raises BlacklistUnavailableError (NOT False).

    Parametrized over EVERY mode in the adapter's catch tuple so a refactor that
    trims it (e.g. down to only ConnectionError) turns a test RED instead of
    silently letting a raw timeout propagate. The assertion is HARDENED: a
    no-raise (fail-OPEN) is impossible to pass by accident — if the call returns
    instead of raising, the explicit ``pytest.fail`` fires with the leaked value.
    """
    adapter = ValkeyBlacklistAdapter(redis=_RaisingRedis(exc))

    with pytest.raises(BlacklistUnavailableError):
        result = await adapter.is_revoked("tok-anything")
        # Unreachable when the contract holds. If we get here the adapter
        # FAILED OPEN — make that a hard, unambiguous failure (never False).
        pytest.fail(f"is_revoked failed OPEN — returned {result!r} instead of raising")


@pytest.mark.parametrize("exc", _FAIL_CLOSED_MODES)
async def test_valkey_unavailable_add_raises(exc: BaseException) -> None:
    """add on a down Valkey propagates the failure (does NOT silence it).

    Parametrized over the full failure-mode set, mirroring is_revoked, so the
    revoke path (logout) is equally blinded against a silent tuple trim.
    """
    adapter = ValkeyBlacklistAdapter(redis=_RaisingRedis(exc))

    with pytest.raises(BlacklistUnavailableError):
        await adapter.add("tok-anything", int(time.time()) + 900)


@pytest.mark.parametrize("exc", _UNKNOWN_FAILURE_MODES)
async def test_is_revoked_fails_closed_on_unknown_error(exc: BaseException) -> None:
    """A failure OUTSIDE the redis/OSError families STILL fails closed.

    Defense in depth (mitigates R2): the docstring of ``BlacklistPort.is_revoked``
    promises "if the backing store is unavailable the implementation MUST raise".
    A cluster-mode or non-standard pool error must not propagate as its raw type
    (which a middleware mapping only ``AuthError → 401`` would turn into a 500).
    The adapter owns the guarantee — it translates ANY failure to a 401-mapped
    ``BlacklistUnavailableError``.
    """
    adapter = ValkeyBlacklistAdapter(redis=_RaisingRedis(exc))

    with pytest.raises(BlacklistUnavailableError):
        result = await adapter.is_revoked("tok-anything")
        pytest.fail(f"is_revoked failed OPEN — returned {result!r} instead of raising")


@pytest.mark.parametrize("exc", _UNKNOWN_FAILURE_MODES)
async def test_add_fails_closed_on_unknown_error(exc: BaseException) -> None:
    """add translates a non-redis/non-OSError failure to BlacklistUnavailableError."""
    adapter = ValkeyBlacklistAdapter(redis=_RaisingRedis(exc))

    with pytest.raises(BlacklistUnavailableError):
        await adapter.add("tok-anything", int(time.time()) + 900)


async def test_is_revoked_propagates_cancellation() -> None:
    """asyncio.CancelledError MUST propagate as-is, NOT be masked as a 401.

    Cancellation is cooperative task teardown, not a Valkey outage. Swallowing it
    into BlacklistUnavailableError would break structured concurrency. The broad
    fail-closed catch MUST re-raise CancelledError before translating.
    """
    import asyncio

    adapter = ValkeyBlacklistAdapter(redis=_RaisingRedis(asyncio.CancelledError()))

    with pytest.raises(asyncio.CancelledError):
        await adapter.is_revoked("tok-anything")


async def test_add_propagates_cancellation() -> None:
    """add must also let asyncio.CancelledError propagate (not mask it as 401).

    Mirrors is_revoked: the revoke path (logout) must respect cooperative
    cancellation, not turn it into a BlacklistUnavailableError.
    """
    import asyncio

    adapter = ValkeyBlacklistAdapter(redis=_RaisingRedis(asyncio.CancelledError()))

    with pytest.raises(asyncio.CancelledError):
        await adapter.add("tok-anything", int(time.time()) + 900)
