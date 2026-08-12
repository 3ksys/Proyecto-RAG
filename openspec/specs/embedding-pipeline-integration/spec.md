# Spec: embedding-pipeline-integration

> **Capability:** `embedding-pipeline-integration`
> **Origen:** `openspec/changes/bloque-4-embeddings/specs/embedding-pipeline-integration/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-4-embeddings`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `embedding-pipeline-integration` |
| Change | `bloque-4-embeddings` |
| Tarea roadmap | B4.7 + B4.8 |
| Trazabilidad proposal | §What Changes §7 "Integración en el worker post-chunking"; §8 "Tests E2E (Strict TDD)"; §Riesgos R2 (re-embedding olvidado en re-ingestión), R5 (latencia embed dentro de txn), R6 (RLS en write del embedding); §Decisiones cerradas D4, D5, D7 |
| Decisiones resueltas | D4: embedding generado ANTES del INSERT, en el use case; D5: B4 es write-only — `SearchPort.vector_search` NO se extiende; D7: `embed_batch` corre DENTRO de la txn del worker con timeout agresivo; `embedding_port=None` y `search_port=None` preservan el comportamiento B3 idéntico (default None = gate B3 verde); re-ingestión (soft-delete + bump version) cubre la ruta de re-embedding (R2) |
| ADR relacionados | ADR-001 (hexagonal — ports/adapters, uso detrás de ABC), ADR-002 (defensa en profundidad — RLS fail-safe), ADR-017 (pgvector habilitado), ADR-021 (re-ingesta versioning+soft-delete), D1 (vector(1024)), D2 (HNSW m=16/ef_construction=64, parcial WHERE deleted_at IS NULL), D3 (/api/embed, embeddings plural), D7 (embed dentro de txn) |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py` (agregar `embedding_port`/`search_port` opcionales + embed + index), `apps/backend/src/mobeats_kb/infrastructure/workers/ingest.py` (instanciar e inyectar `OllamaEmbeddingAdapter` + `OpenSearchSearchAdapter`), `apps/backend/tests/integration/test_embedding_pipeline_integration.py` (nuevo — E2E con testcontainers) |
| Depende de | B4.2 (`OllamaEmbeddingAdapter`), B4.3 (migración `embedding vector(1024)` + índice HNSW), B4.4 (`persist_chunks` con columna `embedding`), B4.5 (`OpenSearchSearchAdapter`), B3.7 (`IngestDocumentUseCase` con inyección por constructor), B3.0 (gate GUC runtime) |
| Habilita | B5 (retrieval híbrido: cosine pgvector + BM25 OpenSearch + RRF — ambos sustratos quedan poblados por B4.7) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/integration/test_embedding_pipeline_integration.py -v --tb=short` con testcontainers Postgres+OpenSearch + Ollama fake (HTTP stub) |

---

## Nota de testing (Strict TDD)

Esta capability es el **cierre de B4**: integra todos los adaptadores nuevos (B4.2–B4.6) con el pipeline de ingesta existente (B3.7). Los tests de integración DEBEN:

- Usar Postgres real (testcontainer) con la migración B4 aplicada (`embedding vector(1024)`, índice HNSW).
- Usar OpenSearch real (testcontainer) contra el que `OpenSearchSearchAdapter` indexa.
- Usar un **Ollama fake** (HTTP stub — servidor AIOHTTP/HTTPX mínimo que responde `POST /api/embed` con el contrato `{embeddings: [[...1024 floats...]]}`) — NO una clase mock Python, para validar el contrato HTTP end-to-end del adaptador.
- Conectar con el rol `mobeats_app` (sin BYPASSRLS) — misma fixture de sesión que B3.

La secuencia Strict TDD para cada escenario nuevo:

1. El test FALLA en RED porque `ingest_document.py` aún no inyecta `embedding_port`/`search_port`.
2. Agregar los parámetros al constructor con `= None` → el test de regresión B3 pasa en GREEN sin tocar nada más.
3. Implementar el embed + index → los tests B4 nuevos pasan en GREEN.
4. REFACTOR si hay duplicación.

**Test de regresión B3 (crítico):** `test_b3_pipeline_unchanged_when_ports_are_none` DEBE pasar en GREEN desde el primer commit de B4.7 — es el gate que garantiza no romper B3.

Runner: `uv run pytest apps/backend/tests/integration/test_embedding_pipeline_integration.py -v --tb=short`

