"""OpenSearch endpoint for integration tests — testcontainers OR an external server.

Same motivation as tests/support/postgres_endpoint.py: the CI runner uses the
Kubernetes executor (ADR-010), which has no Docker daemon, so testcontainers
cannot start anything and every integration test skips. A GitLab ``services:``
container attaches to the job pod without privileges — but then the suite must be
able to use an OpenSearch it did not start.

TWO MODES, ONE CONTRACT
-----------------------
Both modes yield the dict the hand-rolled fixture yielded: ``{"url": ...}``.

- **Container mode** (default, local): start ``image`` via testcontainers, skip
  cleanly when Docker is unreachable — the historical behaviour, unchanged.
- **External mode** (``KB_TEST_OPENSEARCH_URL`` set, e.g. CI): use the provided
  cluster.

THE GUARD MATTERS MORE HERE THAN ANYWHERE ELSE
----------------------------------------------
``test_embedding_pipeline.py`` indexes into ``mobeats-kb-chunks`` — the PRODUCTION
index name, not a test-suffixed one. ``test_opensearch_adapter.py`` derives
``mobeats-kb-chunks-test-*``. So every index the suite touches shares the
``mobeats-kb-chunks`` prefix, and cleaning up by that prefix on a real cluster
would delete production data.

Hence fail-closed: REFUSE if any index matching the prefix already exists, unless
``KB_TEST_OPENSEARCH_ALLOW_EXISTING_INDICES`` is set. A fresh CI service has none.
Teardown deletes only indices matching the prefix.

The fixture is ``scope="session"`` and the consuming tests already derive their own
index names, so external mode does not need to invent per-module isolation — it
matches the existing behaviour.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping, Sequence
from typing import Any, NamedTuple

import pytest

from tests.support.env_flags import is_truthy

#: Setting the URL is what activates external mode.
URL_ENV_VAR = "KB_TEST_OPENSEARCH_URL"
ALLOW_EXISTING_ENV_VAR = "KB_TEST_OPENSEARCH_ALLOW_EXISTING_INDICES"

#: Shared by every index the suite touches — and it IS the production index name.
TEST_INDEX_PREFIX = "mobeats-kb-chunks"

_OPENSEARCH_PORT = 9200

#: The JVM is slow to start; the health endpoint is the truth, not a log line.
_HEALTH_TIMEOUT = 90.0


class ExternalOpenSearch(NamedTuple):
    """An externally provisioned OpenSearch cluster (a GitLab ``services:`` container)."""

    url: str
    allow_existing: bool


def external_opensearch_config(env: Mapping[str, str]) -> ExternalOpenSearch | None:
    """Return the external-cluster config, or ``None`` to use testcontainers.

    A trailing slash is stripped: the adapter concatenates paths onto this base and
    would otherwise build ``//_search``.
    """
    url = env.get(URL_ENV_VAR, "").strip().rstrip("/")
    if not url:
        return None
    return ExternalOpenSearch(
        url=url,
        allow_existing=is_truthy(env.get(ALLOW_EXISTING_ENV_VAR)),
    )


def index_refusal(*, existing: Sequence[str], allow_existing: bool) -> str | None:
    """Return why we refuse to use this cluster, or ``None`` when it is safe.

    Fail-closed: indices under our prefix are assumed to be somebody's real data
    until proven otherwise by an explicit opt-in.
    """
    if allow_existing or not existing:
        return None
    listed = ", ".join(sorted(existing))
    return (
        f"Refusing to use this OpenSearch cluster: it already holds indices matching "
        f"{TEST_INDEX_PREFIX!r} ({listed}). The integration fixtures delete indices under "
        f"that prefix on teardown, and {TEST_INDEX_PREFIX!r} is the PRODUCTION index name, "
        f"so this would DESTROY real data. Point {URL_ENV_VAR} at a throwaway cluster, or "
        f"set {ALLOW_EXISTING_ENV_VAR}=1 to proceed anyway (e.g. leftovers from a "
        f"crashed run)."
    )


def _request(url: str, *, method: str = "GET", timeout: float = 10.0) -> tuple[int, str]:
    """Minimal HTTP call — setup/teardown only; tests use the real adapter."""
    request = urllib.request.Request(url, method=method)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def _matching_indices(base_url: str) -> list[str]:
    """List indices whose name starts with the test prefix (empty when none exist)."""
    status, body = _request(f"{base_url}/{TEST_INDEX_PREFIX}*/_settings")
    if status == 404 or not body.strip():
        return []
    if status != 200:
        raise RuntimeError(f"OpenSearch returned {status} listing indices: {body[:200]}")
    return list(json.loads(body).keys())


def _delete_matching_indices(base_url: str) -> None:
    """Delete every index under the test prefix. ``ignore_unavailable`` keeps it idempotent."""
    _request(
        f"{base_url}/{TEST_INDEX_PREFIX}*?ignore_unavailable=true",
        method="DELETE",
        timeout=30.0,
    )


def _wait_for_health(base_url: str, *, timeout: float = _HEALTH_TIMEOUT) -> None:
    """Poll ``_cluster/health`` until status is yellow or green.

    Not ``wait_for_logs``: the log pattern is brittle and the JVM cold start is slow.
    A single-node cluster settles on ``yellow`` (no replicas), so green alone would hang.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            status, body = _request(f"{base_url}/_cluster/health", timeout=3.0)
            if status == 200 and json.loads(body).get("status") in ("yellow", "green"):
                return
        except Exception:  # noqa: BLE001 - polling until ready
            pass
        time.sleep(1.0)
    pytest.fail(f"OpenSearch health check timed out after {timeout}s at {base_url}")


