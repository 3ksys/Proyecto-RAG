# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`.

Grep de `DELETE /areas`, "en uso", los ejes de bloqueo y la lista de Áreas en `openspec/specs/`: el
único texto normativo sobre el borrado de un Área es
`delete-areas-rechaza-si-el-area-esta-en-uso` (`:1488-1554`), y
`conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`
(`:1012`) nombra sus tres ejes en el inventario (se actualiza en el delta de esa capability). La
mención de `subareas-crud-sin-impacto-de-acceso` (`:1568`, "a diferencia de `DELETE /areas`") sigue
siendo cierta y no se toca. La línea `:32` es el mapa de procedencia: se actualiza al archivar, no
es normativa.

- **MODIFIED** `delete-areas-rechaza-si-el-area-esta-en-uso`: ocho ejes con prioridad, contrato
  `type`/`code`, borrado de subáreas sin usuarios, red de seguridad por restricción. Se copia entero.

## MODIFIED Requirements

### Requirement: delete-areas-rechaza-si-el-area-esta-en-uso

> **Decisión del usuario (2026-09-25), ya no un supuesto.** El borrado de un Área se **bloquea, no
> se cascadea**, ante cualquier vínculo real. La única excepción son las subáreas **sin** usuarios:
> son un dato informativo (`areas-folders-levels §subareas-son-informativas`) y se borran junto con
> el Área. La nota anterior ("Bloquea a `sdd-tasks`… preguntarle a Tekiio") queda resuelta por esta
> decisión.

`DELETE /areas/{area_id}` MUST autorizar con `require_org(crear_editar_eliminar_areas)`. Un
`area_id` inexistente o no visible bajo RLS MUST responder **404**, antes de evaluar cualquier eje.

MUST responder **409**, sin borrar nada, si el Área está en uso por cualquiera de estos ejes. Si
aplica más de uno, el `code` MUST ser el del **primero** en este orden:

| # | `code` | El Área está en uso si… |
|---|---|---|
| 1 | `usuario_asignado` | algún usuario tiene como Nivel uno de los 3 Niveles del Área |
| 2 | `acceso_propio` | existe una fila de `level_area_access` cuyo sujeto es un Nivel del Área |
| 3 | `acceso_cruzado` | existe una fila de `level_area_access` con área destino el Área y sujeto un Nivel de **otra** Área |
| 4 | `subarea_con_usuarios` | algún usuario tiene como subárea una subárea del Área |
| 5 | `carpeta_drive` | alguna de sus 3 carpetas tiene un link de Drive guardado (verificado o no) |
| 6 | `documentos` | existe algún documento en sus carpetas, **activo o borrado lógicamente** |
| 7 | `sincronizacion` | existe estado o historial de sincronización de Drive que nombra alguna de sus carpetas (incluida la carpeta de origen de un documento suspendido) |
| 8 | `conversaciones` | existe alguna conversación que nombra una de sus carpetas o que tiene al Área como scope `area`, **de cualquier dueño** |

Las filas de `level_area_access` cuyo sujeto es el Admin **no** son un eje: nacen con el Área y se
borran con ella.

**Contrato del 409.** El cuerpo MUST ser `application/problem+json` con
`type="https://mobeats.io/problems/area-in-use"`, `status=409`, un `detail` **fijo** (el mismo para
todos los ejes) y el miembro de extensión `code` con un valor del conjunto cerrado de la tabla más
`en_uso`. MUST NOT incluir conteos, ids, nombres de usuario ni de conversación, ni el nombre de una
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
Niveles y las filas de `level_area_access` del sujeto Admin sobre el Área, y responder 204.

**Oráculo declarado.** `code="conversaciones"` revela a quien tiene
`crear_editar_eliminar_areas` que existe al menos una conversación de alguien sobre el Área; no
revela cuántas, de quién ni su contenido. Se acepta: es el motivo que el usuario necesita para
entender el rechazo.

(Previously: tres ejes —usuario asignado, acceso propio, acceso cruzado—, 409 sin motivo legible
(`detail` enmascarado como `"Conflict."`), sin borrar subáreas —un Área con cualquier subárea
terminaba en 500— y sin red de seguridad: contenido, sync o conversaciones terminaban en 500.)

#### Scenario: borrar un Área sin ningún uso responde 204 y no deja rastro

- **GIVEN** un Área recién creada, sin usuarios asignados y sin ninguna fila de `level_area_access`
  que la mencione salvo las del Admin
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y el Área, sus carpetas, sus Niveles y los grants del Admin sobre ella ya no existen
- _Verificación pytest:_ `test_delete_areas_without_use_returns_204` (`test_areas_write_surface.py`) — EXISTENTE, se amplía con los grants del Admin

#### Scenario: un Área con subáreas sin usuarios se borra junto con ellas

