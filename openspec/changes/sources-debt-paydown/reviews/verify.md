# Independent Requirements/Runtime Verification — sources-debt-paydown

```yaml
schema: gentle-ai.verify-result/v1
outcome: escalated
verdict: fail
blockers: 0
critical_findings: 0
escalation_reason: doc-truth contradiction verified against first-hand runs (docs/architecture/estado-actual.md §7 merged-state test counts)
requirements: 9/9 implemented
scenarios: 29/31 compliant, 1 partial, 1 deferred-untested (task 4.5)
snapshot_head: 03e847139c2c91d4b41a756277b524c15c42a267
snapshot_branch: feat/web-source-upload-and-delete
staged_files: 0
backend_test_command: 'KB_REQUIRE_INTEGRATION=1 uv run pytest -o addopts="" -q  (from apps/backend)'
backend_test_exit_code: 0
backend_test_result: 1136 passed, 1 skipped, 55 warnings in 251.90s
backend_test_output_hash: sha256:e4b2c5784ee503ac5ee8e05639e75af7707521d80b0bd97f1f5d43939970985e
frontend_gate_command: 'npm run lint && npm run typecheck && npm run test:coverage  (from apps/frontend)'
frontend_gate_exit_codes: [0, 0, 0]
frontend_test_result: 45 files, 435 passed, 2 skipped
frontend_gate_output_hash: sha256:ec54a1b7900ea658a6955623ff16b4e7cf87671666a638f98befcdaa3d5a383e
gate_divergence_from_prior_measurement: none (9/9 gate figures identical)
review_budget_touched: false
```

**Change**: `sources-debt-paydown`
**Mode**: Strict TDD (project config active; vitest + pytest runners present)
**Scope**: the ONE independent requirements/runtime verification that follows the closed bounded
implementation review. No 4R lens, refuter, correction or scoped validator was started. The spent
1/1 correction and 1/1 scoped-validator budgets were not touched.

---

## 1. Outcome

**`escalated`** — on exactly ONE verified contradiction, in documentation, with zero code impact.

Everything in the four delta specs traces to code. Every gate reproduces the previously reported
numbers to the digit. The frozen ledger is coherent and no severe finding disappeared. The
escalation is narrow and mechanical:

> `docs/architecture/estado-actual.md:483-486` states **1130 backend tests "en `dev` (merge
> `50b0dbfd`)"** and `:507-509` states **426 frontend tests** for that same merged state. Both are
> FALSE. The true merged-state counts are **1113** and **385**. `1130`/`426` are the *pre-correction
> working-tree* totals — the numbers `reviews/receipt.json:96,101` itself labels **"baseline"** —
> mislabelled as `dev`.

Proof is arithmetic and needs no checkout (§5.1). The launch instruction asked explicitly: "Verify my
corrected numbers are TRUE against your own runs — if I got them wrong, say so plainly." The
working-tree half of that correction is TRUE; the merged-state half is not.

