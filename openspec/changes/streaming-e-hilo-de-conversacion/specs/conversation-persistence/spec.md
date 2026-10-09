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

**RISK-001 (review de este cambio): la procedencia de una repregunta es una unión.** Los
requirements MODIFIED `proyecciones-frozen-...` y `cada-turno-persiste-...` cambian juntos: la
procedencia suma la del historial del prompt, y para eso `list_history` devuelve la procedencia de
cada turno — la única proyección que la lleva.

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

### Requirement: proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion

Las lecturas del puerto MUST devolver **dataclasses frozen angostas de proyección**, nunca la
entidad. Aplicado a una conversación, la proyección de listado MUST exponer exactamente `id`,
`title`, `updated_at`, `message_count`, `project_id` —el agrupador personal, **nullable**—,
`scope_kind`, `scope_entries` —la tupla de entradas de la selección, vacía en General, cada una con
`area_id`, `area_name` y `sensitivities` (nulo = área completa), en el orden de `position`— y
`access_state`. MUST NOT exponer `owner_user_id` (el identificador de usuario de la KB; publicarlo en
un listado no tiene necesidad de producto), `org_id`, ni `question`/`answer`, ni ningún identificador
de colección. La proyección de detalle MUST exponer el turno —o su marcador oculto— y MUST NOT
exponer `owner_user_id`, `org_id` ni `source_collection_ids` tampoco.

**Una excepción declarada: `ConversationHistoryTurn`** (`list_history`, streaming-e-hilo-de-conversacion).
Es la única proyección que MUST llevar `source_collection_ids`: la procedencia de una repregunta es la
unión de sus citas y la de cada turno del historial que entró a su prompt
(`§cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`), y esa unión necesita la procedencia
de cada turno leído. Es una lectura **sólo de servidor**: alimenta el armado del prompt y la unión,
MUST NOT llegar a ninguna respuesta ni a ningún prompt, y ningún módulo de `api/` MUST nombrarla. La
excepción se fija en el test en vez de ser un agujero en la guarda: todas las demás proyecciones
siguen sin poder declarar el campo.

**Por qué el eje de alcance entra, y por qué cada `area_name` se resuelve en la LECTURA.** El
historial del sidebar y el detalle de proyecto muestran el alcance de **cada fila** (Figma
`2395:20846`, P7), y la proyección es lo único con qué construirlo. Las entradas salen de
`conversation_scope_entries` (`§la-seleccion-se-persiste-con-integridad-referencial-al-area`) y cada
`area_name` es el `name` del área referenciada, resuelto **en la misma sentencia del listado**: MUST
NOT costar una consulta por fila (T6, `design.md` D9). `access_state` sale de la misma sentencia.

**Resolver el nombre en la lectura NO es denormalizar.** Denormalizar sería *persistir* el nombre en
la fila de la conversación, y eso sí dejaría nombres rancios tras un rename. Un join se evalúa en cada
lectura: renombrar un área se ve en el fetch siguiente, sin backfill ni invalidación. La alternativa
—que el cliente resuelva el nombre contra un catálogo— **no es construible**: el único catálogo de
Áreas es `GET /areas`, que `api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas`
gatea contra `asignar_area_subarea_nivel` (permiso de Admin) con la razón escrita —*"la lista de
Áreas y Sub-áreas de una organización es su organigrama"*—, y el sidebar lo usa **todo** usuario.

**Una conversación General MUST seguir apareciendo en el listado, y esto es normativo.** No nombra
ningún área, así que una lectura que exija al menos una entrada —el equivalente del `INNER JOIN` que
se prohibió sobre el eje viejo— la **haría desaparecer del historial**: la fila no se rompe ni avisa,
simplemente no viaja. Es omisión silenciosa —la misma clase de defecto que el techo de `limit` con
filtrado en cliente— y el escenario de abajo la cierra.

**Por qué `project_id` entra y `owner_user_id` sigue afuera — el criterio es el mismo, no una
excepción.** Lo que la exclusión protege es identidad ajena y transcripción, no "campos de más". El
`project_id` de una fila del listado es **del propio solicitante**: la RLS de propietario ya garantiza
que toda fila devuelta es suya, y un proyecto personal no es compartible
(`personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible`), así que el valor no
puede referirse a nada que el llamante no posea. Ningún identificador de colección entra: la columna
`collection_id` se retiró y los ids de colección no viajan al cliente (D7).

