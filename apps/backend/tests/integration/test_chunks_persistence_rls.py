"""Integration tests: sources + chunks RLS isolation (Fase 9, B3.11).

Mirrors the pattern of ``test_rls_multitenancy.py`` (B2 molde):
  - testcontainers Postgres:16
  - ``alembic upgrade head`` (applies B2 migration THEN Fase 9 migration)
  - connects as mobeats_app (no BYPASSRLS)

Covers spec ``chunks-persistence-rls``:
  - migracion-tablas-sources-chunks     (9.1 schema tests)
  - rls-habilitado-en-sources-y-chunks  (9.1 RLS enabled)
  - aislamiento-cross-tenant-sources-chunks (9.2 isolation)

RECONCILIATION NOTE (spec vs design §8):
  - spec migracion-tablas-sources-chunks §Scenario chunks says embedding vector(1536)
    NULL. Design §8 explicitly says NO embedding column in B3 (B4 adds vector(1024)+index).
    DESIGN WINS: chunks table has NO embedding column in B3.
  - spec §Scenario sources lists a subset of columns. Design §8 is more complete
    (source_url, status, version, deleted_at, UNIQUE(id,org_id), composite FK).
    DESIGN WINS: all design columns are verified here.

Strict TDD: tests written FIRST (RED), migration written after (GREEN).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"  # pgvector binaries required (B4 migration uses vector type)
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/

# Module-level org IDs for the isolation tests (seeded once per module).
ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


def _async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    """Poll until Postgres accepts asyncpg connections (bounded ~30 s).

    Postgres logs "ready to accept connections" TWICE — once during initdb,
    then again on the real start. wait_for_logs matches the FIRST; an immediate
    asyncpg connect can hit the restart and hang indefinitely on Windows Docker.
    Same pattern as test_rls_multitenancy.py (B2 molde).
    """
    last: Exception | None = None
    for _ in range(attempts):
        engine = create_async_engine(url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001 - bounded retry over startup race
            last = exc
            await asyncio.sleep(delay)
        finally:
            await engine.dispose()
    raise RuntimeError(f"Postgres not connectable after {attempts} attempts: {last}")


@pytest.fixture(scope="module")
def pg_container() -> Iterator[tuple[str, int]]:
    """Start a real Postgres container, run alembic upgrade head, yield (host, port).

    Pattern from test_rls_multitenancy.py:
      - TESTCONTAINERS_RYUK_DISABLED=true (Docker Desktop Windows)
      - wait_for_logs then _connect_with_retry (2nd "ready" gotcha)
      - Manual cleanup in finally (no Ryuk)
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:  # pragma: no cover - environment guard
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
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    try:
        wait_for_logs(
            container,
            r"database system is ready to accept connections",
            timeout=60,
        )
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(5432))

        owner_url = _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)
        # GOTCHA Windows: wait_for_logs catches the initdb "ready" line; the server
        # restarts. Poll with a real SELECT 1 before running alembic.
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
                "alembic upgrade head failed:\n"
                f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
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


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    """SET LOCAL tenant GUC for the current transaction."""
    await conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"),
        {"o": org_id},
    )


async def _insert_org(conn: AsyncConnection, org_id: str, name: str) -> None:
    """Insert an org. FORCE RLS applies even to owner, so GUC must be set."""
    await _set_org(conn, org_id)
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": name},
    )


async def _insert_project(conn: AsyncConnection, project_id: str, org_id: str, name: str) -> None:
    """Insert a project under the given org (GUC must already be set)."""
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
) -> None:
    """Insert a source row. GUC must be set to org_id before calling."""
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
    text: str = "sample text",
    chunk_index: int = 0,
) -> None:
    """Insert a chunk row. GUC must be set to org_id before calling."""
    await conn.execute(
        sa.text(
            "INSERT INTO chunks (id, org_id, project_id, source_id, text, source_type, chunk_index) "
            "VALUES (:id, :org, :proj, :src, :text, :stype, :cidx)"
        ),
        {
            "id": chunk_id,
            "org": org_id,
            "proj": project_id,
            "src": source_id,
            "text": text,
            "stype": "manual",
            "cidx": chunk_index,
        },
    )


