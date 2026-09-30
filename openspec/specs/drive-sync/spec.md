# Spec: drive-sync

> **Capability nueva.** No existe spec previo, así que este archivo es un spec completo, no un
> delta. Base: `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/proposal.md` (D2, D3, D4, D7, D8, D9, D10)
> y Engram `drive-sync/update-and-delete-semantics`, `drive-sync/retention-decisions`.
>
> **Producido al archivar `drive-shared-drive-sync`** (carril Grande, archivado el 2026-09-17).
> Copia literal del delta de origen `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/specs/drive-sync/spec.md`:
> no se reescribió, reordenó ni tradujo nada, salvo los bloques explícitamente rotulados
> **Límite residual declarado**, que el archive trajo desde `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/reviews/ledger.md`
> para que vivan donde un lector del requirement los encuentra. Evidencia completa, alcance del
> review y trabajo abierto en ese ledger y en `sdd/drive-shared-drive-sync/archive-report` (Engram).

## Purpose

Define el motor de sincronización incremental entre las carpetas de sensibilidad vinculadas a Drive
y las collections del sistema: cursor, estado por archivo, mapeo de carpeta a collection, política
de dedupe, de retención y de movimiento entre sensibilidades.

## Requirements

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

### Requirement: sincronizacion-inicial-de-una-carpeta-recien-vinculada

La sincronización inicial que dispara el alta de un vínculo (ver `api-endpoints`) MUST ser un
**listado completo del contenido actual de esa carpeta**, no una lectura del feed de cambios: el feed
sólo informa lo que cambió **después** del cursor, así que el contenido preexistente de una carpeta
recién vinculada no aparece en él. Un motor que sólo leyera el feed dejaría la carpeta vacía para
siempre.

Su alcance MUST ser **la carpeta vinculada**, no el corpus entero, y MUST NOT avanzar ni reiniciar el
cursor del corpus: son dos unidades distintas, y pisar el cursor con el resultado de un listado
parcial haría perder cambios de otras carpetas de la misma unidad.

MUST ser idempotente y segura frente al cron: el motor puede estar corriendo sobre ese mismo corpus
en ese momento. Si ambos procesan el mismo archivo, el resultado MUST ser una sola fuente (dedupe por
identidad de archivo) y ninguna reingesta redundante (dedupe por hash). Si la sincronización inicial
encuentra el lock del corpus tomado, MUST **reintentar hasta ejecutarse** dentro de un límite
acotado; MUST NOT descartarse en silencio — descartarla devuelve exactamente el problema que el
encolado resuelve.

Agotados los reintentos, la carpeta MUST quedar en estado **pendiente** y el cron MUST recogerla.

#### Scenario: la sincronización inicial ingiere el contenido preexistente

- **GIVEN** una carpeta con 3 archivos cargados **antes** de vincularla
- **WHEN** corre su sincronización inicial
- **THEN** las 3 fuentes quedan creadas e ingeridas
- _Verificación pytest:_ `test_initial_sync_ingests_content_that_predates_the_link` — **a crear**

#### Scenario: la sincronización inicial no toca el cursor del corpus

- **GIVEN** un corpus con cursor persistido y una carpeta nueva recién vinculada
- **WHEN** corre la sincronización inicial de esa carpeta
- **THEN** el cursor del corpus es idéntico antes y después
- _Verificación pytest:_ `test_initial_sync_does_not_touch_the_corpus_cursor` — **a crear**

#### Scenario: inicial y cron sobre el mismo archivo producen una sola fuente

- **GIVEN** una sincronización inicial y una corrida de cron que ven el mismo archivo
- **WHEN** ambas completan
- **THEN** existe exactamente una fuente para ese archivo
- **AND** sus chunks se generaron una sola vez
- _Verificación pytest:_ `test_initial_sync_and_cron_run_produce_a_single_source_for_the_same_file` — **a crear**

#### Scenario: el lock tomado difiere la inicial, no la descarta

- **GIVEN** una corrida de cron sosteniendo el lock del corpus
- **WHEN** se dispara la sincronización inicial de una carpeta de ese corpus
- **THEN** reintenta y termina ejecutándose
- **AND** la carpeta no queda sin sincronizar
- _Verificación pytest:_ `test_initial_sync_retries_instead_of_skipping_when_the_corpus_lock_is_held` — **a crear**