- **GIVEN** un Área sin uso con dos subáreas y ningún usuario apuntando a ellas
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y ni el Área ni sus dos subáreas existen
- _Verificación pytest:_ `test_delete_areas_deletes_its_subareas_without_users` — **a crear** (hoy responde 500)

#### Scenario: cada eje bloquea con su propio code y no borra nada

- **GIVEN** un Área cuyo único vínculo es el del eje `E` de la tabla (uno por caso, los ocho)
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code = E`, y el Área, sus carpetas, sus Niveles y sus subáreas siguen existiendo
- _Verificación pytest (integración, uno por eje):_ `test_delete_areas_blocked_by_assigned_user`,
  `test_delete_areas_blocked_by_own_grant`, `test_delete_areas_blocked_by_cross_area_grant`
  (EXISTENTES, suman la aserción de `code`), `test_delete_areas_blocked_by_own_level_granted_to_another_area`
  (EXISTENTE, `acceso_propio`), `test_delete_areas_blocked_by_a_subarea_with_users`,
  `test_delete_areas_blocked_by_a_linked_drive_folder`, `test_delete_areas_blocked_by_documents_even_soft_deleted`,
  `test_delete_areas_blocked_by_sync_state_or_history`, `test_delete_areas_blocked_by_an_own_conversation_in_its_folder`,
  `test_delete_areas_blocked_by_an_area_scoped_conversation` — **a crear**

#### Scenario: con varios ejes, gana el de mayor prioridad

- **GIVEN** un Área con un usuario asignado, un link de Drive y un documento
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="usuario_asignado"`
- **AND** sin el usuario, el mismo caso responde `code="carpeta_drive"`
- _Verificación pytest:_ `test_delete_areas_reports_the_highest_priority_reason` — **a crear**

#### Scenario: una conversación ajena, invisible para el admin, bloquea por la red de seguridad

- **GIVEN** un Área cuya carpeta `P` es nombrada por una conversación de **otro** usuario, y otra
  Área con una conversación ajena de scope `area`
- **WHEN** el admin hace `DELETE /areas/{id}` sobre cada una
- **THEN** HTTP 409 con `code="conversaciones"` en las dos, sin 500, y nada fue borrado
- _Verificación pytest (integración, `mobeats_app` + RLS real):_
  `test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key` — **a crear**

#### Scenario: una violación de FK no mapeada responde en_uso, nunca 500

- **GIVEN** una violación de FK durante el borrado cuya restricción no es de `conversations`
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="en_uso"` y el `detail` fijo, sin el nombre de la restricción
- _Verificación pytest:_ `test_delete_areas_maps_an_unknown_foreign_key_violation_to_en_uso` — **a crear**

#### Scenario: el 409 lleva el type propio y un code del conjunto cerrado por HTTP

- **GIVEN** un Área bloqueada por cualquier eje
- **WHEN** `DELETE /areas/{id}` a través de la app con sus handlers registrados
- **THEN** HTTP 409, `type="https://mobeats.io/problems/area-in-use"`, `code` en el conjunto cerrado
- **AND** el cuerpo no contiene ningún número ni ningún id
- _Verificación pytest:_ `test_area_in_use_error_maps_to_409_with_its_type_and_code` — **a crear**
  (`tests/unit/test_rfc7807_handlers.py`; quitar el registro del handler MUST ponerlo en rojo)

#### Scenario: las filas del Área quedan bloqueadas antes de evaluar los ejes

- **GIVEN** un Área sin uso
- **WHEN** `DELETE /areas/{id}` mientras se registran las sentencias SQL de la transacción
- **THEN** la sentencia que bloquea el Área, sus Niveles, sus subáreas y sus carpetas precede a la
  evaluación de los ejes y a todo `DELETE`
- _Verificación pytest (integración):_ `test_delete_areas_locks_its_rows_before_evaluating_use` — **a crear**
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
  (`tests/unit/test_areas_router.py`). Las demás rutas `/areas/{area_id}` y `/subareas/{subarea_id}`
  siguen tipadas `str`: deuda declarada, fuera de este cambio.

#### Scenario: un escritor concurrente espera los bloqueos del borrado

- **GIVEN** un `DELETE /areas/{id}` detenido después de su último `FOR UPDATE`, con la transacción abierta
- **WHEN** otra transacción, como `mobeats_app` bajo RLS, asigna un usuario a un Nivel de esa Área
- **THEN** esa transacción aparece esperando un bloqueo (`wait_event_type = 'Lock'` en
  `pg_stat_activity`, leído desde una conexión `AUTOCOMMIT`)
- **AND** si el borrado confirma (204), la asignación termina en violación de FK y ningún usuario
  queda en un Nivel inexistente; si el borrado se rechaza (409), la asignación se completa
- _Verificación pytest (integración):_ `test_delete_areas_makes_a_concurrent_writer_wait_for_its_row_locks`
  (`tests/integration/test_area_deletion.py`; quitar el `FOR UPDATE` MUST ponerlo en rojo)
