"""Integration tests — embedding pipeline integration (Fase 6 / B4.7+B4.8).

Spec: embedding-pipeline-integration
Design: §6 (embed→persist→index dentro del try, D7/D8)
Tasks: 6.1 (RED), 6.2 (use-case GREEN), 6.3 (worker GREEN), 6.4 (E2E)

Covers:
  - test_ingestion_produces_chunks_with_1024_dim_embedding_in_pgvector
  - test_ingestion_indexes_chunks_in_opensearch_with_tenant_metadata
  - test_operation_order_embed_persist_index
  - test_b3_pipeline_unchanged_when_ports_are_none  (regression)
  - test_search_port_alone_indexes_without_embedding
  - test_embedding_port_alone_vectorizes_without_indexing
  - test_reingestion_new_chunks_get_embedding_not_null  (R2)
  - test_reingestion_only_new_chunks_indexed_in_opensearch
  - test_embed_insert_without_guc_returns_zero_rows  (R6)
  - test_embed_insert_with_guc_inserts_rows_correctly
  - test_embedded_chunks_isolated_cross_tenant
  - test_e2e_full_pipeline_embed_and_opensearch_with_testcontainers  (E2E)
  - test_wrong_embedding_dimension_from_ollama_marks_source_failed  (E2E)
  - test_ollama_timeout_marks_source_failed_and_rollbacks_txn  (E2E / D7)

STRICT TDD: tests written FIRST (RED), implementation follows (GREEN).

Containers:
  - Postgres: pgvector/pgvector:pg16, alembic upgrade head, mobeats_app role.
  - OpenSearch: opensearch_container fixture from conftest.py (module-scoped).
  - Ollama fake: minimal aiohttp HTTP stub OR pytest-httpx — for unit-style tests
    we use httpx_mock; for the E2E we spin an aiohttp server with a random port.

Run command (skip global addopts):
    TESTCONTAINERS_RYUK_DISABLED=true uv run pytest \\
        apps/backend/tests/integration/test_embedding_pipeline.py -v -o addopts=""
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Iterator
from datetime import UTC
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"

# Org IDs and project IDs for this module
_ORG_A = str(uuid.uuid4())
_ORG_B = str(uuid.uuid4())
_PROJECT_1 = str(uuid.uuid4())

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    last: Exception | None = None
    for _ in range(attempts):
        engine = create_async_engine(url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001
            last = exc
            await asyncio.sleep(delay)
        finally:
            await engine.dispose()
    raise RuntimeError(f"Postgres not connectable after {attempts} attempts: {last}")


# ---------------------------------------------------------------------------
# Module-scoped Postgres testcontainer (shared across all tests in this file)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container_b4() -> Iterator[tuple[str, int]]:
    """Start Postgres + pgvector, run alembic upgrade head, yield (host, port)."""
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        container = (
            DockerContainer(_PG_IMAGE)
            .with_exposed_ports(5432)
            .with_env("POSTGRES_USER", _OWNER_USER)
            .with_env("POSTGRES_PASSWORD", _OWNER_PASSWORD)
            .with_env("POSTGRES_DB", _DB_NAME)
        )
        container.start()
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    try:
        wait_for_logs(container, r"database system is ready to accept connections", timeout=60)
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(5432))

        owner_url = _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)
        asyncio.run(_connect_with_retry(owner_url))

        env = {**os.environ, "DATABASE_URL": owner_url}
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(_BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            pytest.fail(
                f"alembic upgrade head failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
            )

        asyncio.run(_seed_base_tenants(owner_url))

        yield host, port
    finally:
        container.stop()


@pytest.fixture(scope="module")
def owner_url(pg_container_b4: tuple[str, int]) -> str:
    host, port = pg_container_b4
    return _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)


@pytest.fixture(scope="module")
def app_url(pg_container_b4: tuple[str, int]) -> str:
    host, port = pg_container_b4
    return _async_url(host, port, _APP_USER, _APP_PASSWORD)


# ---------------------------------------------------------------------------
# DB seeding helpers
# ---------------------------------------------------------------------------


async def _seed_base_tenants(owner_url: str) -> None:
    """Insert org-A, org-B, project-1 for shared use."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": _ORG_A},
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": _ORG_A, "n": "B4 Org A"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": _PROJECT_1, "org": _ORG_A, "n": "B4 Project 1"},
            )
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": _ORG_B},
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": _ORG_B, "n": "B4 Org B"},
            )
    finally:
        await engine.dispose()


async def _seed_source(
    owner_url: str,
    org_id: str,
    project_id: str,
    source_id: str,
    source_type: str = "manual",
    status: str = "queued",
) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, project_id, name, source_type, status) "
                    "VALUES (:id, :org, :proj, :name, :stype, :status) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {
                    "id": source_id,
                    "org": org_id,
                    "proj": project_id,
                    "name": "B4 Test Source",
                    "stype": source_type,
                    "status": status,
                },
            )
    finally:
        await engine.dispose()


