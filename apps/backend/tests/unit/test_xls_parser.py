"""Unit tests for XLSParser (ingesta-xls).

Spec: openspec/changes/ingesta-xls/specs/text-parsers/spec.md (requirement
      xls-parser) and specs/xls-ingestion-memory-bound/spec.md (every
      requirement except the peak-memory ceiling, which lives in
      test_xls_memory_ceiling.py).

Strict TDD: this file MUST fail (RED, ModuleNotFoundError) before
`xls_parser.py` exists, then pass (GREEN) after.
"""

from __future__ import annotations

import datetime
import functools
import inspect
import io
import json
import os
import struct
import subprocess
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path

import pytest
import xlrd
import xlrd.book
import xlrd.compdoc
import xlrd.sheet
from openpyxl.utils.datetime import MAC_EPOCH, WINDOWS_EPOCH, from_excel

import mobeats_kb.infrastructure.parsers.xls_parser as xls_parser_module
import mobeats_kb.infrastructure.parsers.xlsx_parser as xlsx_parser_module
from mobeats_kb.api.settings import Settings, get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.xls_parser import XLSParser
from mobeats_kb.infrastructure.parsers.xlsx_bounds import ProjectionBudget
from mobeats_kb.infrastructure.parsers.xlsx_parser import XLSXParser
from tests.support import xls_corpus
from tests.support.xls_corpus import (
    Blank,
    DateSerial,
    EmptyText,
    ErrorCell,
    UncachedFormula,
)

_HOSTILE_ROWS = 65536  # BIFF8's full row range


@functools.cache
def _col255_every_row() -> bytes:
    """The padding attack: one one-character cell at column 255 on each of
    65536 rows (2.2 MB). Built once per session."""
    return xls_corpus.col255_padding(rows=_HOSTILE_ROWS)


@functools.cache
def _twenty_thousand_empty_sheets() -> bytes:
    return xls_corpus.empty_sheets(20_000)


class _OpenSpy:
    """Replaces ``xlrd.open_workbook``; records every call and delegates."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
        self._real = xlrd.open_workbook

    def __call__(self, *args: object, **kwargs: object) -> object:
        self.calls.append((args, kwargs))
        return self._real(*args, **kwargs)


@pytest.fixture
def open_spy(monkeypatch: pytest.MonkeyPatch) -> _OpenSpy:
    spy = _OpenSpy()
    monkeypatch.setattr(xlrd, "open_workbook", spy)
    return spy


@pytest.fixture
def sheet_log(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Records ``load i`` / ``unload i`` / ``release`` on every xlrd Book."""
    log: list[str] = []
    real_load = xlrd.book.Book.sheet_by_index
    real_unload = xlrd.book.Book.unload_sheet
    real_release = xlrd.book.Book.release_resources

    def load(self: xlrd.book.Book, index: int) -> object:
        log.append(f"load {index}")
        return real_load(self, index)

    def unload(self: xlrd.book.Book, index: int) -> None:
        log.append(f"unload {index}")
        real_unload(self, index)

    def release(self: xlrd.book.Book) -> None:
        log.append("release")
        real_release(self)

    monkeypatch.setattr(xlrd.book.Book, "sheet_by_index", load)
    monkeypatch.setattr(xlrd.book.Book, "unload_sheet", unload)
    monkeypatch.setattr(xlrd.book.Book, "release_resources", release)
    return log


def _parse_one_sheet(rows: list[list[object]], **kwargs: object) -> str:
    return XLSParser().parse(xls_corpus.build_xls([rows], **kwargs))  # type: ignore[arg-type]


# ===========================================================================
# xls-optimize-flag-guard — the xlrd asserts the guard depends on
# ===========================================================================


def test_xlrd_assert_bounds_the_optimize_guard_depends_on_still_exist() -> None:
    """The optimize guard exists because xlrd's ONLY per-sheet size bound is
    a pair of ``assert`` statements in ``Sheet.put_cell_ragged`` (2.0.2,
    ``xlrd/sheet.py:659-660``). If a future xlrd drops or rewrites them, the
    guard protects nothing and every declared peak is void: this tripwire
    fails first, before the pin in pyproject.toml is ever relaxed."""
    source = inspect.getsource(xlrd.sheet.Sheet.put_cell_ragged)

    assert "assert 0 <= colx < self.utter_max_cols" in source
    assert "assert 0 <= rowx < self.utter_max_rows" in source
    assert xlrd.__VERSION__ == "2.0.2"


def test_xls_parser_patches_the_unbounded_xlrd_handlers_at_import() -> None:
    """Importing ``xls_parser`` neutralises the three xlrd behaviours that are
    unbounded on hostile input (RISK-001, RISK-002). xlrd is pinned 2.0.2 and
    imported only by this module, so these patches have no other caller; if a
    future xlrd rewrites these methods the pin must be revisited before relying
    on the patches, which is why this tripwire sits next to the version pin."""
    assert xlrd.sheet.Sheet.handle_hlink is xls_parser_module._noop_handle_hlink
    assert xlrd.sheet.Sheet.handle_quicktip is xls_parser_module._noop_handle_quicktip
    assert xlrd.book.Book.get_record_parts is xls_parser_module._counting_get_record_parts
    assert xlrd.book.Book.getbof is xls_parser_module._versioned_getbof


