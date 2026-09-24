# Apply progress: asignar-rol-administrador

**Cluster 1 (backend): done, 12/12 tasks (1.1–1.12). Cluster 2 (frontend): done, 4/4 tasks
(2.1–2.4).** Cluster 3 (gates, full suite, mutation): done (see "Gates y suites completas", "Mutación frontend" and "Mutación backend").

Mode: **Strict TDD**. Docker up (`docker version` → server 28.1.1). All focused runs used
`KB_REQUIRE_INTEGRATION=1`, `--no-cov`, `-m "not memory"` where it applies, output redirected to a
file, and the real exit code (never piped). The memory-ceiling files were not run.

## Commits

| Commit | Unit | Message |
|---|---|---|
| `6468035` | 1.1 | `docs(openspec): el piso de revocación sale del reloj de la app` |
| `3a74963` | B1 | `feat(usuarios): ruta PUT /users/{id}/admin con gate de sujeto Admin` |
| `79bad47` | B2 | `feat(usuarios): promover y quitar el rol con guarda del último Admin activo` |
| `8c4fb5b` | B3 | `feat(usuarios): auditar el cambio de rol y el alta de administradores` |
| `6cc40fc` | B4 | `docs(identidad): la asignación de Área y Nivel no se audita` |
| `eb36f39` | (fallout of B1) | `docs(openspec): corregir citas de línea desplazadas en test_require_dependency` |

`openspec/metrics/sdd-cycle-times.jsonl` was never staged.

## Work Unit Evidence

| Unit | Focused command (from `apps/backend`) | Exact result | Runtime evidence | Rollback boundary |
|---|---|---|---|---|
| 1.1 | N/A (spec text only) | N/A | N/A: documentation | Revert `6468035` |
| B1 | `uv run pytest tests/unit/test_admin_role_route.py tests/unit/test_require_dependency.py tests/unit/test_users_router.py --no-cov` | RED: `6 failed` (rc=1; route missing → 404 and the "route MUST exist" assertion). GREEN: `75 passed` (rc=0) | N/A: dependencies overridden; the real runtime is B2 | Revert `3a74963`: route, `SetAdminRoleRequest`, allowlist entry |
| B2 | `uv run pytest tests/integration/test_users_admin_role.py tests/integration/test_users_subject_assignment.py -m "not memory" --no-cov` | RED: `13 failed, 1 passed` (rc=1). GREEN: `20 passed` (rc=0) | Postgres testcontainer; requests and the race run as `mobeats_app` (asserted: `current_user = mobeats_app`, `rolsuper = false`, `rolbypassrls = false`); T2 observed with `pg_stat_activity.wait_event_type = 'Lock'` before T1 commits | Revert `79bad47`: `apply_admin_role_change`, three SQL constants, `_revocation_floor`, `_app_clock`; no data, no migration |
| B3 | `uv run pytest tests/integration/test_users_admin_role.py tests/unit/observability/test_logging_bootstrap.py -m "not memory" --no-cov` | RED (re-observed, see below): `2 failed, 17 passed` (rc=1). GREEN: `26 passed` (rc=0) | Real `configure_logging` + `capsys` on the root logger, plus a probe that reads the target from another connection at emission time | Revert `8c4fb5b`: `_log_admin_role_change` and its two calls |
| B4 | `uv run pytest tests/integration/test_identity_provisioning.py tests/unit/test_users_router.py -m "not memory" --no-cov` | `83 passed` (rc=0); `test_users_router.py` unchanged against HEAD | N/A: comments only | Revert `6cc40fc` |

**Cross-`tests/` sweep** (every test file that imports the router, `create_user`, the allowlist,
`app.routes` or the OpenAPI contract, plus the new files): 15 files, `309 passed` (rc=0), 0 skipped.

**Static gates** (verbatim from `.gitlab/ci/lint.yml` `lint:backend`): `ruff check .` → All checks
passed; `ruff format --check .` → 449 files already formatted; `mypy src` → no issues in 202 files;
`lint-imports` → 3 kept, 0 broken. `ruff format` moved no `# type: ignore` (diff grep: 0).

## TDD Cycle Evidence

| Task | RED | GREEN | REFACTOR |
|---|---|---|---|
| 1.2/1.3 | 6/6 failed by assertion (404, route absent) | 75 passed | `ruff format` reflow only |
| 1.4/1.5/1.8 | 11 failed by assertion on the 501 stub; `member_..._gets_403` **born green** (the B1 gate already existed) | 20 passed | Test fix: `conn_1` autobegan during the role check (test bug, not code) |
| 1.6 | Failed by `ImportError` (`LastActiveAdminError` missing), not by assertion | Passed; T2 was seen waiting on a lock | Its discriminating power (no `FOR UPDATE` → both pass) is proven by mutation in 3.3 |
| 1.7 | `revokes_older_tokens` failed by assertion (501); `floor_is_the_next_whole_second` failed by `AttributeError` (`_app_clock` missing) | Passed | Mutants "no `+1`" and "Postgres `now()`" belong to 3.3 |
| 1.9/1.11 | First run VACUOUS (see below). Re-observed against the B2 router: 2 failed by assertion (`0 == 2`, `0 == 1`) | 26 passed | Capture moved into the test body, with a positive control |
| 1.10 | **Born green** (the gate already exists, design V2), as the tasks declare | 2 passed | Their red goes by mutation in 3.3 |
| 1.12 | N/A (comments) | 83 passed | Rewritten line-count-neutral |

