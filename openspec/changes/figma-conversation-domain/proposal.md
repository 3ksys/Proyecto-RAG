# Proposal: server-loaded conversation history (slice b)

> Lane: **Medio** (several frontend modules; no migration, no auth, no RLS).
> Input: `exploration.md` §6, §7 (slice split), §10. Backend surface already shipped on
> `feat/conversation-domain-backend`.
> PRD traceability: `prd-knowledge-platform-v1.0.0.md` does NOT cover conversation
> persistence (line 89: "Stateless services"). The real anchor is **BB14 — "Estado/historial
> por usuario interno"** (`docs/planning/use-cases/03-onboarding-rrhh.md:223`, with `:43` and
> `06-desarrollo-it.md:420-428`). This proposal declares the PRD gap rather than inventing a
> section reference.

## Intent

A user's transcript lives in React state (`ChatPanel.tsx:131`). Any reload, tab close, or
navigation away destroys it, and frontend consumption of the shipped conversation endpoints is
ZERO (`grep -i conversation` over `apps/frontend/**/*.{ts,tsx}` hits only two comments:
`ChatComposer.tsx:36`, `ChatPanel.tsx:68`). The backend can already answer "what did I ask
before"; the product still cannot. This slice makes the transcript survive a refresh.

## Scope

### In scope

- `ChatPanel` reads its turns from `GET /projects/{id}/conversations/{cid}`; server ids
  (string) replace `Date.now()` ids across `ChatMessage`, `openSourcesForMessageId`, `feedback`
  (`ChatPanel.tsx:99,131,137,140,147`).
- `/query` sends and stores `conversation_id`; the response's `conversation_id` / `message_id`
  become the panel's identity.
- `queryPhase` gains a `loading` member (`lib/chat/queryPhase.ts:15-29`), re-verifying the
  single-`role="status"` invariant, so `EmptyQueryState` no longer flashes on reload.
- `types/api.ts`: conversation types + the new `/query` fields (hand-mirrored, per AD-B6-5).
- One `QueryClient`: retire the nested provider (`chat/page.tsx:32-43`), move
  `mutations: {retry: false}` into the root defaults (`app/providers.tsx:29-34`).
- `＋ Nuevo chat` transition (see Decision 4) and its `chat-query` delta.
- E2E mock backend stubs for the two conversation GET routes
  (`tests/e2e/fixtures/mock-backend.ts:42,67`).
- Debt this slice genuinely owns: the broad `SourceCitation` `MODIFIED` in `chat-query`
  (`:79,269,274,277,286,295-299,374,405,518` — the component no longer exists and the slice
  rewrites the requirements it sits in) and **VER-007** (false "buscar fuentes" sentences at
  `app/(app)/chat/page.tsx:8-13`, a file this slice edits).

### Out of scope

- All of slice (a): sidebar `tipo=Agente de Soporte`, `AppTopBar.leftSlot`, navbar
  `tipo=solo nombre` / `tipo=editar nombre`, inline rename, the conversation list UI, and the
  `chat/[conversationId]` route. Blocked on the Figma gaps of §9.
- `PATCH` rename, conversation deletion, icon-rail double-highlight (§0.3).
- `RELI-001` (would revert #2a Decision 3 — tempting precisely because `ChatPanel` is being
  rewritten; explicitly refused), `RELI-002`, FIXVAL-001/002, VER-005, VER-009, VER-010, the
  `frontend-design-system:356` "tres call sites" scenario, `authStore.ts:163` /
  `chat/page.tsx:51,60-63` garbage-`project_id` defect (pre-existing, not worsened).

## Capabilities

### New capabilities

- None.

### Modified capabilities

- `chat-query`: transcript sourced from the server instead of local state; new `loading` phase;
  `new-chat-button-retained-as-documented-transitional-deviation` (`:652`) rewritten per
  Decision 4; `SourceCitation` requirements corrected to the shipped `CitationChip` +
  `SourceGroupList`; VER-007 sentences removed.

## Decisions

**D1 — the `chat/[conversationId]` route is NOT required. Slice (b) can go first.**
Evidence: `/query` with `conversation_id: null` creates the conversation server-side and returns
its id, so no create endpoint and no route param are needed to obtain one;
`GET /projects/{id}/conversations` orders by most recent activity
(`infrastructure/persistence/postgres/conversation_repository.py:208`,
`ORDER BY c.updated_at DESC`), so bare `/chat` can resume the latest conversation with
`limit=1` and then fetch its turns; `ChatPanel` takes only `projectId`
(`ChatPanel.tsx:126-130`, mounted at `chat/page.tsx:104`) and nothing in the tree reads a route
param. What (b) therefore delivers is **reload survival**, not deep-linking. `ChatPanel` will
accept an OPTIONAL `conversationId` prop so slice (a) can feed it from the route param
additively, with no rework.

**D2 — resume-latest on bare `/chat`.** Open §10.3 ("what does `/chat` do without an id")
is answered for this slice only: resume the most recently active conversation; empty list →
`empty` phase. Slice (a) may later redirect to a canonical URL.

**D3 — the `turn_index` 409 (W7) is handled generically, not discriminated.** The composer
blocks submit while a request is in flight (`ChatComposer.tsx:54,67`), so the race needs two
tabs or two devices. Treatment: the existing `role="alert"` toast plus a refetch of the turns so
the other writer's turn appears. Discriminating an `about:blank`/"Conflict." problem detail
would require a backend change that belongs to the backend capability, not here.

