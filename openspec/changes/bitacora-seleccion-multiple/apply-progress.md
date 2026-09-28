# Apply progress: bitacora-seleccion-multiple

**Mode**: Strict TDD. **Lane**: Grande. **Branch**: `feat/bitacora-seleccion-multiple`.

| Cluster | Tasks | State |
|---|---|---|
| 1 — Multi-collection listing (L1–L4) | 1.1–1.7 | **done** (batch 1) |
| 2 — Authorization, route and guards (A1–A4) | 2.1–2.9 | **done** (batch 2) |
| 3 — Frontend (F1–F4) | 3.1–3.4 | **done** (batch 3) |
| 4 — Gates, full suite, mutation | 4.1–4.6 | pending |

Environment: `docker version` → server `28.1.1`. Every backend command below ran from
`apps/backend` with `KB_REQUIRE_INTEGRATION=1`, `-m "not memory" --no-cov -q -p no:cacheprovider`,
output redirected to a file (no pipe) and the real `rc` read. Integration runs as `mobeats_app`
under RLS against the testcontainers Postgres (`pgvector/pgvector:pg16`).

Safety net before any edit: `test_drive_sync_event_log_listing.py`,
`test_drive_sync_events_endpoint.py`, `test_drive_sync_event_log_port.py` → **53 passed**, rc 0.

## Commits

| Unit | Commit | Subject |
|---|---|---|
| L1 | `e374380` | `refactor(bitacora): el puerto de listado recibe un conjunto de colecciones` |
| L2 | `9ed0d8f` | `feat(bitacora): listado keyset sobre varias colecciones en una sola secuencia` |
| L3 | `658b607` | `test(bitacora): el plan del listado multi recorre el índice por colección` |
| L4 | `3cb0d20` | `feat(bitacora): el listado rechaza un conjunto vacío de colecciones` |

## TDD Cycle Evidence

| Task | RED (observed) | GREEN | TRIANGULATE / REFACTOR |
|---|---|---|---|
| 1.1 | 20 `list_events(...)` calls and 1 `_compose_listing(...)` call migrated to `collection_ids=[c]`, **zero assertions touched** (diff is 21 call-site lines; only calls inside `list_events(` spans were rewritten, by a span-scoped script). Port signature test expects `collection_ids`. Run: **14 failed / 24 passed**, 13× `TypeError: ... unexpected keyword argument 'collection_ids'` + 1 `AssertionError` on the signature list | — | — |
| 1.2 | Endpoint double records `collection_ids`; its two assertions now expect `(_COLLECTION_ID,)`. Run: 500 on every route test (route still passed `collection_id`) | Port, `drive_sync_doubles.py`, rollback double, route passes `(collection_id,)`, adapter accepts the set. **66 passed** (listing + endpoint + port + rollback + `test_sources_admin_subject_gate.py`), rc 0 | Adapter kept a temporary `NotImplementedError` for `len != 1` (fake-it, never a silent `ids[0]`); removed in L2 |
| 1.3 | Six tests appended. Run: **6 failed / 13 passed**, all 6 by `NotImplementedError: the multi-collection listing is not composed yet` (behaviour, not import/collection) | — | — |
| 1.4 | — | `_FROM_SCOPE` / `_WHERE_SCOPE` / `_MERGE_SCOPE` constants; `unnest(CAST(:collection_ids AS uuid[])) AS scope(scope_id) CROSS JOIN LATERAL (...)`; `_AND_FILE`/`_AND_BEFORE` inside each branch; ids bound as `list[uuid.UUID]`; bucket keeps `_WHERE_NO_COLLECTION` without `LATERAL`; `_WHERE_COLLECTION` removed (N=1 goes through the same statement). **59 passed**, rc 0 | Ties test walks twice (unfiltered and through the file filter, whose index has no `seq`) |
| 1.5 | Test written against the L2 code (characterisation of a plan): RED observed by removing the per-branch `LIMIT` (the mutant only this test sees). Backup `sha256 1a8743baf16100e5` before and after revert via `cp`. Result: **2 failed / 19 passed** — exactly the two plan tests, `AssertionError: expected one branch Limit, found 0`; every result-based test stayed green, confirming the mutant is result-equivalent | Restored code: **21 passed**, rc 0 | Assertions are structural (node types, `Actual Loops`, `Actual Rows`), never buffers or timings |
| 1.6 | Same RED run as 1.5 (the branch `Limit` disappears in the filtered plan too) | Same GREEN run | Branch shape of N=3 compared to N=1 |
| 1.7 | `test_an_empty_collection_set_is_refused_instead_of_answered_empty[False/True]`: **2 failed**, `Failed: DID NOT RAISE <class 'ValueError'>` | `ValueError` in `_compose_listing` before any statement exists; the test also asserts **no statement** reached the engine. **76 passed** (listing + endpoint + port + rollback + gate), rc 0 | — |

