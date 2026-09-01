# Verification Report - self-service-tekiio-provisioning (PR 1 + PR 2)

Change: self-service-tekiio-provisioning
Scope: diff from feat/self-service-tekiio-provisioning-pr3 (b659674) to HEAD (10c658d) on
feat/self-service-tekiio-provisioning-pr2. This is exactly PR 1 (migration f3a4b5c6d7e8 plus
display_name threading plus frontend greeting wiring) plus PR 2 (self-service boot gate plus
provisioning control flow), plus two later fix commits (d773e21, 3e8231e) on top. PR 3 is OUT
of scope (verified separately). Phases 8 (mutation), 9 (runbook), 10 (full-coverage gates) are OUT
of scope per instruction; they run later, cross-cutting all three PRs.
Mode: Strict TDD, hybrid artifact store (Engram + openspec files).
Verdict: PASS WITH WARNINGS - 0 CRITICAL, 2 WARNING, 1 SUGGESTION.

---

## 1. Task completeness (tasks.md, Phases 1-4)

| Phase | Status in tasks.md | Verified against code |
|---|---|---|
| 1 - Migration (granted_via + display_name GRANT) | DONE, all 6 subtasks checked | Confirmed: migration 20260901_0001_f3a4b5c6d7e8 exists, additive-only |
| 2 - display_name into GET /me plus per-request | DONE, all 10 subtasks checked | Confirmed: ResolvedIdentity.display_name, both lookup SQL statements, MeResponse.display_name, middleware wiring all present |
| 3 - Self-service boot gate | DONE, 3 subtasks checked | Confirmed: Settings.self_service_org_id plus the coherent-provisioning validator, all 4 D1 preconditions present |
| 4 - Provisioning control flow | DONE, 17 subtasks checked | Confirmed: resolve() dispatcher, _provision(), race recovery, tokens_valid_from fix all present and match design corrected D2 |

No unchecked task inside PR1/PR2 scope. Phases 5-7 (PR 3) also show checked in the shared
tasks.md file but are explicitly out of this verify scope per instruction; not re-verified.
Phases 8-10 correctly remain unchecked and are deferred, as instructed.

---

## 2. Runtime test evidence (independently re-executed, not inherited from apply-progress)

Backend focused pytest run (identity_provisioning, role_grants_granted_via_migration,
identity_adapter_guards, settings_self_service, settings_session_token, require_dependency,
rfc7807_handlers, alembic_single_head, users_router, middleware_session_auth,
auth_session_endpoint, bootstrap_admin_cli), with KB_REQUIRE_INTEGRATION=1, --no-cov:
149 passed, 4 warnings, exit 0, 32m35s wall clock. Docker-backed real Postgres testcontainers;
a skip would have counted as failure. This is the PR1+PR2 evidence set plus
test_bootstrap_admin_cli.py added by me to cover the two later fix commits.

Frontend vitest run of tests/unit/stores/authStore.test.ts: 34 passed, exit 0, 57.2s. Includes
the 4 new name-for-display tests plus the pre-existing 30.

alembic heads (apps/backend): f3a4b5c6d7e8 (head) - exactly ONE head.

git rev-parse dev origin/dev: both resolve to d4007f148ca35f9a634c444399c68b32f1ef01d5 - dev is
still bit-identical to origin/dev.

Full backend unit suite (minus the two memory-ceiling files) and the full-coverage gate run were
NOT re-executed here, correctly out of scope per Phase 10 (deferred to gates). I am relying on
apply-progress own claim of 1442 passed for that dimension; I did not independently verify it
and I am flagging that as unverified-by-me, not silently inheriting it as verified.

---

## 3. Spec compliance matrix - identity-provisioning delta (4 requirements, 18 scenarios, in scope)

