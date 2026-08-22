# Proposal: conversation chrome (slice a)

> Lane: **Medio** (several frontend modules; no migration, no auth, no RLS).
> Inputs: `exploration.md` §5.4, §5.5, §6, §7 (slice split at `:247-250`), §9 as CORRECTED.
> Sibling: `proposal.md` (slice b) — its "Resolved decisions" are binding history and are NOT
> re-litigated here.
> Backend surface already shipped and archived (`conversation-domain-backend`); slice (b) code is
> merged, its spec delta is NOT yet archived (see D0).
> PRD traceability: same anchor as slice (b) — the PRD v1.0.0 does not cover conversation
> persistence (`prd-knowledge-platform-v1.0.0.md:89`, "Stateless services"). The real anchor is
> **BB14 — "Estado/historial por usuario interno"** (`docs/planning/use-cases/03-onboarding-rrhh.md:223`,
> with `:43` and `06-desarrollo-it.md:420-428`). Design source: Figma
> `7325bmdNoMfqj4s4vtkvyV`, pages `0:1` / `156:3950`.

## Intent

Slice (b) made a transcript survive a reload, but the user still cannot see that they *have*
conversations, cannot switch between them, cannot name one, and cannot deep-link to one. The list
endpoint has existed since `conversation-domain-backend` and has zero frontend consumers other
than the `limit=1` resume-latest call (`lib/api/useLatestConversation.ts:31`). This slice ships the
chrome that turns "one conversation that survives" into "your conversations": the Figma sidebar
variant `tipo=Agente de Soporte` (rail + panel + list), the navbar conversation title with inline
rename, and the `chat/[conversationId]` route that makes a conversation addressable.

It also closes the one place slice (b) is visibly incomplete: `＋ Nuevo chat` still sits in the
composer because its Figma-faithful replacement (`+ Nueva consulta`) lives in this sidebar
(slice (b) D4 re-anchored that placement deviation here).

## Scope

### In scope

- **Sidebar variant `tipo=Agente de Soporte`** (`1873:18636` / `1080:21062`, layout width `309`,
  already the shipped `w-[309px]` in `AppSidebar.tsx:34`): icon rail + vertical separator + panel;
  section label `AGENTE DE SOPORTE` (uppercase + tracking + muted, same treatment as the existing
  `TUS MÓDULOS` header at `AppSidebar.tsx:43-45`); `+ Nueva consulta` in the accent colour with a
  plus icon; conversation rows truncated to ONE line with an ellipsis (this settles row height).
  Variant selection by pathname inside `AppSidebarClient`, which already reads `usePathname()`.
- **`AppNav` label-hiding for the rail**, as an OPTIONAL prop defaulting to today's exact
  behaviour — the precedent the file documents for itself (`AppNav.tsx:7-9`: `icon` and
  `orientation` were added that way). A new molecule is rejected: it would duplicate the
  `aria-current` exclusivity logic (`AppNav.tsx:77-80,96`), which is the delicate part. Icon-only
  items MUST keep an accessible name derived from `NavItem.label`.
- **`AppTopBar.leftSlot`** (`leftSlot?: React.ReactNode`) implemented with `mr-auto` on the slot,
  keeping `justify-end` (`AppTopBar.tsx:41`). Returning to `justify-between` would regress the
  Lote 9 correction against Figma `1868:2726` documented at `AppTopBar.tsx:13-17`.
- **Navbar variants `tipo=solo nombre`** (`1873:17397`, `1572×54`: title + chevron left, user block
  right) and **`tipo=editar nombre`** (`1875:20292`: bordered input with a cursor, **no
  confirm/cancel buttons** ⇒ commit on Enter or blur). Rendered by a new client organism composed
  into `AppTopBarClient` (`layout.tsx:51`), so `AppTopBar` stays pure.
- **Inline rename** against `PATCH /projects/{pid}/conversations/{cid}`
  (`api/routers/conversations.py:277-330`), title bounded 1..80 trimmed
  (`api/schemas/conversations.py:153`, `application/services/conversation_title.py:41`).
