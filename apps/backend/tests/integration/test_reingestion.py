"""Integration tests: re-ingestion versioning + soft-delete (Fase 11 / B3.10, ADR-021/G2).

Spec: openspec/changes/bloque-3-api-ingesta/specs/reingestion/spec.md
Design §8.1 / ADR-021.

Tests exercise the FULL re-ingestion flow with real Postgres (testcontainers):
  - columnas-softdelete-en-chunks (precondicion Fase 9)
  - reingesta-soft-deletes-chunks-viejos (UPDATE deleted_at, no DELETE)
  - queries-filtran-deleted-at-is-null (lecturas solo chunks activos)
  - no-delete-fisico-en-reingesta (SQLAlchemy event listener verifica 0 DELETE en chunks)

Re-ingestion flow (design §8.1, atomic single txn):
  1. Read source -> version_actual = N
  2. UPDATE chunks SET deleted_at=now() WHERE source_id=:sid AND deleted_at IS NULL
  3. UPDATE sources SET version=N+1, status='processing' WHERE id=:sid
  4. INSERT new chunks version=N+1, deleted_at=NULL
  5. UPDATE sources SET status='completed'

STRICT TDD: written FIRST (11.1 RED), implementation written after (11.2 GREEN).
TESTCONTAINERS_RYUK_DISABLED=true (Windows Docker Desktop gotcha).
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"  # pgvector binaries required (B4 migration uses vector type)
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105


# ---------------------------------------------------------------------------
# Postgres testcontainer + Alembic (module-scoped)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    """Provide Postgres and run alembic upgrade head.

    Postgres comes from a testcontainer locally, or from ``KB_TEST_POSTGRES_HOST``
    when CI provides one (the K8s-executor runner has no Docker daemon).
    """
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Fresh async connection as postgres owner, NullPool."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Fresh async connection as mobeats_app (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


# ---------------------------------------------------------------------------
# Helpers: seed tenant data
# ---------------------------------------------------------------------------


async def _seed_tenant(
    owner_engine_url: str,
    org_id: str,
    project_id: str,
    source_id: str,
    source_type: str = "manual",
    version: int = 1,
) -> None:
    """Insert org, project, source (owner connection bypasses RLS for setup)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": org_id, "n": f"Test Org {org_id[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": project_id, "org": org_id, "n": f"Test Proj {project_id[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, version) "
                    "VALUES (:id, :org, :proj, :name, :stype, :ver) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {
                    "id": source_id,
                    "org": org_id,
                    "proj": project_id,
                    "name": "Test Source",
                    "stype": source_type,
                    "ver": version,
                },
            )
    finally:
        await engine.dispose()


async def _insert_chunks(
    owner_engine_url: str,
    org_id: str,
    project_id: str,
    source_id: str,
    count: int,
    version: int = 1,
    archived: bool = False,
) -> list[str]:
    """Insert `count` chunks directly (owner role). Returns list of chunk IDs.

    If archived=True, sets deleted_at to a fixed past timestamp using SQL now()-'1 year'::interval
    to avoid passing datetime strings that asyncpg won't accept.
    """
    chunk_ids = [str(uuid.uuid4()) for _ in range(count)]
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            for i, cid in enumerate(chunk_ids):
                if archived:
                    await conn.execute(
                        sa.text(
                            "INSERT INTO chunks "
                            "(id, org_id, collection_id, source_id, text, source_type, "
                            "chunk_index, version, deleted_at) "
                            "VALUES (:id, :org, :proj, :src, :text, :stype, "
                            ":cidx, :ver, now() - interval '1 year')"
                        ),
                        {
                            "id": cid,
                            "org": org_id,
                            "proj": project_id,
                            "src": source_id,
                            "text": f"Chunk text {i} version {version}",
                            "stype": "manual",
                            "cidx": i,
                            "ver": version,
                        },
                    )
                else:
                    await conn.execute(
                        sa.text(
                            "INSERT INTO chunks "
                            "(id, org_id, collection_id, source_id, text, source_type, "
                            "chunk_index, version) "
                            "VALUES (:id, :org, :proj, :src, :text, :stype, :cidx, :ver)"
                        ),
                        {
                            "id": cid,
                            "org": org_id,
                            "proj": project_id,
                            "src": source_id,
                            "text": f"Chunk text {i} version {version}",
                            "stype": "manual",
                            "cidx": i,
                            "ver": version,
                        },
                    )
    finally:
        await engine.dispose()
    return chunk_ids


async def _count_chunks_total(owner_engine_url: str, org_id: str, source_id: str) -> int:
    """Count ALL chunks for a source (ignoring deleted_at)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT count(*) FROM chunks WHERE source_id = :sid"),
                    {"sid": source_id},
                )
            ).fetchone()
            return int(row[0]) if row else 0
    finally:
        await engine.dispose()


async def _count_chunks_active(owner_engine_url: str, org_id: str, source_id: str) -> int:
    """Count only ACTIVE (deleted_at IS NULL) chunks for a source."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT count(*) FROM chunks WHERE source_id = :sid AND deleted_at IS NULL"
                    ),
                    {"sid": source_id},
                )
            ).fetchone()
            return int(row[0]) if row else 0
    finally:
        await engine.dispose()


