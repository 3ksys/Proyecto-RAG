# Spec: rag-graph

> **Capability:** `rag-graph`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/rag-graph/spec.md` — fuente original
> de esta capability; su único bloque de operación era `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)
>
> **Segundo change que modificó esta capability:**
> `openspec/changes/tabular-aggregation-guard/specs/rag-graph/spec.md` (`## MODIFIED
> Requirements`), archivado el 2026-08-18. Modificó `ragstate-typeddict-define-el-contrato-del-grafo`
> (nuevo valor `intent="aggregate"`, campos `guard_decision`/`source_formats`),
> `query-analyzer-clasifica-intent-y-extrae-filtros` (enum + tiebreak de under-refusal),
> `route-functions-son-puras-y-deterministas` (nueva función `route_after_guard`; incluye una
> errata corregida por revisión post-apply — ver la nota "Errata" dentro del requirement), y
> `confidence-heuristica-rrf-en-state` (override a `None` en el path de rechazo). Preservó
> todos los demás requirements sin cambios. Ver
> `sdd/tabular-aggregation-guard/archive-report` (Engram) para evidencia completa.
>
> **Modificado por `fragmentos-en-panel-de-fuentes`** (carril Medio, archivado el 2026-10-06). **Modifico 2**: `ragstate-typeddict-define-el-contrato-del-grafo` (forma de `sources` con `text`; la lista se reconcilia con el `RAGState` real: 21 campos), `generator-grounding-estricto-cita-fuentes` (cada cita lleva el texto exacto que vio el modelo, sin ids internos).
> Delta de origen: `openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/specs/rag-graph/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/fragmentos-en-panel-de-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `query-latency-baseline`** (carril Chico, archivado el 2026-10-06). **Modifico 3**: `ragstate-typeddict-define-el-contrato-del-grafo` (22 campos: agrega `query_embedding`), `build-graph-compila-un-grafo-invocable` (dos nodos de entrada concurrentes y un join antes del retriever; lista de nodos reconciliada con el codigo), `route-functions-son-puras-y-deterministas` (se retira `route_by_intent`). **Agrego 2**: `embedder-calcula-el-vector-de-la-pregunta`, `query-analyzer-y-embedder-corren-concurrentes`.
> Delta de origen: `openspec/changes/archive/2026-10-06-query-latency-baseline/specs/rag-graph/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-query-latency-baseline/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/query-latency-baseline/archive-report` (Engram).
>
> **Modificado por `paralelo-retrieval-y-conteo-fuentes`** (carril Chico, archivado el 2026-10-07). **Modifico 3**: `build-graph-compila-un-grafo-invocable` (nodo compuesto `retrieval` y join `join_analysis_and_retrieval`: 7 nodos; desaparece el escenario superado del retriever que esperaba a los dos nodos de entrada), `route-functions-son-puras-y-deterministas` (el ruteo por intent sale del join), `query-analyzer-y-embedder-corren-concurrentes` (el analyzer corre concurrente con toda la recuperación y la falla de una rama cancela a la hermana; el id se conserva por trazabilidad).
> Delta de origen: `openspec/changes/archive/2026-10-07-paralelo-retrieval-y-conteo-fuentes/specs/rag-graph/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-07-paralelo-retrieval-y-conteo-fuentes/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/paralelo-retrieval-y-conteo-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `citas-con-parentesis`** (carril Chico, archivado el 2026-10-07). **Modifico 1**: `generator-grounding-estricto-cita-fuentes` (el system prompt nombra el marcador exacto `[source: <source_url>]` que parsea el frontend y el contexto rotula cada fragmento con ese mismo literal, sin paréntesis ni `fuente`).
> Delta de origen: `openspec/changes/archive/2026-10-07-citas-con-parentesis/specs/rag-graph/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-07-citas-con-parentesis/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/citas-con-parentesis/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

| Campo | Valor |
|-------|-------|
| Capability | `rag-graph` |
| Change | `bloque-5-rag-engine` |
| Tarea roadmap | B5.2 (query_analyzer + routing), B5.5 (build_graph + RAGState), B5.6 (validator) |
| Trazabilidad proposal | §What Changes §4 "query_analyzer + generator + confidence"; §5 "Grafo LangGraph + validator"; §Riesgos R1 (import-linter), R3 (SLA P95 2000ms), R4 (grounding debil), R5 (ValidateTestCaseUseCase fix) |
| Decisiones resueltas | D-grafo (LangGraph StateGraph, nodos en `rag/`, ports inyectados, composicion en router); D-tipado (RAGState TypedDict); D-llm (ClaudeAdapter via LLMPort, generate_tool para structured output); D-validate (test_case: dict + EmbeddingPort/RetrievalPort); D-scope (B5 = /query + /validate; Doc Gen Worker diferido); AD-005 (confidence de scores RRF, faithfulness offline) |
| ADR relacionados | ADR-030 (grafo LangGraph); ADR-026 (LLMPort/Claude); ADR-029 (confidence/AD-005) — se escriben en el apply |
| Archivos afectados | `apps/backend/src/mobeats_kb/rag/state.py` (nuevo); `apps/backend/src/mobeats_kb/rag/graph.py` (nuevo); `apps/backend/src/mobeats_kb/rag/nodes/query_analyzer.py` (nuevo); `apps/backend/src/mobeats_kb/rag/nodes/generator.py` (nuevo); `apps/backend/src/mobeats_kb/rag/nodes/validator.py` (nuevo); `apps/backend/tests/unit/rag/test_rag_state.py` (nuevo); `apps/backend/tests/unit/rag/test_build_graph.py` (nuevo); `apps/backend/tests/unit/rag/nodes/test_query_analyzer.py` (nuevo); `apps/backend/tests/unit/rag/nodes/test_generator.py` (nuevo); `apps/backend/tests/unit/rag/nodes/test_validator.py` (nuevo); `apps/backend/tests/integration/rag/test_graph_ainvoke.py` (nuevo) |
| Depende de | B5.1 (`LLMPort` ABC con `generate` y `generate_tool`; `ClaudeAdapter` implementado); B5.3 sem (`RetrievalPort` + `RetrievedChunk`); B5.3+B5.4 (`hybrid-search-fusion` — nodos `retriever` y `reranker` ya escritos, `reranked_chunks` en state); `EmbeddingPort` (B4, ya completo) |
| Habilita | B5.8 (`query-answering`: `QueryKnowledgeUseCase.execute` invoca `build_graph`; `test-case-validation`: `ValidateTestCaseUseCase.execute` usa el path de validate del grafo); B5.10 (`rag-evaluation`: el grafo es lo que RAGAS evalua) |
| Modo testing | **Strict TDD — pytest** — unit con `AsyncMock` de `LLMPort`/`EmbeddingPort`/`RetrievalPort`/`SearchPort`; integration con `ainvoke` + ports fake/stub; `uv run pytest apps/backend/tests/unit/rag/ apps/backend/tests/integration/rag/ -v --tb=short` |

---

## Nota de testing (Strict TDD)

Esta capability es el nucleo del grafo: `RAGState`, `build_graph`, y los nodos
`query_analyzer`, `generator`, y `validator`. Los tests DEBEN:

- Existir y fallar (RED) antes de que los modulos del grafo existan; la implementacion
  los hace pasar (GREEN).
- Testear **cada nodo de forma aislada** como funciones async (`make_<node>(ports)` +
  `await node(state)`), con ports inyectados via `AsyncMock` o stubs fake. Los nodos
  NO deben ser testados con el grafo completo en los unit tests.
- Testear `build_graph` como un **test de compilacion**: verificar que el grafo
  compila, que tiene los nodos esperados, y que `ainvoke` con un state minimo retorna
  el state final sin error (integration con ports fake).
- NO importar `anthropic`, `ClaudeAdapter`, ni ningun modulo de `infrastructure` en
  los tests de `rag/` — los tests deben pasar con `AsyncMock` del `LLMPort`.
- Las funciones de ruteo (`route_after_rerank`, `route_after_guard`) son puras y DEBEN
  tener tests unitarios sin mocks. `route_by_intent` se retiro en `query-latency-baseline`
  (ver `route-functions-son-puras-y-deterministas`): ya no hay arista condicional despues
  del `query_analyzer`.
- `import-linter` MUST verificar que `rag/` NO importa `infrastructure` (un import
  de un adapter concreto en un nodo rompe el contrato de capas).

El test RED canonico es `test_build_graph_returns_compiled_graph`: falla porque
`rag/graph.py` no existe todavia.

Runner: `uv run pytest apps/backend/tests/unit/rag/ apps/backend/tests/integration/rag/ -v --tb=short`

---

## Requirements

### Requirement: ragstate-typeddict-define-el-contrato-del-grafo

`RAGState` MUST ser un `TypedDict` con `total=False` (todos los campos opcionales)
definido en `mobeats_kb.rag.state`. MUST incluir exactamente los siguientes 22 campos
con los tipos indicados:

- `question: str` — pregunta del usuario o descripcion del test case
- `collection_ids: tuple[str, ...]` — el alcance RESUELTO del llamador: las colecciones por las que
  filtran ambas ramas de retrieval. Reemplaza al antiguo `project_id: str`, que ya no existe
- `org_id: str` — identificador de la organizacion (del claim JWT, para RLS y OpenSearch)
- `top_k: int` — cantidad de chunks a recuperar (default 10 en el use case)
- `intent: str` — clasificacion del `query_analyzer`: `"query"`, `"validate"`, o `"aggregate"`
  (agregado por `tabular-aggregation-guard`)
- `filters: dict[str, Any]` — filtros extras extraidos por el `query_analyzer` (ej. `source_type`)
- `query_embedding: Sequence[float]` — vector de la pregunta, lo fija el nodo `embedder` y lo
  consume el `retriever`. Es `Sequence[float]` y no `tuple[float, ...]` porque el embedder entrega
  `Embedding.values` tal cual: un `memoryview` float32 de solo lectura, sin copiarlo. SOLO interno al
  grafo: MUST NOT viajar en ninguna respuesta ni persistirse
- `semantic_hits: list[Any]` — resultado de `RetrievalPort.semantic_search` (lista de `RetrievedChunk`)
- `lexical_hits: list[Any]` — resultado de `SearchPort.lexical_search` (lista de dicts)
- `reranked_chunks: list[Any]` — resultado del nodo `reranker`: **lista de `RetrievedChunk`** (frozen dataclass: `chunk_id`, `text`, `source_url`, `chunk_index`, `score`), ordenada por RRF. Acceso por ATRIBUTO (`c.source_url`), NO por dict. El `rrf_score` se usa solo para ordenar y para `confidence`; NO se almacena en el chunk (reconciliacion con `hybrid-search-fusion` — gana la implementacion de F3)
- `answer: str | None` — respuesta generada por el `generator`, o el texto de rechazo generado
  por `aggregate_decline` (path query/aggregate)
- `sources: list[dict[str, Any]]` — citas: lista de `{"source_url": str, "chunk_index": int, "text": str}`
  (D-citas), donde `text` es el texto exacto del fragmento entregado al modelo; `[]` en el path de
  rechazo
- `source_collection_ids: tuple[str, ...]` — colecciones ordenadas y unicas de las que vienen los
  fragmentos citados (lo fijan `generator` y `aggregate_decline`). SOLO servidor: se persiste en el
  turno, nunca viaja en `sources` ni en ninguna respuesta
- `confidence: float | None` — heuristica de retrieval AD-005: `min(1.0, top1_rrf / NORM)` donde `NORM = 2/(k+1)` con k=60; `0.0` si no hay hits; `None` antes del reranker; tambien `None` cuando el grafo resuelve por el path de rechazo de `aggregate-query-guard`
- `usage: dict[str, Any]` — uso de tokens del paso de generacion
  (`{"model": str | None, "input_tokens": int, "output_tokens": int}`); ausente si el adaptador del
  LLM no reporta conteos
- `test_case: dict[str, Any]` — fixture del test case para el `validator` (path validate)
- `is_valid: bool | None` — resultado del `validator` (solo path validate)
- `issues: list[str]` — lista de problemas detectados por el `validator`
- `suggestions: list[str] | None` — sugerencias de mejora del `validator`
- `guard_decision: str` — decision del nodo `aggregate_guard`: `"decline"` o `"proceed"`
  (agregado por `tabular-aggregation-guard`; solo poblado cuando `intent == "aggregate"`)
- `source_formats: list[str]` — content types de las fuentes presentes en `reranked_chunks`,
  usado por el guard y por telemetria (agregado por `tabular-aggregation-guard`)
- `guard_degraded: bool` — lo fija `aggregate_guard`; `True` SOLO cuando la consulta al
  `SourceFormatReaderPort` fallo y el guard degrada a `"proceed"` (fail-open)

MUST NOT incluir campos adicionales no listados: langgraph descarta en silencio cualquier clave que
un nodo devuelva y el `TypedDict` no declare, asi que la lista ES el contrato. `total=False` permite
actualizaciones parciales por nodo (patron LangGraph).

(Previously, `query-latency-baseline`: 21 campos, sin `query_embedding` — el retriever embebía la
pregunta adentro del nodo y el vector nunca pasaba por el state.)

(Previously, `fragmentos-en-panel-de-fuentes`: cada cita de `sources` era `{"source_url": str,
"chunk_index": int}`, sin el texto del fragmento. La lista de la base, ademas, no coincidia con el
codigo: decia "exactamente 17" y enumeraba 16, incluia `project_id` y omitia `collection_ids`,
`source_collection_ids`, `usage`, `test_case`, `suggestions` y `guard_degraded`. Deriva anterior a
este cambio, reconciliada aca contra `apps/backend/src/mobeats_kb/rag/state.py`.)

(Previamente: `intent` solo aceptaba `"query"` o `"validate"`; no existian los campos
`guard_decision` ni `source_formats`; `confidence` no tenia un path de override a `None`
fuera del caso "antes del reranker".)

#### Scenario: RAGState tiene todos los campos requeridos con los tipos correctos

- **GIVEN** el modulo `mobeats_kb.rag.state` importado
- **WHEN** se inspecciona `RAGState.__annotations__`
- **THEN** contiene exactamente los 22 campos listados (question, collection_ids, org_id, top_k, intent, filters, query_embedding, semantic_hits, lexical_hits, reranked_chunks, answer, sources, source_collection_ids, confidence, usage, test_case, is_valid, issues, suggestions, guard_decision, source_formats, guard_degraded), ni uno mas ni uno menos
- **AND** ninguno es requerido (`total=False`) y `RAGState` es subclase de `dict` (verificable con `issubclass(RAGState, dict)`)
- _Verificacion pytest:_ `test_ragstate_has_all_required_fields` (`tests/unit/rag/test_rag_state.py`) — test EXISTENTE, cuerpo modificado por `query-latency-baseline` (22 campos)

#### Scenario: query_embedding es una secuencia de floats de solo lectura

- **GIVEN** el modulo `mobeats_kb.rag.state` importado
- **WHEN** se resuelven las anotaciones de `RAGState` con `typing.get_type_hints`
- **THEN** `query_embedding` esta anotado `Sequence[float]` (de `collections.abc`), no `tuple[float, ...]`
- _Verificacion pytest:_ `test_ragstate_query_embedding_is_a_read_only_float_sequence` (`tests/unit/rag/test_rag_state.py`) — nace verde (el codigo ya era correcto y la spec no): rojo por mutacion anotando `tuple[float, ...]`

#### Scenario: RAGState acepta actualizacion parcial como dict

- **GIVEN** un state inicial `s: RAGState = {"question": "q", "collection_ids": ("c1",), "org_id": "o", "top_k": 10}`
- **WHEN** se hace `s.update({"intent": "query", "filters": {}})`
- **THEN** el estado resultante contiene tanto los campos originales como los nuevos
- **AND** no lanza `TypeError` ni `KeyError`
- _Verificacion pytest:_ `test_ragstate_accepts_partial_update` (`tests/unit/rag/test_rag_state.py`)

#### Scenario: RAGState acepta intent="aggregate" (new)

- **GIVEN** una actualizacion de estado `{"intent": "aggregate"}`
- **WHEN** se inspecciona el estado
- **THEN** `state["intent"] == "aggregate"` sin lanzar excepcion
- _Verificacion pytest:_ `tests/unit/rag/test_query_analyzer_node.py`, `tests/unit/rag/test_aggregate_guard_node.py`

#### Scenario: RAGState acepta guard_decision y source_formats junto a los campos existentes (new)

- **GIVEN** un state inicial con los campos originales de query/validate
- **WHEN** se hace `s.update({"guard_decision": "decline", "source_formats": ["application/json"]})`
- **THEN** el estado resultante contiene ambos campos nuevos junto con los originales, sin error
- _Verificacion pytest:_ `tests/unit/rag/test_aggregate_guard_telemetry.py`

#### Scenario: el vector de la pregunta no sale del grafo

- **GIVEN** `QueryKnowledgeUseCase` con un grafo cuyos ports falsos devuelven un vector conocido
- **WHEN** `await uc.execute(...)`
- **THEN** el dict retornado no contiene la clave `query_embedding` ni el vector en ningún valor
- _Verificacion pytest:_ `test_query_use_case_result_never_carries_the_query_embedding` (`tests/unit/use_cases/test_query_knowledge_use_case.py`)

---

### Requirement: build-graph-compila-un-grafo-invocable

`build_graph(*, llm, embedding, search, retrieval, ...) -> CompiledGraph` MUST:

- Aceptar exclusivamente parametros keyword-only: los ports `LLMPort`, `EmbeddingPort`,
  `SearchPort`, `RetrievalPort`, y los opcionales ya existentes (LLM por nodo,
  `source_format_reader`, `aggregate_guard_enabled`).
- Retornar un grafo compilado LangGraph (`StateGraph(RAGState).compile()`) con exactamente
  los nodos: `"query_analyzer"`, `"retrieval"`, `"join_analysis_and_retrieval"`, `"generator"`,
  `"validator"`, `"aggregate_guard"`, `"aggregate_decline"`.
- Tener **dos** nodos de entrada, `"query_analyzer"` y `"retrieval"`, ambos alcanzados desde `START`.
- `"retrieval"` MUST ejecutar, en este orden y una vez cada uno, el embedder, el retriever y el
  reranker (`make_embedder`, `make_retriever`, `make_reranker`, sin duplicar su lógica), pasando a
  cada paso el state con las actualizaciones de los anteriores, y retornar la unión de sus
  actualizaciones parciales (`query_embedding`, `semantic_hits`, `lexical_hits`,
  `reranked_chunks`, `confidence`).
- `"join_analysis_and_retrieval"` MUST correr exactamente una vez por invocación, solo cuando
  **ambos** nodos de entrada terminaron, y MUST retornar `{}` (no escribe state). El ruteo
  condicional por intent (`route_after_rerank` y el mapeo del kill switch D6) MUST salir de este
  nodo.
- NO importar `ClaudeAdapter`, `OllamaEmbeddingAdapter`, `PgVectorRetrievalAdapter` ni
  ningun modulo de `mobeats_kb.infrastructure`. La verificacion es `uv run lint-imports`.
- Ser invocable con `await graph.ainvoke(state: RAGState)` (el grafo compilado es async).

La factory de cada nodo MUST seguir el patron `make_<node>(ports...) -> AsyncCallable[RAGState, dict]`:
captura los ports en clausura y retorna una funcion async que recibe el state y retorna
un dict con la actualizacion parcial del state.

(Previously, `paralelo-retrieval-y-conteo-fuentes`: los nodos eran `query_analyzer`, `embedder`,
`retriever`, `reranker`, `generator`, `validator`, `aggregate_guard`, `aggregate_decline`; los nodos
de entrada eran `query_analyzer` y `embedder`, y el `retriever` hacía join sobre ambos, así que la
recuperación esperaba al analyzer.)

(Previously: `"query_analyzer"` era el unico entry point y la lista decia "exactamente" cinco nodos
—`query_analyzer`, `retriever`, `reranker`, `generator`, `validator`— aunque el grafo ya tenia
siete; la firma documentada omitia los parametros opcionales; los states de ejemplo de los
escenarios de `ainvoke` usaban `project_id`, campo que ya no existe.)

#### Scenario: build_graph retorna un grafo compilado con los nodos correctos

- **GIVEN** mocks `AsyncMock` para `LLMPort`, `EmbeddingPort`, `SearchPort`, `RetrievalPort`
- **WHEN** `graph = build_graph(llm=llm_mock, embedding=emb_mock, search=search_mock, retrieval=ret_mock)`
- **THEN** `graph` no es `None` y tiene atributo `ainvoke` callable
- **AND** el conjunto de nodos del grafo (sin `__start__`/`__end__`) es exactamente el listado
- _Verificacion pytest:_ `test_build_graph_returns_compiled_graph` — test EXISTENTE, **cuerpo modificado** (conjunto de 7 nodos)

#### Scenario: build_graph no importa infrastructure (import-linter gate)

- **GIVEN** el codebase con `import-linter` configurado y la regla que prohíbe `mobeats_kb.rag` importar `mobeats_kb.infrastructure`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ningun modulo de `rag/` importa `infrastructure`)
- _Verificacion:_ **no es un pytest — lo verifica el gate de CI.** `uv run lint-imports`, contrato
  *Only adapters touch infrastructure SDKs* (`apps/backend/pyproject.toml`, `mobeats_kb.rag` en
  `source_modules`). Antes citaba `test_lint_imports_rag_does_not_import_infrastructure`, que nunca
  existio (verify de `query-latency-baseline`, S-1).

#### Scenario: build_graph es invocable con ainvoke en modo query

- **GIVEN** un grafo construido con ports fake que retornan datos stub coherentes
- **AND** un state inicial `{"question": "¿que es un acorde?", "collection_ids": ("c1",), "org_id": "o1", "top_k": 5}`
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result` es un dict con clave `"answer"` (str no vacio) y `"sources"` (lista)
- **AND** `result["intent"] == "query"`
- _Verificacion pytest:_ `test_build_graph_ainvoke_query_path_returns_answer`

