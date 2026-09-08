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

## Phase 2 (PR2) — MIXED files (deployable: YES)

- [ ] 2.1 RED: characterization test pinning `GET /conversations?project_id=` filters by **personal** project_id today (hazard #2 guard, before any edit).
- [ ] 2.2 `conversation_repository.py`: rename only the collection-sense bind in `_INSERT_CONVERSATION_SQL`; leave `_LIST_CONVERSATIONS_SQL`'s `c.project_id` and `Conversation.project_id` domain field untouched (DO NOT RENAME).
- [ ] 2.3 `ports/conversation_repository_port.py`, `api/schemas/conversations.py`, `api/main.py`: same collection-sense-only rename.
- [ ] 2.4 Re-run 2.1's test green; confirm `Conversation.project_id`, `ConversationSummaryOut.project_id` unchanged (grep).

## Phase 3 (PR3a, backend wire — deployable only as whole PR3)

- [ ] 3.1 RED: `test_collection_id_resolver_key_does_not_collide_with_personal_project_routes` + hypothetical-route regression test (rbac-authorization hazard #1).
- [ ] 3.2 `api/dependencies/rbac.py`: rename `_resolve_project_id`→`_resolve_collection_id`, read `collection_id` path key.
- [ ] 3.3 Rename 6 route decls: `projects.py:42`, `sources.py:119,388,492,583,1109` → `/collections/{collection_id}/...`.
- [ ] 3.4 Wire fields: `GenerateDocumentRequest.project_id`→`collection_id`, `ValidateTestCaseRequest.project_id`→`collection_id`.
- [ ] 3.5 Live specs: apply RENAMED IDs `post-projects-sources→post-collections-sources`, `proyecto-invisible→coleccion-invisible`, `verificacion-de-membresia-al-proyecto→...-a-la-coleccion`.
- [ ] 3.6 NEW guard: `test_personal_projects_do_not_live_under_the_collection_namespace`.
- [ ] 3.7 Re-point 75 backend tests (19 files, ordered list) to `/collections/`; rewrite (not rename) `test_no_conversation_route_remains_under_the_projects_prefix`→`..._collections_prefix` and `test_the_nested_conversation_routes_are_gone`→`test_no_conversation_route_is_nested_under_collections` (new body, not just name).
- [ ] 3.8 ARQ/IdP exemptions: confirm zero `collection_id`/`collection_ids` introduced in queue payload or `Claims`.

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
