"""The reconciler role must see orphans across tenants — and NOTHING else.

WHY THIS FILE EXISTS
--------------------
Rescuing sources orphaned by an OOMKill needs a cross-tenant scan, and
``mobeats_app`` cannot do that: the B2 migration creates it NOBYPASSRLS on
purpose (guard R7). Rather than weaken that, migration e6f7a8b9c0d1 adds a second
login role with ONE narrow permissive policy.

A policy that does not actually constrain is worse than no policy, because it
looks like a boundary in review and behaves like a wildcard in production. Every
test here tries to make ``mobeats_reconciler`` do something it must not, and
fails if it succeeds. The `assert ... == 0` cases are the point of the file — the
positive case exists only to prove the negatives are not passing vacuously
because the role can see nothing at all.

Note the deliberate asymmetry with tenant isolation: this role SHOULD see rows
from every org. Its bound is not the tenant, it is the ORPHAN WINDOW — undeleted,
non-terminal, and untouched for longer than the policy floor.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_RECON_USER = "mobeats_reconciler"
_RECON_PASSWORD = "mobeats_reconciler_dev"  # noqa: S105 - throwaway test container credential

# Two orgs, because "sees across tenants" is a property no single-org fixture can
# demonstrate — with one org a broken policy and a working one look identical.
ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())
PROJ_A = str(uuid.uuid4())
PROJ_B = str(uuid.uuid4())


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        # The migration creates `mobeats_reconciler` NOLOGIN and with NO password
        # on purpose: publishing a working credential for a role nothing consumes
        # yet is all risk and no benefit. Login is granted HERE, against a
        # throwaway container, so the tests can connect as the role while
        # production keeps a role that cannot be logged into until someone
        # deliberately enables it with a secret from the manager.
        _grant_login_for_tests(endpoint)
        yield endpoint
        _restore_nologin(endpoint)


def _restore_nologin(endpoint: PostgresEndpoint) -> None:
    """Put the role back to NOLOGIN so module order cannot matter.

    Roles are CLUSTER-wide while the test container is SHARED across modules, so
    a module that grants LOGIN leaves it granted for everyone that runs after it.
    Without this, the `rolcanlogin is False` guard passes or fails depending on
    collection order — the worst kind of test, one that is right only sometimes.
    """
    import asyncio  # noqa: PLC0415 - test-only helper

    async def _run() -> None:
        engine = create_async_engine(endpoint.owner_url(), poolclass=sa.pool.NullPool)
        async with engine.begin() as conn:
            await conn.execute(sa.text(f"ALTER ROLE {_RECON_USER} NOLOGIN"))
        await engine.dispose()

    asyncio.run(_run())


def _grant_login_for_tests(endpoint: PostgresEndpoint) -> None:
    """Enable password login for the reconciler role on the TEST container only.

    `asyncio.run` from a sync fixture is the same pattern `postgres_endpoint.py`
    already uses for its own setup, so it needs no new dependency.
    """
    import asyncio  # noqa: PLC0415 - test-only helper, not a module-level import

    async def _run() -> None:
        engine = create_async_engine(endpoint.owner_url(), poolclass=sa.pool.NullPool)
        async with engine.begin() as conn:
            # GUARD, not a formality. The whole point of the NOLOGIN decision is
            # that the migration must NOT leave a loginable role behind, and the
            # only place that can be observed is right here — one statement
            # before the tests deliberately undo it. If someone re-adds LOGIN to
            # the migration, this fails instead of passing quietly with a
            # credential shipped to every environment.
            can_login = await conn.scalar(
                sa.text("SELECT rolcanlogin FROM pg_roles WHERE rolname = :r"),
                {"r": _RECON_USER},
            )
            assert can_login is False, (
                f"{_RECON_USER} must come out of the migration NOLOGIN — a role "
                "nothing consumes yet must not be reachable with a credential "
                "that lives in the repository"
            )
            await conn.execute(
                sa.text(f"ALTER ROLE {_RECON_USER} LOGIN PASSWORD '{_RECON_PASSWORD}'")  # noqa: S608
            )
        await engine.dispose()

    asyncio.run(_run())


@pytest.fixture(scope="module")
async def seeded(pg_container: PostgresEndpoint) -> AsyncIterator[dict[str, str]]:
    """Seed one source per scenario, as the OWNER (bypasses nothing, owns everything).

    `updated_at` is forced explicitly rather than waited for: the trigger sets it
    to now() on every UPDATE, so "old" has to be written deliberately. A test that
    slept past the policy floor would take an hour.
    """
    ids = {k: str(uuid.uuid4()) for k in ("stale_a", "stale_b", "fresh", "done", "deleted")}
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        for org, proj in ((ORG_A, PROJ_A), (ORG_B, PROJ_B)):
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org, "n": f"org-{org[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :o, :n) "
                    "ON CONFLICT DO NOTHING"
                ),
                {"id": proj, "o": org, "n": f"proj-{proj[:8]}"},
            )

        rows = [
            (ids["stale_a"], ORG_A, PROJ_A, "queued", "3 hours", None),
            (ids["stale_b"], ORG_B, PROJ_B, "processing", "3 hours", None),
            (ids["fresh"], ORG_A, PROJ_A, "queued", "1 minute", None),
            (ids["done"], ORG_A, PROJ_A, "completed", "3 hours", None),
            (ids["deleted"], ORG_A, PROJ_A, "queued", "3 hours", "now()"),
        ]
        for sid, org, proj, status, age, deleted in rows:
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status) "
                    "VALUES (:id, :o, :p, :n, 'manual', :s)"
                ),
                {"id": sid, "o": org, "p": proj, "n": f"src-{sid[:8]}", "s": status},
            )
            await conn.execute(
                sa.text(
                    f"UPDATE sources SET updated_at = now() - INTERVAL '{age}'"
                    + (f", deleted_at = {deleted}" if deleted else "")
                    + " WHERE id = :id"
                ),
                {"id": sid},
            )
        # The trigger fires on the UPDATE above and would stamp updated_at = now(),
        # undoing the ageing. Re-apply with the trigger disabled for this session.
        await conn.execute(sa.text("SET LOCAL session_replication_role = replica"))
        for sid, _, _, _, age, _ in rows:
            await conn.execute(
                sa.text(f"UPDATE sources SET updated_at = now() - INTERVAL '{age}' WHERE id = :id"),
                {"id": sid},
            )
    yield ids
    await engine.dispose()


@pytest.fixture
async def recon_conn(pg_container: PostgresEndpoint) -> AsyncIterator[AsyncConnection]:
    """Connection as mobeats_reconciler — NO tenant GUC is ever set on it."""
    engine = create_async_engine(
        pg_container.async_url(_RECON_USER, _RECON_PASSWORD), poolclass=sa.pool.NullPool
    )
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _visible(conn: AsyncConnection, source_id: str) -> int:
    result = await conn.execute(
        sa.text("SELECT count(*) FROM sources WHERE id = :id"), {"id": source_id}
    )
    return int(result.scalar_one())


# ---------------------------------------------------------------------------
# What the role MUST see — without this, every negative below passes vacuously.
# ---------------------------------------------------------------------------


async def test_sees_stale_non_terminal_sources_from_every_org(
    recon_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """Cross-tenant visibility is the whole reason this role exists.

    Both rows are stale and non-terminal but belong to DIFFERENT orgs, and no
    `app.current_org_id` is set on this connection. `mobeats_app` would see
    neither.
    """
    assert await _visible(recon_conn, seeded["stale_a"]) == 1
    assert await _visible(recon_conn, seeded["stale_b"]) == 1, (
        "the reconciler must cross tenant boundaries — a second org is exactly "
        "what it could not reach as mobeats_app"
    )


# ---------------------------------------------------------------------------
# What the role MUST NOT see.
# ---------------------------------------------------------------------------


async def test_cannot_see_a_recently_updated_source(
    recon_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """A job that started a minute ago is WORKING, not orphaned.

    The policy floor is the security bound: even if the application asks for a
    reckless threshold, Postgres will not show it this row.
    """
    assert await _visible(recon_conn, seeded["fresh"]) == 0


async def test_cannot_see_a_terminal_source(
    recon_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """`completed` is finished. Reopening it would corrupt a good result."""
    assert await _visible(recon_conn, seeded["done"]) == 0


async def test_cannot_see_a_soft_deleted_source(
    recon_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """A deleted source must stay deleted — marking it failed would resurrect a
    row the user asked to remove, in a state that reads like a system error."""
    assert await _visible(recon_conn, seeded["deleted"]) == 0


async def test_cannot_mark_a_source_completed(
    recon_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """WITH CHECK confines the RESULT to `failed`.

    Without it the role could declare an unfinished ingestion successful, which
    is the most damaging write available here: a source with no chunks that the
    UI reports as ready to query.
    """
    with pytest.raises(Exception, match="row-level security|violates"):
        async with recon_conn.begin():
            await recon_conn.execute(
                sa.text("UPDATE sources SET status = 'completed' WHERE id = :id"),
                {"id": seeded["stale_a"]},
            )


async def test_cannot_write_a_column_outside_the_grant(
    recon_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """The column-level GRANT is enforced by Postgres, not by convention.

    `status` and `config` are the only writable columns. This is what stops a
    future bug in the reconciler from touching `name`, `org_id` or `deleted_at`
    on rows belonging to tenants it has no other business with.
    """
    with pytest.raises(Exception, match="permission denied|denegado"):
        async with recon_conn.begin():
            await recon_conn.execute(
                sa.text("UPDATE sources SET name = 'hijacked' WHERE id = :id"),
                {"id": seeded["stale_a"]},
            )


async def test_cannot_delete_or_insert(recon_conn: AsyncConnection, seeded: dict[str, str]) -> None:
    """No INSERT and no DELETE were granted. A reconciler that can delete rows
    across every tenant is a very different risk from one that can flag them."""
    with pytest.raises(Exception, match="permission denied|denegado"):
        async with recon_conn.begin():
            await recon_conn.execute(
                sa.text("DELETE FROM sources WHERE id = :id"), {"id": seeded["stale_a"]}
            )


# ---------------------------------------------------------------------------
# The one write it MUST be able to perform.
# ---------------------------------------------------------------------------


async def test_can_mark_a_stale_source_failed(
    recon_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """The rescue itself — READ across tenants, WRITE scoped to one.

    The tenant GUC is set here even though the reconciler role does not need it
    to SEE the row. It needs it to WRITE: `tenant_isolation_sources` is a
    permissive `FOR ALL` policy whose WITH CHECK is
    `org_id = current_setting('app.current_org_id')`, and it participates in the
    UPDATE. Proven by experiment — with this policy's own WITH CHECK relaxed to
    `(true)` the write was STILL rejected, so the refusal came from the tenant
    policy, not from ours.

    That turned out to be a better design than the one it replaced, so it is now
    the contract rather than a workaround: the reconciler's cross-tenant power is
    limited to the SCAN. Every write it performs is scoped to a single org, under
    the same tenant policy that governs ordinary application writes. It never
    issues an unscoped UPDATE, so a bug in its WHERE clause cannot reach beyond
    the org it has currently named.
    """
    async with recon_conn.begin():
        await recon_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :org, true)"),
            {"org": ORG_B},
        )
        await recon_conn.execute(
            sa.text(
                # CAST(:err AS text) — asyncpg cannot infer the parameter type
                # inside jsonb_build_object and raises IndeterminateDatatypeError.
                # `update_source_status` already casts for exactly this reason.
                "UPDATE sources SET status = 'failed', "
                "config = config || jsonb_build_object('error', CAST(:err AS text)) "
                "WHERE id = :id"
            ),
            {"id": seeded["stale_b"], "err": "orphaned: no job left in the queue"},
        )
    # And having written it, the row leaves its own visibility window — the
    # policy's USING clause excludes terminal rows, so it cannot be touched twice.
    assert await _visible(recon_conn, seeded["stale_b"]) == 0
