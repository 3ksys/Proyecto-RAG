# Tasks: Conversation chrome (slice a)

Lane: Medio — no `design.md` (intentionally skipped). No backend work: list/detail/rename
endpoints are already shipped and archived (`conversation-domain-backend`). Strict TDD: every
unit orders a failing test before the code that makes it pass; RED and GREEN are never the same
task. `guards` below = `tests/unit/token-ledger.test.ts`, `tests/unit/no-light-mode-tokens.test.ts`,
`tests/unit/token-contrast.test.ts`, `tests/unit/components/text-field.test.tsx` — include them in
every targeted vitest run.


## Delivery: 4 chained slices (decided 2026-08-21)

The tasks phase forecast ~1750-2000 authored lines and proposed 7 chained PRs. The user chose a
chain; it is grouped into FOUR slices rather than seven, because seven review cycles for a single
reviewer costs more than it protects.

| Slice | Units | Delivers |
|---|---|---|
| 1 | 2, 3, 4, 5 | list + rename hooks, the sidebar invalidation, `AppNav` icon-only mode |
| 2 | 6, 7, **1** | list-item molecule, sidebar variant composition, THEN delete `＋ Nuevo chat` |
| 3 | 8, 9, 10 | `AppTopBar.leftSlot`, conversation title, inline rename edges |
| 4 | 11, 12, 13 | `chat/[conversationId]` route, E2E, text-field debt |

### Correction to the unit ordering — do not revert it

Unit 1 (delete `＋ Nuevo chat`) is listed with NO dependencies. That is true of the code and FALSE
of the product: landing it before the sidebar's `+ Nueva consulta` exists leaves the user with no
way to start a new conversation at all. It is therefore scheduled INSIDE slice 2, after unit 7.

This is the same hazard slice (b)'s D4 avoided when it kept the button and changed only its
semantics. A dependency graph built from imports does not see it; only the product does.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | ~1750-2000 (13 work units → 7 chained PRs, ~200-300 lines each) |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | PR1→PR7, feature-branch chain (see table below) |
| Delivery strategy | assumed `ask-on-risk` (not supplied to this phase — orchestrator to confirm) |
| Chain strategy | feature-branch-chain |

```text
Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: feature-branch-chain
400-line budget risk: High
```

Calibration note: slice (b) forecast 520-620 lines and shipped as one PR by explicit user choice.
This slice's forecast is ~3x that because it adds 2 new organisms, 1 new molecule, 2 new hooks, 1
new dynamic route, a new E2E spec, and unrelated debt paydown — genuinely more surface, not a
padded estimate. Recommendation: chain. If the user again chooses one PR, that is their call to
make explicitly, not a default.

### Suggested Work Units

