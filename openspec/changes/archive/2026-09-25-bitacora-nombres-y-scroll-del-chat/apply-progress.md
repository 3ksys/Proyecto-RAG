# Apply progress: bitacora-nombres-y-scroll-del-chat

**Mode**: Strict TDD. **Batch**: cluster 1 (backend, B1-B4). Tasks 1.1-1.8 done, 8/20 of the
change at the end of batch 1 (batch 2 below brings it to 15/20).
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

---

# Batch 2: clusters 2 and 3 (frontend, F1-F3 and C1-C3 + 3.4)

**Mode**: Strict TDD. Tasks 2.1-2.3 and 3.1-3.4 done, **15/20** of the change (cluster 4 pending).
**Environment**: vitest from an uppercase `C:/` cwd, `--maxWorkers=2`, JSON reporter; a file
counts as executed only when it reported at least one assertion. Every run included the 10
cross-cutting guards (`token-ledger`, `token-contrast`, `tokens`, `no-light-mode-tokens`,
`no-hardcoded-colors`, `no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`,
`native-control-themed-background`, `admin-screens-subject-gate`, `text-field`).
`npm run lint` and `npm run typecheck` (verbatim from `.gitlab/ci/lint.yml`) green before each
commit. `apps/backend` untouched.

## Commits

| Unit | Commit | Subject |
|---|---|---|
| F1 | `f0eb2e8` | feat(bitacora): tipos del nombre de archivo y texto derivado de la frecuencia del sync |
| F2 | `c39c263` | feat(bitacora): la columna Archivo muestra el nombre con el ID de Drive como secundario |
| F3 | `3f0b461` | feat(bitacora): nombre del archivo y frecuencia del sincronizador en la pantalla |
| C2 | `eb3e01f` | fix(chat): la transcripción baja con scrollTo propio y no mueve ancestros |
| C1+C3 | `79f4682` | fix(chat): la transcripción es el único scroller y el main no se mueve |
| 3.4 | `074d9f6` | docs(shell): el diagrama del guard refleja el gutter en el main |

The C1 e2e is committed together with C3, where it turns green: committing it alone would leave a
red e2e at a commit. Its red was observed and is recorded below. The page comments listed in 3.4
went into the C3 commit because they are in the files C3 edits.

## TDD Cycle Evidence

| Task | RED (seen) | GREEN | Triangulation | Refactor |
|---|---|---|---|---|
| 2.1 F1 | step 1: import resolution error (module missing); step 2, with a `return null` stub: rc=1, **2 failed** on assertions (`expected null to be 'Corre cada 15 min ...'`) | rc=0, 16 files / 129 passed (with the wire-contract, table, section and page tests) | `{5,20,35,50}`, `{0,30}` (proves 15 is not written), `{5}`, `{5,20,50}`, off, empty; plus the circular gap: `{10,40}` even vs `{10,30}` uneven | none |
| 2.2 F2 | rc=1, **2 failed**: `Unable to find acuerdo.docx` in the Archivo cell; `Unable to find <script>alert(2)</script>` | rc=0, 13 files / 115 passed | named row (name and ID are two distinct elements; payload line keeps `content_hash` and drops `file_name:`) + `null` row (ID as the only text) | `formatPayload` filters in place instead of a block-bodied `map` (avoids re-indenting the whole row) |
| 2.3 F3 | rc=1, **2 failed**: schedule text not found with the header hidden; "apagada" not found | rc=0, 16 files / 133 passed | on + filter (header hidden), off, and no collection (no request, no text) | none |
| 3.1 C1 | see "The e2e red" below: **red on the document assertion** (`3472 <= 720` failed) | green in 3.3 | — | — |
| 3.2 C2 | rc=1, **2 failed**: no `chat-transcript`; after unmount the answer still called `onConversationAdopted` | rc=0, 13 files / 155 passed | third test: mounted, the same deferred answer IS announced (a guard that always bails would pass the unmount test). Mutation: removing the `isMountedRef` guard -> rc=1, `onConversationAdopted` called 1 time | JSX re-indented inside the new wrappers (`git diff -w`: +40/-6) |
| 3.3 C3 | rc=1, 1 failed (no `project-assistant-content` region). Mutation after GREEN: `justify-center` back on the region -> rc=1, `not to match /\bjustify-center\b/` | unit: rc=0, 30 files / 325 passed; e2e: **7 passed** (`chat-single-scroller`, `analyst-flow` x5, `conversation-rename`) | region holds the content, composer outside it | none |
| 3.4 | N/A (docblock) | guard green in every run | — | — |