@pytest.fixture(scope="module")
async def seeded(owner_engine_url: str) -> dict[str, str]:
    """Seed org A + org B with orgs, projects, sources, chunks. Module-scoped.

    Returns IDs for use in isolation tests.
    """
    engine = create_async_engine(owner_engine_url)

    proj_a = str(uuid.uuid4())
    proj_b = str(uuid.uuid4())
    source_a1 = str(uuid.uuid4())
    source_a2 = str(uuid.uuid4())
    source_b1 = str(uuid.uuid4())
    source_b2 = str(uuid.uuid4())
    chunk_a1 = str(uuid.uuid4())
    chunk_a2 = str(uuid.uuid4())
    chunk_b1 = str(uuid.uuid4())
    chunk_b2 = str(uuid.uuid4())

    # Org A: 1 project, 2 sources, 2 chunks
    async with engine.begin() as conn:
        await _insert_org(conn, ORG_A, "Org A")
        await _insert_project(conn, proj_a, ORG_A, "Project A")
        await _insert_source(conn, source_a1, ORG_A, proj_a, "Source A1")
        await _insert_source(conn, source_a2, ORG_A, proj_a, "Source A2")
        await _insert_chunk(conn, chunk_a1, ORG_A, proj_a, source_a1, "Chunk A1 text", 0)
        await _insert_chunk(conn, chunk_a2, ORG_A, proj_a, source_a2, "Chunk A2 text", 0)

    # Org B: 1 project, 2 sources, 2 chunks
    async with engine.begin() as conn:
        await _insert_org(conn, ORG_B, "Org B")
        await _insert_project(conn, proj_b, ORG_B, "Project B")
        await _insert_source(conn, source_b1, ORG_B, proj_b, "Source B1")
        await _insert_source(conn, source_b2, ORG_B, proj_b, "Source B2")
        await _insert_chunk(conn, chunk_b1, ORG_B, proj_b, source_b1, "Chunk B1 text", 0)
        await _insert_chunk(conn, chunk_b2, ORG_B, proj_b, source_b2, "Chunk B2 text", 0)

    await engine.dispose()
    return {
        "org_a": ORG_A,
        "org_b": ORG_B,
        "proj_a": proj_a,
        "proj_b": proj_b,
        "source_a1": source_a1,
        "source_a2": source_a2,
        "source_b1": source_b1,
        "source_b2": source_b2,
    }


# ============================================================================
# 9.1 Schema + RLS enabled tests
# ============================================================================


async def test_sources_and_chunks_tables_exist_after_migration(
    app_conn: AsyncConnection,
) -> None:
    """sources and chunks tables exist after alembic upgrade head."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' "
                "AND tablename IN ('sources', 'chunks')"
            )
        )
    ).fetchall()
    names = {r[0] for r in rows}
    assert names == {"sources", "chunks"}


async def test_sources_table_schema_matches_domain_entity(
    app_conn: AsyncConnection,
) -> None:
    """sources has ALL columns from design §8 (NO embedding).

    RECONCILIATION: spec §Scenario schema de sources listed a subset.
    Design §8 is authoritative: id, org_id, project_id, name, source_type,
    config, source_url, status, version, created_at, deleted_at + UNIQUE(id,org_id)
    + composite FK (project_id, org_id).
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name='sources'"
            )
        )
    ).fetchall()
    cols = {r[0]: r[1] for r in rows}

    # Required columns per design §8
    assert "id" in cols, "sources missing 'id'"
    assert "org_id" in cols, "sources missing 'org_id'"
    assert "project_id" in cols, "sources missing 'project_id'"
    assert "name" in cols, "sources missing 'name'"
    assert "source_type" in cols, "sources missing 'source_type'"
    assert "config" in cols, "sources missing 'config'"
    assert "source_url" in cols, "sources missing 'source_url'"
    assert "status" in cols, "sources missing 'status'"
    assert "version" in cols, "sources missing 'version'"
    assert "created_at" in cols, "sources missing 'created_at'"
    assert "deleted_at" in cols, "sources missing 'deleted_at'"

    # Type assertions
    assert cols["id"] == "uuid"
    assert cols["org_id"] == "uuid"
    assert cols["project_id"] == "uuid"
    assert cols["name"] == "text"
    assert cols["source_type"] == "text"
    assert cols["config"] == "jsonb"
    assert "timestamp" in cols["created_at"]


