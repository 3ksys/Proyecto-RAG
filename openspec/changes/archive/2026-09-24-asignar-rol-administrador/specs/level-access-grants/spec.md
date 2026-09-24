# Delta for level-access-grants

Base: `openspec/specs/level-access-grants/spec.md`.

- **MODIFIED** `el-admin-es-un-sujeto-de-la-misma-tabla-de-grants`: un escenario nuevo fija que el
  promovido alcanza las áreas del Admin **por las filas globales que ya existen**, sin que se siembre
  nada (`design.md`, "Multi-tenancy y RBAC"). El texto normativo no cambia. Se copia entero.
- **MODIFIED** `seis-permisos-de-administracion-con-minimo-no-destildable`: el texto decía que destildar
  el mínimo era *"el único camino de bloqueo total"* (`:253-254`). Con la promoción desde la UI existe un
  **segundo**: quitarle el rol al último Admin activo. La guarda de
  `api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto` lo cierra. Se copia entero.

## MODIFIED Requirements

### Requirement: el-admin-es-un-sujeto-de-la-misma-tabla-de-grants

El acceso total del Admin MUST implementarse como **filas de grant** sembradas en `true`, no como
un atajo en código (`if es_admin: ver_todo`). Los checkboxes de la pantalla de Admin MUST tener
consumidor real desde el día uno. Como Admin es un rol único y global (§3), MUST existir **un**
conjunto de accesos para todos los administradores, no uno por usuario: destildar un acceso MUST
afectar a todos los administradores a la vez.

Por default el Admin MUST tener acceso a todas las áreas en las 3 sensibilidades (§6.5.6,
resolución 1).

Como el conjunto es del rol y no de la persona, **cambiar el tipo de un usuario MUST NOT escribir
ninguna fila de grant**: un usuario promovido alcanza exactamente lo que alcanza cualquier otro
Admin, y uno al que se le quita el rol deja de alcanzarlo, sin sembrar ni borrar nada en
`level_area_access` ni en `platform_permission_grants`.
(Previously: el requirement no decía qué pasa con las filas cuando un usuario cambia de tipo; hasta
este cambio no había forma de cambiarlo.)

#### Scenario: destildar una sensibilidad al Admin cambia lo que el Admin recupera

- **GIVEN** un Admin con acceso por default a todas las áreas × `P`/`R`/`C`
- **AND** chunks `C` en el área `Tecnología`
- **WHEN** un Admin destilda `C` para `Tecnología` en la pantalla de configuración de Admin
- **AND** un administrador consulta sobre `Tecnología`
- **THEN** el conjunto de chunks devuelto NO contiene ningún chunk `C`
- _Verificación pytest:_ `test_unchecking_admin_sensitivity_changes_retrieved_chunks` — **a crear**. Es la prueba de que los checkboxes de Admin no son decorativos (riesgo R2).

#### Scenario: no existe un atajo que ignore los grants del Admin

- **GIVEN** un Admin al que se le borraron todas las filas de grant de contenido
- **WHEN** consulta sobre cualquier área
- **THEN** obtiene 0 chunks
- **AND** NO obtiene acceso total por su condición de administrador
- _Verificación pytest:_ `test_admin_without_grants_retrieves_nothing`
  (`tests/unit/services/test_access_resolution.py`) — verificado a nivel del resolver, cuyo
  `resolve_access` no toma `is_admin`: es la prueba de que el atajo no puede existir

#### Scenario: el cambio afecta a todos los administradores

- **GIVEN** dos usuarios administradores
- **WHEN** uno destilda un acceso de contenido del rol Admin
- **THEN** la resolución de accesos del otro administrador refleja el mismo cambio
- _Verificación pytest:_ `test_admin_grants_are_global_to_the_role`

#### Scenario: las filas de sujeto Admin llegan a la respuesta de identidad

- **GIVEN** filas de `subject_kind = 'admin'` en `level_area_access` y en
  `platform_permission_grants`
- **AND** un usuario resuelto con `is_admin` verdadero y sin Nivel asignado
- **WHEN** consulta su propia identidad
- **THEN** las áreas y sensibilidades de esas filas viajan en la respuesta, y el permiso de
  administración sembrado viaja ADEMÁS del mínimo
- **AND** un grant cuyo sujeto es un Nivel ajeno NO viaja
- _Verificación pytest:_ `test_me_response_reflects_the_admin_subject_grants`

> Este escenario existe porque la rama de sujeto Admin de las dos consultas de grants no tenía
> ninguna cobertura: borrar `OR (:is_admin AND subject_kind = 'admin')` de ambas dejaba 51 tests
> verdes. El único test de Admin que había no sembraba ninguna fila de sujeto `admin` — verificaba
> el permiso MÍNIMO, que el resolver concede como constante aunque la consulta no devuelva nada.
> La mitad negativa (el grant de Nivel ajeno que NO viaja) es lo que impide que un `OR true`
> satisfaga el escenario.

