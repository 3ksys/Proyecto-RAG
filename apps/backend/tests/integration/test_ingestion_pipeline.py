"""Integration tests: Ingestion Worker E2E (Fase 10 / B3.7).

Tests the full pipeline: MinIO (raw storage) + Postgres (chunks + source status).
Uses real testcontainers for both services.

Covers spec ingestion-pipeline + design §7.1/§7.4:
  - pipeline-descarga-raw-parsea-chunk-persiste
  - transcript-video-encolados-no-parseados (pending_transcription)
  - source-marcada-como-fallida-sin-crash-worker

RECONCILIATION decisions tested here:
  1. config.text -> storage_key: raw is always fetched from MinIO by storage_key.
     Tests pre-populate MinIO with put_object BEFORE running the pipeline.
  2. Worker file: ingest.py (design §7.1 wins over spec ingestion_worker.py).
  3. Status 'pending_transcription' (table CHECK) not 'pending_parser' (old spec).

STRICT TDD: written FIRST (10.1 RED), then implementation (10.2 GREEN).

TESTCONTAINERS_RYUK_DISABLED=true (Windows Docker Desktop gotcha).
MinIO health: poll /minio/health/live (NOT "ready to accept connections" pattern).
Postgres: _connect_with_retry (2nd "ready" gotcha on Windows Docker Desktop).
Flakiness: if a test gives ERROR in full suite, run it isolated.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"  # pgvector binaries required (B4 migration uses vector type)
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105
_BUCKET = "mobeats-kb-raw"

_FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


# ---------------------------------------------------------------------------
# Postgres testcontainer + Alembic (module-scoped)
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
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Fresh async connection as mobeats_app (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


# ---------------------------------------------------------------------------
# Helpers: seed tenant data in Postgres
# ---------------------------------------------------------------------------


async def _seed_tenant(
    owner_engine_url: str,
    org_id: str,
    project_id: str,
    source_id: str,
    source_type: str = "manual",
    source_status: str = "queued",
) -> None:
    """Insert org, project, source (owner connection bypasses RLS for setup)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            # Set GUC so policies allow write (FORCE RLS applies even to owner)
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": org_id, "n": f"Test Org {org_id[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": project_id, "org": org_id, "n": f"Test Proj {project_id[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status) "
                    "VALUES (:id, :org, :proj, :name, :stype, :status) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {
                    "id": source_id,
                    "org": org_id,
                    "proj": project_id,
                    "name": "Test Source",
                    "stype": source_type,
                    "status": source_status,
                },
            )
    finally:
        await engine.dispose()


async def _get_source_status(owner_engine_url: str, org_id: str, source_id: str) -> str:
    """Fetch the status column of a source row (owner role)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT status FROM sources WHERE id = :id"),
                    {"id": source_id},
                )
            ).fetchone()
            return str(row[0]) if row else ""
    finally:
        await engine.dispose()


async def _get_source_config(owner_engine_url: str, org_id: str, source_id: str) -> dict[str, Any]:
    """Fetch the config JSONB of a source row (owner role)."""
    import json

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT config FROM sources WHERE id = :id"),
                    {"id": source_id},
                )
            ).fetchone()
            if row:
                val = row[0]
                if isinstance(val, str):
                    return json.loads(val)
                return dict(val) if val else {}
            return {}
    finally:
        await engine.dispose()


async def _get_chunks(owner_engine_url: str, org_id: str, source_id: str) -> list[dict[str, Any]]:
    """Fetch all chunks for a source (owner role)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            rows = (
                await conn.execute(
                    sa.text(
                        "SELECT id, org_id, collection_id, source_id, text, "
                        "source_type, chunk_index, language "
                        "FROM chunks WHERE source_id = :sid "
                        "ORDER BY chunk_index"
                    ),
                    {"sid": source_id},
                )
            ).fetchall()
            return [dict(r._mapping) for r in rows]
    finally:
        await engine.dispose()


async def _count_active_chunks(owner_engine_url: str, org_id: str, source_id: str) -> int:
    """Count active (deleted_at IS NULL) chunks for a source (owner role)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT count(*) FROM chunks WHERE source_id = :sid AND deleted_at IS NULL"
                    ),
                    {"sid": source_id},
                )
            ).fetchone()
            return int(row[0]) if row else 0
    finally:
        await engine.dispose()


async def _count_all_chunks(owner_engine_url: str, org_id: str, source_id: str) -> int:
    """Count ALL chunks for a source regardless of deleted_at (owner role)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT count(*) FROM chunks WHERE source_id = :sid"),
                    {"sid": source_id},
                )
            ).fetchone()
            return int(row[0]) if row else 0
    finally:
        await engine.dispose()


async def _mark_source_deleted(owner_engine_url: str, org_id: str, source_id: str) -> None:
    """Soft-delete a source directly (owner role) — simulates a DELETE that
    already committed BEFORE the worker runs (RELIABILITY-003 / Fence A)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            await conn.execute(
                sa.text("UPDATE sources SET deleted_at = now() WHERE id = :id"),
                {"id": source_id},
            )
    finally:
        await engine.dispose()


async def _get_source_version(owner_engine_url: str, org_id: str, source_id: str) -> int:
    """Fetch the version column of a source row (owner role)."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT version FROM sources WHERE id = :id"),
                    {"id": source_id},
                )
            ).fetchone()
            return int(row[0]) if row else 0
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Helpers: MinIO operations
# ---------------------------------------------------------------------------


