# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Carril **Chico**: sin migración, sin capability nueva,
sin auth/RLS. Diseño resuelto en Engram `sdd/lote-chico-rutas-y-errores/explore`.

- **ADDED** `los-ids-de-ruta-de-areas-y-roles-son-uuid-en-el-borde`: cierra la deuda que
  `delete-areas-rechaza-si-el-area-esta-en-uso` declaraba ("las demás rutas siguen tipadas `str`").
- **ADDED** `una-escritura-de-grants-en-carrera-con-el-borrado-del-area-es-404`: aplica a los tres
  `PUT` de `put-content-access-otorga-o-revoca-una-celda-de-un-nivel`,
  `put-content-access-del-admin-otorga-o-revoca-una-celda` y `put-platform-permissions-de-un-nivel`,
  que **no se modifican**: su "inexistente MUST responder 404" ya cubre el resultado; lo nuevo es la
  carrera.
- **MODIFIED** `delete-areas-rechaza-si-el-area-esta-en-uso`: sólo la nota de deuda del scenario del 422.
- **MODIFIED** `subareas-crud-sin-impacto-de-acceso`: 409 sólo para el nombre repetido.
- **MODIFIED** `put-carpetas-vincula-o-cambia-el-link-de-drive`: contrato del rechazo con `type` y `code`,
  y un único mapeo en el frontend que recibe el rechazo **original** (corrección RELIABILITY-001).
- **Sin modificar** `put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada` (llegó a la base con
  `vincular-carpeta-mensaje-de-duplicado`, fusionada en esta rama): describe el MISMO modal, y este
  delta la sigue en vez de repetirla — el 409 se mapea por `type`, nunca por `status`, y el texto
  MUST NOT sugerir reintentar ni desvincular. Lo único que se tocó en la base fue el archivo de tres
  citas: `folderLinkErrors.test.ts` se fusionó en `driveLinkErrors.test.ts` con los mismos nombres de
  test, en el mismo commit que borró el módulo.

Grep de la ruta en todos los specs (`folders/{sensitivity}/link`, `content-access`,
`platform-permissions`, `/subareas`): sólo `api-endpoints` la define normativamente;
`conversation-endpoints` y `level-access-grants` la citan sin fijar el cuerpo del error, y ningún
spec cita el texto "HTTP Error" ni, fuera de `drive-sync-event-log`, el estado vacío de la bitácora.

## ADDED Requirements

### Requirement: los-ids-de-ruta-de-areas-y-roles-son-uuid-en-el-borde

Todo parámetro de path `*_id` de las rutas de `api/routers/areas.py` y `api/routers/roles_permissions.py`
MUST declararse `uuid.UUID`, de modo que un id mal formado responda **422** en el borde —con un `detail`
que nombra el parámetro— y MUST NOT llegar a SQL, donde la columna `uuid` levantaba `DataError` (500).
Hacia SQL y hacia los modelos de respuesta que devuelven el id, el valor MUST viajar como texto
canónico. La dependencia de autorización corre **antes** que la validación del path: un llamante sin
el permiso MUST recibir 403 también con un id mal formado, así que la forma del id no revela nada.

Las rutas de `conversations.py`, `personal_projects.py` y `sources.py` quedan **fuera** a propósito:
fijan un 404 ante un id mal formado y tienen tests que lo sostienen.

La `sensitivity` de `PUT .../folders/{sensitivity}/link` y de los dos `PUT .../content-access/...` MUST
declararse `Literal["P","R","C"]`, con el mismo conjunto que `SENSITIVITY_BY_MATRIX_CODE`.

#### Scenario: un id mal formado es 422 que lo nombra, sin abrir sesión

- **GIVEN** un administrador con el permiso de cada ruta
- **WHEN** cualquiera de las rutas de Áreas, Sub-áreas, carpetas, accesos de contenido (Nivel y Admin),
  permisos de plataforma o configuración de Nivel recibe `not-a-uuid`, `123` o un UUID con un carácter
  de menos en un parámetro `*_id`
- **THEN** HTTP 422 `application/problem+json` cuyo `detail` nombra el parámetro, y no se abrió ninguna
  sesión de base de datos ni se usó Drive ni la cola
- _Verificación pytest:_ `test_area_routes_malformed_id_returns_422_without_touching_the_database`
  (`tests/unit/test_areas_router.py`, 12 rutas × 3 ids)

#### Scenario: sin el permiso, un id mal formado es 403

- **GIVEN** un Admin sin la clave de la ruta
- **WHEN** la misma ruta recibe un id mal formado
- **THEN** HTTP 403
- _Verificación pytest:_ `test_area_routes_malformed_id_without_permission_returns_403`

#### Scenario: ninguna ruta nueva puede volver a tipar un id como str

- **GIVEN** la tabla de rutas real de la app
- **WHEN** se recorren los parámetros `*_id` de las rutas de esos dos routers
- **THEN** todos son `uuid.UUID`, y se recorrieron al menos 13
- _Verificación pytest:_ `test_no_area_or_roles_route_types_an_id_path_param_as_str` y
  `test_matrix_sensitivity_code_matches_the_matrix_map` (`tests/unit/test_areas_router.py`)

