# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`.

**Dónde vive el control.** Hoy **ningún** requirement de `openspec/specs/` norma `EditUserModal` ni la
edición en la pantalla de Usuarios (grep de `EditUserModal`, `NewUserModal`, `UsersPage` y
`users/page`: cero resultados). Lo más cercano es
`las-pantallas-de-administracion-son-solo-del-admin`, que norma la ruta `/users` y no lo que pasa
adentro. Por eso:

- **ADDED** `el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`: el control, la
  confirmación con lo que se pierde y los errores (`design.md` D6). Va como requirement propio y no
  dentro del de las pantallas, que es un requirement de **gate**: mezclar los dos dejaría el gate
  normado por escenarios de un modal. *Diferencia con el design, solo de ubicación*: el design lo
  ponía como MODIFIED de `las-pantallas-...`.
- **MODIFIED** `las-pantallas-de-administracion-son-solo-del-admin`: qué ve alguien que perdió el
  rol, y que el control depende de que la lista cargue (`design.md` V3, D3). Se copia entero.

## ADDED Requirements

### Requirement: el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion

El modal de edición de la pantalla de Usuarios (`EditUserModal`) MUST ofrecer una sección "Tipo de
usuario" que permita a un Admin cambiar el tipo del usuario abierto por
`PUT /users/{user_id}/admin`:

| Usuario abierto | Acción ofrecida |
|---|---|
| Miembro, o sin asignar | "Convertir en administrador" |
| Administrador | "Quitar rol de administrador", en lugar del texto *"Cambiar de tipo de sujeto no está disponible todavía"* |

La sección MUST ser **independiente del catálogo de Áreas**: un `GET /areas` fallido o sin permiso
(el aviso del catálogo) MUST NOT ocultarla, porque cambiar el tipo no necesita el catálogo. A un
administrador MUST seguir sin ofrecérsele los selectores de Área, Sub-área y Nivel ni el envío de
asignación.

**Confirmación obligatoria.** Elegir la acción MUST NOT llamar al endpoint: MUST mostrar antes un
paso de confirmación dentro del mismo modal, que diga lo que pasa:

- **Promover**: gana toda la administración. Lo que pierde y lo que pasa con su sesión MUST depender
  del objetivo, sin afirmar pérdidas ni cierres que no ocurren:
  - **Miembro con Área y Nivel**: pierde su Área, Sub-área y Nivel, los permisos de plataforma de su
    Nivel y la capacidad de compartir conversaciones; deja de figurar como destinatario; y **se
    cierra su sesión**.
  - **Sin asignar**: no pierde ninguna asignación; si tiene una sesión abierta, se cierra (sin áreas,
    el gate de acceso lo deja afuera, así que puede no tener ninguna).
  - **`pending`**: nunca inició sesión, así que no hay sesión que cerrar; si tiene Área y Nivel, los
    pierde igual.
- **Quitar el rol a otro**: queda "Sin asignar" y **no va a poder entrar a la aplicación** hasta que
  se le asigne Área y Nivel (el gate de acceso del frontend deniega a un sujeto sin áreas); y se
  cierra su sesión, salvo que sea un administrador `pending`, que nunca inició sesión.
- **Quitarse el rol a uno mismo**: se cierra **tu** sesión, no vas a poder volver a entrar hasta que
  otro administrador te asigne Área y Nivel, y no vas a volver a ver esta pantalla.

"Cancelar" en la confirmación MUST NOT llamar al endpoint. "Confirmar" MUST llamarlo una vez, con el
valor opuesto al tipo actual.

**Autodegradación.** Si el usuario abierto es quien está usando la aplicación y el cambio le quitó
el rol, la sesión propia MUST cerrarse (`authStore.clear()`) **aunque el modal ya se haya desmontado**
cuando la respuesta llega. Ese efecto es de la sesión, no del componente, así que MUST NOT depender
de un callback por llamada (`mutate(v, { onSuccess })`), que se descarta con el siguiente `mutate`.
Quitarle el rol a **otro** MUST NOT cerrar la sesión propia. Todo cambio exitoso MUST refrescar la
lista de usuarios.

**Errores legibles.** Un 409 MUST mostrarse como *"No se puede quitar el rol: es el último
administrador activo de la organización."*; un 403, un 404 y cualquier otro fallo, con el mismo
criterio que la asignación de Área y Nivel. Tras un error, el modal MUST quedar abierto.

