"""Async SQLAlchemy session factory — runtime database layer (B3.0).

Creates the ``AsyncEngine`` and ``async_sessionmaker`` used by every request.

CRITICAL DESIGN DECISION (design §0.1 / G1 / R1 / R3):
  - The engine connects as ``mobeats_app`` (Settings.app_database_url).
  - ``mobeats_app`` has NO BYPASSRLS → RLS always applies.
  - ``Settings.database_url`` (owner role ``mobeats_kb``) is RESERVED for Alembic
    migrations. These are DISTINCT roles, same DB. Never swap them at runtime.

The lru_cache(maxsize=1) pattern ensures ONE engine and ONE sessionmaker per
process — the same JWKS-cache pattern used in the auth composition root.
The engine is disposed at shutdown via ``api/main.py`` lifespan.

B3.1 cleanup: ``get_settings()`` was duplicated here and in ``api/dependencies.py``.
The canonical singleton now lives in ``api/settings.py`` and is imported from there
(avoids circular imports: ``api/dependencies.py`` imports from this module;
``settings.py`` imports nothing from mobeats_kb → no cycle).
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from mobeats_kb.api.settings import get_settings


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Return the singleton AsyncEngine connecting as mobeats_app (no BYPASSRLS).

    pool_pre_ping=True — verify each pooled connection before use; silently
    replaces stale connections without exposing database errors to request handlers.

    The URL comes from Settings.app_database_url (NOT database_url — that is
    reserved for Alembic / the owner role).
    """
    settings = get_settings()
    return create_async_engine(
        settings.app_database_url,
        pool_pre_ping=True,
    )


@lru_cache(maxsize=1)
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Return the singleton async_sessionmaker bound to the runtime engine.

    expire_on_commit=False — avoids lazy-loading after commit; the session is
    yielded from a generator dependency and the response serialization happens
    AFTER the session is closed, so we must not expire attributes on commit.
    """
    return async_sessionmaker(get_engine(), expire_on_commit=False)
