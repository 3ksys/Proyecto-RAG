# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`. Carril **Medio**. Fuente: brief resuelto del
orquestador. La copia citada en este delta va en voseo (es copia de UI).

**Requirements revisados y NO modificados**, con motivo:

- `delete-affordance-gated-by-delete-tier` — su contrato (`onRequestDelete` opcional, control de
  borrado solo si se provee, gate por sujeto Admin) sigue intacto. El reintento es un prop **hermano**,
  especificado aparte en `fila-fallida-reintentable-ofrece-reintentar`.
- `queued-status-renderizado-sin-polling` — habla del alta (`useCreateSource`). La regla equivalente
  para el reintento (sin polling, estado real del servidor) va en
  `reintento-desde-el-panel-refresca-por-invalidacion`.

## MODIFIED Requirements

### Requirement: failed-source-shows-reason-and-correlation-id

A source row in status `failed` MUST show a failure reason drawn from a closed, predefined set of
user-facing messages, plus a correlation identifier the user can reference when asking for help —
in **every** surface that lists sources, the `/sources` table included (see
`fila-fallida-de-la-tabla-expone-motivo-y-codigo`). The row MUST NOT display an exception string, an
HTTP-like status code, a file path, or any other server-internal detail. A failure that does not
match any known reason MUST degrade to a generic message rather than showing nothing or raw data.
The correlation identifier is the source `id` (first 8 characters shown, full value available).

The closed set, produced by the failure-code classifier in `application/services/` (formerly
`_failure_code()` in `api/routers/sources.py`; see `ingestion-pipeline
§reintento-de-fuente-fallida-con-lista-cerrada-de-codigos`) and consumed by `FAILURE_REASON_COPY` in
`apps/frontend/components/molecules/SourceList.tsx`, MUST be:
`parse_failed`, `persistence_failed`, `storage_failed`, `timeout_failed`, `orphaned`,
`drive_fetch_failed`, `drive_too_large`, `no_text_extracted`, `enqueue_failed`,
`invalid_job_payload`, `embedding_throttled`, plus the fallback `unknown`. Both halves of each pair
MUST change together; a code on only one side is not complete. The `SourceSummary` schema
description (OpenAPI) and the `SourceSummary` comment in `apps/frontend/types/api.ts` MUST list the
same set.

The **retryable** codes are `embedding_throttled`, `orphaned`, `persistence_failed`,
`enqueue_failed`, `storage_failed` and `timeout_failed` (backend-owned allowlist; the frontend
mirrors it, see `fila-fallida-reintentable-ofrece-reintentar`).

Rules per class that the copy MUST honour:

1. `persistence_failed` — failure **after a successful parse** other than embedding saturation. Its
   copy MAY assert the file was read, MUST point to «Reintentar» and MUST NOT instruct «Sobrescribir»
   nor a re-upload (a Drive source has nothing to re-upload).
2. `storage_failed` — any `StorageError` while retrieving the raw object. Its copy MUST NOT claim the
   file was read and MUST NOT instruct a re-upload. The worker MUST distinguish it **by exception
   type**, in an `except StorageError` branch above the generic one. Its copy MUST point to
   «Reintentar» and MAY keep the team plus correlation identifier as the path if it happens again.
3. `embedding_throttled` — the embeddings provider stayed saturated after the automatic retries
   (`ingestion-pipeline` §saturacion-de-embeddings-reintenta-el-job-con-espera-creciente). Its copy,
   in voseo, MUST say the provider was saturated and that it was retried automatically, MUST NOT
   claim the file was read or saved, MUST NOT instruct «Sobrescribir» nor any action a Drive source
   cannot perform, and MUST point to «Reintentar» as the path to reprocess it.
4. `timeout_failed` — its copy MUST keep naming the size as the likely cause and the advice to split
   the file, MUST NOT claim the file was read nor instruct «Sobrescribir», and MAY offer «Reintentar»
   as a first attempt.
5. `orphaned` and `enqueue_failed` — their copy MUST point to «Reintentar», MUST NOT blame the file
   and MUST NOT instruct a re-upload nor «Sobrescribir».
6. Every retryable code's copy MUST name «Reintentar», in voseo and short. **No non-retryable code's
   copy MUST mention «Reintentar»**: the row offers no such action, and the copy of those codes does
   not change in this cycle.

