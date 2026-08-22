# Delta for frontend-app-shell

## ADDED Requirements

### Requirement: sidebar-agente-de-soporte-variant-renders-conversation-list

When the active route is under `/chat`, `AppSidebarClient` MUST render the
`tipo=Agente de Soporte` sidebar variant (Figma `1873:18636`/`1080:21062`, layout width 309,
`AppSidebar.tsx:34`'s existing `w-[309px]`): an icon rail, a vertical separator, and a panel. The
panel MUST show a section label "AGENTE DE SOPORTE" (uppercase, letter-tracking, muted — same
treatment as the existing "TUS MÓDULOS" header, `AppSidebar.tsx:43-45`), followed by a
`+ Nueva consulta` control in the accent colour with a leading plus icon, linking to
`/chat?new=1`, followed by the conversation list sourced from `useConversations(activeProjectId)`
(`chat-query`).

Each conversation row (`ConversationListItem.tsx`, new molecule) MUST render the conversation's
title truncated to exactly one line with an ellipsis. The row whose id matches the current
route's `conversationId` MUST render as selected, using `AppNav`'s existing active pair
`bg-accent/20 text-foreground` over `bg-card` — the same composite already pinned by the live
contrast test (`frontend-design-system:116-120`); this requirement introduces no new token and
no new contrast case.

The panel MUST render its empty state (reusing the muted section-label treatment and
`EmptyQueryState`'s copy register) only once the list has resolved AND is empty. It MUST NOT
render the empty state while the list is loading, and it MUST NOT render it before
`activeProjectId` is resolved — an unresolved project is a third, distinct state from a
resolved-and-empty list.

#### Scenario: the Agente de Soporte variant renders on a /chat route

- GIVEN the active route is `/chat`
- WHEN `AppSidebarClient` renders
- THEN it shows the icon rail, the separator, the "AGENTE DE SOPORTE" label, and the
  `+ Nueva consulta` control linking to `/chat?new=1`
- _Verification vitest:_ `test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route`

#### Scenario: conversation rows truncate to one line

- GIVEN a conversation with a title longer than the panel width
- WHEN its row renders
- THEN the title is a single line with an ellipsis, never wrapping to a second line
- _Verification vitest:_ `test_conversation_list_item_truncates_title_to_one_line`
  (`ConversationListItem.test.tsx`)

#### Scenario: the active conversation's row renders as selected

- GIVEN the route is `/chat/c-1` and the list contains a conversation with id `c-1`
- WHEN the sidebar renders
- THEN the row for `c-1` carries `bg-accent/20 text-foreground` over `bg-card`, and no other row
  does
- _Verification vitest:_ `test_conversation_list_item_selected_state_matches_active_conversation_id`

#### Scenario: an empty, resolved list renders the empty state

- GIVEN `useConversations` has resolved with zero conversations for the active project
- WHEN the sidebar renders
- THEN the empty state shows, with no error toast
- _Verification vitest:_ `test_sidebar_renders_empty_state_when_list_resolved_and_empty`

#### Scenario: a loading list never renders the empty state

- GIVEN `useConversations` is still loading (`isLoading: true`)
- WHEN the sidebar renders
- THEN the empty state does not render
- _Verification vitest:_ `test_sidebar_does_not_render_empty_state_while_loading`

#### Scenario: an unresolved active project is distinct from an empty list

- GIVEN `activeProjectId` is not yet resolved
- WHEN the sidebar renders
- THEN neither the conversation list nor the "zero conversations" empty state renders as if the
  project were resolved-and-empty
- _Verification vitest:_ `test_sidebar_distinguishes_unresolved_project_from_empty_conversation_list`

---

### Requirement: app-nav-supports-icon-only-rendering

`AppNav` MUST accept an optional icon-only rendering mode (a boolean prop, e.g.
`iconOnly?: boolean`, defaulting to `false` — today's exact behaviour), following the precedent
the file already documents for itself for the existing `icon` and `orientation` props
(`AppNav.tsx:7-9`). When enabled, `AppNav` MUST hide each item's visible label while preserving
the item's accessible name, derived from `NavItem.label` (e.g. via `aria-label` or a
visually-hidden label element). The existing `aria-current` exclusivity logic
(`AppNav.tsx:77-80,96`) MUST be reused unchanged — this mode MUST NOT duplicate it in a new
component.

#### Scenario: icon-only mode hides visible labels but keeps the accessible name

- GIVEN `<AppNav items={[{ href: '/chat', label: 'Chat', icon: ChatIcon }]} iconOnly />`
- WHEN it renders
- THEN no visible text node reads "Chat", but the item's accessible name (queryable via
  `getByRole('link', { name: 'Chat' })`) still resolves
- _Verification vitest:_ `test_app_nav_icon_only_hides_label_text_but_keeps_accessible_name`

#### Scenario: default rendering is unchanged when iconOnly is omitted

- GIVEN `<AppNav items={[...]} />` without the `iconOnly` prop
- WHEN it renders
- THEN visible labels render exactly as before this change
- _Verification vitest:_ `test_app_nav_default_rendering_unchanged_without_icon_only_prop`

---

### Requirement: navbar-conversation-title-renders-in-left-slot

When the active route is a conversation context (`/chat`, `/chat?new=1`, or `/chat/{id}`),
`AppTopBarClient` MUST compose a new client organism (e.g. `ConversationTitleClient.tsx`) into
`AppTopBar.leftSlot`, rendering the `tipo=solo nombre` navbar variant (Figma `1873:17397`,
1572×54): the active conversation's title, truncated to one line. Activating the title (click,
or `Enter`/`Space` while focused — it MUST be keyboard-reachable and MUST expose an accessible
name describing the rename action) MUST switch the navbar to the `tipo=editar nombre` variant,
specified by `navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape` in this delta. On
a `?new=1` tab with no conversation adopted yet, no title renders (there is nothing to rename
until the first answer creates one).

