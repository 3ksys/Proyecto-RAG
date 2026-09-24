# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`.

- **ADDED** `put-users-admin-cambia-el-tipo-de-sujeto`: el único camino por API para cambiar el tipo
  de un usuario existente (`design.md` D1, D2, D3, D7, D8, D9).
- **MODIFIED** `post-users-crea-usuario-pending-con-area-y-nivel-o-admin`: el gate se dice explícito
  (clave de creación ∧ sujeto Admin) y el alta con `is_admin=true` deja una línea de auditoría
  (`design.md` D5, D8). Se copia entero.
- **MODIFIED** `patch-users-asigna-el-sujeto-de-un-usuario-existente` (`:1033`), agregado en la limpieza
  post-4R: un `user_id` que no es UUID es 422 en el borde (RESILIENCE-002 / RELIABILITY-002), y un
  `PATCH` concurrente con una promoción del mismo usuario responde 422 y no 500 (RESILIENCE-001). Su
  cláusula *"MUST NOT cambiar el tipo de sujeto"* sigue vigente sin cambios. Se copia entero.

**Sin cambios, a propósito:**
- `get-permisos-de-administracion` (`:1883`): es el precedente del gate inline, no se toca.
- `require-org-para-endpoints-de-alcance-organizacion` (`:805`): su *"Todo endpoint protegido **de este
  cambio** MUST usar `require()` o `require_org()`"* está acotado al cambio que lo introdujo. La ruta
  nueva es una excepción declarada en `_NO_AUTHORIZATION_DECISION`, igual que `GET /admin/permissions`.

## ADDED Requirements

### Requirement: put-users-admin-cambia-el-tipo-de-sujeto

`PUT /users/{user_id}/admin` MUST existir y MUST ser el **único** camino por API para cambiar el tipo
de sujeto de un usuario existente: promoverlo a administrador o quitarle el rol. `PATCH /users/{user_id}`
MUST seguir sin nombrar `is_admin`.

**Gate.** MUST autorizar **solo** con la condición de ser el sujeto Admin, **sin depender de ninguna
de las 6 claves de administración**, incluida la mínima. MUST NOT expresarse con `require_org(...)`:
hoy `require_org("configurar_roles_y_permisos")` es equivalente en comportamiento, pero esa equivalencia
depende de que el mínimo siga siendo incondicional (`get-permisos-de-administracion`, `:1889-1906`).
Un sujeto no Admin MUST recibir 403 **antes** de cualquier lectura o escritura de la base.

**Cuerpo.** `{ "is_admin": <booleano> }`. El campo MUST ser obligatorio y sin default (un `{}` que
degradara sería una pérdida silenciosa), MUST aceptar solo un booleano JSON (no `"true"` ni `1`), y un
campo extra MUST responder 422.

**Respuestas.**

| Código | Cuándo |
|---|---|
| 200 | Cambio aplicado, o no-op. Cuerpo con la misma forma que una fila de `GET /users` (`UserManagementItem`) |
| 401 | Sin token o token revocado |
| 403 | El llamante no es el sujeto Admin |
| 404 | Objetivo inexistente o de otra organización (el mismo 404, sin oráculo de existencia) |
| 409 | Quitar el rol dejaría a la organización sin ningún Admin activo |
| 422 | Cuerpo inválido, o un `user_id` que no es un UUID (en el borde, sin acceso a la base) |

**Efecto de un cambio aplicado.**

- **Promover**: la fila queda `is_admin=true` con `level_id` y `subarea_id` en `NULL`. Área, Sub-área y
  Nivel se pierden: los tipos son excluyentes. El CHECK `users_subject_shape` cubre el Nivel pero **no**
  la Sub-área, así que su limpieza MUST sostenerla el endpoint.
- **Quitar el rol**: la fila queda `is_admin=false` y "Sin asignar" (Nivel y Sub-área en `NULL`, aunque
  la fila trajera una Sub-área residual). El Área y el Nivel se asignan después con el flujo de `PATCH`.
- **En los dos sentidos**, el piso de revocación del objetivo (`users.tokens_valid_from`) MUST subir a
  un instante **estrictamente posterior** al segundo del cambio: todo token del objetivo emitido
  hasta ese segundo inclusive MUST recibir 401. La guarda de revocación trunca al segundo
  (`identity-provisioning §el-piso-de-revocacion-de-un-usuario-nuevo-sale-del-token`), así que un piso
  igual a `now()` dejaría vivo un token del mismo segundo. Así el promovido y el degradado **MUST volver
  a iniciar sesión**, y su sesión nueva trae los claims de su tipo nuevo (decisión del usuario).
