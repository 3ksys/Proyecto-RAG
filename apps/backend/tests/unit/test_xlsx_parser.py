"""Unit tests for XLSXParser (ingest-xlsx-source-type).

Spec: openspec/changes/ingest-xlsx-source-type/specs/text-parsers/spec.md
      (requirement xlsx-parser) and
      specs/xlsx-ingestion-memory-bound/spec.md (bound wiring).
Design: design.md — C1 rendering, D-P1/D-P2/D-P4/D-P5/D-P6/D-P7, D3, D8.

Strict TDD: this file MUST fail (RED, ModuleNotFoundError) before
`xlsx_parser.py` exists, then pass (GREEN) after.
"""

from __future__ import annotations

import datetime
import re
import time
from unittest.mock import Mock

import openpyxl
import pytest
from openpyxl.worksheet._read_only import ReadOnlyWorksheet

import mobeats_kb.infrastructure.parsers.xlsx_parser as xlsx_parser_module
from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.xlsx_parser import XLSXParser, _render_cell
from tests.support import xlsx_attack_corpus
from tests.support.xml_shape import measure_xml_names, read_part

# ===========================================================================
# C1 rendering (task 2.1/2.2)
# ===========================================================================


def test_populated_worksheet_renders_c1_lines_with_terminal_punctuation() -> None:
    raw = xlsx_attack_corpus.build_simple_workbook(
        [[["Producto", "Precio", "Stock"], ["Widget A", 120, 45]]]
    )
    text = XLSXParser().parse(raw)

    assert text == "Sheet1 | Producto: Widget A | Precio: 120 | Stock: 45."


def test_many_rows_render_without_loss_at_a_governed_read_chunk_boundary() -> None:
    """Interpretation note (task 2.1's "chunk-boundary snap at a row edge"):
    the governed shared-strings read in xlsx_bounds.py operates in 64 KiB
    chunks; this test proves row-level correctness is unaffected regardless
    of where that chunk boundary happens to fall relative to a row's data —
    every one of N data rows renders exactly once, none skipped or
    duplicated, including the LAST row (the edge most likely to be corrupted
    by an off-by-one at a chunk/row boundary)."""
    header = ["Producto", "Precio"]
    rows = [[f"Item{i}", i] for i in range(500)]
    raw = xlsx_attack_corpus.build_simple_workbook([[header, *rows]])

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    assert len(lines) == 500
    assert lines[0] == "Sheet1 | Producto: Item0 | Precio: 0."
    assert lines[-1] == "Sheet1 | Producto: Item499 | Precio: 499."


def test_boolean_cell_renders_as_boolean_not_numeric_coercion() -> None:
    raw = xlsx_attack_corpus.build_simple_workbook([[["Flag"], [True], [False]]])

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    assert lines[0] == "Sheet1 | Flag: True."
    assert lines[1] == "Sheet1 | Flag: False."
    rendered_value_0 = lines[0].split("Flag: ")[1]
    rendered_value_1 = lines[1].split("Flag: ")[1]
    assert rendered_value_0 == "True."
    assert rendered_value_1 == "False."


def test_render_cell_checks_bool_before_any_other_branch() -> None:
    """Direct unit check of the render-order requirement — bool is an int
    subclass, so a numeric/str branch checked first would misrender it."""
    assert _render_cell(True) == "True"
    assert _render_cell(False) == "False"
    assert _render_cell(1) == "1"


# ===========================================================================
# D-P1 — header-row heuristic (working assumption, NOT user-confirmed)
# ===========================================================================


def test_header_row_detected_when_all_non_empty_values_are_distinct_strings() -> None:
    raw = xlsx_attack_corpus.build_simple_workbook([[["Producto", "Precio"], ["Widget A", 120]]])

    text = XLSXParser().parse(raw)

    assert text == "Sheet1 | Producto: Widget A | Precio: 120."


def test_header_fallback_to_column_letters_when_row1_is_data() -> None:
    """Row 1 holds numeric data (not all-str), so it is NOT a header — every
    column falls back to its Excel column letter instead of misreading data
    as labels."""
    raw = xlsx_attack_corpus.build_simple_workbook([[[10, 20], [30, 40]]])

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    assert lines[0] == "Sheet1 | A: 10 | B: 20."
    assert lines[1] == "Sheet1 | A: 30 | B: 40."


def test_header_fallback_when_row1_values_are_not_distinct() -> None:
    """Row 1 is all-str but has a repeated value — fails the distinctness
    test, so it is NOT treated as a header."""
    raw = xlsx_attack_corpus.build_simple_workbook([[["same", "same"], ["a", "b"]]])

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    assert lines[0] == "Sheet1 | A: same | B: same."
    assert lines[1] == "Sheet1 | A: a | B: b."


# ===========================================================================
# D-P5 — multi-sheet naming, D-P6 — empty-cell skip
# ===========================================================================