(Previously: la regla 3 exigía nombrar el identificador de correlación como el camino para
reprocesar la fuente —el equipo la re-encolaba con el comando de operación—; `persistence_failed`
mandaba a volver a subir con «Sobrescribir»; `orphaned` y `enqueue_failed` mandaban a subirla de
nuevo; `storage_failed` mandaba al equipo; no había reglas 4 a 6 ni lista de reintentables; el
clasificador vivía en `api/routers/sources.py`.)

#### Scenario: a classified failure shows its mapped reason and a correlation id

- GIVEN a source in status `failed` with a recognized failure class
- WHEN the row is rendered
- THEN it shows the corresponding closed-set message and a correlation identifier
- _Verificación vitest:_ `test_failure_reason_parse_failed`, `test_correlation_id_renders_first_8_chars_with_full_id_in_title` (`apps/frontend/tests/unit/SourceList.test.tsx`)

#### Scenario: an unclassified failure degrades to generic copy, never raw internals

- GIVEN a source in status `failed` with a failure class outside the known set
- WHEN the row is rendered
- THEN it shows the generic fallback message and a correlation identifier, and no raw exception text, status code, or internal path appears anywhere in the DOM
- _Verificación vitest:_ `test_failure_reason_unknown_degrades_to_generic`, `test_failure_reason_for_a_genuinely_unrecognized_future_code_degrades_to_generic`, `test_failure_reason_null_degrades_to_generic_never_raw`

#### Scenario: the classifier emits exactly the closed set

- GIVEN each producer prefix or literal, and an arbitrary raw text
- WHEN the classifier runs with status `failed` and that raw text
- THEN it returns the matching code, `"unknown"` for the arbitrary text, and `None` for a non-failed status
- _Verificación pytest:_ `test_failure_code_classifies_the_closed_set` (existente, `tests/unit/test_list_sources_endpoint.py`; **cambia**: importa el clasificador desde `application/services/`)

#### Scenario: a chunk-persistence failure shows its actionable copy

- GIVEN a source `failed` whose raw diagnostic came from a `persist_chunks` failure
- WHEN the backend classifies it and the row is rendered
- THEN the classifier returns `"persistence_failed"` and the row shows its mapped copy, which names «Reintentar», does not contain «Sobrescribir» and is not the generic one
- _Verificación pytest:_ `test_failure_code_classifies_persist_chunks_failure_as_dedicated_sentinel`, `test_post_parse_failure_still_classifies_as_persistence_failed`
- _Verificación vitest:_ `test_failure_reason_persistence_failed_is_actionable_not_generic` — **EXISTENTE, cambia de conducta**: hoy asevera `/sobrescribir/`; MUST aseverar `/reintentar/` y la ausencia de `/sobrescribir/`

#### Scenario: a storage-retrieval failure never claims the file was read

- GIVEN a source `failed` whose ingestion raised a `StorageError` from `get_object`
- WHEN the backend classifies it and the row is rendered
- THEN the classifier returns `"storage_failed"`, and the copy neither claims the file was read nor instructs «Sobrescribir»
- _Verificación pytest:_ `test_failing_get_object_never_classifies_as_persistence_failed`, `test_failing_get_object_writes_storage_prefix_and_never_parses`, `test_failure_code_classifies_storage_retrieval_failure_as_its_own_sentinel`
- _Verificación vitest:_ `test_failure_reason_storage_failed_does_not_claim_the_file_was_read`

#### Scenario: an embedding-saturation failure has its own code and a Drive-safe copy

- GIVEN a source `failed` whose diagnostic starts with `embedding_throttled: `
- WHEN the backend classifies it and the row is rendered
- THEN the classifier returns `"embedding_throttled"`, never `"persistence_failed"` nor `"unknown"`
- AND the copy mentions the automatic retry and «Reintentar», does not contain «Sobrescribir», "Leímos" nor "subilo", and is not the generic message
- _Verificación pytest:_ `test_failure_code_classifies_embedding_throttling_as_its_own_sentinel` (`tests/unit/test_list_sources_endpoint.py`)
- _Verificación vitest:_ `test_failure_reason_embedding_throttled_never_sends_to_overwrite_or_claims_the_file_was_read` (`SourceList.test.tsx`) — **EXISTENTE, cambia de conducta**: hoy asevera `/equipo/` y la ausencia de `/botón/`; MUST aseverar `/reintentar/` y dejar de exigir `/equipo/`

