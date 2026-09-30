# Design: Isolate poisoned Drive changes and alert on consecutive failed runs

Lane **Grande** (migration `f5a6b7c8d9e0` + revocation floor in `bootstrap_admin`). Inputs: `proposal.md`, `explore.md`.
Over the skill's 800-word budget on purpose: the brief requires every decision to be settled before apply.

## Technical Approach

1. The drain catches **`DriveError` only**, at the two Drive call sites that can fail per change: the file's own
   `get_file`, and `_attribute`. Whether the file is tracked, and which stage failed, decides the outcome. Any other
   exception (repository, `_emit`, `_cut_chunks`) still aborts the drain on purpose: those are the D9/RISK-001 paths.
2. New file event `change_isolated`, `error` severity, `collection_id` NULL. It lands in the unattributed bucket.
3. `run_health` is one extra read over `drive_sync_runs` (new partial index), added to the same `GET /drive-sync-events`
   response. The frontend renders from the same query.
4. After each **failed** corpus run the worker reads the failure streak. At n ≥ 2 it logs ERROR
   `drive_sync_consecutive_failures`.
5. `bootstrap_admin` writes the revocation floor only when `is_admin` actually flips, and emits one audit line after the
   commit.

## Architecture Decisions

| # | Decision | Rejected alternative | Why |
|---|---|---|---|
| D1 | Wrap the **exact** Drive call (`get_file(file_id)` in `_drain_change`, `_attribute` in `_record_intention`) | One `try` around all of `_drain_change` / `except Exception` | A wide `try` would swallow `_cut_chunks`/`_emit` failures that must abort the drain, and it cannot tell which stage failed |
| D2 | The attribution guard sits inside `_record_intention` | Only in `_drain_change` | `_on_removed_signal`'s 200-branch also calls `_record_intention`, so one guard covers both |
| D3 | A tracked file whose attribution fails becomes `undetermined` + cursor hold, **never** a cut | Route it to `_apply_removed_verdict` | A 404 on a PARENT does not mean the file is gone. The verdict would read it as GONE and cut the content (R1) |
| D4 | Extract the UNDETERMINED branch of `_apply_removed_verdict` into `_hold_undetermined(existing, error, file)` | Duplicate it | The verdict path and D3 share it, so the closed-set message and the touch cannot drift apart |
| D5 | `DriveCredentialError` re-raises only at the two new guards. `_on_removed_signal`'s own verdict is unchanged: credential → UNDETERMINED | Also change the verdict | The pure verdict (D10) is mutation-proven and out of scope. Declared asymmetry |
| D6 | Untracked + `DriveUnavailable` → hold the cursor, no file event (`cursor_held` already shows it) | Isolate it | A transient error must not drop a file |
| D7 | `run_health` lives on `DriveSyncEventLogPort` (2 abstract methods) | A new port and a new dependency | The runs table is part of the log (migration `d3e4f5a6b7c8`), and it avoids a second DI seam. Cost: 4 test doubles change |
| D8 | `alerting` is computed on the server from `CONSECUTIVE_FAILURES_ALERT_THRESHOLD = 2`. The worker reads the same constant | Frontend constant | One owner for the threshold. **Adds a field not in the brief** |
| D9 | Entry carries `last_run_id`. The single-collection count is `events.filter(run_id === last_run_id)` | Keep the count on `events[0].run_id` | Otherwise the card could show the time of run B next to the event count of run A. **Adds a field; the count keys off another run** |
| D10 | Shared module `mobeats_kb/application/services/admin_role_audit.py` | Keep it inline in the script; import `api/routers/users.py` | `application` is below `api` (import-linter layers) and FastAPI-free. The router would pull in `HTTPException` |
| D11 | Floor only on an `is_admin` flip, via `CASE` + `RETURNING` | Floor on every row change | A cleanup of only the residual Sub-área is not a type change. This matches the `PUT .../admin` no-op, which writes neither a floor nor a log |

## Isolation matrix (code-level)

`_isolate(org_id, file_id, stage, error, file=None)` emits `change_isolated`, logs ERROR
`drive_sync_change_isolated` with `str(error)` (the log line only), and increments `self._isolated`. The cursor advances.

