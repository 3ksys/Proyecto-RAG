# Spec: opensearch-bm25-indexing

> **Capability:** `opensearch-bm25-indexing`
> **Origen:** `openspec/changes/bloque-4-embeddings/specs/opensearch-bm25-indexing/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-4-embeddings`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `opensearch-bm25-indexing` |
| Change | `bloque-4-embeddings` |
| Tarea roadmap | B4.5 |
| Trazabilidad proposal | §What Changes §5 "`SearchPort` → `OpenSearchSearchAdapter` (BM25, write-only)"; §Riesgos R9 (acoplar B4 al read-path), R10 (vendor SDK fuera del adaptador); §Decisiones cerradas D5 (alcance write-only), D9 (metadata multi-tenant en cada doc) |
| Decisiones resueltas | **D5**: alcance **write-only** — `index()` y `delete()` se usan en B4; `lexical_search()` queda implementado pero su uso (query) es B5. **No** se extiende `SearchPort` con `vector_search`/`semantic_search`. El mapping del índice incluye `text` (analizado BM25) + metadata `org_id`, `project_id`, `source_id`, `chunk_index`, `language` para el filtrado futuro de B5. `opensearch-py` MUST estar confinado al adaptador (`forbidden_modules` via `import-linter`). |
| ADR relacionados | ADR-001 (hexagonal estricto — vendor SDK detrás del puerto), D5 (write-only scope), propuesta de ADR-025 (OpenSearch indexing strategy) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/adapters/search/opensearch_search_adapter.py` (nuevo), `apps/backend/src/mobeats_kb/infrastructure/adapters/search/__init__.py` (nuevo), `apps/backend/pyproject.toml` (dep `opensearch-py` + `forbidden_modules` entry) |
| Depende de | B4.0 (decisiones-gate cerradas), B3 (`SearchPort` ABC existente con `index`/`lexical_search`/`delete`) |
| Habilita | B4.7 (integración en el use case/worker post-chunking — llama `search_port.index()` tras `persist_chunks`), B5 (retrieval BM25 — `lexical_search` real) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/integration/test_opensearch_bm25_indexing.py -v --tb=short` con OpenSearch real (testcontainers) |

---

## Nota de testing (Strict TDD)

Esta capability usa OpenSearch real via testcontainer. Los tests de integración DEBEN:

- Levantar un contenedor OpenSearch (imagen `opensearchproject/opensearch:2.x`) via `testcontainers`.
- Usar el `OpenSearchSearchAdapter` concreto apuntando al contenedor — nunca mocks del cliente.
- Verificar el mapping real del índice (no solo que `index()` no lanza excepción).
- Los tests de write-path (index/delete) DEBEN existir y fallar (RED) antes de implementar el adaptador; la implementación los hace pasar (GREEN).
- `lexical_search` DEBE estar implementado en el adaptador (GREEN) pero NO se testea su retrieval en B4 — ese test se escribe en B5 con fixtures de chunks reales.

Secuencia TDD:
1. `test_adapter_indexes_document_in_opensearch` — RED (adaptador no existe).
2. Implementar `OpenSearchSearchAdapter` con `index()` → GREEN.
3. `test_index_creates_mapping_with_bm25_text_and_tenant_metadata` — RED (mapping sin analizar).
4. Definir mapping explícito en `ensure_index()` → GREEN.
5. `test_adapter_deletes_document_by_id` — RED (delete no implementado).
6. Implementar `delete()` → GREEN.
7. Tests de contratos del port y confinamiento de la dependencia → GREEN.

Runner: `uv run pytest apps/backend/tests/integration/test_opensearch_bm25_indexing.py -v --tb=short`

---

## Requirements

### Requirement: adaptador-opensearch-implementa-searchport

`OpenSearchSearchAdapter` MUST implementar completamente el ABC `SearchPort` (puerto existente en `ports/search_port.py`). El adaptador MUST vivir en `infrastructure/adapters/search/`. La dependencia `opensearch-py` (cliente async) MUST ser declarada en `pyproject.toml` y MUST estar confinada al adaptador mediante `forbidden_modules` en `import-linter` — NUNCA importada en dominio ni en capa de aplicación (R10). El adaptador MUST recibir la URL base de OpenSearch por constructor (inyectada desde settings), nunca hardcodeada.

#### Scenario: adaptador indexa un documento en OpenSearch

- **GIVEN** un `OpenSearchSearchAdapter` instanciado apuntando a OpenSearch real (testcontainer)
- **AND** un `index_name = "chunks-org-abc123"`, `doc_id = "chunk-uuid-1"`, `document = {"text": "inteligencia artificial", "org_id": "uuid-org-A", "project_id": "uuid-proj-1", "source_id": "uuid-src-1", "chunk_index": 0, "language": "es"}`
- **WHEN** se llama `await adapter.index(index_name, doc_id, document)`
- **THEN** el documento MUST existir en el índice OpenSearch con `_id = doc_id`
- **AND** los campos `org_id`, `project_id`, `source_id`, `chunk_index`, `language` MUST estar almacenados tal como fueron enviados
- _Verificación pytest:_ `test_adapter_indexes_document_in_opensearch`

