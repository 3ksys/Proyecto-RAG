# Delta for chat-query

## ADDED Requirements

### Requirement: conversation-route-intent-resolves-panel-state

`app/(app)/chat/[conversationId]/page.tsx` MUST read the dynamic route segment and pass it as
`ChatPanel`'s `conversationId` prop (`ChatPanel.tsx:185,188`), so `/chat/{id}` renders that
conversation's transcript. `app/(app)/chat/page.tsx` MUST read the `new` search param: when
`new=1` is present, it MUST pass `conversationId={null}` to `ChatPanel` (the panel's existing
detached-blank-composer state, `ChatPanel.tsx:212-213,241,312`) instead of resolving the latest
conversation. Bare `/chat` (no `new` param) is unchanged — it continues to resume the latest
conversation per `bare-chat-resumes-latest-conversation`, which this requirement does not modify.
The URL is NOT canonicalized after the first question on a `?new=1` tab: the panel adopts the
returned `conversation_id` in memory only (`ChatPanel.tsx:269`); reloading a `?new=1` tab after
asking a question shows a blank composer again, and the created conversation becomes the
resume-latest target of a subsequent bare `/chat` visit.

#### Scenario: a conversation route renders that conversation

- GIVEN a conversation with id `c-1` that has persisted turns
- WHEN the user navigates to `/chat/c-1`
- THEN `ChatPanel` receives `conversationId="c-1"` and renders `c-1`'s transcript
- _Verification vitest:_ `test_conversation_detail_page_passes_route_param_as_conversation_id`

#### Scenario: `?new=1` opens a detached blank composer, not the latest conversation

- GIVEN a project with at least one existing conversation
- WHEN the user navigates to `/chat?new=1`
- THEN `ChatPanel` receives `conversationId={null}` and renders a blank composer, not the latest
  conversation's transcript
- _Verification vitest:_ `test_chat_page_new_param_passes_null_conversation_id_to_chat_panel`

#### Scenario: reloading a `?new=1` tab after answering shows a blank composer again

- GIVEN the user is on `/chat?new=1` and has asked one question, so the panel has adopted a fresh
  `conversation_id` in memory
- WHEN the tab is reloaded
- THEN the URL is still `/chat?new=1`, unchanged by `router.replace`, and the panel renders a blank
  composer again, not the conversation it just created
- _Verification vitest:_ `test_new_param_url_is_not_canonicalized_after_first_answer`

---

### Requirement: chat-composer-drops-new-chat-button

`ChatComposer` MUST NOT render a "＋ Nuevo chat" control. The equivalent action is
`+ Nueva consulta` in the sidebar (`sidebar-agente-de-soporte-variant-renders-conversation-list`,
`frontend-app-shell`), reached via `/chat?new=1`.

#### Scenario: ChatComposer renders no new-chat control

- GIVEN `ChatComposer` rendered with any props
- WHEN the DOM is inspected
- THEN no element with the accessible name or text "＋ Nuevo chat" exists
- _Verification vitest:_ `test_chat_composer_does_not_render_new_chat_button`

---

### Requirement: use-conversations-list-hook-for-sidebar

`lib/api/useConversations.ts` MUST export a `useConversations(projectId: string | null)` hook,
modelled on `useSources.ts:24-36`, using TanStack Query's `useQuery` with key
`["conversations", projectId]`. It MUST call `apiClient<ListConversationsResponse>('/projects/{projectId}/conversations')`
(`Conversation` from `types/api.ts`) when `projectId` is non-null, and MUST NOT fetch when
`projectId` is `null` (`enabled: !!projectId`). It MUST expose `{ data, isLoading, error }`.

#### Scenario: the hook fetches the conversation list for the active project

- GIVEN `vi.mock('../../lib/api/client')` capturing the request
- AND the hook mounted with `renderHook(() => useConversations('proj-1'))`
- WHEN the query settles
- THEN `apiClient` was called with `/projects/proj-1/conversations`
- _Verification vitest:_ `test_use_conversations_fetches_list_for_active_project`

#### Scenario: the hook does not fetch when there is no active project

- GIVEN `renderHook(() => useConversations(null))`
- WHEN the hook mounts
- THEN `apiClient` is never called
- _Verification vitest:_ `test_use_conversations_disabled_without_active_project_id`

---

### Requirement: use-rename-conversation-hook-commits-title-patch

