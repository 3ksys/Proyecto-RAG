# Tasks: frontend-claims-shape-guard


## Orchestrator decision: the refusal reason is `malformed_token`, NOT `missing_claims`

The tasks phase flagged its choice of `missing_claims` as an interpretation. It is ruled out, and
the reason is concrete rather than stylistic.

`missing_claims` maps to the `no_access` login code, and `oidc.ts:51-52` renders it as *"ID token is
missing required claims: … The user likely has no custom attributes set in the identity provider."*
For a token whose `project_ids` IS present but wrongly shaped, that message is **actively
misleading**: someone debugging would go check whether the IdP attribute exists, find that it does,
and be stuck. A wrong diagnostic message costs more than a missing one.

Use the existing **`malformed_token`** discriminant instead:
- It is semantically true — the token decoded, but its payload is malformed.
- It maps to `invalid_token` (`oidc.ts:37`), which is the right user-facing code: the token is bad,
  not the user's access level.
- It needs **zero** changes outside `authStore.ts` — the `ERROR_CODE_BY_REASON` map already covers
  it, so the spec's "single-file guard" property holds.

**Recorded tradeoff, deliberately not taken:** `malformed_token`'s log line is
`ID token rejected: malformed_token.`, which does NOT name the offending claim. A dedicated
discriminant (e.g. `invalid_claim_shape` carrying the claim name) would log better, at the cost of
touching the union, the error-code map and the message builder — expanding a Chico-lane change.
Worth doing if this failure mode is ever actually hit in the field; not worth pre-paying for now.
The ruled-out option is only `missing_claims`, because it is the one that lies.


## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~50-70 lines |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | Single PR |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| 1 | Shape-guard `project_ids` in `authStore.setSession` | PR 1 | `npm run test -- tests/unit/stores/authStore.test.ts` | N/A — frontend-only vitest, no Docker/backend | Revert `authStore.ts` + `authStore.test.ts` only |

## Phase 1: Regression Baseline

- [x] 1.1 Run `npm run test -- tests/unit/stores/authStore.test.ts` unmodified. Confirm `test_set_session_decodes_jwt_to_claims` and `test_set_session_clears_on_missing_org_id` still pass before any edit.

## Phase 2: RED — new shape-guard tests

- [x] 2.1 In `authStore.test.ts`, add `test_project_ids_single_string_normalized_to_array` (`VALID_PAYLOAD` + `project_ids: "proj-1"`); assert `claims.project_ids` equals `["proj-1"]`, status `authed`. Run; record RED.
- [x] 2.2 Add `test_project_ids_invalid_shape_rejects_token` (`project_ids: 42`); spy `clear`, assert called + status not `authed`. Run; record RED.
- [x] 2.3 Add `test_project_ids_array_with_non_string_elements_rejects_token` (`project_ids: [1, 2]`); same assertions as 2.2. Run; record RED.

## Phase 3: Mandatory mutation — ordering proof

- [x] 3.1 Back up `lib/auth/useCan.ts` (`cp`, never `git checkout --`). Add `Array.isArray(claims.project_ids) &&` before `.some(...)` at `useCan.ts:99` ONLY; `authStore.ts:163` stays unguarded. Temp test in `useCan.test.ts`: `project_ids` holding runtime string `"proj-1"` → `canDoAnywhere("READ", claims)` returns `false`, no throw — loud crash silenced.
- [x] 3.2 Same fixture: mirroring `chat/page.tsx:57,66-69`'s dataflow, `claims.project_ids[0]` is `"p"`; calling the real `projectStore.getState().setActiveProjectId("p")` leaves `activeProjectId === "p"` — the quiet bug stays reachable with only the crash patched. Restore `useCan.ts` from backup (`diff -q`); discard both temporary tests.

## Phase 4: GREEN — implement the guard

- [x] 4.1 In `apps/frontend/stores/authStore.ts`, add hand-written `normalizeProjectIds(value: unknown): string[] | null` (no zod): non-empty string → `[value]`; array of all strings → passthrough; else → `null`.
- [x] 4.2 Replace line 163's cast with the normalized result, before the `claims` literal. On `null`, call `get().clear()`, return `{ ok: false, reason: "malformed_token" }` — orchestrator decision overrides this task's original draft of `missing_claims` (see header note); `malformed_token` needs zero changes outside `authStore.ts` and does not misdirect debugging toward a present-but-wrongly-shaped claim.
- [x] 4.3 Run `npm run test -- tests/unit/stores/authStore.test.ts`. Confirm Phase 1's 2 baseline scenarios and Phase 2's 3 new tests all pass (29/29 passed).

## Phase 5: Mandatory mutation — remove-the-guard proof

- [x] 5.1 Back up `authStore.ts` (`cp`). Delete the Phase 4 guard, restoring the bare cast. Run Phase 2's 3 tests; confirm all 3 go RED. Restore from backup (`diff -q`) — never `git checkout --`.

## Phase 6: Verification

- [x] 6.1 `npm run typecheck` → 0 errors (gate; guard is runtime, not type-level). Confirmed via explicit exit-code capture (no `tail` pipe): `EXIT_CODE=0`.
- [x] 6.2 `npm run test -- tests/unit/stores/authStore.test.ts tests/unit/lib/auth/useCan.test.ts tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` → all green. 6 files / 79 tests passed, `EXIT_CODE=0`.
- [x] 6.3 `npm run test:coverage -- tests/unit/stores/authStore.test.ts` → `authStore.ts` own row: 100% stmts / 92.68% branch / 100% funcs / 100% lines, uncovered lines `196, 287-294` (re-medidos tras el arreglo de RISK-101, que corrio todo +24 lineas; los cuatro porcentajes se sostienen identicos. Pre-existing `roles_json`-type-check and eager-rehydration branches — unrelated to this change, both present before Phase 4). None of the 4 `project_ids`-shape branches (`normalizeProjectIds` lines 120-132 tras el arreglo; the null-check) appear in the uncovered list, so all 4 are exercised. Caveat, stated plainly: this single-file coverage run's REPORTED global threshold ERRORs (lines/functions/statements/branches all far below 80%) are an artifact of scoping the run to one test file — v8 coverage denominators include every source file in the frontend, most of which have no test run here (`oidc.ts`, `useCan.ts`, `roleLabel.ts`, etc. show 0%). The global gate is the orchestrator's to run once over the full suite, per this repo's CLAUDE.md; it is not evidence this work unit's own coverage regressed.
