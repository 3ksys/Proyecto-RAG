# Verification Report — fragmentos-en-panel-de-fuentes

**Change**: `fragmentos-en-panel-de-fuentes` · **Lane**: Medio (no proposal/design; `exploration.md` + `specs/` carry the design)
**Branch / HEAD**: `feat/fragmentos-en-panel-de-fuentes` @ `a7ca242` · **Mode**: hybrid · **Strict TDD**: active
**Verdict**: **PASS WITH WARNINGS** — 0 CRITICAL, 2 WARNING, 4 SUGGESTION

Design coherence: skipped (no `design.md`, Medio lane by policy); checked against `exploration.md` and the orchestrator resolutions in `tasks.md` instead.

## 1. Completeness

| Area | Count | State |
|---|---|---|
| Requirements (5 deltas) | 11 (rag-graph 2, query-answering 1, chat-query 3, support-agent-answer-experience 4, frontend-e2e 1) | all implemented |
| Scenarios | 43 (rag-graph 11, query-answering 5, chat-query 12, support-agent 12, frontend-e2e 3) | all with a resolving, passing verifier |
| Tasks 1.1-1.19 (cluster 1) | 19 | evidence in code + commits (section 6) |
| Tasks 2.1-2.7 (gates/review/mutation) | 7 | measured at `2d52e02`, re-checked at `a7ca242` |
| Tasks 3.1-3.3 (archive cleanup) | 3 | open by design, archive phase |

Checkboxes in `tasks.md` are intentionally unticked; the orchestrator ticks from section 6.

## 2. Runtime evidence

### Measured at 2d52e02 (cited, not re-run)
- Backend full suite: 3356 passed, 1 pre-existing skip, 222/222 files, `KB_REQUIRE_INTEGRATION=1`.
- Frontend full suite: 202/202 files, 2141 passed. Playwright: 33/33.
- Static gates (ruff check, ruff format --check, mypy, lint-imports, npm lint/typecheck/typecheck:e2e) and `task ci:validate`: green.
- Mutation: backend 11/11 killed; frontend 22/24 killed, survivors M11 (`break-words`) and M23 (pill passes the click event as a group).

### Re-run at a7ca242 (this phase)
`git diff --stat 2d52e02..HEAD` = 2 test files, +5/-0 (`MessageBubble.test.tsx` +4, `SourceGroupList.test.tsx` +1), all added `expect` lines. No production, config or spec bytes changed, so the backend suite, Playwright and the other 200 frontend files exercise byte-identical code and tests; only the two touched files and the static gates can change outcome. A full rerun would cost 45+ min for zero new signal.

| Command (cwd) | rc | Result | output sha256[:16] |
|---|---|---|---|
| `npx vitest run tests/unit/SourceGroupList.test.tsx tests/unit/MessageBubble.test.tsx --reporter=verbose` (apps/frontend, uppercase drive confirmed via `process.cwd()`) | 0 | Test Files 2 passed (2), Tests 33 passed (33); 2 requested / 2 reported (17 + 16 tests) | `109ea23664a27fa7` |
| `npm run lint` | 0 | No ESLint warnings or errors | `59a7518a7a217b46` |
| `npm run typecheck` (`tsc --noEmit`) | 0 | clean | `dc712054c04bbfe4` |
| `task ci:validate` (repo root) | 0 | metrics health OK; spec citations 1698 typed, 42 unresolved, no new unresolved citation | `696b098f32b344a0` |

M11/M23 closure: `a7ca242` adds `toHaveClass("break-words")` in `test_source_group_lists_each_fragment_text_clamped_to_three_lines` and `toHaveBeenCalledWith()` after both pill clicks; the commit records both mutants dying by assertion with the original green (33/33), consistent with the 33/33 re-run here.

## 3. Spec compliance matrix

Every verifier citation (48 distinct names; search covers `it`, `it.each`, `test`, `test.skip/fixme`) resolves to a live test.

