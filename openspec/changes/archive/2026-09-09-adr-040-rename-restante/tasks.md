# Tasks: ADR-040 rename restante (projects → collections, restante)

## Contradictions found vs brief (say loud, before work)

1. Brief says only 2 requirement IDs encode the old word. Specs found a **third**:
   `api-endpoints §proyecto-invisible-retorna-403` (body already says "colección", ID still Spanish
   "proyecto"). Treated as rename, same as the two named.
2. `queue-arq` spec text says the ARQ payload key is singular `project_id: str`; the real code
   (`ingest.py:52,163`) uses plural `project_ids: list[str]`. Pre-existing spec/code drift,
   unrelated to this rename — **not fixed here**, flagged for a separate delta decision.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | 1800–3000+ (652 occurrences / 69 files + ~290 test re-points) |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | PR1 → PR2 → PR3 → PR4 |
| Delivery strategy | ask-on-risk (default, not specified) |
| Chain strategy | stacked-to-main (proposed — confirm before apply) |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: stacked-to-main
400-line budget risk: High

### Suggested Work Units (batches, single-writer, sequential)

| Unit batch | Goal | PR | Focused test | Runtime harness | Rollback |
|---|---|---|---|---|---|
| A (4u) | Internal Python rename, zero wire (`source_repository.py`, `source_naming.py`, `chunk_repository.py`, `ports/source_repository_port.py`) | PR1 | `pytest tests/ -k "source_repository or chunk_repository"` | N/A — no DB/wire touch | revert file set, no callers changed |
| B (4u) | MIXED files: `conversation_repository.py`, `ports/conversation_repository_port.py`, `domain/entities/conversation.py`, `api/schemas/conversations.py`+`main.py` (collection-sense only, `Conversation.project_id` untouched) | PR2 | `pytest tests/ -k conversation_repository` + hazard-2 characterization test | Docker up, integration DB test for `GET /conversations?project_id=` | revert file set |
| C1 (5u) | Backend wire: rbac resolver+hazard fix, 6 route decls, wire fields, spec RENAMED IDs, 75 test re-points | PR3a | `pytest tests/ -k "rbac or sources or documents or validate or conversations"` (ordered file list, not piped) | Docker up | atomic — PR3 only reverts whole |
| C2 (4u) | Frontend wire: CollectionSelector/store/sessionStorage key, 6 API hooks+query keys, e2e mock-backend.ts, test re-points (218 titles, 11 URL asserts, 5 vacuous guards restated) | PR3b | `vitest run` (not concurrent w/ backend) | Playwright e2e once | atomic with C1 — same PR |
| D (4u) | Cleanup: 12 docstrings, non-normative prose, optional test renames, ARQ payload-key regression guard | PR4 | `pytest tests/ -k arq_payload` | N/A | trivially revertible |

## Phase 1 (PR1) — Internal identifiers, no wire (deployable: YES, zero behavior change) — DONE 2026-09-08