#### Scenario: a timeout keeps the size advice and may offer a retry

- GIVEN a source `failed` with code `timeout_failed`
- WHEN the row is rendered
- THEN the copy names the size and splitting the file, names «Reintentar», and contains neither «Sobrescribir» nor "Leímos el archivo"
- _Verificación vitest:_ `test_failure_reason_timeout_failed_offers_retry_but_still_names_size_and_splitting` — a crear (`SourceList.test.tsx`; reemplaza al test que citaba `test_failure_reason_timeout_failed_blames_size_and_never_promises_a_plain_retry`, cuyo nombre deja de ser cierto)

#### Scenario: every retryable code points to «Reintentar» and no other code does

- GIVEN each code of the closed set
- WHEN its copy is rendered
- THEN the copy of each of the six retryable codes matches `/reintentar/i`, and the copy of every non-retryable code (and the generic fallback) does not
- _Verificación vitest:_ `test_failure_reason_mentions_retry_exactly_for_the_retryable_codes` — a crear (`SourceList.test.tsx`, `it.each` sobre el conjunto cerrado)

#### Scenario: the published schema names every code

- GIVEN the closed set above
- WHEN `SourceSummary.model_json_schema()["description"]` is read
- THEN every code of the set appears in it
- _Verificación pytest:_ `test_source_summary_schema_description_names_every_failure_code` (`tests/unit/test_list_sources_endpoint.py`)

---

### Requirement: tabla-de-fuentes-una-columna-un-hecho (agregado por `sources-table-column-normalization-and-sorting`)

La tabla de `/sources` MUST renderizar exactamente estas columnas, en este orden:

`Documento | Formato | Colección | Fragmentos | Tipo | Estado | Sincronización | Acciones`

Siete columnas base; la octava (`Acciones`) MUST renderizarse **sólo** cuando el rol habilita el
borrado (per `delete-affordance-gated-by-delete-tier`) **o** el reintento (per
`fila-fallida-reintentable-ofrece-reintentar`); hoy los dos son del sujeto Admin.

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
| `Acciones` | los controles de la fila: reintentar (solo fila fallida reintentable) y borrar | — |

La columna `Acciones` MUST alojar los dos controles en una sola línea, sin que la fila crezca.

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
pantalla del Área, y está **fuera de alcance de este ciclo**. El reintento de ingesta **no** es un
control de sincronización: vive en `Acciones`, no en `Sincronización`.

El valor mostrado MUST leerse del servidor (invalidación de query o polling) y MUST NOT derivarse de
un callback de mutación: el sync es diferido y la fila puede no estar montada cuando resuelve. El
refresco MUST NOT depender de navegar a la misma ruta — un `<Link>` a la URL actual no produce
cambio de estado.

(Previously: `Acciones` contenía solo el control de borrado y se renderizaba solo cuando el rol
habilitaba el borrado. Antes: el Switch de `Sincronización` MUST seguía renderizándose siempre `disabled` y
`aria-checked="false"` porque no existía ningún endpoint de sync/resync en `sources.py`, así que no
había valor que el control pudiera leer ni escribir.)

#### Scenario: la fila renderiza siete celdas sin Acciones y ocho con Acciones

- **GIVEN** un `SourceSummary` cualquiera
- **WHEN** se renderiza `SourceTableRow` sin `onRequestDelete` ni `onRequestRetry`
- **THEN** la fila tiene exactamente 7 celdas
- **AND** con `onRequestDelete` presente tiene exactamente 8
- _Verificación vitest:_ `test_source_table_row_renders_as_a_table_row_with_seven_cells`,
  `test_sources_table_renders_eight_cells_per_row_when_onRequestDelete_is_supplied`

#### Scenario: con solo el reintento habilitado también hay columna Acciones

