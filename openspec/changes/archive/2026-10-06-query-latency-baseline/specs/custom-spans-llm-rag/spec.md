# Delta for custom-spans-llm-rag

Base: `openspec/specs/custom-spans-llm-rag/spec.md`. Fuente: brief del orquestador del 2026-10-06
(carril Chico): la latencia de una respuesta tiene que ser atribuible por paso.

- **MODIFIED** `span-rag-retriever-emite-hit-counts-y-embed-model`: el retriever ya no embebe (el
  vector llega en el state, ver `rag-graph §embedder-calcula-el-vector-de-la-pregunta`), y las
  búsquedas tienen span propio.
- **ADDED** `span-rag-embedder-mide-el-embedding-de-la-pregunta`.
- **ADDED** `spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever`.

**Sin cambios, y a propósito:** `rag.retrieval_latency_ms` del span `rag.pipeline` sigue siendo la
duración de `uc.execute()` (`§span-raiz-rag-pipeline-en-query-router`); no se renombra ni redefine.
La duración de cada paso es la duración de su span, no un atributo nuevo.

**Por qué el span del embedding es de nodo y no del adapter.** Es independiente del proveedor
(Bedrock/Cohere u Ollama), y boto3 no está auto-instrumentado, así que hoy la llamada a Bedrock no
tiene ningún span. El span `rag.embedder` envuelve exactamente esa llamada.

## MODIFIED Requirements

### Requirement: span-rag-retriever-emite-hit-counts-y-embed-model

`apps/backend/src/mobeats_kb/rag/nodes/retriever.py` MUST importar `from opentelemetry import trace` y abrir un span `rag.retriever` DENTRO del cuerpo del nodo. El span MUST setear:

- `rag.node` — string literal `"retriever"`
- `rag.semantic_hits_count` — int, `len(semantic_hits)` tras la búsqueda semántica
- `rag.lexical_hits_count` — int, `len(lexical_hits)` tras la búsqueda léxica
- `rag.embed_model` — string, de `getattr(embedding, "_model", "bge-m3")` o equivalente según cómo el nodo accede al modelo del embedding adapter

Como el span se abre DENTRO del contexto del nodo, los spans `rag.semantic_search` y `rag.lexical_search` (ver `§spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever`) MUST ser sus hijos directos, y los spans auto-instrumentados de SQLAlchemy (búsqueda vectorial) y OpenSearch (búsqueda léxica) que ocurren en el `asyncio.gather(...)` MUST descender de `rag.retriever` — la jerarquía de los auto-instrumentados se verifica en el test de integración de F1 (§6.3 del design), no en el unit test de esta capability. El retriever MUST NOT emitir el span del embedding: ese paso ocurre antes, en el nodo `embedder`.

(Previously: el escenario feliz mockeaba el embedding adapter para devolver el vector, porque el
retriever embebía la pregunta; los auto-instrumentados "anidaban bajo" `rag.retriever` sin spans de
búsqueda intermedios.)

#### Scenario: retriever emite span rag.retriever con hit counts correctos

- **GIVEN** el fixture `span_exporter` activo
- **AND** el nodo `retriever` instanciado con mocks: semantic search devuelve 5 chunks; lexical search devuelve 3 chunks
- **AND** un `RAGState` válido con `question = "¿Cómo configuro el SSO?"` y `query_embedding` ya calculado
- **WHEN** `await node(state)`
- **THEN** el span `rag.retriever` está en `get_finished_spans()`
- **AND** `span.attributes['rag.semantic_hits_count'] == 5`
- **AND** `span.attributes['rag.lexical_hits_count'] == 3`
- **AND** `span.attributes['rag.embed_model']` es un string no vacío
- _Verificacion pytest:_ `test_retriever_emits_rag_retriever_span_with_hit_counts` — test EXISTENTE, **fixture modificado** (vector en el state)

#### Scenario: retriever sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **AND** el nodo con mocks de búsqueda
- **WHEN** `await node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_retriever_works_without_tracer_provider`

## ADDED Requirements

### Requirement: span-rag-embedder-mide-el-embedding-de-la-pregunta