#### Scenario: adaptador es una implementación válida del SearchPort ABC

- **GIVEN** la clase `OpenSearchSearchAdapter`
- **WHEN** se instancia y se verifica el tipo
- **THEN** `isinstance(adapter, SearchPort)` es `True`
- **AND** todos los métodos abstractos (`index`, `lexical_search`, `delete`) están implementados
- _Verificación pytest:_ `test_opensearch_adapter_implements_search_port`

#### Scenario: opensearch-py no puede importarse fuera del adaptador

- **GIVEN** el proyecto con `import-linter` configurado y `forbidden_modules = ["opensearchpy"]` para dominio y aplicación
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 — ningún módulo fuera de `infrastructure/adapters/search/` importa `opensearchpy`
- _Verificación:_ **no es un pytest — lo verifica el gate de CI.** `uv run lint-imports` (job de `.gitlab/ci/lint.yml` y `task backend:lint`), contrato
  *Domain/application/ports/rag are pure (no external SDKs)* (`apps/backend/pyproject.toml`, `[tool.importlinter]`), que lista `opensearchpy` en `forbidden_modules`.
  El contrato cubre `domain`, `application`, `ports` y `rag`; `api/` no está en sus
  `source_modules`, así que lo que el THEN afirma de "ningún módulo fuera de infra" fuera de esas
  cuatro capas se cumple hoy por inspección (grep), no por el gate. Antes citaba `test_lint_imports_opensearch_py_confined_to_adapter`, que nunca existió (auditoría de citas 2026-12-15).

---

### Requirement: mapping-indice-bm25-con-metadata-multi-tenant

El adaptador MUST crear (o confirmar la existencia de) el índice con un **mapping explícito** antes de indexar el primer documento. El mapping MUST definir:
- `text`: campo analizado con el analyzer BM25 por defecto de OpenSearch (`standard` o `english`/`spanish` según el campo `language`) — tipo `text`.
- `org_id`, `project_id`, `source_id`: tipo `keyword` (filtrado exacto en B5, sin analizar).
- `chunk_index`: tipo `integer`.
- `language`: tipo `keyword`.

El método `ensure_index(index_name)` (o equivalente privado) MUST ser idempotente — si el índice ya existe, MUST NOT lanzar excepción. El adaptador MUST llamar a `ensure_index` en `index()` antes de indexar si el índice aún no existe, o MUST crearlo como precondición en la inicialización del worker.

#### Scenario: mapping del índice tiene campo text analizado BM25

- **GIVEN** `OpenSearchSearchAdapter` que llama `ensure_index("chunks-test")` contra OpenSearch real
- **WHEN** se consulta el mapping del índice vía `GET /chunks-test/_mapping`
- **THEN** el campo `text` MUST tener `"type": "text"` con un analyzer configurado (no `keyword`)
- **AND** los campos `org_id`, `project_id`, `source_id`, `language` MUST tener `"type": "keyword"`
- **AND** el campo `chunk_index` MUST tener `"type": "integer"`
- _Verificación pytest:_ `test_index_creates_mapping_with_bm25_text_and_tenant_metadata`

#### Scenario: ensure_index es idempotente — segundo llamado no lanza excepción

- **GIVEN** un índice `"chunks-idempotent-test"` ya creado por el adaptador
- **WHEN** se llama `ensure_index("chunks-idempotent-test")` una segunda vez
- **THEN** NO se lanza ninguna excepción
- **AND** el índice sigue existiendo con el mismo mapping
- _Verificación pytest:_ `test_ensure_index_is_idempotent`

---

### Requirement: metadata-multi-tenant-en-cada-documento

Cada documento indexado MUST contener los campos `org_id`, `project_id`, `source_id`, `chunk_index` y `language`. Estos campos MUST ser almacenados como `keyword` para permitir el filtrado exacto en B5 (`term` query). El adaptador MUST aceptar el `document` dict tal como lo provee el use case (sin transformación de naming). SHOULD NOT agregar campos fuera del contrato del `document` dict recibido.

#### Scenario: documento indexado preserva todos los campos de metadata multi-tenant

- **GIVEN** un documento con `org_id = "uuid-org-A"`, `project_id = "uuid-proj-1"`, `source_id = "uuid-src-99"`, `chunk_index = 3`, `language = "en"`, `text = "hello world"`
- **WHEN** `await adapter.index("chunks-mt-test", "doc-id-xyz", document)` completa
- **AND** se recupera el documento vía `GET /chunks-mt-test/_doc/doc-id-xyz`
- **THEN** el documento recuperado contiene exactamente los campos enviados sin modificación
- **AND** `_id == "doc-id-xyz"`
- _Verificación pytest:_ `test_indexed_document_preserves_all_tenant_metadata`

