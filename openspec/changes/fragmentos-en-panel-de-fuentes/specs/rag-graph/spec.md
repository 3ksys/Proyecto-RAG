# Delta for rag-graph

Base: `openspec/specs/rag-graph/spec.md`. Fuente: decisiones del usuario del 2026-10-06 (brief del
carril Medio, sin `proposal` ni `design`) y la exploración `sdd/fragmentos-en-panel-de-fuentes/explore`
(espejada en `exploration.md`).

- **MODIFIED** `ragstate-typeddict-define-el-contrato-del-grafo`: cambia la forma documentada de
  `sources` (agrega `text`) y, además, el bloque se **reconcilia con el `RAGState` real**: la lista
  de la base afirmaba "exactamente 17 campos" (enumeraba 16), incluía `project_id` (que ya no existe)
  y omitía seis campos que el código declara. Esa deriva es ANTERIOR a este cambio; se corrige acá
  porque el bloque se reescribe igual, y el MUST de "exactamente" pasa a tener un test que lo verifica.
- **MODIFIED** `generator-grounding-estricto-cita-fuentes`: cada cita lleva `text`, el texto exacto
  del fragmento que recibió el modelo; la igualdad exacta del escenario feliz se actualiza y se
  agregan dos escenarios (texto igual al visto por el modelo; sin ids internos ni metadata de ruta).

## MODIFIED Requirements

### Requirement: ragstate-typeddict-define-el-contrato-del-grafo

`RAGState` MUST ser un `TypedDict` con `total=False` (todos los campos opcionales)
definido en `mobeats_kb.rag.state`. MUST incluir exactamente los siguientes 21 campos
con los tipos indicados:

- `question: str` — pregunta del usuario o descripcion del test case
- `collection_ids: tuple[str, ...]` — el alcance RESUELTO del llamador: las colecciones por las que
  filtran ambas ramas de retrieval. Reemplaza al antiguo `project_id: str`, que ya no existe
- `org_id: str` — identificador de la organizacion (del claim JWT, para RLS y OpenSearch)
- `top_k: int` — cantidad de chunks a recuperar (default 10 en el use case)
- `intent: str` — clasificacion del `query_analyzer`: `"query"`, `"validate"`, o `"aggregate"`
  (agregado por `tabular-aggregation-guard`)
- `filters: dict[str, Any]` — filtros extras extraidos por el `query_analyzer` (ej. `source_type`)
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
- **THEN** contiene exactamente los 21 campos listados (question, collection_ids, org_id, top_k, intent, filters, semantic_hits, lexical_hits, reranked_chunks, answer, sources, source_collection_ids, confidence, usage, test_case, is_valid, issues, suggestions, guard_decision, source_formats, guard_degraded), ni uno mas ni uno menos
- **AND** ninguno es requerido (`total=False`) y `RAGState` es subclase de `dict` (verificable con `issubclass(RAGState, dict)`)
- _Verificacion pytest:_ `test_ragstate_has_all_required_fields` (`tests/unit/rag/test_rag_state.py`)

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

#### Scenario: generator con chunks disponibles retorna answer y sources citadas

- **GIVEN** un `LLMPort` mock cuyo `generate` retorna `"Un acorde de Do mayor tiene las notas Do, Mi y Sol [fuente: /docs/teoria/acordes, chunk 3]."`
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
- _Verificacion pytest:_ `test_generator_source_text_is_exactly_the_chunk_text_sent_to_the_model` — **a crear**

#### Scenario: las citas no llevan ids internos ni metadata de ruta

- **GIVEN** chunks con `chunk_id` y `collection_id` no vacíos
- **WHEN** `result = await generator_node(state)`
- **THEN** el conjunto de claves de cada cita es exactamente `{"source_url", "chunk_index", "text"}`
- **AND** ningún valor de `result["sources"]` contiene el `chunk_id` ni el `collection_id`
- _Verificacion pytest:_ `test_generator_sources_carry_no_internal_ids_or_path_metadata` — **a crear**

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
