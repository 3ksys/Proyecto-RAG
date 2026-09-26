# Apply progress: areas-eliminar-y-ordenar

Modo: **Strict TDD**. Clúster 1 (backend, B1–B4) completo: 8/8 tareas. Clústeres 2 y 3
(frontend, F1–F4 y G1–G3) completos: 7/7 tareas. Clúster 4: 4.3 (mutación) y 4.4 (higiene)
hechos; 4.1, 4.2 y 4.5 hechos por el orquestador (ver §"Suites completas" al final). Lote post-4R hecho (al final).

Todos los comandos desde `apps/backend`. Integración con `KB_REQUIRE_INTEGRATION=1`,
`-m "not memory" --no-cov`, salida a archivo y rc leído sin pipe. `docker version` → server 28.1.1.

## Work Unit Evidence

| Unidad | Commit | Comando dirigido | Resultado exacto | Runtime | Límite de rollback |
|---|---|---|---|---|---|
| B1 | `92c912e` | `uv run pytest tests/unit/services/test_area_deletion.py --no-cov -q` | RED: rc=2, `ModuleNotFoundError: mobeats_kb.application.services.area_deletion`. GREEN: rc=0, `10 passed` | N/A: módulo puro, sin I/O | Borrar `application/services/area_deletion.py` y su test |
| B2 | `92c912e` | `uv run pytest tests/unit/test_rfc7807_handlers.py tests/unit/services/test_area_deletion.py --no-cov -q` | RED: rc=1, `9 failed, 18 passed` — `Expected status 409, got 500` (cae en el catch-all). GREEN: rc=0, `37 passed` | N/A: app FastAPI de prueba con los handlers reales | Quitar `_area_in_use_error_handler`, `_AREA_IN_USE_DETAIL` y su `add_exception_handler` |
| B3 | `6073140` | `uv run pytest tests/integration/test_area_deletion.py tests/integration/test_areas_write_surface.py -k "delete_areas or deletion" -m "not memory" --no-cov -q` | RED: rc=1, `17 failed, 3 passed` — ejes 4/6/7/8: `got 500`; eje 5: `got 204`; los 4 `blocked_by_*` existentes: `'about:blank' == …area-in-use`; bloqueo: `no statement locking areas`. GREEN: rc=0, `20 passed` | testcontainers `pgvector/pgvector:pg16`; peticiones como `mobeats_app` (verificado `current_user`, `rolsuper=false`, `rolbypassrls=false`) | Volver a las tres constantes `_AREA_HAS_*` y al `HTTPException(409)` |
| B4 | (este commit) | igual que B3 + `tests/unit/test_destructive_route_authorization.py`, `-k "delete_areas or deletion or destructive"` | RED: rc=1, `4 failed, 25 passed` — subáreas sin usuarios `got 500`; conversación ajena (carpeta y scope `area`) `got 500` **después** de afirmar que la evaluación devolvió `None`; sonda FK `got 500`. GREEN: rc=0, `29 passed` | Igual que B3; tabla sonda creada y borrada como owner | Quitar `_DELETE_AREA_SUBAREAS_SQL`, el `try/except IntegrityError` y `_sqlstate` |

Set dirigido final sobre todos los archivos tocados (rc=0, `124 passed`):
`test_area_deletion.py` (integración y unit), `test_areas_write_surface.py` completo,
`test_openapi_contract.py`, `test_destructive_route_authorization.py`, `test_rfc7807_handlers.py`,
`test_areas_router.py`.

Gates estáticos verbatim de `lint:backend` (`.gitlab/ci/lint.yml`): `ruff check .` rc=0,
`ruff format --check .` rc=0 (454 archivos), `mypy src` rc=0 (204 archivos), `lint-imports` rc=0
(3 contratos kept).

## TDD Cycle Evidence

