"""Memory ceiling test — the 300 MiB declared invariant (design.md D5, revision 3).

Spec: capability `xlsx-ingestion-memory-bound`, requirement
      `xlsx-peak-memory-ceiling` / `xlsx-legitimate-large-workbook-not-rejected`.

ONLY memory is asserted in this module — NEVER a tight timing bound, mirroring
`test_json_memory_ceiling.py`'s own separation (`tracemalloc` inflates
wall-clock time roughly 10x relative to an untraced run).

**Corpus fixtures are built at MODULE level, BEFORE any test runs** — mirrors
`test_json_memory_ceiling.py`'s own discipline exactly. Building a 220,000-row
XLSX package involves substantial Python-level string/list churn of its OWN
(unrelated to `XLSXParser.parse()`'s cost); tracing that construction INSIDE
the same window as the parse call would conflate two unrelated peaks and
report a number that does not describe what this module claims to measure.
Each test starts `tracemalloc` immediately before `parser.parse(raw)` and
stops it immediately after — the corpus-building cost is paid once at import
time, entirely outside every traced window.

The ceiling is a `max()` over TWO branches (design.md D5, revision 3 —
post-4R-review, carrying the additive manifest-parsing term M from
settings.py's `xlsx_max_content_types_bytes` derivation):

    max( 6.745*S + F + M ,                              <- branch 1: load
         2.667*S + F + 485*R + 2*O + 131_072 + M )       <- branch 2: iteration

Branch 2 out-weighs branch 1 by 6.60x at the shipped caps, so a corpus that
only exercises ordinary/dense workbooks passes VACUOUSLY — it never touches
branch 1's coefficient. `large_shared_strings_few_rows` below is the
dedicated branch-1-binding entry (task 7.2): a shared-strings table at the
cap referenced by a TINY worksheet, so the LOAD peak (6.745x S) dominates
over the iteration peak (which stays near zero for 2 rows).

Branch 2's total at the shipped caps is **294,382,545 B (280.74 MiB)**
(293,382,545 B pre-M + M's 1,000,000 B ceiling-arithmetic term), against
the 314,572,800 B (300 MiB) declared ceiling — margin **20,190,255 B
(6.418%)**. See settings.py's `xlsx_max_content_types_bytes` field comment
and its "REVISION 3" NOTE for the full derivation; any change to that
arithmetic must be mirrored here.
"""

from __future__ import annotations

import tracemalloc

import pytest

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.xlsx_parser import XLSXParser
from tests.support import xlsx_attack_corpus

pytestmark = pytest.mark.memory

_SETTINGS = get_settings()
_DECLARED_CEILING_BYTES = 314_572_800  # design.md D5, 300 MiB
# Non-vacuity floor (mirrors test_json_memory_ceiling.py's RELI-003 guard): a
# fixture rejected before load_workbook ever runs peaks at only a few KB.
_NON_VACUOUS_FLOOR_BYTES = 1_000_000

# Built ONCE, at import time, before any test's tracemalloc window opens —
# see module docstring. Each is a fixed, at-or-under-cap shape.
_DENSE_REFERENCE_PROFILE = xlsx_attack_corpus.dense_grid_workbook(
    rows=_SETTINGS.xlsx_max_rows, cols=12
)
_LARGE_SHARED_STRINGS_FEW_ROWS = xlsx_attack_corpus.large_shared_strings_few_rows_workbook(
    length=4, max_bytes=_SETTINGS.xlsx_max_shared_strings_bytes
)
_M6_AT_CAP_FULL_FIXTURE = xlsx_attack_corpus.at_cap_full_fixture(
    shared_string_length=4,
    shared_string_max_bytes=_SETTINGS.xlsx_max_shared_strings_bytes,
    rows=200_000,
    cols=12,
)
# 4R review CRITICAL 6: the corpus above never approached the OUTPUT cap
# (the dense numeric profile renders ~137 B/line, ~36% of xlsx_max_output_
# bytes at the row cap) — this shape renders 25-char shared-string DATA
# values instead of short numbers, reaching 93.9% of the output cap.
_OUTPUT_CAP_REFERENCE_PROFILE = xlsx_attack_corpus.output_cap_reference_profile(
    rows=200_000, cols=12, unique_string_count=100, string_length=25
)
# 4R review RELI-004/RESIL-003: the ONLY shape that exercises D-P2's
# whole-document retry at any real scale (every existing corpus entry
# yields real lines under data_only=True, so the retry never fires for
# any of them) — an at-cap shared-strings table combined with an
# ALL-uncached-formula grid, so BOTH the first (data_only=True, zero
# lines) and second (data_only=False) load_workbook call pay the
# shared-strings peak, settling whether `del workbook` actually releases
# the first before the second's peak forms.
_FORMULA_ONLY_AT_CAP_FIXTURE = xlsx_attack_corpus.formula_only_at_cap_workbook(
    shared_string_length=4,
    shared_string_max_bytes=_SETTINGS.xlsx_max_shared_strings_bytes,
    rows=200_000,
    cols=12,
)
# Scoped-fix-validator SCOPED-001: settings.py's `xlsx_max_content_types_bytes`
# comment cites "the oversized-manifest ceiling-corpus entry" below by name —
# this is that entry. An OVER-cap manifest (raw bytes well past the shipped
# 524,288 B cap), driven through the SAME bounded resolution path
# (`assert_shared_strings_within_bounds`) `XLSXParser.parse()` calls, must be
# rejected via `ParseError` BEFORE the peak can grow into the multi-hundred-
# MB territory the attack shape would otherwise reach.
_OVERSIZED_MANIFEST_PACKAGE = xlsx_attack_corpus.build_package_with_raw_content_types(
    content_types_xml=xlsx_attack_corpus.oversized_manifest_xml(
        entry_count=1000, padding_chars=1900
    ),
    sheets=[xlsx_attack_corpus.sheet_xml("")],
)


