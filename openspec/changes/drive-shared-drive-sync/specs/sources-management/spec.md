# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`. Los tres requirements de abajo se copian COMPLETOS
desde esa spec merge (`:913-977`, `:981-1047` y `:516-554`, con todos sus scenarios) y luego se
editan.

**Por qué el segundo entra:** su justificación normada dice textualmente que `Sincronización` *"es
un Switch sin campo de backing"*. Este ciclo le da backing, así que esa cláusula —que MUST estar
escrita en un comentario del código— pasaría a afirmar algo falso.

**Por qué el tercero entra:** `tipos-api-ts-espejan-contrato-backend-congelado` enumera
`GoogleDriveConfig` campo por campo y exige que `types/api.ts` se actualice **en el mismo PR** que el
schema del backend. El delta de `source-config-schema` le agrega campos, así que dejarlo sin tocar
deja un MUST vivo describiendo un contrato que ya no existe.

> **Simplificación que cae de C2, escrita para que no se redescubra como omisión (tarea 5.8):**
> `getStatusConfig` (`components/molecules/SourceList.tsx`) **no necesita ninguna entrada nueva**.
> Al no agregarse `'suspended'` a `sources.status` —C2 resuelto a favor del spec: la suspensión es
> un hecho de sync y vive en `drive_file_state.state`— el chip de la columna `Estado` conserva
> exactamente su conjunto de valores actual (`queued`, `processing`, `completed`, `failed`,
> `pending_transcription`).
>
> **Y si esa decisión se revirtiera, el compilador lo diría**: el `switch` es exhaustivo sobre
> `SourceStatus` y no tiene `default`, así que un miembro nuevo del union deja una rama sin
> `return` y `tsc --noEmit` falla. Eso convierte esta nota en una observación, no en una guarda que
> haya que recordar.
>
> No confundir con la columna `Sincronización`, que es **otra** columna y **otro** conjunto cerrado
> (`SyncStatus`, siete valores), con su propio mapa de etiquetas en `lib/syncStatus`.

> **Inconsistencia residual declarada, NO resuelta en este ciclo:**
> `filtro-por-columna-conjuntos-cerrados-con-dropdown` (`:1119-1129`) reparte filtros "por la forma
> del dominio" y manda dropdown para los conjuntos cerrados, pero deja `Sincronización` **sin
> filtro**. Al pasar a ser un conjunto cerrado con dato de backing, la regla apuntaría a darle
> dropdown. No se cambia acá porque **ningún requerimiento pide filtrar por estado de sync** y
> agregarlo sería inventar alcance. Queda anotado para que no se redescubra como defecto.

## MODIFIED Requirements

### Requirement: tabla-de-fuentes-una-columna-un-hecho (agregado por `sources-table-column-normalization-and-sorting`)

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
- **THEN** son, en orden: nombre, formato, proyecto, fragmentos, chip de tipo, chip de estado,
  indicador de sincronización, y (si aplica) borrado
- _Verificación vitest:_ `test_source_table_row_places_every_fact_in_its_own_positional_cell`

#### Scenario: el header renombrado ya no miente sobre el dato que etiqueta

- **GIVEN** la tabla renderizada
- **WHEN** se leen los headers en orden de documento
- **THEN** son `Documento`, `Formato`, `Proyecto`, `Fragmentos`, `Tipo`, `Estado`, `Sincronización`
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

---

### Requirement: orden-de-columna-solo-donde-ordenar-significa-algo (agregado por `sources-table-column-normalization-and-sorting`)

Las columnas ordenables MUST ser exactamente **`Documento`, `Formato`, `Fragmentos`, `Tipo` y
`Estado`**. `Proyecto`, `Sincronización` y `Acciones` MUST NOT exponer ningún control de orden, y el
motivo MUST quedar escrito en un comentario en cada una:

- `Proyecto` — el endpoint es per-project por path, así que **todas las filas llevan el mismo
  valor**. Un control de orden acá es un no-op que publicita una capacidad que no tiene.
