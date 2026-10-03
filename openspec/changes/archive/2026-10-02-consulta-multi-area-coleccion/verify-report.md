```yaml
schema: gentle-ai.verify-result/v1
evidence_revision: sha256:05307de80c23bba7f37212bafaf1e95a6f791c9d4c04cde8097202e0b42c376b
verdict: fail
blockers: 0
critical_findings: 2
requirements: 46/46
scenarios: 278/280
test_command: "KB_REQUIRE_INTEGRATION=1 uv run pytest -v -m 'not memory' --no-cov (5 ordered chunks); uv run pytest -v -o addopts='' -m memory; npm run test:coverage; npx playwright test"
test_exit_code: 0
test_output_hash: sha256:05307de80c23bba7f37212bafaf1e95a6f791c9d4c04cde8097202e0b42c376b
build_command: "uv run ruff check .; uv run ruff format --check .; uv run mypy src; uv run lint-imports; npm run lint; npm run typecheck; npm run typecheck:e2e"
build_exit_code: 0
build_output_hash: sha256:042b37312a4e33883b3b5814b14475f02b240b0e957c6ea33ae635d8e51d837a
```

## Verification Report

**Change**: consulta-multi-area-coleccion (lane Grande)
**Snapshot**: branch `feat/consulta-multi-area-coleccion`, HEAD `de54bc4`, tree clean except `openspec/metrics/sdd-cycle-times.jsonl` (not touched)
**Mode**: Strict TDD (hybrid persistence)
**Date**: 2026-10-02. Docker daemon 28.1.1 up; all heavy suites run strictly sequentially.

### Completeness

| Metric | Value |
|---|---|
| Tasks total (tasks.md checkboxes) | 55 |
| Complete | 50 |
| Open | 5: task **2.5** (dev-DB backfill measurement, needs the user with a BYPASSRLS role) + G1-G4 (executed by THIS verify; checkboxes left for the orchestrator) |

### Gates (commands verbatim from `.gitlab/ci/lint.yml`, `.gitlab/ci/test.yml`, `Taskfile.yml`)

