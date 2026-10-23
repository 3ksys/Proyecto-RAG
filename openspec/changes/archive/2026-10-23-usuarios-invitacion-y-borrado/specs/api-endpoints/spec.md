# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Carril **Grande**. Fuentes: `proposal.md`, `design.md`
(D2, D3, D5, D6, D7; manda sobre el proposal: C1 piso `revocation_floor()` y no `now()`, C3 excepción
dedicada con `code` cerrado porque el handler genérico enmascara el `detail` de todo `HTTPException`).

**Texto normativo previo revisado.** `patch-users-asigna-el-sujeto-de-un-usuario-existente` (":1154",
el `PATCH` no cambia `status`) y `put-users-admin-cambia-el-tipo-de-sujeto` (":3099", `status` no
cambia) **siguen siendo verdaderos**: la desactivación llega por una ruta propia, justamente para no
romperlos. Las rutas `DELETE` nuevas entran al inventario normativo de `conversation-endpoints`
(delta propio). Ningún requirement vivo nombra `DeactivateUserModal`.

## ADDED Requirements

### Requirement: los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado

Los rechazos de negocio de las rutas de gestión de usuarios (`POST /users`, `DELETE /users/{user_id}`,
`PUT /users/{user_id}/deactivation`, `POST /users/{user_id}/invitation`) MUST responder
`application/problem+json` con un miembro `code` de este conjunto **cerrado**:

| `code` | HTTP | Extensión | Cuándo |
|---|---|---|---|
| `email_domain_not_allowed` | 422 | `allowed_domains` (ordenada alfabéticamente) | alta o reenvío fuera de dominio |
| `self_action_forbidden` | 422 | — | el objetivo es el propio llamante (borrar, desactivar, reactivar) |
| `user_not_pending` | 409 | — | borrar o reenviar a un usuario que no está `pending` |
| `user_referenced` | 409 | — | una FK impide borrar la fila |
| `last_active_admin` | 409 | — | desactivar al último Admin activo |
| `invitations_disabled` | 409 | — | reenviar con el envío de invitaciones apagado |
| `invitation_cooldown` | 429 | `retry_after_seconds` + header `Retry-After` | < 60 s del último envío |
| `invitation_daily_limit` | 429 | `retry_after_seconds` + header `Retry-After` | 5 envíos en las últimas 24 h |

Los miembros de extensión MUST estar **ausentes**, no en `null`, cuando no aplican. El `detail` MUST
ser un texto fijo en inglés por `code`, sin ids ni emails; la copia de usuario la arma el frontend por
`code`. Un id inexistente o de otra organización MUST seguir respondiendo 404 indistinguible (RLS),
sin `code`.

#### Scenario: cada code tiene su status, su detail fijo y solo sus extensiones

- **GIVEN** el handler del error de gestión de usuarios
- **WHEN** se produce cada `code` de la tabla
- **THEN** la respuesta lleva el status de su fila, `code`, un `detail` fijo, y solo las extensiones de su fila (las demás ausentes)
- _Verificación pytest (unit):_ `test_user_management_error_maps_each_code_to_its_status_and_extensions` (`test_rfc7807_handlers.py`) — a crear

#### Scenario: el detail no filtra ids ni emails

- **GIVEN** un rechazo `email_domain_not_allowed` por `x@gmail.com`
- **WHEN** se lee la respuesta
- **THEN** ni `detail` ni ningún otro miembro contiene `x@gmail.com` ni el id del usuario
- _Verificación pytest (unit):_ `test_user_management_error_detail_never_contains_ids_or_emails` — a crear

### Requirement: delete-users-elimina-solo-un-usuario-pending

`DELETE /users/{user_id}` MUST existir, autorizar con
`require_org("crear_editar_desactivar_usuarios")` y borrar físicamente la fila **solo si está
`pending`** (cancela la invitación: nunca inició sesión, no tiene datos propios). Responde **204**.

Orden de verificaciones: objetivo = llamante → 422 `self_action_forbidden`; no existe (o es de otra
organización) → 404; no está `pending` → 409 `user_not_pending`. La fila MUST bloquearse antes de
decidir y el borrado MUST condicionarse a `status='pending'`, de modo que una activación concurrente
que gane la carrera produzca 409 y nunca el borrado de un `active`. Una FK que referencie la fila
MUST responder 409 `user_referenced`, nunca 500 ni cascada. Un `user_id` que no es UUID MUST
responder 422.