Per the launch contract ("If you find a contradiction or a newly failing deterministic check, your
outcome is `escalate` — you report it and STOP"), this is terminal for this phase. It is a two-number
edit in one file. Nothing was fixed, staged or committed here.

---

## 2. Requirement coverage matrix

Highest-value check, done first. (a) implemented, (b) covered by a test that FAILS if the behaviour
is removed, (c) implementation matches what the requirement SAYS.

COMPLIANT = code + discriminating test, both verified. PARTIAL = code verified, test covers part of
the stated property. DEFERRED = no automated coverage exists, recorded as such.

### 2.1 specs/sources-management/spec.md — 6 requirements, 19 scenarios

#### MODIFIED source-config-fields-condicionales-por-tipo (5 scenarios)

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | 4 non-manual types unchanged, onFileChange never intervenes | `SourceConfigFields.tsx:126-179` (gd/op/transcript/video branches untouched) | `SourceConfigFields.test.tsx:34,53,70,87` + `:288 test_non_manual_types_never_call_onFileChange` (asserts the mock is NOT called, so it fails if the file input leaks into a non-manual branch) | COMPLIANT |
| 2 | manual renders file input + content_type select with an ALWAYS-present empty option | `SourceConfigFields.tsx:181-232`; the empty `<option value="">` is now STRUCTURAL at `:200-202`, no longer inside a `formats.length === 0` conditional | `:159 test_placeholder_option_is_always_present_even_when_formats_are_available` (asserts an option with `value === ""` exists WITH a populated registry, so it fails on the pre-change conditional) + `:177` pins the empty-registry label | COMPLIANT |
| 3 | Choosing a file calls onFileChange(File), never onChange with a path string | file input wired to `onFileChange`; `onChange` keeps its `Record<string,string>` shape | `:190 test_selecting_a_file_calls_onFileChange_never_onChange_with_path_string` — `expect(onFileChange).toHaveBeenCalledWith(file)` at `:208` is the discriminating half | COMPLIANT |
| 4 | Renders without the formats prop, empty option visible | default `formats = []` at `SourceConfigFields.tsx:110` makes prop-omitted behaviourally identical to `formats={[]}` | `:221` (no-throw + select present) composed with `:177-185`, which pins exactly 1 option with value `""` on that same code path | COMPLIANT |
| 5 | A file matching no registry format leaves the empty option selected, override still available | `CreateSourceForm.tsx:95-107` returns `""` on no match; `:339-340` writes it; select value binds at `SourceConfigFields.tsx:191` | `CreateSourceForm.test.tsx:793 test_file_with_unmatched_type_and_extension_leaves_placeholder_selected_and_blocks_submit` — asserts `select.value === ""`, submit blocked, then a manual override to `application/pdf` succeeds (`:811-822`) | COMPLIANT |

Observation (not a finding): with an empty registry the select carries
`disabled={formats.length === 0 || formatsLoading}` (`SourceConfigFields.tsx:193`). The empty
`<option>` is present and its varying label is asserted; the requirement purpose clause ("nunca ...
la primera opcion real de la lista") holds vacuously when no real option exists. This is pre-existing
RESIL-103 behaviour that the delta deliberately preserves.

#### ADDED delete-timeout-bounded-dialog-and-no-auto-retry (4 scenarios)

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | A hung delete becomes dismissible once its time bound elapses, with no further user action | 3-link chain: `useDeleteSource.ts:77` passes `DELETE_TIMEOUT_MS`; `client.ts:180-183,275-277` aborts at `timeoutMs` and throws `ApiTimeoutError`; `DeleteConfirmDialog.tsx:130` blocks dismissal ONLY while `isPending`, which settles with the rejection | link 1 `useDeleteSource.test.ts:204` (asserts the 3rd arg is `DELETE_TIMEOUT_MS`); link 2 `client.test.ts:361,373`; link 3 `SourcesPanel.test.tsx:308 test_delete_timeout_renders_timeout_copy_and_dialog_is_dismissible_afterward` — Escape closes the dialog after settle (`:337-338`) | COMPLIANT (composed) |
| 2 | The close control never looks enabled while inert | `dialog.tsx:40,46,59-60` — `closeDisabled` forwarded to `DialogPrimitive.Close` as `disabled`, plus `disabled:pointer-events-none disabled:opacity-40`; wired at `DeleteConfirmDialog.tsx:136` | `DeleteConfirmDialog.test.tsx:251 test_header_close_control_disabled_while_pending_and_enabled_after_settle` — `toBeDisabled()` then `toBeEnabled()` after rerender; fails if `closeDisabled` is dropped | COMPLIANT |
| 3 | Timeout copy is honest, non-committal, distinct from a confirmed 409/500 | `DeleteConfirmDialog.tsx:89-90` `TIMEOUT_COPY`; `:101` highest-precedence `if (isTimeout)` above the 409 branch | `DeleteConfirmDialog.test.tsx:188` — asserts NOT `/no se elimin[oo]/i` (`:202`) and timeout != conflict != generic (`:230-231`); `SourcesPanel.test.tsx:330-332` pins the exact string end to end | COMPLIANT |
| 4 | A timed-out delete is never auto-retried | `useDeleteSource.ts:83-86` — `onError` only invalidates the query and issues no request; no `retry` option is set | `useDeleteSource.test.ts:261 test_use_delete_source_issues_exactly_one_delete_after_a_timeout` | COMPLIANT |

#### ADDED upload-timeout-surfaces-distinct-non-committal-copy (2 scenarios) — this change's former CRITICAL

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | Upload timeout renders honest, non-committal copy | `CreateSourceForm.tsx:77-78` carries design.md:104's exact string; `:137-139` highest-precedence `if (isTimeout)`; `:202` reads the `timeout` marker via the established structural cast; rendered at `:455` | `CreateSourceForm.test.tsx:651 test_create_source_form_shows_non_committal_timeout_copy_for_manual_upload` — `toBe(exact string)` (`:663`) plus `not.toMatch(/no se pudo crear la fuente/i)` (`:667`) | COMPLIANT |
| 2 | Visibly distinct from a 413/415/422 rejection | `submitErrorMessageFor` `:140-152` — every status branch sits BELOW the timeout branch | the same test `:669-671` (three negative assertions against the 413/415/422 copies) AND the narrowed `:625 ..._generic_error_for_unknown_or_missing_status`, which now pins `{timeout:false}` (`:636`) plus a negative assertion (`:643`) so it can no longer double as the timeout case | COMPLIANT |

Verified first-hand that the previously CEMENTED test was narrowed, not hollowed out: the fixture at
`:636` is `{ timeout: false }` (behaviourally identical to the old `{}`) and it carries an added
negative assertion. The two tests now discriminate in opposite directions.

#### ADDED failed-source-shows-reason-and-correlation-id (2 scenarios)

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | A classified failure shows its mapped reason and a correlation id | `SourceList.tsx:100-118` closed-set `FAILURE_REASON_COPY` plus total `failureReasonFor`; `:185-195` renders the reason and `"Codigo: " + id.slice(0,8)` with the full id in `title`, gated on `isFailed` | `SourceList.test.tsx:181,186,191,196` (one per code, each pinning distinct copy) + `:223 test_correlation_id_renders_first_8_chars_with_full_id_in_title` | COMPLIANT |
| 2 | An unclassified failure degrades to generic copy, never raw internals | `SourceList.tsx:113-118` — anything outside the 4 keys, including the server's own `"unknown"`, `null` and `undefined`, returns `GENERIC_FAILURE_REASON` | `:201` (`"unknown"`), `:206` (`null`), `:218` (a code the closed set has never heard of — RISK-003's total-degradation proof), `:229` (a non-failed row renders neither) | COMPLIANT |

On the "no raw internals anywhere in the DOM" half: the frontend can only render what the API sends,
and the API-side proof is `test_list_sources_endpoint.py:496-504` (raw text, embedded credential and
the literal `api_key` all absent from the response body). No DOM test injects a raw string because
the typed contract (`failure_code?: string | null`) cannot carry one.

#### ADDED create-source-form-populates-derived-fields-from-file (3 scenarios)

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | A recognized type populates the content type | `CreateSourceForm.tsx:95-107` `deriveContentType` (MIME, then extension, then `""` — never a default); called at `:339` | `CreateSourceForm.test.tsx:888,893,898` (3 branches, unit) plus `:736`, which asserts `select.value === "text/plain"` on the SECOND file (`:776`) — the live-bug case | COMPLIANT |
| 2 | An empty name is filled from the filename, diacritics intact, extension stripped | `:121-127` `deriveDisplayName` strips only the last extension and never NFD-normalizes; `:345-347` fills only when empty | `:930 ..._preserves_diacritics_anti_sanitize_filename_guard` (the exact accented BRD filename) plus `:946` at form level | COMPLIANT |
| 3 | A typed name is never overwritten by a later file selection | `:345 if (!name.trim())` | `:964` and `:982 test_a_second_file_does_not_clobber_a_name_typed_after_the_first_file` | COMPLIANT |

#### ADDED create-source-form-clean-state-across-submits (3 scenarios)

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | A second manual upload right after a success, with no stale required-field error | `:287-297` onSuccess clears name/config/file/errors and bumps `fileInputResetKey`; `:339-340` re-derives on the new file | `:736` — the 2nd `mutate` is asserted with `content_type: "text/plain"` (`:783-786`) and `queryByText(/content_type.*requerido/i)` is absent (`:781`) | COMPLIANT |
| 2 | A type change clears a previous error banner | `:350-361` `handleTypeChange` calls BOTH `reset()` and `uploadReset()` | `:1015` — asserts both resets were called AND the banner testid is gone | COMPLIANT |
| 3 | A type change clears a previous success banner carrying the prior id | the same `reset()` clears `isSuccess` and `data` | `:1034 ..._clears_the_success_banner_with_the_prior_source_id` — `queryByText(/src-viejo-999/)` absent | COMPLIANT |

The requirement prose names a third trigger, "a new file selection" (RELI-005): implemented at
`:332 uploadReset()` and covered by
`:1057 test_selecting_a_new_file_after_a_failed_manual_upload_clears_the_error_banner`. The
success-banner half of that same trigger is implemented by the same call but asserted only for the
error banner — already recorded as FIX-4 (`receipt.json:144`), non-blocking.

### 2.2 specs/api-endpoints/spec.md — 1 requirement, 4 scenarios

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | A recognized failure exposes its mapped code | `routers/sources.py:210` appends `s.config->>'error'` strictly AFTER `s.id::text`; `:249-268` total pure `_failure_code`; wired into the response at `:327` | `test_list_sources_endpoint.py:419-460` — 11 parametrized cases, one per sentinel; the endpoint wiring itself is proven by `:471` (index 4 -> `id`, index 5 -> `failure_code`) | COMPLIANT |
| 2 | An unrecognized failure exposes the generic fallback code, never the raw text | `:268 return "unknown"` — never `raw` | `:492-498` — `failure_code == "unknown"` AND `raw_error not in resp.text` | COMPLIANT |
| 3 | A non-failed source carries no failure code | `:258 if status != "failed" or raw is None: return None` | parametrized cases `:443-449`, including a `queued` row carrying leftover raw text and a `failed` row with no `error` key at all | COMPLIANT |
| 4 | A stored credential never reaches the response | the SQL selects ONLY the `error` JSONB key, never the `config` blob (`:210`, rationale `:219-229`) | unit `:499-504` (`sk-do-not-leak` and the literal `api_key` both absent); real Postgres `test_list_sources_rls.py:461`, which seeds `config={"error":..., "api_key":...}` and asserts `not any(api_key_value in str(value) for value in row)` (`:514`) — RELI-003's corrected assertion, which does fail on the whole-blob mutation. The index-4 pin at `:433-449` is preserved and still true | COMPLIANT |

### 2.3 specs/frontend-auth/spec.md — 1 MODIFIED requirement, 6 scenarios

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | Bearer attached on every request | `client.ts:170-172` | `client.test.ts:85` | COMPLIANT |
| 2 | 403 raises ApiError(403) without redirecting | `client.ts:229-244` | `client.test.ts:131` | COMPLIANT |
| 3 | 401 calls clear() then silentRenew() | `client.ts:222-224` | `client.test.ts:170` | COMPLIANT |
| 4 | No Bearer when the token is null | `client.ts:170` guard | `client.test.ts:102` | COMPLIANT |
| 5 | Exceeding the bound reports a timeout, structurally identifiable, never a synthetic HTTP status | `client.ts:87-94` `ApiTimeoutError` carries `timeout`/`timeoutMs` and deliberately NO `status`; `:178-183` one AbortController plus one timer; `:275-277` requires BOTH `timedOut` AND `isAbortError(e)` | `client.test.ts:361,373` (`rejects.toBeInstanceOf(ApiTimeoutError)` — fails if a synthetic `ApiError(408/504)` were thrown instead), `:465` (an offline `TypeError` propagates unwrapped), `:482 test_a_slow_401_renewal_does_not_get_misreported_as_a_timeout` (a real 401 survives the timer race) | COMPLIANT |
| 6 | An internal retry after a 401 consumes the REMAINING budget, never a fresh one | `client.ts:212-216` — the retry reuses `controller.signal` | `client.test.ts:524 test_401_retry_consumes_the_remaining_budget_not_a_fresh_one` — the first response burns 7s of the 10s budget on the fake clock, so advancing to exactly `DEFAULT_TIMEOUT_MS` must already reject; a fresh-budget bug would need 17s and would still be pending. This is RELI-006's gap, genuinely closed. Complemented by `:423` (both fetches share one signal) | COMPLIANT |

### 2.4 specs/chunking-bge-tokenizer/spec.md — 1 requirement, 2 scenarios

| # | Scenario | Code evidence (a/c) | Discriminating test (b) | Status |
|---|---|---|---|---|
| 1 | The worker starts and ingests with outbound network blocked; the tokenizer loads with zero third-party requests | `Dockerfile:1` (`# syntax=docker/dockerfile:1`), `:27-29` `ADD --checksum=sha256:21106b6d...` from pinned revision `5617a9f6...`, `:32 chmod -R a+rX`, `:64 COPY --from=builder /opt/tokenizers`, `:80 ENV KB_BGE_TOKENIZER_PATH`; `worker_settings.py:386` resolves it; `bge_token_counter.py:109-121` routes `is_file()` to `from_file` | `test_bge_token_counter.py:215 ..._calls_from_file_not_from_pretrained` spies BOTH classmethods and asserts the `from_pretrained` call count is **0** (`:251-253`), i.e. the network entry point is never touched; `:255` guards the hub-id default; the `worker_settings` wiring is covered by `test_bootstrap_invocation.py:280` (the env var reaches the constructor verbatim) and `:327` (unset falls back to `"BAAI/bge-m3"`) — RELI-004's zero-coverage gap, closed | PARTIAL |
| 2 | No unauthenticated third-party request warning is emitted at startup in a production-equivalent image | the same implementation; observability substitute at `bge_token_counter.py:110-120` logs WHICH branch was taken | no automated test exists — this needs a built image with the network blocked (**task 4.5, un-run**). The partial substitute is covered by `:300 test_local_path_routing_logs_the_from_file_branch` and `:317 ..._from_pretrained_branch`, so a silent fallback to the network is at least observable | DEFERRED / UNTESTED |

Scenario 1 is PARTIAL, stated plainly: the routing decision and the env-var wiring are each proven by
discriminating tests, but **no automated test starts a worker with outbound network blocked and
ingests a document**. The end-to-end property is inferred from three unit-level proofs plus the
Dockerfile text. This is the recorded, expected state (task 4.5 and `receipt.json:82`), not a new
finding.

---

## 3. Gate evidence — re-run first-hand

`.gitlab/ci/lint.yml` was read BEFORE choosing commands. `lint:backend`'s `script:` block is
`cd apps/backend` then `uv sync`, `ruff check .`, `ruff format --check .`, `mypy src`, `lint-imports`.
All four checks were run in that order, unabridged — no self-chosen subset. `uv sync` was omitted
deliberately: `uv run` syncs implicitly, and an explicit `uv sync` risks touching `uv.lock`, which
the no-mutation boundary forbids.

### Backend — from apps/backend

```text
$ uv run ruff check .
All checks passed!                                            EXIT=0

$ uv run ruff format --check .
243 files already formatted                                   EXIT=0

$ uv run mypy src
Success: no issues found in 121 source files                  EXIT=0

$ uv run lint-imports
Analyzed 167 files, 563 dependencies.
Hexagonal layers are respected KEPT
Domain/application/ports/rag are pure (no external SDKs) KEPT
Only adapters touch infrastructure SDKs KEPT
Contracts: 3 kept, 0 broken.                                  EXIT=0

$ KB_REQUIRE_INTEGRATION=1 uv run pytest -o addopts="" -q
1136 passed, 1 skipped, 55 warnings in 251.90s (0:04:11)      EXIT=0
```

The integration gate was ON: `KB_REQUIRE_INTEGRATION=1` fails the run if any integration test skips
for missing infrastructure. It did not fire. The single remaining skip is the pre-existing exempt one.
Output digest: `sha256:e4b2c5784ee503ac5ee8e05639e75af7707521d80b0bd97f1f5d43939970985e`.

### Frontend — from apps/frontend

```text
$ npm run lint
./app/(app)/chat/page.tsx
50:9  Warning: The 'projectIds' logical expression could make the dependencies of
      useEffect Hook (at line 62) change on every render. ...  react-hooks/exhaustive-deps
                                                              EXIT=0   (0 errors, 1 warning)

$ npm run typecheck            # tsc --noEmit
(no output)                                                   EXIT=0

$ npm run test:coverage
Test Files  45 passed (45)
Tests  435 passed | 2 skipped (437)
Statements   : 86.22% ( 676/784 )
Branches     : 82.11% ( 450/548 )
Functions    : 86.25% ( 182/211 )
Lines        : 87.6%  ( 629/718 )                             EXIT=0
```

All four thresholds are 80 (`vitest.config.ts:18-23`); all four pass. The single lint warning is
pre-existing, in a file this change does not touch. Output digest:
`sha256:ec54a1b7900ea658a6955623ff16b4e7cf87671666a638f98befcdaa3d5a383e`.

### Divergence from the previously reported numbers: NONE

| Gate | Previously reported | Measured here | Match |
|---|---|---|---|
| `ruff check .` | clean | All checks passed! | yes |
| `ruff format --check .` | 243 files | 243 files already formatted | yes |
| `mypy src` | 0 issues / 121 files | 0 issues / 121 files | yes |
| `lint-imports` | 3 kept / 0 broken | 3 kept / 0 broken | yes |
| backend pytest | 1136 passed / 1 skipped | 1136 passed / 1 skipped | yes |
| frontend typecheck | clean | clean (no output) | yes |
| frontend lint | 0 errors + 1 pre-existing warning in `chat/page.tsx` | identical, at `:50:9` | yes |
| frontend tests | 435 passed / 2 skipped | 45 files, 435 passed / 2 skipped | yes |
| coverage | 86.22 / 82.11 / 86.25 / 87.60 | 86.22 / 82.11 / 86.25 / 87.60 | yes |

### Changed-file coverage (Strict TDD module)

| File | Stmts | Branch | Funcs | Lines | Uncovered | Rating |
|---|---|---|---|---|---|---|
| `components/organisms/CreateSourceForm.tsx` | 97.32 | 84.11 | 100 | 99 | 264 | excellent |
| `components/organisms/SourcesPanel.tsx` | 96.29 | 87.09 | 100 | 100 | 93-104, 168 | excellent |
| `components/molecules/SourceConfigFields.tsx` | 85.71 | 92.85 | 100 | 85.71 | 243-244 | acceptable |
| `lib/api/client.ts` | 95.65 | **77.55** | 83.33 | 98.46 | 99 | acceptable — branch is below the 80 floor for this file alone; the global gate passes at 82.11 |
| `SourceList.tsx`, `DeleteConfirmDialog.tsx`, `ui/dialog.tsx`, `useDeleteSource.ts`, `useUploadSource.ts`, `useQueryKnowledge.ts` | 100 | 100 | 100 | 100 | — | excellent (absent from the v8 table means fully covered) |

### Assertion quality audit

No tautologies, no assertion-without-production-call, and no smoke-test-only additions were found in
the tests this change touches. Two observations, neither blocking:

- `SourceConfigFields.test.tsx:211-216` loops over `onChange.mock.calls`, which may be empty. That is
  a loop-over-possibly-empty pattern, but the loop asserts a NEGATIVE ("never a fakepath string")
  whose vacuous truth is the desired outcome, and the discriminating work is done by the preceding
  `expect(onFileChange).toHaveBeenCalledWith(file)` at `:208`. Not a ghost-loop defect.
- Several clean-state tests assert `expect(mockReset).toHaveBeenCalled()` alongside a DOM assertion.
  Mock-call assertions are implementation-coupled in general, but here they are paired with the
  user-visible DOM outcome and they do discriminate: dropping `reset()` fails them.

---

## 4. Ledger / receipt coherence

| Check | Result |
|---|---|
| Severe findings frozen and dispositioned | 4/4. `RISK-001`, `RELI-001`, `RESIL-001`, `R2-001` are ONE defect (`SEV-UPLOAD-TIMEOUT-COMMITTAL`) found independently by all four lenses, counted once, status `verified`. None disappeared; none lost its severity or its outcome. |
| Ledger arithmetic | `counts: total 24, severe 4, info 20`. Recounted by hand from the ledger body: 4 severe + (5 correctness + 4 tests-that-do-not-test + 2 observability + 9 doc-truth) = 4 + 20 = 24. `receipt.json:71-77`'s `info_fixed` list also enumerates exactly 20 ids. Coherent. |
| Lens sweeps | 4/4, matching tier High. The tier reasons are real: over 400 authored lines, the single `fetch` chokepoint, a JSONB extraction adjacent to `api_key`, and a build-time network fetch in the Dockerfile. |
| Refuter | NOT consumed, with a valid reason: all 4 severes are `deterministic`, so none was eligible for the refuter batch. `severe_inferential: 0` is consistent with that. |
| Correction transactions | 1/1 consumed, 1 permitted. Spent. |
| Scoped fix-delta validators | 1/1 consumed, 1 permitted, verdict `approve`, read-only enforced structurally (an agent type without Edit/Write). Spent. |
| Budget state | `NONE remaining` — consistent with this phase starting no new lens, refuter, correction or validation. |
| Snapshot: HEAD | `receipt.json:14` `base_head` = `03e847139c2c91d4b41a756277b524c15c42a267`; `git rev-parse HEAD` NOW is identical. |
| Snapshot: branch | `feat/web-source-upload-and-delete`, unchanged. |
| Snapshot: `status_porcelain_sha256` | `6d649886975959c56409c7edea8b2d033d14094df76d127268d36e4e8d1b90dc` in the receipt; recomputed NOW it is **byte-identical**. The tracked plus untracked file SET is exactly what the receipt recorded — nothing added, removed or renamed, and the coverage run left no new untracked path. |
| Snapshot: `tracked_diff_sha256` | receipt `e9f0f414...`; NOW `8aa08115162337066512af4f0c394cb64dee996770cdf090b43cd096b3100774`. **Mismatch — expected drift, verified benign below.** |
| `store_authority_disclaimer` honesty | TRUE, and not contradicted here. Verified: `<git-common-dir>/gentle-ai/` does not exist, and `reviews/` contains only `ledger.json` and `receipt.json` — no `transaction.json`, `policy.md`, `chain-bundle.json` or `gate-context.json`. **No CAS chain exists, so NO durable receipt reuse may be claimed from that file.** A future lifecycle gate must treat it as `missing`. This report asserts nothing to the contrary. |

### Drift confinement — two independent proofs

1. **Insertion arithmetic.** Receipt `tracked_diffstat`: 34 files, 2985 insertions, 387 deletions.
   Now: `34 files changed, 3060 insertions(+), 387 deletions(-)`. Delta = **+75 insertions, deletions
   unchanged**. `git diff --numstat -- docs/architecture/estado-actual.md` is now `488 113`; the
   receipt was written while that file stood at the user's own `413/113` (per `tasks.md:139` Phase 6
   took it to `483/113`, and the later §7 correction added 5 more). `488 - 413 = 75` — the entire
   insertion drift, with zero deletion drift, is accounted for by that one file.
