# Tasks: admin-acceso-completo-y-shell

**Carril**: Grande (datos de grants en producción + autorización de seis rutas + gate de cinco
pantallas). **Modo TDD estricto**: cada unidad lleva su RED **observado** antes del GREEN. Backend:
`uv run pytest ... -m "not memory" --no-cov` desde `apps/backend`, con `KB_REQUIRE_INTEGRATION=1`.
Frontend: `npm run test -- ...` y `npm run typecheck` desde `apps/frontend`.

> **Nota de tamaño — desviación declarada.** El skill fija 530 palabras; se excede igual que el
> `tasks.md` de `drive-sync-event-log`: `openspec/config.yaml` §rules.tasks exige fases,
> numeración jerárquica y dependencias explícitas, y el ciclo cubre 10 deltas y ~45 verificadores.

> **Ampliación de alcance incorporada acá** (decisión del usuario, no estaba en spec ni design):
> las **cinco** pantallas de administración quedan detrás de `AdminSubjectGate`. Delta nuevo:
> `specs/frontend-app-shell/spec.md §las-pantallas-de-administracion-son-solo-del-admin`; nota en
> `design.md` (bajo "Enfoque técnico"). Sin cambios de backend: sus lecturas ya exigen el Admin.

**Set dirigido transversal — va SIEMPRE en toda corrida de frontend** (abreviado `$GUARDS`):
`token-ledger token-contrast text-field no-light-mode-tokens no-viewport-height-in-app-shell-pages
no-app-shell-page-gutter native-control-themed-background`.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **2.400 – 3.300** autoradas (adiciones + borrados, sin goldens) |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 (clúster 1A+1B, backend) → PR 2 (clúster 2, gate) → PR 3 (clúster 3, shell) |
| Delivery strategy | ask-on-risk |
| Chain strategy | **size-exception** (decidido por el usuario 2026-09-23: un solo MR a `dev`; D11 exige que migración y gate se desplieguen en el mismo `deploy:dev`, así que `feature-branch-chain` o `size-exception`, no `stacked-to-main`) |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: size-exception (un solo MR a dev; decidido por el usuario 2026-09-23 porque la migracion y el gate salen en el mismo deploy)
400-line budget risk: High

**De dónde sale el número** (señales, no diff): migración + test con dueño sin bypass (~550);
`POST /areas` + 4 tests (~200); seis rutas, guard estructural, ~12 tests que cambian de sujeto y
docstrings (~650); `AdminSubjectGate` + `AccessDeniedNotice` + ocho páginas + guard textual +
tests (~700); menú, "Nueva fuente" y comentarios (~250); e2e y fixture Admin (~180); shell A/B/C y
guard de gutter (~350). Los tests son el 60-70% de las líneas, como en el resto del repo.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| 1A | Completado (migración) + siembra en `POST /areas` | PR 1 | `uv run pytest tests/integration/test_admin_grants_backfill_migration.py tests/integration/test_areas_write_surface.py tests/integration/test_query_endpoint.py tests/integration/test_access_matrix_seed.py -m "not memory" --no-cov` | `docker version`; `alembic upgrade head` / `downgrade -1` como **dueño NOSUPERUSER NOBYPASSRLS** contra testcontainers | `alembic downgrade -1` borra sólo ids uuid5 propios; revertir el loop de `create_area` |
| 1B | Seis rutas a `require_admin_subject()` + guard estructural | PR 1 | `uv run pytest tests/integration/test_sources_admin_subject_gate.py tests/unit/test_sources_routes_require_admin_subject.py tests/unit/test_destructive_route_authorization.py tests/integration/test_api_endpoints.py tests/integration/test_upload_source_endpoint.py tests/integration/test_drive_sync_events_api.py -m "not memory" --no-cov` | httpx contra la app con un Miembro con los 5 permisos y un Admin | Revertir las dependencias en `sources.py`/`drive_sync_events.py`; sin datos |
| 2 | Gate de las cinco pantallas, menú, "Nueva fuente", e2e | PR 2 | `npm run test -- AdminSubjectGate AccessDeniedNotice admin-screens-subject-gate areas-pages users-page roles-permissions sources-page drive-sync-log-page CreateSourceForm UserMenuClient $GUARDS` + `npm run typecheck` | `npx playwright test viewer-flow analyst-flow` contra el mock backend | Revertir el wrapper de cada página y el `isAdminSubject` del menú; backend intacto |
| 3 | Shell A/B/C + guard de gutter | PR 3 | `npm run test -- app-layout CollectionSelector HomeClient AreasList AreaDetail RolesList RoleAreaDetail $GUARDS` + `npm run typecheck` | N/A: `jsdom` no calcula layout; la geometría se verifica por **inspección de diff** (scenario normativo) | Cada arreglo (A, B, C) es un commit revertible por separado |

