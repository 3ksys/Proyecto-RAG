# Verification Report: admin-acceso-completo-y-shell

- Branch `feat/admin-acceso-completo-y-shell`, HEAD `be870cc` (26 commits over `origin/dev`).
- Mode: Strict TDD, openspec + Engram. Independent final verification: no fixes applied.
- **Verdict: PASS WITH WARNINGS** — 0 CRITICAL, 3 WARNING, 5 SUGGESTION.

## Completeness

| Dimension | Result |
|---|---|
| Tasks | 31/31 `[x]`, 0 unchecked; each has evidence in `apply-progress.md` (1A/1B 13, 2 8, 3 4, 4 6) |
| TDD evidence | RED/GREEN table for every cluster. Only 2.8 (e2e) declares its RED as NOT observed (cost of a second `next build`); GREEN observed (Playwright 7 passed) |
| Frozen ledger | 0 severe; 10 `info`, all `fixed` with commit refs (`768cbcc`, `19089b6`, `d436551`, `7905dd6`, `a58ae20`) |
| git status | clean except `openspec/metrics/sdd-cycle-times.jsonl` (before this report file) |

## Runtime evidence produced by this verification

| Command (cwd) | Result |
|---|---|
| `uv run ruff check .` (apps/backend) | rc=0, All checks passed |
| `uv run ruff format --check .` | rc=0, 447 files already formatted |
| `uv run mypy src` | rc=0, no issues in 202 files |
| `uv run lint-imports` | rc=0, 3 kept, 0 broken |
| `npm run lint` (apps/frontend) | rc=0, no warnings/errors |
| `npm run typecheck` | rc=0 |
| `task ci:validate` (root) | non-zero ONLY from `check-spec-citations.py`: 3 new names on 4 lines (`api-endpoints/spec.md:189`, `frontend-app-shell/spec.md:643` and `:668`, `source-duplicate-detection/spec.md:143`). CI yaml OK; `metrics health --strict` OK |
| `KB_REQUIRE_INTEGRATION=1 uv run pytest` over `test_admin_grants_backfill_migration.py`, `test_sources_routes_require_admin_subject.py`, `test_sources_admin_subject_gate.py`, `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities`, `test_admin_can_query_an_area_created_by_post_areas` (`-m "not memory" --no-cov -v`) | rc=0, **21 passed**, 0 skipped (Docker 28.1.1) |
| Same env, `-k` subset of areas write surface plus migration plus gate | rc=0, 35 passed, 37 deselected, 0 skipped |
| `npx vitest run` admin-screens-subject-gate, no-app-shell-page-gutter, CollectionSelector, AdminSubjectGate, UserMenuClient, app-layout plus 6 transversal guards (cwd `C:/.../apps/frontend`; the `RUN` line confirms uppercase `C:`) | rc=0, **12 files / 95 tests passed**, 12 distinct files reported |

Full suites NOT re-run (per brief): backend 2831 passed + 1 deliberate skip; frontend 175/175 files, 1719 passed + 2 skip, statements 92.19% / branches 86.34%. Mutation: 70 runs, 1 survivor (GU2) killed by `7c4f373`; the killer test ran green here.

## Spec compliance (verifier index)

Index built over `apps/backend/tests` and `apps/frontend/tests` with `def test_*`, `it`, `test`, `it.each`, `test.each` and the `.skip`/`.fixme`/`.only` forms. Every backticked verifier name in the 9 deltas: **96 resolve** (api-endpoints 28, frontend-app-shell 29, level-access-grants 12, sources-management 8, chat-query 7, frontend-e2e 4, source-duplicate-detection 3, areas-folders-levels 3, drive-sync-event-log 2). The unresolved names are either "renamed from" / "replaces" references to retired tests (intended), or the items under WARNING/SUGGESTION below. No ADDED/MODIFIED requirement written by this change lacks a verifier, except W2 (inherited).

## User decisions

