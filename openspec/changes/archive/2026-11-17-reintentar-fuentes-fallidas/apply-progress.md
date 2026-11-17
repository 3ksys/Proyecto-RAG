# Apply progress — `reintentar-fuentes-fallidas`

## Lote 1 — backend (tareas 1.1-1.11): COMPLETO

Modo: **Strict TDD**. Docker arriba (`docker version` → server 28.1.1). Integración siempre con
`KB_REQUIRE_INTEGRATION=1`. Salidas de cada corrida redirigidas a archivo (sin pipes al runner);
exit code leído directamente.

### TDD Cycle Evidence

| Tarea | RED (observado) | GREEN | Triangulación / refactor |
|---|---|---|---|
| 1.1 | `pytest tests/unit/test_retry_failed_source_use_case.py` → rc=2, `ModuleNotFoundError: mobeats_kb.application.services.failure_codes` (símbolo ausente) | mismo + los 5 importadores reapuntados → rc=0, 64 passed | test pinea los dos lados de la partición (6 reintentables, 6 no) |
| 1.2 | n/a (solo comentarios/docstrings) | ruff limpio | — |
| 1.3 | n/a (interfaz); su RED es el de 1.4 | — | doble de `test_source_naming.py` implementa los 3 abstractos |
| 1.4 | `KB_REQUIRE_INTEGRATION=1 pytest tests/integration/test_source_repository_retry.py` → rc=1, `TypeError: Can't instantiate abstract class SQLASourceRepository without ... 'find_retry_candidate', 'requeue_failed', 'restore_failed'` | rc=0, 1 passed | 4 filas, una por predicado (failed / completed / soft-deleted / otra colección) |
| 1.5 | `pytest tests/unit/test_retry_failed_source_use_case.py` → rc=2, `ModuleNotFoundError: ...use_cases.retry_failed_source` (símbolo ausente) | rc=0, 16 passed | + 5 parametrizaciones de código, ausente/otra colección, no-failed ×3, carrera de estado, carrera de diagnóstico (guarda), código inclasificable/sin diagnóstico. Mutación de control `.info`→`.debug`: rc=1, `assert 0 == 1` (muere por aserción); restaurado con `cp`, hash verificado |
| 1.6 | `KB_REQUIRE_INTEGRATION=1 pytest tests/integration/test_retry_source_endpoint.py` → rc=1, **9 failed** por aserción (`404 == 202/409/503`, ruta ausente), 2 passed | rc=0, 11 passed | los 2 tests de 404 pasaban en RED por ausencia de la ruta (ver Riesgos). Mutación de control: quitar `collection_id`/`deleted_at` del `find_retry_candidate` → rc=1 por aserción (`500 == 404`); restaurado, hash verificado |
| 1.7 | cambios de guard pasan solos con la ruta ya creada; RED demostrado con M6 (`require_admin_subject()`→`require()` en la ruta nueva): rc=1, **2 failed** (`test_every_sources_and_drive_sync_route_requires_the_admin_subject`, `test_a_member_is_refused_on_every_sources_and_drive_sync_route[retry_source]`); restaurado, hash verificado | rc=0, 14 passed | anti-vacuidad ≥7 |
| 1.8 | `KB_REQUIRE_INTEGRATION=1 pytest tests/integration/test_reenqueue_failed_sources.py` → rc=1, `assert 'NOT_ELIGIBLE  <id>' in 'ELIGIBLE ... drive_fetch_failed ... REQUEUED ...'` | rc=0, 12 passed (5 integración, 4 existentes verdes + 7 unit CLI) | — |
| 1.9 | — | ver Gates | — |
| 1.10 | — | barrido sin `head`: 18 coincidencias, **0 importadores** del nombre viejo | — |
| 1.11 | — | unit rc=0 **332 passed**; integración rc=0 **256 passed, 0 skipped** | — |

### Gates (1.9, desde `apps/backend`, verbatim de `.gitlab/ci/lint.yml`)

| Comando | rc |
|---|---|
| `uv run ruff check .` | 0 |
| `uv run ruff format --check .` | 1 → `test_retry_source_endpoint.py` (una llamada que entraba en una línea); `ruff format` sobre ese archivo → re-check rc=0 (580 formatted). Sin `# type: ignore` en el archivo |
| `uv run mypy src` | 0 (254 source files) |
| `uv run lint-imports` | 0 (3 kept, 0 broken) |