- `status` MUST NOT cambiar.

**No-op idempotente.** Si el objetivo ya tiene el tipo pedido, MUST responder 200 con la fila actual,
y MUST NOT escribir, subir el piso ni emitir la línea de auditoría.

**Guarda del último Admin activo.** Admin activo es `is_admin AND status='active'`; un Admin `pending`
(nunca inició sesión, como el del bootstrap) **no cuenta**. Al quitarle el rol a un objetivo que hoy es
Admin, MUST quedar **al menos un Admin activo distinto del objetivo** en la organización del llamante.
Si no queda, MUST responder 409 sin cambiar nada. Autodegradarse es el mismo predicado con
objetivo = actor: permitido solo si queda otro Admin activo. Solo cuentan los Admins de la propia
organización. La guarda MUST resistir quitas concurrentes: dos cambios cruzados (A le quita el rol a B y
B a A, a la vez) MUST terminar con exactamente uno aplicado, el otro en 409, y un Admin activo. Promover
no pasa por la guarda.

**Auditoría.** Todo cambio aplicado MUST emitir exactamente **una** línea de log en nivel `INFO` por el
logger `mobeats_kb.audit`, **después** de confirmada la transacción (una línea por un cambio revertido
sería un registro falso). MUST llevar la organización, el actor, el objetivo, el tipo anterior y el
posterior, el Nivel y la Sub-área anteriores, y el origen (`via=put_admin_role`). MUST llevar solo
identificadores, nunca email ni nombre. El 409, el no-op y el 403 MUST NOT emitir la línea.

#### Scenario: un Admin promueve a un Miembro y pierde Área, Sub-área y Nivel

- **GIVEN** un Admin activo y un Miembro con Área, Sub-área y Nivel
- **WHEN** `PUT /users/{id}/admin` con `{"is_admin": true}`
- **THEN** 200 con la forma de una fila de `GET /users` y `subject.is_admin` verdadero
- **AND** la fila queda `is_admin=true`, `level_id` y `subarea_id` en `NULL`, `status` sin cambio
- _Verificación pytest:_ `test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape` — **a crear** (integración)

#### Scenario: quitar el rol deja al usuario Sin asignar, también con Sub-área residual

- **GIVEN** dos Admins activos, uno de ellos con una `subarea_id` residual
- **WHEN** se le quita el rol a ese Admin
- **THEN** 200, `is_admin=false`, `level_id` y `subarea_id` en `NULL`, y el sujeto devuelto vacío
- _Verificación pytest:_ `test_put_admin_role_demote_clears_a_residual_subarea` — **a crear** (integración)

#### Scenario: un Miembro con los 5 permisos de plataforma recibe 403

- **GIVEN** un Miembro con los 5 permisos de plataforma concedidos
- **WHEN** `PUT /users/{id}/admin` sobre cualquier usuario
- **THEN** 403 y la fila objetivo no cambia
- _Verificación pytest:_ `test_put_admin_role_member_with_every_platform_permission_gets_403_and_row_unchanged` — **a crear** (integración)

#### Scenario: un Admin con las 5 claves destildables apagadas puede promover y quitar el rol

- **GIVEN** un Admin con las 5 claves de administración destildables apagadas y otro Admin activo
- **WHEN** promueve a un Miembro y, después, le quita el rol a otro Admin
- **THEN** las dos respuestas son 200
- _Verificación pytest:_ `test_put_admin_role_admin_with_every_toggleable_admin_key_off_can_promote_and_demote` — **a crear** (integración)

#### Scenario: la ruta no depende de ningún require_org

- **GIVEN** la app FastAPI de producción
- **WHEN** se recorren recursivamente las dependencias de `PUT /users/{user_id}/admin`
- **THEN** ninguna es un closure de `require_org`, y la ruta figura razonada en `_NO_AUTHORIZATION_DECISION`
- _Verificación pytest:_ `test_put_admin_role_route_depends_on_no_require_org` — **a crear** (unit; es lo único que mata el mutante equivalente `require_org("configurar_roles_y_permisos")`)

#### Scenario: quitarle el rol al último Admin activo responde 409 y no cambia nada

