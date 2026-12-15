"""Integration test: the create-source name-conflict race is a documented,
ACCEPTED limitation (source-duplicate-detection, rule 7) — NOT a defect this
change resolves.

`find_active_by_name` (design.md D1/D2) is an APPLICATION-level check with no
backing unique constraint or index (rule 7 — no DB migration in this
iteration). Two concurrent creates racing the SAME name can both pass the
check before either commits its INSERT, and both succeed. This test proves
that mechanism DIRECTLY, with two real Postgres connections/transactions
hand-interleaved by statement order (not a synthetic mock, not a description
of the gap in prose) — mirrors the harness style of
tests/integration/test_ingest_delete_race.py, simplified because no row lock
is involved here (there is nothing to lock — that IS the gap).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import CollectionId, OrgId, SourceId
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

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())


async def _seed_tenant(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": _ORG_ID, "n": "Org Race"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": _PROJECT_ID, "org": _ORG_ID, "n": "Project Race"},
            )
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        owner_url = endpoint.owner_url()
        run_alembic_upgrade(owner_url)
        asyncio.run(_seed_tenant(owner_url))
        yield endpoint


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


def _make_source(name: str) -> Source:
    return Source(
        id=SourceId(str(uuid.uuid4())),
        org_id=OrgId(_ORG_ID),
        project_id=CollectionId(_PROJECT_ID),
        name=name,
        source_type=SourceType.MANUAL,
        config={"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        created_at=datetime.now(UTC),
    )


async def test_concurrent_same_name_creates_can_both_succeed(app_engine_url: str) -> None:
    """Two concurrent creates racing the SAME name can both pass the duplicate
    check and both commit (design.md "TOCTOU (aceptado, regla 7)"). No unique
    constraint backs the check — READ COMMITTED cannot see the other
    transaction's uncommitted INSERT, so both SELECTs report "free" before
    either commits.
    """
    name = f"Race Source {uuid.uuid4().hex[:8]}"

    engine_a = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    engine_b = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        conn_a = await engine_a.connect()
        conn_b = await engine_b.connect()
        try:
            txn_a = await conn_a.begin()
            txn_b = await conn_b.begin()
            await conn_a.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )
            await conn_b.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )

            repo_a = SQLASourceRepository(conn_a)
            repo_b = SQLASourceRepository(conn_b)

            # Both transactions check for a conflict BEFORE either commits its
            # INSERT — this hand-interleaving IS the race: neither sees the
            # other's still-uncommitted row.
            conflict_a = await repo_a.find_active_by_name(_PROJECT_ID, name)
            conflict_b = await repo_b.find_active_by_name(_PROJECT_ID, name)
            assert conflict_a is None, "neither transaction has committed yet"
            assert conflict_b is None, "neither transaction has committed yet"

            await repo_a.insert(_make_source(name))
            await repo_b.insert(_make_source(name))

            await txn_a.commit()
            await txn_b.commit()
        finally:
            await conn_a.close()
            await conn_b.close()
    finally:
        await engine_a.dispose()
        await engine_b.dispose()

    # Both rows committed — the accepted TOCTOU window let both pass.
    verify_engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with verify_engine.connect() as verify_conn:
            async with verify_conn.begin():
                await verify_conn.execute(
                    sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
                )
                count = (
                    await verify_conn.execute(
                        sa.text(
                            "SELECT count(*) FROM sources WHERE collection_id = :pid "
                            "AND lower(btrim(name)) = lower(btrim(:name)) "
                            "AND deleted_at IS NULL"
                        ),
                        {"pid": _PROJECT_ID, "name": name},
                    )
                ).scalar_one()
    finally:
        await verify_engine.dispose()

    assert count == 2, (
        "accepted limitation (rule 7): BOTH concurrent creates with the same "
        f"name must succeed and coexist, got count={count}"
    )
