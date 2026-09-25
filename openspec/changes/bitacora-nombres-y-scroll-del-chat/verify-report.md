# Verify report: bitacora-nombres-y-scroll-del-chat

**Branch**: `feat/bitacora-nombres-y-scroll-del-chat` - **HEAD verified**: `634e840` (clean tree)
**Mode**: read-only pass. This agent executed no tests, suites or gates (two earlier verify agents
died on the watchdog waiting for commands); runtime evidence is cited from the runs of the
orchestrator against the same HEAD. Strict TDD cycle evidence is taken from `apply-progress.md`
(RED observed per unit, batches 1-3).
**Verdict**: **PASS WITH WARNINGS** (0 CRITICAL, 1 WARNING, 4 SUGGESTION)

## 1. Runtime evidence (cited, not re-run)

| Gate | Result |
|---|---|
| Backend full suite (`--no-cov`, `KB_REQUIRE_INTEGRATION=1`, split + memory apart) | 2059 + 304 + 235 + 298 + 16 = **2912 passed, 1 deliberate skip, 0 failed** |
| Frontend `test:coverage` | **178/178 files, 1760 passed + 2 skipped**; statements 92.41%, branches 86.57% (gate 80) |
| `task ci:validate` | rc 0, no new unresolved citations |
| Static gates (ruff check/format, mypy, lint-imports, npm lint, typecheck) | green (apply-progress batch 3) |
| Scoped mutation | 42 runs, 1 survivor (`relative` on the transcript), reclassified as defence; MUST lowered to explanation in `8f44811` |
| Review | 1 lens (reliability, high): 0 severe, 4 `info`, all fixed (`reviews/ledger.md`) |
| Playwright full suite | **running at the orchestrator, not recorded here**. Focused `chat-single-scroller` (2 tests) green in batch 3 |

## 2. Task completeness

20/20 `[x]`. Tasks 4.2 and 4.5 were marked at verify with the numbers above; `apply-progress.md`
gained a "Full suites" section and the no-index decision. Every other task has TDD evidence
(RED seen, GREEN, triangulation) in `apply-progress.md`, and every unit has a commit.

## 3. Spec compliance matrix

All 32 test names cited by the three deltas resolve in the tree (grep over `def`/`it`/`test`,
including `it.each`/`test.each`). Assertions were read for each new verifier.

### api-endpoints (2 ADDED, 7 scenarios)

| Requirement / scenario | Code | Verifier (file) | Status |
|---|---|---|---|
| name: event wins over state | `resolve_event_file_name` (`application/services/drive_sync_events.py`) | `test_the_event_name_wins_over_the_current_state_name` (integration listing) | COMPLIANT |
| name: old event falls to state or null, latest `last_seen_at` | `_SELECT_STATE_PATHS` `DISTINCT ON ... ORDER BY file_id, last_seen_at DESC` | `test_an_old_event_without_a_name_falls_back_to_the_state_name_or_null` (fresh row between two stale; ASC and no-order mutants die) | COMPLIANT |
| name: one query per page, org-scoped, zero when all named | `list_events`: `unnamed` set, same `engine.begin()` after `_tenant_connection` | `test_state_names_are_read_in_one_query_per_page_within_the_org` (asserts 1 statement, other org excluded, empty when named) | COMPLIANT |
| name: pure precedence | `resolve_event_file_name` (non-str/empty payload falls through; `or None` for trailing slash) | `test_event_file_name_precedence_is_payload_then_state_then_null` (7 cases; required mutants killed) | COMPLIANT |
| schedule: cron and response share the constant | `drive_sync_schedule.DRIVE_SYNC_CRON_MINUTES`; `worker_settings.py:698`; router `_sync_schedule()` | `test_the_drive_sync_cron_runs_on_the_published_schedule`, `test_worker_settings_registers_the_drive_sync_cron` | COMPLIANT |
| schedule: enabled needs both conditions | `drive_sync_is_scheduled` = `enabled and bool(sweep_dsn)` | `test_sync_schedule_enabled_requires_the_flag_and_the_sweep_dsn` + endpoint `flag-off`/`no-sweep-dsn`/`both-off` (and/or and single-condition mutants killed) | COMPLIANT |
| schedule: sorted minutes on the wire | `sorted(DRIVE_SYNC_CRON_MINUTES)` | `test_drive_sync_events_response_carries_the_sync_schedule` (asserts `[5, 20, 35, 50]`) | COMPLIANT |