## Work Unit Evidence

| Unit | Focused test command and exact result | Runtime harness | Rollback boundary |
|---|---|---|---|
| L1 | `uv run pytest tests/integration/test_drive_sync_event_log_listing.py tests/unit/test_drive_sync_events_endpoint.py tests/unit/test_drive_sync_event_log_port.py tests/integration/test_drive_sync_event_rollback.py tests/integration/test_sources_admin_subject_gate.py` → **66 passed**, rc 0 | Postgres testcontainers as `mobeats_app`; the 13 migrated N=1 tests are the "identical with one collection" proof | Revert `e374380` (port signature, three doubles, route call, adapter parameter) |
| L2 | listing + endpoint + port → **59 passed**, rc 0; later `tests/integration/test_drive_sync_events_api.py tests/integration/test_drive_sync_event_log_rls.py` (HTTP through the real adapter on the old route) → **16 passed**, rc 0 | Same | Revert `9ed0d8f` (the three `LATERAL` constants and the `_compose_listing` branch) |
| L3 | `uv run pytest tests/integration/test_drive_sync_event_log_listing.py -k "walks_the_index_once_per_branch or file_filter_never_seq_scans"` in **background** → **2 passed, 19 deselected in 10.17s**, rc 0 | Own org, 3 collections × 8000 rows + 40 rows of one file in two of them, `ANALYZE` | Revert `658b607` (tests only) |
| L4 | listing + endpoint + port + rollback + gate → **76 passed**, rc 0 | Same | Revert `3cb0d20` (the `ValueError` branch and its test) |

Static gates, verbatim from `.gitlab/ci/lint.yml` `lint:backend`, after L4: `ruff check .` → All
checks passed; `ruff format --check .` → 454 files already formatted; `mypy src` → no issues in 204
source files; `lint-imports` → 3 kept, 0 broken. No `# type: ignore` in the touched files. The only
`ruff format` intervention was re-wrapping call sites made longer by `collection_ids=[...]`.

## Measured plans (`EXPLAIN (ANALYZE, FORMAT JSON)`, as `mobeats_app`, limit 51)

Without the file filter (N=3):

```
Limit loops=1 rows=51
  Sort loops=1 rows=51 Sort Method=top-N heapsort
    Nested Loop loops=1 rows=153
      Function Scan loops=1 rows=3 Function Name=unnest
      Limit loops=3 rows=51
        Index Scan loops=3 rows=51 Index Name=ix_drive_sync_file_events_listing
```

With the file filter (N=3; the file has 40 events in two of the three collections):

```
Limit loops=1 rows=51
  Sort loops=1 rows=51 Sort Method=quicksort
    Nested Loop loops=1 rows=80
      Function Scan loops=1 rows=3 Function Name=unnest
      Limit loops=3 rows=27
        Incremental Sort loops=3 rows=27
          Index Scan loops=3 rows=27 Index Name=ix_drive_sync_file_events_file
```

The N=1 filtered branch has the same shape (`Limit → Incremental Sort → Index Scan` on
`ix_drive_sync_file_events_file`). The per-branch `Incremental Sort` orders the history of ONE file
in ONE collection, bounded by that history, not by the table.

## Deviations and findings

- **`test_drive_sync_events_endpoint.py`: two assertions changed**, from
  `calls[-1]["collection_id"] == _COLLECTION_ID` to `calls[-1]["collection_ids"] == (_COLLECTION_ID,)`
  (in `test_drive_sync_events_default_page_size_reaches_the_port` and
  `test_the_unattributed_bucket_reaches_the_port_and_is_off_by_default`). They read the double's
  record of the port call, whose parameter was renamed; keeping them untouched would have required
  the double to lie about what it received. The "no assertion touched" rule was applied to the
  listing tests, where it is the N=1 proof. Cluster 2 rewrites this file anyway (A2).
- **Tree vs `tasks.md`**: 1.2 lists only `drive_sync_doubles.py` as a double. Two more implement
  the port and had to change: `tests/integration/test_drive_sync_event_rollback.py` (typed
  `list_events` signature) and `tests/unit/test_drive_sync_events_endpoint.py` (`_RecordingEventLog`).
  `tests/integration/test_sources_admin_subject_gate.py` takes `**kwargs` and needed nothing. The
  port signature test `tests/unit/test_drive_sync_event_log_port.py` also changed
  (`"collection_id"` → `"collection_ids"`); it was the port's own RED.
