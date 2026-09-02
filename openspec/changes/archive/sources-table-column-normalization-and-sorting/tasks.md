# Tasks: sources-table-column-normalization-and-sorting (frontend only)

> **Carril MEDIO**, declarado antes de elegir fases: agrega capability de UI (orden + filtro por
> columna) y toca varios módulos del frontend, pero sin migración, sin endpoint nuevo y sin
> auth/RLS. Spec + tasks → apply en DOS batches → un lente. Sin propose, sin design doc.
> El backend NO se toca.
>
> **Paths relativos a `apps/frontend/`** salvo los prefijados `openspec/`.
>
> **Strict TDD: ON, honrado literalmente.** RED → correrlo → registrar el mensaje real de fallo →
> GREEN → MUTACIÓN AL FINAL. Un rojo por la razón equivocada no es evidencia.
> Batch 1 verde ANTES de empezar Batch 2.
>
> **La mutación va ÚLTIMA, contra el código que se shipea.** Si un gate obliga a tocar el código
> después de mutar, la evidencia de mutación vence y hay que repetirla.
>
> **Idioma:** código, comentarios, docstrings y nombres de test en INGLÉS. El delta de spec en
> español, porque el archivo que amplía está en español. Los strings de UI en español.

## Batch 1 — normalizar: un hecho por columna

### 1. RED — tests primero

- [x] 1.1 `tests/unit/components/SourceTableRow.test.tsx`: **renombrar**
      `test_source_table_row_renders_as_a_table_row_with_six_cells` →
      `test_source_table_row_renders_as_a_table_row_with_seven_cells` (un nombre que dice "six"
      mientras afirma 8 es el patrón prose-que-miente que este repo viene pagando) y actualizar el
      conteo. Agregar `test_source_table_row_places_every_fact_in_its_own_positional_cell` y
      `test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_switch`.
      Actualizar los índices posicionales de
      `test_source_table_row_renders_format_as_the_second_cell_right_after_documento`.
- [x] 1.2 `tests/unit/components/SourcesTable.test.tsx`: renombrar el test de headers a
      `test_sources_table_renders_the_seven_headers_in_document_order_with_tipo_and_estado_split`,
      actualizar el orden esperado a los 7/8 headers, y actualizar `colspan` (7 y 8) y los conteos de
      celdas por fila (7 y 8) con nombres de test que digan el número correcto.
- [x] 1.3 Confirmar RED y registrar los mensajes reales.

### 2. GREEN — implementación

- [x] 2.1 `components/molecules/SourceTableRow.tsx`: partir la celda `Sincronización` en dos —
      `Tipo` (chip de tipo) y `Estado` (chip de estado) — y mover el Switch a la nueva celda
      `Sincronización`. Reemplazar el docstring de COLUMN MAPPING: el texto actual explica el mapeo
      confuso viejo ("The 'Estado' header therefore does NOT label a status chip…") y **se vuelve
      falso**. El reemplazo dice el mapeo nuevo y declara que la desviación respecto de Figma es
      ahora **mayor y deliberada**.
- [x] 2.2 `components/molecules/SourcesTable.tsx`: headers en el orden normado, `columnCount`
      7/8, y docstring reemplazado igual que arriba.
- [x] 2.3 `openspec/metrics/figma-migration-smoke-test.md`: actualizar las líneas 18-21, que
      afirman el orden viejo de 5 columnas y que "Estado" describe si la sincronización está activa.
- [x] 2.4 Batch 1 verde: focused + guards transversales. **No arrancar Batch 2 antes.**

## Batch 2 — orden y filtrado por columna

### 3. RED — tests primero

- [x] 3.1 `tests/unit/lib/sourcesSort.test.ts` (**nuevo**): locale `es` con un acentuado que una
      comparación naive ubicaría mal, nulls-last en las DOS direcciones, desempate por `name` con
      ≥3 filas empatadas, orden por label visible en `Tipo`/`Estado`, pureza/totalidad.
