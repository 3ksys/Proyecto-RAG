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
