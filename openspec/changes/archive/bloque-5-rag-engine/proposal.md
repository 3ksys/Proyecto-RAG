# Proposal — Bloque 5: RAG Engine

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-5-rag-engine` |
| Estado | Draft (proposal) |
| Fase del roadmap | Bloque 5 de 9 (B0–B8) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-07 |
| Branch | `5_rag_engine` |
| Depende de | **B2** (auth/RBAC, RLS por `org_id`, `set_tenant_guc`), **B3** (endpoints `/query` y `/validate/test-case` con contrato + RBAC), **B4** (sustrato de retrieval: `chunks.embedding vector(1024)` + índice HNSW cosine, OpenSearch BM25, `EmbeddingPort`/Ollama) |
| Habilita | **B6** (frontend chat sobre `/query`), **B7** (observabilidad — spans LLM/retrieval) |

---

## Why

El PRD define el corazón del producto como **preguntar en lenguaje natural y recibir una respuesta fundamentada con las fuentes citadas** (PRD §5: consulta RAG). Hasta B4 tenemos todo el sustrato pero **inerte para consultar**: B3 dejó los endpoints `/query` y `/validate/test-case` devolviendo un contrato `{status: "not_implemented_until_b5"}`, y B4 dejó los chunks **vectorizados en pgvector e indexados en OpenSearch BM25** — pero **nadie los lee todavía**.

**B5 es el bloque que hace al producto responder.** Materializa el flujo central del PRD: pregunta → **retrieval híbrido** (semántico pgvector + léxico BM25, fusionados con RRF) → **generación fundamentada** con Claude (citando fuentes) → respuesta con `sources[]` y `confidence`. Todo orquestado por un **grafo LangGraph** de 5 nodos, y cableado a los endpoints que B3 dejó esperando.

El terreno está preparado (verificado en la exploración SDD):
- `LLMPort` existe como **stub ABC** (`generate`/`stream`); falta el `ClaudeAdapter`.
- `EmbeddingPort` + `OllamaEmbeddingAdapter` (dim 1024) **completos** — se reusan para embeddear la **query**.
- `SearchPort.lexical_search` (BM25) **implementado** en B4 pero **nunca invocado** (D5 de B4, write-only) — B5 lo activa.
- pgvector listo (HNSW cosine) pero **la query semántica no existe** — B5 la crea.
- `langgraph` y `anthropic` ya en deps; `rag/` y `rag/nodes/` están **vacíos**.

A diferencia de B1 (infra) y al igual que B2/B3/B4, **B5 es CÓDIGO de aplicación** (+ un adapter de LLM nuevo) y se desarrolla con **Strict TDD real**.

> **Frontera arquitectónica clave (import-linter):** las capas son `api > rag > application > ports > domain`. `mobeats_kb.infrastructure` **NO** está en esa cadena y `rag/` **no puede importar `infrastructure`**. Por lo tanto los **nodos del grafo dependen SOLO de puertos inyectados** (`LLMPort`, `EmbeddingPort`, `SearchPort`, `RetrievalPort`); la **composición** de adaptadores concretos ocurre en `api/routers/query.py` (composition root, como `sources.py` de B3). `anthropic` queda confinado a `infrastructure/adapters/llm/`.

---

## What Changes

B5 materializa el roadmap §"Bloque 5" (B5.1–B5.8 + B5.10), **con las decisiones-gate ya cerradas** (exploración + equipo — ver §Decisiones cerradas).

### 1. `LLMPort` → `ClaudeAdapter` + settings (B5.1)
Implementar el `LLMPort` (ABC ya existe: `generate(system, messages, ...)→str`, `stream(...)`) en `infrastructure/adapters/llm/` con **`AsyncAnthropic.messages.create`** (system + messages, **`tool_use`** para structured output del `query_analyzer`/`validator`, **prompt caching** para el contexto largo). Errores del SDK → excepciones de dominio tipadas. Swappable a Bedrock por config. Settings nuevos: `anthropic_api_key` (Secret K8s), `llm_model` (default Claude **Sonnet**), `llm_max_tokens`. **Pin** de versiones `langgraph`/`anthropic` en `pyproject`.

### 2. `RetrievalPort` + `PgVectorRetrievalAdapter` (B5.3 — semántico)
**Nuevo** `RetrievalPort` (ABC): `semantic_search(query_vector, project_id, top_k) → list[RetrievedChunk]`. Adapter en `infrastructure/persistence/postgres/` con el SQL cosine (`ORDER BY embedding <=> CAST(:qvec AS vector) LIMIT :k WHERE deleted_at IS NULL AND project_id = :pid`), respetando **RLS por `org_id` vía GUC** (`set_tenant_guc`, como el worker) + filtro `project_id` explícito. `ChunkRepositoryPort` queda **puro de escritura**. Chunks con `embedding NULL` (pre-B4) quedan fuera de la ANN por diseño.

### 3. Nodos `retriever` + `reranker` — búsqueda híbrida + RRF (B5.3 + B5.4 / AD-004)
Nodo **retriever**: búsqueda **paralela** (`asyncio.gather`) de `RetrievalPort.semantic_search` + `SearchPort.lexical_search(filters={org_id, project_id})` — ambas SIEMPRE juntas (sin fuga multi-tenant). Nodo **reranker**: **Reciprocal Rank Fusion** (RRF, `score = Σ 1/(k+rank_i)`, k=60) sobre los rankings ordinales de las dos listas. El reranker queda detrás de una abstracción estable (puerta abierta a cross-encoder si RAGAS no alcanza, AD-004).

### 4. Nodos `query_analyzer` + `generator` + confidence (B5.2 + B5.5 + B5.7 / AD-005)
Nodo **query_analyzer**: clasifica intención (consulta vs validación) y extrae filtros vía `tool_use` del `ClaudeAdapter`; rutea condicionalmente al `validator`. Nodo **generator**: prompt con los chunks reranked + **grounding estricto** (PRD §5.3: NUNCA responder sin respaldo de chunks; citar `source_url`; decir explícitamente si no hay contexto suficiente) → respuesta con citas. **`confidence`** derivado de los scores RRF de retrieval (AD-005, sin segunda llamada LLM → respeta el P95 2000ms).

### 5. Grafo LangGraph + nodo `validator` + use cases (B5.6 + ensamblado)
`build_graph(ports...)` en `mobeats_kb.rag`: `StateGraph(RAGState: TypedDict)` con los 5 nodos async (`query_analyzer → retriever → reranker → generator`, con ruteo condicional `query_analyzer → validator` cuando intención=validación). Implementar `QueryKnowledgeUseCase.execute` (inyectar `RetrievalPort`) y `ValidateTestCaseUseCase.execute` (**fix**: alinear `test_case: dict`, agregar `EmbeddingPort` + `RetrievalPort` al constructor).

### 6. Cableado de endpoints + composition root (B5.8)
Reemplazar los stubs de `api/routers/query.py` y `validate.py`: composition root con `Depends(get_claude_adapter, get_retrieval_adapter, ...)` + `set_tenant_guc` (RLS), invocando el use case real. **Agregar `confidence: float | None`** a `QueryResponse` (aditivo, no rompe B6). Decidir `suggestions`/`confidence` en `ValidateResponse`.

### 7. Evaluación RAGAS (B5.10)
`ragas` al grupo dev de `pyproject`. Script `eval/ragas_eval.py`: query conocida → respuesta con fuentes correctas, métricas `faithfulness`/`answer_relevancy`/`context_precision`/`context_recall`. Validación de calidad **offline** (NO en el hot path); feedback para AD-004 (si `context_precision < 0.75` → evaluar cross-encoder).

### Entregable
`POST /query` con una pregunta en lenguaje natural devuelve una **respuesta fundamentada** con `sources[]` citadas y `confidence`, vía el grafo LangGraph (retrieval híbrido + RRF + Claude con grounding estricto), bajo RLS por org/project. `POST /validate/test-case` valida un test case contra las specs recuperadas. RAGAS verifica la calidad mínima offline.

---

## Out of Scope

- **Doc Gen Worker (DOCX/PDF)** → **change separado** (roadmap B5.9). El endpoint `/documents/generate` ya encola (B3); falta el worker, que es async, con template engine, binarios y SLA propio (P95 8000ms vs 2000ms del query) — NO es un nodo del grafo. Se difiere para no inflar B5 ni mezclar SLAs.
- **Cross-encoder reranking** → diferido. B5 usa **RRF** (AD-004 "RRF primero"); cross-encoder solo si RAGAS no alcanza thresholds (requeriría modelo en infra + conservar `_score` en el adapter de OpenSearch).
- **Faithfulness en runtime** → fuera del hot path. Se evalúa con **RAGAS offline** (PRD §6.1); el `confidence` de runtime sale de los scores de retrieval.
- **Whisper / transcript / video** (AD-006) → siguen diferidos (`pending_transcription` de B3).
- **Streaming de la respuesta al cliente** → B6 (frontend). B5 devuelve la respuesta completa; el `LLMPort.stream` existe pero su uso en SSE es del frontend.
- **Frontend** → B6. **Observabilidad / SigNoz (spans LLM)** → B7. **Deploy AWS** → B8.

---

## Módulos y servicios afectados

| Artefacto | Acción |
|-----------|--------|
| `apps/backend/src/mobeats_kb/infrastructure/adapters/llm/` (nuevo) | `ClaudeAdapter` (`LLMPort`) — AsyncAnthropic, tool_use, prompt caching (B5.1) |
| `apps/backend/src/mobeats_kb/api/settings.py` | `anthropic_api_key`, `llm_model`, `llm_max_tokens` (B5.1) |
| `apps/backend/src/mobeats_kb/ports/retrieval_port.py` (nuevo) | `RetrievalPort` ABC + `RetrievedChunk` (B5.3) |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/retrieval_adapter.py` (nuevo) | `PgVectorRetrievalAdapter` — cosine query bajo RLS (B5.3) |
| `apps/backend/src/mobeats_kb/rag/` + `rag/nodes/` (vacíos hoy) | `RAGState`, `build_graph(ports)`, nodos query_analyzer/retriever/reranker/generator/validator + RRF (B5.2–B5.6) |
| `apps/backend/src/mobeats_kb/application/use_cases/query_knowledge.py` | `execute` real (inyectar `RetrievalPort`) (B5.8) |
| `apps/backend/src/mobeats_kb/application/use_cases/validate_test_case.py` | `execute(test_case: dict)` + `EmbeddingPort`/`RetrievalPort` en constructor (fix + B5.8) |
| `apps/backend/src/mobeats_kb/api/routers/query.py` + `validate.py` | Composition root: `Depends` + `set_tenant_guc` + use case real (B5.8) |
| `apps/backend/src/mobeats_kb/api/schemas/query.py` | `confidence: float \| None` en `QueryResponse` (aditivo) (B5.8) |
| `apps/backend/pyproject.toml` | pin `langgraph`/`anthropic`; `ragas` (dev); `anthropic` ya en `forbidden_modules` |
| `apps/backend/tests/` | unit (ClaudeAdapter mock, RRF, nodos con ports mock) + integration (pgvector cosine + RLS, grafo, endpoint E2E) |
| `eval/ragas_eval.py` (nuevo) | Eval RAGAS offline (B5.10) |
| `charts/mobeats-kb/` | Secret `anthropic-api-key` + env del API (B5.1) |
| `docs/adr/` | ADRs de B5 (LLMPort/Claude, RetrievalPort, RRF/AD-004, confidence/AD-005, grafo) |

