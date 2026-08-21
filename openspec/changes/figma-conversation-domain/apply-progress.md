# Apply progress — Phase 1 (tasks 1.1–1.11)

Branch: `openspec/slice-b-spec-and-ingest-archive`. Stopped exactly at 1.11, per instructions.
Tree left dirty — no commits made (orchestrator commits per work unit).

## Deviation from the task table (file paths)

Tasks.md names test files under `apps/frontend/tests/unit/types/api.test.ts` and
`apps/frontend/tests/unit/queryPhase.test.ts`. Neither path exists; the real repo co-locates these
tests with their source (`apps/frontend/types/api.test.ts` + `api.test-types.ts`,
`apps/frontend/lib/chat/queryPhase.test.ts`). Used the real, existing files instead of creating a
parallel pair under `tests/unit/`, to avoid two competing suites for the same module.

## Work unit 1 — types (1.1 + 1.2)

Files: `apps/frontend/types/api.ts`, `apps/frontend/types/api.test-types.ts`,
`apps/frontend/types/api.test.ts`.

- Added `Conversation`, `ConversationDetail`, `ConversationTurn`, `ListConversationsResponse`
  (the last one NOT in the task list — see "Extra type" below) to `api.ts`.
- Made `QueryRequest.conversation_id` and `QueryResponse.conversation_id`/`message_id`
  **required** (not optional), per the spec text ("`QueryRequest` MUST incluir
  `conversation_id: string | null`" / task 1.11's own body describes explicit-null semantics,
  never omission). This required fixing 4 pre-existing fixtures in `api.test-types.ts`
  (`queryReq`, `queryReqMinimal`, `queryResp`, `queryRespNull`, `queryRespLowConf`) and two
  `@ts-expect-error` negative fixtures (`_badQueryResp`, `_badQueryUsage`) that predate this
  slice and did not carry the new fields.
- **RED evidence is `npm run typecheck`, not `npm run test -- types/api`.** Vitest (esbuild)
  does not type-check; a fixture with extra/missing properties still passes at runtime because
  JS doesn't enforce object shape. Confirmed by running `npx vitest run types/api.test.ts`
  BEFORE the types existed — 17/17 passed anyway. `npm run typecheck` is the only command that
  actually goes RED (11 errors: missing members, excess-property). This matches the file's own
  docblock convention: "The REAL type safety is enforced by tsc."
  - RED: `npm run typecheck` → 11 errors (`Conversation`/`ConversationDetail`/`ConversationTurn`
    not exported; `conversation_id` not on `QueryRequest`; `conversation_id`/`message_id` not
    on `QueryResponse`; one unused `@ts-expect-error`).
  - GREEN: `npm run typecheck` → 0 errors in `types/api.ts` and `types/api.test-types.ts`.
    (Remaining errors after this unit are in `ChatPanel.tsx`/`ChatPanel.test.tsx` — see
    "Known cross-phase typecheck break" below.)
  - GREEN: `npx vitest run types/api.test.ts` → 1 file, 17 tests passed.

### Extra type not in the task list: `ListConversationsResponse`

Read `apps/backend/src/mobeats_kb/api/schemas/conversations.py` to get the exact wire shape
(the batch brief said to mirror `openspec/specs/conversation-endpoints/spec.md`, which names the
per-item projection but not the list envelope). The backend wraps the list:
`ListConversationsResponse { conversations: ConversationSummaryOut[] }` — a bare array was NOT
the actual contract, deliberately, per that schema file's own docstring ("a top-level array
cannot grow a sibling field... without breaking every existing client", mirroring
`ListSourcesResponse`). Added `ListConversationsResponse` to `api.ts` and used it in
`useLatestConversation` (work unit 4). This was necessary to implement 1.9 correctly and is
flagged here because it's not in the 1.1/1.2 task text.

## Work unit 2 — queryPhase (1.3–1.5, including mandatory mutation)

File: `apps/frontend/lib/chat/queryPhase.ts`, `apps/frontend/lib/chat/queryPhase.test.ts`.

- RED: `npx vitest run lib/chat/queryPhase.test.ts` → 2 failed / 4 passed
  (`test_history_loading_phase_suppresses_empty_state`,
  `test_at_most_one_role_status_element_while_pending` both expected `"loading"`, got `"empty"`).
