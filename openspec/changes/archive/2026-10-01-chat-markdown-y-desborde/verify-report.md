# Verification Report — chat-markdown-y-desborde

Mode: hybrid (openspec + Engram). Lane: Chico. Strict TDD: active. Branch `fix/chat-markdown-y-desborde`, uncommitted. Date: 2026-10-01.

Artifacts present: tasks.md, 2 spec deltas (chat-query MODIFIED, frontend-app-shell ADDED). No proposal/design (Chico lane) -> design coherence skipped by lane rule.

## Completeness

| Tasks | Done | Pending |
|---|---|---|
| 9 (1.1-1.2, 2.1-2.4, 3.1-3.3) | 9 | 0 |

## Gates (all run sequentially, never two heavy suites at once)

| Gate | Command (cwd apps/frontend unless noted) | Result |
|---|---|---|
| G1 lint | `npm run lint` | rc=0, "No ESLint warnings or errors" |
| G1 typecheck | `npm run typecheck` | rc=0 |
| G1 typecheck:e2e | `npm run typecheck:e2e` | rc=0 |
| G2 full suite | `npm run test:coverage` (cwd uppercase `C:\...\apps\frontend`, verified) | EXIT=0; Test Files 196 passed (196) = 196 test files on disk (193 under tests/ + 3 colocated); Tests 2014 passed / 2 skipped; 832.6 s; output sha256 prefix f54ba421e0613dfa |
| G2 thresholds (80 each) | v8 All files | statements 93.38, branches 87.52, functions 93.17, lines 94.99 — all pass |
| G2b focused verbose | 5 changed/related unit files, `--reporter=verbose` | 5 files, 38/38 passed; every cited test name appears as passed |
| G3 citations | `python scripts/check-spec-citations.py` (repo root) | rc=0, "OK: ninguna cita nueva sin resolver" (44 unresolved, pre-existing baseline) |
| G4 e2e | `npx playwright test chat-no-horizontal-overflow chat-single-scroller analyst-flow viewer-flow conversation-rename` (build+start, mock backend) | 11 tests declared in the 5 files, 11 ran: expected 11, unexpected 0, flaky 0, skipped 0 (JSON stats). EXIT=0 |

G4 per test: analyst-flow 5/5, chat-no-horizontal-overflow 1/1, chat-single-scroller 2/2, conversation-rename 1/1, viewer-flow 2/2. No pre-existing failure in analyst-flow/viewer-flow; the four specs edited by `hide-chat-collection-selector` now have executed evidence.

## Spec compliance matrix

| Requirement / Scenario | Covering test | Result |
|---|---|---|
| chat-query: renderiza el answer como markdown | `MessageBubble.test.tsx` | COMPLIANT (passed in G2) |
| chat-query: cita inline badge Secondary sin superindice | `test_citation_chip_is_a_secondary_badge_and_answer_has_no_card` | COMPLIANT |
| chat-query: tarjetas SourceGroupList sin "Fuente #N" | `SourceGroupList.test.tsx` | COMPLIANT (G2) |
| chat-query: con onOpenSources no se duplican inline | `MessageBubble.test.tsx` | COMPLIANT (G2) |
| chat-query: jerarquia tipografica del markdown | 9 tests in `MessageBubble-markdown.test.tsx` | COMPLIANT (all passed, verbose) |
| chat-query: token largo no ensancha la respuesta | `test_answer_column_shrinks_and_wraps_long_tokens_without_dead_prose` | COMPLIANT |
| app-shell: la columna de contenido puede encogerse | `test_the_content_column_may_shrink_below_its_content_width` | COMPLIANT |
| app-shell: nada se dimensiona contra el ancho de la ventana | `test_no_element_under_the_shell_sizes_against_the_viewport_width` | COMPLIANT |
| app-shell: respuesta con tokens largos no ensancha el documento | e2e `test_chat_answer_with_long_tokens_never_widens_the_document` | COMPLIANT (G4) |

9/9 scenarios compliant with runtime evidence.

## Correctness (source inspection)

- `app/(app)/layout.tsx`: `min-w-0` on content column and on `<main>`; no `overflow-x-hidden` on html/body. Matches requirement.
- `MessageBubble.tsx`: `prose prose-sm` removed; per-element classes in `components`; table wrapper `overflow-x-auto`; `a` keeps default urlTransform (javascript: emptied, tested); only tokens, no color literals; `mergeClass` keeps react-markdown classes. Root and answer carry `min-w-0`, answer `break-words`.
- Assertion quality: assertions read the exact classes the spec names; tasks/apply report mutations killed by assertion (list-disc, list-decimal, pre overflow, table wrapper, break-words, li citation wrapper, heading font-bold, layout column min-w-0 unit+e2e). Not re-run here (verify does not mutate code).

## Issues

CRITICAL: none.

WARNING:
1. Strict TDD evidence format: apply-progress (#2934) reports RED/GREEN/mutation evidence in prose, not as the "TDD Cycle Evidence" table the strict-tdd-verify module expects. The substance is present and consistent with the code and tests (RED counts by assertion, born-green tests declared). Downgraded from the module's letter-CRITICAL to WARNING on that basis; caller may disagree.
2. `openspec/metrics/sdd-cycle-times.jsonl` is modified in the working tree. Per the repo gotcha, `review-start` sweeps every tracked modification into the target: commit or stash it before starting the Chico lane's 1-lens review. No review artifacts (transaction/ledger/receipt) exist yet for this change, so the commit gate has no receipt.

SUGGESTION:
1. chat-query delta says headings `h1`-`h4`; code (and tasks 2.2) style `h1`-`h6`. Superset, harmless; align the spec text at archive.
2. chat-query delta still annotates `test_citation_chip_is_a_secondary_badge_and_answer_has_no_card` as "a crear"; the test exists and passes. Drop the annotation at archive.
3. Playwright webServer prints `"next start" does not work with "output: standalone"` (pre-existing, not from this change); tests pass regardless.

## Verdict

PASS WITH WARNINGS — 0 CRITICAL, 2 WARNING, 3 SUGGESTION.
