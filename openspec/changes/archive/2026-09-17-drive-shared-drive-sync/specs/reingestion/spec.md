# Delta for reingestion

Base: `openspec/specs/reingestion/spec.md`. Verificado antes de escribir: el requirement
`overwrite-es-primer-disparador-de-produccion` (`:129`) afirma que la sobrescritura es el **primer**
camino de producción que reutiliza un `source_id` — un hecho histórico que este ciclo **no vuelve
falso**. No se modifica. Lo que falta es normar el **segundo** disparador, que es nuevo.

## ADDED Requirements

### Requirement: el-sync-de-drive-es-el-segundo-disparador-de-reingesta

Cuando el motor de `drive-sync` detecta un cambio real de contenido (hash distinto, per D7), MUST
reutilizar el `source_id` existente de esa fuente y encolar la reingesta por el mismo camino que ya
define `reingesta-soft-deletes-chunks-viejos`: los chunks viejos MUST quedar soft-deleteados, los
nuevos MUST insertarse activos y la versión de la fuente MUST incrementarse. MUST NOT crearse una
fuente nueva por cada versión de un mismo archivo de Drive.

La correspondencia archivo-de-Drive ↔ fuente MUST resolverse por la **identidad de archivo**
(`file_id`), no por el nombre: renombrar el archivo en Drive MUST actualizar la fuente existente, no
crear otra.

`no-delete-fisico-en-reingesta` MUST seguir valiendo en este camino: la reingesta disparada por el
sync MUST NOT borrar físicamente ningún chunk ni purgar la copia cruda anterior.

#### Scenario: un cambio de contenido en Drive reingesta sobre el mismo source_id

- **GIVEN** una fuente de Drive con 5 chunks activos y `source_id = S`
- **WHEN** el archivo cambia de contenido y corre el sync
- **THEN** los 5 chunks viejos quedan con `deleted_at` no nulo y se insertan chunks nuevos activos
- **AND** la fuente sigue siendo `S` y su versión se incrementó
- _Verificación pytest:_ `test_drive_sync_content_change_reingests_the_same_source_id` — **a crear**

#### Scenario: renombrar el archivo en Drive no crea una fuente nueva

- **GIVEN** una fuente de Drive ya ingerida
- **WHEN** el archivo se renombra en Drive y corre el sync
- **THEN** la cantidad de fuentes de la collection no cambia
- **AND** el nombre de la fuente existente se actualiza
- _Verificación pytest:_ `test_drive_rename_updates_the_existing_source_instead_of_creating_one` — **a crear**

#### Scenario: la reingesta por sync no borra físicamente nada

- **GIVEN** una fuente de Drive reingerida por el sync
- **WHEN** se cuentan las filas de chunks de esa fuente
- **THEN** las viejas siguen presentes con `deleted_at` no nulo
- **AND** la copia cruda anterior sigue en storage
- _Verificación pytest:_ `test_drive_sync_reingestion_performs_no_physical_delete` — **a crear**