Si se elige **feature-branch-chain**: PR 1 base = rama tracker; PR 2 base = rama de PR 1; PR 3 base =
rama de PR 2. Si un hijo muestra el diff del padre, retargetear antes de revisar.

---

## Clúster 1A — Completado y siembra de grants del Admin  *(sin dependencias)*

`docker version` **antes** de empezar (nunca los puertos). **Checkpoint del orquestador al cerrar.**
Spec: `level-access-grants §el-completado-…`, `§el-alta-de-un-area-siembra-…`,
`areas-folders-levels §area-con-tres-carpetas-…`, `api-endpoints §post-areas-…`.

- [x] 1A.1 Fixture de dueño sin bypass: mover `rls_owner_url` (`test_reset_dev_wipe.py:123-158`,
      hoy `scope="module"`) a `tests/integration/conftest.py`, o reusarlo por import. Verificar que
      el traspaso de propiedad no altere a otros módulos del contenedor compartido.
- [x] 1A.2 RED: `tests/integration/test_admin_grants_backfill_migration.py` con **dos orgs**, un área
      sin filas Admin y otra con sólo `P`, corrida con `_run_alembic(target, url, verb=...)` (patrón
      de `test_drive_sync_event_log_rls.py:169`, uso en `:753-790`) **como `rls_owner_url`**:
      `test_admin_grants_backfill_inserts_every_missing_admin_row` (verificado con el superusuario).
- [x] 1A.3 RED: `test_admin_grants_backfill_is_idempotent` (fila por fila),
      `test_admin_grants_backfill_never_touches_level_rows`,
      `test_admin_grants_backfill_revert_removes_only_the_rows_it_inserted` (sobrevive la `P`
      preexistente) y `FORCE` restaurado sobre `pg_class.relforcerowsecurity` en las dos tablas.
- [x] 1A.4 RED: import del módulo de la migración — `_insert_missing` **sin** `_without_rls` levanta
      error (no inserta cero); `_assert_no_missing` levanta con un faltante sembrado.
- [x] 1A.5 GREEN: `versions/20260923_0001_e4f5a6b7c8d9_backfill_admin_area_grants.py`,
      `down_revision = "d3e4f5a6b7c8"` (cabeza verificada), con `_BACKFILL_NS`, `_backfill_id`,
      `_without_rls`, `_insert_missing`, `_assert_no_missing` y `downgrade` por ids (D8). Sin
      importar código de la app. **Mismo commit que sus tests.**
      *Commit*: `feat(migraciones): completar los grants del Admin en las áreas existentes`
- [x] 1A.6 RED: en `test_areas_write_surface.py` —
      `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities` (3 filas y el área en
      `GET /collections` del Admin); renombrar-y-recrear da 201 (D9); un área recién creada se
      borra sin dejar filas Admin (V11).
- [x] 1A.7 GREEN: `_INSERT_ADMIN_GRANT_SQL` propia en `api/routers/areas.py` y loop `uuid4` dentro
      de la transacción de `create_area`, después de las carpetas.
- [x] 1A.8 Ampliar `test_post_areas_creates_area_with_three_folders_and_three_levels` (filtrar por
      sujeto Nivel) y `test_post_areas_duplicate_name_returns_409_without_orphan_rows` (conteo Admin;
      pin de regresión, V8). Crear `test_admin_can_query_an_area_created_by_post_areas`
      (`test_query_endpoint.py`, con chunks).
      *Commit*: `fix(areas): POST /areas siembra los grants del Admin en las tres sensibilidades`

## Clúster 1B — Superficie de fuentes y bitácora sólo para el Admin  *(independiente de 1A)*