- **GIVEN** una organización con un solo Admin activo
- **WHEN** ese Admin se quita el rol a sí mismo
- **THEN** 409 y la fila, su piso de revocación y el log quedan como estaban
- _Verificación pytest:_ `test_put_admin_role_demoting_the_last_active_admin_returns_409_and_changes_nothing` — **a crear** (integración)

#### Scenario: con otro Admin activo, autodegradarse está permitido

- **GIVEN** dos Admins activos, A y B
- **WHEN** A se quita el rol a sí mismo
- **THEN** 200 y A queda Sin asignar
- _Verificación pytest:_ `test_put_admin_role_self_demotion_succeeds_when_another_active_admin_exists` — **a crear** (integración)

#### Scenario: un Admin pending no salva al último Admin activo

- **GIVEN** un Admin activo A y un Admin `pending` P
- **WHEN** A se quita el rol a sí mismo
- **THEN** 409
- _Verificación pytest:_ `test_put_admin_role_pending_admin_does_not_count_for_the_guard` — **a crear** (integración)

#### Scenario: los Admins de otra organización no cuentan

- **GIVEN** la org A con un solo Admin activo y la org B con varios
- **WHEN** el Admin de A se quita el rol
- **THEN** 409
- _Verificación pytest:_ `test_put_admin_role_admins_of_another_org_do_not_count_for_the_guard` — **a crear** (integración, dos orgs)

#### Scenario: dos quitas cruzadas concurrentes dejan exactamente un Admin activo

- **GIVEN** dos Admins activos A y B, y dos conexiones reales
- **WHEN** A le quita el rol a B y B a A, con la segunda esperando un lock de la primera
- **THEN** exactamente una responde 200 y la otra 409
- **AND** queda exactamente un Admin activo
- _Verificación pytest:_ `test_put_admin_role_concurrent_cross_demotions_leave_exactly_one_active_admin` — **a crear** (integración; la espera se detecta por `pg_stat_activity`, la aserción no depende del tiempo)

#### Scenario: el piso de revocación sube al promover y al quitar el rol

- **GIVEN** un Miembro y un Admin, cada uno con un token de `iat` 60 s atrás que hoy pasa
- **WHEN** se promueve al Miembro y se le quita el rol al Admin
- **THEN** los dos tokens reciben 401
- **AND** un token emitido con `iat` igual o posterior al piso nuevo pasa
- _Verificación pytest:_ `test_put_admin_role_revokes_older_tokens_on_promote_and_on_demote` — **a crear** (integración)

#### Scenario: el piso no deja vivo un token del mismo segundo

> El piso sale del **reloj de la app** (el mismo `int(time.time())` que pone el `iat` del token de
> sesión), calculado en Python en UTC como el techo al segundo siguiente y pasado como parámetro del
> `UPDATE`; **nunca** de `now()` de Postgres, cuyo reloj puede estar desfasado del de la app.

- **GIVEN** el reloj de la app congelado en un instante con fracción (p. ej. `1_800_000_000.4`)
- **WHEN** se aplica un cambio de tipo sobre el objetivo
- **THEN** el piso guardado es el segundo siguiente (`1_800_000_001`), con fracción cero
- **AND** un token del objetivo con `iat` en el mismo segundo (`1_800_000_000`) recibe 401
- **AND** un token con `iat` en el segundo siguiente (`1_800_000_001`) pasa
- _Verificación pytest:_ `test_put_admin_role_floor_is_the_next_whole_second` — **a crear** (integración)

#### Scenario: pedir el tipo actual es un no-op

- **GIVEN** un Admin activo que pide promover a otro que ya es Admin
- **WHEN** `PUT /users/{id}/admin` con `{"is_admin": true}`
- **THEN** 200 con la fila actual, sin cambio de `tokens_valid_from` ni línea de auditoría
- _Verificación pytest:_ `test_put_admin_role_noop_does_not_write_raise_the_floor_or_log` — **a crear** (integración)

#### Scenario: objetivo inexistente o de otra organización es 404

- **GIVEN** un Admin activo
- **WHEN** `PUT /users/{id}/admin` con un id que no existe y, por separado, con uno de otra org
- **THEN** 404 en los dos casos, sin escritura
- _Verificación pytest:_ `test_put_admin_role_unknown_or_foreign_user_returns_404` — **a crear** (integración)

#### Scenario: un cuerpo inválido es 422

- **GIVEN** un Admin activo
- **WHEN** el cuerpo es `{}`, `{"is_admin": "true"}` o trae un campo extra
- **THEN** 422 en los tres casos y ningún acceso a la base
- _Verificación pytest:_ `test_put_admin_role_rejects_an_invalid_body_with_422` — **a crear** (unit, parametrizado)

