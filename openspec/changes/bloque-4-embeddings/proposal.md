# Proposal — Bloque 4: Embeddings

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-4-embeddings` |
| Estado | Draft (proposal) |
| Fase del roadmap | Bloque 4 de 9 (B0–B8) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-06 |
| Branch | `4_embeddings` |
| Depende de | **B1** (Postgres+pgvector habilitado, OpenSearch corriendo) y **B3** (chunks persistidos bajo RLS, `IngestDocumentUseCase`/worker con inyección por constructor, `ChunkingService`, `Chunk.embedding` ya modelado) |
| Habilita | **B5** (retrieval híbrido: búsqueda semántica pgvector + BM25 OpenSearch + RRF, sobre los vectores e índices que deja B4) |

---

## Why

El PRD define el corazón del producto como **retrieval híbrido**: una pregunta se responde combinando **búsqueda semántica** (embeddings + cosine en pgvector) y **búsqueda léxica** (BM25 en OpenSearch) (PRD §3 stack, §retrieval híbrido). B3 dejó el pipeline de ingesta cerrado punta a punta — un documento entra, se trocea y los **chunks quedan en Postgres bajo RLS** — pero **sin vectorizar y sin indexar en OpenSearch**: el campo `Chunk.embedding` se persiste como `NULL` y nada llega al índice léxico. Sin esto, B5 (el flujo RAG) no tiene de dónde recuperar.

**B4 es el bloque que hace los chunks buscables.** Materializa los pasos **6 y 7** del pipeline de ingesta del PRD (§flujo de ingesta): *"6. El Embedding Service (BGE-m3) genera los vectores para cada chunk; 7. Se persisten los chunks + vectores en PostgreSQL/pgvector y el texto en OpenSearch para BM25."*

B3 dejó el terreno **deliberadamente preparado** para esto (verificado en la exploración SDD):

- Los puertos `EmbeddingPort` y `SearchPort` existen como **stubs ABC** (`ports/embedding_port.py`, `ports/search_port.py`) — sin adaptador concreto.
- El value object `Embedding` está implementado (`domain/value_objects/embedding.py`: `values: tuple[float,...]` + `model: str`, `dimension = len(values)`, **no fuerza una dim fija**).
- La entidad `Chunk` **ya modela** `embedding: Embedding | None` — B4 solo lo puebla.
- pgvector **ya está habilitado** en el cluster (`CREATE EXTENSION vector` vía `postInitApplicationSQL`, ADR-017; el smoke test lo verifica).
- `IngestDocumentUseCase` y el worker `run_ingest_source` **ya inyectan dependencias por constructor** → B4 engancha el `EmbeddingPort`/`SearchPort` con default `None` (= comportamiento B3 idéntico) **sin romper el gate de B3**.
- La columna `embedding` se dejó **fuera de la tabla `chunks` a propósito** (comentario en la migración B3 + design B3 §8: *"B4 adds vector(1024) + index"*).

A diferencia de B1 (infra declarativa) y al igual que B2/B3, **B4 es CÓDIGO de aplicación + un deploy Helm nuevo (Ollama) + una migración aditiva**, y se desarrolla con **Strict TDD real** (ver sección dedicada).

---

## What Changes

B4 materializa las tareas del roadmap §"Bloque 4" (B4.1–B4.7), **con las decisiones-gate ya cerradas** por la exploración SDD (ver §Decisiones cerradas) e incorporando el `BgeTokenCounter` (elección del equipo).

### 0. (GATE) Decisiones cerradas + corrección del roadmap (B4.0)
Antes de codear: **corregir el roadmap** (`docs/planning/implementation-roadmap-v0.1.0.md` B4.1/B4.7) que dice "BGE-m3 (768 dims)" → **1024** (error de copy-paste; 768 es BGE-base/large, no m3). Fijar en el design: `vector(1024)`, índice **HNSW**, endpoint **`/api/embed`**, persistencia **en el INSERT**, alcance **write-only**. Sin esto, la migración y el adaptador arrancan inconsistentes.

### 1. Helm: Ollama + BGE-m3 (B4.1)
Ollama **no existe** en `charts/mobeats-kb/` — se crea de cero: `Deployment` + `Service` + `PVC` (modelos), `values` key `ollama.enabled`, y el pull de `bge-m3` (init job o estrategia de warm-up). Agregar `ollama_base_url` y `embedding_model` a `api/settings.py` (hoy no hay ninguna key `ollama_*`/`embedding_*`). Swap local↔AWS por values (regla de oro §1.1): in-cluster local / node group o servicio gestionado en AWS.

### 2. `EmbeddingPort` → `OllamaEmbeddingAdapter` (B4.2)
Implementar el `EmbeddingPort` (ABC ya existe: `embed(text)→Embedding`, `embed_batch(texts)→list[Embedding]`) en `infrastructure/adapters/embedding/`, con cliente HTTP **async** a `POST /api/embed` (request `{model, input}`; response key **`embeddings`** plural, array-de-arrays — NO `/api/embeddings` legacy ni `embedding` singular). Construye el VO `Embedding` con `model="bge-m3"`. **Valida defensivamente `dimension == 1024`** al construir. Timeout **agresivo** + retries. `aiohttp`/`httpx` vive solo detrás del adaptador.

### 3. Migración pgvector: columna + índice HNSW (B4.3)
Migración Alembic nueva (`down_revision = 'b3c4d5e6f7a8'`, la de B3): `ALTER TABLE chunks ADD COLUMN embedding vector(1024)` **NULLABLE** (los chunks de B3 ya persistidos quedarían inválidos con NOT NULL), y `CREATE INDEX ix_chunks_embedding_hnsw USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64) WHERE deleted_at IS NULL` (índice **parcial**, replica el patrón de `ix_chunks_source_active` para no indexar soft-deleted). `downgrade`: DROP INDEX + DROP COLUMN. **No toca** la migración de B3.

### 4. Escritura del vector en `persist_chunks` (B4.4)
Extender `SQLAChunkRepository.persist_chunks` (hoy el INSERT lista columnas explícitas SIN `embedding`): agregar `embedding` al `rows` dict y al INSERT, **casteando** `Embedding.values` al literal pgvector (`'[v1,v2,...]'` o registro del tipo en SQLAlchemy). `embedding=None` → `NULL`. Corre bajo la txn + GUC de tenant del worker (RLS ya cubre el write).

### 5. `SearchPort` → `OpenSearchSearchAdapter` (BM25, write-only) (B4.5)
Implementar el `SearchPort` (ABC ya existe: `index`, `lexical_search`, `delete`) en `infrastructure/adapters/search/`, cliente OpenSearch **async** a `opensearch-master:9200`. Definir el **mapping** del índice de chunks (text analizado para BM25 + metadata: `org_id`, `project_id`, `source_id`, `chunk_index`, `language`). En B4 se usa **solo `index()`/`delete()`** (write-path); `lexical_search` queda implementado pero su uso (query) es B5.

### 6. `BgeTokenCounter` real en `ChunkingService` (B4.6)
> **Decisión del equipo: ENTRA en B4** (no se difiere).

Implementar e inyectar el `BgeTokenCounter` (tokenizer real de BGE-m3) en el `ChunkingService`, reemplazando el `CharTokenCounter` (~4 chars/token, proxy de B3). El servicio **ya está diseñado para esto** (`chunking.py`: *"B4: inject BgeTokenCounter without changing this file"*, G4). Así el "512 tokens" respeta el límite **real** del modelo de embeddings. Se inyecta por constructor → **no rompe los tests de B3** (que usan el contador por defecto).

### 7. Integración en el worker post-chunking (B4.7)
En `IngestDocumentUseCase`: agregar `embedding_port: EmbeddingPort | None = None` y `search_port: SearchPort | None = None` al constructor (default `None` = comportamiento B3 idéntico). Entre la materialización de los `Chunk` y `persist_chunks`: si hay `embedding_port` → `embed_batch([c.text...])` + `dataclasses.replace(chunk, embedding=emb)` **dentro de la txn** del worker (con el timeout agresivo del adaptador). Tras `persist_chunks` → si hay `search_port` → `index()` en OpenSearch. El worker (`run_ingest_source`) instancia e inyecta ambos adaptadores. **Cubrir la ruta de re-ingestión**: los chunks nuevos de una re-ingesta (soft-delete + bump version) TAMBIÉN deben pasar por `embed_batch` (no quedar con `embedding=NULL`).

### 8. Tests E2E (Strict TDD) (B4.8)
testcontainers Postgres+OpenSearch (+ Ollama fake/stub para el adaptador): ingesta → chunk con `embedding` **vector(1024)** persistido en pgvector + índice HNSW usable, y doc indexado en OpenSearch BM25. Test del `OllamaEmbeddingAdapter` contra `/api/embed` (parseo de `embeddings` plural). **Test de regresión**: con `embedding_port=None` el pipeline de B3 sigue **idéntico** (el gate de B3 no se rompe). Aserciones con **dim=1024** (NO 768).

### Entregable
Ingestar un documento deja sus **chunks vectorizados** (`embedding vector(1024)` poblado, indexado en HNSW) en pgvector **y** indexados en OpenSearch BM25 — todo bajo RLS por org/project. El pipeline de B3 sigue verde con `embedding_port=None`. Queda listo el sustrato de **retrieval** para B5.

---

## Out of Scope

Para mantener B4 acotado y verificable, **NO** entra:

- **Retrieval / búsqueda (read-path)** → **B5**. Búsqueda semántica (cosine query en pgvector), BM25 query, **fusión RRF**, reranking. B4 es **write-only**: vectoriza + indexa. **No se extiende `SearchPort` con `vector_search`/`semantic_search`** (PRD separa el retrieval híbrido como flujo de *query*, no de ingesta).
- **RAG engine / generación de respuestas** (LangGraph, `/query` real) → **B5**.
- **Whisper / audio-video** → **sigue diferido** (AD-006 sin cerrar). `transcript`/`video` continúan en `pending_transcription` como los dejó B3. No es scope de B4.
- **Backfill / re-embedding masivo** de los chunks que B3 ya persistió con `embedding=NULL` → fuera de scope (la columna es nullable; en local/dev no hay datos productivos; un backfill es una tarea aparte si hiciera falta). B4 vectoriza la ingesta **nueva** y la **re-ingesta**.
- **Frontend** → **B6**. **Observabilidad / SigNoz** → **B7** (se instrumenta OTel pero no es entregable). **Deploy AWS / Terraform** → **B8**.

---

## Módulos y servicios afectados

| Artefacto | Acción |
|-----------|--------|
| `charts/mobeats-kb/templates/ollama-*.yaml` (nuevo) + `values-*.yaml` | Deployment/Service/PVC de Ollama + `ollama.enabled` + pull de `bge-m3` (B4.1) |
| `apps/backend/src/mobeats_kb/api/settings.py` | Nuevas keys `ollama_base_url`, `embedding_model` (B4.1) |
| `apps/backend/src/mobeats_kb/infrastructure/adapters/embedding/` (nuevo) | `OllamaEmbeddingAdapter` (EmbeddingPort, `/api/embed`, valida dim 1024) (B4.2) |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/` (nuevo) | Migración: `embedding vector(1024)` nullable + índice HNSW parcial (B4.3) |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/chunk_repository.py` | `persist_chunks`: agregar `embedding` al INSERT + casteo pgvector (B4.4) |
| `apps/backend/src/mobeats_kb/infrastructure/adapters/search/` (nuevo) | `OpenSearchSearchAdapter` (SearchPort BM25, write-only) + mapping del índice (B4.5) |
| `apps/backend/src/mobeats_kb/application/services/chunking.py` | Inyección del `BgeTokenCounter` real (B4.6) |
| `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py` | `embedding_port`/`search_port` opcionales + embed post-chunking + index (B4.7) |
| `apps/backend/src/mobeats_kb/infrastructure/workers/ingest.py` | Instanciar e inyectar `OllamaEmbeddingAdapter` + `OpenSearchSearchAdapter` (B4.7) |
| `apps/backend/pyproject.toml` | Deps nuevas (cliente HTTP async, `opensearch-py`, tokenizer de BGE-m3) + `forbidden_modules` para confinar los vendor SDKs nuevos |
| `apps/backend/tests/` | Unit (adapter Ollama, BgeTokenCounter, casteo pgvector) + integration (chunk→vector pgvector + doc OpenSearch + regresión B3) |
| `docs/planning/implementation-roadmap-v0.1.0.md` | Corrección 768 → 1024 (B4.0) |
| `docs/adr/` | ADRs de B4 (modelo/dim/índice, Ollama, OpenSearch indexing) |

---

## Trazabilidad al PRD

- **Pipeline de ingesta pasos 6-7** (PRD §flujo): Embedding Service (BGE-m3) genera vectores → persiste chunks+vectores en pgvector + texto en OpenSearch BM25. **Es el corazón de B4.**
- **Stack** (PRD §3): *Embeddings → BGE-m3 vía Ollama (multilingüe ES+EN)*; *Vector DB → PostgreSQL + pgvector*; *Full-text → OpenSearch (BM25)*.
- **Retrieval híbrido** (PRD §retrieval): B4 deja **ambos lados** del sustrato (vectores en pgvector + texto en OpenSearch) que B5 combinará con RRF.
- **Multi-tenancy** (PRD seguridad): el embedding se persiste en `chunks` bajo la misma RLS por `org_id` de B3; el índice OpenSearch lleva `org_id`/`project_id` en cada doc para filtrar en B5.
- **Protocolos estándar, no vendor SDKs** (§1.1): Ollama por HTTP detrás de `EmbeddingPort`; OpenSearch detrás de `SearchPort`; swap local↔AWS por values.

---

## Plan de rollback

B4 es **código de aplicación + un deploy Helm + una migración aditiva**:

- **Código (adaptadores/integración/tokenizer)**: `git revert` de los commits del branch `4_embeddings`. Como B5 aún no existe, nada downstream depende todavía.
- **Migración (`embedding` + índice HNSW)**: **aditiva** → rollback = `alembic downgrade` (DROP INDEX + DROP COLUMN). La columna es **nullable**: no invalida los chunks de B3. No toca la migración de B3.
- **Helm Ollama**: `ollama.enabled: false` lo desactiva sin afectar el resto del chart. El backend con `embedding_port=None` vuelve al comportamiento de B3 (chunks sin embedding).
- **Sin datos de producción** (entorno local/dev).

---

## Strict TDD en B4 (CÓDIGO de aplicación)

Igual que B2/B3, **B4 es código de aplicación de Python** → **Strict TDD ACTIVO**:

1. **Unit tests primero (RED → GREEN → REFACTOR)**: `OllamaEmbeddingAdapter` (parsea `embeddings` plural de `/api/embed`, valida dim 1024, maneja timeout/errores); `BgeTokenCounter` (cuenta tokens reales de BGE-m3); el casteo de `Embedding.values` al literal pgvector.
2. **Integration tests** (testcontainers): ingesta → `embedding vector(1024)` en pgvector + índice HNSW usable; doc en OpenSearch BM25; **regresión**: `embedding_port=None` → pipeline B3 idéntico; re-ingestión → chunks nuevos vectorizados (no NULL); RLS sobre el write del embedding (GUC ausente → 0 rows, fail-safe).
3. El gate de B4: `uv run pytest` + `uv run lint-imports` exit 0 (los nuevos vendor SDKs confinados a sus adaptadores), cobertura ≥ 90% sobre los módulos nuevos. `sdd-apply` **NO** cae a Standard Mode.

---

## Riesgos

| # | Riesgo | Severidad | Mitigación |
|---|--------|-----------|------------|
| R1 | **Dimensión equivocada** (roadmap dice 768; BGE-m3 es 1024) → INSERT en `vector(768)` falla con todo embedding real | **Alta** | D1: `vector(1024)` (verificado en model card BAAI/bge-m3 + design B3); corregir roadmap en B4.0; validar `dim==1024` en el adaptador |
| R2 | **Re-embedding en re-ingestión** olvidado → los chunks nuevos de una re-ingesta quedan con `embedding=NULL` | **Alta** | B4.7 cubre explícitamente la ruta de re-ingestión (soft-delete + bump version) por `embed_batch`; test de re-ingesta verifica embedding ≠ NULL |
| R3 | **Casteo pgvector en SQLAlchemy** (`sa.text` crudo) mal hecho → INSERT revienta en runtime | **Alta** | Formato `'[v1,...]'` o registro de tipo pgvector; test de integración del `persist_chunks` con embedding real |
| R4 | **Endpoint Ollama equivocado** (`/api/embeddings` legacy o parsear `embedding` singular) → adaptador roto silenciosamente | Media | D3: `/api/embed`, parsear `embeddings` plural; test del adaptador contra el contrato real |
| R5 | **Latencia de Ollama dentro de la txn** → txn Postgres abierta durante el HTTP (idle-in-transaction, locks) | Media | D7: embed dentro de la txn con **timeout agresivo**; monitorear; mover fuera del `begin()` si aparece presión |
| R6 | **RLS en el write del embedding** (GUC ausente) → UPDATE/INSERT a 0 rows silencioso | Media | El worker ya setea `set_tenant_guc`; test con GUC ausente → 0 rows (fail-safe); toda ruta nueva respeta el GUC |
| R7 | **HNSW build/memoria** (2-5× IVFFlat) → OOM del Postgres local en build del índice | Media | Volumen inicial bajo; `m=16/ef_construction=64` moderado; monitorear en AWS |
| R8 | **Dependencia del tokenizer BGE-m3** (transformers/tokenizers pesada + descarga del tokenizer) infla la imagen/cold-start | Media | D6: el design elige la lib más liviana (p.ej. `tokenizers` standalone) y cachea el tokenizer; confinada al `BgeTokenCounter` |
| R9 | **Acoplar B4 al read-path** (meter vector_search/RRF) → infla el bloque y pisa B5 | Media | D5: B4 write-only; `SearchPort.lexical_search` queda implementado pero su uso es B5 |
| R10 | **Vendor SDK fuera del adaptador** (cliente HTTP/opensearch-py/tokenizer importado en dominio) → rompe hexagonal | Media | `forbidden_modules` en `import-linter`; `sdd-verify` lo chequea |

---

## Decisiones cerradas (exploración SDD + confirmación del equipo)

> A diferencia de B3, B4 arranca con las decisiones-gate **ya resueltas** por la exploración (workflow de 4 exploradores + verificación externa) y confirmadas por el equipo. Se registran como ADRs en `sdd-design`.

| ID | Decisión | Resolución | Evidencia / razón |
|----|----------|-----------|-------------------|
| **D1** | Dimensión del vector | **`vector(1024)`** (corregir roadmap que dice 768) | Model card oficial BAAI/bge-m3 = 1024 dims; design B3 §8 lo dice en 4 lugares; 768 es BGE-base/large (error de copy-paste) |
| **D2** | Índice vectorial | **HNSW** (`m=16, ef_construction=64`, `vector_cosine_ops`, parcial `WHERE deleted_at IS NULL`) | Dataset dinámico (inserts continuos), recall alto para RAG; IVFFlat no se crea sobre tabla vacía y necesita reindex |
| **D3** | Endpoint Ollama | **`POST /api/embed`** (response key `embeddings` plural) | `/api/embeddings` está deprecado en la doc oficial de Ollama |
| **D4** | Persistencia del vector | **En el INSERT** de `persist_chunks` (generar el embedding antes en el use case) | Un solo write; el índice HNSW se actualiza en insert; sin segunda pasada bajo RLS |
| **D5** | Alcance de B4 | **Write-only** (vectorizar + indexar); retrieval/BM25-query/RRF → B5 | El PRD separa el retrieval híbrido como flujo de *query*; no extender `SearchPort` con `vector_search` |
| **D6** | Tokenizer del chunking | **`BgeTokenCounter` real ENTRA en B4** (inyectado en `ChunkingService`) | Elección del equipo; el servicio ya está diseñado para inyección (G4 de B3); el "512 tokens" respeta el límite real del modelo |
| **D7** | Embed vs txn del worker | **Dentro de la txn con timeout agresivo** | Más simple; monitorear idle-in-transaction y mover fuera del `begin()` si molesta |

---

## Próximo paso

`/sdd-spec` y `/sdd-design` para `bloque-4-embeddings`. **Capabilities (specs delta) propuestas**:
- `ollama-helm-deploy` (B4.1)
- `embedding-port-ollama-adapter` (B4.2)
- `vector-persistence-pgvector` (B4.3 + B4.4)
- `opensearch-bm25-indexing` (B4.5)
- `chunking-bge-tokenizer` (B4.6)
- `embedding-pipeline-integration` (B4.7 + B4.8)

- **Spec**: requisitos Given/When/Then (RFC 2119) — chunk ingestado → `embedding vector(1024)` poblado + indexado HNSW; adaptador Ollama parsea `/api/embed` (`embeddings` plural) y valida dim 1024; doc en OpenSearch BM25 con metadata multi-tenant; `embedding_port=None` → pipeline B3 idéntico (regresión); re-ingestión → chunks nuevos vectorizados; RLS sobre el write (GUC ausente → 0 rows).
- **Design**: ADRs de D1–D7; estructura de los adaptadores Ollama/OpenSearch; el casteo pgvector en SQLAlchemy; el mapping del índice OpenSearch; la integración en el use case/worker (orden embed→persist→index, manejo de re-ingestión); la dependencia y caché del tokenizer BGE-m3; el chart de Ollama (local↔AWS por values); estrategia Strict TDD (testcontainers Postgres+OpenSearch, Ollama fake).
- Luego `/sdd-tasks` para el checklist B4.0–B4.8.
