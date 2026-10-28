# Delta for text-parsers

Base: `openspec/specs/text-parsers/spec.md`. Lane **Medio** (new ingestion capability, no
migration, no auth/RLS): spec + tasks, no `proposal` or `design`. Written in English, like the
`xlsx-parser` and `csv-parser` blocks it is modelled on; the base file preserves each delta's
language.

**Problem.** A legacy Excel `.xls` uploaded through an Area is rejected with 415 (its MIME
`application/vnd.ms-excel` is not in the registry), and one that arrives through Google Drive is
downloaded, enqueued and ends `failed` with `parse_failed` in the worker
(`UnsupportedFormatError`). Backlog item I-07 of `docs/planning/pendientes.md`; `.doc` stays
deferred.

**Decision.** `xlrd==2.0.2` (BSD, pure Python, no dependencies). `python-calamine` was rejected on
measured evidence: a 22 KB file with a huge `DIMENSIONS` record aborts the process from Rust (no
`except` can catch it), 26 KB of input reaches more than 3 GB, and it parses a renamed `.xlsx` as
XLSX, bypassing every XLSX bound. xlrd's own per-sheet bound is an `assert` on
`colx < 256` / `rowx < 65536` (`xlrd/sheet.py:659-660`), which is why the parser refuses to run
under `python -O` (capability `xls-ingestion-memory-bound`). The projection is the XLSX C1 format,
byte for byte, so retrieval and the aggregation guard treat both spreadsheet formats alike.

## ADDED Requirements

### Requirement: xls-parser

`XLSParser` MUST parse `application/vnd.ms-excel` (BIFF8, Excel 97-2003, and BIFF5/7, Excel
95) with `xlrd`, through these steps in this order:

1. **Optimize guard** — capability `xls-ingestion-memory-bound`. It runs first: it depends on
   nothing in `raw`, and a process that cannot parse `.xls` safely refuses every input alike.
2. **Magic-byte gate.** Before `xlrd` is called at all, `raw[:8]` MUST equal the OLE2 compound
   document signature `D0 CF 11 E0 A1 B1 1A E1`; otherwise `parse()` MUST raise `ParseError`. This
   rejects raw BIFF2-4 streams (xlrd would otherwise accept them outside any OLE2 container),
   HTML, XML Spreadsheet 2003 and CSV files saved with an `.xls` name, and a renamed `.xlsx` — the
   last one MUST NOT reach any XLSX code path, so no XLSX bound can be bypassed by renaming. The
   upload router does not sniff bytes (`api/routers/sources.py` validates only the declared
   `content_type` against the registry), which is why this gate lives in the parser. Both the
   guard and the gate run before `xlrd` is called. A BIFF2-4 or BIFF4W stream INSIDE an OLE2
   container passes this gate and is refused by the pre-BIFF5 version check instead (requirement
   `xls-record-budget`), before xlrd reads a record.
   Then the **hardened open mode** — capability `xls-ingestion-memory-bound`.
