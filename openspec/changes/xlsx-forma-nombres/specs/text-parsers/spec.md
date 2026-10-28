# Delta for text-parsers

Base: `openspec/specs/text-parsers/spec.md`. Cambio `xlsx-forma-nombres` (carril **Medio**).

`xlsx-parser` nombraba normativamente `openpyxl.load_workbook(raw, read_only=True, data_only=...)`.
El cambio abre el libro con los mismos tres pasos de `load_workbook` sobre un archivo zip con guard
(ver `specs/xlsx-ingestion-memory-bound/spec.md`, ADDED `xlsx-xml-name-shape-bound`), así que esa
llamada ya no existe. Se modifica el bloque entero: cambia solo el primer párrafo; la nota de
reconciliación y los escenarios se transcriben sin cambios.

## MODIFIED Requirements

### Requirement: xlsx-parser

`XLSXParser` MUST parse `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
with openpyxl in read-only mode (`read_only=True`, `data_only=...`), through the same three steps
as `openpyxl.load_workbook` (`ExcelReader(...)`, `.read()`, `.wb`) but with the reader's archive
replaced, before `read()`, by one whose every member read passes the XML name-shape guard
(capability `xlsx-ingestion-memory-bound`, requirement `xlsx-xml-name-shape-bound`); it MUST NOT
call `openpyxl.load_workbook` itself. Every worksheet is streamed with
`iter_rows(values_only=True)`. Text projection MUST follow the frozen C1 convention: one
line per row, the header row's column labels repeated on every data line, each line
terminated with a real sentence-ending character — e.g.
`Sheet1 | Producto: Widget A | Precio: 120 | Stock: 45.`. `isinstance(value, bool)` MUST be
checked BEFORE any numeric branch when rendering a cell value (`bool` is an `int` subclass).
If the raw bytes are not a valid XLSX/zip structure, `parse()` MUST raise `ParseError`.
`ParserFactory` MUST resolve this content type to a genuine `XLSXParser` instance and MUST
list it in `list_supported_types()`.

> **Reconciliado al archivar:** two of this requirement's scenarios below carry proposal-stage
> assumption tags. Dev validation on real data after merge to `dev` (see the metadata table
> above) confirms the header-row heuristic scenario in practice; its tag is updated below to
> reflect that evidence WITHOUT promoting it to a formal user-confirmed product decision — no
> explicit user sign-off exists for this heuristic, only observed-correct behavior on one real
> dataset. The all-empty-workbook scenario's tag is left unchanged: no empty workbook has been
> tested, in dev or otherwise.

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

#### Scenario: header-row heuristic falls back when row 1 is not a header (validated by dev evidence on real data — proposal open question 1; not a formal user-confirmed product decision)

- GIVEN a worksheet whose first row is data, not column labels
- WHEN `XLSXParser.parse()` runs
- THEN the documented no-header fallback projection is used instead of misrendering data as
  labels
- _Dev validation:_ a post-merge summary query in `dev` enumerated the workbook's real column
  names in its answer, not the `_column_letter` fallback, confirming the header-row heuristic
  fired correctly against real data. This is evidence the heuristic works, not a product
  sign-off on the heuristic's design.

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

#### Scenario: a workbook whose sheets are all empty yields no_text_extracted (working assumption — proposal open question 4, not user-confirmed, NOT VALIDATED in dev)

- GIVEN a workbook where every worksheet has zero populated rows
- WHEN it is parsed and ingested
- THEN the flattened text is `""` and the source ends in the existing `no_text_extracted`
  failure path
- _Status at archive:_ no empty workbook has been exercised in `dev`. This remains an
  unconfirmed working assumption, carried forward as-is.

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
