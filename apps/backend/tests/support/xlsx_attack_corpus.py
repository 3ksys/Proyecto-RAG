"""Hand-authored XLSX package builder (ingest-xlsx-source-type, design.md D10).

openpyxl 3.1.5 NEVER writes ``xl/sharedStrings.xml`` — verified directly against
the installed package: every string cell it produces is emitted as
``t="inlineStr"``, in both normal and ``write_only=True`` mode. A fixture built
with ``openpyxl.Workbook().save()`` therefore CANNOT exercise the shared-strings
code path at all, which is the single highest-cost path this change bounds
(design.md D2/D10). Every builder here assembles a format-legal ``.xlsx``
package directly with ``zipfile`` + string templates, mirroring
``tests/support/json_attack_corpus.py``'s role for the JSON change.

``verify_package_shape`` re-opens a built package as a plain zip and counts
``<si``/``<row ``/``<c `` elements — the measurement pass's own discipline
(design.md reference/measurements.md), carried into CI. A test MUST call it
before trusting a fixture; a builder that silently produces the wrong shape is
a confidently wrong test (D10).

Every builder resolves the shared-strings part through ``[Content_Types].xml``
ONLY — no ``xl/_rels/workbook.xml.rels`` relationship is ever emitted for it,
mirroring design.md D7's finding that openpyxl itself
(``ExcelReader.read_strings`` -> ``self.package.find(SHARED_STRINGS)`` ->
``ct.PartName[1:]``) resolves the part via the content-type manifest, not
rels and not the literal ``xl/sharedStrings.xml`` path. This lets
``shared_strings_part_name`` point anywhere, including a NON-conventional
path, for the D7 regression fixture.
"""

from __future__ import annotations

import datetime
import io
import zipfile
from collections.abc import Iterable, Sequence
from typing import NamedTuple

_CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

# Matches xlsx_bounds.py's own constant (design.md D7) — the content type
# openpyxl's ExcelReader.read_strings() searches [Content_Types].xml for.
SHARED_STRINGS_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
)

_ROOT_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{_PKG_REL_NS}">
<Relationship Id="rId1" Type="{_REL_NS}/officeDocument" Target="xl/workbook.xml"/>
</Relationships>""".encode()

# One custom date/datetime number format (numFmtId 164, index 1 in cellXfs) —
# openpyxl's from_excel() always returns a datetime.datetime regardless of
# whether the format string has a time component (verified against the
# installed 3.1.5: numFmtId 14, "mm-dd-yy", still yields a full
# datetime.datetime). A single style index is therefore enough for every
# date/datetime fixture cell; midnight-collapsing is a property of the VALUE
# (time() == time.min), not of which numFmt produced it.
_STYLES_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{_MAIN_NS}">
<numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy-mm-dd hh:mm:ss"/></numFmts>
<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="1"><fill><patternFill patternType="none"/></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="2">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>""".encode()

_DATE_STYLE_INDEX = 1

_EXCEL_EPOCH = datetime.datetime(1899, 12, 30)


class Formula(NamedTuple):
    """A formula cell. ``cached`` is the ``<v>`` text, or ``None`` for an
    uncached formula (D-P2's zero-lines-under-data_only-True trigger)."""

    text: str
    cached: str | None = None


def _column_letter(index: int) -> str:
    """1-based column index -> Excel column letter. No openpyxl dependency —
    this module must stay independent of the library it attacks (D10)."""
    letters = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _to_excel_serial(value: datetime.datetime) -> str:
    delta = value - _EXCEL_EPOCH
    serial = delta.days + delta.seconds / 86_400 + delta.microseconds / 86_400_000_000
    # Render without a trailing ".0" for whole-day (midnight) values so the
    # fixture stays byte-minimal; openpyxl parses both forms identically.
    return repr(serial)


