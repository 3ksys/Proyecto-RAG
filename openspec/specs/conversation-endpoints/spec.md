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
>   es `owner_sub` por RLS. Se declara como desvío para la lente de review (ver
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

Las tres rutas de conversación MUST estar anidadas bajo `/projects/{project_id}`:

| Método y ruta | Auth |
|---|---|
| `GET /projects/{project_id}/conversations` | `Action.READ` |
| `GET /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |
| `PATCH /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` (Q1/D5) |

La razón es **mecánica, no estética**: `api/dependencies/rbac.py:49-90` (`_resolve_project_id`)
resuelve el `project_id` de path o body, y un `project_id` ausente produce un 403 explícito,
fail-closed, garantizado por el guardrail `test_no_protected_endpoint_allows_optional_project_id`.
Un `GET /conversations/{id}` sin body ni `project_id` en el path daría 403 sistemático salvo
construyendo maquinaria RBAC nueva que consulte la base antes de autorizar. Anidar reusa el
precedente ya probado `GET /projects/{project_id}/sources` y **no toca RBAC**.

El router MUST cablearse con `include_router` en `api/main.py`. El guardrail existente MUST seguir en
verde sin modificarse.

#### Scenario: las tres rutas están registradas bajo el prefijo de proyecto

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existen las tres rutas de conversación y todas empiezan con `/projects/{project_id}/`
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

La guarda MUST aplicarse a los cuatro handlers que leen o escriben conversaciones: las tres rutas de
conversación y `POST /query`. MUST responder 403 en `application/problem+json` y MUST NOT ejecutar
ningún SQL de negocio antes de rechazar. Así "una política que raje donde su hermana filtra" deja de
ser posible: el caso ruidoso nunca llega a la base.

#### Scenario: un sub vacío es rechazado con 403 antes de tocar la base

- **GIVEN** un JWT válido cuyo claim `sub` es la cadena vacía
- **WHEN** se invoca cada una de las cuatro rutas (las tres de conversación y `POST /query`)
- **THEN** la respuesta es HTTP 403 en formato `application/problem+json`
- **AND** no se ejecutó ningún statement de negocio contra PostgreSQL (verificado con un espía de
  statements: sólo pudo correr, como máximo, el arranque de la conexión)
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
conversaciones cuyo `owner_sub` es el `sub` del solicitante **y** cuyo `project_id` es el del path.
Dos proyectos ⇒ dos listas disjuntas para la misma persona. La respuesta MUST NOT incluir
conversaciones de otro dueño, ni siquiera dentro de la misma organización.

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
`owner_sub` y la impone la base con RLS, no el código de aplicación. Elegir `Action.WRITE` dejaría a
un `viewer` con conversaciones que no puede titular. Este requirement MUST leerse junto a D3
(`POST /query` conserva `Action.READ` aunque escriba) y MUST evaluarse como decisión por la lente de
review.

`title` MUST validarse: no vacío después de recortar espacios y con el mismo máximo de largo que el
título derivado; violarlo MUST responder 422 en `application/problem+json`. El renombrado MUST
actualizar `updated_at` por el trigger, sin que el escritor lo mencione.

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
conversaciones ajenas. MUST aplicarse a las tres rutas de conversación y al `conversation_id`
recibido por `POST /query`.

**Precisión para no contradecir el corpus vigente:** `api-endpoints`
(`proyecto-invisible-retorna-403`) unifica en **403** el caso del `project_id`, y eso **no cambia** —
ahí la frontera es la membresía en `claims.project_ids`, resuelta antes de tocar la base, y devolver
404 filtraría la existencia de proyectos de otra organización. Las dos reglas conviven porque
protegen recursos distintos: `project_id` fuera de los claims ⇒ 403; `conversation_id` invisible bajo
RLS ⇒ 404.

Un `conversation_id` que no existe y un `conversation_id` que existe pero es de otro dueño MUST ser
**indistinguibles** desde afuera.

#### Scenario: la conversación de otro dueño responde 404

- **GIVEN** dos personas de la misma organización, y una conversación del dueño B
- **WHEN** el dueño A hace `GET` y luego `PATCH` sobre ese `conversation_id`
- **THEN** las dos respuestas son HTTP 404 en formato `application/problem+json`
- **AND** el título de la conversación de B no cambió
- _Verificación pytest:_ `test_other_owner_conversation_returns_404_on_get_and_patch`

#### Scenario: inexistente y ajena son indistinguibles

- **GIVEN** un UUID que no corresponde a ninguna fila y el UUID de una conversación ajena
- **WHEN** se consultan los dos
- **THEN** las dos respuestas tienen el mismo status 404 y el mismo cuerpo problem+json salvo por
  campos no discriminantes
- _Verificación pytest:_ `test_nonexistent_and_foreign_conversation_are_indistinguishable`

#### Scenario: un project_id fuera de los claims sigue respondiendo 403

- **GIVEN** un JWT cuyo `project_ids` no incluye `proj-9`
- **WHEN** `GET /projects/proj-9/conversations`
- **THEN** HTTP 403 en formato `application/problem+json` (regla vigente de `api-endpoints`, sin
  cambio)
- _Verificación pytest:_ `test_conversation_route_with_foreign_project_id_returns_403`

---

### Requirement: esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id

Los esquemas de respuesta de `api/schemas/conversations.py` MUST NOT incluir `owner_sub` ni `org_id`
en ninguna de las tres rutas, por el mismo criterio que ya fija
`contrato-completo-post-query-json-schema` ("MUST NOT incluir campos privados como `org_id`") y por
la razón registrada en `proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion`:
`owner_sub` es el identificador de sujeto del IdP y no tiene ninguna necesidad de producto del lado
del cliente — la UI no filtra por dueño porque no puede ver lo ajeno.

#### Scenario: ninguna respuesta de conversación filtra identidad ni tenant

- **GIVEN** respuestas 200 de las tres rutas de conversación
- **WHEN** se inspeccionan los cuerpos JSON, incluidos los objetos anidados de turno
- **THEN** ninguna clave `owner_sub` ni `org_id` aparece en ningún nivel
- _Verificación pytest:_ `test_conversation_responses_omit_owner_sub_and_org_id`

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
- **WHEN** se invoca cada una de las tres rutas con éxito
- **THEN** en las tres, `set_tenant_guc` se llamó ANTES del primer método del adaptador
- _Verificación pytest:_ `test_conversation_handlers_set_guc_before_any_conversation_sql`

#### Scenario: el router de conversaciones está incluido en la app

- **GIVEN** `api/main.py` después de este cambio
- **WHEN** se inspecciona el esquema OpenAPI generado
- **THEN** las tres rutas de conversación están documentadas con sus respuestas 401/403/404/422
- _Verificación pytest:_ `test_conversation_router_is_included_and_documented_in_openapi`

#### Scenario: el org_id de la respuesta nunca proviene del cliente

- **GIVEN** una request que intenta forzar `org_id` por body o query string
- **WHEN** se invoca cualquiera de las tres rutas
- **THEN** el valor del cliente se ignora: el filtrado sigue usando el `org_id` de los claims y el
  resultado es idéntico al de la misma request sin ese parámetro
- _Verificación pytest:_ `test_conversation_handlers_ignore_client_supplied_org_id`
