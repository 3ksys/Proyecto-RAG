"""The reconciler sweep, end to end against a real Postgres.

WHY THIS FILE EXISTS
--------------------
`test_reconciler_role_policy.py` proves the DATABASE cannot be abused. This file
proves the SWEEP does the right thing with the access it has: rescues what is
genuinely orphaned, leaves alone what is not, and writes a diagnostic the closed
failure-code set can classify.

The distinction that matters most here is the one the sweep cannot get wrong
without consequences: a source still being worked on must NOT be marked failed.
The badge self-heals if that happens, but a user watching the list would see a
healthy ingestion declared broken.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.application.services.failure_codes import failure_code
from mobeats_kb.infrastructure.workers.reconcile_orphaned_sources import (
    reconcile_orphaned_sources,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_RECON_USER = "mobeats_reconciler"
_RECON_PASSWORD = "mobeats_reconciler_dev"  # noqa: S105 - throwaway test container credential

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())
PROJ_A = str(uuid.uuid4())
PROJ_B = str(uuid.uuid4())


@pytest.fixture(scope="module")
def pg() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())

        async def _enable_login() -> None:
            engine = create_async_engine(endpoint.owner_url(), poolclass=sa.pool.NullPool)
            async with engine.begin() as conn:
                await conn.execute(
                    sa.text(  # noqa: S608 - throwaway container, constants above
                        f"ALTER ROLE {_RECON_USER} LOGIN PASSWORD '{_RECON_PASSWORD}'"
                    )
                )
            await engine.dispose()

        asyncio.run(_enable_login())
        yield endpoint

        # Restaurar NOLOGIN: el rol es de CLUSTER y el contenedor se comparte
        # entre modulos, asi que dejarlo con LOGIN rompe la guarda del modulo de
        # policy segun el orden de coleccion.
        async def _restore() -> None:
            engine = create_async_engine(endpoint.owner_url(), poolclass=sa.pool.NullPool)
            async with engine.begin() as conn:
                await conn.execute(sa.text(f"ALTER ROLE {_RECON_USER} NOLOGIN"))
            await engine.dispose()

        asyncio.run(_restore())


async def _seed(endpoint: PostgresEndpoint, rows: list[tuple[str, str, str, str, str]]) -> None:
    """rows = [(source_id, org_id, project_id, status, age_interval)]"""
    engine = create_async_engine(endpoint.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        for org, proj in ((ORG_A, PROJ_A), (ORG_B, PROJ_B)):
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:i, :n) ON CONFLICT DO NOTHING"),
                {"i": org, "n": f"org-{org[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:i, :o, :n) "
                    "ON CONFLICT DO NOTHING"
                ),
                {"i": proj, "o": org, "n": f"proj-{proj[:8]}"},
            )
        for sid, org, proj, status, age in rows:
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status) "
                    "VALUES (:i, :o, :p, :n, 'manual', :s)"
                ),
                {"i": sid, "o": org, "p": proj, "n": f"src-{sid[:8]}", "s": status},
            )
        # The trigger stamps updated_at = now() on UPDATE, so ageing has to be
        # applied with triggers off or it undoes itself.
        await conn.execute(sa.text("SET LOCAL session_replication_role = replica"))
        for sid, _, _, _, age in rows:
            await conn.execute(
                sa.text(f"UPDATE sources SET updated_at = now() - INTERVAL '{age}' WHERE id = :i"),
                {"i": sid},
            )
    await engine.dispose()


async def _read(endpoint: PostgresEndpoint, sid: str) -> tuple[str, str | None]:
    engine = create_async_engine(endpoint.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        row = (
            await conn.execute(
                sa.text("SELECT status, config->>'error' AS err FROM sources WHERE id = :i"),
                {"i": sid},
            )
        ).one()
    await engine.dispose()
    return row[0], row[1]


def _configure(monkeypatch: pytest.MonkeyPatch, endpoint: PostgresEndpoint, stale: str) -> None:
    from mobeats_kb.api import settings as settings_mod

    monkeypatch.setenv("RECONCILER_DATABASE_URL", endpoint.async_url(_RECON_USER, _RECON_PASSWORD))
    monkeypatch.setenv("RECONCILE_STALE_AFTER_SECONDS", stale)
    settings_mod.get_settings.cache_clear()


async def test_marks_orphans_from_every_org_and_leaves_healthy_rows_alone(
    pg: PostgresEndpoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One sweep: two orgs rescued, three rows deliberately untouched.

    The three survivors are the ones a careless WHERE clause would take:
    a source that is merely RECENT, one already COMPLETED, and one DELETED.
    """
    stale_a, stale_b = str(uuid.uuid4()), str(uuid.uuid4())
    fresh, done, gone = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    await _seed(
        pg,
        [
            (stale_a, ORG_A, PROJ_A, "queued", "5 hours"),
            (stale_b, ORG_B, PROJ_B, "processing", "5 hours"),
            (fresh, ORG_A, PROJ_A, "queued", "1 minute"),
            (done, ORG_A, PROJ_A, "completed", "5 hours"),
            (gone, ORG_A, PROJ_A, "queued", "5 hours"),
        ],
    )
    engine = create_async_engine(pg.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("UPDATE sources SET deleted_at = now() WHERE id = :i"), {"i": gone}
        )
    await engine.dispose()

    _configure(monkeypatch, pg, "7200")
    result = await reconcile_orphaned_sources({})

    assert result["status"] == "ok"
    assert result["reconciled"] == 2, f"expected exactly the two stale rows, got {result}"
    assert result["orgs"] == 2, "the sweep must cross tenants — one org would prove nothing"

    for sid in (stale_a, stale_b):
        status, err = await _read(pg, sid)
        assert status == "failed", f"{sid} was orphaned and must be marked failed"
        assert err is not None and err.startswith("orphaned: ")

    assert (await _read(pg, fresh))[0] == "queued", "a RECENT source is working, not orphaned"
    assert (await _read(pg, done))[0] == "completed", "a terminal source must never be reopened"
    assert (await _read(pg, gone))[0] == "queued", "a deleted source must stay untouched"


