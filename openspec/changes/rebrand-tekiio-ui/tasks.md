# Tasks: rebrand-tekiio-ui

Lane **Medio**: several modules + one new component (`AreaScopeSelector`), no migration, no auth-flow
change, no backend change. Inputs: `exploration.md` (resolved design) and `specs/*` (authoritative
where they differ: `--accent` = M3 Secondary, `--secondary` = Secondary Container, status containers
`#0e6b52`/`#7a5600`, General option label `Todas`). Strict TDD: every unit RED -> GREEN -> refactor.

Commands (from `C:/.../apps/frontend`, **uppercase drive letter** or vitest starts zero workers):
`FE <files>` = `npx vitest run <files>`.
`GUARDS` = `tests/unit/token-ledger.test.ts tests/unit/token-contrast.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/tokens.test.ts tests/unit/no-hardcoded-colors.test.ts tests/unit/native-control-themed-background.test.ts tests/unit/components/text-field.test.tsx tests/unit/no-viewport-height-in-app-shell-pages.test.ts tests/unit/no-app-shell-page-gutter.test.ts`.
Every unit's focused run is `FE GUARDS <unit tests>`; never the unit tests alone.

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~2,800-3,600 (tests ~60%); Batch A ~900, Batch B ~2,300 |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 = Batch A (foundation) -> PR 2 = Batch B (screens) |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: pending
400-line budget risk: High

PR 1 is shippable alone: old layouts with the new palette, fonts and wordmark. PR 2 depends on PR 1.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| A1-A5 | Tokens, fonts, scale, wordmark, favicon, guard updates | PR 1 | `FE GUARDS` + unit tests below | `npm run dev`, open `/login` and `/`: fonts load, favicon shows | `globals.css`, `tailwind.config.ts`, `layout.tsx`, `TekiioWordmark.tsx`, `app/icon.svg`, guard tests |
| B1-B8 | Screens + Área de consulta selector | PR 2 | `FE GUARDS` + unit tests below | `npm run dev`: walk login, Inicio card -> chat, switch area, Áreas, detail, Proyectos | per-screen components; `AreaScopeSelector` is removable with its `ChatPage` wiring |
| G | Full frontend gates once | PR 2 | CI commands verbatim | N/A: gates are the harness | none (read-only) |

## Batch A: Foundation (PR 1, sequential A1 -> A5)

- [x] A1 RED in `token-contrast.test.ts`/`tokens.test.ts`: `test_on_primary_is_exactly_005962_never_white` (replaces the `185 73% 25%` pin; keep the never-white assertion), `test_secondary_roles_resolve_to_rebrand_palette`, `test_no_root_token_resolves_to_a_retired_pre_rebrand_value`, `test_rebrand_on_color_pairs_meet_contrast_ratio` (A-scope pairs: On Primary/Primary, On Secondary/Secondary, Secondary/Secondary Container, On Secondary Container/Secondary Container); extend `test_error_warning_tokens_have_defined_dark_values` to `--warning` `#f7dda4`; update `test_batch_2a_landed_tokens_resolve_to_captured_figma_values` to `#cae1dd`; fixture of `test_guard_does_not_flag_dark_token_sharing_a_light_theme_hex` stops depending on `#c7e1f1`.
- [x] A2 GREEN `app/globals.css` + `tailwind.config.ts`: `--primary #89f0ff`, `--primary-foreground #005962`, `--accent #a8bebb`/`#112524`, `--secondary #1f3331`/`#a8bebb`, `--on-secondary-container #cae1dd`, `--warning #f7dda4`; recompute `--cta-hover` with its documented rule (Primary L-9). Existing `test_appnav_active_state_composited_pair_meets_contrast_ratio` MUST stay green unchanged.
- [x] A3 Fonts and scale: RED `test_layout_applies_inter_to_body_and_space_grotesk_to_display` (replaces `test_layout_applies_wix_madefor_text_to_body`), `test_type_scale_matches_rebrand_spec` (12 styles), `test_radius_scale_adds_large_increased_and_excludes_full`, `test_elevation_1_utility_combines_both_shadow_layers`; GREEN `app/layout.tsx` (`Inter` -> `--font-sans`, `Space_Grotesk` -> `--font-display`), `fontSize` scale, radii, shadows (containers, folder cards, menu elev 3, sources panel). Any new key that `token-ledger` flags without consumer moves to the Batch B unit that consumes it; never exempt it.
- [x] A4 Brand: RED `test_wordmark_uses_brand_literals_not_current_color`, `test_app_icon_is_an_svg_derived_from_the_brand_mark`; GREEN `components/atoms/TekiioWordmark.tsx` from `scratchpad/figma-assets/tekiio-logo-paths.svg` (mark `#28B7C7`, letters `#F0F2E3`, size props 105x30 / 87x25), `app/icon.svg` with a "pending marketing confirmation" comment. Delete `app/favicon.ico` only if it is byte-identical to the create-next-app default (25,931 bytes; compare hash), else keep and report.
- [x] A5 Cleanup + `m3-xl` rule: delete `app/fonts/GeistVF.woff` and `GeistMonoVF.woff` (grep confirmed zero references on 2026-10-01; re-grep without `head` right before deleting). `rounded-m3-xl` has 10 live consumers outside the composer (`text-field.tsx:87`, `PersonalProjectsPanel`, `NewAreaSourceModal`, `MemberSubjectFields`, `ProjectAssistant*`), so the key and its ledger entry STAY; record that outcome in the ledger comment.
- [x] A-M Mutation (guard code, mandatory, on final A code): set `--primary-foreground` to white and to `#11646c` -> `test_on_primary_is_exactly_005962_never_white` red; reintroduce `#0d3750` in any token -> retired-value test red; swap AppNav active text back to `text-accent-foreground` -> composited test red. Backup with `cp` right before each round, verify by hash.

