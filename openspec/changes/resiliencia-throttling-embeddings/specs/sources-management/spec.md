# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`. Carril **Medio**. Fuente: brief resuelto, punto 3,
y adenda del orquestador (motivo de fallo en la tabla real).

**Deriva previa que este delta absorbe.** El requirement `failed-source-shows-reason-and-correlation-id`
del spec principal (`:889`) es la versión original, de 2 escenarios. El `MODIFIED` de
`openspec/changes/archive/ingest-nul-sanitization-and-worker-logging/specs/sources-management/spec.md`
(que agregaba `persistence_failed`/`storage_failed`) **nunca se mergeó**, y los códigos
`timeout_failed`, `orphaned`, `drive_fetch_failed` y `drive_too_large` no figuran normativamente en
ningún spec. El bloque de abajo consolida el conjunto cerrado real (`api/routers/sources.py:351-445`)
y re-adjunta los escenarios de aquel delta, con las citas de test corregidas a nombres que
resuelven. Si se copiara solo el bloque principal, el archivado perdería esos escenarios.

**Segundo hallazgo (adenda).** La página `/sources` renderiza `SourceTableRow`, que no muestra
motivo ni código: solo el `SourceRow` legado (`SourceList.tsx:264-286`) los muestra, y la página lo
reemplaza. El requirement no se cumple hoy en la tabla real. `SourceSummary` ya trae `id` y
`failure_code` (`types/api.ts:759-765`), así que no hace falta cambiar el contrato.

## MODIFIED Requirements

### Requirement: failed-source-shows-reason-and-correlation-id

A source row in status `failed` MUST show a failure reason drawn from a closed, predefined set of
user-facing messages, plus a correlation identifier the user can reference when asking for help —
in **every** surface that lists sources, the `/sources` table included (see
`fila-fallida-de-la-tabla-expone-motivo-y-codigo`). The row MUST NOT display an exception string, an
HTTP-like status code, a file path, or any other server-internal detail. A failure that does not
match any known reason MUST degrade to a generic message rather than showing nothing or raw data.
The correlation identifier is the source `id` (first 8 characters shown, full value available).

The closed set, produced by `_failure_code()` in `api/routers/sources.py` and consumed by
`FAILURE_REASON_COPY` in `apps/frontend/components/molecules/SourceList.tsx`, MUST be:
`parse_failed`, `persistence_failed`, `storage_failed`, `timeout_failed`, `orphaned`,
`drive_fetch_failed`, `drive_too_large`, `no_text_extracted`, `enqueue_failed`,
`invalid_job_payload`, `embedding_throttled`, plus the fallback `unknown`. Both halves of each pair
MUST change together; a code on only one side is not complete. The `SourceSummary` schema
description (OpenAPI) and the `SourceSummary` comment in `apps/frontend/types/api.ts` MUST list the
same set.

Rules per class that the copy MUST honour:

1. `persistence_failed` — failure **after a successful parse** other than embedding saturation. Its
   copy MAY assert the file was read and MAY instruct a re-upload with «Sobrescribir».
2. `storage_failed` — any `StorageError` while retrieving the raw object. Its copy MUST NOT claim the
   file was read and MUST NOT instruct a re-upload. The worker MUST distinguish it **by exception
   type**, in an `except StorageError` branch above the generic one.
3. `embedding_throttled` — the embeddings provider stayed saturated after the automatic retries
   (`ingestion-pipeline` §saturacion-de-embeddings-reintenta-el-job-con-espera-creciente). Its copy,
   in voseo, MUST say the provider was saturated and that it was retried automatically, MUST NOT
   claim the file was read or saved, MUST NOT instruct «Sobrescribir» nor any action a Drive source
   cannot perform, and MUST name the correlation identifier as the path to reprocess it.

(Previously: el spec principal no enumeraba el conjunto; el delta no mergeado lo dejaba en seis
códigos; `embedding_throttled` no existía y la saturación caía en `persistence_failed`, cuya copia
manda a «Sobrescribir» — imposible para una fuente de Drive. La tabla real no mostraba motivo.)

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
- WHEN `_failure_code("failed", raw)` runs
- THEN it returns the matching code, `"unknown"` for the arbitrary text, and `None` for a non-failed status
- _Verificación pytest:_ `test_failure_code_classifies_the_closed_set` (existente, `tests/unit/test_list_sources_endpoint.py:579`, parametrización ampliada con `embedding_throttled`)

#### Scenario: a chunk-persistence failure shows its actionable copy

- GIVEN a source `failed` whose raw diagnostic came from a `persist_chunks` failure
- WHEN the backend classifies it and the row is rendered
- THEN `_failure_code()` returns `"persistence_failed"` and the row shows its mapped copy, not the generic one
- _Verificación pytest:_ `test_failure_code_classifies_persist_chunks_failure_as_dedicated_sentinel`, `test_post_parse_failure_still_classifies_as_persistence_failed`
- _Verificación vitest:_ `test_failure_reason_persistence_failed_is_actionable_not_generic`

#### Scenario: a storage-retrieval failure never claims the file was read

- GIVEN a source `failed` whose ingestion raised a `StorageError` from `get_object`
- WHEN the backend classifies it and the row is rendered
- THEN `_failure_code()` returns `"storage_failed"`, and the copy neither claims the file was read nor instructs «Sobrescribir»
- _Verificación pytest:_ `test_failing_get_object_never_classifies_as_persistence_failed`, `test_failing_get_object_writes_storage_prefix_and_never_parses`, `test_failure_code_classifies_storage_retrieval_failure_as_its_own_sentinel`
- _Verificación vitest:_ `test_failure_reason_storage_failed_does_not_claim_the_file_was_read`

