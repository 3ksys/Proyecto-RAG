"""Unit tests for ``S3StorageAdapter.open_object`` (B4, unit 4.2).

Spec: ``storage-s3 §open-object-entrega-el-objeto-por-bloques``. Design D18.

The adapter is driven through a fake ``aioboto3`` client, the same technique as
``test_s3_adapter.py`` (Finding 8), so the lifecycle claims are checked without a
network: where the body is closed, when, and how many times.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
from mobeats_kb.ports.storage_port import (
    StorageKeyNotFoundError,
    StoragePermanentError,
    StorageUnavailableError,
)

_CHUNK = 64 * 1024


class _FakeBody:
    """The part of aiobotocore's ``StreamingBody`` that ``open_object`` uses."""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.closed = 0
        self.requested_chunk_sizes: list[int] = []

    async def iter_chunks(self, chunk_size: int) -> AsyncIterator[bytes]:
        self.requested_chunk_sizes.append(chunk_size)
        for start in range(0, len(self._payload), chunk_size):
            yield self._payload[start : start + chunk_size]

    def close(self) -> None:
        self.closed += 1


class _FakeClientContext:
    def __init__(self, s3: Any) -> None:
        self._s3 = s3
        self.exited = 0

    async def __aenter__(self) -> Any:
        return self._s3

    async def __aexit__(self, *_exc: Any) -> bool:
        self.exited += 1
        return False


def _adapter(client_cm: _FakeClientContext) -> S3StorageAdapter:
    adapter = S3StorageAdapter(
        endpoint_url="http://fake:9000",
        access_key="k",
        secret_key="s",  # noqa: S106 - fake credential for a fake client
        region="us-east-1",
        bucket_raw="b",
    )
    adapter._session = MagicMock()
    adapter._session.client.return_value = client_cm
    return adapter


def _serving(payload: bytes) -> tuple[S3StorageAdapter, _FakeBody, _FakeClientContext]:
    body = _FakeBody(payload)
    s3 = AsyncMock()
    s3.get_object.return_value = {"Body": body, "ContentLength": len(payload)}
    cm = _FakeClientContext(s3)
    return _adapter(cm), body, cm


async def test_open_object_requests_64_kib_chunks_and_reports_the_length() -> None:
    payload = b"x" * (_CHUNK * 3 + 17)
    adapter, body, _cm = _serving(payload)

    stored = await adapter.open_object("b", "k")
    received = [chunk async for chunk in stored.chunks]

    assert stored.content_length == len(payload)
    assert body.requested_chunk_sizes == [_CHUNK]
    assert all(len(c) <= _CHUNK for c in received)
    assert b"".join(received) == payload


async def test_open_object_closes_the_body_when_iteration_stops() -> None:
    """Stopping early (client went away) MUST close the S3 body, and only once."""
    payload = b"y" * (_CHUNK * 4)
    adapter, body, cm = _serving(payload)

    stored = await adapter.open_object("b", "k")
    iterator = stored.chunks.__aiter__()
    first = await iterator.__anext__()
    assert len(first) == _CHUNK
    assert body.closed == 0, "the body must stay open while the consumer is still reading"

    await stored.close()

    assert body.closed == 1
    assert cm.exited == 1
    # Idempotent: a second close (the consumer's `finally` plus GC) must not double-close.
    await stored.close()
    assert body.closed == 1
    assert cm.exited == 1


async def test_open_object_closes_the_body_when_nothing_was_read() -> None:
    """Closing BEFORE the first chunk must also release the connection.

    An async generator that was never started never runs its ``finally``, so a
    close tied only to the generator would leak exactly here.
    """
    adapter, body, cm = _serving(b"z" * 10)

    stored = await adapter.open_object("b", "k")
    await stored.close()

    assert body.closed == 1
    assert cm.exited == 1


async def test_open_object_closes_the_body_when_the_iteration_completes() -> None:
    adapter, body, cm = _serving(b"w" * (_CHUNK + 1))

    stored = await adapter.open_object("b", "k")
    _ = [chunk async for chunk in stored.chunks]

    assert body.closed == 1
    assert cm.exited == 1


async def test_open_object_missing_key_raises_before_any_chunk() -> None:
    s3 = AsyncMock()
    s3.get_object.side_effect = ClientError(
        {"Error": {"Code": "NoSuchKey", "Message": "nope"}}, "GetObject"
    )
    cm = _FakeClientContext(s3)
    adapter = _adapter(cm)

    with pytest.raises(StorageKeyNotFoundError):
        await adapter.open_object("b", "missing")

    # The client was entered to ask; a failed open must not leave it open.
    assert cm.exited == 1


async def test_open_object_translates_permanent_and_connection_errors() -> None:
    s3 = AsyncMock()
    s3.get_object.side_effect = ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "no"}}, "GetObject"
    )
    with pytest.raises(StoragePermanentError):
        await _adapter(_FakeClientContext(s3)).open_object("b", "k")

    s3 = AsyncMock()
    s3.get_object.side_effect = EndpointConnectionError(endpoint_url="http://fake:9000")
    cm = _FakeClientContext(s3)
    with pytest.raises(StorageUnavailableError):
        await _adapter(cm).open_object("b", "k")
    assert cm.exited == 1


async def test_open_object_translates_a_mid_stream_failure_and_still_closes() -> None:
    from botocore.exceptions import ResponseStreamingError

    class _Breaking(_FakeBody):
        async def iter_chunks(self, chunk_size: int) -> AsyncIterator[bytes]:
            yield b"a"
            raise ResponseStreamingError(error="boom")

    body = _Breaking(b"")
    s3 = AsyncMock()
    s3.get_object.return_value = {"Body": body, "ContentLength": 99}
    cm = _FakeClientContext(s3)

    stored = await _adapter(cm).open_object("b", "k")
    iterator = stored.chunks.__aiter__()
    assert await iterator.__anext__() == b"a"
    with pytest.raises(StorageUnavailableError):
        await iterator.__anext__()

    assert body.closed == 1
    assert cm.exited == 1
