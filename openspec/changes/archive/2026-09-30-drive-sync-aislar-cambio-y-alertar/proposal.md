# Proposal: Isolate poisoned Drive changes and alert on consecutive failed runs

Lane: **Grande** (migration + auth-adjacent bootstrap), grouped per repo rule 5.
Traceability: PRD §7.1/§7.3 (observability, critical alerts); incident 2026-09-29.

## Intent

On 2026-09-29 one bad change raised inside `_drain`, which also skipped `_dispatch`: every file stayed
`pending` ~24h, the cursor never moved, and nobody was told — the "Última corrida" card, derived from
the newest event, looked healthy. The proximate cause (empty-id drive change) is fixed; the class is
not: any permanent error on one file still aborts the whole corpus.

## Scope

### In Scope
1. Per-change error isolation in the corpus drain (matrix below).
2. New file event `change_isolated` (severity `error`) + migration.
3. `run_health` on `GET /drive-sync-events` (same `require_admin_subject_many` gate) + `role="alert"` banner "N corridas fallidas seguidas desde {fecha}" + "Última corrida" fed from `run_health`.
4. Worker ERROR log `drive_sync_consecutive_failures` when n ≥ 2.
5. Indexes: replace `ix_drive_sync_file_events_file` with `(org_id, file_id, occurred_at DESC, seq DESC)`; add partial `ix_drive_sync_runs_corpus_health (org_id, drive_id, started_at DESC) WHERE kind='corpus'`.
6. `bootstrap_admin`: revocation floor only on an actual row change, `configure_logging()`, audit `admin_role_changed` (`actor_id=none`, `via=bootstrap_cli`); `_revocation_floor` + audit formatter extracted to one shared non-api module; subarea-cleanup WHERE kept.

| Failure | Outcome |
|---|---|
| `DriveCredentialError` | re-raise (run fails) |
| `DriveUnavailable` | hold cursor, continue |
| 404/403 on own fetch, tracked | existing `_apply_removed_verdict` |
| attribution / other permanent, tracked | `undetermined` + hold (never cut on parent 404) |
| permanent, untracked | skip, cursor advances, `change_isolated` |

### Out of Scope / Non-goals
- External alert channel (PagerDuty/Mattermost/Slack/Prometheus): none exists; the log line is the operator hook. Diverges from PRD §7.3 — deferred.
- Per-file retry queue for untracked failures.
- New file states; new columns on `drive_sync_cursor`.

## What the user loses

An untracked file whose change fails permanently is **dropped** (cursor passes it) instead of retried forever. It is picked up again only on its next Drive change. Now visible as `change_isolated` in "Fuera de toda carpeta vinculada".

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `drive-sync`: `sincronizacion-incremental-por-cursor-de-corpus` (cursor advances past isolated untracked failures); `un-cambio-que-no-es-de-archivo-no-aborta-la-corrida` (retire residual-limit note); ADDED isolation matrix + consecutive-failure log.
- `drive-sync-event-log`: `vocabulario-cerrado…` (25→26), `todo-evento-de-archivo-guarda-el-nombre…` (19→20), `la-pantalla-es-una-sola-tabla…` ("Última corrida" source), ADDED banner.
- `api-endpoints`: ADDED `run_health` in the `/drive-sync-events` response.
- `identity-provisioning`: `bootstrap-del-primer-admin-por-comando-cli-idempotente` (floor + audit).

## Approach

Classify in `_drain_change` by adapter error type; tracked/untracked decides. `run_health` is one read over `drive_sync_runs` (consecutive `failed` since latest `ok`, ignoring `skipped_locked`/`deferred`); `mobeats_app` already has SELECT + RLS. Migration: DROP/ADD code CHECK, index swap; downgrade deletes `change_isolated` via NO FORCE + `SET LOCAL row_security = off` (`e4f5a6b7c8d9`), tested as `rls_owner_url`.

## Affected Areas

`sync_drive_corpus.py`, `drive_sync_events.py`, `workers/sync_drive.py`, `api/routers/drive_sync_events.py`, `api/routers/users.py`, `scripts/bootstrap_admin.py`, new migration `f5a6b7c8d9e0`, frontend `drive-sync-log/page.tsx`, `types/api.ts`, `driveSyncEventCopy.ts`.

## Risks

| Risk | L | Mitigation |
|---|---|---|
| Persistent 5xx on one file holds the cursor forever with outcome `ok` (no alert) | Med | `cursor_held` stays visible; declared residual |
| Promoted active member gets 401 until re-login | High (intended) | Matches `put-users-admin` semantics |
| Downgrade deletes zero rows under FORCE RLS | Med | Pattern + owner-role test |
| Alert only seen if an admin opens the page | High | Log line hook; non-goal declared |

## Rollback Plan

`alembic downgrade e4f5a6b7c8d9` (destructive: deletes `change_isolated` rows, restores old index/CHECK), then revert the commit. Bootstrap change is code-only.

## Success Criteria
- [ ] A poisoned untracked change no longer blocks drain or dispatch; cursor advances; one `change_isolated` row.
- [ ] Two failed corpus runs show the banner and the ERROR log.
- [ ] Bootstrap promotion revokes the old token and emits one audit line; rerun emits nothing.

## Proposal question round

Not asked by the sub-agent; the four assumptions were **resolved by the orchestrator** before design:
1. RESOLVED — bootstrap **creating** a new admin emits `admin_role_changed` with `before_is_admin=absent`, same as `post_users`.
2. RESOLVED — the `run_health` banner shows regardless of page, file filter or unattributed bucket: it describes the drive's health, not the page.
3. RESOLVED (supersedes "reports the worst") — `run_health` is a LIST, one entry per distinct `drive_id` among the authorized selected collections, each naming the `collection_ids` it covers. The banner renders one line per failing entry; "Última corrida" shows the most recent run across entries. Empty list when no corpus run exists.
4. RESOLVED — the single-collection per-page event count stays derived from events (no server-side count).

Also resolved: the PRD §7.3 PagerDuty/Mattermost divergence stays a declared, deferred non-goal; the `change_isolated` copy must not claim the file is outside every linked folder (see `design.md`).
