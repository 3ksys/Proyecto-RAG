# Delta for conversation-persistence

Base: `openspec/specs/conversation-persistence/spec.md`. Cambio: `consulta-multi-area-coleccion`
(carril Grande: migración). Notación de alcance: `query-scope-selection` (encabezado). El esquema lo
fija `design.md` (D5, D6, D7) y este delta lo usa por nombre: tabla hija `conversation_scope_entries`,
columna `conversation_messages.source_collection_ids uuid[] NULL`, y `conversations.scope_kind`
`CHECK IN ('general','selection')`.

- **ADDED** `la-seleccion-se-persiste-con-integridad-referencial-al-area`,
  `cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`,
  `la-copia-preserva-la-procedencia-de-cada-turno`,
  `la-migracion-conserva-el-significado-de-cada-conversacion-legacy`,
  `el-downgrade-se-niega-ante-alcances-no-representables`.
- **MODIFIED** `proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion` (la proyección
  transporta `scope_entries` y `access_state`; además se reapunta una cita colgada preexistente:
  `§las-conversaciones-declaran-su-scope-con-la-forma-atada` no existe en ningún spec),
  `el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene` ("a lo sumo UNA colección" deja
  de ser cierto), `conversations-admite-conversacion-sin-coleccion-y-agrupador-personal-opcional`
  (`conversations.collection_id` y `conversations.area_id` se retiran).

## ADDED Requirements

### Requirement: la-seleccion-se-persiste-con-integridad-referencial-al-area

El alcance de una conversación MUST persistirse en `conversation_scope_entries`, **una fila por
área** de la selección, con `position` (orden enviado, desde 0), `area_id` y `sensitivities text[]`
(`NULL` = área completa, dinámica; si no, entre 1 y 3 de los literales `publico_interno`,
`restringido`, `confidencial`):

- una conversación General MUST tener **cero** entradas; una de selección MUST tener **una o más**.
  Los dos únicos escritores —`POST /query` y la copia al compartir— MUST NOT dejar una General con
  entradas ni una selección sin entradas; un lector que encuentre una selección sin entradas MUST
  fallar cerrado (`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`);
- `PRIMARY KEY (conversation_id, area_id)`: una misma área MUST NOT figurar dos veces;
  `UNIQUE (conversation_id, position)`;
- FK compuesta `(conversation_id, org_id, owner_user_id) → conversations` y FK compuesta
  `conversation_scope_entries_area_id_org_id_fkey (area_id, org_id) → areas`, de modo que la base
  rechace borrar un área que alguna selección nombra
  (`api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`, eje `conversaciones`);
- un `CHECK` de forma sobre `sensitivities`; los repetidos dentro del arreglo los impide el dominio,
  que es el único escritor;
- RLS habilitada y forzada con la política de propietario de dos ejes (`rls-multitenancy
  §rls-en-las-tablas-nuevas-de-la-seleccion-de-consulta`);
- las entradas son **inmutables** (P5): el rol de app MUST tener `SELECT`, `INSERT` y `DELETE` y MUST
  NOT tener `UPDATE` sobre la tabla;
- borrar la conversación MUST borrar sus entradas con un `DELETE` explícito en la misma transacción;
  la FK hacia `conversations` es `NO ACTION`, nunca `ON DELETE CASCADE`
  (`conversation-endpoints §compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo`);
- ninguna entrada MUST guardar un identificador de colección (D7).

#### Scenario: una selección persiste sus entradas en orden

- **GIVEN** un `POST /query` sin `conversation_id` con `[Marketing:{C}, Tecnología:toda]`
- **WHEN** se leen las entradas persistidas por SQL
- **THEN** son exactamente dos: `position 0` `Marketing` con `{confidencial}` y `position 1`
  `Tecnología` con `sensitivities IS NULL`
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_selection_persists_its_entries_in_order`

#### Scenario: la base rechaza la misma área dos veces y un arreglo vacío o desconocido

- **GIVEN** una conversación de selección existente
- **WHEN** se inserta por SQL una segunda entrada para un área que ya tiene, luego una con
  `sensitivities = '{}'`, y luego una con `'{secreto}'`
- **THEN** los tres `INSERT` fallan por restricción de integridad
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_selection_entries_reject_a_repeated_area_and_an_illegal_sensitivity_array`

