# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`. Carril **Medio**. Fuente: OpenProject #55744 y el
diseño resuelto del orquestador. Contrato HTTP en
`api-endpoints §put-users-display-name-edita-el-nombre-de-un-usuario`.

**Relación con el requirement vecino.** `el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado`
no se modifica: su regla *"una acción exitosa MUST invalidar `["users"]` y cerrar el modal"* rige las
acciones de **su** tabla (Reenviar, Eliminar, Desactivar, Reactivar). Guardar el nombre **no** es una
de ellas y no cierra el modal (abajo). Su regla de *resultados viejos se descartan* ("toda acción del
modal") **sí** alcanza al guardado del nombre, y este requirement la repite con su propio escenario.

**Antecedente.** `EditUserModal` tuvo un campo "Nombre" editable que se retiró porque `PATCH /users/{id}`
no lo persistía y el botón "Guardar cambios" lo descartaba en silencio. Este requirement lo reintroduce
**con su propio guardado**, nunca como parte del formulario del sujeto.

## ADDED Requirements

### Requirement: el-modal-de-usuario-edita-el-nombre-con-su-propio-guardado

`EditUserModal` MUST ofrecer una sección "Nombre" con un campo de texto (el primitivo `TextField`)
inicializado con el `display_name` del usuario abierto, de 200 caracteres como máximo, y un botón
propio **"Guardar nombre"**, que llama a `PUT /users/{user_id}/display-name` con el valor recortado.

- La sección MUST estar disponible para todo estado (`pending`, `active`, `inactive`), para un objetivo
  administrador y para el propio usuario.
- "Guardar nombre" MUST estar **deshabilitado** cuando el valor recortado está vacío o es idéntico al
  `display_name` vigente.
- La sección MUST ser **independiente del formulario del sujeto**: editar el nombre MUST NOT habilitar
  "Guardar cambios", MUST NOT contar como cambio sin guardar para `hasUnsavedChanges`
  (`lib/users/userEditDirtyCheck.ts`) y "Guardar cambios" MUST NOT enviar el nombre. Un nombre editado
  y no guardado se descarta al cerrar el modal (hoy el modal no pide confirmación de descarte para
  ningún campo; este cambio no la agrega).
- **Éxito:** el modal MUST quedar **abierto**, mostrar "Nombre actualizado.", mostrar el nombre nuevo
  en su encabezado y tomarlo como el vigente (el botón vuelve a deshabilitarse). El estado del
  formulario del sujeto MUST NOT cambiar.
- **Error:** el modal MUST quedar abierto, conservar el valor escrito y mostrar el error dentro de la
  sección "Nombre" (`role="alert"`), con el mismo criterio genérico que la asignación de Área y Nivel:
  ninguna respuesta de la ruta lleva `code`.
- **Resultados viejos se descartan:** un resultado o un error que llega después de que el modal se
  cerró, se reabrió o se desmontó MUST NOT cambiar su estado ni mostrar nada.
- La copia de usuario MUST ir en voseo.

**Hook `useRenameUser`.** Su `onSuccess` MUST declararse **a nivel hook**, nunca por llamada, porque
debe sobrevivir al desmontaje, y MUST limitarse a dos efectos sin estado de componente ni avisos:
invalidar `["users"]` y, **solo si el renombrado es el propio llamante** (`claims.sub`, leído del store
al resolver, no capturado al lanzar), escribir el `display_name` de la **respuesta del `PUT`**
(`UserManagementItem`) como nombre de la sesión, para que el topbar y el saludo muestren el nombre
nuevo. Esa escritura MUST hacerse con una acción del store que cambia **solo** `claims.name` y nunca
el estado de autenticación (ni `status`, ni el token, ni el resto de `claims`), y MUST NOT hacer una
segunda petición de red (no relee `GET /me`): no agrega ningún modo de falla nuevo. Si el `PUT` falla,
la sesión no cambia. El renombre de **otro** usuario MUST NOT tocar el nombre de la sesión. Como el
efecto es de la sesión —que pertenece a la aplicación, no al modal—, MUST aplicarse aun si el modal o
la pantalla que lanzó la mutación ya se desmontó.

#### Scenario: la sección arranca con el nombre vigente y el botón deshabilitado

- **GIVEN** el modal abierto sobre un `pending`, un `active`, un `inactive` y un administrador
- **WHEN** se renderiza cada uno
- **THEN** cada uno muestra la sección "Nombre" con su `display_name`, un máximo de 200 caracteres y "Guardar nombre" deshabilitado
- _Verificación vitest:_ `test_edit_user_modal_name_section_starts_with_the_current_name_and_save_disabled` (`tests/unit/components/EditUserModal.test.tsx`) — a crear

#### Scenario: un valor vacío o igual al vigente no se puede guardar

- **GIVEN** el modal sobre un usuario llamado "Ana"
- **WHEN** el campo queda en `"   "` y, en otro caso, en `"  Ana  "`
- **THEN** "Guardar nombre" sigue deshabilitado en los dos
- _Verificación vitest:_ `test_edit_user_modal_save_name_is_disabled_for_a_blank_or_unchanged_trimmed_value` (`tests/unit/components/EditUserModal.test.tsx`) — a crear (mutante obligatorio: comparar sin recortar)

#### Scenario: guardar el nombre llama una vez con el valor recortado

- **GIVEN** el modal sobre un usuario llamado "Ana"
- **WHEN** se escribe `"  Ana María  "` y se toca "Guardar nombre"
- **THEN** el renombre se llama una vez con `"Ana María"` y la asignación de sujeto no se llama
- _Verificación vitest:_ `test_edit_user_modal_save_name_calls_rename_once_with_the_trimmed_value` (`tests/unit/components/EditUserModal.test.tsx`) — a crear

#### Scenario: editar el nombre no ensucia el formulario del sujeto

- **GIVEN** el modal sobre un Miembro con el formulario del sujeto sin cambios
- **WHEN** se edita el nombre sin guardarlo
- **THEN** "Guardar cambios" sigue deshabilitado y `hasUnsavedChanges` sigue en falso
- _Verificación vitest:_ `test_edit_user_modal_name_edits_do_not_count_as_unsaved_subject_changes` (`tests/unit/components/EditUserModal.test.tsx`) — a crear (mutante obligatorio: incluir el nombre en `hasUnsavedChanges`)

#### Scenario: un guardado exitoso deja el modal abierto con el nombre nuevo

- **GIVEN** el modal sobre "Ana" con un cambio de Nivel sin guardar
- **WHEN** se guarda el nombre "Ana María" y la ruta responde 200
- **THEN** el modal sigue abierto, se ve "Nombre actualizado.", el encabezado dice "Ana María", "Guardar nombre" vuelve a deshabilitarse y el cambio de Nivel sigue sin guardar
- _Verificación vitest:_ `test_edit_user_modal_rename_success_keeps_the_modal_open_with_the_new_name` (`tests/unit/components/EditUserModal.test.tsx`) — a crear

#### Scenario: un error se muestra dentro del modal

- **GIVEN** el modal sobre un usuario
- **WHEN** el guardado del nombre falla con 404 y, en otro caso, con 422
- **THEN** el modal sigue abierto, el campo conserva lo escrito y la sección "Nombre" muestra el error con `role="alert"`
- _Verificación vitest:_ `test_edit_user_modal_rename_error_stays_inside_the_modal` (`tests/unit/components/EditUserModal.test.tsx`) — a crear

#### Scenario: un renombre tardío no toca el modal reabierto

- **GIVEN** un guardado del nombre en curso
- **WHEN** el modal se cierra, se reabre sobre otro usuario, y recién entonces el guardado resuelve o falla
- **THEN** el modal reabierto no muestra "Nombre actualizado.", ni el error, ni el nombre viejo en su encabezado
- _Verificación vitest:_ `test_edit_user_modal_late_rename_after_close_does_not_touch_the_reopened_modal` (`tests/unit/components/EditUserModal.test.tsx`) — a crear (mutante obligatorio: quitar el chequeo del intento)

#### Scenario: el hook pone la ruta e invalida la lista, y el renombre de otro no toca la sesión

- **GIVEN** `useRenameUser` con una sesión `authed` de nombre "Admin" y el componente ya desmontado
- **WHEN** la mutación resuelve con éxito para **otro** usuario
- **THEN** se hizo `PUT /users/{id}/display-name` con `{"display_name": …}`, se invalida `["users"]`, no se hace ninguna otra petición, el nombre de la sesión sigue siendo "Admin" y no se llama ningún setter de componente ni aviso
- _Verificación vitest:_ `test_use_rename_user_puts_the_display_name_route_and_invalidates_users` (`tests/unit/lib/api/useRenameUser.test.ts`) — a crear (mutante obligatorio: aplicar el nombre a la sesión sin comparar con `claims.sub`)

#### Scenario: renombrarse a uno mismo actualiza el nombre de la sesión desde la respuesta, aun desmontado

- **GIVEN** una sesión `authed` cuyo `claims.sub` es el id renombrado, y el modal que lanzó la mutación ya desmontado
- **WHEN** la mutación resuelve con éxito y la respuesta trae `display_name: "Ana María"`
- **THEN** el nombre de la sesión pasa a ser "Ana María" (el de la respuesta), se hizo una sola petición (el `PUT`), el token y el resto de `claims` no cambian y el estado nunca deja de ser `authed`
- _Verificación vitest:_ `test_use_rename_user_sets_the_session_name_from_the_response_only_for_the_caller` (`tests/unit/lib/api/useRenameUser.test.ts`) — a crear (mutante obligatorio: quitar la comparación con `claims.sub`)

#### Scenario: un renombre propio que falla no cambia la sesión

- **GIVEN** una sesión `authed` del propio renombrado
- **WHEN** el `PUT` falla
- **THEN** la sesión sigue `authed`, con su token y el nombre anterior
- _Verificación vitest:_ `test_use_rename_user_failure_leaves_the_session_untouched` (`tests/unit/lib/api/useRenameUser.test.ts`) — a crear

#### Scenario: la acción del store cambia solo el nombre

- **GIVEN** una sesión `authed`
- **WHEN** se llama a la acción que fija el nombre de la sesión
- **THEN** cambia `claims.name` y nada más: `status` sigue `authed` sin pasar por `resolving`, y el token y el resto de `claims` quedan iguales; sin sesión (`anon`) la acción no hace nada
- _Verificación vitest:_ `test_set_session_name_changes_only_the_name_and_never_the_auth_status` (`tests/unit/stores/authStore.test.ts`) — a crear

#### Scenario: la pantalla conecta el renombre real

- **GIVEN** la pantalla de Usuarios con el modal abierto sobre una fila
- **WHEN** se guarda un nombre nuevo y la respuesta es 200
- **THEN** se hizo la petición `PUT` a la ruta del renombre y, tras la invalidación, la fila de la tabla muestra el nombre nuevo
- _Verificación vitest:_ `test_users_page_rename_updates_the_row_after_invalidation` (`tests/unit/app/users-page.test.tsx`) — a crear