Un usuario `active` o `inactive` MUST NOT poder borrarse por API: se desactiva
(`put-users-deactivation-desactiva-y-reactiva`). **Borrar un `pending` no bloquea su ingreso** si el
aprovisionamiento self-service está activo (`identity-provisioning §borrar-un-pending-no-bloquea-su-login-con-self-service`).

#### Scenario: borrar un pending devuelve 204 y la fila desaparece

- **GIVEN** un usuario `pending` y un llamante con el permiso
- **WHEN** `DELETE /users/{id}`
- **THEN** 204 y la fila no existe
- _Verificación pytest (integración):_ `test_delete_users_removes_a_pending_user_with_204` — a crear

#### Scenario: un active o un inactive no se borra

- **GIVEN** un usuario `active` y otro `inactive`
- **WHEN** `DELETE /users/{id}` para cada uno
- **THEN** 409 `user_not_pending` y las dos filas siguen intactas
- _Verificación pytest (integración):_ `test_delete_users_on_a_non_pending_user_returns_409_and_keeps_the_row` — a crear (mutante obligatorio: quitar `AND status='pending'`)

#### Scenario: la activación que gana la carrera impide el borrado

- **GIVEN** un `pending` cuyo primer login retiene el lock de la fila en otra sesión
- **WHEN** llega `DELETE /users/{id}` y después la activación confirma
- **THEN** el `DELETE` responde 409 y la fila queda `active`; en el orden inverso, el borrado gana y el login responde 401
- _Verificación pytest (integración, dos sesiones):_ `test_delete_users_racing_the_first_login_never_deletes_an_active_user` — a crear (mutante obligatorio: quitar el `FOR UPDATE`)

#### Scenario: nadie se borra a sí mismo

- **GIVEN** un llamante con el permiso
- **WHEN** `DELETE /users/{su propio id}`
- **THEN** 422 `self_action_forbidden` y ninguna escritura
- _Verificación pytest (integración):_ `test_delete_users_on_self_returns_422` — a crear (mutante obligatorio: quitar el chequeo)

#### Scenario: sin permiso, id inexistente, de otra org o no UUID

- **GIVEN** un llamante sin el permiso, y otro con el permiso
- **WHEN** el primero borra un `pending`; el segundo borra un id inexistente, uno de otra organización y `not-a-uuid`
- **THEN** 403; 404 y 404 indistinguibles; 422 — sin escritura en ningún caso
- _Verificación pytest (integración):_ `test_delete_users_rejects_without_permission_unknown_cross_org_and_non_uuid_ids` — a crear

#### Scenario: una FK que referencia la fila es 409, no 500

- **GIVEN** un `pending` referenciado por otra fila
- **WHEN** `DELETE /users/{id}`
- **THEN** 409 `user_referenced` y la fila sigue existiendo
- _Verificación pytest (integración):_ `test_delete_users_referenced_by_a_foreign_key_returns_409_not_500` — a crear

### Requirement: put-users-deactivation-desactiva-y-reactiva

`PUT /users/{user_id}/deactivation` MUST existir, autorizar con
`require_org("crear_editar_desactivar_usuarios")` y aceptar exactamente `{"deactivated": <bool
estricto>}`: un campo extra o un valor no booleano MUST responder 422. Responde 200 con el item del
usuario en la forma de `GET /users`.

| Desde | `deactivated` | Hacia | Efecto |
|---|---|---|---|
| `pending` o `active` | `true` | `inactive` | `tokens_valid_from` sube al **piso de revocación** compartido (nunca `now()` de la base) con `GREATEST`, como el logout: nunca baja un piso ya mayor |
| `inactive` | `false` | `pending` si nunca inició sesión (`idp_subject` nulo); si no, `active` | `tokens_valid_from` **no** baja |
| ya en el estado pedido | — | sin cambio | 200 sin escritura, sin mover el piso y sin auditoría |

Reactivar a quien nunca inició sesión MUST devolverlo a `pending`: `active` sin `idp_subject` viola
`users_active_requires_idp_subject` (`identity-provisioning`), y además es la verdad.