- **RED of 1.3 is a `NotImplementedError`**, not an `AssertionError`: the L1 fake-it refused any set
  of size ≠ 1 instead of silently listing `ids[0]` (the intersection P3 forbids). It is behaviour,
  not import. **RED of 1.5/1.6** had to come from one temporary mutant (per-branch `LIMIT`
  removed), since the tests characterise a plan that L2 already produced; restored with `cp` and
  hash-verified.
- **Empty set also raises with `unattributed=True`**: the bucket does not read the selection, but an
  empty selection authorizes nothing.
- **Line citations re-grepped after inserting blocks**. `openspec/specs/` cites none of the touched
  files by line. In this change's planning artifacts they drifted and were fixed:
  `design.md` `test_drive_sync_event_log_listing.py:268-288` → `:270-290`, `:650-718` → `:654-722`,
  `repository.py:140-149` → `:172-181`; `tasks.md` `:650-718` → `:654-722`; `proposal.md`
  `drive_sync_event_log_repository.py:150` → `:182`.
- Route docstring and `main.py` still describe the collection-scoped route: that is cluster 2 (A2).

## What cluster 2 needs from the new signature

- `DriveSyncEventLogPort.list_events(*, org_id: str, collection_ids: Sequence[str], limit: int,
  before: EventCursor | None = None, file_id: str | None = None, unattributed: bool = False)`.
- The adapter does **not** deduplicate and does **not** validate membership: pass exactly
  `authorized.collection_ids` from `require_admin_subject_many()` (already deduplicated, in order).
- Every id is parsed with `uuid.UUID(...)` when binding: a blank or malformed id that reached the
  adapter would raise `ValueError` → 500. The factory must refuse it first (403), as V5 says.
- Empty `collection_ids` → `ValueError` (both modes). The factory's explicit empty-list 403 keeps
  this unreachable from HTTP.
- The old route today passes `collection_ids=(collection_id,)`; the new handler replaces that line.

---

# Cluster 2 — Authorization, route and guards (A1–A4)

Same environment and flags as cluster 1 (`docker version` → `28.1.1`; `KB_REQUIRE_INTEGRATION=1`,
`-m "not memory" --no-cov -q -p no:cacheprovider`, output to a file, real `rc`). Every touched
source/test file is CRLF in the working tree and stayed CRLF (edits through `io.open(...,
newline="")`); `git diff --stat` proportional in every commit.

## Commits

| Unit | Commit | Subject |
|---|---|---|
| A1 | `6f57d37` | `feat(rbac): factory de sujeto Admin sobre un conjunto de colecciones` |
| A2 + A3 | `ccceddc` | `feat(bitacora): ruta GET /drive-sync-events multi-colección y sus guards` |
| A4 | `4805503` | `test(bitacora): la ruta multi en integración` |

Committed together with this progress file: four line citations in `openspec/specs/` that were
ACCURATE before this batch and were shifted by it (`jwt-middleware:111` `rbac.py:76→78`,
`rbac-authorization:32` `rbac.py:126→128`, `query-answering:253,394`
`test_require_dependency.py:1328→1425`, `query-answering:524` `:2106→2203`).

## TDD Cycle Evidence

