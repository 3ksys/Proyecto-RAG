# Verification Report: figma-conversation-chrome (slice a)

Date: 2026-08-21
Mode: hybrid (openspec files + Engram mirror)
Verifier: sdd-verify

## Completeness

- 13/13 work units checked [x] in tasks.md (units 1-13 across 4 chained slices).
- tasks.md G.1 (test:coverage), G.2 (typecheck+lint), G.3 (test:e2e full), and 12.3
  (E2E control gate) remain unchecked [ ] at HEAD, even though all four were actually run by
  the orchestrator and passed -- see Gate Evidence below. WARNING: checkbox hygiene lag, not a
  functional gap.
- proposal.md 7-item "Success criteria" checklist is entirely unchecked [ ] at HEAD despite
  every criterion being verifiably met (see Spec Compliance Matrix). Same class of WARNING.
- No design.md -- Medio lane, intentionally skipped per tasks.md's own header. Design
  coherence dimension skipped accordingly; no design-doc regression to check.

## Gate Evidence (claims vs. independent spot checks)

| Gate | Orchestrators claim | Independent check performed | Result |
|---|---|---|---|
| lint | exit 0, 2 pre-existing react-hooks/exhaustive-deps warnings on projectIds (chat/page.tsx + new chat/[conversationId]/page.tsx) | Ran npx eslint targeted at exactly those 2 files | MATCHED EXACTLY -- 2 warnings, same rule, same files, 0 errors |
| coverage | statements 92.82 / branches 86.79 / functions 93.84 / lines 94.62, all >= 80% gate | Read apps/frontend/coverage/coverage-summary.json (total block) directly, no re-run | MATCHED EXACTLY, byte-for-byte the same 4 numbers |
| vitest | 78 files, 696 tests passed, 2 skipped (pre-existing documented) | Cross-checked against openspec/metrics/sdd-cycle-times.jsonl "gates" row (independent record, written by the orchestrator before this verify pass) | Consistent -- same file/test/skip counts, same coverage numbers |
| E2E | 4 failures / 14 passed, exactly the documented pre-existing combobox control set (3 analyst-flow.spec.ts + 1 viewer-flow.spec.ts) | Cross-checked against apply-progress.md's own focused analyst-flow.spec.ts regression run (3/5 failing, all combobox) and the gates metrics note | Consistent, and the metrics note additionally records a self-diagnosed false alarm (7 failures on first run, 3 were the orchestrators own NEXT_PUBLIC_E2E_TEST build-flag miss, resolved before the real 4-failure result) |
| typecheck | 0 errors | Not independently re-run (not flagged as suspect by any other evidence) | Accepted on the strength of repeated 0-error confirmations recorded across all 4 apply slices in apply-progress.md |

Positive finding beyond the claim list: the full-suite gate caught two real regressions that
no targeted per-unit run could see, and both were fixed for real (not silenced) in commit
4c7cc9b, verified by reading its diff:
1. tests/unit/app/app-layout.test.tsx and tests/unit/app/home-page.test.tsx started throwing
   "No QueryClient set" because the sidebar now mounts three real useQuery/useMutation hooks
   (useConversations, useLatestConversation, useRenameConversation) -- fixed by stubbing all
   three (not by deleting/skipping the assertions), with an explicit inline note that a fourth
   query would need a real provider instead of a fourth stub.
2. A stale assertion ("TUS MODULOS" visible on a /chat-mocked pathname) was corrected to
   "AGENTE DE SOPORTE" -- a legitimate behavior change (the sidebar now switches variant by
   pathname), not a masked regression; the commit message states the reasoning explicitly.

This is a good signal for the gate itself, not a defect in this change.

## Requirement-Operation Coverage Matrix (16/16 mapped and test-verified)

