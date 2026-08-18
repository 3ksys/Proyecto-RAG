# Tasks: Ingest `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` (XLSX)

> **Size-budget deviation, declared**: the `sdd-tasks` skill's 530-word budget is exceeded, matching
> `design.md`'s own declared deviation. This change carries 6 caps (not 4), a load-bearing D7
> resolution risk, a D-P2 retry state machine, and D-P1 header heuristic — each needs its own
> RED/GREEN pair traceable to design. Compressing it would delete the traceability.

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~600-650 production / ~950-1050 test (excluded from budget) |
| 400-line budget risk | High |
| Chained PRs recommended | Yes (recommendation not taken — user resolved `size:exception`) |
| Suggested split | Single PR (`size:exception`), containing 3 reviewable COMMITS: foundation -> parser core -> registration |
| Delivery strategy | ask-on-risk |
| Chain strategy | size-exception |

Decision needed before apply: No
Chained PRs recommended: Yes
Chain strategy: size-exception
400-line budget risk: High

### Delivery decision — `size:exception`, recorded

The `ask-on-risk` gate fired (High budget risk, chained PRs recommended). The user was shown
the three-way choice — feature-branch-chain, stacked-to-main, or a single PR with
`size:exception` — together with the stated cost of the single-PR route: ~650 production lines
in one review is where reviewer attention degrades, and this change carries exactly the class
of detail that gets lost in a long diff (which zip member the shared-strings cap charges, which
axis the streaming cap bounds).

**The user chose a single PR with `size:exception`.** The suggested three-way split stays in
this document as the work-unit structure for COMMITS — apply should still land foundation,
parser core, and registration as separate, individually reviewable commits — but they ship in
one PR rather than a chain. `size:exception` is hereby recorded for this change. Apply runs with
`delivery_strategy: single-pr`, `chain_strategy: size-exception`, `size:exception: recorded`.

Independent of PR shape: at ~600-650 authored PRODUCTION lines this change classifies as HIGH
review tier, so **post-apply review is the full 4R set** (risk, resilience, readability,
reliability), not a single lens. Test lines are excluded from the 400-line budget by policy.

Note: production estimate is materially larger than the JSON precedent (~305 lines) because XLSX
carries 6 caps vs. 4, a D7 shared-strings resolution risk (relocated to `[Content_Types].xml`,
not closed — task 1.1), a D-P2 sequential-retry state machine, a D-P1 header heuristic,
D-P5/D-P6/D-P7 multi-sheet/skip/date rendering, a mandatory hand-authored fixture corpus (D10),
and now a two-branch memory ceiling (task 7.2) plus an XML-backend guard (task 9.3). Expect the
full 4R post-apply review regardless of size (resource-exhaustion/DoS surface), per repo
review-lens rules.

### Suggested Work Units (COMMITS inside the single `size:exception` PR)

| Unit | Goal | Commit | Focused test command | Runtime harness | Rollback boundary |
|------|------|--------|----------------------|-----------------|-------------------|
| 1 | D7 resolution proof + `xlsx_attack_corpus.py` + `xlsx_bounds.py` + 6 settings fields (post-D6 values) | Commit 1 | `uv run pytest tests/unit/test_xlsx_bounds.py -q` | N/A — pure unit tests, no external service | Delete `xlsx_bounds.py`, `tests/support/xlsx_attack_corpus.py`; revert `api/settings.py` additions |
| 2 | `xlsx_parser.py` (C1 rendering, D-P1/P2/P5/P6/P7), bound wiring, attack-corpus scenarios, no-dimension guard, two-branch memory ceiling | Commit 2 | `uv run pytest tests/unit/test_xlsx_parser.py tests/unit/test_xlsx_memory_ceiling.py -q` | N/A — pure unit tests, no external service | Delete `xlsx_parser.py`, `test_xlsx_parser.py`, `test_xlsx_memory_ceiling.py` |
| 3 | Registry entry + `_FORMAT_META`/`_FORMAT_MAX_BYTES` (same commit), `openpyxl` main dependency + import-linter entry + XML-backend guard, mutation checklist, full suite | Commit 3 | `uv run pytest tests/unit/test_text_parsers.py tests/unit/test_formats_contract.py -q` | `KB_REQUIRE_INTEGRATION=1 uv run pytest` (full suite, once) | Revert `_REGISTRY`/`_FORMAT_META`/`_FORMAT_MAX_BYTES` entries, `pyproject.toml`/`uv.lock` dependency addition |

## Phase 1: Foundation — D7 resolution, hand-authored corpus, bounds helper, settings

