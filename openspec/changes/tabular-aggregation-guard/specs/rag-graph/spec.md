# Delta for rag-graph

## MODIFIED Requirements

### Requirement: ragstate-typeddict-define-el-contrato-del-grafo

`RAGState` MUST be a `TypedDict` with `total=False` (all fields optional), defined in
`mobeats_kb.rag.state`. It MUST include exactly the same fields as before, with these changes:

- `intent: str` — classification from `query_analyzer`: `"query"`, `"validate"`, or
  `"aggregate"` (new value).
- The state MUST carry a signal sufficient for `route_after_rerank` to determine whether the
  retrieved context is tabular-sourced. The concrete field name and type are a design decision;
  this requirement binds only that the signal exists and is testable by injecting a known state.

All other fields (`question`, `project_id`, `org_id`, `top_k`, `filters`, `semantic_hits`,
`lexical_hits`, `reranked_chunks`, `answer`, `sources`, `confidence`, `is_valid`, `issues`) are
unchanged from the current spec.

(Previously: `intent` allowed only `"query"` or `"validate"`; no field carried a tabular-source
signal.)

#### Scenario: RAGState accepts intent="aggregate"

- GIVEN a state update `{"intent": "aggregate"}`
- WHEN the state is inspected
- THEN `state["intent"] == "aggregate"` without raising

#### Scenario: RAGState still accepts partial updates for query and validate intents (unchanged)

- GIVEN an initial state `{"question": "q", "project_id": "p", "org_id": "o", "top_k": 10}`
- WHEN `state.update({"intent": "query", "filters": {}})`
- THEN the resulting state contains both original and new fields without error

### Requirement: query-analyzer-clasifica-intent-y-extrae-filtros

`make_query_analyzer(llm: LLMPort) -> AsyncCallable` MUST return an async function that calls
`llm.generate_tool` with the `analyze_query` tool, whose `intent` enum is now
`["query", "validate", "aggregate"]`. The node MUST return
`{"intent": result["intent"], "filters": result.get("filters", {})}` for all three values.
Everything else is unchanged: no second LLM call; the node MUST NOT import `infrastructure` or
the `anthropic` SDK; errors raised by `llm.generate_tool` (`LLMUnavailableError`,
`LLMResponseError`) MUST propagate uncaught (fail-closed — the router handles it).