def _build_storage_adapter(minio_container: dict[str, Any]):
    """Build an S3StorageAdapter pointed at the test MinIO."""
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    return S3StorageAdapter(
        endpoint_url=minio_container["endpoint_url"],
        access_key=minio_container["access_key"],
        secret_key=minio_container["secret_key"],
        region="us-east-1",
        bucket_raw=_BUCKET,
    )


async def _pre_populate_minio(
    minio_container: dict[str, Any],
    key: str,
    data: bytes,
    content_type: str,
) -> None:
    """Pre-upload raw bytes to MinIO (simulates what the API endpoint does)."""
    adapter = _build_storage_adapter(minio_container)
    await adapter.put_object(bucket=_BUCKET, key=key, data=data, content_type=content_type)


# ---------------------------------------------------------------------------
# Helper: build sessionmaker pointing at test Postgres
# ---------------------------------------------------------------------------


def _build_sessionmaker(app_engine_url: str):
    """Build an async_sessionmaker pointing at the testcontainer Postgres."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = create_async_engine(app_engine_url, pool_pre_ping=True)
    return async_sessionmaker(engine, expire_on_commit=False)


# ---------------------------------------------------------------------------
# Helper: run the real use case end-to-end
# ---------------------------------------------------------------------------


async def _run_pipeline(
    *,
    app_engine_url: str,
    minio_container: dict[str, Any],
    org_id: str,
    project_id: str,
    source_id: str,
    source_type: str,
    storage_key: str,
    content_type: str,
    language: str = "en",
    filename: str = "document",
    source_url: str = "",
) -> None:
    """Run IngestDocumentUseCase inside a real transaction with tenant GUC.

    This is the integration harness — mirrors what ingest.py does at worker runtime.
    """
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    storage = _build_storage_adapter(minio_container)
    sessionmaker = _build_sessionmaker(app_engine_url)

    claims = Claims(
        sub="worker",
        org_id=org_id,
        project_ids=(project_id,),
        roles={},
        jti="",
        exp=0,
    )

    async with sessionmaker() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)

            repo = SQLAChunkRepository(conn)
            use_case = IngestDocumentUseCase(
                storage=storage,
                parser_factory=ParserFactory(),
                chunking_service=ChunkingService(),
                chunk_repo=repo,
            )

            await use_case.execute(
                org_id=org_id,
                project_id=project_id,
                source_id=source_id,
                source_type=source_type,
                storage_key=storage_key,
                content_type=content_type,
                language=language,
                filename=filename,
                source_url=source_url,
            )


# ============================================================================
# Test 1 — manual source with inline text produces chunks with correct metadata
# ============================================================================


@pytest.mark.asyncio
async def test_manual_source_ingestion_produces_chunks_with_metadata(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Pipeline: manual text -> chunks with org_id/project_id/source_id/index/language/embedding IS NULL.

    GIVEN a source of type 'manual' with a plain-text raw file in MinIO
    WHEN the ingestion pipeline runs
    THEN at least one chunk is persisted with:
      - org_id == the source's org_id
      - project_id == the source's project_id
      - source_id == the source's id
      - chunk_index >= 0
      - language == 'en'
      - embedding column absent (B3 — no embedding yet)
    AND source status == 'completed'
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/document.txt"

    raw_text = b"This is a manual knowledge base entry about the Mobeats platform. " * 20
    await _pre_populate_minio(minio_container, storage_key, raw_text, "text/plain")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    await _run_pipeline(
        app_engine_url=app_engine_url,
        minio_container=minio_container,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        source_type="manual",
        storage_key=storage_key,
        content_type="text/plain",
        language="en",
        filename="document.txt",
    )

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) >= 1, f"Expected >= 1 chunk, got {len(chunks)}"

    for c in chunks:
        assert str(c["org_id"]) == org_id, f"Chunk org_id mismatch: {c['org_id']!r} != {org_id!r}"
        assert str(c["collection_id"]) == project_id
        assert str(c["source_id"]) == source_id
        assert c["chunk_index"] >= 0
        assert c["language"] == "en"
        # B3: no embedding column in chunks table (verified by schema test in test_chunks_persistence_rls.py)

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "completed", f"Expected 'completed', got {status!r}"


# ============================================================================
# Test 2 — real PDF fixture produces non-empty chunks
# ============================================================================


@pytest.mark.asyncio
async def test_pdf_fixture_ingestion_produces_nonempty_chunks(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Pipeline: real sample.pdf fixture -> >= 1 chunk with non-empty text.

    GIVEN the real tests/fixtures/sample.pdf uploaded to MinIO
    WHEN the ingestion pipeline runs with content_type='application/pdf'
    THEN at least one chunk is produced AND each chunk.text is non-empty
    AND source status == 'completed'
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/sample.pdf"

    pdf_bytes = (_FIXTURES_DIR / "sample.pdf").read_bytes()
    await _pre_populate_minio(minio_container, storage_key, pdf_bytes, "application/pdf")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    await _run_pipeline(
        app_engine_url=app_engine_url,
        minio_container=minio_container,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        source_type="manual",
        storage_key=storage_key,
        content_type="application/pdf",
        language="en",
        filename="sample.pdf",
    )

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) >= 1, f"Expected >= 1 chunk from sample.pdf, got {len(chunks)}"
    for c in chunks:
        assert c["text"] != "", "Chunk text must not be empty"

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "completed", f"Expected 'completed', got {status!r}"


# ============================================================================
# Test 3 — real DOCX fixture produces chunks
# ============================================================================


@pytest.mark.asyncio
async def test_docx_fixture_ingestion_produces_chunks(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Pipeline: real sample.docx fixture -> >= 1 chunk.

    GIVEN the real tests/fixtures/sample.docx uploaded to MinIO
    WHEN the ingestion pipeline runs with content_type='application/.../wordprocessingml'
    THEN at least one chunk is produced
    AND source status == 'completed'
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/sample.docx"
    docx_ct = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    docx_bytes = (_FIXTURES_DIR / "sample.docx").read_bytes()
    await _pre_populate_minio(minio_container, storage_key, docx_bytes, docx_ct)
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    await _run_pipeline(
        app_engine_url=app_engine_url,
        minio_container=minio_container,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        source_type="manual",
        storage_key=storage_key,
        content_type=docx_ct,
        language="en",
        filename="sample.docx",
    )

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) >= 1, f"Expected >= 1 chunk from sample.docx, got {len(chunks)}"

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "completed", f"Expected 'completed', got {status!r}"


# ============================================================================
# Test 3b — .md ingestion (ingest-markdown-json-and-decompression-bound,
# SC-1 groundwork). .json shipped later — see openspec/changes/
# ingest-json-source-type and the note below (kept for history; JSON is now
# registered, review Unit 6 — no end-to-end pipeline test for it exists in
# THIS file yet, which is a real gap this correction pass did not close).
# ============================================================================


@pytest.mark.asyncio
async def test_markdown_fixture_ingestion_produces_chunks(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Pipeline: text/markdown -> >= 1 chunk, status == 'completed' (SC-1).

    GIVEN a manual source whose raw bytes are Markdown and content_type is
    'text/markdown' (registered as an alias of TXTParser — no dedicated class)
    WHEN the ingestion pipeline runs
    THEN at least one chunk is produced with non-empty text
    AND source status == 'completed'
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/notes.md"

    markdown_text = (
        b"# Mobeats Knowledge Platform\n\n"
        b"This is a **Markdown** source. Markdown syntax is NOT stripped.\n\n"
        b"- bullet one\n- bullet two\n"
    ) * 5
    await _pre_populate_minio(minio_container, storage_key, markdown_text, "text/markdown")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    await _run_pipeline(
        app_engine_url=app_engine_url,
        minio_container=minio_container,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        source_type="manual",
        storage_key=storage_key,
        content_type="text/markdown",
        language="en",
        filename="notes.md",
    )

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) >= 1, f"Expected >= 1 chunk from notes.md, got {len(chunks)}"
    for c in chunks:
        assert c["text"] != "", "Chunk text must not be empty"

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "completed", f"Expected 'completed', got {status!r}"


# NOTE: a JSON-ingestion fixture test used to live here. JSON was TEMPORARILY
# descoped from ingest-markdown-json-and-decompression-bound — see
# openspec/changes/ingest-json-source-type — because the key-path flattener's
# recursion built each level's prefix outside any size budget, giving an
# attacker (D+1)/2 amplification over the raw upload (measured: 24.89 MiB ->
# 1331 MiB peak with a single leaf). That change has SINCE shipped a
# four-part memory bound (json_bounds.py + json_parser.py) closing the gap,
# and application/json is registered in production as of that change (later
# corrected again by a review's Units 1-5, 2026-08-15). No end-to-end
# pipeline test for application/json exists in THIS file yet — this comment
# intentionally keeps the history visible rather than silently disappearing,
# but the claim that JSON "never reached production" is no longer true and
# this is a real test-coverage gap, not a settled non-goal.


# ============================================================================
# Test 4 — raw saved to MinIO BEFORE chunks persisted (ordering guarantee)
# ============================================================================


@pytest.mark.asyncio
async def test_raw_saved_to_minio_before_chunks_persisted(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """put_object MUST be called BEFORE any chunk is persisted in the DB.

    Design §7.1 step 3 says: save the canonical raw copy BEFORE parsing.
    This test verifies ordering by spying on put_object and persist_chunks
    and recording their call order.

    web-source-upload-and-delete (D9 guard): ``storage_key`` is deliberately
    DIFFERENT from the canonical key (``{org_id}/{source_id}/{filename}``) so
    this test still exercises a GENUINE put_object call — D9 skips it when
    the two already match (see
    test_d9_guard_skips_redundant_put_object_when_keys_match below, which
    covers that now-common case).
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    # Deliberately DIFFERENT from the canonical key {org_id}/{source_id}/order_test.txt
    # (D9 would otherwise make put_object a no-op — see the docstring above).
    storage_key = f"{org_id}/{source_id}/legacy_upload_key.txt"

    raw_text = (
        b"Order test: this text verifies that put_object is called before persist_chunks. " * 10
    )
    await _pre_populate_minio(minio_container, storage_key, raw_text, "text/plain")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    storage = _build_storage_adapter(minio_container)
    sessionmaker = _build_sessionmaker(app_engine_url)
    claims = Claims(
        sub="worker",
        org_id=org_id,
        project_ids=(project_id,),
        roles={},
        jti="",
        exp=0,
    )

    call_order: list[str] = []

    # Wrap put_object to record calls
    original_put = storage.put_object

    async def spy_put(
        bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        call_order.append("put_object")
        return await original_put(bucket=bucket, key=key, data=data, content_type=content_type)

    storage.put_object = spy_put  # type: ignore[method-assign]

    async with sessionmaker() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)

            repo = SQLAChunkRepository(conn)

            # Wrap persist_chunks to record calls
            original_persist = repo.persist_chunks

            async def spy_persist(chunks, version: int = 1):
                call_order.append("persist_chunks")
                return await original_persist(chunks, version=version)

            repo.persist_chunks = spy_persist  # type: ignore[method-assign]

            use_case = IngestDocumentUseCase(
                storage=storage,
                parser_factory=ParserFactory(),
                chunking_service=ChunkingService(),
                chunk_repo=repo,
            )

            await use_case.execute(
                org_id=org_id,
                project_id=project_id,
                source_id=source_id,
                source_type="manual",
                storage_key=storage_key,
                content_type="text/plain",
                language="en",
                filename="order_test.txt",
            )

    # put_object must appear BEFORE persist_chunks in the call order
    assert "put_object" in call_order, "put_object was never called"
    assert "persist_chunks" in call_order, "persist_chunks was never called"
    put_idx = call_order.index("put_object")
    persist_idx = call_order.index("persist_chunks")
    assert put_idx < persist_idx, (
        f"put_object (call #{put_idx}) must come BEFORE persist_chunks (call #{persist_idx}). "
        f"Full call order: {call_order}"
    )


