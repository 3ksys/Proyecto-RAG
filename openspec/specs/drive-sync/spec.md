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

> **Límite residual declarado (C-8), del ledger del review — no normativo.** El reparto del techo
> entre corpus **no elimina la asimetría del orden fijo**: el primer corpus se lleva la porción
> mayor. Es degradación proporcional, no inanición. Registrado en
> `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/reviews/ledger.md`.

#### Scenario: la segunda corrida no vuelve a ver lo ya procesado

- **GIVEN** una corrida que procesó un archivo y avanzó el cursor
- **WHEN** corre de nuevo sin que haya cambios en Drive
- **THEN** no procesa ningún archivo
- _Verificación pytest:_ `test_drive_sync_second_run_processes_nothing_when_no_changes` — **a crear**

#### Scenario: un fallo no avanza el cursor

- **GIVEN** una corrida cuyo procesamiento falla con un error irrecuperable
- **WHEN** termina la corrida
- **THEN** el cursor persistido es idéntico al previo
- **AND** la corrida siguiente vuelve a ver ese cambio
- _Verificación pytest:_ `test_drive_sync_failed_run_does_not_advance_the_cursor` — **a crear**

#### Scenario: el techo por corrida acota el lote

- **GIVEN** un feed con más cambios que el techo configurado
- **WHEN** corre el sync
- **THEN** procesa exactamente el techo y deja el resto pendiente
- _Verificación pytest:_ `test_drive_sync_run_respects_the_configured_item_ceiling` — **a crear**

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
