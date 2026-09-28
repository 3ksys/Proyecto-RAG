# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`.

`/sources` deja de mostrar **una** colección —la `activeCollectionId` que comparte con el chat— y pasa
a mostrar **Todas, una o algunas**, con una selección propia. El backend no cambia: cada colección
elegida se pide con su propio `GET /collections/{collection_id}/sources` y la tabla une las
respuestas en el cliente. Eso vuelve falsas tres premisas escritas en este spec —"todas las filas
llevan el mismo valor", "una request trae el dataset", "sin colección activa"— y por eso hay cuatro
MODIFIED además de los ADDED.

- **ADDED** `seleccion-multiple-de-colecciones-en-fuentes`
- **ADDED** `union-de-fuentes-por-coleccion-con-fallo-parcial-visible`
- **ADDED** `borrado-con-la-coleccion-de-la-fila`
- **MODIFIED** `tabla-de-fuentes-una-columna-un-hecho` (la celda `Colección` es de la fila)
- **MODIFIED** `orden-de-columna-solo-donde-ordenar-significa-algo` (`Colección` pasa a ser ordenable)
- **MODIFIED** `orden-y-filtro-son-cliente-sobre-el-dataset-completo` (el dataset es la unión)
- **MODIFIED** `la-copy-de-estados-vacios-de-fuentes-dice-coleccion` ("sin colección" es la selección vacía)

Fuera de alcance, explícito: la bitácora (`/drive-sync-log`) sigue con una sola colección y con
`CollectionSelector`; su versión múltiple necesita un endpoint y una factory de autorización nuevas,
y va en un ciclo Grande aparte. El alta ("Nueva fuente") no cambia: `NewAreaSourceModal` ya elige su
colección destino por Área + Tipo de carpeta y nunca leyó la colección de la página.

## ADDED Requirements

### Requirement: seleccion-multiple-de-colecciones-en-fuentes

La toolbar de `/sources` MUST ofrecer un selector de colecciones con checks
(`CollectionMultiSelector`, `frontend-design-system §selector-multiple-de-colecciones-accesible`) que
permita elegir **todas**, **una** o **algunas** de las colecciones del conjunto resuelto
(`GET /collections`), vinculadas o no a una carpeta de Drive.

- **Por defecto, al entrar sin nada recordado, la selección MUST ser "Todas".**
- La selección MUST recordarse durante la sesión del navegador en `sessionStorage` (nunca
  `localStorage`, la misma regla XSS que `collectionStore`), bajo una clave **propia**,
  `mobeats_kb.sources_collection_selection`.
- "Todas" MUST guardarse como el valor simbólico `"all"`, **no** como la lista de ids: una colección
  que se agregue al conjunto resuelto después MUST aparecer sola bajo "Todas". **Sólo** activar la
  fila "Todas" MUST producir `"all"`. Una lista que hoy cubre todo el conjunto —tildada una por una,
  o recordada mientras el conjunto se achicó— MUST seguir siendo lista y MUST NOT convertirse sola en
  `"all"`: eso extendería en silencio la selección a colecciones futuras que el usuario no eligió.
  El selector la muestra como lista (`frontend-design-system §selector-multiple-de-colecciones-accesible`).
- Una selección recordada como lista MUST resolverse contra el conjunto resuelto actual: un id que ya
  no está en él se descarta, nunca se pide.
- La selección de fuentes **MUST NOT** leer ni escribir `activeCollectionId` del `collectionStore`:
  ese valor es del chat. Elegir colecciones en `/sources` MUST NOT cambiar la colección del chat.
- Destildar la última colección **está permitido**: la selección vacía muestra el prompt de
  `SourcesPanel` ("Seleccioná una colección para ver sus fuentes.") y **no** emite ninguna petición
  de fuentes (`§la-copy-de-estados-vacios-de-fuentes-dice-coleccion`).
- Todo cambio de selección MUST resetear la página a 1, igual que un cambio de filtro.
- Si `GET /collections` falla, la pantalla MUST decirlo; MUST NOT mostrar el prompt de "Seleccioná"
  como si el usuario no hubiera elegido nada.

#### Scenario: al entrar, la selección es Todas

