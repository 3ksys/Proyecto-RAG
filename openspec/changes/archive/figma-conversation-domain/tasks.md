# Tasks: figma-conversation-domain — slice (b), server-loaded conversation history

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~520-620 (13 units across ~11 files + tests) |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 (foundation: types + phase + hooks) → PR 2 (ChatPanel rewrite + new-chat/turn-conflict/feedback) → PR 3 (QueryClient unification + citation-spec correction + E2E) |
| Delivery strategy | ask-on-risk |
| Chain strategy | feature-branch-chain |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: feature-branch-chain
400-line budget risk: High

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| 1 | `types/api.ts` conversation + query-identity types | PR 1 | `npm run test -- types/api` | N/A — type-only, `tsc --noEmit` | remove added interfaces/fields |
| 2 | `queryPhase` gains `"loading"` | PR 1 | `npm run test -- queryPhase` | N/A — pure function unit | revert `queryPhase.ts` |
| 3 | Conversation hooks (turns + latest-resume) | PR 1 | `npm run test -- useConversation` | N/A — mocked `apiClient` | delete `lib/api/useConversation*.ts` + tests |
| 4 | `useQueryKnowledge` conversation_id wiring | PR 1 | `npm run test -- useQueryKnowledge` | N/A — mocked `apiClient` | revert `useQueryKnowledge.ts` |
| 5 | `ChatPanel` server-loaded history, string ids, loading wiring | PR 2 | `npm run test -- ChatPanel` | N/A — mocked hooks | revert `ChatPanel.tsx` to PR1 tip |
| 6 | Null-`answer` turn retry affordance | PR 2 | `npm run test -- ChatPanel -t "answer.*null\|retry"` | N/A | revert the retry-affordance block in `ChatPanel.tsx` |
| 7 | 409 turn-conflict toast + refetch | PR 2 | `npm run test -- ChatPanel -t "409\|conflict"` | N/A | revert the conflict-handling block |
| 8 | New-chat detaches conversation | PR 2 | `npm run test -- ChatPanel -t "Nuevo chat\|new.chat"`, `npm run test -- ChatComposer` | N/A | revert `handleNewChat` + composer comment |
| 9 | Feedback in-memory declared deviation (D6) | PR 2 | `npm run test -- ChatPanel -t "feedback"` | N/A | revert feedback-reset assertion/doc only |
| 10 | Single `QueryClient` | PR 3 | `npm run test -- providers`, `npm run test -- ChatPage` | N/A — unit-mounted providers | restore nested provider in `chat/page.tsx` |
| 11 | `chat-query` citation-wording verification | PR 3 | `npm run test -- MessageBubble SourceGroupList` | N/A | revert added assertions only |
| 12 | E2E mock-backend conversation stubs + analyst flow | PR 3 | `npx playwright test analyst-flow` | Playwright against `mock-backend.ts` (no real backend/DB needed) | revert `mock-backend.ts` + `analyst-flow.spec.ts` diffs |
| 13 | `chat/page.tsx` docblock correction | PR 3 | `npm run test -- ChatPage -t "docblock"` | N/A | revert comment text only |

## Phase 1: Foundation types and pure logic (PR 1)