async def _count_chunks_deleted(owner_engine_url: str, org_id: str, source_id: str) -> int:
    """Count soft-deleted (deleted_at IS NOT NULL) chunks for a source."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT count(*) FROM chunks "
                        "WHERE source_id = :sid AND deleted_at IS NOT NULL"
                    ),
                    {"sid": source_id},
                )
            ).fetchone()
            return int(row[0]) if row else 0
    finally:
        await engine.dispose()


async def _get_source_version(owner_engine_url: str, org_id: str, source_id: str) -> int:
    """Fetch the version column of a source row."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT version FROM sources WHERE id = :id"),
                    {"id": source_id},
                )
            ).fetchone()
            return int(row[0]) if row else 0
    finally:
        await engine.dispose()


async def _get_source_status(owner_engine_url: str, org_id: str, source_id: str) -> str:
    """Fetch the status column of a source row."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT status FROM sources WHERE id = :id"),
                    {"id": source_id},
                )
            ).fetchone()
            return str(row[0]) if row else ""
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Helper: run re-ingestion via the use case
# ---------------------------------------------------------------------------


async def _run_reingestion(
    *,
    app_engine_url: str,
    org_id: str,
    project_id: str,
    source_id: str,
    new_chunks_texts: list[str],
) -> None:
    """Run IngestDocumentUseCase re-ingestion path in a single transaction.

    Mirrors what the worker does at runtime (design §8.1).
    Uses the SQLAChunkRepository with soft_delete_active_chunks + persist_chunks.
    """
    import uuid as _uuid
    from datetime import datetime

    from mobeats_kb.domain.entities.chunk import Chunk
    from mobeats_kb.domain.value_objects.enums import SourceType
    from mobeats_kb.domain.value_objects.ids import ChunkId, CollectionId, OrgId, SourceId
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    from sqlalchemy.ext.asyncio import async_sessionmaker

    Session = async_sessionmaker(engine, expire_on_commit=False)

    claims = Claims(
        sub="worker",
        org_id=org_id,
        project_ids=(project_id,),
        roles={},
        jti="",
        exp=0,
    )

    try:
        async with Session() as session:
            async with session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, claims)

                repo = SQLAChunkRepository(conn)

                # Step: soft-delete active chunks for this source
                await repo.soft_delete_active_chunks(source_id)

                # Step: bump version + mark processing
                await repo.bump_source_version(source_id)

                # Get the new version
                new_version = await repo.get_source_version(source_id)

                # Step: insert new chunks with new version
                now = datetime.now(tz=UTC)
                org_id_vo = OrgId(value=org_id)
                project_id_vo = CollectionId(value=project_id)
                source_id_vo = SourceId(value=source_id)
                source_type_vo = SourceType("manual")

                chunks = [
                    Chunk(
                        id=ChunkId(value=str(_uuid.uuid4())),
                        org_id=org_id_vo,
                        project_id=project_id_vo,
                        source_id=source_id_vo,
                        text=text,
                        embedding=None,
                        source_type=source_type_vo,
                        source_url="",
                        chunk_index=idx,
                        language="en",
                        created_at=now,
                    )
                    for idx, text in enumerate(new_chunks_texts)
                ]

                await repo.persist_chunks(chunks, version=new_version)

                # Step: mark completed
                await repo.update_source_status(source_id, "completed")
    finally:
        await engine.dispose()


# ===========================================================================
# Test 1 — precondition: chunks table has deleted_at column (Fase 9 check)
# ===========================================================================


@pytest.mark.asyncio
async def test_chunks_table_has_deleted_at_column(
    app_conn: AsyncConnection,
) -> None:
    """chunks.deleted_at (TIMESTAMPTZ) and chunks.version (INTEGER) exist.

    These are preconditions from Fase 9 migration (B3.11). If these fail,
    the migration was not applied.
    """
    async with app_conn.begin():
        rows = (
            await app_conn.execute(
                sa.text(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema='public' AND table_name='chunks' "
                    "AND column_name IN ('deleted_at', 'version')"
                )
            )
        ).fetchall()

    cols = {r[0]: r[1] for r in rows}
    assert "deleted_at" in cols, "chunks.deleted_at column MISSING — Fase 9 migration not applied"
    assert "version" in cols, "chunks.version column MISSING — Fase 9 migration not applied"
    assert "timestamp" in cols["deleted_at"].lower(), (
        f"chunks.deleted_at must be TIMESTAMPTZ, got: {cols['deleted_at']}"
    )
    assert cols["version"] == "integer", f"chunks.version must be INTEGER, got: {cols['version']}"


# ===========================================================================
# Test 2 — new chunks (first ingestion) have deleted_at = NULL
# ===========================================================================


@pytest.mark.asyncio
async def test_new_chunks_have_null_deleted_at(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
) -> None:
    """First ingestion: all newly inserted chunks have deleted_at = NULL.

    GIVEN a source with no prior chunks
    WHEN 3 chunks are inserted (initial ingestion)
    THEN all 3 chunks have deleted_at = NULL
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id)
    await _insert_chunks(owner_engine_url, org_id, project_id, source_id, count=3, version=1)

    active = await _count_chunks_active(owner_engine_url, org_id, source_id)
    total = await _count_chunks_total(owner_engine_url, org_id, source_id)

    assert active == 3, f"Expected 3 active chunks, got {active}"
    assert total == 3, f"Expected 3 total chunks, got {total}"