# ===========================================================================
# xls-projection-budget — one parameterised ProjectionBudget for both formats
# ===========================================================================

# Captured verbatim from the UNPARAMETERISED class at HEAD bbe9bba0, before
# xlsx_bounds.py was edited (caps 3 rows / 4 cells / 5 bytes).
_XLSX_MESSAGES_BEFORE_PARAMETERISATION = (
    "XLSX worksheet has more than 3 rows (xlsx_max_rows exceeded).",
    "XLSX worksheet emits more than 4 cell values (xlsx_max_cells exceeded).",
    "XLSX projected output exceeds the configured cap of 5 bytes (xlsx_max_output_bytes).",
)


def _cross_each_cap(make: Callable[[], ProjectionBudget]) -> tuple[str, ...]:
    def rows(budget: ProjectionBudget) -> None:
        for _ in range(4):
            budget.charge_row()

    crossings: tuple[Callable[[ProjectionBudget], None], ...] = (
        rows,
        lambda budget: budget.charge_cells(5),
        lambda budget: budget.charge_output("123456"),
    )
    messages = []
    for cross in crossings:
        with pytest.raises(ParseError) as info:
            cross(make())
        messages.append(str(info.value))
    return tuple(messages)


def test_projection_budget_keeps_the_xlsx_messages_byte_identical() -> None:
    """Built through the SAME factory XLSXParser uses, so an XLS label or
    setting name leaking into the XLSX budget changes these bytes."""
    settings = Settings(xlsx_max_rows=3, xlsx_max_cells=4, xlsx_max_output_bytes=5)

    messages = _cross_each_cap(lambda: xlsx_parser_module._projection_budget(settings))

    assert messages == _XLSX_MESSAGES_BEFORE_PARAMETERISATION


def test_projection_budget_with_the_xls_label_names_the_xls_settings() -> None:
    messages = _cross_each_cap(
        lambda: ProjectionBudget(format_name="XLS", max_rows=3, max_cells=4, max_output_bytes=5)
    )

    assert messages == (
        "XLS worksheet has more than 3 rows (xls_max_rows exceeded).",
        "XLS worksheet emits more than 4 cell values (xls_max_cells exceeded).",
        "XLS projected output exceeds the configured cap of 5 bytes (xls_max_output_bytes).",
    )


# ===========================================================================
# xls-parser — C1 projection, same helpers and same bytes as XLSX
# ===========================================================================


def test_xls_rows_render_in_the_xlsx_c1_format_byte_for_byte() -> None:
    table: list[list[object]] = [
        ["Producto", "Precio", "Peso", "Alta", "Activo", "Nota"],
        ["Widget A", 120, 3.5, datetime.date(2024, 1, 5), True, None],
        ["Widget B", 7, 0.25, datetime.date(2023, 12, 31), False, "frágil"],
        ["Widget C", None, 10.75, datetime.date(1999, 6, 30), True, "último"],
    ]

    xls_text = XLSParser().parse(xls_corpus.build_xls([table], names=["Stock"]))
    xlsx_text = XLSXParser().parse(xls_corpus.build_xlsx([table], names=["Stock"]))

    assert xls_text == xlsx_text
    assert xls_text.split("\n")[0] == (
        "Stock | Producto: Widget A | Precio: 120 | Peso: 3.5 | Alta: 2024-01-05 | Activo: True."
    )


def test_xls_first_row_without_distinct_text_falls_back_to_column_letters() -> None:
    text = _parse_one_sheet([[1, "b"], ["x", "y"]])

    assert text == "Sheet1 | A: 1 | B: b.\nSheet1 | A: x | B: y."


def test_xls_integral_float_renders_as_int_and_fractional_float_keeps_its_decimals() -> None:
    text = _parse_one_sheet([["Entero", "Fraccion"], [120.0, 3.5]])

    assert text == "Sheet1 | Entero: 120 | Fraccion: 3.5."


def test_xls_date_cells_render_through_openpyxl_from_excel_in_both_datemodes() -> None:
    serial = 45000.25
    cell = DateSerial(serial, "YYYY-MM-DD HH:MM")
    text_1900 = _parse_one_sheet([["Fecha"], [cell]])
    text_1904 = _parse_one_sheet([["Fecha"], [cell]], dates_1904=True)

    expected_1900 = from_excel(serial, WINDOWS_EPOCH).isoformat()
    expected_1904 = from_excel(serial, MAC_EPOCH).isoformat()
    assert expected_1900 != expected_1904  # the two epochs really differ
    assert text_1900 == f"Sheet1 | Fecha: {expected_1900}."
    assert text_1904 == f"Sheet1 | Fecha: {expected_1904}."


