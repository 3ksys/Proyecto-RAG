"""Unit tests: the emitter half of ``PostgresDriveSyncEventLogRepository``.

``drive-sync-event-log``, cluster 3 (units **3.2** and **3.3**). Design **D3**
(bounded row width) and **D9** (the event is emitted BEFORE its transition, with
the same role and the same GUC -- NOT in the same transaction). Spec: ``drive-sync-event-log``
§``retencion-sin-limite-con-ancho-acotado-y-senal-de-deterioro``, feet 1 and 2.

WHY A RECORDING ENGINE AND NOT A CONTAINER
-------------------------------------------
The property under test is "ONE multi-row ``INSERT`` per batch, never a round
trip per file". A real database cannot show it: 200 rows land the same way
whether they arrived in one statement or in two hundred, so a container would
answer "the rows are there" to a question about HOW they got there. The
statement itself is the evidence, and only a recording connection has it.

The complementary half — that the rows really persist, under the real role and
the real policy — is integration work and lives in
``tests/integration/test_drive_sync_event_log_listing.py``. Neither file is
sufficient alone, which is why both exist.

WHAT "EMITTED IN BATCHES" MEANS ON EACH SIDE OF THE PORT
---------------------------------------------------------
Here it means the ADAPTER turns a batch into one statement. The other half —
that the engine calls ``emit`` once per batch instead of once per file — is a
property of the call sites and lands with them (cluster 4). The port signature
(``Sequence``) is what makes both halves possible, and it has its own test in
``tests/unit/test_drive_sync_event_log_port.py``.

STRICT TDD: written BEFORE
``infrastructure/persistence/postgres/drive_sync_event_log_repository.py``
existed (RED -> GREEN).
"""

from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from typing import Any

import pytest

from mobeats_kb.application.services.drive_sync_events import MESSAGE_MAX_LENGTH
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_event_log_repository import (
    PostgresDriveSyncEventLogRepository,
)
from mobeats_kb.ports.drive_sync_event_log_port import DriveSyncEvent, DriveSyncRun

ORG = str(uuid.uuid4())
OTHER_ORG = str(uuid.uuid4())
RUN = str(uuid.uuid4())
COLLECTION = str(uuid.uuid4())


class _RecordingConnection:
    """Captures every statement instead of running it."""

    def __init__(self) -> None:
        self.executed: list[tuple[str, Any]] = []

    async def execute(self, statement: Any, parameters: Any = None) -> None:
        self.executed.append((str(statement), parameters))

    def statements(self, keyword: str) -> list[tuple[str, Any]]:
        return [pair for pair in self.executed if pair[0].lstrip().upper().startswith(keyword)]


class _RecordingEngine:
    """The minimum surface ``begin()`` needs, with one shared connection."""

    def __init__(self) -> None:
        self.connection = _RecordingConnection()
        self.transactions = 0

    def begin(self) -> Any:
        @asynccontextmanager
        async def _begin() -> Any:
            self.transactions += 1
            yield self.connection

        return _begin()


def _event(**overrides: Any) -> DriveSyncEvent:
    base: dict[str, Any] = {
        "org_id": ORG,
        "run_id": RUN,
        "code": "discovered_initial",
        "severity": "info",
        "collection_id": COLLECTION,
        "file_id": "1AbC",
        "payload": {"file_name": "informe.docx", "mime_type": "application/pdf"},
    }
    base.update(overrides)
    return DriveSyncEvent(**base)


# ---------------------------------------------------------------------------
# 3.2 — one multi-row INSERT per batch, never one per file
# ---------------------------------------------------------------------------


async def test_initial_discovery_emits_events_in_batches() -> None:
    """200 files, ONE ``INSERT``, 200 value tuples.

    The listing of a real folder emits one event per file. A round trip per file
    turns the log into the bottleneck of the very sync it is supposed to
    describe, and the cost is paid exactly where the folder is biggest.

    Both halves matter and neither is enough: counting only the statements would
    pass for an ``INSERT`` that wrote a single row and dropped 199, and counting
    only the rows would pass for 200 separate statements.
    """
    engine = _RecordingEngine()
    repository = PostgresDriveSyncEventLogRepository(engine)  # type: ignore[arg-type]
    batch = [_event(file_id=f"file-{index}") for index in range(200)]

    await repository.emit(batch)

    inserts = engine.connection.statements("INSERT")
    assert len(inserts) == 1, f"the batch produced {len(inserts)} INSERTs instead of one"
    statement, parameters = inserts[0]
    assert "drive_sync_file_events" in statement
    assert statement.count("CAST(:org_id_") == len(batch), (
        "the single INSERT does not carry one value tuple per event"
    )
    assert parameters["file_id_0"] == "file-0"
    assert parameters[f"file_id_{len(batch) - 1}"] == f"file-{len(batch) - 1}"
    assert engine.transactions == 1


