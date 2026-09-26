# Tasks: areas-eliminar-y-ordenar

**Carril**: Medio (conducta nueva en backend y dos pantallas; sin migración, sin RLS nueva, sin auth
nueva). **Review: 4R**, porque es un camino de borrado (riesgo de pérdida de datos), no por tamaño.
Sin `propose` ni `design`: el diseño resuelto va abajo.
**Modo TDD estricto**: cada unidad lleva su RED **observado** antes del GREEN. Backend:
`uv run pytest ... -m "not memory" --no-cov` desde `apps/backend`, con `KB_REQUIRE_INTEGRATION=1`.
Frontend: `npm run test -- ...` y `npm run typecheck` desde `apps/frontend`. Ningún comando en
foreground por encima de ~8 min.

> **Nota de tamaño — desviación declarada.** Se excede el presupuesto de palabras del skill por la
> misma razón que `bitacora-nombres-y-scroll-del-chat`: `openspec/config.yaml` §rules.tasks exige
> fases, numeración y dependencias, y acá además va el diseño (no hay `design.md`).

**Set dirigido transversal — va SIEMPRE en toda corrida de frontend** (`$GUARDS`):
`token-ledger token-contrast text-field no-light-mode-tokens no-viewport-height-in-app-shell-pages
no-app-shell-page-gutter native-control-themed-background`.

---

## Diseño resuelto

### D1 — Conjunto cerrado de motivos (puro)

Módulo nuevo `application/services/area_deletion.py`, sin imports de `infrastructure` ni de `api`:

- `AreaInUseCode` (`StrEnum`): `usuario_asignado`, `acceso_propio`, `acceso_cruzado`,
  `subarea_con_usuarios`, `carpeta_drive`, `documentos`, `sincronizacion`, `conversaciones`,
  `en_uso`. `AREA_IN_USE_PRIORITY: tuple[AreaInUseCode, ...]` con los ocho ejes en el orden del
  spec (`en_uso` no es eje: es el fallback).
- `class AreaInUseError(Exception)` con `code: AreaInUseCode`.
- `reason_for_violated_constraint(name: str | None) -> AreaInUseCode`:
  `conversations_collection_id_org_id_fkey` y `conversations_area_id_org_id_fkey` →
  `conversaciones`; cualquier otro nombre, o `None` → `en_uso`. Los dos nombres son los que
  Postgres asigna por defecto (FK sin nombre en `20260903_0002_…:305`; el de colección, renombrado
  en `20260903_0001_…:201`); el test de integración de D4 es el que prueba que coinciden con la base.

### D2 — Handler dedicado (patrón `ConversationVanishedError`)

- `error_handlers.py`: `_area_in_use_error_handler` → `ProblemDetail(type="https://mobeats.io/problems/area-in-use",
  title="Conflict", status=409, detail=_AREA_IN_USE_DETAIL, code=exc.code.value, instance=...)`, con
  `_AREA_IN_USE_DETAIL = "The area is linked to other data and cannot be deleted."` (fijo). Log
  `info` con el `code` (nunca un id). Registrado **antes** del catch-all
  (`register_exception_handlers`, junto a `:538`), y el docstring de la función suma el punto.
  `code` ya existe en `ProblemDetail` (`schemas/problem.py:49`) y se omite cuando es `None`.
- La ruta sigue lanzando `HTTPException(404)` para el Área inexistente; el 409 deja de ser
  `HTTPException` (su `detail` se enmascaraba a `"Conflict."`, `error_handlers.py:95-109`).
- `responses={409: …}` del `@router.delete` describe el `type` y el conjunto de `code`.

### D3 — Evaluación de los ejes (`areas.py:671-738`)

Dentro de `session.begin()`, después de `set_tenant_guc`:

1. `SELECT id FROM areas WHERE id = :id FOR UPDATE` → `None` → `HTTPException(404)`.
2. Bloquear con `FOR UPDATE` las filas de `area_levels`, `subareas` y las 3 carpetas
   (`collections WHERE area_id = :id AND sensitivity IS NOT NULL`). **Contradicción con el brief**:
   el brief nombra Área, Niveles y carpetas; se suman las **subáreas**, porque asignar un usuario a
   una subárea toma `FOR KEY SHARE` sobre ella, y sin el bloqueo esa carrera terminaría en el
   `en_uso` genérico en vez de `subarea_con_usuarios`. `FOR UPDATE` exige privilegio `UPDATE`:
   `mobeats_app` lo tiene sobre las cuatro tablas (renombre, alias, link) — verificarlo con
   `has_table_privilege` en el test, no suponerlo.
3. **Una** consulta: `SELECT CASE WHEN EXISTS(…) THEN 'usuario_asignado' WHEN EXISTS(…) THEN … END`,
   una rama por eje en el orden de `AREA_IN_USE_PRIORITY`, con las carpetas como
   `folder_ids = (SELECT id FROM collections WHERE area_id = :id AND sensitivity IS NOT NULL)`:

   | Eje | `EXISTS` sobre |
   |---|---|
   | 1 | `users u JOIN area_levels lv ON lv.id = u.level_id WHERE lv.area_id = :id` (hoy `:315`) |
   | 2 | `level_area_access` con `subject_level_id` en los Niveles del Área (hoy `:321`) |
   | 3 | `level_area_access` con `area_id = :id`, `subject_kind = 'level'` y sujeto fuera del Área (hoy `:327`) |
   | 4 | `users u JOIN subareas s ON s.id = u.subarea_id WHERE s.area_id = :id` |
   | 5 | carpetas del Área con `drive_link IS NOT NULL` (más amplio que `folders_linked_count`, que cuenta sólo verificados: un link degradado también bloquea) |
   | 6 | `sources` con `collection_id` en las carpetas, **sin** filtrar `deleted_at` |
   | 7 | `drive_folder_map`, `drive_file_state` (`collection_id` **o** `suspended_from_collection_id`), `drive_sync_runs`, `drive_sync_file_events` con carpeta del Área |
   | 8 | `conversations` con `collection_id` en las carpetas **o** `area_id = :id` (bajo RLS sólo ve las propias; las ajenas las atrapa D4) |

   `mobeats_app` tiene `SELECT` y política por org en las cuatro tablas de sync
   (`20260916_0001_…:205,216`, `20260918_0001_…:279,291`), así que ningún eje necesita grant nuevo.
   El resultado no nulo → `raise AreaInUseError(AreaInUseCode(value))`. Las tres constantes SQL
   actuales se reemplazan por la consulta única (una sola fuente del orden).

### D4 — Borrado y red de seguridad

- Orden de `DELETE`, misma transacción: `platform_permission_grants` de los Niveles →
  `level_area_access WHERE area_id = :id` (sólo quedan las del Admin) → **`subareas WHERE area_id = :id`**
  (nuevo) → `area_levels` → carpetas → `areas`.
- `try` **por fuera** de `async with sm() as session, session.begin()` (como `create_area`,
  `:505-573`): `except IntegrityError as exc` → `if` SQLSTATE `23503` (leer `sqlstate`/`pgcode`
  caminando la cadena de causas, igual que `_violated_constraint`) →
  `raise AreaInUseError(reason_for_violated_constraint(_violated_constraint(exc))) from exc`; un
  `IntegrityError` que no es 23503 se re-lanza intacto (sigue siendo un 500 legítimo). Log `warning`
  con el nombre de la restricción, sólo servidor.
- **Cómo se prueba `en_uso` con Postgres real**: el test crea, como superusuario, una tabla sonda
  con `FOREIGN KEY (area_id, org_id) REFERENCES areas(id, org_id)` y una fila que apunta al Área; el
  chequeo de FK corre con el dueño de la tabla referenciante, así que la sonda es invisible para los
  ejes y el `DELETE` la choca. Se borra en el teardown.

### D5 — Frontend: borrado