def test_multi_sheet_prefix_and_workbook_order() -> None:
    raw = xlsx_attack_corpus.build_simple_workbook(
        [[["Col"], ["s1-a"]], [["Col"], ["s2-a"]]],
        sheet_names=["Alpha", "Beta"],
    )

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    assert lines[0] == "Alpha | Col: s1-a."
    assert lines[1] == "Beta | Col: s2-a."


def test_empty_cells_are_skipped_and_all_none_row_emits_no_line() -> None:
    raw = xlsx_attack_corpus.build_simple_workbook(
        [[["A", "B", "C"], ["x", None, "z"], [None, None, None], ["p", "q", "r"]]]
    )

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    # 2 data rows produce lines; the all-None row contributes NOTHING.
    assert len(lines) == 2
    assert lines[0] == "Sheet1 | A: x | C: z."
    assert lines[1] == "Sheet1 | A: p | B: q | C: r."


# ===========================================================================
# D-P7 — date/datetime/time rendering
# ===========================================================================


def test_datetime_at_midnight_renders_as_date_only() -> None:
    assert _render_cell(datetime.datetime(2024, 1, 15, 0, 0, 0)) == "2024-01-15"


def test_datetime_with_time_component_renders_full_isoformat() -> None:
    assert _render_cell(datetime.datetime(2024, 1, 15, 13, 30, 0)) == "2024-01-15T13:30:00"


def test_bare_date_renders_isoformat() -> None:
    assert _render_cell(datetime.date(2024, 1, 15)) == "2024-01-15"


def test_bare_time_renders_isoformat() -> None:
    assert _render_cell(datetime.time(13, 30, 0)) == "13:30:00"


def test_datetime_checked_before_date_subclass_relationship() -> None:
    """datetime.datetime IS a datetime.date subclass — datetime MUST be
    checked first or every datetime would render via the date branch."""
    midnight = datetime.datetime(2024, 6, 1, 0, 0, 0)
    assert isinstance(midnight, datetime.date)  # confirms the subclass trap exists
    assert (
        _render_cell(midnight) == midnight.date().isoformat()
    )  # date branch, but via datetime logic


def test_end_to_end_date_rendering_through_a_real_fixture() -> None:
    raw = xlsx_attack_corpus.build_simple_workbook(
        [
            [
                ["When"],
                [datetime.datetime(2024, 1, 15, 0, 0, 0)],
                [datetime.datetime(2024, 1, 15, 13, 30, 0)],
            ]
        ]
    )

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    assert lines[0] == "Sheet1 | When: 2024-01-15."
    assert lines[1] == "Sheet1 | When: 2024-01-15T13:30:00."


# ===========================================================================
# D-P2 — formula handling, sequential retry
# ===========================================================================


def test_formula_cells_with_cached_values_render_without_retry() -> None:
    raw = xlsx_attack_corpus.formula_all_cached_workbook()

    text = XLSXParser().parse(raw)

    assert text == "Sheet1 | Total: 2."


def test_zero_lines_under_data_only_triggers_whole_document_retry() -> None:
    raw = xlsx_attack_corpus.formula_all_uncached_workbook()

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    assert len(lines) == 2
    assert lines[0] == "Sheet1 | A: =1+1 | B: =1+1."
    assert lines[1] == "Sheet1 | A: =2+2 | B: =2+2."


def test_mixed_workbook_does_not_retry_and_silently_drops_uncached_formula() -> None:
    raw = xlsx_attack_corpus.formula_mixed_workbook()

    text = XLSXParser().parse(raw)
    lines = text.split("\n")

    # Header row ("Label"/"Value") is consumed as labels, never rendered as
    # its own line — only the one real data row renders, and the uncached
    # formula cell (B2) is silently absent — accepted D-P2 gap.
    assert len(lines) == 1
    assert lines[0] == "Sheet1 | Label: Row2."
    assert "=" not in text


# ===========================================================================
# D-P4 — all-empty workbook
# ===========================================================================


def test_all_empty_workbook_yields_empty_string() -> None:
    raw = xlsx_attack_corpus.all_empty_workbook()

    assert XLSXParser().parse(raw) == ""


# ===========================================================================
# Malformed bytes
# ===========================================================================


def test_malformed_bytes_raise_parse_error() -> None:
    with pytest.raises(ParseError):
        XLSXParser().parse(xlsx_attack_corpus.malformed_bytes())


def test_valid_zip_with_invalid_xlsx_contents_raises_parse_error_not_a_raw_exception() -> None:
    """4R review exception contract (RELI-005/READ-001/RESIL-004): a VALID
    zip whose inner worksheet XML is malformed must still raise
    `ParseError` — never a bare `xml.etree.ElementTree.ParseError` or any
    other raw exception type. `load_workbook(read_only=True)` parses each
    worksheet's `<dimension>` EAGERLY at load time (not lazily on first
    iteration), so this reproduces at the load call itself."""
    raw = xlsx_attack_corpus.build_package(sheets=[b"not-even-xml-garbage<<<"])

    with pytest.raises(ParseError):
        XLSXParser().parse(raw)


# ===========================================================================
# D3 — no-declared-dimension guard (task 6.1)
# ===========================================================================


