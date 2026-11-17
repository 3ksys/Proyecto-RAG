"""Unit tests: what failure code the REAL worker entrypoint actually produces
for a failure raised BEFORE parsing (RELI-001 correction).

WHY THIS FILE EXISTS
--------------------
`test_list_sources_endpoint.py::test_failure_code_classifies_persist_chunks_
failure_as_dedicated_sentinel` exercises ONLY the pure string classifier with a
hand-written prefix. Nothing drove `run_ingest_source` with a failing
`get_object` and asserted the resulting code — which is exactly why the
`persistence_failed` sentinel shipped applied to EVERY exception escaping the
`try` opened at `ingest.py:196`, including the S3 download at
`ingest_document.py:200`, which runs BEFORE `parse` (`:230`).

The user-visible consequence of that width: an S3 `AccessDenied` rendered copy
reading "Leímos el archivo pero no pudimos guardar su contenido. Volvé a subir
el mismo archivo y elegí «Sobrescribir» para reintentar." Nothing was read, and
the re-upload fails identically because the defect is bucket permissions.

These tests assert on the END-TO-END producer→classifier pair: they call the
real `run_ingest_source`, capture the `error_message` the worker writes onto
`config->>'error'`, and feed that EXACT string through the real
`application.services.failure_codes.failure_code`. So a regression in either half — the
prefix the worker writes, or the branch that classifies it — fails here.

Fakes cover only the DB/storage boundary (sessionmaker, connection, repo,
tenant GUC): the worker's own control flow, including which `except` branch a
given exception lands in, is the real production code under test.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import MagicMock

import pytest

from mobeats_kb.application.services.failure_codes import failure_code
from mobeats_kb.ports.storage_port import (
    StorageKeyNotFoundError,
    StoragePermanentError,
    StorageUnavailableError,
)

# ---------------------------------------------------------------------------
# Fakes: the DB boundary only.
# ---------------------------------------------------------------------------


class _FakeChunkRepo:
    """Captures every `update_source_status` the worker performs."""

    #: shared across every instance so the test sees the write made by the
    #: SEPARATE fail-transaction the worker opens in its `except` branch.
    calls: list[tuple[str, str, str | None]] = []

    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def update_source_status(
        self, source_id: str, status: str, error_message: str | None = None
    ) -> None:
        type(self).calls.append((source_id, status, error_message))

    async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool:
        return False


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


class _RaisingStorage:
    """`get_object` raises — the PRE-PARSE failure this file is about."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.put_object_calls = 0

    async def get_object(self, bucket: str, key: str) -> bytes:
        raise self._exc

    async def put_object(self, bucket: str, key: str, data: bytes, content_type: str) -> None:
        self.put_object_calls += 1


class _NeverCalledParser:
    def parse(self, raw: bytes) -> str:  # pragma: no cover - must never run
        raise AssertionError(
            "parse() must NOT be reached: the download failed, so nothing was read. "
            "If this fires, the test no longer exercises a PRE-PARSE failure."
        )


class _NeverCalledParserFactory:
    def get_parser(self, content_type: str) -> _NeverCalledParser:  # pragma: no cover
        return _NeverCalledParser()


