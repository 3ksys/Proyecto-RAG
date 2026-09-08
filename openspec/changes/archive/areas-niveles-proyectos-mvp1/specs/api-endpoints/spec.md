# Delta: api-endpoints

> **Cambio:** `areas-niveles-proyectos-mvp1`. Delta obligatorio por **dos** motivos independientes.
>
> **Motivo 2 (agregado por la unidad 3.5, PR3):** `post-query` es un requirement de **contrato** del
> endpoint `POST /query`, vivo y sin delta hasta ahora. La unidad 3.5 falsifica **cinco** de sus
> cláusulas —el payload que nombra `project_id`, las **dos** menciones de `Action.READ`, el 403 por
> `project_id` fuera de `claims.project_ids`, y el 403 del `project_id` fantasma que **cita el paso 6
> por número**, justo el que `8fa2c41` retiró—. Su bloque `MODIFIED` está abajo y entra **completo**:
> un delta parcial dejaría colgada exactamente la cláusula que no se copió.
>
> **Motivo 1 (original):** el retiro del enum `Role`.
> **Clasifiqué las 13 menciones en dos clases**, porque no todas son el mismo defecto:
> **normativas** (el texto del requirement define comportamiento en función de los valores del
> enum, o el contrato de la API los transporta) y **de fixture** (un escenario dice "un JWT con rol
> `viewer`" como forma abreviada de "un usuario que solo puede leer"). Este delta cubre las
> normativas; las de fixture están inventariadas al final con su destino.
> **Secciones NO normativas:** `Menciones de fixture` y `Destino de cada test citado`.
>
> **Motivo 3 (agregado en la pasada de PR6, bloque de escritura de Áreas/Roles y permisos):**
> `areas-folders-levels` y `level-access-grants` especifican el **modelo** y el **resolver** de
> Áreas, Sub-áreas, carpetas, `level_area_access` y `platform_permission_grants`, pero
> **verificado por grep, ninguno de los dos nombra un solo endpoint HTTP**, y
> `api/routers/areas.py` tiene hoy un único `@router.get`. No existe ninguna vía por API para crear,
> editar o eliminar un Área o una Sub-área, para vincular o cambiar la carpeta de Drive de un Área ×
> sensibilidad, ni para **escribir** una fila de `level_area_access` o de
> `platform_permission_grants`. Esta sección agrega esos endpoints como `ADDED Requirements`, y
> extiende `get-areas-catalogo-asignable-con-niveles-y-subareas` con el dato de "estado de conexión"
> que la pantalla de lista de Áreas necesita y que el endpoint hoy no devuelve.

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

### Requirement: post-query

`POST /query` MUST validar el payload (`question`, el **scope declarado** —`scope_kind` y, cuando
`scope_kind = 'area'`, `area_id`—, `top_k`, y `conversation_id` **opcional**), autorizar con
`require_scope()` **sin permiso nombrado**, y retornar HTTP 200 con `QueryResponse`.

**El eje de autorización de este endpoint deja de ser un identificador de colección escalar.** El
payload MUST NOT transportar `project_id`, y el endpoint MUST NOT tomar ninguna decisión de
autorización ni de filtrado de retrieval a partir de un identificador de colección escalar del body.
El conjunto de colecciones sobre el que se recupera lo devuelve `require_scope()` en el
`AuthorizedScope`; el handler MUST NOT rearmarlo por su cuenta. La secuencia normativa completa es de
`query-answering`, requirement `router-composition-root-set-tenant-guc-antes-de-retrieval`; este
requirement fija el **contrato HTTP**, no el orden interno.

**Entrada.** `conversation_id` MUST ser opcional y, cuando viene, MUST ser un UUID válido; un valor
mal formado MUST responder 422 en `application/problem+json`. Ausente ⇒ la conversación **nace con
esta pregunta** y el endpoint devuelve su id (D2: **no hay `POST /conversations`**, para no elegir
entre un endpoint de escritura que dejaría a un sujeto de sólo lectura sin conversaciones y un
segundo endpoint READ-que-escribe, y para no producir conversaciones fantasma sin turnos). Presente ⇒
el turno se agrega a esa conversación. Un `conversation_id` invisible bajo RLS —de otro dueño o
inexistente— MUST responder **404, no 403** (ver `conversacion-invisible-por-rls-responde-404-no-403`
en `conversation-endpoints`).

**Un scope declarado que no está en el mapa de acceso resuelto MUST responder 403**, en
`application/problem+json`, **ANTES de invocar retrieval o generación**. Esto cubre en un solo
mecanismo los dos casos que antes eran distintos: el área **ajena** (existe, pero el sujeto no tiene
grants) y el área **fantasma** (no es fila de `areas`). Los dos son 403 y son indistinguibles desde
afuera, preservando la propiedad de **no-oráculo** que las cláusulas retiradas ya argumentaban: una
respuesta distinguible convertiría al endpoint en un oráculo de existencia sobre áreas y colecciones.

**Quién lo rechaza, y en qué punto.** Lo rechaza `require_scope()` en el **paso 1** de la secuencia.
Por ser una dependencia de FastAPI corre **antes de que el handler abra la sesión y la transacción**
— o sea **más temprano** que el chequeo retirado, que corría dentro de `session.begin()`. La clase de
defecto se cierra **por derivación, no por chequeo posterior**: `AccessProfile` se resuelve contra la
base en cada request, así que un id que no es fila **no puede entrar** al conjunto autorizado. El
`SELECT 1` existía porque el eje viejo venía de `claims.project_ids` —un valor del **token**, que
puede nombrar una fila borrada—; con el conjunto derivado no queda un valor de token que verificar.

**La guarda de costo se preserva, no sólo se reemplaza.** El control retirado no era sólo de
autorización: verificaba que un scope inalcanzable **no cuesta ni una búsqueda ni un token de
generación**. Esa propiedad MUST seguir verificada y tiene escenario propio abajo, con el test
**reapuntado y no borrado**.

**`ausente` y `vacío` MUST NOT colapsarse.** Un área concedida cuyo conjunto resuelto de colecciones
es vacío es un scope **legítimo**: responde 200 con 0 chunks, nunca 403 (ver
`general-query-scope`). Sólo el scope **ausente del mapa resuelto** es 403.

**Salida.** `QueryResponse` MUST agregar `conversation_id` y `message_id`, los dos UUID en formato
string generados por el servidor. MUST seguir emitiendo `answer`, `sources`, `status`, `usage` y
**los dos** campos de confianza: `confidence` **y** `retrieval_agreement`. `confidence` está
deprecado pero **no se puede dejar de emitir** — `api/schemas/query.py` documenta la cadena de fallo
exacta (el campo ausente llega como `undefined` a una pestaña ya abierta, la guarda
`confidence !== null` es verdadera y `confidence.toFixed(2)` revienta) y
`apps/frontend/tests/unit/ChatPanel.test.tsx` la fija.

**El endpoint MUST seguir siendo de lectura de contenido aunque escriba (D3), y eso es una decisión
declarada, no una omisión.** La fila que se escribe es el turno propio de quien pregunta: un efecto
colateral de una acción que ya está autorizado a ejecutar. Exigir un **permiso nombrado de
escritura** le negaría a un sujeto que sólo puede leer la posibilidad de consultar, una regresión real
de producto fijada por escenario en `query-answering`. La frontera real de la escritura la impone RLS
por `owner_user_id`, no el código de aplicación. `require_scope()` MUST NOT recibir un permiso
nombrado. MUST evaluarse como decisión por la lente de review.

(Previously: el payload incluía `project_id` y el endpoint autorizaba con `require(Action.READ)` —la
decisión D3 se enunciaba como "conserva `Action.READ` aunque ahora escriba"—; un `project_id` fuera
de `claims.project_ids` respondía 403 por `proyecto-invisible-retorna-403`, y un `project_id`
presente en `claims.project_ids` **pero ausente como fila real en `projects`** respondía 403 por un
`SELECT 1 FROM projects` que este cambio retira, cláusula que citaba **por número** el "paso 6" de
`query-answering`, paso que ya no existe.)

> **Reconciliado con design §2.1 (B3.2) — nota histórica, se conserva:** campo `question` (no
> `query_text`); respuesta con `status: "not_implemented_until_b5"` (no `job_id: null`). El status
> explícito le dio a B6 una forma estable contra la cual desarrollar.
>
> **Reconciliación con el árbol vigente:** la forma stub de B3 ya **no** es lo que el endpoint
> responde — `query-answering` la reemplazó por completo (`stub-not-implemented-reemplazado`,
> `contrato-completo-post-query-json-schema`) y el handler real devuelve `status: "ok"`.
> `not_implemented_until_b5` sobrevive únicamente como **default del modelo Pydantic**, nunca como
> respuesta del endpoint.

(Previamente: la columna se llamaba `owner_sub` y el GUC `app.current_user_sub`. El reset total de
datos de D1 hace el rename gratuito ahora: sin backfill y sin migracion de datos previos. La
conducta que este requirement fija no cambia; cambia el nombre de la columna y del GUC que nombra.)

#### Scenario: POST /query con un sujeto de sólo lectura retorna 200 con el contrato ampliado

- **GIVEN** un JWT de un sujeto con acceso de contenido y sin ningún permiso de escritura
- **AND** body `{"question": "¿qué es X?", "scope_kind": "area", "area_id": A}` con `A` concedida, sin `conversation_id`
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 200 con `status: "ok"`
- **AND** el body contiene `answer`, `sources`, `confidence`, `retrieval_agreement`,
  `conversation_id` y `message_id`
- **AND** `conversation_id` y `message_id` son UUID en formato string
- _Verificación pytest:_ `test_post_query_returns_200_with_conversation_and_message_ids` — test
  EXISTENTE, **cuerpo modificado** (el body declara scope en vez de `project_id`); el nombre se
  conserva porque la propiedad que asevera no cambió

#### Scenario: POST /query sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest (existente, sin renombrar):_ `test_post_query_no_auth_returns_401`

#### Scenario: POST /query sin conversation_id crea la conversación y devuelve su id

- **GIVEN** un JWT válido y ninguna conversación previa del solicitante
- **WHEN** se hace `POST /query` declarando un scope autorizado y sin `conversation_id`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** el listado de conversaciones del solicitante devuelve exactamente una conversación, con ese
  `id`, `message_count == 1` y el título derivado de la pregunta
- _Verificación pytest:_ `test_post_query_without_conversation_id_creates_one_and_returns_ids` — test
  EXISTENTE, **cuerpo modificado** (el body declara scope; el listado ya no se pide por proyecto, ver
  el delta de `conversation-endpoints`)

#### Scenario: POST /query con conversation_id agrega el turno a la misma conversación

- **GIVEN** una conversación propia creada por un `POST /query` anterior
- **WHEN** se hace un segundo `POST /query` con ese `conversation_id`
- **THEN** HTTP 200 y el `conversation_id` devuelto es el mismo
- **AND** el `message_id` devuelto es distinto del anterior
- **AND** el detalle de la conversación devuelve dos turnos con `turn_index` 0 y 1
- _Verificación pytest:_ `test_post_query_with_conversation_id_appends_turn_to_same_conversation` —
  test EXISTENTE, **cuerpo modificado** (el body declara scope)

#### Scenario: POST /query con conversation_id de otro dueño retorna 404 y no escribe nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** no se creó ninguna conversación nueva para A
- **AND** la conversación de B no ganó ningún turno
- _Verificación pytest:_ `test_post_query_with_foreign_conversation_id_returns_404_and_writes_nothing`
  — test EXISTENTE, **cuerpo modificado** (el body declara scope)

#### Scenario: POST /query con conversation_id mal formado retorna 422

- **GIVEN** un JWT válido
- **WHEN** se hace `POST /query` con `conversation_id` que no es un UUID
- **THEN** HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_query_with_malformed_conversation_id_returns_422` — test
  EXISTENTE, **cuerpo modificado** (el body declara scope)

#### Scenario: un sujeto de sólo lectura conserva la consulta y por lo tanto puede tener conversaciones

- **GIVEN** un JWT de un sujeto sin ningún permiso nombrado de escritura y con acceso de contenido
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 — D3: el endpoint escribe su propio turno pero MUST NOT exigir un permiso
  nombrado de escritura
- **AND** la conversación creada le pertenece y aparece en su listado
- _Verificación pytest:_ `test_post_query_with_viewer_role_persists_its_own_turn` — test EXISTENTE,
  **cuerpo modificado**; el nombre se conserva deliberadamente (ver `Destino de cada test citado`)

#### Scenario: la respuesta conserva los dos campos de confianza junto a los ids nuevos

- **GIVEN** un pipeline RAG que produce `confidence = 0.78`
- **WHEN** se hace `POST /query`
- **THEN** el body trae `confidence == 0.78` y `retrieval_agreement == 0.78`
- **AND** además `conversation_id` y `message_id`
- _Verificación pytest:_ `test_post_query_keeps_confidence_and_retrieval_agreement_with_conversation_ids`
  — test EXISTENTE, **cuerpo modificado** (el body declara scope)

#### Scenario: POST /query con un area_id fantasma responde 403 y no escribe nada

Reemplaza a `POST /query con project_id fantasma en projects responde 403 y no escribe nada`. El
escenario se **reapunta** al eje nuevo, no se borra: lo que fijaba no era la existencia de una fila de
`projects`, era que **un scope inalcanzable se rechaza con 403 y no deja rastro escrito**, y esa
propiedad sobrevive intacta al cambio de eje. Es un escenario **distinto** del de `query-answering`
(`test_phantom_area_id_rejected_before_retrieval_and_llm`), que verifica la guarda de **costo** con un
LLM que revienta; éste verifica el **contrato HTTP** y la ausencia de escrituras.

- **GIVEN** un JWT válido y un `area_id` que **no es fila** de `areas`
- **WHEN** `POST /query` con `scope_kind = 'area'`, ese `area_id` y sin `conversation_id`
- **THEN** HTTP 403 en `application/problem+json`
- **AND** no se creó ninguna fila en `conversations` ni en `conversation_messages`
- **AND** repetido con un `area_id` que **sí es fila** pero sobre la que el sujeto no tiene grants, la
  respuesta es **idéntica** — mismo status y mismo cuerpo, sin campo que distinga los dos casos
- _Verificación pytest:_ `test_post_query_with_phantom_area_id_returns_403_and_writes_nothing` —
  **reapuntado** desde `test_post_query_with_phantom_project_id_returns_403_and_writes_nothing`
  (`tests/integration/test_query_persists_turn.py:754`)

#### Scenario: un área concedida y existente responde 200 y SÍ escribe el turno

Control positivo del anterior, y la parte que una implementación degenerada rompe. Sin él, un handler
que responda 403 a **todo** scope de área satisface el escenario del fantasma y su cláusula de
"no escribió nada" — el negativo pasa solo. Este escenario obliga a que el 403 discrimine.

- **GIVEN** un JWT de un sujeto con el área `A` concedida y `A` existente como fila, con al menos una
  colección clasificada
- **WHEN** `POST /query` con `scope_kind = 'area'` y `area_id = A`, sin `conversation_id`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** quedó exactamente una fila nueva en `conversations` y una en `conversation_messages`
- _Verificación pytest:_ `test_post_query_with_a_granted_existing_area_returns_200_and_writes_the_turn`

#### Scenario: el payload MUST NOT aceptar project_id como eje de autorización

Sin este escenario, una implementación que **siga aceptando** `project_id` y lo use para filtrar
—además del scope— pasaría todos los escenarios de arriba: el eje viejo seguiría vivo y nadie lo
vería, que es exactamente la forma del defecto que este cambio existe para cerrar.

- **GIVEN** un JWT de un sujeto con el área `A` concedida
- **WHEN** `POST /query` con un scope válido **y además** un `project_id` de una colección que el
  sujeto NO puede leer
- **THEN** el `project_id` no tiene ningún efecto sobre la autorización ni sobre el conjunto
  recuperado — la respuesta es la misma que sin ese campo
- **AND** en ninguna respuesta el `project_id` enviado aparece reflejado
- _Verificación pytest:_ `test_post_query_ignores_a_project_id_in_the_body`

---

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
- _Verificación pytest:_ `test_get_users_management_without_permission_returns_403` — test EXISTENTE, renombrado (el nombre viejo, `test_get_users_management_viewer_returns_403`, nombraba un rol retirado)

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
- _Verificación pytest:_ `test_get_users_directory_any_authenticated_user_returns_200` — test EXISTENTE, renombrado (el nombre viejo, `test_get_users_directory_viewer_returns_200`, nombraba un rol retirado)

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
- _Verificación pytest:_ `test_share_recipient_search_filters_server_side` (compartido con `conversation-sharing-area-level`)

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
- _Verificación pytest:_ `test_get_areas_without_the_assignment_permission_returns_403`

> El llamante **es** Admin y **sí** tiene la gestión de usuarios: el único eje que falla es la clave
> de asignación. Con un llamante que no fuera Admin, el 403 llegaría por la disyunción de sujetos y
> el test sería verde sin probar el permiso que dice probar.

#### Scenario: el permiso no es el de gestión de usuarios

- **GIVEN** un administrador que tiene **sólo** `asignar_area_subarea_nivel`
- **WHEN** `GET /areas`
- **THEN** HTTP 200
- _Verificación pytest:_ `test_get_areas_is_not_gated_by_the_user_management_permission`

> Este escenario es lo que **fija** la elección del permiso. Sin él, gatear con
> `crear_editar_desactivar_usuarios` pasaría el resto de la suite.

#### Scenario: cada Área viaja con sus Niveles y sus Sub-áreas

- **GIVEN** un administrador con el permiso, y dos Áreas con Niveles y Sub-áreas
- **WHEN** `GET /areas`
- **THEN** HTTP 200, cada Área lleva `id`/`name`, sus Niveles con `id`/`level_number`/`alias` y sus
  Sub-áreas con `id`/`name`, y ninguna fila hija cuelga del Área equivocada
- _Verificación pytest:_ `test_get_areas_returns_each_area_with_its_levels_and_subareas`
- _Verificación pytest:_ `test_get_areas_groups_the_two_one_to_many_relations_without_duplicating` (integración, Postgres real)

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
- _Verificación pytest:_ `test_get_areas_returns_an_area_without_subareas_as_an_empty_list`

#### Scenario: los Niveles son los que hay, no tres sintetizados

- **GIVEN** un Área con dos Niveles en la base
- **WHEN** `GET /areas`
- **THEN** el payload devuelve **dos**, con sus `level_number` reales
- _Verificación pytest:_ `test_get_areas_does_not_fabricate_the_three_fixed_levels`

#### Scenario: una fila hija sin su Área no inventa un Área

- **GIVEN** un Nivel o una Sub-área cuyo `area_id` no está entre las Áreas devueltas
- **WHEN** `GET /areas`
- **THEN** no aparece ninguna Área extra, y ese hijo simplemente no viaja
- _Verificación pytest:_ `test_get_areas_drops_orphan_children_instead_of_inventing_an_area`

> Es el modo de falla de agrupar con un `defaultdict` y recorrer **las claves del grupo** en vez de
> las Áreas: una fila hija de un `area_id` ausente fabricaría un Área con `name: null`. Mejor un
> hijo de menos que un Área inventada.

#### Scenario: RLS oculta las Áreas y los Niveles de otra organización

- **GIVEN** dos organizaciones, cada una con sus Áreas y Niveles
- **WHEN** `GET /areas` con el token de una
- **THEN** el catálogo trae sólo las Áreas de esa organización, y ningún Nivel ajeno
- _Verificación pytest:_ `test_get_areas_rls_hides_another_organizations_area_and_levels` (integración)

> Las **tres** tablas tienen su propia política de aislamiento. Si a una le faltara, el catálogo
> ofrecería como asignable un `level_id` de otra organización —que la FK compuesta rechazaría, pero
> recién después de haberlo mostrado como opción válida—. Un unit test no puede verlo: el doble no
> aplica RLS.

#### Scenario: cada Área lleva su estado de conexión de carpetas

> **Agregado en la pasada de PR6.** La pantalla de lista de Áreas (Figma `2411:33336`) pinta una
> columna "Estado de conexión" — cuántas de las 3 carpetas fijas están vinculadas a Drive — y este
> endpoint es el único que puede darle ese dato: `areas-folders-levels` fija que las carpetas nacen
> **sin vincular** y que ese estado es válido, pero no dice qué endpoint lo expone. Sin este campo,
> la pantalla tendría que hacer un request por Área para armar la columna, o inventarse el dato.

Cada Área MUST llevar además `folders_linked_count: number` (0 a 3, cuántas de sus 3 carpetas
fijas tienen `drive_link` no nulo). MUST NOT llevar el link en sí ni la sensibilidad de cada
carpeta — ese detalle es del endpoint de detalle de Área, no del catálogo/lista. El conteo MUST
reflejar el estado real, no un booleano "está completo": `1` y `2` MUST distinguirse, porque la
columna del Figma pinta `0 de 3`, `1 de 3`, etc. — no un simple sí/no.

- **GIVEN** un Área con la carpeta `Restringido` vinculada y `Público interno`/`Confidencial` sin vincular
- **WHEN** `GET /areas`
- **THEN** esa Área trae `folders_linked_count: 1`
- **AND** un Área sin ninguna carpeta vinculada trae `folders_linked_count: 0`, y una con las 3 trae `3`
- _Verificación pytest:_ `test_get_areas_returns_folders_linked_count_per_area`

---

### Requirement: post-areas-crea-area-con-tres-carpetas-y-tres-niveles

> **Agregado en la pasada de PR6.** Es el endpoint que `area-con-tres-carpetas-y-tres-niveles-creados-automaticamente`
> (`areas-folders-levels`) da por existente sin nombrarlo.

`POST /areas` MUST autorizar con `require_org(crear_editar_eliminar_areas)`, aceptar únicamente
`{name: string}`, y en éxito crear el Área más sus 3 carpetas sin vincular y sus 3 Niveles sin
permisos configurados, en una sola transacción, tal como `areas-folders-levels` lo define. Un
nombre repetido dentro de la organización MUST responder 409, no 500, y no dejar ninguna fila
huérfana del intento.

#### Scenario: crear un Área devuelve 201 con sus 3 carpetas y 3 niveles

- **GIVEN** un administrador con `crear_editar_eliminar_areas` y una organización sin el Área `Tecnología`
- **WHEN** `POST /areas` con `{"name": "Tecnología"}`
- **THEN** HTTP 201, y el cuerpo trae el Área con exactamente 3 carpetas (sin `drive_link`) y 3 Niveles
- _Verificación pytest:_ `test_post_areas_creates_area_with_three_folders_and_three_levels` —
  comparte propiedad con `test_create_area_creates_three_folders_and_three_levels` de
  `areas-folders-levels`, que verifica el modelo; éste verifica el contrato HTTP

#### Scenario: sin el permiso, 403

- **GIVEN** un administrador sin `crear_editar_eliminar_areas`
- **WHEN** `POST /areas`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_post_areas_without_permission_returns_403`

#### Scenario: nombre repetido responde 409 y no deja fila huérfana

- **GIVEN** una organización con el Área `Tecnología` ya creada
- **WHEN** `POST /areas` con `{"name": "Tecnología"}`
- **THEN** HTTP 409, y el conteo de Áreas, carpetas y Niveles de la organización no cambió
- _Verificación pytest:_ `test_post_areas_duplicate_name_returns_409_without_orphan_rows` —
  comparte propiedad con `test_duplicate_area_name_rejected_without_partial_rows`

---

### Requirement: patch-areas-edita-el-nombre

`PATCH /areas/{area_id}` MUST autorizar con `require_org(crear_editar_eliminar_areas)` y aceptar
únicamente `{name: string}` — es el único campo mutable del Área (UC-A1 no define un "editar" más
amplio, y el Figma no tiene ningún control de edición fuera del nombre, §6.5.2). Un `area_id` que
no exista o no sea visible bajo RLS MUST responder 404. Un nombre que colisione con otra Área de la
misma organización MUST responder 409.

#### Scenario: renombrar un Área devuelve 200 con el nombre actualizado

- **GIVEN** un administrador con el permiso y el Área `Tecnología`
- **WHEN** `PATCH /areas/{id}` con `{"name": "Tecnología y Datos"}`
- **THEN** HTTP 200 y el Área queda persistida con el nuevo nombre
- _Verificación pytest:_ `test_patch_areas_renames_the_area` — comparte propiedad con
  `test_patch_areas_renames_and_returns_200` (`test_areas_write_surface.py`)

#### Scenario: un area_id inexistente es 404

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /areas/{id}` con un id que no existe
- **THEN** HTTP 404
- _Verificación pytest:_ `test_patch_areas_unknown_area_returns_404` — comparte propiedad con
  `test_patch_areas_unknown_id_returns_404` (`test_areas_write_surface.py`)

#### Scenario: un nombre que colisiona con otra Área es 409

- **GIVEN** las Áreas `Tecnología` y `Marketing`
- **WHEN** `PATCH /areas/{id de Marketing}` con `{"name": "Tecnología"}`
- **THEN** HTTP 409 y `Marketing` conserva su nombre
- _Verificación pytest:_ `test_patch_areas_rejects_a_name_colliding_with_another_area` — comparte
  propiedad con `test_patch_areas_name_collision_returns_409` (`test_areas_write_surface.py`)

---

### Requirement: patch-level-alias-edita-unicamente-el-alias

`PATCH /areas/{area_id}/levels/{level_number}` MUST autorizar con
`require_org(crear_editar_eliminar_areas)` y aceptar únicamente `{alias: string | null}`, con
`extra="forbid"` — mismo criterio que `AdminPermissionsRequest` para el mínimo de Admin. El
**número** (1/2/3) es la identidad estable del Nivel y su **nombre** se deriva de ese número; ninguno
de los dos es editable por esta ni por ninguna otra ruta, y no existe columna `name` en
`area_levels`. Un `(area_id, level_number)` que no exista MUST responder 404. Editar el alias MUST
NOT tener ningún efecto sobre `level_area_access` ni `platform_permission_grants`: el alias no
participa de ninguna resolución de acceso (`areas-folders-levels`
§nivel-con-nombre-fijo-y-alias-editable).

#### Scenario: editar el alias de un Nivel devuelve 200 con el estado actualizado

- **GIVEN** un administrador con el permiso y el Nivel 1 del Área `Tecnología`
- **WHEN** `PATCH /areas/{area_id}/levels/1` con `{"alias": "Gerente"}`
- **THEN** HTTP 200 y el Nivel queda persistido con ese alias
- _Verificación pytest:_ `test_level_alias_has_no_functional_effect` (`test_areas_write_surface.py`)

#### Scenario: un body que nombra `name` es 422 antes de que el handler corra

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /areas/{area_id}/levels/1` con `{"name": "Nivel Custom"}`
- **THEN** HTTP 422 — `extra="forbid"` rechaza la clave desconocida
- _Verificación pytest:_ `test_level_name_is_read_only` (`test_areas_write_surface.py`)

#### Scenario: un (area_id, level_number) inexistente es 404

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /areas/{id}/levels/4` (el número 4 no existe para ningún Área)
- **THEN** HTTP 404
- _Verificación pytest:_ `test_patch_level_alias_unknown_level_number_returns_404`
  (`test_areas_write_surface.py`)

---

### Requirement: delete-areas-rechaza-si-el-area-esta-en-uso

> **Supuesto explícito, fail-closed y reversible — no resuelto por ningún caso de uso del
> documento.** UC-A1 cubre el alta; ninguna sección del documento ni ningún frame del Figma V2
> describe qué pasa al borrar un Área (§6.5.2 lo señala: "no existe control para renombrar un área
> en ninguna pantalla", y borrar tampoco tiene control). Como borrar un Área en uso le quitaría en
> silencio el acceso a cualquier usuario asignado a uno de sus Niveles, y a cualquier Nivel de OTRA
> área que tenga un acceso cruzado apuntando a ella (`level-access-grants`), este requirement elige
> la opción restrictiva: **bloquear, no cascadear**. Abrir el cascade después es barato; and cerrarlo
> después de que alguien lo haya usado es una pérdida de acceso retroactiva. **Bloquea a
> `sdd-tasks`**: si el negocio quiere un cascade con confirmación explícita, hay que preguntarle a
> Tekiio antes de implementar el endpoint.

`DELETE /areas/{area_id}` MUST autorizar con `require_org(crear_editar_eliminar_areas)` y MUST
responder **409**, sin borrar nada, si el Área está en uso por cualquiera de estos ejes:

1. algún usuario tiene asignado, como su Nivel, uno de los 3 Niveles de esta Área;
2. existe alguna fila de `level_area_access` cuyo sujeto es un Nivel de esta Área (acceso propio
   configurado);
3. existe alguna fila de `level_area_access` cuyo **área destino** es esta Área, con sujeto un
   Nivel de **otra** Área (acceso cruzado que apunta hacia acá).

Si ninguno de los tres aplica, MUST borrar en la misma transacción el Área, sus 3 carpetas, sus 3
Niveles y cualquier fila de `platform_permission_grants` de esos Niveles, y responder 204. Un
`area_id` inexistente o no visible bajo RLS MUST responder 404.

#### Scenario: borrar un Área sin ningún uso responde 204 y no deja rastro

- **GIVEN** un Área recién creada, sin usuarios asignados y sin ninguna fila de `level_area_access`
  que la mencione
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y el Área, sus carpetas y sus Niveles ya no existen
- _Verificación pytest:_ `test_delete_areas_with_no_usage_deletes_everything` — **a crear**

#### Scenario: un usuario asignado a uno de sus Niveles bloquea el borrado

- **GIVEN** un Área con un usuario cuyo `level_id` pertenece a ella
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409, y el Área, sus carpetas y sus Niveles siguen existiendo
- _Verificación pytest:_ `test_delete_areas_blocked_by_an_assigned_user` — comparte propiedad con
  `test_delete_areas_blocked_by_assigned_user` (`test_areas_write_surface.py`)

#### Scenario: un acceso propio configurado bloquea el borrado

- **GIVEN** un Área cuyo Nivel 1 tiene una fila de `level_area_access` con acceso a su propia carpeta `P`
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409
- _Verificación pytest:_ `test_delete_areas_blocked_by_an_own_area_grant` — comparte propiedad con
  `test_delete_areas_blocked_by_own_grant` (`test_areas_write_surface.py`)

#### Scenario: un acceso cruzado de OTRA área hacia ésta bloquea el borrado

- **GIVEN** las Áreas `Tecnología` y `Marketing`, con el Nivel 2 de `Marketing` teniendo acceso `R`
  a `Tecnología`
- **WHEN** `DELETE /areas/{id de Tecnología}`
- **THEN** HTTP 409, y el grant de `Marketing` sigue existiendo intacto
- _Verificación pytest:_ `test_delete_areas_blocked_by_a_cross_area_grant_pointing_at_it` —
  comparte propiedad con `test_delete_areas_blocked_by_cross_area_grant`
  (`test_areas_write_surface.py`)

#### Scenario: un area_id inexistente es 404, no 409

- **GIVEN** un administrador con el permiso
- **WHEN** `DELETE /areas/{id}` con un id que no existe
- **THEN** HTTP 404
- _Verificación pytest:_ `test_delete_areas_unknown_area_returns_404` — comparte propiedad con
  `test_delete_areas_unknown_id_returns_404_not_409` (`test_areas_write_surface.py`)

---

### Requirement: subareas-crud-sin-impacto-de-acceso

`POST /areas/{area_id}/subareas` MUST autorizar con `require_org(crear_editar_subareas)`, aceptar
`{name: string}` y crear la Sub-área bajo esa Área. `PATCH /subareas/{subarea_id}` MUST autorizar
con el mismo permiso y aceptar únicamente `{name: string}` (UC-A3: alta y edición de nombre,
ninguna otra cosa). Un `area_id` o `subarea_id` inexistente o no visible bajo RLS MUST responder
404 en ambos.

`DELETE /subareas/{subarea_id}` MUST autorizar con el mismo permiso y MUST responder 204,
consistente con `subareas-son-informativas` (`areas-folders-levels`): borrar una Sub-área MUST NOT
cambiar ningún acceso resuelto. Cualquier usuario cuyo `subarea_id` apunte a la fila borrada MUST
quedar con `subarea_id = NULL` — nunca con una referencia colgante, y nunca bloqueando el borrado
por ese motivo (a diferencia de `DELETE /areas`, acá no hay grant que perder).

#### Scenario: crear una Sub-área devuelve 201

- **GIVEN** un administrador con `crear_editar_subareas` y el Área `Tecnología`
- **WHEN** `POST /areas/{id}/subareas` con `{"name": "Infraestructura"}`
- **THEN** HTTP 201 y la Sub-área queda creada bajo esa Área
- _Verificación pytest:_ `test_post_subareas_creates_subarea_under_area` — comparte propiedad con
  `test_subareas_crud_create_returns_201` (`test_areas_write_surface.py`)

#### Scenario: editar el nombre de una Sub-área devuelve 200

- **GIVEN** una Sub-área existente
- **WHEN** `PATCH /subareas/{id}` con `{"name": "Plataforma"}`
- **THEN** HTTP 200 y el nombre queda persistido
- _Verificación pytest:_ `test_patch_subareas_renames_the_subarea` — comparte propiedad con
  `test_subareas_crud_patch_returns_200` (`test_areas_write_surface.py`)

#### Scenario: borrar una Sub-área limpia la referencia de sus usuarios sin tocar su acceso

- **GIVEN** un usuario con `subarea_id` apuntando a una Sub-área, y su conjunto de accesos resuelto
- **WHEN** `DELETE /subareas/{id}`
- **THEN** HTTP 204, `GET /users` muestra a ese usuario con `subarea_id: null`
- **AND** su conjunto de accesos resuelto es idéntico antes y después del borrado
- _Verificación pytest:_ `test_delete_subareas_clears_user_reference_without_changing_access` —
  comparte propiedad con `test_subareas_crud_delete_clears_user_reference_without_touching_access`
  (`test_areas_write_surface.py`). **Corrección:** la cita previa apuntaba a
  `test_subarea_crud_does_not_change_resolved_access` (`areas-folders-levels`), que describe el
  escenario de CREAR/EDITAR una Sub-área, no el de BORRARLA — ese test no existe en el código y el
  escenario que sí cubre la propiedad de borrado es este

#### Scenario: sin el permiso, los tres verbos responden 403

- **GIVEN** un administrador sin `crear_editar_subareas`
- **WHEN** `POST`/`PATCH`/`DELETE` sobre Sub-áreas
- **THEN** HTTP 403 en los tres casos
- _Verificación pytest:_ `test_subareas_crud_without_permission_returns_403` — **a crear**
  (parametrizado sobre los 3 verbos)

---

### Requirement: put-carpetas-vincula-o-cambia-el-link-de-drive

`PUT /areas/{area_id}/folders/{sensitivity}/link` MUST autorizar con
`require_org(vincular_carpetas_drive)`, aceptar `{drive_link: string}` con `sensitivity` en
`{P, R, C}`, y MUST NOT validar que el link sea accesible en Drive — la validación real está fuera
de alcance de `areas-folders-levels` (encabezado del spec: *"Fuera de alcance declarado: la
integración real con Google Drive... detección de cambios, ruta relativa"*), así que este endpoint
persiste el link y marca la carpeta como vinculada sin verificarlo. MUST poder invocarse sin
restricción sobre una carpeta ya vinculada, para cambiar el link (UC-A2: *"se puede cambiar la
carpeta vinculada en cualquier momento sin restricción"*) — el mismo endpoint sirve al modal
"Vincular carpeta" y al modal "Editar carpeta" del Figma, porque la operación es idéntica
(upsert del link). Un `area_id` o una `sensitivity` fuera de `{P, R, C}` MUST responder 404/422.

#### Scenario: vincular una carpeta sin vínculo previo devuelve 200

- **GIVEN** el Área `Tecnología` con la carpeta `C` sin vincular
- **WHEN** `PUT /areas/{id}/folders/C/link` con `{"drive_link": "https://drive.google.com/..."}`
- **THEN** HTTP 200, y `GET /areas` refleja `folders_linked_count` incrementado en 1 para esa Área
- _Verificación pytest:_ `test_put_folder_link_links_an_unlinked_folder` — comparte propiedad con
  `test_put_folder_link_creates_link_without_previous_value` (`test_areas_write_surface.py`)

#### Scenario: cambiar el link de una carpeta ya vinculada no está restringido

- **GIVEN** la carpeta `C` ya vinculada a un link
- **WHEN** `PUT /areas/{id}/folders/C/link` con un link distinto
- **THEN** HTTP 200, y el link queda actualizado — `folders_linked_count` no cambia (ya contaba)
- _Verificación pytest:_ comparte propiedad con
  `test_put_folder_link_changes_an_already_linked_folder` (`test_areas_write_surface.py`): cambia el link de una carpeta ya vinculada, verifica 200 y que `folders_linked_count` no cambia

#### Scenario: no valida accesibilidad de Drive — declarado, no un bug

- **GIVEN** cualquier string no vacío como `drive_link`
- **WHEN** `PUT /areas/{id}/folders/P/link`
- **THEN** HTTP 200, sin ninguna llamada de red a Drive
- _Verificación pytest:_ `test_put_folder_link_does_not_call_drive_to_validate_the_link` —
  **a crear**

#### Scenario: una sensitivity fuera de P/R/C es 422

- **GIVEN** un administrador con el permiso
- **WHEN** `PUT /areas/{id}/folders/X/link`
- **THEN** HTTP 422
- _Verificación pytest:_ `test_put_folder_link_rejects_an_unknown_sensitivity` — comparte
  propiedad con `test_put_folder_link_invalid_sensitivity_returns_422`
  (`test_areas_write_surface.py`)

---

### Requirement: put-content-access-otorga-o-revoca-una-celda-de-un-nivel

`PUT /areas/{area_id}/levels/{level_number}/content-access/{target_area_id}/{sensitivity}` MUST
autorizar con `require_org(configurar_roles_y_permisos)` y aceptar `{granted: boolean}`. Es el
único endpoint que **escribe** `level_area_access` para un sujeto Nivel — hoy no existe ninguno, y
sin él la pantalla de "Roles y permisos" (`943:23176`) sólo puede leer la matriz que
`level-access-grants` sembró, nunca cambiarla. El mismo endpoint cubre las **dos** tablas de la
pantalla: `target_area_id == area_id` es "acceso a carpetas propias del área"; `target_area_id`
distinto es "acceso a otras áreas" — es la misma fila de `level_area_access`, con la misma clave
`(sujeto, área destino, sensibilidad)` que `level-access-grants` ya fija.

`granted: true` MUST crear la fila si no existe (no-op si ya existe); `granted: false` MUST borrar
la fila si existe (no-op si no existe) — nunca escribir una fila en `false` (§ MUST NOT
materializarse filas en `false`, `level-access-grants`). Un `area_id`/`level_number`/
`target_area_id` inexistente MUST responder 404; una `sensitivity` fuera de `{P, R, C}` MUST
responder 422.

#### Scenario: otorgar una celda crea la fila

- **GIVEN** el Nivel 1 de `Tecnología` sin ninguna fila de acceso a `Marketing`
- **WHEN** `PUT .../levels/1/content-access/{id de Marketing}/R` con `{"granted": true}`
- **THEN** HTTP 200, y existe exactamente 1 fila de `level_area_access` para ese sujeto y ese destino
- _Verificación pytest:_ `test_put_content_access_grants_a_cell_creates_the_row` —
  comparte propiedad con `test_missing_grant_row_means_no_access` (`level-access-grants`)

#### Scenario: revocar una celda borra la fila, no la deja en false

- **GIVEN** el Nivel 1 de `Tecnología` con una fila de acceso `R` a `Marketing`
- **WHEN** `PUT .../levels/1/content-access/{id de Marketing}/R` con `{"granted": false}`
- **THEN** HTTP 200, y no queda ninguna fila de `level_area_access` para ese sujeto y ese destino
- _Verificación pytest:_ `test_put_content_access_revoking_deletes_the_row` — comparte propiedad
  con `test_revoking_grant_deletes_the_row` (`level-access-grants`)

#### Scenario: otorgar la misma celda dos veces es idempotente

- **GIVEN** el Nivel 1 de `Tecnología` con acceso `P` ya otorgado a `Marketing`
- **WHEN** se repite `PUT .../levels/1/content-access/{id de Marketing}/P` con `{"granted": true}`
- **THEN** HTTP 200 en las dos llamadas, y sigue existiendo exactamente 1 fila para ese par
- _Verificación pytest:_ `test_put_content_access_granting_twice_is_idempotent`

#### Scenario: sin el permiso, 403

- **GIVEN** un administrador sin `configurar_roles_y_permisos`
- **WHEN** `PUT .../content-access/...`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_put_content_access_without_permission_returns_403`

---

### Requirement: put-content-access-del-admin-otorga-o-revoca-una-celda

`PUT /admin/content-access/{target_area_id}/{sensitivity}` MUST autorizar con
`require_org(configurar_roles_y_permisos)` y aceptar `{granted: boolean}`, escribiendo filas de
`level_area_access` con `subject_kind = 'admin'` — el mismo mecanismo que
`put-content-access-otorga-o-revoca-una-celda-de-un-nivel`, pero para el sujeto Admin, que es único
y global (`el-admin-es-un-sujeto-de-la-misma-tabla-de-grants`, `level-access-grants`): destildar acá
afecta a todos los administradores a la vez, nunca a uno solo.

#### Scenario: destildar una sensibilidad al Admin cambia lo que el Admin recupera

- **GIVEN** un Admin con acceso por default a todas las áreas × P/R/C, y chunks `C` en `Tecnología`
- **WHEN** `PUT /admin/content-access/{id de Tecnología}/C` con `{"granted": false}`
- **AND** un administrador consulta sobre `Tecnología`
- **THEN** el conjunto de chunks devuelto NO contiene ningún chunk `C`
- _Verificación pytest:_ el mismo test citado en `level-access-grants` —
  `test_unchecking_admin_sensitivity_changes_retrieved_chunks`, ahora con este endpoint como el
  punto de entrada HTTP que lo ejercita

#### Scenario: el cambio afecta a todos los administradores

- **GIVEN** dos usuarios administradores
- **WHEN** uno de los dos hace `PUT /admin/content-access/{id}/R` con `{"granted": false}`
- **THEN** la resolución de accesos del otro administrador refleja el mismo cambio
- _Verificación pytest:_ mismo test citado en `level-access-grants` —
  `test_admin_grants_are_global_to_the_role`

---

### Requirement: put-platform-permissions-de-un-nivel

`PUT /areas/{area_id}/levels/{level_number}/platform-permissions` MUST autorizar con
`require_org(configurar_roles_y_permisos)` y aceptar el cuerpo con **exactamente** las 5 claves de
`cinco-permisos-de-plataforma-por-area-mas-nivel` (`level-access-grants`), cada una `boolean`.
`extra="forbid"` — un cuerpo con una clave desconocida o con una de las 6 claves de administración
MUST responder 422, no ignorarla en silencio (mismo criterio que `PATCH /users/{user_id}` con
`is_admin`). Escribe las 5 filas de `platform_permission_grants` de ese Nivel en una sola operación.

#### Scenario: actualizar los 5 permisos de un Nivel devuelve 200 con el estado resultante

- **GIVEN** el Nivel 2 de `Tecnología` con los 5 permisos en default (todos `true`)
- **WHEN** `PUT .../levels/2/platform-permissions` con `{"crear_proyectos": false, "compartir_conversaciones": true, "gestionar_fuentes_propias": true, "marcar_no_relevante": true, "ver_consumo": true}`
- **THEN** HTTP 200, y `crear_proyectos` queda `false` mientras los otros 4 quedan `true`
- _Verificación pytest:_ comparte propiedad con
  `test_revoking_one_platform_permission_leaves_the_other_four` (`level-access-grants`)

#### Scenario: un permiso de administración en el cuerpo es 422

- **GIVEN** un Nivel cualquiera
- **WHEN** `PUT .../platform-permissions` con `configurar_roles_y_permisos: true` entre las claves
- **THEN** HTTP 422, y ningún permiso del Nivel cambió
- _Verificación pytest:_ `test_put_platform_permissions_admin_key_in_body_returns_422`
  (`test_roles_permissions_write_surface.py`)

**Errata (corregida en la revisión post-apply, hallazgo `READ-002` del 4R):** la cita anterior
apuntaba a `test_admin_permission_cannot_be_granted_to_a_level` (`level-access-grants`), que es un
test de UNIDAD del resolver `is_permission_granted` — nunca invoca HTTP ni asevera un 422. El test
correcto para este escenario HTTP ya existía en el mismo archivo que otros tests que este spec cita
correctamente; solo faltaba usarlo.

#### Scenario: falta una de las 5 claves es 422

- **GIVEN** un Nivel cualquiera
- **WHEN** `PUT .../platform-permissions` con solo 4 de las 5 claves
- **THEN** HTTP 422 — el cuerpo declara el estado completo, no un patch parcial por clave
- _Verificación pytest:_ `test_put_platform_permissions_rejects_an_incomplete_body`

---

### Requirement: put-admin-permissions-globales-al-rol

`PUT /admin/permissions` MUST autorizar con `require_org(configurar_roles_y_permisos)` y aceptar
el cuerpo con **exactamente** las 6 claves de `seis-permisos-de-administracion-con-minimo-no-destildable`
(`level-access-grants`), cada una `boolean`. Es **un único conjunto global** para el rol Admin, no
uno por usuario administrador (mismo invariante que el contenido: destildar afecta a todos los
administradores). `extra="forbid"`: un cuerpo con una clave desconocida MUST responder 422.

**El permiso mínimo no destildable MUST NO ser una clave aceptada por este endpoint.** Por diseño
(`design.md` D5: *"el acceso a la pantalla de configuración de Admin es una constante del
resolver, no un grant"*) no existe ningún campo que lo represente: no hay forma de nombrarlo en el
payload para destildarlo, y el schema Pydantic lo garantiza estructuralmente en vez de por
disciplina de runtime.

#### Scenario: destildar un permiso de administración lo desactiva para todos los admins

- **GIVEN** los 6 permisos activados
- **WHEN** `PUT /admin/permissions` con `crear_editar_eliminar_areas: false` y el resto sin cambios
- **AND** otro administrador intenta crear un Área
- **THEN** la operación es rechazada con 403
- _Verificación pytest:_ comparte propiedad con `test_put_admin_permissions_disables_for_every_admin`
  (`test_roles_permissions_write_surface.py`): la fila que escribe es `subject_kind = 'admin'` sin
  columna por-usuario, así que "todos los admins" es un hecho estructural de la fila — no un 403
  de enforcement verificado end-to-end sobre `POST /areas` con un segundo admin real (mismo
  alcance que cita `level-access-grants` §seis-permisos-de-administracion-con-minimo-no-destildable
  para el escenario idéntico).

**Errata (corregida en la revisión post-apply, hallazgo `READ-001` del 4R):** la cita anterior
nombraba `test_disabled_admin_permission_blocks_the_action_for_all_admins`, que no existe en
ningún archivo del repo. La copia de este escenario en `level-access-grants` cita el test real
correcto y acota honestamente su alcance a "hecho estructural de la fila"; esta copia perdió esa
honestidad y afirmaba más de lo que el test citado verifica.

#### Scenario: un payload que intenta nombrar el permiso mínimo es 422, no un downgrade silencioso

- **GIVEN** los 6 permisos activados
- **WHEN** `PUT /admin/permissions` con una clave extra, p. ej. `acceso_configuracion_admin: false`,
  junto a las 6 válidas
- **THEN** HTTP 422, y ninguno de los 6 permisos cambió
- **AND** la pantalla de configuración de Admin sigue siendo alcanzable
- _Verificación pytest:_ `test_put_admin_permissions_rejects_an_unknown_key_impersonating_the_minimum`

---

### Requirement: get-configuracion-de-un-nivel

`GET /areas/{area_id}/levels/{level_number}` MUST autorizar con
`require_org(configurar_roles_y_permisos)` y devolver, para ese Nivel: sus 5 permisos de
plataforma, su acceso de contenido a su propia Área (P/R/C), y su acceso de contenido a otras
Áreas — esta última tabla **paginada y con búsqueda** por nombre de Área, tal como
`la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas` (`areas-folders-levels`) exige para la
lectura. Sin este endpoint, la pantalla `943:23176` no tiene de dónde leer lo que las escrituras de
arriba cambian.

#### Scenario: la tabla de otras áreas pagina y busca contra este endpoint

- **GIVEN** una organización con 100 Áreas y el Nivel 2 de `Tecnología` con accesos dispersos
- **WHEN** `GET /areas/{id}/levels/2?search=Comercial&page=1`
- **THEN** HTTP 200 con una página acotada, filtrada por nombre, no las 100 filas
- _Verificación pytest:_ comparte propiedad con `renders a paginated page instead of all 100 areas`
  y `search filters the other-areas table by name` (`areas-folders-levels`, tests de frontend que
  consumen este endpoint)

#### Scenario: un Nivel recién creado devuelve los 5 permisos en default y cero accesos

- **GIVEN** un Área recién creada
- **WHEN** `GET /areas/{id}/levels/1`
- **THEN** HTTP 200, los 5 permisos de plataforma en `true`, acceso propio en `{}` (ninguna
  sensibilidad) y la tabla de otras áreas vacía
- _Verificación pytest:_ `test_get_level_config_returns_defaults_for_a_fresh_level`

---

### Requirement: get-detalle-de-area

`GET /areas/{area_id}` MUST devolver el detalle que la pantalla de detalle de Área necesita y que el
catálogo NO lleva: por cada una de las **3 carpetas fijas**, su `sensitivity`, su `drive_link`
(`string | null`) y el booleano `linked` derivado; más `id`, `name` y las sub-áreas del Área.

> **Este requirement cierra una referencia colgada que dejó la propia fase de spec de PR6.** El
> requirement `get-areas` (arriba) excluye el detalle por carpeta y lo difiere a *"el endpoint de
> detalle de Área"* — un endpoint que nunca se especificó ni se construyó. El agente de `PR6-A-FE`
> lo reportó al implementar `AreaDetail`: sin este endpoint la pantalla no tiene de dónde sacar el
> estado por carpeta, y **derivarlo de `folders_linked_count` seria inventar el dato** (el conteo
> dice cuántas, no cuáles). Es la clase MUST-colgado, esta vez introducida por el propio ciclo.

**Gate**: `require_org("crear_editar_eliminar_areas")`. Es el permiso de la superficie que esta
lectura sirve —la pantalla de administración de Áreas—, siguiendo el precedente de `get-areas`, que
se gatea con el permiso de la operación a la que alimenta y no con uno de lectura genérico.

`drive_link` MUST ser `string | null` y **NUNCA opcional**: opcional vuelve indistinguible "no está
vinculada" de "el servidor no mandó el campo", que es la misma razón por la que `project_id` no es
opcional en la proyección de conversaciones.

Las 3 carpetas MUST venir **siempre las 3**, incluso sin vincular. `areas-folders-levels` fija que
una carpeta sin vincular no es estado de error, así que omitirla haría desaparecer de la pantalla
justo el caso que hay que poder resolver.

#### Scenario: el detalle trae las tres carpetas con su estado real

- **GIVEN** un Área con `Restringido` vinculada y `Público interno` / `Confidencial` sin vincular
- **WHEN** `GET /areas/{area_id}` con `crear_editar_eliminar_areas`
- **THEN** HTTP 200 con **exactamente 3** entradas de carpeta
- **AND** la de `Restringido` trae `drive_link` no nulo y `linked: true`
- **AND** las otras dos traen `drive_link: null` y `linked: false`
- _Verificación pytest:_ `test_get_area_detail_returns_three_folders_with_real_link_state`

#### Scenario: un Área recién creada trae las tres carpetas sin vincular

- **GIVEN** un Área creada por `POST /areas`, sin ningún link
- **WHEN** `GET /areas/{area_id}`
- **THEN** las 3 entradas vienen con `linked: false`, y **ninguna se omite**
- _Verificación pytest:_ `test_get_area_detail_of_a_fresh_area_lists_three_unlinked_folders`

#### Scenario: sin el permiso, 403

- **GIVEN** un sujeto sin `crear_editar_eliminar_areas`
- **WHEN** `GET /areas/{area_id}`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_area_detail_without_permission_returns_403`

#### Scenario: un Área inexistente es 404

- **WHEN** `GET /areas/{area_id}` con un uuid que no existe
- **THEN** HTTP 404
- _Verificación pytest:_ `test_get_area_detail_unknown_area_returns_404`

### Requirement: get-permisos-de-administracion

`GET /admin/permissions` MUST autorizar **solo** con la condición de ser el sujeto Admin (el
permiso mínimo no destildable, § `design.md` D5) — MUST NOT exigir además ninguno de los 11
permisos nombrados.

> **La razón anterior era FALSA y se corrige acá (2026-09-06).** Decía que exigir
> `configurar_roles_y_permisos` para leer esta pantalla *"reabriría exactamente el bloqueo total que
> el permiso mínimo existe para evitar"*. **Eso hoy no puede pasar**: D5 hace ese permiso
> incondicional, y `resolve_admin_permissions` lo agrega a todo Admin exista o no su fila
> (`granted = set(granted_keys) | {MINIMUM_ADMIN_PERMISSION_KEY}`). O sea que
> `require_org(configurar_roles_y_permisos)` se reduce **exactamente** a `is_admin`, y las dos
> guardas son hoy indistinguibles para cualquier sujeto. El orquestador verificó esto leyendo el
> resolver, dedujo que la exención no compraba nada, cambió el endpoint a `require_org(...)` — y
> este MUST NOT lo refutó. Se revirtió.
>
> **La razón VERDADERA es un desacople, no un bloqueo.** El MUST NOT existe para que esta lectura
> NO quede atada a una clave nombrada, de modo que la pantalla siga siendo alcanzable **si D5
> cambia** y el mínimo se vuelve destildable. Con la guarda por factory, ese cambio dejaría afuera
> justo al Admin que el mínimo protege, y el defecto aparecería lejos de acá. Con `is_admin`
> inline, no.
>
> Se deja escrito porque una razón falsa en un requirement es peor que ninguna: invita a
> "arreglar" el código que la contradice, que es exactamente lo que estuvo por pasar.

#### Scenario: un Admin con todo lo demás destildado sigue pudiendo leer esta pantalla

- **GIVEN** un Admin con los otros 5 permisos de administración destildados
- **WHEN** `GET /admin/permissions`
- **THEN** HTTP 200, con los 6 permisos y su estado actual
- _Verificación pytest:_ comparte propiedad con
  `test_admin_config_screen_reachable_with_all_other_permissions_off` (`level-access-grants`)

#### Scenario: un sujeto Nivel, no Admin, no puede leer esta pantalla

- **GIVEN** un usuario cuyo sujeto es Área+Nivel, no Admin
- **WHEN** `GET /admin/permissions`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_admin_permissions_rejects_a_non_admin_subject`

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
| `test_post_query_with_phantom_project_id_returns_403_and_writes_nothing` (`tests/integration/test_query_persists_turn.py:754`) | **Reapuntado** a `test_post_query_with_phantom_area_id_returns_403_and_writes_nothing`. **No se borra**: fija que un scope inalcanzable es 403 y no deja rastro escrito, propiedad que sobrevive al cambio de eje. Es un test **distinto** de `test_phantom_area_id_rejected_before_retrieval_and_llm` (`query-answering`), que cubre la guarda de costo; los dos MUST existir |
| `test_post_query_with_viewer_role_persists_its_own_turn` (`:618`) | **Cuerpo modificado, nombre conservado.** El inventario de fixture de este mismo delta (`:311`) pide reescribir el GIVEN a "un sujeto que sólo puede leer"; eso no obliga a renombrar, y renombrarlo agregaría churn sin cambiar la propiedad aseverada |
| `test_post_query_returns_200_with_conversation_and_message_ids`, `..._without_conversation_id_creates_one_and_returns_ids`, `..._with_conversation_id_appends_turn_to_same_conversation`, `..._with_foreign_conversation_id_returns_404_and_writes_nothing`, `..._with_malformed_conversation_id_returns_422`, `..._keeps_confidence_and_retrieval_agreement_with_conversation_ids` | **Cuerpo modificado, nombre conservado** — el body pasa a declarar scope en vez de `project_id`. Ninguno cambia la propiedad que asevera |
| `test_post_query_with_a_granted_existing_area_returns_200_and_writes_the_turn` | **A crear** — control positivo del 403 fantasma |
| `test_post_query_ignores_a_project_id_in_the_body` | **A crear** — cierra el eje viejo |
