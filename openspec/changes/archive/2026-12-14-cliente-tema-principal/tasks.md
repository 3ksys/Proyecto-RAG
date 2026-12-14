# Tareas: cliente-tema-principal

Carril **Chico**: sin migración, sin capability nueva, sin auth/RLS, sin cambios de frontend ni de
chart. Strict TDD. Rutas relativas a `apps/backend/`. Deltas: `specs/client-catalog-extraction/spec.md`,
`specs/client-document-inventory/spec.md` y `specs/reingestion/spec.md` (estos dos, por la corrección 5).

## 1. Atribución solo por tema principal

- [x] 1.1 RED: tests de la guarda para `role = mention`, rol ausente/desconocido (falla cerrada) y lista
  mixta (`tests/unit/services/test_client_attribution.py`); el helper `_item` pasa
  `role="main_subject"` por defecto para que los tests previos sigan aislando su chequeo.
- [x] 1.2 RED: tests del caso de uso para el esquema con `role` requerido, lista mixta, ítem sin rol y
  re-extracción con solo menciones (`tests/unit/use_cases/test_extract_source_clients.py`).
- [x] 1.3 GREEN: `ExtractedClientItem.role` y chequeo 0 en `guard_attributions`
  (`application/services/client_attribution.py`), antes de la consolidación de alias.
- [x] 1.4 GREEN: campo `role` (`enum main_subject|mention`, requerido) en `_RECORD_CLIENTS_TOOL`,
  explicación en `_SYSTEM_PROMPT` y lectura en `_parse_items`
  (`application/use_cases/extract_source_clients.py`).
- [x] 1.5 Fixtures de payload con `role: main_subject` en `tests/unit/test_extract_source_clients_job.py`,
  `tests/unit/test_backfill_client_catalog.py` y `tests/integration/test_client_extraction.py`
  (este último sin ejecutar: Docker abajo; corre en la fase de gates).

## 2. Versión del extractor

- [x] 2.1 `EXTRACTOR_VERSION = "v2"`; aserciones `"v1"` de estado actualizadas a `"v2"`.
- [x] 2.2 Una re-extracción con solo menciones llama a `replace_links([])` y registra `done`
  (`test_an_extraction_of_only_mentions_replaces_previous_links_with_nothing`).

## 3. Reproceso del corpus (opción (a), decidida por el orquestador)

- [x] 3.1 `_SELECT_PENDING_SOURCES` exige `ce.extractor_version = :extractor_version` dentro del
  `NOT EXISTS`: una fila de un extractor anterior (`done` o `failed`) no bloquea. Parámetro
  `extractor_version` requerido en `ClientCatalogRepositoryPort.list_sources_needing_extraction`
  y en el adaptador; `backfill_client_catalog.py` pasa `EXTRACTOR_VERSION` del módulo del caso de uso.
  `client_extractions` tiene PK `source_id` y `record_status` hace `ON CONFLICT (source_id) DO
  UPDATE`, así que la escritura en `v2` sobrescribe la fila `v1` (no conflicto, no dos filas).
- [x] 3.2 Integración: `test_backfill_reselects_sources_extracted_by_an_older_extractor_version`;
  el helper `Org.link` y la fila `failed` de la prueba de selección siembran el extractor vigente.
- [x] 3.3 Mutación: quitar la condición de `extractor_version` pone rojo el test de 3.2 por aserción.

## 4. Verificación

- [x] 4.1 Tests dirigidos, `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`.
- [x] 4.2 Mutación del chequeo 0: conservar `mention` (4 rojos) y descartar solo `mention` (6 rojos);
  restaurado desde backup y verificado por hash.
- [x] 4.3 Integración dirigida con `KB_REQUIRE_INTEGRATION=1` (catálogo, extracción, inventario,
  migración): 44 passed, 0 skipped.
- [x] 4.4 Suite completa (fase de gates): backend completo sobre `4336efc3`, 4721 passed y 1 skip
  exento declarado; tras la corrección (`7a8320b7`, `af382601`, `ccbdf89d`), integración de todo archivo
  que toca las tablas cambiadas con `KB_REQUIRE_INTEGRATION=1`: 50 passed, 0 skipped. No se re-corrió la
  suite completa tras la corrección (reconciliado en el archivado por indicación del orquestador).

## 5. Corrección del review (RELI-001, RELI-002, RELI-003)

- [x] 5.1 RED: integración en `tests/integration/test_client_inventory_reader.py`:
  `test_inventory_does_not_list_links_written_by_an_older_extractor`,
  `test_a_source_extracted_by_an_older_extractor_keeps_the_catalog_incomplete` (`done`/`failed` de `v1`),
  `test_a_failed_current_extraction_hides_the_links_it_could_not_replace` y
  `test_attribution_sample_population_is_exactly_what_the_inventory_lists`; el helper `Org.source` y la
  siembra de `test_inventory_query.py` escriben el `EXTRACTOR_VERSION` vigente. 5 rojos por aserción.
- [x] 5.2 GREEN: `_LINKS` (`client_inventory_reader.py`) y `_FETCH_LINKS` (`client_attribution_sample.py`)
  exigen una fila `done` del extractor vigente en la misma `source_version` del vínculo; `_INCOMPLETE`
  exige `ce.extractor_version` vigente para que una fila sea terminal. La versión se importa de
  `extract_source_clients.EXTRACTOR_VERSION` (infrastructure puede depender de application; ningún
  contrato de `lint-imports` lo prohíbe). Se compara contra `sc.source_version` y no contra
  `s.version` para conservar `reingestion §la-reingesta-recalcula-la-atribucion-de-clientes`
  (`test_inventory_keeps_previous_links_and_notes_during_reextraction`).
- [x] 5.3 RELI-003: `test_the_tool_schema_requires_a_main_subject_or_mention_role` afirma la distinción y
  los ejemplos del prompt; quitar "a status meeting" del prompt lo pone rojo por aserción.
- [x] 5.4 Mutación (restaurada desde backup tomado justo antes, verificada por hash): quitar la condición
  de `extractor_version` del listado (2 rojos), de `_INCOMPLETE` (3 rojos) y de la muestra (1 rojo).
- [x] 5.5 Deltas de `client-document-inventory` y `reingestion`; requirement de medición en el delta de
  `client-catalog-extraction`.
