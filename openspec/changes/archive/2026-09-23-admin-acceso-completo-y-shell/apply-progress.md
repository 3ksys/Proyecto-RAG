# Apply progress: admin-acceso-completo-y-shell

**Modo**: Strict TDD. **Clústeres hechos**: 1A y 1B (backend, 13/13), 2 (frontend, 8/8), 3 (shell, 4/4) y 4 (gates y mutación, 6/6). **Pendiente**: nada (sigue verify/archive).
Docker verificado con `docker version` (server 28.1.1) antes de empezar. Todas las corridas desde
`apps/backend`, con `KB_REQUIRE_INTEGRATION=1`, `-m "not memory" --no-cov`, salida redirigida a
archivo (sin pipe) y exit code leído del proceso. Ningún archivo de techos de memoria en las
corridas.

## Commits

| Commit | Unidad | Subject |
|---|---|---|
| `74462c1` | 1A.1–1A.5 | `feat(migraciones): completar los grants del Admin en las áreas existentes` |
| `6025657` | 1A.6–1A.8 | `fix(areas): POST /areas siembra los grants del Admin en las tres sensibilidades` |
| `92c9029` | 1B.1–1B.4 | `fix(fuentes): la superficie de fuentes y la bitácora exigen el sujeto Admin` |
| `76818cd` | 1B.5 | `docs(rbac): los docstrings nombran seis rutas de sujeto Admin` |

1B.4 va en el commit de 1B.3 y no en uno propio: los tests existentes que cambian de sujeto se
ponen rojos con el cambio de dependencia, así que separarlos dejaba un commit rojo.

## TDD Cycle Evidence

| Tarea | RED (observado) | GREEN | REFACTOR |
|---|---|---|---|
| 1A.1 | N/A: mover un fixture no es conducta nueva | `test_reset_dev_wipe.py` 16 passed tras el movimiento | — |
| 1A.2–1A.4 | 7 tests: 5 ERROR (`Can't locate revision 'e4f5a6b7c8d9'` en el fixture `completed`) + 2 FAILED (`FileNotFoundError` del módulo) | 7 passed | — |
| 1A.5 | (mismo RED) | migración escrita; 7 passed | — |
| 1A.6 | 3 FAILED por aserción (`assert [] == [...3 sensibilidades]`) | 53 passed (archivo entero) | — |
| 1A.7 | (mismo RED) | loop en `create_area` | — |
| 1A.8 | Observado revirtiendo `areas.py` a HEAD por `cp` (hash verificado igual antes/después): 3 FAILED — `/query` 403, `assert 0 == 3` ×2 | 101 passed (set 1A) | `ruff format` de 3 archivos, sin `type: ignore` involucrado |
| 1B.1–1B.2 | 8 FAILED: 5 rutas dan 201/200 a un Miembro, el Admin recibe 403 en la subida, bucket 200, guard estructural rojo; 3 passed (DELETE ya era Admin, Admin fuera del conjunto ya era 403, control de no-vacuidad) | 11 passed | — |
| 1B.3 | (mismo RED) | dependencias cambiadas | — |
| 1B.4 | Barrido sobre todo archivo que toca las seis rutas: 16 unit + 48 integración rojos | 253 passed (set 1B final) | — |
| 1B.5 | N/A: solo docstrings | gates estáticos verdes | — |

## Work Unit Evidence

| Unidad | Comando dirigido | Resultado exacto | Runtime | Rollback |
|---|---|---|---|---|
| 1A | `uv run pytest tests/integration/test_admin_grants_backfill_migration.py tests/integration/test_areas_write_surface.py tests/integration/test_query_endpoint.py tests/integration/test_access_matrix_seed.py tests/integration/test_roles_permissions_write_surface.py -m "not memory" --no-cov` | **101 passed**, 0 skipped, rc=0 | Migración corrida por `alembic` (subproceso) como `kb_reset_rls_owner` NOSUPERUSER NOBYPASSRLS, afirmado por `pg_roles` dentro del fixture; `upgrade`, segunda corrida y `downgrade` + `upgrade head` | `alembic downgrade -1` borra solo los ids uuid5 del namespace propio (probado); revertir `6025657` saca el loop |
| 1A (cadena) | `tests/integration/test_drive_sync_event_log_rls.py` | **13 passed** | `downgrade`/`upgrade` reales | — |
| 1A (cadena) | `test_drive_sync_rls test_mvp1_access_model test_collections_rename_downgrade_guard test_conversations_migration test_personal_projects_migration test_vector_persistence` | **72 passed** | bajan a través de la revisión nueva | — |
| 1A (unit) | `test_alembic_single_head test_conversation_scope test_destructive_route_authorization test_postgres_endpoint_support` | **47 passed** | — | — |
| 1B | `uv run pytest tests/integration/test_sources_admin_subject_gate.py tests/unit/test_sources_routes_require_admin_subject.py tests/unit/test_destructive_route_authorization.py tests/integration/test_api_endpoints.py tests/integration/test_upload_source_endpoint.py tests/integration/test_drive_sync_events_api.py tests/unit/test_require_dependency.py tests/unit/test_rbac_service.py tests/unit/test_list_sources_endpoint.py tests/unit/test_formats_endpoint.py tests/unit/test_drive_sync_events_endpoint.py tests/unit/test_upload_bounded_read.py tests/integration/test_openapi_contract.py tests/integration/test_drive_sync_status_endpoint.py tests/integration/test_b3_e2e.py tests/integration/test_reingestion.py tests/integration/test_ingest_delete_race.py tests/integration/test_delete_source_endpoint.py -m "not memory" --no-cov` | **253 passed**, 0 skipped, rc=0 | httpx (`TestClient`) contra la app con un Miembro con los 5 permisos y un Admin, Postgres real | Revertir `92c9029` (dependencias + tests) y `76818cd`; sin datos |

Gates estáticos, verbatim de `.gitlab/ci/lint.yml` (`lint:backend`), al cierre: `ruff check .` →
All checks passed; `ruff format --check .` → 447 files already formatted; `mypy src` → no issues
in 202 files; `lint-imports` → 3 kept, 0 broken.

## Decisiones y desvíos

- **1A.1**: `rls_owner_url` pasó a `tests/integration/conftest.py` (no existía el archivo). No
  altera a otros módulos: `postgres_endpoint` reusa el servidor pero cada módulo recibe **su
  propia base** clonada del template; el `ALTER TABLE ... OWNER` corre en la base del módulo que
  pide el fixture. Solo el rol es cluster-wide, con `IF NOT EXISTS`.
- **Guarda extra en la migración**: `_insert_missing` y `_assert_no_missing` exigen
  `current_setting('row_security') = 'off'` y levantan si no. Sin eso, el mutante "borrar el
  `row_security = off`" sobrevive (el `NO FORCE` solo ya da visibilidad al dueño) y el test de 1A.4
  no podía pasar tal como lo pide el diseño.