| Delta | Requirement | Verifiers (file:line) | Status |
|---|---|---|---|
| rag-graph | ragstate-typeddict (21 fields, exact) | `tests/unit/rag/test_rag_state.py:40,49`; set equality + empty `__required_keys__` | COMPLIANT |
| rag-graph | generator-grounding (text = what the model saw; 3 keys, no ids) | `test_generator_node.py:112,137,159,189,224,268,294`; :189 byte equality and presence in the captured user message incl. a >1,000-char chunk; :224 exact key set, no id substring | COMPLIANT |
| query-answering | las-citas-transportan-el-texto | `test_query_router_conversation.py:351` (response + inserted turn); integration `test_query_persists_turn.py:2944,2987,3031` (verbatim jsonb round trip incl. long fixture; no internal ids from real `chunks` rows; legacy row reads back without `text`); hidden-turn pins `test_conversation_repository_port.py:879`, `test_conversation_endpoints.py:3145`, `test_conversation_sharing.py:2097` | COMPLIANT (see W-1) |
| chat-query | query-source-transporta-el-texto-opcional | `citation-helpers.test.ts:152,168`; `types/api.ts:120` `text?: string`; tsc rc 0; `groupSources` spreads the source | COMPLIANT |
| chat-query | render-answer-y-sources-como-citaciones | `MessageBubble.test.tsx:32,250,324`; `SourceGroupList.test.tsx:51-52`; `ChatPanel.test.tsx:2652`; `MessageBubble-markdown.test.tsx:28-114` | COMPLIANT |
| chat-query | e2e-flujo-chat-completo-analyst | `analyst-flow.spec.ts:31` (fragment text visible, `1 fragmento`, link count 0, no `href*=` match) | COMPLIANT |
| support-agent | el-panel-muestra-el-texto-de-cada-fragmento | `SourceGroupList.test.tsx:182,201,227,250,264,274` | COMPLIANT |
| support-agent | la-cita-inline-abre-el-panel-en-su-grupo | `ChatPanel.test.tsx:2613,2635` (`scrollIntoView` context is group 2, focus inside, tabIndex -1, fetch not called; Escape returns focus to the chip) | COMPLIANT |
| support-agent | source-drawer-card rest / hover-focus | `SourceGroupList.test.tsx:107,127` (focus on inner "Ver más", card unfocused, tabIndex < 0) | COMPLIANT |
| support-agent | panel-de-fuentes-contrato-visual | `SourcesDrawer.test.tsx:93,111,135` (no `a`, `[href]`, `[target]` or `svg` per item; zero links) | COMPLIANT |
| frontend-e2e | flujo-oidc-completo-analyst | `analyst-flow.spec.ts:31,112,263`; fixture `mock-backend.ts:69` carries `text` | COMPLIANT |

Orchestrator resolutions checked in code: chip is a `button type="button"` with `aria-label="Ver fragmento {n} en Fuentes"` calling `onOpen(n)` (`MessageBubble.tsx:96-100`), inert span without panel; toggle on every fragment with `aria-expanded`/`aria-controls` (`SourceGroupList.tsx:88-89`); no `dangerouslySetInnerHTML` or `ExternalLink` usage (docstring mentions only); generator `text` is the same `c.text` placed in the prompt (`generator.py:82,102`).

