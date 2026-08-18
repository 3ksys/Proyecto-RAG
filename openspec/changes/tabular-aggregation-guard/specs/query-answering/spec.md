# Delta for query-answering

## ADDED Requirements

### Requirement: aggregate-refusal-has-a-distinct-response-shape

When the RAG graph resolves through the aggregate-over-tabular-source refusal path,
`QueryKnowledgeUseCase.execute` MUST return `answer` containing the explicit decline (states
the limitation and points to an answerable reformulation), `sources: []`, and
`confidence: None`. This is a distinct trigger from the existing 0-hits case
(`respuesta-sin-contexto-suficiente-declara-falta-de-info`, where `confidence` is `0.0`): here
retrieval MAY have returned many relevant hits — the failure is that an aggregate answer needs
every row and only a sample was retrieved, not that no relevant context was found. The two cases
MUST remain distinguishable by `confidence` (`None` for refusal vs. `0.0` for no-hits).

#### Scenario: execute returns the refusal shape when the graph resolves through the refusal path

- GIVEN a graph mock that resolves `ainvoke` with
  `{"answer": "Esta pregunta requeriría sumar todas las filas...", "sources": [], "confidence": None}`
- AND `QueryKnowledgeUseCase` built with mock ports
- WHEN `await uc.execute(question="total de débitos", project_id="p1", org_id="org1", top_k=5)`
- THEN the result contains `sources == []` and `confidence is None`
- AND `answer` contains the decline text produced by the graph

#### Scenario: refusal confidence=None is distinguishable from no-hits confidence=0.0

- GIVEN two graph mocks: one resolving with `confidence=None` (refusal) and one resolving with
  `confidence=0.0` (no hits)
- WHEN `execute` is called against each
- THEN the two results are distinguishable by `confidence` (`None` vs. `0.0`) even though both
  have `sources == []`

## MODIFIED Requirements

### Requirement: query-response-expone-confidence

`QueryResponse` in `api/schemas/query.py` MUST expose `confidence: float | None` (default
`None`, additive — existing tests constructing `QueryResponse` without `confidence` MUST keep
passing unmodified). The schema's documentation (docstring or `Field(description=...)`) MUST
state, not merely SHOULD state, that the value derives from retrieval-fusion RRF scores and
measures retrieval agreement between the semantic and lexical top-1 chunk — it MUST NOT be
documented or presented as a measure of answer correctness, context sufficiency, or arithmetic
validity of anything the LLM computed from the retrieved chunks. No API surface MUST call this
value "answer confidence."

(Previously: the field's documentation only SHOULD have disclosed that it derives from RRF
scores and is not LLM faithfulness; the stronger disclaimer — not context sufficiency, not
arithmetic validity — was not stated.)

#### Scenario: QueryResponse accepts confidence as an optional field defaulting to None (unchanged)

- GIVEN the `QueryResponse` class
- WHEN `r = QueryResponse(answer="a", sources=[], status="ok")` (no `confidence` passed)
- THEN `r.confidence is None` without raising

#### Scenario: QueryResponse serializes confidence correctly when provided (unchanged)

- GIVEN `r = QueryResponse(answer="a", sources=[], status="ok", confidence=0.75)`
- WHEN `r.model_dump()`
- THEN the dict contains `{"confidence": 0.75, ...}`

#### Scenario: the schema's documented semantics disclose retrieval agreement, not answer confidence (new)

- GIVEN the `QueryResponse.confidence` field definition
- WHEN its docstring or `Field(description=...)` is inspected
- THEN it states the value measures retrieval-fusion agreement
- AND it does not claim the value measures answer correctness, context sufficiency, or
  arithmetic validity
