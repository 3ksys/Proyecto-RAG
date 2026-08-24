# Delta: sources-management — sources-table-column-normalization-and-sorting

> **Idioma.** Español neutro, igual que `openspec/specs/sources-management/spec.md`: los bloques de
> abajo agregan texto normativo español dentro de un archivo español al archivar. Keywords RFC 2119,
> encabezados, `GIVEN/WHEN/THEN`, slugs y nombres de test quedan en inglés. El resto de los
> artefactos del cambio (código, comentarios, docstrings, nombres de test) va en inglés per el
> contrato del repo.
>
> **Carril MEDIO**, declarado antes de elegir fases: agrega capability de UI nueva (ordenamiento y
> filtrado por columna) y toca varios módulos del frontend, pero **no** hay migración, **no** hay
> endpoint nuevo y **no** se toca auth/RLS/multitenancy. Spec + tasks, apply en dos batches, un
> lente.
>
> ## Corrección al briefing: NO hay ningún MUST colgado que retirar
>
> El briefing pedía "actualizar cada afirmación normativa sobre el conjunto de columnas, el conteo, y
> los dos headers renombrados" en `openspec/specs/sources-management/spec.md`, y grepear el corpus de
> specs vivas por nombres de columna y conteos de celdas. **Se hizo el grep y el corpus vivo no
> contiene NINGUNA afirmación normativa sobre las columnas de esta tabla.** Evidencia:
>
> - `grep -rn "Sincroniz" openspec/specs/` → **0 resultados**.
> - `grep -rn "Fragmentos" openspec/specs/` → **0 resultados**. Los únicos dos archivos del repo que
>   nombran esos headers son artefactos de métricas, no specs:
>   `openspec/metrics/figma-migration-ledger.json` y `openspec/metrics/figma-migration-smoke-test.md`.
> - `grep -rn "SourcesTable\|SourceTableRow" openspec/` → exactamente **2** menciones, ambas en
>   `sources-management/spec.md` (`delete-affordance-gated-by-delete-tier` línea 644 y
>   `source-list-keyed-by-source-id` línea 674). Ninguna de las dos restringe el conjunto de
>   columnas, su orden ni su cantidad: la primera fija el gate RBAC del control de borrado, la
>   segunda fija que la fila se indexa por `source.id`. **Las dos siguen siendo verdaderas palabra
>   por palabra después de este cambio** y por eso NO se modifican.
>
> Consecuencia: este delta es **ADDED puro**. El conjunto de columnas nunca estuvo normado; vivía
> únicamente en el docstring de `SourceTableRow.tsx` y en el checklist manual de smoke test. Este
> cambio lo sube a spec por primera vez, que es lo que evita el próximo MUST colgado — no lo repara,
> lo previene.
>
> **Artefacto de métricas que SÍ queda falso y se corrige en el mismo lote:**
> `openspec/metrics/figma-migration-smoke-test.md` líneas 18-21 afirman el orden viejo de 5 columnas
> y que "Estado" describe si la sincronización está activa. Es un checklist manual, no texto
> normativo, pero afirma algo que deja de ser cierto, así que se actualiza acá y no se deja
> contradiciendo la spec.
>
> ## Frontera de escala — registrada a propósito, NO construida
>
> Todo el ordenamiento y filtrado de este cambio es **cliente sobre el dataset completo en memoria**,
> y ese es el único motivo por el que es correcto. Verificado antes de especificar:
> `useSources(projectId)` (`lib/api/useSources.ts`) trae TODAS las fuentes del proyecto en UNA
> request, y `list_sources` (`apps/backend/src/mobeats_kb/api/routers/sources.py:394`) recibe
> únicamente `project_id` — sin paginación, sin ordering, sin filtros. El backend **NO se toca en
> este cambio**.
>
> La garantía que eso compra: un header de orden nunca puede mentir sobre filas que no ve, porque las
> ve todas. Si un proyecto llegara a miles de fuentes, la paginación MUST mudarse al servidor y el
> ordenamiento y filtrado MUST seguirla en el mismo movimiento — paginar en el servidor mientras se
> ordena en el cliente ordenaría sólo la página visible bajo un header que promete el conjunto
> entero. Queda registrado como frontera conocida, **no** implementado: construir hoy para miles de
> filas sería especular sobre un volumen que ningún proyecto tiene.
>
> ## Modo testing
>
> vitest/jsdom, sin backend, sin testcontainers — no aplica `KB_REQUIRE_INTEGRATION`. El
> ordenamiento por locale se prueba con `Intl.Collator("es")` real (Node 20 trae ICU completo:
> `Intl.Collator.supportedLocalesOf(["es"])` → `["es"]`, verificado en este entorno), no con un
> comparador mockeado.