| Tarea | RED | GREEN | REFACTOR |
|---|---|---|---|
| 1.1/1.2 | import falla (rc=2; módulo nuevo) | 10 passed | — |
| 1.3/1.4 | 9 × 500 por aserción (rc=1) | 37 passed | tabla del docstring del módulo y lista numerada de `register_exception_handlers` |
| 1.5/1.6 | 17 fallos por aserción (rc=1) | 20 passed | predicados sin f-string (CTE `area_folders`) para `S608`; un solo `noqa: S608` justificado en la composición |
| 1.7/1.8 | 4 fallos por aserción (rc=1) | 29 passed | docstring de `delete_area` y `responses={409}` con el conjunto de `code` |

## Decisiones y desvíos

- **Commits por unidad** (pedido del orquestador) en vez de los dos commits de `tasks.md`: B1+B2 juntos
  (así lo agrupa `tasks.md` y comparten el contrato), B3 y B4 separados.
- `test_delete_areas_without_use_returns_204` ampliado: pasó en verde desde el principio, porque los
  grants del Admin ya se borraban (`DELETE level_area_access WHERE area_id`). No es RED: fija conducta
  existente. Afirma además que los grants existían antes (no vacuidad).
- La prueba de que la red atrapa la conversación ajena ejecuta `_AREA_IN_USE_SQL` como `mobeats_app`
  con los GUC del admin y exige `None` antes del `DELETE`.
- Los dos nombres de FK de `conversations` quedan probados contra la base real: si no coincidieran, la
  red devolvería `en_uso` y el test de conversación ajena fallaría.
- Citas por número de línea corridas por las inserciones, corregidas:
  `openspec/specs/areas-folders-levels/spec.md` (`areas.py:265-277` → `:271-283`) y el delta
  `conversation-endpoints` (`areas.py:351` → `:434`).

## Pendiente para gates (clúster 4)

- Mutación obligatoria (4.3). Las mutaciones de ramas del `CASE` se hacen sobre
  `_AREA_IN_USE_PREDICATES`/`AREA_IN_USE_PRIORITY`; el orden vive en la tupla.
- Suite completa una vez.
- `test_destructive_route_authorization.py`: el texto `why` de `DELETE /areas/{area_id}` sigue
  nombrando tres ejes y el de `/subareas` sigue atribuyendo el NULL a `ON DELETE SET NULL`. No se
  tocó (el brief pide dejarlo intacto); el test no compara ese texto, pero la prosa ya no es cierta.

---

# Clústeres 2 y 3 — frontend

Comandos desde `apps/frontend`, cwd con `C:/` mayúscula. Cada corrida de vitest lleva el set
transversal (`token-ledger`, `token-contrast`, `tokens`, `no-light-mode-tokens`,
`no-hardcoded-colors`, `no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`,
`native-control-themed-background`, `admin-screens-subject-gate`, `text-field`) más
`SourcesTable.test.tsx` y `SourcesTableSection.test.tsx` = 12 archivos base. Reporter JSON; un
archivo cuenta como ejecutado sólo si reportó ≥1 aserción. `--maxWorkers=2`.

## Work Unit Evidence

