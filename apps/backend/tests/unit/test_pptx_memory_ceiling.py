"""Memory ceiling test for PPTXParser at its budget maxima (ingesta-pptx).

Spec: openspec/changes/ingesta-pptx/specs/text-parsers/spec.md, requirement
``pptx-projection-bounds``.

ONLY memory is asserted here, never wall-clock time (``tracemalloc`` inflates
it roughly 10x). Mirrors ``test_xlsx_memory_ceiling.py``'s discipline: the
fixtures are built at MODULE level, before any traced window opens, so their
construction cost is never conflated with the parse.

Why a separate file: the element-cap case takes 70-130 s under
``tracemalloc`` (two runs on 2026-10-27; plus ~22 s building the fixtures at
import), so it belongs with the other memory-ceiling modules
(``pytest.mark.memory``), not in the fast unit file.

The two shapes, each at the caps that bound it:
    - ``every_part_at_element_cap``: every parsed part (presentation,
      presentation rels, slide, slide rels, notes) at ``pptx_max_part_elements``
      with attribute-heavy elements — the costliest DOM a part can buy. The
      parser holds at most ONE part DOM at a time; if it retained them, the
      peak would be ~5x one DOM and this test fails.
    - ``text_at_part_and_output_caps``: one text run just under
      ``pptx_max_part_bytes`` that projects just under ``pptx_max_output_bytes``.
"""

from __future__ import annotations

import tracemalloc

import pytest

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.pptx_parser import PPTXParser
from tests.support import pptx_corpus

pytestmark = pytest.mark.memory

_SETTINGS = get_settings()
# Declared ceiling for PPTXParser.parse() at the shipped caps. Measured
# (2026-10-27, CPython 3.12, Windows): every_part_at_element_cap peaks at
# 128,860,456 B (122.9 MiB) — the same as ONE flooded part parsed alone
# (122.8 MiB), which is what shows only one DOM is alive at a time;
# text_at_part_and_output_caps peaks at 50,346,309 B (48.0 MiB). Margin to
# the ceiling: 30%.
_DECLARED_CEILING_BYTES = 167_772_160  # 160 MiB
# Non-vacuity floor: a fixture rejected before any DOM is built peaks at a
# few KB — passing the ceiling that way would prove nothing.
_NON_VACUOUS_FLOOR_BYTES = 20_000_000

_EVERY_PART_AT_ELEMENT_CAP = pptx_corpus.every_part_at_element_cap_deck(
    elements=_SETTINGS.pptx_max_part_elements - 50
)
_TEXT_AT_PART_AND_OUTPUT_CAPS = pptx_corpus.build_deck(
    [pptx_corpus.text_heavy_slide(text_bytes=_SETTINGS.pptx_max_part_bytes - 4096)]
)


@pytest.mark.parametrize(
    ("raw", "expected_output_min_bytes"),
    [
        (_EVERY_PART_AT_ELEMENT_CAP, 0),
        (_TEXT_AT_PART_AND_OUTPUT_CAPS, _SETTINGS.pptx_max_output_bytes - 8192),
    ],
    ids=["every_part_at_element_cap", "text_at_part_and_output_caps"],
)
def test_pptx_peak_memory_at_budget_maxima_stays_under_declared_ceiling(
    raw: bytes, expected_output_min_bytes: int
) -> None:
    parser = PPTXParser()

    tracemalloc.start()
    try:
        text = parser.parse(raw)
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    # The fixture was accepted (not rejected early by a cap) and did the work.
    assert len(text.encode()) >= expected_output_min_bytes
    assert peak > _NON_VACUOUS_FLOOR_BYTES, f"peak {peak} B is vacuously small"
    assert peak < _DECLARED_CEILING_BYTES, (
        f"peak {peak / 2**20:.1f} MiB crosses the declared "
        f"{_DECLARED_CEILING_BYTES / 2**20:.0f} MiB ceiling"
    )
