"""Unit: a successful ingest enqueues ONE client extraction, best effort.

Spec: ingestion-pipeline §el-exito-de-la-ingesta-encola-la-extraccion-de-clientes-best-effort
      reingestion §la-reingesta-recalcula-la-atribucion-de-clientes (same path as an ingest)
Design: D6.

The worker's control flow, the real ``IngestDocumentUseCase`` and the real chunker run; the
DB / storage / parser boundary is faked, as in ``test_run_ingest_source_throttling_retry``.
The queue is a fake ``ctx["redis"]`` whose ``enqueue_job`` is what ``ArqQueueAdapter`` calls.

"Succeeded" means the source ended ``completed``: ``execute()`` returns ``None`` for a
completed source and also for a parse failure, an empty text and a transcript parked in
``pending_transcription``, so the return value cannot tell them apart. Those three are
asserted not to enqueue.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

_ORG_ID = "11111111-1111-1111-1111-111111111111"
_PROJECT_ID = "22222222-2222-2222-2222-222222222222"
_SOURCE_ID = "33333333-3333-3333-3333-333333333333"

_JOB_KWARGS: dict[str, Any] = {
    "org_id": _ORG_ID,
    "project_ids": [_PROJECT_ID],
    "source_id": _SOURCE_ID,
    "source_type": "manual",
    "config": {"content_type": "text/plain", "filename": "doc.txt"},
    "storage_key": f"{_ORG_ID}/{_SOURCE_ID}/doc.txt",
}


class _FakeChunkRepo:
    calls: list[tuple[str, str, str | None]] = []
    deleted: bool = False

    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def update_source_status(
        self, source_id: str, status: str, error_message: str | None = None
    ) -> None:
        type(self).calls.append((source_id, status, error_message))

    async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool:
        return type(self).deleted

    async def has_active_chunks(self, source_id: str) -> bool:
        return False

    async def soft_delete_active_chunks(self, source_id: str) -> None:  # pragma: no cover
        raise AssertionError("a first ingestion has no active chunks to retire")

    async def bump_source_version(self, source_id: str) -> None:  # pragma: no cover
        raise AssertionError("a first ingestion does not bump the version")

    async def get_source_version(self, source_id: str) -> int:
        return 1

    async def persist_chunks(self, chunks: list[Any], version: int = 1) -> None:
        return None


class _FakeSession:
    def __init__(self) -> None:
        self._conn = MagicMock()

    @asynccontextmanager
    async def begin(self) -> Any:
        yield self

    async def connection(self) -> object:
        return self._conn


class _FakeSessionmaker:
    @asynccontextmanager
    async def _ctx(self) -> Any:
        yield _FakeSession()

    def __call__(self) -> Any:
        return self._ctx()


class _OkStorage:
    async def get_object(self, bucket: str, key: str) -> bytes:
        return b"some readable text content for the parser to return"

    async def put_object(self, bucket: str, key: str, data: bytes, content_type: str) -> None:
        return None


class _TextParser:
    text = "Parsed text long enough to chunk. " * 20

    def parse(self, raw: bytes) -> str:
        return type(self).text


class _TextParserFactory:
    def get_parser(self, content_type: str) -> _TextParser:
        return _TextParser()


class _ExplodingEmbedding:
    async def embed(self, text: str, model: str | None = None) -> Any:  # pragma: no cover
        raise AssertionError("ingestion embeds batches")

    async def embed_batch(self, texts: list[str], model: str | None = None) -> Any:
        raise RuntimeError("INSERT rejected by Postgres")


@pytest.fixture()
def worker_ctx(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    _FakeChunkRepo.calls = []
    _FakeChunkRepo.deleted = False
    _TextParser.text = "Parsed text long enough to chunk. " * 20

    async def _fake_set_tenant_guc(conn: object, claims: object) -> None:
        return None

    monkeypatch.setattr(
        "mobeats_kb.infrastructure.persistence.postgres.tenant_guc.set_tenant_guc",
        _fake_set_tenant_guc,
    )
    monkeypatch.setattr(
        "mobeats_kb.infrastructure.persistence.postgres.chunk_repository.SQLAChunkRepository",
        _FakeChunkRepo,
    )
    monkeypatch.setattr(
        "mobeats_kb.infrastructure.parsers.parser_factory.ParserFactory", _TextParserFactory
    )
    redis = AsyncMock()
    redis.enqueue_job = AsyncMock(return_value=SimpleNamespace(job_id="job-extract-1"))
    return {
        "sessionmaker": _FakeSessionmaker(),
        "storage": _OkStorage(),
        "redis": redis,
        "job_id": "job-ingest",
        "job_try": 1,
    }


async def _run(ctx: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    return await run_ingest_source(ctx, **{**_JOB_KWARGS, **overrides})


def _enqueued(ctx: dict[str, Any]) -> list[Any]:
    return list(ctx["redis"].enqueue_job.await_args_list)


async def test_ingest_success_enqueues_one_client_extraction(worker_ctx: dict[str, Any]) -> None:
    result = await _run(worker_ctx)

    assert result["status"] == "ok"
    assert (_SOURCE_ID, "completed", None) in _FakeChunkRepo.calls
    calls = _enqueued(worker_ctx)
    assert len(calls) == 1, f"exactly one extraction per successful ingest; got {calls!r}"
    call = calls[0]
    assert call.args == ("extract_source_clients",)
    payload = {k: v for k, v in call.kwargs.items() if not k.startswith("_")}
    assert payload == {"org_id": _ORG_ID, "source_id": _SOURCE_ID}, (
        "the job payload is ONLY org_id and source_id"
    )


async def test_ingest_success_survives_a_failing_extraction_enqueue(
    worker_ctx: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    worker_ctx["redis"].enqueue_job = AsyncMock(side_effect=ConnectionError("valkey is down"))

    with caplog.at_level(logging.WARNING, logger="mobeats_kb.worker.ingest"):
        result = await _run(worker_ctx)

    assert result["status"] == "ok", "an enqueue failure must never fail the ingest"
    assert (_SOURCE_ID, "completed", None) in _FakeChunkRepo.calls
    assert not any(c[1] == "failed" for c in _FakeChunkRepo.calls)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert any("client extraction" in r.getMessage() for r in warnings), (
        f"the failure must be visible as a WARNING; got {[r.getMessage() for r in warnings]}"
    )
    assert len(_enqueued(worker_ctx)) == 1, "the enqueue WAS attempted"


async def test_ingest_success_without_a_queue_connection_still_succeeds(
    worker_ctx: dict[str, Any],
) -> None:
    del worker_ctx["redis"]

    result = await _run(worker_ctx)

    assert result["status"] == "ok"


async def test_failed_or_aborted_ingest_does_not_enqueue_extraction(
    worker_ctx: dict[str, Any],
) -> None:
    from mobeats_kb.application.use_cases.ingest_document import ABORTED_SOURCE_DELETED_STATUS

    # (1) A pipeline failure: the exception propagates and nothing is enqueued.
    worker_ctx["embedding_port"] = _ExplodingEmbedding()
    with pytest.raises(RuntimeError, match="INSERT rejected"):
        await _run(worker_ctx)
    assert _enqueued(worker_ctx) == []

    # (2) A source deleted before the job ran: aborted, not a failure, and not enqueued.
    del worker_ctx["embedding_port"]
    _FakeChunkRepo.deleted = True
    aborted = await _run(worker_ctx)
    assert aborted["status"] == ABORTED_SOURCE_DELETED_STATUS
    assert _enqueued(worker_ctx) == []


@pytest.mark.parametrize(
    ("scenario", "source_type", "parsed_text"),
    [
        ("empty text", "manual", ""),
        ("transcript parked in pending_transcription", "transcript", "unused"),
    ],
)
async def test_an_ingest_that_does_not_complete_the_source_does_not_enqueue(
    worker_ctx: dict[str, Any], scenario: str, source_type: str, parsed_text: str
) -> None:
    _TextParser.text = parsed_text

    result = await _run(worker_ctx, source_type=source_type)

    assert result["status"] == "ok", "these end 'normally' for the worker, which is the trap"
    statuses = [c[1] for c in _FakeChunkRepo.calls]
    assert "completed" not in statuses, f"{scenario}: {statuses}"
    assert _enqueued(worker_ctx) == [], f"{scenario}: the source never completed"


async def test_ingest_does_not_enqueue_extraction_when_disabled(
    worker_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLIENT_EXTRACTION_ENABLED", "false")

    result = await _run(worker_ctx)

    assert result["status"] == "ok"
    assert (_SOURCE_ID, "completed", None) in _FakeChunkRepo.calls
    assert _enqueued(worker_ctx) == []