| Unidad | Commit | Dirigido (además de la base) | Resultado exacto | Runtime | Límite de rollback |
|---|---|---|---|---|---|
| F1 | `bf87697` | `areaDeleteErrors` | RED: rc=1, 13 archivos / 12 con aserciones, el nuevo no resuelve `@/lib/areas/areaDeleteErrors`. GREEN: rc=0, 13/13, 129 passed. `npm run typecheck` rc=0 | N/A: puro | Borrar `areaDeleteErrors.ts`, su test y `AreaInUseCode` |
| F2 | `170589a` | `useDeleteArea` | RED: rc=1, 13/12, módulo inexistente. GREEN: rc=0, 13/13, 130 passed. Sonda: quitar `refetchType: "none"` (con la aserción de argumentos quitada en una copia) → muere por conducta (`isInvalidated` false: el detalle se volvió a pedir) | `QueryClient` real, observador montado de `["areaDetail", id]`, `apiClient` doblado | Borrar el hook y su test |
| F3 | `bcaee38` | `DeleteAreaDialog` | RED: rc=1, 13/12, módulo inexistente. GREEN: rc=0, 13/13, 131 passed | jsdom | Borrar el diálogo y su test |
| F4 | `1ead397` | `AreaDetail.test` (+ vecinos `areas-pages`, `roles-permissions-area-page`, `LinkFolderModal`) | RED: rc=1, 13/13, **6 failed por aserción** (botón inexistente, `useCan` no consultado). GREEN: rc=0, 13/13, 140 passed. Vecinos: `areas-pages` falló (`invariant expected app router to be mounted`) → se le agregó el doble de `next/navigation`; luego 15/15, 137 passed. Sondas: navegar con `mutateAsync().then` → muere `does_not_navigate_after_unmount`; `replace`→`push` → mueren los dos de navegación. `typecheck` y `lint` rc=0 | jsdom; `useDeleteArea` REAL con `apiClient` doblado; `unmount()` antes de resolver una promesa diferida | Revertir `AreaDetail.tsx` y los dos tests |
| G1 | `481f0fd` | `areasSort` | RED: rc=1, 13/12, módulo inexistente. GREEN: rc=0, 13/13, 130 passed | N/A: puro | Borrar `areasSort.ts` y su test |
| G2 | `58ee7f3` | `SortHeaderButton`, `sources-page`, `SourcesPanel` | RED: rc=1, módulo inexistente. GREEN: rc=0, 15/15, 169 passed, con `SourcesTable.test.tsx` y `SourcesTableSection.test.tsx` **sin tocar** | jsdom | Devolver `SortControl`/`ariaSortFor` a `SourcesTable.tsx` |
| G3 | (este commit) | `AreasList.test`, `areas-pages`, `areasSort`, `SortHeaderButton` | RED: rc=1, 13/13, **3 failed por aserción** (orden del servidor, sin botón de columna). GREEN: rc=0, 16/16, 150 passed | jsdom | Revertir `AreasList.tsx` y el bloque nuevo del test |

Corrida final sobre todo lo tocado + vecinos (`sources-page`, `DriveSyncEventsTable*`, etc.):
rc=0, **25 archivos, 25 con aserciones, 229 passed**. `npm run typecheck` rc=0, `npm run lint`
rc=0 (verbatim de `lint:frontend`). Los diez nombres de test citados por el delta
`areas-folders-levels` resuelven, uno por archivo.

## TDD Cycle Evidence

| Tarea | RED | GREEN | REFACTOR |
|---|---|---|---|
| 2.1 | import falla (módulo nuevo) | 4 tests | textos a voseo en `tasks.md` §D5 |
| 2.2 | import falla | 5 tests | — |
| 2.3 | import falla | 6 tests | — |
| 2.4 | 6 fallos por aserción | 6 tests nuevos + 9 existentes | `render` local con `QueryClientProvider` (los existentes no cambian de cuerpo); firma del doble de `ApiError` alineada a la real para `tsc` |
| 3.1 | import falla | 5 tests | — |
| 3.2 | import falla | 4 tests; `SourcesTable*` sin tocar y verdes | `SortControl` queda como adaptador de 3 estados sobre `SortHeaderButton` |
| 3.3 | 3 fallos por aserción | 3 tests nuevos + 9 existentes | — |

## Decisiones y desvíos (clústeres 2 y 3)

- **Textos en voseo** (convención de la app) en vez del "español neutro, sin imperativos" de
  §D5; la tabla de `tasks.md` se reescribió en F1 con los textos reales. El delta del spec no fija
  textos, así que no cambió.
- `test_delete_area_navigates_with_replace_and_invalidates_its_caches` vive en
  `AreaDetail.test.tsx` y cubre navegación **y** caché con el hook real; el hook tiene además su
  propio test de caché por conducta (`..._marks_the_detail_stale_without_refetching`).
- Commits por unidad (7) en vez de los dos de `tasks.md`.
- `areas-pages.test.tsx` (existente) necesitó el doble de `next/navigation`: `AreaDetail` ahora usa
  `useRouter`. No cambia ninguna aserción.