### Requirement: una-escritura-de-grants-en-carrera-con-el-borrado-del-area-es-404

Los tres `PUT` que escriben grants —`.../content-access/{target_area_id}/{sensitivity}` de un Nivel,
`/admin/content-access/{target_area_id}/{sensitivity}` y `.../levels/{level_number}/platform-permissions`—
leen el Nivel y el Área destino **sin bloqueo** y después insertan. Si `DELETE /areas/{area_id}`
confirma en ese intervalo, o mientras el chequeo de FK del `INSERT` espera su `FOR UPDATE`, el `INSERT`
viola una FK. Esa violación MUST responder **404** `application/problem+json`, y MUST NOT responder 500,
**sólo** si es un `23503` sobre una de estas restricciones:

| Ruta | Restricciones |
|---|---|
| content-access de un Nivel | `level_area_access_area_id_org_id_fkey`, `level_area_access_subject_level_id_org_id_fkey` |
| content-access del Admin | `level_area_access_area_id_org_id_fkey` |
| platform-permissions | `platform_permission_grants_subject_level_id_org_id_fkey` |

Cualquier otra violación de integridad —otra FK, unicidad, un `CHECK`, o una FK sin nombre— MUST seguir
siendo un 500. El `try` MUST envolver a la transacción, de modo que cuando se responde el 404 ya hizo
rollback y no quedó nada escrito. El nombre de la restricción MUST NOT llegar al cliente.

Se descartó bloquear las lecturas con `FOR KEY SHARE`: con destino el Área propia se interbloquea con
el borrado, que bloquea el Área antes que sus Niveles mientras esta escritura bloquearía el Nivel antes
que el Área.

#### Scenario: la escritura de un grant en carrera con el borrado responde 404

- **GIVEN** un `DELETE /areas/{id}` detenido después de su último `FOR UPDATE`
- **WHEN** un `PUT` de content-access (con el Área borrada como destino, o como dueña del Nivel sujeto),
  de content-access del Admin (con su grant previo revocado, para que el `INSERT` ocurra) o de
  platform-permissions aparece esperando un bloqueo (`wait_event_type = 'Lock'`, leído desde una
  conexión `AUTOCOMMIT`) y el borrado confirma
- **THEN** el borrado responde 204 y el `PUT` responde 404 sin el nombre de la restricción
- _Verificación pytest (integración):_ `test_put_level_content_access_racing_an_area_delete_returns_404_not_500`
  (`target` y `subject`), `test_put_admin_content_access_racing_an_area_delete_returns_404_not_500` y
  `test_put_level_platform_permissions_racing_an_area_delete_returns_404_not_500`
  (`tests/integration/test_area_deletion.py`)

#### Scenario: otra violación de integridad sigue siendo 500

- **GIVEN** el `INSERT` de cualquiera de los tres `PUT` levanta `23505`, `23514`, un `23503` sobre otra
  restricción o un `23503` sin nombre
- **WHEN** se responde
- **THEN** HTTP 500; y cada restricción de la tabla, levantada sola, responde 404
- _Verificación pytest:_ `test_put_content_access_reraises_a_non_foreign_key_integrity_error` y
  `test_put_grant_maps_a_vanished_reference_to_404` (`tests/unit/test_areas_router.py`)

## MODIFIED Requirements

### Requirement: delete-areas-rechaza-si-el-area-esta-en-uso

> **Decisión del usuario (2026-09-25), ya no un supuesto.** El borrado de un Área se **bloquea, no
> se cascadea**, ante cualquier vínculo real. La única excepción son las subáreas **sin** usuarios:
> son un dato informativo (`areas-folders-levels §subareas-son-informativas`) y se borran junto con
> el Área. La nota anterior ("Bloquea a `sdd-tasks`… preguntarle a Tekiio") queda resuelta por esta
> decisión.

> **Decisión del usuario (2026-09-28): los accesos no bloquean.** Las filas de `level_area_access`
> son **configuración, no contenido**: dejan de ser un motivo de rechazo y se borran junto con el
> Área. En este modelo un rol es un Área con sus 3 Niveles fijos, así que "eliminar un rol" es
> eliminar el Área; las Áreas de la carga inicial traen accesos configurados en sus Niveles y, antes
> de esta decisión, borrarlas exigía apagar a mano todos los accesos de los 3 Niveles.

`DELETE /areas/{area_id}` MUST autorizar con `require_org(crear_editar_eliminar_areas)`. Un
`area_id` inexistente o no visible bajo RLS MUST responder **404**, antes de evaluar cualquier eje.

MUST responder **409**, sin borrar nada, si el Área está en uso por cualquiera de estos ejes. Si
aplica más de uno, el `code` MUST ser el del **primero** en este orden:

