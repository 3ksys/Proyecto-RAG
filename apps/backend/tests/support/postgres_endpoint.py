"""Postgres endpoint for integration tests — testcontainers OR an external server.

WHY THIS EXISTS
---------------
Every integration module used to hardcode "start a Postgres testcontainer". That
cannot work on the CI runner: ADR-010 configures the **Kubernetes executor**,
which by design has no Docker daemon ("Kaniko o BuildKit rootless — sin Docker
daemon, requisito del K8s executor"), so testcontainers has nothing to talk to
and every integration test skips. A GitLab ``services:`` container CAN be
attached to the job pod with no privileges, but then the suite must be able to
use a Postgres it did not start.

TWO MODES, ONE CONTRACT
-----------------------
- **Container mode** (default, local): start ``image`` via testcontainers, skip
  cleanly when Docker is unreachable — the historical behaviour, unchanged.
- **External mode** (``KB_TEST_POSTGRES_HOST`` set, e.g. CI): connect to the
  provided server.

ISOLATION
---------
The container fixtures are ``scope="module"`` and each gets a pristine database.
A single shared service does NOT, and leftover rows from another module would
break row-count and "empty table" assertions. So external mode provisions ONE
THROWAWAY DATABASE PER FIXTURE and drops it on teardown.

That is only safe because the RLS migration creates the cluster-wide
``mobeats_app`` role idempotently (``IF NOT EXISTS (SELECT 1 FROM pg_roles ...)``
in ``20260603_0001_a1b2c3d4e5f6_rls_multitenant.py``) — otherwise the second
module's ``alembic upgrade head`` would fail on a duplicate role.

GOTCHA (Kubernetes executor): ``services:`` share the build pod's network
namespace, so the host is ``localhost`` — NOT the service name as it would be
with the Docker executor.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import NamedTuple

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

#: apps/backend/ — the cwd `alembic` must run from (tests/support/ → parents[2]).
_BACKEND_DIR = Path(__file__).resolve().parents[2]

#: Setting the host is what activates external mode.
HOST_ENV_VAR = "KB_TEST_POSTGRES_HOST"
PORT_ENV_VAR = "KB_TEST_POSTGRES_PORT"
ADMIN_USER_ENV_VAR = "KB_TEST_POSTGRES_ADMIN_USER"
ADMIN_PASSWORD_ENV_VAR = "KB_TEST_POSTGRES_ADMIN_PASSWORD"

_DEFAULT_PORT = 5432
_DEFAULT_ADMIN_USER = "postgres"
_DEFAULT_ADMIN_PASSWORD = "postgres"  # throwaway test credential

#: Database used only to issue CREATE/DROP DATABASE (you cannot drop the db you are in).
_MAINTENANCE_DB = "postgres"

#: Postgres logs this twice (initdb, then the real start); testcontainers waits for it.
_READY_LOG = r"database system is ready to accept connections"

_DB_NAME_PREFIX = "kb_test_"
_PG_PORT = 5432


class PostgresEndpoint(NamedTuple):
    """A reachable Postgres database plus the credentials that own it.

    ``owner_user``/``owner_password`` default to the ``postgres`` superuser every
    fixture used before this helper existed; external mode replaces them with the
    configured admin credentials (which own the throwaway database).
    """

    host: str
    port: int
    db: str
    owner_user: str = _DEFAULT_ADMIN_USER
    owner_password: str = _DEFAULT_ADMIN_PASSWORD

    def async_url(self, user: str, password: str) -> str:
        """Build an ``asyncpg`` URL for an arbitrary role (e.g. the ``mobeats_app`` role)."""
        return f"postgresql+asyncpg://{user}:{password}@{self.host}:{self.port}/{self.db}"

    def owner_url(self) -> str:
        """URL for the owner role — what ``alembic upgrade head`` and seeding must use."""
        return self.async_url(self.owner_user, self.owner_password)


class ExternalPostgres(NamedTuple):
    """An externally provisioned Postgres server (a GitLab ``services:`` container)."""

    host: str
    port: int
    admin_user: str
    admin_password: str

    def maintenance_url(self) -> str:
        """URL to the maintenance database, used to CREATE/DROP the throwaway ones."""
        return (
            f"postgresql+asyncpg://{self.admin_user}:{self.admin_password}"
            f"@{self.host}:{self.port}/{_MAINTENANCE_DB}"
        )


def _parse_port(raw: str | None) -> int:
    """Parse the port, failing LOUDLY on a typo.

    Silently defaulting a malformed port would connect the suite to a different
    server than intended and report a green run for the wrong database.
    """
    if raw is None or not raw.strip():
        return _DEFAULT_PORT
    try:
        port = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{PORT_ENV_VAR} must be an integer, got {raw!r}") from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"{PORT_ENV_VAR} must be within 1..65535, got {port}")
    return port


def external_postgres_config(env: Mapping[str, str]) -> ExternalPostgres | None:
    """Return the external-server config, or ``None`` to use testcontainers.

    The password is deliberately NOT stripped — trailing whitespace can be part
    of a real secret. Host and user are stripped (they never legitimately carry it).
    """
    host = env.get(HOST_ENV_VAR, "").strip()
    if not host:
        return None
    return ExternalPostgres(
        host=host,
        port=_parse_port(env.get(PORT_ENV_VAR)),
        admin_user=env.get(ADMIN_USER_ENV_VAR, "").strip() or _DEFAULT_ADMIN_USER,
        admin_password=env.get(ADMIN_PASSWORD_ENV_VAR) or _DEFAULT_ADMIN_PASSWORD,
    )


def unique_test_db_name() -> str:
    """Return a collision-free, quoting-free database name.

    ``kb_test_`` + a 32-char uuid4 hex = 40 chars, well inside Postgres' 63-byte
    identifier limit (past which names are truncated and can collide silently).
    """
    return f"{_DB_NAME_PREFIX}{uuid.uuid4().hex}"


def run_alembic_upgrade(database_url: str, *, backend_dir: Path | None = None) -> None:
    """Run the REAL ``alembic upgrade head`` against ``database_url``.

    Was copy-pasted into ~10 integration modules. Uses a subprocess (not the
    alembic API) because that is what production runs, and because alembic's
    ``env.py`` builds ``Settings()`` at import time — the subprocess inherits
    ``os.environ``, which is why ``pytest_configure`` seeds ``ANTHROPIC_API_KEY``.

    Fails the test (not raises) with BOTH streams: a migration failure is
    undebuggable without them.
    """
    env = {**os.environ, "DATABASE_URL": database_url}
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(backend_dir if backend_dir is not None else _BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        pytest.fail(
            f"alembic upgrade head failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


async def _execute_autocommit(url: str, statement: str) -> None:
    """Run a single statement in AUTOCOMMIT (CREATE/DROP DATABASE cannot run in a tx)."""
    engine = create_async_engine(url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as conn:
            await conn.execute(sa.text(statement))
    finally:
        await engine.dispose()


async def _wait_for_server(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    """Poll until the server accepts connections (a CI service may still be booting)."""
    last: Exception | None = None
    for _ in range(attempts):
        engine = create_async_engine(url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001 - bounded retry over the startup race
            last = exc
            await asyncio.sleep(delay)
        finally:
            await engine.dispose()
    raise RuntimeError(f"Postgres at {url} not connectable after {attempts} attempts: {last}")


@contextlib.contextmanager
def _external_database(config: ExternalPostgres) -> Iterator[PostgresEndpoint]:
    """Provision a throwaway database on an existing server, and drop it afterwards."""
    maintenance_url = config.maintenance_url()
    asyncio.run(_wait_for_server(maintenance_url))

    db_name = unique_test_db_name()
    asyncio.run(_execute_autocommit(maintenance_url, f'CREATE DATABASE "{db_name}"'))
    try:
        yield PostgresEndpoint(
            host=config.host,
            port=config.port,
            db=db_name,
            owner_user=config.admin_user,
            owner_password=config.admin_password,
        )
    finally:
        # WITH (FORCE) terminates leftover sessions (PG13+); pgvector:pg16 supports it.
        # Suppressed: a failed cleanup must not mask the actual test outcome.
        with contextlib.suppress(Exception):
            asyncio.run(
                _execute_autocommit(
                    maintenance_url, f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)'
                )
            )


@contextlib.contextmanager
def _container_database(
    *, image: str, owner_user: str, owner_password: str, db_name: str
) -> Iterator[PostgresEndpoint]:
    """Start a Postgres testcontainer, skipping cleanly when Docker is unreachable.

    Ryuk (the testcontainers reaper) is disabled because its port mapping is
    unreliable on Docker Desktop for Windows; cleanup is explicit in ``finally``.
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        container = (
            DockerContainer(image)
            .with_exposed_ports(_PG_PORT)
            .with_env("POSTGRES_USER", owner_user)
            .with_env("POSTGRES_PASSWORD", owner_password)
            .with_env("POSTGRES_DB", db_name)
        )
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    try:
        wait_for_logs(container, _READY_LOG, timeout=60)
        endpoint = PostgresEndpoint(
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(_PG_PORT)),
            db=db_name,
            owner_user=owner_user,
            owner_password=owner_password,
        )
        # Postgres logs "ready" TWICE (initdb, then the real start), so the log wait
        # can return before the server actually accepts connections — the historical
        # Windows/Docker Desktop gotcha. Poll a real connection before handing over.
        asyncio.run(_wait_for_server(endpoint.owner_url()))
        yield endpoint
    finally:
        container.stop()


@contextlib.contextmanager
def postgres_endpoint(
    *,
    image: str,
    owner_user: str = _DEFAULT_ADMIN_USER,
    owner_password: str = _DEFAULT_ADMIN_PASSWORD,
    db_name: str = "mobeats_kb",
    env: Mapping[str, str] | None = None,
) -> Iterator[PostgresEndpoint]:
    """Yield a usable Postgres database, from an external server or a container.

    Args:
        image: testcontainers image (container mode only).
        owner_user / owner_password: superuser credentials for the container.
        db_name: database created inside the container. IGNORED in external mode,
            which always provisions a throwaway database for isolation.
        env: environment to read the configuration from (defaults to ``os.environ``).

    The caller still owns ``alembic upgrade head`` and any seeding — run them
    against ``endpoint.owner_url()``.
    """
    config = external_postgres_config(env if env is not None else os.environ)
    if config is not None:
        with _external_database(config) as endpoint:
            yield endpoint
        return

    with _container_database(
        image=image,
        owner_user=owner_user,
        owner_password=owner_password,
        db_name=db_name,
    ) as endpoint:
        yield endpoint