def test_xls_time_only_date_cell_renders_as_a_time() -> None:
    text = _parse_one_sheet([["Hora"], [DateSerial(0.5, "hh:mm:ss")]])

    assert text == "Sheet1 | Hora: 12:00:00."


def test_xls_out_of_range_date_renders_as_value_error_text() -> None:
    text = _parse_one_sheet([["Fecha", "Item"], [DateSerial(3_000_000), "a"], [None, "b"]])

    assert text == "Sheet1 | Fecha: #VALUE! | Item: a.\nSheet1 | Item: b."


def test_xls_boolean_cell_renders_as_true_or_false() -> None:
    text = _parse_one_sheet([["Si", "No"], [True, False]])

    assert text == "Sheet1 | Si: True | No: False."


def test_xls_error_cell_renders_its_excel_error_text() -> None:
    text = _parse_one_sheet([["Ratio", "Ref"], [ErrorCell("#DIV/0!"), ErrorCell("#REF!")]])

    assert text == "Sheet1 | Ratio: #DIV/0! | Ref: #REF!."


def test_xls_unknown_error_code_renders_as_value_error_text() -> None:
    raw = xls_corpus.with_boolerr_error_code(
        xls_corpus.build_xls([[["Ratio", "Item"], [ErrorCell("#DIV/0!"), "a"]]]), 0x99
    )
    assert 0x99 not in xlrd.error_text_from_code

    text = XLSParser().parse(raw)

    assert text == "Sheet1 | Ratio: #VALUE! | Item: a."


def test_xls_empty_blank_and_empty_text_cells_are_omitted() -> None:
    text = _parse_one_sheet(
        [
            ["Uno", None, Blank(), EmptyText(), "Cinco"],
            ["a", None, Blank(), EmptyText(), "e"],
        ]
    )

    # Row 1 is still a header although it holds an empty, a blank and an
    # empty-text cell; the labels keep their own columns.
    assert text == "Sheet1 | Uno: a | Cinco: e."


@pytest.mark.parametrize(
    "rows",
    [
        pytest.param([[UncachedFormula("1+1")]], id="only-cell"),
        # Under a header the '' -> None mapping is what omits it: alone, the
        # '' cell would be consumed as a header row and hide that mapping
        # (a mutant keeping '' survived the only-cell case).
        pytest.param([["Total"], [UncachedFormula("1+1")]], id="under-a-header"),
    ],
)
def test_xls_uncached_formula_is_omitted_and_has_no_formula_text_fallback(
    rows: list[list[object]],
) -> None:
    raw = xls_corpus.build_xls([rows])

    assert XLSParser().parse(raw) == ""


def test_xls_merged_range_keeps_its_value_only_in_the_top_left_cell() -> None:
    raw = xls_corpus.build_xls([[["H1", "H2"]]], merges=[(0, 1, 2, 0, 1, "fusion")])

    text = XLSParser().parse(raw)

    assert text == "Sheet1 | H1: fusion."


def test_xls_hidden_sheet_is_included() -> None:
    raw = xls_corpus.build_xls(
        [[["Hoja"], ["visible"]], [["Hoja"], ["oculta"]]],
        names=["Vista", "Escondida"],
        hidden=frozenset({1}),
    )

    assert XLSParser().parse(raw) == "Vista | Hoja: visible.\nEscondida | Hoja: oculta."


def test_xls_sheets_project_in_workbook_order_with_their_names() -> None:
    raw = xls_corpus.build_xls([[[26]], [[1]], [[13]]], names=["Zeta", "Alfa", "Medio"])

    assert XLSParser().parse(raw) == "Zeta | A: 26.\nAlfa | A: 1.\nMedio | A: 13."


def test_xls_empty_workbook_returns_empty_string_for_no_text_extracted() -> None:
    raw = xls_corpus.build_xls([[], [[Blank(), Blank()], [None, Blank()]]])

    assert XLSParser().parse(raw) == ""


def test_xls_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_line_edges() -> None:
    """Same property as XLSX's: the C1 terminal period is the only signal
    ``ChunkingService`` uses to snap a chunk boundary to a row edge."""
    from mobeats_kb.application.services.chunking import ChunkingService

    rows: list[list[object]] = [["Producto", "Precio"]]
    rows += [[f"Item{i}", i * 10] for i in range(2000)]
    text = XLSParser().parse(xls_corpus.build_xls([rows]))
    assert len(text.split("\n")) == 2000

    chunks = ChunkingService(chunk_size=100, overlap_ratio=0.10).chunk(text)

    assert len(chunks) > 1, "fixture must be sized to force multiple chunks"
    for i, piece in enumerate(chunks[:-1]):
        assert piece.rstrip().endswith("."), f"chunk {i} cuts a row: {piece[-60:]!r}"


def test_xls_biff5_excel95_workbook_is_parsed() -> None:
    raw = xls_corpus.biff5_workbook("Hoja95", [["Producto", "Precio"], ["Widget", "120"]])
    assert raw[:8] == xls_corpus.OLE2_SIGNATURE

    text = XLSParser().parse(raw)

    assert text == "Hoja95 | Producto: Widget | Precio: 120."