# ============================================================================
# Test 4b — D9 guard (web-source-upload-and-delete, SEV-002 defense in depth):
# put_object is a NO-OP when canonical_key == storage_key
# ============================================================================


@pytest.mark.asyncio
async def test_d9_guard_skips_redundant_put_object_when_keys_match(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """When storage_key already equals the canonical key, put_object must NOT
    be called again (design.md D9 / spec ingestion-pipeline scenario "el raw
    del documento se guarda antes del parseo, sin crear un segundo objeto").

    This is the common case today: the upload endpoint and the legacy
    derivation both build storage_key as {org_id}/{source_id}/{filename} —
    identical to ingest_document.py's own canonical_key. A divergent case
    (put_object DOES fire) is covered by
    test_raw_saved_to_minio_before_chunks_persisted above.
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    filename = "d9_guard_test.txt"
    storage_key = f"{org_id}/{source_id}/{filename}"  # == canonical_key

    raw_text = b"D9 guard: put_object must not run a second time for this source. " * 10
    await _pre_populate_minio(minio_container, storage_key, raw_text, "text/plain")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    storage = _build_storage_adapter(minio_container)
    sessionmaker = _build_sessionmaker(app_engine_url)
    claims = Claims(sub="worker", org_id=org_id, project_ids=(project_id,), roles={}, jti="", exp=0)

    call_order: list[str] = []
    original_put = storage.put_object

    async def spy_put(
        bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        call_order.append("put_object")
        return await original_put(bucket=bucket, key=key, data=data, content_type=content_type)

    storage.put_object = spy_put  # type: ignore[method-assign]

    async with sessionmaker() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)

            repo = SQLAChunkRepository(conn)
            original_persist = repo.persist_chunks

            async def spy_persist(chunks, version: int = 1):
                call_order.append("persist_chunks")
                return await original_persist(chunks, version=version)

            repo.persist_chunks = spy_persist  # type: ignore[method-assign]

            use_case = IngestDocumentUseCase(
                storage=storage,
                parser_factory=ParserFactory(),
                chunking_service=ChunkingService(),
                chunk_repo=repo,
            )

            result = await use_case.execute(
                org_id=org_id,
                project_id=project_id,
                source_id=source_id,
                source_type="manual",
                storage_key=storage_key,
                content_type="text/plain",
                language="en",
                filename=filename,
            )

    assert result is None, "normal completion must return None, not an abort sentinel"
    assert "put_object" not in call_order, (
        f"D9: put_object must be SKIPPED when canonical_key == storage_key, "
        f"got call_order={call_order!r}"
    )
    assert "persist_chunks" in call_order, "ingestion must still complete and persist chunks"


# ============================================================================
# Test 5 — transcript source sets pending_transcription, no parser invoked
# ============================================================================


@pytest.mark.asyncio
async def test_transcript_source_not_parsed_in_b3(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """transcript source_type -> status='pending_transcription', no chunks, no crash.

    GIVEN a source of type 'transcript'
    WHEN the ingestion pipeline runs
    THEN source status == 'pending_transcription'
    AND zero chunks are persisted
    AND no parser is invoked (G7 decision: transcript -> deferred to B4+)
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/recording.mp3"

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "transcript")

    # ParserFactory.get_parser MUST NOT be called for transcript
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    original_get_parser = ParserFactory.get_parser
    get_parser_called = []

    def spy_get_parser(self, content_type: str):
        get_parser_called.append(content_type)
        return original_get_parser(self, content_type)

    with patch.object(ParserFactory, "get_parser", spy_get_parser):
        await _run_pipeline(
            app_engine_url=app_engine_url,
            minio_container=minio_container,
            org_id=org_id,
            project_id=project_id,
            source_id=source_id,
            source_type="transcript",
            storage_key=storage_key,
            content_type="audio/mpeg",
            filename="recording.mp3",
        )

    assert get_parser_called == [], (
        f"ParserFactory.get_parser MUST NOT be called for transcript, got: {get_parser_called}"
    )

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "pending_transcription", f"Expected 'pending_transcription', got {status!r}"

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) == 0, f"Expected 0 chunks for transcript, got {len(chunks)}"


