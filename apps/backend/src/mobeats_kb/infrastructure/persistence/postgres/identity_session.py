"""Async SQLAlchemy session factory for the ``mobeats_identity`` role (design §4).

A SECOND engine, distinct from ``session.py``'s ``mobeats_app`` engine, because
the two roles exist for opposite reasons: ``mobeats_app`` NEVER sees a row
without the org GUC set (RLS applies); ``mobeats_identity`` exists ONLY to be
usable BEFORE that GUC can be set — it must be a physically separate
connection/role, not a mode switch on the same one.

Same ``lru_cache(maxsize=1)`` singleton pattern as ``session.py`` and the auth
composition root — one engine, one pool, per process.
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
def get_identity_engine() -> AsyncEngine:
    """Return the singleton AsyncEngine connecting as ``mobeats_identity``.

    ``pool_pre_ping=True`` — same rationale as ``session.get_engine``: silently
    replace a stale pooled connection rather than surface a database error to
    a request handler.
    """
    settings = get_settings()
    return create_async_engine(
        settings.identity_database_url,
        pool_pre_ping=True,
    )


@lru_cache(maxsize=1)
def get_identity_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Return the singleton async_sessionmaker bound to the identity engine."""
    return async_sessionmaker(get_identity_engine(), expire_on_commit=False)
