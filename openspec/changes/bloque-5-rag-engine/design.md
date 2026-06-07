# Design — Bloque 5: RAG Engine

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-5-rag-engine` |
| Estado | Draft (design) |
| Fecha | 2026-06-07 |
| Modo SDD | hybrid (openspec + engram) |
| Depende de | B2 (RLS/`set_tenant_guc`), B3 (endpoints `/query`,`/validate`), B4 (pgvector HNSW cosine, OpenSearch BM25, `EmbeddingPort`/Ollama) |
| Decisiones | AD-004, AD-005, D-retrieval, D-grafo, D-scope, D-citas, D-validate, D-llm, D-tipado (todas cerradas en exploración + equipo) |
| ADRs derivados | ADR-026 (LLMPort/Claude), ADR-027 (RetrievalPort/pgvector cosine), ADR-028 (RRF/AD-004), ADR-029 (confidence/AD-005), ADR-030 (grafo LangGraph) — se escriben en el apply |

> **Autoritativo.** Las 7 specs se escriben tomando este design como fuente. Donde una spec infiera un nombre/valor, gana este design.

---

## 0. Frontera arquitectónica (la restricción que ordena todo)

`import-linter` (verificado): capas `mobeats_kb.api > mobeats_kb.application > mobeats_kb.rag > mobeats_kb.ports > mobeats_kb.domain`. **`mobeats_kb.infrastructure` NO está en la cadena**; `rag` no puede importar `infrastructure`. `anthropic`/SDKs están en `forbidden_modules` (domain/application/ports/**rag**).

> **Corrección B5 F5 (orden de capas):** una versión previa de este §0 listaba `api > rag > application`, pero el diagrama de abajo (UC `QueryKnowledgeUseCase` → `rag.build_graph`) implica lo contrario: el **use case (application) consume el grafo (rag) como herramienta**, por lo tanto `application` va POR ENCIMA de `rag`. `rag` depende solo de puertos y **NO importa `application`** (verificado: un `import` de `application` en `rag/` rompe el contrato de capas). El orden correcto y vigente es `api > application > rag > ports > domain`.

Consecuencia (D-grafo): los **nodos del grafo y `build_graph` viven en `rag/` y dependen SOLO de puertos** (`LLMPort`, `EmbeddingPort`, `SearchPort`, `RetrievalPort`). Los **adaptadores concretos** (`ClaudeAdapter`, `OllamaEmbeddingAdapter`, `OpenSearchSearchAdapter`, `PgVectorRetrievalAdapter`) se instancian en el **composition root** = `api/routers/query.py` (que SÍ puede importar `infrastructure`, patrón verificado en `sources.py`), que además abre la sesión y llama `set_tenant_guc` (RLS) antes de invocar el grafo.

```mermaid
flowchart LR
  R[api/routers/query.py\n(composition root + set_tenant_guc)] -->|inyecta ports| UC[QueryKnowledgeUseCase]
  UC --> G[rag.build_graph(ports)]
  G --> N[nodos: query_analyzer→retriever→reranker→generator (→validator)]
  N -.->|solo ports| P[(LLMPort / EmbeddingPort / SearchPort / RetrievalPort)]
  R -.->|construye adapters| A[ClaudeAdapter / Ollama / OpenSearch / PgVectorRetrieval]
  A -.implementan.-> P
