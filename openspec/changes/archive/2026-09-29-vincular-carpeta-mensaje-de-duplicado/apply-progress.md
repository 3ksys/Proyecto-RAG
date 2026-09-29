# Apply progress: vincular-carpeta-mensaje-de-duplicado

**Modo**: TDD estricto. **Carril**: Chico. **Rama**: `fix/vincular-carpeta-mensaje-de-duplicado`
(desde `dev`, árbol limpio). **Estado**: 7/7 unidades hechas; archivado el 2026-09-29.

Entorno: `docker version` → server `28.1.1`. Backend desde `apps/backend` con
`KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -q -p no:cacheprovider`, salida redirigida a
archivo (sin pipe) y `rc` real. Integración contra Postgres de testcontainers como `mobeats_app`
bajo RLS. Frontend: `npx vitest run <archivos>` lanzado desde PowerShell con cwd
`C:\Users\...\apps\frontend` (letra de unidad en mayúscula), contando archivos reportados.

## Commits

| Unidad | Commit | Asunto |
|---|---|---|
| Backend (1-3) | `f5427bb` | `fix(areas): el 409 de carpeta de Drive duplicada nombra el area y la sensibilidad donde ya esta vinculada` |
| Frontend (4) | `9d04b46` | `fix(areas): el modal de vincular carpeta explica que la carpeta de Drive ya esta vinculada y donde` |
| Spec y archivo (7) | ver `git log` | `docs(openspec): archivar vincular-carpeta-mensaje-de-duplicado` |

## Evidencia TDD

| Test | RED observado | GREEN |
|---|---|---|
| `test_duplicate_drive_folder_conflict_names_the_area_and_sensitivity_where_it_is_linked` | `assert 'about:blank' == 'https://mobeats.io/problems/drive-folder-already-linked'` — el cuerpo real era `detail: "Conflict."` | `-k link`: 25 passed, rc 0 |
| `test_drive_folder_already_linked_error_maps_to_409_naming_the_area_and_sensitivity` y `..._without_a_place_omits_the_extension_members` | con la excepción ya creada y sin handler: `Expected status 409, got 500` (catch-all) | `test_rfc7807_handlers.py`: 27 passed, rc 0 |
| `folderLinkErrors.test.ts` (5 rojos) y `test_area_detail_link_folder_duplicate_names_where_the_drive_folder_is_linked` | con un stub que devolvía el genérico: `Expected: "Esa carpeta de Drive ya está vinculada a Ventas — …"`; 7 failed / 72 passed | 11 archivos / 89 tests passed, rc 0 |

El primer RED del frontend fue por import no resuelto; se descartó como evidencia y se repitió con un
stub para ver el rojo por aserción.

Adyacentes backend (`test_openapi_contract.py`, `test_query_router_conversation.py`,
`test_verify_drive_link.py`, `test_require_dependency.py`, `test_auth_middleware.py`): 98 passed, rc 0.

Set vitest final (11 archivos, 89 tests): `folderLinkErrors`, `areaDeleteErrors`, `AreaDetail`,
`LinkFolderModal` + guards `token-ledger`, `token-contrast`, `text-field`, `no-light-mode-tokens`,
`no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`,
`native-control-themed-background`.

## Mutación (contra el código commiteado; revertida con `cp` y verificada por hash)

| Mutante | Resultado |
|---|---|
| M1a: la búsqueda devuelve la carpeta PROPIA (`WHERE c.id = :id AND :drive_folder_id IS NOT NULL`) | **Descartado**: murió con 500 (asyncpg no infiere el tipo del parámetro), no por aserción |
| M1b: la búsqueda devuelve la carpeta PROPIA (`WHERE c.id = :id AND c.drive_folder_id IS DISTINCT FROM :drive_folder_id`) | **Muere**: `assert 'Compras' == 'Ventas'` |
| M2: el frontend mapea por `detail` (`includes("already linked")`) | **Muere**: 2 failed (`maps_by_type_not_by_detail` y el caso de `AreaDetail`) / 28 passed |
| M3: el frontend mapea por `status === 409` | **Muere**: 2 failed (`maps_by_type_not_by_status` y `maps_by_type_not_by_detail`, que también trae 409) / 28 passed |

Hashes: `areas.py` `5917619af54ec6aa` antes y después; `folderLinkErrors.ts` `dd98ae808951caba`
antes y después de cada ronda.

## Gates

`ruff check` (archivos tocados) OK · `ruff format --check` OK tras reformatear una línea en blanco de
`error_handlers.py` · `mypy src` sin errores (205 archivos) · `lint-imports` 3 kept / 0 broken ·
`npm run lint` sin warnings · `npm run typecheck` rc 0 · `task ci:validate` rc 0
(`check-spec-citations`: 45 no resueltas, ninguna nueva; las 8 citas del requirement nuevo resuelven).

## Desviaciones del brief

- El texto de error NO se fija en `useLinkFolder.ts` ni en `LinkFolderModal.tsx`: lo fija
  `AreaDetail.tsx::handleLinkFolder`, que envolvía cualquier error en "No se pudo vincular la
  carpeta. Intentá de nuevo." para los dos modales. El mapeo vive en
  `lib/areas/folderLinkErrors.ts` (mismo idioma que `areaDeleteErrors.ts`) y se usa ahí; el hook y el
  modal quedan sin cambios.
- Las etiquetas de sensibilidad se repiten en `folderLinkErrors.ts` en vez de importar `LEVEL_LABELS`
  de `components/atoms/LevelLabel.tsx`: ningún módulo de `lib/` importa de `components/`.
- El comentario anterior del router decía que nombrar la otra carpeta podía exponer un Área que el
  llamante no ve; para `vincular_carpetas_drive` (alcance organización) no se sostiene, y se corrigió.
- El `detail` pierde "Unlink it there first.": no existe la acción de desvincular.