Orden de verificaciones: llamante = objetivo → 422 `self_action_forbidden`; no existe → 404; desactivar
al último Admin activo (`is_admin AND status='active'`) → 409 `last_active_admin`. La ruta MUST tomar
los locks en el **mismo orden** que `PUT /users/{user_id}/admin` —primero los Admins activos, después
el objetivo— para no producir deadlock entre las dos.

#### Scenario: desactivar un active corta su sesión

- **GIVEN** un usuario `active` con un token que hoy pasa
- **WHEN** `PUT /users/{id}/deactivation` con `{"deactivated": true}`
- **THEN** 200, la fila queda `inactive`, `tokens_valid_from` subió al piso y su próximo request es 401
- _Verificación pytest (integración):_ `test_deactivation_of_an_active_user_moves_the_floor_and_returns_401_next` — a crear (mutante obligatorio: quitar el piso)

#### Scenario: desactivar con un reloj atrasado no baja el piso

- **GIVEN** un usuario `active` cuyo `tokens_valid_from` ya es posterior al reloj de la aplicación (lo subió otro escritor desde un pod con el reloj adelantado)
- **WHEN** se lo desactiva
- **THEN** 200, la fila queda `inactive` y `tokens_valid_from` conserva el valor previo
- _Verificación pytest (integración):_ `test_deactivation_never_lowers_a_floor_already_in_the_future` (mutante: quitar `GREATEST`)

#### Scenario: desactivar un pending lo deja inactive

- **GIVEN** un usuario `pending`
- **WHEN** se lo desactiva
- **THEN** 200 y la fila queda `inactive`
- _Verificación pytest (integración):_ `test_deactivation_of_a_pending_user_leaves_it_inactive` — a crear

#### Scenario: reactivar devuelve a pending a quien nunca entró y a active a quien sí

- **GIVEN** un `inactive` con `idp_subject` nulo y otro con `idp_subject`
- **WHEN** se reactiva cada uno
- **THEN** el primero queda `pending`, el segundo `active`, y `tokens_valid_from` no cambia en ninguno
- _Verificación pytest (integración):_ `test_reactivation_returns_pending_without_idp_subject_and_active_with_it` — a crear (mutante obligatorio: `CASE` → siempre `'active'`)

#### Scenario: pedir el estado actual es un no-op

- **GIVEN** un `inactive`, y la configuración real de logging leída en el logger raíz
- **WHEN** se lo desactiva otra vez
- **THEN** 200, `tokens_valid_from` no cambia y no hay línea de auditoría
- _Verificación pytest (integración):_ `test_deactivation_to_the_current_state_is_a_noop_without_floor_or_audit` — a crear

#### Scenario: nadie se desactiva a sí mismo

- **GIVEN** un llamante con el permiso
- **WHEN** `PUT /users/{su propio id}/deactivation` con `true`
- **THEN** 422 `self_action_forbidden` y ninguna escritura
- _Verificación pytest (integración):_ `test_deactivation_on_self_returns_422` — a crear

#### Scenario: no se desactiva al último Admin activo, ni en carrera

- **GIVEN** dos Admins activos y un Miembro con el permiso
- **WHEN** el Miembro desactiva a los dos en dos sesiones concurrentes
- **THEN** una responde 200 y la otra 409 `last_active_admin`; queda un Admin activo
- _Verificación pytest (integración, dos sesiones):_ `test_concurrent_deactivation_of_the_two_last_admins_leaves_one_active` — a crear (mutante obligatorio: `if not others` → `if False`)

#### Scenario: desactivar y cambiar el rol en paralelo no producen deadlock

- **GIVEN** una sesión que retiene los locks de `PUT /users/{id}/admin`
- **WHEN** otra sesión desactiva al mismo usuario
- **THEN** la segunda espera y termina sin error de deadlock
- _Verificación pytest (integración, dos sesiones):_ `test_deactivation_and_admin_role_change_take_locks_in_the_same_order` — a crear

#### Scenario: el cuerpo es estricto

- **GIVEN** un llamante con el permiso
- **WHEN** el cuerpo es `{"deactivated": "true"}`, `{}` o `{"deactivated": true, "status": "active"}`
- **THEN** 422 en los tres y ninguna escritura
- _Verificación pytest (unit):_ `test_deactivation_body_rejects_non_bool_missing_and_extra_fields` — a crear

#### Scenario: sin permiso, 403