| Task | RED (observed) | GREEN | TRIANGULATE / REFACTOR |
|---|---|---|---|
| 2.1 | New `tests/unit/test_require_admin_subject_many.py` (7 tests, 9 cases). Run 1: **9 failed**, `ImportError` (`AuthorizedCollections`) / `AttributeError` on the spec'd mock — import-level. Then a fake-it skeleton (service returns the raw tuple, no checks; factory without the `sub` guard). Run 2: **9 failed by assertion**: `DID NOT RAISE ForbiddenError` ×4, `assert 200 == 403` ×4, dedup list diff ×1 | — | — |
| 2.2 | — | `authorize_admin_subject_many` (explicit empty branch, `dict.fromkeys`, `_require_collection_in_set` per id, then `is_admin`), `AuthorizedCollections`, `require_admin_subject_many()` (`sub` guard, `query_params.getlist` only, no `CollectionId`). First GREEN run had 2 failures: the no-oracle assertion read the whole body, and `instance` echoes the URL; narrowed to `detail`. Then **76 passed** (new file + `test_require_dependency.py` + `test_rbac_service.py`), rc 0 | Docstrings: "cinco factories" in the module and in `require_admin_subject()`; the service docstring states the order of the four checks |
| 2.3 | `_url()` rebuilt for `GET /drive-sync-events?collection_id=…`; `test_more_than_fifty_collection_ids_return_422_and_fifty_are_accepted`, `test_the_authorization_is_decided_before_the_query_is_validated`, `test_the_listing_route_is_bare_get_only_and_the_scoped_route_is_gone` (replaces the collection-scoped one). Run: **14 failed / 3 passed**, all 14 by assertion on **404** (route absent) | — | — |
| 2.4 | Guards observed RED against the new route before touching them: **4 failed** — `test_every_route_carries_an_authorization_decision` (`['GET /drive-sync-events']` unguarded), `test_no_protected_endpoint_allows_optional_project_id` (`7 >= 8`), `test_every_sources_and_drive_sync_route_requires_the_admin_subject` (`5 >= 6`), `test_openapi_exposes_no_manual_sync_trigger_endpoint` (anchor not in `[]`) | Schema `collection_id: list[str] = Field(max_length=COLLECTION_IDS_MAX)`, required, no `min_length`; route bare with `require_admin_subject_many()` passing `authorized.collection_ids`; scoped route removed; `main.py` comment and route docstring rewritten. Endpoint file **17/17 green** in that same run | The two schema tests that built `DriveSyncEventsQuery()` bare now pass `collection_id=[...]` (forced by the required field) |
| 2.5 | Same RED run as 2.4 | `_uses_require_admin_subject_many` (prefix `"require_admin_subject_many."`) in `_is_protected`; floor `>= 7` with the recount comment; new guard `test_every_multi_collection_route_requires_a_collection_id_list` (production floor `>= 1` + fixture: `/multi/missing` and `/multi/scalar` reported, `/multi/ok` not) | The detector reads both a plain `collection_id` query param and a field of a Pydantic query model (`get_origin(...) is list`, `is_required()`) |
| 2.6 | Same RED run as 2.4 | Scan by `_expected_factory(path)`: `"drive-sync-events" in path` → `require_admin_subject_many`, sources prefix → `require_admin_subject`; `_EXPECTED` sixth row `("GET", "/drive-sync-events")`; new fixture test `test_the_guard_reports_a_drive_sync_route_gated_by_the_single_collection_factory` | The old `:127` fixture (`.../drive-sync-events/both`) now uses `require_admin_subject_many()` + `require()`, so it is an offender **only** by the `require` clause |
| 2.7 | Same RED run as 2.4 | Trigger sweep over every path with a sync word (no `sources`/`collections` filter); anchor `GET /drive-sync-events`. **108 passed**, rc 0 | — |
| new guard tests | Written after the route existed, so their RED was observed with a throwaway probe file (`tests/unit/test_zz_bsm2_probe.py`, deleted right after, never staged) that monkeypatched each detector: prefix-only surface scan → the new fixture test and the production guard go red; `find_offenders` without the `require` clause → the `both` test goes red; `_declares_required_collection_id_list` always `True` → the multi guard goes red; `_uses_require_admin_subject_many` always `False` → the multi guard (floor) and `test_every_route_carries_an_authorization_decision` go red. **4/4 probes held** (`pytest.raises(AssertionError)`) | — | — |
| 2.8 | Reapointed tests against the new route before editing them (at `ccceddc`): **6 failed / 6 passed** (the three of `test_drive_sync_events_api.py` and the three drive-sync cases of the gate file, all 404). The new tests were written after the route, so their RED came from two temporary source mutants (backup `cp`, sha256 checked before mutating and after restoring): **M1** handler passes `query.collection_id` → `test_a_repeated_collection_id_returns_each_event_once` **1 failed**, `['otra-1', 'rep-2', 'rep-2', 'rep-2', 'rep-1', 'rep-1', ...]` (sha `dd4c5483…` restored); **M2** service filters instead of refusing → `test_a_foreign_collection_id_in_the_list_returns_403_without_events` **1 failed**, `assert 200 == 403` with `mio-1.docx` in the body (sha `0865ab53…` restored) | **15 passed**, rc 0 (both integration files, `mobeats_app` under RLS) | Third test beyond the task list: `test_more_than_fifty_ids_are_422_only_after_the_selection_is_authorized` (51 authorized → 422, 50 → 200, 51 foreign → 403) over the real stack |
| 2.9 | — | Sweep below, without `head` | — |

## Work Unit Evidence

