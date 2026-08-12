# Tasks — Bloque 4: Embeddings

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-4-embeddings` |
| Documento | Task Checklist |
| Estado | ✅ Implemented & verified — release v0.5.0 (tracking marcado retroactivamente: ver nota) |
| Fases | 7 (Fase 0 andamiaje + Fases 1–6); ~28 tareas |
| Fecha | 2026-06-06 |
| Branch | `4_embeddings` |
| Modo SDD | hybrid (openspec + engram) |
| Depende de | **B1** (pgvector habilitado en `mobeats_kb`, OpenSearch `opensearch-master:9200` corriendo) y **B3** (tabla `chunks` con RLS, `IngestDocumentUseCase`/`run_ingest_source` con inyección por constructor, `ChunkingService`+`TokenCounter` Protocol, `Chunk.embedding: Embedding \| None` ya modelado, `SQLAChunkRepository.persist_chunks`) |
| Habilita | **B5** (retrieval híbrido: cosine en pgvector + BM25 en OpenSearch + RRF, sobre los vectores e índices que deja B4) |
| "Done" significa | `uv run pytest apps/backend/tests/` verde con cobertura ≥ 90% en módulos de B4 (`infrastructure/adapters/embedding`, `infrastructure/adapters/search`, `infrastructure/tokenizers`, `application/use_cases/ingest_document`, `persist_chunks`); `uv run lint-imports` código 0 (`httpx`/`opensearch_py`/`tokenizers` SOLO en sus adapters); ingesta → chunk con `embedding vector(1024)` poblado + índice HNSW usable en pgvector **y** doc en OpenSearch BM25 con metadata multi-tenant; **regresión B3**: `embedding_port=None ∧ search_port=None` → pipeline idéntico (gate B3 verde); re-ingestión → chunks nuevos vectorizados (no NULL); roadmap corregido (768→1024); ADR-022/023/024/025 escritos; CHANGELOG `[Unreleased]` actualizado |

---

> **TRACKING RECONCILIADO RETROACTIVAMENTE (B8 / 2026-06-25).** B4 es una release CERRADA (v0.5.0, ✅ en `docs/architecture/estado-actual.md`); B5/B6/B7 dependen de B4 y están entregados → confirma transitivamente que B4 está completo. Las tareas se ejecutaron en su momento con Strict TDD; los `[x]` se marcan ahora para que el tracking openspec refleje el estado real (el audit pre-push las encontró en 0/23 pese al código en `main`). NO se re-verificó cada ítem uno por uno: la evidencia es la release cerrada + el downstream entregado.
>
> **GOTCHA PATH (Windows):** `uv`/`helm` instalados vía WinGet — no siempre en PATH en shells nuevos. Referenciar el ejecutable completo o `command -v uv`.
>
> **GOTCHA testcontainers Windows:** `TESTCONTAINERS_RYUK_DISABLED=true` + cleanup manual. Postgres: esperar la 2da ocurrencia de "ready to accept connections". OpenSearch: esperar `/_cluster/health` (yellow/green). Reutilizar los patrones de B2/B3 (`test_rls_multitenancy.py`, `test_b3_e2e.py`) — NO reinventarlos.
>
> **GOTCHA cobertura:** usar `-o addopts=""` con `--cov-fail-under` (el `addopts` global `--cov=mobeats_kb` contamina la medición). Lección de B2/B3.
>
> **STRICT TDD ACTIVO.** B4 es código de aplicación Python. Test ANTES del código (RED → GREEN → REFACTOR) en toda tarea de producción. La **Fase 0 (andamiaje)** NO es un ciclo TDD (su `_verif_` confirma deps/fixtures). `sdd-apply` NO debe caer a Standard Mode.
>
> **Arquitectura hexagonal (import-linter enforced).** `httpx` SOLO en `infrastructure/adapters/embedding/`; `opensearch_py` SOLO en `infrastructure/adapters/search/`; `tokenizers` SOLO en `infrastructure/tokenizers/`. Dominio/application/ports NUNCA importan estos SDKs. `uv run lint-imports` código 0 tras cada fase de código.
>
> **Decisiones cerradas (proposal + design):** D1 vector(1024) · D2 HNSW(m=16,ef_construction=64,vector_cosine_ops,parcial WHERE deleted_at IS NULL) · D3 /api/embed (key `embeddings` plural) · D4 embedding en el INSERT · D5 write-only · D6 BgeTokenCounter en infra · D7 embed dentro de la txn con timeout · D8 dual-write embed→persist→index, index idempotente, PG fuente de verdad.
>
> **Regresión B3 = invariante transversal.** Tras CADA fase de código: `embedding_port=None ∧ search_port=None` debe dejar el pipeline de B3 idéntico, y el gate de B3 (440 tests) verde.

---

## Fase 0 — Andamiaje (deps + forbidden_modules + roadmap + fixtures) [NO es ciclo TDD]

> B4 necesita las deps nuevas, los contratos del linter actualizados, el roadmap corregido y los fixtures de testcontainers OpenSearch + Ollama fake antes del primer RED. Traza a: design §8 (deps/settings), §10 (forbidden_modules), proposal §B4.0.

- [x] **0.1** Agregar a `apps/backend/pyproject.toml` (`[project].dependencies`): `httpx` (cliente HTTP async del adapter Ollama), `opensearch-py` (adapter OpenSearch), `tokenizers` (BgeTokenCounter — standalone, NO `transformers`). Confirmar que `pytest-httpx` ya está (dev, de B2). `uv sync`.
  _impl: design §2 (httpx), §3 (opensearch-py), §6/§7 (tokenizers standalone); proposal §Módulos afectados_
  _verif: `uv run python -c "import httpx, opensearchpy, tokenizers; print('OK')"` código 0_

- [x] **0.2** Extender el contrato `import-linter` "Only adapters touch infrastructure SDKs" en `pyproject.toml`: agregar `httpx`, `opensearchpy` (y/o `opensearch_py`), `tokenizers` a `forbidden_modules`. Confirmar que el contrato "Domain is pure" sigue cubriendo `mobeats_kb.ports`.
  _impl: design §10 (forbidden_modules nuevos), §1 D6 (tokenizers confinado a infra)_
  _verif: `uv run lint-imports` código 0 (3 contratos KEPT con los módulos nuevos en la lista; nada los importa todavía fuera de infra)_
  _(depende de 0.1)_

- [x] **0.3** Corregir el roadmap: en `docs/planning/implementation-roadmap-v0.1.0.md` cambiar "BGE-m3 (768 dims)" → "BGE-m3 (1024 dims)" en B4.1 y B4.7. Agregar nota breve: "1024 confirmado contra el model card de BAAI/bge-m3 (B4 exploración); 768 era BGE-base/large".
  _impl: proposal §B4.0 (corrección del error de copy-paste), design §1 D1_
  _verif: `rg "768" docs/planning/implementation-roadmap-v0.1.0.md` no muestra ninguna línea que afirme 768 como dim de bge-m3 (solo, si acaso, la nota de corrección)_

- [x] **0.4** **[ANDAMIAJE — conftest]** Agregar a `apps/backend/tests/conftest.py` (o a fixtures de integración): fixture testcontainers **OpenSearch** (`opensearch_container`, module-scoped: levanta `opensearchproject/opensearch` single-node, `plugins.security.disabled=true`, espera `/_cluster/health`, `TESTCONTAINERS_RYUK_DISABLED=true`, cleanup manual) y un helper **Ollama fake** (servidor HTTP mínimo o `pytest-httpx` mock que responde `POST /api/embed` con `{"embeddings": [[<1024 floats>], ...]}`). El fixture Postgres ya existe (B3) — reutilizar.
  _impl: design §10 (testcontainers Postgres+OpenSearch + Ollama fake); spec `embedding-pipeline-integration` §Nota de testing (Ollama fake = stub HTTP, no mock Python, para el E2E)_
  _verif: `uv run pytest apps/backend/tests/ --collect-only 2>&1 | rg "opensearch_container"` muestra el fixture; un test smoke que levanta OpenSearch y hace `GET /_cluster/health` pasa_
  _(depende de 0.1)_

---

## Fase 1 — Ollama Helm + settings (B4.1) — capability `ollama-helm-deploy`

> Ollama no existe en `charts/`. Se crea Deployment/Service/PVC + warm-up de bge-m3 + las settings del backend. El código testeable (settings) sigue TDD; el chart es declarativo (verif: `helm template`/`helm lint`). Traza a: spec `ollama-helm-deploy`, design §8.

- [x] **1.1** **[TEST PRIMERO — RED] Settings de Ollama/OpenSearch.** Escribir `apps/backend/tests/unit/test_settings_b4.py`: `test_ollama_base_url_default_in_cluster` (default `http://mobeats-kb-ollama:11434`), `test_ollama_base_url_from_env`, `test_embedding_model_default_bge_m3`, `test_embedding_model_from_env`, `test_ollama_timeout_seconds_default_30`, `test_opensearch_url_default`/`_from_env`. FALLAN (RED — las keys no existen).
  _impl: spec `ollama-helm-deploy` §settings-ollama-keys; design §8 (settings nuevos)_
  _verif: `uv run pytest apps/backend/tests/unit/test_settings_b4.py -v` FALLA (RED)_
  _(depende de Fase 0)_

