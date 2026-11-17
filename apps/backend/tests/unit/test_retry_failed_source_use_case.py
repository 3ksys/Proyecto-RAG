"""Unit tests: retrying a `failed` source (reintentar-fuentes-fallidas).

Spec: ``ingestion-pipeline`` §reintento-de-fuente-fallida-con-lista-cerrada-de-codigos and
``api-endpoints`` §post-retry-reencola-una-fuente-fallida-reintentable (the audit log line).

The use case runs against in-memory doubles that RECORD the order of every call — a
repository scope that logs its commit and a queue that logs its enqueue — because the
properties under test are orderings and refusals: the flip is committed before the
enqueue, a non-retryable code is refused without a single write, and a failed enqueue
puts the PREVIOUS diagnostic back. The SQL predicate of the conditional flip can only be
proven against Postgres and lives in ``tests/integration/test_source_repository_retry.py``.
"""

from __future__ import annotations

import copy
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Any

import pytest

from mobeats_kb.application.services.failure_codes import (
    FAILURE_CODES,
    RETRYABLE_FAILURE_CODES,
)
from mobeats_kb.application.use_cases.retry_failed_source import (
    INGEST_TASK,
    RetryEnqueueError,
    RetryFailedSourceUseCase,
    SourceNotFoundError,
    SourceNotRetryableError,
)
from mobeats_kb.ports.source_repository_port import (
    RequeuedSource,
    RetryCandidate,
    SourceRepositoryPort,
)

_EXPECTED_RETRYABLE = {
    "embedding_throttled",
    "orphaned",
    "persistence_failed",
    "enqueue_failed",
    "storage_failed",
    "timeout_failed",
}

_EXPECTED_NON_RETRYABLE = {
    "parse_failed",
    "no_text_extracted",
    "drive_fetch_failed",
    "drive_too_large",
    "invalid_job_payload",
    "unknown",
}

_ORG = "11111111-1111-1111-1111-111111111111"
_COLLECTION = "22222222-2222-2222-2222-222222222222"
_SOURCE = "33333333-3333-3333-3333-333333333333"


def test_retryable_failure_codes_are_exactly_the_closed_allowlist() -> None:
    """The allowlist is the closed six, and it partitions the closed set of codes.

    Pinned as an exact set on BOTH sides: adding a code to the allowlist, or a new code
    to the closed set without deciding which side it falls on, turns this red.
    """
    assert set(RETRYABLE_FAILURE_CODES) == _EXPECTED_RETRYABLE
    assert isinstance(RETRYABLE_FAILURE_CODES, frozenset)
    assert set(FAILURE_CODES) == _EXPECTED_RETRYABLE | _EXPECTED_NON_RETRYABLE
    assert set(FAILURE_CODES) - set(RETRYABLE_FAILURE_CODES) == _EXPECTED_NON_RETRYABLE
    assert "unknown" not in RETRYABLE_FAILURE_CODES


# --------------------------------------------------------------------------- #
# Doubles: one source row, a transactional scope that records its commits, and a
# queue that records (or refuses) its enqueue — all into ONE ordered event list.
# --------------------------------------------------------------------------- #


class _Row:
    def __init__(self, *, status: str, error: str | None, filename: str = "doc.txt") -> None:
        self.status = status
        self.config: dict[str, object] = {
            "type": "manual",
            "filename": filename,
            "content_type": "text/plain",
        }
        if error is not None:
            self.config["error"] = error


class _FakeRepository(SourceRepositoryPort):
    """The SQL contract of the real adapter, over one in-memory row.

    ``flip_diagnostic`` simulates a race: the row's diagnostic CHANGES between the
    candidate read and the flip (another actor failed it again with a different code).
    """

    def __init__(self, store: _Store) -> None:
        self._store = store

    async def insert(self, source: object) -> None:  # pragma: no cover - unused
        raise NotImplementedError

    async def soft_delete(self, source_id: str, collection_id: str) -> Any:  # pragma: no cover
        raise NotImplementedError

    async def find_active_by_name(self, collection_id: str, name: str) -> Any:  # pragma: no cover
        raise NotImplementedError

    async def repoint_manual_payload(  # pragma: no cover - unused
        self, source_id: str, collection_id: str, storage_key: str, config: dict[str, object]
    ) -> str | None:
        raise NotImplementedError

    async def find_retry_candidate(
        self, source_id: str, collection_id: str
    ) -> RetryCandidate | None:
        self._store.events.append("find_retry_candidate")
        row = self._store.row
        if row is None or source_id != _SOURCE or collection_id != _COLLECTION:
            return None
        error = row.config.get("error")
        return RetryCandidate(
            id=_SOURCE, status=row.status, diagnostic=None if error is None else str(error)
        )

    async def requeue_failed(self, source_id: str, collection_id: str) -> RequeuedSource | None:
        self._store.events.append("requeue_failed")
        row = self._store.row
        if row is None or source_id != _SOURCE or collection_id != _COLLECTION:
            return None
        if self._store.race_status is not None:
            row.status = self._store.race_status
        if self._store.race_diagnostic is not None:
            row.config["error"] = self._store.race_diagnostic
        if row.status != "failed":
            return None
        previous = row.config.pop("error", None)
        row.status = "queued"
        return RequeuedSource(
            id=_SOURCE,
            org_id=_ORG,
            collection_id=_COLLECTION,
            source_type="manual",
            config=dict(row.config),
            storage_key=f"{_ORG}/{_SOURCE}/doc.txt",
            previous_diagnostic=None if previous is None else str(previous),
        )

    async def restore_failed(self, source_id: str, previous_diagnostic: str | None) -> bool:
        self._store.events.append(f"restore_failed:{previous_diagnostic}")
        row = self._store.row
        if row is None or row.status != "queued":
            return False
        row.status = "failed"
        if previous_diagnostic is not None:
            row.config["error"] = previous_diagnostic
        return True


