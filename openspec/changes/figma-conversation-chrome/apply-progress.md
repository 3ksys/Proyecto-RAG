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
