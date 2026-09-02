# Delta for api-endpoints

> Trazabilidad: `design.md` §7 S3, §7 S3b, R10. El guardián existente
> `tests/unit/test_require_dependency.py` MUST seguir en verde y su piso de sanidad sube.

## MODIFIED Requirements

### Requirement: dependency-require-action

MUST existir una dependency de autorización parametrizada `require(action: Action)` que:
1. Extrae los `Claims` via `Depends(get_current_claims)`.
2. Extrae `project_id` del path o body de la request.
3. Llama `RbacService.authorize(claims, action, project_id)` (puro).
4. Si autorizado: retorna los `Claims` al handler.
5. Si no autenticado: propaga `AuthError` → 401.
6. Si no autorizado: propaga `ForbiddenError` → 403.

**`project_id is None` MUST lanzar `ForbiddenError` incondicionalmente (Previamente: un
`project_id` ausente hacía que `require()` devolviera los claims sin autorizar — fail-open
alcanzable en teoría, cerrado hoy solo por el guardián de endpoints). Esta rama era inalcanzable
antes de este cambio, así que cerrarla no altera el comportamiento de ningún endpoint existente.**

La dependency MUST ser fail-closed: cualquier excepción interna también resulta en 401 (nunca 200
por defecto).

#### Scenario: dependency require(WRITE) con rol suficiente retorna claims

- **GIVEN** `Claims` con `roles = {"proj-1": "analyst"}` y `project_id = "proj-1"`
- **WHEN** se invoca `require(Action.WRITE)` con esos claims
- **THEN** la dependency retorna los `Claims` sin lanzar excepción
- _Verificación pytest:_ `test_require_write_with_sufficient_role_returns_claims`

#### Scenario: dependency require(WRITE) con rol insuficiente lanza ForbiddenError

- **GIVEN** `Claims` con `roles = {"proj-1": "viewer"}`
- **WHEN** se invoca `require(Action.WRITE)` para `proj-1`
- **THEN** se lanza `ForbiddenError`
- _Verificación pytest:_ `test_require_write_viewer_role_raises_403`

#### Scenario: dependency require sin Claims lanza AuthError

- **GIVEN** una request sin header `Authorization`
- **WHEN** `get_current_claims` no puede extraer un token
- **THEN** se lanza `AuthError`
- _Verificación pytest:_ `test_require_no_auth_header_returns_401`

#### Scenario: require con project_id ausente rechaza incondicionalmente

- **GIVEN** un `project_id` que resuelve a `None` (path ausente y sin campo requerido en el body)
- **WHEN** se invoca `require(Action.READ)`
- **THEN** se lanza `ForbiddenError`, nunca los claims sin autorizar
- _Verificación pytest:_ `test_require_with_project_id_none_raises_forbidden_unconditionally`

---

### Requirement: post-query

`POST /query` MUST validar el payload (`question`, `project_id`, `top_k`, y ahora
`conversation_id` **opcional**), autorizar con `Action.READ`, y retornar HTTP 200 con
`QueryResponse`.

**Entrada.** `conversation_id` MUST ser opcional y, cuando viene, MUST ser un UUID válido; un valor
mal formado MUST responder 422 en `application/problem+json`. Ausente ⇒ la conversación **nace con
esta pregunta** y el endpoint devuelve su id (D2: **no hay `POST /conversations`**, para no elegir
entre un endpoint `Action.WRITE` que dejaría al `viewer` sin conversaciones y un segundo
endpoint READ-que-escribe, y para no producir conversaciones fantasma sin turnos). Presente ⇒ el
turno se agrega a esa conversación. Un `conversation_id` invisible bajo RLS —de otro dueño o
inexistente— MUST responder **404, no 403** (ver `conversacion-invisible-por-rls-responde-404-no-403`
en `conversation-endpoints`); un `project_id` fuera de `claims.project_ids` sigue respondiendo **403**
por `proyecto-invisible-retorna-403`, sin cambio. Un `project_id` presente en `claims.project_ids`
**pero AUSENTE como fila real en `projects`** MUST responder también **403**, en
`application/problem+json`, ANTES de invocar retrieval o generación (fix de W8; ver capacidad
`query-answering`, requirement `router-composition-root-set-tenant-guc-antes-de-retrieval`, paso 6)
— mismo código de estado que `proyecto-invisible-retorna-403`, mecanismo distinto (existencia en
base, no membresía en el token) y misma razón: no crear un oráculo de existencia distinguible entre
"no sos miembro" y "el proyecto no existe".

**Salida.** `QueryResponse` MUST agregar `conversation_id` y `message_id`, los dos UUID en formato
string generados por el servidor. MUST seguir emitiendo `answer`, `sources`, `status`, `usage` y
**los dos** campos de confianza: `confidence` **y** `retrieval_agreement`. `confidence` está
deprecado pero **no se puede dejar de emitir** — `api/schemas/query.py:84-103` documenta la cadena
de fallo exacta (el campo ausente llega como `undefined` a una pestaña ya abierta, la guarda
`confidence !== null` es verdadera y `confidence.toFixed(2)` revienta) y
`apps/frontend/tests/unit/ChatPanel.test.tsx` la fija.