| Unit | Focused test command and exact result | Runtime harness | Rollback boundary |
|---|---|---|---|
| A1 | `uv run pytest tests/unit/test_require_admin_subject_many.py tests/unit/test_require_dependency.py tests/unit/test_rbac_service.py` → **76 passed**, rc 0 | N/A: dependencies overridden, real `RbacService` over declared `AccessProfile`s | Revert `6f57d37` |
| A2 + A3 | `uv run pytest tests/unit/test_drive_sync_events_endpoint.py tests/unit/test_require_dependency.py tests/unit/test_sources_routes_require_admin_subject.py tests/unit/test_list_sources_endpoint.py tests/unit/test_require_admin_subject_many.py tests/unit/test_rbac_service.py` → **132 passed**, rc 0 | N/A: unit | Revert `ccceddc` (route, schema, `main.py` comment, docstrings, the three guard files) |
| A4 | `uv run pytest tests/integration/test_drive_sync_events_api.py tests/integration/test_sources_admin_subject_gate.py` → **15 passed** in 9.3 s, rc 0 | testcontainers Postgres, `mobeats_app` under RLS, Admin declared by resolver | Revert `4805503` (tests only) |

Static gates, verbatim from `.gitlab/ci/lint.yml` `lint:backend`, after A4: `ruff check .` → All
checks passed; `ruff format --check .` → 455 files already formatted; `mypy src` → no issues in 204
source files; `lint-imports` → 3 kept, 0 broken. `ruff format` re-wrapped one comprehension in
`test_require_dependency.py` and two calls in the integration files; no `# type: ignore` touched.

## 2.9 — references to the retired route (swept after the action, no `head`)

Backend (`apps/backend/src`, `apps/backend/tests`): **none live**. The remaining mentions of
`/collections/{collection_id}/drive-sync-events` are intentional: the router docstring (history),
the retired-route assertion of `test_the_listing_route_is_bare_get_only_and_the_scoped_route_is_gone`,
the `.../drive-sync-events/both` guard fixture, and the guard docstring that explains why a prefix
scan would miss the bare route.

Frontend, left for cluster 3 (the frontend still calls the retired route, so the screen answers
404 between this commit and F2 — D9, single MR):

- `apps/frontend/lib/api/useDriveSyncEvents.ts:3` (docstring) and **`:107` (the URL builder)**
- `apps/frontend/lib/pagination.ts:16`
- `apps/frontend/types/api.ts:1235`
- `apps/frontend/components/molecules/DriveSyncEventsTable.tsx:13` (comment)
- `apps/frontend/app/(app)/drive-sync-log/page.tsx:82` (comment about `/collections/null/...`)
- `apps/frontend/tests/unit/lib/api/useDriveSyncEvents.test.ts:4,87`
- `apps/frontend/tests/unit/lib/pagination.test.ts:14`
- `apps/frontend/tests/unit/app/drive-sync-log-page.test.tsx:306,375,396`

`openspec/specs/`: `api-endpoints:2286,2338,2455,2512,2721,2767` (rewritten by this change's
delta at archive) and `drive-sync-event-log:802` (a historical note about the `null` bug).

## Deviations and findings (cluster 2)

- **Contradiction with `tasks.md` 2.9**: it lists four places (`useDriveSyncEvents.ts`,
  `lib/pagination.ts:16`, `types/api.ts`, `main.py:212`). The tree has more, all comments or
  tests: `DriveSyncEventsTable.tsx:13`, `page.tsx:82`, `pagination.test.ts:14`,
  `drive-sync-log-page.test.tsx:306,375,396` and `useDriveSyncEvents.test.ts:4,87`.
- **Contradiction with `tasks.md` 2.6 (fixture `:127`)**: under the per-surface rule the `both`
  fixture, as written, was an offender for TWO reasons (wrong factory for the sync-log surface
  and `require()`), so the mutant "drop the `require` clause" would have survived it. Its admin
  dependency was switched to `require_admin_subject_many()`; the probe confirms it now dies.
- **Oracle assertion**: the problem+json `instance` echoes the request URL (path and ids), so
  "no id anywhere in the body" is false by construction; the no-oracle check reads `detail`.
- **Extra coverage**: an empty-selection 403 inside the foreign-id integration test and the extra
  51/50/foreign-51 integration test cover the brief's "lista vacía → 403" and "51 ids → 422"
  against the real stack; the unit files cover them without Postgres.
- **Pre-existing stale line citations** in `openspec/specs/` into `api/dependencies/rbac.py`
  (`api-endpoints:122` `:167`, `api-endpoints:2446` `:459`, `conversation-endpoints:165`
  `:436-437`, `general-query-scope:7,107,109` `:248-261`/`:269`, `rbac-authorization:203` `:108`)
  and `rbac-authorization:32` (`authorize_org` `:260`) were already wrong at `9c94444` and are
  now shifted further by this batch's docstrings. Not fixed here: correcting a wrong pointer is
  a different change from keeping a right one right. Listed for the archive.

## Contract for the frontend (cluster 3) — `GET /drive-sync-events`