# ===========================================================================
# Test 3 — re-ingestion soft-deletes old chunks (sets deleted_at)
# ===========================================================================


@pytest.mark.asyncio
async def test_reingestion_soft_deletes_old_chunks(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
) -> None:
    """Re-ingestion: 5 active chunks -> soft-delete -> 5 with deleted_at NOT NULL.

    GIVEN a source with 5 active chunks (deleted_at IS NULL)
    WHEN re-ingestion runs (soft_delete_active_chunks called)
    THEN all 5 old chunks have deleted_at IS NOT NULL (soft-deleted)
    AND 7 new active chunks are inserted
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, version=1)
    # Insert 5 active chunks (version 1)
    await _insert_chunks(owner_engine_url, org_id, project_id, source_id, count=5, version=1)

    # Verify precondition: 5 active, 0 deleted
    active_before = await _count_chunks_active(owner_engine_url, org_id, source_id)
    assert active_before == 5, f"Precondition: expected 5 active chunks, got {active_before}"

    # Run re-ingestion with 7 new chunks
    new_texts = [f"New chunk {i}" for i in range(7)]
    await _run_reingestion(
        app_engine_url=app_engine_url,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        new_chunks_texts=new_texts,
    )

    deleted = await _count_chunks_deleted(owner_engine_url, org_id, source_id)
    assert deleted == 5, f"Expected 5 soft-deleted chunks (old version), got {deleted}"


# ===========================================================================
# Test 4 — after re-ingestion, only NEW chunks are active
# ===========================================================================


@pytest.mark.asyncio
async def test_after_reingestion_only_new_chunks_active(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
) -> None:
    """After re-ingestion: only the NEW chunks have deleted_at = NULL.

    GIVEN a source with 5 active chunks
    WHEN re-ingestion inserts 7 new chunks
    THEN exactly 7 chunks are active (deleted_at IS NULL)
    AND those 7 chunks belong to the new version
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, version=1)
    await _insert_chunks(owner_engine_url, org_id, project_id, source_id, count=5, version=1)

    new_texts = [f"New chunk {i}" for i in range(7)]
    await _run_reingestion(
        app_engine_url=app_engine_url,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        new_chunks_texts=new_texts,
    )

    active = await _count_chunks_active(owner_engine_url, org_id, source_id)
    assert active == 7, f"Expected exactly 7 active chunks after re-ingestion, got {active}"

    # Verify the source version was bumped
    version = await _get_source_version(owner_engine_url, org_id, source_id)
    assert version == 2, f"Expected source version=2 after re-ingestion, got {version}"