- **Route `app/(app)/chat/[conversationId]/page.tsx`**, feeding `ChatPanel`'s already-optional
  `conversationId` prop (`ChatPanel.tsx:185,188`). Additive: the panel already distinguishes
  `undefined` (resume latest, `:208`), `null` (deliberately detached, `:212-213,241,312`) and an id.
- **Hooks still missing**: a LIST hook (`useConversations`, modelled on `useSources.ts:24-36`) and
  a RENAME mutation (modelled on `useDeleteSource.ts:69-89`, which invalidates on success). There
  is **no create hook and no create endpoint** — a conversation is born from the first `/query`
  with `conversation_id: null` (`archive/conversation-domain-backend/proposal.md:436`). The
  exploration's "hooks de lista/crear/renombrar" (`:249`) is corrected here to list + rename.
- **The missing `["conversations", …]` invalidation.** Verified: `invalidateQueries` appears
  NOWHERE in `ChatPanel.tsx`, `useQueryKnowledge.ts` or `useConversationTurns.ts`. Without it a
  brand-new conversation never appears in the sidebar and the activity ordering goes stale after
  every turn — the exact symptom the exploration attributed to the two caches (§0.2), which
  survived the cache unification because nobody ever invalidated. Prefix `["conversations",
  projectId]` covers the list and `["conversations", projectId, "latest"]`
  (`useLatestConversation.ts:28`) in one call under TanStack's default non-exact matching.
- **Deleting `＋ Nuevo chat` from `ChatComposer`** and removing the requirement that keeps it
  (see D2 — a requirement still names it normatively).
- **Empty-list state and selected-row state**, derived from existing tokens (see the design gaps).
- E2E: PATCH stub in `tests/e2e/fixtures/mock-backend.ts` (slice (b) added the two GETs), plus the
  `e2e-regression-gate-against-pre-change-control` control run required by `chat-query:668-689`.
- Debt this slice genuinely owns: **VER-009** (`components/ui/text-field.tsx:8-12` claims adoption
  is deferred and lists `ChatPanel` as hand-rolled — already false per RELI-006, and this slice
  adds a second adopter, making it more wrong) and **FIXVAL-001/002**
  (`tests/unit/components/text-field.test.tsx:175,176`), which `exploration.md:256-257` assigned to
  this batch and which no later slice exists to take.

### Out of scope

- Everything slice (b) shipped. Its decisions D1-D6 stand unchanged.
- **Conversation deletion.** No endpoint and no `DELETE` grant exist (finding W2), and whether
  conversations are deletable at all is still an open product question
  (`exploration.md:427-428`). It is also the only plausible dropdown item — see gap 1.
- **The `/sources` page migration.**
- **The duplicate-highlight defect** (`modules.ts:48,56` both `/chat`; `AppNav.tsx:105-111` styles
  every match as active) — see D5. Declared, not fixed.
- **`authStore.ts:163` / `chat/page.tsx:53-55`** garbage-`project_id` defect — see D6, with the
  risk restated more accurately than the exploration did.
- **The 4 pre-existing E2E combobox failures** — see D7. The control gate runs; the fix does not.
- Turn pagination in the UI: the detail endpoint takes `limit`/`before`
  (`conversations.py:239-246`) and defaults to the most recent 50 turns
  (`schemas/conversations.py:57`). This slice renders that window with **no "load older"
  affordance** — a declared limitation, not an oversight.
- Feedback persistence (slice (b) D6 stands), `RELI-001`, `RELI-002`, VER-005, VER-010, and the
  stale `textfield-primitive-lands-adoption-deferred` scenario (`frontend-design-system:356-365`).
  These are spec-text corrections in capabilities this slice does not touch; they need a small
  spec-hygiene change of their own, and are named here so #2b-2 does not close pretending they
  were handled.

## Capabilities

### New capabilities

- None. Chrome requirements land in `frontend-app-shell`, data/hook requirements in `chat-query` —
  the same split slice (b) used. A `conversation-chrome` capability would fragment the shell.

### Modified capabilities

