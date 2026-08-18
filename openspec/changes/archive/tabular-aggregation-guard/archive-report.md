# Archive Report: tabular-aggregation-guard

**Archived**: 2026-08-18
**Status**: Closed — merged, deployed to `dev`, validated against the original reproduction.

## Artifact provenance (Engram observation IDs)

| Artifact | Engram ID | Topic |
|---|---|---|
| Proposal | #2021 | `sdd/tabular-aggregation-guard/proposal` |
| Spec (5 delta specs, concatenated) | #2023 | `sdd/tabular-aggregation-guard/spec` |
| Design | #2024 | `sdd/tabular-aggregation-guard/design` |
| Tasks | #2025 | `sdd/tabular-aggregation-guard/tasks` |
| Verify report | #2030 | `sdd/tabular-aggregation-guard/verify-report` |

File halves (hybrid mode, authoritative for full text): `openspec/changes/tabular-aggregation-guard/{proposal.md,design.md,tasks.md,specs/**,reviews/{ledger.md,verify.md},apply-progress.md}`.

## Git state

`feat/tabular-aggregation-guard` merged to `dev` at `001ded2` in four commits, deployed to
`dev`, and validated there against the exact queries that exposed the original bug
(fabricated aggregate total). This report closes the SDD cycle; it does not decide whether to
ship — that decision was already made and executed.

## Task completion gate

`tasks.md` — all 39 implementation tasks checked `[x]` across 11 phases (Foundation, Analyzer,
Guard node, Decline+routing, Near-miss suite, Use case+API contract, Telemetry, Backend
integration, Frontend, Quality gates, Documentation). No stale unchecked tasks. Gate passes
without reconciliation.

## Verify-report reconciliation note

`sdd/tabular-aggregation-guard/verify-report` (#2030) recorded a **FAIL** verdict (1 CRITICAL:
`ruff check` failing on `rag/graph.py:20`, UP035 — should import `Hashable` from
`collections.abc`). This was a real, currently-failing gate at verify time, not a false
finding. It was fixed post-verify and is recorded as closed in `reviews/ledger.md`'s "Final
evidence" section (RESIL-005): `verify.md` froze `build_exit_code: 1` for a tree that no
longer existed by archive time; the orchestrator's addendum snapshot-scopes that frozen
record rather than rewriting history. The final tree's `ruff check .`, `ruff format --check .`
(289 files), `mypy src` (136 files), and `lint-imports` (3 contracts) all pass green — verified
independently, not re-taken from the original verify report. No CRITICAL issue blocks this
archive.

## Spec merges

Five delta specs under `openspec/changes/tabular-aggregation-guard/specs/`, merged into
`openspec/specs/`:

| Domain | Action | Details |
|---|---|---|
| `aggregate-query-guard` | **Created** | New capability, no prior spec existed. Copied the delta directly (4 requirements, 12 scenarios) into `openspec/specs/aggregate-query-guard/spec.md`, following the current spec-file convention (`# Spec:` header, plain `## Purpose`, plain-format `GIVEN/WHEN/THEN` scenarios, trailing `## Archived — provenance and post-merge status` section) modeled on the neighbouring `xlsx-ingestion-memory-bound` spec. Includes the corrected telemetry-scope errata (`RELI-002`). |
| `rag-graph` | **Modified into existing spec** | Merged into `openspec/specs/rag-graph/spec.md`. Modified 4 requirements: `ragstate-typeddict-define-el-contrato-del-grafo` (+2 fields: `guard_decision`, `source_formats`; `intent` gains `"aggregate"`), `query-analyzer-clasifica-intent-y-extrae-filtros` (enum + mandatory under-refusal tiebreak), `route-functions-son-puras-y-deterministas` (new `route_after_guard` function; carries the corrected routing-mechanism prose plus its errata note), `confidence-heuristica-rrf-en-state` (override to `None` on the refusal path). All other requirements in the file preserved unchanged. Top-of-file provenance blockquote updated to record the second touching change. |
| `query-answering` | **Modified into existing spec** | Merged into `openspec/specs/query-answering/spec.md`. Added `aggregate-refusal-has-a-distinct-response-shape` (new). Modified `query-response-expone-confidence` (stronger disclaimer: not context sufficiency, not arithmetic validity). All other requirements preserved unchanged. |
| `hybrid-search-fusion` | **Modified into existing spec** | Merged into `openspec/specs/hybrid-search-fusion/spec.md`. Modified only `reranker-node-fusiona-y-computa-confidence` to document `confidence`'s declared semantics (retrieval-fusion agreement, not context completeness or answer correctness). **All five original scenarios carried verbatim — no formula change, documentation only**, per the delta's own deliberate design. |
| `chat-query` | **Modified into existing spec** | Merged into `openspec/specs/chat-query/spec.md`. Added `aggregate-refusal-renderiza-rechazo-con-badge-neutral` (new). Modified `confidence-badge-mapea-float-a-color-y-label` (relabel: no longer "Alta/Media/Baja confianza", now names retrieval/search agreement; numeric thresholds and color mapping unchanged). All other requirements preserved unchanged. |

**Errata preserved across two of the five merges** (both corrections from the post-apply 4R
review, recorded inline in the merged requirement text plus the top-of-file provenance note):

1. `rag-graph`'s `route-functions-son-puras-y-deterministas` — the delta's routing prose
   originally (incorrectly) described tabularity as resolved before `route_after_rerank` runs;
   corrected to describe the real two-pure-functions-plus-one-node mechanism. The error was
   the orchestrator's own post-apply reconciliation mistake, not `sdd-apply`'s.