The API does not import `worker_settings` (constant in a pure `application/` module; import-linter green).

### drive-sync-event-log (2 ADDED + 1 MODIFIED, 12 scenarios)

| Requirement / scenario | Code | Verifier | Status |
|---|---|---|---|
| 19 codes carry the name at emission | `FILE_EVENT_CODES = EVENT_CODES - FILELESS_EVENT_CODES`; `_file_name(..., file)` at 16 sites | `test_every_file_event_carries_the_file_name_it_had_when_emitted` (anti-vacuity: scenarios == `FILE_EVENT_CODES`; state and Drive names differ since `fa17e7c`; 16/16 site mutants killed) | COMPLIANT |
| no Drive file: name from state; empty path omits key | state fallback | `test_a_file_event_without_the_drive_file_takes_the_name_from_the_state` (both `plan.pdf` and empty path, key absent) | COMPLIANT |
| declaration: 19 yes, 6 no | `EVENT_PAYLOAD_KEYS` | `test_exactly_the_file_event_codes_declare_file_name` (families enumerated literally, not counted) | COMPLIANT |
| `dispatched` stores Drive name | `_dispatch_one` | `test_dispatched_records_the_drive_name_not_the_source_display_name` (`Informe` vs source `Informe.docx`) | COMPLIANT |
| schedule text derived from minutes | `lib/driveSyncSchedule.ts` `describeSyncSchedule` (circular gaps; empty list returns null) | `test_sync_schedule_text_derives_the_interval_from_the_minutes` (incl. `{0,30}` and the empty list) | COMPLIANT |
| text visible without run header | page: `scheduleText` outside `newestEvent` | `test_drive_sync_log_shows_the_schedule_even_without_the_run_header` | COMPLIANT |
| off says "apagada" | disabled branch first | `test_drive_sync_log_says_when_the_automatic_sync_is_off` (and no "Corre cada"; no collection means no request and no text) | COMPLIANT |
| MODIFIED table: 3 EXISTENTE scenarios | unchanged | `..._both_the_failure_and_the_recovery_rows`, `..._a_single_events_table_with_a_run_header`, `..._severity_is_readable_without_colour` | COMPLIANT |
| file column: name + ID secondary, null shows ID, dash without file | `DriveSyncEventsTable.tsx` cell; `PAYLOAD_KEYS_SHOWN_ELSEWHERE` | `test_drive_sync_log_file_column_shows_the_name_with_the_drive_id_as_secondary`, `..._the_moment_in_utc_and_the_file_of_each_row` | COMPLIANT |
| third-party name rendered as text | no `dangerouslySetInnerHTML` in the screen (only a docblock mention) | `test_drive_sync_log_renders_third_party_text_as_text_not_as_markup` (changed behaviour, same name) | COMPLIANT |

The MODIFIED block was diffed against the base: every base paragraph and scenario is kept; only
additions (name rule, "nombre de archivo" in the render-safety sentence, two scenarios).

### frontend-app-shell (1 ADDED + 1 MODIFIED, 10 scenarios)

| Requirement / scenario | Code | Verifier | Status |
|---|---|---|---|
| single scroller: document and `<main>` do not move, transcript at end, composer in viewport | `ChatPanel.tsx`: root `h-full min-h-0`, `chat-transcript` with `overflow-y-auto`, composer in a `shrink-0` wrapper outside; pages `overflow-hidden` + wrapper `flex-1 min-h-0` without `overflow-y-auto` | Playwright `test_chat_has_a_single_scroller_and_the_main_never_moves` (red measured against the old tree: document 3472 > 720) and `test_chat_conversation_route_has_a_single_scroller_and_the_main_never_moves` (red without `min-h-0`) | COMPLIANT (focused e2e green in batch 3; full Playwright pending, see WARNING-1) |
| scroll the transcript, never `scrollIntoView` | `transcript?.scrollTo({ top: scrollHeight, behavior: "smooth" })`; no `scrollIntoView` call in `app/`, `components/`, `lib/`, `hooks/`; polyfill removed from `vitest.setup.ts` | `test_chat_panel_scrolls_its_transcript_without_scroll_into_view` (`scrollHeight = 4321`; the `top: 0` mutant dies) | COMPLIANT |
| unmounted panel announces nothing | `isMountedRef` guard in `onSuccess` | `test_chat_panel_does_not_announce_the_adoption_after_unmount` + `test_chat_panel_still_announces_the_adoption_while_mounted` | COMPLIANT |
| assistant starts at top when it overflows | `ProjectAssistantPanel.tsx`: region `overflow-y-auto` without `justify-center`, child `my-auto` | `test_project_assistant_panel_content_starts_at_the_top_when_it_overflows` (textual; mutation-verified) | COMPLIANT |
| MODIFIED scrollbar: 5 inherited scenarios | unchanged | `test_no_app_shell_page_declares_its_own_horizontal_gutter`, `test_gutter_detector_catches_a_page_root_component_that_redeclares_the_gutter`, `test_the_content_gutter_lives_on_the_scroller_not_on_its_container`, `test_the_shell_still_owns_the_single_side_gutter`, `test_no_app_shell_page_declares_its_own_viewport_height`; diff inspection | COMPLIANT |
| bounded page does not overflow `<main>` | as above | shares both Playwright tests | COMPLIANT |