- **GIVEN** el sujeto Admin con dos colecciones en su conjunto resuelto, una vinculada y otra no, y
  nada recordado en la sesión
- **WHEN** abre `/sources`
- **THEN** el selector dice "Todas las colecciones" y se piden las fuentes de las dos
- **AND** la tabla muestra las filas de las dos
- _Verificación vitest:_ `test_sources_page_defaults_to_all_collections_of_the_resolved_set`
  (`sources-page.test.tsx`), `test_sources_selection_defaults_to_all` (`sourcesSelectionStore.test.ts`)

#### Scenario: la selección se recuerda en la sesión

- **GIVEN** el usuario eligió sólo una colección
- **WHEN** la página se vuelve a montar en la misma sesión
- **THEN** sigue elegida sólo esa colección
- _Verificación vitest:_ `test_sources_page_remembers_the_selection_for_the_session`,
  `test_sources_selection_persists_in_session_storage_under_its_own_key`

#### Scenario: "Todas" incluye una colección nueva

- **GIVEN** la selección guardada como `"all"`
- **WHEN** el conjunto resuelto pasa a tener una colección más
- **THEN** la colección nueva queda elegida sin que el usuario haga nada
- _Verificación vitest:_ `test_resolve_all_includes_every_collection_of_the_resolved_set_even_a_new_one`
  (`sourcesSelection.test.ts`)

#### Scenario: una lista que cubre todo el conjunto no se vuelve "Todas" sola

- **GIVEN** tres colecciones y el usuario las tilda una por una
- **WHEN** tilda la última que faltaba
- **THEN** la selección se guarda como la lista de las tres, no como `"all"`
- **AND** una colección que se agregue después al conjunto **no** queda elegida
- _Verificación vitest:_ `test_checking_every_collection_one_by_one_stores_the_list_not_all`
  (`sourcesSelection.test.ts`), `test_multi_selector_ticking_every_collection_keeps_a_list_not_all`
  (`CollectionMultiSelector.test.tsx`)

#### Scenario: una colección que salió del conjunto no se pide

- **GIVEN** una selección recordada como lista con un id que ya no está en el conjunto resuelto
- **WHEN** se resuelve la selección
- **THEN** ese id no se pide
- _Verificación vitest:_ `test_resolve_a_list_keeps_only_ids_still_in_the_resolved_set`

#### Scenario: elegir colecciones en fuentes no cambia la colección del chat

- **GIVEN** `activeCollectionId` con un valor
- **WHEN** el usuario cambia la selección en `/sources`
- **THEN** `activeCollectionId` y su clave de `sessionStorage` quedan como estaban
- _Verificación vitest:_ `test_sources_page_selection_never_changes_the_chat_active_collection`,
  `test_sources_selection_never_writes_the_chat_active_collection`

#### Scenario: sin poder cargar las colecciones, la pantalla lo dice

- **GIVEN** `GET /collections` falla
- **WHEN** se renderiza `/sources`
- **THEN** aparece un aviso de que no se pudieron cargar las colecciones, y no el prompt de elegir una
- _Verificación vitest:_ `test_sources_page_reports_when_the_collections_cannot_be_loaded`

---

### Requirement: union-de-fuentes-por-coleccion-con-fallo-parcial-visible

Cada colección elegida MUST pedirse con **una query propia** sobre la **misma clave** que
`useSources`, `['sources', collection_id]`, para que las invalidaciones existentes (borrado, alta,
timeout) sigan refrescando la colección que tocan. Cada fila MUST etiquetarse en el cliente con el
`collection_id` y el nombre de la colección cuya respuesta la trajo; el orden de la unión MUST ser el
de las colecciones en el conjunto resuelto, y dentro de cada una el de su respuesta. Filtrar →
ordenar → paginar sigue siendo de cliente sobre la unión (`§orden-de-operaciones-filtrar-ordenar-paginar`).

- **Carga**: mientras **ninguna** colección respondió, el panel MUST mostrar el esqueleto de carga.
  Si **algunas** respondieron, MUST mostrar sus filas **y** un indicador de estado (`role="status"`)
  que nombra las colecciones que faltan. Se muestran porque esperar a la más lenta castiga todas las
  demás; el indicador existe porque sin él el total de la paginación y el orden se leerían como los
  del conjunto completo.
