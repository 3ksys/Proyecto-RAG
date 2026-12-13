"""S3StorageAdapter — concrete implementation of StoragePort using aioboto3.

Compatible with MinIO (local, dev/test) and AWS S3 (production) via configuration:
- endpoint_url="http://minio-host:9000" → MinIO
- endpoint_url=None                     → AWS S3 real (aioboto3 default)

NO hardcoded credentials, URLs, or bucket names. All config comes from the
constructor (injected from Settings at the composition root).

Hexagonal rule: boto3/aioboto3/botocore MUST ONLY be imported here.
The domain, application layer, and ports NEVER import these SDKs.

Error translation (requirement: manejo-de-errores-de-storage):
- botocore.exceptions.ClientError with code 'NoSuchKey' → StorageKeyNotFoundError
- botocore.exceptions.ClientError with code 'NoSuchBucket' → StorageUnavailableError
  (missing/misconfigured bucket is an infra/config error, NOT a 'key not found')
- Permanent 4xx (AccessDenied, InvalidBucketName, NoSuchBucket) → StoragePermanentError
  (should NOT be retried by the worker — different from transient unavailability)
- botocore.exceptions.EndpointConnectionError / known network errors → StorageUnavailableError
All are defined in ports/storage_port.py — callers catch them without importing botocore.

IAM/IRSA: when access_key/secret_key are None, boto's default credential chain is
used (EC2 instance profile, EKS IRSA, environment variables). No override is injected.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from typing import Any, cast

import aioboto3
from botocore.exceptions import BotoCoreError, ClientError, EndpointConnectionError

from mobeats_kb.ports.storage_port import (
    StorageKeyNotFoundError,
    StoragePermanentError,
    StoragePort,
    StorageUnavailableError,
    StoredObject,
)

# Block size of ``open_object`` (design D18): small enough that the pod's 1 Gi limit never
# sees a whole object, large enough that the per-block overhead is negligible.
_STREAM_CHUNK_BYTES = 64 * 1024

# Error codes that indicate permanent configuration failures (should NOT be retried).
_PERMANENT_ERROR_CODES = frozenset(
    {
        "AccessDenied",
        "NoSuchBucket",
        "InvalidBucketName",
        "SignatureDoesNotMatch",
        "InvalidAccessKeyId",
        "AuthorizationHeaderMalformed",
    }
)

# Error codes that indicate a missing object (key not found in a valid bucket).
_NOT_FOUND_ERROR_CODES = frozenset(
    {
        "NoSuchKey",
    }
)


class S3StorageAdapter(StoragePort):
    """Async S3-compatible storage adapter backed by aioboto3.

    Swap between MinIO (local/dev) and AWS S3 (production) by changing config only:
        MinIO:   endpoint_url="http://mobeats-kb-minio:9000"
        AWS S3:  endpoint_url=None  (aioboto3 uses the default S3 endpoint)

    IRSA/IAM: pass access_key=None / secret_key=None to use boto's default credential
    chain (instance profile, EKS IRSA). Pass explicit values for MinIO or static keys.

    Args:
        endpoint_url: Custom endpoint for MinIO or compatible services.
                      Pass None to target AWS S3 real.
        access_key: AWS access key ID (or MinIO root user). None = use boto default chain.
        secret_key: AWS secret access key (or MinIO root password). None = use boto default chain.
        region: AWS region name (MinIO ignores this but aioboto3 requires it).
        bucket_raw: Default raw bucket name (used as default in composition root).
    """

    def __init__(
        self,
        *,
        endpoint_url: str | None,
        access_key: str | None,
        secret_key: str | None,
        region: str,
        bucket_raw: str,
    ) -> None:
        self._session = aioboto3.Session()
        self._client_kwargs: dict[str, object] = {
            "endpoint_url": endpoint_url,
            "region_name": region,
        }
        # Only inject credentials when provided — None means "use boto default chain"
        # (EC2 instance profile, EKS IRSA, AWS_ACCESS_KEY_ID env var, etc.).
        # Injecting None/empty string overrides the chain and breaks signing.
        if access_key is not None:
            self._client_kwargs["aws_access_key_id"] = access_key
        if secret_key is not None:
            self._client_kwargs["aws_secret_access_key"] = secret_key
        self._bucket_raw = bucket_raw

    async def put_object(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Upload an object to the storage backend.

        Args:
            bucket: Target bucket name.
            key: Object key (path within the bucket).
            data: Raw bytes to upload.
            content_type: MIME type of the object.

        Raises:
            StoragePermanentError: For permanent config errors (AccessDenied, NoSuchBucket, …).
                                   The worker MUST NOT retry these.
            StorageUnavailableError: If the storage backend is transiently unreachable.
        """
        try:
            async with self._session.client("s3", **self._client_kwargs) as s3:
                await s3.put_object(
                    Bucket=bucket,
                    Key=key,
                    Body=data,
                    ContentType=content_type,
                )
        except EndpointConnectionError as exc:
            raise StorageUnavailableError(
                f"Storage backend unreachable for put_object(bucket={bucket!r}, key={key!r}): {exc}"
            ) from exc
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in _PERMANENT_ERROR_CODES:
                raise StoragePermanentError(
                    f"Permanent storage error on put_object(bucket={bucket!r}, key={key!r}): "
                    f"[{error_code}] {exc}"
                ) from exc
            raise StorageUnavailableError(
                f"Storage error on put_object(bucket={bucket!r}, key={key!r}): {exc}"
            ) from exc

    async def get_object(self, bucket: str, key: str) -> bytes:
        """Download an object from the storage backend.

        Args:
            bucket: Source bucket name.
            key: Object key to download.

        Returns:
            The raw bytes of the object.

        Raises:
            StorageKeyNotFoundError: If the key does not exist in the bucket.
            StoragePermanentError: For permanent config errors (AccessDenied, NoSuchBucket, …).
            StorageUnavailableError: If the storage backend is transiently unreachable.
        """
        try:
            async with self._session.client("s3", **self._client_kwargs) as s3:
                response = await s3.get_object(Bucket=bucket, Key=key)
                body = response["Body"]
                # body.read() es Any (aioboto3 sin tipos); el contrato S3 garantiza bytes.
                return cast(bytes, await body.read())
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in _NOT_FOUND_ERROR_CODES:
                raise StorageKeyNotFoundError(
                    f"Object not found: bucket={bucket!r}, key={key!r}"
                ) from exc
            if error_code in _PERMANENT_ERROR_CODES:
                raise StoragePermanentError(
                    f"Permanent storage error on get_object(bucket={bucket!r}, key={key!r}): "
                    f"[{error_code}] {exc}"
                ) from exc
            raise StorageUnavailableError(
                f"Storage error on get_object(bucket={bucket!r}, key={key!r}): {exc}"
            ) from exc
        except EndpointConnectionError as exc:
            raise StorageUnavailableError(
                f"Storage backend unreachable for get_object(bucket={bucket!r}, key={key!r}): {exc}"
            ) from exc

    async def open_object(self, bucket: str, key: str) -> StoredObject:
        """Open an object and hand back its bytes as 64 KiB blocks (design D18).

        The ``GetObject`` request is issued HERE, not on the first iteration, so a missing
        key raises before any block exists. The client context stays open for as long as
        the object is being consumed and is closed by ``StoredObject.close`` (idempotent),
        by exhausting the iteration, or by a mid-stream failure.

        Raises:
            StorageKeyNotFoundError: the key does not exist.
            StoragePermanentError: permanent config errors (AccessDenied, NoSuchBucket, ...).
            StorageUnavailableError: the backend is unreachable, here or mid-stream.
        """
        stack = AsyncExitStack()
        try:
            s3 = await stack.enter_async_context(self._session.client("s3", **self._client_kwargs))
            response = await s3.get_object(Bucket=bucket, Key=key)
            body: Any = response["Body"]
            stack.callback(body.close)
            content_length = int(response["ContentLength"])
        except ClientError as exc:
            await stack.aclose()
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in _NOT_FOUND_ERROR_CODES:
                raise StorageKeyNotFoundError(
                    f"Object not found: bucket={bucket!r}, key={key!r}"
                ) from exc
            if error_code in _PERMANENT_ERROR_CODES:
                raise StoragePermanentError(
                    f"Permanent storage error on open_object(bucket={bucket!r}, key={key!r}): "
                    f"[{error_code}] {exc}"
                ) from exc
            raise StorageUnavailableError(
                f"Storage error on open_object(bucket={bucket!r}, key={key!r}): {exc}"
            ) from exc
        except EndpointConnectionError as exc:
            await stack.aclose()
            raise StorageUnavailableError(
                f"Storage backend unreachable for open_object(bucket={bucket!r}, "
                f"key={key!r}): {exc}"
            ) from exc
        except BaseException:
            await stack.aclose()
            raise

        closed = False

        async def close() -> None:
            nonlocal closed
            if closed:
                return
            closed = True
            await stack.aclose()

        async def blocks() -> AsyncIterator[bytes]:
            try:
                async for block in body.iter_chunks(_STREAM_CHUNK_BYTES):
                    yield block
            except BotoCoreError as exc:
                raise StorageUnavailableError(
                    f"Storage stream failed for open_object(bucket={bucket!r}, key={key!r}): {exc}"
                ) from exc
            finally:
                await close()

        return StoredObject(chunks=blocks(), content_length=content_length, close=close)

    async def delete_object(self, bucket: str, key: str) -> None:
        """Delete an object from the storage backend.

        Args:
            bucket: Bucket name.
            key: Object key to delete.

        Raises:
            StoragePermanentError: For permanent config errors (AccessDenied, NoSuchBucket, …).
            StorageUnavailableError: If the storage backend is transiently unreachable.

        Note: S3 delete_object is idempotent — deleting a nonexistent key does NOT raise.
        """
        try:
            async with self._session.client("s3", **self._client_kwargs) as s3:
                await s3.delete_object(Bucket=bucket, Key=key)
        except EndpointConnectionError as exc:
            raise StorageUnavailableError(
                f"Storage backend unreachable for delete_object(bucket={bucket!r}, "
                f"key={key!r}): {exc}"
            ) from exc
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in _PERMANENT_ERROR_CODES:
                raise StoragePermanentError(
                    f"Permanent storage error on delete_object(bucket={bucket!r}, key={key!r}): "
                    f"[{error_code}] {exc}"
                ) from exc
            raise StorageUnavailableError(
                f"Storage error on delete_object(bucket={bucket!r}, key={key!r}): {exc}"
            ) from exc
