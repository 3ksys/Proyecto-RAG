# Spec: xlsx-ingestion-memory-bound

## Purpose

Bounds worker peak memory for XLSX ingestion across the phases that allocate memory beyond
the zip-container layer already covered by `archive_bounds.py`: shared-strings-table
materialization, the streaming row/cell projection, and the shape of the XML names in every
part that is parsed (requirement `xlsx-xml-name-shape-bound`). Closes the same "cap on the wrong
quantity" gap the JSON ingestion memory bound closed for `json.loads`/flattening — a bound on
raw zip bytes cannot see the Python-object cost of decoding those bytes into rows. New
capability — no prior spec existed for this domain.

## Requirements

### Requirement: xlsx-zip-container-bound-reuse

The system MUST call `archive_bounds.assert_decompression_within_bounds()` on the raw upload
bytes BEFORE the workbook is opened (`xlsx_parser._load_workbook`, the guarded equivalent of
`openpyxl.load_workbook(...)` — see `xlsx-xml-name-shape-bound`), outside any `try/except`,
reusing the existing `ooxml_max_decompressed_bytes`/`ooxml_max_members` settings unmodified (or
XLSX-specific equivalents if design's measurement shows DOCX's values unsafe for XLSX) —
mirroring `docx_parser.py`'s call site exactly. This requirement introduces no code change to
`archive_bounds.py` itself.

#### Scenario: an oversized or exploded zip container is rejected before the workbook is opened

- GIVEN an XLSX upload whose compressed member bytes or member count exceeds the
  zip-container bound
- WHEN `XLSXParser.parse()` is called
- THEN the bound raises before `_load_workbook` is ever invoked, verified via a
  `_load_workbook` spy that fails the test if called
- _Verificación pytest:_ `test_zip_cap_over_cap_never_calls_load_workbook`

#### Scenario: a workbook within the zip bound proceeds to shared-strings and row processing

- GIVEN an XLSX upload within the zip-container bound
- WHEN `XLSXParser.parse()` is called
- THEN `_load_workbook` is invoked and parsing proceeds past the zip-layer check
- _Verificación pytest:_ `test_zip_cap_within_bound_calls_load_workbook`

### Requirement: xlsx-shared-strings-charge-before-allocation

The system MUST charge a dedicated shared-strings budget, exposed as a named `Settings`
field, BEFORE the shared-strings table is materialized as Python string objects — never
accumulate-then-measure the fully materialized table. Crossing the budget MUST raise
`ParseError` naming that specific setting, and MUST prevent any worksheet row from being
iterated.

#### Scenario: a shared-strings table that would cross the budget is rejected before any row iterates

- GIVEN a workbook whose shared-strings table would exceed the configured shared-strings
  budget once charged
- WHEN `parse()` is called
- THEN `ParseError` is raised and no call to `iter_rows` occurs, verified via an `iter_rows`
  spy

#### Scenario: a shared-strings table at or under the budget proceeds normally

- GIVEN a workbook whose shared-strings table is at or under the configured budget
- WHEN `parse()` is called
- THEN parsing proceeds to worksheet iteration

### Requirement: xlsx-streaming-iteration-actual-cap

The system MUST stream every worksheet via `iter_rows(values_only=True)` and cap consumption
by ACTUALLY-ITERATED rows, cells, and rendered bytes, each governed by its own named
`Settings` field. The system MUST NEVER read `ws.max_row`, `ws.max_column`, or
`ws.calculate_dimension()` to choose a processing strategy or pre-allocate a structure,
because these declared values are attacker-controllable (`ws.dimensions` is deliberately
excluded from this forbidden list — it does not exist on `ReadOnlyWorksheet`; reading it
raises `AttributeError`, so a guard against it could never fire, and a future reader MUST NOT
"helpfully" restore it). The per-cell charge MUST be levied on `len(row)` — the number of
values actually EMITTED per row by `iter_rows` — not on the count of real, XML-present cells,
because a declared column width pads every emitted row to that width regardless of how many
cells are really present.

#### Scenario: a declared-huge ROW range with few real rows is handled by real iteration, not its declared range (measured-true)

- GIVEN a worksheet whose declared range spans a very large number of rows but which contains
  few actually-populated rows
- WHEN `parse()` is called
- THEN only the rows that actually exist are emitted and parsing succeeds without rejection,
  and a test asserts no code path read `ws.max_row`/`ws.max_column`/`ws.calculate_dimension()`

#### Scenario: a declared-huge COLUMN range with few real cells is rejected or bounded by the per-cell charge, because streaming does not save you here

