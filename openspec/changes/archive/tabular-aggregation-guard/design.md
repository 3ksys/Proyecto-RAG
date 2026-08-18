# Design: Guard aggregate questions over tabular sources; relabel retrieval agreement

> Inputs: `proposal.md` (approved) and `exploration.md` in this folder; the code was re-read
> first-hand for this design. Rigor precedent: `openspec/changes/archive/ingest-xlsx-source-type/design.md`.
>
> **Method declaration**: this phase had Read/Grep/Glob only — **no execution, no DB, no trace
> query**. Every claim below is either a `file:line` read or explicitly labelled `NOT MEASURED`.
> No threshold is derived from an unmeasured quantity.
>
> **Size-budget deviation, declared**: the skill's 800-word budget is exceeded (as the XLSX
> precedent also declares). This artifact owns three binding `rules.design` items (sequence
> diagram, ADRs, multi-tenancy/RBAC), one published-API compatibility decision, and a verification
> ledger that corrects the proposal. Compressing it would delete the load-bearing parts.

## Verification ledger — what was CONFIRMED by reading code

| Claim | Evidence | Status |
|---|---|---|
| Confidence = RRF top-1 agreement | `rag/nodes/reranker.py:36` (`_NORM = 2/61`), `:120-121` | CONFIRMED |
| Intent enum is only `["query","validate"]`; one tool call already happens | `rag/nodes/query_analyzer.py:32`, `:62-67` | CONFIRMED |
| Analyzer is a fakeable seam (LLMPort injected, no vendor SDK) | `query_analyzer.py:48,62`; `graph.py:118,135`; existing fake `tests/unit/rag/test_query_analyzer_node.py:32-39` | CONFIRMED |
| Routing seam: `route_after_rerank` fails closed on unknown intent | `rag/graph.py:63-71`, mapping at `:149-153` | CONFIRMED |
| **Tabularity is NOT available at query time today** | `RetrievedChunk` has only chunk_id/text/source_url/chunk_index/score (`ports/retrieval_port.py:40-44`); semantic SQL selects those five (`retrieval_adapter.py:44-53`); OpenSearch mapping has no format field (`opensearch_adapter.py:62-77`) | CONFIRMED |
| `chunks.source_type` is **not** a file format (`manual`/`transcript`/`video`/`google_drive`/`openproject`) | `versions/20260605_0001_..._create_sources_chunks.py:58-59,89`; `domain/value_objects/enums.py:11-18` | CONFIRMED |
| The authoritative format IS `sources.config->>'content_type'` — the same key that selects the parser | `api/schemas/source_config.py:109-111`; `workers/ingest.py:121`; `use_cases/ingest_document.py:274` | CONFIRMED |
| `source_id` is reachable in BOTH retrieval paths (chunks column; indexed in OpenSearch) | migration `:87`; `opensearch_adapter.py:68`; writers `ingest_document.py:445`, `backfill_search_index.py:79` | CONFIRMED |
| **Proposal correction**: a span attribute for intent ALREADY exists | `query_analyzer.py:68` sets `rag.intent`. The proposal read `api/telemetry.py` (bootstrap only) and concluded none existed. Consequence: "how many aggregate questions arrived" needs **no new attribute** — only the new enum value | CONFIRMED |
| RLS fails closed on `sources` and `chunks` without the GUC | migration `:127-140`; GUC set before any adapter at `api/routers/query.py:102` | CONFIRMED |
| PRD documents `"confidence": 0.91` in the `/query` body | `docs/requirements/prd-knowledge-platform-v1.0.0.md:538` | CONFIRMED |
| Frontend consumes `confidence` and would **crash** on an absent field | `types/api.ts:57`; `ConfidenceBadge.tsx:40-67,88` — `undefined` passes the `!== null` guard at `:88` and `.toFixed` raises | CONFIRMED |
| Aggregate-query volume; intent false-positive rate; context-window ceiling of `claude-sonnet-4-6`; whether the incident's top-1 chunk was tabular; whether OTLP traces are queryable anywhere | — | **NOT MEASURED** |

## Technical Approach

Tabularity is only knowable **after** retrieval (ledger row 5), so the guard is **post-rerank**,
not post-analyzer. Five pieces, each additive and independently revertible:

1. **Detect** — one new value `"aggregate"` in the existing `_ANALYZE_QUERY_TOOL` enum + prompt
   wording with an explicit under-refusal tiebreak. No second LLM call.