- `types/api.ts`: `AreaInUseCode` (unión literal de los nueve).
- `lib/areas/areaDeleteErrors.ts` (puro): `areaDeleteErrorMessage(error: unknown): string`. Lee
  `status`, `problem.code` y el timeout estructuralmente (sin importar `ApiError`, mismo idioma que
  `AreasList.tsx`). Textos (**voseo, como el resto de la app** — corregido en F1: el diseño decía
  "español neutro, sin imperativos" y contradecía la convención de la UI; cada texto dice el motivo
  y, cuando existe, qué hacer). La fuente es `AREA_IN_USE_MESSAGES` en `areaDeleteErrors.ts`:

  | Caso | Texto |
  |---|---|
  | `usuario_asignado` | "No se puede eliminar: hay usuarios asignados a un Nivel de esta área. Reasignalos a otra área y volvé a intentar." |
  | `acceso_propio` | "No se puede eliminar: un Nivel de esta área tiene accesos configurados, sobre esta u otras áreas. Quitalos desde Roles y permisos y volvé a intentar." |
  | `acceso_cruzado` | "No se puede eliminar: otra área tiene acceso configurado a esta área. Quitá ese acceso desde Roles y permisos y volvé a intentar." |
  | `subarea_con_usuarios` | "No se puede eliminar: una subárea de esta área tiene usuarios. Reasignalos y volvé a intentar." |
  | `carpeta_drive` | "No se puede eliminar: el área tiene una carpeta vinculada con Google Drive, y un área con carpetas vinculadas se conserva." |
  | `documentos` | "No se puede eliminar: el área tiene o tuvo documentos cargados en sus carpetas, y se conserva aunque esos documentos se hayan eliminado." |
  | `sincronizacion` | "No se puede eliminar: las carpetas de esta área tienen historial de sincronización con Google Drive, y ese historial se conserva." |
  | `conversaciones` | "No se puede eliminar: hay conversaciones en esta área, tuyas o de otras personas." |
  | `en_uso`, 409 sin `code` o desconocido | "No se puede eliminar: el área está vinculada con otros datos." |
  | timeout | "No pudimos confirmar si el área se eliminó. Estamos actualizando su información; revisá la lista antes de volver a intentar." |
  | otro | "No se pudo eliminar el área. Intentá de nuevo más tarde." |

- `lib/api/useDeleteArea.ts` (forma de `useDeletePersonalProject.ts`): `DELETE /areas/{areaId}`;
  **404 resuelve** (ya no existe = estado pedido). `onSuccess` del hook: `invalidateQueries` de
  `["areas"]`, `["collections"]`, `["adminPermissions"]`, y
  `invalidateQueries({ queryKey: ["areaDetail", areaId], refetchType: "none" })`. **No**
  `removeQueries`: quitar los datos de un observador montado lo manda a cargar y a pedir de nuevo →
  404 → parpadea "No encontramos esta área" antes de navegar; `refetch` activo haría lo mismo.
  `onError`: si es timeout, la misma invalidación. Sin navegación en el hook.
- `components/molecules/DeleteAreaDialog.tsx`, hermano de `DeletePersonalProjectDialog` (puro,
  controlado): props `open`, `areaName`, `hasSubareas`, `onConfirm`, `onOpenChange`, `isPending`,
  `errorMessage: string | null` (alerta `role="alert"`). Bloquea cerrar mientras está pendiente.
- `AreaDetail.tsx`: botón "Eliminar área" en el encabezado junto al `<h1>` (fila flex), sólo si
  `useCan("crear_editar_eliminar_areas")`. Confirmar →
  `mutate({ areaId }, { onSuccess: () => { setOpen(false); router.replace("/areas"); } })`. El error
  se muestra con `areaDeleteErrorMessage(mutation.error)`; se limpia (`mutation.reset()`) al reabrir.

### D6 — Frontend: grilla

- `lib/areas/areasSort.ts` (forma de `lib/sourcesSort.ts`): `AreaSortKey = "name" | "subareas" |
  "connection"`; `AREAS_COLLATOR = new Intl.Collator("es", { sensitivity: "base", numeric: true })`;
  primario `name` → collator, `subareas` → `subareas.length`, `connection` → `folders_linked_count`;
  signo por dirección; desempate `name` ascendente siempre y, como último desempate, `id` (dos
  nombres iguales en `base`, p. ej. "Ventas"/"ventas", no deben saltar entre renders). Devuelve un
  array nuevo. `toggleAreasSort(state, key)`: misma columna → invierte; otra → `asc`. Estado inicial
  `{ key: "name", direction: "asc" }` en `useState`, sin persistir.