#### Scenario: build_graph es invocable con ainvoke en modo validate

- **GIVEN** un grafo construido con ports fake
- **AND** un state inicial `{"question": "test case de validacion", "collection_ids": ("c1",), "org_id": "o1", "top_k": 5}`
- **AND** el `query_analyzer` fake clasifica `intent="validate"`
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result` contiene las claves `"is_valid"` (bool) y `"issues"` (lista)
- **AND** NO contiene `"answer"` como clave con valor no-None
- _Verificacion pytest:_ `test_build_graph_ainvoke_validate_path_returns_is_valid`

#### Scenario: la rama de recuperación embebe, busca y rerankea en orden, una vez cada paso

- **GIVEN** ports falsos que registran el orden de llamadas
- **WHEN** `await graph.ainvoke(state)`
- **THEN** `embed`, `semantic_search` y `lexical_search` se llaman exactamente una vez, y las búsquedas reciben el vector que devolvió `embed`
- **AND** el state final trae `reranked_chunks` y `confidence` no `None`
- _Verificacion pytest:_ `test_build_graph_retrieval_branch_embeds_searches_and_reranks_once`

#### Scenario: el generator corre una sola vez, después del join

- **GIVEN** ports falsos con un `generate` que registra cuántas veces se llama y con qué `reranked_chunks`
- **WHEN** `await graph.ainvoke(state)` en el path `query`
- **THEN** `generate` se llama exactamente una vez, con los chunks rerankeados ya presentes
- _Verificacion pytest:_ `test_build_graph_generator_runs_once_after_the_join`. Con la topología del brief y el join partido en aristas simples (`query_analyzer→join`, `reranker→join`), el join se dispararía en el paso 2 (por el analyzer) y otra vez después del reranker, y el generator correría dos veces, la primera sin chunks (`state.py` de langgraph: una arista simple escribe a `branch:to:<nodo>`, que dispara con cualquier escritor; la lista crea un `NamedBarrierValue`). Con la topología de esta spec, las dos aristas salen del mismo paso y el mutante es equivalente: ver tasks, mutación

---

### Requirement: route-functions-son-puras-y-deterministas

Las funciones de ruteo `route_after_rerank(state: RAGState) -> str` y
`route_after_guard(state: RAGState) -> str` (agregada por `tabular-aggregation-guard`) MUST:

- Ser funciones puras (sin efectos laterales, sin I/O, sin llamadas async) — cada decision de
  ruteo MUST ser expresable como funcion pura del estado ya registrado.
- Ser importables desde `mobeats_kb.rag.graph`.

`route_by_intent` MUST NOT existir: no hay arista condicional antes de la recuperación. El ruteo por
intent ocurre recien en el nodo `join_analysis_and_retrieval`, cuando el `intent` del analyzer y los
`reranked_chunks` de la rama `retrieval` ya están en el state. El nombre `route_after_rerank` se
conserva: sigue decidiendo después del rerank.

La tabularidad de la fuente solo se conoce DESPUES de un lookup async de source-format, que
una funcion de ruteo pura no puede ejecutar. El mecanismo se divide por lo tanto en DOS
funciones puras mas un nodo, en este orden: `route_after_rerank` rutea SOLO por INTENT,
enviando `"aggregate"` a un valor de ruteo distinto (el nodo `aggregate_guard`)
INCONDICIONALMENTE — no consulta tabularidad en absoluto. El nodo `aggregate_guard` ejecuta
el lookup de source-format y registra su decision en `state["guard_decision"]`.
`route_after_guard` rutea entonces SOLO sobre esa decision registrada (tambien pura) para
elegir entre el path de rechazo y `"generator"`.

`route_after_rerank` MUST retornar `"generator"` si `state["intent"] == "query"`, `"validator"`
si `state["intent"] == "validate"`, y el valor de ruteo del guard node si
`state["intent"] == "aggregate"`. Para cualquier otro valor MUST lanzar `ValueError`.
`route_after_guard` MUST retornar el valor de ruteo del rechazo cuando la decision registrada
es `"decline"`, y `"generator"` cuando es `"proceed"` — para cualquier otra decision registrada
MUST lanzar `ValueError`. El resultado END-TO-END observable desde `build_graph().ainvoke()`
MUST ser: una pregunta agregada sobre una fuente tabular es rechazada; una pregunta agregada
sobre una fuente no tabular llega al generator (exposicion registrada, no rechazada — ver la
spec `aggregate-query-guard`).

**Errata (corregida durante la revision post-apply, hallazgo `RELI-001` del 4R):** una
revision anterior de este requirement — desde entonces corregida — describia la tabularidad
como resuelta ANTES de `route_after_rerank` y registrada en el state antes de que corriera.
Eso es imposible para una funcion pura dado un lookup async, y no coincidia con la
implementacion entregada. El error de redaccion fue introducido por el orquestador en su
propio pase de reconciliacion post-apply, no por `sdd-apply`; se preserva esta nota porque
documenta que el codigo tenia razon y el papel estaba mal.

(Previously, `paralelo-retrieval-y-conteo-fuentes`: "la arista hacia el `retriever` es
incondicional (un join desde los dos nodos de entrada), y el ruteo por intent ocurre recien despues
del reranker"; la arista condicional salía del nodo `reranker`.)

(Previously, `query-latency-baseline`: existia `route_by_intent`, que MUST retornar `"retriever"`
para cualquier intent, cableada como arista condicional `query_analyzer → retriever`; la cubrian
`test_route_by_intent_always_goes_to_retriever_query` y `_validate` (`test_build_graph.py:23,30`),
que se borran con la funcion.)

(Previamente: `route_after_rerank` retornaba `"generator"` para `"query"`, `"validator"` para
`"validate"`, y lanzaba `ValueError` para cualquier otro valor; no existia `route_after_guard`
ni el nodo `aggregate_guard`.)

#### Scenario: route_by_intent ya no existe

- **GIVEN** el modulo `mobeats_kb.rag.graph`
- **WHEN** se busca el atributo `route_by_intent`
- **THEN** no existe
- _Verificacion pytest:_ `test_route_by_intent_is_gone` (`tests/unit/rag/test_build_graph.py`)

#### Scenario: route_after_rerank rutea a generator o validator segun intent (unchanged)

- **GIVEN** `state_query = {"intent": "query"}` y `state_validate = {"intent": "validate"}`
- **WHEN** `route_after_rerank(state_query)` y `route_after_rerank(state_validate)`
- **THEN** el primero retorna `"generator"` y el segundo retorna `"validator"`
- _Verificacion pytest:_ `test_route_after_rerank_query_goes_to_generator`
- _Verificacion pytest:_ `test_route_after_rerank_validate_goes_to_validator`

#### Scenario: route_after_rerank rutea intent=aggregate al guard node incondicionalmente (new)

- **GIVEN** `state_aggregate = {"intent": "aggregate"}` — sin señal de tabularidad presente ni necesaria
- **WHEN** `route_after_rerank(state_aggregate)`
- **THEN** retorna el valor de ruteo del guard node, distinto de `"generator"` y `"validator"`,
  SIN IMPORTAR ninguna informacion de fuente tabular (que aun no existe en este punto)
- _Verificacion pytest:_ `tests/unit/rag/test_build_graph.py`

#### Scenario: route_after_guard rutea una decision decline al path de rechazo (new)

- **GIVEN** `state_declined = {"guard_decision": "decline"}` (seteado por el nodo `aggregate_guard`
  tras su lookup)
- **WHEN** `route_after_guard(state_declined)`
- **THEN** retorna el valor de ruteo del rechazo
- _Verificacion pytest:_ `tests/unit/rag/test_build_graph.py`

#### Scenario: route_after_guard rutea una decision proceed a generator, incluyendo aggregates no tabulares (new)

- **GIVEN** `state_proceed = {"guard_decision": "proceed"}` (seteado por el guard node — p. ej.
  porque la fuente recuperada es no tabular, o content_type desconocido/ausente, o el lookup se
  degrado por D3 fail-open)
- **WHEN** `route_after_guard(state_proceed)`
- **THEN** retorna `"generator"` — asi es como una pregunta agregada sobre una fuente no tabular
  llega al generator end-to-end (exposicion registrada, no rechazada, no un defecto que este
  cambio corrija)
- _Verificacion pytest:_ `tests/unit/rag/test_build_graph.py`

#### Scenario: route_after_rerank con intent desconocido lanza ValueError (unchanged)

- **GIVEN** `state_unknown = {"intent": "unknown_intent"}`
- **WHEN** `route_after_rerank(state_unknown)`
- **THEN** lanza `ValueError` con un mensaje que menciona el intent recibido
- _Verificacion pytest:_ `test_route_after_rerank_unknown_intent_raises_value_error`

#### Scenario: route_after_guard con decision desconocida lanza ValueError (new)

- **GIVEN** `state_unknown_decision = {"guard_decision": "something_else"}`
- **WHEN** `route_after_guard(state_unknown_decision)`
- **THEN** lanza `ValueError` con un mensaje que menciona la decision recibida
- _Verificacion pytest:_ `tests/unit/rag/test_build_graph.py`

---

### Requirement: query-analyzer-clasifica-intent-y-extrae-filtros

`make_query_analyzer(llm: LLMPort) -> AsyncCallable` MUST retornar una funcion async
que, dado el state, llama `llm.generate_tool` con un tool `analyze_query` que tiene
el esquema:

```json
{
  "name": "analyze_query",
  "input_schema": {
    "type": "object",
    "properties": {
      "intent": {"type": "string", "enum": ["query", "validate", "aggregate"]},
      "filters": {"type": "object"}
    },
    "required": ["intent"]
  }
}
```

El nodo MUST retornar `{"intent": resultado["intent"], "filters": resultado.get("filters", {})}`
para los tres valores de intent (`"query"`, `"validate"`, `"aggregate"`); no se introduce una
segunda llamada al LLM. El `_SYSTEM_PROMPT` MUST incluir la definicion de `"aggregate"` (una
pregunta que requiere sumar, contar, promediar u operar sobre TODAS las filas de una fuente,
no sobre una fila o un filtro puntual) y un tiebreak obligatorio: una pregunta que solo
CONTIENE una palabra con sonido agregado ("total", "cuantos") pero identifica una fila o un
filtro puntual MUST clasificarse `"query"`, no `"aggregate"` — el sesgo por defecto ante
ambigüedad es hacia el under-refusal (favorecer responder), porque sobre-rechazar es el
riesgo mas severo de esta capability (ver spec `aggregate-query-guard`).

MUST NOT acceder a `infrastructure` ni al SDK `anthropic` directamente. El nodo depende
exclusivamente del `LLMPort` inyectado.

Si `llm.generate_tool` lanza `LLMUnavailableError` o `LLMResponseError`, el error
MUST propagarse sin capturarlo (fail-closed — el router lo maneja).

(Previamente: el enum `intent` del tool `analyze_query` era `["query", "validate"]` solamente;
no existia el tiebreak de under-refusal porque `"aggregate"` no existia.)

#### Scenario: query_analyzer clasifica intent=query y extrae filtros vacios

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` retorna `{"intent": "query", "filters": {}}`
- **AND** un state con `question="¿como se afina una guitarra?"`
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `result["intent"] == "query"`
- **AND** `result["filters"] == {}`
- **AND** `llm_mock.generate_tool` fue llamado exactamente una vez con el tool `"analyze_query"`
- _Verificacion pytest:_ `test_query_analyzer_classifies_query_intent`

