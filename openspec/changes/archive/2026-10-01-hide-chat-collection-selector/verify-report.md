# Verification Report — hide-chat-collection-selector

Lane: Chico. Mode: hybrid (this file + Engram `sdd/hide-chat-collection-selector/verify-report`).
Strict TDD: active (RED/GREEN/mutation evidence recorded in apply-progress #2928; not re-run here).
Date: 2026-10-01. Working tree: branch `dev` (NOT `feat/rebrand-tekiio-ui`), change uncommitted
(4 staged `git rm`, rest unstaged). `git diff --stat`: 17 files, +206/-262, proportional (no EOL rewrite).

## Verdict: PASS WITH WARNINGS (0 CRITICAL, 4 WARNING, 3 SUGGESTION)

## Gates

| Gate | Command (verbatim from CI) | Exit | Result |
|---|---|---|---|
| G1 | `npm run lint` | 0 | No ESLint warnings or errors |
| G1 | `npm run typecheck` | 0 | clean |
| G1 | `npm run typecheck:e2e` | 0 | clean |
| G2 | `npm run test:coverage` (full, background, cwd `C:/...` uppercase confirmed in RUN line) | **1** | Test Files 193 passed (193); Tests 1986 passed / 2 skipped (1988); **Errors 1** — `[vitest-pool]: Failed to start forks worker for tests/unit/ConfidenceBadge.test.tsx` (`Timeout waiting for worker to respond`). Duration 1758.7 s. Log sha256 `372e34c5…a6bf26` |
| G2 rerun | `npx vitest run tests/unit/ConfidenceBadge.test.tsx` | 0 | 1 file, 13/13 passed |
| G3 | `python scripts/check-spec-citations.py` | 1 | 1623 typed citations, 52 unresolved, **8 NEW** — all expected (see below) |
| E2E | Playwright | — | **NOT EXECUTED** (requires the stack) |

### File-count check
- Unit test files at HEAD: 196. On disk now: 194 (the 2 deleted: `CollectionSelector.test.tsx`, `components/ProjectTitleClient.test.tsx`).
- Reported by vitest: 193 passed + 1 never started (`ConfidenceBadge.test.tsx`, worker-start timeout) = 194. Matches disk.
- `ConfidenceBadge` is untouched by this change; rerun in isolation passed. Combined evidence: 194/194 files executed green, but not in one run.

### Coverage (thresholds 80/80/80/80, `vitest.config.ts`)
Statements 93.35% · Branches 87.51% · Functions 93.14% · Lines 94.97% — all above threshold.

### G3 — the 8 new unresolved citations
All 8 are in `openspec/specs/chat-query/spec.md` lines 268–321, inside the scenarios (262–315) of
`selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`, which the delta REMOVES;
each name is listed verbatim in the REMOVED block's Migration note:
`test_collection_selector_renders_the_resolved_collection_ids` (268), `…_calls_on_select_with_new_id` (275),
`…_without_a_selection_shows_the_placeholder` (283), `…_selecting_the_first_collection_calls_on_select` (290),
`…_placeholder_never_calls_on_select` (297), `…_empty_informs_without_disabling_submit` (305),
`…_copy_says_collection_not_project` (313), `test_chat_collection_and_area_selectors_coexist_independently` (321).
No other new unresolved citation. Other base-spec mentions of the deleted components
(chat-query:1044, frontend-e2e:226, frontend-design-system:240) sit in requirements the delta MODIFIES;
drive-sync-event-log:917/1148 are historical "(Previously …)" notes.

## Spec compliance

| Requirement (delta) | Scenario | Covering test | Status |
|---|---|---|---|
| chat-query ADDED el-chat-no-ofrece-ningun-control-de-coleccion | no renderiza control | `test_chat_renders_no_collection_selector` (ChatPage.test.tsx:1234) | COMPLIANT (passed) |
| idem | no escribe la colección activa | `test_chat_pages_never_write_the_active_collection` (ChatPage.test.tsx:1267) | COMPLIANT (passed) |
| chat-query MODIFIED new-chat-url-is-canonicalized-after-first-answer | 14 scenarios | existing ChatPage/ChatPanel/useQueryKnowledge tests incl. `test_no_canonicalizing_navigation_when_the_project_changed_mid_query`, `test_new_param_url_is_canonicalized_with_no_project_selected` | COMPLIANT (suite green); "proyecto cambiado" bail now unreachable in production, kept as inert MUST (declared) |
| chat-query MODIFIED e2e-flujo-chat-completo-analyst | analyst pregunta… | `analyst-flow.spec.ts` | NOT RUN (e2e); typecheck:e2e clean |
| frontend-app-shell ADDED la-barra-superior-…-no-nombra-una-coleccion | sin rótulo | `test_project_assistant_top_bar_renders_no_collection_label` (AppTopBarClient.test.tsx:183) | COMPLIANT (passed) |
| frontend-app-shell MODIFIED el-chat-tiene-un-solo-scroller | 4 scenarios | Playwright `chat-single-scroller.spec.ts` (NOT RUN); vitest `test_chat_panel_scrolls_its_transcript_without_scroll_into_view`, `test_chat_panel_does_not_announce_the_adoption_after_unmount`, `test_project_assistant_panel_content_starts_at_the_top_when_it_overflows` | vitest COMPLIANT; e2e NOT RUN |
| drive-sync-event-log MODIFIED en-la-bitacora-el-selector-… | 5 scenarios | `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder` + 5 existing | COMPLIANT (passed) |
| frontend-design-system MODIFIED no-hardcoded-color-literals | 2 scenarios | `test_no_hardcoded_color_literals_remain` + preexisting suites | COMPLIANT (passed) |
| frontend-e2e MODIFIED flujo-oidc-completo-analyst | 3 scenarios | Playwright | NOT RUN (e2e) |
| chat-query REMOVED selector-de-coleccion-… | — | component + test deleted; no production reference remains (grep: only comments) | OK |

## Tasks
2.x/1.x/0.x checked and match code. Unchecked 3.2 (full suite — executed here), 3.3 (citations red until
archive), 3.4 (e2e not run) are gate tasks owned by verify/archive, not implementation.

## Findings

- **WARNING W1** — Full suite exit 1 by a worker-start timeout on `ConfidenceBadge.test.tsx` (infra, file
  untouched; isolated rerun 13/13). No single green full run exists; CI is the authoritative one.
- **WARNING W2** — G3 red by design (8 citations); archive MUST apply the REMOVED block before push.
- **WARNING W3** — E2E not executed: 4 edited specs (`analyst-flow`, `chat-single-scroller`,
  `conversation-rename`, `viewer-flow`) + `mock-backend.ts` verified only by `typecheck:e2e`.
- **WARNING W4** — Work is on `dev`, not on `feat/rebrand-tekiio-ui` as the brief stated; branch before commit.
- **SUGGESTION S1** — Stale comment `components/organisms/ChatPanel.tsx:263` still argues from "a
  `CollectionSelector` switch RE-RENDERS this panel"; also `tests/unit/app/sources-page.test.tsx:8,16` and
  `tests/unit/components/SourcesFilterBar.test.tsx:6` describe `CollectionSelector` as existing/reused.
- **SUGGESTION S2** — The MUST NOT "call `GET /collections` for the chat" has no direct assertion
  (e.g. `useCollections` not called); covered only indirectly by the no-names-on-screen check.
- **SUGGESTION S3** — Mutation evidence comes from apply (4 mutants killed); not re-run against the final tree.
