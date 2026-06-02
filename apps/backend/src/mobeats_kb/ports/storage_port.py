"""StoragePort - abstract interface for object storage (S3 API).

Local adapter: MinIO. AWS adapter: AWS S3.
The domain never imports boto3/aioboto3 directly.
"""

from __future__ import annotations

import abc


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