## Deviations and findings

1. **The first B3 RED was vacuous, and it was caught.** A fixture that called `configure_logging`
   during setup bound the handler to a `sys.stdout` (`CaptureIO`) that pytest REPLACES for the call
   phase (verified: different object ids). The line WAS emitted (pytest's "Captured log call" showed
   it), but `capsys` read `''`. That made the audit RED look right for the wrong reason, and would
   have made the negative audit tests pass by blindness. Fix: `audit.start()` configures logging
   inside the test body and asserts a control line reaches `capsys` first. RED re-observed by
   restoring the B2 router, then restored by `cp` and checked by hash
   (`7d0f4554d8adf8e8a162c259b3258032000ac44c` before and after).
2. **"After the commit" is verified, not assumed.** `_CommittedStateProbe` reads the target's
   `is_admin` from another connection at the instant the line is emitted. Observed:
   `[(member, True), (admin_b, False)]` and, for the create path, `[(new_id, True)]`.
3. **Floor injection point.** The tasks name `_revocation_floor(now=time.time)`. A default argument
   binds `time.time` at definition time, so it cannot be frozen by monkeypatching. Implemented as
   `_revocation_floor()` reading the module attribute `users._app_clock` on every call; the test
   patches `_app_clock`.
4. **The "401" of the floor tests is checked on the real adapter**
   (`PostgresIdentityAdapter.resolve_by_user_id` raising `IdentityResolutionError`, which
   `get_current_claims` maps to 401), not by an HTTP round trip: the HTTP path to
   `resolve_by_user_id` needs `session_auth_enabled`, a global setting.
5. **Audit format.** D8 fixes the keys, not how the values are rendered. Chosen: booleans in
   lowercase (`true`/`false`), `before_is_admin=absent` on create, a missing id as `none`.
6. **B1 left a temporary `501` body** after the gate, replaced by B2 in the next commit (an
   intermediate state in branch history, never pushed).
7. **A line shift caused by B1 was fixed** (`eb36f39`): the new allowlist entry pushed
   `test_require_dependency.py` down 14 lines, which made two citations in
   `openspec/specs/query-answering/spec.md` stale (`:1314` → `:1328`, twice; `:2092` → `:2106`).
   Both were exact before. The B4 comments were rewritten line-count-neutral because
   `test_identity_provisioning.py:1315` is cited below the edited comment.
8. **Stale non-normative citations** (change artifacts only, not fixed): `design.md` V3
   `users.py:309` and the `proposal.md` citations into `routers/users.py` and `schemas/users.py`
   point to pre-change lines. The design's `identity_adapter.py:666` is unchanged (the B4 edit is
   net zero).
9. **The requirement body of `api-endpoints` (`:59-63`) still says "un piso igual a `now()`
   dejaría vivo un token del mismo segundo".** That is the reason for the ceiling, and it stays
   true. Only the scenario was rewritten in 1.1, as the task asked.

## Contract for cluster 2 (frontend), as implemented

- `PUT /users/{user_id}/admin`, body `{"is_admin": <JSON boolean>}` (required, no default,
  `extra="forbid"`).
- **200** → `UserManagementItem` (`id`, `email`, `display_name`, `status`, `subject`), the same shape
  as a `GET /users` row. Promoted: `subject = {is_admin: true, …all null}`. Demoted: every field
  null, `is_admin: false`. A no-op returns the current row unchanged (a Member keeps their Area and
  Level).
- **403** non-Admin subject; **404** unknown or other-org id; **409** would leave zero active
  Admins; **422** invalid body. All errors are RFC 7807 `application/problem+json`, and **`detail`
  is sanitized to a generic string** by `error_handlers.py` (409 → `"Conflict."`, 404 → `"The
  requested resource was not found."`). **Map by status code only**; the backend's own 409 text
  never reaches the client.
- The target's `tokens_valid_from` rises in both directions. When an actor demotes themselves, their
  own `PUT` returns 200 and their NEXT request is 401. When someone else is promoted or demoted,
  that user's next request is 401 (re-login).
- `user_id` in the path is a plain `str`, the same as `PATCH`. A non-UUID id was not exercised
  (not verified whether it gives 404 or 500).

---

# Cluster 2 (frontend)

Mode: **Strict TDD**. Focused vitest runs from `apps/frontend` (cwd `C:\...`, uppercase drive
verified with `process.cwd()` on every run), `--maxWorkers=2`, JSON reporter; a file counts as
executed only if it reported at least one assertion. Every run included the cross-cutting guards
(`token-ledger`, `token-contrast`, `tokens`, `no-light-mode-tokens`, `no-hardcoded-colors`,
`text-field`, `no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`,
`native-control-themed-background`, `admin-screens-subject-gate`). No full suite, no mutation
(both belong to cluster 3).

