# Tasks — `ingesta-pptx`

Carril **Medio** (capability nueva de ingesta; sin migración, sin auth/RLS): spec + tasks, sin
`proposal` ni `design`. Fuente autoritativa: `specs/text-parsers/spec.md` (ADDED `pptx-parser`,
`pptx-projection-bounds`, `pptx-format-registration`), `specs/archive-decompression-bound/spec.md` y
`specs/sources-management/spec.md` (MODIFIED). Un lote, escritor único, rama `feat/ingesta-pptx`.

- **Strict TDD**: cada unidad arranca con su test en RED observado y recién después GREEN.
- EOL por archivo: los archivos nuevos son LF; `settings.py`, `formats.py`, `parser_factory.py`, los
  tres tests de drift, `NewAreaSourceModal.test.tsx`, `pendientes.md` y `estado-actual.md` son CRLF
  en el árbol de trabajo. Verificado con `git diff --stat` proporcional.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas (medidas) | ~2400 (archivos nuevos ~2260: tests y corpus, parser + bounds, specs; ~150 en archivos existentes) |
| Riesgo de presupuesto 400 líneas | High — aceptado: PR único (`size:exception`, preferencia del usuario) |
| Entrega | PR único sobre `dev` |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: High

## Fase 1 — Lote único

- [x] 1.1 **Corpus.** `tests/support/pptx_corpus.py`: constructor de paquetes PPTX a mano (`zipfile`
  + XML con los namespaces `p:`/`a:`/`r:` de ECMA-376, `[Content_Types].xml`, rels) y
  `verify_package_shape`. Corpus de ataque: bomba zip, miembros de más, DTD con entidad, billion
  laughs, XXE, relaciones externas, anidamiento profundo, inundación de elementos, texto gigante.
- [x] 1.2 **Parser.** RED: `tests/unit/test_pptx_parser.py` (34 tests, `ModuleNotFoundError`).
  GREEN: `pptx_parser.py` + `pptx_bounds.py`, sin dependencias nuevas.
- [x] 1.3 **Settings.** `pptx_max_slides`, `pptx_max_part_bytes`, `pptx_max_part_elements`,
  `pptx_max_xml_bytes`, `pptx_max_shapes`, `pptx_max_group_depth`, `pptx_max_output_bytes`.
- [x] 1.4 **Registro y drift gates.** RED: tres tests nuevos (`test_text_parsers.py`,
  `test_formats_contract.py`). GREEN: `_REGISTRY`, `_FORMAT_META`, comentario de roadmap ("OCR"
  queda), PPTX NO tabular en `tests/unit/rag/test_tabular_formats.py`.
- [x] 1.5 **Techo de memoria.** `tests/unit/test_pptx_memory_ceiling.py` (`pytest.mark.memory`,
  archivo aparte porque tarda 70-130 s bajo `tracemalloc`). Pico medido 122,9 MiB contra techo de
  160 MiB.
- [x] 1.6 **Mutaciones** (M1 sin `archive_bounds`, M2 parser XML de la stdlib, M3 orden por nombre
  de archivo, M4 retener el DOM de la diapositiva durante las notas, M5 sin punto terminal): cada
  mutante muere por aserción (rc=1).
- [x] 1.7 **Frontend.** `NewAreaSourceModal.test.tsx`: el ejemplo de extensión no registrada pasa de
  `presentacion.pptx` a `video.mp4`.
- [x] 1.8 **Docs.** `docs/architecture/estado-actual.md` (lista de formatos, bound OOXML);
  `docs/planning/pendientes.md` (I-01 queda solo por OCR, nota en I-07, nuevo I-08).
- [x] 1.9 **Gates**: `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`, `npm run lint`,
  `npm run typecheck`, vitest del modal, `python scripts/check-spec-citations.py`, `task ci:validate`.

## Corrección RISK-001 (transacción única, post-review)

- [x] 2.1 **Forma de los nombres XML.** `pptx_bounds.py`: tope de bytes por etiqueta sobre los bytes
  crudos (`_MarkupScanner`, rechaza UTF-16), URI de namespace acotada al declararse, largo de nombre
  expandido, nombres distintos por parte (nombres, prefijos y URIs) y atributos por parte
  (declaraciones incluidas). Settings `pptx_max_tag_bytes`, `pptx_max_xml_name_chars`,
  `pptx_max_part_distinct_names`, `pptx_max_part_attributes`. Ver `reviews/ledger.md`.
- [x] 2.2 **Tope de miembros propio.** `pptx_max_members = 8192` pasado a `archive_bounds` con la
  etiqueta `pptx_max_members`; `ooxml_max_members` sigue en 1024 para DOCX/XLSX.
- [x] 2.3 **Techo de memoria** extendido con el caso `name_shapes_at_caps`; mutaciones de cada guarda.

## Corrección SCOPED-001 (segunda transacción, autorizada por el usuario)

- [x] 3.1 **Regla del byte NUL.** `_MarkupScanner.feed` rechaza todo fragmento con un byte 0x00 antes
  de que el parser lo reciba; reemplaza la detección de UTF-16 por los dos primeros bytes, que no
  cubría UTF-16 sin BOM con espacio inicial. Ver `reviews/ledger.md`.

## Integración

No existe un test de integración de punta a punta de XLSX (upload → worker → chunks): los únicos tests
de integración que nombran XLSX son de la guarda de agregación. La cobertura de PPTX queda en el nivel
unitario, igual que XLSX.

## Notas para el archivo (prosa no normativa de specs vigentes)

- `openspec/specs/aggregate-query-guard/spec.md` (~L214): "the next roadmap item is
  `ingest-csv-source-type` (then PPTX, then OCR)" — CSV y PPTX ya están; pasar a "then OCR" o anotar
  que PPTX se registró como NO tabular por `ingesta-pptx`.
- `openspec/specs/archive-decompression-bound/spec.md`, `## Purpose`: "DOCX today, XLSX/PPTX intended
  reuse" pasa a "DOCX, XLSX and PPTX" (también anotado en el delta).
