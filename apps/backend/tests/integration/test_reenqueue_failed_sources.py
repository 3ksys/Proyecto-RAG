"""Integration: the operator command that re-enqueues `failed` sources.

Real Postgres (migrations, RLS, the NOBYPASSRLS app role) because the properties that
matter live in SQL: which rows are selected, and above all the CONDITIONAL flip
``failed -> queued`` (``WHERE status = 'failed'``). A fake repository would pass with or
without that predicate; only a real row that changed between the read and the write can
tell them apart.

Only the queue is faked: it records payloads, or refuses the enqueue.

Spec: ingestion-pipeline §comando-de-reencolado-de-fuentes-fallidas.
"""

from __future__ import annotations

import io
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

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


@pytest.fixture()
async def app_sessionmaker(
    pg_endpoint: PostgresEndpoint,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(pg_endpoint.async_url(_APP_USER, _APP_PASSWORD))
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


async def _owner(pg: PostgresEndpoint, sql: str, params: dict[str, Any]) -> list[Any]:
    engine = create_async_engine(pg.owner_url(), poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG}
            )
            result = await conn.execute(sa.text(sql), params)
            return list(result.fetchall()) if result.returns_rows else []
    finally:
        await engine.dispose()


async def _new_collection(pg: PostgresEndpoint) -> str:
    collection_id = str(uuid.uuid4())
    await _owner(
        pg,
        "INSERT INTO orgs (id, name) VALUES (:id, 'Reenqueue Org') ON CONFLICT (id) DO NOTHING",
        {"id": _ORG},
    )
    await _owner(
        pg,
        "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :name)",
        {"id": collection_id, "org": _ORG, "name": f"Reenqueue {collection_id[:8]}"},
    )
    return collection_id


async def _seed_source(
    pg: PostgresEndpoint,
    collection_id: str,
    *,
    status: str,
    error: str | None = None,
    name: str = "doc.txt",
) -> tuple[str, dict[str, Any]]:
    """Insert a source; returns its id and its ORIGINAL config (without the diagnostic)."""
    source_id = str(uuid.uuid4())
    original_config = {"type": "manual", "filename": name, "content_type": "text/plain"}
    config = {**original_config, **({"error": error} if error is not None else {})}
    await _owner(
        pg,
        "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, config, "
        "storage_key) VALUES (:id, :org, :col, :name, 'manual', :status, "
        "CAST(:config AS jsonb), :key)",
        {
            "id": source_id,
            "org": _ORG,
            "col": collection_id,
            "name": name,
            "status": status,
            "config": json.dumps(config),
            "key": f"{_ORG}/{source_id}/{name}",
        },
    )
    return source_id, original_config


async def _state(pg: PostgresEndpoint, source_id: str) -> tuple[str, str | None]:
    rows = await _owner(
        pg, "SELECT status, config->>'error' FROM sources WHERE id = :id", {"id": source_id}
    )
    return str(rows[0][0]), rows[0][1]


class _RecordingQueue:
    def __init__(self) -> None:
        self.enqueued: list[tuple[str, dict[str, Any]]] = []

    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        self.enqueued.append((task_name, payload))
        return f"job-{len(self.enqueued)}"


class _RefusingQueue:
    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        raise ConnectionError("Valkey refused the connection")