- [x] 1.1 **BLOCKING (D7) — relocated, not closed**: design's source reading of the pinned
      `openpyxl/reader/excel.py` 3.1.5 found the shared-strings part is resolved via
      `[Content_Types].xml` (`self.package.find(SHARED_STRINGS)` -> `ct.PartName[1:]`), NOT via
      `xl/_rels/workbook.xml.rels` as originally hypothesized. This was a source reading, not a
      measurement — a non-conventional target is still declarable through `[Content_Types].xml`.
      Record this mechanism as a code comment cited by 1.4's implementation — this gates
      1.3/1.4/1.5, not the whole apply. Task 1.3's RED test remains a hard requirement: if
      bypassed, the residual bound is `xlsx_max_decompressed_bytes x 6.745` of peak
      (176 MiB x 6.745 = ~1.16 GiB).
- [x] 1.2 Create `apps/backend/tests/support/xlsx_attack_corpus.py` (D10) — hand-authored,
      format-legal `.xlsx` package builder using string templates + `zipfile`, mirroring
      `json_attack_corpus.py`'s role. Every fixture verified by re-opening as a plain zip and
      counting `<si>`/`<row `/`<c ` elements before use. Do NOT use `openpyxl.Workbook().save()` —
      it never writes `sharedStrings.xml` (D10, measured). Include a builder for a shared-strings
      part at a NON-conventional path (D7).
- [x] 1.3 RED (**D7**): `tests/unit/test_xlsx_bounds.py::test_shared_strings_charge_targets_the_member_openpyxl_actually_reads`
      — using 1.2's non-conventional-path fixture, assert the cap fires against the member
      openpyxl's own resolution mechanism reads (per 1.1's finding), not the literal path.
      Also RED: `assert_shared_strings_within_bounds` raises `ParseError` over
      `xlsx_max_shared_strings_bytes`, passes at/under; a missing shared-strings part charges 0
      and is not an error (D7/D10); `ProjectionBudget.charge_row/charge_cells/charge_output` each
      raise `ParseError` independently past their own cap.
- [x] 1.4 GREEN: create `infrastructure/parsers/xlsx_bounds.py` — `assert_shared_strings_within_bounds`
      (resolving the part per 1.1's finding, chunked governed read, abort mid-read at the cap,
      `ZipInfo.file_size` never consulted) + `class ProjectionBudget` (`__slots__`, D8 charge sites).
      No `Settings` import — mirrors `json_bounds.py`.
- [x] 1.5 Add 6 settings fields to `api/settings.py`, ALL in one block (single source of truth —
      changing a cap touches only this task). **Values below are POST-D6**: the additivity
      experiment returned DISJOINT (overlap fraction -0.0013; shared-strings transient released
      before the iteration peak forms, measured flat at 40.47 MiB through 10,000 rows), and design
      re-derived accordingly. `xlsx_max_upload_bytes=12_582_912` (12 MiB, was 10 MiB);
      `xlsx_max_decompressed_bytes=184_549_376` (176 MiB, was 160 MiB); `ooxml_max_members=1024`
      (reused, unchanged); `xlsx_max_shared_strings_bytes=6_291_456` (unchanged, but now carries
      TWO coefficients — 6.745x branch 1, 2.667x branch 2, see the ceiling comment below);
      `xlsx_max_rows=220_000` (was 200,000 — **NOT** the ~250,000 D6 itself predicted: rows and
      output are coupled, since each row adds a rendered line to the `2 x O` term, so the real
      exchange rate is 1,238.54 B/row, not 485); `xlsx_max_cells=8_000_000` (unchanged);
      `xlsx_max_output_bytes=83_886_080` (80 MiB, was 72 MiB). Comment each field with its design
      revision-2 derivation and instrument — do not copy this list into the code comment blind;
      cite design revision 2's own arithmetic. Comment the overall ceiling as a `max()` over two
      branches: `max(6.745*S + F, 2.667*S + F + 485*R + 2*O + 131_072)` (branch 1:
      shared-strings-dominant; branch 2: iteration-dominant).

## Phase 2: Core parser behavior — C1 rendering, D-P1/D-P5/D-P6/D-P7

- [x] 2.1 RED: `tests/unit/test_xlsx_parser.py` — C1 rendering with terminal punctuation and a
      chunk-boundary snap at a row edge; `bool` checked before any numeric branch; D-P5 sheet-name
      prefix on every line, workbook order, one shared budget across sheets; D-P6 empty-cell skip
      (all-`None` row emits no line); D-P7 date/datetime/time rendering incl. midnight ->
      `date().isoformat()`, render order `None` -> `bool` -> `datetime` -> `date` -> `time` ->
      `str(value)`; D-P1 header heuristic (row 1 header iff >=1 non-empty value, all non-empty
      values are `str`, all distinct) **and its no-header fallback to Excel column letters**
      (`A:`, `B:`, ...) — **tagged not-user-confirmed, per spec's working-assumption scenario**;
      malformed bytes -> `ParseError`.
