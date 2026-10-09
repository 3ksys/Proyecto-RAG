# Delta for conversation-persistence

Base: `openspec/specs/conversation-persistence/spec.md`. Fuente: `design.md` D6 (migración de
feedback, `REVOKE UPDATE` de tabla + `GRANT UPDATE` por columna, copia sin votos, downgrade con
pérdida declarada). Base Alembic: `a6b7c8d9e0f1`. Semántica del voto y endpoint: `answer-feedback`
(capacidad nueva de este cambio).

**Por qué el GRANT por columna.** Hoy ningún código runtime actualiza `conversation_messages`
(grepeado en design). Con el feedback aparece el primer `UPDATE` sobre la tabla hija; con `UPDATE` de
tabla, un bug en ese camino podría reescribir `answer` o `source_collection_ids`, y reescribir la
procedencia es un bypass de D8. Con el privilegio acotado a las tres columnas de feedback, ese bug es
un error de permiso y no un dato corrompido.

## MODIFIED Requirements

### Requirement: dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion

La migración de S1 MUST renombrar `conversations.owner_sub` a `owner_user_id` y las dos políticas
MUST comparar contra `app.current_user_id` en vez de `app.current_user_sub`, con el mismo `NULLIF`.
`conversation_messages` MUST llevar `owner_user_id text NOT NULL` desnormalizado.
`conversations` MUST llevar `CHECK (owner_user_id <> '')`.

La cláusula del índice se retira de este requirement y pasa a
`indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal`, porque la clave del
índice dejó de ser una consecuencia de esta migración: la fija el modelo de historial del MVP1.

El privilegio de `mobeats_app` sobre `conversations` MUST ser `SELECT`, `INSERT`, `UPDATE` y `DELETE`
de tabla. Sobre `conversation_messages` MUST ser `SELECT`, `INSERT` y `DELETE` de tabla, **sin**
`UPDATE` de tabla, más `UPDATE` **sólo** sobre las columnas `feedback_value`, `feedback_comment` y
`feedback_updated_at` (`§las-columnas-de-feedback-son-lo-unico-actualizable-del-turno`).

(Previously, `streaming-e-hilo-de-conversacion`: `mobeats_app` tenía `UPDATE` de tabla sobre las dos
tablas, y el escenario del grant exigía los cuatro privilegios en las dos.)
(Previously: el requirement cerraba exigiendo el índice
`(org_id, owner_user_id, project_id, updated_at DESC)`. Esa tupla es falsa desde la migración
`a4b5c6d7e8f9`.)

#### Scenario: RLS habilitada y forzada en las dos tablas

- **GIVEN** un PostgreSQL con la migración de S1 aplicada
- **WHEN** se consulta `pg_class` por `conversations` y `conversation_messages`
- **THEN** las dos tienen `relrowsecurity` y `relforcerowsecurity` en `true`
- _Verificación pytest:_ `test_rls_enabled_and_forced_on_conversation_tables` — test EXISTENTE, sin cambios

#### Scenario: las dos políticas nombran los dos GUC con NULLIF, con el nombre renombrado

- **GIVEN** las definiciones de política en `pg_policies` para las dos tablas
- **WHEN** se inspecciona `qual` y `with_check`
- **THEN** las cuatro expresiones referencian `app.current_org_id` y `app.current_user_id`
  (no `app.current_user_sub`), cada una envuelta en `NULLIF(..., '')`
- _Verificación pytest:_ `test_conversation_policies_reference_both_gucs_with_nullif` — test EXISTENTE, sin cambios

#### Scenario: la política de la tabla hija incluye el término owner_user_id

- **GIVEN** la política de `conversation_messages` en `pg_policies`
- **WHEN** se inspeccionan `qual` y `with_check`
- **THEN** las dos contienen el término sobre `owner_user_id`
- _Verificación pytest:_ `test_conversation_messages_policy_includes_owner_user_id_term` — test EXISTENTE, sin cambios

