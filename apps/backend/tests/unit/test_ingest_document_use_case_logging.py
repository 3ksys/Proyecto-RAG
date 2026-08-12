"""Unit tests: IngestDocumentUseCase logs source_id for the two failure
classes (parse_failed, no_text_extracted) that never raise and therefore
never reach infrastructure/workers/ingest.py's outer failure log
(sources-debt-paydown, review correction — RESIL-003).

Without these log lines, the correlation id SourceList.tsx renders (design.md
D8's "grep worker logs" operator path) had no matching log line at all for
these two classes — the most common real-world upload failures (a corrupt
file, or a scanned document with no extractable text). `enqueue_failed`
(routers/sources.py) and `invalid_job_payload` (workers/ingest.py) already
logged source_id; this file closes the gap for the remaining two.

Spec: chunking-bge-tokenizer (unrelated) — no dedicated spec section covers
worker log content; this guards the operator-observability property
SourceList.tsx's docstring advertises.
"""

from __future__ import annotations

import logging

import pytest

from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.application.use_cases.ingest_document import (
    PARSE_FAILURE_PREFIX,
    IngestDocumentUseCase,
)

# ---------------------------------------------------------------------------
# Minimal fakes — only what IngestDocumentUseCase.execute() touches before
# either early-return branch under test.
# ---------------------------------------------------------------------------


class _FakeStorage:
    async def get_object(self, bucket: str, key: str) -> bytes:
        return b"raw-bytes"

    async def put_object(self, bucket: str, key: str, data: bytes, content_type: str) -> None:
        return None


class _FakeChunkRepo:
    def __init__(self) -> None:
        self.status_updates: list[tuple[str, str, str | None]] = []

    async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool:
        return False

    async def update_source_status(
        self, source_id: str, status: str, error_message: str | None = None
    ) -> None:
        self.status_updates.append((source_id, status, error_message))


class _RaisingParser:
    def parse(self, raw: bytes) -> str:
        raise ValueError("corrupt PDF stream")


class _RaisingParserFactory:
    def get_parser(self, content_type: str) -> _RaisingParser:
        return _RaisingParser()


class _EmptyTextParser:
    def parse(self, raw: bytes) -> str:
        return "   "  # whitespace only — triggers the "no text extracted" branch


class _EmptyTextParserFactory:
    def get_parser(self, content_type: str) -> _EmptyTextParser:
        return _EmptyTextParser()


_LOGGER_NAME = "mobeats_kb.application.use_cases.ingest_document"


async def test_parse_failure_logs_source_id_for_operator_correlation(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A parser exception must log source_id — this path returns None (never
    raises past execute()), so it never reaches ingest.py's outer
    `except Exception` handler, the ONLY other worker log site that carries
    source_id.
    """
    source_id = "src-parse-failure-1"
    chunk_repo = _FakeChunkRepo()
    use_case = IngestDocumentUseCase(
        storage=_FakeStorage(),  # type: ignore[arg-type]
        parser_factory=_RaisingParserFactory(),
        chunking_service=ChunkingService(),
        chunk_repo=chunk_repo,  # type: ignore[arg-type]
    )

    with caplog.at_level(logging.WARNING, logger=_LOGGER_NAME):
        result = await use_case.execute(
            org_id="org-1",
            project_id="proj-1",
            source_id=source_id,
            source_type="manual",
            storage_key="org-1/src-parse-failure-1/doc.pdf",
            content_type="application/pdf",
        )

    assert result is None
    assert chunk_repo.status_updates == [
        (source_id, "failed", f"{PARSE_FAILURE_PREFIX}corrupt PDF stream")
    ]
    assert any(source_id in record.getMessage() for record in caplog.records), (
        f"Expected a log record carrying source_id={source_id!r}, "
        f"got: {[r.getMessage() for r in caplog.records]}"
    )


async def test_no_text_extracted_logs_source_id_for_operator_correlation(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Empty extracted text must log source_id for the same reason as above
    — this branch is a plain `if`, not an exception, so it never raises
    either.
    """
    source_id = "src-no-text-1"
    chunk_repo = _FakeChunkRepo()
    use_case = IngestDocumentUseCase(
        storage=_FakeStorage(),  # type: ignore[arg-type]
        parser_factory=_EmptyTextParserFactory(),
        chunking_service=ChunkingService(),
        chunk_repo=chunk_repo,  # type: ignore[arg-type]
    )

    with caplog.at_level(logging.WARNING, logger=_LOGGER_NAME):
        result = await use_case.execute(
            org_id="org-1",
            project_id="proj-1",
            source_id=source_id,
            source_type="manual",
            storage_key="org-1/src-no-text-1/doc.pdf",
            content_type="application/pdf",
        )

    assert result is None
    assert chunk_repo.status_updates == [(source_id, "failed", "No text extracted from document")]
    assert any(source_id in record.getMessage() for record in caplog.records), (
        f"Expected a log record carrying source_id={source_id!r}, "
        f"got: {[r.getMessage() for r in caplog.records]}"
    )