```

---

## 1. Decisiones (ADRs en miniatura)

### AD-004 — Reranking: RRF puro (k=60)
- **Decisión:** Reciprocal Rank Fusion sobre los **rankings ordinales** de las dos listas (semántica + BM25): `score(doc) = Σ_listas 1/(k + rank_doc)`, k=60, rank base 0 o 1 (fijar 1). Ordena desc, toma top_n. NO normaliza scores heterogéneos.
- **Consecuencias:** robusto, sin deps, sin tocar el adapter de OpenSearch (que descarta `_score`). El reranker queda detrás de una función estable (`rerank(semantic, lexical, k, top_n)`) → swap futuro a cross-encoder si RAGAS `context_precision < 0.75`.
- **Alternativas:** cross-encoder (requiere modelo en infra + conservar `_score`) — diferido.

### AD-005 — Confidence: heurística de retrieval
- **Decisión:** `confidence ∈ [0,1]` derivado de los **scores RRF** del top reranked (sin segunda llamada LLM). Fórmula fijada: `confidence = min(1.0, top1_rrf / NORM)` con `NORM = 2/(k+1)` (el RRF máximo posible si un doc es rank-1 en ambas listas), acotado a [0,1]. Si no hay hits → `confidence = 0.0` y `answer` declara falta de contexto.
- **Consecuencias:** barato, respeta P95 2000ms. **Faithfulness → RAGAS offline** (B5.10), NO en el hot path. Se agrega `confidence: float | None` a `QueryResponse` (aditivo).
- **Alternativas:** faithfulness en runtime (2ª llamada LLM) — rompe el SLA.

### D-retrieval — `RetrievalPort` + `PgVectorRetrievalAdapter`
- **Decisión:** puerto nuevo (no extender `ChunkRepositoryPort` ni `SearchPort`). `ChunkRepositoryPort` queda puro de escritura; `SearchPort` no hace cosine pgvector (ISP).

### D-grafo — LangGraph en `rag/`, ports inyectados (ver §0).

### D-scope — `/query` + `/validate`; Doc Gen Worker diferido (change separado).

### D-citas — `source_url` + `chunk_index` del chunk recuperado (sin JOIN a `sources`).

### D-validate — `ValidateTestCaseUseCase.execute(test_case: dict)` + `EmbeddingPort`/`RetrievalPort` en el constructor.

### D-llm — `ClaudeAdapter` en `infrastructure/adapters/llm/`; default `claude-sonnet-4-6` (configurable, swappable a Bedrock); pin `langgraph`/`anthropic`.

### D-tipado — `RAGState` = `TypedDict` (patrón LangGraph); el use case mapea a `list[dict]` del schema. Sin VO de dominio nuevo obligatorio.

---

## 2. `ClaudeAdapter` (B5.1) — `llm-generation`

`infrastructure/adapters/llm/claude_adapter.py`, implementa `LLMPort` (ABC: `generate(system, messages, max_tokens=2048, temperature=0.0) → str`, `stream(...) → AsyncIterator[str]`).

```python
# esquemático
class ClaudeAdapter(LLMPort):
    def __init__(self, *, api_key: str, model: str = "claude-sonnet-4-6", max_tokens: int = 2048): ...
    async def generate(self, system, messages, max_tokens=None, temperature=0.0) -> str:
        resp = await self._client.messages.create(
            model=self._model, system=system, messages=messages,
            max_tokens=max_tokens or self._max_tokens, temperature=temperature)
        return "".join(b.text for b in resp.content if b.type == "text")
    async def generate_tool(self, system, messages, tools, tool_choice) -> dict:  # structured output
        # returns the tool_use input dict (for query_analyzer / validator)
```
- **`generate_tool` se AGREGA al `LLMPort` ABC** (el puerto de B0 tenía `generate`/`stream`; B5 lo extiende con `generate_tool(system, messages, tools, tool_choice) → dict`). **Razón:** los nodos `query_analyzer`/`validator` viven en `rag/` y dependen del PUERTO, no del adapter — el método DEBE estar en el ABC para que lo invoquen type-safe. Solo `ClaudeAdapter` lo implementa (no hay otra impl de `LLMPort`, así que agregar el método abstracto es seguro). Devuelve el `input` dict del bloque `tool_use` (structured output para `query_analyzer`/`validator`); si la respuesta no trae `tool_use` → `LLMResponseError`.
- **Prompt caching**: el `system` (instrucciones de grounding) + el contexto largo con `cache_control: {type: "ephemeral"}` para bajar latencia/costo en requests repetidos.
- **Errores**: `anthropic.APIError`/`RateLimitError`/`APITimeoutError` → jerarquía `LLMError` → `LLMUnavailableError`/`LLMResponseError` (análoga a las de embedding/storage). Propagan → el router responde error (no fail-open).
- **Swap Bedrock**: por config (`AnthropicBedrock` client si `llm_provider=bedrock`); fuera de scope implementarlo, pero el adapter no hardcodea el client.
- `anthropic` **solo** aquí (barrier import-linter).
- Settings: `anthropic_api_key` (Secret), `llm_model` (default `claude-sonnet-4-6`), `llm_max_tokens` (default 2048).

---

## 3. `RetrievalPort` + `PgVectorRetrievalAdapter` (B5.3 semántico) — `semantic-retrieval`

`ports/retrieval_port.py` (puro):
```python
@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str; text: str; source_url: str; chunk_index: int; score: float  # cosine similarity [0,1]

