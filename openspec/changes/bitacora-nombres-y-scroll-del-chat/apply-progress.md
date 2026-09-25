# Apply progress: bitacora-nombres-y-scroll-del-chat

**Mode**: Strict TDD. **Batch**: cluster 1 (backend, B1-B4). Tasks 1.1-1.8 done, 8/20 of the
change (clusters 2, 3 and 4 pending).
**Environment**: `docker version` -> server 28.1.1. Every command ran from `apps/backend` with
`KB_REQUIRE_INTEGRATION=1`, `-m "not memory" --no-cov`, output sent to a file, and the real rc
read (no pipe). The memory-ceiling files were not run.
**Delivery**: size-exception, one MR to `dev` (tasks.md forecast). This batch is the PR 1 slice
(backend).

## Commits

| Unit | Commit | Subject |
|---|---|---|
| B1 | `4ab35a7` | feat(sync): frecuencia del cron de Drive en una constante única |
| B2 | `e2e4581` | feat(sync): todo evento de archivo guarda el nombre que tenía al emitirse |
| B3 | `e56d258` | feat(api): la bitácora publica el nombre de cada archivo |
| B4 | `f8a64f3` | feat(api): la bitácora publica la frecuencia del sync |

tasks.md gave B3 no commit of its own and one combined subject for B4. The brief asked for one
commit per unit, so B3 and B4 each got one.

## TDD Cycle Evidence

| Task | RED (seen) | GREEN | Triangulation | Refactor |
|---|---|---|---|---|
| 1.1/1.2 B1 | rc=2, `ModuleNotFoundError: drive_sync_schedule` (collection error: the module did not exist) | rc=0, 33 passed | 4 flag x DSN combos + value of the constant | none needed |
| 1.3/1.4 B2 | step 1: rc=2 `ImportError FILE_EVENT_CODES`; step 2, with only the structural constant added: rc=1, **20 failed / 42 passed**. The 15 codes that had no name failed on the assertion; the 4 that already had one passed | rc=0, 62 passed | 19 codes parametrized + state fallback (named and empty path) + Drive name over a stale state + `dispatched` Drive name vs display name | `FILE_EVENT_CODES` derived as `EVENT_CODES - FILELESS_EVENT_CODES` (see Issues) |
| 1.5/1.6 B3 | unit: rc=1 `AttributeError resolve_event_file_name` (7 cases); integration: rc=1, 3 failed (2 `AttributeError file_name`, 1 `AssertionError: []`: zero state queries seen) | rc=0, 74 passed / 0 skipped | 7 precedence branches; multi-drive `last_seen_at`; other org; 0 queries when every event has a name | `_payload` split out of `_to_record` |
| 1.7/1.8 B4 | rc=1, 6 failed (`KeyError 'sync_schedule'` x5 + the closed key set of `no_total_count`) | rc=0, 23 passed | enabled + 3 off combinations at the route; wire test | docstring reflow (E501) |

## Work Unit Evidence

