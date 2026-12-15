"""Integration: the conditional ``failed -> queued`` flip behind a retry.

Spec: ``ingestion-pipeline`` §reintento-de-fuente-fallida-con-lista-cerrada-de-codigos.

Real Postgres (migrations, RLS, the NOBYPASSRLS app role) because every property here
is a SQL predicate: ``status = 'failed'``, ``deleted_at IS NULL`` and the collection.
A fake repository passes with or without each of them; only real rows that fail one
predicate each can tell them apart. The previous diagnostic is asserted too, because
the flip removes it — a ``RETURNING`` of the post-update row would hand back ``None``.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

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


@pytest.fixture
async def app_conn(pg_endpoint: PostgresEndpoint) -> AsyncIterator[AsyncConnection]:
    """Connection as ``mobeats_app`` (NOBYPASSRLS): the role production runs with."""
    engine = create_async_engine(
        pg_endpoint.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    async with engine.connect() as conn:
        yield conn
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
        "INSERT INTO orgs (id, name) VALUES (:id, 'Retry Org') ON CONFLICT (id) DO NOTHING",
        {"id": _ORG},
    )
    await _owner(
        pg,
        "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :name)",
        {"id": collection_id, "org": _ORG, "name": f"Retry {collection_id[:8]}"},
    )
    return collection_id


async def _seed_source(
    pg: PostgresEndpoint,
    collection_id: str,
    *,
    status: str,
    error: str | None = None,
    deleted: bool = False,
) -> str:
    source_id = str(uuid.uuid4())
    config: dict[str, Any] = {"type": "manual", "filename": "doc.txt", "content_type": "text/plain"}
    if error is not None:
        config["error"] = error
    await _owner(
        pg,
        "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, config, "
        "storage_key, deleted_at) VALUES (:id, :org, :col, :name, 'manual', :status, "
        "CAST(:config AS jsonb), :key, CASE WHEN :deleted THEN now() ELSE NULL END)",
        {
            "id": source_id,
            "org": _ORG,
            "col": collection_id,
            "name": f"doc-{source_id[:8]}.txt",
            "status": status,
            "config": json.dumps(config),
            "key": f"{_ORG}/{source_id}/doc.txt",
            "deleted": deleted,
        },
    )
    return source_id


async def _state(pg: PostgresEndpoint, source_id: str) -> tuple[str, str | None]:
    rows = await _owner(
        pg, "SELECT status, config->>'error' FROM sources WHERE id = :id", {"id": source_id}
    )
    return str(rows[0][0]), rows[0][1]


async def test_conditional_requeue_flips_only_a_live_failed_source_of_that_collection(
    pg_endpoint: PostgresEndpoint, app_conn: AsyncConnection
) -> None:
    collection_id = await _new_collection(pg_endpoint)
    other_collection_id = await _new_collection(pg_endpoint)
    failed_id = await _seed_source(
        pg_endpoint, collection_id, status="failed", error="embedding_throttled: saturated"
    )
    completed_id = await _seed_source(pg_endpoint, collection_id, status="completed")
    deleted_id = await _seed_source(
        pg_endpoint, collection_id, status="failed", error="orphaned: lost", deleted=True
    )
    foreign_id = await _seed_source(
        pg_endpoint, other_collection_id, status="failed", error="orphaned: lost"
    )

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG}
        )
        repo = SQLASourceRepository(app_conn)
        flipped = await repo.requeue_failed(failed_id, collection_id)
        untouched = [
            await repo.requeue_failed(source_id, collection_id)
            for source_id in (completed_id, deleted_id, foreign_id)
        ]

    assert flipped is not None
    assert flipped.id == failed_id
    assert flipped.previous_diagnostic == "embedding_throttled: saturated"
    assert flipped.org_id == _ORG
    assert flipped.collection_id == collection_id
    assert flipped.source_type == "manual"
    assert flipped.storage_key == f"{_ORG}/{failed_id}/doc.txt"
    assert flipped.config == {
        "type": "manual",
        "filename": "doc.txt",
        "content_type": "text/plain",
    }
    assert untouched == [None, None, None]

    assert await _state(pg_endpoint, failed_id) == ("queued", None)
    assert await _state(pg_endpoint, completed_id) == ("completed", None)
    assert await _state(pg_endpoint, deleted_id) == ("failed", "orphaned: lost")
    assert await _state(pg_endpoint, foreign_id) == ("failed", "orphaned: lost")