## 4. Strict TDD compliance
apply-progress (Engram #3031) has a per-unit RED/GREEN table: B1, T1, S1, C1, D1 with observed RED for the right reason; B2 born green by design (opaque jsonb), RED supplied by mutation in 2.4; E1 modified against landed code (declared). Correction WUs 1-3 have mutant RED with sha256-verified `cp` reverts; WU4a test-first RED (8/10). Layers: unit (generator, RAGState, router, citation helpers), integration (testcontainers Postgres, 3 new), component/jsdom (SourceGroupList, MessageBubble, SourcesDrawer, ChatPanel), E2E (Playwright analyst-flow). 7/7 units carry TDD evidence.

## 5. Frozen review ledger
As supplied by the orchestrator: RISK empty, RESILIENCE empty; RELIABILITY-001/002/003 and READABILITY-001/002/003 (WARNING/SUGGESTION, `info`) fixed; scoped validator approve. All fix commits are ancestors of HEAD (`git merge-base --is-ancestor`): `e583853` (truncation: >1,000-char fixtures in unit + integration), `d9ce6a9` (empty string is not legacy: `SourceGroupList.test.tsx:264`), `8eb207b` (RAGState contract test + delta reconciled to 21 fields), `a4bb4b5` (cite segment drops `sourceUrl`), `b095841` (citation prose), `fb93818` (renames `test_groups_only_read_source_url_and_chunk_index` to `test_group_title_is_the_source_url_basename`), `2d52e02` (comments). See W-2.

## 6. Task to evidence
| Task | Evidence |
|---|---|
| 1.1 | `0c1eb14`; `test_generator_node.py:112` (equality with `text`), `:159` (3 chunks, keys, order) |
| 1.2 | `0c1eb14` (+`e583853` long fixture); `test_generator_node.py:189,224` |
| 1.3 | `0c1eb14`; `generator.py:98-102`; `rag/state.py` comment |
| 1.4 | `a450e51`; `test_query_router_conversation.py:351` |
| 1.5 | `a450e51` (+`e583853`); `test_query_persists_turn.py:2944,2987,3031` |
| 1.6 | `a450e51`; pins unchanged and green in the full suite |
| 1.7 | `816de91`; `citation-helpers.test.ts:152,168` |
| 1.8 | `816de91`; `types/api.ts:120`, `lib/citations.ts` spread; tsc rc 0 |
| 1.9 | `efa68fc` (+`d9ce6a9`, `a7ca242`); `SourceGroupList.test.tsx:51-52,182-280` |
| 1.10 | `efa68fc`; `SourceGroupList.test.tsx:127` |
| 1.11 | `efa68fc`; `MessageBubble.test.tsx:32` |
| 1.12 | `efa68fc`; `SourceGroupList.tsx` (div card, clamp, toggle, `LEGACY_FRAGMENT_COPY`) |
| 1.13 | `7caec30`; `MessageBubble.test.tsx:250,324` |
| 1.14 | `7caec30` (+`5e55d63`, `a4bb4b5`); `MessageBubble.tsx:96-100` |
| 1.15 | `5e55d63`; `SourcesDrawer.test.tsx:93,111,135` |
| 1.16 | `5e55d63`; `ChatPanel.test.tsx:2613,2635,2652` |
| 1.17 | `5e55d63`; `SourcesDrawer.tsx:63-89` (`focusGroup`), `ChatPanel.tsx:1262` |
| 1.18 | `db4df91`; `mock-backend.ts:69`, inline fixture in `analyst-flow.spec.ts` |
| 1.19 | `db4df91`; `analyst-flow.spec.ts` link count 0 + text + `1 fragmento` |
| 2.1 | static gates green at `2d52e02`; lint/typecheck rc 0 at `a7ca242` |
| 2.2 | full suites at `2d52e02` (3356 + 1 skip, 222/222 files; 2141 in 202/202 files; Playwright 33/33) |
| 2.3 | 4R before mutation; ledger in section 5 |
| 2.4 | backend mutation 11/11 killed at `2d52e02` |
| 2.5 | frontend mutation 22/24 at `2d52e02`, remaining 2 closed in `a7ca242` |
| 2.6 | apply-progress: per-round backup, sha256 before/after, death by assertion |
| 2.7 | `task ci:validate` rc 0 at `a7ca242`; conventional Spanish commits, no attribution |
| 3.1-3.3 | OPEN (archive), see section 7 |

## 7. Dangling-MUST sweep (main openspec/specs)
Normative text naming the link, the frozen pair, or the link icon, and its coverage:
- `chat-query:378,381,418,422,428,433`: inside `render-answer-y-sources-como-citaciones`, MODIFIED by the delta. Covered.
- `chat-query:666,683`: `e2e-flujo-chat-completo-analyst`, MODIFIED. Covered.
- `rag-graph:84,395,410,429`: `ragstate-typeddict` and `generator-grounding`, MODIFIED. Covered.
- `support-agent-answer-experience:304-305` (link icon): MODIFIED. Covered.
- `frontend-e2e:215-216,233` (link or quoted text with chunk_index): `flujo-oidc-completo-analyst`, MODIFIED. Covered.
- `query-answering:117-118,698`, `chat-query:146-147,174`: "at least source_url and chunk_index", compatible with `text`; no delta needed (declared in the deltas).
- `frontend-auth:813` (`QuerySource` with index signature): compatible; code names `text?`.
- No spec requires `sources` to have exactly two keys; no other `target="_blank"` requirement on sources or chips.
- `chat-query:814-845` (`e2e-regression-gate-against-pre-change-control`) mentions a `SourceCitation` link as history of a one-time process gate; it does not require a link. Not dangling.

Non-normative stale prose confirmed for tasks 3.x: `chat-query/spec.md:113-115` ("tarjeta enlazada de fuente"); `frontend-e2e/spec.md:90` (fixture "con source_url y chunk_index") and `:493-499` ("no inventa campos adicionales").

## 8. Issues

**CRITICAL**: none.

**WARNING**
- **W-1 Share-copy clause has no dedicated test.** `query-answering` requires the shared copy to return `sources` identical; no scenario or test asserts `text` survives a share. The repository copies the jsonb column verbatim (`conversation_repository.py:901` SELECT, `:956` INSERT), so the risk is low, but the clause is untested. It is requirement prose, not a scenario, hence not CRITICAL.
- **W-2 No native review artifacts.** No `reviews/*` in the change folder, no `sdd/fragmentos-en-panel-de-fuentes/review/*` Engram topic, no CAS lineage. Ledger state here comes from the orchestrator brief, checked against commits in HEAD. No receipt can be validated at commit/PR (consistent with the known genesis-only chains in this repo).

**SUGGESTION (archive cleanup)**
- **S-1** 21 "a crear" markers now resolve to existing tests; drop them on archive: rag-graph:172,180; query-answering:44,51,58,65; chat-query:35,42,127,143; support-agent-answer-experience:38,46,53,62,70,86,93,149,156,163; frontend-e2e:76 (`admin_ve_control_alta_source`, `analyst-flow.spec.ts:263`).
- **S-2** The chat-query scenario "cada fuente deduplicada ... que no es enlace" cites `SourceGroupList.test.tsx`, but its GIVEN renders `MessageBubble`; the actual verifier is `test_message_bubble_renders_one_citation_per_source` (`MessageBubble.test.tsx:32`). Cite it by name.
- **S-3** `test_sources_drawer_title_uses_headline_sm_display` asserts `text-headline-sm` but not the display family by name; fine if the token carries the family.
- **S-4** Base `rag-graph/spec.md` still uses `project_id` in other requirements' scenarios (~168, ~177); out of this delta's scope (noted in apply-progress).

## 9. Cost
Verify at medium effort: 2 targeted vitest files + lint + typecheck + ci:validate; no full rerun (justified in section 2).
