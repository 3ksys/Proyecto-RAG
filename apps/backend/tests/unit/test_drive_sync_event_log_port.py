"""Unit tests: ``DriveSyncEventLogPort`` — shape, purity, and the opaque cursor.

``drive-sync-event-log``, cluster 3 (units **3.1** and **3.4**). Design **D4**
(keyset pagination) and the "Interfaces / contratos" section. Spec:
``api-endpoints`` §``get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset``.

Precedent for this file's shape: ``tests/unit/test_conversation_repository_port.py``
— pure structural inspection plus pure functions. NO database, NO driver, NO
container; it runs in milliseconds with nothing installed but the package.

WHY A MALFORMED CURSOR MUST RAISE AND NOT RESTART THE LISTING
-------------------------------------------------------------
Degrading a bad cursor to "from the beginning" is the exact defect this cycle
exists to remove: the caller asks for page 40, receives page 1, and NOTHING
fails. The result is plausible and false, which is worse than an error because
no operator can tell it happened. So ``decode_cursor`` has no fallback branch at
all, and the battery below asserts it for every way a cursor can be broken —
each one a different failure of the same silent kind.

WHY THE CURSOR IS A PAIR AND NOT A TIMESTAMP
---------------------------------------------
``occurred_at`` is ``now()``, the instant of the TRANSACTION, so a multi-row
batch shares it to the microsecond. A cursor carrying only the instant makes the
page boundary ambiguous: the reader either repeats or drops the rest of the
batch. ``seq`` is the monotonic tie-break, and it exists for nothing else.

STRICT TDD: this file was written BEFORE
``ports/drive_sync_event_log_port.py`` existed (RED -> GREEN).
"""

from __future__ import annotations

import ast
import base64
import dataclasses
import inspect
import pathlib
from datetime import UTC, datetime

import pytest

from mobeats_kb.ports.drive_sync_event_log_port import (
    CorpusRunHealth,
    DriveSyncEvent,
    DriveSyncEventLogPort,
    DriveSyncEventPage,
    DriveSyncEventRecord,
    DriveSyncRun,
    EventCursor,
    InvalidEventCursor,
    decode_cursor,
    encode_cursor,
)

_BACKEND_DIR = pathlib.Path(__file__).resolve().parents[2]
_PORT_PATH = _BACKEND_DIR / "src" / "mobeats_kb" / "ports" / "drive_sync_event_log_port.py"


# ---------------------------------------------------------------------------
# 3.1 — the contract of design.md, method by method
# ---------------------------------------------------------------------------


def test_the_event_log_port_declares_the_five_methods_of_the_contract() -> None:
    """``emit``, ``record_run``, ``list_events`` and the two run-health reads: abstract, async.

    Abstract because a partial implementation that silently inherits a no-op
    ``emit`` would make the whole log disappear while every test with a double
    stayed green. The two reads of ``drive_sync_runs`` (design D7) live on this
    port because the runs table is part of the log.
    """
    abstract = DriveSyncEventLogPort.__abstractmethods__
    assert abstract == {
        "emit",
        "record_run",
        "list_events",
        "corpus_run_health",
        "corpus_failure_streak",
    }, sorted(abstract)

    for name in sorted(abstract):
        method = getattr(DriveSyncEventLogPort, name)
        assert inspect.iscoroutinefunction(method), f"{name} must be async"


def test_emit_takes_a_sequence_so_a_batch_is_one_call() -> None:
    """``emit`` receives a SEQUENCE, never one event.

    The signature is what makes "one round trip per batch" expressible at all
    (spec §``retencion-sin-limite-con-ancho-acotado-y-senal-de-deterioro``, foot
    2). A port whose ``emit`` took a single event would force the call site into
    N round trips and no adapter could fix it.
    """
    signature = inspect.signature(DriveSyncEventLogPort.emit)
    assert list(signature.parameters) == ["self", "events"]
    assert "Sequence" in str(signature.parameters["events"].annotation)


