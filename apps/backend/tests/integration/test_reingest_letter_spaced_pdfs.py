"""Integration: operator reingest of letter-spaced PDF sources (spec pdf-letter-spaced-reingest).

Real Postgres (testcontainers), real migrations, real RLS. The module under test
runs as ``mobeats_app`` (NOBYPASSRLS) — the same role the API uses — which is
also the proof that no new role, grant or policy is required.

The ONE exception is the isolation test, which runs the module as the OWNER on
purpose: the owner is a superuser that BYPASSES RLS, so only the explicit
``WHERE org_id = :org_id`` filter keeps the other org out. Remove that filter and
that test goes red; under the app role RLS would hide the bug.

The arq worker is replaced by a fake queue that performs the SAME repository steps,
in the SAME transactions, as the real ingest — including its failure and
deleted-source paths (see ``_WorkerBackedQueue``) — split in two halves so the
in-flight ceiling is observable: pick-up on enqueue, completion on the injected
``sleep``. OpenSearch is a fake counter.
"""

from __future__ import annotations

import asyncio
import importlib
import io
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from types import ModuleType
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mobeats_kb.domain.entities.chunk import Chunk
from mobeats_kb.domain.entities.conversation import Conversation, ConversationMessage
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import (
    ChunkId,
    CollectionId,
    ConversationId,
    ConversationMessageId,
    OrgId,
    SourceId,
)
from mobeats_kb.domain.value_objects.scope import ConversationScope
from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.storage_port import StorageKeyNotFoundError
from tests.support.letter_spaced_pdf import make_letter_spaced_pdf, make_plain_pdf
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

_MODULE = "mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs"

_PDF = "application/pdf"
_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_LETTER_SPACED = "Informe\ny  r e a l i z o  e l  a n a l i s i s\nfin"
_HEALTHY = "Informe\ny realizo el analisis del laboratorio\nfin"
_REJOINED_CHUNKS = ("Informe y realizo el analisis", "fin del informe")
_UNFIXED_CHUNKS = ("Informe y r e a l i z o e l a n a l i s i s", "fin del informe")


def _reingest() -> ModuleType:
    # Imported at call time so a missing module fails the test, not the collection.
    return importlib.import_module(_MODULE)


# ---------------------------------------------------------------------------
# Postgres + engines
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture
async def owner_sm(
    pg_container: PostgresEndpoint,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def app_sm(pg_container: PostgresEndpoint) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


# ---------------------------------------------------------------------------
# Seeding (owner: bypasses RLS for setup only)
# ---------------------------------------------------------------------------


async def _seed_org(sm: async_sessionmaker[AsyncSession]) -> tuple[str, str]:
    org_id, collection_id = str(uuid.uuid4()), str(uuid.uuid4())
    async with sm() as session, session.begin():
        conn = await session.connection()
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
            {"id": org_id, "n": f"Org {org_id[:8]}"},
        )
        await conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": collection_id, "org": org_id, "n": f"Col {collection_id[:8]}"},
        )
    return org_id, collection_id


async def _seed_source(
    sm: async_sessionmaker[AsyncSession],
    org_id: str,
    collection_id: str,
    *,
    name: str,
    content_type: str = _PDF,
    chunk_texts: tuple[str, ...] = (_LETTER_SPACED, _HEALTHY),
    status: str = "completed",
    storage_key: str | None = "default",
    source_type: str = "manual",
) -> tuple[str, list[str]]:
    source_id = str(uuid.uuid4())
    key = _key(org_id, source_id) if storage_key == "default" else storage_key
    config = {"content_type": content_type, "filename": f"{name}.pdf"}
    chunk_ids = [str(uuid.uuid4()) for _ in chunk_texts]
    async with sm() as session, session.begin():
        conn = await session.connection()
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text(
                "INSERT INTO sources "
                "(id, org_id, collection_id, name, source_type, config, status, storage_key) "
                "VALUES (:id, :org, :col, :name, :stype, CAST(:config AS jsonb), :status, :key)"
            ),
            {
                "id": source_id,
                "org": org_id,
                "col": collection_id,
                "name": name,
                "stype": source_type,
                "config": json.dumps(config),
                "status": status,
                "key": key,
            },
        )
        for index, (chunk_id, chunk_text) in enumerate(zip(chunk_ids, chunk_texts, strict=True)):
            await conn.execute(
                sa.text(
                    "INSERT INTO chunks "
                    "(id, org_id, collection_id, source_id, text, source_type, chunk_index, version) "
                    "VALUES (:id, :org, :col, :src, :text, :stype, :idx, 1)"
                ),
                {
                    "id": chunk_id,
                    "org": org_id,
                    "col": collection_id,
                    "src": source_id,
                    "text": chunk_text,
                    "stype": source_type,
                    "idx": index,
                },
            )
    return source_id, chunk_ids