class RetrievalPort(abc.ABC):
    @abc.abstractmethod
    async def semantic_search(self, query_vector: Sequence[float], project_id: str, top_k: int = 10) -> list[RetrievedChunk]: ...
```

`infrastructure/persistence/postgres/retrieval_adapter.py`: `PgVectorRetrievalAdapter(conn)` (recibe la `AsyncConnection`, como `SQLAChunkRepository`; el caller —router— abre la txn y setea el GUC). SQL:
```sql
SELECT id, text, source_url, chunk_index,
       1 - (embedding <=> CAST(:qvec AS vector)) AS score
FROM chunks
WHERE deleted_at IS NULL AND project_id = :pid AND embedding IS NOT NULL
ORDER BY embedding <=> CAST(:qvec AS vector)
LIMIT :k
```
- `embedding <=> qvec` = cosine **distance**; `score = 1 - distance` = similarity ∈ [0,1].
- **RLS**: `org_id` lo filtra la policy `tenant_isolation_chunks` vía el GUC `app.current_org_id` (seteado por el router). `project_id` se filtra **explícito** (RLS solo aísla por org). `embedding IS NOT NULL` excluye chunks pre-B4. `deleted_at IS NULL` excluye soft-deleted (usa el índice HNSW parcial).
- `:qvec` formateado como literal pgvector `'[v1,...]'` (mismo patrón que `persist_chunks`).

---

## 4. Nodo `retriever` (híbrido) + nodo `reranker` (RRF) — `hybrid-search-fusion` (B5.3 + B5.4)

`rag/nodes/retriever.py`:
```
retriever(state):
  qvec = await embedding_port.embed(state["question"])          # 1 llamada Ollama
  semantic, lexical = await asyncio.gather(
      retrieval_port.semantic_search(qvec, state["project_id"], state["top_k"]),
      search_port.lexical_search("mobeats-kb-chunks", state["question"],
                                 size=state["top_k"],
                                 filters={"org_id": state["org_id"], "project_id": state["project_id"]}),
  )
  return {"semantic_hits": semantic, "lexical_hits": lexical}
```
- **Ambas búsquedas SIEMPRE juntas** y con filtro multi-tenant en ambas (RLS pgvector + keyword OpenSearch). El `org_id` viaja en el state (del claim).
- `lexical_search` retorna `list[dict]` (los `_source`); el reranker necesita identificar el chunk → el `_id` (doc_id = chunk.id). **Nota:** el adapter de B4 retorna solo `_source` (sin `_id`/`_score`); para RRF necesitamos el **orden** y el **chunk_id**. → el adapter de OpenSearch debe exponer el `_id` en cada hit (pequeño ajuste a `lexical_search`: incluir `id` en el dict retornado, o el `source_id`+`chunk_index` que ya están en `_source` para identificar). **Decisión:** identificar el chunk por su `chunk_id` (el `_id` del doc = `chunk.id`); ajustar `lexical_search` para incluir `id` en cada resultado (cambio mínimo, no rompe B4 — es aditivo al dict).

`rag/nodes/reranker.py` — RRF puro:
```
rerank(semantic_ids: list[str], lexical_ids: list[str], k=60, top_n) -> list[(chunk_id, rrf_score)]:
  score = defaultdict(float)
  for rank, cid in enumerate(semantic_ids, start=1): score[cid] += 1/(k+rank)
  for rank, cid in enumerate(lexical_ids, start=1):  score[cid] += 1/(k+rank)
  return sorted(score.items(), key=lambda x: -x[1])[:top_n]
