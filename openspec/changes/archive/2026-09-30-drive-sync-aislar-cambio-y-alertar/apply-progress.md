# Apply progress: drive-sync-aislar-cambio-y-alertar

Mode: Strict TDD. Delivery: single-pr, `size:exception` (user-approved).

## C1 — Vocabulary and migration (tasks 1.1-1.7) — DONE

Commit: `bcda782 feat(drive-sync): codigo change_isolated en el vocabulario y migracion f5a6b7c8d9e0`

Files:
- `apps/backend/src/mobeats_kb/application/services/drive_sync_events.py` — `change_isolated` after `too_large` (severity `error`, payload `{file_name, stage, error_class}`), `ISOLATION_DIAGNOSTICS` (design copy), `CONSECUTIVE_FAILURES_ALERT_THRESHOLD: Final[int] = 2`.
- `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260930_0001_f5a6b7c8d9e0_drive_sync_change_isolated.py` — new.
- `apps/backend/tests/unit/services/test_drive_sync_events.py` — rename to 26, severity, 20 file codes, new diagnostics test.
- `apps/backend/tests/integration/test_drive_sync_change_isolated_migration.py` — new (5 tests, `rls_owner_url`).
- `apps/backend/tests/integration/test_drive_sync_event_log_rls.py` — index equality + partial runs index + `seq DESC` file index; docstring 26; downgrade comment names `f5a6b7c8d9e0`.

CHECK name confirmed against a real server before writing the DROP: `drive_sync_file_events_code_check`
(RED run: `CheckViolationError ... violates check constraint "drive_sync_file_events_code_check"`, and
`test_the_code_check_keeps_its_generated_name` passed its name assertion via `pg_constraint`).

### TDD Cycle Evidence

| Task | RED | GREEN | REFACTOR |
|---|---|---|---|
| 1.1 / 1.2 | `BE tests/unit/services/test_drive_sync_events.py` -> 4 failed, 13 passed (tuple mismatch, `KeyError: 'change_isolated'`, file-code set, missing `ISOLATION_DIAGNOSTICS`) | 17 passed | ruff format joined the attribution copy on one line |
| 1.3 / 1.4 / 1.5 | `KB_REQUIRE_INTEGRATION=1 BE` new migration test + `test_drive_sync_event_log_rls.py` -> 4 failed, 3 errors (seed `CheckViolation`), 11 passed | 25 passed with `test_admin_grants_backfill_migration.py`, 0 skipped | fixture never asserts the downgrade outcome; each test does, so mutants FAIL instead of ERROR |
| 1.6 | n/a (keep green) | `test_admin_grants_backfill_migration.py` 7 passed (crosses the f5a6 downgrade as `rls_owner`) | - |

### Work Unit Evidence

| Field | Value |
|---|---|
| Focused command | `KB_REQUIRE_INTEGRATION=1 uv run --directory apps/backend pytest --no-cov -q tests/unit/services/test_drive_sync_events.py tests/integration/test_drive_sync_change_isolated_migration.py tests/integration/test_drive_sync_event_log_rls.py tests/integration/test_admin_grants_backfill_migration.py` |
| Result (after all mutations reverted) | `42 passed, 1 warning in 29.13s`, rc=0 |
| Extra consumer check | `tests/integration/test_drive_sync_event_log_listing.py` 24 passed (file index changed shape) |
| Static | `ruff check`, `ruff format --check` (5 files), `mypy` (2 src files) clean |
| Runtime harness | Dev Postgres was NOT running (only `mssql-db`). Equivalent exercised in testcontainers: `upgrade head` -> `downgrade e4f5a6b7c8d9` -> `upgrade head` as the non-superuser owner (`downgraded` fixture). Declared, not run on the dev DB |
| Rollback boundary | the migration file + the vocabulary entries, reverted together (CHECK parity) — one commit `bcda782` |

### Mutations (1.7 + CHECK tuple parity)

Backup with `cp` right before each mutant, hash verified; revert with `cp`, hash verified equal to base (`b857eb475e11`).

| Mutant | Applied (hash) | Result | Killed by |
|---|---|---|---|
| M1 downgrade DELETE removed (`deleted = 0`) | `30438497631e` | rc=1, 3 failed (`ADD CONSTRAINT ... CHECK` fails on the rows) | `test_the_downgrade_deletes_change_isolated_rows_as_the_non_superuser_owner` (+2 downgrade tests) |
| M2 `NO FORCE` removed | `f20805614eae` | rc=1, 3 failed (`InsufficientPrivilegeError: query would be affected by row-level security policy`) | same |
| M3 upgrade tuple without `change_isolated` | `96682e35c079` | rc=1, 3 failed + 3 errors | `test_the_code_check_keeps_its_generated_name`, `test_the_event_log_check_lists_exactly_the_python_vocabulary`, accept test |
| M4 downgrade tuple keeps `change_isolated` | `ed7a302386a2` | rc=1, 1 failed (restored CHECK != frozen 25 of `d3e4f5a6b7c8`) | delete test |
| M5 re-`FORCE` removed | `32d29ad06d55` | rc=1, 1 failed | `test_the_downgrade_restores_force_rls_on_the_event_log` |

All died of assertions (rc=1), none of collection errors (rc=2).

### Findings for later clusters

- **Cross-cluster reds left by C1, by design of the guards (not regressions):**
  `tests/unit/test_drive_sync_event_emission.py::test_the_file_name_scenarios_cover_exactly_the_file_event_codes`
  (fixed by C2 task 2.2) and frontend
  `driveSyncEventsWireContract.test.ts::test_drive_sync_event_codes_match_the_python_vocabulary_exactly`
  (fixed by C3 task 3.5). Both verified red after C1.
