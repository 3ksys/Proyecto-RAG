```yaml
schema: gentle-ai.verify-result/v1
evidence_revision: local-uncommitted-tree-2026-08-18
verdict: pass-with-warnings
blockers: 0
critical_findings: 0
requirements: 2/2
scenarios: 15/15
test_command: "cd apps/backend && uv run pytest tests/unit/test_text_parsers.py tests/unit/rag/test_tabular_formats.py tests/unit/test_formats_contract.py -q --no-cov"
test_exit_code: 0
test_output_hash: sha256:c2ec6c4c048192d11902ad53dc50482b7bd7256cf5ee81555850a366d86a53a8
build_command: "cd apps/backend && uv run mypy src"
build_exit_code: 0
build_output_hash: sha256:008e6b95dd2698bdcdbded0077ed004b8f01bfceaaf9b94e65afe09424ed485e
```

## Verification Report

**Change**: `ingest-csv-source-type`
**Version**: N/A (delta spec, ADDED only)
**Mode**: Standard TDD (deliberate deviation from `strict_tdd: true`, per user's
speed-posture directive - accepted, not flagged), EXCEPT task 2.7's real
RED-to-GREEN cycle, which I personally re-ran and confirmed this phase.

**Working directory confirmed**: repo root
`c:\Users\HP\Documents\Trabajos\Mobeats\IA knowledgebase\workspace-ai-knowledgebase\ai-knowledgebase`.
No spurious `apps/backend/openspec/` tree exists; `git status --short` shows only
the expected 6 modified files, 2 new parser files, and the real
`openspec/changes/ingest-csv-source-type/` tree, all uncommitted on `dev`.

### Completeness
| Metric | Value |
|--------|-------|
| Tasks total | 23 |
| Tasks complete | 22 |
| Tasks incomplete | 1 (4.2 - full local `KB_REQUIRE_INTEGRATION=1` suite, explicitly deferred to CI per the orchestrators own speed-posture override recorded in `tasks.md`; not a gap, an accepted deferral) |

### Build & Tests Execution - full suite deferred to CI per speed-posture directive

**Static gates** (all re-run personally this phase, not trusted from apply's report):

| Gate | Command | Result |
|---|---|---|
| ruff check | `uv run ruff check .` | PASS - "All checks passed!" exit 0 |
| ruff format --check | `uv run ruff format --check .` | PASS - "291 files already formatted" exit 0 |
| mypy | `uv run mypy src` | PASS - "Success: no issues found in 138 source files" exit 0 |
| lint-imports | `uv run lint-imports` | PASS - "Contracts: 3 kept, 0 broken." exit 0 |

**Focused tests**:
```
uv run pytest tests/unit/test_text_parsers.py tests/unit/rag/test_tabular_formats.py tests/unit/test_formats_contract.py -q --no-cov
-> 66 passed in 0.94s (exit 0)
```
- `test_text_parsers.py` alone: 59/59 (no regression to PDF/DOCX/TXT/JSON/XLSX tests).
- CSV-scoped subset (`-k csv`): 32/32.
All three numbers (66, 59, 32) match apply-progress's self-reported counts exactly.

**Full suite**: NOT run, by explicit instruction (speed posture). GitLab CI's
`test:backend` (pre-warmed services), `test:backend:memory`, and `test:frontend`
remain the authoritative full-suite gate before merge. This is a deliberate,
instructed evidence deferral, not an omission.

**Coverage**: not measured this phase (out of scope for the focused-test posture).

### Load-bearing spot-check - personally re-executed, not trusted from the report

**Claim under test**: output cap must be charged per rendered FRAGMENT, not per
LINE, because C1's header-repetition makes per-line charging let peak overshoot
the cap by one full (potentially multi-MiB) line.

**What I did**: backed up `csv_parser.py`, patched `_render_line` to accumulate
all fragments and call `budget.charge_output()` exactly once with the whole
joined line (i.e., reverted the load-bearing fix to the naive per-line shape),
re-ran `test_csv_output_cap_charges_per_fragment_not_per_line` in isolation.

**Observed RED**: `AssertionError: the largest single charge_output() call was
612 bytes ... assert 612 < 100` - the discriminator failed exactly as apply's
apply-progress log claims (612 bytes vs a 100-byte threshold), for the identical
reason: with header detection failing on this fixture's shape (the data row's
values are non-numeric text, so no type-mismatch column exists - row 1 is
rendered as DATA under column-letter labels), the whole 50-column data row
(`"A: col_0 | B: col_1 | ... | AX: col_49."`) gets charged in one call once
per-line charging is restored, which is 612 bytes, far over the 100-byte
discriminator.

