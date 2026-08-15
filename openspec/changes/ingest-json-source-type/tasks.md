# Tasks: Ingest `application/json`

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~305 production / ~555 test (excluded from budget) |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | Single PR |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

Note: production lines are under budget, but this change is security/DoS-bounding
work — expect a 4R review post-apply regardless of size (auth/data-loss-class
resource-exhaustion surface), per repo review-lens rules.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| 1 | `json_bounds.py` + settings + `JSONParser` behavior/bound wiring + corpus | PR 1 | `uv run pytest tests/unit/test_json_bounds.py tests/unit/test_json_parser.py -q` | N/A — pure unit tests, no external service | Delete `json_bounds.py`/`json_parser.py`, revert settings.py additions |
| 2 | Ceiling tests, registration, gates | PR 1 | `uv run pytest tests/unit/test_json_memory_ceiling.py tests/unit/test_json_time_ceiling.py -q` | `KB_REQUIRE_INTEGRATION=1 uv run pytest` (full suite, once) | Revert `_REGISTRY`/`_FORMAT_META` entries + restore tripwire test |

## Phase 1: Foundation — bounds helper + settings

- [x] 1.1 RED: `tests/unit/test_json_bounds.py` — `assert_input_within_bounds` raises `ParseError` over `max_input_bytes`, passes at/under; `FlattenBudget.charge_prefix/charge_leaf/charge_output` each raise `ParseError` independently past their own cap.
- [x] 1.2 GREEN: create `infrastructure/parsers/json_bounds.py` — `assert_input_within_bounds(raw, *, max_input_bytes)` + `FlattenBudget` (`charge_prefix`, `charge_leaf`, `charge_output`), mirrors `archive_bounds.py`, no `Settings` import.
- [x] 1.3 Add 5 settings to `api/settings.py`: `json_max_input_bytes=8_388_608`, `json_max_depth=100`, `json_max_leaves=500_000`, `json_max_output_bytes=16_777_216`, `json_max_prefix_bytes=33_554_432`, with D4/D5 reachability + 300 MiB ceiling arithmetic in comments.

## Phase 2: Core parser behavior (carried over from reference)

- [x] 2.1 RED: `tests/unit/test_json_parser.py` — key-path rendering, dot-indexed arrays, no-escaping collision, root `null`/`{}`/`[]`→`""`, internal `null` leaf emits, `bool` checked before `int`, depth-100 hard reject, `UnicodeDecodeError`→`ParseError`, `ValueError` (`b"9"*5000`)→`ParseError`.
- [x] 2.2 GREEN: create `infrastructure/parsers/json_parser.py` — `JSONParser.parse()` with pre-parse cap call, `json.loads` wrapped (`JSONDecodeError`/`UnicodeDecodeError`/`RecursionError`/`ValueError`→`ParseError`), root handling, `_flatten` threading `prefix_bytes: int`.

## Phase 3: Bound wiring — per-cap tests

- [x] 3.1 RED: per-cap tests at shrunk caps (`monkeypatch.setenv`) — each of the 4 caps fires with an error message naming its own setting; aborts within one unit of crossing.
- [x] 3.2 GREEN: wire `assert_input_within_bounds` + `FlattenBudget` into `parse()`/`_flatten` per D1–D3 — `charge_prefix` BEFORE building `child_prefix`, `charge_leaf` BEFORE render, `charge_output` AFTER render.

## Phase 4: Attack corpus (7 shapes)

- [x] 4.1 RED: shapes 1–5 rejected near `json_max_input_bytes` — `[[0],[0],...]`, `[{"a":1},...]`, `["ab","ab",...]`, `[0,0,0,...]`, large keys × depth-100 single leaf.
- [x] 4.2 RED: shape 6 — one giant cheap string ACCEPTED at shipped defaults (false-positive guard).
- [x] 4.3 RED: shape 7 — `{"<4 MiB key>": {"0":{}, "1":{}, ...}}` built efficiently (no naive dict/`json.dumps` construction), sized strictly UNDER 8 MiB, rejected specifically via `json_max_prefix_bytes` (0 leaves/0 output bytes make the other two caps blind by construction). Uses 20 siblings, not ~296k — measured: the cumulative per-edge charge crosses the cap after ~7 siblings at a 4 MiB key, so a minimal fixture already proves the fix; the ~296k-scale fixture is reserved for the time-ceiling regression pin (5.2).
- [x] 4.4 GREEN: confirm all 7 pass; if any fails, close only the gap the failing scenario names. Result: 28/28 passed in `tests/unit/test_json_parser.py` (0.40s total — no fixture near the feared 88s/600s costs; see 4.3 note).