def _content_types_xml(*, sheet_count: int, shared_strings_part: str | None) -> bytes:
    overrides = [
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for i in range(1, sheet_count + 1):
        overrides.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
    if shared_strings_part is not None:
        part = (
            shared_strings_part
            if shared_strings_part.startswith("/")
            else f"/{shared_strings_part}"
        )
        overrides.append(
            f'<Override PartName="{part}" ContentType="{SHARED_STRINGS_CONTENT_TYPE}"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Types xmlns="{_CONTENT_TYPES_NS}">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>' + "".join(overrides) + "</Types>"
    ).encode()


def _workbook_xml(sheet_names: Sequence[str]) -> bytes:
    sheets = "".join(
        f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>'
        for i, name in enumerate(sheet_names, start=1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{_MAIN_NS}" xmlns:r="{_REL_NS}">'
        f"<sheets>{sheets}</sheets></workbook>"
    ).encode()


def _workbook_rels_xml(sheet_count: int) -> bytes:
    rels = [
        f'<Relationship Id="rId{i}" Type="{_REL_NS}/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, sheet_count + 1)
    ]
    rels.append(
        f'<Relationship Id="rId{sheet_count + 1}" Type="{_REL_NS}/styles" Target="styles.xml"/>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{_PKG_REL_NS}">' + "".join(rels) + "</Relationships>"
    ).encode()


def sheet_xml(rows_xml: str, *, dimension: str | None = None) -> bytes:
    """Wrap pre-built ``<row>`` XML fragments in a minimal ``<worksheet>``."""
    dim = f'<dimension ref="{dimension}"/>' if dimension else ""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<worksheet xmlns="{_MAIN_NS}">{dim}<sheetData>{rows_xml}</sheetData></worksheet>'
    ).encode()


def shared_strings_xml(strings: Iterable[str]) -> bytes:
    """``<sst>`` table body for ``strings``, in order (index == list position)."""
    items = list(strings)
    body = "".join(f"<si><t>{s}</t></si>" for s in items)
    count = len(items)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<sst xmlns="{_MAIN_NS}" count="{count}" uniqueCount="{count}">{body}</sst>'
    ).encode()


def unique_short_strings(count: int, *, length: int = 4) -> list[str]:
    """``count`` DISTINCT lowercase-ASCII strings of exactly ``length`` chars.

    Matches design.md M1/M6's worst-amplification shape (L=4, unique,
    base-26 letter counting so every string stays exactly ``length`` chars
    for any ``count <= 26**length``).
    """
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    base = len(alphabet)
    if count > base**length:
        raise ValueError(f"{count} exceeds {base}**{length} distinct {length}-char strings")
    result = []
    for i in range(count):
        chars = []
        n = i
        for _ in range(length):
            n, r = divmod(n, base)
            chars.append(alphabet[r])
        result.append("".join(reversed(chars)))
    return result


def shared_strings_at_most(*, length: int, max_bytes: int) -> tuple[bytes, int]:
    """``shared_strings_xml`` of DISTINCT ``length``-char strings, sized as
    close as possible to (but never over) ``max_bytes``. Returns
    ``(xml_bytes, count)``. Mirrors ``json_attack_corpus.array_of_at_most``'s
    decrement-until-fits discipline."""
    overhead = len(shared_strings_xml([]))
    per_entry = len(f"<si><t>{'x' * length}</t></si>")
    count = max(0, (max_bytes - overhead) // per_entry)
    while True:
        strings = unique_short_strings(count, length=length)
        raw = shared_strings_xml(strings)
        if len(raw) <= max_bytes:
            return raw, count
        count -= 1


def raw_content_types_xml(overrides_xml: str) -> bytes:
    """A ``[Content_Types].xml`` manifest with FULLY custom ``Override``
    (or any other) child markup — for the 4R review BLOCKER 1+2 parity
    test, which needs shapes ``_content_types_xml`` deliberately cannot
    express: an ``Override`` in a non-conventional namespace, an
    ``Override`` with NO namespace at all, and a ``PartName`` with/without
    a leading slash or a doubled slash. ``overrides_xml`` is inserted
    VERBATIM as the ``<Types>`` root's children."""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Types xmlns="{_CONTENT_TYPES_NS}">' + overrides_xml + "</Types>"
    ).encode()


def build_package_with_raw_content_types(
    *,
    content_types_xml: bytes,
    sheets: list[bytes],
    shared_strings: bytes | None = None,
    shared_strings_part_name: str = "xl/sharedStrings.xml",
    sheet_names: list[str] | None = None,
) -> bytes:
    """Like ``build_package``, but ``content_types_xml`` is supplied
    VERBATIM instead of generated — for fixtures that need a
    non-conventional ``[Content_Types].xml`` shape (4R review BLOCKER 1+2)."""
    if sheet_names is None:
        sheet_names = [f"Sheet{i}" for i in range(1, len(sheets) + 1)]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", _ROOT_RELS)
        zf.writestr("xl/workbook.xml", _workbook_xml(sheet_names))
        zf.writestr("xl/_rels/workbook.xml.rels", _workbook_rels_xml(len(sheets)))
        zf.writestr("xl/styles.xml", _STYLES_XML)
        for i, sheet_bytes in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", sheet_bytes)
        if shared_strings is not None:
            zf.writestr(shared_strings_part_name, shared_strings)
    return buf.getvalue()