**Restored** the original file from a backup taken before the patch; `diff -q`
confirmed byte-identical restoration; re-ran the same test in isolation: 1
passed. Then re-ran the full combined 66-test focused suite again: 66 passed,
confirming the restoration did not disturb anything else.

**Conclusion**: the per-fragment charge is genuinely load-bearing and the test
genuinely discriminates it - this is not a tautological or vacuous assertion.

### Spec Compliance Matrix (15/15 scenarios, all COMPLIANT except one PARTIAL)

#### Requirement: csv-parser (12 scenarios)

| # | Scenario | Test | Result |
|---|---|---|---|
| 1 | CSV projects to C1 rows with terminal punctuation | `test_csv_c1_line_format_exact_with_terminal_period` + `test_csv_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_row_edges` | COMPLIANT |
| 2 | Header detected by type inference over following rows | `test_csv_header_detected_via_type_inference_over_following_rows` | COMPLIANT |
| 3 | All-text CSV falls back to column-letter labels | `test_csv_all_text_no_mismatch_column_falls_back_to_column_letters` | COMPLIANT |
| 4 | Non-comma delimiter detected via Sniffer | `test_csv_semicolon_delimiter_is_detected_via_sniffer` | COMPLIANT |
| 5 | Sniffer failure falls back to comma and logs it | `test_csv_sniff_failure_falls_back_to_comma_and_logs` (`caplog`, no `otel_enabled` override - code path is unconditional) | COMPLIANT |
| 6 | Single-column result triggers a hard failure | `test_csv_mis_delimited_single_column_with_consistent_alternate_raises` (positive) + `test_csv_genuine_single_column_prose_still_ingests` (negative contrast) | COMPLIANT |
| 7 | Quoted field with embedded newline+delimiter = one logical row | `test_csv_quoted_field_spanning_two_lines_is_one_logical_row` | COMPLIANT |
| 8 | UTF-8 BOM stripped from first header label | `test_csv_bom_is_stripped_from_first_header_label` | COMPLIANT |
| 9 | Malformed input raises ParseError | `test_csv_unterminated_quote_consumes_rest_of_file_and_raises_parse_error` | COMPLIANT |
| 10 | ParserFactory resolves text/csv to genuine CSVParser (RELI-001) | `test_parser_factory_returns_csv_parser_for_text_csv` - asserts `isinstance(parser, CSVParser)`, not truthiness | COMPLIANT |
| 11 | list_supported_types() includes text/csv | `test_list_supported_types_includes_csv` | COMPLIANT |
| 12 | Registering CSV classifies it as tabular and declines aggregate queries | Classification half: `test_tabular_formats.py::test_every_registered_content_type_is_tabular_or_explicitly_excluded` (imports the REAL `_REGISTRY`, fails closed). Decline half: NOT exercised by a CSV-specific fixture - `test_aggregate_guard_node.py` hardcodes `_XLSX_MIME` and is never parametrized over CSV | PARTIAL |

#### Requirement: csv-projection-bounds (3 scenarios)