| # | `code` | El Área está en uso si… |
|---|---|---|
| 1 | `usuario_asignado` | algún usuario tiene como Nivel uno de los 3 Niveles del Área |
| 2 | `subarea_con_usuarios` | algún usuario tiene como subárea una subárea del Área |
| 3 | `carpeta_drive` | alguna de sus 3 carpetas tiene un link de Drive guardado (verificado o no) |
| 4 | `documentos` | existe algún documento en sus carpetas, **activo o borrado lógicamente** |
| 5 | `sincronizacion` | existe estado o historial de sincronización de Drive que nombra alguna de sus carpetas (incluida la carpeta de origen de un documento suspendido) |
| 6 | `conversaciones` | existe alguna conversación que nombra una de sus carpetas o que tiene al Área como scope `area`, **de cualquier dueño** |

**Ninguna** fila de `level_area_access` es un eje: ni las del sujeto Admin, ni las cuyo sujeto es un
Nivel del Área, ni las de un Nivel de **otra** Área cuyo destino es el Área. Los valores
`acceso_propio` y `acceso_cruzado` MUST NOT existir en el conjunto cerrado del `code`.

**Contrato del 409.** El cuerpo MUST ser `application/problem+json` con
`type="https://mobeats.io/problems/area-in-use"`, `status=409`, un `detail` **fijo** (el mismo para
todos los ejes) y el miembro de extensión `code` con un valor del conjunto cerrado de la tabla más
`en_uso` (siete valores). MUST NOT incluir conteos, ids, nombres de usuario ni de conversación, ni el nombre de una
restricción de la base.

**Red de seguridad.** Si la evaluación de los ejes no ve un vínculo y el borrado lo encuentra por
integridad referencial, MUST responder 409 con el mismo contrato y MUST NOT responder 500: una
violación de la FK de `conversations` hacia las carpetas o hacia el Área MUST responder
`code="conversaciones"` (las conversaciones son visibles sólo para su dueño, así que la evaluación
no ve las ajenas); cualquier otra violación de FK MUST responder `code="en_uso"`. En ambos casos no
queda nada borrado.

**Concurrencia.** Una escritura concurrente que cree un vínculo MUST NOT terminar ni en un Área
borrada con el vínculo huérfano ni en un 500: o el borrado responde 409, o el vínculo falla.

Si ningún eje aplica, MUST borrar en la misma transacción el Área, sus 3 carpetas, sus 3 Niveles,
sus subáreas (todas sin usuarios a esta altura), las filas de `platform_permission_grants` de esos
Niveles y **toda** fila de `level_area_access` que cumpla alguna de estas dos condiciones, y
responder 204:

- su sujeto es uno de los 3 Niveles del Área, sea cual sea su destino (el Área misma u otra); o
- su destino es el Área, sea cual sea su sujeto (el Admin o un Nivel de otra Área).

Las filas de `level_area_access` de un Nivel de otra Área cuyo destino **no** es el Área MUST NOT
tocarse, ni las del Admin sobre otras Áreas. Las filas cuyo sujeto es un Nivel del Área MUST
borrarse **antes** que los Niveles: la FK `level_area_access → area_levels` no declara `ON DELETE`.

**Qué pierde el usuario (declarado).** El borrado elimina configuración de **otras** Áreas: los
accesos que sus Niveles tenían sobre el Área borrada. No se recuperan al volver a crear un Área con
el mismo nombre. Ningún usuario pierde acceso resuelto a contenido que siga existiendo: nadie tiene
asignado un Nivel del Área (eje 1) y sus carpetas no tienen documentos (eje 4). La confirmación de
la UI MUST avisarlo (`areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo`).

**Oráculo declarado.** `code="conversaciones"` revela a quien tiene
`crear_editar_eliminar_areas` que existe al menos una conversación de alguien sobre el Área; no
revela cuántas, de quién ni su contenido. Se acepta: es el motivo que el usuario necesita para
entender el rechazo.

(Previously: ocho ejes, con `acceso_propio` y `acceso_cruzado` en las posiciones 2 y 3, y el
borrado sólo alcanzaba las filas de `level_area_access` del sujeto Admin sobre el Área. Antes de
eso: tres ejes —usuario asignado, acceso propio, acceso cruzado—, 409 sin motivo legible
(`detail` enmascarado como `"Conflict."`), sin borrar subáreas —un Área con cualquier subárea
terminaba en 500— y sin red de seguridad: contenido, sync o conversaciones terminaban en 500.)

#### Scenario: borrar un Área sin ningún uso responde 204 y no deja rastro

- **GIVEN** un Área recién creada, sin usuarios asignados y sin ninguna fila de `level_area_access`
  que la mencione salvo las del Admin
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y el Área, sus carpetas, sus Niveles y los grants del Admin sobre ella ya no existen
- _Verificación pytest:_ `test_delete_areas_without_use_returns_204` (`test_areas_write_surface.py`) — EXISTENTE

#### Scenario: los accesos de nivel se borran con el Área, y sólo ésos

- **GIVEN** un Área `T` con un acceso de su Nivel 1 hacia `T` y uno de su Nivel 2 hacia otra Área
  `M`; un acceso de un Nivel de `M` hacia `T`; un acceso de ese mismo Nivel de `M` hacia una tercera
  Área `F`, y uno de otro Nivel de `M` hacia `M`; y las filas del Admin sobre las tres Áreas
