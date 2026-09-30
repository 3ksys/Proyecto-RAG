# Explore: drive-sync-aislar-cambio-y-alertar

> Persisted verbatim by `sdd-propose` from the two explorer handoffs (the explorers had no Write
> tool). Source: Engram #2895 (`sdd/drive-sync-aislar-cambio-y-alertar/explore`) and #2896
> (`sdd/drive-sync-aislar-cambio-y-alertar/explore-2`). Content is not rewritten; only headings were
> added to separate the two passes.

---

## Pass 1 — poison-change isolation + alert on consecutive failed runs (Engram #2895)

**What**: Explore for drive-sync-aislar-cambio-y-alertar (poison-change isolation + alert on consecutive failed runs).
**Why**: 2026-09-29 one bad change aborted every corpus run ~24h, cursor held, nobody alerted.
**Where**: sync_drive_corpus.py (_drain, _drain_change, _attribute/_folder_info, _apply_removed_verdict), http_drive_adapter.py (_translate), drive_sync_events.py, migration 20260918_0001 (CHECK on code, drive_sync_runs), workers/sync_drive.py (run_drive_sync corpus loop), api/routers/drive_sync_events.py (sync_schedule precedent), frontend drive-sync-log/page.tsx (Ultima corrida derived from newest event).
**Learned**:
- Per-change escapes in drain: get_file(file_id) when change.file is None (ANY DriveError), _attribute->_folder_info->get_file(parent) (ANY DriveError), plus repo/emit/_cut_chunks (deliberate). Removed path already catches DriveError via verdict. Drain abort also skips dispatch (run() = drain then dispatch).
- Cursor advances once per run at end; held by _cursor_deferred (undetermined verdict / in-flight cut) -> cursor_held event; held run still drains other files and dispatches (not an outage).
- Adapter: 404 NotFound, 403 AccessDenied/ExportTooLarge, 401 Credential, 429/5xx/timeout Unavailable, other 4xx = bare DriveError. classify_removed_signal: bare DriveError -> UNDETERMINED (holds cursor).
- NEW EVENT CODE OR NEW FILE STATE NEEDS A MIGRATION (CHECK code IN ..., CHECK state IN ...) -> breaks Medio lane. Reuse existing codes.
- 'Reconciler' is reconcile_orphaned_sources (Drive-agnostic); no full Drive re-list except initial sync of a pendiente folder.
- drive_sync_runs exists (outcome ok|failed|skipped_locked|deferred, error_code=exception class, failed/skipped columns unused for corpus); migration docstring explicitly says consecutive failures = count(*) since last ok. NO endpoint reads it; Ultima corrida card is derived from newest event (lied during outage).
- No alert channel: OTel traces only -> SigNoz/debug; B8 external exporter not wired; no metrics, no Alertmanager/Slack/email.
- Recommended: DriveCredentialError propagates; DriveUnavailable per change -> hold cursor + continue; tracked file own-fetch 404/403 -> existing verdict; tracked other/attribution failure -> undetermined + hold (NOT cut: parent 404 is not file gone); untracked any non-credential DriveError -> skip + ERROR log drive_sync_change_isolated, cursor advances, counted in SyncRunResult -> drive_sync_runs.skipped. Alert: run_health field on GET /drive-sync-events (like sync_schedule) + worker ERROR log drive_sync_consecutive_failures after each failed run.

---

## Pass 2 — lane GRANDE: bootstrap_admin revocation + audit, migration for change_isolated + indexes (Engram #2896)

**What**: Second explore pass (lane GRANDE) mapping (A) bootstrap_admin revocation+audit and (B) migration for change_isolated + indexes.
**Where**: apps/backend/scripts/bootstrap_admin.py; api/routers/users.py (apply_admin_role_change, _revocation_floor, _log_admin_role_change, _UPDATE_ADMIN_ROLE_SQL); versions/20260918_0001_d3e4f5a6b7c8_drive_sync_event_log.py; head = 20260923_0001_e4f5a6b7c8d9_backfill_admin_area_grants.py; tests/integration/test_drive_sync_event_log_rls.py; tests/integration/test_bootstrap_admin_cli.py; tests/integration/conftest.py (rls_owner_url).

### A. bootstrap_admin

