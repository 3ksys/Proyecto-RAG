# Delta for drive-sync-event-log

Base: `openspec/specs/drive-sync-event-log/spec.md`.

**Dónde vive cada cosa.** Hoy ningún requirement de esta capability enumera las claves de payload
por código: la tabla vive sólo en el código (`application/services/drive_sync_events.py`,
`EVENT_PAYLOAD_KEYS`), y el spec se limita a exigir "claves declaradas por código"
(`retencion-sin-limite-...`, punto 1). Por eso:

- **ADDED** `todo-evento-de-archivo-guarda-el-nombre-que-el-archivo-tenia-al-emitirse`: la regla de
  escritura (19 códigos) y el costo de ancho que se acepta.
- **MODIFIED** `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo`: "archivo" pasa a ser el
  nombre, con el ID de Drive como dato secundario. Se copia entero.
- **ADDED** `la-pantalla-dice-cada-cuanto-corre-el-sincronizador`.

El contrato de cable (`file_name`, `sync_schedule`) vive en el delta de `api-endpoints`.

## ADDED Requirements

### Requirement: todo-evento-de-archivo-guarda-el-nombre-que-el-archivo-tenia-al-emitirse

Todo evento de archivo —los que se emiten con `file_id`— MUST guardar en su `payload` la clave
`file_name` con el nombre que el archivo tenía **en el momento de emitirse**. Son **19** de los 25
códigos:

| Familia | Códigos con `file_name` |
|---|---|
| Descubrimiento | `discovered_initial`, `discovered_feed`, `unattributed`, `tombstoned_skipped` |
| Despacho | `dispatched`, `skipped_same_hash`, `repoint_failed`, `name_collision` |
| Gobierno | `suspended`, `lifted`, `removed_in_drive`, `access_lost`, `undetermined`, `cut_deferred_in_flight` |
| Fallo terminal | `fetch_failed`, `export_unsupported`, `too_large` |
| Chunks | `chunks_archived`, `chunks_purged` |

Los seis restantes (`folder_listing`, `folder_active`, `folder_listing_failed`,
`folder_deferred_lock`, `budget_starved`, `cursor_held`) no tienen archivo y MUST NOT llevar la
clave. La declaración de claves por código MUST incluir `file_name` en los 19.

**De dónde sale el nombre**, en este orden:

1. el nombre de Drive del archivo, cuando el punto de emisión tiene el archivo de Drive de ese cambio;
2. si no lo tiene, el último segmento de la ruta relativa guardada en el estado del archivo (el
   nombre con que el motor lo vio por última vez);
3. si los dos son vacíos, la clave MUST omitirse. MUST NOT escribirse el `file_id` como nombre.

`dispatched` MUST guardar el nombre de Drive, no el nombre de visualización de la fuente (que puede
llevar la extensión de exportación o el sufijo de colisión); el nombre final de la fuente sigue en
`final_name` de `name_collision`.
(Previously: `dispatched` guardaba el nombre de visualización.)

**Sin migración.** El payload es JSON; las filas existentes no se reescriben (la tabla es
append-only por privilegio). El costo de ancho —un nombre por evento de archivo— es decisión del
usuario y queda aceptado.

#### Scenario: cada evento de archivo lleva el nombre del archivo

- **GIVEN** el motor llevado hasta el punto de emisión de cada uno de los 19 códigos, con un archivo llamado `acuerdo.docx`
- **WHEN** se emite el evento
- **THEN** su `payload.file_name` es `acuerdo.docx`
- _Verificación pytest:_ `test_every_file_event_carries_the_file_name_it_had_when_emitted` — **a crear** (parametrizado por código, `test_drive_sync_event_emission.py`)

#### Scenario: sin archivo de Drive a mano, el nombre sale del estado

