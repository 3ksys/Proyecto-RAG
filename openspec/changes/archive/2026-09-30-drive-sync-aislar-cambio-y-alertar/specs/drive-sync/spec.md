# Delta for drive-sync

Base: `openspec/specs/drive-sync/spec.md`. Diseño autoritativo:
`openspec/changes/drive-sync-aislar-cambio-y-alertar/design.md` (D1–D6, matriz de aislamiento).

- **MODIFIED** `sincronizacion-incremental-por-cursor-de-corpus`: un cambio aislado no es un error
  irrecuperable de la corrida, y el cursor lo pasa.
- **MODIFIED** `un-cambio-que-no-es-de-archivo-no-aborta-la-corrida`: se retira el límite residual,
  que este cambio cierra.
- **ADDED** `un-cambio-de-archivo-que-falla-se-aisla-sin-abortar-la-corrida`.
- **ADDED** `la-corrida-de-corpus-avisa-desde-la-segunda-falla-seguida`.
- **ADDED** `la-corrida-de-corpus-avisa-cuando-el-cursor-queda-retenido` (corrección RESILIENCE-001).

## MODIFIED Requirements

### Requirement: sincronizacion-incremental-por-cursor-de-corpus

La detección de cambios MUST ser incremental sobre un **cursor persistido por corpus** (una unidad
compartida es un corpus), nunca un re-listado completo de la carpeta en cada corrida — con la única
excepción de la **sincronización inicial de una carpeta recién vinculada**, normada más abajo. El motor MUST
escribirse contra una abstracción de corpus — "dame los identificadores de archivo que cambiaron
desde este cursor" — y MUST NOT acoplarse a que el corpus sea siempre una unidad compartida (D3).

El cursor MUST avanzar **sólo** cuando la corrida procesó su lote sin error irrecuperable; ante un
fallo, el cursor MUST quedar en su valor anterior para que la corrida siguiente reprocese. Sin
cursor previo, el motor MUST tomar el token de arranque y comenzar desde "ahora", sin reprocesar
histórico.

**Un cambio aislado no es un error irrecuperable de la corrida.** Un cambio de archivo que
`un-cambio-de-archivo-que-falla-se-aisla-sin-abortar-la-corrida` aísla MUST contar como drenado, y el
cursor MUST avanzar pasándolo: ese cambio no vuelve hasta el próximo cambio del archivo en Drive. Un
cambio **retenido** por esa misma matriz MUST impedir que el cursor avance, igual que un veredicto
indeterminado. Siguen siendo irrecuperables, y MUST dejar el cursor en su valor anterior: la falla al
leer una página del feed, `DriveCredentialError`, y toda excepción que no sea un error de Drive.

Cada corrida MUST respetar un **techo configurable**, y el techo acota el **despacho**, no la
lectura del feed. La distinción es normativa y va acá — no sólo en `tasks.md`, que no es
normativo — porque el spec original decía "techo de ítems procesados" y eso describe algo que el
código no hace:

- El **despacho** a la cola de ingesta MUST acotarse a `max(0, TECHO − profundidad_de_cola_actual)`
  con `DRIVE_SYNC_MAX_IN_FLIGHT` (`sync_drive_corpus.py`, `_dispatch`). El techo es sobre la
  **profundidad de cola en vuelo**, no sobre lo despachado por corrida: un techo por corrida no
  acota nada si las corridas se apilan — con `max_jobs = 1` el tick siguiente agrega sobre una cola
  que no drenó, y R5 vuelve por la puerta de atrás.
- El **drenado del feed** (`_drain`) MUST NOT acotarse por techo: recorre las páginas de la corrida
  hasta el final y escribe intención. Acotarlo exigiría un cursor parcial, y el cursor avanza
  **sólo al final** justamente para que un fallo a mitad no salte cambios. Lo que queda para la
  corrida siguiente es el **despacho** de lo ya drenado, no la lectura.

El cursor MUST reflejar exactamente lo **drenado** (R4, R5).
(Previously: todo error que escapaba del procesamiento de un cambio era irrecuperable para la
corrida entera; no existía la categoría de cambio aislado.)

> **Límite residual declarado (C-8), del ledger del review — no normativo.** El reparto del techo
> entre corpus **no elimina la asimetría del orden fijo**: el primer corpus se lleva la porción
> mayor. Es degradación proporcional, no inanición. Registrado en
> `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/reviews/ledger.md`.

#### Scenario: la segunda corrida no vuelve a ver lo ya procesado

