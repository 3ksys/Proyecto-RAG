"""Integration tests: GET /collections/{id}/sources — chunk_count correctness + RLS (Phase 2, T2-01).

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

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.api.routers.sources import _LIST_SOURCES_SQL
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Container constants (mirrors test_chunks_persistence_rls.py)
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

# Module-level org IDs seeded once
ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# The SQL under test — IMPORTED from routers/sources.py (not re-declared here).
#
# web-source-upload-and-delete (MF-09): this file used to declare its OWN copy
# of _LIST_SOURCES_SQL "to match the implementation". A copy silently drifts —
# when the router grew a 5th column (s.id::text), this file's 4-column copy
# would have kept passing while no longer covering the SQL actually shipped,
# including the deleted_at filtering the DELETE endpoint (a later change)
# depends on. Importing the single source of truth makes that impossible.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Container + migration fixtures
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
        sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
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
    status: str = "queued",
    config: dict[str, str] | None = None,
) -> None:
    """Insert a `sources` row. `status`/`config` (sources-debt-paydown, task 3.3)
    let a test seed a `failed` row whose `config` JSONB carries an `error`
    diagnostic alongside a credential-shaped key (mirrors `openproject`'s
    `api_key`, PRD §11.3), to assert the credential never reaches a query
    result that selects only `config->>'error'` (U1).
    """
    config_json = json.dumps(config) if config is not None else "{}"
    if deleted_at is not None:
        await conn.execute(
            sa.text(
                "INSERT INTO sources "
                "(id, org_id, collection_id, name, source_type, deleted_at, status, config) "
                "VALUES (:id, :org, :proj, :name, :stype, :del, :status, CAST(:config AS jsonb))"
            ),
            {
                "id": source_id,
                "org": org_id,
                "proj": project_id,
                "name": name,
                "stype": source_type,
                "del": deleted_at,
                "status": status,
                "config": config_json,
            },
        )
    else:
        await conn.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, config) "
                "VALUES (:id, :org, :proj, :name, :stype, :status, CAST(:config AS jsonb))"
            ),
            {
                "id": source_id,
                "org": org_id,
                "proj": project_id,
                "name": name,
                "stype": source_type,
                "status": status,
                "config": config_json,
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
                "(id, org_id, collection_id, source_id, text, source_type, chunk_index, deleted_at) "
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
                "(id, org_id, collection_id, source_id, text, source_type, chunk_index) "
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

    # The 5th column MUST be the source id, pinned against real Postgres output.
    #
    # WHY THIS ASSERTION EXISTS: every other positional read in this file touches
    # row[0] (name) and row[3] (chunk_count) only, and the endpoint unit test builds
    # its row tuples BY HAND — so it asserts the router's mapping against its own
    # restatement of the assumption, never against the database. Without the check
    # below, `s.id::text` could be `s.org_id::text` or `s.project_id::text` and the
    # entire suite would still pass while GET /collections/{id}/sources returned the
    # wrong identifier — the exact value the DELETE endpoint targets. This is the
    # only place where the shipped SQL and the `id` semantic are proven together.
    by_name = {row[0]: row for row in rows}
    assert by_name["Multi Chunk Source"][4] == seeded["src_a_multi"], (
        "Column index 4 (the 5th column) of _LIST_SOURCES_SQL must be sources.id — "
        "no longer the LAST column since sources-debt-paydown appended "
        "s.config->>'error' after it (task 3.4), but index 4 itself is unaffected. Got "
        f"{by_name['Multi Chunk Source'][4]!r}, expected {seeded['src_a_multi']!r}."
    )


# ---------------------------------------------------------------------------
# sources-debt-paydown, slice B (task 3.3): the appended `config->>'error'`
# expression, real Postgres — index 5, and a seeded credential proven absent
# from the row tuple. A DEDICATED org/project (not the shared `seeded`
# fixture above) so this addition cannot perturb any count-based assertion
# on the pre-existing module-scoped seed data.
# ---------------------------------------------------------------------------


async def test_failed_source_row_carries_error_at_index5_and_hides_config_api_key(
    app_conn: AsyncConnection,
    owner_engine_url: str,
) -> None:
    """A `failed` source row's `config->>'error'` is index 5 — appended AFTER
    the index-4 `id` pin — and a seeded `config.api_key` (mirroring
    `openproject`'s credential, PRD §11.3) never appears anywhere in the row
    tuple, because the SQL selects ONLY the `error` key, never the whole
    `config` blob (design.md U1).
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    failed_source_id = str(uuid.uuid4())
    raw_error = "boom: unclassified worker crash while calling the OpenProject API"
    api_key_value = "sk-should-never-leak"  # noqa: S105 - fixture value, not a real credential

    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        await _insert_org(conn, org_id, "Failure classification test org")
        await _insert_project(conn, project_id, org_id, "Failure classification test project")
        await _insert_source(
            conn,
            failed_source_id,
            org_id,
            project_id,
            "Failed OpenProject Source",
            source_type="openproject",
            status="failed",
            config={"error": raw_error, "api_key": api_key_value},
        )
    await engine.dispose()

    async with app_conn.begin():
        await _set_org(app_conn, org_id)
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": project_id})).fetchall()

    assert len(rows) == 1, f"Expected exactly the one seeded failed source, got {len(rows)}"
    row = rows[0]
    assert row[4] == failed_source_id, (
        f"Index 4 (the id pin) must be unaffected by the appended column, got {row[4]!r}"
    )
    assert row[5] == raw_error, (
        f"Index 5 must be the seeded row's config->>'error' value, got {row[5]!r}"
    )
    # RELI-003 (review correction): `api_key_value not in row` only catches
    # the credential appearing as a TOP-LEVEL tuple element equal to that
    # exact string. If the mutation this test claims to guard against ever
    # landed — selecting the whole `config` JSONB blob instead of
    # `config->>'error'` — row[5] would become a dict (or a JSON string)
    # CONTAINING api_key_value as a substring/nested value, not equal to it,
    # so the old `in` check would still pass GREEN over a real credential
    # leak. Stringify every element and check for the substring instead —
    # this is the check that actually discriminates the mutation.
    assert not any(api_key_value in str(value) for value in row), (
        f"config.api_key MUST NOT appear anywhere in the row tuple (checked "
        f"as a substring of each element's string form), got {row!r}"
    )


# ---------------------------------------------------------------------------
# Product addition (requested during the dev smoke test, not in the original
# R-GS-02 scenario): the appended `config->>'content_type'` expression, real
# Postgres — index 6, after `error` (index 5). A DEDICATED org/project (not
# the shared `seeded` fixture above) so this addition cannot perturb any
# count-based assertion on the pre-existing module-scoped seed data.
#
# This is the layer the mocked unit test (test_list_sources_endpoint.py)
# cannot cover: `s.config->>'content_type'` is a per-row expression on `s`
# that is NOT itself in `GROUP BY s.id, s.name, s.source_type, s.status` —
# real Postgres only allows this because `s.id` (the primary key) IS in that
# list, making every other column of `s` functionally dependent on it. A
# Python mock cannot catch a real "column must appear in the GROUP BY
# clause" error; only a real Postgres execution can.
# ---------------------------------------------------------------------------


async def test_content_type_row_carries_the_manual_configs_mime_at_index6(
    app_conn: AsyncConnection,
    owner_engine_url: str,
) -> None:
    """A `manual` source's `config->>'content_type'` is index 6 — appended
    AFTER the index-5 `error` pin — and a connector-type source with NO
    `content_type` key in its `config` at all reports `None` at that same
    index (PostgresSourceFormatReader's own "absent means unknown" contract,
    read via the SAME JSONB key here).
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    manual_source_id = str(uuid.uuid4())
    connector_source_id = str(uuid.uuid4())

    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        await _insert_org(conn, org_id, "Content-type column test org")
        await _insert_project(conn, project_id, org_id, "Content-type column test project")
        await _insert_source(
            conn,
            manual_source_id,
            org_id,
            project_id,
            "Manual PDF Source",
            source_type="manual",
            status="completed",
            config={"content_type": "application/pdf", "filename": "contrato.pdf"},
        )
        # google_drive (connector) — GoogleDriveConfig carries no content_type
        # field at all (source_config.py), so a real ingested row's config
        # never has that key either.
        await _insert_source(
            conn,
            connector_source_id,
            org_id,
            project_id,
            "Connector Source",
            source_type="google_drive",
            status="completed",
            config={"folder_id": "abc123"},
        )
    await engine.dispose()

    async with app_conn.begin():
        await _set_org(app_conn, org_id)
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": project_id})).fetchall()

    assert len(rows) == 2, f"Expected exactly the 2 seeded sources, got {len(rows)}"
    by_id = {row[4]: row for row in rows}

    manual_row = by_id[manual_source_id]
    assert manual_row[6] == "application/pdf", (
        f"Index 6 must be the manual source's config->>'content_type', got {manual_row[6]!r}"
    )
    assert manual_row[5] is None, (
        f"Index 5 (error) must be unaffected by the appended column, got {manual_row[5]!r}"
    )

    connector_row = by_id[connector_source_id]
    assert connector_row[6] is None, (
        "A connector source with no content_type key MUST report None at index 6, "
        f"got {connector_row[6]!r}"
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


# ---------------------------------------------------------------------------
# drive-shared-drive-sync (task 3.4): the two appended Drive columns, against
# real Postgres. A dedicated org/project again, for the same reason as the
# block above — so no count-based assertion on the module-scoped seed moves.
# ---------------------------------------------------------------------------


async def _insert_drive_file_state(
    conn: AsyncConnection,
    org_id: str,
    project_id: str,
    source_id: str | None,
    file_id: str,
    state: str,
    relative_path: str,
    drive_id: str = "0AShared",
) -> None:
    await conn.execute(
        sa.text(
            "INSERT INTO drive_file_state "
            "(org_id, drive_id, file_id, collection_id, source_id, state, relative_path) "
            "VALUES (:org, :drv, :fid, :proj, :src, :state, :path)"
        ),
        {
            "org": org_id,
            "drv": drive_id,
            "fid": file_id,
            "proj": project_id,
            "src": source_id,
            "state": state,
            "path": relative_path,
        },
    )


async def test_list_sources_reads_the_drive_file_state_at_index7_and_path_at_index8(
    app_conn: AsyncConnection,
    owner_engine_url: str,
) -> None:
    """The lateral join returns the file's INTERNAL state and its COMPLETE path.

    The stored path keeps its first segment here — the trim is a response-
    serializer rule (D19) and this is the query, one layer below it.
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    drive_source_id = str(uuid.uuid4())
    manual_source_id = str(uuid.uuid4())

    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        await _insert_org(conn, org_id, "Drive sync status org")
        await _insert_project(conn, project_id, org_id, "Drive sync status project")
        await _insert_source(
            conn,
            drive_source_id,
            org_id,
            project_id,
            "Acuerdo marco",
            source_type="google_drive",
            status="completed",
        )
        await _insert_source(
            conn, manual_source_id, org_id, project_id, "Subido a mano", status="completed"
        )
        await _insert_drive_file_state(
            conn,
            org_id,
            project_id,
            drive_source_id,
            "file-acuerdo",
            "suspended",
            "Confidencial/Contratos/acuerdo.docx",
        )
    await engine.dispose()

    async with app_conn.begin():
        await _set_org(app_conn, org_id)
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": project_id})).fetchall()

    by_name = {row[0]: row for row in rows}
    assert len(by_name) == 2, f"Expected the two seeded sources, got {list(by_name)}"
    assert by_name["Acuerdo marco"][7] == "suspended"
    assert by_name["Acuerdo marco"][8] == "Confidencial/Contratos/acuerdo.docx"
    # The manual source has no drive_file_state row at all: BOTH columns are
    # NULL, which is what the projection turns into `not_synced` rather than an
    # ambiguous absent key.
    assert by_name["Subido a mano"][7] is None
    assert by_name["Subido a mano"][8] is None


async def test_a_second_drive_file_state_row_does_not_double_the_chunk_count(
    app_conn: AsyncConnection,
    owner_engine_url: str,
) -> None:
    """Nothing makes `drive_file_state.source_id` unique.

    Its index is non-unique and the row's real key is
    `(org_id, drive_id, file_id)`, so two file rows CAN reference one source —
    for instance a file replaced in Drive whose new id was attached to the same
    row. With a plain `LEFT JOIN` that fan-out would multiply the `chunk_count`
    aggregated in the SAME statement: a silent wrong number in a column that
    already shipped, caused by adding a different one. The lateral bounds the
    join to one row, so the aggregate cannot move.
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        await _insert_org(conn, org_id, "Drive fan-out org")
        await _insert_project(conn, project_id, org_id, "Drive fan-out project")
        await _insert_source(
            conn,
            source_id,
            org_id,
            project_id,
            "Acuerdo con dos filas de estado",
            source_type="google_drive",
            status="completed",
        )
        for index in range(2):
            await _insert_chunk(conn, str(uuid.uuid4()), org_id, project_id, source_id, index)
        for file_id in ("file-viejo", "file-nuevo"):
            await _insert_drive_file_state(
                conn, org_id, project_id, source_id, file_id, "ingested", "Confidencial/a.docx"
            )
    await engine.dispose()

    async with app_conn.begin():
        await _set_org(app_conn, org_id)
        rows = (await app_conn.execute(_LIST_SOURCES_SQL, {"pid": project_id})).fetchall()

    assert len(rows) == 1, f"Two state rows must not duplicate the source row, got {len(rows)}"
    assert rows[0][3] == 2, (
        f"chunk_count must stay 2 with two drive_file_state rows attached, got {rows[0][3]}"
    )