# ===========================================================================
# xls-parser — magic-byte gate and the closed ParseError contract
# ===========================================================================


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(xls_corpus.raw_biff_stream, id="raw-biff"),
        pytest.param(xls_corpus.html_table, id="html"),
        pytest.param(xls_corpus.xml_spreadsheet_2003, id="xml-2003"),
        pytest.param(xls_corpus.csv_text, id="csv"),
        pytest.param(lambda: b"", id="empty"),
    ],
)
def test_xls_magic_gate_rejects_non_ole2_bytes_before_xlrd_runs(
    build: Callable[[], bytes], open_spy: _OpenSpy
) -> None:
    with pytest.raises(ParseError, match="OLE2 signature"):
        XLSParser().parse(build())

    assert open_spy.calls == []


def test_xls_raw_biff_stream_is_one_xlrd_would_accept() -> None:
    """Non-vacuity of the raw-BIFF case above: without the gate, xlrd
    opens this container-less stream happily."""
    book = xlrd.open_workbook(file_contents=xls_corpus.raw_biff_stream(), on_demand=True)

    assert book.nsheets == 1


def test_xls_renamed_xlsx_is_rejected_by_the_magic_gate(
    open_spy: _OpenSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    xlsx_calls: list[str] = []

    def no_xlsx(*_args: object, **_kwargs: object) -> None:
        xlsx_calls.append("xlsx")

    monkeypatch.setattr(XLSXParser, "parse", no_xlsx)
    monkeypatch.setattr(xlsx_parser_module, "_load_workbook", no_xlsx)

    with pytest.raises(ParseError, match="OLE2 signature"):
        XLSParser().parse(xls_corpus.renamed_xlsx())

    assert open_spy.calls == []
    assert xlsx_calls == []


def test_xls_ole2_file_without_a_workbook_stream_raises_parse_error() -> None:
    raw = xls_corpus.with_renamed_workbook_entry(xls_corpus.small_base())
    assert raw[:8] == xls_corpus.OLE2_SIGNATURE

    with pytest.raises(ParseError, match="Invalid or corrupt XLS"):
        XLSParser().parse(raw)


def test_xls_encrypted_workbook_raises_parse_error() -> None:
    raw = xls_corpus.with_filepass(xls_corpus.small_base())

    with pytest.raises(ParseError, match="Invalid or corrupt XLS") as info:
        XLSParser().parse(raw)

    assert isinstance(info.value.__cause__, xlrd.XLRDError)
    assert "encrypted" in str(info.value.__cause__)


@pytest.mark.parametrize(
    ("build", "cause"),
    [
        pytest.param(
            lambda: xls_corpus.with_sst_counts(
                xls_corpus.small_base(), total=0xFFFFFFFF, unique=0xFFFFFFFF
            ),
            IndexError,
            id="sst-count-in-the-billions-IndexError",
        ),
        pytest.param(
            lambda: xls_corpus.with_first_cell_column(xls_corpus.small_base(), 65000),
            AssertionError,
            id="column-65000-AssertionError",
        ),
        pytest.param(
            lambda: xls_corpus.with_truncated_cell_record(xls_corpus.small_base()),
            struct.error,
            id="truncated-record-struct-error",
        ),
        pytest.param(
            lambda: xls_corpus.with_fat_cycle(xls_corpus.multi_sector_base()),
            xlrd.compdoc.CompDocError,
            id="fat-cycle-CompDocError",
        ),
        pytest.param(
            lambda: xls_corpus.with_fat_self_loop(xls_corpus.multi_sector_base()),
            xlrd.compdoc.CompDocError,
            id="fat-self-loop-CompDocError",
        ),
    ],
)
def test_xls_bare_xlrd_exceptions_on_corrupt_input_become_parse_error(
    build: Callable[[], bytes], cause: type[BaseException]
) -> None:
    with pytest.raises(ParseError, match=r"^Invalid or corrupt XLS: ") as info:
        XLSParser().parse(build())

    assert type(info.value.__cause__) is cause


_SILENCE_PROBE = textwrap.dedent(
    """
    import sys

    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.xls_parser import XLSParser

    with open(sys.argv[1], "rb") as handle:
        raw = handle.read()
    try:
        XLSParser().parse(raw)
    except ParseError as exc:
        if not str(exc).startswith("Invalid or corrupt XLS: "):
            sys.exit(3)
    else:
        sys.exit(4)
    """
)


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(
            lambda: xls_corpus.with_fat_cycle(xls_corpus.multi_sector_base()), id="fat-cycle"
        ),
        pytest.param(
            lambda: xls_corpus.with_fat_self_loop(xls_corpus.multi_sector_base()),
            id="fat-self-loop",
        ),
    ],
)
def test_xls_corrupt_compound_document_writes_nothing_to_stdout_or_stderr(
    build: Callable[[], bytes], tmp_path: Path
) -> None:
    """xlrd's ``logfile`` defaults to ``sys.stdout``, and on ``CompDocError``
    it dumps the FAT there — a hostile upload could flood the worker's logs.

    A real subprocess, not ``capfd``: xlrd binds that default when it is
    imported, which under pytest is the session's capture object, so ``capfd``
    never sees the dump and the assertion would pass with the leak in place
    (measured). The subprocess's stdout/stderr are the real descriptors."""
    fixture = tmp_path / "corrupt.xls"
    fixture.write_bytes(build())

    completed = subprocess.run(  # noqa: S603 — fixed argv, our own interpreter
        [sys.executable, "-c", _SILENCE_PROBE, str(fixture)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env={**os.environ, "ANTHROPIC_API_KEY": "sk-test-dummy"},
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == ""
    assert completed.stderr == ""


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(
            lambda: xls_corpus.with_dimensions(
                xls_corpus.small_base(), rows=0xFFFFFFFF, cols=0xFFFF
            ),
            id="huge-dimensions",
        ),
        pytest.param(
            lambda: xls_corpus.with_sst_counts(
                xls_corpus.small_base(), total=0xFFFFFFFF, unique=0xFFFFFFFF
            ),
            id="sst-count-in-the-billions",
        ),
        pytest.param(
            lambda: xls_corpus.with_sst_counts(
                xls_corpus.small_base(), total=299, unique=2**31 - 1
            ),
            id="sst-unique-count-2g",
        ),
        pytest.param(
            lambda: xls_corpus.with_fat_cycle(xls_corpus.multi_sector_base()), id="fat-cycle"
        ),
        pytest.param(
            lambda: xls_corpus.with_workbook_stream_size(
                xls_corpus.multi_sector_base(), 0x7FFFFFF0
            ),
            id="declared-stream-size-2g",
        ),
        pytest.param(_col255_every_row, id="col255-padding"),
        pytest.param(lambda: xls_corpus.with_filepass(xls_corpus.small_base()), id="filepass"),
        pytest.param(_twenty_thousand_empty_sheets, id="20000-empty-sheets"),
        pytest.param(
            lambda: xls_corpus.with_first_cell_column(xls_corpus.small_base(), 65000),
            id="column-65000",
        ),
        pytest.param(lambda: xls_corpus.corner_cells(1), id="corner-cells"),
    ],
)
def test_xls_hostile_corpus_only_ever_raises_parse_error(build: Callable[[], bytes]) -> None:
    try:
        result = XLSParser().parse(build())
    except ParseError:
        return
    assert isinstance(result, str)