async def _source_rows(sm: async_sessionmaker[AsyncSession], org_id: str) -> dict[str, Any]:
    async with sm() as session, session.begin():
        conn = await session.connection()
        rows = (
            await conn.execute(
                sa.text("SELECT id::text AS id, status, version FROM sources WHERE org_id = :org"),
                {"org": org_id},
            )
        ).fetchall()
    return {row.id: row for row in rows}


# ---------------------------------------------------------------------------
# Fakes: worker-backed queue and OpenSearch counter
# ---------------------------------------------------------------------------


class _WorkerBackedQueue:
    """Records every enqueue and runs the real repository steps of an ingest.

    It mimics ``workers/ingest.py`` + ``ingest_document.py`` step by step, because
    a fake that is kinder than the worker hides exactly the bugs the module must
    survive (review finding RESILIENCE-001):

    * pick-up (on ``enqueue``): ``processing`` in its own txn, version UNTOUCHED —
      the real ``_mark_processing``;
    * success (on ``sleep``): ONE txn that soft-deletes the old chunks, bumps the
      version, persists the new ones and writes ``completed``;
    * failure (``fail``): the data txn rolls back, so the version and the old
      chunks stay; ``failed`` is written in a separate txn — the real ``_mark_failed``;
    * deleted before the persistence fence (``delete_on_pickup``): the source is
      soft-deleted and the worker writes NOTHING;
    * ``hang``: never finishes;
    * ``unfixed``: completes, but re-stores the text a worker image WITHOUT the parser
      fix produces — chunked like ``ChunkingService`` does: single spaces, no newlines.
    * ``deferred_pickup``: ``enqueue`` only records the job, like arq does; the worker
      picks it up on the NEXT ``sleep`` and finishes it on the one after. Between enqueue
      and pick-up the row keeps its previous terminal status, which is exactly the window
      the completion signal must not mistake for "finished" (mutation M09).

    Before each enqueue it records how many sources of the run were still picked up
    and unfinished, which is what the in-flight ceiling bounds.
    """

    def __init__(
        self,
        sm: async_sessionmaker[AsyncSession],
        *,
        fail: tuple[str, ...] = (),
        hang: tuple[str, ...] = (),
        delete_on_pickup: tuple[str, ...] = (),
        unfixed: tuple[str, ...] = (),
        deferred_pickup: bool = False,
    ) -> None:
        self._sm = sm
        self._fail = set(fail)
        self._hang = set(hang)
        self._delete_on_pickup = set(delete_on_pickup)
        self._unfixed = set(unfixed)
        self.enqueued: list[tuple[str, dict[str, Any]]] = []
        self.in_flight_at_enqueue: list[int] = []
        self._picked_up: list[dict[str, Any]] = []
        self._deferred_pickup = deferred_pickup
        self._queued: list[dict[str, Any]] = []

    async def _in_tenant(self, payload: dict[str, Any]) -> Any:
        return Claims(
            sub="worker",
            org_id=payload["org_id"],
            project_ids=tuple(payload["project_ids"]),
            roles={},
            jti="",
            exp=0,
        )

    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        del queue
        self.in_flight_at_enqueue.append(len(self._queued) + len(self._picked_up))
        self.enqueued.append((task_name, payload))
        if self._deferred_pickup:
            self._queued.append(payload)
        else:
            await self._pick_up(payload)
        return f"job-{len(self.enqueued)}"

    async def _pick_up(self, payload: dict[str, Any]) -> None:
        async with self._sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, await self._in_tenant(payload))
            await SQLAChunkRepository(conn).update_source_status(payload["source_id"], "processing")
        self._picked_up.append(payload)

    async def complete_all(self) -> None:
        pending, self._picked_up = self._picked_up, []
        for payload in pending:
            source_id = payload["source_id"]
            if source_id in self._hang:
                self._picked_up.append(payload)
                continue
            async with self._sm() as session, session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, await self._in_tenant(payload))
                repo = SQLAChunkRepository(conn)
                if source_id in self._delete_on_pickup:
                    await conn.execute(
                        sa.text("UPDATE sources SET deleted_at = now() WHERE id = :id"),
                        {"id": source_id},
                    )
                    continue
                if source_id in self._fail:
                    await repo.update_source_status(source_id, "failed", error_message="boom")
                    continue
                await repo.soft_delete_active_chunks(source_id)
                await repo.bump_source_version(source_id)
                version = await repo.get_source_version(source_id)
                now = datetime.now(tz=UTC)
                await repo.persist_chunks(
                    [
                        Chunk(
                            id=ChunkId(value=str(uuid.uuid4())),
                            org_id=OrgId(value=payload["org_id"]),
                            project_id=CollectionId(value=payload["project_ids"][0]),
                            source_id=SourceId(value=source_id),
                            text=text,
                            embedding=None,
                            source_type=SourceType(payload["source_type"]),
                            source_url="",
                            chunk_index=index,
                            language="es",
                            created_at=now,
                        )
                        for index, text in enumerate(
                            _UNFIXED_CHUNKS if source_id in self._unfixed else _REJOINED_CHUNKS
                        )
                    ],
                    version=version,
                )
                await repo.update_source_status(source_id, "completed")

    async def sleep(self, _seconds: float) -> None:
        await self.complete_all()
        # Picked up only AFTER the module has polled once with the job still queued.
        queued, self._queued = self._queued, []
        for payload in queued:
            await self._pick_up(payload)
        # A hung source makes the module poll until its per-source timeout; yield a
        # little so that wait is not a hot loop of queries.
        await asyncio.sleep(0.01)


