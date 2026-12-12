"""Integration tests: the delete <-> ingest race (web-source-upload-and-delete, D8).

THE SEV-003 PROOF. No precedent for this harness existed in the repo before
this file — first-of-its-kind work (design.md fence interleaving table).

Four MECHANISM-DISTINCT scenarios, not three: the spec (ingestion-pipeline
delta) collapses rows (b) and its "delete already committed" sibling into one
acceptance scenario because they share an observable outcome, but (c) and (d)
below exercise GENUINELY DIFFERENT code paths — one where the ingest txn wins
the row lock race and the delete blocks, one where the delete wins it and the
ingest txn blocks. Both need REAL cross-connection lock blocking (two actual
Postgres transactions on two independent connections in the same asyncio event
loop), not a mock or a monkeypatched sleep.

Two THIN test-only subclasses inject synchronization points (an asyncio.Event
fired at the exact moment a lock is acquired) around the REAL production
methods (``SQLAChunkRepository.is_source_deleted`` / ``SQLASourceRepository.
soft_delete``) — they call ``super()`` and change nothing about behavior; they
only let the test know precisely when to start the "other side" of the race.
This is a standard technique for deterministic concurrency tests, not a
production code change.

The ingest side runs ``IngestDocumentUseCase.execute()`` directly (D8's
fences live there). The delete side replicates the router's exact DELETE
handler sequence (soft_delete -> soft_delete_active_chunks -> commit ->
search.delete_by_term -> storage.delete_object, D6 ordering) using the SAME
production repository classes, so this test proves the real mechanism, not a
paraphrase of it. Fakes are used only for storage/search (in-memory,
LIST/RECORD state, MF-12) — no MinIO/OpenSearch container needed; only the
row-lock semantics under test require real Postgres.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.application.use_cases.ingest_document import (
    ABORTED_SOURCE_DELETED_STATUS,
    IngestDocumentUseCase,
)
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import DEFAULT_INDEX
from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
    SQLAChunkRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.ports.source_repository_port import DeletedSourceRef
from mobeats_kb.ports.storage_port import StoragePort, StoredObject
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
_RAW_BUCKET = "mobeats-kb-raw"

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


@pytest.fixture
async def two_conns(app_engine_url: str) -> AsyncIterator[tuple[AsyncConnection, AsyncConnection]]:
    """Two INDEPENDENT real connections — genuine cross-connection lock blocking."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as c1, engine.connect() as c2:
        yield c1, c2
    await engine.dispose()