## The e2e red (task 3.1): the briefed assertion stayed green, the inferred cause still holds

Run against the unmodified tree (build of HEAD `3f0b461`, viewport 1280x720, five long resumed
turns plus one long answer):

1. **As briefed (`<main>` only), the e2e was NOT red.** `main.scrollHeight <= main.clientHeight`
   and `main.scrollTop === 0` both passed; the only failure was the missing `chat-transcript`
   testid, which is not a geometric red.
2. **Diagnostic probe** (temporary spec, deleted), sampling every element's `scrollTop` on each
   animation frame while the answer arrived:

   | viewport | document (`html`, `window.scrollY`) max | old wrapper `div.flex-1.min-h-0.overflow-y-auto` max | `<main>` |
   |---|---|---|---|
   | 1280x720 | **642** | 2814 | 0 (650/650) |
   | 1280x500 | **422** | 3034 | 0 |
   | 390x700 | **630** | 11952 | 0 |

   The document was `2934px` tall in a `720px` window before the question and `3472px` after.
   The only element extending below the viewport was the composer's `sr-only` label
   (`position: absolute`, no positioned ancestor) at `top: 2933`: it escaped the scroll
   wrapper's clip and stretched the document to the transcript's full height.
3. So the inferred cause holds (**`scrollIntoView` scrolls every scrollable ancestor**), but the
   ancestor that moved is the **document**, not `<main>`. The e2e now asserts the document first
   (`scrollHeight <= clientHeight`, `scrollY === 0`) and keeps the `<main>` assertions as a
   regression net. **Red against the old tree: `the document overflows: expected <= 720,
   received 3472`.** Green after C2+C3.

## Deviations from the design