El nodo `embedder` MUST abrir un span `rag.embedder` DENTRO del cuerpo del nodo, alrededor de la
llamada `embedding.embed(question)`, con `rag.node = "embedder"`. Su duración es la latencia del
embedding de la pregunta. El span MUST ser hijo del span activo al invocar el grafo (`rag.pipeline`
en `/query`), **hermano** de `rag.query_analyzer` aunque los dos corran concurrentes. MUST NOT llevar
el texto de la pregunta ni el vector.

#### Scenario: embedder emite rag.embedder hermano de rag.query_analyzer

- **GIVEN** el fixture `span_exporter` y el grafo invocado dentro de un span `rag.pipeline`, con ports falsos
- **WHEN** `await graph.ainvoke(state)`
- **THEN** existe un span `rag.embedder` con `rag.node == "embedder"`
- **AND** su padre y el de `rag.query_analyzer` son el span `rag.pipeline`
- **AND** ningún atributo contiene la pregunta
- _Verificacion pytest:_ `test_rag_pipeline_span_nesting_all_spans_share_trace_id` (`tests/unit/observability/test_span_nesting.py:118`) — test EXISTENTE, **cuerpo modificado** (agrega `rag.embedder` a la lista de nodos hijos de `rag.pipeline`)

#### Scenario: embedder sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **WHEN** `await embedder_node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_embedder_works_without_tracer_provider` — **a crear** (`tests/unit/observability/test_rag_node_spans.py`)

### Requirement: spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever

El retriever MUST abrir un span `rag.semantic_search` alrededor de `RetrievalPort.semantic_search` y
un span `rag.lexical_search` alrededor de `SearchPort.lexical_search`, cada uno DENTRO de la rama que
corre en el `asyncio.gather`, de modo que:

- los dos sean hijos directos de `rag.retriever` aunque corran concurrentes;
- sus intervalos de tiempo se **solapen** (la concurrencia se conserva; un span no envuelve el
  `gather` entero);
- `rag.lexical_search` se exporte también cuando la rama léxica degrada (su duración cubre el intento
  fallido); los atributos `rag.lexical_degraded*` siguen en `rag.retriever`;
- cada uno lleve `rag.hits_count` (int) y **ningún** atributo con un identificador de colección, de
  organización ni el texto de la pregunta (misma regla que `§span-raiz-rag-pipeline-en-query-router`).

#### Scenario: los spans de búsqueda son hijos de rag.retriever y se solapan

- **GIVEN** el fixture `span_exporter` y ports de búsqueda falsos que tardan 50 ms cada uno
- **WHEN** `await retriever_node(state)`
- **THEN** `rag.semantic_search` y `rag.lexical_search` tienen como padre el span `rag.retriever`
- **AND** el inicio de cada uno es anterior al fin del otro
- **AND** `rag.hits_count` coincide con lo que devolvió cada port
- _Verificacion pytest:_ `test_retriever_emits_search_spans_parented_and_overlapping` — **a crear**

#### Scenario: la rama léxica degradada igual exporta su span

- **GIVEN** `SearchPort.lexical_search` lanza una excepción
- **WHEN** `await retriever_node(state)`
- **THEN** `rag.lexical_search` está en `get_finished_spans()` con padre `rag.retriever`
- **AND** el nodo retorna `lexical_hits == []`, como hoy
- _Verificacion pytest:_ `test_lexical_search_span_is_exported_when_lexical_degrades` — **a crear**

#### Scenario: ningún span de búsqueda lleva ids de colección ni la pregunta

- **GIVEN** un scope de colecciones con ids conocidos y una pregunta conocida
- **WHEN** `await retriever_node(state)`
- **THEN** ningún valor de atributo de `rag.semantic_search` ni `rag.lexical_search` contiene esos ids, el `org_id` ni la pregunta
- _Verificacion pytest:_ `test_search_spans_never_carry_a_collection_id` — **a crear**

#### Scenario: spans de búsqueda sin TracerProvider no fallan (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **WHEN** `await retriever_node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_retriever_works_without_tracer_provider` — test EXISTENTE, sin cambios