2. **Resolve format** — a new read-only port returning `source_id -> content_type`, called
   **only when `intent == "aggregate"`** (zero cost and zero regression risk on every other query).
3. **Decide** — a new `aggregate_guard` node writes a decision into state; a pure route function
   branches to the generator or to a decline node.
4. **Relabel** — additive `retrieval_agreement` field; `confidence` kept and deprecated.
5. **Count** — reuse `rag.intent`; add guard-span attributes for format and decision.

## Sequence — decline path (rules.design: diagram for complex flows)

```
Client   /query router        graph            analyzer   retriever/reranker  guard      decline
  │  POST │                     │                  │              │             │           │
  │──────►│ require(READ)       │                  │              │             │           │
  │       │ set_tenant_guc(conn)│  (RLS armed — query.py:102)      │             │           │
  │       │────────────────────►│  ainvoke         │              │             │           │
  │       │                     │─────────────────►│ tool call    │             │           │
  │       │                     │  intent=aggregate│ (rag.intent) │             │           │
  │       │                     │─────────────────────────────────►│ top-k + RRF │           │
  │       │                     │  route_after_rerank("aggregate") │             │           │
  │       │                     │────────────────────────────────────────────────►│         │
  │       │                     │        get_content_types(distinct source_ids)   │ (1 SQL) │
  │       │                     │        guard_decision="decline"                 │         │
  │       │                     │  route_after_guard  ──────────────────────────────────────►│
  │       │                     │        answer=<decline copy>, sources=[], confidence=None  │
  │◄──────│ 200 {answer, sources:[], confidence:null, retrieval_agreement:null}   │         │
```

Proceed path is identical up to the guard, then `route_after_guard -> generator` — i.e. the
current shipped behaviour, unchanged.

## Architecture Decisions (ADR)

### D1 — Aggregate intent is detected in the existing `query_analyzer` tool call

**Choice**: add `"aggregate"` to the enum (`query_analyzer.py:32`) and extend `_SYSTEM_PROMPT`
(`:42-45`) with a narrow definition plus a **mandatory tiebreak: if undecidable, emit `"query"`**.
Definition: *aggregate* = the answer requires computing over **more records than the question
identifies** (total/sum/count/average/max/min over a row set, including a filtered set such as
"total debits in March"). *Not aggregate*: any lookup that identifies its record(s) — "the debit
on row 3", "the balance on 2026-03-14".
**Alternatives**: a second classifier call (cost, latency, another non-deterministic surface);
a regex keyword matcher over the question (deterministic but language-brittle, and it would fire
on "total" inside a single-cell lookup).
**Rationale**: the tool call already happens (`:62-67`), so marginal cost is ~zero; the seam is
already fakeable (ledger row 3), so the refuse path, span attributes and response shape are
**deterministically testable with `AsyncMock(spec=LLMPort)` — no model call in any test**. The
boundary between an aggregate and a filtered lookup is **genuinely fuzzy**, and the false-positive
rate is `NOT MEASURED`; the prompt-level tiebreak is the mitigation, and it biases to
under-refusal by construction. Experiment that would settle it: replay a labelled question set
through the analyzer and count misclassifications — the orchestrator has execution tools.

### D2 — Tabularity comes from `sources.config->>'content_type'` via a new read-only port

**Choice**: `SourceFormatReaderPort.get_content_types(source_ids) -> dict[str, str]`, implemented
as a per-request adapter on the router's already-GUC-armed connection (same composition-root
pattern as `PgVectorRetrievalAdapter`, `query.py:102-103`). `RetrievedChunk` gains
`source_id: str = ""` (frozen dataclass, defaulted → every existing construction stays valid);
the semantic SQL selects `source_id`; the reranker's lexical reconstruction reads
`h.get("source_id", "")` — the defensive `.get` pattern already used for `source_url`
(`reranker.py:143`).
**Alternatives**: (a) a text-shape heuristic over retrieved chunk text (XLSX renders
`Sheet1 | Col: val | ...` — `xlsx_parser.py:212`; JSON renders `key.path: value` —
`json_parser.py:12`): zero plumbing, but a guess about content instead of a fact about format;
(b) a new `chunks.content_type` column: needs a migration **and** a backfill of existing rows
(dev already holds 8,485 JSON chunks) — the proposal ruled out migrations; (c) a new OpenSearch
field: needs a full reindex; (d) filename extension from `source_url`: `source_url` falls back to
`filename` (`workers/ingest.py:124`) but may legitimately be a Drive URL or blank.
**Rationale**: this reads the **exact same key that selected the parser at ingest**
(`ingest_document.py:274`), so "tabular" means precisely "parsed by a row-projecting parser". It
covers both retrieval paths (ledger row 8), needs **no migration and no reindex**, and costs one
bounded query (`top_k <= 100` → at most 100 ids, `WHERE id = ANY(:ids)`) only on aggregate
queries. `content_type` is present only for `ManualConfig` (`source_config.py:109-111`) — the
other source types cannot be spreadsheet/JSON uploads today, and a missing value degrades to
`unknown -> proceed`.
**Tabular set placement**: `rag/` MUST NOT import `infrastructure` (`parser_factory._REGISTRY`
lives there), so the set is a pure module `rag/tabular_formats.py` —
`TABULAR_CONTENT_TYPES = frozenset({XLSX sheet MIME, "application/json"})` — plus a **tripwire
unit test** that fails when a new registry entry is neither listed nor explicitly excluded (the
project already uses this pattern: `test_application_json_is_not_registered`).

