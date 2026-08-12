# Exploration: web-source-upload-and-delete

> Materialized from Engram topic `sdd/web-source-upload-and-delete/explore` (observation #1872).
> The `sdd-explore` agent type has no Write/Edit tool, so the file half of `hybrid` persistence
> was completed by `sdd-propose`. Content is the exploration's findings verbatim in substance,
> with every `file:line` citation preserved. Path corrections verified by `sdd-propose` are marked
> **[verified by propose]**.

## Current State

| Fact | Evidence |
|------|----------|
| `POST /projects/{id}/sources` creates the Source row via `SQLASourceRepository.insert()` in its own committed transaction, then enqueues `ingest_source`. | `apps/backend/src/mobeats_kb/api/routers/sources.py:70-165` |
| Router is a documented composition root — already imports infrastructure directly (`SQLASourceRepository`, `get_sessionmaker`, `set_tenant_guc`). NO use-case layer for this path. | `api/routers/sources.py` |
| `ManualConfig` = `{type:"manual", filename:str, content_type:str}` — no `storage_key`, no file bytes. | `api/schemas/source_config.py:96-111` |
| Router hardcodes `storage_key: None` in the enqueue payload. | `api/routers/sources.py:161` |
| Worker derives `effective_storage_key = f"{org_id}/{source_id}/{filename}"` when `storage_key` is None (always, today). | `infrastructure/workers/ingest.py:157-160` |
| `IngestDocumentUseCase.execute()` calls `storage.get_object(bucket=raw_bucket, key=storage_key)` → raises `StorageKeyNotFoundError` (nothing was ever uploaded). | `application/use_cases/ingest_document.py:134` |
| `run_ingest_source`'s outer try/except catches ANY exception, marks source `failed` in an independent txn, then RE-RAISES for arq's dead-letter wrapper (`max_tries=4`, ADR-019). `ParseError`/empty-text are caught separately INSIDE the use case and never reach here. | `infrastructure/workers/ingest.py:184-274`; `application/use_cases/ingest_document.py:149-163`; `worker_settings.py` |

**ROOT CAUSE CONFIRMED**: every `manual` source with no matching upload ends `status=failed` after 4 attempts, 0 chunks.

**Dev workaround confirmed to exist today**: `apps/backend/scripts/seed_source.py` calls `POST /sources` then uploads straight to MinIO via raw boto3 (bypassing the API entirely), and requires the worker OFF to dodge the chicken-and-egg race. This script is the manual/CLI proof that "upload through the API" is the correct fix.

## Verified facts that CONTRADICT or REFINE earlier premises (CODE WINS)

1. **`sources.deleted_at` ALREADY EXISTS** — migration `20260605_0001_b3c4d5e6f7a8_create_sources_chunks.py:67` (`deleted_at timestamptz`, nullable, mirrors `chunks.deleted_at`). **[verified by propose]** full path is `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260605_0001_b3c4d5e6f7a8_create_sources_chunks.py` (there is no `apps/backend/alembic/` directory). `GET /projects/{id}/sources` ALREADY filters `WHERE s.deleted_at IS NULL` (`api/routers/sources.py:182`) and this is ALREADY tested (`tests/integration/test_list_sources_rls.py::test_soft_deleted_sources_excluded_from_results`, `::test_only_active_sources_returned_for_project`). NO new Alembic migration is required for the soft-delete column itself. A migration MAY still be wanted for (a) a partial index on `sources` mirroring chunks' `ix_chunks_source_active` (migration line 105), or (b) persisting an explicit `storage_key` column — optional, not load-bearing at current scale.
2. **`StoragePort` has no `.delete()`** — the exact name is `delete_object(bucket, key)` (`ports/storage_port.py:90`; `s3_adapter.py:185-215`; idempotent on a missing key per its own docstring).
3. **`SourceSummary` and `_LIST_SOURCES_SQL` do NOT select/return the source `id` at all** — only name/type/status/chunk_count (`api/schemas/sources.py:54-81`; `api/routers/sources.py:172-186`). Frontend mirror `SourceSummary` has the same gap (`types/api.ts:200-205`); `SourceList.tsx` keys rows by `${source.name}-${source.type}` because there is no id. **THIS IS THE BIGGEST MISSING PIECE for delete**: the frontend currently has no way to reference a specific source. Needs an additive `id`/`source_id` field on the SQL SELECT + both Pydantic and TS schemas.

## Q1 — Layering for the multipart write

`apps/backend/pyproject.toml` `[tool.importlinter]` (lines 167-252) defines exactly 3 contracts:

| Contract | Scope | Effect on `api/` |
|---|---|---|
| (a) "Hexagonal layers are respected" | `layers=[api, application, rag, ports, domain]` — `infrastructure` is NOT in this list at all | no constraint vs. infrastructure |
| (b) "Domain/application/ports/rag are pure" | forbidden externals (boto3/sqlalchemy/etc.); `source_modules` = domain/application/ports/rag, NOT api | none |
| (c) "Only adapters touch infrastructure SDKs" | `forbidden_modules=[mobeats_kb.infrastructure]`; `source_modules` = domain/application/ports/rag, NOT api | none |

⇒ `api/` is UNRESTRICTED regarding infrastructure/ports by all 3 contracts. `sources.py` already imports infra directly today — sanctioned, not a violation.

**Two existing composition-root precedents coexist** (real fork, not a false dichotomy):
- (i) `sources.py::create_source` — thin router, direct port/repo calls, NO use case.
- (ii) `query.py` / `validate.py` — router builds and calls an `application/use_cases/*UseCase` (`QueryKnowledgeUseCase`, `ValidateTestCaseUseCase`).

`get_storage_port() -> StoragePort` DI provider **ALREADY EXISTS** (`api/dependencies/__init__.py:238-258`, `lru_cache` singleton, override-able in tests) — ready to `Depends()` into the router exactly like `get_queue_port`/`get_sessionmaker` today.

**RECOMMENDATION**: router stays composition root for the multipart write (mirrors `create_source`; S3 `put_object` has no transactional relationship to the Postgres INSERT, so the "use case owns the transaction" pattern does not map cleanly here) + extract the PURE logic (NFD filename sanitization/diacritics-strip, size-cap check, storage-key construction) into a small stateless function in `application/services/` (mirrors `ChunkingService`) so it is independently RED-tested before FastAPI wiring exists.

## Q2 — StoragePort fitness

Exact signature (`ports/storage_port.py:74-81`):

```python
async def put_object(self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> None
```

Confirmed `data: bytes` — no streaming variant anywhere (port or `S3StorageAdapter`, `s3_adapter.py:102-143`, uses aioboto3 `s3.put_object(Body=data, ...)`). For a 25 MiB cap this is fine memory-wise, but the cap should be enforced via **bounded reading** (not trusting `Content-Length` alone) to avoid fully buffering a spoofed oversized upload before rejecting it.

## Q3 — Soft-delete column + existing repo methods

`sources.deleted_at` and `chunks.deleted_at` both exist (migration lines 67 and 95); chunks also has partial index `ix_chunks_source_active` (`deleted_at IS NULL`, line 105).

`ChunkRepositoryPort` methods verified present (`ports/chunk_repository_port.py`): `persist_chunks(chunks, version=1)`, `update_source_status(source_id, status, error_message=None)`, `soft_delete_active_chunks(source_id) -> int`, `bump_source_version(source_id)`, `get_source_version(source_id) -> int`, `has_active_chunks(source_id) -> bool` — all exist exactly as named (used today only for re-ingestion).

`SourceRepositoryPort` currently has **ONLY `insert(source) -> None`** — no read/update/delete method at all.

## Q4 — What delete needs / what is MISSING

**Reusable as-is:**
- `ChunkRepositoryPort.soft_delete_active_chunks(source_id)`
- `SearchPort.delete_by_term(index_name, field, value) -> int` (`ports/search_port.py:42-55`, already called with `field="source_id"` in `ingest_document.py:242` — directly reusable to purge OpenSearch docs)
- `StoragePort.delete_object(bucket, key)` (idempotent)

**MISSING (must be added):**
- A `SourceRepositoryPort` method to mark a source deleted (e.g. `soft_delete(source_id)` doing `UPDATE sources SET deleted_at=now() WHERE id=:id AND deleted_at IS NULL`) — none exists today.
- `id` added to `SourceSummary`/`_LIST_SOURCES_SQL` (contradiction #3) — hard prerequisite for the frontend to target DELETE at all.
- A way to resolve the S3 object key at delete time: `sources.source_url` (column exists, migration line 61) is **NEVER populated** — `SQLASourceRepository.insert()`'s INSERT column list (`source_repository.py:49-65`) omits it. The canonical raw key today is only reconstructible by convention `{org_id}/{source_id}/{filename}` by reading `sources.config->>'filename'`. Design must decide: re-read `config.filename` at delete time, or persist an explicit `storage_key` at upload time. **This is the least trivial part of the delete flow** — `StoragePort.delete_object` is silently idempotent on a miss, so key-derivation drift between upload-time and delete-time would fail SILENTLY (orphaned S3 object, no error).
- GET list query already filters deleted rows — no change needed there beyond adding `id`.

## Q5 — Frontend wiring

`lib/api/client.ts` (`apiClient`, lines 47-69): token via `authStore.getState().accessToken` (module-level read, not a hook), attaches `Authorization: Bearer` when present (62-64) — confirmed.

**CONFIRMED BREAKAGE**: `apiClient` unconditionally sets `headers = {"Content-Type":"application/json", ...(init.headers)}` (57-60) with no FormData branch. A caller passing `body: someFormData` still gets `Content-Type: application/json` forced — the browser never gets to add the multipart boundary. `client.ts` MUST change (e.g. `body instanceof FormData ? {} : {"Content-Type":"application/json"}`); it is the ONLY module allowed to `fetch` (its own docstring, line 11), so there is no way around touching it. Needs new RED tests in `tests/unit/lib/api/client.test.ts` before the change (Strict TDD) since ALL existing JSON callers (`useCreateSource`, `useSources`, `useQueryKnowledge`) depend on this same shared function.

Architectural boundary docstrings verified verbatim: `CreateSourceForm.tsx` (organism, lines 14-18) "MUST NOT import lib/api/client.ts directly / MUST NOT call fetch directly / MUST NOT import lib/auth/* directly" — enforced only by convention + the delta-spec's CI import-linting SCENARIOS (openspec spec `sources-management`, requirement `frontera-arquitectonica-componentes-puros`); **no actual frontend import-linter tool exists in this repo** (only the backend has import-linter).

`components/ui/dialog.tsx` **ALREADY EXISTS** (Radix `@radix-ui/react-dialog` wrapper: Dialog/DialogTrigger/DialogContent/DialogHeader/DialogFooter/DialogTitle/DialogDescription/DialogClose) — no new dialog primitive needed. `components/ui/sheet.tsx` also exists (unused here).

**CONFLICT with existing tests/docs (must be explicitly revised, not just supplemented):**

| Artifact | Location | Conflict |
|---|---|---|
| `SourcesPanel.tsx` docstring | lines 15-16 | "NO delete/edit/re-ingest controls — read-only" |
| `SourceList.tsx` docstring | lines 20-21 | same + "PURE: no hooks, no store reads, no HTTP calls" |
| `tests/unit/SourceList.test.tsx::test_no_delete_button` | 102-106 | asserts absence |
| `tests/unit/SourceList.test.tsx::test_no_edit_button` | 108-112 | asserts absence |
| `tests/unit/SourcesPanel.test.tsx::test_no_delete_controls_in_success_state` | 140 | asserts absence |

**Placement recommendation**: a `DeleteConfirmDialog` MOLECULE (pure, composes `ui/dialog.tsx`, props `{open, sourceName, onConfirm, onCancel}`) + `SourceList`/`SourceRow` gains a pure `onRequestDelete: (sourceId) => void` callback prop (still props-in/events-out) + `SourcesPanel.tsx` (organism) owns open/confirm state, a new `useDeleteSource` mutation hook, and a `useCan(...)` check (`CreateSourceForm` already does this exact check; `SourcesPanel` does not yet import `useCan`).

**RBAC TENSION (fact, flagged for explicit confirmation)**: `application/services/rbac.py:15-32` AND frontend `lib/auth/useCan.ts:24-36` BOTH already define + test a distinct, narrower `Action.DELETE`/`"DELETE"` tier (org_admin + project_manager ONLY, analyst/qa excluded) that is currently **unused by any endpoint** (grep `Action.DELETE` hits only `rbac.py`/`useCan.ts` + their own tests, zero routers/components). *(Resolved after exploration — see `decision/source-delete-rbac-tier` (#1874): the change USES `Action.DELETE`.)*

## Q6 — Exposing supported formats to the frontend

No existing endpoint exposes backend config/registry to the frontend (checked all 6 routers: sources, query, validate, generate, projects, auth — none is a config/formats endpoint).

Single source of truth: `ParserFactory._REGISTRY` (`infrastructure/parsers/parser_factory.py:55-59`), a module-level `dict[str, Parser]` keyed by MIME type (`application/pdf`, the DOCX MIME, `text/plain`). `ParserFactory` currently only exposes `get_parser(content_type)`, no enumeration method.

**CHEAPEST OPTION**: add `list_supported_types()` to `ParserFactory` + a new trivial GET endpoint (e.g. `GET /sources/formats`) returning those keys (display labels kept in the API schema layer, not coupled into the parser registry) — no DB/session dependency needed at all, the simplest possible new endpoint in this codebase. Frontend: new `useSupportedFormats()` TanStack Query hook (long `staleTime`) feeding `SourceConfigFields`' manual branch, replacing the free-text `content_type` `<input>` (`molecules/SourceConfigFields.tsx:137-143`) with a `<select>`.

## Q7 — Test landscape

**Backend** (pytest via `apps/backend/Taskfile.yml` `task backend:test` = `uv run pytest -v`):

| Suite | Coverage today |
|---|---|
| `tests/integration/test_api_endpoints.py:371-559` | create-source tests (`test_post_sources_analyst_returns_201`, `_no_auth_returns_401`, `_viewer_returns_403`, `_invalid_body`/`_config_returns_422`, `_unknown_type_returns_422`, `_invisible_project_returns_403`); fixtures `client`/`no_auth_client`/`viewer_client`/`mock_queue` (`_MockQueuePort`) defined in-file |
| `tests/unit/test_list_sources_endpoint.py` | GET shape (`test_get_sources_200_response_shape`, `_type_field_uses_json_name_type`, `_chunk_count_is_integer`, `_empty_list_returns_200`, `_guardrail_requires_project_id_in_path`) — **none asserts an `id` field**, confirming gap #3 |
| `tests/integration/test_source_repository.py` | only `insert` covered (`test_insert_persists_source_with_queued_status`, `_insert_isolated_by_rls`, `_insert_without_guc_is_rejected_by_policy`) |
| `tests/integration/test_list_sources_rls.py` | soft-delete filtering already covered; the "Deleted Source" row is seeded with `deleted_at` via raw SQL (no repo method exists) |
| `tests/unit/test_s3_adapter.py` | mocked (`test_put_object_happy_path_unit`, `_delete_object_happy_path_unit`, `_get_object_nosuchkey_raises_key_not_found_unit`) |
| `tests/integration/test_storage_s3.py` | real MinIO via `minio_container` fixture (`tests/conftest.py`, `tests/support/s3_endpoint.py`) — `test_put_object_uploads_bytes`, `_get_object_returns_exact_bytes`, `_delete_object_removes_object`, `_put_object_with_content_type`, `_get_nonexistent_key_raises_domain_error` |

**Zero existing references** to multipart/`UploadFile`/`unicodedata`/sanitize/NFD or a DELETE /sources endpoint anywhere in `apps/backend/src` or tests — fully greenfield surface, clean home for new RED tests (e.g. new `test_source_upload_sanitization.py` for the pure sanitizer, extend `test_api_endpoints.py` / add `test_delete_source_endpoint.py` for the router, extend `test_source_repository.py` for the new repo method).

**Frontend** (Vitest — CONFIRMED **NO Taskfile** in `apps/frontend`; must run via npm from `apps/frontend`: `test`=`vitest run`, `test:coverage`, `typecheck`=`tsc --noEmit`):
- `tests/unit/SourceList.test.tsx` (12 tests incl. the 2 negative delete/edit-absence ones), `tests/unit/SourcesPanel.test.tsx` (9 tests incl. 1 negative delete-controls one), `tests/unit/components/CreateSourceForm.test.tsx`, `tests/unit/components/SourceConfigFields.test.tsx`, `tests/unit/components/SourceTypeSelector.test.tsx`, `tests/unit/lib/api/useSources.test.ts`, `tests/unit/lib/api/useCreateSource.test.ts`, `tests/unit/lib/api/client.test.ts` (needs new FormData/Content-Type cases), `types/api.test.ts` (compile-time type tests via `expectTypeOf`/`@ts-expect-error`, run through vitest).
- Zero existing references to FormData/multipart or a delete-confirmation dialog anywhere in `apps/frontend` (excluding `node_modules`) — also fully greenfield.

## Approaches (Q1 synthesis)

| # | Approach | Pros | Cons | Effort |
|---|---|---|---|---|
| 1 | Router-only, direct `StoragePort` call | matches `sources.py`'s own pattern exactly, zero new files, `get_storage_port` already wired | sanitization/validation logic embedded in the HTTP handler, harder to unit-test in isolation; diverges from the `query.py`/`validate.py` precedent | Low |
| 2 | New `application/use_cases/` orchestrator | matches the OTHER existing precedent; router stays a pure adapter | extra indirection for currently-small logic; S3 `put_object` has no transactional relationship to the Postgres INSERT, so `ingest_document.py`'s "use case owns the transaction" pattern does not map cleanly onto a router-time call | Medium |
| 3 | **RECOMMENDED** — router as composition root (like #1) + pure sanitization/validation function in `application/services/` (mirrors `ChunkingService`) | keeps the router consistent with its OWN existing pattern; isolates the genuinely reusable/testable logic (NFD normalization, size-cap check, key construction) as a pure unit under Strict TDD without inventing a use-case class for a straight-line HTTP handler | still touches `api/routers/sources.py` + a new `application/services/*.py` file | Low-Medium |

## Risks

- **`python-multipart` CONFIRMED ABSENT** from `apps/backend/pyproject.toml` `[project].dependencies`. FastAPI requires it for `UploadFile`/`Form` parsing. Adding it requires regenerating `apps/backend/uv.lock`. The Dockerfile builder stage runs `uv sync --frozen --no-dev` (`Dockerfile:15`) — FAILS if the lock is stale. CI's `lint:backend`/`test:backend` run plain `uv sync` (no `--frozen`) so they would silently re-lock and pass, but `build:api` (`.gitlab/ci/build.yml`, runs only on push to `dev`) uses the Dockerfile directly and WILL fail post-merge if `uv.lock` is not committed alongside the `pyproject.toml` change.
- No Alembic migration needed for `sources.deleted_at` (already exists) — but one is plausible if the design persists an explicit `storage_key` column, or adds a sources-side partial index mirroring `ix_chunks_source_active`. Small/additive/low-risk either way, but budget for the possibility.
- RBAC tier tension (now resolved in favour of `Action.DELETE`, see #1874).
- Existing negative frontend tests + "read-only" docstrings must be explicitly revised, not just supplemented.
- `client.ts`'s unconditional `Content-Type: application/json` must special-case FormData; it is shared by every existing JSON caller, so mistakes here are high-blast-radius — new RED tests in `client.test.ts` first.
- `StoragePort.put_object` takes bytes only (no streaming) — enforce the 25 MiB cap via bounded reading, not trusting `Content-Length`.
- The S3 delete-key problem (`sources.source_url` never populated) is the least trivial part of the change — silent-miss risk if upload-time and delete-time key derivation ever drift.
- **Tool/environment limitation on the exploration run**: only `mem_save` was exposed to that sub-agent (no `mem_search`/`mem_get_observation`/`mem_context`), so "read existing Engram context first" could not be executed — it proceeded on codebase evidence alone. No Write/Edit/Bash either, hence this file was written by `sdd-propose`.

## Ready for Proposal

Yes. Every touched surface is located with `file:line` precision. `sdd-propose` should explicitly resolve: (a) router-vs-use-case split (recommended: router + pure service function), (b) how delete resolves the S3 key (re-read `config.filename` vs. persist explicit `storage_key`), (c) confirm the RBAC tier for the delete gate, (d) which existing negative tests get rewritten vs. removed, (e) add `id` to `SourceSummary`/list SQL as a precondition for any delete UI work.