#### Scenario: el grant de las dos tablas, con UPDATE acotado a columnas en la hija

- **GIVEN** las migraciones aplicadas hasta head
- **WHEN** se consulta `has_table_privilege('mobeats_app', <tabla>, <privilegio>)` para `SELECT`,
  `INSERT`, `UPDATE`, `DELETE`, y `has_column_privilege('mobeats_app', 'conversation_messages', <columna>, 'UPDATE')`
- **THEN** los cuatro son `true` en `conversations`
- **AND** en `conversation_messages` `SELECT`, `INSERT` y `DELETE` son `true` y `UPDATE` de tabla es `false`
- **AND** `UPDATE` de columna es `true` exactamente para `feedback_value`, `feedback_comment` y `feedback_updated_at`, y `false` para `answer`, `question`, `sources`, `source_collection_ids`, `turn_index` y `owner_user_id`
- _Verificación pytest (integración):_ `test_conversation_select_insert_update_are_granted` — test EXISTENTE, **cuerpo modificado** (el `UPDATE` de la hija pasa a ser por columna)

## ADDED Requirements

### Requirement: las-columnas-de-feedback-son-lo-unico-actualizable-del-turno

Una migración con `down_revision = "a6b7c8d9e0f1"` MUST agregar a `conversation_messages`:

- `feedback_value text NULL` con `CHECK (feedback_value IN ('up', 'down'))`
- `feedback_comment text NULL` con `CHECK (char_length(feedback_comment) BETWEEN 1 AND 1000)`
- `CHECK (feedback_comment IS NULL OR feedback_value = 'down')`
- `feedback_updated_at timestamptz NULL`

y MUST ejecutar `REVOKE UPDATE ON conversation_messages FROM mobeats_app` seguido de
`GRANT UPDATE (feedback_value, feedback_comment, feedback_updated_at) ON conversation_messages TO mobeats_app`.
MUST NOT crear ni alterar ninguna política RLS (la política `FOR ALL` de dos ejes ya cubre el
`UPDATE`), ni tocar ninguna otra tabla, FK o índice. Los turnos existentes MUST quedar con las tres
columnas en `NULL` (sin voto).

El adaptador MUST exponer la escritura del voto como un método del puerto que corre dentro de la
transacción ajena (`§puerto-de-conversacion-corre-dentro-de-transaccion-ajena`) y cuyo `UPDATE` lleva
en el mismo `WHERE` la identidad (`id`, `conversation_id`), el predicado de visibilidad D8 contra el
conjunto legible recibido y `answer IS NOT NULL`, devolviendo si afectó una fila
(`answer-feedback §un-turno-no-votable-responde-404-indistinguible`). MUST NOT ejecutar un `UPDATE`
sobre `conversations`.

#### Scenario: el rol de la app no puede reescribir la respuesta ni la procedencia de un turno

- **GIVEN** una conexión como `mobeats_app` con el GUC del dueño y un turno propio
- **WHEN** ejecuta `UPDATE conversation_messages SET answer = 'x' WHERE id = :id`, y luego lo mismo con `source_collection_ids = '{}'`
- **THEN** las dos fallan con permiso denegado (`42501`) y la fila no cambió
- **AND** control positivo: `UPDATE … SET feedback_value = 'up' WHERE id = :id` afecta 1 fila
- _Verificación pytest (integración, como rol `mobeats_app`, mutación obligatoria del GRANT por columna):_ `test_app_role_cannot_update_answer_or_provenance_only_feedback_columns` — **a crear**

#### Scenario: las columnas nacen nulas y con sus CHECK

- **GIVEN** la migración aplicada sobre una base con turnos previos
- **WHEN** se leen los turnos y se inspecciona `pg_constraint`
- **THEN** los tres campos son `NULL` en todos los turnos previos, y existen los tres CHECK descriptos
- _Verificación pytest (integración):_ `test_feedback_migration_adds_nullable_columns_with_checks` — **a crear**