def test_no_code_path_reads_declared_dimension_to_choose_a_strategy(monkeypatch) -> None:
    """`ws.dimensions` is deliberately NOT spied — it does not exist on
    ReadOnlyWorksheet (hasattr is False); spying it would silently pass
    without proving anything.

    `calculate_dimension()` is never invoked by openpyxl's own read path —
    patching it to raise proves this parser never calls it either.

    `max_row`/`max_column` ARE read once per worksheet by openpyxl's OWN
    `Worksheet.iter_rows()` default-arg resolution
    (`max_col = max_col or self.max_column`) — that single access per
    `iter_rows()` call is unavoidable and inherent to streaming at all
    (verified directly against the installed 3.1.5: patching these
    properties to unconditionally raise breaks `iter_rows()` itself, which
    would make "assert the suite stays green" impossible to satisfy). The
    genuine invariant this guards is that OUR code never reads them a SECOND
    time or for any purpose beyond that one unavoidable default-arg check —
    so the spy asserts the access count equals EXACTLY the number of
    `iter_rows()` calls (one per worksheet), never more.
    """
    raw = xlsx_attack_corpus.build_simple_workbook([[["A", "B"], ["x", 1]]])

    calculate_dimension_calls: list[int] = []
    max_row_accesses: list[int] = []
    max_column_accesses: list[int] = []

    original_max_row = ReadOnlyWorksheet.max_row.fget
    original_max_column = ReadOnlyWorksheet.max_column.fget

    def spy_max_row(self: ReadOnlyWorksheet) -> int | None:
        max_row_accesses.append(1)
        return original_max_row(self)

    def spy_max_column(self: ReadOnlyWorksheet) -> int | None:
        max_column_accesses.append(1)
        return original_max_column(self)

    def raising_calculate_dimension(self: ReadOnlyWorksheet, force: bool = False) -> str:
        calculate_dimension_calls.append(1)
        raise AssertionError("calculate_dimension() must never be called")

    monkeypatch.setattr(ReadOnlyWorksheet, "max_row", property(spy_max_row))
    monkeypatch.setattr(ReadOnlyWorksheet, "max_column", property(spy_max_column))
    monkeypatch.setattr(ReadOnlyWorksheet, "calculate_dimension", raising_calculate_dimension)

    text = XLSXParser().parse(raw)

    assert text == "Sheet1 | A: x | B: 1."
    assert calculate_dimension_calls == []
    assert len(max_row_accesses) == 1
    assert len(max_column_accesses) == 1


# ===========================================================================
# Ragged rows (4R review CRITICAL 4) — openpyxl guarantees constant row
# width ONLY when the worksheet declares a <dimension>. Absent one,
# ReadOnlyWorksheet._get_row falls back to a PER-ROW max_col, and rows are
# genuinely ragged — NOT an attack-only shape; ordinary tools omit
# <dimension> routinely. xlsx_attack_corpus.sheet_xml already defaults to
# dimension=None; every prior call site just happened to pass one
# explicitly, which is why this was unreachable until now.
# ===========================================================================


def test_row_wider_than_header_falls_back_to_column_letters_past_header_width() -> None:
    """A detected header of width 1 followed by a row of width 2 — the
    extra column past the header's own width must render via
    `_column_letter`, not raise `IndexError` (the exact reproduction from
    the 4R review: `header[i]` indexed unconditionally)."""
    sheet = xlsx_attack_corpus.sheet_xml(
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
        '<row r="2"><c r="A2"><v>2</v></c><c r="B2"><v>3</v></c></row>',
        dimension=None,
    )
    raw = xlsx_attack_corpus.build_package(
        sheets=[sheet], shared_strings=xlsx_attack_corpus.shared_strings_xml(["Header"])
    )

    text = XLSXParser().parse(raw)

    assert text == "Sheet1 | Header: 2 | B: 3."


def test_row_narrower_than_header_renders_without_error() -> None:
    """A detected header of width 3 followed by a row of width 1 — every
    index the narrower row visits is within the header's own bounds, so
    this already worked, but is pinned explicitly as the OTHER ragged
    direction the spec/review both name."""
    sheet = xlsx_attack_corpus.sheet_xml(
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c>'
        '<c r="C1" t="s"><v>2</v></c></row>'
        '<row r="2"><c r="A2"><v>9</v></c></row>',
        dimension=None,
    )
    raw = xlsx_attack_corpus.build_package(
        sheets=[sheet],
        shared_strings=xlsx_attack_corpus.shared_strings_xml(["Col1", "Col2", "Col3"]),
    )

    text = XLSXParser().parse(raw)

    assert text == "Sheet1 | Col1: 9."


# ===========================================================================
# Bound wiring — per-cap tests at shrunk caps (task 4.1/4.2)
# ===========================================================================


def test_decompressed_bytes_cap_fires_before_load_workbook(monkeypatch) -> None:
    monkeypatch.setenv("XLSX_MAX_DECOMPRESSED_BYTES", "10")
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])

    with pytest.raises(ParseError, match="cap"):
        XLSXParser().parse(raw)


