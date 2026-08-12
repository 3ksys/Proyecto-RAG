# Design: Web source upload and delete

PRD §4.1 / §4.2 step 2 / §11.3. Proposal: `openspec/changes/web-source-upload-and-delete/proposal.md`.
**Revision 2** — corrective input: `reviews/ledger.json` (frozen). Audit map at the end.

## Technical Approach

Two **additive** endpoints beside the untouched JSON `POST` (`api/routers/sources.py:70-165`), plus a derived-formats endpoint. The router stays composition root; the pure policy (sanitize / cap / key) moves to `application/services/upload_policy.py`. `sources.storage_key` becomes the single recorded fact linking a row to its S3 object. Three mechanisms carry the change and are specified as **invariants with named enforcement**, not conventions: the cap is enforced on the raw ASGI stream (never on `Content-Length`, never after form resolution), the sanitized basename is the *only* filename that ever reaches `config`, and the ingest worker is fenced against a concurrent delete by a row lock.

### Code corrections to the inputs (CODE WINS)

| Input claim | Code |
|---|---|
| `ParserFactory._REGISTRY` | `_REGISTRY` is **module-level** (`parser_factory.py:55-59`), 3 keys. |
| `sources.filename` column (prior revision, `design.md:49,73`) | **Does not exist.** `sources` = id, org_id, project_id, name, source_type, config, source_url, status, version, created_at, deleted_at (`versions/20260605_0001_b3c4d5e6f7a8_create_sources_chunks.py`). Delete must `RETURNING storage_key, source_type, config->>'filename'`. |
| `503` for storage failure (prior revision, `design.md:61`) | **Unreachable as written.** `_GENERIC_HTTP_DETAIL`/`_TITLES` (`error_handlers.py:66-76,181-191`) whitelist 400/401/403/404/405/409/410/415/429 only, and the 503 handler is **type**-based for `LLMError`/`EmbeddingAdapterError` with AI-specific Spanish wording (`_GENERIC_503_DETAIL`, `error_handlers.py:54-56,220-243`). Storage/search failures therefore surface as the **500 catch-all RFC7807** (`error_handlers.py:250-265`). Only **413** is added to the whitelist; 415 already exists. |
| JSON `manual` can be dropped | **No** (frozen decision 2). `ManualConfig` and `api/schemas/source_config.py` stay **byte-unchanged**. |
| `SearchPort` provider named `get_search_port` | Real name is **`get_search_adapter()`** (`api/dependencies/__init__.py:399-414`, `lru_cache` singleton, used by `query.py:75`, `validate.py:74`). |
| No global auth middleware | Confirmed: `main.py:84-95` = CORS + OTel only; auth is per-route `Depends(get_current_claims)` inside `require()`. A route without `require()` is **public**. Decides D3. |
| BM25 hits re-hydrated from PG | No — returned from OpenSearch `_source` (`opensearch_adapter.py:336`). A surviving OpenSearch doc = deleted text still retrievable. Decides D6. |
| `UnsupportedFormatError` message | Hardcodes the 3 MIME types in prose (`parser_factory.py:45-50`) — a 4th registry duplication. Rebuild it from `sorted(_REGISTRY)` (frozen decision 10: new formats must stay cheap). |

## Invariants (load-bearing — each has a named enforcer and a RED test)

| # | Invariant | Enforced by | Fails today as |
|---|---|---|---|
| **I-1** | No more than `upload_max_bytes` of request body is ever consumed, buffered, or spooled. | Bounded drain of `request.stream()` in the router; **no `File(...)`/`Form(...)` parameter anywhere on the route** (D7). | SEV-001 — silent, behind a green `413` test |
| **I-2** | `storage_key == f"{org_id}/{source_id}/{config['filename']}"`, byte-identical to `ingest_document.py:137`'s `canonical_key` and to `workers/ingest.py:160`'s legacy derivation. | Both built from the same `safe_name` via `build_raw_storage_key`; `config` built through `ManualConfig(...)` (D10). | SEV-002 — two S3 objects, purge hits one, `204` |
| **I-3** | No ingest job writes chunks / OpenSearch docs / S3 objects for a source whose `deleted_at` is set. | `SELECT deleted_at … FOR UPDATE` fence before `persist_chunks` + cheap pre-read before `get_object` (D8), plus the step-3 no-op guard (D9). | SEV-003 — fully retrievable "deleted" document |
| **I-4** | The selected `File` reaches the mutation; `SourceConfig`/`ManualConfig` and the 4 JSON types' prop types are unchanged. | New `onFileChange`/`selectedFileName` props on `SourceConfigFields`; `File` held in separate organism state (D11). | SEV-004 — typechecks, sends `C:\fakepath\…`, 422 |

## Architecture Decisions

