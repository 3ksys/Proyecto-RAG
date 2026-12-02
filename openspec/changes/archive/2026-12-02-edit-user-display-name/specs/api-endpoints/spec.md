# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Carril **Medio** (capability nueva sobre una tabla ya
concedida a `mobeats_app`; sin migración, sin auth/RLS nueva, sin clave de permiso nueva). Fuente:
OpenProject #55744 y el diseño resuelto del orquestador (sin `proposal.md` ni `design.md`).

**Barrido de specs normativos.** Se grepearon `/users/{user_id}`, `crear_editar_desactivar_usuarios`
y `EditUserModal` en todo `openspec/specs/`. Resultado:

- `conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`: su
  inventario cubre **solo rutas de método `DELETE`**. La ruta nueva es `PUT` y no destruye filas: no
  cambia.
- `los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado`: enumera las rutas cuyos rechazos **de
  negocio** llevan `code`. La ruta nueva no tiene rechazos de negocio (solo 403, 404 de RLS y 422 de
  forma, ninguno con `code`), y el tope del alta es un 422 de forma de Pydantic, igual que el de
  administrador con Área. El conjunto cerrado **no cambia** y este delta no lo modifica.
- `patch-users-asigna-el-sujeto-de-un-usuario-existente`: no se extiende (un cuerpo vacío o parcial
  limpia el sujeto y un objetivo Admin es 422). No cambia; la ruta nueva lo declara.
- El guard `test_every_route_carries_an_authorization_decision` acepta `require_org` como decisión: la
  ruta nueva no requiere entrada en `_NO_AUTHORIZATION_DECISION`.
- `identity-provisioning` y `frontend-app-shell`: llevan su propio delta en este cambio.

## ADDED Requirements

### Requirement: put-users-display-name-edita-el-nombre-de-un-usuario

`PUT /users/{user_id}/display-name` MUST existir, autorizar con
`require_org("crear_editar_desactivar_usuarios")` —la misma clave que crea, desactiva y borra; MUST
NOT introducirse una clave nueva— y aceptar exactamente `{"display_name": <string>}`:

- Un campo extra, un `display_name` ausente o que no sea string MUST responder 422.
- El valor MUST recortarse de espacios en los extremos **antes** de validar su longitud; los espacios
  internos se conservan. Tras el recorte MUST tener entre **1 y 200** caracteres. El tope de 200 es el
  **mismo** que el del nombre derivado del alta (`post-users-crea-usuario-pending-con-area-y-nivel-o-admin`).
- Responde **200** con el item del usuario en la forma de `GET /users` (`UserManagementItem`).

Este endpoint es **dedicado** y no una extensión de `PATCH /users/{user_id}`: ese `PATCH` limpia el
sujeto ante un cuerpo vacío o parcial y rechaza objetivos Admin, y lo gatea otra clave.

**Qué escribe.** La escritura MUST nombrar **solo** la columna `display_name`: estado, sujeto,
`tokens_valid_from`, `idp_subject` e `invitation_last_sent_at` MUST quedar intactos. La fila MUST
bloquearse antes de decidir. Un valor que, tras el recorte, es **idéntico** (comparación exacta, con
mayúsculas) al guardado MUST responder 200 **sin escritura y sin auditoría**.

**A quién.** MUST permitirse sobre cualquier estado (`pending`, `active`, `inactive`), sobre un
objetivo administrador y sobre el propio llamante: renombrar no cambia acceso ni sesión.

**Errores.** Un id inexistente o de otra organización MUST responder 404 indistinguible (RLS), sin
`code`, con la misma forma que las demás rutas de usuarios. Un `user_id` que no es UUID MUST
responder 422. Ninguna respuesta de esta ruta lleva `code`.

**Propagación.** El nombre nuevo MUST ser el que vean, desde la respuesta siguiente, `GET /users`,
`GET /users/directory`, `GET /me` del renombrado y el saludo de toda invitación posterior a un
`pending` (`user-invitations`: el destinatario se lee de la fila).

#### Scenario: renombrar devuelve la fila con la forma del listado