@pytest.fixture
async def assert_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """A THIRD connection for post-hoc state assertions, independent of the race."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


async def _seed_source(conn: AsyncConnection, *, source_id: str, storage_key: str) -> None:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        await conn.execute(
            sa.text(
                "INSERT INTO sources "
                "(id, org_id, collection_id, name, source_type, config, status, storage_key) "
                "VALUES (:id, :org, :proj, 'Race Doc', 'manual', "
                '\'{"type":"manual","content_type":"text/plain"}\'::jsonb, '
                "'queued', :sk)"
            ),
            {"id": source_id, "org": _ORG_ID, "proj": _PROJECT_ID, "sk": storage_key},
        )


async def _fetch_source(conn: AsyncConnection, source_id: str) -> Any:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (
            await conn.execute(
                sa.text("SELECT status, deleted_at FROM sources WHERE id = :id"),
                {"id": source_id},
            )
        ).fetchone()


async def _count_active_chunks(conn: AsyncConnection, source_id: str) -> int:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (
            await conn.execute(
                sa.text("SELECT count(*) FROM chunks WHERE source_id = :id AND deleted_at IS NULL"),
                {"id": source_id},
            )
        ).scalar_one()


async def _count_all_chunks(conn: AsyncConnection, source_id: str) -> int:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (
            await conn.execute(
                sa.text("SELECT count(*) FROM chunks WHERE source_id = :id"), {"id": source_id}
            )
        ).scalar_one()


async def _fetch_version(conn: AsyncConnection, source_id: str) -> int:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (
            await conn.execute(
                sa.text("SELECT version FROM sources WHERE id = :id"), {"id": source_id}
            )
        ).scalar_one()


# ---------------------------------------------------------------------------
# In-memory fakes — LIST/RECORD state (MF-12), no MinIO/OpenSearch needed.
# ---------------------------------------------------------------------------


class _FakeStorage(StoragePort):
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.get_calls: list[tuple[str, str]] = []
        self.put_calls: list[tuple[str, str]] = []
        self.delete_calls: list[tuple[str, str]] = []

    async def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        self.put_calls.append((bucket, key))
        self.objects[(bucket, key)] = data

    async def get_object(self, bucket: str, key: str) -> bytes:
        self.get_calls.append((bucket, key))
        return self.objects[(bucket, key)]

    async def open_object(self, bucket: str, key: str) -> StoredObject:
        raise NotImplementedError("open_object is not used by this test double")

    async def delete_object(self, bucket: str, key: str) -> None:
        self.delete_calls.append((bucket, key))
        self.objects.pop((bucket, key), None)

    def keys_in(self, bucket: str) -> list[str]:
        return [k for (b, k) in self.objects if b == bucket]


class _PausingGetObjectStorage(_FakeStorage):
    """Wraps get_object with an async hook — used ONLY by scenario (b) to pause
    the worker right AFTER it has the raw bytes in hand (Fence A already
    passed) and before Fence B, so the test can commit a delete in that
    window. The hook fires AFTER the real retrieval (not before) — a delete
    that purges the same key mid-flight must not turn this into a storage
    miss for the worker, which already has its own copy of the bytes by then
    (mirrors real S3 timing: the GET response is already in-flight/complete).
    """

    def __init__(self, *, on_get_object: Callable[[], Awaitable[None]]) -> None:
        super().__init__()
        self._on_get_object = on_get_object

    async def get_object(self, bucket: str, key: str) -> bytes:
        result = await super().get_object(bucket, key)
        await self._on_get_object()
        return result


class _FakeSearch(SearchPort):
    """Maintains real doc state so delete_by_term genuinely evicts matching
    docs — assertions below check "0 docs remain", not "a call happened"."""

    def __init__(self) -> None:
        self.docs: dict[str, dict[str, Any]] = {}
        self.index_calls: list[tuple[str, str]] = []
        self.delete_by_term_calls: list[tuple[str, str, Any]] = []

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        self.index_calls.append((index_name, doc_id))
        self.docs[doc_id] = document

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return []

    async def delete(self, index_name: str, doc_id: str) -> None:
        self.docs.pop(doc_id, None)

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        self.delete_by_term_calls.append((index_name, field, value))
        to_delete = [doc_id for doc_id, doc in self.docs.items() if doc.get(field) == value]
        for doc_id in to_delete:
            del self.docs[doc_id]
        return len(to_delete)

    def docs_for_source(self, source_id: str) -> list[dict[str, Any]]:
        return [d for d in self.docs.values() if d.get("source_id") == source_id]


# ---------------------------------------------------------------------------
# Test-only signaling subclasses — call super(), change nothing, just notify.
# ---------------------------------------------------------------------------


class _SignalingChunkRepo(SQLAChunkRepository):
    def __init__(
        self, conn: AsyncConnection, *, on_fence_b_locked: Callable[[], Awaitable[None]]
    ) -> None:
        super().__init__(conn)
        self._on_fence_b_locked = on_fence_b_locked

    async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool:
        result = await super().is_source_deleted(source_id, lock=lock)
        if lock:
            await self._on_fence_b_locked()
        return result


class _SignalingSourceRepo(SQLASourceRepository):
    def __init__(self, conn: AsyncConnection, *, on_locked: Callable[[], Awaitable[None]]) -> None:
        super().__init__(conn)
        self._on_locked = on_locked

    async def soft_delete(self, source_id: str, project_id: str) -> DeletedSourceRef | None:
        result = await super().soft_delete(source_id, project_id)
        await self._on_locked()
        return result


# ---------------------------------------------------------------------------
# Ingest / delete flow helpers — mirror production exactly (worker / router).
# ---------------------------------------------------------------------------


async def _run_ingest(
    conn: AsyncConnection,
    *,
    source_id: str,
    storage_key: str,
    storage: StoragePort,
    search: SearchPort,
    chunk_repo: SQLAChunkRepository | None = None,
) -> str | None:
    """Mirrors infrastructure/workers/ingest.py's txn body exactly."""
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        repo = chunk_repo if chunk_repo is not None else SQLAChunkRepository(conn)
        use_case = IngestDocumentUseCase(
            storage=storage,
            parser_factory=ParserFactory(),
            chunking_service=ChunkingService(),
            chunk_repo=repo,
            raw_bucket=_RAW_BUCKET,
            search_port=search,
        )
        return await use_case.execute(
            org_id=_ORG_ID,
            project_id=_PROJECT_ID,
            source_id=source_id,
            source_type="manual",
            storage_key=storage_key,
            content_type="text/plain",
            filename=storage_key.rsplit("/", 1)[-1],
        )


async def _run_delete(
    conn: AsyncConnection,
    *,
    source_id: str,
    storage: StoragePort,
    search: SearchPort,
    source_repo: SQLASourceRepository | None = None,
) -> DeletedSourceRef | None:
    """Mirrors api/routers/sources.py's delete_source handler exactly (D6 ordering)."""
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        repo = source_repo if source_repo is not None else SQLASourceRepository(conn)
        ref = await repo.soft_delete(source_id, _PROJECT_ID)
        if ref is not None:
            await SQLAChunkRepository(conn).soft_delete_active_chunks(source_id)
    if ref is None:
        return None
    await search.delete_by_term(DEFAULT_INDEX, "source_id", source_id)
    if ref.storage_key is not None:
        await storage.delete_object(_RAW_BUCKET, ref.storage_key)
    return ref


# ---------------------------------------------------------------------------
# (a) delete commits BEFORE Fence A -> abort before get_object, no writes
# ---------------------------------------------------------------------------