#### Scenario: el UPDATE de feedback lleva identidad, visibilidad y respuesta no nula en un solo WHERE

- **GIVEN** el texto SQL del método de escritura del voto
- **WHEN** se inspecciona
- **THEN** su `WHERE` nombra `id`, `conversation_id`, el predicado de visibilidad compartido y `answer IS NOT NULL`, y el statement no toca `conversations`
- _Verificación pytest (unit):_ `test_set_feedback_sql_carries_identity_visibility_and_non_null_answer` — **a crear**

#### Scenario: el adaptador de feedback no commitea ni setea el GUC

- **GIVEN** el adaptador sobre una conexión espiada
- **WHEN** se ejecuta el método de escritura del voto
- **THEN** no hay `commit`, `rollback` ni `set_config`
- _Verificación pytest:_ `test_conversation_repository_never_commits_or_rollbacks` y `test_conversation_repository_does_not_set_tenant_guc` — tests EXISTENTES, **cobertura ampliada** al método nuevo

### Requirement: la-proyeccion-de-detalle-del-turno-incluye-el-feedback

La proyección de detalle de un turno **visible** MUST incluir `feedback`: `{value, comment}` cuando
hay voto, `None` cuando no lo hay. La de un turno **oculto** MUST traer `feedback = None`, anulado en
la propia consulta SQL junto con el resto del contenido. `feedback_updated_at` MUST NOT exponerse.

#### Scenario: un turno oculto no expone su voto

- **GIVEN** un turno votado `down` con comentario cuya procedencia el lector ya no puede leer
- **WHEN** se lee la proyección de detalle
- **THEN** el turno es un marcador oculto con `feedback is None`, y el comentario no aparece en ninguna columna devuelta por la consulta
- _Verificación pytest (integración):_ `test_hidden_turn_projection_nulls_feedback_in_sql` — **a crear**

### Requirement: la-copia-al-compartir-no-arrastra-votos

El `INSERT … SELECT` que copia los turnos al compartir MUST listar sus columnas explícitamente y MUST
NOT incluir `feedback_value`, `feedback_comment` ni `feedback_updated_at`: la copia nace sin votos.
Las demás garantías de la copia (`turn_index` verbatim, procedencia verbatim, `answer` nulo copiado
como nulo) no cambian.

#### Scenario: la copia nace con las columnas de feedback nulas

- **GIVEN** una conversación con un turno votado `down` con comentario
- **WHEN** se comparte
- **THEN** el turno copiado tiene las tres columnas de feedback en `NULL`, y el original las conserva
- _Verificación pytest (integración):_ `test_shared_copy_insert_does_not_copy_feedback_columns` — **a crear**

### Requirement: el-downgrade-de-la-migracion-de-feedback-pierde-los-votos-y-restaura-el-grant

`downgrade()` de la migración de feedback MUST eliminar las tres columnas y sus CHECK y MUST
restaurar `GRANT UPDATE ON conversation_messages TO mobeats_app` de tabla, dejando el privilegio
como estaba en `a6b7c8d9e0f1`. **Pérdida declarada:** los votos y comentarios se pierden; MUST NOT
volcarse a otro lado. La reversibilidad MUST verificarse bajando a la revisión **explícita**
`a6b7c8d9e0f1` —nunca `-1`— y volviendo a `head`.

#### Scenario: downgrade explícito borra los votos y restaura el UPDATE de tabla

- **GIVEN** la migración aplicada y un turno votado
- **WHEN** `alembic downgrade a6b7c8d9e0f1` y luego `alembic upgrade head`
- **THEN** tras el downgrade las columnas no existen y `has_table_privilege('mobeats_app', 'conversation_messages', 'UPDATE')` es `true`
- **AND** tras volver a head las columnas existen, el turno no tiene voto y el `UPDATE` vuelve a ser sólo por columna
- _Verificación pytest (integración):_ `test_feedback_migration_downgrade_loses_votes_and_restores_the_table_grant` — **a crear**