| Requirement | Scenario | Cited test | Resolves? | Status |
|---|---|---|---|---|
| aprovisionamiento-self-service-en-el-primer-login | email sin fila se aprovisiona activo | test_login_unknown_email_provisions_active_user_with_self_service_grant | yes, 1 match | PASS |
| (same) | sin claim name, cae a la parte local del email | test_provisioning_falls_back_to_email_local_part_when_name_claim_is_absent | yes | PASS |
| (same) | grant alcanza collections creadas despues | test_self_service_viewer_sees_collections_created_after_provisioning | yes | PASS |
| (same) | token que falla crypto nunca crea fila | test_login_with_failed_crypto_checks_never_creates_a_user_row | yes | PASS |
| (same) | dos logins concurrentes producen una fila | test_concurrent_first_logins_for_the_same_new_email_create_exactly_one_user | yes | PASS |
| (same) | carrera contra pending creada por admin | test_provisioning_race_against_a_concurrently_admin_created_pending_row_activates_it | yes | PASS |
| (same) | recuperacion identica sea cual sea el indice | test_provisioning_recovers_identically_regardless_of_which_unique_index_raised | yes | PASS |
| el-display-name-del-llamante-es-la-fuente-de-saludo | GET /me devuelve display_name real | test_get_me_includes_display_name_from_the_database | yes | PASS |
| (same) | camino per-request tambien lo trae | test_resolve_by_user_id_includes_display_name | yes | PASS |
| resolucion-de-identidad-por-id-de-usuario (MODIFIED) | equivalencia por id vs email | test_resolve_by_user_id_matches_resolve_by_email | yes | PASS |
| (same) | usuario inactivo rechazado | test_resolve_by_user_id_rejects_inactive_user | yes | PASS |
| (same) | id inexistente rechazado, sin aprovisionar | test_resolve_by_user_id_rejects_unknown_id_without_provisioning | yes, renamed cleanly, old name gone, no orphan | PASS |
| (same) | iat anterior a tokens_valid_from | test_resolve_by_user_id_rejects_stale_iat | yes | PASS |
| (same) | iat ausente rechazado | test_resolve_by_user_id_rejects_missing_iat | yes | PASS |
| (same) | no activa pending | test_resolve_by_user_id_does_not_activate_pending | yes | PASS |
| el-piso-de-revocacion-de-un-usuario-nuevo-sale-del-token | piso deriva de iat, no de now() | test_provisioned_user_revocation_floor_comes_from_token_iat | yes | PASS |
| (same) | reloj de base adelantado, la sesion sigue funcionando | test_provisioned_user_survives_database_clock_ahead_of_app_clock | yes | PASS, verified NON-VACUOUS, see section 5 |
| (same) | sin iat no se aprovisiona | test_provisioning_refuses_a_token_without_iat | yes | PASS |

18 of 18 spec-cited test names resolve, spelled exactly, to exactly one test each. No near-miss
duplicates, no orphaned old name left behind by a rename.

The other two spec deltas in this change (backend-session-tokens, secrets-config) belong to PR
3 and are out of this verify scope.

---

## 4. The nine hard checks

1. Test-name resolution: PASS. All 18 identity-provisioning names grep-matched exactly once
   against apps/backend/tests. The historically risky rename
   (test_resolve_by_user_id_rejects_unknown_id renamed to the _without_provisioning form) left
   ZERO matches for the old name, confirming a clean rename, not an orphaned duplicate.

2. Clock-skew test, reasoned through, not trusted. test_provisioned_user_survives_database_clock_ahead_of_app_clock
   (test_identity_provisioning.py lines 1388-1443) monkeypatches time.time at the module level
   (import time in both session_token_adapter.py line 40 and the test), so the patch reaches BOTH
   the provisioning iat the test passes to resolve() AND issue own internal clock; they become
   equal by construction, and the test asserts that equality explicitly
   (session_iat equals skewed_now) rather than trusting the patch blindly. Postgres real now()
   is never touched and stays 5 seconds ahead throughout.
   Traced what happens if tokens_valid_from equals to_timestamp of iat were reverted to the
   column DEFAULT now(): the INSERT would then take tokens_valid_from from Postgres real
   (unskewed) clock, about 5 seconds ahead of session_iat. The revocation-floor guard
   (identity_adapter.py line 387, iat less than the integer of tokens_valid_from timestamp)
   would then evaluate True and raise, and resolve_by_user_id at line 1442 would raise instead of
   returning; the test would fail (error, not silently pass). The shipped test genuinely
   distinguishes fixed from reverted. This is different from the naive construction apply
   flagged as useless (patching only issue own clock while deriving the provisioning iat from
   unpatched real time), which fails regardless of the fix; the shipped test avoids that by
   patching the process-wide clock instead of only issue own call site.

3. resolve_by_user_id does not provision: PASS, verified by reading the method
   (identity_adapter.py lines 312-360), not by trusting a test name. The method contains exactly
   one write-shaped statement (set_config, not a table write) and no INSERT. It raises
   IdentityResolutionError on any status other than active (lines 327-331) and never calls
   _provision.