- **GIVEN** una fila `failed` reintentable
- **WHEN** se renderiza `SourceTableRow` con `onRequestRetry` y sin `onRequestDelete`
- **THEN** la fila tiene exactamente 8 celdas y la octava contiene el botón de reintento y ningún control de borrado
- _Verificación vitest:_ `test_source_table_row_renders_eight_cells_when_only_onRequestRetry_is_supplied` — a crear (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`)

#### Scenario: cada celda de la fila está en su posición normada

- **GIVEN** una fuente con `name`, `format_label`, `chunk_count`, `type` y `status` distinguibles
- **WHEN** se leen las celdas por posición
- **THEN** son, en orden: nombre, formato, colección, fragmentos, chip de tipo, chip de estado,
  indicador de sincronización, y (si aplica) los controles de la fila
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
- _Verificación vitest:_ `test_sync_state_refreshes_by_query_invalidation_not_by_mutation_callback`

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

### Requirement: fila-fallida-de-la-tabla-expone-motivo-y-codigo

En la tabla de `/sources` (`SourceTableRow`), el chip de estado de una fila `failed` MUST ser un
disparador enfocable por teclado que abre un panel con el motivo del conjunto cerrado y el
identificador de correlación. El panel MUST abrirse con clic y con Enter/Espacio desde el foco (no
solo con hover), MUST cerrarse con Escape devolviendo el foco al disparador, y el disparador MUST
tener un nombre accesible que diga que muestra el motivo del fallo. El motivo MUST salir de la misma
función que usa `SourceRow` (`failureReasonFor`, exportada desde `SourceList.tsx`), sin duplicar el
mapa. MUST NOT agregarse columna: el disparador pertenece a la celda `Estado`. La acción de
reintento NO vive en este panel sino en la celda `Acciones`
(§tabla-de-fuentes-una-columna-un-hecho, §fila-fallida-reintentable-ofrece-reintentar); el panel solo
la nombra a través de la copia del motivo. El panel MUST ser flotante (popover renderizado
en un portal fuera de la tabla), de modo que los contenedores con `overflow` de la tabla no lo
recorten y la fila no crezca al abrirlo; MUST cerrarse también con un clic fuera de él, y si la fila
se desmonta con el panel abierto (filtro, orden, paginación o un refresco que la saca de la vista
tras un reintento), el panel MUST desaparecer con ella.
Una fila que no es `failed` MUST seguir mostrando el chip como hoy, no interactivo. El cambio MUST
pasar los guards transversales (token-ledger, text-field, contraste, no-light-mode).
(Previously: decía *"§tabla-de-fuentes-una-columna-un-hecho no cambia"*, que este cambio vuelve falso
al ampliar `Acciones`; no nombraba el reintento ni el desmontaje por refresco.)

#### Scenario: el chip de una fila fallida abre motivo y código con teclado

- **GIVEN** una fila `failed` con `failure_code = "embedding_throttled"`
- **WHEN** se enfoca el chip con Tab y se presiona Enter
- **THEN** se ve la copia de `embedding_throttled` y `Código:` con los 8 primeros caracteres del `id`, el `id` completo está disponible, y el panel está fuera de la fila (portal)
- _Verificación vitest:_ `test_failed_row_status_chip_opens_reason_and_correlation_id_from_keyboard` (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`)

#### Scenario: el chip abre con clic y cierra con Escape

- **GIVEN** la misma fila
- **WHEN** se hace clic en el chip y luego se presiona Escape
- **THEN** el panel se abre, se cierra y el foco vuelve al chip
- _Verificación vitest:_ `test_failed_row_reason_panel_opens_on_click_and_closes_on_escape_returning_focus`

#### Scenario: el panel se cierra con un clic fuera y desaparece si la fila se desmonta

- **GIVEN** la misma fila con el panel abierto
- **WHEN** se hace clic fuera del panel, o la fila se desmonta con el panel abierto
- **THEN** el panel se cierra; tras el desmontaje no queda contenido flotante en el documento y nada reacciona a clics ni a Escape
- _Verificación vitest:_ `test_failed_row_reason_panel_closes_on_a_second_click_and_on_an_outside_click`, `test_failed_row_reason_popover_disappears_when_the_row_unmounts_while_open`

#### Scenario: el disparador tiene nombre accesible y el panel no filtra internos

- **GIVEN** una fila `failed` con código desconocido
- **WHEN** se abre el panel
- **THEN** el disparador tiene nombre accesible, el panel muestra la copia genérica y el DOM no contiene texto crudo de excepción
- _Verificación vitest:_ `test_failed_row_reason_trigger_has_accessible_name_and_never_shows_raw_text`

