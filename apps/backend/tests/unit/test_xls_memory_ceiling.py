"""Memory ceiling test for XLSParser at the worst shapes measured (ingesta-xls).

Spec: openspec/changes/ingesta-xls/specs/xls-ingestion-memory-bound/spec.md,
requirements ``xls-peak-memory-ceiling`` and
``xls-legitimate-large-workbook-not-rejected``.

ONLY memory is asserted here, never wall-clock time (``tracemalloc`` inflates
it). Same discipline as ``test_xlsx_memory_ceiling.py`` and
``test_pptx_memory_ceiling.py``: the fixtures are built at MODULE level,
before any traced window opens, and ``tracemalloc`` wraps ``parse()`` only.

Why a separate file: building the fixtures takes tens of seconds and the
traced parses ~2.5 min together (the tiny-strings SST alone ~56 s), so it
belongs with the other ``pytest.mark.memory`` modules, not the fast unit file.

Each shape is sized to the upload cap (``xls_max_upload_bytes``, 12 MiB) or
to the cap that binds it. Measured 2026-10-28 (CPython 3.12, Windows, outside
pytest, ``tracemalloc`` around ``parse()`` only, default settings):

    shape                                  file B       peak            outcome
    col255 padding, 5 sheets               11,234,816   156.7 MiB       xls_max_cells
    corner cells A1+IV65536, 50 sheets         26,112    16.0 MiB       xls_max_rows
    SST, 230000 distinct ~32-char strings  12,064,768    57.8 MiB       accepted
    SST, same bytes, 2-6 char strings      12,064,768    91.8 MiB       accepted
    one 32767-char string, 720896 cells    11,515,392    99.5 MiB       xls_max_output_bytes
    legitimate, 4 sheets x 30000 rows      10,408,960    33.7 MiB       accepted

The worst is the padding attack: xlrd materializes a WHOLE worksheet before the
parser sees its first row, so the first 65536 x 256 ragged sheet is resident
when the cell cap fires; the other four sheets never load. Declared ceiling:
256 MiB (worst measured = 61% of it), a third of the 768 MiB the spec allows
(half of the worker pod's 1536 MiB limit).

Each assertion also checks a non-vacuity floor at roughly half the measured
peak: a fixture that silently shrank, or a shape rejected before the work it
exists to measure, cannot pass.
"""

from __future__ import annotations

import tracemalloc

import pytest

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.xls_parser import XLSParser
from tests.support import xls_corpus

pytestmark = pytest.mark.memory

_SETTINGS = get_settings()
_MIB = 1 << 20

_DECLARED_CEILING_BYTES = 256 * _MIB  # 268,435,456

_COL255_SHEETS = 5
_CORNER_SHEETS = 50
_SST_STRINGS = 230_000
_LONG_STRING_CELLS = 65_536 * 11
_LEGIT_SHEETS = 4
_LEGIT_ROWS = 30_000

_COL255_ACROSS_SHEETS = xls_corpus.col255_padding(rows=65_536, sheets=_COL255_SHEETS)
_CORNER_CELLS = xls_corpus.corner_cells(_CORNER_SHEETS)
_DISTINCT_SST = xls_corpus.distinct_strings_sst(_SST_STRINGS)
_TINY_SST = xls_corpus.tiny_strings_sst(_SST_STRINGS)
_LONG_STRING = xls_corpus.long_repeated_string(_LONG_STRING_CELLS, columns=11)
_LEGIT = xls_corpus.build_xls(
    [
        [["Producto", "Cantidad", "Precio", "Region"]]
        + [[f"item-{s}-{r:06d}", r, r * 1.25, f"zona-{r % 7}"] for r in range(1, _LEGIT_ROWS + 1)]
        for s in range(_LEGIT_SHEETS)
    ]
)


def _traced_parse(raw: bytes) -> tuple[str | ParseError, int]:
    """``(text or the ParseError, peak bytes)`` of one traced ``parse()``."""
    parser = XLSParser()
    tracemalloc.start()
    try:
        try:
            outcome: str | ParseError = parser.parse(raw)
        except ParseError as exc:
            outcome = exc
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return outcome, peak


def _assert_peak(peak: int, floor_bytes: int) -> None:
    assert peak > floor_bytes, f"peak {peak} B is under the {floor_bytes} B non-vacuity floor"
    assert peak < _DECLARED_CEILING_BYTES, (
        f"peak {peak / _MIB:.1f} MiB crosses the declared "
        f"{_DECLARED_CEILING_BYTES / _MIB:.0f} MiB ceiling"
    )


def _assert_within_upload_cap(raw: bytes, *, at_least: int) -> None:
    """Sized to the cap that binds it: admitted by the upload cap, not shrunk."""
    assert at_least < len(raw) <= _SETTINGS.xls_max_upload_bytes


def test_xls_memory_ceiling_col255_padding_across_sheets() -> None:
    _assert_within_upload_cap(_COL255_ACROSS_SHEETS, at_least=10_000_000)

    outcome, peak = _traced_parse(_COL255_ACROSS_SHEETS)

    # Rejected by the cell cap, but only after the first whole sheet was
    # materialized by xlrd — which is the cost this shape exists to measure.
    assert isinstance(outcome, ParseError)
    assert "xls_max_cells" in str(outcome)
    _assert_peak(peak, floor_bytes=80 * _MIB)


def test_xls_memory_ceiling_corner_cells_on_many_sheets() -> None:
    outcome, peak = _traced_parse(_CORNER_CELLS)

    assert isinstance(outcome, ParseError)
    assert "xls_max_rows" in str(outcome)
    _assert_peak(peak, floor_bytes=8 * _MIB)


@pytest.mark.parametrize(
    ("raw", "floor_bytes"),
    [
        pytest.param(_DISTINCT_SST, 30 * _MIB, id="distinct-strings"),
        pytest.param(_TINY_SST, 45 * _MIB, id="smallest-strings"),
    ],
)
def test_xls_memory_ceiling_large_shared_string_table(raw: bytes, floor_bytes: int) -> None:
    _assert_within_upload_cap(raw, at_least=11_500_000)

    outcome, peak = _traced_parse(raw)

    assert isinstance(outcome, str), outcome
    assert outcome != ""
    _assert_peak(peak, floor_bytes=floor_bytes)


def test_xls_memory_ceiling_one_long_string_repeated() -> None:
    _assert_within_upload_cap(_LONG_STRING, at_least=11_000_000)

    outcome, peak = _traced_parse(_LONG_STRING)

    assert isinstance(outcome, ParseError)
    assert "xls_max_output_bytes" in str(outcome)
    _assert_peak(peak, floor_bytes=50 * _MIB)


def test_xls_legitimate_large_workbook_is_accepted_with_full_text() -> None:
    _assert_within_upload_cap(_LEGIT, at_least=10_000_000)
    assert _LEGIT_SHEETS * (_LEGIT_ROWS + 1) <= _SETTINGS.xls_max_rows

    outcome, peak = _traced_parse(_LEGIT)

    assert isinstance(outcome, str), outcome
    lines = outcome.split("\n")
    assert len(lines) == _LEGIT_SHEETS * _LEGIT_ROWS  # header rows are not lines
    assert (
        lines[0]
        == "Sheet1 | Producto: item-0-000001 | Cantidad: 1 | Precio: 1.25 | Region: zona-1."
    )
    assert lines[-1].startswith(f"Sheet{_LEGIT_SHEETS} | Producto: item-{_LEGIT_SHEETS - 1}-")
    _assert_peak(peak, floor_bytes=15 * _MIB)