def oversized_manifest_xml(*, entry_count: int, padding_chars: int = 0) -> bytes:
    """A ``[Content_Types].xml`` manifest of ``entry_count`` repeated,
    format-legal ``Override`` entries declaring a common part — the 4R
    review BLOCKER 3 attack shape: a package whose only real content is a
    huge manifest, deflating to a tiny compressed size while a naive
    whole-read + DOM-parse would allocate one Element + attrib dict per
    entry, entirely uncharged and outside the ceiling model.

    ``padding_chars`` inflates EACH entry's PartName with that many extra
    junk characters — lets a caller drive raw manifest BYTES up independently
    of ``entry_count`` (element count), so the byte cap and the element cap
    can each be exercised in isolation."""
    padding = "p" * padding_chars
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet1{padding}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for _ in range(entry_count)
    )
    return raw_content_types_xml(overrides)


def deeply_nested_manifest_xml(*, depth: int) -> bytes:
    """A ``[Content_Types].xml`` manifest with ONE direct child of the
    ``<Types>`` root, containing ``depth - 1`` further levels of trivial
    ``<a/>`` nesting beneath it — scoped-fix-validator SCOPED-002: a
    real manifest is always exactly 2 levels deep, so this shape (small raw
    bytes, ONE depth-2 element, but ``depth`` total elements) is the one
    that would bypass an element cap counted ONLY at ``depth == 2``, while
    staying trivially under the byte cap. Used to prove the element cap
    counts every parsed element regardless of nesting depth."""
    nested = "<a/>"
    for _ in range(depth - 1):
        nested = f"<a>{nested}</a>"
    return raw_content_types_xml(nested)


def build_package(
    *,
    sheets: list[bytes],
    shared_strings: bytes | None = None,
    shared_strings_part_name: str = "xl/sharedStrings.xml",
    sheet_names: list[str] | None = None,
) -> bytes:
    """Assemble a format-legal ``.xlsx`` package from pre-built sheet XML.

    ``shared_strings_part_name`` may be a NON-conventional path (design.md
    D7) — the ``[Content_Types].xml`` Override is what makes it resolvable,
    exactly as openpyxl's own ``ExcelReader.read_strings`` resolves it, never
    a rels-based lookup.
    """
    if sheet_names is None:
        sheet_names = [f"Sheet{i}" for i in range(1, len(sheets) + 1)]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            _content_types_xml(
                sheet_count=len(sheets),
                shared_strings_part=(
                    shared_strings_part_name if shared_strings is not None else None
                ),
            ),
        )
        zf.writestr("_rels/.rels", _ROOT_RELS)
        zf.writestr("xl/workbook.xml", _workbook_xml(sheet_names))
        zf.writestr("xl/_rels/workbook.xml.rels", _workbook_rels_xml(len(sheets)))
        zf.writestr("xl/styles.xml", _STYLES_XML)
        for i, sheet_bytes in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", sheet_bytes)
        if shared_strings is not None:
            zf.writestr(shared_strings_part_name, shared_strings)
    return buf.getvalue()


def verify_package_shape(
    raw: bytes, *, shared_strings_part_name: str | None = "xl/sharedStrings.xml"
) -> dict[str, int]:
    """Re-open ``raw`` as a plain zip and count ``<si``/``<row ``/``<c ``
    elements across every worksheet member — D10's own unzip-and-count
    discipline, carried into CI. Callers MUST verify a fixture this way
    before trusting it in an assertion."""
    counts = {"si": 0, "row": 0, "c": 0}
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = zf.namelist()
        if shared_strings_part_name is not None and shared_strings_part_name in names:
            counts["si"] = zf.read(shared_strings_part_name).count(b"<si>") + zf.read(
                shared_strings_part_name
            ).count(b"<si ")
        for name in names:
            if name.startswith("xl/worksheets/sheet"):
                data = zf.read(name)
                counts["row"] += data.count(b"<row ")
                counts["c"] += data.count(b"<c ")
    return counts


# ---------------------------------------------------------------------------
# Python-value-level builder — auto-manages shared strings + date style, for
# small, readable, behaviour-level fixtures (C1 rendering, D-P1/D-P5/D-P6/D-P7,
# D-P2's three formula scenarios).
# ---------------------------------------------------------------------------


