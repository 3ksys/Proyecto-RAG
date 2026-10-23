# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`. Carril **Grande**. Fuentes: `proposal.md`,
`design.md` D9/D10 (manda sobre el proposal: C4 la copia de `failed` dice "desde el detalle del
usuario"; C5 la creación devuelve el estado de la invitación; C6 el 429 se decide por `problem.code`,
sin leer headers; C7 `DeactivateUserModal` se retira; C8 la UI lee `invitations_enabled`).

**Texto normativo que se vuelve falso.** `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia`
afirma que el sistema no envía ningún mail y que ningún texto del modal menciona una invitación: deja
de ser cierto con el envío prendido, así que se reescribe por estado (MODIFIED). Con el envío apagado
su texto sigue **intacto y verdadero**. `el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`
y `la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo` siguen verdaderos: lo nuevo
se agrega (ADDED). Ningún requirement vivo nombra `DeactivateUserModal`; su retiro no deja un MUST
colgado.

Copia de interfaz en **voseo**, como el resto de la pantalla.

## ADDED Requirements

### Requirement: el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado

`EditUserModal` MUST ofrecer, además de la sección de tipo de usuario, estas acciones según el estado
del usuario abierto:

| Estado | Sección "Invitación" | Sección "Acceso" |
|---|---|---|
| `pending` | "Reenviar invitación", **solo** si `invitations_enabled` es verdadero; si no, **oculto** (no deshabilitado) | "Eliminar usuario" y "Desactivar usuario" |
| `active` | — | "Desactivar usuario"; si es el propio usuario, oculto y en su lugar la nota "No podés desactivar tu propio usuario." |
| `inactive` | — | "Reactivar usuario" |

- **Reenviar invitación** MUST llamar sin confirmación y mostrar el resultado dentro del modal:
  "Invitación enviada a {email}." si fue `sent`; "No pudimos enviar la invitación." si fue `failed`.
- **Eliminar, Desactivar y Reactivar** MUST pasar antes por un paso de confirmación dentro del mismo
  modal; "Cancelar" MUST NOT llamar al endpoint y "Confirmar" lo llama una vez.
  - La confirmación de **Eliminar** MUST nombrar el email y MUST incluir, literal, "Si esta persona
    tiene cuenta de Google de Tekiio, igual va a poder ingresar."
  - La de **Desactivar** MUST decir "Al desactivar al usuario {email} éste perderá el acceso a la
    plataforma de forma inmediata." y "Sus datos se conservan. Podés reactivarlo cuando quieras."
  - La de **Reactivar** MUST nombrar el email.
- Una acción exitosa MUST invalidar la consulta `["users"]` y cerrar el modal; tras **Eliminar**, MUST
  NOT pedirse nada por el id borrado.
- Un error MUST dejar el modal abierto con la copia de su `code` (tabla de abajo); un error sin `code`
  conocido usa el mismo criterio genérico que la asignación de Área y Nivel. La decisión MUST tomarse
  por `problem.code`, nunca por `detail`, por `status` solo ni por headers.

| `code` | Copia |
|---|---|
| `invitation_cooldown` | "Ya enviamos una invitación hace menos de un minuto." |
| `invitation_daily_limit` | "Ya se enviaron 5 invitaciones en las últimas 24 horas." |
| `user_not_pending` | "Este usuario ya no está pendiente. Actualizá la lista." |
| `last_active_admin` | "No se puede desactivar: es el último administrador activo de la organización." |
| `self_action_forbidden` | "No podés eliminar ni desactivar tu propio usuario." |
| `user_referenced` | "No se puede eliminar este usuario. Desactivalo en su lugar." |
| `invitations_disabled` | "El envío de invitaciones no está habilitado." |
| `email_domain_not_allowed` | "Solo se pueden invitar mails de {dominios}." |

`{dominios}` se arma desde `allowed_domains`: uno → "a"; dos → "a o b"; tres o más → "a, b o c".

**Resultados viejos se descartan.** Toda acción del modal —incluido el cambio de tipo— MUST atarse
al intento que la originó: un resultado o un error que llega después de que el modal se cerró, se
reabrió o se desmontó MUST NOT cambiar su estado ni mostrar nada. Los hooks de las tres mutaciones
nuevas MUST limitarse a invalidar `["users"]` a nivel hook, sin estado de componente ni avisos. El
efecto de sesión de la autodegradación (`el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`)
no cambia.

