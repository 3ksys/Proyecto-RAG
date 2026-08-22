# Apply progress: figma-conversation-chrome — Slice 1 (units 2, 3, 4, 5)

Branch: `openspec/slice-a-chrome-conversacion`. Mode: hybrid (openspec `tasks.md` + Engram mirror).
Strict TDD: enabled. Scope: units 2-5 ONLY, per the orchestrator's explicit slice boundary. Units
1, 6, 7, 8, 9, 10, 11, 12, 13 were NOT started — no files under their scope were touched.

## Why unit 1 was not pulled forward

Unit 1 (delete `＋ Nuevo chat`) is dependency-free in the graph but is explicitly scheduled in
slice 2 (after unit 7, the sidebar) per `tasks.md`'s "Correction to the unit ordering" section:
removing it before `+ Nueva consulta` exists would leave the user with no way to start a new
conversation. Confirmed untouched: `ChatComposer.tsx` and `ChatComposer.test.tsx` were not opened
for writing in this slice.

## Unit 2 — `useConversations` list hook

Files: `apps/frontend/lib/api/useConversations.ts` (new), `apps/frontend/tests/unit/useConversations.test.ts` (new).

| Evidence | Value |
|---|---|
| Focused test command | `npx vitest run tests/unit/useConversations.test.ts` |
| RED result | 1 failed suite, 0 tests — `Failed to resolve import "@/lib/api/useConversations"` |
| GREEN result (+ guards) | `npx vitest run tests/unit/useConversations.test.ts tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` → 5 files passed, 39 tests passed |
| Runtime harness | N/A — pure TanStack Query hook, jsdom + mocked `apiClient`, no Docker/live backend |
| Rollback boundary | Delete `lib/api/useConversations.ts` + its test; unused until unit 7 (sidebar), no other file imports it yet |

Implementation follows `useSources.ts:24-36` per the task's explicit template: `useQuery`, key
`["conversations", projectId]`, `enabled: !!projectId`, unwraps
`ListConversationsResponse.conversations`.

## Unit 3 — `useRenameConversation` mutation hook

Files: `apps/frontend/lib/api/useRenameConversation.ts` (new), `apps/frontend/tests/unit/useRenameConversation.test.ts` (new).

| Evidence | Value |
|---|---|
| Focused test command | `npx vitest run tests/unit/useRenameConversation.test.ts` |
| RED result | 1 failed suite, 0 tests — `Failed to resolve import "@/lib/api/useRenameConversation"` |
| GREEN result (+ guards) | `npx vitest run tests/unit/useRenameConversation.test.ts tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` → 5 files passed, 40 tests passed |
| Runtime harness | N/A — pure TanStack Query mutation, jsdom + mocked `apiClient` |
| Rollback boundary | Delete `lib/api/useRenameConversation.ts` + its test; unused until unit 10 |

Implementation follows `useDeleteSource.ts:69-89`'s template. Design decision (not specified by
name in the task, recorded here): the blank-title guard, when the trimmed title is empty, resolves
the mutation with `null` and skips both the `apiClient` call AND the invalidation — nothing changed
server-side, so nothing should be marked stale. This also keeps the guard's outcome "cancel", not
"error", consistent with proposal.md D8 ("an empty title cancels instead of erroring").

## Unit 4 — `useQueryKnowledge` invalidates the sidebar list — MANDATORY MUTATION

Files: `apps/frontend/lib/api/useQueryKnowledge.ts` (modified), `apps/frontend/tests/unit/lib/api/useQueryKnowledge.test.ts` (modified).

| Evidence | Value |
|---|---|
| Focused test command (4.1 RED) | `npx vitest run tests/unit/lib/api/useQueryKnowledge.test.ts` |
| 4.1 RED result | 1 failed, 6 passed — `expected "invalidateQueries" to be called ... Number of calls: 0` |
| Focused test command (4.2 GREEN, + guards) | `npx vitest run tests/unit/lib/api/useQueryKnowledge.test.ts tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` |
| 4.2 GREEN result | 5 files passed, 44 tests passed |
| Runtime harness | N/A — pure TanStack Query mutation, jsdom + mocked `apiClient` |
| Rollback boundary | Revert the `onSuccess` diff (the `useQueryClient()` call + the `invalidateQueries` call) in `useQueryKnowledge.ts`, plus the two new test cases; the rest of the hook (POST body, timeout tier) is untouched |

### Mutation 4.3 (mandatory) — evidence

1. Backup: `cp lib/api/useQueryKnowledge.ts <scratchpad>/useQueryKnowledge.ts.bak`.
2. Mutation: removed the `queryClient.invalidateQueries({...})` call from `onSuccess`, keeping
   only `options.onSuccess?.(data)`.
3. Change confirmed: `diff -q lib/api/useQueryKnowledge.ts <backup>` → files differ (exit 1).
4. Red confirmed: `npx vitest run tests/unit/lib/api/useQueryKnowledge.test.ts -t "test_query_knowledge_success_invalidates_conversations_query"` →
   1 failed, 6 skipped — `expected "invalidateQueries" to be called ... Number of calls: 0`.
5. Revert: `cp <backup> lib/api/useQueryKnowledge.ts`.
6. Revert verified: `diff -q lib/api/useQueryKnowledge.ts <backup>` → exit 0 (byte-identical).
7. Post-revert confirmation: `npx vitest run tests/unit/lib/api/useQueryKnowledge.test.ts tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` → 5 files passed, 44 tests passed.

This is the highest-value mutation in the change: a missing invalidation is invisible in normal
use (the app renders fine; only the sidebar goes stale), so proving the test actually fails without
the call is the only way to know the assertion has teeth.

### Task 4.4 — non-vacuity proof (trap avoided)

