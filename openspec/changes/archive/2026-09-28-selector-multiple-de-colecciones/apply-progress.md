# Apply progress: selector-multiple-de-colecciones

**Modo**: TDD estricto. Vitest solo sobre archivos concretos, con los guards transversales.
**Estado**: U0–U7 completas. `lint` y `typecheck` verdes; `ci:validate` ROJO por una cita que
deja el rename de U4 en el spec principal (ver "Contradicciones y pendientes").

## Unidades

| Unidad | Commit | Evidencia |
|---|---|---|
| U0 | `2c54fc2` | Deltas `sources-management`, `chat-query`, `frontend-design-system` + `tasks.md` |
| U1 | `2055a76` | `sourcesSelection.test.ts` 6/6, `sourcesSelectionStore.test.ts` 3/3 |
| U2 | `723de69` | `CollectionMultiSelector.test.tsx` 8/8 al commit (9/9 hoy, +1 de U6) |
| U3 | `82053d8` | `collectionSources.test.ts` 3/3, `useSources.test.ts` 8/8 |
| U4 | `efb0870` | `SourcesTable.test.tsx` 36/36, `SourcesTableSection.test.tsx` 20/20, `sourcesSort.test.ts` 16/16, `sourcesView.test.ts` 8/8 |
| U5 | `af9ace6` | `SourcesPanel.test.tsx` 23/23 |
| U6 | `8b39d5b` | RED 23 fallidos / 23 pasando en 3 archivos, todos por aserción; GREEN 25 archivos / 299 tests |
| U7 | este commit | 6 mutantes, 6 muertos por aserción; gates abajo |

Los conteos de U1–U5 salen de una corrida posterior a U6 (12 archivos, 169/169, reporter JSON),
no del momento de cada commit: los commits no traen cuerpo con evidencia. El agente anterior se
cortó por watchdog después de commitear U5, así que los RED de U1–U5 no quedaron registrados acá.

### U6 — RED

El agente anterior dejó escritos, sin commitear, los tests de `sources-page.test.tsx`,
`SourcesFilterBar.test.tsx` y `CollectionMultiSelector.test.tsx`. Eran un RED coherente con U6 y
se usaron sin cambios. Corrida: 3 archivos, 23 fallidos, 23 pasando. Todos los fallos son
`TestingLibraryElementError` (no encuentra el disparador `seleccionar colecciones`, el `alert`,
el prompt, "No hay colecciones asignadas") o de aserción: ninguno de import ni de compilación.

### U6 — GREEN

