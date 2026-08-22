# Apply Progress: frontend-claims-shape-guard

**Status**: 13/13 tasks complete (all 6 phases). Mode: Strict TDD.
**Lane**: Chico — single-file guard (`apps/frontend/stores/authStore.ts` + its test file only).
**Refusal reason used**: `malformed_token` (per `## Orchestrator decision` in `tasks.md`), NOT `missing_claims`.

## Phase-by-phase evidence

### Phase 1 — Regression baseline
- [x] 1.1 `npm run test -- tests/unit/stores/authStore.test.ts` (unmodified) → **26/26 passed**, including
  `test_set_session_decodes_jwt_to_claims` and `test_set_session_clears_on_missing_org_id`.

### Phase 2 — RED: new shape-guard tests
Added to `apps/frontend/tests/unit/stores/authStore.test.ts` (describe block `"setSession — project_ids
shape guard"`): `test_project_ids_single_string_normalized_to_array`,
`test_project_ids_invalid_shape_rejects_token`, `test_project_ids_array_with_non_string_elements_rejects_token`.

- [x] 2.1-2.3 `npm run test -- tests/unit/stores/authStore.test.ts -t "project_ids shape guard"` →
  **3/3 failed, for the right reason**:
  - single-string test: `AssertionError: expected 'proj-1' to deeply equal [ 'proj-1' ]` (Received: raw
    string, not normalized — the bare cast lets it through unchanged).
  - invalid-shape (`42`) and non-string-array (`[1,2]`) tests: `AssertionError: expected "clear" to be
    called at least once` (the malformed shape passed through, `clear()` never invoked).

### Phase 3 — Mandatory mutation A: ordering proof (executed BEFORE the real fix existed)
Backed up `lib/auth/useCan.ts` and `tests/unit/lib/auth/useCan.test.ts` to the scratchpad via `cp` first.

- [x] 3.1 Patched ONLY `useCan.ts:99` — added `Array.isArray(claims.project_ids) &&` before `.some(...)`
  in `canDoAnywhere`. `authStore.ts:163` deliberately left unguarded. Added 2 temporary tests to
  `useCan.test.ts` (describe `"MUTATION A — ordering proof (temporary, discarded before Phase 4)"`).
  Ran `npm run test -- tests/unit/lib/auth/useCan.test.ts -t "MUTATION A"` → **2/2 passed**: the crash
  (`TypeError` from `.some` on a string) is silenced.
- [x] 3.2 Same fixture (`project_ids` = runtime string `"proj-1"`): `claims.project_ids[0]` evaluates to
  `"p"` (first CHARACTER of the string, confirmed by assertion). Called the REAL
  `projectStore.getState().setActiveProjectId("p")` and asserted `projectStore.getState().activeProjectId
  === "p"` → **passed**. Full file sanity run (`npm run test -- tests/unit/lib/auth/useCan.test.ts`,
  no filter) → **13/13 passed** (11 pre-existing + 2 temporary), confirming the patch did not regress
  anything else.
  **This is the executed proof that patching the loud symptom (`useCan.ts`) alone leaves the quiet
  symptom (a one-character `project_id` persisted via the real `projectStore` and destined for
  `sessionStorage`/the `project_id` request field) fully reachable** — the whole argument for guarding
  at the parse boundary instead of at a screaming consumer.

  Reverted: `cp` from backup → `diff -q lib/auth/useCan.ts <backup>` = identical; `diff -q
  tests/unit/lib/auth/useCan.test.ts <backup>` = identical. `git status --porcelain` for both files:
  **empty** (confirms no diff versus the last commit either). Both files are byte-identical to their
  starting state.

### Phase 4 — GREEN: implement the guard
- [x] 4.1 Added hand-written `normalizeProjectIds(value: unknown): string[] | null` in `authStore.ts`
  (no zod, no external schema lib): non-empty string → `[value]`; array whose elements are ALL strings →
  passthrough; anything else → `null`.
- [x] 4.2 Replaced the line-163 cast (`decoded.project_ids as string[]`) with the normalized result,
  guarded immediately before the `claims` literal. On `null`: `get().clear()`, return
  `{ ok: false, reason: "malformed_token" }`. **Deviation from this task's original literal text**
  (which said `missing_claims`) — the `## Orchestrator decision` section at the top of `tasks.md` had
  already ruled that out before apply started; `malformed_token` is what was implemented, matching the
  orchestrator's explicit ruling, not the stale sub-task wording.
- [x] 4.3 `npm run test -- tests/unit/stores/authStore.test.ts` → **29/29 passed** (26 baseline + 3 new).

### Phase 5 — Mandatory mutation B: remove-the-guard proof
Backed up the GREEN `authStore.ts` to the scratchpad via `cp` first.

- [x] 5.1 Deleted the Phase 4 guard in full: removed the `normalizeProjectIds` function and its call site,
  restored the bare cast `project_ids: decoded.project_ids as string[]`. Ran
  `npm run test -- tests/unit/stores/authStore.test.ts -t "project_ids shape guard"` →
  **3/3 failed, identical failure signatures to Phase 2's RED** (same "expected 'proj-1' to deeply equal
  [...]" and "expected 'clear' to be called at least once" messages) — confirms the tests genuinely
  exercise the guard, not something else. Restored `authStore.ts` from backup: `diff -q` = identical.
  Re-ran the full file afterward as a sanity check → **29/29 passed again**, confirming the restore is
  exactly the GREEN state.