- [x] **1.2** **[GREEN] Settings.** Agregar a `apps/backend/src/mobeats_kb/api/settings.py`: `ollama_base_url` (default `http://mobeats-kb-ollama:11434`), `embedding_model` (default `bge-m3`), `ollama_timeout_seconds` (default `30`), `opensearch_url` (default `http://opensearch-master:9200`). Vía env (`pydantic-settings`).
  _impl: design §8 (settings + ConfigMap)_
  _verif: `uv run pytest apps/backend/tests/unit/test_settings_b4.py -v` código 0 (GREEN); `uv run lint-imports` código 0_
  _(depende de 1.1)_

- [x] **1.3** **[chart Ollama]** Crear `charts/mobeats-kb/templates/ollama-deployment.yaml`, `ollama-service.yaml`, `ollama-pvc.yaml` + values (`ollama.enabled`, imagen `ollama/ollama` con tag fijo NO `latest`, PVC `/root/.ollama/models` hostpath ≥ 2Gi, recursos por values). Service `mobeats-kb-ollama:11434`. ConfigMap del backend con `OLLAMA_BASE_URL`+`EMBEDDING_MODEL` para api y worker. `values-local`/`values-local-minimal` activan; `values-aws` desactiva (`ollama.enabled:false`, node group/managed).
  _impl: spec `ollama-helm-deploy` §ollama-helm-chart-existencia, §pvc-modelos-ollama, §configmap-backend-ollama, §swap-local-aws-por-values; design §8_
  _verif: `helm template charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml --set ollama.enabled=true 2>&1 | rg "kind: (Deployment|Service|PersistentVolumeClaim)"` muestra los 3 recursos con nombre `mobeats-kb-ollama`; con `--set ollama.enabled=false` NO aparecen; `helm lint` código 0_
  _(depende de 1.2)_