#### Scenario: a un Miembro se le ofrece convertirlo en administrador

- **GIVEN** el modal abierto sobre un Miembro
- **WHEN** se renderiza
- **THEN** se ve "Convertir en administrador" y no "Quitar rol de administrador"
- _Verificación vitest:_ `test_edit_user_modal_offers_convert_to_admin_for_a_member` — **a crear** (`EditUserModal.test.tsx`)

#### Scenario: a un administrador se le ofrece quitar el rol, sin selectores

- **GIVEN** el modal abierto sobre un administrador
- **WHEN** se renderiza
- **THEN** se ve "Quitar rol de administrador", no están los selectores de Área, Sub-área y Nivel, ni el envío de asignación
- _Verificación vitest:_ `test_edit_user_modal_offers_remove_admin_for_an_admin` — **a crear**
- _Y verificación vitest:_ `test_edit_user_modal_explains_why_instead_of_offering_the_three_fields` — **EXISTENTE, cambia** (`EditUserModal.test.tsx:229`): la consulta original `getByText(/administrador/i)` iba a encontrar varios nodos cuando exista el botón; la consulta MUST acotarse al texto explicativo, y la propiedad (sin selectores) se conserva
- _Y verificación vitest:_ `test_edit_user_modal_has_no_submit_for_an_administrator_target` — EXISTENTE, sin cambios (el botón nuevo MUST NOT usar el `data-testid` `edit-user-modal-submit-btn`)

#### Scenario: la sección de tipo se ve aunque el catálogo no esté disponible

- **GIVEN** el modal abierto sobre un Miembro, con el aviso del catálogo de Áreas puesto
- **WHEN** se renderiza
- **THEN** "Convertir en administrador" se ve igual
- _Verificación vitest:_ `test_edit_user_modal_role_section_shows_even_with_areas_notice` — **a crear**

#### Scenario: la confirmación lista lo que se pierde y Cancelar no llama

- **GIVEN** el modal abierto sobre un Miembro
- **WHEN** se elige "Convertir en administrador" y después "Cancelar"
- **THEN** la confirmación nombró Área, Nivel, permisos de plataforma, compartir y el cierre de sesión
- **AND** el endpoint no se llamó
- _Verificación vitest:_ `test_edit_user_modal_confirmation_lists_losses_and_cancel_does_not_call` — **a crear**

#### Scenario: Confirmar llama con el valor opuesto al tipo actual

- **GIVEN** el modal abierto sobre un administrador
- **WHEN** se elige "Quitar rol de administrador" y se confirma
- **THEN** el endpoint se llama una vez con `is_admin: false` para ese usuario
- _Verificación vitest:_ `test_edit_user_modal_confirm_calls_on_set_admin_role_with_the_opposite_value` — **a crear**

#### Scenario: los tres textos de confirmación son distintos

- **GIVEN** la función pura que arma el texto de la confirmación
- **WHEN** se pide para promover, para quitarle el rol a otro y para quitárselo a uno mismo
- **THEN** los tres textos difieren, y solo el último habla de la sesión propia
- **AND** los dos de quitar el rol dicen que no se podrá entrar hasta tener Área y Nivel
- _Verificación vitest:_ `test_admin_role_change_text_differs_for_promote_demote_and_self_demote` — **a crear** (`tests/unit/lib/users/adminRoleChange.test.ts`)

#### Scenario: el texto de promover depende del objetivo

- **GIVEN** la función pura que arma el texto de la confirmación
- **WHEN** se pide promover a un Miembro `active` con Área y Nivel, a uno `active` Sin asignar y a uno `pending`
- **THEN** el primero nombra las pérdidas y el cierre de sesión; el Sin asignar dice que no pierde ninguna asignación y que la sesión se cierra solo si tiene una; el `pending` dice que nunca inició sesión y no anuncia ningún cierre
- **AND** quitarle el rol a un administrador `pending` tampoco anuncia un cierre de sesión
- **AND** el modal le pasa al texto el `status` y el Nivel del usuario abierto
- _Verificación vitest:_ `test_admin_role_change_text_promote_member_with_level_names_every_loss_and_closes_the_session`
- _Y verificación vitest:_ `test_admin_role_change_text_promote_unassigned_names_no_losses_and_a_conditional_session_close`
- _Y verificación vitest:_ `test_admin_role_change_text_promote_pending_says_there_is_no_session_to_close`
- _Y verificación vitest:_ `test_admin_role_change_text_demote_pending_admin_says_there_is_no_session_to_close`
- _Y verificación vitest:_ `test_edit_user_modal_promote_confirmation_depends_on_the_target` (`EditUserModal.test.tsx`)