#### Scenario: the conversation title renders in the navbar's left slot

- GIVEN the route is `/chat/c-1` and conversation `c-1` has the title "Acordes de guitarra"
- WHEN the navbar renders
- THEN `AppTopBar.leftSlot` contains the text "Acordes de guitarra", truncated to one line
- _Verification vitest:_ `test_navbar_renders_active_conversation_title_in_left_slot`

#### Scenario: activating the title switches to edit mode

- GIVEN the navbar showing a conversation title in `tipo=solo nombre`
- WHEN the user activates the title (click, or `Enter`/`Space` while focused)
- THEN the navbar switches to `tipo=editar nombre`, rendering an editable input pre-filled with
  the current title
- _Verification vitest:_ `test_activating_navbar_title_switches_to_edit_mode`

#### Scenario: a fresh, not-yet-created conversation shows no title

- GIVEN the route is `/chat?new=1` and no question has been asked yet
- WHEN the navbar renders
- THEN `AppTopBar.leftSlot` renders no conversation title
- _Verification vitest:_ `test_navbar_renders_no_title_before_first_conversation_is_created`

---

### Requirement: conversation-title-fallback-renders-verbatim-english-declared-deviation

**Declared deviation, not a discovered limitation.** When a conversation's `title` equals the
backend's literal fallback string `"Untitled conversation"` (`CONVERSATION_TITLE_FALLBACK`,
`conversation_title.py:57` — emitted when the first question was blank or whitespace-only,
reachable because `/query` declares `question: str` with no `min_length`), both the sidebar row
(`ConversationListItem`) and the navbar title (`ConversationTitleClient`) MUST render that string
verbatim, English word order included, rather than mirroring it as a translated or re-coined
Spanish string.

This is deliberate: mirroring the constant client-side (matching on the exact string, then
swapping in Spanish copy) would look correct today and then fail silently the moment the backend
constant changes, because the frontend cannot import a Python constant, so no test can pin the
two together — a coupling by string equality with no compiler or test enforcing it. Rendering
verbatim keeps one source of truth, at the declared cost of one English string surfacing in an
otherwise Spanish UI, in the rare case a blank first question was ever sent — a case the user can
immediately correct with one rename.