**El endpoint conserva `Action.READ` aunque ahora escriba (D3), y eso es una decisión declarada, no
una omisión.** La fila que se escribe es el turno propio de quien pregunta: un efecto colateral de
una acción que ya está autorizado a ejecutar. Promoverlo a `Action.WRITE` le negaría al `viewer` la
posibilidad de consultar, una regresión real de producto fijada por escenario en
`query-answering` (`POST /query con rol viewer retorna 200`). La frontera real de la escritura la
impone RLS por `owner_user_id`, no el código de aplicación. MUST evaluarse como decisión por la lente de
review.

(Previamente: un `project_id` presente en `claims.project_ids` pero ausente de `projects` no tenía
ningún control declarado en este contrato — llegaba hasta el `INSERT` en `conversations`, violaba la
foreign key compuesta `(project_id, org_id)`, y la respuesta era un 500 genérico emitido después de
pagar la generación completa del LLM.)

> **Reconciliado con design §2.1 (B3.2) — nota histórica, se conserva:** campo `question` (no
> `query_text`); respuesta con `status: "not_implemented_until_b5"` (no `job_id: null`). El status
> explícito le dio a B6 una forma estable contra la cual desarrollar.
>
> **Reconciliación con el árbol vigente (este cambio):** la forma stub de B3 ya **no** es lo que el
> endpoint responde — `query-answering` la reemplazó por completo
> (`stub-not-implemented-reemplazado`, `contrato-completo-post-query-json-schema`) y el handler real
> devuelve `status: "ok"`. `not_implemented_until_b5` sobrevive únicamente como **default del modelo
> Pydantic** (`test_endpoint_schemas.py:113-119`, `test_query_schema.py:41-44`), nunca como
> respuesta del endpoint. Este delta no podía agregar campos a una forma que el requirement
> describía mal sin arrastrar la contradicción, así que la corrige explícitamente en vez de
> heredarla en silencio.


(Previamente: la columna se llamaba `owner_sub` y el GUC `app.current_user_sub`. El reset total de
datos de D1 hace el rename gratuito ahora: sin backfill y sin migracion de datos previos. La
conducta que este requirement fija no cambia; cambia el nombre de la columna y del GUC que nombra.)

#### Scenario: POST /query con rol READ retorna 200 con el contrato ampliado

- **GIVEN** un JWT con rol `viewer` en `proj-1` (viewer puede leer)
- **AND** body `{"question": "¿qué es X?", "project_id": "proj-1"}` sin `conversation_id`
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 200 con `status: "ok"`
- **AND** el body contiene `answer`, `sources`, `confidence`, `retrieval_agreement`,
  `conversation_id` y `message_id`
- **AND** `conversation_id` y `message_id` son UUID en formato string
- _Verificación pytest:_ `test_post_query_returns_200_with_conversation_and_message_ids`

#### Scenario: POST /query sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest (existente, sin renombrar):_ `test_post_query_no_auth_returns_401`

#### Scenario: POST /query sin conversation_id crea la conversación y devuelve su id

- **GIVEN** un JWT válido y ninguna conversación previa del solicitante en `proj-1`
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** `GET /projects/proj-1/conversations` devuelve exactamente una conversación, con ese `id`,
  `message_count == 1` y el título derivado de la pregunta
- _Verificación pytest:_ `test_post_query_without_conversation_id_creates_one_and_returns_ids`

#### Scenario: POST /query con conversation_id agrega el turno a la misma conversación

- **GIVEN** una conversación propia creada por un `POST /query` anterior
- **WHEN** se hace un segundo `POST /query` con ese `conversation_id`
- **THEN** HTTP 200 y el `conversation_id` devuelto es el mismo
- **AND** el `message_id` devuelto es distinto del anterior
- **AND** el detalle de la conversación devuelve dos turnos con `turn_index` 0 y 1
- _Verificación pytest:_ `test_post_query_with_conversation_id_appends_turn_to_same_conversation`

#### Scenario: POST /query con conversation_id de otro dueño retorna 404 y no escribe nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** no se creó ninguna conversación nueva para A
- **AND** la conversación de B no ganó ningún turno
- _Verificación pytest:_ `test_post_query_with_foreign_conversation_id_returns_404_and_writes_nothing`

#### Scenario: POST /query con conversation_id mal formado retorna 422