```
El nodo `reranker(state)` fusiona por `chunk_id`, recupera los `RetrievedChunk`/text correspondientes (de `semantic_hits` mapeados por id; para ids solo-lexical, el text viene del `_source`), y deja `reranked_chunks` (con score RRF) + computa `confidence` (AD-005). Función `rerank` **pura** (determinística → unit test sin mocks).

---

## 5. Nodos `query_analyzer` + `generator` + `validator` — `rag-graph` (B5.2/5.5/5.6)

`rag/nodes/query_analyzer.py`: usa `llm.generate_tool` con un tool `analyze_query(intent: "query"|"validate", filters: {...})`. Clasifica la intención y extrae filtros (ej. source_type). Setea `state["intent"]`, `state["filters"]`. Ruteo condicional (ver §6).

`rag/nodes/generator.py` — **grounding estricto (PRD §5.3)**:
- System prompt: *"Respondé SOLO con información de los fragmentos provistos. Citá la fuente (source_url) de cada afirmación. Si los fragmentos no contienen la respuesta, decí explícitamente que no hay información suficiente en la base de conocimiento. NUNCA inventes."*
- User: la `question` + los `reranked_chunks` (text + source_url) numerados.
- `answer = await llm.generate(system, messages)`. `sources = [{source_url, chunk_index} for c in reranked_chunks]` (D-citas). `confidence` ya computado por el reranker (AD-005).

`rag/nodes/validator.py`: el test_case (dict) → embeber + retrieve specs relevantes (reusa retriever) → `llm.generate_tool` con tool `validate(is_valid: bool, issues: list[str])` → `state["is_valid"]`, `state["issues"]`.

---

## 6. El grafo + `RAGState` + `build_graph` (B5.5)

`rag/state.py`:
```python
class RAGState(TypedDict, total=False):
    question: str; project_id: str; org_id: str; top_k: int
    intent: str; filters: dict
    semantic_hits: list; lexical_hits: list; reranked_chunks: list
    answer: str | None; sources: list[dict]; confidence: float | None
    test_case: dict        # poblado por el router cuando intent=validate; lo lee el nodo validator
    is_valid: bool | None; issues: list[str]; suggestions: list[str] | None
```

`rag/graph.py` — `build_graph(*, llm, embedding, search, retrieval) -> CompiledGraph`:
```
g = StateGraph(RAGState)
g.add_node("query_analyzer", make_query_analyzer(llm))
g.add_node("retriever", make_retriever(embedding, retrieval, search))
g.add_node("reranker", make_reranker())
g.add_node("generator", make_generator(llm))
g.add_node("validator", make_validator(llm, embedding, retrieval, search))
g.set_entry_point("query_analyzer")
g.add_conditional_edges("query_analyzer", route_by_intent, {"query": "retriever", "validate": "retriever"})
g.add_edge("retriever", "reranker")
g.add_conditional_edges("reranker", route_after_rerank, {"query": "generator", "validate": "validator"})
g.add_edge("generator", END); g.add_edge("validator", END)
return g.compile()
```
- `make_<node>(ports...)` = factory que captura los ports y retorna `async def node(state) -> dict` (actualización parcial). Así los nodos dependen solo de ports inyectados (§0). Tanto `query` como `validate` pasan por `retriever`+`reranker` (ambos necesitan contexto); el ruteo final separa `generator` (query) de `validator` (validate).

---

## 7. Use cases + composición en el router (B5.8) — `query-answering` / `test-case-validation`

`QueryKnowledgeUseCase` (inyectar `RetrievalPort` — hoy NO lo recibe): `execute(question, project_id, org_id, top_k) → {answer, sources, confidence}` construye el state, `graph.ainvoke(state)`, mapea el resultado.

`ValidateTestCaseUseCase` (**fix**): `execute(test_case: dict, project_id, org_id)` (alinea con `ValidateRequest.test_case: dict`); constructor gana `EmbeddingPort` + `RetrievalPort`.

`api/routers/query.py` (composition root, patrón `sources.py`):
```
async def query(body: QueryRequest, claims = Depends(require(Action.READ)),
                sm = Depends(get_sessionmaker), llm = Depends(get_llm_adapter),
                embedding = Depends(get_embedding_adapter), search = Depends(get_search_adapter)):
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)          # RLS — sin esto, 0 filas (R2)
            retrieval = PgVectorRetrievalAdapter(conn)
            uc = QueryKnowledgeUseCase(embedding, search, llm, retrieval)
            result = await uc.execute(question=body.question, project_id=body.project_id,
                                      org_id=claims.org_id, top_k=body.top_k)
    return QueryResponse(answer=result["answer"], sources=result["sources"],
                         confidence=result["confidence"], status="ok")