- **`frontend-app-shell`**: `sidebar-consultas-shell` (`:87-119`) MODIFIED — its "MUST renderizar
  EXCLUSIVAMENTE la lista de módulos" plus the scenario "muestra únicamente los dos links de
  módulo" is true of the `tipo=inicio` variant and becomes false the moment a conversation list
  exists. The exclusivity must be re-scoped to the `inicio` variant while the invariant it
  actually protects (no backoffice destinations in the sidebar; those live in
  `user-menu-navigation-surface`) is preserved verbatim. Plus `navbar-topbar-presentation`
  (`:121-149`) MODIFIED — "el bloque de identidad y el avatar MUST agruparse juntos en el extremo
  derecho (no distribuidos en extremos opuestos)" must keep holding while a left slot exists;
  the delta states the mechanism (`justify-end` + `mr-auto`) and forbids `justify-between` by name
  so the Lote 9 correction cannot be silently regressed. Plus ADDED: the
  `tipo=Agente de Soporte` variant, the navbar title/edit variants, and inline rename.
- **`chat-query`**: REMOVED the `＋ Nuevo chat` deviation requirement (D2); MODIFIED
  `chat-route-single-column-without-two-pane-layout` (`:537-553`), which today names only
  `app/(app)/chat/page.tsx` — a second route under `chat/` would leave the requirement literally
  true and materially incomplete; ADDED the route, the list/rename hooks, the invalidation
  contract, and the new-conversation intent (D3).
- **`frontend-design-system`**: no delta expected. Checked, not assumed: the rail reuses
  `AppNav`'s existing active pair `bg-accent/20 text-foreground` over `bg-card`, which is exactly
  the composite the live contrast guard already pins (`:116-120`); adopting `TextField` for the
  rename input keeps `native-control-themed-background` (`:367`) out of the picture; and
  `LEGACY_INPUT_FILES` (`text-field.test.tsx:137-140`) lists files that must NOT adopt
  `TextField`, so a brand-new adopter does not touch `textfield-primitive-lands-adoption-deferred`.

## Decisions

**D0 — slice (b) MUST be archived before slice (a)'s spec delta is written.** Sequencing, not
preference. The requirement slice (a) removes is named
`new-chat-button-retained-as-documented-transitional-deviation` in the live spec
(`chat-query:652`) and `new-chat-button-detaches-conversation-transitional-deviation` in slice
(b)'s unarchived RENAMED block. A delta must target the name that is live when it merges. Related
and deliberately not fixed here: `chat-query:663` still requires a `TODO(#2b)` comment that slice
(b)'s code already removed, so the main spec is transiently false against the tree until that
archive runs. Also structural: this proposal is a second `proposal-*.md` inside slice (b)'s change
directory, and a slice (a) `specs/chat-query/spec.md` would **overwrite** slice (b)'s binding
delta. Recommendation: give slice (a) its own change directory (`figma-conversation-chrome`),
matching how the backend slice got `conversation-domain-backend`. One `git mv`; needs the
orchestrator's call before `sdd-spec`.

**D1 — the chevron is not rendered at all** (gap 1, recommended). Precedent, live and normative in
the same capability: `user-menu-navigation-surface` (`frontend-app-shell:167-171`) forbids a menu
item pointing at a route that does not exist yet, records that Figma shows it, and defers it.
Applied here the reasoning is stronger, because every plausible menu item is already accounted
for: rename has its own inline affordance (`tipo=editar nombre`), and deletion has no endpoint and
no grant. An inert chevron would be an affordance that opens an empty menu. Blocking the slice on
one undesigned affordance is the worst option — it stalls the sidebar, the route and the rename.
The Figma node ids and the reason go in the delta so review does not read the omission as an
unfaithful migration.

**D2 — `＋ Nuevo chat` is deleted, and the requirement that mandates it is removed.**
`chat-query:652-657` says it "MUST conservarse" and `:659-664` pins the `TODO(#2b)` marker; the
whole justification was "until the sidebar action exists". This slice ships that action, verified
present in the Figma sidebar (`exploration.md:364-365`), so keeping the button would mean two
entry points with different semantics for one product action, on a composer Figma models as
`Text field` + `Button` only. The semantics slice (b) built (detach `conversation_id`;
`ChatPanel.tsx:312`) are preserved — they move behind `+ Nueva consulta`.

