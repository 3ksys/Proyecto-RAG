# Spec: text-parsers

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de tres cambios,
> aplicados en este orden:
>
> ```
> bloque-3-api-ingesta  →  web-source-upload-and-delete  →  ingest-xlsx-source-type
> ```
>
> Los tres deltas son **puramente aditivos** (`ADDED`): no hay bloques `MODIFIED` ni `REMOVED`, por
> lo que no hubo ninguna resolución destructiva. El texto de cada requirement se transcribe
> **verbatim** desde su delta de origen, incluidos el blockquote de reconciliación y todas las
> líneas `_Verificación pytest:_`.
>
> El delta de `bloque-3-api-ingesta` está en español; los de `web-source-upload-and-delete` e
> `ingest-xlsx-source-type` en inglés. Se preserva el idioma original de cada uno — no se traduce
> nada al mergear.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez mergeado — todo requirement que sobrevive es
> simplemente un requirement. Los encabezados `## ADDED Requirements` de los deltas se renombran por
> lo tanto a un único **`## Requirements`**, y no se arrastra ningún `## MODIFIED Requirements`. El
> origen de cada requirement queda registrado en el mapa de procedencia de abajo.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Requirements aportados |
|---|---|---|---|
| `bloque-3-api-ingesta` | base | §What Changes §8; §Decisiones G3; §Riesgos R5 | 4 (`ADDED`) |
| `web-source-upload-and-delete` | 2.º | `design.md` — corrections table, D3, "Named authorities" | 1 (`ADDED`) |
| `ingest-xlsx-source-type` | 3.º | `proposal.md`; `design.md` D-P1/D-P2/D-P4/D-P5/D-P6/D-P7; `reviews/ledger.md` (CRITICAL-2/RELI-001-lineage) | 1 (`ADDED`) |
| | | **Total** | **6 requirements** |

### Mapa requirement → origen

| # | Requirement | Aportado por | Origen (`file:line`) |
|---|---|---|---|
| 1 | `interfaz-parser-por-tipo` | `bloque-3-api-ingesta` | `openspec/changes/bloque-3-api-ingesta/specs/text-parsers/spec.md:36` |
| 2 | `pdf-parser` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/text-parsers/spec.md:72` |
| 3 | `docx-parser` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/text-parsers/spec.md:99` |
| 4 | `txt-parser` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/text-parsers/spec.md:126` |
| 5 | `registry-enumeration-is-the-single-source-of-truth` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/text-parsers/spec.md:12` |
| 6 | `xlsx-parser` | `ingest-xlsx-source-type` | `.../ingest-xlsx-source-type/specs/text-parsers/spec.md:5` |

### Metadatos heredados de `bloque-3-api-ingesta`

| Campo | Valor |
|-------|-------|
| Capability | `text-parsers` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.8 |
| Trazabilidad proposal | §What Changes §8 "Parsers de texto: PDF, DOCX, TXT → texto limpio"; §Decisiones G3 (pypdf para PDF, python-docx para DOCX, charset-normalizer para TXT); §Riesgos R5 (parser frágil) |
| Decisiones resueltas | G3: `pypdf` como base para PDF (puro Python, liviano); `python-docx` para DOCX; lectura nativa con `charset-normalizer` para TXT; interfaz `Parser` por `content_type`/extensión; `pdfplumber` solo si se necesita extracción de tablas (decidido en design); Whisper/audio fuera de B3 (G7) |
| ADR relacionados | ADR-001 (hexagonal), G3 (parsers) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/parsers/` (nuevo: `pdf_parser.py`, `docx_parser.py`, `txt_parser.py`, `parser_factory.py`) |
| Depende de | B3.0 (gate) |
| Habilita | B3.7 (ingestion pipeline usa parsers) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_text_parsers.py -v --tb=short` con archivos fixture en `tests/fixtures/` |

### Metadatos heredados de `web-source-upload-and-delete`

| Field | Value |
|---|---|
| Capability | `text-parsers` |
| Base spec | `openspec/changes/bloque-3-api-ingesta/specs/text-parsers/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` — corrections table, D3, "Named authorities" |

### Metadata inherited from `ingest-xlsx-source-type`