#### Scenario: el rol de app no puede modificar una entrada

- **GIVEN** una conversación con una entrada, y una sesión como `mobeats_app` con los GUC del dueño
- **WHEN** se ejecuta un `UPDATE` sobre esa entrada
- **THEN** falla por falta de privilegio, y la entrada no cambió
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`; mata al mutante que
  agrega `UPDATE` al GRANT):_ `test_the_app_role_cannot_update_a_scope_entry`

#### Scenario: la FK compuesta impide borrar un área nombrada por una selección

- **GIVEN** una conversación con `[Tecnología:{C}]` de cualquier dueño
- **WHEN** se intenta borrar el área `Tecnología` directamente por SQL
- **THEN** el borrado falla por violación de `conversation_scope_entries_area_id_org_id_fkey` y el
  área sigue existiendo
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_selection_entry_blocks_the_deletion_of_its_area_by_foreign_key`

#### Scenario: borrar la conversación borra sus entradas

- **GIVEN** una conversación con dos entradas
- **WHEN** su dueño la borra con `DELETE /conversations/{id}`
- **THEN** HTTP 204, y después de la transacción no queda ninguna entrada de esa conversación
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_deleting_a_conversation_deletes_its_selection_entries`

---

### Requirement: cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas

Todo turno escrito después de este cambio MUST persistir, en la misma transacción que el turno,
`conversation_messages.source_collection_ids`: el conjunto ordenado y sin repetidos de las
colecciones de las que provienen los chunks que cita en `sources`. Un turno sin citas —incluidos el
rechazo agregado y el turno fallido— MUST persistir `'{}'`. Si algún chunk citado llega sin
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

---

### Requirement: la-copia-preserva-la-procedencia-de-cada-turno

La copia que crea `POST /conversations/{id}/share` MUST copiar `source_collection_ids` de cada turno
**verbatim**, turno por turno —un `NULL` se copia como `NULL` y un `'{}'` como `'{}'`—, y MUST copiar
el alcance de la conversación —General, o cada entrada de `conversation_scope_entries` con su
`position` y sus `sensitivities`— verbatim, con `owner_user_id` = receptor. La copia MUST NOT
recalcular ni fabricar procedencia.

#### Scenario: la copia lleva la misma procedencia y el mismo alcance

- **GIVEN** una conversación con `[A1:toda, A2:{C}]` y dos turnos con procedencia `{A1/P}` y `{A2/C}`
- **WHEN** se comparte
- **THEN** la copia tiene `[A1:toda, A2:{C}]` en ese orden, y sus dos turnos la misma procedencia
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_shared_copy_preserves_scope_entries_and_turn_provenance`

#### Scenario: una procedencia NULL se copia como NULL