### Set dirigido (1.11)

Lista determinista: todo `tests/**` que grepea `failure_code|SourceRepositoryPort|reenqueue_failed_sources|require_admin_subject|routers\.sources|retry_failed_source|source_repository`
(32 archivos de test, excluidos los `*memory_ceiling*`) + `tests/integration/test_sources_admin_subject_gate.py`.

- `uv run pytest --no-cov -q <16 unit>` → rc=0, 332 passed.
- `KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -q <16 integration + gate>` → rc=0, 256 passed, 0 skipped.

### Archivos

Nuevos (LF): `application/services/failure_codes.py`, `application/use_cases/retry_failed_source.py`,
`tests/unit/test_retry_failed_source_use_case.py`, `tests/integration/test_source_repository_retry.py`,
`tests/integration/test_retry_source_endpoint.py`.

Modificados (EOL preservado por archivo, verificado por bytes contra HEAD): router y schema de
sources, `ingest_document.py`, `sync_drive_corpus.py`, `reenqueue_failed_sources.py`, adapter y puerto
de sources, y 10 archivos de test (5 importadores del clasificador, `test_query_router_conversation.py`
—solo un comentario—, `test_source_naming.py`, los dos guards de ruta, el de reencolado).

### Decisiones de implementación (dentro del brief)

- **Unidad de trabajo sin infraestructura**: el caso de uso recibe `repository_scope`, un callable que
  devuelve un context manager async (una transacción con el GUC puesto; commit al salir limpio,
  rollback ante excepción). Lo construyen el router y el comando. Lectura del candidato, flip+guarda,
  y restauración tras fallo de encolado son **tres transacciones separadas**; el flip se confirma antes
  de encolar.
- **Guarda de carrera**: si el flip devuelve `None` → 409 (`SourceNotRetryableError`, sin escribir).
  Si el diagnóstico previo devuelto por el flip no es reintentable → `restore_failed` en la misma
  transacción del flip (se confirma el estado restaurado) y 409.
- **Log INFO** en `mobeats_kb.application.use_cases.retry_failed_source`: `org_id`, `collection_id`,
  `source_id` (canónicos, de la fila), `previous_failure_code`, `job_id`. Nunca diagnóstico, nombre ni
  `config`. Test contra el logger raíz real con `configure_logging("INFO")`.
- **`build_ingest_payload`** vive en el caso de uso; el del comando delega en él (el test unit del
  contrato CLI sigue verde sin cambios).
- **Comando**: conserva su SQL de **selección** (filtrada por `org_id`); borra el de flip/restore,
  `QueueLike`, y el import de `api/`. La allowlist se aplica en `select_sources` para ambos selectores,
  después del filtro `--failure-code`. Las escrituras pasan por el caso de uso con
  `SQLASourceRepository` y `set_config` local por transacción.
- 503 del endpoint loguea `WARNING` con `org_id`/`source_id` y la excepción causa.

### Riesgos / desvíos

- **1.6**: los dos tests de 404 (`..._unparseable_unknown_deleted_or_foreign_collection_source`,
  `..._another_org`) pasaban en RED porque la ruta no existía (404 del router). Uno se probó
  discriminante con mutación (predicados de `find_retry_candidate` → muere). El de otra org depende de
  RLS: la colección ajena está en el conjunto resuelto del llamante a propósito, así que sin RLS el
  `find_retry_candidate` (id + colección) la encontraría y respondería 202; no se mutó RLS.
- **1.7**: el RED de los guards se observó por mutación M6 y no por ausencia, porque la ruta se creó en 1.6.
- Fase 3 (mutación) **no** se corrió salvo los tres controles anotados arriba; corresponde al final.

## Lote 2 — frontend (tareas 2.1-2.9): COMPLETO