- **Fallo parcial**: si falla la petición de una colección, la tabla MUST mostrar lo que llegó y un
  aviso (`role="alert"`) que **nombra** cada colección que falló, con un control "Reintentar" que la
  vuelve a pedir. Una colección fallida **MUST NOT** omitirse en silencio: una tabla con una colección
  de menos es indistinguible de una colección sin fuentes.
- **Fallo total**: si fallan todas, el panel MUST mostrar el estado de error, nombrando las colecciones
  y con "Reintentar".

#### Scenario: la unión etiqueta cada fila con su colección

- **GIVEN** dos colecciones con una fuente cada una
- **WHEN** se unen sus respuestas
- **THEN** cada fila lleva el `collection_id` y el nombre de su colección, en el orden del conjunto
- _Verificación vitest:_ `test_union_labels_every_row_with_its_collection_id_and_name`
  (`collectionSources.test.ts`)

#### Scenario: una query por colección, sobre la clave compartida

- **GIVEN** dos colecciones elegidas
- **WHEN** se monta el hook de la unión
- **THEN** hay exactamente una query `['sources', id]` por colección, y invalidar una la vuelve a pedir
- _Verificación vitest:_ `test_use_sources_of_collections_uses_one_sources_query_per_collection_on_the_shared_key`
  (`useSources.test.ts`)

#### Scenario: una colección que falla se nombra y se reintenta

- **GIVEN** dos colecciones elegidas, una responde y la otra falla
- **WHEN** se renderiza el panel
- **THEN** la tabla muestra las filas de la que respondió
- **AND** un aviso nombra la que falló, y "Reintentar" la vuelve a pedir **solo a ella**: las
  colecciones que respondieron MUST NOT volver a pedirse
- _Verificación vitest:_ `test_sources_panel_names_the_failed_collection_and_retries_it`
  (`SourcesPanel.test.tsx`), `test_union_keeps_arrived_rows_and_names_the_failed_collection`,
  `test_use_sources_of_collections_reports_a_failed_collection_without_dropping_the_others`,
  `test_sources_panel_retry_re_requests_only_the_failed_collection_through_the_real_hook`
  (`SourcesPanel.retry-integration.test.tsx`: panel + hook reales, solo `apiClient` mockeado)

#### Scenario: si fallan todas, el error las nombra

- **GIVEN** dos colecciones elegidas y las dos fallan
- **WHEN** se renderiza el panel
- **THEN** aparece el estado de error con los dos nombres y "Reintentar"
- _Verificación vitest:_ `test_sources_panel_all_failed_names_every_collection`

#### Scenario: con respuestas en vuelo, las que llegaron se muestran y se declara la carga parcial

- **GIVEN** dos colecciones elegidas, una respondida y otra cargando
- **WHEN** se renderiza el panel
- **THEN** se ven las filas que llegaron y un `role="status"` nombra la que falta
- _Verificación vitest:_ `test_sources_panel_shows_arrived_rows_with_a_partial_loading_status`,
  `test_union_reports_pending_collections_apart_from_failed_ones`

#### Scenario: varias colecciones sin fuentes lo dicen en plural

- **GIVEN** dos colecciones elegidas que responden sin fuentes
- **WHEN** se renderiza el panel
- **THEN** el mensaje dice "No hay fuentes ingresadas aún en las colecciones elegidas."
- _Verificación vitest:_ `test_sources_panel_empty_message_for_several_collections`

---

### Requirement: borrado-con-la-coleccion-de-la-fila

El `DELETE /collections/{collection_id}/sources/{source_id}` MUST llevar el `collection_id` **de la
fila** que se pidió borrar, nunca uno de la página: con varias colecciones en la tabla, "la colección
de la página" no existe, y usar una equivocada borra en otra colección o responde 404. El id de la
colección MUST congelarse junto con el nombre en el snapshot que se toma al abrir la confirmación
(`delete-affordance-gated-by-delete-tier`), para que siga siendo el correcto si la fila sale de la
lista con el diálogo abierto. La invalidación posterior MUST ser la de esa colección, que
`useDeleteSource` ya hace sobre `['sources', collection_id]`.

