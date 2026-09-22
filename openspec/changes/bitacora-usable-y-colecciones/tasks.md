# Tasks: bitacora-usable-y-colecciones

**Carril**: Medio (capability nueva de UI + un campo aditivo de API; sin migración, sin auth, sin
RLS). **Modo TDD estricto**: cada unidad lleva su RED **observado** antes del GREEN.
Runner backend: `uv run pytest` desde `apps/backend`. Frontend: `npm run test -- <patrón>` y
`npm run typecheck` desde `apps/frontend`.

> **Nota de tamaño — desviación declarada.** El skill `sdd-tasks` fija 530 palabras. Se excede a
> propósito: `openspec/config.yaml` §rules.tasks exige agrupación por fase, numeración jerárquica y
> dependencias explícitas, y el cambio cubre 5 deltas, 12 requirements y 24 scenarios con
> verificador nombrado. Mismo criterio que declaró `tasks.md` del ciclo anterior.

---

---

## Adenda del orquestador — dos unidades que el spec dejó fuera de alcance

Las levantó `sdd-tasks` como decisiones para el orquestador, y las dos **entran**. Verificadas
contra el árbol antes de decidir.

- [x] A.1 El `<h1>` de `app/(app)/drive-sync-log/page.tsx` dice **"Bitácora de sincronización"**
      mientras la entrada de menú pasa a decir "Sincronización de documentos". El usuario pidió
      renombrar **la cosa**, no la entrada: un menú que dice una cosa y lleva a una página que dice
      otra es la inconsistencia que este cambio viene a cerrar.
      *Hecho*: el `<h1>` dice "Sincronización de documentos", y el test del menú que assertea el
      rótulo nuevo **también** cubre el título de la pantalla destino, para que no vuelvan a
      divergir.

- [x] A.2 `components/organisms/CreateSourceForm.tsx:372` dice **"Seleccioná un proyecto para
      continuar."** El delta de `sources-management` declara que las cadenas son dos y las dos en
      `SourcesPanel`; ésta es una **tercera** y sobreviviría al renombre.
      *Hecho*: dice "colección"; el barrido posterior **sin `head`** sobre `components/` devuelve
      cero cadenas visibles de "proyecto" fuera de `personal-projects`, que es una capability viva
      y distinta y **no se toca**.

> **Por qué van acá y no dentro de una fase**: el spec las declara fuera de alcance y no se edita
> un spec cerrado desde `tasks`. Se agregan como adenda declarada, con su razón, para que el diff
> no las incorpore en silencio.

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **700 – 850** autoradas (adiciones + borrados) |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 → PR 2 (ver *Suggested Work Units*) |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending (**decide el usuario antes de apply**) |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: pending
400-line budget risk: High

**De dónde sale el número** (señales, no diff): backend booleano + 4 tests pytest (~140); tipos y
hook (~10); copy del selector y de fuentes + 3 tests (~90); **reordenar el menú es mover bloques, o
sea adiciones Y borrados** + 3 tests nuevos `it.each` (~140); **las 7 páginas del gutter inflan el
diff aunque cada una cambie una línea** — 7 archivos × ~2 líneas + un guard textual nuevo con
aserción anti-vacuidad (~80); pantalla de bitácora: selector, tres estados vacíos, guarda del
control y reset de cursores (~110); 6 verificadores vitest nuevos de la pantalla (~200). En este
repo los tests son el **60-70% de las líneas escritas**, y acá hay **13 verificadores a crear**.

**Criterio de corte**: el corte va por **dependencia real**, no por conteo. PR 1 entrega el
booleano del backend, su contrato de cable y todo lo transversal (copy, orden de menú, gutter); no
depende de nada y es revertible entero. PR 2 consume ese booleano para el filtro del selector de la
bitácora, y sin PR 1 no puede existir. Ninguna frontera parte un contrato por la mitad.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| A | Booleano de vínculo en `GET /collections` + contrato de cable | PR 1 | `uv run pytest tests/integration/test_list_collections_endpoint.py -m "not memory"` + `npm run typecheck` | `docker version` ⇒ testcontainers con `KB_REQUIRE_INTEGRATION=1` | Quitar el campo del modelo y de la proyección; es aditivo, ningún consumidor lo exige todavía |
| B | Copy colección (selector + fuentes) y controles negativos | PR 1 | `npm run test -- CollectionSelector SourcesPanel sources-page ChatPage` | Render con lista poblada y con lista vacía | Revertir 4 cadenas; sin conducta tocada |
| C | Orden y rótulo del menú de usuario | PR 1 | `npm run test -- UserMenuClient` | Click real en las cinco entradas con el menú abierto | Revertir `UserMenuClient.tsx`; no toca rutas |
| D | Gutter lateral declarado una sola vez + guard nuevo | PR 1 | `npm run test -- no-app-shell-page-gutter no-viewport-height-in-app-shell-pages` | Inspección de diff (jsdom no calcula layout) | Restituir `p-8` en las 7 páginas; el guard nuevo se borra |
| E | Selector propio de la bitácora, estados honestos y reset de cursores | PR 2 | `npm run test -- drive-sync-log-page` | Render sin colección, elegir una, paginar y cambiar de colección | Revertir `drive-sync-log/page.tsx`; el backend queda intacto |
| F | Guarda del control de refresco + filtro de sólo vinculadas | PR 2 | `npm run test -- drive-sync-log-page useDriveSyncEvents` | Click en "Actualizar" sin colección con el cliente HTTP observado | Revertir handler y filtro por separado; son dos bloques independientes |

