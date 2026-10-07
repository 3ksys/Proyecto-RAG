# Delta for rag-graph

Base: `openspec/specs/rag-graph/spec.md`. Fuente: brief del orquestador del 2026-10-06 (carril
Chico, sin `proposal` ni `design`). Objetivo: bajar la latencia de `/query` sin cambiar ninguna
respuesta — el `query_analyzer` (una llamada LLM) y el embedding de la pregunta dejan de correr en
serie.

**Por qué es seguro (verificado en el código, no supuesto).** El retriever no lee nada de lo que
produce el analyzer: usa `question`, `collection_ids`, `org_id` y `top_k` (`rag/nodes/retriever.py`).
`route_by_intent` retorna `"retriever"` incondicionalmente (`rag/graph.py:50`). `filters` no lo lee
ningún nodo (único uso: `rag/nodes/query_analyzer.py:81`). `intent` recién se consulta después del
reranker (`route_after_rerank`), así que los ruteos a `validator`, `aggregate_guard` y
`aggregate_decline` no cambian.

- **MODIFIED** `ragstate-typeddict-define-el-contrato-del-grafo`: 22 campos (agrega `query_embedding`).
- **MODIFIED** `build-graph-compila-un-grafo-invocable`: dos nodos de entrada concurrentes y un join
  antes del retriever. Se reconcilia además la lista de nodos con el código: la base decía
  "exactamente 5" y el grafo ya tenía 7 (`aggregate_guard`, `aggregate_decline`); deriva anterior a
  este cambio.
- **MODIFIED** `route-functions-son-puras-y-deterministas`: se retira `route_by_intent`. Con un join,
  la arista analyzer→retriever deja de ser condicional y una función que siempre devuelve
  `"retriever"` no decide nada.
- **ADDED** `embedder-calcula-el-vector-de-la-pregunta`.
- **ADDED** `query-analyzer-y-embedder-corren-concurrentes`.

> **Fuera de alcance, declarado:** compilar el grafo una sola vez por proceso en vez de por request
> (`QueryKnowledgeUseCase.execute` en `application/use_cases/query_knowledge.py` llama `build_graph(...)`
> en cada request). Se descarta en este carril porque dos de los
> ports que el grafo captura por closure son **por request**: `PgVectorRetrievalAdapter(conn)` y
> `PostgresSourceFormatReader(conn)` llevan la conexión de la transacción con los GUCs de tenant/RLS
> ya seteados (`api/routers/query.py:414-420`). Compilar una vez exige pasarlos por el state o por
> config de invocación: es un rediseño de la inyección, no una palanca barata. También fuera de
> alcance: streaming, historial de conversación, ajuste de `top_k` o del tamaño del prompt, caché de
> embeddings o de respuestas, y valores de prod/aws.

## MODIFIED Requirements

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
- _Verificacion pytest:_ `test_ragstate_has_all_required_fields` (`tests/unit/rag/test_rag_state.py`) — test EXISTENTE, **cuerpo modificado** (22 campos)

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
  los nodos: `"query_analyzer"`, `"embedder"`, `"retriever"`, `"reranker"`, `"generator"`,
  `"validator"`, `"aggregate_guard"`, `"aggregate_decline"`.
- Tener **dos** nodos de entrada, `"query_analyzer"` y `"embedder"`, ambos alcanzados desde `START`.
- Ejecutar `"retriever"` exactamente una vez por invocación y solo cuando **ambos** nodos de entrada
  terminaron (join).
- NO importar `ClaudeAdapter`, `OllamaEmbeddingAdapter`, `PgVectorRetrievalAdapter` ni
  ningun modulo de `mobeats_kb.infrastructure`. La verificacion es `uv run lint-imports`.
- Ser invocable con `await graph.ainvoke(state: RAGState)` (el grafo compilado es async).

La factory de cada nodo MUST seguir el patron `make_<node>(ports...) -> AsyncCallable[RAGState, dict]`:
captura los ports en clausura y retorna una funcion async que recibe el state y retorna
un dict con la actualizacion parcial del state.

(Previously: `"query_analyzer"` era el unico entry point y la lista decia "exactamente" cinco nodos
—`query_analyzer`, `retriever`, `reranker`, `generator`, `validator`— aunque el grafo ya tenia
siete; la firma documentada omitia los parametros opcionales; los states de ejemplo de los
escenarios de `ainvoke` usaban `project_id`, campo que ya no existe.)

#### Scenario: build_graph retorna un grafo compilado con los nodos correctos

- **GIVEN** mocks `AsyncMock` para `LLMPort`, `EmbeddingPort`, `SearchPort`, `RetrievalPort`
- **WHEN** `graph = build_graph(llm=llm_mock, embedding=emb_mock, search=search_mock, retrieval=ret_mock)`
- **THEN** `graph` no es `None` y tiene atributo `ainvoke` callable
- **AND** el conjunto de nodos del grafo (sin `__start__`/`__end__`) es exactamente el listado
- _Verificacion pytest:_ `test_build_graph_returns_compiled_graph` — test EXISTENTE, **cuerpo modificado** (asserta el conjunto de nodos)