> **Nota de reconciliación (design.md ausente):** el archivo `openspec/changes/bloque-4-embeddings/design.md` no existe al momento de escribir esta spec. Se tomó el `proposal.md` como fuente de verdad para las decisiones D1–D7 y los riesgos R1–R10. Cuando el design se escriba, esta spec DEBE revisarse contra §Orden de operaciones en el use case y §Diagrama de secuencia del worker para confirmar que los escenarios de ordenamiento (embed-antes-del-INSERT, index-después-del-persist) no requieren ajuste. Si el design introduce un ADR que contradiga D7 (embed dentro de txn), el design GANA y los escenarios R5/D7 de esta spec se actualizan.

---

## Requirements

### Requirement: integracion-embed-index-en-use-case

`IngestDocumentUseCase` MUST aceptar `embedding_port: EmbeddingPort | None = None` y `search_port: SearchPort | None = None` como parámetros de constructor. Cuando `embedding_port` no es `None`, el use case MUST generar los embeddings de todos los chunks ANTES de llamar a `persist_chunks` (D4). Cuando `search_port` no es `None`, el use case MUST indexar cada chunk en OpenSearch DESPUÉS de `persist_chunks` (D5 write-only). El use case MUST depender ÚNICAMENTE de los puertos ABC — NUNCA de `aiohttp`, `httpx`, `opensearch-py` directamente (ADR-001).

#### Scenario: un documento ingestado produce chunks con embedding vector(1024) en pgvector

- **GIVEN** una `Source` válida con `source_type = "manual"` y texto de ~500 tokens, `org_id = <uuid-org-1>`, `project_id = <uuid-proj-1>`
- **AND** el Ollama fake responde `POST /api/embed` con `{"embeddings": [[<1024 floats>]]}` por chunk
- **AND** `OllamaEmbeddingAdapter` inyectado como `embedding_port`
- **AND** `OpenSearchSearchAdapter` inyectado como `search_port`
- **AND** Postgres con migración B4 aplicada (columna `embedding vector(1024)`, índice HNSW)
- **WHEN** el worker ejecuta `IngestDocumentUseCase.execute(source)`
- **THEN** cada fila en `chunks` tiene `embedding IS NOT NULL`
- **AND** `length(embedding) = 1024` (pgvector dimension)
- **AND** el índice HNSW `ix_chunks_embedding_hnsw` tiene `indexsize > 0` (confirmable vía `pg_indexes` + `pg_relation_size`)
- _Verificación pytest:_ `test_ingestion_produces_chunks_with_1024_dim_embedding_in_pgvector`

#### Scenario: un documento ingestado produce un doc indexado en OpenSearch BM25

- **GIVEN** el mismo setup del escenario anterior (Ollama fake + ambos ports inyectados)
- **WHEN** el worker ejecuta `IngestDocumentUseCase.execute(source)`
- **THEN** OpenSearch tiene exactamente `N` docs en el índice de chunks (uno por chunk)
- **AND** cada doc tiene los campos `org_id`, `project_id`, `source_id`, `chunk_index`, `language`, `text` no vacíos
- **AND** `org_id` del doc OpenSearch coincide con `<uuid-org-1>` (multi-tenancy en el índice)
- _Verificación pytest:_ `test_ingestion_indexes_chunks_in_opensearch_with_tenant_metadata`

#### Scenario: el embed corre DENTRO de la txn del worker (D7)

- **GIVEN** el `OllamaEmbeddingAdapter` inyectado con timeout agresivo (ej. 5 s)
- **AND** el Ollama fake introduce una demora de 100 ms por respuesta (dentro del timeout)
- **WHEN** el worker ejecuta el pipeline completo con `begin()` de SQLAlchemy abierto
- **THEN** el `embed_batch` es invocado dentro del bloque de transacción (verificable por spy/assert de orden de llamadas: `begin` → `set_tenant_guc` → `embed_batch` → `persist_chunks` → `commit`)
- **AND** la txn se cierra exitosamente sin `idle-in-transaction` visible
- _Verificación pytest:_ `test_embed_runs_inside_worker_transaction_d7`

#### Scenario: orden de operaciones es embed → persist → index

- **GIVEN** un source válido con `embedding_port` y `search_port` inyectados
- **WHEN** el pipeline ejecuta
- **THEN** `embed_batch` es invocado ANTES de `persist_chunks` (D4)
- **AND** `search_port.index()` es invocado DESPUÉS de `persist_chunks`
- **AND** si `embed_batch` falla (stub lanza excepción), `persist_chunks` NO es invocado y la txn hace rollback (no quedan chunks sin embedding en DB)
- _Verificación pytest:_ `test_operation_order_embed_persist_index`

---

### Requirement: regresion-b3-ports-none

