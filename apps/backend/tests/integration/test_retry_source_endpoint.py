"""Integration: POST /collections/{collection_id}/sources/{source_id}/retry.

Spec: ``api-endpoints`` §post-retry-reencola-una-fuente-fallida-reintentable.

Real Postgres (migrations, RLS, the NOBYPASSRLS app role) through the real app: the
conditional flip, the 404 of a row another org owns (RLS, not a ``WHERE``) and the
restore of the previous diagnostic are all properties of SQL run under the tenant
context. Only the queue is faked: it records what was enqueued, or refuses.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_queue_port
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.queue_port import QueuePort
from tests.conftest import make_auth_override, make_claims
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
_COLLECTION = str(uuid.uuid4())
_OTHER_COLLECTION = str(uuid.uuid4())  # same org, also in the caller's set
_FOREIGN_ORG = str(uuid.uuid4())
_FOREIGN_COLLECTION = str(uuid.uuid4())  # another org; in the caller's set on purpose

_BEARER = {"Authorization": "Bearer test-token"}

_NON_RETRYABLE_DIAGNOSTICS = {
    "parse_failed": "parse_failed: Invalid PDF header",
    "no_text_extracted": "No text extracted from document",
    "drive_fetch_failed": "drive_fetch_failed: export refused",
    "drive_too_large": "drive_too_large: 300 MB over the ceiling",
    "invalid_job_payload": "run_ingest_source: project_ids is empty",
    "unknown": "something no sentinel matches",
}


async def _owner(pg: PostgresEndpoint, org_id: str, sql: str, params: dict[str, Any]) -> list[Any]:
    engine = create_async_engine(pg.owner_url(), poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            result = await conn.execute(sa.text(sql), params)
            return list(result.fetchall()) if result.returns_rows else []
    finally:
        await engine.dispose()


async def _seed_tenants(pg: PostgresEndpoint) -> None:
    for org_id, name, collections in (
        (_ORG, "Retry Org", (_COLLECTION, _OTHER_COLLECTION)),
        (_FOREIGN_ORG, "Foreign Org", (_FOREIGN_COLLECTION,)),
    ):
        await _owner(
            pg,
            org_id,
            "INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING",
            {"id": org_id, "n": name},
        )
        for collection_id in collections:
            await _owner(
                pg,
                org_id,
                "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)",
                {"id": collection_id, "org": org_id, "n": f"Retry {collection_id[:8]}"},
            )


@pytest.fixture(scope="module")
def pg_endpoint() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        asyncio.run(_seed_tenants(endpoint))
        yield endpoint


async def _seed_source(
    pg: PostgresEndpoint,
    *,
    status: str,
    error: str | None = None,
    collection_id: str = _COLLECTION,
    org_id: str = _ORG,
    deleted: bool = False,
) -> str:
    source_id = str(uuid.uuid4())
    config: dict[str, Any] = {"type": "manual", "filename": "doc.txt", "content_type": "text/plain"}
    if error is not None:
        config["error"] = error
    await _owner(
        pg,
        org_id,
        "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, config, "
        "storage_key, deleted_at) VALUES (:id, :org, :col, :name, 'manual', :status, "
        "CAST(:config AS jsonb), :key, CASE WHEN :deleted THEN now() ELSE NULL END)",
        {
            "id": source_id,
            "org": org_id,
            "col": collection_id,
            "name": f"doc-{source_id[:8]}.txt",
            "status": status,
            "config": json.dumps(config),
            "key": f"{org_id}/{source_id}/doc.txt",
            "deleted": deleted,
        },
    )
    return source_id


async def _state(pg: PostgresEndpoint, source_id: str, org_id: str = _ORG) -> tuple[str, Any]:
    rows = await _owner(
        pg, org_id, "SELECT status, config FROM sources WHERE id = :id", {"id": source_id}
    )
    config = rows[0][1]
    return str(rows[0][0]), json.loads(config) if isinstance(config, str) else config


async def _updated_at(pg: PostgresEndpoint, source_id: str) -> Any:
    """``sources.updated_at``: the ``BEFORE UPDATE`` trigger stamps it on EVERY update, so
    an unchanged value proves no write happened — a flip followed by a restore leaves
    status and diagnostic as they were, but not this."""
    rows = await _owner(
        pg, _ORG, "SELECT updated_at FROM sources WHERE id = :id", {"id": source_id}
    )
    return rows[0][0]


class _Queue(QueuePort):
    def __init__(self) -> None:
        self.refuse = False
        self.enqueued: list[tuple[str, dict[str, Any]]] = []

    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        if self.refuse:
            raise ConnectionError("Valkey refused the connection")
        self.enqueued.append((task_name, payload))
        return f"job-{len(self.enqueued)}"

    async def get_status(self, job_id: str) -> dict[str, Any]:  # pragma: no cover - unused
        return {}

    async def depth(self, queue: str = "default") -> int:  # pragma: no cover - unused
        return 0


@pytest.fixture
def client(pg_endpoint: PostgresEndpoint) -> Iterator[tuple[TestClient, _Queue]]:
    """The Admin subject, with both collections of its org AND the foreign one in its
    resolved set — so the foreign-org case gets past RBAC and only RLS can refuse it."""
    from mobeats_kb.api.main import app

    engine = create_async_engine(
        pg_endpoint.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    sm = async_sessionmaker(engine, expire_on_commit=False)
    queue = _Queue()
    collections = (_COLLECTION, _OTHER_COLLECTION, _FOREIGN_COLLECTION)
    claims = make_claims(_ORG, collections, roles=dict.fromkeys(collections, "org_admin"))

    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    app.dependency_overrides[get_queue_port] = lambda: queue
    test_client = TestClient(app, raise_server_exceptions=False)
    try:
        yield test_client, queue
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def _retry(client: TestClient, source_id: str, collection_id: str = _COLLECTION) -> Any:
    return client.post(f"/collections/{collection_id}/sources/{source_id}/retry", headers=_BEARER)


async def test_retry_flips_a_retryable_failed_source_to_queued_and_enqueues_its_ingest_job(
    pg_endpoint: PostgresEndpoint, client: tuple[TestClient, _Queue]
) -> None:
    http, queue = client
    source_id = await _seed_source(
        pg_endpoint, status="failed", error="embedding_throttled: Bedrock saturated"
    )

    resp = _retry(http, source_id.upper())  # a non-canonical alias of a real id

    assert resp.status_code == 202, resp.text
    assert resp.json() == {"source_id": source_id, "job_id": "job-1", "status": "queued"}
    status, config = await _state(pg_endpoint, source_id)
    assert status == "queued"
    assert "error" not in config
    assert queue.enqueued == [
        (
            "ingest_source",
            {
                "org_id": _ORG,
                "project_ids": [_COLLECTION],
                "source_id": source_id,
                "source_type": "manual",
                "config": {"type": "manual", "filename": "doc.txt", "content_type": "text/plain"},
                "storage_key": f"{_ORG}/{source_id}/doc.txt",
            },
        )
    ]


async def test_retry_of_a_source_that_is_not_failed_returns_409_and_enqueues_nothing(
    pg_endpoint: PostgresEndpoint, client: tuple[TestClient, _Queue]
) -> None:
    http, queue = client
    completed_id = await _seed_source(pg_endpoint, status="completed")
    retried_id = await _seed_source(pg_endpoint, status="failed", error="orphaned: lost")

    completed = _retry(http, completed_id)
    first = _retry(http, retried_id)
    second = _retry(http, retried_id)  # the double click

    assert completed.status_code == 409, completed.text
    assert first.status_code == 202, first.text
    assert second.status_code == 409, second.text
    assert "application/problem+json" in second.headers.get("content-type", "")
    assert [payload["source_id"] for _, payload in queue.enqueued] == [retried_id]
    assert (await _state(pg_endpoint, completed_id))[0] == "completed"
    assert (await _state(pg_endpoint, retried_id))[0] == "queued"


@pytest.mark.parametrize("code", sorted(_NON_RETRYABLE_DIAGNOSTICS))
async def test_retry_of_a_non_retryable_failure_code_returns_409_and_leaves_the_source_failed(
    pg_endpoint: PostgresEndpoint, client: tuple[TestClient, _Queue], code: str
) -> None:
    http, queue = client
    diagnostic = _NON_RETRYABLE_DIAGNOSTICS[code]
    source_id = await _seed_source(pg_endpoint, status="failed", error=diagnostic)
    updated_before = await _updated_at(pg_endpoint, source_id)

    resp = _retry(http, source_id)

    assert resp.status_code == 409, resp.text
    status, config = await _state(pg_endpoint, source_id)
    assert (status, config.get("error")) == ("failed", diagnostic)
    assert queue.enqueued == []
    # "La fuente MUST quedar exactamente como estaba": refused WITHOUT a write, not
    # flipped and then restored (the race guard alone would leave status/diagnostic
    # intact).
    assert await _updated_at(pg_endpoint, source_id) == updated_before


async def test_retry_returns_404_for_an_unparseable_unknown_deleted_or_foreign_collection_source(
    pg_endpoint: PostgresEndpoint, client: tuple[TestClient, _Queue]
) -> None:
    http, queue = client
    deleted_id = await _seed_source(
        pg_endpoint, status="failed", error="orphaned: lost", deleted=True
    )
    other_collection_id = await _seed_source(
        pg_endpoint, status="failed", error="orphaned: lost", collection_id=_OTHER_COLLECTION
    )

    for source_id in ("not-a-uuid", str(uuid.uuid4()), deleted_id, other_collection_id):
        resp = _retry(http, source_id)
        assert resp.status_code == 404, f"{source_id}: {resp.status_code} {resp.text}"

    assert queue.enqueued == []
    for source_id in (deleted_id, other_collection_id):
        status, config = await _state(pg_endpoint, source_id)
        assert (status, config.get("error")) == ("failed", "orphaned: lost")


async def test_retry_returns_404_for_a_source_of_another_org(
    pg_endpoint: PostgresEndpoint, client: tuple[TestClient, _Queue]
) -> None:
    http, queue = client
    foreign_id = await _seed_source(
        pg_endpoint,
        status="failed",
        error="orphaned: lost",
        collection_id=_FOREIGN_COLLECTION,
        org_id=_FOREIGN_ORG,
    )

    resp = _retry(http, foreign_id, collection_id=_FOREIGN_COLLECTION)

    assert resp.status_code == 404, resp.text
    assert queue.enqueued == []
    status, config = await _state(pg_endpoint, foreign_id, org_id=_FOREIGN_ORG)
    assert (status, config.get("error")) == ("failed", "orphaned: lost")


async def test_retry_restores_failed_with_the_previous_diagnostic_when_enqueue_fails(
    pg_endpoint: PostgresEndpoint, client: tuple[TestClient, _Queue]
) -> None:
    http, queue = client
    queue.refuse = True
    source_id = await _seed_source(
        pg_endpoint, status="failed", error="orphaned: the worker vanished at 03:12"
    )

    resp = _retry(http, source_id)

    assert resp.status_code == 503, resp.text
    status, config = await _state(pg_endpoint, source_id)
    assert (status, config.get("error")) == ("failed", "orphaned: the worker vanished at 03:12")