- Query: `collection_id` repeated, **required**, 1–50 values (a repeated id counts once, order
  kept); `limit` (default `PAGE_SIZE_DEFAULT`, max `PAGE_SIZE_MAX`), `before` (opaque cursor),
  `file_id`, `unattributed` (bool, default false). Any other parameter → 422 (`extra="forbid"`).
- 200: `{events: DriveSyncEventOut[], next_cursor: string | null, sync_schedule: {enabled,
  minutes_past_hour}}` — one sequence ordered by `(occurred_at, seq)` desc across the selection;
  each event carries its own `collection_id` (null only in the `unattributed` bucket). No total.
- 401 no/invalid token. 403 (problem+json, generic detail) for an empty list, a blank id, an id
  outside the caller's resolved set, a non-Admin subject or an empty `sub`. 422 for more than 50
  ids, `limit` out of range or a cursor that does not decode — always decided AFTER the 403s.

---

# Cluster 3 — Frontend (F1–F4)

Every vitest run below: `npx vitest run --maxWorkers=2 --reporter=json` from `apps/frontend`
(cwd `C:/…`, uppercase), **concrete files only**, output to a file, `rc` read directly (no pipe),
and a file counted as executed only when it reported ≥1 assertion. `$GUARDS` here = the ten
transversal guards of the brief: `token-ledger`, `token-contrast`, `tokens`,
`no-light-mode-tokens`, `no-hardcoded-colors`, `no-viewport-height-in-app-shell-pages`,
`no-app-shell-page-gutter`, `native-control-themed-background`, `admin-screens-subject-gate`,
`text-field`. `$SOURCES` = `sources-page`, `SourcesFilterBar`, `CollectionMultiSelector`,
`sourcesSelection`, `sourcesSelectionStore`.

Safety net before any edit: `$GUARDS` + `$SOURCES` + `drive-sync-log-page`,
`useDriveSyncEvents`, `DriveSyncEventsTable`, `DriveSyncEventsTableSection`, `pagination` →
**20/20 files with assertions, 206 passed**, rc 0.

## Commits

| Unit | Commit | Subject |
|---|---|---|
| F1 + F2 | `0ed2efe` | `feat(bitacora): selección neutra, store propio y hook multi` |
| F3 | `5a62c7a` | `feat(bitacora): la columna Colección nombra la colección de cada fila` |
| F4 | `9f1ac3c` | `feat(bitacora): selección múltiple de colecciones en Sincronización de documentos` |

F1+F2 and F3 each leave the page on a **bridge** so every commit typechecks and stays green: after
F2 the page passes `[queryCollectionId]` (or `[]`) to the hook, after F3 it passes the linked-only
name map. F4 replaces both. The two URL assertions of the page tests
(`/collections/col-2/drive-sync-events`) were reapointed to `collection_id=col-2` in the F2 commit
for the same reason.

## TDD Cycle Evidence