Cuando `embedding_port=None` y `search_port=None`, el pipeline de B3 MUST comportarse de forma IDÉNTICA al comportamiento anterior (chunks persistidos con `embedding IS NULL`, cero llamadas a OpenSearch). Este es el gate de no-regresión más crítico de B4. NINGÚN cambio en `IngestDocumentUseCase` DEBE alterar el comportamiento de B3 cuando los puertos son `None`.

#### Scenario: embedding_port=None y search_port=None → pipeline B3 idéntico

- **GIVEN** una `Source` válida con `source_type = "manual"`
- **AND** `IngestDocumentUseCase` instanciado SIN pasar `embedding_port` ni `search_port` (ambos `None` por default)
- **WHEN** el worker ejecuta `execute(source)`
- **THEN** todos los chunks tienen `embedding IS NULL` en Postgres
- **AND** ningún cliente HTTP es llamado (Ollama fake no recibe requests)
- **AND** ningún doc es indexado en OpenSearch
- **AND** el conteo de chunks es el mismo que producía B3 antes de este bloque
- _Verificación pytest:_ `test_b3_pipeline_unchanged_when_ports_are_none`

#### Scenario: embedding_port=None con search_port inyectado → index sin embedding

- **GIVEN** `embedding_port=None` pero `search_port` inyectado
- **WHEN** el pipeline ejecuta
- **THEN** los chunks se persisten con `embedding IS NULL`
- **AND** los docs SÍ se indexan en OpenSearch (text + metadata, sin vector)
- **AND** no se lanza ninguna excepción
- _Verificación pytest:_ `test_search_port_alone_indexes_without_embedding`

#### Scenario: search_port=None con embedding_port inyectado → vectoriza sin indexar

- **GIVEN** `embedding_port` inyectado pero `search_port=None`
- **WHEN** el pipeline ejecuta
- **THEN** los chunks tienen `embedding IS NOT NULL` en Postgres
- **AND** OpenSearch no recibe ningún request de indexación
- **AND** no se lanza ninguna excepción
- _Verificación pytest:_ `test_embedding_port_alone_vectorizes_without_indexing`

---

### Requirement: reingesion-chunks-nuevos-vectorizados

Cuando un documento se re-ingesta (la `Source` tiene `version > 1`, los chunks anteriores tienen `deleted_at IS NOT NULL` después del soft-delete), los chunks NUEVOS (versión actual) MUST ser vectorizados. NO DEBEN quedar con `embedding IS NULL` después de la re-ingestión (R2). Esta es la mitigación explícita del riesgo R2 del proposal.

#### Scenario: re-ingestión produce chunks nuevos con embedding no nulo

- **GIVEN** una `Source` que fue ingestada en `version=1` (chunks v1 con `deleted_at IS NULL` y `embedding IS NOT NULL`)
- **AND** la Source se re-ingesta: los chunks v1 reciben `deleted_at = now()` (soft-delete) y la Source bumps a `version=2`
- **AND** `embedding_port` inyectado
- **WHEN** el pipeline ejecuta `execute(source)` para la re-ingestión
- **THEN** los chunks de `version=2` tienen `embedding IS NOT NULL` (no quedan como NULL)
- **AND** los chunks de `version=1` (soft-deleted) conservan su `deleted_at IS NOT NULL` sin modificarse
- **AND** el índice HNSW parcial (`WHERE deleted_at IS NULL`) solo contiene los chunks de versión activa
- _Verificación pytest:_ `test_reingestion_new_chunks_get_embedding_not_null`

#### Scenario: re-ingestión indexa solo los chunks nuevos en OpenSearch

- **GIVEN** el mismo setup de re-ingestión anterior
- **AND** `search_port` inyectado
- **WHEN** el pipeline ejecuta para la re-ingestión
- **THEN** OpenSearch recibe llamadas a `index()` ÚNICAMENTE para los chunks de `version=2`
- **AND** los docs de OpenSearch tienen `chunk_index` que corresponde a los chunks nuevos (no a los soft-deleted)
- _Verificación pytest:_ `test_reingestion_only_new_chunks_indexed_in_opensearch`

---

### Requirement: rls-write-embedding-fail-safe

El write del embedding (`persist_chunks` con la columna `embedding` poblada) MUST estar bajo la misma RLS que los chunks de B3. Si el GUC `app.current_org_id` no está seteado en la conexión, el INSERT MUST afectar 0 rows (fail-safe). El worker siempre llama `set_tenant_guc` antes de cualquier operación — este escenario prueba que la ausencia del GUC es un fail-safe, no un bypass (ADR-002, R6).

#### Scenario: INSERT de chunks con embedding sin GUC → 0 rows insertados