- **GIVEN** una conversación con un turno legacy cuya procedencia quedó `NULL` en la migración
- **WHEN** se comparte
- **THEN** el turno copiado tiene `source_collection_ids IS NULL` y el receptor lo ve oculto
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_shared_copy_keeps_a_null_provenance_null`

---

### Requirement: la-migracion-conserva-el-significado-de-cada-conversacion-legacy

La migración de este cambio (una revisión, en una sola transacción) MUST convertir cada conversación
existente sin cambiar su significado (P2):

- una conversación General MUST quedar General, sin entradas;
- una conversación `scope_kind = 'area'` MUST quedar `scope_kind = 'selection'` con **una** entrada
  `position 0`, `sensitivities NULL` (área completa) sobre esa misma área.

Para el mismo usuario y los mismos grants, el conjunto de colecciones que resuelve cada conversación
legacy MUST ser idéntico antes y después de migrar.

La misma migración MUST retirar `conversations.area_id`, `conversations.collection_id` y el CHECK
`conversations_scope_shape`. El retiro MUST NOT cambiar ninguna respuesta de la API salvo las que
este cambio redefine: `collection_id` no viaja en el cable (`api/schemas/conversations.py:92`).

**Backfill de la procedencia de los turnos existentes (Q2, `design.md` D6).** La migración MUST
calcular `source_collection_ids` de cada turno existente **una vez**:

| Turno legacy | `source_collection_ids` |
|---|---|
| `sources` vacío | `'{}'` (visible siempre) |
| cada `source_url` citado coincide con exactamente **una** colección entre las fuentes **vivas** (`deleted_at IS NULL`) de la misma organización | la unión de esas colecciones |
| algún `source_url` citado coincide con **cero** colecciones (fuente borrada, `source_url` vacío) o con **más de una** | `NULL` (oculto para todo lector) |

La migración MUST registrar en el log cuántos turnos quedaron en cada caso.

**Lo que el backfill congela, declarado.** La correspondencia fuente → colección se fija el día de la
migración; la **clasificación** de cada colección y los grants del lector se siguen evaluando en vivo
en cada lectura. En consecuencia, una fuente que se borra **después** de la migración **no** oculta
los turnos legacy que la citaban: el turno queda atado a la colección de la que salió, y sólo se oculta
si el lector pierde acceso a esa colección o si la colección misma se borra. Es el mismo
comportamiento que tienen los turnos nuevos, cuya procedencia se registra al responder.

La migración MUST dejar un solo head de Alembic (`§alembic-un-solo-head-verificado-por-test`).

#### Scenario: una conversación legacy de área resuelve las mismas colecciones antes y después

- **GIVEN** una base en la revisión anterior con una conversación de área `Tecnología` y otra General,
  de un usuario con `(Tecnología, P)` y `(Marketing, C)`, en dos organizaciones
- **WHEN** se resuelve el conjunto de colecciones de cada una, se aplica la migración y se resuelve otra vez
- **THEN** los dos conjuntos de cada conversación son idénticos
- **AND** la de área quedó `scope_kind = 'selection'` con `[Tecnología:toda]`, y la General sin entradas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_migration_keeps_the_resolved_collections_of_every_legacy_conversation`

#### Scenario: el backfill resuelve una fuente única y deja NULL lo incierto

- **GIVEN** cuatro turnos legacy: uno con `sources = []`; uno que cita un `source_url` presente en
  exactamente una colección viva; uno que cita un `source_url` cuya única fuente está borrada
  lógicamente; y uno que cita un `source_url` presente en dos colecciones
- **WHEN** se aplica la migración
- **THEN** quedan, en ese orden, `'{}'`, el id de esa colección, `NULL` y `NULL`
- **AND** el log de la migración informa 2 visibles o sin citas y 2 ocultos por incierto
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_migration_backfills_legacy_turn_provenance_with_the_q2_rule`

#### Scenario: borrar la fuente después de migrar no oculta el turno legacy

- **GIVEN** un turno legacy cuyo backfill resolvió `{Marketing/R}`, y un lector con `(Marketing, R)`
- **WHEN** después de la migración se borra la fuente citada, y el lector abre el detalle
- **THEN** el turno sigue visible
- **AND** si el lector pierde `(Marketing, R)`, la lectura siguiente lo oculta
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_deleting_a_source_after_the_migration_does_not_hide_a_backfilled_turn`

#### Scenario: la migración retira collection_id y area_id

