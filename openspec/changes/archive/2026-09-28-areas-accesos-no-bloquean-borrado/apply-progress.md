# Apply progress: areas-accesos-no-bloquean-borrado

Estado: **5/5 unidades hechas** (B1, B2, B3, F1, S1). Docker arriba (`docker version` → 28.1.1).
Backend con `KB_REQUIRE_INTEGRATION=1`, `-m "not memory" --no-cov`, salida a archivo y rc real.
Frontend desde cwd `C:\…\apps\frontend` (mayúscula, verificado en la línea `RUN` de vitest).

## Commits

| Commit | Unidad |
|---|---|
| `46906f1` feat(areas): los accesos de nivel no bloquean el borrado de un area | B1-B3 |
| `c92870a` feat(areas): la confirmacion de borrado avisa que se eliminan los accesos | F1 |
| (este) docs(openspec): deltas y tareas de areas-accesos-no-bloquean-borrado | S1 |

## Rojos observados

| Test | Rojo antes del GREEN |
|---|---|
| `test_area_in_use_priority_lists_the_six_axes_in_spec_order` | la tupla tenía ocho ejes |
| `test_delete_areas_deletes_the_level_grants_of_its_levels_and_those_targeting_it` | 409 `acceso_propio` en vez de 204 |
| `test_area_delete_error_message_falls_back_to_en_uso_for_missing_or_unknown_code` | `acceso_propio` tenía texto propio |
| `test_area_delete_error_message_has_one_text_per_code` | claves de más en `AREA_IN_USE_CODES` |
| `test_delete_area_dialog_warns_that_access_configuration_is_deleted_too` | la confirmación no mencionaba accesos |

`test_delete_areas_with_grants_is_still_blocked_by_a_remaining_axis_and_keeps_them` pasó ya antes
del cambio, y es correcto: `usuario_asignado` era prioridad 1 también antes. Es un guard de
regresión (los accesos no se adelantan a un eje que sigue bloqueando y un rechazo no borra
ninguno), no un test de la conducta nueva.

## Mutación (guard de borrado, obligatoria)

Harness: backup con `copyfile` + sha256 antes, `assert count == 1` sobre el patrón (atrapó un
primer M1 que matcheaba dos veces porque `platform_permission_grants` comparte la subconsulta),
revertir con `copyfile` y verificar el hash igual al original. Todos murieron por **aserción**, no
por colección ni sintaxis.

| Mutante | Test que lo mata | Resultado |
|---|---|---|
| M1 el borrado por sujeto alcanza Niveles de **cualquier** Área (`subject_level_id IN (SELECT id FROM area_levels)`) | `…deletes_the_level_grants…` | muere: "the delete reached a grant that belongs to another Area" |
| M2 falta borrar los grants como sujeto | `…deletes_the_level_grants…` | muere: 409 (`en_uso` por FK) en vez de 204 |
| M3 el borrado por destino se limita al Admin (`AND subject_kind = 'admin'`) | `…deletes_the_level_grants…` | muere: 409 en vez de 204 |
| M4 falta el borrado por destino | `…deletes_the_level_grants…` y `test_delete_areas_without_use_returns_204` | muere en los dos (2 failed) |
| M5 se quita `carpeta_drive` de la prioridad | `test_delete_areas_blocked_by_a_linked_drive_folder` | muere: 204 en vez de 409 `carpeta_drive` |

## Conteos

- Backend dirigido (6 archivos: `test_area_deletion.py` unit e integración, `test_rfc7807_handlers.py`,
  `test_areas_router.py`, `test_destructive_route_authorization.py`, `test_areas_write_surface.py`):
  **122 passed**, 0 skipped, rc=0.
- Frontend dirigido con los 7 guards transversales (`token-ledger token-contrast text-field
  no-light-mode-tokens no-viewport-height-in-app-shell-pages no-app-shell-page-gutter
  native-control-themed-background`) más `areaDeleteErrors`, `DeleteAreaDialog`, `AreaDetail`,
  `useDeleteArea`, `AreasList`: **13 archivos / 104 tests passed**, rc=0.
- Gates: `ruff check` 0, `ruff format --check` 0 (454 archivos), `mypy src` 0 (204 archivos),
  `lint-imports` 3 kept / 0 broken, `npm run lint` 0, `npm run typecheck` 0, `task ci:validate` 0
  (citas: ninguna nueva sin resolver).
- Suites completas: **no corridas** (las corre el orquestador).

## Contradicciones y notas

- `_DELETE_LEVEL_ACCESS_TARGETING_AREA_SQL` ya cubría las filas de Niveles de otras Áreas y las del
  Admin (no filtra por `subject_kind`), como pedía verificar el brief. Lo nuevo es sólo el borrado
  por sujeto; M3 prueba que la cobertura por destino es necesaria.
- Sin M2, la falta del borrado por sujeto no termina en 500 sino en 409 `en_uso`: la red de
  seguridad por FK lo traduce. El brief decía "500 por FK o fila huérfana"; el efecto real es un
  rechazo que el usuario no puede resolver.
- El spec vivo `api-endpoints` sigue citando los tres tests de bloqueo retirados hasta que se
  archive este delta; el gate de citas no lo reporta porque esas citas comparten línea con otras
  (limitación conocida del checker: matchea por línea).

## Evidencia final (verify, 2026-09-28)

- Pipeline de GitLab #10486 sobre `211f789`: verde en `lint:backend`, `lint:frontend`,
  `lint:spec-citations`, `test:backend`, `test:backend:memory`, `test:frontend`, `test:e2e`,
  `build:api`, `build:frontend`, `plan:dev`.
- Suite local completa: unit 2079 passed; frontend 184/184 archivos, 1804 passed + 2 skip;
  Playwright 21 passed; memory 16 passed; `task ci:validate` rc 0. Integración local: 30 errores
  de entorno (OpenSearch sin responder en 90 s bajo carga; `alembic upgrade` cortado sin salida en
  `test_personal_projects_migration.py`); el cambio no toca OpenSearch ni migraciones y en CI pasa.
- 4R (`medium`): 0 severos, 1 `info` preexistente (`reviews/ledger.md`, RESILIENCE-001).
- Veredicto de verify: PASS WITH WARNINGS (`verify-report.md`).
