## Verification Report

**Change**: sesion-multipestana-y-proyectos-admin
**Mode**: Strict TDD, hybrid artifact store (independent final verification)
**Snapshot**: branch `feat/sesion-multipestana-y-proyectos-admin`, HEAD `6e2fc8b` (worktree clean except the orchestrator's uncommitted `openspec/metrics/sdd-cycle-times.jsonl`, which was left untouched)
**Verdict**: **PASS WITH WARNINGS**: 0 CRITICAL, 3 WARNING, 3 SUGGESTION

---

### 1. Completeness: tasks mapped to evidence

The orchestrator deliberately left the `tasks.md` checkboxes unticked. Each task below is mapped to its evidence. **All 31 tasks are done.**

| Task | Status | Evidence |
|---|---|---|
| 1.1 RED admin create + member-refused-before-session | Done | a381afc; `test_an_admin_subject_without_platform_keys_can_create_one`, `test_a_member_without_the_key_is_refused_before_a_session_opens` (mutants D2-02/D2-05/D2-06 killed) |
| 1.2 pin `ver_consumo` in `test_admin_subject_does_not_hold_member_platform_permissions` | Done | a381afc; mutant D2-07 killed by that test |
| 1.3 GREEN `_can_create_personal_project` + `require_scope()` first line | Done | a381afc; `personal_projects.py:239,274,295` |
| 1.4 header + `_PERSONAL_PROJECT_REASON` | Done | a381afc |
| 1.5-1.6 RED for the 6 DELETE /auth/session tests | Done | 2bcd577; all 6 present in `tests/integration/test_auth_session_revocation.py` (RED observed: 405) |
| 1.7 GREEN route | Done | 2bcd577; `auth.py:169-209` |
| 1.8-1.9 audit test + log after commit with rowcount==1 | Done | 2bcd577; mutants D3-08/09/10 killed |
| 1.10 inventory entry | Done | 3dc0010; mutant D3-11 killed |
| 1.11 router docstring | Done | 2bcd577 (landed with B2, not B4; noted in cluster-1 progress) |
| 2.1-2.4 H1-H4 sessionHandoff | Done | eac7332 (+05a4fdb adoption-rejection CAS, 53ecabe broadcastLogout fallback) |
| 2.5-2.6 L1 logout revoke + broadcast | Done | a6c8e46 (+b176fad superseded mapping) |
| 3.1 F1 `canCreatePersonalProject` | Done | ce9a38b; mutants D1-D3 killed |
| 3.2-3.3 F2 Panel/Picker, required `canCreate`, copy | Done | df40c60; mutants D4-D6 killed |
| 3.4 P1 Providers starts handoff | Done | 0f28af0 |
| 3.5 E1 e2e + `/login` tightening | Done | 769bb91 (+53ecabe `abrir_logout_en_otra_pestana_cierra_las_demas`); Playwright 7/7 at edcb9c0, with only comment changes after it |
| 3.6 D1 ADR-038 + estado-actual (incl. DELETE row) | Done | 9ca3113; `estado-actual.md:536` row present; edcb9c0/223fcd6 updated ADR-018/032, auth-access, aws-architecture-dev, values-dev.yaml, build.yml |
| 4.1 static gates | Done | Re-run at HEAD in this phase, all exit 0 (section 2) |
| 4.2 full suite once | Done | Backend 3348 passed / 1 pre-existing skip (221/221 files) at c9ed731; frontend full re-run at HEAD in this phase, 202/202 files; Playwright 6/6 at c9ed731 and 7/7 at edcb9c0 |
| 4.3 mutation backend D3 | Done | D3-01..D3-11: 12/12 killed, rc=1 by named assertion, reverted_ok |
| 4.4 mutation backend D2 | Done | D2-01..D2-07: 7/7 killed |
| 4.5 mutation client D3 | Done | O1-O9 (incl. O2a/O2b): 10/10 KILLED |
| 4.6 mutation handoff + D2 frontend | Done | S1a-S12, B1-B5, A1-A4, D1-D6: 32/32 KILLED |
| 4.7 mutation hygiene | Done | Every row has `reverted_ok: true`, backend `parses: true` with rc==1, frontend files_reported==files_expected (12/12). The sha256 prefixes of the mutated originals (`oidc.ts` 1162d620, `sessionHandoff.ts` 13c0b32e, `authStore.ts` 592c43ce) **match HEAD**, so the mutation evidence covers the shipped bytes |
| 4.8 ci:validate + commits | Done | `task ci:validate` exit 0 at HEAD; 19 conventional commits, Spanish subjects, no AI attribution |

Extra work outside tasks.md: the self-row guard correction (c9ed731, user decision "option a") and the 4R correction (53ecabe, df642f9, b176fad, edcb9c0, 223fcd6, 6e2fc8b).

### 2. Build, tests and static gates (executed in this phase, at HEAD 6e2fc8b)

| Command | Exit | Result |
|---|---|---|
| `npx vitest run --no-file-parallelism` (CI `test:coverage` minus `--coverage`), cwd `C:/Users/...` uppercase | 0 | **202 passed (202) files; 2128 passed, 2 skipped (2130)**; 983.6 s. 202 files on disk (199 under `tests/` plus 3 colocated) = 202 reported. The 2 skips are the pre-existing `it.skip` at `ChatPanel.test.tsx:741,774`, not part of this change. test_output_hash (sha256 of log, prefix) `6b398300fc942dfe` |
| `npm run lint` | 0 | No ESLint warnings or errors |
| `npm run typecheck` | 0 | clean |
| `npm run typecheck:e2e` | 0 | clean |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | 470 files already formatted |
| `uv run mypy src` | 0 | no issues in 210 source files |
| `uv run lint-imports` | 0 | 3 kept, 0 broken |
| `task ci:validate` | 0 | metrics health OK; spec citations: no new unresolved citations (44 pre-existing unresolved). log hash `5cda8beaccddf271` |

**Why the backend full suite was not re-run.** `git diff c9ed731 HEAD -- apps/backend` touches only two test files: `test_auth_e2e.py` (a comment) and `test_auth_session_revocation.py` (WU2 date-bomb fix). No backend `src/` changed. The full suite passed at c9ed731 (3348 passed / 1 skip, KB_REQUIRE_INTEGRATION=1). The changed test file was re-run focused after the fix: 22 passed, 0 skipped. The backend mutation at 6e2fc8b ran against the same `src`.

**Why the frontend suite was re-run.** `authStore.ts::setSession` is a chokepoint that every login passes through, and it changed after c9ed731. The full re-run above is green.

**Playwright.** Not re-run here. `git diff edcb9c0 HEAD` on `apps/`, `.gitlab` and `charts` contains only comment lines (a grep for non-comment added/removed lines returned nothing), so the 7/7 result at edcb9c0 still applies.

### 3. Spec compliance matrix

There are 11 requirements and 67 scenarios across 6 deltas: frontend-auth 5 req / 28 sc, backend-session-tokens 1/8, personal-projects 1/7, rbac-authorization 1/6, frontend-e2e 2/5, conversation-endpoints 1/13.

Citation resolution was checked with a script over `apps/backend/tests/**/*.py` and `apps/frontend/tests/**`, including `it.each`/`test.each`/`.skip`. **80 typed citations, 74 resolved directly.** The 6 that did not resolve:
- `test_use_can_does_not_infer_permissions` and `test_frontend_has_no_local_permission_table` exist as an it-title prefix (`useCan.test.ts:68`) and a describe title (`useCan.test.ts:147`). They resolve.
- `never calls fetch, regardless of outcome`, `test_role_none_all_actions_forbidden` and `test_org_admin_all_actions_allowed` are names the spec text itself declares retired or replaced. Their absence is correct.
- `true` is a parser false positive.
- The replacement `revokes the server session with the pre-clear token and never calls /auth/logout` exists at `oidc.test.ts:524`.

Line citations `useCan.test.ts:62,82,107`, `useCan.hook.test.tsx:66,76` and `test_conversations_endpoint.py:1054` all point at the named test. `authStore.test.ts:792` does **not** (see W1).

Every cited vitest test ran green in the full run above. Every cited pytest test ran green in the c9ed731 full run (unchanged since, except `test_auth_session_revocation.py`, which was re-run focused at 22/22). The e2e scenarios were green at edcb9c0. All 67 scenarios: **COMPLIANT**.

Spot-checked against the source:
- `oidc.ts::logout` (`:583-598`) matches D3.b order 1-6 exactly.
- `authStore.ts::setSession` `superseded()` guards both the catch path and the success path (`:245,251,265`); mutants A1-A4 are killed.
- `auth.py::delete_session` applies `set_tenant_guc` before the UPDATE and audits after the async-with block (commit) only when rowcount is 1.
- `personal_projects.py` checks the gate on the first line, before `sm()`.

### 4. Strict TDD compliance

Apply-progress #3006, #3005, #3007, #3009 and #3012 each carry a TDD evidence table. RED was observed by assertion for the behavioural units. Declared born-green pins:
- 1.2: killed by D2-07.
- 1.1 reinforcement.
- H4 structural: RED shown by a temporary mutation.
- `test_no_authorization_decision_stays_an_offense_for_every_non_self_row_route`.
- E1 e2e: RED not observed for the original two; the correction's `abrir_logout_en_otra_pestana_cierra_las_demas` did have an observed RED against the pre-fix build.

Two REDs were import or collection failures rather than assertions (F1, H1 initially), and the progress reports declare that. Every test file listed exists and passes now.

### 5. Design coherence

D1-D7 are respected. D3.b matches the code verbatim. D5 (local predicate, same pattern as `_can_view_usage`) and D6 (pure function plus copy keyed on `canCreate`) match. Declared deviations, all already resolved through spec deltas:
- The self-row containment mechanism, added after the guard went red (user decision; conversation-endpoints delta).
- The adoption-rejection CAS (05a4fdb, frontend-auth delta).
- The `superseded` result (b176fad, frontend-auth delta).

### 6. Ledger resolution and snapshot identity

The frozen 4R ledger, as provided by the orchestrator:

| ID | Severity | Fix | In HEAD? |
|---|---|---|---|
| RELIABILITY-001 (full-load /logout never broadcast) | CRITICAL, corroborated | 53ecabe | Yes: one-shot channel in `broadcastLogout`; `logout-page-broadcast.test.tsx`; mutants B1-B5 killed |
| RELIABILITY-002 (date bomb) | WARNING | df642f9 | Yes: `_SEEDED_FLOOR`, `_floor_sql` |
| RESILIENCE-001 / RELIABILITY-003 (late /me after clear) | WARNING | b176fad | Yes: `superseded` in `authStore.ts`; A1-A4 killed; O9 killed |
| READABILITY-001..005 (stale prose) | WARNING | edcb9c0, 223fcd6, 6e2fc8b | Yes |
| RISK | empty | n/a | n/a |

The scoped validator approved (orchestrator-reported). All fix commits are ancestors of HEAD (`git log 3a1671f..HEAD`).

### 7. Docs and dangling-MUST sweep

ADR-038 (:96), ADR-032 (:66), ADR-018 (:111), `estado-actual.md` (:536 DELETE row, :537 /auth/logout retired, :564), `auth-access.md` (:31) and `aws-architecture-dev.md` were all updated.

The sweep greps `openspec/specs/**` with no truncation for: server-side revocation denial, client-side-only logout, `redirect=`, "only route", `Action.READ`, `POST /personal-projects`, `_NO_AUTHORIZATION_DECISION`, and Admin + `crear_proyectos`. Every contradicting normative text found lies inside a block the deltas MODIFY:
- frontend-auth `logout-limpia-token-y-revoca-sesion` (:466+).
- frontend-e2e :328 `redirect=`.
- conversation-endpoints :1043+.

The exception is the frontend-auth header map row 6 (:90), which tasks.md already assigns to archive (W3). `conversation-endpoints:1123` `require_scope("crear_proyectos")` is a guard fixture route, not a contradiction.

---

### Issues

**CRITICAL**: none.

**WARNING**
- **W1**: `specs/frontend-auth/spec.md:206` cites `authStore.test.ts:792`. The test `test_rehydrates_from_session_storage_and_never_writes_local_storage` is now at `:895`, displaced by this change's new authStore tests. When merging at archive, cite it by symbol instead.
- **W2**: No native review chain exists for this change. There is no lineage under the git-common-dir `gentle-ai/review-transactions/v1/` store, no `sdd/sesion-multipestana-y-proyectos-admin/review/*` Engram topics, and no `reviews/` dir. The ledger state above comes from the orchestrator brief and could not be checked against persisted artifacts. A receipt-validating gate (archive, pre-PR) has nothing to validate. This matches the known "review chains never advance past genesis" condition. Never hand-author a receipt.
- **W3**: The main `openspec/specs/frontend-auth/spec.md:90` (header row 6) still says "ya NO hay revocacion server-side". Archive must refresh it as tasks.md "Para el archive" declares, and must grep for the old test name `never calls fetch, regardless of outcome` after merging.

**SUGGESTION**
- **S1**: Backend mutant G-05b ("self-row exemption leaks to every mechanism") survives (rc 0, 11 passed). It is classified as equivalent by the orchestrator. This phase did not independently re-derive that equivalence.
- **S2**: The two original E1 Playwright tests were born green, with no RED observed. P1 was already committed, so this is acceptable, but it is a Strict-TDD evidence gap.
- **S3**: There is a pre-existing stale citation `openspec/specs/signoz-helm-deploy/spec.md:389` pointing at `estado-actual.md:569` (noted in cluster-3, outside this change).

### Final verdict
**PASS WITH WARNINGS**. Nothing blocks archive on spec, test or task grounds. W2 is a lifecycle-gate concern for the orchestrator, not a defect in the change.