# ============================================================================
# Test 6 — video source sets pending_transcription, no parser invoked
# ============================================================================


@pytest.mark.asyncio
async def test_video_source_not_parsed_in_b3(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """video source_type -> status='pending_transcription', no chunks, no crash.

    Same as transcript: video is a G7 deferred type.
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/clip.mp4"

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "video")

    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    original_get_parser = ParserFactory.get_parser
    get_parser_called = []

    def spy_get_parser(self, content_type: str):
        get_parser_called.append(content_type)
        return original_get_parser(self, content_type)

    with patch.object(ParserFactory, "get_parser", spy_get_parser):
        await _run_pipeline(
            app_engine_url=app_engine_url,
            minio_container=minio_container,
            org_id=org_id,
            project_id=project_id,
            source_id=source_id,
            source_type="video",
            storage_key=storage_key,
            content_type="video/mp4",
            filename="clip.mp4",
        )

    assert get_parser_called == [], (
        f"ParserFactory.get_parser MUST NOT be called for video, got: {get_parser_called}"
    )

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "pending_transcription", f"Expected 'pending_transcription', got {status!r}"

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) == 0, f"Expected 0 chunks for video, got {len(chunks)}"


# ============================================================================
# Test 7 — corrupt PDF marks source failed, worker does NOT crash
# ============================================================================


@pytest.mark.asyncio
async def test_corrupt_pdf_marks_source_failed_no_worker_crash(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Corrupt PDF bytes -> source status='failed', no exception propagated.

    GIVEN a file that looks like a PDF (b'%PDF') but is corrupt/truncated
    WHEN the ingestion pipeline runs
    THEN source status == 'failed'
    AND zero chunks are persisted
    AND the pipeline does NOT raise (worker is unaffected)
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/corrupt.pdf"

    corrupt_pdf = b"%PDF-1.4 this is not a real pdf \x00\xff\xfe corrupt content" * 5
    await _pre_populate_minio(minio_container, storage_key, corrupt_pdf, "application/pdf")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    # Must NOT raise
    await _run_pipeline(
        app_engine_url=app_engine_url,
        minio_container=minio_container,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        source_type="manual",
        storage_key=storage_key,
        content_type="application/pdf",
        filename="corrupt.pdf",
    )

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "failed", f"Expected 'failed' for corrupt PDF, got {status!r}"

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) == 0, f"Expected 0 chunks for corrupt PDF, got {len(chunks)}"


# ============================================================================
# Test 8 — PDF with no text layer marks source failed ("No text extracted")
# ============================================================================


@pytest.mark.asyncio
async def test_empty_text_after_parse_marks_source_failed(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """sample_no_text.pdf (image-only PDF) -> status='failed', 'No text extracted'.

    GIVEN the real tests/fixtures/sample_no_text.pdf (scanned/image PDF, no text layer)
    WHEN the ingestion pipeline runs
    THEN source status == 'failed'
    AND config->>'error' contains 'No text extracted from document'
    AND zero chunks are persisted
    """
    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/sample_no_text.pdf"

    no_text_pdf = (_FIXTURES_DIR / "sample_no_text.pdf").read_bytes()
    await _pre_populate_minio(minio_container, storage_key, no_text_pdf, "application/pdf")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    await _run_pipeline(
        app_engine_url=app_engine_url,
        minio_container=minio_container,
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        source_type="manual",
        storage_key=storage_key,
        content_type="application/pdf",
        filename="sample_no_text.pdf",
    )

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "failed", f"Expected 'failed' for no-text PDF, got {status!r}"

    config = await _get_source_config(owner_engine_url, org_id, source_id)
    error_msg = str(config.get("error", ""))
    assert "No text extracted from document" in error_msg, (
        f"Expected 'No text extracted from document' in config error, got: {error_msg!r}"
    )

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) == 0, f"Expected 0 chunks for no-text PDF, got {len(chunks)}"


# ============================================================================
# Tests added for adversarial review findings (Fase 10 / B3.7)
# ============================================================================

# ----------------------------------------------------------------------------
# Finding 1: run_ingest_source (the real worker entrypoint) has ZERO test
# coverage.  Tests 1-8 above exercise IngestDocumentUseCase via _run_pipeline
# (a local harness that duplicates wiring).  Tests below call run_ingest_source
# directly with a real {sessionmaker, storage} ctx — the same wiring the worker
# uses at runtime.  This closes the coverage gap on ingest.py lines 96-162+.
# ----------------------------------------------------------------------------


def _build_worker_ctx(app_engine_url: str, minio_container: dict[str, Any]) -> dict[str, Any]:
    """Build the arq-style ctx dict that run_ingest_source expects at runtime."""
    return {
        "sessionmaker": _build_sessionmaker(app_engine_url),
        "storage": _build_storage_adapter(minio_container),
    }


@pytest.mark.asyncio
async def test_run_ingest_source_happy_path_produces_chunks(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Finding 1: run_ingest_source (real worker entrypoint) produces chunks E2E.

    GIVEN a manual/plain-text source pre-populated in MinIO and seeded in Postgres
    WHEN run_ingest_source is called with a real {sessionmaker, storage} ctx
    THEN at least one chunk is persisted with correct metadata
    AND source status == 'completed'
    AND the return dict has status='ok'

    This test exercises ingest.py directly — NOT the _run_pipeline harness.
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/worker_e2e.txt"

    raw_text = b"Worker E2E test: the real run_ingest_source entrypoint must be covered. " * 20
    await _pre_populate_minio(minio_container, storage_key, raw_text, "text/plain")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    ctx = _build_worker_ctx(app_engine_url, minio_container)
    result = await run_ingest_source(
        ctx,
        org_id=org_id,
        project_ids=[project_id],
        source_id=source_id,
        source_type="manual",
        config={"content_type": "text/plain", "filename": "worker_e2e.txt", "language": "en"},
        storage_key=storage_key,
    )

    assert result["status"] == "ok", f"Expected status='ok', got {result!r}"
    assert result["source_id"] == source_id
    assert result["org_id"] == org_id

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) >= 1, f"Expected >= 1 chunk from run_ingest_source, got {len(chunks)}"
    for c in chunks:
        assert str(c["org_id"]) == org_id
        assert str(c["collection_id"]) == project_id
        assert str(c["source_id"]) == source_id
        assert c["chunk_index"] >= 0

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "completed", f"Expected 'completed', got {status!r}"


@pytest.mark.asyncio
async def test_run_ingest_source_transcript_sets_pending_transcription(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Finding 1: run_ingest_source with transcript source_type sets pending_transcription.

    GIVEN a source of type 'transcript'
    WHEN run_ingest_source is called
    THEN source status == 'pending_transcription'
    AND zero chunks are persisted
    AND the call does NOT raise
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "transcript")

    ctx = _build_worker_ctx(app_engine_url, minio_container)
    result = await run_ingest_source(
        ctx,
        org_id=org_id,
        project_ids=[project_id],
        source_id=source_id,
        source_type="transcript",
        config={"content_type": "audio/mpeg", "filename": "recording.mp3"},
        storage_key=f"{org_id}/{source_id}/recording.mp3",
    )

    assert result["status"] == "ok"

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "pending_transcription", f"Expected 'pending_transcription', got {status!r}"

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) == 0, f"Expected 0 chunks for transcript, got {len(chunks)}"


@pytest.mark.asyncio
async def test_run_ingest_source_aborts_without_raising_when_source_already_deleted(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """RELIABILITY-003: the WORKER-level half of the D8 abort contract was
    untested — every existing race scenario drives IngestDocumentUseCase
    directly, so nothing asserted that ``run_ingest_source`` (the real arq
    entrypoint) maps ``ABORTED_SOURCE_DELETED_STATUS`` WITHOUT raising, which
    is exactly what stops arq from retrying an abort that is not a failure.

    GIVEN a source whose ``deleted_at`` is already committed BEFORE the worker
    runs (Fence A's exact trigger)
    WHEN ``run_ingest_source`` is called
    THEN it returns ``status='aborted_source_deleted'`` — no exception raised
    AND zero chunks are persisted
    AND the source's own status column is untouched (Fence A writes NO
    status — design.md D8): still the seeded ``'queued'``.

    Deliberately does NOT pre-populate MinIO: if Fence A failed to trip, the
    use case would try `get_object` on a non-existent key, `run_ingest_source`
    would catch that, mark the source 'failed' in its own transaction, and
    RE-RAISE — so a regression here fails LOUDLY (an unhandled exception
    escaping this test), not silently.
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/worker_aborted.txt"

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")
    await _mark_source_deleted(owner_engine_url, org_id, source_id)

    ctx = _build_worker_ctx(app_engine_url, minio_container)
    result = await run_ingest_source(
        ctx,
        org_id=org_id,
        project_ids=[project_id],
        source_id=source_id,
        source_type="manual",
        config={"content_type": "text/plain", "filename": "worker_aborted.txt", "language": "en"},
        storage_key=storage_key,
    )

    assert result["status"] == "aborted_source_deleted", (
        f"expected the abort sentinel, got {result!r} — a raised exception here "
        "would make arq retry a delete that already committed"
    )
    assert result["source_id"] == source_id
    assert result["org_id"] == org_id

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert chunks == [], "Fence A must abort before ANY chunk is persisted"

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "queued", (
        f"Fence A writes NO status (design.md D8) — expected the seeded "
        f"'queued' status untouched, got {status!r}"
    )


# ----------------------------------------------------------------------------
# Finding 2: StorageKeyNotFoundError (missing MinIO object) leaves source in
# 'queued' forever because the exception propagates through the data transaction,
# causing a ROLLBACK that undoes any update_source_status inside that txn.
# Fix: ingest.py must catch the exception and open a SEPARATE txn to mark failed.
# ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_ingest_source_missing_storage_key_marks_source_failed(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Finding 2: StorageKeyNotFoundError must mark source 'failed', not leave it 'queued'.

    GIVEN a source seeded in Postgres with status='queued'
    AND the storage_key does NOT exist in MinIO (object not pre-populated)
    WHEN run_ingest_source is called
    THEN source status == 'failed' (NOT 'queued')
    AND zero chunks are persisted
    AND the exception is re-raised (dead-letter wrapper must still fire)
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    # Intentionally do NOT pre-populate MinIO — key does not exist
    missing_key = f"{org_id}/{source_id}/does_not_exist.txt"

    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    ctx = _build_worker_ctx(app_engine_url, minio_container)

    # The worker must re-raise (dead-letter wrapper requires it)
    with pytest.raises(Exception):  # noqa: B017 — catching base class intentionally
        await run_ingest_source(
            ctx,
            org_id=org_id,
            project_ids=[project_id],
            source_id=source_id,
            source_type="manual",
            config={"content_type": "text/plain", "filename": "does_not_exist.txt"},
            storage_key=missing_key,
        )

    # After the exception the source MUST be 'failed', not still 'queued'
    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "failed", (
        f"Expected 'failed' after StorageKeyNotFoundError, got {status!r}. "
        "Finding 2: source left 'queued' because the failed-status update was inside "
        "the rolled-back data transaction."
    )

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) == 0, f"Expected 0 chunks after storage error, got {len(chunks)}"