def test_xls_own_bound_errors_are_not_relabelled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XLS_MAX_ROWS", "100")

    with pytest.raises(ParseError) as info:
        _parse_one_sheet([[f"r{i}"] for i in range(101)])

    assert "xls_max_rows" in str(info.value)
    assert not str(info.value).startswith("Invalid or corrupt XLS")


# ===========================================================================
# xls-hardened-open-mode
# ===========================================================================


def test_xls_workbook_is_opened_with_the_fixed_hardened_mode(open_spy: _OpenSpy) -> None:
    raw = xls_corpus.small_base(5)

    XLSParser().parse(raw)

    assert len(open_spy.calls) == 1
    args, kwargs = open_spy.calls[0]
    assert args == ()
    assert kwargs.keys() == {
        "file_contents",
        "on_demand",
        "ragged_rows",
        "formatting_info",
        "logfile",
        "verbosity",
    }
    assert kwargs["file_contents"] is raw
    assert kwargs["on_demand"] is True
    assert kwargs["ragged_rows"] is True
    assert kwargs["formatting_info"] is False
    assert kwargs["verbosity"] == 0
    # A sink that discards writes — never stdout, never a growing buffer.
    sink = kwargs["logfile"]
    assert sink is not sys.stdout
    assert sink is not sys.__stdout__
    assert not isinstance(sink, io.IOBase)
    assert sink.write("x" * 1_000_000) in (None, 0)  # type: ignore[attr-defined]


def test_xls_each_sheet_is_unloaded_before_the_next_is_loaded(sheet_log: list[str]) -> None:
    raw = xls_corpus.build_xls([[["a"]], [["b"]], [["c"]]])

    XLSParser().parse(raw)

    assert sheet_log == [
        "load 0",
        "unload 0",
        "load 1",
        "unload 1",
        "load 2",
        "unload 2",
        "release",
    ]