## Commits

| Commit | Unit | Message |
|---|---|---|
| `10372e0` | F1 (2.1, 2.2) | `feat(usuarios): hook useSetAdminRole y texto de confirmación` |
| `7fbe310` | F2 (2.3, 2.4) | `feat(usuarios): asignar y quitar el rol de administrador desde Usuarios` |

`openspec/metrics/sdd-cycle-times.jsonl` was never staged.

## Work Unit Evidence

| Unit | Focused command | Exact result | Runtime evidence | Rollback boundary |
|---|---|---|---|---|
| Safety net | `vitest run EditUserModal users-page useAssignUserSubject $GUARDS` (before any edit) | 13 files / 13 with assertions, 123 passed, rc=0 | — | — |
| F1 | `vitest run adminRoleChange useSetAdminRole useAssignUserSubject $GUARDS` + `npm run typecheck` + `npm run lint` | 13 files / 13 with assertions, 83 passed, rc=0; typecheck rc=0; lint rc=0 | N/A: `jsdom` + test `QueryClient`; the post-unmount effect is proven by `unmount()` before the response resolves | Revert `10372e0`: `useSetAdminRole.ts`, `adminRoleChange.ts`, `SetAdminRoleRequest`, two test files, one comment |
| F2 | `vitest run EditUserModal users-page adminRoleChange useSetAdminRole useAssignUserSubject UserTableRow FormModalShell $GUARDS` + `npm run typecheck` + `npm run lint` | 17 files / 17 with assertions, 167 passed, rc=0; typecheck rc=0; lint rc=0 | N/A: no e2e for this flow (see below); the real backend contract is fixed by B2/B3 | Revert `7fbe310`: the modal's role section and confirm view, `handleSetAdminRole`, `isSelf`, the tests |

## TDD Cycle Evidence

| Task | RED | GREEN | TRIANGULATE / REFACTOR |
|---|---|---|---|
| 2.1 | First run failed by import resolution (module missing); then an empty stub made both tests fail **by assertion** (`expected 1 to be 3`, deep-equal) | 2 passed | Second test pins that `isSelf` only matters when removing the role. Confirm labels later changed to `Sí, …` in F2 so the confirm button never shares an accessible name with the form button |
| 2.2 | Stub hook (throws): 5/5 failed by assertion | 5 passed | Two negative controls added beyond the spec: a no-op self-promotion and a rejected (409) self-demotion must NOT clear the session. They pass against a hook that never clears; their power is for mutation in 3.4 |
| 2.3 | 12/12 new tests failed (`Unable to find … "Convertir en administrador"` / `"Quitar rol de administrador"`). The re-scoped `:234` query stayed green (property preserved) | 35 passed (23 existing + 12 new) | Cancel test strengthened: asserts the confirm button is gone, not only that the form button is back (the latter could pass while still on the confirm view) |
| 2.4 | 6 new tests failed (`Unable to find role="alert"`, `mutateAsync` not called); `another_admin_row_is_not_self` passes by construction (negative control) | 31 passed (25 existing + 6 new; `it.each` counts 3) | — |

## Files

- Created: `apps/frontend/lib/users/adminRoleChange.ts`, `apps/frontend/lib/api/useSetAdminRole.ts`,
  `apps/frontend/tests/unit/lib/users/adminRoleChange.test.ts`,
  `apps/frontend/tests/unit/lib/api/useSetAdminRole.test.ts`.
- Modified: `apps/frontend/types/api.ts` (`SetAdminRoleRequest` + the stale "todavía sin backend"
  comment), `apps/frontend/components/organisms/EditUserModal.tsx`,
  `apps/frontend/app/(app)/users/page.tsx`, `apps/frontend/tests/unit/components/EditUserModal.test.tsx`,
  `apps/frontend/tests/unit/app/users-page.test.tsx` (mock of `useSetAdminRole`; the member-denial
  test also asserts the new hook is not called), `apps/frontend/tests/unit/lib/api/useAssignUserSubject.test.ts`
  (comment only).
- Line endings preserved per file (CRLF files edited with the Edit tool or `io.open(newline="")`);
  `git diff --stat` proportional in both commits.

## Decisions and deviations (cluster 2)

1. **`mountedRef` guard in `EditUserModal`.** Design ("Las tres preguntas", 2) says what follows the
   `await` is a no-op on an unmounted component. It is (React 18 does not warn), but that is not
   testable. The modal now skips post-`await` work when unmounted, and
   `test_edit_user_modal_role_change_resolving_after_unmount_touches_nothing` asserts
   `onOpenChange` is not called and `console.error` stays silent. The session effect stays in the
   hook. Candidate mutant for 3.4: remove the guard.
2. **Self detection reads `authStore.getState().claims?.sub` at resolve time**, not captured at
   launch. `sub` equals `users.id` in backend-session mode (`authStore.ts` comment near `:308`). In
   IdP-token mode (local Keycloak) `sub` is not `users.id`, so a self-demotion there would not
   clear immediately; the next request's 401 still clears it. Declared, not fixed.