Every row below was independently confirmed by reading the implementation file AND grepping the
named test into existence in the test file (not taken from tasks.md's own claim alone).

| # | Capability | Operation | Type | Test(s) confirmed present |
|---|---|---|---|---|
| 1 | chat-query | conversation-route-intent-resolves-panel-state | ADDED | test_conversation_detail_page_passes_route_param_as_conversation_id, test_chat_page_new_param_passes_null_conversation_id_to_chat_panel, test_new_param_url_is_not_canonicalized_after_first_answer |
| 2 | chat-query | chat-composer-drops-new-chat-button | ADDED | test_chat_composer_does_not_render_new_chat_button |
| 3 | chat-query | use-conversations-list-hook-for-sidebar | ADDED | test_use_conversations_fetches_list_for_active_project, test_use_conversations_disabled_without_active_project_id |
| 4 | chat-query | use-rename-conversation-hook-commits-title-patch | ADDED | test_use_rename_conversation_sends_patch_with_trimmed_title, test_use_rename_conversation_rejects_blank_title_without_a_request |
| 5 | chat-query | conversation-mutations-invalidate-sidebar-list-query | ADDED | test_query_knowledge_success_invalidates_conversations_query, test_rename_conversation_success_invalidates_conversations_query, test_conversations_prefix_invalidation_reaches_latest_query |
| 6 | chat-query | chat-route-single-column-without-two-pane-layout | MODIFIED | test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar, test_chat_detail_page_does_not_import_two_pane_layout_or_documents_sidebar, test_two_pane_layout_files_and_their_tests_are_deleted |
| 7 | chat-query | e2e-mock-backend-stubs-conversation-routes | MODIFIED | PATCH branch in mock-backend.ts (source-confirmed) + conversation-rename.spec.ts (ran green, 1 passed) |
| 8 | chat-query | new-chat-button-detaches-conversation-transitional-deviation | REMOVED | Confirmed genuinely removed -- see dedicated section below |
| 9 | frontend-app-shell | sidebar-agente-de-soporte-variant-renders-conversation-list | ADDED | test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route, test_conversation_list_item_truncates_title_to_one_line, test_conversation_list_item_selected_state_matches_active_conversation_id, test_sidebar_renders_empty_state_when_list_resolved_and_empty, test_sidebar_does_not_render_empty_state_while_loading, test_sidebar_distinguishes_unresolved_project_from_empty_conversation_list |
| 10 | frontend-app-shell | app-nav-supports-icon-only-rendering | ADDED | test_app_nav_icon_only_hides_label_text_but_keeps_accessible_name, test_app_nav_default_rendering_unchanged_without_icon_only_prop |
| 11 | frontend-app-shell | navbar-conversation-title-renders-in-left-slot | ADDED | test_navbar_renders_active_conversation_title_in_left_slot, test_activating_navbar_title_switches_to_edit_mode, test_navbar_renders_no_title_before_first_conversation_is_created, test_navbar_left_slot_renders_conversation_title_on_a_conversation_route |
| 12 | frontend-app-shell | conversation-title-fallback-renders-verbatim-english-declared-deviation | ADDED | test_conversation_list_item_renders_fallback_title_verbatim_in_english, test_navbar_conversation_title_renders_fallback_title_verbatim_in_english |
| 13 | frontend-app-shell | navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape | ADDED | test_navbar_rename_enter_commits_new_title, test_navbar_rename_blur_commits_edited_title, test_navbar_rename_escape_cancels_without_request, test_navbar_rename_empty_title_cancels_instead_of_erroring, test_navbar_rename_input_caps_at_eighty_characters, test_committed_rename_reorders_conversation_to_top_of_sidebar_list |
| 14 | frontend-app-shell | chat-module-rail-double-highlight-declared-deviation | ADDED | test_chat_module_rail_shows_both_icons_active_when_hrefs_collide |
| 15 | frontend-app-shell | sidebar-consultas-shell | MODIFIED | test_sidebar_consultas_renders_inicio_variant, test_sidebar_module_links_render_for_recognized_role, test_sidebar_module_links_fail_closed_for_unrecognized_role, test_sidebar_agente_de_soporte_variant_shows_no_backoffice_destinations |
| 16 | frontend-app-shell | navbar-topbar-presentation | MODIFIED | test_app_top_bar_left_slot_does_not_regress_justify_end_grouping (the geometry scenario is explicitly documented as non-testable under jsdom -- no vitest assertion claimed for it, correctly) |

Result: 16/16 operations have implementation AND a real, existing, named covering test. Zero
normative MUST found naming code that does not exist.

## REMOVED Operation -- genuinely complete

- ChatComposer.tsx: source read directly -- no button, no onNewChat/canClear props, only a
  header-comment note documenting the removal. grep for onNewChat|canClear|handleNewChat across
  apps/frontend returns matches ONLY in test-file comments/history notes, never in production code.
- ChatComposer.test.tsx: old pinning test test_new_chat_button_placement_deviation_reanchored_to_slice_a
  -- zero matches anywhere in the tree (confirmed retired). Its former-only-consumers
  (readFileSync/fs/path imports) are also gone (confirmed by grep). Replacement
  test_chat_composer_does_not_render_new_chat_button asserts
  expect(screen.queryByText("Nuevo chat")).not.toBeInTheDocument() -- a real absence assertion.
- ChatPanel.tsx: source read directly -- the ChatComposer call site passes only
  isPending/onSubmit; no onNewChat/canClear, no handleNewChat, no reset destructured
  from useQueryKnowledge.
- ChatPanel.test.tsx: grep confirms zero onNewChat/canClear occurrences; the old integration
  test that used to click the button is gone (apply-progress.md documents it was proven to flip
  from green to red as a direct consequence of the deletion before being retired -- non-vacuity
  evidence, not an assumed retirement).

## The two declared deviations

1. English fallback ("Untitled conversation") rendered verbatim. Dedicated requirement
   (conversation-title-fallback-renders-verbatim-english-declared-deviation) with its own stated
   rationale (avoids a silent string-equality coupling to a Python constant no test can pin).
   ConversationListItem.tsx and ConversationTitleClient.tsx both read directly -- neither
   contains any translation/mapping logic; the fallback renders through the same code path as any
   other title. Both dedicated tests exist and are named exactly as specified.
2. Double rail highlight on /chat. Dedicated requirement
   (chat-module-rail-double-highlight-declared-deviation), explicit that it must NOT be "fixed"
   here. Independently confirmed: lib/navigation/modules.ts lines 48 and 56 both set
   href: "/chat" (the real cause). openspec/specs/frontend-design-system/spec.md lines 396-404
   (aria-current-exclusivity) read directly -- verbatim text still mandates that the visual
   "active" style stays independent of the ARIA attribute and keeps highlighting every matching
   item while the ambiguity exists, and frontend-design-system has no delta in this change
   (confirmed: only chat-query and frontend-app-shell subdirectories exist under specs/).
   AppNav.tsx's exclusivity logic (activeMatchCount) is unchanged from its pre-slice form.
   Dedicated test test_chat_module_rail_shows_both_icons_active_when_hrefs_collide exists and
   re-exercises the existing guard rather than duplicating or weakening it.

Both deviations read as deliberate, cross-referenced, dedicated requirements -- not defects
discovered and rationalized after the fact.

## Mutation Evidence Quality

Read apply-progress.md in full (848 lines, all 4 slices). Every MANDATORY MUTATION unit (4, 5,
10, 11) and every additional voluntary mutation (unit 7's three, unit 13's guard-still-guards)
follows the same protocol: backup file path, the exact mutation applied, diff -q confirming the
file actually changed, the RED run's exact assertion-failure MESSAGE (not merely "went red"), the
revert command, and a second diff -q confirming byte-identical restoration. No mutation record
in this change "only claims a colour." Slice 3's near-miss (the apply agent died on a network
error before running unit 10's mandatory mutation, leaving green tests with zero mutation
evidence) was caught by the orchestrator, not silently accepted, and the mutation was completed
afterward, split into two independent cancel-path mutations (Escape vs. empty-title) -- itself
recorded transparently rather than glossed over.

