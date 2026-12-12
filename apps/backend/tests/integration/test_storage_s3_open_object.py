"""Integration tests for ``S3StorageAdapter.open_object`` against a REAL MinIO (B4, unit 4.2).

Spec: ``storage-s3 §open-object-entrega-el-objeto-por-bloques``. Design D18.
"""

from __future__ import annotations

import os
import uuid

import pytest

from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
from mobeats_kb.ports.storage_port import StorageKeyNotFoundError

pytestmark = pytest.mark.integration

_BUCKET = "mobeats-kb-raw"
_CHUNK = 64 * 1024


def _adapter(minio_container: dict) -> S3StorageAdapter:
    return S3StorageAdapter(
        endpoint_url=minio_container["endpoint_url"],
        access_key=minio_container["access_key"],
        secret_key=minio_container["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )


async def test_open_object_streams_bounded_chunks_that_rebuild_the_object(
    minio_container: dict,
) -> None:
    adapter = _adapter(minio_container)
    payload = os.urandom(200 * 1024)
    key = f"open-object/{uuid.uuid4()}/blob.bin"
    await adapter.put_object(_BUCKET, key, payload, content_type="application/octet-stream")

    stored = await adapter.open_object(_BUCKET, key)
    chunks = [chunk async for chunk in stored.chunks]

    assert stored.content_length == 204800
    assert max(len(c) for c in chunks) <= _CHUNK
    assert len(chunks) >= 4, "200 KiB cannot arrive in fewer than four 64 KiB blocks"
    assert b"".join(chunks) == payload


async def test_open_object_missing_key_raises_before_any_chunk(minio_container: dict) -> None:
    adapter = _adapter(minio_container)

    with pytest.raises(StorageKeyNotFoundError):
        await adapter.open_object(_BUCKET, f"open-object/{uuid.uuid4()}/absent.bin")