`lib/api/useRenameConversation.ts` MUST export a `useRenameConversation(projectId: string)` hook,
modelled on `useDeleteSource.ts:69-89`, using TanStack Query's `useMutation`. It MUST call
`apiClient('/projects/{projectId}/conversations/{conversationId}', { method: 'PATCH', body: { title } })`
(`PATCH /projects/{pid}/conversations/{cid}`, `api/routers/conversations.py:277-330`). The `title`
argument MUST be trimmed and bounded to 1..80 characters before the request is sent (server-side
bound: `api/schemas/conversations.py:153`, `application/services/conversation_title.py:41`); the
hook MUST NOT send a request for a title that is empty or whitespace-only after trimming.

#### Scenario: the hook sends a PATCH with the trimmed title

- GIVEN `vi.mock('../../lib/api/client')` capturing the request
- AND the hook mounted with `renderHook(() => useRenameConversation('proj-1'))`
- WHEN `result.current.mutate({ conversationId: 'c-1', title: '  New title  ' })`
- THEN `apiClient` is called with method `PATCH` with `/projects/proj-1/conversations/c-1` and body
  `{ title: 'New title' }`
- _Verification vitest:_ `test_use_rename_conversation_sends_patch_with_trimmed_title`

#### Scenario: the hook refuses to send an empty title

- GIVEN the hook mounted as above
- WHEN `result.current.mutate({ conversationId: 'c-1', title: '   ' })`
- THEN `apiClient` is never called
- _Verification vitest:_ `test_use_rename_conversation_rejects_blank_title_without_a_request`

---

### Requirement: conversation-mutations-invalidate-sidebar-list-query

On success, both `useQueryKnowledge` (`lib/api/useQueryKnowledge.ts`) and
`useRenameConversation` MUST call `queryClient.invalidateQueries({ queryKey: ["conversations", projectId] })`.
Under TanStack Query's default non-exact key matching, this single call MUST also invalidate
`["conversations", projectId, "latest"]` (`useLatestConversation.ts:28`). Before this requirement,
`invalidateQueries` existed only for `["sources", ...]` keys (`useDeleteSource.ts:81,85`,
`useUploadSource.ts:107,111`); no conversation-related invalidation existed anywhere in the tree.

#### Scenario: a successful query invalidates the sidebar's conversation list

- GIVEN a mounted `QueryClient` with a spy on `invalidateQueries`
- WHEN `useQueryKnowledge`'s mutation resolves successfully for `project_id: 'p1'`
- THEN `invalidateQueries` is called with a query key matching `["conversations", "p1"]`
- _Verification vitest:_ `test_query_knowledge_success_invalidates_conversations_query`

#### Scenario: a successful rename invalidates the sidebar's conversation list

- GIVEN a mounted `QueryClient` with a spy on `invalidateQueries`
- WHEN `useRenameConversation`'s mutation resolves successfully for `projectId: 'p1'`
- THEN `invalidateQueries` is called with a query key matching `["conversations", "p1"]`
- _Verification vitest:_ `test_rename_conversation_success_invalidates_conversations_query`

#### Scenario: the invalidated prefix also reaches the latest-conversation query

- GIVEN a `QueryClient` with cached data under `["conversations", "p1", "latest"]`
- WHEN `invalidateQueries({ queryKey: ["conversations", "p1"] })` runs
- THEN the `["conversations", "p1", "latest"]` query is also marked stale
- _Verification vitest:_ `test_conversations_prefix_invalidation_reaches_latest_query`

## MODIFIED Requirements

### Requirement: chat-route-single-column-without-two-pane-layout

Both `app/(app)/chat/page.tsx` and `app/(app)/chat/[conversationId]/page.tsx` MUST render a single
column centred on the answer. Neither route MUST import or render `ChatTwoPaneLayout`, and the
fixed `DocumentsSidebar` panel (with `DocSearchInput`/`SourceFilterChips`) MUST NOT exist on
either route — full-project source exploration lives at `/sources`. The four files
(`ChatTwoPaneLayout.tsx`, `DocumentsSidebar.tsx`, `DocSearchInput.tsx`, `SourceFilterChips.tsx`)
and their four tests (`ChatPageLayout.test.tsx`, `DocumentsSidebar.test.tsx`,
`DocSearchInput.test.tsx`, `SourceFilterChips.test.tsx`) remain deleted from the repository.

(Previously: only named `app/(app)/chat/page.tsx`; a second route under `chat/` would have left
the requirement literally true and materially incomplete once `chat/[conversationId]/page.tsx`
existed.)

#### Scenario: neither chat route imports the two-pane layout

- GIVEN `chat/page.tsx` and `chat/[conversationId]/page.tsx` after this change
- WHEN their import graphs are analysed
- THEN neither imports `ChatTwoPaneLayout`, `DocumentsSidebar`, `DocSearchInput`, nor
  `SourceFilterChips`