Modo: **Strict TDD**. Vitest corrido siempre desde `C:/Users/...` (letra de unidad en mayúscula,
verificado con `pwd -W`), salida redirigida a archivo del scratchpad con prefijo `b2-`, sin pipes al
runner; exit code leído directo. Los archivos existentes son CRLF en el árbol de trabajo
(`i/lf w/crlf`, `core.autocrlf=true`): se editaron con un reemplazo que preserva el EOL por archivo
(conteo OK/MISS con `assert` por reemplazo) y se verificó por bytes que no queda ningún LF suelto. Los
dos archivos nuevos son LF.

### TDD Cycle Evidence

| Tarea | RED (observado) | GREEN | Triangulación / refactor |
|---|---|---|---|
| 2.1 | `vitest run tests/unit/SourceList.test.tsx` → exit 1, **11 failed** por aserción: mirror (`RETRYABLE_FAILURE_CODES is not iterable`, símbolo ausente), `it.each` en 5 códigos reintentables (`expected '…' to match /reintentar/i`), persistence/timeout/orphaned/enqueue/embedding por `/reintentar/` o `not /sobrescribir|subirlo de nuevo/` | exit 0, 43 passed | el `it.each` de `persistence_failed` ya pasaba en RED (su copia vieja decía "para reintentar"); por eso el test de `persistence_failed` además exige la ausencia de `/sobrescribir/`, que sí fallaba. El `it.each` también exige que cada código ≠ `unknown` no sea la copia genérica (si no, la rama negativa pasaría por la razón equivocada) |
| 2.2 | `vitest run tests/unit/components/SourceTableRow.test.tsx` → exit 1, **6 failed** (`Unable to find … "Reintentar Manual de ventas"`, `expected [ Array(7) ] to have a length of 8`) | exit 0, 70 passed | el `it.each` negativo (12 casos) pasa en RED por construcción; su control positivo (el botón `Eliminar` de la misma celda está) impide que pase por falta de columna. Extras: botón habilitado sin spinner; 8ª celda vacía para fila no reintentable; retry+delete en una sola línea `flex-nowrap` |
| 2.3 | `vitest run tests/unit/lib/api/useRetrySource.test.ts` → exit 1, `Failed to resolve import "@/lib/api/useRetrySource"` (símbolo ausente) | exit 0, 4 passed | `QueryClient` real, solo `apiClient` doblado. Extras: invalidación tras desmontar el observer; `useRetryingSourceIds` lista solo las filas en vuelo (dos a la vez, una resuelve, la otra falla con 503) |
| 2.4 | `vitest run tests/unit/SourcesPanel.test.tsx` → exit 1, **5 failed** (`Unable to find … "Reintentar Manual de ventas"`) | exit 0, 31 passed | los 26 existentes siguen verdes con el `render` envuelto en `QueryClientProvider`. Extras: la alerta nombra el ÚLTIMO reintento; sin botón para quien no es sujeto Admin (pasa en RED por construcción, control positivo: la fila está). `test_a_retried_row_…` usa el `useSourcesOfCollections` REAL (`importActual`) |
| 2.5 | `vitest run tests/unit/components/SourcesFilterBar.test.tsx` → exit 1, **4 failed** (`Unable to find … "Actualizar fuentes"`) | exit 0, 14 passed | extras: habilitado sin spinner; se ofrece aunque `canCreateSource` sea falso |
| 2.6 | `vitest run tests/unit/app/sources-page.test.tsx` → exit 1, **3 failed**: `invalidateQueries … called 1 times, but got 0`, `expected 2 to be 4` (no hubo recarga), `Unable to find … "Reintentar Manual de ventas"` | 1ª corrida GREEN: exit 1, **1 failed** — `test_with_the_failed_filter_…`: `expected <select> to have value "failed", received "all"` (ver Riesgos: contradicción real, corregida). Tras la corrección: exit 0, 30 passed (+ `SourcesTableSection.test.tsx` 20 passed) | los tres tests corren `useSourcesOfCollections` y `useRetrySource` REALES contra el `QueryClient` propio de la página (capturado desde un `useCollections` doblado que llama a `useQueryClient()`); el de invalidación siembra `["collections"]`, `["supported-formats","proj-1"]`, `["areas"]` y un `["sources","proj-unmounted"]` inactivo que solo alcanza una invalidación por PREFIJO |
| 2.7 | n/a (solo comentario) | typecheck rc=0 | — |
| 2.8 | — | ver Gates | — |
| 2.9 | — | exit 0, **29 archivos / 478 tests passed, 0 failed, 0 skipped**; los 29 reportaron aserciones (reporter JSON) | — |

