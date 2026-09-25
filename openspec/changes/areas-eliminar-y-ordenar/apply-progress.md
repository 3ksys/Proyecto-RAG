# Apply progress: areas-eliminar-y-ordenar

Modo: **Strict TDD**. Clúster 1 (backend, B1–B4) completo: 8/8 tareas. Clústeres 2 y 3
(frontend, F1–F4 y G1–G3) completos: 7/7 tareas. Clúster 4 (gates) pendiente.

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