- **GIVEN** un JWT válido
- **WHEN** se hace `POST /query` con `conversation_id` que no es un UUID
- **THEN** HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_query_with_malformed_conversation_id_returns_422`

#### Scenario: un viewer conserva la consulta y por lo tanto puede tener conversaciones

- **GIVEN** un JWT con rol `viewer` en `proj-1`
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 (D3: el endpoint escribe pero sigue autorizando con `Action.READ`)
- **AND** la conversación creada le pertenece y aparece en su listado
- _Verificación pytest:_ `test_post_query_with_viewer_role_persists_its_own_turn`

#### Scenario: la respuesta conserva los dos campos de confianza junto a los ids nuevos

- **GIVEN** un pipeline RAG que produce `confidence = 0.78`
- **WHEN** se hace `POST /query`
- **THEN** el body trae `confidence == 0.78` y `retrieval_agreement == 0.78`
- **AND** además `conversation_id` y `message_id`
- _Verificación pytest:_ `test_post_query_keeps_confidence_and_retrieval_agreement_with_conversation_ids`

#### Scenario: POST /query con project_id fantasma en projects responde 403 y no escribe nada (new)

- **GIVEN** un JWT válido cuyo `project_ids` incluye un `project_id` ausente de `projects`
- **WHEN** `POST /query` con ese `project_id` y sin `conversation_id`
- **THEN** HTTP 403 en `application/problem+json`
- **AND** no se creó ninguna fila en `conversations` ni en `conversation_messages`
- _Verificación pytest:_ `test_post_query_with_phantom_project_id_returns_403_and_writes_nothing`

## ADDED Requirements

### Requirement: require-org-para-endpoints-de-alcance-organizacion

MUST existir `require_org(action: Action)`, que autoriza contra el grant de alcance `org` del
llamante y MUST NOT resolver ni exigir `project_id`. Todo endpoint protegido de este cambio MUST
usar `require()` **o** `require_org()`; el guardián existente se generaliza a ese invariante y su
piso de sanidad (`>= 4`) sube.

#### Scenario: require_org autoriza sin mirar project_id

- **GIVEN** un usuario con grant de alcance `org` y rol `org_admin`
- **WHEN** se invoca `require_org(Action.ADMIN)`
- **THEN** retorna los claims sin exigir `project_id` en ningún lado de la request
- _Verificación pytest:_ `test_require_org_authorizes_without_project_id`

#### Scenario: el guardián acepta require_org como decisión de autorización válida

- **GIVEN** un endpoint protegido que usa `require_org()` en vez de `require()`
- **WHEN** corre el guardián generalizado
- **THEN** no lo marca como bypass, y sigue exigiendo `project_id` en los que usan `require()`
- _Verificación pytest:_ `test_guard_accepts_require_org_as_valid_authorization_decision`

---

### Requirement: get-users-gestion-de-org-admin

`GET /users` MUST autorizar con `require_org(Action.ADMIN)` y devolver, por usuario: fila completa
(email, `status`, `display_name`) + sus grants + estado.

#### Scenario: viewer no puede listar la gestión de usuarios

- **GIVEN** un token de rol `viewer`
- **WHEN** `GET /users`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_users_management_viewer_returns_403`

#### Scenario: org_admin lista usuarios con rol y estado

- **GIVEN** un token con grant de alcance org y rol `org_admin`
- **WHEN** `GET /users`
- **THEN** HTTP 200 y cada item incluye `role` y `status`
- _Verificación pytest:_ `test_get_users_management_admin_returns_role_and_status`

---

### Requirement: get-users-directory-solo-autenticado-sin-datos-sensibles

`GET /users/directory` MUST autorizar solo con `Depends(get_current_claims)` (sin `require()` ni
`require_org()`) y devolver `{id, display_name, email}` de usuarios `status='active'` — y **nada
más**: NUNCA `role`, `status` ni `idp_subject`.

#### Scenario: un viewer puede leer el directorio para elegir destinatario

- **GIVEN** un token de rol `viewer`
- **WHEN** `GET /users/directory`
- **THEN** HTTP 200
- _Verificación pytest:_ `test_get_users_directory_viewer_returns_200`

#### Scenario: el directorio no expone role, status ni idp_subject

- **GIVEN** un token válido cualquiera
- **WHEN** `GET /users/directory`
- **THEN** ningún item del body contiene las claves `role`, `status` ni `idp_subject`
  (aserción sobre claves ausentes, no solo sobre las presentes)
- _Verificación pytest:_ `test_get_users_directory_payload_omits_role_status_idp_subject`

---

### Requirement: post-users-crea-usuario-pending-con-rol

`POST /users` MUST autorizar con `require_org(Action.ADMIN)`, validar `{email, role}`, y crear la
fila `status='pending'` más su grant. Un email ya existente MUST responder 409, no 500.

#### Scenario: crear usuario nuevo devuelve 201 en pending

- **GIVEN** un admin y un email sin fila previa
- **WHEN** `POST /users` con `{email, role: "viewer"}`
- **THEN** HTTP 201, la fila queda `status='pending'`
- _Verificación pytest:_ `test_post_users_creates_pending_user_with_grant`

#### Scenario: crear usuario con email ya existente responde 409

- **GIVEN** un email con fila existente
- **WHEN** `POST /users` con ese email
- **THEN** HTTP 409, no 500
- _Verificación pytest:_ `test_post_users_duplicate_email_returns_409_not_500`
