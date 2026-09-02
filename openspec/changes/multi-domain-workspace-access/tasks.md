# Tasks: multi-domain-workspace-access

`propose`/`design` skipped — design resolved in `explore.md`, restated in `specs/oidc-jwks-validation/spec.md`. Strict TDD: every task states RED before GREEN.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | ~180-260 (prod ~60, tests ~140, config 1) |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | single PR |
| Delivery strategy | ask-on-risk (default; none supplied) |
| Chain strategy | pending |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

### Suggested Work Units

| Unit | Goal | PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| 1 | Multi-domain `hd`: settings property, boot guard, adapter membership, deploy value | PR 1 | `pytest apps/backend/tests/unit/test_settings_google_workspace_hd.py apps/backend/tests/unit/test_oidc_adapter.py apps/backend/tests/unit/test_settings_self_service.py apps/backend/tests/unit/test_settings_oidc_issuers.py -q` | N/A — no persistence code touched by this unit | revert the 4 touched files together, one commit |

## Phase 1 — Settings (`api/settings.py`)

- [x] 1.1 RED: `test_google_issuer_with_blank_only_workspace_hd_is_rejected` (`GOOGLE_WORKSPACE_HD=" , , "`, Google issuer) → `ValidationError` matching `GOOGLE_WORKSPACE_HD`. Fails today — comma-only string is truthy, current guard doesn't fire.
- [x] 1.2 RED: `test_google_issuer_with_multiple_workspace_hd_domains_is_accepted` (`"tekiio.com.ar,tekiio.com"`) → asserts BOTH no exception AND `settings.google_workspace_hds == ("tekiio.com.ar", "tekiio.com")`. The second assertion is mandatory — a bare no-exception check already passes today and proves nothing.
- [x] 1.3 GREEN: add `Settings.google_workspace_hds -> tuple[str, ...]` property near `:100` — split on `,`, strip, drop blanks. NOT the `oidc_issuers` shape: that property is a closed 2-value expansion parsing no operator input; this one is open.
- [x] 1.4 GREEN: boot guard `:893` — `not self.google_workspace_hd.strip()` → `not self.google_workspace_hds`.
- [x] 1.5 Consistency-only edit (verified NOT exploitable today — validator definition order `:862` < `:904`, no fail-open path survives 1.4): apply the identical change at `:949`, so a future validator reorder can't resurrect the bug there.
- [x] 1.6 Run Phase 1 focused tests; confirm green. (16 passed: `test_settings_google_workspace_hd.py` + `test_settings_self_service.py` + `test_settings_oidc_issuers.py`)

## Phase 2 — Adapter (`infrastructure/adapters/auth/oidc_adapter.py`)

- [x] 2.1 RED: add 3 tests to `test_oidc_adapter.py` with a new fixture built as `google_workspace_hds=("tekiio.com.ar", "tekiio.com")`: `test_google_hosted_domain_accepted_for_any_configured_domain`, `test_google_hosted_domain_mismatch_message_enumerates_all_configured_domains` (message must contain both domains), `test_google_hosted_domain_subdomain_not_matched_by_suffix` (`hd="sub.tekiio.com"` rejected). RED today: `__init__` only accepts `google_workspace_hd: str`, so construction fails.
- [x] 2.2 GREEN: `__init__` param `:143`/assignment `:150` → `google_workspace_hds: tuple[str, ...]`. Rewrite `_require_workspace_domain` (`:413-461`): skip when `not self._google_workspace_hds`; else EXACT membership only (`hd in self._google_workspace_hds`, never suffix/prefix/wildcard); rejection message enumerates every configured domain. Update the singular-`hd` docstring mentions (`:53,56,124,129,414,419,430,431,438`).
- [x] 2.3 GREEN (mechanical, required for pre-existing tests to stay green): update the 4 existing adapter-construction call sites in `test_oidc_adapter.py` (`adapter` fixture; bare/https-issuer fixture; unconfigured fixture; shared-http-client fixture) from `google_workspace_hd=GOOGLE_WORKSPACE_HD` to `google_workspace_hds=(GOOGLE_WORKSPACE_HD,)` (`()` for the unconfigured one). **Scope correction found during apply**: the brief and this task undercounted the blast radius — grepping the whole repo turned up 8 MORE pre-existing call sites outside `test_oidc_adapter.py`, in 6 integration test files (`test_auth_e2e.py:154`, `test_auth_http_flow.py:138`, `test_b3_e2e.py:474`, `test_query_endpoint.py:336`, `test_validate_endpoint.py:251`, `test_guc_runtime_wiring.py:533,701,733`), all constructing `OIDCAuthAdapter(google_workspace_hd=...)` with the old bare-string kwarg. Fixed identically (`(X,)` or `()`). All 12 call sites now use `google_workspace_hds`.
- [x] 2.4 GREEN: `api/dependencies/__init__.py:193` — `google_workspace_hd=settings.google_workspace_hd` → `google_workspace_hds=settings.google_workspace_hds`.
- [x] 2.5 Run `test_oidc_adapter.py` + Phase 1 tests; confirm green, including the two pinned constraints at `:793-859` (rejection message contains "workspace", never "missing required claim"). (59 passed total across the 4 unit files.) Additionally ran the 6 integration files touched by the 2.3 scope correction — `docker version` confirmed daemon up first; 62 passed in 83.86s.

