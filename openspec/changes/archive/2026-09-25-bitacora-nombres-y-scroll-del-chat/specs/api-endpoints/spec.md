# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`.

**Por qué ADDED y no MODIFIED de `get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset`
(`:2135`).** Ese requirement no enumera los campos de la respuesta —norma autorización, keyset,
cursor, techo, filtro y "sin total"— y nada de eso cambia. Los dos campos nuevos son comportamiento
agregado sobre la misma ruta, así que van como requirements propios que la nombran; copiar el bloque
entero (~125 líneas) sólo para sumar dos campos arriesga perder escenarios al archivar.
Grep hecho sobre `openspec/specs/`: ningún otro spec norma la forma de esta respuesta
(`drive-sync-event-log` norma la pantalla; su delta está en este mismo cambio).

## ADDED Requirements

### Requirement: la-bitacora-publica-el-nombre-de-cada-archivo

Cada evento de `GET /collections/{collection_id}/drive-sync-events` MUST llevar un campo
`file_name: string | null`, resuelto con esta precedencia:

1. `payload.file_name` del evento (el nombre **al momento del evento**);
2. si el evento no lo trae, el último segmento de `relative_path` del estado de ese archivo en la
   org (el nombre **actual**; sólo alcanza a eventos escritos antes de este cambio). Si hay más de
   una fila de estado para el mismo `file_id`, MUST usarse la de `last_seen_at` más reciente;
3. si no hay estado, o su ruta es vacía, o el evento no tiene `file_id`: `null`.

La búsqueda del estado MUST ser **una sola consulta por página**, en la misma transacción y bajo el
mismo tenant que el listado, y MUST pedir sólo los `file_id` cuyos eventos no traen nombre; con
todos los nombres presentes MUST NOT ejecutarse. El filtro por archivo MUST seguir siendo por
`file_id`. El `payload` MUST publicarse sin cambios.

#### Scenario: el nombre del evento gana sobre el del estado

- **GIVEN** un archivo renombrado de `viejo.docx` a `nuevo.docx`, con un evento que guardó `viejo.docx` y estado con ruta `Carpeta/nuevo.docx`
- **WHEN** se pide la bitácora
- **THEN** ese evento trae `file_name: "viejo.docx"`
- _Verificación pytest:_ `test_the_event_name_wins_over_the_current_state_name` — **a crear** (integración)

#### Scenario: un evento viejo sin nombre toma el nombre actual del estado

- **GIVEN** un evento sin `payload.file_name` y estado con ruta `Carpeta/Sub/plan.pdf`
- **WHEN** se pide la bitácora
- **THEN** el evento trae `file_name: "plan.pdf"`
- **AND** un evento sin estado, o con ruta vacía, trae `file_name: null`
- _Verificación pytest:_ `test_an_old_event_without_a_name_falls_back_to_the_state_name_or_null` — **a crear** (integración)

#### Scenario: la búsqueda del estado es una consulta por página y respeta la org

- **GIVEN** una página con tres eventos sin nombre de dos archivos, y otra org con estado para los mismos `file_id`
- **WHEN** se pide la página
- **THEN** se ejecuta exactamente una consulta de estado, y ningún nombre sale de la otra org
- **AND** con una página donde todos traen nombre, no se ejecuta ninguna
- _Verificación pytest:_ `test_state_names_are_read_in_one_query_per_page_within_the_org` — **a crear** (integración)

#### Scenario: la precedencia es una función pura

- **GIVEN** la función que resuelve el nombre
- **WHEN** recibe nombre de payload y ruta; sólo ruta; ruta vacía; nada; y payload con nombre vacío
- **THEN** devuelve el del payload; el último segmento; `null`; `null`; y cae a la ruta
- _Verificación pytest:_ `test_event_file_name_precedence_is_payload_then_state_then_null` — **a crear** (unidad; mutación exigida: invertir el orden y quitar el caso vacío)

### Requirement: la-bitacora-publica-la-frecuencia-del-sincronizador

La respuesta de `GET /collections/{collection_id}/drive-sync-events` MUST llevar
`sync_schedule: {enabled: bool, minutes_past_hour: int[]}`:

- `minutes_past_hour` MUST salir de **la misma constante** con la que se registra el cron de
  sincronización de Drive, ordenada ascendente. La constante MUST vivir en un módulo puro de
  `application/`; la API MUST NOT importar la configuración del worker.
- `enabled` MUST ser verdadero **sólo** si se cumplen las dos condiciones con que el cron hace
  trabajo: `drive_sync_enabled` y un `drive_sync_database_url` no vacío.

La respuesta sigue sin total ni estimado.

#### Scenario: el cron y la respuesta leen la misma constante

- **GIVEN** la constante de minutos y la configuración del worker
- **WHEN** se compara el cron de `run_drive_sync` con la constante
- **THEN** sus minutos son exactamente los de la constante
- _Verificación pytest:_ `test_the_drive_sync_cron_runs_on_the_published_schedule` — **a crear** (`test_drive_sync_worker.py`)
- _Y verificación pytest:_ `test_worker_settings_registers_the_drive_sync_cron` — **EXISTENTE**, sin cambios

#### Scenario: enabled exige las dos condiciones

- **GIVEN** las cuatro combinaciones de `drive_sync_enabled` y DSN vacío o no
- **WHEN** se pide la bitácora
- **THEN** `enabled` es verdadero sólo con el flag encendido y el DSN no vacío
- _Verificación pytest:_ `test_sync_schedule_enabled_requires_the_flag_and_the_sweep_dsn` — **a crear** (mutación exigida: `and`→`or` y quitar cada condición)

#### Scenario: la respuesta publica los minutos ordenados

- **GIVEN** la constante vigente
- **WHEN** se pide la bitácora
- **THEN** `sync_schedule.minutes_past_hour` es `[5, 20, 35, 50]`
- _Verificación pytest:_ `test_drive_sync_events_response_carries_the_sync_schedule` — **a crear**