- [x] **1.4** **[warm-up bge-m3]** init container / Job que hace `ollama pull bge-m3` antes de marcar Ready (resultado observable: `/api/embed` responde dim 1024). Documentar en `NOTES.txt`/values.
  _impl: spec `ollama-helm-deploy` §ollama-model-warm-up_
  _verif: `helm template ... --set ollama.enabled=true 2>&1 | rg "bge-m3"` muestra el pull; (manual/CI cluster) tras `task up`, `curl mobeats-kb-ollama:11434/api/embed -d '{"model":"bge-m3","input":"hi"}'` retorna `embeddings` con 1024 floats_
  _(depende de 1.3)_

---

## Fase 2 — OllamaEmbeddingAdapter (B4.2) — capability `embedding-port-ollama-adapter`

> Implementa `EmbeddingPort` (ABC ya existe) con `httpx.AsyncClient` a `/api/embed`. Unit tests con `pytest-httpx` (sin Ollama real). Traza a: spec `embedding-port-ollama-adapter`, design §2.

- [x] **2.1** **[TEST PRIMERO — RED] Adapter + parseo + validación + errores.** Escribir `apps/backend/tests/unit/test_ollama_embedding_adapter.py` con `pytest-httpx`: `test_adapter_implements_embedding_port` (isinstance EmbeddingPort), `test_embed_returns_embedding_1024` (mock `/api/embed` → `{"embeddings":[[...1024...]]}` → `Embedding` dim 1024, model "bge-m3"), `test_embed_parses_embeddings_plural_key` (key `embeddings`, NO `embedding`), `test_embed_batch_returns_list_in_order` (N inputs → N embeddings en orden), `test_response_missing_key_raises_response_error`, `test_wrong_dimension_raises_dimension_error` (dim 768 → `EmbeddingDimensionError`), `test_timeout_raises_unavailable_error`, `test_connection_error_raises_unavailable_error`. FALLAN (RED).
  _impl: spec `embedding-port-ollama-adapter` (todos los Requirements); design §2 (esquemático + jerarquía de errores + validación dim 1024)_
  _verif: `uv run pytest apps/backend/tests/unit/test_ollama_embedding_adapter.py -v` FALLA (RED — adapter no existe)_
  _(depende de Fase 0)_