def test_list_events_is_keyword_only_and_carries_the_keyset_cursor() -> None:
    """The reading side: collection, limit, opaque cursor and the file filter.

    ``file_id`` is here because the SPEC requires it
    (``api-endpoints`` §"Filtro por archivo") while ``design.md`` left it out of
    the minimum scope (Q3). The spec wins, and the index the migration already
    created (``ix_drive_sync_file_events_file``) is what makes it cheap.

    ``org_id`` is here for the same reason every method of
    ``DriveSyncRepositoryPort`` carries it: the adapter owns its transaction and
    has to NAME the tenant with ``set_config(..., true)``. A port that could not
    name the org would push "did somebody set the GUC?" back onto every caller.
    """
    signature = inspect.signature(DriveSyncEventLogPort.list_events)
    assert list(signature.parameters) == [
        "self",
        "org_id",
        "collection_ids",
        "limit",
        "before",
        "file_id",
        "unattributed",
    ]
    for name, parameter in signature.parameters.items():
        if name == "self":
            continue
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY, (
            f"{name} must be keyword-only: four scalars in a row is how a caller "
            "swaps two of them and the listing quietly answers another question"
        )
    assert signature.parameters["before"].default is None
    assert signature.parameters["file_id"].default is None
    # `unattributed` pide EL OTRO BUCKET: los eventos sin coleccion, que son los
    # unicos que llevan `unattributed`, `cursor_held` y `budget_starved`. El
    # default es `False` porque el listado de la coleccion es la pregunta
    # ordinaria; invertirlo haria que todo llamante existente cambiara de
    # respuesta sin cambiar una linea.
    assert signature.parameters["unattributed"].default is False


@pytest.mark.parametrize(
    ("name", "parameters"),
    [
        ("corpus_run_health", ["self", "org_id", "collection_ids"]),
        ("corpus_failure_streak", ["self", "org_id", "drive_id"]),
    ],
)
def test_the_run_health_reads_are_keyword_only_and_name_the_tenant(
    name: str, parameters: list[str]
) -> None:
    """Both reads name the org (the adapter sets the GUC) and take keywords only."""
    signature = inspect.signature(getattr(DriveSyncEventLogPort, name))
    assert list(signature.parameters) == parameters
    for parameter_name, parameter in signature.parameters.items():
        if parameter_name != "self":
            assert parameter.kind is inspect.Parameter.KEYWORD_ONLY, parameter_name


def test_corpus_run_health_carries_the_fields_of_the_design() -> None:
    """The entry the API serializes and the worker alerts on (design, Interfaces)."""
    assert set(CorpusRunHealth.__dataclass_fields__) == {
        "drive_id",
        "collection_ids",
        "consecutive_failures",
        "failing_since",
        "last_error_code",
        "last_run_id",
        "last_run_at",
        "last_outcome",
        # Correction RESILIENCE-001: the held cursor, so an indefinite hold alerts.
        "held_runs",
        "cursor_held_since",
    }


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (
            DriveSyncEvent,
            {
                "org_id",
                "run_id",
                "code",
                "severity",
                "collection_id",
                "file_id",
                "source_id",
                "message",
                "payload",
            },
        ),
        (
            DriveSyncRun,
            {
                "org_id",
                "run_id",
                "kind",
                "drive_id",
                "collection_id",
                "started_at",
                "finished_at",
                "outcome",
                "drained",
                "dispatched",
                "skipped",
                "failed",
                "listed",
                "events_emitted",
                "error_code",
            },
        ),
        (
            DriveSyncEventRecord,
            {
                "id",
                "seq",
                "org_id",
                "run_id",
                "collection_id",
                "file_id",
                "source_id",
                "code",
                "severity",
                "occurred_at",
                "message",
                "payload",
                # Not a column: the name RESOLVED by the reader, payload first
                # and state as fallback (`resolve_event_file_name`).
                "file_name",
            },
        ),
        (DriveSyncEventPage, {"events", "next_cursor"}),
        (EventCursor, {"occurred_at", "seq"}),
    ],
)
def test_the_projections_carry_exactly_the_declared_columns(
    record: type, expected: set[str]
) -> None:
    """Each projection mirrors its table, and nothing more.

    ``DriveSyncEventPage`` deliberately has NO total (D4): a ``COUNT(*)`` over
    the largest table of the system is precisely the query that degrades, and an
    estimate would be a number that lies. Asserting the field SET is what makes
    adding ``total`` a failing test instead of a quiet regression.
    """
    assert {field.name for field in dataclasses.fields(record)} == expected


def test_the_page_has_no_total_under_any_name() -> None:
    """The negative half of the rule above, spelled out.

    Written separately because the set equality passes the day somebody renames
    ``next_cursor`` to ``total`` AND updates the expectation in the same diff.
    This one names the forbidden concept.
    """
    names = {field.name for field in dataclasses.fields(DriveSyncEventPage)}
    for forbidden in ("total", "total_count", "count", "estimated_total", "offset"):
        assert forbidden not in names, f"D4 forbids {forbidden!r} on the page"