#### Scenario: an embedding-saturation failure has its own code and a Drive-safe copy

- GIVEN a source `failed` whose diagnostic starts with `embedding_throttled: `
- WHEN the backend classifies it and the row is rendered
- THEN `_failure_code()` returns `"embedding_throttled"`, never `"persistence_failed"` nor `"unknown"`
- AND the copy mentions the automatic retry, does not contain «Sobrescribir», "Leímos" nor "subilo", and is not the generic message
- _Verificación pytest:_ `test_failure_code_classifies_embedding_throttling_as_its_own_sentinel` — a crear (`tests/unit/test_list_sources_endpoint.py`)
- _Verificación vitest:_ `test_failure_reason_embedding_throttled_never_sends_to_overwrite_or_claims_the_file_was_read` — a crear (`SourceList.test.tsx`)

#### Scenario: the published schema names every code

- GIVEN the closed set above
- WHEN `SourceSummary.model_json_schema()["description"]` is read
- THEN every code of the set appears in it
- _Verificación pytest:_ `test_source_summary_schema_description_names_every_failure_code` — a crear (`tests/unit/test_list_sources_endpoint.py`)

## ADDED Requirements

### Requirement: fila-fallida-de-la-tabla-expone-motivo-y-codigo

En la tabla de `/sources` (`SourceTableRow`), el chip de estado de una fila `failed` MUST ser un
disparador enfocable por teclado que abre un panel con el motivo del conjunto cerrado y el
identificador de correlación. El panel MUST abrirse con clic y con Enter/Espacio desde el foco (no
solo con hover), MUST cerrarse con Escape devolviendo el foco al disparador, y el disparador MUST
tener un nombre accesible que diga que muestra el motivo del fallo. El motivo MUST salir de la misma
función que usa `SourceRow` (`failureReasonFor`, exportada desde `SourceList.tsx`), sin duplicar el
mapa. MUST NOT agregarse columna: el disparador pertenece a la celda `Estado`
(§tabla-de-fuentes-una-columna-un-hecho no cambia). El panel MUST ser flotante (popover renderizado
en un portal fuera de la tabla), de modo que los contenedores con `overflow` de la tabla no lo
recorten y la fila no crezca al abrirlo; MUST cerrarse también con un clic fuera de él, y si la fila
se desmonta con el panel abierto (filtro, orden o paginación), el panel MUST desaparecer con ella.
Una fila que no es `failed` MUST seguir mostrando el chip como hoy, no interactivo. El cambio MUST
pasar los guards transversales (token-ledger, text-field, contraste, no-light-mode).

#### Scenario: el chip de una fila fallida abre motivo y código con teclado

- **GIVEN** una fila `failed` con `failure_code = "embedding_throttled"`
- **WHEN** se enfoca el chip con Tab y se presiona Enter
- **THEN** se ve la copia de `embedding_throttled` y `Código:` con los 8 primeros caracteres del `id`, el `id` completo está disponible, y el panel está fuera de la fila (portal)
- _Verificación vitest:_ `test_failed_row_status_chip_opens_reason_and_correlation_id_from_keyboard` — a crear (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`)

#### Scenario: el chip abre con clic y cierra con Escape

- **GIVEN** la misma fila
- **WHEN** se hace clic en el chip y luego se presiona Escape
- **THEN** el panel se abre, se cierra y el foco vuelve al chip
- _Verificación vitest:_ `test_failed_row_reason_panel_opens_on_click_and_closes_on_escape_returning_focus` — a crear

#### Scenario: el panel se cierra con un clic fuera y desaparece si la fila se desmonta

- **GIVEN** la misma fila con el panel abierto
- **WHEN** se hace clic fuera del panel, o la fila se desmonta con el panel abierto
- **THEN** el panel se cierra; tras el desmontaje no queda contenido flotante en el documento y nada reacciona a clics ni a Escape
- _Verificación vitest:_ `test_failed_row_reason_panel_closes_on_a_second_click_and_on_an_outside_click`, `test_failed_row_reason_popover_disappears_when_the_row_unmounts_while_open`

#### Scenario: el disparador tiene nombre accesible y el panel no filtra internos

- **GIVEN** una fila `failed` con código desconocido
- **WHEN** se abre el panel
- **THEN** el disparador tiene nombre accesible, el panel muestra la copia genérica y el DOM no contiene texto crudo de excepción
- _Verificación vitest:_ `test_failed_row_reason_trigger_has_accessible_name_and_never_shows_raw_text` — a crear

#### Scenario: una fila no fallida no tiene disparador

- **GIVEN** una fila `completed`
- **WHEN** se renderiza
- **THEN** el chip no es un botón ni abre panel, y la fila sigue teniendo las mismas celdas
- _Verificación vitest:_ `test_non_failed_row_status_chip_is_not_interactive` — a crear

#### Scenario: la tabla y la lista legada usan la misma copia

- **GIVEN** cada código del conjunto cerrado
- **WHEN** se renderiza el panel de la tabla
- **THEN** su texto es igual a `failureReasonFor(code)`
- _Verificación vitest:_ `test_table_reason_panel_uses_the_shared_failure_reason_copy` — a crear (`it.each` sobre el conjunto)