**D4 — the ＋ Nuevo chat deviation is closed, the affordance is not deleted.** Its Figma-faithful
replacement ("+ Nueva consulta") lives in the sidebar of slice (a), which `spec.md:654-657`
names explicitly; deleting the button now would leave NO way to start a second conversation
until (a) ships. So (b) retires the deviation's *semantics* (`handleNewChat` stops clearing
local state and instead detaches `conversation_id`, so the next `/query` creates a new
conversation) and its `TODO(#2b)` marker, and the delta re-anchors the remaining placement
deviation to slice (a). This is the one place where (b) is visibly incomplete without (a); it is
named, not absorbed.

**D5 — unifying the `QueryClient` is safe.** `tests/unit/ChatPage.test.tsx:45-52` stubs
`QueryClient` and `QueryClientProvider` outright, and no spec requirement names the nested
provider (`grep QueryClient openspec/specs` → only `chat-query:499` and two
`sources-management` lines about test wrappers). No test depends on the cache isolation.

## Affected areas

| Area | Impact | Description |
|---|---|---|
| `components/organisms/ChatPanel.tsx` | Modified | server-loaded turns, string ids, loading phase |
| `components/organisms/ChatComposer.tsx` | Modified | new-chat semantics + TODO per D4 |
| `lib/chat/queryPhase.ts` | Modified | `loading` member |
| `lib/api/useConversation*.ts` | New | turns + latest-conversation hooks (`useSources.ts:24-36` as the template) |
| `lib/api/useQueryKnowledge.ts`, `types/api.ts` | Modified | `conversation_id` / `message_id` |
| `app/(app)/chat/page.tsx`, `app/providers.tsx` | Modified | single `QueryClient`, VER-007 |
| `tests/e2e/fixtures/mock-backend.ts` | Modified | conversation route stubs |

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| `EmptyQueryState` flash on reload | High without `loading` | `loading` phase + test asserting no empty state during fetch |
| Two `role="status"` at once | Med | phases are mutually exclusive; re-assert the invariant in the phase unit test |
| `confidence` regression | Med | persisted turns still carry BOTH `confidence` and `retrieval_agreement` (`api/schemas/query.py:84-103`, pinned by `ChatPanel.test.tsx`) |
| Feedback silently lost on reload | High | ACCEPTED as a declared deviation (D6): kept in memory for this slice, durable persistence deferred to its own backend change |
| Partial `chat-query` delta leaves the corpus contradictory | Med | 9 named `SourceCitation` sites listed above are the checklist |
| 80% global coverage gate (`vitest.config.ts:15,18-22`) | Low | new hooks come with tests |

## Rollback plan

Frontend-only and additive on the server side: revert the branch. The backend endpoints stay
unused (as today), and no migration, data, or contract is undone. Intermediate fallback: restore
the `useState` history in `ChatPanel` while keeping `types/api.ts` — the panel does not depend
on the conversation hooks structurally.

## Dependencies

- Backend conversation endpoints (shipped on `feat/conversation-domain-backend`; that change
  directory MUST NOT be touched — a verify agent is running against it).
- Nothing from slice (a) — see D1, with the single named caveat in D4.

## Success criteria

- [ ] Asking a question, reloading the page, and seeing the same transcript.
- [ ] No `EmptyQueryState` frame during history fetch.
- [ ] Exactly one `role="status"` in every phase.
- [ ] One `QueryClient` in the app; `mutations.retry === false` still holds.
- [ ] Zero `SourceCitation` references left in `chat-query` naming deleted code.
- [ ] `npm run test`, `typecheck`, `lint`, `test:e2e` green; E2E `/chat` failures ≤ the recorded
      control (`chat-query:668`).

## Resolved decisions (question round closed)

All four items below were decided by the user on 2026-08-21. `sdd-spec` is unblocked.

1. **Feedback persistence (§10.5) — DECIDED: option (i), in memory, as declared deviation D6.**
   Feedback stays in component state (`Record<string, …>` once ids become strings); `localStorage`
   remains rejected per #2a. Durable persistence is NOT part of this slice: it is to be opened as
   its own backend change, because it needs a column and an endpoint, and a migration would push
   this slice out of the Medio lane.
   - **Known, accepted consequence:** with server-loaded history a vote disappears on reload while
     the answer beside it survives. This is a real inconsistency that did not exist before, and it
     is accepted deliberately rather than discovered later. It MUST be recorded as a declared
     deviation in the spec delta, not left implicit.
   - Rejected: (ii) persist server-side now — breaks the lane and the slicing seam; (iii) drop the
     controls from persisted turns — removes UI that #2a shipped deliberately.
2. **`/chat` resumes the latest conversation — D2 CONFIRMED.** Backed by
   `_LIST_CONVERSATIONS_SQL` (`infrastructure/persistence/postgres/conversation_repository.py:202-210`),
   which orders `ORDER BY c.updated_at DESC LIMIT :limit`, so `limit=1` yields the latest.
3. **Title placeholder deferred to slice (a) — CONFIRMED, recorded not forgotten.** Slice (b)
   renders no title; `CONVERSATION_TITLE_FALLBACK` stays a backend module constant for (a) to use.
4. **D4 HOLDS.** `＋ Nuevo chat` keeps its placement and loses only its semantics: it detaches
   `conversation_id` instead of clearing local state, and the `TODO(#2b)` is retired. The button
   itself cannot be deleted in (b), because `chat-query:654-657` ties its replacement to the
   sidebar action that lives in slice (a); deleting it now would leave no way to start a second
   conversation. The placement deviation is re-anchored to (a).

### Decision the orchestrator made without asking (ratifiable)

The three items above numbered 2, 3 and 4 carried evidence-backed defaults, so they were confirmed
rather than re-litigated one by one. Only item 1 was escalated, because it was the only one that
could change the lane of the slice.
