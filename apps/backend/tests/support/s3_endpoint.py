"""S3/MinIO endpoint for integration tests — testcontainers OR an external server.

Same motivation as tests/support/postgres_endpoint.py: the CI runner uses the
Kubernetes executor (ADR-010), which has no Docker daemon, so testcontainers
cannot start anything and every integration test skips. A GitLab ``services:``
container attaches to the job pod without privileges — but then the suite must be
able to use a MinIO it did not start.

TWO MODES, ONE CONTRACT
-----------------------
Both modes yield the dict the hand-rolled fixture yielded:
``{"endpoint_url", "access_key", "secret_key", "bucket_raw"}``.

- **Container mode** (default, local): start ``image`` via testcontainers, skip
  cleanly when Docker is unreachable — the historical behaviour, unchanged.
- **External mode** (``KB_TEST_S3_ENDPOINT_URL`` set, e.g. CI): use the provided
  server.

ISOLATION IS ALREADY SESSION-WIDE
---------------------------------
Unlike Postgres, which gets a throwaway database per fixture, the MinIO fixture is
``scope="session"``: all modules already share one bucket today, in container mode
too. External mode therefore does NOT invent per-module isolation — it matches the
existing behaviour. What it adds is a guard, for the same reason as Valkey: a
variable mispointed at a real MinIO/S3 must not scribble test objects into
somebody's real bucket.

FAIL-CLOSED, and it cleans up what it created:
- bucket absent  → create it → on teardown, empty it AND delete it.
- bucket present but empty → use it → on teardown, empty it (leave the bucket).
- bucket present and NON-empty → REFUSE, unless
  ``KB_TEST_S3_ALLOW_NON_EMPTY_BUCKET`` is set.

THE BUCKET NAME IS DELIBERATELY NOT CONFIGURABLE
------------------------------------------------
``test_storage_s3.py``, ``test_ingestion_pipeline.py`` and ``test_b3_e2e.py`` each
hardcode ``_BUCKET = "mobeats-kb-raw"`` instead of reading ``bucket_raw`` off the
fixture. A bucket-name env var would be a footgun: it would move the fixture's
bucket while those modules kept writing to the old name, failing for a reason
nobody could see. The name stays pinned to :data:`TEST_BUCKET` until they read it
from the fixture — which is worth doing, and is tracked as debt.
"""

from __future__ import annotations

import contextlib
import os
import time
import urllib.request
from collections.abc import Iterator, Mapping
from typing import Any, NamedTuple

import pytest

from tests.support.env_flags import is_truthy
from tests.support.readiness import wait_until_ready

#: Setting the endpoint is what activates external mode.
ENDPOINT_ENV_VAR = "KB_TEST_S3_ENDPOINT_URL"
ACCESS_KEY_ENV_VAR = "KB_TEST_S3_ACCESS_KEY"
SECRET_KEY_ENV_VAR = "KB_TEST_S3_SECRET_KEY"
ALLOW_NON_EMPTY_ENV_VAR = "KB_TEST_S3_ALLOW_NON_EMPTY_BUCKET"

#: Pinned, NOT configurable — see the module docstring.
TEST_BUCKET = "mobeats-kb-raw"

#: Pinned image, pinned REGISTRY and pinned DIGEST. MinIO stopped publishing an
#: official image: Docker Hub's ``minio/minio`` went away first (404) and then
#: ``quay.io/minio/minio`` (401), each time breaking every fresh machine while
#: passing on any box that still had the layer cached. ``pgsty/minio`` is the
#: Pigsty project's build of MinIO from source (same binary, same ``server /data``).
#: It is a third party, so it is pinned by digest too: a rewritten tag fails the
#: pull instead of silently running something else. Test-only, never production.
#: Both callers read THIS constant, and CI mirrors it in ``.gitlab/ci/test.yml``.
MINIO_IMAGE = (
    "pgsty/minio:RELEASE.2026-08-04T00-00-00Z"
    "@sha256:b6bfe7239bfc83fb90d31612d9704d86039dd714f7904b3f1ad68f211e602372"
)

