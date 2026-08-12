# Tasks: Web source upload and delete

Approved inputs win: design.md (revision 2) owns mechanism, the 4 spec deltas own acceptance criteria. Strict TDD: every task pair is RED (failing test naming the file) → GREEN (implementation). Backend runner `task backend:test` (= `cd apps/backend && uv run pytest -v`); frontend from `apps/frontend`: `npm test`, `npm run typecheck`, `npm run test:coverage`.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | ~2,200–2,600 (authored; excludes `uv.lock`) |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | PR1 → PR2 → PR3 → PR4 → PR5 (backend before frontend, per design.md Rollout) |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending — orchestrator must ask the user before apply |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: pending
400-line budget risk: High

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| 1 | Foundation: migration, settings, entity field, `python-multipart` dep, parser registry enumeration, formats endpoint, list `id` | PR 1 | `cd apps/backend && uv run pytest tests/unit/test_text_parsers.py tests/unit/test_formats_contract.py tests/unit/test_formats_endpoint.py tests/unit/test_list_sources_endpoint.py tests/unit/test_rfc7807_handlers.py -v` | N/A — unit-level fakes/`dependency_overrides` only, no real infra needed | Revert router/schema/migration additions; migration is additive-nullable, safe to leave even if unused |
| 2 | Upload endpoint: policy, `storage_key`, D7/D10/D12, CF-1/CF-3/CF-5, SEV-001 proof | PR 2 | `cd apps/backend && uv run pytest tests/unit/test_upload_policy.py tests/unit/test_upload_bounded_read.py tests/integration/test_upload_source_endpoint.py -v` | Real Postgres via module-scoped `pg_container` (test_upload_source_endpoint.py) | Revert upload route + `upload_policy.py`; migrated column stays unused, harmless |
| 3 | Delete endpoint + D8/D9 fences, CF-2, 4 interleaving tests | PR 3 | `cd apps/backend && uv run pytest tests/integration/test_source_repository.py tests/integration/test_delete_source_endpoint.py tests/integration/test_ingest_delete_race.py tests/integration/test_list_sources_rls.py -v` | Real concurrent Postgres transactions (two connections, explicit lock synchronization) — required, not mockable | Revert delete route + fence checks; fences are defensive-additive, no schema revert needed |
| 4 | Frontend plumbing: `client.ts` FormData branch, types blast radius, 3 new hooks | PR 4 | `cd apps/frontend && npm test -- client.test.ts useSupportedFormats useUploadSource useDeleteSource && npm run typecheck` | N/A — jsdom/vitest, mocked fetch | Revert `client.ts` branch + new hook files; independent of UI components |
| 5 | Frontend UI: DeleteConfirmDialog, SourceConfigFields, CreateSourceForm, SourceList, SourcesPanel + negative-test revisions + docstrings | PR 5 | `cd apps/frontend && npm test && npm run typecheck && npm run test:coverage` | Manual click-through via `task demo:up` recommended pre-merge (file picker UX) | Revert component changes; PR4 hooks remain unused but harmless |

---

**Apply batch 1 note (2026-08-11)**: this batch implemented a narrower slice than
Suggested Work Unit 1 above — explicitly scoped to: migration (1.1), `Source`
entity field (1.3), `python-multipart` dependency (1.4), repository `insert()`
persisting `storage_key` (6.1 only — NOT the upload route 6.2/6.3), and the
list-`id` exposure (10.1-10.3). Phase 1.2 (`upload_max_bytes` setting), Phase 2
(parser registry enumeration), Phase 3 (formats endpoint), Phase 4 (413
whitelist), and Phase 5 (upload policy) remain pending for the next batch, as
they are tightly coupled to the upload endpoint itself.

**Apply batch 2 note (2026-08-11, Docker up)**: this batch closed Suggested
Work Unit 2 (upload endpoint) plus the deferred 1.2 setting: Phase 1.2, Phase 2
(parser registry enumeration), Phase 3 (formats contract + endpoint), Phase 4
(413 whitelist), Phase 5 (pure upload policy), Phase 6 (upload endpoint route,
6.2/6.3), and Phase 7 (SEV-001 ASGI proof test) are ALL complete. Docker was
available this run, so `tests/integration/test_source_repository.py` (6.1's
proof, left SKIPPED in batch 1) and the new
`tests/integration/test_upload_source_endpoint.py` both ran GREEN against a
real Postgres testcontainer with `KB_REQUIRE_INTEGRATION=1` — no skip masking a
failure. Full backend suite: 1075 passed, 1 skipped (pre-existing, unrelated),
0 failed; ruff/mypy clean; import-linter 3/3 KEPT. Remaining: Phase 8 (RBAC
fixture), Phase 9 (delete endpoint + D8/D9 ingestion fences), Phases 11-20
(contract tests, backend gates re-run, ALL frontend work). See Engram
`sdd/web-source-upload-and-delete/apply-progress` for full evidence.