| Stage | Error | Tracked, live | Tracked, tombstoned | Untracked |
|---|---|---|---|---|
| `fetch` (own `get_file`, `change.file is None`) | `DriveCredentialError` | raise | raise | raise |
| `fetch` | any other `DriveError` | `_apply_removed_verdict(existing, exc)` (404 cut / 403 access_lost / else undetermined+hold) | `return False` | `DriveUnavailable` → hold; else `_isolate(stage="fetch")` |
| `attribution` (`_attribute` raised) | `DriveCredentialError` | raise | raise | raise |
| `attribution` | any other `DriveError` | `_hold_undetermined` (touch, hold) | `_route_tracked_file(existing, None, file)` → `tombstoned_skipped` | `DriveUnavailable` → hold; else `_isolate(stage="attribution", file=file)` |

"Hold" sets `self._cursor_deferred = True` and logs WARNING `drive_sync_change_deferred`.
The fetch-stage tracked lookup is `get_file_state` (a repository read), done only after the Drive call has failed.

`change_isolated`:
- payload keys: `frozenset({"file_name", "stage", "error_class"})`.
- `error_class=type(exc).__name__`.
- `file_name` is only present at the attribution stage.
- `message=ISOLATION_DIAGNOSTICS[stage]`, a closed set, **never** `str(error)`:
  - `fetch`: "Drive no entrego el archivo; el cambio se omite hasta que vuelva a cambiar."
  - `attribution`: "No se pudo resolver la carpeta del archivo; el cambio se omite hasta que vuelva a cambiar."
- Family "Fallo terminal", after `too_large`. That makes 26 codes and 20 file codes.

`SyncRunResult.isolated: int = 0`, reset in `_open_run`. In `run_drive_sync`'s ok branch: `DriveSyncRun(..., skipped=result.isolated)`.
`per_corpus` gains `"isolated"`. A failed run records `skipped=0`: this is declared semantics, the same as `drained`.

## Data Flow

```
_drain ─ change ─→ _drain_change ─┬ removed → _on_removed_signal ─(200)─┐
                                  ├ get_file ✗ → own-fetch matrix        │
                                  └ _record_intention ←──────────────────┘
                                        └ _attribute ✗ → attribution matrix
run() → drain(continues) → dispatch → SyncRunResult(isolated)
worker: run_corpus ✗ → _record(failed) → failure_streak() → n≥2 → ERROR log
GET /drive-sync-events → list_events + corpus_run_health → {events, next_cursor, sync_schedule, run_health[]}
```

## Interfaces / Contracts

**Port** (`ports/drive_sync_event_log_port.py`):

```python
@dataclass(frozen=True, slots=True)
class CorpusRunHealth:
    drive_id: str; collection_ids: tuple[str, ...]; consecutive_failures: int
    failing_since: datetime | None; last_error_code: str | None
    last_run_id: str; last_run_at: datetime; last_outcome: str  # "ok" | "failed"
async def corpus_run_health(self, *, org_id: str, collection_ids: Sequence[str]) -> tuple[CorpusRunHealth, ...]  # empty set → ValueError
async def corpus_failure_streak(self, *, org_id: str, drive_id: str) -> CorpusRunHealth | None
```

**SQL**:
- One body, two scopes, composed from module constants the way `_compose_listing` is.
- The org comes from RLS through the GUC, with no org predicate in the text (repo convention).
- `kind = 'corpus'` is literal, so the partial index matches.

```sql
WITH scope AS (SELECT c.drive_id, array_agg(c.id::text ORDER BY c.id) AS collection_ids FROM collections c
  WHERE c.id = ANY(CAST(:collection_ids AS uuid[])) AND c.drive_id IS NOT NULL GROUP BY c.drive_id)
  -- worker scope: SELECT CAST(:drive_id AS text) AS drive_id, ARRAY[]::text[] AS collection_ids
SELECT s.drive_id, s.collection_ids, lr.run_id::text AS last_run_id, lr.started_at AS last_run_at,
       lr.outcome AS last_outcome, lr.error_code AS last_error_code, st.n AS consecutive_failures, st.since AS failing_since
FROM scope s
CROSS JOIN LATERAL (SELECT run_id, started_at, outcome, error_code FROM drive_sync_runs
  WHERE kind = 'corpus' AND drive_id = s.drive_id AND outcome IN ('ok','failed')
  ORDER BY started_at DESC LIMIT 1) lr
CROSS JOIN LATERAL (SELECT count(*)::int AS n, min(started_at) AS since FROM drive_sync_runs
  WHERE kind = 'corpus' AND drive_id = s.drive_id AND outcome = 'failed'
    AND started_at > COALESCE((SELECT max(started_at) FROM drive_sync_runs WHERE kind = 'corpus'
      AND drive_id = s.drive_id AND outcome = 'ok'), '-infinity'::timestamptz)) st
ORDER BY s.drive_id
```