`source_id` identifica la fila sin ambigüedad en toda la unión: `sources.id` es `uuid PRIMARY KEY`
de una sola tabla, no un id por colección.

#### Scenario: borrar una fila de la segunda colección usa esa colección

- **GIVEN** la tabla con filas de dos colecciones
- **WHEN** se confirma el borrado de una fila de la segunda
- **THEN** la mutación recibe el `collection_id` de la segunda y el `source_id` de esa fila
- _Verificación vitest:_ `test_sources_panel_deletes_with_the_rows_own_collection`
  (`SourcesPanel.test.tsx`)

## MODIFIED Requirements

### Requirement: tabla-de-fuentes-una-columna-un-hecho (agregado por `sources-table-column-normalization-and-sorting`)

La tabla de `/sources` MUST renderizar exactamente estas columnas, en este orden:

`Documento | Formato | Colección | Fragmentos | Tipo | Estado | Sincronización | Acciones`

Siete columnas base; la octava (`Acciones`) MUST renderizarse **sólo** cuando el rol habilita el
borrado, per `delete-affordance-gated-by-delete-tier` (requirement que este delta no modifica).

Cada columna MUST llevar **un solo hecho**:

| Header | Contenido | Campo |
|---|---|---|
| `Documento` | el nombre de la fuente | `SourceSummary.name` |
| `Formato` | el label del formato de archivo, o "Sin formato" | `SourceSummary.format_label` |
| `Colección` | el nombre de la colección **de esa fila** | etiqueta de cliente: `collection_name` de la colección cuya respuesta trajo la fila |
| `Fragmentos` | la cantidad de chunks, "—" cuando es 0 | `SourceSummary.chunk_count` |
| `Tipo` | el chip de tipo de fuente | `SourceSummary.type` |
| `Estado` | el chip de estado de ingesta | `SourceSummary.status` |
| `Sincronización` | el **indicador de solo lectura** del estado de sincronización | estado de sync del backend |
| `Acciones` | el control de borrado | — |

Esto **reemplaza deliberadamente** el mapeo anterior, en el que la celda `Sincronización` empacaba
DOS chips (tipo + estado de ingesta) y el header `Estado` etiquetaba el Switch. Ese mapeo era fiel al
frame de Figma (`932:22366`) y era la fuente de un defecto de nombres: el dropdown "Estado" de la
toolbar filtraba `.status`, que se mostraba bajo el header `Sincronización`. Después de este cambio
`Estado` nombra el estado de ingesta y `Sincronización` nombra el estado de sincronización, así que
**el nombre y el dato coinciden**.

La desviación respecto de Figma MUST quedar documentada en los docstrings de `SourcesTable.tsx` y
`SourceTableRow.tsx` como **deliberada y ahora mayor** (el frame tiene 5 columnas; esta tabla tiene
7 u 8), nunca como una brecha de fidelidad pendiente de cerrar.

La celda `Sincronización` MUST mostrar el estado de sincronización de esa fuente, servido por el
backend, y MUST NOT ser accionable: no MUST exponer control alguno que modifique estado (ni Switch
operable, ni botón, ni menú). **La unidad de sincronización del producto es la carpeta vinculada, no
el documento**, así que un control por fila implicaría un opt-out por documento que ningún
requerimiento pide. Cualquier control de "sincronizar ahora" pertenece al nivel de carpeta, en la
pantalla del Área, y está **fuera de alcance de este ciclo**.

El valor mostrado MUST leerse del servidor (invalidación de query o polling) y MUST NOT derivarse de
un callback de mutación: el sync es diferido y la fila puede no estar montada cuando resuelve. El
refresco MUST NOT depender de navegar a la misma ruta — un `<Link>` a la URL actual no produce
cambio de estado.

(Previously: el Switch de `Sincronización` MUST seguía renderizándose siempre `disabled` y
`aria-checked="false"` porque no existía ningún endpoint de sync/resync en `sources.py`, así que no
había valor que el control pudiera leer ni escribir.)