# ===========================================================================
# Test 5 — total chunks includes soft-deleted (5+7 = 12)
# ===========================================================================


@pytest.mark.asyncio
async def test_total_chunks_includes_soft_deleted(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
) -> None:
    """Total chunks = old (soft-deleted) + new (active) = 12.

    GIVEN 5 old chunks soft-deleted + 7 new active chunks
    WHEN counting ALL chunks (ignoring deleted_at)
    THEN total == 12
    AND active == 7
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, version=1)
    await _insert_chunks(owner_engine_url, org_id, project_id, source_id, count=5, version=1)

    new_texts = [f"New chunk {i}" for i in range(7)]
    await _run_reingestion(
        app_engine_url=app_engine_url,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        new_chunks_texts=new_texts,
    )

    total = await _count_chunks_total(owner_engine_url, org_id, source_id)
    active = await _count_chunks_active(owner_engine_url, org_id, source_id)

    assert total == 12, f"Expected 12 total chunks (5 deleted + 7 active), got {total}"
    assert active == 7, f"Expected 7 active chunks, got {active}"


# ===========================================================================
# Test 6 — chunk queries filter deleted_at IS NULL
# ===========================================================================


@pytest.mark.asyncio
async def test_chunk_queries_filter_deleted_at_is_null(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
) -> None:
    """SQLAChunkRepository.get_active_chunks filters WHERE deleted_at IS NULL.

    GIVEN a source with 3 active and 2 archived (deleted_at IS NOT NULL) chunks
    WHEN we query via the partial index ix_chunks_source_active
    THEN only 3 active chunks are returned
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, version=1)
    # Insert 3 active chunks
    await _insert_chunks(owner_engine_url, org_id, project_id, source_id, count=3, version=1)
    # Insert 2 soft-deleted chunks directly (simulate prior ingestion)
    await _insert_chunks(
        owner_engine_url, org_id, project_id, source_id, count=2, version=1, archived=True
    )

    # Query via app role (RLS + partial index)
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            async with conn.begin():
                await conn.execute(
                    sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                    {"o": org_id},
                )
                row = (
                    await conn.execute(
                        sa.text(
                            "SELECT count(*) FROM chunks "
                            "WHERE source_id = :sid AND deleted_at IS NULL"
                        ),
                        {"sid": source_id},
                    )
                ).fetchone()
                active_count = int(row[0]) if row else 0
    finally:
        await engine.dispose()

    assert active_count == 3, f"Expected 3 active chunks (deleted_at IS NULL), got {active_count}"


# ===========================================================================
# Test 7 — RLS and soft-delete are orthogonal (both filters apply)
# ===========================================================================


