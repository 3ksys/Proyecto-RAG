"""Legacy Excel ``.xls`` fixture builder (ingesta-xls).

Ported from the explore generators (``xls-explore-gen.py``,
``xls-explore-hostile.py``, ``xls-explore-hostile2.py``). Every fixture is
BUILT in the test process with ``xlwt`` (a dev-only dependency) instead of
being committed: the hostile shapes are multi-MB binaries, and a builder keeps
each shape readable and reviewable.

Three families:

1. **Legitimate workbooks** — :func:`build_xls` writes typed cells (text,
   numbers, dates, booleans, errors, blanks, empty text, uncached formulas,
   merges, hidden sheets, 1900/1904 date modes). :func:`build_xlsx` writes the
   same rows with openpyxl, for the C1 byte-parity test.
2. **In-place mutators** — same-size patches to the BIFF ``Workbook`` stream
   (``DIMENSIONS``, SST counts, ``BOOLERR`` code, ``FILEPASS``, cell column,
   truncated record) or to the OLE2 container itself (FAT cycle, FAT
   self-loop, declared stream size, renamed ``Workbook`` directory entry).
   Every mutator asserts it matched at least once: a patch that matches
   nothing produces a valid file and a test that passes for the wrong reason.
3. **Hostile shapes and decoys** — padding at column 255, corner cells,
   shared-string-table pressure, a long repeated string, many empty sheets,
   and non-OLE2 bytes saved under an ``.xls`` name (raw BIFF, HTML, XML
   Spreadsheet 2003, CSV, a renamed ``.xlsx``).

**Stream layout.** ``xlwt`` writes the ``Workbook`` stream contiguously right
after the 512-byte OLE2 header, padded to at least 4096 bytes so it never
lands in the mini-stream. :func:`_workbook_stream_span` does not assume it: it
resolves the stream through the directory and FAT, and asserts the chain is
contiguous before any in-place patch is applied.
"""

from __future__ import annotations

import datetime
import functools
import io
import struct
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

import openpyxl
import xlwt

OLE2_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# BIFF record types used by the mutators.
_REC_BOF = 0x0809
_REC_EOF = 0x000A
_REC_DIMENSIONS = 0x0200
_REC_SST = 0x00FC
_REC_CONTINUE = 0x003C
_REC_BOOLERR = 0x0205
_REC_FILEPASS = 0x002F
_REC_LABELSST = 0x00FD
_REC_NUMBER = 0x0203
_REC_RK = 0x027E
_REC_BOUNDSHEET = 0x0085
_REC_LABEL = 0x0204
_REC_HLINK = 0x01B8
_REC_QUICKTIP = 0x0800

# The fixed GUID every HLINK record carries (xlrd asserts it, sheet.py:1753).
_HLINK_GUID = b"\xd0\xc9\xea\x79\xf9\xba\xce\x11\x8c\x82\x00\xaa\x00\x4b\xa9\x0b"

_FAT_END_OF_CHAIN = 0xFFFFFFFE
_DIR_ENTRY_SIZE = 128

_DATE_STYLE = "YYYY-MM-DD"
_DATETIME_STYLE = "YYYY-MM-DD HH:MM:SS"
_TIME_STYLE = "hh:mm:ss"


# ===========================================================================
# Cell markers for build_xls
# ===========================================================================


@dataclass(frozen=True)
class Blank:
    """A formatted ``BLANK`` record (xlrd ``XL_CELL_BLANK``)."""


@dataclass(frozen=True)
class EmptyText:
    """A ``LABELSST`` cell whose shared string is ``''`` (xlrd ``XL_CELL_TEXT``)."""


@dataclass(frozen=True)
class ErrorCell:
    """A cached Excel error, by its text (``"#DIV/0!"``) or raw code."""

    error: str | int


@dataclass(frozen=True)
class UncachedFormula:
    """A formula written by xlwt, which stores no cached result."""

    text: str


@dataclass(frozen=True)
class DateSerial:
    """A raw serial number written with a date/time number format, so the
    SAME serial can be placed in a 1900-mode and in a 1904-mode workbook."""

    serial: float
    num_format: str = _DATE_STYLE