class _Store:
    def __init__(self, row: _Row | None) -> None:
        self.row = row
        self.events: list[str] = []
        self.race_status: str | None = None
        self.race_diagnostic: str | None = None

    @asynccontextmanager
    async def scope(self) -> AsyncIterator[SourceRepositoryPort]:
        """One transaction: committed on a clean exit, rolled back on an exception."""
        snapshot = copy.deepcopy(self.row)
        self.events.append("begin")
        try:
            yield _FakeRepository(self)
        except BaseException:
            self.row = snapshot
            self.events.append("rollback")
            raise
        self.events.append("commit")


class _Queue:
    def __init__(self, store: _Store, *, refuse: bool = False) -> None:
        self._store = store
        self._refuse = refuse
        self.enqueued: list[tuple[str, dict[str, Any]]] = []

    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        self._store.events.append("enqueue")
        if self._refuse:
            raise ConnectionError("Valkey refused the connection")
        self.enqueued.append((task_name, payload))
        return "job-1"


def _use_case(store: _Store, queue: _Queue) -> RetryFailedSourceUseCase:
    return RetryFailedSourceUseCase(repository_scope=store.scope, queue=queue)


def _writes(store: _Store) -> list[str]:
    return [e for e in store.events if e == "requeue_failed" or e.startswith("restore_failed")]


# --------------------------------------------------------------------------- #
# Ordering, refusal, restoration
# --------------------------------------------------------------------------- #


async def test_retry_use_case_commits_the_flip_before_enqueueing() -> None:
    store = _Store(_Row(status="failed", error="embedding_throttled: saturated"))
    queue = _Queue(store)

    accepted = await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)

    flip = store.events.index("requeue_failed")
    commit_after_flip = store.events.index("commit", flip)
    assert commit_after_flip < store.events.index("enqueue"), store.events
    assert accepted.source_id == _SOURCE
    assert accepted.job_id == "job-1"
    assert accepted.previous_failure_code == "embedding_throttled"
    # The payload is the one upload sends, rebuilt from the row, without the diagnostic.
    assert queue.enqueued == [
        (
            INGEST_TASK,
            {
                "org_id": _ORG,
                "project_ids": [_COLLECTION],
                "source_id": _SOURCE,
                "source_type": "manual",
                "config": {"type": "manual", "filename": "doc.txt", "content_type": "text/plain"},
                "storage_key": f"{_ORG}/{_SOURCE}/doc.txt",
            },
        )
    ]
    assert store.row is not None and store.row.status == "queued"
    assert "error" not in store.row.config


@pytest.mark.parametrize("code", sorted(_EXPECTED_NON_RETRYABLE - {"unknown"}))
async def test_retry_use_case_refuses_a_non_retryable_code_without_enqueueing(code: str) -> None:
    diagnostic = {
        "parse_failed": "parse_failed: Invalid PDF header",
        "no_text_extracted": "No text extracted from document",
        "drive_fetch_failed": "drive_fetch_failed: export refused",
        "drive_too_large": "drive_too_large: 300 MB",
        "invalid_job_payload": "run_ingest_source: project_ids is empty",
    }[code]
    store = _Store(_Row(status="failed", error=diagnostic))
    queue = _Queue(store)

    with pytest.raises(SourceNotRetryableError) as refused:
        await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)

    assert refused.value.failure_code == code
    assert queue.enqueued == []
    assert "enqueue" not in store.events
    assert _writes(store) == [], f"a refused retry wrote: {store.events}"
    assert store.row is not None and store.row.status == "failed"
    assert store.row.config["error"] == diagnostic