#### Scenario: una fila no fallida no tiene disparador

- **GIVEN** una fila `completed`
- **WHEN** se renderiza
- **THEN** el chip no es un botón ni abre panel, y la fila sigue teniendo las mismas celdas
- _Verificación vitest:_ `test_non_failed_row_status_chip_is_not_interactive`

#### Scenario: la tabla y la lista legada usan la misma copia

- **GIVEN** cada código del conjunto cerrado
- **WHEN** se renderiza el panel de la tabla
- **THEN** su texto es igual a `failureReasonFor(code)`
- _Verificación vitest:_ `test_table_reason_panel_uses_the_shared_failure_reason_copy` (`it.each` sobre el conjunto)

## ADDED Requirements

### Requirement: fila-fallida-reintentable-ofrece-reintentar

`SourceTableRow` MUST aceptar dos props opcionales, `onRequestRetry?: (sourceId) => void` e
`isRetrying?: boolean`, y MUST seguir sin hooks de datos (presentación pura). En la celda `Acciones`
MUST renderizar un botón de ícono de reintento **solo** cuando se cumplen las tres condiciones:
`onRequestRetry` se provee, `status === "failed"` y `failure_code` pertenece a la lista de
reintentables del frontend. Esa lista MUST ser exactamente la del backend
(`embedding_throttled`, `orphaned`, `persistence_failed`, `enqueue_failed`, `storage_failed`,
`timeout_failed`) y MUST vivir en un solo lugar del frontend.

El botón MUST tener el nombre accesible `Reintentar {nombre del documento}` — nunca `Reintentar` a
secas, que ya nombra el botón de recarga de colecciones del panel —, MUST llamar a `onRequestRetry`
con el `id` de la fila, y mientras `isRetrying` sea verdadero MUST estar deshabilitado y mostrar un
indicador de progreso. MUST pasar los guards transversales (token-ledger, contraste, no-light-mode).

#### Scenario: una fila fallida reintentable ofrece el botón con el nombre del documento