- `components/molecules/SortHeaderButton.tsx`: extrae `SortControl` (`SourcesTable.tsx:172-189`) y
  `ariaSortFor` (`:290-296`) en forma genérica: `SortHeaderButton({ label, direction: "asc" | "desc" | null, onToggle })`
  y `ariaSortFor(sortable: boolean, direction)`. `SourcesTable` pasa a usarlos con su
  `toggleSourcesSort` de 3 estados intacto (la lógica de estados queda en cada tabla).
- `AreasList.tsx`: `sortAreas(filtered, …)` después del buscador y el filtro; los tres `<th>` con
  `aria-sort` y `SortHeaderButton`; la columna de la flecha sin `aria-sort`.

### Las tres preguntas

1. **¿Qué pierde el usuario?** Hoy no hay botón, y por API un Área con cualquier subárea terminaba
   en 500. Con el cambio pierde, **de forma irreversible**, las subáreas sin usuarios del Área
   borrada (el diálogo lo dice) y los grants del Admin sobre ella (sin objeto sin el Área). Un Área
   con link de Drive o con documentos —incluso borrados lógicamente— queda **imborrable** porque no
   existe ruta para desvincular ni para purgar: es la decisión del usuario, declarada. En la grilla,
   el orden inicial pasa de la collation de Postgres (`ORDER BY name`) al collator `es`; puede
   diferir en mayúsculas/acentos y es la mejora pedida. No hay "volver al orden del servidor" porque
   coincide con Nombre ascendente. Buscador y filtro no cambian.
2. **¿Y si la respuesta llega con el componente desmontado?** La navegación vive en el `onSuccess`
   **por llamada**, que TanStack no ejecuta si el observador se desmontó: no hay `router.replace`
   desde otra pantalla. La invalidación vive en el `onSuccess` **del hook**, que sí sobrevive, y es
   lo correcto: la lista tiene que dejar de mostrar el Área. El diálogo deshabilita confirmar
   mientras está pendiente, así que no hay un segundo `mutate` que descarte el callback del primero.
   Test: `test_delete_area_does_not_navigate_after_unmount`.
3. **¿Qué controles navegan a la URL que el cambio congela?** `/areas/{id}` deja de existir. Lo
   enlazan el nombre y la flecha de `AreaTableRow` (se van con la invalidación de `["areas"]`) y
   `RolesList` hacia `/roles-permissions/area/{id}` (también lee `useAreas`). `router.replace` impide
   volver atrás al detalle borrado; si igual se llega por URL, `AreaDetail` tiene su rama 404
   ("Puede que haya sido eliminada"). **Deuda declarada**: `RoleAreaDetail` no tiene rama 404; un
   marcador viejo a esa ruta muestra el error genérico.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **1.700 – 2.200** (adiciones + borrados) |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 (clúster 1, backend) → PR 2 (clústeres 2 y 3, frontend) |
| Delivery strategy | exception-ok |
| Chain strategy | **size-exception**, un solo MR a `dev` |

Decision needed before apply: No
Chained PRs recommended: Yes
Chain strategy: size-exception
400-line budget risk: High