- [x] 1.1 RED — `apps/frontend/tests/unit/types/api.test.ts`: add
  `test_conversation_turn_type_has_nullable_answer_and_both_confidence_fields` asserting
  `Conversation`, `ConversationDetail`, `ConversationTurn` shapes and `QueryRequest.conversation_id`
  / `QueryResponse.conversation_id`/`message_id` compile-time via a type-level fixture (fails: types
  don't exist yet). Req: `types-api-includes-conversation-and-query-identity-fields`.
- [x] 1.2 GREEN — `apps/frontend/types/api.ts`: add `Conversation`, `ConversationDetail`,
  `ConversationTurn` interfaces and extend `QueryRequest`/`QueryResponse` with
  `conversation_id`/`message_id` per spec.
- [x] 1.3 RED — `apps/frontend/tests/unit/queryPhase.test.ts`: add
  `test_history_loading_phase_suppresses_empty_state` (isHistoryLoading=true, historyLength=0 →
  expects `"loading"`, not `"empty"`) and `test_at_most_one_role_status_element_while_pending`
  re-verified for `"loading"`. Fails: no `"loading"` member yet. Req:
  `history-loading-phase-suppresses-empty-state`.
- [x] 1.4 GREEN — `apps/frontend/lib/chat/queryPhase.ts`: add `"loading"` to `QueryPhase`, add
  `isHistoryLoading` to `DeriveQueryPhaseInput`, return `"loading"` when
  `isHistoryLoading && !isPending` before the `historyLength` check.
- [x] 1.5 MUTATION (mandatory — guard surface) — mutate `queryPhase.ts` line 4 (`if (isHistoryLoading...) return "loading"`)
  to `return "empty"` and confirm 1.3's new test fails; this proves the test actually pins the
  branch, not just the `"loading"` string literal existing somewhere.
- [x] 1.6 RED — `apps/frontend/tests/unit/useConversationTurns.test.ts` (new): mocked `apiClient` GET
  `/projects/{id}/conversations/{cid}` returns turns; assert hook exposes `{data, isLoading}`
  mapped to `ConversationDetail`. Req: `conversation-turns-load-from-server-on-mount`.
- [x] 1.7 GREEN — `apps/frontend/lib/api/useConversationTurns.ts` (new, template
  `useSources.ts:24-36`): `useQuery(["conversation", projectId, conversationId], ...)`.
- [x] 1.8 RED — `apps/frontend/tests/unit/useLatestConversation.test.ts` (new): mocked `apiClient`
  GET `/projects/{id}/conversations?limit=1`; empty list → hook exposes `null` without throwing.
  Req: `bare-chat-resumes-latest-conversation`.
- [x] 1.9 GREEN — `apps/frontend/lib/api/useLatestConversation.ts` (new): `useQuery` over
  `?limit=1`, returns first item or `null`.
- [x] 1.10 RED — `apps/frontend/tests/unit/useQueryKnowledge.test.ts`: add
  `test_use_query_knowledge_sends_conversation_id_null_for_new_conversation` and
  `test_follow_up_question_reuses_active_conversation_id`. Req:
  `query-request-response-carries-conversation-and-message-id`.
- [x] 1.11 GREEN — `apps/frontend/lib/api/useQueryKnowledge.ts`: extend `QueryInput` with
  `conversation_id: string | null`, include it in the POST body (lines 44-58).

## Phase 2: ChatPanel rewrite (PR 2, depends on Phase 1)

- [x] 2.1 RED — `apps/frontend/tests/unit/ChatPanel.test.tsx`: add
  `test_chat_panel_loads_turns_from_server_on_mount` and
  `test_open_sources_uses_string_turn_id` (mocked `useConversationTurns` returning two turns with
  string ids). Req: `conversation-turns-load-from-server-on-mount`.
- [x] 2.2 GREEN — `apps/frontend/components/organisms/ChatPanel.tsx`: accept optional
  `conversationId?: string | null` prop (line 126-128); change `ChatMessage.id` to `string`
  (line 99-103); replace `useState<ChatMessage[]>([])` (line 131) with
  `useConversationTurns(projectId, conversationId)` seeding initial history; change
  `openSourcesForMessageId` to `string | null` (line 137); change `feedback` to
  `Record<string, "up" | "down">` (line 140); replace `id: Date.now()` (line 147) with the
  server's `message_id` from the mutation response.
- [x] 2.3 MUTATION (mandatory — id-type migration guard) — in the rewritten `openMessage` lookup
  (was line 184, `history.find((m) => m.id === openSourcesForMessageId)`), mutate the comparison to
  coerce both sides to `Number(...)` before comparing; confirm 2.1's string-id test fails (a stale
  numeric coercion would silently match turn `"2"` against turn `2` or match nothing) — this proves
  the test exercises the string comparison, not just the type annotation.
- [x] 2.4 RED — `apps/frontend/tests/unit/ChatPanel.test.tsx`: add
  `test_at_most_one_role_status_element_while_pending` case for the new `"loading"` phase and
  `test_bare_chat_with_no_conversations_renders_empty_state`. Req:
  `history-loading-phase-suppresses-empty-state`, `bare-chat-resumes-latest-conversation`.