_RAW_BUCKET = "raw-test"
_SPACED_PDF = make_letter_spaced_pdf("y realizo el analisis")
_PLAIN_PDF = make_plain_pdf("y realizo el analisis")


class _FakeStorage:
    """The stored files. Every key holds the letter-spaced PDF unless overridden.

    ``plain`` keys hold an ordinary PDF; ``missing`` keys raise like a missing object.
    """

    def __init__(self, *, plain: tuple[str, ...] = (), missing: tuple[str, ...] = ()) -> None:
        self._plain = set(plain)
        self._missing = set(missing)
        self.downloads: list[tuple[str, str]] = []

    async def get_object(self, bucket: str, key: str) -> bytes:
        self.downloads.append((bucket, key))
        if key in self._missing:
            raise StorageKeyNotFoundError(f"Object not found: bucket={bucket!r}, key={key!r}")
        return _PLAIN_PDF if key in self._plain else _SPACED_PDF


def _key(org_id: str, source_id: str) -> str:
    return f"raw/{org_id}/{source_id}.pdf"


class _CountingSearch:
    def __init__(self, counts: dict[str, int] | None = None, default: int = 0) -> None:
        self._counts = counts or {}
        self._default = default
        self.filters_seen: list[dict[str, Any]] = []

    async def refresh(self, index_name: str) -> None:
        del index_name

    async def count(self, index_name: str, filters: dict[str, Any]) -> int:
        del index_name
        self.filters_seen.append(dict(filters))
        return self._counts.get(filters["source_id"], self._default)


async def _run(
    *,
    org_ids: list[str],
    sm: async_sessionmaker[AsyncSession],
    apply: bool = False,
    max_in_flight: int = 2,
    queue: _WorkerBackedQueue | None = None,
    search: _CountingSearch | None = None,
    stuck_after: float = 60.0,
    exclude: tuple[str, ...] = (),
    storage: _FakeStorage | None = None,
    limit: int | None = None,
) -> tuple[int, str]:
    out = io.StringIO()
    queue = queue or _WorkerBackedQueue(sm)
    code = await _reingest().run(
        org_ids=org_ids,
        apply=apply,
        max_in_flight=max_in_flight,
        sessionmaker=sm,
        queue=queue,
        search=search or _CountingSearch(default=len(_REJOINED_CHUNKS)),
        out=out,
        poll_interval=0.0,
        stuck_after=stuck_after,
        sleep=queue.sleep,
        exclude_source_ids=exclude,
        storage=storage or _FakeStorage(),
        raw_bucket=_RAW_BUCKET,
        limit=limit,
    )
    return code, out.getvalue()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


