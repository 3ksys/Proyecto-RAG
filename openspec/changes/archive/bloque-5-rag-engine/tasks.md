# Tasks — Bloque 5: RAG Engine

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-5-rag-engine` |
| Documento | Task Checklist |
| Estado | Ready for implementation |
| Fases | 8 (Fase 0 andamiaje + F1–F7); ~30 tareas |
| Fecha | 2026-06-07 |
| Branch | `5_rag_engine` |
| Modo SDD | hybrid (openspec + engram) |
| Depende de | **B2** (RLS/`set_tenant_guc`), **B3** (endpoints `/query`,`/validate` + RBAC), **B4** (pgvector HNSW cosine, OpenSearch BM25, `EmbeddingPort`/Ollama) |
| Habilita | **B6** (frontend chat), **B7** (spans LLM/retrieval) |
| "Done" significa | `uv run pytest apps/backend/tests/` verde con cobertura ≥ 90% en módulos de B5 (`adapters/llm`, `persistence/postgres/retrieval_adapter`, `ports/retrieval_port`, `rag/**`, `use_cases/query_knowledge`, `use_cases/validate_test_case`); `uv run lint-imports` código 0 (**`anthropic` SOLO en `infrastructure/adapters/llm/`; `rag/` NO importa `infrastructure`**; capas api>application>rag>ports>domain intactas — orden corregido en F5: el use case consume build_graph como herramienta); `POST /query` devuelve `{answer, sources[], confidence, status:"ok"}` con retrieval híbrido + RRF + grounding, bajo RLS por el path HTTP real (org A no ve org B); `POST /validate/test-case` valida con `test_case:dict`; RRF determinístico; grounding declara falta de contexto; eval RAGAS offline corre; ADR-026/027/028/029/030 escritos; CHANGELOG `[Unreleased]` actualizado |

---

> **GOTCHA PATH (Windows):** `uv` instalado vía WinGet — referenciar el ejecutable o `command -v uv`.
>
> **GOTCHA testcontainers Windows:** `TESTCONTAINERS_RYUK_DISABLED=true` + cleanup manual. Postgres: 2da ocurrencia de "ready". OpenSearch: poll `/_cluster/health`. Reutilizar fixtures de B4 (`pg_container` con imagen `pgvector/pgvector:pg16`, `opensearch_container`, `ollama_embed_response`). NO reinventarlos.
>
> **GOTCHA cobertura:** `-o addopts=""` con `--cov-fail-under`. Lección B2/B3/B4.
>
> **STRICT TDD ACTIVO.** Test ANTES del código (RED → GREEN → REFACTOR). La **Fase 0 (andamiaje)** NO es ciclo TDD. `sdd-apply` NO cae a Standard Mode.
>
> **FRONTERA HEXAGONAL (import-linter, BLOQUEANTE).** Capas `api > application > rag > ports > domain` (orden corregido en F5: `application` por encima de `rag` porque el use case consume `build_graph` como herramienta; `rag` no importa `application`). `mobeats_kb.infrastructure` NO está en la cadena: **`rag/` NO puede importar `infrastructure`** → los nodos del grafo dependen SOLO de **ports inyectados**; la composición de adapters ocurre en `api/routers/query.py`. **`anthropic` SOLO en `infrastructure/adapters/llm/`**. `langgraph` puede vivir en `rag/` (es su framework, NO va a forbidden_modules). `uv run lint-imports` código 0 tras cada fase de código.
>
> **RLS (BLOQUEANTE para el retrieval).** La query cosine de pgvector requiere `set_tenant_guc(app.current_org_id)` ANTES (lo setea el router, patrón `sources.py`/worker). Sin GUC → 0 filas (fail-closed). Test de aislamiento org A/B sobre el path real.
>
> **SLA P95 2000ms (PRD §6.3).** `confidence` se deriva de los scores RRF (AD-005), NO de faithfulness en runtime. En tests, Claude se mockea/fakea (sin red ni costo); RAGAS es offline.
>
> **Decisiones cerradas:** AD-004 RRF k=60 · AD-005 confidence de RRF + campo en QueryResponse · RetrievalPort nuevo · grafo en rag/ con ports · scope /query+/validate (Doc Gen diferido) · citas source_url+chunk_index · fix ValidateTestCase (dict + EmbeddingPort/RetrievalPort) · Claude Sonnet default · `generate_tool` en el LLMPort ABC.

---

## Fase 0 — Andamiaje (pin deps + fixture Claude fake) [NO es ciclo TDD]

> B5 necesita pinear `langgraph`/`anthropic` y un fake de LLM para los tests del grafo/endpoint antes del primer RED. Traza a: design §9, proposal §B5.1.

- [x] **0.1** Pinear en `apps/backend/pyproject.toml`: `langgraph` y `anthropic` a rangos estables (ej. `anthropic>=0.40,<1.0`, `langgraph>=0.2,<0.4` — confirmar últimas al implementar). Confirmar que `anthropic` sigue en `forbidden_modules` (domain/application/ports) y que **`langgraph` NO** se agrega a forbidden (vive en `rag/`). `uv sync`.
  _impl: design §1 (D-llm pin), §9 (langgraph en rag, no forbidden)_
  _verif: `uv run python -c "import langgraph, anthropic; print('OK')"` código 0; `uv run lint-imports` 3/3 KEPT_

- [x] **0.2** **[ANDAMIAJE — fixture Claude fake]** Agregar a `apps/backend/tests/conftest.py` un fake de `LLMPort` (`fake_llm` — clase que implementa `generate`/`stream`/`generate_tool` con respuestas configurables: texto fijo para `generate`, dict fijo para `generate_tool`) reutilizable por los tests de nodos/grafo/endpoint sin tocar la red ni el SDK. Para los unit tests del `ClaudeAdapter` se mockea el SDK `anthropic` directamente (no este fake).
  _impl: design §9 (Claude mock/fake en tests)_
  _verif: `uv run pytest apps/backend/tests/ --collect-only -q 2>&1 | tail -3` colecta sin error (conftest carga); un test smoke que instancia `fake_llm` y llama `generate` pasa_
  _(depende de 0.1)_

---

## Fase 1 (F1) — LLMPort + ClaudeAdapter + settings (B5.1) — `llm-generation`

> El `LLMPort` (ABC de B0: `generate`/`stream`) se **extiende con `generate_tool`** (structured output, lo usan los nodos vía el puerto). `ClaudeAdapter` en infra. Traza a: spec `llm-generation`, design §2.

- [x] **1.1** **[TEST RED]** `apps/backend/tests/unit/test_claude_adapter.py` con mock del SDK `anthropic` (AsyncMock de `AsyncAnthropic.messages.create`): adapter implementa `LLMPort`; `generate` concatena bloques `text` (ignora `tool_use`); `generate` respeta `max_tokens`/`temperature` y pasa `system` con `cache_control: ephemeral`; `generate_tool` retorna el `input` dict del bloque `tool_use`; sin `tool_use` → `LLMResponseError`; `RateLimitError`/`APITimeoutError` → `LLMUnavailableError`; `APIError` → `LLMResponseError`. + `test_settings_llm` (anthropic_api_key SecretStr, defaults llm_model `claude-sonnet-4-6`/llm_max_tokens). FALLAN (RED).
  _impl: spec `llm-generation` (todos los Requirements); design §2_
  _verif: `uv run pytest apps/backend/tests/unit/test_claude_adapter.py -v` FALLA (RED — adapter/settings no existen)_
  _(depende de Fase 0)_

- [x] **1.2** **[GREEN]** Extender `ports/llm_port.py`: agregar `generate_tool(system, messages, tools, tool_choice) -> dict` al ABC `LLMPort` (junto a `generate`/`stream`). Crear `infrastructure/adapters/llm/__init__.py`, `claude_adapter.py` (`ClaudeAdapter(LLMPort)` con `AsyncAnthropic`, `generate`/`generate_tool`, prompt caching ephemeral, mapeo de errores), `exceptions.py` (`LLMError` → `LLMUnavailableError`/`LLMResponseError`). Agregar a `api/settings.py`: `anthropic_api_key` (SecretStr), `llm_model` (default `claude-sonnet-4-6`), `llm_max_tokens` (default 2048).
  _impl: design §2 (esquemático, tool_use, errores, settings); D-llm_
  _verif: `uv run pytest apps/backend/tests/unit/test_claude_adapter.py -v` código 0 (GREEN); `uv run lint-imports` 3/3 KEPT (`anthropic` SOLO en `infrastructure/adapters/llm/`)_
  _(depende de 1.1)_

---

## Fase 2 (F2) — RetrievalPort + PgVectorRetrievalAdapter (B5.3 semántico) — `semantic-retrieval`

> Query cosine en pgvector bajo RLS. `ChunkRepositoryPort` queda puro de escritura. Traza a: spec `semantic-retrieval`, design §3. **Paralela a F1.**

- [x] **2.1** **[TEST RED — integración]** `apps/backend/tests/integration/test_pgvector_retrieval.py` (testcontainers Postgres `pgvector/pgvector:pg16`, alembic head, seed chunks con embedding bajo 2 orgs): `semantic_search` retorna `RetrievedChunk` ordenados por cosine similarity desc (`score=1-distance` ∈ [0,1]); RLS aísla org-A de org-B (GUC seteado); filtra `project_id` explícito; excluye `embedding IS NULL`; excluye `deleted_at IS NOT NULL`; sin GUC → 0 filas (fail-closed). FALLAN (RED).
  _impl: spec `semantic-retrieval` (todos los Requirements); design §3 (SQL cosine + RLS)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_pgvector_retrieval.py -v -o addopts=""` FALLA (RED)_
  _(depende de Fase 0)_

- [x] **2.2** **[GREEN]** Crear `ports/retrieval_port.py` (`RetrievalPort` ABC + `RetrievedChunk` frozen dataclass: chunk_id/text/source_url/chunk_index/score) y `infrastructure/persistence/postgres/retrieval_adapter.py` (`PgVectorRetrievalAdapter(conn)` con el SQL cosine `ORDER BY embedding <=> CAST(:qvec AS vector) LIMIT :k WHERE deleted_at IS NULL AND project_id=:pid AND embedding IS NOT NULL`, qvec como literal pgvector).
  _impl: design §3 (RetrievalPort, RetrievedChunk, SQL, RLS por GUC del caller)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_pgvector_retrieval.py -v -o addopts=""` código 0 (GREEN); `uv run lint-imports` 3/3 KEPT_
  _(depende de 2.1)_

---

## Fase 3 (F3) — retriever + reranker (B5.3 híbrido + B5.4 RRF / AD-004) — `hybrid-search-fusion`

> Búsqueda paralela + RRF puro. Traza a: spec `hybrid-search-fusion`, design §4. **Depende de F2.**

- [x] **3.1** **[TEST RED]** `apps/backend/tests/unit/test_rrf.py` (RRF puro determinístico: dos rankings conocidos → orden + scores esperados con k=60 base 1; chunk en ambas listas suma ambos términos; top_n) + `apps/backend/tests/unit/test_retriever_node.py` (con ports mock: embeddea la query y llama `semantic_search` + `lexical_search(filters=org_id,project_id)` EN PARALELO; ambas siempre; multi-tenant en ambas). + ajuste: `lexical_search` expone `id` en cada hit. FALLAN (RED).
  _impl: spec `hybrid-search-fusion` (Requirements RRF + retriever + lexical id); design §4_
  _verif: `uv run pytest apps/backend/tests/unit/test_rrf.py apps/backend/tests/unit/test_retriever_node.py -v` FALLA (RED)_
  _(depende de 2.2)_

- [x] **3.2** **[GREEN]** Crear `rag/nodes/reranker.py` (`rerank(semantic_ids, lexical_ids, k=60, top_n)` puro + el nodo `make_reranker()` que fusiona por chunk_id, arma `reranked_chunks`, computa `confidence=min(1.0, top1_rrf/(2/(k+1)))`) y `rag/nodes/retriever.py` (`make_retriever(embedding, retrieval, search)` → embed + `asyncio.gather`). Ajustar `OpenSearchSearchAdapter.lexical_search` para incluir `id` (doc_id) en cada hit (aditivo, no rompe B4).
  _impl: design §4 (RRF k=60, confidence AD-005, retriever paralelo, lexical id)_
  _verif: `uv run pytest apps/backend/tests/unit/test_rrf.py apps/backend/tests/unit/test_retriever_node.py -v` código 0 (GREEN); `uv run lint-imports` 3/3 KEPT (rag NO importa infra); los tests de B4 de OpenSearch siguen verdes (lexical_search aditivo)_
  _(depende de 3.1)_

---

## Fase 4 (F4) — query_analyzer + generator + confidence (B5.2 + B5.5 + B5.7) — `rag-graph` (nodos)

> Nodos que usan el LLM. Traza a: spec `rag-graph` (query_analyzer/generator), design §5. **Depende de F1 + F3.**

- [x] **4.1** **[TEST RED]** `apps/backend/tests/unit/test_query_analyzer_node.py` (con `fake_llm`/mock: clasifica intent query|validate vía `generate_tool`, extrae filtros) + `test_generator_node.py` (genera answer desde `reranked_chunks` con grounding estricto: cita `source_url`; si NO hay chunks → declara explícitamente falta de contexto y NO inventa; arma `sources=[{source_url,chunk_index}]`). FALLAN (RED).
  _impl: spec `rag-graph` (query_analyzer, generator grounding); design §5_
  _verif: `uv run pytest apps/backend/tests/unit/test_query_analyzer_node.py apps/backend/tests/unit/test_generator_node.py -v` FALLA (RED)_
  _(depende de 1.2, 3.2)_

- [x] **4.2** **[GREEN]** Crear `rag/nodes/query_analyzer.py` (`make_query_analyzer(llm)` → `generate_tool` con tool `analyze_query(intent, filters)`) y `rag/nodes/generator.py` (`make_generator(llm)` → system de grounding estricto PRD §5.3 + chunks numerados → `generate`; sources de D-citas). Definir `rag/state.py` (`RAGState` TypedDict).
  _impl: design §5 (grounding), §6 (RAGState)_
  _verif: `uv run pytest apps/backend/tests/unit/test_query_analyzer_node.py apps/backend/tests/unit/test_generator_node.py -v` código 0 (GREEN); `uv run lint-imports` 3/3 KEPT_
  _(depende de 4.1)_

---

## Fase 5 (F5) — grafo LangGraph + validator + use cases (B5.6 + ensamblado) — `rag-graph` + use cases

> Ensambla el grafo + el validator + los use cases (con el fix de ValidateTestCase). Traza a: spec `rag-graph` (build_graph/validator), `query-answering`/`test-case-validation` (use cases), design §5/§6/§7. **Depende de F4.**

- [x] **5.1** **[TEST RED]** `apps/backend/tests/unit/test_rag_graph.py` (`build_graph(ports)` compila; `ainvoke(state)` con ports mock recorre query_analyzer→retriever→reranker→generator (intent=query) y →validator (intent=validate); route functions puras) + `test_validator_node.py` (valida test_case:dict vía `generate_tool` → is_valid/issues). FALLAN (RED).
  _impl: spec `rag-graph` (build_graph, validator, routing); design §5/§6_
  _verif: `uv run pytest apps/backend/tests/unit/test_rag_graph.py apps/backend/tests/unit/test_validator_node.py -v` FALLA (RED)_
  _(depende de 4.2)_

- [x] **5.2** **[GREEN]** Crear `rag/graph.py` (`build_graph(*, llm, embedding, search, retrieval)` → `StateGraph(RAGState)` con los 5 nodos + conditional edges por intent; `route_after_rerank`) y `rag/nodes/validator.py` (`make_validator(...)`). Implementar `application/use_cases/query_knowledge.py` (`execute` real, inyectar `RetrievalPort`) y `validate_test_case.py` (**fix**: `execute(test_case: dict)`, constructor con `EmbeddingPort`+`RetrievalPort`).
  _impl: design §5/§6/§7; D-validate (fix)_
  _verif: `uv run pytest apps/backend/tests/unit/test_rag_graph.py apps/backend/tests/unit/test_validator_node.py -v` código 0 (GREEN); `uv run lint-imports` 3/3 KEPT (rag NO importa infra)_
  _(depende de 5.1)_

---

## Fase 6 (F6) — cableado de endpoints + composition root (B5.8) — `query-answering` + `test-case-validation`

> Reemplaza los stubs `not_implemented_until_b5` por el grafo real. Traza a: spec `query-answering`/`test-case-validation`, design §7. **Depende de F5. RIESGOS R2 (RLS), R3 (SLA).**

- [x] **6.1** **[TEST RED — integración E2E]** `apps/backend/tests/integration/test_query_e2e.py` (testcontainers Postgres+OpenSearch + Ollama fake embed + Claude fake/mock, JWT RS256 real): `POST /query` con pregunta → 200 `{answer, sources:[{source_url,chunk_index}], confidence:float, status:"ok"}`; RLS — org-A no ve chunks de org-B por el path HTTP real; `set_tenant_guc` seteado antes del retrieval; sin contexto → answer declara falta + confidence 0.0; auth viewer/analyst READ → 200, sin token → 401 RFC7807. + `test_validate_e2e.py` (`/validate/test-case` con test_case:dict → 200 is_valid/issues; WRITE → 200, viewer → 403). FALLAN (RED).
  _impl: spec `query-answering`/`test-case-validation` (todos los Requirements); design §7 (composition root + set_tenant_guc)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_query_e2e.py apps/backend/tests/integration/test_validate_e2e.py -v -o addopts=""` FALLA (RED — stubs aún)_
  _(depende de 5.2)_

- [x] **6.2** **[GREEN]** Reescribir `api/routers/query.py` y `validate.py`: composition root con `Depends(get_llm_adapter, get_embedding_adapter, get_search_adapter, get_sessionmaker)` + `async with session.begin()` + `set_tenant_guc(conn, claims)` + `PgVectorRetrievalAdapter(conn)` + use case real. Agregar las dependencies singleton (`get_llm_adapter` etc., `lru_cache`). Agregar `confidence: float | None` a `QueryResponse` (api/schemas/query.py) y `suggestions: list[str] | None` a `ValidateResponse`.
  _impl: design §7 (router esquemático, RLS, dependencies, confidence aditivo)_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/integration/test_query_e2e.py apps/backend/tests/integration/test_validate_e2e.py -v -o addopts=""` código 0 (GREEN); `uv run lint-imports` 3/3 KEPT; los tests de contrato de B3 (test_api_endpoints/test_b3_e2e) se actualizan al nuevo contrato `status:"ok"`+confidence (cambio consciente)_
  _(depende de 6.1)_

---

## Fase 7 (F7) — evaluación RAGAS offline (B5.10) — `rag-evaluation`

> Calidad mínima offline (NO en el gate de pytest). Traza a: spec `rag-evaluation`, design §11.

- [x] **7.1** Agregar `ragas` al grupo dev de `pyproject.toml` (`uv sync`). Crear `eval/dataset/ragas_dataset.json` (dataset chico: query → ground-truth + chunks esperados) y `eval/ragas_eval.py` que corre el pipeline (con `--llm-mock` para no depender de red) y computa `faithfulness`/`answer_relevancy`/`context_precision`/`context_recall`. Ubicar los tests en `tests/eval/` (fuera del gate principal de pytest).
  _impl: spec `rag-evaluation`; design §11_
  _verif: `uv run python eval/ragas_eval.py --llm-mock` corre y reporta las 4 métricas; `uv run pytest tests/eval/ -o addopts=""` (si hay tests) corre aislado; el gate principal `uv run pytest apps/backend/tests/` NO recolecta `tests/eval/`_
  _(depende de 6.2)_

- [x] **7.2** **[GATE DE DONE]** Cobertura ≥ 90% sobre los módulos B5 + lint + regresión global + docs. Escribir ADR-026 (LLMPort/Claude), ADR-027 (RetrievalPort/pgvector cosine), ADR-028 (RRF/AD-004), ADR-029 (confidence/AD-005), ADR-030 (grafo LangGraph) en `docs/adr/`. Actualizar `CHANGELOG.md` `[Unreleased]` con B5.
  _impl: design §1 (ADRs), §9 (gate); proposal §Plan de rollback_
  _verif: `TESTCONTAINERS_RYUK_DISABLED=true uv run pytest apps/backend/tests/ -o addopts="" --cov=mobeats_kb.infrastructure.adapters.llm --cov=mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter --cov=mobeats_kb.ports.retrieval_port --cov=mobeats_kb.rag --cov=mobeats_kb.application.use_cases.query_knowledge --cov=mobeats_kb.application.use_cases.validate_test_case --cov-fail-under=90` código 0; `uv run lint-imports` código 0; los 5 ADRs existen; CHANGELOG actualizado_
  _(depende de 7.1)_

---

## Resumen de dependencias

```
Fase 0 ─┬─> F1 (LLMPort+Claude) ─────────┐
        └─> F2 (RetrievalPort) ─> F3 (retriever+reranker) ─┐
                                                            ├─> F4 (analyzer+generator) ─> F5 (grafo+validator+use cases) ─> F6 (endpoints) ─> F7 (RAGAS+gate)
F1 ────────────────────────────────────────────────────────┘
```

F1 y F2 son **paralelizables** tras la Fase 0. F3 depende de F2. F4 depende de F1+F3. F5→F6→F7 secuenciales. Cada fase cierra con `lint-imports` 0 (rag sin infra, anthropic confinado) y la regresión B3/B4 verde.

## Próximo paso
`/sdd-apply` por fases (Strict TDD RED→GREEN, ultracode con verify + adversarial como B3/B4), empezando por Fase 0. `/sdd-verify` contra cada spec antes de cerrar.
