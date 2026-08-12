# Spec: rag-graph

> **Capability:** `rag-graph`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/rag-graph/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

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
- La funcion `route_by_intent` y `route_after_rerank` son funciones puras y DEBEN
  tener tests unitarios sin mocks.
- `import-linter` MUST verificar que `rag/` NO importa `infrastructure` (un import
  de un adapter concreto en un nodo rompe el contrato de capas).

El test RED canonico es `test_build_graph_returns_compiled_graph`: falla porque
`rag/graph.py` no existe todavia.

Runner: `uv run pytest apps/backend/tests/unit/rag/ apps/backend/tests/integration/rag/ -v --tb=short`

---

## Requirements

### Requirement: ragstate-typeddict-define-el-contrato-del-grafo

`RAGState` MUST ser un `TypedDict` con `total=False` (todos los campos opcionales)
definido en `mobeats_kb.rag.state`. MUST incluir exactamente los siguientes campos
con los tipos indicados:

- `question: str` — pregunta del usuario o descripcion del test case
- `project_id: str` — identificador del proyecto (del body del request)
- `org_id: str` — identificador de la organizacion (del claim JWT, para RLS y OpenSearch)
- `top_k: int` — cantidad de chunks a recuperar (default 10 en el use case)
- `intent: str` — clasificacion del `query_analyzer`: `"query"` o `"validate"`
- `filters: dict` — filtros extras extraidos por el `query_analyzer` (ej. `source_type`)
- `semantic_hits: list` — resultado de `RetrievalPort.semantic_search` (lista de `RetrievedChunk`)
- `lexical_hits: list` — resultado de `SearchPort.lexical_search` (lista de dicts)
- `reranked_chunks: list` — resultado del nodo `reranker`: **lista de `RetrievedChunk`** (frozen dataclass: `chunk_id`, `text`, `source_url`, `chunk_index`, `score`), ordenada por RRF. Acceso por ATRIBUTO (`c.source_url`), NO por dict. El `rrf_score` se usa solo para ordenar y para `confidence`; NO se almacena en el chunk (reconciliacion con `hybrid-search-fusion` — gana la implementacion de F3)
- `answer: str | None` — respuesta generada por el `generator` (solo path query)
- `sources: list[dict]` — citas: lista de `{"source_url": str, "chunk_index": int}` (D-citas)
- `confidence: float | None` — heuristica de retrieval AD-005: `min(1.0, top1_rrf / NORM)` donde `NORM = 2/(k+1)` con k=60; `0.0` si no hay hits; `None` antes del reranker
- `is_valid: bool | None` — resultado del `validator` (solo path validate)
- `issues: list[str]` — lista de problemas detectados por el `validator`

MUST NOT incluir campos adicionales no listados. `total=False` permite actualizaciones
parciales por nodo (patron LangGraph).

#### Scenario: RAGState tiene todos los campos requeridos con los tipos correctos

- **GIVEN** el modulo `mobeats_kb.rag.state` importado
- **WHEN** se inspecciona `RAGState.__annotations__`
- **THEN** contiene exactamente los 15 campos listados (question, project_id, org_id, top_k, intent, filters, semantic_hits, lexical_hits, reranked_chunks, answer, sources, confidence, is_valid, issues)
- **AND** `RAGState` es subclase de `TypedDict` (verificable con `issubclass(RAGState, dict)`)
- _Verificacion pytest:_ `test_ragstate_has_all_required_fields`

#### Scenario: RAGState acepta actualizacion parcial como dict

- **GIVEN** un state inicial `s: RAGState = {"question": "q", "project_id": "p", "org_id": "o", "top_k": 10}`
- **WHEN** se hace `s.update({"intent": "query", "filters": {}})`
- **THEN** el estado resultante contiene tanto los campos originales como los nuevos
- **AND** no lanza `TypeError` ni `KeyError`
- _Verificacion pytest:_ `test_ragstate_accepts_partial_update`

---