#### Scenario: autodegradarse cierra la sesión aunque el modal ya no esté

- **GIVEN** la mutación de cambio de rol sobre el propio usuario, con `is_admin: false`
- **WHEN** el componente que la lanzó se desmonta antes de que la respuesta llegue, y la respuesta es 200
- **THEN** `authStore.clear()` se llama
- _Verificación vitest:_ `test_use_set_admin_role_self_demotion_clears_the_session_even_after_unmount` — **a crear** (`tests/unit/lib/api/useSetAdminRole.test.ts`)

#### Scenario: quitarle el rol a otro no cierra la sesión propia y refresca la lista

- **GIVEN** la mutación de cambio de rol sobre otro usuario, con `is_admin: false`
- **WHEN** la respuesta es 200
- **THEN** `authStore.clear()` no se llama y la consulta `["users"]` se invalida
- _Verificación vitest:_ `test_use_set_admin_role_demoting_another_user_does_not_clear_the_session` — **a crear**
- _Y verificación vitest:_ `test_use_set_admin_role_puts_is_admin_to_the_admin_route` — **a crear** (método, ruta y cuerpo)

#### Scenario: el 409 del último administrador se muestra legible

- **GIVEN** la pantalla de Usuarios con el modal abierto sobre el último administrador activo
- **WHEN** se confirma quitar el rol y el backend responde 409
- **THEN** el modal sigue abierto y muestra el mensaje del último administrador activo
- _Verificación vitest:_ `test_users_page_maps_409_on_admin_role_to_the_last_admin_message` — **a crear** (`users-page.test.tsx`)

## MODIFIED Requirements

### Requirement: las-pantallas-de-administracion-son-solo-del-admin