#### Scenario: documento de org-A indexado no interfiere con documentos de org-B

- **GIVEN** dos documentos indexados: `doc-A` con `org_id = "uuid-org-A"` y `doc-B` con `org_id = "uuid-org-B"` en el mismo índice
- **WHEN** se ejecuta una query `term` filtrando `org_id = "uuid-org-A"`
- **THEN** solo `doc-A` aparece en los resultados
- **AND** `doc-B` NO aparece
- _Verificación pytest:_ `test_keyword_filter_by_org_id_isolates_tenant_documents`

> **Nota**: este scenario verifica la CAPACIDAD del campo keyword para filtrar (es una query directa a OpenSearch), no el `lexical_search` del puerto — ese método es B5. El test puede usar el cliente `opensearch-py` directamente en el fixture del test para ejecutar la query term, sin pasar por el método `lexical_search` del adaptador.

---

### Requirement: delete-elimina-documento-del-indice

El método `delete(index_name, doc_id)` MUST eliminar el documento con `_id = doc_id` del índice OpenSearch. Si el documento no existe, MUST NOT lanzar excepción (idempotente ante delete de doc inexistente). La operación MUST ser `async`.

#### Scenario: delete elimina un documento existente del índice

- **GIVEN** un documento con `doc_id = "chunk-to-delete"` previamente indexado en `"chunks-delete-test"`
- **WHEN** se llama `await adapter.delete("chunks-delete-test", "chunk-to-delete")`
- **THEN** el documento MUST NOT existir en el índice (`GET /chunks-delete-test/_doc/chunk-to-delete` retorna 404)
- _Verificación pytest:_ `test_adapter_deletes_document_by_id`

#### Scenario: delete de documento inexistente no lanza excepción

- **GIVEN** un índice `"chunks-delete-test"` que NO contiene el documento `"non-existent-doc"`
- **WHEN** se llama `await adapter.delete("chunks-delete-test", "non-existent-doc")`
- **THEN** NO se lanza ninguna excepción
- _Verificación pytest:_ `test_delete_nonexistent_document_does_not_raise`

---

### Requirement: lexical-search-implementado-pero-uso-diferido-a-b5

El método `lexical_search(index_name, query, size, filters)` MUST estar **implementado** en el adaptador (no `raise NotImplementedError`, no `pass` que retorna `None` sin contrato). MUST retornar una lista de resultados en el formato que el `SearchPort` ABC define. Sin embargo, en B4 este método MUST NOT ser invocado desde el use case ni el worker de ingesta — su uso queda reservado para B5 (D5). No se escriben tests de retrieval en B4.

#### Scenario: lexical_search está implementado y retorna lista (contrato del puerto)

- **GIVEN** un `OpenSearchSearchAdapter` instanciado
- **WHEN** se inspecciona el método `lexical_search`
- **THEN** el método existe, es async, y su signatura es compatible con el `SearchPort` ABC
- **AND** `lexical_search` NO lanza `NotImplementedError`
- _Verificación pytest:_ `test_lexical_search_method_exists_and_is_not_stub`

> **Nota de reconciliación (proposal vs. scope)**: el proposal §D5 dice `lexical_search` "queda implementado pero su uso (query) es B5". Esta spec NO define scenarios de retrieval real (queries BM25 con fixtures de texto) — esos scenarios se escribirán en la spec de B5. El scenario anterior solo valida que el contrato del puerto está cumplido (no es `pass`/`NotImplementedError`) para que B4.7 pueda inyectar el adaptador sin romper el tipado. Si al momento de implementar B4 el equipo decide dejar `lexical_search` como `raise NotImplementedError` temporalmente, MUST documentarlo como deuda técnica en el ADR-025 propuesto.

---

### Requirement: adaptador-acepta-url-base-por-constructor-desde-settings

La URL base de OpenSearch (`http://opensearch-master:9200` en cluster local, configurable por values para AWS) MUST ser inyectada al adaptador por constructor. MUST NOT estar hardcodeada. El adaptador SHOULD leer la URL desde `settings.opensearch_url` (o equivalente). El worker `run_ingest_source` MUST instanciar el `OpenSearchSearchAdapter` con la URL de settings al igual que instancia el `OllamaEmbeddingAdapter`.

#### Scenario: adaptador instanciado con URL custom apunta al OpenSearch correcto

- **GIVEN** un `OpenSearchSearchAdapter(base_url="http://localhost:<port_testcontainer>")`
- **WHEN** se llama `await adapter.index("test-idx", "doc-1", {"text": "test", "org_id": "x", "project_id": "y", "source_id": "z", "chunk_index": 0, "language": "en"})`
- **THEN** el documento aparece en el OpenSearch del testcontainer — no en ningún endpoint hardcodeado
- _Verificación pytest:_ `test_adapter_uses_injected_base_url` (implícito en todos los tests de integración — el testcontainer proporciona la URL)
