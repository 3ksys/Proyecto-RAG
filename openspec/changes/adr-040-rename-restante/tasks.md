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

## Phase 3 (PR3a, backend wire — deployable only as whole PR3)

- [ ] 3.1 RED: `test_collection_id_resolver_key_does_not_collide_with_personal_project_routes` + hypothetical-route regression test (rbac-authorization hazard #1).
- [ ] 3.2 `api/dependencies/rbac.py`: rename `_resolve_project_id`→`_resolve_collection_id`, read `collection_id` path key.
- [ ] 3.3 Rename 6 route decls: `projects.py:42`, `sources.py:119,388,492,583,1109` → `/collections/{collection_id}/...`.
- [ ] 3.4 Wire fields: `GenerateDocumentRequest.project_id`→`collection_id`, `ValidateTestCaseRequest.project_id`→`collection_id`.
- [ ] 3.5 Live specs: apply RENAMED IDs `post-projects-sources→post-collections-sources`, `proyecto-invisible→coleccion-invisible`, `verificacion-de-membresia-al-proyecto→...-a-la-coleccion`.
- [ ] 3.6 NEW guard: `test_personal_projects_do_not_live_under_the_collection_namespace`.
- [ ] 3.7 Re-point 75 backend tests (19 files, ordered list) to `/collections/`; rewrite (not rename) `test_no_conversation_route_remains_under_the_projects_prefix`→`..._collections_prefix` and `test_the_nested_conversation_routes_are_gone`→`test_no_conversation_route_is_nested_under_collections` (new body, not just name).
- [ ] 3.8 ARQ/IdP exemptions: confirm zero `collection_id`/`collection_ids` introduced in queue payload or `Claims`.
- [ ] 3.9 The deferred COLLECTION-sense identifiers, together with their ripple (deferred from PR1 and PR2 because their call sites live outside those batches): the `ProjectId` value object (`domain/value_objects/ids.py:32`, ~26 uses across 10 files) and the `Conversation.project_id` dataclass field (`domain/entities/conversation.py:94`, which maps to the column `conversations.collection_id`). Both are the COLLECTION.
- [ ] 3.10 The `Conversation.project_id` ripple, enumerated so it is not rediscovered mid-batch: `api/routers/query.py:328` constructs `Conversation(project_id=None)` by KEYWORD, so the rename breaks it at runtime, not at import. Plus 4 test files outside batch B's scope: `test_conversation_entity.py`, `test_conversation_repository_port.py`, `test_conversation_persistence_rls.py`, `test_collections_rename_downgrade_guard.py`.
- [ ] 3.11 Guard the sibling that must NOT move: `ConversationSummary.project_id` (port `:230`) and `ConversationSummaryOut.project_id` (`api/schemas/conversations.py:110`) are the PERSONAL project and are ON THE WIRE. After 3.9/3.10, re-grep to confirm both still read `project_id`.

## Phase 4 (PR3b, frontend wire — same atomic PR as Phase 3)

- [ ] 4.1 `ProjectSelector`→`CollectionSelector`; `stores/projectStore.ts`→`collectionStore.ts`; sessionStorage `mobeats_kb.active_project`→`active_collection` (one-time loss accepted, documented).
- [ ] 4.2 6 hooks: `useProjects`→`useCollections`, `useSources`, `useSupportedFormats`, `useCreateSource`, `useUploadSource`, `useDeleteSource` — URLs + TanStack query keys move together.
- [ ] 4.3 `e2e/fixtures/mock-backend.ts`: `**/projects/*/sources`→`**/collections/*/sources`, scoped (not `**/collections/*/` bare).
- [ ] 4.4 Re-point 218 test titles + 11 URL-string assertions.
- [ ] 4.5 Restate (not rename) 5 vacuous guards, e.g. `useConversations.test.ts:125` assertion moves from `not.toContain("/projects/")` to `not.toContain("/collections/")`.

## Phase 5 (PR4, cleanup — deployable: YES, cosmetic)

- [ ] 5.1 12 docstrings + non-normative prose (`sources-management` L143, `fastapi-rfc7807` examples).
- [ ] 5.2 Decide/apply optional renames: `test_post_sources_invisible_project_returns_403`, `test_require_org_authorizes_without_project_id` (leave-as-is is valid).
- [ ] 5.3 `test_worker_still_parses_pre_rename_job_payload_key` — regression guard for the ARQ key exemption.
- [ ] 5.4 Confirm `conversation-endpoints` REMOVED scenario (`:661-667`) carried into live spec at archive; leave `api-endpoints:1820` orphaned contract gap annotated, unresolved.

## Gates (run once, end of cycle, not per unit)

- [ ] G.1 Docker up (`docker version`, never ports) before any DB-touching phase.
- [ ] G.2 Full backend suite once, split by ordered file list, redirect not piped; full frontend suite once, not concurrent with backend.
- [ ] G.3 Mutation testing last, against shipped code, on rbac.py resolver (security boundary).