#### Scenario: query_analyzer clasifica intent=validate

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` retorna `{"intent": "validate", "filters": {"source_type": "spec"}}`
- **AND** un state con `question="validar: el acorde de Do mayor tiene 3 notas"`
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `result["intent"] == "validate"`
- **AND** `result["filters"] == {"source_type": "spec"}`
- _Verificacion pytest:_ `test_query_analyzer_classifies_validate_intent`

#### Scenario: query_analyzer propaga LLMUnavailableError sin capturarlo

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` lanza `LLMUnavailableError`
- **WHEN** `await query_analyzer_node(state)`
- **THEN** la excepcion `LLMUnavailableError` se propaga al caller sin ser capturada ni transformada
- _Verificacion pytest:_ `test_query_analyzer_propagates_llm_unavailable_error`

#### Scenario: query_analyzer sin filtros en la respuesta usa dict vacio como default

- **GIVEN** un `LLMPort` mock que retorna `{"intent": "query"}` (sin clave "filters")
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `result["filters"] == {}` (no lanza KeyError)
- _Verificacion pytest:_ `test_query_analyzer_defaults_filters_to_empty_dict`

#### Scenario: query_analyzer clasifica intent=aggregate para una pregunta de total (new)

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` retorna `{"intent": "aggregate", "filters": {}}`
  para "¿Cuál es el total de débitos del período?"
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `result["intent"] == "aggregate"`
- _Verificacion pytest:_ `tests/unit/rag/test_query_analyzer_node.py`

#### Scenario: query_analyzer aplica el tiebreak de under-refusal para preguntas ambiguas (new)

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` retorna `{"intent": "query", "filters": {}}`
  para "¿Cuál es el total en la fila con Registro 45?" (contiene "total" pero identifica una
  sola fila)
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `result["intent"] == "query"`, no `"aggregate"`, y la pregunta NO se rutea al path
  de rechazo
