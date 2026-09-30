# Apply progress: lote-chico-rutas-y-errores

**Mode**: Strict TDD. **Status**: 7/7 tasks complete (U1-U6 + docs). Branch
`fix/lote-chico-rutas-y-errores` from `dev` `e174974`.

## Commits

| Commit | Unit |
|---|---|
| `c2b2304` | U6 e2e tsconfig + `typecheck:e2e` in CI |
| `c4100e5` | U1 UUID path params + `Literal` sensitivity |
| `652c18a` | U2 + U3 (shared hunks in `areas.py` and `test_areas_router.py`) |
| `28bfc15` | U5 drive-link-rejected contract, backend + frontend |
| `4fd2103` | U4 drive-sync log loading/error state |

## TDD Cycle Evidence

| Unit | RED (observed) | GREEN | Mutation |
|---|---|---|---|
| U6 | `tsc -p tests/e2e/tsconfig.json` rc=2, TS2307 `@/types/api` | rc=0 | n/a (config) |
| U1 | 36 malformed cases + structural guard failed (500s); 403 cases passed (characterization) | unit 60 passed; integration write surfaces 72 passed; area deletion 20 passed | `get_level_config(area_id: str)` -> 4 failed (guard + 3 ids) |
| U2 | unit 3 failed (500); integration 4 races failed with 500 after the lock wait was observed | unit 79, integration `test_area_deletion.py` 25 passed | drop constraint filter -> 7 failed; drop `subject_level` name -> 1 failed |
| U3 | unit 3 failed; integration race answered 409 | same runs | 23503 folded into 409 -> 2 failed; 23505 no longer 409 -> 1 failed |
| U5 BE | handler test 5 failed; integration 5 + the 503 test failed | unit 109, integration `test_areas_write_surface.py` 57 passed | swap not_found/access_denied -> 2 failed; not_found out of 422 set -> 1 failed |
| U5 FE | mapping file failed to import; both modal tests failed | 4 files / 42 tests | drop `type` check -> 1 failed; swap two messages -> 3 failed |
| U4 | 5 failed (table x2, section, page x2) | 3 files / 77 tests | drop loading branch -> 3 failed; page never passes `loading` -> 1 failed |

Every mutation: backup right before, exact-match replace asserted, hash changed, file restored and
hash re-verified equal. Exit codes read from the runner itself; the vitest runs counted files.

## Work Unit Evidence

| Unit | Focused command and result | Runtime harness | Rollback boundary |
|---|---|---|---|
| U1 | `BE tests/unit/test_areas_router.py` 60 passed; `BE tests/unit/test_destructive_route_authorization.py tests/unit/test_require_dependency.py tests/unit/test_rfc7807_handlers.py` 74 passed | integration `test_areas_write_surface.py test_roles_permissions_write_surface.py` 72 passed, `test_area_deletion.py` 20 passed | commit `c4100e5` |
| U2/U3 | unit 79 passed | real Postgres races, `pg_stat_activity` Lock wait observed from AUTOCOMMIT: `test_area_deletion.py` 25 passed; write surfaces 72 passed | commit `652c18a` |
| U5 | unit 109 passed; FE 4 files / 42 | integration `test_areas_write_surface.py` 57 passed (real app + handlers) | commit `28bfc15` |
| U4 | FE 3 files / 77 | N/A: presentation only, no network boundary beyond the mocked `apiClient` | commit `4fd2103` |
| U6 | `npm run typecheck:e2e` rc=0 | N/A: typecheck is the harness | commit `c2b2304` |

Final focused FE run incl. cross-cutting guards (`token-ledger`, `text-field`, `token-contrast`,
`no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`): 14 files /
171 tests, all reported. Gates: `ruff check`, `ruff format --check`, `mypy src` (208 files),
`lint-imports` (3 kept), `npm run typecheck`, `npm run lint`, `npm run typecheck:e2e`, all green.

## Deviations and findings

1. **`sensitivity` also as `Literal` in the two content-access PUTs** (`roles_permissions.py`), not only
   in `put_folder_link`: `_sensitivity_from_path` documented that it matches the link route, and
   keeping it as `HTTPException(422)` would have left their 422 masked as "HTTP Error".
2. **`EditFolderModal` also uses the mapping**: it calls the same PUT. `driveLinkErrorMessage` takes
   an optional `fallback`, so the edit modal keeps its own generic copy.
3. **Mapping extended beyond the codes**: a 409 (`ux_collections_drive_folder`) gets its own copy
   ("ya está vinculada a otra carpeta"), and a timeout says it could not confirm instead of claiming
   failure. The `code` is honored only under the `drive-link-rejected` `type`.
4. **Error-state row**: the table renders `drive-sync-events-error-row` ("No se pudieron cargar los
   eventos."), without `role="alert"` because the page already announces it. Rows already present stay
   visible in any status (TanStack keeps data on a failed refetch).
5. **Test harness adjustments, not behavior changes**: the U1 422 test overrides the Drive and queue
   ports (`PUT .../link` resolves them as dependencies before path validation); the page test's
   `dropNotice()` excluded the new loading spinner, which is a second `role="status"`.
6. **U2+U3 share one commit**: they share hunks in `areas.py` and the unit test file, and interactive
   staging is not available.
7. **Admin race needs the seeded grant revoked first**: with it present, `ON CONFLICT DO NOTHING` skips
   the FK check and there is no race; same for platform permissions (one key disabled first).
8. **Pre-existing dangling citations** carried verbatim inside the MODIFIED bodies of the delta:
   `test_delete_subareas_clears_user_reference_without_changing_access`,
   `test_patch_subareas_renames_the_subarea`, `test_post_subareas_creates_subarea_under_area`,
   `test_subarea_crud_does_not_change_resolved_access` (and
   `test_use_drive_sync_events_requests_the_collection_scoped_keyset_page`, declared RETIRED). Not
   introduced here; every test name this change adds resolves.

No contradictions with the resolved design.