- **`_without_rls` sin `try/finally`**: un `finally` que ejecute SQL sobre una transacción abortada
  taparía el error original; el rollback de la transacción única de Alembic ya restaura `FORCE`.
- **Resolver de contenido real para el Admin**: `tests/support/admin_subject.py` resuelve el
  `AccessProfile` con `PostgresIdentityAdapter._access_profile` sobre una fila `users` Admin real,
  reemplazando solo `admin_permissions`. Sin eso `GET /collections` y `/query` no pueden ver las
  filas sembradas (los resolvers existentes arman el perfil a mano con `collection_ids` vacío).
- **Tests que la tarea no listaba y hubo que tocar**: `test_drive_sync_event_log_rls.py` (fijaba
  `head == d3e4f5a6b7c8`; ahora baja a su revisión antes de fijarla), `test_b3_e2e.py`,
  `test_drive_sync_status_endpoint.py`, `test_ingest_delete_race.py`, `test_reingestion.py`,
  `test_list_sources_endpoint.py`, `test_formats_endpoint.py`, `test_drive_sync_events_endpoint.py`,
  `test_upload_bounded_read.py`.
- **Renombres en unit** (no citados por ningún spec, verificado con grep):
  `test_get_sources_viewer_returns_200` → `test_get_sources_admin_subject_returns_200`,
  `test_get_sources_analyst_returns_200` → `test_get_sources_member_with_every_platform_permission_returns_403`,
  `test_get_formats_viewer_returns_200` → `test_get_formats_non_admin_subject_returns_403`. Los dos
  de `list_sources` pasaron a `RbacService` real: con el RBAC mockeado no podían fallar.
- `test_destructive_route_authorization.py`: sin cambios; el `DELETE` de fuentes ya era sujeto Admin.

## Contradicciones y hallazgos para el orquestador

1. **`lint:spec-citations` queda rojo hasta el archive.** `scripts/check-spec-citations.py` reporta
   2 citas nuevas sin resolver: `openspec/specs/api-endpoints/spec.md:189`
   (`test_post_sources_analyst_returns_201`) y `openspec/specs/source-duplicate-detection/spec.md:143`
   (`test_a_member_with_gestionar_fuentes_propias_overwrites_but_cannot_delete`). Los renombres los
   exigen los deltas, pero los specs vivos recién cambian al archivar. No lo resolví: o se archiva
   antes del push, o se tocan esas dos líneas ahora. (Aparte, preexistente: 3 citas del baseline ya
   resuelven.)
2. **`require()` quedó sin NINGÚN llamador de producción**, no solo con permiso nombrado como dice
   V6: `grep "Depends(require("` sobre `api/` da cero. Documentado en el docstring del módulo.
3. **Las docstrings de `test_api_endpoints.py` afirman "body validation runs before RBAC"** y es
   falso: los tests de 422 con un Miembro pasaron a 403. El delta tenía razón. Corregí las de los
   tests que tocaba; quedan otras copias viejas de esa frase.
4. `test_post_areas_creates_area_with_three_folders_and_three_levels` no contaba filas de
   `level_area_access`; 1A.8 decía "filtrar por sujeto Nivel". Agregué los dos conteos por sujeto
   (0 de Nivel, 3 de Admin), que es lo que pide el scenario.
5. Cita preexistente rancia, no la toqué: `tests/unit/observability/test_logging_bootstrap.py:196`
   cita `sources.py:510` como `logger.info`, pero ahí ya había otra cosa en la base del cambio.

## Lo que el clúster 2 necesita saber

- El backend ya rechaza con 403 a todo no-Admin en las seis rutas, incluidos `/formats` y la
  bitácora con o sin `unattributed`. Para un Miembro, toda pantalla de fuentes o bitácora que
  todavía pida datos recibe 403 (hoy lo tapa el frontend viejo).
- Los e2e con mock backend no se ven afectados por el backend; el fixture de sujeto Admin del
  mock de `/me` sigue siendo trabajo de 2.8.
- Mutación (clúster 4): la migración quedó separada en `_without_rls`, `_insert_missing`,
  `_assert_no_missing` + `_require_rls_guard`; el guard estructural expone `find_offenders` y
  `surface_routes` para mutar el filtro.

---

# Clúster 2 — Gate de las cinco pantallas, menú, "Nueva fuente" y e2e

Corridas desde `apps/frontend`, `npx vitest run ...` con salida redirigida a archivo (sin pipe),
cwd con letra de unidad en mayúscula (`C:/...`, verificado con `pwd -W`), y **conteo de archivos
que reportaron tests** además del exit code. Suite completa del frontend NO corrida (va en 4.2).

## Commits

| Commit | Unidad | Subject |
|---|---|---|
| `f0c4716` | 2.1 | `feat(frontend): AdminSubjectGate y AccessDeniedNotice` |
| `0e64245` | 2.2–2.5 | `feat(frontend): sólo el Admin ve las cinco pantallas de administración` |
| `3c26a29` | 2.6 | `fix(menu): Gestión de fuentes y Sincronización sólo para el Admin` |
| `535792f` | 2.7 | `feat(fuentes): el Admin es el único que sube a mano` |
| `8cd5177` | 2.8 | `test(e2e): los no-Admin ya no recorren /sources` |

## TDD Cycle Evidence

| Tarea | RED (observado) | GREEN | REFACTOR |
|---|---|---|---|
| 2.1 | Primero `Failed to resolve import` (error de colección, no cuenta); con stubs mínimos (gate que siempre renderiza `children`, aviso `null`): **3 failed / 1 passed** por aserción. El caso Admin pasa contra el stub, como corresponde | 4 passed | Docstring del gate con la verificación de `onSuccess` (ver decisiones) |
| 2.2 | 1 failed: 18 ofensas (8 páginas sin import ni JSX del gate, 2 con `canDo(`) | verde al cerrar 2.5 | — |
| 2.3 | `sources-page`: 2 failed / 20 passed; `drive-sync-log-page`: 1 failed / 25 passed (`Unable to find role "alert"`) | 48 passed (los dos archivos) | — |
| 2.4 | `areas-pages` 2 failed (it.each ×2), `roles-permissions-page` 1 failed; los controles positivos Admin pasan desde el principio (instrumento real). Los dos `test_role_*_detail_page_shows_access_denied_to_a_non_admin_subject` **pasan contra el código viejo**: el gate `canDo(configurar_roles_y_permisos)` es equivalente al de sujeto en todo estado real (lo que afirma el delta); su RED es el de 2.2 (`canDo(`) | 10 passed (4 archivos) | — |
| 2.5 | `users-page`: 1 failed / 23 passed | 25 passed (+ guard 2.2 verde) | — |
| 2.6 | `UserMenuClient`: 1 failed / 29 passed (`hides_sources_and_sync_entries_for_a_member`). `order_is_stable` con Admin+`configurar` pasa contra el viejo (el viejo mostraba las 5 a todos, así que ese Admin ya veía las tres) | 42 passed (UserMenuClient + AppSidebarClient) | — |
| 2.7 | `CreateSourceForm` + `sources-page`: **58 failed / 35 passed** — con los mocks atados a un sujeto real, el Admin (sin la clave) pierde el form y el botón | 117 passed (4 archivos, incluye `CreateSourceModal`) | Comentario rancio de `sources-page.test.tsx` sobre `useCan` reescrito |
| 2.8 | **NO observado**: observar el rojo exigía un segundo `next build` (~2 min) contra el código previo. Declarado, no inventado | Playwright 7 passed | — |