> **Ampliación de alcance agregada en la fase `tasks`** (decisión del usuario: *"sólo el
> administrador ve las cinco pantallas de administración"*). Verificado contra el árbol antes de
> escribirlo: `/areas`, `/areas/[areaId]` y la lista `/roles-permissions` **no tienen gate de
> ruta** —sólo se esconde la entrada del menú—; `/users` sólo muestra un aviso **después** de que
> `GET /users` respondió 403 (la consulta ya salió, y el encabezado, el filtro y el botón
> "Nuevo usuario" se ven); y las dos subpáginas de roles-permissions gatean por
> `canDo("configurar_roles_y_permisos")`. El backend de las cinco pantallas **ya** exige el sujeto
> Admin (`require_org(...)` en `GET /areas`, `GET /areas/{id}`, `GET /areas/{id}/levels/{n}` y
> `GET /users`; chequeo explícito de `is_admin` en `GET /admin/permissions`), así que este
> requirement cierra la capa de **ruta**, no una fuga de datos.

Las **cinco pantallas de administración** —Áreas, Usuarios, Roles y permisos, Gestión de fuentes y
Sincronización de documentos— MUST mostrar su contenido **únicamente al sujeto Admin**. Son ocho
rutas de página:

| Pantalla | Rutas |
|---|---|
| Áreas | `/areas`, `/areas/[areaId]` |
| Usuarios | `/users` |
| Roles y permisos | `/roles-permissions`, `/roles-permissions/admin`, `/roles-permissions/area/[areaId]` |
| Gestión de fuentes | `/sources` (normada en `sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`) |
| Sincronización de documentos | `/drive-sync-log` (normada en `drive-sync-event-log §la-pantalla-de-sincronizacion-es-solo-del-admin`) |

Las ocho MUST usar **un único mecanismo**: el organismo `AdminSubjectGate`
(`components/organisms/AdminSubjectGate.tsx`), que envuelve **todo** el contenido de la página, con
tres estados:

| `claims` | Render |
|---|---|
| sin resolver (`null`) | nada |
| resuelto, sujeto no Admin | `AccessDeniedNotice`, dentro del shell |
| resuelto, sujeto Admin | el contenido de la página |

El criterio MUST ser la **forma del sujeto** ya resuelta por el backend (`isAdminSubject(claims)` /
`useIsAdminSubject`) y **MUST NOT** expresarse con un permiso nombrado. Todo hook de datos de la
página MUST vivir **debajo** del gate: para un sujeto que no es Admin la página **MUST NOT** emitir
ninguna petición, ni mientras la identidad no resolvió. La ruta **MUST NOT** redirigir fuera del
shell ni romperse.

**Una sola regla, declarada.** Las dos subpáginas de roles-permissions dejan de gatear por
`canDo("configurar_roles_y_permisos")` y pasan al gate de sujeto. No se pierde ningún caso
alcanzable: los permisos de administración son concedibles sólo al sujeto Admin
(`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`, punto 3) y
`configurar_roles_y_permisos` es el mínimo no destildable del Admin
(`domain/value_objects/access.py:83`), así que las dos condiciones coinciden en todo estado real.
Dos mecanismos para la misma regla divergen con el tiempo; uno no.
(Previously: `/roles-permissions/admin` y `/roles-permissions/area/[areaId]` con
`canDo("configurar_roles_y_permisos")` y JSX de denegación duplicado; `/areas`, `/areas/[areaId]`
y `/roles-permissions` sin gate; `/users` con un aviso reactivo al 403.)

**El gate de sujeto no reemplaza la autorización por permiso dentro del Admin.** Un Admin al que le
falta un permiso de administración sigue recibiendo el 403 del backend (`require_org`) y la pantalla
lo muestra con su manejo existente —por ejemplo, el aviso de `/users` ante un 403 de `GET /users`—.
El gate decide *quién puede entrar a la pantalla*; el permiso, *qué puede hacer adentro*.

**Consecuencia declarada para el cambio de tipo.** El control de cambio de tipo vive en el modal de
una fila de `/users` (`el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`), y la lista
exige `crear_editar_desactivar_usuarios`. Un Admin con esa clave destildada ve el aviso de permiso y
**no llega al control**, aunque la API le permita cambiar tipos sin ninguna clave. No es un bloqueo:
las claves de administración son del rol y `/roles-permissions/admin` sigue alcanzable para volver a
tildarla.

**Quien pierde el rol, pierde las pantallas.** Un cambio de tipo cierra la sesión del afectado (sube
su piso de revocación), y su sesión siguiente trae claims nuevos. Mientras siga "Sin asignar", el
gate de acceso del frontend no lo deja entrar a la aplicación
(`frontend-auth §el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto`), así que no llega a
ninguna de las ocho rutas. Cuando se le asigne Área y Nivel y abra cualquiera de ellas —por un
marcador, una pestaña vieja o el retorno del login— MUST ver `AccessDeniedNotice` dentro del shell,
resuelto con los claims de su sesión nueva y nunca con los de la anterior.
(Previously: no había forma de que un Admin dejara de serlo, así que el requirement no cubría a
quien pierde el rol ni la dependencia del control con la lista.)

#### Scenario: el gate no renderiza nada mientras la identidad no resolvió

- **GIVEN** `claims === null`
- **WHEN** se renderiza `AdminSubjectGate` con un hijo
- **THEN** no se ve ni el hijo ni el mensaje de acceso denegado
- _Verificación vitest:_ `test_admin_subject_gate_renders_nothing_while_claims_are_unresolved` — **a crear**
  (`AdminSubjectGate.test.tsx`)

#### Scenario: el gate deniega a un Miembro aunque tenga todos los permisos de plataforma

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** se renderiza `AdminSubjectGate` con un hijo
- **THEN** se ve `AccessDeniedNotice` (`role="alert"`) y el hijo **no** se monta
- _Verificación vitest:_ `test_admin_subject_gate_denies_a_member_with_every_platform_permission` — **a crear**
  (el hijo es un componente que registra su montaje: afirmar sólo el texto pasaría con un gate que
  monta el hijo oculto)

#### Scenario: el gate monta el contenido para el sujeto Admin

- **GIVEN** el sujeto Admin **sin** ningún permiso de plataforma
- **WHEN** se renderiza `AdminSubjectGate` con un hijo
- **THEN** el hijo se ve y el mensaje de acceso denegado no
- _Verificación vitest:_ `test_admin_subject_gate_renders_children_for_the_admin_subject` — **a crear**

#### Scenario: un Miembro que entra por URL a Áreas ve acceso denegado y no se pide nada

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** navega directo a `/areas` y, por separado, a `/areas/[areaId]`
- **THEN** en los dos casos ve el mensaje de acceso denegado, sin lista ni detalle
- **AND** no se emite ninguna petición a `/areas` ni a `/areas/{id}`
- _Verificación vitest:_ `test_areas_pages_deny_a_member_without_requesting_areas` — **a crear**
  (`tests/unit/app/areas-pages.test.tsx`, `it.each` sobre las dos rutas)

#### Scenario: un Miembro que entra por URL a Usuarios ve acceso denegado y no se pide nada

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** navega directo a `/users`
- **THEN** ve el mensaje de acceso denegado, sin encabezado de tabla, sin filtro y sin "Nuevo usuario"
- **AND** no se emite ninguna petición a `/users` ni a `/areas`
- _Verificación vitest:_ `test_users_page_denies_a_member_without_requesting_users` — **a crear**
  (`users-page.test.tsx`; hoy la página dispara `useUsers` y `useAreas` y recién después muestra el aviso)

#### Scenario: un Admin sin el permiso de usuarios sigue viendo el aviso de permiso

- **GIVEN** el sujeto Admin sin `crear_editar_desactivar_usuarios`, y `GET /users` que responde 403
- **WHEN** abre `/users`
- **THEN** ve el aviso de permiso y ninguna tabla
- _Verificación vitest:_ `test_users_page_403_renders_a_forbidden_message_and_no_table` — **EXISTENTE,
  cambia de conducta**: MUST renderizar con claims de sujeto Admin (con claims de Miembro mediría el
  gate, no el manejo del 403). Todo test vigente de `users-page.test.tsx` MUST renderizar como Admin.

#### Scenario: un Miembro que entra por URL a Roles y permisos ve acceso denegado en las tres rutas

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** navega directo a `/roles-permissions`, `/roles-permissions/admin` y
  `/roles-permissions/area/[areaId]`
- **THEN** en los tres casos ve el mensaje de acceso denegado y no se emite ninguna petición
- _Verificación vitest:_ `test_roles_permissions_list_page_denies_a_member_without_requesting_areas` —
  **a crear** (`tests/unit/app/roles-permissions-page.test.tsx`)
- _Y verificación vitest:_ `test_role_admin_detail_page_shows_access_denied_to_a_non_admin_subject` y
  `test_role_area_detail_page_shows_access_denied_to_a_non_admin_subject` — **reemplazan** a
  `test_role_admin_detail_page_shows_a_permission_message_instead_of_crashing_without_the_permission`
  y `test_role_area_detail_page_shows_a_permission_message_instead_of_crashing_without_the_permission`,
  cuyo nombre afirma un gate por permiso que deja de existir. Los positivos
  (`test_role_*_detail_page_renders_the_screen_when_permitted`) siguen, con claims de sujeto Admin.

#### Scenario: ninguna de las ocho páginas de administración queda sin el gate

- **GIVEN** las ocho páginas de la tabla bajo `apps/frontend/app/(app)/`
- **WHEN** corre el guard textual de gate de administración
- **THEN** cada una importa `AdminSubjectGate` desde `@/components/organisms/AdminSubjectGate` y lo
  renderiza, y ninguna usa `canDo(` como gate de ruta
- _Verificación vitest:_ `test_every_admin_screen_page_is_wrapped_in_the_admin_subject_gate` — **a crear**
  (`tests/unit/admin-screens-subject-gate.test.ts`; anti-vacuidad: la lista es **exacta** y cada
  archivo MUST existir, porque un glob que no matchea nada pasa siempre. Evidencia de mutación
  exigida: quitar el gate de cada página y confirmar el rojo)

#### Scenario: quien perdió el rol ve acceso denegado en Usuarios con los claims de su sesión nueva

- **GIVEN** un usuario al que se le quitó el rol y después se le asignó Área y Nivel, con su sesión nueva resuelta como Miembro
- **WHEN** abre `/users`
- **THEN** ve el mensaje de acceso denegado y no se emite ninguna petición a `/users`
- _Verificación vitest:_ comparte propiedad con `test_users_page_denies_a_member_without_requesting_users`
  (los claims de la sesión nueva son los de un sujeto no Admin; no hay un estado del frontend que
  conserve los anteriores después de `clear()` y un login nuevo)