3. **Projection.** Every worksheet, in workbook order, hidden sheets included, projected with the
   frozen C1 convention and the SAME helpers as `XLSXParser` (`_detect_header`, `_render_cell`,
   `_render_line`, and the loop shape of `_project_workbook`), so the same cell content produces
   the same bytes in `.xls` and `.xlsx`: `{sheet name} | {label}: {value} | ... .` Each xlrd cell
   is converted to the value openpyxl would have produced BEFORE it reaches those helpers:
   - `XL_CELL_EMPTY`, `XL_CELL_BLANK` and a text cell whose value is `''` → `None` (omitted from
     the line, and not counted as a header value).
   - `XL_CELL_NUMBER` → `int` when the float is integral (`value.is_integer()`), otherwise the
     `float` unchanged. `nan` and `inf` are not integral and stay floats.
   - `XL_CELL_DATE` → `openpyxl.utils.datetime.from_excel(value, epoch)`, with `WINDOWS_EPOCH` for
     `book.datemode == 0` and `MAC_EPOCH` for `1` — NOT `xlrd.xldate_as_datetime`, which renders a
     time-only serial (`0 <= v < 1`) as `1899-12-31T12:00:00` where openpyxl renders `12:00:00`,
     and dates a negative serial one day apart from openpyxl. A serial that `from_excel` cannot
     represent (`OverflowError`, `ValueError`) renders as `#VALUE!`, exactly as openpyxl's own
     worksheet reader does.
   - `XL_CELL_BOOLEAN` → `bool(value)`, so `_render_cell` prints `True`/`False`.
   - `XL_CELL_ERROR` → `xlrd.error_text_from_code[code]` (`#DIV/0!`, `#N/A`, ...); a code absent
     from that table renders as `#VALUE!` instead of raising.
   - A formula with no cached result reads as `''` in xlrd (measured: an `xlwt` formula comes back
     as `XL_CELL_TEXT` `''`) and is therefore omitted. xlrd cannot decompile formula text, so there
     is NO equivalent of XLSX's D-P2 `data_only=False` retry: a workbook whose only content is
     uncached formulas returns `""`.
   - A merged range keeps its value only in its top-left cell (`formatting_info=False` gives the
     other cells no value), the same as openpyxl in read-only mode.
   - Chart sheets and macro sheets are not worksheets in xlrd and are skipped.

A workbook with no projectable cell MUST return `""`, so the worker takes the existing
`no_text_extracted` path. `ParseError` MUST be the only exception `parse()` raises: any exception
from xlrd or from the cell conversion — including the bare `IndexError`, `AssertionError`,
`struct.error`, `xlrd.compdoc.CompDocError` and `XLRDError` xlrd raises on corrupt input — MUST be
re-raised as
`ParseError("Invalid or corrupt XLS: ...")`, so the source fails with the closed-set
`parse_failed`, mirroring `xlsx_parser.py`'s broad `except Exception`. A `ParseError` raised by the
parser's own bounds MUST be re-raised untouched, so its message still names its own setting. An
encrypted workbook (`FILEPASS`, xlrd `"Workbook is encrypted"`) MUST fail as `parse_failed`, like
the existing precedent for an encrypted `.xlsx`.

#### Scenario: the same cells produce the same bytes in .xls and .xlsx

- GIVEN one table (header row, text, integers, fractional numbers, a date, a boolean, an empty
  cell) written once as `.xlsx` with openpyxl and once as `.xls` with xlwt
- WHEN `XLSXParser.parse()` and `XLSParser.parse()` run on each
- THEN the two outputs are byte-identical
- _Verificación pytest:_ `test_xls_rows_render_in_the_xlsx_c1_format_byte_for_byte`

#### Scenario: a first row that is not a distinct-text header falls back to column letters

- GIVEN a sheet whose row 1 holds a number
- WHEN it is parsed
- THEN row 1 is rendered as data and every label is a column letter
- _Verificación pytest:_ `test_xls_first_row_without_distinct_text_falls_back_to_column_letters`

#### Scenario: an integral float renders as an int and a fractional one keeps its decimals

- GIVEN number cells `120.0` and `3.5`
- WHEN they are parsed
- THEN they render as `120` and `3.5`
- _Verificación pytest:_ `test_xls_integral_float_renders_as_int_and_fractional_float_keeps_its_decimals`

#### Scenario: date cells render through openpyxl's from_excel in both date modes

- GIVEN a date-formatted cell in a 1900-mode workbook and the same serial in a 1904-mode workbook
- WHEN they are parsed
- THEN each renders as the ISO date `from_excel` gives for its own epoch
- _Verificación pytest:_ `test_xls_date_cells_render_through_openpyxl_from_excel_in_both_datemodes`

#### Scenario: a time-only date cell renders as a time

- GIVEN a cell with format `hh:mm:ss` and serial `0.5`
- WHEN it is parsed
- THEN it renders as `12:00:00`, never `1899-12-31T12:00:00`
- _Verificación pytest:_ `test_xls_time_only_date_cell_renders_as_a_time`

#### Scenario: an out-of-range date renders as #VALUE! instead of failing the file

