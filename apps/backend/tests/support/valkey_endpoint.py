"""Valkey endpoint for integration tests — testcontainers OR an external server.

Same motivation as tests/support/postgres_endpoint.py: the CI runner uses the
Kubernetes executor (ADR-010), which has no Docker daemon, so testcontainers
cannot start anything and every integration test skips. A GitLab ``services:``
container attaches to the job pod without privileges — but then the suite must be
able to use a Valkey it did not start.

TWO MODES, ONE CONTRACT
-----------------------
Both modes yield the same thing the hand-rolled fixtures yielded: a
``redis://host:port/db`` URL string.

- **Container mode** (default, local): start ``image`` via testcontainers, skip
  cleanly when Docker is unreachable — the historical behaviour, unchanged.
- **External mode** (``KB_TEST_VALKEY_HOST`` set, e.g. CI): connect to the
  provided server.

ISOLATION IS RISKIER HERE THAN WITH POSTGRES
--------------------------------------------
Postgres gets a throwaway DATABASE per fixture, created and dropped. Valkey has
no cheap equivalent: the natural reset is ``FLUSHDB``, which is DESTRUCTIVE.

So external mode is FAIL-CLOSED. Before touching anything it checks ``DBSIZE``
and REFUSES to continue if the target database already holds keys, unless
``KB_TEST_VALKEY_ALLOW_FLUSH`` is set. A fresh CI service is empty, so the happy
path is unaffected; a variable mispointed at a real instance stops loudly instead
of destroying data. The default database index is 15 (the last of the default 16)
rather than 0, where real data almost always lives — that is blast-radius
reduction, not the actual protection; the guard is.

Cleanup runs on teardown so the next module starts clean. If a run crashes and
leaves keys behind, the next run refuses and tells you how to override — that is
deliberate: silently wiping is exactly the behaviour this guard exists to prevent.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from collections.abc import Iterator, Mapping
from typing import NamedTuple

import pytest

from tests.support.env_flags import is_truthy
from tests.support.readiness import wait_until_ready

#: Setting the host is what activates external mode.
HOST_ENV_VAR = "KB_TEST_VALKEY_HOST"
PORT_ENV_VAR = "KB_TEST_VALKEY_PORT"
DB_ENV_VAR = "KB_TEST_VALKEY_DB"
ALLOW_FLUSH_ENV_VAR = "KB_TEST_VALKEY_ALLOW_FLUSH"

_DEFAULT_PORT = 6379

#: Last of the 16 default databases — NOT 0, where real data usually lives.
_DEFAULT_DB = 15

#: Valkey logs this once it accepts connections (same string as Redis).
_READY_LOG = "Ready to accept connections"

_VALKEY_PORT = 6379


class ExternalValkey(NamedTuple):
    """An externally provisioned Valkey server (a GitLab ``services:`` container)."""

    host: str
    port: int
    db: int
    allow_flush: bool


def build_valkey_url(host: str, port: int, db: int) -> str:
    """Build the ``redis://`` URL. Same shape the hand-rolled fixtures produced."""
    return f"redis://{host}:{port}/{db}"


def _parse_int(raw: str | None, *, env_var: str, default: int, minimum: int, maximum: int) -> int:
    """Parse an integer env var, failing LOUDLY rather than defaulting on a typo."""
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{env_var} must be an integer, got {raw!r}") from exc
    if not minimum <= value <= maximum:
        raise ValueError(f"{env_var} must be within {minimum}..{maximum}, got {value}")
    return value


def external_valkey_config(env: Mapping[str, str]) -> ExternalValkey | None:
    """Return the external-server config, or ``None`` to use testcontainers."""
    host = env.get(HOST_ENV_VAR, "").strip()
    if not host:
        return None
    return ExternalValkey(
        host=host,
        port=_parse_int(
            env.get(PORT_ENV_VAR),
            env_var=PORT_ENV_VAR,
            default=_DEFAULT_PORT,
            minimum=1,
            maximum=65535,
        ),
        # Upper bound is generous: `databases` is configurable server-side.
        db=_parse_int(
            env.get(DB_ENV_VAR), env_var=DB_ENV_VAR, default=_DEFAULT_DB, minimum=0, maximum=65535
        ),
        allow_flush=is_truthy(env.get(ALLOW_FLUSH_ENV_VAR)),
    )


