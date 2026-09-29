# Delta for drive-connector

Base: `openspec/specs/drive-connector/spec.md`.

Grep de `changes.list`, `list_changes`, `DriveChange`, `advance_cursor`, `run FAILED` y `changeType`
en `openspec/specs/`: **cero** coincidencias. El feed se norma en prosa ("listar cambios desde un
token", `driveport-expone-listado-descarga-export-y-cambios`, `:49`) y nada dice que el feed trae
cambios que no son de archivo. Ese requirement sigue siendo cierto y no se toca; se agregan dos.

- **ADDED** `el-feed-de-cambios-distingue-cambios-de-archivo-de-cambios-de-la-unidad`.
- **ADDED** `ninguna-llamada-por-archivo-sale-con-un-id-vacio`.

## ADDED Requirements

### Requirement: el-feed-de-cambios-distingue-cambios-de-archivo-de-cambios-de-la-unidad

El adapter MUST pedir `changeType` en la selección de campos de `changes.list` y MUST llevarlo al
DTO del puerto (`DriveChange.change_type`), sin decidir nada con él: igual que `removed`, es una
señal cruda y la decisión es del motor. Según la API de Drive v3, `changeType` vale `file` o
`drive`; un cambio `drive` es sobre la **unidad compartida misma** (nombre, miembros,
configuración) y no trae `fileId` ni `file`.

Motivo (incidente del 2026-09-29): sin `changeType`, un cambio de la unidad llegaba al motor como
un cambio de archivo con id vacío, y desde las 13:50 todas las corridas del corpus fallaban.

#### Scenario: un cambio de la unidad llega marcado y sin archivo

- **GIVEN** una página de `changes.list` con un cambio `changeType: "drive"` sin `fileId` y dos
  cambios de archivo
- **WHEN** el adapter la lee
- **THEN** el `fields` pedido incluye `changeType`
- **AND** el cambio de la unidad llega con `change_type == "drive"`, id vacío y sin archivo
- **AND** los cambios de archivo llegan con `change_type == "file"` y su id
- _Verificación pytest:_ `test_drive_adapter_marks_a_shared_drive_change_and_requests_its_change_type` — **EXISTENTE**

### Requirement: ninguna-llamada-por-archivo-sale-con-un-id-vacio

Toda llamada del adapter a `/files/{id}` (metadatos, padres, descarga, export y la verificación de
accesibilidad) MUST rechazar un id vacío o en blanco con un error propio (`DriveInvalidFileId`)
**antes** de construir el pedido. Un id vacío convierte `/files/{id}` en `/files/`, el endpoint de
**listado**, y Drive contesta 400 ("Invalid field selection id") porque la selección de campos de
un archivo no vale ahí.

Es defensa en profundidad: el motor ya no pide un id vacío
(`drive-sync §un-cambio-que-no-es-de-archivo-no-aborta-la-corrida`), pero si otro llamador lo
hiciera, el error dice qué pasó en vez de un 400 genérico de Drive.

#### Scenario: un id vacío o en blanco no hace ningún pedido

- **GIVEN** un doble HTTP que contesta el 400 real de Drive para `/files/`
- **WHEN** se llama `get_file`, `get_parents`, `download` o `export` con `""` o `"  "`
- **THEN** se levanta `DriveInvalidFileId`
- **AND** no sale ningún pedido HTTP
- _Verificación pytest:_ `test_drive_adapter_refuses_a_blank_file_id_without_any_request` — **EXISTENTE**