- _Verificacion pytest:_ `tests/unit/rag/test_query_analyzer_node.py`

---

### Requirement: generator-grounding-estricto-cita-fuentes

`make_generator(llm: LLMPort) -> AsyncCallable` MUST retornar una funcion async que:

- Construye un system prompt con la instruccion de grounding estricto (PRD §5.3):
  *"Responde SOLO con informacion de los fragmentos provistos. Si los fragmentos no contienen la
  respuesta, di explicitamente que no hay informacion suficiente en la base de conocimiento.
  NUNCA inventes."*, más una instrucción de cita que nombra el marcador EXACTO que parsea el
  frontend: cada afirmación MUST citarse con `[source: <source_url>]`, inmediatamente después de
  la afirmación, usando el `source_url` literal que aparece en el contexto. El prompt MUST NOT
  pedir citas sin nombrar ese marcador.
- Construye el user message con `state["question"]` y el contenido de `state["reranked_chunks"]`
  (text + source_url numerados), rotulando cada fragmento con ese mismo marcador literal
  (`[source: <source_url>]`), de modo que el modelo copie la forma que ve. El rótulo MUST NOT
  usar paréntesis ni la palabra `fuente`.
- Llama `await llm.generate(system=system_prompt, messages=[{"role": "user", "content": user_msg}])`.
- Retorna `{"answer": respuesta, "sources": [{source_url, chunk_index, text} for c in reranked_chunks]}` (D-citas).
- El campo `confidence` NO se computa aqui — ya fue seteado por el nodo `reranker` (AD-005).
- Si `reranked_chunks` esta vacio, el generator MUST generar igualmente (el system prompt
  instruye a declarar falta de contexto) y retornar `sources: []`, `confidence` seteado
  por reranker en `0.0`.