- GREEN: added `"loading"` to `QueryPhase`, `isHistoryLoading?: boolean` to
  `DeriveQueryPhaseInput`, and `if (isHistoryLoading && !isPending) return "loading";` before the
  existing checks. `npx vitest run lib/chat/queryPhase.test.ts` → 6/6 passed.
- **Mutation (1.5), mandatory:**
  1. Backed up `queryPhase.ts` to the scratchpad dir BEFORE mutating (sha256
     `a1f05af2fb076ade0bc1a8e79b5697e6183604b58755162474da0313babba910` — verified backup ==
     original via `sha256sum` before touching the file).
  2. Mutated the branch to `if (isHistoryLoading && !isPending) return "empty";`.
  3. Verified the file actually changed: `diff -q` reported a difference vs. the backup —
     confirmed the mutation applied, not a no-op.
  4. Ran `npx vitest run lib/chat/queryPhase.test.ts` → RED confirmed: the same 2 tests failed
     again with the same `expected 'loading', received 'empty'` message, proving 1.3's tests pin
     the branch itself, not just the string literal.
  5. Reverted with `cp` from the scratchpad backup (never `git checkout --`, per the destructive
     trap warning — the tree had uncommitted work from this same batch).
  6. Verified the revert: `diff -q` reported no difference, and `sha256sum` matched the pre-
     mutation hash exactly on both sides.
  7. Re-ran `npx vitest run lib/chat/queryPhase.test.ts` → 6/6 passed (GREEN restored).

## Work unit 3 — useConversationTurns (1.6 + 1.7)

Files: `apps/frontend/tests/unit/useConversationTurns.test.ts` (new),
`apps/frontend/lib/api/useConversationTurns.ts` (new).

- RED: `npx vitest run tests/unit/useConversationTurns.test.ts` → failed suite, "Failed to
  resolve import `@/lib/api/useConversationTurns`" (module doesn't exist yet).
- GREEN: implemented the hook (template `useSources.ts:24-36`, `useQuery` keyed
  `["conversation", projectId, conversationId]`, `enabled: !!projectId && !!conversationId`).
  `npx vitest run tests/unit/useConversationTurns.test.ts` → 2/2 passed.
- Minor correction to the task text: 1.6 says the hook exposes `{data, isLoading}`; for the
  *disabled* case (no `conversationId`), TanStack Query v5 reports `isLoading: false` /
  `isPending: true` — matched the existing `useSources.test.ts` convention
  (`isPending`/`isFetching`) instead of asserting `isLoading` there, to avoid asserting a false
  claim about v5 semantics. The success-path assertion still uses `isLoading`.

## Work unit 4 — useLatestConversation (1.8 + 1.9)

Files: `apps/frontend/tests/unit/useLatestConversation.test.ts` (new),
`apps/frontend/lib/api/useLatestConversation.ts` (new).

- RED: `npx vitest run tests/unit/useLatestConversation.test.ts` → failed suite, "Failed to
  resolve import `@/lib/api/useLatestConversation`".
- GREEN: implemented the hook over `GET /projects/{id}/conversations?limit=1`, unwrapping
  `ListConversationsResponse.conversations[0] ?? null`. `npx vitest run
  tests/unit/useLatestConversation.test.ts` → 3/3 passed (success, empty-list→null, disabled).

## Work unit 5 — useQueryKnowledge (1.10 + 1.11)

Files: `apps/frontend/tests/unit/lib/api/useQueryKnowledge.test.ts`,
`apps/frontend/lib/api/useQueryKnowledge.ts`.

- RED: `npx vitest run tests/unit/lib/api/useQueryKnowledge.test.ts` → 2 failed / 4 passed. Both
  new tests failed on the body diff (`toHaveBeenCalledWith` mismatch): actual POST body had no
  `conversation_id` key.
- GREEN: extended `QueryInput` with `conversation_id: string | null` (required, matching the
  `QueryRequest` decision above) and included it in the POST body. `npx vitest run
  tests/unit/lib/api/useQueryKnowledge.test.ts` → 6/6 passed.
