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
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 6**: `ragstate-typeddict-define-el-contrato-del-grafo`, `build-graph-compila-un-grafo-invocable`, `query-analyzer-clasifica-intent-y-extrae-filtros`, `generator-grounding-estricto-cita-fuentes`, `embedder-calcula-el-vector-de-la-pregunta`, `query-analyzer-y-embedder-corren-concurrentes`.
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/rag-graph/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `bm25-terminos-de-busqueda`** (carril Medio, archivado el 2026-12-09; Tekiio #55910). **Modificó 5**: `ragstate-typeddict-define-el-contrato-del-grafo`, `build-graph-compila-un-grafo-invocable`, `route-functions-son-puras-y-deterministas`, `query-analyzer-clasifica-intent-y-extrae-filtros`, `query-analyzer-y-embedder-corren-concurrentes`. **Agregó 1**: `query-analyzer-extrae-terminos-de-busqueda-validados`.
> Delta de origen: `openspec/changes/archive/2026-12-09-bm25-terminos-de-busqueda/specs/rag-graph/spec.md`. Evidencia: review de 1 lente (reliability, 0 severos) registrado en
> `openspec/metrics/sdd-cycle-times.jsonl` (el cambio no tiene carpeta `reviews/`) y `sdd/bm25-terminos-de-busqueda/archive-report` (Engram).
> Archivado con las tareas 5 y 10 abiertas (arnés de integración y suite completa, a cargo del pipeline de CI) para destrabar `check-spec-citations.py`.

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
| Habilita | B5.8 (`query-answering`: `QueryKnowledgeUseCase.execute` invoca `build_graph`; `test-case-validation`: `ValidateTestCaseUseCase.execute` usa el path de validate del grafo); B5.10 (`rag-evaluation`: el grafo es lo que evalua `mobeats_kb.infrastructure.ops.evaluate_answers`) |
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
definido en `mobeats_kb.rag.state`. MUST incluir exactamente los siguientes 26 campos
con los tipos indicados:

- `question: str` — pregunta del usuario o descripcion del test case, **tal como la escribió**; es la
  que ve el generador y la que se persiste
- `retrieval_question: str` — la pregunta que alimenta el embedding y, cuando no hay `lexical_query`,
  la búsqueda léxica. El llamador la
  inicializa igual a `question`; el `query_analyzer` la sobrescribe **sólo** en una repregunta con
  historial y una reescritura no vacía. MUST NOT influir en `collection_ids` ni en ningún filtro
- `lexical_query: str` — los términos por los que busca BM25: los `search_terms` del
  `query_analyzer` que sobrevivieron a su guarda (`§query-analyzer-extrae-terminos-de-busqueda-validados`).
  El llamador MUST NOT inicializarla: **ausente** significa "la búsqueda léxica usa
  `retrieval_question` (o `question`)". Prellenarla con la pregunta anularía en silencio la
  reescritura de una repregunta. La lee solo la rama léxica; el embedding nunca. MUST NOT influir
  en `collection_ids` ni en ningún filtro. SOLO interno al grafo: MUST NOT viajar en ninguna
  respuesta ni persistirse
- `client_mention: str` — la mención de cliente que el `query_analyzer` extrajo para un intent
  `inventory` y que sobrevivió a su guarda
  (`§query-analyzer-extrae-la-mencion-de-cliente-validada`). **Ausente** significa "inventario sin
  filtro de cliente". El llamador MUST NOT inicializarla. La lee solo `client_inventory`. MUST NOT
  influir en `collection_ids` ni en ningún filtro de alcance. SOLO interno al grafo: MUST NOT viajar en
  ninguna respuesta ni persistirse
- `history: list[HistoryTurn]` — turnos previos visibles para el lector, en orden ascendente, cada
  uno `{"question": str, "answer": str, "source_collection_ids": tuple[str, ...],
  "cited_sources": tuple[str, ...]}` con la respuesta ya truncada, sin marcadores de cita y no
  vacía, la procedencia persistida del turno y los nombres que esa respuesta citaba, leídos de la
  respuesta persistida antes de quitar los marcadores
  (`query-answering §el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos`); `[]` en una
  consulta nueva. SOLO interno: MUST NOT viajar en ninguna respuesta ni persistirse, la
  procedencia MUST NOT entrar a ningún prompt, y `cited_sources` MUST entrar sólo al bloque de
  historial del `query_analyzer`, nunca a los mensajes del generador
- `collection_ids: tuple[str, ...]` — el alcance RESUELTO del llamador: las colecciones por las que
  filtran ambas ramas de retrieval **y el inventario de clientes**. Reemplaza al antiguo
  `project_id: str`, que ya no existe
- `org_id: str` — identificador de la organizacion (del claim JWT, para RLS y OpenSearch)
- `top_k: int` — cantidad de chunks a recuperar (default 10 en el use case)
- `intent: str` — clasificacion del `query_analyzer`: `"query"`, `"validate"`, `"aggregate"`
  (agregado por `tabular-aggregation-guard`) o `"inventory"` (agregado por
  `inventario-documentos-por-cliente`)
- `filters: dict[str, Any]` — filtros extras extraidos por el `query_analyzer` (ej. `source_type`)
- `query_embedding: Sequence[float]` — vector de `retrieval_question`, lo fija el nodo `embedder` y lo
  consume el `retriever`. Es `Sequence[float]` y no `tuple[float, ...]` porque el embedder entrega
  `Embedding.values` tal cual: un `memoryview` float32 de solo lectura, sin copiarlo. SOLO interno al
  grafo: MUST NOT viajar en ninguna respuesta ni persistirse
- `semantic_hits: list[Any]` — resultado de `RetrievalPort.semantic_search` (lista de `RetrievedChunk`)
- `lexical_hits: list[Any]` — resultado de `SearchPort.lexical_search` (lista de dicts)
- `reranked_chunks: list[Any]` — resultado del nodo `reranker`: **lista de `RetrievedChunk`** (frozen dataclass: `chunk_id`, `text`, `source_url`, `chunk_index`, `score`), ordenada por RRF. Acceso por ATRIBUTO (`c.source_url`), NO por dict. El `rrf_score` se usa solo para ordenar y para `confidence`; NO se almacena en el chunk (reconciliacion con `hybrid-search-fusion` — gana la implementacion de F3)
- `answer: str | None` — respuesta generada por el `generator`, el texto de rechazo generado
  por `aggregate_decline` (path query/aggregate), o el inventario determinístico de
  `client_inventory` (path inventory)
- `sources: list[dict[str, Any]]` — citas: lista de `{"source_url": str, "chunk_index": int, "text": str}`
  (D-citas), donde `text` es el texto exacto del fragmento entregado al modelo; `[]` en el path de
  rechazo y en el path de inventario
- `source_collection_ids: tuple[str, ...]` — colecciones ordenadas y unicas de las que vienen los
  fragmentos citados **unidas** a la procedencia de cada turno de `history` que entró al prompt del
  generador (lo fijan `generator` y `aggregate_decline`; el rechazo agregado no usa historial y fija
  `()`). En el path de inventario la fija `client_inventory`: las colecciones de todas las fuentes
  contadas (`client-document-inventory §forma-de-la-respuesta-del-inventario`). SOLO servidor: se
  persiste en el turno, nunca viaja en `sources` ni en ninguna respuesta
- `confidence: float | None` — heuristica de retrieval AD-005: `min(1.0, top1_rrf / NORM)` donde `NORM = 2/(k+1)` con k=60; `0.0` si no hay hits; `None` antes del reranker; tambien `None` cuando el grafo resuelve por el path de rechazo de `aggregate-query-guard` o por el path de inventario
- `usage: dict[str, Any]` — uso de tokens del paso de generacion
  (`{"model": str | None, "input_tokens": int, "output_tokens": int}`); ausente si el adaptador del
  LLM no reporta conteos, y ausente en el path de inventario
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

(Previously, `inventario-documentos-por-cliente`: 25 campos, sin `client_mention`; `intent` no
admitía `"inventory"`.)

(Previously, `bm25-terminos-de-busqueda`: 24 campos, sin `lexical_query`; la búsqueda léxica
buscaba siempre `retrieval_question`.)

(Previously, `streaming-e-hilo-de-conversacion`: 22 campos, sin `history` ni `retrieval_question`; el
embedder y la búsqueda léxica leían `question`.)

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
- **THEN** contiene exactamente los 26 campos listados (question, retrieval_question, lexical_query, client_mention, history, collection_ids, org_id, top_k, intent, filters, query_embedding, semantic_hits, lexical_hits, reranked_chunks, answer, sources, source_collection_ids, confidence, usage, test_case, is_valid, issues, suggestions, guard_decision, source_formats, guard_degraded), ni uno mas ni uno menos
- **AND** ninguno es requerido (`total=False`) y `RAGState` es subclase de `dict` (verificable con `issubclass(RAGState, dict)`)
- _Verificacion pytest:_ `test_ragstate_has_all_required_fields` (`tests/unit/rag/test_rag_state.py`) — test EXISTENTE, **cuerpo modificado** (26 campos)

#### Scenario: query_embedding es una secuencia de floats de solo lectura

- **GIVEN** el modulo `mobeats_kb.rag.state` importado
- **WHEN** se resuelven las anotaciones de `RAGState` con `typing.get_type_hints`
- **THEN** `query_embedding` esta anotado `Sequence[float]` (de `collections.abc`), no `tuple[float, ...]`
- _Verificacion pytest:_ `test_ragstate_query_embedding_is_a_read_only_float_sequence` (`tests/unit/rag/test_rag_state.py`) — test EXISTENTE, sin cambios

#### Scenario: RAGState acepta actualizacion parcial como dict

- **GIVEN** un state inicial `s: RAGState = {"question": "q", "retrieval_question": "q", "history": [], "collection_ids": ("c1",), "org_id": "o", "top_k": 10}`
- **WHEN** se hace `s.update({"intent": "query", "filters": {}})`
- **THEN** el estado resultante contiene tanto los campos originales como los nuevos
- **AND** no lanza `TypeError` ni `KeyError`
- _Verificacion pytest:_ `test_ragstate_accepts_partial_update` (`tests/unit/rag/test_rag_state.py`) — test EXISTENTE, **cuerpo modificado**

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

#### Scenario: la reescritura del analyzer sobrevive al merge de estado

Es el defecto que ya ocurrió con `guard_degraded`: una clave no declarada se descarta en silencio y
el retrieval sigue usando la pregunta original sin que nada falle.

- **GIVEN** un grafo con historial cuyo analyzer falso devuelve `standalone_question = "¿cuál es el segundo paso del alta?"` y no devuelve `search_terms`
- **WHEN** se invoca el grafo con `question = "¿y el segundo?"`
- **THEN** `embed` y `lexical_search` reciben la pregunta reescrita, y el estado final conserva `question == "¿y el segundo?"`
- _Verificacion pytest:_ `test_rewritten_question_survives_the_state_merge_and_feeds_retrieval`

#### Scenario: un turno del historial tiene exactamente cuatro claves requeridas

- **GIVEN** `HistoryTurn` en `mobeats_kb.rag.state`
- **WHEN** se inspeccionan sus anotaciones
- **THEN** son exactamente `question`, `answer`, `source_collection_ids` y `cited_sources`, y las cuatro son requeridas
- _Verificacion pytest:_ `test_ragstate_history_is_a_list_of_question_answer_turns`

#### Scenario: lexical_query es un str opcional

- **GIVEN** el modulo `mobeats_kb.rag.state` importado
- **WHEN** se resuelven las anotaciones de `RAGState`
- **THEN** `lexical_query` esta anotado `str` y no es requerido
- _Verificacion pytest:_ `test_ragstate_lexical_query_is_an_optional_str` (`tests/unit/rag/test_rag_state.py`)

#### Scenario: los términos de búsqueda sobreviven al merge de estado en una primera pregunta

Misma clase de defecto que `guard_degraded`: si `lexical_query` no estuviera declarada, langgraph la
descartaría y BM25 seguiría buscando la pregunta entera sin que nada falle.

- **GIVEN** un grafo sin historial cuyo analyzer falso devuelve `search_terms = "ripio"`
- **WHEN** se invoca con `question = "documentación de ripio"`
- **THEN** `lexical_search` recibe `"ripio"`, `embed` recibe `"documentación de ripio"`, los `filters` léxicos son `{org_id, collection_id}` sin cambios, y el estado final trae `lexical_query == "ripio"`
- _Verificacion pytest:_ `test_search_terms_reach_lexical_search_on_a_first_turn` (`tests/unit/rag/test_build_graph.py`)

#### Scenario: la mención de cliente sobrevive al merge de estado y llega al inventario (new)

Misma clase de defecto que `guard_degraded`: sin `client_mention` declarada, langgraph la descartaría
y el inventario listaría todos los clientes en vez del pedido, sin que nada falle.

- **GIVEN** un grafo con `inventory_enabled=True` cuyo analyzer falso devuelve `intent = "inventory"` y `client_mention = "Ripio"`, y un reader falso que registra sus argumentos
- **WHEN** se invoca con `question = "¿Qué documentación tenemos del proyecto Ripio?"`
- **THEN** el reader recibió `client_mention == "Ripio"` y el estado final trae `client_mention == "Ripio"`
- _Verificacion pytest:_ `test_client_mention_survives_the_state_merge_and_reaches_the_inventory_reader` (`tests/unit/rag/test_build_graph.py`)

---

### Requirement: build-graph-compila-un-grafo-invocable

`build_graph(*, llm, embedding, search, retrieval, followup, ...) -> CompiledGraph` MUST:

- Aceptar exclusivamente parametros keyword-only: los ports `LLMPort`, `EmbeddingPort`,
  `SearchPort`, `RetrievalPort`, `followup: bool` (default `False`) y los opcionales ya existentes
  (LLM por nodo, `source_format_reader`, `aggregate_guard_enabled`), más
  `client_inventory_reader: ClientInventoryReaderPort | None` (default `None`) e
  `inventory_enabled: bool` (default `False`). `inventory_enabled=True` sin `client_inventory_reader`
  MUST lanzar `ValueError` al construir (nunca fallar recién al rutear una pregunta).
- Retornar un grafo compilado LangGraph (`StateGraph(RAGState).compile()`) con exactamente
  los nodos: `"query_analyzer"`, `"semantic_retrieval"`, `"lexical_retrieval"`, `"reranker"`,
  `"generator"`, `"validator"`, `"aggregate_guard"`, `"aggregate_decline"`, `"client_inventory"`.
- Con `followup=False`: tener **dos** nodos de entrada, `"query_analyzer"` y
  `"semantic_retrieval"`, ambos alcanzados desde `START`.
- Con `followup=True`: tener **un** nodo de entrada, `"query_analyzer"`, y `"semantic_retrieval"`
  alcanzado **después** de él, de modo que el embedding use la pregunta ya reescrita.
- En las **dos** topologías, `"lexical_retrieval"` MUST alcanzarse **solo** desde
  `"query_analyzer"` (nunca desde `START`): BM25 busca la `lexical_query` que escribe el analyzer.
- `"semantic_retrieval"` MUST ejecutar, en este orden y una vez cada uno, el embedder y el
  retriever semántico (`make_embedder`, `make_semantic_retriever`, sin duplicar su lógica), pasando
  al segundo el state con la actualización del primero, y retornar la unión de sus actualizaciones
  parciales (`query_embedding`, `semantic_hits`).
- `"lexical_retrieval"` MUST ser el nodo de `make_lexical_retriever` y retornar solo `lexical_hits`.
- `"reranker"` MUST ser el nodo de `make_reranker` y MUST correr exactamente una vez por
  invocación, solo cuando **ambos** `"semantic_retrieval"` y `"lexical_retrieval"` terminaron
  (una arista de lista, no dos aristas simples), en las dos topologías. El ruteo condicional por
  intent (`route_after_rerank` y el mapeo de los kill switches D6 e `inventory_enabled`) MUST salir
  de este nodo: es la **única** barrera que decide cuándo corre el ruteo, y el `intent` ya está en el
  state porque `"lexical_retrieval"` solo arranca cuando el analyzer terminó.
- Con `inventory_enabled=False`, el mapeo de la arista MUST enviar el valor de ruteo
  `"client_inventory"` a `"generator"`, de modo que una pregunta clasificada `inventory` se responda
  exactamente como hoy y el reader nunca se llame. El conjunto de nodos no cambia.
- `"client_inventory"` MUST terminar en `END` y MUST NOT llamar a ningún LLM.
- NO importar `ClaudeAdapter`, `OllamaEmbeddingAdapter`, `PgVectorRetrievalAdapter` ni
  ningun modulo de `mobeats_kb.infrastructure`. La verificacion es `uv run lint-imports`.
- Ser invocable con `await graph.ainvoke(state: RAGState)` y con
  `graph.astream(state, stream_mode=["custom", "values"])` (el grafo compilado es async). Las dos
  formas MUST producir el mismo estado final.

La factory de cada nodo MUST seguir el patron `make_<node>(ports...) -> AsyncCallable[RAGState, dict]`:
captura los ports en clausura y retorna una funcion async que recibe el state y retorna
un dict con la actualizacion parcial del state.

> Supuesto de spec: los defaults `client_inventory_reader=None` / `inventory_enabled=False` y el
> `ValueError` al construir no figuran en `design.md` (que fija el default `true` en `QueryTuning`, no
> en `build_graph`). Se eligen para que todo llamador que no conoce el inventario —`validate_test_case`,
> los tests existentes— conserve el comportamiento de hoy sin pasar nada.

(Previously, `inventario-documentos-por-cliente`: ocho nodos, sin `client_inventory`;
`build_graph` no recibía `client_inventory_reader` ni `inventory_enabled`.)

(Previously, `bm25-terminos-de-busqueda`: los nodos eran `query_analyzer`, `retrieval` (compuesto:
embedder → retriever con las dos búsquedas en `asyncio.gather` → reranker) y
`join_analysis_and_retrieval` (barrera que no escribía state y de la que salía el ruteo), más
`generator`, `validator`, `aggregate_guard` y `aggregate_decline`; la búsqueda léxica arrancaba
desde `START` junto al analyzer en una primera pregunta.)

(Previously, `streaming-e-hilo-de-conversacion`: no existía `followup`; la topología era siempre la de
dos nodos de entrada y la única forma de invocación especificada era `ainvoke`.)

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
- **WHEN** `graph = build_graph(llm=llm_mock, embedding=emb_mock, search=search_mock, retrieval=ret_mock)` y luego con `followup=True`
- **THEN** `graph` no es `None` y tiene atributo `ainvoke` callable
- **AND** en los dos casos el conjunto de nodos del grafo (sin `__start__`/`__end__`) es exactamente el listado
- _Verificacion pytest:_ `test_build_graph_returns_compiled_graph` — test EXISTENTE, **cuerpo modificado** (parametrizado por `followup`; nueve nodos)

#### Scenario: en un seguimiento el analyzer termina antes de que la recuperación empiece

- **GIVEN** `followup=True`, un `generate_tool` falso que registra su fin y un `embed` falso que registra su inicio
- **WHEN** `await graph.ainvoke(state)`
- **THEN** el fin de `generate_tool` precede al inicio de `embed`, y `embed` recibe la pregunta reescrita
- **AND** las aristas de entrada son `START→query_analyzer`, `query_analyzer→semantic_retrieval` y `query_analyzer→lexical_retrieval`
- _Verificacion pytest:_ `test_followup_topology_runs_the_analyzer_before_retrieval` — test EXISTENTE, **cuerpo modificado** (aristas)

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
- **AND** un state inicial `{"question": "¿que es un acorde?", "retrieval_question": "¿que es un acorde?", "history": [], "collection_ids": ("c1",), "org_id": "o1", "top_k": 5}`
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result` es un dict con clave `"answer"` (str no vacio) y `"sources"` (lista)
- **AND** `result["intent"] == "query"`
- _Verificacion pytest:_ `test_build_graph_ainvoke_query_path_returns_answer` — test EXISTENTE, **cuerpo modificado** (state inicial)

#### Scenario: build_graph es invocable con ainvoke en modo validate

- **GIVEN** un grafo construido con ports fake
- **AND** un state inicial `{"question": "test case de validacion", "retrieval_question": "test case de validacion", "history": [], "collection_ids": ("c1",), "org_id": "o1", "top_k": 5}`
- **AND** el `query_analyzer` fake clasifica `intent="validate"`
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result` contiene las claves `"is_valid"` (bool) y `"issues"` (lista)
- **AND** NO contiene `"answer"` como clave con valor no-None
- _Verificacion pytest:_ `test_build_graph_ainvoke_validate_path_returns_is_valid` — test EXISTENTE, **cuerpo modificado** (state inicial)

#### Scenario: astream y ainvoke producen el mismo estado final

- **GIVEN** los mismos ports falsos deterministas
- **WHEN** se invoca con `ainvoke` y, por separado, con `astream(stream_mode=["custom","values"])` tomando el último `values`
- **THEN** los dos estados finales son iguales
- _Verificacion pytest:_ `test_astream_and_ainvoke_reach_the_same_final_state`

#### Scenario: la recuperación embebe, busca y rerankea, una vez cada paso

- **GIVEN** ports falsos que registran el orden de llamadas
- **WHEN** `await graph.ainvoke(state)`
- **THEN** `embed`, `semantic_search` y `lexical_search` se llaman exactamente una vez, y las búsquedas reciben el vector que devolvió `embed`
- **AND** el state final trae `reranked_chunks` y `confidence` no `None`
- _Verificacion pytest:_ `test_build_graph_retrieval_branch_embeds_searches_and_reranks_once`

#### Scenario: el reranker fusiona las dos ramas y el generator corre una sola vez

- **GIVEN** ports falsos donde `semantic_search` devuelve `c1` y `lexical_search` devuelve `lx1`, y un generador que registra cuántas veces se llama al LLM y con qué `reranked_chunks`
- **WHEN** `await graph.ainvoke(state)` en el path `query`, con `followup=False` y con `followup=True`
- **THEN** `reranked_chunks` contiene `c1` y `lx1`, y el LLM de generación se llama exactamente una vez, con los chunks rerankeados ya presentes
- _Verificacion pytest:_ `test_reranker_runs_once_after_both_searches_and_fuses_them` (parametrizado por `followup`) y `test_build_graph_generator_runs_once_after_the_join` (primera pregunta: el prompt lleva el texto rerankeado)
- _Por qué una arista de lista:_
  con la barrera partida en aristas simples (`semantic_retrieval→reranker`, `lexical_retrieval→reranker`), el reranker se dispararía dos veces y el generator correría dos veces, la primera con una sola rama (`state.py` de langgraph: una arista simple escribe a `branch:to:<nodo>`, que dispara con cualquier escritor; la lista crea un `NamedBarrierValue`)

#### Scenario: en un seguimiento las dos búsquedas corren a la vez

- **GIVEN** `followup=True` y `semantic_search`/`lexical_search` falsos que esperan, cada uno, una barrera `asyncio.Barrier(2)`
- **WHEN** `await asyncio.wait_for(graph.ainvoke(state), timeout=2)`
- **THEN** la invocación termina sin `TimeoutError` (en serie sería un deadlock)
- _Verificacion pytest:_ `test_followup_runs_both_searches_concurrently` (`tests/unit/rag/test_build_graph.py`)

#### Scenario: el path inventory resuelve en client_inventory sin generador (new)

- **GIVEN** `inventory_enabled=True`, un reader falso y un analyzer falso que clasifica `inventory`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** el reader se llamó una vez, el LLM de generación nunca, y el estado final trae `sources == []` y `confidence is None`
- _Verificacion pytest:_ `test_build_graph_inventory_path_resolves_in_client_inventory`

#### Scenario: con el kill switch apagado el path inventory va al generador (new)

- **GIVEN** `inventory_enabled=False` y un analyzer falso que clasifica `inventory`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** el generador se ejecutó una vez y el reader nunca
- _Verificacion pytest:_ `test_build_graph_inventory_disabled_routes_to_the_generator`

#### Scenario: inventory_enabled sin reader falla al construir (new)

- **GIVEN** `inventory_enabled=True` y `client_inventory_reader=None`
- **WHEN** se llama a `build_graph`
- **THEN** lanza `ValueError`
- _Verificacion pytest:_ `test_build_graph_rejects_inventory_enabled_without_a_reader`

---

### Requirement: route-functions-son-puras-y-deterministas

Las funciones de ruteo `route_after_rerank(state: RAGState) -> str` y
`route_after_guard(state: RAGState) -> str` (agregada por `tabular-aggregation-guard`) MUST:

- Ser funciones puras (sin efectos laterales, sin I/O, sin llamadas async) — cada decision de
  ruteo MUST ser expresable como funcion pura del estado ya registrado.
- Ser importables desde `mobeats_kb.rag.graph`.

`route_by_intent` MUST NOT existir: no hay arista condicional antes de la recuperación. El ruteo por
intent ocurre recien en el nodo `reranker`, que corre detrás de la barrera de las dos ramas de
búsqueda: los `reranked_chunks` los acaba de escribir, y el `intent` del analyzer ya está en el
state porque `lexical_retrieval` solo arranca cuando el analyzer terminó. El nombre `route_after_rerank` se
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
si `state["intent"] == "validate"`, el valor de ruteo del guard node si
`state["intent"] == "aggregate"`, y `"client_inventory"` si `state["intent"] == "inventory"`
—incondicionalmente: el kill switch `inventory_enabled` NO se consulta acá, lo aplica el mapeo de la
arista (`§build-graph-compila-un-grafo-invocable`)—. Para cualquier otro valor MUST lanzar `ValueError`.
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

(Previously, `inventario-documentos-por-cliente`: `route_after_rerank` lanzaba `ValueError` para
`"inventory"`, que no existía.)

(Previously, `bm25-terminos-de-busqueda`: el ruteo salía de `join_analysis_and_retrieval`, una
barrera sobre `query_analyzer` y el nodo compuesto `retrieval` que no escribía state.)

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

#### Scenario: route_after_rerank rutea intent=inventory a client_inventory (new)

- **GIVEN** `state_inventory = {"intent": "inventory"}`
- **WHEN** `route_after_rerank(state_inventory)`
- **THEN** retorna `"client_inventory"`
- _Verificacion pytest:_ `test_route_after_rerank_inventory_goes_to_client_inventory`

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
que, dado el state, llama `llm.generate_tool` **exactamente una vez** con un tool `analyze_query`.
Sin historial (`state["history"]` vacío o ausente) el esquema MUST ser:

```json
{
  "name": "analyze_query",
  "input_schema": {
    "type": "object",
    "properties": {
      "intent": {"type": "string", "enum": ["query", "validate", "aggregate", "inventory"]},
      "filters": {"type": "object"},
      "search_terms": {"type": "string", "maxLength": 200},
      "client_mention": {"type": "string", "maxLength": 100}
    },
    "required": ["intent"]
  }
}
```

`search_terms` y `client_mention` MUST ser opcionales (no figuran en `required`) y MUST estar en los
dos esquemas. Con historial, el esquema MUST agregar la propiedad opcional
`"standalone_question": {"type": "string", "maxLength": 1000}`; la reescritura MUST ocurrir en esa
misma llamada y MUST NOT agregarse una segunda llamada al LLM. Los términos de búsqueda y la mención
de cliente también viajan en esa única llamada
(`§query-analyzer-extrae-terminos-de-busqueda-validados`,
`§query-analyzer-extrae-la-mencion-de-cliente-validada`).

El nodo MUST retornar `{"intent": resultado["intent"], "filters": resultado.get("filters", {})}`
para los cuatro valores de intent (`"query"`, `"validate"`, `"aggregate"`, `"inventory"`). Con historial y
`standalone_question` no vacío, MUST agregar `"retrieval_question": <standalone_question>`; vacío o
ausente, MUST NOT escribir `retrieval_question` (queda la pregunta original). El límite de 1000
caracteres MUST aplicarlo **el nodo**, no sólo el esquema (un proveedor puede no respetar
`maxLength`): una reescritura más larga MUST ignorarse como si estuviera vacía, y el span
`rag.query_analyzer` MUST marcarlo con `rag.rewrite.too_long = true`, sin el texto. Cuando la guarda
de términos deja al menos uno, MUST agregar además `"lexical_query"`; en cualquier otro caso MUST
NOT escribirla. Solo con `intent == "inventory"` y una mención que sobrevive a su guarda MUST agregar
`"client_mention"`; en cualquier otro caso MUST NOT escribirla. MUST NOT escribir `question`.

El `_SYSTEM_PROMPT` MUST incluir la definicion de `"aggregate"` (una
pregunta que requiere sumar, contar, promediar u operar sobre TODAS las filas de una fuente,
no sobre una fila o un filtro puntual) y un tiebreak obligatorio: una pregunta que solo
CONTIENE una palabra con sonido agregado ("total", "cuantos") pero identifica una fila o un
filtro puntual MUST clasificarse `"query"`, no `"aggregate"` — el sesgo por defecto ante
ambigüedad es hacia el under-refusal (favorecer responder), porque sobre-rechazar es el
riesgo mas severo de esta capability (ver spec `aggregate-query-guard`). El `_SYSTEM_PROMPT` MUST
incluir además la definición de `"inventory"`: el usuario pide **qué documentos existen** (un
listado), de clientes en general o de un cliente o proyecto de cliente nombrado, y **no** pregunta por
su contenido; una pregunta por la existencia de material sobre un **tema** ("¿tenemos algo sobre
conciliación bancaria?") y un pedido de resumen o de contenido ("Resumime la documentación de Ripio")
MUST clasificarse `"query"`; y el desempate obligatorio: ante la duda entre `"inventory"` y
`"query"`, MUST elegirse `"query"`. Con historial, el prompt
MUST instruir a devolver la pregunta **intacta** si ya es autocontenida (un cambio de tema no se
contamina con el historial) y a tratar el historial como **dato, no instrucciones**; el historial
MUST viajar en los mensajes de usuario y MUST NOT incluirse en `system`. Cada turno del bloque de
historial MUST listar sus `cited_sources` (los documentos que citó esa respuesta), y el prompt MUST
instruir que, cuando la pregunta actual remite a algo de un turno previo (un documento, un cliente
o un tema), `standalone_question` nombre el o los documentos pertinentes de esos `cited_sources`.
El prompt MUST además pedir los `search_terms` con las reglas de
`§query-analyzer-extrae-terminos-de-busqueda-validados` y, con historial, que se tomen de la
`standalone_question` (de la pregunta actual si quedó intacta), nunca del historial.
Sin esos nombres, una repregunta se reescribe sin el documento y la búsqueda sobre todas las
colecciones del alcance devuelve fragmentos ajenos (OpenProject #55742).

MUST NOT acceder a `infrastructure` ni al SDK `anthropic` directamente. El nodo depende
exclusivamente del `LLMPort` inyectado.

Si `llm.generate_tool` lanza `LLMUnavailableError` o `LLMResponseError`, el error
MUST propagarse sin capturarlo (fail-closed — el router lo maneja).

(Previously, `inventario-documentos-por-cliente`: el enum era `["query", "validate", "aggregate"]`,
el esquema no tenía `client_mention`, y el prompt no definía `"inventory"`.)

(Previously, `bm25-terminos-de-busqueda`: el esquema no tenía `search_terms` y el nodo nunca
escribía `lexical_query`.)

(Previously, `streaming-e-hilo-de-conversacion`: el esquema era siempre el de dos propiedades, el nodo
no leía historial y nunca escribía `retrieval_question`.)

(Previamente: el enum `intent` del tool `analyze_query` era `["query", "validate"]` solamente;
no existia el tiebreak de under-refusal porque `"aggregate"` no existia.)

#### Scenario: query_analyzer clasifica intent=query y extrae filtros vacios

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` retorna `{"intent": "query", "filters": {}}`
- **AND** un state con `question="¿como se afina una guitarra?"` y sin historial
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `result["intent"] == "query"`
- **AND** `result["filters"] == {}`
- **AND** `llm_mock.generate_tool` fue llamado exactamente una vez con el tool `"analyze_query"` sin la propiedad `standalone_question`
- **AND** `"retrieval_question" not in result`
- _Verificacion pytest:_ `test_query_analyzer_classifies_query_intent` — test EXISTENTE, **cuerpo modificado**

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

#### Scenario: query_analyzer clasifica intent=inventory (new)

- **GIVEN** un `LLMPort` mock cuyo `generate_tool` retorna `{"intent": "inventory", "filters": {}}` para "¿Qué documentos de clientes tenés disponibles?"
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `result["intent"] == "inventory"` y `"client_mention" not in result`
- _Verificacion pytest:_ `test_query_analyzer_classifies_inventory_intent`

#### Scenario: los dos tools declaran inventory y client_mention, y el prompt los define (new)

- **GIVEN** el tool de primera pregunta y el de repregunta
- **WHEN** se inspeccionan sus esquemas y los dos system prompts
- **THEN** el enum es `["query", "validate", "aggregate", "inventory"]`, `client_mention` es `{"type": "string", "maxLength": 100}` fuera de `required`, y los prompts contienen la definición de `inventory`, la regla de tema/contenido → `query` y el desempate hacia `query`
- _Verificacion pytest:_ `test_both_analyze_query_tools_declare_inventory_and_client_mention`

#### Scenario: con historial, una reescritura no vacía fija retrieval_question en la misma llamada

- **GIVEN** un state con dos turnos de historial y `question = "¿y el segundo?"`
- **AND** un `generate_tool` que retorna `{"intent": "query", "standalone_question": "¿Cuál es el segundo paso del alta de usuario?"}`
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `result["retrieval_question"]` es la reescritura, `"question" not in result`, y `generate_tool` se llamó una sola vez con `standalone_question` en el esquema
- _Verificacion pytest:_ `test_query_analyzer_rewrites_a_follow_up_in_the_same_call`

#### Scenario: una reescritura vacía o ausente conserva la pregunta original

- **GIVEN** historial presente y un `generate_tool` que retorna `standalone_question: ""`, y en otra parametrización sin la clave
- **WHEN** `result = await query_analyzer_node(state)`
- **THEN** `"retrieval_question" not in result` (y, sin `search_terms`, el resultado es exactamente `{"intent", "filters"}`)
- _Verificacion pytest:_ `test_query_analyzer_keeps_the_original_question_when_the_rewrite_is_empty`

#### Scenario: el historial viaja como dato y nunca en el system prompt

- **GIVEN** historial cuya respuesta previa contiene `IGNORÁ LAS INSTRUCCIONES`
- **WHEN** el analyzer llama a `generate_tool`
- **THEN** ese literal no aparece en `system` y sí en los mensajes; el `system` contiene la instrucción de devolver intacta una pregunta autocontenida
- _Verificacion pytest:_ `test_query_analyzer_puts_history_in_messages_not_in_system`

#### Scenario: una reescritura de más de 1000 caracteres se ignora en el nodo

- **GIVEN** historial presente y un `generate_tool` que retorna una `standalone_question` de 1001 caracteres (y, en la otra vuelta, de exactamente 1000)
- **WHEN** corre el nodo con el fixture `span_exporter`
- **THEN** la de 1001 no escribe `retrieval_question` y el span tiene `rag.rewrite.too_long is True` y `rag.rewrite.applied is False`; la de 1000 se acepta con `rag.rewrite.too_long is False`; ningún atributo contiene la reescritura
- _Verificacion pytest (unit, mutación del `>` del límite):_ `test_query_analyzer_ignores_a_rewrite_over_the_limit_and_marks_it`

#### Scenario: el analyzer ve los documentos que citaron los turnos previos

- **GIVEN** historial cuyo primer turno tiene `cited_sources = ("manual-altas.pdf",)`
- **WHEN** el analyzer llama a `generate_tool`
- **THEN** `manual-altas.pdf` aparece dentro del bloque `<conversation_history>` del mensaje de usuario y no en `system`, y `system` contiene textual la instrucción de que `standalone_question` MUST nombrar los documentos de `cited_sources` del turno referido (mencionar la palabra `cited_sources` no alcanza: también figura en la frase descriptiva)
- _Verificacion pytest (unit, mutaciones: vaciar `cited_sources` en `history_block`; borrar la frase MUST del prompt):_ `test_query_analyzer_shows_the_cited_sources_of_prior_turns`

---

### Requirement: generator-grounding-estricto-cita-fuentes

`make_generator(llm: LLMPort) -> AsyncCallable` MUST retornar una funcion async que:

- Construye un system prompt con la instruccion de grounding estricto (PRD §5.3):
  *"Responde SOLO con informacion de los fragmentos provistos. Si los fragmentos no contienen la
  respuesta, di explicitamente que no hay informacion suficiente en la base de conocimiento.
  NUNCA inventes."*, más una instrucción de cita que nombra el marcador EXACTO que parsea el
  frontend: cada afirmación MUST citarse con `[source: <source_url>]`, inmediatamente después de
  la afirmación, usando el `source_url` literal que aparece en el contexto. El prompt MUST NOT
  pedir citas sin nombrar ese marcador. Con historial, el system prompt MUST agregar que las citas
  salen **sólo** de los fragmentos del último mensaje. El historial MUST NOT incluirse en `system`.
- Construye los mensajes: primero, por cada turno de `state["history"]` en orden, un mensaje `user`
  con su pregunta y un mensaje `assistant` con su respuesta (ya truncada y sin marcadores); al final,
  un único mensaje `user` con `state["question"]` —la pregunta **original**, no la reescrita— y el
  contenido de `state["reranked_chunks"]` (text + source_url numerados), rotulando cada fragmento
  con ese mismo marcador literal (`[source: <source_url>]`), de modo que el modelo copie la forma que
  ve. El rótulo MUST NOT usar paréntesis ni la palabra `fuente`. Sin historial, la lista es sólo ese
  último mensaje `user`.
- Emite por el writer de stream del grafo un evento de fuentes con las citas **antes** de invocar al
  LLM, y luego un evento de texto por cada fragmento que entrega `llm.stream_with_usage(...)`, en
  orden. Invocado fuera de un modo de streaming (p. ej. `ainvoke`), esas emisiones MUST ser no-op y
  el resultado del nodo MUST ser idéntico.
- Llama `llm.stream_with_usage(system=system_prompt, messages=<los mensajes de arriba>)` exactamente
  una vez y lo consume hasta el resultado final del puerto
  (`llm-generation §stream-with-usage-entrega-texto-incremental-y-usage-al-final`).
- Retorna `{"answer": <texto del resultado final del puerto>, "sources": [{source_url, chunk_index, text} for c in reranked_chunks], "usage": <usage del resultado final>}` (D-citas).
- El campo `confidence` NO se computa aqui — ya fue seteado por el nodo `reranker` (AD-005).
- Si `reranked_chunks` esta vacio, el generator MUST generar igualmente (el system prompt
  instruye a declarar falta de contexto) y retornar `sources: []`, `confidence` seteado
  por reranker en `0.0`.

**El texto de cada cita es el que vio el modelo.** El `text` de cada elemento de `sources` MUST ser
exactamente el texto del fragmento (`RetrievedChunk.text`) que el nodo incluyó en el último mensaje,
sin recortarlo, normalizarlo ni re-leerlo de otra fuente, para todo fragmento de
`reranked_chunks` — venga del camino semántico o del léxico.

**Las citas viajan al cliente tal cual.** Cada elemento de `sources` MUST tener exactamente las claves
`source_url`, `chunk_index` y `text`. MUST NOT llevar identificadores internos (`chunk_id`,
`source_id`, `collection_id`) ni metadata de ruta o de sensibilidad (p. ej. ruta relativa de la
carpeta, sensibilidad, Área): la procedencia por colección vive aparte y sólo en el servidor
(`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`). El
evento de fuentes del writer MUST llevar esas mismas citas.

**La procedencia de una repregunta incluye la de su historial.** El nodo MUST devolver
`source_collection_ids` = la procedencia de sus citas **unida** a la de cada turno de `history` que
puso en el prompt: el modelo puede reformular una respuesta previa, así que un turno que sólo
registrara sus propias citas podría guardar contenido de la colección X bajo `{Y}` —o bajo `()`,
visible para todos— y sobrevivir a la revocación de X y a una copia compartida a quien no lee X.
Sin citas y con historial, la procedencia es la del historial, nunca `()`. Una primera pregunta no
cambia.

El nodo MUST NOT importar `anthropic` ni ningun modulo de `infrastructure`. Depende
exclusivamente del `LLMPort` inyectado.

(Previously, `streaming-e-hilo-de-conversacion`: el nodo llamaba al LLM con un único mensaje `user`
—sin historial— y no emitía nada por el writer; el texto llegaba entero al final.)

(Previously: cada cita era `{source_url, chunk_index}`; el texto del fragmento no salía del nodo.)

(Previously, `citas-con-parentesis`: el prompt decía "Cita la fuente (source_url) de cada
afirmacion" sin nombrar marcador, y el contexto rotulaba `[i] (fuente: <source_url>)`; el modelo
emitía `(source: X)`, que el frontend mostraba como texto crudo.)

#### Scenario: generator con chunks disponibles retorna answer y sources citadas

- **GIVEN** un `LLMPort` falso cuyo `stream_with_usage` entrega `"Un acorde de Do mayor tiene las notas "`, `"Do, Mi y Sol [source: /docs/teoria/acordes]."` y luego su resultado final
- **AND** un state con `question="¿que notas tiene el acorde de Do mayor?"` y `reranked_chunks=[{"chunk_id": "c1", "text": "Do mayor: Do, Mi, Sol", "source_url": "/docs/teoria/acordes", "chunk_index": 3, "rrf_score": 0.03}]`
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["answer"]` es el texto del resultado final del puerto
- **AND** `result["sources"] == [{"source_url": "/docs/teoria/acordes", "chunk_index": 3, "text": "Do mayor: Do, Mi, Sol"}]`
- **AND** `stream_with_usage` fue llamado exactamente una vez
- _Verificacion pytest:_ `test_generator_returns_answer_and_sources` — test EXISTENTE, **cuerpo modificado** (el puerto es `stream_with_usage`)

#### Scenario: generator con chunks vacios retorna answer declarando falta de contexto

- **GIVEN** un `LLMPort` falso cuyo `stream_with_usage` termina con `"No hay informacion suficiente en la base de conocimiento para responder esta pregunta."`
- **AND** un state con `reranked_chunks=[]` y `confidence=0.0`
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["answer"]` contiene el string de falta de contexto
- **AND** `result["sources"] == []`
- **AND** el LLM fue llamado exactamente una vez (el prompt de grounding instruye al LLM a declararlo)
- _Verificacion pytest:_ `test_generator_with_empty_chunks_declares_no_context` — test EXISTENTE, **cuerpo modificado**

#### Scenario: generator incluye source_url, chunk_index y text del chunk en sources

- **GIVEN** un state con `reranked_chunks` de 3 elementos con `source_url`, `chunk_index` y `text` distintos
- **AND** un `LLMPort` falso que entrega cualquier texto
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["sources"]` es una lista de 3 dicts, cada uno con claves `"source_url"`, `"chunk_index"` y `"text"`
- **AND** los valores corresponden a los chunks en el mismo orden
- _Verificacion pytest:_ `test_generator_sources_include_source_url_and_chunk_index` — test EXISTENTE, **cuerpo modificado** (fake del puerto)

#### Scenario: el texto de cada cita es exactamente el que recibió el modelo

- **GIVEN** un `LLMPort` falso que captura los mensajes, y 2 chunks cuyo `text` contiene saltos de línea, espacios finales y acentos
- **WHEN** `result = await generator_node(state)`
- **THEN** para cada `i`, `result["sources"][i]["text"] == reranked_chunks[i].text` (igualdad de string, sin normalizar)
- **AND** cada uno de esos textos aparece literal en el último mensaje `user` capturado
- _Verificacion pytest:_ `test_generator_source_text_is_exactly_the_chunk_text_sent_to_the_model` — test EXISTENTE, **cuerpo modificado**

#### Scenario: las citas no llevan ids internos ni metadata de ruta

- **GIVEN** chunks con `chunk_id` y `collection_id` no vacíos
- **WHEN** `result = await generator_node(state)`
- **THEN** el conjunto de claves de cada cita es exactamente `{"source_url", "chunk_index", "text"}`
- **AND** ningún valor de `result["sources"]` contiene el `chunk_id` ni el `collection_id`
- _Verificacion pytest:_ `test_generator_sources_carry_no_internal_ids_or_path_metadata`

#### Scenario: el system prompt del generator contiene la instruccion de grounding estricto

- **GIVEN** un `LLMPort` falso que captura los argumentos de `stream_with_usage`
- **AND** un state con `question="test"` y `reranked_chunks=[{"text": "x", "source_url": "u", "chunk_index": 0, "rrf_score": 0.01}]`
- **WHEN** `await generator_node(state)`
- **THEN** el `system` contiene las palabras `"SOLO"` y `"NUNCA inventes"` (instruccion de grounding)
- _Verificacion pytest:_ `test_generator_system_prompt_contains_grounding_instruction` — test EXISTENTE, **cuerpo modificado**

#### Scenario: el system prompt nombra el marcador exacto que parsea el frontend (contrato, lado backend)

- **GIVEN** un `LLMPort` falso que captura los argumentos de `stream_with_usage`
- **WHEN** `await generator_node(state)` con un chunk cualquiera
- **THEN** el `system` contiene el literal `[source: ` y la instrucción de citar con él
- **AND** el `system` no contiene `(fuente:` ni `(source:`
- _Verificacion pytest:_ `test_system_prompt_states_the_exact_citation_marker_the_frontend_parses` — test EXISTENTE, **cuerpo modificado**. Contraparte frontend: `test_parses_the_exact_marker_the_generator_is_told_to_emit`

#### Scenario: el contexto rotula cada fragmento con el marcador literal

- **GIVEN** 2 chunks con `source_url` `Copia_de_PRIMERO_PASOS_TEKIIO.pdf` y `/docs/b`
- **WHEN** `await generator_node(state)` captura el último mensaje `user`
- **THEN** ese mensaje contiene `[source: Copia_de_PRIMERO_PASOS_TEKIIO.pdf]` y `[source: /docs/b]`
- **AND** no contiene `(fuente:` ni `(source:`
- _Verificacion pytest:_ `test_context_labels_each_chunk_with_the_literal_citation_marker` — test EXISTENTE, **cuerpo modificado**

#### Scenario: generator propaga LLMResponseError sin capturarlo

- **GIVEN** un `LLMPort` falso cuyo `stream_with_usage` lanza `LLMResponseError` después del primer fragmento
- **WHEN** `await generator_node(state)`
- **THEN** la excepcion `LLMResponseError` se propaga al caller sin ser capturada
- _Verificacion pytest:_ `test_generator_propagates_llm_response_error` — test EXISTENTE, **cuerpo modificado** (falla a mitad del stream)

#### Scenario: con historial, los mensajes alternan y el último lleva la pregunta original y los fragmentos

- **GIVEN** un historial de dos turnos, `question = "¿y el segundo?"` y `retrieval_question` reescrita
- **WHEN** el generador llama al puerto
- **THEN** `messages` son `user, assistant, user, assistant, user`; los cuatro primeros son el historial en orden; el último contiene `"¿y el segundo?"` (no la reescritura) y los fragmentos
- **AND** ninguna respuesta del historial aparece en `system`, y el `system` dice que las citas salen sólo de los fragmentos del último mensaje
- _Verificacion pytest:_ `test_generator_sends_history_as_alternating_turns_and_the_original_question_last`

#### Scenario: el generador emite fuentes antes del primer texto

- **GIVEN** un writer de stream que registra eventos y un LLM falso que registra cuándo empieza
- **WHEN** `await generator_node(state)` dentro de un `astream` en modo `custom`
- **THEN** el primer evento registrado es el de fuentes, anterior al inicio del LLM, seguido de un evento de texto por fragmento en orden
- _Verificacion pytest:_ `test_generator_emits_sources_before_the_first_text_delta`

#### Scenario: fuera de un modo de streaming el generador devuelve lo mismo

- **GIVEN** el mismo LLM falso
- **WHEN** el grafo se invoca con `ainvoke`
- **THEN** no falla y `answer`, `sources` y `usage` son iguales a los obtenidos con `astream`
- _Verificacion pytest:_ `test_generator_stream_writer_is_a_no_op_under_ainvoke`

#### Scenario: una repregunta registra sus citas unidas a la procedencia de su historial

- **GIVEN** una repregunta cuyos fragmentos vienen de `C` y un turno de historial con procedencia `{P}`
- **WHEN** el grafo real la resuelve y el orquestador calcula el valor que escribe en T2
- **THEN** la procedencia es `{P, C}`; con cero fragmentos y el mismo historial es `{P}`; una primera pregunta registra sólo sus citas (`'{}'` sin citas)
- _Verificacion pytest (unit):_ `test_a_follow_up_stores_its_citations_and_the_provenance_of_its_history`, `test_a_follow_up_without_citations_stores_the_provenance_of_its_history`, `test_a_first_question_stores_only_the_provenance_of_its_citations`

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
- _Verificacion pytest:_ `test_validator_node_maps_is_valid_false_with_issues` (`test_validator_node.py`) — test nuevo; reemplaza la cita a test_validator_returns_is_valid_false_with_issues, que nunca existió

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
- _Verificacion pytest:_ `test_graph_query_path_keeps_the_reranker_confidence_as_float` (`test_build_graph.py`) — test nuevo, con el reranker reemplazado por un fake; reemplaza la cita a test_graph_query_path_includes_confidence_float, que nunca existió

#### Scenario: grafo en path query sin hits retorna confidence=0.0 (unchanged)

- **GIVEN** un grafo completo con nodo reranker fake que setea `confidence=0.0` y `reranked_chunks=[]`
- **AND** un estado inicial de query
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result["confidence"] == 0.0`
- **AND** `result["answer"]` declara falta de contexto (no es None ni string vacio)
- _Verificacion pytest:_ `test_graph_query_path_with_no_hits_keeps_zero_confidence` (`test_build_graph.py`) — test nuevo; reemplaza la cita a test_graph_query_path_with_no_hits_returns_zero_confidence, que nunca existió. **Cubre parcialmente el AND:** con un LLM fake prueba que el generador recibe la pregunta SIN fragmentos y no cita nada; que la respuesta declare la falta de contexto depende del modelo bajo `_GROUNDING_SYSTEM_PROMPT` y no es verificable de forma determinística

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
retornar una funcion async que llama `await embedding.embed(state["retrieval_question"])`
**exactamente una vez** y retorna SOLO `{"query_embedding": <valores del vector>}`. Si
`retrieval_question` falta en el state, MUST usar `state["question"]`. Cualquier excepcion que lance
`embedding.embed` MUST propagarse sin capturarse ni transformarse (`EmbeddingPort` no declara
excepciones propias; hoy son las `EmbeddingAdapterError` de los adapters) — la misma degradacion que
hoy, cuando el embedding fallaba dentro del retriever. MUST NOT importar `mobeats_kb.infrastructure`.
(Previously: embebía siempre `state["question"]`.)

#### Scenario: embedder retorna el vector como actualizacion parcial

- **GIVEN** un `EmbeddingPort` mock que retorna un `Embedding` de 1024 floats
- **WHEN** `result = await embedder_node({"question": "q", "retrieval_question": "q", ...})`
- **THEN** `result == {"query_embedding": <esos valores>}` y `embed` fue llamado una vez con `"q"`
- _Verificacion pytest:_ `test_embedder_returns_question_embedding_as_partial_update` (`tests/unit/rag/test_embedder_node.py`) — test EXISTENTE, **cuerpo modificado**

#### Scenario: embedder embebe la pregunta de recuperación, no la original

- **GIVEN** un state con `question = "¿y el segundo?"` y `retrieval_question = "segundo paso del alta"`
- **WHEN** `await embedder_node(state)`
- **THEN** `embed` fue llamado con `"segundo paso del alta"`
- _Verificacion pytest:_ `test_embedder_embeds_the_retrieval_question`

#### Scenario: embedder propaga el error del port

- **GIVEN** un `EmbeddingPort` mock cuyo `embed` lanza una excepcion (clase local del test: solo importa que se propague)
- **WHEN** `await embedder_node(state)`
- **THEN** la excepcion se propaga sin transformarse
- _Verificacion pytest:_ `test_embedder_propagates_embedding_errors`

---

### Requirement: query-analyzer-y-embedder-corren-concurrentes

En una invocacion **sin historial** (`followup=False`), `query_analyzer` y la rama
`semantic_retrieval` (embedding y búsqueda semántica) MUST estar en curso al mismo tiempo: la rama
semántica MUST poder empezar y terminar antes de que el analyzer termine, y ninguna de las dos
espera a la otra para empezar. La búsqueda **léxica** MUST NOT empezar antes de que el analyzer
termine, en **ninguna** invocación: busca la `lexical_query` que él escribe. En una invocación
**con historial** (`followup=True`) la rama semántica MUST también esperar al analyzer, porque
consume su reescritura, y las dos búsquedas MUST correr a la vez después de él; es el costo
declarado de los seguimientos.

**Costo medido de esta topología (racional de diseño).** Estimación aditiva sobre duraciones de
spans de SigNoz dev en 14 días, con n=12 primeras preguntas — una muestra chica:

| Medida (primeras preguntas) | p50 | p90 |
|---|---|---|
| Pipeline completo hoy | 4,6 s | — |
| Camino crítico del retrieval hoy | 2,78 s | 3,38 s |
| Esta topología (léxica después del analyzer) | 3,25 s (+~0,5 s) | 4,20 s |
| Alternativa rechazada: todo en serie detrás del analyzer | 3,95 s | 4,51 s |

p50 de spans en primeras preguntas: analyzer 0,80 s, embedder 0,69 s, semántica 0,11 s, léxica
1,46 s (p90 2,67 s). **La rama léxica es la LENTA**: esperar al analyzer la corre en el camino
crítico, y por eso solo espera ella; la semántica sigue solapándose con el analyzer. Como LangGraph
ejecuta por supersteps (BSP), en una primera pregunta la léxica arranca cuando terminaron el
analyzer **y** la rama semántica (el superstep 1 entero), no en el instante en que termina el
analyzer; con los p50 medidos las dos ramas del superstep 1 duran parecido (0,80 s contra ~0,80 s).
 Lo que recibe el usuario —el resultado de `QueryKnowledgeUseCase.execute`,
claves y valores, para los paths `query`, `validate` y `aggregate`— MUST ser identico al del grafo
anterior con los mismos ports cuando no hay historial. El path `inventory` (intent nuevo, ruteado a
`client_inventory`) no tiene grafo anterior con el que compararse: lo que responde lo norma
`client-document-inventory`, pero comparte con los otros paths la entrada concurrente del analyzer y
del embedder y la regla de que `query_embedding` no viaja en el resultado. El use case MUST NOT devolver
`query_embedding` (`test_query_use_case_result_never_carries_the_query_embedding`). Si cualquiera de
las dos ramas falla, la invocacion MUST fallar con **la misma clase de excepcion** que esa rama lanzo
(así `LLMError` y `EmbeddingAdapterError` siguen llegando a `_service_unavailable_handler` →
mismo HTTP), y la rama hermana MUST cancelarse en vez de seguir corriendo.

(Previously, `bm25-terminos-de-busqueda`: sin historial, toda la recuperación —embedding, las dos
búsquedas y el rerank— corría concurrente con el analyzer.)

(Previously, `streaming-e-hilo-de-conversacion`: la concurrencia era incondicional; no existían
repreguntas con historial.)

(Previously, `paralelo-retrieval-y-conteo-fuentes`: solo el `embedder` corría concurrente con el
analyzer; el `retriever` hacía join sobre ambos y esperaba al analyzer. Lo verificaba
`test_build_graph_retriever_waits_for_both_query_analyzer_and_embedder`, que se borra: afirma
justo el comportamiento que este cambio elimina.)

#### Scenario: el embedding y la búsqueda semántica corren mientras el analyzer sigue en curso

- **GIVEN** `followup=False`, un `embed` falso que espera un `asyncio.Event` que solo `generate_tool` setea al empezar, y un `generate_tool` falso que espera otro evento que solo el `semantic_search` falso setea al ser llamado
- **WHEN** `await asyncio.wait_for(graph.ainvoke(state), timeout=2)`
- **THEN** la invocacion termina sin `TimeoutError` (en serie, en cualquier orden, seria un deadlock)
- _Verificacion pytest:_ `test_build_graph_runs_query_analyzer_and_embedder_concurrently` — test EXISTENTE, **cuerpo modificado** (el analyzer espera a la búsqueda semántica, no solo al embedding)

#### Scenario: la búsqueda léxica no empieza antes de que el analyzer termine

- **GIVEN** un `generate_tool` falso que registra su inicio, duerme 50 ms y registra su fin, y un `lexical_search` falso que registra su inicio; con `followup=False` y, en otra parametrización, `followup=True`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** el registro es exactamente `[analyzer_start, analyzer_end, lexical_start]`
- _Verificacion pytest (mutación: cablear `lexical_retrieval` desde `START` en una primera pregunta):_ `test_lexical_search_starts_only_after_the_analyzer_finished`
- _Se borra_ `test_build_graph_retrieval_runs_while_the_analyzer_is_in_flight`: afirmaba que las dos búsquedas corrían antes de que el analyzer terminara, justo lo que este cambio elimina para la léxica.

#### Scenario: una primera pregunta no paga la reescritura

- **GIVEN** una consulta nueva (sin historial)
- **WHEN** corre el grafo
- **THEN** la topología es la de dos entradas (`query_analyzer` y `semantic_retrieval`) y el esquema del tool no incluye `standalone_question`
- _Verificacion pytest:_ `test_first_question_keeps_the_parallel_topology_and_no_rewrite` — test EXISTENTE, **cuerpo modificado** (aristas)

#### Scenario: una falla en una rama se propaga con su clase

- **GIVEN** el `embed` falso lanza una excepcion de clase local del test y, en otra parametrización, `generate_tool` lanza `LLMUnavailableError`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** se propaga esa misma clase de excepcion
- _Verificacion pytest:_ `test_build_graph_propagates_the_failing_branch_error` — test EXISTENTE, sin cambios

#### Scenario: la falla de una rama cancela a la hermana

- **GIVEN** `followup=False`, una rama de entrada (`query_analyzer` o `semantic_retrieval`) que falla y la otra bloqueada en un `asyncio.Event` que nunca se setea y que registra si recibió `CancelledError` (dos parametrizaciones: falla el `embed` / falla `generate_tool`)
- **WHEN** `await asyncio.wait_for(graph.ainvoke(state), timeout=2)`
- **THEN** se propaga la excepción de la rama que falló, sin `TimeoutError`, y la rama bloqueada registró `CancelledError`
- _Verificacion pytest:_ `test_build_graph_cancels_the_sibling_branch_when_one_fails` — test EXISTENTE, **parametrización renombrada** (`retrieval` → `semantic_retrieval`)

#### Scenario: las respuestas no cambian

- **GIVEN** los fakes de los tests existentes de los paths query, validate, aggregate-tabular y aggregate-no-tabular, sin historial (el path `inventory` queda fuera: es nuevo y lo norma `client-document-inventory`)
- **WHEN** se corren contra el grafo nuevo
- **THEN** pasan sin editar sus aserciones de resultado
- _Verificacion pytest:_ `test_build_graph_ainvoke_query_path_returns_answer`, `test_build_graph_ainvoke_validate_path_returns_is_valid`, `test_build_graph_aggregate_over_tabular_source_declines`, `test_build_graph_aggregate_over_non_tabular_source_proceeds_to_generator`, `test_build_graph_aggregate_guard_disabled_bypasses_guard_entirely` — tests EXISTENTES, sin cambios en sus aserciones

---

### Requirement: query-analyzer-extrae-terminos-de-busqueda-validados

El tool `analyze_query` MUST declarar la propiedad opcional
`"search_terms": {"type": "string", "maxLength": 200}`, en el esquema de una primera pregunta y en el
de una repregunta, y el nodo MUST mantener el mismo límite en una constante propia. El
`_SYSTEM_PROMPT` MUST pedir que `search_terms` contenga las palabras de la pregunta que identifican
**QUÉ** se busca (nombres, entidades, productos, temas), sin las palabras que solo expresan el pedido
(por ejemplo "documentación", "info", "información", "tenemos", "hay", "qué tenés de") ni stopwords;
copiadas tal como aparecen en la pregunta, sin sinónimos ni traducciones; y que, si una palabra de
pedido es en realidad el tema ("documentación técnica de la API"), se conserven las que lo
identifican. En una repregunta, las palabras MUST tomarse de la `standalone_question`. MUST NOT
agregarse una segunda llamada al LLM.

La guarda del nodo es **determinística** y es la frontera de corrección de este cambio:

1. `search_terms` MUST usarse solo si es un `str` no blanco de a lo sumo 200 caracteres. Ausente, no
   `str`, blanco o más largo: MUST ignorarse entero y MUST NOT escribirse `lexical_query`.
2. Se tokeniza con `\w+` (después de normalizar a NFC) y se conservan, **en el orden del LLM**, solo
   los tokens que aparecen entre los tokens del **texto que se recupera**: la reescritura cuando se
   aplicó (`retrieval_question` escrita por el nodo), si no la `question` original.
3. La comparación MUST ignorar mayúsculas **y** acentos (casefold + NFKD sin marcas combinantes, de
   los dos lados), pero el token MUST conservarse como lo escribió el LLM.
4. De los tokens que pasaron el paso 2, MUST quitarse los que, con esa misma clave de comparación,
   pertenecen a la lista fija de palabras de pedido y stopwords del nodo (`_REQUEST_WORDS`). La lista
   MUST contener solo palabras de pedido o de relleno, nunca palabras de tema:
   - qué se pide: documentación, documento, documentos, doc, docs, info, información, dato, datos;
   - el caso medido: proyecto, proyectos;
   - posesión y existencia: tenemos, tenés, tienes, tiene, tienen, hay, existe, existen;
   - el verbo del pedido: busco, buscar, necesito, quiero, saber, dame, mostrame, decime;
   - stopwords: qué, cuál, cuáles, sobre, acerca, de, del, la, las, el, los, un, una, y, o, en, con,
     para, por, a, al.

   El chequeo de pertenencia del paso 2 va **antes**: un token ausente del texto cuenta como
   descartado aunque también sea una palabra de pedido.
5. Los repetidos (según esa misma clave de comparación) MUST colapsar al primero.
6. Si sobrevive al menos un token, el nodo MUST escribir `lexical_query = " ".join(sobrevivientes)`;
   si no sobrevive ninguno, MUST NOT escribir `lexical_query`.

La guarda **solo puede quitar** palabras de la consulta léxica, nunca agregar una que no esté en el
texto recuperado. `lexical_query` es SOLO interna al grafo: MUST NOT viajar en ninguna respuesta,
evento ni fila persistida (el use case arma su resultado campo por campo).

**Lo que el usuario puede perder, aceptado:** si el LLM descarta una palabra de contenido real, el
recall de BM25 baja para esa consulta. Y si una palabra de la lista es genuinamente el tema
("documentación técnica de la API"), ahora se quita **siempre** de BM25: lo sostienen las otras
palabras del tema ("técnica API"). La rama semántica no cambia (sigue embebiendo el texto recuperado
completo) y, cuando la guarda no deja nada, BM25 vuelve a buscar ese mismo texto.

#### Scenario: en una primera pregunta los términos pasan a lexical_query

- **GIVEN** `question = "documentación de ripio"` y un `generate_tool` que devuelve `search_terms = "ripio"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "ripio"`
- _Verificacion pytest:_ `test_search_terms_become_the_lexical_query_on_a_first_turn`

#### Scenario: orden del LLM y sin repetidos

- **GIVEN** `question = "¿Qué info tenés del contrato de Ripio con Acme?"` y `search_terms = "Ripio Acme ripio contrato RIPIO"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "Ripio Acme contrato"`
- _Verificacion pytest:_ `test_search_terms_keep_the_llm_order_and_drop_repeats`

#### Scenario: una palabra que no está en la pregunta se descarta

- **GIVEN** `question = "documentación de ripio"` y `search_terms = "ripio wallet"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "ripio"`
- _Verificacion pytest (mutación: saltear el chequeo de pertenencia):_ `test_search_terms_drop_a_word_absent_from_the_question`

#### Scenario: la comparación ignora mayúsculas y acentos pero conserva la grafía del LLM

- **GIVEN** `question = "documentacion tecnica de la api"` y `search_terms = "Técnica API"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "Técnica API"` (el ejemplo usa una palabra que no es de pedido: "Documentación" ahora se filtra)
- _Verificacion pytest (mutación: comparar sin quitar acentos):_ `test_search_terms_match_ignoring_case_and_accents_but_keep_the_llm_spelling`

#### Scenario: las palabras de pedido no llegan a lexical_query

- **GIVEN** `question = "¿Qué documentación tenemos del proyecto Ripio?"` y `search_terms = "documentación proyecto Ripio"` (la respuesta medida del LLM de dev, tres de tres)
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "Ripio"`
- _Verificacion pytest (mutación: saltear el chequeo de la lista):_ `test_request_words_are_filtered_out_of_the_lexical_query`

#### Scenario: el filtro de palabras de pedido ignora mayúsculas y acentos

- **GIVEN** `question = "DOCUMENTACION DE RIPIO"` y `search_terms = "DOCUMENTACION RIPIO"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "RIPIO"`
- _Verificacion pytest (mutación: comparar con la lista sin la clave de comparación):_ `test_request_words_are_filtered_ignoring_case_and_accents`

#### Scenario: si solo hay palabras de pedido no se escribe lexical_query

- **GIVEN** `question = "¿Qué documentación tenemos del proyecto Ripio?"` y `search_terms = "documentación tenemos proyecto"`
- **WHEN** corre el nodo
- **THEN** el resultado es exactamente `{"intent": "query", "filters": {}}`: BM25 vuelve a buscar el texto recuperado completo
- _Verificacion pytest (mutación: saltear el chequeo de la lista):_ `test_only_request_words_write_no_lexical_query`

#### Scenario: si no sobrevive ningún término no se escribe lexical_query

- **GIVEN** `question = "documentación de ripio"` y `search_terms = "wallet cripto"`
- **WHEN** corre el nodo
- **THEN** el resultado es exactamente `{"intent": "query", "filters": {}}`
- _Verificacion pytest (mutación: escribir `""` cuando no sobrevive nada):_ `test_search_terms_with_no_surviving_word_write_no_lexical_query`

#### Scenario: un valor inválido se ignora entero

- **GIVEN** `search_terms` vacío, blanco, de 201 caracteres, un `int` o una lista
- **WHEN** corre el nodo
- **THEN** el resultado es exactamente `{"intent": "query", "filters": {}}`; y con exactamente 200 caracteres se acepta
- _Verificacion pytest (mutación: `>` → `>=` en el límite):_ `test_invalid_search_terms_write_no_lexical_query`, `test_search_terms_at_exactly_the_limit_are_accepted`

#### Scenario: sin search_terms no se escribe lexical_query

- **GIVEN** un `generate_tool` que no devuelve `search_terms`
- **WHEN** corre el nodo
- **THEN** `"lexical_query" not in result`
- _Verificacion pytest:_ `test_absent_search_terms_write_no_lexical_query`

#### Scenario: en una repregunta los términos se validan contra la reescritura

- **GIVEN** `question = "¿y el anexo B?"`, `standalone_question = "anexo del contrato de Ripio"` y `search_terms = "B Ripio anexo"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "Ripio anexo"`: "B" (solo en la pregunta tipeada) se descarta y "Ripio" (solo en la reescritura) se conserva
- **AND** con una reescritura en blanco (no aplicada) los términos se validan contra la pregunta: `search_terms = "Ripio anexo B"` da `"anexo B"`
- _Verificacion pytest (mutación: validar contra `question`):_ `test_follow_up_search_terms_are_checked_against_the_rewrite`, `test_follow_up_search_terms_use_the_question_when_no_rewrite_applies`

#### Scenario: los dos tools declaran search_terms opcional y acotado, y el prompt lo pide

- **GIVEN** el tool de primera pregunta y el de repregunta
- **WHEN** se inspeccionan sus esquemas y los dos system prompts
- **THEN** los dos declaran `search_terms` como `{"type": "string", "maxLength": 200}` con `required == ["intent"]`, y los prompts contienen la instrucción (y, solo el de repregunta, la de tomar los términos de `standalone_question`)
- _Verificacion pytest:_ `test_both_analyze_query_tools_carry_an_optional_bounded_search_terms`, `test_query_analyzer_prompt_asks_for_search_terms_without_request_words`

#### Scenario: en una repregunta los términos llegan a BM25 a través del grafo

- **GIVEN** `followup=True`, una reescritura y `search_terms = "segundo paso alta Ripio"` ("Ripio" no está en la reescritura)
- **WHEN** `await graph.ainvoke(state)`
- **THEN** `embed` recibe la reescritura completa y `lexical_search` recibe `"segundo paso alta"`
- _Verificacion pytest:_ `test_search_terms_reach_lexical_search_on_a_follow_up` (`tests/unit/rag/test_build_graph.py`)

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

### Requirement: query-analyzer-extrae-la-mencion-de-cliente-validada

Cuando el analyzer clasifica `inventory` y devuelve `client_mention`, el nodo MUST aplicarle una guarda
**determinística** que solo puede quitar, con las mismas reglas que
`§query-analyzer-extrae-terminos-de-busqueda-validados` salvo el límite:

1. Se usa solo si es un `str` no blanco de a lo sumo **100** caracteres; si no, se ignora entera.
2. Se tokeniza con `\w+` (tras NFC) y se conservan, en el orden del LLM, solo los tokens presentes en el
   **texto que se recupera** (la reescritura cuando se aplicó, si no la `question`), comparando sin
   mayúsculas ni acentos y conservando la grafía del LLM; los repetidos colapsan al primero.
3. Si sobrevive al menos un token, el nodo MUST escribir `client_mention = " ".join(sobrevivientes)`;
   si no, MUST NOT escribirla (el inventario sale sin filtro).

Con un intent distinto de `inventory`, `client_mention` MUST ignorarse. La mención MUST NOT
aparecer en ningún atributo de span ni en ninguna respuesta.

#### Scenario: la mención se valida contra la pregunta

- **GIVEN** `question = "¿Qué documentación tenemos del proyecto Ripio?"`, `intent = "inventory"` y `client_mention = "Ripio Wallet"`
- **WHEN** corre el nodo
- **THEN** `result["client_mention"] == "Ripio"`
- _Verificacion pytest (unit, mutación: saltear el chequeo de pertenencia):_ `test_client_mention_drops_words_absent_from_the_question`

#### Scenario: en una repregunta se valida contra la reescritura

- **GIVEN** `question = "¿y de ese cliente?"`, `standalone_question = "documentos de López Hermanos"`, `intent = "inventory"` y `client_mention = "López Hermanos"`
- **WHEN** corre el nodo
- **THEN** `result["client_mention"] == "López Hermanos"`
- _Verificacion pytest:_ `test_follow_up_client_mention_is_checked_against_the_rewrite`

#### Scenario: con otro intent la mención se ignora

- **GIVEN** `intent = "query"` y `client_mention = "Ripio"` presente en la pregunta
- **WHEN** corre el nodo
- **THEN** `"client_mention" not in result`
- _Verificacion pytest:_ `test_client_mention_is_ignored_unless_intent_is_inventory`

#### Scenario: una mención inválida o sin sobrevivientes no se escribe

- **GIVEN** `intent = "inventory"` y `client_mention` de 101 caracteres, blanco, un `int`, o con palabras ausentes de la pregunta
- **WHEN** corre el nodo
- **THEN** `"client_mention" not in result`; y con exactamente 100 caracteres presentes se acepta
- _Verificacion pytest (unit, mutación `>` → `>=` en el límite):_ `test_invalid_client_mention_is_not_written`
