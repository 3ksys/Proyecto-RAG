"""Integration tests: PgVectorRetrievalAdapter — cosine similarity + RLS (B5.3 semantic-retrieval).

Spec: semantic-retrieval (all Requirements)
Design: §3 (SQL cosine, RLS by GUC, project_id explicit, embedding IS NOT NULL, deleted_at filter)
Tasks: 2.1 (RED integration tests), 2.2 (GREEN adapter implementation)

Pattern: mirrors test_vector_persistence.py (B4 molde):
  - testcontainers pgvector/pgvector:pg16 (postgres:16 + pgvector binaries)
  - alembic upgrade head (B2 + B3 + B4 migrations — vector(1024) column + HNSW index)
  - connects as mobeats_app (no BYPASSRLS) for RLS tests
  - connects as postgres (owner, BYPASSRLS) for seeding
  - TESTCONTAINERS_RYUK_DISABLED=true (Docker Desktop Windows gotcha)
  - _connect_with_retry (2nd "ready" log gotcha on Windows)

RLS note: the adapter does NOT call set_tenant_guc. The TEST FIXTURE is responsible
for setting the GUC before each semantic_search call, mirroring the router pattern.
Without the GUC, Postgres returns 0 rows (fail-closed by the tenant_isolation_chunks policy).

Runner (Verify phase — do NOT run manually with concurrent containers):
  TESTCONTAINERS_RYUK_DISABLED=true uv run pytest
      apps/backend/tests/integration/test_pgvector_retrieval.py -v -o addopts=""

NOTE: Seed uses direct SQL INSERT (not persist_chunks) to control exact embedding values
for deterministic cosine ordering tests. Embeddings are unit vectors normalized along
specific axes so similarity ordering is predictable.
"""

from __future__ import annotations

import asyncio
import math
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Container / connection config (same constants as B4 molde)
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/

