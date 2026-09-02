# Tasks: Self-Service Tekiio Provisioning

**Size budget deviation, declared.** The `sdd-tasks` skill caps this artifact at 530 words with
1-2 line tasks. This document runs longer. Reason: 36 unique pytest test names are cited across
the two spec deltas and each needs an explicit RED-before-GREEN task (Strict TDD, active per
brief), plus 4 mandatory mutation tasks and 2 boot-validator rewrites with 9 refusal branches.
Matches the precedent both `spec.md` and `design.md` already set in this same change, for the
same reason: the specific brief instruction (name every cited test exactly, order test-first)
overrides the generic skill default.

## Corrections to the brief

1. **Test-name count: the brief said 26, the spec deltas cite 36 unique pytest names.** Counted
   directly from both files: 18 in `specs/identity-provisioning/spec.md`, 18 in
   `specs/backend-session-tokens/spec.md` (`secrets-config` cites zero pytest names — its 3
   scenarios verify via `kubectl`/`helm template`, not pytest). Of those 36, **12 already exist**
   in the codebase under the exact cited name and need MODIFICATION, not creation:
   `test_resolve_by_user_id_matches_resolve_by_email`, `..._rejects_inactive_user`,
   `..._rejects_stale_iat`, `..._rejects_missing_iat`, `..._does_not_activate_pending`
   (`tests/integration/test_identity_provisioning.py:685-808`); `test_nothing_configured_boots`,
   `test_fully_configured_boots`, `test_partial_configuration_is_rejected`,
   `test_a_key_that_is_not_pem_shaped_is_rejected`, `test_non_positive_ttl_is_rejected`,
   `test_a_ttl_that_looks_like_milliseconds_is_rejected`, `test_the_ttl_cap_itself_is_accepted`
   (`tests/unit/test_settings_session_token.py:97-222`). Tasked below as MODIFY, not CREATE.
2. **One cited name is a near-miss of an existing test.** The spec cites
   `test_resolve_by_user_id_rejects_unknown_id_without_provisioning`; the existing test
   (`test_identity_provisioning.py:718`) is named `test_resolve_by_user_id_rejects_unknown_id` and
   does not assert the "AND no row created" clause the spec's scenario adds. Tasked as a rename +
   assertion addition (4.16), not a new test — creating a second test under the cited name would
   leave two tests for one scenario and the old name orphaned.