async def test_delete_before_fence_a_aborts_before_get_object(
    two_conns: tuple[AsyncConnection, AsyncConnection],
    assert_conn: AsyncConnection,
) -> None:
    ingest_conn, delete_conn = two_conns
    source_id = str(uuid.uuid4())
    storage_key = f"{_ORG_ID}/{source_id}/note.txt"
    storage = _FakeStorage()
    storage.objects[(_RAW_BUCKET, storage_key)] = b"hello world"
    search = _FakeSearch()

    await _seed_source(delete_conn, source_id=source_id, storage_key=storage_key)

    # Delete FULLY completes (commit + both purges) before the worker starts.
    ref = await _run_delete(delete_conn, source_id=source_id, storage=storage, search=search)
    assert ref is not None

    result = await _run_ingest(
        ingest_conn, source_id=source_id, storage_key=storage_key, storage=storage, search=search
    )

    assert result == ABORTED_SOURCE_DELETED_STATUS
    assert storage.get_calls == [], "Fence A must abort BEFORE get_object is ever called"
    assert storage.put_calls == []
    assert search.index_calls == []
    assert await _count_all_chunks(assert_conn, source_id) == 0

    row = await _fetch_source(assert_conn, source_id)
    assert row is not None
    assert row._mapping["status"] == "queued", "no status write must happen on a Fence A abort"


# ---------------------------------------------------------------------------
# (b) delete commits AFTER Fence A but BEFORE Fence B (no lock contention)
# -> Fence B's re-read sees deleted_at, aborts before persist_chunks
# ---------------------------------------------------------------------------


async def test_delete_between_fence_a_and_fence_b_aborts_before_persist(
    two_conns: tuple[AsyncConnection, AsyncConnection],
    assert_conn: AsyncConnection,
) -> None:
    ingest_conn, delete_conn = two_conns
    source_id = str(uuid.uuid4())
    storage_key = f"{_ORG_ID}/{source_id}/note.txt"
    search = _FakeSearch()

    fence_a_passed = asyncio.Event()
    proceed = asyncio.Event()

    async def _on_get_object() -> None:
        fence_a_passed.set()
        await proceed.wait()

    storage = _PausingGetObjectStorage(on_get_object=_on_get_object)
    storage.objects[(_RAW_BUCKET, storage_key)] = b"hello world"

    await _seed_source(delete_conn, source_id=source_id, storage_key=storage_key)

    ingest_task = asyncio.create_task(
        _run_ingest(
            ingest_conn,
            source_id=source_id,
            storage_key=storage_key,
            storage=storage,
            search=search,
        )
    )
    try:
        await asyncio.wait_for(fence_a_passed.wait(), timeout=5)

        # Delete commits FULLY now, strictly between Fence A and Fence B.
        ref = await _run_delete(delete_conn, source_id=source_id, storage=storage, search=search)
        assert ref is not None

        proceed.set()
        result = await asyncio.wait_for(ingest_task, timeout=5)
    finally:
        proceed.set()
        if not ingest_task.done():
            await ingest_task

    assert result == ABORTED_SOURCE_DELETED_STATUS
    assert storage.put_calls == [], "D9 guard: canonical_key == storage_key, no raw write expected"
    assert search.index_calls == [], "Fence B must abort BEFORE any OpenSearch indexing"
    assert await _count_all_chunks(assert_conn, source_id) == 0, "no chunks may be persisted"

    row = await _fetch_source(assert_conn, source_id)
    assert row is not None
    assert row._mapping["status"] == "queued", "no status write must happen on a Fence B abort"
    assert row._mapping["deleted_at"] is not None


# ---------------------------------------------------------------------------
# (e) RE-INGESTION racing an IN-FLIGHT delete -> Fence B must abort with ZERO
# writes, including the re-ingestion branch's two writes.
#
# WHY THIS SCENARIO EXISTS (regression test for the Fence B placement):
# design.md placed Fence B "immediately before persist_chunks", i.e. AFTER the
# re-ingestion branch (soft_delete_active_chunks + bump_source_version). That
# ordering is safe for INITIAL ingestion — scenarios (a)-(d) all use fresh
# sources, so the branch never fires — but it leaks for a RE-INGESTION.
#
# The leak needs the delete to be IN FLIGHT and UNCOMMITTED at the moment the
# worker evaluates the branch. With the delete already committed, the branch is
# a no-op (the delete soft-deleted the chunks in the same txn, so
# has_active_chunks() is False). But while the delete holds its row lock
# uncommitted, READ COMMITTED still shows the worker the OLD state: chunks
# active -> the branch fires -> soft_delete_active_chunks + bump_source_version
# execute -> only THEN does Fence B block on the lock, see deleted_at, and abort
# by returning early WITHOUT raising -> the caller's session.begin() commits
# those two writes anyway.
#
# `version` is the discriminator: it is the one effect the delete does not also
# produce, so an unchanged version proves the branch never ran. With Fence B
# below the branch this assertion fails (version becomes 2); with Fence B above
# it, it holds.
# ---------------------------------------------------------------------------