#### Scenario: la fila renderiza siete celdas sin Acciones y ocho con Acciones

- **GIVEN** un `SourceSummary` cualquiera
- **WHEN** se renderiza `SourceTableRow` sin `onRequestDelete`
- **THEN** la fila tiene exactamente 7 celdas
- **AND** con `onRequestDelete` presente tiene exactamente 8
- _Verificación vitest:_ `test_source_table_row_renders_as_a_table_row_with_seven_cells`,
  `test_sources_table_renders_eight_cells_per_row_when_onRequestDelete_is_supplied`

#### Scenario: cada celda de la fila está en su posición normada

- **GIVEN** una fuente con `name`, `format_label`, `chunk_count`, `type` y `status` distinguibles
- **WHEN** se leen las celdas por posición
- **THEN** son, en orden: nombre, formato, colección, fragmentos, chip de tipo, chip de estado,
  indicador de sincronización, y (si aplica) borrado
- _Verificación vitest:_ `test_source_table_row_places_every_fact_in_its_own_positional_cell`

#### Scenario: el header renombrado ya no miente sobre el dato que etiqueta

- **GIVEN** la tabla renderizada
- **WHEN** se leen los headers en orden de documento
- **THEN** son `Documento`, `Formato`, `Colección`, `Fragmentos`, `Tipo`, `Estado`, `Sincronización`
  (más `Acciones` cuando el rol lo habilita)
- **AND** la celda bajo `Estado` contiene el chip de estado de ingesta
- **AND** la celda bajo `Sincronización` contiene el indicador de sincronización
- _Verificación vitest:_ `test_sources_table_renders_the_seven_headers_in_document_order_with_tipo_and_estado_split`
- _Verificación vitest:_ `test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_sync_indicator`
  (renombrado por la tarea 3.10 al dejar de haber Switch; antes citaba el mismo test terminado en `_holds_the_switch`)

#### Scenario: la celda de sincronización muestra el estado y no es accionable

- **GIVEN** una fuente cuyo estado de sync es "suspendida por movimiento"
- **WHEN** se renderiza la fila
- **THEN** la celda `Sincronización` comunica ese estado
- **AND** no contiene ningún control interactivo (ni `switch`, ni `button`, ni `checkbox`)
- _Verificación vitest:_ `test_sincronizacion_cell_shows_the_state_and_exposes_no_interactive_control`

#### Scenario: los siete estados de sync son visualmente distinguibles

- **GIVEN** siete filas, una por cada estado normado del conjunto cerrado
- **WHEN** se leen sus celdas de `Sincronización`
- **THEN** cada una expone un texto accesible distinto
- _Verificación vitest:_ `test_sincronizacion_cell_renders_a_distinct_accessible_label_per_state`
- **NOTA de reconciliación (cinco → siete):** el spec original de `sources-management` normaba
  **cinco** estados textualmente. El conjunto cerrado que el backend publica y que la UI implementa
  tiene **siete**; los dos agregados son `removed_in_drive` y `not_synced`. Este delta unifica en
  siete en todas sus menciones (`:29`, este escenario y el bloque de tipos del final), y hay un test
  que prueba que las siete etiquetas son distintas entre sí.

#### Scenario: el estado se refresca sin navegar ni depender de la fila montada

- **GIVEN** la tabla montada y un cambio de estado de sync en el servidor
- **WHEN** se invalida la query de fuentes
- **THEN** la celda refleja el estado nuevo
- **AND** ningún `onSuccess` de mutación participa del refresco
- _Verificación vitest:_ `test_sync_state_refreshes_by_query_invalidation_not_by_mutation_callback` — **a crear**

(Previously: la celda `Colección` era *"el nombre de la ÚNICA colección de la respuesta"*, un solo
prop del caller pintado igual en todas las filas, y la lista de columnas de este requirement todavía
decía `Proyecto` aunque el header ya se llamaba `Colección`.)

#### Scenario: con varias colecciones, cada fila nombra la suya

- **GIVEN** la selección con dos colecciones, `"Tienda Nube"` y `"Otro Proyecto"`, con una fuente cada una
- **WHEN** se renderiza la tabla
- **THEN** la celda `Colección` de cada fila muestra el nombre de la colección de esa fila, no el de
  la otra
