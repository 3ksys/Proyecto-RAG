# Delta: custom-spans-llm-rag

> **Change:** `inventario-documentos-por-cliente`. Tres spans nuevos (regla de apply: spans OTel
> requeridos en código nuevo) y la exclusividad de ruteo pasa a enunciarse por intent, porque una
> request `/query` ya no activa siempre el generador.

## MODIFIED Requirements

### Requirement: ruteo-condicional-generator-vs-validator-exclusivo

El grafo RAG (`graph.py`, función `route_after_rerank`) rutea exclusivamente: un turno con intent
`query` activa el nodo `generator` y NO el nodo `validator`; una request `/validate` activa el nodo
`validator` y NO el nodo `generator`; un turno con intent `inventory` e inventario habilitado activa
`client_inventory` y NI `generator` NI `validator`. Los spans emitidos DEBEN reflejar esta
exclusividad — un span `rag.generator` y un span `rag.validator` nunca deben coexistir en la misma
traza, y un span `rag.client_inventory` nunca debe coexistir con ninguno de los dos.

(Previously, `inventario-documentos-por-cliente`: la exclusividad se enunciaba por endpoint —"una
request `/query` activa el nodo `generator`"— y no existía `client_inventory`.)

#### Scenario: una request /query produce span rag.generator y NO span rag.validator

- **GIVEN** el fixture `span_exporter` activo
- **AND** el pipeline RAG completo instanciado con mocks (LLM mockeado, chunks fake)
- **AND** un `RAGState` de entrada con `intent = "query"` (path de generación)
- **WHEN** el grafo ejecuta con `route_after_rerank` eligiendo el nodo `generator`
- **THEN** `exporter.get_finished_spans()` contiene un span con `name == 'rag.generator'`
- **AND** NO existe ningún span con `name == 'rag.validator'` en `get_finished_spans()`
- _Verificacion pytest:_ `test_query_intent_produces_generator_span_not_validator`

#### Scenario: una request /validate produce span rag.validator y NO span rag.generator

- **GIVEN** el fixture `span_exporter` activo
- **AND** el pipeline RAG completo instanciado con mocks
- **AND** un `RAGState` de entrada con `intent = "validate"` (path de validación)
- **WHEN** el grafo ejecuta con `route_after_rerank` eligiendo el nodo `validator`
- **THEN** `exporter.get_finished_spans()` contiene un span con `name == 'rag.validator'`
- **AND** NO existe ningún span con `name == 'rag.generator'` en `get_finished_spans()`
- _Verificacion pytest:_ `test_validate_intent_produces_validator_span_not_generator`

#### Scenario: un inventario produce span rag.client_inventory y ningún span de generación ni validación

- **GIVEN** el fixture `span_exporter`, el grafo con `inventory_enabled=True` y un analyzer que clasifica `inventory`
- **WHEN** el grafo ejecuta
- **THEN** existe un span `rag.client_inventory` y no existe ningún `rag.generator` ni `rag.validator`
- _Verificacion pytest:_ `test_inventory_intent_produces_client_inventory_span_only` — **a crear**

## ADDED Requirements

### Requirement: spans-del-catalogo-del-inventario-y-de-la-descarga

MUST existir estos spans, abiertos dentro del cuerpo de la función que miden, con estos atributos y
**ningún** nombre de cliente, mención, evidencia, nombre de archivo, ruta relativa ni sensibilidad:

| Span | Atributos permitidos |
|---|---|
| `rag.client_inventory` | conteo de clientes listados, conteo de documentos contados, `partial` (bool), `filtered` (bool), `matched` (conteo de clientes que coincidieron con la mención) |
| `client_extraction.run` | desenlace (`done`, `retryable`, `failed`, `skipped`), ítems aceptados, ítems rechazados (sin tokens: `LLMPort.generate_tool` no reporta uso; el costo lo informa el backfill como estimación) |
| `source.download` | `outcome`, bytes, `source.download.denied` (bool), `source.download.ratelimit_degraded` (bool) |

`source.download` MUST NOT llevar ids de actor ni de colección (misma regla que `query_turn.py`), y
una denegación MUST NOT llevar su motivo. El span `rag.query_analyzer` MUST NOT llevar el texto de
`client_mention`.

#### Scenario: el span del inventario no nombra clientes

- **GIVEN** el fixture `span_exporter` y un inventario que lista "López Hermanos" filtrado por la mención "lopez"
- **WHEN** corre el nodo
- **THEN** el span `rag.client_inventory` tiene `filtered = true` y `matched = 1`, y ningún atributo de ningún span contiene "López", "lopez" ni el nombre de un documento
- _Verificacion pytest:_ `test_client_inventory_span_carries_counts_never_names` — **a crear**

#### Scenario: el span de descarga no lleva actor, colección ni motivo

- **GIVEN** el fixture `span_exporter`
- **WHEN** se completa una descarga y se deniega otra
- **THEN** los dos spans `source.download` tienen solo los atributos permitidos, la denegada con `denied = true`, y ninguno contiene el `sub`, un `collection_id` ni un motivo
- _Verificacion pytest:_ `test_source_download_span_has_only_allowed_attributes` — **a crear**

#### Scenario: la mención de cliente no llega al span del analyzer

- **GIVEN** el fixture `span_exporter` y un analyzer que devuelve `intent = "inventory"` con `client_mention = "Ripio"`
- **WHEN** corre el nodo
- **THEN** ningún atributo de `rag.query_analyzer` contiene "Ripio"
- _Verificacion pytest:_ `test_query_analyzer_span_never_carries_the_client_mention` — **a crear**