#### Scenario: cada estado ofrece sus acciones

- **GIVEN** el modal abierto sobre un `pending`, un `active` y un `inactive`, con el envío habilitado
- **WHEN** se renderiza cada uno
- **THEN** el `pending` ofrece Reenviar, Eliminar y Desactivar; el `active`, solo Desactivar; el `inactive`, solo Reactivar
- _Verificación vitest:_ `test_edit_user_modal_offers_lifecycle_actions_by_status` (`EditUserModal.test.tsx`) — a crear

#### Scenario: con el envío apagado, Reenviar no existe

- **GIVEN** el modal sobre un `pending` con `invitations_enabled` falso
- **WHEN** se renderiza
- **THEN** no hay ningún botón "Reenviar invitación" (ni deshabilitado)
- _Verificación vitest:_ `test_edit_user_modal_hides_resend_invitation_when_invitations_are_disabled` — a crear (mutante obligatorio: quitar el ocultamiento)

#### Scenario: no se ofrece desactivarse a uno mismo

- **GIVEN** el modal abierto sobre el propio usuario, `active`
- **WHEN** se renderiza
- **THEN** no está "Desactivar usuario" y se ve "No podés desactivar tu propio usuario."
- _Verificación vitest:_ `test_edit_user_modal_hides_deactivate_for_self_with_a_note` — a crear

#### Scenario: la confirmación de Eliminar advierte que el ingreso sigue abierto

- **GIVEN** el modal sobre un `pending`
- **WHEN** se elige "Eliminar usuario" y después "Cancelar"
- **THEN** la confirmación nombró el email e incluyó "Si esta persona tiene cuenta de Google de Tekiio, igual va a poder ingresar.", y el endpoint no se llamó
- _Verificación vitest:_ `test_edit_user_modal_delete_confirmation_warns_and_cancel_does_not_call` — a crear

#### Scenario: Confirmar Desactivar llama una vez con sus textos

- **GIVEN** el modal sobre un `active`
- **WHEN** se elige "Desactivar usuario" y se confirma
- **THEN** la confirmación mostró los dos textos de desactivación y la mutación se llamó una vez con `deactivated: true`
- _Verificación vitest:_ `test_edit_user_modal_deactivate_confirmation_calls_once_with_deactivated_true` — a crear

#### Scenario: Reactivar llama con deactivated false

- **GIVEN** el modal sobre un `inactive`
- **WHEN** se elige "Reactivar usuario" y se confirma
- **THEN** la mutación se llamó una vez con `deactivated: false`
- _Verificación vitest:_ `test_edit_user_modal_reactivate_calls_once_with_deactivated_false` — a crear

#### Scenario: tras eliminar, el modal se cierra sin pedir el id borrado

- **GIVEN** la pantalla de Usuarios con el modal sobre un `pending`
- **WHEN** se confirma Eliminar y la respuesta es 204
- **THEN** el modal se cierra, `["users"]` se invalida y no hay ninguna petición por ese id
- _Verificación vitest:_ `test_users_page_delete_closes_the_modal_without_refetching_the_deleted_id` (`users-page.test.tsx`) — a crear

#### Scenario: el resultado del reenvío se muestra en el modal

- **GIVEN** el modal sobre un `pending` con el envío habilitado
- **WHEN** se toca "Reenviar invitación" y la respuesta es `sent` y, en otro caso, `failed`
- **THEN** se ve "Invitación enviada a {email}." o "No pudimos enviar la invitación.", sin confirmación previa
- _Verificación vitest:_ `test_edit_user_modal_resend_shows_the_sent_or_failed_result_inline` — a crear

#### Scenario: un 429 se explica por su code

- **GIVEN** el modal sobre un `pending`
- **WHEN** el reenvío responde 429 con `invitation_cooldown` y, en otro caso, `invitation_daily_limit`
- **THEN** el modal sigue abierto con la copia de cada `code`
- _Verificación vitest:_ `test_user_action_error_maps_each_code_to_its_copy` (`tests/unit/lib/users/userActionErrors.test.ts`) — a crear; y `test_edit_user_modal_resend_429_shows_the_copy_of_its_code` — a crear

#### Scenario: la lista de dominios se arma con "o"

- **GIVEN** `allowed_domains` con uno, dos y tres dominios
- **WHEN** se arma la copia de `email_domain_not_allowed`
- **THEN** "a", "a o b" y "a, b o c" respectivamente
- _Verificación vitest:_ `test_user_action_error_joins_allowed_domains_with_o` — a crear

