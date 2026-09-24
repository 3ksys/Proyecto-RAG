# Verify report: asignar-rol-administrador

**Branch**: `feat/asignar-rol-administrador` - **HEAD**: `7988925` (clean tree) - **Lane**: Grande - **Strict TDD**: active.
**Mode of this pass**: read-only contrast. No test, suite or gate command was run here; the runtime
evidence below was produced earlier on the same HEAD by the gates phase and a previous verify pass
(which hung on a 600 s watchdog after finishing its checks) and is cited, not re-measured.

**Verdict: PASS WITH WARNINGS** - 0 CRITICAL, 2 WARNING, 4 SUGGESTION.

## 1. Runtime evidence (cited)

| Check | Result |
|---|---|
| `task ci:validate` | rc 0; "ninguna cita nueva sin resolver" (1331 typed citations, 45 unresolved, all in baseline) |
| Backend static: `ruff check`, `ruff format --check`, `mypy src`, `lint-imports` | green (import-linter: 3 contracts kept) |
| Frontend static: `npm run lint`, `npm run typecheck` | lint with no warnings; typecheck rc 0 |
| Backend focused (`test_users_admin_role.py`, `test_admin_role_route.py`, `test_require_dependency.py`; `KB_REQUIRE_INTEGRATION=1 --no-cov`) | 73 passed, rc 0 |
| Frontend focused (`EditUserModal`, `useSetAdminRole`, `adminRoleChange`, `users-page` + 1) | 5 files, 88 passed, 0 failed |
| Backend full suite (split by ordered file list, memory files apart) | 2013 + 304 + 231 + 298 + 16 (memory) = **2862 passed, 1 deliberate skip** (OpenSearch without auto-instrumentor), 0 failed |
| Frontend `test:coverage` | **177/177 files**, 1750 passed + 2 skip; statements 92.32%, branches 86.48% (gate 80) |
| Mutation | frontend 26/26, backend 30/30 killed by assertion (`rc == 1`); see `apply-progress.md` |
| 4R (`reviews/ledger.md`, effort `medium` by user decision) | 0 BLOCKER/CRITICAL; 12 `info` rows, 11 `fixed` in the post-4R cleanup batch |

Integration evidence is real: `KB_REQUIRE_INTEGRATION=1` turns a skip into a failure, and the full
backend count includes the testcontainers suites.

## 2. Spec compliance matrix

Counted from the five deltas: **10 requirements** (2 ADDED, 8 MODIFIED), **93 scenarios**.