#### Scenario: a conversation with the fallback title renders it verbatim in the sidebar

- GIVEN a conversation with `title: "Untitled conversation"`
- WHEN its row renders in `ConversationListItem`
- THEN the visible text is exactly "Untitled conversation", not a translated or reworded string
- _Verification vitest:_ `test_conversation_list_item_renders_fallback_title_verbatim_in_english`

#### Scenario: a conversation with the fallback title renders it verbatim in the navbar

- GIVEN the active conversation has `title: "Untitled conversation"`
- WHEN the navbar's `tipo=solo nombre` variant renders
- THEN the visible text is exactly "Untitled conversation"
- _Verification vitest:_ `test_navbar_conversation_title_renders_fallback_title_verbatim_in_english`

---

### Requirement: navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape

The `tipo=editar nombre` navbar variant (Figma `1875:20292`, 1572×54: a bordered input with a
text cursor, no confirm/cancel buttons) MUST be built on the shared `components/ui/text-field.tsx`
primitive. Pressing `Enter` or blurring the input MUST commit the edit via
`useRenameConversation` (`PATCH /projects/{pid}/conversations/{cid}`, `chat-query`). Pressing
`Escape` MUST cancel the edit and revert to `tipo=solo nombre` with the pre-edit title, without
sending a request. Submitting an empty or whitespace-only title MUST cancel the edit the same way
Escape does — it MUST NOT be sent to the server (the endpoint answers 422 for it,
`schemas/conversations.py:153-158`, and a 422 the user cannot interpret is worse than a silent
no-op). The input MUST cap at 80 characters, mirroring `CONVERSATION_TITLE_MAX_LEN`
(`conversation_title.py:41`), so a pasted long title can never produce a request the endpoint
itself would reject.

**Declared consequence, not a bug to fix.** A committed rename executes
`UPDATE conversations SET title = :title` (`conversation_repository.py:255`); the `conversations`
table carries an `updated_at` trigger (migration `20260820_0001`), and the sidebar list orders by
`updated_at DESC`. A rename therefore counts as activity at the database level, and the renamed
conversation's row MUST move to the top of the sidebar list once
`conversation-mutations-invalidate-sidebar-list-query` (`chat-query`) refetches it. The UI MUST
NOT compensate for or suppress that reordering.

#### Scenario: Enter commits the rename

- GIVEN the navbar in `tipo=editar nombre` with the input containing "New title"
- WHEN the user presses `Enter`
- THEN `useRenameConversation` is called with `title: "New title"`, and the navbar returns to
  `tipo=solo nombre` showing the new title
- _Verification vitest:_ `test_navbar_rename_enter_commits_new_title`

#### Scenario: blur commits the rename

- GIVEN the navbar in `tipo=editar nombre` with edited text
- WHEN the input loses focus without pressing `Enter` or `Escape`
- THEN `useRenameConversation` is called with the edited title
- _Verification vitest:_ `test_navbar_rename_blur_commits_edited_title`

#### Scenario: Escape cancels without sending a request

- GIVEN the navbar in `tipo=editar nombre` with edited text
- WHEN the user presses `Escape`
- THEN `useRenameConversation` is never called, and the navbar reverts to `tipo=solo nombre` with
  the original title
- _Verification vitest:_ `test_navbar_rename_escape_cancels_without_request`

#### Scenario: an empty title cancels instead of being sent

- GIVEN the navbar in `tipo=editar nombre` with the input cleared to only whitespace
- WHEN the user presses `Enter` or blurs the input
- THEN `useRenameConversation` is never called, and the navbar reverts to `tipo=solo nombre` with
  the original title
- _Verification vitest:_ `test_navbar_rename_empty_title_cancels_instead_of_erroring`

#### Scenario: the input caps at 80 characters