- **GIVEN** un usuario `active` y un llamante con el permiso
- **WHEN** `PUT /users/{id}/display-name` con `{"display_name": "Ana Pérez"}`
- **THEN** 200 con la forma de un item de `GET /users` y `display_name="Ana Pérez"`; un `GET /users` posterior muestra el mismo valor
- _Verificación pytest (integración):_ `test_put_display_name_renames_and_returns_the_listing_shape` (`tests/integration/test_users_rename.py`) — a crear

#### Scenario: el valor se recorta antes de medir su longitud

- **GIVEN** el cuerpo de la ruta
- **WHEN** se valida `"  Ana  Pérez  "`, un nombre de 200 caracteres rodeado de espacios y uno de 201 caracteres
- **THEN** el primero queda `"Ana  Pérez"`, el segundo se acepta con 200 caracteres y el tercero es 422
- _Verificación pytest (unit):_ `test_display_name_request_strips_before_validating_the_length` (`tests/unit/test_users_router.py`) — a crear (mutante obligatorio: validar la longitud antes del recorte)

#### Scenario: el cuerpo es estricto

- **GIVEN** un llamante con el permiso
- **WHEN** el cuerpo es `{}`, `{"display_name": "   "}`, `{"display_name": 5}` o `{"display_name": "Ana", "email": "x@tekiio.com"}`
- **THEN** 422 en los cuatro y ninguna escritura
- _Verificación pytest (unit):_ `test_display_name_request_rejects_missing_blank_non_string_and_extra_fields` (`tests/unit/test_users_router.py`) — a crear

#### Scenario: la escritura toca solo display_name

- **GIVEN** un usuario `active` con Área, Nivel, `idp_subject`, `tokens_valid_from` e `invitation_last_sent_at` poblados
- **WHEN** se lo renombra
- **THEN** todas las columnas de la fila salvo `display_name` son iguales a las de antes
- _Verificación pytest (integración):_ `test_put_display_name_writes_only_the_display_name_column` (`tests/integration/test_users_rename.py`) — a crear (mutante obligatorio: agregar `tokens_valid_from` u otra columna al `UPDATE`)

#### Scenario: se permite sobre cualquier estado, sobre un Admin y sobre uno mismo

- **GIVEN** un `pending`, un `inactive`, un administrador y el propio llamante
- **WHEN** se renombra a cada uno
- **THEN** los cuatro responden 200 y conservan su estado y su tipo de sujeto
- _Verificación pytest (integración):_ `test_put_display_name_allows_pending_inactive_admin_and_self_targets` (`tests/integration/test_users_rename.py`) — a crear

#### Scenario: el mismo nombre es un no-op

- **GIVEN** un usuario con `display_name="Ana"`, y la configuración real de logging leída en el logger raíz
- **WHEN** `PUT /users/{id}/display-name` con `{"display_name": " Ana "}`
- **THEN** 200, la fila no se reescribe (su `xmin` no cambia) y no hay línea de auditoría
- _Verificación pytest (integración):_ `test_put_display_name_with_the_current_value_is_a_noop_without_write_or_audit` (`tests/integration/test_users_rename.py`) — a crear (mutante obligatorio: quitar el corte por valor idéntico)

#### Scenario: sin la clave de gestión de usuarios, 403

- **GIVEN** el sujeto Admin con `crear_editar_desactivar_usuarios` destildada y las demás claves concedidas, y por separado un Miembro
- **WHEN** cada uno llama a `PUT /users/{id}/display-name`
- **THEN** 403 en los dos y la fila no cambia
- _Verificación pytest (integración):_ `test_put_display_name_without_the_user_management_key_returns_403` (`tests/integration/test_users_rename.py`) — a crear (mutante obligatorio: cambiar la clave del gate por otra clave de administración)

#### Scenario: id inexistente, de otra organización o no UUID

- **GIVEN** un llamante con el permiso
- **WHEN** renombra un id inexistente, uno de otra organización y `not-a-uuid`
- **THEN** 404 y 404 indistinguibles y sin `code`; 422 — sin escritura en ningún caso
- _Verificación pytest (integración):_ `test_put_display_name_rejects_unknown_cross_org_and_non_uuid_ids` (`tests/integration/test_users_rename.py`) — a crear