#### Scenario: un reenvío cortado por tiempo no invita a reintentar

- **GIVEN** el modal sobre un `pending` con el envío habilitado
- **WHEN** "Reenviar invitación" no recibe respuesta dentro de `USER_INVITATION_TIMEOUT_MS` (20 s: el techo de 8 s de SES del servidor más el presupuesto por defecto de 10 s y 2 s de margen; review RESILIENCE-001)
- **THEN** el modal muestra "El reenvío tardó demasiado. Puede que la invitación se haya enviado igual: revisá el detalle del usuario antes de reintentar." —nunca "Intentá de nuevo"— y `["users"]` se invalida; un rechazo del servidor (429, 409, 422) no invalida
- _Verificación vitest:_ `test_users_page_resend_timeout_says_the_invitation_may_have_left_and_never_invites_a_retry` (`users-page.test.tsx`), `test_use_resend_invitation_bounds_the_call_by_the_invitation_tier_not_the_default`, `test_use_resend_invitation_invalidates_users_when_the_resend_times_out`, `test_use_resend_invitation_does_not_invalidate_users_on_a_server_rejection` (`useResendInvitation.test.ts`), `test_user_action_timeout_copy_never_invites_a_retry_and_says_what_to_check`, `test_user_action_timeout_copy_is_null_for_anything_that_is_not_a_timeout` (`userActionErrors.test.ts`)

#### Scenario: un resultado tardío no toca el modal reabierto

- **GIVEN** una eliminación, una desactivación o un reenvío en curso
- **WHEN** el modal se cierra, se reabre sobre otro usuario, y recién entonces la acción resuelve o falla
- **THEN** el modal reabierto no muestra resultado, error ni confirmación de la acción vieja
- _Verificación vitest:_ `test_edit_user_modal_late_action_result_after_close_does_not_touch_the_reopened_modal` — a crear (mutante obligatorio: quitar el chequeo del intento)

#### Scenario: una asignación de acceso tardía no toca el modal reabierto

- **GIVEN** una asignación de área y nivel ("Guardar") en curso sobre un `pending`
- **WHEN** el modal se cierra, se reabre sobre otro usuario, y recién entonces el guardado resuelve o falla
- **THEN** el modal reabierto no se cierra ni muestra la alerta del guardado viejo, y sigue usable
- _Verificación vitest:_ `test_edit_user_modal_late_subject_assignment_after_close_does_not_touch_the_reopened_modal` (`EditUserModal.test.tsx`) — agregado por la mutación final (7.4): el test del escenario anterior no recorría `handleSubmit`

#### Scenario: los hooks nuevos solo invalidan la lista

- **GIVEN** cada uno de los tres hooks nuevos, con el componente ya desmontado
- **WHEN** la mutación resuelve con éxito
- **THEN** se invalida `["users"]` y no se llama ningún setter ni aviso; método, ruta y cuerpo son los de cada endpoint
- _Verificación vitest:_ `test_use_delete_user_deletes_the_user_route_and_only_invalidates_users`, `test_use_set_user_deactivation_puts_the_deactivation_route_and_only_invalidates_users`, `test_use_resend_invitation_posts_the_invitation_route_and_only_invalidates_users` — a crear

### Requirement: la-fila-de-un-pending-muestra-el-estado-de-su-invitacion

En la tabla de `/users`, debajo del `UserStatusPill`, la fila de un usuario `pending` MUST mostrar una
línea secundaria con el estado de su invitación:

- `invitation.last_error` no nulo → "Invitación no enviada".
- si no, `invitation.last_sent_at` no nulo → "Invitación enviada el {dd/mm}" (fecha local).
- ninguno de los dos → nada.

Un usuario que no está `pending` MUST NOT mostrar la línea. La línea es informativa: MUST NOT entrar
al buscador ni al orden de la columna Estado, que siguen usando solo la etiqueta del estado
(`la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo`).

#### Scenario: la línea sigue la precedencia error, envío, nada

- **GIVEN** tres `pending`: uno con `last_error`, uno solo con `last_sent_at` del 05/10, uno sin envíos; y un `active`
- **WHEN** se renderiza la tabla
- **THEN** se ven "Invitación no enviada", "Invitación enviada el 05/10", nada, y nada para el `active`
- _Verificación vitest:_ `test_user_table_row_shows_the_invitation_state_under_the_status_pill_only_for_pending` (`UserTableRow.test.tsx`) — a crear