#### Scenario: un user_id que no es UUID es 422, no 500

- **GIVEN** un Admin activo
- **WHEN** `PUT /users/{id}/admin` con un id que no es un UUID (`not-a-uuid`, `123`, un UUID con un carácter de menos)
- **THEN** 422 en `application/problem+json`, el detalle nombra `user_id`, y ningún acceso a la base
- **AND** un UUID válido que no existe sigue siendo 404 (escenario anterior)
- _Verificación pytest:_ `test_put_admin_role_malformed_user_id_returns_422_without_touching_the_database` (unit, parametrizado)

> Tipado como texto, el id llegaba a la comparación contra la columna `uuid` y Postgres levantaba
> `DataError`: un 500 en una ruta donde todo otro rechazo es un 4xx deliberado. Hallazgo compartido
> por dos lentes del 4R (RESILIENCE-002, RELIABILITY-002).

#### Scenario: un cambio aplicado emite una línea de auditoría después del commit

- **GIVEN** el logging real configurado (`configure_logging`), leído en el logger raíz y no con `caplog`
- **WHEN** un Admin promueve a un Miembro y después le quita el rol a otro Admin
- **THEN** hay exactamente dos líneas `admin_role_changed` en `INFO`, con org, actor, objetivo, antes, después y `via=put_admin_role`, y sin email
- _Verificación pytest:_ `test_admin_role_change_emits_one_audit_line_after_commit` — **a crear** (integración)

#### Scenario: un 409 o un no-op no emiten auditoría

- **GIVEN** el logging real configurado
- **WHEN** un cambio responde 409 y otro es un no-op
- **THEN** no se emite ninguna línea `admin_role_changed`
- _Verificación pytest:_ `test_admin_role_change_rejected_or_noop_emits_no_audit_line` — **a crear** (integración)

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
sin decir que ya exigía el sujeto Admin, y el alta de un administrador no dejaba ningún rastro.)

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
- _Verificación pytest:_ `test_post_users_admin_by_admin_without_the_creation_key_returns_403` — **a crear** (integración)

#### Scenario: un Miembro no puede crear un administrador