## ADDED Requirements

### Requirement: tabla-de-fuentes-una-columna-un-hecho

La tabla de `/sources` MUST renderizar exactamente estas columnas, en este orden:

`Documento | Formato | Proyecto | Fragmentos | Tipo | Estado | Sincronización | Acciones`

Siete columnas base; la octava (`Acciones`) MUST renderizarse **sólo** cuando el rol habilita el
borrado, per `delete-affordance-gated-by-delete-tier` (requirement que este delta no modifica).

Cada columna MUST llevar **un solo hecho**:

| Header | Contenido | Campo |
|---|---|---|
| `Documento` | el nombre de la fuente | `SourceSummary.name` |
| `Formato` | el label del formato de archivo, o "Sin formato" | `SourceSummary.format_label` |
| `Proyecto` | el nombre del ÚNICO proyecto de la respuesta | prop del caller |
| `Fragmentos` | la cantidad de chunks, "—" cuando es 0 | `SourceSummary.chunk_count` |
| `Tipo` | el chip de tipo de fuente | `SourceSummary.type` |
| `Estado` | el chip de estado de ingesta | `SourceSummary.status` |
| `Sincronización` | el Switch de sincronización automática | ningún campo de backend |
| `Acciones` | el control de borrado | — |

Esto **reemplaza deliberadamente** el mapeo anterior, en el que la celda `Sincronización` empacaba
DOS chips (tipo + estado de ingesta) y el header `Estado` etiquetaba el Switch. Ese mapeo era fiel al
frame de Figma (`932:22366`) y era la fuente de un defecto de nombres: el dropdown "Estado" de la
toolbar filtraba `.status`, que se mostraba bajo el header `Sincronización`. Después de este cambio
`Estado` nombra el estado de ingesta y `Sincronización` nombra el Switch, así que **el nombre y el
dato coinciden**.

La desviación respecto de Figma MUST quedar documentada en los docstrings de `SourcesTable.tsx` y
`SourceTableRow.tsx` como **deliberada y ahora mayor** (el frame tiene 5 columnas; esta tabla tiene
7 u 8), nunca como una brecha de fidelidad pendiente de cerrar.

El Switch de `Sincronización` MUST seguir renderizándose siempre `disabled` y `aria-checked="false"`:
no existe ningún endpoint de sync/resync en `sources.py`, así que no hay valor que el control pueda
leer ni escribir. Renombrar el header NO le agrega backing.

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
- **THEN** son, en orden: nombre, formato, proyecto, fragmentos, chip de tipo, chip de estado,
  Switch, y (si aplica) borrado
- _Verificación vitest:_ `test_source_table_row_places_every_fact_in_its_own_positional_cell`

#### Scenario: el header renombrado ya no miente sobre el dato que etiqueta

- **GIVEN** la tabla renderizada
- **WHEN** se leen los headers en orden de documento
- **THEN** son `Documento`, `Formato`, `Proyecto`, `Fragmentos`, `Tipo`, `Estado`, `Sincronización`
  (más `Acciones` cuando el rol lo habilita)
- **AND** la celda bajo `Estado` contiene el chip de estado de ingesta, no el Switch
- **AND** la celda bajo `Sincronización` contiene el Switch, no un chip
- _Verificación vitest:_
  `test_sources_table_renders_the_seven_headers_in_document_order_with_tipo_and_estado_split`,
  `test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_switch`

---

### Requirement: orden-de-columna-solo-donde-ordenar-significa-algo

Las columnas ordenables MUST ser exactamente **`Documento`, `Formato`, `Fragmentos`, `Tipo` y
`Estado`**. `Proyecto`, `Sincronización` y `Acciones` MUST NOT exponer ningún control de orden, y el
motivo MUST quedar escrito en un comentario en cada una:

- `Proyecto` — el endpoint es per-project por path, así que **todas las filas llevan el mismo
  valor**. Un control de orden acá es un no-op que publicita una capacidad que no tiene.
- `Sincronización` — es un Switch sin campo de backing. Ordenar filas por un control sin estado es
  ordenar por nada.
- `Acciones` — no es dato.

El control de orden MUST ser un `<button>` real **dentro** del `<th>`, nunca un `onClick` sobre el
`<th>`: un `th` no es focusable ni activable por teclado, así que un handler ahí deja la columna
inalcanzable sin mouse. El `<th>` MUST llevar `aria-sort` con `ascending` / `descending` cuando es la
columna activa y `none` cuando no lo es.

Un click sobre una columna inactiva MUST ordenarla ascendente; sobre la columna activa ascendente
MUST invertirla a descendente; sobre la columna activa descendente MUST volver al estado **sin
orden**, y MUST resetear la dirección a `asc` junto con eso para que un click posterior en otra
columna no herede un `desc` rancio. El ciclo es de **tres** estados (asc → desc → sin orden).

El tercer estado no es una pulsación de más: **sin orden es el ORDEN DE FETCH**, y
`GET /projects/{project_id}/sources` devuelve `ORDER BY s.created_at DESC` (`_LIST_SOURCES_SQL`),
o sea la fuente más nueva primero — que es la vista que quiere alguien que acaba de subir un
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
- **WHEN** se buscan controles de orden en `Proyecto`, `Sincronización` y `Acciones`
- **THEN** no hay ninguno
- _Verificación vitest:_ `test_sources_table_exposes_no_sort_control_on_project_sync_or_actions`

#### Scenario: aria-sort refleja la columna activa y su dirección

- **GIVEN** la tabla ordenada por `Formato` descendente
- **WHEN** se leen los `aria-sort` de todos los `<th>`
- **THEN** el de `Formato` es `descending` y el de cada otra columna ordenable es `none`
- _Verificación vitest:_ `test_sources_table_aria_sort_reflects_the_active_column_and_direction`

---

### Requirement: comparador-de-orden-locale-estable-y-nulls-last

El comparador MUST usar `Intl.Collator`/`localeCompare` con locale **`es`**, nunca `<` sobre strings.
Este dataset contiene "Especificação", "Requisição" y castellano acentuado; una comparación por code
point ordena los acentuados después de la `z` (`"Á"` es U+00C1, `"Z"` es U+005A), lo que produce un
orden visiblemente equivocado en la única columna que el usuario lee primero.

El orden MUST ser **estable**: la clave secundaria MUST ser `name` **ascendente siempre**, en las dos
direcciones y para toda columna. Con muchas filas compartiendo formato o estado los empates son la
norma, no un caso borde, y sin desempate determinístico las filas se sacuden entre renders.

`format_label` es nullable a propósito (una fuente de connector no tiene `content_type` y renderiza
"Sin formato"). Las filas con `format_label == null` MUST ordenarse **últimas en las dos
direcciones** — nulls-last, elegido explícitamente y verificado en ambas, no heredado del
comportamiento accidental del comparador.

Las columnas `Tipo` y `Estado` MUST ordenarse por su **label visible**, no por el valor crudo del
enum: el usuario ve "Transcripción pendiente", no `pending_transcription`, y los dos órdenes no
coinciden (`completed, failed, pending_transcription, processing, queued` vs `Completado, En cola,
Fallido, Procesando, Transcripción pendiente`).

Ese ejemplo justifica la mitad de `Estado`, no la de `Tipo`, y la diferencia importa para poder
verificar el MUST. Para el conjunto CERRADO de 5 valores de `SourceType`, el orden por enum y el
orden por label son **idénticos** (`google_drive`/Google Drive < `manual`/Manual <
`openproject`/OpenProject < `transcript`/Transcript < `video`/Video — `g < m < o < t < v` en los
dos), así que NINGÚN fixture tomado de datos reales puede distinguir una implementación que ordena
por label de una que ordena por el enum crudo. Por eso los resolvers de label MUST seguir siendo
**inyectados** (`SourceLabelResolvers`): esa costura es el único lugar donde la mitad de `Tipo` de
este requirement es demostrable, inyectando un mapeo cuyo orden de labels invierta el del enum.
Un test que use los labels reales para `Tipo` es caracterización, no verificación, y su nombre no
debe afirmar lo contrario.

