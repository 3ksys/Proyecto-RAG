# Verification Report: query-latency-baseline

**Lane**: Chico | **Branch**: `feat/query-latency-baseline` | **Verified HEAD**: `a9c9214`
**Mode**: Strict TDD, hybrid persistence | **Date**: 2026-10-06
**Verdict**: **PASS WITH PENDING** (manual post-deploy cluster 3 and archive prose cluster 4 only)

Independent final verification. It started no review, correction or mutation loop.

## 1. Completeness

| Cluster | Status |
|---|---|
| 1 (apply 1.1-1.14) | all ticked; tests present and passing |
| 2 (gates, suite, 4R, mutation, ci:validate) | all ticked; re-run here against the final code |
| 2b (correction 2b.1-2b.4) | all ticked; commits `c6b16b9`, `f799761`, `40238bb`, `92c9f1d` are on the branch |
| 3 (manual post-deploy 3.1-3.3) | **pending, expected**: needs a dev deploy |
| 4 (archive prose 4.1-4.2) | **pending, expected**: resolved at archive |

## 2. Runtime evidence (current, against a9c9214)

`docker version`: server 28.1.1. `KB_REQUIRE_INTEGRATION=1`, `--no-cov`. Ordered file lists, chunks run
sequentially, output redirected to files with no pipe, exit codes read directly.

| Chunk | Files | rc | passed | failed | skipped |
|---|---|---|---|---|---|
| unit (all except the 3 ceilings) + `tests/test_*.py` | 157 | 0 | 2382 | 0 | 0 |
| integration, first half (ordered) | 33 | 0 | 485 | 0 | 1 |
| integration, second half (ordered) | 32 | 0 | 497 | 0 | 0 |
| ceilings (`xlsx_memory`, `json_memory`, `json_time`; `-o addopts=""`) | 3 | 0 | 16 | 0 | 0 |
| **Total** | 225 | | **3380** | **0** | **1** |

Total = 3381, which matches `--collect-only`. The single skip is the declared `@pytest.mark.skip` at
`tests/integration/observability/test_e2e_auto_instrumentation.py:495` (no OpenSearch OTel instrumentor).
That skip is gate-exempt.

Static gates, run verbatim from `.gitlab/ci/lint.yml` in `apps/backend`: `ruff check .` rc 0; `ruff format --check .`
rc 0 (475 files); `mypy src` rc 0 (211 files); `lint-imports` rc 0 (3 contracts kept).

Frontend: `git diff --stat dev..HEAD -- apps/frontend` is empty, so the frontend suite was skipped.

## 3. Spec compliance (6 deltas, 16 requirements, 61 scenarios)

Every scenario has a `Verificacion` line. All 77 test identifiers cited in the deltas were resolved against
the collected test index. Each one is collected, or it is a file name, or it is a historical/prose mention.
The scenarios they cite passed in the runs above.
- `route_after_*` scenarios that cite only `tests/unit/rag/test_build_graph.py` map to `test_route_after_rerank_aggregate_goes_to_aggregate_guard`,
  `test_route_after_guard_{decline,proceed,unknown_decision}_*` (lines 54-78). All of them passed.
- `scripts/check-spec-citations.py`: 1716 typed citations, 43 unresolved, of which **1 is NEW**: `openspec/specs/rag-graph/spec.md:259`
  (`test_route_by_intent_always_goes_to_retriever_query`). This is the known one, resolved by task 4.2 at archive.
  **No other new dangling citation.**

## 4. Frozen ledger (`reviews/ledger.md`)

12 rows, all `info`, and every row has an outcome. RISK-001 is accepted by the user for dev only. The other 11 are fixed with a commit.
There are no severe rows and no refuter.

## Issues

**CRITICAL**: none.

**WARNING**
1. The `reviews/ledger.md` mirror is stale in two places. It still says "La mutación de la tarea 2.4 sigue pendiente" (2.4 is done, per tasks.md and Engram #3045).
   It also says "Validador acotado del fix-delta: pendiente". No scoped fix-delta validation is recorded. There is no native receipt (known: lineages never advance past genesis),
   so pre-PR receipt validation cannot pass from this mirror.
2. `auto-instrumentation` keeps two **pre-existing, declared** `SIN VERIFICAR` scenarios, carried over in MODIFIED blocks:
   - the Redis span on arq **enqueue**;
   - the httpx span for Ollama embeddings.
   This change did not introduce them, but they remain without runtime coverage.
3. The current apply-progress revision (#3045) only summarizes the batch-1 TDD Cycle Evidence table ("Earlier evidence"). The table itself was overwritten by an upsert.
   The RED/GREEN columns cannot be re-checked row by row. The test files exist and pass.

**SUGGESTION**
1. The `rag-graph` delta (`:184`) re-states `test_lint_imports_rag_does_not_import_infrastructure`, which is already in the baseline of unresolved citations.
   The scenario is in fact verified by the `lint-imports` gate, which passed. Cite the gate instead of a nonexistent test at archive.
