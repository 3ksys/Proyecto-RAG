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
import os
import time
from collections.abc import Iterator

import pytest
import redis.asyncio as aioredis

from mobeats_kb.infrastructure.adapters.auth.valkey_blacklist_adapter import (
    ValkeyBlacklistAdapter,
)

pytestmark = pytest.mark.integration

_VALKEY_IMAGE = "valkey/valkey:8.0"
_PREFIX = "jwt:blacklist:"


@pytest.fixture(scope="module")
def valkey_url() -> Iterator[str]:
    """Start a real Valkey container and yield its connection URL.

    Ryuk (the testcontainers reaper) is disabled because on Docker Desktop for
    Windows its port mapping is unreliable (port 8080 not exposed) and aborts
    container startup. We clean up explicitly via ``container.stop()`` instead.
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        container = DockerContainer(_VALKEY_IMAGE).with_exposed_ports(6379)
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/Valkey unavailable: {exc}")

    try:
        wait_for_logs(container, "Ready to accept connections", timeout=30)
        host = container.get_container_host_ip()
        port = container.get_exposed_port(6379)
        yield f"redis://{host}:{port}/0"
    finally:
        container.stop()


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