**Checkpoint del orquestador al cerrar.** Spec: `api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`
y los MODIFIED de `post-collections-sources`, `multipart-upload-manual-source`,
`supported-formats-endpoint`, `markdown-uploads-accepted`, `get-bitacora-…`;
`source-duplicate-detection §overwrite-…`.

- [x] 1B.1 RED: `tests/integration/test_sources_admin_subject_gate.py` —
      `test_a_member_is_refused_on_every_sources_and_drive_sync_route` (parametrizado sobre las
      seis, Miembro **con** los 5 permisos), `test_the_admin_subject_reaches_every_sources_and_drive_sync_route`,
      `test_the_admin_subject_is_refused_on_a_collection_outside_its_resolved_set`,
      `test_the_unattributed_bucket_is_refused_to_a_member`.
- [x] 1B.2 RED: `tests/unit/test_sources_routes_require_admin_subject.py` —
      `test_every_sources_and_drive_sync_route_requires_the_admin_subject` (`app.routes` +
      `dependant` recursivo, patrón `test_destructive_route_authorization.py:216`; anti-vacuidad ≥ 6).
- [x] 1B.3 GREEN: `require_admin_subject()` en las cuatro rutas de `sources.py` y en
      `drive_sync_events.py`. `GET /collections` **no** se toca.
      *Commit*: `fix(fuentes): la superficie de fuentes y la bitácora exigen el sujeto Admin`
- [x] 1B.4 Tests que cambian de sujeto: `test_post_sources_analyst_returns_201` →
      `test_post_sources_admin_returns_201`; `test_post_sources_viewer_returns_403` e
      `..._invalid_config_returns_422` según el delta; los de `test_upload_source_endpoint.py` al
      Admin; `test_a_member_with_gestionar_fuentes_propias_overwrites_but_cannot_delete` →
      `..._can_neither_overwrite_nor_delete`; `test_drive_sync_events_are_scoped_to_the_callers_collection`
      a sujetos Admin; clasificación de `test_destructive_route_authorization.py`. Grep de cada
      nombre viejo en `openspec/specs/` y `tests/` **sin `head`**, después del cambio.
- [x] 1B.5 Docstrings que quedan falsos: `rbac.py:10`, `:175`, `:462-474`;
      `RbacService.authorize_admin_subject`; `sources.py:5`, `:248`, `:759`, `:812`; el de RBAC de
      `drive_sync_events.py`. *Commit*: `docs(rbac): los docstrings nombran seis rutas de sujeto Admin`

## Clúster 2 — Gate de las cinco pantallas, menú y "Nueva fuente"  *(sin dependencia de código con 1)*

**Checkpoint del orquestador al cerrar.** Spec: `frontend-app-shell §las-pantallas-de-administracion-…`,
`§user-menu-navigation-surface`, `§entrada-de-menu-a-la-bitacora-…`, `§el-orden-de-las-entradas-…`;
`sources-management` (ADDED + `alta-de-fuente-…`); `drive-sync-event-log` (ADDED); `frontend-e2e`.

- [x] 2.1 RED→GREEN: `components/molecules/AccessDeniedNotice.tsx` (copy y clases exactas de
      `roles-permissions/admin/page.tsx:25-33`) y `components/organisms/AdminSubjectGate.tsx`
      (tres estados, D10): `test_admin_subject_gate_renders_nothing_while_claims_are_unresolved`,
      `..._denies_a_member_with_every_platform_permission` (hijo que registra montaje),
      `..._renders_children_for_the_admin_subject`.
      *Commit*: `feat(frontend): AdminSubjectGate y AccessDeniedNotice`
- [x] 2.2 RED: `tests/unit/admin-screens-subject-gate.test.ts` —
      `test_every_admin_screen_page_is_wrapped_in_the_admin_subject_gate` (lista **exacta** de ocho
      páginas, cada una MUST existir).
- [x] 2.3 RED→GREEN `/sources` y `/drive-sync-log`: `SourcesPage` y `DriveSyncLogPage` envuelven su
      provider entero. `test_sources_page_denies_a_member_without_requesting_the_sources_surface`,
      `test_sources_page_requests_nothing_before_the_subject_resolves`,
      `test_drive_sync_log_denies_a_member_without_requesting_events` (timers falsos, intervalo
      avanzado). Los tests vigentes de las dos páginas pasan a claims Admin.