**De dónde sale**: módulo de motivos + handler + ruta (~180), tests backend (~550: ocho ejes,
prioridad, subáreas, FK ajena, sonda, bloqueo, HTTP); tipos, textos, hook, diálogo, detalle (~300),
tests (~400); orden, encabezado extraído, lista (~150), tests (~250); specs y tasks (~500).

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| B1 | Conjunto cerrado y mapeo por restricción | PR 1 | `uv run pytest tests/unit/services/test_area_deletion.py --no-cov` | N/A: puro | Borrar `area_deletion.py` |
| B2 | Handler 409 con `type` y `code` | PR 1 | `uv run pytest tests/unit/test_rfc7807_handlers.py --no-cov` | N/A: app de prueba | Quitar handler y registro |
| B3 | Bloqueo + consulta única de ejes | PR 1 | `uv run pytest tests/integration/test_area_deletion.py tests/integration/test_areas_write_surface.py -m "not memory" --no-cov` | `docker version`; testcontainers, `mobeats_app` con RLS real | Volver a las tres consultas |
| B4 | Subáreas + red de seguridad | PR 1 | igual que B3 + `tests/unit/test_destructive_route_authorization.py` | Igual que B3; sonda FK como superusuario | Quitar el `DELETE subareas` y el `except` |
| F1 | Tipos y textos por `code` | PR 2 | `npm run test -- areaDeleteErrors $GUARDS` + `npm run typecheck` | N/A: puro | Borrar `areaDeleteErrors.ts` |
| F2 | Hook `useDeleteArea` | PR 2 | `npm run test -- useDeleteArea $GUARDS` | `QueryClient` real con espías | Borrar el hook |
| F3 | `DeleteAreaDialog` | PR 2 | `npm run test -- DeleteAreaDialog $GUARDS` | `jsdom` | Borrar el diálogo |
| F4 | Botón y cableado en `AreaDetail` | PR 2 | `npm run test -- AreaDetail $GUARDS` | `jsdom`; `unmount()` antes de resolver | Revertir `AreaDetail.tsx` |
| G1 | `areasSort` puro | PR 2 | `npm run test -- areasSort $GUARDS` | N/A: puro | Borrar `areasSort.ts` |
| G2 | `SortHeaderButton` extraído | PR 2 | `npm run test -- SourcesTable SortHeaderButton $GUARDS` | `jsdom` | Devolver el control a `SourcesTable.tsx` |
| G3 | Orden en `AreasList` | PR 2 | `npm run test -- AreasList $GUARDS` | `jsdom` | Revertir `AreasList.tsx` |

---

## Clúster 1 — Backend del borrado  *(sin dependencias; un batch, 4 unidades)*

`docker version` **antes** de empezar (nunca los puertos). **Checkpoint del orquestador al cerrar.**
Spec: `api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso` (MODIFIED),
`conversation-endpoints §radio-de-destruccion-…` (MODIFIED, sólo prosa del inventario).

**Unidad B1 — motivos**
- [x] 1.1 RED `tests/unit/services/test_area_deletion.py`:
      `test_area_in_use_priority_lists_the_eight_axes_in_spec_order`,
      `test_conversation_foreign_keys_map_to_conversaciones`,
      `test_any_other_or_missing_constraint_maps_to_en_uso`.
- [x] 1.2 GREEN: `application/services/area_deletion.py` (D1).

**Unidad B2 — handler**
- [x] 1.3 RED en `tests/unit/test_rfc7807_handlers.py`:
      `test_area_in_use_error_maps_to_409_with_its_type_and_code` (status, `type`, `code`, `detail`
      fijo, sin dígitos en el cuerpo; parametrizado por los nueve `code`).
- [x] 1.4 GREEN: handler, constante de `detail`, registro antes del catch-all, docstring (D2).
      *Commit*: `feat(api): motivo cerrado y tipado para el 409 de área en uso`

**Unidad B3 — ejes** *(depende de B1/B2)*
- [x] 1.5 RED: nuevo `tests/integration/test_area_deletion.py` (reusar los armadores de
      `test_areas_write_surface.py`): `test_delete_areas_blocked_by_a_subarea_with_users` (el
      usuario con `level_id` de **otra** Área o nulo, o el eje 1 lo tapa),
      `test_delete_areas_blocked_by_a_linked_drive_folder` (link sin verificar también),
      `test_delete_areas_blocked_by_documents_even_soft_deleted` (activo y borrado lógico, dos casos),
      `test_delete_areas_blocked_by_sync_state_or_history` (parametrizado por las cuatro tablas y por
      `suspended_from_collection_id`), `test_delete_areas_blocked_by_an_own_conversation_in_its_folder`,
      `test_delete_areas_blocked_by_an_area_scoped_conversation`,
      `test_delete_areas_reports_the_highest_priority_reason`,
      `test_delete_areas_locks_its_rows_before_evaluating_use` (listener `before_cursor_execute`;
      incluye `has_table_privilege(..., 'UPDATE')` de las cuatro tablas).
      En `test_areas_write_surface.py`: sumar la aserción de `code` a los cuatro `blocked_by_*`
      existentes (`:868,883,899,934`) y afirmar que todo sigue existiendo.
