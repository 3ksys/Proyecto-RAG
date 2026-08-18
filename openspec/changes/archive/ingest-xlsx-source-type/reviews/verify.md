```yaml
schema: gentle-ai.verify-result/v1
evidence_revision: sha256:74b24fa3e3755596d31beefb5ee00eda059a763ad5b5bdfc9ed4f6f3b804eb5d
verdict: pass-with-warnings
blockers: 0
critical_findings: 0
requirements: 7/7
scenarios: 20/22 (2 PARTIAL, see below)
test_command: cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest
test_exit_code: 0
test_output_hash: sha256:74b24fa3e3755596d31beefb5ee00eda059a763ad5b5bdfc9ed4f6f3b804eb5d
build_command: cd apps/backend && uv run mypy src
build_exit_code: 0
build_output_hash: sha256:0a7657a1e6db5dd158e670d1f7fbf1e56b052fdcce17dcb77abf0d10673019cf
```

## Verification Report

**Change**: ingest-xlsx-source-type
**Version**: design.md revision 3 (post-M7, documentation-correction only)
**Mode**: Strict TDD

### Completeness
| Metric | Value |
|--------|-------|
| Tasks total | 28 |
| Tasks complete | 28 |
| Tasks incomplete | 0 |

All 28 tasks in tasks.md are checked [x], and each was spot-checked against the actual
code/tests below, not accepted on the checkbox alone.

### Build & Tests Execution

Static gates, verbatim from apps/backend/Taskfile.yml's lint task:
```text
uv run ruff check .          -> All checks passed!                       exit 0
uv run ruff format --check . -> 279 files already formatted              exit 0
uv run mypy src               -> Success: no issues found in 131 source files  exit 0
uv run lint-imports            -> Contracts: 3 kept, 0 broken             exit 0
```