- **GIVEN** un llamante sin `crear_editar_desactivar_usuarios`
- **WHEN** `PUT /users/{id}/deactivation`
- **THEN** 403 y ninguna escritura
- _Verificación pytest (integración):_ `test_deactivation_without_permission_returns_403` — a crear

### Requirement: post-users-invitation-reenvia-la-invitacion-de-un-pending

`POST /users/{user_id}/invitation` MUST existir, autorizar con
`require_org("crear_editar_desactivar_usuarios")`, y reenviar la invitación según
`user-invitations` (destinatario de la fila, regla de dominio, ventana deslizante). No es idempotente:
cada llamada exitosa envía. Orden: envío apagado → 409 `invitations_disabled`; no existe → 404; no
está `pending` → 409 `user_not_pending`; fuera de dominio → 422 `email_domain_not_allowed`; límite →
429. Responde 200 con el resultado (`sent` o `failed` y, si falló, su código cerrado).

#### Scenario: con el envío apagado, 409 sin tocar la fila

- **GIVEN** el flag de invitaciones apagado y un `pending`
- **WHEN** `POST /users/{id}/invitation`
- **THEN** 409 `invitations_disabled` y `invitation_last_sent_at` no cambia
- _Verificación pytest (integración):_ `test_resend_invitation_with_the_flag_off_returns_409_and_claims_nothing` — a crear

#### Scenario: sin permiso o sobre otra organización

- **GIVEN** un llamante sin el permiso, y otro con él
- **WHEN** el primero reenvía a un `pending`; el segundo, a un `pending` de otra organización
- **THEN** 403; 404 indistinguible de un id inexistente — sin envío en ningún caso
- _Verificación pytest (integración):_ `test_resend_invitation_without_permission_or_cross_org_sends_nothing` — a crear

### Requirement: las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids

Después del commit de un borrado, una desactivación o una reactivación **efectivos**, MUST emitirse
exactamente una línea `user_lifecycle_changed` en `INFO` por `mobeats_kb.audit` con `org_id`,
`actor_id`, `target_id`, `action=deleted|deactivated|reactivated`, `before_status` y `after_status`
(`absent` tras borrar). MUST NOT contener emails ni nombres. Un rechazo (403, 404, 409, 422) o un
no-op MUST NOT emitirla.

#### Scenario: cada acción efectiva emite una línea con ids

- **GIVEN** la configuración real de logging leída en el logger raíz
- **WHEN** se borra un `pending`, se desactiva un `active` y se lo reactiva
- **THEN** hay exactamente tres líneas `user_lifecycle_changed`, una por acción, con sus estados, y ninguna contiene un email
- _Verificación pytest (integración):_ `test_user_lifecycle_audit_lines_carry_ids_and_statuses_only` — a crear

#### Scenario: un rechazo no se audita

- **GIVEN** la configuración real de logging leída en el logger raíz
- **WHEN** se intenta borrar un `active` (409) y desactivarse a sí mismo (422)
- **THEN** no hay ninguna línea `user_lifecycle_changed`
- _Verificación pytest (integración):_ `test_rejected_lifecycle_actions_emit_no_audit_line` — a crear

## MODIFIED Requirements

### Requirement: get-users-gestion-de-org-admin

`GET /users` MUST autorizar con `require_org(...)` contra el permiso de administración de gestión
de usuarios, y devolver, por usuario: fila completa (email, `status`, `display_name`) más su
**sujeto** —Área, Sub-área y Nivel, o la marca de administrador— y su estado. MUST NOT devolver un
campo `role` con un valor del enum retirado.

Cada usuario MUST llevar además `invitation`: para un `pending`, un objeto con `last_sent_at`
(instante del último envío o `null`), `sends_last_24h` (envíos dentro de las últimas 24 h, contados al
responder) y `last_error` (código cerrado o `null`); para cualquier otro estado, `null`. La respuesta
MUST llevar `invitations_enabled`, el valor efectivo del flag de envío, para que la UI decida qué
acciones ofrecer.
(Previously: devolvía `role` y `status` por usuario, y el escenario positivo usaba un token de rol
`org_admin`. Luego: no exponía estado de invitación ni el flag de envío.)

#### Scenario: sin el permiso de gestión de usuarios, la respuesta es 403