---

## Trazabilidad al PRD

- **Consulta RAG** (PRD §5.1): retrieval híbrido (semántico pgvector + BM25 OpenSearch) + fusión → top-K chunks. **Es el núcleo de B5.**
- **Routing por intención** (PRD §5.2): el `query_analyzer` clasifica consulta vs validación y rutea.
- **Generación fundamentada con citas** (PRD §5.3): grounding estricto — nunca responder sin respaldo; citar fuentes; declarar si no hay contexto.
- **Multi-tenancy** (PRD seguridad): el retrieval filtra por `org_id` (RLS GUC) + `project_id` (explícito) en ambos lados (pgvector + OpenSearch keyword).
- **SLA** (PRD §6.3): P95 2000ms bajo 200 VUs → `confidence` de retrieval (no faithfulness en runtime); prompt caching del system+contexto.
- **Calidad** (PRD §6.1): RAGAS `faithfulness ≥ 0.85` / `context_precision ≥ 0.75` como gate de evaluación **offline**.
- **Protocolos estándar** (§1.1): Claude detrás de `LLMPort` (swappable a Bedrock); todo lo específico en `infrastructure/adapters/llm/`.

---

## Plan de rollback

B5 es **código de aplicación + un adapter de LLM + un adapter de retrieval** (sin migraciones nuevas — el esquema de B4 ya tiene la columna/índice):