def _peak_of(raw: bytes) -> int:
    """Trace ONLY `parser.parse(raw)` — `raw` must already be fully built
    before this function is called (see module docstring)."""
    parser = XLSXParser()
    tracemalloc.start()
    try:
        try:
            parser.parse(raw)
        except ParseError:
            pass  # a cap firing is an expected outcome for some corpus shapes
        _current, peak = tracemalloc.get_traced_memory()
        return peak
    finally:
        tracemalloc.stop()


# ---------------------------------------------------------------------------
# Branch 2 (iteration) — M5-shaped dense reference profile at the row cap
# ---------------------------------------------------------------------------


def test_dense_reference_profile_at_row_cap_stays_under_ceiling() -> None:
    peak = _peak_of(_DENSE_REFERENCE_PROFILE)

    assert peak > _NON_VACUOUS_FLOOR_BYTES, (
        f"peak traced memory {peak} bytes is suspiciously small for a "
        f"{_SETTINGS.xlsx_max_rows}-row workbook — this fixture may have been "
        "rejected before load_workbook ever ran"
    )
    assert peak <= _DECLARED_CEILING_BYTES, (
        f"peak traced memory {peak} bytes exceeds the declared "
        f"{_DECLARED_CEILING_BYTES}-byte ceiling (design.md D5)"
    )


# ---------------------------------------------------------------------------
# Branch 1 (load) — REQUIRED entry (task 7.2): large shared-strings table,
# few rows, makes branch 1 the binding term.
# ---------------------------------------------------------------------------


def test_large_shared_strings_few_rows_stays_under_ceiling_branch_1_binding() -> None:
    """Branch 1 is 6.745*S + F ~= 44.4 MiB at the shipped shared-strings cap
    — comfortably under the 300 MiB ceiling on its own — but this entry is
    NOT redundant with the dense-reference-profile entry above: it is the
    ONLY corpus shape that exercises branch 1's coefficient at all. A ceiling
    test built only from ordinary/dense workbooks never drives S anywhere
    near its cap while R/O stay tiny, so branch 1's term would silently go
    unmeasured — exactly the vacuous-corpus failure mode design.md D5 warns
    against. Do NOT remove this entry as "redundant" with the dense profile.
    """
    peak = _peak_of(_LARGE_SHARED_STRINGS_FEW_ROWS)

    assert peak > _NON_VACUOUS_FLOOR_BYTES, (
        f"peak traced memory {peak} bytes is suspiciously small for a "
        f"{_SETTINGS.xlsx_max_shared_strings_bytes}-byte shared-strings table "
        "— this fixture may have been rejected before load_workbook ever ran"
    )
    assert peak <= _DECLARED_CEILING_BYTES, (
        f"peak traced memory {peak} bytes exceeds the declared "
        f"{_DECLARED_CEILING_BYTES}-byte ceiling (design.md D5)"
    )


# ---------------------------------------------------------------------------
# M6's at-cap FULL fixture — cross-check maximising S and R simultaneously
# ---------------------------------------------------------------------------


def test_m6_at_cap_full_fixture_stays_under_ceiling() -> None:
    """The corner both branches are supposed to survive together: a
    shared-strings table at (or just under) its cap AND a dense grid at the
    row cap, in the SAME package (design.md D5/D6's own at-cap fixture)."""
    peak = _peak_of(_M6_AT_CAP_FULL_FIXTURE)

    assert peak > _NON_VACUOUS_FLOOR_BYTES
    assert peak <= _DECLARED_CEILING_BYTES, (
        f"peak traced memory {peak} bytes exceeds the declared "
        f"{_DECLARED_CEILING_BYTES}-byte ceiling (design.md D5)"
    )


# ---------------------------------------------------------------------------
# Scoped-fix-validator SCOPED-001 — the oversized-manifest shape, driven
# through XLSXParser.parse() end-to-end, cited by name in settings.py's
# `xlsx_max_content_types_bytes` comment. That citation was FALSE until this
# entry existed (`grep -c manifest tests/unit/test_xlsx_memory_ceiling.py`
# returned 0) — a comment asserting "confirmed by test X" when X does not
# exist is worse than no comment.
# ---------------------------------------------------------------------------