#### Scenario: agotados los reintentos la carpeta queda pendiente

- **GIVEN** un lock que nunca se libera dentro del límite de reintentos
- **WHEN** la sincronización inicial agota sus intentos
- **THEN** el estado de la carpeta es **pendiente**, no "error"
- _Verificación pytest:_ `test_initial_sync_leaves_the_folder_pending_after_exhausting_retries` — **a crear**

### Requirement: resolucion-de-carpeta-a-collection-por-ancestros

El feed informa cambios a nivel de corpus; la unidad de vinculación del producto es la **carpeta**
(D4). El motor MUST resolver, para cada archivo cambiado, la carpeta vinculada ancestro que lo
contiene, y MUST mapearla a su collection. Un archivo cuyo ancestro no corresponde a ninguna carpeta
vinculada MUST ignorarse sin error y sin dejar estado.

El mapa `folder_id → collection_id` MUST cachearse; la resolución de ancestros MUST ejecutarse sólo
para padres desconocidos.

#### Scenario: un archivo fuera de toda carpeta vinculada se ignora

- **GIVEN** un cambio sobre un archivo en una carpeta no vinculada de la misma unidad
- **WHEN** corre el sync
- **THEN** no se crea ninguna fuente ni ningún estado por archivo
- **AND** la corrida termina sin error
- _Verificación pytest:_ `test_drive_sync_ignores_files_outside_any_linked_folder` — **a crear**

#### Scenario: un archivo anidado se atribuye a la carpeta vinculada ancestro

- **GIVEN** un archivo en una subcarpeta de una carpeta vinculada
- **WHEN** corre el sync
- **THEN** la fuente creada pertenece a la collection de esa carpeta vinculada
- _Verificación pytest:_ `test_drive_sync_attributes_a_nested_file_to_its_linked_ancestor_folder` — **a crear**

### Requirement: dedupe-por-hash-del-contenido-exportado

La decisión de reingestar MUST basarse en el **hash del contenido exportado/descargado**, nunca en
`modifiedTime` ni en ninguna marca temporal de Drive (D7). Si el hash coincide con el último hash
registrado para ese archivo, el motor MUST NOT reingestar ni re-embeddear.

> **Límite residual declarado (C-7), del ledger del review — no normativo.** El dedupe por hash
> **cobra una reingesta de bytes idénticos** cuando el feed reporta un mismo archivo dos veces
> antes de su primer despacho: todavía no hay hash registrado contra el cual comparar. Registrado
> en `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/reviews/ledger.md`.

#### Scenario: abrir y guardar sin cambiar contenido no reingesta

- **GIVEN** un archivo ya ingerido cuyo `modifiedTime` cambió y cuyo contenido exportado es idéntico
- **WHEN** corre el sync
- **THEN** no se encola ninguna reingesta y los chunks existentes quedan intactos
- _Verificación pytest:_ `test_drive_sync_does_not_reingest_when_exported_content_hash_is_unchanged` — **a crear**

#### Scenario: un cambio real de contenido sí reingesta

- **GIVEN** un archivo ya ingerido cuyo contenido exportado cambió
- **WHEN** corre el sync
- **THEN** se encola la reingesta de esa fuente
- _Verificación pytest:_ `test_drive_sync_reingests_when_exported_content_hash_changes` — **a crear**

### Requirement: retencion-r2-soft-delete-sin-purga-automatica

Ante una desaparición confirmada (404, per `drive-connector`), el motor MUST hacer **soft-delete de
los chunks** de la fuente, de modo que dejen de responder consultas de inmediato, y MUST NOT purgar
la copia cruda en S3 (D8). Ninguna ruta automática de este ciclo MUST invocar el borrado destructivo
de fuentes: la purga sigue siendo exclusivamente acción humana por el endpoint `DELETE` existente.

Ante una pérdida de acceso (403) el motor MUST NOT hacer soft-delete ni purgar nada; MUST registrar
el estado del archivo como "acceso perdido" y dejar el contenido consultable.

Ante un resultado **indeterminado** (5xx, timeout, cuota) el motor MUST NOT hacer soft-delete,
MUST NOT purgar, MUST dejar el contenido consultable y **MUST NOT escribir ningún estado**: un
indeterminado no habilita ninguna acción, y escribir un veredicto que no se tiene es peor que no
escribir nada. Lo que el motor MUST hacer es **no avanzar el cursor**, de modo que la corrida
siguiente vuelva a ver la misma señal.

