# Apply progress: bitacora-seleccion-multiple

**Mode**: Strict TDD. **Lane**: Grande. **Branch**: `feat/bitacora-seleccion-multiple`.

| Cluster | Tasks | State |
|---|---|---|
| 1 — Multi-collection listing (L1–L4) | 1.1–1.7 | **done** (batch 1) |
| 2 — Authorization, route and guards (A1–A4) | 2.1–2.9 | **done** (batch 2) |
| 3 — Frontend (F1–F4) | 3.1–3.4 | pending |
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