## Work Unit Evidence

| Unidad | Comando dirigido | Resultado exacto | Runtime | Rollback |
|---|---|---|---|---|
| 2 (set final) | `npx vitest run AdminSubjectGate admin-screens-subject-gate areas-pages users-page roles-permissions sources-page drive-sync-log-page CreateSourceForm CreateSourceModal SourcesFilterBar UserMenuClient AppSidebarClient token-ledger token-contrast text-field no-light-mode-tokens no-viewport-height-in-app-shell-pages no-app-shell-page-gutter native-control-themed-background` | **21 archivos / 272 tests passed**, rc=0; los 21 archivos listados en la salida verbose (incluidos los 7 guards transversales) | jsdom | Revertir `f0c4716`..`535792f`; backend intacto |
| 2.8 | `npx playwright test viewer-flow analyst-flow --reporter=list` (webServer `npm run build && npm run start`, API `http://e2e-mock.invalid`) | **7 passed** (2.0 min), rc=0, incluidos `viewer_en_sources_ve_acceso_denegado_sin_alta` y `admin_ve_control_alta_source` | Chromium real contra el mock | Revertir `8cd5177` |
| e2e typecheck | `tsconfig` temporal (`extends` + `include: tests/e2e/**`), `npx tsc --noEmit -p` | rc=0; `--listFiles` confirma **8 archivos de `tests/e2e`** chequeados. Archivo temporal borrado | — | — |
| gates | `npm run lint` y `npm run typecheck` (verbatim de `.gitlab/ci/lint.yml`, `lint:frontend`) | `No ESLint warnings or errors`; `tsc --noEmit` rc=0 | — | — |

## Decisiones y desvíos

- **El gate lee `claims` con `useAuth()`**, no `useStore(authStore)` directo: necesita el tercer
  estado (`null`) que `useIsAdminSubject()` (booleano) no distingue, y `useAuth` es lo que ya
  mockean los tests de página existentes. Decide con `isAdminSubject(claims)`.
- **Pregunta del repo (async con el componente desmontado)**: verificado en el árbol que todos los
  hooks de mutación que montan las ocho páginas (`useCreateUser`, `useAssignUserSubject`,
  `useCreateArea`, `useCreateSubarea`, `useLinkFolder`, `usePutContentAccess`,
  `usePutLevelPlatformPermissions`, `useAdminPermissions`, `useUploadSource`, `useDeleteSource`)
  tienen `onSuccess`/`onError` de nivel hook que **sólo invalidan query keys**; ningún componente
  llama `useMutation` directo. El gate sólo conmuta cuando cambian los `claims`. En `/sources` y
  `/drive-sync-log` el `QueryClient` vive debajo del gate. Documentado en el docstring del gate.
- **`/sources` y `/drive-sync-log`**: `SourcesPage`/`DriveSyncLogPage` devuelven
  `<AdminSubjectGate><SourcesPageProviders /></AdminSubjectGate>` (idem `DriveSyncLogPageProviders`),
  que es el nombre del diseño; el `QueryClientProvider` quedó en el `...Providers`.
- **"Sin petición" se mide en la costura real de cada test**: en `areas-pages` y
  `roles-permissions-page` (nuevos) la página y los hooks son reales y sólo se dobla
  `lib/api/client`, con control positivo Admin; en `sources-page`/`users-page`, que ya mockeaban
  los hooks, se afirma que los hooks nunca se llamaron (sin observer).
- **Mocks de `useCan` atados a un sujeto real** en `CreateSourceForm.test.tsx`,
  `CreateSourceModal.test.tsx` y `sources-page.test.tsx`: `canWrite: true` = Admin sin la clave,
  `false` = Miembro con la clave. Un booleano libre por hook dejaba pasar un gate por la clave.
- **Tests que la tarea no listaba y hubo que tocar**: `CreateSourceModal.test.tsx` (monta
  `CreateSourceForm` y sólo mockeaba `useCan`: 10 rojos), y en `UserMenuClient.test.tsx`
  `test_user_menu_closes_after_clicking_gestion_de_fuentes` (ahora como Admin).
- **Test extra**: `test_sources_page_admin_subject_reaches_the_sources_surface` y los dos
  controles positivos `..._for_the_admin_subject` de áreas/roles — sin ellos los "no pide nada"
  pasan con una página que nunca pide nada.

## Contradicciones y hallazgos para el orquestador

1. **El fixture Admin ya existía.** `tests/e2e/fixtures/mock-backend.ts` tiene `ME_RESPONSES.org_admin`
   con `is_admin: true`, y `loginAs` acepta los cinco roles (`org_admin | project_manager | analyst |
   qa | viewer`). El delta de `frontend-e2e` dice que `loginAs` "sólo conoce `'analyst' | 'viewer'`"
   y la tarea 2.8 pide `loginAs('admin', …)`: las dos cosas son falsas contra el árbol. Usé
   `loginAs(page, { role: "org_admin" })` y no agregué un rol duplicado. Aparte: los
   `admin_permissions` de ese fixture (`gestionar_usuarios`, `gestionar_areas`, `gestionar_niveles`)
   no son claves del catálogo; no afectan al gate de sujeto, no los toqué.
2. **`lint:spec-citations` suma una cita colgada nueva**:
   `openspec/specs/frontend-app-shell/spec.md:643` y `:668` citan
   `test_user_menu_renders_the_drive_sync_log_link_for_any_authenticated_user`, renombrado por el
   delta. Mismo caso que las dos del clúster 1: el spec vivo cambia al archivar. Corrida actual:
   3 nombres nuevos sin resolver (los 2 del clúster 1 + éste), rc=1.
3. **Citas colgadas que el checker NO ve**: `openspec/specs/frontend-e2e/spec.md:240`
   (`analyst_ve_control_alta_source`) y `:264` (`viewer_accede_sources_page_pero_no_ve_form`) y
   `openspec/specs/sources-management/spec.md:671` nombran tests de Playwright retirados. El checker
   descarta todo nombre que no empiece con `test_`, así que no los reporta. Los reemplaza el
   archivado de los deltas; el archive tiene que grepearlos a mano.
4. **La cita de `test_user_menu_renders_gestion_de_fuentes_link`** en el spec vivo (`:257`) incluye
   la descripción vieja completa; el checker corta en `:` y resuelve por prefijo, así que el cambio
   de descripción ("for the Admin subject", que exige el delta) no la rompe.
5. `CreateSourceForm.tsx` declara en su encabezado "MUST NOT import lib/auth/* directly" e importa
   `useCan` desde antes de este cambio; ahora importa `useIsAdminSubject` del mismo módulo. Deuda
   preexistente de prosa, no la toqué.

