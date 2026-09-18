# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. El requirement de abajo se copia COMPLETO desde esa
spec merge (`:1491-1535`, incluyendo todos sus scenarios) y luego se edita — ningún scenario se
pierde salvo el que este ciclo **invierte explícitamente**, que se reemplaza en el mismo bloque.

## MODIFIED Requirements

### Requirement: put-carpetas-vincula-o-cambia-el-link-de-drive

`PUT /areas/{area_id}/folders/{sensitivity}/link` MUST autorizar con
`require_org(vincular_carpetas_drive)`, aceptar `{drive_link: string}` con `sensitivity` en
`{P, R, C}`, y MUST **validar que el link sea accesible en Drive antes de persistirlo**: "accesible"
significa que la service account tiene **lectura efectiva** sobre la carpeta (UC-A2 `:68`, gap 5.5
`:306-311`, decisión D5 de este ciclo). Si la verificación falla, el endpoint MUST responder error
en formato `application/problem+json` y la carpeta MUST quedar **exactamente como estaba** — sin
link nuevo, y sin perder el link previo si ya tenía uno.

Cuando la verificación resulta exitosa, el endpoint MUST persistir, además del link tal como el
usuario lo escribió, la **identidad resuelta** de la carpeta (`driveId` y `folderId`): el link es
texto libre y no es un identificador estable, así que el motor de sync MUST NOT depender de
reparsearlo en cada corrida.

MUST poder invocarse sin restricción sobre una carpeta ya vinculada, para cambiar el link (UC-A2:
*"se puede cambiar la carpeta vinculada en cualquier momento sin restricción"*) — el mismo endpoint
sirve al modal "Vincular carpeta" y al modal "Editar carpeta" del Figma, porque la operación es
idéntica (upsert del link). Un `area_id` o una `sensitivity` fuera de `{P, R, C}` MUST responder
404/422, y esa validación MUST ocurrir **antes** de cualquier llamada a Drive.

La verificación MUST poder degradarse a advertencia sin bloquear el guardado **por configuración**,
sin revertir código (plan de rollback de la propuesta). El default MUST ser bloquear.

(Previously: el endpoint declaraba `MUST NOT validar que el link sea accesible en Drive`, porque la
integración real con Drive estaba fuera de alcance de `areas-folders-levels`; persistía cualquier
string no vacío sin ninguna llamada de red.)

#### Scenario: vincular una carpeta sin vínculo previo devuelve 200

- **GIVEN** el Área `Tecnología` con la carpeta `C` sin vincular, y un link legible por la service account
- **WHEN** `PUT /areas/{id}/folders/C/link` con `{"drive_link": "https://drive.google.com/..."}`
- **THEN** HTTP 200, y `GET /areas` refleja `folders_linked_count` incrementado en 1 para esa Área
- _Verificación pytest:_ `test_put_folder_link_creates_link_without_previous_value` (`test_areas_write_surface.py`) — comparte propiedad con
  `test_put_folder_link_links_an_unlinked_folder`. **Ambos MUST actualizarse** para inyectar un doble de `DrivePort` que responda accesible; sin eso quedan probando el camino viejo

#### Scenario: cambiar el link de una carpeta ya vinculada no está restringido

- **GIVEN** la carpeta `C` ya vinculada a un link, y un link nuevo legible por la service account
- **WHEN** `PUT /areas/{id}/folders/C/link` con un link distinto
- **THEN** HTTP 200, y el link queda actualizado — `folders_linked_count` no cambia (ya contaba)
- _Verificación pytest:_ comparte propiedad con
  `test_put_folder_link_changes_an_already_linked_folder` (`test_areas_write_surface.py`): cambia el link de una carpeta ya vinculada, verifica 200 y que `folders_linked_count` no cambia

#### Scenario: un link inaccesible para la service account NO se guarda

- **GIVEN** un `drive_link` sintácticamente válido sobre una carpeta que la service account no puede leer
- **WHEN** `PUT /areas/{id}/folders/P/link`
- **THEN** la respuesta es un error `application/problem+json`
- **AND** `GET /areas/{id}` muestra esa carpeta con `drive_link: null` y `linked: false`
- _Verificación pytest:_ `test_put_folder_link_rejects_a_link_the_service_account_cannot_read` — **a crear**

#### Scenario: un link inaccesible no destruye el vínculo previo

- **GIVEN** la carpeta `R` ya vinculada y funcionando
- **WHEN** `PUT /areas/{id}/folders/R/link` con un link inaccesible
- **THEN** la respuesta es un error
- **AND** `GET /areas/{id}` sigue mostrando el link ANTERIOR intacto
- _Verificación pytest:_ `test_put_folder_link_failure_preserves_the_previous_link` — **a crear**