- [x] **2.2** **[GREEN] OllamaEmbeddingAdapter + excepciones.** Crear `apps/backend/src/mobeats_kb/infrastructure/adapters/embedding/__init__.py`, `ollama_adapter.py` (`OllamaEmbeddingAdapter(EmbeddingPort)` con `httpx.AsyncClient`, `_post_embed` parsea `embeddings` plural, valida `len==len(inputs)` y cada `dim==1024`) y `exceptions.py` (`EmbeddingError` → `EmbeddingUnavailableError`/`EmbeddingResponseError`/`EmbeddingDimensionError`).
  _impl: design §2 (D1 validación defensiva, D3 endpoint, D7 timeout)_
  _verif: `uv run pytest apps/backend/tests/unit/test_ollama_embedding_adapter.py -v` código 0 (GREEN); `uv run lint-imports` código 0 (`httpx` SOLO en `infrastructure/adapters/embedding/`)_
  _(depende de 2.1)_

---

## Fase 3 — Migración pgvector + escritura del vector (B4.3+B4.4) — capability `vector-persistence-pgvector`

> Migración Alembic (columna `vector(1024)` nullable + índice HNSW parcial) y `persist_chunks` escribiendo el embedding en el INSERT (casteo literal). testcontainers Postgres+pgvector. Traza a: spec `vector-persistence-pgvector`, design §4/§5. **RIESGO R3 (casteo pgvector).**

- [x] **3.1** **[TEST PRIMERO — RED] Migración + índice + escritura + RLS.** Escribir `apps/backend/tests/integration/test_vector_persistence.py` (testcontainers Postgres, `alembic upgrade head`): `test_migration_adds_embedding_column_nullable`, `test_hnsw_index_exists_with_partial_condition` (`pg_indexes` muestra `hnsw` + `WHERE (deleted_at IS NULL)`), `test_hnsw_index_uses_cosine_ops_and_correct_params`, `test_migration_downgrade_removes_column_and_index`, `test_persist_chunks_writes_embedding_vector_1024` (`vector_dims(embedding)=1024`), `test_persist_chunks_with_none_embedding_persists_null`, `test_persist_chunks_batch_mixed_embedding_and_null`, `test_persist_embedding_without_guc_fails_closed` (RLS), `test_embedding_chunk_invisible_to_other_org`, `test_persist_embedding_768_dims_rejected_by_postgres`. FALLAN (RED).
  _impl: spec `vector-persistence-pgvector` (todos los Requirements); design §4 (DDL), §5 (casteo literal + CAST), §9 (RLS)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_vector_persistence.py -v -o addopts=""` FALLA (RED)_
  _(depende de Fase 0)_

- [x] **3.2** **[GREEN] Migración Alembic.** Crear migración (`down_revision='b3c4d5e6f7a8'`): `upgrade` → `ALTER TABLE chunks ADD COLUMN embedding vector(1024)` (nullable) + `CREATE INDEX ix_chunks_embedding_hnsw USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64) WHERE deleted_at IS NULL`; `downgrade` → DROP INDEX + DROP COLUMN. NO tocar la migración B3.
  _impl: design §4 (DDL exacto)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_vector_persistence.py -k "migration or hnsw_index" -v -o addopts=""` código 0 (GREEN)_
  _(depende de 3.1)_