async def test_reingestion_racing_inflight_delete_does_not_bump_version(
    two_conns: tuple[AsyncConnection, AsyncConnection],
    assert_conn: AsyncConnection,
) -> None:
    ingest_conn, delete_conn = two_conns
    source_id = str(uuid.uuid4())
    storage_key = f"{_ORG_ID}/{source_id}/note.txt"
    storage = _FakeStorage()
    storage.objects[(_RAW_BUCKET, storage_key)] = b"hello world, this is real content"
    search = _FakeSearch()

    await _seed_source(delete_conn, source_id=source_id, storage_key=storage_key)

    # Ingest #1 — a NORMAL successful run, through the production path, so the
    # source genuinely has active chunks and the next run is a RE-INGESTION.
    first = await _run_ingest(
        ingest_conn, source_id=source_id, storage_key=storage_key, storage=storage, search=search
    )
    assert first is None, "the first ingest must complete normally"
    chunks_after_first = await _count_all_chunks(assert_conn, source_id)
    assert chunks_after_first > 0, "setup: ingest #1 must persist chunks"
    assert await _count_active_chunks(assert_conn, source_id) > 0
    version_after_first = await _fetch_version(assert_conn, source_id)

    # The delete acquires the row lock and HOLDS it uncommitted, so the worker
    # below still sees the pre-delete state when it evaluates the branch.
    delete_locked = asyncio.Event()
    proceed_delete = asyncio.Event()

    async def _on_locked() -> None:
        delete_locked.set()
        await proceed_delete.wait()

    signaling_source_repo = _SignalingSourceRepo(delete_conn, on_locked=_on_locked)

    delete_task = asyncio.create_task(
        _run_delete(
            delete_conn,
            source_id=source_id,
            storage=storage,
            search=search,
            source_repo=signaling_source_repo,
        )
    )
    try:
        await asyncio.wait_for(delete_locked.wait(), timeout=5)

        ingest_task = asyncio.create_task(
            _run_ingest(
                ingest_conn,
                source_id=source_id,
                storage_key=storage_key,
                storage=storage,
                search=search,
            )
        )
        try:
            # Fence B must genuinely BLOCK on the delete's uncommitted row lock.
            await asyncio.wait_for(asyncio.shield(ingest_task), timeout=0.5)
        except TimeoutError:
            pass
        else:
            pytest.fail(
                "the re-ingestion completed WITHOUT waiting for the delete txn's "
                "row lock — Fence B is not taking the lock before the re-ingestion branch"
            )

        proceed_delete.set()
        delete_ref = await asyncio.wait_for(delete_task, timeout=5)
        ingest_result = await asyncio.wait_for(ingest_task, timeout=5)
    finally:
        proceed_delete.set()
        for t in (delete_task, ingest_task):
            if not t.done():
                t.cancel()

    assert delete_ref is not None
    assert ingest_result == ABORTED_SOURCE_DELETED_STATUS

    # THE REGRESSION ASSERTION: the re-ingestion branch must never have run.
    assert await _fetch_version(assert_conn, source_id) == version_after_first, (
        "bump_source_version ran despite the abort — Fence B is BELOW the "
        "re-ingestion branch, so its two writes commit even when the fence trips"
    )

    # And no new chunk tanda may exist: only ingest #1's rows, all soft-deleted
    # by the delete itself.
    assert await _count_all_chunks(assert_conn, source_id) == chunks_after_first, (
        "the aborted re-ingestion must not persist a new chunk tanda"
    )
    assert await _count_active_chunks(assert_conn, source_id) == 0
    assert search.docs_for_source(source_id) == []
    assert storage.keys_in(_RAW_BUCKET) == [], "the delete must purge the raw object"

    row = await _fetch_source(assert_conn, source_id)
    assert row is not None
    assert row._mapping["deleted_at"] is not None


# ---------------------------------------------------------------------------
# (c) worker's Fence B acquires the lock FIRST -> delete's UPDATE genuinely
# BLOCKS until the ingest txn commits -> delete then cleans up committed work
# ---------------------------------------------------------------------------


async def test_fence_b_locks_first_delete_blocks_then_cleans_up(
    two_conns: tuple[AsyncConnection, AsyncConnection],
    assert_conn: AsyncConnection,
) -> None:
    ingest_conn, delete_conn = two_conns
    source_id = str(uuid.uuid4())
    storage_key = f"{_ORG_ID}/{source_id}/note.txt"
    storage = _FakeStorage()
    storage.objects[(_RAW_BUCKET, storage_key)] = b"hello world, this is real content"
    search = _FakeSearch()

    await _seed_source(delete_conn, source_id=source_id, storage_key=storage_key)

    fence_b_locked = asyncio.Event()
    proceed_ingest = asyncio.Event()

    async def _on_fence_b_locked() -> None:
        # Hold the ingest txn (and its row lock) open until the test has
        # confirmed the delete genuinely blocks — otherwise this is a race
        # between "ingest commits" and "delete's UPDATE reaches Postgres",
        # not a deterministic proof of the lock (asyncio doesn't yield just
        # because an Event was set).
        fence_b_locked.set()
        await proceed_ingest.wait()

    signaling_repo = _SignalingChunkRepo(ingest_conn, on_fence_b_locked=_on_fence_b_locked)

    delete_task: asyncio.Task[Any] | None = None
    ingest_task = asyncio.create_task(
        _run_ingest(
            ingest_conn,
            source_id=source_id,
            storage_key=storage_key,
            storage=storage,
            search=search,
            chunk_repo=signaling_repo,
        )
    )
    try:
        await asyncio.wait_for(fence_b_locked.wait(), timeout=5)

        delete_task = asyncio.create_task(
            _run_delete(delete_conn, source_id=source_id, storage=storage, search=search)
        )
        try:
            # The delete's UPDATE must genuinely BLOCK — it must NOT complete
            # while the ingest txn still holds the row lock.
            await asyncio.wait_for(asyncio.shield(delete_task), timeout=0.5)
        except TimeoutError:
            pass
        else:
            pytest.fail(
                "delete's UPDATE completed WITHOUT waiting for the ingest txn's "
                "row lock to be released — the row lock is not actually held"
            )

        proceed_ingest.set()
        ingest_result = await asyncio.wait_for(ingest_task, timeout=5)
        delete_ref = await asyncio.wait_for(delete_task, timeout=5)
    finally:
        proceed_ingest.set()
        for t in (ingest_task, delete_task):
            if t is not None and not t.done():
                t.cancel()

    assert ingest_result is None, "the ingest run must complete NORMALLY (not aborted)"
    assert delete_ref is not None

    # The ingest txn committed real chunks + indexed real docs BEFORE the
    # delete could proceed — then the delete soft-deleted exactly those.
    assert await _count_all_chunks(assert_conn, source_id) > 0, "ingest must have persisted chunks"
    assert await _count_active_chunks(assert_conn, source_id) == 0, (
        "the delete must soft-delete every chunk the ingest just committed"
    )
    assert search.docs_for_source(source_id) == [], (
        "the delete must purge every OpenSearch doc the ingest just indexed"
    )
    assert storage.keys_in(_RAW_BUCKET) == [], "the delete must purge the raw object"

    row = await _fetch_source(assert_conn, source_id)
    assert row is not None
    assert row._mapping["status"] == "completed", "ingest completed before the delete ran"
    assert row._mapping["deleted_at"] is not None, (
        "the source ends up soft-deleted (not consultable)"
    )