3. **`onSuccess` order: invalidate `["users"]`, then `clear()`.** Spec says every successful change
   refreshes the list. On self-demotion that refetch goes out with a revoked or absent token and
   ends in 401 → `clear()` again (idempotent). One wasted request, accepted.
4. **Error view.** After a rejected change the modal stays on the confirm view with the alert;
   "Cancelar" returns to the form and clears the error.
5. **Confirm button is `bg-destructive`** for both directions (promoting also removes things), same
   token family as `DeleteConversationDialog`.
6. **No e2e, and no route in `tests/e2e/fixtures/mock-backend.ts`.** Neither the spec nor the tasks
   ask for one (tasks: "sin e2e para este flujo"), and no e2e spec exercises `/users` today.
7. **No test renamed.** The spec-cited names in the two frontend deltas all resolve in
   `apps/frontend/tests` (sweep run after the commits); the only unresolved ones are the backend
   test (lives in `apps/backend`) and the two roles-permissions names that the delta itself marks as
   replaced.

## Suggested additions to 3.4 (frontend mutation)

- Remove the `mountedRef` check after the `await` in `handleConfirmRoleChange`.
- Drop `!isAdmin &&` from the hook's self-clear condition (killed by the no-op self-promotion test).
- Map 409 from `detail` instead of status (killed by the 409 test: `detail` is `"Conflict."`).

## Lote de limpieza post-4R

Fixes for the 11 `info` rows of `reviews/ledger.md` (0 severe; no refuter, no correction
transaction). Branch `feat/asignar-rol-administrador`, from `83acc3e`. One commit per unit.

### Commits

| Ledger row(s) | Commit | What |
|---|---|---|
| RESILIENCE-002 + RELIABILITY-002 | `6b37d40` | `user_id: uuid.UUID` on `PATCH /users/{user_id}` and `PUT /users/{user_id}/admin`; SQL still receives `str(user_id)`. OpenAPI 422 descriptions + api-endpoints delta (PUT table row, PUT scenario, PATCH requirement now **MODIFIED**, copied whole) |
| RESILIENCE-001 | `c48c778` | `FOR UPDATE` on `_SELECT_USER_SQL` (its only reader is the PATCH, so no variant was needed). Delta: PATCH paragraph + scenario. design.md Riesgos and tasks.md "Deuda declarada" marked closed |
| RESILIENCE-003 | `12563c5` | `bootstrap_admin.py` UPDATE sets `level_id = NULL, subarea_id = NULL`; WHERE widened to `(is_admin IS DISTINCT FROM true OR subarea_id IS NOT NULL)`. Comment rewritten. identity-provisioning delta: paragraph + scenario |
| RELIABILITY-001 | `5e854e0` | Integration test: Admin alta rejected with 409 and 422 emits no `admin_role_changed`. Delta scenario added |
| READABILITY-002 | `ed64d7e` | `users.py` comment: the guarantee is scoped to the PATCH and names `_UPDATE_ADMIN_ROLE_SQL` / `PUT /users/{user_id}/admin` as the only type writer |
| READABILITY-003 | `0dfc070` | Notes in `settings.py` (`log_level`) and `logging_config.py`; new section "Auditoría del cambio de rol de administrador" in `docs/setup/auth-access.md` §5 (format, fields, INFO dependency) |
| READABILITY-005 | `52d7742` | `test_require_dependency.py`: "uncheckable" -> "could be unticked" (same line count) |
| READABILITY-004 | `6e9ac64` | `adminRoleChangeText` takes `targetStatus` + `targetHasLevel`; `AssignSubjectTarget.status`; page passes it; delta requirement + scenario |
| READABILITY-001 | `d680f4e` | `EditUserModal.tsx` header: PATCH is the subject-assignment endpoint; the type changes through `PUT /users/{id}/admin` |
| (line-citation drift) | `9f5f134` | `openspec/specs/api-endpoints/spec.md` `test_users_router.py:242` -> `:243` (the new `import pytest`); frontend-app-shell delta `EditUserModal.test.tsx:228-235` -> `:229`; `NewAreaSourceModal.tsx` `settings.py:765` -> `:896` (was already stale at `:891` before this batch) |

### Reds seen (test -> failure before the fix)

| Test | Red before the fix |
|---|---|
| `test_put_admin_role_malformed_user_id_returns_422_without_touching_the_database` (3 params) | `AssertionError: Expected 422, got 500` x3 (sessionmaker that must not open) |
| `test_patch_users_malformed_user_id_returns_422_without_touching_the_database` (3 params) | `AssertionError: Expected 422, got 500` x3 |
| `test_patch_users_concurrent_with_a_promotion_answers_422_not_500` | `Expected 422, got 500`; log shows `CheckViolationError ... users_subject_shape`. Re-confirmed with the final test body by mutation: `FOR UPDATE` removed (cp backup, hash `23069363...` -> `dbaaa9e2...` -> restored `23069363...`) -> same 500 |
| `test_bootstrap_cli_promotes_an_existing_member_with_a_level_clearing_the_subject` | `returncode != 0`, stderr `users_subject_shape` |
| `test_post_users_admin_rejected_with_409_or_422_emits_no_audit_line` | Born green (no behaviour change). Mutant "log in `finally:`" applied (cp backup, hash `23069363...` -> `1cd170d9...`): killed by assertion `a rejected alta MUST NOT leave an admin_role_changed line`; `test_post_users_admin_emits_the_audit_line_and_member_does_not` PASSED under the mutant (it survived before). Restored, hash `23069363...` |
| 3 new `adminRoleChange.test.ts` variants | `AssertionError: expected '¿Convertir en administrador? Pierde s…' to match /no pierde ninguna asignación/i` (and `/nunca inició sesión/i` x2). The member-with-Level test was born green (characterizes the unchanged text) |
| `test_edit_user_modal_promote_confirmation_depends_on_the_target` | `toHaveTextContent(/nunca inició sesión/i)` failed: the modal did not pass `status` |

