"""Unit tests: embedding saturation re-enqueues the ingest job instead of failing it.

WHY THIS FILE EXISTS
--------------------
On 2026-11-12 eight Drive sources failed in dev. Every `arq.job.ingest_source` trace
died on `EmbeddingAdapterError: ... ThrottlingException` and the generic
`except Exception` in `infrastructure/workers/ingest.py` labelled all eight
`persistence_failed` — a code whose copy tells the user to re-upload with
«Sobrescribir», which a Drive source cannot do. No job ever raised arq's retry
signal, so nothing retried them.

The worker now gives `EmbeddingThrottledError` its own branch, ABOVE the generic one:

- a non-final try writes `queued` (no diagnostic) in a fresh transaction and asks
  for a deferred retry of 120 / 300 / 600 s;
- the final try writes `failed` with the `embedding_throttled: ` prefix and re-raises
  so the existing dead-letter records it;
- a source soft-deleted mid-flight gets neither a status write nor a retry.

The worker raises its OWN signal (`IngestRetryRequested`); only the queue adapter
(`worker_settings._ingest_source_impl`) translates it into `arq.Retry`, because
`arq` may only be imported inside `infrastructure/adapters/queue/`.

Fakes cover only the DB / storage / parser boundary; the worker's control flow,
the job wrapper and the use case are the real production code.

Spec: ingestion-pipeline §saturacion-de-embeddings-reintenta-el-job-con-espera-creciente,
queue-arq §worker-base-con-retry.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.infrastructure.adapters.embedding.exceptions import EmbeddingThrottledError

_ORG_ID = "11111111-1111-1111-1111-111111111111"
_PROJECT_ID = "22222222-2222-2222-2222-222222222222"
_SOURCE_ID = "33333333-3333-3333-3333-333333333333"
_MAX_TRIES = 4

_JOB_KWARGS: dict[str, Any] = {
    "org_id": _ORG_ID,
    "project_ids": [_PROJECT_ID],
    "source_id": _SOURCE_ID,
    "source_type": "manual",
    "config": {"content_type": "text/plain", "filename": "doc.txt"},
    "storage_key": f"{_ORG_ID}/{_SOURCE_ID}/doc.txt",
}


# ---------------------------------------------------------------------------
# Fakes: the DB / storage / parser boundary only.
# ---------------------------------------------------------------------------


class _FakeChunkRepo:
    """Captures every status write; `deleted` flips to simulate a mid-flight delete."""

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


class _OkParser:
    def parse(self, raw: bytes) -> str:
        return "Parsed text long enough to chunk. " * 20


class _OkParserFactory:
    def get_parser(self, content_type: str) -> _OkParser:
        return _OkParser()


class _FailingEmbeddingPort:
    """`embed_batch` raises the given exception; optionally deletes the source first."""

    def __init__(self, exc: Exception, *, delete_source_first: bool = False) -> None:
        self._exc = exc
        self._delete_source_first = delete_source_first
        self.calls = 0

    async def embed(self, text: str, model: str | None = None) -> Any:  # pragma: no cover
        raise AssertionError("ingestion embeds batches, never a single query")

    async def embed_batch(self, texts: list[str], model: str | None = None) -> Any:
        self.calls += 1
        if self._delete_source_first:
            # A DELETE committed while the job was waiting on Bedrock.
            _FakeChunkRepo.deleted = True
        raise self._exc


def _throttled() -> EmbeddingThrottledError:
    return EmbeddingThrottledError(
        "Bedrock InvokeModel still throttled for cohere.embed-multilingual-v3 after 5 adapter "
        "retries: An error occurred (ThrottlingException): Too many tokens"
    )


@pytest.fixture()
def worker_ctx(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A ctx for the real worker with the DB/storage/parser boundary faked.

    Patched at their SOURCE modules because `run_ingest_source` imports them lazily.
    """
    _FakeChunkRepo.calls = []
    _FakeChunkRepo.deleted = False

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
        "mobeats_kb.infrastructure.parsers.parser_factory.ParserFactory",
        _OkParserFactory,
    )
    redis = AsyncMock()
    redis.lrange = AsyncMock(return_value=[])
    return {
        "sessionmaker": _FakeSessionmaker(),
        "storage": _OkStorage(),
        "redis": redis,
        "job_id": "job-throttled",
    }


def _wrapped_ingest_source() -> Any:
    """The production job exactly as `WorkerSettings.functions` registers it."""
    from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

    return ws_mod._make_job_wrapper(ws_mod.ingest_source, _MAX_TRIES)


def _status_writes(status: str) -> list[tuple[str, str, str | None]]:
    return [c for c in _FakeChunkRepo.calls if c[1] == status]