### D3 — The conjunction is `aggregate intent AND any retrieved chunk from a tabular source`

**Choice**: decline iff `intent == "aggregate"` **and** at least one reranked chunk's source
content type is in `TABULAR_CONTENT_TYPES`.
**Alternatives**: require the **top-1** chunk to be tabular (narrower, but whether the incident's
top-1 was tabular is `NOT MEASURED`, and the incident cited 4 unrelated `.docx` fragments — this
variant could miss the reproduction, which is a stated success criterion); require **all** chunks
tabular (would miss every mixed-corpus case).
**Rationale**: over-refusal risk is dominated by the **intent** conjunct, not the tabularity one —
a single-cell lookup is `intent == "query"` and is therefore never evaluated by the guard, at any
tabularity. So blast radius is controlled where it actually lives (D1's prompt), and the
tabularity conjunct is set wide enough to guarantee the reproduction declines.
**Fail-open**: if the format lookup raises, the guard sets `proceed` and
`rag.guard_degraded=True` — the best-effort degradation pattern already shipped for lexical search
(`retriever.py:86-89`). A guard failure must never manufacture a refusal.

### D4 — Compatibility: ADD `retrieval_agreement`, KEEP and deprecate `confidence`

**Choice (option 2 of the three offered)**: `QueryResponse` gains
`retrieval_agreement: float | None = None` carrying the identical value; `confidence` keeps
carrying it, is marked `deprecated` in the schema docstring/OpenAPI, and is removed only by a
later, separate change once no consumer reads it.
**Alternatives**: **rename** (rejected — see below); **UI-label-only** (rejected: leaves a field
named `confidence` in a documented body, PRD:538, that does not measure confidence; that is the
defect, not a fix).
**Rationale — this is evidence, not preference**: the frontend types `confidence: number | null`
(`types/api.ts:57`) and `ConfidenceBadge` at `:88` guards with `confidence !== null`; an
`undefined` field passes that guard and `.toFixed(2)` raises. A rename therefore **crashes any
already-loaded browser tab** during a rolling deploy, even with both sides shipped together —
Helm rolls pods, it does not reload open tabs. Additive avoids that window entirely.
**Frontend coordination required**: `types/api.ts` (add the field), `ConfidenceBadge.tsx:39-67`
label copy (Alta/Media/Baja → wording that names *retrieval agreement*; final copy is a spec
decision) and `messages/{es,en}.json:27-31` (`confidence.high/medium/low/noData`, currently
unreferenced by any component — the badge hardcodes Spanish; both are updated so they cannot
drift). The frontend reads `retrieval_agreement ?? confidence`, so **either side can ship first**.
**Rollback**: revert frontend copy + backend field independently, in any order; `confidence` is
never removed by this change, so no ordering constraint and no data migration exists.
**Declared scope limit**: `ValidateResponse.confidence` (`types/api.ts:79`) carries the same
metric but **no consumer renders it as answer quality**, so it gets the corrected docstring only,
not the additive field. Criterion for extending it: a UI starts displaying it.

### D5 — Telemetry: reuse `rag.intent`; add three guard attributes; do NOT rename `rag.confidence`

| Attribute | Where set | Value |
|---|---|---|
| `rag.intent` | **already exists** — `query_analyzer.py:68` | now also `"aggregate"`; **no code change** |
| `rag.source_formats` | new `rag.aggregate_guard` span | sorted distinct content types, comma-joined (closed vocabulary, ≤6 values) |
| `rag.tabular_source_present` | `rag.aggregate_guard` | bool |
| `rag.guard_decision` | `rag.aggregate_guard` | `"decline"` / `"proceed"` |
| `rag.guard_degraded` | `rag.aggregate_guard` | bool, lookup failure only |

**Rationale**: "how many aggregate questions arrived" is answerable by counting
`rag.intent == "aggregate"` — the attribute already exists, so the measurement that unblocks the
deferred options costs nothing new. The guard span only exists on aggregate queries, so the
declined subset is `rag.guard_decision == "decline"`. **`rag.confidence` (`reranker.py:149`) is
deliberately NOT renamed**: it is internal telemetry, unknown dashboards may query it, and
duplicating it would double span cardinality for no measurement gain — the docstring
(`reranker.py:8-10`) is corrected instead. Stated explicitly so it is not read as an oversight.
Whether any trace backend retains these queryably is `NOT MEASURED`.

### D6 — Kill switch resolved at the composition root, keeping route functions pure

**Choice**: `Settings.aggregate_guard_enabled: bool = True`; the router passes it to
`build_graph`, which chooses the conditional-edge **mapping**: enabled →
`{"aggregate_guard": "aggregate_guard"}`, disabled → `{"aggregate_guard": "generator"}`.
**Alternatives**: read the flag inside `route_after_rerank` (violates the shipped spec
`route-functions-son-puras-y-deterministas`, `graph.py:32-71`); no flag at all (revert-only).
**Rationale**: purity is preserved (the route function still returns a string from state alone),
and disabling needs no code change, no redeploy of the graph logic, and no frontend action — the
`confidence` field never stops being emitted.

## File Changes

| File | Action | Description |
|---|---|---|
| `rag/nodes/query_analyzer.py` | Modify | `"aggregate"` in the enum (`:32`); prompt + under-refusal tiebreak (`:42-45`) |
| `rag/tabular_formats.py` | Create | Pure `TABULAR_CONTENT_TYPES` frozenset (no infra import) |
| `ports/source_format_reader_port.py` | Create | `SourceFormatReaderPort.get_content_types` |
| `infrastructure/persistence/postgres/source_format_reader.py` | Create | Adapter on the request connection |
| `ports/retrieval_port.py` | Modify | `RetrievedChunk.source_id: str = ""` (additive, defaulted) |
| `infrastructure/persistence/postgres/retrieval_adapter.py` | Modify | Select `source_id` (`:44-53`, `:102-111`) |
| `rag/nodes/reranker.py` | Modify | Carry `source_id` on lexical reconstruction (`:139-145`); docstring semantics (`:8-10`) |
| `rag/nodes/aggregate_guard.py` | Create | Format lookup + decision + span attributes; fail-open |
| `rag/nodes/aggregate_decline.py` | Create | Pure node: decline copy, `sources=[]`, `confidence=None` |
| `rag/graph.py` | Modify | `"aggregate" -> "aggregate_guard"` (`:63-71`); new `route_after_guard`; flag-driven mapping |
| `rag/state.py` | Modify | `guard_decision: str`, `source_formats: list[str]` |
| `application/use_cases/query_knowledge.py` | Modify | Optional `source_format` port + flag (defaulted, like `fast_llm` at `:37`) |
| `api/routers/query.py` | Modify | Build the reader adapter after `set_tenant_guc` (`:102-110`); map new field |
| `api/schemas/query.py` | Modify | `retrieval_agreement` added; `confidence` deprecated |
| `api/settings.py` | Modify | `aggregate_guard_enabled` |
| `frontend/types/api.ts`, `components/atoms/ConfidenceBadge.tsx`, `messages/{es,en}.json` | Modify | New field + label copy |
| Migrations, Terraform, Helm, parsers, ingestion | **None** | No schema, infra, or re-ingestion change |

## Interfaces

```python
# ports/source_format_reader_port.py — NO org_id parameter: isolation is the RLS GUC,
# so a caller cannot address another tenant's sources even by mistake.
async def get_content_types(self, source_ids: Sequence[str]) -> dict[str, str]: ...
# SQL: SELECT id::text, config->>'content_type' FROM sources WHERE id = ANY(:ids)
# Ids absent from the result (RLS-filtered, or NULL content_type) -> unknown -> proceed.
```

Decline shape (Spanish — the UI language; no interpolation of any tenant value):

```
answer: "No puedo responder esta pregunta de forma confiable. Requiere un cálculo sobre todas
         las filas de una fuente tabular, y la búsqueda recupera solo una muestra de filas
         relevantes, no la totalidad: cualquier total, promedio o conteo estaría calculado
         sobre una parte. Consultá un valor puntual (por ejemplo, el débito de una fila o
         fecha específica) o revisá el archivo original para los totales."
sources: []            # no citations for a non-answer
confidence: null       # existing null mapping renders the gray "Sin dato" badge, no new UI logic
retrieval_agreement: null
```

## Testing Strategy

| Layer | What to test | Approach |
|---|---|---|
| Unit | Analyzer emits `"aggregate"`; enum contains it | `AsyncMock(spec=LLMPort)` — existing pattern, `test_query_analyzer_node.py:32-39` |
| Unit | Guard decides decline / proceed / unknown-format-proceeds / lookup-raises-proceeds | Fake port returning a fixed `dict`; no DB |
| Unit | Decline node output exactly (copy, `sources==[]`, `confidence is None`) | Pure node, no fakes |
| Unit | `route_after_rerank("aggregate")`, `route_after_guard`, flag-off mapping bypasses the guard | Pure functions + `build_graph` inspection (`test_build_graph.py` precedent) |
| Unit | **Over-refusal guards**: single-cell lookup, filtered lookup, non-tabular aggregate all reach the generator | Fixed analyzer output per case |
| Unit | Span attributes present with expected values | In-memory span exporter |
| Unit (FE) | Badge copy; `retrieval_agreement ?? confidence` fallback; `null` → gray | Existing badge tests |
| Integration | XLSX **and** JSON reproduction decline; `confidence` still present in the body; RLS-less call cannot read formats | testcontainers + httpx, existing `/query` fixtures |
| Tripwire | A new parser registry entry is either tabular-listed or explicitly excluded | Cross-layer unit test |
| E2E | — | Not available (`config.yaml`: `e2e: false`) |

## Threat Matrix

`N/A` — this change adds an **in-process LangGraph state edge**, not command routing. No shell,
no subprocess, no VCS/PR automation, no executable-file classification, no process integration.
Every row of `references/threat-matrix.md` (documentation-like paths, git repository selection,
commit state, push state, PR commands) is `N/A` for that reason; no tasks or RED tests are
manufactured for them.

## Multi-tenancy / RBAC (binding `rules.design` item)

- **No new endpoint and no new permission.** The guard runs inside `POST /query`, already gated by
  `require(Action.READ)` (`query.py:70`); `org_id` still comes only from claims (`:96`).
- **Cross-org reads are impossible by construction**: the port takes no `org_id`
  (D2/Interfaces), the adapter is built on the connection **after** `set_tenant_guc`
  (`query.py:102-103`), and `tenant_isolation_sources` fails closed to 0 rows without the GUC
  (migration `:127-133`). Fail-closed there means *formats unknown → proceed*: a broken GUC
  can never turn into a refusal or a leak.
- **No cross-project probing**: the `source_ids` passed in come only from chunks already filtered
  by RLS **and** an explicit `project_id` predicate (`retrieval_adapter.py:48-49`), and the
  composite FK `(source_id, org_id)` (migration `:97`) guarantees same-tenant sources.
- **No tenant data in any new span attribute**: a closed MIME vocabulary, two booleans and one
  enum. Question text, source names, ids and cell values are never attached. Pre-existing
  `org.id` / `project.id` attributes (`query.py:95-96`) are untouched.
- **No tenant data in the decline copy**: the string is a static literal with no interpolation.

## Migration / Rollout

No migration, no reindex, no re-ingestion, no Terraform/Helm change. Rollout order is free:
backend is additive (`confidence` never stops being emitted) and the frontend falls back.
`aggregate_guard_enabled=false` disables the branch without a revert. Full rollback is the
proposal's source-level plan, with one binding constraint: the enum value (`query_analyzer.py:32`)
and the routing branch (`graph.py:63-71`) must be reverted **in the same commit**, or the graph
raises `ValueError` on an intent no route maps.

## Open Questions

- [ ] Final label copy for the badge, both locales (spec decision; D4 fixes the mechanism only).
- [ ] Should the decline copy move to frontend i18n instead of a backend literal? Backend-owned
      for now, because the chat renders the `answer` field verbatim.
- [ ] Non-tabular aggregates over transcripts ("how many meetings in Q3") remain **unguarded** —
      the conjunction requires a tabular format. Recorded exposure, per the proposal's assumption 4.
- [ ] Whether the incident's top-1 chunk was tabular is `NOT MEASURED`; D3 is designed so the
      answer does not change the decision, but it would let D3 be narrowed later.