- **GIVEN** un token de un usuario cuyo sujeto no tiene concedida la gestión de usuarios
- **WHEN** `GET /users`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_users_management_without_permission_returns_403` — test EXISTENTE, renombrado (el nombre viejo, `test_get_users_management_viewer_returns_403`, nombraba un rol retirado)

#### Scenario: con el permiso, lista usuarios con su sujeto y estado

- **GIVEN** un token de un administrador con la gestión de usuarios concedida
- **WHEN** `GET /users`
- **THEN** HTTP 200 y cada item incluye su Área/Sub-área/Nivel o la marca de administrador, más `status`
- **AND** ningún item contiene un campo `role` con un valor del enum retirado
- _Verificación pytest:_ `test_get_users_management_returns_subject_and_status` (`test_users_router.py:243`) — test EXISTENTE, reapuntado desde `test_get_users_management_admin_returns_role_and_status`

#### Scenario: el estado de invitación viaja solo para los pending

- **GIVEN** un `pending` con un envío fallido hace una hora y otro de hace 25 h, y un `active`
- **WHEN** `GET /users`
- **THEN** el `pending` lleva `invitation` con `sends_last_24h=1` y su `last_error`; el `active` lleva `invitation: null`
- _Verificación pytest (integración):_ `test_get_users_exposes_invitation_state_only_for_pending_users` — a crear

#### Scenario: la respuesta informa si el envío está habilitado

- **GIVEN** el flag de invitaciones apagado y, por separado, prendido
- **WHEN** `GET /users`
- **THEN** `invitations_enabled` es `false` y `true` respectivamente
- _Verificación pytest (unit):_ `test_get_users_reports_invitations_enabled_from_the_flag` — a crear

### Requirement: post-users-crea-usuario-pending-con-area-y-nivel-o-admin

`POST /users` MUST autorizar contra el permiso de administración de creación de usuarios
(`require_org("crear_editar_desactivar_usuarios")`), y validar el cuerpo así:

- Si el usuario se marca como **administrador**, el cuerpo MUST NOT aceptar Área, Sub-área ni Nivel.
- Si **no** se marca, el sujeto es **opcional**, con esta forma:
  - Área y Nivel son un **par**: MUST venir los dos o ninguno. El par incompleto MUST responder 422
    con un mensaje que nombre el campo que falta.
  - Sub-área es **opcional por sí misma**, pero MUST NOT viajar sola: sin el par, MUST responder 422.

MUST crear la fila con `status='pending'` más el vínculo a su sujeto cuando el cuerpo lo trae. Un
email ya existente MUST responder 409, no 500. El cuerpo MUST NOT aceptar un campo `role` con un
valor del enum retirado.

**Dominio del email.** Antes de tocar la base, el dominio del email —lo que sigue al último `@`—
MUST pertenecer a `google_workspace_hds`, el mismo setting que exige el login. La comparación MUST
ignorar mayúsculas en los dos lados y MUST ser **exacta**: un subdominio de un dominio permitido MUST
rechazarse (el login exige `hd` en la tupla). Un rechazo MUST responder 422 con `code`
`email_domain_not_allowed` y `allowed_domains` ordenada alfabéticamente
(`los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado`): el mensaje se deriva de esa tupla,
nunca se escribe a mano. Una tupla **vacía** (Keycloak local) MUST NOT restringir, igual que el login.
La regla aplica solo a altas nuevas: MUST NOT tocar filas existentes. Como corre antes del chequeo de
duplicado, un email fuera de dominio MUST recibir el mismo 422 exista o no su fila.

**Invitación.** La respuesta 201 MUST llevar `invitation.status ∈ {sent, failed, disabled}` según
`user-invitations §el-envio-es-best-effort-y-ocurre-despues-del-commit`: el resultado del envío MUST
NOT cambiar el código HTTP.

**Dar el rol en el alta exige lo mismo que darlo después.** Ese gate ya exige el **sujeto Admin**: para
una clave de administración, la resolución concede solo si el llamante es Admin. Crear un
administrador exige entonces **sujeto Admin ∧ clave de creación**: son dos actos, crear una fila (lo
gobierna la clave) y dar el rol (lo gobierna el sujeto Admin, el mismo predicado que
`put-users-admin-cambia-el-tipo-de-sujeto`). Un Admin con la clave de creación destildada MUST NOT
crear a nadie, ni Admin ni Miembro, y puede igual promover a un existente por `PUT`. MUST NOT
agregarse un chequeo inline repetido del sujeto Admin para la rama `is_admin=true`: no cambiaría
ningún comportamiento y ningún mutante podría verificarlo.

**Auditoría del alta de un administrador.** Un alta confirmada con la marca de administrador MUST
emitir exactamente una línea `admin_role_changed` en `INFO` por `mobeats_kb.audit`, después del
commit, con la misma forma que la del cambio de rol, `via=post_users` y el tipo anterior `absent`. El
alta de un Miembro, un 409 y un 422 MUST NOT emitirla.
(Previously: el gate se nombraba solo como *"el permiso de administración de creación de usuarios"*,
sin decir que ya exigía el sujeto Admin, y el alta de un administrador no dejaba ningún rastro. Luego:
no validaba el dominio del email —se podían dar de alta personas que nunca iban a poder entrar— y la
respuesta no informaba ninguna invitación.)

> ### DIVERGENCIA DELIBERADA DEL DOCUMENTO DEL CLIENTE — A VALIDAR CON TEKIIO
>
> **UC-R1 dice textualmente:** *"Si no tilda: se muestran y son **obligatorios**: Área, Sub-área,
> Nivel."* **Este requirement NO lo cumple, y el cambio es a propósito.** Se registra como
> divergencia y no se redacta como si el spec siempre hubiera dicho esto.
>
> **Qué cambió:** los tres campos pasaron de obligatorios a un sujeto opcional (par `(Área, Nivel)`
> completo o ausente; Sub-área opcional pero nunca sola).
>
> **Por qué, tres razones y ninguna es de conveniencia:**
>
> 1. **El auto-aprovisionamiento no obliga a asignar Área**, así que la creación tampoco debería.
>    Un usuario creado sin sujeto queda en el MISMO estado que un auto-aprovisionado —existe, sin
>    acceso, esperando asignación— y ese estado ya es válido en la base
>    (`users_subject_shape CHECK (NOT (is_admin AND level_id IS NOT NULL))`, migración
>    `20260903_0002_b5c6d7e8f9a0`).
> 2. **La rama obligatoria era inalcanzable en todo despliegue.** `subareas` se LEE en dos lugares
>    y no se ESCRIBE en ninguno: cero `INSERT INTO subareas` en `src/`, en `scripts/` y en las 16
>    versiones de Alembic. Con `subarea_id` obligatorio y verificado por `JOIN subareas`, el
>    endpoint respondía **422 para cualquier cuerpo de Miembro**. Cumplir UC-R1 al pie de la letra
>    exige antes el CRUD de sub-áreas (permiso `crear_editar_subareas`, previsto y no implementado).
> 3. **Área y Nivel tienen que ir juntos**, y eso NO sale de UC-R1 sino del modelo: los grants
>    están keyeados por `(área, nivel)` en `level_area_access`, así que "Área sola" no denota
>    ningún acceso posible.
>
> **Qué NO cambió, y es lo que hay que confirmar con el cliente:** la pantalla de alta puede seguir
> mostrando los tres campos y pidiéndolos en la UI. Lo que este requirement fija es que el
> **servidor** los acepta ausentes. Si Tekiio confirma que la obligatoriedad es de producto y no de
> API, el lugar de esa regla es el formulario, no el endpoint.
>
> **Consecuencia de contrato:** ningún cliente se rompe (el cuerpo con los tres campos sigue siendo
> válido); lo que se agrega es un cuerpo que antes era 422.

#### Scenario: crear un Miembro de área devuelve 201 en pending

- **GIVEN** un administrador con el permiso concedido y un email sin fila previa
- **WHEN** `POST /users` con nombre, apellido, email, Área, Sub-área y Nivel, sin la marca de administrador
- **THEN** HTTP 201 y la fila queda `status='pending'` vinculada a ese Área y Nivel
- _Verificación pytest:_ `test_post_users_creates_pending_user_with_grant` — test EXISTENTE, **a reescribir** conservando el nombre

#### Scenario: crear un usuario sin ningún sujeto devuelve 201 en pending

- **GIVEN** un administrador con el permiso concedido y un email sin fila previa
- **WHEN** `POST /users` con nombre, apellido y email, sin la marca de administrador y sin Área, Sub-área ni Nivel
- **THEN** HTTP 201, la fila queda `status='pending'` sin sujeto, y el payload devuelve el sujeto vacío (`is_admin: false` y los cinco campos restantes en `null`)
- **AND** la verificación de coherencia contra la base MUST NOT ejecutarse: correrla con los tres en `NULL` devuelve cero filas, o sea un 422 permanente
- _Verificación pytest:_ `test_post_users_creates_a_member_without_any_subject`

#### Scenario: crear un Miembro con el par y sin Sub-área devuelve 201

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Área y Nivel, y sin Sub-área
- **THEN** HTTP 201 y el sujeto devuelto lleva Área y Nivel resueltos con `subarea_id`/`subarea_name` en `null`
- _Verificación pytest:_ `test_post_users_creates_a_member_with_the_pair_and_no_subarea`

#### Scenario: crear un administrador no acepta Área ni Nivel

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con la marca de administrador **y** un Área o un Nivel en el cuerpo
- **THEN** la respuesta es 422 en `application/problem+json`
- _Verificación pytest:_ `test_post_users_admin_rejects_area_and_level`

#### Scenario: un Admin sin la clave de creación no puede crear un administrador

- **GIVEN** el sujeto Admin con `crear_editar_desactivar_usuarios` destildada
- **WHEN** `POST /users` con la marca de administrador
- **THEN** 403 y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_admin_by_admin_without_the_creation_key_returns_403` (integración)