def test_oversized_manifest_is_rejected_before_its_peak_can_grow() -> None:
    """An over-cap `[Content_Types].xml` (well past the shipped
    `xlsx_max_content_types_bytes` = 524,288 B) must be rejected via
    `ParseError` through the REAL `XLSXParser.parse()` call, and the
    resulting peak must stay far below the declared ceiling — proving
    rejection happens BEFORE the manifest's own parse cost can grow, not
    merely that some later, unrelated cap eventually catches it."""
    parser = XLSXParser()
    tracemalloc.start()
    try:
        with pytest.raises(ParseError, match="xlsx_max_content_types_bytes"):
            parser.parse(_OVERSIZED_MANIFEST_PACKAGE)
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    # Rejected early: nowhere near the ceiling, and nowhere near what an
    # unbounded DOM-parse of this ~2 MB manifest would actually cost.
    assert peak < 5_000_000, (
        f"peak traced memory {peak} bytes is too large for a manifest that "
        "should have been rejected during a governed, chunked read — this "
        "would indicate the byte cap fired LATE, after most of the payload "
        "was already processed, not early as the ceiling comment claims"
    )


# ---------------------------------------------------------------------------
# 4R review CRITICAL 6 — output-cap-driving shape
# ---------------------------------------------------------------------------


def test_output_cap_reference_profile_stays_under_ceiling() -> None:
    """Drives cumulative rendered output to 93.9% of xlsx_max_output_bytes
    (vs. ~36% for the dense numeric profile) — the spec requires each
    ceiling-corpus shape "sized up to its respective accepted cap", and O's
    own term (2*O = 160 MiB of branch 2's 294,382,545 B / 280.74 MiB total,
    revision 3) was previously UNTESTED anywhere near its actual budget."""
    peak = _peak_of(_OUTPUT_CAP_REFERENCE_PROFILE)

    assert peak > _NON_VACUOUS_FLOOR_BYTES
    assert peak <= _DECLARED_CEILING_BYTES, (
        f"peak traced memory {peak} bytes exceeds the declared "
        f"{_DECLARED_CEILING_BYTES}-byte ceiling (design.md D5)"
    )


# ---------------------------------------------------------------------------
# 4R review RELI-004 / RESIL-003 — formula-only retry at real scale
# ---------------------------------------------------------------------------


def test_formula_only_at_cap_workbook_stays_under_ceiling_and_reports_the_real_margin() -> None:
    """RELI-004: the spec names a formula-only workbook among the ceiling
    corpus shapes and there was none — this is that shape, at real (200k-row,
    at-cap-shared-strings) scale, the ONLY one that exercises D-P2's retry.

    RESIL-003: `del workbook` between the two loads cannot FORCE release,
    because `Workbook._sheets -> ReadOnlyWorksheet.parent -> Workbook` is a
    reference cycle — reclamation waits on the generational collector. If
    the first load's retained shared-strings table is NOT released before
    the second load's `read_strings()` call, the two S-sized peaks (each
    ~2.667x-6.745x of xlsx_max_shared_strings_bytes) would ADD instead of
    staying sequential, eating into branch 2's declared 6.418% margin
    (20,190,255 B, revision 3). This test reports the REAL measured number
    rather than assuming either outcome.
    """
    peak = _peak_of(_FORMULA_ONLY_AT_CAP_FIXTURE)
    margin_bytes = _DECLARED_CEILING_BYTES - peak
    margin_pct = margin_bytes / _DECLARED_CEILING_BYTES * 100

    print(  # noqa: T201 — deliberate: this number belongs in the PR/apply record
        f"formula-only at-cap fixture: peak={peak} bytes "
        f"({peak / 1024 / 1024:.2f} MiB), margin={margin_bytes} bytes "
        f"({margin_pct:.2f}%)"
    )

    assert peak > _NON_VACUOUS_FLOOR_BYTES
    assert peak <= _DECLARED_CEILING_BYTES, (
        f"peak traced memory {peak} bytes ({peak / 1024 / 1024:.2f} MiB) exceeds the "
        f"declared {_DECLARED_CEILING_BYTES}-byte ceiling (design.md D5) — RESIL-003's "
        "concern is confirmed: the two load peaks are NOT staying sequential"
    )


# ---------------------------------------------------------------------------
# False positives (task 7.3) — legitimate large workbook NOT rejected
# ---------------------------------------------------------------------------


def test_m5_shaped_realistic_large_workbook_is_accepted_and_returns_full_text() -> None:
    """xlsx-legitimate-large-workbook-not-rejected: a workbook at the row cap
    with no shape crossing any individual cap MUST be accepted, returning
    the full expected text — not merely "does not crash"."""
    text = XLSXParser().parse(_DENSE_REFERENCE_PROFILE)
    lines = text.split("\n")

    # Row 1 holds NUMERIC values (not all-str), so D-P1 does NOT treat it as
    # a header — every row, including row 1, renders as a data line.
    assert len(lines) == _SETTINGS.xlsx_max_rows
    assert lines[0].startswith("Sheet1 | ")
    assert lines[-1].startswith("Sheet1 | ")
