# Tasks: lote-chico-rutas-y-errores

Lane **Chico**: no migration, no new capability, no auth/RLS change. Resolved design: Engram
`sdd/lote-chico-rutas-y-errores/explore` (#2909). Strict TDD: every unit RED -> GREEN -> mutation.

Commands: `BE` = `uv run pytest --no-cov -q -p no:randomly` from `apps/backend` (integration with
`KB_REQUIRE_INTEGRATION=1`, Docker verified with `docker version`); `FE` = `npx vitest run` from
`C:/.../apps/frontend` (uppercase drive).

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~1,550 added / 230 removed (tests ~60%) |
| 400-line budget risk | Medium |
| Chained PRs recommended | No |
| Delivery strategy | single-pr (one commit per unit) |

Decision needed before apply: No
Chained PRs recommended: No
400-line budget risk: Medium

## Units

- [x] U1 `uuid.UUID` path params in `areas.py` (7 routes) and `roles_permissions.py` (4 routes);
  `sensitivity` as `MatrixSensitivityCode = Literal["P","R","C"]`; `str()` into SQL and echoed ids;
  `delete_area` docstring and the spec's declared debt updated.
  Tests: `test_area_routes_malformed_id_returns_422_without_touching_the_database` (12 routes x 3 ids),
  `test_area_routes_malformed_id_without_permission_returns_403`,
  `test_no_area_or_roles_route_types_an_id_path_param_as_str`,
  `test_matrix_sensitivity_code_matches_the_matrix_map`; both invalid-sensitivity integration tests
  assert the detail names `sensitivity`. Commit `c4100e5`.
- [x] U2 PUT content-access (Level, Admin) and platform-permissions racing `DELETE /areas` -> 404 by
  SQLSTATE + constraint allowlist, else re-raise; `try` outside `session.begin()`; helpers moved to
  `infrastructure/persistence/postgres/integrity_errors.py` (api -> infrastructure is allowed by the
  layers contract). Tests: integration race tests (`target`/`subject`, admin, platform) in
  `test_area_deletion.py`; unit `test_put_grant_maps_a_vanished_reference_to_404`,
  `test_put_content_access_reraises_a_non_foreign_key_integrity_error`. Commit `652c18a`.
- [x] U3 `create_subarea`: 23505 -> 409, 23503 on `subareas_area_id_org_id_fkey` -> 404, else re-raise.
  Tests: integration `test_create_subarea_racing_an_area_delete_returns_404_not_409`; unit
  `test_create_subarea_duplicate_name_is_409`, `test_create_subarea_racing_an_area_delete_is_404_not_409`,
  `test_create_subarea_reraises_any_other_integrity_error`. Commit `652c18a` (shared hunks with U2).
- [x] U4 drive-sync log `status: "loading" | "error" | "ready"` on `DriveSyncEventsTableSection` and
  `DriveSyncEventsTable`; loading row with `Spinner` + "Cargando…", error row with no empty claim; page
  derives it from `query.isLoading`/`isError`; no `placeholderData`. Commit `4fd2103`.
- [x] U5 `DriveLinkRejectedError(code)` + dedicated handler (no change to `_http_exception_handler`),
  `type` `https://mobeats.io/problems/drive-link-rejected`, closed `code`, 422/503 from
  `CLIENT_FIXABLE_CODES`, fixed detail; frontend `lib/areas/driveLinkErrors.ts` used by
  `LinkFolderModal` and `EditFolderModal`. Commit `28bfc15`.
- [x] U6 `tests/e2e/tsconfig.json` without `baseUrl`; npm `typecheck:e2e`; called from `lint:frontend`.
  Only the known TS2307 surfaced. Commit `c2b2304`.
- [x] D Spec deltas (`api-endpoints`, `drive-sync-event-log`), this file and `apply-progress.md`.

## Not done here (orchestrator gates)

- Full backend and frontend suites once, in the gates phase.