_DEFAULT_ACCESS_KEY = "minioadmin"
_DEFAULT_SECRET_KEY = "minioadmin"  # throwaway test credential

_MINIO_PORT = 9000
_REGION = "us-east-1"


class ExternalS3(NamedTuple):
    """An externally provisioned S3-compatible server (a GitLab ``services:`` MinIO)."""

    endpoint_url: str
    access_key: str
    secret_key: str
    allow_non_empty: bool


def external_s3_config(env: Mapping[str, str]) -> ExternalS3 | None:
    """Return the external-server config, or ``None`` to use testcontainers.

    Secrets are NOT stripped — trailing whitespace can be part of a real secret.
    """
    endpoint = env.get(ENDPOINT_ENV_VAR, "").strip()
    if not endpoint:
        return None
    return ExternalS3(
        endpoint_url=endpoint,
        access_key=env.get(ACCESS_KEY_ENV_VAR) or _DEFAULT_ACCESS_KEY,
        secret_key=env.get(SECRET_KEY_ENV_VAR) or _DEFAULT_SECRET_KEY,
        allow_non_empty=is_truthy(env.get(ALLOW_NON_EMPTY_ENV_VAR)),
    )


def bucket_refusal(*, exists: bool, object_count: int, allow_non_empty: bool) -> str | None:
    """Return why we refuse to use the bucket, or ``None`` when it is safe.

    Fail-closed: a bucket with objects in it is assumed to be somebody's real data
    until proven otherwise by an explicit opt-in.
    """
    if allow_non_empty or not exists or object_count == 0:
        return None
    return (
        f"Refusing to use S3 bucket {TEST_BUCKET!r}: it already holds {object_count} "
        f"object(s). The integration fixtures write and delete objects there and empty "
        f"it on teardown, which would DESTROY that data. Point {ENDPOINT_ENV_VAR} at a "
        f"throwaway service, or set {ALLOW_NON_EMPTY_ENV_VAR}=1 to use it anyway "
        f"(e.g. leftovers from a crashed run)."
    )


def _client(config_endpoint: str, access_key: str, secret_key: str) -> Any:
    """Build a sync boto3 S3 client (setup/teardown only — tests use the real adapter).

    Timeouts CORTOS y sin reintentos internos a propósito. Los defaults de botocore
    (connect_timeout 60s, 5 reintentos) se multiplican por los intentos del loop de
    readiness: contra un endpoint caído, 30 intentos se vuelven MINUTOS y el job
    queda colgado en vez de fallar rápido, rompiendo la cota que promete readiness.py.
    El target es siempre local (un `services:` o un contenedor), así que 3s alcanza.
    """
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=config_endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=_REGION,
        config=Config(
            signature_version="s3v4",
            connect_timeout=3,
            read_timeout=10,
            retries={"max_attempts": 1, "mode": "standard"},
        ),
    )


def _bucket_exists(client: Any) -> bool:
    return TEST_BUCKET in [b["Name"] for b in client.list_buckets().get("Buckets", [])]


def _count_objects(client: Any, *, limit: int = 1000) -> int:
    """Count objects in the test bucket (capped — we only need "is it empty?")."""
    response = client.list_objects_v2(Bucket=TEST_BUCKET, MaxKeys=limit)
    return int(response.get("KeyCount", 0))


def _empty_bucket(client: Any) -> None:
    """Delete every object in the test bucket, paginating."""
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=TEST_BUCKET):
        keys = [{"Key": item["Key"]} for item in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=TEST_BUCKET, Delete={"Objects": keys})


def _endpoint_payload(endpoint_url: str, access_key: str, secret_key: str) -> dict[str, Any]:
    """The dict shape the fixture has always yielded."""
    return {
        "endpoint_url": endpoint_url,
        "access_key": access_key,
        "secret_key": secret_key,
        "bucket_raw": TEST_BUCKET,
    }