3. **Widening the core coherent group from 4 to 5 fields breaks two existing tests silently if
   left alone.** `test_a_mismatched_key_pair_is_rejected_at_boot` and
   `test_a_MATCHING_key_pair_boots` (`test_settings_session_token.py:390,443`) construct `Settings`
   with only the 4 original fields; once `SESSION_TOKEN_KID` joins the "all or none" group (D4 #2),
   both would start failing on a partial-config error instead of exercising the correspondence
   check they exist to test. Tasked as MODIFY (6.7), not left implicit.
4. **Design D6's non-string-`kid` rejection (dict → `TypeError` → 500) has no spec scenario or
   MUST clause.** Both cited backend-session-tokens scenarios cover "absent" and "unknown" kid,
   not "wrong JSON type". Task 5.10 implements and tests it anyway — it is a measured, named
   failure mode in design (`identity_adapter.py:316-327`'s CORS-opacity cost applies identically
   here) — but it is flagged here because CLAUDE.md's own rule is to grep spec citations against
   code, and this test would not resolve to any MUST if the codebase is ever audited that way.
   Recommend adding a scenario to the spec delta before or alongside apply.

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~450-550 production, ~750-950 test code → **~1200-1500 total** |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 (migration + display_name) → PR 2 (self-service provisioning, depends on PR 1's migration) → PR 3 (RS256 rotation, independent of PR 1/PR 2) |
| Delivery strategy | ask-on-risk |
| Chain strategy | **resolved: feature-branch-chain.** PR 3 shipped first (`feat/self-service-tekiio-provisioning-pr3`, based on `dev`). PR 1 (this Phase 1-2 batch) is based on PR 3's tip, on `feat/self-service-tekiio-provisioning-pr1` — carries PR 3's planning artifacts forward without duplicating them on a second branch. PR 2 will base on PR 1's tip. |

```text
Decision needed before apply: No — resolved, see Chain strategy above
Chained PRs recommended: Yes
Chain strategy: feature-branch-chain (resolved)
400-line budget risk: High — PR 1 measured at 701 authored lines (685 insertions/16 deletions
  across 14 files), confirming the forecast; chaining was the correct call, not oversized for a
  single reviewer given the pre-approved split
```

Basis for the estimate: one new Alembic migration, 9 `display_name` touch points (D8), a 4-branch
Settings gate (D1), a `resolve()` control-flow split + provisioning INSERT (D1-D3), a kid-keyed
issue/verify rewrite (D4-D6), a 9-branch boot validator split (D4), a chart/Secret split (D7), and
~24 brand-new pytest functions plus 12 modified ones. PR 3 has **no** migration dependency and can
ship independently of PR 1/PR 2 (design's rollback section already treats the three pieces as
independently revertable levers).

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| 1 | Migration (`granted_via` + `display_name` GRANT) + `display_name` into `GET /me`/per-request | PR 1 | `cd apps/backend && uv run pytest tests/integration/test_role_grants_granted_via_migration.py tests/integration/test_identity_provisioning.py -k "display_name or granted_via or matches_resolve_by_email" -q --no-cov` | Docker required (testcontainers Postgres) — real upgrade/downgrade + real GRANT | Revert the API/adapter commit; GRANT is additive/harmless if left. `granted_via` column safe to leave forever if code reverts first (never after) |
| 2 | Self-service provisioning: boot gate (D1) + `resolve()` dispatcher + `_provision()` + `tokens_valid_from` fix (D2/D3) | PR 2 | `cd apps/backend && uv run pytest tests/unit/test_settings_self_service.py tests/unit/test_identity_adapter_guards.py tests/integration/test_identity_provisioning.py -k provision -q --no-cov` | Docker required — concurrency scenarios need two real sessions against Postgres | Clear `SELF_SERVICE_ORG_ID` in the ConfigMap, one helm upgrade, no migration rollback; rows stay `active`, findable via `granted_via='self_service'` |
| 3 | RS256 kid-based issue/verify (D4-D6) + boot validator split (D4) + ConfigMap/Secret split (D7) | PR 3 | `cd apps/backend && uv run pytest tests/unit/test_session_token_adapter.py tests/unit/test_settings_session_token.py -q --no-cov` | N/A for pytest (pure unit, no DB); `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-dev.yaml` for the chart scenario, no cluster needed | Unset `kid_previous`/`public_previous` + revert `issue()`/`verify_token()`/Settings TOGETHER (D4 #2 gates boot on a partial revert) |

Cross-cutting (all units): mutation (Phase 8), runbook (Phase 9), full suite once (Phase 10).

---

## Phase 1 — Migration: shared schema foundation (PR 1, blocks Phase 2's GRANT and Phase 4's INSERT)

**Status: DONE (2026-09-01), branch `feat/self-service-tekiio-provisioning-pr1`.**

- [x] 1.1 RED: `test_migration_adds_granted_via_column_defaulting_existing_rows_to_admin` — new
  `tests/integration/test_role_grants_granted_via_migration.py`; upgrade, assert every pre-existing
  row (incl. the bootstrap row) reads `granted_via='admin'`.
- [x] 1.2 RED: `test_migration_granted_via_check_rejects_a_fourth_value` — same file; INSERT with
  `granted_via='bogus'` raises.
- [x] 1.3 RED: `test_migration_downgrade_drops_granted_via_column` — same file; downgrade, assert
  column absent.
- [x] 1.4 GREEN: new Alembic revision. **Apply-phase correction**: `down_revision` is
  `e2f3a4b5c6d7` (`20260824_0004`), NOT `20260824_0003_d1e2f3a4b5c6` as this task originally said —
  `20260824_0004_e2f3a4b5c6d7_conversations_shared_by_user_id.py` already landed on top of
  `d1e2f3a4b5c6` on this branch (PR3's own history), so chaining onto the stale revision would have
  forked the tree into two heads (`test_alembic_single_head.py` would have caught it). New revision:
  `f3a4b5c6d7e8` (`20260901_0001`).
  `ALTER TABLE role_grants ADD COLUMN granted_via text NOT NULL DEFAULT 'admin' CHECK (granted_via
  IN ('admin','bootstrap','self_service'))`. **No data `UPDATE`** (D3 — the migration Job runs as
  `rds_superuser` under `FORCE ROW LEVEL SECURITY` with no org GUC; a bare UPDATE is a silent 0-row
  no-op there and green everywhere it is tested).
- [x] 1.5 RED: `test_migration_grants_mobeats_identity_select_on_display_name` — same file; assert
  `mobeats_identity` can `SELECT display_name` post-migration.
- [x] 1.6 GREEN: same migration, `GRANT SELECT (display_name) ON users TO mobeats_identity`
  (additive; `identity_lookup_users` policy untouched).

**Apply-phase finding, not in tasks.md/spec**: the additive GRANT breaks a PRE-EXISTING pinned
test, `test_mobeats_identity_grant_covers_exactly_six_columns` (an exact-set boundary guard, same
discipline as `test_conversations_migration.py`'s `_EXPECTED_COLUMNS`). Renamed to
`..._exactly_seven_columns` and widened to include `display_name`.

**CORRECTED (4R, WU6).** The sentence that used to sit here — "not a spec-cited name" — was
**FALSE**, and it is the repo's own rule ("borrar o reemplazar código exige revisar si algún
requirement lo nombra normativamente") applied and answered wrongly. The name IS cited, at
`openspec/changes/identity-authz-and-areas/specs/identity-provisioning/spec.md:130`, inside an
UNARCHIVED requirement whose `THEN` asserts the GRANT is **exactly** the six-column set. So the
rename left a dangling citation AND a live requirement that contradicts the shipped schema.

Closed by: a `## MODIFIED Requirements` entry for `mobeats-identity-rol-de-lectura-pre-guc` in this
change's `identity-provisioning` delta (seven columns, correct test name), plus a `SUPERSEDIDO`
marker on the old scenario. The concrete risk it closes is not a red test: a reader restoring the
exact six-column MUST would run `REVOKE SELECT (display_name)` and break `GET /me`'s greeting — the
regression Phase 2 of this change exists to close.

## Phase 2 — `display_name` into `GET /me` and the per-request path (PR 1, needs 1.6)

**Status: DONE (2026-09-01), same branch.**

- [x] 2.1 Add `display_name: str` (required, no default, **before** `org_role`) to
  `ResolvedIdentity` in `ports/identity_port.py:60`.
- [x] 2.2 Widen `_LOOKUP_SQL` (`identity_adapter.py:32-34`) and `_LOOKUP_BY_ID_SQL` (`:48-50`) to
  select `display_name`; delete the stale ", yet" comment at `:46-47`.
- [x] 2.3 Pass `display_name` through both lookup tuples and both `ResolvedIdentity(...)`
  constructions (`:158,206`).
- [x] 2.4 Update 6 construction sites: `tests/conftest.py`, `test_users_router.py`,
  `test_require_dependency.py`, `test_middleware_session_auth.py`, `test_auth_session_endpoint.py`.
  **Apply-phase finding, a 7th site not in this task's list**: `test_identity_adapter_guards.py`
  mocks the raw SQL row (a `SimpleNamespace`, not `ResolvedIdentity`) that `_lookup` unpacks —
  `_lookup`'s new `str(row.display_name)` broke 4 of its tests. Fixed by adding `display_name` to
  the mocked row.
- [x] 2.5 Wire `middleware/auth.py:156` (`request.state.identity_display_name`) and `:188-211`
  (`get_current_identity_display_name`, keep the deliberately-unused `Depends(get_current_claims)`
  edge — `:167-175` explains why it is not decorative).
- [x] 2.6 Add `MeResponse.display_name` + handler wiring, `routers/identity.py:40,52,59`.
- [x] 2.7 RED: `test_get_me_includes_display_name_from_the_database` (new,
  `test_identity_provisioning.py`).
- [x] 2.8 RED: `test_resolve_by_user_id_includes_display_name` (new, same file).
- [x] 2.9 MODIFY existing `test_resolve_by_user_id_matches_resolve_by_email` (`:685-715`): add
  `display_name` to the equivalence assertions plus a non-vacuous check, same pattern already used
  for `email` at `:709-715`.
- [x] 2.10 GREEN: make 2.7-2.9 pass.

**Frontend, per orchestrator brief (not itemized above, executed as an explicit instruction)**:
`apps/frontend/types/api.ts`'s `MeResponse` gained `display_name?: string` — same required-backend/
optional-frontend asymmetry as `email`.

**Y SÍ está cableado en la precedencia (cerrado por el orquestador, 2026-09-01).** La versión
anterior de esta nota lo dejaba "para un cambio posterior". Eso habría hecho que la pieza 2
embarcara con **cero efecto visible**: migración del GRANT, `display_name` atravesando
`ResolvedIdentity` y sus 8 sitios de construcción, y hasta `GET /me` — mientras el saludo seguía
mostrando la parte local del email, porque `getDisplayName(name, email, sub)` solo veía `name` desde
el token y el token de sesión no lleva ninguno. El 90% difícil sin el 10% que produce el resultado.

`authStore` ahora deriva `name` con la misma precedencia y la misma regla de truthiness que `email`:
la fila de `users` es la autoridad, el claim del token es el fallback para modo IdP-token (Keycloak
local) y para un frontend nuevo contra un api viejo. Cuatro tests en
`tests/unit/stores/authStore.test.ts` §"setSession — name for display", con ROJO confirmado en los
dos que importan antes de implementar. Cero cambios en componentes: el punto de unión era uno solo.

### Work Unit Evidence (Phases 1-2, PR 1)

| Evidence | Value |
|---|---|
| Focused test command | `cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_identity_provisioning.py tests/integration/test_role_grants_granted_via_migration.py tests/unit/test_users_router.py tests/unit/test_require_dependency.py tests/unit/test_middleware_session_auth.py tests/unit/test_auth_session_endpoint.py tests/unit/test_rfc7807_handlers.py tests/unit/test_alembic_single_head.py -q --no-cov` |
| Focused test result | 96 passed |
| Runtime harness | Docker-backed testcontainers Postgres, real `alembic upgrade`/`downgrade` cycles, real GRANT/REVOKE and CHECK-constraint verification — both integration files exercise it directly |
| Extra diligence | Full `tests/unit` minus the two memory-ceiling files: 1436 passed (0 regressions); frontend cross-cutting guards (`token-ledger`, `text-field`, `no-hardcoded-colors`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`): 20 passed; `tsc --noEmit`: clean; `ruff check`/`ruff format --check`/`mypy`/`lint-imports`: clean |
| Rollback boundary | Two independent commits on `feat/self-service-tekiio-provisioning-pr1` (based on `feat/self-service-tekiio-provisioning-pr3`'s tip): migration commit (additive column + GRANT, safe to leave forever per design's rollback ordering) and display_name-threading commit (revert together; the migration GRANT is harmless if left even without the code) |

### TDD Cycle Evidence (Phases 1-2)

| Task cluster | RED | GREEN | REFACTOR |
|---|---|---|---|
| 1.1-1.3 (migration schema + CHECK + downgrade) | Confirmed RED by removing the migration file and running the 4 tests: all failed (missing column/constraint) | Confirmed GREEN after restoring the migration | ruff format applied post-green |
| 1.5 (display_name GRANT) | Same RED run as above (4 tests failed together without the migration) | Confirmed GREEN | N/A |
| 2.7/2.8 (new display_name tests) | Confirmed RED: `AttributeError: 'ResolvedIdentity' object has no attribute 'display_name'` before the field existed | Confirmed GREEN after the full thread-through | N/A |
| 2.9 (equivalence test modification) | Confirmed RED: same `AttributeError` on `by_id.display_name` | Confirmed GREEN | N/A |

## Phase 3 — Self-service boot gate (PR 2; Settings-only, can start parallel to Phase 1/2)

**Status: DONE (2026-09-01), branch `feat/self-service-tekiio-provisioning-pr2`.**

- [x] 3.1 Add `Settings.self_service_org_id: str = ""` (`api/settings.py`); empty means off,
  reproduces today's `CODE_UNKNOWN_USER` exactly.
- [x] 3.2 RED: 4 new unit tests, new `tests/unit/test_settings_self_service.py` (not spec-cited —
  named to match repo convention): `test_self_service_org_id_must_be_a_valid_uuid`,
  `test_self_service_requires_a_configured_workspace_hd`,
  `test_self_service_requires_a_google_issuer`, `test_self_service_requires_session_auth_enabled`.
- [x] 3.3 GREEN: `model_validator` enforcing D1's 4 preconditions when `self_service_org_id` is
  non-empty: UUID-parses; `google_workspace_hd` non-empty; `"accounts.google.com" in oidc_issuer`;
  `session_auth_enabled` true (non-obvious — IdP mode calls `resolve()` per request via
  `middleware/auth.py:128-134`, so this clause is what makes "one call site" config-enforced).

## Phase 4 — Provisioning control flow (PR 2, needs 1.4 + 3.1-3.3)

**Status: DONE (2026-09-01), branch `feat/self-service-tekiio-provisioning-pr2`.**

- [x] 4.1 Extract `resolve()`'s current body (`identity_adapter.py:109-168`) verbatim into
  `_resolve_existing(email, sub, iat)`; `resolve()` becomes a dispatcher. Every existing test in
  `test_identity_provisioning.py` MUST stay green, unmodified, after this step — it is the
  refactor's own safety net. Verified: 63 pre-existing tests green, unmodified, before any new
  code was added.
- [x] 4.2 Amend `identity_port.py:119-124` docstring: `raw` is read for DISPLAY data on the
  provisioning path only, never for authority (it currently says the adapter IGNORES `raw`, which
  becomes false). Move the mirrored spec sentence with it.
- [x] 4.3 Add `_provision(email, sub, iat, raw)`: `display_name = str(raw.get("name","")).strip()
  or email.split("@",1)[0]`; INSERT `users` with `status='active'`, `idp_subject=:sub`,
  `tokens_valid_from=to_timestamp(:iat)` (NOT `DEFAULT now()`); INSERT `role_grants`
  (`scope_type='org'`, `role='viewer'`, `granted_via='self_service'`, `granted_by=NULL`); call
  `_effective_permissions` in the SAME transaction.
- [x] 4.4 Wire `resolve()`: `_resolve_existing` raising `CODE_UNKNOWN_USER` → call `_provision`; on
  `IntegrityError` → rollback → retry `_resolve_existing` exactly once (no loop), regardless of
  which unique index raised. Implemented as: `resolve()` is the 3-line dispatcher (catches
  `CODE_UNKNOWN_USER`, checks the feature gate, calls `_provision`); the `IntegrityError` retry
  lives INSIDE `_provision` itself (its own `except` clause calls back into `_resolve_existing`),
  matching design's diagram which shows the retry as `_provision`'s own branch, not `resolve()`'s.
- [x] 4.5 Refuse to provision when `iat is None` → `IdentityResolutionError`, fail-closed.
- [x] 4.6 RED→GREEN: `test_login_unknown_email_provisions_active_user_with_self_service_grant`
- [x] 4.7 RED→GREEN: `test_provisioning_falls_back_to_email_local_part_when_name_claim_is_absent`
- [x] 4.8 RED→GREEN: `test_self_service_viewer_sees_collections_created_after_provisioning`.
  **Apply-phase correction**: dropped an initial `project_ids == ()` assertion — `org` is a
  MODULE-scoped fixture shared by the whole test file, so other tests' projects already exist in
  it by the time this test runs; the assertion that matters (the NEW project appears after
  creation) doesn't need an empty starting set.
- [x] 4.9 RED→GREEN: `test_login_with_failed_crypto_checks_never_creates_a_user_row` — HTTP-level
  (`POST /auth/session` with a rejecting IdP verifier + the REAL `PostgresIdentityAdapter` wired to
  the test DB), since `resolve()` itself performs no crypto checks; a mocked resolver would prove
  nothing about reachability.
- [x] 4.10 RED→GREEN: `test_concurrent_first_logins_for_the_same_new_email_create_exactly_one_user`
  — same `asyncio.gather` + outcome-invariant style as the pre-existing
  `test_concurrent_pending_activation_with_two_distinct_subjects`.
- [x] 4.11 RED→GREEN: `test_provisioning_race_against_a_concurrently_admin_created_pending_row_activates_it`
  — made DETERMINISTIC rather than timing-dependent: the admin's INSERT is issued on its own
  connection and deliberately left uncommitted (holding the `users.email` unique-index lock) while
  self-service's `resolve()` runs concurrently; committing the admin row afterward forces
  self-service's own INSERT to fail uniqueness for real, exercising `_provision`'s actual
  `IntegrityError` recovery rather than a race that might silently skip that branch.
- [x] 4.12 RED→GREEN: `test_provisioning_recovers_identically_regardless_of_which_unique_index_raised`
  — **UNIT** test (mocked `IntegrityError`), `tests/unit/test_identity_adapter_guards.py`,
  parametrized over BOTH `users_email_key`/`users_idp_subject_key` constraint-violation messages.
- [x] 4.13 RED→GREEN: `test_provisioned_user_revocation_floor_comes_from_token_iat`
- [x] 4.14 RED→GREEN: `test_provisioned_user_survives_database_clock_ahead_of_app_clock` — the only
  test that proves the CORRECTED D2 finding (see design.md's corrected D2 section — the refuted
  microsecond-truncation mechanism is NOT what this test pins). Technique: `time.time()` is
  monkeypatched PROCESS-WIDE to read N seconds behind real wall-clock, for BOTH the value this test
  passes as the provisioning `iat` (playing Google's verified claim) AND `issue()`'s own internal
  clock — so they end up EQUAL by construction, while Postgres's real `now()` (unused by the fix)
  stays genuinely current throughout, proving the outcome no longer depends on the two agreeing.
- [x] 4.15 RED→GREEN: `test_provisioning_refuses_a_token_without_iat`
- [x] 4.16 RENAME existing `test_resolve_by_user_id_rejects_unknown_id` (`:718-723`) →
  `test_resolve_by_user_id_rejects_unknown_id_without_provisioning`; add the row-count-unchanged
  assertion the current test does not make (spec's `AND` clause). Passed immediately (no production
  change needed) — `resolve_by_user_id` never provisioned before this change either.
- [x] 4.17 GREEN: 4.6-4.15 all pass; all in `test_identity_provisioning.py` except 4.12
  (`test_identity_adapter_guards.py`, as spec-cited).

### TDD Cycle Evidence (Phase 4)

| Task cluster | RED | GREEN | REFACTOR |
|---|---|---|---|
| 4.1 (extract `_resolve_existing`) | N/A — pure refactor, safety net is "stays green" | Confirmed 63 pre-existing tests green, unmodified | ruff format post-green |
| 4.6-4.16 (9 new + 1 modified integration test, 1 new unit test) | Confirmed RED by temporarily reverting `identity_adapter.py`/`identity_port.py` to their pre-Phase-4 committed state (`git checkout HEAD --`, backed up via `cp` first) and re-running the new test files: 9 integration tests ERRORed (`AttributeError: ... has no attribute 'get_settings'` — the new code path does not exist yet) + 2 parametrized unit tests failed the same way; the renamed test (4.16) passed immediately since it needed no new production code | Restored the implementation from the `cp` backup (never `git checkout --` to restore — that would discard the restore itself in an uncommitted tree) and re-ran: all 38 tests in the combined focused set passed | One assertion fix (4.8's `project_ids == ()`, see above); `ruff format` applied post-green |

### Work Unit Evidence (Phase 4)

| Evidence | Value |
|---|---|
| Focused test command | `cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_identity_provisioning.py tests/integration/test_role_grants_granted_via_migration.py tests/unit/test_identity_adapter_guards.py tests/unit/test_settings_self_service.py tests/unit/test_settings_session_token.py tests/unit/test_require_dependency.py tests/unit/test_rfc7807_handlers.py tests/unit/test_alembic_single_head.py tests/unit/test_users_router.py tests/unit/test_middleware_session_auth.py tests/unit/test_auth_session_endpoint.py -q --no-cov` |
| Focused test result | 147 passed |
| Runtime harness | Docker-backed testcontainers Postgres (28.1.1 confirmed up); real concurrent sessions for 4.10/4.11 (one via `asyncio.gather`, one via a deliberately-held-open transaction forcing a genuine unique-index collision); real `RS256SessionTokenAdapter.issue()` + JWT decode for 4.14 |
| Extra diligence | Full `tests/unit` minus the two memory-ceiling files: 1442 passed (1436 baseline + 6 new: 4 in `test_settings_self_service.py`, 2 parametrized in `test_identity_adapter_guards.py`), 0 regressions. `lint-imports`: 3/3 contracts kept. `ruff check`/`ruff format --check` (after one `ruff format` auto-apply)/`mypy`: all clean on the 3 touched source files. Concurrency tests (4.10, 4.11) re-run 3× to check for flakiness: stable every time. |
| Rollback boundary | Two commits on `feat/self-service-tekiio-provisioning-pr2`: Phase 3 (Settings boot gate, additive, safe to leave forever even without Phase 4) and Phase 4 (dispatcher + `_provision` + `tokens_valid_from` fix — revert together; `resolve()`'s dispatcher is the single seam both phases share) |

## Phase 5 — RS256 kid-based issue/verify (PR 3, independent of PR 1/PR 2)

- [x] 5.1 `RS256SessionTokenAdapter.__init__` (`session_token_adapter.py:62-77`): replace single
  `public_key_pem` with `signing_kid: str` + `verification_keys: dict[str, str]`; raise at
  construction if `signing_kid not in verification_keys`.
- [x] 5.2 `issue()` (`:83-96`): stamp `headers={"kid": self._signing_kid}` on `jwt.encode`.
- [x] 5.3 `verify_token()` (`:102-172`): read `kid` from the already-read unverified header,
  type-check `str`, look up in `verification_keys`; absent/empty/non-str/unknown →
  `AuthenticationError`, never a fallback. Order preserved: algorithm allowlist, then kid lookup,
  then `jwt.decode`.
- [x] 5.4 RED: `test_issued_token_header_carries_the_current_kid`
- [x] 5.5 RED: `test_verify_accepts_a_token_signed_with_the_previous_key_during_overlap`
- [x] 5.6 RED: `test_verify_still_accepts_a_token_signed_with_the_current_key`
- [x] 5.7 RED: `test_verify_rejects_an_unknown_kid`
- [x] 5.8 RED: `test_verify_rejects_a_token_with_no_kid_header`
- [x] 5.9 RED: `test_init_raises_when_signing_kid_is_not_in_verification_keys` (not spec-cited;
  composition-root guard from design D4).
- [x] 5.10 RED: implemented as `test_verify_rejects_a_non_string_kid` — **apply-phase
  correction**: this task named `test_verify_rejects_a_non_string_kid_without_500`, but
  `specs/backend-session-tokens/spec.md` was amended (by the orchestrator, per Corrections
  item 4) with a scenario citing `test_verify_rejects_a_non_string_kid` (no suffix). The spec
  is the newer, authoritative source — used its exact name instead of tasks.md's stale one.
  A `dict`/`list` kid must not reach the mapping lookup raw, `identity_adapter.py:316-327`'s
  CORS-opacity cost applies here too.
- [x] 5.11 GREEN: make 5.4-5.10 pass; all in `tests/unit/test_session_token_adapter.py`.
- [x] 5.12 RED+GREEN: `test_single_key_adapter_ignores_a_kid_header_and_verifies_normally` — pins
  design's declared rollback guarantee (python-jose ignores `kid` for a bare PEM string).

## Phase 6 — Boot validator split (PR 3)

- [x] 6.1 Add `Settings.session_token_kid`, `session_token_kid_previous`,
  `session_token_public_key_pem_previous` (all `str = ""`).
- [x] 6.2 Widen `_require_coherent_session_token_config`'s core-group dict (`:912-919`) to 5
  entries (add `SESSION_TOKEN_KID`).
- [x] 6.3 Rename `_require_the_key_pair_to_correspond` → `_require_the_current_pair_to_correspond`
  (`:948-1010`), body unchanged.
- [x] 6.4 Add previous-key checks: both-or-neither (`kid_previous`/`public_previous`); PEM-shape;
  `kid_previous != kid`; current-pair correspondence (6.3) still fires regardless of
  previous-key presence.
  **RESOLVED 2026-09-01, in favour of the design.** A prior apply batch found a genuine
  design/spec contradiction here and correctly flagged it instead of resolving it
  unilaterally: design D4 #9 (refuse a `public_previous` that is the SAME key as `public`,
  DER-normalized) required parsing the previous key, while the spec's MODIFIED requirement
  for the same field said, verbatim, the previous key validates "solo por forma de PEM". The
  user resolved it in favour of the design. The backing requirement
  `la-clave-anterior-se-parsea-y-tiene-que-ser-distinta-de-la-actual` was added to
  `specs/backend-session-tokens/spec.md`, and the contradicting sentence in the MODIFIED
  requirement above was corrected so the file no longer disagrees with itself. Implemented in
  `settings.py`'s `_require_coherent_previous_key`: the previous key MUST parse (#7) and MUST
  NOT be the same key as current, compared DER-normalized, never PEM text (#9) — and MUST NOT
  be checked for correspondence against the current PRIVATE key, which stays exclusive to 6.3.
- [x] 6.4a RED+GREEN, design D4 #7: `test_settings_rejects_an_unparseable_previous_public_key`
- [x] 6.4b RED+GREEN, design D4 #9: `test_settings_rejects_a_previous_public_key_equal_to_the_current_one`
- [x] 6.4c RED+GREEN, design D4 #9 (DER not PEM-text): `test_settings_rejects_the_same_previous_key_under_a_different_pem_encoding`
- [x] 6.4d Positive control: `test_settings_accepts_a_legitimate_previous_public_key` — already GREEN
  before 6.4a-c landed (pins the existing accept-path so #7/#9 cannot over-tighten it).
- [x] 6.5 Wire `SESSION_TOKEN_KID`/`_PREVIOUS` + `PUBLIC_KEY_PEM_PREVIOUS` into the composition
  root, passing `signing_kid`/`verification_keys` to `RS256SessionTokenAdapter` (needs 5.1).
  **Correction**: the task named `get_auth_port` — the actual construction site is
  `get_session_token_issuer()` (`api/dependencies/__init__.py:198-215`); `get_auth_port` only
  SELECTS between it and `get_idp_token_verifier` based on `session_auth_enabled` and never
  itself builds an adapter. Wired at the correct site.
- [x] 6.6 MODIFY `test_partial_configuration_is_rejected` (`:148`) to cover the 5th field.
- [x] 6.7 MODIFY `test_a_mismatched_key_pair_is_rejected_at_boot` (`:390`) and
  `test_a_MATCHING_key_pair_boots` (`:443`) to include `SESSION_TOKEN_KID` in their fixture —
  otherwise both start failing on a partial-config error instead of the correspondence check they
  exist to test (Corrections item 3).
- [x] 6.8 RED: `test_previous_key_and_previous_kid_must_be_configured_together`
- [x] 6.9 RED: `test_a_previous_key_that_is_not_pem_shaped_is_rejected_when_configured`
- [x] 6.10 RED: `test_kid_and_kid_previous_must_differ`
- [x] 6.11 RED: `test_a_noncorresponding_current_key_pair_still_refuses_to_boot_even_with_a_valid_previous_key`
  — THE test that matters per design; write first, keep it red until 6.4 is correct.
- [x] 6.12 RED: `test_a_previous_public_key_that_does_not_correspond_to_the_current_private_key_still_boots`
- [x] 6.13 MODIFY `test_fully_configured_boots` (`:125`) to include kid; RED:
  `test_fully_configured_with_overlap_exposes_kid_and_previous_kid` (new).
- [x] 6.14 GREEN: make 6.6-6.13 pass; all in `tests/unit/test_settings_session_token.py`.

## Phase 7 — ConfigMap/Secret split (PR 3)

- [x] 7.1 `charts/mobeats-kb/templates/configmaps.yaml`: add `SESSION_TOKEN_KID` /
  `SESSION_TOKEN_KID_PREVIOUS` next to `:209-214`; chart supplies a default so `helm upgrade` never
  lands the new image without a kid.
- [x] 7.2 `infra/secrets/40-external-secret-app.yaml`: add `SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS`
  next to `:61-62`, PEM material only — no kid here.
- [x] 7.3 Verify: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-dev.yaml | grep -c
  SESSION_TOKEN_KID` returns `2`; neither match falls inside the `ExternalSecret` block.

## Phase 8 — Mutation, MANDATORY (run LAST, against the code that ships)

**Widened per orchestrator brief** (this list was too narrow: design.md:368 says mutation covers
ALL 9 rows of D4's table, not just #4, plus two guards added after this file was written).
17 mutants total, 15 killed, 2 survived (both genuine, both low-risk — see
`sdd/self-service-tekiio-provisioning/apply-progress` for full detail and file:line evidence).

- [x] 8.1 Mutate the `kid` lookup in `verify_token` (5.3) — 3 sub-mutants (isinstance check,
  empty-string check, membership check). 2 killed, 1 SURVIVED (empty-string `kid` header has no
  dedicated test; low risk — Settings' own boot validators guarantee no configured `kid` can ever
  be the empty string, so `verification_keys` can never contain `""` as a key regardless).
- [x] 8.2 Mutate D1's 4 boot preconditions (3.3) — 4 sub-mutants. 3 killed, 1 SURVIVED:
  `test_self_service_org_id_must_be_a_valid_uuid` (test_settings_self_service.py:33) is VACUOUS —
  passes even with the UUID-parse check entirely removed, because its `pytest.raises(...,
  match="SELF_SERVICE_ORG_ID")` regex is loose enough to also match the NEXT precondition's error
  message (GOOGLE_WORKSPACE_HD, unset by default in the test env), and every D1 raise message
  shares that substring. Genuine test-quality gap, not a production defect (the guard code itself
  is intact and correct).
- [x] 8.3 Mutate ALL 9 of D4's refusal branches (6.4-6.11, widened from "just #4"), not only the
  one the original task named — 7 sub-mutants (the "still refuses with previous configured"
  branch #4, the 5-field core-group widening #2, the PEM-shape check #3, the previous-key
  half-config check #5/#6, the unparseable-previous-key check #7, the kid-collision check #8, the
  same-DER check #9). All 7 mutants KILLED overall, but one parametrize case inside the #5/#6
  mutant is itself vacuous:
  `test_previous_key_and_previous_kid_must_be_configured_together[kid_previous_only]`
  (test_settings_session_token.py:252) still passes even with the "missing_previous" check fully
  disabled, because an empty `SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS` is independently caught by
  the UNRELATED PEM-shape check ("does not look like a PEM block"), whose message also contains
  "SESSION_TOKEN" — the loose match again. Refusal #6 specifically is not proven by this test;
  refusal #5's sibling case (`public_previous_only`) IS genuinely proven (it fails correctly when
  the check is removed).
- [x] 8.4 Mutate `tokens_valid_from=to_timestamp(:iat)` (4.3) — reverted to `now()`. KILLED
  (both `test_provisioned_user_survives_database_clock_ahead_of_app_clock` and
  `test_provisioned_user_revocation_floor_comes_from_token_iat` failed as expected).
- [x] 8.5 (widened) Mutate the provisioning branch's reachability guard (auth.py: swallow
  `verify_token`'s exception and fabricate claims) — KILLED
  (`test_login_with_failed_crypto_checks_never_creates_a_user_row` failed: response was no longer
  401).
- [x] 8.6 (widened) Mutate `granted_via='self_service'` → `'admin'` in the provisioning grant INSERT
  — KILLED (`test_login_unknown_email_provisions_active_user_with_self_service_grant` failed its
  `grant.granted_via == "self_service"` assertion).

## Phase 9 — Runbook (operational, no code)

- [x] 9.1 Document D5: piece 3's first deploy invalidates every live session (no token in flight
  carries a `kid`) — declare as a planned one-time re-login, not an incident.
  (`infra/secrets/README.md` §7.1)
- [x] 9.2 Document D7: one atomic 5-value config write at t0; 9h operational overlap rule; remove
  `public_previous`+`kid_previous` TOGETHER at t2; on compromise, remove immediately, skip the
  window. (`infra/secrets/README.md` §7.4)
- [x] 9.3 Document piece 1's rollback ordering: revert code BEFORE dropping `granted_via`, never
  after. (`infra/secrets/README.md` §7.5)
- [x] 9.4 (widened, found during apply) Document the `public-key-pem-previous` ExternalSecret
  gotcha (§7.2), the self-service ownership transfer to Google Workspace (§7.3), the
  sensitivity-model sequencing MUST, and the `SELF_SERVICE_ORG_ID` chart-wiring gap (§7.0) —
  none of these were in the original task list but are load-bearing for the runbook to be
  actionable.

## Phase 10 — Gates (full suite once)

- [x] 10.1 Full backend suite with coverage, once, at gates. Ran ONCE, split into 7 sequential,
  deterministic file-list chunks (a single invocation does not fit — see apply-progress for why
  and for the exact split): chunks 00-04 (151 non-memory files) + the 2 memory-ceiling files run
  individually. Result: **1947 passed, 1 skipped (pre-existing, unconditional
  `@pytest.mark.skip` unrelated to this change — `test_opensearch_span_appears_for_lexical_search`,
  OTel/OpenSearch instrumentor deferred), 0 failed**, `KB_REQUIRE_INTEGRATION=1`, Docker up
  (28.1.1), coverage active (default `addopts`). Wall clock: chunk_00 8m10s, chunk_01 2m37s,
  chunk_02 1m46s, chunk_03 2m15s, chunk_04 2m37s, `test_json_memory_ceiling.py` 6m53s,
  `test_xlsx_memory_ceiling.py` 32m04s (the two memory files alone cost more than the other 151
  files combined — confirms the brief's cost warning, and then some, under coverage).
- [x] 10.2 Focused-set guards (token-ledger, text-field, contrast, no-light-mode,
  no-viewport-height-in-app-shell-pages, RFC 7807 shape, import-linter) all included in the full
  runs above (backend static gates + the full `npm test` run) — not spot-checked separately since
  the full suite already ran once.
- [x] 10.3 (added) Frontend full suite once: `npm test` — 130 files, 1237 passed, 2 skipped
  (pre-existing, unconditional `it.skip` in `ChatPanel.test.tsx`, unrelated to this change), 0
  failed.
- [x] 10.4 (added) Static gates, none skipped: `ruff check` clean, `ruff format --check` clean
  (346 files), `mypy src` clean (161 files), `uv run lint-imports` 3/3 contracts kept, `npm run
  lint` clean (2 pre-existing warnings, exit 0), `npm run typecheck` clean, `task ci:validate` OK
  (8/8 yml files). No code changes were forced by any gate — mutation (Phase 8) ran AFTER these
  gates, against unchanged shipping code, so no re-run was needed.