**D3 — `+ Nueva consulta` uses an explicit URL intent; bare `/chat` keeps resume-latest.** Bare
`/chat` resuming the latest conversation (slice (b) D2, ratified by the user) means the sidebar
action cannot simply navigate to `/chat` — it would reopen the newest conversation instead of a
blank one. The panel already has the tri-state this needs (`ChatPanel.tsx:208-213`), so the page
only has to say which state it wants: `/chat` → `undefined` (resume latest), `/chat?new=1` →
`null` (detached, blank composer), `/chat/{id}` → that id. A search param rather than a `/chat/new`
segment keeps the dynamic segment strictly UUID-shaped (a sentinel would reach
`_canonical_conversation_id` and 404), and unlike client-only state it survives a reload.
Rejected: making bare `/chat` mean "new" — that reverts a requirement the user just ratified
(`bare-chat-resumes-latest-conversation`). It was escalated rather than flipped silently, and
resolved as decision 1 below: resume-latest stays.

**D4 — the URL is NOT canonicalized after the first question.** A `?new=1` panel adopts the
returned `conversation_id` in memory, as slice (b) already does (`ChatPanel.tsx:269`), and the
sidebar learns about it through the invalidation. A `router.replace("/chat/{id}")` would remount
the dynamic route and refetch the detail immediately after answering, for a URL the user can reach
in one click from the sidebar. Declared consequence: reloading a `?new=1` tab after asking shows a
blank composer, and the conversation is the resume-latest target of bare `/chat`.