## Batch B: Screens (PR 2; needs A2 palette, A3 scale/fonts, A4 wordmark)

- [x] B1 Shell (A3, A4): RED `test_sidebar_primary_items_use_on_surface_not_accent`, `test_sidebar_section_headers_use_outline_uppercase_treatment`, `test_sidebar_wordmark_renders_at_87_by_25`, extend `test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route`; GREEN `AppSidebar.tsx`, `AppSidebarClient.tsx`, `AppNav.tsx`, `ConversationListItem.tsx` (typography only here), `AppTopBarClient.tsx`/`UserMenuClient.tsx` user block.
- [x] B2 Login (A2, A3, A4): RED `test_login_renders_only_the_google_sign_in_button`, `test_login_button_still_starts_the_oidc_flow`, `test_login_button_and_glow_use_secondary_tokens`, `test_login_footer_renders_restricted_access_copy`, `test_login_still_renders_access_error_inside_card`; GREEN `app/(auth)/login/page.tsx` (card 611, `bg-accent/50` blurred glow replacing `bg-cta/10`).
- [x] B3 Inicio (A2, A3; lands `--on-secondary-fixed #041816`, `--on-primary-container #cbf8ff`): RED `test_general_card_spans_the_full_grid_row`, `test_own_area_card_has_on_primary_container_border_and_tu_area_chip`, `test_scope_cards_have_trailing_arrow_and_only_general_has_icon_tile`, `test_first_query_from_a_scoped_card_carries_the_preselected_scope`, `test_every_rebrand_token_has_a_live_consumer` (these two tokens), chip pair added to `test_rebrand_on_color_pairs_meet_contrast_ratio`; GREEN `HomeClient.tsx`, `ModuleCard.tsx`, `GreetingHeader.tsx`, tokens.
- [x] B4 Áreas list + detail (A2, A3; lands success/warning containers `#0e6b52`/`#d0f3ea`, `#7a5600`/`#f9edd1` with Figma-value comments): RED `test_areas_list_connection_status_colors_by_linked_folder_count`, `test_new_area_button_uses_secondary_pair`, `test_area_detail_folder_card_badge_and_action_follow_link_state`, `test_area_detail_badges_use_container_token_pairs`, `test_status_containers_are_darkened_for_wcag_not_figma_values`, `test_page_titles_use_headline_md_display` (areas part); GREEN `AreasList.tsx`, `AreaDetail.tsx`, `TablePagination.tsx` (38% disabled).
- [x] B5 Proyectos (A3): RED `test_projects_grid_uses_four_columns_on_desktop`, `test_project_card_shows_pin_only_when_pinned`, projects part of `test_page_titles_use_headline_md_display`; GREEN `PersonalProjectsPanel.tsx` (keep its native-select `bg-*` unconditional).
- [x] B6 Chat surface (A2, A3): RED `test_empty_state_renders_icon_copy_and_three_suggestion_chips_in_one_wrapping_group` (replaces `..._two_over_one`), `test_suggestion_chips_use_secondary_container_pair`, `test_user_question_bubble_uses_secondary_container_pair` (replaces `..._accent_token_pair_not_nav`), `test_citation_chip_is_a_secondary_badge_and_answer_has_no_card`, `test_fundamentado_affordance_uses_secondary_color`, `test_disabled_send_button_uses_on_surface_state_layer`, `test_sources_drawer_title_uses_headline_sm_display`, `test_sources_drawer_items_have_outline_border_and_fragment_count`, `test_state_layers_are_token_opacity_not_hex_literals`; GREEN `EmptyQueryState.tsx`, `ChatPanel.tsx`, `MessageBubble.tsx` (+ `CitationChip`), `ChatComposer.tsx` (outlined 50h radius 4; enabled `Enviar` = `bg-accent text-accent-foreground` radius 12; disabled `bg-foreground/10`, content 38%), `SourcesDrawer.tsx`, `SourceGroupList.tsx`.
- [x] B7 Área de consulta selector (A2, A3): RED in new `AreaScopeSelector.test.tsx`: `test_area_selector_lists_todas_plus_granted_areas_only`, `test_area_selector_is_single_select`, `test_area_selector_with_empty_access_offers_only_todas`, `test_area_selector_escape_closes_and_returns_focus`; in `ChatPage.test.tsx`: `test_area_selector_todas_maps_to_general_scope_both_ways`, `test_area_selector_reflects_the_scope_from_the_home_card_url`, `test_choosing_an_area_on_a_new_chat_rewrites_url_and_scopes_the_first_query`, `test_area_selector_is_disabled_while_a_query_is_in_flight`, `test_area_selector_does_not_label_an_unknown_area_as_todas`, `test_area_selector_shows_the_persisted_scope_of_an_existing_conversation`, `test_changing_area_in_an_existing_conversation_starts_a_new_one`, `test_follow_up_in_existing_conversation_uses_persisted_scope`, `test_choosing_the_current_area_does_not_navigate`, `test_chat_collection_and_area_selectors_coexist_independently`, `test_query_body_carries_area_id_iff_scope_is_area` (if not already covered); GREEN `components/molecules/AreaScopeSelector.tsx` (listbox, no `aria-multiselectable`, state-layer highlight), wiring in `app/(app)/chat/page.tsx`/`[conversationId]/page.tsx`/`AppTopBarClient.tsx`, `CollectionSelector.tsx` restyle beside it.
- [x] B8 Labels + i18n (needs B7): RED `test_conversation_list_item_labels_general_scope_as_todas` (inverts `..._as_general_not_todas`), update `test_conversation_list_item_does_not_derive_an_area_label_from_project_id` to `Todas`, `test_sidebar_inicio_conversation_rows_show_area_subtitle`, `test_sidebar_history_labels_every_row_from_its_own_payload`, `test_history_row_and_area_selector_share_the_todas_label`; GREEN `ConversationListItem.tsx` and `messages/es.json`/`en.json`: `Todas`/`All`, `Área de consulta:`/`Query area:`, `Área no disponible`/`Area unavailable`, `Tu área`/`Your area`, restricted-access footer.
- [x] B-M Mutation (on final B code): map `Todas` to `scope_kind: "area"`, and label general scope `General` in the selector -> `..._todas_maps_to_general_scope_both_ways` and `..._lists_todas_plus_granted_areas_only` red; list the org catalog instead of `area_access` -> lists test red; set Success Container back to `#147b5f` -> darkened-container test red.