| # | Scenario | Test | Result |
|---|---|---|---|
| 13 | Header-and-row-count amplification rejected before full output materialized | `test_csv_output_cap_charges_per_fragment_not_per_line` (personally re-spot-checked, see above) + `test_csv_max_output_bytes_cap_raises_naming_only_its_own_setting` | COMPLIANT |
| 14 | Each cap independently rejects naming only its own setting | `test_csv_max_upload_bytes_cap_raises_naming_only_its_own_setting`, `test_csv_max_rows_cap_raises_naming_only_its_own_setting`, `test_csv_max_columns_cap_raises_naming_only_its_own_setting`, `test_csv_max_output_bytes_cap_raises_naming_only_its_own_setting`, `test_csv_max_field_chars_cap_raises_naming_only_its_own_setting` | COMPLIANT |
| 15 | Legitimate mid-size CSV within every cap is not rejected | `test_csv_legitimate_mid_size_file_within_every_cap_parses_successfully` | COMPLIANT |

**Compliance summary**: 14/15 scenarios fully COMPLIANT, 1/15 PARTIAL (scenario 12's
decline-behavior half). Not CRITICAL: the guard's decline logic is a generic
`any(ct in TABULAR_CONTENT_TYPES for ct in content_types.values())` membership
check (`aggregate_guard.py:91`), already proven correct against another tabular
format (XLSX) in `test_aggregate_guard_node.py`, and CSV's membership in that
same set is independently, directly, and drift-gate-tested. The decline
behavior for CSV specifically follows by construction from these two already-
passing facts, but no single test exercises a CSV MIME through the guard node
itself.

### The six explicitly protected items - verified with particular care

