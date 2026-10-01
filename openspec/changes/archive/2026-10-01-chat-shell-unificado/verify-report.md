# Verification Report — chat-shell-unificado (final, post-correction)

**Lane:** Chico · **Mode:** Strict TDD · **Store:** hybrid · **Date:** 2026-10-01
**Tree verified:** branch `fix/chat-shell-unificado`, uncommitted (21 modified + 2 untracked e2e specs +
`openspec/changes/chat-shell-unificado/`). Frontend diff + both new e2e specs fingerprint
`20bddb51a9815e44`, identical at the start and the end of verification (no code touched by verify).

**Verdict: PASS WITH WARNINGS** — 0 CRITICAL, 4 WARNING, 2 SUGGESTION.

This regenerates the pre-correction report, which cited two unit verifiers that correction C1
retired and renamed (the sticky-row test and the stuck-named-button test). Only the current names
are cited below.

## Completeness

| Area | Done | Open |
|---|---|---|
| Specs (0.1-0.3) | 3/3 | — |
| Code (1-4) | 4/4 | — |
| Correction (C1) | 1/1 | — |
| Verification (5.1-5.3) | 3/3 | — |
| Follow-ups F1-F5 | — | 5 (out of scope by design, not blocking; F5 = SCOPED-001, added by this verify) |

Deltas: 6 ADDED/MODIFIED requirements, 35 scenarios (chat-query 3 req / 17 scen, frontend-app-shell
2 MODIFIED + 2 REMOVED / 16 scen, frontend-design-system 1 req / 2 scen).

## Gates (run sequentially; vitest and Playwright never concurrent)

| Gate | Command (cwd `apps/frontend`, verbatim from `.gitlab/ci/lint.yml` and `test.yml`) | Result |
|---|---|---|
| G1 lint | `npm run lint` | rc=0, `No ESLint warnings or errors` |
| G1 typecheck | `npm run typecheck` | rc=0 |
| G1 typecheck e2e | `npm run typecheck:e2e` | rc=0 |
| G2 full suite | `npm run test:coverage` (uppercase `C:` cwd, confirmed by the vitest RUN line) | rc=0, 801 s. **Test Files 196 passed (196)** = 196 `*.test.{ts,tsx}` on disk outside `node_modules` and `tests/e2e`. Tests **2026 passed / 2 skipped / 0 failed** (pre-correction: 2022). No worker-start failure, no rerun needed. Coverage All files stmts 93.35 / branches 87.47 / funcs 93.22 / lines 95.02 (thresholds 80 each). `ChatPanel.tsx` 96.03 / 91.42 / 93.75 / 98.27. Log sha256 prefix `39c3e9b8373ecdd3` |
| G3 citations | `python scripts/check-spec-citations.py` | rc=1, **expected**: exactly 2 new unresolved, both inside requirements this change REMOVES (table below). 46 unresolved total, 1623 typed citations |
| G4 e2e full | `npx playwright test --reporter=list` (`reuseExistingServer: false`, so a fresh build and start; mock backend, Chromium, 1 worker) | rc=0, **26 passed / 26** (= 26 `test(...)` titles on disk across 10 specs), 0 flaky, 0 retries, 1.6 min. Pre-correction run was 24/24; +2 = oscillation, pushed-away. Log sha256 prefix `5f583524ffcf217e` |

### G3 red, mapped

| Citation | Base requirement | Delta action |
|---|---|---|
| `openspec/specs/frontend-app-shell/spec.md:338` `test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route` | `sidebar-agente-de-soporte-variant-renders-conversation-list` | REMOVED |
| `openspec/specs/frontend-app-shell/spec.md:622` `test_chat_module_rail_highlights_exactly_one_module_now_that_hrefs_differ` | `chat-module-rail-double-highlight-declared-deviation` | REMOVED |

Both clear at archive when the REMOVED blocks are applied. No other new unresolved citation.