| Task | RED (observed) | GREEN | TRIANGULATE / REFACTOR |
|---|---|---|---|
| 3.1 | New `tests/unit/lib/collectionSelection.test.ts` (2) and `tests/unit/stores/driveSyncLogSelectionStore.test.ts` (4). Run 1: 2 files failed at import (modules absent) — not accepted as RED. Fake-it skeleton (a COPY of the rules instead of a re-export; store with default `[]` and key `"todo"`). Run 2: **3 failed by assertion** — `expected [Function resolveSelectedCollectionIds] to be [Function …]` (a copy is not the same function), `expected [] to be 'all'`, `expected 'todo' to be 'mobeats_kb.drive_sync_log_collection_…'` | `lib/collectionSelection.ts` (the four rules MOVED, `CollectionSelection = "all" \| string[]`); `lib/sourcesSelection.ts` is now a re-export (`SourcesCollectionSelection = CollectionSelection`); `CollectionMultiSelector` imports the neutral type; `stores/driveSyncLogSelectionStore.ts` (own key, sessionStorage, default `"all"`, no `collectionStore` import). New files + `$SOURCES` → **7 files, 63 passed**, rc 0 | The `/sources` tests were not touched; the identity test is what forbids a copy |
| 3.2 | `useDriveSyncEvents.test.ts`: `..._requests_the_multi_collection_keyset_page` (replaces `..._requests_the_collection_scoped_keyset_page`), `..._keys_the_same_set_the_same_way_in_any_order`, `..._is_disabled_without_a_collection` (empty and 51, plus exactly 50 DOES request, so a hard-coded `enabled: false` cannot pass); every other test moved to `collectionIds: [...]`. Run: **8 failed / 3 passed, all by assertion** (`expected false to be true` on `isSuccess`, key inequality) | Hook: `collectionIds`, ids sorted for URL and key, `collection_id` appended once per id, `GET /drive-sync-events?…`, `enabled: isRequestableSelection(ids)` (`0 < n ≤ DRIVE_SYNC_EVENTS_MAX_COLLECTIONS = 50`), no `placeholderData`. **11 passed**, rc 0. Route comments in `lib/pagination.ts`, `types/api.ts`, `pagination.test.ts` | `isRequestableSelection` is exported so the page's refresh guard and the hook's `enabled` read the same rule |
| 3.3 | `test_drive_sync_log_collection_column_names_each_rows_own_collection` (A, B named; C falls back to its id). Run: **2 failed by assertion** — the new test (`expected '' to be 'Tienda Nube'`) and `…_renders_the_moment_in_utc_and_the_file_of_each_row` (prop renamed, name missing) | `collectionName: string` → `collectionNames: Record<string, string>` in both components; the cell renders `collectionNames[event.collection_id] ?? event.collection_id`; `null` keeps its text. **19 passed**, rc 0 | Column-2 comment and the `DriveSyncEventsTable.tsx:13` route comment rewritten |
| 3.4 | Page test file rebuilt by line index (header, the store-based `beforeEach`, helpers `rememberSelection`/`requestedIds`/`toggleOption`). Run: **18 failed / 14 passed, all by assertion or missing role** (no multi-selector trigger, `expected ['col-2'] to deeply equal ['col-1','col-2']` — the page was reading the chat store, `not to match …collectionStore`, `not to match /en esta página/`, missing `status`, missing `drive-sync-log-state`, requests made with an empty selection) | Page rewritten: `CollectionMultiSelector` over the linked ids; names from the WHOLE resolved set; `useDriveSyncLogCollectionSelection` + `handleSelectionChange` (writes the store, empties the stack); drop notice derived in render (named / generic, `role="status"`, never writes the store); refresh guard in the control (`disabled` + early return) on the RESOLVED selection; empty / over-cap / loading / none-linked / failed states; run header without the page count for 2+; subtitle one / all / N; docstring. **32 passed**, rc 0 | Probe (not the cluster-4 round): `placeholderData: keepPreviousData` added to the hook → **exactly** `test_drive_sync_log_never_paints_the_page_of_a_previous_selection` red (`expected [<tr>…] to have a length of +0 but got 2`); restored by `cp`, sha256 `a4e530d98205a93c` before and after |

### Page tests: the six the brief listed, decided one by one (grep of each name in `openspec/specs/` first: **zero** citations for all six)

| Test | Decision |
|---|---|
| `…_says_nothing_about_the_link_of_a_collection_it_does_not_know` | **Retired** → `test_drive_sync_log_drops_an_unknown_remembered_collection_with_a_generic_notice` (same claim under the new model: nothing is said about the carpeta of an unknown id) |
| `…_still_explains_a_known_active_collection_without_a_folder` | **Retired** → `test_drive_sync_log_drops_a_remembered_collection_that_lost_its_folder_with_a_notice` |
| `…_refresh_is_disabled_when_the_active_collection_is_not_linked` | **Rewritten** as `test_drive_sync_log_refresh_is_disabled_when_the_remembered_selection_resolves_to_nothing` (remembered ≠ requestable is the same divergence it guarded) |
| `…_refresh_stays_enabled_when_the_active_collection_is_linked` | **Retired**: its anti-regression half is `test_drive_sync_log_refresh_button_refetches` (spec-cited), which clicks an enabled button and needs the request |
| `…_does_not_claim_anything_about_the_link_while_collections_load` | **Kept, GIVEN rewritten** (remembered list with a droppable id; asserts no notice and no request) |
| `…_keeps_loading_failed_and_unlinked_as_three_distinct_states` | **Kept, GIVEN rewritten** (no chat store); `statusText()` now reads `data-testid="drive-sync-log-state"` instead of "the last `<p>` of `<main>`", because the drop notice and the loading copy changed the paragraph count |

Also retired: `test_drive_sync_log_explains_an_active_collection_without_a_linked_folder`, cited in
the BASE spec (`drive-sync-event-log:875`) and marked RETIRED by this change's delta, replaced by
the "lost its folder" test above.