def test_shared_strings_cap_fires_before_row_iteration(monkeypatch) -> None:
    monkeypatch.setenv("XLSX_MAX_SHARED_STRINGS_BYTES", "1")
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])

    with pytest.raises(ParseError, match="xlsx_max_shared_strings_bytes"):
        XLSXParser().parse(raw)


def test_rows_cap_fires_naming_its_own_setting(monkeypatch) -> None:
    monkeypatch.setenv("XLSX_MAX_ROWS", "1")
    header = ["A"]
    rows = [["x"], ["y"], ["z"]]
    raw = xlsx_attack_corpus.build_simple_workbook([[header, *rows]])

    with pytest.raises(ParseError, match="xlsx_max_rows"):
        XLSXParser().parse(raw)


def test_cells_cap_fires_naming_its_own_setting(monkeypatch) -> None:
    monkeypatch.setenv("XLSX_MAX_CELLS", "2")
    raw = xlsx_attack_corpus.build_simple_workbook([[["A", "B", "C"], ["x", "y", "z"]]])

    with pytest.raises(ParseError, match="xlsx_max_cells"):
        XLSXParser().parse(raw)


def test_output_bytes_cap_fires_naming_its_own_setting(monkeypatch) -> None:
    monkeypatch.setenv("XLSX_MAX_OUTPUT_BYTES", "5")
    raw = xlsx_attack_corpus.build_simple_workbook(
        [[["A"], ["a very long value that renders past cap"]]]
    )

    with pytest.raises(ParseError, match="xlsx_max_output_bytes"):
        XLSXParser().parse(raw)


def test_within_every_shrunk_cap_still_succeeds(monkeypatch) -> None:
    """Sanity companion to the 5 shrink tests above: at DEFAULT caps, the
    same small fixture parses successfully — proves the shrink tests above
    fail BECAUSE of the shrunk cap, not because the fixture is unparsable."""
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])
    assert XLSXParser().parse(raw) == "Sheet1 | A: x."


# ===========================================================================
# Bound-check ORDER verification (verify warning 1) — outcome tests above
# prove the ParseError fires; these prove the ORDER is what makes it safe:
# the bound check runs BEFORE the allocation it guards, not merely "before
# the function returns". A future accidental reordering (check moved AFTER
# load_workbook / iter_rows) would still pass every outcome test above
# (ParseError still fires — for over-cap input, load_workbook/iter_rows
# would simply run FIRST and pay the cost the whole change exists to avoid,
# and only THEN would the check reject it). Verified by temporarily
# inverting the production call order during apply and confirming these
# tests fail for the right reason — see apply-progress.md.
# ===========================================================================


def test_zip_cap_over_cap_never_calls_load_workbook(monkeypatch) -> None:
    """spec xlsx-zip-container-bound-reuse: 'the bound raises before
    load_workbook is ever invoked, verified via a load_workbook spy that
    fails the test if called.' The STRONG assertion: load_workbook is NEVER
    called for an over-cap input — proving the abort happens pre-allocation,
    not merely that ParseError eventually fires."""
    monkeypatch.setenv("XLSX_MAX_DECOMPRESSED_BYTES", "10")
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])

    load_workbook_spy = Mock(side_effect=AssertionError("load_workbook must not be called"))
    monkeypatch.setattr(xlsx_parser_module, "_load_workbook", load_workbook_spy)

    with pytest.raises(ParseError, match="cap"):
        XLSXParser().parse(raw)

    load_workbook_spy.assert_not_called()


def test_zip_cap_within_bound_calls_load_workbook(monkeypatch) -> None:
    """spec xlsx-zip-container-bound-reuse: 'a workbook within the zip
    bound proceeds to shared-strings and row processing' — load_workbook
    IS invoked once parsing proceeds past the zip-layer check."""
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])
    original_load_workbook = xlsx_parser_module._load_workbook
    load_workbook_spy = Mock(side_effect=original_load_workbook)
    monkeypatch.setattr(xlsx_parser_module, "_load_workbook", load_workbook_spy)

    XLSXParser().parse(raw)

    load_workbook_spy.assert_called()


def test_shared_strings_cap_over_cap_never_calls_iter_rows(monkeypatch) -> None:
    """spec xlsx-shared-strings-charge-before-allocation: 'ParseError is
    raised and no call to iter_rows occurs, verified via an iter_rows spy.'
    The STRONG assertion: iter_rows is NEVER called for an over-cap shared-
    strings table."""
    monkeypatch.setenv("XLSX_MAX_SHARED_STRINGS_BYTES", "1")
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])

    iter_rows_spy = Mock(side_effect=AssertionError("iter_rows must not be called"))
    monkeypatch.setattr(ReadOnlyWorksheet, "iter_rows", iter_rows_spy)

    with pytest.raises(ParseError, match="xlsx_max_shared_strings_bytes"):
        XLSXParser().parse(raw)

    iter_rows_spy.assert_not_called()