Cell = object  # str | int | float | bool | date | datetime | time | None | marker
Rows = Sequence[Sequence[Cell]]


@functools.cache
def _style(num_format: str) -> xlwt.XFStyle:
    return xlwt.easyxf(num_format_str=num_format)


def _write_cell(ws: xlwt.Worksheet, rowx: int, colx: int, value: Cell) -> None:
    row = ws.row(rowx)
    if value is None:
        return
    if isinstance(value, Blank):
        row.set_cell_blank(colx, _style(_DATE_STYLE))
    elif isinstance(value, EmptyText):
        row.set_cell_text(colx, "")
    elif isinstance(value, ErrorCell):
        row.set_cell_error(colx, value.error)
    elif isinstance(value, UncachedFormula):
        ws.write(rowx, colx, xlwt.Formula(value.text))
    elif isinstance(value, DateSerial):
        ws.write(rowx, colx, value.serial, _style(value.num_format))
    elif isinstance(value, datetime.datetime):
        ws.write(rowx, colx, value, _style(_DATETIME_STYLE))
    elif isinstance(value, datetime.date):
        ws.write(rowx, colx, value, _style(_DATE_STYLE))
    elif isinstance(value, datetime.time):
        ws.write(rowx, colx, value, _style(_TIME_STYLE))
    else:
        ws.write(rowx, colx, value)


