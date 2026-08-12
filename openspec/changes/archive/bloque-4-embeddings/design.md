# Design — Bloque 4: Embeddings

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-4-embeddings` |
| Estado | Draft (design) |
| Fecha | 2026-06-06 |
| Modo SDD | hybrid (openspec + engram) |
| Depende de | B1 (pgvector habilitado, OpenSearch corriendo), B3 (chunks bajo RLS, worker/use case con inyección por constructor, `Chunk.embedding` modelado) |
| Decisiones | D1–D7 (cerradas en exploración + equipo) + D8 (consistencia dual-write, decidida aquí) |
| ADRs derivados | ADR-022 (modelo/dim/índice), ADR-023 (Ollama embeddings), ADR-024 (OpenSearch indexing), ADR-025 (BgeTokenCounter) — se escriben en el apply |

> **Este design es AUTORITATIVO.** Las 6 specs (`specs/*/spec.md`) se escribieron en paralelo tomando el `proposal.md` (D1–D7) como fuente; cada una dejó una "Nota de reconciliación (design.md ausente)". Este documento cierra esos puntos abiertos. Donde una spec haya inferido un nombre o un valor, **gana lo que dice este design**; las divergencias se listan en §11.

---

## 1. Decisiones (ADRs en miniatura)

### D1 — Dimensión del vector: `vector(1024)`
- **Contexto:** el roadmap dice "BGE-m3 (768 dims)"; el design B3 §8 y los specs de persistencia dicen `vector(1024)`.
- **Decisión:** **1024**. Se corrige el roadmap (B4.0). El VO `Embedding` no fuerza dim, así que el contrato real lo impone la **columna** `vector(1024)` (rechaza otras dims) + una validación defensiva en el adaptador.
- **Consecuencias:** la columna es la última línea de defensa; cualquier modelo que no emita 1024 falla el INSERT con error claro.
- **Alternativas:** 768 (descartada: es BGE-base/large, error de copy-paste verificado contra el model card de BAAI/bge-m3).

### D2 — Índice vectorial: HNSW parcial
- **Decisión:** `CREATE INDEX ix_chunks_embedding_hnsw USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64) WHERE deleted_at IS NULL`.
- **Consecuencias:** recall alto out-of-the-box para inserts incrementales; el índice **parcial** replica `ix_chunks_source_active` (no indexa soft-deleted, ahorra memoria). Cosine = la métrica que B5 usará en el retrieval.
- **Alternativas:** IVFFlat (descartada: no se crea sobre tabla vacía, requiere reindex periódico, peor para dataset dinámico).

### D3 — Endpoint Ollama: `POST /api/embed`
- **Decisión:** request `{"model": <embedding_model>, "input": str | list[str]}`; response `{"embeddings": [[...], ...]}` (**plural**, array-de-arrays). `embed(text)` → `embeddings[0]`; `embed_batch(texts)` → `embeddings` completo en orden.
- **Alternativas:** `/api/embeddings` (singular, compat OpenAI) — **deprecado** en la doc oficial de Ollama. Descartado.

### D4 — Persistencia del vector: en el INSERT
- **Decisión:** el embedding se genera en el use case **antes** de `persist_chunks`, y se escribe en el **mismo INSERT** (no un UPDATE posterior). Ver §5.
- **Consecuencias:** un solo write por chunk; el índice HNSW se actualiza en el insert; sin segunda pasada bajo RLS.

### D5 — Alcance: write-only
- **Decisión:** B4 vectoriza + indexa. **No** se extiende `SearchPort` con `vector_search`/`semantic_search`. `lexical_search` se implementa (el puerto lo exige) pero su **uso** (query) es B5.
- **Consecuencias:** B4 no toca el read-path; B5 construye el retrieval híbrido (cosine + BM25 + RRF) sobre lo que B4 deja.

### D6 — Tokenizer: `BgeTokenCounter` real entra en B4
- **Decisión:** se implementa `BgeTokenCounter` con la lib **`tokenizers`** (HuggingFace, Rust-backed, standalone — NO `transformers`, que es pesada) cargando el tokenizer de `BAAI/bge-m3` una sola vez en `__init__`. Se inyecta en `ChunkingService` por constructor; el `CharTokenCounter` sigue siendo el default (regresión B3).
- **Consecuencias:** el "512 tokens" respeta el límite real del modelo. El `tokenizer.json` de bge-m3 se resuelve por `huggingface_hub` (cacheado) o se bundlea en la imagen para no depender de red en runtime (ver §7). `tokenizers` es la única dep nueva pesada — confinada al `BgeTokenCounter`.
- **Alternativas:** `transformers` (descartada: ~GB de deps); `tiktoken` (descartada: no es el tokenizer de bge-m3).

### D7 — Embed dentro de la txn del worker, con timeout agresivo
- **Decisión:** `embed_batch` corre **dentro** de la única txn del worker (`session.begin()`), con timeout HTTP agresivo (default `ollama_timeout_seconds = 30`, configurable). Un fallo (timeout/red/dim) **propaga** → rollback de la txn de datos → la Source se marca `failed` en txn independiente + dead-letter (manejo de B3, reusado).
- **Consecuencias:** mantiene la txn abierta durante el HTTP (riesgo idle-in-transaction, R5) — aceptable con timeout agresivo y volumen bajo; si aparece presión, se mueve el embed antes del `begin()` (cambio localizado).

### D8 — Consistencia dual-write PG + OpenSearch (decidida aquí)
- **Contexto:** B4 escribe en **dos** sistemas no transaccionales entre sí: pgvector (dentro de la txn PG) y OpenSearch (HTTP, fuera de cualquier txn). Hay riesgo de inconsistencia (chunks en PG sin doc en OpenSearch, o viceversa).
- **Decisión:** **orden `embed → persist_chunks → index OpenSearch`, todo dentro del bloque del worker.** El `index()` a OpenSearch ocurre **después** de `persist_chunks` pero **dentro** del `try` del worker: si falla, propaga → rollback PG + Source `failed` + dead-letter, y el **reproceso** (re-ingestión) re-indexa. El `index()` es **idempotente** (`doc_id = chunk.id`), así que reprocesar no duplica. Postgres es la **fuente de verdad**; OpenSearch es un índice derivado reconstruible.
- **Consecuencias:** ventana mínima (commit PG ok + index falla) → Source `failed` → reproceso idempotente la cierra. No se intenta 2PC (sobreingeniería para un índice derivado).
- **Alternativas:** index fuera de la txn tras commit (deja chunks en PG sin index si falla, sin señal de error); outbox pattern (sobredimensionado para B4).

---

## 2. `OllamaEmbeddingAdapter` (B4.2) — `embedding-port-ollama-adapter`

`infrastructure/adapters/embedding/ollama_adapter.py`. Implementa `EmbeddingPort` (ABC ya existe). Cliente HTTP async con **`httpx.AsyncClient`** (elegido sobre aiohttp: ya está en el ecosistema FastAPI; **`pytest-httpx`** —dev-dep desde B2— permite mockear `/api/embed` en los unit tests sin red ni Ollama real).

```python
# esquemático
class OllamaEmbeddingAdapter(EmbeddingPort):
    def __init__(self, *, base_url: str, model: str = "bge-m3", timeout_s: float = 30.0): ...
    async def embed(self, text: str, model: str = "bge-m3") -> Embedding:
        vecs = await self._post_embed([text], model)
        return Embedding(values=tuple(vecs[0]), model=model)
    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Embedding]:
        vecs = await self._post_embed(texts, model)
        return [Embedding(values=tuple(v), model=model) for v in vecs]
    async def _post_embed(self, inputs, model) -> list[list[float]]:
        # POST {base_url}/api/embed  body {"model": model, "input": inputs}
        # response key "embeddings" (plural). Valida: presente, len == len(inputs), cada dim == 1024.
```

**Validación defensiva (D1):** cada vector DEBE tener `len == 1024` o se levanta `EmbeddingDimensionError`. Si falta la key `embeddings` o el shape no cuadra → `EmbeddingResponseError`. Timeout/conexión → `EmbeddingUnavailableError`.

**Jerarquía de errores** (en el mismo módulo, análoga a `StorageError` de B3):
```
EmbeddingError(Exception)
 ├─ EmbeddingUnavailableError   # timeout, conexión, 5xx de Ollama
 ├─ EmbeddingResponseError      # falta 'embeddings', shape inesperado, count != input
 └─ EmbeddingDimensionError     # dim != 1024
```
`httpx` **solo** se importa aquí (barrier `import-linter`).

---

## 3. `OpenSearchSearchAdapter` (B4.5) — `opensearch-bm25-indexing`

`infrastructure/adapters/search/opensearch_adapter.py`. Implementa `SearchPort` (`index`/`lexical_search`/`delete`). Cliente **`opensearch-py`** async (`AsyncOpenSearch`) a `opensearch-master:9200` (config `opensearch_url` en settings). En B4 se usan `index()` y `delete()` (write); `lexical_search()` se implementa funcional (el puerto lo exige y para no dejar un stub) pero **su uso es B5**.

**Índice y mapping** — un índice compartido `mobeats-kb-chunks` (multi-tenant por filtro, no por índice; estándar y escalable). `ensure_index()` idempotente:
```json
{ "mappings": { "properties": {
  "text":        { "type": "text" },                 // analizado → BM25
  "org_id":      { "type": "keyword" },              // filtro tenant (B5)
  "project_id":  { "type": "keyword" },
  "source_id":   { "type": "keyword" },
  "chunk_index": { "type": "integer" },
  "language":    { "type": "keyword" }
}}}
```
`doc_id = chunk.id` (idempotencia para D8). Cada doc lleva la metadata multi-tenant para que B5 filtre por `org_id`/`project_id` (OpenSearch no tiene RLS de Postgres — el aislamiento en lectura lo impone el **filtro de query** de B5, alimentado por estos keywords). `opensearch-py` **solo** se importa aquí (barrier).

> **Nota:** la "D9" que mencionó una spec NO existe — solo hay D1–D8. La metadata multi-tenant en cada doc es consecuencia de D5 + el impacto multi-tenancy (§9), no una decisión aparte.

---

## 4. Migración pgvector (B4.3) — `vector-persistence-pgvector`

Nueva migración Alembic, `down_revision = 'b3c4d5e6f7a8'` (la de B3). **No toca** la migración de B3.

```sql
-- upgrade
ALTER TABLE chunks ADD COLUMN embedding vector(1024);          -- NULLABLE (chunks B3 existentes quedan válidos)
CREATE INDEX ix_chunks_embedding_hnsw ON chunks
  USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64)
  WHERE deleted_at IS NULL;                                     -- parcial, igual que ix_chunks_source_active
-- downgrade
DROP INDEX IF EXISTS ix_chunks_embedding_hnsw;
ALTER TABLE chunks DROP COLUMN IF EXISTS embedding;
```
`vector(1024)` requiere `CREATE EXTENSION vector` — **ya está** (ADR-017, `postInitApplicationSQL`). La columna nullable es lo que permite la regresión B3 (chunks sin embedding siguen válidos).

---

## 5. Escritura del vector en `persist_chunks` (B4.4) + casteo (R3)

`SQLAChunkRepository.persist_chunks` hoy hace un bulk INSERT con `rows: list[dict]` y columnas explícitas. B4:
1. Agrega `embedding` a la lista de columnas y al `VALUES` con **cast explícito**: `... , CAST(:embedding AS vector))`.
2. Cada row formatea el vector como **literal pgvector string**: `"[" + ",".join(repr(float(v)) for v in chunk.embedding.values) + "]"`, o `None` si `chunk.embedding is None` → se bindea `None` → `NULL` (el CAST de NULL es NULL).

> **Decisión de casteo (R3):** se usa el **literal string + `CAST(... AS vector)`**, NO la lib `pgvector` SQLAlchemy type. Razón: el repo ya usa `sa.text` crudo con bind dicts (consistencia); evita una dep/ORM-type nuevo. Un test de integración (`test_persist_chunks_writes_embedding_vector_1024`) verifica el round-trip real contra Postgres+pgvector.

El INSERT sigue corriendo bajo la **txn + GUC** del worker (RLS cubre el write, §9).

---

## 6. Integración en el use case / worker (B4.7) — `embedding-pipeline-integration`

`IngestDocumentUseCase.__init__` gana dos deps **opcionales** (default `None` = comportamiento B3 idéntico):
```python
def __init__(self, *, storage, parser_factory, chunking_service, chunk_repo,
             embedding_port: EmbeddingPort | None = None,
             search_port: SearchPort | None = None): ...
```

Flujo (dentro de la txn del worker, D7/D8):

```
worker.run_ingest_source (1 txn, set_tenant_guc):
  use_case.execute():
    parse → chunk → materializa Chunk[] (embedding=None)
    [re-ingestión: soft_delete_active_chunks + bump_source_version]   ← chunks NUEVOS
    IF embedding_port:                                                 ── D7 (dentro de la txn)
        vecs = await embedding_port.embed_batch([c.text for c in chunks])
        chunks = [replace(c, embedding=vecs[i]) for i,c in enumerate(chunks)]
    persist_chunks(chunks, version)                                    ── D4 (embedding en el INSERT)
    IF search_port:                                                    ── D8 (después de persist, dentro del try)
        for c in chunks: await search_port.index("mobeats-kb-chunks", str(c.id.value), {text, org_id, ...})
    mark Source completed
  # cualquier excepción (embed/persist/index) → rollback + Source failed + dead-letter (B3)
```

**Diagrama de secuencia:**
```mermaid
sequenceDiagram
  participant W as worker (txn+GUC)
  participant UC as IngestDocumentUseCase
  participant E as OllamaEmbeddingAdapter
  participant R as SQLAChunkRepository
  participant S as OpenSearchSearchAdapter
  W->>UC: execute()
  UC->>UC: parse → chunk → Chunk[](embedding=None)
  UC->>E: embed_batch(texts)  (D7, timeout 30s)
  E-->>UC: Embedding[](1024)  | error → propaga
  UC->>R: persist_chunks(chunks con embedding)  (D4, INSERT+CAST, bajo RLS)
  UC->>S: index(chunk) por chunk  (D8, idempotente doc_id=chunk.id)
  S-->>UC: ok | error → propaga (rollback + Source failed)
  UC->>R: update_source_status(completed)
```

**Re-ingestión (R2):** los chunks que se materializan tras `soft_delete_active_chunks + bump_source_version` son chunks **nuevos** → pasan por `embed_batch` igual que en la ingesta inicial (el `IF embedding_port` cubre ambos caminos porque opera sobre el mismo `chunks[]`). El test `test_reingestion_new_chunks_get_embedding_not_null` lo verifica. **Nunca** quedan con `embedding=NULL` si hay `embedding_port`.

El worker `run_ingest_source` instancia `OllamaEmbeddingAdapter(base_url=settings.ollama_base_url, ...)` y `OpenSearchSearchAdapter(base_url=settings.opensearch_url)` y los inyecta. Los tests de B3 que construyen el use case sin estos puertos siguen verdes (default `None`).

---

## 7. `BgeTokenCounter` (B4.6) — `chunking-bge-tokenizer`

`application/services/chunking.py` ya define `TokenCounter` (Protocol) y `CharTokenCounter` (default B3) — ambos **puros** (sin vendor SDK). B4 agrega `BgeTokenCounter` en **`infrastructure/tokenizers/bge_token_counter.py`** — NO en `application`, porque importa `tokenizers` (vendor SDK que el lint confina a infra). Implementa el Protocol `TokenCounter` (que vive en `application`) y se inyecta al `ChunkingService` desde el composition root del worker:
```python
class BgeTokenCounter:                  # satisface el Protocol TokenCounter
    def __init__(self, tokenizer_path_or_id: str = "BAAI/bge-m3"):
        from tokenizers import Tokenizer            # import local, confinado
        self._tok = Tokenizer.from_pretrained(tokenizer_path_or_id)   # UNA vez
    def count(self, text: str) -> int:
        return len(self._tok.encode(text).ids)
```
- **Carga una sola vez** (en `__init__`, no por chunk) — test `tokenizer-carga-una-sola-vez`.
- **Inyección por constructor** en `ChunkingService(token_counter=BgeTokenCounter())` → `chunk_size=512` ahora son **tokens reales**. El default sigue siendo `CharTokenCounter` → **regresión B3 intacta**.
- **Dep `tokenizers`** (no `transformers`). El `tokenizer.json` de bge-m3: en runtime/imagen se cachea vía `HF_HOME`/bundle para no depender de red; en CI los tests del counter pueden marcarse o usar un tokenizer cacheado. (Decisión fina del apply; el design fija la lib y el patrón de carga única.)

> ⚠️ **Acoplamiento worker↔chunking:** si el worker pasa a usar `BgeTokenCounter`, su carga (~segundos la primera vez) debe ocurrir en el `on_startup` del worker (ctx), no por job. Se anota para el apply.

---

## 8. Chart de Ollama (B4.1) — `ollama-helm-deploy`

`charts/mobeats-kb/templates/ollama-*.yaml` (nuevo) + `values`. Servicio K8s **`mobeats-kb-ollama`** (patrón de nombres B1), puerto **11434** (default Ollama). `ollama_base_url` default `http://mobeats-kb-ollama:11434`.
- `Deployment` (imagen `ollama/ollama`, tag fijo **no `latest`**) + `Service` + `PVC` (`/root/.ollama/models`, `hostpath`, `>= 2Gi`).
- **Warm-up de `bge-m3`:** init container / Job que hace `ollama pull bge-m3` antes de marcar Ready (el resultado observable: `/api/embed` responde dim 1024). El spec exige el resultado, no la estrategia.
- **Settings nuevos** (`api/settings.py`): `ollama_base_url`, `embedding_model` (default `bge-m3`), `ollama_timeout_seconds` (default 30), `opensearch_url`. ConfigMap del backend expone `OLLAMA_BASE_URL` + `EMBEDDING_MODEL` a api y worker.
- **Swap local↔AWS** por values (`ollama.enabled`): in-cluster local; node group/servicio gestionado en AWS (regla de oro §1.1).

---

## 9. Impacto multi-tenancy / RLS

- **pgvector:** el embedding vive en `chunks`, que ya tiene `FORCE ROW LEVEL SECURITY` por `org_id`. El write del embedding corre bajo el **GUC** que el worker ya setea (`set_tenant_guc`). Sin GUC → la policy WITH CHECK rechaza → 0 rows (fail-safe). Tests: `test_persist_embedding_without_guc_fails_closed`, `test_embedding_chunk_invisible_to_other_org`.
- **OpenSearch:** NO tiene RLS de Postgres. El aislamiento en lectura (B5) se impone con un **filtro obligatorio por `org_id`/`project_id`** sobre los keywords que B4 indexa en cada doc. B4 (write) garantiza que esa metadata esté presente y correcta en cada doc; B5 (read) la usa. El test `test_keyword_filter_by_org_id_isolates_tenant_documents` valida que el filtro aísla (usando el cliente directo, sin adelantar el retrieval).

---

## 10. Strict TDD, gate y `forbidden_modules`

- **Unit (mock/fake):** `OllamaEmbeddingAdapter` con `pytest-httpx` (parseo `embeddings` plural, dim 1024, jerarquía de errores, timeout); `BgeTokenCounter` (count real, carga única); casteo del literal pgvector.
- **Integration (testcontainers):** Postgres+pgvector (migración, INSERT con embedding, índice HNSW, RLS) + OpenSearch (index/mapping/delete/metadata) + Ollama **fake** (httpx mock o stub) para el E2E del pipeline.
- **Regresión:** `embedding_port=None ∧ search_port=None` → pipeline B3 idéntico (gate B3 verde).
- **Gate B4:** `uv run pytest` + `uv run lint-imports` exit 0; cobertura ≥ 90% sobre los módulos nuevos.
- **`forbidden_modules` nuevos** (contrato "Only adapters touch infrastructure SDKs"): `httpx`, `opensearch_py`/`opensearchpy`, `tokenizers` — confinados a sus adaptadores. **Decisión firme:** `BgeTokenCounter` vive en `infrastructure/tokenizers/` (no en `application`), implementa el Protocol `TokenCounter` de `application` y se inyecta — así `tokenizers` queda confinado a infra y `application` se mantiene puro. NO hay excepción al contrato hexagonal.

---

## 11. Reconciliación con las specs (puntos que este design cierra)

| Punto abierto en la spec | Resolución del design |
|--------------------------|-----------------------|
| Lib HTTP (aiohttp/httpx) | **httpx** (`pytest-httpx` ya está para mockear) |
| Lib tokenizer | **`tokenizers`** standalone (no `transformers`) |
| Nombres de excepciones del adapter | `EmbeddingError` → `EmbeddingUnavailableError` / `EmbeddingResponseError` / `EmbeddingDimensionError` |
| Timeout default | `ollama_timeout_seconds = 30` (configurable) |
| Service K8s Ollama | `mobeats-kb-ollama:11434` |
| Settings | `ollama_base_url`, `embedding_model`, `ollama_timeout_seconds`, `opensearch_url` |
| Casteo pgvector | literal string + `CAST(:embedding AS vector)` (no la lib pgvector) |
| "D9" mencionada por opensearch spec | No existe; es consecuencia de D5 + §9, sin numerar |
| Índice OpenSearch | índice compartido `mobeats-kb-chunks`, multi-tenant por filtro keyword |
| Dual-write PG+OpenSearch | **D8**: embed→persist→index dentro del try; index idempotente; PG fuente de verdad; reproceso cierra inconsistencias |
| `BgeTokenCounter` y hexagonal | **Decidido:** vive en `infrastructure/tokenizers/` (implementa el Protocol de `application`); `tokenizers` confinado a infra |

---

## 12. Mapeo capability ↔ fase

| Fase | Capability(es) |
|------|----------------|
| B4.0 | (gate) corrección roadmap 768→1024 + decisiones |
| B4.1 | `ollama-helm-deploy` |
| B4.2 | `embedding-port-ollama-adapter` |
| B4.3 + B4.4 | `vector-persistence-pgvector` |
| B4.5 | `opensearch-bm25-indexing` |
| B4.6 | `chunking-bge-tokenizer` |
| B4.7 + B4.8 | `embedding-pipeline-integration` |

## Próximo paso
`/sdd-tasks` para `bloque-4-embeddings`: checklist B4.0–B4.8 con dependencias, agrupado por fase, cada tarea completable en una sesión, Strict TDD por capability.