### Gates (2.8, desde `apps/frontend`, verbatim de `lint:frontend` en `.gitlab/ci/lint.yml`)

| Comando | rc |
|---|---|
| `npm run lint` | 0 (`✔ No ESLint warnings or errors`) |
| `npm run typecheck` | 2 → `SourcesFilterBar.test.tsx(83,10) TS2739` (el `ControlledWrapper` no pasaba los props nuevos, ahora requeridos); corregido → rc=0 |
| `npm run typecheck:e2e` | 0 |

`lint:frontend` no corre prettier ni otro chequeo de formato.

### Set dirigido (2.9)

`npx vitest run --reporter=default --reporter=json --outputFile.json=<scratchpad>/b2-targeted.json <29 archivos>`
→ exit 0, `Test Files 29 passed (29)`, `Tests 478 passed (478)`. Conteo desde el JSON: 29 archivos,
29 con al menos un test pasado (ningún archivo sin arrancar).

Archivos: los de 2.1-2.6, `SourcesPanel.retry-integration.test.tsx`, `SourcesTable.test.tsx`,
`SourcesTableSection.test.tsx`, `useDeleteSource.test.ts`; todo test que nombra los módulos tocados
(`admin-screens-subject-gate`, `drive-sync-log-page`, `DeleteConfirmDialog`, `DuplicateNameDialog`,
`SortHeaderButton`, `SourceSyncStateRefresh`, `table`, `sourcesFilter`, `sourcesSort`, `sourcesView`,
`no-app-shell-page-gutter`); y los guards transversales `token-ledger`, `components/text-field`,
`token-contrast`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, más
`no-viewport-width-in-app`, `tokens` y `native-control-themed-background`.

### Archivos

Nuevos (LF): `lib/api/useRetrySource.ts`, `tests/unit/lib/api/useRetrySource.test.ts`.

Modificados (CRLF preservado, 0 LF sueltos verificado por bytes): `SourceList.tsx`,
`SourceTableRow.tsx`, `SourcesTable.tsx`, `SourcesTableSection.tsx`, `SourcesFilterBar.tsx`,
`SourcesPanel.tsx`, `app/(app)/sources/page.tsx`, `types/api.ts`, y los tests `SourceList`,
`SourceTableRow`, `SourcesPanel`, `SourcesFilterBar`, `sources-page`.
`git diff --stat -- apps/frontend`: 13 archivos, +1120 / −87 (proporcional; ~65% tests).

### Decisiones de implementación (dentro del brief)

- **Allowlist**: `RETRYABLE_FAILURE_CODES` (`ReadonlySet`) e `isRetryableFailure()` exportados desde
  `SourceList.tsx`, único lugar; `SourceTableRow` importa el predicado.
- **Fila**: «Acciones» se renderiza si hay `onRequestDelete` **o** `onRequestRetry`; la celda pasó de
  `w-[72px]` a `w-[104px]` (fila y header). Botón de ícono `RotateCcw`, `aria-label`
  `Reintentar {nombre}`, `title="Reintentar"` (lo que la copia nombra), `aria-busy` + `Loader2`
  `data-testid="retry-spinner"` mientras `isRetrying`. Sin hooks.
- **Hook**: `useRetrySource` (`mutationKey ["retry-source"]`, `onSettled` a nivel hook invalida
  `["sources", collection_id]`) y `useRetryingSourceIds()` (`useMutationState` filtrado por
  `status: "pending"`, devuelve el set de `source_id`).
- **Panel**: mismo gate que el borrado; `handleRequestRetry` busca la fila en la unión, guarda el
  nombre (snapshot) y llama a `mutate` **sin callbacks por llamada**. La alerta
  (`role="alert"`, `data-testid="sources-retry-error"`) se deriva del estado del observer, que es el
  del último `mutate`; copia: 409 «…la fuente cambió de estado o su fallo no admite reintento.»,
  503 «…en la cola de procesamiento. Probá de nuevo en un rato.», resto «…por un error inesperado.».
  `renderList` recibe `onRequestRetry` y `retryingSourceIds`; el `<SourceList>` por defecto no
  ofrece reintento (el spec solo lo pide en `SourceTableRow`).