**El texto de cada cita es el que vio el modelo.** El `text` de cada elemento de `sources` MUST ser
exactamente el texto del fragmento (`RetrievedChunk.text`) que el nodo incluyó en el user message,
sin recortarlo, normalizarlo ni re-leerlo de otra fuente, para todo fragmento de
`reranked_chunks` — venga del camino semántico o del léxico.

**Las citas viajan al cliente tal cual.** Cada elemento de `sources` MUST tener exactamente las claves
`source_url`, `chunk_index` y `text`. MUST NOT llevar identificadores internos (`chunk_id`,
`source_id`, `collection_id`) ni metadata de ruta o de sensibilidad (p. ej. ruta relativa de la
carpeta, sensibilidad, Área): la procedencia por colección vive aparte y sólo en el servidor
(`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`).

El nodo MUST NOT importar `anthropic` ni ningun modulo de `infrastructure`. Depende
exclusivamente del `LLMPort` inyectado.

(Previously: cada cita era `{source_url, chunk_index}`; el texto del fragmento no salía del nodo.)

(Previously, `citas-con-parentesis`: el prompt decía "Cita la fuente (source_url) de cada
afirmacion" sin nombrar marcador, y el contexto rotulaba `[i] (fuente: <source_url>)`; el modelo
emitía `(source: X)`, que el frontend mostraba como texto crudo.)

