# Tasks: Isolate poisoned Drive changes and alert on consecutive failed runs

Lane **Grande**. Strict TDD: every unit is RED (named test fails for the right reason) -> GREEN -> refactor.
Over the 530-word skill budget on purpose: the brief requires names, commands and rollback per unit.

Conventions for every command below:
- `BE` = `uv run --directory apps/backend pytest --no-cov -q`; integration adds `KB_REQUIRE_INTEGRATION=1`
  (a skip is a failure). Docker daemon verified with `docker version` before any `tests/integration` run.
- `FE` = `npm --prefix apps/frontend exec vitest run`.
- Never pipe a runner (`${PIPESTATUS[0]}` or redirect to a file). Mutations: `cp` backup taken right before
  each round, hash-verified before mutating and after reverting; confirm the mutant applied and died of an
  assertion, not of a collection error.

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~2,800-3,300 authored (production ~1,000, tests ~2,000) |
| 400-line budget risk | High |
| Chained PRs recommended | No (user prefers one MR) |
| Suggested split | Single PR; four apply clusters with an orchestrator checkpoint between each |
| Delivery strategy | single-pr |
| Chain strategy | size-exception |

Decision needed before apply: Yes
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

`single-pr` over budget: the orchestrator MUST record `size:exception` before apply.

### Suggested Work Units (apply batches)

| Unit | Goal | Depends on | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| C1 | Vocabulary 26 codes + migration `f5a6b7c8d9e0` | - | `BE tests/unit/services/test_drive_sync_events.py` + integration `test_drive_sync_change_isolated_migration.py test_drive_sync_event_log_rls.py test_admin_grants_backfill_migration.py` | `alembic upgrade head` then `downgrade e4f5a6b7c8d9` then `upgrade head` on the dev DB | migration file + vocabulary entries; revert both together (CHECK parity) |
| C2 | Drain isolation, `skipped=isolated`, `run_health` port/SQL, worker streak log | C1 (code + partial index) | `BE tests/unit/test_drive_sync_change_isolation.py tests/unit/test_drive_sync_worker.py tests/unit/test_drive_sync_event_emission.py` + integration `test_drive_sync_run_health.py` | seed two failed corpus runs, run one worker tick, read the ERROR line | `sync_drive_corpus.py`, port, repository, `workers/sync_drive.py`, 4 doubles |
| C3 | API `run_health` + wire contract + frontend banner/card | C2 (port, `CorpusRunHealth`, threshold) | `BE tests/unit/test_drive_sync_events_endpoint.py`; `FE tests/unit/app/drive-sync-log-page.test.tsx tests/unit/lib/driveSyncEventsWireContract.test.ts tests/unit/components/DriveSyncEventsTable.test.tsx tests/unit/lib/api/useDriveSyncEvents.test.ts` | `task dev`, open `/drive-sync-log` with two seeded failed runs | schema + router field; frontend page/types/copy |
| C4 | `bootstrap_admin` floor-on-flip + audit, shared `admin_role_audit` | none (independent) | `BE tests/unit/services/test_admin_role_audit.py` + integration `test_bootstrap_admin_cli.py test_users_admin_role.py` | `uv run python scripts/bootstrap_admin.py --email <seeded member>` twice against dev DB | new module + `users.py` import swap + script |
| G | Gates, full suites once, citation sweep | C1-C4 | see Phase 5 | N/A (gates are the harness) | none (no code) |

Order is sequential C1 -> C2 -> C3. C4 touches no drive-sync file and could run in parallel only in an
isolated worktree (`9_parallel_writers`); recommended default is sequential after C3, single writer.

## Phase 1 (C1): Vocabulary and migration