async def test_chunks_table_schema_matches_domain_entity(
    app_conn: AsyncConnection,
) -> None:
    """chunks has ALL columns from design §8. NO embedding column in B3.

    RECONCILIATION: spec §Scenario chunks said 'embedding vector(1536) NULL'.
    Design §8 explicitly comments it out for B3 (B4 adds vector(1024)+index).
    DESIGN WINS — NO embedding column here.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name='chunks'"
            )
        )
    ).fetchall()
    cols = {r[0]: r[1] for r in rows}

    # Required columns per design §8
    assert "id" in cols, "chunks missing 'id'"
    assert "org_id" in cols, "chunks missing 'org_id'"
    assert "project_id" in cols, "chunks missing 'project_id'"
    assert "source_id" in cols, "chunks missing 'source_id'"
    assert "text" in cols, "chunks missing 'text'"
    assert "source_type" in cols, "chunks missing 'source_type'"
    assert "source_url" in cols, "chunks missing 'source_url'"
    assert "chunk_index" in cols, "chunks missing 'chunk_index'"
    assert "language" in cols, "chunks missing 'language'"
    assert "version" in cols, "chunks missing 'version'"
    assert "created_at" in cols, "chunks missing 'created_at'"
    assert "deleted_at" in cols, "chunks missing 'deleted_at'"

    # Type assertions
    assert cols["id"] == "uuid"
    assert cols["org_id"] == "uuid"
    assert cols["project_id"] == "uuid"
    assert cols["source_id"] == "uuid"
    assert cols["text"] == "text"
    assert cols["chunk_index"] == "integer"
    assert "timestamp" in cols["created_at"]

    # B4 (migration c4d5e6f7a8b9) adds the embedding column. The suite runs
    # `alembic upgrade head` (now including B4), so the column IS present here.
    # In B3-only state it was absent; B4 added vector(1024) — see test_vector_persistence.
    assert "embedding" in cols, "chunks must have an embedding column after the B4 migration"
    assert cols["embedding"] == "USER-DEFINED", (
        f"embedding must be a pgvector (USER-DEFINED) type, got {cols['embedding']!r}"
    )


async def test_rls_enabled_on_sources_and_chunks(app_conn: AsyncConnection) -> None:
    """rowsecurity = t on sources and chunks (ENABLE ROW LEVEL SECURITY applied)."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename, rowsecurity FROM pg_tables "
                "WHERE tablename IN ('sources', 'chunks')"
            )
        )
    ).fetchall()
    flags = {r[0]: r[1] for r in rows}
    assert flags.get("sources") is True, "RLS not enabled on sources"
    assert flags.get("chunks") is True, "RLS not enabled on chunks"


