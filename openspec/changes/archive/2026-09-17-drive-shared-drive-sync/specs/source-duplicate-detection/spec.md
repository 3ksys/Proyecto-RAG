# Delta for source-duplicate-detection

Base: `openspec/specs/source-duplicate-detection/spec.md`. Verificado antes de escribir:
`politica-de-resolucion-por-tipo` (`:43-57`) manda que la detección **corra para los 5
`source_type`**, incluido `google_drive`, y que para todo lo que no sea `manual` + multipart la única
resolución ofrecida sea el **sufijo de versión**.

**Esto NO es una contradicción con el spec vigente**: la resolución por sufijo que este delta norma
para el sync **ya es la mandada** por esa política. Lo que falta es otra cosa: la política describe
el camino HTTP, donde el conflicto viaja como 409 y la solicitud vuelve confirmando el sufijo. El
motor de sync no es un caller HTTP y no tiene con quién hacer ese viaje de ida y vuelta. El delta
cubre ese **hueco de cobertura** —qué hace un creador de fuentes no-HTTP— sin cambiar la política.

Los requirements existentes no se modifican: siguen valiendo tal cual para los caminos HTTP.

## ADDED Requirements

### Requirement: el-sync-resuelve-colisiones-sin-confirmacion-humana

Una fuente creada por el motor de `drive-sync` MUST identificarse por su **identidad de archivo de
Drive** (`file_id`), no por su nombre. Si ya existe una fuente con ese `file_id` en la collection, el
motor MUST tratarla como la misma fuente (ver `reingestion`) y MUST NOT disparar el flujo de
duplicado por nombre.

Si el nombre colisiona con una fuente **distinta** (otro `file_id`, o una fuente manual), el motor
MUST aplicar el **sufijo de versión** —la misma resolución que la política vigente ya manda para los
tipos no-manual— **sin el viaje de confirmación** que usa el camino HTTP: el sync es asíncrono y no
tiene interlocutor que pueda confirmar. Una colisión MUST NOT abortar la corrida completa ni dejar el
archivo sin ingerir.

El motor MUST NOT ofrecer ni ejecutar sobrescritura en ningún caso: sobrescribir una fuente manual
con contenido de Drive destruiría contenido que el usuario subió a mano.

#### Scenario: un archivo ya conocido no dispara el flujo de duplicado por nombre

- **GIVEN** una fuente de Drive con `file_id = F` ya ingerida
- **WHEN** el sync procesa un cambio del mismo archivo `F`
- **THEN** actualiza esa fuente y no evalúa colisión por nombre
- _Verificación pytest:_ `test_sync_matches_by_file_id_and_skips_name_duplicate_detection` — **a crear**

#### Scenario: una colisión de nombre se resuelve con sufijo, sin confirmación

- **GIVEN** una fuente manual llamada `Informe.pdf` en la collection
- **WHEN** el sync ingiere un archivo de Drive distinto también llamado `Informe.pdf`
- **THEN** crea la fuente con el nombre sufijado y la ingiere
- **AND** la corrida termina sin error y sin esperar confirmación
- _Verificación pytest:_ `test_sync_name_collision_resolves_by_suffix_without_confirmation` — **a crear**

#### Scenario: el sync nunca sobrescribe una fuente manual

- **GIVEN** una fuente manual con chunks activos y un archivo de Drive homónimo
- **WHEN** corre el sync
- **THEN** la fuente manual conserva sus chunks y su copia cruda
- **AND** no se invocó ningún camino de sobrescritura
- _Verificación pytest:_ `test_sync_never_overwrites_a_manual_source` — **a crear**