Created (scenarios of the delta): `…_defaults_to_all_linked_collections`,
`…_selection_never_touches_the_chat_active_collection`,
`…_page_does_not_import_the_chat_collection_store`,
`…_never_paints_the_page_of_a_previous_selection`, `…_subtitle_names_one_says_all_or_counts`,
`…_run_header_counts_page_events_only_for_a_single_collection`,
`…_asks_to_narrow_a_selection_over_fifty_without_requesting`, the two drop tests,
`…_drop_notice_waits_for_the_collections_and_stays_until_the_selection_changes`. Changed GIVEN:
`…_without_a_collection_asks_for_one_…`, `…_renders_its_own_collection_selector_and_fetches_on_select`,
`…_resets_the_cursor_stack_when_the_collection_changes`,
`…_selector_offers_only_collections_with_a_linked_folder` (now opens the listbox; the shared
sweep gained `CollectionMultiSelector.tsx`, anchor 4 → 5), `…_states_that_no_collection_has_a_linked_folder`,
`…_refresh_never_requests_without_a_collection`, `…_says_nothing_about_the_schedule_without_a_response`,
`…_announces_the_failure_to_read_the_collection_list`, and the member-denial test (its selector
query now matches "Seleccionar colecciones").

## Work Unit Evidence

| Unit | Focused test command and exact result | Runtime harness | Rollback boundary |
|---|---|---|---|
| F1 + F2 | new files + `$GUARDS` + `$SOURCES` + the five drive-sync files → **22 files with assertions, 213 passed**, rc 0; `npm run typecheck` rc 0; `npm run lint` clean | N/A: jsdom, test `QueryClient` | Revert `0ed2efe` |
| F3 | `$GUARDS` + the five drive-sync files → **15 files, 151 passed**, rc 0; typecheck rc 0 | N/A: jsdom | Revert `5a62c7a` |
| F4 (cluster close) | new files + `$GUARDS` + `$SOURCES` + the five drive-sync files → **22 files with assertions, 217 passed**, rc 0; `npm run typecheck` rc 0; `npm run lint` → no warnings or errors | N/A: jsdom; the real backend contract is fixed by clusters 1–2 | Revert `9f1ac3c` |

e2e: `grep -rli "drive-sync|sincronizaci|Seleccionar colecciones" tests/e2e` → **0 files**, so no
Playwright spec is affected and none was run. `/sources` keeps its conduct: its five test files ran
green in every run above, untouched.

Sweeps, after the action and without `head`: the retired route
(`collections/…/drive-sync-events`) in `apps/frontend` (ts/tsx, excluding `node_modules`,
`coverage`, `.next`) → **0**; `collectionStore|activeCollection` in `drive-sync-log/page.tsx` → one
line, the docstring sentence that says the page does not use it.

## Deviations and findings (cluster 3)

- **Loading copy is new**: with `GET /collections` pending the page now says "Cargando tus
  colecciones…". Before, loading showed the "elegí una colección" prompt, which under the new
  default `"all"` would ask to choose while "Todas" is already chosen. The spec does not fix the
  loading text; it only forbids claims about the link while loading, which still holds.
- **Empty-selection subtitle**: the spec lists one / all / N. With nothing resolved the page says
  "…de las colecciones que elijas…" instead of "0 colecciones" (and never a `—`). With `"all"`
  resolving to exactly one linked collection the subtitle names it (the "una colección resuelta"
  clause is checked first, same order as the spec and D9).
- **Drop notice with several ids**: one line per known dropped collection plus at most one generic
  line for any number of unknown ids. The notice also shows when no collection is linked at all
  (both statements are true and the spec requires the notice whenever a remembered list has
  dropped ids).
- **Refresh guard is double**: `disabled` AND an early return in the handler, both on
  `isRequestableSelection(selectedIds)` — the same predicate the hook uses for `enabled`.
- **Pre-existing, not fixed (out of scope)**: while a new selection loads, the table's own empty
  row says "No hay eventos de sincronización para mostrar" (no `placeholderData` makes `events`
  empty during the fetch). This was already true for the first load and for every filter/page
  change; it is now also visible on every selection change. It is a claim about data during a load,
  the same family the spec forbids for the empty selection. Candidate for a follow-up.
- **Contradiction with `tasks.md` §F1 command**: the listed runner filter
  `npm run test -- collectionSelection sourcesSelection driveSyncLogSelectionStore
  CollectionMultiSelector sources-page $GUARDS` names a `collectionSelection` test file the task
  does not ask to create; it was created (`tests/unit/lib/collectionSelection.test.ts`) because the
  re-export needs an identity assertion, otherwise a copy of the rules passes every `/sources` test.
- **Contradiction with `tasks.md` §F3**: F3 has no commit subject in the task list, and the brief
  asks for commits per unit; it got its own commit (`5a62c7a`).
- **Prettier is not a gate** and the touched CRLF files were already non-conforming at HEAD
  (`prettier --check` on HEAD's `useDriveSyncEvents.ts` warns too); line endings were preserved
  per file (CRLF where CRLF, the new store in LF like `sourcesSelectionStore.ts`).