- GIVEN a date-formatted cell with serial `3000000`
- WHEN it is parsed
- THEN the cell renders as `#VALUE!` and the rest of the sheet is projected
- _Verificación pytest:_ `test_xls_out_of_range_date_renders_as_value_error_text`

#### Scenario: a boolean cell renders as True or False

- GIVEN boolean cells `TRUE` and `FALSE`
- WHEN they are parsed
- THEN they render as `True` and `False`, never `1` and `0`
- _Verificación pytest:_ `test_xls_boolean_cell_renders_as_true_or_false`

#### Scenario: an error cell renders its Excel error text

- GIVEN a cell holding the cached error `#DIV/0!`
- WHEN it is parsed
- THEN it renders as `#DIV/0!`
- _Verificación pytest:_ `test_xls_error_cell_renders_its_excel_error_text`

#### Scenario: an unknown error code renders as #VALUE!

- GIVEN a `BOOLERR` record patched to an error code absent from `error_text_from_code`
- WHEN it is parsed
- THEN the cell renders as `#VALUE!` and no exception escapes
- _Verificación pytest:_ `test_xls_unknown_error_code_renders_as_value_error_text`

#### Scenario: empty, blank and empty-text cells are omitted

- GIVEN a row with an empty cell, a formatted blank cell and a text cell holding `''` between two
  values
- WHEN it is parsed
- THEN the line holds only the two values, and a header row with such a cell is still a header
- _Verificación pytest:_ `test_xls_empty_blank_and_empty_text_cells_are_omitted`

#### Scenario: an uncached formula is omitted and has no formula-text fallback

- GIVEN a workbook whose only cell is a formula with no cached result
- WHEN it is parsed
- THEN the result is `""` and the formula text never appears
- _Verificación pytest:_ `test_xls_uncached_formula_is_omitted_and_has_no_formula_text_fallback`

#### Scenario: a merged range keeps its value only in the top-left cell

- GIVEN a value merged across `A1:B2`
- WHEN it is parsed
- THEN the value appears once, on row 1 under column A
- _Verificación pytest:_ `test_xls_merged_range_keeps_its_value_only_in_the_top_left_cell`

#### Scenario: a hidden sheet is included

- GIVEN a workbook with a visible and a hidden worksheet
- WHEN it is parsed
- THEN both sheets are projected
- _Verificación pytest:_ `test_xls_hidden_sheet_is_included`

#### Scenario: sheets project in workbook order under their own names

- GIVEN three sheets named in non-alphabetical order
- WHEN the workbook is parsed
- THEN the lines follow workbook order and each starts with its sheet's name
- _Verificación pytest:_ `test_xls_sheets_project_in_workbook_order_with_their_names`

#### Scenario: a workbook with no projectable cell returns an empty string

- GIVEN a workbook whose sheets are empty or hold only blank cells
- WHEN it is parsed
- THEN the result is `""`, which the worker takes to `no_text_extracted`
- _Verificación pytest:_ `test_xls_empty_workbook_returns_empty_string_for_no_text_extracted`

#### Scenario: terminal punctuation lets chunking snap to line edges

- GIVEN a sheet of 2000 rows
- WHEN its text goes through `ChunkingService`
- THEN every chunk except the last ends in `.`
- _Verificación pytest:_ `test_xls_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_line_edges`

#### Scenario: an Excel 95 (BIFF5) workbook is parsed

- GIVEN a BIFF5 workbook (a `Book` stream inside an OLE2 container)
- WHEN it is parsed
- THEN its rows render in the C1 format; if no BIFF5 fixture can be produced, the test is marked
  `skip` with the documented reason and the requirement stays unverified for BIFF5
- _Verificación pytest:_ `test_xls_biff5_excel95_workbook_is_parsed`

#### Scenario: non-OLE2 bytes are rejected before xlrd runs

- GIVEN (a) a raw BIFF stream with no OLE2 container, (b) an HTML table saved as `.xls`, (c) an
  XML Spreadsheet 2003 file, (d) a CSV file and (e) empty bytes