- [x] 1.1 `source_repository.py`, `source_naming.py`: renamed `project_id` parameters/prose to `collection_id` (positional callers in `api/routers/sources.py` unaffected). No `Project*` classes existed here — plain `str` params only.
- [x] 1.2 `chunk_repository.py`: verified — SQL already uses `collection_id`; the file has **zero** `project_id`-named method parameters (only `chunk.project_id.value`, a Chunk entity attribute out of PR1's scope). No edit needed; header docstring remains accurate as-is.
- [x] 1.3 `ports/source_repository_port.py`: renamed the `project_id` parameters of `soft_delete`, `find_active_by_name`, `repoint_manual_payload` to `collection_id`, plus docstring prose. **Correction vs brief**: no `ProjectId`/`ProjectInfo` classes exist in this file — it only ever used bare `str`. The `ProjectId` value object (`domain/value_objects/ids.py:32`) is untouched, per the brief's option (a): deferred to PR3, where its other ~26 call sites already change.
- [x] 1.4 Targeted tests green (30 passed, incl. integration via Docker/testcontainers). `ruff check`, `ruff format --check`, `mypy src` (180 files), `lint-imports` (3/3 contracts kept) all clean.

## Phase 2 (PR2) — MIXED files (deployable: YES) — DONE 2026-09-08

- [x] 2.1 RED: new characterization test
  `test_list_by_personal_project_id_filters_the_personal_axis_not_the_collection_one`
  (`tests/integration/test_conversation_endpoints.py`), pinning that
  `GET /conversations?project_id=<personal>` filters by the **personal** column,
  never the legacy `collection_id` one. Proved RED for the exact hazard by
  temporarily changing `_LIST_CONVERSATIONS_SQL`'s filter from `c.project_id` to
  `c.collection_id` (`cp`-backed, sha256-verified revert): failed with
  `assert '<id>' in []` — HTTP 200, empty list, exactly the silent failure mode
  described. Reverted, re-ran GREEN (1 passed).
- [x] 2.2/2.3 **Correction vs this task's own text, found during apply**:
  `conversation_repository.py`, `ports/conversation_repository_port.py` and
  `api/schemas/conversations.py` needed **zero** code changes — grepped every
  `project_id`/`collection_id` occurrence in all three files and every one is
  already correctly named (the collection-sense bind in `_INSERT_CONVERSATION_SQL`,
  `_INSERT_SHARED_CONVERSATION_SQL`, `_FIND_OWN_FOR_SHARE_SQL` and
  `ConversationShareSource.collection_id` were already renamed to `collection_id`
  by prior, already-merged commits — `e137164`, `3bb7d1d`, `84623f5` — predating
  this branch). `api/main.py` needed one prose fix: the comment above
  `conversations.router`'s `include_router` claimed the five routes are nested
  under `/projects/{project_id}`; they are flat (A3) — rewritten to say so and
  point at `routers/conversations.py`'s own docblock instead of duplicating it.
- [x] 2.4 Ran the new test green post-revert; grepped `Conversation.project_id`
  (`domain/entities/conversation.py:94`) and `ConversationSummaryOut.project_id`
  (`api/schemas/conversations.py:110`) — both unchanged, confirmed by inspection.
  **`Conversation.project_id` (the collection-sense entity field) was deliberately
  NOT renamed in this batch, contradicting the apply brief's explicit "this DOES
  change" instruction** — see apply-progress note for the full contradiction and
  why tasks.md's original "DO NOT RENAME" was kept: renaming it ripples into
  `api/routers/query.py:328` (`Conversation(project_id=...)`, a file outside
  PR2's declared scope and outside `api/routers/` boundary per the brief) plus at
  least 4 test files (`test_conversation_entity.py`,
  `test_conversation_repository_port.py`, `test_conversation_persistence_rls.py`,
  `test_collections_rename_downgrade_guard.py`), none of which are batch B's 5
  files. Deferred to PR3 alongside the `ProjectId` value object.

## Phase 3 (PR3a, backend wire — deployable only as whole PR3) — DONE 2026-09-08

- [x] 3.1 RED: `test_collection_id_resolver_key_does_not_collide_with_personal_project_routes` + hypothetical-route regression test (rbac-authorization hazard #1). Both added to `tests/unit/test_require_dependency.py`. RED reproduced by surgically reverting `rbac.py`'s resolver read key back to `"project_id"` (not a full file revert — that collided with `ProjectId`→`CollectionId` already renamed elsewhere and produced a confounding `ImportError` instead of a clean assertion failure): `AssertionError: ... got 'f57619fb-...' ` / `assert 200 == 403`. GREEN after restoring (byte-for-byte, sha256-verified before and after).
- [x] 3.2 `api/dependencies/rbac.py`: renamed `_resolve_project_id`→`_resolve_collection_id`, reads `collection_id` path key + body key. `str(ProjectId(...))`→`str(CollectionId(...))` (task 3.9).
- [x] 3.3 Renamed 6 route decls: `projects.py` (`/projects`→`/collections`, handler `list_projects`→`list_collections`, model `ProjectInfo`→`CollectionInfo`, OpenAPI tag `"projects"`→`"collections"` — brief's parenthetical read as instruction, not just identification, since "Decision 5" is what this task resolves), `sources.py:119,388,492,583,1109` → `/collections/{collection_id}/...`.
- [x] 3.4 Wire fields: **contradiction vs brief** — the actual class names are `GenerateRequest`/`ValidateRequest`, not `GenerateDocumentRequest`/`ValidateTestCaseRequest`. `GenerateRequest.project_id`→`collection_id`, `ValidateRequest.project_id`→`collection_id` (`api/schemas/generate.py`, `api/schemas/validate.py`); routers updated (`body.collection_id`); the OTel span attribute name `"project.id"` in `validate.py` is a SEPARATE, already-decided-elsewhere convention and was deliberately NOT renamed (only its value's source moved from `body.project_id` to `body.collection_id`).
- [x] 3.5 Live specs: applied RENAMED IDs `post-projects-sources→post-collections-sources`, `proyecto-invisible-retorna-403→coleccion-invisible-retorna-403` (`openspec/specs/api-endpoints/spec.md`), `verificacion-de-membresia-al-proyecto→verificacion-de-membresia-a-la-coleccion` (`openspec/specs/rbac-authorization/spec.md`), plus the internal cross-reference in `openspec/specs/conversation-endpoints/spec.md:616`. Scope kept NARROW per the task's own wording ("apply the RENAMED requirement IDs") — historical provenance tables and "Modificado por/Metadatos heredados" changelog blocks pointing at ARCHIVED changes were left untouched (they describe what a past, immutable delta said, not the live contract), matching how the pre-existing provenance table in `api-endpoints/spec.md` already treats archived references.
- [x] 3.6 NEW guard: `test_personal_projects_do_not_live_under_the_collection_namespace` — **contradiction vs the api-endpoints delta's own claim ("no existía antes... ningún `def` con ese nombre")**: it already existed in `tests/unit/test_personal_projects_endpoint.py`, checking the OLD `/projects` prefix. Left unrenamed it would have gone silently VACUOUS after 3.3 (querying for routes starting with `/projects` would return an empty list post-rename, and the negative-direction loop would iterate zero times and pass for free). Rewrote it against `/collections`, added the missing non-vacuity assertion (`assert collection_routes`), and documented why in the test's own docstring.
- [x] 3.7 Re-pointed the backend tests referencing `/projects/{project_id}/...` route literals across ~26 files (broader than the estimated 19 — grep-verified, see report). Rewrote (not renamed) the two vacuous guards: `test_no_conversation_route_remains_under_the_projects_prefix`→`test_no_conversation_route_remains_under_the_collections_prefix` (`test_conversations_endpoint.py`) and `test_the_nested_conversation_routes_are_gone`→`test_no_conversation_route_is_nested_under_collections` (`test_conversation_endpoints.py`, integration) — new body driving `/collections/...` plus a second positive control proving the collection prefix itself is alive. Also found and fixed two LATENT vacuous/broken assertions the mechanical rename would have exposed: `test_conversation_routes_carry_no_collection_segment` checked only `"{project_id}" not in template` (now checks both spellings) and `test_get_sources_guardrail_requires_project_id_in_path`→`..._requires_collection_id_in_path` asserted a literal (`"{project_id}" in path`) that the rename made permanently false — renamed and fixed, not just left to fail.
- [x] 3.8 ARQ/IdP exemptions: confirmed zero `collection_id`/`collection_ids` in `infrastructure/workers/ingest.py`'s payload construction or `ports/auth_port.py`'s `Claims` dataclass (grep, both clean).
- [x] 3.9 `ProjectId`→`CollectionId` value object rename applied across 24 files (11 src, 13 test — wider than the ~10/26 estimate). Field names on `Chunk.project_id`/`Source.project_id` deliberately NOT renamed (only their type changed) — not named in this task's enumeration, matches PR1's precedent of leaving entity field names alone. `Conversation.project_id`→`Conversation.collection_id` field IS renamed (explicitly named).
- [x] 3.10 `query.py:328` `Conversation(project_id=None)`→`Conversation(collection_id=None)` fixed. All 4 named test files fixed, plus one NOT named in the task that also broke: `tests/unit/test_query_router_conversation.py` (`conversation.project_id`/`written.project_id` attribute access, found only by running the suite, not by the enumerated ripple).
- [x] 3.11 Re-grepped: `ConversationSummary.project_id` (port `:230`) and `ConversationSummaryOut.project_id` (schemas/conversations.py:110) both still read `project_id`, confirmed untouched.

## Phase 4 (PR3b, frontend wire — same atomic PR as Phase 3) — DONE 2026-09-08

- [x] 4.1 `ProjectSelector`→`CollectionSelector` (`components/molecules/CollectionSelector.tsx`, props `collectionIds`/`activeCollectionId`/`collectionNames`); `stores/projectStore.ts`→`collectionStore.ts` (`CollectionStore`, `activeCollectionId`, `setActiveCollectionId`, `createCollectionStore`, `useActiveCollectionId`); sessionStorage `mobeats_kb.active_project`→`mobeats_kb.active_collection` (one-time loss accepted, documented in the store's own header).
- [x] 4.2 6 hooks: `useProjects`→`useCollections` (`lib/api/useCollections.ts`, query key `["projects"]`→`["collections"]`, `ProjectInfo`→`CollectionInfo` in `types/api.ts`); `useSources`/`useSupportedFormats` kept their names, param renamed `projectId`→`collectionId`; `useCreateSource`/`useUploadSource`/`useDeleteSource` kept their names, `CreateSourceVariables`/`UploadSourceVariables`/`DeleteSourceVariables.project_id`→`collection_id` — URLs, mutation fields and TanStack query keys (`["sources", collectionId]`) moved together across all 6 hook files + every caller (`ChatPanel.tsx`'s `useQueryKnowledge` mutate, `SourcesPanel.tsx`, `CreateSourceForm.tsx`, `NewAreaSourceModal.tsx`). **Found in the same sweep, not named in this task**: `types/api.ts`'s `ValidateRequest.project_id` was a real frontend/backend contract drift — PR3a's task 3.4 already renamed the backend's `ValidateRequest.project_id`→`collection_id` (`api/schemas/validate.py`) but the frontend mirror type was never updated; fixed here (`collection_id: string`) plus its two test fixtures (`types/api.test-types.ts`, `types/api.test.ts`).
- [x] 4.3 `e2e/fixtures/mock-backend.ts`: `**/projects/*/sources`→`**/collections/*/sources`, scoped (not `**/collections/*/` bare) per the chat-query delta's `playwright-msw-stub-glob-no-sobre-ancho` requirement.
- [x] 4.4 Re-pointed every URL-string assertion this rename touches: 6 hook test files (`useSources`/`useSupportedFormats`/`useCreateSource`/`useUploadSource`/`useDeleteSource`/`useQueryKnowledge`), page/component test files (`ChatPage`, `ChatConversationPage`, `sources-page`, `AppSidebarClient`, `AppTopBarClient`, `ProjectTitleClient`, `CreateSourceForm`, `CreateSourceModal`, `NewAreaSourceModal`, `SourcesFilterBar`, `SourcesPanel`, `ConversationListItemClient`, `ConversationTitleClient`), `CollectionSelector.test.tsx` (renamed from `ProjectSelector.test.tsx`, 3 test titles re-pointed), plus every stale `/projects/{project_id}/...` doc-comment citation this diff's own edits made actively false (`lib/api/client.ts`, `lib/pagination.ts`, `lib/sourcesFilter.ts`, `lib/sourcesView.ts`, `components/molecules/SourcesTable.tsx`/`TablePagination.tsx`, `usePersonalProjects.ts`, `useRemoveConversationFromProject.ts`, `app/(app)/projects/page.tsx` + `[projectId]/page.tsx`, `PersonalProjectRow.tsx`). Did NOT count an exact "11" — this task's own estimate — separately from the docstring citations; the two categories overlapped enough that a single combined sweep was more reliable than trying to keep two disjoint counts.
- [x] 4.5 Restated (not renamed) the 5 vacuous guards: `useConversations.test.ts:125` (`not.toContain("/projects/")`→`/collections/`, plus its `projectStore`→`collectionStore` fixture wiring), `useConversationTurns.test.ts:104`, `useLatestConversation.test.ts` (two assertions), `useProjectConversations.test.ts:319` (was already checking 3 flat-URL hooks that never built the old literal either way — restated against `/collections/` for the same non-vacuity reason), `sidebar-person-scoped-history.test.tsx` (two guards: the URL-segment one, and the sibling test **renamed** `test_sidebar_history_is_unaffected_by_an_active_project_change`→`..._active_collection_change` per the frontend-app-shell delta). **Found one SIXTH vacuous guard not in this task's list**: `personalProjectHooks.test.ts`'s `"is keyed on ['personal-projects'] and never on ['projects']"` — checking a query-key collision against the OLD `["projects"]` key, which nothing writes to any more (right or wrong); restated against `["collections"]`, the real current collision risk, and the test title updated to match.
- [x] Gates: `npx tsc --noEmit` clean (0 errors; caught and fixed one real miss — `sidebar-person-scoped-history.test.tsx`'s `QueryEmitter` still sent `project_id` to `useQueryKnowledge.mutate`). `npx next lint` clean. `npx vitest run --coverage=false`: **162/162 files, 1595 passed, 2 skipped (pre-existing), 0 failed** — caught and fixed one self-introduced regression along the way: adding prose to `NewAreaSourceModal.tsx`'s header docstring shifted its file-input tag from line 268 to 271, invalidating `native-control-themed-background.test.ts`'s line-numbered allowlist entry (exactly the "line-shift invalidates citations" gotcha this repo's own `CLAUDE.md` documents) — re-grepped and fixed the allowlist line number. Playwright e2e NOT run (the config's `webServer` requires a full `next build && next start`, well outside this session's remaining budget) — reported honestly rather than claimed green.

## Phase 5 (PR4, cleanup — deployable: YES, cosmetic) — DONE 2026-09-09 (re-audited, real scope was different)

- [x] 5.1 **Re-audit found the predicted "12 stale collision docstrings" were already fixed by PR3b's own edits** (per apply-progress note). The REAL remaining defect was references to `GET/POST /projects/{project_id}/conversations` — a route retired by A3 **before** ADR-040, now doubly wrong since `/projects` isn't even a collection namespace any more. Fixed: `apps/frontend/types/api.ts` (4 doc-comment route citations: `Conversation`/`ListConversationsResponse`/`ConversationTurn`'s header + inline comments, plus the `POST .../share` section banner → `POST /conversations/{id}/share`), `apps/backend/.../identity_adapter.py:211` (an inline comment claiming `GET /projects` as PRESENT-TENSE observable behavior — the only backend site of this class; all other 21 backend `/projects/…/conversation` hits were already correctly phrased as historical/"RETIRED", including the two the brief itself surfaced as already-fixed). Also fixed the two named non-normative items: `sources-management:143` (testing note citing `POST /projects/{project_id}/sources`, now `/collections/{collection_id}/sources`) and `fastapi-rfc7807` example `instance` value (`/projects/.../sources` → `/collections/.../sources`).
- [ ] 5.2 NOT decided this session — brief did not ask for it; deferred (leave-as-is remains valid per this task's own text).
- [x] 5.3 **HECHO** (cerrado tras el hallazgo CRITICAL de verify). `test_worker_still_parses_pre_rename_job_payload_key` existe en `apps/backend/tests/integration/test_queue_arq.py`. Verifica por firma que `ingest_source` y `run_ingest_source` siguen aceptando `project_ids` y que ninguna introdujo `collection_id`/`collection_ids`, y que un payload pre-rename BINDEA de verdad. Verificado en las dos direcciones: verde sobre el codigo real, ROJO al renombrar el kwarg a `collection_ids` (exit 1, no 2).
- [x] 5.4 Re-confirmed `api-endpoints:1829` orphaned-gap annotation — left untouched, unresolved, exactly as this task specifies (it is itself an archival note about a documented gap, not a stale route reference).

**NEW finding, not predicted by this task or by the apply brief**: a much larger set of NORMATIVE (MUST-level) mentions of `/projects/{project_id}/sources` and `/projects/{project_id}/conversations` survive as the asserted CURRENT contract across `api-endpoints`, `sources-management`, `chunks-persistence-rls`, `guc-runtime-wiring`, `source-config-schema`, `source-duplicate-detection`, `conversation-endpoints`, `chat-query`, `frontend-e2e` spec bodies (~25+ occurrences beyond what PR3a's task 3.5 intentionally left — task 3.5 renamed only requirement IDs, not body prose, "scope kept NARROW"). This is real: the endpoint moved to `/collections/{collection_id}/sources` in PR3a (task 3.3), so these MUST-level scenario/requirement bodies now describe a route that does not exist, the same defect class as the queue-arq fix above.

**RESOLVED by commit `9fc1e95`** ("docs(openspec): actualizar prosa normativa de rutas /projects a /collections"), a prior apply pass that fixed the live route prose across those 9 capabilities. Verified in this session — no live (non-historical) `/projects/{project_id}/sources` or `/projects/{project_id}/conversations` MUST/scenario prose remains; every surviving hit is inside a "heredada de"/"Metadatos heredados"/"(Previously: ...)"/"registrado al archivar" block.

## Phase 6 (systematic rename-map sweep, prop-level finish) — DONE 2026-09-09

Triggered by a fresh audit brief: four prior agents each grepped only the symbols their own brief
named, and the half-renamed `activeProjectId`/`projectId` PROP pattern (store/hook renamed, local
vars and prop names left alone) had never been swept end-to-end. Full sweep of the rename map
(`ProjectSelector`, `projectStore`, `useProjects`, `ProjectInfo`, `list_projects`, `ProjectId` value
object, `activeProjectId`/`projectId` as a collection-carrying identifier) across
`openspec/specs/` (all capabilities), this change's own delta, `apps/backend/src`, `apps/frontend`
(excl. `node_modules`), and `docs/`.

- [x] 6.1 **Finished the half-rename in CODE**, not just the store/hook: `SourcesFilterBar.tsx`
  (`projectIds`/`activeProjectId`/`projectNames`/`onProjectSelect` → `collectionIds`/
  `activeCollectionId`/`collectionNames`/`onCollectionSelect`), `SourcesPanel.tsx`
  (`projectId`→`collectionId`), `SourcesTableSection.tsx`/`SourcesTable.tsx`/`SourceTableRow.tsx`
  (`projectName`→`collectionName`), `ChatPanel.tsx` (`projectId`→`collectionId`, 11 sites; its
  `onConversationAdopted` second arg too), `app/(app)/sources/page.tsx`, `app/(app)/chat/page.tsx`
  (+ `issuingProjectId`→`issuingCollectionId`), `app/(app)/chat/[conversationId]/page.tsx`,
  `AppTopBarClient.tsx`, `CreateSourceForm.tsx`, `CreateSourceModal.tsx`, `ProjectTitleClient.tsx`,
  `lib/auth/roleLabel.ts` (param only — the historical "documentación anterior, conservada" block
  above the function left untouched), `lib/sourcesSort.ts`, `lib/api/useDeleteSource.ts` (comment
  citing its own invalidation key). Confirmed by classifying each hit's VALUE source
  (`useActiveCollectionId()`/`collectionStore` = collection; `Conversation.project_id`/
  `useProjectConversations`'s `?project_id=`/`app/(app)/projects/[projectId]` = personal, left
  untouched) — no personal-axis file was touched.
- [x] 6.2 Matching test-file updates (props, mock var names, comments): `SourcesFilterBar.test.tsx`,
  `SourcesPanel.test.tsx`, `sources-page.test.tsx`, `SourcesTableSection.test.tsx`,
  `SourcesTable.test.tsx`, `SourceTableRow.test.tsx`, `ChatPanel.test.tsx` (69 sites),
  `ChatPage.test.tsx` (13 sites — **1 reverted**: a historical quote of a retired bail condition,
  `if (!isDetachedNewChat || !activeProjectId) return`, correctly stays `activeProjectId` since
  that's what the code literally said before A5, not this rename), `ChatConversationPage.test.tsx`,
  `CreateSourceForm.test.tsx`, `CreateSourceModal.test.tsx`, `ProjectTitleClient.test.tsx`,
  `AppSidebarClient.test.tsx`, `roleLabel.test.ts`, `useDeleteSource.test.ts`,
  `useQueryKnowledge.test.ts`, `useSources.test.ts`, `useSupportedFormats.test.ts`,
  `sourcesSort.test.ts`, `analyst-flow.spec.ts` (comment only).
- [x] 6.3 **Live spec fixes** (all in `openspec/specs/`, none in this change's own delta — the delta
  was already internally consistent): `chat-query/spec.md` — renamed the still-live requirement ID
  `selector-de-proyecto-se-pobla-...` → `selector-de-coleccion-se-puebla-...` (component's own
  header already claimed this rename; the live spec had never caught up), plus ~20 body-prose fixes
  (`ProjectSelector`→`CollectionSelector`, `projectIds`→`collectionIds`, `activeProjectId`→
  `activeCollectionId`, `projectStore`→`collectionStore`, `useProjects`→`useCollections`,
  `QueryInput.project_id`→`collection_id`, `ChatPanel`'s `projectId`→`collectionId`) — leaving
  every "(Previously: ...)"/provenance-table occurrence verbatim. **Also fixed one unrelated
  pre-existing spec bug found in the same sweep**: a THEN clause asserting the turns-prefetch cache
  key as `['conversation', projectId, conversationId]`, contradicting both the MUST one paragraph
  above it (key MUST NOT carry a collection segment) and the real verifying test — corrected to
  `['conversation', conversationId]`. `conversation-persistence/spec.md` (`ProjectId`→`CollectionId`
  in the five-value-object mold list), `sources-management/spec.md` (import-boundary scenario:
  `stores/projectStore`→`stores/collectionStore`, matching what the real test already checks),
  `frontend-design-system/spec.md` (8-file hardcoded-color list: `ProjectSelector.tsx`→
  `CollectionSelector.tsx`), `frontend-app-shell/spec.md` (one live "roleLabel conserva
  `activeProjectId`" correction-note sentence — its OWN "(Previously:" companion two paragraphs
  down correctly stays `activeProjectId`, describing pre-A3 code), `frontend-e2e/spec.md`
  (`ProjectSelector`→`CollectionSelector` in one e2e scenario step — its `project_ids` JWT-claims
  citation stays, since the e2e fixture genuinely still sends that claim even though the frontend
  no longer reads it).
- [x] 6.4 **Explicitly left alone** (with reasoning, not silence): `docs/planning/analisis-implementacion-areas-sensibilidad.md`
  (banner-marked "Documento superado", 3 hits) and `docs/requirements/rfc-001-knowledge-mcp.md`
  (forward-looking, not-yet-built MCP tool proposal predating this rename, 4 hits) — both out of
  scope as non-live planning artifacts, not specs of shipped behavior. `docs/adr/ADR-031...`/
  `ADR-033...` (ADRs are immutable point-in-time records). `docs/architecture/estado-actual-b3.md`
  (dated 2026-06-05 snapshot doc, explicitly self-described as "lo que existe HOY" **at time of
  writing**, not a living spec). Every `openspec/changes/archive/**` hit (immutable archive).
  Every "heredada de"/"Metadatos heredados de"/"(Previously: ...)"/"registrado al archivar" block
  across `api-endpoints`, `sources-management`, `frontend-home`, `chat-query`
  (`ProjectSelector.tsx`/`stores/projectStore.ts` in a `bloque-6-frontend` provenance table) — left
  verbatim per this repo's established provenance-preservation convention.
- [x] 6.5 Gates: `npx tsc --noEmit` clean (0 errors — caught all 41 mechanical misses across
  `SourcesPanel.test.tsx`, `CreateSourceForm.test.tsx`, `CreateSourceModal.test.tsx` before this was
  marked done). `npx next lint` clean. `npx vitest run --coverage=false`: **162/162 files, 1595
  passed, 2 skipped (pre-existing), 0 failed**. Backend gates NOT run — zero `.py` files touched
  this session (verified via `git diff --stat -- '*.py'`), matching the brief's own "run pytest only
  if you touched Python" scoping.

## Gates (run once, end of cycle, not per unit)

- [x] G.1 Docker up verificado con `docker version` (28.1.1), nunca por puertos.
- [x] G.2 Suite completa UNA vez: backend 2433 passed / 1 skipped / 0 failed en 19m43s (sin coverage, `KB_REQUIRE_INTEGRATION=1`, redirigido a archivo, no pipeado); frontend 162/162 ARCHIVOS, 1595 passed, 4m15s. SECUENCIALES, nunca concurrentes.
- [x] G.3 Mutacion al final sobre `rbac.py`: M1 murio, M2 sobrevivio en unit Y en integracion y se le escribio el test que lo mata (`dd9802e`). Detalle en la seccion de Mutacion.

## Review 4R — findings and decisions (2026-09-09)

Four lenses ran read-only against `dev..HEAD`. R1 (risk), R2 (readability), R3 (reliability),
R4 (resilience).

- **R1 risk — no findings.** `_resolve_collection_id` returning `None` reaches an unconditional
  fail-closed branch in `require()` (`api/dependencies/rbac.py:259-266`), so a route whose path
  param name does not match 403s rather than becoming ungated. The 7 `/personal-projects` routes
  resolve through `require_scope()` and never reach the collection resolver. `Claims.project_ids`
  is dead and guarded by `test_no_production_module_authorizes_on_claims_project_ids`.
- **R3 reliability — no findings.** The rewritten guards carry real non-vacuity assertions
  (`assert still_nested`, `test_no_conversation_route_remains_under_the_collections_prefix`).
  The personal axis is never crossed in the diff.
- **R4-001 resilience — CRITICAL, ACCEPTED IN DEV by the user on 2026-09-09.** The old
  `/projects/...` routes were removed, not aliased, and `.gitlab/ci/deploy.yml:279` rolls API,
  worker and frontend as independent Deployments. Requests landing in the rollout window get 404s.
  Accepted because an alias would reintroduce the very ambiguity this change removes, and dev runs
  `replicaCount: 1` so the window is bounded by pod readiness.
  **MUST be revisited before a prod deploy**: `values-aws.yaml` sets `replicaCount: 2`, so mixed
  old/new pods serve concurrently for longer. The shared `IMAGE_TAG` shrinks the exposure but was
  built to avoid `ImagePullBackOff`, not to protect an API-shape change — it is not deploy ordering.

  > **Corrección (2026-09-10): esa advertencia estaba mal encuadrada y la corrigió el usuario.**
  > **PROD NO EXISTE.** `deploy-prod` es un placeholder: su script entero es
  > `echo "placeholder — deploy blue-green en EKS prod, implementar en B8"`, y es `when: manual`.
  > No hay `values-prod.yaml`, y **`values-aws.yaml` no lo usa ningún job** — es un perfil de
  > referencia que nadie despliega, así que sus `replicaCount: 2` no son la configuración de nada.
  > Citarlos como agravante fue proyectar sobre un archivo muerto.
  >
  > Y el placeholder dice **blue-green**. Si prod nace así, **esta ventana no existe por
  > construcción**: blue-green conmuta entre versiones, no las hace convivir sirviendo tráfico. El
  > problema que R4-001 describe es específico de un rolling update con réplicas superpuestas.
  >
  > **Entonces R4-001 no es una compuerta pendiente, es una CONDICIÓN para quien implemente B8:**
  > si el deploy de prod termina siendo rolling y no blue-green, la ventana existe y hay que
  > decidirla; si es blue-green, el punto muere solo. Dejarlo escrito como "revisar antes de prod"
  > hacía creer que había una tarea pendiente que no existe, y una lista de pendientes con ítems
  > que no aplican pierde el valor de señalar los que sí.
- **R4-002 resilience — WARNING, accepted.** The sessionStorage key rename means a rolled-back
  frontend finds no `mobeats_kb.active_project` and open tabs lose their selection once.

### Mutación (obligatoria: `rbac.py` es frontera de seguridad)

Corrida al final, contra el código que se embarca. Dos mutantes sobre las DOS copias del
guard fail-closed `if collection_id is None: raise ForbiddenError`.

- **M1 — `require()`, línea ~260: MURIÓ.** Tres tests lo cazaron
  (`test_require_with_collection_id_none_raises_forbidden_unconditionally`,
  `test_a_hypothetical_require_gated_personal_project_route_cannot_authorize_by_name_collision`,
  `test_require_missing_project_id_in_body_returns_403_not_422`). Exit 1, no 2.
- **M2 — `require_admin_subject()`, línea ~494: SOBREVIVIÓ**, y en las DOS capas: 100 passed en la
  suite unit y 54 passed en integración con Docker arriba y `KB_REQUIRE_INTEGRATION=1`.
  La rama es alcanzable —los dos schemas declaran `collection_id: str` obligatorio, pero la
  dependencia lee el body CRUDO antes de que Pydantic valide el modelo del endpoint— y gatea tres
  endpoints admin-only: `DELETE /collections/{collection_id}/sources/{source_id}`,
  `POST /documents/generate` y `POST /validate/test-case`.
  El código estaba CORRECTO; lo que faltaba era el test. Escrito y commiteado (`dd9802e`),
  verificado en las dos direcciones: verde sobre el código correcto, ROJO sobre el mutante
  (`assert 500 == 403`, exit 1 y no 2).
  **Alcance honesto del hallazgo:** sin el guard sale un 500, no un bypass de autorización
  —`CollectionId(None)` lanza—. Es defensa en profundidad, no la única barrera.

Nota de método: el primer intento de mutar no matcheó (literal con LF contra archivo CRLF) y el
`assert` sobre el match lo cazó. Sin esa aserción se habría corrido el test contra código SIN
mutar, concluyendo que el mutante murió — evidencia falsa en la dirección que da confianza.

### Gates

- Backend full suite (no coverage, `KB_REQUIRE_INTEGRATION=1`): **2433 passed, 1 skipped, 0 failed,
  0 errors, 19m43s**. The 1 skip matches the repo's documented baseline.
- Playwright e2e: NOT RUN. Declared unrun rather than reported green.
