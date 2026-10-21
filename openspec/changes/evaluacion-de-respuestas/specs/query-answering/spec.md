# Delta for query-answering

Base: `openspec/specs/query-answering/spec.md`. Fuente: `explore.md` P2/P4 y el brief del
orquestador (carril Medio, sin `proposal` ni `design`).

**Por qué.** `_shape_result` (`application/use_cases/query_knowledge.py:225-250`) es una lista
blanca explícita y hoy descarta `retrieval_question`, así que la reescritura de una repregunta no es
observable fuera del grafo. La herramienta de evaluación (`rag-evaluation
§reporte-json-comparable-fuera-del-repo`) necesita reportarla por turno. Se expone como clave
**server-only**, igual que `source_collection_ids`.

**Sin cambio** en `execute-retorna-answer-sources-confidence` (exige "al menos" sus claves; una clave
más no lo contradice), en `contrato-completo-post-query-json-schema` (la respuesta se arma campo por
campo en `api/query_turn.py`, no volcando el resultado) ni en `router-composition-root-...`: este
cambio NO toca `query_turn.py`.

## ADDED Requirements

### Requirement: el-resultado-del-use-case-expone-retrieval-question-solo-del-lado-del-servidor

El resultado de `QueryKnowledgeUseCase` (el estado de `Completed` y el retorno de `execute`) MUST
incluir `retrieval_question: str`: la reescritura autónoma cuando el analizador de una repregunta la
produjo, y la pregunta tal como se escribió en cualquier otro caso (primera pregunta, reescritura
vacía o rechazada). La clave es **server-only**: MUST NOT aparecer en la respuesta de `POST /query`,
en ningún evento SSE de `POST /query/stream` (`sources`, `delta`, `final`, `error` ni ningún otro) ni
persistirse en `conversation_messages`. La prohibición de llevar la reescritura en atributos de span
(`rag-graph`, escenario del límite de 1000 caracteres) no cambia.

#### Scenario: el resultado lleva la pregunta de retrieval

- **GIVEN** un grafo falso cuyo analizador reescribe `"¿y el segundo?"` como `"segundo paso del alta"`
- **WHEN** se consume `uc.stream(...)` con historial, y por separado sin historial con `"q"`
- **THEN** el estado de `Completed` trae `retrieval_question == "segundo paso del alta"` en el primero y `== "q"` en el segundo
- _Verificación pytest (unit):_ `test_use_case_result_carries_the_retrieval_question` — **a crear**

#### Scenario: /query no devuelve la reescritura

- **GIVEN** una repregunta cuyo analizador falso reescribe a `REESCRITURA-CENTINELA`, con respuesta y fuentes que no contienen ese literal
- **WHEN** `POST /query`
- **THEN** el cuerpo JSON no contiene la clave `retrieval_question` ni el literal `REESCRITURA-CENTINELA` en ningún nivel
- _Verificación pytest:_ `test_query_response_never_carries_the_retrieval_question` — **a crear**

#### Scenario: /query/stream no emite la reescritura en ningún evento

- **GIVEN** la misma repregunta por `POST /query/stream`
- **WHEN** se lee el stream completo hasta `final`
- **THEN** ningún evento contiene la clave `retrieval_question` ni el literal `REESCRITURA-CENTINELA`
- **AND** la fila del turno en `conversation_messages` tampoco contiene el literal
- _Verificación pytest:_ `test_query_stream_events_never_carry_the_retrieval_question` — **a crear**
