# Spec: conversation-endpoints

> **Capacidad nueva.** No existe `openspec/specs/conversation-endpoints/spec.md` antes de este cambio: todo este archivo es originalmente `## ADDED Requirements` del delta en `openspec/changes/conversation-domain-backend/specs/conversation-endpoints/spec.md`.
> **Origen:** `openspec/changes/conversation-domain-backend/proposal.md` (D2, D4, D5, D6, §HTTP
> contract, §Contract for #2b-2).
> **Alcance:** backend. Este archivo fija el contrato que #2b-2 (`figma-conversation-domain-ui`)
> hereda sin volver a decidir nada de dominio. **Cero UI.**
> **Modo testing:** Strict TDD — `cd apps/backend && uv run pytest -v`. Integración con
> testcontainers (PostgreSQL real + RLS + JWT RS256 de fixture); auto-salteo local salvo
> `KB_REQUIRE_INTEGRATION=1`, gate ON en CI.
>
> **Resolución del question round (§Proposal question round), aplicada acá:**
> - **Q1 — acción RBAC del renombrado: `Action.READ`.** Consistente con D3. Razón registrada: el
>   título de la conversación propia no es conocimiento compartido del proyecto, y la frontera real
>   es `owner_user_id` por RLS. Se declara como desvío para la lente de review (ver
>   `renombrado-autoriza-con-action-read-desvio-declarado`).
> - **Q2 — aislamiento por persona Y por proyecto.** Dos proyectos ⇒ dos listas separadas para la
>   misma persona. La ruta anidada de D4 lo implica y este archivo lo fija por escenario.
> - **Q5 — sin techo de turnos.** El detalle se acota con `limit` más un máximo duro; la paginación
>   por cursor queda diferida con esa razón registrada.
>
> **Fuera de alcance, con su razón ya registrada en la propuesta:** borrado de conversaciones,
> persistencia de feedback, titulado por LLM, provisioning de `users`, paginación por cursor y
> **cualquier archivo de `apps/frontend`**.

---

## Requirements

### Requirement: rutas-de-conversacion-anidadas-bajo-projects

Las cuatro rutas de conversación MUST estar anidadas bajo `/projects/{project_id}`:

| Método y ruta | Auth |
|---|---|
| `GET /projects/{project_id}/conversations` | `Action.READ` |
| `GET /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |
| `PATCH /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |
| `DELETE /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |

La razón de `Action.READ` en las cuatro **no** es una nota de desvío por ruta: es una regla única,
especificada en `autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones`.

La razón del anidado es **mecánica, no estética**: `api/dependencies/rbac.py:49-90` (`_resolve_project_id`)
resuelve el `project_id` de path o body, y un `project_id` ausente produce un 403 explícito,
fail-closed, garantizado por el guardrail `test_no_protected_endpoint_allows_optional_project_id`.
Un `GET /conversations/{id}` sin body ni `project_id` en el path daría 403 sistemático salvo
construyendo maquinaria RBAC nueva que consulte la base antes de autorizar. Anidar reusa el
precedente ya probado `GET /projects/{project_id}/sources` y **no toca RBAC**.

El router MUST cablearse con `include_router` en `api/main.py`. El guardrail existente MUST seguir en
verde sin modificarse.

#### Scenario: las cuatro rutas están registradas bajo el prefijo de proyecto

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existen las cuatro rutas de conversación —incluido el `DELETE`— y todas empiezan con
  `/projects/{project_id}/`
- _Verificación pytest:_ `test_conversation_routes_are_nested_under_projects`

#### Scenario: el guardrail de project_id opcional sigue en verde

- **GIVEN** las rutas nuevas de conversación
- **WHEN** corre el guardrail existente sobre todos los endpoints protegidos
- **THEN** pasa sin modificaciones: ninguna ruta nueva admite `project_id` opcional
- _Verificación pytest (existente, sin renombrar):_ `test_no_protected_endpoint_allows_optional_project_id`

---

### Requirement: guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion

RLS filtra 0 filas cuando el GUC de usuario está vacío (fail-closed correcto para contención), pero
el **fallo ruidoso corresponde al borde**. Por lo tanto MUST existir una guarda explícita, en un
único lugar de la capa `api/`, que rechace un `claims.sub` vacío **ANTES de abrir la transacción**,
con el mismo criterio fail-closed que `_resolve_project_id` le da a `project_id=""`.

La guarda MUST aplicarse a los cinco handlers que leen, escriben o borran conversaciones: las cuatro
rutas de conversación y `POST /query`. MUST responder 403 en `application/problem+json` y MUST NOT
ejecutar ningún SQL de negocio antes de rechazar. Así "una política que raje donde su hermana filtra"
deja de ser posible: el caso ruidoso nunca llega a la base.

Para el borrado la guarda es además lo que evita el peor caso: un `sub` vacío que llegara a la base
haría que la compuerta del borrado no matcheara y el caller recibiría un 404 sobre una conversación
que **sí** es suya. La guarda sigue viviendo en un solo lugar y ahora cubre cinco handlers.

#### Scenario: un sub vacío es rechazado con 403 antes de tocar la base

- **GIVEN** un JWT válido cuyo claim `sub` es la cadena vacía
- **WHEN** se invoca cada una de las cinco rutas (las cuatro de conversación y `POST /query`)
- **THEN** la respuesta es HTTP 403 en formato `application/problem+json`
- **AND** no se ejecutó ningún statement de negocio contra PostgreSQL (verificado con un espía de
  statements: sólo pudo correr, como máximo, el arranque de la conexión)
- **AND** en el caso del `DELETE`, ninguna fila de `conversations` ni de `conversation_messages` fue
  eliminada
- _Verificación pytest:_ `test_empty_sub_claim_returns_403_before_opening_transaction`

#### Scenario: un sub presente no es afectado por la guarda

- **GIVEN** un JWT válido con `sub` no vacío
- **WHEN** se invoca `GET /projects/{project_id}/conversations`
- **THEN** la respuesta es HTTP 200
- _Verificación pytest:_ `test_non_empty_sub_claim_passes_the_edge_guard`

---

### Requirement: listado-de-conversaciones-propias-por-proyecto-ordenado-por-actividad

`GET /projects/{project_id}/conversations` MUST autorizar con `Action.READ` y devolver HTTP 200 con
la proyección angosta de la capacidad `conversation-persistence`: cada elemento con exactamente
`id`, `title`, `updated_at` y `message_count`, ordenados por `updated_at DESC` — y el orden lo
mantiene la base, no el cliente.

El parámetro `limit` MUST tener default y **máximo duro**, siguiendo el precedente `top_k`
(`gt=0, le=100`): fuera de rango MUST responder 422 en `application/problem+json`. No hay techo de
turnos ni paginación por cursor en este lote (Q5, diferido con razón registrada).

El aislamiento es **por persona y por proyecto** (Q2): la lista MUST contener sólo las
conversaciones cuyo `owner_user_id` es el `sub` del solicitante **y** cuyo `project_id` es el del
path. Dos proyectos ⇒ dos listas disjuntas para la misma persona. La respuesta MUST NOT incluir
conversaciones de otro dueño, ni siquiera dentro de la misma organización.

(Previamente: `owner_sub`.)

#### Scenario: listado devuelve la proyección angosta ordenada por actividad

- **GIVEN** un JWT válido con rol `analyst` y tres conversaciones propias en `proj-1` con distintos
  `updated_at`
- **WHEN** `GET /projects/proj-1/conversations`
- **THEN** HTTP 200
- **AND** cada elemento tiene exactamente las claves `id`, `title`, `updated_at`, `message_count`
- **AND** el orden es `updated_at` descendente
- _Verificación pytest:_ `test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc`

#### Scenario: limit fuera de rango responde 422

- **GIVEN** un JWT válido
- **WHEN** `GET /projects/proj-1/conversations?limit=0` y luego con `limit=101`
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_list_conversations_limit_out_of_range_returns_422`

#### Scenario: la misma persona con dos proyectos obtiene dos listas disjuntas

- **GIVEN** un JWT cuyo `project_ids` incluye `proj-1` y `proj-2`
- **AND** conversaciones propias en los dos proyectos
- **WHEN** se lista cada proyecto
- **THEN** ninguna conversación aparece en las dos listas
- **AND** cada lista contiene exactamente las conversaciones de su propio proyecto
- _Verificación pytest:_ `test_list_conversations_is_scoped_per_project`

#### Scenario: el listado no incluye conversaciones de otro dueño de la misma organización

- **GIVEN** dos personas de la misma organización con conversaciones en `proj-1`
- **WHEN** cada una lista `GET /projects/proj-1/conversations`
- **THEN** ninguna ve los `id` de la otra
- _Verificación pytest:_ `test_list_conversations_excludes_other_owners_same_org`

#### Scenario: sin token responde 401

- **GIVEN** una request sin header `Authorization`
- **WHEN** `GET /projects/proj-1/conversations`
- **THEN** HTTP 401 en formato `application/problem+json`
- _Verificación pytest:_ `test_list_conversations_without_token_returns_401`

---

### Requirement: detalle-de-conversacion-con-turnos-acotados-por-limit

`GET /projects/{project_id}/conversations/{conversation_id}` MUST autorizar con `Action.READ` y
devolver HTTP 200 con la conversación y sus turnos ordenados por `turn_index ASC`. MUST aceptar
`limit` (con default y máximo duro, mismo criterio que el listado) y `before` para acotar la
ventana; fuera de rango MUST responder 422.

Cada turno MUST emitir **los dos** campos de confianza —`confidence` y `retrieval_agreement`— con el
mismo valor: `confidence` está deprecado pero **no se puede dejar de emitir**
(`api/schemas/query.py:84-103` documenta la cadena de fallo exacta y
`apps/frontend/tests/unit/ChatPanel.test.tsx` la fija). Un turno fallido MUST aparecer con
`answer: null` en vez de omitirse (Q4).

El detalle MUST devolver la ventana **más reciente** de turnos, no la más vieja. El orden de
SALIDA es `turn_index ASC`, pero la ventana que se acota con `limit` MUST ser la del final de la
conversación: abrir una conversación larga por sus turnos más viejos obliga al usuario a paginar
hasta donde estaba.

#### Scenario: el detalle devuelve los turnos en orden ascendente

- **GIVEN** una conversación propia con tres turnos
- **WHEN** `GET /projects/proj-1/conversations/{id}`
- **THEN** HTTP 200 y los turnos vienen ordenados por `turn_index` ascendente
- _Verificación pytest:_ `test_get_conversation_detail_returns_turns_ordered_by_turn_index_asc`

#### Scenario: la ventana acotada es la más reciente, no la más vieja

Este escenario existe porque el anterior **no puede fallar por la razón que importa**. Con tres
turnos sembrados y un `limit` por default mayor que tres, `ORDER BY turn_index ASC LIMIT` y
`ORDER BY turn_index DESC LIMIT` seguido de invertir la tupla devuelven exactamente lo mismo. La
propiedad que distingue las dos implementaciones es `turnos > limit`, y ningún escenario la
ejercitaba.

Se pasa un `limit` explícito y pequeño en vez de sembrar `limit + 1` turnos con el default: una
fixture de 51 filas es lenta y la propiedad que hace falta es la relación entre las dos
cantidades, no un conteo absoluto.

- **GIVEN** una conversación propia con **tres** turnos, `turn_index` **0, 1 y 2**
- **WHEN** `GET /projects/proj-1/conversations/{id}?limit=2`
- **THEN** la respuesta trae los turnos `turn_index` **1 y 2**, en ese orden — los **dos últimos**
  de los tres sembrados
- **AND** MUST NOT traer el turno `turn_index` 0
- _Verificación pytest:_ `test_detail_window_is_the_most_recent_turns_not_the_oldest`
- _Nota:_ una implementación con `ORDER BY turn_index ASC LIMIT 2` devolvería los turnos 0 y 1 y
  fallaría este escenario, que es exactamente su propósito
- _Numeración:_ `turn_index` es **base 0** — el agregado del `INSERT` es
  `COALESCE(MAX(m.turn_index) + 1, 0)`, así que el primer turno de una conversación es 0. El
  escenario se enuncia además de forma posicional ("los dos últimos de los tres sembrados") para que
  la intención sobreviva si la base cambiara. Si la fixture siembra a través del adaptador obtiene
  0/1/2 sola; si siembra por SQL crudo MUST fijar esos valores explícitamente

#### Scenario: cada turno emite confidence y retrieval_agreement

- **GIVEN** una conversación con un turno persistido con `confidence = 0.78`
- **WHEN** se consulta el detalle
- **THEN** el turno trae `confidence` y `retrieval_agreement`, los dos presentes y con el mismo valor
- _Verificación pytest:_ `test_detail_turn_emits_both_confidence_and_retrieval_agreement`

#### Scenario: un turno fallido aparece con answer nulo

- **GIVEN** una conversación con un turno persistido con `answer = NULL`
- **WHEN** se consulta el detalle
- **THEN** ese turno aparece en la lista con `answer: null` y su `turn_index` en la secuencia
- _Verificación pytest:_ `test_detail_includes_failed_turn_with_null_answer`

#### Scenario: limit fuera de rango en el detalle responde 422

- **GIVEN** un JWT válido y una conversación propia
- **WHEN** se consulta el detalle con `limit=0` y luego con un `limit` por encima del máximo duro
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_detail_limit_out_of_range_returns_422`

---

### Requirement: renombrado-autoriza-con-action-read-desvio-declarado

`PATCH /projects/{project_id}/conversations/{conversation_id}` MUST aceptar `{ "title": ... }` y
devolver HTTP 200 con la conversación actualizada.

**Autoriza con `Action.READ`, y esto es un desvío declarado (Q1/D5), no una omisión.** Razón:
`Action.WRITE` en este código gatea cambios al **conocimiento compartido del proyecto** (fuentes,
documentos); el título de la conversación propia no es conocimiento compartido. La frontera real es
`owner_user_id` y la impone la base con RLS, no el código de aplicación. Elegir `Action.WRITE`
dejaría a un `viewer` con conversaciones que no puede titular. Este requirement MUST leerse junto a
D3 (`POST /query` conserva `Action.READ` aunque escriba) y MUST evaluarse como decisión por la
lente de review.

`title` MUST validarse: no vacío después de recortar espacios y con el mismo máximo de largo que el
título derivado; violarlo MUST responder 422 en `application/problem+json`. El renombrado MUST
actualizar `updated_at` por el trigger, sin que el escritor lo mencione.

(Previamente: `owner_sub`.)

#### Scenario: renombrar la conversación propia devuelve 200 con el título nuevo

- **GIVEN** un JWT con rol `analyst` y una conversación propia en `proj-1`
- **WHEN** `PATCH /projects/proj-1/conversations/{id}` con `{"title": "Onboarding RRHH"}`
- **THEN** HTTP 200 y el body trae `title == "Onboarding RRHH"`
- **AND** `updated_at` quedó mayor que su valor anterior
- _Verificación pytest:_ `test_patch_conversation_title_returns_200_with_new_title`

#### Scenario: renombrar sube la conversación al tope de la lista — efecto aceptado, no bug

El trigger `BEFORE UPDATE` no distingue qué columna cambió, así que el `PATCH` de título mueve
`updated_at` igual que un turno nuevo y la conversación renombrada pasa al tope del orden
`updated_at DESC`. **Se acepta y se fija por escenario.**

Se acepta porque suprimirlo exigiría deshabilitar el trigger en ese statement — exactamente la
clase de cosa que cada escritor tendría que recordar, que es la razón textual por la que el
precedente (`sources_set_updated_at`) eligió un trigger en vez de un `SET` por statement.

Se fija por escenario porque sin él el comportamiento parece un defecto: quien implemente la lista
del sidebar en un lote posterior va a ver una conversación vieja saltar al tope tras un renombrado
y no va a tener forma de saber si es intencional.

- **GIVEN** dos conversaciones propias en `proj-1`, la A con `updated_at` más viejo que la B
- **AND** el listado devuelve `[B, A]`
- **WHEN** `PATCH` del título de **A**
- **AND** se vuelve a pedir el listado
- **THEN** el orden es `[A, B]`
- _Verificación pytest:_ `test_rename_lifts_conversation_to_top_of_activity_order`

#### Scenario: un viewer puede renombrar su propia conversación

- **GIVEN** un JWT con rol `viewer` y una conversación propia
- **WHEN** `PATCH` con un título válido
- **THEN** HTTP 200 — esta es exactamente la capacidad que `Action.READ` preserva y que
  `Action.WRITE` habría negado
- _Verificación pytest:_ `test_patch_conversation_title_with_viewer_role_returns_200`

#### Scenario: un título vacío o sólo espacios responde 422

- **GIVEN** un JWT válido y una conversación propia
- **WHEN** `PATCH` con `{"title": "   "}` y luego con un título por encima del máximo de largo
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- **AND** el título persistido no cambió
- _Verificación pytest:_ `test_patch_conversation_invalid_title_returns_422_and_does_not_change_row`

---

### Requirement: conversacion-invisible-por-rls-responde-404-no-403

Una conversación de otro dueño es **invisible** bajo RLS. La respuesta correcta es **404, no 403**:
un 403 confirmaría que la fila existe y convertiría el endpoint en un oráculo de existencia sobre
conversaciones ajenas. MUST aplicarse a las cuatro rutas de conversación —incluido el borrado— y al
`conversation_id` recibido por `POST /query`.

En el borrado la regla tiene una obligación extra: una conversación invisible MUST responder 404
**y MUST NOT destruir nada**. Un 404 que igual borró es peor que un 403.

**Precisión para no contradecir el corpus vigente:** `api-endpoints`
(`proyecto-invisible-retorna-403`) unifica en **403** el caso del `project_id`, y eso **no cambia** —
ahí la frontera es la membresía en `claims.project_ids`, resuelta antes de tocar la base, y devolver
404 filtraría la existencia de proyectos de otra organización. Las dos reglas conviven porque
protegen recursos distintos: `project_id` fuera de los claims ⇒ 403; `conversation_id` invisible bajo
RLS ⇒ 404.

Un `conversation_id` que no existe y un `conversation_id` que existe pero es de otro dueño MUST ser
**indistinguibles** desde afuera. En el borrado se agrega un tercer caso indistinguible: un
`conversation_id` **ya borrado**.

#### Scenario: la conversación de otro dueño responde 404

- **GIVEN** dos personas de la misma organización, y una conversación del dueño B
- **WHEN** el dueño A hace `GET` y luego `PATCH` sobre ese `conversation_id`
- **THEN** las dos respuestas son HTTP 404 en formato `application/problem+json`
- **AND** el título de la conversación de B no cambió
- _Verificación pytest:_ `test_other_owner_conversation_returns_404_on_get_and_patch`

#### Scenario: borrar la conversación de otro dueño responde 404 y no destruye nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B con tres turnos
- **WHEN** el dueño A hace `DELETE` sobre ese `conversation_id` (el caso "adivinar el id")
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** después de que la transacción del request terminó, la fila de B sigue existiendo y sus tres
  turnos siguen existiendo
- **AND** control positivo: el mismo `DELETE` hecho por B devuelve 204 y deja cero turnos
- _Verificación pytest:_ `test_other_owner_conversation_delete_returns_404_and_leaves_it_intact`

#### Scenario: inexistente y ajena son indistinguibles

- **GIVEN** un UUID que no corresponde a ninguna fila y el UUID de una conversación ajena
- **WHEN** se consultan los dos
- **THEN** las dos respuestas tienen el mismo status 404 y el mismo cuerpo problem+json salvo por
  campos no discriminantes
- _Verificación pytest:_ `test_nonexistent_and_foreign_conversation_are_indistinguishable`

#### Scenario: inexistente, ajena y ya borrada son indistinguibles en el borrado

- **GIVEN** un UUID inexistente, el UUID de una conversación ajena y el UUID de una conversación
  propia que ya fue borrada
- **WHEN** se hace `DELETE` sobre los tres
- **THEN** las tres respuestas tienen status 404 y el mismo cuerpo problem+json salvo por campos no
  discriminantes
- _Verificación pytest:_ `test_delete_nonexistent_foreign_and_already_deleted_are_indistinguishable`

#### Scenario: un project_id fuera de los claims sigue respondiendo 403

- **GIVEN** un JWT cuyo `project_ids` no incluye `proj-9`
- **WHEN** `GET /projects/proj-9/conversations`
- **THEN** HTTP 403 en formato `application/problem+json` (regla vigente de `api-endpoints`, sin
  cambio)
- _Verificación pytest:_ `test_conversation_route_with_foreign_project_id_returns_403`

---

### Requirement: esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id

Los esquemas de respuesta de `api/schemas/conversations.py` MUST NOT incluir `owner_user_id` ni
`org_id` en ninguna de las tres rutas, por el mismo criterio que ya fija
`contrato-completo-post-query-json-schema` ("MUST NOT incluir campos privados como `org_id`") y por
la razón registrada en `proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion`:
`owner_user_id` es el identificador de usuario de la KB y no tiene ninguna necesidad de producto del
lado del cliente — la UI no filtra por dueño porque no puede ver lo ajeno.

(Previamente este requirement se llamaba `esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id`
y hablaba de `owner_sub` como "identificador de sujeto del IdP".)

#### Scenario: ninguna respuesta de conversación filtra identidad ni tenant

- **GIVEN** respuestas 200 de las tres rutas de conversación
- **WHEN** se inspeccionan los cuerpos JSON, incluidos los objetos anidados de turno
- **THEN** ninguna clave `owner_user_id` ni `org_id` aparece en ningún nivel
- _Verificación pytest:_ `test_conversation_responses_omit_owner_user_id_and_org_id`

---

### Requirement: handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio

Cada handler de conversación MUST seguir el patrón de composition root ya probado en
`routers/query.py` y `routers/sources.py`, en este orden:

1. Autorizar con `require(Action.READ)` y aplicar la guarda de `sub` vacío (ver
   `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`).
2. Abrir sesión y transacción (`async with sm() as session: async with session.begin():`).
3. Obtener la conexión (`conn = await session.connection()`).
4. `await set_tenant_guc(conn, claims)` — **antes de cualquier SQL de negocio**.
5. Construir el adaptador de conversación por-request sobre esa conexión.
6. Invocar el método del puerto.
7. Mapear la proyección al esquema de respuesta y retornar.

`org_id` y `sub` MUST tomarse **siempre de los claims**, nunca del body ni de la query string;
`project_id` viene del path. El adaptador MUST instanciarse por-request (lleva la conexión de la
transacción activa), nunca como singleton.

#### Scenario: el GUC se setea antes del primer SQL de conversación

- **GIVEN** espías de `set_tenant_guc` y de los métodos del adaptador de conversación
- **WHEN** se invoca cada una de las cuatro rutas con éxito
- **THEN** en las cuatro, `set_tenant_guc` se llamó ANTES del primer método del adaptador
- _Verificación pytest:_ `test_conversation_handlers_set_guc_before_any_conversation_sql`

#### Scenario: el router de conversaciones está incluido en la app

- **GIVEN** `api/main.py` después de este cambio
- **WHEN** se inspecciona el esquema OpenAPI generado
- **THEN** las cuatro rutas de conversación están documentadas con sus respuestas 401/403/404/409/422/204
- _Verificación pytest:_ `test_conversation_router_is_included_and_documented_in_openapi`

#### Scenario: el org_id de la respuesta nunca proviene del cliente

- **GIVEN** una request que intenta forzar `org_id` por body o query string
- **WHEN** se invoca cualquiera de las cuatro rutas
- **THEN** el valor del cliente se ignora: el filtrado sigue usando el `org_id` de los claims y el
  resultado es idéntico al de la misma request sin ese parámetro
- _Verificación pytest:_ `test_conversation_handlers_ignore_client_supplied_org_id`

---

### Requirement: borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos

`DELETE /projects/{project_id}/conversations/{conversation_id}` MUST realizar borrado duro —sin
`deleted_at`— de la conversación propia y todos sus turnos en una transacción única, responder HTTP
**204 sin cuerpo**, y responder **404 para desconocida/ajena/ya borrada** (indistinguible) e
**indistintible** de inexistente.

El borrado MUST ser **acotado por compuerta de tres ejes** (ver `compuerta-de-tres-ejes…`) y
consistir en exactamente tres statements ordenados en una sola transacción — **NO `ON DELETE
CASCADE`** (ver razón en `compuerta-de-tres-ejes…`). La compuerta ejecuta un `SELECT … FOR UPDATE`,
no deja registros visibles si hay desacuerdo. El `RETURNING id::text` MUST devolver el id leído de la
fila, no el parámetro del cliente.

#### Scenario: borrado de conversación propia devuelve 204 y la elimina junto a sus turnos

- **GIVEN** un JWT con rol `analyst` y una conversación propia con tres turnos
- **WHEN** `DELETE /projects/proj-1/conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** después de que la transacción cerró, la conversación y sus tres turnos no existen
- _Verificación pytest:_ `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail`

#### Scenario: borrado de conversación inexistente responde 404

- **GIVEN** un JWT válido y un UUID que no corresponde a ninguna fila
- **WHEN** `DELETE /projects/proj-1/conversations/{uuid-inexistente}`
- **THEN** HTTP 404 en formato `application/problem+json`
- _Verificación pytest:_ `test_second_delete_of_same_conversation_returns_404`

---

### Requirement: compuerta-de-tres-ejes-con-for-update-antes-de-cualquier-statement-destructivo

La compuerta MUST ejecutarse **dentro de `session.begin()`** con un `SELECT … FOR UPDATE` sobre las
tres columnas de aislamiento: `id`, `project_id` (directo) y los dos GUC de RLS (`owner_user_id` vía
la política). El `SELECT` aterriza en ninguna fila si falla cualquiera de los tres ejes — la
compuerta devuelve `None` inmediatamente sin ejecutar ningún `DELETE`.

**¿Por qué `FOR UPDATE` aquí?** El puerto no ejecuta el generador de LLM, así que no hay wait
extenso. La compuerta aterrizaría el delete side por cinco segundos mientras el `/query` en otra
conexión sostiene un `FOR KEY SHARE` en la fila, y la serialización es lo que hace que DELETE-side
23503 sea **imposible en práctica** — inalcanzable. El `FOR UPDATE` marca la invariante: la
destrucción es atómica respecto a cualquier lectura de la familia de la fila. MUST NOT simplificarse
a sólo `SELECT` sin el `FOR UPDATE`, aunque lo hiciera pasar una simple suite: hay una prueba
dedicada del interlock (la reverse-interleave, task 4.1's `test_delete_blocks_until_inflight_query_turn_commits_then_returns_204`), y ese test **MUST NOT** morir cuando se mutea el `FOR UPDATE`.

**¿Por qué `project_id` en la compuerta, no en la tabla hija?** `conversation_messages` no tiene
`project_id` — ni siquiera como columna, porque el aislamiento es por persona (individual
owner_user_id), no por proyecto. La compuerta cierra el eje de proyecto **en la compuerta**, en el id
único de la tabla padre, de forma que el `DELETE` de hijos es acotado únicamente por
`conversation_id` (la FK lo cierra en owner_user_id y org_id). Una compuerta que deletee por
conversación_id solo, en el eje `project_id` errado, es la data-loss bug: los turnos quedarían
destruidos, pero la validación de FK miraría un `(conversation_id, org_id, owner_user_id)`
inexistente en la tabla padre (porque no matcheó el `project_id` correcto) → 23503 esperado como
no-destructivo, pero el turno ya se fue. D2 resuelve esto.

404 es **levantada dentro de `session.begin()`** — la transacción se abre y se cierra sólo si la
compuerta matcheó. Así "compuerta matcheó, luego statement falló, luego  commit ocurrió" es
imposible: todos los statements están en la transacción y si alguno falla el `begin()` automático
revuelca.

(Previamente: `owner_sub`.)

#### Scenario: la compuerta retorna None cuando el id no existe

- **GIVEN** un UUID que no corresponde a ninguna fila
- **WHEN** se invoca `delete_own(conversation_id, project_id)` desde el adaptador
- **THEN** devuelve `None`
- **AND** ningún `DELETE` fue ejecutado
- _Verificación pytest:_ `test_delete_gate_miss_rolls_back_and_never_commits`

#### Scenario: la compuerta ejecuta FOR UPDATE antes de cualquier destructivo

- **GIVEN** espías de statements ejecutados
- **WHEN** se invoca `delete_own` exitosamente
- **THEN** el primer statement es el `SELECT … FOR UPDATE`
- **AND** el segundo y tercero son los dos `DELETE`
- _Verificación pytest:_ `test_delete_executes_gate_before_any_destructive_statement`

#### Scenario: compuerta con project_id errado no destruye nada y responde 404

- **GIVEN** un `conversation_id` correcto, un `project_id` de un proyecto que el caller es miembro,
  y una conversación que no existe en ese proyecto (existe en otro)
- **WHEN** `DELETE /projects/proj-2/conversations/{id}` donde el `{id}` pertenece a `proj-1`
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** después de que la transacción cerró, la fila y sus turnos siguen existiendo intactos
- **AND** control positivo: el mismo `DELETE` contra `proj-1` devuelve 204 y deja cero turnos
- _Verificación pytest:_ `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`

---

### Requirement: autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones

Los cuatro handlers de conversación (las cuatro rutas) MUST autorizarse con **`Action.READ`** — la
regla es única, no una desviación por ruta. Razón: el título de la conversación propia no es
conocimiento compartido del proyecto (`Action.WRITE` catea cambios a recursos compartidos); la
frontera real es `owner_user_id` y la impone la base con RLS. Un viewer podría crear conversaciones
en `POST /query` pero no podría ni deletearlas ni renombrarlas si los handlers pidieran
`Action.DELETE` o `Action.WRITE`.

Esta regla se declara como ADDED para hacer visible su universalidad: reemplaza el **cuádruple de
notas de desvío por ruta** (Q1/D5) que antes acompañaban cada handler individually.

(Previamente: `owner_sub`.)

#### Scenario: las cuatro rutas de conversación autorizan con Action.READ

- **GIVEN** un JWT con rol `analyst` (posee `Action.READ`, no posee `Action.DELETE` ni
  `Action.WRITE`)
- **WHEN** se invoca las cuatro rutas de conversación (GET/GET/PATCH/DELETE)
- **THEN** todas responden 2xx, nunca 403
- _Verificación pytest:_ `test_conversation_handlers_all_authorize_with_action_read`

---

### Requirement: unica-ruta-destructiva-autorizada-con-action-read

Entre todas las rutas cuyo método HTTP es `DELETE`, exactamente una MUST autorizar con `Action.READ`:
`DELETE /projects/{id}/conversations/{id}`. Todas las otras rutas destructivas MUST autorizar con
`Action.DELETE` (precedente: `delete_source` en `api/routers/sources.py`).

Esta regla fija una propiedad del corpus: las únicas dos rutas de borrado del backend son
`delete_source` (action `Action.DELETE`) y `delete_conversation` (action `Action.READ`). Una
segunda ruta destructiva con `Action.READ` es un error de autorización que el guard falla con un
mensaje que **enumera las rutas ofensoras**, no cuenta simple. Sin este guard, quien agregue una
tercera ruta destructiva en un cambio futuro podría elegir la excepción incorrecta sin saberlo.

#### Scenario: guard falla si hay dos rutas destructivas con Action.READ

- **GIVEN** el árbol del backend con la app FastAPI de production
- **WHEN** corre `test_conversation_delete_is_the_only_destructive_route_authorized_with_action_read`
- **THEN** pasa: `DELETE /projects/{id}/conversations/{id}` y **sólo ella** autoriza con
  `Action.READ`
- _Verificación pytest:_ `test_conversation_delete_is_the_only_destructive_route_authorized_with_action_read`

---

### Requirement: conversacion-borrada-durante-la-generacion-de-query-responde-410-gone-terminal

Cuando una conversación es borrada **durante** la generación de `POST /query` (un interlock inevitable
en una API concurrente), el endpoint MUST discriminar dos casos en la respuesta del cliente:

| Situación | Status | Comportamiento del cliente | Justificación |
|---|---|---|---|
| Turno duplicado: dos request idénticas, la segunda se pisa en `turn_index` | 409 Conflict | **Reintentable**. El cliente ya tiene su turno persistido. | Existente, anterior a este cambio. |
| Conversación desaparece entre `find_own` y `insert_turn` | 410 Gone | **NO reintentable**. El recurso se evaporó. Terminal. | Nueva en este cambio. |

La respuesta 410 es **terminal** bajo el criterio `max-retries=0` de RFC 7231 — nunca se reintenta. El
status 409 ya estaba en `/query` para el conflicto de `turn_index`, así que 410 es el discriminante.

El `ConversationVanishedError` MUST levantarse cuando un `INSERT` de turno viola la FK compuesta con
un SQLSTATE 23503. MUST tener un docstring que reconcilie sus dos call sites opposites (repository
exception → 410 en `/query`, 409 en `DELETE /conversations`), así que una tercera ubicación wired
por nombre **sin leer el docstring** no puede equivocar el contrato.

#### Scenario: conversación borrada durante generación responde 410 no 500

- **GIVEN** dos conexiones: A hace `/query` y espera en generación, B ejecuta
  `DELETE /projects/{id}/conversations/{id}` y hace **commit** en otra transacción
- **WHEN** A intenta insertar el turno después de generar
- **THEN** HTTP 410 Gone en formato `application/problem+json`
- **AND** `type` en problem+json es **distinto** del 409 (`Conflict` vs `Gone`)
- **AND** no hay turno en la conversación (al revés de 409, donde el turno ya existe)
- _Verificación pytest:_ `test_query_returns_410_when_conversation_is_deleted_during_generation`

#### Scenario: 410 es terminal en OpenAPI

- **GIVEN** el esquema OpenAPI del endpoint `POST /query`
- **WHEN** se inspecciona la documentación de 410
- **THEN** lleva la anotación que indica no-retryable (RFC 7231: esta es una cuestión de
  documentación de intención, no de enforcement automático)
- _Verificación pytest:_ `test_openapi_documents_410_gone_on_post_query`

---

### Requirement: rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log

Después de que la transacción de `DELETE /projects/{id}/conversations/{id}` cierra
**exitosamente**, MUST emitirse **exactamente una** línea de log en nivel **INFO**, espejando la
línea de auditoría de `delete_source`. El log MUST portar `org_id`, `project_id`, `conversation_id`
y `turns_deleted` (el conteo exacto de turnos que desaparecieron), y MUST NOT portar
`owner_user_id` (se barró de projections y spans por privacidad).

Esta línea se adopta como una **STATED ASSUMPTION** — el usuario **NO HA DECIDIDO** sobre este
punto (D6). El log no puede responder la pregunta *"quién la borró?"* porque `owner_user_id` está
explícitamente barrado de projections/spans. Y una operación que persiste las preguntas del usuario,
aunque sea de corta duración, puede llevar una **obligación de retención** que una línea de log no
satisface. Si el usuario descubre una necesidad de auditoría que nombre al actor o que persista el
contexto, la línea se modifica en un solo sitio (`api/routers/conversations.py`), reversible en una
línea.

(Previamente: `owner_sub`.)

#### Scenario: delete exitoso emite exactamente una línea de auditoría

- **GIVEN** un espía de logs en nivel INFO
- **WHEN** `DELETE /projects/proj-1/conversations/{id}` de una conversación propia con dos turnos
- **THEN** se captura exactamente una línea INFO
- **AND** contiene `org_id`, `project_id`, `conversation_id` y `turns_deleted=2`
- _Verificación pytest:_ `test_delete_conversation_logs_one_audit_line_with_org_project_id_and_turn_count`

#### Scenario: fallo en gate emite cero líneas de auditoría

- **GIVEN** un espía de logs
- **WHEN** `DELETE` sobre un `conversation_id` inexistente (gate miss)
- **THEN** no se captura ninguna línea de auditoría
- _Verificación pytest:_ `test_delete_conversation_gate_miss_emits_no_audit_line`

---

### Requirement: compartir-conversacion-copia-verificando-acceso-del-destinatario-a-la-collection

`POST /projects/{project_id}/conversations/{conversation_id}/share` MUST autorizar con
`Action.READ` sobre la conversación propia del llamante, y MUST recibir un `recipient_user_id`.
Antes de crear la copia, el endpoint MUST verificar que `project_id` esté en el conjunto efectivo
de collections del destinatario (resuelto vía `identity-provisioning`); si no lo está, MUST
rechazar con 403 y **no insertar ninguna fila**. Esta comprobación es de autorización, no de forma:
la FK `(project_id, org_id)` se satisface con cualquier proyecto del org, así que sin ella compartir
sería una escalada de privilegio silenciosa (R11).

Al éxito: MUST crear una conversación nueva con `owner_user_id` = destinatario,
`shared_by_user_id` = dueño original, `title` verbatim, y todos los turnos existentes copiados
preservando `turn_index` (ver `compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal`
en `conversation-persistence`). MUST responder HTTP 201 con el `id` de la copia. El original MUST
NOT modificarse.

#### Scenario: compartir a un destinatario con acceso a la collection crea la copia

- **GIVEN** una conversación propia de A en `proj-1`, y B con grant efectivo sobre `proj-1`
- **WHEN** A comparte con B
- **THEN** HTTP 201, existe una copia con `owner_user_id = B`, `shared_by_user_id = A`
- **AND** la conversación original de A no cambió
- _Verificación pytest (integración):_ `test_share_conversation_with_recipient_having_project_access_creates_copy`

#### Scenario: compartir a un destinatario sin acceso a la collection es rechazado y no inserta nada

- **GIVEN** una conversación propia de A en `proj-1`, y B **sin** `proj-1` en su conjunto efectivo
- **WHEN** A intenta compartir con B
- **THEN** HTTP 403
- **AND** cero filas nuevas en `conversations` y `conversation_messages`
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_ `test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing`

#### Scenario: el destinatario puede continuar su copia sin afectar el original

- **GIVEN** una copia recién compartida a B
- **WHEN** B hace `POST /query` con el `conversation_id` de la copia
- **THEN** el turno nuevo se agrega a la copia de B
- **AND** la conversación original de A no gana ningún turno
- _Verificación pytest:_ `test_recipient_can_continue_shared_copy_without_affecting_original`

#### Scenario: compartir una conversación ajena responde 404, no 403

- **GIVEN** dos personas de la misma org, y una conversación del dueño B
- **WHEN** A intenta compartir el `conversation_id` de B
- **THEN** HTTP 404 (invisible bajo RLS, mismo criterio que
  `conversacion-invisible-por-rls-responde-404-no-403`)
- _Verificación pytest:_ `test_share_foreign_conversation_returns_404`

---