async def test_reenqueue_dry_run_lists_only_failed_and_writes_nothing(
    pg_endpoint: PostgresEndpoint, app_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from mobeats_kb.infrastructure.ops.reenqueue_failed_sources import run

    collection_id = await _new_collection(pg_endpoint)
    failed_id, _ = await _seed_source(
        pg_endpoint, collection_id, status="failed", error="embedding_throttled: saturated"
    )
    completed_id, _ = await _seed_source(pg_endpoint, collection_id, status="completed")
    queue = _RecordingQueue()
    out = io.StringIO()

    exit_code = await run(
        sessionmaker=app_sessionmaker,
        queue=queue,
        org_id=_ORG,
        collection_id=collection_id,
        dry_run=True,
        out=out,
    )

    report = out.getvalue()
    assert exit_code == 0
    assert f"ELIGIBLE      {failed_id}" in report
    assert completed_id not in report
    assert queue.enqueued == []
    assert await _state(pg_endpoint, failed_id) == ("failed", "embedding_throttled: saturated")
    assert await _state(pg_endpoint, completed_id) == ("completed", None)


async def test_reenqueue_filters_by_failure_code_and_rebuilds_payload(
    pg_endpoint: PostgresEndpoint, app_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from mobeats_kb.infrastructure.ops.reenqueue_failed_sources import INGEST_TASK, run

    collection_id = await _new_collection(pg_endpoint)
    throttled_id, throttled_config = await _seed_source(
        pg_endpoint,
        collection_id,
        status="failed",
        error="embedding_throttled: Bedrock still throttled",
        name="drive-file.txt",
    )
    parse_id, _ = await _seed_source(
        pg_endpoint, collection_id, status="failed", error="parse_failed: Invalid PDF header"
    )
    queue = _RecordingQueue()

    exit_code = await run(
        sessionmaker=app_sessionmaker,
        queue=queue,
        org_id=_ORG,
        collection_id=collection_id,
        failure_code="embedding_throttled",
        dry_run=False,
        out=io.StringIO(),
    )

    assert exit_code == 0
    assert queue.enqueued == [
        (
            INGEST_TASK,
            {
                "org_id": _ORG,
                "project_ids": [collection_id],
                "source_id": throttled_id,
                "source_type": "manual",
                "config": throttled_config,
                "storage_key": f"{_ORG}/{throttled_id}/drive-file.txt",
            },
        )
    ]
    # Queued WITHOUT the stale diagnostic; the other failure class is untouched.
    assert await _state(pg_endpoint, throttled_id) == ("queued", None)
    assert await _state(pg_endpoint, parse_id) == ("failed", "parse_failed: Invalid PDF header")


async def test_reenqueue_skips_sources_that_are_not_failed_at_write_time(
    pg_endpoint: PostgresEndpoint, app_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from mobeats_kb.infrastructure.ops.reenqueue_failed_sources import reenqueue, select_sources

    collection_id = await _new_collection(pg_endpoint)
    completed_id, _ = await _seed_source(pg_endpoint, collection_id, status="completed")
    racing_id, _ = await _seed_source(
        pg_endpoint, collection_id, status="failed", error="embedding_throttled: saturated"
    )

    selection = await select_sources(
        app_sessionmaker, org_id=_ORG, source_ids=[completed_id, racing_id]
    )
    assert [row.id for row in selection.eligible] == [racing_id]
    assert [sid for sid, _ in selection.not_eligible] == [completed_id]

    # Between the read and the write, another actor picks the source up.
    await _owner(
        pg_endpoint, "UPDATE sources SET status = 'processing' WHERE id = :id", {"id": racing_id}
    )

    queue = _RecordingQueue()
    out = io.StringIO()
    exit_code = await reenqueue(app_sessionmaker, queue, selection.eligible, out)

    assert exit_code == 0
    assert queue.enqueued == []
    assert f"SKIPPED       {racing_id}" in out.getvalue()
    assert (await _state(pg_endpoint, racing_id))[0] == "processing"
    assert (await _state(pg_endpoint, completed_id))[0] == "completed"


async def test_reenqueue_restores_failed_when_enqueue_fails(
    pg_endpoint: PostgresEndpoint, app_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from mobeats_kb.infrastructure.ops.reenqueue_failed_sources import run

    collection_id = await _new_collection(pg_endpoint)
    source_id, _ = await _seed_source(
        pg_endpoint, collection_id, status="failed", error="embedding_throttled: saturated"
    )
    out = io.StringIO()

    exit_code = await run(
        sessionmaker=app_sessionmaker,
        queue=_RefusingQueue(),
        org_id=_ORG,
        source_ids=[source_id],
        dry_run=False,
        out=out,
    )

    assert exit_code == 1
    assert f"ENQUEUE_FAILED {source_id}" in out.getvalue()
    assert await _state(pg_endpoint, source_id) == ("failed", "embedding_throttled: saturated")


async def test_reenqueue_reports_a_non_retryable_failure_code_as_not_eligible(
    pg_endpoint: PostgresEndpoint, app_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The retry allowlist applies to EVERY selector, not only to the endpoint.

    A Drive-engine failure may have no raw object, or an older one: re-enqueueing it
    would end in a misleading ``storage_failed`` or re-index stale bytes as completed.
    """
    from mobeats_kb.infrastructure.ops.reenqueue_failed_sources import run

    by_id_collection = await _new_collection(pg_endpoint)
    drive_id, _ = await _seed_source(
        pg_endpoint, by_id_collection, status="failed", error="drive_fetch_failed: export refused"
    )
    collection_id = await _new_collection(pg_endpoint)
    parse_id, _ = await _seed_source(
        pg_endpoint, collection_id, status="failed", error="parse_failed: Invalid PDF header"
    )
    orphaned_id, _ = await _seed_source(
        pg_endpoint, collection_id, status="failed", error="orphaned: worker vanished"
    )
    queue = _RecordingQueue()
    by_id_out = io.StringIO()
    by_collection_out = io.StringIO()

    by_id_exit = await run(
        sessionmaker=app_sessionmaker,
        queue=queue,
        org_id=_ORG,
        source_ids=[drive_id],
        dry_run=False,
        out=by_id_out,
    )
    by_collection_exit = await run(
        sessionmaker=app_sessionmaker,
        queue=queue,
        org_id=_ORG,
        collection_id=collection_id,
        dry_run=False,
        out=by_collection_out,
    )

    assert (by_id_exit, by_collection_exit) == (0, 0)
    assert f"NOT_ELIGIBLE  {drive_id}" in by_id_out.getvalue()
    assert f"NOT_ELIGIBLE  {parse_id}" in by_collection_out.getvalue()
    assert f"REQUEUED      {orphaned_id}" in by_collection_out.getvalue()
    assert [payload["source_id"] for _, payload in queue.enqueued] == [orphaned_id]
    assert await _state(pg_endpoint, drive_id) == ("failed", "drive_fetch_failed: export refused")
    assert await _state(pg_endpoint, parse_id) == ("failed", "parse_failed: Invalid PDF header")
    assert await _state(pg_endpoint, orphaned_id) == ("queued", None)