- [x] 1.6 GREEN: D3 en `delete_area`; borrar las tres constantes viejas (`:313-332`).

**Unidad B4 — subáreas y red de seguridad** *(depende de B3)*
- [x] 1.7 RED: `test_delete_areas_deletes_its_subareas_without_users` (hoy 500),
      `test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key` (sesión del
      admin, conversación de otro usuario; dos casos: carpeta y scope `area`; afirmar además que la
      consulta de ejes NO la vio, o el test no prueba la red),
      `test_delete_areas_maps_an_unknown_foreign_key_violation_to_en_uso` (sonda de D4);
      ampliar `test_delete_areas_without_use_returns_204` con los grants del Admin.
      `test_every_destructive_route_declares_its_containment` en el set, sin tocar.
- [x] 1.8 GREEN: D4 (`DELETE subareas`, `try` externo, 23503 por nombre). Docstring de
      `delete_area` y `responses` del 409.
      *Commit*: `fix(areas): el borrado de un área explica por qué se rechaza y nunca responde 500`

## Clúster 2 — Frontend del borrado  *(depende sólo del contrato del spec; 4 unidades)*

**Mismo batch que el clúster 3** (7 unidades, sin archivos compartidos; secuencial).
Spec: `areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo`.

- [x] 2.1 RED→GREEN F1: `AreaInUseCode` en `types/api.ts`; `lib/areas/areaDeleteErrors.ts` con
      `test_area_delete_error_message_has_one_text_per_code` (`tests/unit/lib/areaDeleteErrors.test.ts`;
      nueve `code`, 409 sin `code`, `code` desconocido, timeout, 500; anti-vacuidad: los nueve textos
      son distintos entre sí salvo el fallback).
- [x] 2.2 RED→GREEN F2 `lib/api/useDeleteArea.ts` (`tests/unit/lib/api/useDeleteArea.test.ts`):
      `test_use_delete_area_treats_404_as_already_deleted`,
      `test_use_delete_area_invalidates_on_timeout`, y la parte de caché de
      `test_delete_area_navigates_with_replace_and_invalidates_its_caches` (espía de
      `invalidateQueries`: `["areaDetail", id]` con `refetchType: "none"`; `removeQueries` **no** se llama).
- [x] 2.3 RED→GREEN F3 `DeleteAreaDialog.tsx`: `test_delete_area_dialog_shows_the_reason_and_stays_open`,
      sin confirmar no llama `onConfirm`, pendiente bloquea cerrar, texto de subáreas sólo con `hasSubareas`.
- [x] 2.4 RED→GREEN F4 `AreaDetail.tsx`: `test_area_detail_hides_delete_without_the_permission`,
      `test_delete_area_navigates_with_replace_and_invalidates_its_caches` (espía de `router.replace`,
      nunca `push`), `test_delete_area_does_not_navigate_after_unmount` (`unmount()` antes de resolver;
      su contraparte montada navega, para que una guarda que siempre corta no pase).
      *Commit*: `feat(areas): eliminar un área desde su detalle con el motivo del rechazo`

## Clúster 3 — Orden de la grilla  *(sin dependencias; 3 unidades)*

Spec: `areas-folders-levels §la-lista-de-areas-se-ordena-por-cualquier-columna`.

- [x] 3.1 RED→GREEN G1 `lib/areas/areasSort.ts` (`tests/unit/lib/areasSort.test.ts`):
      `test_areas_default_order_is_name_ascending_accent_and_case_insensitive`,
      `test_areas_numeric_columns_sort_by_count_with_name_ascending_ties`, no muta la entrada,
      `toggleAreasSort` de dos estados.
- [x] 3.2 G2 refactor sin conducta nueva: `SortHeaderButton.tsx` (D6) con su test propio
      (`aria-hidden` del ícono, nombre accesible estable); `SourcesTable.tsx` lo usa.
      `SourcesTable.test.tsx` y `SourcesTableSection.test.tsx` **sin tocar** y verdes.