| Delta | Requirement | Kind | Scenarios | Implementation | Verifiers |
|---|---|---|---|---|---|
| api-endpoints | `put-users-admin-cambia-el-tipo-de-sujeto` | ADDED | 18 | `routers/users.py` `set_admin_role` (inline `profile.is_admin` gate before `sm()`), `apply_admin_role_change`, `_LOCK_ACTIVE_ADMINS_SQL` (`is_admin AND status='active' ORDER BY id FOR UPDATE`, RLS-scoped), `_SELECT_USER_FOR_UPDATE_SQL`, `_UPDATE_ADMIN_ROLE_SQL`, `_revocation_floor`, `_log_admin_role_change` after the transaction; `schemas/users.py` `SetAdminRoleRequest` (`StrictBool`, no default, `extra="forbid"`); `user_id: uuid.UUID` | all 18 resolve: 16 in `tests/integration/test_users_admin_role.py`, 2 (plus the malformed-id one) in `tests/unit/test_admin_role_route.py` |
| api-endpoints | `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` | MODIFIED | 15 | audit call in `create_user` only when `body.is_admin`, after the `try` (`via=post_users`, `before_is_admin=absent`) | new: `test_post_users_admin_emits_the_audit_line_and_member_does_not`, `..._rejected_with_409_or_422_emits_no_audit_line`, `..._by_admin_without_the_creation_key_returns_403`, `..._by_a_member_returns_403`; rest pre-existing, resolve |
| api-endpoints | `patch-users-asigna-el-sujeto-de-un-usuario-existente` | MODIFIED | 12 | `FOR UPDATE` on the PATCH select, `user_id: uuid.UUID` (RESILIENCE-001/002) | `test_patch_users_concurrent_with_a_promotion_answers_422_not_500`, `test_patch_users_malformed_user_id_returns_422_without_touching_the_database`; rest resolve |
| frontend-app-shell | `el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion` | ADDED | 10 | `EditUserModal.tsx` (role section outside the catalog branch, `view: form/confirm`), `lib/users/adminRoleChange.ts`, `lib/api/useSetAdminRole.ts` (`onSuccess` at hook level: invalidates `["users"]`, `clear()` only when `!isAdmin && userId === claims.sub`), `app/(app)/users/page.tsx` `handleSetAdminRole` (409 text verbatim) and `isSelf` | all resolve in `EditUserModal.test.tsx`, `adminRoleChange.test.ts`, `useSetAdminRole.test.ts`, `users-page.test.tsx` |
| frontend-app-shell | `las-pantallas-de-administracion-son-solo-del-admin` | MODIFIED | 9 | unchanged gate; new scenario shares property | resolve (incl. the `it.each` title `test_areas_pages_deny_a_member_without_requesting_areas`) |
| frontend-auth | `el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto` | MODIFIED | 7 | no code change; the two new scenarios share property with `test_api_client_clears_and_attempts_no_renewal_on_401` (`client.test.ts:159`, verified) and the unmount test | resolve |
| identity-provisioning | `bootstrap-del-primer-admin-por-comando-cli-idempotente` | MODIFIED | 5 | `scripts/bootstrap_admin.py` clears `level_id`/`subarea_id` (RESILIENCE-003) | `test_bootstrap_cli_promotes_an_existing_member_with_a_level_clearing_the_subject`; rest resolve |
| identity-provisioning | `aprovisionamiento-self-service-en-el-primer-login` | MODIFIED | 7 | comment fix only (`identity_adapter.py`) | resolve (`test_self_service_user_does_not_see_collections_created_after_provisioning` at `:1315`, verified) |
| level-access-grants | `el-admin-es-un-sujeto-de-la-misma-tabla-de-grants` | MODIFIED | 5 | no seeding on promotion | `test_promoted_user_reaches_the_admin_areas_without_seeding_any_row` |
| level-access-grants | `seis-permisos-de-administracion-con-minimo-no-destildable` | MODIFIED | 5 | guard of the ADDED requirement | shares property with the 409 and concurrency tests |

**Citation sweep.** Every `test_*` token in the five deltas, grepped as `def name` or as a quoted
`it` / `it.each` / `test` / `test.each` title across `apps/backend/tests` and `apps/frontend/tests`:
110 unique tokens, **100 resolve directly**. The other 10 are not dangling: 3 are file names
(`test_access_resolution`, `test_identity_provisioning`, `test_roles_permissions_write_surface`),
1 is a prefix (`test_role_`), 1 is an `it.each` title with a suffix (resolves on inspection), and
5 are **retired names** mentioned in "replaces / renamed from" prose copied verbatim from the main
specs (all five already appear in `openspec/specs/`). Baseline, consistent with `ci:validate`.

**Assertions spot-checked (they assert what the name says).**
- `test_put_admin_role_floor_is_the_next_whole_second`: monkeypatches `users_router._app_clock` to
  `1_800_000_000.4`; asserts the stored floor equals `1_800_000_001` UTC with `microsecond == 0`,
  `iat` `1_800_000_000` rejected, `1_800_000_001` passes.
- `test_put_admin_role_concurrent_cross_demotions_leave_exactly_one_active_admin`: T1 holds the locks
  uncommitted, waits for T2 on `pg_stat_activity.wait_event_type='Lock'`, then commits; asserts
  outcomes `["200","409"]` and exactly one active Admin. Time-independent.
- `test_put_admin_role_pending_admin_does_not_count_for_the_guard`: pending Admin present, 409, actor
  stays Admin. `..._admins_of_another_org_do_not_count_for_the_guard`: 409, counts 1 and 2 unchanged.
- `test_admin_role_change_emits_one_audit_line_after_commit`: real `configure_logging`, exactly two
  lines, ` INFO mobeats_kb.audit `, no `@` in any line.
