"""Wall-clock ceiling test — pins the CPU-DoS finding from design.md D7.

Spec: capability `json-ingestion-memory-bound` (the resource-exhaustion
      surface as a whole covers both peak-memory AND allocation-TRAFFIC
      attacks; this module targets the latter).

`perf_counter` for the actual measurement — `tracemalloc` IS imported here,
but ONLY as an autouse guard asserting it is NOT currently tracing (see
`_refuse_to_measure_time_under_tracemalloc` below); this module never calls
`tracemalloc.start()` itself and never traces its own measurement. Measured
in the design session (matching design.md D6's own finding): `tracemalloc`
inflates wall-clock time roughly 10x relative to an untraced run, so mixing
the two concerns in one process would misrepresent whichever one runs
second. The peak-memory counterpart lives in the deliberately separate
`test_json_memory_ceiling.py`.

Design.md D7's empty-container-fanout shape (`{"<~4 MiB key>": {"0": {},
"1": {}, ...}}`) has ZERO leaves and ZERO output bytes — `json_max_leaves`
and `json_max_output_bytes` are structurally blind to it. Only
`json_max_prefix_bytes` sees it (test_json_parser.py's
`test_corpus_shape_7_empty_container_fanout_rejected_via_prefix_cap` proves
correctness with a MINIMAL ~20-sibling fixture, since the cumulative
per-edge charge crosses the cap after only ~7 siblings regardless of how
many more exist).

THIS module exists for a different reason: it is a REGRESSION PIN. If
`charge_prefix` is ever removed, reordered to run AFTER `child_prefix` is
built, or its cap raised without re-deriving D5's ceiling, the retired
reference's defect returns — the flatten loop would then iterate every
sibling, re-building a several-MiB f-string each time (measured, in the
design phase, at 91.23s of CPU time for ~307,529 siblings at an 8.29 MiB
input — that measurement describes the RETIRED, unfixed reference, not this
implementation). This test builds a fixture with as many siblings as fit
under the SHIPPED `json_max_input_bytes` (solved dynamically, not a fixed
sibling count tied to one specific cap value — review Unit 6) so a
broken/removed prefix charge would blow past a "generous" wall-clock bound
here, even though it passes near-instantly today.
"""

from __future__ import annotations

import time
import tracemalloc  # SOLO para el guard de abajo — este módulo NUNCA lo activa

import pytest

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.json_parser import JSONParser
from tests.support import json_attack_corpus


@pytest.fixture(autouse=True)
def _refuse_to_measure_time_under_tracemalloc() -> None:
    """Convierte en CHEQUEO el aislamiento que hasta acá era sólo disciplina.

    Hallazgo `WARNING-2` del verify: la separación memoria/tiempo dependía de
    que cada test pareara bien `tracemalloc.start()/stop()`. Nadie lo
    verificaba, así que un test futuro que olvidara el `stop()` haría que ESTE
    módulo midiera tiempo bajo instrumentación — y `tracemalloc` infla el
    wall-clock ~10x (medido en esta sesión: 24.77 s donde el real era 2.65 s).

    El resultado no sería un fallo ruidoso sino un techo de tiempo que pasa por
    la razón equivocada, que es justo el modo de falla que este cambio existe
    para no repetir.
    """
    assert not tracemalloc.is_tracing(), (
        "tracemalloc está activo al entrar a un test de techo de TIEMPO: la "
        "medición estaría inflada ~10x. Algún test previo no cerró su "
        "tracemalloc.stop(), o los dos módulos de techo se mezclaron."
    )


pytestmark = pytest.mark.memory

# Derived from Settings at IMPORT time (review Unit 6: a hardcoded copy of
# this cap is exactly what made this fixture silently become OVERSIZED — and
# the whole test start failing with a pre-parse ParseError instead of
# exercising json_max_prefix_bytes — the moment review Unit 1 lowered
# json_max_input_bytes from 8_388_608 to 6_291_456).
_INPUT_CAP = get_settings().json_max_input_bytes

# Generous bound: the CURRENT (fixed) implementation was measured in this
# session to complete in well under 1 second for this exact fixture (build +
# json.loads + flatten-to-rejection). 10s leaves an order of magnitude of
# headroom for slower CI hardware while remaining far below the ~88s a
# regressed (uncapped) prefix charge would take on a fixture this size.
_GENEROUS_WALL_CLOCK_BOUND_SECONDS = 10.0


def test_empty_container_fanout_at_design_scale_terminates_promptly() -> None:
    """A design-scale (as many siblings as fit under the shipped
    `json_max_input_bytes`) instance of design.md D7's shape must be
    rejected (via `json_max_prefix_bytes`) within a generous wall-clock
    bound — proving the fix stops the CPU-DoS attack, not just a toy-scale
    reproduction of it. The sibling count is SOLVED against whatever the cap
    currently is (`json_attack_corpus.empty_container_fanout_at_most`), not
    a fixed literal picked against one specific cap value.

    Review Unit 6, item 7 correction: an EARLIER version of this docstring
    claimed a regression would be caught "by time" — measured, that is only
    PARTIALLY true. `pytest.raises(...)` executes the ENTIRE `with`-block
    (including the slow parse call) before evaluating whether an exception
    was raised, so:
      - If `charge_prefix` is REMOVED (or its cap effectively disabled) so
        the cumulative charge never crosses ANY cap, `parser.parse(raw)`
        runs to completion WITHOUT raising — measured at ~24s for this
        fixture — and `pytest.raises` fails with "DID NOT RAISE", never
        reaching the `elapsed <=` assertion below at all.
      - If the cap is merely RAISED (not removed) so it is still crossed,
        just much later, `ParseError` DOES fire, and THIS is the case the
        `elapsed <=` assertion below actually catches.
    Both are real regressions this fixture makes expensive to reintroduce
    silently (either path takes seconds, not milliseconds, to fail) — but
    the FAILURE MESSAGE differs by scenario, and only the second one is
    genuinely a "time ceiling" failure in the literal sense.
    """
    raw = json_attack_corpus.empty_container_fanout_at_most(
        outer_key_bytes=4_000_000, max_bytes=_INPUT_CAP
    )
    assert len(raw) <= _INPUT_CAP, (
        f"fixture is {len(raw)} bytes, over json_max_input_bytes — it would be "
        "rejected by the pre-parse cap instead of exercising json_max_prefix_bytes"
    )

    parser = JSONParser()
    start = time.perf_counter()
    with pytest.raises(ParseError, match="json_max_prefix_bytes"):
        parser.parse(raw)
    elapsed = time.perf_counter() - start

    assert elapsed <= _GENEROUS_WALL_CLOCK_BOUND_SECONDS, (
        f"flatten took {elapsed:.2f}s against a {_GENEROUS_WALL_CLOCK_BOUND_SECONDS}s "
        "generous bound — the prefix charge may no longer be aborting the "
        "allocation-traffic attack promptly (design.md D7)"
    )