- [x] **3.3** **[GREEN] persist_chunks escribe el embedding.** Extender `SQLAChunkRepository.persist_chunks`: agregar `embedding` al `rows` dict (literal `"[" + ",".join(repr(float(v)) for v in chunk.embedding.values) + "]"` o `None`) y al INSERT con `CAST(:embedding AS vector)`. Corre bajo la txn+GUC del worker.
  _impl: design §5 (decisión de casteo R3: literal string + CAST, no la lib pgvector)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_vector_persistence.py -v -o addopts=""` código 0 (GREEN COMPLETO); `uv run lint-imports` código 0_
  _(depende de 3.2)_

---

## Fase 4 — OpenSearchSearchAdapter (B4.5) — capability `opensearch-bm25-indexing`

> Implementa `SearchPort` (write-path: `index`/`delete` + `lexical_search` funcional pero sin uso hasta B5). testcontainers OpenSearch. Traza a: spec `opensearch-bm25-indexing`, design §3.

- [x] **4.1** **[TEST PRIMERO — RED] Adapter + mapping + metadata + delete.** Escribir `apps/backend/tests/integration/test_opensearch_adapter.py` (testcontainers OpenSearch): `test_opensearch_adapter_implements_search_port`, `test_adapter_indexes_document_in_opensearch`, `test_index_creates_mapping_with_bm25_text_and_tenant_metadata` (text=text, org_id/project_id/source_id/language=keyword, chunk_index=integer), `test_ensure_index_is_idempotent`, `test_indexed_document_preserves_all_tenant_metadata`, `test_keyword_filter_by_org_id_isolates_tenant_documents`, `test_adapter_deletes_document_by_id`, `test_delete_nonexistent_document_does_not_raise`, `test_lexical_search_method_exists_and_is_not_stub`, `test_adapter_uses_injected_base_url`. FALLAN (RED).
  _impl: spec `opensearch-bm25-indexing` (todos los Requirements); design §3 (mapping, doc_id=chunk.id, índice compartido `mobeats-kb-chunks`)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_opensearch_adapter.py -v -o addopts=""` FALLA (RED)_
  _(depende de Fase 0)_