def flush_refusal(*, db_size: int, allow_flush: bool, db: int) -> str | None:
    """Return why we refuse to use this database, or ``None`` when it is safe.

    Fail-closed: a database with keys in it is assumed to be somebody's real data
    until proven otherwise by an explicit opt-in.
    """
    if allow_flush or db_size == 0:
        return None
    return (
        f"Refusing to use Valkey database {db}: it already holds {db_size} key(s). "
        f"The integration fixtures reset it with FLUSHDB, which would DESTROY that data. "
        f"Point {HOST_ENV_VAR}/{DB_ENV_VAR} at a throwaway database, or set "
        f"{ALLOW_FLUSH_ENV_VAR}=1 to flush it anyway (e.g. leftovers from a crashed run)."
    )


@contextlib.contextmanager
def _external_valkey(config: ExternalValkey) -> Iterator[str]:
    """Use an existing server, guarding against wiping real data."""
    import redis.asyncio as aioredis

    url = build_valkey_url(config.host, config.port, config.db)

    # El health check de GitLab no funciona con network_mode=host (ver readiness.py),
    # así que esperar acá es la ÚNICA garantía de que el service ya escucha.
    async def _ping() -> None:
        # socket_connect_timeout corto: sin él, un puerto FILTRADO (no "refused")
        # cuelga cada intento con el default del SO, y el loop de readiness deja de
        # estar acotado. El target es local, así que 3s sobra.
        client: aioredis.Redis = aioredis.from_url(
            url, decode_responses=True, socket_connect_timeout=3
        )
        try:
            await client.ping()
        finally:
            await client.aclose()

    wait_until_ready(lambda: asyncio.run(_ping()), what=f"Valkey en {config.host}:{config.port}")

    async def _prepare() -> None:
        client: aioredis.Redis = aioredis.from_url(url, decode_responses=True)
        try:
            refusal = flush_refusal(
                db_size=int(await client.dbsize()),
                allow_flush=config.allow_flush,
                db=config.db,
            )
            if refusal is not None:
                raise RuntimeError(refusal)
            await client.flushdb()
        finally:
            await client.aclose()

    async def _cleanup() -> None:
        client: aioredis.Redis = aioredis.from_url(url, decode_responses=True)
        try:
            await client.flushdb()
        finally:
            await client.aclose()

    asyncio.run(_prepare())
    try:
        yield url
    finally:
        # Suppressed: a failed cleanup must not mask the actual test outcome.
        with contextlib.suppress(Exception):
            asyncio.run(_cleanup())


@contextlib.contextmanager
def _container_valkey(image: str) -> Iterator[str]:
    """Start a Valkey testcontainer, skipping cleanly when Docker is unreachable.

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
        container = DockerContainer(image).with_exposed_ports(_VALKEY_PORT)
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/Valkey unavailable: {exc}")

    try:
        wait_for_logs(container, _READY_LOG, timeout=30)
        yield build_valkey_url(
            container.get_container_host_ip(),
            int(container.get_exposed_port(_VALKEY_PORT)),
            0,
        )
    finally:
        container.stop()


@contextlib.contextmanager
def valkey_endpoint(*, image: str, env: Mapping[str, str] | None = None) -> Iterator[str]:
    """Yield a usable ``redis://`` URL, from an external server or a container.

    Args:
        image: testcontainers image (container mode only).
        env: environment to read the configuration from (defaults to ``os.environ``).
    """
    config = external_valkey_config(env if env is not None else os.environ)
    if config is not None:
        with _external_valkey(config) as url:
            yield url
        return

    with _container_valkey(image) as url:
        yield url