## Phase 3 — Deploy config (MUST share commit with Phase 1+2)

- [x] 3.1 `charts/mobeats-kb/values-dev.yaml:95` — `googleWorkspaceHd: "tekiio.com.ar"` → `"tekiio.com.ar,tekiio.com"`. MUST land in the same commit as 1.3/1.4/2.2 — `deploy:dev` is one atomic `helm upgrade` moving code and config together.

## Phase 4 — Closing gates (run LAST, against the code being shipped)

- [x] 4.1 Grep all 5 prescribed test names (1.1, 1.2, 2.1 ×3) against the repo; each MUST resolve to an existing test with that exact name. All 5 resolved: `test_google_issuer_with_blank_only_workspace_hd_is_rejected` (`tests/unit/test_settings_google_workspace_hd.py:120`), `test_google_issuer_with_multiple_workspace_hd_domains_is_accepted` (`tests/unit/test_settings_google_workspace_hd.py:145`), `test_google_hosted_domain_accepted_for_any_configured_domain` (`tests/unit/test_oidc_adapter.py:894`), `test_google_hosted_domain_mismatch_message_enumerates_all_configured_domains` (`tests/unit/test_oidc_adapter.py:920`), `test_google_hosted_domain_subdomain_not_matched_by_suffix` (`tests/unit/test_oidc_adapter.py:949`). Zero MISSING.
- [x] 4.2 `docker version` confirmed daemon up (client/server 28.1.1) before any DB-touching test, per rule — never port-check.
- [x] 4.3 Mutation testing on the settings boot guard (`:920`, filtered-collection truthiness) and adapter `_require_workspace_domain` (`:464` empty-set skip, `:474` membership) — 4 mutants tried, ALL KILLED, zero survivors:
  1. Membership → suffix match (`hd not in ...` → `any(hd.endswith(d) ...)`, `:474`) — killed by `test_google_hosted_domain_subdomain_not_matched_by_suffix` (1 failed/42 passed).
  2. Empty-set skip branch inverted (`:464`) — killed by 5 tests: `test_google_hosted_domain_mismatch_rejected`, `test_google_personal_account_with_no_hd_claim_rejected_with_workspace_message`, `test_no_hd_claim_accepted_when_google_workspace_hd_is_unconfigured`, `test_google_hosted_domain_mismatch_message_enumerates_all_configured_domains`, `test_google_hosted_domain_subdomain_not_matched_by_suffix` (5 failed/38 passed).
  3. Blank-filter dropped from `google_workspace_hds` property (`api/settings.py:127`) — killed by 4 tests: `test_google_issuer_with_empty_workspace_hd_is_rejected`, `test_google_issuer_bare_form_with_empty_workspace_hd_is_rejected`, `test_google_issuer_with_blank_only_workspace_hd_is_rejected`, `test_self_service_requires_a_configured_workspace_hd` (4 failed/12 passed).
  4. Boot guard reverted to raw-string truthiness (`api/settings.py:920`) — killed by the exact prescribed RED test `test_google_issuer_with_blank_only_workspace_hd_is_rejected` (1 failed/15 passed) — this is the fail-open this change exists to close.
  Every mutation reverted via `cp` from a pre-mutation backup (never `git checkout --`); `git diff` on both files confirmed byte-identical to the committed state after each revert.
- [x] 4.4 Full backend + frontend suite ran ONCE, backend unit with `--no-cov`: rest-of-unit 1454 passed in 173.13s, integration 492 passed/1 skipped (author-declared, unrelated to this change) in 535.69s, the two memory-ceiling files 15 passed in 2432.71s (ran concurrently with mutation testing/mypy, so wall time is not comparable to the isolated ~26.7 min baseline). Frontend: 130 files, 1237 passed/2 skipped in 313.49s, exit 0 — this run is the full suite, not a directed subset, so it includes (and passed) every cross-cutting guard file: `tests/unit/token-ledger.test.ts`, `tests/unit/components/text-field.test.tsx`, `tests/unit/token-contrast.test.ts`, `tests/unit/no-light-mode-tokens.test.ts`, `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.

## Out of scope

`self_service_org_id` — unchanged, no migration, no schema, no new table (traced unaffected, `explore.md` Q5). No frontend task. No CI task.

## Batching

1 apply batch (Phases 1-3, 12 units, one commit/PR) + 1 gates pass (Phase 4, 4 units, run once, after apply). 16 tasks total (correcting the earlier "14" count in this section — recount: Phase 1 has 6, Phase 2 has 5, Phase 3 has 1, Phase 4 has 4 = 16). Floor of ~4 units/batch satisfied for both batches.