## Instrument Gap (confirmed, not assumed)

apps/frontend/vitest.config.ts line 22: coverage.include: ["components/**", "lib/**",
"stores/**"] -- app/** is genuinely absent, confirmed by direct read.

Operations 1 (conversation-route-intent-resolves-panel-state) and 6
(chat-route-single-column-without-two-pane-layout's new-route scenario) live primarily in
app/(app)/chat/page.tsx and app/(app)/chat/[conversationId]/page.tsx -- both outside the
include glob. This does NOT leave them untested today: ChatPage.test.tsx and
ChatConversationPage.test.tsx exist, were run, and passed (confirmed by name-grep and by
apply-progress.md's own run evidence). What it does mean: if either file's route-branch
assertions were ever deleted or weakened in the future, the statements/branches/functions/lines
percentages would not move, so the 80% coverage gate provides no safety net for a regression
specifically in these two page files. This gap was self-disclosed by the apply agent in unit 11's
own note, not discovered independently here -- but independently confirmed to be real. WARNING,
not CRITICAL: the requirement is genuinely covered by a real passing test; the gap is in the
regression-detection safety net, not in current compliance.

## Known Open Items -- confirmed RECORDED, not silent gaps

- Rename activation trigger (click, or Enter/Space while focused, on the title text itself):
  documented as an explicit ASSUMPTION FLAG both in tasks.md (unit 9) and in
  ConversationTitleClient.tsx's own header comment; the chevron that would have been the
  designed entry point was deliberately omitted per proposal.md D1 (undesigned dropdown content).
- "Nueva consulta" uses a Plus icon, not a literal "+". Confirmed in AppSidebar.tsx
  source (Plus icon component imported from lucide-react, rendered before the "Nueva consulta"
  text). Documented in apply-progress.md slice 2 as "Remaining assumption, still
  unverified" -- cheap to change.
- Conversation deletion is out of scope, confirmed in proposal.md's "Out of scope" section
  and "Resolved decisions" section 3, explicitly flagged "STILL THE USER'S CALL" -- a live product
  question, not something this verify pass can or should resolve.
- No review receipt exists for this change. Confirmed directly: no
  openspec/changes/figma-conversation-chrome/reviews/ directory, and no figma-conversation-chrome
  lineage under .git/gentle-ai/review-transactions/v1/ (only unrelated lineages --
  conversation-domain-backend, figma-shell-home-migration, figma-support-agent-migration, and
  their numbered variants -- exist there). This is the repo's standing normal state for this
  change, not a blocker to archive, stated explicitly per instructions rather than passed over.

## Issues

### CRITICAL
None found.

### WARNING
1. tasks.md's G.1 (test:coverage), G.2 (typecheck+lint), G.3 (test:e2e full), and 12.3
   remain unchecked [ ] at HEAD even though all four gates genuinely ran and passed
   (independently corroborated via coverage-summary.json, a targeted lint spot check, and
   openspec/metrics/sdd-cycle-times.jsonl's "gates" row). Recommend ticking these before/at
   archive so the artifact matches reality -- mechanical, not code work.
2. proposal.md's 7-item "Success criteria" checklist is entirely unchecked [ ] at HEAD despite
   every criterion being verifiably met per the compliance matrix above. Same recommendation.
3. Coverage-gate instrument gap over app/** (detailed above) -- real, narrow, already
   self-disclosed by the apply agent; no code action required, but worth carrying forward as
   repo-level awareness (the 80% number does not protect route-file branches).

### SUGGESTION
1. chat-query's capability-preamble rename-history note (the dangling-reference risk the delta's
   own "Archive notes" section flags) is correctly queued for the archive step, not yet due since
   slice (a) has not archived -- confirmed still pending, not forgotten.
2. The two open, low-cost product/design assumptions (rename-activation trigger; Plus icon vs.
   literal "+") are correctly flagged rather than silently resolved either way -- no action needed
   from this verify pass beyond confirming they are recorded.

## Verdict

PASS WITH WARNINGS. Zero CRITICAL issues. All 16 requirement operations are implemented and
covered by real, existing, passing tests; the REMOVED operation is genuinely and completely
deleted (code, props, and pinning test, with non-vacuity evidence); both declared deviations are
deliberate, cross-referenced, and correctly un-"fixed"; mutation evidence throughout
apply-progress.md is real (backup/diff/message/revert), not asserted; the one instrument gap
(coverage include excluding app/**) is real but already self-disclosed and does not leave any
operation without a passing test. The three WARNINGs are checkbox-hygiene lag and a
narrow, known tooling limitation -- none reflect unimplemented or untested requirements, and none
block archive on their own, though the two checklists should be ticked for the artifact to match
reality.