### Focused runs (final)

- Backend (`--no-cov`, `KB_REQUIRE_INTEGRATION=1`, memory-ceiling files excluded):
  `test_users_router.py test_admin_role_route.py test_require_dependency.py test_users_admin_role.py
  test_users_subject_assignment.py test_bootstrap_admin_cli.py` -> 113 passed, 0 skipped, rc=0. Also
  `test_dsn_special_characters.py test_reset_dev_guards.py` (other bootstrap callers) -> 39 passed;
  `-k bootstrap` over `test_identity_provisioning.py` -> green; `tests/unit/observability` -> green.
- Frontend (vitest from `C:\` uppercase via `cmd /c`): `adminRoleChange EditUserModal users-page
  useSetAdminRole useAssignUserSubject usersWireContract` + 5 guards -> 11 files / 11 reported, 136
  passed, rc=0.
- Static: `ruff check .` OK, `ruff format --check .` 449 formatted, `mypy src` 0 issues,
  `lint-imports` 3 kept; `npm run typecheck` rc=0, `npm run lint` no warnings.
- Full suite and mutation NOT run here (next step, per the brief).

### Contradictions with the brief, and decisions

1. **"El 422 (coherencia) del alta con `is_admin=true`" does not exist.** With `is_admin=true` the
   handler never runs `_verified_subject`; the only 422 is the SHAPE one (Admin + Area/Level), raised
   by Pydantic before the handler. The test covers that 422 anyway, but only the 409 can kill the
   `finally:` mutant. Stated in the test docstring and the delta scenario.
2. **The handler masks the detail of an `HTTPException(422)`** (`"detail":"HTTP Error"`), so the
   concurrency test could not assert "administrator" in the body. It uses a control instead: the same
   body on an uncontended Member returns 200, which ties the 422 to the admin branch. Pre-existing:
   the PATCH main-spec scenario says "422 con la causa nombrada", which the wire does not show.
3. **`_SELECT_USER_SQL` has one reader (the PATCH)**, so `FOR UPDATE` went on it directly instead of
   a variant; the comment says a future non-writing reader must use an unlocked variant.
4. **The api-endpoints delta listed the PATCH requirement under "Sin cambios, a propósito".** It is
   now MODIFIED (copied whole from `openspec/specs/api-endpoints/spec.md:1033-1173`) with the UUID and
   concurrency clauses.
5. **No existing logging/users runbook in `docs/`**; `docs/setup/auth-access.md` is the users doc, so
   the audit format went there (§5), with a note that its `role_grants` text predates 2b.4. No new file.
6. **Extension beyond the brief (READABILITY-004):** demoting a `pending` Admin also claimed "Se cierra
   su sesión"; the same session rule now applies there (own test + delta line).
7. **Bootstrap does not bump `tokens_valid_from`** nor emit the audit line when promoting an existing
   Member. Not asked; documented in `auth-access.md` ("no emite esta línea").

## Mutación frontend

Tarea 3.4, contra HEAD `3c512a5` (el código que se embarca). Harness de scratchpad (`rolfe-harness.py`):
por mutante, backup `cp` tomado inmediatamente antes, sha256 antes de mutar / mutado / revertido,
conteo exacto de matches por reemplazo (un MISS aborta el mutante), revertido desde ese backup. Vitest
lanzado con `cwd` `C:\...` en mayúscula, `--coverage.enabled=false`, reporter JSON; se corrió SOLO el
archivo de test dirigido y se verificó que reportó aserciones. Una falla cuenta solo si es de
aserción y el archivo no tuvo error de suite (compilación/import).

Línea base sin mutar: `useSetAdminRole` 5/5, `EditUserModal` 36/36, `users-page` 31/31,
`adminRoleChange` 6/6; los cuatro archivos con aserciones, rc=0.

| Id | Mutante | Test que lo mata | Falla |
|---|---|---|---|
| H1 | hook: sin `authStore.clear()` en autodegradación | `test_use_set_admin_role_self_demotion_clears_the_session_even_after_unmount` | aserción: `expected 'authed' to be 'anon'` |
| H2 | hook: sin `!isAdmin &&` | `test_use_set_admin_role_a_no_op_promotion_of_oneself_does_not_clear_the_session` | aserción: `expected 'anon' to be 'authed'` |
| H3 | hook: efectos en `onSettled` | `test_use_set_admin_role_a_rejected_self_demotion_does_not_clear_the_session` | aserción: `expected 'anon' to be 'authed'` |
| H4 | hook: efectos en `onError` | `..._self_demotion_clears_the_session_even_after_unmount`, `..._demoting_another_user_does_not_clear_the_session`, `..._a_rejected_self_demotion_...` | aserción (3 tests) |
| H5 | hook: no invalida `["users"]` | `test_use_set_admin_role_demoting_another_user_does_not_clear_the_session` | aserción: `invalidateQueries` no llamado con `{ queryKey: ['users'] }` |
| H6 | hook: compara contra el id equivocado (`claims.jti`) | `test_use_set_admin_role_self_demotion_clears_the_session_even_after_unmount` | aserción: `expected 'authed' to be 'anon'` |
| M1 | modal: sin `mountedRef` (las dos guardas) | `test_edit_user_modal_role_change_resolving_after_unmount_touches_nothing` | aserción: `onOpenChange` llamado 1 vez |
| M2 | modal: el propio actor sin la regla (`isSelf: false` al texto) | `test_edit_user_modal_self_demotion_confirmation_speaks_of_your_own_session` | aserción: `toHaveTextContent` |
| M3 | modal: salta la confirmación (el botón de rol llama directo) | `test_edit_user_modal_confirmation_lists_losses_and_cancel_does_not_call` (+9) | aserción: `onSetAdminRole` llamado sin confirmar |
| M4 | modal: testid `edit-user-modal-submit-btn` en el botón de rol | `test_edit_user_modal_has_no_submit_for_an_administrator_target` (+14) | aserción: `not.toBeInTheDocument` / `Found multiple elements` |
| M5 | modal: testid `edit-user-modal-submit-btn` en el botón de confirmar | `test_edit_user_modal_confirm_calls_on_set_admin_role_with_the_opposite_value` (+5) | aserción: `Unable to find ... role-confirm-btn` |
| M6 | modal: valor no invertido | `test_edit_user_modal_confirm_calls_on_set_admin_role_with_the_opposite_value`, `..._confirm_promotes_a_member_with_true` | aserción: `toHaveBeenCalledWith('user-1', false/true)` |
| M7 | modal: sección de rol anidada bajo la rama del catálogo | `test_edit_user_modal_role_section_shows_even_with_areas_notice` | aserción: `Unable to find ... "Convertir en administrador"` |
| P1 | page: 409 mapeado por `detail` | `test_users_page_maps_409_on_admin_role_to_the_last_admin_message` | aserción: `toHaveTextContent` |
| P2 | page: `isSelf` siempre `true` | `test_users_page_another_admin_row_is_not_self` | aserción: `not.toHaveTextContent` |
| P3 | page: `isSelf` siempre `false` | `test_users_page_marks_the_signed_in_admin_row_as_self_from_claims_sub` | aserción: `toHaveTextContent` |
| T1 | texto: Miembro con Nivel devuelve la sesión de Sin asignar | `test_admin_role_change_text_promote_member_with_level_names_every_loss_and_closes_the_session` (+1) | aserción: `toMatch(/se cierra su sesión: va a tener que.../)` |
| T2 | texto: Sin asignar devuelve la sesión de Miembro con Nivel | `test_admin_role_change_text_promote_unassigned_names_no_losses_and_a_conditional_session_close` | aserción: `toMatch(/si tiene una sesión abierta, se cierra/)` |
| T3 | texto: `pending` devuelve la sesión de `active` (sin la rama) | `test_admin_role_change_text_promote_pending_says_there_is_no_session_to_close` | aserción: `toMatch(/nunca inició sesión/)` |
| T4 | texto: `pending` devuelve la sesión de Sin asignar | `test_admin_role_change_text_promote_pending_says_there_is_no_session_to_close` | aserción: `toMatch(/nunca inició sesión/)` |
| T5 | texto: Sin asignar con las pérdidas de Miembro con Nivel | `..._promote_unassigned_names_no_losses_...`, `..._promote_pending_...` | aserción: `toMatch(/no pierde ninguna asignación/)` |
| T6 | texto: Miembro con Nivel sin pérdidas | `..._promote_member_with_level_...` (+2) | aserción: `toMatch(/pierde su Área, Sub-área y Nivel/)` |
| T7 | texto: degradar a otro sin la advertencia Área+Nivel | `test_admin_role_change_text_differs_for_promote_demote_and_self_demote` (+1) | aserción: `toMatch(/no va(s)? a poder .../)` |
| T8 | texto: autodegradar sin la advertencia Área+Nivel | `test_admin_role_change_text_differs_for_promote_demote_and_self_demote` | aserción: `toMatch(/no va(s)? a poder .../)` |
| T9 | texto: autodegradación confundida con degradación | `..._differs_for_promote_demote_and_self_demote`, `..._self_flag_only_matters_when_removing_the_role` | aserción: `expected 2 to be 3` |
| T10 | texto: degradar a un Admin `pending` afirma cerrar sesión | `test_admin_role_change_text_demote_pending_admin_says_there_is_no_session_to_close` | aserción: `toMatch(/nunca inició sesión/)` |

**26 mutantes, 26 muertos por aserción, 0 sobrevivientes, 0 errores de suite.** Ningún test nuevo.
Al terminar: `git status` limpio y `git hash-object` de los cuatro archivos mutados igual al blob de
HEAD (`useSetAdminRole.ts` `fa41067`, `EditUserModal.tsx` `b3ca044`, `users/page.tsx` `e4968f1`
(CRLF, reemplazos con `\r\n` literales), `adminRoleChange.ts` `d699aa7`).

Observación, no hallazgo: T8 lo mata una sola aserción (la regex `no va(s)? a poder` dentro del test
combinado); no hay un test propio de la autodegradación con su advertencia. Suficiente para matar el
mutante; se deja anotado.

## Mutación backend

Tarea 3.3, contra HEAD `9f4a514` (el código que se embarca). Harness de scratchpad (`rolbe-harness.py`):
por mutante, backup `cp` tomado inmediatamente antes, sha256 antes de mutar / mutado / revertido
(igual antes y después en los 30), conteo exacto de matches por reemplazo con el EOL real del archivo
(`users.py`, `bootstrap_admin.py` y `test_require_dependency.py` son CRLF; un MISS aborta el mutante:
0 abortados), revertido desde ese backup. Pytest desde `apps/backend` con `KB_REQUIRE_INTEGRATION=1`,
`--no-cov`, `PYTHONDONTWRITEBYTECODE=1`, salida a archivo y rc real (sin pipe), SOLO el test dirigido.
Una muerte cuenta si `rc == 1` y la falla es una aserción del test (no colección, no error de fixture).

Línea base sin mutar: los 22 nodos dirigidos (26 ítems con parámetros) → 26 passed, rc=0.

| Id | Mutante | Test que lo mata | Falla |
|---|---|---|---|
| G1 | PUT: gate inline `profile.is_admin` quitado | `test_put_admin_role_non_admin_gets_403_before_touching_the_database`, `test_put_admin_role_member_with_every_platform_permission_gets_403_and_row_unchanged` | aserción: `Expected 403, got 500` (sessionmaker que no debe abrirse) / `Expected 403, got 409` |
| G2 | PUT: gate movido adentro de `sm()` | `test_put_admin_role_non_admin_gets_403_before_touching_the_database` | aserción: `Expected 403, got 500` |
| G3 | PUT: gate reemplazado por `require_org("configurar_roles_y_permisos")` | `test_put_admin_role_route_depends_on_no_require_org` | aserción: `depends on ['require_org.<locals>._dep']` |
| P1 | POST: log de auditoría ausente | `test_post_users_admin_emits_the_audit_line_and_member_does_not` | aserción: `0 == 1` líneas |
| P2 | POST: log en `finally:` | `test_post_users_admin_rejected_with_409_or_422_emits_no_audit_line` | aserción: `a rejected alta MUST NOT leave an admin_role_changed line` |
| P3 | `_audit_logger.info` → `.debug` (helper compartido por POST y PUT) | `test_post_users_admin_emits_the_audit_line_and_member_does_not`, `test_admin_role_change_emits_one_audit_line_after_commit` | aserción: `0 == 1` (los dos) |
| P4 | POST: `require_org` reemplazado por `get_current_claims` | `test_post_users_admin_by_admin_without_the_creation_key_returns_403`, `test_post_users_admin_by_a_member_returns_403` | aserción: `Expected 403, got 201` (los dos pines de 1.10) |
| P5 | POST: log siempre (también el alta de Miembro) | `test_post_users_admin_emits_the_audit_line_and_member_does_not` | aserción: `2 == 1` |
| R1 | guarda: sin `FOR UPDATE` en el set de Admins | `test_put_admin_role_concurrent_cross_demotions_leave_exactly_one_active_admin` | aserción: `T2 never waited on a lock within 15.0s` (corrida de 73 s, sin cuelgue) |
| R2 | guarda: `pending` cuenta como activo | `test_put_admin_role_pending_admin_does_not_count_for_the_guard` | aserción: `Expected 409, got 200` |
| R3 | guarda: sin `is_admin` en el filtro | `test_put_admin_role_demoting_the_last_active_admin_returns_409_and_changes_nothing` | aserción: `Expected 409, got 200` |
| R4 | guarda: sin `!= current.id` (cuenta al objetivo) | ídem | aserción: `Expected 409, got 200` |
| R5 | guarda: 409 → 200 | ídem | aserción: `Expected 409, got 200` |
| R6 | guarda borrada (`if not others` → `if False`) | ídem | aserción: `Expected 409, got 200` |
| F1 | piso: `now()` de Postgres | `test_put_admin_role_floor_is_the_next_whole_second` | aserción: piso `2026-09-24 …` != `2027-01-15 08:00:01` |
| F2 | piso: sin `+ 1` | ídem | aserción: `08:00:00` != `08:00:01` |
| F3 | piso: no sube al promover (`tokens_valid_from = tokens_valid_from`) | `test_put_admin_role_revokes_older_tokens_on_promote_and_on_demote` | aserción: `promote MUST revoke` |
| F4 | piso: no sube al degradar | ídem | aserción: `demote MUST revoke` |
| U1 | `UPDATE`: no pone `subarea_id` en NULL | `test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape`, `test_put_admin_role_demote_clears_a_residual_subarea` | aserción: `subarea_id … is None` / `the residual Sub-area MUST be cleared on demotion too` |
| U2 | `UPDATE`: no pone `level_id` en NULL | `test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape` | aserción: `Expected 200, got 500` (lo rechaza `users_subject_shape`) |
| L1 | PUT: log ausente | `test_admin_role_change_emits_one_audit_line_after_commit` | aserción: `0 == 2` |
| L3 | PUT: log dentro de la transacción (antes del commit) | ídem | aserción: `each line MUST be emitted after the commit` (la sonda ve el tipo viejo) |
| L4 | PUT: log también en el no-op | `test_admin_role_change_rejected_or_noop_emits_no_audit_line`, `test_put_admin_role_noop_does_not_write_raise_the_floor_or_log` | aserción: lista de líneas `!= []` (los dos) |
| PA1 | PATCH: `_SELECT_USER_SQL` sin `FOR UPDATE` | `test_patch_users_concurrent_with_a_promotion_answers_422_not_500` | aserción: `Expected 422, got 500` |
| PA2 | PATCH: `user_id: str` | `test_patch_users_malformed_user_id_returns_422_without_touching_the_database` (3 params) | aserción: `Expected 422, got 500` x3 |
| PA3 | PUT: `user_id: str` | `test_put_admin_role_malformed_user_id_returns_422_without_touching_the_database` (3 params) | aserción: `Expected 422, got 500` x3 |
| B1 | `bootstrap_admin.py`: sin `level_id = NULL` | `test_bootstrap_cli_promotes_an_existing_member_with_a_level_clearing_the_subject` | aserción sobre el `returncode` del CLI (stderr: violación de `users_subject_shape`) |
| B2 | `bootstrap_admin.py`: sin `subarea_id = NULL` | ídem | aserción: `la Sub-area no la cubre el CHECK: la limpia el script` |
| A1 | allowlist: entrada del PUT borrada de `_NO_AUTHORIZATION_DECISION` | `test_put_admin_role_route_depends_on_no_require_org`, `test_every_route_carries_an_authorization_decision` | aserción: `MUST be declared …` / `These routes carry NO authorization decision … ['PUT /users/{user_id}/admin']` |
| T1 | test estructural: filtro `"require_org."` que no matchea nada | `test_put_admin_role_route_depends_on_no_require_org` | aserción de control: `The walker found no require_org dependency on PATCH …` |

**30 mutantes, 30 muertos por aserción (todos `rc == 1`), 0 sobrevivientes, 0 errores de colección.**
Ningún test nuevo, ningún cambio de producción. Al terminar: `git status` limpio salvo el jsonl de
métricas y `git hash-object` de los cuatro archivos mutados igual al blob de HEAD (`users.py`
`20b4487`, `bootstrap_admin.py` `9fe6880`, `test_require_dependency.py` `82e6dc4`,
`test_admin_role_route.py` `a86a898`).

Notas, no hallazgos:
- **Log a DEBUG es un solo mutante**: `_log_admin_role_change` es el único punto de emisión para POST y
  PUT, así que "DEBUG en el alta" y "DEBUG en el PUT" son el mismo cambio; lo matan un test de cada
  camino.
- **`>= 2` de 3.3 no tiene donde aplicarse**: la guarda no cuenta con un umbral, filtra al objetivo y
  pregunta si queda alguno (`if not others`). Sus equivalentes son R4 (contar al objetivo) y R6
  (guarda borrada).
- U2, PA1, PA2, PA3, G1/G2 y B1 mueren por la aserción de status/returncode ante un 500 o un crash:
  es el mecanismo que esos tests fijan (el CHECK o el `DataError` es exactamente lo que el cambio
  evita), no una falla de colección.

## Gates y suites completas (cluster 3: 3.1, 3.2, 3.6)

Evidence produced on HEAD `7988925` by the gates phase; recorded here by the verify pass.

- **3.1 Static gates**: backend `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`
  (3 contracts kept) green; frontend `npm run lint` (no warnings) and `npm run typecheck` (rc 0) green.
- **Focused re-run**: backend `test_users_admin_role.py`, `test_admin_role_route.py`,
  `test_require_dependency.py` with `KB_REQUIRE_INTEGRATION=1 --no-cov`: 73 passed, rc 0. Frontend
  `EditUserModal`, `useSetAdminRole`, `adminRoleChange`, `users-page` and one more: 5 files, 88 passed, 0 failed.
- **3.2 Full suite once**: backend 2013 + 304 + 231 + 298 + 16 (memory) = **2862 passed, 1 deliberate
  skip** (OpenSearch without auto-instrumentor), 0 failed. Frontend `test:coverage`: **177/177 files
  reported**, 1750 passed + 2 skip; statements 92.32%, branches 86.48%.
- **3.6 `task ci:validate`**: rc 0, "ninguna cita nueva sin resolver" (1331 typed citations, 45
  unresolved, all in baseline).