4. Provisioning unreachable around hd/email_verified: PASS. resolve() only caller is auth.py
   line 125, which runs strictly after idp_verifier.verify_token(id_token) at auth.py line 119.
   OIDCAuthAdapter.verify_token (oidc_adapter.py lines 367-368) calls _require_email_verified
   then _require_workspace_domain unconditionally before returning claims. There is no code path
   from a token that fails either check to resolve(), let alone to _provision.

5. Race recovery, both unique indexes, admin-concurrent case: PASS.
   users.email index: test_provisioning_race_against_a_concurrently_admin_created_pending_row_activates_it
   (test_identity_provisioning.py lines 1285-1352) is a REAL Postgres test; an admin INSERT is
   left deliberately uncommitted on its own connection (holding the email unique-index lock)
   while self-service resolve() runs concurrently; committing the admin row forces a genuine
   IntegrityError in _provision, whose recovery re-runs _resolve_existing and correctly
   activates the admin-created pending row (identity.user_id equals admin_user_id, status
   active, idp_subject equals sub). This is the exact admin-concurrent case asked about, not the
   login-concurrent one.
   users.idp_subject index: test_provisioning_recovers_identically_regardless_of_which_unique_index_raised
   (unit, test_identity_adapter_guards.py lines 304-352), parametrized over BOTH
   users_email_key and users_idp_subject_key constraint-violation messages, proves the
   except IntegrityError handler never inspects which constraint fired.
   The plain login-vs-login case (test_concurrent_first_logins_for_the_same_new_email_create_exactly_one_user)
   is a separate, simpler scenario and does not substitute for the admin-concurrent one; both
   exist independently, as the spec requires.

6. display_name NOT NULL, absent name claim: PASS.
   _provision (identity_adapter.py line 262) computes display_name from raw.get of name,
   stripped, or else the email local part before the at-sign.
   test_provisioning_falls_back_to_email_local_part_when_name_claim_is_absent passes raw as an
   empty dict and asserts BOTH the returned identity.display_name AND the actual DB row equal
   the email local part; not vacuous, checks both layers.

7. granted_via equals self_service explicit: PASS.
   The self-service grant INSERT SQL (identity_adapter.py lines 97-100) hardcodes the
   self_service value as a literal in the INSERT VALUES list, not left to the column default.

8. Frontend greeting wiring: PASS on the wiring; SUGGESTION on test framing (see section 5).
   authStore.ts lines 296-299: me.display_name (truthiness-checked, not presence-checked) wins,
   decoded.name is the fallback, an empty string produces undefined rather than an empty string.
   Matches spec.

9. Migration hygiene: PASS.
   alembic heads shows exactly f3a4b5c6d7e8 (head), one head. The migration upgrade()
   (20260901_0001_f3a4b5c6d7e8 file, lines 88-102) only ADDs a column and GRANTs one more SELECT
   column; nothing is revoked from mobeats_identity on the upgrade path (the REVOKE only exists
   in downgrade(), which is correct and expected).

---

## 5. Non-vacuous check on the four authStore precedence tests (item 8, deeper look)

Traced what each of the 4 tests in the setSession-name-for-display describe block would do
under a FULL revert of the fix (that is, displayName computed only from decoded.name, the
pre-fix state the code comments themselves describe as the historical regression):

| Test | Would fail under full revert? | Why |
|---|---|---|
| takes name from GET /me display_name when the session token carries none | YES | token has no name claim at all; a revert reading only the token produces undefined, not the expected value |
| prefers GET /me display_name over the token own name claim | YES | token DOES carry a name claim; a revert (or a simple precedence swap) would return that instead of me.display_name |
| falls back to the token name when /me omits display_name | no | me.display_name is absent either way, so both the current code and a revert land on the token name, same result |
| leaves name ABSENT rather than empty when neither source has a value | no | token has no name claim in either version; both produce undefined |

So 2 of the 4 tests are the load-bearing ones for the precedence claim itself (tests 1 and 2);
the other 2 pin real, separate properties (fallback existence, empty-string truthiness) that are
correct but would not have caught a reverted or never-wired fix. This matches, and confirms, the
brief own framing (the two that matter). Not vacuous, but worth being explicit which two carry
the precedence proof.

---

## 6. Issues found

### WARNING - 2

