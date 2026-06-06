"""StoragePort - abstract interface for object storage (S3 API).

Local adapter: MinIO. AWS adapter: AWS S3.
The domain never imports boto3/aioboto3/botocore directly.

Domain exceptions are defined HERE (not in the adapter) so callers in the
application layer can catch them WITHOUT importing from infrastructure.
The adapter translates botocore.exceptions.ClientError / EndpointConnectionError
into these typed domain exceptions:

- StorageKeyNotFoundError: object key does not exist (NoSuchKey) — may retry.
- StorageUnavailableError: transient network failure — may retry.
- StoragePermanentError: permanent config error (AccessDenied, NoSuchBucket, …) — MUST NOT retry.
"""

from __future__ import annotations

import abc


class StorageError(Exception):
    """Base class for storage-related domain errors.

    Raised when object storage operations fail. Callers catch these without
    importing boto3 or botocore — the adapter translates SDK exceptions here.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class StorageKeyNotFoundError(StorageError):
    """Raised when get_object is called for a key that does not exist in the bucket.

    Maps to: botocore.exceptions.ClientError with error code 'NoSuchKey' or '404'.
    Callers in the application layer catch this without importing botocore.
    """


class StorageUnavailableError(StorageError):
    """Raised when the storage backend is transiently unreachable or the connection fails.

    Maps to: botocore.exceptions.EndpointConnectionError, connection refused,
    or any other network-level failure when contacting MinIO / AWS S3.

    Semantics: TRANSIENT — the worker may retry on this exception.
    Do NOT raise this for permanent config errors (AccessDenied, NoSuchBucket) — use
    StoragePermanentError for those.
    """


class StoragePermanentError(StorageError):
    """Raised for permanent, non-retryable storage configuration errors.

    Maps to: AccessDenied, NoSuchBucket, InvalidBucketName, SignatureDoesNotMatch, etc.

    Semantics: PERMANENT — the worker MUST NOT retry. These indicate misconfigured
    credentials, wrong bucket name, IAM policy issues, or missing bucket — problems
    that will not self-heal with retries.
    """


class StoragePort(abc.ABC):
    """Abstract interface for object storage operations.

    Protocol: S3 API (compatible with MinIO and AWS S3).
    """

    @abc.abstractmethod
    async def put_object(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Upload an object to the storage backend."""
        ...

    @abc.abstractmethod
    async def get_object(self, bucket: str, key: str) -> bytes:
        """Download an object from the storage backend."""
        ...

    @abc.abstractmethod
    async def delete_object(self, bucket: str, key: str) -> None:
        """Delete an object from the storage backend."""
        ...