# ---------------------------------------------------------------------------
# Non-final tries: queued + deferred retry, never failed / dead-letter.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("job_try", "expected_defer_s"), [(1, 120), (2, 300), (3, 600)])
async def test_embedding_throttling_requeues_with_increasing_defer(
    worker_ctx: dict[str, Any], job_try: int, expected_defer_s: int
) -> None:
    from arq import Retry

    embedding = _FailingEmbeddingPort(_throttled())
    worker_ctx["embedding_port"] = embedding
    worker_ctx["job_try"] = job_try

    with pytest.raises(Retry) as excinfo:
        await _wrapped_ingest_source()(worker_ctx, **_JOB_KWARGS)

    assert excinfo.value.defer_score == expected_defer_s * 1000
    assert embedding.calls == 1

    queued = _status_writes("queued")
    assert queued == [(_SOURCE_ID, "queued", None)], (
        f"A non-final try must leave the source queued without a diagnostic; "
        f"calls={_FakeChunkRepo.calls!r}"
    )
    assert _status_writes("failed") == [], f"calls={_FakeChunkRepo.calls!r}"
    # The queued write is the LAST one: nothing may overwrite it after the retry request.
    assert _FakeChunkRepo.calls[-1][1] == "queued"
    worker_ctx["redis"].rpush.assert_not_awaited()


async def test_embedding_throttling_does_not_requeue_a_deleted_source(
    worker_ctx: dict[str, Any],
) -> None:
    from arq import Retry

    from mobeats_kb.application.use_cases.ingest_document import ABORTED_SOURCE_DELETED_STATUS

    worker_ctx["embedding_port"] = _FailingEmbeddingPort(_throttled(), delete_source_first=True)
    worker_ctx["job_try"] = 1

    try:
        result = await _wrapped_ingest_source()(worker_ctx, **_JOB_KWARGS)
    except Retry:  # pragma: no cover - the assertion below explains the failure
        pytest.fail("A source deleted mid-flight must not be re-enqueued")

    assert result["status"] == ABORTED_SOURCE_DELETED_STATUS
    writes_after_processing = [c for c in _FakeChunkRepo.calls if c[1] != "processing"]
    assert writes_after_processing == [], (
        f"No status may be written onto a deleted source; calls={_FakeChunkRepo.calls!r}"
    )
    worker_ctx["redis"].rpush.assert_not_awaited()


# ---------------------------------------------------------------------------
# Final try: failed with its own prefix, re-raised to the dead-letter.
# ---------------------------------------------------------------------------


async def test_last_try_of_embedding_throttling_marks_failed_with_its_own_prefix(
    worker_ctx: dict[str, Any],
) -> None:
    from mobeats_kb.application.use_cases.ingest_document import (
        EMBEDDING_THROTTLED_PREFIX,
        PERSISTENCE_FAILURE_PREFIX,
    )

    worker_ctx["embedding_port"] = _FailingEmbeddingPort(_throttled())
    worker_ctx["job_try"] = _MAX_TRIES

    with pytest.raises(EmbeddingThrottledError):
        await _wrapped_ingest_source()(worker_ctx, **_JOB_KWARGS)

    failed = _status_writes("failed")
    assert len(failed) == 1, f"calls={_FakeChunkRepo.calls!r}"
    raw = failed[0][2]
    assert raw is not None
    assert raw.startswith(EMBEDDING_THROTTLED_PREFIX), raw
    assert not raw.startswith(PERSISTENCE_FAILURE_PREFIX), raw
    assert "ThrottlingException" in raw, "the provider diagnostic must reach operators"
    from mobeats_kb.application.services.failure_codes import failure_code

    assert failure_code("failed", raw) == "embedding_throttled"
    assert _status_writes("queued") == []
    # Re-raised on the terminal try, so the existing dead-letter records it.
    worker_ctx["redis"].rpush.assert_awaited_once()


async def test_non_throttling_ingest_failure_runs_exactly_once(
    worker_ctx: dict[str, Any],
) -> None:
    """Any other failure keeps its single-attempt behaviour: no retry signal, failed once."""
    from arq import Retry

    from mobeats_kb.application.use_cases.ingest_document import PERSISTENCE_FAILURE_PREFIX

    embedding = _FailingEmbeddingPort(RuntimeError("INSERT rejected by Postgres"))
    worker_ctx["embedding_port"] = embedding
    worker_ctx["job_try"] = 1

    with pytest.raises(RuntimeError) as excinfo:
        await _wrapped_ingest_source()(worker_ctx, **_JOB_KWARGS)

    # arq re-runs a job only for its retry signal (or a cancellation): anything else is final.
    assert not isinstance(excinfo.value, Retry)
    assert embedding.calls == 1
    failed = _status_writes("failed")
    assert len(failed) == 1, f"calls={_FakeChunkRepo.calls!r}"
    assert (failed[0][2] or "").startswith(PERSISTENCE_FAILURE_PREFIX)
    assert _status_writes("queued") == []
