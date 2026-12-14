# Tareas: cliente-tema-principal

Carril **Chico**: sin migración, sin capability nueva, sin auth/RLS, sin cambios de frontend ni de
chart. Strict TDD. Rutas relativas a `apps/backend/`. Delta: `specs/client-catalog-extraction/spec.md`.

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

## 3. Reproceso del corpus — PENDIENTE de decisión

- [ ] 3.1 El backfill **no** reprocesa por `extractor_version`: `_SELECT_PENDING_SOURCES`
  (`infrastructure/persistence/postgres/client_catalog_repository.py`) excluye toda fuente con
  `status = 'done'` en `ce.source_version = s.version`, sin mirar `ce.extractor_version`. Opciones:
  (a) agregar `AND ce.extractor_version = :extractor_version` a esa subconsulta, pasando la versión
  vigente por el puerto, con test de integración (requiere Docker); (b) reprocesar en dev por otro
  camino (reingesta). Decide el orquestador.

## 4. Verificación

- [x] 4.1 Tests dirigidos, `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`.
- [x] 4.2 Mutación del chequeo 0: conservar `mention` (4 rojos) y descartar solo `mention` (6 rojos);
  restaurado desde backup y verificado por hash.
- [ ] 4.3 Suite completa (fase de gates, con Docker).