- [x] 1.1 RED `tests/unit/services/test_drive_sync_events.py`: rename to `test_event_vocabulary_is_the_twenty_six_codes_of_the_spec_by_family` (severity table gains `change_isolated: error`, family "Fallo terminal"); `test_exactly_the_file_event_codes_declare_file_name` set gains it (20); add `test_the_isolation_diagnostics_cover_exactly_their_two_stages`.
- [x] 1.2 GREEN `application/services/drive_sync_events.py`: add `change_isolated` after `too_large`, severity, payload keys `frozenset({"file_name","stage","error_class"})`, `ISOLATION_DIAGNOSTICS` (design copy, closed), `CONSECUTIVE_FAILURES_ALERT_THRESHOLD = 2` (owner decided here, see Contradictions).
- [x] 1.3 RED new `tests/integration/test_drive_sync_change_isolated_migration.py` (`rls_owner_url`): `test_the_event_log_accepts_change_isolated_after_the_upgrade`, `test_the_downgrade_deletes_change_isolated_rows_as_the_non_superuser_owner` (also asserts the restored CHECK is exactly the frozen 25 codes), `test_the_downgrade_restores_force_rls_on_the_event_log`, `test_the_downgrade_restores_the_file_index_and_drops_the_runs_index`, `test_the_code_check_keeps_its_generated_name`.
- [x] 1.4 RED `tests/integration/test_drive_sync_event_log_rls.py`: `test_the_event_log_carries_exactly_the_declared_indexes` gains `ix_drive_sync_runs_corpus_health` (asserts `WHERE (kind = 'corpus'::text)`) and file index `(org_id, file_id, occurred_at DESC, seq DESC)`; CHECK docstring 25 -> 26; downgrade comment names `f5a6b7c8d9e0`. `test_the_event_log_check_lists_exactly_the_python_vocabulary` stays unchanged.
- [x] 1.5 GREEN `versions/20260930_0001_f5a6b7c8d9e0_drive_sync_change_isolated.py`: frozen 26/25 tuples (no import), CHECK DROP/ADD without `IF EXISTS`, index replace, partial runs index; downgrade in reverse with `_without_rls` (`NO FORCE`, `SET LOCAL row_security = off`, `_require_rls_guard`), logged DELETE count, `FORCE` again, 25-code CHECK.
- [x] 1.6 Keep green `test_admin_grants_backfill_migration.py` (now crosses the f5a6 downgrade).
- [x] 1.7 Mutation (mandatory): remove the downgrade DELETE; remove the `NO FORCE`. Both must turn 1.3's delete test red.

## Phase 2 (C2): Drain isolation, run summary, run health, worker alert

- [x] 2.1 RED new `tests/unit/test_drive_sync_change_isolation.py`: `test_untracked_own_fetch_failure_is_isolated_and_the_cursor_advances`, `test_untracked_attribution_failure_is_isolated_with_its_file_name`, `test_untracked_unavailable_holds_the_cursor_without_isolating`, `test_tracked_own_fetch_not_found_goes_through_the_removal_verdict`, `test_tracked_own_fetch_access_denied_records_access_lost`, `test_tracked_attribution_parent_not_found_is_undetermined_and_never_cuts`, `test_tombstoned_attribution_failure_emits_tombstoned_skipped`, `test_credential_error_in_either_stage_still_fails_the_run` (parametrized), `test_a_non_drive_error_in_a_change_still_aborts_the_drain`, `test_removed_signal_reattribution_failure_is_undetermined`, `test_change_isolated_publishes_the_closed_diagnostic_never_the_drive_body`, `test_isolated_changes_do_not_block_dispatch`, `test_isolated_count_resets_per_run`.
- [x] 2.2 RED `tests/unit/test_drive_sync_event_emission.py`: `_FILE_EVENT_SCENARIOS` gains `change_isolated` (attribution stage) for `test_every_file_event_carries_the_file_name_it_had_when_emitted`.
- [x] 2.3 GREEN `application/use_cases/sync_drive_corpus.py`: `except DriveError` at `get_file` in `_drain_change` and `_attribute` in `_record_intention` only; `_hold_undetermined` extracted from `_apply_removed_verdict`; `_isolate`; `SyncRunResult.isolated` reset in `_open_run`; `per_corpus["isolated"]`.
- [x] 2.4 RED `tests/unit/test_drive_sync_worker.py` (`_FakeRuntime.failure_streak`): `test_a_successful_corpus_run_records_isolated_changes_as_skipped`, `test_a_failed_corpus_run_records_zero_skipped`, `test_consecutive_failures_log_fires_from_the_second_failed_run`, `test_consecutive_failures_log_stays_quiet_on_the_first_failure`, `test_the_streak_is_never_read_after_an_ok_or_skipped_locked_run`, `test_a_failing_streak_read_never_aborts_the_tick`, `test_the_production_runtime_reads_no_streak_with_the_event_log_disabled` (`_ProductionRuntime` with the flag off returns `None` and never builds the log repository; worker logs nothing).
- [x] 2.5 RED new `tests/integration/test_drive_sync_run_health.py`: `test_run_health_counts_failed_runs_since_the_latest_ok`, `test_run_health_ignores_skipped_locked_runs_in_the_streak`, `test_run_health_resets_after_an_ok_run`, `test_run_health_is_one_entry_per_drive_with_its_collections`, `test_run_health_omits_drives_without_corpus_runs`, `test_run_health_is_tenant_scoped`, `test_run_health_query_uses_the_partial_corpus_index`, `test_failure_streak_as_the_sweep_role_matches_the_api_reading`.
- [x] 2.6 GREEN `ports/drive_sync_event_log_port.py` (`CorpusRunHealth`, 2 abstract methods, empty set -> `ValueError`); `drive_sync_event_log_repository.py` composed SQL; doubles gain both methods: `tests/support/drive_sync_doubles.py::FakeEventLog`, `test_drive_sync_events_endpoint.py::_RecordingEventLog`, `test_drive_sync_event_rollback.py::_PoisonedEventLog`, `test_sources_admin_subject_gate.py::_RecordingLog`.
- [x] 2.7 GREEN `infrastructure/workers/sync_drive.py`: `DriveSyncRuntime.failure_streak`, `skipped=result.isolated` on ok, `_alert_on_failure_streak` only in the corpus `except Exception` branch after `_record`.
- [x] 2.8 Mutation (mandatory): `except DriveError` -> `Exception`; D3 hold -> `_apply_removed_verdict`; untracked `DriveUnavailable` -> isolate; threshold `>=` -> `>`; streak SQL counting `skipped_locked`/`deferred`; alert call moved into the ok and `skipped_locked` branches. Each must turn its named test red.

