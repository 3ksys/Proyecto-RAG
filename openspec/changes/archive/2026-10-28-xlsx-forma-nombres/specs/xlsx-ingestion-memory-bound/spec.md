# Delta for xlsx-ingestion-memory-bound

Base: `openspec/specs/xlsx-ingestion-memory-bound/spec.md`. Cambio `xlsx-forma-nombres` (carril
**Medio**: corrección de seguridad en un parser de entrada no confiable, sin migración ni auth;
spec + tasks, sin `proposal` ni `design`). Ítem S-07 de `docs/planning/pendientes.md`.

**Problema.** El costo de una parte XML no es solo sus bytes: es también la FORMA de sus nombres, el
mecanismo de RISK-001 de `ingesta-pptx`. openpyxl parsea las cadenas compartidas y las hojas con
expat (`iterparse` de defusedxml), que conserva cada nombre expandido distinto `{uri}local` durante
toda la parte, y el manifiesto, el libro, las relaciones y los estilos con lxml (`fromstring`), cuya
verificación de atributos duplicados es cuadrática en los atributos de una etiqueta. Ninguna de las
dos lecturas puede engancharse. Medido sobre `XLSXParser.parse` antes del cambio, con los topes
vigentes:

| forma | parte | bytes de la parte | pico `tracemalloc` | pico RSS | tiempo |
|---|---|---|---|---|---|
| URI de 128 KiB × 400 nombres distintos | cadenas compartidas, hoja o manifiesto | 0,13 MiB | 101 MiB | 105 MiB | 0,1–0,4 s |
| URI de 128 KiB × 2000 nombres distintos | hoja | 0,15 MiB | 752 MiB | 782 MiB | 1,7 s |
| URI de 128 KiB × 400 nombres distintos | estilos o libro (lxml) | 0,13 MiB | 0,7 MiB | 1,4 MiB | 0,1 s |
| un nombre en una URI de 128 KiB × 20.000 | cadenas compartidas / hoja | 0,25 MiB | 3,9 / 5,6 MiB | — | 6,6 / 12,2 s |
| un nombre en una URI de 128 KiB × 20.000 | estilos / libro (lxml) | 0,25 MiB | 0,8 MiB | — | 3,1 / 4,0 s |
| un elemento con 400.000 atributos | cadenas compartidas / hoja | 4,5 MiB | 117 MiB | 120 MiB | 0,6 / 1,2 s |
| un elemento con 400.000 atributos | estilos / libro (lxml) | 4,5 MiB | — | — | > 600 s |
| un elemento con 40.000 atributos | estilos / libro (lxml) | 0,41 MiB | 2 MiB | 12 MiB | 10,3 / 9,7 s |

El manifiesto lo parsea primero `xlsx_bounds` con el mismo `iterparse`: sus topes de bytes (512 KiB) y
de elementos (1024) no acotan la forma. lxml no amplifica la memoria por la URI (guarda una
declaración por namespace), pero reconstruye `{uri}local` en cada lectura de `.tag` y verifica los
atributos duplicados de una etiqueta en tiempo cuadrático.

Después del cambio, cada fila se rechaza en 0,06 s como máximo, con pico de 3 MiB (`tracemalloc`) y
7 MiB (RSS); la peor forma que los topes todavía admiten —URI de 240 caracteres × 4000 nombres— pica
en 4,7 MiB en las cadenas compartidas y 9,3 MiB en la hoja.

Una parte UTF-16 sin BOM que empieza con espacio, además, desalinea cualquier conteo de etiqueta que
lea bytes UTF-8 (SCOPED-001 de `ingesta-pptx`).

**Decisión.** Un guard de forma compartido con PPTX (`xml_shape_guard`) se aplica a los BYTES de cada
parte antes de que cualquier parser los vea, y el libro se abre con los mismos tres pasos de
`openpyxl.load_workbook` sobre un archivo zip cuyo `open()`/`read()` pasan cada miembro por el guard.
Se descartó una pasada previa sobre todos los miembros: elegir miembros por nombre es evadible
(openpyxl abre lo que apunte una relación, con cualquier nombre), y validar todos los miembros XML
rechazaría partes que openpyxl nunca lee (VML, SVG con DTD o con trazados largos) y descomprimiría el
paquete otra vez.

## ADDED Requirements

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

## MODIFIED Requirements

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
