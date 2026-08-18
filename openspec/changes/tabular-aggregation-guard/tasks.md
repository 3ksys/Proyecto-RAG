
# Tasks: Guard aggregate questions over tabular sources; relabel retrieval agreement

> **Size-budget deviation, declared**: the `sdd-tasks` skill's 530-word budget is exceeded, matching
> `design.md`'s own declared deviation. This change spans 5 delta specs, 4 mandatory near-miss/
> tripwire/fail-open/refusal-shape task groups, D4's frontend compatibility fallback, and both
> backend and frontend TDD suites. Compressing it would delete the traceability to design's ADRs.

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~260-300 production (backend ~230-270, frontend ~25-35) / ~500-600 test (excluded from budget) |
| 400-line budget risk | Medium |
| Chained PRs recommended | Yes — backend (RAG graph/guard/API contract) and frontend (relabel) are different reviewer skillsets |
| Suggested split | PR 1: backend guard + contract; PR 2: frontend relabel + fallback |
| Delivery strategy | ask-on-risk |
| Chain strategy | N/A — not chained (see resolution below) |

### Delivery decision — single PR, RESOLVED 2026-08-18

The `ask-on-risk` gate fired because chained PRs were recommended (backend and frontend are
different reviewer skillsets). The user was shown three options with their costs and chose a
**single PR**.

**UPDATED POST-APPLY 2026-08-18 — the paragraph below was written on the forecast and turned
out FALSE on real numbers.** Actual authored lines, independently counted by the orchestrator:
**507 production** (466 backend + 41 frontend) and 1,544 test (excluded from the budget). The
~1.8x overrun versus the ~260-300 forecast comes mostly from this repo's own convention of
design-rationale docstrings on every new module, not padding. That puts the change ABOVE the
400-line review budget, so the user was re-asked with the real numbers and confirmed the single
PR — **`size:exception` is hereby recorded** with these figures. A decisive datum in that call:
splitting backend/frontend does NOT solve the budget, because the backend alone is 466 lines;
only a 3-way split by work unit would, at the cost of fragmenting the guard from its API
contract. The original (now superseded) reasoning read: at ~260-300 authored PRODUCTION lines
the change fits under the 400-line review budget, and the chained-PR recommendation was about
reviewer skillset boundaries, not about exceeding a budget.

The three suggested work units are retained as COMMIT structure inside that one PR: guard core,
API contract + telemetry, frontend relabel. Apply should land them as separate, individually
reviewable commits.

**Independent of PR shape, this change requires the FULL 4R review set post-apply** — not
because of its size, which is Medium, but because `rag/graph.py` is a chokepoint every query
passes through, and the repo's review rules trigger 4R on a chokepoint at ANY size. The change
also introduces a new failure mode (an incorrect refusal) that is invisible when it fires.

Apply runs with `delivery_strategy: single-pr`, `chain_strategy: N/A`, no size exception needed.

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: stacked-to-main
400-line budget risk: Medium

**Why stacked-to-main, not feature-branch-chain**: design's Rollout section states rollout order
is free — backend stays additive (`confidence` never stops being emitted) and the frontend reads
`retrieval_agreement ?? confidence`, so either PR can merge first with no broken intermediate
state. That symmetry is exactly what stacked-to-main assumes; a tracker branch buys nothing here.