> **Corregido en la tarea 5.5.** La versión previa pedía registrar el estado `"indeterminado"`, y
> **ese estado no se puede escribir**: no existe en `FILE_STATES` ni en el `CHECK` de
> `drive_file_state`, y agregarlo exigiría una segunda migración — exactamente lo que C2 resolvió
> evitar. No se pierde el hecho: vive en el log y, sobre todo, en el cursor que no avanza. Sin esa
> segunda mitad el veredicto `removed` se descartaría para siempre, porque la corrida siguiente lee
> desde un cursor que ya lo pasó.

> **R9 — PREGUNTA ABIERTA AL CIERRE DE ESTE CICLO, no un riesgo residual difuso (tarea 5.5).**
>
> R2 —soft-delete sin purga automática, la copia cruda en S3 sobrevive— **asume que NO existe una
> obligación de eliminación a pedido**. Esa suposición es una **pregunta abierta de §8.1 del
> documento de solicitud**, y al cerrar este ciclo **sigue sin respuesta de Tekiio**.
>
> **Si la respuesta es que la obligación existe, R2 deja de ser válida**: un borrado a pedido
> tendría que alcanzar la copia cruda, y este requirement dice literalmente lo contrario
> (*"MUST NOT purgar la copia cruda"*). La política **MUST revisarse antes de producción**, y la
> revisión toca código —no sólo texto—: hoy ninguna ruta automática puede purgar, a propósito.
>
> **Esto NO se cierra con un test.** Lo que lo cierra es la respuesta de Tekiio a §8.1. Mientras no
> llegue, el estado correcto es "declarado y abierto", no "resuelto en la negativa": nadie afirmó
> que la obligación no exista, sólo que no se conoce.

> **Límite residual declarado (C-6), del ledger del review — no normativo.** La delete-fence que
> este ciclo agregó **no cubre la reingesta con chunks viejos todavía vivos**: es la misma carrera
> con otra premisa. Registrado en `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/reviews/ledger.md`.

#### Scenario: un 404 hace soft-delete y no purga la copia cruda

- **GIVEN** una fuente de Drive ingerida cuyo archivo devuelve 404
- **WHEN** corre el sync
- **THEN** sus chunks quedan soft-deleteados y no aparecen en retrieval
- **AND** el objeto raw en S3 sigue existiendo
- _Verificación pytest:_ `test_drive_sync_soft_deletes_chunks_on_404_and_keeps_the_raw_copy` — **a crear**

#### Scenario: un 403 no borra nada

- **GIVEN** una fuente de Drive ingerida cuyo archivo devuelve 403
- **WHEN** corre el sync
- **THEN** sus chunks siguen consultables
- **AND** el objeto raw en S3 sigue existiendo
- _Verificación pytest:_ `test_drive_sync_403_deletes_nothing` — **a crear**

#### Scenario: el sync nunca invoca el borrado destructivo

- **GIVEN** cualquier combinación de señales del feed en una corrida completa
- **WHEN** se inspeccionan las invocaciones del caso de uso de borrado destructivo de fuentes
- **THEN** son cero
- _Verificación pytest:_ `test_drive_sync_never_invokes_the_destructive_source_delete` — **a crear**

### Requirement: movimiento-entre-sensibilidades-suspende-el-documento

Un archivo que pasa de una carpeta de sensibilidad a otra MUST NOT reclasificarse automáticamente
(D9). El motor MUST **suspender** el documento: sus chunks MUST salir del retrieval de inmediato y
el documento MUST quedar a la espera de una acción humana explícita.

La suspensión MUST aplicarse en **ambas direcciones**, tanto hacia una sensibilidad más restrictiva
como hacia una menos restrictiva. Congelar la clasificación sin suspender sería inseguro: un
documento movido a `Confidencial` seguiría respondiendo consultas con su clasificación anterior.

La suspensión MUST ser reversible sin pérdida: la copia cruda MUST NOT purgarse, y el estado del
archivo MUST registrar la sensibilidad de origen y la de destino.

#### Scenario: mover a más restrictivo suspende, no reclasifica