- **WHEN** `DELETE /areas/{T}`, como `mobeats_app` bajo RLS
- **THEN** HTTP 204, y de `level_area_access` desaparecen **exactamente** los tres primeros accesos y
  las 3 filas del Admin sobre `T`
- **AND** siguen existiendo los accesos de `M` hacia `F` y hacia `M`, y las 6 filas del Admin sobre
  `M` y `F`
- _Verificación pytest (integración):_
  `test_delete_areas_deletes_the_level_grants_of_its_levels_and_those_targeting_it`
  (`test_areas_write_surface.py`)

#### Scenario: con accesos y un eje que sigue bloqueando, gana el eje y no se borra ningún acceso

- **GIVEN** un Área con un acceso propio, un acceso de otra Área que la apunta y un usuario asignado
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="usuario_asignado"`, y el conjunto de filas de `level_area_access` de
  la organización es idéntico al de antes
- _Verificación pytest (integración):_
  `test_delete_areas_with_grants_is_still_blocked_by_a_remaining_axis_and_keeps_them`
  (`test_areas_write_surface.py`)

#### Scenario: un Área con subáreas sin usuarios se borra junto con ellas

- **GIVEN** un Área sin uso con dos subáreas y ningún usuario apuntando a ellas
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y ni el Área ni sus dos subáreas existen
- _Verificación pytest:_ `test_delete_areas_deletes_its_subareas_without_users`

#### Scenario: cada eje bloquea con su propio code y no borra nada

- **GIVEN** un Área cuyo único vínculo es el del eje `E` de la tabla (uno por caso, los seis)
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code = E`, y el Área, sus carpetas, sus Niveles y sus subáreas siguen existiendo
- _Verificación pytest (integración, uno por eje):_ `test_delete_areas_blocked_by_assigned_user`
  (EXISTENTE), `test_delete_areas_blocked_by_a_subarea_with_users`,
  `test_delete_areas_blocked_by_a_linked_drive_folder`, `test_delete_areas_blocked_by_documents_even_soft_deleted`,
  `test_delete_areas_blocked_by_sync_state_or_history`, `test_delete_areas_blocked_by_an_own_conversation_in_its_folder`,
  `test_delete_areas_blocked_by_an_area_scoped_conversation`

#### Scenario: con varios ejes, gana el de mayor prioridad

- **GIVEN** un Área con un usuario asignado, un link de Drive y un documento
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="usuario_asignado"`
- **AND** sin el usuario, el mismo caso responde `code="carpeta_drive"`
- _Verificación pytest:_ `test_delete_areas_reports_the_highest_priority_reason`

#### Scenario: una conversación ajena, invisible para el admin, bloquea por la red de seguridad

- **GIVEN** un Área cuya carpeta `P` es nombrada por una conversación de **otro** usuario, y otra
  Área con una conversación ajena de scope `area`
- **WHEN** el admin hace `DELETE /areas/{id}` sobre cada una
- **THEN** HTTP 409 con `code="conversaciones"` en las dos, sin 500, y nada fue borrado
- _Verificación pytest (integración, `mobeats_app` + RLS real):_
  `test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key`

#### Scenario: una violación de FK no mapeada responde en_uso, nunca 500

- **GIVEN** una violación de FK durante el borrado cuya restricción no es de `conversations`
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="en_uso"` y el `detail` fijo, sin el nombre de la restricción
- _Verificación pytest:_ `test_delete_areas_maps_an_unknown_foreign_key_violation_to_en_uso`

#### Scenario: el 409 lleva el type propio y un code del conjunto cerrado por HTTP

- **GIVEN** un Área bloqueada por cualquier eje
- **WHEN** `DELETE /areas/{id}` a través de la app con sus handlers registrados
- **THEN** HTTP 409, `type="https://mobeats.io/problems/area-in-use"`, `code` en el conjunto cerrado
- **AND** el cuerpo no contiene ningún número ni ningún id
- **AND** el conjunto cerrado tiene siete valores, en el orden de la tabla más `en_uso`, sin
  `acceso_propio` ni `acceso_cruzado`
- _Verificación pytest:_ `test_area_in_use_error_maps_to_409_with_its_type_and_code`
  (`tests/unit/test_rfc7807_handlers.py`; quitar el registro del handler MUST ponerlo en rojo) y
  `test_area_in_use_priority_lists_the_six_axes_in_spec_order` (`tests/unit/services/test_area_deletion.py`)

#### Scenario: las filas del Área quedan bloqueadas antes de evaluar los ejes

- **GIVEN** un Área sin uso
- **WHEN** `DELETE /areas/{id}` mientras se registran las sentencias SQL de la transacción
- **THEN** la sentencia que bloquea el Área, sus Niveles, sus subáreas y sus carpetas precede a la
  evaluación de los ejes y a todo `DELETE`