- **Código (adapters/nodos/grafo/use cases)**: `git revert` de los commits del branch `5_rag_engine`. Como B6 aún no existe, nada downstream depende todavía.
- **Endpoints**: si el grafo falla, se puede revertir el cableado de `query.py`/`validate.py` al stub `not_implemented_until_b5` (el resto del contrato no cambia; `confidence` es aditivo). El frontend (B6) aún no consume.
- **Sin migraciones**: B5 NO toca el esquema (lee la columna `embedding` de B4). Nada que `alembic downgrade`.
- **Sin datos de producción** (entorno local/dev). El `anthropic_api_key` es un Secret; si falta, el `/query` falla con error claro (no fail-open).

---

## Strict TDD en B5 (CÓDIGO de aplicación)

Igual que B2/B3/B4, **B5 es código de aplicación** → **Strict TDD ACTIVO**:

1. **Unit (mock/fake)**: `ClaudeAdapter` (mock del SDK anthropic: messages.create, tool_use, errores); **RRF** (determinístico — fusión de dos rankings conocidos); cada **nodo** del grafo con ports mockeados; el `query_analyzer` (clasificación/filtros vía tool_use mockeado).
2. **Integration (testcontainers)**: `PgVectorRetrievalAdapter` (Postgres+pgvector — cosine query, **aislamiento RLS** org A/B, exclusión de `embedding NULL`, filtro `project_id`); el grafo completo con `ainvoke` + ports; endpoint `/query` E2E (auth + RLS + composición real, Claude mockeado o fake).
3. **RAGAS** (B5.10): eval offline de calidad (no es parte del gate de tests unit/integration, pero sí del cierre del bloque).
4. **Gate B5**: `uv run pytest` + `uv run lint-imports` exit 0 (`anthropic` confinado a `infrastructure/adapters/llm/`, `rag/` sin importar `infrastructure`), cobertura ≥ 90% sobre los módulos nuevos.

