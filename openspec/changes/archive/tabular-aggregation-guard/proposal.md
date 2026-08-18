# Proposal: Guard aggregate questions over tabular sources, and stop labelling retrieval agreement as answer confidence

> Read `exploration.md` in this folder first. It holds the verified current state with
> `file:line` references, the four candidate approaches, and what it could not measure.

## PRD traceability — with explicitly named gaps

**Primary anchor: §5.3 grounding rule (PRD line 198)** — *"Si no hay contexto suficiente, debe
responder explícitamente que no encontró información."* This is a literal, unstretched
requirement and Defect 1 is a direct violation of it: an aggregate question over a top-k sample
**is** the insufficient-context case, and the system answered with a fabricated total instead of
declaring the limit.

**Secondary anchor: §5.2 (PRD line 181)** — `query_analyzer` "Clasifica la intención de la query".
Extending the intent taxonomy implements this node's stated function.
*Partial gap:* §5.2 enumerates three intents (consulta, validación, generación); the code ships
two (`query`, `validate`, `query_analyzer.py:24-45`). "Aggregate" is a **fourth intent the PRD
never contemplated** — it is an extension of the taxonomy, not a literal PRD item.

**Supporting frame: §6.1 (PRD line 213)** — Context Recall, *"Se recuperó todo el contexto
necesario para responder"*, threshold ≥0.70, **blocks deploy**. The product already treats context
completeness as a first-class, blocking quality dimension. That is precisely the dimension the
runtime confidence number does not measure.

**Named gap — the PRD does NOT define what `confidence` means.** §11.1 (PRD line 538) shows
`"confidence": 0.91` in the response body, but no PRD section defines its semantics, thresholds,
or UI presentation. So Defect 2's fix is an **extension of the API/UX contract, not a PRD
requirement**. Stated deliberately rather than papered over with a satisfied-looking citation.

**How much weight a PRD citation can bear**: PRD v1.0.0 is stale in places — line 196 specifies
document generation "asincrónica vía BullMQ" (and BullMQ recurs at lines 79, 90, 139, 426) while
the implementation runs **Arq** (`openspec/config.yaml`: "Queue: Arq — NOT BullMQ (Node)"). PRD
sections are traceability context, not a live contract.

## Intent

Two defects, one diagnosis: **the system cannot tell the difference between "I have the answer"
and "I have a sample".**

| # | Defect | Evidence |
|---|---|---|
| 1 | **Aggregate questions over tabular sources are structurally unanswerable.** Top-k retrieval can never see all rows; the generator is instructed to answer ONLY from provided fragments (`generator.py:29-35`), so it faithfully sums the sample. | Dev: total debits answered `17,395,265.76`; source row 35 alone holds `Debe = 2.01E+08` (~10x the claimed total). |
| 2 | **The confidence badge measures retrieval agreement and is read as answer confidence.** `confidence = min(1.0, top1_score / (2/61))` (`reranker.py:36,120-121`): `1.0` means pgvector and OpenSearch BM25 both ranked the same chunk first. It says nothing about context sufficiency or arithmetic. | The fabricated total scored **0.90** — the metric was truthful about what it measures; the *label* is what misleads. The same mechanism correctly scored 0.50 for a wrong-document answer, where the retrievers disagreed. |

**Scope of Defect 2 is broader than aggregation.** Any answer whose failure mode is "context
incomplete" rather than "wrong document" earns a high badge, because the retrievers agree about
the fragments that *were* found. Aggregation is the loudest instance, not the only one.

**Defect 1 affects ALL tabular sources, not just XLSX.** The shipped JSON parser flattens to
`key.path: value` lines with the identical property (one record per line, chunked by token
budget); CSV and PPTX will inherit it. Fixing them together is deliberate: fixing only one leaves
half the harm live — a refused aggregate that still shows a high badge, or an honest badge on a
still-fabricated number.

## Scope

### In Scope

- **Aggregate-intent detection** at `query_analyzer` — a new intent value on the existing tool
  call (`query_analyzer.py:24-45`). The marginal LLM cost is ~zero: that call already happens.
- **A refuse-and-explain path** for aggregate intent over tabular sources: a new branch in
  `graph.py` routing (`route_by_intent` / `route_after_rerank`, lines 32-71) that declines
  explicitly and states *why* (the answer would require every row; retrieval returned a sample),
  instead of generating a number.
- **The trigger is a conjunction, not "all aggregates"**: aggregate intent **and** tabular
  source context. Non-tabular aggregate questions must not be swept up. The exact predicate is
  spec/design work; the product rule is fixed here.
- **Honest confidence semantics**: the number is disclosed as *retrieval agreement*, in the API
  contract and in the UI label. The refusal path MUST NOT emit a high badge.
- **Free instrumentation**: emit the detected intent (and source format) as an OTel span
  attribute (`api/telemetry.py:29,87-88` carries no intent attribute today), so declining an
  aggregate also **counts** it.

### Out of Scope — deferred pending measurement

