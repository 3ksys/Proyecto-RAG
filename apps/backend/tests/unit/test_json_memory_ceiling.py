"""Memory ceiling test — the 300 MiB declared invariant (design.md D5/D6).

Spec: capability `json-ingestion-memory-bound`, requirement
      `json-peak-memory-ceiling`.

ONLY memory is asserted in this module — NEVER a tight timing bound.
Measured in the design session (matching design.md D6's own finding):
`tracemalloc` inflates wall-clock time roughly 10x relative to an untraced
run, so a test asserting both memory AND a tight time bound in the same
process would misrepresent one of the two properties. The wall-clock
counterpart lives in the DELIBERATELY separate `test_json_time_ceiling.py`,
which imports `tracemalloc` ONLY as a guard asserting it is NOT active (never
to trace its own measurement) — see that module's docstring.

Runs at SHIPPED DEFAULTS (no `monkeypatch.setenv` shrinking any cap). Most
shapes in the corpus are sized AT OR JUST UNDER `json_max_input_bytes` — an
input rejected by the pre-parse cap costs approximately zero memory and is
not an interesting case for this test. `empty-container-fanout` is the
deliberate exception: design.md D7's own fixture note explains it uses a
moderate (not cap-sized) scale, because only ~7 siblings are needed to cross
`json_max_prefix_bytes` regardless of total fanout — sizing it to the cap
would only make the fixture slower to build, not more informative for THIS
module's concern (peak memory, not proving rejection).

Some shapes are expected to raise `ParseError` from a flatten-time cap
(leaves/output/prefix); that is an expected OUTCOME here, not a test
failure — this test only asserts the PEAK MEMORY observed while reaching
that outcome, never the outcome itself (correctness of each cap firing is
already covered by test_json_parser.py). A non-vacuity floor guards against
the ceiling shrinking enough to pre-reject a fixture that used to actually
exercise the parser (review Unit 5, RELI-003): a fixture rejected before
`json.loads` ever runs would report a peak near zero and this module would
report green while measuring nothing.
"""

from __future__ import annotations

import tracemalloc
from collections.abc import Iterator

import pytest

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.json_parser import JSONParser
from tests.support import json_attack_corpus

pytestmark = pytest.mark.memory

# Derived from Settings at IMPORT time (before any test's monkeypatch.setenv
# runs) — never a hardcoded literal (review Unit 5, RELI-003): a fixture
# built against a stale hardcoded cap silently drifts out of sync the moment
# the shipped default changes, exactly as happened when json_max_input_bytes
# moved from 8_388_608 to 6_291_456 (review Unit 1, RISK-001).
_INPUT_CAP = get_settings().json_max_input_bytes
_DECLARED_CEILING_BYTES = 314_572_800  # design.md D5, 300 MiB
# Non-vacuity floor (RELI-003): a fixture rejected pre-parse (e.g. by a
# shrunk-then-forgotten cap) peaks at only a few KB. 5% of the input cap is
# comfortably below every real measured peak (11.6-269.7 MiB, measured
# through parse() — the path this module times) and comfortably
# above what a pre-rejected fixture could ever report.
_NON_VACUOUS_FLOOR_BYTES = _INPUT_CAP // 20


_CORPUS_AT_CAP: dict[str, bytes] = {
    "array-of-arrays": json_attack_corpus.array_of_at_most(b"[0]", _INPUT_CAP),
    "array-of-small-objects": json_attack_corpus.array_of_at_most(b'{"a":1}', _INPUT_CAP),
    "single-array-of-strings": json_attack_corpus.array_of_at_most(b'"ab"', _INPUT_CAP),
    "many-tiny-leaves": json_attack_corpus.array_of_at_most(b"0", _INPUT_CAP),
    "deep-nesting-large-keys": json_attack_corpus.deep_nested_large_keys_at_most(
        depth=json_attack_corpus.DEPTH_100, max_bytes=_INPUT_CAP
    ),
    "giant-benign-string": json_attack_corpus.giant_benign_string(max_bytes=_INPUT_CAP),
    "empty-container-fanout": json_attack_corpus.empty_container_fanout(
        outer_key_bytes=4_000_000, sibling_count=1_000
    ),
    # Review Unit 1 (RISK-001): the STRUCTURAL worst-case json.loads
    # amplification shape — zero leaves, zero output bytes, and a per-edge
    # key too short to trip json_max_prefix_bytes either (an array index,
    # 1-6 digits). Only the pre-parse input cap can ever bound this shape;
    # this is the regression pin proving the cap is now low enough that even
    # this shape's peak stays under the 300 MiB ceiling. Depth 990 matches
    # the measured worst amplification (~45x, vs ~25x for the old
    # sibling-array shapes) and sits just under CPython's default recursion
    # limit (1000).
    "nested-lists-deep-990": json_attack_corpus.nested_lists_siblings_at_most(
        depth=990, max_bytes=_INPUT_CAP
    ),
}


@pytest.fixture
def _traced() -> Iterator[None]:
    tracemalloc.start()
    try:
        yield
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("raw", _CORPUS_AT_CAP.values(), ids=list(_CORPUS_AT_CAP))
def test_shape_at_or_under_input_cap_stays_under_declared_memory_ceiling(
    raw: bytes, _traced: None
) -> None:
    assert len(raw) <= _INPUT_CAP, "fixture must stay at/under json_max_input_bytes"

    parser = JSONParser()
    try:
        parser.parse(raw)
    except ParseError:
        pass  # a flatten-time cap firing is an expected outcome for some shapes

    _current, peak = tracemalloc.get_traced_memory()
    assert peak > _NON_VACUOUS_FLOOR_BYTES, (
        f"peak traced memory {peak} bytes is suspiciously small relative to the "
        f"{_INPUT_CAP}-byte input cap (floor: {_NON_VACUOUS_FLOOR_BYTES}) — this "
        "usually means the fixture was rejected BEFORE reaching json.loads/"
        "flatten (e.g. a lowered json_max_input_bytes making an at-cap fixture "
        "now oversized), and this test would be measuring almost nothing "
        "instead of a real peak"
    )
    assert peak <= _DECLARED_CEILING_BYTES, (
        f"peak traced memory {peak} bytes exceeds the declared "
        f"{_DECLARED_CEILING_BYTES}-byte ceiling (design.md D5)"
    )
