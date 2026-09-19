# Delta for drive-sync

Base: `openspec/specs/drive-sync/spec.md`. Este delta **agrega** comportamiento al motor y
**no modifica** ningún requirement existente: el cursor, el dedupe, la retención R2 y el movimiento
entre sensibilidades se comportan igual. Por eso todo va en `ADDED` y no en `MODIFIED`.

> **Barrido de referencias normativas, ejecutado y sin `head`.** El retiro de
> `drive_sync_cursor.consecutive_failures` y `.last_dispatched_at` (design D6) es un borrado, y en
> este repo un borrado sin su grep ya produjo cinco MUSTs colgados. Resultado del barrido sobre
> `openspec/specs/`: **cero** requirements vivos nombran esas dos columnas, y **cero** nombran
> "fallos consecutivos" o "último despacho". Las únicas apariciones están en `openspec/changes/**`
> (proposal y design de este ciclo, y documentos ya archivados), que no son normativos. El retiro
> **no deja ningún MUST colgado**; el requirement de abajo existe para que tampoco vuelva a
> aparecer uno.

## ADDED Requirements

### Requirement: el-motor-emite-un-evento-de-bitacora-en-cada-punto-de-decision

El motor de sincronización MUST emitir un evento de bitácora en cada punto donde hoy decide algo
sobre un archivo o sobre una carpeta, usando **el código del vocabulario cerrado** que corresponde a
esa rama (ver `drive-sync-event-log`).

La emisión MUST ocurrir **en el llamador**, no dentro de las funciones de decisión puras: las
decisiones puras MUST seguir siendo puras y sin efectos.

El código emitido MUST ser **específico de la rama**. Un evento genérico que no distinga, por
ejemplo, un fallo de descarga de un archivo demasiado grande, **MUST NOT** considerarse cobertura de
este requirement: la bitácora existe para diagnosticar, y un código que sirve para todo no diagnostica
nada.

Los puntos de emisión MUST resolverse **por nombre de símbolo** (`_record_intention`,
`_write_initial_intentions`, `_fail_too_large`, `_fail_drive_fetch`, `_suspend`, `_lift_suspension`,
…), **MUST NOT** por número de línea: el archivo crece al agregar las emisiones y un corrimiento de
líneas no deja nada que grepear.

> **Corrección del clúster 4, declarada.** Este párrafo nombraba `_record_initial_intention`. Ese
> símbolo **ya no existe**: el pie 2 de `retencion-sin-limite` exige un `INSERT` multi-fila por lote,
> y decidir-y-escribir en la misma función hacía imposible juntar la página antes de emitir. Quedó
> partido en `_plan_initial_intention` (decide, no escribe) y `_write_initial_intentions` (emite el
> lote y después escribe las filas), y la sede de emisión es la segunda.

Cada evento MUST llevar la correlación de su corrida, para que "qué pasó en la corrida de las 14:15"
sea contestable sin una tabla padre.

#### Scenario: cada rama de fallo terminal emite su propio código

- **GIVEN** tres archivos que fallan por causas distintas: descarga, formato no exportable y tamaño
- **WHEN** el motor los procesa con un doble del puerto de bitácora que acumula
- **THEN** los tres eventos llevan tres códigos distintos, cada uno el de su rama
- _Verificación pytest:_ `test_each_terminal_failure_branch_emits_its_own_event_code` — **EXISTENTE**
  (mata al mutante que devuelve el mismo código en dos ramas)

#### Scenario: las funciones de decisión puras siguen sin emitir

- **GIVEN** las funciones de transición puras invocadas directamente
- **WHEN** se ejecutan con un doble del puerto de bitácora
- **THEN** el puerto no se invoca ni una vez
- _Verificación pytest:_ `test_pure_transition_functions_emit_no_events` — **EXISTENTE**

#### Scenario: todos los eventos de una corrida comparten su correlación

- **GIVEN** una corrida que toca varios corpus
- **WHEN** termina
- **THEN** todos sus eventos comparten el mismo identificador de corrida
- _Verificación pytest:_ `test_all_events_of_a_tick_share_the_same_run_correlation` — **EXISTENTE**

---

### Requirement: cada-consulta-de-arranque-del-barrido-degrada-por-separado

Las dos consultas de arranque del barrido —la que lista los rescates iniciales pendientes y la que
lista los corpus— MUST estar cubiertas **cada una por su propio manejo de excepción**. Hoy están
dentro de un `try` que sólo tiene `finally`, así que una excepción **propaga fuera del barrido y
ningún corpus corre**. El caso disparador es obvio y real: código desplegado antes de que corra la
migración.

Un `except` **único** alrededor de las dos **MUST NOT** considerarse cumplimiento: haría
indistinguible "falló el rescate" de "falló el barrido", que son dos degradaciones distintas —la
primera deja carpetas sin listar pero sincroniza lo que ya tiene cursor; la segunda no sincroniza
nada.

Un fallo de cualquiera de las dos MUST incrementar el contador de fallos ya existente, MUST quedar
registrado con su traza, y **MUST NOT** propagar fuera del barrido. La lista de corpus MUST estar
**ligada antes** del bloque protegido, para que el retorno del barrido no pueda referenciarla sin
valor.

#### Scenario: si falla el listado de rescates pendientes, el barrido sigue

- **GIVEN** un runtime cuyo listado de rescates iniciales levanta una excepción
- **WHEN** corre el tick
- **THEN** el tick no propaga la excepción, cuenta un fallo y **sí** procesa los corpus
- _Verificación pytest:_ `test_sweep_continues_when_listing_pending_initial_syncs_raises` — **EXISTENTE**

