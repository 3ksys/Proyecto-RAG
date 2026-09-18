# Apply progress: drive-shared-drive-sync

**Batches 1–5 of N** — clusters **A**, **B** (tasks 1.1 – 1.14), **C** (2.1 – 2.9),
**D** (2.10 – 2.29), **E** (2.30 – 2.39 + 2.32b) and **F** (2.40 – 2.46). **61 / 82 units.**
Cluster G (3.x) and phases 4 – 5 pending. Each batch APPENDS its own sections; nothing above is
rewritten, so a header that contradicts a later section is the later section's to correct.
**Mode**: Strict TDD (active, not degraded). **Delivery**: `single-pr` with `size:exception`
registered before this phase. **Branch**: `feat/drive-shared-drive-sync`.
**Runner**: `uv run pytest` from `apps/backend`. **Docker**: 28.1.1, verified with
`docker version` (never by ports). Every integration run below used
`KB_REQUIRE_INTEGRATION=1`, so a skip would have been an error — none skipped.

---

## Status

| Cluster | Tasks | State |
|---|---|---|
| A — `DrivePort` + exceptions + WIF/httpx adapter + link parsing | 1.1 – 1.8 | **done** |
| B — migration (3 tables + RLS FORCE + policies + composite FKs + `collections` columns + role) + sync repository | 1.9 – 1.14 | **done** |
| C — `PUT .../link` validates before persisting, persists the resolved identity, enqueues the initial sync, and the four PUT tests of §0.5 are inverted/injected | 2.1 – 2.9 | **done** (batch 2) |
| D — the sync engine: drain, dispatch, ancestors, initial sync, dedupe, materialization | 2.10 – 2.29 | **done** (batch 3) |
| E — the file state machine: `removed` verdict, suspension, lift, tombstone | 2.30 – 2.39 + 2.32b | **done** (batch 4) |
| F — cron, composition root, corpus lock, settings, stale-error cleanup | 2.40 – 2.46 | **done** (batch 5) |
| G + phases 4 – 5 | 3.1 – 5.9 | not started |

61 / 82 units complete. No unit blocked.

---

## Commits (this batch)

| SHA | Work unit | Rollback boundary |
|---|---|---|
| `3b9d476` | `feat(drive): DrivePort de solo lectura con adapter WIF sobre httpx` | `ports/drive_port.py` + `infrastructure/adapters/drive/` — deletable without touching anything that existed |
| `6bc11bd` | `feat(drive): migracion aditiva del estado de sync con RLS forzada` | `alembic downgrade f9a0b1c2d3e4` — additive, destroys no ingested content (proven by test) |
| `beb301b` | `feat(drive): repositorio del estado de sync con una transaccion por org` | `ports/drive_sync_repository_port.py` + `.../postgres/drive_sync_repository.py` — no production caller yet |