# Module-level org + project IDs (stable across tests in this module)
ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    """Poll until Postgres accepts asyncpg connections (bounded ~30 s).

    GOTCHA Windows: wait_for_logs catches the initdb "ready" line; the server then
    restarts. Polling a real SELECT 1 is the correct guard (B4 pattern).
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


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    """SET LOCAL tenant GUC for the current transaction (mirrors router set_tenant_guc)."""
    await conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"),
        {"o": org_id},
    )


def _unit_vector(dim: int, hot_index: int) -> list[float]:
    """Return a unit vector of dimension dim with 1.0 at hot_index, 0.0 elsewhere.

    Used to construct embeddings with predictable cosine similarity ordering:
    - Two vectors with hot_index=i have cosine distance 0 (similarity 1.0)
    - Two orthogonal vectors (different hot_index) have cosine distance 1 (similarity 0.0)
    - A partial match gives intermediate similarity
    """
    v = [0.0] * dim
    v[hot_index] = 1.0
    return v


def _blend_vector(dim: int, hot_a: int, hot_b: int, alpha: float) -> list[float]:
    """Return a normalized blend of two unit vectors.

    v = alpha * e_hot_a + (1-alpha) * e_hot_b, then normalized.
    Used to create vectors with intermediate cosine similarity to hot_a.
    """
    v = [0.0] * dim
    v[hot_a] = alpha
    v[hot_b] = 1.0 - alpha
    magnitude = math.sqrt(sum(x * x for x in v))
    return [x / magnitude for x in v]


def _format_pgvector(values: list[float]) -> str:
    """Format a list of floats as a pgvector literal '[v1,v2,...,vN]'."""
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


async def _insert_base_data(
    conn: AsyncConnection,
    org_id: str,
    org_name: str,
) -> tuple[str, str, str]:
    """Insert org, project, and source for the given org. Returns (org_id, proj_id, source_id)."""
    proj_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await _set_org(conn, org_id)
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": org_name},
    )
    await conn.execute(
        sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": proj_id, "org": org_id, "n": f"Project of {org_name}"},
    )
    await conn.execute(
        sa.text(
            "INSERT INTO sources (id, org_id, project_id, name, source_type) "
            "VALUES (:id, :org, :proj, :name, 'manual')"
        ),
        {"id": source_id, "org": org_id, "proj": proj_id, "name": f"Source of {org_name}"},
    )
    return org_id, proj_id, source_id


async def _insert_chunk(
    conn: AsyncConnection,
    *,
    chunk_id: str,
    org_id: str,
    project_id: str,
    source_id: str,
    text: str,
    source_url: str,
    chunk_index: int,
    embedding: list[float] | None,
    deleted_at: datetime | None = None,
) -> None:
    """Insert a single chunk row directly via SQL (owner conn bypasses RLS)."""
    embedding_literal = _format_pgvector(embedding) if embedding is not None else None

    await conn.execute(
        sa.text(
            "INSERT INTO chunks "
            "(id, org_id, project_id, source_id, text, source_type, source_url, "
            "chunk_index, language, version, embedding, deleted_at) "
            "VALUES (:id, :org, :proj, :src, :text, 'manual', :url, "
            ":cidx, 'en', 1, CAST(:emb AS vector), :deleted_at)"
        ),
        {
            "id": chunk_id,
            "org": org_id,
            "proj": project_id,
            "src": source_id,
            "text": text,
            "url": source_url,
            "cidx": chunk_index,
            "emb": embedding_literal,
            "deleted_at": deleted_at,
        },
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container() -> Iterator[tuple[str, int]]:
    """Start a real pgvector-enabled Postgres container, run alembic upgrade head.

    Yields (host, port). Same pattern as test_vector_persistence.py (B4 molde):
      - TESTCONTAINERS_RYUK_DISABLED=true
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
        # GOTCHA Windows: wait_for_logs catches the initdb "ready" line; server restarts.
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
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Async connection as postgres (owner, BYPASSRLS), NullPool."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Async connection as mobeats_app (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture(scope="module")
async def seeded(owner_engine_url: str) -> dict[str, Any]:
    """Seed org A + org B with orgs, projects, sources. Module-scoped.

    Returns IDs for use across tests. Seeding done with owner conn (BYPASSRLS).
    """
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    ids: dict[str, Any] = {}

    async with engine.begin() as conn:
        _, proj_a, source_a = await _insert_base_data(conn, ORG_A, "Org A (B5 retrieval tests)")
        ids.update({"org_a": ORG_A, "proj_a": proj_a, "source_a": source_a})

    async with engine.begin() as conn:
        _, proj_b, source_b = await _insert_base_data(conn, ORG_B, "Org B (B5 retrieval tests)")
        ids.update({"org_b": ORG_B, "proj_b": proj_b, "source_b": source_b})

    await engine.dispose()
    return ids


# ---------------------------------------------------------------------------
# Helper: build adapter + set GUC
# ---------------------------------------------------------------------------


def _make_adapter(conn: AsyncConnection) -> Any:
    """Instantiate PgVectorRetrievalAdapter with the given connection."""
    from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
        PgVectorRetrievalAdapter,
    )

    return PgVectorRetrievalAdapter(conn)


# ---------------------------------------------------------------------------
# Requirement: semantic-search-retorna-chunks-ordenados-por-cosine-similarity-desc
# ---------------------------------------------------------------------------