#### Scenario: un valor acentuado que una comparación naive ubicaría mal

- **GIVEN** filas nombradas `"Zapato"` y `"Ábaco"`
- **WHEN** se ordena `Documento` ascendente
- **THEN** `"Ábaco"` va primero
- **AND** `"Zapato" < "Ábaco"` es `true` por code point, así que el orden correcto sólo puede venir
  del collator
- _Verificación vitest:_ `test_sort_sources_orders_accented_names_by_es_locale_not_code_point`

#### Scenario: `Tipo` ordena por el label que devuelve el resolver, no por el enum

- **GIVEN** un resolver de labels inyectado que mapea `google_drive` a `"Zeta"` y `video` a `"Alfa"`
- **WHEN** se ordena `Tipo` ascendente
- **THEN** la fila `video` va primero y la `google_drive` segunda
- **AND** por enum crudo el orden sería el inverso (`google_drive < video`), así que sólo la
  implementación basada en el label pasa
- _Verificación vitest:_ `test_sort_sources_orders_type_by_its_visible_label` (el caso con datos
  reales vive aparte, como `test_sort_sources_orders_type_in_the_expected_order_for_the_real_taxonomy`,
  y es caracterización: no puede fallar si la implementación vuelve al enum crudo)

#### Scenario: nulls-last en las dos direcciones

- **GIVEN** filas con `format_label` `"CSV Document"`, `null` y `"PDF Document"`
- **WHEN** se ordena `Formato` ascendente y luego descendente
- **THEN** la fila con `null` es la última en ambos casos
- _Verificación vitest:_ `test_sort_sources_puts_null_format_last_in_both_directions`

#### Scenario: el desempate es determinístico con tres filas empatadas

- **GIVEN** tres filas con el mismo `format_label` y nombres `"Gamma"`, `"Alfa"`, `"Beta"`
- **WHEN** se ordena `Formato` en cualquier dirección
- **THEN** las tres quedan en orden `Alfa`, `Beta`, `Gamma`
- _Verificación vitest:_ `test_sort_sources_breaks_ties_by_name_ascending_in_both_directions`

---

### Requirement: filtro-por-columna-conjuntos-cerrados-con-dropdown

Los filtros de columna MUST repartirse por la forma del dominio, no uniformemente:

- `Documento` — texto libre. Es la única columna genuinamente abierta.
- `Formato`, `Tipo`, `Estado` — **dropdown**, nunca caja de texto. Son conjuntos cerrados; una caja
  de texto invita a escribir "PDF" y no matchear nada porque el label es "PDF Document".
- `Fragmentos` — **sin filtro**, sólo orden. Un rango numérico son dos inputs más para una necesidad
  que nadie declaró; el orden ya responde "cuáles son las más grandes".
- `Proyecto` — **sin filtro**. Valor único en todas las filas.
- `Sincronización`, `Acciones` — **sin filtro**.

Las opciones de cada dropdown MUST derivarse del conjunto de filas **SIN filtrar**, no del filtrado
actual: derivarlas del filtrado hace que las opciones desaparezcan mientras el usuario angosta, lo
que se lee como pérdida de datos. Derivar MUST NOT usar `GET /projects/{id}/sources/formats` — las
filas ya cargadas llevan todo label presente, y derivar del dato **no puede** ofrecer una opción que
devuelva cero filas, mientras que el endpoint sí puede.

El dropdown de `Formato` MUST ofrecer su propia opción **"Sin formato"** para las filas con
`format_label == null`, porque son un valor real y filtrable, no una ausencia de valor.

#### Scenario: las opciones se derivan del conjunto sin filtrar

- **GIVEN** filas con formatos `"PDF Document"` y `"CSV Document"`
- **WHEN** el filtro de `Formato` ya está puesto en `"PDF Document"`
- **THEN** el dropdown sigue ofreciendo `"CSV Document"`
- _Verificación vitest:_
  `test_sources_table_section_derives_filter_options_from_the_unfiltered_rows`

#### Scenario: Fragmentos y Proyecto no exponen filtro