- Also updated 3 pre-existing `mutate({...})` call sites in this same test file (they predate
  this slice and omitted the new required field) to pass `conversation_id: null`, and the
  `MOCK_RESPONSE` fixture to carry `conversation_id`/`message_id` — otherwise `npm run typecheck`
  would fail on this file even though this file's own vitest run stayed green (esbuild doesn't
  type-check, same root cause as work unit 1).

## Guard tests (run after every unit)

`npx vitest run tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts
tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` → 4 files, 37 tests
passed, no regressions at any point in this batch.

## Final combined run (this batch's files + guards)

`npx vitest run types/api.test.ts lib/chat/queryPhase.test.ts
tests/unit/useConversationTurns.test.ts tests/unit/useLatestConversation.test.ts
tests/unit/lib/api/useQueryKnowledge.test.ts tests/unit/token-ledger.test.ts
tests/unit/no-light-mode-tokens.test.ts tests/unit/token-contrast.test.ts
tests/unit/components/text-field.test.tsx` → **9 files, 71 tests, all passed.**

## Known cross-phase typecheck break (expected, NOT fixed here — Phase 2 scope)

`npm run typecheck` (full repo) currently reports errors in:
- `components/organisms/ChatPanel.tsx:169` — calls `mutate({project_id, question})` without the
  now-required `conversation_id`.
- `tests/unit/ChatPanel.test.tsx` (6 call sites) — constructs `QueryResponse`-shaped literals
  missing `conversation_id`/`message_id`.