- **The new `seq DESC` in the file index weakens one existing test.** Mutant "drop `seq` from both
  `ORDER BY`" (`_MERGE_SCOPE`, `_ORDER_BY_KEYSET`) now SURVIVES
  `test_the_page_boundary_holds_when_the_filter_changes_the_plan` (whose docstring says it exists because
  that mutant survived without it). The mutant is still killed overall by
  `test_ties_across_collections_are_broken_by_seq_and_each_row_appears_once` and
  `test_the_branch_limit_cuts_inside_a_tie_and_the_walk_still_returns_each_row_once`. Docstrings in
  `test_drive_sync_event_log_listing.py` (~lines 285, 1110, 1149, 1467) still say the file index has
  NO `seq`: stale after `f5a6b7c8d9e0`. Not edited in C1; orchestrator decides.
- Process incident: an accidental `git stash` of the working changes was immediately restored with
  `git stash pop` (same `git diff --stat`, CRLF preserved) before anything else ran.

## C2 — Drain isolation, run summary, run health, worker alert (tasks 2.1-2.8) — DONE

Commits (on top of `bcda782`):
- `c164506 feat(drive-sync): aislar el cambio de archivo que falla en vez de abortar la corrida` — engine + 2.1/2.2.
- `9671441 feat(drive-sync): salud de las corridas de corpus en el puerto de la bitacora` — port, repository SQL, 4 doubles + port shape test, integration file.
- `3d2a47e feat(drive-sync): aislados en skipped y ERROR desde la segunda corrida fallida seguida` — worker + runtime harness test.
- `7dcbe63 test(drive-sync): el desempate por seq del listado vuelve a probarse sin un indice que ordene` — C1 handoff (listing test power + stale docstrings).

Files:
- `application/use_cases/sync_drive_corpus.py` — guarded `get_file` in `_drain_change` and `_attribute` in `_record_intention` (`except DriveCredentialError: raise` then `except DriveError`); `_on_own_fetch_failure`, `_on_attribution_failure`, `_hold` (WARNING `drive_sync_change_deferred`), `_isolate` (ERROR `drive_sync_change_isolated` with `str(error)` in the log only; event `message=ISOLATION_DIAGNOSTICS[stage]`, payload `stage`, `error_class`, `file_name` only at attribution), `_hold_undetermined` extracted verbatim from `_apply_removed_verdict` (D4); `SyncRunResult.isolated`, reset in `_open_run`.
- `ports/drive_sync_event_log_port.py` — `CorpusRunHealth` + abstract `corpus_run_health(*, org_id, collection_ids)` and `corpus_failure_streak(*, org_id, drive_id)`.
- `infrastructure/persistence/postgres/drive_sync_event_log_repository.py` — `_RUN_HEALTH_SCOPE_COLLECTIONS` / `_RUN_HEALTH_SCOPE_DRIVE` / `_RUN_HEALTH_BODY`, `_compose_run_health` (exactly one scope; empty set -> `ValueError`), both methods (GUC via `_tenant_connection`, no org predicate in the text, literal `kind = 'corpus'`).
- `infrastructure/workers/sync_drive.py` — `DriveSyncRuntime.failure_streak`, `_ProductionRuntime.failure_streak` (`None` when `_event_log_enabled()` is false, repository never built), `_alert_on_failure_streak` (own `try/except Exception` -> `logger.exception("drive_sync_failure_streak_unreadable ...")`; ERROR `drive_sync_consecutive_failures: org_id=... drive_id=... consecutive_failures=... failing_since=... last_error_code=...` at `>= CONSECUTIVE_FAILURES_ALERT_THRESHOLD`), called only in the corpus `except Exception` branch after `_record`; ok row `skipped=result.isolated`; `per_corpus[].isolated`.
- Tests: new `tests/unit/test_drive_sync_change_isolation.py` (13 named + `test_tombstoned_own_fetch_failure_is_ignored`, 19 cases), `tests/integration/test_drive_sync_run_health.py` (8 named + `test_run_health_refuses_an_empty_collection_set` + harness `test_the_worker_alert_fires_on_the_real_streak_of_two_failed_runs`); `test_drive_sync_worker.py` (7 new, `_FakeRuntime` gains `isolated`/`streak`/`streak_error`/`failure_streak`, per-corpus equality fixture gains `isolated: 0`); `test_drive_sync_event_emission.py` (`_scenario_change_isolated`); `test_drive_sync_event_log_port.py` (5 abstract methods, keyword-only reads, `CorpusRunHealth` fields); doubles `FakeEventLog`, `_RecordingEventLog` (records `health_calls`, returns `self.health`, default `()`), `_PoisonedEventLog`, `_RecordingLog` (records `health_reads`, returns `()`).

### TDD Cycle Evidence

| Task | RED | GREEN | REFACTOR |
|---|---|---|---|
| 2.1 / 2.2 / 2.3 | `BE tests/unit/test_drive_sync_change_isolation.py tests/unit/test_drive_sync_event_emission.py` -> 15 failed, 64 passed: the run ABORTED with `DriveNotFound` (10), `DriveUnavailable` (2), `DriveError` with Google body (2), `DriveAccessDenied` (1). Credential and non-Drive tests passed on RED by design (they pin behaviour the guard must not widen) | 163 passed (isolation + emission + `test_sync_drive_corpus.py` + state machine + shared-drive + ceiling) | ruff format wrapped `_hold`'s signature |
| 2.5 / 2.6 | `KB_REQUIRE_INTEGRATION=1 BE tests/unit/test_drive_sync_event_log_port.py tests/integration/test_drive_sync_run_health.py` -> collection `ImportError` (`CorpusRunHealth`, `_compose_run_health` did not exist) | 37 passed, 0 skipped | ruff format on port + repository |
| 2.4 / 2.7 | `BE tests/unit/test_drive_sync_worker.py` -> 5 failed, 32 passed (`skipped` 0 != 3; `ValueError` unpacking no alert; streak never read; no traceback; `_ProductionRuntime` has no `failure_streak`). `..._records_zero_skipped` and `..._never_read_after_an_ok_or_skipped_locked_run` passed on RED: pins, killed by W07/W03/W04 | 37 passed (after `per_corpus` fixture gained `isolated`) | - |