async def _get_chunks_with_embeddings(
    owner_url: str, org_id: str, source_id: str
) -> list[dict[str, Any]]:
    """Fetch active chunks (deleted_at IS NULL) for a source, including embedding info."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            rows = (
                await conn.execute(
                    sa.text(
                        "SELECT id, org_id, project_id, source_id, chunk_index, language, "
                        "embedding IS NOT NULL AS has_embedding, "
                        "vector_dims(embedding) AS embedding_dim, "
                        "version "
                        "FROM chunks WHERE source_id = :sid AND deleted_at IS NULL "
                        "ORDER BY chunk_index"
                    ),
                    {"sid": source_id},
                )
            ).fetchall()
            return [dict(r._mapping) for r in rows]
    finally:
        await engine.dispose()


async def _count_chunks_app_user(app_url: str, querying_org_id: str, source_id: str) -> int:
    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": querying_org_id},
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


async def _get_source_status(owner_url: str, org_id: str, source_id: str) -> str:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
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


# ---------------------------------------------------------------------------
# Worker ctx builder
# ---------------------------------------------------------------------------


def _build_worker_ctx_no_storage(app_url: str) -> dict[str, Any]:
    """Build ctx with a real sessionmaker but a mock storage (avoids MinIO)."""
    from unittest.mock import AsyncMock

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = create_async_engine(app_url, pool_pre_ping=True)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    # Mock storage: returns raw bytes for any get_object call.
    mock_storage = AsyncMock()
    mock_storage.get_object = AsyncMock(
        return_value=b"This is a test document for embedding pipeline B4 integration."
    )
    mock_storage.put_object = AsyncMock(return_value=None)

    return {"sessionmaker": sm, "storage": mock_storage, "_engine": engine}


async def _dispose_ctx_engine(ctx: dict[str, Any]) -> None:
    eng = ctx.get("_engine")
    if eng is not None:
        await eng.dispose()


# ---------------------------------------------------------------------------
# Minimal Ollama fake HTTP server (stdlib only — no aiohttp dep)
# ---------------------------------------------------------------------------


class _OllamaFakeHandler(BaseHTTPRequestHandler):
    """Minimal HTTP handler implementing POST /api/embed with 1024-dim response."""

    _dim: int = 1024  # class-level, overridden per fixture instance
    _delay_s: float = 0.0  # optional artificial delay

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass  # silence server log in test output

    def do_POST(self) -> None:  # noqa: N802
        content_length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(content_length)) if content_length else {}

        if self._delay_s > 0:
            time.sleep(self._delay_s)

        inputs = body.get("input", [])
        if isinstance(inputs, str):
            inputs = [inputs]
        n = max(len(inputs), 1)

        response_body = json.dumps({"embeddings": [[0.1] * self._dim for _ in range(n)]}).encode()

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_body)))
        self.end_headers()
        self.wfile.write(response_body)


def _make_fake_ollama_server(dim: int = 1024, delay_s: float = 0.0) -> tuple[HTTPServer, str]:
    """Create and start a minimal Ollama fake HTTP server. Returns (server, base_url)."""

    class _Handler(_OllamaFakeHandler):
        _dim = dim
        _delay_s = delay_s

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


# ---------------------------------------------------------------------------
# Requirement: integracion-embed-index-en-use-case
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ingestion_produces_chunks_with_1024_dim_embedding_in_pgvector(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN Ollama fake + both ports inyectados WHEN ingest THEN chunks have embedding 1024."""

    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import OllamaEmbeddingAdapter
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    server, ollama_url = _make_fake_ollama_server(dim=1024)
    try:
        ctx = _build_worker_ctx_no_storage(app_url)
        try:
            embedding_port = OllamaEmbeddingAdapter(
                base_url=ollama_url, model="bge-m3", timeout_s=10.0
            )
            search_port = OpenSearchSearchAdapter(base_url=opensearch_container["url"])
            claims = Claims(
                sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0
            )

            async with ctx["sessionmaker"]() as session:
                async with session.begin():
                    conn = await session.connection()
                    await set_tenant_guc(conn, claims)
                    repo = SQLAChunkRepository(conn)
                    use_case = IngestDocumentUseCase(
                        storage=ctx["storage"],
                        parser_factory=ParserFactory(),
                        chunking_service=ChunkingService(),
                        chunk_repo=repo,
                        embedding_port=embedding_port,
                        search_port=search_port,
                    )
                    await use_case.execute(
                        org_id=_ORG_A,
                        project_id=_PROJECT_1,
                        source_id=source_id,
                        source_type="manual",
                        storage_key=f"{_ORG_A}/{source_id}/doc.txt",
                        content_type="text/plain",
                        language="en",
                        filename="doc.txt",
                    )
        finally:
            await _dispose_ctx_engine(ctx)
    finally:
        server.shutdown()

    chunks = await _get_chunks_with_embeddings(owner_url, _ORG_A, source_id)
    assert len(chunks) >= 1, f"Expected >= 1 chunk, got {len(chunks)}"
    for c in chunks:
        assert c["has_embedding"] is True, f"chunk {c['chunk_index']} has NULL embedding"
        assert c["embedding_dim"] == 1024, (
            f"chunk {c['chunk_index']} has dim={c['embedding_dim']}, expected 1024"
        )