`skipped_locked` rows neither count toward the streak nor reset it. A drive with no ok/failed corpus run produces no row.

**Schema**:
- `DriveSyncRunHealthOut` with `extra="forbid"` and fields: `drive_id`, `collection_ids: list[str]`, `consecutive_failures`, `failing_since`, `last_error_code`, `last_run_id`, `last_run_at`, `last_outcome: Literal["ok","failed"]`, `alerting: bool`.
- `DriveSyncEventPageResponse.run_health: list[DriveSyncRunHealthOut]`.
- The handler calls it with `authorized.collection_ids`, whatever `before`, `file_id` or `unattributed` say.

**TS** (`types/api.ts`): `interface DriveSyncRunHealth` mirrors the schema; `DriveSyncEventPage.run_health: DriveSyncRunHealth[]`;
`DriveSyncEventCode` gains `"change_isolated"`.
`EVENT_COPY.change_isolated = "Cambio omitido: no se pudo atribuir a una colección; se reintenta con su próximo cambio en Drive"`.

**Worker**:
- `DriveSyncRuntime.failure_streak(org_id, drive_id) -> CorpusRunHealth | None`.
- The production runtime returns `None` when `_event_log_enabled()` is false.
- `_alert_on_failure_streak(runtime, org_id, drive_id)` runs only in the corpus `except Exception` branch, after `_record`.
  - Its own `try/except Exception` → `logger.exception`: a failed health read never aborts the tick.
  - At `n ≥ threshold` it logs `logger.error("drive_sync_consecutive_failures: org_id=%s drive_id=%s consecutive_failures=%d failing_since=%s last_error_code=%s", ...)`.
  - Never in the ok, `skipped_locked` or `CancelledError` branches.

**Frontend** (`drive-sync-log/page.tsx`):
- Everything is **derived in render** from `query.data.run_health` (same query key, 30 s polling, no effects, no `onSuccess`).
- Banner `<div role="alert" data-testid="drive-sync-run-health-alert">`:
  - one line per entry with `alerting`: `` `${n} corridas fallidas seguidas desde ${formatEventMoment(failing_since)} en ${names}.` ``.
  - `+ " Último error: ${last_error_code}."` when the code is present.
  - `names` comes from `collectionNames`, with a fallback to the id.
  - It is unconditional on page, filter and bucket.
- Card "Última corrida" = the entry with the maximum `last_run_at`: `` `${moment} · ${ok ? "correcta" : "fallida"} · identificador ${last_run_id}` ``.
  - It is shown whenever `run_health` is non-empty.
  - The count segment keeps today's condition: first page, unfiltered, one collection.

**bootstrap_admin**:
- `main()` calls `configure_logging()` (from `api/logging_config.py`, stdlib only).
- The SELECT becomes `SELECT id, is_admin, level_id::text, subarea_id::text ... FOR UPDATE`.
- The UPDATE:

```sql
UPDATE users SET is_admin = true, level_id = NULL, subarea_id = NULL,
  tokens_valid_from = CASE WHEN is_admin IS DISTINCT FROM true THEN $2::timestamptz ELSE tokens_valid_from END
WHERE id = $1 AND (is_admin IS DISTINCT FROM true OR subarea_id IS NOT NULL)
RETURNING (tokens_valid_from = $2::timestamptz) AS floor_written
```

- `$2 = revocation_floor()`.
- After the transaction commits, and only when `floor_written`: `log_admin_role_change(actor_id=None, via="bootstrap_cli", before_is_admin=None if created else existing.is_admin, ...)`.
- In `admin_role_audit.py`:
  - `_app_clock` is the monkeypatch point.
  - `AdminRoleChangeVia = Literal["put_admin_role","post_users","bootstrap_cli"]`.
  - The formatter prints `actor_id or "none"`.
  - `users.py` imports these and deletes its local copies.

## Migration `versions/20260930_0001_f5a6b7c8d9e0_drive_sync_change_isolated.py`