#### Scenario: la fecha de envío es la local de quien mira

- **GIVEN** un `pending` con `last_sent_at` en `2026-10-06T01:00:00Z`, otro en `2026-10-05T20:00:00Z` y otro en `2026-11-01T01:00:00Z`
- **WHEN** se arma la línea en las zonas `UTC`, `America/Argentina/Buenos_Aires` y `Asia/Tokyo`
- **THEN** la fecha es la del calendario LOCAL: en Buenos Aires "05/10", "05/10" y "31/10"; en Tokio "06/10", "06/10" y "01/11"; en UTC "06/10", "05/10" y "01/11" (review RELIABILITY-003)
- _Verificación vitest:_ `test_invitation_line_uses_the_viewer_local_date` (`tests/unit/lib/users/invitationLine.test.ts`; cada caso fija `process.env.TZ` y afirma su offset antes de aseverar; mutantes: `getDate`→`getUTCDate`, `getMonth`→`getUTCMonth`)

#### Scenario: buscar el texto de la invitación no filtra filas

- **GIVEN** un `pending` con "Invitación no enviada"
- **WHEN** se busca "no enviada"
- **THEN** la fila no matchea por esa línea
- _Verificación vitest:_ `test_filter_users_by_search_ignores_the_invitation_line` (`tests/unit/lib/usersFilter.test.ts`) — a crear

## MODIFIED Requirements

### Requirement: el-alta-de-usuario-no-promete-un-mail-que-no-se-envia

El modal "Nuevo usuario" (`NewUserModal`) MUST NOT afirmar ni sugerir que se envió un mail o una
invitación salvo que el backend informe `invitation.status="sent"`. Mientras se completa el
formulario, ningún texto MUST mencionar una invitación ni un mail. El botón de envío MUST decir "Crear
usuario", y "Creando..." mientras la creación está en curso.

Cuando la creación resuelve, el modal MUST NOT cerrarse solo: MUST mostrar un estado de éxito según
el estado de la invitación que devuelve la creación (una creación que no informa estado se trata como
`disabled`):

| `invitation.status` | Texto |
|---|---|
| `disabled` | "Usuario creado. Todavía no enviamos invitaciones por mail: avisale que ingrese con su cuenta de Google en {link}." |
| `sent` | "Usuario creado. Le enviamos una invitación a {email}." |
| `failed` | "Usuario creado, pero no pudimos enviar la invitación. Podés reenviarla desde el detalle del usuario o pasarle este link: {url}" |

`{link}`/`{url}` es la URL de la aplicación (`window.location.origin`) y `{email}` el email creado. En
los **tres** estados la URL MUST verse seleccionable como texto y el modal MUST ofrecer "Copiar link",
que escribe esa URL en el portapapeles y confirma con "Copiado"; si el portapapeles falla, MUST NOT
mostrar "Copiado" y el link sigue visible y seleccionable. MUST ofrecer "Listo", que cierra el modal.

El camino de error no cambia: el modal queda abierto con el mensaje. Un 422 `email_domain_not_allowed`
MUST mostrarse en el formulario como "Solo se pueden dar de alta mails de {dominios}.", con
`{dominios}` armado desde `allowed_domains` (dos → "a o b"), nunca escrito a mano.

Una creación que resuelve **después** de que el modal se cerró (Escape, overlay) MUST NOT mostrar el
estado de éxito al reabrirlo ni reabrirlo: la resolución se ata al intento que la originó, no al
modal. Lo mismo vale si la creación abandonada **falla**: su error MUST NOT aparecer en el formulario
reabierto, que sigue vacío y usable (hallazgo RELIABILITY-001 del review). Esto vale en los tres
estados.
(Previously: afirmaba que el sistema no envía ningún mail y mostraba un único texto de éxito, el que
hoy corresponde a `disabled`; no había error de dominio.)

#### Scenario: el botón dice lo que hace

- **GIVEN** el modal abierto
- **WHEN** se lee el botón de envío, antes y durante la creación
- **THEN** dice "Crear usuario" y después "Creando...", y ningún texto del formulario menciona una
  invitación ni un mail enviado
- _Verificación vitest:_ `test_new_user_modal_submit_button_says_crear_usuario_and_never_promises_an_invitation`
  (`tests/unit/components/NewUserModal.test.tsx`)
