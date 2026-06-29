"""Alembic migration environment (async) — B2 RLS multi-tenant scaffolding.

This is ANDAMIAJE (tasks 6.0), NOT production code under a RED→GREEN cycle. It
wires Alembic to run migrations against the Postgres URL taken from ``Settings``
(``DATABASE_URL`` env var) — NEVER hardcoded — so the same migrations apply to:

* the CloudNativePG cluster (base ``mobeats_kb``) in K8s, connecting as the
  OWNER role ``mobeats_kb`` (migrations create tables, roles, RLS policies); and
* an ephemeral Postgres testcontainer in the integration tests, which override
  ``DATABASE_URL`` to point at the container.

``target_metadata`` is ``None`` on purpose: the B2 migration is hand-written DDL
(tables + ``CREATE ROLE`` + ``ENABLE/FORCE ROW LEVEL SECURITY`` + policies) that
SQLAlchemy's ORM metadata does not model, so autogenerate is not used here.
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from mobeats_kb.api.settings import Settings

# Alembic Config object — provides access to values in alembic.ini.
config = context.config

# Inject the Postgres URL from Settings (env-driven, not hardcoded). Alembic's
# async_engine_from_config reads the ``sqlalchemy.url`` key, which we set here.
# Escape ``%`` as ``%%``: set_main_option stores the URL in Alembic's ConfigParser,
# which treats ``%`` as interpolation syntax (``%(name)s``). A URL-encoded password
# (e.g. ``%5B`` for ``[``) otherwise raises "invalid interpolation syntax" on set.
# get_section collapses ``%%`` back to ``%`` when read, so SQLAlchemy still receives
# the correctly URL-encoded URL. (B8: RDS-managed passwords carry special chars that
# the migration Job URL-encodes before building DATABASE_URL.)
config.set_main_option("sqlalchemy.url", Settings().database_url.replace("%", "%%"))

# Configure Python logging from the alembic.ini [loggers] section if present.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# No ORM metadata: migrations are hand-written DDL (see module docstring).
target_metadata = None


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL without a live DB connection)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection: Connection) -> None:
    """Configure the context with a live connection and run the migrations."""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations in 'online' mode against an async engine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
    )
    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