| Gate | Command | Exit | Result |
|---|---|---|---|
| G1 backend | `uv run ruff check .` | 0 | All checks passed |
| G1 backend | `uv run ruff format --check .` | 0 | 469 files already formatted |
| G1 backend | `uv run mypy src` | 0 | 210 source files, no issues |
| G1 backend | `uv run lint-imports` | 0 | 3 contracts kept, 0 broken |
| G1 frontend | `npm run lint` / `npm run typecheck` / `npm run typecheck:e2e` | 0 / 0 / 0 | clean |
| G2a backend (not memory) | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v -m "not memory" --no-cov` in 5 ordered chunks (unit+root 156 files; integration 4 x 16) | 0 x5 | **3317 passed, 1 skipped, 0 failed, 0 errors** (2347 + 261 + 217 + 218 + 274) |
| G2a backend (memory, isolated) | `uv run pytest -v -o addopts="" -m memory` | 0 | **16 passed**, 3318 deselected (613.7 s) |
| G2a partition | not-memory 3318 + memory 16 = 3334 collected | - | exact; **220/220 test files on disk collected** |
| G2a skip | only skip: `test_opensearch_span_appears_for_lexical_search` (`@pytest.mark.skip` at `tests/integration/observability/test_e2e_auto_instrumentation.py:495`) | - | allowed pre-existing skip |
| G2b frontend | `npm run test:coverage` (cwd uppercase `C:/.../apps/frontend`; script uses `--no-file-parallelism`, so no maxWorkers applies) | 0 | **199/199 files** (199 on disk, all reported assertions), **2095 passed, 2 skipped**, 0 failed |
| G2b coverage | thresholds 80/80/80/80 | - | Statements 93.5%, Branches 88.09%, Functions 93.43%, Lines 95.07%: above |
| G2b skips | `ChatPanel.test.tsx` `it.skip` x2 (`test_no_context_case_...`, `test_null_confidence_...`) | - | pre-existing at merge-base `614fcf5`; not cited by any delta |
| G2c e2e | `npx playwright test` (mock backend, Chromium) | 0 | **30 passed**, 0 failed, 0 flaky, 0 skipped; 11/11 spec files |
| G3 | `python scripts/check-spec-citations.py` | 1 | 61 unresolved, **17 NEW**; all 17 are base-spec citations inside requirements this change MODIFIES (14) or REMOVES (3, `chat-query` single-select). Expected red; see W1 for the one the delta carries forward |
| G4 | `task ci:validate` | 1 | `validate-ci-yaml.py` OK (8 files), `metrics.py health --strict` OK (379/379 rows since cutoff with effort), `check-spec-citations.py` red with the same 17 |

### G3 detail: the 17 expected-red citations

| Base spec:line | Requirement | Delta section |
|---|---|---|
| chat-query:257 | use-query-knowledge-mutation-solo-en-lib-api | MODIFIED (renamed) |
| chat-query:1824 | sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve | MODIFIED (renamed) |
| chat-query:2036, 2044, 2051 | selector-area-de-consulta-single-select | REMOVED |
| chat-query:2091 | selector-area-de-consulta-en-una-consulta-nueva | MODIFIED |
| chat-query:2131, 2138, 2146 | selector-area-de-consulta-en-una-conversacion-existente | MODIFIED (replaced) |
| conversation-endpoints:311, 319, 414 | listado-de-conversaciones-propias-por-persona-ordenado-por-actividad | MODIFIED (re-pointed) |
| conversation-endpoints:917 | compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo | MODIFIED (re-pointed) |
| conversation-persistence:249, 263 | proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion | MODIFIED (re-pointed) |
| custom-spans-llm-rag:389 | span-raiz-rag-pipeline-en-query-router | MODIFIED (re-pointed) |
| general-query-scope:146 | la-autorizacion-de-scope-es-explicita-y-fail-closed | MODIFIED, **but the delta still cites the same missing name** (W1) |

### Spec counts

- 15 delta files (14 capability deltas + 1 new capability `query-scope-selection`).
- Requirements: ADDED 14, MODIFIED 27, new capability 5 = **46 verifiable**; REMOVED 2.
- Scenarios: ADDED 61, MODIFIED 196, new capability 23 = **280**.

### Spec Compliance Matrix (summary)

Mapped by script against the backend `-v` output, the vitest JSON report and the Playwright JSON
report (index built from `def test_*` and `it` / `it.each` / `test` / `test.each` / `.skip` /
`describe` titles across `app`, `components`, `lib`, `stores`, `types`, `tests`).

| Class | Scenarios | Status |
|---|---|---|
| Named test(s) exist and PASSED | 252 | COMPLIANT |
| Live test passed; the scenario also names the old test it replaces or re-points | 5 | COMPLIANT |
| Playwright titles (`frontend-e2e`), all in `multi-area-scope.spec.ts`, passed | 4 | COMPLIANT |
| Verified by `npm run typecheck` (`types/api.test-types.ts` `@ts-expect-error`) or by vitest title in `types/api.test.ts` / `useCan.test.ts` | 15 | COMPLIANT |
| `frontend-app-shell` PROYECTOS: `sidebar lists only pinned projects` passed | 1 | COMPLIANT |
| `conversation-persistence` scope_kind set: cites module `test_conversation_scope`; covering `test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows` passed | 1 | COMPLIANT (S1) |
| `general-query-scope` "el selector de area no ofrece areas sin ninguna carpeta habilitada": pytest half passed, vitest citation missing | 1 | PARTIAL (W1) |
| `personal-projects` "la consulta de la barra no lleva el proyecto en su alcance": `test_project_bar_query_carries_no_project_in_its_scope` does not exist | 1 | **UNTESTED (C1)** |

**Compliance**: 278/280 compliant, 1 partial, 1 untested.

### Correctness / Coherence (load-bearing items)

| Item | Status |
|---|---|
| Correction C1 (RELIABILITY-001): availability only from the detail scope in `ChatPanel.tsx`; its 3 RED tests passed | Implemented |
| Correction C2 (RESILIENCE-001, option B): `SET LOCAL lock_timeout = '5s'` in migration `a6b7c8d9e0f1` up/down; runbook `docs/setup/consulta-multi-area-coleccion-deploy-runbook.md` exists, indexed in `docs/setup/README.md`, referenced by the downgrade refusal | Implemented |
| BM follow-up tests (M1a, M1h, M3a) in `de54bc4` | present, passed in G2a |
| Measurement script `apps/backend/scripts/measure_scope_selection_backfill.py` | present; the measurement itself (2.5) not run |
| Design D1-D14 | no contradiction found in the verified surface; apply-declared deviations (extra `onSuccess` conversation guard, draft on every URL entry change, no bar in `SidebarPinnedProjects`) are recorded in apply-progress-fe and break no spec |

### Review state

No content-bound receipt exists and none is obtainable: there is no lineage for this change in
`<git-common-dir>/gentle-ai/review-transactions/v1/`, and chains in this repo never advance past
genesis. Nothing was hand-authored. Mirror: `reviews/ledger.md`. Frozen severe findings
RESILIENCE-001 and RELIABILITY-001 were fixed (982faa4) and verified by the scoped validator
(approve, no fix-caused rows); this verify re-ran their tests green. Mutation: 47 mutants, 42
killed, 3 closed in de54bc4, 2 equivalent documented.

### Issues Found

**CRITICAL**
- **C1 - UNTESTED scenario** `personal-projects` / "la consulta de la barra no lleva el proyecto en su alcance": its named verifier `test_project_bar_query_carries_no_project_in_its_scope` (`ChatPage.test.tsx`, "a crear") does not exist anywhere in the repo; tasks 4.x never scheduled it. Only a compile-time partial guard exists (`types/api.test-types.ts:95`, `@ts-expect-error project_id must not be a QueryRequest body field`); no runtime test asserts the body emitted from the bar flow. After archive this becomes a new dangling citation and G3 goes red on it. Fix: a test-only addition (deterministic finding).
- **C2 - Task 2.5 open** (core pre-merge task): dev-DB backfill classification and max areas per org vs the cap of 100. Needs the user with a BYPASSRLS role; blocks merge. Not fixable by apply.

**WARNING**
- **W1** The `general-query-scope` MODIFIED delta (`specs/general-query-scope/spec.md:119`) still cites `test_area_selector_lists_todas_plus_granted_areas_only` (`AreaScopeSelector.test.tsx`, deleted by 4.4). The delta replaces the base requirement but carries the same dangling name forward, so this one of the 17 will NOT resolve at archive. Likely re-point to `test_area_selector_lists_todas_plus_granted_areas_and_enabled_folders_only`, after confirming its fixture is non-vacuous (2 granted areas vs a larger org catalog).
- **W2** G3 and `task ci:validate` are red on this branch until archive merges the deltas; the `lint:spec-citations` CI job is red if the PR is opened before archive.
- **W3** No content-bound review receipt; pre-commit / pre-PR `review-validate` reports `missing`.
- **W4** Non-blocking review rows stay open as `info`: RESILIENCE-002, RELIABILITY-002, RELIABILITY-003, 4 readability WARNINGs. Out-of-scope follow-ups from C2: `/health` does not check the alembic revision; `deploy.yml` cannot tell migrated + rollout-failed apart; a failed migration Job must be deleted before re-running `deploy:dev`.

**SUGGESTION**
- **S1** The `conversation-persistence` delta cites the module `test_conversation_scope` as a verifier; the checker accepts module stems, but naming `test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows` would be precise.
- **S2** Two pre-existing `it.skip` in `ChatPanel.test.tsx` (unrelated to this change).
- **S3** Tick G1-G4 in `tasks.md` (executed here; G3/G4 red only as expected).

### Verdict

**FAIL**: every gate is green except the expected citation red, but one scenario has no runtime test (C1) and task 2.5 is open (C2). C1 needs a test-only apply unit; C2 needs the user.
