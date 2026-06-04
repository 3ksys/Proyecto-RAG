"""Composition root — dependency injection wiring (B2.4, design §3.1).

This module is the ONLY place where concrete adapters are instantiated and
injected where use cases / dependencies expect a port. Nothing else should
instantiate adapters.

B2.4 wires the auth path:

    get_auth_port() -> OIDCAuthAdapter(
        issuer / jwks_uri / audience from Settings (NOT hardcoded),
        blacklist = ValkeyBlacklistAdapter(redis.asyncio client),
    )

SINGLETON (critical): ``get_auth_port`` is memoized with ``lru_cache`` so the SAME
``OIDCAuthAdapter`` instance is reused across every request. The adapter holds the
in-memory JWKS cache as instance state — if a fresh adapter were built per request
the JWKS would be re-fetched from the IdP on every single request (defeating the
cache and hammering Keycloak/Cognito). The Valkey ``redis.asyncio`` client is
likewise built once and shared (connection pooling).

The OIDC ``issuer``/``jwks_uri``/``audience`` and the Valkey ``redis_url`` come
from :class:`Settings` (environment / ConfigMap / Secret) — the canonical audience
``mobeats-backend`` is the default, overridable per environment with zero code
change (Keycloak local → Cognito AWS is a values swap, design §0/§7).
"""

from __future__ import annotations

from functools import lru_cache

from redis.asyncio import Redis

from mobeats_kb.api.settings import Settings
from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
from mobeats_kb.infrastructure.adapters.auth.valkey_blacklist_adapter import (
    ValkeyBlacklistAdapter,
)
from mobeats_kb.ports.auth_port import AuthPort


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide :class:`Settings` (read once from the environment)."""
    return Settings()


@lru_cache(maxsize=1)
def get_auth_port() -> AuthPort:
    """Return the SINGLETON ``OIDCAuthAdapter`` (one JWKS cache, reused per request).

    Memoized: the same instance is returned on every call, so the adapter's
    in-memory JWKS cache survives across requests (one fetch per TTL, not one per
    request). The Valkey blacklist adapter and its ``redis.asyncio`` client are
    built once here and shared.
    """
    settings = get_settings()
    redis_client: Redis = Redis.from_url(settings.redis_url, decode_responses=True)
    blacklist = ValkeyBlacklistAdapter(redis_client)
    return OIDCAuthAdapter(
        issuer=settings.oidc_issuer,
        audience=settings.oidc_audience,
        jwks_uri=settings.oidc_jwks_uri,
        blacklist=blacklist,
        jwks_cache_ttl=settings.oidc_jwks_cache_ttl,
    )