- [x] **4.2** **[GREEN] OpenSearchSearchAdapter.** Crear `apps/backend/src/mobeats_kb/infrastructure/adapters/search/__init__.py` + `opensearch_adapter.py` (`OpenSearchSearchAdapter(SearchPort)` con `AsyncOpenSearch`, `ensure_index()` idempotente con el mapping, `index`/`delete`, `lexical_search` funcional). Índice `mobeats-kb-chunks`, `doc_id=chunk.id`.
  _impl: design §3 (mapping, idempotencia, índice compartido multi-tenant por filtro)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_opensearch_adapter.py -v -o addopts=""` código 0 (GREEN); `uv run lint-imports` código 0 (`opensearch_py` SOLO en `infrastructure/adapters/search/`)_
  _(depende de 4.1)_

---

## Fase 5 — BgeTokenCounter en infra (B4.6) — capability `chunking-bge-tokenizer`

> `BgeTokenCounter` en `infrastructure/tokenizers/` (importa `tokenizers`, confinado), implementa el Protocol `TokenCounter` de `application` y se inyecta. Default sigue siendo `CharTokenCounter` (regresión B3). Traza a: spec `chunking-bge-tokenizer`, design §6/§7 (D6).

- [x] **5.1** **[TEST PRIMERO — RED] BgeTokenCounter + chunking real + regresión.** Escribir `apps/backend/tests/unit/test_bge_token_counter.py` (`test_bge_counter_satisfies_token_counter_protocol`, `test_bge_counter_returns_positive_int_for_nonempty_text`, `test_bge_counter_handles_empty_string`, `test_bge_counter_count_differs_from_char_proxy`, `test_bge_counter_tokenizer_loaded_once_at_init`, `test_bge_counter_count_does_not_reload_tokenizer`) y `test_chunking_service_bge.py` (`test_chunking_service_accepts_bge_token_counter`, `test_chunking_service_bge_no_chunk_exceeds_512_real_tokens`, `test_chunking_service_default_uses_char_token_counter`). FALLAN (RED).
  _impl: spec `chunking-bge-tokenizer` (todos los Requirements); design §6/§7 (D6, `tokenizers` standalone, carga única, ubicación infra)_
  _verif: `uv run pytest apps/backend/tests/unit/test_bge_token_counter.py apps/backend/tests/unit/test_chunking_service_bge.py -v` FALLA (RED)_
  _(depende de Fase 0)_

- [x] **5.2** **[GREEN] BgeTokenCounter (en infra).** Crear `apps/backend/src/mobeats_kb/infrastructure/tokenizers/__init__.py` + `bge_token_counter.py` (`BgeTokenCounter` que carga el tokenizer de `BAAI/bge-m3` una vez en `__init__` vía `tokenizers.Tokenizer`, `count()` = `len(encode(text).ids)`). Resolver la carga del `tokenizer.json` (HF cache / bundle) sin red en runtime. NO modificar `chunking.py` (el Protocol queda puro).
  _impl: design §6/§7 (D6: infra, tokenizers standalone, patrón de carga única); §10 (forbidden_modules — tokenizers confinado)_
  _verif: `uv run pytest apps/backend/tests/unit/test_bge_token_counter.py apps/backend/tests/unit/test_chunking_service_bge.py -v` código 0 (GREEN); `uv run lint-imports` código 0 (`tokenizers` SOLO en `infrastructure/tokenizers/`; `application` puro)_
  _(depende de 5.1)_

- [x] **5.3** **[REGRESIÓN B3]** Confirmar que el suite de B3 sigue verde con la adición (default `CharTokenCounter` intacto).
  _impl: spec `chunking-bge-tokenizer` §regresion-b3-char-token-counter-default_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/ -q -o addopts=""` código 0 (los ~440 tests de B3 + los nuevos de B4 pasan)_
  _(depende de 5.2)_

---

## Fase 6 — Integración del pipeline + E2E (B4.7+B4.8) — capability `embedding-pipeline-integration`

> El use case gana `embedding_port`/`search_port` opcionales; el worker los inyecta (+ `BgeTokenCounter`). Orden `embed→persist→index` dentro de la txn (D7/D8). Re-ingestión vectoriza (R2). E2E con Postgres+OpenSearch+Ollama fake. Traza a: spec `embedding-pipeline-integration`, design §6 (diagrama de secuencia). **RIESGOS R2 (re-ingestión), R5 (txn), R6 (RLS).**

- [x] **6.1** **[TEST PRIMERO — RED] Integración use case + regresión + re-ingestión + RLS.** Escribir `apps/backend/tests/integration/test_embedding_pipeline.py` (testcontainers Postgres+OpenSearch + Ollama fake): `test_ingestion_produces_chunks_with_1024_dim_embedding_in_pgvector`, `test_ingestion_indexes_chunks_in_opensearch_with_tenant_metadata`, `test_operation_order_embed_persist_index`, `test_b3_pipeline_unchanged_when_ports_are_none` (regresión), `test_reingestion_new_chunks_get_embedding_not_null` (R2), `test_embed_insert_without_guc_returns_zero_rows` (R6), `test_embedded_chunks_isolated_cross_tenant`. FALLAN (RED).
  _impl: spec `embedding-pipeline-integration` (Requirements de integración/regresión/re-ingestión/RLS); design §6 (orden embed→persist→index dentro de la txn, D7/D8)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_embedding_pipeline.py -v -o addopts=""` FALLA (RED)_
  _(depende de 2.2, 3.3, 4.2, 5.2)_

- [x] **6.2** **[GREEN] use case con embed→persist→index.** Extender `IngestDocumentUseCase.__init__` con `embedding_port: EmbeddingPort | None = None` y `search_port: SearchPort | None = None` (default None = B3). Entre materializar chunks y `persist_chunks`: si `embedding_port` → `embed_batch([c.text])` + `dataclasses.replace(c, embedding=...)`. Tras `persist_chunks`: si `search_port` → `index()` por chunk (`doc_id=chunk.id`, metadata multi-tenant). La ruta de re-ingestión usa el mismo `chunks[]` → también vectoriza (R2). Todo dentro del `try`/txn del worker (D7/D8).
  _impl: design §6 (diagrama de secuencia, embedding_port/search_port opcionales, manejo de re-ingestión)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_embedding_pipeline.py -k "not e2e" -v -o addopts=""` código 0 (GREEN); `uv run lint-imports` código 0_
  _(depende de 6.1)_