- `test_use_set_admin_role_self_demotion_clears_the_session_even_after_unmount`: `unmount()` before
  resolving, status still `authed`, then `anon` with `claims` and `accessToken` null.

## 3. User decisions

| Decision | Evidence |
|---|---|
| Assign and remove the role from Usuarios | `EditUserModal` role section and `handleSetAdminRole` in `users/page.tsx` |
| Only an Admin can do it | inline `if not profile.is_admin: raise ForbiddenError` before the sessionmaker; `test_put_admin_role_non_admin_gets_403_before_touching_the_database`, `..._route_depends_on_no_require_org`, member-with-every-permission 403 |
| Admin creation audited | `_log_admin_role_change(via="post_users")` after commit; audit and no-audit tests on POST |
| Promote and demote close sessions (floor both ways, app clock, next whole second) | one `_UPDATE_ADMIN_ROLE_SQL` sets `tokens_valid_from = :floor` in both directions; `_revocation_floor` = `floor(_app_clock()) + 1`, UTC, passed as parameter (never `now()`); guard at `identity_adapter.py:666` rejects `iat < int(floor)`; revoke and next-second tests |
| Never zero active Admins (`pending` does not count) | lock set filters `status='active'`; guard `others = ids != target`; 409 via `LastActiveAdminError` raised after rollback; last-admin, pending, other-org and concurrency tests |
| Self-demotion only if another remains | same predicate with target = actor; `..._self_demotion_succeeds_when_another_active_admin_exists` and the last-admin 409 test |

## 4. Task completion

- `tasks.md`: **17 of 20 checked** (1.1-1.12, 2.1-2.4, 3.3-3.5). Unchecked: **3.1** (static gates),
  **3.2** (full suite once), **3.6** (`task ci:validate` and commits). The work behind the three is
  done and green (section 1); only the checkboxes were not ticked. See WARNING-1.
- `apply-progress.md` carries per-unit evidence for clusters 1 and 2, the post-4R cleanup batch and
  both mutation rounds. This pass appended the section "Gates y suites completas" with the numbers
  of section 1, which were missing.

## 5. Archive notes

- **Normative text outside blocks**: none left false. Confirmed the `tasks.md` claim that the
  `identity-provisioning` and `level-access-grants` touch points sit inside fully copied requirements.
- **Renamed tests in this change: none.** `test_edit_user_modal_explains_why_instead_of_offering_the_three_fields`
  keeps its name (`EditUserModal.test.tsx:229`, matches the delta). The five retired names of
  section 2 are pre-existing prose; the merge carries them unchanged.
- **Pre-existing drift, optional**: main `identity-provisioning/spec.md:702` cites
  `identity_adapter.py:243`; the comparison now lives at `:666`.
- **"a crear" markers**: 40 `**a crear**` markers in the deltas (api-endpoints 20,
  frontend-app-shell 17, level-access-grants 3) now point to tests that exist. The main specs keep
  the same convention (16 / 13 / 11 markers), so this is optional cleanup.
- Re-grep the line-number citations of the five specs after merging.

## 6. Issues

**CRITICAL**: none.

**WARNING**
1. `tasks.md` 3.1, 3.2 and 3.6 are unchecked although their evidence exists (section 1). Tick them
   before archive so the artifact matches the code state.
2. `apply-progress.md:3-4` header still says "Cluster 3 (gates, full suite, mutation) is pending";
   superseded by the mutation sections and the gates section appended in this pass.

**SUGGESTION**
1. Strip the 40 `**a crear**` markers at archive (optional; the repo convention keeps them).
2. Fix the `identity_adapter.py:243` to `:666` drift in main `identity-provisioning` while merging.
3. `bootstrap_admin.py` promotion does not raise `tokens_valid_from`. No requirement asks for it (the
   floor MUST applies to `PUT /users/{id}/admin`) and the bootstrap is a recovery CLI; noted only
   because it is the other path that changes the subject type.
4. The review ran at effort `medium` by explicit user decision (the repo table recommends `high`);
   the ledger records it. No action.