#### Scenario: si falla el listado de corpus, el tick retorna fallo sin propagar

- **GIVEN** un runtime cuyo listado de corpus levanta una excepción
- **WHEN** corre el tick
- **THEN** retorna su resumen con resultado de fallo y sus contadores, sin propagar
- **AND** no levanta `UnboundLocalError` al armar el resumen
- _Verificación pytest:_ `test_sweep_returns_failed_without_propagating_when_listing_corpora_raises` — **EXISTENTE**
  (mata **dos** mutantes: quitar el `except`, y quitar la inicialización previa de la lista de corpus)

---

### Requirement: una-cancelacion-no-puede-ser-indistinguible-de-que-no-paso-nada

`asyncio.CancelledError` hereda de `BaseException`, así que **ningún** `except Exception` la atrapa,
esté donde esté. Todo manejador de este cambio cuyo trabajo sea **dejar el mundo en un estado que
alguien pueda retomar** MUST llevar su propia rama `except asyncio.CancelledError`, **por encima**
de la genérica. Los disparadores son reales y están presupuestados: el job `initial_sync` corre con
`job_timeout = 1800` y el cron dentro de `cron(..., timeout=600)`.

Las cuatro sedes: el manejador del listado en `run_initial_sync` —el único cuyo estado varado es el
callejón `listando`—, el de rescate por carpeta y el de corpus en `run_drive_sync`, y el del job
`initial_sync`.

Cada rama MUST ser **best-effort** (`contextlib.suppress`, para que una limpieza fallida no
**reemplace** la `CancelledError` por otra excepción) y MUST **re-levantar**: tragarla convertiría un
tick cancelado en uno exitoso, y la contabilidad de cancelación de arq y de asyncio se apoya en que
vuelva a subir.

> El precedente es de este repo: `infrastructure/workers/ingest.py` tiene su rama dedicada desde que
> un job cancelado tras **8 h 29 min** dejó una Source en `queued` para siempre.

#### Scenario: una cancelación durante el listado devuelve la carpeta a pendiente

- **GIVEN** un listado que levanta `asyncio.CancelledError`
- **WHEN** corre el sync inicial de una carpeta vinculada
- **THEN** la carpeta queda en `pendiente`, visible para el rescate
- **AND** la excepción propaga
- _Verificación pytest:_ `test_a_cancelled_listing_still_returns_the_folder_to_pendiente`

#### Scenario: una corrida cancelada deja igual su fila de resumen

- **GIVEN** un runtime que levanta `asyncio.CancelledError` en el rescate, en el barrido de corpus o
  en el job `initial_sync`
- **WHEN** corre la sede correspondiente
- **THEN** persiste una fila `failed` con `error_code = "CancelledError"` y el `run_id` que esa sede
  acuñó, y la excepción propaga
- _Verificación pytest:_ `test_a_cancelled_initial_rescue_still_records_its_run_and_reraises`,
  `test_a_cancelled_corpus_still_records_its_run_and_reraises`,
  `test_a_cancelled_initial_sync_job_still_records_its_run_and_reraises`

---

### Requirement: las-senales-de-salud-del-cursor-se-responden-desde-la-bitacora

`drive_sync_cursor` **MUST NOT** conservar columnas de salud que nada escribe. Las dos vigentes
—contador de fallos consecutivos y timestamp del último despacho— se **retiran**: la primera se
declara, se lee y se resetea a cero, y **no existe ni un solo incremento**; la segunda se declara, se
mapea y **nunca se escribe**. Estuvieron muertas un ciclo entero y **nada ramificó sobre ellas**.

Las preguntas que pretendían contestar MUST contestarse desde la bitácora: "fallos consecutivos" es
un conteo de corridas desde la última exitosa, y "último despacho" es el momento del evento de
despacho más reciente.

El retiro MUST arrastrar a **todo** lo que las nombra —el dataclass del puerto, el `SELECT`, el
reset, el mapeo— y MUST borrar la aserción que verifica que el contador vale cero: es una aserción
que **no puede fallar**, porque nada la puede mover de cero, y una aserción que no puede fallar es
cobertura falsa.

Ninguna columna nueva de estado MUST introducirse para responder estas preguntas.

#### Scenario: las dos columnas ya no existen tras la migración

- **GIVEN** las migraciones aplicadas
- **WHEN** se inspeccionan las columnas de la tabla de cursor
- **THEN** no existen ni el contador de fallos consecutivos ni el timestamp del último despacho
- _Verificación pytest:_ `test_drive_sync_cursor_no_longer_carries_the_dead_health_columns` — **EXISTENTE**

#### Scenario: el downgrade las recrea

- **GIVEN** la migración aplicada y luego revertida
- **WHEN** se inspeccionan las columnas de la tabla de cursor
- **THEN** las dos vuelven a existir
- _Verificación pytest:_ `test_event_log_migration_downgrade_restores_the_cursor_columns` — **EXISTENTE**

#### Scenario: la aserción vacua desaparece del árbol

- **GIVEN** la suite de tests del repositorio de sync
- **WHEN** se busca una aserción de que el contador de fallos consecutivos vale cero
- **THEN** no existe ninguna
- _Verificación:_ es un **borrado**, verificable por grep en el mismo commit; no lleva test propio
  porque un test que verifique la ausencia de otro test es exactamente la clase de aserción vacua que
  este scenario retira
