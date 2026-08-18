# Delta for text-parsers

## ADDED Requirements

### Requirement: xlsx-parser

`XLSXParser` MUST parse `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
via `openpyxl.load_workbook(raw, read_only=True, data_only=...)`, streaming every worksheet
with `iter_rows(values_only=True)`. Text projection MUST follow the frozen C1 convention: one
line per row, the header row's column labels repeated on every data line, each line
terminated with a real sentence-ending character — e.g.
`Sheet1 | Producto: Widget A | Precio: 120 | Stock: 45.`. `isinstance(value, bool)` MUST be
checked BEFORE any numeric branch when rendering a cell value (`bool` is an `int` subclass).
If the raw bytes are not a valid XLSX/zip structure, `parse()` MUST raise `ParseError`.
`ParserFactory` MUST resolve this content type to a genuine `XLSXParser` instance and MUST
list it in `list_supported_types()`.

#### Scenario: a populated worksheet renders C1 rows with terminal punctuation

- GIVEN a workbook with a header row and data rows
- WHEN `XLSXParser.parse()` runs
- THEN each output line repeats the header labels and ends in a sentence-ending character,
  and a chunk-boundary test snaps at a row edge

#### Scenario: boolean cell values render correctly, not as a numeric coercion

- GIVEN a row containing a cell whose value is Python `True`/`False`
- WHEN the row is rendered
- THEN the output shows the boolean rendering, never `1`/`0` — asserted by confirming
  `isinstance(value, bool)` is checked before any numeric branch

#### Scenario: header-row heuristic falls back when row 1 is not a header (working assumption — proposal open question 1, not user-confirmed)

- GIVEN a worksheet whose first row is data, not column labels
- WHEN `XLSXParser.parse()` runs
- THEN the documented no-header fallback projection is used instead of misrendering data as
  labels

#### Scenario: a workbook whose formula cells all carry cached values renders those values (product decision D-P2, user-confirmed)

- GIVEN a workbook loaded with `data_only=True` whose cells all have cached computed values
- WHEN `XLSXParser.parse()` runs
- THEN the projection renders the cached values, and this is the ordinary path — no retry is
  attempted

#### Scenario: a workbook whose projection yields zero lines under data_only=True is retried once at document level with data_only=False (product decision D-P2, user-confirmed)

- GIVEN a workbook loaded with `data_only=True` whose formula cells have no cached value, such
  that the projection yields zero lines (an uncached formula cell surfaces as `None` under
  `values_only=True`, indistinguishable from an empty cell)
- WHEN `XLSXParser.parse()` runs
- THEN the WHOLE document is reloaded once with `data_only=False`, and the projection renders
  the formula source text instead of failing or returning empty

#### Scenario: a mixed workbook with real content and uncached formulas does not retry, and the uncached formula cells are absent from the output — an accepted, disclosed limitation, not a defect (product decision D-P2, user-confirmed)

- GIVEN a workbook loaded with `data_only=True` that has both cells yielding real projected
  lines AND separate uncached formula cells
- WHEN `XLSXParser.parse()` runs
- THEN the projection succeeds and renders the real content's lines, the retry does NOT fire
  because the projection already yielded lines, and the uncached formula cells' values are
  silently absent from the output — this is the explicitly accepted cost of D-P2, not a
  "cached value, else formula source, never silent None" guarantee, which does not hold for
  this mixed case

#### Scenario: a workbook whose sheets are all empty yields no_text_extracted (working assumption — proposal open question 4, not user-confirmed)

- GIVEN a workbook where every worksheet has zero populated rows
- WHEN it is parsed and ingested
- THEN the flattened text is `""` and the source ends in the existing `no_text_extracted`
  failure path

#### Scenario: malformed bytes raise ParseError

- GIVEN bytes that are not a valid XLSX/zip structure
- WHEN `XLSXParser.parse()` is called
- THEN `ParseError` is raised

#### Scenario: ParserFactory resolves the XLSX content type to a genuine XLSXParser instance (CRITICAL-2 / RELI-001-lineage)

- GIVEN `ParserFactory()`
- WHEN `get_parser("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")` is
  called
- THEN the returned instance satisfies `isinstance(parser, XLSXParser)` — not merely truthy,
  not merely "a parser was returned" — guarding against a copy-pasted alias to `_TXT_PARSER`
  or a shared `DOCXParser()` instance, either of which would pass every parser-behavior test
  while silently bypassing the entire memory bound

#### Scenario: list_supported_types() includes the XLSX content type (CRITICAL-2 companion)

- GIVEN the current parser registry
- WHEN `ParserFactory().list_supported_types()` is called
- THEN `"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"` is present in
  the result