### Requirement: build-graph-compila-un-grafo-invocable

`build_graph(*, llm, embedding, search, retrieval) -> CompiledGraph` MUST:

- Aceptar exclusivamente parametros keyword-only de tipo `LLMPort`, `EmbeddingPort`,
  `SearchPort`, `RetrievalPort`.
- Retornar un grafo compilado LangGraph (`StateGraph(RAGState).compile()`) con exactamente
  los nodos: `"query_analyzer"`, `"retriever"`, `"reranker"`, `"generator"`, `"validator"`.
- Definir `"query_analyzer"` como entry point.
- NO importar `ClaudeAdapter`, `OllamaEmbeddingAdapter`, `PgVectorRetrievalAdapter` ni
  ningun modulo de `mobeats_kb.infrastructure`. La verificacion es `uv run lint-imports`.
- Ser invocable con `await graph.ainvoke(state: RAGState)` (el grafo compilado es async).

La factory de cada nodo MUST seguir el patron `make_<node>(ports...) -> AsyncCallable[RAGState, dict]`:
captura los ports en clausura y retorna una funcion async que recibe el state y retorna
un dict con la actualizacion parcial del state.

#### Scenario: build_graph retorna un grafo compilado con los nodos correctos

- **GIVEN** mocks `AsyncMock` para `LLMPort`, `EmbeddingPort`, `SearchPort`, `RetrievalPort`
- **WHEN** `graph = build_graph(llm=llm_mock, embedding=emb_mock, search=search_mock, retrieval=ret_mock)`
- **THEN** `graph` no es `None`
- **AND** `graph` tiene atributo `ainvoke` callable (es un `CompiledGraph` de LangGraph)
- _Verificacion pytest:_ `test_build_graph_returns_compiled_graph`

#### Scenario: build_graph no importa infrastructure (import-linter gate)

- **GIVEN** el codebase con `import-linter` configurado y la regla que prohíbe `mobeats_kb.rag` importar `mobeats_kb.infrastructure`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ningun modulo de `rag/` importa `infrastructure`)
- _Verificacion pytest:_ `test_lint_imports_rag_does_not_import_infrastructure`

#### Scenario: build_graph es invocable con ainvoke en modo query

- **GIVEN** un grafo construido con ports fake que retornan datos stub coherentes
- **AND** un state inicial `{"question": "¿que es un acorde?", "project_id": "p1", "org_id": "o1", "top_k": 5}`
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result` es un dict con clave `"answer"` (str no vacio) y `"sources"` (lista)
- **AND** `result["intent"] == "query"`
- _Verificacion pytest:_ `test_build_graph_ainvoke_query_path_returns_answer`

#### Scenario: build_graph es invocable con ainvoke en modo validate

- **GIVEN** un grafo construido con ports fake
- **AND** un state inicial `{"question": "test case de validacion", "project_id": "p1", "org_id": "o1", "top_k": 5}`
- **AND** el `query_analyzer` fake clasifica `intent="validate"`
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result` contiene las claves `"is_valid"` (bool) y `"issues"` (lista)
- **AND** NO contiene `"answer"` como clave con valor no-None
- _Verificacion pytest:_ `test_build_graph_ainvoke_validate_path_returns_is_valid`

---

### Requirement: route-functions-son-puras-y-deterministas

Las funciones de ruteo `route_by_intent(state: RAGState) -> str` y
`route_after_rerank(state: RAGState) -> str` MUST:

- Ser funciones puras (sin efectos laterales, sin I/O, sin llamadas async).
- `route_by_intent` MUST retornar `"retriever"` para cualquier valor de `state["intent"]`
  (tanto `"query"` como `"validate"` ambos van al retriever primero — el ruteo real ocurre
  despues del reranker).
- `route_after_rerank` MUST retornar `"generator"` si `state["intent"] == "query"` y
  `"validator"` si `state["intent"] == "validate"`. Para cualquier otro valor MUST lanzar
  `ValueError`.