2. **mtime ordering.** `reviews/receipt.json` mtime is `2026-08-12 16:50:24`. Of all 34 tracked
   modified files, exactly ONE has a later mtime: `docs/architecture/estado-actual.md` (`17:08:05`).
   Every other file is at or before `16:39:48` (`CreateSourceForm.tsx`, the correction's last touch).
   The untracked `tasks.md` is `17:03:47`.

**Conclusion: post-receipt drift is confined to `docs/architecture/estado-actual.md` (tracked) and
`openspec/changes/sources-debt-paydown/tasks.md` (untracked, inside the receipt's declared
`intended_untracked` scope). No other file changed after the receipt was written.** This is the
expected Phase 6 plus §7-correction drift, not tampering.

### Bookkeeping ambiguity (WARNING — nothing lost)

`RISK-002` denotes TWO different things across artifacts: in `ledger.json:50` it is the
401-renewal-path bound / stale-text finding, listed as **fixed** at `receipt.json:72`; in
`receipt.json:83` `still_deferred` it is the **25 MiB cap bounds compressed bytes only** deferral.
Both dispositions are individually correct and no finding disappeared, but the reused id makes "is
RISK-002 fixed or deferred?" unanswerable without reading both bodies. Recommend renaming the
deferred one (e.g. `RISK-002-CAP`) in a future lineage.

---

## 5. Task completion honesty

36/36 tasks are marked `[x]`. Spot-checks of the ones whose completion is not self-evident from a
test, each verified first-hand:

| Task | Claim | Verified |
|---|---|---|
| 1.7 | Always-present `<option value="">` with a varying label; `:8-16` docstring rewritten | TRUE — `SourceConfigFields.tsx:200-202`, docstring `:8-21` |
| 1.8 | Test-only: `toBeInTheDocument()` becomes `toHaveTextContent("Esta fuente esta siendo procesada...")` | TRUE — `SourcesPanel.test.tsx:274-276`, matching `DeleteConfirmDialog.tsx:103` |
| 3.3 | The index-4 pin keeps passing UNCHANGED; do NOT edit the "5th column" line | TRUE — the pin is at `test_list_sources_rls.py:443-449`, its "the 5th column MUST be the source id" comment (`:433`) is still true, and the new test is isolated in its own org/project so no count-based assertion moved |
| 3.4 | `s.config->>'error'` appended strictly AFTER `s.id::text`; only the `error` key selected | TRUE — `routers/sources.py:204-217` |
| 3.5 | `failure_code: str \| None = None` plus the closed set documented | TRUE — `schemas/sources.py:99`, doc `:70-76` |
| 3.6 | `PARSE_FAILURE_PREFIX` module constant, prefixed at the parse-failure site | TRUE — `ingest_document.py:75`, applied at `:228` |
| 3.8 | `failure_code?: string \| null` plus stale-text sites 5-6 | TRUE — `types/api.ts:219`, docs `:199-206` |
| 4.1 | Pin by revision plus sha256, used verbatim in 4.4 | TRUE — `Dockerfile:27-29` carries exactly `sha256:21106b6d7dab...dd08` and revision `5617a9f61b02...b181` |
| 4.4 | `from_file`/`from_pretrained` routing, `ENV KB_BGE_TOKENIZER_PATH`, `COPY --from=builder` | TRUE — `bge_token_counter.py:109-121`, `Dockerfile:1,27-29,32,64,80`, `worker_settings.py:386` |
| 6.6 | +70 lines, 0 deletions, `413/113` becomes `483/113` | Deletions are unchanged at 113, but the file now reads `488/113` — 5 further insertions from the later §7 correction, which is the drift documented in §4. Not a discrepancy in 6.6 itself. |

### 5.1 FINDING (escalation trigger) — estado-actual.md §7 merged-state test counts are FALSE

**Claim under test** (`docs/architecture/estado-actual.md:483-486`):

> "**1130 tests backend** en `dev` (merge `50b0dbfd`) y **1136 + 1 skipped** en el arbol de trabajo
> con `sources-debt-paydown` todavia sin commitear."

and (`:507-509`):

> "**Frontend**: 45 archivos de test Vitest — 426 tests en `dev` (merge `50b0dbfd`) y **435 + 2
> skipped** en el arbol de trabajo..."

**The working-tree half is TRUE.** I measured 1136 passed / 1 skipped and 435 passed / 2 skipped
myself, and the four coverage figures quoted at `:509-510` (86.22 / 82.11 / 86.25 / 87.60) match my
run exactly. Also verified TRUE: `:490-495` (the `KB_REQUIRE_INTEGRATION` gate description, against
`.gitlab/ci/test.yml:39-101`) and `:511-512` ("3 contratos KEPT", against my `lint-imports` run).

**The merged-state half is FALSE.** `dev`'s content equals HEAD's content — its parents are
`fa8f843` (== tag `v0.11.0`) and `03e8471` (this branch tip), per task 6.1 — so the merged-state count
is the count of HEAD **without** the uncommitted change. Deterministic derivation, no checkout needed:

*Backend* — tests added by the uncommitted change, counted from the diff:

- `git diff -- tests | grep -c "^+.*def test_"` = **11** added test functions, of which
  `test_failure_code_classifies_the_closed_set` is `@pytest.mark.parametrize`d with **11** cases
  (`test_list_sources_endpoint.py:419-450`), giving 10 plain + 11 parametrized = **21** test items
- plus the new untracked `tests/unit/test_ingest_document_use_case_logging.py` = **2**
- total added = **23**, so the verified current total gives **1136 - 23 = 1113**

*Frontend* — `git diff -- tests | grep -cE "^\+\s*it\("` = **50** added and
`grep -cE "^\-\s*it\("` = **0** removed, so **435 - 50 = 385**.

Both derivations agree exactly with the change's own recorded baselines: `tasks.md:99` ("baseline
1113 passed + 13 new") and `tasks.md:71` ("baseline 385+19"). The full chains close to the digit:
`1113 + 13 + 4 + 6 = 1136` and `385 + 19 + 14 + 8 + 9 = 435`.

**So `dev` is 1113 backend / 385 frontend, not 1130 / 426.** The figures `1130` and `426` are the
*pre-correction working-tree* totals — precisely the numbers `receipt.json:96` ("1136 ... baseline
1130, +6") and `receipt.json:101` ("435 passed ... baseline 426, +9") label as **"baseline"**, i.e.
the tree before the review correction. §7 attributed those to `dev`.

**Consequence of the mislabel**: §7 implies `sources-debt-paydown` contributes only 6 backend and 9
frontend tests, when it contributes 23 and 50. It understates the uncommitted change by 17 backend
and 41 frontend tests.

**Severity**: WARNING by this lineage's own precedent — every doc-truth finding here
(`R2-002` through `R2-010`) was classified `info`/WARNING/SUGGESTION, and this is the same class: a
written number reality does not support. Zero code impact; no effect on any spec requirement, gate or
test. **But it is a verified contradiction between an artifact and first-hand measurement, in a task
marked `[x]`, in the exact defect class this change's review history exists to stamp out — and the
launch contract makes any such contradiction terminal for this phase.** Hence `escalated` rather than
`approved`.

**Suggested minimal remedy (deliberately NOT applied here)**: change `1130` to `1113` and `426` to
`385` in those two sentences, leaving the working-tree figures as they are. Two numbers, one file.

### 5.2 Task 4.5 marking (WARNING — expected state)

`tasks.md:118` is marked `[x]` while its own body states
"**NOT PERFORMED — explicitly out of scope for this automated session per the launch instruction.**"
The qualification is present and unambiguous in prose, so this does not read as silently done: the
launch's stated finding condition ("marked `[x]` **without qualification**") is not met. It is still
worth flagging that the *checkbox* parses as complete to any tool or reader that scans marks rather
than prose. Recommend `[ ]` plus a `DEFERRED` tag, or a distinct marker.

The deferral is recorded consistently in four places, which is why it is expected state and not a new
finding: `tasks.md:118`, `receipt.json:82` (`still_deferred`), `ledger.json:85` (`info_deferred`), and
surfaced to users in `estado-actual.md` §9 per task 6.5.

---

## 6. Issues found

**BLOCKER**: none.

**CRITICAL**: none. The change's single CRITICAL (`SEV-UPLOAD-TIMEOUT-COMMITTAL`) is closed: all five
required limbs verified present at `CreateSourceForm.tsx:77-78, 137-139, 202`, the narrowed
`CreateSourceForm.test.tsx:625-644`, and the corrected `useUploadSource.ts:15-24`.

**WARNING**

1. **`estado-actual.md:483-486` and `:507-509` state false merged-state test counts** — 1130/426,
   truth 1113/385 (§5.1). This is the escalation trigger.
2. `RISK-002` id collision between `ledger.json:50` (fixed) and `receipt.json:83` (deferred) — §4.
3. Task 4.5's `[x]` checkbox versus its "NOT PERFORMED" body — §5.2.
4. `lib/api/client.ts` branch coverage 77.55% is below the 80 floor for that file in isolation; the
   global gate passes at 82.11%. Informational per the Strict TDD module: coverage never blocks.

**SUGGESTION**

1. **NEW, not previously recorded**: `client.ts:98-100 isTimeoutError` has ZERO real-implementation
   coverage — v8 reports line 99 uncovered. Every hook test mocks `@/lib/api/client` wholesale and
   re-implements `isTimeoutError` inside the mock factory (`useUploadSource.test.ts:50-51`, and the
   equivalent in `useDeleteSource.test.ts`), so the production one-liner is never executed. Replacing
   it with `return false` would break no test. No spec scenario depends on it — the
   timeout-invalidation refetch is a design-level `onError` refinement, not a spec scenario — and
   mocking `client.ts` in hook tests is this codebase's established pattern, so this is non-blocking.
   Cheapest fix if wanted: one direct unit test in `client.test.ts` asserting
   `isTimeoutError(new ApiTimeoutError(1))` is true and `isTimeoutError(new ApiError(500, "x"))` is false.
2. `chunking-bge-tokenizer` scenario 1 is PARTIAL: no automated test exercises the worker with
   outbound network blocked. Composed unit proofs plus the Dockerfile text are the current evidence.
3. `FIX-1` (`client.ts:275`, a body-read abort may yield generic copy) is recorded honestly as
   **UNVERIFIED — reasoned from control flow, never reproduced** at `receipt.json:136-140` and
   mirrored in `estado-actual.md` §9 as "NO VERIFICADO". Confirmed accurate. Deliberately NOT
   reproduced or fixed here, per instruction.
4. `FIX-2`, `FIX-3` and `FIX-4` are present and correctly classified as loose-not-false nits.
   `RESIL-104` is open and `RESIL-107` is partially closed (`UPLOAD_TIMEOUT_MS = 180_000` at
   `client.ts:61` closes the timeout half; the user-initiated cancel affordance is still missing) —
   both recorded.

---

## 7. Boundary confirmation

Verified at the end of this phase, after every gate had run:

```text
HEAD          = 03e847139c2c91d4b41a756277b524c15c42a267   (unchanged)
BRANCH        = feat/web-source-upload-and-delete          (unchanged)
STAGED_FILES  = 0                                          (nothing staged)
PORCELAIN_SHA = 6d649886975959c56409c7edea8b2d033d14094df76d127268d36e4e8d1b90dc
                (byte-identical to receipt.json:17)
REFLOG_TOP    = 03e8471 HEAD@{2026-08-12 09:52:03 -0300}: commit: style(backend): ...
                (no new reflog entry, so no commit, no checkout, no branch creation)
BRANCHES      = dev, docs/relevamiento-casos-de-uso-rag, feat/... (*), main   (no new branch)
```

No commit, no push, no `git add`/stage, no branch, no PR. No production code and no test file was
modified. The only file written by this phase is this report. No review, refuter, correction or
scoped-validation loop was started; the spent 1/1 correction and 1/1 scoped-validator budgets were not
touched.

---

## 8. Verdict

**FAIL / `escalated`** — 0 BLOCKER, 0 CRITICAL, 4 WARNING, 4 SUGGESTION.

Requirement coverage is complete (9/9 requirements implemented; 29/31 scenarios COMPLIANT, 1 PARTIAL,
1 DEFERRED and recorded). All nine gate figures reproduce exactly. The ledger is coherent and the
snapshot drift is proven confined. The single blocking item is a two-number documentation
contradiction in `docs/architecture/estado-actual.md` §7 (§5.1), which the launch contract makes
terminal. Fix those two numbers and this change is ready for the user's own commit.
