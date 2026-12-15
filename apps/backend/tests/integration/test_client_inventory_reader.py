"""Integration: ``PostgresClientInventoryReader`` against a real Postgres, as ``mobeats_app``.

Spec: client-document-inventory
  §el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno
  §aclaracion-de-catalogo-incompleto-acotada-al-alcance
  §el-filtro-por-cliente-no-es-un-oraculo (the reader half)
Design: D1, D4, D13.

The reader is built on ONE connection with the org GUC already armed, the way
``query_turn`` hands it T1's connection.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -v \\
        tests/integration/test_client_inventory_reader.py
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from mobeats_kb.application.use_cases.extract_source_clients import EXTRACTOR_VERSION
from mobeats_kb.infrastructure.ops.client_attribution_sample import fetch_links
from mobeats_kb.infrastructure.persistence.postgres.client_inventory_reader import (
    PostgresClientInventoryReader,
)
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
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@dataclass
class Org:
    """One org with the rows a test needs; ids are fresh so tests never share state."""

    engine: AsyncEngine
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    async def create(self) -> Org:
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'inventory org')"),
                {"id": self.id},
            )
        return self

    async def collection(self) -> str:
        cid = str(uuid.uuid4())
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:i, :o, :n)"),
                {"i": cid, "o": self.id, "n": f"coll-{cid[:8]}"},
            )
        return cid

    async def client(self, canonical: str, *aliases: str) -> str:
        from mobeats_kb.domain.value_objects.client_name import normalize_client_name

        cid = str(uuid.uuid4())
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO clients (id, org_id, canonical_name) VALUES (:i, :o, :n)"),
                {"i": cid, "o": self.id, "n": canonical},
            )
            for alias in (canonical, *aliases):
                await conn.execute(
                    sa.text(
                        "INSERT INTO client_aliases (org_id, client_id, alias, alias_normalized) "
                        "VALUES (:o, :c, :a, :n) ON CONFLICT DO NOTHING"
                    ),
                    {"o": self.id, "c": cid, "a": alias, "n": normalize_client_name(alias)},
                )
        return cid

    async def source(
        self,
        collection: str,
        name: str,
        *,
        clients: tuple[str, ...] = (),
        mentions: dict[str, str] | None = None,
        extraction: str | None = "done",
        extraction_version: int | None = None,
        extractor_version: str = EXTRACTOR_VERSION,
        version: int = 1,
        deleted: bool = False,
        status: str = "completed",
    ) -> str:
        sid = str(uuid.uuid4())
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, "
                    "config, version, deleted_at) VALUES (:i, :o, :c, :n, 'manual', :st, "
                    "CAST('{}' AS jsonb), :v, CASE WHEN :d THEN now() END)"
                ),
                {
                    "i": sid,
                    "o": self.id,
                    "c": collection,
                    "n": name,
                    "st": status,
                    "v": version,
                    "d": deleted,
                },
            )
            for client in clients:
                # The per-link mention is what THIS source said; it defaults to the client's
                # canonical name, and ``mentions`` overrides it per client.
                await conn.execute(
                    sa.text(
                        "INSERT INTO source_clients (org_id, source_id, client_id, source_version, "
                        "mention, evidence, evidence_location) "
                        "VALUES (:o, :s, :c, :v, COALESCE(:m, (SELECT canonical_name FROM clients "
                        "WHERE id = :c)), 'e', 'filename')"
                    ),
                    {
                        "o": self.id,
                        "s": sid,
                        "c": client,
                        "v": version,
                        "m": (mentions or {}).get(client),
                    },
                )
            if extraction is not None:
                await conn.execute(
                    sa.text(
                        "INSERT INTO client_extractions (org_id, source_id, source_version, "
                        "status, attempts, extractor_version) VALUES (:o, :s, :v, :st, 1, :x)"
                    ),
                    {
                        "o": self.id,
                        "s": sid,
                        "v": extraction_version or version,
                        "st": extraction,
                        "x": extractor_version,
                    },
                )
        return sid


@pytest.fixture
async def org(owner_engine: AsyncEngine) -> Org:
    return await Org(owner_engine).create()


async def _read(
    app_engine: AsyncEngine,
    org_id: str,
    collection_ids: list[str],
    mention: str | None = None,
):  # type: ignore[no-untyped-def]
    """Read the way T1 does: one connection, GUC armed, reader bound to it."""
    async with app_engine.connect() as conn:
        await _arm(conn, org_id)
        reader = PostgresClientInventoryReader(conn)
        return await reader.read(collection_ids, mention)


async def _arm(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


def _names(result) -> dict[str, list[str]]:  # type: ignore[no-untyped-def]
    return {c.canonical_name: sorted(d.name for d in c.documents) for c in result.clients}


async def test_inventory_is_isolated_by_org_rls(
    owner_engine: AsyncEngine, app_engine: AsyncEngine, org: Org
) -> None:
    other = await Org(owner_engine).create()
    coll_1, coll_2 = await org.collection(), await other.collection()
    ripio_1, ripio_2 = await org.client("Ripio"), await other.client("Ripio")
    await org.source(coll_1, "ripio-brd-org1.pdf", clients=(ripio_1,))
    await other.source(coll_2, "ripio-brd-org2.pdf", clients=(ripio_2,))

    # Even handing the READER the other org's collection id, RLS filters it out.
    result = await _read(app_engine, org.id, [coll_1, coll_2])

    assert _names(result) == {"Ripio": ["ripio-brd-org1.pdf"]}
    assert all(d.collection_id == coll_1 for c in result.clients for d in c.documents)


async def test_inventory_excludes_soft_deleted_sources(app_engine: AsyncEngine, org: Org) -> None:
    coll = await org.collection()
    ripio = await org.client("Ripio")
    lopez = await org.client("Lopez Hermanos")
    await org.source(coll, "alive.pdf", clients=(lopez,))
    await org.source(coll, "gone.pdf", clients=(ripio, lopez), deleted=True)

    result = await _read(app_engine, org.id, [coll])

    # the only Ripio document is deleted: Ripio is not listed at all.
    assert _names(result) == {"Lopez Hermanos": ["alive.pdf"]}


async def test_inventory_adds_the_partial_note_for_a_pending_source_in_scope(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll = await org.collection()
    ripio = await org.client("Ripio")
    await org.source(coll, "done.pdf", clients=(ripio,))
    assert (await _read(app_engine, org.id, [coll])).catalog_incomplete is False

    await org.source(coll, "pending-no-row.pdf", extraction=None)
    assert (await _read(app_engine, org.id, [coll])).catalog_incomplete is True


async def test_inventory_treats_a_stale_or_unfinished_extraction_as_pending(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll = await org.collection()
    # extraction of an OLDER version (the source was re-ingested): pending again.
    await org.source(coll, "reingested.pdf", version=2, extraction="done", extraction_version=1)
    assert (await _read(app_engine, org.id, [coll])).catalog_incomplete is True


@pytest.mark.parametrize("state", ["pending", "retryable"])
async def test_inventory_treats_unfinished_states_as_incomplete(
    app_engine: AsyncEngine, org: Org, state: str
) -> None:
    coll = await org.collection()
    await org.source(coll, "x.pdf", extraction=state)
    assert (await _read(app_engine, org.id, [coll])).catalog_incomplete is True


async def test_partial_note_ignores_pending_sources_outside_the_scope(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll_a, coll_b = await org.collection(), await org.collection()
    ripio = await org.client("Ripio")
    await org.source(coll_a, "a.pdf", clients=(ripio,))
    await org.source(coll_b, "b-pending.pdf", extraction=None)

    assert (await _read(app_engine, org.id, [coll_a])).catalog_incomplete is False
    assert (await _read(app_engine, org.id, [coll_a, coll_b])).catalog_incomplete is True


async def test_failed_extraction_does_not_mark_the_catalog_incomplete(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll = await org.collection()
    await org.source(coll, "ok.pdf", extraction="done")
    await org.source(coll, "broken.pdf", extraction="failed")
    # A source that is not completed (still ingesting) is not the catalog's concern.
    await org.source(coll, "queued.pdf", extraction=None, status="queued")

    assert (await _read(app_engine, org.id, [coll])).catalog_incomplete is False


async def test_inventory_filter_matches_only_clients_reachable_in_scope(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll_a, coll_b = await org.collection(), await org.collection()
    lopez = await org.client("Lopez Hermanos")
    agro = await org.client("Lopez Agro")
    acme = await org.client("Acme Corp S.A.")
    await org.source(coll_a, "lopez.pdf", clients=(lopez,))
    await org.source(coll_a, "agro.pdf", clients=(agro,))
    await org.source(coll_b, "acme.pdf", clients=(acme,))

    partial = await _read(app_engine, org.id, [coll_a], "lopez")
    assert _names(partial) == {"Lopez Hermanos": ["lopez.pdf"], "Lopez Agro": ["agro.pdf"]}

    # A client that only exists outside the scope is indistinguishable from no client.
    outside = await _read(app_engine, org.id, [coll_a], "Acme")
    unknown = await _read(app_engine, org.id, [coll_a], "Zeta Inexistente")
    assert outside == unknown
    assert outside.clients == ()


async def test_inventory_lists_a_document_under_every_client_and_keeps_collections(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll_a, coll_b = await org.collection(), await org.collection()
    ripio, lopez = await org.client("Ripio"), await org.client("Lopez Hermanos")
    shared = await org.source(coll_a, "shared.pdf", clients=(ripio, lopez))
    other = await org.source(coll_b, "other.pdf", clients=(ripio,))

    result = await _read(app_engine, org.id, [coll_a, coll_b])

    by_client = {
        c.canonical_name: {d.source_id: d.collection_id for d in c.documents}
        for c in result.clients
    }
    assert by_client == {
        "Ripio": {shared: coll_a, other: coll_b},
        "Lopez Hermanos": {shared: coll_a},
    }


async def test_inventory_with_an_empty_scope_reads_nothing(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll = await org.collection()
    await org.source(coll, "x.pdf", extraction=None)
    result = await _read(app_engine, org.id, [])
    assert result.clients == () and result.catalog_incomplete is False


async def test_mention_never_matches_an_alias_that_only_an_out_of_scope_document_coined(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll_in, coll_out = await org.collection(), await org.collection()
    # One client; the alias "Proyecto Zorro" was recorded by a document the user cannot read.
    alfa = await org.client("Alfa", "Proyecto Zorro")
    await org.source(coll_in, "alfa-visible.pdf", clients=(alfa,), mentions={alfa: "Alfa"})
    await org.source(
        coll_out, "alfa-secret.pdf", clients=(alfa,), mentions={alfa: "Proyecto Zorro"}
    )

    leaked = await _read(app_engine, org.id, [coll_in], "Proyecto Zorro")
    unknown = await _read(app_engine, org.id, [coll_in], "Zeta Inexistente")

    assert leaked == unknown
    assert leaked.clients == ()


async def test_mention_matches_an_alias_recorded_by_an_in_scope_document(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll_in, coll_out = await org.collection(), await org.collection()
    alfa = await org.client("Alfa", "Proyecto Zorro")
    await org.source(coll_in, "alfa-zorro.pdf", clients=(alfa,), mentions={alfa: "Proyecto Zorro"})
    await org.source(coll_out, "alfa-secret.pdf", clients=(alfa,), mentions={alfa: "Alfa"})

    # Control: the same mention DOES match once an in-scope document recorded it, and only
    # the in-scope documents are listed.
    matched = await _read(app_engine, org.id, [coll_in], "Proyecto Zorro")
    assert _names(matched) == {"Alfa": ["alfa-zorro.pdf"]}


async def test_mention_ignores_the_alias_table_of_a_soft_deleted_source(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll = await org.collection()
    alfa = await org.client("Alfa", "Proyecto Zorro")
    await org.source(coll, "alive.pdf", clients=(alfa,), mentions={alfa: "Alfa"})
    await org.source(
        coll, "gone.pdf", clients=(alfa,), mentions={alfa: "Proyecto Zorro"}, deleted=True
    )

    assert (await _read(app_engine, org.id, [coll], "Proyecto Zorro")).clients == ()


# ---------------------------------------------------------------------------
# Only links written by a ``done`` extraction of the CURRENT extractor count (cliente-tema-principal).
# ---------------------------------------------------------------------------

_OLDER_EXTRACTOR = "v1"


async def test_inventory_does_not_list_links_written_by_an_older_extractor(
    app_engine: AsyncEngine, org: Org
) -> None:
    assert _OLDER_EXTRACTOR != EXTRACTOR_VERSION
    coll = await org.collection()
    ripio, acme = await org.client("Ripio"), await org.client("Acme Corp S.A.")
    # v1 attributed every company a status meeting named; the backfill has not reached it yet.
    await org.source(
        coll, "status-meeting.pdf", clients=(ripio, acme), extractor_version=_OLDER_EXTRACTOR
    )
    await org.source(coll, "ripio-brd.pdf", clients=(ripio,))

    result = await _read(app_engine, org.id, [coll])

    assert _names(result) == {"Ripio": ["ripio-brd.pdf"]}
    assert result.catalog_incomplete is True


@pytest.mark.parametrize("state", ["done", "failed"])
async def test_a_source_extracted_by_an_older_extractor_keeps_the_catalog_incomplete(
    app_engine: AsyncEngine, org: Org, state: str
) -> None:
    coll = await org.collection()
    await org.source(coll, "current.pdf", extraction="done")
    assert (await _read(app_engine, org.id, [coll])).catalog_incomplete is False

    await org.source(coll, "old.pdf", extraction=state, extractor_version=_OLDER_EXTRACTOR)
    assert (await _read(app_engine, org.id, [coll])).catalog_incomplete is True


async def test_a_failed_current_extraction_hides_the_links_it_could_not_replace(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll = await org.collection()
    ripio = await org.client("Ripio")
    # Links left by v1; the v2 re-extraction failed (a failure never touches the links).
    await org.source(coll, "status-meeting.pdf", clients=(ripio,), extraction="failed")

    result = await _read(app_engine, org.id, [coll])

    assert result.clients == ()
    assert result.catalog_incomplete is False, "a current-version failure is terminal"


async def test_attribution_sample_population_is_exactly_what_the_inventory_lists(
    app_engine: AsyncEngine, org: Org
) -> None:
    coll = await org.collection()
    ripio, acme = await org.client("Ripio"), await org.client("Acme Corp S.A.")
    await org.source(
        coll, "status-meeting.pdf", clients=(ripio, acme), extractor_version=_OLDER_EXTRACTOR
    )
    await org.source(coll, "acme-report.pdf", clients=(acme,), extraction="failed")
    current = await org.source(coll, "ripio-brd.pdf", clients=(ripio,))

    links = await fetch_links(app_engine, org.id)
    listed = await _read(app_engine, org.id, [coll])

    assert [(r.source_id, r.client_id, r.extractor_version) for r in links] == [
        (current, ripio, EXTRACTOR_VERSION)
    ]
    assert {(r.source_id, r.client_id) for r in links} == {
        (d.source_id, c.client_id) for c in listed.clients for d in c.documents
    }
