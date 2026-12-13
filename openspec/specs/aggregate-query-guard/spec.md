# Spec: aggregate-query-guard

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
- _Verificación pytest:_ `test_inventory_intent_never_reaches_the_aggregate_guard`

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

**Errata (post-apply-review correction, `RELI-002` in the 4R ledger):** an earlier revision of
this requirement — since corrected — required the source-format attribute on every query
"whether or not the query is refused", worded broadly enough to read as "on every query
regardless of intent". That is contradicted by the shipped implementation and its own covering
test, which asserts NO guard span exists for an ordinary `intent="query"` request. The
measurement goal this requirement exists to serve — counting how many aggregate questions
arrive, and how many of those are declined — is fully served by `rag.intent` (every query) plus
`rag.guard_decision`/`rag.source_formats` (every aggregate query) without a per-query format
lookup. The error was in the delta spec's own wording, not in the implementation; the code was
right and the paper was wrong.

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

---

## Archived — provenance and post-merge status

**Origin**: `openspec/changes/tabular-aggregation-guard/specs/aggregate-query-guard/spec.md`
(the delta IS the full spec — no prior main spec existed for this capability, so it was copied
here directly with no merge resolution, per archive convention). Change also touched
`rag-graph`, `query-answering`, `hybrid-search-fusion`, and `chat-query` (see those specs for
the routing, response-shape, and UI relabel requirements this capability depends on).

**Review evidence**: full 4R bounded review
(`openspec/changes/tabular-aggregation-guard/reviews/ledger.md`), triggered by the
`rag/graph.py` chokepoint rule, not by size. 1 CRITICAL + 9 WARNING + 4 SUGGESTION, 14/14
closed. Scoped fix-delta validator returned `escalate` on a fix-CAUSED CRITICAL (sprig's Helm
`default` silently discarding `aggregateGuardEnabled: false`), resolved by explicit maintainer
authorization and verified by execution in all three render directions. **No content-bound
`receipt.json` exists** — this review was orchestrated directly with the four lens agents
rather than through native review tooling; lifecycle gates have no receipt to validate for this
change, and durable receipt reuse must not be claimed.

**Dev validation (post-merge, on `dev` at `001ded2`):**

- The query that previously returned a fabricated total (`17,395,265.76` at confidence `0.90`
  — an order of magnitude wrong; row 35 of the source alone holds `Debe = 2.01E+08`) now
  returns an explicit refusal naming the mechanism and guiding reformulation, with the badge
  rendering "Sin dato" (`confidence=null`) and no sources listed.
- **No over-refusal**, the change's highest-severity risk: a single-cell lookup ("registro
  1800036901, saldo") still answers `-1039568088.52` at `0.98` from one source, byte-identical
  to the pre-change result. Intent classified `query`, not `aggregate`.
- **No retrieval regression** despite the change touching `retrieval_port.py`,
  `retrieval_adapter.py`, and `reranker.py`.
- A false alarm was raised and resolved during validation: the same single-cell lookup WITHOUT
  its filename prefix returned "not found" at `0.50` with unrelated sources. That is the
  pre-existing ranking/disambiguation weakness (see Open items below), not a regression —
  distinguished by one decisive re-query. It accidentally demonstrated the relabel's value: the
  `0.50` that used to read as answer confidence now reads "Concordancia media de búsqueda",
  correctly signalling that the search had not converged.

**Test evidence**: `KB_REQUIRE_INTEGRATION=1 uv run pytest` on the final tree — 1467 passed, 1
skipped, exit 0, 2966.96s, coverage 89%. `ruff check .`, `ruff format --check .` (289 files),
`mypy src` (136 files), `lint-imports` (3 contracts) all green. Frontend: 489 passed, 2
pre-existing skips, 0 failures. `helm lint` clean; the kill switch verified rendering in all
three directions. Delivered 507 production lines, ~1,544 test lines, single PR with
`size:exception` recorded, four commits.

**Open items (carried forward):**

- **Aggregate-query volume remains unmeasured — and that is the design.** This capability's
  telemetry (`rag.intent`, already emitted on every query) is the instrument that will finally
  measure it. Four deferred options — retrieve-all-rows for a bounded source, ingest-time
  precomputed aggregates, a structured-query path, and completeness-aware confidence
  recalibration — are gated on that measurement, with the decision criterion recorded in
  `design.md`. Constraint on retrieve-all: no per-source size cap exists today, XLSX can
  legally reach 220,000 rows / 80 MiB (`xlsx-ingestion-memory-bound`), and the dev JSON source
  is already 8,485 chunks.
- **Non-tabular aggregates stay unguarded by construction** — recorded exposure, not a defect.
  Not yet retested in dev (a `.docx` aggregate should NOT be declined).
- **The ranking/disambiguation weakness** (a query that does not name its source pulls
  unrelated documents) is pre-existing and now more visible, not worse, thanks to the honest
  `retrieval_agreement` label. Worth its own future change.
- Wiring `useTranslations` into `ConfidenceBadge` remains pre-existing debt (see `chat-query` —
  the badge hardcoded its wording before this change).
- Two stale descriptive phrases remain inside `verify.md`'s frozen as-reviewed record,
  contradicted by later lines in the same file and by `ledger.md`; recorded as `info` only.

**Follow-on**: the next roadmap item is `ingest-csv-source-type` (then PPTX, then OCR). Both CSV and
PPTX have since shipped (PPTX registered as NOT tabular by `ingesta-pptx`, 2026-10-27), and so has
legacy XLS (registered as tabular by `ingesta-xls`, 2026-10-28); OCR remains.
Registering `text/csv` in the format registry will make
`tests/unit/rag/test_tabular_formats.py` fail until CSV is also added to
`TABULAR_CONTENT_TYPES` — the tripwire this change added, working as designed. The intended
consequence: aggregate questions over a CSV source will then be declined by this guard.