def save(wb: xlwt.Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_xls(
    sheets: Sequence[Rows],
    *,
    names: Sequence[str] | None = None,
    hidden: frozenset[int] = frozenset(),
    dates_1904: bool = False,
    merges: Sequence[tuple[int, int, int, int, int, str]] = (),
) -> bytes:
    """One worksheet per entry of ``sheets``; ``None`` cells are not written.

    ``merges`` holds ``(sheet_index, r1, r2, c1, c2, value)`` tuples written
    with ``write_merge`` (value in the top-left cell only)."""
    wb = xlwt.Workbook()
    wb.dates_1904 = dates_1904
    worksheets = []
    for index, rows in enumerate(sheets):
        name = names[index] if names is not None else f"Sheet{index + 1}"
        ws = wb.add_sheet(name)
        if index in hidden:
            ws.visibility = 1
        for rowx, row in enumerate(rows):
            for colx, value in enumerate(row):
                _write_cell(ws, rowx, colx, value)
        worksheets.append(ws)
    for sheet_index, r1, r2, c1, c2, value in merges:
        worksheets[sheet_index].write_merge(r1, r2, c1, c2, value)
    return save(wb)


def build_xlsx(sheets: Sequence[Rows], *, names: Sequence[str] | None = None) -> bytes:
    """The same rows as an ``.xlsx`` written by openpyxl (C1 parity twin)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for index, rows in enumerate(sheets):
        ws = wb.create_sheet(names[index] if names is not None else f"Sheet{index + 1}")
        for rowx, row in enumerate(rows, start=1):
            for colx, value in enumerate(row, start=1):
                if value is not None:
                    ws.cell(row=rowx, column=colx, value=value)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ===========================================================================
# BIFF record walker and Workbook-stream mutators
# ===========================================================================


def iter_records(stream: bytes | bytearray) -> Iterator[tuple[int, int, int]]:
    """Yield ``(offset, record_type, length)`` for every BIFF record."""
    offset = 0
    while offset + 4 <= len(stream):
        record_type, length = struct.unpack_from("<HH", stream, offset)
        if record_type == 0 and length == 0:
            return  # zero padding after the last EOF
        yield offset, record_type, length
        offset += 4 + length


def _sector_size(raw: bytes | bytearray) -> int:
    return int(1 << struct.unpack_from("<H", raw, 0x1E)[0])


def _sector_offset(raw: bytes | bytearray, sector: int) -> int:
    return _sector_size(raw) * (sector + 1)


_HEADER_MSAT_ENTRIES = 109


def _fat_sector_id(raw: bytes | bytearray, index: int) -> int:
    """The sector holding the ``index``-th FAT sector. The header lists the
    first 109; beyond them (files over ~7 MB with 512-byte sectors) the list
    continues in the DIFAT/MSATX chain, whose sectors hold ``n - 1`` entries
    and a pointer to the next one."""
    if index < _HEADER_MSAT_ENTRIES:
        return int(struct.unpack_from("<I", raw, 0x4C + 4 * index)[0])
    per_difat = _sector_size(raw) // 4 - 1
    index -= _HEADER_MSAT_ENTRIES
    difat = struct.unpack_from("<I", raw, 0x44)[0]
    while index >= per_difat:
        difat = struct.unpack_from("<I", raw, _sector_offset(raw, difat) + 4 * per_difat)[0]
        index -= per_difat
    return int(struct.unpack_from("<I", raw, _sector_offset(raw, difat) + 4 * index)[0])


def _fat_entry_offset(raw: bytes | bytearray, sector: int) -> int:
    per_sector = _sector_size(raw) // 4
    fat_sector = _fat_sector_id(raw, sector // per_sector)
    return int(_sector_offset(raw, fat_sector) + 4 * (sector % per_sector))


def _chain(raw: bytes | bytearray, start: int) -> list[int]:
    sectors, sector = [], start
    while sector < 0xFFFFFFFA and len(sectors) < 100_000:
        sectors.append(sector)
        sector = struct.unpack_from("<I", raw, _fat_entry_offset(raw, sector))[0]
    return sectors


def _directory_entry_offset(raw: bytes | bytearray, name: str) -> int:
    """Offset of the directory entry called ``name`` (first directory sector
    chain, linear scan)."""
    dir_start = struct.unpack_from("<I", raw, 0x30)[0]
    for sector in _chain(raw, dir_start):
        base = _sector_offset(raw, sector)
        for i in range(_sector_size(raw) // _DIR_ENTRY_SIZE):
            entry = base + i * _DIR_ENTRY_SIZE
            name_len = struct.unpack_from("<H", raw, entry + 0x40)[0]
            entry_name = bytes(raw[entry : entry + max(name_len - 2, 0)]).decode("utf-16-le")
            if entry_name == name:
                return entry
    raise AssertionError(f"no {name!r} directory entry")


def _workbook_stream_span(raw: bytes | bytearray) -> tuple[int, int]:
    """``(file_offset, size)`` of the ``Workbook`` stream, asserting its
    sectors are contiguous so an in-place patch is a plain slice write."""
    entry = _directory_entry_offset(raw, "Workbook")
    start, size = struct.unpack_from("<II", raw, entry + 0x74)
    sectors = _chain(raw, start)
    assert sectors == list(range(start, start + len(sectors))), "non-contiguous stream"
    return _sector_offset(raw, start), size


def workbook_stream(raw: bytes) -> bytes:
    offset, size = _workbook_stream_span(raw)
    return raw[offset : offset + size]


def mutate_workbook_stream(raw: bytes, patch: Callable[[bytearray], int]) -> bytes:
    """Apply a same-size in-place ``patch`` to the ``Workbook`` stream.
    ``patch`` returns how many places it changed; zero is a test bug."""
    out = bytearray(raw)
    offset, size = _workbook_stream_span(out)
    stream = bytearray(out[offset : offset + size])
    changed = patch(stream)
    assert changed > 0, "mutation matched nothing"
    assert len(stream) == size, "a stream mutation must keep its size"
    out[offset : offset + size] = stream
    return bytes(out)


def _patch_each(
    record_type: int, fn: Callable[[bytearray, int, int], bool]
) -> Callable[[bytearray], int]:
    def patch(stream: bytearray) -> int:
        count = 0
        for offset, rtype, length in list(iter_records(stream)):
            if rtype == record_type and fn(stream, offset, length):
                count += 1
        return count

    return patch


def with_dimensions(raw: bytes, *, rows: int, cols: int) -> bytes:
    """Every ``DIMENSIONS`` record claims ``rows x cols``."""

    def fn(stream: bytearray, offset: int, _length: int) -> bool:
        struct.pack_into("<IIHH", stream, offset + 4, 0, rows, 0, cols)
        return True

    return mutate_workbook_stream(raw, _patch_each(_REC_DIMENSIONS, fn))


def with_sst_counts(raw: bytes, *, total: int, unique: int) -> bytes:
    """The ``SST`` header declares ``total`` / ``unique`` strings."""

    def fn(stream: bytearray, offset: int, _length: int) -> bool:
        struct.pack_into("<II", stream, offset + 4, total, unique)
        return True

    return mutate_workbook_stream(raw, _patch_each(_REC_SST, fn))


def with_boolerr_error_code(raw: bytes, code: int) -> bytes:
    """Every ``BOOLERR`` record that holds an ERROR gets error code ``code``."""

    def fn(stream: bytearray, offset: int, _length: int) -> bool:
        if stream[offset + 4 + 7] != 1:
            return False  # a boolean, not an error
        stream[offset + 4 + 6] = code
        return True

    return mutate_workbook_stream(raw, _patch_each(_REC_BOOLERR, fn))


def with_filepass(raw: bytes) -> bytes:
    """Retype the first record after the globals ``BOF`` to ``FILEPASS``."""

    def patch(stream: bytearray) -> int:
        records = list(iter_records(stream))
        offset = records[1][0]
        struct.pack_into("<H", stream, offset, _REC_FILEPASS)
        return 1

    return mutate_workbook_stream(raw, patch)


def with_first_cell_column(raw: bytes, column: int) -> bytes:
    """Move the first ``LABELSST``/``NUMBER``/``RK`` cell to ``column`` —
    past BIFF8's 256 columns, xlrd's ``put_cell`` assert fires."""

    def patch(stream: bytearray) -> int:
        for offset, rtype, _length in iter_records(stream):
            if rtype in (_REC_LABELSST, _REC_NUMBER, _REC_RK):
                struct.pack_into("<H", stream, offset + 4 + 2, column)
                return 1
        return 0

    return mutate_workbook_stream(raw, patch)


def with_truncated_cell_record(raw: bytes) -> bytes:
    """Declare the first ``LABELSST`` record 2 bytes long instead of 10, so
    xlrd's ``unpack('<HHH', data[0:6])`` gets a short buffer."""

    def patch(stream: bytearray) -> int:
        for offset, rtype, length in iter_records(stream):
            if rtype == _REC_LABELSST and length == 10:
                struct.pack_into("<H", stream, offset + 2, 2)
                return 1
        return 0

    return mutate_workbook_stream(raw, patch)


# ===========================================================================
# OLE2 container mutators
# ===========================================================================


def _workbook_chain(raw: bytes | bytearray) -> list[int]:
    entry = _directory_entry_offset(raw, "Workbook")
    return _chain(raw, struct.unpack_from("<I", raw, entry + 0x74)[0])


def with_fat_cycle(raw: bytes) -> bytes:
    """The last sector of the ``Workbook`` chain points back to its first."""
    out = bytearray(raw)
    sectors = _workbook_chain(out)
    assert len(sectors) >= 2, "need a multi-sector stream"
    struct.pack_into("<I", out, _fat_entry_offset(out, sectors[-1]), sectors[0])
    return bytes(out)


def with_fat_self_loop(raw: bytes) -> bytes:
    """The second sector of the ``Workbook`` chain points to itself."""
    out = bytearray(raw)
    sectors = _workbook_chain(out)
    assert len(sectors) >= 2, "need a multi-sector stream"
    struct.pack_into("<I", out, _fat_entry_offset(out, sectors[1]), sectors[1])
    return bytes(out)


def with_workbook_stream_size(raw: bytes, size: int) -> bytes:
    """The directory entry declares the ``Workbook`` stream ``size`` bytes long."""
    out = bytearray(raw)
    struct.pack_into("<I", out, _directory_entry_offset(out, "Workbook") + 0x78, size)
    return bytes(out)


def _rename_directory_entry(raw: bytes, old: str, new: str) -> bytes:
    out = bytearray(raw)
    entry = _directory_entry_offset(out, old)
    encoded = new.encode("utf-16-le") + b"\x00\x00"
    assert len(encoded) <= 64
    out[entry : entry + 64] = encoded.ljust(64, b"\x00")
    struct.pack_into("<H", out, entry + 0x40, len(encoded))
    return bytes(out)


def with_renamed_workbook_entry(raw: bytes, new_name: str = "WordDocument") -> bytes:
    """No ``Workbook``/``Book`` stream left: the shape of a ``.doc`` (or an
    encrypted ``.xlsx``, whose OLE2 holds ``EncryptedPackage``) sent as ``.xls``."""
    return _rename_directory_entry(raw, "Workbook", new_name)


# ===========================================================================
# Legitimate small bases
# ===========================================================================


def small_base(rows: int = 300) -> bytes:
    """``Producto``/``Precio`` header plus ``rows - 1`` data rows (the
    explore ``base_small.xls``)."""
    data: list[list[Cell]] = [["Producto", "Precio"]]
    data += [[f"item{r}", r] for r in range(1, rows)]
    return build_xls([data])


def multi_sector_base() -> bytes:
    """A workbook whose ``Workbook`` stream spans many sectors (FAT mutators)."""
    wb = xlwt.Workbook()
    for s in range(50):
        ws = wb.add_sheet(f"S{s}")
        ws.write(0, 0, "Producto")
        ws.write(0, 1, "Precio")
        for r in range(1, 20):
            ws.write(r, 0, f"item{s}-{r}")
            ws.write(r, 1, r * 10)
    return save(wb)


# ===========================================================================
# Hostile shapes
# ===========================================================================


def col255_padding(*, rows: int = 65536, sheets: int = 1, step: int = 1) -> bytes:
    """One one-character cell at column 255 on every ``step``-th row of each
    sheet: few real cells, a ragged width of 256 on every such row."""
    wb = xlwt.Workbook()
    for s in range(sheets):
        ws = wb.add_sheet(f"S{s}")
        for r in range(0, rows, step):
            ws.write(r, 255, "a")
            if r % 4096 == 4095:
                ws.flush_row_data()
    return save(wb)


def corner_cells(sheets: int = 1) -> bytes:
    """Cells at ``A1`` and ``IV65536`` on each sheet."""
    wb = xlwt.Workbook()
    for s in range(sheets):
        ws = wb.add_sheet(f"S{s}")
        ws.write(0, 0, "a")
        ws.write(65535, 255, "z")
    return save(wb)


def distinct_strings_sst(count: int) -> bytes:
    """``count`` distinct ~32-character shared strings, five per row."""
    wb = xlwt.Workbook()
    ws = wb.add_sheet("SST")
    for i in range(count):
        r, c = divmod(i, 5)
        ws.write(r, c, f"unique-string-{i:08d}-{(i * 7919) % 10**8:08d}")
        if c == 4 and r % 4096 == 4095:
            ws.flush_row_data()
    return save(wb)


def tiny_strings_sst(count: int) -> bytes:
    """Rewrite the SST of :func:`distinct_strings_sst` in place with the
    smallest possible strings (2-6 characters, 5-9 bytes each), so the
    same bytes hold far more string objects. The cells still reference the
    first strings of the table, which is all a tiny sheet needs."""

    def patch(stream: bytearray) -> int:
        records = list(iter_records(stream))
        index = next(i for i, (_o, rt, _ln) in enumerate(records) if rt == _REC_SST)
        chunks = [records[index]]
        j = index + 1
        while records[j][1] == _REC_CONTINUE:
            chunks.append(records[j])
            j += 1
        total = 0
        for k, (offset, _rt, length) in enumerate(chunks):
            pos = offset + 4 + (8 if k == 0 else 0)
            room = length - (8 if k == 0 else 0)
            while room >= 5:
                take = 5 if room >= 10 else room  # the last string absorbs 5..9
                cch = take - 3
                struct.pack_into("<HB", stream, pos, cch, 0)
                stream[pos + 3 : pos + take] = bytes(65 + (total + i) % 26 for i in range(cch))
                pos += take
                room -= take
                total += 1
            assert room == 0, room
        struct.pack_into("<II", stream, chunks[0][0] + 4, total, total)
        return total

    return mutate_workbook_stream(distinct_strings_sst(count), patch)


def long_repeated_string(cells: int, *, length: int = 32767, columns: int = 8) -> bytes:
    """ONE ``length``-character shared string referenced from ``cells`` cells,
    ``columns`` per row (one sheet holds at most 65536 rows)."""
    wb = xlwt.Workbook()
    ws = wb.add_sheet("S")
    big = "x" * length
    for i in range(cells):
        r, c = divmod(i, columns)
        ws.write(r, c, big)
        if c == columns - 1 and r % 4096 == 4095:
            ws.flush_row_data()
    return save(wb)


def empty_sheets(count: int) -> bytes:
    """``count`` empty worksheets (explore: 20000 fit in a 6.6 MB file)."""
    wb = xlwt.Workbook()
    for s in range(count):
        wb.add_sheet(f"S{s}")
    return save(wb)


def sheets_with_one_data_row(count: int) -> bytes:
    """``count`` sheets, each with a ``Valor`` header and one row ``v{index}``."""
    return build_xls([[["Valor"], [f"v{s}"]] for s in range(count)])


def _insert_before_last_eof(raw: bytes, records: bytes) -> bytes:
    """Splice ``records`` in just before the LAST ``EOF`` of the Workbook
    stream, consuming the zero padding xlwt leaves after it so the stream
    keeps its size (and the OLE2 container needs no change).

    The sheet substream ends ``... EOF <zero padding>``; this rewrites that tail
    as ``... <records> EOF <zero padding>``, which is where xlrd reads
    per-cell records during ``Sheet.read`` (before the sheet's EOF)."""

    def patch(stream: bytearray) -> int:
        eof_offsets = [o for o, rt, _ln in iter_records(stream) if rt == _REC_EOF]
        last_eof = eof_offsets[-1]
        block = records + _record(_REC_EOF, b"")
        tail = stream[last_eof + 4 :]
        assert set(tail[: len(block)]) <= {0, _REC_EOF}, "no slack to splice into"
        assert tail.count(0) >= len(block) - 4, "not enough zero padding"
        stream[last_eof : last_eof + len(block)] = block
        return 1

    return mutate_workbook_stream(raw, patch)


def _hlink_record(frowx: int, lrowx: int, fcolx: int, lcolx: int, options: int) -> bytes:
    """One HLINK record. ``options=0`` reaches xlrd's ``type='unknown'`` branch,
    which still fills ``hyperlink_map`` over the whole ``(frowx..lrowx) x
    (fcolx..lcolx)`` range — the amplification RISK-001 exploits."""
    data = (
        struct.pack("<HHHH", frowx, lrowx, fcolx, lcolx)
        + _HLINK_GUID
        + b"\x02\x00\x00\x00"  # xlrd asserts this `dummy`
        + struct.pack("<i", options)
    )
    return _record(_REC_HLINK, data)


def with_hyperlink_over_range(
    base: bytes, *, frowx: int = 0, lrowx: int = 65535, fcolx: int = 0, lcolx: int = 65535
) -> bytes:
    """``base`` with one HLINK record spanning the given cell range spliced
    into its first worksheet. The default range is BIFF8's full grid: xlrd
    would map 65536x65536 cells to the hyperlink before any per-cell bound."""
    return _insert_before_last_eof(base, _hlink_record(frowx, lrowx, fcolx, lcolx, 0))


def with_hyperlink_and_tooltip(base: bytes, *, tip: str = "ir al sitio") -> bytes:
    """``base`` with a single-cell HLINK at ``A1`` followed by its HLINKTOOLTIP
    (QUICKTIP) — a LEGITIMATE pairing. xlrd's ``handle_quicktip`` reads the last
    hyperlink, so a parser that neutralises HLINK must neutralise QUICKTIP too
    or reject this file."""
    hlink = _hlink_record(0, 0, 0, 0, 0)
    encoded = tip.encode("utf-16-le")
    quicktip = _record(
        _REC_QUICKTIP, struct.pack("<5H", _REC_QUICKTIP, 0, 0, 0, 0) + encoded + b"\x00\x00"
    )
    return _insert_before_last_eof(base, hlink + quicktip)


def duplicate_boundsheet_offsets(
    *, n_sheets: int = 1024, filler_records: int = 10_000, filler_len: int = 2
) -> bytes:
    """A BIFF5 workbook whose ``n_sheets`` BOUNDSHEET records ALL point at one
    worksheet substream (the general overlapping-substream shape of RISK-002).

    The shared substream holds ``filler_records`` records of a type xlrd reads
    and ignores, so ``nrows`` stays 0 and no projection budget fires; the cost
    is ``n_sheets`` re-reads of the same substream. A tiny file drives huge
    record-reading work — the amplification a per-record budget must catch."""
    name = b"S"
    codepage = _record(0x0042, struct.pack("<H", 1252))
    filler = _record(0x0FFF, b"\x00" * filler_len) * filler_records
    sheet_stream = _biff5_bof(0x0010) + filler + _record(_REC_EOF, b"")

    def globals_stream(sheet_pos: int) -> bytes:
        boundsheet = _record(
            _REC_BOUNDSHEET, struct.pack("<IBBB", sheet_pos, 0, 0, len(name)) + name
        )
        return _biff5_bof(0x0005) + codepage + boundsheet * n_sheets + _record(_REC_EOF, b"")

    globals_len = len(globals_stream(0))
    stream = globals_stream(globals_len) + sheet_stream

    # A host OLE2 whose Workbook stream is large enough to hold the crafted
    # stream; the rest is zero-padded (never reached, xlrd seeks by offset).
    host = distinct_strings_sst(max(2000, len(stream) // 40))
    out = bytearray(host)
    offset, size = _workbook_stream_span(out)
    assert len(stream) <= size, f"crafted stream {len(stream)} > host stream {size}"
    out[offset : offset + size] = stream.ljust(size, b"\x00")
    return _rename_directory_entry(bytes(out), "Workbook", "Book")


def dense_minimal_records_workbook() -> bytes:
    """A BIFF5 workbook whose ONE worksheet fills its stream with header-only
    (4-byte) records, each read exactly once: the densest NON-overlapping
    stream there is. It reads about ``stream_len // 4`` records, so it is the
    boundary the record budget must still accept."""
    name = b"S"
    codepage = _record(0x0042, struct.pack("<H", 1252))

    def globals_stream(sheet_pos: int) -> bytes:
        boundsheet = _record(
            _REC_BOUNDSHEET, struct.pack("<IBBB", sheet_pos, 0, 0, len(name)) + name
        )
        return _biff5_bof(0x0005) + codepage + boundsheet + _record(_REC_EOF, b"")

    host = distinct_strings_sst(2000)
    out = bytearray(host)
    offset, size = _workbook_stream_span(out)
    globals_len = len(globals_stream(0))
    frame = len(_biff5_bof(0x0010)) + len(_record(_REC_EOF, b""))
    filler_records = (size - globals_len - frame) // 4
    sheet_stream = (
        _biff5_bof(0x0010) + _record(0x0FFF, b"") * filler_records + _record(_REC_EOF, b"")
    )
    stream = globals_stream(globals_len) + sheet_stream
    assert size - 4 < len(stream) <= size, "the minimal records must fill the stream"
    out[offset : offset + size] = stream.ljust(size, b"\x00")
    return _rename_directory_entry(bytes(out), "Workbook", "Book")


# ===========================================================================
# Non-OLE2 decoys
# ===========================================================================


def raw_biff_stream() -> bytes:
    """The bare BIFF8 ``Workbook`` stream with no OLE2 container — xlrd
    would accept it as a BIFF2-4-style raw stream."""
    return workbook_stream(small_base(5))


def html_table() -> bytes:
    return (
        b"<html><body><table><tr><td>Producto</td><td>Precio</td></tr>"
        b"<tr><td>A</td><td>1</td></tr></table></body></html>"
    )


def xml_spreadsheet_2003() -> bytes:
    return (
        b'<?xml version="1.0"?><?mso-application progid="Excel.Sheet"?>'
        b'<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" '
        b'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
        b'<Worksheet ss:Name="S"><Table><Row><Cell><Data ss:Type="String">A</Data>'
        b"</Cell></Row></Table></Worksheet></Workbook>"
    )


def csv_text() -> bytes:
    return b"Producto,Precio\nA,1\n"


def renamed_xlsx() -> bytes:
    return build_xlsx([[["Producto", "Precio"], ["A", 1]]])


# ===========================================================================
# BIFF5 (Excel 95)
# ===========================================================================


def _record(record_type: int, data: bytes) -> bytes:
    return struct.pack("<HH", record_type, len(data)) + data


def _biff5_bof(substream_type: int) -> bytes:
    # BIFF5 BOF: version 0x0500, substream type, build, year.
    return _record(_REC_BOF, struct.pack("<HHHH", 0x0500, substream_type, 0x0DBB, 0x07CC))


def _biff5_label(rowx: int, colx: int, text: str) -> bytes:
    encoded = text.encode("cp1252")
    return _record(_REC_LABEL, struct.pack("<HHHH", rowx, colx, 15, len(encoded)) + encoded)


def biff5_workbook(sheet_name: str, rows: Sequence[Sequence[str]]) -> bytes:
    """A BIFF5 (Excel 95) workbook: hand-written BIFF5 records in a ``Book``
    stream inside the OLE2 container xlwt writes.

    Text cells only, as BIFF5 ``LABEL`` records (inline 8-bit strings, no
    SST, which BIFF5 does not have). The BIFF5 stream replaces the xlwt
    BIFF8 stream in place, zero-padded to the same size, and the directory
    entry is renamed ``Workbook`` -> ``Book`` (the BIFF5 stream name)."""
    sheet_records = b"".join(
        _biff5_label(r, c, value) for r, row in enumerate(rows) for c, value in enumerate(row)
    )
    sheet_stream = _biff5_bof(0x0010) + sheet_records + _record(_REC_EOF, b"")

    name = sheet_name.encode("cp1252")
    codepage = _record(0x0042, struct.pack("<H", 1252))

    def globals_stream(sheet_pos: int) -> bytes:
        boundsheet = _record(
            _REC_BOUNDSHEET, struct.pack("<IBBB", sheet_pos, 0, 0, len(name)) + name
        )
        return _biff5_bof(0x0005) + codepage + boundsheet + _record(_REC_EOF, b"")

    globals_len = len(globals_stream(0))
    stream = globals_stream(globals_len) + sheet_stream

    host = small_base(2)
    out = bytearray(host)
    offset, size = _workbook_stream_span(out)
    assert len(stream) <= size, "BIFF5 stream larger than the host stream"
    out[offset : offset + size] = stream.ljust(size, b"\x00")
    return _rename_directory_entry(bytes(out), "Workbook", "Book")


def pre_biff5_workbook(bof_opcode: int, substream_type: int) -> bytes:
    """A minimal pre-BIFF5 stream (BIFF2/3/4/4W) in an OLE2 container: one BOF
    and one EOF, nothing else — enough for xlrd to decode the version, nothing
    for it to do afterwards.

    ``bof_opcode`` carries the version in its high byte (0x0009 BIFF2,
    0x0209 BIFF3, 0x0409 BIFF4); ``substream_type`` 0x0100 with BIFF4 is the
    4W workbook-globals stream that xlrd reports as version 45."""
    bof = _record(bof_opcode, struct.pack("<HHH", 0, substream_type, 0))
    stream = bof + _record(_REC_EOF, b"")

    out = bytearray(small_base(2))
    offset, size = _workbook_stream_span(out)
    out[offset : offset + size] = stream.ljust(size, b"\x00")
    return bytes(out)
