"""Integration: a throttled ingest job succeeds on its retry with ONE set of chunks.

Re-running an ingest job is only safe if a throttled attempt leaves nothing behind.
That rests on two properties of the real pipeline that a unit test with fakes cannot
prove: the pipeline runs in ONE transaction, and embedding precedes every chunk write
— so the attempt that hit `EmbeddingThrottledError` rolls back with zero chunks, and
the retry starts clean.

This drives the production job exactly as arq runs it (`_make_job_wrapper` around
`ingest_source`, so the worker's `IngestRetryRequested` is translated into
`arq.Retry` by the queue adapter) against a REAL Postgres with the real migrations,
RLS and the app role. Only the raw-object storage and the embeddings provider are
faked.

Spec: ingestion-pipeline §saturacion-de-embeddings-reintenta-el-job-con-espera-creciente,
scenario "el reintento termina con chunks completos y sin duplicados".
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105

_ORG = str(uuid.uuid4())
_COLLECTION = str(uuid.uuid4())
_MAX_TRIES = 4
_DIM = 1024


@pytest.fixture(scope="module")
def pg_endpoint() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


async def _owner_execute(owner_url: str, sql: str, params: dict[str, Any]) -> list[Any]:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG}
            )
            result = await conn.execute(sa.text(sql), params)
            return list(result.fetchall()) if result.returns_rows else []
    finally:
        await engine.dispose()


async def _seed(owner_url: str, source_id: str) -> None:
    await _owner_execute(
        owner_url,
        "INSERT INTO orgs (id, name) VALUES (:id, 'Throttling Org') ON CONFLICT (id) DO NOTHING",
        {"id": _ORG},
    )
    await _owner_execute(
        owner_url,
        "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'Throttling') "
        "ON CONFLICT (id) DO NOTHING",
        {"id": _COLLECTION, "org": _ORG},
    )
    await _owner_execute(
        owner_url,
        "INSERT INTO sources (id, org_id, collection_id, name, source_type, status) "
        "VALUES (:id, :org, :col, 'throttled.txt', 'manual', 'queued')",
        {"id": source_id, "org": _ORG, "col": _COLLECTION},
    )


@pytest.fixture()
async def worker_ctx(pg_endpoint: PostgresEndpoint) -> AsyncIterator[dict[str, Any]]:
    engine = create_async_engine(pg_endpoint.async_url(_APP_USER, _APP_PASSWORD))
    storage = AsyncMock()
    storage.get_object = AsyncMock(
        return_value=(
            b"Throttling retry integration document. " * 40
            + b"It is long enough to produce several chunks for the retry to persist."
        )
    )
    storage.put_object = AsyncMock(return_value=None)
    redis = AsyncMock()
    redis.lrange = AsyncMock(return_value=[])
    try:
        yield {
            "sessionmaker": async_sessionmaker(engine, expire_on_commit=False),
            "storage": storage,
            "redis": redis,
            "job_id": "job-throttling-integration",
        }
    finally:
        await engine.dispose()


class _ThrottledOnceEmbedding:
    """Saturated on the first call, healthy afterwards — the 2026-11-12 shape."""

    def __init__(self) -> None:
        self.calls = 0

    async def embed(self, text: str, model: str | None = None) -> Any:  # pragma: no cover
        raise AssertionError("ingestion embeds batches, never a single query")

    async def embed_batch(self, texts: list[str], model: str | None = None) -> Any:
        from mobeats_kb.domain.value_objects.embedding import Embedding
        from mobeats_kb.infrastructure.adapters.embedding.exceptions import (
            EmbeddingThrottledError,
        )

        self.calls += 1
        if self.calls == 1:
            raise EmbeddingThrottledError(
                "Bedrock InvokeModel still throttled after 5 adapter retries: "
                "ThrottlingException (Too many tokens)"
            )
        return [
            Embedding(values=tuple([0.001 * (i + 1)] * _DIM), model="fake-embed")
            for i in range(len(texts))
        ]


async def _source_row(owner_url: str, source_id: str) -> tuple[str, str | None]:
    rows = await _owner_execute(
        owner_url,
        "SELECT status, config->>'error' FROM sources WHERE id = :id",
        {"id": source_id},
    )
    return str(rows[0][0]), rows[0][1]


async def _chunks(owner_url: str, source_id: str) -> list[Any]:
    """EVERY chunk row of the source, soft-deleted ones included."""
    return await _owner_execute(
        owner_url,
        "SELECT chunk_index, deleted_at IS NULL AS active, embedding IS NOT NULL AS embedded, "
        "vector_dims(embedding) AS dim FROM chunks WHERE source_id = :sid ORDER BY chunk_index",
        {"sid": source_id},
    )


async def test_throttled_ingest_succeeds_on_retry_without_duplicate_chunks(
    pg_endpoint: PostgresEndpoint, worker_ctx: dict[str, Any]
) -> None:
    from arq import Retry

    from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

    owner_url = pg_endpoint.owner_url()
    source_id = str(uuid.uuid4())
    await _seed(owner_url, source_id)

    embedding = _ThrottledOnceEmbedding()
    worker_ctx["embedding_port"] = embedding
    job = ws_mod._make_job_wrapper(ws_mod.ingest_source, _MAX_TRIES)
    job_kwargs: dict[str, Any] = {
        "org_id": _ORG,
        "project_ids": [_COLLECTION],
        "source_id": source_id,
        "source_type": "manual",
        "config": {"content_type": "text/plain", "filename": "throttled.txt"},
        "storage_key": f"{_ORG}/{source_id}/throttled.txt",
    }

    # Try 1: saturated -> queued, retry deferred 120 s, the rolled-back txn left no chunks.
    with pytest.raises(Retry) as excinfo:
        await job({**worker_ctx, "job_try": 1}, **job_kwargs)
    assert excinfo.value.defer_score == 120 * 1000
    assert await _source_row(owner_url, source_id) == ("queued", None)
    assert await _chunks(owner_url, source_id) == []

    # Try 2: healthy provider -> completed with ONE set of embedded chunks.
    result = await job({**worker_ctx, "job_try": 2}, **job_kwargs)
    assert result["status"] == "ok"
    assert embedding.calls == 2

    status, error = await _source_row(owner_url, source_id)
    assert (status, error) == ("completed", None)

    rows = await _chunks(owner_url, source_id)
    assert len(rows) >= 2, "the document must produce several chunks for this test to mean much"
    indexes = [r.chunk_index for r in rows]
    assert len(indexes) == len(set(indexes)), f"duplicate chunks after the retry: {indexes}"
    assert all(r.active for r in rows), "the retry must not leave a soft-deleted first set"
    assert all(r.embedded and r.dim == _DIM for r in rows)
    worker_ctx["redis"].rpush.assert_not_awaited()