- `Sincronización` — ya tiene dato de backing, pero ordenar por él no es una necesidad declarada por
  ningún requerimiento, y agregarlo sería inventar comportamiento. Se mantiene sin control de orden
  **por decisión de alcance, no por falta de campo**.
- `Acciones` — no es dato.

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

### Requirement: tipos-api-ts-espejan-contrato-backend-congelado

`types/api.ts` MUST definir los tipos TypeScript que espejan exactamente los schemas Pydantic
congelados del backend para la capability de sources. Específicamente:

- `SourceType`: union literal `"google_drive" | "openproject" | "transcript" | "video" | "manual"`
- `GoogleDriveConfig`: `{ type: "google_drive"; folder_id: string; file_id?: string; drive_id?: string; relative_path?: string }`
- `OpenProjectConfig`: `{ type: "openproject"; project_identifier: string; api_url: string }`
- `TranscriptConfig`: `{ type: "transcript"; meeting_id: string }`
- `VideoConfig`: `{ type: "video"; video_url: string }`
- `ManualConfig`: `{ type: "manual"; filename: string; content_type: string }`
- `SourceConfig`: discriminated union de los 5 tipos anteriores discriminada por `type`
- `CreateSourceRequest`: `{ name: string; config: SourceConfig }`
- `CreateSourceResponse`: `{ source_id: string; job_id: string; status: string }`
- `SyncStatus`: union literal del conjunto **cerrado** de estados de sincronización que el backend
  publica; MUST NOT ser `string`, porque un `string` no obliga a la UI a contemplar los siete
  casos (`api-endpoints` norma cinco textualmente; el conjunto cerrado publicado tiene siete)

MUST NOT inventar campos que no existan en el backend (ej. `api_key`, `project_url`, `text`).
MUST NOT omitir campos requeridos. Si el backend cambia el schema, `types/api.ts` MUST ser
actualizado en el mismo PR.

(Previously: `GoogleDriveConfig` era `{ type: "google_drive"; folder_id: string }` y no existía
`SyncStatus`. **Este requirement obliga a que el cambio de schema del backend y el de `types/api.ts`
viajen en el mismo PR**, así que el delta de `source-config-schema` lo arrastra por contrato — no es
una mejora opcional.)

#### Scenario: tipos son compatibles con el contrato del backend (typecheck)

- **GIVEN** los tipos definidos en `types/api.ts`
- **WHEN** se ejecuta `npx tsc --noEmit`
- **THEN** exit code 0 — el compilador no reporta errores de tipo en los tipos de la API
- _Verificación:_ `npm run typecheck` (`tsc --noEmit`) desde `apps/frontend`
  — **corregido en la tarea 5.2**: la cita anterior nombraba `test_api_types_typecheck_clean`,
  un test de vitest que no existe y que **no podría** hacer este trabajo. El instrumento de un
  escenario de compilación es el compilador, no el runner de tests.

#### Scenario: CreateSourceRequest con tipo openproject tiene project_identifier y api_url

- **GIVEN** el tipo `CreateSourceRequest` con `config` de tipo `OpenProjectConfig`
- **WHEN** se construye `{ name: "n", config: { type: "openproject", project_identifier: "p", api_url: "https://op.example.com" } }`
- **THEN** TypeScript acepta la construcción sin error (inferencia de tipo en tiempo de compilación)
- _Verificación:_ `npm run typecheck` sobre la fixture `openProjectConfig` de
  `apps/frontend/types/api.test-types.ts` — **corregido en la tarea 5.2**: la cita anterior
  nombraba `test_openproject_config_type_accepts_correct_fields`, que no existe. La cobertura
  equivalente sí: la fixture se compila con `tsc`, y su forma en runtime la afirma el `it(...)`
  `"OpenProjectConfig has project_identifier and api_url"` de `types/api.test.ts`. Se cita por
  **nombre de símbolo** y no por línea, a propósito.

#### Scenario: SourceConfig con campo api_key no compila (campo no existe en el backend)