def build_simple_workbook(
    sheets: list[list[list[object]]], *, sheet_names: list[str] | None = None
) -> bytes:
    """Build a workbook from Python row values, one entry per sheet.

    ``None`` -> empty cell (omitted). ``bool`` -> ``t="b"``. ``str`` -> a
    shared-strings reference (auto-deduplicated, auto-allocated table).
    ``datetime.datetime`` -> a styled numeric cell (auto excel-serial
    conversion). ``int``/``float`` -> a bare numeric cell. ``Formula`` -> a
    formula cell, cached or uncached per its own field.

    Each sheet's ``<dimension>`` is computed from its OWN real extent — this
    mirrors a real, honestly-authored workbook (design.md D3's lying-dimension
    attack is a DIFFERENT, deliberately-mismatched fixture, built separately).
    """
    if sheet_names is None:
        sheet_names = [f"Sheet{i}" for i in range(1, len(sheets) + 1)]

    shared: list[str] = []
    shared_index: dict[str, int] = {}

    def _string_index(value: str) -> int:
        if value not in shared_index:
            shared_index[value] = len(shared)
            shared.append(value)
        return shared_index[value]

    sheet_bytes_list: list[bytes] = []
    for rows in sheets:
        n_cols = max((len(row) for row in rows), default=0)
        n_rows = len(rows)
        dimension = f"A1:{_column_letter(max(n_cols, 1))}{max(n_rows, 1)}"

        row_fragments = []
        for r, row in enumerate(rows, start=1):
            cell_fragments = []
            for c, value in enumerate(row, start=1):
                ref = f"{_column_letter(c)}{r}"
                if value is None:
                    continue
                if isinstance(value, Formula):
                    if value.cached is None:
                        cell_fragments.append(f'<c r="{ref}"><f>{value.text}</f></c>')
                    else:
                        cell_fragments.append(
                            f'<c r="{ref}"><f>{value.text}</f><v>{value.cached}</v></c>'
                        )
                elif isinstance(value, bool):
                    cell_fragments.append(f'<c r="{ref}" t="b"><v>{1 if value else 0}</v></c>')
                elif isinstance(value, str):
                    idx = _string_index(value)
                    cell_fragments.append(f'<c r="{ref}" t="s"><v>{idx}</v></c>')
                elif isinstance(value, datetime.datetime):
                    serial = _to_excel_serial(value)
                    cell_fragments.append(
                        f'<c r="{ref}" s="{_DATE_STYLE_INDEX}"><v>{serial}</v></c>'
                    )
                elif isinstance(value, int | float):
                    cell_fragments.append(f'<c r="{ref}"><v>{value}</v></c>')
                else:
                    raise TypeError(f"unsupported cell value type: {type(value)!r}")
            row_fragments.append(f'<row r="{r}">' + "".join(cell_fragments) + "</row>")
        sheet_bytes_list.append(sheet_xml("".join(row_fragments), dimension=dimension))

    shared_strings_bytes = shared_strings_xml(shared) if shared else None
    return build_package(
        sheets=sheet_bytes_list,
        shared_strings=shared_strings_bytes,
        sheet_names=sheet_names,
    )


# ---------------------------------------------------------------------------
# Raw-XML attack shapes — cases that need control the Python-value builder
# above deliberately does not expose (a lying <dimension>, a row-index gap,
# a shared-strings part at a non-conventional path, a dense numeric grid).
# ---------------------------------------------------------------------------


def malformed_bytes() -> bytes:
    """Not a zip at all."""
    return b"this is not a valid xlsx/zip file at all"


def all_empty_workbook(*, sheet_count: int = 1) -> bytes:
    """Every sheet has zero populated rows (D-P4)."""
    sheets = [sheet_xml("", dimension="A1:A1") for _ in range(sheet_count)]
    return build_package(sheets=sheets)


def column_padding_workbook(*, real_rows: int = 3, real_cols: int = 6) -> bytes:
    """A worksheet declaring ``A1:XFD1048576`` (16,384 cols x 1,048,576 rows)
    while holding only ``real_rows`` real rows of ``real_cols`` real cells
    (design.md D3 — measured 8,192x value amplification via column padding).
    """
    row_fragments = []
    for r in range(1, real_rows + 1):
        cells = "".join(
            f'<c r="{_column_letter(c)}{r}"><v>{r * 1000 + c}</v></c>'
            for c in range(1, real_cols + 1)
        )
        row_fragments.append(f'<row r="{r}">{cells}</row>')
    sheet = sheet_xml("".join(row_fragments), dimension="A1:XFD1048576")
    return build_package(sheets=[sheet])


def row_gap_workbook(*, first_row: int = 1, last_row: int = 1_048_576) -> bytes:
    """Two real ``<row>`` elements far apart — synthesizes every intervening
    row index as an emitted, empty row (design.md D3's gap vector)."""
    sheet = sheet_xml(
        f'<row r="{first_row}"><c r="A{first_row}"><v>1</v></c></row>'
        f'<row r="{last_row}"><c r="A{last_row}"><v>2</v></c></row>',
        dimension=f"A{first_row}:A{last_row}",
    )
    return build_package(sheets=[sheet])