| # | Fork | Choice | Rejected alternative | Rationale |
|---|---|---|---|---|
| **D1** | Persist `storage_key`? | **Yes** — additive `sources.storage_key text NULL`, written at upload, read back by delete. `Source` entity gains `storage_key: str | None = None` **declared LAST** (`domain/entities/source.py:21-27` has 7 required fields and no defaults; a bare field would break `api/routers/sources.py:127` for **all five** types and `test_source_repository.py:146-162`). | Re-derive `{org}/{sid}/{config->>'filename'}` at delete time. | Purge is irreversible and `delete_object` is silently idempotent on a miss. Re-derivation would still have to persist the *sanitized* name in unindexed jsonb with a function in between, and leaves 3 derivation sites (router, worker, delete). Persisting collapses it to 1; I-2 collapses the worker's to the same string. Legacy rows (NULL) keep the derived fallback. |
| **D2** | Router vs use case | **Router as composition root** (mirrors `create_source`, same file) + **pure** `application/services/upload_policy.py`. The bounded-read loop stays in the router: it needs `request.stream()`. | `application/use_cases/UploadSourceUseCase`. | `put_object` has no transactional relationship to the PG INSERT, so `query.py`/`validate.py`'s "use case owns the transaction" shape does not map. Import-linter constrains only domain/application/ports/rag (`pyproject.toml:167-252`) — `api/` is unrestricted. Keeping Starlette types out of `application/` is why only the pure part moves; under Strict TDD sanitizer/key/cap are RED-testable with zero FastAPI wiring. |
| **D3** | Formats endpoint | **`GET /projects/{project_id}/sources/formats`**, `require(Action.READ)`, `200 {formats:[{content_type,label,extensions[]}], max_bytes}`. Registry read through injected `get_parser_factory()`. | Unscoped `GET /sources/formats`. | With no global auth middleware an unscoped route is either public (leaks the ingestion surface) or the app's first auth-without-RBAC route — the fail-open shape guarded by `test_no_protected_endpoint_allows_optional_project_id` (`test_require_dependency.py:512`). Project scoping satisfies the guardrail for free; `max_bytes` single-sources the cap. |
| **D4** | Upload atomicity | **validate → bounded read → parse → `put_object` → INSERT → enqueue**, with a compensation on enqueue failure (D12). Accepted failure mode: *orphaned S3 object*; never an orphaned row, never a job for a missing object. `enqueue` passes the real `storage_key` (today hardcoded `None`, `sources.py:161`). | INSERT first, then S3. | INSERT-first re-opens the exact root cause (row without object → worker burns `max_tries=4` → `failed`). `source_id` is `uuid4()`'d before any I/O (`sources.py:118`), so the key is free to build pre-INSERT. |
| **D5** | JSON path | `POST /projects/{project_id}/sources`, `ManualConfig` and `api/schemas/source_config.py` **untouched**; upload is a separate operation. | Reject `type:"manual"` on the JSON route. | Frozen decision 2 + ~10 tests and `scripts/seed_source.py:152`. **Knowingly retained defect**: a JSON-created `manual` row still ends `failed` (no object to `get_object`). Recorded here so a later change deprecates it deliberately; see the proposal retractions below. |
| **D6** | Delete ordering & idempotency | **DB txn (source `UPDATE … RETURNING` → chunks) → OpenSearch → S3.** SQL uses `SET deleted_at = COALESCE(deleted_at, now())` **without** `AND deleted_at IS NULL`, so a repeat DELETE returns the same ref (original timestamp preserved) and **re-runs both purges** → `204`. Row absent / other tenant → `RETURNING` empty → `404`. | `AND deleted_at IS NULL` → `404` on the second call. | A failed OpenSearch purge is a *content leak* (`_source` is authoritative for BM25). With a `404` second call the leak is permanently unrecoverable; the idempotent retry **is** the recovery path (D13). Both purges are already idempotent. DB-first keeps the purge behind RLS + `project_id`, closing an IDOR on `delete_by_term`. |
| **D7** | **How the 25 MiB cap is enforced** (SEV-001) | **Buffer-then-parse on the raw stream.** The route declares `request: Request` and **no `File(...)`/`Form(...)`**, so `body_field` is `None` and FastAPI never touches the body (`fastapi/routing.py:404` gates `await request.form()` behind `if body_field:`). The handler drains `request.stream()` into a `bytearray`, calling `assert_within_limit(len(buf), limit)` after every chunk, then parses the already-bounded bytes with `starlette.formparsers.MultiPartParser(request.headers, _once(bytes(buf)))` inside `try/finally: await form.close()`. `Content-Length` is a **non-authoritative pre-reject** only. | (a) `file: UploadFile = File(...)` — **rejected, it is the bug**: starlette spools every file part to `SpooledTemporaryFile(max_size=1MB)` that rolls to disk and its `max_part_size` check is unreachable for file parts (`formparsers.py:126,160-165,209`), with no ingress body limit in the repo → a 50 GB body lands on the pod's disk before any check. (b) Counting wrapper generator feeding the parser incrementally. (c) ASGI byte-counting middleware. | (b) still lets up to `limit` bytes spool before aborting, and cleanup requires raising a `MultiPartException` subclass (only that type triggers `formparsers.py:270-274`'s file close) — a weaker proof and Starlette-private coupling. (c) is app-wide blast radius for one route. The chosen shape writes **zero** bytes to disk on the oversize path, so the required proof ("the body never lands") is directly assertable. `StoragePort.put_object(data: bytes)` (`storage_port.py:74-81`) has no streaming variant, so a full in-RAM copy is mandatory downstream anyway — streaming buys nothing. **Stated resource bound**: peak ≈ 2×`limit` RAM (drain buffer + `await upload.read()`) plus ≤`limit` on disk (spool), released after `put_object`; today's bound is *unbounded*. OpenAPI loses the auto-generated multipart body schema → supply `openapi_extra={"requestBody": …}` on the decorator. |
| **D8** | **Delete↔ingest fence** (SEV-003) | Two fences inside the worker's existing `session.begin()` (`workers/ingest.py:186-245`), both via one new port method `ChunkRepositoryPort.is_source_deleted(source_id, *, lock: bool)`: **Fence A** `lock=False` at the top of `IngestDocumentUseCase.execute()` (before `get_object`) — cheap, no blocking. **Fence B** `lock=True` → `SELECT deleted_at FROM sources WHERE id=:id FOR UPDATE` immediately before `persist_chunks`. On either hit: **return early, write NO status** (the row is deleted; a status write is noise) and the worker returns `{"status":"aborted_source_deleted"}` **without raising**, so arq does not retry and the dead-letter wrapper does not fire. The delete's `UPDATE sources` takes the conflicting row lock. | (a) Advisory lock. (b) `deleted_at IS NULL` guard inside `persist_chunks`. (c) Nothing (status quo). | (c) is the finding: today a delete committed between `get_object` and `persist_chunks` ends with active chunks (the composite FK still resolves — the delete is *soft*), OpenSearch re-indexed and `status='completed'`, i.e. a fully retrievable "deleted" document, and because the row is hidden by `sources.py:182` the D6 retry is unreachable through the product. (b) does not fence OpenSearch or S3. (a) invents a mechanism where a row lock already exists. `ChunkRepositoryPort` is the right home: it already owns three `sources`-table operations (`update_source_status`, `bump_source_version`, `get_source_version`, port lines 42-97). **Stated cost**: DELETE can block for the tail of an in-flight ingest txn (the OpenSearch index loop runs inside it, `ingest_document.py:229-267`). Accepted at current scale. |
| **D9** | Ingest step 3 double-write (SEV-002, defense in depth) | Guard it: `if canonical_key != storage_key: await put_object(...)` (`ingest_document.py:136-143`). | Leave it unconditional. | **Verified no-op today**: `canonical_key` (`:137`) and `effective_storage_key` (`workers/ingest.py:160`) are built from the same `org_id`/`source_id`/`config['filename']` for all five types because the router hardcodes `storage_key=None` (`sources.py:161`) — the step re-writes the exact key it just read. With I-2 it stays a no-op for uploads. The guard costs one comparison and removes the only path that could re-create a purged raw object after Fence A. |
| **D10** | What upload writes into `config` (SEV-002) | `config_dict = ManualConfig(type="manual", filename=safe_name, content_type=content_type).model_dump()` — the **sanitized basename**, and the schema class is reused, not modified. The row, the queue payload and `storage_key` all derive from that single `safe_name`. | Store the browser-supplied filename; store nothing. | The worker reads `config.get("filename")` raw (`workers/ingest.py:112`) and feeds it to `canonical_key`. A raw `config['filename']` + a sanitized `storage_key` produces **two** distinct objects for a real name like `3ksys - Moova - … (BRD-DEV-006).pdf`; DELETE purges one, `delete_object` is silently idempotent on the miss, and the document survives behind a `204` with no log line. Routing through `ManualConfig` makes shape parity with the JSON path structural instead of asserted. |
| **D11** | Where the `File` lives (SEV-004) | **New, additive props** on `SourceConfigFields`: `onFileChange?: (file: File \| null) => void` and `selectedFileName?: string`. `onChange`/`values` stay `Record<string,string>` (they still carry `content_type`). The `File` lives in `CreateSourceForm` as `useState<File \| null>(null)`. `REQUIRED_CONFIG_FIELDS.manual` becomes `["content_type"]` plus a separate file-present check (`CreateSourceForm.tsx:39,81-85`); `buildConfig()`'s `manual` branch (`:105-110`) becomes unreachable on the upload path and is left in place for type exhaustiveness. | Widen `values`/`onChange` to `string \| File`. | `SourceConfigFields`' only upward channel is `onChange(config: Partial<SourceConfig>)` with `values?: Partial<Record<string,string>>` (`:18-25`) and its handler reads `e.target.value` (`:67-71`); the organism funnels it through `useState<Record<string,string>>` (`:53`) with a cast at `:134`, and every `SourceConfig` member is string-valued (`types/api.ts:120-135`). The obvious implementation therefore typechecks, runs, and silently sends the `C:\fakepath\…` string → FormData with no file part → 422. Widening the union mutates the prop types the 4 JSON types render through, which frozen decision 2 protects. |
| **D12** | Enqueue failure after commit (third interleaving) | Compensate: catch the `enqueue` exception, mark the row `failed` with the error in a **second committed txn** via `SQLAChunkRepository(conn).update_source_status(...)` (mirrors `workers/ingest.py:257-265`), then re-raise → 500. The S3 object is left (D4's accepted orphan). | Accept it in writing. | `source_repository.py:63` hardcodes `status='queued'`, so an un-compensated failure leaves row + object + no job **indistinguishable from a slow queue**, forever. A `failed` row is visible in the list and removable with the new DELETE (proposal question round #1). No new port method: `api/` may construct infra directly. |
| **D13** | Post-commit purge failure contract | OpenSearch or S3 purge raising **after** the DB commit propagates → **500 RFC7807** (`error_handlers.py:250-265`) plus an `ERROR` log carrying `source_id`, index, bucket and key. Explicitly **NOT** the ingest best-effort swallow (`ingest_document.py:261-267`). Recovery = **re-issue the same DELETE** (idempotent by D6) — it does not require the row to still be listed, only the `source_id` the caller already holds. Frontend: on error do **not** invalidate the list, keep the dialog open with a retry bound to the same id. | Best-effort swallow + `204`; a reconciliation job. | D6 itself calls the OpenSearch step leak-critical; a `204` over a failed purge is the silent-leak shape this review exists to remove. A reconciliation job is a separate change (see Open Questions). |

Multi-tenancy: every statement runs inside `session.begin()` after `set_tenant_guc`; `org_id` from claims only; the key prefix is `{org_id}/…` and the sanitizer rejects traversal, so no cross-org key is reachable. RBAC: upload = `Action.WRITE`, delete = `Action.DELETE` (org_admin + project_manager only — first router use of that tier), formats = `Action.READ`.

## Data Flow

Upload:

    Browser      client.ts        POST …/sources/upload                     policy   S3    PG   Arq
      │ FormData ──→ │ (no Content-Type) ──→ │
      │                                     │─ Content-Length > cap ⇒ 413 (pre-reject, non-authoritative)
      │                                     │─ async for chunk in request.stream():
      │                                     │     buf += chunk; assert_within_limit ⇒ 413   ◀── I-1
      │                                     │─ MultiPartParser(headers, once(buf)).parse()  (finally: form.close())
      │                                     │─ missing/typo'd part ⇒ 422
      │                                     │─ content_type ∉ registry ⇒ 415
      │                                     │─ safe_name = sanitize(part.filename); key = build(org, sid, safe_name)
      │                                     │─ config = ManualConfig(filename=safe_name, …)  ◀── I-2
      │                                     │─ put_object(raw_bucket, key) ──→ │
      │                                     │─ INSERT (storage_key=key) ────────────→ │
      │                                     │─ enqueue(storage_key=key) ─────────────────→ │
      │                                     │     on raise ⇒ status=failed (2nd txn) + 500  ◀── D12
      │ ←── 201 {source_id, job_id,"queued"}│

Delete:

    DELETE …/sources/{source_id}   [require(Action.DELETE)]
      │ txn + GUC: UPDATE sources SET deleted_at = COALESCE(deleted_at, now())
      │              WHERE id=:sid AND project_id=:pid
      │              RETURNING storage_key, source_type, config->>'filename'   → empty ⇒ 404
      │            soft_delete_active_chunks(source_id)
      │ commit  (releases the row lock D8's Fence B contends for)
      │ delete_by_term(DEFAULT_INDEX, "source_id", sid)      ← leak-critical, raise ⇒ 500 + ERROR log
      │ delete_object(settings.storage_bucket_raw, key)      key = storage_key or f"{org}/{sid}/{legacy_filename}"
      │                                                      both NULL ⇒ skip + WARN (nothing to purge)
      └→ 204

Fence interleaving (D8), exhaustive:

| Interleaving | Outcome |
|---|---|
| Delete commits before Fence A | Abort before `get_object`. No S3 write, no chunks, no OpenSearch, status untouched. |
| Delete commits between A and B | Fence B's `FOR UPDATE` re-read sees `deleted_at`; abort before `persist_chunks`. D9's guard means step 3 wrote nothing. |
| Delete's `UPDATE` blocks on Fence B's lock | Worker commits chunks + index + `completed`; the delete txn then soft-deletes exactly those chunks and purges the index by `source_id` and the object. Correct end state — this is why D6 is DB-first. |
| Fence B blocks on the delete's lock | Worker resumes after the delete commits, sees `deleted_at`, aborts. |

## Interfaces / Contracts

```python
# POST /projects/{project_id}/sources/upload — multipart/form-data → 201 CreateSourceResponse
#   parts: name (str), content_type (str), file (file part)   ← NO File(...)/Form(...) params (D7)
#   handler signature: (project_id: str, request: Request,
#                       claims = Depends(require(Action.WRITE)),
#                       queue = Depends(get_queue_port), storage = Depends(get_storage_port),
#                       parsers = Depends(get_parser_factory), sm = Depends(get_sessionmaker))
#   401 · 403 · 413 (> UPLOAD_MAX_BYTES) · 415 (content_type ∉ _REGISTRY) · 422 (missing part) · 500 (storage/queue)
# DELETE /projects/{project_id}/sources/{source_id} → 204 | 401 | 403 | 404 | 500 (purge)
#   extra deps: search = Depends(get_search_adapter), storage = Depends(get_storage_port)
# GET    /projects/{project_id}/sources/formats     → 200 | 401 | 403

# application/services/upload_policy.py  (PURE — no I/O, no Starlette, no FastAPI)
def sanitize_filename(raw: str) -> str: ...   # basename only, NFD→strip Mn, [^A-Za-z0-9._-]→'_',
                                              # collapse, keep extension, truncate, ''→'upload'
def build_raw_storage_key(org_id: str, source_id: str, filename: str) -> str: ...   # f"{org}/{sid}/{filename}"
def assert_within_limit(read_so_far: int, limit: int) -> None: ...  # raises UploadTooLargeError

# ports/source_repository_port.py  (+1 method, +1 dataclass; insert() persists storage_key)
@dataclass(frozen=True)
class DeletedSourceRef:
    storage_key: str | None
    source_type: str
    legacy_filename: str | None      # config->>'filename' — NO sanitizer in this path
async def soft_delete(self, source_id: SourceId, project_id: ProjectId) -> DeletedSourceRef | None: ...

# ports/chunk_repository_port.py  (+1 method — D8 fence)
async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool: ...
    # lock=True ⇒ SELECT deleted_at FROM sources WHERE id=:id FOR UPDATE (caller owns the txn)

# api/dependencies/__init__.py  (+1 provider — one composition root for the registry)
@lru_cache(maxsize=1)
def get_parser_factory() -> ParserFactory: ...   # mirrors get_storage_port:238-239 / get_search_adapter:399-400

# infrastructure/parsers/parser_factory.py
def list_supported_types(self) -> list[str]: return sorted(_REGISTRY)
```

**Named authorities** (router and RED tests import the *same* symbol — no literals in tests):

| Value | Authority | Not |
|---|---|---|
| raw bucket | `get_settings().storage_bucket_raw` (`api/settings.py:199`; the worker already does this, `workers/ingest.py:223`) | `ingest_document._RAW_BUCKET` (private, `:50`) |
| OpenSearch index | `infrastructure/adapters/search/opensearch_adapter.DEFAULT_INDEX` (`:37`, public) | `ingest_document._OPENSEARCH_INDEX` (private, `:53`) or a literal |
| size cap | `get_settings().upload_max_bytes` — read **inline** in the router (`get_settings()`, matching `workers/ingest.py:223`), not injected: `tests/conftest.py:252-267` already clears its `lru_cache` autouse, so `monkeypatch.setenv("UPLOAD_MAX_BYTES", "512")` works with zero fixture plumbing. No 25 MiB fixture exists or is created. |
| format list | module-level `_REGISTRY` via injected `get_parser_factory()` | any frontend or schema copy |

Reused unchanged: `StoragePort.put_object/delete_object`, `SearchPort.delete_by_term`, `ChunkRepositoryPort.soft_delete_active_chunks/update_source_status`, `get_storage_port()` (`:238-258`), `get_search_adapter()` (`:399-414`), `require(Action)`, `set_tenant_guc`, `ui/dialog.tsx`, `api/schemas/source_config.py`. Not used: `bump_source_version` (re-ingest concern).

`SourceSummary` / `_LIST_SOURCES_SQL`: append `s.id::text` **last** (`sources.py:172-186` → `row[4]`) so every existing positional mapping shifts by nothing.

`client.ts:57-60` → `const isFormData = init.body instanceof FormData;` then spread `isFormData ? {} : {"Content-Type":"application/json"}` **before** `init.headers`, so explicit caller headers still win and every JSON caller stays byte-identical. The 401 dev-retry reuses the same `headers` object; a `FormData` body is re-sendable, unlike a stream.

## File Changes

| File | Action | What |
|---|---|---|
| `…/postgres/versions/{rev}_add_sources_storage_key.py` | Create | `ADD COLUMN storage_key text NULL`; `downgrade()` drops it |
| `application/services/upload_policy.py` | Create | pure sanitize / key / cap + `UploadTooLargeError`, `UnsupportedUploadTypeError` |
| `api/schemas/formats.py` | Create | `SupportedFormat`, `SupportedFormatsResponse`, `_FORMAT_META: dict[str, tuple[str, tuple[str, ...]]]` (label + extensions). Runtime degrades on a missing key (`label = content_type`, `extensions = []`); the **contract test** is the drift gate, not a 500. |
| `api/routers/sources.py` | Modify | upload op, delete op, formats op, `s.id::text` in list SQL, response-shape docstring (`:221-223`) |
| `api/schemas/sources.py` | Modify | `SourceSummary.id`; the 4-field docstring at `:54-73` becomes 5 |
| `api/dependencies/__init__.py` | Modify | `get_parser_factory()` |
| `api/error_handlers.py` | Modify | **413 only**, in `_TITLES` + `_GENERIC_HTTP_DETAIL` (generic wording — the limit lives in `max_bytes`) |
| `api/settings.py` | Modify | `upload_max_bytes: int = 26_214_400` (`UPLOAD_MAX_BYTES`) |
| `domain/entities/source.py` | Modify | `storage_key: str \| None = None` **last** |
| `ports/source_repository_port.py`, `…/postgres/source_repository.py` | Modify | `storage_key` in INSERT; `soft_delete()` + `DeletedSourceRef` |
| `ports/chunk_repository_port.py`, `…/postgres/chunk_repository.py` | Modify | `is_source_deleted(source_id, *, lock)` |
| `application/use_cases/ingest_document.py` | Modify | Fence A + Fence B (D8); step-3 guard (D9) |
| `infrastructure/workers/ingest.py` | Modify | return `aborted_source_deleted` without raising |
| `infrastructure/parsers/parser_factory.py` | Modify | `list_supported_types()`; `UnsupportedFormatError` message from `sorted(_REGISTRY)` |
| `pyproject.toml` + `uv.lock` | Modify | `python-multipart` in **`[project].dependencies`** (runtime), same commit |
| `lib/api/client.ts` | Modify | FormData branch |
| `lib/api/useUploadSource.ts`, `useDeleteSource.ts`, `useSupportedFormats.ts` | Create | mutations + query; delete invalidates `["sources", projectId]` on success only |
| `components/molecules/DeleteConfirmDialog.tsx` | Create | pure molecule over `ui/dialog.tsx` |
| `components/molecules/SourceList.tsx` | Modify | key by `id`; optional `onRequestDelete?(source)` — button renders **only** when the prop is passed; stays pure; read-only docstrings at `:7,20,153` revised |
| `components/organisms/SourcesPanel.tsx` | Modify | owns `useCan("DELETE", projectId ?? "")` (`projectId` is already a prop, `:29-41`; the signature is `useCan(action, projectId)`, `useCan.ts:79`, and `canDo` fails closed without a matching projectId), dialog state, `useDeleteSource`; read-only docstring revised |
| `components/molecules/SourceConfigFields.tsx` | Modify | manual branch: file input + `<select>` from a `formats` **prop**; new `onFileChange`/`selectedFileName` props (D11) |
| `components/organisms/CreateSourceForm.tsx` | Modify | `useState<File \| null>`, `REQUIRED_CONFIG_FIELDS.manual = ["content_type"]` + file check, manual → `useUploadSource`, other 4 → `useCreateSource` untouched; owns `useSupportedFormats()` |
| `types/api.ts` | Modify | `SourceSummary.id`, `SupportedFormatsResponse` |

## Testing Strategy (Strict TDD — RED order)

**Backend** (`task backend:test`)

| # | Suite | RED assertions |
|---|---|---|
| 1 | `tests/unit/test_upload_policy.py` **new** | diacritics; the real `3ksys … (BRD-DEV-006).pdf`; traversal (`../../evil.pdf`, `a/b.pdf`, `..\x.pdf`); dotfile/empty; truncation keeps the extension; key shape; cap at `limit∓1` |
| 2 | `tests/unit/test_text_parsers.py` **extend** | `list_supported_types() == sorted(_REGISTRY)`; `UnsupportedFormatError` message lists exactly the registry keys |
| 3 | `tests/unit/test_formats_contract.py` **new** | over the **REAL** `_REGISTRY`: every key has a non-empty label **and** a non-empty `extensions` tuple in `_FORMAT_META`, plus the non-vacuity guard `assert derived_set` copied from `tests/unit/test_fake_llm_contract.py`. This is the gate that makes adding XLSX (frozen decision 10) fail CI instead of shipping a 65-char raw MIME as a label and an `accept` filter missing `.xlsx`. |
| 4 | `tests/unit/test_rfc7807_handlers.py` **extend** | 413 whitelisted (title + generic detail, no leak); a raised `StorageError` renders the 500 RFC7807 problem, not `detail:"HTTP Error"` |
| 5 | `tests/unit/test_formats_endpoint.py` **new** | shape, `max_bytes`, 401, viewer 200; registry supplied via `app.dependency_overrides[get_parser_factory]` (a fake with one bogus MIME) — the assertion is *derivation*, and #3 covers the real registry |
| 6 | `tests/unit/test_upload_bounded_read.py` **new — the SEV-001 proof** | drive `api.main.app` at the **ASGI level** with a hand-written `receive` that yields 1 MiB `http.request` chunks and counts bytes handed over. Assert (a) response 413, (b) bytes consumed ≤ `cap + one chunk`, (c) `tempfile.SpooledTemporaryFile` was **never instantiated** (monkeypatched counter). A `413 on limit+1` test alone PASSES with the broken `File(...)` placement and is therefore not accepted as proof. Also: `Content-Length: 1` with a 10 MiB body still hits the cap (header never trusted to accept). |
| 7 | `tests/unit/test_list_sources_endpoint.py` **revise** | `id` in the payload (fixture tuples gain `row[4]`) |
| 8 | `tests/integration/test_source_repository.py` **extend** | `insert` persists `storage_key`; `soft_delete` returns the ref, re-call preserves the timestamp, returns `None` for another tenant (RLS), returns `legacy_filename` from `config->>'filename'` when `storage_key IS NULL`; `is_source_deleted(lock=True)` reflects a committed delete. Uses the module-local `pg_container` + `_seed_tenants` pattern already there (`:63-131`). |
| 9 | `tests/integration/test_upload_source_endpoint.py` **new** | Own module-scoped `pg_container` (same pattern as #8) + a `upload_client` fixture: real `api.main.app`, `app.dependency_overrides` for `get_sessionmaker`, `get_storage_port` (recording fake that **LISTS** keys), `get_queue_port`, `get_parser_factory`. Asserts: 201; **exactly ONE key in the raw bucket** and it equals both `sources.storage_key` and `f"{org}/{sid}/{config->>'filename'}"` (**I-2 proof — key listing, not "a call happened"**); `put_object` happened **before** the row was visible; storage raises → **zero rows**; queue raises → 500 **and** `status='failed'` (D12); 415; 413; 422; 403 viewer; 401. `UPLOAD_MAX_BYTES` monkeypatched to a few hundred bytes — exact-boundary cases stay in #1. |
| 10 | `tests/integration/test_delete_source_endpoint.py` **new** | Same fixture shape + recording `get_search_adapter`. 204 + `deleted_at` set + chunks soft-deleted + `delete_by_term(DEFAULT_INDEX, …)` + **zero keys in the raw bucket afterwards**; repeat DELETE → 204, timestamp unchanged, both purges re-run; 404 unknown; **403 for analyst/qa** (the `Action.DELETE` tier) and viewer; 401; legacy `storage_key IS NULL` → the derived key is passed to `delete_object` **byte-identical to `workers/ingest.py:155-160`** — assert the exact string for a diacritic+space+parenthesis name, proving the sanitizer is **not** in that path; OpenSearch purge raises → 500, not 204 (D13). |
| 11 | `tests/integration/test_ingest_delete_race.py` **new — the SEV-003 proof** | Two real concurrent PG txns: worker txn passes Fence A, delete txn commits, worker reaches Fence B → aborts with **no chunks, no OpenSearch docs, no S3 object, status untouched**, and **no exception raised** (no arq retry). Reverse order: delete blocks on Fence B, then cleans up the worker's committed chunks/docs/object. |
| 12 | RBAC fixture | `tests/conftest.py` gains shared `make_claims(...)` / `make_auth_override(...)` factories (promoted from the copies in `tests/integration/test_api_endpoints.py` and `tests/unit/test_list_sources_endpoint.py`); #10's `pm_client` uses `roles={project_id:"project_manager"}`. **Additive only** — the existing in-file copies are left in place; de-duplicating them is a separate refactor. Needed because no Claims/TestClient fixture exists in conftest, the three in-file clients (`:289` analyst, `:307` viewer, `:325` no-auth) cover only 403/401, and the only `project_manager` coverage over the wire (`test_auth_e2e.py`) runs against a **synthetic** app, not `api/main.py`. |
| 13 | `tests/integration/test_api_endpoints.py` **extend, contract-only** | The existing create-source suite stays **untouched** (the compat proof). `_make_mock_sessionmaker` (`:233-252`) stubs only `fetchall() -> []` and the `client` fixture never yields `mock_sm`, so it can serve **only** 401/403/415/422 shape cases — every state/ordering assertion lives in #9/#10/#11 on real Postgres. |
| 14 | `tests/integration/test_list_sources_rls.py` **revise** | It declares its **own** copy of `_LIST_SOURCES_SQL` at `:63` ("must match the implementation in routers/sources.py") and drives 10+ RLS/chunk_count assertions positionally through it (`:336-501`). **Import the router constant** instead of re-declaring it; otherwise the copy selects 4 columns while production selects 5 and the only real-Postgres proof of the list query — including the `deleted_at` filtering DELETE depends on — silently stops covering the shipped SQL. |
| 15 | Gates | re-run `test_require_dependency.py` guardrail + `uv run lint-imports` (3/3) |

**Frontend** — run `npm test` (`vitest run`), `npm run typecheck`, **and `npm run test:coverage`**. Correction: the "80% hard gate" claim is **false** — CI runs `npm test` with no coverage (`.gitlab/ci/test.yml:123`) and the vitest thresholds only evaluate under `npm run test:coverage` (`package.json:14`). Without that explicit step a missing `DeleteConfirmDialog`/hook test is caught by nothing.

1. `tests/unit/lib/api/client.test.ts` **extend** — FormData ⇒ no `Content-Type`; JSON still `application/json` (regression); explicit header wins; `Authorization` in both. 2. `SourceConfigFields.test.tsx` **revise** — **selecting a file calls `onFileChange` with the `File` instance, never `onChange` with a path string** (the SEV-004 proof); `<select>` + file input replace the free-text `content_type`. 3. `CreateSourceForm.test.tsx` **revise** — manual → upload hook with a real `File` in the FormData; other 4 unchanged. 4. `useSupportedFormats.test.ts`, 5. `useUploadSource.test.ts` (FormData parts, path, no manual `Content-Type`), 6. `useDeleteSource.test.ts` (DELETE path, invalidation on success, **no invalidation on error**) — **new**. 7. `molecules/DeleteConfirmDialog.test.tsx` **new**. 8. `SourceList.test.tsx` **revise** — `test_no_delete_button` → *absent without `onRequestDelete`* (+ click passes `source.id`); `test_no_edit_button` stays. 9. `SourcesPanel.test.tsx` **revise** — `test_no_delete_controls_in_success_state` → *hidden without the DELETE tier* (+ visible with it, + confirm calls the mutation).

**`tsc --noEmit` blast radius of the required `SourceSummary.id`** (it *is* a CI gate, `.gitlab/ci/lint.yml:53`; `tsconfig` excludes only `node_modules` and `tests/e2e`). Every annotated literal must gain `id`: `types/api.test-types.ts:299-311` (**this** is the file that breaks — `types/api.test.ts` holds no literal, correcting the prior revision), `tests/unit/DocumentsSidebar.test.tsx:67`, `tests/unit/lib/api/useSources.test.ts:56`, `tests/unit/SourceList.test.tsx:29`, `tests/unit/SourcesPanel.test.tsx:53`. The three `@ts-expect-error` fixtures at `api.test-types.ts:330,334,338` must be restated **with `id` present** so they keep failing for their intended reason.

## Threat Matrix

`references/threat-matrix.md` rows are Git/shell/subprocess/PR-automation/executable-classification boundaries — **N/A**: this change adds none of them. The real adversarial surface is upload input, and every row below has a named RED test above.

| Vector | Behavior | Proof |
|---|---|---|
| Oversize body / lying `Content-Length` | Cap enforced on the raw stream; header only pre-rejects | #6 |
| Path traversal into another org's prefix | `sanitize_filename` basenames + whitelists; key prefix is `{org_id}/` from claims | #1 |
| MIME spoofing | Declared `content_type` is authoritative and registry-validated; magic-byte sniffing out of scope — a mismatch becomes a caught `ParseError` → `failed` with a message (`ingest_document.py:149-155`) | #1, #9 |
| Cross-tenant delete (IDOR on `delete_by_term`) | Purge runs only after an RLS+`project_id`-scoped `RETURNING` (D6) | #10 |
| Delete/ingest race | D8 fences | #11 |

## Migration / Rollout

**One additive migration**: `sources.storage_key text NULL` in `…/infrastructure/persistence/postgres/versions/` (there is no `apps/backend/alembic/`). Nullable, no backfill, no destructive DDL; `downgrade()` drops a column no released code reads. `sources.deleted_at` already exists (`20260605_0001_…:67`) — no migration for soft delete. No sources-side partial index (not load-bearing at current scale).

**`python-multipart` must be in `[project].dependencies` (runtime), not a dev group.** Mechanism correction vs. the ledger: because D7 removes `File(...)`/`Form(...)`, FastAPI's `ensure_multipart_is_installed()` no longer fires at route construction, so the failure moves *later* and gets *quieter* — a dev-group placement would pass CI **and start clean** and only fail on the first real upload at `formparsers.py:140`'s assert. The required placement is therefore unchanged and the argument is stronger. Upside of the same change: importing the router no longer needs the package, so the first commit declaring the route does **not** redden the whole suite — only the upload tests. Commit `pyproject.toml` + `uv.lock` together (`apps/backend/Dockerfile:15` runs `uv sync --frozen --no-dev`; CI's plain `uv sync` masks a stale lock).

Ship backend before frontend.

**Proposal retractions** (frozen decision 2 wins; recorded so nothing downstream re-derives them): `proposal.md:35`'s modified capability *"`source-config-schema`: manual accepts a file part"* is **RETRACTED** — `api/schemas/source_config.py` is untouched. `proposal.md:89` *"No code path can create a sources row whose S3 object is absent"* is **rescoped to the upload endpoint**; the JSON `manual` route knowingly retains that failure (D5).

**Rollback**: revert both sides independently, then the migration downgrade. **Deletion is NOT restorable** — `deleted_at = NULL` restores the row and its chunks but the raw object is gone, so re-ingestion requires re-upload. It is also **not compliance-grade erasure**: chunk text survives under `deleted_at`; a hard PG purge is an explicit non-goal.

## Open Questions

- [ ] No S3 lifecycle rule reclaims objects orphaned by a `put_object`-then-INSERT/enqueue failure (D4/D12's accepted failure mode) or by a delete whose S3 purge 500s (D13). Follow-up change, not a blocker.
- [ ] A storage-specific `503` would need `error_handlers.py` to gain a non-AI 503 detail string; this change deliberately uses the 500 catch-all instead (see corrections table).

---

## Revision 2 — what changed and why

| id | Change |
|---|---|
| **SEV-001** | New **D7**: route declares `request: Request` with **no `File(...)`/`Form(...)`** (verified: `fastapi/routing.py:404` gates `await request.form()` behind `if body_field:`), cap enforced while draining `request.stream()`, parse from already-bounded bytes; `Content-Length` demoted to a pre-reject. New I-1. New test #6 asserts bytes-consumed ≤ cap + one chunk **and zero `SpooledTemporaryFile` instantiations**; the old `413 on limit+1` test is explicitly rejected as insufficient. Rejected alternatives (counting wrapper, ASGI middleware) recorded with reasons, plus the honest 2×cap RAM bound. |
| **SEV-002** | New **D10**: upload writes the **sanitized** basename into `config` via `ManualConfig(...)`, making `storage_key` byte-identical to `ingest_document.py:137`'s `canonical_key` (new I-2). Plus new **D9**: step 3 becomes `if canonical_key != storage_key` — verified a strict no-op for all five types today because `sources.py:161` hardcodes `storage_key=None`. Test #9 proves **exactly one key** by LISTING the fake bucket; #10 proves **zero** after DELETE. |
| **SEV-003** | New **D8**: `ChunkRepositoryPort.is_source_deleted(source_id, *, lock)`; Fence A (plain read, before `get_object`) + Fence B (`SELECT … FOR UPDATE`, before `persist_chunks`); abort writes no status and raises nothing (no arq retry). New I-3, an exhaustive 4-row interleaving table, the stated DELETE-blocking cost, and test #11 (two real concurrent txns, both orders). |
| **SEV-004** | New **D11**: additive `onFileChange`/`selectedFileName` props; `File` in separate `useState<File \| null>` in the organism; `onChange`/`values` stay `Record<string,string>`; `REQUIRED_CONFIG_FIELDS.manual = ["content_type"]` + file check; `buildConfig()`'s manual branch noted unreachable. New I-4. Frontend test #2 asserts `onFileChange` receives the `File` instance, never `onChange` with a path string. |
| **MF-01** | `RETURNING storage_key, source_type, config->>'filename'`; `DeletedSourceRef.filename` renamed `legacy_filename`; the hallucinated `sources.filename` is listed in the corrections table with the full column list. Legacy fallback stated as byte-identical to `workers/ingest.py:155-160` with the **sanitizer explicitly not in the path**, and test #10 asserts the exact key string for a diacritic+space+parenthesis name. Both-NULL case → skip + WARN. |
| **MF-02** | D1 now says `storage_key: str \| None = None` **declared LAST**, citing the 7 required no-default fields and both construction sites (`sources.py:127` for all five types, `test_source_repository.py:146-162`). |
| **MF-03** | One composition root: new `get_parser_factory()` in `api/dependencies/__init__.py` (in the File Changes table, mirroring `get_storage_port:238-239`), injected into both the formats handler and the 415 check; test #5 overrides it, test #3 covers the real registry. |
| **MF-04** | New test #3: contract test over the **real** `_REGISTRY` requiring a non-empty label **and** non-empty `extensions` per key, with the `assert derived_set` non-vacuity guard from `test_fake_llm_contract.py`. Runtime degrades (label = content_type, extensions = []) so a GET never 500s; CI is the drift gate. Bonus: `UnsupportedFormatError`'s hardcoded 3-MIME message (`parser_factory.py:45-50`) is rebuilt from `sorted(_REGISTRY)`. |
| **MF-05** | New "Named authorities" table: raw bucket = `get_settings().storage_bucket_raw` (`settings.py:199`, matching `workers/ingest.py:223`), index = public `opensearch_adapter.DEFAULT_INDEX` (`:37`) — **not** the private `_RAW_BUCKET`/`_OPENSEARCH_INDEX`. Router and RED tests import the same symbol; no literals in tests. |
| **MF-06** | New **D13**: post-commit purge failures propagate to the **500 RFC7807 catch-all** (explicitly not `ingest_document.py:261-267`'s swallow) + ERROR log with source_id/index/bucket/key; recovery = re-issue the same DELETE (idempotent by D6), which needs only the id the caller holds, not a listed row; frontend keeps the dialog open and does not invalidate on error. Also corrected the unreachable `503` claim. |
| **MF-07** | New **D12**: enqueue failure after commit is compensated — mark the row `failed` in a second committed txn (mirroring `workers/ingest.py:257-265`) then 500, because `source_repository.py:63` hardcodes `'queued'` and an un-compensated failure is indistinguishable from a slow queue. Test #9 covers it with a raising queue fake. |
| **MF-08** | Corrected to `types/api.test-types.ts:299-311`; added `tests/unit/DocumentsSidebar.test.tsx:67` and `tests/unit/lib/api/useSources.test.ts:56`; the three `@ts-expect-error` fixtures at `:330,334,338` must be restated **with `id`**; `types/api.test.ts` removed as a claim; `tsc --noEmit` named as a real CI gate (`.gitlab/ci/lint.yml:53`). |
| **MF-09** | New test #14: `tests/integration/test_list_sources_rls.py` must **import** the router's `_LIST_SOURCES_SQL` instead of re-declaring it at `:63`, or its 4-vs-5 column copy silently stops covering the shipped SQL. |
| **MF-10** | `useCan("DELETE", projectId ?? "")` — signature `useCan(action, projectId)` (`useCan.ts:79`), `canDo` fails closed without a matching projectId, `projectId` already a `SourcesPanel` prop (`:29-41`). |
| **MF-11** | New test row #12: `tests/conftest.py` gains shared `make_claims`/`make_auth_override` factories (additively — the in-file copies stay; de-duplication is a separate refactor) and #10 builds `pm_client` with `roles={project_id:"project_manager"}`, because no Claims/TestClient fixture exists in conftest and `test_auth_e2e.py` runs against a synthetic app. |
| **MF-12** | Split by capability: `_make_mock_sessionmaker` (`:233-252`) is restricted to 401/403/415/422 shape cases (#13); **all** state/ordering assertions move to new real-Postgres suites #9/#10/#11 with an `upload_client`/`delete_client` fixture over a module-scoped `pg_container` (the repo's actual pattern — `pg_container` is module-local at `test_source_repository.py:63`, not in conftest) plus `dependency_overrides` for storage/queue/search. SEV-003's proof is impossible on a mock sessionmaker, which settles the choice. |
| **MF-13** | `get_settings()` read **inline** in the router (matching `workers/ingest.py:223`), justified by the autouse `lru_cache` clear at `tests/conftest.py:252-267`; integration tests `monkeypatch.setenv("UPLOAD_MAX_BYTES", …)` down to a few hundred bytes; exact-boundary cases stay in the pure unit test; no 25 MiB fixture. |
| **MF-14** | `python-multipart` placed in `[project].dependencies` with the **mechanism corrected**: D7 removes `File(...)`, so `ensure_multipart_is_installed()` no longer fires at route construction and the failure moves to the first upload request (`formparsers.py:140`) — quieter, same required placement, and the suite no longer reddens at import. Stated in Migration / Rollout. |
| **MF-15** | The "80% hard gate" claim is **retracted** (CI runs `npm test` = `vitest run`, `.gitlab/ci/test.yml:123`; thresholds only under `npm run test:coverage`, `package.json:14`) and `npm run test:coverage` is now an explicit frontend RED-loop step. |
| **MF-16** | D5 keeps the decision and now records the JSON `manual` route as a **knowingly retained failing ingestion path**; `proposal.md:35`'s `source-config-schema` modified-capability claim is explicitly **RETRACTED** and `proposal.md:89` **rescoped to the upload endpoint**, both in Migration / Rollout. |
| **MF-17** | Docstring revisions listed in File Changes: `SourceList.tsx:7,20,153`, `SourcesPanel.tsx`, plus the backend response-shape docs falsified by `id` — `api/routers/sources.py:221-223` and `api/schemas/sources.py:54-73` (4 fields → 5). |

**Preserved untouched**: D1, D2, D3 (including the no-global-auth-middleware rationale) and the **ordering** of D4 (S3 before INSERT) and D6 (DB txn → OpenSearch → S3). D4/D6's mechanisms were repaired (D7–D13); their sequence decisions were not reopened. **DIS-1..DIS-4 were not re-litigated.** No contradiction between the ledger and the code was found; the two mechanism corrections above (MF-14's trigger, the `503` claim) follow from this revision's own changes and from code the ledger did not cover, not from any ledger error.