def test_shared_strings_within_bound_calls_iter_rows(monkeypatch) -> None:
    """spec xlsx-shared-strings-charge-before-allocation: 'a shared-strings
    table at or under the budget proceeds normally' — iter_rows IS invoked
    once parsing proceeds to worksheet iteration.

    A plain `Mock` assigned as a CLASS attribute does not behave as a bound-
    method descriptor (unlike a real function), so `worksheet.iter_rows(...)`
    would call the mock with no implicit `self` — a real wrapper function
    (taking `self` explicitly) is used instead, mirroring the order test
    below."""
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])
    original_iter_rows = ReadOnlyWorksheet.iter_rows
    calls: list[object] = []

    def spy_iter_rows(self: ReadOnlyWorksheet, *args: object, **kwargs: object) -> object:
        calls.append(self)
        return original_iter_rows(self, *args, **kwargs)

    monkeypatch.setattr(ReadOnlyWorksheet, "iter_rows", spy_iter_rows)

    XLSXParser().parse(raw)

    assert len(calls) >= 1, "iter_rows must be called for a within-bound shared-strings table"


def test_zip_bound_check_runs_before_load_workbook_in_call_order(monkeypatch) -> None:
    """Records the ACTUAL invocation order (not just that both eventually
    ran) — the ordering property this whole bound depends on. Verified
    sensitive to reordering: temporarily swapping the two calls in
    xlsx_parser.py during apply made THIS test fail (order recorded as
    ["load_workbook", "decompression_check"]), while every outcome-only
    test above still passed — see apply-progress.md."""
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])
    order: list[str] = []

    original_check = xlsx_parser_module.assert_decompression_within_bounds
    original_load_workbook = xlsx_parser_module._load_workbook

    def recording_check(*args: object, **kwargs: object) -> None:
        order.append("decompression_check")
        return original_check(*args, **kwargs)

    def recording_load_workbook(*args: object, **kwargs: object) -> object:
        order.append("load_workbook")
        return original_load_workbook(*args, **kwargs)

    monkeypatch.setattr(xlsx_parser_module, "assert_decompression_within_bounds", recording_check)
    monkeypatch.setattr(xlsx_parser_module, "_load_workbook", recording_load_workbook)

    XLSXParser().parse(raw)

    assert order == ["decompression_check", "load_workbook"], (
        f"expected the decompression bound to run BEFORE load_workbook, got order {order}"
    )


def test_shared_strings_check_runs_before_iter_rows_in_call_order(monkeypatch) -> None:
    """Same ordering discipline as the zip-bound test above, for the
    shared-strings charge vs. row iteration. Verified sensitive to
    reordering the same way (see apply-progress.md)."""
    raw = xlsx_attack_corpus.build_simple_workbook([[["A"], ["x"]]])
    order: list[str] = []

    original_check = xlsx_parser_module.assert_shared_strings_within_bounds
    original_iter_rows = ReadOnlyWorksheet.iter_rows

    def recording_check(*args: object, **kwargs: object) -> None:
        order.append("shared_strings_check")
        return original_check(*args, **kwargs)

    def recording_iter_rows(self: ReadOnlyWorksheet, *args: object, **kwargs: object) -> object:
        order.append("iter_rows")
        return original_iter_rows(self, *args, **kwargs)

    monkeypatch.setattr(xlsx_parser_module, "assert_shared_strings_within_bounds", recording_check)
    monkeypatch.setattr(ReadOnlyWorksheet, "iter_rows", recording_iter_rows)

    XLSXParser().parse(raw)

    assert order == ["shared_strings_check", "iter_rows"], (
        f"expected the shared-strings bound to run BEFORE iter_rows, got order {order}"
    )


# ===========================================================================
# Attack corpus scenarios — measured shapes, end-to-end via parse() (task 5.1/5.2)
# ===========================================================================


def test_oversized_shared_strings_table_rejected_at_shipped_default_cap() -> None:
    """A shared-strings table over xlsx_max_shared_strings_bytes (6 MiB) is
    rejected end-to-end via parse() — no row is ever iterated."""
    raw = xlsx_attack_corpus.large_shared_strings_few_rows_workbook(
        length=4, max_bytes=6_291_456 + 50_000
    )

    with pytest.raises(ParseError, match="xlsx_max_shared_strings_bytes"):
        XLSXParser().parse(raw)


def test_declared_huge_column_padding_is_bounded_by_the_per_cell_charge() -> None:
    """A 3-real-row/6-real-cell sheet declaring A1:XFD1048576 pads every
    emitted row to 16,384 values (design.md D3, measured 8,192x
    amplification). At shipped defaults it is bounded and succeeds — proving
    the charge is NOT bypassed, shrink the cap between the real cell count
    (18) and the padded count (49,152) and confirm rejection."""
    raw = xlsx_attack_corpus.column_padding_workbook(real_rows=3, real_cols=6)

    text = XLSXParser().parse(raw)
    assert "Sheet1 |" in text  # succeeds at shipped defaults (D3: not sufficient alone, but safe)