def dense_grid_sheet_xml(*, rows: int, cols: int, row_attrs: str = "") -> bytes:
    """A pure-numeric grid sheet, NO shared strings — the M5/M6-style dense
    reference profile used for the legitimate-large-workbook and ceiling
    tests. ``row_attrs`` lets callers add e.g. ``ht="1" customHeight="1"``
    to mirror measurement.md's per-row retention vector."""
    row_fragments = []
    for r in range(1, rows + 1):
        cells = "".join(
            f'<c r="{_column_letter(c)}{r}"><v>{(r * 1000 + c) % 100_000}</v></c>'
            for c in range(1, cols + 1)
        )
        row_fragments.append(f'<row r="{r}" {row_attrs}>{cells}</row>')
    return sheet_xml("".join(row_fragments), dimension=f"A1:{_column_letter(cols)}{rows}")


def dense_grid_workbook(*, rows: int, cols: int, row_attrs: str = "") -> bytes:
    """``dense_grid_sheet_xml`` wrapped in a full package."""
    return build_package(sheets=[dense_grid_sheet_xml(rows=rows, cols=cols, row_attrs=row_attrs)])


def at_cap_full_fixture(
    *, shared_string_length: int = 4, shared_string_max_bytes: int, rows: int, cols: int
) -> bytes:
    """M6's FULL fixture shape (design.md D5/D6): a shared-strings table at
    or just under ``shared_string_max_bytes``, PLUS a dense numeric grid of
    ``rows`` x ``cols``, in the SAME package — maximises the shared table
    and the row axis simultaneously, the corner the declared ceiling is
    supposed to survive."""
    strings_xml, _count = shared_strings_at_most(
        length=shared_string_length, max_bytes=shared_string_max_bytes
    )
    grid = dense_grid_sheet_xml(rows=rows, cols=cols, row_attrs='ht="1"')
    return build_package(sheets=[grid], shared_strings=strings_xml)


def output_cap_reference_profile(
    *, rows: int, cols: int, unique_string_count: int = 100, string_length: int = 25
) -> bytes:
    """4R review CRITICAL 6: drives cumulative rendered OUTPUT bytes close
    to ``xlsx_max_output_bytes`` — the dense NUMERIC reference profile
    renders ~137 B/line (~36% of the output-cap budget at the row cap); this
    shape instead renders ``cols`` ~``string_length``-char string DATA
    values per line, reaching design.md's own ~330-380 B/line reference
    measurement, while the shared-strings TABLE stays tiny
    (``unique_string_count`` entries) so it never dominates via branch 1
    instead. Row 1 is a SHORT, distinct-string header (so header labels
    themselves stay compact — a long-string header would inflate every
    line's LABEL half too, overshooting the cap for the wrong reason); every
    DATA row's cells reference the long-string pool by index (``t="s"``,
    reused, not inlined)."""
    header_labels = [f"h{c}" for c in range(cols)]
    data_strings = unique_short_strings(unique_string_count, length=string_length)
    all_strings = header_labels + data_strings
    header_indices = list(range(len(header_labels)))
    data_offset = len(header_labels)

    row_fragments = []
    row_fragments.append(
        '<row r="1">'
        + "".join(
            f'<c r="{_column_letter(c + 1)}1" t="s"><v>{header_indices[c]}</v></c>'
            for c in range(cols)
        )
        + "</row>"
    )
    idx = 0
    n = len(data_strings)
    for r in range(2, rows + 1):
        cells = []
        for c in range(cols):
            cells.append(
                f'<c r="{_column_letter(c + 1)}{r}" t="s"><v>{data_offset + (idx % n)}</v></c>'
            )
            idx += 1
        row_fragments.append(f'<row r="{r}">' + "".join(cells) + "</row>")
    sheet = sheet_xml("".join(row_fragments), dimension=f"A1:{_column_letter(cols)}{rows}")
    return build_package(sheets=[sheet], shared_strings=shared_strings_xml(all_strings))


def formula_only_grid_sheet_xml(*, rows: int, cols: int) -> bytes:
    """A grid sheet where EVERY cell is an UNCACHED formula (no ``<v>``) —
    4R review RELI-004/RESIL-003: a data_only=True projection over this
    sheet yields ZERO lines (every cell renders `None`), which is the ONLY
    shape that exercises D-P2's whole-document retry at any real scale."""
    row_fragments = []
    for r in range(1, rows + 1):
        cells = "".join(
            f'<c r="{_column_letter(c)}{r}"><f>{r}+{c}</f></c>' for c in range(1, cols + 1)
        )
        row_fragments.append(f'<row r="{r}">{cells}</row>')
    return sheet_xml("".join(row_fragments), dimension=f"A1:{_column_letter(cols)}{rows}")