- **GIVEN** el tipo `SourceConfig`
- **WHEN** se intenta asignar `{ type: "openproject", project_identifier: "p", api_url: "u", api_key: "secret" }` a `SourceConfig`
- **THEN** TypeScript rechaza la asignación con error de compilación (excess property check)
- _Verificación:_ `npm run typecheck` sobre la fixture negativa `_badOpenProject` de
  `apps/frontend/types/api.test-types.ts`, cuyo `@ts-expect-error excess legacy api_key field
  must be rejected` **falla la compilación si el campo de más deja de ser rechazado**
  — **corregido en la tarea 5.2**: la cita anterior nombraba
  `test_source_config_rejects_unknown_fields`, que no existe.

#### Scenario: un estado de sync fuera del conjunto cerrado no compila

- **GIVEN** el tipo `SyncStatus`
- **WHEN** se intenta asignarle un literal que no pertenece al conjunto publicado por el backend
- **THEN** TypeScript rechaza la asignación
- _Verificación vitest:_ `test_sync_status_type_rejects_a_value_outside_the_closed_set` — **a crear**

## ADDED Requirements

### Requirement: ruta-relativa-mostrada-sin-su-primer-segmento

La ruta relativa de una fuente proveniente de Drive MUST llegar a la UI **sin su primer segmento**
(§7.1 `:638-655`). Ese primer segmento ES la carpeta de sensibilidad, y mostrarlo filtra la
clasificación del documento a quien no tiene por qué verla.

**El recorte MUST ocurrir en el serializador de respuesta del backend, NO en el cliente** (D19).
Recortar en la UI dejaría el segmento clasificado viajando dentro del JSON, o sea que no recortaría
nada donde importa: cualquiera con la respuesta en la mano lee la sensibilidad. Tampoco vive en la
query, porque la misma fila de `drive_file_state` la consumen otros lectores que necesitan el valor
completo. El valor **almacenado** MUST seguir completo (ver `drive-sync`).

> **Corregido en la tarea 5.2.** La versión previa de este requirement decía *"el recorte MUST vivir
> en la capa de presentación"* y citaba tres verificadores de vitest que nunca se escribieron, porque
> D19 movió el recorte al backend antes de que existieran. Un MUST que la implementación contradice
> y tres citas colgadas son el mismo defecto visto dos veces; se cierran juntos.

Una ruta de un solo segmento (archivo en la raíz de la carpeta vinculada) MUST llegar vacía, nunca
con ese único segmento.

#### Scenario: la ruta mostrada no revela la carpeta de sensibilidad

- **GIVEN** una fuente cuya ruta almacenada es `Confidencial/Contratos/acuerdo.docx`
- **WHEN** el backend serializa la fuente
- **THEN** la ruta publicada es `Contratos/acuerdo.docx`
- **AND** no contiene `Confidencial`
- _Verificación pytest:_ `test_relative_path_response_strips_the_sensitivity_first_segment`

#### Scenario: ninguna de las tres sensibilidades aparece como primer segmento

- **GIVEN** rutas almacenadas que empiezan con `Público interno`, `Restringido` y `Confidencial`
- **WHEN** el backend las serializa
- **THEN** ninguna ruta publicada empieza con alguno de esos tres literales
- _Verificación pytest:_ `test_relative_path_response_never_starts_with_a_sensitivity_label`

#### Scenario: una ruta de un solo segmento no filtra nada

- **GIVEN** una fuente cuya ruta almacenada es `Restringido/informe.pdf`
- **WHEN** el backend serializa la fuente
- **THEN** la ruta publicada es `informe.pdf`
- _Verificación pytest:_ `test_relative_path_response_handles_a_file_at_the_linked_folder_root`

#### Scenario: una ruta que es SOLO el segmento clasificado no publica nada

- **GIVEN** una fuente cuya ruta almacenada es `Confidencial`, sin separador
- **WHEN** el backend serializa la fuente
- **THEN** la ruta publicada es vacía, nunca ese único segmento
- _Verificación pytest:_ `test_relative_path_response_shows_nothing_for_a_single_segment_path`
