# Delta for custom-spans-llm-rag

Base: `openspec/specs/custom-spans-llm-rag/spec.md`. Fuente: brief del orquestador del 2026-10-07
(carril Chico). **Medir, no arreglar:** el `rag.lexical_search` tarda 2,29 s en signoz-dev
(OpenSearch BM25, HTTP 200, no degradado) contra 11 ms de pgvector. Este cambio separa el tiempo
del servidor de OpenSearch del resto (conexión, TLS, SigV4: el adapter documenta que aiohttp manda
`Connection: close`, `opensearch_adapter.py` ~:160-185). No cambia ninguna búsqueda.

**Dónde se fija el atributo (decidido aquí, consistente con el código):** el adapter
(`OpenSearchAdapter.lexical_search`) lo escribe en el **span actual** con
`trace.get_current_span()`, el mismo patrón que `csv_parser.py:514-517`
(`csv.delimiter_fallback`). Cuando lo llama el retriever, el span actual es `rag.lexical_search`
(abierto dentro de la rama, `_safe_lexical` en `retriever.py`). Se descarta devolver `took` por `SearchPort`: cambia
la firma del port y de todos sus fakes por un dato que es solo telemetría. Se descarta un span
propio del adapter (patrón `llm.generate` de `bedrock_adapter.py:105`): el dato pedido vive en
`rag.lexical_search`, y otro span sería un hijo más que comparar a mano. El nodo `rag` no importa
`infrastructure`.

**¿Qué pierde el usuario?** Nada.

## ADDED Requirements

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
- **WHEN** el retriever ejecuta la rama léxica con ese adapter
- **THEN** `rag.lexical_search` lleva `opensearch.took_ms == 1873` y `rag.hits_count == 2`
- _Verificacion pytest:_ `test_lexical_search_span_carries_opensearch_took_ms` — **a crear** (`tests/unit/adapters/`)

#### Scenario: rama léxica degradada no lleva took

- **GIVEN** un cliente falso que lanza, y en otra parametrización una respuesta con 0 hits que dispara `StaleSearchIndexError`
- **WHEN** el retriever ejecuta la rama léxica
- **THEN** `rag.lexical_search` se exporta sin la clave `opensearch.took_ms` (ausente, no `0`)
- _Verificacion pytest:_ `test_lexical_search_span_has_no_took_when_lexical_degrades` — **a crear**

#### Scenario: respuesta sin took

- **GIVEN** una respuesta falsa sin el campo `took`
- **WHEN** `await adapter.lexical_search(...)` dentro de un span
- **THEN** retorna los hits normalmente y el span no lleva `opensearch.took_ms`
- _Verificacion pytest:_ `test_lexical_search_without_took_sets_no_attribute` — **a crear**

#### Scenario: ningún span del pipeline lleva la pregunta ni un id de colección

- **GIVEN** el grafo real con ports falsos y un adapter léxico que fija `opensearch.took_ms`
- **WHEN** `await graph.ainvoke(state)` dentro de `rag.pipeline`
- **THEN** ningún atributo de ningún span `rag.*` contiene la pregunta ni un id de colección
- _Verificacion pytest:_ `test_no_pipeline_span_carries_the_question_or_a_collection_id` (`tests/unit/observability/test_rag_node_spans.py`) — test EXISTENTE, MUST seguir verde
