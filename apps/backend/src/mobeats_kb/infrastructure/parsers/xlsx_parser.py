"""XLSX parser — streamed row projection with a three-layer memory bound.

ingest-xlsx-source-type, design.md. Mirrors ``json_parser.py``'s shape (reads
``Settings``, delegates budget mechanics to a format-agnostic bounds module)
and ``docx_parser.py``'s zip-bound call site (``archive_bounds``, called
BEFORE the real parse, outside ``try/except``, so its diagnostic reaches the
operator verbatim).

Text projection follows the frozen C1 convention: one line per row, the
header row's column labels repeated on every data line, terminated with a
real sentence-ending period — e.g.
``Sheet1 | Producto: Widget A | Precio: 120.``.

Behaviour (design.md's Product Decisions, D-P1/D-P2/D-P4/D-P5/D-P6/D-P7):
    - D-P1 (working assumption, NOT user-confirmed): row 1 is a header iff it
      has >=1 non-empty value, every non-empty value is a ``str``, and all
      non-empty values are distinct. Otherwise every column falls back to
      its Excel column letter (``A:``, ``B:``, ...).
    - D-P2 (user-confirmed, including its accepted gap): loaded with
      ``data_only=True``. If and only if the WHOLE projection yields zero
      lines, the workbook is closed and deleted, then reloaded once with
      ``data_only=False`` and formula source text is projected instead. A
      MIXED workbook (real content + some uncached formulas) does NOT retry
      — the uncached cells are silently absent. Two loads never coexist, so
      their peaks are sequential (D6's measured disjointness, here enforced
      by construction).
    - D-P4 (working assumption): an all-empty workbook projects to ``""``,
      the existing ``no_text_extracted`` path — no hard parse error.
    - D-P5: sheet name prefixes every line; sheets in workbook order; ONE
      ``ProjectionBudget`` shared across every sheet (a per-sheet budget
      would let N sheets multiply the ceiling by N).
    - D-P6: a row whose emitted values are all ``None`` produces NO line —
      the row cap still charges it regardless (design.md D8).
    - D-P7: ``datetime`` -> ``isoformat()``; a ``datetime`` at exactly
      midnight -> ``date().isoformat()``; ``date``/``time`` -> ``isoformat()``.
      Render order: ``None`` (skipped by the caller) -> ``bool`` -> ``datetime``
      -> ``date`` -> ``time`` -> ``str(value)``. ``bool`` MUST precede any
      other branch (``bool`` is an ``int`` subclass); ``datetime`` MUST
      precede ``date`` (``datetime`` is a ``date`` subclass).

Memory bound (design.md D1-D8), three layers, each charged BEFORE the
allocation it pays for — plus the name-shape guard (xlsx-forma-nombres) on
every XML byte any parser reads:
    1. Container bytes — ``archive_bounds.assert_decompression_within_bounds``,
       reused unmodified, called before ``load_workbook``, outside any
       ``try/except``.
    2. Shared-strings materialisation —
       ``xlsx_bounds.assert_shared_strings_within_bounds``, also OUTSIDE the
       ``try/except``, resolved via ``[Content_Types].xml`` (design.md D7),
       run before ``load_workbook`` because ``read_strings()`` executes
       unconditionally inside it, before any worksheet exists.
    3. Streaming projection — ``xlsx_bounds.ProjectionBudget`` charging every
       iterated row, emitted cell count, and rendered output bytes,
       incrementally.

The cost of an XML part is also the SHAPE of its names (backlog S-07, the
RISK-001 mechanism of ``ingesta-pptx``): openpyxl parses shared strings and
worksheets with expat (defusedxml ``iterparse``), which keeps every distinct
expanded name ``{uri}local`` for the whole part, and the manifest, workbook,
rels and styles with lxml, whose duplicate-attribute check is quadratic in
the attributes of one tag. Neither parser can be hooked, so the workbook is
opened through ``_load_workbook``: ``openpyxl.load_workbook``'s own three
steps (``ExcelReader(...)``, ``.read()``, ``.wb``) with the reader's archive
replaced by ``xml_shape_guard.GuardedZipFile`` BEFORE ``read()`` runs. Every
member openpyxl then reads — by ``read()`` or ``open()``, whatever its name,
including the worksheets the read-only workbook re-opens while iterating —
passes the guard (``xlsx_max_tag_bytes``, ``xlsx_max_xml_name_chars``,
``xlsx_max_part_distinct_names``, NUL rule) before openpyxl's parser sees a
byte. Only what openpyxl reads is guarded: media, printer settings and VML
it never opens are never rejected for their content.

``ws.max_row``/``ws.max_column``/``ws.calculate_dimension()`` are NEVER read
by this module to choose a strategy or pre-allocate anything (design.md D3)
— the declared ``<dimension>`` is attacker-controllable. The per-cell charge
is levied on ``len(row)`` (the width ``iter_rows`` actually EMITS), never on
a count of real XML cells, because a declared column width pads every
emitted row to that width regardless of how many cells really exist.

KNOWN, ACCEPTED LIMITATION (4R review RELI-006): an UNDER-declared
``<dimension>`` (narrower than the sheet's real content) causes openpyxl
itself to SILENTLY DROP the extra columns — ``ReadOnlyWorksheet._get_row``
computes ``max_col = max_col or self.max_column`` from the declared
dimension and truncates every emitted row to that width, with no error and
no warning. This module does not work around it: doing so would require
reading and cross-checking the declared dimension against real content,
exactly what D3 forbids this parser from ever doing. Pinned as a test
(``test_under_declared_dimension_silently_drops_columns_beyond_it_known_limitation``),
not "fixed".

STANDING CONDITION (design.md D5): every cap above was derived assuming
openpyxl's shared-strings/row reader (``openpyxl.xml.functions.iterparse``)
runs on the CPython stdlib ``xml.etree.ElementTree`` backend, never ``lxml``.

**No ``OPENPYXL_LXML`` forcing is needed to guarantee this, and none is done
here.** ``openpyxl/xml/functions.py`` imports ``iterparse`` from
``xml.etree.ElementTree`` OUTSIDE the ``if LXML:`` branch, then
unconditionally substitutes ``defusedxml.ElementTree.iterparse`` (whose
closure cell is the SAME stdlib function) when ``DEFUSEDXML`` is enabled,
which it is by default. ``lxml`` supplies only ``Element``/``QName``/
``xmlfile``/``fromstring``/``tostring`` — never ``iterparse``. Both the
shared-strings path (``reader/strings.py``) and row streaming
(``worksheet/_reader.py``) use ``iterparse`` exclusively. There is
consequently **no lxml-backed ``iterparse`` in openpyxl 3.1.5**: the
streaming path is stdlib ElementTree whether or not ``lxml`` is installed —
this project already carries ``lxml`` transitively (``python-docx`` depends
on it), and the caps were re-measured live in THIS environment
(``reference/measurements.md`` APPENDIX M7) with `openpyxl.LXML == True` and
`lxml` importable: every coefficient reproduced within noise (Term 1 peak
6.745x -> 6.747x, +0.03%; retained 2.667x exact; disjointness
`f = -0.0013`, identical to four decimals). An earlier revision of this
module forced ``OPENPYXL_LXML=False`` before this was known — removed as a
no-op that carried real cost (import-order sensitivity) for zero benefit.
``tests/unit/test_xlsx_bounds.py``'s backend-guard test (task 9.3) asserts
the actual observable (the node type ``iterparse`` yields) directly, rather
than trusting this reasoning to keep holding across future openpyxl
releases — see that test's docstring for what a VERSION change here would
invalidate.
"""