async def test_emit_names_the_tenant_in_the_same_transaction_as_the_insert() -> None:
    """The GUC and the rows travel together, or the rows never land.

    ``tenant_isolation_drive_sync_file_events`` has a ``WITH CHECK`` on the org
    GUC, so an ``INSERT`` in a transaction that never named its tenant is
    refused. Setting it in ANOTHER transaction would be worse than not setting
    it: ``set_config(..., true)`` is SET LOCAL, so it would already be gone.
    """
    engine = _RecordingEngine()
    repository = PostgresDriveSyncEventLogRepository(engine)  # type: ignore[arg-type]

    await repository.emit([_event()])

    first_statement, first_parameters = engine.connection.executed[0]
    assert "set_config" in first_statement
    assert first_parameters["org"] == ORG
    assert engine.transactions == 1, "the GUC and the INSERT must share one transaction"


async def test_an_empty_batch_writes_nothing_and_opens_no_transaction() -> None:
    """Nothing to say is not something to write.

    A tick where every file was skipped calls ``emit([])``; opening a
    transaction for it would spend a connection from the pool to do nothing.
    """
    engine = _RecordingEngine()
    repository = PostgresDriveSyncEventLogRepository(engine)  # type: ignore[arg-type]

    await repository.emit([])

    assert engine.connection.executed == []
    assert engine.transactions == 0


async def test_emit_refuses_a_batch_that_mixes_two_orgs() -> None:
    """One batch, one tenant — and the caller learns it here, not from RLS.

    A mixed batch is a caller bug. Postgres would catch it too, but as a
    ``WITH CHECK`` violation on one row of two hundred, which reads like a
    database problem instead of the programming error it is.
    """
    engine = _RecordingEngine()
    repository = PostgresDriveSyncEventLogRepository(engine)  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="org"):
        await repository.emit([_event(), _event(org_id=OTHER_ORG)])

    assert engine.connection.executed == [], "a refused batch must not have written anything"


async def test_the_payload_travels_as_declared_json_and_not_as_a_repr() -> None:
    """``payload`` reaches the driver as JSON text for the ``jsonb`` cast.

    A Python ``dict`` handed straight to asyncpg for a ``jsonb`` column is a
    ``str(dict)`` away from single quotes that no JSON parser accepts. Asserting
    the round trip through ``json.loads`` is what distinguishes the two.
    """
    engine = _RecordingEngine()
    repository = PostgresDriveSyncEventLogRepository(engine)  # type: ignore[arg-type]

    await repository.emit([_event(payload={"file_name": "informe.docx", "listed": 3})])

    _, parameters = engine.connection.statements("INSERT")[0]
    assert json.loads(parameters["payload_0"]) == {"file_name": "informe.docx", "listed": 3}


# ---------------------------------------------------------------------------
# 3.3 — the row is narrow BY DECLARATION, because retention is unlimited
# ---------------------------------------------------------------------------


async def test_event_message_is_truncated_to_the_declared_maximum() -> None:
    """A long message is cut to ``MESSAGE_MAX_LENGTH`` by the EMITTER.

    With no purge, what hurts is ``bytes x rows``, not rows. The database
    repeats the bound as a ``CHECK``, but that is the second line: it would
    reject this ``INSERT``, and since every call site emits BEFORE writing its
    transition and the emitter has no ``try/except`` (D9), the transition is
    never reached. Truncating here means a long message costs the log a
    truncation, never a lost transition.

    ``MESSAGE_MAX_LENGTH`` is imported rather than written as ``2000``: a test
    that repeats the number stays green when the constant changes and the
    emitter does not.
    """
    engine = _RecordingEngine()
    repository = PostgresDriveSyncEventLogRepository(engine)  # type: ignore[arg-type]
    long_message = "x" * (MESSAGE_MAX_LENGTH + 500)

    await repository.emit(
        [
            _event(code="fetch_failed", severity="error", message=long_message),
            _event(code="too_large", severity="error", message="corto"),
            _event(code="dispatched", severity="info", message=None),
        ]
    )

    _, parameters = engine.connection.statements("INSERT")[0]
    assert len(parameters["message_0"]) == MESSAGE_MAX_LENGTH
    assert long_message.startswith(parameters["message_0"]), "the cut must keep the PREFIX"
    # The other two are the non-vacuity: a truncation that also mangled short
    # messages, or turned None into "", would pass the assertion above alone.
    assert parameters["message_1"] == "corto"
    assert parameters["message_2"] is None


# ---------------------------------------------------------------------------
# 3.1 — record_run, the coarse grain
# ---------------------------------------------------------------------------


async def test_record_run_writes_one_row_with_the_counters_of_the_run() -> None:
    """The summary row carries ``events_emitted``, D3's deterioration signal.

    Nobody has measured a real folder yet: this counter is the first volume
    measurement this repo will have, and it is the number that reopens the
    retention decision before the table hurts rather than after.
    """
    engine = _RecordingEngine()
    repository = PostgresDriveSyncEventLogRepository(engine)  # type: ignore[arg-type]

    await repository.record_run(
        DriveSyncRun(
            org_id=ORG,
            run_id=RUN,
            kind="initial",
            collection_id=COLLECTION,
            outcome="ok",
            listed=412,
            events_emitted=412,
        )
    )

    inserts = engine.connection.statements("INSERT")
    assert len(inserts) == 1
    statement, parameters = inserts[0]
    assert "drive_sync_runs" in statement
    assert parameters["events_emitted"] == 412
    assert parameters["listed"] == 412
    assert parameters["outcome"] == "ok"
    assert parameters["kind"] == "initial"