- [x] 2.2 GREEN: create `infrastructure/parsers/xlsx_parser.py` — `XLSXParser.parse()`: zip bound
      (unmodified `archive_bounds.assert_decompression_within_bounds`, outside `try/except`) ->
      shared-strings bound -> `load_workbook(BytesIO(raw), read_only=True, data_only=True)` -> per-sheet
      `iter_rows(values_only=True)` projection with D-P1/D-P5/D-P6/D-P7 rendering. `openpyxl`
      exceptions (`BadZipFile`, `InvalidFileException`, `KeyError`) wrapped to `ParseError`; the two
      bound calls stay OUTSIDE the `try`.

## Phase 3: Formula handling (D-P2) — sequential retry, never coexisting loads

- [x] 3.1 RED: a workbook whose formula cells all have cached values renders those values, ordinary
      path, no retry (user-confirmed); a workbook whose `data_only=True` projection yields ZERO
      lines is retried ONCE at document level with `data_only=False`, rendering formula source text
      (user-confirmed); a MIXED workbook (real content + some uncached formulas) does NOT retry —
      the uncached formula cells are silently absent from output, an accepted disclosed limitation,
      not a defect (user-confirmed, including this gap).
- [x] 3.2 GREEN: implement the retry in `xlsx_parser.py` — close and `del` the first workbook before
      the second `load_workbook` call so the two peaks are sequential, never additive (D-P2).

## Phase 4: Bound wiring — per-cap tests, D8 charge sites

- [x] 4.1 RED: per-cap tests at shrunk caps (`monkeypatch.setenv`) for all 5 object/container caps
      (excluding the unmodified zip-reuse cap) — each fires with an error message naming its OWN
      setting, aborts within one unit of crossing.