- WHEN each is parsed, with `xlrd.open_workbook` replaced by a spy
- THEN each raises `ParseError` naming the missing OLE2 signature and the spy is never called
- _Verificación pytest:_ `test_xls_magic_gate_rejects_non_ole2_bytes_before_xlrd_runs`

#### Scenario: a renamed .xlsx never reaches any parser

- GIVEN a valid `.xlsx` whose bytes are submitted as `application/vnd.ms-excel`
- WHEN it is parsed
- THEN `ParseError` is raised by the magic gate, and neither xlrd nor any XLSX code path runs
- _Verificación pytest:_ `test_xls_renamed_xlsx_is_rejected_by_the_magic_gate`

#### Scenario: an OLE2 file without a workbook stream fails as parse_failed

- GIVEN an OLE2 compound document whose `Workbook` directory entry was renamed (the shape of a
  `.doc` or an encrypted `.xlsx` submitted as `.xls`)
- WHEN it is parsed
- THEN `ParseError` is raised
- _Verificación pytest:_ `test_xls_ole2_file_without_a_workbook_stream_raises_parse_error`

#### Scenario: an encrypted workbook fails as parse_failed

- GIVEN a workbook with a `FILEPASS` record
- WHEN it is parsed
- THEN `ParseError` is raised and its cause is xlrd's `XLRDError`
- _Verificación pytest:_ `test_xls_encrypted_workbook_raises_parse_error`

#### Scenario: xlrd's bare exceptions on corrupt input become ParseError

- GIVEN inputs that make xlrd raise each of its bare exceptions, as measured on `xlrd==2.0.2`:

  | Input | Exception |
  |---|---|
  | FAT cycle, self-looping FAT sector | `xlrd.compdoc.CompDocError` |
  | SST count in the billions | `IndexError` |
  | Cell at column 65000 | `AssertionError` |
  | Truncated `LABELSST` record | `struct.error` |

  (an SST unique count of 2^31 also raises `AssertionError`; it is part of the hostile corpus)
- WHEN each is parsed
- THEN each raises `ParseError("Invalid or corrupt XLS: ...")` chained to the original exception
- _Verificación pytest:_ `test_xls_bare_xlrd_exceptions_on_corrupt_input_become_parse_error`

#### Scenario: the whole hostile corpus only ever raises ParseError

- GIVEN every hostile file from the corpus (huge `DIMENSIONS`, SST count in the billions, FAT
  cycle, declared stream size of 2 GB, padding at column 255, `FILEPASS`, 20000 empty sheets,
  column 65000)
- WHEN each is parsed with the default settings
- THEN each either returns `str` or raises `ParseError`, and nothing else escapes
- _Verificación pytest:_ `test_xls_hostile_corpus_only_ever_raises_parse_error`

#### Scenario: the parser's own bound errors are not relabelled

- GIVEN a workbook over `xls_max_rows`
- WHEN it is parsed
- THEN the `ParseError` message names `xls_max_rows` and does not start with
  `Invalid or corrupt XLS`
- _Verificación pytest:_ `test_xls_own_bound_errors_are_not_relabelled`

### Requirement: xls-format-registration

`ParserFactory` MUST resolve `application/vnd.ms-excel` to a genuine `XLSParser` instance and list
it in `list_supported_types()`. `_FORMAT_META` MUST announce it as
`("Excel 97-2003 (XLS)", (".xls", ".xlt"))` — `.xlt` shares the MIME and the binary format — and
`_FORMAT_MAX_BYTES` MUST map it to `xls_max_upload_bytes`, so `/formats`, the upload router and
the Drive size ceiling all apply the 12 MiB cap. The OOXML siblings `.xlsm`
(`application/vnd.ms-excel.sheet.macroEnabled.12`), `.xlsb`
(`application/vnd.ms-excel.sheet.binary.macroEnabled.12`), `.xltx` and `.xltm` MUST NOT be
registered. `rag/tabular_formats.py` MUST list `application/vnd.ms-excel` in
`TABULAR_CONTENT_TYPES`: it projects one row per line, like XLSX and CSV, so the aggregation guard
declines aggregate-style questions over it.

