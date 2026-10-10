# Spec: answer-feedback

> **Capacidad nueva.** No existe `openspec/specs/answer-feedback/spec.md`: este archivo es la spec
> completa. Origen: `proposal.md` §Scope "Feedback persistido" y `design.md` D6. Decisiones del
> usuario: Engram #3137 (voto cambiable y borrable, comentario sólo en `down`, `up` borra el
> comentario, copias sin votos, votar no reordena el sidebar) y #3141 (votar un turno fallido → 404,
> la UI no ofrece votos en turnos fallidos).
> **Reemplaza** la desviación D6 (`chat-query §answer-feedback-persists-in-memory-only-declared-deviation`,
> REMOVED en el delta de `chat-query` de este mismo cambio).
> **Columnas, GRANT y migración:** `conversation-persistence` (delta de este cambio). **Proyección del
> turno:** `conversation-endpoints` (delta de este cambio). **UI:** `support-agent-answer-experience`.
> **Modo testing:** Strict TDD; integración con testcontainers como rol `mobeats_app` (RLS real),
> `KB_REQUIRE_INTEGRATION=1`. Mutación obligatoria sobre el predicado de visibilidad, el filtro de
> turno fallido y el CHECK comentario-sólo-en-down.
>
> **Producido al archivar `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10): copia del delta
> `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/answer-feedback/spec.md`, que ya era una spec completa (`## Requirements`). Evidencia,
> espejo del ledger de review (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en
> `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram). Se quitó la marca "a crear" de los verificadores: los tests existen.

## Purpose

Que el voto de un usuario sobre una respuesta sobreviva a la recarga y quede disponible para
explotación posterior, sin abrir un camino nuevo por el que el usuario pueda leer o modificar algo que
hoy no puede.

## Requirements

### Requirement: semantica-del-voto-y-del-comentario

Cada turno MUST admitir a lo sumo un voto de su dueño: `up`, `down` o ninguno. Un comentario MUST
existir **sólo** junto a `down`, con largo entre 1 y 1000 caracteres. Las transiciones MUST ser:

| Pedido | Resultado persistido |
|---|---|
| `value: "up"` (con o sin comentario nulo) | `up`, comentario `NULL` — pasar a `up` **borra** un comentario previo |
| `value: "down"`, `comment` ausente o `null` | `down`, comentario `NULL` |
| `value: "down"`, `comment` de 1..1000 | `down` con ese comentario |
| `value: null` | sin voto y sin comentario |
| `comment` no nulo con `value` distinto de `"down"` | **422**, nada escrito |
| `comment` vacío o de más de 1000 caracteres, o `value` fuera de `up`/`down`/`null` | **422**, nada escrito |

La invariante comentario-sólo-en-`down` MUST sostenerla también la base (CHECK), no sólo la
validación del request.

#### Scenario: up después de down con comentario borra el comentario

- **GIVEN** un turno visible propio con `down` y comentario "faltó el paso 3"
- **WHEN** `PUT …/feedback` con `{value: "up"}`
- **THEN** HTTP 200 `{message_id, value: "up", comment: null}` y la fila tiene `feedback_comment IS NULL`
- _Verificación pytest (integración):_ `test_switching_to_up_clears_a_previous_down_comment`

#### Scenario: value null borra voto y comentario

- **GIVEN** un turno con `down` y comentario
- **WHEN** `PUT …/feedback` con `{value: null}`
- **THEN** HTTP 200 y la fila queda con voto y comentario nulos
- _Verificación pytest (integración):_ `test_null_value_clears_vote_and_comment`

#### Scenario: un comentario con up es 422 y no escribe

- **GIVEN** un turno sin voto
- **WHEN** `PUT …/feedback` con `{value: "up", comment: "x"}`, luego con `comment` de 1001 caracteres y `value: "down"`, luego con `value: "meh"`
- **THEN** las tres son 422 `application/problem+json` y la fila sigue sin voto
- _Verificación pytest (integración):_ `test_invalid_feedback_bodies_are_422_and_write_nothing`

#### Scenario: la base rechaza un comentario sin down aunque el request se saltee

- **GIVEN** una conexión como `mobeats_app` con el GUC del dueño
- **WHEN** se ejecuta `UPDATE … SET feedback_value = 'up', feedback_comment = 'x'` directo
- **THEN** falla por violación de CHECK
- _Verificación pytest (integración, mutación obligatoria del CHECK):_ `test_db_check_rejects_a_comment_without_down`

### Requirement: put-feedback-autoriza-por-propiedad-y-devuelve-el-estado-persistido

`PUT /conversations/{conversation_id}/messages/{message_id}/feedback` MUST autorizar con
`require_scope()` **sin permiso nombrado** (votar lo propio no es una capacidad), aplicar la guarda de
`sub` vacío y setear el GUC antes de cualquier SQL de negocio
(`conversation-endpoints §handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio`).
MUST responder 200 con exactamente `{message_id, value, comment}` reflejando lo persistido. Borrar es
`value: null`; MUST NOT existir un `DELETE` sobre esta ruta. La operación MUST ser idempotente: repetir
el mismo body deja la misma fila.

#### Scenario: votar down con comentario devuelve lo persistido

- **GIVEN** un turno visible propio con `answer` no nulo
- **WHEN** `PUT …/feedback` con `{value: "down", comment: "incompleta"}`
- **THEN** HTTP 200 con `{message_id: <mid>, value: "down", comment: "incompleta"}` y sin claves extra
- _Verificación pytest (integración):_ `test_put_feedback_down_with_comment_returns_the_persisted_state`

#### Scenario: un sujeto sin capacidades de contenido puede votar lo suyo

- **GIVEN** un Miembro con cero `permission_key` y un turno propio visible
- **WHEN** vota `up`
- **THEN** HTTP 200, nunca 403
- _Verificación pytest (integración):_ `test_a_subject_with_no_content_capability_can_vote_their_own_turn`

### Requirement: un-turno-no-votable-responde-404-indistinguible

El UPDATE MUST identificar la fila por `id` **y** `conversation_id`, y MUST exigir en el mismo
predicado que el turno sea **visible** para el lector con el predicado único de D8 contra
`profile.collection_ids` (`conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`)
y que tenga `answer IS NOT NULL`. Cero filas afectadas MUST responder **404** `application/problem+json`
con el mismo cuerpo, salvo campos no discriminantes, para: turno oculto por D8, turno de otro dueño
(RLS), turno inexistente, `message_id` que pertenece a otra conversación y turno fallido. En ninguno
MUST escribirse nada. Ninguna vía de feedback MUST devolver contenido de un turno.

#### Scenario: un turno oculto por D8 no acepta voto (fuga por feedback)

- **GIVEN** un turno propio que cita `Tecnología/C` y su dueño perdió `(Tecnología, C)`
- **WHEN** `PUT …/feedback` con `{value: "down", comment: "x"}`
- **THEN** HTTP 404 y la fila no cambió
- **AND** al devolverle el grant, el mismo PUT responde 200
- _Verificación pytest (integración, frontera de seguridad, mutación obligatoria del predicado de visibilidad):_ `test_feedback_on_a_d8_hidden_turn_is_404_and_writes_nothing`

#### Scenario: el turno de otro usuario es 404 por RLS

- **GIVEN** un turno visible de la conversación del dueño B
- **WHEN** el dueño A hace `PUT` con los ids de B
- **THEN** HTTP 404 y el voto de B no cambió
- _Verificación pytest (integración, como rol `mobeats_app`):_ `test_feedback_on_another_users_message_is_404_via_rls`

#### Scenario: un turno fallido no acepta voto

- **GIVEN** un turno propio con `answer = NULL`
- **WHEN** `PUT …/feedback` con `{value: "up"}`
- **THEN** HTTP 404
- _Verificación pytest (integración, mutación obligatoria de `answer IS NOT NULL`):_ `test_feedback_on_a_failed_turn_is_404`

#### Scenario: un message_id de otra conversación propia es 404

- **GIVEN** dos conversaciones propias C1 y C2 y un turno de C2
- **WHEN** `PUT /conversations/C1/messages/<turno de C2>/feedback`
- **THEN** HTTP 404 y el turno de C2 no cambió
- _Verificación pytest (integración):_ `test_feedback_with_a_message_of_another_conversation_is_404`

#### Scenario: oculto, ajeno, inexistente y fallido son indistinguibles

- **GIVEN** los cuatro casos anteriores y un UUID inexistente
- **WHEN** se comparan las respuestas
- **THEN** mismo status y mismo cuerpo salvo campos no discriminantes
- _Verificación pytest (integración):_ `test_unvotable_turn_cases_are_indistinguishable_404s`

### Requirement: votar-no-reordena-el-historial

Escribir o borrar un voto MUST NOT modificar `conversations.updated_at`: votar no es actividad de la
conversación y MUST NOT moverla en el sidebar.

#### Scenario: updated_at queda intacto tras votar

- **GIVEN** una conversación con `updated_at` registrado
- **WHEN** se vota, se cambia el voto y se borra
- **THEN** `updated_at` es el mismo y `GET /conversations` conserva el orden
- _Verificación pytest (integración):_ `test_voting_does_not_touch_conversation_updated_at`

### Requirement: el-voto-persiste-y-se-relee-con-el-turno

El voto MUST leerse en el detalle de la conversación del mismo dueño
(`conversation-endpoints §el-turno-visible-expone-su-feedback`), así que sobrevive a una recarga.

#### Scenario: el voto sobrevive a releer la conversación

- **GIVEN** un turno votado `down` con comentario
- **WHEN** el dueño lee `GET /conversations/{id}`
- **THEN** ese turno trae `feedback: {value: "down", comment: <texto>}`
- _Verificación pytest (integración):_ `test_feedback_is_read_back_in_the_conversation_detail`

### Requirement: una-copia-compartida-nace-sin-votos

La copia que crea `POST /conversations/{id}/share` MUST NOT copiar `feedback_value`,
`feedback_comment` ni `feedback_updated_at`: el voto es del dueño original y la copia nace sin votos.
El receptor MAY votar su copia; ese voto MUST NOT afectar al original.

#### Scenario: la copia no trae votos y votarla no toca el original

- **GIVEN** una conversación con un turno votado `down` con comentario
- **WHEN** se comparte y el receptor lee su copia, y luego vota `up` en ella
- **THEN** el turno copiado trae `feedback: null` antes del voto
- **AND** el turno original sigue en `down` con su comentario
- _Verificación pytest (integración):_ `test_shared_copy_starts_without_votes_and_is_independent`
