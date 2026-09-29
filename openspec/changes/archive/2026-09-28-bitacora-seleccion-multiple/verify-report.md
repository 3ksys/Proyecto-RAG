# Verify report — bitacora-seleccion-multiple

**Verdict: PASS WITH WARNINGS — conditioned on a green CI pipeline.** No CRITICAL. The one open
item is the full suite (task 4.2), which has not run yet: the pipeline on `075e33f` stopped at
`lint:spec-citations` before reaching the test jobs. The orchestrator covers it with the pipeline of
the archive branch (`docs/archivar-bitacora-seleccion-multiple`). If that pipeline is not green,
this verdict does not hold.

- Base: `origin/dev` = `075e33f` (the change is already merged); branch
  `docs/archivar-bitacora-seleccion-multiple`, clean tree at start.
- Verification was by reading (code and verifiers against each MODIFIED requirement) plus the
  evidence recorded by apply. No suite was run in this phase, by instruction.

## Evidence

| Check | Result | Source |
|---|---|---|
| Targeted backend tests, post-4R batch | 11 files, **175 passed**, rc 0, no skips (integration as `mobeats_app` under RLS) | `apply-progress.md` §post-4R, "Targeted runs after the batch" |
| Targeted frontend tests, post-4R batch | **9/9 files, 109 tests passed** (includes the transversal guards) | idem |
| Static gates | `ruff check` OK, `ruff format --check` OK, `mypy src` clean, `lint-imports` 3 kept / 0 broken, `npm run lint` clean, `npm run typecheck` rc 0 | idem |
| 4R review, effort `high` | 0 BLOCKER, 0 CRITICAL; 8 `info` rows, all fixed | `reviews/ledger.md` |
| Mutation (mandatory: guard and security boundary) | **41 mutants, 39 killed by assertion, 2 equivalent** (dedup after validating; Admin check before membership), both documented | `apply-progress.md` §Mutación |
| Spec citations | every backticked test name in both deltas resolves in code; the three retired names appear without backticks on purpose | this phase, name index over `apps/` |
| `task ci:validate` (after the merge) | rc 0; `check-spec-citations`: 1460 typed citations, 45 unresolved (baseline), **"OK: ninguna cita nueva sin resolver"** | this phase |
| Full suite | **PENDING** — covered by the archive branch pipeline | task 4.2 |

No review receipt exists: the lineages of this repo never advance past genesis, and the ledger
says so explicitly. None was hand-authored.

## Requirements vs code

### api-endpoints (6 MODIFIED)

| Requirement | Code | Verifiers | Status |
|---|---|---|---|
| `get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset` | bare `GET /drive-sync-events`, `collection_id: list[str]` with `max_length=COLLECTION_IDS_MAX`; `LATERAL` per branch with `ORDER BY occurred_at DESC, seq DESC LIMIT`; scoped route retired | listing integration (merge, never foreign, ties, page 2, file filter, bucket), both `EXPLAIN ANALYZE` tests, `test_more_than_fifty_collection_ids_return_422_and_fifty_are_accepted`, `test_the_authorization_is_decided_before_the_query_is_validated`, `test_the_listing_route_is_bare_get_only_and_the_scoped_route_is_gone` | PASS |
| `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin` | `RbacService.authorize_admin_subject_many`: empty list → `ForbiddenError`, `dict.fromkeys`, `_require_collection_in_set` per id, then `is_admin`; factory reads only the query | `test_require_admin_subject_many.py` (7 tests), `test_the_guard_reports_a_drive_sync_route_gated_by_the_single_collection_factory` | PASS |
| `require-org-para-endpoints-de-alcance-organizacion` | five factories in `_is_protected` | `test_every_route_carries_an_authorization_decision`, `test_every_multi_collection_route_requires_a_collection_id_list` | PASS |
| `el-listado-de-fuentes-expone-estado-de-sync-y-ruta-relativa` | anti-trigger sweep over every sync path | `test_openapi_exposes_no_manual_sync_trigger_endpoint` | PASS |
| `la-bitacora-publica-el-nombre-de-cada-archivo`, `la-bitacora-publica-la-frecuencia-del-sincronizador` | route text only | unchanged verifiers | PASS |

### drive-sync-event-log (6 MODIFIED)

| Requirement | Code | Status |
|---|---|---|
| `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo` | `collectionNames` per row; "Última corrida" shows date and `run_id`, and "N eventos en esta página" only for a single resolved collection (`countsEventsOfTheRun`) | PASS |
| `la-pantalla-dice-cada-cuanto-corre-el-sincronizador` | hidden for an empty or over-cap selection | PASS |
| `la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna` | `driveSyncLogSelectionStore`, own `sessionStorage` key, default `"all"`; the page does not import `collectionStore` | PASS |
| `ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion` | hook `enabled` with `0 < n ≤ 50`; ids sorted for URL and key; no `placeholderData` | PASS |
| `en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada` | unlinked or unknown ids are dropped from the request with a `role="status"` notice, in two variants | PASS |
| `la-pantalla-sigue-cumpliendo-los-guards-transversales-con-los-controles-nuevos` | `CollectionMultiSelector` replaces the `<select>` | PASS |

### User decisions (P1-P4)

| Decision | Evidence | Status |
|---|---|---|
| P1: default "Todas" = resolved ∩ linked | store default `"all"`; `test_drive_sync_log_defaults_to_all_linked_collections` | PASS |
| P2: own selection, never touches `activeCollectionId` | no `collectionStore` import in the page; `test_drive_sync_log_selection_never_touches_the_chat_active_collection`, `test_drive_sync_log_page_does_not_import_the_chat_collection_store`; mutant "restore `setActiveCollectionId`" killed | PASS |
| P3: unlinked is dropped with a notice; foreign → 403 | two drop-notice tests; `test_a_foreign_collection_id_in_the_list_returns_403_without_events`; mutant "filter instead of refusing" killed | PASS |
| P4: "Última corrida" with several collections shows date and identifier, without "N eventos en esta página" | `page.tsx` run header; RELIABILITY-002 fixed with 4 mutants killed | PASS |

## Warnings

1. **Full suite pending** (task 4.2), as stated above.
2. The docstring of `test_the_guard_recognizes_all_five_authorization_factories` still cites the
   scenario by its old name ("...las cuatro factories..."). The merged spec keeps the old name in a
   `(Previously: ...)` note so it stays greppable; renaming the docstring is a one-line code change
   outside the archive.

## Condición cumplida (2026-09-29)

El pipeline de GitLab **#10508** sobre `988b79a` (merge del archive en `dev`) terminó **verde** en `lint:backend`, `lint:frontend`, `lint:spec-citations`, `test:backend`, `test:backend:memory`, `test:frontend`, `test:e2e`, `build:api`, `build:frontend` y `plan:dev`. Con eso la suite completa (tarea 4.2) queda cubierta y el veredicto **PASS WITH WARNINGS** deja de estar condicionado.
