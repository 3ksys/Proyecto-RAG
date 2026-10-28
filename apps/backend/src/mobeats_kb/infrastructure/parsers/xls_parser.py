"""Legacy Excel ``.xls`` parser (ingesta-xls).

Specs: ``openspec/changes/ingesta-xls/specs/text-parsers/spec.md``
(``xls-parser``) and ``specs/xls-ingestion-memory-bound/spec.md``.

Reads BIFF8 (Excel 97-2003) and BIFF5/7 (Excel 95) workbooks with
``xlrd==2.0.2`` and projects them in the XLSX C1 format, byte for byte, with
the SAME helpers as ``XLSXParser`` (``_detect_header``, ``_render_line``) and
the same ``ProjectionBudget`` — so retrieval and the aggregation guard treat
both spreadsheet formats alike.

``parse()`` runs, in this order:

1. **Optimize guard.** xlrd's only per-sheet size bound is a pair of
   ``assert`` statements (``colx < 256`` / ``rowx < 65536``,
   ``xlrd/sheet.py:659-660``). ``python -O`` deletes them, and measured under
   ``-O`` a 22 KB file pads rows to 65001 columns (183 MB). Every declared
   peak assumes those asserts run, so the parser refuses to run without them.
2. **Magic-byte gate.** ``raw[:8]`` must be the OLE2 signature BEFORE xlrd
   is called. xlrd would otherwise accept a raw BIFF2-4 stream outside any
   container, and the upload router does not sniff bytes (it validates only
   the declared ``content_type``), so HTML/XML-2003/CSV files saved as
   ``.xls`` and a renamed ``.xlsx`` are stopped here — the last one never
   reaches any XLSX code path, so no XLSX bound can be bypassed by renaming.
3. **Hardened open.** ``on_demand=True`` (no worksheet loads at open),
   ``ragged_rows=True`` (a row is only as wide as its own last cell),
   ``formatting_info=False`` (no per-cell XF table), ``logfile`` a sink that
   drops every write and ``verbosity=0`` (xlrd's FAT dump on a corrupt
   compound document never reaches the worker's stdout).
4. **Sheet-count cap** on ``book.nsheets`` before the first sheet loads.
5. **One sheet resident at a time**: ``sheet_by_index`` -> project ->
   ``unload_sheet``, then ``release_resources()`` in ``finally``.

``ParseError`` is the only exception ``parse()`` raises. xlrd raises bare
``IndexError``/``AssertionError``/``struct.error``/``CompDocError`` and
``XLRDError`` on corrupt input; the broad ``except Exception`` below relabels
them all as ``Invalid or corrupt XLS``, while the parser's own bound errors
are re-raised untouched so their message still names their own setting —
the same shape as ``xlsx_parser.py``'s ``_load_and_project``.
"""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import xlrd
import xlrd.book
import xlrd.sheet
from openpyxl.utils.datetime import MAC_EPOCH, WINDOWS_EPOCH, from_excel

from mobeats_kb.api.settings import Settings, get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError, Parser
from mobeats_kb.infrastructure.parsers.xlsx_bounds import ProjectionBudget
from mobeats_kb.infrastructure.parsers.xlsx_parser import _detect_header, _render_line

logger = logging.getLogger(__name__)

OLE2_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


# ===========================================================================
# xlrd hardening applied once at import
# ===========================================================================
#
# xlrd is imported ONLY by this module (import-linter enforces it) and is
# pinned ``xlrd==2.0.2`` (pyproject.toml), so patching its classes here has no
# other caller to surprise. Two xlrd behaviours are unsafe on hostile input
# and are neutralised in place:
#
# 1. ``Sheet.handle_hlink`` writes ``hyperlink_map[rowx, colx] = h`` for EVERY
#    cell of a HLINK record's declared range (``sheet.py:1824-1830`` in 2.0.2).
#    The dispatch is NOT gated by ``formatting_info=False`` (unlike ROW,
#    COLINFO, MERGEDCELLS, CF), so one ~36-byte HLINK with the range
#    ``(0, 65535, 0, 65535)`` builds a 65536x65536 dict — ~4.3e9 entries,
#    hundreds of GiB, long before xlrd's per-cell asserts can fire. We never
#    render hyperlinks, so the handler is a no-op.
# 2. ``Sheet.handle_quicktip`` reads ``hyperlink_list[-1]``; with ``handle_hlink``
#    a no-op the list is empty, so a HLINKTOOLTIP in a LEGITIMATE file would
#    raise ``AssertionError`` and be rejected. It is made a no-op too.
# 3. ``Book.get_record_parts`` is the one per-record reader for globals and for
#    every sheet (``sheet.py`` binds it once per ``Sheet.read``). About 1024
#    BOUNDSHEET records can point at one BOF, or BOFs can overlap, so each
#    ``sheet_by_index`` re-reads the same multi-MB substream. We wrap it with a
#    per-parse counter and refuse once more records are read than a
#    non-overlapping stream of this size could contain (each 4-byte header
#    bounds one record). A legitimate on-demand parse reads globals once and
#    each sheet once, so it stays well under the bound; a duplicated or
#    overlapping stream exceeds it in proportion to the amplification. The
#    budget lives in a ``ContextVar`` that ``parse()`` sets BEFORE
#    ``open_workbook`` and resets in ``finally``: the globals read is charged
#    too (SCOPED-001), nothing leaks between parses or threads, and xlrd used
#    outside ``parse()`` is never counted. The globals and every sheet occupy
#    disjoint regions of a legitimate stream, so charging the globals keeps a
#    legitimate parse under the same bound.
# 4. ``Book.getbof`` decides the BIFF version from the first BOF, before any
#    record is read. BIFF2-4 load a sheet at open, and BIFF4W (version 45)
#    forces ``on_demand`` off and reads every sheet inside ``parse_globals``,
#    seeking by an untrusted SHEETHDR length (``book.py:88-102, 1133-1152``).
#    Only Excel 95 (BIFF5/7) and 97-2003 (BIFF8) are supported, so a workbook
#    older than BIFF5 is refused right there.