FACTS: bootstrap_admin.py = raw asyncpg, one tx, set_config GUC, SELECT by email, INSERT pending if absent, then UPDATE users SET is_admin=true, level_id=NULL, subarea_id=NULL WHERE id AND (is_admin IS DISTINCT FROM true OR subarea_id IS NOT NULL). No tokens_valid_from, no audit log, no logging config. Runs in dev as RDS master (owner, NOT superuser, FORCE RLS applies) via infra/secrets/60-bootstrap-admin.yaml; it already UPDATEs users under GUC, so adding tokens_valid_from to the same UPDATE is allowed. apply_admin_role_change(conn: SQLAlchemy AsyncConnection, target_id, make_admin) locks active admins FOR UPDATE ORDER BY id, locks target FOR UPDATE OF u, no-op when before==make_admin (no floor, no log), guard only on demote, writes floor = floor(app clock)+1s. Raises FastAPI HTTPException(404). _log_admin_role_change emits INFO on mobeats_kb.audit AFTER commit; via Literal["put_admin_role","post_users"]; ids only.

CANNOT reuse directly: (1) connection type mismatch (asyncpg vs SQLAlchemy); (2) lives in api/routers, raises HTTPException -> script would import FastAPI router; (3) no-op branch skips residual-subarea cleanup that bootstrap's WHERE covers (RESILIENCE-003 regression); (4) audit logger at INFO is dropped silently in a script without configure_logging (lastResort handler is WARNING+).

RECOMMEND: extract the floor function + audit formatter to a shared non-api module (or keep inline in script), add tokens_valid_from = :floor to the bootstrap UPDATE only when the row actually changes (use RETURNING / compare), call configure_logging() in main, emit admin_role_changed with actor_id=none (or literal 'bootstrap_cli') and via=bootstrap_cli (widen Literal), after commit. Session effect: promoted existing active member gets 401 on current token, must re-login, then gets admin; new pending user unaffected; already-admin rerun no-op (no revocation, no log).

Tests today: test_bootstrap_admin_cli.py (5: creates_first_admin_pending_without_area_or_level, rerun_on_existing_email_is_idempotent, marks_the_first_admin_as_an_admin_subject_without_area_or_level, rerun_keeps_the_admin_subject_mark, promotes_an_existing_member_with_a_level_clearing_the_subject) + test_identity_provisioning.py::test_bootstrap_admin_can_reach_admin_config_screen (_FRESH_IAT=4e9, safe with floor). ALL run as superuser 'postgres' (FORCE RLS does not bite); rls_owner_url fixture exists for RDS-like owner.

### B. Migration

FACTS: head e4f5a6b7c8d9; next id by pattern f5a6b7c8d9e0, file 2026MMDD_0001_<id>_<slug>.py, down_revision e4f5a6b7c8d9. CHECK is inline unnamed (auto-name drive_sync_file_events_code_check, verify with pg_constraint); _EVENT_CODES frozen literal in migration by design (no import). Precedent 20260824_0003: DROP CONSTRAINT + ADD CONSTRAINT; downgrade DELETEs rows using the new value first (declared destructive). No CREATE INDEX CONCURRENTLY anywhere in repo; plain op.execute CREATE INDEX.

CONTRADICTION: index (org_id, file_id, occurred_at DESC) ALREADY EXISTS as ix_drive_sync_file_events_file; list_events(file_id) always also filters collection_id = scope (LATERAL) or IS NULL and orders occurred_at DESC, seq DESC -> recommend REPLACE with (org_id, file_id, occurred_at DESC, seq DESC), same name, not add. drive_sync_runs has ZERO secondary indexes; recommend partial (org_id, drive_id, started_at DESC) WHERE kind='corpus'. test_the_event_log_carries_exactly_the_declared_indexes asserts EQUALITY over both tables and substring '(org_id, file_id, occurred_at DESC)' -> must update.

Downgrade gotcha: DELETE of change_isolated rows as RDS master under FORCE RLS without GUC deletes ZERO rows and re-ADD CHECK then fails; use NO FORCE + SET LOCAL row_security=off pattern of e4f5a6b7c8d9 and test with rls_owner_url.

Vocabulary mirrors: EVENT_CODES, EVENT_SEVERITY, EVENT_PAYLOAD_KEYS (import-time guard), FILELESS_EVENT_CODES/FILE_EVENT_CODES (drive_sync_events.py); tests unit/services/test_drive_sync_events.py (exact tuple test_event_vocabulary_is_the_twenty_five_codes_of_the_spec_by_family, severities, file_name set), unit/test_drive_sync_event_emission.py (_FILE_EVENT_SCENARIOS == FILE_EVENT_CODES), integration test_the_event_log_check_lists_exactly_the_python_vocabulary; frontend types/api.ts DriveSyncEventCode, lib/driveSyncEventCopy.ts EVENT_COPY, tests/unit/lib/driveSyncEventsWireContract.test.ts; spec openspec/specs/drive-sync-event-log/spec.md code table.

**Learned**: bootstrap tests run as superuser so they are blind to FORCE RLS; append-only log downgrade DELETE is RLS-filtered for the owner.