@pytest.mark.asyncio
async def test_ingestion_indexes_chunks_in_opensearch_with_tenant_metadata(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN both ports inyectados WHEN ingest THEN OpenSearch has docs with tenant metadata."""

    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import OllamaEmbeddingAdapter
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    server, ollama_url = _make_fake_ollama_server(dim=1024)
    try:
        ctx = _build_worker_ctx_no_storage(app_url)
        try:
            embedding_port = OllamaEmbeddingAdapter(
                base_url=ollama_url, model="bge-m3", timeout_s=10.0
            )
            search_port = OpenSearchSearchAdapter(base_url=opensearch_container["url"])
            claims = Claims(
                sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0
            )

            async with ctx["sessionmaker"]() as session:
                async with session.begin():
                    conn = await session.connection()
                    await set_tenant_guc(conn, claims)
                    repo = SQLAChunkRepository(conn)
                    use_case = IngestDocumentUseCase(
                        storage=ctx["storage"],
                        parser_factory=ParserFactory(),
                        chunking_service=ChunkingService(),
                        chunk_repo=repo,
                        embedding_port=embedding_port,
                        search_port=search_port,
                    )
                    await use_case.execute(
                        org_id=_ORG_A,
                        project_id=_PROJECT_1,
                        source_id=source_id,
                        source_type="manual",
                        storage_key=f"{_ORG_A}/{source_id}/doc.txt",
                        content_type="text/plain",
                        language="en",
                        filename="doc.txt",
                    )
        finally:
            await _dispose_ctx_engine(ctx)
    finally:
        server.shutdown()

    # Verify in OpenSearch — flush + search
    from opensearchpy import AsyncOpenSearch

    client = AsyncOpenSearch(
        hosts=[opensearch_container["url"]],
        http_auth=None,
        use_ssl=False,
        verify_certs=False,
    )
    try:
        await client.indices.refresh(index="mobeats-kb-chunks")
        result = await client.search(
            index="mobeats-kb-chunks",
            body={"query": {"term": {"source_id": source_id}}, "size": 20},
        )
        hits = result["hits"]["hits"]
    finally:
        await client.close()

    assert len(hits) >= 1, (
        f"Expected >= 1 doc in OpenSearch for source {source_id}, got {len(hits)}"
    )
    for hit in hits:
        src = hit["_source"]
        assert src.get("org_id") == _ORG_A, f"org_id mismatch: {src.get('org_id')}"
        assert src.get("project_id") == _PROJECT_1, f"project_id mismatch: {src.get('project_id')}"
        assert src.get("source_id") == source_id, f"source_id mismatch: {src.get('source_id')}"
        assert "text" in src, "doc must have 'text' field"
        assert "language" in src, "doc must have 'language' field"
        assert "chunk_index" in src, "doc must have 'chunk_index' field"


@pytest.mark.asyncio
async def test_operation_order_embed_persist_index(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN both ports inyectados WHEN ingest fails on embed THEN persist is NOT called."""
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.adapters.embedding.exceptions import EmbeddingConnectionError
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    # Embedding port that ALWAYS fails
    failing_embed_port = AsyncMock()
    failing_embed_port.embed_batch = AsyncMock(
        side_effect=EmbeddingConnectionError("Ollama unavailable — test")
    )

    search_port = OpenSearchSearchAdapter(base_url=opensearch_container["url"])

    ctx = _build_worker_ctx_no_storage(app_url)
    try:
        claims = Claims(
            sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0
        )

        with pytest.raises(EmbeddingConnectionError):
            async with ctx["sessionmaker"]() as session:
                async with session.begin():
                    conn = await session.connection()
                    await set_tenant_guc(conn, claims)
                    repo = SQLAChunkRepository(conn)
                    use_case = IngestDocumentUseCase(
                        storage=ctx["storage"],
                        parser_factory=ParserFactory(),
                        chunking_service=ChunkingService(),
                        chunk_repo=repo,
                        embedding_port=failing_embed_port,
                        search_port=search_port,
                    )
                    await use_case.execute(
                        org_id=_ORG_A,
                        project_id=_PROJECT_1,
                        source_id=source_id,
                        source_type="manual",
                        storage_key=f"{_ORG_A}/{source_id}/doc.txt",
                        content_type="text/plain",
                        language="en",
                        filename="doc.txt",
                    )
    finally:
        await _dispose_ctx_engine(ctx)

    # No chunks should be in DB (txn was rolled back on embed failure)
    count = await _count_chunks_app_user(app_url, _ORG_A, source_id)
    assert count == 0, f"embed_batch failed — persist_chunks must NOT run. Got {count} chunks."


@pytest.mark.asyncio
async def test_embed_runs_inside_worker_transaction_d7() -> None:
    """D7/D8: call ORDER is embed -> persist -> delete_by_term -> index (spy-verified).

    The anti-theater check the spec scenario `test_embed_runs_inside_worker_transaction_d7`
    requires: embed_batch runs BEFORE persist_chunks (D7), and the OpenSearch writes run
    AFTER persist_chunks (D8). Pure unit test with spies on the ports — no testcontainers,
    so it asserts the orchestration order directly rather than inferring it.
    """
    from unittest.mock import AsyncMock

    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.domain.value_objects.embedding import Embedding

    calls: list[str] = []

    storage = AsyncMock()
    storage.get_object = AsyncMock(return_value=b"raw")
    storage.put_object = AsyncMock()

    parser = MagicMock()
    parser.parse = MagicMock(return_value="extracted text")
    parser_factory = MagicMock()
    parser_factory.get_parser = MagicMock(return_value=parser)

    chunking = MagicMock()
    chunking.chunk = MagicMock(return_value=["only chunk"])

    repo = AsyncMock()
    repo.has_active_chunks = AsyncMock(return_value=False)
    repo.get_source_version = AsyncMock(return_value=1)
    repo.persist_chunks = AsyncMock(side_effect=lambda *a, **k: calls.append("persist"))
    repo.update_source_status = AsyncMock()

    async def _embed(texts: list[str]) -> list[Embedding]:
        calls.append("embed")
        return [Embedding(values=tuple([0.1] * 1024), model="bge-m3") for _ in texts]

    embedding_port = AsyncMock()
    embedding_port.embed_batch = AsyncMock(side_effect=_embed)

    search_port = AsyncMock()
    search_port.delete_by_term = AsyncMock(
        side_effect=lambda *a, **k: calls.append("delete_by_term") or 0
    )
    search_port.index = AsyncMock(side_effect=lambda *a, **k: calls.append("index"))

    use_case = IngestDocumentUseCase(
        storage=storage,
        parser_factory=parser_factory,
        chunking_service=chunking,
        chunk_repo=repo,
        embedding_port=embedding_port,
        search_port=search_port,
    )
    await use_case.execute(
        org_id=str(uuid.uuid4()),
        project_id=str(uuid.uuid4()),
        source_id=str(uuid.uuid4()),
        source_type="manual",
        storage_key="key/doc.txt",
        content_type="text/plain",
        language="en",
        filename="doc.txt",
    )

    # D7: embed BEFORE persist. D8: OpenSearch writes (delete_by_term then index) AFTER persist.
    assert calls == ["embed", "persist", "delete_by_term", "index"], (
        f"D7/D8 order must be embed -> persist -> delete_by_term -> index, got {calls}"
    )


# ---------------------------------------------------------------------------
# Requirement: regresion-b3-ports-none
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_b3_pipeline_unchanged_when_ports_are_none(
    owner_url: str,
    app_url: str,
) -> None:
    """GIVEN no ports (both None) WHEN ingest THEN chunks have NULL embedding — B3 identical."""
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    ctx = _build_worker_ctx_no_storage(app_url)
    try:
        claims = Claims(
            sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0
        )

        async with ctx["sessionmaker"]() as session:
            async with session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, claims)
                repo = SQLAChunkRepository(conn)
                # No embedding_port, no search_port → B3 behavior
                use_case = IngestDocumentUseCase(
                    storage=ctx["storage"],
                    parser_factory=ParserFactory(),
                    chunking_service=ChunkingService(),
                    chunk_repo=repo,
                    # embedding_port and search_port omitted → default None
                )
                await use_case.execute(
                    org_id=_ORG_A,
                    project_id=_PROJECT_1,
                    source_id=source_id,
                    source_type="manual",
                    storage_key=f"{_ORG_A}/{source_id}/doc.txt",
                    content_type="text/plain",
                    language="en",
                    filename="doc.txt",
                )
    finally:
        await _dispose_ctx_engine(ctx)

    chunks = await _get_chunks_with_embeddings(owner_url, _ORG_A, source_id)
    assert len(chunks) >= 1, f"Expected >= 1 chunk in B3 mode, got {len(chunks)}"
    for c in chunks:
        assert c["has_embedding"] is False, (
            f"B3 mode: chunk {c['chunk_index']} must have NULL embedding, got non-null"
        )


