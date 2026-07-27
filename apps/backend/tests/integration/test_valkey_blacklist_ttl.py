"""Integration test: ValkeyBlacklistAdapter TTL against a REAL Valkey.

Uses a real Valkey via ``testcontainers`` (design §8.3) instead of fakeredis,
because fakeredis does NOT advance/expire TTL out of the box (nota en tasks 0.1).
A real server enforces the key expiry, proving the blacklist self-prunes and does
not grow unbounded.

Traces to spec ``jwt-revocation`` §ttl-correcto-previene-acumulacion
§Scenario "key de jti expira después del TTL en Valkey".

Requires a running Docker daemon. Skips cleanly if Docker/Valkey is unavailable.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator

import pytest
import redis.asyncio as aioredis

from mobeats_kb.infrastructure.adapters.auth.valkey_blacklist_adapter import (
    ValkeyBlacklistAdapter,
)
from tests.support.valkey_endpoint import valkey_endpoint

pytestmark = pytest.mark.integration

_VALKEY_IMAGE = "valkey/valkey:8.0"
_PREFIX = "jwt:blacklist:"


@pytest.fixture(scope="module")
def valkey_url() -> Iterator[str]:
    """Provide a real Valkey and yield its connection URL.

    Valkey comes from a testcontainer locally, or from ``KB_TEST_VALKEY_HOST`` when
    CI provides one (the K8s-executor runner has no Docker daemon).
    """
    with valkey_endpoint(image=_VALKEY_IMAGE) as url:
        yield url


async def test_jti_key_expires_after_ttl(valkey_url: str) -> None:
    """Insert jti with TTL=2s, wait 3s, assert the key is gone (real expiry)."""
    client: aioredis.Redis = aioredis.from_url(valkey_url, decode_responses=True)
    adapter = ValkeyBlacklistAdapter(redis=client)
    jti = "tok-ttl-expiry"

    try:
        # exp = now + 2 → TTL ≈ 2s
        await adapter.add(jti, int(time.time()) + 2)
        assert await client.exists(f"{_PREFIX}{jti}") == 1  # present right after add

        await asyncio.sleep(3)  # outlive the TTL

        # Real Valkey has expired the key → EXISTS returns 0, is_revoked is False.
        assert await client.exists(f"{_PREFIX}{jti}") == 0
        assert await adapter.is_revoked(jti) is False
    finally:
        await client.aclose()