- **GIVEN** un archivo cuyo estado tiene ruta `Confidencial/plan.pdf` y un fallo de Drive al pedirlo
- **WHEN** se emite `fetch_failed`
- **THEN** `payload.file_name` es `plan.pdf`
- **AND** con ruta vacía, el payload no tiene `file_name`
- _Verificación pytest:_ `test_a_file_event_without_the_drive_file_takes_the_name_from_the_state` — **a crear**

#### Scenario: la declaración de claves exige el nombre en los 19 códigos y en ningún otro

- **GIVEN** el módulo del vocabulario
- **WHEN** se leen las claves declaradas
- **THEN** los 19 códigos de archivo declaran `file_name` y los seis sin archivo no
- _Verificación pytest:_ `test_exactly_the_file_event_codes_declare_file_name` — **a crear**

#### Scenario: dispatched guarda el nombre de Drive y no el de la fuente

- **GIVEN** un Google Doc llamado `Informe` que se despacha como `Informe.docx`
- **WHEN** se emite `dispatched`
- **THEN** `payload.file_name` es `Informe`
- _Verificación pytest:_ `test_dispatched_records_the_drive_name_not_the_source_display_name` — **a crear**

### Requirement: la-pantalla-dice-cada-cuanto-corre-el-sincronizador

La pantalla MUST decir cada cuánto corre la sincronización automática, derivado de `sync_schedule`
de la respuesta y **nunca** de un número escrito en el frontend:

| `sync_schedule` | Texto |
|---|---|
| `enabled`, minutos equiespaciados (n ≥ 2) | "Corre cada {60/n} min (a los :05, :20, :35 y :50)" |
| `enabled`, un solo minuto | "Corre una vez por hora (a los :05)" |
| `enabled`, minutos no equiespaciados | "Corre a los :05, :20 y :50 de cada hora" |
| `enabled: false` | "La sincronización automática está apagada" |

Con lista vacía MUST NOT inventarse una frecuencia. El texto MUST verse **aunque el encabezado de
"Última corrida" esté oculto** (página no primera, filtro por archivo o bucket sin colección), y
sólo cuando hay una respuesta del endpoint: sin colección elegida no hay petición
(`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`), y no se afirma nada.

#### Scenario: la frecuencia se deriva de los minutos

- **GIVEN** la función pura que arma el texto
- **WHEN** recibe `{5,20,35,50}`, `{5}`, `{5,20,50}`, apagado y lista vacía
- **THEN** devuelve los cuatro textos de la tabla y nada para la lista vacía
- _Verificación vitest:_ `test_sync_schedule_text_derives_the_interval_from_the_minutes` — **a crear** (`tests/unit/lib/driveSyncSchedule.test.ts`; con `{0,30}` dice "cada 30 min": el 15 no está escrito)

#### Scenario: el texto se ve aunque el encabezado de última corrida esté oculto

- **GIVEN** la pantalla con un filtro por archivo puesto y `sync_schedule` encendido
- **WHEN** se renderiza
- **THEN** no está el encabezado "Última corrida" y sí el texto de la frecuencia
- _Verificación vitest:_ `test_drive_sync_log_shows_the_schedule_even_without_the_run_header` — **a crear** (`drive-sync-log-page.test.tsx`)

#### Scenario: con el sincronizador apagado lo dice

- **GIVEN** una respuesta con `sync_schedule.enabled: false`
- **WHEN** se renderiza la pantalla
- **THEN** se ve "La sincronización automática está apagada" y ningún "Corre cada"
- _Verificación vitest:_ `test_drive_sync_log_says_when_the_automatic_sync_is_off` — **a crear**

## MODIFIED Requirements

### Requirement: la-pantalla-es-una-sola-tabla-de-eventos-de-archivo

La pantalla de bitácora MUST ser **una sola tabla de eventos de archivo**, con un **encabezado de
"última corrida"** como contexto. El usuario pidió ver qué archivos se sincronizaron OK y cuáles
fallaron: pidió **archivos**, no corridas. El resumen de corrida es contexto, **MUST NOT** ser el
contenido de la tabla ni una segunda tabla de igual jerarquía.

