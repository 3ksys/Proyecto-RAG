"""Integration: ``PostgresClientCatalogRepository`` against a real Postgres, as ``mobeats_app``.

Spec: client-catalog-extraction §consolidacion-de-alias-determinista-primero,
§la-entrada-del-extractor-es-acotada (the 50-candidate cap).
Design: D8, D10.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -v \\
        tests/integration/test_client_catalog_repository.py
"""

from __future__ import annotations

import asyncio
import uuid
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.client_catalog_repository import (
    PostgresClientCatalogRepository,
)
from mobeats_kb.ports.client_catalog_port import MAX_CANDIDATES, AliasRequest
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user="postgres",
        owner_password="postgres",  # noqa: S106 - throwaway test container credential
        db_name="mobeats_kb",
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture
async def owner_engine(pg_container: PostgresEndpoint) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    yield engine
    await engine.dispose()


@pytest.fixture
async def app_engine(pg_container: PostgresEndpoint) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(pg_container.async_url(_APP_USER, _APP_PASSWORD))
    yield engine
    await engine.dispose()


async def _new_org(owner_engine: AsyncEngine) -> str:
    org = str(uuid.uuid4())
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'catalog repo org')"), {"id": org}
        )
    return org


async def _count(owner_engine: AsyncEngine, sql: str, org: str) -> int:
    async with owner_engine.connect() as conn:
        return int((await conn.execute(sa.text(sql), {"o": org})).scalar_one())


def _request(alias: str, normalized: str, client_id: str | None = None) -> AliasRequest:
    return AliasRequest(
        alias=alias, alias_normalized=normalized, client_id=client_id, canonical_name=alias
    )


async def test_concurrent_new_mentions_converge_on_one_client(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    """Eight writers propose the same new mention: one alias, one client, one answer."""
    org = await _new_org(owner_engine)
    repo = PostgresClientCatalogRepository(app_engine)

    results = await asyncio.gather(
        *(repo.resolve_aliases(org, [_request("Ripio", "ripio")]) for _ in range(8))
    )

    owners = {r["ripio"] for r in results}
    assert len(owners) == 1, f"writers disagreed on the owner of the alias: {owners}"
    assert (
        await _count(owner_engine, "SELECT count(*) FROM client_aliases WHERE org_id = :o", org)
        == 1
    )
    assert await _count(owner_engine, "SELECT count(*) FROM clients WHERE org_id = :o", org) == 1


async def test_a_late_writer_adopts_the_alias_the_other_writer_commits(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    """Deterministic race: the other writer holds the alias UNCOMMITTED, then commits."""
    org = await _new_org(owner_engine)
    winner = str(uuid.uuid4())
    repo = PostgresClientCatalogRepository(app_engine)
    async with app_engine.connect() as holder:
        await holder.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
        )
        await holder.execute(
            sa.text("INSERT INTO clients (id, org_id, canonical_name) VALUES (:c, :o, 'Ripio')"),
            {"c": winner, "o": org},
        )
        await holder.execute(
            sa.text(
                "INSERT INTO client_aliases (org_id, client_id, alias, alias_normalized) "
                "VALUES (:o, :c, 'Ripio', 'ripio')"
            ),
            {"o": org, "c": winner},
        )
        late = asyncio.create_task(repo.resolve_aliases(org, [_request("RIPIO S.A.", "ripio")]))
        await asyncio.sleep(1.0)
        assert not late.done(), "the late writer must be waiting on the uncommitted alias"
        await holder.commit()
    assert (await late)["ripio"] == winner
    assert await _count(owner_engine, "SELECT count(*) FROM clients WHERE org_id = :o", org) == 1


async def test_an_alias_for_an_existing_client_attaches_to_it(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    org = await _new_org(owner_engine)
    repo = PostgresClientCatalogRepository(app_engine)
    first = await repo.resolve_aliases(org, [_request("Lopez Hermanos", "lopez hermanos")])
    client = first["lopez hermanos"]
    second = await repo.resolve_aliases(
        org,
        [_request("Lopez Hnos", "lopez hermanos"), _request("Lopez Agro", "lopez agro", client)],
    )
    assert second == {"lopez hermanos": client, "lopez agro": client}
    assert await repo.find_alias_owners(org, ["lopez agro", "nope"]) == {"lopez agro": client}
    assert await _count(owner_engine, "SELECT count(*) FROM clients WHERE org_id = :o", org) == 1


async def test_client_catalog_candidates_are_bounded_to_present_aliases(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    """60 clients present in the input, 140 absent: exactly 50 come back, all present."""
    org = await _new_org(owner_engine)
    repo = PostgresClientCatalogRepository(app_engine)
    present = [f"present{i:03d}" for i in range(60)]
    absent = [f"absent{i:03d}" for i in range(140)]
    await repo.resolve_aliases(org, [_request(n, n) for n in (*present, *absent)])

    text = "doc " + " ".join(present) + " fin"
    candidates = await repo.list_candidates(org, text)

    assert len(candidates) == MAX_CANDIDATES
    for candidate in candidates:
        assert set(candidate.aliases_normalized) & set(present)
        assert not set(candidate.aliases_normalized) & set(absent)
    # whole tokens, not substrings: "present0" is a substring of "present000" but no token.
    assert await repo.list_candidates(org, "present0 present") == ()
    # ...and a multi-token alias is matched contiguously.
    await repo.resolve_aliases(org, [_request("Lopez Hermanos", "lopez hermanos")])
    assert len(await repo.list_candidates(org, "brd lopez hermanos x")) == 1
    assert await repo.list_candidates(org, "lopez de hermanos") == ()


async def test_client_catalog_reads_are_isolated_by_org(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    org_a, org_b = await _new_org(owner_engine), await _new_org(owner_engine)
    repo = PostgresClientCatalogRepository(app_engine)
    await repo.resolve_aliases(org_a, [_request("Ripio", "ripio")])
    assert await repo.list_candidates(org_b, "ripio") == ()
    assert await repo.find_alias_owners(org_b, ["ripio"]) == {}
    # The same alias in another org is a different client, not a conflict.
    other = await repo.resolve_aliases(org_b, [_request("Ripio", "ripio")])
    assert other["ripio"] != (await repo.find_alias_owners(org_a, ["ripio"]))["ripio"]