_RECORD_BUDGET_REFUSAL = "XLS workbook reads more records than its stream can hold."
_PRE_BIFF5_REFUSAL = "XLS workbook is older than Excel 95 (BIFF5); only Excel 95-2003 is supported."
_FIRST_SUPPORTED_BIFF = 50


@dataclass
class _RecordBudget:
    """Records read in ONE ``parse()``; the cap is known at the first read."""

    read: int = 0
    cap: int | None = None


_RECORD_BUDGET: ContextVar[_RecordBudget | None] = ContextVar("xls_record_budget", default=None)

_ORIG_GET_RECORD_PARTS = xlrd.book.Book.get_record_parts
_ORIG_GETBOF = xlrd.book.Book.getbof


def _record_cap(stream_len: int) -> int:
    """At most one record per 4-byte header in a non-overlapping stream."""
    return stream_len // 4


def _noop_handle_hlink(self: xlrd.sheet.Sheet, data: bytes) -> None:
    """Replaces ``Sheet.handle_hlink``: hyperlinks are never rendered."""
    return None


def _noop_handle_quicktip(self: xlrd.sheet.Sheet, data: bytes) -> None:
    """Replaces ``Sheet.handle_quicktip``: with HLINK a no-op, the original
    would read an empty ``hyperlink_list`` and reject a legitimate tooltip."""
    return None


def _counting_get_record_parts(self: xlrd.book.Book) -> Any:
    """``Book.get_record_parts`` bounded by the active parse's record budget.

    Charges from the first record of the open, globals included. The cap is
    computed then: ``biff2_8_load`` sets ``stream_len`` before any record is
    read (``getbof`` reads through ``get2bytes``/``read``, not this method)."""
    budget = _RECORD_BUDGET.get()
    if budget is not None:
        if budget.cap is None:
            budget.cap = _record_cap(self.stream_len)
        budget.read += 1
        if budget.read > budget.cap:
            raise ParseError(_RECORD_BUDGET_REFUSAL)
    return _ORIG_GET_RECORD_PARTS(self)


def _versioned_getbof(self: xlrd.book.Book, rqd_stream: int) -> Any:
    """``Book.getbof`` refusing a pre-BIFF5 workbook before xlrd reads a record."""
    version = _ORIG_GETBOF(self, rqd_stream)
    if (
        _RECORD_BUDGET.get() is not None
        and rqd_stream == xlrd.book.XL_WORKBOOK_GLOBALS
        and 0 < version < _FIRST_SUPPORTED_BIFF
    ):
        raise ParseError(_PRE_BIFF5_REFUSAL)
    return version


xlrd.sheet.Sheet.handle_hlink = _noop_handle_hlink
xlrd.sheet.Sheet.handle_quicktip = _noop_handle_quicktip
xlrd.book.Book.get_record_parts = _counting_get_record_parts
xlrd.book.Book.getbof = _versioned_getbof

# What openpyxl's own worksheet reader renders for a date serial it cannot
# represent, and what this parser renders for an error code xlrd does not know.
_VALUE_ERROR_TEXT = "#VALUE!"


class _DiscardingLog:
    """xlrd's ``logfile``: every write is dropped.

    xlrd defaults ``logfile`` to ``sys.stdout`` and, on a corrupt compound
    document (``CompDocError``), dumps the FAT there even at ``verbosity=0`` —
    a hostile upload would write into the worker's logs. Not a ``StringIO``:
    a growing buffer would be unbounded memory."""

    def write(self, _text: str) -> None:
        return None


_XLRD_LOG_SINK = _DiscardingLog()

_OPTIMIZE_REFUSAL = (
    "XLS parsing is disabled under python -O: xlrd's per-sheet size bound is an "
    "assert that -O removes."
)


