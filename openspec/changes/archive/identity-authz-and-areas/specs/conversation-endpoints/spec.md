# Delta for conversation-endpoints

> Trazabilidad: `design.md` D10, §7 S3b, R11. `bare-chat-resumes-latest-conversation`
> (`chat-query`) se verificó y no se toca: depende de `GET /projects/{project_id}/conversations`,
> sin cambios de contrato en este archivo.

> **Corrección heredada de la fase de spec (tarea 0.1).** El rename global
> `owner_sub → owner_user_id` / `app.current_user_sub → app.current_user_id` (D9, S1) atraviesa
> seis requirements existentes por nombre literal de columna/test, igual que en
> `conversation-persistence`. Se copia el bloque completo de cada uno, renombrado, sin cambiar
> ningún escenario ni semántica — es terminología, no comportamiento nuevo. El requirement
> `esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id` también cambia de **nombre** a
> `esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id` porque el slug nombraba la columna
> vieja.

## MODIFIED Requirements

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
- _Verificación pytest:_ `test_owner_scoped_conversation_handlers_all_authorize_with_action_read`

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

## ADDED Requirements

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