- _Verificación pytest (integración):_ `test_delete_areas_locks_its_rows_before_evaluating_use`
  (listener `before_cursor_execute`; la concurrencia real queda cubierta además por la red de seguridad)

#### Scenario: un area_id inexistente es 404, no 409

- **GIVEN** un administrador con el permiso
- **WHEN** `DELETE /areas/{id}` con un id que no existe
- **THEN** HTTP 404
- _Verificación pytest:_ `test_delete_areas_unknown_id_returns_404_not_409` (`test_areas_write_surface.py`) — EXISTENTE

#### Scenario: un area_id mal formado es 422, no 500

- **GIVEN** un administrador con el permiso
- **WHEN** `DELETE /areas/{id}` con un id que no es UUID
- **THEN** HTTP 422 que nombra `area_id`, sin abrir una sesión de base de datos
- _Verificación pytest:_ `test_delete_areas_malformed_area_id_returns_422_without_touching_the_database`
  (`tests/unit/test_areas_router.py`). El resto de las rutas con id en el path sigue la misma regla:
  `los-ids-de-ruta-de-areas-y-roles-son-uuid-en-el-borde`.

#### Scenario: un escritor concurrente espera los bloqueos del borrado

- **GIVEN** un `DELETE /areas/{id}` detenido después de su último `FOR UPDATE`, con la transacción abierta
- **WHEN** otra transacción, como `mobeats_app` bajo RLS, asigna un usuario a un Nivel de esa Área
- **THEN** esa transacción aparece esperando un bloqueo (`wait_event_type = 'Lock'` en
  `pg_stat_activity`, leído desde una conexión `AUTOCOMMIT`)
- **AND** si el borrado confirma (204), la asignación termina en violación de FK y ningún usuario
  queda en un Nivel inexistente; si el borrado se rechaza (409), la asignación se completa
- _Verificación pytest (integración):_ `test_delete_areas_makes_a_concurrent_writer_wait_for_its_row_locks`
  (`tests/integration/test_area_deletion.py`; quitar el `FOR UPDATE` MUST ponerlo en rojo)

### Requirement: subareas-crud-sin-impacto-de-acceso

`POST /areas/{area_id}/subareas` MUST autorizar con `require_org(crear_editar_subareas)`, aceptar
`{name: string}` y crear la Sub-área bajo esa Área. `PATCH /subareas/{subarea_id}` MUST autorizar
con el mismo permiso y aceptar únicamente `{name: string}` (UC-A3: alta y edición de nombre,
ninguna otra cosa). Un `area_id` o `subarea_id` inexistente o no visible bajo RLS MUST responder
404 en ambos.