@contextlib.contextmanager
def _external_opensearch(config: ExternalOpenSearch) -> Iterator[dict[str, Any]]:
    """Use an existing cluster, guarding against deleting real indices."""
    _wait_for_health(config.url)

    refusal = index_refusal(
        existing=_matching_indices(config.url),
        allow_existing=config.allow_existing,
    )
    if refusal is not None:
        raise RuntimeError(refusal)

    try:
        yield {"url": config.url}
    finally:
        # Suppressed: a failed cleanup must not mask the actual test outcome.
        with contextlib.suppress(Exception):
            _delete_matching_indices(config.url)


@contextlib.contextmanager
def _container_opensearch(image: str) -> Iterator[dict[str, Any]]:
    """Start an OpenSearch testcontainer, skipping cleanly when Docker is unreachable.

    Security plugin disabled to match the local chart (no auth in tests); heap capped
    at 512m. Ryuk is disabled (unreliable on Docker Desktop for Windows) and cleanup
    is explicit in ``finally``.
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
    except ImportError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        container = (
            DockerContainer(image)
            .with_exposed_ports(_OPENSEARCH_PORT)
            .with_env("discovery.type", "single-node")
            .with_env("DISABLE_SECURITY_PLUGIN", "true")
            .with_env("DISABLE_INSTALL_DEMO_CONFIG", "true")
            .with_env("OPENSEARCH_JAVA_OPTS", "-Xms512m -Xmx512m")
        )
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/OpenSearch unavailable: {exc}")

    try:
        time.sleep(2.0)  # let Docker Desktop map the port (Windows gotcha)
        url = (
            f"http://{container.get_container_host_ip()}"
            f":{int(container.get_exposed_port(_OPENSEARCH_PORT))}"
        )
        _wait_for_health(url)
        yield {"url": url}
    finally:
        container.stop()


@contextlib.contextmanager
def opensearch_endpoint(
    *, image: str, env: Mapping[str, str] | None = None
) -> Iterator[dict[str, Any]]:
    """Yield the OpenSearch fixture payload, from an external cluster or a container.

    Args:
        image: testcontainers image (container mode only).
        env: environment to read the configuration from (defaults to ``os.environ``).
    """
    config = external_opensearch_config(env if env is not None else os.environ)
    if config is not None:
        with _external_opensearch(config) as payload:
            yield payload
        return

    with _container_opensearch(image) as payload:
        yield payload
