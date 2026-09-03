# Delta: api-endpoints

> **Cambio:** `areas-niveles-proyectos-mvp1`. Delta obligatorio por el retiro del enum `Role`.
> **Clasifiqué las 13 menciones en dos clases**, porque no todas son el mismo defecto:
> **normativas** (el texto del requirement define comportamiento en función de los valores del
> enum, o el contrato de la API los transporta) y **de fixture** (un escenario dice "un JWT con rol
> `viewer`" como forma abreviada de "un usuario que solo puede leer"). Este delta cubre las
> normativas; las de fixture están inventariadas al final con su destino.
> **Secciones NO normativas:** `Menciones de fixture` y `Destino de cada test citado`.

## RENAMED Requirements

### Requirement: post-users-crea-usuario-pending-con-rol → post-users-crea-usuario-pending-con-area-y-nivel-o-admin

(Reason: el nombre y el contrato del endpoint transportan un `role` del enum retirado. UC-R1 define
un alta con forma distinta: nombre, apellido, email y el checkbox "Es administrador"; si NO se
tilda, Área, Sub-área y Nivel son **obligatorios**; si se tilda, esos tres campos **no se piden**.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo. Es un
cambio de **contrato de API**, no un renombre interno: cualquier cliente que hoy envíe `role` deja
de ser válido.)

---

## MODIFIED Requirements

### Requirement: delete-source-action-delete-tier

`DELETE /projects/{project_id}/sources/{source_id}` MUST exigir un **permiso nombrado de borrado
de fuentes**, y MUST rechazar con 403 a todo llamante que no lo tenga. En éxito hace soft-delete de
la fila de la fuente y de sus chunks, purga los documentos de OpenSearch y el objeto raw de S3 de
esa fuente, y devuelve 204. Repetir la llamada sobre una fuente ya borrada MUST devolver 204
también y MUST re-ejecutar ambas purgas (camino idempotente de recuperación). Un id de fuente no
visible para el llamante MUST devolver 404. Una falla de purga posterior al commit de base MUST
aflorar como error no-2xx, nunca como un 204 silencioso.
(Previously: exigía `Action.DELETE`, *"held only by `org_admin` and `project_manager`"*, y
rechazaba explícitamente a los roles con solo `Action.WRITE` — `analyst`, `qa`.)

> **Supuesto explícito y hueco declarado**: **ninguno** de los 11 permisos del requerimiento
> autoriza borrar una fuente ajena. Ver `Hueco abierto` en el delta de `rbac-authorization`. Hasta
> que exista requirement, este spec asume que el permiso de borrado es un permiso de
> **administración** concedible solo al sujeto Admin, y MUST NOT ser concedible a un sujeto
> Área+Nivel. **Bloquea a `sdd-tasks`.**

#### Scenario: delete succeeds and purges every trace of the raw object

- GIVEN an existing source owned by the caller's collection
- WHEN a caller **holding the delete permission** calls DELETE on it
- THEN the response is 204, the source's chunks are soft-deleted, its OpenSearch documents are gone, and zero raw S3 objects remain for that source

#### Scenario: repeat delete is idempotent and re-runs both purges

- GIVEN a source already soft-deleted
- WHEN DELETE is called again on the same id
- THEN the response is 204 again, the original `deleted_at` is preserved, and both purge operations run again

#### Scenario: unknown or foreign source returns 404

- GIVEN a source id that does not exist or belongs to another collection
- WHEN DELETE is called
- THEN the response is 404

#### Scenario: a caller without the delete permission is refused

- GIVEN a caller who holds every other named permission but **not** the delete permission
- WHEN DELETE is called
- THEN the response is 403
- _Nota:_ reemplaza al escenario `a WRITE-only role is refused`, que probaba que un tier intermedio no alcanzaba. La propiedad —tener otras capacidades no concede esta— se preserva y ahora es más fuerte, porque ya no hay orden entre permisos

#### Scenario: a purge failure after commit surfaces as an error, not a silent success

- GIVEN the database soft-delete already committed, but the OpenSearch purge then raises
- WHEN the DELETE completes
- THEN the response is a 500-class error, not 204

---

### Requirement: require-org-para-endpoints-de-alcance-organizacion

MUST existir `require_org(action: Action)`, que autoriza contra el grant de alcance `org` del
llamante y MUST NOT resolver ni exigir un identificador de colección. Todo endpoint protegido de
este cambio MUST usar `require()` **o** `require_org()`; el guardián existente se generaliza a ese
invariante y su piso de sanidad (`>= 4`) sube.
(Previously: el escenario ilustraba con *"un usuario con grant de alcance `org` y rol `org_admin`"*.)

> Este requirement sobrevive casi intacto y es **el precedente que `general-query-scope` cita**:
> `require_org()` ya es la forma de autorizar un endpoint sin colección en scope. El retiro del
> enum solo cambia el sujeto del ejemplo.

#### Scenario: require_org autoriza sin mirar el identificador de colección

- **GIVEN** un usuario cuyo sujeto es Admin y tiene concedido el permiso de administración que la operación exige
- **WHEN** se invoca `require_org(...)`
- **THEN** retorna la identidad sin exigir un identificador de colección en ningún lado de la request
- _Verificación pytest:_ `test_require_org_authorizes_without_project_id` — test EXISTENTE, **a reapuntar** (conservar el nombre es aceptable solo si se renombra junto con la columna; si el nombre se conserva, MUST actualizarse su cuerpo)

#### Scenario: el guardián acepta require_org como decisión de autorización válida

- **GIVEN** un endpoint protegido que usa `require_org()` en vez de `require()`
- **WHEN** corre el guardián generalizado
- **THEN** no lo marca como bypass, y sigue exigiendo scope resuelto en los que usan `require()`
- _Verificación pytest:_ `test_guard_accepts_require_org_as_valid_authorization_decision` — test EXISTENTE, sin cambios

---

### Requirement: get-users-gestion-de-org-admin

`GET /users` MUST autorizar con `require_org(...)` contra el permiso de administración de gestión
de usuarios, y devolver, por usuario: fila completa (email, `status`, `display_name`) más su
**sujeto** —Área, Sub-área y Nivel, o la marca de administrador— y su estado. MUST NOT devolver un
campo `role` con un valor del enum retirado.
(Previously: devolvía `role` y `status` por usuario, y el escenario positivo usaba un token de rol
`org_admin`.)

#### Scenario: sin el permiso de gestión de usuarios, la respuesta es 403

- **GIVEN** un token de un usuario cuyo sujeto no tiene concedida la gestión de usuarios
- **WHEN** `GET /users`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_users_management_viewer_returns_403` — test EXISTENTE, **a renombrar** a `test_get_users_management_without_permission_returns_403` (el nombre viejo nombra un rol retirado)

#### Scenario: con el permiso, lista usuarios con su sujeto y estado

- **GIVEN** un token de un administrador con la gestión de usuarios concedida
- **WHEN** `GET /users`
- **THEN** HTTP 200 y cada item incluye su Área/Sub-área/Nivel o la marca de administrador, más `status`
- **AND** ningún item contiene un campo `role` con un valor del enum retirado
- _Verificación pytest:_ `test_get_users_management_admin_returns_role_and_status` — test EXISTENTE, **a reescribir y renombrar** a `test_get_users_management_returns_subject_and_status`

---

### Requirement: get-users-directory-solo-autenticado-sin-datos-sensibles

`GET /users/directory` MUST autorizar solo con la identidad autenticada (sin `require()` ni
`require_org()`) y devolver `{id, display_name, email}` de usuarios `status='active'` — y **nada
más**: NUNCA `role`, `status` ni `idp_subject`.

**El directorio MUST filtrarse server-side por Área y Nivel del llamante** cuando se lo usa para
elegir destinatario de una compartición (UC-R3, `conversation-sharing-area-level`): el listado
completo de usuarios de otras áreas y niveles MUST NOT viajar al navegador.
(Previously: no decía nada sobre filtrar por Área+Nivel; el escenario positivo usaba un token de
rol `viewer`.)

#### Scenario: cualquier usuario autenticado puede leer el directorio

- **GIVEN** un token de un Miembro de área sin permisos de plataforma concedidos
- **WHEN** `GET /users/directory`
- **THEN** HTTP 200
- _Verificación pytest:_ `test_get_users_directory_viewer_returns_200` — test EXISTENTE, **a renombrar** a `test_get_users_directory_any_authenticated_user_returns_200`

#### Scenario: el directorio no expone role, status ni idp_subject

- **GIVEN** un token válido cualquiera
- **WHEN** `GET /users/directory`
- **THEN** ningún item del body contiene las claves `role`, `status` ni `idp_subject`
  (aserción sobre claves ausentes, no solo sobre las presentes)
- _Verificación pytest:_ `test_get_users_directory_payload_omits_role_status_idp_subject` — test EXISTENTE, sin cambios

#### Scenario: como buscador de destinatarios, filtra por Área y Nivel en el servidor

- **GIVEN** una organización con usuarios en varias áreas y niveles
- **AND** un llamante de `Tecnología` Nivel 1
- **WHEN** se consulta el directorio en modo buscador de destinatarios
- **THEN** el payload contiene solo usuarios de `Tecnología` Nivel 1
- _Verificación pytest:_ `test_share_recipient_search_filters_server_side` — **a crear** (compartido con `conversation-sharing-area-level`)

---

### Requirement: post-users-crea-usuario-pending-con-area-y-nivel-o-admin

`POST /users` MUST autorizar contra el permiso de administración de creación de usuarios, y
validar el cuerpo así:

- Si el usuario se marca como **administrador**, el cuerpo MUST NOT aceptar Área, Sub-área ni Nivel.
- Si **no** se marca, el sujeto es **opcional**, con esta forma:
  - Área y Nivel son un **par**: MUST venir los dos o ninguno. El par incompleto MUST responder 422
    con un mensaje que nombre el campo que falta.
  - Sub-área es **opcional por sí misma**, pero MUST NOT viajar sola: sin el par, MUST responder 422.

MUST crear la fila con `status='pending'` más el vínculo a su sujeto cuando el cuerpo lo trae. Un
email ya existente MUST responder 409, no 500. El cuerpo MUST NOT aceptar un campo `role` con un
valor del enum retirado.
(Previously: validaba `{email, role}` y creaba la fila más su grant, con `role: "viewer"` como
ejemplo del escenario feliz.)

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
- _Verificación pytest:_ `test_post_users_creates_a_member_without_any_subject` — **a crear**

#### Scenario: crear un Miembro con el par y sin Sub-área devuelve 201

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Área y Nivel, y sin Sub-área
- **THEN** HTTP 201 y el sujeto devuelto lleva Área y Nivel resueltos con `subarea_id`/`subarea_name` en `null`
- _Verificación pytest:_ `test_post_users_creates_a_member_with_the_pair_and_no_subarea` — **a crear**

#### Scenario: crear un administrador no acepta Área ni Nivel

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con la marca de administrador **y** un Área o un Nivel en el cuerpo
- **THEN** la respuesta es 422 en `application/problem+json`
- _Verificación pytest:_ `test_post_users_admin_rejects_area_and_level` — **a crear**

#### Scenario: un par (Área, Nivel) incompleto es 422 nombrando el campo que falta

> **Un eje por escenario, deliberadamente.** Un negativo que violara los dos ejes a la vez sería
> rescatado por la otra guarda al relajar una: la mutación moriría en el lugar equivocado y dejaría
> creer que se probó lo que se mutó. Ya pasó en este ciclo con las dos FKs compuestas de
> `level_area_access`.

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Área, sin Nivel y sin Sub-área
- **THEN** 422 en `application/problem+json` y el detalle nombra `level_id`
- _Verificación pytest:_ `test_post_users_rejects_an_area_without_its_level` — **a crear**

#### Scenario: un Nivel sin su Área es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Nivel, sin Área y sin Sub-área
- **THEN** 422 en `application/problem+json` y el detalle nombra `area_id`
- _Verificación pytest:_ `test_post_users_rejects_a_level_without_its_area` — **a crear**

#### Scenario: una Sub-área sin el par (Área, Nivel) es 422

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Sub-área y sin Área ni Nivel
- **THEN** 422 en `application/problem+json` y el detalle nombra `area_id` y `level_id`
- _Verificación pytest:_ `test_post_users_rejects_a_subarea_without_the_area_and_level_pair` — **a crear**

#### Scenario: una Sub-área declarada que no existe es 422, no 500

> Este eje sería INVISIBLE sin su propio escenario. Con `JOIN subareas`, un `subarea_id`
> inexistente daba cero filas y caía en "alguno de los ids no existe". Al pasar a `LEFT JOIN` —lo
> que la Sub-área opcional exige— la fila **vuelve**, con las columnas de Sub-área en `NULL`, que
> es exactamente lo que también devuelve un cuerpo que NO pidió Sub-área. Los dos casos se
> distinguen por el cuerpo, no por la fila.

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con Área, Nivel y un `subarea_id` que no existe
- **THEN** 422, nunca 500, y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_rejects_a_subarea_that_does_not_exist_with_422_not_500` — **a crear**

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

---

## ADDED Requirements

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
- La escritura MUST nombrar sólo las columnas del sujeto de Miembro, de modo que la exclusión de
  tipos se sostenga **por construcción** y no por disciplina.

Un `user_id` inexistente —o no visible bajo RLS, que es el mismo caso a propósito, porque
distinguirlos sería un oráculo de existencia cross-tenant— MUST responder 404.

La respuesta MUST tener la misma forma que una fila de `GET /users` (`UserManagementItem`), para que
la pantalla que asigna y la que lista no lean dos formas del mismo hecho.

#### Scenario: sin el permiso de asignación, la respuesta es 403

- **GIVEN** un token de un administrador que tiene la gestión de usuarios pero **no**
  `asignar_area_subarea_nivel`
- **WHEN** `PATCH /users/{user_id}`
- **THEN** HTTP 403 en `application/problem+json`
- _Verificación pytest:_ `test_patch_users_without_the_assignment_permission_returns_403` — **a crear**

> El llamante **es** Admin y **sí** tiene la gestión de usuarios: el único eje que falla es la clave
> de asignación. Con un llamante que no fuera Admin, el 403 llegaría por la disyunción de sujetos y
> el test sería verde sin probar el permiso que dice probar.

#### Scenario: asignar el par (Área, Nivel) y la Sub-área a un usuario existente

- **GIVEN** un administrador con `asignar_area_subarea_nivel` y un usuario sin sujeto
- **WHEN** `PATCH /users/{user_id}` con Área, Sub-área y Nivel coherentes
- **THEN** HTTP 200, el payload lleva el sujeto resuelto (nombres de Área y Sub-área, número y alias
  del Nivel) y la fila queda persistida con ese Nivel y esa Sub-área
- **AND** la escritura MUST NOT nombrar `is_admin` ni `status`
- _Verificación pytest:_ `test_patch_users_assigns_the_area_and_level_pair_to_an_existing_user` — **a crear**
- _Verificación pytest:_ `test_patch_users_assigns_the_subject_and_the_row_is_persisted` — **a crear** (integración, Postgres real: que el `UPDATE` persista y que `users_subject_shape` no lo rechace son propiedades del motor, y contra un doble un CHECK que rechazara la escritura sería invisible)

#### Scenario: el cuerpo vacío retira el sujeto

- **GIVEN** un administrador con el permiso y un usuario con sujeto asignado
- **WHEN** `PATCH /users/{user_id}` con `{}`
- **THEN** HTTP 200, el sujeto devuelto está vacío, y las dos columnas quedan en `NULL`
- **AND** la verificación de coherencia MUST NOT ejecutarse
- _Verificación pytest:_ `test_patch_users_clears_the_subject_when_the_body_carries_no_ids` — **a crear**
- _Verificación pytest:_ `test_patch_users_clearing_the_subject_persists_the_nulls` — **a crear** (integración)

#### Scenario: un usuario inexistente es 404 y no escribe nada

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con un id que no existe
- **THEN** HTTP 404 en `application/problem+json` y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_unknown_user_returns_404_without_writing` — **a crear**

> **Este escenario necesita una aserción de no-vacuidad, y se descubrió midiéndolo.** El test pasaba
> con la ruta todavía inexistente: Starlette responde 404 cuando **ninguna** ruta matchea, así que
> "404" es indistinguible de "el endpoint no existe". Aseverar que el `SELECT` del objetivo **sí** se
> ejecutó es lo que ata el 404 al handler. Es otra instancia de la clase "un test que pasa por una
> razón distinta a su nombre".

#### Scenario: un par (Área, Nivel) incompleto es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con Área, sin Nivel y sin Sub-área
- **THEN** 422 y el detalle nombra `level_id`
- _Verificación pytest:_ `test_patch_users_rejects_an_area_without_its_level` — **a crear**

#### Scenario: un Nivel sin su Área es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con Nivel, sin Área y sin Sub-área
- **THEN** 422 y el detalle nombra `area_id`
- _Verificación pytest:_ `test_patch_users_rejects_a_level_without_its_area` — **a crear**

#### Scenario: una Sub-área de otra Área es 422 y no escribe nada

- **GIVEN** un administrador con el permiso, y un Nivel y una Sub-área de la misma organización pero
  de Áreas distintas
- **WHEN** `PATCH /users/{user_id}`
- **THEN** 422, nunca 500, y la fila queda con el sujeto que tenía
- _Verificación pytest:_ `test_patch_users_rejects_a_subarea_from_another_area` — **a crear**
- _Verificación pytest:_ `test_patch_users_rejects_a_foreign_subarea_with_both_composite_fks_satisfied` — **a crear** (integración: la Sub-área foránea es de la MISMA organización, así que `(subarea_id, org_id)` la acepta; lo único que la rechaza es la comparación del handler. Contra un doble esa propiedad no se puede afirmar, habría que creerle al fixture)

#### Scenario: el objetivo es un administrador -> 422 y ningún UPDATE

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` donde ese usuario es administrador
- **THEN** 422 con la causa nombrada, y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_refuses_to_assign_a_subject_to_an_administrator` — **a crear**

#### Scenario: un cuerpo que intenta cambiar el tipo de sujeto es 422

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con un campo `is_admin` en el cuerpo
- **THEN** 422 y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_rejects_a_body_that_tries_to_change_the_subject_type` — **a crear**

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
- _Verificación pytest:_ `test_post_users_without_a_subject_persists_and_stays_visible_in_the_listing` — **a crear** (integración)
- _Verificación pytest:_ `test_get_users_management_shows_a_user_without_a_subject_instead_of_hiding_it` — test EXISTENTE, sin cambios

### Requirement: get-areas-catalogo-asignable-con-niveles-y-subareas

`GET /areas` MUST existir, y MUST devolver las Áreas de la organización del llamante, cada una con
**sus Niveles y sus Sub-áreas**.

**Por qué es un requirement y no un detalle de implementación:** `POST /users` acepta el par
`(Área, Nivel)` y `PATCH /users/{user_id}` lo asigna a una fila existente, pero **ninguno de los dos
tenía de dónde sacar las opciones**. Sin este endpoint la pantalla de gestión puede crear usuarios y
**no puede darles acceso**, que es exactamente el defecto que la pantalla existe para arreglar.

**Y las opciones asignables MUST NOT derivarse del listado de usuarios.** Es una trampa de arranque
con la firma de funcionar, y las dos derivaciones se ven iguales: las opciones de **filtro** SÍ
pueden derivarse de las filas cargadas —sólo se puede filtrar lo que se cargó—, pero derivar las
**asignables** de la misma lista dejaría a la **primera persona de un Área sin poder ser creada
nunca**, y a un Área nueva **invisible**.

MUST autorizar contra `asignar_area_subarea_nivel`. El permiso **MUST NOT ser más restrictivo que
ése**: quien asigna el sujeto de un usuario es precisamente quien necesita ver las Áreas, así que
gatearlo con `crear_editar_eliminar_areas` —el permiso de *administrar* el catálogo— dejaría sin
opciones al caso de uso central. Tampoco MUST quedar solamente autenticado: la lista de Áreas y
Sub-áreas de una organización es su organigrama.

> **Asimetría conocida y declarada, no resuelta acá.** `POST /users` acepta el par gateado con
> `crear_editar_desactivar_usuarios`, una clave **distinta**. Un administrador con la gestión de
> usuarios y sin la de asignación puede **mandar** un sujeto en el alta y no puede **leer** el
> catálogo para elegirlo: en la práctica el alta con sujeto exige las dos claves. Resolverlo exigiría
> una autorización "una de dos" (`require_org` toma UNA clave) o cambiar el permiso de un endpoint ya
> especificado; las dos son decisiones con su propio delta. Mientras eso no se decida, el frontend
> MUST **degradar explícitamente** ante un 403 de `/areas` —decir que falta el permiso— y MUST NOT
> mostrar tres selectores vacíos.

Cada Área MUST llevar el `id` de cada Nivel, porque es lo que el cuerpo del alta y de la asignación
persisten (`users.level_id`). Los Niveles MUST ser **los que existen en la base**, nunca tres
sintetizados a partir del número: el modelo los declara fijos —3 por Área, creados con el Área— así
que fabricarlos **parece** seguro y produciría un `level_id` inexistente que el alta rechaza con 422.

`levels` y `subareas` MUST ser listas, y las dos pueden venir **vacías** —nunca ausentes ni `null`—.
`subareas: []` es el estado **normal de todo despliegue hoy**: la tabla nace vacía y no tiene ningún
escritor (su CRUD es trabajo de PR6, su permiso `crear_editar_subareas` ya está en el catálogo).

El payload MUST NOT llevar colecciones, sensibilidades ni conteos de usuarios: este endpoint responde
una sola pregunta —qué se puede **asignar** como sujeto—, y el acceso a contenido es el eje de
`level_area_access` y de la pantalla 2b.6.

#### Scenario: sin el permiso de asignación, la respuesta es 403

- **GIVEN** un token de un administrador que tiene la gestión de usuarios pero **no**
  `asignar_area_subarea_nivel`
- **WHEN** `GET /areas`
- **THEN** HTTP 403 en `application/problem+json`
- _Verificación pytest:_ `test_get_areas_without_the_assignment_permission_returns_403` — **a crear**

> El llamante **es** Admin y **sí** tiene la gestión de usuarios: el único eje que falla es la clave
> de asignación. Con un llamante que no fuera Admin, el 403 llegaría por la disyunción de sujetos y
> el test sería verde sin probar el permiso que dice probar.

#### Scenario: el permiso no es el de gestión de usuarios

- **GIVEN** un administrador que tiene **sólo** `asignar_area_subarea_nivel`
- **WHEN** `GET /areas`
- **THEN** HTTP 200
- _Verificación pytest:_ `test_get_areas_is_not_gated_by_the_user_management_permission` — **a crear**

> Este escenario es lo que **fija** la elección del permiso. Sin él, gatear con
> `crear_editar_desactivar_usuarios` pasaría el resto de la suite.

#### Scenario: cada Área viaja con sus Niveles y sus Sub-áreas

- **GIVEN** un administrador con el permiso, y dos Áreas con Niveles y Sub-áreas
- **WHEN** `GET /areas`
- **THEN** HTTP 200, cada Área lleva `id`/`name`, sus Niveles con `id`/`level_number`/`alias` y sus
  Sub-áreas con `id`/`name`, y ninguna fila hija cuelga del Área equivocada
- _Verificación pytest:_ `test_get_areas_returns_each_area_with_its_levels_and_subareas` — **a crear**
- _Verificación pytest:_ `test_get_areas_groups_the_two_one_to_many_relations_without_duplicating` — **a crear** (integración, Postgres real)

> **El caso de integración es el que no puede ser un doble.** `area_levels` y `subareas` son **dos**
> relaciones 1-a-N sobre la misma Área, así que una única consulta con los dos JOIN devuelve su
> **producto cartesiano**: con 3 Niveles y 2 Sub-áreas, 6 filas por Área. Contra un doble esa
> consulta pasa —el spy devuelve las filas que el test le puso—, y el defecto es **invisible**
> mientras haya 0 o 1 Sub-área, que es el estado de todo despliegue hoy. La semilla escribe **dos**
> Sub-áreas exactamente para que sea visible.

#### Scenario: un Área sin Sub-áreas devuelve una lista vacía

- **GIVEN** un administrador con el permiso y un Área sin ninguna Sub-área
- **WHEN** `GET /areas`
- **THEN** `subareas` es `[]` —presente y vacío, nunca ausente ni `null`—
- _Verificación pytest:_ `test_get_areas_returns_an_area_without_subareas_as_an_empty_list` — **a crear**

#### Scenario: los Niveles son los que hay, no tres sintetizados

- **GIVEN** un Área con dos Niveles en la base
- **WHEN** `GET /areas`
- **THEN** el payload devuelve **dos**, con sus `level_number` reales
- _Verificación pytest:_ `test_get_areas_does_not_fabricate_the_three_fixed_levels` — **a crear**

#### Scenario: una fila hija sin su Área no inventa un Área

- **GIVEN** un Nivel o una Sub-área cuyo `area_id` no está entre las Áreas devueltas
- **WHEN** `GET /areas`
- **THEN** no aparece ninguna Área extra, y ese hijo simplemente no viaja
- _Verificación pytest:_ `test_get_areas_drops_orphan_children_instead_of_inventing_an_area` — **a crear**

> Es el modo de falla de agrupar con un `defaultdict` y recorrer **las claves del grupo** en vez de
> las Áreas: una fila hija de un `area_id` ausente fabricaría un Área con `name: null`. Mejor un
> hijo de menos que un Área inventada.

#### Scenario: RLS oculta las Áreas y los Niveles de otra organización

- **GIVEN** dos organizaciones, cada una con sus Áreas y Niveles
- **WHEN** `GET /areas` con el token de una
- **THEN** el catálogo trae sólo las Áreas de esa organización, y ningún Nivel ajeno
- _Verificación pytest:_ `test_get_areas_rls_hides_another_organizations_area_and_levels` — **a crear** (integración)

> Las **tres** tablas tienen su propia política de aislamiento. Si a una le faltara, el catálogo
> ofrecería como asignable un `level_id` de otra organización —que la FK compuesta rechazaría, pero
> recién después de haberlo mostrado como opción válida—. Un unit test no puede verlo: el doble no
> aplica RLS.


---

## Menciones de fixture (NO normativo — inventario, no se pierden)

Estas menciones NO definen comportamiento en función del enum: usan un valor como forma abreviada
de un nivel de capacidad. **No son MUSTs colgados**, y sus tests citados siguen resolviendo contra
el código, así que no producen la clase de defecto que este delta previene. Pero quedan **semánticamente
rancias** y MUST actualizarse en el mismo PR que retire el enum, o el spec describe fixtures
imposibles de construir:

| Línea | Mención | Sustitución |
|---|---|---|
| `:137` | `Claims` con `roles = {"proj-1": "viewer"}` para probar `require(WRITE)` insuficiente | Un sujeto sin el permiso que la operación exige |
| `:182` | `POST /projects/{id}/sources` con rol `viewer` → 403 | Un sujeto sin el permiso de gestionar fuentes |
| `:205`, `:228-230` | La justificación D2/D3 de por qué `/query` conserva `Action.READ`: promoverlo a WRITE *"dejaría al `viewer` sin conversaciones"* | El argumento **sobrevive** y sigue siendo correcto: consultar no debe exigir un permiso de escritura. Reescribir nombrando "un sujeto que solo puede leer" |
| `:259`, `:311` | JWT con rol `viewer` en los escenarios de `/query` | Ídem |
| `:339` | JWT con rol `project_manager` para `/documents/generate` | Un sujeto con el permiso que ese endpoint exija |
| `:348` | JWT con rol `viewer` → 403 en `/documents/generate` | Un sujeto sin ese permiso |
| `:363` | JWT con rol `qa` para `/validate/test-case` | Ídem |
| `:417-419` | `viewer` en el escenario de 401/403 de upload | Un sujeto sin el permiso de alta de fuentes |

> **Advertencia medida**: `/documents/generate` y `/validate/test-case` exigen hoy `Action.WRITE`, y
> **ninguno de los 11 permisos del requerimiento los nombra**. Es la misma clase de hueco que el
> borrado de fuentes. Van tres endpoints sin permiso asignado en el modelo nuevo; el conteo
> pertenece a la decisión de producto que `rbac-authorization` deja abierta, no a apply.

## Destino de cada test citado (NO normativo)

| Test citado | Destino |
|---|---|
| `test_get_users_management_viewer_returns_403` | **Renombrado** a `test_get_users_management_without_permission_returns_403` |
| `test_get_users_management_admin_returns_role_and_status` | **Reescrito y renombrado** a `test_get_users_management_returns_subject_and_status` |
| `test_get_users_directory_viewer_returns_200` | **Renombrado** a `test_get_users_directory_any_authenticated_user_returns_200` |
| `test_get_users_directory_payload_omits_role_status_idp_subject` | **Sin cambios** |
| `test_post_users_creates_pending_user_with_grant` | **Reescrito**, mismo nombre |
| `test_post_users_duplicate_email_returns_409_not_500` | **Sin cambios** |
| `test_require_org_authorizes_without_project_id` | **Reapuntado**; si se conserva el nombre, MUST actualizarse el cuerpo |
| `test_guard_accepts_require_org_as_valid_authorization_decision` | **Sin cambios** |
| `test_post_query_with_viewer_role_returns_200` (citado desde `query-answering:331` como "existente, sin renombrar") | **Renombrar** a `test_post_query_with_read_only_subject_returns_200`. El spec original pedía explícitamente NO renombrarlo; esa instrucción queda superada por el retiro del enum, y el delta de `query-answering` lo declara |