- **GIVEN** una fila `failed` con `failure_code = "orphaned"` y nombre `Manual de ventas`
- **WHEN** se renderiza con `onRequestRetry` y se hace clic en el botón `Reintentar Manual de ventas`
- **THEN** `onRequestRetry` se llama una vez con el `id` de esa fila
- _Verificación vitest:_ `test_retryable_failed_row_shows_a_retry_button_named_after_the_document_and_passes_its_id` — a crear (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`)

#### Scenario: sin botón para filas no fallidas, códigos no reintentables o sin el prop

- **GIVEN** filas `completed`, `queued` y `processing`; filas `failed` con cada código no reintentable y con `failure_code` nulo; y una fila `failed` reintentable renderizada sin `onRequestRetry`
- **WHEN** se renderizan
- **THEN** ninguna tiene un botón cuyo nombre empiece con `Reintentar`
- _Verificación vitest:_ `test_no_retry_button_for_non_failed_rows_non_retryable_codes_or_without_onRequestRetry` — a crear (`it.each`)

#### Scenario: el botón se deshabilita mientras la fila se reintenta

- **GIVEN** una fila `failed` reintentable con `isRetrying` verdadero
- **WHEN** se hace clic en su botón de reintento
- **THEN** el botón está deshabilitado, muestra el indicador de progreso y `onRequestRetry` no se llama
- _Verificación vitest:_ `test_retry_button_is_disabled_with_a_spinner_while_the_row_is_retrying` — a crear

#### Scenario: la lista del frontend espeja la del backend

- **GIVEN** la lista de reintentables del frontend
- **WHEN** se compara con el literal de los seis códigos del backend
- **THEN** son el mismo conjunto
- _Verificación vitest:_ `test_frontend_retryable_failure_codes_mirror_the_backend_allowlist` — a crear (`SourceList.test.tsx`; su par del backend es `test_retryable_failure_codes_are_exactly_the_closed_allowlist`)

---

### Requirement: reintento-desde-el-panel-refresca-por-invalidacion

`SourcesPanel` MUST poseer el flujo de reintento, junto al de borrado: el gate (sujeto Admin,
`useIsAdminSubject()` sin argumentos, el mismo que el borrado) y la mutación `useRetrySource`. MUST
entregar `onRequestRetry` y el pendiente por fila a la lista que renderiza (incluido `renderList`).

`useRetrySource` MUST llamar a `POST /collections/{collection_id}/sources/{source_id}/retry` vía
`lib/api/client.ts`, con `mutationKey` `["retry-source"]`, y MUST invalidar
`["sources", collection_id]` en un `onSettled` **a nivel hook** — también ante 409, porque el estado
real es desconocido. MUST NOT depender de callbacks por llamada (`mutate(vars, { onSuccess })`): se
pierden al desmontar y con el siguiente `mutate`. El pendiente de **cada fila** MUST derivarse del
estado de mutaciones con esa `mutationKey` filtrado por `source_id`, de modo que dos filas reintentadas
a la vez muestren cada una su propio pendiente.

Un reintento fallido MUST mostrarse en una alerta del panel (`role="alert"`) que nombra el documento,
con copia distinta por causa: 409 — la fuente cambió de estado o su fallo no admite reintento; 503 —
no se pudo poner en la cola, probá de nuevo en un rato; cualquier otro — genérico. La alerta MUST
corresponder al último reintento pedido y MUST NOT contener un botón llamado `Reintentar`.

**Sin polling.** El reintento MUST NOT iniciar polling de `/jobs/{job_id}`; el estado de la fila MUST
ser el que devuelve el servidor tras la invalidación (`queued` se muestra «En cola»), nunca uno
optimista. **Lo que el usuario pierde, aceptado:** el motivo del fallo anterior se reemplaza (no hay
historial), y con el filtro Estado = Fallido la fila reintentada sale de la vista tras el refresco;
los filtros MUST NOT cambiarse solos para retenerla.

#### Scenario: el hook llama a la ruta e invalida las fuentes de esa colección

- **GIVEN** un cliente mockeado que responde 202
- **WHEN** se llama a `mutate({ collection_id, source_id })`
- **THEN** el cliente recibe `POST` a `/collections/{collection_id}/sources/{source_id}/retry` y se invalida `["sources", collection_id]`
- _Verificación vitest:_ `test_use_retry_source_posts_to_the_retry_route_and_invalidates_that_collections_sources` — a crear (`apps/frontend/tests/unit/lib/api/useRetrySource.test.ts`)

#### Scenario: un 409 también invalida, y la invalidación sobrevive a un segundo mutate

- **GIVEN** un cliente que responde 409 a la primera llamada y 202 a una segunda lanzada antes de que resuelva la primera
- **WHEN** las dos mutaciones terminan
- **THEN** `["sources", collection_id]` se invalidó por cada una
- _Verificación vitest:_ `test_use_retry_source_invalidates_on_409_and_for_every_overlapping_mutate` — a crear (mismo archivo; con un `QueryClient` real, no un `vi.fn()` del hook)

#### Scenario: el pendiente es por fila

- **GIVEN** dos filas fallidas reintentables y un reintento en vuelo solo sobre la primera
- **WHEN** se renderiza el panel
- **THEN** el botón de la primera está deshabilitado con indicador de progreso y el de la segunda está habilitado
- _Verificación vitest:_ `test_retry_pending_state_is_per_row_and_derived_from_mutation_state` — a crear (`apps/frontend/tests/unit/SourcesPanel.test.tsx`)

#### Scenario: un error de reintento aparece en una alerta con copia por causa

- **GIVEN** `useRetrySource` respondiendo 409, y por separado 503, y por separado un error sin status
- **WHEN** el usuario pide reintentar una fila
- **THEN** el panel muestra una alerta que nombra el documento con la copia de 409, de 503 o la genérica, aseveradas como cadenas distintas
- _Verificación vitest:_ `test_retry_error_shows_a_panel_alert_with_distinct_409_503_and_generic_copy` — a crear (`SourcesPanel.test.tsx`)

#### Scenario: el botón de fila no choca con el de recarga de colecciones

- **GIVEN** una falla parcial de carga de colecciones y una fila fallida reintentable
- **WHEN** se busca el botón de nombre exacto `Reintentar`
- **THEN** se encuentra uno solo, el de recarga de colecciones, y el de la fila se encuentra por `Reintentar {nombre}`
- _Verificación vitest:_ `test_row_retry_button_name_does_not_collide_with_the_collection_reload_retry` — a crear (`SourcesPanel.test.tsx`)

#### Scenario: tras reintentar, la fila muestra el estado del servidor sin polling

- **GIVEN** un `QueryClient` real y un cliente que devuelve la fila `failed`, responde 202 al reintento y luego devuelve la fila `queued`
- **WHEN** el usuario reintenta la fila
- **THEN** la fila muestra «En cola» y el cliente nunca recibió una URL que contenga `/jobs/`
- _Verificación vitest:_ `test_a_retried_row_shows_the_server_status_after_invalidation_without_polling` — a crear (`SourcesPanel.test.tsx`)

#### Scenario: con el filtro Fallido, la fila reintentada sale de la vista

- **GIVEN** la página con el filtro Estado = Fallido y una fila reintentable
- **WHEN** el reintento termina y la invalidación trae la fila `queued`
- **THEN** la fila ya no está en la tabla y el filtro sigue en Fallido
- _Verificación vitest:_ `test_with_the_failed_filter_a_retried_row_leaves_the_view_after_refetch` — a crear (`apps/frontend/tests/unit/app/sources-page.test.tsx`)

---

### Requirement: boton-actualizar-fuentes-en-la-barra

`SourcesFilterBar` MUST aceptar `onRefresh` e `isRefreshing` y seguir siendo presentación pura. MUST
renderizar un botón de nombre accesible `Actualizar fuentes` **inmediatamente después** del selector
`Colecciones`, en el grupo izquierdo; «Nueva fuente» MUST quedar en el grupo derecho. Mientras
`isRefreshing` sea verdadero el botón MUST estar deshabilitado y mostrar un indicador de progreso.

La página `/sources` MUST cablearlo invalidando **solo** las consultas con prefijo `["sources"]` —
nunca las de colecciones ni las de formatos (`["supported-formats", …]`) — y MUST derivar
`isRefreshing` de las consultas de fuentes en vuelo. El refresco MUST conservar filtros, orden,
página y selección de colecciones, y MUST NOT navegar. MUST pasar los guards transversales
(token-ledger, text-field, contraste, no-light-mode, no-viewport-height-in-app-shell-pages).

#### Scenario: el botón está junto al selector de colecciones y llama a onRefresh

- **GIVEN** `SourcesFilterBar` con `onRefresh` mockeado
- **WHEN** se lee el orden del grupo izquierdo y se hace clic en `Actualizar fuentes`
- **THEN** el botón es el control siguiente al selector `Colecciones`, «Nueva fuente» no está en ese grupo, y `onRefresh` se llama una vez
- _Verificación vitest:_ `test_refresh_button_sits_right_after_the_collections_select_and_calls_onRefresh` — a crear (`apps/frontend/tests/unit/components/SourcesFilterBar.test.tsx`)

#### Scenario: el botón se deshabilita mientras refresca

- **GIVEN** `SourcesFilterBar` con `isRefreshing` verdadero
- **WHEN** se hace clic en `Actualizar fuentes`
- **THEN** el botón está deshabilitado, muestra el indicador de progreso y `onRefresh` no se llama
- _Verificación vitest:_ `test_refresh_button_is_disabled_with_a_spinner_while_refreshing` — a crear (mismo archivo)

#### Scenario: la página invalida solo las fuentes

- **GIVEN** la página con un `QueryClient` real y consultas de fuentes, colecciones y formatos en caché
- **WHEN** se hace clic en `Actualizar fuentes`
- **THEN** solo las consultas con prefijo `["sources"]` quedan invalidadas
- _Verificación vitest:_ `test_refresh_invalidates_only_the_sources_queries` — a crear (`apps/frontend/tests/unit/app/sources-page.test.tsx`)

#### Scenario: el refresco conserva filtros, página y selección

- **GIVEN** la página con un filtro de Estado, la página 2 y dos colecciones seleccionadas
- **WHEN** se hace clic en `Actualizar fuentes` y la recarga termina
- **THEN** el filtro, la página y la selección son los mismos
- _Verificación vitest:_ `test_refresh_preserves_filters_page_and_selection` — a crear (mismo archivo)