- **GIVEN** la migración aplicada
- **WHEN** se enumeran las columnas de `conversations`
- **THEN** ni `collection_id` ni `area_id` están entre ellas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_conversation_tables_have_no_soft_delete_column` — test EXISTENTE, **conjunto exacto
  modificado**

---

### Requirement: el-downgrade-se-niega-ante-alcances-no-representables

El `downgrade()` de esta migración MUST negarse —fallar con un mensaje que nombre la causa y el
conteo, sin alterar ningún dato ni esquema— si existe alguna conversación cuyo alcance no se puede
representar como `(scope_kind, area_id)`: con **dos o más** entradas, o con una entrada de
`sensitivities` **no nulo**. Mismo patrón que `test_collections_rename_downgrade_guard`.

Si todas son representables, el `downgrade()` MUST reconstruir `('area', area_id)` desde la única
entrada de área completa y `'general'` desde cero entradas, recrear `area_id` con su FK,
`collection_id` como columna nullable y **vacía** (los valores legacy se pierden: pérdida declarada,
sin lector semántico, C5) y el CHECK viejo, y descartar `conversation_scope_entries` y
`source_collection_ids` (vuelve a regir el snapshot del código revertido). La reversibilidad MUST
verificarse bajando a la revisión **explícita** anterior, nunca con `-1`
(`§reversibilidad-de-la-migracion-a-revision-explicita-con-perdida-declarada`).

#### Scenario: el downgrade se niega con una selección de varias entradas

- **GIVEN** la migración aplicada y una conversación con `[A1:toda, A2:toda]`
- **WHEN** corre `alembic downgrade` a la revisión explícita anterior
- **THEN** falla, nombrando la causa y el conteo
- **AND** el esquema y las entradas siguen exactamente como antes
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_downgrade_refuses_a_conversation_with_several_entries`

#### Scenario: el downgrade se niega con carpetas explícitas

- **GIVEN** la migración aplicada y una conversación con `[A1:{C}]`
- **WHEN** corre el downgrade explícito
- **THEN** falla y no altera nada
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_downgrade_refuses_a_conversation_with_explicit_folders`

#### Scenario: con todo representable, el downgrade reconstruye el par

- **GIVEN** la migración aplicada, una conversación con `[A1:toda]` y otra General
- **WHEN** corre el downgrade explícito
- **THEN** la primera queda `scope_kind = 'area'`, `area_id = A1`, y la General queda `'general'` sin área
- **AND** `conversations.collection_id` existe, es nullable y está vacía en las dos
- **AND** `alembic upgrade head` vuelve a dejar `[A1:toda]` y General
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_downgrade_rebuilds_the_single_area_pair_when_every_scope_is_representable`

## MODIFIED Requirements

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
- **THEN** ninguna declara `owner_user_id`, `org_id` ni `source_collection_ids`
- _Verificación pytest:_ `test_conversation_projections_never_expose_owner_user_id_or_org_id`

#### Scenario: las proyecciones son inmutables

- **GIVEN** una instancia de cada dataclass de proyección
- **WHEN** se intenta reasignar un campo
- **THEN** lanza `dataclasses.FrozenInstanceError`
- _Verificación pytest:_ `test_conversation_projections_are_frozen`

### Requirement: el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene

`conversation_messages` MUST NOT tener columna `collection_id` **ni** columna `project_id`. El
aislamiento por colección no es un problema que RLS deba resolver: el eje de colección no es un
atributo de **propiedad** de la fila hija. Una conversación puede abarcar varias carpetas —una
selección de N entradas, o General—, así que no hay proyección de (`org_id`, `owner_user_id`,
`collection_id`) en la tabla hija. Un `DELETE` de turnos por sólo `conversation_id` nunca puede
aplicar el filtro de colección.

**`source_collection_ids` NO es ese eje.** El turno persiste las colecciones de sus citas
(`§cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`), pero es un dato de **lectura**
—decide qué ve cada lector— y no de propiedad ni de borrado: MUST NOT figurar en el predicado de la
compuerta, del `DELETE` de turnos ni del `DELETE` del padre, ni en ninguna política RLS de
`conversation_messages`. Ocultar turnos por RLS rompería el borrado (el `DELETE` de turnos no vería
los ocultos y el del padre fallaría con 23503) y la copia al compartir (`design.md` D8).