| # | Item | Verification | Result |
|---|---|---|---|
| 1 | RELI-001 registry pin - `isinstance`, not truthy | Read `test_parser_factory_returns_csv_parser_for_text_csv:413`: `assert isinstance(parser, CSVParser)`. Ran it: passes. `test_list_supported_types_includes_csv:424` confirmed too. | Confirmed |
| 2 | `TABULAR_CONTENT_TYPES` classification + fail-closed test | `test_tabular_formats.py` imports the REAL `_REGISTRY` (not a fake), asserts every registry key is in `TABULAR_CONTENT_TYPES` or an explicit non-tabular exclusion set - a new unclassified entry fails this test. `text/csv` is present in `TABULAR_CONTENT_TYPES` (`tabular_formats.py:26`). Ran the 3 tests in this file: all pass. | Confirmed |
| 3 | `_FORMAT_META` entry + drift gate | `formats.py:59`: `"text/csv": ("CSV Document", (".csv",))`. `test_formats_contract.py` derives its check set from the REAL `_REGISTRY` dynamically (no hardcoded CSV string needed) - ran it, passes; confirmed by code reading that it would fail if the entry were absent, wrong-shaped, or empty. | Confirmed |
| 4 | `csv.field_size_limit` set ONCE at module import | `csv_parser.py:109-110`: module-level `_MAX_FIELD_CHARS = get_settings().csv_max_field_chars; csv.field_size_limit(_MAX_FIELD_CHARS)` - executes exactly once at import. `_project()` (`csv_parser.py:332-333`) only performs an idempotent re-assert, never an unconditional per-call write. Code comments explicitly ban per-tenant/per-request/per-call writes, citing the process-global race. | Confirmed |
| 5 | Output charged PER RENDERED FRAGMENT before allocation | Personally reproduced the RED-to-GREEN cycle this phase (see spot-check section above) - 612-byte failure under a per-line patch, restored, GREEN again, no side effects on the other 65 focused tests. Quadratic amplification (750x on ~6 MiB to 4.39 GiB) is documented in `design.md` as orchestrator-verified, not re-verified by me this phase (no measurement tooling in this phase's scope). | Confirmed |
| 6 | Delimiter fallback logs, not gated by `otel_enabled` | `settings.py:186`: `otel_enabled: bool = False` (the actual default). `csv_parser.py:352-360`: `_logger.warning(...)` is unconditional inside the `except csv.Error` branch; only the OTel span attribute is behind `if span.is_recording()`. `test_csv_sniff_failure_falls_back_to_comma_and_logs` uses `caplog` and never sets `otel_enabled`, relying on the real default. Ran it: passes. | Confirmed |

### Also-checked items

| Item | Verification | Result |
|---|---|---|
| Five caps match `design.md` exactly | Grepped `settings.py:513-550` AT THE TIME OF THIS VERIFY PASS: `csv_max_upload_bytes=6_291_456`, `csv_max_columns=16_384`, `csv_max_rows=1_048_576`, `csv_max_field_chars=131_072`, `csv_max_output_bytes=37_748_736` - all five values matched design.md's cap table exactly at that time, each with its derivation comment and `NOT MEASURED - conservative` label plus revisit condition. **SUPERSEDED post-verify**: the review-risk lens's remediation cycle (RISK-001/RISK-002, corroborated by execution) corrected `csv_max_output_bytes` to `75_497_472` (72 MiB) and re-derived the ceiling to a two-branch `max()` of 166.0 MiB / 253.1 MiB (15.6% margin) — see `design.md`'s Declared ceiling section and `apply-progress.md` for the current, authoritative figures. Do not cite `37_748_736` as the shipped value. | Confirmed (at the time; value since corrected — see note) |
| Multi-line quoted field = one logical row | `test_csv_quoted_field_spanning_two_lines_is_one_logical_row` asserts `text.count("Producto:") == 1` and the exact merged-line output. | Confirmed |
| Reconciliation 1 - "field bytes" -> `csv_max_field_chars` | `settings.py:524-530` carries the comment explaining CPython's char-based limit. Not a mismatch. | Not flagged (per instruction) |
| Reconciliation 2 - "per line" -> per fragment (strengthening) | `csv_bounds.py` docstring + `csv_parser.py` D6 docstring both state this explicitly; spot-check above proves it is strictly stronger, not a divergence. | Not flagged (per instruction) |
| Reconciliation 3 - "several columns" -> >=1 mismatch column | `_detect_header` (`csv_parser.py:171-218`) implements exactly the >=1-mismatch-column rule; `design.md` D5 explains the `producto, categoria, precio` false-reject risk of requiring two. Not a mismatch. | Not flagged (per instruction) |
| Deviation - `_FORMAT_META` says "CSV Document" not "CSV" | Confirmed at `formats.py:59`. Matches sibling convention exactly (`"PDF Document"`, `"Excel Spreadsheet (XLSX)"` per the same file). `test_formats_contract.py` only asserts label truthiness, never the literal string. | Reasonable, not a defect |
| Deviation - corrected stale claim in `docs/architecture/estado-actual.md` | Read line 12: XLSX marked merged to `dev`, CSV marked complete-but-uncommitted - matches actual repo state (`git log` shows XLSX merged at `747bdf3`; CSV tree is genuinely uncommitted per `git status`). A second, unrelated stale mention (line 639, about a different older change) was correctly left untouched as out of scope. | Reasonable, not a defect |
| Production line count | `git diff --numstat` (modified files) + `wc -l` (new files): 13+54+12+5+399+99 = 582 authored production lines. Apply reported 584 - a 2-line discrepancy, immaterial to any conclusion (both numbers are well over the 400-line budget, consistent with the recorded `size:exception` + one-lens review-tier exception). Test-only: 489 lines (`test_text_parsers.py`), matches exactly. | Minor (2-line) numeric discrepancy, non-blocking |

### Design Coherence
| Decision | Followed? | Notes |
|----------|-----------|-------|
| D1 - distinct `RowProjectionBudget` class, no `Settings` import in bounds module | Yes | `csv_bounds.py` confirmed format-agnostic, numbers passed via constructor |
| D2 - per-row width cap, no cumulative cell counter | Yes | `charge_width` charges `len(row)` per call, no running total |
| D3 - Sniffer with closed delimiter set + mandatory log | Yes | `delimiters=",;\t|"` passed explicitly; log unconditional, span additive-only |
| D4 - single-column hard-reject with consistency requirement | Yes | `_assert_not_mis_delimited` implements the exact consistency check described |
| D5 - header type inference, >=1 mismatch column | Yes | `_detect_header` matches design's decision rule exactly |
| D6 - per-fragment output charge | Yes | Personally spot-checked this phase (see above) |
| D7 - `field_size_limit` set once at import | Yes | Confirmed at module scope, idempotent re-assert only |
| D8 - decode-then-stream, `del text` after `StringIO` | Yes | `csv_parser.py:362-363` |
| D9 - exception contract (`ParseError` only, no relabeling own errors) | Yes | `parse()`'s except chain matches exactly |
| D10 - no cell content/header/sample text in log or error messages | Yes | Confirmed by reading the log call and all `ParseError` message templates - none interpolate cell values |

### Issues Found

**CRITICAL**: None

**WARNING**:
1. Spec scenario 12 ("Registering CSV classifies it as tabular and declines
   aggregate queries") is PARTIAL - the classification half is directly and
   robustly tested via a fail-closed drift gate; the decline-behavior half is
   only indirectly covered through a generic, XLSX-hardcoded aggregate-guard
   test plus the guard's format-agnostic set-membership logic. No test
   literally sources a CSV-typed chunk through `aggregate_guard` and observes
   `decision == "decline"`. Low risk (the guard mechanism is generic and
   already proven), but it is the one scenario in this change without a
   test that genuinely, directly exercises the full THEN clause.

**SUGGESTION**:
1. A 2-line discrepancy exists between my personally-recomputed production
   line count (582) and apply-progress's self-reported count (584) -
   immaterial to the size-budget conclusion already recorded, noted purely
   for evidence-trail accuracy.

Not flagged, per explicit instruction (accepted costs, already recorded as
deviations in `tasks.md`'s delivery-decision block): no ceiling test
(`test_csv_memory_ceiling.py`), Standard TDD instead of Strict TDD, task 4.2
(full local suite) deferred to CI.

### Verdict
**PASS WITH WARNINGS** - 0 CRITICAL, 1 WARNING, 1 SUGGESTION. All six explicitly
protected items, the five caps, the three reconciliations, and both flagged
deviations were verified directly against running code and tests this phase.
14/15 spec scenarios are fully COMPLIANT with a genuinely exercising test; 1/15
is PARTIAL for a low-risk, low-severity reason that does not block archival.
Full-suite CI evidence remains the authoritative gate before merge, per the
accepted speed-posture deferral.

## Addendum — rows superseded by two correction rounds (orchestrator, 2026-08-18)

This report was frozen BEFORE the `review-risk` lens and two correction rounds. Its compliance
table is preserved as the as-reviewed record; these rows no longer describe the shipped code:

- **D3 / delimiter detection** — rows certifying "Sniffer with closed delimiter set" and
  `delimiters=",;\t|"` passed explicitly are SUPERSEDED. `csv.Sniffer` was removed entirely as
  a resource-exhaustion vector: measured at 13.7-15.3 s of synchronous worker time from a
  64 KiB crafted upload, with `max_jobs=1` and a documented repo incident that synchronous
  sections defeat `job_timeout`. The shipped mechanism is `_detect_delimiter`, an O(n)
  quote-aware frequency count over a closed candidate set, with no regex and no backtracking.
  No `delimiters=` argument exists in the module.
- **The fallback-warning location** — the warning is no longer inside an `except csv.Error`
  branch; it fires on the `if delimiter is None` branch. It remains unconditional and
  `caplog`-observable, which is the property that mattered.
- **The `csv_max_output_bytes` citation** — superseded twice: the charge now counts retained
  `str` bytes (`len(fragment) * 4`) rather than UTF-8 bytes, and the cap is 75,497,472 B under
  a re-derived two-branch ceiling.

The report's verdict (PASS WITH WARNINGS, 0 CRITICAL) and its independently reproduced
per-fragment RED evidence stand for the tree it reviewed. What followed is recorded in
`ledger`-equivalent form inside `apply-progress.md` and in the Engram review records.
