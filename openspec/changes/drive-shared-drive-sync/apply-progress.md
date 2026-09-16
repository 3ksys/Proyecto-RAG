# Apply progress: drive-shared-drive-sync

**Batch 1 of N** — clusters **A** and **B** (tasks 1.1 – 1.14). Clusters C–G pending.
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
| C – G | 2.1 – 5.8 | not started (later batches) |

14 / 82 units complete. No unit blocked.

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