async def test_diagnostic_classifies_as_the_orphaned_code(
    pg: PostgresEndpoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The producer half of the closed-set pair.

    A diagnostic the API cannot classify degrades to the generic copy, which is
    exactly the uninformative message this code was added to avoid.
    """
    sid = str(uuid.uuid4())
    await _seed(pg, [(sid, ORG_A, PROJ_A, "processing", "5 hours")])

    _configure(monkeypatch, pg, "7200")
    await reconcile_orphaned_sources({})

    _, err = await _read(pg, sid)
    assert failure_code("failed", err) == "orphaned", f"unclassifiable diagnostic: {err!r}"
    # The operator needs to know HOW stuck it was, not just that it was.
    assert "processing" in (err or ""), "the diagnostic must name the state it was stuck in"


async def test_is_a_noop_when_no_dsn_is_configured(
    pg: PostgresEndpoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unwired environment is the EXPECTED state, not an error.

    The role ships NOLOGIN, so every environment starts without a DSN. Raising
    here would turn a normal state into a recurring cron failure every 15 minutes.
    """
    from mobeats_kb.api import settings as settings_mod

    monkeypatch.setenv("RECONCILER_DATABASE_URL", "")
    settings_mod.get_settings.cache_clear()

    result = await reconcile_orphaned_sources({})

    assert result == {"status": "disabled", "reconciled": 0}


async def test_app_threshold_below_the_policy_floor_still_sees_nothing(
    pg: PostgresEndpoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Defence in depth: the POLICY is the bound, not this setting.

    A misconfiguration that asks for a 1-second threshold must not let the sweep
    reap live work. Postgres refuses to show it anything younger than the floor
    baked into the policy, so the row below (30 minutes old, under the 1 h floor)
    stays untouched even though the application asked for it.
    """
    sid = str(uuid.uuid4())
    await _seed(pg, [(sid, ORG_A, PROJ_A, "queued", "30 minutes")])

    _configure(monkeypatch, pg, "1")
    result = await reconcile_orphaned_sources({})

    assert (await _read(pg, sid))[0] == "queued", (
        "the policy floor must hold even when the application asks for a reckless "
        f"threshold — sweep returned {result}"
    )
