# Delta for queue-arq

Base: `openspec/specs/queue-arq/spec.md`. Comportamiento nuevo: ninguna cláusula existente cambia,
así que va como `ADDED`. Precedente de forma: el cron `reconcile_orphaned_sources` ya registrado en
`worker_settings.py`.

## ADDED Requirements

### Requirement: cron-de-sync-de-drive-apagado-por-defecto-y-sin-solapamiento

MUST registrarse un cron job de sincronización de Drive en la configuración del worker. El cron MUST
nacer **apagado por configuración**: apagarlo MUST devolver el sistema al comportamiento actual
(ingesta manual) sin revertir código ni migración.

Dos corridas del cron MUST NOT procesar el mismo corpus de forma solapada: la corrida MUST tomar un
lock por corpus y salir sin error si otra está en curso. Esa regla de "salir" aplica **sólo al
cron**, que vuelve a intentar en el tick siguiente. El job de **sincronización inicial** disparado
por el alta de un vínculo NO es una corrida de cron y MUST reintentar en vez de salir (ver
`drive-sync`): descartarlo dejaría la carpeta recién vinculada sin efecto observable, que es
justamente lo que ese encolado existe para evitar.

El flag que apaga el sync MUST apagar **los dos disparadores**, el cron y el encolado por alta de
vínculo. El plan de rollback del ciclo dice que apagar el flag devuelve el sistema al comportamiento
actual (ingesta manual) sin revertir código: si el alta de un vínculo siguiera encolando, ese flag
dejaría de ser una palanca de rollback y pasaría a ser media palanca. Con el sync apagado, el `PUT`
del link MUST seguir validando y persistiendo el vínculo, y la carpeta MUST quedar en estado
**pendiente**. El cron MUST acotar su trabajo al techo de
ítems por corrida definido en `drive-sync`, para no inundar la cola de ingesta (R4) ni cruzar el
umbral de staleness del janitor `reconcile_orphaned_sources` (R5).

Una excepción dentro de una corrida MUST NOT tumbar el worker: MUST registrarse, la corrida MUST
terminar marcada como fallida y el cursor MUST NOT avanzar.

#### Scenario: con el flag apagado el cron no hace nada

- **GIVEN** la configuración del worker con el sync de Drive deshabilitado
- **WHEN** se dispara el cron
- **THEN** no realiza ninguna llamada a Drive ni encola ningún job de ingesta
- _Verificación pytest:_ `test_drive_sync_cron_is_a_noop_when_disabled` — **a crear**

#### Scenario: con el flag apagado, vincular una carpeta no encola nada

- **GIVEN** la configuración con el sync de Drive deshabilitado
- **WHEN** `PUT /areas/{id}/folders/C/link` valida y persiste un link accesible
- **THEN** no se encola ningún job de sincronización inicial
- **AND** la carpeta queda vinculada y en estado **pendiente**
- _Verificación pytest:_ `test_disabled_sync_flag_also_disables_the_enqueue_on_link` — **a crear**

#### Scenario: el cron está registrado en la configuración del worker

- **GIVEN** `WorkerSettings`
- **WHEN** se enumeran sus cron jobs
- **THEN** el de sync de Drive está presente
- _Verificación pytest:_ `test_worker_settings_registers_the_drive_sync_cron` — **a crear**

#### Scenario: dos corridas concurrentes no se solapan sobre el mismo corpus

- **GIVEN** una corrida de sync en curso sobre un corpus
- **WHEN** se dispara otra corrida sobre el mismo corpus
- **THEN** la segunda termina sin procesar ítems y sin error
- _Verificación pytest:_ `test_drive_sync_cron_skips_when_another_run_holds_the_corpus_lock` — **a crear**

#### Scenario: una excepción en la corrida no tumba el worker

- **GIVEN** una corrida cuyo procesamiento lanza una excepción inesperada
- **WHEN** el cron la ejecuta
- **THEN** el worker sigue vivo y procesando otros jobs
- **AND** el cursor del corpus no avanzó
- _Verificación pytest:_ `test_drive_sync_cron_exception_does_not_crash_the_worker` — **a crear**