**Upgrade**:
1. `DROP CONSTRAINT drive_sync_file_events_code_check` (no `IF EXISTS`, so it fails loudly), then `ADD` it back with the frozen 26-code `_EVENT_CODES` literal (no import).
2. `DROP INDEX ix_drive_sync_file_events_file`, then recreate it as `(org_id, file_id, occurred_at DESC, seq DESC)`.
3. `CREATE INDEX ix_drive_sync_runs_corpus_health ON drive_sync_runs (org_id, drive_id, started_at DESC) WHERE kind = 'corpus'`.

These are plain `CREATE INDEX`, as everywhere else in the repo. Declared: they take locks on large tables.

**Downgrade** (reverse order):
1. Drop the runs index; restore the old file index.
2. Inside `_without_rls(conn)` on `drive_sync_file_events` (`NO FORCE`, `SET LOCAL row_security = off`, `_require_rls_guard`), run `DELETE ... WHERE code = 'change_isolated'` and log the count.
3. `row_security = on`; `FORCE` again.
4. Swap the CHECK back to the frozen 25-code list.

This is destructive and declared.

## Testing Strategy (files, test names)

- **New `tests/unit/test_drive_sync_change_isolation.py`**:
  - `test_untracked_own_fetch_failure_is_isolated_and_the_cursor_advances`
  - `test_untracked_attribution_failure_is_isolated_with_its_file_name`
  - `test_untracked_unavailable_holds_the_cursor_without_isolating`
  - `test_tracked_own_fetch_not_found_goes_through_the_removal_verdict`
  - `test_tracked_own_fetch_access_denied_records_access_lost`
  - `test_tracked_attribution_parent_not_found_is_undetermined_and_never_cuts` (mutation target: D3)
  - `test_tombstoned_attribution_failure_emits_tombstoned_skipped`
  - `test_credential_error_in_either_stage_still_fails_the_run` (parametrized)
  - `test_a_non_drive_error_in_a_change_still_aborts_the_drain` (mutation target: `except DriveError` → `Exception`)
  - `test_removed_signal_reattribution_failure_is_undetermined`
  - `test_change_isolated_publishes_the_closed_diagnostic_never_the_drive_body`
  - `test_isolated_changes_do_not_block_dispatch`
  - `test_isolated_count_resets_per_run`
- **`tests/unit/services/test_drive_sync_events.py`**:
  - rename to `test_event_vocabulary_is_the_twenty_six_codes_of_the_spec_by_family`.
  - update the severity table and the file-code set.
  - add `test_the_isolation_diagnostics_cover_exactly_their_two_stages`.
- **`tests/unit/test_drive_sync_event_emission.py`**: add a `change_isolated` scenario to `_FILE_EVENT_SCENARIOS` (attribution stage).
- **`tests/unit/test_drive_sync_worker.py`**:
  - add `failure_streak` to `_FakeRuntime`.
  - `test_a_successful_corpus_run_records_isolated_changes_as_skipped`
  - `test_consecutive_failures_log_fires_from_the_second_failed_run`
  - `test_consecutive_failures_log_stays_quiet_on_the_first_failure` (boundary)
  - `test_the_streak_is_never_read_after_an_ok_or_skipped_locked_run`
  - `test_a_failing_streak_read_never_aborts_the_tick`
- **New `tests/integration/test_drive_sync_run_health.py`**:
  - `test_run_health_counts_failed_runs_since_the_latest_ok`
  - `test_run_health_ignores_skipped_locked_runs_in_the_streak` (mutation target)
  - `test_run_health_resets_after_an_ok_run`
  - `test_run_health_is_one_entry_per_drive_with_its_collections`
  - `test_run_health_omits_drives_without_corpus_runs`
  - `test_run_health_is_tenant_scoped`
  - `test_run_health_query_uses_the_partial_corpus_index` (EXPLAIN of the composed SQL)
  - `test_failure_streak_as_the_sweep_role_matches_the_api_reading`
- **`tests/unit/test_drive_sync_events_endpoint.py`**:
  - `test_the_listing_carries_run_health_for_the_authorized_selection`
  - `test_run_health_is_present_on_older_pages_file_filters_and_the_bucket`
  - `test_run_health_alerting_follows_the_shared_threshold`
- **New `tests/integration/test_drive_sync_change_isolated_migration.py`** (`rls_owner_url`):
  - `test_the_event_log_accepts_change_isolated_after_the_upgrade`
  - `test_the_downgrade_deletes_change_isolated_rows_as_the_non_superuser_owner` (mutation targets: the DELETE and the `NO FORCE`)
  - `test_the_downgrade_restores_force_rls_on_the_event_log`
  - `test_the_downgrade_restores_the_file_index_and_drops_the_runs_index`
  - `test_the_code_check_keeps_its_generated_name`