## Phase 3 (C3): API and frontend

- [x] 3.1 RED `tests/unit/test_drive_sync_events_endpoint.py`: `test_the_listing_carries_run_health_for_the_authorized_selection`, `test_run_health_is_present_on_older_pages_file_filters_and_the_bucket`, `test_run_health_alerting_follows_the_shared_threshold`, `test_run_health_reads_only_the_authorized_collections` (recording double asserts the ids passed equal `authorized.collection_ids`).
- [x] 3.2 GREEN `api/schemas/...DriveSyncRunHealthOut` (`extra="forbid"`, `alerting`), `DriveSyncEventPageResponse.run_health`, `api/routers/drive_sync_events.py` one extra read.
- [x] 3.3 RED frontend: `driveSyncEventsWireContract.test.ts::test_drive_sync_run_health_fields_match_the_python_schema`; `DriveSyncEventsTable.test.tsx::test_change_isolated_copy_never_claims_the_file_is_outside_every_linked_folder`; `drive-sync-log-page.test.tsx`: `test_drive_sync_log_alerts_consecutive_failures_with_role_alert`, `test_drive_sync_log_alert_renders_one_line_per_failing_drive`, `test_drive_sync_log_alert_stays_on_older_pages_filters_and_the_bucket`, `test_drive_sync_log_run_header_comes_from_run_health_not_the_newest_event`, `test_drive_sync_log_run_header_picks_the_most_recent_run_across_drives`, `test_drive_sync_log_hides_the_run_header_without_run_health`, and rewrite `test_drive_sync_log_shows_the_schedule_even_without_the_run_header` as `test_drive_sync_log_keeps_run_header_and_schedule_under_a_filter_without_the_count`.
- [x] 3.4 Fixtures: `PAGE` gains `run_health` with `last_run_id` matching its events (keeps `test_drive_sync_log_renders_a_single_events_table_with_a_run_header` and `test_drive_sync_log_run_header_counts_page_events_only_for_a_single_collection` green); the three `test_drive_sync_log_drop*` tests get non-alerting entries (no `alert` role beside the `status` notice); `useDriveSyncEvents.test.ts` fixtures gain `run_health: []`; `test_drive_sync_log_says_nothing_about_the_schedule_without_a_response` GIVEN wording only.
- [x] 3.5 GREEN `types/api.ts` (`DriveSyncRunHealth`, `run_health`, `"change_isolated"`), `lib/driveSyncEventCopy.ts` (design copy), `app/.../drive-sync-log/page.tsx` banner + card derived in render (no effect, no `onSuccess`, no link/button).
- [x] 3.6 Mutation (mandatory): handler passes requested ids instead of `authorized.collection_ids`; banner drops the `alerting` filter; card takes `run_health[0]` instead of max `last_run_at`.