def test_declared_huge_column_padding_rejected_when_cap_sits_below_padded_width(
    monkeypatch,
) -> None:
    monkeypatch.setenv("XLSX_MAX_CELLS", "100")  # between 18 (real) and 49,152 (padded)
    raw = xlsx_attack_corpus.column_padding_workbook(real_rows=3, real_cols=6)

    with pytest.raises(ParseError, match="xlsx_max_cells"):
        XLSXParser().parse(raw)


def test_row_index_gap_bounded_by_the_row_cap_at_shipped_defaults() -> None:
    """Two real rows far apart (1 and 1,048,576) synthesize every
    intervening row index as an emitted, empty row (design.md D3's gap
    vector, 496 bytes of XML). The row cap MUST bound this regardless of
    C1's cheap rendering of it — verified by shipped-default rejection."""
    raw = xlsx_attack_corpus.row_gap_workbook(first_row=1, last_row=1_048_576)

    with pytest.raises(ParseError, match="xlsx_max_rows"):
        XLSXParser().parse(raw)


def test_wide_repeat_profile_rejected_via_decompressed_bytes_cap() -> None:
    """A wide x deep pure-repeat profile — maximises decompressed-bytes
    amplification (design.md D4), rejected by xlsx_max_decompressed_bytes
    BEFORE load_workbook is ever invoked."""
    raw = xlsx_attack_corpus.wide_repeat_workbook(rows=400, cols=16_384)

    with pytest.raises(ParseError, match="cap"):
        XLSXParser().parse(raw)


def test_shared_strings_at_nonconventional_path_confirmed_end_to_end_via_parse() -> None:
    """design.md D7, confirmed end-to-end: a workbook whose shared-strings
    part sits at a NON-conventional path, declared only through
    [Content_Types].xml, still resolves correctly through the real
    XLSXParser.parse() call (not just the xlsx_bounds unit test)."""
    raw = xlsx_attack_corpus.shared_strings_at_nonconventional_path(
        part_name="xl/customData/oddStrings.xml", strings=["Producto", "Widget A"]
    )

    text = XLSXParser().parse(raw)

    # Row 1 has a single non-empty, distinct str value ("Producto") -> it IS
    # detected as a header (D-P1); column B has no header cell, so it falls
    # back to its Excel column letter.
    assert text == "Sheet1 | Producto: Widget A | B: 120."


def test_formula_only_uncalculated_workbook_end_to_end_via_parse() -> None:
    """D-P2's retry path, confirmed end-to-end (same fixture as the
    dedicated retry test above, listed here per design.md's corpus table)."""
    raw = xlsx_attack_corpus.formula_all_uncached_workbook()

    text = XLSXParser().parse(raw)

    assert text != ""
    assert "=1+1" in text


# ===========================================================================
# 4R review RELI-006 — an UNDER-declared <dimension> causes SILENT column
# loss (openpyxl's own behaviour, not this module's — documented and pinned
# as a KNOWN, ACCEPTED limitation, since "fixing" it would require reading
# and cross-checking the declared dimension against real content, which is
# exactly what design.md D3 forbids: this parser never trusts a declared
# dimension for anything). The corpus previously only had the OVER-declared
# shape (D3's column-padding attack); this is the OTHER direction.
# ===========================================================================


def test_under_declared_dimension_silently_drops_columns_beyond_it_known_limitation() -> None:
    """A worksheet declaring `A1:A1` (1 column) while B1 is ALSO really
    populated — openpyxl's `ReadOnlyWorksheet._get_row` computes
    `max_col = max_col or self.max_column` from the DECLARED dimension, so
    every emitted row is TRUNCATED to that declared width regardless of how
    many real cells exist past it. B1's value is silently absent from the
    output — no error, no warning, just missing data. This is an openpyxl
    behaviour this parser deliberately does not work around (D3: never read
    or trust the declared dimension for any purpose), so it is documented
    and pinned here as a KNOWN, ACCEPTED limitation rather than "fixed"."""
    sheet = xlsx_attack_corpus.sheet_xml(
        '<row r="1"><c r="A1"><v>1</v></c><c r="B1"><v>2</v></c></row>', dimension="A1:A1"
    )
    raw = xlsx_attack_corpus.build_package(sheets=[sheet])

    text = XLSXParser().parse(raw)

    assert text == "Sheet1 | A: 1."
    assert "2" not in text, (
        "B1's value must be silently truncated by the under-declared "
        "dimension — if this ever changes, it means openpyxl's own "
        "truncation behaviour changed and this pinned limitation is stale"
    )


# ===========================================================================
# 4R review READ-004 — the chunk-boundary property C1's terminal punctuation
# exists for is untested by ANY prior XLSX test.
# `test_many_rows_render_without_loss_at_a_governed_read_chunk_boundary`
# (Phase 2) stands in for the spec's "chunk-boundary snap at a row edge"
# scenario but actually tests an UNRELATED mechanism
# (xlsx_bounds.py's 64 KiB governed-READ chunking). This is the REAL test:
# project a workbook, run the output through the actual `ChunkingService`,
# and assert boundaries land at row edges.
# ===========================================================================