### Phase 6 — Verification
- [x] 6.1 `npm run typecheck` → **0 errors**. Exit code captured directly (`echo "EXIT_CODE=$?"`, no
  `tail` pipe): `EXIT_CODE=0`.
- [x] 6.2 `npm run test -- tests/unit/stores/authStore.test.ts tests/unit/lib/auth/useCan.test.ts
  tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts
  tests/unit/components/text-field.test.tsx` → **6 files / 79 tests passed**, `EXIT_CODE=0`.
- [x] 6.3 `npm run test:coverage -- tests/unit/stores/authStore.test.ts` → `authStore.ts` own row:
  **100% stmts / 92.68% branch / 100% funcs / 100% lines**, uncovered lines `196, 287-294` (eran `172, 263-270`; el arreglo de RISK-101 agrego un bloque de comentarios que corrio todo +24 lineas. Los cuatro porcentajes se RE-MIDIERON despues del arreglo y se sostienen identicos). Those lines
  are the pre-existing `roles_json` type-check (`if (typeof rolesJson === "string")`) and the
  `rehydrateFromSessionStorage`/eager-init code — both present, at different line numbers, before this
  change; neither belongs to the `project_ids` guard. The guard's own lines
  (`normalizeProjectIds`: 103-132 tras el arreglo de RISK-101, que compartio el predicado y agrego el bloque de comentarios; the null-check call site: 222-223) do **not** appear in the uncovered
  list — all 4 shape branches (string/non-empty; array/all-strings, and their negations) are exercised.
  **Caveat stated plainly**: this run's global-threshold `ERROR` lines (lines/functions/statements/branches
  all ~4-6%) are an artifact of scoping coverage collection to one test file — v8 coverage denominators
  include every frontend source file, most untouched by this run (`oidc.ts`, `useCan.ts`, `roleLabel.ts`
  show 0%). Per this repo's process rule, the full-suite gate is the orchestrator's to run once; this is
  not evidence of a coverage regression in this work unit.
- [x] (Not in `tasks.md`, required by the orchestrator's explicit prompt for this apply) `npm run lint`
  → **0 errors**, `EXIT_CODE=0`. 2 pre-existing warnings (`react-hooks/exhaustive-deps` in
  `app/(app)/chat/page.tsx:57` and `app/(app)/chat/[conversationId]/page.tsx:53`) — both in files this
  change never touched.

## Files changed (final state)

| File | Action | +/- | What |
|---|---|---|---|
| `apps/frontend/stores/authStore.ts` | Modified | +45/-1 | Added `normalizeProjectIds()` + guarded the `project_ids` cast; refuses with `malformed_token` on unrecognized shape. |
| `apps/frontend/tests/unit/stores/authStore.test.ts` | Modified | +47/-0 | 3 new permanent tests (Phase 2/4/5 evidence trail). |
| `apps/frontend/lib/auth/useCan.ts` | Touched then reverted | 0 (byte-identical) | Mutation A only — confirmed reverted via `diff -q` and empty `git status --porcelain`. |
| `apps/frontend/tests/unit/lib/auth/useCan.test.ts` | Touched then reverted | 0 (byte-identical) | Mutation A only — confirmed reverted via `diff -q` and empty `git status --porcelain`. |
| `openspec/changes/frontend-claims-shape-guard/tasks.md` | Modified | checkboxes only | All 13 tasks marked `[x]`; task 4.2 annotated with the `malformed_token` deviation. |

Single-file guard property holds: the only production file changed is `authStore.ts`.

## Not done / explicitly out of scope
- Full test suite: not run (orchestrator's job, once, per this repo's CLAUDE.md).
- `review/start(target)`: not started — apply executors never launch review; that is the parent
  orchestrator's decision after this batch.
- Commit/branch/push: none performed, as instructed. Tree left dirty.

## Contradicting the tasks/spec — stated plainly
- **Pre-existing dirty tree, contradicting "tree CLEAN"**: `git status --porcelain` shows
  `apps/backend/tests/integration/test_query_endpoint.py` (+51/-6) and
  `apps/backend/tests/integration/test_query_persists_turn.py` (+127 new) as modified, unrelated to this
  change and never touched in this session. These are backend integration test files; this change is
  frontend-only and never opened them for writing. Left untouched — not mine to revert or explain, and
  touching them was explicitly out of scope. Flagged here because CLAUDE.md's own review-gate hygiene
  rule depends on the tree being clean before `review-start`, and it currently is not.
- **Task 4.2's literal wording** said `missing_claims`; implemented `malformed_token` per the
  `## Orchestrator decision` section that precedes the phases in `tasks.md` — this is not a fresh
  deviation, it is executing the already-recorded ruling.
- Everything else implemented matches `tasks.md` and the spec delta
  (`openspec/changes/frontend-claims-shape-guard/specs/frontend-auth/spec.md`) as written.

## Rollback boundary
Revert `apps/frontend/stores/authStore.ts` and `apps/frontend/tests/unit/stores/authStore.test.ts` only.
No other production or test file has a net change.