- [x] 2.4 RED→GREEN Áreas y Roles: envolver `areas/page.tsx`, `areas/[areaId]/page.tsx`,
      `roles-permissions/page.tsx`; reemplazar el `canDo` y el JSX duplicado de las dos subpáginas.
      `test_areas_pages_deny_a_member_without_requesting_areas`,
      `test_roles_permissions_list_page_denies_a_member_without_requesting_areas`,
      `test_role_{admin,area}_detail_page_shows_access_denied_to_a_non_admin_subject` (reemplazan a
      los `..._without_the_permission`).
- [x] 2.5 RED→GREEN `/users`: extraer el cuerpo a `UsersPageContent` y exportar la página envuelta.
      `test_users_page_denies_a_member_without_requesting_users`; todo `users-page.test.tsx` a
      claims Admin, incluido `test_users_page_403_renders_a_forbidden_message_and_no_table`.
      2.2 queda verde. *Commit*: `feat(frontend): sólo el Admin ve las cinco pantallas de administración`
- [x] 2.6 RED→GREEN menú: entradas 4 y 5 con `isAdminSubject(claims) && (…)`, conservando cada
      `onClick`. `test_user_menu_hides_sources_and_sync_entries_for_a_member`; renombrar a
      `test_user_menu_renders_the_drive_sync_log_link_for_the_admin_subject`; claims Admin en
      `test_user_menu_renders_gestion_de_fuentes_link`, `..._order_is_stable_when_gated_entries_are_hidden`,
      `..._closes_when_navigating_to_the_drive_sync_log`. Reescribir comentarios de
      `UserMenuClient.tsx:8,12-14,40-42,273,293-310` y `AppSidebarClient.tsx:11-23`.
      *Commit*: `fix(menu): Gestión de fuentes y Sincronización sólo para el Admin`
- [x] 2.7 RED→GREEN "Nueva fuente": `useIsAdminSubject()` en `sources/page.tsx:110` y
      `CreateSourceForm.tsx:272`; `test_sources_page_shows_nueva_fuente_to_the_admin_subject`;
      `test_source_form_absent_without_permission` (Miembro **con** la clave) y
      `test_source_form_present_with_permission` (Admin **sin** la clave); docstrings de
      `SourcesFilterBar.tsx:54-58,87`. *Commit*: `feat(fuentes): el Admin es el único que sube a mano`
- [x] 2.8 e2e: sujeto Admin en `fixtures/mock-backend.ts` y `loginAs('admin', …)` en
      `helpers/auth.ts`; `viewer_en_sources_ve_acceso_denegado_sin_alta` reemplaza a
      `viewer_accede_sources_page_pero_no_ve_form`; `admin_ve_control_alta_source` en `analyst-flow`.
      *Commit*: `test(e2e): los no-Admin ya no recorren /sources`

## Clúster 3 — Shell: scroll, gutter y selector  *(después de 2: el guard deriva raíces a través del gate)*

**Checkpoint del orquestador al cerrar.** Spec: `frontend-app-shell §la-barra-de-scroll-…-en-el-borde-de-la-ventana`
(RENAMED + MODIFIED); `chat-query §selector-de-coleccion-…`.

- [x] 3.1 RED→GREEN A: `test_the_content_gutter_lives_on_the_scroller_not_on_its_container`
      (`app-layout.test.tsx`); `layout.tsx` según D12 A; `test_the_shell_still_owns_the_single_side_gutter`
      sigue verde. *Commit*: `fix(shell): la barra de scroll queda en el borde de la ventana`
- [x] 3.2 RED: `test_gutter_detector_catches_a_page_root_component_that_redeclares_the_gutter` y
      ampliar `test_no_app_shell_page_declares_its_own_horizontal_gutter`: derivación desde
      `app/(app)/**/page.tsx` que **mira a través de `AdminSubjectGate`** (toma su hijo);
      anti-vacuidad = los seis componentes; la celda de estado vacío no se reporta. Encabezado
      `no-app-shell-page-gutter.test.ts:13` al slug nuevo (`…-en-el-borde-de-la-ventana`).