Both are named, in-scope files for tasks 2.1–2.13 (`ChatPanel` rewrite), which this batch was
explicitly told NOT to start. This is the expected, sequenced consequence of making
`QueryRequest`/`QueryResponse`/`QueryInput` fields required in Phase 1 before Phase 2 updates
their only production/test consumer. Flagging this explicitly rather than silently widening the
types back to optional (which would contradict the spec's MUST) or silently starting Phase 2.
Phase 4's gate (`npm run typecheck` once, full suite green) is where this must be verified clean,
after Phase 2 lands.

## What was NOT done, and why

- Did not touch `ChatPanel.tsx`, `ChatComposer.tsx`, `app/providers.tsx`, `app/(app)/chat/page.tsx`,
  `mock-backend.ts`, or `analyst-flow.spec.ts` — all Phase 2/3 scope.
- Did not run the full test suite or `npm run lint` — Phase 4 scope, targeted tests only per
  instructions.
- Did not start any container/backend — this slice is frontend-only, vitest needs neither.

---

# Phase 2 — ChatPanel rewrite (PR 2)

Executor: sdd-apply, batch 2. Repo clean at `c029c99` (batch 1's commit) at start.
`npm run typecheck` before this batch: **8 errors** (1 `ChatPanel.tsx:169`, 7
`ChatPanel.test.tsx` literals — recorded by batch 1 as the expected cross-phase break).
`npm run typecheck` after this batch: **0 errors.**

Six work units, matching the orchestrator's commit boundaries.

## Work unit 1 — server history + id migration (2.1-2.3)

Files: `apps/frontend/tests/unit/ChatPanel.test.tsx`, `apps/frontend/components/organisms/ChatPanel.tsx`.

- Added `vi.mock("@/lib/api/useConversationTurns")` / `vi.mock("@/lib/api/useLatestConversation")`
  plus `mockConversationTurns()`/`mockLatestConversation()` helpers and a `beforeEach` default
  (data undefined/null, isLoading false) so every pre-existing test in the file keeps working
  unmodified once `ChatPanel` starts calling these hooks — sanity-checked green (19 passed/2
  skipped) before adding any new test.
- RED: added `test_chat_panel_loads_turns_from_server_on_mount` and
  `test_open_sources_uses_string_turn_id` (two server turns, string ids "turn-1"/"turn-2").
  Both failed on first attempt with an unrelated error (missing `mockHook({})` call); fixed and
  re-ran — failed for the right reason: the "fundamentado en 1 fuente" pill was not found because
  `ChatPanel` did not yet consume `conversationId`.
- GREEN: rewrote `ChatPanel.tsx` — `conversationId?: string | null` prop; `ChatMessage.id: string`
  (narrowed `response` to a new `ChatMessageResponse` type instead of full `QueryResponse`, since a
  persisted `ConversationTurn` carries no `conversation_id`/`message_id`); `turnToChatMessage`/
  `responseToChatMessage` mappers; `openSourcesForMessageId`/`feedback` keyed by string;
  `activeConversationId` state (resolved once from `useLatestConversation` when `conversationId`
  prop is `undefined`, guarded by a `resumeAttemptedRef` so a later detach is never re-clobbered);
  `useConversationTurns(projectId, activeConversationId)` seeds `history` via an effect that ALSO
  clears `history` to `[]` when `activeConversationId === null` (load-bearing for work unit 5);
  `mutate(...)` now sends `conversation_id: activeConversationId`; `onSuccess` adopts
  `data.conversation_id` and appends via `responseToChatMessage`.
  Full-file run afterwards found 1 pre-existing failure:
  `test_clicking_an_empty_state_suggestion_chip_reaches_mutate_with_that_question` (assertion
  didn't expect the now-required `conversation_id: null`). Updated the assertion. Re-ran — 21
  passed / 2 skipped.
- **Mutation (2.3), mandatory — id-type migration guard:**
  1. Backed up `ChatPanel.tsx` to the scratchpad dir, verified via `sha256sum` match before
     mutating.
  2. Mutated the `openMessage` lookup to coerce both sides via `Number(...)`.
  3. `diff -q` against the backup confirmed the mutation landed (not a no-op).
  4. Reran the targeted string-id test — RED confirmed: `Number("turn-1")`/`Number("turn-2")`
     both evaluate to `NaN`, and `NaN === NaN` is `false`, so the lookup matches nothing — exactly
     the "silently matches the WRONG turn (or nothing)" failure this guard exists to catch.
  5. Reverted with `cp` from the scratchpad backup (never `git checkout --`). `diff -q` confirmed
     byte-identical revert; `sha256sum` matched pre-mutation on both sides.
  6. Full-file run — GREEN restored (21 passed/2 skipped).

## Work unit 2 — resume-latest and panel loading (2.4-2.6)

Files: same two.

- RED: added `test_at_most_one_role_status_element_while_pending_in_loading_phase` (explicit
  `conversationId`, `useConversationTurns` mocked `isLoading: true`) and
  `test_bare_chat_with_no_conversations_renders_empty_state`. The loading-phase test failed for
  the right reason: `isHistoryLoading` was already wired into `deriveQueryPhase` as part of work
  unit 1's larger rewrite, but nothing in the render tree consumed the "loading" phase value yet —
  zero role="status" elements found. The bare-chat test passed immediately (the empty-phase wiring
  already existed from Phase 1).
- GREEN: added a queryPhase === "loading" block rendering the same Spinner atom (different label,
  "Cargando conversación..."), placed before the "empty" block. Full-file run — 23 passed / 2
  skipped.
- **Mutation (2.6), mandatory — guard surface, panel wiring:**
  1. Backed up `ChatPanel.tsx`, verified via `sha256sum`.
  2. Mutated the `deriveQueryPhase({...})` call to hardcode `isHistoryLoading: false`.
  3. `diff -q` confirmed the mutation landed.
  4. Reran the targeted loading-phase test — RED confirmed: zero role="status" found (phase falls
     through to "empty" since historyLength === 0 and isPending === false), proving the PANEL's
     wiring of `isHistoryLoading` into `deriveQueryPhase` is what's under test, not just the pure
     function (which already has its own Phase 1 mutation).
  5. Reverted with `cp`; `diff -q` confirmed byte-identical.
  6. Full-file run — GREEN restored (23 passed/2 skipped).

## Work unit 3 — null-answer retry affordance (2.7-2.9)

- RED: added `test_null_answer_turn_shows_question_and_retry_control` (one server turn with
  `answer: null`). Failed: the "no se pudo generar una respuesta" text was not found (branch
  didn't exist).
- GREEN: in the history-mapping block, branch on `msg.response.answer === null` BEFORE the normal
  `MessageBubble` render: shows the question bubble, "No se pudo generar una respuesta para esta
  pregunta.", and a "Reintentar" button calling `handleSubmit(msg.question)`. Full-file run — 24
  passed / 2 skipped.
- **Mutation (2.9), mandatory — guard surface, null-answer sentinel:**
  1. Backed up, verified via `sha256sum`.
  2. Mutated the condition to `msg.response.answer === undefined`.
  3. `diff -q` confirmed the mutation landed.
  4. RED confirmed: `null !== undefined`, so the branch never triggers; the turn falls through to
     `MessageBubble` with `answer={null}`, which never renders "no se pudo generar" — proving the
     test pins the `null` sentinel the backend actually emits, not "any falsy answer".
  5. Reverted with `cp`; `diff -q` byte-identical. Full-file run — GREEN restored (24 passed/2
     skipped).

## Work unit 4 — 409 toast + refetch (2.10-2.11)

- **Deviation from strict per-task RED-then-code, disclosed honestly:** the 409-to-refetch effect
  (watching `error?.status === 409`, calling `turnsQuery.refetch()`) was already written as part of
  work unit 1's single larger `ChatPanel.tsx` rewrite (the whole component was restructured in one
  pass, not literally task-by-task) — reusing the existing role="alert" block needed no extra
  code beyond what already existed. When `test_409_conflict_shows_toast_and_refetches_turns` was
  added, it passed on the first run (not a true RED). To avoid claiming a fabricated RED, this
  was verified non-vacuously instead: temporarily wrapped the condition as `if (false && status
  === 409)`, confirmed the test failed (refetch never called), reverted with `cp` from a
  pre-mutation backup, confirmed `diff -q` byte-identical, and confirmed GREEN again. This is
  disclosed as a deviation from the literal RED-then-GREEN sequencing this task list specifies,
  not hidden.
- Full-file run — 25 passed / 2 skipped.

## Work unit 5 — new-chat detaches conversation (2.12-2.13)

Files: `ChatPanel.tsx`, `ChatComposer.tsx`, `tests/unit/ChatPanel.test.tsx`,
`tests/unit/ChatComposer.test.tsx`.

- Added `test_new_chat_detaches_conversation_id_instead_of_clearing_local_state`. First run threw
  an uncaught `TypeError: reset is not a function` — the `mockHook` test helper's base object never
  included `reset`, a latent gap only exposed now because this is the first test to actually click
  "＋ Nuevo chat" with the generic `mockHook` (older tests either had empty history, disabling the
  button, or used `mockHookWithAsyncSubmit`, which does provide `reset`). Fixed by adding a
  `reset` default to `mockHook`. Re-ran — passed immediately, same "already implemented by work
  unit 1" situation as work unit 4: `handleNewChat` already only called `setPendingQuestion(null);
  setActiveConversationId(null); reset();` and the history-seeding effect (from work unit 1)
  already clears `history` to `[]` whenever `activeConversationId === null` — exactly the
  mechanism task 2.13 describes (the visible history empties AS A CONSEQUENCE, not by
  `handleNewChat` clearing it directly).
  Verified non-vacuously: temporarily removed the `setActiveConversationId(null)` line from
  `handleNewChat`, confirmed RED ("pregunta previa" stayed in the DOM after clicking "＋ Nuevo
  chat"), reverted with `cp`, confirmed `diff -q` byte-identical, confirmed GREEN again.
- `ChatComposer.tsx`: replaced the old TODO-style comment with one that (a) does not contain that
  literal marker string and (b) names slice (a)'s sidebar "+ Nueva consulta" action as the
  placement replacement; also relabels the file's own Spec docblock reference to the renamed
  requirement.
  `ChatComposer.test.tsx`: replaced the old deviation-documented test with
  `test_new_chat_button_placement_deviation_reanchored_to_slice_a` (asserts absence of the old
  marker string AND presence of a "slice (a)" reference).
  RED: failed (old comment still had the literal marker string). GREEN attempt #1 still failed —
  the replacement comment's own prose ("not ... anymore") accidentally still matched the marker
  regex; reworded to avoid embedding the marker string at all. Re-ran — passed.
  Combined `ChatComposer.test.tsx` + `ChatPanel.test.tsx` run — 38 passed / 2 skipped.

## Work unit 6 — feedback D6 (2.14-2.15)

- Added `test_reload_preserves_answer_but_loses_feedback_vote_declared_deviation`: mounts with one
  answered turn, votes "up" (confirms a status-role confirmation mounts), unmounts, mounts a FRESH
  `ChatPanel` seeded from the same server turn (simulating a reload), asserts the answer is still
  visible but no status-role confirmation exists (no persisted vote).
  Passed on the first run — exactly what task 2.15 itself predicts ("no production change expected
  beyond 2.2"; `feedback` was already `Record<string, ...>`-typed component state, never seeded
  from `turnToChatMessage`/server data). This is NOT a deviation — the task explicitly anticipates
  this outcome, unlike work units 4/5's undisclosed-until-now bundling. No code change made for
  this unit.

## Final combined run (Phase 2 files + guards)

`npx vitest run tests/unit/ChatPanel.test.tsx tests/unit/ChatComposer.test.tsx
tests/unit/token-ledger.test.ts tests/unit/no-light-mode-tokens.test.ts
tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx` — 6 files, 76
passed / 2 skipped (pre-existing, unrelated), 78 total.

## Typecheck (the acceptance bar)

- **Before this batch:** 8 errors — `ChatPanel.tsx:169` (missing `conversation_id` in the mutate
  call) + 7 literals in `ChatPanel.test.tsx` missing `conversation_id`/`message_id` on
  QueryResponse-typed fixtures (`FULL_RESPONSE`, two `it.skip` fixtures, two
  tabular-aggregation-guard fixtures, two mockHookWithSequentialResponses fixtures).
- Fixed the production error as part of work unit 1 (mutate now sends `conversation_id`).
- Fixed all 7 test-literal errors by adding `conversation_id`/`message_id` to each fixture
  (distinct per-test ids — the two sequential-response messages in
  `test_clicking_a_messages_pill_...` deliberately get distinct ids so `history`'s `key={msg.id}`
  never collides across them).
- **After this batch:** `npm run typecheck` — **0 errors.**

## Deviations from the task list, disclosed plainly

1. `ChatPanel.tsx` was rewritten as one coherent unit in work unit 1, not incrementally
   task-by-task across 2.2/2.5/2.8/2.11/2.13 as the numbering might suggest. This is a deliberate
   engineering choice (the props/state/effects are interdependent — `activeConversationId`,
   `isHistoryLoading`, and the history-seeding effect all had to exist together for ANY of the
   later scenarios to be renderable), but it means work units 4 and 5's RED tests did not
   literally fail before the corresponding code existed — both passed on first run because the
   underlying logic shipped in work unit 1. Each such case was verified non-vacuous via a
   temporary-disable-and-revert check (documented above, `cp`-reverted, `diff -q`-confirmed) rather
   than silently accepted. Work unit 6 (2.14/2.15) is different: the task list itself predicts a
   no-op, and that prediction held.
2. Task 2.6's exact wording ("mutate the `isHistoryLoading` argument ... to a hardcoded false")
   was applied literally to the `deriveQueryPhase` call site, per the task text.
3. Added a "loading"-phase Spinner render block to `ChatPanel.tsx` that is not explicitly named by
   any single task number — it follows from combining 2.4 (a test asserting a single status-role
   count during loading) with 2.5's `isHistoryLoading` wiring: the phase existed, but nothing
   rendered for it before this addition. Named here since it is new production code not literally
   transcribed from the task text.
4. `mockHook`'s test helper gained a `reset` default (work unit 5) — a pre-existing gap in the
   Phase 1 test infrastructure, not a Phase 2 task, but required for `handleNewChat`'s `reset()`
   call (present since before this slice) to not throw once a `mockHook`-based test finally
   clicked "＋ Nuevo chat" for the first time.

## What was NOT done, and why (Phase 2)

- Did not touch Phase 3 files (`app/providers.tsx`, `app/(app)/chat/page.tsx`,
  `MessageBubble.test.tsx`, `SourceGroupList.test.tsx`, `mock-backend.ts`,
  `analyst-flow.spec.ts`) — out of scope for this batch, per the explicit instruction to stop at
  2.15.
- Did not run the full test suite, `npm run lint`, or Playwright — Phase 4 scope. Targeted tests
  plus the mandatory cross-cutting guards plus `npm run typecheck` (explicitly in scope as the
  acceptance bar) only.
- Did not start any container/backend — frontend-only, vitest needs neither.
- Did not commit — tree left dirty for the orchestrator to commit per work unit.
