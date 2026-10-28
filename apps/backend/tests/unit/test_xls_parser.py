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
from collections.abc import Callable

import pytest
import xlrd
import xlrd.sheet

import mobeats_kb.infrastructure.parsers.xlsx_parser as xlsx_parser_module
from mobeats_kb.api.settings import Settings
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.xlsx_bounds import ProjectionBudget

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