#### Scenario: un Miembro no puede crear un administrador

- **GIVEN** un Miembro con los 5 permisos de plataforma concedidos
- **WHEN** `POST /users` con la marca de administrador
- **THEN** 403 y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_admin_by_a_member_returns_403` (integración)

#### Scenario: el alta de un administrador se audita y la de un Miembro no

- **GIVEN** el logging real configurado, leído en el logger raíz
- **WHEN** un Admin crea un administrador y después un Miembro
- **THEN** hay exactamente una línea `admin_role_changed` con `via=post_users`, el id del creado y `before_is_admin=absent`
- _Verificación pytest:_ `test_post_users_admin_emits_the_audit_line_and_member_does_not` (integración)

#### Scenario: un alta de administrador rechazada con 409 o 422 no se audita

- **GIVEN** el logging real configurado, leído en el logger raíz
- **WHEN** un Admin intenta crear un administrador con un email que ya existe (409) y otro con Área y Nivel (422)
- **THEN** no se emite ninguna línea `admin_role_changed`
- _Verificación pytest:_ `test_post_users_admin_rejected_with_409_or_422_emits_no_audit_line` (integración; el 409 mata el mutante que mueve el log a un `finally:`. Con `is_admin=true` el único 422 es el de forma, que Pydantic levanta antes del handler: la verificación de coherencia solo corre para un Miembro)

#### Scenario: un par (Área, Nivel) incompleto es 422 nombrando el campo que falta

> **Un eje por escenario, deliberadamente.** Un negativo que violara los dos ejes a la vez sería
> rescatado por la otra guarda al relajar una: la mutación moriría en el lugar equivocado y dejaría
> creer que se probó lo que se mutó. Ya pasó en este ciclo con las dos FKs compuestas de
> `level_area_access`.

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Área, sin Nivel y sin Sub-área
- **THEN** 422 en `application/problem+json` y el detalle nombra `level_id`
- _Verificación pytest:_ `test_post_users_rejects_an_area_without_its_level`

#### Scenario: un Nivel sin su Área es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Nivel, sin Área y sin Sub-área
- **THEN** 422 en `application/problem+json` y el detalle nombra `area_id`
- _Verificación pytest:_ `test_post_users_rejects_a_level_without_its_area`

#### Scenario: una Sub-área sin el par (Área, Nivel) es 422

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Sub-área y sin Área ni Nivel
- **THEN** 422 en `application/problem+json` y el detalle nombra `area_id` y `level_id`
- _Verificación pytest:_ `test_post_users_rejects_a_subarea_without_the_area_and_level_pair`

#### Scenario: una Sub-área declarada que no existe es 422, no 500

> Este eje sería INVISIBLE sin su propio escenario. Con `JOIN subareas`, un `subarea_id`
> inexistente daba cero filas y caía en "alguno de los ids no existe". Al pasar a `LEFT JOIN` —lo
> que la Sub-área opcional exige— la fila **vuelve**, con las columnas de Sub-área en `NULL`, que
> es exactamente lo que también devuelve un cuerpo que NO pidió Sub-área. Los dos casos se
> distinguen por el cuerpo, no por la fila.

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con Área, Nivel y un `subarea_id` que no existe
- **THEN** 422, nunca 500, y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_rejects_a_subarea_that_does_not_exist_with_422_not_500`