**409 sólo para el nombre repetido.** `POST /areas/{area_id}/subareas` MUST responder 409 únicamente
ante la violación de unicidad `(org_id, area_id, name)` (SQLSTATE `23505`). Si el Área se borra entre
la lectura y el `INSERT` —un `DELETE /areas` concurrente—, la violación de la FK
`subareas_area_id_org_id_fkey` (`23503`) MUST responder **404**, no 409: no hay ningún nombre repetido
que buscar. Cualquier otra violación de integridad MUST seguir siendo un 500 y MUST NOT disfrazarse de
409 ni de 404. (Previously: todo `IntegrityError` del alta respondía 409 "ya existe una subárea con ese
nombre", también la carrera con el borrado del Área.)

`DELETE /subareas/{subarea_id}` MUST autorizar con el mismo permiso y MUST responder 204,
consistente con `subareas-son-informativas` (`areas-folders-levels`): borrar una Sub-área MUST NOT
cambiar ningún acceso resuelto. Cualquier usuario cuyo `subarea_id` apunte a la fila borrada MUST
quedar con `subarea_id = NULL` — nunca con una referencia colgante, y nunca bloqueando el borrado
por ese motivo (a diferencia de `DELETE /areas`, acá no hay grant que perder).

#### Scenario: crear una Sub-área devuelve 201

- **GIVEN** un administrador con `crear_editar_subareas` y el Área `Tecnología`
- **WHEN** `POST /areas/{id}/subareas` con `{"name": "Infraestructura"}`
- **THEN** HTTP 201 y la Sub-área queda creada bajo esa Área
- _Verificación pytest:_ `test_subareas_crud_create_returns_201` (`test_areas_write_surface.py`) — comparte propiedad con
  `test_post_subareas_creates_subarea_under_area`

#### Scenario: editar el nombre de una Sub-área devuelve 200

- **GIVEN** una Sub-área existente
- **WHEN** `PATCH /subareas/{id}` con `{"name": "Plataforma"}`
- **THEN** HTTP 200 y el nombre queda persistido
- _Verificación pytest:_ `test_subareas_crud_patch_returns_200` (`test_areas_write_surface.py`) — comparte propiedad con
  `test_patch_subareas_renames_the_subarea`

#### Scenario: borrar una Sub-área limpia la referencia de sus usuarios sin tocar su acceso

- **GIVEN** un usuario con `subarea_id` apuntando a una Sub-área, y su conjunto de accesos resuelto
- **WHEN** `DELETE /subareas/{id}`
- **THEN** HTTP 204, `GET /users` muestra a ese usuario con `subarea_id: null`
- **AND** su conjunto de accesos resuelto es idéntico antes y después del borrado
- _Verificación pytest:_ `test_subareas_crud_delete_clears_user_reference_without_touching_access` —
  comparte propiedad con `test_delete_subareas_clears_user_reference_without_changing_access`
  (`test_areas_write_surface.py`). **Corrección:** la cita previa apuntaba a
  `test_subarea_crud_does_not_change_resolved_access` (`areas-folders-levels`), que describe el
  escenario de CREAR/EDITAR una Sub-área, no el de BORRARLA — ese test no existe en el código y el
  escenario que sí cubre la propiedad de borrado es este

#### Scenario: sin el permiso, los tres verbos responden 403

- **GIVEN** un administrador sin `crear_editar_subareas`
- **WHEN** `POST`/`PATCH`/`DELETE` sobre Sub-áreas
- **THEN** HTTP 403 en los tres casos
- _Verificación pytest:_ `test_subareas_crud_without_permission_returns_403`
  (parametrizado sobre los 3 verbos)

#### Scenario: la subárea creada en carrera con el borrado del Área es 404, no 409

- **GIVEN** un `DELETE /areas/{id}` detenido con sus bloqueos tomados
- **WHEN** `POST /areas/{id}/subareas` espera esos bloqueos en su `INSERT` y el borrado confirma
- **THEN** el borrado responde 204 y el alta responde 404 `application/problem+json`, sin el nombre de
  la restricción
- _Verificación pytest (integración):_ `test_create_subarea_racing_an_area_delete_returns_404_not_409`
  (`tests/integration/test_area_deletion.py`); por unidad, `test_create_subarea_racing_an_area_delete_is_404_not_409`,
  `test_create_subarea_duplicate_name_is_409` y `test_create_subarea_reraises_any_other_integrity_error`
  (`tests/unit/test_areas_router.py`)

### Requirement: put-carpetas-vincula-o-cambia-el-link-de-drive

`PUT /areas/{area_id}/folders/{sensitivity}/link` MUST autorizar con
`require_org(vincular_carpetas_drive)`, aceptar `{drive_link: string}` con `sensitivity` en
`{P, R, C}`, y MUST **validar que el link sea accesible en Drive antes de persistirlo**: "accesible"
significa que la service account tiene **lectura efectiva** sobre la carpeta (UC-A2, decisión D5 del
ciclo `drive-shared-drive-sync`). Si la verificación falla, el endpoint MUST responder error en
formato `application/problem+json` y la carpeta MUST quedar **exactamente como estaba** — sin link
nuevo, y sin perder el link previo si ya tenía uno.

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

**Contrato del rechazo.** Cuando la verificación falla, el cuerpo MUST llevar
`type="https://mobeats.io/problems/drive-link-rejected"`, un `detail` **fijo** por motivo y el miembro
de extensión `code` con un valor de este conjunto cerrado:

| `code` | HTTP | Qué pasó |
|---|---|---|
| `not_parseable` | 422 | el texto no es un link de carpeta de Drive |
| `not_found` | 422 | la carpeta no existe o la service account no la ve |
| `access_denied` | 422 | la service account no tiene lectura sobre la carpeta |
| `credential_error` | 503 | falló la credencial propia: el link puede estar bien |
| `unavailable` | 503 | Drive no respondió (5xx, timeout, cuota); también el respaldo de un error de Drive sin clasificar |

422 significa que el cliente puede arreglar el link; 503, que no se pudo averiguar. El cuerpo MUST NOT
llevar el texto de Drive ni nada de la credencial. El rechazo MUST responderse con un handler propio y
MUST NOT pasar por el handler genérico de `HTTPException`, cuyo enmascaramiento del `detail` (422/503
llegan como `"HTTP Error"`) no se modifica. El frontend MUST traducir `code` a texto propio y MUST NOT
mostrar el `detail`; un `code` desconocido MUST mostrar el texto genérico. La `sensitivity` es un
`Literal["P","R","C"]` del path: su 422 lo produce la validación del borde y MUST nombrar el campo.
(Previously: `HTTPException(422|503)` con un texto en español que el handler genérico reemplazaba por
`"HTTP Error"` —hallazgo 63—, y el modal mostraba "HTTP 422: HTTP Error".)

**Un solo mapeo, sobre el rechazo original.** Los modales "Vincular carpeta" y "Editar carpeta"
MUST recibir el rechazo tal como lo produjo el cliente HTTP —con `status`, `problem` y la marca
`timeout`—: el contenedor MUST NOT envolverlo en un error nuevo, porque eso vuelve inalcanzable todo
mapeo. El texto lo arma un único módulo, por `type`: `drive-link-rejected` → el texto de su `code`;
`drive-folder-already-linked` → el texto de §put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada
(nombra Área y sensibilidad); sin respuesta (timeout) → *"No pudimos confirmar si el enlace se
guardó. Revisá la carpeta antes de volver a intentar."*, porque el vínculo pudo haberse guardado y
MUST NOT decirse que falló; cualquier otro error, incluido un 409 con otro `type`, → el texto
genérico del modal. (Previously: `AreaDetail` reemplazaba todo rechazo por "No se pudo vincular la
carpeta. Intentá de nuevo." —RELIABILITY-001—, así que ni el `code` ni el 409 ni el timeout
llegaban al modal.)

> **Scenario retirado el 2026-09-16** (ciclo `drive-shared-drive-sync`, tarea 2.4): *"no valida
> accesibilidad de Drive — declarado, no un bug"*. Su verificador
> `test_put_folder_link_does_not_call_drive_to_validate_the_link` existía y estaba vivo (la
> anotación "a crear" del spec estaba rancia); se **invirtió** a
> `test_put_folder_link_calls_drive_to_validate_the_link`. La prosa del requirement se reemplazó en
> el mismo commit: retirar sólo el scenario habría dejado vivo el `MUST NOT validar que el link sea
> accesible` de este mismo párrafo, o sea un delta parcial — el corpus igual de contradictorio, con
> la firma de haberlo arreglado.

#### Scenario: vincular una carpeta sin vínculo previo devuelve 200

- **GIVEN** el Área `Tecnología` con la carpeta `C` sin vincular, y un link legible por la service account
- **WHEN** `PUT /areas/{id}/folders/C/link` con `{"drive_link": "https://drive.google.com/..."}`
- **THEN** HTTP 200, y `GET /areas` refleja `folders_linked_count` incrementado en 1 para esa Área
- _Verificación pytest:_ `test_put_folder_link_creates_link_without_previous_value`
  (`test_areas_write_surface.py`) — inyecta un doble de `DrivePort` accesible y afirma que la
  verificación ocurrió

#### Scenario: cambiar el link de una carpeta ya vinculada no está restringido

- **GIVEN** la carpeta `C` ya vinculada a un link, y un link nuevo legible por la service account
- **WHEN** `PUT /areas/{id}/folders/C/link` con un link distinto
- **THEN** HTTP 200, y el link queda actualizado — `folders_linked_count` no cambia (ya contaba)
- _Verificación pytest:_ `test_put_folder_link_changes_an_already_linked_folder`
  (`test_areas_write_surface.py`): afirma además que los **dos** links pasaron por la verificación,
  no sólo el primero

#### Scenario: el link se verifica contra Drive antes de persistirse

- **GIVEN** un `drive_link` legible por la service account
- **WHEN** `PUT /areas/{id}/folders/P/link` responde 200
- **THEN** hubo exactamente una resolución del link contra el `DrivePort`
- _Verificación pytest:_ `test_put_folder_link_calls_drive_to_validate_the_link`
  (`test_areas_write_surface.py`)

#### Scenario: un link inaccesible para la service account NO se guarda

- **GIVEN** un `drive_link` sintácticamente válido sobre una carpeta que la service account no puede leer
- **WHEN** `PUT /areas/{id}/folders/P/link`
- **THEN** la respuesta es un error `application/problem+json`
- **AND** `GET /areas/{id}` muestra esa carpeta con `drive_link: null` y `linked: false`
- _Verificación pytest:_ `test_put_folder_link_rejects_a_link_the_service_account_cannot_read`
  (`test_areas_write_surface.py`)

#### Scenario: un link inaccesible no destruye el vínculo previo

- **GIVEN** la carpeta `R` ya vinculada y funcionando
- **WHEN** `PUT /areas/{id}/folders/R/link` con un link inaccesible
- **THEN** la respuesta es un error
- **AND** `GET /areas/{id}` sigue mostrando el link ANTERIOR intacto
- _Verificación pytest:_ `test_put_folder_link_failure_preserves_the_previous_link`
  (`test_areas_write_surface.py`)

#### Scenario: al vincular se persiste la identidad resuelta de la carpeta

- **GIVEN** un link accesible que resuelve a una unidad compartida y una carpeta concretas
- **WHEN** `PUT /areas/{id}/folders/C/link` responde 200
- **THEN** la carpeta queda con `driveId` y `folderId` persistidos y no vacíos
- _Verificación pytest:_ `test_put_folder_link_persists_the_resolved_drive_and_folder_identity`
  (`test_areas_write_surface.py`)

#### Scenario: la verificación se degrada a advertencia por configuración

- **GIVEN** `DRIVE_LINK_VALIDATION_ENFORCED` apagado y un link que Drive rechaza
- **WHEN** `PUT /areas/{id}/folders/P/link`
- **THEN** HTTP 200 y el link queda guardado sin identidad resuelta, con una advertencia en el log
- **AND** no se encola ninguna sincronización — sin identidad no hay carpeta que el job pueda leer
- _Verificación pytest:_ `test_put_folder_link_degrades_to_a_warning_when_validation_is_not_enforced`
  (`test_areas_write_surface.py`)

#### Scenario: una sensitivity fuera de P/R/C es 422 sin tocar Drive

- **GIVEN** un administrador con el permiso
- **WHEN** `PUT /areas/{id}/folders/X/link`
- **THEN** HTTP 422 cuyo `detail` nombra `sensitivity`
- **AND** no se realizó ninguna llamada a Drive
- _Verificación pytest:_ `test_put_folder_link_invalid_sensitivity_returns_422`
  (`test_areas_write_surface.py`)

#### Scenario: el rechazo de Drive lleva un type propio y un code cerrado

- **GIVEN** cada uno de los cinco errores tipados de Drive (`DriveLinkNotParseable`, `DriveNotFound`,
  `DriveAccessDenied`, `DriveCredentialError`, `DriveUnavailable`)
- **WHEN** `PUT /areas/{id}/folders/R/link`
- **THEN** 422, 422, 422, 503 y 503, con `type="https://mobeats.io/problems/drive-link-rejected"` y
  `code` igual a `not_parseable`, `not_found`, `access_denied`, `credential_error` y `unavailable`
- **AND** el cuerpo no contiene el texto que levantó Drive
- _Verificación pytest:_ `test_put_folder_link_drive_rejection_carries_type_and_code`
  (`test_areas_write_surface.py`, integración, 5 casos) y
  `test_drive_link_rejected_error_maps_to_its_status_type_and_code` (`tests/unit/test_rfc7807_handlers.py`;
  quitar el registro del handler MUST ponerlo en rojo)

#### Scenario: los modales de carpeta explican el rechazo con el code

- **GIVEN** un rechazo con `code="access_denied"` (o `unavailable` en el modal de edición)
- **WHEN** el Admin envía el link desde "Vincular carpeta" o "Editar carpeta"
- **THEN** el aviso dice el motivo en español y no contiene "HTTP Error"
- **AND** un `code` desconocido, o un `code` bajo otro `type`, muestra el texto genérico
- _Verificación vitest:_ `test_area_detail_link_folder_shows_the_reason_drive_rejected_the_link` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_edit_folder_shows_the_reason_drive_rejected_the_link` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_link_folder_modal_shows_the_reason_drive_rejected_the_link` (`LinkFolderModal.test.tsx`)
- _Verificación vitest:_ `test_edit_folder_modal_shows_the_reason_drive_rejected_the_link` (`EditFolderModal.test.tsx`)
- _Verificación vitest:_ `test_drive_link_error_unknown_code_falls_back_to_the_generic_copy` (`driveLinkErrors.test.ts`)
- _Verificación vitest:_ `test_drive_link_error_ignores_a_code_under_another_problem_type` (`driveLinkErrors.test.ts`)

#### Scenario: el contenedor entrega al modal el rechazo original

- **GIVEN** el detalle de un Área con el hook real de vinculación y el cliente HTTP rechazando el `PUT`
- **WHEN** el Admin envía "Vincular carpeta" o "Editar carpeta"
- **THEN** el aviso es el del `type` y el `code` del rechazo, no "No se pudo vincular la carpeta.
  Intentá de nuevo." — volver a envolver el rechazo en el contenedor MUST ponerlo en rojo
- _Verificación vitest:_ `test_area_detail_link_folder_shows_the_reason_drive_rejected_the_link` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_edit_folder_shows_the_reason_drive_rejected_the_link` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_link_folder_other_errors_keep_the_generic_message` (`AreaDetail.test.tsx`)

#### Scenario: la carpeta de Drive ya vinculada se explica en los dos modales

- **GIVEN** el 409 `drive-folder-already-linked` con `linked_area_name: "Ventas"` y
  `linked_sensitivity: "confidencial"`
- **WHEN** el Admin envía "Vincular carpeta" o "Editar carpeta"
- **THEN** el aviso dice "Esa carpeta de Drive ya está vinculada a Ventas — Confidencial. Una carpeta
  de Drive solo puede estar vinculada una vez: usá otra carpeta." y no dice "Intentá de nuevo"
- **AND** un 409 con otro `type` muestra el texto genérico (por `type`, nunca por `status`)
- _Verificación vitest:_ `test_area_detail_link_folder_duplicate_names_where_the_drive_folder_is_linked` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_edit_folder_duplicate_names_where_the_drive_folder_is_linked` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_folder_link_error_wins_over_the_callers_fallback` (`driveLinkErrors.test.ts`)
- _Verificación vitest:_ `test_folder_link_error_maps_by_type_not_by_status` (`driveLinkErrors.test.ts`)

#### Scenario: sin respuesta, el modal no afirma que el vínculo falló

- **GIVEN** el `PUT` que vence por timeout, sin respuesta del servidor
- **WHEN** el Admin envía "Vincular carpeta" o "Editar carpeta"
- **THEN** el aviso dice "No pudimos confirmar si el enlace se guardó…" y no el texto genérico de
  fallo del modal
- _Verificación vitest:_ `test_area_detail_link_folder_timeout_says_it_could_not_confirm_the_save` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_edit_folder_timeout_says_it_could_not_confirm_the_save` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_drive_link_error_timeout_does_not_claim_the_link_was_not_saved` (`driveLinkErrors.test.ts`)