- Ser importables desde `mobeats_kb.rag.graph`.

#### Scenario: route_by_intent siempre rutea al retriever

- **GIVEN** `state_query = {"intent": "query"}` y `state_validate = {"intent": "validate"}`
- **WHEN** `route_by_intent(state_query)` y `route_by_intent(state_validate)`
- **THEN** ambos retornan `"retriever"`
- _Verificacion pytest:_ `test_route_by_intent_always_goes_to_retriever`

#### Scenario: route_after_rerank rutea a generator o validator segun intent

- **GIVEN** `state_query = {"intent": "query"}` y `state_validate = {"intent": "validate"}`
- **WHEN** `route_after_rerank(state_query)` y `route_after_rerank(state_validate)`
- **THEN** el primero retorna `"generator"` y el segundo retorna `"validator"`
- _Verificacion pytest:_ `test_route_after_rerank_query_goes_to_generator`
- _Verificacion pytest:_ `test_route_after_rerank_validate_goes_to_validator`

#### Scenario: route_after_rerank con intent desconocido lanza ValueError

- **GIVEN** `state_unknown = {"intent": "unknown_intent"}`
- **WHEN** `route_after_rerank(state_unknown)`
- **THEN** lanza `ValueError` con un mensaje que menciona el intent recibido
- _Verificacion pytest:_ `test_route_after_rerank_unknown_intent_raises_value_error`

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
      "intent": {"type": "string", "enum": ["query", "validate"]},
      "filters": {"type": "object"}
    },
    "required": ["intent"]
  }
}
```

El nodo MUST retornar `{"intent": resultado["intent"], "filters": resultado.get("filters", {})}`.
MUST NOT acceder a `infrastructure` ni al SDK `anthropic` directamente. El nodo depende
exclusivamente del `LLMPort` inyectado.

Si `llm.generate_tool` lanza `LLMUnavailableError` o `LLMResponseError`, el error
MUST propagarse sin capturarlo (fail-closed — el router lo maneja).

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

---

### Requirement: generator-grounding-estricto-cita-fuentes

`make_generator(llm: LLMPort) -> AsyncCallable` MUST retornar una funcion async que:

- Construye un system prompt con la instruccion de grounding estricto (PRD §5.3):
  *"Responde SOLO con informacion de los fragmentos provistos. Cita la fuente (source_url)
  de cada afirmacion. Si los fragmentos no contienen la respuesta, di explicitamente que
  no hay informacion suficiente en la base de conocimiento. NUNCA inventes."*
- Construye el user message con `state["question"]` y el contenido de `state["reranked_chunks"]`
  (text + source_url numerados).
- Llama `await llm.generate(system=system_prompt, messages=[{"role": "user", "content": user_msg}])`.
- Retorna `{"answer": respuesta, "sources": [{source_url, chunk_index} for c in reranked_chunks]}` (D-citas).
- El campo `confidence` NO se computa aqui — ya fue seteado por el nodo `reranker` (AD-005).
- Si `reranked_chunks` esta vacio, el generator MUST generar igualmente (el system prompt
  instruye a declarar falta de contexto) y retornar `sources: []`, `confidence` seteado
  por reranker en `0.0`.

El nodo MUST NOT importar `anthropic` ni ningun modulo de `infrastructure`. Depende
exclusivamente del `LLMPort` inyectado.

#### Scenario: generator con chunks disponibles retorna answer y sources citadas

- **GIVEN** un `LLMPort` mock cuyo `generate` retorna `"Un acorde de Do mayor tiene las notas Do, Mi y Sol [fuente: /docs/teoria/acordes, chunk 3]."`
- **AND** un state con `question="¿que notas tiene el acorde de Do mayor?"` y `reranked_chunks=[{"chunk_id": "c1", "text": "Do mayor: Do, Mi, Sol", "source_url": "/docs/teoria/acordes", "chunk_index": 3, "rrf_score": 0.03}]`
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["answer"]` es el string retornado por `llm_mock.generate`
- **AND** `result["sources"] == [{"source_url": "/docs/teoria/acordes", "chunk_index": 3}]`
- **AND** `llm_mock.generate` fue llamado exactamente una vez
- _Verificacion pytest:_ `test_generator_returns_answer_and_sources`