# ---------------------------------------------------------------------------
# (d) delete's UPDATE acquires the row lock FIRST -> worker's Fence B genuinely
# BLOCKS until the delete commits -> worker's post-block read sees deleted_at
# ---------------------------------------------------------------------------


async def test_delete_locks_first_fence_b_blocks_then_aborts(
    two_conns: tuple[AsyncConnection, AsyncConnection],
    assert_conn: AsyncConnection,
) -> None:
    ingest_conn, delete_conn = two_conns
    source_id = str(uuid.uuid4())
    storage_key = f"{_ORG_ID}/{source_id}/note.txt"
    storage = _FakeStorage()
    storage.objects[(_RAW_BUCKET, storage_key)] = b"hello world"
    search = _FakeSearch()

    await _seed_source(delete_conn, source_id=source_id, storage_key=storage_key)

    delete_locked = asyncio.Event()
    proceed_delete = asyncio.Event()

    async def _on_locked() -> None:
        delete_locked.set()
        await proceed_delete.wait()

    signaling_source_repo = _SignalingSourceRepo(delete_conn, on_locked=_on_locked)

    delete_task = asyncio.create_task(
        _run_delete(
            delete_conn,
            source_id=source_id,
            storage=storage,
            search=search,
            source_repo=signaling_source_repo,
        )
    )
    try:
        await asyncio.wait_for(delete_locked.wait(), timeout=5)

        ingest_task = asyncio.create_task(
            _run_ingest(
                ingest_conn,
                source_id=source_id,
                storage_key=storage_key,
                storage=storage,
                search=search,
            )
        )
        try:
            # Fence B's SELECT ... FOR UPDATE must genuinely BLOCK on the
            # delete's still-uncommitted row lock.
            await asyncio.wait_for(asyncio.shield(ingest_task), timeout=0.5)
        except TimeoutError:
            pass
        else:
            pytest.fail(
                "the worker's Fence B completed WITHOUT waiting for the delete "
                "txn's row lock to be released — the row lock is not actually held"
            )

        proceed_delete.set()
        delete_ref = await asyncio.wait_for(delete_task, timeout=5)
        ingest_result = await asyncio.wait_for(ingest_task, timeout=5)
    finally:
        proceed_delete.set()
        for t in (delete_task, ingest_task):
            if not t.done():
                t.cancel()

    assert delete_ref is not None
    assert ingest_result == ABORTED_SOURCE_DELETED_STATUS

    assert await _count_all_chunks(assert_conn, source_id) == 0, "no chunks may be persisted"
    assert search.index_calls == [], "Fence B must abort BEFORE any OpenSearch indexing"
    assert storage.put_calls == [], "D9 guard: canonical_key == storage_key, no raw write expected"

    row = await _fetch_source(assert_conn, source_id)
    assert row is not None
    assert row._mapping["status"] == "queued", "no status write must happen on a Fence B abort"
    assert row._mapping["deleted_at"] is not None


# ---------------------------------------------------------------------------
# (f) overwrite racing a COMMITTED delete — source-duplicate-detection D8's
# repoint_manual_payload vs a DELETE that wins the race on the SAME source_id.
#
# MECHANISM-DISTINCT from (a)-(e): those all exercise the WORKER's two fences
# (is_source_deleted, lock-free / FOR UPDATE) inside IngestDocumentUseCase.
# This one exercises the ROUTER-OWNED repoint UPDATE itself (design.md D8),
# which is a PLAIN guarded UPDATE, not a SELECT ... FOR UPDATE re-check — its
# WHERE clause is what re-evaluates against the delete's committed tuple.
# Real cross-connection lock blocking (no mock): the delete's soft_delete()
# UPDATE and the overwrite's repoint_manual_payload() UPDATE both target the
# SAME row, so Postgres row-locking forces the second to genuinely wait.
# ---------------------------------------------------------------------------