| Deferred option | Why deferred | Decision criterion |
|---|---|---|
| **Retrieve-all-rows for a bounded source** | No safe universal "fetch all chunks of a source" exists. **Hard constraint to record**: no per-source size cap exists anywhere; XLSX alone can legally reach 220,000 rows / 80 MiB of projected output (`ingest-xlsx-source-type/design.md` D4); the JSON source already in dev is 8,485 chunks. `chunk_index_reader_port.py:57` counts org-wide, not per-source. | Build only if measured aggregate-query volume justifies it **and** an explicit size cap is decided from measurement, not inferred. |
| **Precompute aggregates at ingest** | Needs numeric-column detection that does not exist, and still misses unanticipated aggregates (median, filtered sums). | Same volume gate, plus evidence that a small fixed set of aggregates covers real questions. |
| **Structured query path** | Genuinely greenfield: nothing in the stack executes structured aggregation over rows. | Only if the two cheaper options are proven insufficient. |
| **Completeness-aware confidence recalibration** | Requires per-source chunk-count plumbing into the reranker (does not exist). | After the label is honest; recalibration is a different change. |
| Cross-document contamination (an unrelated `.docx` cited in the same incident) | Separate defect, orthogonal mechanism. | Own investigation if it recurs. |

**Why detect-and-refuse first, and why the sequencing is the point.** Refusing is not sufficient
— it is the only option that is honest *today* and that produces the measurement needed to price
the expensive ones. There is no query-history table (only `sources`/`chunks`/RLS migrations under
`infrastructure/persistence/postgres/versions/`) and no intent attribute on the spans, so "how
often do users ask this?" is currently **unanswerable**. Detecting aggregate intent in order to
decline it also counts it. The cheap mitigation is the instrument.

## Capabilities

### New Capabilities
- `aggregate-query-guard`: detection of aggregate intent, the tabular-source conjunction, the
  refuse-and-explain contract, and the intent/format telemetry attribute.

### Modified Capabilities
- `rag-graph`: `query-analyzer-clasifica-intent-y-extrae-filtros` (new intent value),
  `route-functions-son-puras-y-deterministas` (new branch),
  `confidence-heuristica-rrf-en-state` (what the value means, and what it must be on refusal).
- `hybrid-search-fusion`: `reranker-node-fusiona-y-computa-confidence` — the metric's **declared
  semantics** change (retrieval agreement, not answer confidence). The formula itself is not
  being recomputed in this change.
- `query-answering`: the response contract must not present the metric as answer confidence, and
  must define the refusal response shape.
- `chat-query`: `confidence-badge-mapea-float-a-color-y-label` — the UI label stops reading
  "Alta/Media/Baja confianza" for a number that measures retriever agreement.

## Approach

1. **Detect** — one new value in the existing `_ANALYZE_QUERY_TOOL.intent` enum. No second LLM
   call, no new schema.
2. **Route** — a new conditional edge that reaches a refusal instead of `generator` when the
   conjunction holds.
3. **Refuse honestly** — an explicit decline that names the limitation and points at what *can*
   be answered, reusing the existing `answer`/`sources`/`confidence` fields (§5.3 already
   requires declaring insufficient context).
4. **Relabel** — disclose the metric as retrieval agreement end to end (backend contract → UI
   copy). No formula change.
5. **Count** — intent + source format as span attributes, so the deferred decisions get data.

### `NOT MEASURED` — no numbers are proposed here

- **Aggregate-query volume / share of real traffic**: NOT MEASURED. No query table, no intent
  attribute, no queryable trace retention confirmed.
- **False-positive rate of aggregate-intent detection**: NOT MEASURED. The cost of wrongly
  refusing an answerable question (e.g. "what is the debit on row 3") is real and unquantified.
- **Context-window ceiling for the configured model** (`claude-sonnet-4-6`,
  `claude_adapter.py:41,49`): NOT MEASURED — general model knowledge, not read from this repo's
  configuration. No retrieve-all threshold may be derived from it in this change.

## Affected Areas

| Area | Impact | Description |
|---|---|---|
| `rag/nodes/query_analyzer.py` | Modified | New intent value on the existing tool call |
| `rag/graph.py` | Modified | New routing branch to the refusal path |
| `rag/nodes/` (new refusal node) | New | Explicit decline + guidance (name TBD in design) |
| `rag/nodes/reranker.py` | Modified (semantics) | Value meaning documented; refusal-path value. Formula unchanged. |
| `rag/state.py` | Modified | Carry the guard signal through state |
| `api/schemas/query.py` | Modified | Response contract: metric semantics + refusal shape |
| `api/telemetry.py` / span attributes | Modified | Intent + source-format attributes |
| `apps/frontend/components/atoms/ConfidenceBadge.tsx` + `lib/types` | Modified | Label copy and its typed contract |
| Ingestion pipeline, parsers, DB schema, migrations, Terraform, Helm | **None** | No infrastructure or data change |
| Services impacted | API service (`/api/v1/query` path) and frontend chat. **Ingestion worker: not touched.** | |