- **Barra/página**: botón de ícono `RefreshCw` tras «Colecciones» (grupo izquierdo, con
  `data-testid="sources-filter-bar-left-group"`); props `onRefresh`/`isRefreshing` **requeridos**,
  como `canCreateSource`. La página invalida `{ queryKey: ["sources"] }` e
  `isRefreshing = useIsFetching({ queryKey: ["sources"] }) > 0`.
- **Copia** (voseo): los seis reintentables nombran «Reintentar» («Tocá «Reintentar»…»);
  `timeout_failed` ofrece «Reintentar» como primer intento y conserva tamaño + dividir;
  `storage_failed` y `orphaned` conservan «si vuelve a pasar, avisale al equipo con el identificador
  de abajo»; `embedding_throttled` deja de mandar al equipo. Comentarios rancios de `storage_failed`,
  `timeout_failed` (I-11) y las referencias a `_failure_code` en `api/routers/sources.py` reescritas.

### Riesgos / desvíos

- **Contradicción encontrada y corregida (2.6)**: con el filtro Estado = Fallido, reintentar la
  ÚLTIMA fila fallida la trae `queued`; las opciones del `<select>` se derivan de las filas crudas, así
  que «Fallido» desaparecía y el control mostraba «Todos» mientras la tabla seguía filtrando por
  `failed` (fila vacía). Eso violaba «el filtro sigue en Fallido» del escenario. Corrección mínima en
  `SourcesTableSection.tsx` (`withActiveStatusOption`): el valor de estado activo se conserva como
  opción aunque ya no tenga filas; docstrings de `SourcesTableSection`/`SourcesTable` actualizados.
  **El mismo defecto latente existe para los filtros Formato y Tipo** (p. ej. al borrar la última fila
  de un formato filtrado); es previo a este cambio y NO se tocó.
- **Fuera de la frontera de rollback declarada**: `SourcesTable.tsx` y `SourcesTableSection.tsx`
  (paso de props y la corrección de arriba). Sin ellos los props no llegan a la fila.
- **2.1**: el test de `embedding_throttled` deja de exigir `/identificador/` además de `/equipo/` (la
  tarea solo nombraba `/equipo/`; el identificador solo tenía sentido como camino hacia el equipo). Se
  endurecieron `test_failure_reason_enqueue_failed` y `…_orphaned_…` con la regla 5 del delta (sin
  re-upload ni «Sobrescribir»).
- La alerta de reintento vive en la rama del panel que renderiza filas; si tras el refetch la unión
  queda vacía (estado vacío del panel), la alerta no se muestra.
- `SourcesPanel.test.tsx` ahora mockea `@/lib/api/client` parcialmente (solo `apiClient`) y envuelve
  todo render en un `QueryClientProvider` nuevo.
- Fase 3 (mutación, incluida M8 `onSettled`→`onSuccess` y M9 invalidar `[]`) y fase 4 (suite completa)
  **no** se corrieron: fuera del alcance de este lote.

## Fase 3 — mutación (tareas 3.1-3.5): COMPLETA

Contra el código que se embarca (árbol de los lotes 1 y 2, sin cambios de producción en esta fase).
Harness byte a byte (`m-harness.py` en el scratchpad): por mutante, backup recién tomado con copia de
archivo, sha256 antes de mutar, **aserción de una coincidencia exacta** por reemplazo (un reemplazo
que no matchea aborta; pasó una vez con M1b —`"timeout_failed"` aparece dos veces en
`failure_codes.py`— y se corrigió anclando en `RETRYABLE_FAILURE_CODES`), aserción de que el archivo
cambió, corrida, restauración desde ese backup y sha256 igual al previo. Integración con
`KB_REQUIRE_INTEGRATION=1`; exit code leído directo, sin pipes. Línea base sin mutar: los 6 archivos
de test usados → rc=0, 47 passed; frontend (2 archivos) → rc=0, 34 passed.