`test_conversations_prefix_invalidation_reaches_latest_query` was added to assert the invalidation
reaches `["conversations","p1","latest"]` via TanStack's default prefix matching, triggered through
the real `onSuccess` call site (never by calling `invalidateQueries` directly in the test body, per
the task's explicit warning that a direct call would pass vacuously).

- First run (`npx vitest run tests/unit/lib/api/useQueryKnowledge.test.ts -t "test_conversations_prefix_invalidation_reaches_latest_query"`):
  **passed immediately** (1 passed) — expected, since 4.2's implementation was already in place.
  Per the "RED unexpectedly passes" rule, this was NOT accepted silently.
- Non-vacuity proof: re-applied the same disable-the-call mutation as 4.3 (backup → remove the
  `invalidateQueries` call → confirm file differs via `diff -q`) and reran the same `-t` filter →
  **1 failed** — `expected false to be true` on
  `queryClient.getQueryState(["conversations","p1","latest"])?.isInvalidated`.
- Reverted from the same backup; `diff -q` → exit 0 (byte-identical). Final combined rerun (test +
  4 guards) → 5 files passed, 45 tests passed.

## Unit 5 — `AppNav` icon-only rendering — MANDATORY MUTATION

Files: `apps/frontend/components/molecules/AppNav.tsx` (modified), `apps/frontend/tests/unit/AppNav.test.tsx` (modified).

| Evidence | Value |
|---|---|
| Focused test command (5.1 RED) | `npx vitest run tests/unit/AppNav.test.tsx` |
| 5.1 RED result | 1 failed, 13 passed — `test_app_nav_icon_only_hides_label_text_but_keeps_accessible_name` failed (label lacked `sr-only`); `test_app_nav_default_rendering_unchanged_without_icon_only_prop` passed immediately, as expected (default behaviour, untouched) |
| Focused test command (5.2 GREEN, + guards) | `npx vitest run tests/unit/AppNav.test.tsx tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` |
| 5.2 GREEN result | 5 files passed, 51 tests passed |
| Runtime harness | N/A — pure presentational molecule, jsdom render, no provider needed |
| Rollback boundary | Revert `AppNav.tsx` (the `iconOnly` prop + the label-wrapping span) and its test; default (no `iconOnly`) behaviour is provably unaffected (see 5.1's second test) |

Implementation note (deviation from the literal RED-test draft, recorded rather than silently
adapted): the first attempt's icon mock (`<span>i</span>`, copied from an existing icon test)
contributed the text "i" to the link's accessible name, making it "iChat" instead of "Chat" — a
test-harness defect unrelated to `iconOnly`, since real icons (svg/lucide-react) carry no text
nodes. Fixed by marking the test's mock icon `aria-hidden="true"` before treating the run as the
real RED baseline, isolating the assertion to the label-hiding behaviour actually under test.

GREEN implementation: added `iconOnly?: boolean` (default `false`) to `AppNavProps`; wrapped each
item's label in `<span className={cn(iconOnly && "sr-only")}>{item.label}</span>`, mirroring the
exact `labelHidden && "sr-only"` pattern already established in `components/ui/text-field.tsx:71`.
The `aria-current` exclusivity logic was not touched.

### Mutation 5.3 (mandatory) — evidence

1. Backup: `cp components/molecules/AppNav.tsx <scratchpad>/AppNav.tsx.bak`.
2. Mutation: changed the label span's className expression from `cn(iconOnly && "sr-only")` to
   `cn(false && iconOnly && "sr-only")` — simulates "fails open" (label always visible regardless
   of `iconOnly`).
3. Change confirmed: `diff -q components/molecules/AppNav.tsx <backup>` → files differ (exit 1).
4. Red confirmed: `npx vitest run tests/unit/AppNav.test.tsx -t "test_app_nav_icon_only_hides_label_text_but_keeps_accessible_name"` →
   1 failed, 13 skipped — `expected '' to match /sr-only/`.
5. Revert: `cp <backup> components/molecules/AppNav.tsx`.
6. Revert verified: `diff -q components/molecules/AppNav.tsx <backup>` → exit 0 (byte-identical).
7. Post-revert confirmation: `npx vitest run tests/unit/AppNav.test.tsx tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` → 5 files passed, 51 tests passed.

## TDD Cycle Evidence (Strict TDD Mode)

| Task | RED | GREEN | REFACTOR / MUTATION |
|---|---|---|---|
| 2.1/2.2 | Confirmed FAIL (import resolution error) | Confirmed PASS (39 tests, 5 files) | N/A — no refactor needed |
| 3.1/3.2 | Confirmed FAIL (import resolution error) | Confirmed PASS (40 tests, 5 files) | N/A |
| 4.1/4.2 | Confirmed FAIL (0 invalidateQueries calls) | Confirmed PASS (44 tests, 5 files) | 4.3 mutation: confirmed RED on disable, confirmed revert byte-identical |
| 4.4 | Passed on first run (feature pre-existed from 4.2) — treated as a "trap" per instructions, not accepted silently | N/A (already green) | Non-vacuity proof: disabled 4.2's call, confirmed RED, reverted (byte-identical), confirmed GREEN again (45 tests, 5 files) |
| 5.1/5.2 | Confirmed FAIL (label missing `sr-only`); default-rendering test passed immediately as expected | Confirmed PASS (51 tests, 5 files) | 5.3 mutation: confirmed RED on fails-open simulation, confirmed revert byte-identical |

## Cross-cutting guards

`tests/unit/token-ledger.test.ts`, `tests/unit/no-light-mode-tokens.test.ts`,
`tests/unit/token-contrast.test.ts`, `tests/unit/components/text-field.test.tsx` were included in
every targeted run across all four units and passed every time — no regression introduced by the
new/modified files.

## Typecheck

`npm run typecheck` (`tsc --noEmit`) → exit 0, **0 errors**, run once after all four units.

## Final consolidated confirmation

`npx vitest run tests/unit/useConversations.test.ts tests/unit/useRenameConversation.test.ts tests/unit/lib/api/useQueryKnowledge.test.ts tests/unit/AppNav.test.tsx tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx`
→ **8 files passed, 64 tests passed**.

Full suite (`npm run test:coverage`) was deliberately NOT run — per the repo convention it runs
once at the end of the whole change, not per slice, and the orchestrator instructions for this
slice explicitly said targeted tests only.

## Deviation from spec wording (declared, not silently adapted)

`specs/chat-query/spec.md`'s prose for `use-conversations-list-hook-for-sidebar` and
`use-rename-conversation-hook-commits-title-patch` describes the HTTP calls as `client.get(...)`
and `client.patch(...)`. The codebase has no `client` object with verb methods — the only fetch
wrapper is the plain function `apiClient<T>(path, init, timeoutMs)` (`lib/api/client.ts`), and both
`proposal.md` and `tasks.md` explicitly say to model the two hooks on `useSources.ts:24-36` and
`useDeleteSource.ts:69-89`, both of which call `apiClient`. Implemented against the real template
(`apiClient`), matching every other hook in `lib/api/` (`useSources`, `useLatestConversation`,
`useConversationTurns`, `useDeleteSource`, `useQueryKnowledge`) — none of which use a `client.verb`
form. The spec's Given/When/Then behavior (path, method, body shape) is satisfied exactly; only the
call-site notation differs from the literal prose.

## Timing (wall clock, per unit)

| Unit | Start | End | Duration | Result |
|---|---|---|---|---|
| 2 — `useConversations` | 17:48:23 | 17:51:06 | 2m43s | Done, GREEN |
| 3 — `useRenameConversation` | 17:51:06 | 17:52:55 | 1m49s | Done, GREEN |
| 4 — `useQueryKnowledge` invalidation (+ mandatory mutation) | 17:52:55 | 17:56:50 | 3m55s | Done, GREEN, mutation evidenced |
| 5 — `AppNav` icon-only (+ mandatory mutation) | 17:56:50 | 18:00:08 | 3m18s | Done, GREEN, mutation evidenced |
| Typecheck + consolidated final run | 18:00:08 | 18:01:00 (approx) | ~1m | 0 errors, 64/64 tests |
| **Total (units 2-5)** | 17:48:23 | ~18:01:00 | **~12m37s** | 4/4 units complete |

## Explicitly NOT done in this slice (by design, per the orchestrator's instructions)

- Unit 1 (retire `＋ Nuevo chat`) — deliberately deferred to slice 2, after the sidebar lands (see
  "Why unit 1 was not pulled forward" above).
- Units 6, 7, 8, 9, 10, 11, 12, 13 — out of scope for slice 1; not started, no files touched.
- Full test suite / `npm run test:coverage` / `npm run lint` / `npm run test:e2e` — deferred to the
  full-suite gate at the end of the whole change (`tasks.md` G.1-G.3), not per-slice.
- No commit was made — tree left dirty per instructions; the orchestrator commits at the checkpoint.

## Status

4/4 assigned tasks units complete (2, 3, 4, 5 — all sub-tasks `[x]` in `tasks.md`). Ready for the
orchestrator's slice-1 checkpoint. Next recommended action: orchestrator review/commit, then
`sdd-apply` again for slice 2 (units 6, 7, 1) when authorized.

---

# Apply progress: figma-conversation-chrome — Slice 2 (units 6, 7, 1 — in that order)

Branch: `openspec/slice-a-chrome-conversacion`. Mode: hybrid (openspec `tasks.md` + Engram mirror).
Strict TDD: enabled. Scope: units 6, 7, 1 ONLY, in that exact order, per the orchestrator's
explicit ordering override (unit 1 pulled to LAST despite being dependency-free in the graph).
Units 8, 9, 10, 11, 12, 13 were NOT started — no files under their scope were touched. This slice
picks up where slice 1 left off; slice 1's evidence above is unmodified.

## Why the ordering was honored (confirmation)

Unit 1 (delete `＋ Nuevo chat`) landed LAST, after unit 6 (the row molecule) and unit 7 (the
sidebar variant that wires `+ Nueva consulta` into a working `/chat?new=1` link) were both GREEN.
Before touching `ChatComposer.tsx`, `apps/frontend/components/organisms/AppSidebarClient.tsx` and
`AppSidebar.tsx` already rendered a working "Nueva consulta" control (confirmed by
`test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route`, green since unit 7).
The user was never left without a way to start a new conversation.

## Unit 6 — `ConversationListItem` molecule

Files: `apps/frontend/components/molecules/ConversationListItem.tsx` (new),
`apps/frontend/tests/unit/components/ConversationListItem.test.tsx` (new).

| Evidence | Value |
|---|---|
| Focused test command (RED) | `npx vitest run tests/unit/components/ConversationListItem.test.tsx` |
| RED result | 1 failed suite, 0 tests — `Failed to resolve import "@/components/molecules/ConversationListItem". Does the file exist?` |
| Focused test command (GREEN, + guards) | `npx vitest run tests/unit/components/ConversationListItem.test.tsx tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` |
| GREEN result | 5 files passed, 41 tests passed |
| Runtime harness | N/A — pure presentational molecule, jsdom render, no provider needed |
| Rollback boundary | Delete both new files; unused until unit 7 wires it into the sidebar |

Implementation: `title` truncates to ONE line via Tailwind's `truncate` utility (never a
`line-clamp-N`); selected state reuses `AppNav`'s exact active pair (`bg-accent/20
text-foreground`) over the ambient `bg-card` the sidebar's `<aside>` already provides — no new
token, no new contrast case, confirmed by grep (`AppNav.tsx`'s literal class string was copied,
not re-derived). `title` renders verbatim with no special-casing, including the
`"Untitled conversation"` fallback — the declared deviation is implemented by the ABSENCE of any
translation logic, not by adding any; the file header comment says why. Each row is a `Link` to
`/chat/{id}` (not explicitly named by a task test, but required for the row to be useful at all,
and consistent with `aria-current="page"` being assertable in the same test).

## Unit 7 — Sidebar variant composition

Files: `apps/frontend/components/organisms/AppSidebar.tsx` (modified),
`apps/frontend/components/organisms/AppSidebarClient.tsx` (modified),
`apps/frontend/tests/unit/components/AppSidebarClient.test.tsx` (modified).
`apps/frontend/tests/unit/AppSidebar.test.tsx` was READ and RE-RUN but NOT modified — every new
assertion for this unit landed in `AppSidebarClient.test.tsx` per task 7.1's own instruction; the
3 pre-existing `AppSidebar.test.tsx` tests serve as 7.3's regression net unchanged.

| Evidence | Value |
|---|---|
| Focused test command (RED) | `npx vitest run tests/unit/components/AppSidebarClient.test.tsx` |
| RED result | 3 failed, 7 passed (10 total) — see non-vacuity note below for the other 4 new tests |
| Focused test command (GREEN, + guards) | `npx vitest run tests/unit/components/AppSidebarClient.test.tsx tests/unit/AppSidebar.test.tsx tests/unit/components/ConversationListItem.test.tsx tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` |
| GREEN result | 7 files passed, 54 tests passed |
| Runtime harness | N/A — jsdom render; `useConversations` and `next/navigation` mocked, no Docker/live backend |
| Rollback boundary | Revert `AppSidebar.tsx`/`AppSidebarClient.tsx` to slice-1 state and drop the new `AppSidebarClient.test.tsx` cases; degrades to slice (b)'s single `tipo=inicio` sidebar exactly as tasks.md's own rollback note describes |

### Design decisions recorded (not literally named by tasks.md, needed to implement it)

1. **Rail = same `AppNav`, `iconOnly`, bound to `MODULE_REGISTRY`.** Confirmed by the
   `chat-module-rail-double-highlight-declared-deviation` requirement text itself ("the icon rail
   MUST render using the SAME module registry and AppNav active-match logic as the tipo=inicio
   variant") — `AppNav.tsx` was NOT touched, only reused with `iconOnly`.
2. **`activeConversationId` is derived from the pathname's `/chat/{id}` segment** in
   `AppSidebarClient.tsx` (a pure string match), not from the not-yet-built dynamic route. This is
   required by this unit's own spec text ("The row whose id matches the current route's
   conversationId MUST render as selected") even though no test name in tasks.md's 7.1 list spells
   it out — an extra test was added for it (see below). It needs no route FILE to exist and is
   forward-compatible with unit 11.
3. **The rail's `activePath` is normalized to the bare `"/chat"`** for every `/chat/*` sub-route
   (not the raw pathname), so the module icon stays highlighted once a specific conversation is
   open, not only on the exact bare `/chat` path. `AppNav`'s match logic is untouched; only what
   string `AppSidebarClient` feeds it changed.
4. **The wordmark is NOT rendered inside the `agente-de-soporte` rail.** The spec text lists
   exactly three elements ("an icon rail, a vertical separator, and a panel"); no test requires the
   wordmark either way. Flagged as an assumption, same convention as task 9's ASSUMPTION FLAG — no
   Figma frame was fetched to verify pixel layout for this Medio-lane, no-design.md change.
5. **The "+ Nueva consulta" control uses `text-accent`** (not a text "+" character — a real `Plus`
   lucide icon precedes "Nueva consulta"). Verified before use, not assumed: computed the exact
   WCAG contrast ratio of `--accent` (208 76% 79%) as text over `--card` (210 3% 12%) using the
   same algorithm `token-contrast.test.ts` uses — **9.83:1**, comfortably over the 4.5:1 floor. No
   new pinned contrast case was added (this mirrors the orchestrator's calibration for unit 6's
   pair: not every safe combination needs its own permanent test).

### Non-vacuity notes (4 of the 10 new-test assertions passed on the FIRST run)

Per the "a RED that passes on first run must be proven non-vacuous" rule:

- **`test_sidebar_agente_de_soporte_variant_shows_no_backoffice_destinations`** passed immediately
  (trivially true before AND after implementation, since the module registry has no backoffice
  entries either way). Fixed at the TEST-DESIGN level rather than by a runtime mutation, mirroring
  lote 12/finding F4's own precedent: added a positive anchor asserting the rail DID render, so a
  silently no-op fixture cannot look identical to a correct one.
- **`test_chat_module_rail_shows_both_icons_active_when_hrefs_collide`**,
  **`test_sidebar_does_not_render_empty_state_while_loading`**, and
  **`test_sidebar_distinguishes_unresolved_project_from_empty_conversation_list`** all passed
  immediately too (the first because `AppNav`'s pre-existing collision logic already double-
  highlights at pathname `/chat` regardless of variant; the other two because the OLD sidebar never
  rendered empty-state copy in any state). Proven non-vacuous by mutation — see below.

### Mutations (3 total for this unit)

**Mutation 1 — recommended by the orchestrator, empty/loading discrimination.**
1. Backup: `cp components/organisms/AppSidebar.tsx <scratchpad>/AppSidebar.tsx.bak`.
2. Mutation: `showEmptyState` changed from
   `isProjectResolved && !isConversationsLoading && conversations.length === 0` to
   `isProjectResolved && conversations.length === 0` (dropped the loading gate).
3. Change confirmed: `diff -q components/organisms/AppSidebar.tsx <backup>` → files differ (exit 1).
4. Red confirmed: `npx vitest run tests/unit/components/AppSidebarClient.test.tsx -t
   "test_sidebar_does_not_render_empty_state_while_loading"` → 1 failed — the empty-state `<p>`
   rendered while `isLoading: true`.
5. Revert: `cp <backup> components/organisms/AppSidebar.tsx`; verified via `diff -q` → exit 0.

**Mutation 2 — analogous, unresolved-project discrimination (not explicitly requested, added
because it is the same invisible-failure class as mutation 1).**
1. Backup taken the same way.
2. Mutation: `showEmptyState` changed to `!isConversationsLoading && conversations.length === 0`
   (dropped the `isProjectResolved` gate — simulates "fails open").
3. Change confirmed via `diff -q` (exit 1).
4. Red confirmed: `-t "test_sidebar_distinguishes_unresolved_project_from_empty_conversation_list"`
   → 1 failed — the empty-state `<p>` rendered with `activeProjectId` still `null`.
5. Revert + verified byte-identical via `diff -q` (exit 0).

**Mutation 3 — rail wiring (proves MY plumbing, not `AppNav`'s untouched logic).**
1. Backup taken the same way.
2. Mutation: the rail's `<AppNav items={items} .../>` changed to `<AppNav items={[]} .../>`.
3. Change confirmed via `diff -q` (exit 1).
4. Red confirmed: `-t "test_chat_module_rail_shows_both_icons_active_when_hrefs_collide"` →
   1 failed — `getByRole("link", { name: /Agente de Soporte/i })` found nothing (empty rail).
5. Revert + verified byte-identical via `diff -q` (exit 0).

Post-revert confirmation (all 3 mutations): `npx vitest run
tests/unit/components/AppSidebarClient.test.tsx tests/unit/AppSidebar.test.tsx
tests/unit/AppNav.test.tsx tests/unit/components/ConversationListItem.test.tsx
tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts
tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` → **8 files passed,
68 tests passed**.

### Extra test added beyond tasks.md's named list

`highlights the conversation row matching the routes conversation id segment` — added because
`sidebar-agente-de-soporte-variant-renders-conversation-list`'s own MUST clause ("The row whose id
matches the current route's conversationId MUST render as selected") is this unit's
responsibility per the Requirement Coverage Map, even though tasks.md's 7.1 test-name list did not
spell it out. Also closes a branch-coverage gap (a non-empty conversation list, two rows).

## Unit 1 — Retire `＋ Nuevo chat` (LAST, after units 6 and 7 were both green)

Files: `apps/frontend/components/organisms/ChatComposer.tsx`,
`apps/frontend/tests/unit/ChatComposer.test.tsx`.

**Discovered scope beyond this unit's file list (both fixed in this same batch, not deferred):**
`apps/frontend/components/organisms/ChatPanel.tsx` (modified) and
`apps/frontend/tests/unit/ChatPanel.test.tsx` (modified). `ChatPanel.tsx` was the button's only
production caller (`onNewChat={handleNewChat}`, `canClear={history.length > 0}`), and
`tests/unit/ChatPanel.test.tsx` had its own integration test
(`test_new_chat_detaches_conversation_id_instead_of_clearing_local_state`) that clicked the button
by role name. This is exactly the class of gap CLAUDE.md's "delete/replace code" rule exists to
catch — confirmed empirically, not assumed: the test was run and genuinely PASSED before the
button was touched, then genuinely FAILED after, before either file was edited.

| Evidence | Value |
|---|---|
| Focused test command (RED, 1.1) | `npx vitest run tests/unit/ChatComposer.test.tsx -t "test_chat_composer_does_not_render_new_chat_button"` |
| RED result | 1 failed — found the `<button aria-label="Nuevo chat">＋ Nuevo chat</button>` element the assertion said should not exist. The render call passed `onNewChat`/`canClear` explicitly (the exact pre-deletion props that render the button), so this is a genuine failure, not vacuous-by-omission. |
| Baseline confirmation (ChatPanel.test.tsx, BEFORE any edit) | `npx vitest run tests/unit/ChatPanel.test.tsx -t "test_new_chat_detaches_conversation_id_instead_of_clearing_local_state"` → 1 passed |
| Focused test command (GREEN, 1.2, + guards) | `npx vitest run tests/unit/ChatComposer.test.tsx tests/unit/ChatPanel.test.tsx tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` |
| Discovered-dependency confirmation (AFTER deleting the button, BEFORE touching ChatPanel.*) | `npx vitest run tests/unit/ChatPanel.test.tsx -t "test_new_chat_detaches_conversation_id_instead_of_clearing_local_state"` → 1 failed — `getByRole("button", { name: "Nuevo chat" })` found nothing |
| GREEN result (final, after fixing ChatPanel.tsx/.test.tsx) | 6 files passed, 75 tests passed, 2 skipped (the 2 pre-existing documented skips) |
| Runtime harness | N/A — vitest/jsdom, no Docker/live backend/Playwright in this slice |
| Rollback boundary | Revert all 4 touched files (`ChatComposer.tsx`, `ChatComposer.test.tsx`, `ChatPanel.tsx`, `ChatPanel.test.tsx`) together — they are one coupled change, not independently revertable, because `ChatPanel.tsx` would not compile against a `ChatComposer` missing `onNewChat`/`canClear` |

### What was removed and why (real deletion, not a no-op)

- `ChatComposer.tsx`: the `＋ Nuevo chat` `<button>` element, its surrounding deviation comment
  block, and the `onNewChat`/`canClear` props from `ChatComposerProps` (not merely left unused —
  removed entirely, since nothing renders them anymore).
- `ChatComposer.test.tsx`: `test_new_chat_button_placement_deviation_reanchored_to_slice_a`
  (pinned the button's deviation comment, which no longer exists) is GONE, replaced by
  `test_chat_composer_does_not_render_new_chat_button`. The now-unused `readFileSync`/`resolve`
  imports (that test's only consumers) were removed too.
- `ChatPanel.tsx`: the `onNewChat={handleNewChat}`/`canClear={history.length > 0}` props at the
  `<ChatComposer>` call site; the `handleNewChat` function itself (its only caller was the deleted
  button — confirmed by grep before deleting); `reset` dropped from the `useQueryKnowledge`
  destructure (its only use was inside `handleNewChat`). Three stale comments referencing
  "＋ Nuevo chat" / "task 2.12/2.13" were reworded to describe what remains true (the
  `?new=1`-route-driven detach path, `conversation-route-intent-resolves-panel-state`, not yet
  implemented in this file — that is unit 11's job).
- `ChatPanel.test.tsx`: `test_new_chat_detaches_conversation_id_instead_of_clearing_local_state`
  removed, replaced with a comment explaining why (see file for the exact note) rather than a
  silent deletion.

### What was NOT done (explicitly, per the orchestrator's instruction)

- The `?new=1` route intent (`conversation-route-intent-resolves-panel-state`) is NOT implemented
  here — that is unit 11, slice 4. `ChatPanel.tsx`'s `conversationId` prop already supports it
  structurally (unchanged in this unit); only the route file that would pass `null` does not exist
  yet.
- No E2E spec references the old button (`grep` over `tests/e2e/` found zero matches), so no E2E
  file needed touching.

## Cross-cutting guards

`tests/unit/token-ledger.test.ts`, `tests/unit/no-light-mode-tokens.test.ts`,
`tests/unit/token-contrast.test.ts`, `tests/unit/components/text-field.test.tsx` were included in
every targeted run across all three units and passed every time.

## Typecheck

`npm run typecheck` (`tsc --noEmit`) → exit 0, **0 errors**. Run after unit 7 (mid-point check) and
again after unit 1 (final) — both clean.

## Final consolidated confirmation (units 6, 7, 1 together)

`npx vitest run tests/unit/components/ConversationListItem.test.tsx
tests/unit/components/AppSidebarClient.test.tsx tests/unit/AppSidebar.test.tsx
tests/unit/AppNav.test.tsx tests/unit/ChatComposer.test.tsx tests/unit/ChatPanel.test.tsx
tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts
tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx`
→ **10 files passed, 106 tests passed, 2 skipped** (the 2 pre-existing documented
`ChatPanel.test.tsx` skips — not a regression).

## TDD Cycle Evidence (Strict TDD Mode)

| Task | RED | GREEN | REFACTOR / MUTATION |
|---|---|---|---|
| 6.1/6.2 | Confirmed FAIL (import resolution error) | Confirmed PASS (41 tests, 5 files) | N/A — no mutation required for this unit |
| 7.1/7.2 | Confirmed FAIL (3/10 new tests genuinely red) | Confirmed PASS (54 tests, 7 files) | 3 mutations: empty/loading (recommended), unresolved-project (added), rail wiring (added) — all confirmed RED then byte-identical revert |
| 7.3 | N/A (regression, not new RED) | Confirmed the 3 pre-existing `AppSidebar`-family tests still pass unmodified | N/A |
| 1.1/1.2 | Confirmed FAIL (button rendered) | Confirmed PASS (75 tests, 6 files, 2 documented skips) | Discovered-dependency check counts as this unit's non-vacuity proof: `ChatPanel.test.tsx`'s button-click test was proven to genuinely flip from green to red as a DIRECT consequence of the GREEN change, before being retired |

## Timing (wall clock, per unit)

| Unit | Start | End | Duration | Result |
|---|---|---|---|---|
| 6 — `ConversationListItem` | 18:34:17 | 18:36:51 | 2m34s | Done, GREEN, no mutation |
| 7 — Sidebar variant composition (+ 3 mutations) | 18:39:49 | 18:47:16 | 7m27s | Done, GREEN, 3 mutations evidenced |
| Typecheck (mid-point) | 18:47:16 | 18:47:36 | ~20s | 0 errors |
| 1 — Retire `＋ Nuevo chat` (+ discovered ChatPanel.tsx/.test.tsx scope) | 18:47:36 | 18:54:33 | 6m57s | Done, GREEN, discovered-dependency evidence in lieu of a synthetic mutation |
| Final consolidated run + typecheck | 18:54:33 | 18:55:20 (approx) | ~50s | 0 errors, 106/106 passing (+2 documented skips) |
| **Total (units 6, 7, 1)** | 18:34:17 | ~18:55:20 | **~21m** | 3/3 units complete, in the required order |

Comparison to slice 1's baseline (~2.3 min/unit without mutation, ~3.6 min/unit with one): unit 6
(2m34s, no mutation) is in line; unit 7 (7m27s, 3 mutations) is longer than slice 1's single-
mutation units, proportionate to running three separate mutation cycles instead of one; unit 1
(6m57s) is longer than slice 1's average specifically BECAUSE of the discovered `ChatPanel.tsx`/
`ChatPanel.test.tsx` dependency — the button deletion itself was mechanical.

## Status

7/7 assigned sub-tasks complete across units 6 (6.1-6.2), 7 (7.1-7.3), and 1 (1.1-1.2) — all
marked `[x]` in `tasks.md`. Combined with slice 1: units 1, 2, 3, 4, 5, 6, 7 are now all complete;
units 8, 9, 10, 11, 12, 13 remain. Explicitly stopped after unit 1, per the orchestrator's
instruction — units 8-13 were not started and no file under their scope was touched. No commit was
made — tree left dirty per instructions; the orchestrator commits at the checkpoint. Next
recommended action: orchestrator review/commit, then `sdd-apply` again for slice 3 (units 8, 9, 10)
when authorized.

## Slice 2 checkpoint — orchestrator corrections

### Unit 7 shipped without the wordmark. Fixed.

The apply agent flagged, as an unverified assumption, that the `agente-de-soporte` variant omits the
wordmark, reading the spec's "rail / separator / panel" as an exhaustive list. **The assumption was
wrong.** Verified against the authoritative Figma variant `1080:21062` (file
`7325bmdNoMfqj4s4vtkvyV`): the wordmark spans the FULL width above the rail/panel split, exactly as
in `tipo=inicio`. Shipping without it would have made the logo vanish on entering `/chat` — a visible
regression introduced by a variant switch.

Fix: the variant now renders a full-width wordmark row above a `flex min-h-0 flex-1` row holding
rail + separator + panel, reusing the inicio branch's markup verbatim so the two cannot drift.
Covered by `test_sidebar_agente_de_soporte_variant_keeps_the_wordmark`.

This is exactly why declaring an assumption beats resolving it silently: the flag is what got it
checked.

### A false red, recorded because it nearly passed as evidence

The first version of that test called a `renderSidebar(...)` helper that **does not exist** in
`AppSidebarClient.test.tsx`. Mutating the component then produced a red — but the red came from
`Cannot find name 'renderSidebar'`, NOT from the missing wordmark. It failed for a reason unrelated
to its own name, which is precisely the failure mode the non-vacuity rule exists to catch, and it
would have been accepted as proof.

Redone honestly: the test was rewritten using the file's real fixture pattern
(`mockUsePathname` / `projectStore` / `mockConversations` / `authenticateWithRecognizedRole` /
`render(<AppSidebarClient />)`), and the mutation re-run. The genuine red reads
`Unable to find an accessible element with the role "img" and name "Tekiio"`. Revert verified with
`diff -q`.

**Transferable rule:** when a mutation turns a test red, read the failure MESSAGE, not just the
colour. A red for the wrong reason is not evidence.

### Remaining assumption, still unverified

"Nueva consulta" is implemented with a `Plus` icon rather than a literal `+` character. The Figma
render is ambiguous at that size and both readings are defensible; left as implemented and cheap to
change.

### Final slice 2 state

107 targeted tests passing plus 2 pre-existing documented skips; `npm run typecheck` 0 errors.

## Slice 3 — the apply agent died mid-run; the orchestrator finished it

The slice 3 agent terminated on a NETWORK error (`ENOTFOUND`), not a work failure. Its last message
reported ten tests green and said it was about to run the guards, typecheck and the mandatory
mutation. So the code landed but **the mandatory mutation had never run**, and units 8-9 were ticked
while all of unit 10 was left unticked even though its implementation was present in
`ConversationTitleClient.tsx`.

That combination is the dangerous one: green tests, no mutation evidence, and the agent's own note
that "all 10 pass on first real implementation attempt". Ten tests passing on the first attempt is
precisely the vacuity pattern that hit slice 2, where four of ten new tests in one unit passed for
the wrong reason.

### Mutation 10.3, run by the orchestrator — and split in two

The task asked for one mutation. Escape and the empty-title guard are two DISTINCT cancel paths, so
each was mutated separately; one mutation covering both would leave the other path unproven.

**A — Escape falls through to commit.** `cancelEdit()` in the Escape branch replaced with
`commitOrCancel(draft)`. `diff -q` confirmed the file changed. Result: RED on
`test_navbar_rename_escape_cancels_without_request`, message
`AssertionError: expected "vi.fn()" to not be called at all, but actually been called 1 times`.
Reverted with `cp`, verified byte-identical.

**B — the empty-title guard removed.** The `if (trimmed === "") { cancelEdit(); return; }` block
deleted. `diff -q` confirmed the change. Result: RED on
`test_navbar_rename_empty_title_cancels_instead_of_erroring`, same assertion message. Reverted with
`cp`, verified byte-identical.

Both reds were checked by MESSAGE, not colour — the rule this change added after the orchestrator's
own false red in slice 2. Each names the behaviour under test and reports the mutation firing, so
both cancel paths are genuinely covered. The other eight tests stayed green under both mutations,
which is the expected shape: each mutation is precisely targeted rather than breaking the suite.

### What this cost, and the durable lesson

A background agent dying mid-run leaves work that LOOKS finished: typecheck clean, tests green,
checkboxes partly ticked. The missing piece was invisible in every signal except the agent's own
final sentence. **When an agent fails, do not read its tree state as its verdict** — reconcile the
checkboxes against the code, and re-run whatever evidence step it announced but never reached.

---

# Apply progress: figma-conversation-chrome — Slice 4 (units 11, 12, 13 — the LAST slice)

Branch: `openspec/slice-a-chrome-conversacion`. Mode: hybrid (openspec `tasks.md` + Engram mirror).
Strict TDD: enabled. Scope: units 11, 12, 13 ONLY, per the orchestrator's explicit slice boundary.
Combined with slices 1-3: ALL 13 work units are now complete. Stopped after unit 13 — the full
suite, coverage, and Playwright suite-wide were explicitly NOT run in this batch; that is the
orchestrator's gate, run once after this slice.

## Unit 11 — Route wiring (`chat/[conversationId]/page.tsx`, `chat/page.tsx` `?new=1`)

Files: `apps/frontend/app/(app)/chat/[conversationId]/page.tsx` (new),
`apps/frontend/app/(app)/chat/page.tsx` (modified), `apps/frontend/tests/unit/ChatConversationPage.test.tsx`
(new), `apps/frontend/tests/unit/ChatPage.test.tsx` (modified).

Design decision recorded (not literally spelled out by tasks.md, needed to implement it): the new
detail-route page is a SELF-CONTAINED duplicate of `chat/page.tsx`'s auth/project-selector shell
(same claims -> activeProjectId resolution), not a shared extracted component. This matches this
unit's own rollback-boundary text verbatim ("Delete the new page; revert the search-param read in
chat/page.tsx — degrades to slice (b) exactly") — a shared component would leave an orphaned file
behind a delete-only rollback. The two pages differ ONLY in how each resolves
`ChatPanel.conversationId`: the route segment (detail page) vs. resume-latest/`?new=1` (bare
`/chat`).

Per the codebase's established "mock the hook, not the component" convention
(`AppSidebarClient.test.tsx`/`AppTopBarClient.test.tsx`), both test files spy on
`useLatestConversation`/`useConversationTurns` (converted from static factory mocks to automock +
`mockReturnValue`) rather than mocking `ChatPanel` itself, asserting WHICH arguments `ChatPanel`'s
own tri-state logic received — `ChatPanel`'s tri-state logic itself is not re-tested here (that is
`ChatPanel.test.tsx`'s job).

| Evidence | Value |
|---|---|
| Focused test command (RED) | `npx vitest run tests/unit/ChatConversationPage.test.tsx` (module missing) and `npx vitest run tests/unit/ChatPage.test.tsx` (2 new tests) |
| RED result | `ChatConversationPage.test.tsx`: 1 failed suite, 0 tests — `Failed to resolve import "@/app/(app)/chat/[conversationId]/page"`. `ChatPage.test.tsx`: 2 failed, 5 passed — `useLatestConversation` called with `"proj-test"` instead of `null` |
| Focused test command (GREEN, + guards) | `npx vitest run tests/unit/ChatConversationPage.test.tsx tests/unit/ChatPage.test.tsx tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` |
| GREEN result | 6 files passed, 46 tests passed |
| Runtime harness | N/A — vitest/jsdom, no Docker/live backend |
| Rollback boundary | Delete `chat/[conversationId]/page.tsx`; revert the `useSearchParams`/ternary diff in `chat/page.tsx` — degrades to slice (b) exactly (tasks.md's own rollback note) |

### A self-inflicted false red, fixed the same way slice 2's was

The first draft of the new/modified docblock comments literally contained the word "search" (in
"search param") and the literal substring "router.replace" — both banned/matched by this file's
OWN pre-existing regression tests (`test_chat_page_docblock_does_not_claim_search_capability_at_sources`
bans `/search/i` in the docblock; my OWN new test bans `/router\.replace/` in the source). Both
pre-existing/new tests genuinely failed for the WRONG reason (prose, not behaviour) on the first
run. Read by message, not colour, per the standing rule: reworded to "the `new` URL parameter" and
"this file performs no client-side URL rewrite", re-ran, both passed for the right reason.

### Mutation 11.3 (mandatory) — run as TWO separate mutations, not one

Per the "when one mutation is asked for, check it covers every path" lesson (unit 10, slice 3): the
tri-state is implemented across TWO files/branches, so one mutation would leave the other unproven.

**Mutation A — `chat/[conversationId]/page.tsx` (hardcode `conversationId={undefined}` regardless
of the route param).**
1. Backup: `cp "app/(app)/chat/[conversationId]/page.tsx" <scratchpad>/chat-conversationId-page.tsx.bak`.
2. Mutation: `<ChatPanel projectId={activeProjectId} conversationId={conversationId} />` →
   `conversationId={undefined}`.
3. Change confirmed: `diff -q` → files differ (exit 1).
4. Red confirmed: `npx vitest run tests/unit/ChatConversationPage.test.tsx -t
   "test_conversation_detail_page_passes_route_param_as_conversation_id"` → 1 failed —
   `useLatestConversation` expected `[null]`, received `["proj-test"]` (both calls) — i.e. the
   route would silently resume the latest conversation instead of opening `/chat/c-1`'s own.
5. Revert: `cp <backup> "app/(app)/chat/[conversationId]/page.tsx"`; `diff -q` → exit 0 (byte-identical).

**Mutation B — `chat/page.tsx` (`?new=1` falls through to the same default).**
1. Backup: `cp "app/(app)/chat/page.tsx" <scratchpad>/chat-page.tsx.bak`.
2. Mutation: `conversationId={isDetachedNewChat ? null : undefined}` → `conversationId={undefined}`
   unconditionally.
3. Change confirmed via `diff -q` (exit 1).
4. Red confirmed: `npx vitest run tests/unit/ChatPage.test.tsx` → 2 failed, 5 passed — BOTH
   `test_chat_page_new_param_passes_null_conversation_id_to_chat_panel` and
   `test_new_param_url_is_not_canonicalized_after_first_answer` failed the same way (`null`
   expected, `"proj-test"` received); the 5 pre-existing tests were unaffected.
5. Revert: `cp <backup> "app/(app)/chat/page.tsx"`; `diff -q` → exit 0 (byte-identical).

Post-revert confirmation (both mutations): `npx vitest run tests/unit/ChatConversationPage.test.tsx
tests/unit/ChatPage.test.tsx tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts
tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` → **6 files passed, 46
tests passed**.

### Regression (11.4) and type note

`test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar` and
`test_two_pane_layout_files_and_their_tests_are_deleted` (pre-existing) both still pass, confirmed
in every run above. No assertion in this unit was rewritten to check `ChatPanel`'s prop TYPE
specifically (the union already included `null` before this unit, unchanged), so the
`npm run typecheck`-as-RED-instrument case this task flags did not arise — noted rather than
silently skipped.

### Coverage-gate note (factual observation, not a deviation)

`vitest.config.ts`'s coverage `include` is `["components/**", "lib/**", "stores/**"]` — `app/**`
(where both page files in this unit live) is NOT included. The branches added in `chat/page.tsx`
and the new `chat/[conversationId]/page.tsx` therefore do not count toward the 80% branches gate
regardless of test coverage, contrary to this batch's instruction that "unit 11 adds route branches
— cover each" implied a coverage-gate stake. Both branches were tested anyway because tasks.md's
own 11.1 RED list requires it independent of the coverage technicality — this note only flags that
the coverage-gate framing doesn't literally bind here.

## Unit 12 — E2E: PATCH stub + rename spec

Files: `apps/frontend/tests/e2e/fixtures/mock-backend.ts` (modified),
`apps/frontend/tests/e2e/conversation-rename.spec.ts` (new).

### Environment: the documented webServer-timeout workaround, applied and reverted

`playwright.config.ts`'s own `webServer` (`npm run build && npm run start`, 180000ms timeout) was
not used directly. Workaround applied exactly as recorded from slice (b): `npm run build` (succeeded;
confirms `/chat/[conversationId]` compiles as `ƒ /chat/[conversationId]`, 897 B / 211 kB First Load
JS), then `NEXT_PUBLIC_E2E_TEST=true npm run start` in the background (port 3000, confirmed up via
polling), then `playwright.config.ts`'s `reuseExistingServer` flipped `false` → `true` for the
duration of the run. Reverted with `cp` from a backup immediately after; `diff -q` → exit 0
(byte-identical). The background server was then killed by resolving its PID from `netstat -ano`
(port 3000 owner) and `taskkill //PID <pid> //T //F` — confirmed stopped (`curl` to port 3000
unreachable afterward).

### A second self-inflicted false red — a stray `*/` inside a JSDoc comment

The spec's first draft literally wrote `` `PATCH /projects/*/conversations/*` `` inside its own
`/** ... */` header comment. The substring "...projects**/*/**conversations..." contains a literal
`*/` (the two characters right after "projects"), which is a BLOCK-COMMENT TERMINATOR — it closed
the JSDoc comment early, and everything after it up to the REAL `*/` was parsed as JavaScript,
producing `ReferenceError: conversations is not defined` at load time (a parse-time false red, not
a test failure). Same class of hazard as CLAUDE.md's "never write markdown with backticks from a
shell string" note, one level down: a glob-style comment example can silently self-terminate a
block comment. Fixed by rewording to prose ("a PATCH request to the conversation's detail route")
that never places a bare `*` directly before a `/`; confirmed no other `*/` occurrences via
`grep -n '\*/'` before rerunning. The SAME check was run against the new
`tests/unit/helpers/stripComments.ts` (which legitimately discusses `/* ... */` syntax in prose)
— written with the `*\/` escaped form already established by `token-ledger.test.ts`'s own
pre-existing comment, confirmed by the same grep to contain only its one real terminator.

| Evidence | Value |
|---|---|
| Focused test command (RED, 12.1) | `npx playwright test conversation-rename` (server up, `reuseExistingServer: true`) |
| RED result | `TimeoutError: page.waitForResponse: Timeout 20000ms exceeded` — reached the point of pressing Enter after filling the rename input, then timed out waiting for the PATCH response (no PATCH branch registered yet); the test correctly navigated, found the rename trigger by role/name, and entered edit mode before failing — confirms the RED is for the right reason, not an earlier setup defect |
| Focused test command (GREEN, 12.2) | `npx playwright test conversation-rename` (after adding the PATCH branch) |
| GREEN result | **1 passed** (1.4s) — the spec ACTUALLY RAN, not merely authored |
| Regression check | `npx playwright test analyst-flow` → 3 failed, 2 passed. All 3 failures are the SAME pre-existing `getByRole("combobox")` defect this batch is explicitly told not to fix/count (guard renders only for `projectIds.length > 1`, the E2E login helper issues one project id) — `mock_backend_intercepts_conversation_get_routes` (GET routes) and `analyst_ve_control_alta_source` still pass, confirming the PATCH addition introduced zero new failures |
| Runtime harness | Playwright + `mock-backend.ts`; no Docker/live backend — a real `next start` production server, but no database and no FastAPI backend process |
| Rollback boundary | Revert the PATCH branch in `mock-backend.ts`'s `handleConversationsRequest`; delete `conversation-rename.spec.ts` — fully independent of every other unit |

### Not done: 12.3 (full `npm run test:e2e` control)

Deliberately NOT run in this batch — the orchestrator's explicit instruction for this slice was to
run targeted tests only and STOP after unit 13, without running the full suite/coverage/Playwright
suite-wide (that is the orchestrator's own gate, run once after this slice). The FOCUSED
`analyst-flow.spec.ts` regression check above substitutes for it at unit-12 scope: it confirms no
new failures and reproduces exactly the documented pre-existing exclusions. `viewer-flow.spec.ts`
and the rest of the E2E suite were NOT run in this batch — left for the orchestrator's gate.

## Unit 13 — Text-field adoption debt (VER-009, FIXVAL-001/002)

Files: `apps/frontend/components/ui/text-field.tsx` (modified),
`apps/frontend/tests/unit/helpers/stripComments.ts` (new),
`apps/frontend/tests/unit/token-ledger.test.ts` (modified),
`apps/frontend/tests/unit/components/text-field.test.tsx` (modified).

Handled with the extra care the orchestrator's instructions called for: `text-field.test.tsx` is
one of the four cross-cutting guards every targeted run in this whole change has included, and both
defects being fixed live INSIDE it.

### FIXVAL-001 — bare `readFileSync` at (former) line 175

Extracted the read-and-check loop body from
`test_every_legacy_input_entry_actually_has_a_hand_rolled_input` into a named function,
`checkHasHandRolledInput(relPath)`, so a synthetically-missing path could be exercised directly
without mutating the shared `LEGACY_INPUT_FILES` array another test also iterates. The extraction
itself was verified NEUTRAL first (bare `readFileSync`, no try/catch, byte-for-byte the same logic
just moved) before any fix landed.

| Evidence | Value |
|---|---|
| Focused test command (RED) | `npx vitest run tests/unit/components/text-field.test.tsx` |
| RED result | 1 failed, 11 passed — `expected [Function] to not throw an error but 'Error: ENOENT: no such file or directory, open ...DoesNotExistForFixval001.tsx' was thrown` — reproduces TODAY's exact defect (an uncaught fs exception, not a clean assertion failure) |
| Focused test command (GREEN) | `npx vitest run tests/unit/components/text-field.test.tsx` (after wrapping the `readFileSync` call in the same try/catch shape as lines 151-157) |
| GREEN result | 12 passed |

### FIXVAL-002 — comment-blind `/<input/` regex at (former) line 176

Extracted `stripComments` out of `token-ledger.test.ts` (was a local, unexported function) into
`tests/unit/helpers/stripComments.ts` (exported), matching this repo's established
`tests/unit/helpers/` convention (`tsxScan.ts`, `jwt.ts`). `token-ledger.test.ts` now imports it;
the extraction alone (no behaviour change) was verified neutral — `npx vitest run
tests/unit/token-ledger.test.ts` → 10/10 passed, unchanged from before the extraction. Also
extracted `hasHandRolledInputInText(content)` inside `text-field.test.tsx` — the text-level core of
`checkHasHandRolledInput`, mirroring `token-ledger.test.ts`'s own `hasLiveConsumerInText`/
`hasLiveConsumer` split — so the comment-stripping behaviour could be asserted against a literal
string instead of a fixture file.

| Evidence | Value |
|---|---|
| Focused test command (RED) | `npx vitest run tests/unit/components/text-field.test.tsx` |
| RED result | 1 failed, 12 passed — `expected true to be false` on a literal string whose only `<input` text lives inside a `//` comment: the bare `/<input/` regex matched it, proving today's guard would treat a comment-only mention as a real hand-rolled input |
| Focused test command (GREEN, + token-ledger) | `npx vitest run tests/unit/components/text-field.test.tsx tests/unit/token-ledger.test.ts` |
| GREEN result | 2 files passed, 23 tests passed |

### VER-009 — stale header comment in `text-field.tsx`

Removed the false "`ChatPanel`... remain hand-rolled" claim (its own input has always lived in
`ChatComposer.tsx` — already established by `test_every_legacy_input_entry_actually_has_a_hand_rolled_input`'s
own docstring, RELI-006) and added the second real adopter this slice/change introduced:
`ConversationTitleClient.tsx`'s inline rename input (unit 10, slice 3). Prose-only change; no test
asserts the header comment's wording, so no RED/GREEN cycle applies here — confirmed the rest of
the suite (below) stayed green after the edit.

### Guard-still-guards proof (mandatory per this batch's explicit instruction)

Proving the REPAIRED check still catches the ORIGINAL problem class (a `LEGACY_INPUT_FILES` entry
that renders no real input) — not merely that the new tests pass:

1. Backup: `cp components/molecules/SourceConfigFields.tsx <scratchpad>/SourceConfigFields.tsx.bak`.
2. Mutation: `sed -i 's/<input/< input/g'` on `SourceConfigFields.tsx` — breaks both of its real
   `<input` occurrences (a space inserted right after `<`) without touching any other file, so the
   check has a genuinely non-vacuous real-file target instead of only a synthetic string.
3. Change confirmed: `diff -q` → files differ (exit 1).
4. Red confirmed: `npx vitest run tests/unit/components/text-field.test.tsx -t
   "test_every_legacy_input_entry_actually_has_a_hand_rolled_input"` → 1 failed —
   `expected [ Array(1) ] to deeply equal []`, received
   `["components/molecules/SourceConfigFields.tsx (renders no input — the entry asserts nothing)"]`
   — the exact message the fixed function is supposed to produce for a genuinely vacuous entry.
5. Revert: `cp <backup> components/molecules/SourceConfigFields.tsx`; `diff -q` → exit 0
   (byte-identical).
6. Post-revert confirmation: `npx vitest run tests/unit/components/text-field.test.tsx` → 13 passed.

This demonstrates the try/catch (FIXVAL-001) did not swallow the "renders no input" branch, and the
`stripComments` call (FIXVAL-002) did not blind the check to a REAL missing `<input>` in production
code — the guard was fixed without being repaired into vacuity. The OTHER pre-existing guard in this
file (`test_text_field_primitive_not_imported_by_remaining_legacy_inputs`, the not-imported check)
was not itself modified by this unit and was not separately re-mutated — its own try/catch (lines
151-157) was already the PATTERN this unit's fix was mirrored from, unchanged.

### Final consolidated confirmation (unit 13)

`npx vitest run tests/unit/components/text-field.test.tsx tests/unit/token-ledger.test.ts
tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts` → **4 files passed, 39
tests passed**.

## Cross-cutting guards (all three units)

`tests/unit/token-ledger.test.ts`, `tests/unit/no-light-mode-tokens.test.ts`,
`tests/unit/token-contrast.test.ts`, `tests/unit/components/text-field.test.tsx` were included in
every targeted vitest run across all three units and passed every time.

## Typecheck

`npm run typecheck` (`tsc --noEmit`) → exit 0, **0 errors**. Run after unit 11 and again after unit
13 — both clean.

## Final consolidated confirmation (units 11, 12, 13 together — vitest only)

`npx vitest run tests/unit/ChatConversationPage.test.tsx tests/unit/ChatPage.test.tsx
tests/unit/components/text-field.test.tsx tests/unit/token-ledger.test.ts
tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts` → **6 files passed, 48
tests passed**. Plus unit 12's E2E spec, run separately via Playwright (see above): **1 passed**.

## TDD Cycle Evidence (Strict TDD Mode)

| Task | RED | GREEN | REFACTOR / MUTATION |
|---|---|---|---|
| 11.1/11.2 | Confirmed FAIL (module missing; `useLatestConversation` called with the project id instead of `null`) | Confirmed PASS (46 tests, 6 files) | 11.3: TWO mutations (one per file/branch), both confirmed RED then byte-identical revert |
| 11.4 | N/A (regression, not new RED) | Confirmed the 2 pre-existing `chat-route-single-column` tests still pass | N/A — no type-only rewrite needed this unit |
| 12.1/12.2 | Confirmed FAIL (`page.waitForResponse` timeout — no PATCH stub) | Confirmed PASS (1 passed, spec actually executed) | No mutation required by tasks.md for this unit; a focused `analyst-flow.spec.ts` regression run substituted for the excluded 12.3 gate |
| 13.1/13.2 (FIXVAL-001) | Confirmed FAIL (uncaught `ENOENT`) | Confirmed PASS (12 tests) | Guard-still-guards mutation (SourceConfigFields.tsx `<input` removed) confirmed RED with the correct message, then byte-identical revert |
| 13.3/13.4 (FIXVAL-002) | Confirmed FAIL (`expected true to be false`) | Confirmed PASS (2 files, 23 tests) | Same guard-still-guards mutation above also exercises this path (stripComments applied, still catches the real vacuous file) |

## Timing (wall clock, per unit)

| Unit | Start | End | Duration | Result |
|---|---|---|---|---|
| 11 — Route wiring (`chat/[conversationId]`, `?new=1`) + 2 mutations | 20:28:02 | 20:33:27 | 5m25s | Done, GREEN, both mutations evidenced |
| 12 — E2E PATCH stub + rename spec (incl. build + server start/stop) | 20:33:47 | 20:43:03 | 9m16s | Done, GREEN, spec actually ran (1 passed) |
| 13 — Text-field debt (FIXVAL-001/002, VER-009) + guard-still-guards mutation | 20:43:18 | 20:49:13 | 5m55s | Done, GREEN, mutation evidenced |
| **Total (units 11-13)** | 20:28:02 | 20:49:13 | **~21m11s** | 3/3 units complete |

## Explicitly NOT done in this slice (by design, per the orchestrator's instructions)

- Full test suite / `npm run test:coverage` / `npm run lint` / `npm run test:e2e` (full,
  suite-wide) — deferred to the orchestrator's gate, run once after this slice (tasks.md G.1-G.3).
  This includes unit 12.3's own control run.
- `viewer-flow.spec.ts`, `shell-and-home.spec.ts`, `token-storage.spec.ts`, `unauthenticated.spec.ts`
  — not run in this batch; only `conversation-rename` (new) and `analyst-flow` (regression check)
  were run via Playwright.
- VER-005, VER-010, and the stale `textfield-primitive-lands-adoption-deferred` "tres call sites"
  scenario wording — explicitly OUT of scope per this batch's instructions; not touched.
- No commit was made — tree left dirty per instructions; the orchestrator commits at the checkpoint.

## Status

13/13 work units complete across all four slices (2, 3, 4, 5 / 6, 7, 1 / 8, 9, 10 / 11, 12, 13) —
every sub-task `[x]` in `tasks.md` except 12.3 and the full-suite gate section (G.1-G.3), both
deliberately deferred to the orchestrator's post-slice gate per this batch's explicit instruction.
Next recommended action: orchestrator runs the full suite/coverage/lint/E2E gate once, then
`sdd-verify`.
