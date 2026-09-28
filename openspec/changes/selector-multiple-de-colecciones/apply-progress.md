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
