"""Unit tests for XLSParser (ingesta-xls).

Spec: openspec/changes/ingesta-xls/specs/text-parsers/spec.md (requirement
      xls-parser) and specs/xls-ingestion-memory-bound/spec.md (every
      requirement except the peak-memory ceiling, which lives in
      test_xls_memory_ceiling.py).

Strict TDD: this file MUST fail (RED, ModuleNotFoundError) before
`xls_parser.py` exists, then pass (GREEN) after.
"""

from __future__ import annotations

import inspect

import xlrd
import xlrd.sheet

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