def formula_only_at_cap_workbook(
    *, shared_string_length: int = 4, shared_string_max_bytes: int, rows: int, cols: int
) -> bytes:
    """4R review RELI-004/RESIL-003: combines an AT-CAP shared-strings table
    (never referenced by any cell — every cell is an uncached formula
    instead) with a formula-only grid, so `read_strings()` still pays the
    full S-sized peak on BOTH the first (data_only=True, zero lines, triggers
    the retry) AND second (data_only=False) `load_workbook` call. This is
    the fixture that settles whether `del workbook` between the two loads
    actually releases the first load's retained table before the second
    one's peak forms, or whether the `Workbook._sheets -> ReadOnlyWorksheet.
    parent -> Workbook` reference cycle defers that release to the
    generational collector, letting the two S-sized peaks ADD instead of
    staying sequential."""
    strings_xml, _count = shared_strings_at_most(
        length=shared_string_length, max_bytes=shared_string_max_bytes
    )
    grid = formula_only_grid_sheet_xml(rows=rows, cols=cols)
    return build_package(sheets=[grid], shared_strings=strings_xml)


def wide_repeat_workbook(*, rows: int, cols: int) -> bytes:
    """A wide x deep pure-repeat profile — maximises decompressed-bytes
    amplification (design.md D4: 16,384 x 1,000 measured 521,828,672 B
    expanded). Every cell holds the SAME small literal so the raw XML
    compresses extremely well while expanding to a huge governed-read total."""
    return dense_grid_workbook(rows=rows, cols=cols)


def shared_strings_at_nonconventional_path(
    *, part_name: str = "xl/customData/oddStrings.xml", strings: Sequence[str] | None = None
) -> bytes:
    """A workbook whose shared-strings part sits OUTSIDE the conventional
    ``xl/sharedStrings.xml`` path, declared only through
    ``[Content_Types].xml`` (design.md D7's regression fixture)."""
    if strings is None:
        strings = ["Producto", "Widget A"]
    sheet = sheet_xml(
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2"><v>120</v></c></row>',
        dimension="A1:B2",
    )
    return build_package(
        sheets=[sheet],
        shared_strings=shared_strings_xml(strings),
        shared_strings_part_name=part_name,
    )


def large_shared_strings_few_rows_workbook(*, length: int = 4, max_bytes: int) -> bytes:
    """Branch-1-binding shape (design.md D5/task 7.2): a shared-strings table
    at or just under ``max_bytes``, referenced by a TINY worksheet (2 rows).
    ``load_workbook`` still materialises the WHOLE table regardless of how
    many rows reference it (``read_strings()`` runs unconditionally,
    design.md's Technical Approach), so this shape makes the LOAD branch
    (6.745x S) dominate over the ITERATION branch (2.667x S + row/output
    terms), which is otherwise 6.60x larger at the shipped caps.
    """
    strings_xml, count = shared_strings_at_most(length=length, max_bytes=max_bytes)
    sheet = sheet_xml(
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
        f'<row r="2"><c r="A2" t="s"><v>{count - 1}</v></c></row>',
        dimension="A1:A2",
    )
    return build_package(sheets=[sheet], shared_strings=strings_xml)


def formula_all_cached_workbook() -> bytes:
    """Every formula cell has a cached value — the ordinary, no-retry path."""
    sheet = sheet_xml(
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
        '<row r="2"><c r="A2"><f>1+1</f><v>2</v></c></row>',
        dimension="A1:A2",
    )
    return build_package(sheets=[sheet], shared_strings=shared_strings_xml(["Total"]))


def formula_all_uncached_workbook() -> bytes:
    """Every cell is an uncached formula — data_only=True projects ZERO
    lines, triggering D-P2's whole-document retry at data_only=False.

    Both cells in each row share the SAME formula text, deliberately
    defeating D-P1's header heuristic (which requires DISTINCT non-empty
    values) on the retry pass — formula source text is always a str, so an
    all-formula sheet would otherwise always misregister row 1 as a header
    the moment data_only=False makes that text visible.
    """
    sheet = sheet_xml(
        '<row r="1"><c r="A1"><f>1+1</f></c><c r="B1"><f>1+1</f></c></row>'
        '<row r="2"><c r="A2"><f>2+2</f></c><c r="B2"><f>2+2</f></c></row>',
        dimension="A1:B2",
    )
    return build_package(sheets=[sheet])


def formula_mixed_workbook() -> bytes:
    """A header row plus ONE data row combining real content AND a separate
    uncached formula cell — the projection already yields a non-empty line,
    so the retry does NOT fire, and the uncached cell is silently absent
    (D-P2's accepted, disclosed gap)."""
    sheet = sheet_xml(
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><f>A2*2</f></c></row>',
        dimension="A1:B2",
    )
    return build_package(
        sheets=[sheet], shared_strings=shared_strings_xml(["Label", "Value", "Row2"])
    )


