# Proposal: Web source upload and delete

**PRD traceability**: §4.1 "Transcripts — Upload manual o API", §4.2 step 2 (raw file must reach S3 before parsing), §11.3 `POST /projects/{id}/sources`. PRD §4.2 assumes a *connector* fetches the file; `manual` has no connector, so the API itself must be the ingress. That hole is the bug.

## Intent

The `/sources` form is **structurally incapable of a successful ingestion**. `ManualConfig` carries `filename` + `content_type` only — never a file. The worker derives `{org_id}/{source_id}/{filename}` (`infrastructure/workers/ingest.py:157-160`), `get_object` raises, nothing catches it, `max_tries=4` exhausts, source ends `failed`. Hence ~half of dev rows show `Fallido`. Users also cannot remove a source at all. Today the only working path is `scripts/seed_source.py`, which bypasses the API and needs the worker off.

## Scope

### In Scope
- `multipart/form-data` upload **through the API** for `manual` sources: store to S3 *before* enqueueing, so no row exists without its object.
- Add `id` to `_LIST_SOURCES_SQL` + `SourceSummary` (Pydantic + `types/api.ts`) — **precondition**: the UI has no row identifier today.
- `DELETE` endpoint gated on `Action.DELETE`; soft-delete the `sources` row + chunks, purge OpenSearch + S3.
- Format `<select>` derived from `ParserFactory._REGISTRY` via a new formats endpoint — never hardcoded in the frontend.
- Filename sanitization (NFD + strip diacritics); 25 MiB cap via **bounded reading**, env-configurable.
- FormData branch in `lib/api/client.ts:57-60` (unconditional `application/json` today); `DeleteConfirmDialog` over the existing `ui/dialog.tsx`.

### Out of Scope
- The other 4 source types keep their JSON path — **backward compatibility is mandatory**.
- Presigned S3 PUT (explicitly rejected). Streaming uploads. Edit/re-ingest UI. Bulk delete.
- New formats: JSON, Markdown, Excel, PowerPoint, image OCR — near-term roadmap, so the design must keep them cheap to add.
- Backfill/cleanup of pre-existing `failed` rows.

## Capabilities

> No `openspec/specs/` exists; capability specs live under `openspec/changes/*/specs/`.

### New Capabilities
- `source-file-upload`: multipart ingress, sanitization, size cap, storage-key ownership.
- `source-deletion`: `Action.DELETE`-gated soft delete cascading to chunks, OpenSearch, S3.

### Modified Capabilities
- `api-endpoints`: `POST` gains a multipart variant; list response gains `id`; new `DELETE` + formats endpoint.
- `source-config-schema`: `manual` accepts a file part instead of a declared `content_type`.
- `text-parsers`: registry becomes enumerable (`list_supported_types()`).
- `sources-management`: `SourcesPanel`/`SourceList` stop being read-only; `SourceConfigFields` free-text input becomes a derived selector.

## Approach

1. **One source of truth for formats.** The registry is authoritative; the frontend derives options from the API. Rationale: this repo already got burned by duplicating instead of deriving — 5 `LLMPort` fakes drifted silently and broke 7 integration tests, fixed by `test_fake_llm_contract.py`, which derives the port surface with `inspect`.
2. **Upload before enqueue.** S3 `put_object` succeeds, then the row + job. Removes the failure mode entirely rather than reporting it better.
3. **Pure logic extracted, thin router.** Sanitization, cap check, and key construction go in a stateless `application/services/` function (mirrors `ChunkingService`), RED-tested before any FastAPI wiring.
4. **Asymmetric RBAC, honestly.** Create needs `WRITE`; delete needs `Action.DELETE` (org_admin + project_manager) — a tier already built and tested in `rbac.py`/`useCan.ts` but entirely unused. Consequence: a plain editor can create a source they cannot remove. The UI must **hide** the delete affordance, mirroring how `CreateSourceForm` hides itself rather than rendering disabled.

## Affected Areas