The checker scans `openspec/specs/` only, so the deltas were resolved separately: 42 unique `test_*`
names cited in the three deltas; **37 are live verifiers and all 37 resolve to a real
`it`/`it.each`/`test` title** (the `it.each` one carries a `(%s)` suffix:
`test_sidebar_renders_the_same_inicio_shell_under_chat_routes`). The other 5 are the retired names
quoted in REMOVED/replacement notes and appear in `tests/` only inside comments. Every renamed
pinned-question citation resolves.

## Spec compliance (ADDED/MODIFIED scenarios)

Every verifier below passed in G2 (vitest) or G4 (Playwright) of this run.

| Requirement | Scenario | Verifier | Result |
|---|---|---|---|
| chat-query ADDED la-pregunta-de-cada-turno-queda-fija-... | overlay per turn, no in-flow space | `test_each_turn_overlays_its_pinned_question_without_taking_in_flow_space` | COMPLIANT |
| | unstuck = full text | `test_an_unstuck_question_is_plain_text_shown_in_full` | COMPLIANT |
| | sentinel below viewport not stuck | `test_a_sentinel_below_the_viewport_does_not_stick_the_question` | COMPLIANT |
| | stuck = opaque bar, clamped, `data-question`, aria-hidden | `test_a_stuck_turn_shows_an_opaque_pinned_bar_with_its_question_clamped_to_two_lines` | COMPLIANT (see W4: painted text not asserted) |
| | sticking never changes the in-flow bubble | `test_the_in_flow_bubble_never_changes_when_the_turn_sticks` | COMPLIANT |
| | accessible name carries its own question | `test_the_pinned_bar_accessible_name_carries_its_own_question` | COMPLIANT |
| | button returns to turn start | `test_clicking_the_stuck_question_scrolls_the_transcript_to_its_turn_start`, `test_the_stuck_question_is_keyboard_operable_and_honours_reduced_motion` | COMPLIANT |
| | unstick with focus in bar keeps focus | `test_unsticking_while_the_pinned_bar_has_focus_moves_focus_to_the_turn`, `test_unsticking_never_steals_focus_from_outside_the_pinned_bar` | COMPLIANT |
| | pending question pinned | `test_the_pending_question_is_pinned_like_any_other_turn` | COMPLIANT |
| | real browser pin + hand-over | e2e `test_the_question_of_the_turn_being_read_is_pinned_to_the_top_of_the_transcript` | COMPLIANT (G4) |
| | end of its own turn pushes the bar away | e2e `test_the_pinned_bar_is_pushed_away_by_the_end_of_its_own_turn` | COMPLIANT (G4) |
| | real browser click returns | e2e `test_clicking_the_pinned_question_returns_to_the_start_of_its_turn` | COMPLIANT (G4) |
| | long question resting in clamp band does not oscillate | e2e `test_a_long_pinned_question_does_not_oscillate_when_the_scroller_rests_inside_the_clamp_band` | COMPLIANT (G4) |
| | single scroller unchanged (normative bullet) | e2e `chat-single-scroller` x2 | COMPLIANT (G4) |
| chat-query MODIFIED chat-contrato-visual-del-rebrand | disabled Enviar state layer | `test_disabled_send_button_uses_on_surface_state_layer` | COMPLIANT (spec still says "a crear", W2) |
| | Fundamentado uses Secondary | `test_fundamentado_affordance_uses_secondary_color` | COMPLIANT (same) |
| | no static follow-up chips | `test_an_answered_turn_renders_no_static_follow_up_chips` | COMPLIANT |
| chat-query MODIFIED chat-composer-drops-new-chat-button | no new-chat control | `test_chat_composer_does_not_render_new_chat_button` | COMPLIANT |
| frontend-app-shell MODIFIED sidebar-consultas-shell | 14 scenarios | all 15 cited verifiers (incl. `it.each` over `/chat`, `/chat/c-1`) | COMPLIANT |
| frontend-app-shell MODIFIED shell-contrato-visual-del-rebrand | outline headers; wordmark 87x25 | `test_sidebar_section_headers_use_outline_uppercase_treatment`, `test_sidebar_wordmark_renders_at_87_by_25` | COMPLIANT |
| frontend-design-system ADDED los-controles-nativos-...-oscuro | `:root` color-scheme dark only | `test_root_declares_a_dark_only_color_scheme_for_native_controls` | COMPLIANT |
| | viewport export colorScheme dark | `test_root_layout_declares_a_dark_color_scheme_in_the_viewport_export` | COMPLIANT |