- **GIVEN** una corrida que procesó un archivo y avanzó el cursor
- **WHEN** corre de nuevo sin que haya cambios en Drive
- **THEN** no procesa ningún archivo
- _Verificación pytest:_ `test_drive_sync_second_run_processes_nothing_when_no_changes` — **EXISTENTE**

#### Scenario: un fallo no avanza el cursor

- **GIVEN** una corrida cuyo procesamiento falla con un error irrecuperable (una página del feed que falla)
- **WHEN** termina la corrida
- **THEN** el cursor persistido es idéntico al previo
- **AND** la corrida siguiente vuelve a ver ese cambio
- _Verificación pytest:_ `test_drive_sync_failed_run_does_not_advance_the_cursor` — **EXISTENTE**

#### Scenario: un cambio aislado no retiene el cursor

- **GIVEN** un archivo no rastreado cuyo pedido propio a Drive falla con un error permanente
- **WHEN** corre el sync
- **THEN** la corrida termina `ok` y el cursor avanza al token nuevo
- _Verificación pytest:_ `test_untracked_own_fetch_failure_is_isolated_and_the_cursor_advances` — **a crear** (`test_drive_sync_change_isolation.py`)

#### Scenario: el techo por corrida acota el lote

- **GIVEN** un feed con más cambios que el techo configurado
- **WHEN** corre el sync
- **THEN** procesa exactamente el techo y deja el resto pendiente
- _Verificación pytest:_ `test_drive_sync_run_respects_the_configured_item_ceiling` — **EXISTENTE**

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

El cambio **de archivo** que falla lo norma `un-cambio-de-archivo-que-falla-se-aisla-sin-abortar-la-corrida`.
(Previously: un límite residual declarado decía que un cambio de archivo con error irrecuperable
seguía abortando la corrida entera; este cambio lo cierra y el bloque se retira.)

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

## ADDED Requirements

### Requirement: un-cambio-de-archivo-que-falla-se-aisla-sin-abortar-la-corrida

Al drenar el feed, un error de Drive en **uno** de sus cambios MUST NOT abortar la corrida ni impedir
el despacho. El motor MUST clasificar **sólo errores de Drive**, y sólo en las dos llamadas a Drive que
pueden fallar por cambio: el **pedido del propio archivo** (etapa `fetch`) y la **resolución de su
carpeta** (etapa `attribution`). Cualquier otra excepción —repositorio, bitácora, corte de chunks—
MUST seguir abortando la corrida.

| Etapa | Error | Rastreado, vivo | Rastreado, tombstone | No rastreado |
|---|---|---|---|---|
| `fetch` | `DriveCredentialError` | falla la corrida | falla la corrida | falla la corrida |
| `fetch` | otro error de Drive | veredicto de baja vigente (404 corta, 403 `access_lost`, resto indeterminado + retención) | se ignora | `DriveUnavailable` → retención; resto → **aislar** |
| `attribution` | `DriveCredentialError` | falla la corrida | falla la corrida | falla la corrida |
| `attribution` | otro error de Drive | `undetermined` + retención | `tombstoned_skipped` | `DriveUnavailable` → retención; resto → **aislar** |

- **Retener** MUST impedir que el cursor avance y MUST dejar un WARNING `drive_sync_change_deferred`.
- **Aislar** MUST emitir un evento `change_isolated` (ver `drive-sync-event-log`), MUST dejar un ERROR
  `drive_sync_change_isolated` con el error completo —sólo en el log— y MUST contarse en la corrida; el
  cursor avanza.
- Un archivo rastreado cuya carpeta no se pudo resolver **MUST NOT** cortarse: un 404 sobre un
  **padre** no dice que el archivo desapareció.
- La resolución de carpeta que sigue a una señal `removed` con respuesta 200 MUST pasar por la misma
  clasificación.
- **Asimetría declarada:** el veredicto de baja propio de la señal `removed` no cambia; ahí
  `DriveCredentialError` sigue siendo indeterminado.
- La fila de resumen de una corrida `ok` MUST registrar en `skipped` la cantidad de cambios aislados.
  Una corrida `failed` registra `0`: es semántica declarada, igual que `drained`.

