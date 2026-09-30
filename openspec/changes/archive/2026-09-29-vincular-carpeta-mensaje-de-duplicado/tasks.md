# Tasks: vincular-carpeta-mensaje-de-duplicado

**Carril**: Chico (sin migración, sin capability nueva, sin cambio de autorización). **Modo TDD
estricto**: cada unidad con su RED observado por aserción antes del GREEN. Backend `--no-cov`, salida
a archivo, `rc` real, `KB_REQUIRE_INTEGRATION=1`; integración contra Postgres real como
`mobeats_app` bajo RLS. Frontend: vitest sobre archivos concretos desde cwd `C:\` en mayúscula, con el
set de guards transversales.

## Diseño resuelto

- **Backend.** Al capturar la violación de `ux_collections_drive_folder` en `put_folder_link`
  (`api/routers/areas.py`), se abre una transacción nueva (la anterior se revirtió), con el mismo GUC
  de tenant, y se busca la collection de la org con ese `drive_folder_id` y distinta de la destino
  (`_SELECT_DRIVE_FOLDER_OWNER_SQL`, `JOIN areas`). Se lanza `DriveFolderAlreadyLinkedError`
  (`application/services/drive_folder_link.py`), mismo patrón que `AreaInUseError`, con handler
  propio registrado antes del catch-all (`api/error_handlers.py`).
- **Forma del problem.** `DriveFolderAlreadyLinkedProblem(ProblemDetail)` en `api/schemas/areas.py`:
  `type` `https://mobeats.io/problems/drive-folder-already-linked`, `detail` fijo, y los miembros de
  extensión `linked_area_name` / `linked_sensitivity`. `ProblemDetail` sólo tiene `code`, así que se
  sigue el precedente de `DuplicateSourceNameProblem`. Sin fila (carrera), los dos miembros van
  ausentes. La respuesta OpenAPI de la ruta declara el 409 con ese modelo.
- **Sin fuga.** La ruta exige `require_org(vincular_carpetas_drive)`; ese llamante ya ve todas las
  Áreas. El comentario anterior del router decía lo contrario y se corrigió.
- **Frontend.** `lib/areas/folderLinkErrors.ts::folderLinkErrorMessage` (puro, total, mismo idioma
  que `areaDeleteErrors.ts`) mapea por `type`. Lo usa `AreaDetail.tsx::handleLinkFolder`, que es donde
  hoy se fija el texto de los dos modales que comparten `useLinkFolder()`.
- **Spec.** Requirement nuevo `put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada` en
  `api-endpoints`.

## Unidades

- [x] 1. RED integración: vincular la misma carpeta de Drive en dos Áreas y sensibilidades distintas
  y afirmar status, `type`, área y sensibilidad.
- [x] 2. RED HTTP del handler: con lugar y sin lugar (miembros ausentes).
- [x] 3. GREEN backend: excepción, problem, handler, búsqueda post-rollback, OpenAPI 409.
- [x] 4. RED/GREEN frontend: `folderLinkErrors.test.ts` y dos casos en `AreaDetail.test.tsx`.
- [x] 5. Mutación: devolver el Área propia; mapear por `detail`; mapear por `status`.
- [x] 6. Gates: `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`, `npm run lint`,
  `npm run typecheck`, `task ci:validate`.
- [x] 7. Archivar fusionando el delta.

**Deuda declarada:** acción de desvincular una carpeta (no existe; el mensaje no la sugiere).