| Decision | Evidence |
|---|---|
| (a) Admin gets 3 sensitivities on a new area and on every existing one | `areas.py` `_INSERT_ADMIN_GRANT_SQL` loop; migration `e4f5a6b7c8d9`; `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities` and the 7 `test_admin_grants_backfill_*` / guard tests green here, run as a NOSUPERUSER NOBYPASSRLS owner |
| (b) only the Admin sees and uses the 5 admin screens | Menu: `UserMenuClient.tsx` `isAdminSubject(claims) &&`. Route: `AdminSubjectGate` in exactly the 8 pages (grep). Backend: sources and drive-sync via `require_admin_subject()` (6 routes, structural guard green); areas/users/roles via `require_org()`, whose `authorize_org` rejects every non-Admin subject |
| (c) only the Admin uploads; everyone else only chats | `useIsAdminSubject()` in `sources/page.tsx:129` and `CreateSourceForm.tsx:276`; upload route Admin-only; e2e `viewer_puede_preguntar_y_ver_respuesta` as positive control |
| (d) Sources shows every Admin collection | Follows from (a): `GET /collections` returns the resolved set; the seed test asserts the new area in the Admin's `GET /collections` |
| (e) scrollbar at the window edge | `layout.tsx:59-63`: container `pt-4` with no side padding, `<main className="flex-1 overflow-y-auto px-6">`; `app-layout` tests green |
| (f) no duplicated `p-8` | no `p-8` left in the 6 root organisms; `no-app-shell-page-gutter` (derivation through the gate, exact anchor) green |
| (g) selector with placeholder | `CollectionSelector.tsx`: `hasSelection`, disabled empty option, `onChange` guard; `CollectionSelector` tests green |

## Issues

### CRITICAL

None.

### WARNING

- **W1 — The "Para el archive" list is incomplete and partly mis-scoped.** Every live-spec line was mapped to its owning requirement:
  - `frontend-e2e/spec.md:240,264`, `sources-management/spec.md:671` and `frontend-app-shell/spec.md:736` are INSIDE MODIFIED/RENAMED blocks (`flujo-oidc-completo-analyst`, `rbac-viewer-no-ve-control-alta-source`, `alta-de-fuente-gateada-por-permiso-nombrado`, and the old slug of the RENAMED block). The block merge replaces them: no manual edit, only a post-merge grep.
  - Missing, OUTSIDE any block: `sources-management/spec.md:153` (same "Nota de testing" as `:148`: "E2E: flujo de analyst completo (login, /sources, ... submit)", now false). `api-endpoints/spec.md:516-522` (`coleccion-invisible-retorna-403`): GIVEN "JWT con rol analyst", while its verifier `test_post_sources_invisible_project_returns_403` now uses an Admin (the RELIABILITY-001 fix), so the scenario no longer describes what its verifier asserts.
  - The `tasks.md` item for `no-app-shell-page-gutter.test.ts:13` is already done (slug updated in the test file).
- **W2 — A MODIFIED block carries a verifier that does not exist.** `specs/frontend-e2e/spec.md:100` (scenario "viewer no ve el boton de alta de source en la UI") cites `viewer_no_ve_control_alta_source`. That test was removed earlier (`tests/e2e/viewer-flow.spec.ts:13` says so). Inherited from live `frontend-e2e/spec.md:255`, but the delta re-asserts it, and the citation checker ignores names without the `test_` prefix.
- **W3 — The brief contradicts the tree on item 5.** The brief attributes the list to `tasks.md` §"Para el archive". The Playwright entries and `:736` come from `apply-progress.md` (cluster 2 finding 3, cluster 3), not from tasks.md.

### SUGGESTION

- S1 — Stale line citations at `api-endpoints/spec.md:625,633`: `sources.py:1184` and `:1196`, `rbac.py:137`, now at `:1204`, `:1216` and `:141`. Already stale at the merge-base.
- S2 — The `api-endpoints` `dependency-require-action` examples use `require("gestionar_fuentes_propias")`, but `require()` now has zero production callers and the key is reserved with no effect.
- S3 — `sources-management/spec.md:1363` ("con permiso de alta concedido") and `chat-query/spec.md:1887-1891` ("un usuario sin proyecto activo navega a /sources") do not name the Admin subject.
- S4 — "comparte propiedad con" names tests that never existed: `test_create_area_creates_three_folders_and_three_levels` and `test_duplicate_area_name_rejected_without_partial_rows` (live specs, copied into the `api-endpoints` delta at :302 and :325 and the `areas-folders-levels` delta at :52 and :71).
- S5 — The `frontend-e2e` delta preamble says `loginAs` only knows analyst and viewer. That is false (the `org_admin` fixture already existed). It is explanatory prose and does not merge.

## Design coherence

D8 (migration by ids, FORCE restored), D10 (gate with three states), D11 (runbook, delivered post-4R) and D12 A/B/C match the code. Declared deviations: 7 derived roots instead of 6 (`ProjectAssistantPanel`, not an offender); `row_security` guard added; `NO FORCE` required (design corrected).

## Next

`sdd-archive`, applying W1 and W2 by hand and re-grepping line citations after the merge.