## Lo que el clúster 3 necesita saber

- **Forma del `return` de las ocho páginas envueltas** (la derivación del guard de gutter tiene que
  atravesarla):
  - `areas/page.tsx`, `areas/[areaId]/page.tsx`, `roles-permissions/page.tsx`,
    `roles-permissions/admin/page.tsx`, `roles-permissions/area/[areaId]/page.tsx`: el `default
    export` es una función con **un único** `return (` multilínea:
    `<AdminSubjectGate>` / `  <Componente ... />` / `</AdminSubjectGate>`. El hijo es exactamente
    uno de `AreasList`, `AreaDetail areaId={params.areaId}`, `RolesList`, `RoleAdminDetail`,
    `RoleAreaDetail areaId={params.areaId}`, importados de `@/components/organisms/<Nombre>`. Las dos
    subpáginas de roles ya no tienen `canDo` ni JSX de denegación propio.
  - `sources/page.tsx` y `drive-sync-log/page.tsx`: el hijo del gate es un componente **local del
    mismo archivo** (`SourcesPageProviders` / `DriveSyncLogPageProviders`), que a su vez devuelve el
    `QueryClientProvider` con `...PageContent`. Su raíz `<main>` sigue en el mismo archivo, que el
    guard actual ya escanea.
  - `users/page.tsx`: hijo local `UsersPageContent`, raíz `<main className="flex min-h-full flex-col
    gap-6 py-8">` en el mismo archivo.
  - Si la derivación toma "el hijo JSX de `<AdminSubjectGate>`", en tres páginas ese hijo es un
    componente local, no un organismo: no tiene que buscarlo en `components/`.
- `AccessDeniedNotice` declara `<main className="flex min-h-full flex-col gap-4 py-8">` (sólo `py`):
  no lleva gutter lateral, así que no debería ser ofensor si el guard llega a escanear moléculas.
- `users/page.tsx` está en **LF** (el resto de los archivos tocados, CRLF); `tasks.md` y este
  archivo, LF.

---

# Clúster 3 — Shell: scroll, gutter y selector

Corridas desde `apps/frontend` (cwd `C:/...`, verificado con `pwd -W`), `npx vitest run ...` con
salida redirigida a archivo (sin pipe), exit code del proceso y **conteo de archivos que
reportaron tests**. Suite completa NO corrida (va en 4.2). Mutación NO corrida (va en 4.4).

## Commits

| Commit | Unidad | Subject |
|---|---|---|
| `c4ddf64` | 3.1 (A) | `fix(shell): la barra de scroll queda en el borde de la ventana` |
| `55e974e` | 3.2 + 3.3 (B) | `fix(shell): quitar el gutter duplicado de las raíces de página` |
| `2dd4e78` | 3.4 (C) | `fix(chat): el selector de colección sin elegida` |

3.2 va en el commit de 3.3: el guard ampliado es rojo contra las siete raíces hasta el
reemplazo, así que separarlos dejaba un commit rojo (mismo criterio que 1B.4).

## TDD Cycle Evidence

| Tarea | RED (observado) | GREEN | REFACTOR |
|---|---|---|---|
| 3.1 | `app-layout`: **1 failed / 3 passed** por aserción (`Expected the element to have class`). Con `layout.tsx` de HEAD restaurado temporalmente: `test_the_shell_still_owns_the_single_side_gutter` ampliado también rojo (2 failed / 5 passed entre los dos archivos) | `app-layout` + gutter + viewport-height: **3 archivos / 10 tests passed** | Diagrama del docstring de `layout.tsx` y del encabezado del guard actualizados |
| 3.2 | `no-app-shell-page-gutter`: **2 failed / 2 passed**. El principal reporta exactamente las **9 líneas** del spec (`AreaDetail.tsx:95,111,122,139`, `AreasList.tsx:72`, `HomeClient.tsx:66`, `RoleAdminDetail.tsx:108`, `RoleAreaDetail.tsx:159`, `RolesList.tsx:33`); la derivación ya daba el conjunto exacto de 7 (la aserción de anclaje pasó y falló la de ofensas). El detector falla por conteo (`AreaDetail` 8 en vez de 4: el `p-8` vivo más el inyectado) | ver 3.3 | `Array.from(...)` en vez de iterar `matchAll`/`Set` (TS2802 de `tsc`; commit enmendado antes de 3.4) |
| 3.3 | (mismo RED) | gutter **4 passed**; con los organismos: **8 archivos / 52 tests passed** | — |
| 3.4 | `CollectionSelector`: **4 failed / 3 passed**, todos por aserción o query: placeholder inexistente; `expected 'p1' to be ''`; **`expected 'p1' not to be 'p1'`** (el defecto: sin selección el `<select>` ya muestra la primera); `Value "Elegí una colección" not found` | **7 passed**. Consumidor: `drive-sync-log-page` quedó **2 failed** por query ambigua (`/elegí una colección/i` ahora matchea también el placeholder); anclada a la copy de la pantalla → **26 passed** | — |

## Work Unit Evidence

| Unidad | Comando dirigido | Resultado exacto | Runtime | Rollback |
|---|---|---|---|---|
| 3 (set final) | `npx vitest run tests/unit/token-ledger.test.ts tests/unit/token-contrast.test.ts tests/unit/components/text-field.test.tsx tests/unit/no-light-mode-tokens.test.ts tests/unit/no-viewport-height-in-app-shell-pages.test.ts tests/unit/no-app-shell-page-gutter.test.ts tests/unit/native-control-themed-background.test.ts tests/unit/admin-screens-subject-gate.test.ts tests/unit/no-hardcoded-colors.test.ts tests/unit/CollectionSelector.test.tsx tests/unit/app/drive-sync-log-page.test.tsx tests/unit/app/sources-page.test.tsx tests/unit/ChatPage.test.tsx tests/unit/ChatPanel.test.tsx tests/unit/components/SourcesFilterBar.test.tsx tests/unit/AppTopBar.test.tsx tests/unit/app/app-layout.test.tsx tests/unit/app/home-page.test.tsx tests/unit/app/areas-pages.test.tsx tests/unit/app/roles-permissions-page.test.tsx tests/unit/app/roles-permissions-admin-page.test.tsx tests/unit/app/roles-permissions-area-page.test.tsx HomeClient AreasList AreaDetail RolesList RoleAdminDetail RoleAreaDetail --reporter=verbose` | **28 archivos / 260 passed + 2 skipped** (262), rc=0; 28 archivos distintos listados en la salida verbose. Los 2 skipped son `it.skip` preexistentes de `ChatPanel.test.tsx` | jsdom; geometría por **inspección de diff** (scenario normativo) | Cada unidad es un commit revertible: `c4ddf64`, `55e974e`, `2dd4e78` |
| gates | `npm run lint` y `npm run typecheck` (verbatim de `.gitlab/ci/lint.yml`, `lint:frontend`) | `No ESLint warnings or errors`; `tsc --noEmit` rc=0 (tras corregir TS2802) | — | — |