#### Scenario: build_graph no importa infrastructure (import-linter gate)

- **GIVEN** el codebase con `import-linter` configurado y la regla que prohíbe `mobeats_kb.rag` importar `mobeats_kb.infrastructure`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ningun modulo de `rag/` importa `infrastructure`)
- _Verificacion pytest:_ `test_lint_imports_rag_does_not_import_infrastructure`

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

#### Scenario: el retriever corre una sola vez y después de los dos nodos de entrada

- **GIVEN** ports falsos que registran el orden de llamadas, con el embedding más lento que el analyzer y, en una segunda parametrización, al revés
- **WHEN** `await graph.ainvoke(state)`
- **THEN** la búsqueda semántica se llama exactamente una vez
- **AND** se llama después de que terminaron tanto `generate_tool` del analyzer como `embed`
- _Verificacion pytest:_ `test_build_graph_retriever_waits_for_both_query_analyzer_and_embedder` — **a crear**

---

### Requirement: route-functions-son-puras-y-deterministas

Las funciones de ruteo `route_after_rerank(state: RAGState) -> str` y
`route_after_guard(state: RAGState) -> str` (agregada por `tabular-aggregation-guard`) MUST:

- Ser funciones puras (sin efectos laterales, sin I/O, sin llamadas async) — cada decision de
  ruteo MUST ser expresable como funcion pura del estado ya registrado.
- Ser importables desde `mobeats_kb.rag.graph`.

`route_by_intent` MUST NOT existir: la arista hacia el `retriever` es incondicional (un join desde
los dos nodos de entrada), y el ruteo por intent ocurre recien despues del reranker.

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
- _Verificacion pytest:_ `test_route_by_intent_is_gone` — **a crear** (`tests/unit/rag/test_build_graph.py`)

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

## ADDED Requirements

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
- _Verificacion pytest:_ `test_embedder_returns_question_embedding_as_partial_update` — **a crear** (`tests/unit/rag/test_embedder_node.py`)

#### Scenario: embedder propaga el error del port

- **GIVEN** un `EmbeddingPort` mock cuyo `embed` lanza una excepcion (clase local del test: solo importa que se propague)
- **WHEN** `await embedder_node(state)`
- **THEN** la excepcion se propaga sin transformarse
- _Verificacion pytest:_ `test_embedder_propagates_embedding_errors` — **a crear**

### Requirement: query-analyzer-y-embedder-corren-concurrentes

Dentro de una invocacion del grafo, `query_analyzer` y `embedder` MUST estar en curso al mismo
tiempo: ninguno espera a que el otro termine para empezar. Lo que recibe el usuario —el resultado
de `QueryKnowledgeUseCase.execute`, claves y valores, para los paths `query`, `validate` y
`aggregate`— MUST ser identico al del grafo secuencial anterior con los mismos ports. El state final
del grafo NO es identico: ademas carga `query_embedding`, que el use case MUST NOT devolver
(`test_query_use_case_result_never_carries_the_query_embedding`). Si cualquiera de los dos falla, la invocacion MUST
fallar con **la misma clase de excepcion** que ese nodo lanzo.

#### Scenario: los dos nodos de entrada estan en curso a la vez

- **GIVEN** un `LLMPort` falso cuyo `generate_tool` espera un `asyncio.Event` que solo el `embed` falso setea, y un `embed` falso que espera otro evento que solo `generate_tool` setea
- **WHEN** `await asyncio.wait_for(graph.ainvoke(state), timeout=2)`
- **THEN** la invocacion termina sin `TimeoutError` (en serie seria un deadlock)
- _Verificacion pytest:_ `test_build_graph_runs_query_analyzer_and_embedder_concurrently` — **a crear**

#### Scenario: una falla en una rama se propaga con su clase

- **GIVEN** el `embed` falso lanza una excepcion de clase local del test y, en otra parametrización, `generate_tool` lanza `LLMUnavailableError`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** se propaga esa misma clase de excepcion
- _Verificacion pytest:_ `test_build_graph_propagates_the_failing_branch_error` — **a crear**

#### Scenario: las respuestas no cambian

- **GIVEN** los fakes de los tests existentes de los paths query, validate, aggregate-tabular y aggregate-no-tabular
- **WHEN** se corren contra el grafo nuevo
- **THEN** pasan sin editar sus aserciones de resultado
- _Verificacion pytest:_ `test_build_graph_ainvoke_query_path_returns_answer`, `test_build_graph_ainvoke_validate_path_returns_is_valid`, `test_build_graph_aggregate_over_tabular_source_declines`, `test_build_graph_aggregate_over_non_tabular_source_proceeds_to_generator`, `test_build_graph_aggregate_guard_disabled_bypasses_guard_entirely` — tests EXISTENTES, sin cambios en sus aserciones