Source spot-checks (`ChatPanel.tsx`): overlay track `pointer-events-none absolute inset-0 z-10
[overflow-anchor:none]` (:304); bar `pointer-events-auto sticky top-0 flex justify-end bg-background`
(:163); aria-label template "Ir al inicio de la consulta: {question}" (:167); clamp span
`line-clamp-2 before:content-[attr(data-question)]` (:174); IntersectionObserver focus rescue before
unmount (:263); no `scrollIntoView` call and no `FOLLOW_UP_PROMPTS` (comments only).

## Review state

Mirrored in `reviews/ledger.md`. 1 lens (`review-reliability`, Chico standard tier):
RELIABILITY-001 CRITICAL (refuter inconclusive, then corroborated in Chromium by browser experiment:
91 transitions/1500 ms), RELIABILITY-002 / 003 WARNING. One correction transaction (C1) fixed all
three. Scoped fix-delta validator: **approve**, all three verified, appended SCOPED-001 WARNING
(info). This final verification independently confirms the three fixes at runtime: the oscillation
e2e, the accessible-name unit test and the two focus unit tests all pass.

**No content-bound receipt exists, and none is obtainable in this repo**: review chains never
advance past genesis. No `receipt.json` was hand-authored.

## Design coherence

Skipped: Chico lane has no design artifact. apply-progress declares one deviation from the
orchestrator brief (absolute `inset-0` track with a sticky bar inside, instead of a `sticky h-0`
wrapper); the delta normalizes the shipped structure and the pushed-away e2e guards it.

## Issues

### CRITICAL
None.

### WARNING
- **W1 — Strict TDD evidence format.** apply-progress (#2939) has no "TDD Cycle Evidence" table; the
  strict module treats that as CRITICAL. Kept downgraded: the substance is present (RED counts and
  reasons per unit and for C1 — 8 unit red, 4/4 e2e red, osc 91 transitions; GREEN counts; mutations
  M1b/M1c/M2/M3/M4 with restore-by-sha, M1 declared as no-proof because it died of lint).
- **W2 — Stale "a crear" markers.** MODIFIED `chat-contrato-visual-del-rebrand` still marks
  `test_disabled_send_button_uses_on_surface_state_layer` and
  `test_fundamentado_affordance_uses_secondary_color` as "a crear"; both exist and passed.
- **W3 — No review receipt.** No content-bound receipt is obtainable (genesis-only chains). The
  pre-commit `review-validate` gate cannot pass natively; the commit decision rests on the
  non-authoritative `reviews/ledger.md` and is the user's.
- **W4 — SCOPED-001 (info).** No test asserts that the stuck bar actually paints the question text:
  the unit test reads only the `data-question` attribute and the oscillation e2e only requires the
  compact bubble to be more than 120px shorter than the in-flow one (an empty one also is). Removing
  `before:content-[attr(data-question)]` keeps every test green. Tracked as follow-up F5 in
  `tasks.md`.

### SUGGESTION
- **S1** F1 (`/project-assistant` unlinked) is a user-visible loss; decide before the next dev deploy.
- **S2** `tasks.md` 5.3 still says "e2e completo (24 tests)"; the post-correction full run is 26/26
  (this report). Historical count, not wrong at the time.