async def test_overwrite_racing_committed_delete_aborts_via_fences(
    two_conns: tuple[AsyncConnection, AsyncConnection],
    assert_conn: AsyncConnection,
) -> None:
    """The overwrite's repoint UPDATE blocks on the DELETE's row lock, then
    LOSES the race (design.md I-DUP-1's first interleaving: "DELETE commitea
    antes -> 0 filas -> 409 sin encolar"): once the DELETE commits,
    ``repoint_manual_payload``'s ``WHERE ... AND deleted_at IS NULL`` re-checks
    against the now-deleted row and returns ZERO rows. The caller (the router)
    maps that to a 409 stale conflict WITHOUT enqueueing `ingest_source` — the
    worker's fences never even run for this attempt.
    """
    overwrite_conn, delete_conn = two_conns
    source_id = str(uuid.uuid4())
    storage_key = f"{_ORG_ID}/{source_id}/note.txt"
    storage = _FakeStorage()
    storage.objects[(_RAW_BUCKET, storage_key)] = b"hello world"
    search = _FakeSearch()

    await _seed_source(delete_conn, source_id=source_id, storage_key=storage_key)

    delete_locked = asyncio.Event()
    proceed_delete = asyncio.Event()

    async def _on_locked() -> None:
        delete_locked.set()
        await proceed_delete.wait()

    signaling_source_repo = _SignalingSourceRepo(delete_conn, on_locked=_on_locked)

    delete_task = asyncio.create_task(
        _run_delete(
            delete_conn,
            source_id=source_id,
            storage=storage,
            search=search,
            source_repo=signaling_source_repo,
        )
    )
    try:
        await asyncio.wait_for(delete_locked.wait(), timeout=5)

        new_storage_key = f"{_ORG_ID}/{source_id}/new-note.txt"
        new_config = {
            "type": "manual",
            "filename": "new-note.txt",
            "content_type": "text/plain",
        }

        async def _run_repoint() -> str | None:
            async with overwrite_conn.begin():
                await _set_org(overwrite_conn, _ORG_ID)
                return await SQLASourceRepository(overwrite_conn).repoint_manual_payload(
                    source_id, _PROJECT_ID, new_storage_key, new_config
                )

        repoint_task = asyncio.create_task(_run_repoint())
        try:
            # The repoint UPDATE must genuinely BLOCK on the delete's still-
            # uncommitted row lock — same real cross-connection contention as
            # scenario (d) above, applied to the overwrite's own UPDATE.
            await asyncio.wait_for(asyncio.shield(repoint_task), timeout=0.5)
        except TimeoutError:
            pass
        else:
            pytest.fail(
                "repoint_manual_payload completed WITHOUT waiting for the "
                "delete txn's row lock to be released — the row lock is not "
                "actually held"
            )

        proceed_delete.set()
        delete_ref = await asyncio.wait_for(delete_task, timeout=5)
        repointed_id = await asyncio.wait_for(repoint_task, timeout=5)
    finally:
        proceed_delete.set()
        for t in (delete_task, repoint_task):
            if not t.done():
                t.cancel()

    assert delete_ref is not None
    assert repointed_id is None, (
        "the DELETE committed first — repoint's WHERE deleted_at IS NULL must "
        "re-evaluate against the deleted row and return zero rows (409 stale, "
        "no enqueue), never repoint a row the DELETE already claimed"
    )

    row = await _fetch_source(assert_conn, source_id)
    assert row is not None
    assert row._mapping["deleted_at"] is not None
    assert row._mapping["status"] == "queued", (
        "repoint's UPDATE must not have applied — status stays whatever the DELETE left it"
    )
    assert await _count_active_chunks(assert_conn, source_id) == 0, (
        "the DELETE's own chunk soft-delete must have completed untouched by the repoint"
    )


# ---------------------------------------------------------------------------
# (g) SEV-S3-RESURRECTION — the SAME-KEY variant of (f), driven through the
# REAL router so the router's own `put_object` participates.
#
# WHY (f) DOES NOT COVER THIS: (f) calls `repoint_manual_payload` directly and
# uses a DIFFERENT filename (`new-note.txt`), so the router's S3 write never
# runs and the key it would have written is not the key the DELETE purged.
# `design.md` calls the same-filename case the COMMON one (a user re-uploads a
# corrected `Informe.pdf`), and for that case the overwrite's `storage_key` is
# BYTE-IDENTICAL to the row's existing one (`build_raw_storage_key` =
# `{org_id}/{source_id}/{filename}`, D9).
#
# THE WINDOW THIS TEST PINS is the one the finding names: D7's pre-upload
# validation has ALREADY passed (the row was active), and a DELETE then commits
# AND purges (D6: the DB txn commits BEFORE the OpenSearch purge and the S3
# purge) before the router performs its own next side-effecting step.
#
# WHERE THE HOOK IS ANCHORED, AND WHY IT IS ORDERING-AGNOSTIC: the DELETE is
# fired as the router's FIRST sessionmaker checkout EXITS — i.e. the instant its
# short read-only D7 transaction has finished, before the router performs any
# side effect of its own. That point sits after D7 and before BOTH candidate
# side effects, so this test does not encode which of the repoint and the S3
# write comes first:
#   - repoint-first (current, the fix): the DELETE has committed by the time the
#     repoint's UPDATE evaluates -> `deleted_at IS NULL` matches 0 rows -> 409
#     and NO byte is ever written. The purge holds.
#   - put_object-first (the code as reviewed): the DELETE has already committed
#     AND purged the key, then the overwrite's put_object lands on that very
#     key. 409 is still returned — correctly — but the bytes are back in the
#     bucket. THAT is the failure this test caught.
#
# NET STATE under the old ordering: row soft-deleted, index purged, chunks
# soft-deleted, 409 returned to the user — AND the deleted document's bytes back
# in the raw bucket, referenced by no row. That defeats an ALREADY COMPLETED,
# user-visible (204) delete-and-purge contract, which is what makes it different
# in kind from D4's create-path orphan (a row that never existed and against
# which no purge contract was ever made). With bucket versioning ON
# (`infra/terraform/modules/data/s3.tf`) the DELETE writes a delete MARKER, so
# the resurrected object becomes the CURRENT version and the
# `expire-noncurrent-versions` rule never reaches it: the leak is permanent, not
# 30-day bounded.
#
# THE ASSERTION IS THE PURGE CONTRACT, NOT THE STATUS CODE: 409 was already
# correct before the fix. What must hold is that the raw bucket contains NO
# object at the purged key once the dust settles.
# ---------------------------------------------------------------------------