- [x] 3.3 GREEN B: `p-8` → `py-8` en `HomeClient.tsx:66`, `AreasList.tsx:72`,
      `AreaDetail.tsx:95,111,122,139`, `RolesList.tsx:33`, `RoleAdminDetail.tsx:108`,
      `RoleAreaDetail.tsx:159`. *Commit*: `fix(shell): quitar el gutter duplicado de las raíces de página`
- [x] 3.4 RED→GREEN C: `test_collection_selector_without_a_selection_shows_the_placeholder`,
      `..._selecting_the_first_collection_calls_on_select`, `..._placeholder_never_calls_on_select`;
      ampliar `..._copy_says_collection_not_project`. `CollectionSelector.tsx` según D12 C, sin tocar
      el `bg-background` del `<select>`. *Commit*: `fix(chat): el selector de colección sin elegida`

## Clúster 4 — Gates, suite completa y mutación  *(último, contra el código que se embarca)*

- [x] 4.1 `docker version` y `KB_REQUIRE_INTEGRATION=1`. Gates estáticos verbatim del CI: `ruff check`,
      `ruff format --check`, `mypy`, import-linter, `npm run lint`, `npm run typecheck`.
- [x] 4.2 **Suite completa UNA vez**, backend partido por lista ordenada de archivos con los dos de
      techos de memoria aislados, `--no-cov`; sin pipear el runner. Frontend y backend **no en
      paralelo**; contar archivos que reportaron aserciones, no sólo el exit code.
- [x] 4.3 Mutación A (backend): `require_admin_subject` → `require()` en **cada** una de las seis
      rutas; guard estructural con filtro que no matchea; borrar el loop de `POST /areas` e iterar
      2 de 3 sensibilidades; migración: quitar `NO FORCE`, `row_security = off` (`_without_rls`),
      completar una sola org (`_insert_missing`), borrar la verificación (`_assert_no_missing`), el
      `FORCE` final, y `downgrade` que borra toda fila Admin.
- [x] 4.4 Mutación B (frontend): `AdminSubjectGate` que siempre renderiza `children`, que gatea por
      `useCan("gestionar_fuentes_propias")`, y que muestra el denegado con `claims === null`; quitar
      el gate de cada una de las ocho páginas; quitar el gate del menú; reintroducir `p-8` en cada
      una de las siete raíces; quitar placeholder, `disabled` y guarda de `onChange`.
- [x] 4.5 Higiene: backup re-tomado **inmediatamente antes** de cada ronda y verificado por hash
      antes de mutar y después de revertir; revertir con `cp`, jamás `git checkout --`; muerte por
      **aserción** (pytest `rc == 1`, no `rc == 2`).
- [x] 4.6 `task ci:validate`. Commits convencionales en español, sin atribución de IA. Push, PR y
      merge son del usuario.

---

## Para el archive — texto normativo fuera de bloques (ajuste a mano)

- `openspec/specs/frontend-app-shell/spec.md:54` — "Nota de testing": la ruta viva a `/sources`
  MUST decir "para el sujeto Admin".
- `openspec/specs/sources-management/spec.md:148` — `useCan("gestionar_fuentes_propias")` → sujeto Admin.
- `openspec/specs/drive-sync-event-log/spec.md:340-341` — "a cualquier llamante…" → "al sujeto Admin".
- `apps/frontend/tests/unit/no-app-shell-page-gutter.test.ts:13` — slug viejo de la barra (lo
  cambia 3.2; el archive re-verifica con grep **sin `head`**).
- Re-grepear las citas por número de línea de los tres specs **después** de fusionar: los bloques
  insertados corren todo lo que está debajo.

## Deuda declarada, fuera de alcance

- `test_area_folders_are_fixed_and_immutable` ("a crear") es cita colgada **preexistente**, ya en
  `openspec/specs/.citation-baseline.json`; el delta la copió al pasar. No se crea en este ciclo.
- Migrar `/users` a `AccessDeniedNotice` para su aviso de 403 (D10 deja la migración de copias fuera).

## Advertencias de escritura que aplican a todo apply

- Finales de línea mezclados **por archivo**: `io.open(..., newline="")`, y `git diff --stat`
  proporcional al cambio.
- Un reemplazo que no matchea se ve igual que uno exitoso: `assert` sobre el match.
- Un grep truncado con `head` se ve igual que uno completo: barrido de verificación después y sin `head`.
