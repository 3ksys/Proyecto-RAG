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

THE OWNER THE CALLER ASKED FOR
------------------------------
External mode used to IGNORE ``owner_user``/``owner_password`` and hand back the
admin credentials. That was invisible for the 37 modules that pass the module
defaults (they want any owner), and wrong for the one that does not:
``test_dsn_special_characters`` asks for a password carrying ``?#@/`` precisely
so that only the percent-encoded DSN can connect. In CI it silently got
``postgres``/``postgres`` and its own non-vacuity assertion (``"%3F" in url``)
fired — the assertion worked; the fixture was the one lying.

External mode now provisions the requested role when it is NOT the admin's own
(see ``_external_owner``), with ``SUPERUSER`` so the contract matches container
mode, where ``POSTGRES_USER`` is the cluster superuser. The role is left behind
on purpose: it is cluster-wide, like the ``mobeats_app`` role the RLS migration
creates, and the servers this runs against are throwaway.

ISOLATION
---------
The container fixtures are ``scope="module"`` and each gets a pristine database.
A single shared service does NOT, and leftover rows from another module would
break row-count and "empty table" assertions. So every fixture provisions ONE
THROWAWAY DATABASE PER MODULE and drops it on teardown — that per-module
database scope is NOT changed by the template optimization below.

That is only safe because the RLS migration creates the cluster-wide
``mobeats_app`` role idempotently (``IF NOT EXISTS (SELECT 1 FROM pg_roles ...)``
in ``20260603_0001_a1b2c3d4e5f6_rls_multitenant.py``) — otherwise the second
module's ``alembic upgrade head`` would fail on a duplicate role.

GOTCHA (Kubernetes executor): ``services:`` share the build pod's network
namespace, so the host is ``localhost`` — NOT the service name as it would be
with the Docker executor.

TEMPLATE-DATABASE OPTIMIZATION
-------------------------------
Every one of the ~18 integration modules used to call ``run_alembic_upgrade``
against its own freshly created (empty) database, so the 5 migrations were
replayed 18 times. Two changes remove 17 of those 18 real migration runs
WITHOUT touching any of the 18 caller modules and WITHOUT weakening
per-module isolation:

1. ``run_alembic_upgrade`` first checks ``alembic_version`` on the target
   database. If it already reports the current head revision, it returns
   immediately — no subprocess. This alone makes a pre-migrated database
   (however it got that way) cheap to "migrate" again.
2. Both external mode and container mode lazily provision ONE shared
   ``kb_test_template`` database per session, migrated exactly once via (1),
   then clone it per module with ``CREATE DATABASE "<unique>" TEMPLATE
   "kb_test_template"`` — Postgres copies the on-disk files instead of
   replaying SQL. Each module still gets its OWN fresh database; only the
   provisioning method changed from "migrate" to "clone a migrated template".

Container mode additionally reuses ONE Postgres container per
``(image, owner_user, owner_password)`` combination for the whole session
instead of starting a new one per module — the template can only pay off if
there is a live server to clone from across module boundaries. The container
is stopped, and any template database it or an external server holds is
dropped, at process exit (``atexit``); this is best-effort cleanup, matching
the existing "suppress and keep going" policy for teardown elsewhere in this
module.