async def test_reingest_dry_run_ignores_other_orgs(
    owner_sm: async_sessionmaker[AsyncSession],
) -> None:
    """Runs as OWNER (bypasses RLS): only the explicit org_id filter isolates."""
    org_a, col_a = await _seed_org(owner_sm)
    org_b, col_b = await _seed_org(owner_sm)
    source_a, _ = await _seed_source(owner_sm, org_a, col_a, name="dna-a")
    source_b, _ = await _seed_source(owner_sm, org_b, col_b, name="dna-b")

    code, report = await _run(org_ids=[org_a], sm=owner_sm)

    assert code == 0
    assert source_a in report, f"positive control: org A's source must be listed:\n{report}"
    assert source_b not in report, f"org B leaked into a run scoped to org A:\n{report}"
    assert org_b not in report


async def test_reingest_dry_run_lists_only_letter_spaced_pdf_sources_and_enqueues_nothing(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    spaced, _ = await _seed_source(owner_sm, org_id, col, name="dna")
    healthy, _ = await _seed_source(owner_sm, org_id, col, name="sano", chunk_texts=(_HEALTHY,))
    docx, _ = await _seed_source(owner_sm, org_id, col, name="word", content_type=_DOCX)
    in_flight, _ = await _seed_source(owner_sm, org_id, col, name="cola", status="processing")
    before = await _source_rows(owner_sm, org_id)
    queue = _WorkerBackedQueue(app_sm)

    code, report = await _run(org_ids=[org_id], sm=app_sm, queue=queue)

    assert code == 0
    assert spaced in report
    assert "1/2" in report, f"affected/active chunk count missing:\n{report}"
    for excluded in (healthy, docx, in_flight):
        assert excluded not in report, f"{excluded} must not be listed:\n{report}"
    assert queue.enqueued == []
    assert await _source_rows(owner_sm, org_id) == before, "a dry-run wrote to sources"


async def test_reingest_dry_run_does_not_list_soft_deleted_source_whose_chunks_remain(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    """Soft-deleting a source does NOT soft-delete its chunks (mutation M12)."""
    org_id, col = await _seed_org(owner_sm)
    deleted, _ = await _seed_source(owner_sm, org_id, col, name="dna-a")
    live, _ = await _seed_source(owner_sm, org_id, col, name="dna-b")
    async with owner_sm() as session, session.begin():
        conn = await session.connection()
        await conn.execute(
            sa.text("UPDATE sources SET deleted_at = now() WHERE id = :id"), {"id": deleted}
        )
        active_chunks = (
            await conn.execute(
                sa.text("SELECT count(*) FROM chunks WHERE source_id = :id AND deleted_at IS NULL"),
                {"id": deleted},
            )
        ).scalar_one()
    assert active_chunks == 2, "precondition: the deleted source keeps its active chunks"
    storage = _FakeStorage()

    code, report = await _run(org_ids=[org_id], sm=app_sm, storage=storage)

    assert code == 0
    assert live in report, f"positive control: the live source must be listed:\n{report}"
    assert deleted not in report, f"a soft-deleted source was listed:\n{report}"
    assert (_RAW_BUCKET, _key(org_id, deleted)) not in storage.downloads


async def test_reingest_detects_letter_spaced_file_whose_chunks_are_mostly_ordinary(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    """RESILIENCE-002: the decision comes from re-extracting the FILE, not from chunks.

    Stored chunks have no newlines and single spaces (``ChunkingService``), so the
    parser's per-line predicate judged a whole chunk at once: letter-spaced text that
    is a minority of its chunk was missed silently.
    """
    org_id, col = await _seed_org(owner_sm)
    ordinary = " ".join(["laboratorio"] * 40)
    minority = f"{ordinary} y r e a l i z o e l a n a l i s i s {ordinary}"
    source_id, _ = await _seed_source(owner_sm, org_id, col, name="dna", chunk_texts=(minority,))
    storage = _FakeStorage()

    code, report = await _run(org_ids=[org_id], sm=app_sm, storage=storage)

    assert code == 0
    assert source_id in report, f"a letter-spaced file was not detected:\n{report}"
    assert storage.downloads == [(_RAW_BUCKET, _key(org_id, source_id))]


async def test_reingest_does_not_flag_source_whose_file_the_fix_does_not_change(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    """A run of single letters in a chunk is only a hint; the stored file decides."""
    org_id, col = await _seed_org(owner_sm)
    plain, _ = await _seed_source(owner_sm, org_id, col, name="lista-a")
    spaced, _ = await _seed_source(owner_sm, org_id, col, name="lista-b")
    storage = _FakeStorage(plain=(_key(org_id, plain),))
    queue = _WorkerBackedQueue(app_sm)

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True, queue=queue, storage=storage)

    assert "[UNCHANGED]" in _report_line(report, plain), report
    assert [p["source_id"] for _, p in queue.enqueued] == [spaced]
    assert code == 0, report


async def test_reingest_reports_unreadable_file_and_goes_on(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    gone, _ = await _seed_source(owner_sm, org_id, col, name="dna-a")
    readable, _ = await _seed_source(owner_sm, org_id, col, name="dna-b")
    storage = _FakeStorage(missing=(_key(org_id, gone),))
    queue = _WorkerBackedQueue(app_sm)

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True, queue=queue, storage=storage)

    line = _report_line(report, gone)
    assert "[UNREADABLE]" in line and "StorageKeyNotFoundError" in line, report
    assert "[OK]" in _report_line(report, readable), report
    assert [p["source_id"] for _, p in queue.enqueued] == [readable]
    assert code != 0, "a source that could not be checked must not exit 0"


async def test_reingest_limit_caps_flagged_sources_per_run(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    seeded = [(await _seed_source(owner_sm, org_id, col, name=f"dna-{n}"))[0] for n in range(3)]
    storage = _FakeStorage()

    code, report = await _run(org_ids=[org_id], sm=app_sm, storage=storage, limit=2)

    assert code == 0
    assert [s in report for s in seeded] == [True, True, False], report
    assert len(storage.downloads) == 2
    assert "--limit" in report and "1 candidata" in report, report


async def test_reingest_rerun_after_a_fixed_apply_flags_nothing(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    """The stored FILE never changes: convergence comes from the fixed chunks."""
    org_id, col = await _seed_org(owner_sm)
    source_id, _ = await _seed_source(owner_sm, org_id, col, name="dna")
    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True)
    assert code == 0, report
    storage = _FakeStorage()

    code, report = await _run(org_ids=[org_id], sm=app_sm, storage=storage)

    assert code == 0
    assert source_id not in report, report
    assert storage.downloads == []


async def test_reingest_apply_enqueues_stored_payload_respecting_max_in_flight(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    seeded = [
        (await _seed_source(owner_sm, org_id, col, name=f"dna-{n}", source_type=stype))[0]
        for n, stype in enumerate(("manual", "google_drive", "manual"))
    ]
    queue = _WorkerBackedQueue(app_sm)

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True, max_in_flight=1, queue=queue)

    assert code == 0, report
    assert [task for task, _ in queue.enqueued] == ["ingest_source"] * 3
    assert sorted(p["source_id"] for _, p in queue.enqueued) == sorted(seeded)
    for _, payload in queue.enqueued:
        assert payload["org_id"] == org_id
        assert payload["project_ids"] == [col]
        assert payload["storage_key"] == f"raw/{org_id}/{payload['source_id']}.pdf"
        assert payload["config"]["content_type"] == _PDF
    assert {p["source_id"]: p["source_type"] for _, p in queue.enqueued} == dict(
        zip(seeded, ("manual", "google_drive", "manual"), strict=True)
    )
    assert queue.in_flight_at_enqueue == [0, 0, 0], (
        f"--max-in-flight 1 was exceeded: {queue.in_flight_at_enqueue}"
    )
    rows = await _source_rows(owner_sm, org_id)
    assert all(rows[s].status == "completed" and rows[s].version == 2 for s in seeded)


async def test_reingest_apply_skips_and_reports_source_without_storage_key(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    keyless, _ = await _seed_source(owner_sm, org_id, col, name="sin-key", storage_key=None)
    queue = _WorkerBackedQueue(app_sm)

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True, queue=queue)

    assert queue.enqueued == []
    assert keyless in report and "storage_key" in report
    assert code != 0, "a source that could not be reingested must not exit 0"


def _report_line(report: str, source_id: str) -> str:
    (line,) = [line for line in report.splitlines() if source_id in line]
    return line


async def test_reingest_apply_reports_failed_source_and_processes_the_rest(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    """RESILIENCE-001: the real worker writes ``failed`` WITHOUT bumping the version."""
    org_id, col = await _seed_org(owner_sm)
    seeded = [(await _seed_source(owner_sm, org_id, col, name=f"dna-{n}"))[0] for n in range(3)]
    queue = _WorkerBackedQueue(app_sm, fail=(seeded[0],))

    code, report = await _run(
        org_ids=[org_id], sm=app_sm, apply=True, max_in_flight=1, queue=queue, stuck_after=5.0
    )

    assert "[FAILED]" in _report_line(report, seeded[0]), report
    for healthy in seeded[1:]:
        assert "[OK]" in _report_line(report, healthy), report
    assert sorted(p["source_id"] for _, p in queue.enqueued) == sorted(seeded)
    assert code != 0


async def test_reingest_apply_times_out_per_source_and_keeps_enqueuing(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    seeded = [(await _seed_source(owner_sm, org_id, col, name=f"dna-{n}"))[0] for n in range(3)]
    queue = _WorkerBackedQueue(app_sm, hang=(seeded[0],))

    code, report = await _run(
        org_ids=[org_id], sm=app_sm, apply=True, max_in_flight=1, queue=queue, stuck_after=0.5
    )

    assert sorted(p["source_id"] for _, p in queue.enqueued) == sorted(seeded), (
        f"a stuck source stopped the run:\n{report}"
    )
    assert "[TIMEOUT]" in _report_line(report, seeded[0]), report
    for healthy in seeded[1:]:
        assert "[OK]" in _report_line(report, healthy), report
    assert code != 0


async def test_reingest_apply_reports_source_deleted_mid_flight_without_stalling(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    deleted, _ = await _seed_source(owner_sm, org_id, col, name="dna-a")
    kept, _ = await _seed_source(owner_sm, org_id, col, name="dna-b")
    queue = _WorkerBackedQueue(app_sm, delete_on_pickup=(deleted,))

    code, report = await _run(
        org_ids=[org_id], sm=app_sm, apply=True, max_in_flight=1, queue=queue, stuck_after=5.0
    )

    assert "[BORRADA]" in _report_line(report, deleted), report
    assert "[OK]" in _report_line(report, kept), report
    assert code == 0, "a source the user deleted meanwhile is not a reingest failure"


async def test_reingest_apply_does_not_count_a_queued_source_finished_before_pickup(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    """Until the worker picks a job up, the row keeps its OLD terminal status (M09).

    One source is still ``completed``, the other ``failed`` from an earlier run. Neither
    may count as finished before pick-up, and the in-flight ceiling must hold in the gap.
    """
    org_id, col = await _seed_org(owner_sm)
    was_completed, _ = await _seed_source(owner_sm, org_id, col, name="dna-a")
    was_failed, _ = await _seed_source(owner_sm, org_id, col, name="dna-b", status="failed")
    queue = _WorkerBackedQueue(app_sm, deferred_pickup=True)

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True, max_in_flight=1, queue=queue)

    assert [p["source_id"] for _, p in queue.enqueued] == [was_completed, was_failed], report
    assert queue.in_flight_at_enqueue == [0, 0], (
        f"--max-in-flight 1 was exceeded while a job was still queued: {queue.in_flight_at_enqueue}"
    )
    for source_id in (was_completed, was_failed):
        assert "[OK]" in _report_line(report, source_id), report
    assert code == 0, report
    rows = await _source_rows(owner_sm, org_id)
    assert all(rows[s].status == "completed" and rows[s].version == 2 for s in rows)


async def test_reingest_skips_excluded_source_ids(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    """A known-bad source can be left out of a rerun instead of failing it again."""
    org_id, col = await _seed_org(owner_sm)
    bad, _ = await _seed_source(owner_sm, org_id, col, name="dna-a")
    good, _ = await _seed_source(owner_sm, org_id, col, name="dna-b")
    queue = _WorkerBackedQueue(app_sm)

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True, queue=queue, exclude=(bad,))

    assert [p["source_id"] for _, p in queue.enqueued] == [good], report
    assert bad not in report
    assert code == 0, report


async def test_reingest_apply_flags_source_still_letter_spaced_after_completing(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    """RESILIENCE-003: a worker image without the parser fix re-stores the same text.

    Chunks are stored with single spaces and no newlines (``ChunkingService``), so the
    unfixed text arrives as one run of single letters inside an ordinary chunk.
    """
    org_id, col = await _seed_org(owner_sm)
    unfixed, _ = await _seed_source(owner_sm, org_id, col, name="dna-a")
    fixed, _ = await _seed_source(owner_sm, org_id, col, name="dna-b")
    queue = _WorkerBackedQueue(app_sm, unfixed=(unfixed,))

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True, queue=queue)

    assert "[STILL_SPACED]" in _report_line(report, unfixed), report
    assert "[OK]" in _report_line(report, fixed), report
    assert code != 0


async def test_reingest_report_flags_opensearch_count_mismatch(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    mismatched, _ = await _seed_source(owner_sm, org_id, col, name="desfasada")
    matched, _ = await _seed_source(owner_sm, org_id, col, name="alineada")
    search = _CountingSearch(counts={mismatched: 1}, default=len(_REJOINED_CHUNKS))

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True, search=search)

    assert code != 0
    assert "infrastructure/workers/backfill_search_index.py" in report
    flagged = [line for line in report.splitlines() if "DISCREPANCIA" in line]
    assert len(flagged) == 1 and mismatched in flagged[0], report
    assert matched not in flagged[0]
    assert all(f == {"org_id": org_id, "source_id": f["source_id"]} for f in search.filters_seen)


async def test_conversation_turn_sources_survive_reingest(
    owner_sm: async_sessionmaker[AsyncSession],
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id, col = await _seed_org(owner_sm)
    source_id, chunk_ids = await _seed_source(owner_sm, org_id, col, name="dna")
    owner_sub = "auth0|turn-owner"
    cited = {
        "chunk_id": chunk_ids[0],
        "source_id": source_id,
        "source_url": "",
        "text": _LETTER_SPACED,
        "score": 0.9,
    }
    claims = Claims(
        sub=owner_sub,
        org_id=org_id,
        project_ids=(col,),
        roles={col: "analyst"},
        jti="jti-turn",
        exp=9999999999,
    )
    stamp = datetime(2026, 10, 7, 12, 0, tzinfo=UTC)
    async with app_sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)
        repo = PostgresConversationRepository(conn)
        conversation_id = await repo.insert_conversation(
            Conversation(
                id=ConversationId.generate(),
                org_id=OrgId(org_id),
                owner_user_id=owner_sub,
                title="propuestas",
                created_at=stamp,
                updated_at=stamp,
                scope=ConversationScope.general(),
            )
        )
        await repo.insert_message(
            ConversationMessage(
                id=ConversationMessageId.generate(),
                org_id=OrgId(org_id),
                owner_user_id=owner_sub,
                conversation_id=ConversationId(conversation_id),
                question="ultimas propuestas comerciales",
                created_at=stamp,
                answer="respuesta",
                confidence=0.8,
                retrieval_agreement=0.8,
                sources=(cited,),
                usage=None,
                source_collection_ids=(col,),
            )
        )

    code, report = await _run(org_ids=[org_id], sm=app_sm, apply=True)
    assert code == 0, report

    async with owner_sm() as session, session.begin():
        conn = await session.connection()
        cited_chunk_deleted_at = (
            await conn.execute(
                sa.text("SELECT deleted_at FROM chunks WHERE id = :id"), {"id": chunk_ids[0]}
            )
        ).scalar_one()
    assert cited_chunk_deleted_at is not None, (
        "precondition: the reingest must have retired the chunk the turn cites, or this "
        "test proves nothing"
    )

    async with app_sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)
        detail = await PostgresConversationRepository(conn).get_own_detail(
            conversation_id, 50, None, readable=(col,)
        )
    assert detail is not None
    (turn,) = detail.turns
    assert turn.hidden is False
    assert turn.sources is not None
    assert [dict(s) for s in turn.sources] == [cited]