**Apply batch 3 note (2026-08-11, Docker up)**: this batch closed Suggested
Work Unit 3 exactly: Phase 8 (RBAC fixture — `make_claims`/`make_auth_override`
promoted to `tests/conftest.py`) and Phase 9 (delete endpoint + D8/D9 ingestion
fences + CF-2's lock-timeout bound), including the 4-scenario delete/ingest
race proof (test_ingest_delete_race.py) with genuine cross-connection lock
blocking on real Postgres. Discovered and fixed 2 pre-existing tests broken
by the new D9 guard (see "D9 regression fix" note under Phase 9). Full backend
suite: 1096 passed (net +21 vs. the 1075 baseline), 1 skipped (pre-existing,
unrelated), 0 failed; ruff/mypy clean; import-linter 3/3 KEPT;
test_otel_purity/test_fake_llm_contract/test_require_dependency all re-verified
green. Explicitly did NOT touch: any frontend file, Phase 10 (already done),
Phase 11 (contract-only extension of test_api_endpoints.py — deferred, not
part of this unit's scope). Remaining: Phase 11 (contract-only extension),
Phase 12 (backend gates re-run as its own checklist item — already satisfied
by this batch's evidence but not re-run as the standalone Phase 12 task list),
Phases 13-20 (ALL frontend work). See Engram
`sdd/web-source-upload-and-delete/apply-progress` for full evidence.

**Apply batch 4 note (2026-08-12, frontend Work Unit 4 — plumbing only)**: this
batch closed Suggested Work Unit 4 exactly: Phase 13 (`client.ts` FormData
branch), Phase 14 (types blast radius from `SourceSummary.id` becoming
required), and Phase 15 (3 new hooks: `useSupportedFormats`, `useUploadSource`,
`useDeleteSource`). Explicitly did NOT touch: any UI component (`DeleteConfirmDialog`,
`SourceConfigFields`, `CreateSourceForm`, `SourceList`, `SourcesPanel`) — that
is Work Unit 5 / Phases 16-19. Full frontend suite: 344 passed, 2 skipped
(pre-existing quarantined `it.skip` in ChatPanel, untouched), 0 failed —
baseline was 326 passed + 2 skipped, net +18 (3 new client.ts FormData tests +
15 new hook tests across 3 new hook test files); `npm run typecheck` clean.
`npm run test:coverage`: **FAILS the 80% global threshold** (79.23%
statements, 77.05% branches) — verified via `coverage/coverage-final.json`
that this is a PRE-EXISTING gap, not a regression from this batch: all 3 new
hook files are 100%-covered (0 uncovered statements/branches/functions each,
computed directly from the coverage JSON since the CLI `text` reporter's
`lib/api` folder rows only print `client.ts`/`useProjects.ts` and silently omit
the other 6 files in that folder — a reporter display quirk, not a data gap).
Subtracting this batch's 12 newly-covered statements (all covered, 0 new
branches) from the numerator+denominator drops the ratio to ~78.84%, i.e.
BELOW today's post-batch 79.23% — proving the gate was already failing before
this batch touched anything. Root cause: pre-existing untested/partially-tested
files unrelated to this change — `lib/api/useProjects.ts` (0%),
`components/ui/dialog.tsx` (0%), `components/ui/sheet.tsx` (0%),
`components/ui/hover-card.tsx` (0%), `components/organisms/AppNavClient.tsx`
(0%), `components/organisms/ChatPanel.tsx` (~54-58%), `lib/auth/oidc.ts`
(~48-62%). None of these files are touched by design.md's File Changes table
for this change. Flagged here per MF-15 for whoever executes Phase 20 (Frontend
Gates) / Work Unit 5, since `npm run test:coverage` is the only gate that
would catch it and CI's plain `npm test` does not run coverage. Also verified
and REJECTED an unsound premise carried in this batch's brief: "the logout
call" is NOT a caller of `apiClient`/`client.ts` — `lib/auth/oidc.ts`'s
`revokeAccessTokenServerSide()` deliberately uses raw `fetch` directly
(documented at `oidc.ts:316-319`: avoiding both `apiClient`'s automatic 401
silent-renew retry during a logout, and a circular import since `client.ts`
itself imports from `oidc.ts`). The actual callers of the changed
`client.ts` verified this batch: `useProjects.ts`, `useSources.ts`,
`useQueryKnowledge.ts`, `useCreateSource.ts` (all pre-existing, JSON-only,
unaffected since `init.body instanceof FormData` is `false` for their
calls) plus the 3 new FormData-based hooks. Tree left UNCOMMITTED per
instructions — no git commit/push/branch/PR performed.

**Apply batch 5 note (2026-08-12, frontend Work Unit 5 — UI components, LAST
apply unit; plus backend Phases 11-12 closeout)**: closed Suggested Work Unit 5
exactly: Phase 16 (`DeleteConfirmDialog`, new), Phase 17 (`SourceConfigFields`
manual branch → content_type select + file input), Phase 18
(`CreateSourceForm` manual → `useUploadSource`), Phase 19 (`SourceList` +
`SourcesPanel` delete flow), Phase 20 (frontend gates). Also closed backend
Phase 11 (contract-only extension — 7 new shape tests in
`test_api_endpoints.py`, all passed first run against the already-shipped
routes, no production code changed) and Phase 12 (gates re-run: 1113 passed +
1 skipped, 0 failed; ruff/mypy/import-linter all clean — confirmed genuinely
just contract-extension + a gates re-run per the apply brief, no STOP needed).
Full frontend suite: **364 passed, 2 skipped, 45 files** (baseline 344/2/44,
net +20). `npm run typecheck`: clean. `npm run test:coverage`: statements/
functions/lines now ALL pass 80% (83.5%/85.64%/84.89%, up from 79.23%/81.21%/
80.13%); branches improved to 77.75% (from 77.05%) but still below 80% —
verified via `coverage-final.json` this is driven entirely by the same 7
pre-existing untouched files flagged in batch 4 (`useProjects.ts`,
`hover-card.tsx`, `sheet.tsx`, `AppNavClient.tsx`, `ChatPanel.tsx`,
`oidc.ts`) plus a handful of low-value defensive branches
(`?? ""` fallbacks, TS-exhaustiveness dead code) in this unit's own new/
modified files — NOT expanded scope to chase either, per the apply brief.
`dialog.tsx` (0% in batch 4, unused until now) is 100%-covered by this
batch's `DeleteConfirmDialog` tests and no longer appears in the culprit list.
Deviation from the naive SEV-004 wiring the brief warned about: avoided it as
specified (additive `onFileChange`/`selectedFileName` props, `onChange`/
`values` stay `Record<string,string>`). One deviation from `SourcesPanel.tsx`'s
first draft: importing `ApiError` from `lib/api/client.ts` for a type-only
annotation trips the existing architectural-boundary regex tests (they match
ANY import line from that module, not just runtime imports) — fixed by
reading `.status` off an inline `{ status?: number }` cast instead. Tree left
UNCOMMITTED per instructions — no git commit/push/branch/PR performed. All 20
phases (1-20) of this change are now complete except the explicitly-accepted
Phase 20.3 coverage residual documented above.

**FRONTEND-CORRECTION (2026-08-12) — single correction transaction for the
frozen `reviews/implementation-frontend/ledger.json`**: fixed all 2 CRITICAL
findings (RELI-001+RESIL-101: every upload/create mutation failure was
silently swallowed — now reads `isError`/`error` from both
`useCreateSource`/`useUploadSource` and renders status-specific copy for
413/415/422/400/403/401/generic, keeps the selected file for a one-click
retry; RESIL-102: a statusless network failure rendered no delete-error copy
at all — `DeleteConfirmDialog` gained a `hasError` prop driving whether copy
renders, independent of a parseable status) and all 7 selected WARNING/
SUGGESTION findings (RISK-001+READABILITY-005 dialog name snapshot;
RELI-002+RISK-002 `useCan` args now asserted; RELI-003 test now actually
clicks confirm; RELI-004 transcript/video payload assertions added;
RESIL-106 dialog dismissal blocked while pending; RESIL-103 formats
loading/error/empty states distinguished; RESIL-105 native file input reset
after upload success; READABILITY-001/002/003/004/006 stale docs/comments
corrected). RESIL-104 (client-size precheck) and RESIL-107 (upload abort)
were explicitly deferred in the ledger and NOT touched. Also fixed an
incidental test-hygiene bug found along the way: `CreateSourceForm.test.tsx`'s
`beforeEach` used `vi.clearAllMocks()`, which does not clear a previously-set
`mockImplementation` — a later test's leftover `onSuccess`-firing
implementation on `mockUploadMutate` was leaking into earlier-declared tests
in file-order; fixed via `vi.resetAllMocks()`. Full frontend suite: **45
files, 385 passed, 2 skipped** (net +21 vs. batch 5's 364). `npm run
typecheck`: clean. `npm run test:coverage`: statements 84.14%, **branches
80.03% (now PASSES the 80% threshold — was 77.75%)**, functions 85.92%, lines
85.62% — all four metrics now pass; the improvement is an incidental side
effect of this correction's own new branch coverage, the 7 pre-existing
untouched-file gaps (`useProjects.ts`, `hover-card.tsx`, `sheet.tsx`,
`AppNavClient.tsx`, `ChatPanel.tsx`, `oidc.ts`) were not chased or touched.
Tree left UNCOMMITTED per instructions — no git commit/push/branch/PR
performed. See Engram `sdd/web-source-upload-and-delete/apply-progress` for
the full per-ID disposition table and TDD evidence.

## Phase 1: Backend Foundation

- [x] 1.1 Migration `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/{rev}_add_sources_storage_key.py`: `ADD COLUMN sources.storage_key text NULL`; `downgrade()` drops it. (`20260811_0001_d5e6f7a8b9c0_add_sources_storage_key.py`, down_revision=`c4d5e6f7a8b9` — verified new alembic head via `uv run alembic heads`.)
- [x] 1.2 `apps/backend/src/mobeats_kb/api/settings.py`: add `upload_max_bytes: int = 26_214_400` (env `UPLOAD_MAX_BYTES`). Implemented in apply batch 2 alongside the upload endpoint (its first consumer).
- [x] 1.3 `apps/backend/src/mobeats_kb/domain/entities/source.py`: add `storage_key: str | None = None` as the **last** field (MF-02 — 7 required no-default fields precede it). RED/GREEN proof: new `tests/unit/test_source_entity.py`.
- [x] 1.4 `cd apps/backend && uv add python-multipart` → lands in `[project].dependencies` (runtime, not dev); commit `pyproject.toml` + `uv.lock` together (MF-14: D7 removes `File(...)`, so the failure moves to the first upload request, not app boot — a dev-group placement would pass CI and start clean). Verified `python-multipart` appears in `uv export --frozen --no-dev` output.

## Phase 2: Parser Registry Enumeration [P — parallel with Phase 1.3/1.4]

- [x] 2.1 RED — extend `apps/backend/tests/unit/test_text_parsers.py`: `list_supported_types() == sorted(_REGISTRY)`; `UnsupportedFormatError` message lists exactly the registry keys.
- [x] 2.2 GREEN — `apps/backend/src/mobeats_kb/infrastructure/parsers/parser_factory.py`: add `list_supported_types()`; rebuild the error message from `sorted(_REGISTRY)`.

## Phase 3: Formats Contract + Endpoint (depends on Phase 2)

- [x] 3.1 RED — new `apps/backend/tests/unit/test_formats_contract.py`: over the REAL `_REGISTRY`, every key has a non-empty label and non-empty `extensions` tuple in `_FORMAT_META`; non-vacuity `assert derived_set` (copy pattern from `test_fake_llm_contract.py`).
- [x] 3.2 GREEN — new `apps/backend/src/mobeats_kb/api/schemas/formats.py`: `SupportedFormat`, `SupportedFormatsResponse`, `_FORMAT_META`; missing-key degrade = `label=content_type`, `extensions=[]`.
- [x] 3.3 `apps/backend/src/mobeats_kb/api/dependencies/__init__.py`: add `get_parser_factory()` (`@lru_cache(maxsize=1)`, mirrors `get_storage_port`).
- [x] 3.4 RED — new `apps/backend/tests/unit/test_formats_endpoint.py`: shape + `max_bytes`, 401, viewer 200; registry via `app.dependency_overrides[get_parser_factory]` (fake with one bogus MIME).
- [x] 3.5 GREEN — `apps/backend/src/mobeats_kb/api/routers/sources.py`: `GET /projects/{project_id}/sources/formats`, `require(Action.READ)`.

## Phase 4: 413 Whitelist (depends on nothing; parallel-safe)

- [x] 4.1 RED — extend `apps/backend/tests/unit/test_rfc7807_handlers.py`: 413 whitelisted (title + generic detail, no leak); a raised `StorageError` renders the 500 RFC7807 problem, not `detail:"HTTP Error"`.
- [x] 4.2 GREEN — `apps/backend/src/mobeats_kb/api/error_handlers.py`: add 413 to `_TITLES` + `_GENERIC_HTTP_DETAIL`.

## Phase 5: Pure Upload Policy [P — parallel with Phases 2–4]

- [x] 5.1 RED — new `apps/backend/tests/unit/test_upload_policy.py`: diacritics; the real `3ksys … (BRD-DEV-006).pdf`; traversal (`../../evil.pdf`, `a/b.pdf`, `..\x.pdf`); dotfile/empty; truncation keeps extension; key shape `{org}/{sid}/{filename}`; cap at `limit∓1`. *(threat matrix: path traversal, MIME spoofing input shape)*
- [x] 5.2 GREEN — new `apps/backend/src/mobeats_kb/application/services/upload_policy.py`: `sanitize_filename`, `build_raw_storage_key`, `assert_within_limit`, `UploadTooLargeError`, `UnsupportedUploadTypeError`.

## Phase 6: Upload Endpoint (depends on Phases 1, 3, 5)

- [x] 6.1 `apps/backend/src/mobeats_kb/ports/source_repository_port.py` + `.../postgres/source_repository.py`: `insert()` persists `storage_key`. RED/GREEN proof: `tests/integration/test_source_repository.py::test_insert_persists_storage_key` + `::test_insert_persists_null_storage_key_for_json_sources` (both new; ran GREEN against real Postgres in apply batch 2 — Docker up, `KB_REQUIRE_INTEGRATION=1`).
- [x] 6.2 RED — new `apps/backend/tests/integration/test_upload_source_endpoint.py`: own module-scoped `pg_container` + `upload_client` fixture (`dependency_overrides` for `get_sessionmaker` — a REAL sessionmaker over the pg_container, NullPool —, `get_storage_port` — recording fake that LISTS keys —, `get_queue_port`, `get_parser_factory`). Asserts: 201; exactly ONE key in raw bucket == `sources.storage_key` == `f"{org}/{sid}/{config->>'filename'}"` (I-2 proof, key listing); storage raises → zero rows; queue raises → 500 + `status='failed'` (D12); 415; 413; 422 (missing `content_type`/`file` part); **400** on a malformed multipart body — no `boundary=` (CF-1); 403 viewer; 401. `UPLOAD_MAX_BYTES` monkeypatched to 512 bytes. *(threat matrix: oversize body, MIME spoofing)* All 10 cases ran GREEN against real Postgres (KB_REQUIRE_INTEGRATION=1). CF-1's 4xx-not-500 assertion was verified NON-VACUOUS by temporarily removing the `except MultiPartException` fix and confirming the test then fails with an uncaught `MultiPartException` → 500 (restored immediately after).
- [x] 6.3 GREEN — `apps/backend/src/mobeats_kb/api/routers/sources.py`: `POST /projects/{project_id}/sources/upload`. Signature declares `request: Request`, **no** `File(...)`/`Form(...)`. Drains `request.stream()` into a `bytearray`, `assert_within_limit` after every chunk; `del`s that bytearray immediately after building the single `bytes(...)` copy handed to `MultiPartParser`, then `del`s THAT copy too once `parse()` returns and before the file part's `read()` — CF-5's fix applied (drop the buffer before the read-back) rather than merely restating a ~3× bound. Wraps `MultiPartParser(...).parse()` in `except MultiPartException: raise HTTPException(400, ...)` (CF-1) and the whole post-parse block in `try/finally: await form.close()`. Validates `content_type` via the injected `get_parser_factory()` registry (`parsers.list_supported_types()`) → 415. `sanitize_filename` → `config = ManualConfig(filename=safe_name, ...)` (D10/I-2) → `put_object` → `INSERT(storage_key=key)` → `enqueue(storage_key=key)`; on enqueue raise: second committed txn (`SQLAChunkRepository.update_source_status(..., "failed", ...)`) then re-raise → 500 (D12). `openapi_extra` documents the multipart requestBody schema (name/content_type/file).

## Phase 7: SEV-001 Proof Test — own estimate, no repo precedent (depends on Phase 6)

- [x] 7.1 RED — new `apps/backend/tests/unit/test_upload_bounded_read.py`: drives `api.main.app` at the **ASGI level** with a hand-written `receive` yielding 1 MiB `http.request` chunks, counting bytes handed over. Asserts (a) 413, (b) bytes consumed ≤ cap + one chunk, (c) `starlette.formparsers.SpooledTemporaryFile` — **not** `tempfile.SpooledTemporaryFile` (CF-3) — is never instantiated (monkeypatched counter, verified it actually binds `starlette.formparsers.SpooledTemporaryFile` per `formparsers.py:6/209` against the installed Starlette 0.46.2 source). Also: `Content-Length: 1` with a body far over the cap still hits the cap. All 3 assertions ran GREEN against the real router. *(threat matrix: oversize body / lying Content-Length)*
- [x] 7.2 Confirmed 7.1 passes against 6.3's implementation with no additional production code needed.

## Phase 8: RBAC Fixture (depends on nothing; needed before Phase 9)

- [x] 8.1 `apps/backend/tests/conftest.py`: add shared `make_claims(...)` / `make_auth_override(...)` (promoted from the copies in `tests/integration/test_api_endpoints.py` and `tests/unit/test_list_sources_endpoint.py`); additive only, existing in-file copies stay.

## Phase 9: Delete Endpoint + Ingestion Fences (depends on Phases 1, 8)

- [x] 9.1 `apps/backend/src/mobeats_kb/ports/source_repository_port.py`: add `DeletedSourceRef` (`storage_key`, `source_type`, `legacy_filename`) + `soft_delete(source_id, project_id) -> DeletedSourceRef | None`. Also added `SourceLockTimeoutError` (CF-2).
- [x] 9.2 `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/source_repository.py`: implement `soft_delete()` — `SET LOCAL lock_timeout` (via `set_config('lock_timeout', :ms, true)`, CF-2) then `UPDATE sources SET deleted_at = COALESCE(deleted_at, now()) WHERE id=:sid AND project_id=:pid RETURNING storage_key, source_type, config->>'filename'` (MF-01 — no `filename` column exists); catches `sqlalchemy.exc.DBAPIError` with SQLSTATE `55P03` and raises `SourceLockTimeoutError`. New `Settings.delete_lock_timeout_ms: int = 5000` (env `DELETE_LOCK_TIMEOUT_MS`).
- [x] 9.3 `apps/backend/src/mobeats_kb/ports/chunk_repository_port.py` + `.../postgres/chunk_repository.py`: add `is_source_deleted(source_id, *, lock: bool = False) -> bool` (`lock=True` ⇒ `SELECT deleted_at FROM sources WHERE id=:id FOR UPDATE`).
- [x] 9.4 `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py`: Fence A (`lock=False`, absolute first line of `execute()`, before even the transcript/video short-circuit) + Fence B (`lock=True`, immediately before `persist_chunks`), both inside the existing `session.begin()`; step-3 guard `if canonical_key != storage_key: put_object(...)` (D9). `execute()` now returns `str | None` — `ABORTED_SOURCE_DELETED_STATUS` on either fence, `None` otherwise (additive; no existing caller consumed the return value).
- [x] 9.5 `apps/backend/src/mobeats_kb/infrastructure/workers/ingest.py`: captures `execute()`'s return; on `ABORTED_SOURCE_DELETED_STATUS`, returns `{"status": "aborted_source_deleted", ...}` without raising (no arq retry), writes no status.
- [x] 9.6 RED — extended `apps/backend/tests/integration/test_source_repository.py`: `soft_delete` returns the ref, re-call preserves the timestamp, returns `None` for wrong project_id and for another tenant (RLS); returns `legacy_filename` from `config->>'filename'` when `storage_key IS NULL`; `is_source_deleted` (both `lock=False`/`lock=True`) reflects a committed delete; PLUS a genuine cross-connection lock-contention test proving `SourceLockTimeoutError` (CF-2) — 7 new tests, all GREEN against real Postgres.
- [x] 9.7 RED — new `apps/backend/tests/integration/test_ingest_delete_race.py`, **4 mechanism-distinct tests** (spec collapses rows 2+4 into one scenario for acceptance criteria; tests do not — they exercise different code paths):
  - (a) delete commits **before** Fence A → worker aborts at Fence A, before `get_object`; no chunks/OpenSearch/S3/status write, no exception.
  - (b) delete commits **after** Fence A but before the worker reaches Fence B (no lock contention — delete already committed) → Fence B's `FOR UPDATE` re-read sees `deleted_at` immediately, aborts before `persist_chunks`; no writes.
  - (c) worker's Fence B acquires the row lock **first** → delete's `UPDATE` genuinely **blocks** on that lock until the ingest txn commits → delete then soft-deletes exactly those committed chunks + purges index/object.
  - (d) delete's `UPDATE` acquires the row lock **first** → worker's Fence B `SELECT ... FOR UPDATE` genuinely **blocks** until the delete txn commits → worker's post-block read sees `deleted_at`, aborts with no writes.
  Implemented via two real independent Postgres connections (`asyncio.create_task` + `asyncio.Event` synchronization) driving the REAL `IngestDocumentUseCase.execute()` and a delete-flow helper that mirrors the router's exact DB→OpenSearch→S3 sequence using the SAME production repo classes. Two thin test-only subclasses (`_SignalingChunkRepo`, `_SignalingSourceRepo`) call `super()` and fire an `asyncio.Event` at the exact lock-acquisition moment — no production code changed for testability. All 4 tests verified NON-VACUOUS by temporarily disabling each fence and confirming the dependent tests genuinely fail (3/4 fail without Fence B; the 4th fails without Fence A) before restoring. *(threat matrix: delete/ingest race)*
- [x] 9.8 RED — new `apps/backend/tests/integration/test_delete_source_endpoint.py`: same fixture shape as 6.2 + recording `get_search_adapter`. 204 + `deleted_at` set + chunks soft-deleted + `delete_by_term(DEFAULT_INDEX, ...)` + zero keys in raw bucket after; repeat DELETE → 204, timestamp unchanged, both purges re-run; 404 unknown; 403 for analyst (positive case is the `pm_client`-style `delete_client` fixture built on Phase 8.1's `make_claims`/`make_auth_override`) + viewer; 401; legacy `storage_key IS NULL` → derived key byte-identical to `workers/ingest.py:155-160` (asserted the exact string for a diacritic+space+parenthesis name — sanitizer NOT in that path); OpenSearch purge raises → 500, not 204 (D13); a lock-timeout surfaces as **409** via a targeted monkeypatch of `SQLASourceRepository.soft_delete` (the genuine cross-connection proof of the timeout mechanism itself lives in 9.6, avoiding re-deriving real concurrency through TestClient's threading model). 9 tests, all GREEN. RBAC non-vacuity independently verified: temporarily swapped the router to `Action.WRITE` and confirmed the analyst-403 test then fails (analyst passes RBAC and hits 404 instead) — proves the test genuinely depends on `Action.DELETE`. *(threat matrix: cross-tenant delete IDOR)*
- [x] 9.9 GREEN — `apps/backend/src/mobeats_kb/api/routers/sources.py`: `DELETE /projects/{project_id}/sources/{source_id}`, `require(Action.DELETE)`; txn + GUC → `soft_delete()` → `soft_delete_active_chunks()`; commit; `delete_by_term(DEFAULT_INDEX, "source_id", sid)` (leak-critical, raise → 500 catch-all, no try/except swallow); `delete_object(bucket, key or derived legacy key; both NULL ⇒ skip + WARN log)`; catches `SourceLockTimeoutError` from 9.2 → `HTTPException(409, ...)` (CF-2). Updated the response-shape docstring at `sources.py` (removed "a later change" wording now that DELETE exists, MF-17).

### D9 regression fix (pre-existing tests)

While implementing 9.4, discovered TWO pre-existing tests broken by the D9 guard (`put_object` is now skipped when `canonical_key == storage_key`, which is the common case for every existing fixture in the repo):
- `tests/integration/test_ingestion_pipeline.py::test_raw_saved_to_minio_before_chunks_persisted` — changed its `storage_key` to deliberately DIVERGE from the canonical key so it still exercises a genuine `put_object` call (preserves the original ordering-proof intent for the divergent case). Added a NEW sibling test, `test_d9_guard_skips_redundant_put_object_when_keys_match`, proving the D9 no-op behavior directly (matches the ingestion-pipeline spec scenario "el raw del documento se guarda antes del parseo, sin crear un segundo objeto").
- `tests/integration/test_embedding_pipeline.py::test_embed_runs_inside_worker_transaction_d7` — its `repo = AsyncMock()` had no `spec=`, so the new `is_source_deleted` call auto-returned a truthy `MagicMock`, tripping Fence A as a false positive. Fixed by explicitly setting `repo.is_source_deleted = AsyncMock(return_value=False)`.

## Phase 10: List `id` + RLS Test Fix (depends on Phase 1; independent of Phase 9)

- [x] 10.1 RED — extend `apps/backend/tests/unit/test_list_sources_endpoint.py`: `id` present in payload (fixture tuples gain `row[4]`). Verified RED (`AssertionError: ... Extra items in the right set: 'id'`) before 10.2/10.3, GREEN after.
- [x] 10.2 GREEN — `apps/backend/src/mobeats_kb/api/routers/sources.py`: append `s.id::text` **last** to `_LIST_SOURCES_SQL`; `apps/backend/src/mobeats_kb/api/schemas/sources.py`: `SourceSummary.id`; update the 4→5 field docstring at `:54-73` (MF-17).
- [x] 10.3 REVISE `apps/backend/tests/integration/test_list_sources_rls.py:63`: delete its own `_LIST_SOURCES_SQL` copy, **import** the router constant instead (MF-09) — otherwise its 4-column copy silently stops covering the shipped 5-column SQL that DELETE depends on. Verified import resolves (module collects/skips cleanly, no ImportError).

## Phase 11: Contract-only Extension (depends on Phases 6, 9, 10)

- [x] 11.1 Extend `apps/backend/tests/integration/test_api_endpoints.py`: 401/403/415/422 shape cases only for the new upload/delete/formats routes; existing create-source suite stays untouched. Added 7 tests (`test_post_sources_upload_no_auth_returns_401`, `_viewer_returns_403`, `_unsupported_content_type_returns_415`, `_missing_file_part_returns_422`, `test_delete_source_no_auth_returns_401`, `_analyst_returns_403`, `test_get_formats_no_auth_returns_401`) using a `_multipart_upload()` helper over the existing `client`/`viewer_client`/`no_auth_client` fixtures — no production code changed, all 7 passed on first run (the routes were already correct from Suggested Work Units 2-3). Full file: 21 passed (14 pre-existing + 7 new), the original create-source suite unchanged.

## Phase 12: Backend Gates

- [x] 12.1 Re-run `apps/backend/tests/unit/test_require_dependency.py` guardrail. 11 passed.
- [x] 12.2 `cd apps/backend && uv run lint-imports` (3/3 contracts). 3 kept, 0 broken.
- [x] 12.3 `task backend:test` full green. Ran `KB_REQUIRE_INTEGRATION=1 uv run pytest -o addopts=""` (Docker up): **1113 passed, 1 skipped, 0 failed** (was 1106+1 after the batch-3 correction transaction; net +7 = exactly Phase 11's new tests). Bonus (not in this phase's literal 3 items but re-verified for safety): `uv run ruff check .` — all checks passed; `uv run mypy src` — no issues in 121 files.

## Phase 13: `client.ts` FormData Branch [P — no backend dependency]

- [x] 13.1 RED — extend `apps/frontend/tests/unit/lib/api/client.test.ts`: FormData body ⇒ no `Content-Type`; JSON still `application/json` (regression); explicit header wins; `Authorization` present in both.
- [x] 13.2 GREEN — `apps/frontend/lib/api/client.ts:57-60`: `const isFormData = init.body instanceof FormData;` spread `isFormData ? {} : {"Content-Type":"application/json"}` before `init.headers`.

## Phase 14: Types Blast Radius (`tsc --noEmit` gate)

- [x] 14.1 `apps/frontend/types/api.ts`: `SourceSummary.id: string` (required); add `SupportedFormat`/`SupportedFormatsResponse`.
- [x] 14.2 `apps/frontend/types/api.test-types.ts:299-311`: add `id` to every annotated literal; restate the 3 `@ts-expect-error` fixtures at `:330,334,338` **with `id` present** so they keep failing for their intended reason.
- [x] 14.3 `apps/frontend/tests/unit/DocumentsSidebar.test.tsx:67`: add `id` to fixture.
- [x] 14.4 `apps/frontend/tests/unit/lib/api/useSources.test.ts:56`: add `id` to fixture.
- [x] 14.5 `apps/frontend/tests/unit/SourceList.test.tsx:29`: add `id` to fixture (distinct from the negative-assertion revisions in Phase 19 — this task's own note said "Phase 18", which is CreateSourceForm, not SourceList; Phase 19 is the one that later revises this same file's delete-affordance assertions).
- [x] 14.6 `apps/frontend/tests/unit/SourcesPanel.test.tsx:53`: add `id` to fixture (distinct from Phase 19 revisions — same "Phase 18" cross-reference note as 14.5 applies).
- [x] 14.7 GATE: `npm run typecheck` (from `apps/frontend`) green.

## Phase 15: Frontend Hooks (depends on Phases 13, 14; backend Phases 3, 6, 9 for real endpoints)

- [x] 15.1 RED — new `apps/frontend/tests/unit/lib/api/useSupportedFormats.test.ts`: GETs formats endpoint, exposes `{formats, max_bytes}`.
- [x] 15.2 GREEN — new `apps/frontend/lib/api/useSupportedFormats.ts`.
- [x] 15.3 RED — new `apps/frontend/tests/unit/lib/api/useUploadSource.test.ts`: FormData parts (`name`, `content_type`, `file`), path, no manual `Content-Type` header; a 413 problem+json propagates as `ApiError` with `status === 413`.
- [x] 15.4 GREEN — new `apps/frontend/lib/api/useUploadSource.ts`.
- [x] 15.5 RED — new `apps/frontend/tests/unit/lib/api/useDeleteSource.test.ts`: DELETE path; invalidates `["sources", projectId]` on success only, **not** on error.
- [x] 15.6 GREEN — new `apps/frontend/lib/api/useDeleteSource.ts`.

## Phase 16: DeleteConfirmDialog Molecule (depends on Phase 15.6)

- [x] 16.1 RED — new `apps/frontend/tests/unit/components/DeleteConfirmDialog.test.tsx`: open/confirm/cancel; on error keeps dialog open + renders distinct copy for a 409 lock-timeout vs. a generic failure (CF-2, D13's retry mechanics unchanged — only the message differs); on success closes. Confirmed RED via `Failed to resolve import ".../DeleteConfirmDialog"`.
- [x] 16.2 GREEN — new `apps/frontend/components/molecules/DeleteConfirmDialog.tsx`: pure molecule over `apps/frontend/components/ui/dialog.tsx`. 8/8 tests pass; 100% stmts/funcs/branches per `coverage-final.json`.

## Phase 17: SourceConfigFields (depends on Phase 15.2)

- [x] 17.1 RED — revise `apps/frontend/tests/unit/components/SourceConfigFields.test.tsx`: 4 JSON types unchanged (no `onFileChange` calls); manual renders a `content_type` select + native file input, no free-text `filename`/`content_type` inputs; selecting a file calls `onFileChange` with the `File` instance, `onChange` never called with a path string; renders without breaking when the `formats` prop is omitted (empty/disabled select acceptable, CF-4). Confirmed RED: 4 of 9 tests failed against the pre-existing text-field manual branch.
- [x] 17.2 GREEN — `apps/frontend/components/molecules/SourceConfigFields.tsx`: additive `onFileChange?: (file: File | null) => void`, `selectedFileName?: string`, `formats?: SupportedFormat[]` declared **optional** (CF-4 — required would break every JSON-type render and `tsc --noEmit`); `onChange`/`values` stay `Record<string,string>`; manual branch = select sourced from `formats` prop + native file input. 9/9 tests pass.

## Phase 18: CreateSourceForm (depends on Phase 17.2)

- [x] 18.1 RED — revise `apps/frontend/tests/unit/components/CreateSourceForm.test.tsx`: manual → `useUploadSource` with a real `File` in the FormData; other 4 types unchanged (still `useCreateSource` JSON); manual submit without a file shows an inline error and calls neither mutation. Confirmed RED: 2 new tests failed (`select[name="content_type"]` had no `application/pdf` option — the old free-text manual branch was still in place).
- [x] 18.2 GREEN — `apps/frontend/components/organisms/CreateSourceForm.tsx`: `useState<File | null>`; `REQUIRED_CONFIG_FIELDS.manual = ["content_type"]` + file-present check; manual branch routes to `useUploadSource`; owns `useSupportedFormats()`; `buildConfig()`'s manual branch left in place, noted unreachable on the upload path. 16/16 tests pass (added a "resets on upload success" test beyond the RED minimum, to cover the upload `onSuccess` callback).

## Phase 19: SourceList + SourcesPanel Delete Flow (depends on Phases 14, 16.2, 18.2)

- [x] 19.1 REVISE `apps/frontend/tests/unit/SourceList.test.tsx`: `test_no_delete_button` → "delete button absent without `onRequestDelete` prop" (+ new case: present + click passes `source.id`); `test_no_edit_button` stays unchanged; add id-keying case (two rows same `name`+`type`, different `id` → `onRequestDelete` receives the real `id`). Confirmed RED: the 2 new tests failed (`getAllByRole("button", {name: /eliminar/i})` found 0).
- [x] 19.2 GREEN — `apps/frontend/components/molecules/SourceList.tsx`: key rows by `id`; add optional `onRequestDelete?(source)`, button renders only when the prop is passed; revise read-only docstrings at `:7,20,153` (MF-17). 14/14 tests pass.
- [x] 19.3 REVISE `apps/frontend/tests/unit/SourcesPanel.test.tsx`: `test_no_delete_controls_in_success_state` → "delete controls hidden without the `Action.DELETE` tier" (+ new case: visible + confirm calls `useDeleteSource` with the row id); add fixtures for the 409-vs-500 error-copy distinction from Phase 16. Confirmed RED: the 2 new tests failed (no delete button rendered — `useCan`/`useDeleteSource` not yet wired).
- [x] 19.4 GREEN — `apps/frontend/components/organisms/SourcesPanel.tsx`: `useCan("DELETE", projectId ?? "")` (MF-10); `DeleteConfirmDialog` open/close state; `useDeleteSource` wiring; revise read-only docstring (MF-17). 10/10 tests pass. Added 2 extra tests beyond the RED minimum (cancel closes dialog; delete success closes dialog) to cover `handleDialogOpenChange`/`onSuccess`, raising `SourcesPanel.tsx` to 96.15% stmts / 100% funcs / 100% lines / 86.2% branch. Read `deleteMutation.error` via an inline `{ status?: number }` cast instead of importing `ApiError` from `lib/api/client.ts` — that import alone trips the existing architectural-boundary tests (`ChatPanel.test.tsx::test_no_component_file_imports_lib_api_client`, `useQueryKnowledge.test.ts::test_no_component_imports_api_client_directly`), which regex-match ANY import line from `lib/api/client`, type-only included.

## Phase 20: Frontend Gates

- [x] 20.1 `npm test` (vitest run) green. **364 passed, 2 skipped, 45 files** (baseline was 344/2/44; net +20 tests: +8 DeleteConfirmDialog, +4 SourceConfigFields, +3 CreateSourceForm (2 RED-required + 1 extra coverage test), +2 SourceList, +4 SourcesPanel (2 RED-required + 2 extra coverage tests), net of 1 removed obsolete manual-text test).
- [x] 20.2 `npm run typecheck` green. 0 errors.
- [x] 20.3 `npm run test:coverage` — run and evaluated. As of batch 5: **still failed the 80% global threshold on branches only** (statements/functions/lines all passed: 83.5%/85.64%/84.89%; branches 77.75%). As of the FRONTEND-CORRECTION batch (2026-08-12), re-run after the ledger fixes: **statements 84.14%, branches 80.03% (NOW PASSES — was 77.75%), functions 85.92%, lines 85.62%. All four metrics pass.** This was an incidental side effect of the correction's own new branch coverage (CreateSourceForm.tsx's error-surfacing/formats-degraded-state branches, DeleteConfirmDialog.tsx's hasError/dismissal-guard branches, SourceConfigFields.tsx's loading/error branches) tipping the global ratio — the 7 pre-existing culprit files (`lib/api/useProjects.ts`, `components/ui/{hover-card,sheet}.tsx`, `components/organisms/AppNavClient.tsx`, `components/organisms/ChatPanel.tsx`, `lib/auth/oidc.ts`) were NOT touched or chased; their gaps remain but no longer sink the global ratio below threshold.

---

**Open questions carried forward, not blockers** (per receipt): no S3 lifecycle rule for orphaned objects (D4/D12/D13); D8's lock-hold cost unvalidated under load; JSON `manual` route knowingly retained as failing.