@contextlib.contextmanager
def _external_s3(config: ExternalS3) -> Iterator[dict[str, Any]]:
    """Use an existing server, guarding against writing into a real bucket."""
    client = _client(config.endpoint_url, config.access_key, config.secret_key)

    # El health check de GitLab no funciona con network_mode=host (ver readiness.py),
    # así que esperar acá es la ÚNICA garantía de que el service ya responde.
    # list_buckets es la sonda: valida que la API S3 esté sirviendo, no sólo el
    # endpoint /health (que responde 200 antes de que la API acepte pedidos).
    wait_until_ready(
        lambda: client.list_buckets() is not None,
        what=f"MinIO en {config.endpoint_url}",
    )

    existed = _bucket_exists(client)
    refusal = bucket_refusal(
        exists=existed,
        object_count=_count_objects(client) if existed else 0,
        allow_non_empty=config.allow_non_empty,
    )
    if refusal is not None:
        raise RuntimeError(refusal)

    if not existed:
        client.create_bucket(Bucket=TEST_BUCKET)
    else:
        _empty_bucket(client)

    try:
        yield _endpoint_payload(config.endpoint_url, config.access_key, config.secret_key)
    finally:
        # Suppressed: a failed cleanup must not mask the actual test outcome.
        with contextlib.suppress(Exception):
            _empty_bucket(client)
            # Only remove the bucket if WE created it — never delete one we found.
            if not existed:
                client.delete_bucket(Bucket=TEST_BUCKET)


def _wait_for_health(endpoint_url: str, *, timeout: float = 30.0) -> None:
    """Poll MinIO's /minio/health/live until it answers 200.

    The health endpoint comes up before the S3 API is fully ready, hence the poll
    rather than a single check.
    """
    health_url = f"{endpoint_url}/minio/health/live"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=2) as response:  # noqa: S310
                if response.status == 200:
                    return
        except Exception:  # noqa: BLE001 - polling until ready
            time.sleep(0.5)
    pytest.fail(f"MinIO health check timed out after {timeout}s at {health_url}")


@contextlib.contextmanager
def _container_s3(image: str) -> Iterator[dict[str, Any]]:
    """Start a MinIO testcontainer, skipping cleanly when Docker is unreachable.

    Ryuk (the testcontainers reaper) is disabled because it is unreliable on Docker
    Desktop for Windows; cleanup is explicit in ``finally``.
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
    except ImportError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        from testcontainers.core.waiting_utils import wait_for_logs

        container = (
            DockerContainer(image)
            .with_exposed_ports(_MINIO_PORT)
            .with_env("MINIO_ROOT_USER", _DEFAULT_ACCESS_KEY)
            .with_env("MINIO_ROOT_PASSWORD", _DEFAULT_SECRET_KEY)
            .with_command("server /data --console-address ':9001'")
        )
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/MinIO unavailable: {exc}")

    try:
        # Waiting for the "API:" line also guarantees the port mapping is populated
        # before get_exposed_port (Docker Desktop Windows gotcha).
        wait_for_logs(container, r"API:", timeout=60)
        time.sleep(1.0)  # let Docker Desktop finish mapping the port on Windows

        endpoint_url = (
            f"http://{container.get_container_host_ip()}"
            f":{int(container.get_exposed_port(_MINIO_PORT))}"
        )
        _wait_for_health(endpoint_url)

        client = _client(endpoint_url, _DEFAULT_ACCESS_KEY, _DEFAULT_SECRET_KEY)
        if not _bucket_exists(client):
            client.create_bucket(Bucket=TEST_BUCKET)

        yield _endpoint_payload(endpoint_url, _DEFAULT_ACCESS_KEY, _DEFAULT_SECRET_KEY)
    finally:
        container.stop()


@contextlib.contextmanager
def s3_endpoint(*, image: str, env: Mapping[str, str] | None = None) -> Iterator[dict[str, Any]]:
    """Yield the MinIO fixture payload, from an external server or a container.

    Args:
        image: testcontainers image (container mode only).
        env: environment to read the configuration from (defaults to ``os.environ``).
    """
    config = external_s3_config(env if env is not None else os.environ)
    if config is not None:
        with _external_s3(config) as payload:
            yield payload
        return

    with _container_s3(image) as payload:
        yield payload