- GIVEN a worksheet whose declared range spans a very large number of columns while holding
  few real cells, so that `iter_rows` pads every emitted row to the declared column width
  (measured: a 3-real-row, 6-real-cell sheet declaring `A1:XFD1048576` yields rows padded to
  16,384 values each)
- WHEN `parse()` is called
- THEN the per-cell charge — levied on `len(row)`, the emitted width, not the real cell count
  — either rejects the workbook or bounds the emitted-value cost within the configured cap;
  a test asserts the charge is NOT bypassed just because iteration is "real" (row-count
  streaming does not protect against column-width padding)

#### Scenario: a row-index gap that synthesizes a huge row count from a tiny worksheet is still bounded by the row cap, independent of projection convention

- GIVEN a worksheet containing only two real `<row>` elements whose row indices are far
  apart (e.g. row 1 and row 1,048,576), so that the gap-fill between them synthesizes every
  intervening row as an emitted (though identical, non-retained) empty row
- WHEN `parse()` is called
- THEN the actually-iterated row cap MUST still bound this case, and this MUST hold
  regardless of which text-projection convention is configured — the frozen C1 projection
  happens to render this shape cheaply because it skips `None`/empty rows, but the row cap
  itself MUST NOT rely on that projection detail to stay safe, since a bound that only works
  because of an unrelated formatting choice is not a bound

#### Scenario: exceeding the actually-iterated row or cell cap fails the source cleanly

- GIVEN a worksheet whose actually-iterated rows or emitted cell values cross the configured
  row/cell cap before iteration completes
- WHEN `parse()` is called
- THEN `ParseError` is raised and no partial projected text is returned — the source fails,
  it does not partially ingest

### Requirement: xlsx-projected-output-byte-cap

While projecting rows to text, the system MUST enforce an independent cumulative byte budget
on the rendered output, governed by its own named `Settings` field, checked incrementally as
each line is produced — never by accumulating the full output and measuring it at the end.

#### Scenario: many small rows exceed the projected-output cap

- GIVEN a worksheet whose row count is within the row/cell caps but whose cumulative rendered
  output would exceed the projected-output byte budget
- WHEN `parse()` is called
- THEN `ParseError` is raised once the cumulative rendered bytes cross the budget, without
  first materializing the full output

#### Scenario: an ordinary workbook stays under the cap and succeeds

- GIVEN a workbook whose rendered output is at or under the projected-output byte budget
- WHEN `parse()` is called
- THEN parsing succeeds and returns the expected C1-projected text

### Requirement: xlsx-legitimate-large-workbook-not-rejected

A workbook that is large only because it legitimately contains many rows or a large but
non-adversarial shared-strings table — with no shape crossing any individual cap — MUST NOT
be rejected. This guards against false positives from any structural heuristic substituting
for the direct budget checks above.

#### Scenario: a legitimately large, low-amplification workbook is accepted

- GIVEN a workbook at or under every configured cap (zip, shared-strings, rows/cells, output
  bytes)
- WHEN `parse()` is called
- THEN parsing succeeds and the full expected text is returned

### Requirement: xlsx-peak-memory-ceiling

The layers above MUST together guarantee that no XLSX upload accepted by the zip-container
and shared-strings caps can drive parsing-plus-projection peak worker memory above a declared
ceiling below the worker pod's memory limit. This MUST hold for every shape in the attack
corpus (large shared-strings table, dense grid, formula-only workbook), each sized up to its
respective accepted cap — not only at sizes convenient to test.

#### Scenario: every corpus shape stays under the declared ceiling at its accepted caps

- GIVEN each attack shape in the corpus (large shared-strings table, dense grid, formula-only
  workbook), each constructed at or just under its accepted caps
- WHEN each is parsed and projected, measured via the same in-process memory-measurement
  technique the JSON bound uses
- THEN the measured peak memory for every shape stays under the declared ceiling, checked
  per-shape

### Requirement: xlsx-xml-name-shape-bound

Toda parte XML que se parsee al ingerir un XLSX —el `[Content_Types].xml` que lee `xlsx_bounds`, y
cada miembro que openpyxl lea, por `ZipFile.read()` o por `ZipFile.open()`, cualquiera sea su nombre—
MUST pasar, sobre sus bytes y ANTES de que el parser reciba el fragmento que los trae, por el guard
de forma compartido con PPTX, y superar cualquiera de sus topes MUST fallar cerrado con `ParseError`
cuyo mensaje nombra la parte y su setting:

- **Regla del byte NUL.** Una parte con un byte 0x00 en cualquier posición MUST rechazarse
  (`contains a NUL byte (UTF-16 or binary content); only UTF-8 parts are supported`). NUL no es un
  carácter de XML 1.0, así que una parte UTF-8 válida nunca lo contiene, y todo `<` en UTF-16 sí;
  expat detecta UTF-16 aunque no haya BOM.
- `xlsx_max_tag_bytes` (64 KiB): bytes de UNA etiqueta, medidos sobre los bytes crudos; comentarios,
  CDATA e instrucciones de procesamiento MUST NOT contarse.
- `xlsx_max_xml_name_chars` (256): caracteres de una URI de namespace, verificados al DECLARARLA
  (antes de expandir ningún nombre que la use), y de cada nombre de elemento o atributo en su forma
  expandida `{uri}local`.
- `xlsx_max_part_distinct_names` (4096): cadenas distintas retenidas por parte —nombres de elementos
  y atributos, prefijos y URIs de namespace—.

Los valores son los de PPTX. Medidos en 41 libros reales (2026-10-27): como máximo URI de 75
caracteres, nombre expandido de 99, 142 nombres distintos por parte y etiqueta de 719 bytes; los 41
proyectan, byte a byte, lo mismo que antes del cambio.

El guard MUST prohibir un DTD (`DTDForbidden` de defusedxml) y reportar XML mal formado como el
`ParseError` de `xml.etree.ElementTree`, de modo que ambos terminan en el `Invalid or corrupt ...`
existente. Un miembro cuyos primeros bytes no pueden iniciar un documento XML para expat ni para lxml
(PNG, JPEG, EMF, OLE, nombres de impresora en UTF-16) MUST leerse sin el guard: cualquiera de los dos
parsers lo rechaza en el primer carácter. El parser MUST NOT llamar a `openpyxl.load_workbook`, que
abre su propio zip sin guard.

#### Scenario: los namespaces reales de Excel en cada parte siguen parseando

- GIVEN un libro cuyas cadenas compartidas, hoja, estilos y libro llevan los namespaces raíz que
  escribe Excel 2016+ (`mc:Ignorable`, `x14ac`, `xr`, `xr2`, `xr3`, `xr:uid`) y un `extLst` con URIs
  de extensión GUID
- WHEN se parsea con los settings por defecto
- THEN la proyección es exactamente `Sheet1 | Producto: 120.`
- _Verificación pytest:_ `test_xlsx_real_excel_namespaces_in_every_part_still_parse`

#### Scenario: una URI de namespace larga detrás de muchos nombres distintos se rechaza al declararse

- GIVEN una URI de 16 KiB con 400 nombres distintos, en las cadenas compartidas, la hoja, los
  estilos, el libro o el manifiesto
- WHEN se parsea
- THEN se lanza `ParseError` que nombra esa parte y `xlsx_max_xml_name_chars` (URI de namespace)
- _Verificación pytest:_ `test_xlsx_long_namespace_uri_with_distinct_names_is_rejected_by_the_name_cap`

#### Scenario: un nombre largo repetido se rechaza rápido, por el tope y no por tiempo

- GIVEN un nombre en una URI de 16 KiB repetido 20000 veces, en cada una de esas partes
- WHEN se parsea
- THEN se lanza `ParseError` que nombra `xlsx_max_xml_name_chars` en menos de 5 segundos
- _Verificación pytest:_ `test_xlsx_same_long_name_repeated_is_rejected_fast_by_the_name_cap`

#### Scenario: una inundación de atributos en un elemento se rechaza por el tope de etiqueta

- GIVEN un elemento con 20000 atributos distintos (una etiqueta de ~190 KB), en cada una de esas partes
- WHEN se parsea
- THEN se lanza `ParseError` que nombra esa parte y `xlsx_max_tag_bytes`, antes de que expat o lxml
  construyan la etiqueta
- _Verificación pytest:_ `test_xlsx_attribute_flood_on_one_element_is_rejected_by_the_tag_cap`

#### Scenario: una inundación de nombres distintos se rechaza

- GIVEN 5000 nombres de atributo distintos en un namespace corto, en una etiqueta bajo el tope, en
  cada una de esas partes
- WHEN se parsea
- THEN se lanza `ParseError` que nombra `xlsx_max_part_distinct_names`
- _Verificación pytest:_ `test_xlsx_distinct_name_flood_is_rejected_by_the_distinct_names_cap`

#### Scenario: una parte UTF-16 sin BOM que esconde una inundación se rechaza por la regla NUL