- `app/(app)/sources/page.tsx`: deja de importar `collectionStore`; lee
  `useSourcesCollectionSelection()`, resuelve la selección contra `GET /collections` y le pasa
  `collections` a `SourcesPanel` (`undefined` mientras el conjunto carga). Con error de
  colecciones muestra un `role="alert"` ("No se pudieron cargar las colecciones. Intentá de nuevo
  más tarde.") en lugar del panel (D9). Cambiar la selección vuelve a la página 1.
- `SourcesFilterBar`: `CollectionMultiSelector` en lugar de `CollectionSelector`; props
  `selection` / `onSelectionChange`.
- `CollectionMultiSelector`: con el conjunto vacío muestra "No hay colecciones asignadas" (misma
  copy que `CollectionSelector`), no un disparador que abre sobre nada.
- e2e `admin_ve_control_alta_source`: sin el `selectOption`.
- `SourcesPanel.test.tsx`: el tipo de los spies de `refetch` (`Mock<() => void>`) rompía
  `tsc --noEmit` desde U5.
- "Nueva fuente" (D8) verificado en el código: `NewAreaSourceModal` no lee `collectionStore` ni
  `activeCollectionId`, y `useUploadSource` invalida `['sources', collection_id]`, que es la clave
  de `sourcesQueryOptions`. No se tocó.

Set dirigido GREEN (25 archivos, 299 tests, los 25 con aserciones): guards `token-ledger`,
`token-contrast`, `tokens`, `no-light-mode-tokens`, `no-hardcoded-colors`,
`no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`,
`native-control-themed-background`, `admin-screens-subject-gate`, `text-field`, más
`SourcesTable`, `SourcesTableSection`, `sources-page`, `SourcesFilterBar`,
`CollectionMultiSelector`, `SourcesPanel`, `CollectionSelector`, `drive-sync-log-page`,
`sourcesSelection`, `sourcesSelectionStore`, `collectionSources`, `useSources`, `sourcesSort`,
`sourcesView`, `sourcesFilter`.

### U7 — Mutación acotada

Método: backup con `cp`, hash sha256 antes, `assert count == 1` sobre cada reemplazo, hash
distinto después de mutar, vitest sobre los archivos dirigidos, revertir con `cp` y hash igual al
original. Al terminar, los cinco archivos coinciden por hash con el registro previo.

| Mutante | Archivo | Mata | Tipo de fallo |
|---|---|---|---|
| M1a la unión no registra la colección fallida | `lib/collectionSources.ts` | 5: `test_union_keeps_arrived_rows_and_names_the_failed_collection`, `test_union_reports_pending_collections_apart_from_failed_ones`, `test_sources_panel_names_the_failed_collection_and_retries_it`, `test_sources_panel_all_failed_names_every_collection`, `test_renders_error_state_on_failure` | aserción |
| M1b el panel oculta el aviso de fallo parcial | `SourcesPanel.tsx` | `test_sources_panel_names_the_failed_collection_and_retries_it` | aserción |
| M2 el borrado usa la primera colección de la página | `SourcesPanel.tsx` | `test_sources_panel_deletes_with_the_rows_own_collection` | aserción |
| M3 la selección pisa `activeCollectionId` del chat | `sources/page.tsx` | `test_sources_page_selection_never_changes_the_chat_active_collection` | aserción |
| M4a `allCollectionsState` devuelve `false` en vez de `mixed` | `lib/sourcesSelection.ts` | `test_all_row_state_is_true_false_or_mixed`, `test_multi_selector_all_row_is_tri_state` | aserción |
| M4b `aria-checked` nunca es `mixed` | `CollectionMultiSelector.tsx` | `test_multi_selector_all_row_is_tri_state` | aserción |

Ningún mutante murió por compilación o import: M3 agrega un import válido
(`@/stores/collectionStore`) y el test usa el store REAL.

### Gates

- `npm run typecheck`: verde (tras corregir el tipo de spies de U5).
- `npm run lint`: "No ESLint warnings or errors".
- `task ci:validate`: `validate-ci-yaml` y `metrics health --strict` OK; `check-spec-citations`
  FALLA con 1 cita nueva.

## Contradicciones y pendientes

1. **`ci:validate` rojo por el rename de U4.** `openspec/specs/sources-management/spec.md:1119`
   cita `test_sources_table_exposes_no_sort_control_on_project_sync_or_actions`, que U4 renombró
   a `test_sources_table_exposes_no_sort_control_on_sync_or_actions`. El delta MODIFIED ya declara
   el rename, y además el escenario del spec principal quedó falso en sustancia ("Colección" ahora
   es ordenable). Lo corrige el archivado al fusionar el delta. No se editó el spec principal en
   apply ni se tocó el baseline.
2. **D8 contra el brief.** El brief pedía verificar "Nueva fuente" con varias colecciones; el
   diseño resuelto dice que no cambia. Se confirmó en el código (ver U6) y no hubo nada que tocar.
3. **Toolbar con error de colecciones.** Con `GET /collections` fallido, el selector de la
   toolbar muestra "No hay colecciones asignadas" junto al alerta. Es el comportamiento previo del
   selector (D9 lo describe) y D9 solo reemplaza el panel; queda anotado por si se quiere ocultar.
4. **e2e sin ejecutar.** Se sacó el `selectOption` de `admin_ve_control_alta_source`, pero
   Playwright no se corrió en este apply.
5. La suite completa del frontend no se corrió: va una vez en la fase de gates.

## Lote post-review

Corrige RELIABILITY-002 y RELIABILITY-003 del ledger (`reviews/ledger.md`). RELIABILITY-001
(CRITICAL, cita al test renombrado en `openspec/specs/sources-management/spec.md:1114-1119`) NO se
tocó: lo resuelve el archive. RELIABILITY-004 quedó cerrado por el orquestador (Playwright completo,
21 passed).

### RELIABILITY-002 — el reintento vuelve a pedir solo la colección fallida

- `tests/unit/lib/api/useSources.test.ts`
  (`test_use_sources_of_collections_reports_a_failed_collection_without_dropping_the_others`): ahora
  afirma la lista EXACTA de paths de `apiClient` antes (`c1`, `c2`) y después del `refetch` (`c1`,
  `c2`, `c2`).
- Nuevo `tests/unit/SourcesPanel.retry-integration.test.tsx`
  (`test_sources_panel_retry_re_requests_only_the_failed_collection_through_the_real_hook`): panel y
  `useSourcesOfCollections` REALES, solo `apiClient` mockeado (spy vía `vi.hoisted`, porque importar
  `@/lib/api/client` desde un test viola la frontera de lint `no-restricted-imports`). Tres
  colecciones, falla `c2`, "Reintentar" → exactamente una request más y es `c2`.
- Spec delta `sources-management`: el escenario de fallo parcial dice "la vuelve a pedir **solo a
  ella**" y cita el test nuevo.
- Mutante "cada `refetch` re-pide todas las queries" (`for (const q of results) void q.refetch()`
  en `lib/api/useSources.ts`): con los tests viejos **sobrevivía** (31/31 verdes). Con los nuevos
  muere por aserción en los dos (`toHaveLength(4)` recibió 6; `toEqual` recibió un `c1` extra).
  Backup `cp`, hash `8fffdcdcf4ccca10…` antes y después de revertir.
- Commit `8d1d462`.

### RELIABILITY-003 — "Todas" solo para el "todas" simbólico

Diseño resuelto: **solo activar la fila "Todas" produce `"all"`**. Se eliminó la normalización
(`normalize`) de `toggleCollection`: tildar una por una todas las colecciones guarda la LISTA. Una
lista que cubre todo el conjunto actual muestra "N colecciones" (o el nombre si es una), y la fila
Todas queda en `aria-checked="mixed"` / `aria-selected="false"`; activarla guarda `"all"`.
`allCollectionsState` es `true` solo con `"all"` (y conjunto no vacío).

- RED visto: 5 fallos por aserción en `sourcesSelection.test.ts` y `CollectionMultiSelector.test.tsx`.
- Tests: `test_all_row_state_is_true_false_or_mixed` (lista completa → `mixed`),
  `test_toggling_all_clears_when_everything_is_selected_and_selects_all_otherwise` (lista completa →
  `"all"`), renombrado `test_checking_every_collection_one_by_one_stores_all_not_the_list` →
  `test_checking_every_collection_one_by_one_stores_the_list_not_all`, nuevos
  `test_multi_selector_a_list_covering_every_collection_reads_as_a_list_not_all` y
  `test_multi_selector_ticking_every_collection_keeps_a_list_not_all`. Además
  `test_filter_bar_changing_the_selection_calls_onSelectionChange` (`SourcesFilterBar.test.tsx`)
  fijaba el comportamiento viejo (`"all"`) y ahora espera la lista.
- Docstrings de `lib/sourcesSelection.ts` y `CollectionMultiSelector.tsx` reescritos.
- Spec delta: `sources-management` reemplaza el MUST "tildar una por una MUST guardar `"all"`" por
  "solo la fila Todas produce `"all"`; una lista que cubre el conjunto MUST NOT convertirse sola", y
  agrega el escenario "una lista que cubre todo el conjunto no se vuelve Todas sola";
  `frontend-design-system` restringe el rótulo "Todas las colecciones" y `aria-checked="true"` al
  `"all"` simbólico y agrega el escenario "una lista que cubre todo el conjunto se muestra como lista".
- Mutantes (backup `cp`, hash `65d8798572b1b26a…` / `2bea3f924c3aa8d5…` antes y después de cada
  reversión, `assert count == 1`):

| Mutante | Archivo | Mata | Tipo |
|---|---|---|---|
| M5a el rótulo vuelve a decir "Todas" para una lista que cubre el conjunto | `CollectionMultiSelector.tsx` | 2 (`…reads_as_a_list_not_all`, `…keeps_a_list_not_all`) | aserción |
| M5b `allCollectionsState` vuelve a contar (`true` para lista completa) | `lib/sourcesSelection.ts` | 4 | aserción |
| M5c vuelve la normalización a `"all"` en `toggleCollection` | `lib/sourcesSelection.ts` | 2 | aserción |

- Commit `c297cec`.

### Gates del lote

- Vitest dirigido desde `C:/…/apps/frontend` (mayúscula): **26 archivos, 270 tests, 26 passed**
  (guards transversales `token-ledger`, `token-contrast`, `tokens`, `no-light-mode-tokens`,
  `no-hardcoded-colors`, `no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`,
  `native-control-themed-background`, `admin-screens-subject-gate`, `text-field` + todos los de
  `sources`/`CollectionMultiSelector`/`SourcesPanel`/`useSources`/`sourcesSelection`).
- `npm run lint`: sin warnings ni errores. `npm run typecheck`: verde.
- `prettier --check` avisa sobre `SourcesFilterBar.test.tsx`, igual que en HEAD antes del lote
  (preexistente, no se reformateó para no ensuciar el diff).

### Cambio de comportamiento visible

Quien destilda una colección desde "Todas" y la vuelve a tildar queda con la lista completa, no con
"Todas": el rótulo dice "N colecciones" y la fila Todas `mixed`. Es la consecuencia buscada (una
colección nueva no entra sola); para volver a "Todas" se activa esa fila.