@pytest.fixture()
def worker_ctx(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A ctx for `run_ingest_source` with the DB boundary faked.

    `set_tenant_guc`, `SQLAChunkRepository` and `ParserFactory` are patched at
    their SOURCE modules because `run_ingest_source` imports them lazily inside
    the function body (see its "Import infra pieces HERE" comment), so patching
    the worker module's namespace would have no effect.
    """
    _FakeChunkRepo.calls = []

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
        _NeverCalledParserFactory,
    )
    return {"sessionmaker": _FakeSessionmaker()}


async def _run_with_failing_download(ctx: dict[str, Any], exc: Exception) -> str:
    """Drive the real `run_ingest_source` with a failing `get_object`.

    Returns the raw `error_message` the worker wrote onto the source — the exact
    string `failure_code` receives from `config->>'error'` in production.
    """
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    ctx["storage"] = _RaisingStorage(exc)

    with pytest.raises(type(exc)):
        await run_ingest_source(
            ctx,
            org_id="11111111-1111-1111-1111-111111111111",
            project_ids=["22222222-2222-2222-2222-222222222222"],
            source_id="33333333-3333-3333-3333-333333333333",
            source_type="manual",
            config={"content_type": "text/plain", "filename": "doc.txt"},
            storage_key="11111111-1111-1111-1111-111111111111/"
            "33333333-3333-3333-3333-333333333333/doc.txt",
        )

    failed_writes = [c for c in _FakeChunkRepo.calls if c[1] == "failed"]
    assert len(failed_writes) == 1, (
        f"Expected exactly one 'failed' status write, got {_FakeChunkRepo.calls!r}"
    )
    raw = failed_writes[0][2]
    assert raw is not None, "The worker must write a diagnostic, not None"
    return raw


# ---------------------------------------------------------------------------
# RELI-001: a PRE-PARSE storage failure must NOT be classified as a
# post-parse persistence failure.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "exc",
    [
        StoragePermanentError("AccessDenied when calling GetObject"),
        StorageKeyNotFoundError("NoSuchKey: raw object is gone"),
        StorageUnavailableError("EndpointConnectionError: could not connect"),
    ],
    ids=["access-denied", "no-such-key", "endpoint-unreachable"],
)
async def test_failing_get_object_never_classifies_as_persistence_failed(
    worker_ctx: dict[str, Any], exc: Exception
) -> None:
    """RELI-001: the download runs BEFORE `parse`, so its failure MUST NOT
    produce the sentinel whose copy asserts the file was read.

    This is the assertion whose absence let `persistence_failed` ship applied
    to the whole `try` block, including `get_object`.
    """
    raw = await _run_with_failing_download(worker_ctx, exc)
    code = failure_code("failed", raw)

    assert code != "persistence_failed", (
        "A failure raised BEFORE parsing must not be labelled a persistence "
        "failure: the copy mapped to `persistence_failed` tells the user "
        '"Leímos el archivo" and instructs a re-upload that cannot work when '
        f"the cause is the download itself. raw={raw!r}"
    )
    assert code != "unknown", (
        f"Nor may it degrade to the generic message this change exists to eliminate. raw={raw!r}"
    )
    assert code == "storage_failed", f"Expected the dedicated storage sentinel, got {code!r}"


async def test_failing_get_object_writes_storage_prefix_and_never_parses(
    worker_ctx: dict[str, Any],
) -> None:
    """The producer half: the worker writes STORAGE_FAILURE_PREFIX, and the
    pipeline provably never reached the parser (so no copy may claim it did).

    `_NeverCalledParserFactory` asserts on `parse()`, so the pre-parse property
    is enforced by construction rather than by comment.
    """
    from mobeats_kb.application.use_cases.ingest_document import (
        PERSISTENCE_FAILURE_PREFIX,
        STORAGE_FAILURE_PREFIX,
    )

    raw = await _run_with_failing_download(
        worker_ctx, StoragePermanentError("AccessDenied when calling GetObject")
    )

    assert raw.startswith(STORAGE_FAILURE_PREFIX), f"Expected the storage prefix, got {raw!r}"
    assert not raw.startswith(PERSISTENCE_FAILURE_PREFIX), (
        f"The persistence prefix must not be written for a download failure: {raw!r}"
    )
    assert "AccessDenied" in raw, "The underlying diagnostic must be preserved for operators"


async def test_post_parse_failure_still_classifies_as_persistence_failed(
    worker_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The narrowing must not empty the `persistence_failed` class: a failure
    raised AFTER a successful parse still gets the persistence sentinel.

    Without this, "fix RELI-001" could be satisfied by deleting the sentinel
    altogether — reopening the `unknown` gap the change closed.
    """
    from mobeats_kb.application.use_cases.ingest_document import PERSISTENCE_FAILURE_PREFIX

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

    class _FailingPersistRepo(_FakeChunkRepo):
        async def has_active_chunks(self, source_id: str) -> bool:
            return False

        async def get_source_version(self, source_id: str) -> int:
            return 1

        async def persist_chunks(self, chunks: object, *args: object, **kwargs: object) -> None:
            raise RuntimeError("INSERT rejected by Postgres")

    monkeypatch.setattr(
        "mobeats_kb.infrastructure.parsers.parser_factory.ParserFactory",
        _OkParserFactory,
    )
    monkeypatch.setattr(
        "mobeats_kb.infrastructure.persistence.postgres.chunk_repository.SQLAChunkRepository",
        _FailingPersistRepo,
    )

    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    worker_ctx["storage"] = _OkStorage()

    with pytest.raises(RuntimeError):
        await run_ingest_source(
            worker_ctx,
            org_id="11111111-1111-1111-1111-111111111111",
            project_ids=["22222222-2222-2222-2222-222222222222"],
            source_id="33333333-3333-3333-3333-333333333333",
            source_type="manual",
            config={"content_type": "text/plain", "filename": "doc.txt"},
            storage_key="11111111-1111-1111-1111-111111111111/"
            "33333333-3333-3333-3333-333333333333/doc.txt",
        )

    failed_writes = [c for c in _FakeChunkRepo.calls if c[1] == "failed"]
    assert len(failed_writes) == 1, f"Expected one 'failed' write, got {_FakeChunkRepo.calls!r}"
    raw = failed_writes[0][2]
    assert raw is not None
    assert raw.startswith(PERSISTENCE_FAILURE_PREFIX), (
        f"A POST-parse failure must keep the persistence sentinel, got {raw!r}"
    )
    assert failure_code("failed", raw) == "persistence_failed"


async def test_non_throttling_embedding_error_still_classifies_as_persistence_failed(
    worker_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only embedding SATURATION gets its own branch: any other EmbeddingAdapterError
    (dimension, response shape, connection) keeps the generic persistence sentinel in a
    single attempt — no `queued` write, no retry signal.
    """
    from mobeats_kb.application.use_cases.ingest_document import PERSISTENCE_FAILURE_PREFIX
    from mobeats_kb.infrastructure.adapters.embedding.exceptions import (
        EmbeddingDimensionError,
    )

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

    class _WrongDimensionEmbedding:
        async def embed_batch(self, texts: list[str], model: str | None = None) -> Any:
            raise EmbeddingDimensionError("embeddings[0] has dim=768, expected 1024")

    monkeypatch.setattr(
        "mobeats_kb.infrastructure.parsers.parser_factory.ParserFactory",
        _OkParserFactory,
    )

    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    worker_ctx["storage"] = _OkStorage()
    worker_ctx["embedding_port"] = _WrongDimensionEmbedding()

    with pytest.raises(EmbeddingDimensionError):
        await run_ingest_source(
            worker_ctx,
            org_id="11111111-1111-1111-1111-111111111111",
            project_ids=["22222222-2222-2222-2222-222222222222"],
            source_id="33333333-3333-3333-3333-333333333333",
            source_type="manual",
            config={"content_type": "text/plain", "filename": "doc.txt"},
            storage_key="11111111-1111-1111-1111-111111111111/"
            "33333333-3333-3333-3333-333333333333/doc.txt",
            job_try=1,
            max_tries=4,
        )

    failed_writes = [c for c in _FakeChunkRepo.calls if c[1] == "failed"]
    assert len(failed_writes) == 1, f"Expected one 'failed' write, got {_FakeChunkRepo.calls!r}"
    raw = failed_writes[0][2]
    assert raw is not None and raw.startswith(PERSISTENCE_FAILURE_PREFIX), raw
    assert failure_code("failed", raw) == "persistence_failed"
    assert [c for c in _FakeChunkRepo.calls if c[1] == "queued"] == []


# ---------------------------------------------------------------------------
# job_timeout: a CANCELLED job must not leave the source claiming it is queued.
#
# `asyncio.CancelledError` inherits from BaseException, so the worker's
# `except Exception` could never see it. On 2026-08-16 a job cancelled by arq's
# `job_timeout` after 8 h 29 m wrote NO status at all: arq recorded `j_failed=1`
# and dropped the job, while the row kept reporting "En cola" forever with
# nothing left in the queue that would ever revisit it.
#
# The cancellation is injected at `get_object` because that is how it arrives in
# production — delivered at whatever `await` the task is suspended on (the real
# traceback showed it landing inside the Bedrock adapter's `asyncio.to_thread`).
# ---------------------------------------------------------------------------


async def test_cancelled_job_writes_a_timeout_status_instead_of_staying_queued(
    worker_ctx: dict[str, Any],
) -> None:
    """The producer half: a cancelled job MUST still mark the source failed."""
    import asyncio

    from mobeats_kb.application.use_cases.ingest_document import TIMEOUT_FAILURE_PREFIX
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    worker_ctx["storage"] = _RaisingStorage(asyncio.CancelledError())

    with pytest.raises(asyncio.CancelledError):
        await run_ingest_source(
            worker_ctx,
            org_id="11111111-1111-1111-1111-111111111111",
            project_ids=["22222222-2222-2222-2222-222222222222"],
            source_id="33333333-3333-3333-3333-333333333333",
            source_type="manual",
            config={"content_type": "text/plain", "filename": "doc.txt"},
            storage_key="11111111-1111-1111-1111-111111111111/"
            "33333333-3333-3333-3333-333333333333/doc.txt",
        )

    failed_writes = [c for c in _FakeChunkRepo.calls if c[1] == "failed"]
    assert len(failed_writes) == 1, (
        "A cancelled job must write exactly one 'failed' status. Zero writes is "
        "the defect this test exists for: the row stays 'queued' while arq has "
        f"already given up on the job. calls={_FakeChunkRepo.calls!r}"
    )
    raw = failed_writes[0][2]
    assert raw is not None and raw.startswith(TIMEOUT_FAILURE_PREFIX), (
        f"Expected the dedicated timeout sentinel, got {raw!r}"
    )


async def test_cancellation_classifies_as_timeout_not_persistence_or_unknown(
    worker_ctx: dict[str, Any],
) -> None:
    """The consumer half: the closed-set code must be its own, honest value.

    `persistence_failed` would be doubly wrong here — its copy asserts the file
    was read (a cancellation can land before any read) and instructs an unchanged
    re-upload, which re-runs the identical work against the identical budget and
    times out again. `unknown` would degrade to the generic message this closed
    set exists to eliminate.
    """
    import asyncio

    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    worker_ctx["storage"] = _RaisingStorage(asyncio.CancelledError())

    with pytest.raises(asyncio.CancelledError):
        await run_ingest_source(
            worker_ctx,
            org_id="11111111-1111-1111-1111-111111111111",
            project_ids=["22222222-2222-2222-2222-222222222222"],
            source_id="33333333-3333-3333-3333-333333333333",
            source_type="manual",
            config={"content_type": "text/plain", "filename": "doc.txt"},
            storage_key="11111111-1111-1111-1111-111111111111/"
            "33333333-3333-3333-3333-333333333333/doc.txt",
        )

    raw = [c for c in _FakeChunkRepo.calls if c[1] == "failed"][0][2]
    code = failure_code("failed", raw)

    assert code == "timeout_failed", f"Expected 'timeout_failed', got {code!r} for raw={raw!r}"