Nothing pushed, no PR opened (repo rule: push/PR/merge are the user's).

---

## TDD Cycle Evidence

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 1.1 | `tests/unit/test_drive_port.py` | Unit | N/A (new) | Yes — `ModuleNotFoundError`, exit 2 | Yes — 27 passed | Yes — 5 exception leaves × pairwise non-subclass | None needed |
| 1.2 | `tests/unit/test_drive_port.py` | Unit | N/A (new) | Yes (same run) | Yes | Yes — 8 abstract methods asserted | None needed |
| 1.3 | `tests/unit/test_drive_adapter.py` | Unit | N/A (new) | Yes — collection error | Yes | Yes — 4 endpoints in one capture | Extracted `_params` so the flag has ONE home |
| 1.4 | `tests/unit/test_drive_port.py` | Unit | N/A (new) | Yes | Yes | Yes — field scan + `TypeError` + scope + chart scan | `_AwsCredentialsFactory` alias replaced scattered `type: ignore` |
| 1.5 | `tests/unit/test_drive_adapter.py` | Unit | N/A (new) | Yes | Yes | Yes — 404/403/503/429 parametrised | `_translate` extracted (pure) |
| 1.6 | `tests/unit/test_drive_adapter.py` | Unit | N/A (new) | Yes | Yes | Yes — 6 unparseable + 5 accepted link shapes | `_parse_folder_id` is a pure function |
| 1.7 | `tests/unit/test_drive_adapter.py` | Unit | N/A (new) | Yes | Yes | Yes — happy / 403 / 404 / unparseable | None needed |
| 1.8 | `tests/unit/test_drive_port.py` | Unit (AST) | N/A (new) | Yes — the port module did not exist | Yes | Single (structural guard) | None needed |
| 1.9 | `tests/integration/test_drive_sync_rls.py` | Integration (testcontainers) | N/A (new) | Yes — 2 failed / 6 errors / 1 passed | Yes — 9 passed | Yes — catalogue AND behaviour per property | None needed |
| 1.10 | same | Integration | N/A (new) | Yes | Yes | Yes — 3 tables × (enabled, forced) | Loops over `_TABLES` instead of 3 copies |
| 1.11 | same | Integration | N/A (new) | Yes | Yes | Yes — valid value + rejected `'activo'` | None needed |
| 1.12 | same | Integration | N/A (new) | Yes | Yes | Yes — cross-tenant cursors AND zero content rows | None needed |
| 1.13 | same | Integration | N/A (new) | Yes | Yes | Single (one rollback path) | None needed |
| 1.14 | `tests/integration/test_drive_sync_repository.py` | Integration | N/A (new) | Yes — `ModuleNotFoundError` | Yes — 7 passed | Yes — 7 tests, each with a negative control | `_to_cursor` / `_to_file_state` extracted |

### Test summary

- Tests written: **34** (27 unit incl. parametrised cases, 9 + 7 integration = 16 integration).
- Tests passing: **34**. Skipped: **0** under `KB_REQUIRE_INTEGRATION=1`.
- Layers: Unit (27), Integration (16). E2E: 0 — no user-visible surface in this batch.
- Approval tests: none — no refactoring task in this batch.
- Pure functions created: `_parse_folder_id`, `HttpDriveAdapter._translate`,
  `HttpDriveAdapter._params`, `HttpDriveAdapter._to_file`, `_to_cursor`, `_to_file_state`.

---

## Work Unit Evidence

### A — port + adapter (`3b9d476`)

| Evidence | Value |
|---|---|
| Focused test command | `uv run pytest tests/unit/test_drive_port.py tests/unit/test_drive_adapter.py --no-cov -q` |
| Exact result | `27 passed in 10.43s`, exit 0 |
| Runtime harness | `scripts/drive_read_probe.py -n mobeats-kb-dev` — **already verified in dev on 2026-09-16** (3 files listed, no keys). NOT re-run in this batch: it needs a pod with IRSA, which does not exist locally. The adapter is a port of that verified chain, so the real-API evidence is the probe's, and it is cited, not claimed. |
| Mutation evidence | `_params` returning `{}` instead of `{"supportsAllDrives": "true"}` → `2 failed, 20 passed`, exit 1. Mutant killed. Reverted with `cp`, `md5sum -c` OK. |
| Rollback boundary | Delete `ports/drive_port.py`, `infrastructure/adapters/drive/`, the two unit test files, and the 2 lines added to `ports/__init__.py`. Nothing else references them. |

### B1 — migration (`6bc11bd`)

| Evidence | Value |
|---|---|
| Focused test command | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_rls.py --no-cov -q` |
| Exact result | `9 passed, 1 warning in 17.67s`, exit 0, **0 skipped** |
| Runtime harness | `upgrade → downgrade f9a0b1c2d3e4 → upgrade head` exercised **inside** the suite by `test_drive_sync_migration_downgrades_and_reupgrades_cleanly`: real `alembic` subprocesses, asserting the tables and the 4 `collections` columns are gone, the seeded collection SURVIVES, and the re-upgrade restores all three tables. |
| Mutation evidence | Removing `FORCE ROW LEVEL SECURITY` → `1 failed, 8 passed`, exit 1, failing precisely on `test_new_drive_sync_tables_have_rls_enabled_and_forced`. Mutant killed. Reverted with `cp`, `md5sum -c` OK. |
| Regression sweep | `test_rls_multitenancy.py`, `test_reconciler_role_policy.py`, `test_mvp1_access_model.py`, `test_reset_dev_wipe.py` → initially `1 failed, 61 passed` (see Finding 4), after the fix `28 passed` on the affected module. Plus `test_areas_write_surface.py`, `test_list_sources_rls.py`, `test_areas_catalog.py` → `46 passed`. |
| Rollback boundary | `alembic downgrade f9a0b1c2d3e4` plus deleting the revision file. Additive migration: it touches no existing table except adding 4 nullable columns to `collections`. |

### B2 — sync repository (`beb301b`)

| Evidence | Value |
|---|---|
| Focused test command | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_repository.py --no-cov -q` |
| Exact result | `7 passed, 1 warning in 20.81s`, exit 0, **0 skipped** |
| Runtime harness | Real Postgres via testcontainers, two real roles (`mobeats_app` and `mobeats_drive_sync`, the latter granted LOGIN in-fixture because the migration ships it NOLOGIN). The cross-tenant/fail-closed contrast is exercised against the actual policies, not a double. |
| Mutation evidence | Not run for this unit: it is not a security guard in the sense of 4.5 (the guards there are the 403/404 branch and the suspension decision, both in clusters D/E). The per-org GUC IS a boundary and is covered behaviourally by `test_file_state_of_one_org_is_invisible_to_another`, which seeds the SAME `file_id` in both tenants so dropping the GUC reads the other org's row. |
| Rollback boundary | Delete the port, the adapter and the test file. No production caller exists yet (cluster D wires it). |

---

## Static gates on the batch's files

| Gate | Result |
|---|---|
| `ruff check` | All checks passed |
| `ruff format --check` | All files already formatted |
| `mypy` (strict) | Success, no issues (4 + 2 source files) |
| `lint-imports` | 3 contracts kept, 0 broken — `pyproject.toml` **untouched**, as 0.6 requires |
| `# type: ignore` displacement check | None added. `wif_credentials.py` uses an `Any`-typed factory alias INSTEAD of `type: ignore`, precisely because this repo measured `ruff format` moving such a comment off its error line (2026-09-01). |
| `git diff --stat` proportionality | Every file proportional; `test_rls_multitenancy.py` (CRLF) edited with `io.open(..., newline="")` and shows 24+/14- for a ~15-line change, not a whole-file rewrite. |

`task ci:validate` and the once-per-change full suite are Phase 4 (4.7 / 4.8), not this batch.

---

## Findings — contradictions between tasks, specs, design and the code

Reported, never silently accommodated.

### 1. The design's exception list cannot satisfy the spec's own scenarios

`design.md:369-372` lists four types: `DriveError`, `DriveNotFound`, `DriveAccessDenied`,
`DriveExportTooLarge`. But spec `drive-connector` demands two more distinctions **by type**:

- *"un fallo de credencial MUST NOT propagarse como ausencia de contenido"* → nothing in the
  design's list is a credential failure.
- *"Un veredicto negativo MUST distinguir al menos tres causas: link no parseable, carpeta
  inexistente (404) y acceso denegado (403)"* → only two of the three exist in the list.
- `desambiguacion-404-vs-403` also requires *"cualquier otro error (5xx, timeout, cuota) MUST
  tratarse como indeterminado"* → no type for that either.

**Resolved in favour of the spec** (it is authoritative over behaviour): added
`DriveCredentialError`, `DriveLinkNotParseable` and `DriveUnavailable`, all under `DriveError`,
none a subclass of another leaf. Cluster E (2.30/2.31) will consume `DriveUnavailable` for the
indeterminate branch.

### 2. The design's `DrivePort` has no listing operation, and the spec requires one

The requirement is literally named `driveport-expone-listado-descarga-export-y-cambios`, and its
scenario says *"se ejecutan listado, metadatos y cambios"*. `design.md:374-382` lists seven
methods and none of them lists a folder. Task 1.2 copies that list; task 1.3 copies the scenario.
**tasks.md contradicts itself here**, not just the design.

**Resolved**: added `list_folder_children(drive_id, folder_id, page_token=None) -> FilePage`.
It is also what Q6's breadth-first initial listing (task 2.20) will need — without it, cluster D
would have had to add an operation to the port anyway.

### 3. `task 5.7` is incomplete: the C2 deriva lives in THREE places in `design.md`, not one

5.7(b) says to fix "la rama 404 del diagrama 3". Grepped without `head`: `sources.status` gaining
`'suspended'` appears at

- `design.md:97-99` — §Modelo de datos, in prose: *"el `CHECK` de `b3c4d5e6f7a8:63` se amplía con
  `'suspended'`"*;
- `design.md:273` — diagram 3 (the one 5.7 names);
- `design.md:399` — §Cambios de archivos: *"3 tablas + columnas de `collections` + rol + `CHECK`
  de `sources.status`"*.

Fixing only the diagram leaves two live statements telling the next reader to widen the check.
**5.7(b) must be rewritten to cover all three.** (C4 / `DRIVE_SYNC_MAX_DISPATCH_PER_RUN` **is**
single-occurrence — verified, 1 hit in `design.md`, at line 245. 5.7(a) is correct as written.)

The migration honours `tasks.md`: the check is untouched, and
`test_sources_status_check_still_excludes_suspended` fails if anybody "completes" the design.

### 4. `test_composite_fks_survive_rename` broke — correctly — and had a latent weakness

`tests/integration/test_rls_multitenancy.py` asserts an **exhaustive** list of composite FKs to
`collections`. Three new ones landed, so it failed: `assert 5 == 3`. This is the repo's own
"a focused set is blind where the change is" lesson arriving on schedule — the cluster-B focused
command would never have run this file.

Extended with the three new entries. **And its shape was fixed**: it built
`{table: definition}`, which silently collapses two FKs on the same relation into one — and
`drive_file_state` has exactly that shape (`collection_id` and `suspended_from_collection_id`).
Under the old form one of its two constraints would have gone unasserted while the count still
matched. It now keys by `(table, definition)`.

### 5. No task anywhere wires the Drive settings into the Helm chart

Spec `drive-connector` scenario *"la configuración no admite una clave privada"* says to enumerate
*"sus campos **y los Secrets que el chart monta para el worker**"*. Task 2.44 adds the settings to
`api/settings.py` and stops there; nothing in the 82 units touches
`charts/mobeats-kb/templates/worker-deployment.yaml` or `secrets.yaml`. Without that, the sync
cannot be configured in any environment.

Covered so far only negatively: `test_drive_credentials_never_accept_a_service_account_private_key`
scans both chart files and fails if Drive key material ever appears there. **Cluster F needs a unit
for the positive half.**

### 6. Undecided: which role writes `sources` during dispatch

D20 grants `mobeats_drive_sync` a cross-tenant `SELECT` on the cursor and says *"toda escritura va
con el GUC del org"*; D14 says the dispatch stage does *"upsert source + state='ingested'"*. Nothing
in the design or in tasks says whether that upsert runs as `mobeats_drive_sync` or as `mobeats_app`.

This migration grants the sync role `SELECT, INSERT, UPDATE` on the **three `drive_*` tables only**
(still GUC-bound: `tenant_isolation_*` has no `TO` clause, so its `WITH CHECK` refuses an unscoped
write). It does **not** grant anything on `sources` or `chunks`, because inventing a privilege
expansion neither document asked for is worse than surfacing the gap. **Cluster D/F must decide**:
either add the grant in a follow-up migration, or open the source-writing transaction with the app
DSN. It will fail loudly (`permission denied`), not silently.

### 7. `reset_dev.py` docstring now under-reports the cluster roles

`infrastructure/ops/reset_dev.py:13` enumerates `mobeats_app`, `mobeats_identity`,
`mobeats_reconciler`. `mobeats_drive_sync` is now a fourth. **Functionally harmless** — verified:
tables are discovered dynamically (`PRESERVED_TABLES` only excludes `alembic_version`), so the new
tables are wiped, and the module never drops roles. It is prose that has gone stale. One line, for
Phase 5.

### 8. Evidence note — the composite FK caught a defect in my own test

`drive_file_state.source_id` carries `(source_id, org_id) REFERENCES sources(id, org_id)`. The
first version of `test_upsert_file_state_...` used a freshly generated uuid and got
`ForeignKeyViolationError`. The constraint was right; the **test** was fixed (it now seeds a real
`sources` row). Recorded because "the test failed, so relax the constraint" is the tempting wrong
move, and because it is unplanned proof that the FK is enforced and not merely declared.

---

## Deviations from tasks.md (all declared)

1. **RED steps 1.1/1.8 and 1.3/1.6 were written in one RED step each**, not four. Every one of
   those tests fails on "the module does not exist", so writing them separately would have produced
   four identical `ModuleNotFoundError` runs and zero extra information. The RED-before-GREEN law
   held in every case: no production line was written before its test.
2. **`DriveUnavailable` added** beyond the two types Finding 1 justifies — required by
   `desambiguacion-404-vs-403`'s "indeterminado" scenario (cluster E consumes it).
3. **`list_folder_children` added to the port** — see Finding 2.
4. **`test_sources_status_check_still_excludes_suspended` was green on its first run.** It is a
   regression guard for a decision NOT to do something, so it has no RED phase by construction. It
   is listed honestly rather than dressed up as a TDD cycle.
5. The three `drive_*` tables carry a surrogate `id uuid PRIMARY KEY` on top of their natural key
   (`(org_id, drive_id)` etc.). `design.md` only names the natural keys, but task 1.10 requires
   `UNIQUE (id, org_id)`, which needs an `id`. Both keys exist; the natural key is `UNIQUE`.

---

## Risks carried into the next batches

- **Finding 6 (role grants on `sources`)** is the one that can stop cluster D.
- **Finding 5 (chart wiring)** is the one that can stop deployment even with every test green.
- `.claude/settings.local.json` is modified in the working tree and is **outside this change's
  scope**. Per the repo's own gotcha, the tracked half of a `review-start` target is filled with
  ANY modified file, so it must be committed or stashed **before** `review-start` — excluding it
  from the untracked manifest is not enough.
- `DRIVE_SYNC_MAX_IN_FLIGHT` default 20 remains **unmeasured** (task 4.6). Nothing in this batch
  reads it yet.
- R3 (`files.export` never exercised against the real API) is untouched by this batch; the adapter
  implements `export()` but no test drives a real Google-native file. Task 4.4's label stands.

---
---

# Batch 2 — cluster C (tasks 2.1 – 2.9)

**Mode**: Strict TDD (active, not degraded — with ONE declared breach, see Deviations D-C3).
**Docker**: 28.1.1, verified with `docker version`, never by ports. Every integration run used
`KB_REQUIRE_INTEGRATION=1`, so a skip would have been an error — **0 skipped** in every run.

## Commits (batch 2)

| SHA | Work unit | Rollback boundary |
|---|---|---|
| `c1942f3` | `feat(drive): el PUT del link verifica acceso efectivo antes de persistir` (2.1 – 2.5) | Revert the commit: `application/use_cases/verify_drive_link.py` and `get_drive_port` are new files/symbols with no other caller; `areas.py` returns to the single-transaction handler. The 2 settings and the spec-merge requirement revert with it. |
| `035bb1e` | `feat(drive): el alta del vinculo encola la sincronizacion inicial` (2.6 – 2.9) | The enqueue is ONE `if` block at the end of `put_folder_link` (step 4) plus its tests. Deleting it leaves the verification and persistence intact — the folder stays `pendiente` and the cron backstop is exactly the documented fallback. |

Nothing pushed, no PR opened (repo rule: push/PR/merge are the user's).

## TDD Cycle Evidence (batch 2)

| Task | Test(s) | Layer | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|
| 2.1 | `..._rejects_a_link_the_service_account_cannot_read`, `..._failure_preserves_the_previous_link` | Integration (testcontainers) | **Yes, behavioural** — `7 failed, 1 passed` with the port plumbing present and the router unwired | Yes — `8 passed`, exit 0 | Yes — rejection asserted on the API response AND on the row, with and without a previous link | None needed |
| 2.2 | same run | Integration + Unit | Yes (same RED) | Yes | Yes — `tests/unit/test_verify_drive_link.py` adds the type-preservation case HTTP cannot observe | Policy extracted into `VerifyDriveLinkUseCase`; the type→status table became `_drive_error_response` (pure) |
| 2.3 | `..._persists_the_resolved_drive_and_folder_identity` | Integration | Yes (same RED) | Yes | Yes — `drive_id`/`folder_id` deliberately DIFFERENT values, so swapping the two columns fails | None needed |
| 2.4 | `test_put_folder_link_calls_drive_to_validate_the_link` (**inversion** of `..._does_not_call_drive_...`) | Integration | Yes (same RED) | Yes | Single (one ordering property) | Instrument changed from an httpx-transport spy to a `DrivePort` double |
| 2.5 | `..._creates_link_without_previous_value`, `..._changes_an_already_linked_folder`, `..._invalid_sensitivity_returns_422` | Integration | 2 of 3 RED; the 422 one is an **absence guard with no RED by construction** | Yes | Yes — the change case asserts BOTH links were verified, not just the first | None needed |
| 2.6 | `..._enqueues_the_initial_sync_on_success`, `..._enqueues_nothing_when_validation_fails`, `test_initial_sync_job_never_sees_the_folder_without_resolved_identity`, `..._keeps_the_link_when_enqueueing_fails` | Integration | **RED obtained by removing the enqueue block** (`3 failed, 6 passed`) — the implementation was written before these tests (breach D-C3) | Yes — `45 passed` on the whole file | Yes — success / rejected / queue-down / read-at-enqueue-time | None needed |
| 2.7 | same | Integration | same | Yes | — | None needed |
| 2.8 | `test_relinking_the_same_folder_enqueues_again_without_reingesting`, `..._to_a_different_folder_keeps_the_previously_ingested_content` | Integration | 1 of 2 RED (the re-enqueue one); the content-preservation one is an absence guard | Yes | Yes — same identity and different identity | None needed |
| 2.9 | `test_no_folder_has_a_link_without_resolved_drive_identity`, `test_folders_linked_count_counts_only_verified_links`, `test_unlinking_a_folder_keeps_the_already_ingested_content` | Integration | No RED — all three are invariant/absence guards over behaviour introduced by 2.2/2.3 | Yes | Yes — 3 folders swept, rejected link counted, unlink + chunk survival | None needed |

### Test summary (batch 2)

- Tests written: **16** (13 integration on `test_areas_write_surface.py`, 3 unit on the use case).
- Tests passing: **16**. Skipped: **0** under `KB_REQUIRE_INTEGRATION=1`.
- Tests **inverted**: 1 (`..._does_not_call_drive_...` → `..._calls_drive_...`).
- Tests **modified to inject the port double**: 3 (§0.5's `:791`, `:810`, `:833`).
- Pure functions created: `_drive_error_response`.

## Work Unit Evidence (batch 2)

### C1 — verification before persistence (`c1942f3`, tasks 2.1 – 2.5)

| Evidence | Value |
|---|---|
| Focused test command | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_areas_write_surface.py -k put_folder_link --no-cov -q` |
| Exact result | RED: `7 failed, 1 passed, 28 deselected in 11.47s`, exit 1. GREEN: `8 passed, 28 deselected in 72.34s`, exit 0. |
| Unit command / result | `uv run pytest tests/unit/test_verify_drive_link.py --no-cov -q` → `3 passed in 15.91s`, exit 0 |
| Runtime harness | Real Postgres via testcontainers (the endpoint is a two-transaction write path with RLS; a mock session would not exercise the `rowcount == 0` branch or the GUC). The `DRIVE_LINK_VALIDATION_ENFORCED=false` degradation named as cluster C's harness in tasks.md is exercised as a test, not as a manual run: `..._degrades_to_a_warning_when_validation_is_not_enforced`. |
| Mutation evidence | Calling `drive.resolve_link` **before** the `sensitivity` check → `7 failed, 1 passed`, exit 1, killing among others `test_put_folder_link_invalid_sensitivity_returns_422`, the ONE test with no RED phase. Reverted with `cp`; `md5sum -c` OK before and after. |
| Regression sweep | `test_areas_write_surface.py` + `test_openapi_contract.py` + `test_verify_drive_link.py` + `test_drive_port.py` + `test_drive_adapter.py` → `70 passed`, exit 0. Then `test_areas_router.py`, `test_require_dependency.py`, `test_destructive_route_authorization.py`, `test_rfc7807_handlers.py`, `test_areas_catalog.py`, `test_mvp1_access_model.py` → `86 passed`, exit 0. |
| Rollback boundary | `git revert c1942f3`. `verify_drive_link.py` and `get_drive_port` have no other caller; `areas.py` returns to the single-transaction handler and the PUT stops validating. |

### C2 — initial-sync enqueue (`035bb1e`, tasks 2.6 – 2.9)

| Evidence | Value |
|---|---|
| Focused test command | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_areas_write_surface.py --no-cov -q` |
| Exact result | `45 passed, 3 warnings in 61.40s`, exit 0, **0 skipped** |
| Runtime harness | `test_initial_sync_job_never_sees_the_folder_without_resolved_identity` IS the harness: its queue double opens its **own** Postgres connection at enqueue time and reads the row. If the enqueue ran inside the UPDATE's transaction the identity would not be visible yet and the test would fail — the ordering is observed, not assumed. `DRIVE_SYNC_ENABLED=false` (the default) is covered by every other test in the file: none of them enqueues. |
| Mutation evidence | Three mutants, all killed, all reverted with `cp` + `md5sum -c`: (a) removing the whole enqueue block → `3 failed, 6 passed`; (b) dropping the `target is not None` half of the gate → kills `..._degrades_to_a_warning_...`; (c) removing the `try/except` around the enqueue → kills `..._keeps_the_link_when_enqueueing_fails`. |
| Rollback boundary | Delete step 4 of `put_folder_link` (one `if` block) and the 7 tests of this unit. Verification and persistence survive; the folder stays `pendiente` and the cron backstop picks it up, which is the documented fallback and not a degraded state. |

## Static gates (batch 2 files)

| Gate | Result |
|---|---|
| `ruff check` | All checks passed (2 import-order errors auto-fixed before commit) |
| `ruff format --check` | Clean after `ruff format` on the touched files |
| `mypy` (strict) | `Success: no issues found in 4 source files` |
| `lint-imports` | `Contracts: 3 kept, 0 broken` — `pyproject.toml` untouched |
| `git diff --stat` proportionality | `test_areas_write_surface.py` is CRLF and was edited with `io.open(..., newline="")` throughout: 384 changed lines for a ~350-line change, then +402 pure insertions. No whole-file EOL rewrite. `openspec/specs/api-endpoints/spec.md` (also CRLF): 79+/22- for one requirement block. |
| `# type: ignore` displacement | No `type: ignore` added or moved in batch 2. |

## Findings (batch 2) — contradictions reported, never silently accommodated

### 9. `areas-folders-levels` contradicts D13 about folders with a link and no identity

The delta's scenario says *"ninguna tiene `drive_link` no nulo con `driveId` o `folderId` nulos"*,
over **cualquier área del sistema**. D13 (and task 1.11) decide the OPPOSITE on purpose: pre-existing
links are **not** backfilled — it would need network inside a migration — and
`drive_link IS NOT NULL AND drive_id IS NULL` is *defined* as the legal state "vinculado legacy, no
sincronizable". The two cannot both hold on a database that existed before this migration.

The same clash reappears from a second direction: `DRIVE_LINK_VALIDATION_ENFORCED=false` — a MUST of
the same spec — **produces** that state by design.

**What was implemented**: `test_no_folder_has_a_link_without_resolved_drive_identity` scopes to the
test's own organization under the normative default configuration, with the scope written into the
docstring. It fixes what is true and load-bearing (nothing linked *through this endpoint* lands
without identity) instead of asserting something the design deliberately allows.

### 10. `areas-folders-levels` norms an operation that does not exist anywhere

*"Desvincular una carpeta MUST limpiar link e identidad juntos"* + the scenario verified by
`test_unlinking_a_folder_keeps_the_already_ingested_content` (task 2.9). Grep **without `head`** over
`apps/backend/src`, `apps/backend/tests`, `apps/frontend/{components,app,lib}`: there is **no unlink
endpoint, no unlink UI control, and no task among the 82** that creates one. The only hits are the
word "unlinked" as a UI state label and as a test name about folders born unlinked.

**What was implemented**: the test performs the unlink at row level and asserts the half that is both
verifiable today and load-bearing — that **nothing cascades** from `collections` to ingested content.
Scope written into the docstring. Whoever adds the endpoint inherits an invariant already pinned.

### 11. Cluster C cannot run without settings that task 2.44 places in cluster F

Task 2.7 requires the enqueue to be gated by `DRIVE_SYNC_ENABLED`, and the spec requires the
degradation lever `DRIVE_LINK_VALIDATION_ENFORCED` — but **2.44, which creates both, is in cluster F**
and depends on 2.15 (cluster D). The dependency graph in tasks.md is inverted for these two settings.

**What was implemented**: batch 2 adds **only** the two settings cluster C cannot run without, plus
the four non-secret `drive_wif_*` fields needed to build the adapter in the composition root. It does
**not** add `DRIVE_SYNC_DATABASE_URL`, `DRIVE_SYNC_MAX_IN_FLIGHT`, `DRIVE_SYNC_MAX_ANCESTOR_HOPS` or
`DRIVE_SYNC_LOCK_RETRIES`. **Task 2.44 is NOT marked done** — cluster F must add the remaining four
and must not re-declare the two that already exist.

### 12. Task 2.4 as written would have produced a partial delta, which is worse than none

2.4 says to retire the scenario at `openspec/specs/api-endpoints/spec.md:1520-1526`. Retiring only
the scenario would have left the requirement's own prose, four lines above, still saying
**`MUST NOT validar que el link sea accesible en Drive`** — i.e. a merged spec that contradicts both
the code and itself, carrying the signature of having been fixed.

**What was implemented**: the whole `put-carpetas-vincula-o-cambia-el-link-de-drive` requirement in
the merge was replaced with the delta's MODIFIED body, plus a dated blockquote recording the retired
scenario and the inversion. This is in mild tension with §0.4 C3, which declares that touching a live
spec is outside the cycle's scope; 2.4 is an explicit instruction to do exactly that, and a partial
edit was the one outcome not worth choosing.

### 13. A MUST of `api-endpoints` had no named verifier in any of the 82 units

*"La verificación MUST poder degradarse a advertencia sin bloquear el guardado por configuración …
El default MUST ser bloquear."* No task names a test for it; 2.43 covers the OTHER lever
(`DRIVE_SYNC_ENABLED`).

**What was implemented**: `test_put_folder_link_degrades_to_a_warning_when_validation_is_not_enforced`
(integration) plus `test_verify_drive_link_degraded_returns_none_and_warns` (unit). A rollback lever
with no test is indistinguishable from a broken one on the day it is needed.

### 14. `api-endpoints` demands the 404 happen before any Drive call, and the old handler could not

*"Un `area_id` o una `sensitivity` fuera de `{P, R, C}` MUST responder 404/422, y esa validación MUST
ocurrir **antes** de cualquier llamada a Drive."* The `sensitivity` half is trivial, but the folder's
existence was resolved **inside** the write transaction. Honouring the MUST while keeping the network
outside the transaction (Diagrama 1) forces **two** transactions: a short read that resolves the 404,
then the Drive call with nothing open, then the write.

Neither design.md nor tasks.md mentions the second transaction; Diagrama 1 shows a single `BEGIN`.
The second one costs one extra round trip to Postgres and is the only shape that satisfies both MUSTs.
The write re-resolves nothing it cannot prove: it checks `rowcount == 0` and returns 404 if the folder
vanished during the Drive call.

### 15. `DriveCredentialError` and `DriveUnavailable` must NOT map to 422, and no artifact said so

The delta only says *"responder error en formato `application/problem+json`"*. Mapping every
`DriveError` to 422 would tell an Admin *"your link is invalid"* when the real cause is our credential
or a Drive 5xx — an assertion we do not have. The taxonomy that batch 1 added exists precisely to keep
that distinction, and collapsing it at the HTTP boundary would have thrown it away one layer later.

**What was implemented**: exact-type lookup, `422` for not-parseable/404/403, `503` for
credential/unavailable, and **503 as the fallback for an unknown type** — fail toward "we do not know"
rather than toward a diagnosis we cannot support.

### 16. `openspec/specs/api-endpoints/spec.md:1520-1526` (cited by task 2.4) is now stale coordinates

Self-inflicted and unavoidable: the edit that 2.4 asks for moves those very lines. Five citations to
`test_areas_write_surface.py:845` also went stale (design.md:418, proposal.md:75 and :133, the delta's
:89, tasks.md:269) — all of them historical records of the pre-change state, none pointing at live
code. The inverted test now lives at `test_areas_write_surface.py:1022` and, more durably, is cited
**by name** in the spec merge. Task 5.3 owns the sweep; the count is 5 and it is listed here so the
sweep starts from a number rather than a memory.

## Deviations from tasks.md (batch 2, all declared)

- **D-C1 — 2.9's two scenarios were narrowed, with the scope written into the docstrings.** See
  findings 9 and 10. Asserting them as literally written would have required either contradicting
  D13 or inventing an unlink endpoint nobody asked for.
- **D-C2 — 2.8's first scenario is covered by halves.** *"al ejecutarse no reingesta ninguna fuente
  ni soft-deletea ningún chunk"* is the **engine's** behaviour and the engine does not exist until
  cluster D (dedupe by hash is 2.24). The test covers what the PUT can break — re-enqueue on relink,
  and no destruction performed by the endpoint itself — and says so. Simulating the job run would have
  asserted behaviour nobody has written yet.
- **D-C3 — STRICT TDD BREACH on 2.7, declared, not hidden.** `put_folder_link` was rewritten in ONE
  pass that already contained step 4 (the enqueue), so 2.6's four tests were written **after** their
  implementation instead of before it. The failability evidence was recovered by **removing** the
  enqueue block and re-running: `3 failed, 6 passed`. That is a mutation, not a RED-first cycle, and
  it is reported as such. Units 2.1 – 2.5 and their tests followed RED → GREEN properly.
- **D-C4 — the settings of finding 11 were added early**, only the two that cluster C cannot run
  without plus the four `drive_wif_*` fields. Task 2.44 stays open.
- **D-C5 — a test not named by any task was added**: the degradation lever of finding 13.
- **D-C6 — the spec merge's requirement was replaced, not only its scenario** (finding 12).
- **D-C7 — `put_folder_link` now opens two transactions** instead of one (finding 14). Diagrama 1
  shows one `BEGIN`; the second is the price of the "404 before any Drive call" MUST.

## Risks carried into the next batches (updated by batch 2)

- **The arq task name `initial_sync` is produced here and consumed nowhere yet.** Cluster F (2.41)
  must register a worker function with **exactly** that name in `worker_settings.py`. arq does not
  warn about a job enqueued to a name no worker knows: it just never runs. The constant lives at
  `areas.py::_INITIAL_SYNC_TASK` so there is one place to grep.
- **`get_drive_port` is `lru_cache`d and reads Settings once.** Same trade-off as `get_storage_port`.
  A test that changes the WIF env vars after the first call gets the old adapter; every test in this
  batch overrides the dependency instead, which side-steps it.
- Findings 5 (chart wiring, now task 5.9) and 6 (resolved by §0.8) from batch 1 still stand as stated.
- `DRIVE_SYNC_MAX_IN_FLIGHT` remains unmeasured (4.6); nothing in batch 2 reads it.
---

# Batch 3 — cluster D (tasks 2.10 – 2.29): the sync engine

**Mode**: Strict TDD (active, not degraded — **zero breaches this batch**). **Delivery**: `single-pr`
with `size:exception`. **Branch**: `feat/drive-shared-drive-sync`. **Runner**: `uv run pytest` from
`apps/backend`. **Docker**: 28.1.1, verified with `docker version`. Every integration run used
`KB_REQUIRE_INTEGRATION=1` — **0 skipped in every run below**.

Batches 1–2 above are preserved verbatim. **43 / 82 units complete.** Nothing blocked.

## Status

| Cluster | Tasks | State |
|---|---|---|
| A — `DrivePort` + exceptions + WIF/httpx adapter + link parsing | 1.1 – 1.8 | **done** (batch 1) |
| B — migration + sync repository | 1.9 – 1.14 | **done** (batch 1) |
| C — `PUT .../link` validates, persists identity, enqueues the initial sync | 2.1 – 2.9 | **done** (batch 2) |
| **D — sync engine: drain/dispatch, `QueuePort.depth()`, in-flight ceiling, ancestors, initial sync BFS, hash dedupe, reingestion, duplicates** | **2.10 – 2.29** | **done** (batch 3) |
| E — state machine (404/403/indeterminate, suspension, lift) | 2.30 – 2.39 | not started |
| F — cron, worker, settings, D22 | 2.40 – 2.46 | not started |
| G — API surface and UI | 3.1 – 3.14 | not started |

## Commits (batch 3)

| SHA | Work unit | Rollback boundary |
|---|---|---|
| `7431fe4` | drain + dispatch + materialization (2.10, 2.11) | `application/use_cases/sync_drive_corpus.py` + `ports/drive_source_writer_port.py` + `infrastructure/persistence/postgres/drive_source_writer.py` — deleting the three leaves the system on manual ingestion |
| `731f43d` | `QueuePort.depth()` + arq implementation (2.12, 2.13) | the `depth` method on the port and the adapter, plus one `depth` stub in each of six test doubles |
| `92a19c5` | in-flight ceiling + D16 invariant + boto guard fix (2.14 – 2.16) | `_dispatch`'s budget line and the three ceilings in `api/settings.py` |
| `4e0dfb0` | ancestor walk + subtree invalidation (2.17, 2.18) | `_attribute`/`_folder_info` + `invalidate_folder_subtree` |
| `3586c3f` | initial sync: token before listing, BFS, lock retries (2.19 – 2.23) | `run_initial_sync` and its three helpers; removing them leaves the cron-only engine intact |
| `1494fa0` | hash dedupe + native export (2.24 – 2.26) | `_fetch_content`/`_fail_unsupported` + the two MIME maps |
| `638a3fc` | `file_id` correspondence, suffix without confirmation, manual untouched (2.27, 2.28) | `rename_drive_source` + `_free_name`; the `_NameLookup` Protocol in `source_naming.py` is reversible on its own |
| `1c0bd3c` | manual upload guard in a linked collection (2.29) | one test, no production code |

Nothing pushed, no PR (repo rule).

## TDD cycle evidence (exact commands, exact results)

| Unit(s) | RED | GREEN |
|---|---|---|
| 2.10 / 2.11 | `uv run pytest tests/unit/test_sync_drive_corpus.py --no-cov -q` → `ModuleNotFoundError: sync_drive_corpus`, **exit 2** (structural RED — declared as such) | same command → `4 passed in 12.33s`, exit 0 |
| 2.12 / 2.13 | `uv run pytest tests/unit/test_queue_port_depth.py --no-cov -q` → `3 failed`, exit 1 (`AttributeError: 'ArqQueueAdapter' object has no attribute 'depth'`) | same → `3 passed in 9.99s`, exit 0 |
| 2.14 / 2.15 | `uv run pytest tests/unit/test_sync_drive_corpus.py --no-cov -q` → `2 failed, 5 passed` (`assert 5 == 2`) | same → `7 passed in 10.79s` |
| 2.16 | `uv run pytest tests/unit/test_drive_sync_ceiling_invariant.py --no-cov -q` → `2 failed` (`'Settings' object has no attribute 'drive_sync_max_in_flight'`) | same → `2 passed in 11.39s` |
| 2.17 / 2.18 | `uv run pytest tests/unit/test_sync_drive_corpus.py --no-cov -q` → `4 failed, 8 passed` | same → `12 passed in 11.11s` |
| 2.19 – 2.23 | same command → `8 failed, 12 passed` | same → `20 passed in 11.58s` |
| 2.24 – 2.26 | same command → `5 failed, 20 passed` | same → `25 passed in 11.53s` |
| 2.27 / 2.28 | same command → `2 failed, 30 passed` | same → `32 passed in 12.60s` |
| 2.29 | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_upload_source_endpoint.py --no-cov -q` → `1 failed, 35 passed` (test-side defect: `_fetch_source_row` does not select `source_type`) | same → `36 passed in 61.15s`, 0 skipped |

### Tests that had NO red, listed honestly

Four tests pass by construction and never had a failing state. Each is a guard, not a driver:

1. `test_drive_sync_run_respects_the_configured_item_ceiling` — written with queue depth = 0, the one
   case where the per-run reading and the in-flight reading coincide (tasks §0.3). The test that
   separates them is `..._dispatch_budget_is_the_remaining_in_flight_capacity`, and that one WAS red.
2. `test_drive_sync_ancestor_walk_stops_at_the_configured_hop_ceiling` — the previous one-hop
   attribution already returned `None` for a deep chain.
3. `test_sync_never_overwrites_a_manual_source`, `test_manual_source_survives_a_full_drive_sync_run`,
   `test_drive_sync_reingestion_performs_no_physical_delete`,
   `test_sync_matches_by_file_id_and_skips_name_duplicate_detection` — absence guards over behaviour
   the port cannot express. Proven falsifiable only insofar as the port has no delete/overwrite
   method at all; a mutation would have to ADD one.
4. `test_manual_upload_still_works_in_a_drive_linked_collection` — the engine lives upstream of that
   endpoint. Declared in the test's own docstring.

### Mutation run (2.18's recursive CTE)

Backup re-taken immediately before, verified by hash both ways.

- `md5sum` before mutating: `38e8acf30c81f9486d10924e3c90ba59`.
- Mutation: `JOIN subtree s ON m.parent_folder_id = s.folder_id` → `... ON m.folder_id = s.folder_id`
  (semantically wrong, **syntactically valid** — a mutation that dies of syntax proves nothing).
- `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_repository.py -k invalidate --no-cov -q`
  → `1 failed`, killed by `assert ... "el descendiente tambien"` — an assertion, not a SQL error.
- Reverted with `cp` (never `git checkout --`); `md5sum -c` → OK.

### Final verification of the batch

- `uv run mypy src/` → `Success: no issues found in 191 source files`.
- `uv run lint-imports` → `Contracts: 3 kept, 0 broken`.
- `uv run ruff check src/ tests/` → `All checks passed!`; `ruff format --check src/ tests/` → `402 files already formatted`.
- `uv run pytest` over 10 targeted unit files → `124 passed`.
- `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/{test_drive_sync_repository,test_drive_sync_rls,test_areas_write_surface}.py --no-cov -q`
  → `66 passed in 116.87s`, **0 skipped**.
- Regression on everything that mocks a touched symbol: `test_api_endpoints.py`,
  `test_ingest_delete_race.py`, `test_upload_source_endpoint.py`, `test_areas_write_surface.py`,
  `test_upload_bounded_read.py`, `test_source_naming.py`, `test_s3_adapter.py`, `test_arq_adapter.py`
  — all green.

## New findings (17 – 28) — reported, never silently accommodated

17. **The design cannot serve BOTH "cache the ancestor map" and "store the full relative path" from
    the cache.** `drive_folder_map` has no name or path-prefix column, so the walk cannot stop at a
    cache hit: the stored path must start at the LINKED folder's own name. What the cache buys is
    the per-hop `collections` query, not the walk. Inside one run the names cost one `files.get` per
    distinct folder (run-scoped memo); across runs they are fetched again. **Structural, and only a
    migration would change it** — out of scope here.
18. **A guard that cluster A left RED, fixed here**: `wif_credentials.py` imports `boto3` and
    `test_boto_not_imported_outside_adapter` only allowed `storage`/`search`/`embedding`. The use is
    decided in D12 (the native AWS provider of `google-auth` reads static env vars or the EC2 IMDS,
    and an IRSA pod has neither), so `drive` joins the allow-list. **Without this the full-suite gate
    of 4.7 would have failed**, and the failure predates this batch.
19. **The first draft of the writer adapter COPIED `_TRIM_CHARS`, and the copy was corrupt before it
    ever ran.** The set is built from U+00A0, U+2028 and friends; written as literal characters it is
    a line of INVISIBLE code no reviewer can check. It is now imported from `source_repository`,
    which also removes a second definition of "these two names collide" (design I-DUP-5).
20. **The `_FakeSourceWriter` double was MORE PERMISSIVE than the database**, and that made
    `test_drive_sync_reingests_when_exported_content_hash_changes` pass by accident: `create_source`
    overwrote the row and left `len(rows) == 1`, while the same path in production would have
    violated the primary key. The double now raises on a duplicate id and the test became a real RED.
21. **`sources.name` and the storage filename were conflated, and the collision suffix was heading
    into the S3 key.** `" (2)"` is a space and two parentheses; `build_raw_storage_key` must receive
    the SANITIZED basename, and that contract is what keeps the DELETE purge and the ingest worker
    pointing at the same object. Split into `_display_name` (label, carries the suffix) and
    `_storage_filename` (sanitized, feeds the key and `config.filename`).
22. **The internal state set has no terminal state for "the engine cannot process this file".** A
    Google-native MIME with no export (a Form) is created as a `failed` source and its
    `drive_file_state` goes to `ingested`. That is not a lie: `ingested` already means "the engine
    handed this off", since the ordinary path writes it BEFORE the ingest job runs. Leaving it
    `pending` would burn one ceiling slot per run retrying an export that does not exist. The
    published value is `ingestion_error` either way, because the projection reads `sources.status`
    (§0.1). **The CHECK is closed and the migration is shipped**, so this is the honest fit.
23. **`suggest_available_name` was typed to `SourceRepositoryPort` and the engine cannot satisfy it**
    (that port requires an open connection; the engine has no request). Widened to a `Protocol` in
    `source_naming.py` rather than duplicating the loop — duplicating it would have been a second
    definition of "free name". A Protocol and not a shared base class, because the two ports really
    do differ in who owns the transaction.
24. **A rename in Drive must NOT reingest.** The spec demands the existing source's name be updated;
    doing that through `repoint` would change `storage_key` (the key embeds the filename), which
    forces re-uploading the object and re-queuing — re-embedding a whole document for a label change,
    the same waste D7 refuses for `modifiedTime`. Added `rename_drive_source`, which touches
    `sources.name` and nothing else. **Declared consequence**: the raw object and the chunk citations
    keep the name the bytes were ingested under.
25. **`get_parents` on `DrivePort` has NO production consumer.** The ancestor walk uses `get_file`,
    which carries the parents AND the name the relative path needs. Dead port surface; a later
    cluster should either use it or drop it.
26. **The corpus lock is VACUOUS when no cursor row exists yet.** `SELECT ... FOR UPDATE NOWAIT`
    matching zero rows succeeds, so two concurrent initial syncs of a brand-new corpus can both
    proceed. The outcome is still correct — `create_cursor_if_absent` is `ON CONFLICT DO NOTHING` and
    every state upsert is idempotent — but the mutual exclusion is not there on the very first run.
    **Flagged for 2.42** (cluster F), which owns the lock's final shape.
27. **The `lock_timeout` of D21 is NOT implemented; `FOR UPDATE NOWAIT` is.** NOWAIT is defensible
    (both callers are better off learning fast: the cron ticks again, the initial sync has its own
    backoff budget) but it is a divergence from the written design and 2.42 owns the decision.
28. **`_fetch_source_row` in `test_upload_source_endpoint.py` does not select `source_type`**, which
    is why 2.29's first run failed. Minor, fixed inside the new test by asserting on the queue
    payload instead.

## Declared deviations (batch 3)

- **D-D1 — the three engine ceilings were added to `api/settings.py` here**, not in 2.44:
  `drive_sync_max_in_flight`, `drive_sync_max_ancestor_hops`, `drive_sync_lock_retries`. The engine
  does not run without them. **2.44 must add only `DRIVE_SYNC_DATABASE_URL`** and must NOT re-declare
  these five (the two of batch 2 plus these three). Same shape as finding 11 from batch 2.
- **D-D2 — the corpus lock and its Postgres implementation landed here**, although 2.42 (cluster F)
  names it. The drain cannot be written without deciding whether it locks. **What 2.42 still owns**:
  the configurable `lock_timeout`, and the cron's skip-when-held behaviour.
- **D-D3 — three integration tests for the new SQL were written AFTER the statements**
  (`invalidate_folder_subtree`, `find_collection_for_linked_folder`, `acquire_corpus_lock`), plus two
  more in batch 3's second half (`get_linked_folder_of_collection`, `set_folder_sync_state`). They
  are regression coverage for infrastructure SQL, not RED→GREEN cycles. Falsifiability was PROVEN by
  mutation for the recursive CTE, the only one where a fake could not substitute.
- **D-D4 — two seams are deliberately inert**: `_on_removed_signal` (2.30 – 2.33) and
  `_on_attribution_change` (2.34 – 2.36). They log and write nothing. An inert seam leaves the
  document exactly where the pre-change system left it; guessing would either delete content over a
  permission change (R1) or reclassify automatically (M2, out of scope). **Cluster E fills them in
  without rewriting the drain.**
- **D-D5 — a task-2.25 test was added that no task names**
  (`test_drive_sync_materializes_to_the_canonical_storage_key_and_enqueues_ingest_source`). 2.25 is
  marked GREEN-only in `tasks.md`, so without it the D14 boundary — canonical key, ordinary
  `ingest_source` job — would have had no verifier at all.
- **D-D6 — the Q6 optimization is NOT built**, per the task: the comment marking where it would go
  sits inside `_list_folder_breadth_first`.

## Risks carried into the next batches (updated by batch 3)

- **`initial_sync` is STILL produced and consumed by nobody — and the engine now has the function it
  needs.** `SyncDriveCorpusUseCase.run_initial_sync(org_id, collection_id)` matches the payload
  `areas.py` enqueues (`org_id`, `project_ids`, `collection_id`). **Task 2.41 must register an arq
  function named exactly `initial_sync` that calls it, and MUST NOT write a second engine.** arq
  never warns about a job enqueued to an unknown name: it simply never runs, with every test green.
- **The whole engine has NO composition root yet.** `SyncDriveCorpusUseCase` and
  `PostgresDriveSourceWriter` have no production consumer — a dead-code alert that is expected and
  that 2.41 closes. `PostgresDriveSourceWriter` takes `org_id` in its constructor, so the cron builds
  one per tenant inside its loop (tasks §0.8: the application role, never `mobeats_drive_sync`).
- **`DRIVE_SYNC_MAX_IN_FLIGHT` is still unmeasured (4.6).** The invariant test uses an ASSUMED p95 of
  60 s taken from the design's own §R5 arithmetic; it is labelled as a supposition inside the test.
  When 4.6 measures the real p95, that constant is what gets replaced.
- **R3 stands**: `files.export` has never been exercised against the real API. 2.26 ships against a
  contract double, and 4.4 must keep the label.
- Batch-1 findings 5 (chart wiring → 5.9) and 6 (resolved by §0.8) still stand; batch-2 findings
  9 – 16 unchanged.
- `.claude/settings.local.json` and `openspec/metrics/sdd-cycle-times.jsonl` remain modified and OUT
  of scope for this agent — **commit or stash them BEFORE `review-start`**, or the tracked half of
  the target picks them up.

---

# Batch 4 — cluster E (tasks 2.30 – 2.39): the state machine

**Mode**: Strict TDD. **ZERO undeclared breaches**; the two tests that could not have a real RED are
listed below with the mutation that replaced it.
**Delivery**: `single-pr` with `size:exception`. **Branch**: `feat/drive-shared-drive-sync`. Nothing
pushed, no PR.
Runner: `uv run pytest` from `apps/backend`. Docker 28.1.1 (`docker version`).
Every integration run used `KB_REQUIRE_INTEGRATION=1` — **0 skipped**.

## Status — 54/82 units

- A (1.1 – 1.8), B (1.9 – 1.14), C (2.1 – 2.9), D (2.10 – 2.29) done in batches 1 – 3.
- **E (2.30 – 2.39, plus 2.32b) DONE — the state machine.** F (2.40 – 2.46) and G (3.x) not started.
- Nothing blocked.

## Commits (batch 4)

| Commit | Units | What |
|---|---|---|
| `66623c1` | 2.30, 2.31, 2.32, 2.32b | disambiguate the `removed` signal before touching content |
| `079bab3` | 2.34, 2.35, 2.36 | suspension by move, both directions, no reclassification |
| `ba9c4be` | 2.37, 2.38 | lift, re-resolving ancestors against the API |
| `c0c2880` | 2.39 | what a human deleted does not come back |
| `408ee92` | 2.33 | zero destructive deletes with every signal in one run |
| `e350d87` | extends 2.31 | the fourth branch of `removed` (HTTP 200: bin vs moved out) |

**Unit order was changed on purpose**: 2.33 ran LAST instead of third. Its requirement is "zero
invocations in ANY combination of signals", and the combination is only complete once suspension,
lift and tombstone exist. Run before them, the test would have asserted absence over three branches
instead of seven.

## Files

| File | Action | What |
|---|---|---|
| `application/services/drive_file_transitions.py` | **NEW** | the verdicts, pure: `classify_removed_signal`, `should_suspend`, `should_lift`, `hash_to_carry` |
| `application/use_cases/sync_drive_corpus.py` | MOD | `_on_removed_signal` / `_route_tracked_file` / `_suspend` / `_lift_suspension` / `_cut_chunks`; `search` port; cursor hold |
| `ports/drive_source_writer_port.py` | MOD | `+ soft_delete_source_chunks` |
| `infrastructure/persistence/postgres/drive_source_writer.py` | MOD | its implementation, delegating to `SQLAChunkRepository` |
| `tests/support/drive_sync_doubles.py` | **NEW** | the five doubles + `FakeSearch`, extracted from the cluster-D test file |
| `tests/unit/test_drive_file_state_machine.py` | **NEW** | 24 tests |
| `tests/unit/test_sync_drive_corpus.py` | MOD | imports the extracted doubles; 32 tests unchanged and green |
| `tests/integration/test_drive_sync_repository.py` | MOD | +2 tests for the real cut |

Diff of the batch: **+2295 / −469** over 9 files (`git diff --stat 3e09896..HEAD`).

## TDD cycle evidence (exact commands, exact results)

| Unit | Test file | RED observed | GREEN |
|---|---|---|---|
| 2.30/2.31 (verdict) | `test_drive_file_state_machine.py` | `ModuleNotFoundError: drive_file_transitions` (exit 2) | 5 passed |
| 2.32/2.32b | same | `5 failed, 5 passed` — `TypeError: ... unexpected keyword argument 'search'` | 10 passed |
| 2.34/2.35/2.36 | same | `4 failed, 11 passed` | 15 passed |
| 2.37/2.38 | same | `1 failed, 17 passed` | 18 passed |
| 2.39 | same | no RED by construction → mutation, below | 20 passed |
| 2.33 | same | no RED by construction → mutation, below | 22 passed |
| 200/bin branch | same | `assert 'ingested' == 'suspended'`, then `assert 'ingested' == 'removed'` | 24 passed |

Command used throughout: `uv run pytest tests/unit/test_drive_file_state_machine.py --no-cov -q`.

### Tests with no RED, listed honestly

Two units are GUARDS over an absence, so their test passes the moment it is written. Neither was
presented as a RED→GREEN cycle; each was proven falsifiable by mutation instead.

- **2.33** (`test_drive_sync_never_invokes_the_destructive_source_delete`) and its structural twin
  `test_the_sync_writer_port_cannot_express_a_destructive_delete`.
- **2.39** (`test_tombstoned_file_is_not_resurrected_by_the_feed`) — see finding 35: its naive
  version passed for a reason other than its name, and the mutation is what showed it.

Also without a real RED: `test_a_suspended_file_moved_to_a_third_folder_stays_suspended` and
`test_suspension_lift_re_resolves_ancestors_against_the_api_not_the_cache`, because while no lift
existed at all, "it stays suspended" was true for free. The second one is covered by mutation 1.

### Mutation runs (all reverted with `cp`, hash verified before and after)

| # | Mutation | Result |
|---|---|---|
| 1 | `_IS_LIVE_DRIVE_SOURCE` without `source_type = 'google_drive'` | dies: `assert 1 == 0` in the manual-source integration test |
| 2 | `use_cache=not is_suspended` → `use_cache=True` | dies: `assert 'ingested' == 'suspended'` |
| 3 | `hash_to_carry` always returning the hash | dies: the repoint of the lift never happens |
| 4 | both tombstone guards disabled | dies: `assert 'removed' == 'tombstoned'` |
| 5 | the tombstone guard of `_route_tracked_file` alone | dies: `repoint_attempts` — **only after** the assertion was strengthened; see finding 35 |
| 6 | `_cut_chunks` also calling `storage.delete_object` | dies: 3 tests, including 2.33's |

Every mutant died **by assertion, never by a collection or syntax error**. Backup re-taken
immediately before each round; `md5sum` compared before mutating and after reverting.

## Work Unit Evidence

### E1 — the `removed` verdict (`66623c1`, 2.30 – 2.32b)

- Focused: `uv run pytest tests/unit/test_drive_file_state_machine.py --no-cov -q` → **10 passed**.
- Runtime: `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_repository.py --no-cov -q`
  → **14 passed, 0 skipped** (12 pre-existing + the 2 new ones for the real cut, against a Postgres
  container with the real migration and RLS).
- Rollback: `drive_file_transitions.py` plus the `_on_removed_signal` / `_cut_chunks` block. Reverting
  leaves the engine exactly where cluster D left it — an inert seam.

### E2 — suspension (`079bab3`, 2.34 – 2.36)

- Focused: same file → **15 passed**.
- Runtime: `N/A` at this layer — the suspension writes no SQL of its own; its two writes are
  `soft_delete_source_chunks` (covered by the integration test of E1) and a `drive_file_state`
  upsert (covered by cluster D's integration tests). The semantic query before/after the move that
  `tasks.md` names as the harness needs a dev environment with OpenSearch and a real shared drive,
  which this agent does not have; it stays for the gates phase.
- Rollback: `_suspend` + `should_suspend` + `hash_to_carry`. Without them the engine stops
  suspending; it does not break.

### E3 — lift (`ba9c4be`, 2.37 – 2.38)

- Focused: same file → **18 passed**.
- Runtime: `N/A`, same reason as E2, and with the same debt: the two-direction integration test
  (`P→C→P` and `C→P→C`) that `design.md` asks for is NOT written — see the risks.
- Rollback: `_lift_suspension` + `should_lift` + the `use_cache` parameter.

### E4 — tombstone (`c0c2880`, 2.39) and E5 — destructive delete (`408ee92`, 2.33)

- Focused: same file → **20** and **22 passed**.
- Runtime: `N/A` — both are absences. The one real SQL guard behind them
  (`repoint_drive_source` with `deleted_at IS NULL AND source_type = 'google_drive'`) shipped and was
  exercised in cluster D.
- Rollback: test-only for E5; for E4 the two state guards.

### Batch verification

```
uv run ruff check src/ tests/            → All checks passed!
uv run ruff format --check src/ tests/   → 405 files already formatted
uv run mypy src/                         → Success: no issues found in 192 source files
uv run lint-imports                      → Contracts: 3 kept, 0 broken
uv run pytest tests/unit --no-cov -q -p no:randomly \
  --ignore=tests/unit/test_xlsx_memory_ceiling.py \
  --ignore=tests/unit/test_json_memory_ceiling.py   → 1813 passed in 177.62s
KB_REQUIRE_INTEGRATION=1 uv run pytest \
  tests/integration/test_drive_sync_repository.py \
  tests/integration/test_drive_sync_rls.py --no-cov -q → 23 passed, 0 skipped
```

The two memory-ceiling files are excluded per the repo's own rule (they are ~91% of unit wall clock
and touch nothing in this batch); the full suite belongs to the gates phase.

## New findings (29 – 38) — reported, never silently accommodated

### 29. Task 2.32 and the spec disagree about whether the 403 writes a state

`tasks.md` 2.32 says the 403 **"no escribe nada"**. `drive-sync` §retencion-r2 says the engine
**MUST** register the file's state as "acceso perdido", `design.md`'s diagram 3 writes
`state='access_lost'`, and §0.1 publishes `access_lost` as one of the seven `SyncStatus` values.

**Resolved in favour of the spec, because the two statements are about different things.** The
load-bearing half of 2.32 is its second clause — *assert the ABSENCE of writes, not a status* — and
that is what the test does: no chunk cut, no `delete_by_term`, no S3 delete, no enqueue, no change to
`sources`. The diagnostic row is written because without it `access_lost` could never be published
and the closed set of §0.1 would have a member nothing can produce.

### 30. The spec asks for an "indeterminado" state that **cannot be written**

Same requirement: *"MUST registrar el estado del archivo como «acceso perdido» / «indeterminado»"*.
There is no `undetermined` in `FILE_STATES` nor in the `CHECK` of `drive_file_state` — the migration
of cluster B is already committed, so writing it would need a second migration, which C2 explicitly
avoided.

**Resolved**: the indeterminate verdict writes **no state at all**, which is also what task 2.31
demands ("no habilita ninguna acción"). The fact is not lost: it is in the log and, above all, in the
cursor that does not advance.

### 31. "The decision is postponed to the next run" was FALSE as written

The drain advances the cursor at the end of the page loop, unconditionally. An indeterminate verdict
that only logged would have had its `removed` signal **discarded forever**: the next run reads from a
cursor that already passed it. Nothing in `design.md` or `tasks.md` notices this.

**Resolved**: an indeterminate verdict sets `_cursor_deferred` and the drain skips
`advance_cursor`. The overlap that the next run pays for is absorbed by the idempotent upserts and
the hash dedupe — which is D23's own argument, applied in the other direction.

### 32. The hash dedupe (D7) breaks any transition that cuts chunks

`content_hash` unchanged is used to conclude "the chunks already reflect these bytes, do not
re-ingest". After a suspension or a 404, the premise is false: the bytes are identical AND there are
no chunks. A row that went back to `pending` carrying its hash would take the no-op branch of the
dispatcher, be marked `ingested`, and **stay out of retrieval permanently with every state claiming
it is fine**. Not named in any artifact.

**Resolved** with `hash_to_carry`: leaving a `CUT_STATES` state drops the hash. It costs one
re-export of a document a human explicitly brought back.

> **CORREGIDO por el review 4R (C-7), 2026-09-17.** Ese `CUT_STATES` era una lista NEGRA y le
> faltaba un estado: `access_lost` es alcanzable DESDE un estado cortado, conserva su
> `content_hash`, y no hace falta que el archivo se edite — cualquier evento con los mismos bytes
> exportados (un rename, un re-guardado) bastaba para dejar el documento fuera del retrieval
> **para siempre** publicando `synced`, que es justo el defecto que este hallazgo decia haber
> cerrado. `hash_to_carry` es ahora una lista BLANCA de un solo estado: el hash viaja solo desde
> `ingested`. La leccion reutilizable es la FORMA, no el estado que faltaba — una lista negra de
> "estados seguros de omitir" falla en la direccion cara.

### 33. The engine had no way to cut chunks — the "zero new surface" of 2.35 was not achievable

2.35 says the cut goes through `soft_delete_active_chunks` + `delete_by_term`, "mecanismo existente,
cero superficie nueva". But `DriveSourceWriterPort` documented that it exposes **no delete of any
kind**, and `SyncDriveCorpusUseCase` had no `SearchPort`.

**Declared deviation**: `soft_delete_source_chunks` was added to the port and `search: SearchPort` to
the use case's constructor. The MECHANISM is reused verbatim — the adapter calls
`SQLAChunkRepository.soft_delete_active_chunks` instead of re-typing its UPDATE (finding 19's lesson)
— but the SURFACE is new, and saying otherwise would be false. `search` is required, not optional
like the ingest pipeline's: there a failed index write degrades retrieval, here a missing purge
leaves content answering BM25 after the document was supposed to leave the corpus.

### 34. A double MORE PERMISSIVE than the base, again — and it was hiding an impossible fixture

`FakeSourceWriter.repoint_drive_source` ignored `collection_id`, which **is** part of the real SQL
guard (`AND collection_id = :collection_id`). With the loose double, the lift test passed while
describing a state production cannot produce: the source seeded in the DESTINATION collection. In
production that repoint matches zero rows and the caller **tombstones the source** — the lift would
have destroyed the very thing it was restoring.

Same family as finding 20 of batch 3. The double now guards by `collection_id` (and so does
`rename_drive_source`), and the fixture seeds the source in `suspended_from`, because a suspension
never moves `sources.collection_id`.

### 35. 2.39's obvious test passes for a reason other than its name

`test_tombstoned_file_is_not_resurrected_by_the_feed`, written as "the state is still `tombstoned`
at the end", **survives deleting the guard entirely**: the row goes to `pending`, the dispatcher
tries to repoint, the repoint misses because the source is gone, and the engine writes `tombstoned`
again. Two independent defenses reach the same final state, so the assertion could not tell them
apart.

Fixed by asserting `repoint_attempts` and `download_calls` — the only observable difference — and by
covering the FULL journey: a first run that discovers the deletion and tombstones, and a second one
that does not even try. **Related gap closed**: cluster D had no test at all for the repoint-miss →
`tombstoned` path, the only writer of that state.

### 36. The `else 200` branch of diagram 3 was not covered by any task

The three units of the removed signal (2.30 – 2.32) norm 404, 403 and indeterminate. `files.get`
answering **200** is in the design's diagram and in no task. Two sub-cases, and they need opposite
treatment:

- **file in the bin** (`trashed=True`): re-attribution would resolve it to the SAME folder and
  re-ingest it — sending a file to the bin would keep it in the corpus. Treated as the 404 is.
- **moved out of the unit**: re-attribution decides, which suspends it.

`DriveFile.trashed` shipped in cluster A with a comment saying it matters and **no consumer**; it has
one now. Declared as a decision taken here, not as something already normed.

### 37. `DrivePort.get_parents` is still dead surface (finding 25 stands)

The no-cache walk the lift needs uses `get_file` too, because it needs the folder NAME as well as its
parent. Nothing in the engine calls `get_parents`.

### 38. A suspension has nowhere to record the ORIGIN path

`suspended_from_collection_id` records where the chunks belong, and that is enough for the lift. But
`relative_path` is a single column: while suspended, the row keeps the path it was INGESTED under
(deliberate — it is what lets a human recognise the source), so the UI cannot show where the file is
NOW. The spec asks the state to "registrar la sensibilidad de origen y la de destino"; only the
origin is recoverable, the destination lives in `collection_id`. No schema change was made — flagged
for cluster G, which is what renders it.

## Declared deviations (batch 4)

- **D-E1**: unit order changed — 2.33 ran last. Reason above.
- **D-E2**: new port surface (`soft_delete_source_chunks`) and a new required constructor argument
  (`search`), against 2.35's "cero superficie nueva". See finding 33.
- **D-E3**: the doubles of the engine were EXTRACTED to `tests/support/drive_sync_doubles.py`, which
  no task asks for. Copying them into the new file would have repeated finding 20 in the same cycle.
  `test_sync_drive_corpus.py` imports them under their old private names so that ~100 call sites did
  not change and the diff stays reviewable.
- **D-E4**: the two integration tests for the cut were written AFTER the adapter method (regression,
  not RED→GREEN). Falsifiability proven by mutation 1. Same shape as D-D3 of batch 3.
- **D-E5**: `trashed` handling and the 200 branch are implemented without a task naming them.
  See finding 36.
- **D-E6**: the `else 200` branch delegates to `_record_intention`, which means a `removed` signal
  over a file that is still in its own folder and not trashed RE-WRITES the intention (`pending`) and
  re-ingests it. That is the conservative direction — Drive reported something changed — but it is a
  decision, not a requirement.
- **D-E7**: `relative_path` is NOT updated on a suspension. See finding 38.

## Risks carried into F and G

- **The two-direction integration test of the lift (`P→C→P`, `C→P→C`) is NOT written.** `design.md`
  asks for it with a semantic query at the three moments. It needs OpenSearch plus a real shared
  drive, so it belongs to the gates phase, and until it runs the lift is verified only against
  doubles. It is the single biggest piece of missing evidence in this batch.
- **The engine still has no composition root** (unchanged): `SyncDriveCorpusUseCase` now also needs a
  `SearchPort`, so **2.41 must wire FOUR adapters plus the search one**, and the search adapter it
  passes must point at the same `DEFAULT_INDEX` the ingest pipeline uses (it is the shared constant
  in `ports/search_port.py`, so this holds by construction unless somebody passes a different index).
- **`initial_sync` is still enqueued and consumed by nobody** — batch 3's risk, unchanged and still
  the highest-value thing 2.41 closes.
- **A suspension is a permanent state with no exit other than moving the file back.** Q1 in the
  design says the human path is out of scope for this cycle; with cluster G showing
  `suspended_by_move`, the Admin will see a state whose only documented remedy lives in Drive.
- **`sources.status` never changes on a suspension (C2)**, so a suspended document keeps showing
  `completed` in the ingestion column. That is correct and intentional, and it WILL look wrong to
  anybody reading only that column — which is exactly what G's `Sincronización` column is for.
- R3 stands: `files.export` has never been exercised against the real API.
- `.claude/settings.local.json` and `openspec/metrics/sdd-cycle-times.jsonl` remain modified and OUT
  of scope for this agent — commit or stash them BEFORE `review-start`.
---

# Batch 5 — cluster F (tasks 2.40 – 2.46): the cron, the composition root and the lock

**Mode**: Strict TDD. **ZERO undeclared breaches.** Two units could not have a real RED (both are
guards over an absence); each is listed below with the mutation that replaced it.
**Delivery**: `single-pr` with `size:exception`. **Branch**: `feat/drive-shared-drive-sync`. Nothing
pushed, no PR.
Runner: `uv run pytest` from `apps/backend`. Docker 28.1.1 (`docker version`).
Every integration run used `KB_REQUIRE_INTEGRATION=1` — **0 skipped**.

## Status — 61/82 units

- A (1.1 – 1.8), B (1.9 – 1.14), C (2.1 – 2.9), D (2.10 – 2.29), E (2.30 – 2.39 + 2.32b) done in
  batches 1 – 4.
- **F (2.40 – 2.46) DONE.** G (3.x) and phases 4/5 not started.
- Nothing blocked.

## The three risks this cluster had to close — all three closed

1. **`initial_sync` was enqueued and consumed by nobody.** `worker_settings.py` now registers an arq
   function named exactly `initial_sync` that delegates to
   `SyncDriveCorpusUseCase.run_initial_sync`. No second engine was written. The coupling is asserted
   against `areas._INITIAL_SYNC_TASK` itself, not against a literal, so a rename on either side
   fails the test instead of silently unplugging the feature.
2. **The engine had no composition root.** `infrastructure/workers/sync_drive.py` builds the FIVE
   adapters (drive, repository, source writer, queue, **search**) plus storage, one engine per corpus
   and one per role. `grep` confirms `SyncDriveCorpusUseCase` and `PostgresDriveSourceWriter` now
   have production consumers; `commit-guard`'s dead-code check no longer flags them.
3. **The corpus lock was vacuous before the cursor row existed.** Closed, and the divergence cluster D
   declared (NOWAIT vs `lock_timeout`) is resolved explicitly — see finding 41.

## Commits (batch 5)

| Commit | Units | What |
|---|---|---|
| `92dc77d` | 2.40, 2.41, 2.44 | the sync engine finally has something that runs it |
| `03eccf6` | 2.42 | the corpus lock was letting both first runs through |
| `49d6b5a` | 2.43 | with the sync off the link is saved and nothing is enqueued |
| `5bb92f6` | 2.45, 2.46 | the previous run's error does not stick to a healthy source |
| `28d5c31` | — | the two docstrings the cron left stale |

## Files

| File | Action | What |
|---|---|---|
| `infrastructure/workers/sync_drive.py` | **NEW** | `run_drive_sync` (cron) + `initial_sync` (job) + `_ProductionRuntime`, the five-adapter composition root and the two-role dance |
| `infrastructure/adapters/queue/worker_settings.py` | MOD | registers `initial_sync` in `functions` and the second `cron(..., unique=True)` |
| `api/settings.py` | MOD | `drive_sync_database_url` (2.44 — the ONLY one it adds; D-D1 stands) |
| `.../postgres/drive_sync_repository.py` | MOD | the advisory stand-in for the empty-row window + `_LOCK_HOLD_TIMEOUT_MS` |
| `.../postgres/chunk_repository.py` | MOD | D22 on BOTH routes |
| `tests/unit/test_drive_sync_worker.py` | **NEW** | 10 tests: registration, the flag, the DSN, the held lock, the exception, the job |
| `tests/integration/test_drive_sync_repository.py` | MOD | +3 tests for the lock |
| `tests/integration/test_areas_write_surface.py` | MOD | +1 test (2.43) |
| `tests/integration/test_reingestion.py` | MOD | +4 tests (2.45 + the `failed` guard) |

## TDD cycle evidence (exact commands, exact results)

| Unit | Test file | RED observed | GREEN |
|---|---|---|---|
| 2.40 / 2.41 / 2.44 | `tests/unit/test_drive_sync_worker.py` | `9 failed` — `ModuleNotFoundError: ...sync_drive` (exit 1) | `9 passed` |
| 2.42 (ceiling invariant) | same | `1 failed` — `ImportError: cannot import name '_LOCK_HOLD_TIMEOUT_MS'` | `10 passed` |
| 2.42 (vacuous lock) | `tests/integration/test_drive_sync_repository.py` | `2 failed` — `Failed: DID NOT RAISE CorpusLockUnavailable` and `AttributeError: _LOCK_HOLD_TIMEOUT_MS` | `17 passed, 0 skipped` |
| 2.43 | `tests/integration/test_areas_write_surface.py` | no RED by construction → mutation, below | `5 passed` (`-k "disabled_sync_flag or enqueue"`) |
| 2.45 / 2.46 | `tests/integration/test_reingestion.py` | `3 failed` — `assert 'error' not in {'error': 'boom', 'filename': 'informe.docx'}` | `13 passed` |

Commands used:

```
uv run pytest tests/unit/test_drive_sync_worker.py --no-cov -q
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_repository.py --no-cov -q
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_reingestion.py --no-cov -q
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_areas_write_surface.py --no-cov -q
```

### Tests with no RED, listed honestly

- **2.43** (`test_disabled_sync_flag_also_disables_the_enqueue_on_link`): the gate shipped with
  cluster C, so the test passed the moment it was written. Falsifiability proven by mutation 2.
- **`test_two_corpora_without_a_cursor_row_do_not_block_each_other`**: written together with 2.42 to
  stop the fix from becoming a GLOBAL lock that would serialise every tenant's initial sync. Nothing
  blocked before the fix either, so it could not be RED. Falsifiability proven by mutation 1.
- **`test_a_failed_transition_keeps_the_error_it_already_has`**: documents behaviour that must
  SURVIVE 2.46. It passed before and after on purpose; without it, "clear the error" simplifies to
  "clear it always" and a `failed` with no new diagnostic would erase the only one the source had.

### Mutation runs (reverted with `cp`, hash verified before and after)

| # | Mutation | Result |
|---|---|---|
| 1 | advisory key `hashtext(:key)` → constant `0` (one global lock) | dies: `test_two_corpora_without_a_cursor_row_do_not_block_each_other` raises `CorpusLockUnavailable` |
| 2 | `areas.py`: `if target is not None and settings.drive_sync_enabled:` → `if target is not None:` | dies: `assert [('initial_sy...')] == []` |

Both mutants died **by assertion**, never by a collection or syntax error. `md5sum` compared before
mutating and after reverting: `drive_sync_repository.py` `c7a1ed35…` and `areas.py` `d484a049…`,
identical both times.

## Work Unit Evidence

### F1 — cron + composition root (`92dc77d`, 2.40 / 2.41 / 2.44)

- Focused: `uv run pytest tests/unit/test_drive_sync_worker.py --no-cov -q` → **9 passed**.
- Runtime: `worker_settings.py` is transversal, so the sweep ran everything that imports it —
  `tests/unit/observability`, `test_arq_adapter.py`, `test_worker_memory_probe.py`,
  `tests/test_imports.py` → **108 passed**, plus
  `KB_REQUIRE_INTEGRATION=1 ... tests/integration/test_queue_arq.py` inside the final batch run.
  **That sweep is what caught finding 39.**
- Rollback: delete `sync_drive.py`, the three lines of `functions`/`cron_jobs`, and the setting.
  Reverting leaves the engine exactly where cluster E left it — built and unreachable.

### F2 — the corpus lock (`03eccf6`, 2.42)

- Focused: `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_repository.py
  --no-cov -q` → **17 passed, 0 skipped**, against a real Postgres container with the migration and
  RLS applied.
- Runtime: the zombie-holder test IS the runtime harness — it takes the lock, leaves the connection
  idle, and proves another run recovers it. `tests/integration/test_drive_sync_rls.py` → **9 passed**.
- Rollback: the two SQL constants plus the branch inside `acquire_corpus_lock`. Reverting restores
  the vacuous lock, nothing else.

### F3 — the rollback lever (`49d6b5a`, 2.43)

- Focused: `KB_REQUIRE_INTEGRATION=1 ... test_areas_write_surface.py -k "disabled_sync_flag or
  enqueue"` → **5 passed**; whole file → **46 passed**.
- Runtime: the test drives the real `PUT` through `TestClient` against a real Postgres, with a
  recording queue. That IS the runtime boundary.
- Rollback: test-only.

### F4 — the stale error (`5bb92f6`, 2.45 / 2.46)

- Focused: `KB_REQUIRE_INTEGRATION=1 ... test_reingestion.py --no-cov -q` → **13 passed**.
- Runtime: `chunk_repository` is transversal, so every file that calls either method was run:
  `test_ingest_delete_race.py`, `test_reconciler_role_policy.py`, `test_delete_source_endpoint.py`
  → **28 passed**; `test_ingestion_pipeline.py`, `test_embedding_pipeline.py` → **33 passed**;
  the three unit files → **13 passed**.
- Rollback: the two SQL statements. Reverting restores the stale badge and nothing else.

### Batch verification

```
uv run ruff check src/ tests/            → All checks passed!
uv run ruff format --check src/ tests/   → 407 files already formatted
uv run mypy src/                         → Success: no issues found in 193 source files
uv run lint-imports                      → Contracts: 3 kept, 0 broken
uv run pytest tests/unit --no-cov -q -p no:randomly \
  --ignore=tests/unit/test_xlsx_memory_ceiling.py \
  --ignore=tests/unit/test_json_memory_ceiling.py   → 1823 passed in 141.97s
KB_REQUIRE_INTEGRATION=1 uv run pytest \
  tests/integration/test_drive_sync_repository.py tests/integration/test_drive_sync_rls.py \
  tests/integration/test_reingestion.py tests/integration/test_queue_arq.py --no-cov -q
                                         → 45 passed, 0 skipped
KB_REQUIRE_INTEGRATION=1 uv run pytest \
  tests/integration/test_areas_write_surface.py --no-cov -q → 46 passed, 0 skipped
commit-guard --change drive-shared-drive-sync --range eafaeb2..HEAD
                                         → only the known out-of-scope pair (settings.local.json,
                                           sdd-cycle-times.jsonl); dead-code check now clean
```

The two memory-ceiling files stay excluded per the repo's own rule; the full suite belongs to the
gates phase.

## New findings (39 – 48) — reported, never silently accommodated

### 39. The arq boundary guard refused the composition root's first draft

`sync_drive.py` annotated the pool it takes from `ctx` as `ArqRedis`, and
`test_arq_not_imported_outside_adapter` failed: arq may only be imported under
`infrastructure/adapters/queue/`, and `infrastructure/workers/` is NOT under it. The annotation was
dropped — the adapter is the only thing in the process allowed to know what an arq pool is. **The
guard was found by the transversal sweep, not by the focused set**, which is the third time in this
cycle that the sweep is what caught the real failure.

### 40. `tasks.md` says 5.9 belongs to THIS cluster; the brief says it does not

Task 5.9 ends with *"Va en el clúster F, junto con 2.44"*. The launch brief says explicitly **"No la
hagas acá"**. I followed the brief and did NOT touch the chart. Reporting it so the contradiction is
resolved by a human and not by whoever reads `tasks.md` next.

**And the gap got WIDER with 2.44.** `grep -rni drive charts/` returns two unrelated lines (a hosts
file and a MinIO comment): nothing configures the sync. With `DRIVE_SYNC_DATABASE_URL` now gating the
cron's capacity, a deploy of this chart produces a worker whose Drive cron self-disables at every
tick, with every test green.

### 41. D24's `lock_timeout` sentence is a category error, and 2.42 had to decide what it meant

D24 says *"el `lock_timeout` de la transacción de drenado impide que alguien lo retenga sin techo"*.
`lock_timeout` bounds how long a statement **waits for** a lock; it says nothing about how long a
transaction **holds** one. The two halves were resolved separately:

- **Waiting**: NOWAIT stays, and D21's `lock_timeout` is NOT implemented. Both callers are better off
  learning immediately — the cron ticks again and the initial sync already owns a bounded retry
  budget with backoff (D24), which IS the wait, expressed where it can be tuned and observed. A
  `lock_timeout` would sit *underneath* those retries and turn a fast "busy" into a slow one while
  pinning a connection. This closes cluster D's declared divergence (finding 27).
- **Holding**: implemented, but it cannot be a `lock_timeout`. The lock transaction is IDLE for the
  whole drain (the feed and the downloads travel on other connections), so the GUC that describes the
  risk is `idle_in_transaction_session_timeout`, set LOCAL at 15 min. The case it covers is not the
  one arq already covers: a SIGKILLed worker drops its TCP connection and Postgres rolls back by
  itself, but a worker that loses the **network** leaves the backend `idle in transaction` holding
  the cursor row until a keepalive reaps it. The value must stay ABOVE the cron's own timeout or it
  would reap healthy runs mid-drain, and that relationship is pinned by
  `test_the_corpus_lock_cannot_outlive_the_cron_that_holds_it`.

### 42. The fix for the vacuous lock leaves ONE window open, and it is stated rather than implied

The advisory stand-in only fires when the cursor row is missing. So a run that took it pre-row and a
run that took the row lock after that same row appeared CAN overlap. It is reachable only through the
initial sync, whose single write under the lock is an `ON CONFLICT DO NOTHING` insert, and a drain
cannot even start without a cursor — so the cost is one wasted `getStartPageToken`. Closing it would
mean making the advisory lock the primary mutex, which is the alternative D21 rejected.

### 43. `consecutive_failures` and `last_dispatched_at` are columns nothing ever writes

`drive_sync_cursor.consecutive_failures` is RESET to 0 by `advance_cursor` and read into the DTO, and
**nothing increments it** — so it is permanently 0 and the "how many times in a row has this corpus
failed?" signal does not exist. `last_dispatched_at` is never written at all. The spec's *"la corrida
MUST terminar marcada como fallida"* is satisfied here by the run summary (`status: "failed"`, a
`failed` counter) plus an ERROR log; the failure is NOT persisted on the cursor row. Declared, and
flagged as the natural home for whoever wants the signal.

### 44. Nothing said whether a queued `initial_sync` may run after the flag is pulled

No task and no spec scenario covers it: the flag's scenarios are about the cron and about the `PUT`.
I gated the job too, with a test. A lever that only stops NEW work leaves the backlog running against
the engine it just turned off, which would make the rollback plan partly false the one time it is
used. **Decision taken here, not something already normed.**

### 45. The cron's schedule is not normed anywhere either

The spec requires the cron to exist and not overlap; the design discusses "the 15 minutes between
ticks" only inside R5's arithmetic. `minute={5,20,35,50}` was chosen here, deliberately offset from
the janitor's `{0,15,30,45}`: with `max_jobs = 1` two crons on the same minute make one wait for the
other, and it would always be the same one. Declared as a decision.

### 46. `RECONCILER_DATABASE_URL` is not in the Helm chart EITHER

While confirming finding 40 I grepped the chart for the precedent 2.44 cites. It is not there:
neither `configmaps.yaml` nor `secrets.yaml` nor the worker deployment mentions it, so the orphan
janitor is inert in any deployment of this chart too. **Out of this cycle's scope**, but it changes
what 5.9 is: it has to ADD the pattern for cron DSNs, not copy an existing one.

### 47. `test_reingestion.py`'s own helpers do not select `config`

`_get_source_status` and `_get_source_version` exist; nothing read `config`, which is why the stale
error had lived there undetected through a file explicitly about the re-ingestion path. Added
`_get_source_config`, which returns the WHOLE jsonb so the tests can also assert what SURVIVED —
`config - 'error'` must not become "wipe the config".

### 48. The CRLF gotcha fired twice, and `git diff --stat` is what caught it

`test_areas_write_surface.py` and `test_reingestion.py` are CRLF files; appending LF blocks left them
mixed and `ruff format --check` wanted to rewrite the inserted region. Both were normalised in binary
mode and re-verified with `git diff --stat` (49→51 and 158→160 insertions, 0 deletions — proportional
to the change, not to the file).

## Declared deviations (batch 5)

- **D-F1 — 2.44 landed inside F1's commit**, not as its own unit. The cron does not exist without
  `DRIVE_SYNC_DATABASE_URL`, and the test that drove the setting into existence
  (`test_drive_sync_cron_is_a_noop_without_the_sweep_dsn`) is a 2.40 test. 2.44 adds **only** the
  DSN: the other five settings shipped in clusters C and D (D-D1), and its own comment block in
  `settings.py` now says so.
- **D-F2 — the arq job `initial_sync` is gated by the policy flag.** See finding 44.
- **D-F3 — the Drive adapter is built per RUN, not once per worker.** It owns an `httpx.AsyncClient`
  and a cached token, and the cron ticks every 15 minutes: a client kept alive across that gap buys
  one saved token mint and pays with idle sockets the other end may have closed. Cost: one extra
  token mint per tick.
- **D-F4 — the exception scenario's "el cursor no avanzó" clause is verified at the ENGINE level**
  (`test_drive_sync_failed_run_does_not_advance_the_cursor`, cluster D), not in the cron test. At the
  cron layer the engine is a double, so asserting it there would assert the double.
- **D-F5 — three tests were written beyond the four 2.40 names**: the `initial_sync` registration
  test (the whole point of risk 1), the DSN test (D25's capacity/policy split had no verifier), and
  the three `initial_sync` job tests. Without the first one, the producer/consumer coupling that this
  cluster exists to close would have had no verifier at all.
- **D-F6 — 2.45 grew a fourth test** (`test_a_failed_transition_keeps_the_error_it_already_has`) that
  no task names. See "Tests with no RED".

## Risks carried into G and the remaining phases

- **5.9 is now load-bearing, not housekeeping.** Three settings the sync cannot run without
  (`DRIVE_SYNC_ENABLED`, `DRIVE_SYNC_DATABASE_URL`, the four `wif_*`) have no path into a deployed
  pod. Today the chart is covered only NEGATIVELY (a test fails if Drive key material appears), so
  the sync ships inconfigurable with the suite green — and finding 46 says there is no existing cron
  DSN pattern to copy.
- **The `mobeats_drive_sync` role ships NOLOGIN** (migration `a0b1c2d3e4f5`). Somebody has to
  `ALTER ROLE ... LOGIN PASSWORD` from the secrets manager before the DSN means anything. That is
  stated in the migration and in no runbook.
- **The two-direction integration test of the lift (`P→C→P`, `C→P→C`) is still NOT written**
  (batch 4's biggest gap, unchanged).
- **R3 stands**: `files.export` has never been exercised against the real API.
- **`DRIVE_SYNC_MAX_IN_FLIGHT` is still unmeasured** (task 4.6).
- **No end-to-end test exercises `run_drive_sync` against a real Postgres + Valkey.** The cron's
  policy is unit-tested against a fake runtime and every piece below it is covered, but the wiring
  itself — does `_ProductionRuntime` actually build? — is only exercised by importing it. A smoke
  test that builds the runtime with an unwired Drive credential and expects `DriveCredentialError`
  would close it cheaply; no task names one.
- `.claude/settings.local.json` and `openspec/metrics/sdd-cycle-times.jsonl` remain modified and OUT
  of scope for this agent — **commit or stash them BEFORE `review-start`**.


---

# Batch 6 — cluster G (3.1 – 3.14): the surface the Admin actually sees

Everything clusters A–F built was invisible until this batch: there was no place in the product
where a sync state appeared. **16 checkboxes (3.1 – 3.14, including 3.4b and 3.4c) are now `[x]`.**
Phases 4 and 5 remain — 16 open checkboxes, all of them there.

**Mode**: Strict TDD. **ONE declared breach**, D-G1 below, and its RED was recovered by removal +
mutation rather than left unstated. **Delivery**: `single-pr` with `size:exception`, unchanged.
**Branch**: `feat/drive-shared-drive-sync`. Nothing pushed, no PR.
**Runners**: `uv run pytest` from `apps/backend`; `npm run test` (Vitest) + `npm run typecheck` +
`npm run lint` from `apps/frontend`. **Docker 28.1.1** verified with `docker version`. Every
integration run used `KB_REQUIRE_INTEGRATION=1` — **0 skipped**.

## Commits

| Commit | Units | What |
|---|---|---|
| `b197f1c` | 3.1, 3.2 | the config of a Drive source describes the FILE, not just the folder |
| `82478e0` | 3.3, 3.4, 3.4b, 3.4c, 3.5, 3.6, 3.7 | the listing publishes the sync state and the already-trimmed path |
| `e897d59` | 3.8 – 3.13 | the `Sincronización` cell shows state instead of a dead Switch |
| `12ccbd9` | 3.14 | one unreadable file no longer takes the whole run down |
| `7978c7c` | — | the ten line citations cluster G shifted |
| `da8c80e` | — | the test docstring that still promised a disabled Switch |

## Files

| File | Action | What |
|---|---|---|
| `api/schemas/source_config.py` | MOD | `GoogleDriveConfig` += `file_id`/`drive_id`/`relative_path`, all optional; `folder_id` still required |
| `api/schemas/sources.py` | MOD | `SyncStatus` (closed set of 7), `SYNC_STATUSES`, `project_sync_status`, `strip_sensitivity_segment`, `SourceSummary.sync_status`/`.relative_path` |
| `api/routers/sources.py` | MOD | `_LIST_SOURCES_SQL` += `LEFT JOIN LATERAL` over `drive_file_state` (cols 7/8); handler projects + trims; `_failure_code` += `drive_fetch_failed` |
| `application/use_cases/sync_drive_corpus.py` | MOD | `DRIVE_FETCH_FAILURE_PREFIX`, `_handle_fetch_failure`, `_fail_drive_fetch`, `except DriveError` around `get_file` and `_fetch_content` |
| `tests/support/drive_sync_doubles.py` | MOD | `FakeDrive.download_errors` / `.export_errors` (metadata answers 200, content does not) |
| `tests/unit/test_sync_status_projection.py` | NEW | 17 tests — the projection table, precedence, C1, totality |
| `tests/unit/test_relative_path_serializer.py` | NEW | 9 tests — D19's trim |
| `tests/unit/test_ingest_drive_source.py` | NEW | 5 tests — the real Drive download path end-to-end + its three failure classes |
| `tests/unit/test_list_sources_endpoint.py` | MOD | +6 tests; every legacy 7-tuple row extended to 9 columns |
| `tests/unit/test_source_config_schema.py` | MOD | +2 tests |
| `tests/unit/test_sync_drive_corpus.py` | MOD | +1 test (`..._carries_file_identity`, asserted THROUGH the schema) |
| `tests/integration/test_list_sources_rls.py` | MOD | +2 tests against real Postgres, incl. the fan-out guard |
| `types/api.ts` | MOD | `SyncStatus` union literal, `GoogleDriveConfig` file identity, `SourceSummary` += 2 fields |
| `types/api.test-types.ts` / `types/api.test.ts` | MOD | compile-time `@ts-expect-error` guards + 8 runtime tests |
| `lib/syncStatus.ts` | NEW | `SYNC_STATUS_LABELS: Record<SyncStatus, string>` + `syncStatusLabel` |
| `components/molecules/SourceTableRow.tsx` | MOD | `SyncToggle` → `SyncIndicator` (read-only); three docstring blocks rewritten |
| `components/molecules/SourcesTable.tsx` | MOD | the `Sincronización` column comment + the Figma deviation note |
| `components/molecules/SourceList.tsx` | MOD | `FAILURE_REASON_COPY.drive_fetch_failed` |
| `tests/unit/components/SourceTableRow.test.tsx` | MOD | 3 Switch tests RETIRED, 1 RENAMED, 4 added |
| `tests/unit/components/SourceSyncStateRefresh.test.tsx` | NEW | 2 tests — refresh by invalidation, zero mutations in play |
| `tests/unit/SourceList.test.tsx` | MOD | +1 test (the consumer half of `drive_fetch_failed`) |
| `openspec/specs/{api-endpoints,source-duplicate-detection,sources-management,frontend-auth,frontend-design-system}/spec.md` | MOD | 10 line citations repointed |

## TDD cycle evidence

| Unit | RED observed (exact) | GREEN |
|---|---|---|
| 3.1 / 3.2 | `2 failed` — `AttributeError: 'GoogleDriveConfig' object has no attribute 'file_id'`; then `1 failed` same error from the engine test | 63 passed |
| 3.3 / 3.4 / 3.4b / 3.4c (pure) | `ImportError: cannot import name 'SYNC_STATUSES'` | 17 passed |
| 3.3 (endpoint) | `3 failed` — `sync_status` / `relative_path` absent from the body | 59 passed |
| 3.6 / 3.7 (serializer) | see **D-G1** — `ImportError`, then mutation: `7 failed, 2 passed` | 9 passed |
| 3.8 – 3.13 (types) | `Failed to resolve import "@/lib/syncStatus"` | 28 passed |
| 3.8 – 3.11 (cell) | `14 failed | 22 passed` | 36 passed |
| 3.14 | `3 failed` — `'FakeDrive' object has no attribute 'download_errors'` | 5 passed |
| 3.14 (frontend copy) | `1 failed | 27 passed` — copy degraded to the generic fallback | 28 passed |

**Tests with NO RED, listed honestly** — all four are guards over behaviour that already held, and
none of them is claimed as new coverage:

- `test_openapi_exposes_no_manual_sync_trigger_endpoint` (3.5): the requirement is that nothing
  exists, so it is green by construction. That is the point of the task.
- `test_list_sources_never_leaks_drive_diagnostics_or_credential_config` and
  `test_list_sources_sql_selects_no_credential_or_drive_config_key` (3.4): the "select only the key
  you need" discipline predates this cycle. The second one asserts against the SHIPPED SQL
  (imported, not copied) because the first can only see what the fixture row happens to carry.
- `test_drive_sync_stores_the_full_relative_path_including_the_first_segment` (3.6, backend half):
  **already existed** from cluster D (`test_sync_drive_corpus.py:339`). Only the serializer half of
  3.6 was new.
- `test_ingest_pipeline_downloads_and_ingests_a_google_drive_source` and
  `..._never_completes_a_google_drive_source_without_calling_drive` (3.14): D14's path was built in
  cluster D; these verify the handoff end to end. Only the three failure branches were RED.

## Mutations (3 rounds, reverted with `cp`, md5 verified before and after)

All three died **by assertion**, never by a collection or syntax error.

1. **`LEFT JOIN LATERAL` → plain `LEFT JOIN`** (`routers/sources.py`, hash `6474cac1…` both ways).
   `test_a_second_drive_file_state_row_does_not_double_the_chunk_count` died with `assert 4 == 2`
   against real Postgres. The fan-out is real, not hypothetical.
2. **`strip_sensitivity_segment` → `return relative_path`** (`schemas/sources.py`, hash
   `3e4ace14…` both ways). `7 failed, 2 passed`.
3. **`_handle_fetch_failure` → treat every Drive error as `GONE`** (`sync_drive_corpus.py`, hash
   `a961999d…` both ways). `2 failed` — `assert 'removed' == 'access_lost'`. A credential rotation
   would have been recorded as a deletion.

Plus one **type-level** mutation: widening `SyncStatus` to `string` in `types/api.ts` (hash
`974ce70d…` both ways) makes `npm run typecheck` fail on **both** `@ts-expect-error` directives
(`TS2578: Unused '@ts-expect-error' directive`). That is the executable proof that 3.12's "MUST NOT
be `string`" is enforced and not just asserted in prose.

## Batch verification

```
BACKEND
ruff check          → All checks passed!
ruff format --check → 410 files already formatted
mypy src/           → Success (193 files)
lint-imports        → 3 kept, 0 broken
pytest tests/unit (minus the two memory-ceiling files) → 1863 passed, 0 failed
KB_REQUIRE_INTEGRATION=1 list_sources_rls + drive_sync_repository + drive_sync_rls
                         + reingestion + ingestion_pipeline → 70 passed, 0 skipped
KB_REQUIRE_INTEGRATION=1 areas_write_surface               → 46 passed, 0 skipped

FRONTEND (run AFTER the backend finished — never concurrent)
npm run test      → 164 test files passed, 1621 passed | 2 skipped (1623)
                    the 2 skips are pre-existing `it.skip` in ChatPanel.test.tsx, not this batch
npm run typecheck → exit 0
npm run lint      → No ESLint warnings or errors

commit-guard --change drive-shared-drive-sync --range dev..HEAD
  → only the known out-of-scope pair (.claude/settings.local.json, sdd-cycle-times.jsonl)
```

The **164 test files** number is the one that matters on Windows: vitest exits 0 with zero workers
started when the cwd carries a lowercase drive letter, so the file count — not the exit code — is
what proves the suite ran.

## New findings (49 – 60)

49. **`_LIST_SOURCES_SQL` fans out on a plain join, and the damage lands on an EXISTING column.**
    Nothing makes `drive_file_state.source_id` unique — its index is non-unique and the row's real
    key is `(org_id, drive_id, file_id)` — so two file rows pointing at one source multiply the
    `chunk_count` aggregated in the same statement. Adding a new column would have silently
    corrupted an old one. Closed with `LEFT JOIN LATERAL ... LIMIT 1`; proven by mutation.
50. **The spec of `ingestion-pipeline` contradicts C2 for two of its own failure classes.** It says
    a fetch failure MUST leave the source `failed`. For a 404 and a 403 that is a SYNC fact, and C2
    resolved against writing sync facts into `sources.status`. Resolved in favour of C2: 404/403 go
    through the state machine (`removed` / `access_lost`, published `removed_in_drive` /
    `access_lost`), and only a REFUSED EXPORT — genuinely terminal, genuinely an ingestion problem —
    becomes `failed`. Everything else stays `pending`. **This is a deviation from the spec text and
    is declared as D-G2, not silently absorbed.**
51. **A single unreadable file aborted the entire dispatch.** `_dispatch` had no guard, so any
    `DriveError` propagated out of `run()` and every other pending file of the corpus went
    undispatched with an ERROR line as the only symptom. Found while writing 3.14, not named by any
    task.
52. **`_fail_unsupported` writes a diagnostic that classifies as `unknown`.** Its `config['error']`
    is a bare `str(exc)` with no sentinel prefix, so `_failure_code` degrades it to the generic copy
    — an unsupported Google-native type shows "error inesperado". NOT fixed here (it predates this
    batch and is cluster D's code), but the new `DRIVE_FETCH_FAILURE_PREFIX` is exactly the shape
    that would fix it in one line.
53. **The sync writes `filename` and `content_type` into `config`, and `GoogleDriveConfig` declares
    neither.** Pydantic ignores extras, so validating a sync-created config against the published
    model silently drops them. Harmless today (the domain treats `config` as an opaque dict and the
    ingest worker reads the raw jsonb), but the published schema does NOT describe the config the
    engine actually writes. Same defect family as the one 3.2 just closed for the identity fields.
54. **Inserting blocks into `api/routers/sources.py` shifted TEN line citations in FIVE live specs.**
    +52 lines in the router, +17 in `types/api.ts`, +13 in `SourceList.tsx`. `sources.py:142` now
    points at a function signature instead of the `Depends` a requirement names. Repointed in
    `7978c7c` by matching the cited line's CONTENT against `dev`, not by adding an offset — and one
    of them (`:506`) needed the extra check, because the content appears twice and the correct
    enclosing function is `get_supported_formats`.
55. **`test_api_types_typecheck_clean`, `test_openproject_config_type_accepts_correct_fields` and
    `test_source_config_rejects_unknown_fields` do not exist.** All three are cited as verifiers in
    the `sources-management` delta. Grep without `head` over the whole frontend: zero matches. The
    equivalent coverage DOES exist (`types/api.test.ts` + `api.test-types.ts` + `npm run typecheck`)
    under different names. Same family as C3; for task 5.2 to pick up.
56. **`not_synced` has no precedence rule in §0.1 note 4**, which orders only the other six. Decided
    here and declared: the presence of the `drive_file_state` row decides, NOT `source_type`, so a
    `google_drive` source created by hand also reports `not_synced` — and a FAILED manual source
    reports `not_synced` rather than `ingestion_error`, because its ingestion failure is already
    named by the `Estado` column and repeating it packs two facts into one column (C2's own
    argument). This is a real product decision, not an implementation detail.
57. **An absent `sync_status` must not render as "No sincronizada".** The two are different claims:
    the first is "we do not know", the second is "this source is outside Drive governance". Only the
    backend can assert the second. `syncStatusLabel(undefined)` returns
    "Sin estado de sincronización", pinned by its own test.
58. **`tombstoned` has no published projection and the function still has to be total.** It degrades
    to `not_synced` — the one value that asserts no governance fact. Unreachable in practice (the
    source row is soft-deleted, so the listing never selects it), and an import-time guard now fails
    LOUDLY if `LIVE_STATES` ever grows a state nobody projected, instead of letting `.get()` return
    `not_synced` for a file the engine is actively governing.
59. **The tasks file's own unit accounting does not reconcile.** The header says 61/82 units while
    the file holds 94 checkboxes (62 `[x]` before this batch, 78 after; 16 open). The discrepancy
    predates cluster G — sub-units like `2.32b`, `3.4b`, `3.4c` are checkboxes that the "82" figure
    does not count. Reported so the verify phase does not read a mismatch as missing work.
60. **The live `sources-management` spec still says `Sincronización` "es un Switch sin campo de
    backing"** (`:989`). That is CORRECT and deliberate: the change delta that inverts it is applied
    at archive time, not now. Noted so a reader sweeping for stale prose does not "fix" it early.

## Declared deviations (batch 6)

- **D-G1 — the one Strict TDD breach.** `strip_sensitivity_segment` was written in the SAME edit as
  the projection, before its own test existed. Recovered honestly rather than hidden: the function
  was REMOVED and the suite re-run (`ImportError`), then restored and MUTATED to a pass-through
  (`7 failed, 2 passed` by assertion), then restored again with the md5 verified both times. The RED
  is real; what was skipped is the ORDERING, and that is what this entry records.
- **D-G2 — 404/403 at dispatch do NOT mark the source `failed`**, against the literal text of
  `ingestion-pipeline` §rama-real-de-descarga-para-google-drive. Reasoning in finding 50. The
  published `SyncStatus` is still correct either way, because the governance states win over
  `ingestion_error` in the projection.
- **D-G3 — `SourceSummary.sync_status` is OPTIONAL in `types/api.ts`**, matching the existing
  `failure_code?` / `format_label?` convention, rather than required. The backend always sends it.
  Requiredness was not the task's requirement: the closed-set guarantee comes from the union literal
  (`sync_status: "sincronizada"` fails to compile either way), and making it required would have
  churned 41 construction sites across 11 files for no enforcement gain.
- **D-G4 — the UI labels are sentence case** ("Eliminada en Drive"), not the all-lowercase prose of
  §0.1's table. Same words, rendered as user-facing copy in a chip.
- **D-G5 — one new failure sentinel and its frontend copy landed in 3.14**, beyond what the task
  named. Without it a refused export classifies as `unknown` and shows "error inesperado", which is
  the generic-copy hole the repo already paid for twice (`storage_failed`, `timeout_failed`).
- **D-G6 — two integration tests added to `test_list_sources_rls.py`** beyond the task list. The
  fan-out one (finding 49) cannot be written against doubles: it needs a real aggregate.
- **D-G7 — ten live-spec citations repointed** (`7978c7c`). That work belongs to task 5.3, which is
  still `[ ]`; it was done here because the batch that shifted the lines is the only one that can
  prove which line moved where. 5.3 still has to sweep the files this batch did NOT touch.

## Risks carried into phases 4 and 5

- Every risk from batch 5 stands unchanged: **5.9 is load-bearing** (the sync is inconfigurable in a
  deployed pod with the suite green), **`mobeats_drive_sync` ships NOLOGIN**, **the two-direction
  lift test is still not written**, **R3** (`files.export` never exercised against the real API),
  **`DRIVE_SYNC_MAX_IN_FLIGHT` unmeasured** (4.6), and **no end-to-end test builds
  `_ProductionRuntime`**.
- **Task 4.1's `test_drive_sync_status_is_readable_from_the_backend_after_the_client_disconnects`
  and `..._distinguishes_the_five_normed_states` are NOT written.** Cluster G covered the projection
  at unit level and the SQL at integration level, but no integration test drives the projection
  end-to-end through the endpoint against real Postgres. That is 4.1's job and it is still open.
- **Task 4.5's mutation rounds still have to run at the END**, against the code that ships. The
  three rounds recorded above are cluster G's own guards; the 403/404 guard (2.31) and the
  suspension decision (2.35) are 4.5's, and 4.5's evidence expires if any gate forces a code change
  after it.
- **`drive_fetch_failed` is a three-way manual pairing** — sentinel in `sync_drive_corpus.py`,
  classification in `_failure_code`, copy in `FAILURE_REASON_COPY`. Nothing enforces it; a fourth
  Drive failure class added later degrades to the generic copy in silence.
- `.claude/settings.local.json` and `openspec/metrics/sdd-cycle-times.jsonl` remain modified and OUT
  of scope for this agent — **commit or stash them BEFORE `review-start`**.
---

# Batch 7 — phase 4 (4.1 – 4.8): verification, measurement and the gates

Phase 4 is not construction. Three units write the integration tests that were
missing, one measures, one mutates and three run gates. **86 / 94 checkboxes are
now `[x]`; the 8 open ones are all phase 5.**

**Mode**: Strict TDD where a RED existed — and one of them was a REAL red that
exposed a production deadlock (finding 61). The rest is verification over code
that already shipped, so falsifiability was proven by MUTATION and each such
test says so in its own docstring. **Delivery**: `single-pr` with
`size:exception`, unchanged. **Branch**: `feat/drive-shared-drive-sync`. Nothing
pushed, no PR.
**Docker**: 28.1.1, verified with `docker version` (never by ports). Every
integration run used `KB_REQUIRE_INTEGRATION=1`.

## Commits

| Commit | Units | What |
|---|---|---|
| `c3f6787` | (finding 61) | the drain deadlocked against its own corpus lock |
| `63446c2` | 4.1 | the sync state is read from the backend with the client disconnected |
| `8937e63` | 4.3 | the PUT of the link against the Drive HOST, not against a port double |
| `c59f70f` | 4.2 | the lift, in both directions and against real retrieval |
| `20cc486` | 4.4, 4.6 | the two numbers this cycle could NOT measure, said as such |
| `da932e3` | 4.5 + checkboxes | the 503 has no text witness, and the test now says so |

## Unit by unit

| Unit | State | Evidence |
|---|---|---|
| 4.1 | **done** | `tests/integration/test_drive_sync_status_endpoint.py` — 2 passed in 16.49s |
| 4.2 | **done** | `tests/integration/test_drive_suspension_lift_retrieval.py` — 2 passed in 75.44s, real Postgres + real OpenSearch |
| 4.3 | **done** | 2 tests appended to `test_areas_write_surface.py` — the whole file: 48 passed |
| 4.4 | **done (as a LABEL, not as evidence)** | `openspec/changes/.../specs/drive-connector/spec.md` — R3 resolved in the negative |
| 4.5 | **done** | 5 mutation rounds, all killed BY ASSERTION, all reverted with `cp` and md5-verified |
| 4.6 | **done (verdict: NOT MEASURED)** | and the three dangling "gets calibrated in 4.6" instructions corrected |
| 4.7 | **done** | full suite once — the exact numbers are below |
| 4.8 | **done** | every static gate + `task ci:validate` + the five transversal guards |

## 4.7 — the full suite, once, exact

```
docker version                      -> 28.1.1 (never checked by ports)

BACKEND unit, minus the two ceiling files
  uv run pytest tests/unit --no-cov -p no:randomly
      --ignore=tests/unit/test_json_memory_ceiling.py
      --ignore=tests/unit/test_xlsx_memory_ceiling.py
  -> 1863 passed, 28 warnings in 157.08s (2:37)

BACKEND the two ceiling files, paid once
  uv run pytest tests/unit/test_json_memory_ceiling.py
                tests/unit/test_xlsx_memory_ceiling.py --no-cov
  -> 15 passed in 908.42s (15:08)
     slowest single test: 327.54s (test_formula_only_at_cap_workbook_...)

BACKEND integration, ALL of it
  KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration --no-cov
  -> 749 passed, 1 skipped, 52 warnings in 424.69s (7:04)

FRONTEND (run alone, never concurrent with the backend)
  npm run test  -> run 1: 153 files / 1311 tests, EXIT 0  <- REJECTED, see finding 62
                -> run 2: 164 files passed (164), 1621 passed | 2 skipped (1623), 283.80s
  npm run typecheck -> exit 0
  npm run lint      -> No ESLint warnings or errors
  the five transversal guards, explicitly:
      token-ledger, text-field, token-contrast, no-light-mode-tokens,
      no-viewport-height-in-app-shell-pages -> 5 files, 43 tests, all passed
```

**Backend total: 2627 passed, 0 failed, 1 skipped.** The single skip is
`test_opensearch_span_appears_for_lexical_search`, an AUTHOR-declared
`@pytest.mark.skip` (no OTel auto-instrumentor for `opensearch-py` on PyPI), not
a missing-infrastructure skip — which is what `KB_REQUIRE_INTEGRATION=1` would
have turned into an error. The 2 frontend skips are the pre-existing `it.skip`
in `ChatPanel.test.tsx`.

## 4.8 — static gates, exact

```
ruff check .          -> All checks passed!
ruff format --check . -> 420 files already formatted
mypy src/             -> Success: no issues found in 193 source files
lint-imports          -> Contracts: 3 kept, 0 broken
task ci:validate      -> exit 0
    OK: script items are strings in 8 files
    OK: each job's K8S_MINOR follows the cluster (1.35)
    metrics health --strict -> OK, no row past the cut-off date is non-compliant
    check-spec-citations    -> 1136 typed citations, 48 unresolved, NONE new
```

**`# type: ignore` displacement check**: the four `# type: ignore[arg-type]` of
`api/settings.py` live at `:1398-1470`, well below this batch's edit at `:374`.
They shifted by the inserted lines but stayed attached to their own statements,
and `mypy` Success is the executable proof — that is the check, not reading the
diff.

## 4.5 — mutation, at the END, against the code that ships

Protocol per round: backup RE-TAKEN immediately before the round, md5 verified
before AND after, revert with `cp` (never `git checkout --`). Every round died
**by assertion**; none died of a syntax or collection error, so the exit code is
informative here rather than ambiguous.

| # | File (md5 before = after) | Mutation | Result |
|---|---|---|---|
| 1 | `drive_file_transitions.py` `8f36ade7…` | a 403 verdict returns `GONE` instead of `ACCESS_LOST` | `2 failed, 55 passed` — a permission change would have been recorded as a deletion |
| 2 | `drive_file_transitions.py` `8f36ade7…` | `should_suspend` always returns `False` | `6 failed, 53 passed` — incl. BOTH new 4.2 integration tests |
| 3 | `sync_drive_corpus.py` `d6601995…` | the lift resolves WITH the cache (`use_cache=True`) | `3 failed, 56 passed` — the 2.37 unit test and BOTH 4.2 tests |
| 4 | `api/schemas/sources.py` `ea615b45…` | `ingestion_error` loses to `synced`/`pending` | `3 failed, 16 passed` — incl. 4.1's five-state test |
| 5 | `http_drive_adapter.py` `cc03b274…` | 5xx no longer maps to `DriveUnavailable` | the ENDPOINT test **survived** — see finding 64; the adapter unit test killed it (`1 failed, 21 passed`) |

Round 3 is the one that matters most in this cycle: it is the executable proof
that the automatic lift re-resolves against the API, because with the cache
poisoned the two round-trip tests go red the moment the guard is removed.

## New findings (61 – 66)

61. **THE DRAIN DEADLOCKED AGAINST ITS OWN CORPUS LOCK. Production bug, fixed in
    `c3f6787`.** `acquire_corpus_lock` takes the cursor row with `FOR UPDATE` and
    keeps that transaction open for the whole drain; `_drain` then calls
    `advance_cursor` — an `UPDATE` of that same row — while still holding it. On
    a second connection that `UPDATE` waits for a lock its own caller will not
    release until the `UPDATE` returns. The run blocks against itself until
    `idle_in_transaction_session_timeout` (15 min) kills the holder, **and the
    cursor never advances**, so the corpus re-reads the same changes forever.
    Nothing caught it because EVERY engine test runs against
    `FakeSyncRepository`, which has no locks: a double without the database's
    property cannot reproduce a database deadlock. It surfaced the first time a
    test wired the real engine to real Postgres, which is what 4.1 is.
    RED observed: `TimeoutError` at 15s. Fix: the write travels on the
    connection that already holds the row, which also makes the advance atomic
    with the release. `create_cursor_if_absent` — the other cursor write the
    engine makes under the lock (`_take_start_token`) — is covered by the same
    change and its own regression test.
62. **THE FRONTEND SUITE REPORTED EXIT 0 WITH 11 FILES THAT NEVER STARTED.**
    Run 1: `153 passed (153)` files, `1311 passed`, exit 0 — against the known
    `164 / 1623`. The output carried `Vitest caught 11 unhandled errors`, every
    one of them `[vitest-pool]: Failed to start forks worker ... Timeout waiting
    for worker to respond`. **It was NOT concurrent with the backend suite**,
    which is new information relative to the gotcha already written down: the
    repo's note blames backend concurrency, and this run had none. What caught
    it was the FILE COUNT, exactly as the note says. Run 2, alone and unchanged,
    gave `164 / 1621 + 2 skipped`. **A frontend run is only evidence if the file
    count is checked; the exit code is not evidence.**
63. **The five user-facing messages of `_DRIVE_ERROR_RESPONSES` never reach the
    Admin.** `_http_exception_handler` (`api/error_handlers.py:277-290`) NEVER
    forwards an `HTTPException`'s `detail`; it substitutes a per-status
    whitelist and falls back to the title. Neither 422 nor 503 is in `_TITLES`
    or in `_GENERIC_HTTP_DETAIL`, so all five arrive as
    `{"title": "HTTP Error", "detail": "HTTP Error"}`. The 422-vs-503 split the
    router's own docstring calls "not cosmetic" survives — as the STATUS CODE —
    but "la carpeta no existe", "la SA no tiene acceso", "el link no es un link
    de Drive" and "la credencial falló" collapse into one body. The suppression
    is deliberate (do not leak internals) and no spec scenario asserts those
    strings, so this is REPORTED, not fixed: what the Admin may see is a product
    decision. Today the message column of `_DRIVE_ERROR_RESPONSES` has exactly
    one consumer, the log.
64. **An endpoint-level assertion could not tell "5xx classified" from "unknown
    error caught by the fail-closed default".** Both produce 503, because
    `_drive_error_response`'s fallback is also 503. Found by mutation round 5,
    which the endpoint test SURVIVED. Not a coverage hole —
    `tests/unit/test_drive_adapter.py` kills that mutant — but the endpoint test
    was promising more than it could deliver, so the claim was rewritten to what
    it can observe (status + no raw Drive diagnostic in the body) with the limit
    named in place.
65. **`OpenSearchSearchAdapter` has no `close`/`aclose`.** Every test that builds
    one leaks an `aiohttp` ClientSession, and the suite prints
    `ERROR asyncio Unclosed client session` after the run finishes. Harmless for
    correctness (the process is ending) and it predates this batch, but it means
    no caller can release the connector deterministically — including production
    code, if it ever needs to.
66. **Two runs of the SAME integration file stalled >10 min in fixture setup
    while other Postgres test processes/containers were alive; a third, run
    alone, took 16s (9.31s of it setup).** The stall was invisible in the output
    file because pytest block-buffers stdout when it is redirected —
    `PYTHONUNBUFFERED=1` is what made progress observable, and is now used for
    every run in this batch. Consistent with the repo's "do not run heavy suites
    concurrently" rule, extended: it applies to two POSTGRES-backed pytest
    processes too, not only to frontend-vs-backend.

## Declared deviations (batch 7)

- **D-P4.1 — a production fix inside phase 4, which is nominally verification.**
  Finding 61 is a deadlock that makes the cron non-functional; leaving it for
  phase 5 would have meant knowingly shipping a sync engine that cannot advance
  its cursor. It is committed separately (`c3f6787`) with its own regression
  tests, so its rollback boundary is independent of every test-only commit.
- **D-P4.2 — 4.1 and 4.3 had no RED.** The behaviour shipped in clusters D–G.
  Each affected test says so in its own docstring and the falsifiability is
  proven by the 4.5 mutation rounds, not asserted.
- **D-P4.3 — 4.3 added a 5xx case beyond the task's literal text** ("un link
  inaccesible"). A 404 and a 5xx take different branches of the same translation
  and land on different status codes; testing only one leaves the branch that
  decides "your link is bad" vs "we could not check" unexercised at the HTTP
  boundary.
- **D-P4.4 — 4.2 uses `_MovableDrive`, a local double, instead of
  `tests/support/drive_sync_doubles.FakeDrive`.** The shared double consumes its
  page list and cannot re-parent a file, which is the event this test has to
  produce three times. It is NOT a second definition of the port's behaviour for
  the engine's unit tests — it only serves this file's structural moves.
- **D-P4.5 — 4.2 also asserts the LEXICAL half.** The task names the semantic
  query; the cut has two halves and the OpenSearch one has no RLS, so a failure
  there leaves the document answering BM25 with everything else claiming it left
  retrieval.

## Risks carried into phase 5

- **5.9 is still open and still load-bearing.** The chart has no Drive settings
  and `DRIVE_SYNC_DATABASE_URL` gates the cron's capability, so a deploy today
  produces a worker whose Drive cron disables itself on every tick **with the
  suite green**. Finding 61 is the same family and was fixable here; this one is
  not — it is phase 5's.
- **`mobeats_drive_sync` still ships NOLOGIN** and nobody documented the
  `ALTER ROLE ... LOGIN PASSWORD`. The integration fixtures grant it explicitly
  against a throwaway container, which keeps the asymmetry with production
  visible rather than accidental.
- **No test builds `_ProductionRuntime` for real.** The cron's policy is still
  proven against a fake runtime. A smoke test expecting `DriveCredentialError`
  with the credential unwired would close it cheaply, and no task names it.
- **R3 stands, now as a definitive label**: `files.export` is not exercised
  against the real API. Task 4.4 wrote the label; what closes the risk is a
  Google Doc in the test unit, not code.
- **`DRIVE_SYNC_MAX_IN_FLIGHT = 20` stands unmeasured**, and task 4.6 closed
  without measuring it. The invariant against `reconcile_stale_after_seconds` is
  the only thing pinned, and it rests on an ASSUMED p95 of 60 s.
- **Findings 63 and 65 are reported, not fixed.** 63 is a product decision about
  what the Admin may see; 65 predates this cycle.
- `.claude/settings.local.json` and `openspec/metrics/sdd-cycle-times.jsonl`
  remain modified and OUT of scope for this agent — **commit or stash them
  BEFORE `review-start`**. `commit-guard --change drive-shared-drive-sync
  --range dev..HEAD` reports exactly that pair and nothing else.

---

# Batch 8 — phase 5 (5.1 – 5.9): documentary close-out and dangling MUSTs

**94 / 94 checkboxes.** Every phase of `tasks.md` is `[x]`. Nothing blocked.
**Mode**: Strict TDD — the two units that produced code (5.9 and the checker fix inside 5.2) both
had an observed RED before the fix. **Delivery**: `single-pr` with `size:exception`.
**Branch**: `feat/drive-shared-drive-sync`, nothing pushed, no PR.

## Commits

| SHA | Unit | What | Rollback boundary |
|---|---|---|---|
| `6bbb9de` | 5.9 + 5.4 | the chart wires the sync; the runbook says how to turn it on | `test_drive_chart_wiring.py` + the four chart blocks + runbook §Fase 6 — nothing else reads them |
| `30f7ec3` | 5.2 | the citation gate was narrower than the runner; 8 citations dangled | `scripts/check-spec-citations.py` + its test + the `sources-management` delta |
| `37789a8` | 5.1 | the `areas-folders-levels` header excluded what the branch ships | the header blockquote + the delta's note |
| `02bb0f1` | 5.5 | R9 stays OPEN; two MUSTs asked for the opposite of what shipped | `drive-sync` and `ingestion-pipeline` deltas |
| `a61f365` | 5.8 | `getStatusConfig` needs no new entry, written down | one note in the `sources-management` delta |
| `a9d2f6b` | 5.3 | 15 line-number citations this cycle shifted in silence | 7 spec files, citation text only |

## Unit by unit

| Unit | State | Evidence |
|---|---|---|
| 5.1 | done | header rewritten; both names it cites verified alive (`grep -c` = 2 each) |
| 5.2 | done | **99 typed citations across the 11 deltas → 8 unresolved → 0**. Gate: `1136 / 48 / none new` |
| 5.3 | done | detector over base-vs-HEAD line content: **36 suspects → 15**, all 15 classified |
| 5.4 | done | runbook §Fase 6: the three D25 settings, the `ALTER ROLE`, and the rate as ARITHMETIC |
| 5.5 | done | R9 relabelled as an OPEN question of §8.1; the unwritable `"indeterminado"` removed |
| 5.6 | done | 22 files, **624 insertions / 75 deletions**, zero whole-file rewrites; EOL preserved per file |
| 5.8 | done | note added, plus the half the brief did not name: `tsc` enforces the exhaustiveness |
| 5.9 | done | RED `11 failed, 1 passed` → GREEN `17 passed`; `helm template` renders in 3 profiles |

## 5.9 — the load-bearing one

**RED, exact**: `11 failed, 1 passed in 10.74s`. The one that passed is
`test_the_worker_receives_both_sources_of_drive_config`, a precondition guard that was already true
— declared as a no-RED test, not claimed as a cycle.

**GREEN, exact**: `tests/unit/test_drive_chart_wiring.py tests/unit/test_drive_port.py` → `17 passed in 8.11s`.

**Runtime harness**: `helm template` renders the three profiles, not a mock:

```
helm template ... -s templates/configmaps.yaml                     -> DRIVE_SYNC_ENABLED: "false" ... (9 claves)
helm template ... -f values-local.yaml -s templates/secrets.yaml   -> DRIVE_SYNC_DATABASE_URL: ""
helm template ... -f values-dev.yaml   -s templates/configmaps.yaml -> renders (createDevSecrets=false)
```

**The partition and why**: the nine non-secret settings go to `mobeats-kb-app-config`; only
`DRIVE_SYNC_DATABASE_URL` goes to `mobeats-kb-app-secret`. The four WIF fields are federation
identity, **not key material**, which is exactly the property the negative test protects.

**No scalar carries `default` in the template.** `AGGREGATE_GUARD_ENABLED` already documents why for
booleans (sprig treats `false` as empty, so a kill switch with `default` cannot be turned off); this
block extends it to integers, where `0 | default 5` renders `5`. The defaults live in `values.yaml`
and a missing key renders `""`, which kills the pod loudly at boot instead of substituting a value
nobody chose.

## New findings (67–74)

67. **THE NEGATIVE GUARD DID NOT SCAN THE FILE THE POSITIVE WIRING TOUCHES.**
    `test_drive_credentials_never_accept_a_service_account_private_key` swept
    `worker-deployment.yaml` + `secrets.yaml`, and 5.9 puts the WIF identity in `configmaps.yaml`.
    A `DRIVE_PRIVATE_KEY` there would have passed green. Fixed in the same commit: the guard now
    also reads `configmaps.yaml`. **The brief said "do not break the negative half"; the actual risk
    was that the negative half stopped covering the new surface.**
68. **The citation gate's vitest index misses `it.each<T>(...)`.** The generic type argument between
    `.each` and the parenthesis broke `JS_TITLE_RE`. The victim is the test of the seven sync states
    — a live test reported as a dangling citation. This is the SAME class the script's own docstring
    celebrates having fixed (falso positivo #3).
69. **The same index was rooted at `apps/frontend/tests` while `vitest.config.ts` is rooted at
    `apps/frontend`.** 3 files and 51 titles invisible, including `types/api.test.ts`, which holds
    the `SyncStatus` closed-set type test that cluster G wrote. The docstring's falso positivo #5
    claims this was fixed; it was not. **Measured before touching anything: both fixes leave the
    live specs at the same 48 unresolved**, so they widen without loosening.
70. **Three citations of `ruta-relativa-mostrada-sin-su-primer-segmento` never existed because D19
    moved the trim to the backend — and the requirement still said the trim MUST live in the
    presentation layer.** The dangling citations and the contradicted MUST were the same defect seen
    twice. Recutting them to the serializer tests forced fixing the MUST.
71. **This batch broke six citations while running the task that exists to catch them.** Inserting
    the Drive DSN into `values-local.yaml` shifted 8 lines and invalidated two citations in
    `frontend-auth` and four in `signoz-helm-deploy`. Caught by the base-vs-HEAD detector, not by
    memory.
72. **Nine citations to `api/routers/sources.py` were ALREADY stale at the branch base and this
    cycle shifted them into correctness.** `:145`, `:558`, `:686`, `:1184` and `:1196` now hold what
    their specs claim, and did not at `merge-base`. Reported, not "fixed": a citation that is right
    by luck is still a coordinate that will rot, and repointing three unrelated live specs is
    another capability's work.
73. **A base-vs-HEAD line comparison decoded git's output as cp1252 and the tree's as utf-8**, so
    every line with an accent showed up as shifted. Confirmed false positive on
    `configmaps.yaml:209`, byte-identical on both ends. 38 suspects → 36 after fixing the decode.
    **An instrument built to catch silent drift can manufacture it.**
74. **`scripts/` is outside the `ruff` gate.** `ruff check .` runs with cwd `apps/backend`, so the
    two pre-existing `UP020` in `check-spec-citations.py` are invisible to CI. Not fixed — the
    explicit `io.open(..., newline="")` is the repo's own EOL-preservation idiom — but the gap is
    real: a script CI depends on is not linted by CI.

## Declared deviations (batch 8)

- **D-P5.1 — 5.1 was applied now, against the delta's own "al archivar este cambio".** A
  contradiction of TIMING, not of content, resolved in favour of the task: the branch already ships
  the implementation, so the old header was false **in this branch**. The delta now records it and
  tells the archive to VERIFY rather than re-apply — a replacement that matches nothing looks exactly
  like a successful one.
- **D-P5.2 — the header names CAPABILITIES, not file paths.** `openspec/specs/drive-connector/` does
  not exist until archive; pointing there would have manufactured the dangling reference the delta
  exists to close.
- **D-P5.3 — `scripts/check-spec-citations.py` was modified.** Tooling, outside the change's specs.
  Justified because 5.2's instrument was blind in two ways, both of which would have failed
  `task ci:validate` at archive time on this very change.
- **D-P5.4 — three spec drifts were RESOLVED, not just annotated** (the brief allowed either):
  `ingestion-pipeline`'s `failed`-for-everything (D-G2, ratified), the unwritable `"indeterminado"`,
  and the presentation-layer trim of finding 70. All three are dangling MUSTs, which is phase 5's
  own subject.
- **D-P5.5 — the `sources-management` MODIFIED requirement now cites `npm run typecheck` instead of
  three vitest names.** The instrument of a compile-time scenario is the compiler; the repo's own
  checker documents this as falso positivo #1.
- **D-P5.6 — `test_the_worker_receives_both_sources_of_drive_config` had no RED.** It asserts a
  precondition that already held. Declared rather than dressed up as a cycle.

## Gates (batch 8)

```
ruff check .              -> All checks passed!
ruff format --check .     -> 422 files already formatted
mypy src/                 -> Success (193 source files)
lint-imports              -> Contracts: 3 kept, 0 broken
task ci:validate          -> exit 0 (metrics health --strict OK;
                             check-spec-citations: 1136 typed, 48 unresolved, NONE new)
backend unit (minus the 2 ceiling files) -> 1878 passed, 15 deselected in 648.48s (0:10:48)
five transversal guards   -> 5 files, 43 tests passed in 28.98s
commit-guard --change drive-shared-drive-sync --range dev..HEAD -> exit 1, and the ONLY alert is
                             the known out-of-scope pair
```

`1878 = 1863 (phase 4) + 15`, which is exactly the count of tests this batch added. **The wall clock
is NOT comparable to phase 4's 157 s for the same selection**: 648 s here, 4x, with no new slow
test. Machine load, reported as an anomaly and not as a measurement of anything.

**No frontend source file changed in this batch**, so phase 4's `npm run typecheck` / `lint` results
still hold; they were not re-run and that is declared, not silently assumed.

## 5.6 — proportionality, file by file

`git diff --stat 34b150d..HEAD` → **22 files, 624 insertions, 75 deletions**. No file shows a
changed-line count near its total, so no EOL conversion happened. Verified byte-level on the working
tree: `configmaps.yaml`, `secrets.yaml`, `values.yaml`, `values-local.yaml`,
`areas-folders-levels/spec.md`, `api-endpoints/spec.md`, `frontend-auth/spec.md`,
`rls-multitenancy/spec.md`, `signoz-helm-deploy/spec.md`, `source-duplicate-detection/spec.md` and
`scripts/check-spec-citations.py` are **pure CRLF** before and after; the rest are pure LF.

**`git show` is NOT evidence here**: it normalises CRLF to LF on output, so a before/after taken
that way reports `LF` for every file. The proportional `--stat` and the byte counts on the working
tree are what carry the claim.

## What is still open at the end of phase 5

- **R9 is an OPEN question**, not a resolved risk: §8.1 of the request document has no answer from
  Tekiio. If the deletion-on-demand obligation exists, R2 is void and the policy MUST be revised
  before production — and the revision touches code, because today no automatic path can purge.
- **R3 stands as a definitive label and was NOT softened** (verified in the `drive-connector` delta):
  `files.export` is delivered against a contract double. What closes it is a Google Doc in the test
  unit, not code.
- **`DRIVE_SYNC_MAX_IN_FLIGHT = 20` is still unmeasured.** Now also written in `values.yaml` and in
  the runbook as an assumption, so nobody reads it as a calibrated number.
- **`mobeats_drive_sync` ships NOLOGIN.** The `ALTER ROLE ... LOGIN PASSWORD` is now in the runbook
  (§6.1) and in the Secret's own comment; it is still a manual step someone has to perform.
- **No test builds `_ProductionRuntime` for real** (carried from batch 7).
- **Findings 63, 65, 72 and 74 are reported, not fixed.**
- `.claude/settings.local.json` and `openspec/metrics/sdd-cycle-times.jsonl` remain modified and OUT
  of scope for this agent. `commit-guard` reports exactly that pair and nothing else. **They are the
  only thing standing between this branch and `review-start`** — `review-start` fills the tracked
  half of its target with ANY modified file, so they must be committed or stashed first.

## 4.5-bis — la evidencia de mutacion de 4.5 CADUCO, y se re-corrio contra HEAD (2026-09-17)

**La tabla de 4.5 de arriba queda como HISTORIA, no como evidencia vigente.** Corrio
en `da932e3`, "al final, contra el codigo que se embarca", y despues la
transaccion de correccion toco esos mismos archivos en **8 commits**. Los md5 ya
no coinciden, asi que la falsabilidad que 4.5 probaba no era falsabilidad de lo
que hoy se embarca. Es exactamente el modo de falla que la propia regla del repo
nombra — *la evidencia de mutacion caduca* — y lo caro es que una tabla caducada
se ve IGUAL que una vigente.

Las rondas afectadas son 1, 2 y 3. **Las rondas 4 y 5 siguen vigentes sin
repetirse**, y eso no es una suposicion: sus archivos tienen HOY el mismo md5 que
la tabla de 4.5 registro — `api/schemas/sources.py` `ea615b45…` y
`http_drive_adapter.py` `cc03b274…`. Mismo byte, misma evidencia.

Las rondas 1 y 2 son las DOS fronteras de seguridad que 4.5 nombra: la guarda
403/404 (2.31) y la decision de suspender (2.35).

### Protocolo (identico al de 4.5, porque sus modos de falla son reales)

- Backup **re-tomado inmediatamente antes de cada ronda** (`u3-r{n}.bak`), nunca
  uno viejo: un `.bak` rancio destruye en silencio las ediciones intermedias.
- Revert con `cp`, **jamas** `git checkout --`.
- `md5sum` comparado **las dos veces**, antes de mutar y despues de revertir.
- La mutacion se aplica **por indice de linea con `assert` sobre el match**: un
  `.replace()` que no matchea se ve identico a uno exitoso.
- Cada mutante se confirma muerto **POR ASERCION**. `pytest` sale con 2 en un
  error de coleccion y con 1 en un fallo real, y `rc != 0` no los distingue; por
  eso se cita el `AssertionError` de cada ronda, no el exit code.

**Verde de partida** (mismo set, sin mutar): `94 passed` en 126,44 s, exit 0, con
`KB_REQUIRE_INTEGRATION=1` y Docker 28.1.1 — o sea la integracion **corrio**, no
se auto-salteo.

### Resultado

| # | Archivo (md5 HOY, antes = despues) | Mutacion | Set dirigido | Resultado |
|---|---|---|---|---|
| 1 | `drive_file_transitions.py` `d8e9f4b18c64fba3fa3ac0fcbc465390` | un 403 devuelve `GONE` en vez de `ACCESS_LOST` (`:127`) | `test_drive_file_state_machine.py` + `test_sync_status_projection.py` + `test_drive_suspension_lift_retrieval.py` | **muerto**, `3 failed, 46 passed`, exit 1 |
| 2 | `drive_file_transitions.py` `d8e9f4b18c64fba3fa3ac0fcbc465390` | `should_suspend` devuelve siempre `False` | idem ronda 1 | **muerto**, `12 failed, 37 passed`, exit 1 |
| 3 | `sync_drive_corpus.py` `cfc0cfbc0454855ba5bcf112966a35d5` | el levantado resuelve **con** el cache (`use_cache=True` en `:606`) | `test_sync_drive_corpus.py` + `test_drive_suspension_lift_retrieval.py` (+ `test_drive_file_state_machine.py`) | **muerto**, `2 failed, 46 passed` + `1 failed, 28 passed`, exit 1 |

Cada uno murio por asercion, citada textual:

1. `AssertionError: assert RemovedVerdict(name='gone', …) is RemovedVerdict(name='access_lost', …)`,
   matando entre otros `test_drive_sync_403_deletes_nothing`.
2. `AssertionError: el movimiento tiene que suspender, quedo 'ingested'`, y las
   **tres** de `test_drive_suspension_lift_retrieval.py`, que son las de 4.2 contra
   Postgres real.
3. `AssertionError: el levantado se reingesta por el camino de siempre:
   SyncRunResult(drained=0, dispatched=0)` en las dos integraciones, y
   `AssertionError: assert 'ingested' == 'suspended'` en
   `test_suspension_lift_re_resolves_ancestors_against_the_api_not_the_cache`, que
   es el unit de 2.37.

**Ningun mutante sobrevivio.** Las dos fronteras de seguridad vuelven a tener
prueba de falsabilidad vigente contra el codigo que se embarca.

Nota metodologica de la ronda 3: la primera corrida dio `2 failed` y no `3`, y
por un momento parecio una perdida de cobertura respecto de 4.5. No lo era: el
unit de 2.37 vive en `test_drive_file_state_machine.py`, que no estaba en el set
de esa corrida. Se corrio ese archivo **con el mutante todavia puesto** (md5
`931ff29b…` verificado en el momento) y murio. El hallazgo real es sobre el
registro, no sobre el codigo: **una tabla de mutacion que no anota QUE SET
corrio no es reproducible**, y la de 4.5 no lo anotaba. Esta si.

**Limite de rollback**: esta seccion es solo registro. Ningun archivo de
`src/` quedo modificado — `git status` vuelve limpio salvo los dos archivos
declarados fuera de alcance (`openspec/metrics/sdd-cycle-times.jsonl` y el
`verify-report.md` sin trackear).