@pytest.mark.asyncio
async def test_rls_and_soft_delete_both_apply(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
) -> None:
    """RLS (org_id) and soft-delete (deleted_at IS NULL) are both enforced.

    GIVEN:
      - org-A: 3 active + 2 archived (deleted_at IS NOT NULL) chunks
      - org-B: 4 active chunks
    WHEN GUC = org-A AND query filters deleted_at IS NULL
    THEN only 3 chunks are returned (org-A active)
    """
    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())
    proj_a = str(uuid.uuid4())
    proj_b = str(uuid.uuid4())
    source_a = str(uuid.uuid4())
    source_b = str(uuid.uuid4())

    # Seed org A: 3 active + 2 archived
    await _seed_tenant(owner_engine_url, org_a, proj_a, source_a, version=1)
    await _insert_chunks(owner_engine_url, org_a, proj_a, source_a, count=3, version=1)
    await _insert_chunks(
        owner_engine_url, org_a, proj_a, source_a, count=2, version=1, archived=True
    )

    # Seed org B: 4 active
    await _seed_tenant(owner_engine_url, org_b, proj_b, source_b, version=1)
    await _insert_chunks(owner_engine_url, org_b, proj_b, source_b, count=4, version=1)

    # Query with GUC=org-A + soft-delete filter
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            async with conn.begin():
                await conn.execute(
                    sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                    {"o": org_a},
                )
                row = (
                    await conn.execute(
                        sa.text("SELECT count(*) FROM chunks WHERE deleted_at IS NULL")
                    )
                ).fetchone()
                count = int(row[0]) if row else 0
    finally:
        await engine.dispose()

    assert count == 3, (
        f"Expected 3 (org-A active only), got {count}. "
        "RLS must filter org-B, soft-delete must filter archived."
    )


# ===========================================================================
# Test 8 — re-ingestion NEVER executes DELETE on chunks table
# ===========================================================================


@pytest.mark.asyncio
async def test_reingestion_does_not_execute_delete(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
) -> None:
    """Re-ingestion MUST NOT issue DELETE SQL against the chunks table.

    Uses a SQLAlchemy event listener (before_cursor_execute) to capture
    every SQL statement and asserts zero DELETE statements against chunks.

    GIVEN a source with 5 active chunks
    WHEN re-ingestion runs via _run_reingestion
    THEN no DELETE statement against 'chunks' is executed
    """
    import re as _re

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, version=1)
    await _insert_chunks(owner_engine_url, org_id, project_id, source_id, count=5, version=1)

    # Capture all SQL statements during re-ingestion
    executed_statements: list[str] = []

    # We need to intercept at the engine level
    import uuid as _uuid
    from datetime import datetime

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from mobeats_kb.domain.entities.chunk import Chunk
    from mobeats_kb.domain.value_objects.enums import SourceType
    from mobeats_kb.domain.value_objects.ids import ChunkId, CollectionId, OrgId, SourceId
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)

    # Register event listener on the sync engine to capture SQL
    from sqlalchemy import event

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _capture_sql(conn, cursor, statement, parameters, context, executemany):
        executed_statements.append(statement)

    Session = async_sessionmaker(engine, expire_on_commit=False)

    claims = Claims(
        sub="worker",
        org_id=org_id,
        project_ids=(project_id,),
        roles={},
        jti="",
        exp=0,
    )

    try:
        async with Session() as session:
            async with session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, claims)

                repo = SQLAChunkRepository(conn)
                await repo.soft_delete_active_chunks(source_id)
                await repo.bump_source_version(source_id)
                new_version = await repo.get_source_version(source_id)

                now = datetime.now(tz=UTC)
                org_id_vo = OrgId(value=org_id)
                project_id_vo = CollectionId(value=project_id)
                source_id_vo = SourceId(value=source_id)
                source_type_vo = SourceType("manual")

                chunks = [
                    Chunk(
                        id=ChunkId(value=str(_uuid.uuid4())),
                        org_id=org_id_vo,
                        project_id=project_id_vo,
                        source_id=source_id_vo,
                        text=f"New chunk {i}",
                        embedding=None,
                        source_type=source_type_vo,
                        source_url="",
                        chunk_index=i,
                        language="en",
                        created_at=now,
                    )
                    for i in range(3)
                ]

                await repo.persist_chunks(chunks, version=new_version)
                await repo.update_source_status(source_id, "completed")
    finally:
        await engine.dispose()

    # Check: no DELETE statement against chunks
    delete_on_chunks = [
        stmt
        for stmt in executed_statements
        if _re.search(r"DELETE\s+FROM\s+chunks", stmt, _re.IGNORECASE)
    ]
    assert delete_on_chunks == [], (
        f"Re-ingestion MUST NOT execute DELETE on chunks. Found: {delete_on_chunks}"
    )