| Mutante | Test(s) que lo mataron | rc | Aserción que lo mató |
|---|---|---|---|
| M1a caso de uso: sin el chequeo de allowlist previo al flip (la guarda de carrera queda) | unit `test_retry_use_case_refuses_a_non_retryable_code_without_enqueueing` ×5 + `..._unclassifiable_diagnostic_...`; integración `test_retry_of_a_non_retryable_failure_code_returns_409_and_leaves_the_source_failed` ×6 (**tras endurecerlo**, ver abajo) | 1 / 1 | unit: `a refused retry wrote: [... 'requeue_failed', 'restore_failed:...']`; integración: `assert <updated_at nuevo> == <updated_at previo>` |
| M1b allowlist: agregar `parse_failed` | `test_retryable_failure_codes_are_exactly_the_closed_allowlist`, `..._non_retryable_code_...[parse_failed]`; integración `..._non_retryable_failure_code_...[parse_failed]` | 1 / 1 | `assert {...} == {...}` (conjunto); `assert 202 == 409` |
| M1c caso de uso: sin ningún chequeo de allowlist (previo y guarda) | unit 7 (incl. `..._restores_when_the_flipped_diagnostic_is_not_retryable`); integración 409 ×6 | 1 / 1 | `DID NOT RAISE SourceNotRetryableError`; `assert 202 == 409` |
| M1d comando: sin el chequeo de allowlist en `select_sources` | `test_reenqueue_reports_a_non_retryable_failure_code_as_not_eligible` | 1 | `'NOT_ELIGIBLE  <id>' in 'ELIGIBLE ... drive_fetch_failed ... SKIPPED ...'` |
| M2 flip sin `status='failed'` (CTE y UPDATE) | `test_conditional_requeue_flips_only_a_live_failed_source_of_that_collection` | 1 | `[RequeuedSource(...), None, None] == [None, None, None]` (flipea la `completed`) |
| M3 flip sin `deleted_at IS NULL` (CTE y UPDATE) | ídem | 1 | `[None, RequeuedSource(... 'orphaned: lost'), None] == [None, None, None]` (flipea la borrada) |
| M4 flip sin `collection_id` (CTE y UPDATE) | ídem | 1 | `[None, None, RequeuedSource(... 'orphaned: lost')] == [None, None, None]` (flipea la de otra colección) |
| M5a sin restauración ante fallo de encolado | unit `test_retry_use_case_restores_the_previous_diagnostic_when_enqueue_fails`; integración `test_retry_restores_failed_with_the_previous_diagnostic_when_enqueue_fails` | 1 / 1 | `'restore_failed:orphaned: worker vanished' is not in list`; `('queued', None) == ('failed', '...03:12')` |
| M5b restaura sin diagnóstico (`None`) | los mismos dos | 1 / 1 | ídem unit; `('failed', None) == ('failed', '...03:12')` |
| M5c SQL de restore nunca reescribe el diagnóstico | integración `test_retry_restores_failed_with_the_previous_diagnostic_when_enqueue_fails` | 1 | `('failed', None) == ('failed', '...03:12')` |
| M6 ruta: `require_admin_subject()` → `require()` | `test_every_sources_and_drive_sync_route_requires_the_admin_subject`; `test_a_member_is_refused_on_every_sources_and_drive_sync_route[retry_source]` | 1 / 1 | `... none with require(): [('POST', '/collections/{collection_id}/s...` ; `expected 403, got 404` |
| M7 log `.info` → `.debug` | `test_an_accepted_retry_logs_ids_and_previous_code_without_customer_content` | 1 | `assert 0 == 1` (logger raíz real) |
| M10a ruta: GUC de tenant nunca puesto en `repository_scope` | 9 de 11 de `test_retry_source_endpoint.py` (202, 409 ×7, 503) | 1 | `assert 404 == 202` (falla cerrado: RLS no deja ver nada). `..._another_org` **sobrevive** a este mutante, correctamente: sin GUC la respuesta sigue siendo 404 |
| M10c esquema: RLS no habilitada en `sources` (línea `ENABLE ROW LEVEL SECURITY` de la migración `b3c4d5e6f7a8` quitada) | `test_retry_returns_404_for_a_source_of_another_org` (único) | 1 | `{"source_id": ..., "status": "queued"}` / `assert 202 == 404` |
| M8 hook: `onSettled` → `onSuccess` | `test_use_retry_source_invalidates_on_409_and_for_every_overlapping_mutate` | 1 | `expected "invalidateQueries" to be called 2 times, but got 1 times` |
| M9 página: invalida `[]` en vez de `["sources"]` | `test_refresh_invalidates_only_the_sources_queries` | 1 | `expected "invalidateQueries" to be called with arguments: [ { queryKey: [ 'sources' ] } ]` |