**El eje de colección NO se cierra en el borrado — ni en la política ni en la compuerta (PR3c).** Lo
que el borrado cierra es la identidad (`id`) bajo los dos ejes de la política
(`org_id`, `owner_user_id`), y **las dos mitades del borrado MUST llevar el mismo predicado de
identidad**. Esa simetría es la propiedad que impide la pérdida de datos, y es más fuerte que el eje
que reemplaza: el bug original nunca fue la ausencia del eje en la hija, fue el **desajuste** entre una
compuerta que lo llevaba y una hija que no puede llevarlo. Con un `collection_id` errado, los turnos se
destruían, el padre no matcheaba, la destrucción se commiteaba y la respuesta era 404. Sin el eje en
ninguna de las dos mitades el desajuste desaparece: la compuerta matchea, los dos `DELETE` corren sobre
la misma fila y el 204 es veraz. Retirarlo de una sola mitad —o devolverlo a la compuerta sin poder
devolverlo a la hija— reintroduce el bug; ver
`conversation-endpoints/compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo`.

La prohibición MUST cubrir los **dos** nombres. Desde `a4b5c6d7e8f9` la palabra `project_id`
designa el agrupador **personal** —un eje distinto, opcional y no compartible— así que una guarda
que sólo nombre uno de los dos deja al otro libre de aparecer sin que nada lo diga.
(Previously: decía que *"esa conversación pertenece a a lo sumo UNA colección"*, falso desde la
selección de varias entradas, y no distinguía la procedencia por turno, que no existía. Antes: el
requirement hablaba del "eje de proyecto" cuando ese nombre designaba el agrupador de contenido, y su
escenario prohibía únicamente la columna `project_id`; y por **PR3c** decía "El eje de colección se
cierra en la compuerta del borrado, no en la política".)

#### Scenario: un turno sin eje de colección es imposible por la FK compuesta

- **GIVEN** la definición de FK en `conversation_messages`
- **WHEN** se inspeccionan sus columnas
- **THEN** son exactamente `(conversation_id, org_id, owner_user_id)` — **no incluye `collection_id` ni `project_id`**
- _Verificación pytest:_ `test_conversation_messages_still_has_no_project_id_column` — test EXISTENTE, **modificado**: ahora asevera la ausencia de los dos nombres

#### Scenario: borrado de turnos por conversation_id errada no es acotado por RLS

- **GIVEN** dos conversaciones del mismo dueño, cada una con un turno
- **AND** una conexión intentando borrar por `conversation_id` solo
- **WHEN** se ejecuta un `DELETE FROM conversation_messages WHERE conversation_id = :id` con un id
  que no es el de la conversación pretendida
- **THEN** afecta los turnos del id nombrado, sea cual sea su alcance, si no hay una compuerta
- **AND** un **ROLLBACK explícito** cierra la transacción
- **Precisión:** es una caracterización de la arquitectura, no un caso que se manifieste en vivo.
  Persiste como MUST porque la ausencia del eje en la hija es deliberada.
- **Reencuadre (PR3c), no retiro:** el escenario NO se borra —borrarlo sería perder la propiedad que
  verifica— pero lo que se concluye de él cambia. Sigue siendo cierto que la hija no puede acotarse por
  colección; lo que ya no se sigue es que la compuerta deba llevar el eje. La conclusión correcta es la
  simétrica: **si la hija no puede llevarlo, la compuerta tampoco debe llevarlo.**
- _Verificación pytest:_ `test_child_delete_by_conversation_id_is_not_project_scoped` — test
  EXISTENTE, **fixture modificado** (ya no siembra conversaciones "en `col-1`/`col-2`": la columna
  se retiró)

#### Scenario: la ausencia del eje en la hija obliga a su ausencia en la compuerta

Es el escenario que convierte el reencuadre de arriba en algo verificable. Sin él, la asimetría —la
forma exacta que tenía el bug de pérdida de datos— puede volver sin que nada se ponga rojo.

- **GIVEN** los statements del borrado de conversación
- **WHEN** se inspecciona su texto SQL
- **THEN** la compuerta y el `DELETE` del padre identifican la fila por `id`, y ninguno nombra
  `collection_id`, `project_id` ni `source_collection_ids`
- **AND** el `DELETE` de turnos identifica por `conversation_id` solo
- _Verificación pytest:_ `test_delete_gate_and_parent_delete_share_the_same_identity_predicate`

### Requirement: conversations-admite-conversacion-sin-coleccion-y-agrupador-personal-opcional

`conversations` MUST NOT tener columna `collection_id` ni columna `area_id`: se retiraron en
`consulta-multi-area-coleccion` —`collection_id` por el alcance agrupado (regla 5), porque ningún
camino de escritura la poblaba desde Addendum 2 (`query.py:95-98`); `area_id` porque el área vive
ahora en `conversation_scope_entries` (`§la-seleccion-se-persiste-con-integridad-referencial-al-area`)—,
y con ellas el CHECK `conversations_scope_shape`. `conversations` MUST seguir llevando
`project_id uuid NULL`, el agrupador personal; su clave foránea es la que ya fija `personal-projects`
y este cambio no la toca.

`scope_kind` MUST tener `CHECK (scope_kind IN ('general','selection'))` y DEFAULT `'general'`, y el
guard `LEGAL_KINDS = ("general", "selection")` del dominio MUST espejar ese conjunto contra el texto
de la migración.
(Previously: tras la Migración 1, `conversations.collection_id` MUST ser **nullable**; `project_id`
nacía sin FK hasta PR4; y el eje de scope eran las columnas `scope_kind` —`CHECK IN ('area','general')`,
DEFAULT `'general'`— y `area_id`, atadas por `conversations_scope_shape` y con FK compuesta a `areas`.)

#### Scenario: el conjunto de columnas de conversations ya no tiene collection_id ni area_id

- **GIVEN** las migraciones aplicadas
- **WHEN** se enumeran las columnas de `conversations`
- **THEN** el conjunto incluye `project_id` y `scope_kind`, **no** incluye `collection_id` ni
  `area_id`, y no incluye ninguna columna de borrado lógico
- _Verificación pytest:_ `test_conversation_tables_have_no_soft_delete_column` — test EXISTENTE,
  **modificado** (su conjunto exacto deja de declarar `collection_id` y `area_id`)

#### Scenario: el conjunto de valores de scope_kind coincide entre migración y dominio

- **GIVEN** las migraciones aplicadas y el guard `LEGAL_KINDS`
- **WHEN** se compara el CHECK de `scope_kind` con `LEGAL_KINDS`
- **THEN** los dos son exactamente `{'general', 'selection'}` y el DEFAULT es `'general'`
- _Verificación pytest:_ `test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows`
  (`tests/unit/test_conversation_scope.py`, contra el texto de la migración nueva) —
  test EXISTENTE, **modificado**; mata al mutante que agrega o quita un kind en un solo lado

#### Scenario: una conversación creada sin declarar scope nace General

`'general'` es la dirección segura de forma permanente: una conversación cuyo alcance nadie declaró
MUST NOT reclamar en silencio un área o una carpeta que no tiene. En General el conjunto puede ser
vacío y eso degrada a 0 chunks sin error, que es lo que `general-query-scope` fija.

- **GIVEN** las migraciones aplicadas
- **WHEN** se inserta una conversación sin nombrar `scope_kind` ni ninguna entrada
- **THEN** la fila queda General y sin entradas
- **AND** el INSERT no es rechazado
- _Verificación pytest:_ `test_a_conversation_created_without_declaring_a_scope_defaults_to_general`
  — test EXISTENTE

#### Scenario: las conversaciones anteriores al cambio conservan su significado

- **GIVEN** conversaciones General y de área existentes antes de la migración de este cambio
- **WHEN** se aplica la migración
- **THEN** las General quedan General y las de área quedan `selection` con una entrada de área completa
- _Verificación pytest:_ `test_migration_keeps_the_resolved_collections_of_every_legacy_conversation`
  (`§la-migracion-conserva-el-significado-de-cada-conversacion-legacy`)