async def test_semantic_search_returns_chunks_ordered_by_cosine_similarity_desc(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """semantic_search returns chunks ordered by cosine similarity DESC (score ∈ [0,1]).

    Spec: §Scenario semantic_search retorna chunks ordenados por cosine similarity desc
    Design §3: ORDER BY embedding <=> CAST(:qvec AS vector) (distance ASC = similarity DESC)

    Strategy: use unit vectors along different axes.
      - query_vector = e_0 (hot at index 0)
      - chunk_A embedding = e_0 (hot at index 0) → similarity 1.0 (identical direction)
      - chunk_B embedding = blend(0.8 * e_0 + 0.2 * e_1, normalized) → similarity ~0.98
      - chunk_C embedding = e_1 (hot at index 1, orthogonal to e_0) → similarity 0.0
    Expected order: chunk_A, chunk_B, chunk_C (similarity desc).
    """
    dim = 1024
    query_vector = _unit_vector(dim, 0)
    emb_a = _unit_vector(dim, 0)  # similarity = 1.0
    emb_b = _blend_vector(dim, 0, 1, 0.8)  # similarity ≈ 0.98 (0.8 component on axis 0)
    emb_c = _unit_vector(dim, 1)  # similarity = 0.0 (orthogonal)

    proj_id = seeded["proj_a"]
    source_id = seeded["source_a"]
    cid_a = str(uuid.uuid4())
    cid_b = str(uuid.uuid4())
    cid_c = str(uuid.uuid4())

    # Seed via owner conn (BYPASSRLS)
    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_a,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Chunk A — closest to query",
            source_url="https://example.com/a.pdf",
            chunk_index=0,
            embedding=emb_a,
        )
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_b,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Chunk B — moderately close",
            source_url="https://example.com/b.pdf",
            chunk_index=1,
            embedding=emb_b,
        )
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_c,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Chunk C — far from query",
            source_url="https://example.com/c.pdf",
            chunk_index=2,
            embedding=emb_c,
        )

    # Query via app conn with GUC set
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(query_vector, proj_id, top_k=3)

    # Only care about our 3 inserted chunks
    our_ids = {cid_a, cid_b, cid_c}
    our_results = [r for r in results if r.chunk_id in our_ids]

    assert len(our_results) == 3, (
        f"Expected 3 chunks, got {len(our_results)}: {[r.chunk_id for r in our_results]}"
    )

    # Score ordering: chunk_A first (similarity = 1.0), chunk_B second, chunk_C last
    id_order = [r.chunk_id for r in our_results]
    assert id_order[0] == cid_a, f"chunk_A (most similar) must be first, got order: {id_order}"
    assert id_order[1] == cid_b, f"chunk_B must be second, got order: {id_order}"
    assert id_order[2] == cid_c, f"chunk_C (least similar) must be last, got order: {id_order}"

    # Score monotonicity
    for i in range(len(our_results) - 1):
        assert our_results[i].score >= our_results[i + 1].score, (
            f"score not monotonically descending at index {i}: "
            f"{our_results[i].score} < {our_results[i + 1].score}"
        )

    # All scores in [0, 1]
    for r in our_results:
        assert 0.0 <= r.score <= 1.0, f"score {r.score} out of [0,1] range for chunk {r.chunk_id}"


async def test_semantic_search_respects_top_k_parameter(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """semantic_search returns at most top_k chunks.

    Spec: §Scenario semantic_search respeta el parametro top_k
    """
    dim = 1024
    query_vector = _unit_vector(dim, 2)
    proj_id = seeded["proj_a"]
    source_id = seeded["source_a"]

    # Insert 5 chunks with varying similarity
    chunk_ids = [str(uuid.uuid4()) for _ in range(5)]

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        for i, cid in enumerate(chunk_ids):
            emb = _blend_vector(dim, 2, 3, max(0.1, 1.0 - i * 0.15))
            await _insert_chunk(
                owner_conn,
                chunk_id=cid,
                org_id=ORG_A,
                project_id=proj_id,
                source_id=source_id,
                text=f"Top-k test chunk {i}",
                source_url=f"https://example.com/topk{i}.pdf",
                chunk_index=100 + i,
                embedding=emb,
            )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(query_vector, proj_id, top_k=2)

    our_results = [r for r in results if r.chunk_id in set(chunk_ids)]
    assert len(our_results) == 2, f"top_k=2 must return at most 2 results, got {len(our_results)}"

    # The 2 returned must be the 2 highest similarity (we check they are in our chunk set)
    assert all(r.chunk_id in set(chunk_ids) for r in our_results)


async def test_semantic_search_returns_all_when_top_k_exceeds_count(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """semantic_search returns all available chunks when top_k > total chunks.

    Spec: §Scenario semantic_search con top_k mayor que el total de chunks retorna todos
    """
    dim = 1024
    # Use a fresh project to isolate this test from other chunks
    proj_id_isolated = str(uuid.uuid4())
    source_id_isolated = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await owner_conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": proj_id_isolated, "org": ORG_A, "n": "Isolated project top-k"},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, project_id, name, source_type) "
                "VALUES (:id, :org, :proj, 'isolated-src', 'manual')"
            ),
            {"id": source_id_isolated, "org": ORG_A, "proj": proj_id_isolated},
        )

    chunk_ids = [str(uuid.uuid4()) for _ in range(3)]

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        for i, cid in enumerate(chunk_ids):
            emb = _unit_vector(dim, i + 10)
            await _insert_chunk(
                owner_conn,
                chunk_id=cid,
                org_id=ORG_A,
                project_id=proj_id_isolated,
                source_id=source_id_isolated,
                text=f"All-chunks test {i}",
                source_url=f"https://example.com/all{i}.pdf",
                chunk_index=i,
                embedding=emb,
            )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(_unit_vector(dim, 10), proj_id_isolated, top_k=10)

    assert len(results) == 3, f"Expected exactly 3 chunks (all available), got {len(results)}"


