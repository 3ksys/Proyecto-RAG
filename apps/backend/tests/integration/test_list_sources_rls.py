"""Integration tests: GET /projects/{id}/sources — chunk_count correctness + RLS (Phase 2, T2-01).

Uses a REAL Postgres via testcontainers (same pattern as test_chunks_persistence_rls.py).
Connects as mobeats_app (no BYPASSRLS) and exercises the SQL query directly against
seeded data — no FastAPI overhead, directly validating the data layer.

Covers R-GS-02, R-GS-04, R-GS-05:
  - chunk_count correctness: source with N active chunks → N
  - 0-chunk source → 0 via LEFT JOIN (not excluded)
  - soft-deleted chunks excluded from chunk_count (COUNT FILTER WHERE deleted_at IS NULL)
  - soft-deleted sources excluded entirely (WHERE s.deleted_at IS NULL)
  - RLS cross-tenant: org_A token + org_B project_id → sources=[]
  - GUC no-leak across pooled connections (SET LOCAL pattern)

Strict TDD: written BEFORE the implementation (RED phase).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Container constants (mirrors test_chunks_persistence_rls.py)
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/

# Module-level org IDs seeded once
ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# The SQL under test — must match the implementation in routers/sources.py
# ---------------------------------------------------------------------------

_LIST_SOURCES_SQL = text(
    """
    SELECT
        s.name,
        s.source_type,
        s.status,
        COUNT(c.id) FILTER (WHERE c.deleted_at IS NULL) AS chunk_count
    FROM sources s
    LEFT JOIN chunks c ON c.source_id = s.id AND c.org_id = s.org_id
    WHERE s.project_id = :pid
      AND s.deleted_at IS NULL
    GROUP BY s.id, s.name, s.source_type, s.status
    ORDER BY s.created_at DESC
    """
)


# ---------------------------------------------------------------------------
# Container + migration fixtures
# ---------------------------------------------------------------------------


def _async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    """Poll SELECT 1 until Postgres accepts asyncpg connections (bounded ~30s)."""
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
    """Start a real Postgres container, run alembic upgrade head, yield (host, port)."""
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:  # pragma: no cover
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
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    try:
        wait_for_logs(container, r"database system is ready to accept connections", timeout=60)
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(5432))

        owner_url = _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)
        asyncio.run(_connect_with_retry(owner_url))

        env = {**os.environ, "DATABASE_URL": owner_url}
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(_BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            pytest.fail(
                f"alembic upgrade head failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
            )
        yield host, port
    finally:
        container.stop()


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: tuple[str, int]) -> str:
    host, port = pg_container
    return _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)


@pytest.fixture(scope="module")
def app_engine_url(pg_container: tuple[str, int]) -> str:
    host, port = pg_container
    return _async_url(host, port, _APP_USER, _APP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Async connection as mobeats_app (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    """SET LOCAL tenant GUC for current transaction."""
    await conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"),
        {"o": org_id},
    )


async def _insert_org(conn: AsyncConnection, org_id: str, name: str) -> None:
    await _set_org(conn, org_id)
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": name},
    )


async def _insert_project(conn: AsyncConnection, project_id: str, org_id: str, name: str) -> None:
    await conn.execute(
        sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": project_id, "org": org_id, "n": name},
    )


async def _insert_source(
    conn: AsyncConnection,
    source_id: str,
    org_id: str,
    project_id: str,
    name: str,
    source_type: str = "manual",
    deleted_at: datetime | None = None,
) -> None:
    if deleted_at is not None:
        await conn.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, project_id, name, source_type, deleted_at) "
                "VALUES (:id, :org, :proj, :name, :stype, :del)"
            ),
            {
                "id": source_id,
                "org": org_id,
                "proj": project_id,
                "name": name,
                "stype": source_type,
                "del": deleted_at,
            },
        )
    else:
        await conn.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, project_id, name, source_type) "
                "VALUES (:id, :org, :proj, :name, :stype)"
            ),
            {
                "id": source_id,
                "org": org_id,
                "proj": project_id,
                "name": name,
                "stype": source_type,
            },
        )


async def _insert_chunk(
    conn: AsyncConnection,
    chunk_id: str,
    org_id: str,
    project_id: str,
    source_id: str,
    chunk_index: int = 0,
    deleted_at: datetime | None = None,
) -> None:
    if deleted_at is not None:
        await conn.execute(
            sa.text(
                "INSERT INTO chunks "
                "(id, org_id, project_id, source_id, text, source_type, chunk_index, deleted_at) "
                "VALUES (:id, :org, :proj, :src, :text, :stype, :cidx, :del)"
            ),
            {
                "id": chunk_id,
                "org": org_id,
                "proj": project_id,
                "src": source_id,
                "text": f"chunk text {chunk_index}",
                "stype": "manual",
                "cidx": chunk_index,
                "del": deleted_at,
            },
        )
    else:
        await conn.execute(
            sa.text(
                "INSERT INTO chunks "
                "(id, org_id, project_id, source_id, text, source_type, chunk_index) "
                "VALUES (:id, :org, :proj, :src, :text, :stype, :cidx)"
            ),
            {
                "id": chunk_id,
                "org": org_id,
                "proj": project_id,
                "src": source_id,
                "text": f"chunk text {chunk_index}",
                "stype": "manual",
                "cidx": chunk_index,
            },
        )


# ---------------------------------------------------------------------------
# Module-scoped seed for chunk_count and RLS tests
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
async def seeded(owner_engine_url: str) -> dict[str, str]:
    """Seed org A + org B for isolation tests. Module-scoped (read-only tests).

    Org A layout:
      - proj_a
        - src_a_multi: 3 active chunks
        - src_a_zero: 0 chunks (LEFT JOIN must produce 0, NOT exclude row)
        - src_a_deleted: soft-deleted source (must be excluded)
        - src_a_partial_deleted_chunks: 2 chunks, 1 deleted → chunk_count=1

    Org B layout:
      - proj_b: 1 source, 1 chunk (for cross-tenant tests)
    """
    engine = create_async_engine(owner_engine_url)

    proj_a = str(uuid.uuid4())
    proj_b = str(uuid.uuid4())
    src_a_multi = str(uuid.uuid4())
    src_a_zero = str(uuid.uuid4())
    src_a_deleted = str(uuid.uuid4())
    src_a_partial = str(uuid.uuid4())
    src_b = str(uuid.uuid4())

    async with engine.begin() as conn:
        await _insert_org(conn, ORG_A, "Org A sources test")
        await _insert_project(conn, proj_a, ORG_A, "Project A")

        # Source with 3 active chunks
        await _insert_source(conn, src_a_multi, ORG_A, proj_a, "Multi Chunk Source")
        for i in range(3):
            await _insert_chunk(conn, str(uuid.uuid4()), ORG_A, proj_a, src_a_multi, i)

        # Source with 0 chunks (LEFT JOIN → chunk_count=0)
        await _insert_source(conn, src_a_zero, ORG_A, proj_a, "Zero Chunk Source")

        # Soft-deleted source (must NOT appear in results)
        await _insert_source(
            conn,
            src_a_deleted,
            ORG_A,
            proj_a,
            "Deleted Source",
            deleted_at=datetime(2024, 1, 1, 0, 0, 0, tzinfo=UTC),
        )
        # Add chunks to deleted source — should not affect anything since source is excluded
        await _insert_chunk(conn, str(uuid.uuid4()), ORG_A, proj_a, src_a_deleted, 0)

        # Source with 2 chunks, 1 soft-deleted → chunk_count=1
        await _insert_source(conn, src_a_partial, ORG_A, proj_a, "Partial Deleted Chunks Source")
        await _insert_chunk(conn, str(uuid.uuid4()), ORG_A, proj_a, src_a_partial, 0)  # active
        await _insert_chunk(
            conn,
            str(uuid.uuid4()),
            ORG_A,
            proj_a,
            src_a_partial,
            1,
            deleted_at=datetime(2024, 1, 1, 0, 0, 0, tzinfo=UTC),
        )  # deleted

    async with engine.begin() as conn:
        await _insert_org(conn, ORG_B, "Org B sources test")
        await _insert_project(conn, proj_b, ORG_B, "Project B")
        await _insert_source(conn, src_b, ORG_B, proj_b, "Org B Source")
        await _insert_chunk(conn, str(uuid.uuid4()), ORG_B, proj_b, src_b, 0)

    await engine.dispose()
    return {
        "org_a": ORG_A,
        "org_b": ORG_B,
        "proj_a": proj_a,
        "proj_b": proj_b,
        "src_a_multi": src_a_multi,
        "src_a_zero": src_a_zero,
        "src_a_deleted": src_a_deleted,
        "src_a_partial": src_a_partial,
        "src_b": src_b,
    }


# ---------------------------------------------------------------------------
# chunk_count correctness tests
# ---------------------------------------------------------------------------


async def test_chunk_count_for_source_with_n_active_chunks(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """Source with 3 active chunks → chunk_count=3 (R-GS-02).

    Validates COUNT FILTER (WHERE c.deleted_at IS NULL) returns the correct count.
    """
    async with app_conn.begin():
        await _set_org(app_conn, seeded["org_a"])
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})).fetchall()

    source_by_name = {row[0]: row for row in rows}
    assert "Multi Chunk Source" in source_by_name, (
        f"Expected 'Multi Chunk Source' in results, got: {list(source_by_name.keys())}"
    )
    row = source_by_name["Multi Chunk Source"]
    # row = (name, source_type, status, chunk_count)
    assert row[3] == 3, f"Expected chunk_count=3, got {row[3]}"


async def test_zero_chunk_source_appears_with_chunk_count_zero(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """Source with 0 chunks → chunk_count=0 via LEFT JOIN (not excluded) (R-GS-02).

    INNER JOIN would exclude this source. LEFT JOIN is required.
    """
    async with app_conn.begin():
        await _set_org(app_conn, seeded["org_a"])
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})).fetchall()

    source_by_name = {row[0]: row for row in rows}
    assert "Zero Chunk Source" in source_by_name, (
        f"Source with 0 chunks must appear in results (LEFT JOIN). "
        f"Got: {list(source_by_name.keys())}"
    )
    row = source_by_name["Zero Chunk Source"]
    assert row[3] == 0, f"Expected chunk_count=0 for source with no chunks, got {row[3]}"


async def test_soft_deleted_chunks_excluded_from_chunk_count(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """Soft-deleted chunks are excluded from chunk_count (COUNT FILTER) (R-GS-02).

    The 'Partial Deleted Chunks Source' has 2 chunks, 1 with deleted_at set.
    chunk_count MUST be 1 (only active chunks counted).
    """
    async with app_conn.begin():
        await _set_org(app_conn, seeded["org_a"])
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})).fetchall()

    source_by_name = {row[0]: row for row in rows}
    assert "Partial Deleted Chunks Source" in source_by_name, (
        f"Expected 'Partial Deleted Chunks Source' in results, got: {list(source_by_name.keys())}"
    )
    row = source_by_name["Partial Deleted Chunks Source"]
    assert row[3] == 1, (
        f"Expected chunk_count=1 (1 active + 1 deleted), got {row[3]}. "
        "Soft-deleted chunks MUST be excluded from COUNT."
    )


async def test_soft_deleted_sources_excluded_from_results(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """Sources with deleted_at IS NOT NULL MUST NOT appear in results (R-GS-02).

    The 'Deleted Source' row has deleted_at set → WHERE s.deleted_at IS NULL excludes it.
    """
    async with app_conn.begin():
        await _set_org(app_conn, seeded["org_a"])
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})).fetchall()

    source_names = [row[0] for row in rows]
    assert "Deleted Source" not in source_names, (
        f"Soft-deleted source MUST be excluded from results. Found in: {source_names}"
    )


async def test_only_active_sources_returned_for_project(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """Exactly 3 active sources for proj_a (multi, zero, partial) (R-GS-02).

    Asserts total count to catch any accidental inclusion of deleted source.
    """
    async with app_conn.begin():
        await _set_org(app_conn, seeded["org_a"])
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})).fetchall()

    assert len(rows) == 3, (
        f"Expected 3 active sources for proj_a (multi, zero, partial), got {len(rows)}. "
        f"Sources: {[r[0] for r in rows]}"
    )


# ---------------------------------------------------------------------------
# RLS cross-tenant isolation (R-GS-04)
# ---------------------------------------------------------------------------


async def test_rls_cross_tenant_org_a_token_org_b_project_returns_empty(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """org_A token + org_B project_id → sources=[] (cross-tenant isolation) (R-GS-04).

    With GUC=org_A, the sources table RLS filters to org_A rows only.
    Even if we query with project_id=proj_b (org_B's project), RLS returns 0 rows
    because no org_A sources have project_id=proj_b.
    """
    async with app_conn.begin():
        await _set_org(app_conn, seeded["org_a"])  # org_A token
        rows = (
            await app_conn.execute(
                _LIST_SOURCES_SQL,
                {"pid": seeded["proj_b"]},  # org_B project_id
            )
        ).fetchall()

    assert rows == [], (
        f"Cross-tenant isolation FAILED: org_A token + org_B project_id returned {rows}. "
        "RLS must ensure 0 rows for a cross-tenant query."
    )


async def test_rls_without_guc_returns_empty_for_any_project(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """No GUC set → NULLIF(...)::uuid is NULL → 0 rows (fail-safe) (R-GS-04).

    This verifies the fail-safe: an unauthenticated DB connection (no GUC)
    cannot see any sources data.
    """
    async with app_conn.begin():
        # Deliberately do NOT set the GUC
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})).fetchall()

    assert rows == [], f"No-GUC query MUST return 0 rows (fail-safe). Got {len(rows)} rows."


# ---------------------------------------------------------------------------
# GUC no-leak across pooled connections (R-GS-04, mirrors test_guc_does_not_leak)
# ---------------------------------------------------------------------------


async def test_guc_does_not_leak_to_next_sources_transaction(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """THE R7 vector for sources: SET LOCAL GUC does NOT survive into next transaction.

    Reuse SAME physical connection (NullPool engine, one connection):
    - txn-1: GUC=org_A, query sources for proj_a → sees 3 rows, COMMIT
    - txn-2: NO GUC, query sources for proj_a → MUST see 0 rows (GUC reset by COMMIT)
    """
    # txn-1: GUC=org_A, commit
    async with app_conn.begin():
        await _set_org(app_conn, seeded["org_a"])
        rows_a = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})).fetchall()
    assert len(rows_a) == 3, f"Expected 3 org_A sources in txn-1, got {len(rows_a)}"

    # txn-2: no GUC set — must see 0 (GUC reset by COMMIT via SET LOCAL)
    async with app_conn.begin():
        leaked_guc = (
            await app_conn.execute(sa.text("SELECT current_setting('app.current_org_id', true)"))
        ).scalar_one()
        rows_after = (
            await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})
        ).fetchall()

    assert leaked_guc in (None, ""), (
        f"GUC leaked across transactions: {leaked_guc!r}. "
        "SET LOCAL must be reset after COMMIT (design §6.4, R-GS-04)."
    )
    assert rows_after == [], (
        f"RLS leaked org_A rows into a GUC-less transaction: {len(rows_after)} rows. "
        "This is a cross-tenant data leak (R7, R-GS-04)."
    )


async def test_set_tenant_guc_helper_scopes_sources_query(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """set_tenant_guc (the production helper) scopes the sources query to the org.

    Exercises the EXACT production pattern from the router:
      conn = await session.connection()
      await set_tenant_guc(conn, claims)
      rows = await conn.execute(sql, {"pid": project_id})
    """
    claims = Claims(
        sub="u1",
        org_id=seeded["org_a"],
        project_ids=(seeded["proj_a"],),
        roles={seeded["proj_a"]: "analyst"},
        jti="j1",
        exp=0,
    )
    async with app_conn.begin():
        await set_tenant_guc(app_conn, claims)
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": seeded["proj_a"]})).fetchall()

    assert len(rows) == 3, (
        f"set_tenant_guc must scope query to org_a (3 active sources), got {len(rows)}"
    )
    names = {row[0] for row in rows}
    assert "Multi Chunk Source" in names
    assert "Zero Chunk Source" in names
    assert "Partial Deleted Chunks Source" in names
