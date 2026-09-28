# Apply progress: bitacora-seleccion-multiple

**Mode**: Strict TDD. **Lane**: Grande. **Branch**: `feat/bitacora-seleccion-multiple`.

| Cluster | Tasks | State |
|---|---|---|
| 1 — Multi-collection listing (L1–L4) | 1.1–1.7 | **done** (this batch) |
| 2 — Authorization, route and guards (A1–A4) | 2.1–2.9 | pending |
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