> **Límite residual declarado — no normativo (corrección RESILIENCE-001).** Una retención
> indefinida del cursor —atribución permanente fallida de un archivo rastreado, `DriveUnavailable`
> persistente sobre uno no rastreado, `DriveError` pelado en el pedido propio de un rastreado que va
> a `_hold_undetermined`— registra corridas `ok` y no dispara la alerta de fallas seguidas. Desde esta
> corrección **SÍ alerta**: a las **4** corridas `ok` retenidas (`CURSOR_HELD_ALERT_RUNS`) la entrada
> de `run_health` queda en `held_alerting` y el worker emite `drive_sync_cursor_held_too_long`
> (`la-corrida-de-corpus-avisa-cuando-el-cursor-queda-retenido`).
>
> **Deuda preexistente, declarada y NO resuelta acá:** mientras el cursor está retenido, cada corrida
> relee la ventana y vuelve a marcar `pending` los archivos rastreados en el orden del feed
> (`_route_tracked_file`, `last_seen_at = now()`), y el despacho `ORDER BY last_seen_at LIMIT budget`
> puede dejar sin turno a los archivos posteriores del feed durante toda la retención. Este cambio
> hace visible la retención; no cambia ese mecanismo.

#### Scenario: un fallo de la resolución de carpeta aísla al archivo no rastreado con su nombre

- **GIVEN** un archivo no rastreado cuya carpeta padre devuelve un error permanente
- **WHEN** corre el sync
- **THEN** se emite un `change_isolated` con `stage=attribution` y el nombre del archivo, y el cursor avanza
- _Verificación pytest:_ `test_untracked_attribution_failure_is_isolated_with_its_file_name` — **a crear**

#### Scenario: un error transitorio retiene el cursor sin aislar

- **GIVEN** un archivo no rastreado cuyo pedido devuelve `DriveUnavailable`
- **WHEN** corre el sync
- **THEN** no hay `change_isolated` y el cursor no avanza
- _Verificación pytest:_ `test_untracked_unavailable_holds_the_cursor_without_isolating` — **a crear**

#### Scenario: un archivo rastreado que da 404 pasa por el veredicto de baja

- **GIVEN** un archivo rastreado vivo cuyo pedido propio devuelve 404
- **WHEN** corre el sync
- **THEN** se resuelve por el veredicto de baja vigente, con `removed_in_drive`
- _Verificación pytest:_ `test_tracked_own_fetch_not_found_goes_through_the_removal_verdict` — **a crear**

#### Scenario: un archivo rastreado que da 403 queda en acceso perdido

- **GIVEN** un archivo rastreado vivo cuyo pedido propio devuelve 403
- **WHEN** corre el sync
- **THEN** se registra `access_lost` y no se corta nada
- _Verificación pytest:_ `test_tracked_own_fetch_access_denied_records_access_lost` — **a crear**

#### Scenario: un 404 del padre de un archivo rastreado nunca lo corta

- **GIVEN** un archivo rastreado vivo cuya carpeta padre devuelve 404
- **WHEN** corre el sync
- **THEN** se emite `undetermined`, el cursor queda retenido y sus chunks siguen consultables
- _Verificación pytest:_ `test_tracked_attribution_parent_not_found_is_undetermined_and_never_cuts` — **a crear** (mutación exigida)

#### Scenario: un tombstone cuya carpeta falla emite tombstoned_skipped

- **GIVEN** un archivo en tombstone cuya resolución de carpeta falla
- **WHEN** corre el sync
- **THEN** se emite `tombstoned_skipped`
- _Verificación pytest:_ `test_tombstoned_attribution_failure_emits_tombstoned_skipped` — **a crear**

#### Scenario: una credencial inválida sigue fallando la corrida en las dos etapas

- **GIVEN** `DriveCredentialError` en el pedido propio y, por separado, en la resolución de carpeta
- **WHEN** corre el sync
- **THEN** la corrida falla y el cursor no avanza
- _Verificación pytest:_ `test_credential_error_in_either_stage_still_fails_the_run` — **a crear** (parametrizado)

#### Scenario: una excepción que no es de Drive sigue abortando el drenado

- **GIVEN** un cambio cuyo procesamiento levanta una excepción del repositorio
- **WHEN** corre el sync
- **THEN** la corrida falla, sin aislar nada
- _Verificación pytest:_ `test_a_non_drive_error_in_a_change_still_aborts_the_drain` — **a crear** (mutación exigida: ampliar el `except`)

#### Scenario: la reatribución tras una señal removed que falla es indeterminada

- **GIVEN** una señal `removed` cuyo archivo contesta 200 y cuya carpeta falla
- **WHEN** corre el sync
- **THEN** el archivo queda `undetermined` y el cursor retenido
- _Verificación pytest:_ `test_removed_signal_reattribution_failure_is_undetermined` — **a crear**

#### Scenario: los cambios aislados no bloquean el despacho

- **GIVEN** un cambio aislado y un archivo pendiente de despacho en la misma corrida
- **WHEN** corre el sync
- **THEN** el pendiente se despacha
- _Verificación pytest:_ `test_isolated_changes_do_not_block_dispatch` — **a crear**