- **GIVEN** un Miembro con los 5 permisos de plataforma concedidos
- **WHEN** `POST /users` con la marca de administrador
- **THEN** 403 y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_admin_by_a_member_returns_403` — **a crear** (integración)

#### Scenario: el alta de un administrador se audita y la de un Miembro no

- **GIVEN** el logging real configurado, leído en el logger raíz
- **WHEN** un Admin crea un administrador y después un Miembro
- **THEN** hay exactamente una línea `admin_role_changed` con `via=post_users`, el id del creado y `before_is_admin=absent`
- _Verificación pytest:_ `test_post_users_admin_emits_the_audit_line_and_member_does_not` — **a crear** (integración)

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

### Requirement: patch-users-asigna-el-sujeto-de-un-usuario-existente

`PATCH /users/{user_id}` MUST existir, y MUST autorizar contra el permiso de administración
`asignar_area_subarea_nivel` (uno de los 6 de `ADMIN_PERMISSION_KEYS`, distinto del que gatea
`GET`/`POST /users`).

**Por qué es un requirement nuevo y no un detalle de implementación:** hasta este cambio no había
NINGUNA vía por API para asignarle sujeto a una fila que ya existe. `POST /users` sólo crea filas
nuevas, y un usuario auto-aprovisionado nace sin Área, sin Nivel y sin marca de administrador (PR2a
cerró su fail-open). Desde que el sujeto del alta es opcional, ese estado es además el caso normal.
**Sin este endpoint, "sin sujeto" es un estado del que no se sale**: la fila existe, no tiene ningún
acceso, y ninguna pantalla puede cambiarlo. Es lo que bloqueaba la mitad de edición de la pantalla
de Usuarios (deuda P1 de PR2b), no el frontend.

El cuerpo MUST aceptar Área, Sub-área y Nivel, todos opcionales, con **exactamente la misma forma**
que `POST /users`:

- Área y Nivel son un par: los dos o ninguno; el par incompleto MUST responder 422 nombrando el
  campo que falta.
- Sub-área es opcional pero MUST NOT viajar sola.
- El cuerpo vacío (`{}`) MUST **retirar** el sujeto. Sin esa rama, una asignación equivocada no se
  revierte por API.

MUST verificar la coherencia cross-área contra la base con la misma verificación que el alta: el
Nivel y la Sub-área MUST pertenecer a la Área declarada. `area_levels` y `subareas` apuntan a
`areas` por **separado**, así que un Nivel de Tecnología con una Sub-área de Marketing satisface
las dos FKs compuestas y **ninguna constraint se opone**.

El endpoint MUST NOT cambiar el tipo de sujeto ni el `status`:

- No MUST aceptar un campo `is_admin`, y un cuerpo que lo traiga MUST responder 422 —no ignorarlo
  en silencio, que dejaría al cliente creyendo que convirtió a alguien en administrador.
- Un `user_id` que sea administrador MUST responder 422: Admin y Miembro son tipos mutuamente
  excluyentes y el CHECK `NOT (is_admin AND level_id IS NOT NULL)` haría de la escritura un 500.
  Esto MUST valer también cuando la promoción es **concurrente**: la lectura del objetivo MUST
  bloquear su fila (`FOR UPDATE`), de modo que un `PATCH` que llega mientras `PUT /users/{user_id}/admin`
  tiene la fila tomada espere, lea la versión confirmada y responda 422, nunca 500.
- La escritura MUST nombrar sólo las columnas del sujeto de Miembro, de modo que la exclusión de
  tipos se sostenga **por construcción** y no por disciplina.

Un `user_id` inexistente —o no visible bajo RLS, que es el mismo caso a propósito, porque
distinguirlos sería un oráculo de existencia cross-tenant— MUST responder 404. Un `user_id` que **no es
un UUID** MUST responder 422 en `application/problem+json` antes de cualquier acceso a la base: el
parámetro del path se tipa como UUID, así que el valor nunca llega a la comparación contra la columna
`uuid` (que levantaría `DataError`, un 500).

La respuesta MUST tener la misma forma que una fila de `GET /users` (`UserManagementItem`), para que
la pantalla que asigna y la que lista no lean dos formas del mismo hecho.

#### Scenario: sin el permiso de asignación, la respuesta es 403

- **GIVEN** un token de un administrador que tiene la gestión de usuarios pero **no**
  `asignar_area_subarea_nivel`
- **WHEN** `PATCH /users/{user_id}`
- **THEN** HTTP 403 en `application/problem+json`
- _Verificación pytest:_ `test_patch_users_without_the_assignment_permission_returns_403`

> El llamante **es** Admin y **sí** tiene la gestión de usuarios: el único eje que falla es la clave
> de asignación. Con un llamante que no fuera Admin, el 403 llegaría por la disyunción de sujetos y
> el test sería verde sin probar el permiso que dice probar.

#### Scenario: asignar el par (Área, Nivel) y la Sub-área a un usuario existente

- **GIVEN** un administrador con `asignar_area_subarea_nivel` y un usuario sin sujeto
- **WHEN** `PATCH /users/{user_id}` con Área, Sub-área y Nivel coherentes
- **THEN** HTTP 200, el payload lleva el sujeto resuelto (nombres de Área y Sub-área, número y alias
  del Nivel) y la fila queda persistida con ese Nivel y esa Sub-área
- **AND** la escritura MUST NOT nombrar `is_admin` ni `status`
- _Verificación pytest:_ `test_patch_users_assigns_the_area_and_level_pair_to_an_existing_user`
- _Verificación pytest:_ `test_patch_users_assigns_the_subject_and_the_row_is_persisted` (integración, Postgres real: que el `UPDATE` persista y que `users_subject_shape` no lo rechace son propiedades del motor, y contra un doble un CHECK que rechazara la escritura sería invisible)

#### Scenario: el cuerpo vacío retira el sujeto

- **GIVEN** un administrador con el permiso y un usuario con sujeto asignado
- **WHEN** `PATCH /users/{user_id}` con `{}`
- **THEN** HTTP 200, el sujeto devuelto está vacío, y las dos columnas quedan en `NULL`
- **AND** la verificación de coherencia MUST NOT ejecutarse
- _Verificación pytest:_ `test_patch_users_clears_the_subject_when_the_body_carries_no_ids`
- _Verificación pytest:_ `test_patch_users_clearing_the_subject_persists_the_nulls` (integración)

#### Scenario: un usuario inexistente es 404 y no escribe nada

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con un id que no existe
- **THEN** HTTP 404 en `application/problem+json` y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_unknown_user_returns_404_without_writing`