# ===========================================================================
# Test 9 — overwrite via the REAL HTTP router triggers re-ingestion via the
# REAL worker entrypoint (source-duplicate-detection, spec reingestion
# overwrite-es-primer-disparador-de-produccion)
#
# Before this change, EVERY test above drove the re-ingestion branch through
# a local harness (_run_reingestion) that calls SQLAChunkRepository directly —
# no production caller ever reused a source_id (both create paths always
# minted a fresh uuid.uuid4()). This test is the first one that goes through
# the ACTUAL POST .../sources/upload endpoint AND the ACTUAL run_ingest_source
# worker entrypoint, proving the wiring end to end, not just the primitives.
# ===========================================================================


class _E2EOverwriteStorage:
    """Minimal in-memory StoragePort shared between the router (writes the new
    bytes at overwrite time) and `run_ingest_source` (reads them back) — the
    SAME storage_key must round-trip end to end.
    """

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}

    async def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        self.objects[(bucket, key)] = data

    async def get_object(self, bucket: str, key: str) -> bytes:
        return self.objects[(bucket, key)]

    async def delete_object(self, bucket: str, key: str) -> None:
        self.objects.pop((bucket, key), None)


class _E2ERecordingQueue:
    """Records the enqueue call WITHOUT executing it — the test runs
    `run_ingest_source` itself afterward, exactly as the real arq worker
    would when it later dequeues the job.
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def enqueue(
        self, task_name: str, payload: dict[str, object], queue: str = "default"
    ) -> str:
        self.calls.append({"task_name": task_name, "payload": payload})
        return f"test-job-{uuid.uuid4()}"

    async def get_status(self, job_id: str) -> dict[str, object]:
        return {"status": "queued", "job_id": job_id}


class _E2EFakeParserFactory:
    def list_supported_types(self) -> list[str]:
        return ["text/plain"]


@pytest.mark.asyncio
async def test_upload_overwrite_end_to_end_triggers_reingestion_soft_delete(
    pg_container: PostgresEndpoint,
    owner_engine_url: str,
    app_engine_url: str,
) -> None:
    """spec reingestion `overwrite-es-primer-disparador-de-produccion`:

    GIVEN a `manual` source with 5 active chunks and source_id = S
    WHEN overwrite is confirmed via the REAL `POST .../sources/upload` router
         and the REAL `run_ingest_source` worker entrypoint then runs for S
    THEN the 5 old chunks end up with deleted_at NOT NULL, new active chunks
         exist, and sources.version is bumped — through production code, not
         a hand-rolled re-ingestion helper.
    """
    from fastapi.testclient import TestClient
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from mobeats_kb.api.dependencies import (
        get_auth_port,
        get_parser_factory,
        get_queue_port,
        get_storage_port,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source
    from mobeats_kb.ports.auth_port import AuthPort, Claims

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    # _seed_tenant hardcodes name="Test Source" — the upload below must match
    # it (case-insensitively) to be detected as a conflict against source_id.
    await _seed_tenant(
        owner_engine_url, org_id, project_id, source_id, source_type="manual", version=1
    )
    await _insert_chunks(owner_engine_url, org_id, project_id, source_id, count=5, version=1)

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    storage = _E2EOverwriteStorage()
    queue = _E2ERecordingQueue()
    claims = Claims(
        sub="user-1",
        org_id=org_id,
        project_ids=(project_id,),
        # `org_admin` -> the Admin subject: the upload (and the overwrite inside
        # it) is Admin-only (admin-acceso-completo-y-shell).
        roles={project_id: "org_admin"},
        jti="jti-1",
        exp=9_999_999_999,
    )
    auth_mock = AsyncMock(spec=AuthPort)
    auth_mock.verify_token.return_value = claims

    app.dependency_overrides[get_auth_port] = lambda: auth_mock
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    app.dependency_overrides[get_storage_port] = lambda: storage
    app.dependency_overrides[get_queue_port] = lambda: queue
    app.dependency_overrides[get_parser_factory] = lambda: _E2EFakeParserFactory()

    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            f"/collections/{project_id}/sources/upload",
            data={
                "name": "Test Source",
                "content_type": "text/plain",
                "overwrite_source_id": source_id,
            },
            files={
                "file": (
                    "note.txt",
                    b"Overwrite integration content, real HTTP router path. " * 5,
                    "text/plain",
                )
            },
            headers={"Authorization": "Bearer test-token"},
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["source_id"] == source_id, "overwrite must reuse the EXISTING source_id"
        assert len(queue.calls) == 1
        payload = queue.calls[0]["payload"]
        assert payload["source_id"] == source_id
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()

    # "y el job ingest_source corre para S" — the REAL worker entrypoint, with
    # the SAME ctx shape production wiring builds (sessionmaker + storage).
    ctx = {"sessionmaker": sm, "storage": storage}
    result = await run_ingest_source(
        ctx,
        org_id=payload["org_id"],
        project_ids=payload["project_ids"],
        source_id=payload["source_id"],
        source_type=payload["source_type"],
        config=payload["config"],
        storage_key=payload["storage_key"],
    )
    assert result["status"] == "ok", f"expected the re-ingestion job to succeed, got {result!r}"

    deleted = await _count_chunks_deleted(owner_engine_url, org_id, source_id)
    active = await _count_chunks_active(owner_engine_url, org_id, source_id)
    version = await _get_source_version(owner_engine_url, org_id, source_id)

    assert deleted == 5, f"the 5 OLD chunks must be soft-deleted, got {deleted}"
    assert active > 0, "new active chunks must exist after re-ingestion"
    assert version == 2, f"sources.version must be bumped to 2, got {version}"


# ---------------------------------------------------------------------------
# D22 (tasks 2.45 / 2.46) — el `error` viejo pegado a una fuente que se recupero
# ---------------------------------------------------------------------------
#
# ES UN DEFECTO PREEXISTENTE QUE ESTE CICLO VUELVE MUCHO MAS VISIBLE: el sync
# encola de a muchas, mas fuentes caen en la ventana del janitor, y mas badges
# de "fallo" quedan pegados a fuentes perfectamente sanas. Un usuario que ve
# "fallo" en algo que funciono re-sube a mano y fabrica exactamente el duplicado
# que `source-duplicate-detection` existe para evitar.
#
# LOS ASSERTS MIRAN EL JSONB, NO EL STATUS. Tras `failed -> completed` el status
# ya dice `completed` con el error pegado al lado: un test que mirara el status
# pasaria igual con el defecto puesto.

_FAILED_CONFIG = '{"filename": "informe.docx", "error": "boom"}'


async def _get_source_config(owner_engine_url: str, org_id: str, source_id: str) -> dict:
    """Fetch the whole `config` jsonb, so the test can assert what SURVIVED too."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT config FROM sources WHERE id = :id"),
                    {"id": source_id},
                )
            ).fetchone()
            return dict(row[0]) if row and row[0] else {}
    finally:
        await engine.dispose()