def test_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_row_edges() -> None:
    """`ChunkingService._find_sentence_boundary` searches backward, within
    the last 20% of a proposed chunk, for a word ending in `.`/`!`/`?`/`\n`
    (`_SENTENCE_ENDS`) and snaps the chunk boundary there — this is the ONLY
    signal that lets a chunk boundary land at a row edge instead of
    mid-row. At a REALISTIC chunk size (not the toy sizes that make this
    property trivially true or trivially false), every non-final chunk must
    end at a real row boundary (the C1 terminal period)."""
    from mobeats_kb.application.services.chunking import ChunkingService

    header = ["Producto", "Precio"]
    rows = [[f"Item{i}", i * 10] for i in range(200)]
    raw = xlsx_attack_corpus.build_simple_workbook([[header, *rows]])

    text = XLSXParser().parse(raw)
    assert text, "fixture must actually produce non-empty projected text"

    service = ChunkingService(chunk_size=100, overlap_ratio=0.10)
    chunks = service.chunk(text)

    assert len(chunks) > 1, "fixture must be sized to force multiple chunks"

    # Every chunk EXCEPT the last (which legitimately ends at document end,
    # not a snapped boundary) must end at a real row edge (C1's period).
    for i, piece in enumerate(chunks[:-1]):
        assert piece.rstrip().endswith("."), (
            f"chunk {i} does not end at a row boundary: {piece[-60:]!r} — "
            "the C1 terminal period is the ONLY signal ChunkingService uses "
            "to snap a chunk boundary to a row edge; if this ever regresses, "
            "chunks silently start cutting rows in half"
        )


# ===========================================================================
# XML name shape (xlsx-forma-nombres, backlog S-07). openpyxl parses shared
# strings and worksheets with expat (defusedxml) and the manifest, workbook,
# rels and styles with lxml; neither can be hooked. Every member openpyxl
# reads therefore passes the shared guard (``xml_shape_guard``) on its BYTES,
# before either parser sees them — and so does the manifest that
# ``xlsx_bounds`` parses itself. Each shape is placed in each kind of part.
# ===========================================================================

_NAME_SHAPE_PARTS = list(xlsx_attack_corpus.NAME_SHAPE_PARTS)
_REJECTED_FOR_NUL = r"contains a NUL byte \(UTF-16 or binary content\); only UTF-8"


def _member(part: str) -> str:
    return xlsx_attack_corpus.NAME_SHAPE_PARTS[part]


def _part_shape(raw: bytes, part: str) -> dict[str, int]:
    return measure_xml_names(read_part(raw, _member(part)))


def _rejected_at_declaration(member: str) -> str:
    return (
        f"XLSX part {re.escape(repr(member))} has a namespace URI longer than 256 "
        r"characters \(xlsx_max_xml_name_chars exceeded\)"
    )


def test_xlsx_real_excel_namespaces_in_every_part_still_parse() -> None:
    """Control: the root namespaces, ``mc:Ignorable``, ``xr:uid`` GUIDs and
    GUID extension URIs Excel 2016+ writes stay inside every name-shape cap,
    and the projection is exact."""
    raw = xlsx_attack_corpus.legit_namespaces_workbook()
    for part in ("shared_strings", "worksheet", "styles", "workbook"):
        shape = _part_shape(raw, part)
        assert shape["ns_declarations"] >= 6, part
        assert 50 <= shape["max_uri_chars"] < 100, part

    assert XLSXParser().parse(raw) == xlsx_attack_corpus.NAME_SHAPE_WORKBOOK_TEXT


@pytest.mark.parametrize("part", _NAME_SHAPE_PARTS)
def test_xlsx_long_namespace_uri_with_distinct_names_is_rejected_by_the_name_cap(
    part: str,
) -> None:
    """Shape A: a 16 KiB URI behind 400 distinct names. Through expat a
    0.13 MiB part of this shape (128 KiB URI) peaked at 101 MiB; the URI is
    rejected when DECLARED, before any name using it is expanded."""
    raw = xlsx_attack_corpus.long_namespace_distinct_names_workbook(
        part, uri_chars=16_384, names=400
    )
    shape = _part_shape(raw, part)
    assert shape["max_uri_chars"] == 16_384
    assert shape["distinct_names"] > 400

    with pytest.raises(ParseError, match=_rejected_at_declaration(_member(part))):
        XLSXParser().parse(raw)


@pytest.mark.parametrize("part", _NAME_SHAPE_PARTS)
def test_xlsx_same_long_name_repeated_is_rejected_fast_by_the_name_cap(part: str) -> None:
    """Shape B: one name in a 16 KiB namespace repeated 20,000 times. Memory
    is flat, CPU is uri x elements (13 s for a 2.6 KB upload with a 128 KiB
    URI). It must fail BY THE CAP, at the declaration."""
    raw = xlsx_attack_corpus.same_long_name_repeated_workbook(
        part, uri_chars=16_384, repeats=20_000
    )
    shape = _part_shape(raw, part)
    assert shape["max_uri_chars"] == 16_384
    assert shape["elements"] > 20_000

    started = time.perf_counter()
    with pytest.raises(ParseError, match=_rejected_at_declaration(_member(part))):
        XLSXParser().parse(raw)
    assert time.perf_counter() - started < 5.0