- [x] 3.3 RED→GREEN G3 `AreasList.tsx`: `test_areas_list_sort_header_toggles_and_respects_the_filter`.
      *Commit*: `feat(areas): la lista de áreas se ordena por cualquier columna`

## Clúster 4 — Gates, suite completa y mutación  *(último, contra el código que se embarca)*

- [x] 4.1 `docker version` y `KB_REQUIRE_INTEGRATION=1`. Gates estáticos verbatim del CI:
      `ruff check`, `ruff format --check`, `mypy` (mirar dónde quedó cada `# type: ignore` del
      registro de handlers), import-linter (`area_deletion.py` no importa `api` ni
      `infrastructure`), `npm run lint`, `npm run typecheck`.
      *Evidencia*: `ruff check` / `ruff format --check` / `mypy src` / `npm run lint` / `npm run typecheck`
      verdes en el lote post-4R; `lint-imports` 3 contratos kept. Ver `apply-progress.md` §"Suites completas".
- [x] 4.2 **Suite completa UNA vez** (el orquestador, en background): backend partido por lista
      ordenada de archivos, `--no-cov`, con los archivos de techo de memoria aparte; frontend
      después, nunca en paralelo. Contar archivos que reportaron aserciones, no sólo el exit code.
      *Evidencia*: backend (`--no-cov`, `KB_REQUIRE_INTEGRATION=1`, partido + memory aparte)
      2081 + 321 + 238 + 298 + 16 = **2954 passed, 1 skip deliberado, 0 failed**; frontend
      `test:coverage` **183/183 archivos, 1794 passed + 2 skip**, statements 92,58% / branches 86,88%;
      Playwright **21 passed**.
- [x] 4.3 **Mutación obligatoria** (guard de borrado). Muerte por **aserción** (`rc == 1`, no 2):
      - cada una de las ocho ramas `EXISTS`, quitada de a una → muere su test de eje;
      - intercambiar dos ramas adyacentes del `CASE` (1↔5 como mínimo) → muere el de prioridad;
      - quitar `deleted_at` del alcance (filtrar activos) → muere el de documentos;
      - quitar `suspended_from_collection_id` del eje 7 → muere su caso;
      - mapear `conversations_*_fkey` a `en_uso` → muere el de FK ajena; quitar el `except` → 500;
      - quitar el `DELETE subareas` → muere el de subáreas;
      - quitar el `FOR UPDATE` → muere el de bloqueo;
      - quitar el registro del handler → muere el HTTP;
      - frontend: `refetchType: "none"` → refetch, y `replace` → `push` → mueren sus tests.
- [x] 4.4 Higiene: backup re-tomado antes de cada ronda y verificado por hash; revertir con `cp`,
      jamás `git checkout --`.
- [x] 4.5 `task ci:validate`. Commits convencionales en español, sin atribución de IA. Push, PR y
      merge son del usuario.
      *Evidencia*: `task ci:validate` rc 0, sin citas nuevas colgadas.

---

## Para el archive

- `api-endpoints:32` (mapa de procedencia): sumar "Modificado por `areas-eliminar-y-ordenar`".
- Re-grepear las citas por número de línea de los tres specs **después** de fusionar.
- Grepear en `openspec/specs/` cada nombre de test citado por los tres deltas.
- **Tests que cambian de conducta sin renombrarse**: los cuatro `test_delete_areas_blocked_by_*`
  existentes (suman `code`) y `test_delete_areas_without_use_returns_204` (suma grants del Admin).
- Las citas "comparte propiedad con `test_delete_areas_blocked_by_an_assigned_user`" (y hermanas) del
  requirement viejo no resolvían contra el código; el MODIFIED ya no las arrastra.

## Advertencias de escritura que aplican a todo apply

- Finales de línea mezclados **por archivo**: `io.open(..., newline="")`, y `git diff --stat`
  proporcional al cambio.
- Un reemplazo que no matchea se ve igual que uno exitoso: `assert` sobre el match.
- Un grep truncado con `head` se ve igual que uno completo: barrido de verificación después y sin `head`.