#### Scenario: la invitación posterior a un pending saluda con el nombre nuevo

- **GIVEN** un `pending` renombrado a "Lucía Gómez" y el envío de invitaciones habilitado con un adapter de correo de prueba
- **WHEN** `POST /users/{id}/invitation`
- **THEN** el mensaje enviado saluda `Hola Lucía Gómez:`
- _Verificación pytest (integración):_ `test_resend_invitation_after_a_rename_greets_with_the_new_name` (`tests/integration/test_users_invitation.py`) — a crear

## MODIFIED Requirements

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

**Tope del nombre.** El `display_name` de la fila se **deriva** como `first_name` recortado, un
espacio y `last_name` recortado. Ese valor derivado —no cada campo por separado— MUST tener como
máximo **200** caracteres, el mismo tope que `put-users-display-name-edita-el-nombre-de-un-usuario`.
Excederlo MUST responder 422 en `application/problem+json` cuyo detalle nombra `first_name` y
`last_name`, **sin** `code` (es un rechazo de forma, como el de administrador con Área), antes de
tocar la base. El tope no aplica a filas existentes.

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
respuesta no informaba ninguna invitación. Luego (`edit-user-display-name`): el `display_name`
derivado no tenía tope de longitud.)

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

#### Scenario: el nombre derivado del alta tiene tope de 200 caracteres

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con nombre y apellido cuyo valor derivado (recortados y unidos por un espacio) mide 200 caracteres y, en otro pedido, 201
- **THEN** el primero responde 201 con ese `display_name`; el segundo responde 422 sin `code`, con un detalle que nombra `first_name` y `last_name`, y no se escribe ninguna fila
- _Verificación pytest (unit):_ `test_post_users_caps_the_derived_display_name_at_200_characters` (`tests/unit/test_users_router.py`) — a crear (mutante obligatorio: medir antes de recortar, o cambiar `>` por `>=`)

### Requirement: las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids

Después del commit de un borrado, una desactivación, una reactivación o un **renombre efectivos**,
MUST emitirse exactamente una línea `user_lifecycle_changed` en `INFO` por `mobeats_kb.audit` con
`org_id`, `actor_id`, `target_id`, `action=deleted|deactivated|reactivated|renamed`, `before_status` y
`after_status` (`absent` tras borrar; en un renombre los dos son el estado actual de la fila, que no
cambia). MUST NOT contener emails ni nombres: la línea de un renombre MUST NOT llevar ni el nombre
anterior ni el nuevo. Un rechazo (403, 404, 409, 422) o un no-op —incluido renombrar con el mismo
valor— MUST NOT emitirla.
(Previously: solo borrado, desactivación y reactivación emitían la línea; renombrar no existía.)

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

#### Scenario: un renombre efectivo emite una línea sin nombres

- **GIVEN** la configuración real de logging leída en el **logger raíz** (no solo `caplog`), y un usuario `active` llamado "Ana Viejo"
- **WHEN** se lo renombra a "Ana Nuevo"
- **THEN** hay exactamente una línea `user_lifecycle_changed` en `INFO` con `action=renamed`, `org_id`, `actor_id`, `target_id` y `before_status=active after_status=active`, y no contiene "Ana Viejo", "Ana Nuevo" ni el email
- _Verificación pytest (integración):_ `test_put_display_name_emits_one_renamed_audit_line_without_names` (`tests/integration/test_users_rename.py`) — a crear (mutante obligatorio: `.info` → `.debug`; `caplog` sobrevive a ese mutante)

#### Scenario: un renombre rechazado no se audita

- **GIVEN** la configuración real de logging leída en el logger raíz
- **WHEN** se renombra sin permiso (403), un id inexistente (404) y con un cuerpo en blanco (422)
- **THEN** no hay ninguna línea `user_lifecycle_changed`
- _Verificación pytest (integración):_ `test_rejected_renames_emit_no_audit_line` (`tests/integration/test_users_rename.py`) — a crear
