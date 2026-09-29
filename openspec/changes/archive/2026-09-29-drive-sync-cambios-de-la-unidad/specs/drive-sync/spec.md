# Delta for drive-sync

Base: `openspec/specs/drive-sync/spec.md`.

`sincronizacion-incremental-por-cursor-de-corpus` (`:22`) dice que el cursor avanza sólo si la
corrida procesó su lote "sin error irrecuperable". No se modifica: un cambio que no es de archivo
**no es un error**, y lo que faltaba era decirlo. Se agrega un requirement.

- **ADDED** `un-cambio-que-no-es-de-archivo-no-aborta-la-corrida`.

## ADDED Requirements

### Requirement: un-cambio-que-no-es-de-archivo-no-aborta-la-corrida

Al drenar el feed, el motor MUST saltear todo cambio que no sea de un archivo con id: los de
`change_type != "file"` (cambios de la unidad compartida) **y** cualquier entrada con id vacío o en
blanco. Un cambio salteado MUST NOT llegar a `get_file` ni a la resolución de `removed`, MUST NOT
abortar la corrida y MUST NOT impedir que el cursor avance con el resto del lote. MUST quedar
registrado en el log a nivel INFO (`drive_sync_change_skipped`) con `change_type`, `removed` y el
corpus, sin datos del contenido.

`change_type` decide por sí solo: un cambio `drive` se saltea aunque traiga un id, porque el
contrato es el tipo y no el id que haya mapeado el adapter.

Motivo (incidente del 2026-09-29): un cambio de la unidad llegaba como archivo con id vacío, el
motor pedía `/files/`, Drive contestaba 400 y la corrida abortaba sin avanzar el cursor. El mismo
cambio volvía en cada tick y el despacho nunca corría: los archivos en `pending` quedaban ahí para
siempre. Tras el deploy, la primera corrida avanza el cursor más allá de ese cambio y despacha los
pendientes.

> **Límite residual declarado — no normativo.** Un cambio de archivo que falla con un error
> irrecuperable sigue abortando la corrida entera, así que un solo cambio envenenado traba toda la
> unidad. Aislar el error por cambio altera la semántica del cursor y es otro cambio (deuda en
> `openspec/changes/archive/2026-09-29-drive-sync-cambios-de-la-unidad/tasks.md`).

#### Scenario: un cambio de la unidad no aborta la corrida y el cursor avanza

- **GIVEN** una página con un cambio que no es de archivo (de la unidad, de la unidad removida, de
  archivo sin id o removido sin id) seguido de un archivo nuevo, y un Drive que contesta 400 a un
  id vacío
- **WHEN** corre el sync
- **THEN** la corrida termina sin error y el cursor avanza al token nuevo
- **AND** el archivo nuevo se drena
- **AND** ninguna llamada a Drive sale con un id vacío o en blanco
- _Verificación pytest:_ `test_a_shared_drive_change_does_not_abort_the_run_and_the_cursor_advances` — **EXISTENTE**

#### Scenario: el tipo de cambio decide solo

- **GIVEN** un cambio `change_type: "drive"` que trae un id no vacío
- **WHEN** corre el sync
- **THEN** ese id nunca se pide a Drive y el cursor avanza
- _Verificación pytest:_ `test_the_change_type_alone_decides_and_not_the_id_the_adapter_mapped` — **EXISTENTE**

#### Scenario: saltear un cambio es observable

- **GIVEN** un cambio de la unidad en el feed
- **WHEN** el motor lo saltea
- **THEN** queda una línea INFO `drive_sync_change_skipped` con `change_type=drive` y el `drive_id`
- _Verificación pytest:_ `test_a_skipped_shared_drive_change_is_logged_at_info_with_its_change_type` — **EXISTENTE**

#### Scenario: el incidente reproducido contra el adapter HTTP real

- **GIVEN** el adapter HTTP real detrás de un transporte que contesta el 400 real para `/files/`, y
  un feed con un cambio `changeType: "drive"` y un archivo nuevo
- **WHEN** corre el sync
- **THEN** ningún pedido va a `/files/`, la corrida termina y el cursor avanza
- _Verificación pytest:_ `test_a_shared_drive_change_through_the_real_adapter_never_requests_the_listing` — **EXISTENTE**