**Inspección de diff de la geometría (A)**: el contenedor queda `flex flex-1 flex-col pt-4` (sin
padding lateral); `AppTopBarClient` envuelto en `<div className="px-6">`; `<main>` pasa a
`flex-1 overflow-y-auto px-6` y sigue siendo el único scroller (sin `h-screen`/`min-h-screen`
nuevos, guard de viewport verde). La barra del `<main>` queda en el borde derecho de la ventana;
contenido y encabezado conservan 24px; el inset superior de 16px sigue en el contenedor.

## Decisiones y desvíos

- **Derivación del guard** (`derivePageRootComponent`): toma el `return` del `export default
  function` de cada `page.tsx`, lo desenvuelve de `<AdminSubjectGate>` si lo tiene, y exige un
  único `<X … />` autocerrado importado de `@/components/`. Un hijo local del gate
  (`SourcesPageProviders`, `DriveSyncLogPageProviders`, `UsersPageContent`) no se deriva; una
  página con `<main>` propio (`projects`, `projects/[projectId]`) tampoco; `chat` devuelve
  componentes locales. Anclaje **exacto**, no "contiene".
- **Detector con archivos reales**: `test_gutter_detector_…` inyecta `p-8` en cada línea raíz de
  cada componente derivado (leído del disco) y exige que se reporten todas; y exige que los tres
  archivos con celda de estado vacío **contengan** `className="p-8 text-center` (control
  positivo) y no se reporten.
- **`test_the_shell_still_owns_the_single_side_gutter` ampliado, no borrado**: además de
  `px-6`, fija `<main className="…overflow-y-auto…px-6…">`, `<div className="px-6"><AppTopBarClient /></div>`,
  el contenedor `flex flex-1 flex-col pt-4` y la ausencia de `px-6` en un `flex-col`. Rojo
  observado contra el `layout.tsx` de HEAD.
- **Encabezado del guard al slug nuevo** en el commit de A (el RENAMED pide "el mismo commit"
  que el cambio de la barra; la tarea lo ponía en 3.2). Grep sin `head` del slug viejo después:
  sólo quedan `openspec/specs/frontend-app-shell/spec.md:736` (lo cambia el archive) y los
  artefactos del cambio.
- **Test del primer elemento (C)**: user-event despacha `change` incondicionalmente, así que no
  reproduce solo el comportamiento del navegador (no hay `change` al elegir la opción ya
  mostrada). El test lo codifica con la precondición `select.value !== "p1"` antes de elegir; es
  esa precondición la que se puso roja contra el código viejo.
- **Placeholder por dos caminos**: `user.selectOptions` sobre la opción `disabled` (no despacha
  nada) **y** `fireEvent.change` a `""` con aserción de que el valor efectivamente llegó a `""`
  (sólo la guarda de `onChange` lo frena).
- **Test que la tarea no listaba y hubo que tocar**: `drive-sync-log-page.test.tsx` (`:341` y
  `:666`, query anclada a "…para ver sus eventos"). En `:666` (id persistido ausente de la lista)
  se agregó la aserción de que el selector muestra el placeholder: es el caso que el spec dice que
  alcanza la bitácora. `:546` (`queryByText(...).not`) se dejó amplio a propósito: más fuerte así.
- Las aserciones de opciones exactas (`drive-sync-log-page.test.tsx:~427`, `sources-page.test.tsx:~553`)
  pasan sin cambios: montan el selector **con** colección elegida y en la lista, donde no hay
  placeholder.

## Contradicciones y hallazgos para el orquestador

1. **Siete componentes raíz, no seis.** Design D12 B y tasks 3.2 fijan la anti-vacuidad en "los
   seis"; la derivación, tal como D12 la define, encuentra **siete**: suma
   `ProjectAssistantPanel` (`app/(app)/project-assistant/page.tsx` devuelve
   `<ProjectAssistantPanel />`). Su raíz es `flex h-full flex-col gap-4`, sin gutter, así que no
   es ofensor; queda en el anclaje exacto. El brief ("las 7 raíces derivadas") coincide con el
   árbol.
2. **"Siete" en el spec es un conteo incoherente.** El requirement dice "los siete declaran `p-8`"
   listando **seis** componentes y **nueve** líneas (`AreaDetail` tiene cuatro). El scenario del
   detector dice "cada uno de los siete componentes". Lo normativo verificado: 6 componentes con
   `p-8` en 9 líneas raíz, 7 componentes derivados.
3. **Brief: "que se ponga rojo con un `p-8` reintroducido"** — observado en el RED de 3.2: las 9
   líneas reportadas una por una. La mutación formal por archivo queda para 4.4.

## Para el clúster 4 (mutación B, parte shell)

- `p-8` reintroducido en cada una de las **9 líneas raíz** (no sólo 7 archivos: `AreaDetail`
  tiene cuatro ramas, `:95,111,122,139`) → `test_no_app_shell_page_declares_its_own_horizontal_gutter` rojo.
- Guard: hacer que `derivePageRootComponent` no atraviese `<AdminSubjectGate>` (el anclaje
  exacto se pone rojo: faltan 5); que devuelva `null` siempre.
- Layout: devolver `px-6` al contenedor; quitar el wrapper del encabezado; quitar `px-6` del
  `<main>` → `test_the_content_gutter_lives_on_the_scroller_not_on_its_container` y
  `test_the_shell_still_owns_the_single_side_gutter` rojos.
- Selector: quitar el placeholder; quitar `disabled` (debe matarlo
  `..._without_a_selection_shows_the_placeholder`); quitar la guarda de `onChange` (debe matarlo
  `..._placeholder_never_calls_on_select` vía `fireEvent.change`); `hasSelection` sin el
  `includes` (debe matarlo el GIVEN `"p9"`).
- `tests/unit/no-app-shell-page-gutter.test.ts` está en **LF**; el resto de lo tocado en el
  clúster 3, **CRLF**.


# Lote de limpieza post-4R

Las 10 filas `info` del ledger (`reviews/ledger.md`), por decisión del usuario, antes de la suite
completa y la mutación. No es una transacción de corrección: no hubo severos.

## Commits

| commit | filas |
|---|---|
| `768cbcc` docs(runbook): detección y reparación de áreas sin filas del Admin tras el deploy | RESILIENCE-001, RESILIENCE-002 |
| `19089b6` test(rbac): el guardrail de collection_id cubre require_admin_subject y no puede pasar vacío | READABILITY-002 |
| `d436551` test(sources): el 403 por colección fuera del conjunto se prueba con un sujeto Admin | RELIABILITY-001, READABILITY-003, RELIABILITY-002 |
| `7905dd6` docs(sources): comentarios del gate de bitácora y del overwrite alineados con require_admin_subject | READABILITY-001, READABILITY-004 |
| `a58ae20` docs(auth): gestionar_fuentes_propias marcada como reservada sin efecto y la razón real del gate por sujeto | READABILITY-005, READABILITY-006 |

