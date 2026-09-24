# Apply progress: asignar-rol-administrador

**Cluster 1 (backend): done, 12/12 tasks (1.1–1.12).** Cluster 2 (frontend) and cluster 3 (gates,
full suite, mutation) are pending.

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