# ---------------------------------------------------------------------------
# Requirement: rls-aisla-org-a-de-org-b
# ---------------------------------------------------------------------------


async def test_rls_isolates_org_a_from_org_b(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """RLS isolates org-A chunks from org-B queries (GUC seteado a org-A).

    Spec: §Scenario RLS aisla org-A de org-B via GUC
    Design §3 + §8: tenant_isolation_chunks policy filters by org_id via GUC.
    """
    dim = 1024
    query_vector = _unit_vector(dim, 5)

    # Use the same project_id for both orgs to make RLS the only filter
    # (We need chunks with same project_id under different orgs — but FK constraint
    # requires project_id to belong to the correct org. Use different projects.)
    proj_a = seeded["proj_a"]
    proj_b = seeded["proj_b"]
    source_a = seeded["source_a"]
    source_b = seeded["source_b"]

    cid_org_a = str(uuid.uuid4())
    cid_org_b = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_org_a,
            org_id=ORG_A,
            project_id=proj_a,
            source_id=source_a,
            text="Chunk belongs to org-A",
            source_url="https://example.com/rls-a.pdf",
            chunk_index=200,
            embedding=_unit_vector(dim, 5),
        )

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_B)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_org_b,
            org_id=ORG_B,
            project_id=proj_b,
            source_id=source_b,
            text="Chunk belongs to org-B",
            source_url="https://example.com/rls-b.pdf",
            chunk_index=200,
            embedding=_unit_vector(dim, 5),
        )

    # Query as org-A — must see ONLY org-A's chunk
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results_a = await adapter.semantic_search(query_vector, proj_a, top_k=10)

    result_ids = {r.chunk_id for r in results_a}
    assert cid_org_b not in result_ids, (
        f"org-B chunk {cid_org_b} visible to org-A query — RLS isolation broken!"
    )
    assert cid_org_a in result_ids, (
        f"org-A chunk {cid_org_a} NOT visible to org-A query — unexpected RLS failure"
    )


async def test_semantic_search_returns_empty_without_guc(
    app_engine_url: str,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """Without GUC set, semantic_search returns [] (fail-closed by RLS policy).

    Spec: §Scenario sin GUC seteado semantic_search retorna 0 filas (fail-closed)
    Design §3: RLS policy tenant_isolation_chunks — without GUC → 0 rows.
    """
    dim = 1024
    proj_a = seeded["proj_a"]
    source_a = seeded["source_a"]
    cid = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid,
            org_id=ORG_A,
            project_id=proj_a,
            source_id=source_a,
            text="No-GUC test chunk",
            source_url="https://example.com/noguc.pdf",
            chunk_index=300,
            embedding=_unit_vector(dim, 6),
        )

    # Fresh connection — NO GUC set (simulates a connection that bypassed set_tenant_guc)
    engine_no_guc = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine_no_guc.connect() as conn_no_guc:
            async with conn_no_guc.begin():
                # Explicitly do NOT call _set_org — RLS must filter everything
                from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
                    PgVectorRetrievalAdapter,
                )

                adapter = PgVectorRetrievalAdapter(conn_no_guc)
                results = await adapter.semantic_search(_unit_vector(dim, 6), proj_a, top_k=10)

        assert results == [], (
            f"Expected [] without GUC (fail-closed), got {len(results)} results: {results}"
        )
    finally:
        await engine_no_guc.dispose()


# ---------------------------------------------------------------------------
# Requirement: filtra-project-id-explicito
# ---------------------------------------------------------------------------


