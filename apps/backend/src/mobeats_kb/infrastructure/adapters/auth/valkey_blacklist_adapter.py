"""ValkeyBlacklistAdapter — JWT revocation blacklist over Valkey/Redis.

Implements ``BlacklistPort`` (design §6.1/§6.2, ADR-002). The ``redis`` SDK lives
ONLY here (hexagonal rule "Only adapters touch infrastructure SDKs").

Stores each revoked ``jti`` as a key ``jwt:blacklist:{jti}`` with TTL = remaining
token lifetime (``exp - now``), so the blacklist auto-prunes and stays bounded.

FAIL-CLOSED (mitigates R2): any error talking to Valkey is translated into
``BlacklistUnavailableError`` and PROPAGATED — the middleware maps it to HTTP 401.
The anti-pattern to avoid is a ``try/except`` that swallows the error and returns
``False`` ("not revoked") → that would be fail-OPEN (a revoked token would stay
valid whenever Valkey is down).
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError
from redis.exceptions import TimeoutError as RedisTimeoutError

from mobeats_kb.infrastructure.adapters.auth.exceptions import BlacklistUnavailableError
from mobeats_kb.ports.blacklist_port import BlacklistPort

if TYPE_CHECKING:
    from redis.asyncio import Redis

# Errors that mean "Valkey could not answer" → fail closed. NOTE: redis.RedisError
# and redis.TimeoutError are NOT subclasses of OSError nor of redis.ConnectionError,
# so they MUST stay listed explicitly. This tuple documents the EXPECTED single-node
# Valkey failure modes; the broad ``except Exception`` below is the safety net that
# guarantees fail-closed even for modes not in this list (e.g. cluster-mode errors).
_VALKEY_ERRORS = (RedisError, RedisConnectionError, RedisTimeoutError, OSError)


class ValkeyBlacklistAdapter(BlacklistPort):
    """Blacklist adapter backed by Valkey/Redis (``redis.asyncio``).

    Wire it from the composition root with a client built from ``REDIS_URL``
    (ConfigMap ``mobeats-kb-valkey-config`` + Secret ``mobeats-kb-valkey-secret``,
    B1 pattern). The client is injected so the adapter is testable with
    ``fakeredis`` (unit) and a real Valkey via testcontainers (integration).
    """

    _PREFIX = "jwt:blacklist:"

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def add(self, jti: str, exp: int) -> None:
        """Insert ``jti`` with TTL = ``exp - now``; skip if already expired."""
        ttl = exp - int(time.time())
        if ttl <= 0:
            # Token has already expired naturally — no need to blacklist it.
            return
        try:
            await self._redis.set(f"{self._PREFIX}{jti}", "1", ex=ttl)
        except asyncio.CancelledError:
            # Cooperative task teardown — NOT a Valkey outage. Propagate as-is so
            # structured concurrency / timeouts keep working; never mask as 401.
            raise
        except Exception as exc:
            # FAIL-CLOSED: do NOT silence — the logout caller must learn that
            # revocation failed (spec §fail-closed: "revoke no silencia el error").
            # We translate ANY failure (not just _VALKEY_ERRORS) so no raw,
            # non-AuthError type can leak and become a 500 downstream.
            raise BlacklistUnavailableError(
                "blacklist unreachable — could not record revocation"
            ) from exc

    async def is_revoked(self, jti: str) -> bool:
        """Return whether ``jti`` is blacklisted; fail closed if Valkey is down."""
        try:
            count = await self._redis.exists(f"{self._PREFIX}{jti}")
            return bool(count)
        except asyncio.CancelledError:
            # Cooperative task teardown — NOT a Valkey outage. Propagate as-is.
            raise
        except Exception as exc:
            # FAIL-CLOSED (ADR-002): if Valkey does not answer we cannot confirm
            # the token is NOT revoked → treat as revoked → 401. The exception
            # PROPAGATES — there is deliberately no ``return False`` here. We
            # catch broadly (not only _VALKEY_ERRORS) so an unexpected failure
            # mode (cluster error, non-standard pool error) still fails CLOSED
            # as a 401-mapped BlacklistUnavailableError, never a raw 500.
            raise BlacklistUnavailableError(
                "blacklist unreachable — failing closed"
            ) from exc