```
- **`set_tenant_guc` ANTES de la query cosine** (R2). `org_id` del claim, `project_id` del body.
- `QueryResponse` gana `confidence: float | None` (aditivo). `ValidateResponse`: decidir exponer `suggestions`/`confidence` (el use case los documenta) — recomendación: agregarlos (aditivo).
- Dependencies nuevas (`get_llm_adapter`, `get_search_adapter`, `get_embedding_adapter`) como singletons `lru_cache` (patrón de `get_auth_port`).

---

## 8. Impacto multi-tenancy / RLS

- **pgvector** (`semantic_search`): RLS `tenant_isolation_chunks` por `org_id` vía GUC (router lo setea) + filtro `project_id` explícito. Test obligatorio: org A no ve chunks de org B por el path real de `/query`.
- **OpenSearch** (`lexical_search`): filtro keyword `org_id` + `project_id` en el `bool.filter` (B4 ya soporta `filters`). El `org_id` viaja en el state.
- Ambas búsquedas filtran por tenant → no hay fuga en ningún lado del retrieval híbrido.

---

## 9. Strict TDD, gate y `forbidden_modules`

- **Unit**: `ClaudeAdapter` (mock del SDK: messages.create, tool_use, mapeo de errores); `rerank()` (determinístico — dos rankings conocidos → orden RRF esperado); cada nodo con ports mockeados (`AsyncMock`); `confidence` (fórmula determinística).
- **Integration (testcontainers)**: `PgVectorRetrievalAdapter` (Postgres+pgvector — cosine, **aislamiento RLS org A/B**, exclusión `embedding NULL`, filtro `project_id`); grafo completo con `ainvoke` + ports fake/mock; `/query` E2E (auth RS256 + RLS + composición real + Claude fake/mock + OpenSearch testcontainer).
- **Gate B5**: `uv run pytest` + `uv run lint-imports` exit 0 (**`anthropic` solo en `infrastructure/adapters/llm/`; `rag/` NO importa `infrastructure`** — verificable: un import de infra en un nodo rompe el contrato de capas), cobertura ≥ 90% sobre los módulos nuevos (`adapters/llm`, `retrieval_adapter`, `rag/*`, use cases).
- **`forbidden_modules`**: `anthropic` ya está. Agregar `langgraph`? — `langgraph` lo usa `rag/` (que es una capa permitida, no infra). NO va a `forbidden_modules` (no es un vendor SDK de infra; es el framework del orquestador, vive en `rag`). Confirmar que el contrato de capas no lo prohíbe en `rag`.

> **Nota import-linter sobre `langgraph`:** `rag/` puede importar `langgraph` (es su framework). `anthropic` NO puede estar en `rag/` (solo en `infrastructure/adapters/llm/`) — el `ClaudeAdapter` se inyecta como `LLMPort`. Verificar en el apply que el contrato no liste `langgraph` como forbidden para `rag`.

---

## 10. Mapeo capability ↔ fase

| Fase | Capability(es) |
|------|----------------|
| F1 (B5.1) | `llm-generation` |
| F2 (B5.3 sem) | `semantic-retrieval` |
| F3 (B5.3+B5.4) | `hybrid-search-fusion` |
| F4 (B5.2+B5.5+B5.7) | `rag-graph` (query_analyzer, generator, confidence) |
| F5 (B5.6) | `rag-graph` (grafo + validator) + use cases |
| F6 (B5.8) | `query-answering`, `test-case-validation` |
| F7 (B5.10) | `rag-evaluation` |

## 11. RAGAS (B5.10) — `rag-evaluation`
`ragas` (dev). `eval/ragas_eval.py`: dataset chico (query → ground-truth + chunks esperados) → métricas `faithfulness`/`answer_relevancy`/`context_precision`/`context_recall`. Offline (no en el gate de pytest, sí en el cierre del bloque). Feedback AD-004: `context_precision < 0.75` → evaluar cross-encoder.

## Próximo paso
`/sdd-tasks` para `bloque-5-rag-engine`: checklist B5.1–B5.10 con dependencias, Strict TDD por capability.