- [x] **6.3** **[GREEN] worker inyecta los adaptadores.** En `run_ingest_source` (`infrastructure/workers/ingest.py`): instanciar `OllamaEmbeddingAdapter(base_url=settings.ollama_base_url, model=settings.embedding_model, timeout_s=settings.ollama_timeout_seconds)` y `OpenSearchSearchAdapter(base_url=settings.opensearch_url)`, e inyectarlos al `IngestDocumentUseCase`. Inyectar `ChunkingService(token_counter=BgeTokenCounter())` — la carga del tokenizer va en `_worker_startup` (ctx), NO por job.
  _impl: design §6 (composition root del worker), §7 (carga del tokenizer en on_startup)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_embedding_pipeline.py -v -o addopts=""` código 0; el test de regresión B3 (`embedding_port=None`) sigue verde_
  _(depende de 6.2)_

- [x] **6.4** **[E2E — RED→GREEN] Pipeline completo.** Agregar a `test_embedding_pipeline.py`: `test_e2e_full_pipeline_embed_and_opensearch_with_testcontainers` (ingesta real → chunk con `embedding IS NOT NULL` dim 1024 en pgvector + doc en OpenSearch), `test_wrong_embedding_dimension_from_ollama_marks_source_failed`, `test_ollama_timeout_marks_source_failed_and_rollbacks_txn` (D7/D8: fallo propaga → Source `failed` + rollback). Confirmar idempotencia del index en reproceso.
  _impl: spec `embedding-pipeline-integration` §e2e-testcontainers-ollama-fake; design §6 (D8 manejo de error = Source failed + dead-letter de B3)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_embedding_pipeline.py -v -o addopts=""` código 0 (GREEN)_
  _(depende de 6.3)_

- [x] **6.5** **[GATE DE DONE]** Cobertura ≥ 90% sobre los módulos B4 + lint + regresión global + docs. Escribir ADR-022 (modelo/dim 1024/índice HNSW), ADR-023 (Ollama embeddings `/api/embed`), ADR-024 (OpenSearch BM25 indexing + dual-write D8), ADR-025 (BgeTokenCounter en infra) en `docs/adr/`. Actualizar `CHANGELOG.md` `[Unreleased]` con las entradas de B4.
  _impl: design §1 (ADRs D1-D8), §10 (gate); proposal §Plan de rollback_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/ -o addopts="" --cov=mobeats_kb.infrastructure.adapters.embedding --cov=mobeats_kb.infrastructure.adapters.search --cov=mobeats_kb.infrastructure.tokenizers --cov=mobeats_kb.application.use_cases.ingest_document --cov-fail-under=90` código 0; `uv run lint-imports` código 0; los 4 ADRs existen; CHANGELOG actualizado_
  _(depende de 6.4)_

---

## Resumen de dependencias

```
Fase 0 (andamiaje) ─┬─> Fase 1 (Ollama Helm + settings)
                    ├─> Fase 2 (OllamaEmbeddingAdapter)
                    ├─> Fase 3 (migración + persist_chunks)
                    ├─> Fase 4 (OpenSearchSearchAdapter)
                    └─> Fase 5 (BgeTokenCounter)
Fases 2,3,4,5 ──────────> Fase 6 (integración pipeline + E2E + gate)
```

Fases 1–5 son **paralelizables** entre sí tras la Fase 0 (sin dependencias cruzadas). La Fase 6 es la barrera final que integra todo. Cada fase cierra con `lint-imports` 0 y la regresión B3 verde.

## Próximo paso
`/sdd-apply` por fases (Strict TDD: RED → GREEN por capability), empezando por Fase 0. Verificar con `/sdd-verify` contra cada spec antes de cerrar.