1. **`relative` on the transcript** (and on the assistant's region). Not in D5. It makes the
   scroller the containing block of every `sr-only` descendant, so the clip applies to them; the
   `Spinner` label and any future absolutely positioned child inside the transcript would
   otherwise re-create the document overflow. Moving the composer out removes today's offender;
   `relative` removes the class of defect.
2. **Unmount guard in `onSuccess`** (`isMountedRef`), asked by the brief ("no setState on an
   unmounted component"). D5/Q2 only covered the scroll. Observable proxy tested:
   `onConversationAdopted` is not called after unmount. Nothing is lost: the page's own handler
   already bails when unmounted (`chat/page.tsx`, `isMountedRef` before `router.replace`, and the
   documented silent skip of the project grouping).
3. **The `scrollIntoView` polyfill was deleted** from `vitest.setup.ts`: grep found no other
   consumer in the own tree nor in the Radix packages in use (`react-dialog`, `react-hover-card`,
   `react-slot`, `react-tooltip`). A reintroduced call now throws in tests. A `scrollTo` no-op
   polyfill was added.
4. `ProjectAssistantPanel`'s test asserts class names. Strict TDD bans CSS-class assertions, but
   the spec scenario prescribes a textual check because jsdom has no layout; mutation-verified.

## Contradictions with the artifacts, against the tree

1. **Spec `el-chat-tiene-un-solo-scroller`, scenario "con respuestas largas..."** names only the
   `<main>`. Measured: the `<main>` never moved; the **document** did. The scenario (and the
   requirement's "el `<main>` MUST NOT desbordar") should also name the document, or the normative
   text describes a check that was green on the broken tree. Not edited here.
2. **tasks.md cluster 2 commit**: one subject for 2.1-2.3; the brief asked one commit per unit, so
   there are three. The prescribed subject went to F3 even though F3 alone only adds the schedule
   text.
3. **`tests/e2e/tsconfig.json`** (tracked) does not resolve `@/types/api` (`paths` relative to a
   `baseUrl` of `../..` points outside `apps/frontend`): TS2307. The e2e files typecheck clean with
   a temporary tsconfig extending the root one (created and deleted).
4. `vitest.setup.ts` had no comment naming components beyond ChatPanel (D5 said "se corrige el
   comentario que nombra a los componentes"); the comment was rewritten anyway.
5. An old ignored cache `apps/frontend/tsconfig.e2e-tmp.tsbuildinfo` (dated 2026-09-23, same name
   as the temp tsconfig's output) was deleted with the temp artifacts. It is gitignored build cache.

## Work Unit Evidence

| Unit | Focused test command and exact result | Runtime harness | Rollback boundary |
|---|---|---|---|
| F1 | `npx vitest run driveSyncSchedule useDriveSyncEvents drive-sync-log-page DriveSyncEventsTable driveSyncEventsWireContract $GUARDS` -> rc=0, **16/16 files with assertions, 129 passed** | N/A: pure function + types | revert `f0eb2e8` |
| F2 | `... DriveSyncEventsTable drive-sync-log-page $GUARDS` -> rc=0, **13/13 files, 115 passed** | N/A: jsdom | revert `c39c263` |
| F3 | `... drive-sync-log-page DriveSyncEvents driveSyncSchedule useDriveSyncEvents $GUARDS` -> rc=0, **16/16 files, 133 passed** | N/A: jsdom | revert `3f0b461` |
| C2 | `... ChatPanel ChatPage ChatConversationPage $GUARDS` -> rc=0, **13/13 files, 155 passed, 2 skipped** (pre-existing skips) | jsdom; unmount before resolving the deferred mutation | revert `eb3e01f` |
| C1+C3 | unit `... ProjectAssistant ChatPanel ChatPage ChatConversationPage tests/unit/app/ $GUARDS` -> rc=0, **30/30 files, 325 passed**; e2e `npx playwright test chat-single-scroller analyst-flow conversation-rename --retries=0` (build + mock) -> rc=0, **7 passed** | Playwright, Chromium, 1280x720, `mock-backend.ts` | revert `79f4682` |
| 3.4 | guard in every run above | N/A: docblock | revert `074d9f6` |
| Batch | final combined run: 36/36 files with assertions, **370 passed, 0 failed, 2 skipped**; `npm run typecheck` rc=0; `npm run lint` rc=0; e2e typecheck (temp tsconfig) rc=0 | — | — |

## Remaining tasks

Cluster 4 (4.1-4.5): static gates, the full suite once (backend split, frontend after, full e2e),
backend mutation of `resolve_event_file_name` and `drive_sync_is_scheduled`, `task ci:validate`.
Still open from batch 1: the state-query cost (EXPLAIN section) is the orchestrator's decision.

# Batch 3: post-review fixes and scoped mutation (cluster 4, tasks 4.1, 4.3, 4.4)

**Environment**: Docker 28.1.1 up (`docker version`), `KB_REQUIRE_INTEGRATION=1`, backend
`--no-cov`; vitest from an uppercase `C:/` cwd, `--maxWorkers=2`, JSON reporter, the 10 guards in
every run, a file counts only if it reported assertions; Playwright with its own build, in
background. **No production behaviour changed**: the only production edits are two comments
(`app/(app)/layout.tsx`, `ChatPanel.tsx`).

## Lote post-review

Fixes to the four `info` rows of `reviews/ledger.md`.

| Row | Commit | What changed | Proof that the test can now fail |
|---|---|---|---|
| RELIABILITY-001 | `93274bb` | `test_an_old_event_without_a_name_falls_back_to_the_state_name_or_null` seeds THREE state rows for the named file: stale (`0AFanterior-unidad`, -3600 s), fresh (`0AFbitacora`), stale (`0AFtercera-unidad`, -7200 s) | `ORDER BY file_id` (no `last_seen_at`) and `ORDER BY file_id, last_seen_at` (ASC) both rc=1 on this test |
| RELIABILITY-002 | `fa17e7c` | `_seed_pending(state_name=)` / `_ingested(state_name=)`; the B2 scenarios name the state `nombre-anterior.docx` while Drive says `acuerdo.docx`; expected name per code (`_NAMED_FROM_THE_STATE` = the 5 feed-side removal codes); new `test_a_removal_site_with_the_drive_file_at_hand_names_it_over_the_state` (trash branch + dispatch-side 404/403/503) and `test_the_codes_named_from_the_state_are_file_event_codes` | all 16 `_file_name(..., file)` sites mutated to drop `file`: 16/16 rc=1 (table below). Against the OLD test file, `lifted` (`:1164`) and `dispatched` (`:1385`) survived: 53 passed |
| RELIABILITY-003 | `859ca91` | `test_chat_panel_does_not_scroll_after_unmount` renamed to `test_chat_panel_does_not_announce_the_adoption_after_unmount`, scroll assertions removed with the reason in a comment; `test_chat_panel_scrolls_its_transcript_without_scroll_into_view` defines `scrollHeight = 4321` on the transcript instance and expects `{ top: 4321 }`. Spec delta scenario and `tasks.md` (2 citations) renamed | `top: 0` mutant: AssertionError `{top: +0} to deeply equal {top: 4321}`; unmount guard removed: AssertionError `vi.fn() not to be called` |
| RELIABILITY-004 | `8c1e407`, `eb67686` | e2e body extracted to `expectASingleScroller(page, route)`; new `test_chat_conversation_route_has_a_single_scroller_and_the_main_never_moves` on `/chat/conv-mock-001` (the mock already serves the conversation by id; no backend invented). Comments at `layout.tsx` and `no-app-shell-page-gutter.test.ts` name the bounded-page exception. Spec delta cites the new e2e | green: 2 passed (1.2 min). Wrapper of `/chat/[conversationId]` without `min-h-0`: the new test fails `the document overflows`, `/chat` stays green |

### Findings of the post-review batch

1. **The first RELIABILITY-001 fix did not kill the mutant.** Seeding the stale row first was not
   enough: with `ORDER BY file_id` the mutant still returned the fresh name (13 passed). A probe
   showed that as owner (no RLS) the plan is Seq Scan + Sort and returns insertion order, so the
   difference comes from the `mobeats_app` plan with the RLS org predicate. The inferred cause is
   an index scan on `(org_id, drive_id, file_id)`, which returns rows in `drive_id` order, and the
   fresh drive `0AFbitacora` sorted first. With the fresh row in the MIDDLE in both orders, it
   dies. Only the survival and the fix were measured. The index-order explanation is inferred.
2. **The ledger's "unit structure test equivalent to `/chat`'s" does not exist.** No unit test
   checks the structure of `/chat` (`overflow-hidden`, `min-h-0`); `/chat` is covered only by the
   geometric e2e. So I extended the e2e, not a unit test.
3. **The spec scenario of the unmount test was changed**, not only the name: the THEN now says "no
   error, and the adoption is not announced"; the no-scroll half stays as a structural statement
   that no test asserts, because in jsdom it cannot fail.

## Mutación

Against the final code (production unchanged after the mutations; the `ChatPanel.tsx` comment
edit came after and is comment-only). Each mutant: `cp` backup right before it, sha256 before,
mutated and after restore, reverted with `cp`. Every replacement asserted (OK/MISS). All 42 runs
restored to the pre-mutation hash. Backend deaths are `rc == 1` (assertion), never 2. Vitest and
Playwright deaths were read from the failure message.

| Mutant | Killing test(s) | Failure |
|---|---|---|
| `_SELECT_STATE_PATHS` without `last_seen_at DESC` | `test_an_old_event_without_a_name_falls_back_to_the_state_name_or_null` | rc=1, `rancio.pdf` != `plan.pdf` |
| same, `last_seen_at` ASC | same | rc=1 |
| `resolve_event_file_name`: state before payload | `test_event_file_name_precedence_is_payload_then_state_then_null[payload-wins-over-state]` | rc=1 |
| accept an empty payload name | `...[empty-payload-name-falls-to-state]` | rc=1 |
| accept a non-string payload name | `...[non-string-payload-name-falls-to-state]` | rc=1 |
| empty path returns `""` (`is not None`, no `or None`) | `...[empty-path-is-null]`, `...[trailing-slash-has-no-name]`, `test_an_old_event_without_a_name_...` | rc=1 |
| drop only `or None` | `...[trailing-slash-has-no-name]` | rc=1 |
| whole path instead of last segment | 6 tests (unit + both integration name tests) | rc=1 |
| `_to_record`: `or row.file_id` (the ID as a name) | `test_an_old_event_without_a_name_...`, `test_state_names_are_read_in_one_query_per_page_within_the_org` | rc=1 |
| state query always runs (`if True`) | `test_state_names_are_read_in_one_query_per_page_within_the_org` | rc=1 |
| every event counts as unnamed | same | rc=1 |
| `drive_sync_is_scheduled`: `and` -> `or` | 4 cases (unit + endpoint `flag-off`/`no-sweep-dsn`) | rc=1 |
| only the DSN | `[False-...-False]`, endpoint `flag-off` | rc=1 |
| only the flag | `[True--False]`, endpoint `no-sweep-dsn` | rc=1 |
| 16 emission sites without `file` (`sync_drive_corpus.py:1009,1117,1164,1294,1356,1385,1446,1553,1694,1747,1977,2026,2071,2096,2163,2172`) | `test_every_file_event_carries_the_file_name_it_had_when_emitted[<code>]` for 11 of them; `test_a_removal_site_with_the_drive_file_at_hand_...[papelera/despacho-*]` for `:1977,:2026,:2071`; `:2163/:2172` by both new tests plus the existing rename test | 16/16 rc=1 |
| `describeSyncSchedule` with a hardcoded "15" | `test_sync_schedule_text_derives_the_interval_from_the_minutes`, `..._reads_the_circular_gap_across_the_hour` | AssertionError `cada 15 min` != `cada 30 min` |
| Archivo cell always shows the ID | `test_drive_sync_log_file_column_shows_the_name_with_the_drive_id_as_secondary`, `..._renders_third_party_text_as_text_not_as_markup` | TestingLibraryElementError: name not found |
| payload line repeats `file_name` | same two | AssertionError `not to contain 'file_name:'` |
| `scrollTo({ top: 0 })` | `test_chat_panel_scrolls_its_transcript_without_scroll_into_view` | AssertionError `{top: +0}` vs `{top: 4321}` |
| back to `scrollIntoView` | same (+51 others die of `TypeError`: jsdom has no `scrollIntoView`) | AssertionError `expected 0 to be greater than 0` in the named test |
| unmount guard removed from `onSuccess` | `test_chat_panel_does_not_announce_the_adoption_after_unmount` | AssertionError `vi.fn() not to be called` |
| `/chat/[conversationId]` wrapper without `min-h-0` (e2e) | `test_chat_conversation_route_has_a_single_scroller_and_the_main_never_moves` | `Error: the document overflows` (after the retry) |
| **transcript without `relative` (e2e)** | **none: SURVIVED**, 2 passed | — |

### Survivor

**`relative` on the transcript is not observable today.** Removing it leaves both e2e tests
green. It was load-bearing when the composer's `sr-only` label lived inside the scroll region
(2934 px measured in batch 2). Since D5 the composer is outside, and in the e2e's conversation
nothing inside the transcript renders an `sr-only`. Killing it would need an `sr-only`
descendant in the transcript at measurement time, and that means a product change, not a test.
The comment in `ChatPanel.tsx` that called it "load-bearing" now says it is defensive
(`eb67686`). This contradicts the brief ("lo mata el e2e").

## Gates (task 4.1)

Verbatim from `.gitlab/ci/lint.yml`: `uv run ruff check .` rc=0; `uv run ruff format --check .` rc=0
(451 files); `uv run mypy src` rc=0 (203 files); `uv run lint-imports` rc=0 (3 kept, 0 broken);
`npm run lint` rc=0; `npm run typecheck` rc=0. Focused vitest after the last commit: 17/17 files
with assertions, 204 passed.

## Remaining tasks

4.2 (full suite once, the orchestrator) and 4.5 (`task ci:validate`). The survivor above is
declared and not fixed.

# Full suites (tasks 4.2 and 4.5), recorded at verify

Produced by the orchestrator once, against the code that ships (HEAD `634e840`); cited here by
the verify pass, which ran nothing itself.

| Gate | Result |
|---|---|
| Backend, full (`--no-cov`, `KB_REQUIRE_INTEGRATION=1`, split by ordered file list, memory-ceiling files apart) | 2059 + 304 + 235 + 298 + 16 = **2912 passed, 1 deliberate skip, 0 failed** |
| Frontend `test:coverage` | **178/178 files with assertions, 1760 passed + 2 skipped**; statements 92.41%, branches 86.57% |
| `task ci:validate` (4.5) | rc 0, no new unresolved citations |
| Static gates backend + frontend (4.1) | green (batch 3 above) |
| Playwright, full suite | run by the orchestrator in background; **not recorded at verify time**. The two `chat-single-scroller` tests were green in batch 3 (2 passed) |

## User decision: no `(org_id, file_id)` index

The state-query cost reported in batch 1 (Parallel Seq Scan over the whole `drive_file_state`,
17.6-20.6 ms at 200k rows) was decided by the user: **no index**. An index is a migration and
would move the change to the Grande lane. Accepted debt: the query runs only for pages with an
event that has no `file_name` (events written before this change, or with an empty state path),
and its cost grows with the whole table, not with the page. Revisit if `drive_file_state` grows
by an order of magnitude or the log is read on a hot path; the cheap variant (`drive_id =
ANY(...)`, 0.8 ms, no migration) needs a `drive_id` per event and changes the semantics.

## Suite completa de Playwright (cierra WARNING-1 del verify)

- `npm run test:e2e` (apps/frontend), corrida por el orquestador el 2026-09-25: **21 passed** en 1,1 min, rc=0, sin flaky ni skipped.