Ningún mutante murió por error de colección o sintaxis (todos rc=1 con la aserción citada). Cada
archivo mutado volvió a su sha256 previo (verificado por el harness en cada ronda).

### Sobreviviente encontrado y corregido

- **M1a sobrevivía en integración** (rc=0, 11 passed en la primera corrida): sin el chequeo previo,
  el flip ocurre y la guarda de carrera re-clasifica y restaura, así que estado y diagnóstico quedan
  iguales y el test de 409 pasaba. Pero el spec dice «La fuente MUST quedar exactamente como estaba»
  y el de `ingestion-pipeline` «rechazar sin escribir». **Endurecido** (TDD contra el mutante):
  `test_retry_of_a_non_retryable_failure_code_returns_409_and_leaves_the_source_failed` ahora lee
  `sources.updated_at` antes y después —el trigger `BEFORE UPDATE` lo estampa en TODA escritura— y
  exige que no cambie. Con M1a: rc=1, 6 failed por esa aserción; sin mutar: verde (ver suite
  completa). Archivo: `apps/backend/tests/integration/test_retry_source_endpoint.py` (helper
  `_updated_at`).

### Sobre el 404 de otra organización (RLS)

Una mutación de **código** sobre el GUC no puede convertir ese 404 en 202: sin GUC (o con el GUC en
una transacción que no es la de la consulta) la política `NULLIF(current_setting(...), '')::uuid`
falla cerrado y todo da 404 (M10a: lo matan los otros nueve tests, no éste). Lo único que hace
visible la fila ajena es que RLS no aplique, y eso es lo que mata M10c: el test es discriminante para
RLS, no para el GUC. Para el GUC el guardián son los tests positivos.

### Observación (no corregida, no severa)

- Con M1d, el comando imprimió `SKIPPED <id>  no longer failed at write time` para una fuente que
  sigue `failed` con un código no reintentable: el comando traduce todo `SourceNotRetryableError` del
  caso de uso a ese texto. Inalcanzable sin el mutante (la allowlist de `select_sources` la filtra
  antes), salvo una carrera en la que el código cambie entre la selección y la escritura; en ese caso
  el texto sería impreciso pero la acción (no encolar) es correcta.
- Los predicados del flip están repetidos en la CTE y en el `UPDATE`; mutar uno solo de los dos
  sitios es un mutante equivalente sin concurrencia (la CTE ya filtra), por eso M2-M4 quitan ambos.

## Fase 4 — suite completa (tarea 4.5): COMPLETA, en CI

Agregado al archivar (2026-11-17), con autorización del orquestador, que verificó los pipelines en
GitLab. La suite completa **no** corrió en local: la corrida se cortó después del chunk c00, que
falló por timeouts del health-check de OpenSearch (infraestructura de testcontainers, ajena al
cambio). Corrió en CI, con los comandos verbatim de `.gitlab/ci/test.yml`:

| Pipeline | Commit | Job | Resultado |
|---|---|---|---|
| 12804 (push de `feat/reintentar-fuentes-fallidas`) | `9f584d5d` | `test:backend` (62090) | success — 4283 passed, 2 skipped, 26 deselected in 1090.55s |
| 12804 | `9f584d5d` | `test:backend:memory` (62091) | success — 1593 s, incluye `test_xlsx_memory_ceiling` |
| 12804 | `9f584d5d` | `test:frontend` (62092) | success — 576 s |
| 12804 | `9f584d5d` | `test:e2e` (62093) | success |
| 12804 | `9f584d5d` | `lint:backend`, `lint:frontend`, `lint:spec-citations` | success |
| 12806 (merge a `dev`) | `e70f26f3` | mismos jobs de test (62105-62108) | success |
| 12806 | `e70f26f3` | build y `deploy:dev` (62117) | success |