## Phase 4 (C4): bootstrap_admin

- [x] 4.1 RED new `tests/unit/services/test_admin_role_audit.py`: `test_revocation_floor_is_the_next_whole_second`, `test_audit_line_renders_absent_none_and_bootstrap_cli`.
- [x] 4.2 GREEN new `application/services/admin_role_audit.py` (`_app_clock`, `revocation_floor`, `log_admin_role_change`, `AdminRoleChangeVia`, `actor_id or "none"`); `api/routers/users.py` imports it and deletes local copies; `test_users_admin_role.py::test_put_admin_role_floor_is_the_next_whole_second` monkeypatch target moves; `test_admin_role_change_emits_one_audit_line_after_commit` unchanged and green.
- [x] 4.3 RED `tests/integration/test_bootstrap_admin_cli.py` (`rls_owner_url`, root-logger capture, not `caplog`): `test_bootstrap_cli_promoting_an_active_member_moves_the_floor_and_audits_once`, `test_bootstrap_cli_rerun_on_an_admin_neither_moves_the_floor_nor_audits`, `test_bootstrap_cli_residual_subarea_cleanup_neither_moves_the_floor_nor_audits`, `test_bootstrap_cli_creating_the_first_admin_audits_before_is_admin_absent`.
- [x] 4.4 GREEN `scripts/bootstrap_admin.py`: `configure_logging()`, `SELECT ... FOR UPDATE` with `is_admin/level_id/subarea_id`, `CASE` + `RETURNING floor_written`, audit after commit only when `floor_written`.
- [x] 4.5 Mutation (mandatory): floor on every row change; remove `configure_logging()`; audit not gated on `floor_written`.

## Phase 5 (G): Gates, once

- [ ] 5.1 Static: `ruff check`, `ruff format --check`, `mypy`, `lint-imports` (backend); `npm --prefix apps/frontend run lint` and `run typecheck`.
- [ ] 5.2 Delta citation sweep: every backticked `test_` name in `specs/*/spec.md` resolves in `apps/*/tests` (grep, no `head`, count first; include `it.each`/`test.each`).
- [ ] 5.3 `task ci:validate` (runs `check-spec-citations.py`); see Contradictions for the one expected base-spec citation.
- [ ] 5.4 `docker version`; full backend suite ONCE with `--no-cov`, split by ordered file list, `test_xlsx_memory_ceiling.py` and `test_json_memory_ceiling.py` in their own call; `KB_REQUIRE_INTEGRATION=1`.
- [ ] 5.5 Full frontend suite once, in background, not concurrent with 5.4; count files that reported, not only the exit code.

## Contradictions and decisions taken here

- **No `lint:spec-citations` task exists.** The checker is `scripts/check-spec-citations.py`, run inside `task ci:validate`, and it scans only `openspec/specs/` (never change deltas). Delta citations are covered by 5.2.
- **The base-spec checker will flag one citation at gates, by construction.** `openspec/specs/drive-sync-event-log/spec.md:754` cites `test_drive_sync_log_shows_the_schedule_even_without_the_run_header`, which 3.3 retires. It resolves only when archive merges the delta. Orchestrator decides: run 5.3 after archive, or accept that one new entry; never `--update-baseline` to hide it.
- **Threshold owner unspecified in design (D8).** Placed in `drive_sync_events.py` (application layer, importable by api and worker).
- **Three tests added beyond design** for the untested MUSTs: `test_the_production_runtime_reads_no_streak_with_the_event_log_disabled`, `test_a_failed_corpus_run_records_zero_skipped`, `test_change_isolated_copy_never_claims_the_file_is_outside_every_linked_folder`; plus `test_run_health_reads_only_the_authorized_collections` for the authorization-scope mutation.
- **To verify in C2, not assumed:** the design says the worker reads with the sweep role and GUC; `_sweep_repository` sets no GUC. `test_failure_streak_as_the_sweep_role_matches_the_api_reading` is the proof; report if RLS on `drive_sync_runs` returns zero rows for the sweep role.
