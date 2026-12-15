# Delta: custom-spans-llm-rag

> **Change:** `bm25-terminos-de-busqueda` (ticket Tekiio #55910).
> **Causa medida:** la búsqueda léxica (OpenSearch `match`, OR, analizador estándar) buscaba la
> pregunta entera, y ganaban las palabras que solo expresan el pedido: "documentación" tiene
> df=1176 y los chunks de plantilla la repiten 10 veces, así que para "documentación de ripio" el
> chunk de Ripio (df("ripio")=4) quedaba 7º en BM25. Con RRF k=60 top_n=10 y cero solapamiento
> entre ramas, solo sobreviven los 5 primeros de cada una: la respuesta fue "no hay información".
> Medido en dev: quitar stopwords lo EMPEORA (puesto 9); quitar stopwords Y palabras de pedido
> (documentación, info, tenemos, tenés...) pone a Ripio 1º en las tres formulaciones del ticket.
> **Decisión:** el `query_analyzer` extrae esos términos en la MISMA llamada (no una lista fija de
> palabras, por adaptabilidad), y una guarda determinística los valida contra el texto recuperado.

## MODIFIED Requirements

### Requirement: span-rag-retriever-emite-hit-counts-y-embed-model

`apps/backend/src/mobeats_kb/rag/nodes/retriever.py` MUST importar `from opentelemetry import trace` y abrir un span `rag.retriever` DENTRO del cuerpo del nodo semántico (`make_semantic_retriever`). El span MUST setear:

- `rag.node` — string literal `"retriever"`
- `rag.semantic_hits_count` — int, `len(semantic_hits)` tras la búsqueda semántica
- `rag.collection_scope_size` — int, tamaño del conjunto de colecciones del scope
- `rag.embed_model` — string, de `getattr(embedding, "_model", "bge-m3")` o equivalente según cómo el nodo accede al modelo del embedding adapter

Como el span se abre DENTRO del contexto del nodo, el span `rag.semantic_search` (ver `§spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever`) MUST ser su hijo directo, y los spans auto-instrumentados de SQLAlchemy (búsqueda vectorial) MUST descender de `rag.retriever`. `rag.retriever` MUST NOT llevar `rag.lexical_hits_count` ni los atributos `rag.lexical_degraded*`: la rama léxica es otro nodo y su span propio es `rag.lexical_search` — la jerarquía de los auto-instrumentados se verifica en el test de integración de F1 (§6.3 del design), no en el unit test de esta capability. El retriever MUST NOT emitir el span del embedding: ese paso ocurre antes, en el nodo `embedder`.

(Previously, `bm25-terminos-de-busqueda`: el nodo corría las dos búsquedas, `rag.retriever` llevaba
`rag.lexical_hits_count` y los dos spans de búsqueda eran sus hijos.)

(Previously: el escenario feliz mockeaba el embedding adapter para devolver el vector, porque el
retriever embebía la pregunta; los auto-instrumentados "anidaban bajo" `rag.retriever` sin spans de
búsqueda intermedios.)

#### Scenario: retriever emite span rag.retriever con hit counts correctos

- **GIVEN** el fixture `span_exporter` activo
- **AND** los nodos semántico y léxico instanciados con mocks: semantic search devuelve 5 chunks; lexical search devuelve 3 chunks
- **AND** un `RAGState` válido con `question = "¿Cómo configuro el SSO?"` y `query_embedding` ya calculado
- **WHEN** `await node(state)`
- **THEN** el span `rag.retriever` está en `get_finished_spans()`
- **AND** `span.attributes['rag.semantic_hits_count'] == 5`
- **AND** `'rag.lexical_hits_count' not in span.attributes`, y el span `rag.lexical_search` lleva `rag.node == "lexical_retriever"` y `rag.hits_count == 3`
- **AND** `span.attributes['rag.embed_model']` es un string no vacío
- _Verificacion pytest:_ `test_retriever_emits_rag_retriever_span_with_hit_counts` — test EXISTENTE, **cuerpo modificado** (dos nodos)

#### Scenario: retriever sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **AND** el nodo con mocks de búsqueda
- **WHEN** `await node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_retriever_works_without_tracer_provider`

### Requirement: spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever

El nodo semántico MUST abrir un span `rag.semantic_search` alrededor de
`RetrievalPort.semantic_search`, hijo directo de `rag.retriever`. El nodo léxico
(`make_lexical_retriever`) MUST abrir `rag.lexical_search` como **su propio span de nodo**, alrededor
de `SearchPort.lexical_search`, de modo que:

- `rag.lexical_search` sea hermano de `rag.retriever` bajo el span activo del grafo (`rag.pipeline`),
  no su hijo: la rama léxica es otro nodo del grafo;
- en una repregunta, donde las dos búsquedas comparten superstep, los intervalos de
  `rag.semantic_search` y `rag.lexical_search` se **solapen**;
- `rag.lexical_search` lleve `rag.node = "lexical_retriever"`, `rag.hits_count` (int) y
  `rag.collection_scope_size` (int), y se exporte también cuando la rama léxica degrada, con
  `rag.lexical_degraded = true` y `rag.lexical_degraded_reason` **en este mismo span**;
- `rag.semantic_search` lleve `rag.hits_count` (int);
- ninguno lleve un atributo con un identificador de colección, de organización, el texto de la
  pregunta ni la `lexical_query` (misma regla que `§span-raiz-rag-pipeline-en-query-router`).

El nombre `rag.lexical_search` se conserva: los paneles y consultas de trazas que lo leen siguen
valiendo.

(Previously, `bm25-terminos-de-busqueda`: los dos spans eran hijos directos de `rag.retriever`, que
corría las dos búsquedas en un `asyncio.gather`, y los atributos `rag.lexical_degraded*` iban en
`rag.retriever`.)

#### Scenario: en una repregunta los spans de búsqueda se solapan con la jerarquía nueva

- **GIVEN** el fixture `span_exporter`, ports de búsqueda falsos que tardan 50 ms cada uno, y el grafo real con `followup=True` invocado dentro de un span `rag.pipeline`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** `rag.semantic_search` tiene como padre `rag.retriever`, y `rag.retriever` y `rag.lexical_search` tienen como padre `rag.pipeline`
- **AND** el inicio de cada búsqueda es anterior al fin de la otra
- **AND** `rag.hits_count` coincide con lo que devolvió cada port
- _Verificacion pytest:_ `test_retriever_emits_search_spans_parented_and_overlapping` — test EXISTENTE, **cuerpo modificado** (grafo real); y `test_rag_pipeline_span_nesting_all_spans_share_trace_id` (`tests/unit/observability/test_span_nesting.py`) agrega `rag.lexical_search` a los hijos de `rag.pipeline`

#### Scenario: la rama léxica degradada igual exporta su span, con la degradación en él

- **GIVEN** `SearchPort.lexical_search` lanza una excepción
- **WHEN** `await lexical_retriever(state)`
- **THEN** `rag.lexical_search` está en `get_finished_spans()` con `rag.lexical_degraded == true`, `rag.lexical_degraded_reason == "RuntimeError"` y sin `opensearch.took_ms`
- **AND** el nodo retorna `lexical_hits == []`, como hoy
- _Verificacion pytest:_ `test_lexical_search_span_is_exported_when_lexical_degrades` — test EXISTENTE, **cuerpo modificado**

#### Scenario: ningún span de búsqueda lleva ids de colección, la pregunta ni los términos

- **GIVEN** un scope de colecciones con ids conocidos, una pregunta conocida y una `lexical_query` conocida
- **WHEN** corren los dos nodos de búsqueda
- **THEN** ningún valor de atributo de `rag.retriever`, `rag.semantic_search` ni `rag.lexical_search` contiene esos ids, el `org_id`, la pregunta ni la `lexical_query` (que sí llegó a `lexical_search`)
- _Verificacion pytest:_ `test_search_spans_never_carry_a_collection_id` — test EXISTENTE, **cuerpo modificado**

#### Scenario: spans de búsqueda sin TracerProvider no fallan (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **WHEN** corren los dos nodos de búsqueda
- **THEN** retornan su delta sin lanzar excepción
- _Verificacion pytest:_ `test_retriever_works_without_tracer_provider` — test EXISTENTE, **cuerpo modificado** (dos nodos)

### Requirement: lexical-search-expone-el-took-del-servidor

Cuando `OpenSearchAdapter.lexical_search` recibe una respuesta de búsqueda y termina con éxito,
MUST fijar en el span actual el atributo `opensearch.took_ms` (int) igual al campo `took` de esa
respuesta. Cuando la llamada falla —excepción del cliente, índice que no puede responder
(`StaleSearchIndexError`) o cualquier otra causa que haga degradar la rama léxica— el atributo MUST
quedar **ausente** (nunca `0`). Si la respuesta no trae un `took` entero, MUST quedar ausente. Sin
`TracerProvider` MUST ser un no-op sin excepción. Ningún atributo nuevo MUST llevar ids de
colección, `org_id` ni la pregunta. `rag.hits_count` ya existe en `rag.lexical_search`
(`§spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever`) y no cambia.

#### Scenario: el took de la respuesta llega al span rag.lexical_search

- **GIVEN** el fixture `span_exporter` y un cliente OpenSearch falso cuya respuesta trae `took: 1873` y dos hits
- **WHEN** el nodo `lexical_retriever` ejecuta la búsqueda con ese adapter
- **THEN** `rag.lexical_search` lleva `opensearch.took_ms == 1873` y `rag.hits_count == 2`
- _Verificacion pytest:_ `test_lexical_search_span_carries_opensearch_took_ms` (`tests/unit/adapters/test_opensearch_took_attribute.py`)

#### Scenario: rama léxica degradada no lleva took

- **GIVEN** un cliente falso que lanza, y en otra parametrización una respuesta con 0 hits que dispara `StaleSearchIndexError`
- **WHEN** el nodo `lexical_retriever` ejecuta la búsqueda
- **THEN** `rag.lexical_search` se exporta con `rag.lexical_degraded == true` y sin la clave `opensearch.took_ms` (ausente, no `0`)
- _Verificacion pytest:_ `test_lexical_search_span_has_no_took_when_lexical_degrades`

#### Scenario: respuesta sin took

- **GIVEN** una respuesta falsa sin el campo `took`
- **WHEN** `await adapter.lexical_search(...)` dentro de un span
- **THEN** retorna los hits normalmente y el span no lleva `opensearch.took_ms`
- _Verificacion pytest:_ `test_lexical_search_without_took_sets_no_attribute`

#### Scenario: ningún span del pipeline lleva la pregunta ni un id de colección

- **GIVEN** el grafo real con ports falsos, un adapter léxico que fija `opensearch.took_ms` y un analyzer que devuelve `search_terms` que sobreviven a la guarda
- **WHEN** `await graph.ainvoke(state)` dentro de `rag.pipeline`
- **THEN** ningún atributo de ningún span `rag.*` contiene la pregunta, un id de colección ni la `lexical_query`, y `rag.query_analyzer` lleva `rag.search_terms.applied == true`
- _Verificacion pytest:_ `test_no_pipeline_span_carries_the_question_or_a_collection_id` (`tests/unit/observability/test_rag_node_spans.py`) — test EXISTENTE, **cuerpo modificado** (términos de búsqueda)

## ADDED Requirements

### Requirement: span-query-analyzer-marca-los-terminos-de-busqueda

El span `rag.query_analyzer` MUST setear `rag.search_terms.applied` (bool): `true` sólo si el nodo
escribió `lexical_query`; y `rag.search_terms.dropped` (int): cuántos tokens de `search_terms`
rechazó la guarda por no aparecer en el texto recuperado (`0` cuando el campo falta o se ignoró
entero). Ningún atributo MUST llevar el texto de `search_terms`, de `lexical_query` ni de la pregunta:
solo tamaños y flags, como el resto de este span.

#### Scenario: el span marca los términos sin su texto

- **GIVEN** el fixture `span_exporter` y `question = "documentación de ripio"`
- **WHEN** el analyzer devuelve `search_terms = "ripio wallet cripto"`, o `"wallet"`, o ningún `search_terms`, o uno en blanco
- **THEN** `rag.search_terms.applied` es `true`/`false`/`false`/`false` y `rag.search_terms.dropped` es `2`/`1`/`0`/`0`
- **AND** ningún atributo contiene `ripio`, `wallet` ni `documentación`
- _Verificacion pytest (mutación: no contar los descartados):_ `test_query_analyzer_span_marks_the_search_terms_without_their_text` (`tests/unit/observability/test_rag_node_spans.py`)