def test_the_port_module_imports_no_driver_and_no_sdk() -> None:
    """``ports/`` is pure: the contract may not know how it is persisted.

    ``import-linter`` already forbids it at the package level; this asserts it on
    THIS file so the red arrives in the unit suite, seconds after the mistake,
    instead of at the lint gate.
    """
    tree = ast.parse(_PORT_PATH.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
    assert not imported & {"sqlalchemy", "asyncpg", "fastapi", "pydantic"}, sorted(imported)


# ---------------------------------------------------------------------------
# 3.4 — the opaque cursor: round trip, and NO degradation
# ---------------------------------------------------------------------------


def test_the_cursor_round_trips_the_instant_and_the_tie_break() -> None:
    """Encode then decode returns the same pair, microseconds included.

    The microseconds are not decoration: two rows of one batch differ by zero
    microseconds, so a codec that truncated them would make the pair useless as
    a boundary — which is the whole reason ``seq`` is in there.
    """
    cursor = EventCursor(occurred_at=datetime(2026, 9, 18, 14, 3, 2, 123456, tzinfo=UTC), seq=8419)
    assert decode_cursor(encode_cursor(cursor)) == cursor


def test_the_cursor_is_opaque_to_the_caller() -> None:
    """The wire form leaks neither the timestamp nor the sequence in the clear.

    Opacity is what keeps the pair an IMPLEMENTATION detail: a client that reads
    ``seq`` out of the cursor starts to depend on it, and the page boundary stops
    being ours to change.
    """
    encoded = encode_cursor(
        EventCursor(occurred_at=datetime(2026, 9, 18, 14, 3, 2, 123456, tzinfo=UTC), seq=8419)
    )
    assert "8419" not in encoded
    assert "2026-09-18" not in encoded


def _wire(raw: bytes) -> str:
    """Build a cursor-shaped wire value out of arbitrary bytes.

    Deliberately NOT ``encode_cursor``: the point is to hand the decoder inputs
    the encoder can never produce. Hand-written base64 literals were the first
    draft and were rejected — an unverified literal decodes to something other
    than what its test id claims, and the test then passes for the wrong reason.
    """
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


@pytest.mark.parametrize(
    "malformed",
    [
        pytest.param("", id="empty"),
        pytest.param("   ", id="blank"),
        pytest.param("not base64 !!", id="not-base64"),
        pytest.param(_wire(b"abc"), id="base64-without-the-separator"),
        pytest.param(_wire(b"2026-09-18T14:03:02+00:00|"), id="separator-without-the-seq"),
        pytest.param(_wire(b"|8419"), id="seq-without-the-instant"),
        pytest.param(_wire(b"not-a-date|12"), id="instant-is-not-a-date"),
        pytest.param(_wire(b"2026-09-18T14:03:02+00:00|ocho"), id="seq-is-not-an-integer"),
        pytest.param(_wire(b"2026-09-18T14:03:02|1"), id="instant-has-no-timezone"),
        pytest.param(_wire(b"\xff\xfe|1"), id="not-utf8"),
        pytest.param(_wire(b"2026-09-18T14:03:02+00:00|1|2"), id="one-field-too-many"),
    ],
)
def test_a_malformed_cursor_raises_instead_of_restarting_the_listing(malformed: str) -> None:
    """Every broken shape RAISES. None of them returns ``None`` or a default.

    This is the single most load-bearing assertion of the unit: the alternative
    implementation — ``try: ... except Exception: return None`` — passes every
    other test in this file, serves page 1 to somebody who asked for page 40, and
    reports success while doing it.

    The naive-datetime case is in the battery on purpose. ``occurred_at`` is
    ``timestamptz``; a cursor carrying a naive instant would compare against it
    under the SERVER's timezone, which is a boundary that moves with a
    configuration nobody in this codebase sets deliberately.
    """
    with pytest.raises(InvalidEventCursor):
        decode_cursor(malformed)


def test_the_decoder_has_no_branch_that_swallows_a_failure() -> None:
    """Structural: no ``except`` in ``decode_cursor`` returns a value.

    The battery above proves the CURRENT implementation raises. This proves the
    SHAPE that would let it stop raising cannot creep back in during a later
    refactor — a handler whose body returns is exactly how "just be lenient" is
    reintroduced, and it would still pass a test suite that only checks the happy
    path.
    """
    tree = ast.parse(_PORT_PATH.read_text(encoding="utf-8"))
    decoders = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "decode_cursor"
    ]
    assert len(decoders) == 1, "the parser did not find decode_cursor — it would pass vacuously"
    for handler in (node for node in ast.walk(decoders[0]) if isinstance(node, ast.ExceptHandler)):
        assert not any(isinstance(inner, ast.Return) for inner in ast.walk(handler)), (
            "an except handler in decode_cursor returns a value: that is the silent degradation"
        )