class _StubAuth:
    """Minimal AuthPort stub — avoids importing unittest.mock into this module."""

    def __init__(self, claims: Any) -> None:
        self._claims = claims

    async def verify_token(self, token: str) -> Any:
        return self._claims


class _HookAfterNthSessionmaker:
    """Wraps an ``async_sessionmaker``, firing an async hook as the Nth session
    checkout EXITS.

    ANCHORED AT THE EARLIEST POINT IN THE WINDOW, ON PURPOSE. The router's
    overwrite path checks out sessions in a FIXED order: #1 is the short
    read-only D7 duplicate/validation transaction, #2 is the overwrite branch's
    own `repoint_manual_payload` transaction. Firing as #1 EXITS means the
    DELETE commits and purges the moment D7 has finished validating the row as
    active and BEFORE the router performs ANY side effect of its own — so this
    test is agnostic to whether the S3 write or the repoint comes first, and
    covers the interleaving where the DELETE's S3 purge genuinely precedes the
    overwrite's `put_object` (the one where bytes actually survive, which is
    what SEV-S3-RESURRECTION describes).

    Hooking checkout #2's ENTRY instead would be strictly weaker: under the
    reviewed put-first ordering the DELETE's purge would then run AFTER the
    resurrecting write and would incidentally clean it up, hiding the leak
    behind a lucky ordering.
    """

    def __init__(self, inner: Any, *, nth: int, hook: Callable[[], Awaitable[None]]) -> None:
        self._inner = inner
        self._nth = nth
        self._hook = hook
        self.calls = 0
        self.hook_fired = False

    def __call__(self) -> Any:
        self.calls += 1
        should_fire = self.calls == self._nth and not self.hook_fired
        inner_cm = self._inner()
        hook = self._hook
        outer = self

        class _Ctx:
            async def __aenter__(self) -> Any:
                return await inner_cm.__aenter__()

            async def __aexit__(self, *exc_info: Any) -> Any:
                result = await inner_cm.__aexit__(*exc_info)
                if should_fire:
                    outer.hook_fired = True
                    await hook()
                return result

        return _Ctx()