- [x] 4.2 GREEN: wire `assert_shared_strings_within_bounds` before `load_workbook`; `charge_row()`
      on each yielded row before rendering; `charge_cells(len(row))` immediately after the row
      tuple, before any value renders (D3's column-axis + gap-vector bound); `charge_output(line)`
      after the line renders, before it is appended — never the joined whole (D5's Term-3 basis).

## Phase 5: Attack corpus scenarios — measured shapes

- [x] 5.1 RED: 4.7M-unique-string table (rejected via `xlsx_max_shared_strings_bytes`); declared
      16,384-wide column padding on a 3-real-row/6-real-cell sheet (bounded via `charge_cells`);
      the 1,048,576-row gap from 496 bytes (bounded via `charge_row`, independent of C1's cheap
      rendering of it); wide-repeat 16,384 x 1,000 profile (rejected via
      `xlsx_max_decompressed_bytes`); shared-strings part at a NON-conventional path (D7 —
      confirms end-to-end via `parse()`, building on 1.3); a formula-only, uncalculated workbook
      (D-P2's retry path, end-to-end).
- [x] 5.2 GREEN: confirm all corpus scenarios pass; if any fails, close only the gap the failing
      scenario names — do not widen unrelated caps.

## Phase 6: No-declared-dimension guard (D3)

- [x] 6.1 RED+GREEN: spy/patch `ws.max_row`, `ws.max_column`, `ws.calculate_dimension()` on
      `ReadOnlyWorksheet` to raise if called; assert the full `xlsx_parser.py` suite stays green.
      `ws.dimensions` is deliberately NOT spied — it does not exist on `ReadOnlyWorksheet`
      (`hasattr` is `False`); spying it would silently pass without proving anything.

## Phase 7: Memory ceiling + false positives

- [x] 7.1 Create `tests/unit/test_xlsx_memory_ceiling.py` — `tracemalloc`, shipped defaults, every
      corpus shape (Phase 5) sized at/under its accepted cap; assert `get_traced_memory()[1] <=
      314_572_800` (D5's 300 MiB ceiling); NO timing assertion.
- [x] 7.2 **NEW — branch-1 binding corpus entry, required.** The ceiling is now `max(6.745*S + F,
      2.667*S + F + 485*R + 2*O + 131_072)` over two branches; branch 2 (iteration-dominant)
      out-weighs branch 1 (shared-strings-dominant) by 6.60x at the shipped caps, so a
      memory-ceiling test that only exercises ordinary/dense workbooks passes VACUOUSLY — it
      never touches branch 1's coefficient. Add a corpus entry to `test_xlsx_memory_ceiling.py`
      for the large-shared-strings/few-rows shape (design cites M1's 4.7M-string/2-row case) that
      makes branch 1 the binding term, and assert it stays under 314,572,800 B. State in the
      test's docstring WHY this entry exists, so it is not later pruned as "redundant" with 7.1's
      ordinary-workbook shapes.
- [x] 7.3 RED/GREEN: the M5-shaped realistic 200,000-row x 12-column workbook is ACCEPTED at
      shipped defaults and returns full expected text (xlsx-legitimate-large-workbook-not-rejected).
- [x] 7.4 Reuse the existing `memory` pytest marker (registered for the JSON ceiling tests) for
      `test_xlsx_memory_ceiling.py`; no new marker registration needed if already present.

## Phase 8: Registration — atomic commit (CRITICAL-2 / RELI-001-lineage)

- [x] 8.1 RED: `tests/unit/test_text_parsers.py` — add
      `test_parser_factory_returns_xlsx_parser_for_spreadsheetml_sheet` asserting
      `isinstance(ParserFactory().get_parser("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), XLSXParser)`
      — not merely truthy — AND `test_list_supported_types_includes_xlsx_mime` asserting membership
      in `list_supported_types()`. Mirrors `test_text_parsers.py:235-261` exactly.
- [x] 8.2 GREEN (**SAME commit as 8.1 — no partial land**): add
      `_REGISTRY["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"] = XLSXParser()`
      + import to `parser_factory.py`; add `_FORMAT_META` entry
      `("Excel Spreadsheet (XLSX)", (".xlsx",))` AND `_FORMAT_MAX_BYTES` entry ->
      `"xlsx_max_upload_bytes"` to `schemas/formats.py` — same commit as the registry entry (drift
      gate, task-must-exist item 5).
- [x] 8.3 Confirm `test_formats_contract.py` drift gate passes with the new pair.

## Phase 9: Dependency + import-linter

- [x] 9.1 Add `openpyxl` to `apps/backend/pyproject.toml`'s `[project.dependencies]` as a MAIN
      dependency (NOT `dev`); add `"openpyxl"` to the `[tool.importlinter]` `forbidden_modules` list
      for the "Domain/application/ports/rag are pure" contract, alongside `pypdf`/`docx`/
      `charset_normalizer`/`tokenizers`/`google`. Regenerate `apps/backend/uv.lock` via `uv lock`.
      **Note**: `lxml` MUST NOT enter this file without re-measuring every cap in task 1.5 — the
      DISJOINT additivity verdict and all six values were measured against stdlib `ElementTree`;
      openpyxl silently switches its XML backend to `lxml` when it is installed, and every cap
      above inherits that condition.
- [x] 9.2 Verify `lint-imports`: `xlsx_bounds` imports only `parsers.base`; `xlsx_parser` imports
      `api.settings` + `openpyxl`, confined to `infrastructure/parsers/`; no new layer edges kept
      broken.
- [x] 9.3 **NEW — CI guard on the XML backend, required.** Add a test (e.g.
      `test_xlsx_bounds.py::test_xml_backend_is_elementtree_not_lxml`) asserting
      `openpyxl.xml.functions.iterparse.__module__` names stdlib `ElementTree`, not `lxml.etree`
      (design's named mechanism). This is a pinned-state guard, not new production behavior: its
      purpose is that a future dependency change (task 9.1's `lxml` note) trips this test loudly
      instead of silently inheriting caps derived under different measured conditions.

## Phase 10: Mutation + quality gates

- [x] 10.1 Manual mutation checklist: disable each of the 5 wired bound checks one at a time
      (shared-strings, rows, cells, output-bytes, plus the reused zip-container call); confirm
      >=1 test fails for each; record in PR description; restore byte-identical after each mutation.
- [x] 10.2 Run `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`.
- [x] 10.3 Full suite once: `cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest` — compare
      against the pre-change baseline; zero regressions.

## Phase 11: Documentation

- [x] 11.1 Update `docs/architecture/estado-actual.md:12` roadmap line (non-blocking).

## Deferred — NOT blocking this apply

- D6's additivity experiment (OQ-2): **RESOLVED — DISJOINT**, confirmed by measurement. Task 1.5
  already carries the re-derived post-D6 values (design revision 2); no further action needed here.
- OQ-1 (Linux `VmHWM` vs. pod limit), OQ-3 (multi-sheet per-sheet overhead), OQ-5 (non-ASCII shared
  strings) — recorded in design, no action required before apply. OQ-4 (`lxml` coupling) is now
  PARTIALLY addressed by task 9.3's guard test; full re-measurement remains deferred until `lxml`
  is actually proposed as a dependency (task 9.1's note).