**D5 — the double-highlighted rail ships as a declared fidelity deviation.** On `/chat` both
module icons will read as active, where Figma shows one. Cause: `modules.ts:48,56` point at one
href and `AppNav.tsx:105-111` styles every match. This is not a defect the slice introduces — it
is required today: `aria-current-exclusivity` (`frontend-design-system:396-404`) states that the
visual active style "sigue resaltando todos los ítems que matchean mientras la ambigüedad exista",
a deliberate 4R (F2) outcome documented at `AppNav.tsx:18-26`. The only real fix is per-module
routing ("decisión zanjada 7", deferred from batch #1), which is a routing change, not a chrome
change. The palliatives are worse: highlighting the first is the exact false claim that
requirement forbids for ARIA, and highlighting none requires reversing a review-derived decision
as a side effect of a chrome slice. Q5 offers that reversal explicitly.

**D6 — the `project_ids` defect stays out, and the exploration's framing of it is corrected.**
`authStore.ts:163` parses `project_ids` with no `Array.isArray`, and `chat/page.tsx:53-55` does
`projectIds.length > 0` → `projectIds[0]`. The briefing for this slice expected a *silent*
one-character project id keying the conversation list. Verified otherwise:
`canDoAnywhere` does `claims.project_ids.some(...)` with no guard (`lib/auth/useCan.ts:97-100`),
and `AppSidebarClient` (mounted in `layout.tsx:37`, above every page) reaches it through
`visibleModules`. On a string, `.some` is `undefined` and the whole authenticated shell throws
before any page renders. So the failure mode is a shell-wide crash on a malformed token, not a
quietly wrong conversation list, and this slice neither reaches it first nor worsens it. It
belongs to `frontend-auth` with a fail-closed decision of its own (what does an unparseable
`project_ids` show — no modules?). Coupled to backend finding W8 (composite-FK 500 after paying
for generation), which is a backend change either way.
Separately: `exploration.md:12-15` claims the code says `> 0` where the report said `> 1`. Both
exist, at different lines and with different meanings — `:53` (`> 0`, auto-select) and `:69`
(`> 1`, selector render). The correction conflated them.

**D7 — the E2E control gate runs; the 4 combobox failures are not fixed.** `chat-query:668-689`
requires a recorded control before touching this route and no new failures after, and this slice
touches it. Fixing the failures is not a test edit: the step is normative in two capabilities —
`chat-query:512-533` ("la página `/chat` carga el `ProjectSelector`" plus the scenario step
"selecciona 'proj-test' en el `ProjectSelector`") and `frontend-e2e:170-192` (`:187`, same step) —
while `tests/e2e/helpers/auth.ts:67` issues a single `project_ids` entry and `chat/page.tsx:69`
renders the selector only above one project. Two capability deltas, one of them
(`frontend-e2e`) otherwise untouched by this slice, to make a red baseline green in a suite CI does
not run. Also sharper than the briefing: the root cause spans BOTH files — 3 tests in
`analyst-flow.spec.ts` (`:51,113,149,180`) and 1 in `viewer-flow.spec.ts` (`:38,60`), which is the
4-failure set the archive recorded (`chat-query:701-709`). Fixing one file and not the other would
leave the same cause red under a different name. If the user wants the baseline green, the honest
fix is to assert the single-project auto-select path the product actually ships (`chat/page.tsx:53-55`,
already commented as such at `analyst-flow.spec.ts:223`) — never to add a second project to the
login helper, which would change what the test covers.

**D8 — inline rename edges, beyond what Figma draws.** Figma shows no confirm/cancel, so Enter and
blur commit. Three additions the design cannot show and the endpoint forces: Escape cancels
(without it there is no way out of the editor without committing); an empty or whitespace-only
title cancels instead of being sent (`RenameConversationRequest` answers 422 on it,
`schemas/conversations.py:153-158`, and a 422 the user cannot interpret is worse than a no-op);
and the input caps at 80 characters, hand-mirroring `CONVERSATION_TITLE_MAX_LEN`
(`conversation_title.py:41`) per AD-B6-5, because a pasted long title would otherwise 422.
Declared consequence, pinned on purpose by a backend scenario: a rename fires the `updated_at`
trigger, so the renamed row **jumps to the top** of the activity-ordered list
(`conversations.py:310-315`). The UI MUST NOT "fix" that reorder.

**D9 — the server title renders verbatim, including the English fallback.** `derive_title` yields
the first question truncated to 80, and `CONVERSATION_TITLE_FALLBACK = "Untitled conversation"`
(`conversation_title.py:57`) only when that question was blank or whitespace — reachable, because
`/query` declares `question: str` with no `min_length`. Rendering it verbatim keeps one source of
truth; the alternative (mirror the constant in the frontend and swap in Spanish copy) couples the
UI to a backend string by equality, so the swap fails silently the day the constant changes. Known
cost: one English string in a Spanish UI, in a rare case the user can rename in one click. Q4.

## The three design gaps

| # | Gap | Recommendation | Deviation carried by |
|---|---|---|---|
| 1 | Dropdown contents of the navbar chevron are not designed (verified structurally: the 4 `tus consultas` states and `renombrar` each embed a different navbar instance, none with an expanded menu; no "dropdown open" variant among the 7) | **Omit the chevron** (D1) | new navbar-title requirement in `frontend-app-shell` |
| 2 | Empty conversation list: no frame shows it | **Derive it.** Not optional: every new user hits it on first login, so deferring means shipping a blank panel. Reuse the muted section-label treatment and `EmptyQueryState`'s copy register from #2a | new `tipo=Agente de Soporte` requirement |
| 3 | Selected/active row: no frame shows a highlighted row | **Derive it, from a pair that is already guarded.** Reuse `AppNav`'s `bg-accent/20 text-foreground` over `bg-card` — the exact composite the live contrast test pins (`frontend-design-system:116-120`), so no new token and no new contrast case. Deferring is not viable: this slice makes several conversations reachable, so a list with no selection feedback cannot say which one you are reading | same requirement |

Both derived states are declared deviations naming the Figma gap, so a later design pass replaces
them instead of rediscovering them.

## Affected areas

| Area | Impact | Description |
|---|---|---|
| `components/organisms/AppSidebar.tsx` | Modified | second variant: rail + separator + panel |
| `components/organisms/AppSidebarClient.tsx` | Modified | variant by pathname, `activeProjectId`, list query |
| `components/molecules/AppNav.tsx` | Modified | optional label-hiding, accessible name preserved |
| `components/organisms/AppTopBar.tsx` | Modified | `leftSlot?` with `mr-auto`, `justify-end` kept |
| `components/organisms/AppTopBarClient.tsx` | Modified | composes the conversation-title organism |
| `components/organisms/ConversationTitle*.tsx` | New | `solo nombre` / `editar nombre`, inline rename |
| `components/molecules/ConversationListItem.tsx` | New | one-line truncation, selected state |
| `app/(app)/chat/[conversationId]/page.tsx` | New | route param → `ChatPanel.conversationId` |
| `app/(app)/chat/page.tsx` | Modified | `?new=1` intent (D3) |
| `components/organisms/ChatComposer.tsx` | Modified | `＋ Nuevo chat` deleted (D2) |
| `lib/api/useConversations.ts`, `useRenameConversation.ts` | New | list + rename, `useSources`/`useDeleteSource` templates |
| `lib/api/useQueryKnowledge.ts` | Modified | `["conversations", projectId]` invalidation |
| `components/ui/text-field.tsx`, `tests/unit/components/text-field.test.tsx` | Modified | VER-009, FIXVAL-001/002 |
| `tests/e2e/fixtures/mock-backend.ts` | Modified | PATCH stub |

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Empty-list flash before `activeProjectId` resolves — the same defect class slice (b) just fixed with the `loading` phase | **High** if unguarded: the sidebar renders above the page, so the first paint precedes `chat/page.tsx:52-56`'s auto-select | the empty state MUST be gated on "resolved and empty", never on "currently empty"; "no project selected" is a third state, distinct from "zero conversations" |
| The sidebar never learns about a new conversation | High without the invalidation (verified absent today) | invalidation is in scope and gets a test asserting the prefix reaches list + `latest` |
| Rename reorders the list under the user's cursor | Certain (trigger-driven) | declared in D8 and pinned by the backend scenario; UI does not compensate |
| Double-highlighted rail read as a migration defect in review | Med | D5 declares it with the requirement that currently mandates it |
| Slice (a)'s `chat-query` delta overwrites slice (b)'s unarchived delta file | Med | D0: separate change directory before `sdd-spec` |
| Removing the `＋ Nuevo chat` requirement leaves a dangling reference | Low | `chat-query:27` also lists the requirement name in its preamble; the delta must reach it |
| Long titles break the 54px navbar | Med | truncation with a max width in the left slot, same one-line rule as the rows |
| 80% global coverage gate (`vitest.config.ts:15,18-22`) over `components/**`, `lib/**` | Med — this slice adds several organisms | new organisms and hooks ship with tests; the transversal guards (`token-ledger`, `text-field`, contrast, `no-light-mode`) stay in every targeted set |
| Only the newest 50 turns are reachable | Low today | declared limitation; `before` cursor exists server-side for whoever adds "load older" |

## Rollback plan

Frontend-only and additive server-side: revert the branch. The backend endpoints go back to being
unused for list/rename, no migration or contract is undone. Intermediate fallback: delete the
dynamic route and the sidebar variant while keeping the hooks and `AppTopBar.leftSlot` — the
panel's `conversationId` is optional (`ChatPanel.tsx:185`), so removing the route degrades to
slice (b) behaviour exactly.

## Dependencies

- Backend list/detail/rename endpoints — shipped and archived
  (`api/routers/conversations.py:191-330`). No backend work in this slice.
- Slice (b) archived first (D0).
- No dependency on conversation deletion, per-module routing, or the `/sources` migration.

## Success criteria

- [x] Entering `/chat` shows your conversations in the sidebar, most recent first, one line each.
- [x] Clicking a row opens `/chat/{id}` and renders that transcript; the row is visibly selected.
- [x] `+ Nueva consulta` gives a blank composer, and the conversation appears in the list right
      after the first answer — without a reload.
- [x] Renaming from the navbar commits on Enter and on blur, cancels on Escape, and never sends an
      empty title.
- [x] A project with no conversations shows the empty state — and never shows it while loading.
- [x] `＋ Nuevo chat` is gone from the composer and no requirement still names it.
- [x] `npm run test`, `typecheck`, `lint` green; `test:e2e` failures for `/chat` ≤ the recorded
      control, with no new failure (`chat-query:668-689`).

## Resolved decisions

Decided 2026-08-21 by the orchestrator on delegated authority (the user approved slice (a) and
handed over the round). Every call below is the conservative one: where an option would revert a
ratified requirement or a 4R outcome, it was NOT taken in the user's absence. One item is flagged
as still theirs.

1. **Module entry: resume-latest STAYS.** `+ Nueva consulta` gets its own URL intent (`?new=1`).
   Bare `/chat` continues to resume the latest conversation, per slice (b) D2, which the user
   ratified. Rationale: the alternative reverts a live requirement, and reverting a ratified
   decision is not something to do while the deciding party is away.

2. **Rename edges: all four accepted.** Escape cancels; an empty title cancels rather than
   erroring; the input caps at 80 characters (the same bound as the derived title, so the server
   can never hand back a value its own endpoint rejects); and the renamed conversation JUMPS TO THE
   TOP of the list.

   The jump is not a choice. Verified in the tree: the rename statement is
   `UPDATE conversations SET title = :title` (`conversation_repository.py:255`) and the parent table
   carries an `updated_at` trigger (migration `20260820_0001`, trigger section), while the list
   orders by `updated_at DESC`. So renaming counts as activity at the database level. Avoiding the
   jump would require a backend change, which is out of scope here. Documented as a declared
   consequence, and a candidate to revisit if it reads as surprising in use.

3. **Chevron: omitted.** Its menu is not designed, and its only plausible item has no endpoint and
   no DELETE grant. Shipping it inert would open an empty menu; blocking on it would stall the
   sidebar, the route and the rename for one affordance.

   **STILL THE USER'S CALL — deletion.** Whether deletion is wanted soon, and whether soft (like
   `sources.deleted_at`) or hard, is a product decision with a data-retention consequence, and it is
   coupled to backend finding W2 (no DELETE grant, no endpoint, so source-derived content currently
   survives a source purge). NOT decided here. That answer determines whether the chevron returns as
   a single menu item or as a real menu.