#### Scenario: un Área o un Nivel desconocidos son 422, no 500

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con un `area_id` o un `level_id` que no existen
- **THEN** 422, nunca 500, y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_rejects_an_unknown_area_or_level_with_422_not_500` — test EXISTENTE, **a renombrar** desde test_post_users_rejects_an_unknown_level_or_subarea_with_422_not_500 (sin backticks a proposito: es un nombre RETIRADO, no una cita pendiente, y el control de citas contra el codigo lo contaria como MUST colgado. El nombre viejo afirmaba cubrir la Sub-área, eje que el `LEFT JOIN` le sacó)

#### Scenario: el Nivel y la Sub-área MUST pertenecer al Área declarada

> `area_levels` y `subareas` apuntan a `areas` por **separado**, así que un Nivel de Tecnología con
> una Sub-área de Marketing pasa las dos FKs compuestas y deja una fila cuyo sujeto no significa
> nada. Ninguna constraint cubre esto.

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con un Nivel y una Sub-área de áreas distintas
- **THEN** 422 y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_rejects_a_level_and_subarea_from_different_areas` — test EXISTENTE, sin cambios

#### Scenario: crear usuario con email ya existente responde 409

- **GIVEN** un email con fila existente
- **WHEN** `POST /users` con ese email
- **THEN** HTTP 409, no 500
- _Verificación pytest:_ `test_post_users_duplicate_email_returns_409_not_500` — test EXISTENTE, sin cambios