- GIVEN the navbar in `tipo=editar nombre`
- WHEN the user pastes a string longer than 80 characters
- THEN the input's value is capped at 80 characters
- _Verification vitest:_ `test_navbar_rename_input_caps_at_eighty_characters`

#### Scenario: a committed rename moves the conversation's row to the top of the sidebar list

- GIVEN a conversation ranked third in the sidebar list before renaming
- WHEN the user renames it and the rename commits successfully
- THEN, once the invalidated list query refetches, that conversation's row is now first, and the
  UI does not attempt to preserve its previous position
- _Verification vitest:_ `test_committed_rename_reorders_conversation_to_top_of_sidebar_list`

---

### Requirement: chat-module-rail-double-highlight-declared-deviation

**Declared deviation, not a defect to fix in this slice.** On any route under `/chat`, the
`sidebar-agente-de-soporte-variant-renders-conversation-list` icon rail MUST render using the
same module registry and `AppNav` active-match logic as the `tipo=inicio` variant. Because both
the "Chat" module and a second module currently share `href: "/chat"` (`modules.ts:48,56`), and
`aria-current-exclusivity` (`frontend-design-system:396-404`) is a live, 4R-derived requirement
mandating that the visual active style keeps highlighting every matching item while the
destination match is ambiguous (while `aria-current="page"` itself stays absent from all of
them), the icon rail on `/chat` MUST show both module icons in the active visual state — where
Figma shows exactly one highlighted.

This requirement exists to make that divergence from Figma explicit and attributable, not to
change it. This delta MUST NOT alter `aria-current-exclusivity`, `modules.ts`, or `AppNav`'s
active-match logic to force a single highlighted icon — doing so inside a chrome slice would
silently revert a requirement produced by a prior 4R review. The only requirement-compliant fix
is per-module routing (distinct hrefs for distinct modules), which is a routing change outside
this slice's scope.

#### Scenario: both module icons show the active style on /chat

- GIVEN the rail rendered on route `/chat`, with two modules both configured with
  `href: "/chat"`
- WHEN the rail renders
- THEN both module icons carry the active visual style, and neither carries
  `aria-current="page"`
- _Verification vitest:_ `test_chat_module_rail_shows_both_icons_active_when_hrefs_collide`
  (re-exercises `aria-current-exclusivity`'s existing guard against the new rail, does not modify
  it)

## MODIFIED Requirements

### Requirement: sidebar-consultas-shell

The structural `sidebar-consultas` component (`AppSidebar.tsx` / `AppSidebarClient.tsx`) MUST
render one of two variants, selected by pathname inside `AppSidebarClient` (which already reads
`usePathname()`): `tipo=inicio` (Figma `1868:17121`, 309x916), the default, or
`tipo=Agente de Soporte` (Figma `1873:18636`/`1080:21062`) when the active route is under `/chat`
— specified by `sidebar-agente-de-soporte-variant-renders-conversation-list` in this delta. In
the `tipo=inicio` variant, the sidebar MUST render EXCLUSIVELY the role-scoped module list
(`visibleModules`), reusing `DocumentsSidebar` only as a structural template — not extended in
place. Regardless of variant, no backoffice destination (source management, users, roles and
permissions) MUST ever live in the sidebar — that invariant, not module-list exclusivity by
itself, is what this requirement protects; those destinations remain the responsibility of the
user menu (`user-menu-navigation-surface`).

(Previously: exclusivity applied unconditionally, before a second sidebar variant existed. The
invariant that actually matters — no backoffice destinations in the sidebar — is restated so it
survives independently of which variant renders.)

#### Scenario: the sidebar renders the "inicio" module navigation

- GIVEN the home layout, on a route not under `/chat`
- WHEN it renders
- THEN `sidebar-consultas` shows the wordmark, the "TUS MÓDULOS" header, and one link per visible
  module
- _Verification vitest:_ `test_sidebar_consultas_renders_inicio_variant`

#### Scenario: the "inicio" variant renders only role-visible modules, no backoffice destinations

- GIVEN an authenticated user with a recognised role, on a route not under `/chat`
- WHEN the sidebar renders
- THEN only the two module links show — zero links to source management, users, or roles and
  permissions