4. **`"Untitled conversation"` is rendered verbatim** for now, English string and all, in a Spanish
   UI. This is deliberately the ugly option, on the principle that a VISIBLE defect beats an
   INVISIBLE one: mirroring the constant in the frontend would look correct and then silently stop
   working the day the backend constant changes, with nothing to catch it — the frontend cannot
   import the Python constant, so no test can pin the two together.

   The real fix is a backend change and is recorded, not silently absorbed: the endpoint should
   return a semantic marker (or a null title) instead of English prose, letting each client render
   its own copy. Flagged for the user; out of scope for a chrome slice.

5. **The double rail highlight is DECLARED, not fixed.** On `/chat` both module icons keep the
   active style because both modules share one href, and `aria-current-exclusivity`
   (`frontend-design-system:396-404`) states verbatim that "el estilo visual de 'activo' se mantiene
   independiente del atributo ARIA y sigue resaltando todos los ítems que matchean mientras la
   ambigüedad exista". That is a live normative requirement produced by a 4R review, so changing it
   here would be reverting a review outcome inside a chrome slice, and silently violating a MUST.
   The divergence from Figma (which highlights one) is declared against the new sidebar requirement.

### Correction to the briefing this proposal was given

Three statements in the orchestrator's briefing were wrong, and this proposal is right to contradict
them. Recorded so the error is not repeated:

- **"The unified `QueryClient` means a `["conversations"]` invalidation now reaches the sidebar"** —
  true but misleading. `invalidateQueries` exists ONLY for `["sources", ...]`
  (`useDeleteSource.ts:81,85`, `useUploadSource.ts:107,111`). Unifying the client removed the
  OBSTACLE; the invalidation itself was never written. Slice (a) owns writing it.
- **"The duplicate rail highlight is a defect"** — it is mandated, see decision 5.
- **"The `project_ids` defect is closer to load-bearing here because the list is keyed by that id"** —
  understated. `canDoAnywhere` calls `claims.project_ids.some(...)` guarded only on `claims`
  (`useCan.ts:97-100`), and the sidebar mounts above every page, so a string crashes the whole shell
  before any conversation list exists. Correctly declared out of scope with the framing fixed.