| Unit | Focused test command and exact result | Runtime harness | Rollback boundary |
|---|---|---|---|
| B1 | `uv run pytest tests/unit/test_drive_sync_worker.py tests/unit/services/test_drive_sync_schedule.py -m "not memory" --no-cov` -> rc=0, **33 passed** (includes `test_worker_settings_registers_the_drive_sync_cron` and `test_the_corpus_lock_cannot_outlive_the_cron_that_holds_it`, unchanged) | N/A: pure module + reading `WorkerSettings.cron_jobs` | revert `4ab35a7`: delete `application/services/drive_sync_schedule.py`, put the literal back in `worker_settings.py` |
| B2 | `uv run pytest tests/unit/test_drive_sync_event_emission.py tests/unit/services/test_drive_sync_events.py ...` -> rc=0, **62 passed**; plus the engine suites and the engine integration tests (`test_sync_drive_corpus.py test_drive_file_state_machine.py test_drive_sync_ceiling_invariant.py test_drive_sync_event_rollback.py test_drive_suspension_lift_retrieval.py`) -> rc=0, **146 passed / 0 skipped** | the engine runs against doubles (`FakeEventLog` rejects undeclared payload keys); rollback and lift ran against Postgres (testcontainers) | revert `e2e4581`: emission sites, `_file_name`, `FILE_EVENT_CODES`/`FILELESS_EVENT_CODES`, `EVENT_PAYLOAD_KEYS` |
| B3 | `uv run pytest tests/unit/services/test_drive_sync_events.py tests/integration/test_drive_sync_event_log_listing.py tests/integration/test_drive_sync_events_api.py tests/unit/test_drive_sync_events_endpoint.py tests/unit/adapters/test_drive_sync_event_log_repository.py tests/unit/test_drive_sync_event_log_port.py -v` -> rc=0, **74 passed, 0 skipped** | Postgres 16 (pgvector) testcontainer, roles `mobeats_app` (reads) and `mobeats_drive_sync` (writes), two orgs | revert `e56d258`: second query, `resolve_event_file_name`, `file_name` field on the record and the schema |
| B4 | `uv run pytest tests/unit/test_drive_sync_events_endpoint.py tests/integration/test_drive_sync_events_api.py tests/unit/services/test_drive_sync_schedule.py` -> rc=0, **23 passed**; adjacent route and contract tests (`test_openapi_contract test_sources_admin_subject_gate test_require_dependency test_sources_routes_require_admin_subject test_drive_sync_worker test_settings_drive_sync_event_log`) -> rc=0, **90 passed** | same testcontainer; HTTP through `TestClient` with the real repository | revert `f8a64f3`: `DriveSyncScheduleOut`, the field, `_sync_schedule()` |
| Cluster | one combined run of the 15 files above -> rc=0, **253 passed** in 62.8 s | — | — |

Static gates, run verbatim from `lint:backend` after each unit: `ruff check .` OK, `ruff format --check .`
OK (451 files), `mypy src` OK (203 files), `lint-imports` 3 kept / 0 broken.

## EXPLAIN of the state query (B3, task 1.6)

Statement (`_SELECT_STATE_PATHS`):
`SELECT DISTINCT ON (file_id) file_id, relative_path FROM drive_file_state WHERE file_id = ANY(:file_ids) ORDER BY file_id, last_seen_at DESC`,
run as `mobeats_app` with the tenant GUC set. Data: **4 orgs x 50,000 rows** (200k total), two
drives per org, `ANALYZE`d; **51** ids (one page at the default size + 1).

```
Unique  (cost=7139.28..7145.35 rows=51) (actual time=13.589..17.555 rows=51 loops=1)
  Buffers: shared hit=3937
  ->  Gather Merge  (Workers Planned: 2, Launched: 2)
        ->  Sort  Sort Key: file_id, last_seen_at DESC  (quicksort 27kB)
              ->  Parallel Seq Scan on drive_file_state  (actual rows=17 loops=3)
                    Filter: (file_id = ANY (...)) AND (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
                    Rows Removed by Filter: 66650
                    Buffers: shared hit=3847
Execution Time: 17.584 ms   (second run: 20.565 ms)
```

**No usable index.** The only index with `file_id` is `UNIQUE (org_id, drive_id, file_id)`,
where `drive_id` sits in between. Two measured alternatives, **neither applied**:

| Variant | Plan | Buffers | Time |
|---|---|---|---|
| design query (above) | Parallel Seq Scan over the WHOLE table, every tenant | 3937 | 17.6-20.6 ms |
| same query, `enable_seqscan=off` | Bitmap Index Scan with `org_id` only, over all 50,000 rows of the org | 1561 | 9.4 ms |
| `+ drive_id = ANY(:drives)` (no migration) | Index Scan `drive_file_state_org_id_drive_id_file_id_key` | 360 | 0.8 ms |

**Reported, not fixed (the brief):** the cost grows with the size of the WHOLE table, not with the
page. The mitigation is when it runs: only for pages with an event that has no name. In steady
state that means events written before this change, plus events whose state path was empty
(those keep the key omitted and fire the query on every read). The cheap variant needs no
migration, but it needs a `drive_id` per event. Events do not carry one; it would have to come
from `collections.drive_id` of the page's collection, and that changes the semantics (a state
row under another drive would no longer name the file). An index `(org_id, file_id)` is a
migration, so the lane becomes Grande. **The decision belongs to the orchestrator.**

## Contract for the frontend (clusters 2 and 3)

Each element of `events[]` in `GET /collections/{collection_id}/drive-sync-events`:

```json
{ "id": "...", "run_id": "...", "code": "dispatched", "severity": "info",
  "occurred_at": "...", "collection_id": "..." , "file_id": "drive-file-42",
  "source_id": "...", "message": null,
  "payload": { "file_name": "acuerdo.docx", "content_hash": "..." },
  "file_name": "acuerdo.docx" }
```

- `file_name: string | null`. The key is ALWAYS present. `null` with no payload name, no state, an
  empty path, or no `file_id`. It is never the `file_id`.
- `payload` goes out UNCHANGED. On new events of the 19 codes it also carries `file_name` (it can
  be missing if the state path was empty). The frontend has to leave it out of the payload line
  (D4, F2).

At the page level, next to `events` and `next_cursor`:

```json
"sync_schedule": { "enabled": false, "minutes_past_hour": [5, 20, 35, 50] }
```

- `enabled: boolean` = `drive_sync_enabled AND drive_sync_database_url != ""`.
- `minutes_past_hour: number[]`, sorted ascending. It travels **also with `enabled: false`**, so
  the screen decides what to say.
- The key set of the page is now `{events, next_cursor, sync_schedule}`. Still no total.

## Deviations from the design

1. **The Drive name also where the design said "state"**, in favour of the spec (rule 1: "when
   the emission point has the Drive file"). `_cut_chunks`, `_defer_for_in_flight_job`,
   `_apply_removed_verdict`, `_fail_drive_fetch` and `_handle_fetch_failure` take an optional
   `file`. It is passed from the callers that have it: `_suspend` (the state keeps the OLD path on
   purpose, so it would give the name before a rename), the trash branch, and `_dispatch_one`
   when `_fetch_content` fails after `get_file` succeeded (the ordinary `fetch_failed` case is an
   export refusal, and there the file is at hand). The state stays the fallback when `get_file`
   fails and on verdicts from the feed. Covered by
   `test_a_file_event_with_the_drive_file_at_hand_names_it_over_the_stale_state`.
2. `FILE_EVENT_CODES` is **derived** (`EVENT_CODES - FILELESS_EVENT_CODES`) instead of listing
   the 19. See Issues.

## Contradictions with tasks.md against the tree

1. **`test_drive_sync_events_response_carries_no_total_count` "sin tocar" cannot hold.** It
   asserts the closed key set `set(body) == {"events", "next_cursor"}`, so `sync_schedule` breaks
   it by construction. Changed to `{events, next_cursor, sync_schedule}`, with a comment. The
   recursive sweep for counts is unchanged and still passes.
2. **Two more closed field sets had to be widened**, and tasks.md does not name them:
   `test_the_projections_carry_exactly_the_declared_columns[DriveSyncEventRecord]`
   (`test_drive_sync_event_log_port.py`) and `test_drive_sync_events_never_leak_credential_config`
   (`test_drive_sync_events_endpoint.py`). Both gained `file_name`, with a comment.
3. **Five B2 tests pinned the exact payload** and now include `file_name`:
   `..._skipped_same_hash_instead_of_dispatched`, `test_a_missed_repoint_emits_repoint_failed`,
   `test_a_move_emits_suspended_with_both_ends_of_the_move`, `test_a_return_to_the_origin_emits_lifted`,
   `test_cutting_chunks_emits_one_event_per_store`. For the archive: **tests whose behaviour
   changed without a rename**.
4. The `sync_drive_corpus.py:NNN` citations in tasks.md D1 no longer match: the helper and the
   signatures moved the lines. They are design, not normative. `openspec/specs/` has no
   line-number citations for the files this batch touched (grep: 0).

## Issues found

- A `FILE_EVENT_CODES` block listed with 8-space indentation broke
  `test_event_vocabulary_import_guard_rejects_a_duplicated_code`. That test rewrites the source
  with `'    "chunks_purged",\n'`, which then matched twice. Deriving the set from the six fileless
  codes removes the collision. The same trap applies to anyone who adds a literal list of codes
  to that module.
- The state query cost (EXPLAIN section) is the only open risk.

## Remaining tasks

Clusters 2 (2.1-2.3), 3 (3.1-3.4) and 4 (4.1-4.5). The backend mutation (4.3) targets
`resolve_event_file_name` and `drive_sync_is_scheduled`.
