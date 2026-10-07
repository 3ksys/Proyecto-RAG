# Delta for rag-graph

Base: `openspec/specs/rag-graph/spec.md`. Fuente: brief del orquestador del 2026-10-07 (carril
Chico, sin `proposal` ni `design`). Motivación medida (signoz-dev, una traza + n=5, anecdótica pero
consistente): `POST /query` 12,55 s = `query_analyzer` 0,92 s (∥ `embedder` 0,34 s) → `retriever`
2,29 s → `generator` 9,27 s. El generator/streaming queda FUERA (cambio Grande aparte).

**Objetivo:** el `query_analyzer` corre concurrente con TODA la recuperación (embedding, búsquedas
y rerank), no solo con el embedding. Nada entre `START` y el reranker lee `intent` ni `filters`
(verificado: `retriever.py:92-141` lee `query_embedding`, `collection_ids`, `org_id`, `question`,
`top_k`; `reranker.py:105-107` lee `semantic_hits`, `lexical_hits`, `top_k`); `intent` se consulta
recién en `route_after_rerank` y en `aggregate_guard`, ambos después del join.

> **CONTRADICCIÓN CON EL BRIEF — la topología pedida no produce la ganancia.** LangGraph ejecuta por
> supersteps (BSP): `PregelRunner.atick` (`.venv/.../langgraph/pregel/_runner.py:476-486`) corre las
> tareas de un paso y espera a que **todas** terminen antes de preparar el siguiente. Con
> `START→query_analyzer` y `START→embedder→retriever→reranker` como nodos separados, el `retriever`
> está en el paso 2 y no puede arrancar hasta que termine el paso 1, que incluye al analyzer: la
> latencia queda igual que hoy. Para que la recuperación se solape con el analyzer, embedding +
> búsquedas + rerank MUST ejecutarse dentro de **una sola tarea** del paso 1. Esta spec fija eso
> como un nodo compuesto `retrieval`. Alternativa equivalente en comportamiento: un subgrafo
> compilado como nodo (conserva los tres nodos visibles en el dibujo del grafo, a cambio de un
> segundo `StateGraph` y de reescribir el estado completo de salida). **Pendiente de visto bueno
> del orquestador antes de apply.**
>
> **Ganancia esperada, corregida:** hoy = max(0,92; 0,34) + 2,29 ≈ 3,21 s; después = max(0,92;
> 0,34 + 2,29) ≈ 2,63 s. Se ahorra ≈ 0,58 s (analyzer − embedding), no ≈ 0,9 s: el embedding ya
> estaba oculto detrás del analyzer.

`RAGState` NO cambia (22 campos): el nodo de join no escribe nada y el nodo `retrieval` escribe
claves que ya existen.

**¿Qué pierde el usuario?** Nada: mismas respuestas, mismos códigos HTTP ante falla, misma forma de
trazas (`rag.embedder`, `rag.retriever`, `rag.reranker` siguen siendo spans propios).

## MODIFIED Requirements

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
- _Verificacion pytest:_ `test_build_graph_retrieval_branch_embeds_searches_and_reranks_once` — **a crear**

#### Scenario: el generator corre una sola vez, después del join

- **GIVEN** ports falsos con un `generate` que registra cuántas veces se llama y con qué `reranked_chunks`
- **WHEN** `await graph.ainvoke(state)` en el path `query`
- **THEN** `generate` se llama exactamente una vez, con los chunks rerankeados ya presentes
- _Verificacion pytest:_ `test_build_graph_generator_runs_once_after_the_join` — **a crear**. Con la topología del brief y el join partido en aristas simples (`query_analyzer→join`, `reranker→join`), el join se dispararía en el paso 2 (por el analyzer) y otra vez después del reranker, y el generator correría dos veces, la primera sin chunks (`state.py` de langgraph: una arista simple escribe a `branch:to:<nodo>`, que dispara con cualquier escritor; la lista crea un `NamedBarrierValue`). Con la topología de esta spec, las dos aristas salen del mismo paso y el mutante es equivalente: ver tasks, mutación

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
- _Verificacion pytest:_ `test_build_graph_retrieval_runs_while_the_analyzer_is_in_flight` — **a crear**. Con la topología del brief (embedder→retriever→reranker como nodos separados) es un deadlock: es el RED

#### Scenario: una falla en una rama se propaga con su clase

- **GIVEN** el `embed` falso lanza una excepcion de clase local del test y, en otra parametrización, `generate_tool` lanza `LLMUnavailableError`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** se propaga esa misma clase de excepcion
- _Verificacion pytest:_ `test_build_graph_propagates_the_failing_branch_error` — test EXISTENTE, sin cambios

#### Scenario: la falla de una rama cancela a la hermana

- **GIVEN** una rama que falla y la otra bloqueada en un `asyncio.Event` que nunca se setea y que registra si recibió `CancelledError` (dos parametrizaciones: falla el `embed` / falla `generate_tool`)
- **WHEN** `await asyncio.wait_for(graph.ainvoke(state), timeout=2)`
- **THEN** se propaga la excepción de la rama que falló, sin `TimeoutError`, y la rama bloqueada registró `CancelledError`
- _Verificacion pytest:_ `test_build_graph_cancels_the_sibling_branch_when_one_fails` — **a crear**

#### Scenario: las respuestas no cambian

- **GIVEN** los fakes de los tests existentes de los paths query, validate, aggregate-tabular y aggregate-no-tabular
- **WHEN** se corren contra el grafo nuevo
- **THEN** pasan sin editar sus aserciones de resultado
- _Verificacion pytest:_ `test_build_graph_ainvoke_query_path_returns_answer`, `test_build_graph_ainvoke_validate_path_returns_is_valid`, `test_build_graph_aggregate_over_tabular_source_declines`, `test_build_graph_aggregate_over_non_tabular_source_proceeds_to_generator`, `test_build_graph_aggregate_guard_disabled_bypasses_guard_entirely` — tests EXISTENTES, sin cambios en sus aserciones