If template creation fails for ANY reason (permissions, an open connection,
whatever), ``_ensure_template_ready`` returns ``False`` and every caller falls
back to the pre-existing behaviour: a plain ``CREATE DATABASE`` followed by a
real ``alembic upgrade head``. The optimization is strictly best-effort; it
never becomes a new way for the suite to fail.
"""

from __future__ import annotations

import asyncio
import atexit
import contextlib
import os
import subprocess
import sys
import urllib.parse
import uuid
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, NamedTuple

import pytest
import sqlalchemy as sa
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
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

#: Shared migrated database cloned per module instead of replaying migrations.
_TEMPLATE_DB_NAME = "kb_test_template"

#: Bounds the best-effort "is this database already at head?" probe. Must stay
#: small — on ANY hiccup (server not up yet, wrong db, closed port) the check
#: must fail fast into the real migration path, never hang the test session.
#: A closed port does not always refuse instantly (observed: silently dropped
#: SYN on some Windows/Docker Desktop networking configurations), so this is a
#: hard connect timeout, not just a slow-query guard.
_HEAD_CHECK_TIMEOUT_SECONDS = 1.5

#: ``alembic.ini`` lives at the backend root (see module docstring for cwd).
_ALEMBIC_INI = _BACKEND_DIR / "alembic.ini"


def _async_url(user: str, password: str, host: str, port: int, db: str) -> str:
    """Build a DSN with the credentials PERCENT-ENCODED.

    Naive f-string interpolation was the bug that took ``reset:dev-seed`` down on
    2026-09-05 (a raw ``?`` in the RDS master password). This helper is the same
    site inside the test suite: ``KB_TEST_POSTGRES_ADMIN_PASSWORD`` is an
    operator-supplied secret in external (CI) mode, so it can carry the same
    characters. Measured — with a raw ``@`` neither ``make_url`` nor ``asyncpg``
    raises: they parse a DIFFERENT host and the suite reports a DNS error.

    ``quote(safe="")`` is a no-op on every credential this repo actually uses
    (all alphanumeric/underscore), so no existing caller changes behaviour.
    """
    return (
        f"postgresql+asyncpg://{urllib.parse.quote(user, safe='')}"
        f":{urllib.parse.quote(password, safe='')}@{host}:{port}/{db}"
    )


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
        return _async_url(user, password, self.host, self.port, self.db)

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
        return _async_url(
            self.admin_user, self.admin_password, self.host, self.port, _MAINTENANCE_DB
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


_cached_head_revision: str | None = None
_head_revision_computed = False


def _alembic_head_revision() -> str | None:
    """Return the current head revision id from the migration scripts on disk.

    Uses Alembic's ``ScriptDirectory`` API directly — this walks the
    ``versions/`` directory and does NOT execute ``env.py`` (which is what
    builds ``Settings()`` and requires a real DB connection). Any failure
    (missing ``alembic.ini``, corrupt scripts) returns ``None``, which callers
    must treat as "cannot tell — assume not migrated".
    """
    global _cached_head_revision, _head_revision_computed
    if not _head_revision_computed:
        try:
            config = AlembicConfig(str(_ALEMBIC_INI))
            script = ScriptDirectory.from_config(config)
            _cached_head_revision = script.get_current_head()
        except Exception:  # noqa: BLE001 - degrade to "assume not migrated"
            _cached_head_revision = None
        _head_revision_computed = True
    return _cached_head_revision


async def _read_alembic_version(database_url: str) -> str | None:
    """Best-effort read of ``alembic_version.version_num``.

    Returns ``None`` on ANY failure — unreachable server, missing database,
    missing table (never migrated), timeout. Never raises: the caller falls
    back to a real migration, which is the correct behaviour for all of those
    cases, not just "not migrated yet".
    """
    engine = create_async_engine(
        database_url,
        poolclass=sa.pool.NullPool,
        connect_args={"timeout": _HEAD_CHECK_TIMEOUT_SECONDS},
    )
    try:
        async with engine.connect() as conn:
            result = await asyncio.wait_for(
                conn.execute(sa.text("SELECT version_num FROM alembic_version")),
                timeout=_HEAD_CHECK_TIMEOUT_SECONDS,
            )
            row = result.first()
            return str(row[0]) if row is not None else None
    except Exception:  # noqa: BLE001 - unreachable/missing/slow → "not migrated"
        return None
    finally:
        await engine.dispose()


def _database_already_at_head(database_url: str) -> bool:
    """Cheap pre-check: is ``database_url`` already migrated to the current head?

    Bounded to ``_HEAD_CHECK_TIMEOUT_SECONDS`` and never raises — worst case it
    costs one bounded probe and falls through to the real migration.
    """
    head = _alembic_head_revision()
    if head is None:
        return False
    current = asyncio.run(_read_alembic_version(database_url))
    return current == head


def _run_alembic_subprocess(
    database_url: str, backend_dir: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the REAL ``alembic upgrade head`` against ``database_url`` and return the result.

    Uses a subprocess (not the alembic API) because that is what production runs, and
    because alembic's ``env.py`` builds ``Settings()`` at import time — the subprocess
    inherits ``os.environ``, which is why ``pytest_configure`` seeds ``ANTHROPIC_API_KEY``.
    """
    env = {**os.environ, "DATABASE_URL": database_url}
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(backend_dir if backend_dir is not None else _BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def run_alembic_upgrade(database_url: str, *, backend_dir: Path | None = None) -> None:
    """Run ``alembic upgrade head`` against ``database_url``, unless it is already there.

    Was copy-pasted into ~10 integration modules; now shared. Short-circuits
    (no subprocess at all) when ``database_url`` already reports the current
    head revision — e.g. because it was cloned from a pre-migrated template
    database. Fails the test (not raises) with BOTH streams when a real
    migration does run and fails: undebuggable without them.
    """
    if _database_already_at_head(database_url):
        return
    result = _run_alembic_subprocess(database_url, backend_dir)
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


async def _database_exists(maintenance_url: str, db_name: str) -> bool:
    """Check ``pg_database`` for ``db_name`` on the server behind ``maintenance_url``."""
    engine = create_async_engine(maintenance_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                sa.text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": db_name}
            )
            return result.first() is not None
    finally:
        await engine.dispose()


def _template_url(maintenance_url: str) -> str:
    """Swap the maintenance database in ``maintenance_url`` for the template database."""
    return (
        sa.engine.make_url(maintenance_url)
        .set(database=_TEMPLATE_DB_NAME)
        .render_as_string(hide_password=False)
    )


#: Session cache: maintenance_url -> "is `_TEMPLATE_DB_NAME` ready to clone from?"
#: Populated lazily, once per distinct server reached this session.
_template_ready_cache: dict[str, bool] = {}


def _ensure_template_ready(maintenance_url: str) -> bool:
    """Best-effort: create + migrate the shared template database once per session.

    Returns ``True`` only if the template database exists AND is confirmed at
    the current alembic head. Returns ``False`` on ANY failure (permission
    denied, unreachable server, a stuck migration, an unexpected exception) —
    callers MUST treat ``False`` as "fall back to the pre-existing per-database
    migration path", never as an error to propagate.
    """
    if maintenance_url in _template_ready_cache:
        return _template_ready_cache[maintenance_url]

    ready = False
    try:
        exists = asyncio.run(_database_exists(maintenance_url, _TEMPLATE_DB_NAME))
        if not exists:
            asyncio.run(
                _execute_autocommit(maintenance_url, f'CREATE DATABASE "{_TEMPLATE_DB_NAME}"')
            )
        template_url = _template_url(maintenance_url)
        if _database_already_at_head(template_url):
            ready = True
        else:
            result = _run_alembic_subprocess(template_url)
            ready = result.returncode == 0 and _database_already_at_head(template_url)
    except Exception:  # noqa: BLE001 - template provisioning is strictly optional
        ready = False

    _template_ready_cache[maintenance_url] = ready
    return ready


def _create_database_from_template_if_ready(maintenance_url: str, db_name: str) -> None:
    """Create ``db_name``, cloning the shared template when it is ready.

    Falls back to a plain (empty) ``CREATE DATABASE`` — the caller's own
    ``run_alembic_upgrade`` then migrates it for real, exactly as before this
    optimization existed.
    """
    if _ensure_template_ready(maintenance_url):
        statement = f'CREATE DATABASE "{db_name}" TEMPLATE "{_TEMPLATE_DB_NAME}"'
    else:
        statement = f'CREATE DATABASE "{db_name}"'
    asyncio.run(_execute_autocommit(maintenance_url, statement))


def _external_owner(
    config: ExternalPostgres, owner_user: str, owner_password: str
) -> tuple[str, str]:
    """Decide which role external mode hands to the caller.

    Three cases, and only the third provisions anything:

    1. The caller passed the MODULE DEFAULTS (37 of the 38 integration modules
       do). That means "any owner will do", so it gets the admin — with the
       admin's real password, whatever it is. Pre-existing behaviour, unchanged.
    2. The caller named the ADMIN's own role with a DIFFERENT password. That is
       unsatisfiable: honouring it would rewrite the credentials of the server
       every module in the session shares. Silently falling back to the admin
       password is exactly the vacuity this function exists to close, so it
       raises instead.
    3. The caller named a DIFFERENT role. It means it — ``owner_password`` is
       returned verbatim and ``_provision_owner_role`` creates it.
    """
    if (owner_user, owner_password) == (_DEFAULT_ADMIN_USER, _DEFAULT_ADMIN_PASSWORD):
        return config.admin_user, config.admin_password
    if owner_user == config.admin_user:
        if owner_password != config.admin_password:
            raise ValueError(
                f"cannot honour owner_password for {owner_user!r}: it is the admin role of the "
                f"external server ({HOST_ENV_VAR}), and rewriting its password would break every "
                f"other module in the session. Ask for a different owner_user instead."
            )
        return config.admin_user, config.admin_password
    return owner_user, owner_password


#: Postgres builds the DDL itself: ``quote_ident``/``quote_literal`` are the
#: server's own quoting, so a password carrying a quote or a backslash cannot
#: break out. Hand-concatenating a credential into SQL is the same defect family
#: as the unencoded DSN that took ``reset:dev-seed`` down on 2026-09-05.
_ROLE_EXISTS_SQL = "SELECT 1 FROM pg_roles WHERE rolname = :role"
_CREATE_ROLE_BUILDER_SQL = (
    "SELECT 'CREATE ROLE ' || quote_ident(:role) "
    "|| ' WITH LOGIN SUPERUSER PASSWORD ' || quote_literal(:password)"
)
#: ALTER, not "create if missing": a role left over from another module (or from
#: an earlier session on a reused server) must be RE-passworded. Skipping that
#: would hand the second caller the FIRST caller's password — the same
#: silent-wrong-credential hole wearing a different hat.
_ALTER_ROLE_BUILDER_SQL = (
    "SELECT 'ALTER ROLE ' || quote_ident(:role) "
    "|| ' WITH LOGIN SUPERUSER PASSWORD ' || quote_literal(:password)"
)


async def _provision_owner_role(maintenance_url: str, user: str, password: str) -> None:
    """Create (or re-password) ``user`` on the external server with ``password``.

    ``SUPERUSER`` mirrors container mode, where ``POSTGRES_USER`` IS the cluster
    superuser: the migrations create a cluster-wide role and a ``vector``
    extension, and the seeding scripts write through RLS. Anything weaker would
    make external mode a different contract, not the same one.

    Errors are NOT suppressed. A password the fixture could not provision is the
    one that produces a green run proving nothing.
    """
    engine = create_async_engine(
        maintenance_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with engine.connect() as conn:
            exists = (
                await conn.execute(sa.text(_ROLE_EXISTS_SQL), {"role": user})
            ).first() is not None
            builder = _ALTER_ROLE_BUILDER_SQL if exists else _CREATE_ROLE_BUILDER_SQL
            statement = str(
                (
                    await conn.execute(sa.text(builder), {"role": user, "password": password})
                ).scalar_one()
            )
            # `exec_driver_sql`, NOT `sa.text`: the server-built statement carries
            # the password as a literal, and `sa.text` would read a `:` inside it
            # as a bind parameter.
            await conn.exec_driver_sql(statement)
    finally:
        await engine.dispose()


@contextlib.contextmanager
def _external_database(
    config: ExternalPostgres, *, owner_user: str, owner_password: str
) -> Iterator[PostgresEndpoint]:
    """Provision a throwaway database on an existing server, and drop it afterwards."""
    maintenance_url = config.maintenance_url()
    asyncio.run(_wait_for_server(maintenance_url))

    resolved_user, resolved_password = _external_owner(config, owner_user, owner_password)
    if (resolved_user, resolved_password) != (config.admin_user, config.admin_password):
        asyncio.run(_provision_owner_role(maintenance_url, resolved_user, resolved_password))

    db_name = unique_test_db_name()
    _create_database_from_template_if_ready(maintenance_url, db_name)
    try:
        yield PostgresEndpoint(
            host=config.host,
            port=config.port,
            db=db_name,
            owner_user=resolved_user,
            owner_password=resolved_password,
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


class _SharedContainer(NamedTuple):
    """A session-long Postgres testcontainer reused across integration modules.

    ``container`` is typed ``Any`` — ``DockerContainer`` is only importable once
    ``testcontainers`` is confirmed present (see ``_get_or_start_shared_container``),
    and this module must stay importable without that optional dependency too.
    """

    container: Any
    host: str
    port: int


#: One container per distinct (image, owner_user, owner_password), started lazily
#: and reused for the rest of the pytest session — NOT per module. The template
#: optimization only pays off when there is one long-lived server per session to
#: clone from; a fresh container per module (the old behaviour) never reuses
#: anything across module boundaries.
_shared_containers: dict[tuple[str, str, str], _SharedContainer] = {}

_session_cleanup_registered = False


def _container_maintenance_url(
    shared: _SharedContainer, owner_user: str, owner_password: str
) -> str:
    return _async_url(owner_user, owner_password, shared.host, shared.port, _MAINTENANCE_DB)


def _cleanup_session_state() -> None:
    """Best-effort end-of-session teardown: drop template databases, then stop
    shared containers. Registered once via ``atexit``. Never raises — a cleanup
    problem must not mask (or override the exit code of) real test failures.
    """
    for maintenance_url, ready in list(_template_ready_cache.items()):
        if not ready:
            continue
        with contextlib.suppress(Exception):
            asyncio.run(
                _execute_autocommit(
                    maintenance_url,
                    f'DROP DATABASE IF EXISTS "{_TEMPLATE_DB_NAME}" WITH (FORCE)',
                )
            )
    for shared in list(_shared_containers.values()):
        with contextlib.suppress(Exception):
            shared.container.stop()
    _shared_containers.clear()


def _register_session_cleanup() -> None:
    global _session_cleanup_registered
    if _session_cleanup_registered:
        return
    _session_cleanup_registered = True
    atexit.register(_cleanup_session_state)


def _get_or_start_shared_container(
    image: str, owner_user: str, owner_password: str
) -> _SharedContainer:
    """Return this session's shared container for ``(image, owner_user, owner_password)``.

    Starts one on first use; every later call (from any module using the same
    combination) reuses it. Skips the test cleanly (``pytest.skip``) when Docker
    or ``testcontainers`` is unreachable — identical to the pre-existing,
    per-module container behaviour.

    Ryuk (the testcontainers reaper) is disabled because its port mapping is
    unreliable on Docker Desktop for Windows; cleanup is explicit and deferred
    to session end (``_cleanup_session_state``) instead of per-module teardown.
    """
    key = (image, owner_user, owner_password)
    cached = _shared_containers.get(key)
    if cached is not None:
        return cached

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
            .with_env("POSTGRES_DB", _MAINTENANCE_DB)
        )
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    wait_for_logs(container, _READY_LOG, timeout=60)
    shared = _SharedContainer(
        container=container,
        host=container.get_container_host_ip(),
        port=int(container.get_exposed_port(_PG_PORT)),
    )
    try:
        # Postgres logs "ready" TWICE (initdb, then the real start), so the log wait
        # can return before the server actually accepts connections — the historical
        # Windows/Docker Desktop gotcha. Poll a real connection before handing over.
        asyncio.run(
            _wait_for_server(_container_maintenance_url(shared, owner_user, owner_password))
        )
    except Exception:
        with contextlib.suppress(Exception):
            container.stop()
        raise

    _shared_containers[key] = shared
    _register_session_cleanup()
    return shared


@contextlib.contextmanager
def _container_database(
    *, image: str, owner_user: str, owner_password: str, db_name: str
) -> Iterator[PostgresEndpoint]:
    """Provision a throwaway database on this session's shared container.

    ``db_name`` is accepted (every caller still passes it) but IGNORED, exactly
    like external mode already ignores it: a fresh, uniquely-named database is
    always provisioned so that the ~18 modules sharing one container stay
    isolated from each other. The container itself starts once per
    ``(image, owner_user, owner_password)`` and is reused for the rest of the
    session — see ``_get_or_start_shared_container``.
    """
    shared = _get_or_start_shared_container(image, owner_user, owner_password)
    maintenance_url = _container_maintenance_url(shared, owner_user, owner_password)
    unique_db_name = unique_test_db_name()
    _create_database_from_template_if_ready(maintenance_url, unique_db_name)
    try:
        yield PostgresEndpoint(
            host=shared.host,
            port=shared.port,
            db=unique_db_name,
            owner_user=owner_user,
            owner_password=owner_password,
        )
    finally:
        # Suppressed: a failed cleanup must not mask the actual test outcome —
        # same policy as external mode's per-module database cleanup.
        with contextlib.suppress(Exception):
            asyncio.run(
                _execute_autocommit(
                    maintenance_url, f'DROP DATABASE IF EXISTS "{unique_db_name}" WITH (FORCE)'
                )
            )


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
        owner_user / owner_password: superuser credentials the caller wants to
            own the database. Container mode starts a container with them;
            external mode provisions that role on the existing server unless it
            is the admin's own (see ``_external_owner``).
        db_name: accepted for backward compatibility with every existing caller,
            but IGNORED in both modes — a fresh, uniquely-named throwaway
            database is always provisioned for isolation (see module docstring,
            "TEMPLATE-DATABASE OPTIMIZATION").
        env: environment to read the configuration from (defaults to ``os.environ``).

    The caller still owns ``alembic upgrade head`` and any seeding — run them
    against ``endpoint.owner_url()``.
    """
    config = external_postgres_config(env if env is not None else os.environ)
    if config is not None:
        with _external_database(
            config, owner_user=owner_user, owner_password=owner_password
        ) as endpoint:
            yield endpoint
        return

    with _container_database(
        image=image,
        owner_user=owner_user,
        owner_password=owner_password,
        db_name=db_name,
    ) as endpoint:
        yield endpoint