async def test_semantic_search_filters_by_project_id(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """semantic_search filters by project_id explicitly (not only by RLS org_id).

    Spec: §Scenario filtro project_id excluye chunks de otro project de la misma org
    Design §3: WHERE project_id = :pid (explicit, in addition to RLS by org_id).
    """
    dim = 1024
    query_vector = _unit_vector(dim, 7)
    source_a = seeded["source_a"]

    # Create a second project under ORG_A
    proj_x = seeded["proj_a"]
    proj_y = str(uuid.uuid4())
    source_y = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await owner_conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": proj_y, "org": ORG_A, "n": "Project Y (filter test)"},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, project_id, name, source_type) "
                "VALUES (:id, :org, :proj, 'src-y', 'manual')"
            ),
            {"id": source_y, "org": ORG_A, "proj": proj_y},
        )

    cid_x = str(uuid.uuid4())
    cid_y = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_x,
            org_id=ORG_A,
            project_id=proj_x,
            source_id=source_a,
            text="Chunk in project-X",
            source_url="https://example.com/x.pdf",
            chunk_index=400,
            embedding=_unit_vector(dim, 7),
        )
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_y,
            org_id=ORG_A,
            project_id=proj_y,
            source_id=source_y,
            text="Chunk in project-Y",
            source_url="https://example.com/y.pdf",
            chunk_index=400,
            embedding=_unit_vector(dim, 7),
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(query_vector, proj_x, top_k=10)

    result_ids = {r.chunk_id for r in results}
    assert cid_x in result_ids, "chunk_x (in project-X) must be in results"
    assert cid_y not in result_ids, (
        "chunk_y (in project-Y) must NOT be in project-X results — project_id filter broken!"
    )


async def test_semantic_search_returns_empty_for_project_without_chunks(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """semantic_search returns [] for a project with no chunks.

    Spec: §Scenario project sin chunks retorna lista vacia
    """
    dim = 1024
    # Create a new empty project
    proj_empty = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await owner_conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": proj_empty, "org": ORG_A, "n": "Empty project"},
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(_unit_vector(dim, 0), proj_empty, top_k=10)

    assert results == [], f"Expected [] for empty project, got {results}"


# ---------------------------------------------------------------------------
# Requirement: excluye-chunks-pre-b4-sin-embedding
# ---------------------------------------------------------------------------


async def test_semantic_search_excludes_null_embedding_chunks(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """Chunks with embedding IS NULL are excluded from semantic_search results.

    Spec: §Scenario chunks con embedding NULL no aparecen en el resultado
    Design §3: WHERE embedding IS NOT NULL
    """
    dim = 1024
    proj_id = seeded["proj_a"]
    source_id = seeded["source_a"]

    cid_with_emb = str(uuid.uuid4())
    cid_null_1 = str(uuid.uuid4())
    cid_null_2 = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_with_emb,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Has embedding",
            source_url="https://example.com/emb.pdf",
            chunk_index=500,
            embedding=_unit_vector(dim, 8),
        )
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_null_1,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="No embedding (pre-B4)",
            source_url="https://example.com/null1.pdf",
            chunk_index=501,
            embedding=None,
        )
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_null_2,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Also no embedding",
            source_url="https://example.com/null2.pdf",
            chunk_index=502,
            embedding=None,
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(_unit_vector(dim, 8), proj_id, top_k=10)

    result_ids = {r.chunk_id for r in results}
    assert cid_with_emb in result_ids, "Chunk with embedding must appear in results"
    assert cid_null_1 not in result_ids, "Chunk with NULL embedding must NOT appear in results"
    assert cid_null_2 not in result_ids, "Chunk with NULL embedding must NOT appear in results"


# ---------------------------------------------------------------------------
# Requirement: excluye-chunks-soft-deleted
# ---------------------------------------------------------------------------


async def test_semantic_search_excludes_soft_deleted_chunks(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """Chunks with deleted_at IS NOT NULL are excluded from results.

    Spec: §Scenario chunks con deleted_at no nulo son excluidos del resultado
    Design §3: WHERE deleted_at IS NULL
    """
    dim = 1024
    proj_id = seeded["proj_a"]
    source_id = seeded["source_a"]

    cid_active = str(uuid.uuid4())
    cid_deleted = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_active,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Active chunk",
            source_url="https://example.com/active.pdf",
            chunk_index=600,
            embedding=_unit_vector(dim, 9),
        )
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_deleted,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Deleted chunk",
            source_url="https://example.com/deleted.pdf",
            chunk_index=601,
            embedding=_unit_vector(dim, 9),
            deleted_at=datetime.now(tz=UTC),
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(_unit_vector(dim, 9), proj_id, top_k=10)

    result_ids = {r.chunk_id for r in results}
    assert cid_active in result_ids, "Active chunk must appear in results"
    assert cid_deleted not in result_ids, (
        "Soft-deleted chunk (deleted_at IS NOT NULL) must NOT appear in results"
    )