Focused tests (run by me, not taken from apply's report):
```text
uv run pytest tests/unit/test_xlsx_bounds.py tests/unit/test_xlsx_parser.py \
  tests/unit/test_text_parsers.py tests/unit/test_formats_contract.py -q --no-cov
  -> 75 passed in 10.85s

uv run pytest tests/unit/test_xlsx_memory_ceiling.py -q --no-cov -m memory
  -> 4 passed in 367.94s (0:06:07)

uv run pytest tests/unit/test_xlsx_bounds.py tests/unit/test_xlsx_parser.py \
  --cov-report=term-missing
  -> xlsx_bounds.py  94% (misses 105-106, 144-145, 164)
  -> xlsx_parser.py  98% (misses 229-230)
  -> 46 passed in 21.51s
```
Coverage numbers match apply-progress's claimed 94%/98% exactly, including the missed line
ranges, independently reproduced, not copied from the artifact.

Full suite (KB_REQUIRE_INTEGRATION=1 uv run pytest), run by me from a clean process, apply's
own number was NOT reused:
```text
1388 passed, 1 skipped, 40 warnings in 1791.09s (0:29:51)
exit code 0
```
1388 passed / 1 skipped matches apply's claim exactly. Wall-clock is 43% longer than apply's
1249.42s, attributable to my own concurrent verification pytest invocations (mutation-test
runs, --collect-only) competing for CPU while the background run was in flight, not a
regression signal. The 1 skip is the same pre-existing Docker-optional gate noted by apply.

### Spec Compliance Matrix

specs/text-parsers/spec.md (1 requirement, 10 scenarios, all COMPLIANT):

| Scenario | Test | Result |
|---|---|---|
| C1 rows with terminal punctuation | test_populated_worksheet_renders_c1_lines_with_terminal_punctuation + chunk-boundary test_many_rows_render_without_loss_at_a_governed_read_chunk_boundary | COMPLIANT |
| Boolean renders as boolean, not numeric | test_boolean_cell_renders_as_boolean_not_numeric_coercion + test_render_cell_checks_bool_before_any_other_branch | COMPLIANT |
| Header-row heuristic + fallback (D-P1, not user-confirmed) | test_header_row_detected_when_all_non_empty_values_are_distinct_strings, test_header_fallback_to_column_letters_when_row1_is_data, test_header_fallback_when_row1_values_are_not_distinct | COMPLIANT |
| Cached-formula workbook, no retry (D-P2, user-confirmed) | test_formula_cells_with_cached_values_render_without_retry | COMPLIANT |
| Zero-lines workbook retries whole-document once (D-P2) | test_zero_lines_under_data_only_triggers_whole_document_retry | COMPLIANT |
| Mixed workbook does not retry, uncached cell silently absent (D-P2) | test_mixed_workbook_does_not_retry_and_silently_drops_uncached_formula | COMPLIANT, genuinely mixed fixture (real content row + separate uncached-formula cell), not vacuous |
| All-empty workbook to empty string (D-P4, not user-confirmed) | test_all_empty_workbook_yields_empty_string | COMPLIANT (downstream no_text_extracted wiring is pre-existing, generic, confirmed at ingest_document.py:305-310) |
| Malformed bytes raise ParseError | test_malformed_bytes_raise_parse_error | COMPLIANT |
| ParserFactory resolves genuine XLSXParser (CRITICAL-2) | test_parser_factory_returns_xlsx_parser_for_spreadsheetml_sheet, real isinstance check, not truthy | COMPLIANT |
| list_supported_types() includes XLSX MIME | test_list_supported_types_includes_xlsx_mime | COMPLIANT |

specs/xlsx-ingestion-memory-bound/spec.md (6 requirements, 12 scenarios, 10 COMPLIANT, 2 PARTIAL):

| Scenario | Test | Result |
|---|---|---|
| Oversized zip rejected before load_workbook | test_decompressed_bytes_cap_fires_before_load_workbook | PARTIAL, asserts ParseError fires but has NO spy proving load_workbook was never invoked, though the spec scenario explicitly requires verification via a load_workbook spy that fails the test if called. Code order is correct by inspection (the two bound calls sit before load_workbook, outside try/except, xlsx_parser.py:202-209), but no regression test would catch a future reordering that still raises ParseError while wastefully calling load_workbook first. |
| Workbook within zip bound proceeds | test_within_every_shrunk_cap_still_succeeds (indirect) | COMPLIANT |
| Shared-strings over budget rejected before iter_rows | test_shared_strings_cap_fires_before_row_iteration | PARTIAL, same gap: asserts ParseError with the right message, but no iter_rows spy proving zero rows were ever iterated, though the scenario explicitly names that verification method. |
| Shared-strings at/under budget proceeds | test_shared_strings_at_nonconventional_path_under_cap_does_not_raise | COMPLIANT |
| Declared-huge row range, few real rows, no dimension read | test_no_code_path_reads_declared_dimension_to_choose_a_strategy (access-count spy) | COMPLIANT |
| Declared-huge column range bounded by per-cell charge | test_declared_huge_column_padding_is_bounded_by_the_per_cell_charge + rejected_when_cap_sits_below_padded_width | COMPLIANT |
| Row-index gap bounded by row cap | test_row_index_gap_bounded_by_the_row_cap_at_shipped_defaults | COMPLIANT |
| Exceeding row/cell cap fails cleanly | test_rows_cap_fires_naming_its_own_setting, test_cells_cap_fires_naming_its_own_setting | COMPLIANT, mutation-verified (see below) |
| Many small rows exceed output cap | test_output_bytes_cap_fires_naming_its_own_setting | COMPLIANT |
| Ordinary workbook under output cap succeeds | test_within_every_shrunk_cap_still_succeeds | COMPLIANT |
| Legitimately large workbook accepted | test_m5_shaped_realistic_large_workbook_is_accepted_and_returns_full_text | COMPLIANT |
| Every corpus shape stays under 300 MiB ceiling | test_dense_reference_profile_at_row_cap_stays_under_ceiling, test_large_shared_strings_few_rows_stays_under_ceiling_branch_1_binding, test_m6_at_cap_full_fixture_stays_under_ceiling | COMPLIANT, task 7.2's branch-1 entry independently confirmed genuinely binding (see below) |

Compliance summary: 20/22 scenarios COMPLIANT, 2/22 PARTIAL (both WARNING-level, not blocking).

### Correctness, items verified with particular care

| Item | Verified how | Result |
|---|---|---|
| Cap values match design revision 3 exactly | Read settings.py:375-422, diffed against design.md D4 table | All 6 values match (12,582,912 / 184,549,376 / 6,291,456 / 220,000 / 8,000,000 / 83,886,080); each carries a comment tracing to its D4/D5 derivation, not a bare number |
| Task 7.2 branch-1 corpus entry genuinely binds | Read large_shared_strings_few_rows_workbook(): builds S at the cap referenced by a 2-row sheet, so R and O stay near-zero while S saturates | Genuinely exercises branch 1 (6.745xS), not vacuous, confirmed by construction, not merely by the test passing |
| 5-item mutation checklist | I independently disabled 3 of the 5 (exceeding the minimum of 2 requested): budget.charge_row(), the assert_shared_strings_within_bounds() call, budget.charge_cells(len(row)). Each time the named test failed as expected, then restored byte-identical (diff confirmed) | 3/5 independently reproduced; remaining 2 (zip-bound reuse, output-bytes charge) trusted from apply's report under the same discipline |
| CRITICAL-2 registry pinning | Read test_parser_factory_returns_xlsx_parser_for_spreadsheetml_sheet: real isinstance(parser, XLSXParser) check, plus test_list_supported_types_includes_xlsx_mime; registry entry (parser_factory.py:88) and _FORMAT_META/_FORMAT_MAX_BYTES entries (formats.py:47,68) confirmed in the same uncommitted change | Genuine, not a truthy/alias check |
| D-P2 gap implemented exactly as designed | Read xlsx_parser.py:210-219 (retry fires only when not lines) and test_mixed_workbook_does_not_retry_and_silently_drops_uncached_formula plus its fixture formula_mixed_workbook (real content row + a separate uncached-formula cell that never gets a cached value tag) | Matches the user-confirmed accepted gap exactly, mixed workbook does NOT retry, uncached cell silently absent |
| D-P1/D-P4 provisional status preserved | spec.md scenario headers still carry the not-user-confirmed tag; xlsx_parser.py's module docstring and apply-progress.md's Provisional section both flag them | Confirmed NOT user-confirmed, correctly disclosed at every layer |
| OQ-9 (D7) closure | Read test_shared_strings_charge_targets_the_member_openpyxl_actually_reads (non-conventional-path fixture, cap fires against the resolved member) plus end-to-end test_shared_strings_at_nonconventional_path_confirmed_end_to_end_via_parse; apply finding #1 cites direct inspection of the pinned installed openpyxl reader/excel.py 3.1.5 | OQ-9 is genuinely CLOSED, design.md still lists it open, which is a documentation lag as anticipated, not a real gap |
| lxml/iterparse guard observable | Read test_xml_backend_is_elementtree_not_lxml: asserts the node type yielded by openpyxl.xml.functions.iterparse equals xml.etree.ElementTree, NOT openpyxl.LXML and NOT iterparse.__module__ | Matches the corrected guard design.md/apply-progress specify; both known-wrong observables are explicitly absent |
| Assertion-quality audit | Scanned test_xlsx_bounds.py, test_xlsx_parser.py, test_xlsx_memory_ceiling.py for tautologies, ghost loops, ratio of monkeypatch calls (9) to assert (47) | No tautologies, no ghost loops over possibly-empty collections, no mock-heavy tests found |

### Coherence (Design)
| Decision | Followed? | Notes |
|----------|-----------|-------|
| D1 (module split, no Settings import in xlsx_bounds.py) | Yes | Confirmed, xlsx_bounds.py imports only parsers.base |
| D2/D3 (reject B2/B3, charge len(row) not declared dims) | Yes | charge_cells(len(row)) at xlsx_parser.py:254; max_row/max_column/calculate_dimension() never read for strategy |
| D5 (two-branch max() ceiling, 300 MiB) | Yes | Ceiling constant is 314,572,800; branch-1 entry present and genuinely binding (see above) |
| D5 standing condition (openpyxl version, not lxml dependency) | Yes | Guard test asserts the correct observable; OPENPYXL_LXML forcing genuinely absent from both xlsx_parser.py and conftest.py |
| D7 (shared-strings via Content_Types manifest) | Yes, and OQ-9 closed | See above |
| D8 (charge sites, order) | Yes | charge_row() then charge_cells() then render then charge_output(), matches xlsx_parser.py:252-262 exactly |
| D9 (multi-tenancy, no new surface) | Yes | XLSXParser is a pure bytes-to-str function, no DB/tenant identity |
| D10 (hand-authored corpus, no openpyxl-written fixtures) | Yes | xlsx_attack_corpus.py's verify_package_shape() re-opens as plain zip and counts real elements, genuine, not asserted |
| File Changes table | Yes | git status matches the table exactly: 7 modified + 6 new files, archive_bounds.py untouched as required |
| openpyxl SHOULD be version-pinned/bounded | Not followed | See Issues, openpyxl has no version constraint in pyproject.toml |

### Issues Found

CRITICAL: None.

WARNING:
1. Two spec scenarios (zip-bound-reuse, shared-strings-charge) are tested for outcome
   (ParseError with the right message) but not via the spy-based non-invocation proof the
   spec scenarios explicitly name (load_workbook/iter_rows spies). The underlying behavior
   is correct by code inspection, but the specific regression-proof technique is missing,
   a future accidental reordering could defeat the never-wastefully-allocates property
   without any test catching it.
2. openpyxl is left unpinned/unbounded in pyproject.toml, despite design.md's explicit
   recommendation that it SHOULD be version-pinned or bounded, since an openpyxl upgrade is
   the change that could invalidate the measured coefficients. This matches the repo's
   existing convention for pypdf/python-docx (also unpinned), but it is a real, undisclosed
   deviation from this specific design's stated mitigation. The task 9.3 guard test only
   catches an XML-backend change (lxml routing), not other coefficient-invalidating openpyxl
   behavior changes (e.g. altered per-string overhead).
3. OQ-1 (Linux VmHWM measurement of one at-cap XLSX job): design.md explicitly assigns this
   measurement to sdd-verify. This session ran on Windows; I could not obtain a Linux VmHWM
   figure. NOT VERIFIED, recommend as a follow-up in a Linux CI/staging environment before
   treating the 300 MiB tracemalloc ceiling as pod-safe headroom.

SUGGESTION: None beyond the above, code quality, comment traceability, and fixture rigor are
high throughout; no trivial or tautological assertions found.

### Verdict
PASS WITH WARNINGS, 0 CRITICAL, 3 WARNING, 0 SUGGESTION. All 28 tasks genuinely complete;
full suite green (1388 passed / 1 skipped, exit 0); all 4 static gates green; 20/22 spec
scenarios fully compliant with 2 PARTIAL (real behavior correct, weaker test technique than
specified); 3/5 mutation-checklist items independently reproduced. Safe to proceed toward
review/archive; the 3 warnings should be logged as follow-up, not treated as blockers.