## Arreglo por fila

- **RESILIENCE-001/002**: `docs/setup/admin-content-grants-runbook.md` (nuevo) + ítem 6 de la
  Fase D en `docs/setup/b8-deploy-runbook.md`, con la misma forma que el de colecciones sin
  clasificar (los runbooks viven en `docs/setup/`; no hay `docs/runbooks/`). Cuándo aplica
  (cada deploy con `e4f5a6b7c8d9`, obligatorio tras un rollback de `helm --atomic`), la consulta
  de detección derivada de `_COUNT_MISSING_SQL`, y la reparación (`PUT` por celda, o `downgrade
  d3e4f5a6b7c8` + `upgrade e4f5a6b7c8d9` como Job derivado del de migración). `design.md` D11 suma
  la fila del rollback de Helm, y el paso 3 de "Migración, despliegue y rollback" se corrige.
- **READABILITY-001**: comentario de `api/main.py` sobre la bitácora; dice `require_admin_subject()`
  y ya no argumenta a favor de aflojar.
- **READABILITY-002**: `test_no_protected_endpoint_allows_optional_project_id` verifica
  `require()` + `require_admin_subject()` y ancla `>= 8` sobre ESE subconjunto. Docstrings de
  `_is_protected` ("3 endpoints" -> 8) y de `test_guard_accepts_require_org_as_valid_authorization_decision`
  (mismo filtro que el guardrail).
- **READABILITY-003 / RELIABILITY-002**: docstrings de `test_api_endpoints.py` alineadas con el
  orden real (auth/RBAC antes de validar el body) y con `require_admin_subject()`. Barrido en
  `apps/backend/tests/`: apareció una copia más ("to avoid early 422" en
  `test_post_sources_without_header_returns_401`), corregida.
- **READABILITY-004**: el párrafo del test de overwrite describe la conducta actual (403 en las
  dos llamadas) y cita por símbolo (`sources.upload_source`, `sources.delete_source`).
- **READABILITY-005**: comentario de reservada sin efecto (D7) en `access.py`, `useCan.ts` y
  `PlatformPermissionsPanel.tsx`. Sin cambio de copy visible.
- **READABILITY-006**: razón del gate en `AdminSubjectGate.tsx` (ver contradicción 2).
- **RELIABILITY-001**: `test_post_sources_invisible_project_returns_403` usa un sujeto Admin
  (`org_admin`) cuyo conjunto no contiene la colección, con el sessionmaker falso cableado para
  que la ausencia del chequeo termine en 201 y no en un error de dependencia.

## Rojos vistos (mutante -> test), revertidos con `cp` y sha256 igual antes y después

| mutante | test | resultado |
|---|---|---|
| `_requires_collection_id` -> `return False` | `test_no_protected_endpoint_allows_optional_project_id` | rojo: las 8 rutas como ofensoras |
| `_uses_require_admin_subject` -> `return False` | mismo | rojo: "found only 0 collection-scoped protected routes" |
| `RbacService.authorize_admin_subject` sin `_require_collection_in_set` | `test_post_sources_invisible_project_returns_403` (nuevo) | rojo: `Expected 403, got 201` |
| mismo | la versión de HEAD del mismo test (no-Admin) | **verde**: confirma el hallazgo |

## Verificación del runbook, ejecutada

Postgres `pgvector:pg16` descartable, `alembic upgrade head`, rol `LOGIN NOSUPERUSER NOBYPASSRLS`
dueño de todas las tablas (la forma del master de RDS), dos orgs sembradas con 5 filas Admin
faltantes:

- como ese dueño, sin GUC: 0 áreas, sin error (la falla silenciosa);
- `SET LOCAL row_security = off` solo: `ERROR: query would be affected by row-level security policy`;
- GUC por org: correcto para esa org (3 filas), ciego a las demás;
- `NO FORCE` + `row_security = off` + `ROLLBACK`: las 5 filas; `relforcerowsecurity` vuelve a `t`.

Los Jobs se renderizaron con `helm template` sobre `values-dev.yaml`, pasaron `kubectl apply
--dry-run=client`, y el script de cada contenedor se corrió localmente con las variables `PG_*`
del Job: detección (exit 1, 3 filas) -> reparación (`total=5`) -> detección (exit 0); la guarda de
revisión aborta con exit 1 si la base no está en `e4f5a6b7c8d9`; dos reparaciones seguidas dejan
el mismo `md5` de filas. El bloque `TRANSFORM` del runbook se comparó byte a byte contra el
probado. **No se ejecutó** el `kubectl apply` real contra el EKS privado.

## Tests y gates

- Backend dirigido (`--no-cov`, `KB_REQUIRE_INTEGRATION=1`): `test_upload_source_endpoint`,
  `test_sources_admin_subject_gate`, `test_access_resolution`, `test_access_matrix_seed`,
  `test_require_dependency`, `test_api_endpoints` -> **196 passed**, rc 0.
- Frontend dirigido (vitest, cwd con `C:/`): AdminSubjectGate, PlatformPermissionsPanel,
  RoleAreaDetail, useCan x2 + guards transversales (token-ledger, text-field, token-contrast,
  no-light-mode-tokens, no-viewport-height-in-app-shell-pages) -> **10 archivos / 74 tests**.
- `ruff check .`, `ruff format --check .`, `mypy src`, `lint-imports` (3 kept); `npm run lint`,
  `npm run typecheck`: limpios.

## Contradicciones y hallazgos para el orquestador

1. **`design.md` decía "corrida como dueño con `row_security = off`"**: medido, esa forma sola
   levanta error con `FORCE` puesto. Hace falta `NO FORCE` dentro de una transacción revertida
   (toma `ACCESS EXCLUSIVE` por lo que dura la consulta). Corregido en el design y dicho en el runbook.
2. **"Equivalente al gate por permiso en todo estado real" (brief de READABILITY-006) es falso en
   un estado alcanzable**: un Admin puede destildar su propia clave de `/areas` o `/users` con
   `PUT /admin/permissions`; ahí un gate por permiso lo dejaría afuera y el de sujeto lo deja
   entrar (y el `require_org` de la página responde 403). El comentario dice eso, no la
   equivalencia total. Para `/roles-permissions` sí es equivalente: su clave es el mínimo constante.
3. **No existe `docs/runbooks/`**: los runbooks están en `docs/setup/`. Se siguió el patrón del de
   colecciones sin clasificar: archivo propio + ítem en la Fase D de `b8-deploy-runbook.md`.
4. **La reparación en `dev` no tiene un camino de un comando**: el Job de migración solo corre
   `alembic upgrade head`, y un Job completado no se re-aplica con otro comando (el pod template
   es inmutable y el nombre lleva el tag). El runbook deriva un Job con nombre propio desde el
   mismo template. La reparación por `downgrade`+`upgrade` **deja de ser segura cuando haya una
   revisión posterior**; el script lo chequea con `alembic current`.