# ---------------------------------------------------------------------------
# Correccion del review, U6 — el MUST colgado de "la misma transaccion"
# ---------------------------------------------------------------------------

#: Los artefactos que afirmaban una atomicidad que el codigo no da, con lo que
#: cada uno tiene que decir hoy. La lista es EXPLICITA y no un barrido: un
#: barrido por la frase daria falsos positivos, porque el spec y el diseno la
#: NOMBRAN para explicar por que NO se exige.
#: Al archivar el cambio, el spec delta se fusiono en el spec VIVO y el resto
#: del cambio se movio a `openspec/changes/archive/`. Por eso el spec se guarda
#: por su ruta viva —que es la normativa, y la unica que alguien puede volver a
#: romper— y el diseno por su ruta archivada.
_D9_ARTIFACTS: dict[str, tuple[str, str]] = {
    "openspec/specs/drive-sync-event-log/spec.md": (
        "El emisor **MUST NOT** usar una conexion o transaccion distinta de la del motor",
        "El emisor **MUST** usar el **mismo rol**",
    ),
    "openspec/changes/archive/2026-09-19-drive-sync-event-log/design.md": (
        "### D9 — Los eventos de archivo van en **la misma transaccion**",
        "### D9 — Los eventos de archivo se emiten **ANTES** de la transicion",
    ),
    "apps/backend/src/mobeats_kb/ports/drive_sync_event_log_port.py": (
        "the event\ntravels in the transition's own transaction",
        "the event is\nemitted BEFORE its transition",
    ),
    "apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/"
    "drive_sync_event_log_repository.py": (
        "the file transition that shares it (D9)",
        "The transaction is NOT shared with the transition",
    ),
}


def test_no_artifact_claims_the_event_shares_the_transitions_transaction() -> None:
    """Un MUST colgado no lo atrapa ningun typecheck ni ninguna suite.

    El requirement normativo contenia SU PROPIA REFUTACION: veinte lineas mas
    arriba explicaba, medido contra el arbol, por que la transaccion no puede
    ser la misma, y despues lo prohibia. Y varios comentarios del motor citan D9
    como autoridad, asi que quien siguiera la cita leia una garantia
    bidireccional inexistente y podia "arreglar" el adapter hacia un refactor de
    16 metodos que ningun artefacto pide.

    Dos aserciones por archivo, y las dos hacen falta: la de AUSENCIA sola pasa
    si alguien borra el parrafo entero, y la de PRESENCIA sola pasa si alguien
    agrega el texto nuevo sin sacar el viejo.

    Los acentos se comparan sin tilde a proposito: el defecto que se persigue es
    la afirmacion, no la ortografia, y una comparacion con tildes se rompe por
    un motivo que no le importa a nadie.
    """
    # `tests/unit/x.py` -> `apps/backend` -> `apps` -> raiz del repo.
    root = pathlib.Path(__file__).resolve().parents[4]
    for relative, (forbidden, required) in _D9_ARTIFACTS.items():
        contents = _sin_tildes((root / relative).read_text(encoding="utf-8"))
        assert _sin_tildes(forbidden) not in contents, (
            f"{relative} sigue afirmando que el evento comparte la transaccion de "
            "la transicion; el arbol no la comparte y no la puede compartir"
        )
        assert _sin_tildes(required) in contents, (
            f"{relative} perdio la formulacion corregida: sin ella, la ausencia "
            "de la vieja tambien la cumple un borrado"
        )


def _sin_tildes(texto: str) -> str:
    return (
        texto.replace("\u00e1", "a")
        .replace("\u00e9", "e")
        .replace("\u00ed", "i")
        .replace("\u00f3", "o")
        .replace("\u00fa", "u")
    )