@pytest.mark.asyncio
async def test_search_port_alone_indexes_without_embedding(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN embedding_port=None AND search_port inyectado WHEN ingest THEN index w/o vector."""
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    search_port = OpenSearchSearchAdapter(base_url=opensearch_container["url"])

    ctx = _build_worker_ctx_no_storage(app_url)
    try:
        claims = Claims(
            sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0
        )

        async with ctx["sessionmaker"]() as session:
            async with session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, claims)
                repo = SQLAChunkRepository(conn)
                use_case = IngestDocumentUseCase(
                    storage=ctx["storage"],
                    parser_factory=ParserFactory(),
                    chunking_service=ChunkingService(),
                    chunk_repo=repo,
                    embedding_port=None,
                    search_port=search_port,
                )
                await use_case.execute(
                    org_id=_ORG_A,
                    project_id=_PROJECT_1,
                    source_id=source_id,
                    source_type="manual",
                    storage_key=f"{_ORG_A}/{source_id}/doc.txt",
                    content_type="text/plain",
                    language="en",
                    filename="doc.txt",
                )
    finally:
        await _dispose_ctx_engine(ctx)

    # Chunks in PG have NULL embedding
    chunks = await _get_chunks_with_embeddings(owner_url, _ORG_A, source_id)
    assert len(chunks) >= 1
    for c in chunks:
        assert c["has_embedding"] is False, "embedding_port=None → embedding must be NULL"

    # But docs ARE indexed in OpenSearch
    from opensearchpy import AsyncOpenSearch

    client = AsyncOpenSearch(hosts=[opensearch_container["url"]], use_ssl=False, verify_certs=False)
    try:
        await client.indices.refresh(index="mobeats-kb-chunks")
        result = await client.search(
            index="mobeats-kb-chunks",
            body={"query": {"term": {"source_id": source_id}}, "size": 20},
        )
        hits = result["hits"]["hits"]
    finally:
        await client.close()
    assert len(hits) >= 1, "search_port alone must index docs in OpenSearch"


@pytest.mark.asyncio
async def test_embedding_port_alone_vectorizes_without_indexing(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN embedding_port inyectado AND search_port=None WHEN ingest THEN embed w/o index."""
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import OllamaEmbeddingAdapter
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    server, ollama_url = _make_fake_ollama_server(dim=1024)
    try:
        ctx = _build_worker_ctx_no_storage(app_url)
        try:
            embedding_port = OllamaEmbeddingAdapter(
                base_url=ollama_url, model="bge-m3", timeout_s=10.0
            )
            claims = Claims(
                sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0
            )

            async with ctx["sessionmaker"]() as session:
                async with session.begin():
                    conn = await session.connection()
                    await set_tenant_guc(conn, claims)
                    repo = SQLAChunkRepository(conn)
                    use_case = IngestDocumentUseCase(
                        storage=ctx["storage"],
                        parser_factory=ParserFactory(),
                        chunking_service=ChunkingService(),
                        chunk_repo=repo,
                        embedding_port=embedding_port,
                        search_port=None,
                    )
                    await use_case.execute(
                        org_id=_ORG_A,
                        project_id=_PROJECT_1,
                        source_id=source_id,
                        source_type="manual",
                        storage_key=f"{_ORG_A}/{source_id}/doc.txt",
                        content_type="text/plain",
                        language="en",
                        filename="doc.txt",
                    )
        finally:
            await _dispose_ctx_engine(ctx)
    finally:
        server.shutdown()

    # Chunks have embeddings in PG
    chunks = await _get_chunks_with_embeddings(owner_url, _ORG_A, source_id)
    assert len(chunks) >= 1
    for c in chunks:
        assert c["has_embedding"] is True, "embedding_port alone must persist embedding"

    # But NO docs in OpenSearch for this source_id
    from opensearchpy import AsyncOpenSearch

    client = AsyncOpenSearch(hosts=[opensearch_container["url"]], use_ssl=False, verify_certs=False)
    try:
        try:
            await client.indices.refresh(index="mobeats-kb-chunks")
        except Exception:  # noqa: BLE001 - index may not exist
            pass
        result = await client.search(
            index="mobeats-kb-chunks",
            body={"query": {"term": {"source_id": source_id}}, "size": 20},
        )
        hits = result["hits"]["hits"]
    finally:
        await client.close()
    assert len(hits) == 0, f"search_port=None must NOT index in OpenSearch. Got {len(hits)} docs."


# ---------------------------------------------------------------------------
# Requirement: reingesion-chunks-nuevos-vectorizados (R2)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reingestion_new_chunks_get_embedding_not_null(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN source with version=1 WHEN re-ingest THEN new chunks have embedding != NULL (R2)."""
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import OllamaEmbeddingAdapter
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    server, ollama_url = _make_fake_ollama_server(dim=1024)
    claims = Claims(sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0)

    async def _run_ingest() -> None:
        ctx = _build_worker_ctx_no_storage(app_url)
        try:
            embedding_port = OllamaEmbeddingAdapter(
                base_url=ollama_url, model="bge-m3", timeout_s=10.0
            )
            search_port = OpenSearchSearchAdapter(base_url=opensearch_container["url"])

            async with ctx["sessionmaker"]() as session:
                async with session.begin():
                    conn = await session.connection()
                    await set_tenant_guc(conn, claims)
                    repo = SQLAChunkRepository(conn)
                    use_case = IngestDocumentUseCase(
                        storage=ctx["storage"],
                        parser_factory=ParserFactory(),
                        chunking_service=ChunkingService(),
                        chunk_repo=repo,
                        embedding_port=embedding_port,
                        search_port=search_port,
                    )
                    await use_case.execute(
                        org_id=_ORG_A,
                        project_id=_PROJECT_1,
                        source_id=source_id,
                        source_type="manual",
                        storage_key=f"{_ORG_A}/{source_id}/doc.txt",
                        content_type="text/plain",
                        language="en",
                        filename="doc.txt",
                    )
        finally:
            await _dispose_ctx_engine(ctx)

    try:
        # First ingestion (version=1)
        await _run_ingest()

        # Second ingestion (re-ingestion, version=2)
        await _run_ingest()
    finally:
        server.shutdown()

    # Active chunks (version=2) must all have embeddings
    chunks = await _get_chunks_with_embeddings(owner_url, _ORG_A, source_id)
    assert len(chunks) >= 1, "Expected active chunks after re-ingestion"
    for c in chunks:
        assert c["version"] == 2, f"Active chunk should be version=2, got {c['version']}"
        assert c["has_embedding"] is True, (
            f"R2 violation: re-ingested chunk {c['chunk_index']} has NULL embedding"
        )


@pytest.mark.asyncio
async def test_reingestion_only_new_chunks_indexed_in_opensearch(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN re-ingestion THEN OpenSearch only has docs from the new version."""
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
    from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import OllamaEmbeddingAdapter
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    server, ollama_url = _make_fake_ollama_server(dim=1024)
    claims = Claims(sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0)

    async def _run_ingest() -> None:
        ctx = _build_worker_ctx_no_storage(app_url)
        try:
            embedding_port = OllamaEmbeddingAdapter(
                base_url=ollama_url, model="bge-m3", timeout_s=10.0
            )
            search_port = OpenSearchSearchAdapter(base_url=opensearch_container["url"])

            async with ctx["sessionmaker"]() as session:
                async with session.begin():
                    conn = await session.connection()
                    await set_tenant_guc(conn, claims)
                    repo = SQLAChunkRepository(conn)
                    use_case = IngestDocumentUseCase(
                        storage=ctx["storage"],
                        parser_factory=ParserFactory(),
                        chunking_service=ChunkingService(),
                        chunk_repo=repo,
                        embedding_port=embedding_port,
                        search_port=search_port,
                    )
                    await use_case.execute(
                        org_id=_ORG_A,
                        project_id=_PROJECT_1,
                        source_id=source_id,
                        source_type="manual",
                        storage_key=f"{_ORG_A}/{source_id}/doc.txt",
                        content_type="text/plain",
                        language="en",
                        filename="doc.txt",
                    )
        finally:
            await _dispose_ctx_engine(ctx)

    try:
        # First ingestion
        await _run_ingest()
        # Re-ingestion
        await _run_ingest()
    finally:
        server.shutdown()

    # Active PG chunks (version=2)
    active_chunks = await _get_chunks_with_embeddings(owner_url, _ORG_A, source_id)
    active_ids = {str(c["id"]) for c in active_chunks}
    assert len(active_ids) >= 1, "Expected active chunks after re-ingestion"

    # OpenSearch should have docs for the active chunks (by doc_id = chunk.id)
    from opensearchpy import AsyncOpenSearch

    client = AsyncOpenSearch(hosts=[opensearch_container["url"]], use_ssl=False, verify_certs=False)
    try:
        await client.indices.refresh(index="mobeats-kb-chunks")
        result = await client.search(
            index="mobeats-kb-chunks",
            body={"query": {"term": {"source_id": source_id}}, "size": 50},
        )
        indexed_ids = {hit["_id"] for hit in result["hits"]["hits"]}
    finally:
        await client.close()

    # OpenSearch must contain EXACTLY the active chunk IDs — no orphans from the old
    # version (the use case clears the source's docs via delete_by_term before re-indexing).
    assert indexed_ids == active_ids, (
        f"OpenSearch must contain exactly the active chunk IDs after re-ingestion "
        f"(no orphans). Orphans: {indexed_ids - active_ids}; Missing: {active_ids - indexed_ids}"
    )


# ---------------------------------------------------------------------------
# Requirement: rls-write-embedding-fail-safe
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_embed_insert_without_guc_returns_zero_rows(
    app_url: str,
) -> None:
    """GIVEN no GUC WHEN persist_chunks with embedding THEN RLS rejects INSERT (fail-closed).

    NOTE on RLS semantics (discovered in B3 — test_vector_persistence.py):
    The WITH CHECK policy on INSERT does NOT silently filter. When the GUC is absent,
    NULLIF(current_setting('app.current_org_id', true), '')::uuid is NULL, so
    org_id = NULL is false → the INSERT is REJECTED with a ProgrammingError /
    InsufficientPrivilegeError (row-level security policy violation). The transaction
    rolls back and 0 rows are persisted — but via an exception, not silently.

    The spec said "no exception" but actual Postgres RLS WITH CHECK always raises.
    The important invariant is: NO ROWS ARE INSERTED when GUC is absent.
    """
    from datetime import datetime

    from mobeats_kb.domain.entities.chunk import Chunk
    from mobeats_kb.domain.value_objects.embedding import Embedding
    from mobeats_kb.domain.value_objects.enums import SourceType
    from mobeats_kb.domain.value_objects.ids import ChunkId, OrgId, ProjectId, SourceId
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository

    embedding = Embedding(values=tuple([0.1] * 1024), model="bge-m3")
    chunk_id = str(uuid.uuid4())
    chunk = Chunk(
        id=ChunkId(value=chunk_id),
        org_id=OrgId(value=_ORG_A),
        project_id=ProjectId(value=_PROJECT_1),
        source_id=SourceId(value=str(uuid.uuid4())),
        text="test chunk without GUC",
        embedding=embedding,
        source_type=SourceType("manual"),
        source_url="",
        chunk_index=0,
        language="en",
        created_at=datetime.now(tz=UTC),
    )

    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        # WITHOUT GUC → RLS WITH CHECK raises (does not silently insert 0 rows).
        with pytest.raises(Exception) as excinfo:
            async with engine.begin() as conn:
                repo = SQLAChunkRepository(conn)
                await repo.persist_chunks([chunk], version=1)

        msg = str(excinfo.value).lower()
        assert (
            "row-level security" in msg
            or "row level security" in msg
            or "policy" in msg
            or "security" in msg
            or "privilege" in msg
        ), f"Expected RLS policy violation without GUC, got: {msg}"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_embed_insert_with_guc_inserts_rows_correctly(
    owner_url: str,
    app_url: str,
) -> None:
    """GIVEN correct GUC AND embedding WHEN persist_chunks THEN N rows inserted."""
    from datetime import datetime

    from mobeats_kb.domain.entities.chunk import Chunk
    from mobeats_kb.domain.value_objects.embedding import Embedding
    from mobeats_kb.domain.value_objects.enums import SourceType
    from mobeats_kb.domain.value_objects.ids import ChunkId, OrgId, ProjectId, SourceId
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    embedding = Embedding(values=tuple([0.1] * 1024), model="bge-m3")
    chunk = Chunk(
        id=ChunkId(value=str(uuid.uuid4())),
        org_id=OrgId(value=_ORG_A),
        project_id=ProjectId(value=_PROJECT_1),
        source_id=SourceId(value=source_id),
        text="test chunk with GUC and embedding",
        embedding=embedding,
        source_type=SourceType("manual"),
        source_url="",
        chunk_index=0,
        language="en",
        created_at=datetime.now(tz=UTC),
    )

    claims = Claims(sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0)

    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await set_tenant_guc(conn, claims)
            repo = SQLAChunkRepository(conn)
            await repo.persist_chunks([chunk], version=1)

        # Read back with GUC
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": _ORG_A},
            )
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT embedding IS NOT NULL AS has_emb, "
                        "vector_dims(embedding) AS dim "
                        "FROM chunks WHERE id = :id"
                    ),
                    {"id": str(chunk.id.value)},
                )
            ).fetchone()
    finally:
        await engine.dispose()

    assert row is not None, "Chunk with GUC+embedding must be inserted"
    assert row._mapping["has_emb"] is True, "embedding must not be NULL"
    assert row._mapping["dim"] == 1024, f"Expected dim=1024, got {row._mapping['dim']}"


@pytest.mark.asyncio
async def test_embedded_chunks_isolated_cross_tenant(
    owner_url: str,
    app_url: str,
) -> None:
    """GIVEN org-A chunks with embedding WHEN GUC=org-B THEN SELECT returns 0 rows."""
    from datetime import datetime

    from mobeats_kb.domain.entities.chunk import Chunk
    from mobeats_kb.domain.value_objects.embedding import Embedding
    from mobeats_kb.domain.value_objects.enums import SourceType
    from mobeats_kb.domain.value_objects.ids import ChunkId, OrgId, ProjectId, SourceId
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    embedding = Embedding(values=tuple([0.2] * 1024), model="bge-m3")
    chunk_id = str(uuid.uuid4())
    chunk = Chunk(
        id=ChunkId(value=chunk_id),
        org_id=OrgId(value=_ORG_A),
        project_id=ProjectId(value=_PROJECT_1),
        source_id=SourceId(value=source_id),
        text="cross-tenant isolation test chunk",
        embedding=embedding,
        source_type=SourceType("manual"),
        source_url="",
        chunk_index=0,
        language="en",
        created_at=datetime.now(tz=UTC),
    )

    claims_a = Claims(
        sub="worker", org_id=_ORG_A, project_ids=(_PROJECT_1,), roles={}, jti="", exp=0
    )

    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        # Insert with org-A GUC
        async with engine.begin() as conn:
            await set_tenant_guc(conn, claims_a)
            repo = SQLAChunkRepository(conn)
            await repo.persist_chunks([chunk], version=1)

        # Read with org-B GUC — must see 0 rows
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": _ORG_B},
            )
            row = (
                await conn.execute(
                    sa.text("SELECT count(*) FROM chunks WHERE id = :id"),
                    {"id": chunk_id},
                )
            ).fetchone()
            count_b = int(row[0]) if row else 0
    finally:
        await engine.dispose()

    assert count_b == 0, (
        f"RLS cross-tenant isolation: org-B must see 0 chunks from org-A. Got {count_b}."
    )


# ---------------------------------------------------------------------------
# Requirement: e2e-testcontainers-ollama-fake
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_e2e_full_pipeline_embed_and_opensearch_with_testcontainers(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """E2E: run_ingest_source with real Postgres + OpenSearch + Ollama fake."""
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    server, ollama_url = _make_fake_ollama_server(dim=1024)
    try:
        ctx = _build_worker_ctx_no_storage(app_url)
        ctx[
            "storage"
        ].get_object.return_value = (
            b"E2E full pipeline test document. This text will be embedded and indexed."
        )
        try:
            # Inject adapters directly via ctx — NO settings patching needed.
            # The worker reads embedding_port/search_port from ctx if present.
            from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import (
                OllamaEmbeddingAdapter,
            )
            from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
                OpenSearchSearchAdapter,
            )

            ctx["embedding_port"] = OllamaEmbeddingAdapter(
                base_url=ollama_url, model="bge-m3", timeout_s=10.0
            )
            ctx["search_port"] = OpenSearchSearchAdapter(base_url=opensearch_container["url"])

            result = await run_ingest_source(
                ctx,
                org_id=_ORG_A,
                project_ids=[_PROJECT_1],
                source_id=source_id,
                source_type="manual",
                config={"content_type": "text/plain", "filename": "e2e_doc.txt", "language": "en"},
                storage_key=f"{_ORG_A}/{source_id}/e2e_doc.txt",
            )
        finally:
            await _dispose_ctx_engine(ctx)
    finally:
        server.shutdown()

    assert result.get("status") == "ok", f"Expected status=ok, got: {result}"

    # Postgres: chunks with embedding
    chunks = await _get_chunks_with_embeddings(owner_url, _ORG_A, source_id)
    assert len(chunks) >= 1, "E2E: expected >= 1 chunk with embedding in Postgres"
    for c in chunks:
        assert c["has_embedding"] is True, f"E2E: chunk {c['chunk_index']} must have embedding"
        assert c["embedding_dim"] == 1024, f"E2E: expected dim=1024, got {c['embedding_dim']}"

    # HNSW index exists
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT indexdef FROM pg_indexes "
                        "WHERE indexname = 'ix_chunks_embedding_hnsw'"
                    )
                )
            ).fetchone()
    finally:
        await engine.dispose()

    assert row is not None, "E2E: HNSW index ix_chunks_embedding_hnsw must exist"
    assert "deleted_at IS NULL" in row[0], (
        "E2E: HNSW index must be partial (WHERE deleted_at IS NULL)"
    )

    # OpenSearch: at least one doc
    from opensearchpy import AsyncOpenSearch

    client = AsyncOpenSearch(hosts=[opensearch_container["url"]], use_ssl=False, verify_certs=False)
    try:
        await client.indices.refresh(index="mobeats-kb-chunks")
        result2 = await client.search(
            index="mobeats-kb-chunks",
            body={"query": {"term": {"source_id": source_id}}, "size": 20},
        )
        hits = result2["hits"]["hits"]
    finally:
        await client.close()

    assert len(hits) >= 1, "E2E: expected >= 1 doc in OpenSearch"
    assert hits[0]["_source"]["org_id"] == _ORG_A


@pytest.mark.asyncio
async def test_wrong_embedding_dimension_from_ollama_marks_source_failed(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN Ollama returns 512 dims WHEN ingest THEN EmbeddingDimensionError → Source failed."""
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    # Fake Ollama returning wrong dimension (512 instead of 1024)
    server, ollama_url = _make_fake_ollama_server(dim=512)
    try:
        ctx = _build_worker_ctx_no_storage(app_url)
        ctx["storage"].get_object.return_value = b"Doc for wrong dimension test."
        try:
            from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import (
                OllamaEmbeddingAdapter,
            )
            from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
                OpenSearchSearchAdapter,
            )

            ctx["embedding_port"] = OllamaEmbeddingAdapter(
                base_url=ollama_url, model="bge-m3", timeout_s=10.0
            )
            ctx["search_port"] = OpenSearchSearchAdapter(base_url=opensearch_container["url"])

            with pytest.raises(Exception):
                # run_ingest_source re-raises after marking source failed
                await run_ingest_source(
                    ctx,
                    org_id=_ORG_A,
                    project_ids=[_PROJECT_1],
                    source_id=source_id,
                    source_type="manual",
                    config={
                        "content_type": "text/plain",
                        "filename": "dim_test.txt",
                        "language": "en",
                    },
                    storage_key=f"{_ORG_A}/{source_id}/dim_test.txt",
                )
        finally:
            await _dispose_ctx_engine(ctx)
    finally:
        server.shutdown()

    # Source must be marked 'failed'
    status = await _get_source_status(owner_url, _ORG_A, source_id)
    assert status == "failed", f"Source must be 'failed' after dim error, got '{status}'"

    # No chunks in DB (txn rolled back)
    count = await _count_chunks_app_user(app_url, _ORG_A, source_id)
    assert count == 0, f"No chunks must persist after dim error. Got {count}"


@pytest.mark.asyncio
async def test_ollama_timeout_marks_source_failed_and_rollbacks_txn(
    owner_url: str,
    app_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """GIVEN Ollama timeout WHEN ingest THEN EmbeddingTimeoutError → Source failed + rollback."""
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    source_id = str(uuid.uuid4())
    await _seed_source(owner_url, _ORG_A, _PROJECT_1, source_id)

    # Fake Ollama with delay > timeout (2s delay, 0.5s timeout)
    server, ollama_url = _make_fake_ollama_server(dim=1024, delay_s=2.0)
    try:
        ctx = _build_worker_ctx_no_storage(app_url)
        ctx["storage"].get_object.return_value = b"Doc for timeout test."
        try:
            from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import (
                OllamaEmbeddingAdapter,
            )
            from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
                OpenSearchSearchAdapter,
            )

            # Very short timeout so it fires before the fake server responds
            ctx["embedding_port"] = OllamaEmbeddingAdapter(
                base_url=ollama_url, model="bge-m3", timeout_s=0.5
            )
            ctx["search_port"] = OpenSearchSearchAdapter(base_url=opensearch_container["url"])

            with pytest.raises(Exception):
                await run_ingest_source(
                    ctx,
                    org_id=_ORG_A,
                    project_ids=[_PROJECT_1],
                    source_id=source_id,
                    source_type="manual",
                    config={
                        "content_type": "text/plain",
                        "filename": "timeout_test.txt",
                        "language": "en",
                    },
                    storage_key=f"{_ORG_A}/{source_id}/timeout_test.txt",
                )
        finally:
            await _dispose_ctx_engine(ctx)
    finally:
        server.shutdown()

    # Source must be marked 'failed'
    status = await _get_source_status(owner_url, _ORG_A, source_id)
    assert status == "failed", f"Source must be 'failed' after timeout, got '{status}'"

    # No chunks persisted
    count = await _count_chunks_app_user(app_url, _ORG_A, source_id)
    assert count == 0, f"No chunks must persist after timeout. Got {count}"
