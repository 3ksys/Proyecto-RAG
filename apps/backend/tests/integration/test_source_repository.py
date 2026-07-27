"""Integration tests: SQLASourceRepository.insert under RLS (deuda #1 / B3 refactor).

Justifies extracting the raw ``INSERT INTO sources`` out of the API router
(api/routers/sources.py) into a proper ``SourceRepositoryPort`` + SQLAlchemy
adapter, mirroring the worker's ``SQLAChunkRepository`` pattern.

Contract under test (same invariant as ChunkRepositoryPort):
  - The repo runs inside an ALREADY-OPEN transaction with the tenant GUC ALREADY
    set by the caller. The repo NEVER opens its own transaction nor sets the GUC.
  - insert() persists a new Source row with status='queued'; created_at is
    DB-generated (default now()).
  - The insert is subject to RLS: a row created under GUC=org-A is invisible to
    GUC=org-B, and an insert with NO GUC is rejected by the policy WITH CHECK.

Molde: test_chunks_persistence_rls.py (testcontainers Postgres:16 + alembic).
Strict TDD: this test is written FIRST (RED — SQLASourceRepository does not exist
yet), then the port + adapter + router refactor make it GREEN.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import OrgId, ProjectId, SourceId
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"  # pgvector binaries required (B4 migration uses vector type)
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    """Provide Postgres, run alembic upgrade head, seed org-A/org-B + project-A.

    Postgres comes from a testcontainer locally, or from ``KB_TEST_POSTGRES_HOST``
    when CI provides one (the K8s-executor runner has no Docker daemon). The name
    is kept as ``pg_container`` so the consuming fixtures below read unchanged.
    """
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        owner_url = endpoint.owner_url()
        run_alembic_upgrade(owner_url)
        asyncio.run(_seed_tenants(owner_url))
        yield endpoint


@pytest.fixture(scope="module")
def proj_a_id() -> str:
    """Stable project id (org-A) seeded once for the module."""
    return _PROJECT_A_ID


_PROJECT_A_ID = str(uuid.uuid4())


async def _seed_tenants(owner_url: str) -> None:
    """Seed org-A, org-B and project-A (org-A) so source FKs resolve."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": ORG_A, "n": "Org A"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": _PROJECT_A_ID, "org": ORG_A, "n": "Project A"},
            )
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_B}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": ORG_B, "n": "Org B"},
            )
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Async connection as mobeats_app (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


def _make_source(org_id: str, project_id: str, *, source_id: str | None = None) -> Source:
    """Build a manual Source domain entity for the repo to persist."""
    return Source(
        id=SourceId(source_id or str(uuid.uuid4())),
        org_id=OrgId(org_id),
        project_id=ProjectId(project_id),
        name="Repo Test Source",
        source_type=SourceType.MANUAL,
        config={"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        created_at=datetime.now(UTC),
    )


# ============================================================================
# insert() persists a queued source under the caller's GUC
# ============================================================================


async def test_insert_persists_source_with_queued_status(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """repo.insert() inside the caller's txn+GUC writes a status='queued' row.

    Verifies the repo maps the domain entity to the right columns: name,
    source_type, config (jsonb), status='queued', and a DB-generated created_at.
    """
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        repo = SQLASourceRepository(app_conn)
        await repo.insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        row = (
            await app_conn.execute(
                sa.text(
                    "SELECT org_id, project_id, name, source_type, config, status, "
                    "created_at FROM sources WHERE id = :id"
                ),
                {"id": str(source.id.value)},
            )
        ).fetchone()

    assert row is not None, "insert() did not persist the source row"
    m = row._mapping
    assert str(m["org_id"]) == ORG_A
    assert str(m["project_id"]) == proj_a_id
    assert m["name"] == "Repo Test Source"
    assert m["source_type"] == "manual"
    assert m["status"] == "queued", f"new source must be 'queued', got {m['status']!r}"
    assert m["created_at"] is not None, "created_at must be DB-generated"
    # config is opaque jsonb — round-trips the discriminated-union dump
    cfg = m["config"] if isinstance(m["config"], dict) else json.loads(m["config"])
    assert cfg["type"] == "manual"
    assert cfg["filename"] == "a.pdf"


async def test_insert_isolated_by_rls(app_conn: AsyncConnection, proj_a_id: str) -> None:
    """A source inserted under GUC=org-A is invisible under GUC=org-B (RLS)."""
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    # org-B must NOT see org-A's source
    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        count_b = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).scalar_one()
    assert count_b == 0, "RLS violation: org-B can see org-A's source"

    # org-A sees its own source
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count_a = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).scalar_one()
    assert count_a == 1, "org-A must see its own source"


async def test_insert_without_guc_is_rejected_by_policy(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """insert() with NO tenant GUC set is rejected by the RLS WITH CHECK.

    Proves the repo does NOT set the GUC itself — it relies on the caller. The
    policy NULLIF(...)::uuid is NULL with no GUC, so the WITH CHECK fails.
    """
    source = _make_source(ORG_A, proj_a_id)
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 - RLS WITH CHECK violation
        async with app_conn.begin():
            # NOTE: deliberately NOT calling _set_org — no GUC.
            await SQLASourceRepository(app_conn).insert(source)
    msg = str(excinfo.value).lower()
    assert any(token in msg for token in ("row-level security", "policy", "row level security")), (
        f"Expected RLS WITH CHECK violation without GUC, got: {msg}"
    )