La tabla MUST mostrar, por evento: momento, archivo, colección, código traducido a español,
severidad y mensaje cuando exista. La severidad MUST distinguirse por algo más que el color.

**"Archivo" es el nombre.** La celda MUST mostrar `file_name` del evento y el ID de Drive como
texto secundario visible; si `file_name` es `null`, MUST mostrar el ID como único texto; un evento
sin archivo muestra "—". El filtro de la columna MUST seguir siendo por ID de Drive. La línea de
payload de la columna Mensaje MUST NOT repetir `file_name`, que ya está en su columna.
(Previously: la celda mostraba sólo el `file_id`, y el nombre aparecía únicamente en la línea de
payload de los cuatro códigos que lo guardaban.)

Cuando un archivo falla y después se recupera, la tabla MUST mostrar **las dos filas**: es un log, no
una lista de problemas abiertos.

La pantalla MUST ser de **lectura pura**: **MUST NOT** tener mutaciones.

El contenido de mensaje, payload y nombre de archivo MUST renderizarse como texto por React;
**MUST NOT** usarse `dangerouslySetInnerHTML` en esta pantalla, porque incluye nombres de archivo de
Drive, que son entrada de un tercero.

#### Scenario: un archivo que falló y se recuperó muestra sus dos filas

- **GIVEN** un archivo con un evento de fallo y otro posterior de éxito
- **WHEN** se renderiza la tabla
- **THEN** existen las dos filas, la de fallo y la de éxito, en orden cronológico descendente
- _Verificación vitest:_ `test_drive_sync_log_shows_both_the_failure_and_the_recovery_rows` — **EXISTENTE**

#### Scenario: el encabezado de última corrida es contexto, no la tabla

- **GIVEN** una respuesta con eventos y con el resumen de la última corrida
- **WHEN** se renderiza la pantalla
- **THEN** existe exactamente **una** `table` y el resumen de corrida se renderiza fuera de ella
- _Verificación vitest:_ `test_drive_sync_log_renders_a_single_events_table_with_a_run_header` — **EXISTENTE**

#### Scenario: la severidad no se comunica sólo por color

- **GIVEN** eventos de severidad `info`, `warning` y `error`
- **WHEN** se renderiza la tabla
- **THEN** cada fila expone su severidad como texto accesible, no sólo como clase de color
- _Verificación vitest:_ `test_drive_sync_log_severity_is_readable_without_colour` — **EXISTENTE**

#### Scenario: la columna Archivo muestra el nombre y el ID como secundario

- **GIVEN** un evento con `file_name: "acuerdo.docx"` y `file_id: "drive-file-42"`, y otro con `file_name: null`
- **WHEN** se renderiza la tabla
- **THEN** la primera fila muestra `acuerdo.docx` y `drive-file-42` como secundario; la segunda, sólo su ID
- **AND** la línea de payload de la primera no contiene `file_name:`
- _Verificación vitest:_ `test_drive_sync_log_file_column_shows_the_name_with_the_drive_id_as_secondary` — **a crear**
- _Y verificación vitest:_ `test_drive_sync_log_renders_the_moment_in_utc_and_the_file_of_each_row` — **EXISTENTE**, sigue verde (su evento no trae nombre: cae al ID)

#### Scenario: el nombre de un tercero se renderiza como texto

- **GIVEN** un evento con `file_name` y `message` con markup
- **WHEN** se renderiza la tabla
- **THEN** los dos se ven como texto y la fila no contiene `img` ni `script`
- _Verificación vitest:_ `test_drive_sync_log_renders_third_party_text_as_text_not_as_markup` — **EXISTENTE, cambia**: el markup viaja en `file_name` del evento (celda Archivo) y en otra clave de payload, porque la línea de payload ya no muestra `file_name`