async def test_semantic_search_returns_empty_when_all_chunks_deleted(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """Returns [] when all chunks in project are soft-deleted.

    Spec: §Scenario query con todos los chunks deleted retorna lista vacia
    """
    dim = 1024
    # Fresh isolated project to avoid interference
    proj_all_deleted = str(uuid.uuid4())
    source_all_deleted = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await owner_conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": proj_all_deleted, "org": ORG_A, "n": "All deleted project"},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, project_id, name, source_type) "
                "VALUES (:id, :org, :proj, 'src-del', 'manual')"
            ),
            {"id": source_all_deleted, "org": ORG_A, "proj": proj_all_deleted},
        )

    cid_del = str(uuid.uuid4())

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid_del,
            org_id=ORG_A,
            project_id=proj_all_deleted,
            source_id=source_all_deleted,
            text="Deleted chunk only",
            source_url="https://example.com/d.pdf",
            chunk_index=0,
            embedding=_unit_vector(dim, 11),
            deleted_at=datetime.now(tz=UTC),
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(_unit_vector(dim, 11), proj_all_deleted, top_k=10)

    assert results == [], (
        f"Expected [] when all chunks are soft-deleted, got {len(results)}: {results}"
    )


# ---------------------------------------------------------------------------
# Requirement: cast-de-query-vector-a-tipo-vector-pgvector
# ---------------------------------------------------------------------------


async def test_semantic_search_casts_query_vector_correctly(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """Query executes without Postgres type error (vector cast works correctly).

    Spec: §Scenario el query vector se castea correctamente a tipo vector pgvector
    Design §3: CAST(:qvec AS vector) with qvec as '[v1,...,vN]' literal.
    """
    dim = 1024
    proj_id = seeded["proj_a"]
    source_id = seeded["source_a"]
    cid = str(uuid.uuid4())
    query_vector = _unit_vector(dim, 12)

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Cast test chunk",
            source_url="https://example.com/cast.pdf",
            chunk_index=700,
            embedding=_unit_vector(dim, 12),
        )

    # This must not raise "invalid input syntax for type vector"
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(query_vector, proj_id, top_k=1)

    our = [r for r in results if r.chunk_id == cid]
    assert len(our) >= 1, "At least 1 result expected after valid vector cast"
    assert 0.0 <= our[0].score <= 1.0, f"score {our[0].score} out of [0,1]"


async def test_retrieved_chunk_includes_source_url_and_chunk_index(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    seeded: dict[str, Any],
) -> None:
    """RetrievedChunk has correct source_url and chunk_index from the row (D-citas — no JOIN).

    Spec: §Scenario RetrievedChunk incluye source_url y chunk_index del chunk recuperado
    Design §3 / D-citas: source_url + chunk_index direct from chunks table, no JOIN to sources.
    """
    dim = 1024
    proj_id = seeded["proj_a"]
    source_id = seeded["source_a"]
    cid = str(uuid.uuid4())
    expected_url = "https://example.com/doc.pdf"
    expected_index = 3

    async with owner_conn.begin():
        await _set_org(owner_conn, ORG_A)
        await _insert_chunk(
            owner_conn,
            chunk_id=cid,
            org_id=ORG_A,
            project_id=proj_id,
            source_id=source_id,
            text="Citations test chunk",
            source_url=expected_url,
            chunk_index=expected_index,
            embedding=_unit_vector(dim, 13),
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        adapter = _make_adapter(app_conn)
        results = await adapter.semantic_search(_unit_vector(dim, 13), proj_id, top_k=1)

    our = [r for r in results if r.chunk_id == cid]
    assert our, f"Chunk {cid} not found in results"
    assert our[0].source_url == expected_url, (
        f"Expected source_url={expected_url!r}, got {our[0].source_url!r}"
    )
    assert our[0].chunk_index == expected_index, (
        f"Expected chunk_index={expected_index}, got {our[0].chunk_index}"
    )
