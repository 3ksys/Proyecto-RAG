# Tasks — `ingesta-xls`

Lane **Medio** (new ingestion capability; no migration, no auth/RLS): spec + tasks, no `proposal`
or `design`. Authoritative sources: `specs/text-parsers/spec.md` (ADDED `xls-parser`,
`xls-format-registration`), `specs/xls-ingestion-memory-bound/spec.md` (new capability, 7
requirements) and `specs/sources-management/spec.md` (MODIFIED
`alta-por-area-valida-contra-los-formatos-del-backend`). Single writer, branch `feat/ingesta-xls`.
Backlog item I-07 of `docs/planning/pendientes.md`.

- **Strict TDD**: every unit starts with its tests observed RED (by assertion or
  `ModuleNotFoundError`, never by a collection error of an unrelated file), then GREEN. Every
  hostile file from explore gets a RED test before the code that handles it.
- **Reusable explore material** (scratchpad, prefix `xls-explore-`): `xls-explore-gen.py`,
  `xls-explore-hostile.py`, `xls-explore-hostile2.py` and `xls-explore-files\`. Port the generators;
  never commit the multi-MB binaries (build them in the test, at module level).
- **EOL per file**: new files are LF. `settings.py`, `formats.py`, `parser_factory.py`,
  `xlsx_bounds.py`, `NewAreaSourceModal.test.tsx` and `pendientes.md` are CRLF in the working tree —
  check the rest with `file` before editing, never `sed -i` or `cat >>` on a CRLF file. Check
  `git diff --stat` is proportional after every batch.
- No `git stash`. Commit per batch; no push.

## Review Workload Forecast

| Field | Value |
|---|---|
| Changed lines (estimate) | ~1800 (new: parser ~250, corpus ~300, tests ~900, ceiling test ~200; ~150 in existing files) |
| 400-line budget risk | High — accepted: single PR (`size:exception`, user preference) |
| Delivery | Single PR to `dev` |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: High

## Batch A — parser core (cluster: dependency → settings → budget → parser)

- [x] A.1 **Dependencies.** `pyproject.toml`: `xlrd==2.0.2` in `[project].dependencies` with a
  comment citing why it is pinned exactly (the optimize guard and the ceiling depend on 2.0.2's
  `assert` bounds) and why `python-calamine` was rejected; mypy override
  `module = ["xlrd.*"]` next to openpyxl's (`ignore_missing_imports`); `"xlrd"` in the import-linter
  `forbidden_modules` list next to `"openpyxl"`. `xlwt` in the `dev` dependency group only (fixture
  writer for tests; never imported from `src/`). `uv lock` / `uv sync`.
- [x] A.2 **Corpus.** `tests/support/xls_corpus.py`, ported from the explore generators: writers
  for the C1 parity workbook (also emitted as `.xlsx` with openpyxl), dates in both datemodes,
  booleans, errors, blanks, uncached formulas, merges, hidden sheets; a BIFF record walker plus
  in-place mutators (`DIMENSIONS`, SST count, `BOOLERR` code, `FILEPASS`, FAT cycle/self-loop,
  stream size, renamed `Workbook` directory entry); the hostile shapes (`h1*`-`h9`, padding at
  column 255, corner cells on many sheets, big SST, tiny-string SST, long repeated string, 20000
  empty sheets); the non-OLE2 decoys (raw BIFF, HTML, XML 2003, CSV, renamed `.xlsx`).
  **BIFF5:** try to produce a BIFF5 `Book`-stream fixture (hand-written BIFF5 records inside the
  OLE2 container xlwt writes, renaming the stream); if that is not achievable, mark
  `test_xls_biff5_excel95_workbook_is_parsed` as `skip` with the concrete reason and say so in the
  batch report — do not delete the test.
- [x] A.3 **Settings.** RED: `test_xls_projection_caps_default_to_the_xlsx_values`. GREEN:
  `xls_max_upload_bytes`, `xls_max_rows`, `xls_max_cells`, `xls_max_output_bytes`,
  `xls_max_sheets` in `settings.py`, each with its derivation comment (spec `xls-settings`).
  Re-measure the 20000-empty-sheets file and stamp the number in the `xls_max_sheets` comment.
- [x] A.4 **Budget parameterisation.** RED:
  `test_projection_budget_keeps_the_xlsx_messages_byte_identical` (capture the three current
  messages verbatim BEFORE editing). GREEN: `ProjectionBudget` in `xlsx_bounds.py` takes the format
  label and the three setting names (pattern of `NameShapeCaps.format_name`); `XLSXParser` passes
  the XLSX ones. Run the existing XLSX parser and bounds tests unchanged.
- [x] A.5 **XLSParser.** RED: `tests/unit/test_xls_parser.py` with every scenario of `xls-parser`
  and of `xls-ingestion-memory-bound` except the ceiling (`ModuleNotFoundError` first, then one
  assertion failure per scenario as the code grows). GREEN:
  `infrastructure/parsers/xls_parser.py`, in this order inside `parse()`: optimize guard → magic
  gate → `open_workbook` with the fixed mode → `nsheets` against `xls_max_sheets` → per sheet
  `sheet_by_index` / project / `unload_sheet` → `release_resources()` in `finally`. Cell conversion
  as specified (dates through `openpyxl.utils.datetime.from_excel`, not `xldate_as_datetime`;
  unknown error code → `#VALUE!`; `''` → `None`). Broad `except Exception` → `ParseError`, with
  `except ParseError: raise` first, modelled on `xlsx_parser.py`'s `_load_and_project`. The
  optimize-guard test runs a real `python -O` subprocess.