- _Verification vitest:_ `test_sidebar_module_links_render_for_recognized_role`
  (`AppSidebarClient.test.tsx`)

#### Scenario: an unrecognised role sees no module (fail-closed)

- GIVEN a session with memberships but no recognised role
- WHEN the sidebar renders
- THEN no module link shows
- _Verification vitest:_ `test_sidebar_module_links_fail_closed_for_unrecognized_role`
  (`AppSidebarClient.test.tsx`)

#### Scenario: the Agente de Soporte variant also shows zero backoffice destinations

- GIVEN an authenticated user on a route under `/chat`
- WHEN the sidebar renders its `tipo=Agente de Soporte` variant
- THEN it shows the conversation list, and zero links to source management, users, or roles and
  permissions
- _Verification vitest:_ `test_sidebar_agente_de_soporte_variant_shows_no_backoffice_destinations`

---

### Requirement: navbar-topbar-presentation

The navbar (`AppTopBar`) MUST NOT have its own surface (no `bg-card`/`border-b`): in Figma it is
transparent over the page background, not a separate band. It MUST measure 54px tall. The
content area under the navbar MUST have 24px lateral gutters and a 16px top inset (the navbar
floats, it is not edge-to-edge) — measurements taken from Figma frame `1868:2726` (navbar
instance at x=24,y=16 inside a 1612px-wide area). Deliberate deviation: the real navbar instance
measures 1572px wide, leaving 24px on the left but only 16px on the right, while the content
region below is symmetrically 24/24; that 8px asymmetry is treated as design-file drift, not
intent, and both sides are aligned to 24px here — to be revisited if a future Figma measurement
confirms otherwise.

`AppTopBar` MUST accept an optional `leftSlot?: React.ReactNode` prop, rendered with `mr-auto` on
the slot (`AppTopBar.tsx`). The identity block (name + role) and the avatar MUST remain grouped
together at the right end of the navbar via `justify-end` on the navbar's flex container — MUST
NOT switch to `justify-between`, name before role. `justify-between` would regress the Lote 9
correction against Figma `1868:2726` documented at `AppTopBar.tsx:13-17`: it would push
`leftSlot` and the identity block to opposite ends, which is exactly the "distributed at opposite
ends" layout this requirement forbids. `mr-auto` on `leftSlot`, combined with `justify-end` on the
container, is the mechanism that lets a left slot exist while the identity block and avatar stay
grouped at the right.

(Previously: did not mention `leftSlot`; the grouped-at-the-right invariant held because no
left-side content existed. This slice adds the conversation-title `leftSlot`, so the mechanism
that keeps the invariant true is now named explicitly.)

#### Scenario: navbar geometry is verified by diff inspection, not by an automated test

- GIVEN that `jsdom` (the Vitest environment) does not compute real layout — no box engine
- WHEN the diff of `AppTopBar.tsx` and `app/(app)/layout.tsx` is reviewed
- THEN the absence of `bg-card`/`border-b`, the `h-[54px]` height, and the `px-6 pt-4` gutters
  are confirmed — no vitest assertion is possible; documented explicitly instead of fabricating a
  test that would only repeat the class name

#### Scenario: the identity block groups next to the avatar, name before role

- GIVEN an authenticated user with a recognised name and role
- WHEN the navbar renders
- THEN the name appears before the "Rol: X" line, both right-aligned
- _Verification vitest:_ `renders the name before the role line, in that order`
  (`UserIdentityBlock.test.tsx`)

#### Scenario: a populated leftSlot keeps the identity block and avatar grouped at the right

- GIVEN `<AppTopBar leftSlot={<span>Conversation title</span>} />` with an authenticated user
- WHEN the navbar renders
- THEN the identity block and avatar remain adjacent at the right end, and the navbar's flex
  container carries `justify-end`, never `justify-between`
- _Verification vitest:_ `test_app_top_bar_left_slot_does_not_regress_justify_end_grouping`