## Phase 5: Ceiling tests — isolated modules, never mixed

- [x] 5.1 Create `tests/unit/test_json_memory_ceiling.py` — `tracemalloc.start()` → `parse()`/`pytest.raises(ParseError)` at shipped defaults over corpus shapes sized at/under `json_max_input_bytes`; assert `get_traced_memory()[1] <= 314_572_800`; NO timing assertion. Result: 7/7 passed; measured peaks 60.8-221.1 MiB (all under the 300 MiB ceiling, none near-zero — real signal). Runtime ~58-61s (tracemalloc overhead tracking millions of small objects for 4 of the 7 shapes) — heavy by design, isolated behind the `memory` marker.
- [x] 5.2 Create `tests/unit/test_json_time_ceiling.py` — `perf_counter` only, NO `tracemalloc`, generous wall-clock bound on shape 7's efficiently-built fixture (pins the CPU-DoS finding). Fixture built at design scale (~296,000 siblings, 4 MiB key, strictly under `json_max_input_bytes`). Measured actual runtime: **0.30s** (bound set at 10s) — the fix aborts within ~7 edges regardless of fanout size, so this is NOT the ~88s the design's exploration measured against the retired, uncapped reference; that number describes the UNFIXED implementation, not this one. Documented explicitly in the test module so this isn't misread as a slow test.
- [x] 5.3 Register a `memory` pytest marker in `apps/backend/pyproject.toml` for these two modules.

## Phase 6: Registration — atomic commit

- [x] 6.1 Add `"application/json": JSONParser()` to `parser_factory.py`'s `_REGISTRY` AND `"application/json": ("JSON Document", (".json",))` to `schemas/formats.py`'s `_FORMAT_META` — same commit.
- [x] 6.2 Delete `test_application_json_is_not_registered` (`tests/unit/test_text_parsers.py:227`) in that SAME commit — not before, not after.
- [x] 6.3 Confirm `test_formats_contract.py` drift gate passes with the new pair. Result: `test_formats_contract.py` + `test_text_parsers.py` — 25/25 passed.

## Phase 7: Mutation + quality gates

- [x] 7.1 Manual mutation checklist: disable each of the 4 bound checks one at a time; confirm ≥1 test fails for each; record in PR description. Result: input-cap disabled → 6 tests fail; leaf-cap disabled → 1 fails; output-cap disabled → 1 fails; prefix-cap disabled → 2 fail. File restored byte-identical after each mutation (diffed against a pre-mutation backup).
- [x] 7.2 Run `ruff check`, `ruff format --check`, `mypy src`, `lint-imports` (expect 3 kept / 0 broken: `json_bounds`→`parsers.base` only, `json_parser`→`api.settings`). Result: all 4 gates pass — `ruff check`: All checks passed; `ruff format --check`: clean after one reformat pass (2 test files); `mypy src`: no issues in 127 source files; `lint-imports`: 3 kept / 0 broken.
- [x] 7.3 Full suite once: `cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest` — no regression vs 1238 passed / 1 skipped baseline plus new tests. **Result: 1285 passed, 1 skipped, 57 warnings in 657.49s (0:10:57).** Delta vs baseline: +47 (48 new: 12 in `test_json_bounds.py` + 28 in `test_json_parser.py` + 7 in `test_json_memory_ceiling.py` + 1 in `test_json_time_ceiling.py`, minus 1 deleted tripwire). Zero failures, zero errors, same 1 skip as baseline. `json_bounds.py` 100% line/branch coverage; `json_parser.py` 99% (one uncovered line: the defensive `RecursionError` catch, not exercised by any test — `json.loads` itself never raised it in the corpus, since the explicit depth guard fires first for every deep-nesting case tested).

## Phase 8: Bounded 4R review correction (Units 1-6, 2026-08-15)

The single correction transaction the review contract allows. All units closed.