#### Scenario: el conteo de aislados es por corrida y llega a la fila de resumen

- **GIVEN** una corrida con un cambio aislado y otra sin ninguno
- **WHEN** terminan
- **THEN** la primera reporta 1, la segunda 0, y la fila `ok` guarda ese valor en `skipped`
- _Verificación pytest:_ `test_isolated_count_resets_per_run` — **a crear**
- _Verificación pytest:_ `test_a_successful_corpus_run_records_isolated_changes_as_skipped` — **a crear** (`test_drive_sync_worker.py`)

### Requirement: la-corrida-de-corpus-avisa-desde-la-segunda-falla-seguida

Después de **cada** corrida de corpus `failed`, el worker MUST leer la racha de fallas de ese corpus y,
si llega al umbral compartido (**2**, la misma constante que usa `alerting` en `api-endpoints`), MUST
emitir un ERROR `drive_sync_consecutive_failures` con `org_id`, `drive_id`, `consecutive_failures`,
`failing_since` y `last_error_code`.

- La racha MUST ser la cantidad de corridas de corpus `failed` posteriores a la última `ok`; las
  `skipped_locked` y `deferred` MUST NOT contar ni reiniciarla.
- MUST NOT emitirse tras una corrida `ok`, `skipped_locked` o cancelada, y MUST NOT leerse tras una
  `skipped_locked` o cancelada. Tras una `ok` la misma lectura SÍ corre, para el cursor retenido
  (`la-corrida-de-corpus-avisa-cuando-el-cursor-queda-retenido`), pero la racha no se emite.
- Una falla al leer la racha MUST quedar en el log con su traza y MUST NOT abortar el tick.
- Con la bitácora deshabilitada no hay racha que leer, y MUST NOT emitirse nada.

> **Divergencia declarada con PRD §7.3.** No existe canal externo de alerta (PagerDuty, Mattermost):
> la línea de log es el enganche del operador. Diferido, no resuelto.

#### Scenario: la segunda falla seguida emite el ERROR

- **GIVEN** una corrida de corpus `failed` previa y una segunda que falla
- **WHEN** el worker registra la segunda
- **THEN** hay exactamente un ERROR `drive_sync_consecutive_failures` con `consecutive_failures=2`
- _Verificación pytest:_ `test_consecutive_failures_log_fires_from_the_second_failed_run` — **a crear**

#### Scenario: la primera falla no avisa

- **GIVEN** un corpus sin fallas previas
- **WHEN** una corrida falla
- **THEN** no se emite `drive_sync_consecutive_failures`
- _Verificación pytest:_ `test_consecutive_failures_log_stays_quiet_on_the_first_failure` — **a crear** (borde)

#### Scenario: la racha no se lee con lock tomado ni tras una cancelación

- **GIVEN** una corrida `skipped_locked` y otra cancelada
- **WHEN** el worker las registra
- **THEN** la racha no se lee
- _Verificación pytest:_ `test_the_streak_is_never_read_after_a_skipped_locked_or_cancelled_run` — **renombrado** (corrección RESILIENCE-001; el nombre anterior, sin backticks a propósito porque está RETIRADO, era test_the_streak_is_never_read_after_an_ok_or_skipped_locked_run; su caso `ok` dejó de ser verdad)

#### Scenario: tras una corrida ok la racha no se emite

- **GIVEN** una corrida `ok` cuya lectura de salud devuelve una racha de 5
- **WHEN** el worker la registra
- **THEN** la salud se lee una vez y no hay `drive_sync_consecutive_failures`
- _Verificación pytest:_ `test_consecutive_failures_log_never_fires_after_an_ok_run` — **creado**

#### Scenario: una lectura de racha que falla no aborta el tick

- **GIVEN** una lectura de racha que levanta
- **WHEN** falla una corrida de corpus
- **THEN** el tick termina y la excepción queda en el log
- _Verificación pytest:_ `test_a_failing_streak_read_never_aborts_the_tick` — **a crear**

#### Scenario: el worker lee la misma racha que la API

- **GIVEN** corridas de corpus sembradas y el rol de barrido con el GUC de la org
- **WHEN** el worker lee la racha
- **THEN** coincide con la entrada de `run_health` de ese corpus
- _Verificación pytest:_ `test_failure_streak_as_the_sweep_role_matches_the_api_reading` — **a crear** (integración)

### Requirement: la-corrida-de-corpus-avisa-cuando-el-cursor-queda-retenido

