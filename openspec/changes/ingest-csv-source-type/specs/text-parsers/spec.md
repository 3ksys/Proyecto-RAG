# Delta for text-parsers

> Modifies `openspec/specs/text-parsers/spec.md` — adds a `csv-parser` requirement (parse
> behavior, projection, registry resolution, tabular classification) and a
> `csv-projection-bounds` requirement (the five caps and the load-bearing output-byte charge).
> No existing requirement is changed; both are ADDED only. Model: this domain's existing
> `xlsx-parser` requirement (registry-resolution scenario pattern reused verbatim).

## ADDED Requirements

### Requirement: csv-parser

The system MUST provide `CSVParser`, resolvable through `ParserFactory` under the sole
content-type key `text/csv` (no MIME aliases). It MUST decode input bytes reusing the existing
text-decoding path (charset detection with UTF-8 fallback) and MUST strip a leading UTF-8 BOM
before parsing. It MUST detect the field delimiter by counting each candidate of a CLOSED
candidate set outside quoted spans, falling back to comma when detection fails, and MUST emit a
log record whenever the fallback fires. It MUST NOT use `csv.Sniffer`: its regex heuristic
backtracks catastrophically on crafted input (measured at 13.7-15.3 s of synchronous worker
time from a 64 KiB upload) and was removed as a resource-exhaustion vector. It MUST detect a
header row by type inference over the rows that follow — row 1 counts as a header only when
its values are all non-numeric text while several columns in later rows parse as number or
date; an all-text CSV without that signal MUST fall back to the existing no-header,
column-letter labeling. It MUST project text following the C1 convention: one line per logical
row, header labels repeated on every line, each line terminated with a real sentence-ending
character. A quoted field spanning multiple physical lines or containing embedded delimiters
MUST remain part of one logical row, charged once. Malformed input MUST raise `ParseError`.
Registering `text/csv` MUST classify it as a tabular content type alongside the existing
tabular formats, so the aggregation guard declines aggregate-style queries over CSV sources.

#### Scenario: CSV projects to C1 rows with terminal punctuation
- GIVEN a CSV with a header row and several data rows
- WHEN `CSVParser.parse()` runs
- THEN each output line repeats the header labels and ends in a sentence-ending character, and
  a chunk-boundary test snaps at a row edge

#### Scenario: Header detected by type inference over following rows
- GIVEN a CSV whose row 1 is all non-numeric text and whose following rows have several
  columns parsing as number or date
- WHEN `CSVParser.parse()` runs
- THEN row 1 is treated as the header and its labels are repeated on every projected line

#### Scenario: All-text CSV falls back to column-letter labels (accepted cost)
- GIVEN a CSV whose values are all non-numeric text in every row, so no row supplies a
  type-inference signal
- WHEN `CSVParser.parse()` runs
- THEN the no-header fallback is used and column-letter labels are projected instead of row 1

#### Scenario: Non-comma delimiter detected by candidate counting
- GIVEN a semicolon-delimited CSV
- WHEN `CSVParser.parse()` runs
- THEN rows are split on semicolon and each row's column count matches the header

#### Scenario: Inconclusive detection falls back to comma and logs it
- GIVEN a CSV whose structure yields no consistent candidate
- WHEN `CSVParser.parse()` runs
- THEN comma is used as the delimiter AND a log record documenting the fallback is emitted,
  observable via `caplog`

#### Scenario: Single-column result triggers a hard failure (working assumption — proposal open question 2, not user-confirmed)
- GIVEN the detected delimiter yields exactly one column across every row while another
  candidate delimiter would yield several
- WHEN `CSVParser.parse()` runs
- THEN `ParseError` is raised instead of silently ingesting a mis-delimited file

#### Scenario: Quoted field with embedded newline and delimiter parses as one logical row
- GIVEN a CSV containing one quoted field that spans two physical lines and contains an
  embedded delimiter character
- WHEN `CSVParser.parse()` runs
- THEN the record is treated as a single logical row and rendered on one output line, charged
  once against the row cap

#### Scenario: UTF-8 BOM is stripped from the first header label
- GIVEN a CSV encoded as UTF-8 with a leading byte-order mark
- WHEN `CSVParser.parse()` runs
- THEN the first header label contains no BOM character

#### Scenario: Malformed input raises ParseError
- GIVEN bytes that cannot be decoded or parsed as CSV rows
- WHEN `CSVParser.parse()` is called
- THEN `ParseError` is raised

#### Scenario: ParserFactory resolves text/csv to a genuine CSVParser instance (RELI-001 lineage)
- GIVEN `ParserFactory()`
- WHEN `get_parser("text/csv")` is called
- THEN the returned instance satisfies `isinstance(parser, CSVParser)` — not merely truthy —
  guarding against an aliased or shared parser instance bypassing the bound

#### Scenario: list_supported_types() includes text/csv
- GIVEN the current parser registry
- WHEN `ParserFactory().list_supported_types()` is called
- THEN `"text/csv"` is present in the result

#### Scenario: Registering CSV classifies it as tabular and declines aggregate queries
- GIVEN `text/csv` registered in the parser registry
- WHEN the content-type classification used by the aggregation guard is evaluated
- THEN `text/csv` is present among the tabular content types, and an aggregate-style query over
  a CSV-sourced context is declined by the existing aggregation guard, consistent with JSON and
  XLSX

### Requirement: csv-projection-bounds

The system MUST enforce five independent caps on CSV ingestion, each exposed as its own named
`Settings` field: input upload bytes, column count, row count, individual field bytes, and
total projected output bytes. Crossing any cap MUST raise `ParseError` naming that specific
setting. The output-byte cap MUST be charged incrementally, per emitted line, as each line is
produced — never by accumulating the full projected output and measuring it afterward. This
cap is load-bearing: because C1 repeats the header on every line, projected output size scales
with the PRODUCT of header width and row count, a quadratic amplification shape with no
equivalent in previously ingested formats. A CSV within every cap MUST parse successfully and
MUST NOT be rejected.

#### Scenario: Header-and-row-count amplification is rejected before full output is materialized
- GIVEN a CSV whose wide, long header repeated across many rows would cross the output-byte
  cap
- WHEN `CSVParser.parse()` runs
- THEN `ParseError` naming the output-byte setting is raised once the incremental per-line
  charge crosses the cap, without first building the complete projected output

#### Scenario: Each cap independently rejects with ParseError naming its own setting
- GIVEN a CSV crossing one of the upload-byte, column, row, or field-byte caps
- WHEN `CSVParser.parse()` runs
- THEN `ParseError` is raised naming that specific setting, and no other cap's setting is named

#### Scenario: A legitimate mid-size CSV within every cap is not rejected
- GIVEN a CSV whose upload size, column count, row count, field sizes, and projected output all
  stay within their respective caps
- WHEN `CSVParser.parse()` runs
- THEN parsing succeeds and the full expected C1-projected text is returned