- GIVEN una parte en UTF-16 (LE o BE) sin BOM ni declaración, que empieza con un salto de línea y cuya
  etiqueta `z="∀>"` desalinearía un lector de bytes UTF-8 delante de 20000 atributos, en cada una de
  esas partes
- WHEN se parsea
- THEN se lanza `ParseError` por el byte NUL que nombra esa parte
- _Verificación pytest:_ `test_xlsx_bomless_utf16_part_hiding_a_tag_flood_is_rejected_by_the_nul_rule`

#### Scenario: el guard elige por contenido, no por nombre de miembro

- GIVEN una hoja guardada como `xl/worksheets/sheet1.bin`, a la que apunta la relación del libro
- WHEN se parsea sin ataque, y con una URI de 16 KiB
- THEN sin ataque la proyección es exacta (openpyxl sí la lee), y con la URI se lanza `ParseError`
  que nombra `xl/worksheets/sheet1.bin`
- _Verificación pytest:_ `test_xlsx_worksheet_under_a_non_xml_member_name_is_read_and_still_guarded`

#### Scenario: el parser nunca usa el load_workbook sin guard

- GIVEN `openpyxl.load_workbook` reemplazado por un espía que falla si se lo llama
- WHEN se parsea un libro válido
- THEN la proyección es exacta y el espía no fue llamado
- _Verificación pytest:_ `test_xlsx_parser_never_calls_the_unguarded_openpyxl_load_workbook`

#### Scenario: solo se exime del guard lo que ningún parser puede leer como XML

- GIVEN cada uno de los 65536 comienzos de dos bytes que el guard deja pasar sin inspeccionar
- WHEN cada uno, seguido de un documento en UTF-8, UTF-16 LE, UTF-16 BE y UCS-4, se parsea con expat y
  con el `XMLParser(resolve_entities=False)` de lxml que usa openpyxl
- THEN ambos parsers rechazan todos
- _Verificación pytest:_ `test_every_two_byte_start_the_guard_lets_through_is_rejected_by_expat_and_lxml`

#### Scenario: el archivo zip con guard inspecciona read() y open() y no altera los bytes

- GIVEN un paquete con miembros XML y un PNG con bytes NUL
- WHEN se leen por `GuardedZipFile.read()` y por `open().read(n)`
- THEN un miembro XML hostil se rechaza por las dos vías, aunque no termine en `.xml`, y los miembros
  válidos y el PNG vuelven byte a byte idénticos
- _Verificación pytest:_ `test_guarded_zip_inspects_xml_members_on_read_and_on_streamed_open`
- _Verificación pytest:_ `test_guarded_zip_returns_xml_and_binary_members_byte_identical`

#### Scenario: los topes del guard son exactos y se aplican en el primer punto que puede verlos

- GIVEN el guard alimentado directamente
- WHEN la URI larga llega en el primer fragmento, el nombre expandido mide exactamente el tope o uno
  más, la parte retiene exactamente el tope de cadenas distintas o una más, un solo fragmento de
  1 MiB trae miles de nombres nuevos, y una etiqueta de exactamente el tope (o uno más) queda entre
  etiquetas cortas que el scanner saltea sin medirlas una por una
- THEN el fragmento de la declaración falla antes de los nombres; el nombre en el tope pasa y el de uno
  más falla; las cadenas en el tope pasan y una más falla; el fragmento grande falla sin que la tabla
  de nombres supere el tope en más de una porción de 16 KiB; y la etiqueta en el tope pasa y la de uno
  más falla con cualquier partición en fragmentos
- _Verificación pytest:_ `test_guard_rejects_a_long_namespace_uri_in_the_chunk_that_declares_it`
- _Verificación pytest:_ `test_guard_name_length_cap_is_exact_on_the_expanded_clark_name`
- _Verificación pytest:_ `test_guard_distinct_names_cap_counts_names_prefixes_and_uris_exactly`
- _Verificación pytest:_ `test_guard_bounds_the_names_one_large_chunk_can_add_before_the_check`
- _Verificación pytest:_ `test_scanner_fast_path_is_exact_for_a_tag_among_short_tags`

#### Scenario: DTD y XML mal formado conservan el contrato de excepciones

- GIVEN una parte con DTD, y una mal formada
- WHEN pasan por el guard
- THEN la primera lanza `DTDForbidden` y la segunda el `ParseError` de `xml.etree.ElementTree`
- _Verificación pytest:_ `test_guard_rejects_a_dtd_with_defusedxml_exception`
- _Verificación pytest:_ `test_guard_reports_malformed_xml_as_an_elementtree_parse_error`

---

## Archived — provenance and post-merge status