#### Scenario: un email fuera de los dominios del Workspace es 422 con los dominios ordenados

- **GIVEN** `google_workspace_hds=("tekiio.com.ar", "tekiio.com")`
- **WHEN** `POST /users` con `persona@gmail.com`
- **THEN** 422 `email_domain_not_allowed` con `allowed_domains=["tekiio.com", "tekiio.com.ar"]` y ninguna fila escrita
- _Verificación pytest (unit):_ `test_post_users_rejects_an_email_outside_the_workspace_domains_with_sorted_domains` — a crear

#### Scenario: la comparación ignora mayúsculas y es exacta

- **GIVEN** `google_workspace_hds=("tekiio.com",)`
- **WHEN** se evalúan `Ana@TEKIIO.com`, `ana@ventas.tekiio.com` y `ana@tekiio.com.evil.io`
- **THEN** el primero se acepta; los otros dos se rechazan
- _Verificación pytest (unit):_ `test_allowed_email_domain_ignores_case_and_rejects_subdomains_and_suffixes` — a crear (mutantes obligatorios: quitar `casefold`, `==` → `endswith`)

#### Scenario: sin dominios configurados no hay restricción

- **GIVEN** `google_workspace_hds=()`
- **WHEN** `POST /users` con `persona@cualquiera.org`
- **THEN** 201
- _Verificación pytest (unit):_ `test_post_users_accepts_any_domain_when_the_workspace_domains_are_empty` — a crear (mutante obligatorio: tupla vacía → rechazo)

#### Scenario: un email fuera de dominio no revela si ya existe

- **GIVEN** una fila existente con `viejo@gmail.com` (anterior a la regla) y `google_workspace_hds=("tekiio.com",)`
- **WHEN** `POST /users` con `viejo@gmail.com` y con `nuevo@gmail.com`
- **THEN** los dos responden el mismo 422 `email_domain_not_allowed`, y la fila existente queda intacta
- _Verificación pytest (integración):_ `test_post_users_domain_check_runs_before_the_duplicate_check` — a crear

#### Scenario: el alta informa el estado de la invitación

- **GIVEN** el flag de invitaciones apagado
- **WHEN** `POST /users` crea un usuario
- **THEN** 201 y el cuerpo lleva `invitation.status="disabled"` además de los campos de siempre
- _Verificación pytest (unit):_ `test_post_users_response_carries_the_invitation_status` — a crear