- _Verificación vitest:_ `test_new_user_modal_submit_shows_pending_ui_and_disables_cancelar`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: el éxito muestra el link en vez de cerrar

- **GIVEN** el formulario completo y una creación que no informa estado de invitación
- **WHEN** la creación resuelve
- **THEN** el modal sigue abierto, muestra el texto de `disabled` con la URL de la aplicación, y no llamó a
  `onOpenChange(false)`
- _Verificación vitest:_ `test_new_user_modal_success_shows_the_google_login_link_instead_of_closing`
  (`tests/unit/components/NewUserModal.test.tsx`) — test EXISTENTE, sin cambios (cubre `void` → `disabled`)

#### Scenario: cada estado de invitación tiene su texto

- **GIVEN** el formulario completo
- **WHEN** la creación resuelve con `disabled`, `sent` y `failed`
- **THEN** se ve exactamente el texto de su fila; solo `sent` dice que se envió una invitación, y en los tres la URL está visible con "Copiar link" y "Listo"
- _Verificación vitest:_ `test_new_user_modal_success_text_follows_the_invitation_status` (`tests/unit/components/NewUserModal.test.tsx`) — a crear

#### Scenario: copiar el link, con y sin portapapeles

- **GIVEN** el estado de éxito
- **WHEN** se toca "Copiar link"
- **THEN** el portapapeles recibe la URL y el botón dice "Copiado"; si el portapapeles rechaza, no
  dice "Copiado" y la URL sigue en pantalla
- _Verificación vitest:_ `test_new_user_modal_copiar_link_writes_the_url_and_says_copiado`
  (`tests/unit/components/NewUserModal.test.tsx`)
- _Verificación vitest:_ `test_new_user_modal_copy_failure_keeps_the_link_visible`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: "Listo" cierra

- **GIVEN** el estado de éxito
- **WHEN** se toca "Listo"
- **THEN** se llama `onOpenChange(false)`
- _Verificación vitest:_ `test_new_user_modal_listo_closes_the_modal`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: el rechazo por dominio se muestra en el formulario

- **GIVEN** el formulario con `persona@gmail.com`
- **WHEN** la creación responde 422 `email_domain_not_allowed` con `allowed_domains=["tekiio.com", "tekiio.com.ar"]`
- **THEN** el modal sigue en el formulario y muestra "Solo se pueden dar de alta mails de tekiio.com o tekiio.com.ar."
- _Verificación vitest:_ `test_new_user_modal_shows_the_domain_rejection_built_from_allowed_domains` (`tests/unit/components/NewUserModal.test.tsx`) — a crear

#### Scenario: un alta cortada por tiempo no invita a reintentar

- **GIVEN** el formulario completo
- **WHEN** la creación no recibe respuesta dentro de `USER_INVITATION_TIMEOUT_MS` (20 s, misma derivación que el reenvío; review RESILIENCE-001)
- **THEN** el modal sigue en el formulario y muestra "La creación tardó demasiado. Puede que el usuario se haya creado igual: revisá la lista antes de volver a intentarlo." —nunca "Intentá de nuevo"— y `["users"]` se invalida; un rechazo del servidor no invalida
- _Verificación vitest:_ `test_users_page_new_user_modal_timeout_says_the_user_may_exist_and_never_invites_a_retry` (`users-page.test.tsx`), `test_use_create_user_bounds_the_call_by_the_invitation_tier_not_the_default`, `test_use_create_user_invalidates_users_when_the_creation_times_out`, `test_use_create_user_does_not_invalidate_users_on_a_server_rejection` (`useCreateUser.test.ts`)

#### Scenario: una creación tardía no contamina el modal reabierto

- **GIVEN** una creación en curso
- **WHEN** el modal se cierra, se reabre, y recién entonces la creación resuelve
- **THEN** el modal reabierto sigue en el formulario vacío, sin estado de éxito
- _Verificación vitest:_ `test_new_user_modal_late_resolution_after_close_does_not_show_success`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: un rechazo tardío no pinta error en el modal reabierto

- **GIVEN** una creación en curso
- **WHEN** el modal se cierra, se reabre, y recién entonces la creación falla (por ejemplo, email
  duplicado)
- **THEN** el modal reabierto no muestra ningún error, sigue en el formulario vacío con "Crear
  usuario", y se puede completar de nuevo
- _Verificación vitest:_ `test_new_user_modal_late_rejection_after_close_and_reopen_shows_no_error`
  (`tests/unit/components/NewUserModal.test.tsx`)