#### Scenario: al vincular se persiste la identidad resuelta de la carpeta

- **GIVEN** un link accesible que resuelve a una unidad compartida y una carpeta concretas
- **WHEN** `PUT /areas/{id}/folders/C/link` responde 200
- **THEN** la carpeta queda con `driveId` y `folderId` persistidos y no vacíos
- _Verificación pytest:_ `test_put_folder_link_persists_the_resolved_drive_and_folder_identity` — **a crear**

#### Scenario: una sensitivity fuera de P/R/C es 422 sin tocar Drive

- **GIVEN** un administrador con el permiso
- **WHEN** `PUT /areas/{id}/folders/X/link`
- **THEN** HTTP 422
- **AND** no se realizó ninguna llamada a Drive
- _Verificación pytest:_ `test_put_folder_link_invalid_sensitivity_returns_422`
  (`test_areas_write_surface.py`) — comparte propiedad con
  `test_put_folder_link_rejects_an_unknown_sensitivity`

> **Scenario retirado en este ciclo, YA EJECUTADO:** *"no valida accesibilidad de Drive — declarado,
> no un bug"* ya no existe en `openspec/specs/api-endpoints/spec.md` (verificado: cero ocurrencias).
> Su verificador `test_put_folder_link_does_not_call_drive_to_validate_the_link` **fue invertido**, no
> borrado: hoy es `test_put_folder_link_calls_drive_to_validate_the_link`
> (`apps/backend/tests/integration/test_areas_write_surface.py`), y su propio docstring registra de
> dónde viene. Dejarlo verde con el nombre viejo habría significado que el link sigue sin validarse.
>
> **Repuntado en la tarea 5.3.** Este bloque citaba el scenario y su verificador por **número de
> línea**, y las dos coordenadas quedaron inválidas por las ediciones de este mismo ciclo sin dejar
> de **parecer** válidas. Se reescriben por nombre de símbolo y se borran los números: un renombre
> se grepea, un corrimiento de líneas no deja nada que grepear — y conservar la coordenada vieja
> "como registro" reintroduce exactamente el objeto que este repunte vino a sacar.

## ADDED Requirements

### Requirement: vincular-una-carpeta-encola-su-sincronizacion-inicial

Cuando `PUT /areas/{area_id}/folders/{sensitivity}/link` valida el link con éxito y persiste la
identidad resuelta (`driveId`/`folderId`), MUST encolar la **sincronización inicial** de esa carpeta.
El disparo es del lado del servidor y lo produce el alta del vínculo; NO es una acción de sync
explícita del usuario, y este ciclo sigue sin exponer ningún endpoint ni control de disparo manual.

Sin este encolado, vincular una carpeta no produce ningún efecto observable hasta el siguiente tick
del cron, y el Admin no puede distinguir *"funcionó y todavía no corrió"* de *"no funcionó"*.

El orden es normativo y no es un detalle de implementación:

1. La validación contra Drive MUST ocurrir **antes** del encolado. Un link rechazado MUST NOT encolar
   nada — ni un job que después falle, ni uno que se cancele: cero jobs.
2. El encolado MUST ocurrir **después** de que la persistencia del vínculo esté confirmada. El job
   MUST NOT poder observar la carpeta sin su identidad resuelta.

Re-vincular una carpeta que ya tenía link MUST encolar de nuevo, **incluso si la identidad resuelta
no cambió**: es una acción explícita del Admin y el encolado es idempotente (el motor deduplica por
identidad de archivo y por hash de contenido, así que una carpeta sin cambios no reingesta nada). Si
la identidad **sí** cambió, el encolado MUST apuntar a la carpeta nueva, y el contenido ya ingerido
desde la anterior MUST NOT borrarse por el re-vínculo.

Un fallo del encolado MUST NOT revertir el vínculo ni convertir la respuesta en error: el vínculo ya
está verificado y persistido. La carpeta MUST quedar con estado de sincronización **pendiente**, y el
cron MUST recogerla en su siguiente corrida. Perder el atajo MUST NOT perder el vínculo.

El flag de configuración que apaga el sync MUST apagar también este encolado (ver `queue-arq`): es
la palanca de rollback del ciclo, y un encolado que la ignora la deja a medias. Con el sync apagado,
el endpoint MUST seguir validando y persistiendo el vínculo, y la carpeta MUST quedar **pendiente**.

#### Scenario: un vínculo exitoso encola la sincronización inicial

- **GIVEN** un `drive_link` legible por la service account sobre una carpeta sin vincular
- **WHEN** `PUT /areas/{id}/folders/C/link` responde 200
- **THEN** existe exactamente un job de sincronización inicial encolado para esa carpeta
- _Verificación pytest:_ `test_put_folder_link_enqueues_the_initial_sync_on_success` — **a crear**