- [x] 2.5 GREEN — `apps/frontend/components/organisms/ChatPanel.tsx`: when `conversationId` prop is
  absent, call `useLatestConversation(projectId)` first (D2, resume-latest); pass
  `isHistoryLoading` into `deriveQueryPhase`; render `EmptyQueryState` only when phase is `"empty"`.
- [x] 2.6 MUTATION (mandatory — guard surface, loading phase in the panel) — mutate the
  `isHistoryLoading` argument passed to `deriveQueryPhase` in `ChatPanel.tsx` to a hardcoded
  `false`; confirm 2.4's `EmptyQueryState`-absent-during-fetch assertion fails (proves the wiring,
  not just the pure function, gates the flash).
- [x] 2.7 RED — `apps/frontend/tests/unit/ChatPanel.test.tsx`: add
  `test_null_answer_turn_shows_question_and_retry_control` (turn with `answer: null`) asserting the
  question renders, a failure indicator renders, a retry control exists, and no `role="alert"`
  appears for that turn alone. Req: `null-answer-turn-renders-retry-affordance`.
- [x] 2.8 GREEN — `apps/frontend/components/organisms/ChatPanel.tsx`: in the history-mapping block
  (was lines 192-230), branch on `msg.response.answer === null` to render the question, a
  "no se pudo generar una respuesta" indicator, and a retry button calling
  `handleSubmit(msg.question)` instead of `MessageBubble`.
- [x] 2.9 MUTATION (mandatory — guard surface, null-answer rendering) — mutate the null-answer
  branch condition in `ChatPanel.tsx` from `msg.response.answer === null` to
  `msg.response.answer === undefined`; confirm 2.7's test fails, proving the test exercises the
  `null` sentinel the backend actually emits (RAG failure), not merely "falsy answer".
- [x] 2.10 RED — `apps/frontend/tests/unit/ChatPanel.test.tsx`: add
  `test_409_conflict_shows_toast_and_refetches_turns` (mocked `useQueryKnowledge` rejecting with
  `ApiError{status:409, detail:'Conflict.'}`). Req: `turn-conflict-shows-generic-toast-and-refetches`.
- [x] 2.11 GREEN — `apps/frontend/components/organisms/ChatPanel.tsx`: reuse the existing
  `role="alert"` error block (was lines 247-254) for 409 without special-casing the message, and
  call the conversation-turns query's `refetch()` in the mutation's `onError` when `status === 409`.
- [x] 2.12 RED — `apps/frontend/tests/unit/ChatPanel.test.tsx`: add
  `test_new_chat_detaches_conversation_id_instead_of_clearing_local_state` asserting the next
  `useQueryKnowledge` call after "＋ Nuevo chat" carries `conversation_id: null`.
  `apps/frontend/tests/unit/ChatComposer.test.tsx`: replace the `TODO(#2b)` assertion (line 179)
  with `test_new_chat_button_placement_deviation_reanchored_to_slice_a`. Req:
  `new-chat-button-detaches-conversation-transitional-deviation`.
- [x] 2.13 GREEN — `apps/frontend/components/organisms/ChatPanel.tsx`: `handleNewChat` (was lines
  172-178) stops clearing `history`/`feedback`/`openSourcesForMessageId`; instead resets the active
  `conversation_id` ref to `null` and lets the next `/query` create a new conversation.
  `apps/frontend/components/organisms/ChatComposer.tsx` (line 101): remove `TODO(#2b)`, add a
  comment naming the sidebar "+ Nueva consulta" action in slice (a) as the placement replacement.
- [x] 2.14 RED — `apps/frontend/tests/unit/ChatPanel.test.tsx`: add
  `test_reload_preserves_answer_but_loses_feedback_vote_declared_deviation` (feedback keyed by
  string turn id, remounted panel shows `feedback[turnId] === null`/undefined).
  Req: `answer-feedback-persists-in-memory-only-declared-deviation`.
- [x] 2.15 GREEN — confirm `ChatPanel.tsx`'s `feedback` state (already `Record<string,...>` from
  2.2) is component-local and NOT seeded from server data on mount — no production change expected
  beyond 2.2; if the RED test in 2.14 fails for a different reason, fix only the state-seeding path.