### Batch B1-B5 apply notes (2026-10-01)

- `lib/utils.ts` `cn()` now registers the 12 M3 type styles as tailwind-merge font sizes: before, `cn("text-label-lg", "text-muted-foreground")` silently DROPPED the type style (read as a colour). Test: `test_cn_keeps_every_m3_type_style_next_to_a_text_color`.
- `tailwind.config.ts` `opacity` gains `8`/`16`: without them `bg-accent/16` emitted no CSS at all (Tailwind probe). B6-B8 state layers use `/16`, `/8`, `/10`.
- AppNav.tsx left untouched (icon-only rail; still the `text-nav-foreground/70` consumer the ledger needs).
- B4 NOT done, reported: `TablePagination` 38% (AreasList renders no pagination; the component is only used by the excluded Users/Sources/sync-log screens, and 38 is not in the opacity scale); the subárea row delete control (no API exists); the folder-card description line (no data).
- B5 inverts `renders 'Nuevo proyecto' as a secondary button, not the primary accent fill` into `test_new_project_button_uses_secondary_pair` (role convention: `bg-accent` IS M3 Secondary).
- `test_first_query_from_a_scoped_card_carries_the_preselected_scope` already existed in `ChatPage.test.tsx` (spec says "a crear"); kept as a regression pin.