- **GIVEN** Postgres con migración B4 aplicada y RLS activo en `chunks`
- **AND** conexión con rol `mobeats_app` SIN ejecutar `set_tenant_guc` (GUC ausente)
- **AND** `embed_batch` devuelve embeddings válidos (1024 dims)
- **WHEN** se llama a `persist_chunks` con chunks que tienen `embedding IS NOT NULL`
- **THEN** `SELECT count(*) FROM chunks` retorna 0 (RLS bloquea el write)
- **AND** no se lanza excepción de base de datos (el INSERT silenciosamente afecta 0 rows)
- _Verificación pytest:_ `test_embed_insert_without_guc_returns_zero_rows`

#### Scenario: INSERT de chunks con embedding con GUC correcto → rows insertados

- **GIVEN** conexión con `mobeats_app` y GUC `app.current_org_id = <uuid-org-1>` seteado
- **AND** `embed_batch` devuelve embeddings válidos
- **WHEN** `persist_chunks` ejecuta
- **THEN** `SELECT count(*) FROM chunks WHERE org_id = '<uuid-org-1>'` retorna N (los chunks insertados)
- **AND** cada row tiene `embedding IS NOT NULL`
- _Verificación pytest:_ `test_embed_insert_with_guc_inserts_rows_correctly`

#### Scenario: aislamiento cross-tenant del embedding en pgvector

- **GIVEN** chunks de `org-A` insertados con embedding (via GUC de org-A)
- **AND** conexión con GUC seteado a `org-B`
- **WHEN** `SELECT * FROM chunks`
- **THEN** retorna 0 filas (los chunks con embedding de org-A no son visibles para org-B)
- _Verificación pytest:_ `test_embedded_chunks_isolated_cross_tenant`

---

### Requirement: e2e-testcontainers-ollama-fake

El test E2E de cierre MUST validar el pipeline completo (ingesta → vectorización → indexación BM25) usando infraestructura real de test: Postgres+pgvector real, OpenSearch real, y un **Ollama fake** (servidor HTTP mínimo que implementa el contrato `POST /api/embed → {embeddings: [[...]]}` de D3). El Ollama fake MUST responder con arrays de exactamente 1024 floats para respetar D1.

#### Scenario: pipeline E2E completo — ingesta produce embedding + doc OpenSearch

- **GIVEN** testcontainers Postgres (con migración B4), testcontainers OpenSearch
- **AND** Ollama fake corriendo en un puerto local del proceso de test (servidor AIOHTTP/HTTPX stub)
- **AND** `OllamaEmbeddingAdapter` configurado con la URL del Ollama fake
- **AND** `OpenSearchSearchAdapter` configurado con el host del testcontainer OpenSearch
- **AND** source `manual` con texto de 200 tokens, `org_id` y `project_id` válidos
- **WHEN** `run_ingest_source(job_ctx, source_id, tenant_ctx)` ejecuta completo (worker real, no mock)
- **THEN** la tabla `chunks` en Postgres tiene al menos 1 row con `embedding IS NOT NULL` y `length(embedding) = 1024`
- **AND** OpenSearch tiene al menos 1 doc en el índice de chunks con `org_id` correcto
- **AND** `pg_indexes` muestra el índice HNSW `ix_chunks_embedding_hnsw` con `indexdef` que contiene `WHERE (deleted_at IS NULL)`
- _Verificación pytest:_ `test_e2e_full_pipeline_embed_and_opensearch_with_testcontainers`

#### Scenario: Ollama fake responde con array incorrecto de dims → adaptador lanza error

- **GIVEN** Ollama fake configurado para responder con `{"embeddings": [[<512 floats>]]}` (dimensión incorrecta)
- **AND** `OllamaEmbeddingAdapter` instanciado (que valida defensivamente `dim == 1024` por D1)
- **WHEN** `embed_batch` es invocado
- **THEN** el adaptador lanza una excepción de validación (ej. `EmbeddingDimensionError`)
- **AND** el worker marca la `Source` como `failed` (no crashea el worker process)
- **AND** NO se insertan chunks en Postgres (txn hace rollback)
- _Verificación pytest:_ `test_wrong_embedding_dimension_from_ollama_marks_source_failed`

#### Scenario: Ollama fake no disponible (timeout) → worker maneja el error

- **GIVEN** Ollama fake detenido o con latencia mayor al timeout agresivo configurado (D7)
- **WHEN** el worker ejecuta el pipeline con `embedding_port` inyectado
- **THEN** el `embed_batch` lanza timeout exception
- **AND** la txn hace rollback (0 chunks en Postgres)
- **AND** la `Source` queda en estado `failed` con mensaje de error
- **AND** el worker sigue disponible para el próximo job
- _Verificación pytest:_ `test_ollama_timeout_marks_source_failed_and_rollbacks_txn`