**Origin**: `openspec/changes/ingest-xlsx-source-type/specs/xlsx-ingestion-memory-bound/spec.md`
(the delta IS the full spec — no prior main spec existed for this capability, so it was copied
here directly with no merge resolution, per archive convention). Change also touched
`text-parsers` (see `xlsx-parser` requirement there).

**Modified by `xlsx-forma-nombres`** (Medio lane, archived 2026-10-28; backlog item S-07). Added
`xlsx-xml-name-shape-bound` (the XML name-shape guard shared with PPTX, applied to the bytes of
every parsed part, plus the NUL-byte rule) and replaced `xlsx-zip-container-bound-reuse` (the zip
bound now runs before `xlsx_parser._load_workbook`, the guarded equivalent of
`openpyxl.load_workbook`, and its spies target `_load_workbook`). The `## Purpose` now lists the
name-shape bound. Source delta:
`openspec/changes/archive/2026-10-28-xlsx-forma-nombres/specs/xlsx-ingestion-memory-bound/spec.md`.
Review: one `risk` lens; RISK-001 (CRITICAL, quadratic guard cost on one large comment or PI) fixed
in `cb99f1d7` and verified by the scoped fix-delta validator; RISK-002 and RISK-003 are info,
tracked as S-09 and S-08. Mirror `openspec/changes/archive/2026-10-28-xlsx-forma-nombres/reviews/ledger.md`;
no native receipt.

**Review evidence**: full 4R bounded review (`openspec/changes/ingest-xlsx-source-type/reviews/ledger.md`).
3 BLOCKER + 4 CRITICAL findings, all fixed and covered by regression tests (shared-strings
resolver namespace/slash-stripping parity with openpyxl, `[Content_Types].xml` uncapped-read
OOMKill path, ragged-row `IndexError`, error-message truncation, output-cap fixture, format
drift-gate pinning). Scoped fix-delta validator returned `approve`. **No content-bound
`receipt.json` exists** — this review was orchestrated directly with the four lens agents
rather than through native review tooling; lifecycle gates have no receipt to validate for
this change, and durable receipt reuse must not be claimed.

**Verified ceiling (to the byte, at review time)**:
```
max( 6.745*S + F + M , 2.667*S + F + M + 485*R + 2*O + 131,072 )
= 294,382,545 B against a 300 MiB tracemalloc anchor, margin 20,190,255 B (6.418%)
```

**OQ-1 — partially closed, NOT fully validated.** A real Linux `VmHWM` figure now exists from
a dev job: worker baseline RSS 410.5 MiB, `peak_process` after the XLSX job 481.2 MiB — 70.7
MiB over baseline, leaving roughly 1,055 MiB free against the 1536Mi pod limit, zero OOMKills,
zero restarts. However, that spreadsheet produced only 216 chunks in 10.71s — a small workbook,
not an at-cap one. The 300 MiB tracemalloc ceiling above describes an AT-CAP workbook (up to
`xlsx_max_rows` 220,000 rows and `xlsx_max_output_bytes` 80 MiB), so the ceiling itself remains
**NOT validated** against the pod limit. Closing this needs a workbook near the caps, roughly
200,000 rows x 12 columns, measured on Linux. Do not read the 70.7 MiB dev figure as evidence
that the 300 MiB ceiling holds — it is evidence only that a small workbook is safe.

**SCOPED-002 — deep-nesting `[Content_Types].xml` ceiling cost remains an estimate.** The
bypass itself was closed structurally (every element charged at any depth, regardless of
nesting), but the real-world worst-case cost of deep nesting was never re-measured to a byte
figure; the ledger's own estimate (nearer 10 MB than the declared 1 MiB floor) is not a
measured value.

**Row-integrity follow-up (open, low-confidence signal).** One dev answer flagged
`Retención de IVA (información incompleta en el fragmento)`, showing 3 of 12 fields — a
possible chunk-boundary cut despite the terminal-period snap this spec's C1 projection relies
on to keep chunk boundaries at row edges. Inconclusive: the next chunk may hold the same row
complete and simply was not retrieved by top-k search. Worth one follow-up check before the
CSV ingestion change (`ingest-csv-source-type`) reuses the same C1 projection, since it would
inherit the same failure mode if real.

**Adjacent, out-of-scope limitation (not a defect of this capability).** Aggregation-style
queries (e.g. "total debits") retrieve only the top-k chunks, never all rows, so an aggregate
answer can be an order of magnitude off despite high reported confidence. This affects JSON
ingestion equally and is tracked as a separate, higher-priority change — it is not an XLSX
memory-bound gap.