### Batch B6-B8 + B-M apply notes (2026-10-01)

- B4 leftover done: folder-card description is fixed copy per sensitivity level via next-intl
  (`areas.folderDescription.*`, es + en), `text-body-md text-foreground`;
  `test_area_detail_folder_cards_show_the_fixed_description_per_sensitivity_level`.
- Decision 1 applied: `areas-folders-levels` delta no longer requires pagination nor the subárea
  delete control; both are follow-ups under "Out of scope".
- Selector placement: the "Área de consulta" + "Colección" row is the chat route's own top row
  (`ChatScopeBar`, rendered through `ChatPanel`'s new `renderScopeControl` prop), replacing the
  old "Chat" header row, NOT inside `AppTopBar`. The panel owns the effective scope and
  `isPending`, the page owns routing; lifting it into the layout's navbar would need a new
  cross-tree store. Rule lives in `lib/chat/scopeSelection.ts` (pure).
- In-flight/abandonment: the selector is disabled while `/query` is in flight, while an existing
  conversation's scope is still loading, and on a `?new=1` tab that already adopted its
  conversation (about to canonicalize — a URL rewrite there would be overwritten by the canonical
  `replace`). The handlers only navigate; nothing writes to a previous conversation's state.
- `shadow-m3-2` retired (its only consumer, SourcesDrawer, moved to `shadow-sources-panel`); recorded
  in `BATCH_2A_LEDGER`, `test_elevation_2_utility_combines_both_shadow_layers` removed, delta
  `frontend-design-system` scenario updated. `shadow-menu` (elev 3) and opacity `38` landed with consumers.
- `FollowUpChips` `layout="two-plus-one"` retired (only consumer was the empty state), replaced by
  `"centered"`; no spec cited the retired tests.
- `support-agent-answer-experience` delta copy corrected to the live V2 copy (it carried the stale
  NetSuite copy of the base spec while saying copy does not change).
- `test_query_body_carries_area_id_iff_scope_is_area` NOT created: the existing RELI-001 pair in
  `useQueryKnowledge.test.ts` covers both directions; the chat-query delta cites it.
- i18n plumbing: `tests/unit/helpers/intl.tsx` (`IntlProvider`, `renderWithIntl`) with the REAL
  catalogue; ten test files switched to it because their tree now renders translated copy.
- Lint of tests/ is outside CI (`next lint` default dirs: app, components, lib, src), so the 3
  pre-existing test-file lint errors were left alone.

## Gates (once, after B; commands verbatim from `.gitlab/ci/lint.yml` and `test.yml`)

- [x] G1 `cd apps/frontend` -> `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`.
- [x] G2 `npm run test:coverage` in background (~15 min); verify file count, not only exit code. Do not run concurrently with another heavy suite.
- [x] G3 `python scripts/check-spec-citations.py` (repo root); `git diff --stat` shows no edits to Usuarios, Roles y permisos, Gestión de fuentes, sync log components.

## Out of scope

- `openspec/specs/frontend-e2e` §shell-and-home-smoke still describes "module cards"/"Agente de Soporte"; no delta covers it and `tests/e2e/shell-and-home.spec.ts` already targets area cards. Pre-existing spec drift, separate fix.
- **Follow-up: Áreas list pagination** (decision 2026-10-01). `AreasList` renders no pagination
  today; Figma draws one. New functionality, not presentation, so it is out of this change; the
  `areas-folders-levels` delta no longer requires it. When it lands, `TablePagination` disabled
  controls at 38% need an `opacity: 38` step added together with that consumer.
- **Follow-up: subárea row delete control** (decision 2026-10-01). A permission-gated destructive
  action, out of this change; the delta no longer requires it. Backend `DELETE /subareas/{subarea_id}`
  already exists (`apps/backend/src/mobeats_kb/api/routers/areas.py:945`); only the frontend side
  (hook in `lib/api/`, confirm dialog, permission gate, row control in `AreaDetail`) is missing.
- `ProjectAssistantLoadingState`/`AnsweredState` user bubbles keep `bg-accent` (now the light Secondary fill), diverging from the chat bubble; not normed here.