MODIFIED block diffed against base: only the "único scroller" sentence is replaced (with a
Previously line), plus the bounded-page exception, one sentence in the diff-inspection scenario
and one new scenario. Nothing lost.

**Totals**: 5 ADDED + 2 MODIFIED requirements, 29 scenarios, all COMPLIANT on cited runtime evidence.

## 4. User decisions

| Decision | In the code | Status |
|---|---|---|
| Name at the moment of each event: payload first, current name only for old events, null never the ID | `resolve_event_file_name` + repository fallback; the `or row.file_id` mutant in `_to_record` is killed | Honoured |
| Sync frequency visible, and "apagada" when off | `sync_schedule` on the wire; `describeSyncSchedule`; text outside the run header | Honoured |
| Chat with a single scroller (neither document nor `<main>` moves) | D5 + e2e on both routes | Honoured |
| **No `(org_id, file_id)` index** | the query runs a Parallel Seq Scan over the whole table (17.6-20.6 ms at 200k rows), only for pages with an unnamed event | Honoured; debt now recorded in `apply-progress.md` (section "User decision: no index") and here |

## 5. Archive readiness

- Normative text outside blocks: **none** (0 `MUST` lines before the first ADDED/MODIFIED heading in the three deltas; preambles are rationale only).
- Both MODIFIED anchors exist in the base specs (`drive-sync-event-log:433`, `frontend-app-shell:762`).
- Renamed test: `test_chat_panel_does_not_scroll_after_unmount` became `test_chat_panel_does_not_announce_the_adoption_after_unmount`. No other reference to the old name in `openspec/specs` or `apps/`; merging the delta resolves the only citation.
- Tests whose behaviour changed without rename (for the archive note): `test_drive_sync_log_renders_third_party_text_as_text_not_as_markup`; `test_drive_sync_events_response_carries_no_total_count` and `test_drive_sync_events_never_leak_credential_config` (key sets widened; their base scenarios in `api-endpoints:2248-2261` stay true as written); `test_the_projections_carry_exactly_the_declared_columns` for `DriveSyncEventRecord`; the five B2 payload-pinning tests listed in apply-progress batch 1.
- After merging, re-grep line-number citations in the three base specs (tasks.md, "Para el archive").

## 6. Issues

### CRITICAL
None.

### WARNING
- **WARNING-1**: the full Playwright suite (part of task 4.2) has no recorded result at verify time. Only the focused `chat-single-scroller`, `analyst-flow` and `conversation-rename` runs are evidenced. Archive should wait for the green full run from the orchestrator.

### SUGGESTION
- **SUGGESTION-1**: at archive, flip the "a crear" markers of the delta to EXISTENTE for the tests this change created; the MODIFIED `frontend-app-shell` block also carries two inherited stale "a crear" markers (`test_gutter_detector_catches_a_page_root_component_that_redeclares_the_gutter`, `test_the_content_gutter_lives_on_the_scroller_not_on_its_container`), both of which exist.
- **SUGGESTION-2**: the `relative` survivor is declared and the MUST was lowered correctly; if an `sr-only` descendant is ever rendered inside the transcript, add the e2e measurement then.
- **SUGGESTION-3**: the index debt has a concrete revisit trigger (table growth by an order of magnitude); the no-migration `drive_id = ANY(...)` variant measured 0.8 ms.
- **SUGGESTION-4**: `tests/e2e/tsconfig.json` does not resolve `@/types/api` (TS2307, apply-progress batch 2); out of scope, worth a follow-up.