def test_xls_release_resources_runs_even_when_projection_fails(
    sheet_log: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XLS_MAX_ROWS", "3")

    with pytest.raises(ParseError, match="xls_max_rows"):
        _parse_one_sheet([[f"r{i}"] for i in range(10)])

    assert sheet_log.count("release") == 1
    assert sheet_log[-1] == "release"


# ===========================================================================
# xls-optimize-flag-guard — a real `python -O` subprocess
# ===========================================================================

_OPTIMIZE_PROBE = textwrap.dedent(
    """
    import json
    import logging
    import sys

    import xlrd

    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.xls_parser import XLSParser

    logging.basicConfig(
        stream=sys.stderr, level=logging.WARNING, format="%(levelname)s %(message)s"
    )
    calls = []
    real_open = xlrd.open_workbook

    def spy(*args, **kwargs):
        calls.append(1)
        return real_open(*args, **kwargs)

    xlrd.open_workbook = spy
    with open(sys.argv[1], "rb") as handle:
        raw = handle.read()
    try:
        XLSParser().parse(raw)
        outcome = "returned"
    except ParseError as exc:
        outcome = "ParseError: " + str(exc)
    print(json.dumps({"optimize": sys.flags.optimize, "outcome": outcome, "open_calls": len(calls)}))
    """
)


def _run_optimize_probe(fixture: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 — fixed argv, our own interpreter
        [sys.executable, *flags, "-c", _OPTIMIZE_PROBE, str(fixture)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env={**os.environ, "ANTHROPIC_API_KEY": "sk-test-dummy"},
    )


def test_xls_parser_refuses_to_parse_under_python_optimize(tmp_path: Path) -> None:
    fixture = tmp_path / "small.xls"
    fixture.write_bytes(xls_corpus.small_base(5))

    completed = _run_optimize_probe(fixture, "-O")

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout.strip().splitlines()[-1])
    assert report["optimize"] == 1
    assert report["outcome"].startswith("ParseError: ")
    assert "python -O" in report["outcome"]
    assert report["open_calls"] == 0
    error_lines = [ln for ln in completed.stderr.splitlines() if ln.startswith("ERROR ")]
    assert any("python -O" in ln for ln in error_lines), completed.stderr


def test_xls_parser_parses_normally_without_the_optimize_flag(tmp_path: Path) -> None:
    """Non-vacuity of the subprocess probe: the same script WITHOUT -O
    reaches xlrd and returns, so the refusal above is the flag's doing."""
    fixture = tmp_path / "small.xls"
    fixture.write_bytes(xls_corpus.small_base(5))

    completed = _run_optimize_probe(fixture)

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout.strip().splitlines()[-1])
    assert report == {"optimize": 0, "outcome": "returned", "open_calls": 1}


# ===========================================================================
# xls-sheet-count-cap
# ===========================================================================


