# Delta for rag-graph

Base: `openspec/specs/rag-graph/spec.md`. Fuente: brief del orquestador del 2026-10-07 (carril
Chico). Defecto observado en dev: una respuesta mostró el texto crudo
`(source: Copia_de_PRIMERO_PASOS_TEKIIO.pdf)` en vez de un chip de cita. Causa: el system prompt
pedía "Cita la fuente (source_url)" sin decir con qué marcador, y el contexto rotulaba cada
fragmento como `[i] (fuente: <source_url>)`, así que el modelo copiaba paréntesis. El frontend
solo reconoce corchetes (`chat-query §las-citas-inline-aceptan-corchetes-y-parentesis-resueltos`).

**Fuera de alcance:** el `validator` rotula su contexto como `(source: …)` (`validator.py:101`),
pero su salida es un tool call (`is_valid`, `issues`) que no se renderiza como respuesta con
citas. No cambia.

## MODIFIED Requirements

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
- _Verificacion pytest:_ `test_system_prompt_states_the_exact_citation_marker_the_frontend_parses` — **a crear**. Contraparte frontend: `test_parses_the_exact_marker_the_generator_is_told_to_emit`

#### Scenario: el contexto rotula cada fragmento con el marcador literal

- **GIVEN** 2 chunks con `source_url` `Copia_de_PRIMERO_PASOS_TEKIIO.pdf` y `/docs/b`
- **WHEN** `await generator_node(state)` captura el user message
- **THEN** el user message contiene `[source: Copia_de_PRIMERO_PASOS_TEKIIO.pdf]` y `[source: /docs/b]`
- **AND** no contiene `(fuente:` ni `(source:`
- _Verificacion pytest:_ `test_context_labels_each_chunk_with_the_literal_citation_marker` — **a crear**

#### Scenario: generator propaga LLMResponseError sin capturarlo

- **GIVEN** un `LLMPort` mock cuyo `generate` lanza `LLMResponseError`
- **WHEN** `await generator_node(state)`
- **THEN** la excepcion `LLMResponseError` se propaga al caller sin ser capturada
- _Verificacion pytest:_ `test_generator_propagates_llm_response_error`
