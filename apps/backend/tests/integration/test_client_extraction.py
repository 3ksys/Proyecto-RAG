"""Integration: the client extraction against a real Postgres, as ``mobeats_app``.

Spec: client-catalog-extraction
  §la-entrada-del-extractor-es-acotada (the connection is released before the LLM call;
  the read takes the first live chunks of the current version)
  §la-escritura-respeta-la-valla-de-version-y-borrado
  §backfill-reanudable-sin-reembedding (the selection and the run)
reingestion §la-reingesta-recalcula-la-atribucion-de-clientes
Design: D7, D8, D10, D12.

The backfill tests at the bottom run the real command body (``run_backfill``) over the real
repository: what they prove is the SELECTION (live, completed, not ``done`` at the current
version) and that a finished backfill is a no-op, which is what makes it resumable.

The LLM is the only fake. The repository, the use case, the guard and the SQL are real, so
a closed fence is observed as what it must be: ZERO rows in ``clients``, ``client_aliases``,
``source_clients`` and ``client_extractions`` for the source.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -v \\
        tests/integration/test_client_extraction.py
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from mobeats_kb.application.use_cases.extract_source_clients import (
    EXTRACTOR_VERSION,
    MAX_INPUT_CHUNKS,
    ExtractSourceClientsUseCase,
)
from mobeats_kb.infrastructure.ops.backfill_client_catalog import run_backfill
from mobeats_kb.infrastructure.persistence.postgres.client_catalog_repository import (
    PostgresClientCatalogRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.client_inventory_reader import (
    PostgresClientInventoryReader,
)
from tests.support.client_catalog_doubles import ScriptedLLM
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


@pytest.fixture
async def single_connection_engine(pg_container: PostgresEndpoint) -> AsyncIterator[AsyncEngine]:
    """A pool of exactly ONE connection that refuses to wait: a held connection shows at once."""
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD),
        pool_size=1,
        max_overflow=0,
        pool_timeout=3,
    )
    yield engine
    await engine.dispose()


@dataclass
class Org:
    engine: AsyncEngine
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    collection_id: str = ""

    async def create(self) -> Org:
        self.collection_id = str(uuid.uuid4())
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'extraction org')"),
                {"id": self.id},
            )
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:i, :o, 'Clientes')"),
                {"i": self.collection_id, "o": self.id},
            )
        return self

    async def source(
        self,
        name: str = "Tekiio - Ripio - BRD.pdf",
        *,
        version: int = 1,
        chunks: tuple[str, ...] = ("Contrato con Ripio para la conciliacion bancaria.",),
        status: str = "completed",
        relative_path: str | None = None,
    ) -> str:
        sid = str(uuid.uuid4())
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, "
                    "config, version) VALUES (:i, :o, :c, :n, 'manual', :st, "
                    "CAST('{}' AS jsonb), :v)"
                ),
                {
                    "i": sid,
                    "o": self.id,
                    "c": self.collection_id,
                    "n": name,
                    "st": status,
                    "v": version,
                },
            )
            if relative_path is not None:
                await conn.execute(
                    sa.text(
                        "INSERT INTO drive_file_state (org_id, drive_id, file_id, collection_id, "
                        "source_id, relative_path) VALUES (:o, 'd', :f, :c, :s, :p)"
                    ),
                    {
                        "o": self.id,
                        "f": uuid.uuid4().hex,
                        "c": self.collection_id,
                        "s": sid,
                        "p": relative_path,
                    },
                )
        await self.chunks(sid, version, chunks)
        return sid

    async def chunks(
        self, source_id: str, version: int, texts: tuple[str, ...], *, deleted: bool = False
    ) -> None:
        async with self.engine.begin() as conn:
            for index, text in enumerate(texts):
                await conn.execute(
                    sa.text(
                        "INSERT INTO chunks (id, org_id, collection_id, source_id, text, "
                        "source_type, chunk_index, version, deleted_at) VALUES "
                        "(:i, :o, :c, :s, :t, 'manual', :x, :v, CASE WHEN :d THEN now() END)"
                    ),
                    {
                        "i": str(uuid.uuid4()),
                        "o": self.id,
                        "c": self.collection_id,
                        "s": source_id,
                        "t": text,
                        "x": index,
                        "v": version,
                        "d": deleted,
                    },
                )

    async def soft_delete(self, source_id: str) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text("UPDATE sources SET deleted_at = now() WHERE id = :s"), {"s": source_id}
            )

    async def bump_version(self, source_id: str, new_chunks: tuple[str, ...] = ()) -> int:
        """What a reingestion does: version + 1, old chunks soft-deleted, new ones live."""
        async with self.engine.begin() as conn:
            version = int(
                (
                    await conn.execute(
                        sa.text(
                            "UPDATE sources SET version = version + 1, status = 'completed' "
                            "WHERE id = :s RETURNING version"
                        ),
                        {"s": source_id},
                    )
                ).scalar_one()
            )
            await conn.execute(
                sa.text("UPDATE chunks SET deleted_at = now() WHERE source_id = :s"),
                {"s": source_id},
            )
        if new_chunks:
            await self.chunks(source_id, version, new_chunks)
        return version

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

    async def link(
        self,
        source_id: str,
        client_id: str,
        version: int,
        *,
        extractor_version: str = EXTRACTOR_VERSION,
    ) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "INSERT INTO source_clients (org_id, source_id, client_id, source_version, "
                    "mention, evidence, evidence_location) "
                    "VALUES (:o, :s, :c, :v, 'm', 'e', 'filename')"
                ),
                {"o": self.id, "s": source_id, "c": client_id, "v": version},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO client_extractions (org_id, source_id, source_version, status, "
                    "attempts, extractor_version) VALUES (:o, :s, :v, 'done', 1, :x) "
                    "ON CONFLICT (source_id) DO NOTHING"
                ),
                {"o": self.id, "s": source_id, "v": version, "x": extractor_version},
            )

    async def rows(self, sql: str, **params: Any) -> list[Any]:
        async with self.engine.connect() as conn:
            return list((await conn.execute(sa.text(sql), {"o": self.id, **params})).fetchall())

    async def writes_for(self, source_id: str) -> dict[str, int]:
        """Row counts the extraction could have produced for this org and source."""
        counts: dict[str, int] = {}
        for table, scope in (
            ("clients", "org_id = :o"),
            ("client_aliases", "org_id = :o"),
            ("source_clients", "org_id = :o AND source_id = :s"),
            ("client_extractions", "org_id = :o AND source_id = :s"),
        ):
            counts[table] = len(
                await self.rows(f"SELECT 1 FROM {table} WHERE {scope}", s=source_id)
            )
        return counts


@pytest.fixture
async def org(owner_engine: AsyncEngine) -> Org:
    return await Org(owner_engine).create()


def _ripio_payload(catalog_client_id: str | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {
        "mention": "Ripio",
        "evidence": "Contrato con Ripio para la conciliacion bancaria",
        "location": "content",
        "role": "main_subject",
    }
    if catalog_client_id:
        item["catalog_client_id"] = catalog_client_id
    return {"clients": [item]}


def _use_case(engine: AsyncEngine, llm: ScriptedLLM) -> ExtractSourceClientsUseCase:
    return ExtractSourceClientsUseCase(catalog=PostgresClientCatalogRepository(engine), llm=llm)


_NOTHING = {"clients": 0, "client_aliases": 0, "source_clients": 0, "client_extractions": 0}


# ---------------------------------------------------------------------------
# The read: first live chunks of the CURRENT version, path from the Drive state.
# ---------------------------------------------------------------------------


async def test_read_takes_the_first_live_chunks_of_the_current_version(
    org: Org, app_engine: AsyncEngine
) -> None:
    source = await org.source(
        version=2,
        chunks=tuple(f"v2-chunk-{i}" for i in range(10)),
        relative_path="Clientes/Restringido/Ripio/brd.pdf",
    )
    await org.chunks(source, 1, ("v1-old-0", "v1-old-1"), deleted=True)
    await org.chunks(source, 2, ("v2-late-deleted",), deleted=True)
    repo = PostgresClientCatalogRepository(app_engine)

    read = await repo.read_source_for_extraction(org.id, source, max_chunks=MAX_INPUT_CHUNKS)

    assert read is not None
    assert read.version == 2
    assert read.name == "Tekiio - Ripio - BRD.pdf"
    assert read.relative_path == "Clientes/Restringido/Ripio/brd.pdf"
    assert read.chunk_texts == ("v2-chunk-0", "v2-chunk-1", "v2-chunk-2", "v2-chunk-3")


async def test_read_returns_nothing_for_a_deleted_or_unfinished_source(
    org: Org, app_engine: AsyncEngine
) -> None:
    deleted = await org.source()
    await org.soft_delete(deleted)
    unfinished = await org.source(status="processing")
    live = await org.source()
    repo = PostgresClientCatalogRepository(app_engine)

    assert await repo.read_source_for_extraction(org.id, deleted, max_chunks=4) is None
    assert await repo.read_source_for_extraction(org.id, unfinished, max_chunks=4) is None
    live_read = await repo.read_source_for_extraction(org.id, live, max_chunks=4)
    assert live_read is not None and live_read.relative_path is None


# ---------------------------------------------------------------------------
# The fence.
# ---------------------------------------------------------------------------


async def test_extraction_writes_nothing_when_the_source_is_deleted_mid_flight(
    org: Org, app_engine: AsyncEngine
) -> None:
    source = await org.source()

    async def delete_while_the_llm_works() -> None:
        await org.soft_delete(source)

    llm = ScriptedLLM(_ripio_payload(), before=delete_while_the_llm_works)

    result = await _use_case(app_engine, llm).execute(org_id=org.id, source_id=source)

    assert result.outcome == "skipped"
    assert len(llm.calls) == 1, "the LLM did run: the fence, not the read, is what stopped it"
    assert await org.writes_for(source) == _NOTHING, (
        "a closed fence must leave NO client, alias, link or status behind"
    )


async def test_extraction_writes_nothing_when_the_version_moved(
    org: Org, app_engine: AsyncEngine
) -> None:
    source = await org.source(version=3)

    async def reingest_while_the_llm_works() -> None:
        await org.bump_version(source)

    llm = ScriptedLLM(_ripio_payload(), before=reingest_while_the_llm_works)

    result = await _use_case(app_engine, llm).execute(org_id=org.id, source_id=source)

    assert result.outcome == "skipped"
    assert await org.writes_for(source) == _NOTHING


async def test_a_failure_status_is_fenced_too(org: Org, app_engine: AsyncEngine) -> None:
    from mobeats_kb.ports.llm_port import LLMResponseError

    source = await org.source()

    async def delete_while_the_llm_works() -> None:
        await org.soft_delete(source)

    llm = ScriptedLLM(error=LLMResponseError("no tool_use"), before=delete_while_the_llm_works)

    result = await _use_case(app_engine, llm).execute(org_id=org.id, source_id=source)

    assert result.outcome == "skipped"
    assert await org.writes_for(source) == _NOTHING


async def test_write_fence_waits_for_a_concurrent_delete_and_then_aborts(
    org: Org, app_engine: AsyncEngine
) -> None:
    """The ``FOR SHARE`` lock is what orders the write after an in-flight delete.

    A delete is UNCOMMITTED while the write opens. Without the lock the fence would read the
    still-alive row and write; with it, the write waits, the delete commits, and the fence
    sees the deletion.
    """
    source = await org.source()
    repo = PostgresClientCatalogRepository(app_engine)
    entered: list[bool] = []

    async def write() -> bool:
        async with repo.write_session(org.id, source, expected_version=1) as session:
            entered.append(session is not None)
            return session is not None

    async with org.engine.connect() as deleter:
        await deleter.execute(
            sa.text("UPDATE sources SET deleted_at = now() WHERE id = :s"), {"s": source}
        )
        writer = asyncio.create_task(write())
        await asyncio.sleep(1.0)
        assert not writer.done(), "the write fence must wait on the concurrent delete"
        await deleter.commit()
    assert await asyncio.wait_for(writer, timeout=10) is False
    assert entered == [False]


async def test_a_write_session_that_fails_rolls_back_its_clients_and_aliases(
    org: Org, app_engine: AsyncEngine
) -> None:
    """Atomicity: aliases/clients created inside Tx W die with it."""
    from mobeats_kb.ports.client_catalog_port import AliasRequest

    source = await org.source()
    repo = PostgresClientCatalogRepository(app_engine)

    with pytest.raises(RuntimeError, match="boom"):
        async with repo.write_session(org.id, source, expected_version=1) as session:
            assert session is not None
            await session.resolve_aliases([AliasRequest("Ripio", "ripio", None, "Ripio")])
            raise RuntimeError("boom")

    assert await org.writes_for(source) == _NOTHING


# ---------------------------------------------------------------------------
# The write: replacement, state, attempts.
# ---------------------------------------------------------------------------


async def test_reextraction_replaces_the_source_links(org: Org, app_engine: AsyncEngine) -> None:
    c1 = await org.client("Ripio")
    c2 = await org.client("Lopez Hermanos")
    source = await org.source(version=3)
    await org.link(source, c1, 3)
    await org.link(source, c2, 3)
    new_version = await org.bump_version(
        source, ("Contrato con Ripio para la conciliacion bancaria.",)
    )
    assert new_version == 4
    llm = ScriptedLLM(_ripio_payload())

    result = await _use_case(app_engine, llm).execute(org_id=org.id, source_id=source)

    assert (result.outcome, result.accepted) == ("done", 1)
    links = await org.rows(
        "SELECT client_id::text, source_version FROM source_clients WHERE source_id = :s",
        s=source,
    )
    assert [(row[0], row[1]) for row in links] == [(c1, 4)], "only C1 survives, at version 4"
    state = await org.rows(
        "SELECT source_version, status, attempts, last_error_code "
        "FROM client_extractions WHERE source_id = :s",
        s=source,
    )
    assert [tuple(row) for row in state] == [(4, "done", 1, None)]
    # An existing alias gave the client: no second client was created for "Ripio".
    assert len(await org.rows("SELECT 1 FROM clients WHERE org_id = :o")) == 2


async def test_a_failed_attempt_keeps_the_previous_links_and_counts_attempts(
    org: Org, app_engine: AsyncEngine
) -> None:
    from mobeats_kb.ports.llm_port import LLMResponseError, LLMUnavailableError

    c1 = await org.client("Ripio")
    source = await org.source(version=2)
    await org.link(source, c1, 1)

    first = await _use_case(app_engine, ScriptedLLM(error=LLMUnavailableError("x"))).execute(
        org_id=org.id, source_id=source, job_try=1, max_tries=4
    )
    second = await _use_case(app_engine, ScriptedLLM(error=LLMResponseError("x"))).execute(
        org_id=org.id, source_id=source
    )

    assert (first.outcome, second.outcome) == ("retryable", "failed")
    state = await org.rows(
        "SELECT source_version, status, attempts, last_error_code "
        "FROM client_extractions WHERE source_id = :s",
        s=source,
    )
    assert [tuple(row) for row in state] == [(2, "failed", 2, "llm_response")]
    links = await org.rows(
        "SELECT source_version FROM source_clients WHERE source_id = :s", s=source
    )
    assert [row[0] for row in links] == [1], "the version-1 links stay vigent after a failure"


async def test_two_sources_naming_the_same_new_client_converge_on_one(
    org: Org, app_engine: AsyncEngine
) -> None:
    """D10 end to end: concurrent extractions for different sources, one 'Ripio'."""
    sources = [await org.source() for _ in range(6)]

    await asyncio.gather(
        *(
            _use_case(app_engine, ScriptedLLM(_ripio_payload())).execute(org_id=org.id, source_id=s)
            for s in sources
        )
    )

    assert len(await org.rows("SELECT 1 FROM clients WHERE org_id = :o")) == 1
    assert len(await org.rows("SELECT 1 FROM client_aliases WHERE org_id = :o")) == 1
    assert len(await org.rows("SELECT 1 FROM source_clients WHERE org_id = :o")) == 6


# ---------------------------------------------------------------------------
# The connection is not held across the LLM call.
# ---------------------------------------------------------------------------


async def test_extractor_releases_the_connection_before_the_llm_call(
    org: Org, single_connection_engine: AsyncEngine
) -> None:
    source = await org.source()
    llm_entered = asyncio.Event()
    release_llm = asyncio.Event()

    async def hold_the_llm() -> None:
        llm_entered.set()
        await release_llm.wait()

    llm = ScriptedLLM(_ripio_payload(), before=hold_the_llm)
    task = asyncio.create_task(
        _use_case(single_connection_engine, llm).execute(org_id=org.id, source_id=source)
    )
    try:
        await asyncio.wait_for(llm_entered.wait(), timeout=15)
        # A pool of ONE with pool_timeout=3: if the extractor still held its connection this
        # raises ``TimeoutError`` instead of returning.
        async with single_connection_engine.connect() as conn:
            assert (await conn.execute(sa.text("SELECT 1"))).scalar_one() == 1
    finally:
        release_llm.set()
    result = await asyncio.wait_for(task, timeout=15)
    assert result.outcome == "done"


# ---------------------------------------------------------------------------
# Reingestion: the links follow the version; the inventory stays honest meanwhile.
# ---------------------------------------------------------------------------


async def test_reingestion_replaces_client_links_with_the_new_version(
    org: Org, app_engine: AsyncEngine
) -> None:
    c1 = await org.client("Lopez Hermanos")
    source = await org.source(
        version=1, chunks=("BRD de Lopez Hermanos, limite de credito.",), name="BRD.pdf"
    )
    await org.link(source, c1, 1)
    # The source is overwritten with a document of ANOTHER client, version 2.
    await org.bump_version(source, ("Contrato con Ripio para la conciliacion bancaria.",))
    llm = ScriptedLLM(_ripio_payload())

    await _use_case(app_engine, llm).execute(org_id=org.id, source_id=source)

    links = await org.rows(
        "SELECT c.canonical_name, sc.source_version FROM source_clients sc "
        "JOIN clients c ON c.id = sc.client_id WHERE sc.source_id = :s",
        s=source,
    )
    assert [(row[0], row[1]) for row in links] == [("Ripio", 2)]


async def test_inventory_keeps_previous_links_and_notes_during_reextraction(
    org: Org, app_engine: AsyncEngine
) -> None:
    c1 = await org.client("Ripio")
    source = await org.source(version=1, name="Ripio BRD.pdf")
    await org.link(source, c1, 1)
    # Version 2; its extraction has not run yet.
    await org.bump_version(source, ("Contrato con Ripio para la conciliacion bancaria.",))

    async def read() -> Any:
        async with app_engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org.id}
            )
            return await PostgresClientInventoryReader(conn).read([org.collection_id], None)

    during = await read()
    assert {c.canonical_name: [d.name for d in c.documents] for c in during.clients} == {
        "Ripio": ["Ripio BRD.pdf"]
    }, "the version-1 link must stay vigent until the new extraction writes"
    assert during.catalog_incomplete is True

    llm = ScriptedLLM(_ripio_payload())
    await _use_case(app_engine, llm).execute(org_id=org.id, source_id=source)

    after = await read()
    assert after.catalog_incomplete is False
    assert [c.canonical_name for c in after.clients] == ["Ripio"]


# ---------------------------------------------------------------------------
# Backfill: selection, idempotence, resumability, no re-embedding / re-indexing.
# ---------------------------------------------------------------------------


async def _noop_sleep(seconds: float) -> None:
    return None


async def _backfill(app_engine: AsyncEngine, org: Org, llm: ScriptedLLM, **overrides: Any) -> Any:
    import io

    catalog = PostgresClientCatalogRepository(app_engine)
    params: dict[str, Any] = {
        "catalog": catalog,
        "use_case": ExtractSourceClientsUseCase(catalog=catalog, llm=llm),
        "org_id": org.id,
        "collection_id": None,
        "limit": None,
        "max_rpm": 600,
        "include_failed": False,
        "dry_run": False,
        "out": io.StringIO(),
        "sleep": _noop_sleep,
    }
    return await run_backfill(**(params | overrides))


async def _state(org: Org) -> list[tuple[Any, ...]]:
    rows = await org.rows(
        "SELECT source_id::text, source_version, status, attempts, updated_at "
        "FROM client_extractions WHERE org_id = :o ORDER BY source_id"
    )
    return [tuple(row) for row in rows]


async def test_backfill_is_idempotent_and_resumable(org: Org, app_engine: AsyncEngine) -> None:
    sources = [await org.source() for _ in range(5)]
    llm = ScriptedLLM(_ripio_payload())

    # Interrupted after 3 (``--limit``): the next run resumes with the remaining 2 only.
    first = await _backfill(app_engine, org, llm, limit=3)
    assert (first.selected, first.done) == (3, 3)
    assert len(llm.calls) == 3

    second = await _backfill(app_engine, org, llm)
    assert (second.selected, second.done) == (2, 2), "only what the first run left"
    assert len(llm.calls) == 5

    # Fully done: another run selects nothing, calls nothing and writes nothing.
    before = await _state(org)
    third = await _backfill(app_engine, org, llm)
    assert third.selected == 0 and third.llm_calls == 0
    assert len(llm.calls) == 5, "a finished backfill must not call the LLM again"
    assert await _state(org) == before, "...and must not touch a single extraction row"
    assert len(await org.rows("SELECT 1 FROM source_clients WHERE org_id = :o")) == len(sources)


async def test_backfill_selects_only_live_completed_sources_without_a_done_current_extraction(
    org: Org, app_engine: AsyncEngine
) -> None:
    pending = await org.source()
    deleted = await org.source()
    await org.soft_delete(deleted)
    await org.source(status="processing")  # still ingesting: not selectable
    done_current = await org.source(version=2)
    await org.link(done_current, await org.client("Ripio"), 2)
    done_stale = await org.source(version=1)
    await org.link(done_stale, await org.client("Lopez Hermanos"), 1)
    await org.bump_version(done_stale, ("Contrato con Ripio para la conciliacion bancaria.",))
    failed = await org.source()
    async with org.engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO client_extractions (org_id, source_id, source_version, status, "
                "attempts, extractor_version) VALUES (:o, :s, 1, 'failed', 4, :x)"
            ),
            {"o": org.id, "s": failed, "x": EXTRACTOR_VERSION},
        )
    repo = PostgresClientCatalogRepository(app_engine)

    default = await repo.list_sources_needing_extraction(
        org.id,
        collection_id=None,
        limit=None,
        include_failed=False,
        extractor_version=EXTRACTOR_VERSION,
    )
    with_failed = await repo.list_sources_needing_extraction(
        org.id,
        collection_id=None,
        limit=None,
        include_failed=True,
        extractor_version=EXTRACTOR_VERSION,
    )

    assert set(default) == {pending, done_stale}, (
        "a stale `done` (version moved) is selectable; deleted / processing / done-current are not"
    )
    assert set(with_failed) == {pending, done_stale, failed}
    other_collection = str(uuid.uuid4())
    assert (
        await repo.list_sources_needing_extraction(
            org.id,
            collection_id=other_collection,
            limit=None,
            include_failed=True,
            extractor_version=EXTRACTOR_VERSION,
        )
        == ()
    )
    assert (
        len(
            await repo.list_sources_needing_extraction(
                org.id,
                collection_id=None,
                limit=1,
                include_failed=True,
                extractor_version=EXTRACTOR_VERSION,
            )
        )
        == 1
    )


async def test_backfill_reselects_sources_extracted_by_an_older_extractor_version(
    org: Org, app_engine: AsyncEngine
) -> None:
    """A row from an older extractor (done OR failed) never blocks the current one."""
    old_done = await org.source()
    await org.link(old_done, await org.client("Ripio"), 1, extractor_version="v1")
    current_done = await org.source()
    await org.link(current_done, await org.client("Lopez Hermanos"), 1)
    old_failed = await org.source()
    async with org.engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO client_extractions (org_id, source_id, source_version, status, "
                "attempts, extractor_version) VALUES (:o, :s, 1, 'failed', 4, 'v1')"
            ),
            {"o": org.id, "s": old_failed},
        )
    repo = PostgresClientCatalogRepository(app_engine)
    assert EXTRACTOR_VERSION != "v1"

    selected = await repo.list_sources_needing_extraction(
        org.id,
        collection_id=None,
        limit=None,
        include_failed=False,
        extractor_version=EXTRACTOR_VERSION,
    )

    assert set(selected) == {old_done, old_failed}, (
        "a v1 row (done or failed) must not block a v2 re-extraction; a current done must"
    )


async def test_backfill_never_reembeds_or_reindexes(org: Org, app_engine: AsyncEngine) -> None:
    """The backfill has no embedding or search port; the data it reads is left byte-identical.

    ``xmin`` is the id of the transaction that last wrote a row: if any chunk or source had
    been UPDATEd (what a re-embedding or a re-index bookkeeping would do), it would change.
    """
    sources = [
        await org.source(chunks=("Contrato con Ripio para la conciliacion bancaria.",))
        for _ in range(3)
    ]
    snapshot_sql = (
        "SELECT 'chunk', id::text, xmin::text, text, version::text, "
        "COALESCE(deleted_at::text, '') FROM chunks WHERE org_id = :o "
        "UNION ALL SELECT 'source', id::text, xmin::text, status, version::text, "
        "COALESCE(deleted_at::text, '') FROM sources WHERE org_id = :o ORDER BY 1, 2"
    )
    before = [tuple(row) for row in await org.rows(snapshot_sql)]
    assert len(before) == 2 * len(sources)

    report = await _backfill(app_engine, org, ScriptedLLM(_ripio_payload()))

    assert report.done == len(sources)
    after = [tuple(row) for row in await org.rows(snapshot_sql)]
    assert after == before, "the backfill changed a chunk or a source row"


async def test_backfill_dry_run_against_a_real_database_writes_nothing(
    org: Org, app_engine: AsyncEngine
) -> None:
    await org.source()
    await org.source()
    llm = ScriptedLLM(_ripio_payload())

    report = await _backfill(app_engine, org, llm, dry_run=True)

    assert report.selected == 2 and report.processed == 0
    assert llm.calls == []
    assert await org.rows("SELECT 1 FROM client_extractions WHERE org_id = :o") == []
    assert await org.rows("SELECT 1 FROM clients WHERE org_id = :o") == []


async def test_exhausted_extraction_leaves_the_source_status_untouched(
    org: Org, app_engine: AsyncEngine
) -> None:
    """An LLM that never recovers ends ``failed`` in the catalog and ``completed`` on the source."""
    from mobeats_kb.ports.llm_port import LLMUnavailableError

    source = await org.source()
    llm = ScriptedLLM(error=LLMUnavailableError("throttled"))

    report = await _backfill(app_engine, org, llm)

    assert (report.done, report.failed) == (0, 1)
    assert len(llm.calls) == 4
    state = await org.rows(
        "SELECT status, last_error_code, attempts FROM client_extractions WHERE source_id = :s",
        s=source,
    )
    assert [tuple(row) for row in state] == [("failed", "llm_unavailable", 4)]
    status = await org.rows("SELECT status FROM sources WHERE id = :s", s=source)
    assert status[0][0] == "completed"