2. `aggregate-query-guard`'s telemetry requirement — originally required the source-format
   attribute "whether or not the query is refused" (read as "on every query regardless of
   intent"), contradicted by the shipped implementation and its own covering test. Corrected to
   scope the format lookup to `intent == "aggregate"` only.

Both errata notes are kept in the merged specs, not silently rewritten, because they record
that the paper was wrong and the code was right.

## Change folder move

**Not performed by this agent** — no Bash access. `openspec/changes/tabular-aggregation-guard/`
remains in place; the orchestrator is responsible for moving it to
`openspec/changes/archive/2026-08-18-tabular-aggregation-guard/` after this report is
persisted. This report does not claim the move has occurred.

## Dev validation evidence (post-merge, on `dev` at `001ded2`)

- **Aggregate query now declined correctly.** The query that previously returned
  `17,395,265.76` at confidence `0.90` (an order of magnitude wrong — row 35 of the source
  alone holds `Debe = 2.01E+08`) now returns an explicit refusal naming the mechanism and
  guiding reformulation, with the badge rendering "Sin dato" (`confidence=null` path) and no
  sources listed.
- **No over-refusal** — the change's highest-severity risk. The single-cell lookup ("registro
  1800036901, saldo") still answers `-1039568088.52` at `0.98` from one source, byte-identical
  to the pre-change result. Intent classified `query`, not `aggregate`.
- **No retrieval regression** despite the change touching `retrieval_port.py`,
  `retrieval_adapter.py`, and `reranker.py`.
- A false alarm was raised and resolved: the same lookup WITHOUT its filename prefix returned
  "not found" at `0.50` with unrelated sources. That is the pre-existing ranking/disambiguation
  weakness, not a regression — distinguished by one decisive re-query. It accidentally
  demonstrated the relabel's value: the `0.50` that used to read as answer confidence now reads
  "Concordancia media de búsqueda", correctly signalling that the search had not converged.

## Test evidence cited (not re-run — final-tree results, per time-budget directive)

- `KB_REQUIRE_INTEGRATION=1 uv run pytest` on the final tree: 1467 passed, 1 skipped, exit 0,
  2966.96s, coverage 89%.
- `ruff check .`, `ruff format --check .` (289 files), `mypy src` (136 files), `lint-imports`
  (3 contracts): all green.
- Frontend: 489 passed, 2 pre-existing skips, 0 failures.
- `helm lint` clean; the kill switch verified rendering in all three directions
  (default/`--set ...=false`/`--set ...=true`).
- Review: 4R (chokepoint-mandated, not size) → 1 CRITICAL + 9 WARNING + 4 SUGGESTION, 14/14
  closed; scoped fix-delta validator ESCALATED on a fix-caused CRITICAL (sprig's Helm `default`
  swallows boolean `false`, so the newly plumbed kill switch could never be turned off),
  resolved by explicit maintainer authorization and verified by execution.
- Delivered: 507 production lines, ~1,544 test lines, single PR with `size:exception` recorded,
  four commits.

## Review provenance (stated honestly)

The 4R was orchestrated directly with the four lens agents rather than through the native
review tooling, so **no content-bound `receipt.json` exists**. `reviews/ledger.md` already
declares this. The archive gate has no receipt to validate — this archive proceeds on the
documented evidence above (ledger + verify report + dev validation), not on a validated
receipt. No receipt validation or durable receipt reuse is claimed anywhere in this report.

## Open items carried forward (recorded in the archived specs, not just here)

1. **Aggregate-query volume remains unmeasured — and that is the design.** This change's
   telemetry (`rag.intent`, already emitted on every query) is the instrument that will finally
   measure it. Four deferred options (retrieve-all-rows for a bounded source, ingest-time
   precomputed aggregates, a structured-query path, completeness-aware confidence
   recalibration) are gated on that measurement, with the decision criterion recorded in
   `design.md`. Constraint on retrieve-all: no per-source size cap exists, XLSX can legally
   reach 220,000 rows / 80 MiB, and the dev JSON source is already 8,485 chunks.
2. **Non-tabular aggregates stay unguarded by construction** — recorded exposure, not a
   defect. NOT yet retested in dev (a `.docx` aggregate should NOT be declined).
3. **The ranking/disambiguation weakness** (a query that does not name its source pulls
   unrelated documents) is pre-existing and now more VISIBLE rather than worse, thanks to the
   honest label. Worth its own future change.
4. Wiring `useTranslations` into `ConfidenceBadge` remains pre-existing debt — the badge
   hardcoded its wording before this change.
5. Two stale descriptive phrases remain inside `verify.md`'s frozen as-reviewed record,
   contradicted by later lines in the same file and by `ledger.md`; `info` only, non-blocking.

## Follow-on

Next roadmap item: `ingest-csv-source-type` (then PPTX, then OCR). Registering `text/csv` in
the format registry will make `tests/unit/rag/test_tabular_formats.py` fail until CSV also
lands in `TABULAR_CONTENT_TYPES` — the tripwire this change added, working as designed.
Intended consequence: aggregate questions over a CSV source will then be declined by this
guard, extending the fix without any additional guard-node change.

## SDD Cycle Complete

The change has been fully planned, implemented, verified (with one post-verify fix recorded
and reconciled), reviewed (4R, no receipt), deployed to `dev`, validated there, and — pending
the orchestrator's filesystem move — archived. Ready for the next change.