Si el usuario elige **feature-branch-chain**: PR 1 base = rama tracker; PR 2 base = rama de PR 1. Si
el hijo muestra el diff del padre, la base está mal y hay que retargetear antes de revisar.

---

## Batch 1 — habilitador y transversales (PR 1)

### Fase 1. Backend: el listado declara el vínculo (unidad A)

- [x] 1.1 **RED** — crear `apps/backend/tests/integration/test_list_collections_endpoint.py` con
  `test_list_collections_flags_a_collection_with_a_resolved_drive_link` y
  `test_list_collections_does_not_flag_an_unlinked_or_legacy_collection` (los **dos** casos no
  vinculados en un solo test: separados, el mutante que chequea una sola columna sobrevive).
  Sembrar filas de `collections` con `drive_id`/`drive_folder_id` en las tres combinaciones.
  Observar el rojo y **confirmar que es un fallo (exit 1), no un error de colección (exit 2)**.
- [x] 1.2 **RED** — en el mismo archivo, `test_list_collections_keeps_id_and_name_unchanged` y
  `test_list_collections_never_leaks_drive_identifiers` (el cuerpo no trae `drive_id`,
  `drive_folder_id` ni configuración de credencial).
- [x] 1.3 **GREEN** — `apps/backend/src/mobeats_kb/api/routers/projects.py`: agregar el campo
  booleano a `CollectionInfo` y derivarlo en la **misma** consulta
  (`SELECT id, name, (drive_id IS NOT NULL AND drive_folder_id IS NOT NULL) ...`). Criterio idéntico
  al de `_SELECT_COLLECTION_LINK` en
  `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/drive_sync_repository.py:222`.
  **Sin migración, sin endpoint nuevo, sin N+1.** Hecho = 1.1 y 1.2 en verde.
- [x] 1.4 Contrato de cable: agregar el campo a `CollectionInfo` en `apps/frontend/types/api.ts:705`
  y actualizar el docstring de `apps/frontend/lib/api/useCollections.ts` (hoy dice "{id, name}").
  Hecho = `npm run typecheck` verde.

### Fase 2. Copy: colección, no proyecto (unidad B)

- [x] 2.1 **RED** — `test_collection_selector_copy_says_collection_not_project` en
  `apps/frontend/tests/unit/CollectionSelector.test.tsx`: assertea la **ausencia** de "proyecto" en
  `aria-label`, rótulo y mensaje de vacío **y** que el control sigue alcanzable por un `aria-label`
  que nombra colección. Sin la segunda mitad, borrar el `aria-label` haría pasar el test.
- [x] 2.2 **GREEN** — `apps/frontend/components/molecules/CollectionSelector.tsx`: línea 50
  ("No hay proyectos asignados") y línea 60 (`aria-label="Seleccionar proyecto"`). **NO tocar la
  clase `bg-*` del `<select>`**: el escaneo de `native-control-themed-background` es textual y un
  `bg-*` movido a constante o condición es invisible para el guard. Actualizar también
  `test_collection_selector_calls_on_select_with_new_id`, que busca por `aria-label`.
- [x] 2.3 **RED** — `test_sources_page_prompt_says_collection_and_still_skips_the_request` y
  `test_sources_panel_empty_message_says_collection`. El primero reemplaza la aserción literal de
  `apps/frontend/tests/unit/app/sources-page.test.tsx:213` y lleva la segunda mitad anti-vacuidad
  (no se emite ninguna petición). Ojo: `SourcesPanel.test.tsx:152` usa
  `/no hay fuentes ingresadas/i`, que matchea con la copy vieja **y** con la nueva —
  **ese test no puede fallar por este cambio y no cuenta como cobertura**.
- [x] 2.4 **GREEN** — `apps/frontend/components/organisms/SourcesPanel.tsx:146` y el mensaje de
  "sin fuentes"; actualizar el comentario de `SourcesPanel.tsx:10` que cita la cadena vieja.