# ---------------------------------------------------------------------------
# XML name-shape attacks (xlsx-forma-nombres, backlog S-07) — the RISK-001
# shapes of ingesta-pptx, placed in each part openpyxl reads. openpyxl parses
# shared strings and worksheets with expat (defusedxml ``iterparse``) and the
# manifest, workbook, rels and styles with lxml, so every shape is exercised
# in parts of BOTH backends.
# ---------------------------------------------------------------------------

# Part key -> zip member. Every part here is one openpyxl reads in read-only
# mode; ``content_types`` is also parsed by ``xlsx_bounds`` itself, first.
NAME_SHAPE_PARTS: dict[str, str] = {
    "shared_strings": "xl/sharedStrings.xml",
    "worksheet": "xl/worksheets/sheet1.xml",
    "styles": "xl/styles.xml",
    "workbook": "xl/workbook.xml",
    "content_types": "[Content_Types].xml",
}

# What ``name_shape_workbook`` projects to when no cap fires.
NAME_SHAPE_WORKBOOK_TEXT = "Sheet1 | Producto: 120."

# An extension namespace for fixtures that must NOT trip the URI cap.
_NS_EXT = "http://example.com/xlsx/extension/2026"

# Namespaces Excel 2016+ really writes.
_NS_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_NS_X14AC = "http://schemas.microsoft.com/office/spreadsheetml/2009/9/ac"
_NS_X14 = "http://schemas.microsoft.com/office/spreadsheetml/2009/9/main"
_NS_X15 = "http://schemas.microsoft.com/office/spreadsheetml/2010/11/main"
_NS_XR = "http://schemas.microsoft.com/office/spreadsheetml/2014/revision"
_NS_XR2 = "http://schemas.microsoft.com/office/spreadsheetml/2015/revision2"
_NS_XR3 = "http://schemas.microsoft.com/office/spreadsheetml/2016/revision3"


def _with_root_injection(xml: bytes, *, root_attrs: str, children: str) -> bytes:
    """``xml`` with ``root_attrs`` added to its root element and
    ``children`` inserted as the root's first children."""
    text = xml.decode("utf-8")
    root = text.index("<", text.index("?>") + 2)
    end = text.index(">", root)
    if text[end - 1] == "/":
        raise ValueError("the root element must not be self-closing")
    return (text[:end] + root_attrs + ">" + children + text[end + 1 :]).encode("utf-8")