`xlrd` MUST be a direct dependency pinned to `==2.0.2` — the optimize guard and the memory
ceiling rely on that version's `assert` bounds — with a mypy `ignore_missing_imports` override
like openpyxl's, and MUST be listed in import-linter's `forbidden_modules` so it stays confined to
`infrastructure/parsers/`.

**Google Drive.** Drive sync downloads every non-native binary whatever its MIME
(`SyncDriveCorpus._fetch_content`) and the worker resolves the parser from the content type, so
registering the MIME makes Drive `.xls` files ingest with no Drive-side change. Their size ceiling
is `xls_max_upload_bytes` through `resolve_max_bytes`. A `.xls` that already failed before this
change is NOT retried automatically: its file-state row is `ingested` with the content hash of the
failed attempt, the dispatcher only materializes `pending` rows, and a re-dispatch of unchanged
bytes ends in `skipped_same_hash`. It is re-ingested only when its bytes change in Drive (or after
a manual delete and re-sync). This change adds no backfill.

#### Scenario: ParserFactory resolves the XLS MIME to a genuine XLSParser

- GIVEN `ParserFactory()`
- WHEN the parser for `application/vnd.ms-excel` is requested
- THEN `isinstance(parser, XLSParser)` — not an alias of `XLSXParser`
- _Verificación pytest:_ `test_parser_factory_returns_xls_parser_for_vnd_ms_excel`

#### Scenario: list_supported_types() includes the XLS MIME

- GIVEN the current registry
- WHEN `list_supported_types()` is called
- THEN `application/vnd.ms-excel` is present
- _Verificación pytest:_ `test_list_supported_types_includes_xls_mime`

#### Scenario: the format metadata announces .xls and .xlt with the XLS cap

- GIVEN `_FORMAT_META` and `resolve_max_bytes`
- WHEN the XLS MIME is looked up
- THEN the label is `Excel 97-2003 (XLS)`, the extensions are exactly `(".xls", ".xlt")` and the
  effective cap is `xls_max_upload_bytes`
- _Verificación pytest:_ `test_xls_format_metadata_lists_xls_and_xlt_with_the_xls_cap`

#### Scenario: the OOXML macro, binary and template variants are not registered

- GIVEN the MIME types of `.xlsm`, `.xlsb`, `.xltx` and `.xltm`
- WHEN their parser is requested
- THEN `UnsupportedFormatError` is raised
- _Verificación pytest:_ `test_xls_sibling_macro_binary_and_template_variants_are_not_registered`

#### Scenario: XLS is classified tabular

- GIVEN `TABULAR_CONTENT_TYPES` and the real registry
- WHEN the tabular tripwire runs
- THEN `application/vnd.ms-excel` is tabular, and every registered MIME is still tabular or
  explicitly excluded
- _Verificación pytest:_ `test_xls_is_classified_tabular`
- _Verificación pytest:_ `test_every_registered_content_type_is_tabular_or_explicitly_excluded`

#### Scenario: a Drive .xls is dispatched with the XLS content type

- GIVEN a pending Drive file with MIME `application/vnd.ms-excel` within the XLS cap
- WHEN the dispatcher materializes it
- THEN it is downloaded and enqueued with content type `application/vnd.ms-excel`
- _Verificación pytest:_ `test_drive_xls_binary_is_dispatched_with_the_ms_excel_content_type`

#### Scenario: a Drive .xls over the XLS cap fails as too large before download

- GIVEN a Drive `.xls` whose metadata size is `xls_max_upload_bytes + 1`
- WHEN the dispatcher materializes it
- THEN it fails as too large and no download happens
- _Verificación pytest:_ `test_drive_xls_over_the_xls_cap_fails_as_too_large`

#### Scenario: a previously failed Drive .xls with unchanged bytes is not re-ingested

- GIVEN a file-state row `ingested` with the content hash of a `.xls` whose source is `failed`
- WHEN the same bytes are dispatched again
- THEN the outcome is `skipped_same_hash` and nothing is enqueued
- _Verificación pytest:_ `test_drive_previously_failed_xls_with_unchanged_bytes_is_not_reingested`