#### Scenario: un link inaccesible no encola ningún job

- **GIVEN** un `drive_link` que la service account no puede leer
- **WHEN** `PUT /areas/{id}/folders/C/link` responde con error
- **THEN** la cantidad de jobs de sincronización encolados es **cero**
- _Verificación pytest:_ `test_put_folder_link_enqueues_nothing_when_validation_fails` — **a crear**

#### Scenario: el job nunca observa la carpeta sin identidad resuelta

- **GIVEN** un vínculo exitoso cuyo job de sincronización inicial arranca inmediatamente
- **WHEN** el job lee la carpeta que lo originó
- **THEN** encuentra `driveId` y `folderId` no nulos
- _Verificación pytest:_ `test_initial_sync_job_never_sees_the_folder_without_resolved_identity` — **a crear**

#### Scenario: re-vincular con el mismo link vuelve a encolar y no reingesta nada

- **GIVEN** una carpeta ya vinculada y ya sincronizada, sin cambios en Drive
- **WHEN** `PUT /areas/{id}/folders/C/link` con el mismo link responde 200
- **THEN** se encola una sincronización inicial nueva
- **AND** al ejecutarse no reingesta ninguna fuente ni soft-deletea ningún chunk
- _Verificación pytest:_ `test_relinking_the_same_folder_enqueues_again_without_reingesting` — **a crear**

#### Scenario: re-vincular a otra carpeta no borra lo ingerido de la anterior

- **GIVEN** una carpeta vinculada con fuentes ya ingeridas
- **WHEN** se la re-vincula a un link que resuelve a otra `folderId` y el job corre
- **THEN** las fuentes de la carpeta anterior siguen existiendo con sus chunks consultables
- _Verificación pytest:_ `test_relinking_to_a_different_folder_keeps_the_previously_ingested_content` — **a crear**

#### Scenario: un fallo al encolar no revierte el vínculo

- **GIVEN** una cola que rechaza el encolado
- **WHEN** `PUT /areas/{id}/folders/C/link` con un link válido
- **THEN** la respuesta es 200 y la carpeta queda vinculada con su identidad resuelta
- **AND** su estado de sincronización es **pendiente**
- _Verificación pytest:_ `test_put_folder_link_keeps_the_link_when_enqueueing_fails` — **a crear**

### Requirement: el-listado-de-fuentes-expone-estado-de-sync-y-ruta-relativa

Los ítems de la respuesta de `GET /collections/{collection_id}/sources` MUST incluir, por cada
fuente, su **estado de sincronización** tomado de un conjunto cerrado y predefinido de valores
(como mínimo: sincronizada, pendiente, suspendida por movimiento, acceso perdido, error de ingesta)
y, cuando la fuente proviene de Drive, su **ruta relativa almacenada completa**. Una fuente que no
proviene de Drive MUST reportar un valor del mismo conjunto cerrado que la identifique como no
sincronizada, nunca `null` ambiguo ni texto libre.

La respuesta MUST NOT incluir el diagnóstico crudo de Drive, ni identificadores de credencial, ni
ningún valor de configuración de la service account.

Este ciclo NO agrega ningún endpoint de **disparo** de sincronización: el motor corre por cron. Un
control de "sincronizar ahora" pertenece al nivel de carpeta y queda fuera de alcance.

#### Scenario: cada fuente reporta un estado de sync del conjunto cerrado

- **GIVEN** una collection con fuentes de Drive en distintos estados y una fuente manual
- **WHEN** `GET /collections/{collection_id}/sources`
- **THEN** cada ítem trae un estado de sync perteneciente al conjunto cerrado
- **AND** la fuente manual reporta el valor "no sincronizada", no `null`
- _Verificación pytest:_ `test_list_sources_reports_a_closed_set_sync_status_for_every_source` — **a crear**

#### Scenario: la respuesta no filtra diagnóstico ni configuración de la credencial

- **GIVEN** una fuente de Drive en estado de error con diagnóstico crudo almacenado
- **WHEN** `GET /collections/{collection_id}/sources`
- **THEN** el cuerpo no contiene el diagnóstico crudo ni el email de la service account ni ningún valor de configuración de la credencial
- _Verificación pytest:_ `test_list_sources_never_leaks_drive_diagnostics_or_credential_config` — **a crear**

#### Scenario: no existe endpoint de disparo de sync

- **GIVEN** el esquema OpenAPI generado
- **WHEN** se buscan rutas de disparo de sincronización bajo `sources` o `collections`
- **THEN** no existe ninguna
- _Verificación pytest:_ `test_openapi_exposes_no_manual_sync_trigger_endpoint` — **a crear**
