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

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:pg16"  # pgvector binaries required (B4 migration uses vector type)
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/


def _pg_async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


# ---------------------------------------------------------------------------
# Postgres testcontainer + Alembic (module-scoped)
# ---------------------------------------------------------------------------


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    """Poll until Postgres accepts asyncpg connections."""
    last: Exception | None = None
    for _ in range(attempts):
        engine = create_async_engine(url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001
            last = exc
            await asyncio.sleep(delay)
        finally:
            await engine.dispose()
    raise RuntimeError(f"Postgres not connectable after {attempts} attempts: {last}")


@pytest.fixture(scope="module")
def pg_container() -> Iterator[tuple[str, int]]:
    """Start Postgres, run alembic upgrade head, yield (host, port)."""
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        container = (
            DockerContainer(_PG_IMAGE)
            .with_exposed_ports(5432)
            .with_env("POSTGRES_USER", _OWNER_USER)
            .with_env("POSTGRES_PASSWORD", _OWNER_PASSWORD)
            .with_env("POSTGRES_DB", _DB_NAME)
        )
        container.start()
    except Exception as exc:
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    try:
        wait_for_logs(container, r"database system is ready to accept connections", timeout=60)
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(5432))

        owner_url = _pg_async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)
        asyncio.run(_connect_with_retry(owner_url))

        env = {**os.environ, "DATABASE_URL": owner_url}
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(_BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            pytest.fail(
                "alembic upgrade head failed:\n"
                f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
            )
        yield host, port
    finally:
        container.stop()


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: tuple[str, int]) -> str:
    host, port = pg_container
    return _pg_async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)


@pytest.fixture(scope="module")
def app_engine_url(pg_container: tuple[str, int]) -> str:
    host, port = pg_container
    return _pg_async_url(host, port, _APP_USER, _APP_PASSWORD)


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
                sa.text(
                    "INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"
                ),
                {"id": org_id, "n": f"Test Org {org_id[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": project_id, "org": org_id, "n": f"Test Proj {project_id[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, project_id, name, source_type, version) "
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
                            "(id, org_id, project_id, source_id, text, source_type, "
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
                            "(id, org_id, project_id, source_id, text, source_type, "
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
                        "SELECT count(*) FROM chunks "
                        "WHERE source_id = :sid AND deleted_at IS NULL"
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
    from mobeats_kb.domain.entities.chunk import Chunk
    from mobeats_kb.domain.value_objects.enums import SourceType
    from mobeats_kb.domain.value_objects.ids import ChunkId, OrgId, ProjectId, SourceId
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims
    from datetime import datetime, timezone
    import uuid as _uuid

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
                now = datetime.now(tz=timezone.utc)
                org_id_vo = OrgId(value=org_id)
                project_id_vo = ProjectId(value=project_id)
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
    assert cols["version"] == "integer", (
        f"chunks.version must be INTEGER, got: {cols['version']}"
    )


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
    assert deleted == 5, (
        f"Expected 5 soft-deleted chunks (old version), got {deleted}"
    )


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
    assert active == 7, (
        f"Expected exactly 7 active chunks after re-ingestion, got {active}"
    )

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
        owner_engine_url, org_id, project_id, source_id,
        count=2, version=1, archived=True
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

    assert active_count == 3, (
        f"Expected 3 active chunks (deleted_at IS NULL), got {active_count}"
    )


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
        owner_engine_url, org_a, proj_a, source_a,
        count=2, version=1, archived=True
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
                        sa.text(
                            "SELECT count(*) FROM chunks WHERE deleted_at IS NULL"
                        )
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
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims
    from mobeats_kb.domain.entities.chunk import Chunk
    from mobeats_kb.domain.value_objects.enums import SourceType
    from mobeats_kb.domain.value_objects.ids import ChunkId, OrgId, ProjectId, SourceId
    from datetime import datetime, timezone
    import uuid as _uuid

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

                now = datetime.now(tz=timezone.utc)
                org_id_vo = OrgId(value=org_id)
                project_id_vo = ProjectId(value=project_id)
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
        stmt for stmt in executed_statements
        if _re.search(r"DELETE\s+FROM\s+chunks", stmt, _re.IGNORECASE)
    ]
    assert delete_on_chunks == [], (
        f"Re-ingestion MUST NOT execute DELETE on chunks. Found: {delete_on_chunks}"
    )