---

## Riesgos

| # | Riesgo | Severidad | Mitigación |
|---|--------|-----------|------------|
| R1 | **`import-linter`**: `rag/` no puede importar `infrastructure`; un nodo que importe un adapter concreto rompe CI | **Alta** | Nodos dependen SOLO de ports; composición en `api/routers/`; `build_graph(ports)` factory |
| R2 | **RLS**: la query cosine sin `set_tenant_guc` → 0 filas o fuga | **Alta** | Composition root setea el GUC antes (patrón `sources.py`/worker); test de aislamiento org A/B sobre el path real |
| R3 | **SLA P95 2000ms**: Claude es la latencia dominante; una 2ª llamada LLM (faithfulness) lo rompe | **Alta** | `confidence` de retrieval (AD-005), no faithfulness en runtime; prompt caching del system+contexto; retrieval paralelo |
| R4 | **Grounding débil**: el LLM "alucina" sin respaldo de chunks | **Alta** | Prompt de grounding estricto (PRD §5.3): citar o declarar "sin contexto suficiente"; RAGAS `faithfulness` lo mide |
| R5 | **Desajuste `ValidateTestCaseUseCase`** (`test_case:str` vs schema `dict`; falta `EmbeddingPort`) | Media | Fix en B5.5/B5.8: alinear `dict` + inyectar `EmbeddingPort`/`RetrievalPort` |
| R6 | **`confidence` ausente en `QueryResponse`** (el roadmap lo promete) | Media | Agregar `confidence: float\|None` (aditivo, no rompe B6) |
| R7 | **`langgraph`/`anthropic` sin pin** → un breaking del SDK rompe el grafo/adapter | Media | Pinear rangos en B5.1 |
| R8 | **Asimetría sem/BM25**: chunks pre-B4 (`embedding NULL`) aparecen en BM25 pero no en la ANN | Baja | RRF maneja listas de distinto largo; documentado; re-ingesta re-embeddea |
| R9 | **OpenSearch descarta `_score`** (adapter B4) → bloquea cross-encoder futuro | Baja | RRF usa ranking ordinal (no necesita score); si AD-004 escala, modificar el adapter (deuda documentada) |

