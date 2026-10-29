# Spec: xls-ingestion-memory-bound

> **Created by `ingesta-xls`** (Medio lane, archived 2026-10-28). New capability, parallel to
> `xlsx-ingestion-memory-bound`; 9 requirements, transcribed verbatim from the delta.
> Source delta: `openspec/changes/archive/2026-10-28-ingesta-xls/specs/xls-ingestion-memory-bound/spec.md`. Companion requirements
> `xls-parser` and `xls-format-registration` live in `openspec/specs/text-parsers/spec.md`. Review
> mirror `openspec/changes/archive/2026-10-28-ingesta-xls/reviews/ledger.md` (no native receipt).

## Purpose

Bounds worker peak memory and CPU for `.xls` ingestion. A BIFF workbook is not compressed, so
there is no zip-bomb layer; the costs are elsewhere: xlrd materializes a WHOLE worksheet (every
cell of every row, padded to the row's last column) before the parser sees its first row, it loads
the shared-string table (SST) while opening the workbook, and its only per-sheet size bound is an
`assert` that `python -O` deletes. The bound therefore has five layers: an upload cap, a hardened
open mode with one sheet resident at a time, a sheet-count cap checked before any sheet loads, the
row/cell/output projection budget shared with XLSX, and a refusal to run under `-O`. A memory
ceiling test pins the peak under the worst shapes measured during explore.

## Requirements

### Requirement: xls-hardened-open-mode

`XLSParser` MUST open the workbook with exactly
`xlrd.open_workbook(file_contents=raw, on_demand=True, ragged_rows=True, formatting_info=False, logfile=<sink>, verbosity=0)`:

- `on_demand=True` so no worksheet is loaded at open time;
- `ragged_rows=True` so a row is only as wide as its own last cell, instead of every row being
  padded to the widest row of the sheet;
- `formatting_info=False` so no per-cell XF index table is built;
- `logfile=<sink>`, an object whose `write` discards its argument, and `verbosity=0`. xlrd's
  `logfile` defaults to `sys.stdout`, and on a corrupt compound document (`CompDocError`) it
  dumps the FAT there even at `verbosity=0` (measured: 169 B for a FAT cycle in a 79872-byte file,
  growing with the sector count), so a hostile upload would write into the worker's logs. The
  sink MUST NOT be a growing buffer such as `io.StringIO`, which would be unbounded memory.

Worksheets MUST be loaded one at a time with `book.sheet_by_index(i)` and released with
`book.unload_sheet(i)` after that sheet is projected and BEFORE the next one is loaded, so at most
one materialized worksheet is resident. `book.release_resources()` MUST run in a `finally`,
whether projection succeeded or raised.

#### Scenario: the workbook is opened with the fixed hardened mode

- GIVEN `xlrd.open_workbook` replaced by a spy that delegates to the real function
- WHEN a valid workbook is parsed
- THEN the spy received `file_contents=raw`, `on_demand=True`, `ragged_rows=True`,
  `formatting_info=False`, `verbosity=0` and a `logfile` that is neither `sys.stdout` nor an
  `io` stream and discards what it is given, and nothing else
- _Verificación pytest:_ `test_xls_workbook_is_opened_with_the_fixed_hardened_mode`

#### Scenario: a corrupt compound document writes nothing to stdout or stderr

- GIVEN a FAT cycle and a self-looping FAT sector, each parsed in a real subprocess (xlrd binds
  its `sys.stdout` default at import, so pytest's `capfd` cannot see the dump)
- WHEN each is parsed
- THEN `ParseError("Invalid or corrupt XLS: ...")` is raised and the process's stdout and stderr
  are both empty
- _Verificación pytest:_ `test_xls_corrupt_compound_document_writes_nothing_to_stdout_or_stderr`

#### Scenario: each sheet is unloaded before the next is loaded

- GIVEN a three-sheet workbook and a book whose `sheet_by_index`/`unload_sheet` calls are recorded
- WHEN it is parsed
- THEN the call log is `load 0, unload 0, load 1, unload 1, load 2, unload 2`
- _Verificación pytest:_ `test_xls_each_sheet_is_unloaded_before_the_next_is_loaded`

#### Scenario: resources are released even when projection fails

- GIVEN a workbook that crosses `xls_max_rows` on its first sheet
- WHEN it is parsed
- THEN `ParseError` is raised and `release_resources()` was called exactly once
- _Verificación pytest:_ `test_xls_release_resources_runs_even_when_projection_fails`

### Requirement: xls-optimize-flag-guard

`XLSParser.parse()` MUST refuse to parse when `sys.flags.optimize != 0`, BEFORE calling xlrd,
raising `ParseError` whose message names `python -O` and logging the refusal at `ERROR`. xlrd's
per-sheet bound is `assert 0 <= colx < 256` / `assert 0 <= rowx < 65536`
(`xlrd/sheet.py:659-660` in 2.0.2); `-O` strips those asserts, and measured under `-O` a 22 KB file
pads rows to 65001 columns (183 MB). Every peak this capability declares assumes those asserts run.
The guard MUST be proved by running the parser in a real `python -O` subprocess, not by patching
`sys.flags`. A tripwire MUST fail if the installed xlrd no longer contains those two asserts.

#### Scenario: the parser refuses to run under python -O

- GIVEN a valid small `.xls`
- WHEN it is parsed in a `python -O` subprocess
- THEN `ParseError` naming `python -O` is raised and xlrd's `open_workbook` was never called
- _Verificación pytest:_ `test_xls_parser_refuses_to_parse_under_python_optimize`

#### Scenario: the xlrd assert bounds the guard depends on still exist

- GIVEN the installed `xlrd.sheet` module
- WHEN its `put_cell_ragged` source is inspected
- THEN it still asserts `colx < self.utter_max_cols` and `rowx < self.utter_max_rows`, and the
  installed version is `2.0.2`
- _Verificación pytest:_ `test_xlrd_assert_bounds_the_optimize_guard_depends_on_still_exist`

### Requirement: xls-sheet-count-cap

The number of worksheets (`book.nsheets`, known after the workbook globals are read and before any
worksheet is loaded) MUST be checked against `xls_max_sheets` BEFORE the first `sheet_by_index`
call. Exceeding it MUST raise `ParseError` naming `xls_max_sheets`.

#### Scenario: more sheets than xls_max_sheets are rejected before any sheet loads

- GIVEN a workbook with `xls_max_sheets + 1` empty sheets and a spy on `sheet_by_index`
- WHEN it is parsed
- THEN `ParseError` naming `xls_max_sheets` is raised and the spy was never called
- _Verificación pytest:_ `test_xls_sheet_count_over_xls_max_sheets_is_rejected_before_any_sheet_loads`

#### Scenario: a workbook at the sheet cap is accepted

- GIVEN `xls_max_sheets = 5` and a workbook with exactly 5 non-empty sheets
- WHEN it is parsed
- THEN all 5 sheets are projected
- _Verificación pytest:_ `test_xls_sheet_count_at_the_cap_is_accepted`

### Requirement: xls-projection-budget

The `.xls` projection MUST be charged with the same `ProjectionBudget` as XLSX
(`xlsx_bounds.py`), parameterised with a `format_name` label instead of a copy. Following the
`NameShapeCaps.format_name` pattern, the three setting names are DERIVED from the label
(`{format_name.lower()}_max_rows`, `_max_cells`, `_max_output_bytes`), so a label and its setting
names cannot disagree; the default `format_name="XLSX"` keeps every existing caller unchanged. One
budget spans the whole workbook:

- `charge_row()` once per row in `range(sheet.nrows)`, empty gap rows included, against
  `xls_max_rows`;
- `charge_cells(sheet.row_len(r))` — the ragged width xlrd actually materialized, not the count of
  non-empty cells — against `xls_max_cells`;
- `charge_output(line)` per rendered line, before it is appended, against `xls_max_output_bytes`.

Crossing any of them MUST raise `ParseError` naming its own `xls_*` setting, with no partial output.
The XLSX messages MUST stay byte-identical to the current ones (`xlsx_max_rows`, `xlsx_max_cells`,
`xlsx_max_output_bytes`).

#### Scenario: the row cap names xls_max_rows

- GIVEN `xls_max_rows = 100` and a sheet of 101 rows
- WHEN it is parsed
- THEN `ParseError` naming `xls_max_rows` is raised
- _Verificación pytest:_ `test_xls_row_cap_names_xls_max_rows`

#### Scenario: the cell cap charges the ragged row width

- GIVEN `xls_max_cells = 1000` and 5 rows each holding one cell at column 255
- WHEN it is parsed
- THEN `ParseError` naming `xls_max_cells` is raised, although only 5 cells hold a value
- _Verificación pytest:_ `test_xls_cell_cap_charges_the_ragged_row_width_and_names_xls_max_cells`

#### Scenario: the output cap fails closed and never truncates

- GIVEN `xls_max_output_bytes` 20 bytes smaller than the full projection
- WHEN it is parsed
- THEN `ParseError` naming `xls_max_output_bytes` is raised and no partial text is returned
- _Verificación pytest:_ `test_xls_output_cap_fails_closed_naming_xls_max_output_bytes`

#### Scenario: the budget is shared across sheets

- GIVEN `xls_max_rows = 100` and three sheets of 40 rows
- WHEN it is parsed
- THEN `ParseError` naming `xls_max_rows` is raised on the third sheet
- _Verificación pytest:_ `test_xls_budget_is_shared_across_sheets`

#### Scenario: the XLSX budget messages stay byte-identical

- GIVEN a `ProjectionBudget` built the way `XLSXParser` builds it
- WHEN each of its three caps is crossed
- THEN each message equals, byte for byte, the message the unparameterised class produced
- _Verificación pytest:_ `test_projection_budget_keeps_the_xlsx_messages_byte_identical`

#### Scenario: one cell at column 255 on every row is rejected by the cell cap

- GIVEN the padding attack: one one-character cell at column 255 on each of 65536 rows (2.2 MB)
- WHEN it is parsed with the default settings
- THEN `ParseError` naming `xls_max_cells` is raised
- _Verificación pytest:_ `test_xls_col255_on_every_row_is_rejected_by_the_cell_cap`

### Requirement: xls-settings

`Settings` MUST expose, each with a comment citing its derivation:

| Setting | Default | Derivation |
|---|---|---|
| `xls_max_upload_bytes` | 12 MiB | Same as `xlsx_max_upload_bytes`. BIFF is uncompressed, so 12 MiB of `.xls` holds less content than 12 MiB of `.xlsx`; the cap is what bounds SST size and open time |
| `xls_max_rows` | `xlsx_max_rows` (220000) | Same value, so the two spreadsheet formats admit the same amount of projected text |
| `xls_max_cells` | `xlsx_max_cells` (8000000) | Same value |
| `xls_max_output_bytes` | `xlsx_max_output_bytes` (80 MiB) | Same value |
| `xls_max_sheets` | 1024 | New. Measured in explore: 1000 sheets cost ~7 MB; 20000 empty sheets fit in a 6.6 MB file, so without a cap the cost of a file is its sheet count, not its size. Apply re-measures the 20000-sheet file and stamps the number in the comment |

The four values equal to XLSX MUST be their own fields, not aliases, so the formats can diverge
later without touching XLSX.

#### Scenario: the XLS projection caps default to the XLSX values

- GIVEN default `Settings()`
- WHEN the XLS and XLSX caps are compared
- THEN `xls_max_upload_bytes`, `xls_max_rows`, `xls_max_cells` and `xls_max_output_bytes` equal
  their `xlsx_*` counterparts and `xls_max_sheets` is 1024
- _Verificación pytest:_ `test_xls_projection_caps_default_to_the_xlsx_values`

### Requirement: xls-peak-memory-ceiling

No `.xls` accepted by `xls_max_upload_bytes` MUST drive parse-plus-projection peak memory above a
declared ceiling. The ceiling is fixed in apply from measurement, MUST be at most 768 MiB (half of
the worker pod's 1536 MiB limit; explore estimated a peak of ~450 MB), and is written in the test
module's docstring and in the `xls_max_sheets` comment. Measured with `tracemalloc`, like the
XLSX and PPTX ceilings, so the numbers are comparable. The test lives in its own file,
`tests/unit/test_xls_memory_ceiling.py`, marked `pytest.mark.memory`, with fixtures built at
module level outside every traced window. Each shape is sized to the cap that binds it, and each
assertion also checks a non-vacuity floor (the peak must exceed a stated minimum, so a fixture
that silently shrank cannot pass).

#### Scenario: the padding attack across sheets stays under the ceiling

- GIVEN one cell at column 255 on every row, repeated over N sheets, within the upload cap
- WHEN it is parsed under `tracemalloc`
- THEN it is rejected or accepted, and either way the peak stays under the declared ceiling
- _Verificación pytest:_ `test_xls_memory_ceiling_col255_padding_across_sheets`

#### Scenario: corner cells on many sheets stay under the ceiling

- GIVEN cells at `A1` and `IV65536` on each of 50 sheets
- WHEN it is parsed under `tracemalloc`
- THEN the peak stays under the declared ceiling
- _Verificación pytest:_ `test_xls_memory_ceiling_corner_cells_on_many_sheets`

#### Scenario: a large shared-string table stays under the ceiling

- GIVEN an SST that fills the upload cap with (a) distinct ~32-character strings, each referenced
  once from a five-column sheet, and (b) the same bytes rewritten in place with the smallest
  possible strings (2-6 characters), so the table holds far more string objects while the same
  cells reference only its first entries
- WHEN each is parsed under `tracemalloc`
- THEN the peak stays under the declared ceiling
- _Verificación pytest:_ `test_xls_memory_ceiling_large_shared_string_table`

#### Scenario: one long string repeated stays under the ceiling

- GIVEN one long shared string referenced from every cell of a sheet, within the upload cap
- WHEN it is parsed under `tracemalloc`
- THEN the peak stays under the declared ceiling
- _Verificación pytest:_ `test_xls_memory_ceiling_one_long_string_repeated`

### Requirement: xls-legitimate-large-workbook-not-rejected

A workbook that is large only because it legitimately holds many rows across several sheets, with
no shape crossing any individual cap, MUST be accepted and projected in full.

#### Scenario: a legitimately large workbook is accepted

- GIVEN a dense numeric-and-text workbook of several sheets, at most 12 MiB and under every cap
- WHEN it is parsed
- THEN parsing succeeds and the line count equals its non-empty data rows
- _Verificación pytest:_ `test_xls_legitimate_large_workbook_is_accepted_with_full_text`

### Requirement: xls-hyperlink-map-not-amplified

xlrd dispatches the `HLINK` record to `Sheet.handle_hlink` unconditionally — the dispatch is NOT
gated by `formatting_info=False`, unlike `ROW`, `COLINFO`, `MERGEDCELLS` and `CF`. `handle_hlink`
writes `hyperlink_map[rowx, colx]` for EVERY cell of the record's declared
`(frowx..lrowx) x (fcolx..lcolx)` range, so one ~36-byte `HLINK` with the range
`(0, 65535, 0, 65535)` builds a 65536×65536 dict (~4.3e9 entries, hundreds of GiB) before any
per-cell `assert` can fire, OOMing the worker on a single upload or an auto-ingested Drive `.xls`.

`XLSParser` MUST neutralise xlrd's hyperlink handling at module import, since hyperlinks are never
rendered: `Sheet.handle_hlink` AND `Sheet.handle_quicktip` are both replaced with no-ops. The second
is required because `handle_quicktip` (HLINKTOOLTIP) reads `hyperlink_list[-1]`; with `HLINK` a
no-op the list is empty, so a LEGITIMATE file that carries a tooltip would otherwise raise and be
rejected. xlrd is imported only by this module (import-linter) and is pinned `==2.0.2`; a tripwire
MUST assert that the two handlers and the record reader are the patched versions, so a future xlrd
that rewrites them is caught before the pin is relaxed.

#### Scenario: a full-grid hyperlink record is neutralised and the file still parses

- GIVEN a workbook with one `HLINK` record spanning the full `(0, 65535, 0, 65535)` grid, parsed in
  a real subprocess with a timeout (the un-neutralised map would exhaust memory, not merely be slow)
- WHEN it is parsed
- THEN the hyperlink is ignored, the sheet's cells still project, and the parse returns promptly
- _Verificación pytest:_ `test_xls_full_grid_hyperlink_record_is_neutralised_and_the_file_still_parses`

#### Scenario: a legitimate hyperlink with a tooltip still parses

- GIVEN a workbook with a single-cell `HLINK` at `A1` followed by its `HLINKTOOLTIP`
- WHEN it is parsed
- THEN parsing succeeds (the no-op `handle_quicktip` does not read the empty hyperlink list)
- _Verificación pytest:_ `test_xls_legitimate_hyperlink_with_tooltip_still_parses`

#### Scenario: the import-time xlrd patches are in place

- GIVEN the imported `xls_parser` module
- WHEN `Sheet.handle_hlink`, `Sheet.handle_quicktip` and `Book.get_record_parts` are inspected
- THEN each is the module's patched callable, and the installed xlrd version is `2.0.2`
- _Verificación pytest:_ `test_xls_parser_patches_the_unbounded_xlrd_handlers_at_import`

### Requirement: xls-record-budget

A `.xls` can force unbounded record-reading work without crossing any projection budget: about 1024
`BOUNDSHEET` records (within `xls_max_sheets`) can all point at one `BOF`, or `BOF`s can overlap, so
each `sheet_by_index` re-reads the same multi-MB substream to EOF. `nrows` stays 0, so no row/cell/
output budget fires, and parsing is synchronous in the single-job worker (`max_jobs=1`), so
`job_timeout` does not bound it. Deduplicating offsets alone would not close the general
overlapping-substream form.

`XLSParser` MUST bound total record work at the source: xlrd's per-record reader
(`Book.get_record_parts`) is wrapped with a per-parse counter, and parsing MUST raise `ParseError`
once more records are read than a non-overlapping stream of this size can contain —
`book.stream_len // 4`, since each record header is 4 bytes. A legitimate on-demand parse reads
globals once and each sheet once, staying well under the bound; a duplicated or overlapping stream
exceeds it in proportion to the amplification. The counter MUST be per-parse state (a `ContextVar`
set before `open_workbook` and reset when `parse()` ends), so counts do not leak between parses or
threads and xlrd used outside `parse()` is never counted. It MUST be live from the FIRST record xlrd
reads, globals included: some BIFF versions read worksheets inside `open_workbook` itself
(SCOPED-001). The globals and every sheet occupy disjoint regions of a legitimate stream, so the
same `stream_len // 4` bound still holds with the globals charged; the cap is computed at the
first read, when `stream_len` is already known. The refusal MUST map to `ParseError` with a short
fixed message carrying no input-derived content. No new setting is introduced: the bound is
structural.

`XLSParser` MUST also refuse, with `ParseError`, any workbook whose first BOF decodes to a BIFF
version older than BIFF5, before xlrd reads a single record. BIFF2-4 load a sheet at open, and
BIFF4W (version 45) forces `on_demand` off and reads every sheet inside `parse_globals`, seeking by
an untrusted SHEETHDR length (`xlrd/book.py:88-102, 1133-1152`). Only Excel 95 (BIFF5/7) and
97-2003 (BIFF8) are supported.

#### Scenario: duplicate BOUNDSHEET offsets are rejected by the record budget

- GIVEN a workbook whose many `BOUNDSHEET` records all point at one substream of filler records
  (so `nrows` stays 0 and no projection budget fires)
- WHEN it is parsed
- THEN `ParseError` is raised by the record budget instead of the substream being re-read per sheet
- _Verificación pytest:_ `test_xls_duplicate_boundsheet_offsets_are_rejected_by_the_record_budget`

#### Scenario: a legitimate multi-sheet workbook is not rejected by the record budget

- GIVEN a dense multi-sheet workbook that reads each record about once
- WHEN it is parsed
- THEN the record budget leaves ample headroom and the full projection is returned
- _Verificación pytest:_ `test_xls_legitimate_multi_sheet_workbook_is_not_rejected_by_the_record_budget`

#### Scenario: the densest non-overlapping stream is still accepted

- GIVEN a workbook whose one worksheet fills the stream with header-only records, each read once
- WHEN it is parsed
- THEN it parses: `stream_len // 4` is the exact bound, and a tighter cap would reject it
- _Verificación pytest:_ `test_xls_record_budget_accepts_the_densest_non_overlapping_stream`

#### Scenario: the globals read inside the open is charged

- GIVEN a legitimate workbook and a record cap below its globals' own record count
- WHEN it is parsed
- THEN `ParseError` is raised by the record budget before any worksheet is loaded
- _Verificación pytest:_ `test_xls_record_budget_charges_the_globals_read_inside_open`

#### Scenario: the record budget does not leak between parses

- GIVEN a parse refused by the record budget
- WHEN a legitimate workbook is parsed next
- THEN it parses in full, and no budget is active once either `parse()` returns
- _Verificación pytest:_ `test_xls_record_budget_does_not_leak_between_parses`

#### Scenario: the record budget is inert outside a parse

- GIVEN xlrd used directly, outside `XLSParser.parse`
- WHEN it reads an amplifying workbook
- THEN nothing is counted and no refusal is raised
- _Verificación pytest:_ `test_xls_record_budget_is_inert_outside_a_parse`

#### Scenario: a workbook older than Excel 95 is refused before any record is read

- GIVEN an OLE2 workbook whose first BOF is BIFF4W, BIFF4, BIFF3 or BIFF2
- WHEN it is parsed
- THEN `ParseError` is raised from the version check and xlrd reads zero records
- _Verificación pytest:_ `test_xls_pre_biff5_versions_are_rejected_before_any_record_is_read`