| Field | Value |
|---|---|
| Capability | `text-parsers` |
| Base spec | `openspec/changes/web-source-upload-and-delete/specs/text-parsers/spec.md` |
| Change | `ingest-xlsx-source-type` |
| Design ref | `design.md` revision 3 (post-M7); D-P1 (header heuristic), D-P2 (formula retry), D-P4 (all-empty workbook), D-P5 (sheet-name prefix), D-P6 (empty-cell skip), D-P7 (date/datetime rendering) |
| Review ref | `reviews/ledger.md` — full 4R, 3 BLOCKER + 4 CRITICAL findings, all fixed; scoped fix-delta validator returned `approve`; no content-bound `receipt.json` exists (orchestrated review, not native tooling) |
| Companion capability spec | `openspec/specs/xlsx-ingestion-memory-bound/spec.md` (new capability, created at archive) |
| Dev validation (post-merge, in `dev`) | C1 row projection validated against real data (query for `Registro 1800036901`'s `Saldo` returned the exact spreadsheet value, `-1039568088.52`, confidence 0.98); D-P1 header-row heuristic validated on real data (a summary query enumerated real column names, not the `_column_letter` fallback); D-P7 date rendering validated (`14/08/2026`, no `00:00:00` suffix); D-P4 all-empty-workbook path remains NOT validated (no empty workbook tested in dev) |

---

## Nota de testing (Strict TDD) — heredada de `bloque-3-api-ingesta`

Tests son **unit** con archivos fixture reales (no mocks). Los fixtures DEBEN existir en `apps/backend/tests/fixtures/`:
- `sample.pdf` — PDF con texto extraíble (mínimo 3 párrafos)
- `sample_no_text.pdf` — PDF escaneado/imagen (sin texto extraíble)
- `sample.docx` — DOCX con texto en párrafos y tabla
- `sample_empty.docx` — DOCX sin texto
- `sample_utf8.txt` — TXT en UTF-8
- `sample_latin1.txt` — TXT en Latin-1 (para testear charset-normalizer)

Los tests DEBEN escribirse ANTES de los parsers. El test `test_pdf_parser_returns_text` FALLA (RED) porque el parser no existe aún; se crea el parser y pasa (GREEN).

Runner: `uv run pytest apps/backend/tests/unit/test_text_parsers.py -v --tb=short`

---

## Requirements

### Requirement: interfaz-parser-por-tipo

MUST existir una interfaz/ABC `Parser` con un método `parse(raw: bytes) -> str`. MUST existir una `ParserFactory` (o función factory) que, dado un `content_type` o extensión de archivo, retorna el parser correcto. Los parsers concretos MUST NO exportar las librerías (`pypdf`, `python-docx`, `charset-normalizer`) fuera de su propio módulo.

> **Reconciliado con el código (Fase 7):** el parámetro del método es `raw` (no `data`, como decían los scenarios de abajo — coincide con design §7.2). Nombres reales implementados: `PDFParser`/`DOCXParser`/`TXTParser`, `ParserFactory.get_parser(content_type)`, `ParseError` (en `base.py`), `UnsupportedFormatError` (en `parser_factory.py`). Las libs vendor (`pypdf`/`docx`/`charset_normalizer`) están en `forbidden_modules` de import-linter (barrier hexagonal). DEUDA documentada para revisión: el `DOCXParser` extrae solo párrafos (no celdas de tabla — el fixture incluye una tabla que no se ingiere); decidir si las tablas entran en scope o se quita la tabla del fixture.

#### Scenario: ParserFactory retorna PDFParser para content_type application/pdf

- **GIVEN** `ParserFactory`
- **WHEN** se solicita `factory.get_parser("application/pdf")`
- **THEN** retorna una instancia de `PDFParser`
- _Verificación pytest:_ `test_factory_returns_pdf_parser_for_pdf_content_type`

#### Scenario: ParserFactory retorna DOCXParser para content_type docx

- **GIVEN** `ParserFactory`
- **WHEN** se solicita `factory.get_parser("application/vnd.openxmlformats-officedocument.wordprocessingml.document")`
- **THEN** retorna una instancia de `DOCXParser`
- _Verificación pytest:_ `test_factory_returns_docx_parser_for_docx_content_type`

#### Scenario: ParserFactory retorna TXTParser para content_type text/plain

- **GIVEN** `ParserFactory`
- **WHEN** se solicita `factory.get_parser("text/plain")`
- **THEN** retorna una instancia de `TXTParser`
- _Verificación pytest:_ `test_factory_returns_txt_parser_for_text_plain`

#### Scenario: ParserFactory lanza UnsupportedFormatError para tipo no soportado

- **GIVEN** `ParserFactory`
- **WHEN** se solicita `factory.get_parser("audio/mpeg")` (formato no soportado en B3)
- **THEN** se lanza `UnsupportedFormatError` con mensaje claro
- _Verificación pytest:_ `test_factory_raises_unsupported_format_for_audio`

---

### Requirement: pdf-parser

`PDFParser` MUST extraer texto de archivos PDF con texto embebido usando `pypdf`. MUST retornar el texto concatenado de todas las páginas, separado por saltos de línea. Si el PDF no tiene texto extraíble, MUST retornar `""` (no lanzar excepción). Si el PDF está corrupto o no es un PDF válido, MUST lanzar `ParseError`.

#### Scenario: PDFParser extrae texto de PDF con contenido

- **GIVEN** `sample.pdf` (fixture con texto conocido en 3 párrafos)
- **WHEN** `pdf_parser.parse(data=open("sample.pdf", "rb").read())`
- **THEN** retorna un string no vacío que contiene el texto de los párrafos
- _Verificación pytest:_ `test_pdf_parser_returns_text_from_sample_pdf` — assert `len(text) > 0`; assert texto conocido presente

#### Scenario: PDFParser retorna string vacío para PDF sin texto

- **GIVEN** `sample_no_text.pdf` (fixture imagen escaneada)
- **WHEN** `pdf_parser.parse(data=...)`
- **THEN** retorna `""` (sin lanzar excepción)
- _Verificación pytest:_ `test_pdf_parser_returns_empty_string_for_scanned_pdf`

#### Scenario: PDFParser lanza ParseError para bytes inválidos

- **GIVEN** `data = b"not a pdf at all"`
- **WHEN** `pdf_parser.parse(data=data)`
- **THEN** se lanza `ParseError` con mensaje que menciona el tipo de documento
- _Verificación pytest:_ `test_pdf_parser_raises_parse_error_for_invalid_bytes`

---

### Requirement: docx-parser

`DOCXParser` MUST extraer texto de archivos DOCX usando `python-docx`. MUST retornar el texto de todos los párrafos concatenados. Si el DOCX no tiene párrafos con texto, MUST retornar `""`. Si el archivo no es un DOCX válido, MUST lanzar `ParseError`.

#### Scenario: DOCXParser extrae texto de DOCX con contenido

- **GIVEN** `sample.docx` (fixture con párrafos y tabla)
- **WHEN** `docx_parser.parse(data=...)`
- **THEN** retorna un string no vacío con el texto de los párrafos
- _Verificación pytest:_ `test_docx_parser_returns_text_from_sample_docx`

#### Scenario: DOCXParser retorna string vacío para DOCX sin texto

- **GIVEN** `sample_empty.docx` (fixture sin párrafos con texto)
- **WHEN** `docx_parser.parse(data=...)`
- **THEN** retorna `""`
- _Verificación pytest:_ `test_docx_parser_returns_empty_for_empty_docx`

#### Scenario: DOCXParser lanza ParseError para bytes no-DOCX

- **GIVEN** `data = b"not a docx"`
- **WHEN** `docx_parser.parse(data=data)`
- **THEN** se lanza `ParseError`
- _Verificación pytest:_ `test_docx_parser_raises_parse_error_for_invalid_bytes`

---

### Requirement: txt-parser

`TXTParser` MUST leer archivos de texto plano y detectar el encoding con `charset-normalizer`. MUST retornar el texto decodificado como string. Si el encoding no puede determinarse con confianza mínima (configurable), MUST retornar el texto con decodificación best-effort (UTF-8 fallback, reemplazando caracteres inválidos). NO lanzar excepción por encoding incorrecto.

#### Scenario: TXTParser lee archivo UTF-8 correctamente

- **GIVEN** `sample_utf8.txt` (fixture en UTF-8)
- **WHEN** `txt_parser.parse(data=...)`
- **THEN** retorna el texto decodificado correctamente (sin caracteres `�`)
- _Verificación pytest:_ `test_txt_parser_reads_utf8_correctly`

#### Scenario: TXTParser detecta y lee archivo Latin-1

- **GIVEN** `sample_latin1.txt` (fixture en Latin-1 con caracteres como `ñ`, `é`)
- **WHEN** `txt_parser.parse(data=...)`
- **THEN** retorna el texto con los caracteres especiales correctamente decodificados
- _Verificación pytest:_ `test_txt_parser_detects_latin1_and_decodes_correctly` — assert `"ñ" in text` o equivalente

#### Scenario: TXTParser con bytes no decodificables retorna best-effort sin excepción

- **GIVEN** bytes que no corresponden a ningún encoding conocido con confianza alta
- **WHEN** `txt_parser.parse(data=...)`
- **THEN** retorna un string (puede contener `�` como replacement) sin lanzar excepción
- _Verificación pytest:_ `test_txt_parser_handles_undecodable_bytes_without_exception`

---

### Requirement: registry-enumeration-is-the-single-source-of-truth

`ParserFactory` MUST expose a `list_supported_types()` enumeration derived from its own format registry, and the "unsupported format" error's message MUST be built from that same registry rather than a hardcoded list of MIME types. This enumeration MUST be the sole authority the formats endpoint and the upload endpoint's 415 check rely on — no other list of supported formats MUST exist anywhere else in the codebase.

#### Scenario: enumeration reflects exactly the registered formats

- GIVEN the current parser registry
- WHEN `list_supported_types()` is called
- THEN it returns exactly the registry's keys, sorted, with no omissions or additions

#### Scenario: the unsupported-format error message matches the registry, not a hardcoded list

- GIVEN an unsupported `content_type`
- WHEN a parser lookup fails
- THEN the raised error's message lists exactly the registry's current keys

---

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

---

## RESTAURADO AL ARCHIVAR

**Nada.** Los tres deltas de esta capability son puramente aditivos (`ADDED`); ningún requirement
fue sobrescrito ni condensado. El merge es la concatenación literal de los 6 requirements en orden
de cadena. El único cambio de texto respecto al delta original de `ingest-xlsx-source-type` es la
actualización del tag de la escena del header-row heuristic (ver Observaciones, punto 3) — no es
una restauración, es una actualización de estado registrada explícitamente.

---

## Observaciones registradas al archivar

> **1. `registry-enumeration-is-the-single-source-of-truth` ENDURECE `interfaz-parser-por-tipo` sin modificarlo.**
>
> `web-source-upload-and-delete` no declara este requirement como `MODIFIED` sobre
> `interfaz-parser-por-tipo`, pero le agrega una obligación que lo alcanza: el mensaje del
> `UnsupportedFormatError` que la base especifica solamente como *"mensaje claro"*
> (`openspec/changes/bloque-3-api-ingesta/specs/text-parsers/spec.md:36-68`, scenario
> `test_factory_raises_unsupported_format_for_audio`) ahora **DEBE** construirse desde el registry,
> y **ninguna otra lista de formatos soportados puede existir en el codebase**
> (`openspec/changes/web-source-upload-and-delete/specs/text-parsers/spec.md:12-14`).
>
> Los dos requirements coexisten sin contradicción — el segundo es estrictamente más restrictivo.
> Se registra la relación para que el lector no interprete el "mensaje claro" de la base como
> licencia para hardcodear MIME types.

> **2. Estilo de verificación de tests entre cadenas.**
>
> Los 4 requirements de `bloque-3-api-ingesta` mapean cada scenario a un test nombrado con líneas
> `_Verificación pytest:_` (regla `openspec/config.yaml:47`). El requirement de agosto usa
> Given/When/Then sin nombrar el test: el mapeo a caso de prueba queda al nivel del scenario. Se
> preserva tal como fue redactado — **no se inventan nombres de test al archivar**. Ninguna línea
> `_Verificación_` existente fue eliminada en el merge. `xlsx-parser` sigue el mismo estilo
> Given/When/Then que `registry-enumeration-is-the-single-source-of-truth`, sin nombres de test en
> el requirement — la trazabilidad a tests concretos vive en `reviews/verify.md` del cambio
> archivado, no en esta spec.

> **3. Estado de las dos escenas etiquetadas como working assumption en `xlsx-parser`, actualizado al archivar.**
>
> El delta de `ingest-xlsx-source-type` etiquetó dos scenarios como "working assumption ... not
> user-confirmed" (proposal open questions 1 y 4). Al archivar, con el cambio ya mergeado y
> validado en `dev` con datos reales:
>
> - **Header-row heuristic (OQ-1):** una consulta de resumen post-merge en `dev` enumeró los
>   nombres de columna reales del workbook en su respuesta, no el fallback `_column_letter`,
>   confirmando que la heurística disparó correctamente contra datos reales. El tag del scenario
>   se actualizó a *"validated by dev evidence on real data ... not a formal user-confirmed
>   product decision"* — se registra la evidencia sin promoverla silenciosamente a una decisión de
>   producto confirmada por el usuario, que sigue sin existir para esta heurística.
> - **All-empty workbook → `no_text_extracted` (OQ-4):** ningún workbook completamente vacío fue
>   ejercitado en `dev`. Su tag permanece **sin cambios** — sigue siendo un working assumption no
>   confirmado.
>
> Adicionalmente, la fila C1 (proyección por fila con columna correcta entre múltiples columnas
> numéricas hermanas) y el rendering de fechas (D-P7, sin sufijo `00:00:00`) fueron validados con
> datos reales en `dev`, aunque el delta original no los había etiquetado como working assumptions
> — se documentan en la tabla de metadata de arriba, no como cambios de tag.