- [x] 2.5 Ampliar `test_neither_chat_route_asks_the_user_to_select_a_project`
  (`apps/frontend/tests/unit/ChatPage.test.tsx:774`, constante `PROMPT` en la línea 780) para que
  cubra **las dos formas**: la vieja y "Seleccioná una colección". **RED primero**: verificar que
  con la regex ampliada y un cartel inyectado con la copy nueva el test se pone rojo. Hoy quedaría
  verde aunque una ruta volviera a pedir elegir.

### Fase 3. Menú de usuario: orden y rótulo (unidad C)

- [x] 3.1 **RED** — en `apps/frontend/tests/unit/components/UserMenuClient.test.tsx`:
  `test_user_menu_entries_follow_the_declared_order` (assertea la lista **completa** de `href` en
  orden; una aserción de pertenencia pasa con cualquier permutación) y
  `test_user_menu_order_is_stable_when_gated_entries_are_hidden`.
- [x] 3.2 **RED** — `test_every_user_menu_entry_closes_the_menu_on_navigation` con `it.each` sobre
  las cinco entradas. Mata al mutante que pierde un `onClick` al mover el bloque, que es el modo de
  falla propio de un reordenamiento.
- [x] 3.3 **GREEN** — `apps/frontend/components/organisms/UserMenuClient.tsx`: rótulo de la línea
  222 pasa a "Sincronización de documentos" y la entrada va **al final**; orden final `/areas`,
  `/users`, `/roles-permissions`, `/sources`, `/drive-sync-log`. **La ruta, el directorio de la
  página y las claves de query NO cambian.** Los gates NO cambian. Actualizar el comentario de la
  línea 193.
- [x] 3.4 Actualizar los dos tests existentes que este cambio pone en rojo:
  `test_user_menu_renders_the_drive_sync_log_link_for_any_authenticated_user`
  (`UserMenuClient.test.tsx:427` busca el rótulo viejo por regex; la línea 436 assertea
  `items.slice(0, 2) === ["/sources", "/drive-sync-log"]` — **las dos mitades quedan falsas**) y
  `test_user_menu_closes_when_navigating_to_the_drive_sync_log` (línea 452, sólo el rótulo).
  Hecho = ningún `menuitem` rotulado "Bitácora de sincronización" y ninguna aserción de orden vieja.

### Fase 4. Gutter lateral declarado una sola vez (unidad D)

- [x] 4.1 **RED** — crear `apps/frontend/tests/unit/no-app-shell-page-gutter.test.ts` con
  `test_no_app_shell_page_declares_its_own_horizontal_gutter`: guard **textual**, hermano de
  `no-viewport-height-in-app-shell-pages.test.ts`. **MUST llevar aserción anti-vacuidad** — que el
  escáner encuentra el caso positivo si se le inyecta uno; un guard que no reconoce nada pasa
  siempre. Observar el rojo con las 7 páginas todavía sin tocar.
- [x] 4.2 **GREEN** — quitar el padding horizontal propio en las **7** páginas, conservando el
  vertical (`p-8` → `py-8`): `app/(app)/drive-sync-log/page.tsx:144`, `users/page.tsx:209`,
  `projects/page.tsx:38`, `sources/page.tsx:163`, `roles-permissions/admin/page.tsx:25`,
  `projects/[projectId]/page.tsx:38`, `roles-permissions/area/[areaId]/page.tsx:35`. **El margen
  horizontal queda en el shell** (`app/(app)/layout.tsx:51`, `px-6` = 24px), que es lo que ya fija
  el spec vigente. **Van las 7**: arreglar una sola convierte un defecto uniforme en intermitente.
- [x] 4.3 **Contar las ocurrencias y afirmar el número antes de editar**: `p-8` bajo `app/(app)/`
  debe dar exactamente 7 matches. Un reemplazo que no matchea se ve igual que uno exitoso, y uno
  que matchea en el lugar equivocado es peor. Después de editar, re-grepear **sin `head`**: 0.
- [x] 4.4 Verificar que `no-viewport-height-in-app-shell-pages` sigue verde. **No introducir
  `min-h-screen`, `h-screen` ni ninguna unidad derivada de `100vh`**: el modelo de scroll no se toca
  y el `<main>` del shell sigue siendo el único scroller.
- [x] 4.5 Inspección de diff: confirmar que el gutter lateral queda declarado en un solo lugar y que
  el scroller no cambió. `jsdom` no calcula layout, así que la geometría no es asertable — mismo
  instrumento y mismo motivo que el scenario de geometría de `navbar-topbar-presentation`.

---

## Batch 2 — la bitácora usable (PR 2, depende de 1.3 y 1.4)

### Fase 5. Selector propio y estados honestos (unidad E)