@pytest.mark.parametrize("part", _NAME_SHAPE_PARTS)
def test_xlsx_attribute_flood_on_one_element_is_rejected_by_the_tag_cap(part: str) -> None:
    """Shape C: 20,000 distinct attributes on ONE element (a ~190 KB start
    tag). expat builds them all before any callback runs (~25x the tag's
    bytes) and lxml checks them for duplicates in quadratic time, so only a
    bound on the bytes BEFORE the parser sees them can stop it."""
    raw = xlsx_attack_corpus.attribute_flood_workbook(part, attributes=20_000)
    assert _part_shape(raw, part)["max_tag_bytes"] > 150_000

    with pytest.raises(ParseError, match=r"\(xlsx_max_tag_bytes exceeded\)") as excinfo:
        XLSXParser().parse(raw)
    assert repr(_member(part)) in str(excinfo.value)


@pytest.mark.parametrize("part", _NAME_SHAPE_PARTS)
def test_xlsx_distinct_name_flood_is_rejected_by_the_distinct_names_cap(part: str) -> None:
    """5,000 distinct attribute names in a short namespace on one element of
    ~50 KB: under the tag cap, no long URI — the distinct-name count alone
    trips it."""
    raw = xlsx_attack_corpus.attribute_flood_workbook(part, attributes=5_000)
    shape = _part_shape(raw, part)
    assert shape["distinct_names"] > 5_000
    assert shape["max_uri_chars"] < 100
    assert shape["max_tag_bytes"] < get_settings().xlsx_max_tag_bytes

    with pytest.raises(ParseError, match=r"\(xlsx_max_part_distinct_names exceeded\)"):
        XLSXParser().parse(raw)


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
@pytest.mark.parametrize("part", _NAME_SHAPE_PARTS)
def test_xlsx_bomless_utf16_part_hiding_a_tag_flood_is_rejected_by_the_nul_rule(
    part: str, encoding: str
) -> None:
    """Shape D: no BOM, no declaration, a leading newline — expat still
    reads the part as UTF-16, and ``z="∀>"`` makes a UTF-8 byte reader see
    the flood tag end early, so the tag cap alone would never count the
    20,000 attributes that follow. The NUL rule rejects the part first."""
    raw = xlsx_attack_corpus.bomless_utf16_tag_flood_workbook(
        part, attributes=20_000, encoding=encoding
    )
    data = read_part(raw, _member(part))
    assert data[:2] in (b"\n\x00", b"\x00\n")  # neither a BOM nor a 2-byte "<"
    assert measure_xml_names(data)["attributes"] > 20_000  # expat parses it
    text = data.decode(encoding)
    flood_tag = text[text.index("<x:ext ") :]
    flood_tag = flood_tag[: flood_tag.index("/>") + 2]
    assert len(flood_tag.encode("utf-8")) > get_settings().xlsx_max_tag_bytes

    with pytest.raises(ParseError, match=_REJECTED_FOR_NUL) as excinfo:
        XLSXParser().parse(raw)
    assert repr(_member(part)) in str(excinfo.value)


def test_xlsx_worksheet_under_a_non_xml_member_name_is_read_and_still_guarded() -> None:
    """openpyxl opens whatever member the workbook relationship targets, so
    a guard that chose members by name would miss this one: the same
    worksheet stored as ``.bin`` parses, and its long URI is still
    rejected."""
    member = "xl/worksheets/sheet1.bin"
    plain = xlsx_attack_corpus.name_shape_workbook("worksheet", sheet_member=member)
    assert XLSXParser().parse(plain) == xlsx_attack_corpus.NAME_SHAPE_WORKBOOK_TEXT

    uri = "urn:" + "u" * 16_380
    hostile = xlsx_attack_corpus.name_shape_workbook(
        "worksheet",
        root_attrs=f' xmlns:x="{uri}"',
        children="".join(f"<x:n{i}/>" for i in range(400)),
        sheet_member=member,
    )
    with pytest.raises(ParseError, match=_rejected_at_declaration(member)):
        XLSXParser().parse(hostile)


def test_xlsx_parser_never_calls_the_unguarded_openpyxl_load_workbook(monkeypatch) -> None:
    """``openpyxl.load_workbook`` opens its own ``ZipFile``, whose reads no
    guard can see; the parser must load through ``_load_workbook``."""
    load_workbook_spy = Mock(side_effect=AssertionError("unguarded load_workbook"))
    monkeypatch.setattr(openpyxl, "load_workbook", load_workbook_spy)
    raw = xlsx_attack_corpus.name_shape_workbook("worksheet")

    assert XLSXParser().parse(raw) == xlsx_attack_corpus.NAME_SHAPE_WORKBOOK_TEXT
    load_workbook_spy.assert_not_called()