1. POST /users admin-grant INSERT still relies on the column DEFAULT value of admin,
   contradicting design D3 own stated rule and TWO documents explicit claims to the contrary.
   design.md lines 180-184 writer table says POST /users writes admin at users.py lines 88-91,
   and the new migration own docstring (the f3a4b5c6d7e8 file, lines 53-56) repeats the
   identical claim almost verbatim. Read at apps/backend/src/mobeats_kb/api/routers/users.py
   lines 88-91: the org-grant INSERT SQL there omits granted_via from the column list entirely,
   so it is set by the DEFAULT, not written explicitly. Design own principle: every writer must
   set the column explicitly, the default is for existing rows, not a licence for new ones. This
   is a genuine, if harmless-today, deviation: not a spec-MUST violation (the identity-provisioning
   delta explicit-write MUST is scoped to the self-service writer only), but two design-adjacent
   documents now assert something the code does not do. Pre-existing (predates PR1), already
   correctly identified and deferred by apply-progress as out-of-scope for Phase 3-4; still true
   after the later bootstrap-CLI fix commits, which fixed the analogous gap for the bootstrap
   writer but not this one.
   Files: apps/backend/src/mobeats_kb/api/routers/users.py lines 88-91,
   openspec/changes/self-service-tekiio-provisioning/design.md lines 180-184,
   apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260901_0001_f3a4b5c6d7e8_granted_via_and_display_name_grant.py lines 53-56.

2. The bootstrap-CLI fix (commit d773e21) has no test pinning the value it fixed.
   test_bootstrap_cli_creates_first_admin_pending_with_org_grant
   (test_bootstrap_admin_cli.py lines 118-124) selects role, scope_type, granted_by from the
   created grant row but never selects or asserts granted_via. The fix commit own message claims
   verification via the CHECK constraint of the migration accepting the new value, true, but
   that only proves the CHECK constraint did not reject the bootstrap value; the same test would
   pass identically if the script silently reverted to relying on the DEFAULT value of admin
   (also CHECK-valid), defeating the entire stated purpose of the fix, being able to find
   bootstrap-created grants by granted_via equals bootstrap exactly.
   File: apps/backend/tests/integration/test_bootstrap_admin_cli.py lines 118-124.

### SUGGESTION - 1

1. Of the 4 new authStore precedence tests, only 2 are load-bearing for the actual precedence
   claim (see section 5 table); the other 2 pin adjacent-but-real properties. Not a defect, but
   worth noting for reviewers who might assume all 4 independently prove the ordering.

### CRITICAL - 0

None found. All 9 requested hard checks hold under direct code and test inspection plus real,
independently re-executed runtime evidence (149 backend plus 34 frontend tests, real Postgres
testcontainers, Docker confirmed up, KB_REQUIRE_INTEGRATION=1).

---

## 7. Hanging MUSTs / reverse gaps

None found for the identity-provisioning delta in scope. All 4 requirements MUST clauses trace
to implementation:
- Single-transaction provisioning INSERT+INSERT+_effective_permissions: confirmed, one
  session.begin() block (identity_adapter.py lines 266-288).
- org_id from Settings, not a table: confirmed (get_settings self_service_org_id).
- raw docstring correction (no longer claims the adapter ignores it): confirmed by apply-progress
  task 4.2; not independently re-diffed this session, but the adapter actual use of raw.get for
  name at identity_adapter.py line 262 is consistent with a corrected docstring.
- No reverse gap (implemented guard with no requirement) found beyond what apply-progress
  already self-reported and reconciled this cycle.

---

## 8. What I could NOT independently verify (declared, not silently inherited)

- Full backend unit suite (minus memory-ceiling files) and the full-coverage gate run: relying
  on apply-progress own claim (1442 passed). Correctly out of scope for this verify (Phase 10),
  not re-run by me. If that number is wrong, this report does not catch it.
- Mutation testing (Phase 8): out of scope by instruction, not run.
- Frontend cross-cutting guards (token-ledger, text-field, contrast, no-light-mode,
  no-viewport-height-in-app-shell-pages) beyond authStore.test.ts: not re-run this session;
  relying on apply-progress claim of 20 passed for PR1. Not independently verified here.
- The concurrency tests flakiness (4.10/4.11 equivalents): apply-progress claims 3 reruns
  stable; I ran them once each (inside the 149-test set) and they passed, but did not
  specifically stress-repeat them this session.

---

## Final Verdict: PASS WITH WARNINGS

0 CRITICAL, 2 WARNING (both pre-existing/adjacent documentation-accuracy and test-coverage gaps,
neither blocking a spec MUST), 1 SUGGESTION. Safe to proceed toward archive once the orchestrator
decides whether the two WARNINGs warrant a follow-up fix now or a tracked note for later; neither
blocks PR1/PR2 merge on its own since both are pre-existing gaps this cycle found but did not
introduce, and both are outside PR1/PR2 tasked scope.