## Phase 3: Client unification, spec-correction verification, E2E (PR 3)

- [x] 3.1 RED — `apps/frontend/tests/unit/ChatPage.test.tsx`: add
  `test_chat_page_does_not_mount_a_nested_query_client_provider`. Req:
  `single-query-client-for-app`.
- [x] 3.2 RED — `apps/frontend/tests/unit/providers.test.tsx` (new): assert root `QueryClient`
  `defaultOptions` include `mutations: { retry: false }` alongside existing
  `queries: { staleTime: 60_000 }`.
- [x] 3.3 GREEN — `apps/frontend/app/(app)/chat/page.tsx` (lines 32-43): remove the nested
  `QueryClient`/`QueryClientProvider`. `apps/frontend/app/providers.tsx` (lines 29-34): add
  `mutations: { retry: false }` to the existing `defaultOptions`.
- [x] 3.4 VERIFY — `apps/frontend/tests/unit/MessageBubble.test.tsx`: confirm/add an assertion that
  no DOM node contains the literal "Fuente #1"/"Fuente #3" text (scenario: "cada fuente deduplicada
  produce una tarjeta ... sin 'Fuente #N'"). Req: `render-answer-y-sources-como-citaciones`.
- [x] 3.5 VERIFY — `apps/frontend/tests/unit/ChatPanel.test.tsx`: confirm/add assertions for the
  aggregate-refusal case (zero `source-group`, zero `cite-chip-*`, no toast) and the
  no-context/null-confidence badge cases already described in spec scenarios. Req:
  `aggregate-refusal-renderiza-rechazo-con-badge-neutral`,
  `caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo`.
- [x] 3.6 GREEN (only if 3.4/3.5 uncover a gap) — fix the specific `MessageBubble.tsx` or
  `SourceGroupList.tsx` render path the failing assertion points to; do not touch unrelated markup.
  (No gap found — not needed; see apply-progress.md.)
- [x] 3.7 RED — `apps/frontend/tests/e2e/fixtures/mock-backend.ts`: current stubs are `**/query`
  (line 42) and `**/projects/*/sources` (line 67) only; add a Playwright test in
  `apps/frontend/tests/e2e/analyst-flow.spec.ts` asserting `GET /projects/*/conversations` and
  `GET /projects/*/conversations/*` are intercepted (fails: 404/unhandled today). Req:
  `e2e-mock-backend-stubs-conversation-routes`.
- [x] 3.8 GREEN — `apps/frontend/tests/e2e/fixtures/mock-backend.ts`: add the two conversation GET
  route stubs, returning fixtures matching `conversation-endpoints` contract shapes.
- [x] 3.9 GREEN — `apps/frontend/tests/e2e/analyst-flow.spec.ts`: update the existing analyst flow
  assertion to accept a source reachable either inline or via the "Fundamentado en N fuentes" pill,
  and assert the mock `/query` response includes `conversation_id`/`message_id`. Req:
  `e2e-flujo-chat-completo-analyst`.
- [x] 3.10 RED — `apps/frontend/tests/unit/ChatPage.test.tsx`: add
  `test_chat_page_docblock_does_not_claim_search_capability_at_sources` asserting the file's header
  comment contains neither "search"/"buscar" nor "filter"/"filtrar" tied to `/sources`.
- [x] 3.11 GREEN — `apps/frontend/app/(app)/chat/page.tsx` (lines 8-13): rewrite the docblock to
  describe only shipped capability (full-project source exploration at `/sources` without
  search/filter; per-answer sources via `SourcesDrawer`). Req:
  `chat-page-comment-does-not-claim-removed-search-capability`.

## Phase 4: Gates

Ran 2026-08-21. Recorded by observed evidence only: a gate is ticked when its result was
SEEN, never when it was merely expected to hold.

- [x] 4.1a `npm run lint` — PASS, exit 0. One `react-hooks/exhaustive-deps` WARNING at
  `app/(app)/chat/page.tsx:44` on the `projectIds` expression. Verified PRE-EXISTING: the diff
  `origin/dev..HEAD` does not touch that initialization. Warnings do not fail `next lint`.
- [x] 4.1b `npm run typecheck` — PASS, 0 errors.
- [x] 4.1c Full vitest suite — **CLOSED by CI: `test:frontend` PASSED on pipeline #8607** (merge
  commit `0fb9c4c` into `dev`), alongside `lint:frontend`. This confirms the local failures were
  machine saturation and not regressions. Original local finding, kept for the record:
  Two consecutive `npx vitest run --coverage` runs failed DIFFERENT file sets (4, then 12), every
  failure being `Test timed out in 5000ms` rather than an assertion. The same specs pass in
  isolation (5 files, 123 passed / 2 skipped), including two the change never touched
  (`CreateSourceForm`, `AppSidebar`). vitest reported 1504s of `environment` time inside a 245s
  wall clock — parallel contention on the dev machine, not a regression. A third local run would
  compound the saturation without producing trustworthy signal either way, so the verdict is
  deferred to the CI runner, which executes the same commands on a dedicated arm64 host.
  `task ci:validate` passed on all 8 yml files first, because a broken pipeline runs 0 jobs and
  would return a green that proves nothing.