- Último desempate del orden por `id` (lo pide §D6; el spec no lo menciona, no lo contradice).
- `SortHeaderButton` recibe `direction: "asc" | "desc" | null`; `ariaSortFor(sortable, direction)`.
  Nada en `openspec/specs/` nombra `SortControl` ni `ariaSortFor` (barrido: 0).

## Pendiente para gates (clúster 4)

- Mutación frontend de 4.3 contra el código final (`refetchType: "none"`, `replace`→`push`); las
  sondas de arriba son de apply, no sustituyen a las del gate.
- Suite completa del frontend una vez.

---

# Lote post-4R

Arreglos de las 7 filas `info` de `reviews/ledger.md` y de la nota de risk, sobre `2b592e6`. No es
una transacción de corrección (el ledger no tenía severos): son mejoras que el orquestador pidió,
con la columna `estado` agregada al ledger. Backend con `KB_REQUIRE_INTEGRATION=1`, `--no-cov`,
salida a archivo y rc leído sin pipe; vitest desde cwd `C:\` mayúscula (PowerShell), reporter JSON
y conteo de archivos con aserciones.

| Fila | Commit | Qué cambió | Evidencia |
|---|---|---|---|
| READABILITY-001 / RELIABILITY-003 | `074b2fb` | `why` de `DELETE /areas/{area_id}` con los 8 ejes + `en_uso`, subáreas sin usuarios borradas, sin cascada a contenido/acceso/usuarios; `why` de `DELETE /subareas/{subarea_id}` con el `UPDATE` explícito del handler (la FK no declara `ON DELETE`). Alineado con el inventario del delta `conversation-endpoints` | `test_destructive_route_authorization.py` rc=0, 5 passed; ruff check/format rc=0 |
| READABILITY-002 | `c678891` | `acceso_propio`: "un Nivel de esta área tiene accesos configurados, sobre esta u otras áreas. Quitalos desde Roles y permisos y volvé a intentar." La tabla de `tasks.md` §D5 se actualizó igual | RED: rc=1, 11/11 archivos con aserciones, falla por aserción el regex nuevo. GREEN: rc=0, 13/13, 93 passed (con `$GUARDS` y `DriveSyncEventsTable`) |
| READABILITY-003 | `91dc272` | Comentario de `DriveSyncEventsTable.tsx` apunta a `SortHeaderButton.tsx` | misma corrida GREEN |
| RELIABILITY-002 | `c2b12ea` | En timeout, `["areaDetail", id]` se invalida con `refetchType: "active"`; el éxito sigue en `"none"`. El test de timeout monta un observador del detalle: el refetch corre y su 404 queda como `error.status === 404` (lo que `AreaDetail` lee para mostrar "No encontramos esta área. Puede que haya sido eliminada"). Test nuevo `test_use_delete_area_timeout_refetch_keeps_the_detail_when_the_area_survived`: si el Área sigue, el detalle conserva datos y nunca pasa a `isLoading` | RED: rc=1, 11/11, 2 fallos por aserción. GREEN: rc=0, 14/14, 104 passed (`useDeleteArea`, `AreaDetail.test`, `areas-pages` + `$GUARDS`) |
| RELIABILITY-001 | `c158ed3` | Los dos tests de conversación propia afirman `_axes_seen_by(...) == "conversaciones"` antes del DELETE | Mutante B08 muere; control B08 contra los tests de `2b592e6` **sobrevive** (2 passed): la aserción nueva es la que lo mata |
| RELIABILITY-004 | `c158ed3`, `ec3dedf` | `test_delete_areas_makes_a_concurrent_writer_wait_for_its_row_locks[deleted|in_use]`: el DELETE real (TestClient, `mobeats_app` bajo RLS) se detiene con un listener `after_cursor_execute` tras su último lock; un escritor `mobeats_app` asigna un usuario a un Nivel del Área; desde una conexión `AUTOCOMMIT` se ve `wait_event_type = 'Lock'`; al liberar: `deleted` → 204 y el escritor termina en 23503 (nadie queda en un Nivel inexistente); `in_use` (documento borrado lógico) → 409 `documentos`, rollback y la asignación se completa. Escenario agregado al delta `api-endpoints` | rc=0, 4 passed; mutantes B15 y B15b mueren con "the concurrent writer MUST wait" |
| Nota de risk | `c7d2f22` | `delete_area(area_id: uuid.UUID)`, hacia SQL `str(area_id)`; `responses` suma el 422; escenario en el delta | RED: rc=1, 500 en vez de 422 (por aserción). GREEN: set dirigido rc=0, **129 passed** (`test_areas_router`, `test_openapi_contract`, `test_destructive_route_authorization`, `test_rfc7807_handlers`, `services/test_area_deletion`, `integration/test_area_deletion`, `test_areas_write_surface`) |

Gates estáticos (verbatim de `.gitlab/ci/lint.yml`): `ruff check .` rc=0, `ruff format --check .`
rc=0, `mypy src` rc=0 (204 archivos); `npm run lint` rc=0, `npm run typecheck` rc=0.
`lint-imports` no se re-corrió: ningún import de `src/` cambió.

**Deuda declarada**: las demás rutas `/areas/{area_id}` (subáreas, alias, link de carpeta, detalle)
y `/subareas/{subarea_id}` siguen tipadas `str` y responden 500 ante un id mal formado.

**Observación** (no bloquea): en producción las queries usan `retry` por defecto (3, backoff), así
que tras un timeout que sí borró, el 404 del refetch tarda unos segundos en llevar al estado "ya
no existe"; mientras tanto se ven los datos viejos, no un parpadeo.

# Mutación

`tasks.md` §4.3/§4.4, contra el código final (HEAD `ec3dedf`). Harness
`aeo-mutate.py` (scratchpad): backup `copy2` inmediatamente antes de cada mutante, sha256 antes y
después, reemplazo con conteo OK/MISS (los 28 dieron `OK`), revertido con copia desde el backup
(los 28 con hash igual). Muerte válida sólo por aserción: pytest `rc == 1` sin errores de
colección; vitest con todos los archivos reportando aserciones y un `AssertionError`. Los
mutantes de frontend corren sólo sus archivos objetivo (los guards transversales no pueden matar
estos mutantes y se corrieron en los GREEN de arriba).

| Mutante | Test que muere | Falla |
|---|---|---|
| B01 sin rama eje 1 | `test_delete_areas_blocked_by_assigned_user` | aserción: `en_uso` en vez de `usuario_asignado` |
| B02 sin rama eje 2 | `..._blocked_by_own_grant`, `..._own_level_granted_to_another_area` | aserción: **204** (los grants propios se borran en cascada) |
| B03 sin rama eje 3 | `..._blocked_by_cross_area_grant` | aserción: 204 |
| B04 sin rama eje 4 | `..._blocked_by_a_subarea_with_users` | aserción: `en_uso` |
| B05 sin rama eje 5 | `..._blocked_by_a_linked_drive_folder` | aserción: 204 |
| B06 sin rama eje 6 | `..._blocked_by_documents_even_soft_deleted` (2) | aserción: `en_uso` |
| B07 sin rama eje 7 | `..._blocked_by_sync_state_or_history` (5) | aserción: `en_uso` |
| B08 sin rama eje 8 | `..._own_conversation_in_its_folder`, `..._area_scoped_conversation` | aserción: la evaluación devolvió `None` |
| B08-control (tests de `2b592e6`) | — | **sobrevive**, 2 passed: era RELIABILITY-001 |
| B09 prioridad 1↔5 | `..._reports_the_highest_priority_reason` | aserción: `carpeta_drive` |
| B10 documentos sólo activos (`deleted_at IS NULL`) | `..._documents_even_soft_deleted[soft_deleted]` | aserción: `en_uso` (el activo pasa) |
| B11 sin `suspended_from_collection_id` | `..._sync_state_or_history[drive_file_state_suspended_from]` | aserción: `en_uso` |
| B12 FK de conversaciones → `en_uso` | `..._another_owners_conversation_via_the_foreign_key` (2) | aserción: `en_uso` |
| B13 sin `except` | FK ajena (2) + `..._unknown_foreign_key_violation_to_en_uso` | aserción: 500 |
| B14 sin `DELETE subareas` | `..._deletes_its_subareas_without_users` | aserción: 409 en vez de 204 |
| B15 sin `FOR UPDATE` (los cuatro) | `..._concurrent_writer_wait_for_its_row_locks` (2) | aserción: el escritor no esperó |
| B15b sin `FOR UPDATE` sólo en Niveles | ídem (2) | ídem |
| B16 handler desregistrado | `test_area_in_use_error_maps_to_409_with_its_type_and_code` (9) | aserción: 500 |
| B17 `uuid.UUID` → `str` | `test_delete_areas_malformed_area_id_returns_422_...` (3) | aserción: 500 |
| F01 éxito con refetch activo | `useDeleteArea` (2) + `AreaDetail` (2) | aserción sobre los argumentos de `invalidateQueries` |
| F08 timeout con `"none"` | `test_use_delete_area_invalidates_on_timeout`, `..._keeps_the_detail_when_the_area_survived` | aserción: argumentos; `queryFn` llamado 1 vez en vez de 2 |
| F02 `replace` → `push` | los dos de navegación de `AreaDetail` | aserción |
| F03 navegación con `mutateAsync().then` | `test_delete_area_does_not_navigate_after_unmount` | aserción: navegó desmontado |
| F04 `code` desconocido sin fallback | `..._falls_back_to_en_uso_for_missing_or_unknown_code` | aserción: `undefined` |
| F05 sin `sensitivity: "base"` | `test_areas_sort_equal_names_are_stable_by_id_in_both_directions` | aserción |
| F06 sin `numeric` | `test_areas_default_order_is_name_ascending_accent_and_case_insensitive` | aserción: "Área 10" antes de "Área 2" |
| F07 sin desempates | numéricos con empate + iguales por id | aserción |
| F07b sin desempate por id | iguales por id | aserción |

**Sobrevivientes: 0** (fuera del control B08, que tiene que sobrevivir).

**Observación de F05**: `test_areas_default_order_is_name_ascending_accent_and_case_insensitive` NO
muere al quitar `sensitivity: "base"`; lo mata sólo el test de nombres iguales por id. El
collator `es` ya ignora acentos y mayúsculas en el nivel primario, así que la sensibilidad sólo se
observa en empates. El contrato está cubierto, pero el nombre del primer test promete más de lo
que su aserción puede distinguir.

# Suites completas (clúster 4: 4.1, 4.2, 4.5)

Corridas por el orquestador contra el código final del lote post-4R (último commit de código
`c7d2f22`; los posteriores tocan sólo `openspec/` y métricas). Una sola vez por cambio, backend y
frontend en serie, nunca en paralelo.

| Suite | Configuración | Resultado |
|---|---|---|
| Backend | `--no-cov`, `KB_REQUIRE_INTEGRATION=1`, partida por lista ordenada de archivos; los dos archivos de techo de memoria aparte | 2081 + 321 + 238 + 298 + 16 = **2954 passed, 1 skip deliberado, 0 failed** |
| Frontend | `npm run test:coverage` | **183/183 archivos, 1794 passed + 2 skip**; statements 92,58% / branches 86,88% (gate 80) |
| E2E | Playwright completo | **21 passed** |
| Estáticos | `ruff check`, `ruff format --check`, `mypy src`, `npm run lint`, `npm run typecheck` (lote post-4R); `lint-imports` | verdes; `lint-imports` 3 contratos kept |
| CI | `task ci:validate` | rc 0, sin citas nuevas colgadas |

Con `KB_REQUIRE_INTEGRATION=1` un salteo de integración es un fallo, así que el skip único es el
deliberado y no un test de integración salteado por falta de daemon.