**Review-lens note (not a size call)**: `rag/graph.py` is a chokepoint every `/query` request
passes through, and the guard reads a new tenant-scoped SQL query. Per repo review-lens rules,
this warrants the full 4R sweep post-apply regardless of the Medium line-count classification.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| 1 | Analyzer enum + guard node + decline node + graph routing + near-miss suite + tripwire (Phases 1-5) | PR 1a | `cd apps/backend && uv run pytest tests/unit/rag -q` | N/A — pure unit tests, fakes only | Revert `rag/tabular_formats.py`, `ports/source_format_reader_port.py`, `infrastructure/persistence/postgres/source_format_reader.py`, `rag/nodes/aggregate_guard.py`, `rag/nodes/aggregate_decline.py`; revert `rag/graph.py`, `rag/state.py`, `rag/nodes/query_analyzer.py`, `rag/nodes/reranker.py`, `ports/retrieval_port.py`, `infrastructure/persistence/postgres/retrieval_adapter.py` hunks together (enum + routing must revert atomically, per design's Migration/Rollout note) |
| 2 | Use case + API schema/router + telemetry + integration test (Phases 6-8) | PR 1b | `cd apps/backend && uv run pytest tests/unit/application tests/unit/api -q` | `cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_query_router.py -q` | Revert `api/schemas/query.py`, `api/routers/query.py`, `api/settings.py`, `application/use_cases/query_knowledge.py` hunks — additive only, no stored data |
| 3 | Frontend relabel + D4 compatibility fallback (Phase 9) | PR 2 | `cd apps/frontend && npm test -- ConfidenceBadge ChatPanel` | N/A — vitest component tests, no browser/e2e harness in this change | Revert `types/api.ts`, `ChatPanel.tsx:132`, `ConfidenceBadge.tsx:39-67`, `messages/{es,en}.json:27-31` together |

## Phase 1: Foundation — pure module, port, adapter, state, settings (backend)

- [x] 1.1 Create `rag/tabular_formats.py`: `TABULAR_CONTENT_TYPES = frozenset({"application/json",
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"})`. No `infrastructure`
      import (D2).
- [x] 1.2 Create `ports/source_format_reader_port.py`: `SourceFormatReaderPort.get_content_types(
      source_ids: Sequence[str]) -> dict[str, str]` (Interfaces, D2). No `org_id` parameter.
- [x] 1.3 Create `infrastructure/persistence/postgres/source_format_reader.py`: adapter on the
      request connection, `SELECT id::text, config->>'content_type' FROM sources WHERE id =
      ANY(:ids)`; ids absent from the result map to unknown.
- [x] 1.4 Modify `ports/retrieval_port.py`: add `source_id: str = ""` to `RetrievedChunk` (frozen
      dataclass, defaulted — existing constructions stay valid).
- [x] 1.5 Modify `infrastructure/persistence/postgres/retrieval_adapter.py` (`:44-53`, `:102-111`):
      select and populate `source_id`.
- [x] 1.6 Modify `rag/nodes/reranker.py`: carry `source_id` via `h.get("source_id", "")` on the
      lexical reconstruction (`:139-145`, mirrors the existing `source_url` pattern); correct the
      docstring (`:8-10`) to state retrieval-agreement semantics (D5).
- [x] 1.7 Modify `rag/state.py`: add `guard_decision: str`, `source_formats: list[str]` fields to
      `RAGState`.
- [x] 1.8 Modify `api/settings.py`: add `aggregate_guard_enabled: bool = True` (D6).

## Phase 2: Analyzer — aggregate intent detection (D1)

- [x] 2.1 RED — extend `tests/unit/rag/test_query_analyzer_node.py`: analyzer seam faked (per
      `:32-39`'s existing `AsyncMock(spec=LLMPort)` pattern) to `intent="aggregate"` ->
      `state["intent"] == "aggregate"`; faked to `intent="query"` for a question containing an
      aggregate-sounding word ("total") that identifies a single row -> `state["intent"] ==
      "query"` (spec: `aggregate-intent-is-a-fourth-classifiable-value`).
- [x] 2.2 GREEN: `rag/nodes/query_analyzer.py` — add `"aggregate"` to the tool enum (`:32`); extend
      `_SYSTEM_PROMPT` (`:42-45`) with the aggregate definition and the mandatory under-refusal
      tiebreak (D1). No second LLM call.

## Phase 3: Guard node — decision, fail-open, tripwire (D2, D3)

- [x] 3.1 RED — create `tests/unit/rag/test_aggregate_guard_node.py`: fake
      `SourceFormatReaderPort` returning a fixed dict. Scenarios: `aggregate` + tabular format ->
      `guard_decision="decline"`; `aggregate` + non-tabular format -> `"proceed"` (recorded
      exposure); unknown/missing `content_type` -> `"proceed"`; **port raises -> `"proceed"` AND
      `rag.guard_degraded=True`** (D3 fail-open — a guard failure must never manufacture a
      refusal).
- [x] 3.2 GREEN: create `rag/nodes/aggregate_guard.py` — calls the port only when
      `intent == "aggregate"`, applies the D3 conjunction, sets span attributes, fails open on any
      port exception.
- [x] 3.3 RED — create `tests/unit/rag/test_tabular_formats.py`: import the REAL
      `infrastructure.parsers.parser_factory._REGISTRY` (mirrors
      `test_text_parsers.py::test_application_json_is_not_registered`'s pattern) and assert every
      registered content type is either in `TABULAR_CONTENT_TYPES` or in an explicit
      `_NON_TABULAR_CONTENT_TYPES` exclusion set defined in the same test — the test MUST fail if
      a new registry entry (e.g. future CSV) is in neither set.
- [x] 3.4 GREEN: confirm `rag/tabular_formats.py`'s frozenset plus the test's exclusion set
      together cover the full current registry (`application/pdf`, DOCX, `text/plain`,
      `text/markdown` excluded; JSON and XLSX tabular). This is the tripwire against the
      registry/guard duplication design flags (D2).

## Phase 4: Decline node + routing (D3)

- [x] 4.1 RED — create `tests/unit/rag/test_aggregate_decline_node.py`: pure node output —
      `answer` states the limitation and an answerable reformulation, `sources == []`,
      `confidence is None` (distinct from the zero-hits case, spec
      `refusal-response-declines-explicitly-and-guides-reformulation`).
- [x] 4.2 GREEN: create `rag/nodes/aggregate_decline.py` — static decline copy per design's
      Interfaces section, no interpolation of any tenant value.
- [x] 4.3 RED — extend `tests/unit/rag/test_build_graph.py` (or equivalent routing test): pure
      `route_after_rerank` returns the new refusal value for `aggregate` + tabular signal;
      `"generator"` for `aggregate` + non-tabular signal (recorded exposure, unchanged); `route_
      after_guard` maps decline -> decline node, proceed -> generator; unknown intent still raises
      `ValueError`.
- [x] 4.4 GREEN: `rag/graph.py` (`:63-71`, mapping `:149-153`) — `"aggregate" -> "aggregate_guard"`
      edge, new `route_after_guard`, `aggregate_guard_enabled`-driven conditional-edge mapping
      (D6): enabled -> `{"aggregate_guard": "aggregate_guard"}`, disabled -> `{"aggregate_guard":
      "generator"}`.

  DEVIATION (design-consistent, spec-wording resolved): `route_after_rerank` routes
  `"aggregate"` -> `"aggregate_guard"` UNCONDITIONALLY (tabularity is not knowable pre-lookup,
  per design's own ledger — a pure route function cannot perform the async DB call). The D6
  kill switch lives in the conditional-edge MAPPING, exactly as design.md's ADR D6 specifies.
  `route_after_guard` (new, separate function) consumes `state["guard_decision"]` (set by the
  `aggregate_guard` node) to choose `"aggregate_decline"` vs `"generator"`. This satisfies every
  spec scenario's OBSERABLE behavior (verified via full `build_graph().ainvoke()` runs in
  `test_build_graph.py` and the near-miss suite) even though the spec's prose describes
  `route_after_rerank` consulting "the tabular-source signal" directly — that phrasing cannot be
  literal given design's own "tabularity is only knowable after retrieval" finding. Followed
  design.md's ADR over the spec's imprecise wording per apply's mandate to not freelance past
  design.

## Phase 5: Over-refusal near-miss suite (mandatory guard rail)

- [x] 5.1 RED+GREEN — create `tests/unit/rag/test_aggregate_guard_near_miss.py`, built on
      `build_graph` with faked analyzer + reranker (no LLM, no DB): (a) single-cell lookup over a
      tabular source ("¿Cuál es el Saldo del movimiento con Registro 12?", `intent="query"`) still
      reaches the generator; (b) filtered lookup ("¿Qué movimientos hay en la fecha 2026-03-01?",
      `intent="query"`) still reaches the generator; (c) a question merely containing an
      aggregate-sounding word but identifying one record is classified `"query"` and not routed to
      the guard; (d) a non-tabular aggregate question (`intent="aggregate"` over a transcript
      source) is NOT refused — routes to `"generator"`, recorded exposure per spec's dedicated
      scenario. These four map directly to spec `aggregate-query-guard`'s near-miss scenarios and
      bound the change's largest risk (over-refusal); none is optional coverage. **All 4 PASS.**

## Phase 6: Use case + API contract (D4)

- [x] 6.1 RED — extend `tests/unit/use_cases/test_query_knowledge_use_case.py` (actual path;
      `application` dir does not exist under `tests/unit`): graph mock resolving with
      `confidence=None` (refusal) vs. `confidence=0.0` (zero hits) produce distinguishable
      results, both with `sources == []` — this scenario already existed pre-change; new RED
      tests added for the `source_format_reader`/`aggregate_guard_enabled` wiring (spec
      `aggregate-refusal-has-a-distinct-response-shape`).
- [x] 6.2 GREEN: `application/use_cases/query_knowledge.py` — optional `source_format_reader` port +
      `aggregate_guard_enabled` flag, defaulted like the existing `fast_llm` parameter (`:37`).
- [x] 6.3 RED — extend `tests/unit/test_query_schema.py` (actual path; no `tests/unit/api/` dir
      exists): `QueryResponse(answer=..., sources=[], status="ok")` without `retrieval_agreement`
      still constructs (additive default `None`); `retrieval_agreement=0.75` round-trips via
      `model_dump()`; docstring/`Field(description=...)` states retrieval-fusion agreement and
      does NOT claim answer correctness or context sufficiency (spec `query-response-expone-
      confidence`).
- [x] 6.4 GREEN: `api/schemas/query.py` — add `retrieval_agreement: float | None = None`;
      `confidence` kept, docstring marked deprecated with the corrected semantics.
- [x] 6.5 GREEN: `api/routers/query.py` (`:102-110`) — build the `source_format_reader` adapter on
      the connection AFTER `set_tenant_guc`; map the guard's value onto both `confidence` and the
      new `retrieval_agreement` response field. Verified end-to-end by Phase 8's integration test.

## Phase 7: Telemetry (D5)

- [x] 7.1 RED — create `tests/unit/rag/test_aggregate_guard_telemetry.py`: in-memory span
      exporter asserts `rag.source_formats` (sorted, comma-joined, closed vocabulary),
      `rag.tabular_source_present` (bool), `rag.guard_decision` (`"decline"`/`"proceed"`),
      `rag.guard_degraded` (bool, lookup-failure only) on the `rag.aggregate_guard` span for both
      an ordinary query and a refused aggregate query. `rag.intent` already exists
      (`query_analyzer.py:68`) and needs no code change — assert it also carries `"aggregate"`.
      (All 3 tests passed immediately — the four span attributes were wired directly in Phase
      3.2's implementation per that task's own instruction; this phase is the confirmatory
      regression-lock suite, not a fresh RED→GREEN cycle. Noted as a deviation, not a gap.)
- [x] 7.2 GREEN: wire the four span attributes inside `rag/nodes/aggregate_guard.py`; no tenant
      data (question text, source names, ids, cell values) attached to any attribute. (Done in
      Phase 3.2.)

## Phase 8: Backend integration

- [x] 8.1 Integration test (testcontainers + httpx, existing `/query` fixtures, extended
      `tests/integration/test_query_endpoint.py` — the forecast's cited `test_query_router.py`
      does not exist in the repo): the XLSX AND the JSON dev reproduction both decline (Defect 1
      affects all tabular sources, not just XLSX); `confidence` is still present in the response
      body; a request without the tenant GUC cannot read source formats (RLS fails closed,
      D2/RBAC section) — verified against the APP role connection specifically (owner role
      bypasses RLS, so the first draft of this test was a false negative until corrected). All 3
      new + 8 pre-existing tests in this file PASS (11/11).

## Phase 9: Frontend — relabel + D4 compatibility fallback

- [x] 9.1 Modify `apps/frontend/types/api.ts` (`:57`): add `retrieval_agreement?: number | null` to
      the query response type, additive alongside `confidence`. Made it OPTIONAL (`?`), not just
      nullable, to honestly type the rolling-deploy skew this field exists to survive (an older
      backend genuinely omits the key) — a deliberate strengthening beyond the task's literal
      `number | null` wording.
- [x] 9.2 RED — extend `apps/frontend/tests/unit/ChatPanel.test.tsx`: mock
      `useQueryKnowledge` returning (a) both fields present -> badge uses `retrieval_agreement`;
      (b) only `retrieval_agreement` present (`confidence` absent/`undefined`) -> badge still
      renders correctly, no throw; (c) only `confidence` present (`retrieval_agreement`
      absent/`undefined`) -> badge falls back to `confidence`, no throw. Confirmed RED: (b) threw
      `Cannot read properties of undefined (reading 'toFixed')` exactly as design predicted.
- [x] 9.3 GREEN: `apps/frontend/components/organisms/ChatPanel.tsx:132` — change
      `confidence={msg.response.confidence}` to `confidence={msg.response.retrieval_agreement ??
      msg.response.confidence}`.
- [x] 9.4 RED — extend `apps/frontend/tests/unit/ConfidenceBadge.test.tsx`: label wording for the
      `>= 0.7`, `>= 0.4`, `< 0.4` branches names retrieval/search agreement, not "confianza" in the
      answer-quality sense; thresholds, `data-variant`, `data-testid`, and the `0.0`/`null`
      branches stay unchanged (spec `confidence-badge-mapea-float-a-color-y-label`).
- [x] 9.5 GREEN: `apps/frontend/components/atoms/ConfidenceBadge.tsx:39-67` — updated the
      Alta/Media/Baja copy to "Alta/Concordancia media/Baja concordancia de búsqueda"; numeric
      thresholds and branch structure byte-identical.
- [x] 9.6 GREEN: `apps/frontend/messages/{es,en}.json:27-31` — updated the `confidence.high/
      medium/low/noData` keys to match the new wording. Confirmed referenced by no component
      today — updated both locale files anyway so copy cannot drift further from the badge.
- [x] 9.7 RED+GREEN — extend `apps/frontend/tests/unit/ChatPanel.test.tsx`: aggregate-refusal
      scenario — `useQueryKnowledge` returns the decline shape (`sources: []`,
      `confidence: null`, `retrieval_agreement: null`); decline text renders verbatim,
      `ConfidenceBadge` shows "Sin dato" gray, zero citation elements (`queryAllByRole("link")`),
      no toast/error element (spec `chat-query`, `aggregate-refusal-renders-decline-with-neutral-
      badge`).

  NOTE: the pre-existing mock helper (`mockHook` + `isSuccess`/`data` overrides) cannot exercise
  ChatPanel's history-append path at all — confirmed the SAME root cause the two pre-existing
  `.skip`'d tests' comments already named (TanStack Query keeps a mutable ref to the LATEST
  `onSuccess`, not the one captured when `mutate()` was called). Built a new
  `mockHookWithAsyncSubmit` helper (stable `mutate` + a ref updated every render) that correctly
  simulates a real submit round-trip for tasks 9.2/9.7's four new tests. Did NOT touch the two
  pre-existing `.skip`'d tests (out of scope for this change; flagged as a real, separate debt
  item — see Risks).

## Phase 10: Quality gates

- [x] 10.1 Backend: `ruff check` (pass), `ruff format --check` (pass, after `ruff format .`
      reformatted 5 new/modified files), `mypy src` (pass, after adding an explicit
      `dict[Hashable, str]` annotation — mypy's dict-key invariance rejected the bare
      `dict[str, str]` inference against `add_conditional_edges`' `dict[Hashable, str]` param),
      `lint-imports` (pass, 3/3 contracts kept).
- [x] 10.2 Backend full suite once: `cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest` —
      see apply-progress / final report for the exact result.
- [x] 10.3 Frontend full suite once: `cd apps/frontend && npm test` — see apply-progress / final
      report for the exact result.
- [x] 10.4 Manual mutation check: satisfied via
      `test_guard_degraded_attribute_true_only_on_lookup_failure`
      (`test_aggregate_guard_telemetry.py`) — a full `build_graph().ainvoke()` run with a REAL
      port implementation (`_RaisingReader`, not a node-level mock) that raises inside the live
      `aggregate_guard` node; confirms the query still returns `result["answer"] == "answer"`
      (not a decline) and `rag.guard_degraded is True`. This is the equivalent live-invocation
      evidence the task asks for, expressed as a permanent regression test rather than a
      throwaway source edit + revert — no production file was mutated or needed restoring.

## Phase 11: Documentation

- [x] 11.1 Updated `docs/architecture/estado-actual.md`: added a `RAG / datos` table row for the
      aggregate guard (nodes, kill switch, fail-open, deferred non-tabular exposure) and extended
      the existing `confidence` paragraph to state the `retrieval_agreement` deprecation and the
      `None`-on-decline vs `0.0`-on-no-hits distinction.

## Deferred — NOT blocking this apply

Per proposal/design: retrieve-all-rows for a bounded source, ingest-time precomputed aggregates,
a structured-query path, and completeness-aware confidence recalibration. All gated on measured
aggregate-query volume (`NOT MEASURED`), which this change's telemetry (Phase 7) makes possible to
collect. Non-tabular aggregates (transcripts) remain a recorded, unguarded exposure (Phase 5.1d).