## Risks

| # | Risk | Severity | Owner phase | Mitigation |
|---|---|---|---|---|
| 1 | **Over-refusal.** A misclassified answerable question gets declined; the false-positive rate is NOT MEASURED. Refusing a question the system *could* answer is a visible regression. | **High** | spec + design | The conjunction (aggregate intent AND tabular source) narrows the blast radius; spec MUST include scenarios for near-miss questions that must still be answered (single-cell lookup, filtered lookup, non-tabular aggregate). |
| 2 | **The relabel is a user-visible contract change.** Anyone reading "Alta 0.90" as answer quality today loses a signal they trusted (even though it was never that signal). | Medium | spec | Copy that states what the number measures; ensure the refusal path cannot render a reassuring badge. |
| 3 | **The guard could be mistaken for a fix.** Refusal stops fabrication; it does not answer the question. If the deferred work is never measured or revisited, users are left with a permanent "cannot answer". | Medium | proposal (recorded here) | The telemetry attribute is in scope precisely so the deferred decision becomes data-driven; re-measure after real traffic before pricing retrieve-all / precompute. |
| 4 | **Detection lives in an LLM tool call**, so it is non-deterministic by nature. | Medium | design | Deterministic tests against a fixed analyzer output; treat the analyzer as a seam and fake it, per the existing node-testing pattern. |
| 5 | **Frontend/backend contract drift** — label semantics changed in one side only. | Low | tasks | Change the typed contract and the badge in the same slice; `chat-query` spec already pins the badge mapping. |

## Rollback Plan

**No infrastructure change is proposed** — no migration, no Terraform, no Helm, no queue change,
no re-ingestion. Rollback is source-level and complete:

1. Revert the new intent value in `query_analyzer.py` and the routing branch in `graph.py` **in
   the same commit** — a routing branch referencing a non-existent intent would break the graph.
2. Delete the refusal node and revert the `rag/state.py` field.
3. Revert the `api/schemas/query.py` contract change (additive/semantic only — no stored data
   depends on it).
4. Revert the frontend label copy and its typed contract together with the backend contract.
5. Revert the OTel span attributes (additive; dropping them loses collected counts but breaks
   nothing).

Effect after rollback: aggregate questions over tabular sources are answered again from a sample,
and the badge reads as before — i.e. **the currently shipped defective behavior**. No data is
migrated, so there is nothing to un-migrate. If a runtime kill switch is wanted instead of a
revert, design owns that decision (a settings flag is the obvious candidate).

## Dependencies

- No new production dependency. No new port. No schema change.
- Frontend and backend must ship the label contract together (or behind one flag).
- The deferred options depend on **measured** aggregate-query volume, which only exists after
  this change ships and runs on real traffic.

## Success Criteria

- [ ] The dev reproduction ("total de débitos del período" over the ingested XLSX) returns an
      explicit decline naming the limitation — **not** a number.
- [ ] The same reproduction does **not** render a high badge.
- [ ] A single-cell lookup, a filtered lookup, and a non-tabular aggregate question are all still
      answered (no over-refusal), each with a test.
- [ ] The JSON source in dev exhibits the same guarded behavior as XLSX (the defect was never
      XLSX-specific).
- [ ] The number's meaning is stated in the API contract and in the UI; no surface calls it
      answer confidence.
- [ ] Detected intent + source format appear as span attributes, and a query of that telemetry
      can answer "how many aggregate questions arrived" — the measurement that unblocks the
      deferred options.
- [ ] `ruff check`, `ruff format --check`, mypy strict, import-linter, and the full suite green.

## Proposal question round (execution mode is automatic — could not be asked interactively)

None blocks the spec phase; each has a stated working assumption for the gatekeeper to correct.

1. **Refusal copy and posture** — does the decline offer a fallback ("ask about a specific row /
   ask for a specific period") or state the limitation flatly? *Assumption: state the limitation
   and offer the answerable reformulation, since a bare refusal is the worst UX of the three
   outcomes.*
2. **Badge on refusal** — hide the badge entirely on a refusal, or show it at zero/"not
   applicable"? *Assumption: no badge on a refusal; a numeric badge on a non-answer invites the
   same misreading in a new place.*
3. **New label wording** (both languages, UI is Spanish) — e.g. "Coincidencia de búsqueda" /
   "Retrieval agreement". *Assumption: wording that names the measured thing; final copy is a
   spec decision.*
4. **Non-tabular aggregates** — "how many meetings did we have in Q3" over transcripts is the
   same structural failure. Guard it now, or keep the first slice tabular-only? *Assumption:
   tabular-only for this change (the conjunction requires it), and record the transcript case as
   a known remaining exposure.*
5. **Measurement horizon** — how long before the deferred options are revisited with the
   collected counts? *Assumption: re-measure after 1-2 weeks of real traffic, per the
   exploration's recommendation.*