- [x] 4.2 Playwright — 3 failures in `tests/e2e/analyst-flow.spec.ts`, all one PRE-EXISTING cause:
  the test calls `getByRole("combobox")`, but `app/(app)/chat/page.tsx` renders that control only
  for `projectIds.length > 1` while `tests/e2e/helpers/auth.ts:67` always issues a single
  `project_ids` entry. Verified against `git show HEAD`: both the calls and the guard predate this
  slice; the guard came in with `bca8fdc`. **CI does not run Playwright for the frontend**
  (`.gitlab/ci/lint.yml` runs lint+typecheck, `.gitlab/ci/test.yml` runs `npm test`), so these do
  not gate the pipeline. Not made worse by this change; left declared rather than papered over.
- [x] 4.3 80% coverage gate — **CLOSED 2026-08-21: measured, then wired so it actually runs.**
  Measured BEFORE enabling (enabling a gate without knowing it passes ships a red pipeline):
  92.09% statements, 85.31% branches, 92.63% functions, 94.09% lines — all above 80. `test:frontend`
  now runs `npm run test:coverage`, `testTimeout` is 20000ms, and `json-summary` + `cobertura`
  reporters were added. Enforcement proven non-vacuous: a narrowed run failed with explicit
  threshold ERRORs. Original finding, kept because it explains why the gate was inert: The gate is
  enforced by NOBODY: `npm test` is `vitest run` with no `--coverage`, and no `.gitlab/ci` job adds
  it, so the thresholds in `vitest.config.ts` never execute in CI. (The coverage-exclusion comments
  in `.gitlab/ci/test.yml:118-172` justify dropping `--cov` from the BACKEND memory job, where
  instrumenting tests that measure peak memory and wall clock is counterproductive by definition —
  they are not a blanket decision about frontend coverage.) So this task cannot be closed by running
  a pipeline; closing it requires deciding whether the frontend threshold should be enforced at all,
  and if so wiring `--coverage` into `test:frontend`. Local detail that still applies: `coverage/` was never written because both
  runs failed before the reporter emitted, and no `json-summary` reporter is configured, so the
  number exists only in run stdout and there is no artifact to read after the fact. Deferred to CI
  with 4.1c.

### Durable fix if this recurs

The fragile part is the 5000ms default `testTimeout` against this project's heavy jsdom setup.
Raising `testTimeout` in `vitest.config.ts` — and adding a `json-summary` coverage reporter so the
number survives a failed run — would make this gate diagnosable instead of ambiguous. Out of scope
for this slice; recorded so the next person does not re-derive it.

## Requirement-to-task coverage

All 16 requirements mapped to a task naming a concrete file: 5 MODIFIED → tasks 3.4, 3.5(x2), 3.9,
2.12-2.13. 11 ADDED → tasks 1.1-1.2, 1.10-1.11, 1.8-1.9, 1.3-1.6/2.4-2.6, 2.10-2.11, 3.1-3.3,
2.14-2.15, 2.7-2.9, 1.1-1.2 (types), 3.7-3.8, 3.10-3.11. No unmapped requirement.