- [x] 5.1 **RED** —
  `test_drive_sync_log_without_a_collection_asks_for_one_instead_of_claiming_there_are_no_events`
  en `apps/frontend/tests/unit/app/drive-sync-log-page.test.tsx`. **Debe afirmar la AUSENCIA del
  texto falso** ("No hay eventos de sincronización para mostrar"), no sólo la presencia del
  correcto: renderizar los dos también es el defecto. Y que no hay ningún `—` en el lugar del nombre.
- [x] 5.2 **RED** — `test_drive_sync_log_renders_its_own_collection_selector_and_fetches_on_select`
  con dos colecciones en `GET /collections`.
- [x] 5.3 **GREEN** — `app/(app)/drive-sync-log/page.tsx`: montar `CollectionSelector` en la propia
  pantalla (compartir el `collectionStore` **no alcanza**: el único control que lo escribe vive en
  `SourcesFilterBar`, dentro de `/sources`). Reemplazar el `"—"` de relleno de las líneas 95-97 y el
  estado vacío genérico por el mensaje que pide elegir colección.
- [x] 5.4 **RED → GREEN** — `test_drive_sync_log_resets_the_cursor_stack_when_the_collection_changes`:
  cambiar de colección deja la petición siguiente **sin cursor**. Mismo `setCursorStack([])` que ya
  hacen `handleFileFilterChange` (línea 106), `handlePageSizeChange` (111) y
  `handleUnattributedChange` (122). Es corrección del keyset, no usabilidad.

### Fase 6. Guarda del refresco y filtro de vinculadas (unidad F)

- [x] 6.1 **RED — ésta es la mutación que importa de todo el cambio.**
  `test_drive_sync_log_refresh_never_requests_without_a_collection`: sin colección, el control no
  emite ninguna petición y no aparece el error de lectura. **Con la guarda viviendo sólo en
  `enabled` —que es el estado actual del árbol— el test tiene que quedar ROJO.** Observarlo rojo
  antes de tocar la página; si queda verde, el test no prueba nada.
- [x] 6.2 **GREEN** — la guarda va **en el control**: `onClick={() => void query.refetch()}`
  (`drive-sync-log/page.tsx:157`) pasa a estar deshabilitado o a retornar sin llamar al servidor
  cuando no hay colección. `refetch()` manual de TanStack corre igual con `enabled` en falso.
- [x] 6.3 Anti-regresión: `test_drive_sync_log_refresh_button_refetches` (**EXISTENTE**) sigue
  verde. La guarda nueva **no debe apagar el botón en el caso normal**.
- [x] 6.4 **RED** — `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder`:
  las **dos mitades en un solo test** — la bitácora ofrece sólo la vinculada **y** `/sources` sigue
  ofreciendo las dos. Sin la segunda, el mutante que filtra dentro del componente compartido (y
  rompe `/sources`) sobrevive.
- [x] 6.5 **RED** — `test_drive_sync_log_explains_an_active_collection_without_a_linked_folder` y
  `test_drive_sync_log_states_that_no_collection_has_a_linked_folder`. Los dos bordes son
  alcanzables el primer día.
- [x] 6.6 **GREEN** — filtrar por el booleano de 1.3 **en la página de bitácora**, pasándole a
  `CollectionSelector` la lista ya filtrada. El componente sigue **puro** (props: `collectionIds`,
  `activeCollectionId`, `onSelect`; no lee el store ni hace fetch). `/sources` y las rutas de chat
  siguen con el conjunto resuelto **completo**.

### Fase 7. Guards transversales y cierre

- [x] 7.1 Set dirigido de guards, **obligatorio en los dos batches**:
  `npm run test -- native-control-themed-background no-hardcoded-colors no-light-mode-tokens
  token-ledger token-contrast no-viewport-height-in-app-shell-pages no-app-shell-page-gutter`.
  `CollectionSelector` **es un `<select>`** y el escaneo es textual: su `bg-*` incondicional en su
  propio tag no se mueve.
- [x] 7.2 `test_drive_sync_log_screen_does_not_import_the_http_client` (**EXISTENTE**) sigue verde:
  `components/` y `app/` no importan `lib/api/client.ts`, **ni type-only**.
- [x] 7.3 **Suite completa UNA vez**, en gates: `docker version` primero (sin daemon los tests de
  integración se auto-saltean y la suite reporta éxito igual); backend con `--no-cov` y
  `${PIPESTATUS[0]}` o redirección a archivo — **pipear le roba el exit code al runner**; frontend
  **no en paralelo con el backend** y **contando los archivos que reportaron aserciones**, porque
  vitest sale 0 con archivos enteros que nunca arrancaron.
- [x] 7.4 Al escribir: los finales de línea se mezclan **por archivo**. Usar una herramienta que
  preserve el EOL y verificar con `git diff --stat` que el conteo sea **proporcional** al cambio.