- _Verificación vitest:_ `test_sources_table_renders_each_rows_own_collection_name`
  (`SourcesTable.test.tsx`)

---

### Requirement: orden-de-columna-solo-donde-ordenar-significa-algo (agregado por `sources-table-column-normalization-and-sorting`)

Las columnas ordenables MUST ser exactamente **`Documento`, `Formato`, `Colección`, `Fragmentos`,
`Tipo` y `Estado`**. `Sincronización` y `Acciones` MUST NOT exponer ningún control de orden, y el
motivo MUST quedar escrito en un comentario en cada una:

- `Sincronización` — ya tiene dato de backing, pero ordenar por él no es una necesidad declarada por
  ningún requerimiento, y agregarlo sería inventar comportamiento. Se mantiene sin control de orden
  **por decisión de alcance, no por falta de campo**.
- `Acciones` — no es dato.

`Colección` MUST ordenar por el **nombre visible** de la colección de cada fila, con el mismo
comparador (`es`, `numeric`) y el mismo desempate por `name` ascendente que el resto de las columnas
(`§comparador-de-orden-locale-estable-y-nulls-last`). No tiene nulos: toda fila lleva la colección
cuya respuesta la trajo. `Colección` MUST NOT tener filtro de columna: el selector de colecciones de
la toolbar ya filtra ese campo, y dos controles sobre un campo son dos fuentes de verdad
(`§un-solo-control-por-campo-filtrado`).

(Previously: `Colección` MUST NOT exponía control de orden porque el endpoint es por colección en el
path y **todas las filas llevaban el mismo valor**. Con
`§seleccion-multiple-de-colecciones-en-fuentes` esa premisa cae: la tabla une las respuestas de
varias colecciones y la columna tiene valores distintos.)

(Previously: el motivo normado para `Sincronización` era *"es un Switch sin campo de backing;
ordenar filas por un control sin estado es ordenar por nada"* — afirmación que este ciclo vuelve
falsa al darle backing.)

El control de orden MUST ser un `<button>` real **dentro** del `<th>`, nunca un `onClick` sobre el
`<th>`: un `th` no es focusable ni activable por teclado, así que un handler ahí deja la columna
inalcanzable sin mouse. El `<th>` MUST llevar `aria-sort` con `ascending` / `descending` cuando es la
columna activa y `none` cuando no lo es.

Un click sobre una columna inactiva MUST ordenarla ascendente; sobre la columna activa ascendente
MUST invertirla a descendente; sobre la columna activa descendente MUST volver al estado **sin
orden**, y MUST resetear la dirección a `asc` junto con eso para que un click posterior en otra
columna no herede un `desc` rancio. El ciclo es de **tres** estados (asc → desc → sin orden).

El tercer estado no es una pulsación de más: **sin orden es el ORDEN DE FETCH**, y
`GET /collections/{collection_id}/sources` devuelve `ORDER BY s.created_at DESC` (`_LIST_SOURCES_SQL`),
o sea la fuente más nueva primero. Con varias colecciones elegidas, el orden de fetch es la
concatenación de las respuestas **en el orden en que `GET /collections` lista las colecciones**, cada
una con su propio `created_at DESC`: la más nueva de cada colección encabeza su tramo, no la más
nueva de todas — que es la vista que quiere alguien que acaba de subir un
documento. `SourceSummary` NO lleva `created_at`, así que el cliente no puede reconstruir ese orden
ordenando por ninguna columna: la única vuelta es dejar de ordenar. Un ciclo de dos estados vuelve
inalcanzable, salvo recargando, el orden con el que la página abre.

La objeción de legibilidad contra un tercer estado no sobrevive a lo que el estado significa:
asumía que "sin orden" era un estado POR COLUMNA, y entonces un `aria-sort="none"` sería ambiguo
con "ordenable pero inactiva". No es por columna, es de la tabla: cuando está activo NINGUNA
columna está ordenada, así que todos los encabezados leyendo "inactiva" es exactamente la verdad.

#### Scenario: cada columna ordenable ordena en las dos direcciones