from __future__ import annotations

import datetime
import io

from openpyxl.reader.excel import ExcelReader
from openpyxl.workbook.workbook import Workbook

from mobeats_kb.api.settings import Settings, get_settings
from mobeats_kb.infrastructure.parsers.archive_bounds import (
    assert_decompression_within_bounds,
)
from mobeats_kb.infrastructure.parsers.base import ParseError, Parser
from mobeats_kb.infrastructure.parsers.xlsx_bounds import (
    ProjectionBudget,
    assert_shared_strings_within_bounds,
)
from mobeats_kb.infrastructure.parsers.xml_shape_guard import GuardedZipFile, NameShapeCaps


def _name_shape_caps(settings: Settings) -> NameShapeCaps:
    return NameShapeCaps(
        format_name="XLSX",
        max_tag_bytes=settings.xlsx_max_tag_bytes,
        max_xml_name_chars=settings.xlsx_max_xml_name_chars,
        max_part_distinct_names=settings.xlsx_max_part_distinct_names,
    )


def _projection_budget(settings: Settings) -> ProjectionBudget:
    """The XLSX budget: XLSX label, ``xlsx_*`` caps. ``XLSParser`` builds
    the same class with its own label and ``xls_*`` caps."""
    return ProjectionBudget(
        format_name="XLSX",
        max_rows=settings.xlsx_max_rows,
        max_cells=settings.xlsx_max_cells,
        max_output_bytes=settings.xlsx_max_output_bytes,
    )