5. **Citas colgadas preexistentes**: `openspec/specs/query-answering/spec.md` citaba
   `test_require_dependency.py:1130` y `:1908`, que ya estaban corridas en HEAD; se actualizaron
   a las líneas actuales porque el archivo se tocó. Quedan sin tocar: `tests/conftest.py:231-233`
   (cita `test_api_endpoints.py:72/222` y `test_upload_source_endpoint.py:190/202`, ya corridas
   antes de este lote) y `useCan.ts:52`, que nombra
   `test_use_can_permission_keys_match_the_backend_catalog`, un test que no existe en el árbol.
6. **Finales de línea**: el Edit tool dejó en LF algunos archivos que el árbol tenía en CRLF
   (`access.py`, `useCan.ts`, `AdminSubjectGate.tsx`); se volvieron a CRLF antes de commitear. El
   índice es LF en todos (`git ls-files --eol`) y `git diff --stat` quedó proporcional. Ojo:
   `grep -c $'$'` desde Git Bash reportó CRLF en archivos que son LF (`ledger.md`,
   `apply-progress.md`); la fuente confiable es `git ls-files --eol`.


---

# Clúster 4 — Gates y mutación

Contra el código que se embarca (HEAD `e7c62bb` para la suite; la mutación corrió sobre ese mismo
código de producción, más el test nuevo de `7c4f373`). Docker server 28.1.1, `KB_REQUIRE_INTEGRATION=1`.

## Commits

| Commit | Qué |
|---|---|
| `7c4f373` | `test(rbac): el guard de fuentes reporta una ruta con require() junto al sujeto Admin` — mata al único sobreviviente (GU2) |
| (este) | `docs(openspec): gates y mutación del clúster 4 de admin-acceso-completo-y-shell` |

## Gates estáticos (4.1)

Verbatim de `.gitlab/ci/lint.yml`: `ruff check .`, `ruff format --check .`, `mypy src`,
`lint-imports` (3 kept) verdes; `npm run lint` y `npm run typecheck` verdes. `task ci:validate`
rojo **solo** por las 3 citas esperadas que resuelve el archive
(`api-endpoints/spec.md:189`, `source-duplicate-detection/spec.md:143`,
`frontend-app-shell/spec.md:643,668`). El test nuevo de `7c4f373` pasó `ruff check` y
`ruff format --check`.

## Suite completa (4.2) — una vez, sin pipear el runner

Backend (`--no-cov`, partido por lista ordenada de archivos, los de techos aislados):

| tramo | resultado |
|---|---|
| unit (`-m "not memory"`) | **2004 passed**, 16 deselected (los de marca `memory`), rc=0 |
| integración, tramo 0 | **300 passed + 1 skip** deliberado (OpenSearch sin auto-instrumentor), rc=0 |
| integración, tramo 1 | **219 passed**, rc=0 |
| integración, tramo 2 | **292 passed**, rc=0 |
| `test_xlsx_memory_ceiling.py` + `test_json_memory_ceiling.py` | **15 passed** en 26,3 min, rc=0 (aislados) |
| `test_json_time_ceiling.py` (el 16.º con marca `memory`) | **1 passed**, rc=0 |
| **total** | **2831 passed, 1 skip deliberado, 0 failed** |

Frontend, `npm run test:coverage` (= `vitest run --coverage --no-file-parallelism`, lo que corre
CI), UNA vez, después de que terminara la corrida de memoria y sin otra suite concurrente; cwd
`C:/…/apps/frontend` (la línea `RUN` lo confirma con `C:` mayúscula):

- **Test Files 175 passed (175)** — igual a los 175 archivos `*.test.{ts,tsx}` que matchea el
  `include` de `vitest.config.ts` fuera de `tests/e2e/` (contados con `find`). rc=0, 649,5 s.
- **Tests 1719 passed | 2 skipped (1721)**; los 2 skipped son los `it.skip` preexistentes de
  `ChatPanel.test.tsx`.
- Coverage: statements **92,19%**, branches **86,34%**, functions **91,68%**, lines **93,84%**
  (umbrales 80).

## Mutación (4.3–4.5)

Arnés en el scratchpad (`gates2_harness.py` + `gates2_mutants.py`). Por mutante: backup con copia
**inmediatamente antes**, sha256 del archivo igual al backup y blob igual a `HEAD:<ruta>` antes de
mutar; cada reemplazo con `assert` sobre el conteo de matches (corrida en seco: 66/66 OK, 0 MISS)
y sha distinto después de mutar; **solo el test dirigido**; revertir copiando el backup (nunca
`git checkout --`) y verificar sha256 == el de antes y blob == HEAD. Muerte válida: pytest
`rc == 1` con `AssertionError` (o el error propio del guard de la migración, ver abajo); vitest
`rc == 1` con un `expect(…)` fallido, sin `SyntaxError`/`Transform failed`.

### Backend

| id | mutante | test que lo mata | falla |
|---|---|---|---|
| R1 | `create_source`: `require_admin_subject()` → `require("gestionar_fuentes_propias")` | `test_every_sources_and_drive_sync_route_requires_the_admin_subject` + `test_a_member_is_refused_…[create_source]` | aserción (201 ≠ 403) |
| R2 | `list_sources` → `require()` | ídem + `[list_sources]` | aserción |
| R3 | `get_supported_formats` → `require()` | ídem + `[formats]` | aserción |
| R4 | `upload_source` → `require("gestionar_fuentes_propias")` | ídem + `[upload_source]` | aserción |
| R5 | `delete_source` → `require()` | ídem + `[delete_source]` | aserción |
| R6 | `drive_sync_events` → `require()` | ídem + `[drive_sync_events]` + `test_the_unattributed_bucket_is_refused_to_a_member` | aserción |
| AU1 | `authorize_admin_subject` sin `_require_collection_in_set` | `test_the_admin_subject_is_refused_on_a_collection_outside_its_resolved_set` + `test_post_sources_invisible_project_returns_403` | aserción |
| AU2 | `authorize_admin_subject` sin el raise por no-Admin | `test_a_member_is_refused_…[list_sources]` | aserción (la primera versión del mutante murió por `SyntaxError`, rc=4: **descartada** y rehecha como AU2b) |
| GU1 | `find_offenders`: filtro que nunca matchea | `test_the_guard_reports_a_surface_route_gated_by_require` | aserción |
| **GU2** | `find_offenders` sin la cláusula `"require" in factories` | **SOBREVIVIÓ** en HEAD → test nuevo `test_the_guard_reports_a_surface_route_that_carries_require_next_to_the_admin_subject` (`7c4f373`) | re-mutado: aserción |
| GU3 | `surface_routes`: prefijo que no matchea | `test_every_sources_…` (anti-vacuidad) + `test_the_guard_reports_…` | aserción |
| A1 | `POST /areas` sin el INSERT de grants Admin | `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities` | aserción |
| A2 | `POST /areas` siembra 2 de 3 sensibilidades | ídem | aserción |
| M1 | `_without_rls` sin `NO FORCE` | `test_admin_grants_backfill_inserts_every_missing_admin_row` | ERROR de setup: Postgres levanta `query would be affected by row-level security policy for table "areas"` al bajar la migración en el fixture |
| M2 | `_without_rls` sin `row_security = off` | ídem | ERROR de setup: `RuntimeError: row_security is 'on'` de `_require_rls_guard` |
| M3 | `_insert_missing` completa una sola org | ídem | ERROR de setup: `RuntimeError: 5 admin area grant(s) still missing` de `_assert_no_missing` |
| M34 | M3 **y** `_assert_no_missing` anulado (el test de inserción solo, sin la red) | ídem | aserción |
| M4 | `_assert_no_missing` no verifica | `test_assert_no_missing_raises_when_an_admin_grant_is_still_missing` | aserción |
| M5 | `_require_rls_guard` no levanta | `test_insert_missing_without_the_rls_guard_raises_instead_of_completing_zero` | aserción |
| M6 | `_without_rls` no restaura `FORCE` | `test_admin_grants_backfill_restores_force_rls_on_both_tables` | aserción |
| M7 | `downgrade` borra toda fila Admin | `test_admin_grants_backfill_revert_removes_only_the_rows_it_inserted` | aserción |

