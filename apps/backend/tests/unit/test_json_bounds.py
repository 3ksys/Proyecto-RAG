"""Unit tests for the format-agnostic JSON flatten/pre-parse budget helper.

Spec: openspec/changes/ingest-json-source-type/specs/json-ingestion-memory-bound/
      spec.md (capability `json-ingestion-memory-bound`)
Design: design.md D1-D3 (`json_bounds.py` mirrors `archive_bounds.py`: no
        `Settings` import, only raw numbers in).

Pins two independent invariants:
    1. `assert_input_within_bounds` rejects strictly-over-cap raw bytes and
       passes bytes at/under the cap.
    2. `FlattenBudget`'s three counters (prefix/leaf/output) are independent —
       each raises `ParseError` on ITS OWN cap, naming its own setting, and
       charging one never affects another's count.
"""

from __future__ import annotations

import pytest

from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.json_bounds import (
    FlattenBudget,
    assert_input_within_bounds,
)

# ---------------------------------------------------------------------------
# assert_input_within_bounds
# ---------------------------------------------------------------------------


def test_input_under_cap_does_not_raise() -> None:
    assert assert_input_within_bounds(b"x" * 10, max_input_bytes=100) is None


def test_input_exactly_at_cap_does_not_raise() -> None:
    assert assert_input_within_bounds(b"x" * 100, max_input_bytes=100) is None


def test_input_over_cap_raises_parse_error() -> None:
    with pytest.raises(ParseError):
        assert_input_within_bounds(b"x" * 101, max_input_bytes=100)


# ---------------------------------------------------------------------------
# FlattenBudget.charge_prefix
# ---------------------------------------------------------------------------


def test_charge_prefix_under_cap_does_not_raise() -> None:
    budget = FlattenBudget(max_leaves=10, max_output_bytes=100, max_prefix_bytes=50)
    budget.charge_prefix(10)
    budget.charge_prefix(10)  # cumulative 20, still under 50


def test_charge_prefix_over_cap_raises_parse_error() -> None:
    budget = FlattenBudget(max_leaves=10, max_output_bytes=100, max_prefix_bytes=50)
    with pytest.raises(ParseError, match="json_max_prefix_bytes"):
        budget.charge_prefix(51)


def test_charge_prefix_cumulative_crossing_raises() -> None:
    """Charges accumulate across calls — the cap is cumulative, not per-call."""
    budget = FlattenBudget(max_leaves=10, max_output_bytes=100, max_prefix_bytes=50)
    budget.charge_prefix(30)
    with pytest.raises(ParseError, match="json_max_prefix_bytes"):
        budget.charge_prefix(30)  # cumulative 60 > 50


# ---------------------------------------------------------------------------
# FlattenBudget.charge_leaf
# ---------------------------------------------------------------------------


def test_charge_leaf_under_cap_does_not_raise() -> None:
    budget = FlattenBudget(max_leaves=2, max_output_bytes=100, max_prefix_bytes=100)
    budget.charge_leaf()
    budget.charge_leaf()


def test_charge_leaf_over_cap_raises_parse_error() -> None:
    budget = FlattenBudget(max_leaves=1, max_output_bytes=100, max_prefix_bytes=100)
    budget.charge_leaf()
    with pytest.raises(ParseError, match="json_max_leaves"):
        budget.charge_leaf()


# ---------------------------------------------------------------------------
# FlattenBudget.charge_output
# ---------------------------------------------------------------------------


def test_charge_output_under_cap_does_not_raise() -> None:
    budget = FlattenBudget(max_leaves=10, max_output_bytes=20, max_prefix_bytes=100)
    budget.charge_output("hello")


def test_charge_output_over_cap_raises_parse_error() -> None:
    budget = FlattenBudget(max_leaves=10, max_output_bytes=5, max_prefix_bytes=100)
    with pytest.raises(ParseError, match="json_max_output_bytes"):
        budget.charge_output("this line is longer than 5 bytes")


def test_charge_output_cumulative_crossing_raises() -> None:
    budget = FlattenBudget(max_leaves=10, max_output_bytes=10, max_prefix_bytes=100)
    budget.charge_output("12345")
    with pytest.raises(ParseError, match="json_max_output_bytes"):
        budget.charge_output("678901")  # cumulative 11 > 10


# ---------------------------------------------------------------------------
# Independence — charging one counter never affects another's count.
# ---------------------------------------------------------------------------


def test_counters_are_independent() -> None:
    """Crossing the leaf cap must not be affected by prior prefix/output
    charges, and vice versa — each counter tracks only its own charges."""
    budget = FlattenBudget(max_leaves=1, max_output_bytes=1_000, max_prefix_bytes=1_000)
    budget.charge_prefix(500)
    budget.charge_output("some rendered line")
    budget.charge_leaf()
    with pytest.raises(ParseError, match="json_max_leaves"):
        budget.charge_leaf()
