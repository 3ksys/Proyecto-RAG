"""Integration tests for S3StorageAdapter against a REAL MinIO container (Fase 5.1).

Uses the ``minio_container`` session-scoped fixture (added to conftest.py, Fase 0.3).
Tests the full put → get → delete cycle against a real MinIO instance.

Strict TDD: written BEFORE the adapter exists (RED phase).
Requires Docker daemon running; skips cleanly if unavailable.

All tests use pytest.mark.integration.
TESTCONTAINERS_RYUK_DISABLED=true is set in the fixture (gotcha Windows).
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration

_BUCKET = "mobeats-kb-raw"


# ---------------------------------------------------------------------------
# Scenario: put_object uploads bytes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_put_object_uploads_bytes(minio_container: dict) -> None:
    """put_object MUST upload bytes to MinIO without raising.

    GIVEN a configured S3StorageAdapter pointing at the MinIO testcontainer
    AND bucket mobeats-kb-raw exists
    WHEN put_object is called with key="raw/test-upload.txt" and data=b"hello minio"
    THEN no exception is raised AND get_object returns the same bytes.
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url=minio_container["endpoint_url"],
        access_key=minio_container["access_key"],
        secret_key=minio_container["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )

    await adapter.put_object(
        bucket=_BUCKET,
        key="raw/test-upload.txt",
        data=b"hello minio",
        content_type="text/plain",
    )

    # Verify the object exists by getting it
    result = await adapter.get_object(bucket=_BUCKET, key="raw/test-upload.txt")
    assert result == b"hello minio"


# ---------------------------------------------------------------------------
# Scenario: get_object returns exact bytes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_object_returns_exact_bytes(minio_container: dict) -> None:
    """get_object MUST return exactly the same bytes that were uploaded.

    GIVEN an object uploaded with put_object(key="raw/source-1.txt", data=b"original")
    WHEN get_object is called with the same key
    THEN the return value is EXACTLY b"original" (no truncation, no corruption).
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url=minio_container["endpoint_url"],
        access_key=minio_container["access_key"],
        secret_key=minio_container["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )

    original = b"original_bytes_check_1234567890"
    await adapter.put_object(bucket=_BUCKET, key="raw/source-1.txt", data=original)

    result = await adapter.get_object(bucket=_BUCKET, key="raw/source-1.txt")
    assert result == original


# ---------------------------------------------------------------------------
# Scenario: delete_object removes the object
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_delete_object_removes_object(minio_container: dict) -> None:
    """delete_object MUST remove the object from the bucket.

    GIVEN an existing object in the bucket
    WHEN delete_object is called
    THEN a subsequent get_object raises StorageKeyNotFoundError (object is gone).
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
    from mobeats_kb.ports.storage_port import StorageKeyNotFoundError

    adapter = S3StorageAdapter(
        endpoint_url=minio_container["endpoint_url"],
        access_key=minio_container["access_key"],
        secret_key=minio_container["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )

    # Upload first
    await adapter.put_object(bucket=_BUCKET, key="raw/to-delete.txt", data=b"delete me")

    # Delete
    await adapter.delete_object(bucket=_BUCKET, key="raw/to-delete.txt")

    # Get should now raise StorageKeyNotFoundError
    with pytest.raises(StorageKeyNotFoundError):
        await adapter.get_object(bucket=_BUCKET, key="raw/to-delete.txt")


# ---------------------------------------------------------------------------
# Scenario: put_object with content_type
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_put_object_with_content_type(minio_container: dict) -> None:
    """put_object MUST accept a custom content_type and store the object.

    GIVEN a configured adapter
    WHEN put_object is called with content_type="application/pdf"
    THEN no exception is raised AND the object is retrievable.
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url=minio_container["endpoint_url"],
        access_key=minio_container["access_key"],
        secret_key=minio_container["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )

    pdf_bytes = b"%PDF-1.4 fake pdf content for test"
    await adapter.put_object(
        bucket=_BUCKET,
        key="raw/source-1.pdf",
        data=pdf_bytes,
        content_type="application/pdf",
    )

    result = await adapter.get_object(bucket=_BUCKET, key="raw/source-1.pdf")
    assert result == pdf_bytes


# ---------------------------------------------------------------------------
# Scenario: get_object of nonexistent key raises domain error (NOT ClientError)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_nonexistent_key_raises_domain_error(minio_container: dict) -> None:
    """get_object of a nonexistent key MUST raise StorageKeyNotFoundError.

    The caller MUST NOT need to import boto3/botocore to catch this exception.
    ClientError from botocore MUST NOT propagate outside the adapter.
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
    from mobeats_kb.ports.storage_port import StorageKeyNotFoundError

    adapter = S3StorageAdapter(
        endpoint_url=minio_container["endpoint_url"],
        access_key=minio_container["access_key"],
        secret_key=minio_container["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )

    with pytest.raises(StorageKeyNotFoundError):
        await adapter.get_object(bucket=_BUCKET, key="nonexistent/file.pdf")

    # Verify we are NOT leaking ClientError (botocore)
    try:
        import botocore.exceptions

        client_error = botocore.exceptions.ClientError
    except ImportError:
        client_error = Exception  # type: ignore[assignment]

    # The raised exception MUST NOT be a ClientError instance
    exc: Exception | None = None
    try:
        await adapter.get_object(bucket=_BUCKET, key="nonexistent/another.pdf")
    except StorageKeyNotFoundError as e:
        exc = e
    except Exception as e:
        pytest.fail(
            f"Expected StorageKeyNotFoundError, got {type(e).__name__}: {e}. "
            "The adapter MUST translate botocore.exceptions.ClientError to domain exceptions."
        )

    assert exc is not None, "Expected StorageKeyNotFoundError to be raised"
    # Verify it is NOT a ClientError subclass
    assert not isinstance(exc, client_error), (
        "StorageKeyNotFoundError MUST NOT be a subclass of ClientError — "
        "callers must not import botocore to catch it."
    )


# ---------------------------------------------------------------------------
# Scenario: connection error raises StorageUnavailableError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_connection_error_raises_storage_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the endpoint is unreachable, ANY operation MUST raise StorageUnavailableError.

    This verifies that EndpointConnectionError / connection refused from botocore
    is translated to a domain exception that callers can catch WITHOUT importing boto3.
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
    from mobeats_kb.ports.storage_port import StorageUnavailableError

    # Un solo intento en vez de los reintentos con backoff que botocore hace por
    # defecto. NO debilita lo que el test afirma: la traduccion de
    # EndpointConnectionError -> StorageUnavailableError es identica con 1 intento
    # o con 5; los reintentos solo repiten la misma conexion rechazada.
    #
    # Medido el 2026-08-14: 20.22s -> 2.33s. Era el test mas lento de toda la
    # suite de integracion por un margen enorme, y el segundo mas lento en
    # `call` (el resto del top son `setup` de containers).
    monkeypatch.setenv("AWS_MAX_ATTEMPTS", "1")

    # Point at a port where nothing is listening
    adapter = S3StorageAdapter(
        endpoint_url="http://127.0.0.1:19999",  # nothing listening here
        access_key="dummy",
        secret_key="dummy",  # noqa: S106 - test credentials
        region="us-east-1",
        bucket_raw=_BUCKET,
    )

    with pytest.raises(StorageUnavailableError):
        await adapter.put_object(
            bucket=_BUCKET,
            key="raw/unreachable.txt",
            data=b"this will fail",
        )


# ---------------------------------------------------------------------------
# Scenario: adapter works with MinIO endpoint (agnosticidad confirmed against real MinIO)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_adapter_works_with_minio_endpoint(minio_container: dict) -> None:
    """The adapter MUST work correctly with a MinIO endpoint_url (real container).

    This is the positive agnosticidad test: with a MinIO endpoint the adapter
    performs put + get just like with AWS S3 (only config differs).
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url=minio_container["endpoint_url"],
        access_key=minio_container["access_key"],
        secret_key=minio_container["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )

    data = b"agnosticidad test data minio"
    await adapter.put_object(bucket=_BUCKET, key="raw/agnostic-minio.bin", data=data)
    result = await adapter.get_object(bucket=_BUCKET, key="raw/agnostic-minio.bin")
    assert result == data
