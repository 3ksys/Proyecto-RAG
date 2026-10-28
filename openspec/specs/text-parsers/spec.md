# Spec: text-parsers

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de cuatro cambios,
> aplicados en este orden:
>
> ```
> bloque-3-api-ingesta  →  web-source-upload-and-delete  →  ingest-xlsx-source-type  →  ingest-csv-source-type
> ```
>
> Los cuatro deltas son **puramente aditivos** (`ADDED`): no hay bloques `MODIFIED` ni `REMOVED`, por
> lo que no hubo ninguna resolución destructiva. El texto de cada requirement se transcribe
> **verbatim** desde su delta de origen, incluidos el blockquote de reconciliación y todas las
> líneas `_Verificación pytest:_`.
>
> El delta de `bloque-3-api-ingesta` está en español; los de `web-source-upload-and-delete`,
> `ingest-xlsx-source-type` e `ingest-csv-source-type` en inglés. Se preserva el idioma original de
> cada uno — no se traduce nada al mergear.
>
> **`ingest-csv-source-type` — nota de corrección post-review, no de archivo.** El delta de este
> cambio fue CORREGIDO antes de este merge, no en él: la redacción original del requirement
> `csv-parser` (etapa de propuesta) mandaba (`MUST`) detectar el delimitador vía `csv.Sniffer`.
> Una remediación de revisión posterior a apply removió `csv.Sniffer` de la implementación por ser
> un vector de agotamiento de recursos confirmado por ejecución (13.7-15.3 s de tiempo síncrono de
> worker medido desde una carga crafted de 64 KiB, en un worker con `max_jobs=1`, donde las
> secciones síncronas anulan `job_timeout` según la documentación del repo). El validador de
> fix-delta escaló precisamente porque ese delta sin corregir habría sido mergeado verbatim en
> este archivo, dejando una obligación normativa durable que exige la API que el propio fix de
> seguridad eliminó. El texto que se mergea abajo es la versión CORREGIDA: `MUST NOT` usar
> `csv.Sniffer`, con el motivo medido, y conteo de candidatos como reemplazo. Ver Observaciones,
> punto 4.
>
> **Modificado por `extraccion-pdf-letras-separadas`** (carril Medio, archivado el 2026-10-08). **Modifico 1**: `pdf-parser` (reemplazo del bloque entero: re-une las líneas letra-espaciadas que pypdf emite en plantillas Canva — más de 5 tokens y más de 0,7 de tokens de una letra alfabética —, deja byte-idéntica toda otra línea, y el predicado tiene una única definición que reutiliza `pdf-letter-spaced-reingest`). 0 ADDED, 0 REMOVED, 0 RENAMED.
> Delta de origen: `openspec/changes/archive/2026-10-08-extraccion-pdf-letras-separadas/specs/text-parsers/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-08-extraccion-pdf-letras-separadas/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/extraccion-pdf-letras-separadas/archive-report` (Engram).
> Sin marcas "a crear": los 10 verificadores del bloque existen.
>
> **Modificado por `predicado-letras-un-caracter`** (carril Chico, 2026-10-08; MODIFIED aplicado al canónico durante el apply porque el test renombrado dejaba una cita colgada). **Modifico 1**: `pdf-parser` (reemplazo del bloque entero: el predicado pasa a ser la unión de la regla alfabética anterior, entera, y una regla nueva de tokens de **un carácter** —letra, dígito o puntuación— con piso de más de 5 tokens de una letra; cierra `SCOPED-001` de `extraccion-pdf-letras-separadas`). 0 ADDED, 0 REMOVED, 0 RENAMED.
> Delta de origen: `openspec/changes/archive/2026-10-08-predicado-letras-un-caracter/specs/text-parsers/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-08-predicado-letras-un-caracter/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/predicado-letras-un-caracter/archive-report` (Engram).
>
> **Modificado por `ingesta-pptx`** (carril Medio, archivado el 2026-10-27). **Agregó 3**: `pptx-parser`, `pptx-projection-bounds`, `pptx-format-registration` (extractor PPTX escrito a mano con `zipfile` + `defusedxml`, sin dependencias nuevas; acotamiento en tres capas, incluida la forma de los nombres XML de RISK-001 y la regla del byte NUL de SCOPED-001; solo se registra el MIME de `.pptx`). 0 MODIFIED, 0 REMOVED, 0 RENAMED. Se transcriben verbatim al final de `## Requirements`.
> Delta de origen: `openspec/changes/archive/2026-10-27-ingesta-pptx/specs/text-parsers/spec.md`. Evidencia, review (espejo `openspec/changes/archive/2026-10-27-ingesta-pptx/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/ingesta-pptx/archive-report` (Engram).
>
> **Modified by `xlsx-forma-nombres`** (Medio lane, archived 2026-10-28). **Modified 1**: `xlsx-parser` (whole block replaced; only the first paragraph changes: the workbook is opened through the same three steps as `openpyxl.load_workbook` over a guarded zip archive, and the parser MUST NOT call `openpyxl.load_workbook` itself; the reconciliation note and every scenario are carried over unchanged).
> Source delta: `openspec/changes/archive/2026-10-28-xlsx-forma-nombres/specs/text-parsers/spec.md`. Review mirror `openspec/changes/archive/2026-10-28-xlsx-forma-nombres/reviews/ledger.md` (no native receipt).
>
> **Modified by `ingesta-xls`** (Medio lane, archived 2026-10-28). **Added 2**: `xls-parser`, `xls-format-registration` (legacy Excel `.xls` read with `xlrd==2.0.2` and projected in the XLSX C1 format byte for byte; OLE2 magic-byte gate; `application/vnd.ms-excel` registered with `.xls`/`.xlt`, its own 12 MiB cap and the tabular classification). 0 MODIFIED, 0 REMOVED, 0 RENAMED. Appended at the end of `## Requirements` with two archive-time corrections to `xls-parser`, both checked against `xls_parser.py` at `abe852c6`: the step list is renumbered to the code's order (optimize guard → magic gate → record budget, hardened open and sheet-count cap → projection), where the delta left the open as an unnumbered line inside step 2; and the SST note now says that a unique count of 2^31 − 1 raises `AssertionError` (2^31 raises `IndexError`, measured at archive).
> Source delta: `openspec/changes/archive/2026-10-28-ingesta-xls/specs/text-parsers/spec.md`. Companion capability `openspec/specs/xls-ingestion-memory-bound/spec.md` (new). Review mirror `openspec/changes/archive/2026-10-28-ingesta-xls/reviews/ledger.md` (no native receipt).

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Requirements aportados |
|---|---|---|---|
| `bloque-3-api-ingesta` | base | §What Changes §8; §Decisiones G3; §Riesgos R5 | 4 (`ADDED`) |
| `web-source-upload-and-delete` | 2.º | `design.md` — corrections table, D3, "Named authorities" | 1 (`ADDED`) |
| `ingest-xlsx-source-type` | 3.º | `proposal.md`; `design.md` D-P1/D-P2/D-P4/D-P5/D-P6/D-P7; `reviews/ledger.md` (CRITICAL-2/RELI-001-lineage) | 1 (`ADDED`) |
| `ingest-csv-source-type` | 4.º | `proposal.md`; `design.md` (D1-D10); `apply-progress.md` (review-risk remediation: RISK-001/RISK-002/RISK-003; scoped-fix-validator rounds SCOPED-001/002/003) | 2 (`ADDED`) |
| | | **Total** | **8 requirements** |

### Mapa requirement → origen

| # | Requirement | Aportado por | Origen (`file:line`) |
|---|---|---|---|
| 1 | `interfaz-parser-por-tipo` | `bloque-3-api-ingesta` | `openspec/changes/bloque-3-api-ingesta/specs/text-parsers/spec.md:36` |
| 2 | `pdf-parser` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/text-parsers/spec.md:72` |
| 3 | `docx-parser` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/text-parsers/spec.md:99` |
| 4 | `txt-parser` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/text-parsers/spec.md:126` |
| 5 | `registry-enumeration-is-the-single-source-of-truth` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/text-parsers/spec.md:12` |
| 6 | `xlsx-parser` | `ingest-xlsx-source-type` | `.../ingest-xlsx-source-type/specs/text-parsers/spec.md:5` |
| 7 | `csv-parser` | `ingest-csv-source-type` | `.../ingest-csv-source-type/specs/text-parsers/spec.md:11` |
| 8 | `csv-projection-bounds` | `ingest-csv-source-type` | `.../ingest-csv-source-type/specs/text-parsers/spec.md:101` |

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

### Metadata inherited from `ingest-csv-source-type`

| Field | Value |
|---|---|
| Capability | `text-parsers` |
| Base spec | `openspec/changes/ingest-xlsx-source-type/specs/text-parsers/spec.md` |
| Change | `ingest-csv-source-type` |
| Design ref | `design.md` — ten ADRs: D1 (distinct `RowProjectionBudget` naming from `xlsx_bounds.ProjectionBudget`), D2 (per-row width cap only, no cumulative cell counter), D3 (delimiter detection by closed-candidate-set counting, replacing `csv.Sniffer`), D4 (single-column hard `ParseError`), D5 (header by type inference, >=1 mismatch column), D6 (per-fragment output charge), D7 (`csv.field_size_limit` set once at module import — process-global and mutable), D8 (whole-decode-then-stream, explicit `del text`), D9 (`ParseError`-only exception mapping), D10 (no new tenant-scoped surface) |
| Review ref | Single `review-risk` lens (MEDIUM pre-classification at design time; a review-tier exception was recorded — the change crossed the 400 authored-production-line budget that ordinarily escalates to full 4R, and ran ONE lens instead, per the user's standing speed-over-depth directive; `size:exception` also recorded for the line count itself). The lens found 2 CRITICAL + 1 WARNING, all corroborated by the reviewer's own execution and independently re-verified by the orchestrator: (1) `charge_output` charged UTF-8-encoded bytes while CPython retains PEP 393 UCS-4 `str` bytes for any string containing an astral character — measured exactly 4.00x, so a 36 MiB cap permitted ~144 MiB resident; (2) `csv.Sniffer`'s regex heuristic backtracks catastrophically on crafted input — measured 13.7-15.3 s of synchronous worker time from a 64 KiB upload on a `max_jobs=1` worker, a confirmed resource-exhaustion vector, fixed by removing `csv.Sniffer` entirely in favor of closed-candidate-set counting. The scoped fix-delta validator escalated TWICE within the same correction transaction, both resolved under explicit maintainer authorization: first because the Sniffer replacement's first draft rejected valid semicolon-delimited CSVs containing a multi-line quoted cell (the exact es-AR Excel population this change targets) by splitting on physical rather than logical lines; second because this very spec file's original delta text still mandated `csv.Sniffer` via `MUST`, which — left unmerged verbatim — would have archived a durable normative requirement for the exact API the security fix removed. No content-bound `receipt.json` exists; the lens was orchestrated directly, not via native review tooling — no receipt validation, no durable receipt reuse. Reliability, resilience, and readability lenses were never run (the single-lens exception covered risk only). |
| Ceiling (declared, NOT measured) | 300 MiB ceiling, two-branch `max()`: Branch A (wide-row-dominated) 166.0 MiB; Branch B (output-accumulation-dominated) 253.1 MiB in isolation (15.6% margin) — corrected post-apply from `csv_max_output_bytes` 37,748,736 B (36 MiB) to 75,497,472 B (72 MiB) after the RISK-001/RISK-002 remediation; do not cite the original 36 MiB / 13.7%-margin figure as current. A later joint-shape analysis (SCOPED-002, disclosed not re-derived) showed Branch B's real worst case under its own combined shape reaches ~269 MiB, ~10.3% margin rather than the isolated 15.6% figure — still under 300 MiB, deliberately not re-derived into a new cap. |
| Companion capability spec | None — the proposal explicitly declined a dedicated `csv-ingestion-memory-bound` capability; CSV's caps are parse-loop parameters folded entirely into `csv-projection-bounds` below, not a format-specific pre-parse layer. |
| Dev validation (post-merge, in `dev`) | Source `Liquidaciones en tramite cuenta 303` ingested Manual/Completado, 77 chunks. A targeted lookup returned `-3680958.16`, exactly correct, plus the right fecha/tipo/número/detalle/comprador from the same row, CSV cited. Stronger than it looks: in that row `Acumulado` and `Imp.Origen` held the SAME value, so the model had to discriminate by LABEL, not by number — validating the C1 column-name-locality design choice against real data. Accents survived end to end ("Deducción Comercial"). Only 1 of 10 retrieved fragments came from the CSV, and it was enough, because each C1 row is self-describing; under the rejected C3 passthrough alternative that fragment would have been bare values and the answer impossible. |
| Open items NOT resolved by archive | Ranking/retrieval quality is the weakest layer (badge 0.50 with 9/10 fragments from irrelevant sources on the dev validation query — the answer was right because one fragment was self-sufficient, not because search worked; the collision is genuine, not spurious, since the XLSX sibling source really does contain overlapping `Liquidación`/`303 FACTURA` terms). A guard coverage gap exists for ordering/extremum questions ("el primer registro" returned "no hay información suficiente" at 0.50) — such questions need all rows exactly as a total does, but the intent classifier marks them `query`, not `aggregate`, so the aggregation guard does not decline them; a fix is plausibly small but must be weighed against the guard's deliberate query-biased tiebreak. Two projection-quality items: an empty column NAME renders as a bare column-letter label (`L: ARS`), and an empty CELL is omitted entirely rather than rendered as an explicit absence (decision D-P6, not user-confirmed, arguably wrong for accounting data). SCOPED-002 (see Ceiling row above) was disclosed, not re-derived. |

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

Sobre el texto de cada página, `PDFParser` MUST re-unir las líneas **letra-espaciadas** y MUST dejar byte-idéntica toda otra línea:

| Término | Definición normativa |
|---|---|
| token | segmento no vacío de la línea al partir por espacios (U+0020) |
| token de un carácter | token de longitud 1, sea letra, dígito o puntuación (`ó`, `9`, `%`, `:` cuentan) |
| token de una letra | token de un carácter cuyo carácter es alfabético Unicode (`ó` cuenta; `9`, `%`, `-` NO) |
| regla alfabética | (tokens de una letra / **todos** los tokens) **> 0,7** — la regla anterior, entera |
| regla de un carácter | (tokens de un carácter / **todos** los tokens) **> 0,7** Y cantidad de tokens de una letra **> 5** |
| línea letra-espaciada | cantidad de tokens **> 5** Y (regla alfabética **O** regla de un carácter) |
| re-unión | la línea se parte por corridas de 2+ espacios; dentro de cada segmento se eliminan los espacios simples; los segmentos se unen con UN espacio |

Los tres umbrales MUST ser constantes con nombre. El predicado "línea letra-espaciada" MUST tener una única definición, reutilizada por la capability `pdf-letter-spaced-reingest`. Límites conocidos y aceptados: (1) dos títulos adyacentes separados por un solo espacio se fusionan (1 de 257 tokens en el PDF real); (2) por la regla de un carácter, una línea de tokens de un carácter alternados con más de 5 letras y proporción alfabética ≤ 0,7, que NO está letra-espaciada, se fusiona: una enumeración `a ) b ) c ) d ) e ) f )` → `a)b)c)d)e)f)`, una clave de respuestas `1 A 2 B 3 C 4 D 5 E 6 F` → `1A2B3C4D5E6F`, una fórmula espaciada `x = a + b - c * d / e ^ f` → `x=a+b-c*d/e^f`; todo lo que re-une la regla alfabética se conserva; (3) una línea cuya proporción de tokens de un carácter es ≤ 0,7 pero que contiene **más de 5 tokens de una letra seguidos** —un rótulo letra-espaciado seguido de palabras normales en la misma línea, p. ej. `N o m b r e  Juan Pérez Gómez` (9 tokens, 6 de un carácter: 0,67)— no se re-une, y la reingesta la sigue viendo como corrida (`STILL_SPACED`); el remedio es `--exclude-source-id`.
(Previously: el predicado era solo la regla alfabética —hoy una de las dos ramas de la unión—, con dígitos y puntuación solo en el denominador; una línea letra-espaciada con dígitos o puntuación —`T e l é f o n o :  5 5 1 2 3 4 5 6 7 8`, 0,42; la cabecera de fecha, 0,6875— quedaba sin re-unir.)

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

#### Scenario: PDF letra-espaciado se re-une conservando los límites de palabra

- **GIVEN** un PDF sintético construido en memoria en el test (nunca un PDF real de usuario) cuya extracción con pypdf produce `y  r e a l i z o  e l  a n a l i s i s` — verificado por extracción, y RED contra el código sin el arreglo
- **WHEN** `pdf_parser.parse(raw)`
- **THEN** el texto contiene `y realizo el analisis`
- _Verificación pytest:_ `test_pdf_parser_rejoins_letter_spaced_line_keeping_word_boundaries`

#### Scenario: letras acentuadas cuentan como letras

- **GIVEN** la línea `y  r e a l i z ó  e l  a n á l i s i s`
- **WHEN** se aplica la re-unión
- **THEN** produce `y realizó el análisis`
- _Verificación pytest:_ `test_rejoin_counts_accented_letters_as_letters`

#### Scenario: línea normal con palabras de una letra queda intacta

- **GIVEN** la línea `Juan y a veces Ana o Luis van a la oficina`
- **WHEN** se aplica la re-unión
- **THEN** la línea es byte-idéntica (proporción de un carácter 4/11 ≤ 0,7)
- _Verificación pytest:_ `test_rejoin_leaves_normal_spanish_line_with_single_letter_words_untouched`

#### Scenario: prosa sana con proporción baja queda intacta

- **GIVEN** una línea de prosa de 8 tokens con uno solo de un carácter (0,125, el orden de la proporción medida en el PDF sano)
- **WHEN** se aplica la re-unión
- **THEN** la línea es byte-idéntica
- _Verificación pytest:_ `test_rejoin_leaves_healthy_prose_with_low_single_character_ratio_untouched`

#### Scenario: el umbral de proporción es estricto

- **GIVEN** una línea de 10 tokens con exactamente 7 de una letra (y 7 de un carácter: 0,7 en las dos reglas)
- **WHEN** se aplica la re-unión
- **THEN** la línea es byte-idéntica
- _Verificación pytest:_ `test_rejoin_ratio_threshold_is_strict`

#### Scenario: el piso de tokens es estricto

- **GIVEN** `a b c d e` (5 tokens, 5 letras) y `a b c d e :` (6 tokens, 5 letras: 0,83); con 5 letras solo la regla alfabética puede decidirlas
- **WHEN** se aplica la re-unión
- **THEN** la primera es byte-idéntica; la segunda produce `abcde:`, y `a b c d e f` produce `abcdef`
- _Verificación pytest:_ `test_rejoin_token_floor_is_strict_for_lines_with_five_letters`

#### Scenario: los rótulos de 5 letras que re-une la regla alfabética se conservan

- **GIVEN** `F e c h a :`, `F i r m a :` (6 tokens, 5 letras: 0,83) y `T o t a l :  $1.500` (7 tokens, 5 letras: 0,71)
- **WHEN** se aplica la re-unión
- **THEN** producen `Fecha:`, `Firma:` y `Total: $1.500` (la regla de un carácter sola los dejaba sin re-unir)
- _Verificación pytest:_ `test_rejoin_keeps_rejoining_five_letter_labels_of_the_alphabetic_ratio_rule`

#### Scenario: página mixta — solo cambian las líneas letra-espaciadas

- **GIVEN** una página con una línea normal, una letra-espaciada y otra normal
- **WHEN** se aplica la re-unión
- **THEN** solo la letra-espaciada cambia; saltos de línea y demás líneas byte-idénticos
- _Verificación pytest:_ `test_rejoin_changes_only_letter_spaced_lines_in_mixed_page`

#### Scenario: dígitos y puntuación cuentan como tokens de un carácter

- **GIVEN** `R e s u l t a d o  9 9 %` (12/12 de un carácter, 9 letras), la cabecera de fecha `F e c h a :  A g o s t o  2 0 2 6` (16/16, 11 letras; con la regla anterior 0,6875) y `T e l é f o n o :  5 5 1 2 3 4 5 6 7 8` (19/19, 8 letras; con la regla anterior 0,42)
- **WHEN** se aplica la re-unión
- **THEN** producen `Resultado 99%`, `Fecha: Agosto 2026` (el `:` queda pegado a la palabra) y `Teléfono: 5512345678`
- _Verificación pytest:_ `test_rejoin_counts_digits_and_punctuation_as_single_characters`

#### Scenario: una línea de un carácter sin más de 5 letras ni proporción alfabética > 0,7 queda intacta

- **GIVEN** la fila de tabla solo de dígitos `1 2 3 4 5 6 7 8`, la enumeración `a ) b ) c ) d ) e )` (10/10 de un carácter, 5 letras, alfabética 0,5) y `a b c d e 1 2 %` (8/8, 5 letras, alfabética 0,625)
- **WHEN** se aplica la re-unión
- **THEN** las tres son byte-idénticas; con 6 letras, `a ) b ) c ) d ) e ) f )` produce `a)b)c)d)e)f)` (el piso de letras es estricto)
- _Verificación pytest:_ `test_rejoin_requires_more_than_five_single_letters`

#### Scenario: la cabecera de fecha re-unida ya no dispara la corrida de la reingesta

- **GIVEN** la cabecera de fecha `F e c h a :  A g o s t o  2 0 2 6`, que `has_letter_spaced_run` (capability `pdf-letter-spaced-reingest`, sin cambios) marca como corrida
- **WHEN** se le aplica `rejoin_letter_spaced_lines`
- **THEN** `has_letter_spaced_run` sobre el resultado es falso: la source converge a `OK` en la siguiente corrida
- _Verificación pytest:_ `test_rejoined_date_header_no_longer_has_a_letter_spaced_run`

#### Scenario: idempotencia

- **GIVEN** la página mixta del escenario anterior
- **WHEN** se aplica la re-unión dos veces
- **THEN** el resultado es igual a aplicarla una vez
- _Verificación pytest:_ `test_rejoin_is_idempotent`

---

### Requirement: docx-parser

`DOCXParser` MUST extraer texto de archivos DOCX usando `python-docx`. MUST retornar el texto de todos los párrafos concatenados. Si el DOCX no tiene párrafos con texto, MUST retornar `""`. Si el archivo no es un DOCX válido, MUST lanzar `ParseError`.

Before constructing `docx.Document(...)`, `DOCXParser` MUST pass the raw bytes through the shared decompression bound defined by capability `archive-decompression-bound` (identifier `RISK-002-CAP`). If the bound rejects the input, `DOCXParser` MUST raise `ParseError` and MUST NOT proceed to `docx.Document(...)`.
(Previously: `DOCXParser` called `docx.Document(...)` directly on raw bytes with no pre-validation of decompressed size.)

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

#### Scenario: a DOCX that crosses the decompression bound is rejected before python-docx runs

- GIVEN a DOCX fixture whose members, decompressed, cross the configured cumulative cap
- WHEN `DOCXParser.parse()` is called
- THEN it raises `ParseError` and `docx.Document(...)` is never reached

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

---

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

> **Reconciliado al archivar:** el delta original de este requirement (etapa de propuesta)
> mandaba detectar el delimitador vía `csv.Sniffer`. Una remediación de revisión posterior a
> apply removió `csv.Sniffer` de la implementación por ser un vector de agotamiento de recursos
> confirmado por ejecución (13.7-15.3 s de tiempo síncrono de worker medido desde una carga de
> 64 KiB, en un worker con `max_jobs=1`). El validador de fix-delta escaló porque este archivo de
> delta, sin corregir, habría sido mergeado verbatim en este archivo — grabando una obligación
> normativa durable para la API exacta que el fix de seguridad eliminó. El texto de arriba es la
> versión corregida (`MUST NOT` usar `csv.Sniffer`, conteo de candidatos como reemplazo),
> verificada contra `csv_parser.py` y `design.md` al momento de archivar.
>
> Adicionalmente, el umbral de detección de header implementado es ">= 1 columna con
> tipo-mismatch consistente", no "several columns" como dice el texto de arriba — `design.md` D5
> exige solo una columna así; dos hubieran rechazado falsamente la forma común
> `producto, categoria, precio`. Es un reforzamiento consistente con la intención del requirement,
> no una divergencia — transcrito de la propia nota de reconciliación de `design.md`/`tasks.md`.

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

> **Reconciliado al archivar:** la implementación (`csv_bounds.py`, task 2.7) carga el output
> POR FRAGMENTO renderizado, antes de cada `append`, no "por línea emitida" como dice el texto
> arriba — un reforzamiento estricto sobre el wording del requirement (design D6), no una
> divergencia: cargar por fragmento satisface "por línea" a fortiori porque una línea completa es
> la suma de sus fragmentos. Además, el nombre del `Settings` field para el cap de campo es
> `csv_max_field_chars` (caracteres), no "field bytes" — `csv.field_size_limit` de CPython cuenta
> caracteres, no bytes (design D7). Ninguna de las dos reconciliaciones cambia el comportamiento
> observable descrito arriba.
>
> **Valor de `csv_max_output_bytes` corregido post-apply:** 75,497,472 B (72 MiB), no
> 37,748,736 B (36 MiB) como se derivó originalmente — la corrección de RISK-001 (ver metadata de
> arriba) forzó recalcular el techo de 300 MiB con una carga 4x más alta por carácter retenido, y
> el cap subió para mantener el margen. No citar el valor original como vigente.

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

---

### Requirement: markdown-content-type-aliases-txt-parser

`ParserFactory` MUST resolve `text/markdown` to the same `TXTParser` class/instance it returns for `text/plain`. No dedicated markdown parser class MUST be introduced. Decoding, encoding detection, and output (including that markdown syntax such as `#`, `**`, and code fences is NOT stripped) MUST be identical between the two content types for the same bytes.

#### Scenario: ParserFactory returns TXTParser for text/markdown

- GIVEN `ParserFactory`
- WHEN `get_parser("text/markdown")` is called
- THEN it returns a `TXTParser` instance, the same class returned for `text/plain`

#### Scenario: markdown bytes parse identically regardless of declared content type

- GIVEN a `.md` fixture's raw bytes
- WHEN the bytes are parsed once via `get_parser("text/plain")` and once via `get_parser("text/markdown")`
- THEN both calls return the exact same string, with markdown syntax present verbatim

---

### Requirement: json-parser

`JSONParser` MUST flatten well-formed JSON into one `key.path: value` line per leaf: dot-separated key paths, dot-indexed arrays (`items.0.sku`, never bracket-indexed), no escaping — `{"a.b": 1}` and `{"a": {"b": 1}}` both render `a.b: 1`, an accepted, tested ambiguity, not a defect. Booleans MUST render as the JSON literals `true`/`false` (never Python's `True`/`False`), with the `bool` check performed BEFORE any numeric branch (`bool` is a subclass of `int` in Python). A root `null`, `{}`, or `[]` (no addressable leaves) MUST flatten to `""`, landing on the existing `no_text_extracted` classification. A `null` LEAF inside a structure (e.g. `{"status": null}`) MUST still emit its line. Nesting depth MUST be checked against the configured `json_max_depth` on entry to a container, before descending into its children, and MUST raise `ParseError` on the first container past that depth — never truncate. `parse()` MUST wrap `json.JSONDecodeError`, `UnicodeDecodeError`, `RecursionError`, and `ValueError` into `ParseError` — the last one covers CPython 3.12's int-string-digit-limit (`sys.set_int_max_str_digits`), which `json.loads` can raise as a bare `ValueError` for an oversized integer literal. No exception type other than `ParseError` MUST escape `parse()`, per the `Parser` ABC contract (`base.py`).

#### Scenario: booleans render as JSON literals, not Python repr

- GIVEN `{"active": true, "flag": false}`
- WHEN `JSONParser.parse()` runs
- THEN the output contains `active: true` and `flag: false`, never `True`/`False`

#### Scenario: key-path collision renders identically without escaping

- GIVEN two separate documents, `{"a.b": 1}` and `{"a": {"b": 1}}`
- WHEN each is parsed independently
- THEN both produce the identical line `a.b: 1`

#### Scenario: root null, empty object, and empty array all yield no text extracted

- GIVEN a JSON document whose root is `null`, `{}`, or `[]`
- WHEN it is parsed and ingested
- THEN the flattened text is `""` and the source ends in the existing `no_text_extracted` failure path

#### Scenario: an internal null leaf still emits its line

- GIVEN `{"status": null}`
- WHEN it is parsed
- THEN the output contains the line `status: null`

#### Scenario: nesting past the configured depth is a hard reject

- GIVEN a JSON document nested one level past `json_max_depth`
- WHEN it is parsed
- THEN `ParseError` is raised before any deeper descent is attempted

#### Scenario: an oversized integer literal raises ParseError, not a bare ValueError

- GIVEN a JSON document containing an integer literal built from 5,000 digits (`b"9" * 5000`), which makes `json.loads` raise a bare `ValueError` under CPython 3.12's int-string-digit limit
- WHEN `JSONParser.parse()` is called on it
- THEN `ParseError` is raised — no bare `ValueError` escapes `parse()`

### Requirement: json-format-registration

`_REGISTRY` and `_FORMAT_META` MUST gain an `application/json` entry in the same commit that removes the `test_application_json_is_not_registered` tripwire test — never in a separate commit, and never with the tripwire removed first. This keeps `list_supported_types()` and the `/formats` endpoint (`supported-formats-endpoint`, capability `api-endpoints`) correct by construction, with no source change required outside the registry itself.

#### Scenario: JSON registration and tripwire removal land atomically

- GIVEN the current parser registry without an `application/json` entry and the tripwire test asserting its absence
- WHEN the registry entry for `application/json` is added
- THEN `test_application_json_is_not_registered` is removed in that same commit, and `list_supported_types()` now includes `application/json`

### Requirement: pptx-parser

`PPTXParser` MUST parsear `application/vnd.openxmlformats-officedocument.presentationml.presentation`
sin ninguna biblioteca de PowerPoint: solo `zipfile` y `defusedxml`, y TODA lectura de XML del
paquete MUST pasar por `defusedxml` con DTD prohibido.

El orden de las diapositivas MUST salir de `p:sldIdLst` de `ppt/presentation.xml`, resolviendo cada
`r:id` contra `ppt/_rels/presentation.xml.rels` (rutas relativas resueltas contra el directorio de la
parte de origen, rutas absolutas contra la raíz del paquete). El nombre de archivo de una parte MUST
NOT usarse para ordenar. El número de diapositiva es la posición 1-based en `sldIdLst`. Las notas del
orador MUST leerse desde las relaciones de cada diapositiva, tipo `.../notesSlide`.

Una relación con `TargetMode="External"` MUST NOT seguirse nunca: si es la de una diapositiva, el
parseo falla con `ParseError`; si es de notas o un hipervínculo, se ignora. Un destino que resuelve
fuera de la raíz del paquete MUST fallar con `ParseError`. El parser MUST NOT abrir medios, objetos
OLE incrustados (`ppt/embeddings/`), `vbaProject.bin` ni partes de gráficos.

Las diapositivas ocultas (`show="0"`) MUST incluirse: su contenido sigue siendo conocimiento del
cliente aunque no se proyecte en la presentación.

Proyección, en orden de documento de `p:spTree`, recorriendo `p:grpSp` (y el primer `mc:Choice` de
un `mc:AlternateContent`):

- Una línea por diapositiva con texto: `Diapositiva {n} | Título: {título} | {texto} | {texto}.` El
  título es el primer placeholder `title` o `ctrTitle` con texto y va primero; cada párrafo no vacío
  de los demás cuadros de texto es un segmento. Los placeholders `sldNum`, `dt`, `ftr` y `hdr` de la
  diapositiva se omiten.
- Una línea por fila no vacía de cada `a:tbl`: `Diapositiva {n} | Tabla: {c1} | {c2} | {c3}.`
- Una línea de notas: `Diapositiva {n} | Notas: {párrafo} | {párrafo}.`, tomada SOLO del
  placeholder `body` de la parte de notas (nunca de la imagen de la diapositiva, el número, la fecha,
  el encabezado ni el pie).
- Cada línea MUST terminar en un carácter de fin de oración: se agrega `.` salvo que ya termine en
  `.`, `!` o `?`.

Una presentación sin texto extraíble MUST devolver `""` — el mismo contrato que DOCX y XLSX — para que
el worker la lleve al camino existente `no_text_extracted`. Bytes que no son un PPTX válido (zip
corrupto, parte faltante, XML mal formado, DTD o entidad) MUST producir `ParseError`, que es la única
excepción que `parse()` puede lanzar.

#### Scenario: título y cuerpo se proyectan en una línea autodescriptiva por diapositiva

- GIVEN una presentación de dos diapositivas con título y cuadros de texto
- WHEN `PPTXParser.parse()` corre
- THEN cada diapositiva produce `Diapositiva {n} | Título: ... | ... .`
- _Verificación pytest:_ `test_pptx_title_and_body_render_as_one_self_describing_line_per_slide`

#### Scenario: el placeholder ctrTitle cuenta como título

- GIVEN una portada cuyo título es un placeholder `ctrTitle`
- WHEN se parsea
- THEN la línea lo rotula `Título:`
- _Verificación pytest:_ `test_pptx_ctrtitle_placeholder_counts_as_title`

#### Scenario: una línea que ya termina en signo de fin de oración no recibe otro punto

- GIVEN un cuadro de texto que termina en `?`
- WHEN se parsea
- THEN la línea termina en `?`, sin `.` agregado
- _Verificación pytest:_ `test_pptx_line_already_ending_in_sentence_punctuation_gets_no_extra_period`

#### Scenario: el orden sale de sldIdLst y no de los nombres de archivo

- GIVEN tres diapositivas guardadas como `slide1..3.xml` cuyo `sldIdLst` las lista en orden 3, 1, 2
- WHEN se parsea
- THEN las líneas salen en el orden de `sldIdLst`, numeradas por su posición en él
- _Verificación pytest:_ `test_pptx_slides_follow_sldidlst_order_not_file_names`

#### Scenario: un nombre de archivo engañoso no altera el orden

- GIVEN la parte llamada `slide1.xml` es la SEGUNDA en `sldIdLst`
- WHEN se parsea
- THEN su contenido sale como `Diapositiva 2`
- _Verificación pytest:_ `test_pptx_slide_order_ignores_misleading_part_file_names`

#### Scenario: las formas agrupadas se extraen en orden de documento

- GIVEN una diapositiva con un grupo que anida otro grupo entre dos cuadros de texto
- WHEN se parsea
- THEN el texto de los grupos aparece entre los dos cuadros, en orden de documento
- _Verificación pytest:_ `test_pptx_grouped_shapes_are_extracted_in_document_order`

#### Scenario: una tabla produce una línea por fila con las celdas separadas

- GIVEN una tabla de tres filas, la última vacía
- WHEN se parsea
- THEN salen dos líneas `Diapositiva {n} | Tabla: c1 | c2 | c3.` y la fila vacía no produce línea
- _Verificación pytest:_ `test_pptx_table_renders_one_line_per_row_with_cells_joined`

#### Scenario: las notas salen solo del placeholder body

- GIVEN una parte de notas con imagen de diapositiva, cuerpo de dos párrafos y número de diapositiva
- WHEN se parsea
- THEN la línea `Notas:` lleva los dos párrafos y nunca el número
- _Verificación pytest:_ `test_pptx_speaker_notes_render_from_body_placeholder_only`

#### Scenario: una diapositiva oculta se incluye

- GIVEN una diapositiva con `show="0"`
- WHEN se parsea
- THEN su contenido aparece con su número de posición
- _Verificación pytest:_ `test_pptx_hidden_slide_is_included`

#### Scenario: los placeholders de número, fecha y pie se omiten

- GIVEN una diapositiva con placeholders `sldNum`, `dt` y `ftr` con texto, y un `body`
- WHEN se parsea
- THEN solo el título y el `body` llegan a la salida
- _Verificación pytest:_ `test_pptx_slide_number_date_and_footer_placeholders_are_skipped`

#### Scenario: imágenes e hipervínculos externos se ignoran sin error

- GIVEN una diapositiva con una imagen y una relación de hipervínculo externa
- WHEN se parsea
- THEN el parseo termina bien y la salida solo tiene el título
- _Verificación pytest:_ `test_pptx_pictures_and_external_hyperlinks_are_ignored_without_error`

#### Scenario: una presentación sin texto devuelve cadena vacía

- GIVEN una presentación cuyas diapositivas solo tienen una imagen y un cuadro vacío
- WHEN se parsea
- THEN el resultado es `""` y el worker la lleva a `no_text_extracted`
- _Verificación pytest:_ `test_pptx_empty_deck_returns_empty_string_for_no_text_extracted`

#### Scenario: bytes corruptos lanzan ParseError

- GIVEN bytes que no son un zip
- WHEN se parsean
- THEN se lanza `ParseError`
- _Verificación pytest:_ `test_pptx_corrupt_bytes_raise_parse_error`

#### Scenario: un zip sin ppt/presentation.xml lanza ParseError

- GIVEN un zip válido que no es una presentación
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `ppt/presentation.xml`
- _Verificación pytest:_ `test_pptx_zip_without_presentation_part_raises_parse_error`

#### Scenario: XML mal formado en una diapositiva lanza ParseError

- GIVEN una diapositiva con XML sin cerrar
- WHEN se parsea
- THEN se lanza `ParseError` ("Invalid or corrupt PPTX")
- _Verificación pytest:_ `test_pptx_malformed_slide_xml_raises_parse_error`

#### Scenario: la puntuación terminal permite cortar chunks en el borde de una línea

- GIVEN una presentación de 60 diapositivas
- WHEN su texto pasa por `ChunkingService`
- THEN todo chunk salvo el último termina en `.`
- _Verificación pytest:_ `test_pptx_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_line_edges`

#### Scenario: las relaciones externas nunca se siguen

- GIVEN una diapositiva con dos relaciones de notas externas, una a un archivo real del disco y otra
  cuyo destino coincide con una parte señuelo dentro del paquete
- WHEN se parsea
- THEN no se abre ningún archivo del disco y el texto del señuelo no aparece en la salida
- _Verificación pytest:_ `test_pptx_external_relationships_are_never_followed`

#### Scenario: un destino fuera del paquete lanza ParseError

- GIVEN una relación de diapositiva con destino `../../../etc/passwd`
- WHEN se parsea
- THEN se lanza `ParseError` ("outside the package")
- _Verificación pytest:_ `test_pptx_relationship_target_escaping_the_package_raises_parse_error`

#### Scenario: una diapositiva con relación externa lanza ParseError

- GIVEN `sldIdLst` apunta a una relación con `TargetMode="External"`
- WHEN se parsea
- THEN se lanza `ParseError` y la URL no se sigue
- _Verificación pytest:_ `test_pptx_external_slide_relationship_raises_parse_error`

#### Scenario: un DTD con entidad en una diapositiva lo rechaza defusedxml

- GIVEN una diapositiva con un DTD interno y una referencia a entidad dentro de un texto (un parser
  de la biblioteca estándar la expandiría en silencio)
- WHEN se parsea
- THEN se lanza `ParseError` cuya causa es una excepción de `defusedxml`
- _Verificación pytest:_ `test_pptx_dtd_entity_in_slide_is_rejected_by_defusedxml`

#### Scenario: billion laughs en una diapositiva se rechaza

- GIVEN una diapositiva con entidades anidadas en expansión exponencial
- WHEN se parsea
- THEN se lanza `ParseError` cuya causa es una excepción de `defusedxml`
- _Verificación pytest:_ `test_pptx_billion_laughs_in_slide_is_rejected`

#### Scenario: XXE en una diapositiva se rechaza

- GIVEN una diapositiva con una entidad externa `SYSTEM "file:///etc/passwd"`
- WHEN se parsea
- THEN se lanza `ParseError` cuya causa es una excepción de `defusedxml`
- _Verificación pytest:_ `test_pptx_xxe_in_slide_is_rejected`

### Requirement: pptx-projection-bounds

El parseo de un PPTX MUST estar acotado en tres capas, y superar cualquier tope MUST fallar cerrado
con `ParseError` cuyo mensaje nombra su propio setting — nunca truncar en silencio:

1. **Contenedor.** `archive_bounds.assert_decompression_within_bounds` con el setting compartido
   `ooxml_max_decompressed_bytes` y el tope de miembros PROPIO `pptx_max_members` (8192), ANTES de
   abrir cualquier parte y fuera del `try` (como en `docx_parser.py`), para que su diagnóstico llegue
   textual y nombre `pptx_max_members`. El tope compartido `ooxml_max_members` (1024) MUST NOT
   aplicarse a PPTX —una presentación real tiene unos 4 miembros por diapositiva, así que rechazaría
   una presentación legítima mucho antes de `pptx_max_slides`— y MUST NOT cambiar para DOCX ni XLSX.
2. **Parte XML.** Cada parte (presentación, rels, diapositivas, notas) se lee con un lector gobernado:
   `pptx_max_part_bytes` (bytes descomprimidos por parte), `pptx_max_part_elements` (elementos
   parseados por parte) y `pptx_max_part_attributes` (atributos por parte, declaraciones de namespace
   incluidas) —que son lo que acota el DOM de esa parte, no sus bytes— y `pptx_max_xml_bytes` (bytes
   de XML parseados en total, relecturas incluidas). El parser MUST retener como máximo un DOM de parte
   a la vez.
   El lector MUST acotar además la **forma de los nombres XML**, porque el costo de una parte no es
   proporcional a sus bytes: el parser conserva cada nombre expandido distinto `{uri}local` durante
   toda la parte y expat copia la URI del namespace en cada nombre que expande. Tres topes, cada uno
   aplicado en el primer punto que puede verlo:
   - `pptx_max_tag_bytes` (64 KiB): bytes de UNA etiqueta, medidos sobre los bytes crudos ANTES de que
     el parser los reciba —expat construye todos los atributos de una etiqueta antes de que corra
     cualquier callback—. Comentarios, secciones CDATA e instrucciones de procesamiento no son sintaxis
     de etiqueta y MUST NOT contarse. La medición lee UTF-8; como expat detecta UTF-16 sin importar lo
     que se le indique —por un BOM o por un byte 0x00 en cualquiera de los dos primeros bytes, con BOM
     o sin él—, una parte que contenga un byte NUL (0x00) en cualquier posición MUST rechazarse con
     `ParseError` antes de que el parser reciba el fragmento que lo trae. NUL no es un carácter de
     XML 1.0, así que una parte UTF-8 válida nunca lo contiene, y todo `<` en UTF-16 sí (PowerPoint
     nunca escribe UTF-16).
   - `pptx_max_xml_name_chars` (256): caracteres de una URI de namespace, verificados al DECLARARLA
     (antes de expandir ningún nombre que la use), y de cada nombre expandido.
   - `pptx_max_part_distinct_names` (4096): nombres distintos por parte —de elementos y atributos,
     prefijos y URIs de namespace—.
   Los valores salen de medir cuatro presentaciones reales (2026-10-27): como máximo URI de 73
   caracteres, nombre expandido de 93, 121 nombres distintos, etiqueta de 1010 bytes y 6171 atributos
   por parte.
3. **Proyección.** `pptx_max_slides` (entradas de `sldIdLst`, no partes distintas),
   `pptx_max_shapes` (formas visitadas, acumulado en diapositivas y notas, incluidas las de grupos),
   `pptx_max_group_depth` (anidamiento de grupos) y `pptx_max_output_bytes` (bytes UTF-8 proyectados).

#### Scenario: el bound de descompresión OOXML se reutiliza con un tope de miembros propio

- GIVEN `OOXML_MAX_DECOMPRESSED_BYTES`, `OOXML_MAX_MEMBERS` y `PPTX_MAX_MEMBERS` configurados con
  valores distinguibles
- WHEN se parsea un PPTX
- THEN `assert_decompression_within_bounds` se llama una vez con el tope de bytes compartido, el tope
  de miembros de `PPTX_MAX_MEMBERS` (nunca el de `OOXML_MAX_MEMBERS`) y la etiqueta
  `pptx_max_members`
- _Verificación pytest:_ `test_pptx_reuses_the_ooxml_decompression_bound_with_its_own_member_cap`

#### Scenario: una presentación legítima con más miembros que el tope compartido se acepta

- GIVEN 350 diapositivas reales con notas (1054 miembros, más que `ooxml_max_members`) y los settings
  por defecto
- WHEN se parsea
- THEN se acepta y proyecta las 350 diapositivas con sus notas
- _Verificación pytest:_ `test_pptx_deck_with_more_members_than_the_shared_ooxml_cap_is_accepted`

#### Scenario: más miembros que pptx_max_members se rechazan nombrando el setting

- GIVEN un PPTX de 8193 miembros y los settings por defecto
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_members`
- _Verificación pytest:_ `test_pptx_members_beyond_pptx_max_members_are_rejected_naming_the_setting`

#### Scenario: una bomba zip la rechaza el bound de descompresión

- GIVEN un PPTX de menos de 50 KB con un medio que descomprime por encima del tope
- WHEN se parsea
- THEN se lanza `ParseError` del bound de descompresión
- _Verificación pytest:_ `test_pptx_zip_bomb_is_rejected_by_the_decompression_bound`

#### Scenario: demasiados miembros se rechazan

- GIVEN un PPTX de 60 miembros y `pptx_max_members = 50`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_members`
- _Verificación pytest:_ `test_pptx_too_many_members_is_rejected`

#### Scenario: el anidamiento de grupos por encima del tope se rechaza

- GIVEN `pptx_max_group_depth = 5`, una diapositiva con 5 grupos anidados y otra con 6
- WHEN se parsean
- THEN la de 5 se acepta y la de 6 lanza `ParseError` nombrando `pptx_max_group_depth`
- _Verificación pytest:_ `test_pptx_group_nesting_beyond_depth_cap_is_rejected`

#### Scenario: el tope de profundidad por defecto frena un ataque de anidamiento

- GIVEN 500 grupos anidados y los settings por defecto
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_group_depth`
- _Verificación pytest:_ `test_pptx_default_group_depth_cap_rejects_a_deep_nesting_attack`

#### Scenario: el presupuesto de formas cuenta las formas dentro de grupos

- GIVEN una diapositiva con 6 formas, 2 de ellas dentro de un grupo
- WHEN se parsea con `pptx_max_shapes = 6` y luego con 5
- THEN la primera pasada se acepta y la segunda lanza `ParseError` nombrando `pptx_max_shapes`
- _Verificación pytest:_ `test_pptx_shape_budget_counts_shapes_inside_groups`

#### Scenario: el presupuesto de formas es acumulado entre diapositivas

- GIVEN tres diapositivas de 40 formas y `pptx_max_shapes = 100`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_shapes`
- _Verificación pytest:_ `test_pptx_shape_budget_is_cumulative_across_slides`

#### Scenario: el tope de diapositivas cuenta entradas de sldIdLst

- GIVEN una sola parte de diapositiva listada 30 veces en `sldIdLst` y `pptx_max_slides = 29`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_slides`
- _Verificación pytest:_ `test_pptx_slide_budget_counts_sldid_entries_not_distinct_parts`

#### Scenario: el tope de salida falla cerrado y nunca trunca

- GIVEN `pptx_max_output_bytes` 20 bytes menor que la salida completa
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_output_bytes`, sin salida parcial
- _Verificación pytest:_ `test_pptx_output_budget_fails_closed_never_truncates`

#### Scenario: una parte XML por encima del tope de bytes se rechaza

- GIVEN una diapositiva de ~200 KB y `pptx_max_part_bytes = 100000`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_part_bytes`
- _Verificación pytest:_ `test_pptx_part_bytes_cap_rejects_an_oversized_xml_part`

#### Scenario: una inundación de elementos en una parte se rechaza

- GIVEN una diapositiva con 5000 párrafos vacíos y `pptx_max_part_elements = 1000`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_part_elements`
- _Verificación pytest:_ `test_pptx_part_elements_cap_rejects_an_element_flood`

#### Scenario: el tope acumulado de XML acota las relecturas

- GIVEN una parte de ~10 KB listada 30 veces en `sldIdLst`, con `pptx_max_xml_bytes = 100000`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_xml_bytes`
- _Verificación pytest:_ `test_pptx_cumulative_xml_bytes_cap_bounds_repeated_slide_reads`

#### Scenario: los namespaces y extensiones reales de PowerPoint siguen parseando

- GIVEN una diapositiva con el juego de namespaces que escribe PowerPoint 2016+ (`mc:Ignorable`,
  `p14`, `p15`, `a14`, `a16`, `v`), extensiones con URI `{GUID}`, un `mc:AlternateContent` y un texto
  alternativo de 4 KB, con los settings por defecto
- WHEN se parsea
- THEN se acepta, y la proyección incluye el `mc:Choice` y no el `mc:Fallback`
- _Verificación pytest:_ `test_pptx_real_ooxml_namespaces_and_alternate_content_still_parse`

#### Scenario: una URI de namespace larga detrás de muchos nombres distintos se rechaza

- GIVEN una URI de 16 KiB y 400 nombres distintos en ella, con los settings por defecto
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_xml_name_chars`
- _Verificación pytest:_ `test_pptx_long_namespace_uri_with_distinct_names_is_rejected_by_the_name_cap`

#### Scenario: un nombre largo repetido se rechaza rápido, por el tope y no por tiempo

- GIVEN un nombre en una URI de 16 KiB repetido 20000 veces, con los settings por defecto
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_xml_name_chars` en menos de 5 segundos
- _Verificación pytest:_ `test_pptx_same_long_name_repeated_is_rejected_fast_by_the_name_cap`

#### Scenario: una inundación de atributos en un solo elemento se rechaza antes de parsearla

- GIVEN un elemento con 20000 atributos distintos (una etiqueta de ~190 KB), con los settings por
  defecto
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_tag_bytes`
- _Verificación pytest:_ `test_pptx_attribute_flood_on_one_element_is_rejected_by_the_tag_cap`

#### Scenario: el tope de etiqueta es exacto con cualquier corte en chunks

- GIVEN un tope de 48 bytes, comentarios, CDATA e instrucciones de procesamiento con comillas y `>`,
  un comentario de 200 bytes y una etiqueta con `>` dentro de un valor de atributo
- WHEN los bytes llegan enteros, partidos en dos en cada posición o de a un byte
- THEN una etiqueta de 48 bytes se acepta y una de 49 lanza `ParseError` nombrando
  `pptx_max_tag_bytes`, sin contar nunca el comentario
- _Verificación pytest:_ `test_pptx_tag_cap_is_exact_across_every_chunk_split_and_skips_comments_cdata_and_pis`

#### Scenario: una inundación de nombres distintos se rechaza

- GIVEN 5000 nombres distintos en un namespace corto, con los settings por defecto
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_part_distinct_names`
- _Verificación pytest:_ `test_pptx_distinct_name_flood_is_rejected_by_the_distinct_names_cap`

#### Scenario: los prefijos de namespace cuentan como nombres distintos

- GIVEN 5000 prefijos distintos para una misma URI corta, con los settings por defecto
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_part_distinct_names`
- _Verificación pytest:_ `test_pptx_namespace_prefix_flood_counts_against_the_distinct_names_cap`

#### Scenario: los atributos de una parte tienen tope, declaraciones de namespace incluidas

- GIVEN `pptx_max_part_attributes = 1000` y (a) 200 elementos de 10 atributos o (b) 2000
  declaraciones del mismo prefijo
- WHEN se parsea cada uno
- THEN se lanza `ParseError` nombrando `pptx_max_part_attributes`
- _Verificación pytest:_ `test_pptx_attribute_dense_part_is_rejected_by_the_part_attributes_cap`

#### Scenario: una parte en UTF-16 se rechaza antes de parsearla

- GIVEN una diapositiva codificada en UTF-16 con BOM
- WHEN se parsea
- THEN se lanza `ParseError` por byte NUL que nombra UTF-16
- _Verificación pytest:_ `test_pptx_utf16_part_is_rejected_before_parsing`

#### Scenario: una parte UTF-16 sin BOM que esconde una inundación de atributos se rechaza por NUL

- GIVEN una diapositiva sin declaración ni BOM que empieza con un salto de línea, en UTF-16LE y en
  UTF-16BE, con una etiqueta `z="∀>"` seguida de 20.000 atributos (la unidad de U+2200 contiene
  0x22, que un lector de bytes UTF-8 toma por comilla)
- WHEN se parsea
- THEN se lanza `ParseError` por byte NUL, no otro tope; la misma etiqueta en UTF-8 parsea con pocos
  atributos y con 20.000 la rechaza `pptx_max_tag_bytes`
- _Verificación pytest:_ `test_pptx_bomless_utf16_part_hiding_a_tag_flood_is_rejected_by_the_nul_rule`
- _Verificación pytest:_ `test_pptx_same_quote_unit_tag_in_utf8_parses_and_its_flood_hits_the_tag_cap`

#### Scenario: un NUL en cualquier posición de la parte se rechaza

- GIVEN (a) una parte UTF-8 con un NUL a más de 200 KB del inicio y (b) un documento con un NUL al
  principio, en medio de una etiqueta o al final, partido en fragmentos de todas las formas posibles
- WHEN se parsea (a) o se escanea (b)
- THEN se lanza `ParseError` por byte NUL
- _Verificación pytest:_ `test_pptx_nul_byte_late_in_a_utf8_part_is_rejected_by_the_nul_rule`
- _Verificación pytest:_ `test_pptx_scanner_rejects_a_nul_byte_at_any_offset_under_every_chunking`

#### Scenario: el pico de memoria en los máximos queda bajo el techo declarado

- GIVEN (a) un PPTX donde cada parte parseada está en `pptx_max_part_elements` con elementos cargados
  de atributos, (b) un PPTX con un texto en `pptx_max_part_bytes` que proyecta casi
  `pptx_max_output_bytes`, y (c) el caso (a) con su diapositiva además en los topes de forma de
  nombres: una URI que agota `pptx_max_xml_name_chars`, `pptx_max_part_distinct_names` nombres en
  ella y una etiqueta al borde de `pptx_max_tag_bytes`
- WHEN cada uno se parsea bajo `tracemalloc`
- THEN los tres se aceptan y el pico queda bajo el techo declarado de 160 MiB y por encima de un piso
  de no vacuidad; el fixture (c) se mide antes para probar que está en esos topes
- _Verificación pytest:_ `test_pptx_peak_memory_at_budget_maxima_stays_under_declared_ceiling`
- _Verificación pytest:_ `test_name_shapes_fixture_sits_at_the_name_caps`

### Requirement: pptx-format-registration

`ParserFactory` MUST resolver
`application/vnd.openxmlformats-officedocument.presentationml.presentation` a una instancia genuina
de `PPTXParser` y listarlo en `list_supported_types()`. `_FORMAT_META` MUST anunciarlo con la
extensión `.pptx` únicamente y su tope efectivo MUST ser el global `upload_max_bytes` (sin entrada en
`_FORMAT_MAX_BYTES`). Los MIME de `.pptm`, `.ppsx`, `.potx` y del `.ppt` binario MUST NOT
registrarse. En `tests/unit/rag/test_tabular_formats.py` el PPTX MUST clasificarse como NO tabular: la
guarda de agregación no rechaza preguntas de agregación sobre una presentación.

#### Scenario: ParserFactory resuelve el MIME de PPTX a un PPTXParser genuino

- GIVEN `ParserFactory()`
- WHEN se pide el parser del MIME de PPTX
- THEN `isinstance(parser, PPTXParser)` — no un alias a otro parser
- _Verificación pytest:_ `test_parser_factory_returns_pptx_parser_for_presentationml_presentation`

#### Scenario: list_supported_types() incluye el MIME de PPTX

- GIVEN el registro actual
- WHEN se llama `list_supported_types()`
- THEN el MIME de PPTX está presente
- _Verificación pytest:_ `test_list_supported_types_includes_pptx_mime`

#### Scenario: las variantes con macros, de presentación, de plantilla y el binario no se registran

- GIVEN los MIME de `.pptm`, `.ppsx`, `.potx` y `.ppt`
- WHEN se pide su parser
- THEN se lanza `UnsupportedFormatError`
- _Verificación pytest:_ `test_pptx_macro_show_template_and_legacy_variants_are_not_registered`

#### Scenario: los metadatos de formato anuncian solo .pptx y el tope global

- GIVEN `_FORMAT_META` y `resolve_max_bytes`
- WHEN se consulta el MIME de PPTX
- THEN las extensiones son exactamente `(".pptx",)`, la etiqueta nombra PowerPoint y el tope es
  `upload_max_bytes`
- _Verificación pytest:_ `test_pptx_format_metadata_lists_only_the_pptx_extension_and_the_global_cap`

#### Scenario: el PPTX se clasifica como no tabular

- GIVEN el registro real de parsers
- WHEN corre el tripwire de formatos tabulares
- THEN cada MIME registrado, PPTX incluido, está en el conjunto tabular o en el no tabular explícito
- _Verificación pytest:_ `test_every_registered_content_type_is_tabular_or_explicitly_excluded`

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
3. **Open** — capability `xls-ingestion-memory-bound`. The per-parse record budget is armed
   (requirement `xls-record-budget`), then the workbook is opened in the hardened mode
   (requirement `xls-hardened-open-mode`); the pre-BIFF5 version check runs inside the open, on
   the first BOF. The worksheet count is then checked against `xls_max_sheets` (requirement
   `xls-sheet-count-cap`) before any worksheet loads.
4. **Projection.** Every worksheet, in workbook order, hidden sheets included, projected with the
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

  (an SST unique count of 2^31 − 1 raises `AssertionError` instead, and 2^31 raises `IndexError`;
  the 2^31 − 1 shape is part of the hostile corpus)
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

---

## RESTAURADO AL ARCHIVAR

**Nada.** Los cuatro deltas de esta capability son puramente aditivos (`ADDED`); ningún requirement
fue sobrescrito ni condensado. El merge es la concatenación literal de los 8 requirements en orden
de cadena. Dos cambios de texto respecto a los deltas originales:

1. `ingest-xlsx-source-type` — actualización del tag de la escena del header-row heuristic (ver
   Observaciones, punto 3) — no es una restauración, es una actualización de estado registrada
   explícitamente.
2. `ingest-csv-source-type` — el requirement `csv-parser` se mergea con su texto ya CORREGIDO
   (post-review, pre-archivo): `MUST NOT` usar `csv.Sniffer` en lugar del `MUST` original de la
   etapa de propuesta (ver Observaciones, punto 4). Esta corrección ocurrió ANTES de este archivo
   — el archivador no reescribe requirements, solo transcribe verbatim el estado final del delta
   en disco.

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
> `_Verificación_` existente fue eliminada en el merge. `xlsx-parser` y `csv-parser` siguen el mismo
> estilo Given/When/Then que `registry-enumeration-is-the-single-source-of-truth`, sin nombres de
> test en el requirement — la trazabilidad a tests concretos vive en `reviews/verify.md` y
> `apply-progress.md` de cada cambio archivado, no en esta spec.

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

> **4. `csv-parser` — corrección post-review del wording del delimitador, aplicada antes de archivar.**
>
> El delta original de `ingest-csv-source-type` (etapa de propuesta) mandaba (`MUST`) detectar el
> delimitador vía `csv.Sniffer`, con fallback a coma. Una remediación de revisión posterior a apply
> (lente `review-risk`, la única corrida — ver metadata de arriba) encontró que `csv.Sniffer` es un
> vector de agotamiento de recursos: su heurística basada en regex hace backtracking catastrófico
> sobre input crafted, medido en 13.7-15.3 s de tiempo síncrono de worker desde una carga de 64 KiB,
> en un worker con `max_jobs=1` donde las secciones síncronas anulan `job_timeout` según la
> documentación del repo. `csv.Sniffer` fue removido de la implementación y reemplazado por conteo
> de candidatos sobre un conjunto cerrado, fuera de spans citados.
>
> El validador de fix-delta escaló DOS VECES dentro de la misma transacción de corrección: primero
> porque el primer reemplazo de `_detect_delimiter` rechazaba CSVs válidos delimitados por
> punto-y-coma que contenían una celda citada multi-línea — exactamente la población es-AR de Excel
> que este cambio apunta a soportar — por partir en líneas físicas en vez de lógicas; segundo
> porque este mismo archivo de delta, sin corregir, seguía mandando `csv.Sniffer` vía `MUST` y
> habría sido mergeado verbatim en este archivo, grabando una obligación normativa durable para la
> API exacta que el fix de seguridad eliminó. Ambas escaladas fueron resueltas bajo autorización
> explícita del mantenedor. El texto mergeado arriba es la versión final corregida.
>
> No existe un `receipt.json` con content-binding para este cambio — la lente se orquestó
> directamente, no vía tooling nativo de revisión. No hubo validación de receipt ni reuso durable.
> Las lentes de reliability, resilience y readability nunca corrieron — la excepción de un solo
> lente cubrió únicamente el ángulo de riesgo.
