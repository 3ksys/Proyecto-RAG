# aggregate-query-guard Specification

## Purpose

Detects aggregate-intent questions asked over tabular sources and declines them explicitly
instead of answering from a top-k sample — the answer would be a sample presented as a total,
which directly violates PRD §5.3's grounding rule ("si no hay contexto suficiente, debe
responder explícitamente que no encontró información"). Also instruments detected intent and
source format as telemetry, since aggregate-query volume is currently `NOT MEASURED`. New
capability — no existing spec. No numeric threshold, volume estimate, or chunk-count cap is
specified anywhere below; where a bound is referenced, it names a `Settings` field, not a
literal.

## Requirements

### Requirement: aggregate-intent-is-a-fourth-classifiable-value

The system MUST classify query intent as one of `query`, `validate`, or `aggregate` via the
existing `query_analyzer` LLM tool call — no second LLM call is introduced. Detection MUST be
expressed through a fakeable seam: the analyzer's tool-call result. Every scenario and test for
this requirement MUST be expressible by injecting a known classification result; a scenario
whose assertion depends on a live model call's actual judgment is not a valid test of this
requirement, because intent detection is inherently non-deterministic end to end.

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

### Requirement: refusal-requires-the-tabular-source-conjunction

The refusal path MUST trigger ONLY when BOTH hold: `intent == "aggregate"` AND the retrieved
context is tabular-sourced. Aggregate intent alone MUST NOT trigger refusal — a non-tabular
aggregate question is a distinct, deferred exposure (see below), not something this guard
fixes. The system MUST carry a signal sufficient to determine "is this retrieved context
tabular-sourced" through to the routing decision; the exact field or mechanism carrying that
signal is a design decision — this requirement binds only that the determination is possible
deterministically given a known state.

#### Scenario: aggregate intent over a tabular source is refused

- GIVEN a state with `intent="aggregate"` and retrieved context flagged as tabular-sourced
- WHEN routing after rerank is evaluated
- THEN the state routes to the refusal path, not to the generator

#### Scenario: aggregate intent over a non-tabular source is NOT refused (recorded exposure, not a fixed requirement)

- GIVEN a state with `intent="aggregate"` and retrieved context flagged as non-tabular (e.g.
  meeting transcripts)
- WHEN routing after rerank is evaluated
- THEN the state routes to the generator, exactly as today
- AND this scenario pins CURRENT behavior for a future change to find — the same structural
  failure (a sample answered as a total) remains live for non-tabular aggregates; it is
  deliberately deferred, not guarded, by this change

#### Scenario: single-cell lookup over a tabular source is still answered, not refused

- GIVEN a state with `intent="query"` (not `"aggregate"`) for "¿Cuál es el Saldo del movimiento
  con Registro 12?" over a tabular source
- WHEN routing after rerank is evaluated
- THEN the state routes to the generator
- AND the response is not a decline

#### Scenario: filtered lookup over a tabular source is still answered, not refused

- GIVEN a state with `intent="query"` for "¿Qué movimientos hay en la fecha 2026-03-01?" over a
  tabular source
- WHEN routing after rerank is evaluated
- THEN the state routes to the generator

### Requirement: refusal-response-declines-explicitly-and-guides-reformulation

When the conjunction holds, the system MUST return an `answer` that explicitly states the
limitation — that answering would require every row of the source and retrieval returned only
a sample — and MUST NOT generate a computed number. The `answer` MUST also point toward an
answerable reformulation (e.g. a specific row or a bounded filter). `sources` MUST be `[]`.
`confidence` MUST be `None` — the refusal MUST NOT render a numeric badge, since a number
attached to a non-answer would repeat the exact misreading this change exists to fix.

#### Scenario: dev reproduction returns an explicit decline, not a fabricated total

- GIVEN the dev reproduction question "¿Cuál es el total de débitos del período?" over the
  ingested XLSX, with the analyzer seam faked to `intent="aggregate"` and a tabular-source
  signal
- WHEN the query pipeline runs to completion
- THEN `answer` states the limitation and contains no computed total
- AND `sources == []`
- AND `confidence is None`

### Requirement: intent-and-source-format-are-recorded-as-telemetry

Every query MUST emit the detected `intent` as an OTel span attribute, whether or not the query
is refused — this is what makes future measurement of aggregate-query volume possible (counting
`rag.intent == "aggregate"`); that volume is `NOT MEASURED` today because no query-history table
exists. `intent` was ALREADY emitted before this change (`query_analyzer.py`); this change adds
no new code for it, only the new `"aggregate"` value flowing through the existing attribute.

The source format of the retrieved context MUST be emitted as an OTel span attribute WHENEVER
the aggregate-guard lookup runs — i.e. for every `intent == "aggregate"` query, whether it is
ultimately declined or allowed to proceed (non-tabular source, unknown format, or a degraded
lookup). This requirement does NOT extend the format lookup to `"query"`/`"validate"` queries:
adding that port call to every query is exactly the extra cost/regression-risk design D2/D6
rejected. A refused aggregate query is therefore counted by `rag.guard_decision == "decline"`
on the SAME span that carries the source formats — not by a source-format attribute existing on
every query regardless of intent.

(Previously: an earlier revision of this requirement — since corrected — required the
source-format attribute on every query "whether or not the query is refused", worded broadly
enough to read as "on every query regardless of intent". That is contradicted by the shipped
implementation and its own covering test, which asserts NO guard span exists for an ordinary
`intent="query"` request. The measurement goal this requirement exists to serve — counting how
many aggregate questions arrive, and how many of those are declined — is fully served by
`rag.intent` (every query) plus `rag.guard_decision`/`rag.source_formats` (every aggregate
query) without a per-query format lookup.)

#### Scenario: every query emits the intent attribute, whether or not it is refused

- GIVEN a query resolved via the refusal path (declined aggregate) and a query resolved via the
  generator path (`intent="query"`)
- WHEN each request's OTel span is inspected
- THEN both carry the `intent` attribute — `"aggregate"` for the first, `"query"` for the second

#### Scenario: a refused aggregate query emits source-format attributes on the guard span

- GIVEN a query resolved via the refusal path
- WHEN the `rag.aggregate_guard` span is inspected
- THEN it carries an attribute identifying the source format(s) of the retrieved context
- AND it carries `rag.guard_decision == "decline"`

#### Scenario: an ordinary query does not run the format lookup at all (recorded, not a gap)

- GIVEN a query resolved via the generator path with `intent="query"`
- WHEN the request's OTel spans are inspected
- THEN no `rag.aggregate_guard` span exists for this request — the format lookup runs ONLY for
  `intent == "aggregate"` (design D2/D6: zero cost/regression risk on every other query)