- **GIVEN** filas con valores distinguibles en la columna
- **WHEN** se activa su control de orden una vez y luego otra
- **THEN** el primer click ordena ascendente y el segundo descendente
- _Verificación vitest:_ `test_sources_table_section_sorts_each_sortable_column_in_both_directions`
  (vive en `SourcesTableSection.test.tsx`, no en `SourcesTable.test.tsx`: `SourcesTable` reporta el
  cambio de orden hacia arriba pero no ordena nada, así que el test que prueba que ordenar de verdad
  reordena filas tiene que montar el componente que aplica el pipeline)

#### Scenario: el tercer click devuelve al orden de fetch

- **GIVEN** una columna ordenable ya activa en descendente
- **WHEN** se activa su control de orden una vez más
- **THEN** la tabla queda sin orden (`sortKey` nulo) y vuelve a renderizar el orden en que el
  endpoint devolvió las filas, y la dirección queda reseteada en `asc`
- _Verificación vitest:_ `test_toggling_the_active_descending_column_returns_to_the_unsorted_fetch_order`
  (que fija también el reset de la dirección) y
  `test_the_cycle_closes_so_a_fourth_press_sorts_ascending_again`

#### Scenario: las columnas no ordenables no exponen control de orden

- **GIVEN** la tabla renderizada con filas
- **WHEN** se buscan controles de orden en `Sincronización` y `Acciones`
- **THEN** no hay ninguno
- _Verificación vitest:_ `test_sources_table_exposes_no_sort_control_on_sync_or_actions`
  (renombrado desde `test_sources_table_exposes_no_sort_control_on_project_sync_or_actions`, que
  afirmaba también la ausencia en `Colección`)

#### Scenario: Colección ordena por el nombre de la colección de cada fila

- **GIVEN** filas de tres colecciones cuyos nombres ordenan distinto que su orden de fetch
- **WHEN** se activa el control de orden de `Colección` una vez y luego otra
- **THEN** el primer click agrupa las filas por nombre de colección ascendente y el segundo
  descendente, y dentro de una misma colección las filas siguen por `name` ascendente
- _Verificación vitest:_ `test_sources_table_section_sorts_by_collection_in_both_directions`
  (`SourcesTableSection.test.tsx`) y `test_sources_table_collection_column_is_sortable`
  (`SourcesTable.test.tsx`)

#### Scenario: aria-sort refleja la columna activa y su dirección

- **GIVEN** la tabla ordenada por `Formato` descendente
- **WHEN** se leen los `aria-sort` de todos los `<th>`
- **THEN** el de `Formato` es `descending` y el de cada otra columna ordenable es `none`
- _Verificación vitest:_ `test_sources_table_aria_sort_reflects_the_active_column_and_direction`

---

### Requirement: orden-y-filtro-son-cliente-sobre-el-dataset-completo (agregado por `sources-table-column-normalization-and-sorting`)

El ordenamiento y el filtrado de esta tabla MUST ser puros y del lado del cliente sobre el dataset
**completo en memoria**, y el backend MUST NOT cambiar por este requirement. Cada colección
elegida se pide con una request propia (`GET /collections/{collection_id}/sources`, clave
`['sources', collection_id]`) que trae **todas** sus fuentes, y `list_sources` no acepta paginación,
ordering ni filtros. El dataset completo es la **unión** de esas respuestas.

(Previously: *"`useSources(projectId)` trae todas las fuentes del proyecto en una request"* — una sola
colección, una sola request.)

Esa es la precondición que hace correcto el diseño: un header de orden no puede mentir sobre filas
que no ve porque las ve todas. Si la cantidad de fuentes por proyecto creciera a miles, la paginación
MUST mudarse al servidor y el ordenamiento y el filtrado MUST mudarse con ella en el mismo cambio.
Esa frontera queda **registrada, no construida**.

#### Scenario: las funciones de orden y filtro son puras y totales

- **GIVEN** una lista vacía, una lista con un `format_label` nulo, y una clave de orden nula
- **WHEN** se llama a las funciones de orden y filtro
- **THEN** ninguna tira, ninguna devuelve `undefined`, y ninguna muta el array de entrada
- _Verificación vitest:_ `test_sort_sources_is_total_and_does_not_mutate_its_input`,
  `test_filter_sources_is_total_on_an_empty_list_and_a_null_format_label`