(Previously: the `analyze_query` tool's `intent` enum was `["query", "validate"]` only.)

#### Scenario: query_analyzer classifies intent=query with empty filters (unchanged)

- GIVEN an `LLMPort` mock whose `generate_tool` returns `{"intent": "query", "filters": {}}`
- WHEN `result = await query_analyzer_node(state)`
- THEN `result["intent"] == "query"` and `result["filters"] == {}`

#### Scenario: query_analyzer classifies intent=validate (unchanged)

- GIVEN an `LLMPort` mock whose `generate_tool` returns
  `{"intent": "validate", "filters": {"source_type": "spec"}}`
- WHEN `result = await query_analyzer_node(state)`
- THEN `result["intent"] == "validate"` and `result["filters"] == {"source_type": "spec"}`

#### Scenario: query_analyzer classifies intent=aggregate (new)

- GIVEN an `LLMPort` mock whose `generate_tool` returns `{"intent": "aggregate", "filters": {}}`
  for "¿Cuál es el total de débitos del período?"
- WHEN `result = await query_analyzer_node(state)`
- THEN `result["intent"] == "aggregate"`

#### Scenario: query_analyzer propagates LLMUnavailableError uncaught (unchanged)

- GIVEN an `LLMPort` mock whose `generate_tool` raises `LLMUnavailableError`
- WHEN `await query_analyzer_node(state)`
- THEN the exception propagates uncaught, unmodified

#### Scenario: query_analyzer defaults filters to empty dict when absent (unchanged)

- GIVEN an `LLMPort` mock that returns `{"intent": "query"}` (no `"filters"` key)
- WHEN `result = await query_analyzer_node(state)`
- THEN `result["filters"] == {}`

### Requirement: route-functions-son-puras-y-deterministas

Routing functions `route_by_intent(state: RAGState) -> str`, `route_after_rerank(state: RAGState)
-> str`, and `route_after_guard(state: RAGState) -> str` MUST remain pure (no side effects, no
I/O, no async calls) — each routing decision MUST be expressible purely as a function of
already-recorded state. `route_by_intent` MUST still return `"retriever"` for every intent
value, including `"aggregate"`.

Tabularity is only knowable AFTER an async source-format lookup, which a pure route function
cannot perform. The mechanism is therefore split across TWO pure functions plus one node, in
this order: `route_after_rerank` routes on INTENT ALONE, sending `"aggregate"` to a distinct
routing value (identifying the guard node, name assigned by design) UNCONDITIONALLY — it does
NOT consult tabularity at all. A separate node (name assigned by design) performs the
source-format lookup and records its decision into state. `route_after_guard` then routes on
THAT recorded decision alone (also pure) to pick between the refusal path and `"generator"`.

`route_after_rerank` MUST return `"generator"` for `intent == "query"`, `"validator"` for
`intent == "validate"`, and the guard-node routing value for `intent == "aggregate"` — for any
other intent value it MUST raise `ValueError`. `route_after_guard` MUST return the refusal
routing value when the recorded guard decision is "decline", and `"generator"` when it is
"proceed" — for any other recorded decision it MUST raise `ValueError`. The END-TO-END outcome
(what a caller observes from `build_graph().ainvoke()`) MUST be: an aggregate question over a
tabular source is refused; an aggregate question over a non-tabular source reaches the
generator (recorded exposure, not refused — see the aggregate-query-guard spec).

(Previously: `route_after_rerank` returned `"generator"` for `"query"`, `"validator"` for
`"validate"`, and raised `ValueError` for any other value. An earlier revision of this
requirement — since corrected — incorrectly described tabularity as resolved upstream of
`route_after_rerank` and recorded into state before it runs; that is impossible for a pure
function given an async lookup, and does not match the shipped implementation.)

#### Scenario: route_by_intent always goes to retriever, including for aggregate (extended)

- GIVEN `state_query`, `state_validate`, `state_aggregate` with each respective intent
- WHEN `route_by_intent` is called on each
- THEN all three return `"retriever"`

#### Scenario: route_after_rerank routes query/validate as before (unchanged)

- GIVEN `state_query = {"intent": "query"}` and `state_validate = {"intent": "validate"}`
- WHEN `route_after_rerank` is called on each
- THEN the first returns `"generator"` and the second returns `"validator"`

#### Scenario: route_after_rerank routes aggregate intent to the guard node unconditionally (new)

- GIVEN `state_aggregate = {"intent": "aggregate"}` — no tabularity signal present or needed
- WHEN `route_after_rerank(state_aggregate)`
- THEN it returns the guard-node routing value, distinct from `"generator"` and `"validator"`,
  REGARDLESS of any tabular-source information (which does not exist yet at this point)

#### Scenario: route_after_guard routes a decline decision to the refusal path (new)

- GIVEN `state_declined = {"guard_decision": "decline"}` (set by the guard node after its lookup)
- WHEN `route_after_guard(state_declined)`
- THEN it returns the refusal routing value

#### Scenario: route_after_guard routes a proceed decision to generator, including non-tabular aggregates (new)

- GIVEN `state_proceed = {"guard_decision": "proceed"}` (set by the guard node — e.g. because
  the retrieved source was non-tabular, or unknown/missing content_type, or the lookup itself
  degraded per D3 fail-open)
- WHEN `route_after_guard(state_proceed)`
- THEN it returns `"generator"` — this is how a non-tabular aggregate question reaches the
  generator end-to-end (recorded exposure, not refused, not a defect this change fixes)

#### Scenario: route_after_rerank with unknown intent still raises ValueError (unchanged)

- GIVEN `state_unknown = {"intent": "unknown_intent"}`
- WHEN `route_after_rerank(state_unknown)`
- THEN it raises `ValueError` naming the received intent

#### Scenario: route_after_guard with unknown decision raises ValueError (new)

- GIVEN `state_unknown_decision = {"guard_decision": "something_else"}`
- WHEN `route_after_guard(state_unknown_decision)`
- THEN it raises `ValueError` naming the received decision

### Requirement: confidence-heuristica-rrf-en-state

`confidence` MUST still be computed by the `reranker` node exactly as before —
`min(1.0, top1_rrf_score / NORM)` where `NORM = 2/(60+1)`, `0.0` when `reranked_chunks` is
empty — the formula is unchanged by this delta. This state contract MUST document that the
value measures retrieval agreement between the semantic and lexical rankings; it MUST NOT be
described or consumed as a measure of answer correctness or context sufficiency. When the graph
resolves through the refusal path (aggregate intent over a tabular source), the graph's final
`confidence` MUST be `None`, overriding whatever the reranker computed — the refusal MUST NOT
surface a numeric badge.

(Previously: `confidence` was always a `float` after the reranker on every path, with no
documented semantics and no override for any refusal path.)

#### Scenario: query path still includes confidence as a float (unchanged)

- GIVEN a graph with a fake reranker setting `confidence=0.75`
- WHEN `result = await graph.ainvoke(state)` on the query path
- THEN `result["confidence"] == 0.75` and `type(result["confidence"]) is float`

#### Scenario: query path with no hits still returns confidence=0.0 (unchanged)

- GIVEN a graph with a fake reranker setting `confidence=0.0` and `reranked_chunks=[]`
- WHEN `result = await graph.ainvoke(state)`
- THEN `result["confidence"] == 0.0`
- AND `result["answer"]` declares insufficient context

#### Scenario: refusal path overrides confidence to None (new)

- GIVEN a graph where the analyzer fake sets `intent="aggregate"` over a tabular source
- WHEN `result = await graph.ainvoke(state)`
- THEN `result["confidence"] is None`, regardless of what the reranker computed
