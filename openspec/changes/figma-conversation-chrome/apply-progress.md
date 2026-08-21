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