---

## Decisiones cerradas (exploración SDD + equipo)

| ID | Decisión | Resolución |
|----|----------|-----------|
| **AD-004** | Reranking | **RRF puro** (k=60, ranking ordinal). Cross-encoder diferido (solo si RAGAS no alcanza `context_precision ≥ 0.75`); el reranker queda detrás de una abstracción estable |
| **AD-005** | Confidence | Derivado de los **scores RRF de retrieval** en runtime (barato, respeta P95 2000ms). **Faithfulness → RAGAS offline**. Se agrega `confidence: float\|None` a `QueryResponse` |
| **D-retrieval** | Query semántica | **Nuevo `RetrievalPort` + `PgVectorRetrievalAdapter`** (cosine bajo RLS). `ChunkRepositoryPort` queda puro de escritura; `SearchPort` no hace cosine (ISP) |
| **D-grafo** | LangGraph | `StateGraph` + nodos en `mobeats_kb.rag`, dependiendo SOLO de ports inyectados; composición en `api/routers/query.py` |
| **D-scope** | Alcance | B5 = `/query` + `/validate/test-case` vía el grafo. **Doc Gen Worker diferido** (change separado) |
| **D-citas** | Fuentes | `source_url` + `chunk_index` del chunk recuperado (sin JOIN a `sources`; el frontend resuelve nombre si hace falta) |
| **D-validate** | Fix | `ValidateTestCaseUseCase.execute(test_case: dict)` + `EmbeddingPort`/`RetrievalPort` en el constructor (alinea con el schema) |
| **D-llm** | Modelo | `ClaudeAdapter` en infra; default Claude **Sonnet** (configurable, swappable a Bedrock); pin de `langgraph`/`anthropic` |
| **D-tipado** | Respuesta | `RAGState` como `TypedDict` (patrón LangGraph); el use case mapea a `list[dict]` del schema (sin VO de dominio nuevo obligatorio en B5) |

---

## Próximo paso

`/sdd-spec` y `/sdd-design` para `bloque-5-rag-engine`. **Capabilities (specs delta) propuestas**:
- `llm-generation` (B5.1)
- `semantic-retrieval` (B5.3 semántico)
- `hybrid-search-fusion` (B5.3 híbrido + B5.4 RRF)
- `rag-graph` (B5.2/B5.5/B5.6 — grafo + nodos)
- `query-answering` (B5.7/B5.8 — /query + confidence)
- `test-case-validation` (B5.6/B5.8 — /validate)
- `rag-evaluation` (B5.10 — RAGAS)

- **Spec**: Given/When/Then (RFC 2119) — `/query` con pregunta → respuesta fundamentada + `sources[]` + `confidence`; aislamiento RLS org A/B en el retrieval por el path real; retriever híbrido invoca ambas búsquedas; RRF determinístico; grounding (sin contexto → lo declara); `/validate` con `test_case:dict`; `ClaudeAdapter` (tool_use, errores).
- **Design**: ADRs de cada decisión; el `RAGState` y el `build_graph`; el SQL cosine + RLS; el RRF; el prompt de grounding; la composición en el router; estrategia Strict TDD (Claude mock/fake, testcontainers pgvector).
- Luego `/sdd-tasks` para el checklist B5.1–B5.10.