- [x] 3.2 `tests/unit/lib/sourcesFilter.test.ts`: reescribir sobre la API nueva
      (`filterSources` + derivación de opciones). Búsqueda global sobre las 4 columnas de texto,
      filtros de columna combinados con AND, sentinel "sin formato", opciones derivadas del conjunto
      sin filtrar.
- [x] 3.3 `tests/unit/components/SourcesTable.test.tsx`: controles de orden sólo en las 5 columnas
      ordenables, `<button>` real dentro del `<th>`, `aria-sort` por columna y dirección, dropdowns
      en `Formato`/`Tipo`/`Estado`, texto libre en `Documento`, sin filtro en
      `Fragmentos`/`Proyecto`.
- [x] 3.4 `tests/unit/components/SourcesTableSection.test.tsx`: orden de operaciones
      filtrar → ordenar → paginar probado con un caso que daría distinto si se paginara primero
      (`pageSize = 2`, la página 2 cambia según el orden); derivación de opciones desde el conjunto
      sin filtrar; filtro "Sin formato".
- [x] 3.5 `tests/unit/components/SourcesFilterBar.test.tsx`: retirar el bloque del dropdown
      "Estado" (el control se muda a la columna) y afirmar su ausencia; renombrar la búsqueda a
      global.
- [x] 3.6 `tests/unit/app/sources-page.test.tsx`: reset a página 1 en cambio de filtro y en cambio
      de orden; la búsqueda global matchea una columna que NO es el nombre; el filtro de estado
      ahora se maneja desde la columna.
- [x] 3.7 Confirmar RED y registrar los mensajes reales.

### 4. GREEN — implementación

- [x] 4.1 `lib/sourcesSort.ts` (**nuevo**): `sortSources` puro, collator `es` único, nulls-last,
      desempate por `name` asc siempre, orden por label en `Tipo`/`Estado`.
- [x] 4.2 `lib/sourcesFilter.ts`: `filterSources` (búsqueda global + 4 filtros de columna) y las
      tres funciones de derivación de opciones. Reemplaza `filterSourcesBySearchAndStatus`
      (verificado: ninguna spec viva la nombra normativamente — no deja MUST colgado).
- [x] 4.3 `components/molecules/SourcesTable.tsx`: fila de headers con botón de orden + `aria-sort`,
      segunda fila de `<td>` con los controles de filtro. Comentario en cada columna NO ordenable
      diciendo por qué.
- [x] 4.4 `components/molecules/SourcesTableSection.tsx`: filtrar → ordenar → paginar, derivar
      opciones del `sources` crudo, un solo objeto `view` + un solo `onViewChange`.
- [x] 4.5 `components/molecules/SourcesFilterBar.tsx`: quitar el dropdown "Estado", relabelar la
      búsqueda a global.
- [x] 4.6 `app/(app)/sources/page.tsx`: dueño del `SourcesViewState`; un handler que resetea la
      página a 1 en TODO cambio de vista.

### 5. Gates y mutación (última)

- [x] 5.1 Focused: `SourcesTable`, `SourceTableRow`, `SourcesTableSection`, `SourcesFilterBar`,
      `sources-page`, `sourcesFilter`, `sourcesSort` + guards transversales (`token-ledger`,
      `no-light-mode-tokens`, `no-hardcoded-colors`, `token-contrast`, `text-field`,
      `no-viewport-height-in-app-shell-pages`, `native-control-themed-background`).
- [x] 5.2 Grepear los símbolos cambiados en todo `tests/` — un set dirigido es ciego exactamente
      donde está el cambio.
- [x] 5.3 UNA vez al final: `npm run typecheck`, `npm run lint`, `npm run test:coverage`.
- [x] 5.4 Mutaciones obligatorias contra el código shipeado, con backup + `cp` para revertir
      (nunca `git checkout --`) y verificación por `md5sum`: (a) orden de operaciones
      paginar-antes-de-ordenar, (b) desempate, (c) comparador locale → `<`, (d) nulls-last → nulls-first.
- [x] 5.5 Fila de métricas en `openspec/metrics/sdd-cycle-times.jsonl`.