- **GIVEN** la tabla renderizada
- **WHEN** se buscan controles de filtro en `Fragmentos` y `Proyecto`
- **THEN** no hay ninguno
- _Verificación vitest:_ `test_sources_table_exposes_no_filter_control_on_fragmentos_or_proyecto`

#### Scenario: Sin formato es una opción propia del dropdown de Formato

- **GIVEN** filas con `format_label` `"PDF Document"` y `null`
- **WHEN** se elige la opción "Sin formato"
- **THEN** queda visible únicamente la fila con `format_label == null`
- _Verificación vitest:_ `test_sources_table_section_filters_to_the_rows_with_no_format_label`

---

### Requirement: un-solo-control-por-campo-filtrado

El dropdown "Estado" de la toolbar MUST **mudarse** a la columna `Estado`. Dos controles filtrando el
mismo campo son dos fuentes de verdad para un solo estado — exactamente la forma que ya produjo bugs
en esta página.

La caja de búsqueda de la toolbar MUST quedarse, pero MUST convertirse en una búsqueda **global**
sobre las columnas de texto: `name`, el label de formato, el label de tipo y el label de estado. Hoy
busca sólo `name`, lo que la volvería un duplicado exacto del filtro de columna `Documento`. Su label
y su placeholder MUST decir que busca en todas las columnas, no "por nombre".

#### Scenario: la toolbar ya no tiene dropdown de Estado

- **GIVEN** `SourcesFilterBar` renderizado
- **WHEN** se busca un control de filtro de estado en la toolbar
- **THEN** no hay ninguno
- _Verificación vitest:_ `test_filter_bar_renders_no_status_dropdown_the_estado_column_owns_it`

#### Scenario: la búsqueda global matchea una columna que NO es el nombre

- **GIVEN** una fuente llamada `"Reporte Anual"` con `format_label` `"PDF Document"`
- **WHEN** se escribe `"pdf"` en la búsqueda global
- **THEN** la fila queda visible
- _Verificación vitest:_ `test_sources_page_global_search_matches_a_non_name_column`

---

### Requirement: orden-de-operaciones-filtrar-ordenar-paginar

El orden MUST ser **filtrar → ordenar → paginar**, exactamente. Paginar antes de ordenar ordena sólo
la página visible mientras el header promete que el conjunto entero está ordenado — una interfaz que
miente sin fallar.

Todo cambio de filtro **y** todo cambio de orden MUST resetear la página a 1. La página ya lo hacía
para los filtros existentes; el reset MUST cubrir cada control nuevo, o el usuario aterriza en una
página vacía.

El estado de vista (clave de orden, dirección, y los filtros de columna) MUST viajar como **un solo
objeto con un solo setter**, no como un prop por campo: `SourcesTableSection` ya recibe siete props y
crecer a diez o doce los vuelve imposibles de mantener alineados. Los props de paginación
(`page` / `pageSize` / `onPageChange` / `onPageSizeChange`) quedan como están.

#### Scenario: la segunda página cambia según el orden, probando que se paginó al final

- **GIVEN** cuatro filas y `pageSize = 2`
- **WHEN** se ordena `Documento` ascendente y se pide la página 2
- **AND** luego se ordena descendente y se pide la página 2
- **THEN** las filas de la página 2 son distintas en los dos casos
- _Verificación vitest:_
  `test_sources_table_section_sorts_the_whole_set_before_paginating_not_the_visible_page`

#### Scenario: la página se resetea a 1 al cambiar un filtro y al cambiar el orden

- **GIVEN** la página en 2
- **WHEN** cambia cualquier filtro de columna, la búsqueda global, o el orden
- **THEN** la página vuelve a 1
- _Verificación vitest:_ `test_sources_page_resets_to_page_one_on_a_filter_change`,
  `test_sources_page_resets_to_page_one_on_a_sort_change`

---

### Requirement: orden-y-filtro-son-cliente-sobre-el-dataset-completo

El ordenamiento y el filtrado de esta tabla MUST ser puros y del lado del cliente sobre el dataset
**completo en memoria**, y el backend MUST NOT cambiar por este requirement. `useSources(projectId)`
trae todas las fuentes del proyecto en una request y `list_sources` no acepta paginación, ordering ni
filtros.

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