### Work Unit Evidence

| Field | Value |
|---|---|
| Focused command (final, after all mutations reverted) | `KB_REQUIRE_INTEGRATION=1 uv run --directory apps/backend pytest --no-cov -q` over 12 unit files (isolation, emission, `test_sync_drive_corpus`, state machine, shared-drive, ceiling, worker, port, endpoint, `test_ingest_drive_source`, `services/test_drive_sync_events`, settings) + 9 integration files (run_health, listing, rollback, sources_admin_subject_gate, events_api, suspension_lift_retrieval, status_endpoint, event_log_rls, change_isolated_migration) |
| Result | `347 passed, 10 warnings in 98.93s`, rc=0, 0 skipped |
| Static | `ruff check .` rc=0; `ruff format --check .` 460 files formatted; `mypy src` no issues (205 files); `lint-imports` 3 kept, 0 broken |
| Runtime harness | Dev DB not used. Equivalent on testcontainers: `test_the_worker_alert_fires_on_the_real_streak_of_two_failed_runs` seeds two failed corpus runs through the real sweep-role writer, calls `_alert_on_failure_streak` over the real `corpus_failure_streak`, reads back exactly one ERROR `drive_sync_consecutive_failures ... consecutive_failures=2 failing_since=<first run>` |
| Rollback boundary | `c164506` (engine; independent: the worker only reads `result.isolated`, which defaults to 0) / `9671441` (port+repo+doubles; revert with `3d2a47e`, which calls `corpus_failure_streak`) / `3d2a47e` (worker) / `7dcbe63` (tests only) |

### Sweep-role verdict (asked by the orchestrator)