| Unit | Goal | PR | Focused test command (from `apps/frontend`) | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| 1 | Retire `＋ Nuevo chat` | PR1 | `npx vitest run tests/unit/ChatComposer.test.tsx` + guards | N/A (vitest/jsdom; no Docker/backend) | Revert `ChatComposer.tsx` + its test; nothing else references the button |
| 2 | `useConversations` list hook | PR1 | `npx vitest run tests/unit/useConversations.test.ts` + guards | N/A | Delete `useConversations.ts` + its test; unused until Unit 7 |
| 3 | `useRenameConversation` hook | PR1 | `npx vitest run tests/unit/useRenameConversation.test.ts` + guards | N/A | Delete both files; unused until Unit 10 |
| 4 | `useQueryKnowledge` invalidates conversations | PR1 | `npx vitest run tests/unit/lib/api/useQueryKnowledge.test.ts` + guards | N/A | Revert the `onSuccess` diff in `useQueryKnowledge.ts` + test additions |
| 5 | `AppNav` icon-only mode | PR2 | `npx vitest run tests/unit/AppNav.test.tsx` + guards | N/A | Revert `AppNav.tsx` + test; default (no `iconOnly`) behaviour unaffected |
| 6 | `ConversationListItem` molecule | PR2 | `npx vitest run tests/unit/components/ConversationListItem.test.tsx` + guards | N/A | Delete both files; unused until Unit 7 |
| 8 | `AppTopBar.leftSlot` | PR2 | `npx vitest run tests/unit/AppTopBar.test.tsx` + guards | N/A | Revert `AppTopBar.tsx` + test; no consumer yet |
| 7 | Sidebar variant composition | PR3 | `npx vitest run tests/unit/AppSidebar.test.tsx tests/unit/components/AppSidebarClient.test.tsx` + guards | N/A | Revert `AppSidebar.tsx`/`AppSidebarClient.tsx`; degrades to slice (b)'s single sidebar |
| 9 | `ConversationTitleClient` display + activation | PR4 | `npx vitest run tests/unit/components/ConversationTitleClient.test.tsx tests/unit/components/AppTopBarClient.test.tsx` + guards | N/A | Revert the new component + its `AppTopBarClient.tsx` wiring |
| 10 | Inline rename commit/cancel edges | PR5 | `npx vitest run tests/unit/components/ConversationTitleClient.test.tsx` + guards | N/A | Revert the edit-mode diff only; display mode (Unit 9) stays intact |
| 11 | Route wiring (`/chat/[conversationId]`, `?new=1`) | PR6 | `npx vitest run tests/unit/ChatConversationPage.test.tsx tests/unit/ChatPage.test.tsx` + guards | N/A | Delete the new page; revert the search-param read in `chat/page.tsx` — degrades to slice (b) exactly (proposal's own rollback plan) |
| 12 | E2E PATCH stub + rename spec | PR7 | `npm run test:e2e -- conversation-rename` | Playwright + `mock-backend.ts`; no Docker/live backend | Revert the PATCH route + delete the new spec file |
| 13 | Text-field debt paydown (VER-009, FIXVAL-001/002) | PR7 | `npx vitest run tests/unit/components/text-field.test.tsx tests/unit/token-ledger.test.ts` + guards | N/A | Fully independent of every other unit — revertable alone, reorderable to ship first |

Dependencies: 7 needs 2, 5, 6. 9 needs 8. 10 needs 9, 3. 12 needs 7, 10, 11. 13 is independent
(can move to any PR, including first). PR base chain: PR1 → PR2 → PR3 → PR4 → PR5 → PR6 → PR7
(tracker branch `figma-conversation-chrome`, merges to `dev`). Unit 11 has no real dependency on
3-4-8-9-10 and could be pulled earlier/parallelised if the user prefers a non-linear chain.

## Requirement Coverage Map (all 16 operations)

| # | Capability | Operation | Type | File(s) | Task(s) |
|---|---|---|---|---|---|
| 1 | chat-query | conversation-route-intent-resolves-panel-state | ADDED | `chat/[conversationId]/page.tsx`, `chat/page.tsx` | 11.1-11.4 |
| 2 | chat-query | chat-composer-drops-new-chat-button | ADDED | `ChatComposer.tsx` | 1.1-1.2 |
| 3 | chat-query | use-conversations-list-hook-for-sidebar | ADDED | `lib/api/useConversations.ts` | 2.1-2.2 |
| 4 | chat-query | use-rename-conversation-hook-commits-title-patch | ADDED | `lib/api/useRenameConversation.ts` | 3.1-3.2 |
| 5 | chat-query | conversation-mutations-invalidate-sidebar-list-query | ADDED | `useQueryKnowledge.ts`, `useRenameConversation.ts` | 3.1-3.2, 4.1-4.4 |
| 6 | chat-query | chat-route-single-column-without-two-pane-layout | MODIFIED | `chat/[conversationId]/page.tsx` | 11.1-11.2 |
| 7 | chat-query | e2e-mock-backend-stubs-conversation-routes | MODIFIED | `mock-backend.ts`, `conversation-rename.spec.ts` | 12.1-12.2 |
| 8 | chat-query | new-chat-button-detaches-conversation-transitional-deviation | REMOVED | `ChatComposer.tsx` | 1.1-1.2 |
| 9 | frontend-app-shell | sidebar-agente-de-soporte-variant-renders-conversation-list | ADDED | `AppSidebar.tsx`, `AppSidebarClient.tsx`, `ConversationListItem.tsx` | 6.1-6.2, 7.1-7.3 |
| 10 | frontend-app-shell | app-nav-supports-icon-only-rendering | ADDED | `AppNav.tsx` | 5.1-5.3 |
| 11 | frontend-app-shell | navbar-conversation-title-renders-in-left-slot | ADDED | `ConversationTitleClient.tsx`, `AppTopBarClient.tsx` | 9.1-9.2 |
| 12 | frontend-app-shell | conversation-title-fallback-renders-verbatim-english-declared-deviation | ADDED | `ConversationListItem.tsx`, `ConversationTitleClient.tsx` | 6.1-6.2, 9.1-9.2 |
| 13 | frontend-app-shell | navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape | ADDED | `ConversationTitleClient.tsx` | 10.1-10.3 |
| 14 | frontend-app-shell | chat-module-rail-double-highlight-declared-deviation | ADDED | `AppSidebarClient.tsx` (re-exercises `AppNav.tsx`) | 7.1 |
| 15 | frontend-app-shell | sidebar-consultas-shell | MODIFIED | `AppSidebar.tsx`, `AppSidebarClient.tsx` | 7.1-7.3 |
| 16 | frontend-app-shell | navbar-topbar-presentation | MODIFIED | `AppTopBar.tsx` | 8.1-8.2 |

Result: 16/16 mapped to a concrete file. Unit 13 (text-field debt) is extra scope the proposal
owns but has no corresponding spec operation (`frontend-design-system` has no delta this slice).

---

## Unit 1 — Retire `＋ Nuevo chat` (ops 2, 8 — one is real deletion work, not a no-op)

Files: `apps/frontend/components/organisms/ChatComposer.tsx`,
`apps/frontend/tests/unit/ChatComposer.test.tsx`

- [x] 1.1 RED — In `ChatComposer.test.tsx`, replace the assertion pinning "＋ Nuevo chat" presence
      with `test_chat_composer_does_not_render_new_chat_button` (no element with that text/name).
      Run the focused command — confirm FAIL (button still renders).
- [x] 1.2 GREEN — Delete the button and its handler from `ChatComposer.tsx`. Rerun — confirm green.
      Discovered scope beyond this unit's file list (see apply-progress.md): `ChatPanel.tsx`
      passed `onNewChat`/`canClear` to `ChatComposer`, and `ChatPanel.test.tsx` had its own
      integration test clicking the button — both retired/fixed in the same batch, confirmed by a
      real RED against the button-deleted component before being touched.

## Unit 2 — `useConversations` list hook (op 3)

Files: `apps/frontend/lib/api/useConversations.ts` (new),
`apps/frontend/tests/unit/useConversations.test.ts` (new)

- [x] 2.1 RED — `test_use_conversations_fetches_list_for_active_project`,
      `test_use_conversations_disabled_without_active_project_id` (mock `@/lib/api/client`). Run —
      confirm FAIL (module doesn't exist).
- [x] 2.2 GREEN — Implement per `useSources.ts`'s template: `useQuery`, key
      `["conversations", projectId]`, `enabled: !!projectId`, unwrap
      `ListConversationsResponse.conversations` (`types/api.ts:98-112`, both types already exist).
      Rerun — confirm green.

## Unit 3 — `useRenameConversation` hook (op 4, half of op 5)

Files: `apps/frontend/lib/api/useRenameConversation.ts` (new),
`apps/frontend/tests/unit/useRenameConversation.test.ts` (new)

- [x] 3.1 RED — `test_use_rename_conversation_sends_patch_with_trimmed_title`,
      `test_use_rename_conversation_rejects_blank_title_without_a_request`,
      `test_rename_conversation_success_invalidates_conversations_query`. Run — confirm FAIL.
- [x] 3.2 GREEN — Implement per `useDeleteSource.ts`'s template (`useMutation` + `useQueryClient`,
      PATCH via `apiClient`, trim/blank-guard before the call, `onSuccess` invalidates
      `["conversations", projectId]`). Rerun — confirm green.

## Unit 4 — `useQueryKnowledge` invalidates the sidebar list (remaining half of op 5) — MANDATORY MUTATION

Files: `apps/frontend/lib/api/useQueryKnowledge.ts` (modified),
`apps/frontend/tests/unit/lib/api/useQueryKnowledge.test.ts` (modified)

- [x] 4.1 RED — `test_query_knowledge_success_invalidates_conversations_query`: real `QueryClient`,
      spy `invalidateQueries`, resolve for `project_id:'p1'`, assert a call matching
      `["conversations","p1"]`. Run — confirm FAIL (today `invalidateQueries` is never called here).
- [x] 4.2 GREEN — Add `useQueryClient()`; in `onSuccess`, call
      `queryClient.invalidateQueries({queryKey:["conversations", variables.project_id]})` alongside
      the existing `options.onSuccess?.(data)` passthrough. Rerun — confirm green.
- [x] 4.3 MUTATION (mandatory) — Delete the call added in 4.2, rerun 4.1 — MUST fail red (a missing
      invalidation is otherwise invisible: the app renders fine, only the sidebar goes stale).
      Restore.
- [x] 4.4 RED→GREEN — `test_conversations_prefix_invalidation_reaches_latest_query`: trigger
      invalidation THROUGH 4.2's `onSuccess` call site, not by calling `invalidateQueries` directly
      in the test (a direct call only proves TanStack's own default prefix matching and passes
      vacuously on day one). Assert a cached `["conversations","p1","latest"]` query goes stale.
      Prove non-vacuity: temporarily disable 4.2, confirm this test goes red, restore.

## Unit 5 — `AppNav` icon-only mode (op 10) — MANDATORY MUTATION

Files: `apps/frontend/components/molecules/AppNav.tsx` (modified),
`apps/frontend/tests/unit/AppNav.test.tsx` (modified)

- [x] 5.1 RED — `test_app_nav_icon_only_hides_label_text_but_keeps_accessible_name`,
      `test_app_nav_default_rendering_unchanged_without_icon_only_prop`. Run — confirm the first
      FAILS (`iconOnly` doesn't exist).
- [x] 5.2 GREEN — Add `iconOnly?: boolean` (default `false`); visually hide each label (e.g.
      `sr-only`) while keeping `NavItem.label` as the accessible name; reuse the existing
      `aria-current` exclusivity logic unchanged (`AppNav.tsx:77-80,96`) — no new component. Rerun
      — confirm green.
- [x] 5.3 MUTATION (mandatory) — Force the label to always render regardless of `iconOnly`
      (simulate "fails open"). Rerun 5.1's first test — MUST fail red (proves the assertion catches
      a label that leaked into the rail and would break its layout unnoticed). Restore.

## Unit 6 — `ConversationListItem` molecule (op 9 row-level scenarios, op 12 sidebar half)

Independent. Files: `apps/frontend/components/molecules/ConversationListItem.tsx` (new),
`apps/frontend/tests/unit/components/ConversationListItem.test.tsx` (new)

- [x] 6.1 RED — `test_conversation_list_item_truncates_title_to_one_line`,
      `test_conversation_list_item_selected_state_matches_active_conversation_id`,
      `test_conversation_list_item_renders_fallback_title_verbatim_in_english`. Run — confirm FAIL.
- [x] 6.2 GREEN — One-line ellipsis truncation; selected row uses `AppNav`'s existing
      `bg-accent/20 text-foreground` over `bg-card` pair (already pinned by the live contrast test,
      `frontend-design-system:116-120` — no new token, no new contrast case); renders `title`
      verbatim including the `"Untitled conversation"` fallback. Rerun — confirm green.

## Unit 7 — Sidebar variant composition (op 9 remaining scenarios, op 14, op 15)

Depends on: 2, 5, 6. Files: `apps/frontend/components/organisms/AppSidebar.tsx` (modified),
`apps/frontend/components/organisms/AppSidebarClient.tsx` (modified),
`apps/frontend/tests/unit/AppSidebar.test.tsx` (modified),
`apps/frontend/tests/unit/components/AppSidebarClient.test.tsx` (modified)

- [x] 7.1 RED (new only) — Add to `AppSidebarClient.test.tsx`:
      `test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route`,
      `test_sidebar_renders_empty_state_when_list_resolved_and_empty`,
      `test_sidebar_does_not_render_empty_state_while_loading`,
      `test_sidebar_distinguishes_unresolved_project_from_empty_conversation_list`,
      `test_sidebar_agente_de_soporte_variant_shows_no_backoffice_destinations`,
      `test_chat_module_rail_shows_both_icons_active_when_hrefs_collide` (op 14 — re-exercises
      `aria-current-exclusivity` against the new rail, does not modify it). Run — confirm FAIL.
      Plus one extra test (row selection vs. route, needed to satisfy this operation's own MUST
      clause) — see apply-progress.md. Note: `AppSidebar.test.tsx` was NOT modified — all new
      assertions landed in `AppSidebarClient.test.tsx` per this task's own instruction; its 3
      pre-existing tests were re-run unmodified as 7.3's regression net.
- [x] 7.2 GREEN — In `AppSidebarClient.tsx`: select variant by `usePathname()` (`/chat` → Agente de
      Soporte), call `useConversations(activeProjectId)`, gate empty/loading/unresolved as three
      distinct states, render `ConversationListItem` rows + `+ Nueva consulta` → `/chat?new=1`. In
      `AppSidebar.tsx`: add rail + vertical separator + panel, "AGENTE DE SOPORTE" label (same
      treatment as "TUS MÓDULOS", `AppSidebar.tsx:43-45`); re-scope the `inicio` variant's
      exclusivity comment to name the invariant it protects (no backoffice destinations) rather
      than absolute list exclusivity. Rerun 7.1 — confirm green.
- [x] 7.3 REGRESSION — Confirm the 3 pre-existing `sidebar-consultas-shell` scenarios
      (`test_sidebar_consultas_renders_inicio_variant`,
      `test_sidebar_module_links_render_for_recognized_role`,
      `test_sidebar_module_links_fail_closed_for_unrecognized_role`) still pass unchanged — these
      are not new RED tests, they are the safety net proving the re-scoping didn't regress
      `tipo=inicio`.

## Unit 8 — `AppTopBar.leftSlot` (op 16)

Independent. Files: `apps/frontend/components/organisms/AppTopBar.tsx` (modified),
`apps/frontend/tests/unit/AppTopBar.test.tsx` (modified)

- [x] 8.1 RED — `test_app_top_bar_left_slot_does_not_regress_justify_end_grouping`: render with a
      dummy `leftSlot`, assert identity block + avatar stay adjacent at the right and the container
      keeps `justify-end`, never `justify-between`. Run — confirm FAIL (no `leftSlot` prop yet).
- [x] 8.2 GREEN — Add `leftSlot?: React.ReactNode`, rendered with `mr-auto`; keep `justify-end`
      (`AppTopBar.tsx:41`) — do not switch to `justify-between` (forbidden by name in the spec).
      Rerun — confirm green.

## Unit 9 — `ConversationTitleClient` display + activation (op 11, op 12 navbar half)

Depends on: 8. Files: `apps/frontend/components/organisms/ConversationTitleClient.tsx` (new),
`apps/frontend/components/organisms/AppTopBarClient.tsx` (modified),
`apps/frontend/tests/unit/components/ConversationTitleClient.test.tsx` (new),
`apps/frontend/tests/unit/components/AppTopBarClient.test.tsx` (modified)

**ASSUMPTION FLAG**: the activation trigger (click, or Enter/Space while focused, on the title text
itself) is not shown in any Figma frame. The proposal omits the chevron (D1) without designing a
replacement rename entry point; this trigger is an inference from the spec text, not a
Figma-verified affordance. Implemented to the spec below, but cheap to change if the user rules
otherwise.

- [x] 9.1 RED — `test_navbar_renders_active_conversation_title_in_left_slot`,
      `test_activating_navbar_title_switches_to_edit_mode`,
      `test_navbar_renders_no_title_before_first_conversation_is_created`,
      `test_navbar_conversation_title_renders_fallback_title_verbatim_in_english`, plus the
      `AppTopBarClient.test.tsx` composition assertion (leftSlot receives the organism on a
      conversation route). Run both files — confirm FAIL (component doesn't exist).
- [x] 9.2 GREEN — Implement the `tipo=solo nombre` display: keyboard-reachable activation with an
      accessible name describing the rename action, switching local state to edit mode (built in
      Unit 10); renders nothing on `?new=1` with no adopted conversation; renders the fallback
      verbatim. Wire into `AppTopBarClient.tsx`'s `leftSlot` on conversation routes. Rerun — confirm
      green.

## Unit 10 — Inline rename commit/cancel edges (op 13) — MANDATORY MUTATION

Depends on: 9, 3. Files: `apps/frontend/components/organisms/ConversationTitleClient.tsx`
(extended), `apps/frontend/tests/unit/components/ConversationTitleClient.test.tsx` (extended)

- [x] 10.1 RED — `test_navbar_rename_enter_commits_new_title`,
      `test_navbar_rename_blur_commits_edited_title`,
      `test_navbar_rename_escape_cancels_without_request`,
      `test_navbar_rename_empty_title_cancels_instead_of_erroring`,
      `test_navbar_rename_input_caps_at_eighty_characters`,
      `test_committed_rename_reorders_conversation_to_top_of_sidebar_list`. Run — confirm all FAIL.
- [x] 10.2 GREEN — Build `tipo=editar nombre` on `components/ui/text-field.tsx`: Enter/blur call
      `useRenameConversation().mutate`; Escape reverts to `solo nombre` with the pre-edit title, no
      request; an empty/whitespace title after trim cancels the same way; cap input at 80 chars.
      Reorder-to-top is a consequence of Unit 4's invalidation + the backend's `updated_at DESC`,
      asserted here as an integration scenario. Rerun — confirm green.
- [x] 10.3 MUTATION (mandatory) — Make Escape (or the empty-title guard) fall through to `mutate()`
      anyway. Rerun the Escape and empty-title tests — both MUST fail red (a cancel path that
      silently commits is a data change the user did not ask for). Restore.

## Unit 11 — Route wiring (op 1, op 6 new-route scenario) — MANDATORY MUTATION

Independent. Files: `apps/frontend/app/(app)/chat/[conversationId]/page.tsx` (new),
`apps/frontend/app/(app)/chat/page.tsx` (modified),
`apps/frontend/tests/unit/ChatConversationPage.test.tsx` (new),
`apps/frontend/tests/unit/ChatPage.test.tsx` (modified)

- [x] 11.1 RED (new only) — `ChatConversationPage.test.tsx`:
      `test_conversation_detail_page_passes_route_param_as_conversation_id`,
      `test_chat_detail_page_does_not_import_two_pane_layout_or_documents_sidebar`. Add to
      `ChatPage.test.tsx`: `test_chat_page_new_param_passes_null_conversation_id_to_chat_panel`,
      `test_new_param_url_is_not_canonicalized_after_first_answer`. Run both — confirm FAIL.
- [x] 11.2 GREEN — Create `chat/[conversationId]/page.tsx` reading the route param, passing it as
      `ChatPanel.conversationId`. Modify `chat/page.tsx` to read the `new` search param
      (`useSearchParams()`), passing `conversationId={null}` when `new=1`, unchanged (`undefined`,
      resume-latest) otherwise; never call `router.replace` after the panel adopts a server id.
      Rerun — confirm green.
- [x] 11.3 MUTATION (mandatory) — Collapse the tri-state: hardcode `conversationId={undefined}`
      regardless of the route param, or make `?new=1` fall through to the same default. Rerun
      11.1's tests — MUST fail red (a collapsed branch silently opens the wrong conversation).
      Restore. Done as TWO separate mutations (one per file/branch) per the "check every path"
      lesson — see apply-progress.md.
- [x] 11.4 REGRESSION + TYPE NOTE — Confirm the pre-existing
      `test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar` and
      `test_two_pane_layout_files_and_their_tests_are_deleted` still pass. If any assertion here is
      rewritten to check `ChatPanel`'s prop TYPE (that `null` stays in its union) rather than
      runtime behaviour, `npm run typecheck` is the correct RED instrument — vitest/esbuild does
      not type-check and would pass a narrowed type silently.

## Unit 12 — E2E: PATCH stub + rename spec (op 7)

Depends on: 7, 10, 11. Files: `apps/frontend/tests/e2e/fixtures/mock-backend.ts` (modified),
`apps/frontend/tests/e2e/conversation-rename.spec.ts` (new)

**Coverage note**: the proposal's scope list names only the PATCH stub + the control-gate run, not
a new spec. The `frontend-app-shell` delta's own verification tag for the PATCH scenario says
"exercised by the rename E2E spec" — no such spec exists today. Adding `conversation-rename.spec.ts`
is this checklist's reading of that reference, flagged rather than silently added, so it is cheap
to drop if the user disagrees it belongs in this slice.

- [x] 12.1 RED — Write `conversation-rename.spec.ts`: open a conversation, activate the title,
      rename it, assert a `PATCH /projects/*/conversations/*` request was intercepted and the UI
      shows the new title. Run `npm run test:e2e -- conversation-rename` — confirm FAIL (no PATCH
      route registered in `mock-backend.ts` yet).
- [x] 12.2 GREEN — Add a PATCH branch to the existing
      `page.route("**/projects/*/conversations/*", ...)` handler in `mock-backend.ts`, returning a
      fixed conversation payload with the new title. Rerun — confirm green.
- [x] 12.3 GATE — NOT run in this batch, deliberately: the orchestrator runs the full
      `npm run test:e2e` control once, after this slice (explicit instruction for this batch). A
      FOCUSED regression check of `analyst-flow.spec.ts` was run instead (see apply-progress.md):
      confirms the PATCH addition introduces no new failures, and reproduces exactly the 3
      pre-existing combobox failures this task already excludes from scope.

## Unit 13 — Text-field adoption debt: VER-009, FIXVAL-001/002

Not one of the 16 mapped operations (`frontend-design-system` has no delta this slice); in scope
per the proposal's own "debt this slice genuinely owns." Fully independent of every other unit.
Files: `apps/frontend/components/ui/text-field.tsx` (modified),
`apps/frontend/tests/unit/helpers/stripComments.ts` (new),
`apps/frontend/tests/unit/token-ledger.test.ts` (modified),
`apps/frontend/tests/unit/components/text-field.test.tsx` (modified)

- [x] 13.1 RED (FIXVAL-001) — Add a case asserting a synthetically-missing `LEGACY_INPUT_FILES`
      entry reports a clean assertion failure, not an uncaught fs exception (mirroring the
      try/catch already at `text-field.test.tsx:151-157`). Run — confirm today's bare
      `readFileSync` at line 175 throws uncaught instead of failing cleanly.
- [x] 13.2 GREEN (FIXVAL-001) — Wrap line 175's `readFileSync` in the same try/catch pattern as
      151-157. Rerun — confirm green.
- [x] 13.3 RED (FIXVAL-002) — Extract `stripComments` out of `token-ledger.test.ts:67` into new
      `tests/unit/helpers/stripComments.ts` (exported). Add a case with a literal string containing
      `<input` only inside a comment, asserting the vacuous-check ignores it. Run — confirm it
      fails today (the bare regex at line 176 matches inside comments).
- [x] 13.4 GREEN (FIXVAL-002) — Apply `stripComments(content)` before the regex test at line 176;
      update `token-ledger.test.ts` to import the extracted helper instead of its local copy. Rerun
      both files — confirm green.
- [x] 13.5 — Update the `text-field.tsx` header comment (VER-009): remove the stale "`ChatPanel`...
      remain hand-rolled" claim (already false — `ChatPanel`'s input lives in `ChatComposer`) and
      note the second real adopter this slice adds (`ConversationTitleClient`'s rename input).

---

## Full-suite gate (once, per repo convention)

- [x] G.1 `npm run test:coverage` (statements/branches/functions/lines ≥ gate; branches is
      tightest at ~5-point margin — every new `if`/ternary in Units 4, 7, 9, 10, 11 needs a test on
      both branches).
- [x] G.2 `npm run typecheck`, `npm run lint` green.
- [x] G.3 `npm run test:e2e` full run (see 12.3).

### Gate results, run by the orchestrator 2026-08-21

Ticked against OBSERVED output, never against expectation:

- **G.1** `npm run test:coverage` — 78 files, 696 tests passed, 2 skipped (both pre-existing
  documented `it.skip`). Coverage statements 92.82%, branches 86.79%, functions 93.84%,
  lines 94.62% — all above the 80% thresholds AND all above the pre-change baseline, so the new
  code is genuinely covered rather than diluting the ratio.
- **G.2** `npm run typecheck` 0 errors; `npm run lint` exit 0 with two PRE-EXISTING
  `react-hooks/exhaustive-deps` warnings on `projectIds`, verified not introduced by this change
  (the diff does not touch that initialization) but now mirrored into the new route file.
- **G.3 / 12.3** full Playwright suite — 4 failed, 14 passed. The 4 are exactly the documented
  control set: 3 in `analyst-flow.spec.ts`, 1 in `viewer-flow.spec.ts`, all the
  `getByRole("combobox")` defect that predates this change (`bca8fdc`). ZERO new E2E failures.

Two things the full-suite gate caught that no targeted run could, both fixed rather than silenced
(commit `4c7cc9b`): shell tests throwing `No QueryClient set` once the sidebar mounted three real
hooks, and a stale assertion that became false through a legitimate behaviour change.

Orchestrator error worth recording: the first E2E run showed SEVEN failures and was nearly
attributed to this change. Three were self-inflicted — the app was built WITHOUT
`NEXT_PUBLIC_E2E_TEST`, which Next inlines at BUILD time, not runtime, so `window.__authStore`
never existed. What settled it was Playwright's page snapshot showing the shell rendering
correctly: the failure was not a crash. Rebuilt with the flag, the count returned to the control 4.