**Sin este campo, UC-P3 no es construible, y hay un escenario de este mismo cambio que ya lo asume.**
`conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` afirma,
en su escenario de desagrupar, que la conversación *"aparece en `GET /conversations`, el historial
general de su dueño, **con `project_id` nulo**"*. Ese `THEN` es hoy inverificable: la proyección no
transporta el campo que la aserción lee. Es la clase de defecto que este repo ya registró con el
orden `created_at DESC` —un dato que el cliente no puede reconstruir porque no viaja— y cerrarla acá
es lo que evita el MUST colgado.
(Previamente: la proyección de listado exponía exactamente ocho campos —`id`, `title`, `updated_at`,
`message_count`, `project_id`, `scope_kind`, `area_id`, `area_name`—, con un único área resuelto por
un `LEFT JOIN` normativo contra `areas`, y citaba `§las-conversaciones-declaran-su-scope-con-la-forma-atada`,
requirement que no existe en ningún spec. Antes eran cinco campos, sin eje de scope; antes cuatro,
sin agrupador; y antes la columna excluida se llamaba `owner_sub`.)

#### Scenario: la proyección de listado expone exactamente sus campos

- **GIVEN** la dataclass de proyección de listado del puerto
- **WHEN** se enumeran sus campos
- **THEN** el conjunto es exactamente
  `{id, title, updated_at, message_count, project_id, scope_kind, scope_entries, access_state}`
- **AND** no incluye `collection_id`, `area_id` ni `area_name` como campos escalares de la fila
- _Verificación pytest:_ `test_conversation_list_item_exposes_exactly_the_projection_fields` —
  **reapuntado** desde `test_conversation_list_item_exposes_exactly_the_eight_projection_fields`

#### Scenario: una conversación General aparece en el listado, sin entradas

Control de la omisión silenciosa: es el único escenario que una lectura que exija entradas **no**
puede pasar, y su modo de falla es que la fila no aparezca — no que aparezca mal.

- **GIVEN** dos conversaciones del mismo dueño, una con `[Tecnología:toda]` y otra General
- **WHEN** se lee el listado del puerto
- **THEN** vienen **las dos** filas
- **AND** la primera trae una entrada con `area_id` poblado, `sensitivities` nulo y el `area_name`
  real del área
- **AND** la General trae `scope_kind == 'general'` y ninguna entrada
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_list_projection_keeps_general_conversations_with_no_entries` — **reapuntado** desde
  `test_list_projection_keeps_general_conversations_with_a_null_area_name`

#### Scenario: renombrar un área se ve en la lectura siguiente, sin backfill

Control positivo de que el nombre se resuelve en la lectura y no está persistido: una implementación
que copie el nombre al crear la conversación pasa el escenario de arriba idéntico.

- **GIVEN** una conversación con `[Tecnología:toda, Marketing:{C}]`
- **WHEN** se renombra `Tecnología` a `Tecnología y Datos` y se vuelve a leer el listado
- **THEN** la primera entrada trae `area_name == 'Tecnología y Datos'` y la segunda sigue con `Marketing`
- **AND** no se ejecutó ninguna escritura sobre `conversations` ni sobre sus entradas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_list_projection_area_name_follows_the_area_rename_without_backfill` — **a crear**

#### Scenario: el listado resuelve nombres y estado sin una consulta por fila