> **Este escenario necesita una aserción de no-vacuidad, y se descubrió midiéndolo.** El test pasaba
> con la ruta todavía inexistente: Starlette responde 404 cuando **ninguna** ruta matchea, así que
> "404" es indistinguible de "el endpoint no existe". Aseverar que el `SELECT` del objetivo **sí** se
> ejecutó es lo que ata el 404 al handler. Es otra instancia de la clase "un test que pasa por una
> razón distinta a su nombre".

#### Scenario: un user_id que no es UUID es 422, no 500

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con un id que no es un UUID
- **THEN** 422 en `application/problem+json`, el detalle nombra `user_id`, y ningún acceso a la base
- _Verificación pytest:_ `test_patch_users_malformed_user_id_returns_422_without_touching_the_database` (unit, parametrizado)

#### Scenario: un par (Área, Nivel) incompleto es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con Área, sin Nivel y sin Sub-área
- **THEN** 422 y el detalle nombra `level_id`
- _Verificación pytest:_ `test_patch_users_rejects_an_area_without_its_level`

#### Scenario: un Nivel sin su Área es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con Nivel, sin Área y sin Sub-área
- **THEN** 422 y el detalle nombra `area_id`
- _Verificación pytest:_ `test_patch_users_rejects_a_level_without_its_area`

#### Scenario: una Sub-área de otra Área es 422 y no escribe nada

- **GIVEN** un administrador con el permiso, y un Nivel y una Sub-área de la misma organización pero
  de Áreas distintas
- **WHEN** `PATCH /users/{user_id}`
- **THEN** 422, nunca 500, y la fila queda con el sujeto que tenía
- _Verificación pytest:_ `test_patch_users_rejects_a_subarea_from_another_area`
- _Verificación pytest:_ `test_patch_users_rejects_a_foreign_subarea_with_both_composite_fks_satisfied` (integración: la Sub-área foránea es de la MISMA organización, así que `(subarea_id, org_id)` la acepta; lo único que la rechaza es la comparación del handler. Contra un doble esa propiedad no se puede afirmar, habría que creerle al fixture)

#### Scenario: el objetivo es un administrador -> 422 y ningún UPDATE

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` donde ese usuario es administrador
- **THEN** 422 con la causa nombrada, y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_refuses_to_assign_a_subject_to_an_administrator`

#### Scenario: un PATCH concurrente con una promoción del mismo usuario es 422, no 500

- **GIVEN** una promoción del objetivo en curso (transacción abierta, fila bloqueada)
- **WHEN** `PATCH /users/{user_id}` con un Área y un Nivel coherentes, y la promoción confirma mientras el `PATCH` espera
- **THEN** 422 en `application/problem+json`, y la fila queda Admin con Nivel y Sub-área en `NULL`
- _Verificación pytest:_ `test_patch_users_concurrent_with_a_promotion_answers_422_not_500` (integración, dos conexiones `mobeats_app`: el test espera a que Postgres reporte al `PATCH` esperando un lock antes de confirmar la promoción)

#### Scenario: un cuerpo que intenta cambiar el tipo de sujeto es 422

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con un campo `is_admin` en el cuerpo
- **THEN** 422 y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_rejects_a_body_that_tries_to_change_the_subject_type`

> El default de Pydantic **descarta** el campo desconocido. Descartarlo devolvería 200 sin haber
> convertido a nadie, o sea la peor de las dos respuestas. `extra="forbid"` lo vuelve 422, que es la
> verdad. Misma razón por la que la rama de administrador del alta rechaza Área/Nivel en vez de
> ignorarlos.

#### Scenario: un usuario sin sujeto sigue apareciendo en el listado de gestión

> No es un escenario de este endpoint pero es su **precondición**: si el listado filtrara a los
> usuarios sin sujeto, el único que puede asignárselo no los vería, y este endpoint sería
> inalcanzable desde la UI. El `LEFT JOIN` de `_LIST_USERS_SQL` está puesto a propósito.

- **GIVEN** un usuario creado sin Área, Sub-área ni Nivel
- **WHEN** `GET /users`
- **THEN** el usuario aparece, con el sujeto vacío
- _Verificación pytest:_ `test_post_users_without_a_subject_persists_and_stays_visible_in_the_listing` (integración)
- _Verificación pytest:_ `test_get_users_management_shows_a_user_without_a_subject_instead_of_hiding_it` — test EXISTENTE, sin cambios
