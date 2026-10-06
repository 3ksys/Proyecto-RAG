# Delta for hybrid-search-fusion

Base: `openspec/specs/hybrid-search-fusion/spec.md`. Fuente: brief del orquestador del 2026-10-06
(carril Chico).

- **MODIFIED** `retriever-embeddea-query-y-lanza-busquedas-en-paralelo`: el retriever consume el
  vector que dejó el nodo `embedder` en el state (`rag-graph §embedder-calcula-el-vector-de-la-pregunta`)
  y MUST NOT embeber. El id del requirement se conserva por trazabilidad aunque "embeddea" ya no
  describa al nodo; el cuerpo es lo normativo.

## MODIFIED Requirements

### Requirement: retriever-embeddea-query-y-lanza-busquedas-en-paralelo

El nodo `retriever` MUST leer el vector de la pregunta de `state["query_embedding"]` (lo calcula el
nodo `embedder`, que corre antes) y MUST NOT llamar `embedding_port.embed`. Con ese vector, MUST
invocar `RetrievalPort.semantic_search` y `SearchPort.lexical_search` EN PARALELO mediante
`asyncio.gather` — MUST NOT secuenciar las dos llamadas (RED si se hace `await sem(); await lex()` en
lugar de `gather`). La búsqueda léxica sigue usando `state["question"]`.

Los filtros de ambas llamadas MUST expresar el **mismo** scope: el `org_id` (de `state["org_id"]`),
el **conjunto de colecciones** autorizadas. Para `semantic_search`, el `org_id` viaja implicito via
el GUC seteado por el router y el conjunto de colecciones MUST pasarse explicitamente como
argumento. Para `lexical_search`, MUST pasarse un `filters` que contenga `org_id` y el conjunto de
colecciones, y **ninguna clave adicional no documentada**.

**Las dos ramas MUST recibir el MISMO conjunto, leído UNA sola vez.** No "conjuntos equivalentes":
el mismo valor, resuelto en un solo lugar del nodo y entregado a las dos ramas. Leerlo dos veces
produce el mismo resultado hoy y deja dos lugares que hay que cambiar juntos mañana — y la rama que
alguien olvida es la léxica, que falla **sin lanzar**. Si divergen, la léxica devuelve material que
la semántica excluyó, con la mitad semántica perfectamente correcta al lado para que parezca
cubierto.

El nodo MUST retornar un dict con `{"semantic_hits": list[RetrievedChunk], "lexical_hits": list[dict]}`
que actualiza `RAGState` parcialmente (patron LangGraph). MUST NOT retornar el estado
completo; solo los campos que modifica.

El nodo MUST vivir en `rag/nodes/retriever.py` y MUST NOT importar ningun modulo de
`mobeats_kb.infrastructure` (frontera de capas: `rag` > `application` > `ports`; infra
queda fuera). La funcion de fabrica `make_retriever(embedding, retrieval, search)` MUST
retornar una corrutina `async def retriever(state: RAGState) -> dict` que captura los
ports por closure (el `embedding` se conserva solo para el atributo `rag.embed_model` del span).

(Previously, `query-latency-baseline`: el retriever llamaba `await embedding_port.embed(question)`
antes del `gather`, en serie con todo lo anterior del grafo.)

(Previously: los filtros eran `{org_id, project_id}` escalares, y el invariante documentado era
que `filters` contenía EXACTAMENTE esas dos claves. La primera redacción de este delta pedía además
un conjunto de sensibilidades; ese eje no existe como parámetro — ver D1.)

#### Scenario: retriever usa el vector del state y lanza ambas busquedas en paralelo

- **GIVEN** `EmbeddingPort` mockeado (para detectar llamadas)
- **AND** `RetrievalPort` mockeado que retorna una lista vacia de `RetrievedChunk`
- **AND** `SearchPort` mockeado que retorna una lista vacia de dicts
- **AND** `state` con `question="como configurar autenticacion"`, `query_embedding` = un vector fake de 1024 floats, `org_id="org-a"`, `top_k=5`, y un scope de `[col-1]`
- **WHEN** `await retriever_node(state)`
- **THEN** `embedding_port.embed` NO fue llamado
- **AND** `retrieval_port.semantic_search` fue llamado exactamente una vez con el vector del state y ese scope
- **AND** `search_port.lexical_search` fue llamado exactamente una vez con `filters` conteniendo `org_id="org-a"` y el conjunto `[col-1]`
- **AND** el resultado contiene las claves `"semantic_hits"` y `"lexical_hits"`
- _Verificacion pytest:_ `test_retriever_calls_both_searches_in_parallel` — test EXISTENTE, **a modificar** (vector en el state; `embed` no se llama)

#### Scenario: retriever pasa el mismo scope a las dos busquedas

- **GIVEN** `state` con `org_id="org-b"`, `top_k=10` y scope `[col-2, col-3, col-4]`
- **AND** mocks para los tres ports
- **WHEN** `await retriever_node(state)`
- **THEN** `retrieval_port.semantic_search` recibe ese mismo conjunto y `top_k=10`
- **AND** `search_port.lexical_search` recibe un `filters` con `org_id="org-b"` y ese mismo conjunto
- **AND** el conjunto que recibió la rama semántica es **igual** al que recibió la léxica, comparados
  entre sí y no cada uno contra un literal del test
- **AND** `filters` NO contiene claves adicionales no documentadas
- _Verificacion pytest:_ `test_retriever_passes_the_same_scope_to_both_searches` (`tests/unit/rag/test_retriever_node.py:193`) — test EXISTENTE.
- _Por qué el scope tiene MÁS DE UN elemento y por qué las ramas se comparan entre sí:_ con un
  conjunto de un elemento, un código que leyera el scope de dos lugares distintos pasaría igual,
  porque los dos lugares coinciden. La comparación cruzada con varios elementos es lo único que ve
  la divergencia. `test_retriever_passes_multitenant_filters_to_both_searches` se conserva
  **además** de este: verifica cada rama contra el valor esperado, que es una propiedad distinta.

#### Scenario: retriever retorna solo los campos que modifica (actualizacion parcial)

- **GIVEN** un `state` completo con campos preexistentes (`intent`, `answer`, etc.)
- **WHEN** `await retriever_node(state)`
- **THEN** el dict retornado contiene SOLO las claves `"semantic_hits"` y `"lexical_hits"`
- **AND** NOT contiene ni sobreescribe `"intent"`, `"answer"`, `"confidence"`, `"query_embedding"` ni otros campos previos
- _Verificacion pytest:_ `test_retriever_returns_partial_state_update` — test EXISTENTE, sin cambios en la aserción (fixture con `query_embedding`)

#### Scenario: nodo retriever no importa infrastructure (frontera de capas)

- **GIVEN** el modulo `mobeats_kb.rag.nodes.retriever`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 — ningun import de `mobeats_kb.infrastructure` aparece en `rag/nodes/retriever.py`
- _Verificacion pytest:_ `test_lint_imports_retriever_does_not_import_infrastructure` — test EXISTENTE, sin cambios