- [x] A.6 **Checkpoint.** Focused run: `test_xls_parser.py`, `test_xlsx_parser.py`,
  `test_xlsx_bounds.py`, settings tests, plus the cross-cutting guards. Report to the orchestrator
  before Batch B.

## Batch B — registration, consumers, ceiling, mutations, gates

- [x] B.1 **Registry and drift gates.** RED: `test_parser_factory_returns_xls_parser_for_vnd_ms_excel`,
  `test_list_supported_types_includes_xls_mime`,
  `test_xls_sibling_macro_binary_and_template_variants_are_not_registered` (in
  `test_text_parsers.py`), `test_xls_format_metadata_lists_xls_and_xlt_with_the_xls_cap` (in
  `test_formats_contract.py`), `test_xls_is_classified_tabular` (in
  `tests/unit/rag/test_tabular_formats.py`). GREEN, in ONE commit (the drift gates fail on a
  transient half): `_REGISTRY` in `parser_factory.py` (update the roadmap comment),
  `_FORMAT_META` + `_FORMAT_MAX_BYTES` in `api/schemas/formats.py`, `TABULAR_CONTENT_TYPES` in
  `rag/tabular_formats.py`.
- [x] B.2 **Drive.** In `tests/unit/test_sync_drive_corpus.py` (reuse its fakes):
  `test_drive_xls_binary_is_dispatched_with_the_ms_excel_content_type`,
  `test_drive_xls_over_the_xls_cap_fails_as_too_large`,
  `test_drive_previously_failed_xls_with_unchanged_bytes_is_not_reingested`. No production change is
  expected; if one of them needs one, stop and report — it contradicts the spec's Drive paragraph.
- [x] B.3 **Frontend mirror.** `NewAreaSourceModal.test.tsx` (CRLF): add `.pptx` (global cap) and
  `.xls`/`.xlt` (`application/vnd.ms-excel`, 12 MiB) to `BACKEND_FORMATS`; update the extension
  lists at the accepted-extensions loop, the hint text, the per-format cap hint (`.xls: 12 MiB`) and
  the `accept` attribute; RED → GREEN
  `test_new_area_source_modal_uploads_an_xls_with_the_ms_excel_content_type`. No change to the modal
  itself. UI copy, if any, in voseo.
- [x] B.4 **Memory ceiling.** `tests/unit/test_xls_memory_ceiling.py` (`pytest.mark.memory`,
  fixtures at module level, `tracemalloc` only around `parse()`), the four
  `test_xls_memory_ceiling_*` shapes plus
  `test_xls_legitimate_large_workbook_is_accepted_with_full_text`. Write it and run ONE shape to
  calibrate; declare the ceiling (≤ 768 MiB) and the non-vacuity floors from that measurement. The
  full run is deferred to gates. If any shape exceeds 768 MiB, stop and escalate — do not raise the
  ceiling.
- [ ] B.5 **Mutations** (mandatory; each mutant must die by ASSERTION, rc=1, never by a collection
  error; back up with `cp` right before each round and verify sha256 before mutating and after
  restoring):
  - M1 magic gate removed → dies on `test_xls_magic_gate_rejects_non_ole2_bytes_before_xlrd_runs`
    and `test_xls_renamed_xlsx_is_rejected_by_the_magic_gate`;
  - M2 optimize guard removed → dies on `test_xls_parser_refuses_to_parse_under_python_optimize`;
  - M3 `unload_sheet` call removed → dies on `test_xls_each_sheet_is_unloaded_before_the_next_is_loaded`;
  - M4 sheet cap off by one (`>` → `>=`) and check moved after the first load → dies on the two
    `xls_max_sheets` tests;
  - M5 broad mapping narrowed to `except xlrd.XLRDError` → dies on
    `test_xls_bare_xlrd_exceptions_on_corrupt_input_become_parse_error`;
  - M6 budget parameterisation reverted to the hard-coded `xlsx_*` names → dies on the `xls_*`
    budget tests; M6b XLS names leaking into the XLSX budget → dies on
    `test_projection_budget_keeps_the_xlsx_messages_byte_identical`.
  Record each mutant, the killing test and the rc in the batch report.
- [ ] B.6 **Docs.** `docs/planning/pendientes.md` (CRLF): I-07 — `.xls` done by `ingesta-xls`,
  `.doc` still deferred (reason unchanged); note there that Drive `.xls` files which failed before
  this change are not retried automatically. `docs/architecture/estado-actual.md`: add XLS to the
  ingestion format list.
- [ ] B.7 **Static gates**: `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`,
  `npm run lint`, `npm run typecheck`, vitest of the modal, `python scripts/check-spec-citations.py`,
  `task ci:validate`.

## Gates (orchestrator, once per change)

- Docker up (`docker version`) before the full backend suite.
- Full backend suite once, split by ordered file list, `--no-cov`; the memory ceilings
  (`test_xls_memory_ceiling.py` together with the XLSX/PPTX ones) in their own call. Full frontend
  suite once, not concurrent with the backend.
- Mutation evidence must be re-run if a gate forces a code change after B.5.

## Notes for archive

- `openspec/specs/text-parsers/spec.md`: append `xls-parser` and `xls-format-registration`.
- `openspec/specs/xls-ingestion-memory-bound/spec.md`: new file from this delta (keep `## Purpose`).
- `openspec/specs/sources-management/spec.md`: replace
  `alta-por-area-valida-contra-los-formatos-del-backend`.
- `openspec/specs/aggregate-query-guard/spec.md` (~L214, non-normative prose about the roadmap):
  optionally note that XLS shipped as tabular.