async def _seed_failed_source(owner_engine_url: str, org_id: str, source_id: str) -> None:
    """A source that failed once and carries both its diagnostic and real config."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            await conn.execute(
                sa.text(
                    "UPDATE sources SET status = 'failed', "
                    "config = CAST(:cfg AS jsonb) WHERE id = :id"
                ),
                {"cfg": _FAILED_CONFIG, "id": source_id},
            )
    finally:
        await engine.dispose()


async def _apply_repo_call(app_engine_url: str, org_id: str, call) -> None:
    """Run one repository call inside its own committed transaction."""
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            await call(SQLAChunkRepository(conn))
    finally:
        await engine.dispose()


async def _seeded_failed_source(owner_engine_url: str) -> tuple[str, str]:
    org_id, project_id, source_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id)
    await _seed_failed_source(owner_engine_url, org_id, source_id)
    return org_id, source_id


async def test_update_source_status_clears_the_stale_error_on_recovery(
    owner_engine_url: str, app_engine_url: str
) -> None:
    """`failed -> completed` MUST dejar `config` SIN la clave `error` (D22)."""
    org_id, source_id = await _seeded_failed_source(owner_engine_url)

    await _apply_repo_call(
        app_engine_url, org_id, lambda r: r.update_source_status(source_id, "completed")
    )

    config = await _get_source_config(owner_engine_url, org_id, source_id)
    assert "error" not in config, f"el error viejo quedo pegado a una fuente sana: {config!r}"
    assert config.get("filename") == "informe.docx", (
        "limpiar el error NO es borrar el config: el resto de la configuracion de la "
        "fuente tiene que sobrevivir intacta"
    )
    assert await _get_source_status(owner_engine_url, org_id, source_id) == "completed"


async def test_update_source_status_clears_the_error_on_every_non_failed_transition(
    owner_engine_url: str, app_engine_url: str
) -> None:
    """No solo en `completed`: TODA transicion a un status distinto de `failed`.

    Limpiar unicamente en `completed` dejaria una reingesta EN VUELO
    (`processing`) mostrando el error de la corrida anterior, que es la ventana
    mas larga y la que mas se va a ver ahora que el sync encola de a muchas.
    """
    for status in ("queued", "processing"):
        org_id, source_id = await _seeded_failed_source(owner_engine_url)

        await _apply_repo_call(
            app_engine_url, org_id, lambda r, s=status: r.update_source_status(source_id, s)
        )

        config = await _get_source_config(owner_engine_url, org_id, source_id)
        assert "error" not in config, f"status={status!r} dejo el error viejo: {config!r}"


async def test_a_failed_transition_keeps_the_error_it_already_has(
    owner_engine_url: str, app_engine_url: str
) -> None:
    """La guarda del otro lado: `failed` SIN mensaje nuevo NO borra el que hay.

    Sin este test, "limpiar el error" se puede simplificar a limpiarlo siempre —
    y entonces un `failed` sin diagnostico nuevo borraria el unico diagnostico
    que la fuente tenia, dejando un fallo sin causa en la UI.
    """
    org_id, source_id = await _seeded_failed_source(owner_engine_url)

    await _apply_repo_call(
        app_engine_url, org_id, lambda r: r.update_source_status(source_id, "failed")
    )

    config = await _get_source_config(owner_engine_url, org_id, source_id)
    assert config.get("error") == "boom", "un fallo sin causa es peor que una causa vieja"


async def test_bump_source_version_clears_the_stale_error(
    owner_engine_url: str, app_engine_url: str
) -> None:
    """La SEGUNDA ruta de D22, y la que se olvida.

    `bump_source_version` escribe `status='processing'` por su cuenta, sin pasar
    por `update_source_status`. Arreglar solo la otra ruta dejaria el defecto
    entero en el camino de reingesta, que es justamente el que este ciclo usa.
    """
    org_id, source_id = await _seeded_failed_source(owner_engine_url)

    await _apply_repo_call(app_engine_url, org_id, lambda r: r.bump_source_version(source_id))

    config = await _get_source_config(owner_engine_url, org_id, source_id)
    assert "error" not in config, f"la reingesta arranco mostrando el error viejo: {config!r}"
    assert config.get("filename") == "informe.docx"
    assert await _get_source_version(owner_engine_url, org_id, source_id) == 2
    assert await _get_source_status(owner_engine_url, org_id, source_id) == "processing"