- **`tests/integration/test_drive_sync_event_log_rls.py`**:
  - index-equality set gains `ix_drive_sync_runs_corpus_health` (assert `WHERE (kind = 'corpus'::text)`).
  - file substring becomes `(org_id, file_id, occurred_at DESC, seq DESC)`.
  - "25" becomes "26" in the CHECK test docstring.
  - the downgrade test's comment names `f5a6b7c8d9e0`; no mechanics change.
- **`tests/integration/test_admin_grants_backfill_migration.py`**: no edit, but it now exercises the f5a6 downgrade as the owner and must stay green.
- **Doubles**: `tests/support/drive_sync_doubles.py::FakeEventLog`, `_RecordingEventLog`, `test_drive_sync_event_rollback.py::_PoisonedEventLog`, `test_sources_admin_subject_gate.py::_RecordingLog`. Each gains the two methods.
- **`tests/integration/test_bootstrap_admin_cli.py`** (`rls_owner_url`):
  - `test_bootstrap_cli_promoting_an_active_member_moves_the_floor_and_audits_once`
  - `test_bootstrap_cli_rerun_on_an_admin_neither_moves_the_floor_nor_audits` (mutation target: floor only on change)
  - `test_bootstrap_cli_residual_subarea_cleanup_neither_moves_the_floor_nor_audits`
  - `test_bootstrap_cli_creating_the_first_admin_audits_before_is_admin_absent` (mutation target: `configure_logging` removed)
- **New `tests/unit/services/test_admin_role_audit.py`**:
  - `test_revocation_floor_is_the_next_whole_second`
  - `test_audit_line_renders_absent_none_and_bootstrap_cli`
- **`test_users_admin_role.py:1113`**: the monkeypatch target moves to `admin_role_audit`.
- **Frontend `tests/unit/app/drive-sync-log-page.test.tsx`**:
  - the `PAGE` fixture gains `run_health` with `last_run_id` matching its events.
  - add `test_drive_sync_log_alerts_consecutive_failures_with_role_alert`
  - add `test_drive_sync_log_alert_renders_one_line_per_failing_drive`
  - add `test_drive_sync_log_alert_stays_on_older_pages_filters_and_the_bucket`
  - add `test_drive_sync_log_run_header_comes_from_run_health_not_the_newest_event`
  - add `test_drive_sync_log_run_header_picks_the_most_recent_run_across_drives`
  - add `test_drive_sync_log_hides_the_run_header_without_run_health`
  - rewrite `test_drive_sync_log_shows_the_schedule_even_without_the_run_header` as `test_drive_sync_log_keeps_run_header_and_schedule_under_a_filter_without_the_count`.
- **`useDriveSyncEvents.test.ts`**: its fixtures gain `run_health: []`.
- **`driveSyncEventsWireContract.test.ts`**: add `test_drive_sync_run_health_fields_match_the_python_schema`.

## Threat Matrix

N/A: no routing, shell, subprocess, VCS/PR automation, executable-file classification or process-integration boundary is added.
Multi-tenancy and RBAC:
- The API reads with the app role and GUC over `collections` and `drive_sync_runs`, which already have SELECT and RLS. The scope is the authorized set only.
- The worker reads with the sweep role and GUC, under the existing SELECT grant.
- No new grants. `error_code` is a class name, never raw text.

## Pre-delegation questions

- **(a) What the user loses:**
  - An untracked file with a permanent failure is dropped until its next Drive change.
  - `change_isolated` rows are deleted on downgrade.
  - A promoted active member gets a 401 on the current token (intended).
  - The card no longer hides on page 2 or with a filter. Only its count hides, so nothing is lost.
- **(b) Async after unmount:** nothing to clean up. The banner and card are pure render derivations of the query, with no mutation, no effect and no `onSuccess`.
- **(c) URL-freezing controls:** none added. The banner has no link or button; refresh stays `refetch()`.

## Open Questions

None blocking. Residual items:
- The bucket label "Fuera de toda carpeta vinculada" now also holds `change_isolated`, as it already holds `cursor_held` and `budget_starved`. The label is unchanged.
- A persistent 5xx on one untracked file holds the cursor with outcome `ok`.