#### Scenario: con una respuesta todavía en vuelo, la tabla lo declara

- **GIVEN** dos colecciones elegidas, una ya respondida y otra todavía cargando
- **WHEN** se renderiza la tabla
- **THEN** las filas que llegaron se muestran y un indicador de estado dice que faltan colecciones
  por cargar, así que ni el total de la paginación ni un orden se leen como los del conjunto completo
- _Verificación vitest:_ `test_sources_panel_shows_arrived_rows_with_a_partial_loading_status`
  (`SourcesPanel.test.tsx`)

---

### Requirement: la-copy-de-estados-vacios-de-fuentes-dice-coleccion

Los textos de estado vacío de la pantalla de fuentes MUST decir **colección**, no **proyecto**. Son
dos, los dos en `SourcesPanel`:

| Estado | Hoy | Debe decir |
|---|---|---|
| sin colección seleccionada | "Seleccioná un proyecto para ver sus fuentes." | colección |
| colección sin fuentes | "No hay fuentes ingresadas aún para este proyecto." | colección |
| varias colecciones sin fuentes | — | "No hay fuentes ingresadas aún en las colecciones elegidas." |

Es la misma deriva de nomenclatura del renombre ADR-040 que el delta de `chat-query` corrige en el
selector: el componente, el hook, el store, el endpoint y el modelo de respuesta ya dicen colección,
y sólo la copy visible quedó atrás.

**La conducta MUST NOT cambiar.** `/sources` sigue pidiendo al menos una colección antes de llamar a
la API. "Sin colección seleccionada" es, desde `§seleccion-multiple-de-colecciones-en-fuentes`, la
**selección de fuentes vacía** (el usuario destildó todas, o el conjunto resuelto no tiene ninguna),
no la ausencia de `activeCollectionId`, que `/sources` ya no lee
—el endpoint está anidado bajo `/collections/{collection_id}/sources` y exige membresía, así que ahí
la colección seleccionada sí decide qué se pide—, y `/sources` **MUST** seguir ofreciendo el conjunto
resuelto **completo**, sin el filtro por carpeta vinculada que norma la bitácora: una colección sin
carpeta de Drive es una colección legítima a la que se le van a cargar fuentes.

El control positivo de alcance que ya vive en `chat-query`
—`§las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`, scenario *"`/sources` sigue
pidiendo un proyecto"*— MUST seguir verde con la copy nueva: su propiedad es que el prompt **existe**,
no cuál es su cadena.

#### Scenario: sin colección seleccionada, fuentes pide elegir una colección

- **GIVEN** la pantalla de fuentes con la selección de fuentes vacía
- **WHEN** se renderiza
- **THEN** el prompt nombra colección y no contiene "proyecto"
- **AND** no se emite ninguna petición de fuentes
- _Verificación vitest:_ `test_sources_page_prompt_says_collection_and_still_skips_the_request` — **EXISTENTE**
  (reemplaza la aserción literal de `sources-page.test.tsx:213`, que busca la cadena vieja exacta y
  quedaría roja. La segunda mitad es el control anti-vacuidad: sin ella, borrar el prompt entero
  haría pasar el test)

#### Scenario: una colección sin fuentes lo dice nombrando colección

- **GIVEN** una colección activa cuyo listado devuelve cero fuentes
- **WHEN** se renderiza el panel
- **THEN** el mensaje nombra colección y no contiene "proyecto"
- _Verificación vitest:_ `test_sources_panel_empty_message_says_collection` — **EXISTENTE**
  (hoy `SourcesPanel.test.tsx:152` afirma `/no hay fuentes ingresadas/i`, que matchea con la copy
  vieja y con la nueva: ese test **no puede fallar** por este cambio, así que hace falta uno que sí)

(Previously: *"`/sources` sigue pidiendo una colección antes de llamar a la API"*, con "sin colección"
leído como `activeCollectionId` nulo, y el scenario partía de *"la pantalla de fuentes sin colección
activa"*.)