async def test_sources_rls_policy_uses_b2_pattern(app_conn: AsyncConnection) -> None:
    """tenant_isolation_sources policy exists with NULLIF(...)::uuid expression.

    pg_policies uses 'policyname' (not 'polname') and 'qual' for the USING expression.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT policyname, qual FROM pg_policies "
                "WHERE tablename = 'sources' AND policyname = 'tenant_isolation_sources'"
            )
        )
    ).fetchall()
    assert rows, "tenant_isolation_sources policy not found on sources"
    qual = rows[0][1]
    assert "NULLIF" in qual or "nullif" in qual.lower(), (
        f"Policy does not use NULLIF pattern. qual: {qual!r}"
    )
    assert "current_setting" in qual, f"Policy missing current_setting. qual: {qual!r}"
    assert "app.current_org_id" in qual, f"Policy missing GUC key. qual: {qual!r}"


async def test_chunks_rls_policy_uses_b2_pattern(app_conn: AsyncConnection) -> None:
    """tenant_isolation_chunks policy exists with NULLIF(...)::uuid expression.

    pg_policies uses 'policyname' (not 'polname') and 'qual' for the USING expression.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT policyname, qual FROM pg_policies "
                "WHERE tablename = 'chunks' AND policyname = 'tenant_isolation_chunks'"
            )
        )
    ).fetchall()
    assert rows, "tenant_isolation_chunks policy not found on chunks"
    qual = rows[0][1]
    assert "NULLIF" in qual or "nullif" in qual.lower(), (
        f"Policy does not use NULLIF pattern. qual: {qual!r}"
    )
    assert "current_setting" in qual, f"Policy missing current_setting. qual: {qual!r}"
    assert "app.current_org_id" in qual, f"Policy missing GUC key. qual: {qual!r}"


# ============================================================================
# 9.2 Cross-tenant isolation tests
# ============================================================================


async def test_sources_rls_isolates_orgs(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """GUC=org A → SELECT sources returns only 2 org-A sources (org B invisible)."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM sources"))).scalar_one()
    assert count == 2, f"Expected 2 sources for org A, got {count}"


async def test_chunks_rls_isolates_orgs(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """GUC=org A → SELECT chunks returns only 2 org-A chunks (org B invisible)."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM chunks"))).scalar_one()
    assert count == 2, f"Expected 2 chunks for org A, got {count}"


async def test_sources_without_guc_returns_zero_rows(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """No GUC set → NULLIF(...)::uuid is NULL → 0 rows (fail-safe)."""
    async with app_conn.begin():
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM sources"))).scalar_one()
    assert count == 0, f"Expected 0 sources without GUC, got {count}"


async def test_chunks_without_guc_returns_zero_rows(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """No GUC set → NULLIF(...)::uuid is NULL → 0 rows (fail-safe)."""
    async with app_conn.begin():
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM chunks"))).scalar_one()
    assert count == 0, f"Expected 0 chunks without GUC, got {count}"


async def test_foreign_key_composite_prevents_cross_tenant_chunk(
    app_conn: AsyncConnection,
    seeded: dict[str, str],
) -> None:
    """INSERT chunk with source_id from org-A but org_id from org-B must be rejected.

    The composite FK (source_id, org_id) REFERENCES sources(id, org_id) closes
    cross-tenant integrity (R3 / design §8): if you try to point a chunk of org B
    at a source of org A, the FK constraint rejects it because (source_a1, org_b)
    does not exist in sources.
    """
    source_a1 = seeded["source_a1"]
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 - FK or RLS violation
        async with app_conn.begin():
            await _set_org(app_conn, ORG_B)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO chunks "
                    "(id, org_id, project_id, source_id, text, source_type, chunk_index) "
                    "VALUES (:id, :org, :proj, :src, :text, :stype, :cidx)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": ORG_B,           # org B
                    "proj": seeded["proj_b"],
                    "src": source_a1,       # source belongs to org A → FK violation
                    "text": "cross-tenant attempt",
                    "stype": "manual",
                    "cidx": 99,
                },
            )
    msg = str(excinfo.value).lower()
    assert any(
        token in msg
        for token in (
            "foreign key",
            "violates foreign key",
            "fk",
        )
    ), f"Expected FK violation for cross-tenant chunk insert, got: {msg}"