- _Verification vitest:_ `test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar`,
  `test_chat_detail_page_does_not_import_two_pane_layout_or_documents_sidebar`

#### Scenario: the eight retired files still do not exist

- GIVEN the repository after this change
- WHEN the existence of the eight files listed above is checked
- THEN none exists on disk
- _Verification vitest:_ `test_two_pane_layout_files_and_their_tests_are_deleted`

---

### Requirement: e2e-mock-backend-stubs-conversation-routes

`tests/e2e/fixtures/mock-backend.ts` MUST intercept `GET **/projects/*/conversations`,
`GET **/projects/*/conversations/*`, and `PATCH **/projects/*/conversations/*` (in addition to
the already-stubbed `**/query` and `**/projects/*/sources` routes), returning fixed responses
consistent with the `conversation-endpoints` contract, so `/chat` E2E specs do not depend on a
real backend for history or rename.

(Previously: stubbed only the two GET routes; this slice adds inline rename, which requires the
PATCH route.)

#### Scenario: the mock intercepts the two GET conversation routes

- GIVEN `mock-backend.ts` configured for a `/chat` E2E test
- WHEN the browser issues `GET /projects/proj-1/conversations` and then
  `GET /projects/proj-1/conversations/{id}`
- THEN both requests are intercepted by the mock, never reaching a real backend
- _Verification playwright:_ `mock-backend.ts` (fixture, exercised by the `/chat` specs that use
  it)

#### Scenario: the mock intercepts the PATCH rename route

- GIVEN `mock-backend.ts` configured for a `/chat` E2E test that renames a conversation
- WHEN the browser issues `PATCH /projects/proj-1/conversations/{id}` with a `title` body
- THEN the request is intercepted by the mock and returns a fixed conversation payload with the
  new title
- _Verification playwright:_ `mock-backend.ts` (fixture, exercised by the rename E2E spec)

## REMOVED Requirements

### Requirement: new-chat-button-detaches-conversation-transitional-deviation

(Reason: this requirement documented a transitional deviation — keeping "＋ Nuevo chat" in
`ChatComposer` "until the sidebar action exists" (its own text). This slice ships that sidebar
action (`+ Nueva consulta`, `sidebar-agente-de-soporte-variant-renders-conversation-list` in
`frontend-app-shell`), so the transitional condition is met and the deviation it documented is
closed. Keeping the button would mean two entry points with different semantics for one product
action, on a composer Figma models as `Text field` + `Button` only.)

(Migration: the detach semantics this requirement mandated — `conversation_id: null` on the next
`/query` — move to the `?new=1` route intent, now specified by
`conversation-route-intent-resolves-panel-state` in this same delta. The button itself is
replaced by `chat-composer-drops-new-chat-button` (ADDED, this delta), which asserts its absence
from `ChatComposer`. At archive time, the capability preamble note that currently records this
requirement's rename history (`openspec/specs/chat-query/spec.md`, third-change section) MUST
also record its removal — otherwise the preamble names a requirement that no longer resolves.)

## Archive notes — things the merge MUST preserve

These are not requirements. They are instructions for whoever archives this change, recorded here
because each one is a silent loss that no gate would catch.

1. **The capability preamble's rename-history note.** Near the top of
   `openspec/specs/chat-query/spec.md` a blockquote records which requirements batch #2a added,
   including `new-chat-button-retained-as-documented-transitional-deviation` (already annotated with
   its later rename). This change REMOVES that requirement. Update the note to say it was removed by
   `figma-conversation-chrome`, rather than deleting the line: the note records history, and history
   is that the requirement existed. Deleting it falsifies the record; leaving it unannotated turns it
   into a pointer to nothing.

2. **Two non-normative historical asides inside
   `chat-route-single-column-without-two-pane-layout`.** The MODIFIED block in this delta was written
   from the requirement text and scenarios only, so a component-to-test mapping aside and a
   layout-coverage aside are NOT reproduced here. They are documentation, not contract. **Do not let
   the merge drop them** — carry them across from the live requirement. Flagged explicitly so their
   absence is read as deliberate scoping of this delta, never as accidental loss.

3. **Language split, declared.** This delta is written in English, matching the precedent slice (b)
   set when its own English delta was merged. The main spec therefore now mixes English and
   Spanish-bodied requirements. That is a real inconsistency and it is NOT resolved here: resolving
   it means choosing one language for the whole capability and retranslating, which is a decision for
   the repo owner, not a side effect of a chrome slice.