async def test_overwrite_same_key_racing_committed_delete_does_not_resurrect_object(
    app_engine_url: str,
    assert_conn: AsyncConnection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A DELETE that commits and purges after D7 validated the row must NOT end
    with the purged object back in the bucket.

    Drives the REAL `POST .../sources/upload` endpoint (so the router's own
    `put_object` participates, unlike scenario (f) which calls the repository
    directly) with the SAME filename as the seeded row, so the overwrite's
    `storage_key` is byte-identical to the key the DELETE purges.
    """
    from fastapi.testclient import TestClient
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from mobeats_kb.api.dependencies import (
        get_auth_port,
        get_parser_factory,
        get_queue_port,
        get_storage_port,
    )
    from mobeats_kb.api.dependencies.rbac import get_rbac_service
    from mobeats_kb.api.main import app
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.application.services.rbac import RbacService
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from mobeats_kb.ports.auth_port import Claims
    from mobeats_kb.ports.queue_port import QueuePort

    source_id = str(uuid.uuid4())
    filename = "Informe.pdf"  # SAME filename on both sides -> byte-identical key
    storage_key = f"{_ORG_ID}/{source_id}/{filename}"
    name = f"Resurrection {uuid.uuid4().hex[:8]}"

    search = _FakeSearch()

    storage = _FakeStorage()
    # The OLD object exists, exactly as it would after the original upload.
    storage.objects[(_RAW_BUCKET, storage_key)] = b"v1 bytes"

    async def _delete_now() -> None:
        # The DELETE runs to COMPLETION here — commit + OpenSearch purge + S3
        # purge (D6 ordering, mirrored by `_run_delete`) — inside the window
        # after D7 validated the row as active.
        #
        # A FRESH engine/connection is opened here on purpose: this hook runs
        # inside the TestClient's OWN event loop (its portal thread), not
        # pytest-asyncio's fixture loop, so touching a fixture-owned connection
        # here would raise "attached to a different loop".
        hook_engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
        try:
            async with hook_engine.connect() as hook_conn:
                ref = await _run_delete(
                    hook_conn, source_id=source_id, storage=storage, search=search
                )
        finally:
            await hook_engine.dispose()
        assert ref is not None, (
            "the DELETE must win the race for this to be the scenario under test"
        )
        assert (_RAW_BUCKET, storage_key) not in storage.objects, (
            "precondition: the DELETE's own S3 purge must have removed the old object"
        )

    # Seed the row the way the upload endpoint would have: manual, active, with
    # `config->>'filename'` matching, so the D7 lookup finds it by name.
    async with assert_conn.begin():
        await _set_org(assert_conn, _ORG_ID)
        await assert_conn.execute(
            sa.text(
                "INSERT INTO sources "
                "(id, org_id, collection_id, name, source_type, config, status, storage_key) "
                "VALUES (:id, :org, :proj, :name, 'manual', "
                "CAST(:config AS jsonb), 'completed', :sk)"
            ),
            {
                "id": source_id,
                "org": _ORG_ID,
                "proj": _PROJECT_ID,
                "name": name,
                "config": (
                    '{"type":"manual","filename":"Informe.pdf","content_type":"application/pdf"}'
                ),
                "sk": storage_key,
            },
        )

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    # nth=1: fire as the router's short read-only D7 transaction EXITS — the
    # earliest point inside the window, before ANY side effect of the router's.
    sm = _HookAfterNthSessionmaker(
        async_sessionmaker(engine, expire_on_commit=False), nth=1, hook=_delete_now
    )

    class _RecordingQueue(QueuePort):
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        async def enqueue(
            self, task_name: str, payload: dict[str, Any], queue: str = "default"
        ) -> str:
            self.calls.append({"task_name": task_name, "payload": payload})
            return "job-1"

        async def get_status(self, job_id: str) -> dict[str, Any]:
            return {"status": "queued", "job_id": job_id}

        # `QueuePort.depth` es abstracto desde D16 (drive-shared-drive-sync): sin
        # el metodo, este doble ni siquiera se puede instanciar. Devuelve 0 porque
        # ninguna ruta de este test lee la profundidad; si alguna empezara a
        # leerla, el 0 seria una respuesta y no un olvido, asi que el dia que eso
        # pase el assert que falle va a apuntar aca.
        async def depth(self, queue: str = "default") -> int:
            return 0

    class _FakeParsers:
        def list_supported_types(self) -> list[str]:
            return ["text/plain", "application/pdf"]

    queue = _RecordingQueue()
    claims = Claims(
        sub="user-1",
        org_id=_ORG_ID,
        project_ids=(_PROJECT_ID,),
        # `org_admin` -> the Admin subject: the upload (and the overwrite inside
        # it) is Admin-only (admin-acceso-completo-y-shell).
        roles={_PROJECT_ID: "org_admin"},
        jti="jti-1",
        exp=9_999_999_999,
    )
    auth_stub: Any = _StubAuth(claims)

    app.dependency_overrides[get_auth_port] = lambda: auth_stub
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    app.dependency_overrides[get_storage_port] = lambda: storage
    app.dependency_overrides[get_queue_port] = lambda: queue
    app.dependency_overrides[get_parser_factory] = lambda: _FakeParsers()
    monkeypatch.setenv("UPLOAD_MAX_BYTES", "8192")
    get_settings.cache_clear()

    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            f"/collections/{_PROJECT_ID}/sources/upload",
            data={
                "name": name,
                "content_type": "application/pdf",
                "overwrite_source_id": source_id,
            },
            files={"file": (filename, b"%PDF-1.4 v2 bytes", "application/pdf")},
            headers={"Authorization": "Bearer test-token"},
        )
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        await engine.dispose()

    assert sm.hook_fired, (
        "the DELETE hook never fired — the router never completed its D7 "
        "transaction, so this test is not exercising the window under test"
    )

    # 409 was already correct BEFORE the fix — the repoint's
    # `deleted_at IS NULL` re-check does its job either way. Asserted so a
    # regression that turns this into a 201 (enqueueing against a row a DELETE
    # already claimed) is caught too.
    assert resp.status_code == 409, resp.text
    assert queue.calls == [], "a stale overwrite must never enqueue"

    row = await _fetch_source(assert_conn, source_id)
    assert row is not None
    assert row._mapping["deleted_at"] is not None, "the DELETE must have won"

    # THE PURGE CONTRACT — this is what failed under put_object-first. The
    # DELETE reported 204 and purged this exact key; nothing may put it back.
    assert (_RAW_BUCKET, storage_key) not in storage.objects, (
        "SEV-S3-RESURRECTION: the overwrite's put_object re-created the raw "
        "object at the key the DELETE had already purged. The row is "
        "soft-deleted, the index is purged and the chunks are soft-deleted, but "
        "the document's bytes are back in the bucket referenced by NOTHING — a "
        "completed, user-visible delete-and-purge contract silently defeated, "
        "and permanently (versioning makes the resurrected object the CURRENT "
        "version, above the delete marker, so expire-noncurrent-versions never "
        "reaches it)."
    )
    assert storage.keys_in(_RAW_BUCKET) == [], (
        "no raw object whatsoever may survive for a source whose DELETE completed"
    )
    assert storage.put_calls == [], (
        "repoint-first means the overwrite must not even ATTEMPT the S3 write "
        "once its target is gone — the window is closed by construction, not "
        "merely narrowed"
    )