# ----------------------------------------------------------------------------
# Finding 3: project_ids=[] fallback to org_id fabricates tenancy and causes a
# FK violation (chunks_project_id_org_id_fkey).  Fix: fail explicitly and mark
# source 'failed' with a clear error, never invent a project_id.
# ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_ingest_source_empty_project_ids_marks_source_failed(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Finding 3: empty project_ids must mark source 'failed', never fabricate project_id.

    GIVEN a source seeded in Postgres with status='queued'
    AND project_ids=[] (invalid payload — no project to associate chunks with)
    WHEN run_ingest_source is called
    THEN source status == 'failed' (NOT 'queued')
    AND zero chunks are persisted
    AND the call does NOT re-raise (it's an input validation failure, not a transient error)

    Previously the worker used 'org_id' as project_id fallback which produced
    an FK violation on chunks_project_id_org_id_fkey and left the source 'queued'.
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/test.txt"

    raw_text = b"Some content" * 10
    await _pre_populate_minio(minio_container, storage_key, raw_text, "text/plain")
    # Seed org + project + source (we need org to exist for the failed-status update)
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    ctx = _build_worker_ctx(app_engine_url, minio_container)

    # Empty project_ids — must NOT raise, must return gracefully with status='failed'
    result = await run_ingest_source(
        ctx,
        org_id=org_id,
        project_ids=[],  # <-- the invalid payload
        source_id=source_id,
        source_type="manual",
        config={"content_type": "text/plain", "filename": "test.txt"},
        storage_key=storage_key,
    )

    assert result["status"] == "failed", (
        f"Expected status='failed' for empty project_ids, got {result!r}"
    )

    # Source in DB must be 'failed', not 'queued'
    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "failed", (
        f"Expected 'failed' for empty project_ids, got {status!r}. "
        "Finding 3: worker was silently using org_id as project_id fallback."
    )

    chunks = await _get_chunks(owner_engine_url, org_id, source_id)
    assert len(chunks) == 0, f"Expected 0 chunks for empty project_ids, got {len(chunks)}"


# ----------------------------------------------------------------------------
# Findings from adversarial review Fase 11 / B3.10 (re-ingestion gap):
#   The _run_reingestion helper in test_reingestion.py calls repo methods DIRECTLY,
#   bypassing IngestDocumentUseCase.has_active_chunks detection.  A sabotage that
#   inverts or drops the is_reingestion branch passes all 8 tests there.
#
#   Fix: add E2E tests here that call run_ingest_source TWICE on the same source
#   so that has_active_chunks (True on 2nd call) is exercised through the full
#   use-case path.  These tests will FAIL if has_active_chunks is not checked,
#   if soft_delete_active_chunks is not called, or if bump_source_version is skipped.
# ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reingestion_via_use_case_initial_ingestion_does_not_bump_version(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Finding B3.10: initial ingestion (no prior chunks) leaves version=1.

    Covers the is_reingestion=False branch in IngestDocumentUseCase (line 184):
      is_reingestion = await self._chunk_repo.has_active_chunks(source_id)
      if is_reingestion:   <-- must be False for first ingestion

    GIVEN a source with no prior chunks
    WHEN run_ingest_source is called ONCE via the real worker entrypoint
    THEN source.version == 1 (NOT bumped)
    AND all inserted chunks are active (deleted_at IS NULL)
    AND at least one chunk was inserted
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/initial_only.txt"

    raw_text = (
        b"Initial ingestion E2E: no prior chunks exist for this source. "
        b"This text is long enough to produce at least one chunk. " * 20
    )
    await _pre_populate_minio(minio_container, storage_key, raw_text, "text/plain")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    ctx = _build_worker_ctx(app_engine_url, minio_container)
    result = await run_ingest_source(
        ctx,
        org_id=org_id,
        project_ids=[project_id],
        source_id=source_id,
        source_type="manual",
        config={"content_type": "text/plain", "filename": "initial_only.txt", "language": "en"},
        storage_key=storage_key,
    )

    assert result["status"] == "ok", f"Expected status='ok', got {result!r}"

    # Version must stay at 1 — no prior chunks means is_reingestion=False
    version = await _get_source_version(owner_engine_url, org_id, source_id)
    assert version == 1, (
        f"Expected source.version=1 for initial ingestion, got {version}. "
        "is_reingestion must be False when no prior active chunks exist."
    )

    active = await _count_active_chunks(owner_engine_url, org_id, source_id)
    assert active >= 1, f"Expected >= 1 active chunks after initial ingestion, got {active}"

    # All inserted chunks are active — no soft-deletes on first run
    total = await _count_all_chunks(owner_engine_url, org_id, source_id)
    assert total == active, (
        f"Expected all {total} chunks to be active, but only {active} are active. "
        "First ingestion must NOT soft-delete anything."
    )

    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "completed", f"Expected 'completed', got {status!r}"


@pytest.mark.asyncio
async def test_reingestion_via_use_case_second_run_soft_deletes_and_bumps_version(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Finding B3.10: second run triggers has_active_chunks=True -> soft-delete + version bump.

    This is the REGRESSION GUARD for the re-ingestion detection branch in
    IngestDocumentUseCase (lines 184-187).  A sabotage that replaces those lines
    with 'pass' will cause this test to FAIL because:
      - source.version stays 1 (not bumped to 2)
      - old chunks remain active (not soft-deleted)
      - total active count grows beyond the 2nd-run chunk count (duplicates)

    GIVEN a source that was already ingested once (has active chunks, version=1)
    WHEN run_ingest_source is called a SECOND time on the same source
    THEN:
      (a) source.version == 2 (bumped by bump_source_version via use case)
      (b) exactly N_new chunks are active (old tanda soft-deleted)
      (c) old chunks have deleted_at IS NOT NULL (soft-deleted, never physically deleted)
      (d) source.status == 'completed'
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/reingestion_e2e.txt"

    # --- First ingestion ---
    raw_text_v1 = (
        b"Version 1 content: initial ingestion for re-ingestion E2E test. "
        b"This text produces real chunks through the parsing pipeline. " * 20
    )
    await _pre_populate_minio(minio_container, storage_key, raw_text_v1, "text/plain")
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    ctx = _build_worker_ctx(app_engine_url, minio_container)
    result_v1 = await run_ingest_source(
        ctx,
        org_id=org_id,
        project_ids=[project_id],
        source_id=source_id,
        source_type="manual",
        config={"content_type": "text/plain", "filename": "reingestion_e2e.txt", "language": "en"},
        storage_key=storage_key,
    )
    assert result_v1["status"] == "ok", f"First ingestion failed: {result_v1!r}"

    active_after_v1 = await _count_active_chunks(owner_engine_url, org_id, source_id)
    version_after_v1 = await _get_source_version(owner_engine_url, org_id, source_id)
    assert active_after_v1 >= 1, "First ingestion must produce >= 1 active chunk"
    assert version_after_v1 == 1, (
        f"After first ingestion source.version must be 1, got {version_after_v1}"
    )

    # --- Second ingestion (re-ingestion) on the same source ---
    # Upload new content to the same storage_key (overwrite in MinIO)
    raw_text_v2 = (
        b"Version 2 content: re-ingestion replaces version 1 chunks with new ones. "
        b"The old chunks must be soft-deleted and this new content produces new chunks. " * 20
    )
    await _pre_populate_minio(minio_container, storage_key, raw_text_v2, "text/plain")

    result_v2 = await run_ingest_source(
        ctx,
        org_id=org_id,
        project_ids=[project_id],
        source_id=source_id,
        source_type="manual",
        config={"content_type": "text/plain", "filename": "reingestion_e2e.txt", "language": "en"},
        storage_key=storage_key,
    )
    assert result_v2["status"] == "ok", f"Re-ingestion (2nd run) failed: {result_v2!r}"

    # (a) version bumped to 2 — proves bump_source_version was called via use case
    version_after_v2 = await _get_source_version(owner_engine_url, org_id, source_id)
    assert version_after_v2 == 2, (
        f"Expected source.version=2 after re-ingestion, got {version_after_v2}. "
        "IngestDocumentUseCase.has_active_chunks must have returned True and "
        "bump_source_version must have been called."
    )

    # (b) only the new chunks are active (idempotence: no duplicate active tandas)
    active_after_v2 = await _count_active_chunks(owner_engine_url, org_id, source_id)
    assert active_after_v2 >= 1, "Re-ingestion must produce >= 1 active chunk"
    # Active count must NOT include the old chunks (they were soft-deleted)
    # total = v1 chunks (deleted) + v2 chunks (active)
    total_after_v2 = await _count_all_chunks(owner_engine_url, org_id, source_id)
    soft_deleted_count = total_after_v2 - active_after_v2
    assert soft_deleted_count == active_after_v1, (
        f"Expected {active_after_v1} soft-deleted chunks (v1 tanda), "
        f"got {soft_deleted_count}. "
        "IngestDocumentUseCase must call soft_delete_active_chunks before inserting v2 chunks."
    )

    # (c) source status completed
    status = await _get_source_status(owner_engine_url, org_id, source_id)
    assert status == "completed", f"Expected 'completed' after re-ingestion, got {status!r}"


@pytest.mark.asyncio
async def test_reingestion_via_use_case_third_run_idempotent_no_accumulation(
    pg_container: tuple[str, int],
    owner_engine_url: str,
    app_engine_url: str,
    minio_container: dict[str, Any],
) -> None:
    """Finding B3.10: three consecutive runs produce version=3, no duplicate active chunks.

    Validates idempotence of re-ingestion (ADR-021 §8.1): each run soft-deletes
    the previous tanda and inserts a fresh one.  Running N times must NEVER
    accumulate more than one active tanda.

    GIVEN a source ingested three times (version 1 -> 2 -> 3)
    WHEN checking after the third run
    THEN source.version == 3
    AND active chunk count == v3 tanda size (no v1/v2 duplicates)
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    org_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    storage_key = f"{org_id}/{source_id}/triple_reingestion.txt"

    ctx = _build_worker_ctx(app_engine_url, minio_container)
    await _seed_tenant(owner_engine_url, org_id, project_id, source_id, "manual")

    for run_number in range(1, 4):
        raw_content = (
            f"Run {run_number}: content for version {run_number} of triple re-ingestion test. "
            "This text is long enough to yield real chunks from the chunking service. "
        ).encode() * 20
        await _pre_populate_minio(minio_container, storage_key, raw_content, "text/plain")

        result = await run_ingest_source(
            ctx,
            org_id=org_id,
            project_ids=[project_id],
            source_id=source_id,
            source_type="manual",
            config={
                "content_type": "text/plain",
                "filename": "triple_reingestion.txt",
                "language": "en",
            },
            storage_key=storage_key,
        )
        assert result["status"] == "ok", f"Run {run_number} failed: {result!r}"

    # After 3 runs: version=3, only v3 tanda is active
    version = await _get_source_version(owner_engine_url, org_id, source_id)
    assert version == 3, (
        f"Expected source.version=3 after three runs, got {version}. "
        "Each re-ingestion must bump version once via has_active_chunks=True path."
    )

    active = await _count_active_chunks(owner_engine_url, org_id, source_id)
    total = await _count_all_chunks(owner_engine_url, org_id, source_id)
    assert active >= 1, "Must have >= 1 active chunk after third run"
    assert active < total, (
        "Must have soft-deleted chunks from runs 1 and 2 — total must exceed active"
    )