def _projection_budget(settings: Settings) -> ProjectionBudget:
    return ProjectionBudget(
        format_name="XLS",
        max_rows=settings.xls_max_rows,
        max_cells=settings.xls_max_cells,
        max_output_bytes=settings.xls_max_output_bytes,
    )


def _convert_date(value: float, datemode: int) -> object:
    """``openpyxl.utils.datetime.from_excel`` with the workbook's epoch — NOT
    ``xlrd.xldate_as_datetime``, which renders a time-only serial as
    ``1899-12-31T12:00:00`` and dates a negative serial one day apart."""
    epoch = MAC_EPOCH if datemode == 1 else WINDOWS_EPOCH
    try:
        return from_excel(value, epoch)
    except (OverflowError, ValueError):
        return _VALUE_ERROR_TEXT


def _convert_cell(ctype: int, value: object, datemode: int) -> object:
    """One xlrd cell -> the value openpyxl would have produced for it."""
    if ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return None
    if ctype == xlrd.XL_CELL_TEXT:
        # '' is also what an uncached formula reads as: omitted, not a value.
        return value if value != "" else None
    if ctype == xlrd.XL_CELL_NUMBER:
        number = float(value)  # type: ignore[arg-type]
        return int(number) if number.is_integer() else number
    if ctype == xlrd.XL_CELL_DATE:
        return _convert_date(float(value), datemode)  # type: ignore[arg-type]
    if ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(value)
    if ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(value, _VALUE_ERROR_TEXT)
    return value


def _project_sheet(sheet: object, datemode: int, budget: ProjectionBudget) -> list[str]:
    """The loop shape of ``xlsx_parser._project_workbook`` for one sheet.

    ``charge_cells`` gets ``row_len`` — the ragged width xlrd ACTUALLY
    materialized — not the count of non-empty cells."""
    lines: list[str] = []
    header: list[str] | None = None
    name: str = sheet.name  # type: ignore[attr-defined]
    for rowx in range(sheet.nrows):  # type: ignore[attr-defined]
        budget.charge_row()
        budget.charge_cells(sheet.row_len(rowx))  # type: ignore[attr-defined]
        types = sheet.row_types(rowx)  # type: ignore[attr-defined]
        values = sheet.row_values(rowx)  # type: ignore[attr-defined]
        row = tuple(_convert_cell(t, v, datemode) for t, v in zip(types, values, strict=True))
        if rowx == 0:
            header, is_header = _detect_header(row)
            if is_header:
                continue  # row 1 IS the header — never rendered as a data line
            header = None  # fallback: row 1 is DATA, rendered with column letters
        line = _render_line(name, header, row)
        if line is not None:
            budget.charge_output(line)
            lines.append(line)
    return lines


class XLSParser(Parser):
    """Projects every worksheet of a BIFF5/BIFF8 workbook into C1 text."""

    def parse(self, raw: bytes) -> str:
        """Parse and project raw ``.xls`` bytes.

        Returns:
            One C1-projected line per non-empty row, joined by ``\\n``; ``""``
            when no cell is projectable (the worker's ``no_text_extracted``).

        Raises:
            ParseError: running under ``python -O``; the bytes are not an
                OLE2 compound document; the sheet-count, row, cell or output
                cap is crossed; or xlrd fails on the contents in any way.
        """
        if sys.flags.optimize != 0:
            logger.error("xls_parse_refused_under_python_optimize: %s", _OPTIMIZE_REFUSAL)
            raise ParseError(_OPTIMIZE_REFUSAL)
        if raw[:8] != OLE2_SIGNATURE:
            raise ParseError(
                "Not an XLS workbook: the bytes do not start with the OLE2 signature "
                "(an HTML, XML, CSV or .xlsx file saved with an .xls name?)."
            )

        settings = get_settings()
        budget = _projection_budget(settings)
        book = None
        # Live before the open, so the globals read is charged (see above).
        record_budget_token = _RECORD_BUDGET.set(_RecordBudget())
        try:
            book = xlrd.open_workbook(
                file_contents=raw,
                on_demand=True,
                ragged_rows=True,
                formatting_info=False,
                logfile=_XLRD_LOG_SINK,
                verbosity=0,
            )
            if book.nsheets > settings.xls_max_sheets:
                raise ParseError(
                    f"XLS workbook has {book.nsheets} worksheets, more than "
                    f"{settings.xls_max_sheets} (xls_max_sheets exceeded)."
                )
            lines: list[str] = []
            for index in range(book.nsheets):
                # No local binding of the Sheet: once unload_sheet drops the
                # book's reference, nothing keeps it alive into the next load.
                lines.extend(_project_sheet(book.sheet_by_index(index), book.datemode, budget))
                book.unload_sheet(index)
        except ParseError:
            # Our OWN bound errors: never relabelled, the message names its setting.
            raise
        except Exception as exc:
            raise ParseError(f"Invalid or corrupt XLS: {exc}") from exc
        finally:
            _RECORD_BUDGET.reset(record_budget_token)
            if book is not None:
                book.release_resources()
        return "\n".join(lines)
