# Delta: aggregate-query-guard

> **Change:** `inventario-documentos-por-cliente`. El MUST de clasificación enumeraba los intents
> admitidos; el cambio agrega `inventory` (`rag-graph §query-analyzer-clasifica-intent-y-extrae-filtros`).
> El identificador del requirement no se renombra: está citado desde otros specs y tests.

## MODIFIED Requirements

### Requirement: aggregate-intent-is-a-fourth-classifiable-value

The system MUST classify query intent as one of `query`, `validate`, `aggregate`, or `inventory` via
the existing `query_analyzer` LLM tool call — no second LLM call is introduced. Detection MUST be
expressed through a fakeable seam: the analyzer's tool-call result. Every scenario and test for
this requirement MUST be expressible by injecting a known classification result; a scenario
whose assertion depends on a live model call's actual judgment is not a valid test of this
requirement, because intent detection is inherently non-deterministic end to end. `inventory` never
reaches `aggregate_guard`: it is routed to `client_inventory` (`client-document-inventory`).

(Previously, `inventario-documentos-por-cliente`: the closed set was `query`, `validate`, or
`aggregate`.)

#### Scenario: analyzer seam classifies intent=aggregate for a tabular total question

- GIVEN an analyzer seam faked to return `intent="aggregate"` for "¿Cuál es el total de débitos
  del período?"
- WHEN the state is updated after analysis
- THEN `state["intent"] == "aggregate"`

#### Scenario: analyzer seam classifies intent=query for a question that only contains an aggregate-sounding word

- GIVEN an analyzer seam faked to return `intent="query"` for "¿Cuál es el total en la fila con
  Registro 45?" (contains "total" but asks for a single cell)
- WHEN the state is updated after analysis
- THEN `state["intent"] == "query"`
- AND the question is NOT routed to the refusal path

#### Scenario: an inventory intent never reaches the aggregate guard

- GIVEN an analyzer seam faked to return `intent="inventory"` and a spy on the source-format reader
- WHEN the graph runs with `inventory_enabled=True`
- THEN `aggregate_guard` does not run and the source-format reader is never called
- _Verificación pytest:_ `test_inventory_intent_never_reaches_the_aggregate_guard` — **a crear**