#### Scenario: generator con chunks vacios retorna answer declarando falta de contexto

- **GIVEN** un `LLMPort` mock cuyo `generate` retorna `"No hay informacion suficiente en la base de conocimiento para responder esta pregunta."`
- **AND** un state con `reranked_chunks=[]` y `confidence=0.0`
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["answer"]` contiene el string de falta de contexto
- **AND** `result["sources"] == []`
- **AND** `llm_mock.generate` fue llamado exactamente una vez (el prompt de grounding instruye al LLM a declararlo)
- _Verificacion pytest:_ `test_generator_with_empty_chunks_declares_no_context`

#### Scenario: generator incluye source_url y chunk_index del chunk en sources

- **GIVEN** un state con `reranked_chunks` de 3 elementos con `source_url` y `chunk_index` distintos
- **AND** un `LLMPort` mock que retorna cualquier string
- **WHEN** `result = await generator_node(state)`
- **THEN** `result["sources"]` es una lista de 3 dicts, cada uno con claves `"source_url"` y `"chunk_index"`
- **AND** los valores corresponden a los chunks en el mismo orden
- _Verificacion pytest:_ `test_generator_sources_include_source_url_and_chunk_index`

#### Scenario: el system prompt del generator contiene la instruccion de grounding estricto

- **GIVEN** un `LLMPort` mock que captura los argumentos de `generate`
- **AND** un state con `question="test"` y `reranked_chunks=[{"text": "x", "source_url": "u", "chunk_index": 0, "rrf_score": 0.01}]`
- **WHEN** `await generator_node(state)`
- **THEN** el `system` pasado a `llm.generate` contiene las palabras `"SOLO"` y `"NUNCA inventes"` (instruccion de grounding)
- _Verificacion pytest:_ `test_generator_system_prompt_contains_grounding_instruction`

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
- _Verificacion pytest:_ `test_validator_returns_is_valid_true_when_test_case_is_correct`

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
- _Verificacion pytest:_ `test_validator_calls_generate_tool_with_validate_schema`

---

### Requirement: confidence-heuristica-rrf-en-state

El campo `confidence` del `RAGState` MUST ser computado por el nodo `reranker` (especificado
en la spec `hybrid-search-fusion`) y estar disponible en el state antes de que el nodo
`generator` lo lea. Esta spec lo documenta como contrato del state para `rag-graph`:

- `confidence = min(1.0, top1_rrf_score / NORM)` donde `NORM = 2 / (60 + 1)` (AD-005).
- Si `reranked_chunks` esta vacio: `confidence = 0.0`.
- `confidence` MUST ser de tipo `float` (nunca `None` despues del reranker).
- El `generator` NO recalcula `confidence`; simplemente lo incluye en el state resultante
  del grafo junto con `answer` y `sources`.

#### Scenario: grafo en path query incluye confidence float en el state final

- **GIVEN** un grafo completo (`build_graph`) con un nodo reranker fake que setea `confidence=0.75`
- **AND** un state inicial de query
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result["confidence"] == 0.75`
- **AND** `type(result["confidence"]) is float`
- _Verificacion pytest:_ `test_graph_query_path_includes_confidence_float`

#### Scenario: grafo en path query sin hits retorna confidence=0.0

- **GIVEN** un grafo completo con nodo reranker fake que setea `confidence=0.0` y `reranked_chunks=[]`
- **AND** un estado inicial de query
- **WHEN** `result = await graph.ainvoke(state)`
- **THEN** `result["confidence"] == 0.0`
- **AND** `result["answer"]` declara falta de contexto (no es None ni string vacio)
- _Verificacion pytest:_ `test_graph_query_path_with_no_hits_returns_zero_confidence`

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