def test_xls_sheet_count_over_xls_max_sheets_is_rejected_before_any_sheet_loads(
    sheet_log: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XLS_MAX_SHEETS", "5")

    with pytest.raises(ParseError, match="xls_max_sheets"):
        XLSParser().parse(xls_corpus.empty_sheets(6))

    assert [entry for entry in sheet_log if entry.startswith("load")] == []


def test_xls_sheet_count_at_the_cap_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XLS_MAX_SHEETS", "5")

    text = XLSParser().parse(xls_corpus.sheets_with_one_data_row(5))

    assert text.split("\n") == [f"Sheet{i + 1} | Valor: v{i}." for i in range(5)]


# ===========================================================================
# xls-projection-budget — wired with the xls_* settings
# ===========================================================================


def test_xls_row_cap_names_xls_max_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XLS_MAX_ROWS", "100")

    with pytest.raises(ParseError, match="xls_max_rows"):
        _parse_one_sheet([[f"r{i}"] for i in range(101)])


def test_xls_row_cap_charges_empty_gap_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """``range(sheet.nrows)`` includes the empty rows between two values."""
    monkeypatch.setenv("XLS_MAX_ROWS", "100")
    rows: list[list[object]] = [["top"], *([[None]] * 99), ["bottom"]]

    with pytest.raises(ParseError, match="xls_max_rows"):
        _parse_one_sheet(rows)


def test_xls_rows_at_the_row_cap_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XLS_MAX_ROWS", "100")

    text = _parse_one_sheet([[i] for i in range(100)])  # numeric row 1: no header

    assert len(text.split("\n")) == 100


def test_xls_cell_cap_charges_the_ragged_row_width_and_names_xls_max_cells(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XLS_MAX_CELLS", "1000")
    raw = xls_corpus.col255_padding(rows=5)

    with pytest.raises(ParseError, match="xls_max_cells"):
        XLSParser().parse(raw)


def test_xls_cell_cap_is_not_crossed_by_narrow_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counter-case: the same 5 one-cell rows at column A cost 5, not 1280."""
    monkeypatch.setenv("XLS_MAX_CELLS", "1000")

    text = _parse_one_sheet([[1], [2], [3], [4], [5]])  # numeric row 1: no header

    assert len(text.split("\n")) == 5


def _charged_output_bytes(text: str) -> int:
    return sum(len(line.encode("utf-8")) for line in text.split("\n"))


def test_xls_output_cap_fails_closed_naming_xls_max_output_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = xls_corpus.small_base(50)
    charged = _charged_output_bytes(XLSParser().parse(raw))
    monkeypatch.setenv("XLS_MAX_OUTPUT_BYTES", str(charged - 20))
    get_settings.cache_clear()

    with pytest.raises(ParseError, match="xls_max_output_bytes"):
        XLSParser().parse(raw)


def test_xls_output_cap_at_the_exact_projection_size_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = xls_corpus.small_base(50)
    full = XLSParser().parse(raw)
    assert len(full.split("\n")) == 49
    monkeypatch.setenv("XLS_MAX_OUTPUT_BYTES", str(_charged_output_bytes(full)))
    get_settings.cache_clear()

    assert XLSParser().parse(raw) == full


def test_xls_budget_is_shared_across_sheets(
    sheet_log: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XLS_MAX_ROWS", "100")
    sheet: list[list[object]] = [[f"r{i}"] for i in range(40)]

    with pytest.raises(ParseError, match="xls_max_rows"):
        XLSParser().parse(xls_corpus.build_xls([sheet, sheet, sheet]))

    loads = [entry for entry in sheet_log if entry.startswith("load")]
    assert loads == ["load 0", "load 1", "load 2"]


def test_xls_col255_on_every_row_is_rejected_by_the_cell_cap() -> None:
    raw = _col255_every_row()
    assert len(raw) < Settings().xls_max_upload_bytes

    with pytest.raises(ParseError, match="xls_max_cells"):
        XLSParser().parse(raw)


# ===========================================================================
# RISK-001 — a HLINK record is not gated by formatting_info, so its hyperlink
# map can span the whole 65536x65536 grid; RISK-002 — many BOUNDSHEET records
# pointing at one (or overlapping) substream amplify record-reading work.
# ===========================================================================

_PARSE_PROBE = textwrap.dedent(
    """
    import json
    import sys
    import time

    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.xls_parser import XLSParser

    with open(sys.argv[1], "rb") as handle:
        raw = handle.read()
    started = time.time()
    try:
        text = XLSParser().parse(raw)
        result = {"outcome": "ok", "len": len(text), "head": text[:120]}
    except ParseError as exc:
        result = {"outcome": "ParseError", "message": str(exc)}
    result["elapsed"] = round(time.time() - started, 3)
    print(json.dumps(result))
    """
)


def _run_parse_probe(fixture: Path, *, timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 — fixed argv, our own interpreter
        [sys.executable, "-c", _PARSE_PROBE, str(fixture)],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        env={**os.environ, "ANTHROPIC_API_KEY": "sk-test-dummy"},
    )


def test_xls_full_grid_hyperlink_record_is_neutralised_and_the_file_still_parses(
    tmp_path: Path,
) -> None:
    """A single ~36-byte HLINK record with the range ``(0, 65535, 0, 65535)``
    would make xlrd build a 65536x65536 ``hyperlink_map`` (~4.3e9 entries,
    hundreds of GiB) — the dispatch is NOT gated by ``formatting_info=False``.

    With the handler neutralised the hyperlink is ignored and the sheet's cells
    still project. The parse runs in a child process with a timeout: if the
    no-op were removed the child would exhaust memory or hang instead of
    returning, and the timeout turns that into a fast, clear failure."""
    fixture = tmp_path / "hyperlink-bomb.xls"
    fixture.write_bytes(xls_corpus.with_hyperlink_over_range(xls_corpus.small_base(5)))

    try:
        completed = _run_parse_probe(fixture, timeout=90)
    except subprocess.TimeoutExpired:  # pragma: no cover - only without the fix
        pytest.fail("parse did not return: the full-grid HLINK map was not neutralised")

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout.strip().splitlines()[-1])
    assert report["outcome"] == "ok", report
    assert report["len"] > 0
    assert "item1" in report["head"]
    assert report["elapsed"] < 30  # the explosion took minutes; the no-op is instant


def test_xls_legitimate_hyperlink_with_tooltip_still_parses() -> None:
    """A HLINKTOOLTIP (QUICKTIP) reads the last hyperlink; neutralising HLINK
    alone leaves ``hyperlink_list`` empty, so xlrd would raise and reject this
    LEGITIMATE file. The QUICKTIP handler is neutralised too, so it parses."""
    raw = xls_corpus.with_hyperlink_and_tooltip(xls_corpus.small_base(5))

    text = XLSParser().parse(raw)

    assert text.split("\n")[0] == "Sheet1 | Producto: item1 | Precio: 1."


def test_xls_duplicate_boundsheet_offsets_are_rejected_by_the_record_budget() -> None:
    """Many BOUNDSHEET records pointing at one substream make each
    ``sheet_by_index`` re-read it; ``nrows`` stays 0 so no projection budget
    fires. The per-parse record budget refuses once more records are read than
    the stream can hold. Without it the parse re-reads the substream once per
    sheet and returns ``""`` instead of raising."""
    raw = xls_corpus.duplicate_boundsheet_offsets(n_sheets=200, filler_records=2000)

    with pytest.raises(ParseError, match="reads more records than its stream can hold"):
        XLSParser().parse(raw)


def test_xls_legitimate_multi_sheet_workbook_is_not_rejected_by_the_record_budget() -> None:
    """The record budget (``stream_len // 4``) must leave ample headroom for a
    legitimate workbook, which reads each record about once. This file reads
    ~24k records against a ~129k cap; a budget set a factor too tight (the
    mutation) would reject it here."""
    sheets, rows = 3, 1000
    raw = xls_corpus.build_xls(
        [
            [["Producto", "Cantidad", "Precio", "Region"]]
            + [[f"item-{s}-{r:05d}", r, r * 1.25, f"z{r % 7}"] for r in range(1, rows + 1)]
            for s in range(sheets)
        ]
    )

    text = XLSParser().parse(raw)

    assert len(text.split("\n")) == sheets * rows  # header rows are not lines


# ===========================================================================
# SCOPED-001 — nothing xlrd reads escapes the budget, and pre-BIFF5 is refused
# ===========================================================================


def _small_legitimate_workbook() -> bytes:
    return xls_corpus.build_xls(
        [[["Producto", "Precio"]] + [[f"item-{r}", r] for r in range(1, 21)]]
    )


@pytest.mark.parametrize(
    ("bof_opcode", "substream_type"),
    [
        pytest.param(0x0409, 0x0100, id="biff4w-workbook"),
        pytest.param(0x0409, 0x0010, id="biff4-worksheet"),
        pytest.param(0x0209, 0x0010, id="biff3-worksheet"),
        pytest.param(0x0009, 0x0010, id="biff2-worksheet"),
    ],
)
def test_xls_pre_biff5_versions_are_rejected_before_any_record_is_read(
    monkeypatch: pytest.MonkeyPatch, bof_opcode: int, substream_type: int
) -> None:
    """BIFF4W reads its sheets inside ``open_workbook`` (``on_demand`` is
    forced off and SHEETHDR seeks by an untrusted length), and BIFF2-4 load a
    sheet at open too. The version is decided from the first BOF, so it is
    refused there: xlrd must not read a single record."""
    records_read = 0
    original = xls_parser_module._ORIG_GET_RECORD_PARTS

    def spy(book: xlrd.book.Book) -> object:
        nonlocal records_read
        records_read += 1
        return original(book)

    monkeypatch.setattr(xls_parser_module, "_ORIG_GET_RECORD_PARTS", spy)
    raw = xls_corpus.pre_biff5_workbook(bof_opcode, substream_type)

    with pytest.raises(ParseError, match="older than Excel 95"):
        XLSParser().parse(raw)
    assert records_read == 0


def test_xls_record_budget_charges_the_globals_read_inside_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The budget is live from the first record xlrd reads, globals included,
    so nothing read during ``open_workbook`` escapes it. With the cap forced
    below the globals' own record count, the refusal must come before any
    worksheet is loaded."""
    monkeypatch.setattr(xls_parser_module, "_record_cap", lambda stream_len: 3)
    sheet_loads = 0
    original_sheet_by_index = xlrd.book.Book.sheet_by_index

    def counting_sheet_by_index(self: xlrd.book.Book, sheetx: int) -> object:
        nonlocal sheet_loads
        sheet_loads += 1
        return original_sheet_by_index(self, sheetx)

    monkeypatch.setattr(xlrd.book.Book, "sheet_by_index", counting_sheet_by_index)

    with pytest.raises(ParseError, match="reads more records than its stream can hold"):
        XLSParser().parse(_small_legitimate_workbook())
    assert sheet_loads == 0


def test_xls_record_budget_accepts_the_densest_non_overlapping_stream() -> None:
    """``stream_len // 4`` is exact, not generous: a stream filled with
    header-only records, each read once, reads about that many records
    (globals included) and must still parse. A tighter cap rejects it."""
    raw = xls_corpus.dense_minimal_records_workbook()

    assert XLSParser().parse(raw) == ""


def test_xls_record_budget_does_not_leak_between_parses() -> None:
    """A refused parse leaves no budget behind: the next legitimate parse
    starts from zero, and no budget is active once ``parse()`` returns."""
    hostile = xls_corpus.duplicate_boundsheet_offsets(n_sheets=200, filler_records=2000)
    with pytest.raises(ParseError, match="reads more records than its stream can hold"):
        XLSParser().parse(hostile)
    assert xls_parser_module._RECORD_BUDGET.get() is None

    text = XLSParser().parse(_small_legitimate_workbook())

    assert text.split("\n")[0] == "Sheet1 | Producto: item-1 | Precio: 1."
    assert xls_parser_module._RECORD_BUDGET.get() is None


def test_xls_record_budget_is_inert_outside_a_parse() -> None:
    """The patched reader only counts inside ``XLSParser.parse``: xlrd used
    directly reads the same amplified file to the end without a refusal."""
    hostile = xls_corpus.duplicate_boundsheet_offsets(n_sheets=200, filler_records=2000)

    book = xlrd.open_workbook(file_contents=hostile, on_demand=True, logfile=io.StringIO())
    try:
        for index in range(book.nsheets):
            book.sheet_by_index(index)
            book.unload_sheet(index)
    finally:
        book.release_resources()