- **GIVEN** un documento ingerido bajo `Público interno` movido a `Confidencial` en Drive
- **WHEN** corre el sync
- **THEN** el documento queda suspendido y sus chunks no responden consultas
- **AND** su sensibilidad registrada NO cambió sola
- _Verificación pytest:_ `test_drive_sync_suspends_a_document_moved_to_a_more_restrictive_folder` — **a crear**

#### Scenario: mover a menos restrictivo también suspende

- **GIVEN** un documento ingerido bajo `Confidencial` movido a `Público interno` en Drive
- **WHEN** corre el sync
- **THEN** el documento queda suspendido y sus chunks no responden consultas
- **AND** su sensibilidad registrada NO cambió sola
- _Verificación pytest:_ `test_drive_sync_suspends_a_document_moved_to_a_less_restrictive_folder` — **a crear**

#### Scenario: la suspensión no destruye la copia cruda

- **GIVEN** un documento suspendido por movimiento
- **WHEN** se inspecciona el storage
- **THEN** su objeto raw sigue existiendo
- _Verificación pytest:_ `test_suspension_by_move_preserves_the_raw_copy` — **a crear**

### Requirement: el-sync-opera-solo-sobre-fuentes-de-origen-drive

El motor MUST operar exclusivamente sobre filas cuyo origen es Drive. Las fuentes `manual`
preexistentes en una collection vinculada NO aparecen en el feed de Drive, y MUST NOT interpretarse
como huérfanas ni marcarse, suspenderse ni borrarse por su ausencia. La subida manual MUST seguir
funcionando en una collection vinculada a Drive.

#### Scenario: una fuente manual sobrevive a una corrida completa

- **GIVEN** una collection vinculada a Drive con una fuente `manual` ingerida
- **WHEN** corre una sincronización completa
- **THEN** la fuente `manual` sigue existiendo, con sus chunks consultables y sin cambio de estado
- _Verificación pytest:_ `test_manual_source_survives_a_full_drive_sync_run` — **a crear**

#### Scenario: la subida manual sigue disponible en una collection vinculada

- **GIVEN** una collection vinculada a Drive
- **WHEN** se sube una fuente manual
- **THEN** se crea e ingiere normalmente
- _Verificación pytest:_ `test_manual_upload_still_works_in_a_drive_linked_collection` — **a crear**

### Requirement: estado-de-sync-observable-y-servido-por-el-backend

El estado de sincronización de cada archivo y de cada carpeta vinculada MUST persistirse y MUST ser
legible desde el backend. El cliente MUST obtener ese estado del servidor; MUST NOT derivarlo de un
callback de mutación ni depender de que una fila siga montada (el sync es diferido por naturaleza).

Los estados mínimos que el modelo MUST distinguir son: sincronizada, pendiente, suspendida por
movimiento, acceso perdido, y error de ingesta.

#### Scenario: el estado sobrevive al fin de la sesión del cliente

- **GIVEN** una corrida de sync que completó con el cliente desconectado
- **WHEN** se consulta el estado por el backend
- **THEN** refleja el resultado de esa corrida
- _Verificación pytest:_ `test_drive_sync_status_is_readable_from_the_backend_after_the_client_disconnects` — **a crear**

#### Scenario: los cinco estados son distinguibles

- **GIVEN** archivos en cada una de las cinco situaciones normadas
- **WHEN** se lee su estado de sync
- **THEN** cada uno reporta un valor distinto y estable
- _Verificación pytest:_ `test_drive_sync_status_distinguishes_the_five_normed_states` — **a crear**

### Requirement: ruta-relativa-almacenada-completa

Por cada archivo sincronizado, el sistema MUST almacenar su **ruta relativa completa** dentro de la
unidad, incluyendo el primer segmento (§7.1). El recorte de ese primer segmento es una regla de
**presentación** y vive en `sources-management`; el dato almacenado MUST NOT recortarse.

#### Scenario: la ruta almacenada conserva el primer segmento

- **GIVEN** un archivo en `Confidencial/Contratos/acuerdo.docx`
- **WHEN** se sincroniza
- **THEN** la ruta relativa persistida es `Confidencial/Contratos/acuerdo.docx`, con su primer segmento
- _Verificación pytest:_ `test_drive_sync_stores_the_full_relative_path_including_the_first_segment` — **a crear**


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

---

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

---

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

---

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

---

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