| Area | Impact | Change |
|---|---|---|
| `api/routers/sources.py` | Modified | multipart POST, `s.id` in list SQL, `DELETE`, formats endpoint |
| `api/schemas/sources.py`, `source_config.py` | Modified | `id` on `SourceSummary`; manual file part |
| `application/services/` | New | pure sanitizer + cap/key logic |
| `ports/source_repository_port.py` + `postgres/source_repository.py` | Modified | mark-deleted method (only `insert()` exists) |
| `infrastructure/parsers/parser_factory.py` | Modified | `list_supported_types()` |
| `apps/backend/pyproject.toml` + `uv.lock` | Modified | add `python-multipart` |
| `lib/api/client.ts` | Modified | FormData branch |
| `SourcesPanel`, `SourceList`, `SourceConfigFields`, `types/api.ts` | Modified | delete flow, derived selector, `id` |
| `molecules/DeleteConfirmDialog.tsx`, `useDeleteSource`, `useSupportedFormats` | New | — |

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Stale `uv.lock` breaks `build:api` **post-merge** (`lint:backend`/`test:backend` run plain `uv sync` and mask it; the Dockerfile uses `uv sync --frozen --no-dev`) | High | Commit `uv.lock` with `pyproject.toml` in the same commit; state it as a task-level gate |
| `client.ts` regression breaks every JSON caller (`useSources`, `useCreateSource`, `useQueryKnowledge`) — it is the only module allowed to `fetch` | Medium | New RED tests in `client.test.ts` before touching it |
| Upload/delete key-derivation drift orphans the S3 object silently (`delete_object` is idempotent on a miss) | Medium | Open question 1 — resolve in design, do not leave to convention |
| Accented/parenthesized real filenames (e.g. `3ksys - Moova - Documento BRD Técnico ... (BRD-DEV-006)`) land in S3 keys **and** each chunk's `source_url` (`ingest_document.py:112,184,256`) | Medium | Sanitize at upload; property-test the sanitizer |
| Regression in the 4 JSON source types | Medium | Keep the JSON path untouched; existing create-source tests must stay green unmodified |
| Negative tests assert the delete button's absence | High | **Revise**, don't supplement: `SourceList.test.tsx::test_no_delete_button`/`::test_no_edit_button`, `SourcesPanel.test.tsx::test_no_delete_controls_in_success_state`, plus both "read-only" docstrings |

## Open Questions (for `sdd-design`)

1. **Persist an explicit `storage_key` column on `sources`?** `source_url` exists but is never populated at insert, so the canonical raw key is only reconstructible from `config->>'filename'`. Persisting it **would** be a migration.
2. **Router as composition root or a new `application/` use case?** Both precedents coexist (`create_source` vs. `query.py`/`validate.py`) and `import-linter` forbids neither — `api/` is unrestricted by all 3 contracts.
3. **Shape of the format-discovery endpoint** (path, payload, labels, cache headers).

## Rollback Plan

Frontend and backend are independently revertible. No destructive migration is required (`sources.deleted_at` already exists — migration `20260605_0001_...:67`), so a revert is a code revert. If the design adopts open question 1, that migration must be additive-nullable so `downgrade()` drops a column no old code reads. `python-multipart` is additive. Deleted rows stay recoverable: `deleted_at = NULL` restores them, **provided the S3 object is retained** (see question round).

## Dependencies

- `python-multipart` (absent from `apps/backend/pyproject.toml`) + regenerated `uv.lock`.
- Already present, no action: `sources.deleted_at`, `components/ui/dialog.tsx`, `get_storage_port()` DI provider, `SearchPort.delete_by_term`, `ChunkRepositoryPort.soft_delete_active_chunks`, `Action.DELETE`.

## Success Criteria

- [ ] A user uploads a PDF/DOCX/TXT from `/sources` and the source reaches `completed` with `chunk_count > 0` — no `scripts/seed_source.py`, no worker shutdown.
- [ ] No code path can create a `sources` row whose S3 object is absent.
- [ ] A >25 MiB upload is rejected without buffering the whole body, regardless of the declared `Content-Length`.
- [ ] The format selector's options change when `_REGISTRY` changes, with zero frontend edits.
- [ ] `Action.DELETE` holders delete a source: it leaves the list, chunks/OpenSearch/S3 are purged; the row is soft-deleted, never hard-deleted.
- [ ] Users without `Action.DELETE` see no delete affordance at all.
- [ ] The 4 JSON source types keep working with unmodified request bodies.
- [ ] `task backend:test` and `npm test` (from `apps/frontend`) are green; `uv run lint-imports` still passes 3/3 contracts.

## Proposal question round

Asked here because this executor cannot prompt interactively. Assumptions in force unless corrected:

1. **Legacy `Fallido` rows** (~half of dev) are left alone; users clean them up with the new delete. Alternative: a one-off cleanup script.
2. **Delete purges the S3 raw object.** This makes `deleted_at = NULL` non-restorable. Retaining the object instead would preserve re-ingestion but keeps customer content after a user-visible "delete".
3. **The 25 MiB per-file cap is the only limit** — no per-project/per-org storage or source-count quota.
4. **Upload and create are one atomic user action**: if S3 fails, no row and no job, and the user retries. The user never sees a `failed` row caused by a missing object again.