Agregado por la corrección RESILIENCE-001. Un cursor retenido indefinidamente registra corridas `ok`,
así que la racha de fallas nunca lo ve: antes de este cambio esos fallos abortaban la corrida y se
veían como `failed`; con el aislamiento, la retención era silenciosa.

Después de **cada** corrida de corpus `ok`, y sólo después de escribir su fila de resumen, el worker
MUST leer la salud de ese corpus con la **misma** lectura que usa la racha y, si `held_runs` llega a
`CURSOR_HELD_ALERT_RUNS` (**4**, la misma constante que usa `held_alerting` en `api-endpoints`), MUST
emitir **un** ERROR `drive_sync_cursor_held_too_long` con `held_runs`, `since` (el
`cursor_held_since`), `org_id` y `drive_id`.

- MUST NOT emitirse con `held_runs` < 4: una o dos corridas retenidas por un diferimiento en vuelo son
  el sistema funcionando.
- MUST NOT emitirse tras una corrida `failed`: ahí habla sólo la racha.
- A lo sumo una línea por corrida `ok`.
- Una falla al leer la salud MUST quedar en el log con su traza y MUST NOT abortar el tick.
- Con la bitácora deshabilitada no hay salud que leer, y MUST NOT emitirse nada.

> **No normativo.** La deuda del despacho durante una retención (archivos posteriores del feed sin
> turno) sigue declarada en `un-cambio-de-archivo-que-falla-se-aisla-sin-abortar-la-corrida` y NO se
> resuelve acá.
>
> **Reloj mixto, declarado.** `started_at` lo pone el proceso del worker y `last_drained_at` el
> `now()` de Postgres, que es el **inicio** de la transacción que toma el lock del cursor y no el final
> del drenado. Si el reloj del worker adelanta al de la base más que la brecha entre el `started_at` de
> la corrida y el `BEGIN` de esa transacción (milisegundos), la corrida que avanzó el cursor se cuenta
> como retenida: sesgo de **+1** como máximo, así que el aviso puede saltar con **3** corridas retenidas
> reales en vez de 4 (SCOPED-001). Se acepta: es un aviso más temprano, nunca uno perdido.

#### Scenario: la cuarta corrida ok retenida emite el ERROR

- **GIVEN** una corrida `ok` cuya salud trae `held_runs=4`
- **WHEN** el worker registra la corrida
- **THEN** hay exactamente un ERROR `drive_sync_cursor_held_too_long` con `held_runs=4` y `since`, leído después de la fila `ok`
- _Verificación pytest:_ `test_held_cursor_log_fires_after_an_ok_run_at_four_held_runs` — **creado** (`test_drive_sync_worker.py`, mutación exigida)

#### Scenario: tres corridas retenidas no avisan

- **GIVEN** una corrida `ok` con `held_runs=3`
- **WHEN** el worker la registra
- **THEN** la salud se lee y no se emite nada
- _Verificación pytest:_ `test_held_cursor_log_stays_quiet_at_three_held_runs` — **creado** (borde)

#### Scenario: tras una corrida fallida no se avisa del cursor

- **GIVEN** una corrida `failed` con `held_runs=9`
- **WHEN** el worker la registra
- **THEN** no hay `drive_sync_cursor_held_too_long`
- _Verificación pytest:_ `test_held_cursor_log_never_fires_after_a_failed_run` — **creado**

#### Scenario: una lectura de salud que falla tras una ok no aborta el tick

- **GIVEN** dos corpus `ok` y una lectura de salud que levanta
- **WHEN** corre el tick
- **THEN** los dos corpus corren, cada falla queda en el log con su traza, y no hay aviso
- _Verificación pytest:_ `test_a_failing_health_read_after_an_ok_run_never_aborts_the_tick` — **creado**

#### Scenario: con la bitácora apagada no hay aviso de cursor

- **GIVEN** la bitácora deshabilitada y un runtime de producción
- **WHEN** corre una corrida `ok`
- **THEN** no se construye el repositorio y no hay `drive_sync_cursor_held_too_long`
- _Verificación pytest:_ `test_held_cursor_log_is_silent_with_the_event_log_disabled` — **creado**

#### Scenario: el aviso sale del conteo real

- **GIVEN** un cursor y cuatro corridas `ok` sembradas en Postgres real
- **WHEN** el worker evalúa el aviso con el rol de barrido
- **THEN** el logger raíz recibe un ERROR con `held_runs=4`
- _Verificación pytest:_ `test_the_worker_held_cursor_alert_fires_on_the_real_count` — **creado** (integración)