def _zip_members(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for member, data in members.items():
            zf.writestr(member, data)
    return buf.getvalue()


def _name_shape_members() -> dict[str, bytes]:
    return {
        "[Content_Types].xml": _content_types_xml(
            sheet_count=1, shared_strings_part="xl/sharedStrings.xml"
        ),
        "_rels/.rels": _ROOT_RELS,
        "xl/workbook.xml": _workbook_xml(["Sheet1"]),
        "xl/_rels/workbook.xml.rels": _workbook_rels_xml(1),
        "xl/styles.xml": _STYLES_XML,
        "xl/sharedStrings.xml": shared_strings_xml(["Producto"]),
        "xl/worksheets/sheet1.xml": sheet_xml(
            '<row r="1"><c r="A1" t="s"><v>0</v></c></row><row r="2"><c r="A2"><v>120</v></c></row>',
            dimension="A1:A2",
        ),
    }


def name_shape_workbook(
    part: str,
    *,
    root_attrs: str = "",
    children: str = "",
    encoding: str = "utf-8",
    sheet_member: str = "xl/worksheets/sheet1.xml",
) -> bytes:
    """A one-sheet workbook (a shared-string header and one number, so it
    projects to ``NAME_SHAPE_WORKBOOK_TEXT``) whose ``part`` (a key of
    ``NAME_SHAPE_PARTS``) carries ``root_attrs`` on its root and
    ``children`` as the root's first children.

    An ``encoding`` other than UTF-8 re-encodes that part WITHOUT its XML
    declaration and BOM, starting with a newline — the SCOPED-001 shape:
    expat still infers UTF-16 from the 0x00 in the second byte.
    ``sheet_member`` stores the worksheet under another member name;
    openpyxl opens whatever the workbook relationship targets."""
    members = _name_shape_members()
    name = NAME_SHAPE_PARTS[part]
    members[name] = _with_root_injection(members[name], root_attrs=root_attrs, children=children)
    if encoding != "utf-8":
        body = members[name].decode("utf-8").split("?>", 1)[1]
        members[name] = ("\n" + body).encode(encoding)
    if sheet_member != "xl/worksheets/sheet1.xml":
        members["[Content_Types].xml"] = members["[Content_Types].xml"].replace(
            b"/xl/worksheets/sheet1.xml", b"/" + sheet_member.encode()
        )
        members["xl/_rels/workbook.xml.rels"] = members["xl/_rels/workbook.xml.rels"].replace(
            b"worksheets/sheet1.xml", sheet_member.removeprefix("xl/").encode()
        )
        members[sheet_member] = members.pop("xl/worksheets/sheet1.xml")
    return _zip_members(members)


def legit_namespaces_workbook() -> bytes:
    """Control: every part openpyxl reads, except the manifest (which only
    ever has its own namespace), carries the root namespaces Excel 2016+
    writes (``mc:Ignorable`` with ``x14ac``/``xr``/``xr2``/``xr3``, an
    ``xr:uid`` GUID) and the styles part an ``extLst`` with GUID extension
    URIs, as Excel writes it."""
    real_root = (
        f' xmlns:mc="{_NS_MC}" mc:Ignorable="x14ac xr xr2 xr3" xmlns:x14ac="{_NS_X14AC}"'
        f' xmlns:xr="{_NS_XR}" xmlns:xr2="{_NS_XR2}" xmlns:xr3="{_NS_XR3}"'
    )
    ext_list = (
        f'<extLst><ext uri="{{EB79DEF2-80B8-43e5-95BD-54CBDDF9020C}}" xmlns:x14="{_NS_X14}">'
        '<x14:slicerStyles defaultSlicerStyle="SlicerStyleLight1"/></ext>'
        f'<ext uri="{{9260A510-F301-46a8-8635-F512D64BE5F5}}" xmlns:x15="{_NS_X15}">'
        '<x15:timelineStyles defaultTimelineStyle="TimeSlicerStyleLight1"/></ext></extLst>'
    )
    injections = {
        "shared_strings": (real_root, ""),
        "worksheet": (real_root + ' xr:uid="{00000000-0001-0000-0000-000000000000}"', ""),
        "styles": (real_root, ext_list),
        "workbook": (real_root + ' xr:uid="{6C3A1F2E-0B7D-4E55-9A1C-3F1E2D4B5A60}"', ""),
    }
    members = _name_shape_members()
    for part, (root_attrs, children) in injections.items():
        name = NAME_SHAPE_PARTS[part]
        members[name] = _with_root_injection(
            members[name], root_attrs=root_attrs, children=children
        )
    return _zip_members(members)


def long_namespace_distinct_names_workbook(part: str, *, uri_chars: int, names: int) -> bytes:
    """RISK-001 shape A: ONE namespace URI of ``uri_chars`` characters and
    ``names`` distinct element names in it. expat keeps a copy of the URI in
    every distinct expanded name for the whole part, so the part costs
    ~uri x names while its bytes grow only with ``names``."""
    uri = "urn:" + "u" * (uri_chars - 4)
    children = "".join(f"<x:n{i}/>" for i in range(names))
    return name_shape_workbook(part, root_attrs=f' xmlns:x="{uri}"', children=children)


def same_long_name_repeated_workbook(part: str, *, uri_chars: int, repeats: int) -> bytes:
    """RISK-001 shape B: ONE name in a ``uri_chars`` namespace repeated
    ``repeats`` times. Memory stays flat; CPU grows with uri x elements
    (expat copies the URI into every name it expands, and lxml rebuilds
    ``{uri}local`` on every ``.tag`` read)."""
    uri = "urn:" + "u" * (uri_chars - 4)
    return name_shape_workbook(part, root_attrs=f' xmlns:x="{uri}"', children="<x:e/>" * repeats)


def attribute_flood_workbook(part: str, *, attributes: int) -> bytes:
    """RISK-001 shape C: ONE element with ``attributes`` distinct short
    attributes. expat builds every attribute of a tag before any callback,
    and lxml's duplicate-attribute check is quadratic in them. Under the tag
    cap (a few bytes per attribute) it is also the distinct-name flood: one
    element, so the manifest's element cap cannot fire first."""
    attrs = "".join(f' a{i}="1"' for i in range(attributes))
    return name_shape_workbook(
        part, root_attrs=f' xmlns:x="{_NS_EXT}"', children=f"<x:ext{attrs}/>"
    )


def bomless_utf16_tag_flood_workbook(part: str, *, attributes: int, encoding: str) -> bytes:
    """SCOPED-001 shape D: ``part`` in ``encoding`` with no declaration and
    no BOM, starting with a newline. Its flood tag opens with ``z="∀>"``:
    U+2200's code unit holds 0x22, a quote to a reader of UTF-8 bytes, right
    before the ``>``, so such a reader would see the tag end there while
    expat goes on to build the ``attributes`` that follow."""
    attrs = "".join(f' a{i}="1"' for i in range(attributes))
    return name_shape_workbook(
        part,
        root_attrs=f' xmlns:x="{_NS_EXT}"',
        children=f'<x:ext z="∀>"{attrs}/>',
        encoding=encoding,
    )