- **GIVEN** veinte conversaciones del mismo dueño con selecciones de hasta tres entradas
- **WHEN** se lee el listado del puerto con un registrador de sentencias
- **THEN** se ejecuta una sola sentencia de listado, sin importar la cantidad de filas ni de entradas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_list_projection_resolves_entry_names_and_access_state_in_one_statement`

#### Scenario: project_id es nullable y refleja la fila, no un default

Control positivo del anterior: un campo declarado pero siempre nulo —o siempre poblado— pasa la
enumeración de campos exactamente igual que la implementación correcta.

- **GIVEN** una conversación agrupada en un proyecto personal y otra sin agrupar, ambas del mismo dueño
- **WHEN** se leen las dos proyecciones de listado
- **THEN** la agrupada trae el `project_id` de su proyecto y la otra lo trae en `None`
- _Verificación pytest:_ `test_list_projection_project_id_is_null_when_ungrouped_and_set_when_grouped`

#### Scenario: ninguna proyección expone owner_user_id ni org_id

- **GIVEN** todas las dataclasses de proyección del puerto de conversación
- **WHEN** se enumeran sus campos
- **THEN** ninguna declara `owner_user_id` ni `org_id`, y ninguna salvo `ConversationHistoryTurn` declara `source_collection_ids`
- **AND** ningún archivo de `mobeats_kb/api/` nombra `ConversationHistoryTurn`
- _Verificación pytest:_ `test_conversation_projections_never_expose_owner_user_id_or_org_id`

#### Scenario: las proyecciones son inmutables

- **GIVEN** una instancia de cada dataclass de proyección
- **WHEN** se intenta reasignar un campo
- **THEN** lanza `dataclasses.FrozenInstanceError`
- _Verificación pytest:_ `test_conversation_projections_are_frozen`

### Requirement: cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas

Todo turno escrito después de este cambio MUST persistir, en la misma transacción que el turno,
`conversation_messages.source_collection_ids`: el conjunto ordenado y sin repetidos de las
colecciones de las que provienen los chunks que cita en `sources`, **unido** —en una repregunta— a
la procedencia de cada turno del historial que llegó al prompt del generador
(`query-answering §el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos`; sólo los turnos que
efectivamente entraron, después del filtro D8, del límite y de omitir las respuestas vacías). El
modelo puede reformular una respuesta previa: un turno que sólo registrara sus propias citas podría
guardar contenido de la colección X bajo `{Y}` o bajo `'{}'`, y sobreviviría a la revocación de X y a
una copia compartida a quien no lee X. Como cada turno del historial era visible para el lector, la
unión nunca excede su conjunto legible. Una repregunta **sin citas pero con historial** MUST
persistir la procedencia del historial, nunca `'{}'`. Un turno sin citas y sin historial —una
primera pregunta sin contexto, el rechazo agregado (estático, no usa historial) y el turno fallido
(sin respuesta)— MUST persistir `'{}'`. Si algún chunk citado llega sin
`collection_id`, el turno MUST persistir el **conjunto autorizado entero** de esa pregunta: un
superconjunto seguro, porque el chunk salió necesariamente de ahí. La semántica de lectura es la de
`conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`:
`'{}'` visible siempre, `NULL` oculto siempre, no vacío visible sii contenido en el conjunto legible.

La procedencia MUST vivir sólo en el servidor: MUST NOT exponerse en ninguna respuesta de la API
(`QueryResponse`, el turno del detalle) ni en ningún atributo de span (D7), y MUST NOT agregarse a
`sources`, que viaja al cliente. MUST NOT participar del predicado de identidad de ningún borrado
(`§el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene`). No lleva FK: una colección
borrada deja un id que ningún perfil contiene, y el turno queda oculto.

#### Scenario: un turno nuevo registra las colecciones de sus citas

- **GIVEN** un `POST /query` cuya respuesta cita chunks de `Tecnología/P` y `Marketing/C`
- **WHEN** se lee `source_collection_ids` del turno por SQL
- **THEN** es exactamente el par de ids de esas dos colecciones, ordenado y sin repetidos
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_new_turn_records_the_collections_of_its_citations`

#### Scenario: un turno sin citas registra una procedencia vacía, no NULL

- **GIVEN** un `POST /query` sin contexto (`sources` vacío)
- **WHEN** se lee `source_collection_ids` del turno
- **THEN** es `'{}'`, no `NULL`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_turn_without_citations_records_an_empty_provenance`

#### Scenario: un chunk citado sin colección hace persistir el conjunto autorizado

- **GIVEN** una pregunta autorizada sobre `{Tecnología/P, Tecnología/C}` cuyo único chunk citado
  llega con `collection_id` vacío
- **WHEN** se persiste el turno
- **THEN** `source_collection_ids` es el par de ids de `Tecnología/P` y `Tecnología/C`
- _Verificación pytest (unit, router o use case — cubierta también por mutación):_
  `test_a_cited_chunk_without_collection_persists_the_whole_authorized_set`

#### Scenario: la procedencia no viaja en ninguna respuesta

- **GIVEN** un turno con procedencia `{Tecnología/C}`
- **WHEN** se inspeccionan la respuesta de `POST /query` y el detalle de la conversación
- **THEN** ninguna contiene el id de la colección `Tecnología/C`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_turn_provenance_never_appears_in_an_api_response`

#### Scenario: una repregunta registra sus citas unidas a la procedencia de su historial

- **GIVEN** una repregunta cuyos fragmentos vienen de `C` y un turno de historial con procedencia `{P}`
- **WHEN** se calcula la procedencia que se escribe en T2
- **THEN** es `{P, C}`; con cero fragmentos y el mismo historial es `{P}`, nunca `'{}'`; una primera pregunta registra sólo sus citas
- _Verificación pytest (unit, por el grafo real):_ `test_a_follow_up_stores_its_citations_and_the_provenance_of_its_history`,
  `test_a_follow_up_without_citations_stores_the_provenance_of_its_history`,
  `test_a_first_question_stores_only_the_provenance_of_its_citations`

#### Scenario: revocar la colección del historial oculta la repregunta, también en la copia compartida

- **GIVEN** un turno 1 que cita sólo `Tecnología/C` (X) y una repregunta que recupera sólo `Marketing/C` (Y), de un lector con X e Y
- **WHEN** se lee la procedencia de la repregunta, y después el lector pierde X
- **THEN** la repregunta tiene `{X, Y}`; el detalle la muestra oculta; `list_history` con `readable = {Y}` no devuelve ningún turno del hilo
- **AND** compartida a un receptor que sólo lee Y, la copia muestra los dos turnos ocultos
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_follow_up_inherits_the_provenance_of_its_history_end_to_end`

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
