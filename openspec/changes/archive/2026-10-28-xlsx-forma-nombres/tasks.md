# Tasks — `xlsx-forma-nombres`

Carril **Medio** (corrección de seguridad en un parser de entrada no confiable; sin migración, sin
auth/RLS): spec + tasks, sin `proposal` ni `design`. Ítem S-07 de `docs/planning/pendientes.md`.
Fuente autoritativa: `specs/xlsx-ingestion-memory-bound/spec.md` (ADDED `xlsx-xml-name-shape-bound`,
MODIFIED `xlsx-zip-container-bound-reuse`) y `specs/text-parsers/spec.md` (MODIFIED `xlsx-parser`).
Un lote, escritor único, sobre la rama `feat/ingesta-pptx` (reutiliza código PPTX que todavía no está
en `dev`; PR único).

- **Strict TDD**: cada unidad arranca con su test en RED observado y recién después GREEN.
- EOL por archivo: los archivos nuevos son LF; `settings.py`, `xlsx_bounds.py`, `xlsx_parser.py`,
  `xlsx_attack_corpus.py`, `test_xlsx_parser.py`, `test_xlsx_bounds.py` y `pendientes.md` son CRLF en
  el árbol de trabajo; `pptx_bounds.py`, `pptx_corpus.py` y `test_pptx_parser.py` son LF. Verificado
  con `git diff --stat` proporcional.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas (medidas) | ~2000 (archivos nuevos ~1200: guard, sus tests, medición compartida, specs y tasks; +530/−270 en archivos existentes, de las cuales −185 son el scanner que sale de `pptx_bounds.py`) |
| Riesgo de presupuesto 400 líneas | High — aceptado: PR único (`size:exception`, preferencia del usuario) |
| Entrega | PR único junto con `ingesta-pptx` |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: High

## Fase 1 — Lote único

- [x] 1.1 **Reproducción sobre el camino real.** `XLSXParser.parse` con las formas A (URI larga ×
  nombres distintos), B (nombre largo repetido), C (inundación de atributos en un elemento) y D (UTF-16
  sin BOM) en cadenas compartidas, hoja, estilos, libro y manifiesto, con `tracemalloc` y RSS. Backend
  XML de openpyxl 3.1.5 aquí: `iterparse` de defusedxml (expat) para cadenas compartidas y hojas;
  `fromstring` de lxml 6.1.1 / libxml2 2.11.9 (`resolve_entities=False`) para manifiesto, libro,
  relaciones, estilos y propiedades. Tabla en el delta de `xlsx-ingestion-memory-bound`.
- [x] 1.2 **Guard compartido.** RED: `tests/unit/test_xml_shape_guard.py` (`ModuleNotFoundError`).
  GREEN: `infrastructure/parsers/xml_shape_guard.py` — `MarkupScanner` (movido de `pptx_bounds.py`,
  mismos mensajes), `XmlShapeGuard` (expat solo con handlers, sin árbol, sobre los bytes),
  `GuardedPartStream`, `GuardedZipFile` y `could_start_xml_document`. El scanner, que recorría
  etiqueta por etiqueta en Python, saltea ahora a velocidad de C las corridas de etiquetas cortas (una
  etiqueta nunca contiene `<`, así que mide como mucho la distancia al `<` siguiente) y mide exacto
  solo donde una etiqueta puede llegar al tope: 26 s → 1,2 s en una hoja de 85 MB y 11 millones de
  etiquetas.
- [x] 1.3 **XLSX.** RED: 35 tests nuevos o modificados en `test_xlsx_parser.py` (24 `DID NOT RAISE`,
  7 con otro mensaje, 3 espías sin `_load_workbook`, 1 `load_workbook` sin guard). GREEN:
  `xlsx_parser._load_workbook` (los tres pasos de `load_workbook` sobre `GuardedZipFile`), guard sobre
  el `[Content_Types].xml` de `xlsx_bounds`, settings `xlsx_max_tag_bytes`, `xlsx_max_xml_name_chars`,
  `xlsx_max_part_distinct_names`. Corpus en `tests/support/xlsx_attack_corpus.py`; medición de forma
  movida a `tests/support/xml_shape.py` (compartida con el corpus PPTX).
- [x] 1.4 **PPTX sobre el guard compartido.** `pptx_bounds.py` conserva bytes por parte, bytes
  acumulados, elementos y atributos; la forma de los nombres la aplica `XmlShapeGuard`. Mensajes
  idénticos; los tests PPTX pasan sin cambios salvo el helper `_scan`, que construye el scanner
  compartido.
- [x] 1.5 **Mutaciones** (M1 sin guard en el zip de XLSX: 25 fallan; M2 sin regla NUL: 16, PPTX y
  XLSX; M3 sin tope de URI al declararse: 15, PPTX y XLSX; M4 el atajo del scanner admite una
  distancia igual al tope: 2): cada mutante muere por aserción (rc=1, ningún error de colección),
  restaurado con `cp` y verificado por sha256.
- [x] 1.6 **Techos de memoria y sobrecosto.** `test_xlsx_memory_ceiling.py` y
  `test_pptx_memory_ceiling.py`, una corrida: 11 passed en 26 min, con `KB_REQUIRE_INTEGRATION=1`.
  Sobrecosto del guard en `XLSXParser.parse`, sin `tracemalloc`, dos corridas por lado contra el
  código de `HEAD`: hoja densa de 220.000 × 12 (los fixtures del techo) 29,4 → 35,0 s (+19 %);
  `output_cap` 200.000 × 12, 17,2 → 21,0 s (+22 %); cadenas compartidas en el tope con dos filas,
  3,3 → 3,3 s (ruido). Los 41 libros reales: misma proyección byte a byte y 5,6 → 5,8 s en total.
- [x] 1.7 **Docs.** `docs/planning/pendientes.md`: S-07 implementado (pendiente de archivar).
- [x] 1.8 **Gates**: `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`,
  `python scripts/check-spec-citations.py`, `task ci:validate`.

## Notas para el archivo

- `openspec/specs/xlsx-ingestion-memory-bound/spec.md`: agregar `xlsx-xml-name-shape-bound` y
  reemplazar `xlsx-zip-container-bound-reuse`; `openspec/specs/text-parsers/spec.md`: reemplazar
  `xlsx-parser`.
- El `## Purpose` de `xlsx-ingestion-memory-bound` enumera las fases acotadas (tabla de cadenas
  compartidas y proyección): agregar la forma de los nombres XML de toda parte que se parsea.