def _load_workbook(raw: bytes, *, data_only: bool, caps: NameShapeCaps) -> Workbook:
    """``openpyxl.load_workbook(raw, read_only=True, data_only=...)`` —
    the same three steps, same defaults — reading every member through the
    name-shape guard. The archive is swapped BEFORE ``read()``, so no member
    is read unguarded; in read-only mode the workbook keeps this archive and
    the worksheets re-open their parts through it."""
    reader = ExcelReader(io.BytesIO(raw), read_only=True, data_only=data_only)
    reader.archive.close()
    reader.archive = GuardedZipFile(io.BytesIO(raw), caps)
    reader.read()
    return reader.wb


def _column_letter(index: int) -> str:
    """1-based column index -> Excel column letter (A, B, ..., Z, AA, ...)."""
    letters = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _detect_header(row: tuple[object, ...]) -> tuple[list[str] | None, bool]:
    """D-P1: row 1 is a header iff it has >=1 non-empty value, every
    non-empty value is a ``str``, and all non-empty values are distinct.

    Returns ``(labels, is_header)``. When ``is_header`` is ``False``, row 1
    is DATA, not a label row — the caller must still render it as a data
    line (the fallback only changes what labels every column uses, it does
    NOT consume row 1 as a header). ``labels`` is ``None`` in that case —
    NOT a precomputed column-letter list of row 1's OWN width, which a
    LATER, wider row would then index out of range against (4R review
    READ-005: a fixed-width fallback list is a duplicate of, and narrower
    than, ``_render_line``'s own dynamic per-row column-letter fallback
    below — folded into that single mechanism as part of the CRITICAL 4
    fix, rather than kept as two independently-maintained copies)."""
    non_empty = [v for v in row if v is not None]
    is_header = (
        bool(non_empty)
        and all(isinstance(v, str) for v in non_empty)
        and len(set(non_empty)) == len(non_empty)
    )
    if not is_header:
        return None, False
    labels = [
        str(value) if value is not None else _column_letter(i + 1) for i, value in enumerate(row)
    ]
    return labels, True


def _render_cell(value: object) -> str:
    """D-P7 render order: ``bool`` -> ``datetime`` -> ``date`` -> ``time`` ->
    ``str(value)``. ``bool`` MUST precede any other branch (``bool`` is an
    ``int`` subclass); ``datetime`` MUST precede ``date`` (``datetime`` is a
    ``date`` subclass) — reusing json_parser.py's ``_render_leaf`` gotcha."""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, datetime.datetime):
        if value.time() == datetime.time.min:
            return value.date().isoformat()
        return value.isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, datetime.time):
        return value.isoformat()
    return str(value)


def _render_line(sheet_name: str, header: list[str] | None, row: tuple[object, ...]) -> str | None:
    """C1 projection for one row. Returns ``None`` if every value is
    ``None`` (D-P6) — the caller must not charge/append a ``None`` line.

    ROWS ARE RAGGED (4R review CRITICAL 4): openpyxl guarantees constant
    row width ONLY when the worksheet declares a ``<dimension>`` — absent
    one, ``ReadOnlyWorksheet._get_row`` falls back to a PER-ROW
    ``max_col = max_col or row[-1]['column']``, so row 1 (which decides
    ``header``'s width) is NOT a reliable upper bound on every later row's
    width. A row WIDER than ``header`` falls back to ``_column_letter`` for
    every column past the header's own width — the same fallback a
    headerless sheet already uses, applied per-column rather than
    per-sheet. A row NARROWER than ``header`` needs no special handling:
    every index it visits is already within ``header``'s bounds.
    """
    parts = []
    for i, value in enumerate(row):
        if value is None:
            continue
        label = header[i] if header is not None and i < len(header) else _column_letter(i + 1)
        parts.append(f"{label}: {_render_cell(value)}")
    if not parts:
        return None
    # The trailing "." is LOAD-BEARING cross-module coupling (4R review
    # READ-003) — it is NOT decorative punctuation. `ChunkingService`
    # (application/services/chunking.py) tokenises with `text.split()` and
    # `_find_sentence_boundary` snaps a chunk boundary to the nearest word
    # whose LAST character is in `_SENTENCE_ENDS` (".", "!", "?", "\n") —
    # this period is the ONLY signal that lets a chunk boundary land at a
    # row edge instead of mid-row. The JSON parser emits NO terminal
    # punctuation at all; "harmonising" this format to match it is a
    # plausible-looking maintainer action that would silently degrade
    # retrieval (chunks would start cutting rows in half) with every
    # existing XLSX-behaviour test still green, since none of them exercise
    # `ChunkingService` — see
    # `test_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_row_edges`.
    return f"{sheet_name} | " + " | ".join(parts) + "."