async def test_retry_use_case_refuses_an_unclassifiable_diagnostic_without_enqueueing() -> None:
    """``unknown`` and a ``failed`` row with no diagnostic at all are not retryable."""
    for error in ("some text no sentinel matches", None):
        store = _Store(_Row(status="failed", error=error))
        queue = _Queue(store)
        with pytest.raises(SourceNotRetryableError):
            await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)
        assert _writes(store) == [] and queue.enqueued == []


@pytest.mark.parametrize("status", ["queued", "processing", "completed"])
async def test_retry_use_case_refuses_a_source_that_is_not_failed(status: str) -> None:
    store = _Store(_Row(status=status, error=None))
    queue = _Queue(store)

    with pytest.raises(SourceNotRetryableError) as refused:
        await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)

    assert refused.value.status == status
    assert _writes(store) == [] and queue.enqueued == []


async def test_retry_use_case_reports_an_absent_source_as_not_found() -> None:
    store = _Store(None)
    queue = _Queue(store)

    with pytest.raises(SourceNotFoundError):
        await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)
    with pytest.raises(SourceNotFoundError):
        await _use_case(_Store(_Row(status="failed", error="orphaned: x")), queue).execute(
            collection_id="99999999-9999-9999-9999-999999999999", source_id=_SOURCE
        )
    assert queue.enqueued == []


async def test_retry_use_case_refuses_when_the_source_stops_being_failed_before_the_flip() -> None:
    """Read says retryable, but another actor moves the row before the conditional flip."""
    store = _Store(_Row(status="failed", error="orphaned: lost"))
    store.race_status = "processing"
    queue = _Queue(store)

    with pytest.raises(SourceNotRetryableError):
        await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)

    assert queue.enqueued == []
    assert store.row is not None and store.row.status == "processing"


async def test_retry_use_case_restores_when_the_flipped_diagnostic_is_not_retryable() -> None:
    """Race guard: the diagnostic the flip REMOVED is re-classified, not the one read."""
    store = _Store(_Row(status="failed", error="orphaned: lost"))
    store.race_diagnostic = "drive_fetch_failed: export refused"
    queue = _Queue(store)

    with pytest.raises(SourceNotRetryableError) as refused:
        await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)

    assert refused.value.failure_code == "drive_fetch_failed"
    assert queue.enqueued == []
    assert "restore_failed:drive_fetch_failed: export refused" in store.events
    assert store.row is not None and store.row.status == "failed"
    assert store.row.config["error"] == "drive_fetch_failed: export refused"


async def test_retry_use_case_restores_the_previous_diagnostic_when_enqueue_fails() -> None:
    store = _Store(_Row(status="failed", error="orphaned: worker vanished"))
    queue = _Queue(store, refuse=True)

    with pytest.raises(RetryEnqueueError) as failed:
        await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)

    assert isinstance(failed.value.__cause__, ConnectionError)
    restore = store.events.index("restore_failed:orphaned: worker vanished")
    assert store.events.index("enqueue") < restore
    assert store.events.index("commit", restore) > restore, "the restore was not committed"
    assert store.row is not None and store.row.status == "failed"
    assert store.row.config["error"] == "orphaned: worker vanished"


# --------------------------------------------------------------------------- #
# The audit line, on the REAL root logger
# --------------------------------------------------------------------------- #


class _RootRecords(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
        self.records: list[logging.LogRecord] = []
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)
        self.lines.append(self.format(record))


@pytest.fixture
def restore_root_logger() -> Iterator[None]:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        yield
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


def _start_real_logging() -> _RootRecords:
    """The app's REAL logging configuration, then a handler on the REAL root logger.

    Not ``caplog``: it installs its own handler and level, so a ``.info`` -> ``.debug``
    mutation would still be captured and the test would pass with production silent.
    """
    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests, configure_logging

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.WARNING)
    _reset_log_configured_for_tests()
    configure_logging("INFO")
    handler = _RootRecords()
    root.addHandler(handler)
    return handler


async def test_an_accepted_retry_logs_ids_and_previous_code_without_customer_content(
    restore_root_logger: None,
) -> None:
    diagnostic = "embedding_throttled: DIAG-SECRET-7f3a quota for customer acme"
    filename = "NAME-SECRET-9c1e acuerdo confidencial.pdf"
    store = _Store(_Row(status="failed", error=diagnostic, filename=filename))
    queue = _Queue(store)
    handler = _start_real_logging()

    await _use_case(store, queue).execute(collection_id=_COLLECTION, source_id=_SOURCE)

    info = [r for r in handler.records if r.levelno >= logging.INFO]
    assert len(info) == 1, handler.lines
    record = info[0]
    assert record.levelno == logging.INFO
    message = record.getMessage()
    for expected in (_ORG, _COLLECTION, _SOURCE, "embedding_throttled"):
        assert expected in message, message
    for line in handler.lines:
        assert "DIAG-SECRET" not in line and "NAME-SECRET" not in line, line
        assert "acme" not in line and "acuerdo" not in line, line