#### Scenario: generator con chunks disponibles retorna answer y sources citadas

- **GIVEN** un `LLMPort` mock cuyo `generate` retorna `"Un acorde de Do mayor tiene las notas Do, Mi y Sol [source: /docs/teoria/acordes]."`
- **AND** un state con `question="¿que notas tiene el acorde de Do mayor?"` y `reranked_chunks=[{"chunk_id": "c1", "text": "Do mayor: Do, Mi, Sol", "source_url": "/docs/teoria/acordes", "chunk_index": 3, "rrf_score": 0.03}]`
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["answer"]` es el string retornado por `llm_mock.generate`
- **AND** `result["sources"] == [{"source_url": "/docs/teoria/acordes", "chunk_index": 3, "text": "Do mayor: Do, Mi, Sol"}]`
- **AND** `llm_mock.generate` fue llamado exactamente una vez
- _Verificacion pytest:_ `test_generator_returns_answer_and_sources` — test EXISTENTE, **cuerpo modificado** (la igualdad exacta agrega `text`)

#### Scenario: generator con chunks vacios retorna answer declarando falta de contexto

- **GIVEN** un `LLMPort` mock cuyo `generate` retorna `"No hay informacion suficiente en la base de conocimiento para responder esta pregunta."`
- **AND** un state con `reranked_chunks=[]` y `confidence=0.0`
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["answer"]` contiene el string de falta de contexto
- **AND** `result["sources"] == []`
- **AND** `llm_mock.generate` fue llamado exactamente una vez (el prompt de grounding instruye al LLM a declararlo)
- _Verificacion pytest:_ `test_generator_with_empty_chunks_declares_no_context`

#### Scenario: generator incluye source_url, chunk_index y text del chunk en sources