class XLSXParser(Parser):
    """Streams every worksheet of an XLSX workbook into C1-projected text."""

    def parse(self, raw: bytes) -> str:
        """Parse and project raw XLSX bytes.

        Args:
            raw: Raw bytes of an XLSX (Office Open XML) file.

        Returns:
            One C1-projected line per non-empty row, joined by ``\\n``.
            ``""`` if every sheet is empty (D-P4 — the existing
            ``no_text_extracted`` failure path handles this upstream).

        Raises:
            ParseError: The zip-container bound rejects the raw bytes; the
                shared-strings bound rejects the resolved part; an XML part
                crosses a name-shape cap or holds a NUL byte; the
                row/cell/output projection bound is crossed; the bytes are
                not a valid XLSX/zip structure; or any other openpyxl
                exception surfaces while loading.
        """
        settings = get_settings()
        caps = _name_shape_caps(settings)

        # Outside try/except (design.md Sequence Diagram): the diagnostic
        # reaches the operator verbatim instead of being relabelled.
        assert_decompression_within_bounds(
            raw,
            max_total_bytes=settings.xlsx_max_decompressed_bytes,
            max_members=settings.ooxml_max_members,
        )
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=settings.xlsx_max_shared_strings_bytes,
            max_content_types_bytes=settings.xlsx_max_content_types_bytes,
            max_content_types_members=settings.ooxml_max_members,
            name_shape_caps=caps,
        )

        lines = self._load_and_project(raw, settings, caps, data_only=True)
        if not lines:
            # D-P2: the WHOLE projection yielded zero lines under
            # data_only=True — retry once, whole document, data_only=False.
            # The first workbook was already closed+deleted inside
            # _load_and_project's `finally`, so the two peaks are sequential.
            lines = self._load_and_project(raw, settings, caps, data_only=False)

        return "\n".join(lines)

    def _load_and_project(
        self, raw: bytes, settings: Settings, caps: NameShapeCaps, *, data_only: bool
    ) -> list[str]:
        budget = _projection_budget(settings)
        workbook = None
        try:
            # NOTE (4R review: exception contract, RELI-005/READ-001/
            # RESIL-004): `load_workbook(read_only=True)` is NOT lazy about
            # worksheet dimensions — `ReadOnlyWorksheet.__init__` calls
            # `_get_size()` eagerly, which partially parses each inner
            # worksheet XML immediately, at LOAD time, not first-iteration
            # time. A valid zip with malformed inner XML therefore raises
            # from THIS call, not from the projection loop below — both are
            # covered by the SAME broad except below, mirroring
            # docx_parser.py's `except Exception` (the house precedent: any
            # exception the vendor library or the stdlib XML stack raises
            # for invalid CONTENTS — a bare xml.etree.ElementTree.ParseError,
            # a defusedxml EntitiesForbidden, a plain IndexError/KeyError
            # from openpyxl's own internals — becomes ParseError, never
            # escapes raw). The `Parser` ABC contract (base.py) and this
            # class's own docstring both promise ParseError is the ONLY
            # exception type `parse()` ever raises; anything else escaping
            # would make the ingestion worker's "corrupted or unsupported
            # format" message falsely blame the user's file for OUR bug.
            workbook = _load_workbook(raw, data_only=data_only, caps=caps)
            return _project_workbook(workbook, budget)
        except ParseError:
            # Our OWN bound-check failures — never relabelled, the
            # diagnostic must name its own setting verbatim (design.md D8).
            raise
        except Exception as exc:
            raise ParseError(f"Invalid or corrupt XLSX: {exc}") from exc
        finally:
            # D-P2 / D6: close and del BEFORE any retry's load_workbook call,
            # so the two peaks are sequential, never additive.
            if workbook is not None:
                workbook.close()
                del workbook


def _project_workbook(workbook: object, budget: ProjectionBudget) -> list[str]:
    """Stream every worksheet in workbook order, ONE shared budget (D-P5).

    Never reads ``ws.max_row``/``ws.max_column``/``ws.calculate_dimension()``
    (design.md D3) — ``iter_rows(values_only=True)`` is called with no
    explicit bounds, and this module never inspects the worksheet's declared
    dimension directly.
    """
    lines: list[str] = []
    for worksheet in workbook.worksheets:  # type: ignore[attr-defined]
        header: list[str] | None = None
        for index, row in enumerate(worksheet.iter_rows(values_only=True)):
            budget.charge_row()
            budget.charge_cells(len(row))
            if index == 0:
                header, is_header = _detect_header(row)
                if is_header:
                    continue  # row 1 IS the header — never rendered as a data line
                header = None  # fallback: row 1 is DATA, rendered below with column letters
            line = _render_line(worksheet.title, header, row)
            if line is not None:
                budget.charge_output(line)
                lines.append(line)
    return lines