#### Scenario: un usuario promovido alcanza las áreas del Admin sin que se siembre nada

- **GIVEN** un Miembro de `Tecnología` y las filas globales de sujeto Admin de la organización
- **WHEN** se lo promueve por `PUT /users/{user_id}/admin`
- **THEN** el conteo de filas de `level_area_access` y de `platform_permission_grants` no cambió
- **AND** su identidad resuelta trae las áreas y sensibilidades de las filas de sujeto Admin, y ninguna de su Nivel anterior
- _Verificación pytest:_ `test_promoted_user_reaches_the_admin_areas_without_seeding_any_row` — **a crear** (integración)

---

### Requirement: seis-permisos-de-administracion-con-minimo-no-destildable

MUST existir **6** permisos de administración, exclusivos del rol Admin (§6.4):
crear/editar/eliminar áreas; vincular o cambiar carpetas de Drive; crear y editar sub-áreas;
configurar roles y permisos de cualquier área; crear/editar/desactivar usuarios; asignar
área/sub-área/nivel a cada usuario. Por default MUST venir todos activados.

**MUST existir un permiso mínimo no destildable**: el acceso a la pantalla de configuración de
permisos de Admin MUST NOT poder desactivarse, ni desde la UI ni por API. Sin esa garantía, un
Admin puede dejar el sistema sin forma de volver atrás (§5.7 + §6.4).

**Hay un segundo camino de bloqueo total, y MUST estar cerrado igual.** Desde que el rol se puede
quitar desde la UI, quitárselo al último Admin activo deja a la organización sin nadie que pueda
administrarla: el mismo bloqueo, por el eje del sujeto en vez del de la clave. La organización
MUST NOT quedar nunca con cero Admins activos por esa vía, tampoco bajo quitas concurrentes. Lo
cierra la guarda de `api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`. El §5.7 del PRD lo
plantea para destildar permisos; este es el mismo principio aplicado al segundo camino.
(Previously: el texto cerraba con *"(§5.7 + §6.4, que lo señala como el único camino de bloqueo
total)"*; era cierto mientras el tipo de sujeto no se podía cambiar por la aplicación.)

#### Scenario: destildar un permiso de administración lo desactiva para todos los admins

- **GIVEN** los 6 permisos de administración activados
- **WHEN** un Admin destilda `crear_editar_eliminar_areas`
- **AND** otro administrador intenta crear un área
- **THEN** la operación es rechazada con 403
- _Verificación pytest:_ comparte propiedad con `test_put_admin_permissions_disables_for_every_admin`
  (`test_roles_permissions_write_surface.py`): la fila que escribe es `subject_kind = 'admin'` sin
  columna por-usuario, así que "todos los admins" es un hecho estructural de la fila.

#### Scenario: el permiso mínimo no se puede destildar por API

- **GIVEN** el permiso mínimo de acceso a la pantalla de configuración de Admin, activado
- **WHEN** se envía por API directa una actualización que lo pone en `false`
- **THEN** la respuesta es un error explícito
- **AND** el permiso sigue activado
- _Verificación pytest:_ comparte propiedad con
  `test_put_admin_permissions_rejects_an_unknown_key_impersonating_the_minimum`
  (`test_roles_permissions_write_surface.py`): envía `configurar_roles_y_permisos: false` por API
  directa y verifica 422.

#### Scenario: el permiso mínimo no se dibuja como checkbox editable

- **GIVEN** la pantalla de configuración de Admin
- **WHEN** se renderiza la lista de permisos de administración
- **THEN** el control del permiso mínimo está deshabilitado o no es un checkbox
- _Verificación vitest:_ `the minimum admin permission is not togglable` — **a crear**

#### Scenario: aun con todo lo demás destildado, se puede volver a la pantalla de configuración

- **GIVEN** un Admin con los otros 5 permisos de administración destildados
- **WHEN** navega a la configuración de permisos de Admin
- **THEN** la pantalla carga y permite volver a activar permisos
- _Verificación pytest:_ `test_admin_config_screen_reachable_with_all_other_permissions_off`

#### Scenario: quitarle el rol al último Admin activo no deja a la organización sin administración

- **GIVEN** una organización con un solo Admin activo
- **WHEN** se intenta quitarle el rol, incluso por él mismo
- **THEN** la operación se rechaza y la organización conserva su Admin activo
- _Verificación pytest:_ comparte propiedad con
  `test_put_admin_role_demoting_the_last_active_admin_returns_409_and_changes_nothing` y
  `test_put_admin_role_concurrent_cross_demotions_leave_exactly_one_active_admin` (`api-endpoints`)
