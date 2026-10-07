# Verification Report — citas-con-parentesis

Lane: Chico. Mode: hybrid (openspec + Engram). Strict TDD: active. Verified against HEAD `0772737c`
(code identical to `134d429a`; later commit is docs only). Independent final verification: no review,
correction, refuter or mutation was started.

**Verdict: PASS WITH PENDING** — 0 CRITICAL, 2 WARNING, 2 SUGGESTION. Pending: task 2.7 (verify done here;
archive left) and cluster 3 (manual dev checks, expected open).

## Completeness

| Area | State |
|---|---|
| Cluster 1 (1.1-1.7) | ticked; TDD evidence in Engram `sdd/citas-con-parentesis/apply-progress` (RED rc=1 by assertion per unit) |
| 2.1-2.4 gates/suites | ticked |
| 2.5 review | ticked; 1 lens reliability, RELIABILITY-001 WARNING fixed in `134d429a` with observed RED |
| 2.6 mutation | ticked; 7/7 killed against `134d429a`, 0 equivalent |
| 2.7 | open (this verify + archive) |
| 3.1, 3.2 | open by design (post-deploy, dev) |

## Spec compliance

2 requirements, 18 scenarios (chat-query ADDED: 1 req / 8 scenarios; rag-graph MODIFIED: 1 req / 10 scenarios).
All 19 cited test names resolve in code (grep covering `def`, `it`, `it.each`, `test`, `test.each`):

- Backend, `apps/backend/tests/unit/rag/test_generator_node.py`: all 10 rag-graph verifiers, including
  `test_system_prompt_states_the_exact_citation_marker_the_frontend_parses` and
  `test_context_labels_each_chunk_with_the_literal_citation_marker`.
- Frontend, `apps/frontend/tests/unit/render-answer-citations.test.ts`: `test_parses_the_exact_marker_the_generator_is_told_to_emit`,
  `test_parenthesized_marker_that_resolves_becomes_a_cite` (`it.each`, 3 rows), `test_unresolved_parenthesized_marker_stays_as_plain_text`,
  `test_empty_marker_value_never_resolves` (`it.each`, 3 rows), `test_exact_title_match_beats_an_earlier_substring_match` (`it.each`, 2 rows),
  `test_parenthesized_marker_with_balanced_parentheses_in_the_name`, `test_unmatched_marker_dropped`,
  `test_source_url_variant_matched`, `test_spaces_tolerant_marker`.
- `apps/frontend/tests/unit/MessageBubble-citations.test.tsx`: `test_persisted_answer_with_parenthesized_source_renders_a_chip`.

All verifier files ran and passed in the current full suites (below). Every scenario: COMPLIANT.

## Runtime evidence (current)

| Check | Command | Result |
|---|---|---|
| Backend src after apply suite | `git diff --stat 7fb1216b..HEAD -- apps/backend/src` | empty: backend production code unchanged since apply's backend suite, so `tests/unit` was not rerun |
| Backend ceiling files | orchestrator run (`test_xlsx/json_memory_ceiling`, `test_json_time_ceiling`) | `16 passed in 1206.03s (0:20:06)`, `rc=0` |
| Frontend full suite | `npm run test:coverage`, cwd `C:/Users/...` (uppercase), run after ceiling finished | rc=0; Test Files **202 passed (202)**, 202 on disk; Tests 2157 passed / 2 skipped (2159); 667.9 s |
| Frontend coverage | same | All files: stmts 93.93, branch 88.72, funcs 93.73, lines 95.4 (gate 80); `lib/citations.ts` 98.33 / 95.83 / 100 / 98.18 |
| Backend ruff check / format --check | `uv run ruff check .`, `uv run ruff format --check .` | rc=0 / rc=0 (477 files formatted) |
| Backend mypy | `uv run mypy src` | rc=0, 212 files |
| lint-imports | `uv run lint-imports` | rc=0, 3 kept, 0 broken |
| Frontend lint / typecheck / typecheck:e2e | `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e` | rc=0 each |
| `task ci:validate` | — | rc=0; typed citations 1753, unresolved 41, no new unresolved |

## Ledger judgment (`reviews/ledger.md`)

Single row RELIABILITY-001 (WARNING, info) has outcome `fixed (134d429a)`. Fix delta `7fb1216b..134d429a`
touches only `resolveSourceIndex` in `apps/frontend/lib/citations.ts` (docstring + loop restructured into one
pass per rule over all groups) plus its test and the delta spec. The skip reasoning holds in substance: the
observed RED (2 rows, expected n 2, received n 1) proves the new test discriminates, and M7 reverts exactly
the changed lines and is killed in both rows. The empty-X guard sits before the loop and is unchanged (M5
still kills all 3 rows). No fix-caused defect found on the touched lines; full suite green.

## Issues

**WARNING**
- W1: the scoped fix-delta validator required by the review contract after a correction was not run. Substance
  covered (above), but it is a process deviation and is recorded as such.
- W2: no native review receipt exists (mirror ledger only; repo lineages never advance past genesis). Pre-PR
  receipt validation cannot pass; user-owned decision at PR time.

**SUGGESTION**
- S1: 9 "a crear" markers remain on tests that now exist (chat-query: 7; rag-graph: 2). Clean at archive.
- S2: main spec `openspec/specs/rag-graph/spec.md` still carries the old prompt text; replaced by the MODIFIED
  delta at archive.