- **GIVEN** un state con `reranked_chunks` de 3 elementos con `source_url`, `chunk_index` y `text` distintos
- **AND** un `LLMPort` mock que retorna cualquier string
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["sources"]` es una lista de 3 dicts, cada uno con claves `"source_url"`, `"chunk_index"` y `"text"`
- **AND** los valores corresponden a los chunks en el mismo orden
- _Verificacion pytest:_ `test_generator_sources_include_source_url_and_chunk_index` — test EXISTENTE, **cuerpo modificado** (agrega `text`)

#### Scenario: el texto de cada cita es exactamente el que recibió el modelo

- **GIVEN** un `LLMPort` mock que captura el user message, y 2 chunks cuyo `text` contiene saltos de línea, espacios finales y acentos
- **WHEN** `result = await generator_node(state)`
- **THEN** para cada `i`, `result["sources"][i]["text"] == reranked_chunks[i].text` (igualdad de string, sin normalizar)
- **AND** cada uno de esos textos aparece literal en el user message capturado
- _Verificacion pytest:_ `test_generator_source_text_is_exactly_the_chunk_text_sent_to_the_model`

#### Scenario: las citas no llevan ids internos ni metadata de ruta

- **GIVEN** chunks con `chunk_id` y `collection_id` no vacíos
- **WHEN** `result = await generator_node(state)`
- **THEN** el conjunto de claves de cada cita es exactamente `{"source_url", "chunk_index", "text"}`
- **AND** ningún valor de `result["sources"]` contiene el `chunk_id` ni el `collection_id`
- _Verificacion pytest:_ `test_generator_sources_carry_no_internal_ids_or_path_metadata`

#### Scenario: el system prompt del generator contiene la instruccion de grounding estricto

- **GIVEN** un `LLMPort` mock que captura los argumentos de `generate`
- **AND** un state con `question="test"` y `reranked_chunks=[{"text": "x", "source_url": "u", "chunk_index": 0, "rrf_score": 0.01}]`
- **WHEN** `await generator_node(state)`
- **THEN** el `system` pasado a `llm.generate` contiene las palabras `"SOLO"` y `"NUNCA inventes"` (instruccion de grounding)
- _Verificacion pytest:_ `test_generator_system_prompt_contains_grounding_instruction`

#### Scenario: el system prompt nombra el marcador exacto que parsea el frontend (contrato, lado backend)

- **GIVEN** un `LLMPort` mock que captura los argumentos de `generate_with_usage`
- **WHEN** `await generator_node(state)` con un chunk cualquiera
- **THEN** el `system` contiene el literal `[source: ` y la instrucción de citar con él
- **AND** el `system` no contiene `(fuente:` ni `(source:`
- _Verificacion pytest:_ `test_system_prompt_states_the_exact_citation_marker_the_frontend_parses`. Contraparte frontend: `test_parses_the_exact_marker_the_generator_is_told_to_emit`

#### Scenario: el contexto rotula cada fragmento con el marcador literal

- **GIVEN** 2 chunks con `source_url` `Copia_de_PRIMERO_PASOS_TEKIIO.pdf` y `/docs/b`
- **WHEN** `await generator_node(state)` captura el user message
- **THEN** el user message contiene `[source: Copia_de_PRIMERO_PASOS_TEKIIO.pdf]` y `[source: /docs/b]`
- **AND** no contiene `(fuente:` ni `(source:`
- _Verificacion pytest:_ `test_context_labels_each_chunk_with_the_literal_citation_marker`

#### Scenario: generator propaga LLMResponseError sin capturarlo

- **GIVEN** un `LLMPort` mock cuyo `generate` lanza `LLMResponseError`
- **WHEN** `await generator_node(state)`
- **THEN** la excepcion `LLMResponseError` se propaga al caller sin ser capturada
- _Verificacion pytest:_ `test_generator_propagates_llm_response_error`

---

### Requirement: validator-evalua-test-case-con-tool-use

`make_validator(llm: LLMPort, embedding: EmbeddingPort, retrieval: RetrievalPort, search: SearchPort) -> AsyncCallable`
MUST retornar una funcion async que:

- Recibe el state con `question` (descripcion/contexto del test case) y `reranked_chunks`
  (ya computados por retriever + reranker — el validator reutiliza el mismo pipeline de
  recuperacion del grafo; no llama a retrieval directamente).
- Llama `llm.generate_tool` con un tool `validate` con el esquema:
  ```json
  {
    "name": "validate",
    "input_schema": {
      "type": "object",
      "properties": {
        "is_valid": {"type": "boolean"},
        "issues": {"type": "array", "items": {"type": "string"}}
      },
      "required": ["is_valid", "issues"]
    }
  }
  ```
- Retorna `{"is_valid": resultado["is_valid"], "issues": resultado["issues"]}`.
- Si `llm.generate_tool` lanza `LLMUnavailableError` o `LLMResponseError`, el error
  MUST propagarse sin capturarlo (fail-closed).

El nodo MUST NOT importar `anthropic` ni ningun modulo de `infrastructure`. Depende
exclusivamente de los ports inyectados.

**Nota (D-validate):** `ValidateTestCaseUseCase` aloja la logica de negocio de validacion;
el nodo `validator` es el nodo del grafo que la materializa. El state que recibe ya contiene
`reranked_chunks` (provistos por el nodo `reranker` del grafo, mismo path que `generator`).

#### Scenario: validator retorna is_valid=True con issues vacio cuando el test case es valido

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` retorna `{"is_valid": True, "issues": []}`
- **AND** un state con `question="test: acorde Do mayor = Do Mi Sol"` y `reranked_chunks` con specs relevantes
- **WHEN** `result = await validator_node(state)`
- **THEN** `result["is_valid"] == True`
- **AND** `result["issues"] == []`
- **AND** `llm_mock.generate_tool` fue llamado exactamente una vez con el tool `"validate"`
- _Verificacion pytest:_ `test_validator_node_extracts_is_valid_and_issues` (`test_validator_node.py:44`) — reapuntado desde test_validator_returns_is_valid_true_when_test_case_is_correct

#### Scenario: validator retorna is_valid=False con lista de issues cuando hay problemas

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` retorna `{"is_valid": False, "issues": ["El acorde de Re mayor no es Re Fa La sino Re Fa# La", "Falta citar la fuente"]}`
- **AND** un state con `reranked_chunks` con specs relevantes
- **WHEN** `result = await validator_node(state)`
- **THEN** `result["is_valid"] == False`
- **AND** `result["issues"]` tiene 2 elementos con los mensajes esperados
- _Verificacion pytest:_ `test_validator_returns_is_valid_false_with_issues`

#### Scenario: validator propaga LLMUnavailableError sin capturarlo

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` lanza `LLMUnavailableError`
- **WHEN** `await validator_node(state)`
- **THEN** la excepcion se propaga al caller sin ser capturada ni transformada
- _Verificacion pytest:_ `test_validator_propagates_llm_unavailable_error`

#### Scenario: validator usa el tool "validate" con schema is_valid+issues (structured output)

- **GIVEN** un `LLMPort` mock que captura los argumentos de `generate_tool`
- **WHEN** `await validator_node(state)`
- **THEN** `generate_tool` fue llamado con un `tools` que contiene un tool de nombre `"validate"`
- **AND** el schema del tool incluye las propiedades `"is_valid"` y `"issues"`
- _Verificacion pytest:_ `test_validator_node_calls_generate_tool_with_validate_schema` (`test_validator_node.py:80`) — reapuntado desde test_validator_calls_generate_tool_with_validate_schema

---

### Requirement: confidence-heuristica-rrf-en-state

El campo `confidence` del `RAGState` MUST ser computado por el nodo `reranker` (especificado
en la spec `hybrid-search-fusion`) y estar disponible en el state antes de que el nodo
`generator` lo lea. Esta spec lo documenta como contrato del state para `rag-graph`:

- `confidence = min(1.0, top1_rrf_score / NORM)` donde `NORM = 2 / (60 + 1)` (AD-005).
- Si `reranked_chunks` esta vacio: `confidence = 0.0`.
- Este valor mide el acuerdo de fusion de retrieval (retrieval-fusion agreement) entre el
  ranking semantico y lexical de su chunk top-1; MUST NOT ser documentado ni consumido como
  una medida de correccion de la respuesta o de suficiencia de contexto (ver spec
  `aggregate-query-guard`).
- Cuando el grafo resuelve por el path de rechazo (intent agregado sobre fuente tabular), el
  `confidence` final del grafo MUST ser `None`, sobreescribiendo lo que haya computado el
  reranker — el rechazo MUST NOT mostrar un badge numerico.
- Fuera del path de rechazo, `confidence` MUST seguir siendo de tipo `float` (nunca `None`)
  despues del reranker.
- El `generator` NO recalcula `confidence`; simplemente lo incluye en el state resultante
  del grafo junto con `answer` y `sources`.

(Previamente: `confidence` era siempre un `float` despues del reranker en cualquier path, sin
semantica documentada y sin override para ningun path de rechazo.)

#### Scenario: grafo en path query incluye confidence float en el state final (unchanged)

- **GIVEN** un grafo completo (`build_graph`) con un nodo reranker fake que setea `confidence=0.75`
- **AND** un state inicial de query
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result["confidence"] == 0.75`
- **AND** `type(result["confidence"]) is float`
- _Verificacion pytest:_ `test_graph_query_path_includes_confidence_float`

#### Scenario: grafo en path query sin hits retorna confidence=0.0 (unchanged)

- **GIVEN** un grafo completo con nodo reranker fake que setea `confidence=0.0` y `reranked_chunks=[]`
- **AND** un estado inicial de query
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result["confidence"] == 0.0`
- **AND** `result["answer"]` declara falta de contexto (no es None ni string vacio)
- _Verificacion pytest:_ `test_graph_query_path_with_no_hits_returns_zero_confidence`

#### Scenario: path de rechazo sobreescribe confidence a None (new)

- **GIVEN** un grafo donde el analyzer fake setea `intent="aggregate"` sobre una fuente tabular
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result["confidence"] is None`, sin importar lo que haya computado el reranker
- _Verificacion pytest:_ `tests/unit/rag/test_build_graph.py`

---

### Requirement: nodos-son-factories-sin-acoplamiento-a-infrastructure

Cada nodo del grafo en `rag/nodes/` MUST seguir el patron factory:

```python
def make_<node>(*ports: Port) -> AsyncCallable[[RAGState], dict]:
    async def <node>(state: RAGState) -> dict:
        ...  # usa solo los ports capturados en clausura
    return <node>
```

Los archivos `rag/nodes/query_analyzer.py`, `rag/nodes/generator.py`, y
`rag/nodes/validator.py` MUST NOT contener ninguna importacion de:
- `mobeats_kb.infrastructure.*`
- `anthropic`
- `langchain_anthropic` o cualquier SDK de LLM especifico

Solo SHOULD importar de `mobeats_kb.ports.*`, `mobeats_kb.rag.state`, y stdlib.
`import-linter` verifica esta restriccion en el gate CI.

#### Scenario: make_query_analyzer acepta solo LLMPort y retorna callable async

- **GIVEN** un `LLMPort` mock
- **WHEN** `node = make_query_analyzer(llm=llm_mock)`
- **THEN** `node` es callable
- **AND** `asyncio.iscoroutinefunction(node) == True`
- _Verificacion pytest:_ `test_make_query_analyzer_returns_async_callable`

#### Scenario: make_generator acepta solo LLMPort y retorna callable async

- **GIVEN** un `LLMPort` mock
- **WHEN** `node = make_generator(llm=llm_mock)`
- **THEN** `node` es callable y `asyncio.iscoroutinefunction(node) == True`
- _Verificacion pytest:_ `test_make_generator_returns_async_callable`

#### Scenario: make_validator acepta LLMPort+EmbeddingPort+RetrievalPort+SearchPort y retorna callable async

- **GIVEN** mocks para los 4 ports
- **WHEN** `node = make_validator(llm=llm_mock, embedding=emb_mock, retrieval=ret_mock, search=search_mock)`
- **THEN** `node` es callable y `asyncio.iscoroutinefunction(node) == True`
- _Verificacion pytest:_ `test_make_validator_returns_async_callable`

---

### Requirement: embedder-calcula-el-vector-de-la-pregunta

`make_embedder(embedding: EmbeddingPort) -> AsyncCallable` MUST vivir en `rag/nodes/embedder.py` y
retornar una funcion async que llama `await embedding.embed(state["question"])` **exactamente una
vez** y retorna SOLO `{"query_embedding": <valores del vector>}`. Cualquier excepcion que lance
`embedding.embed` MUST propagarse sin capturarse ni transformarse (`EmbeddingPort` no declara
excepciones propias; hoy son las `EmbeddingAdapterError` de los adapters) — la misma degradacion que hoy,
cuando el embedding fallaba dentro del retriever. MUST NOT importar `mobeats_kb.infrastructure`.

#### Scenario: embedder retorna el vector como actualizacion parcial

- **GIVEN** un `EmbeddingPort` mock que retorna un `Embedding` de 1024 floats
- **WHEN** `result = await embedder_node({"question": "q", ...})`
- **THEN** `result == {"query_embedding": <esos valores>}` y `embed` fue llamado una vez con `"q"`
- _Verificacion pytest:_ `test_embedder_returns_question_embedding_as_partial_update` (`tests/unit/rag/test_embedder_node.py`)

#### Scenario: embedder propaga el error del port

- **GIVEN** un `EmbeddingPort` mock cuyo `embed` lanza una excepcion (clase local del test: solo importa que se propague)
- **WHEN** `await embedder_node(state)`
- **THEN** la excepcion se propaga sin transformarse
- _Verificacion pytest:_ `test_embedder_propagates_embedding_errors`

---

### Requirement: query-analyzer-y-embedder-corren-concurrentes

Dentro de una invocacion del grafo, `query_analyzer` y la rama `retrieval` completa (embedding,
búsqueda semántica, búsqueda léxica y rerank) MUST estar en curso al mismo tiempo: la recuperación
MUST poder empezar y terminar antes de que el analyzer termine, y ninguna de las dos ramas espera a
la otra para empezar. Lo que recibe el usuario —el resultado de `QueryKnowledgeUseCase.execute`,
claves y valores, para los paths `query`, `validate` y `aggregate`— MUST ser identico al del grafo
anterior con los mismos ports. El use case MUST NOT devolver `query_embedding`
(`test_query_use_case_result_never_carries_the_query_embedding`). Si cualquiera de las dos ramas
falla, la invocacion MUST fallar con **la misma clase de excepcion** que esa rama lanzo (así
`LLMError` y `EmbeddingAdapterError` siguen llegando a `_service_unavailable_handler` →
mismo HTTP), y la rama hermana MUST cancelarse en vez de seguir corriendo.

(Previously, `paralelo-retrieval-y-conteo-fuentes`: solo el `embedder` corría concurrente con el
analyzer; el `retriever` hacía join sobre ambos y esperaba al analyzer. Lo verificaba
`test_build_graph_retriever_waits_for_both_query_analyzer_and_embedder`, que se borra: afirma
justo el comportamiento que este cambio elimina.)

#### Scenario: los dos nodos de entrada estan en curso a la vez

- **GIVEN** un `LLMPort` falso cuyo `generate_tool` espera un `asyncio.Event` que solo el `embed` falso setea, y un `embed` falso que espera otro evento que solo `generate_tool` setea
- **WHEN** `await asyncio.wait_for(graph.ainvoke(state), timeout=2)`
- **THEN** la invocacion termina sin `TimeoutError` (en serie seria un deadlock)
- _Verificacion pytest:_ `test_build_graph_runs_query_analyzer_and_embedder_concurrently` — test EXISTENTE, sin cambios

#### Scenario: la recuperación completa corre mientras el analyzer sigue en curso

- **GIVEN** un `generate_tool` falso que espera un `asyncio.Event` que solo setean, juntos, el `semantic_search` y el `lexical_search` falsos al ser llamados
- **WHEN** `await asyncio.wait_for(graph.ainvoke(state), timeout=2)`
- **THEN** la invocacion termina sin `TimeoutError` y con la respuesta normal del path `query`
- _Verificacion pytest:_ `test_build_graph_retrieval_runs_while_the_analyzer_is_in_flight`. Con la topología del brief (embedder→retriever→reranker como nodos separados) es un deadlock: es el RED

#### Scenario: una falla en una rama se propaga con su clase

- **GIVEN** el `embed` falso lanza una excepcion de clase local del test y, en otra parametrización, `generate_tool` lanza `LLMUnavailableError`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** se propaga esa misma clase de excepcion
- _Verificacion pytest:_ `test_build_graph_propagates_the_failing_branch_error` — test EXISTENTE, sin cambios

#### Scenario: la falla de una rama cancela a la hermana

- **GIVEN** una rama que falla y la otra bloqueada en un `asyncio.Event` que nunca se setea y que registra si recibió `CancelledError` (dos parametrizaciones: falla el `embed` / falla `generate_tool`)
- **WHEN** `await asyncio.wait_for(graph.ainvoke(state), timeout=2)`
- **THEN** se propaga la excepción de la rama que falló, sin `TimeoutError`, y la rama bloqueada registró `CancelledError`
- _Verificacion pytest:_ `test_build_graph_cancels_the_sibling_branch_when_one_fails`

#### Scenario: las respuestas no cambian

- **GIVEN** los fakes de los tests existentes de los paths query, validate, aggregate-tabular y aggregate-no-tabular
- **WHEN** se corren contra el grafo nuevo
- **THEN** pasan sin editar sus aserciones de resultado
- _Verificacion pytest:_ `test_build_graph_ainvoke_query_path_returns_answer`, `test_build_graph_ainvoke_validate_path_returns_is_valid`, `test_build_graph_aggregate_over_tabular_source_declines`, `test_build_graph_aggregate_over_non_tabular_source_proceeds_to_generator`, `test_build_graph_aggregate_guard_disabled_bypasses_guard_entirely` — tests EXISTENTES, sin cambios en sus aserciones

---

> **Nota de reconciliacion design-vs-proposal:**
>
> 1. **Firma de `make_validator`**: el design (§5) especifica que `validator` recibe
>    `llm, embedding, retrieval, search` en su factory, pero al mismo tiempo indica que
>    el nodo "reutiliza retriever" (el path del grafo ya paso por retriever+reranker antes
>    de llegar al validator). Esta spec toma la decision de que el nodo `validator` recibe
>    los 4 ports en su factory (como indica el design §6 `make_validator(llm, embedding,
>    retrieval, search)`) por si en el futuro el validator necesita hacer una segunda busqueda
>    de specs especificas, pero en la implementacion inicial MUST usar `state["reranked_chunks"]`
>    provistos por el reranker (no relanza el retrieval). **Gana el design** en la firma; esta
>    spec aclara el comportamiento runtime.
>
> 2. **route_by_intent**: el design (§6) muestra `add_conditional_edges("query_analyzer",
>    route_by_intent, {"query": "retriever", "validate": "retriever"})` — ambos van al
>    retriever. Esta spec lo formaliza: `route_by_intent` siempre retorna `"retriever"`
>    (el ruteo real es `route_after_rerank`). Esto NO contradice el proposal sino que
>    explicita el flujo que el design describe graficamente.
>    **Superado por `query-latency-baseline` (2026-10-06):** `route_by_intent` y su arista
>    condicional se retiraron. `query_analyzer` y `embedder` arrancan desde `START` y el
>    `retriever` hace join sobre ambos (`query-analyzer-y-embedder-corren-concurrentes`); el ruteo
>    real sigue siendo `route_after_rerank`.
>    **Superado a su vez por `paralelo-retrieval-y-conteo-fuentes` (2026-10-07):** embedder,
>    retriever y reranker corren en serie dentro del nodo compuesto `retrieval`, que arranca
>    desde `START` junto al `query_analyzer`; el join sobre ambos es
>    `join_analysis_and_retrieval`, y de él sale `route_after_rerank`.
>
> 3. **`confidence` en el generator**: el proposal (§4) menciona que el generator computa
>    `confidence`. El design (§5) es mas preciso: "confidence ya computado por el reranker
>    (AD-005)". **Gana el design**: el generator NO computa confidence; lo lee del state y
>    lo incluye en el resultado del grafo junto con `answer` y `sources`.
>
> 4. **`generate_tool` como metodo separado en `LLMPort`**: el design (§2) especifica
>    `generate_tool(system, messages, tools, tool_choice) -> dict` como metodo separado del
>    `LLMPort`. Esta spec asume que `LLMPort` tendra ese metodo; si no existe al momento del
>    apply de `rag-graph`, DEBE agregarse al ABC antes de implementar los nodos. El spec de
>    `llm-generation` (B5.1) lo define; esta spec depende de el.