M1–M3 no mueren por sintaxis ni colección (rc=1, `1 error`): mueren porque la migración falla
**ruidosamente** por su propia red (Postgres, `_require_rls_guard`, `_assert_no_missing`), que es
la conducta que D8 exige. Para no depender de esa red, M34 anula `_assert_no_missing` junto con
M3 y el test de inserción lo mata por sí solo.

### Frontend

| id | mutante | test que lo mata | falla |
|---|---|---|---|
| G1 | gate: `children` con `claims === null` | `test_admin_subject_gate_renders_nothing_while_claims_are_unresolved` | aserción (`toBeEmptyDOMElement`) |
| G2 | gate: el no-Admin ve el contenido | `test_admin_subject_gate_denies_a_member_with_every_platform_permission` | aserción |
| G3 | gate: siempre renderiza `children` | los dos anteriores | aserción |
| G4b | gate por `canDo("gestionar_fuentes_propias", claims)` | `…_denies_a_member_…` + `…_renders_children_for_the_admin_subject` | aserción |
| G5 | denegado con `claims === null` | `…_renders_nothing_while_claims_are_unresolved` | aserción |
| P1–P8 (s) | cada una de las 8 páginas sin `<AdminSubjectGate>` | `test_every_admin_screen_page_is_wrapped_in_the_admin_subject_gate` | aserción, 8/8 |
| P1–P8 (b) | ídem, test **conductual** de cada página | `test_areas_pages_deny_a_member_without_requesting_areas` (`/areas`, `/areas/[areaId]`), `test_users_page_denies_a_member_without_requesting_users`, `test_roles_permissions_list_page_denies_a_member_without_requesting_areas`, `test_role_admin_detail_page_shows_access_denied_to_a_non_admin_subject`, `test_role_area_detail_page_shows_access_denied_to_a_non_admin_subject`, `test_sources_page_denies_a_member_without_requesting_the_sources_surface` (+ `…_requests_nothing_before_the_subject_resolves`), `test_drive_sync_log_denies_a_member_without_requesting_events` | aserción, 8/8 |
| N4, N5 | entradas 4 (`/sources`) y 5 (`/drive-sync-log`) del menú sin gate | `test_user_menu_hides_sources_and_sync_entries_for_a_member` | aserción |
| PX1–PX14 | `p-8` en cada raíz: las 9 de componentes (`AreaDetail` ×4, `AreasList`, `HomeClient`, `RoleAdminDetail`, `RoleAreaDetail`, `RolesList`) y las 5 `<main>` propias de página (`drive-sync-log`, `projects`, `projects/[projectId]`, `sources`, `users`) | `test_no_app_shell_page_declares_its_own_horizontal_gutter` (las 14) y además `test_gutter_detector_catches_a_page_root_component_that_redeclares_the_gutter` (las 9 de componentes) | aserción, 14/14 |
| GD1 | la derivación no atraviesa `<AdminSubjectGate>` | `test_no_app_shell_page_declares_…` + `test_gutter_detector_catches_…` (anclaje exacto) | aserción |
| GD2 | `derivePageRootComponent` devuelve `null` | ídem | aserción |
| L1 | `px-6` de vuelta al contenedor | `test_the_content_gutter_lives_on_the_scroller_not_on_its_container` + `test_the_shell_still_owns_the_single_side_gutter` | aserción |
| L2 | sin el wrapper `px-6` del topbar | ídem | aserción |
| L3 | sin `px-6` en `<main>` | ídem | aserción |
| S1 | selector sin placeholder | `…_without_a_selection_shows_the_placeholder` (y 3 más) | aserción |
| S2 | sin `disabled` | `test_collection_selector_without_a_selection_shows_the_placeholder` | aserción |
| S3 | sin la guarda de `onChange` | `test_collection_selector_placeholder_never_calls_on_select` | aserción |
| S4 | `hasSelection` sin `includes` | `test_collection_selector_without_a_selection_shows_the_placeholder` (GIVEN `"p9"`) | aserción |

**Totales**: 70 corridas (23 backend, 47 frontend), una fila por corrida en el scratchpad
(`gates2-progress.md`). **1 sobreviviente** en HEAD (GU2), cerrado con un test nuevo y re-mutado
hasta verlo morir. Reclasificadas a mano, con la salida leída: AU2 (murió por `SyntaxError`,
rc=4: no prueba nada, rehecho como AU2b), G1 (el clasificador no reconocía el `expect(…)` con
color ANSI; es aserción) y M1–M3 (sin la palabra `failed` porque son `1 error` de setup, ver
arriba). G4 también murió, pero leía un campo `claims.permissions` que no es la forma real; G4b
es la forma fiel (`canDo`). Todo archivo mutado quedó con sha256 igual al de antes y blob igual
a HEAD (verificado por mutante y otra vez al final).

## Contradicciones y hallazgos para el orquestador

1. **"9 líneas raíz" y la tarea 4.4 ("siete raíces") se quedan cortas**: hay **14** líneas raíz
   con el gutter quitado — las 9 de componentes derivados más 5 `<main>` que son de la propia
   página (`drive-sync-log`, `projects`, `projects/[projectId]`, `sources`, `users`). Se mutaron
   las 14. Las 5 de página las mata sólo el test del barrido, no el de inyección (que recorre
   únicamente los componentes derivados): es por diseño, no un hueco.
2. **GU2 sobrevivía en HEAD**: el guard estructural no probaba la mitad "ninguna con `require()`"
   de su propia regla para una ruta que suma `require()` al lado de `require_admin_subject()`.
   Sólo test; sin cambio de producción.
3. **M1–M3 mueren en el setup (`1 error`), no en una aserción del cuerpo del test**. Es la red
   de la migración funcionando, no una falla de colección; M34 prueba que el test de inserción
   también lo atrapa sin la red.