- [x] 8.1 Unit 1 (RISK-001, CRITICAL): `json_max_input_bytes` 8_388_608 → 6_291_456 (6 MiB); comment rewritten as a STRUCTURAL derivation (2 raw bytes/container vs. a real CPython list object) instead of a measured-only claim; nested-list shape added to `test_json_parser.py`'s corpus (oversized, pre-parse-rejected) and `test_json_memory_ceiling.py`'s corpus (at-cap, peak stays under the 300 MiB ceiling — measured 282.8 MiB at 6 MiB vs. 377.2 MiB/RED at the old 8 MiB). Verified RED (peak 377,162,568 > ceiling at the old cap) → GREEN (peak stays under, all 8 shapes pass) before/after the settings.py edit.
- [x] 8.2 Unit 2 (RESIL-001, CRITICAL): `SupportedFormat.max_bytes` per format (`resolve_max_bytes` = `min(global, format-specific)`) in `api/schemas/formats.py`; upload router rejects with 413 at the format-specific cap BEFORE any DB/S3 write (`api/routers/sources.py`); frontend's 413 copy quotes the SELECTED format's own cap (`CreateSourceForm.tsx`'s `resolveMaxBytesForFormat`), not always the global one. RED→GREEN on both backend (`test_upload_source_endpoint.py`) and frontend (`CreateSourceForm.test.tsx`, `test_formats_endpoint.py`).
- [x] 8.3 Unit 3 (RELI-001, CRITICAL): added `test_parser_factory_returns_json_parser_for_application_json` + `test_list_supported_types_includes_application_json` to `test_text_parsers.py`, replacing the deleted `test_application_json_is_not_registered` tripwire. Verified by mutation: pointing `_REGISTRY["application/json"]` at `_TXT_PARSER` fails the new test; reverted byte-identical.
- [x] 8.4 Unit 4 (RELI-002, CRITICAL): added `test_output_at_defaults_is_rejected_specifically_by_the_output_cap` — a 4 MiB-key/5-leaf/depth-2 payload that crosses `json_max_output_bytes` (16,777,216) specifically, at SHIPPED defaults (the cap was previously tested ONLY via `JSON_MAX_OUTPUT_BYTES=5`). Verified by mutation: disabling the output-cap check makes this test fail with "DID NOT RAISE" (no other cap catches this shape); reverted byte-identical.
- [x] 8.5 Unit 5 (WARNINGs): non-vacuity floor + settings-derived cap in `test_json_memory_ceiling.py` (RELI-003); `application/json` added to `test_formats_endpoint.py`'s real-registry-type set (RELI-004); lone-surrogate `UnicodeEncodeError` wrapped to `ParseError` in `json_parser.py` (RISK-002, RED→GREEN, 3 new tests); `raw.decode("utf-8")` before `json.loads` closes the UTF-16/32-BOM auto-detection gap (RISK-003, RED→GREEN, 1 new test); `SourceList.tsx`'s `no_text_extracted` copy made format-agnostic (RESIL-002).
- [x] 8.6 Unit 6 (documentation-only, no behavior change): unified the three triplicated corpus constructors into `tests/support/json_attack_corpus.py`; fixed the `tracemalloc` import claims in both ceiling test modules' docstrings; fixed design.md's D7 blockquote (broken sentence split + contradictory duplicate line + ambiguous "148.328x"), "Three"/"four" bounds contradiction, and the 104.4/111.0 MiB arithmetic; added a D5 correction note (per-shape maximum, not a summed total); fixed spec.md's prefix-budget requirement (independent counter, not "the same" budget as leaves) and its memory-ceiling scenario (tracemalloc in-process, not subprocess/peak-RSS); fixed proposal.md's stale "Not started"/"to be filled in"/"N/A until implemented" placeholders; fixed pyproject.toml's "MUST NEVER share a process" claim to describe the invariant actually enforced (sequential non-overlap via an autouse assertion, not process isolation); fixed `json_parser.py`'s bool/int docstring claim and its `Raises:` block (added `json_max_prefix_bytes`).
- [x] 8.7 Gates: `ruff check` clean; `ruff format --check` clean (1 file reformatted after the router edit); `mypy src` clean (1 `no-any-return` fixed in `resolve_max_bytes`); `lint-imports` 3 kept / 0 broken. Full suite run once (`KB_REQUIRE_INTEGRATION=1 uv run pytest`) — see apply-progress for the exact count.