`test_failure_streak_as_the_sweep_role_matches_the_api_reading` PASSED: the sweep role (`mobeats_drive_sync`) reads `drive_sync_runs` under the GUC that `PostgresDriveSyncEventLogRepository._tenant_connection` sets in every method (the "no GUC" note is about `_sweep_repository`, which is a different repository; the worker's streak read goes through `_event_log_repository()`, the same object `record_run` already uses). Result equals the API entry except `collection_ids == ()`, streak 2. No grant or RLS change.

### Mutations (2.8 + C1 handoff)

Harness `c2i_mutate.py`: `cp` backup immediately before each mutant, exact-match edit asserting one occurrence, sha256 checked changed, `cp` restore, sha256 checked equal to base (engine `a78553b89e55`, worker `0b3addf06902`, repository `862c6d780eaf`). All killed with rc=1 (assertion), none by collection error.

| Mutant | Result | Killed by |
|---|---|---|
| E01 fetch guard `except DriveError` -> `Exception` | 1 failed | `test_a_non_drive_error_in_a_change_still_aborts_the_drain[fetch]` |
| E02 attribution guard -> `Exception` | 1 failed | same `[attribution]` |
| E03 fetch credential not re-raised | 2 failed | `test_credential_error_in_either_stage_still_fails_the_run[fetch-*]` |
| E04 attribution credential not re-raised | 2 failed | same `[attribution-*]` |
| E05 D3 hold -> `_apply_removed_verdict` | 1 failed | `test_tracked_attribution_parent_not_found_is_undetermined_and_never_cuts` |
| E06 untracked fetch `DriveUnavailable` -> isolate | 1 failed | `test_untracked_unavailable_holds_the_cursor_without_isolating[fetch]` |
| E07 untracked attribution `DriveUnavailable` -> isolate | 1 failed | same `[attribution]` |
| E08 tracked own fetch isolates instead of verdict | 2 failed | 404 verdict + 403 `access_lost` tests |
| E09 tombstoned own fetch goes to verdict | 1 failed | `test_tombstoned_own_fetch_failure_is_ignored` |
| E10 tombstoned attribution held as undetermined | 1 failed | `test_tombstoned_attribution_failure_emits_tombstoned_skipped` |
| E11 `_isolate` holds the cursor | 1 failed | `test_untracked_own_fetch_failure_is_isolated_and_the_cursor_advances` |
| E12 isolation `message=str(error)` | 2 failed | `test_change_isolated_publishes_the_closed_diagnostic_never_the_drive_body[both]` |
| E13 `_isolated` not reset in `_open_run` | 1 failed | `test_isolated_count_resets_per_run` |
| E14 hold logs INFO instead of WARNING | 2 failed | unavailable tests (level asserted) |
| W01 threshold `>=` -> `>` | 1 failed | `test_consecutive_failures_log_fires_from_the_second_failed_run` |
| W02 threshold lowered to 1 | 1 failed | `test_consecutive_failures_log_stays_quiet_on_the_first_failure` |
| W03 alert also after ok | 1 failed | `test_the_streak_is_never_read_after_an_ok_or_skipped_locked_run[ok]` |
| W04 alert also after `skipped_locked` | 1 failed | same `[skipped_locked]` |
| W05 alert removed from failed branch | 1 failed | fires-from-second test |
| W06 ok row without `skipped=result.isolated` | 1 failed | `test_a_successful_corpus_run_records_isolated_changes_as_skipped` |
| W07 failed row `skipped` from a runtime counter | 1 failed | `test_a_failed_corpus_run_records_zero_skipped` |
| W08 streak read with the log disabled | 1 failed | `test_the_production_runtime_reads_no_streak_with_the_event_log_disabled` |
| W09 failed read aborts the tick (`except KeyError`) | 1 failed | `test_a_failing_streak_read_never_aborts_the_tick` |
| S01 streak `outcome <> 'ok'` (counts locked/deferred) | 1 failed | `test_run_health_ignores_skipped_locked_runs_in_the_streak` |
| S02 ok never resets | 1 of 2 failed | `test_run_health_resets_after_an_ok_run` |
| S03 last run includes locked/deferred | 1 failed | ignores-skipped-locked test (last_run_id) |
| S04 last run of any kind | 1 failed | `test_run_health_omits_drives_without_corpus_runs` |
| S05 scope not limited to the authorized collections | 1 of 2 failed | one-entry-per-drive / omits |
| L01 listing: drop `seq` from both `ORDER BY` — BEFORE the test fix | **survived** (1 passed) | reproduces the C1 finding |
| L01 same — AFTER | 1 failed | `test_the_page_boundary_holds_when_the_filter_changes_the_plan` |
| L02 listing: drop INNER `seq` only — BEFORE the second fix | **survived the whole listing file** (24 passed) | new finding: C1's `seq DESC` file index had also unpinned the inner tie-break |
| L02 same — AFTER | 1 failed | `test_the_branch_limit_cuts_inside_a_tie_and_the_walk_still_returns_each_row_once` (unordered pass) |
| L03 listing: drop OUTER `seq` only | 2 failed | ties-across-collections + branch-limit |
| L01b both, whole listing file, after | 3 failed | page-boundary + ties-across + branch-limit |

Not mutable in code: tenant scoping of the run-health read is RLS (migration); pinned by `test_run_health_is_tenant_scoped`, not mutated.

### Listing-test fix (C1 handoff)

`_NO_ORDERED_INDEX = {"enable_indexscan": "off", "enable_indexonlyscan": "off"}` as asyncpg `server_settings` of a dedicated app-role engine: the planner falls back to a bitmap heap scan (physical order = `seq` ascending within a batch), so only the query's `ORDER BY` orders ties. The page-boundary test asserts that premise from `EXPLAIN` (no `Index Scan`/`Index Only Scan` on `drive_sync_file_events`). The branch-limit test walks a second time through such a reader. Stale "file index has NO `seq`" docstrings rewritten in `test_the_page_boundary_holds_when_the_filter_changes_the_plan`, `test_ties_across_collections_are_broken_by_seq_and_each_row_appears_once`, `test_the_branch_limit_cuts_inside_a_tie_and_the_walk_still_returns_each_row_once`, `test_the_multi_collection_file_filter_never_seq_scans`. Listing file: 24 passed.

### Deviations and notes

- `drained` does not count an isolated change (`_isolate` returns through `False`, like `unattributed`); "MUST contar como drenado" is read as "the cursor passes it". Not asserted by any test; flag if the spec meant the counter.
- Tracked live file + attribution failure logs BOTH `drive_sync_removed_signal_undetermined` (shared `_hold_undetermined` body) and `drive_sync_change_deferred`. The tracked own-fetch path keeps the existing verdict (no `drive_sync_change_deferred`), as the matrix says "veredicto de baja vigente".
- Extra tests beyond the task list: `test_tombstoned_own_fetch_failure_is_ignored`, `test_run_health_refuses_an_empty_collection_set`, `test_the_worker_alert_fires_on_the_real_streak_of_two_failed_runs`, and the two port-shape tests. The 5th implementer of the port's abstract set (`test_the_event_log_port_declares_the_five_methods_of_the_contract`, renamed from `..._three_methods_...`) was not in the tasks list.
- Scratchpad files use prefix `c2i_` (a stale `c2_*` set from another change already existed there).

## C3 — API `run_health` + wire contract + frontend banner/card (tasks 3.1-3.6) — DONE

Commits (on top of `7dcbe63`):
- `9ab16c8 feat(drive-sync): run_health de las unidades autorizadas en la respuesta de la bitacora` — schema, router, endpoint tests.
- `33bcdb2 feat(drive-sync): aviso de corridas fallidas seguidas y ultima corrida desde run_health` — types, copy, table cell, page, frontend tests.

Files:
- `apps/backend/src/mobeats_kb/api/schemas/drive_sync_events.py` — `DriveSyncRunHealthOut` (`extra="forbid"`, `last_outcome: Literal["ok","failed"]`, `alerting`), `DriveSyncEventPageResponse.run_health`.
- `apps/backend/src/mobeats_kb/api/routers/drive_sync_events.py` — `_run_health_out` computes `alerting = consecutive_failures >= CONSECUTIVE_FAILURES_ALERT_THRESHOLD`; one `corpus_run_health(org_id=authorized.claims.org_id, collection_ids=authorized.collection_ids)` per request, independent of `before`/`file_id`/`unattributed`.
- `apps/backend/tests/unit/test_drive_sync_events_endpoint.py` — 4 named tests (alerting parametrized 0-3); `_make_client(collection_ids=...)`; the closed key-set test gains `run_health` and a non-empty entry for the count sweep.
- `apps/frontend/types/api.ts` — `"change_isolated"` in the union, `DriveSyncRunHealth`, `DriveSyncEventPage.run_health`.
- `apps/frontend/lib/driveSyncEventCopy.ts` — `change_isolated` design copy; 25 -> 26 in two comments.
- `apps/frontend/components/molecules/DriveSyncEventsTable.tsx` — collection cell for `change_isolated` says "Sin colección atribuida" (see Deviations).
- `apps/frontend/app/(app)/drive-sync-log/page.tsx` — banner `role="alert"` (`data-testid="drive-sync-run-health-alert"`, one `drive-sync-run-health-alert-line` per `alerting` entry), card from `mostRecentRun(run_health)` (max `last_run_at`), count only on first page + unfiltered + one collection, keyed on `last_run_id`. All derived in render from `query.data`; no effect, no `onSuccess`, no link/button. Module docstring's stale "derived from the newest event / declared deviation" paragraphs rewritten.
- Tests: `driveSyncEventsWireContract.test.ts` (+`pydanticFieldsFrom`/`tsInterfaceFieldsFrom`, entry AND page field sets), `DriveSyncEventsTable.test.tsx` (+1), `drive-sync-log-page.test.tsx` (`buildHealth`, `PAGE.run_health` non-alerting with `last_run_id` of its events; rewritten schedule test; 10 new), `useDriveSyncEvents.test.ts` (`run_health: []` x2). The three `test_drive_sync_log_drop*` tests inherit the non-alerting `PAGE` entry and stay green with their `queryByRole("alert")` absent assertion.

### TDD Cycle Evidence

| Task | RED | GREEN | REFACTOR |
|---|---|---|---|
| 3.1 / 3.2 | `BE tests/unit/test_drive_sync_events_endpoint.py` -> 8 failed, 16 passed (`KeyError: 'run_health'` x7, closed key set mismatch x1) | 24 passed | `ruff format` joined `make_claims(...)` on one line |
| 3.3 / 3.4 / 3.5 | `FE` 4 files -> 11 failed, 60 passed: vocabulary set (missing `change_isolated`, red since C1), run_health fields (no `DriveSyncRunHealthOut` parse / no TS interface), change_isolated copy, 8 page tests (no alert, header from `events[0]`, hidden under filter). `test_drive_sync_log_shows_no_alert_while_every_drive_is_healthy` passed on RED by design (pin; killed by F1) | 12 files, 127 passed | added `test_drive_sync_log_run_header_counts_the_events_of_the_run_it_shows` after F7 survived |
| 3.6 | see Mutations | - | - |

### Work Unit Evidence

| Field | Value |
|---|---|
| Backend focused | `uv run --directory apps/backend pytest --no-cov -q tests/unit/test_drive_sync_events_endpoint.py tests/unit/test_drive_sync_event_log_port.py` -> 52 passed, rc=0 |
| Backend integration (consumers of the response) | `KB_REQUIRE_INTEGRATION=1 ... tests/integration/test_drive_sync_events_api.py tests/integration/test_sources_admin_subject_gate.py tests/integration/test_drive_sync_run_health.py` -> 25 passed, 0 skipped, rc=0 (Docker 28.1.1) |
| Frontend focused (cwd `C:/...`, verbose) | 12 files reported assertions, 127 passed, rc=0: page, wire contract, table, table section, hook, schedule + guards token-ledger, text-field, token-contrast, no-light-mode-tokens, no-viewport-height-in-app-shell-pages, no-hardcoded-colors |
| Required greens | `test_drive_sync_event_codes_match_the_python_vocabulary_exactly`, `test_drive_sync_log_keeps_run_header_and_schedule_under_a_filter_without_the_count`, `test_change_isolated_copy_never_claims_the_file_is_outside_every_linked_folder`, the three `test_drive_sync_log_drop*` — all pass |
| Static | backend `ruff check` / `ruff format --check` (3 files) clean, `mypy` 2 src files clean, `lint-imports` 3 kept 0 broken; frontend `npm run typecheck` rc=0, `npm run lint` "No ESLint warnings or errors" |
| EOL | all touched files CRLF preserved; `git diff --stat` proportional (backend +237/-6, frontend +503/-56) |
| Runtime harness | `task dev` + `/drive-sync-log` NOT run (no dev stack in this session). Equivalent: the real endpoint over testcontainers (`test_drive_sync_events_api.py`) now executes `corpus_run_health` through the real repository on every request and stays green |
| Rollback boundary | `33bcdb2` (frontend, independent: reverting it leaves an extra unused response field) / `9ab16c8` (backend; reverting it without `33bcdb2` breaks the page's `run_health` read -> revert both) |

### Mutations (3.6 + extra guards)

`cp` backup immediately before each mutant, exact single-occurrence match asserted, sha256 checked changed, `cp` restore, sha256 checked equal to base (router `17b38578f0fe`, page `fffb15e7925a`, table `d06e890ed610`). All died with rc=1 of assertions (pytest) / failing tests with every file reporting (vitest: `files=2`, full `Tests` summary), none of collection or compile errors.

| Mutant | Result | Killed by |
|---|---|---|
| B1 router `>=` -> `>` | 2 failed | `test_run_health_alerting_follows_the_shared_threshold[2]`, `test_the_listing_carries_run_health_for_the_authorized_selection` |
| B2 router threshold -> literal `1` | 1 failed | `..._shared_threshold[1]` |
| B3 health reads `query.collection_id` (requested) | 1 failed | `test_run_health_reads_only_the_authorized_collections` |
| B4 `run_health=[]` in the bucket | 1 failed | `test_run_health_is_present_on_older_pages_file_filters_and_the_bucket` |
| F1 banner drops the `alerting` filter | 2 failed | `..._alert_renders_one_line_per_failing_drive`, `..._shows_no_alert_while_every_drive_is_healthy` |
| F2 card takes `run_health[0]` | 1 failed | `test_drive_sync_log_run_header_picks_the_most_recent_run_across_drives` |
| F3 card hidden on older page/filter/bucket (old rule) | 2 failed | `..._keeps_run_header_and_schedule_under_a_filter_without_the_count`, `..._run_header_count_only_on_the_first_unfiltered_page` |
| F4 count only on one collection (ignores page+filter) | 2 failed | same two |
| F4b count ignores filter/bucket | 2 failed | same two |
| F4c count ignores the page | 1 failed | `..._run_header_count_only_on_the_first_unfiltered_page` |
| F5 banner hidden in the bucket | 1 failed | `test_drive_sync_log_alert_stays_on_older_pages_filters_and_the_bucket` |
| F6 outcome label inverted | 2 failed | `..._comes_from_run_health_not_the_newest_event`, `..._picks_the_most_recent_run_across_drives` |
| F7 count keyed on `events[0].run_id` — BEFORE | **survived** (56 passed) | no test had a page whose newest event was from another run with one collection |
| F7 same — AFTER new test | 1 failed | `test_drive_sync_log_run_header_counts_the_events_of_the_run_it_shows` |
| F8 table cell: `change_isolated` falls to "Fuera de toda carpeta vinculada" | 1 failed | `test_change_isolated_copy_never_claims_the_file_is_outside_every_linked_folder` |

### Deviations and notes

- **Collection cell for `change_isolated`.** The design only changed `EVENT_COPY`, but the row's Collection cell rendered "Fuera de toda carpeta vinculada" for EVERY `collection_id: null` row — the exact claim the spec forbids for this code ("MUST NOT afirmar que el archivo está fuera de toda carpeta vinculada"). The cell now says "Sin colección atribuida" for `change_isolated` only; `unattributed`/`cursor_held`/`budget_starved` unchanged. The bucket toggle label is unchanged (design open question). New UI string not in the design: flag for review.
- `failing_since` is typed nullable; the banner omits the " desde {momento}" segment when it is `null` instead of inventing a moment (the server never sends `alerting: true` with `null`, since `n >= 2` implies a streak start).
- Tests added beyond the task list: `test_drive_sync_log_shows_no_alert_while_every_drive_is_healthy`, `test_drive_sync_log_run_header_count_only_on_the_first_unfiltered_page` (older page + bucket axes of the count rule), `test_drive_sync_log_run_header_counts_the_events_of_the_run_it_shows` (D9, kills F7). None cited by the spec yet.
- The wire-contract test also pins `DriveSyncEventPage` vs `DriveSyncEventPageResponse` field sets (not only the entry).
- Direct `npx eslint` on the two page/hook test files reports 2 pre-existing `no-restricted-imports` errors on `@/lib/api/client` imports (lines not touched); `npm run lint` (the gate) is clean.
- Scratchpad files use prefix `c3x_`.

## C4 — `bootstrap_admin` floor-on-flip + audit, shared `admin_role_audit` (tasks 4.1-4.5) — DONE

Commits: `45302c3` refactor(users): shared module + router swap (4.1-4.2); `c09019f` fix(bootstrap-admin): floor/audit only on an `is_admin` flip + ops doc (4.3-4.4). Mutation (4.5) left no code change.

Files: new `apps/backend/src/mobeats_kb/application/services/admin_role_audit.py` (`_app_clock`, `revocation_floor`, `log_admin_role_change`, `AdminRoleChangeVia`, `actor_id or "none"`); `api/routers/users.py` imports it, local copies and the now-unused `logging/math/time/Callable/UTC/datetime` imports deleted; `scripts/bootstrap_admin.py`; `tests/unit/services/test_admin_role_audit.py` (new); `tests/integration/test_bootstrap_admin_cli.py` (+4 tests); `tests/integration/test_users_admin_role.py` (monkeypatch target `users_router._app_clock` -> `admin_role_audit._app_clock`, the only patch of a moved name in `tests/`); `docs/setup/auth-access.md` (it said the CLI does NOT emit the line).

### TDD Cycle Evidence

| Task | RED | GREEN | REFACTOR |
|---|---|---|---|
| 4.1 | `test_admin_role_audit.py` collection `ImportError` (module absent; new-module RED) | 3 passed after 4.2 | capture moved from fixture into the test body (see notes) |
| 4.2 | (GREEN of 4.1) | unit 3 passed; `test_users_admin_role.py` 21 passed incl. `test_admin_role_change_emits_one_audit_line_after_commit` (unchanged) and `test_put_admin_role_floor_is_the_next_whole_second` (patch target moved) | ruff/format/mypy src/lint-imports clean |
| 4.3 | 2 failed of assertions: promote (`floor == 2020-01-01`, not moved), create (`0 == 1` audit lines). The two negative tests pass on the old code by construction (it wrote neither floor nor line) — their teeth are M1/M4 below | — | — |
| 4.4 | (GREEN of 4.3) | `test_bootstrap_admin_cli.py` 9 passed as `rls_owner_url` | none needed |
| 4.5 | mutation table below | 9/9 killed | — |

### Work Unit Evidence

| Unit | Focused tests | Runtime evidence | Rollback |
|---|---|---|---|
| C4 | `KB_REQUIRE_INTEGRATION=1`: unit `test_admin_role_audit.py` 3 passed; `test_bootstrap_admin_cli.py` 9 passed; `test_users_admin_role.py` 21 passed; other CLI callers `test_dsn_special_characters.py` + `test_reset_dev_guards.py` + `test_identity_provisioning.py::test_bootstrap_admin_can_reach_admin_config_screen` 40 passed | The 4 new tests run the REAL script as a subprocess against real Postgres as the non-superuser owner, reading the subprocess stdout (production root handler). The task's harness (`bootstrap_admin.py` twice against the dev DB) was NOT run: it would promote a real person in a shared environment, which needs the user's go-ahead | revert `c09019f` then `45302c3` |

Static (backend, whole tree): `ruff check .` 0, `ruff format --check .` 462 formatted, `mypy src` 206 files clean, `lint-imports` 3 kept. `mypy scripts/bootstrap_admin.py` reports 2 pre-existing `reconfigure` union-attr errors plus untyped-import notices; scripts are outside the `mypy src` gate.

### Mutations (4.5, mandatory — auth boundary)

Harness `c4b_mutate.py`: `cp` backup right before each mutant, single-occurrence match asserted, sha256 changed after applying, focused set (unit + bootstrap integration, `KB_REQUIRE_INTEGRATION=1`), `cp` restore, sha256 equal to base; final `sha256sum -c` OK for both files. Every kill is rc=1 with `AssertionError`, none of collection.

| Mutant | Result | Killed by |
|---|---|---|
| M1 floor on every row change (`CASE WHEN true`) | 1 failed | `..._residual_subarea_cleanup_neither_moves_the_floor_nor_audits` |
| M2 floor never (`THEN tokens_valid_from`) | 2 failed | `..._promoting_an_active_member_...`, `..._creating_the_first_admin_...` |
| M3 floor drops the `+1` | 3 failed | both `test_revocation_floor_is_the_next_whole_second` params, `..._promoting_an_active_member_...` |
| M4 audit not gated on `floor_written` | 2 failed | `..._rerun_on_an_admin_...`, `..._residual_subarea_cleanup_...` |
| M5 `via="post_users"` | 2 failed | promote, create |
| M6a formatter prints `actor_id` without `or "none"` | 3 failed | unit `test_audit_line_renders_absent_none_and_bootstrap_cli`, promote, create |
| M6b script fabricates `actor_id=user_id` | 2 failed | promote, create |
| M7 `configure_logging()` removed from `main()` | 2 failed | promote, create |
| M8 audit `.info` -> `.debug` | 3 failed | unit, promote, create |

### Deviations and notes

- **Fixture-time `configure_logging` is blind (measured again).** The first unit version configured logging in a fixture: the positive control passed in setup and the call phase saw `[]`. Same gotcha `test_users_admin_role.py::_Audit` documents; configuring now happens inside the test body.
- **`floor_written` via `RETURNING (tokens_valid_from = $2)` has one theoretical false positive**, kept because the design prescribes it: an Admin with a residual Sub-area whose floor equals THIS run's floor to the second (promoted by `PUT` in the same wall-clock second) would log a spurious line. The before-state is already read under `FOR UPDATE`, so `existing.is_admin is not True` would be exact; flag for review, not changed.
- `configure_logging()` is called with no level, as the design says: the CLI logs at `INFO` and ignores `LOG_LEVEL`. Documented in `auth-access.md`.
- ruff `--fix` and Python's default `open()` (cp1252 on Windows) are both hazards here: `ruff check --fix` rewrote `users.py` to LF (restored to CRLF; index is LF with `autocrlf=true`, so the commit diff is unaffected), and edits are done with `encoding="utf-8", newline=""`.
- Scratchpad files use prefix `c4b_`.

## Correction RESILIENCE-001 — an indefinitely held cursor alerts (single bounded correction transaction) — DONE

Finding (corroborated by the refuter): a cursor held indefinitely (tracked attribution permanent failure -> undetermined+hold; untracked persistent `DriveUnavailable` -> hold; tracked own-fetch bare `DriveError` -> `_apply_removed_verdict` -> `_hold_undetermined`) records `ok` runs forever, so `run_health` never alerted and the card said "correcta". User decision: make the hold VISIBLE; the dispatch starvation during a hold (pre-existing) is declared debt, NOT fixed.

Fix delta for the scoped validator: `c09019f..16b98fa` (two commits) plus the untracked delta specs under `openspec/changes/drive-sync-aislar-cambio-y-alertar/specs/{api-endpoints,drive-sync,drive-sync-event-log}/spec.md`.

### Work units

| WU | Commit | Scope | Rollback boundary |
|---|---|---|---|
| R1 backend | `d84bb3b` fix(drive-sync): el cursor retenido indefinidamente alerta en run_health y en el log del worker | `CorpusRunHealth.held_runs/cursor_held_since`; `CURSOR_HELD_ALERT_RUNS = 4`; `_RUN_HEALTH_BODY` gains a tenant-named `LEFT JOIN LATERAL` over `drive_sync_cursor` + a held count; schema/router `held_runs`, `cursor_held_since`, `failures_alerting`, `held_alerting`, `alerting = OR`; worker `_read_health` (shared swallow-and-log) + `_alert_on_held_cursor` after the ok row | `git revert d84bb3b` (no migration, no grant, no policy) |
| R2 frontend | `16b98fa` fix(drive-sync-log): aviso de cursor retenido y ultima corrida que no se declara correcta a secas | `types/api.ts` fields; banner renders the failures line on `failures_alerting` and the held line on `held_alerting`; card "correcta, con el cursor retenido" | `git revert 16b98fa` (independent of R1 only if R1 is also reverted: the TS type mirrors R1's schema, pinned by the wire contract) |
| R3 specs | not committed (change dir is untracked) | the three delta specs | edit revert |

### TDD Cycle Evidence

| Unit | RED | GREEN | REFACTOR |
|---|---|---|---|
| R1 | `pytest tests/unit/test_drive_sync_worker.py tests/unit/test_drive_sync_event_log_port.py` -> **11 failed, 59 passed** (TypeError on `held_runs`, missing `_alert_on_held_cursor`); endpoint file collection ImportError on `CURSOR_HELD_ALERT_RUNS` | 3 unit files **99 passed**; integration `test_drive_sync_run_health.py` **16 passed / 0 skipped** (`KB_REQUIRE_INTEGRATION=1`) | `_read_health` extracted, `_alert_on_failure_streak` reuses it; one existing assertion scoped to the failed drive (the ok drive now reads health too) |
| R2 | vitest page + wire -> **4 failed, 50 passed** | 3 files **65 passed** | none |

Integration tests were authored before the SQL but first executed after it; their RED is established by mutants M7-M11 below (each kills with rc 1).

### Focused commands and exact results (final code)

- `uv run pytest -q --no-cov -p no:randomly` over the 9 `tests/unit/*drive_sync*` / `*sync_drive*` files -> **236 passed**.
- `KB_REQUIRE_INTEGRATION=1 uv run pytest -q --no-cov tests/integration/test_drive_sync_run_health.py` -> **16 passed, 0 skipped**.
- `uv run ruff check src tests` -> clean; `uv run ruff format --check src tests` -> 454 already formatted; `uv run mypy src` -> no issues in 206 files; `uv run lint-imports` -> 3 kept, 0 broken.
- vitest (`--maxWorkers=2`, JSON reporter) over the page test, wire contract, `useDriveSyncEvents`, and the five cross-cutting guards (`text-field`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `token-contrast`, `token-ledger`) -> **8 files, 8 with assertions, 108 passed, 0 failed**.
- `npx tsc --noEmit -p .` -> 0; `npm run lint` (`next lint`) -> no warnings or errors.
- NOT run: full backend suite, full frontend suite (gates phase).

### Mutations (backup copy immediately before each, hash verified mutated and restored)

| Mutant | Result | Killed by |
|---|---|---|
| M1 `CURSOR_HELD_ALERT_RUNS` 4 -> 5 | KILLED rc1, 6 failed | endpoint either-cause params, worker fires-at-4 |
| M2 router `held_runs >=` -> `>` | KILLED rc1, 3 failed | `...either_cause...[four-held-alerts-alone]`, `[held-alerts-with-a-streak-below-its-threshold]`, `[both-causes]` |
| M3 router `alerting` OR -> AND | KILLED rc1, 6 failed | `test_the_listing_carries_run_health_...`, `..._follows_the_shared_threshold[2,3]`, either-cause |
| M4 worker guard `<` -> `<=` (i.e. `>=` -> `>`) | KILLED rc1 | `test_held_cursor_log_fires_after_an_ok_run_at_four_held_runs` |
| M5 worker threshold guard dropped | KILLED rc1 | `test_held_cursor_log_stays_quiet_at_three_held_runs` |
| M6 worker ok-run call dropped | KILLED rc1, 4 failed | fires-at-4, quiet-at-3, never-after-ok, read-failure-after-ok |
| M7 SQL `started_at >` -> `>=` | KILLED rc1 | `test_held_runs_reset_when_a_run_advances_the_cursor` |
| M8 SQL comparison dropped | KILLED rc1, 3 failed | count-only-ok, reset, zero-without-cursor |
| M9 SQL `outcome = 'ok'` dropped | KILLED rc1, 2 failed | count-only-ok, sweep-matches-api |
| M10 SQL `kind = 'corpus'` dropped in the held count | KILLED rc1, 2 failed | count-only-ok, partial-index plan |
| M11 SQL cursor org predicate dropped | first run SURVIVED (rc0): the test passed by heap order; test strengthened (other org's cursor inserted first + direct one-row assertion on the composed SQL as the sweep role) -> KILLED rc1 | `test_held_runs_read_the_own_org_cursor_for_both_roles` |
| F1 held line on `alerting` | KILLED rc1 (1/1 file with assertions) | `..._alerts_consecutive_failures_with_role_alert`, `..._shows_no_held_line_below_the_server_threshold` |
| F2 failures line on `alerting` | KILLED rc1 | `test_drive_sync_log_alerts_a_held_cursor_with_its_own_line` |
| F3 card held on `held_runs > 0` | KILLED rc1 | `..._run_header_stays_plainly_correct_below_the_held_threshold` |
| F4 card held branch dropped | KILLED rc1 | `..._run_header_does_not_call_a_held_run_plainly_correct` |

### Contradictions with the brief (with evidence)

1. **The sweep role does NOT read the cursor under the GUC alone.** `drive_sync_read_cursors` (migration `20260916_0001`) is `FOR SELECT TO mobeats_drive_sync USING (true)`, permissive, OR'd with `tenant_isolation_drive_sync_cursor`. Measured: M11 (org predicate dropped) returns two rows for a `drive_id` shared by two orgs. The cursor lateral therefore names the tenant with the same GUC expression the tenant policy uses (`org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid`); no parameter, no grant/policy change.
2. **The screen cannot apply "held_runs >= threshold" without a number of its own**, which the existing spec forbids (D8: "la pantalla nunca escribe un número propio"), and with `alerting = OR` the unchanged failures line would render "0 corridas fallidas seguidas" for a held-only entry. Resolution: two extra server-computed booleans, `failures_alerting` and `held_alerting`; `alerting` stays their OR. The screen reads the causes, never the thresholds.
3. **`last_drained_at` is NULL for a cursor that never drained** (the initial sync inserts it without the column), so a hold from the very first corpus run would read as `held_runs = 0` forever under the literal definition. Counted from `COALESCE(last_drained_at, created_at)`; `cursor_held_since` reports the same instant.
4. **Mixed clocks.** `started_at` is the worker's `datetime.now(UTC)` (the adapter's `COALESCE(:started_at, now())` never falls back because the worker always passes it) and `last_drained_at` is the server's `now()` inside `advance_cursor`. The ordering holds when clocks agree (started_at < drain < finished_at). If the worker clock LEADS the DB by more than the drain duration, the advancing run counts as held: bias of at most +1, absorbed by the threshold of 4; a LAGGING worker clock can only undercount. Declared in the drive-sync delta, not fixed.
5. **The spec said the streak MUST NOT be read after an ok run.** Now it is read (for the held cursor) and still never logged; the parametrized test was renamed to `test_the_streak_is_never_read_after_a_skipped_locked_or_cancelled_run` and the ok case moved to `test_consecutive_failures_log_never_fires_after_an_ok_run`. `design.md:203` and `tasks.md` 2.4 still cite the retired name (history, not edited).

### Residual (declared, not fixed)

Dispatch starvation of later feed files during a hold (`_route_tracked_file` re-marks `pending` with `last_seen_at = now()`, `ORDER BY last_seen_at LIMIT budget`) — pre-existing, now declared in `drive-sync` next to the isolation requirement. Scratchpad prefix `fx_`.
