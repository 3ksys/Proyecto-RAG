# Delta for conversation-persistence

> **Nota de tamaño (deviación deliberada, mismo criterio que `design.md`).** El rename
> `owner_sub → owner_user_id` / `app.current_user_sub → app.current_user_id` (D9, S1) atraviesa
> siete requirements existentes por nombre literal de columna/GUC/test. La regla del repo obliga a
> copiar el bloque completo de cada uno al MODIFICARLO; condensar sería perder escenarios al
> archivar. Los nombres de test que decían "sub" se renombran a "user_id" — es exactamente el
> defecto de nombre-que-miente que este cambio persigue, aplicado a sí mismo.
> Trazabilidad: `design.md` §1.1 (D9), §7 S3b (copia de compartir, R12).
>
> **Corrección post-verify (auditoría de citas, 2026-08-24).** El rename de arriba se aplicó a las
> columnas/GUC, pero NO a tres nombres de test que siguen viviendo con `_sub` en
> `tests/integration/test_conversation_persistence_rls.py` y
> `tests/integration/test_guc_runtime_wiring.py`:
> `test_conversations_without_user_sub_guc_returns_zero_rows_not_error`,
> `test_conversations_with_empty_user_sub_guc_returns_zero_rows` y
> `test_user_sub_guc_does_not_leak_across_pooled_connections`. Se decidió **corregir la cita al
> nombre real en vez de renombrar el test**, porque los tres nombres `_sub` ya están citados
> textualmente por el spec archivado
> `openspec/changes/archive/conversation-domain-backend/specs/conversation-persistence/spec.md`
> (registro histórico inmutable) — renombrar el test habría convertido esas tres citas archivadas
> en referencias colgantes nuevas, exactamente el defecto que esta auditoría busca cerrar, no
> abrir.

## MODIFIED Requirements

### Requirement: proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion

Las lecturas del puerto MUST devolver **dataclasses frozen angostas de proyección**, nunca la
entidad. Aplicado a una conversación, la proyección de listado MUST exponer exactamente `id`,
`title`, `updated_at` y `message_count`, y MUST NOT exponer `owner_user_id` (el identificador de
usuario de la KB; publicarlo en un listado no tiene necesidad de producto), `org_id`, ni
`question`/`answer`. La proyección de detalle MUST exponer el turno y MUST NOT exponer
`owner_user_id` ni `org_id` tampoco.

(Previamente: la columna excluida se llamaba `owner_sub` y se describía como "identificador de
sujeto del IdP". Tras D9, la columna guarda el id de usuario de la KB — el nombre y la razón de
exclusión cambian, la exclusión en sí no.)

#### Scenario: la proyección de listado expone exactamente cuatro campos

- **GIVEN** la dataclass de proyección de listado del puerto
- **WHEN** se enumeran sus campos
- **THEN** el conjunto es exactamente `{id, title, updated_at, message_count}`
- _Verificación pytest:_ `test_conversation_list_item_exposes_only_id_title_updated_at_message_count`

#### Scenario: ninguna proyección expone owner_user_id ni org_id

- **GIVEN** todas las dataclasses de proyección del puerto de conversación
- **WHEN** se enumeran sus campos
- **THEN** ninguna declara `owner_user_id` ni `org_id`
- _Verificación pytest:_ `test_conversation_projections_never_expose_owner_user_id_or_org_id`

#### Scenario: las proyecciones son inmutables

- **GIVEN** una instancia de cada dataclass de proyección
- **WHEN** se intenta reasignar un campo
- **THEN** lanza `dataclasses.FrozenInstanceError`
- _Verificación pytest:_ `test_conversation_projections_are_frozen`

---

### Requirement: dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion

La migración de S1 MUST renombrar `conversations.owner_sub` a `owner_user_id` y las dos políticas
MUST comparar contra `app.current_user_id` en vez de `app.current_user_sub`, con el mismo `NULLIF`.
`conversation_messages` MUST llevar `owner_user_id text NOT NULL` desnormalizado.
`conversations` MUST llevar `CHECK (owner_user_id <> '')` y el índice
`(org_id, owner_user_id, project_id, updated_at DESC)`.

(Previamente: la columna y el GUC se llamaban `owner_sub` / `app.current_user_sub`. El reset total
de datos de D1 hace el rename gratuito ahora — sin backfill, sin migración de datos previos.)

#### Scenario: RLS habilitada y forzada en las dos tablas

- **GIVEN** un PostgreSQL con la migración de S1 aplicada
- **WHEN** se consulta `pg_class` por `conversations` y `conversation_messages`
- **THEN** las dos tienen `relrowsecurity` y `relforcerowsecurity` en `true`
- _Verificación pytest:_ `test_rls_enabled_and_forced_on_conversation_tables`

#### Scenario: las dos políticas nombran los dos GUC con NULLIF, con el nombre renombrado

- **GIVEN** las definiciones de política en `pg_policies` para las dos tablas
- **WHEN** se inspecciona `qual` y `with_check`
- **THEN** las cuatro expresiones referencian `app.current_org_id` y `app.current_user_id`
  (no `app.current_user_sub`), cada una envuelta en `NULLIF(..., '')`
- _Verificación pytest:_ `test_conversation_policies_reference_both_gucs_with_nullif`

#### Scenario: la política de la tabla hija incluye el término owner_user_id

- **GIVEN** la política de `conversation_messages` en `pg_policies`
- **WHEN** se inspeccionan `qual` y `with_check`
- **THEN** las dos contienen el término sobre `owner_user_id`
- _Verificación pytest:_ `test_conversation_messages_policy_includes_owner_user_id_term`

#### Scenario: el índice de actividad existe con las columnas renombradas

- **GIVEN** los índices de `conversations`
- **WHEN** se inspecciona la definición del índice de listado
- **THEN** cubre `(org_id, owner_user_id, project_id, updated_at DESC)` en ese orden
- _Verificación pytest:_ `test_conversations_activity_index_covers_org_owner_project_updated_at`

#### Scenario: el grant compuesto de las dos tablas incluye DELETE

- **GIVEN** las migraciones aplicadas
- **WHEN** se consulta `has_table_privilege('mobeats_app', <tabla>, <privilegio>)` para `SELECT`,
  `INSERT`, `UPDATE`, `DELETE`
- **THEN** los cuatro son `true` en las dos tablas
- _Verificación pytest:_ `test_conversation_select_insert_update_are_granted`

---

### Requirement: aislamiento-por-organizacion-y-por-persona-verificado-por-comportamiento

El aislamiento MUST verificarse por comportamiento. Los cuatro negativos MUST existir sobre las
columnas/GUC renombrados: organización A no ve conversaciones de B; el dueño A no ve la conversación
del dueño B; un INSERT con `owner_user_id` ajeno es rechazado por `WITH CHECK`; GUC de usuario
ausente o vacío ⇒ 0 filas y ningún error.

#### Scenario: organización A no ve las conversaciones de organización B

- **GIVEN** conversaciones y turnos de `org-B` persistidos
- **WHEN** A lista con sus GUC
- **THEN** no aparece ninguna fila de `org-B`
- _Verificación pytest:_ `test_conversations_rls_isolates_orgs`

#### Scenario: dentro de la misma organización el dueño A no ve lo del dueño B

- **GIVEN** una conversación del dueño B con un turno, misma organización que A
- **WHEN** A hace `SELECT` con el `conversation_id`/`message_id` exactos de B
- **THEN** las dos consultas devuelven 0 filas
- _Verificación pytest:_ `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org`

#### Scenario: insertar con dueño ajeno es rechazado por WITH CHECK

- **GIVEN** los GUC seteados con el dueño A (`app.current_user_id`)
- **WHEN** se intenta insertar una conversación con `owner_user_id` del dueño B
- **THEN** PostgreSQL rechaza la escritura
- _Verificación pytest:_ `test_insert_with_foreign_owner_user_id_rejected_by_with_check`

#### Scenario: GUC de usuario ausente devuelve 0 filas y ningún error

- **GIVEN** `app.current_user_id` nunca seteado
- **WHEN** se listan conversaciones
- **THEN** 0 filas, ninguna excepción
- _Verificación pytest:_ `test_conversations_without_user_sub_guc_returns_zero_rows_not_error`

#### Scenario: GUC de usuario en string vacío devuelve 0 filas

- **GIVEN** `app.current_user_id` seteado en `''`
- **WHEN** se listan conversaciones
- **THEN** 0 filas
- _Verificación pytest:_ `test_conversations_with_empty_user_sub_guc_returns_zero_rows`

---

### Requirement: fk-compuesta-de-tres-columnas-cierra-los-dos-ejes

`conversations` MUST declarar `UNIQUE (id, org_id, owner_user_id)` y
`FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`.
`conversation_messages` MUST declarar
`FOREIGN KEY (conversation_id, org_id, owner_user_id) REFERENCES conversations(id, org_id,
owner_user_id)`.

#### Scenario: la FK de la tabla hija tiene exactamente tres columnas renombradas

- **GIVEN** las constraints de `conversation_messages`
- **WHEN** se inspecciona la FK hacia `conversations`
- **THEN** sus columnas son exactamente `(conversation_id, org_id, owner_user_id)`
- _Verificación pytest:_ `test_conversation_messages_composite_fk_has_three_columns`

#### Scenario: un turno con dueño distinto al de su conversación es imposible

- **GIVEN** una conversación del dueño A
- **WHEN** se intenta insertar un turno con `owner_user_id` del dueño B
- **THEN** PostgreSQL rechaza por violación de FK
- _Verificación pytest:_ `test_composite_fk_prevents_message_with_foreign_owner_user_id`

#### Scenario: turn_index es único por conversación

- **GIVEN** una conversación con un turno en `turn_index = 0`
- **WHEN** se inserta otro turno con `turn_index = 0`
- **THEN** rechazado por `(conversation_id, turn_index)`
- _Verificación pytest:_ `test_duplicate_turn_index_rejected_by_unique_constraint`

---

### Requirement: guc-app-current-user-id-aterriza-con-politica-que-lo-consume

`set_tenant_guc` MUST setear el tercer GUC como `app.current_user_id` (antes `app.current_user_sub`),
tomado de `claims.sub` — que tras D9 contiene el id de usuario de la KB, no el subject del IdP —
con `set_config(..., true)`. El GUC MUST viajar en la misma migración que la política que lo
consume.

(Previamente: `app.current_user_sub`. Renombrado en la misma migración de S1 que renombra la
columna, por la regla del repo de no dejar un nombre que miente.)

#### Scenario: set_tenant_guc setea el GUC renombrado con semántica SET LOCAL

- **GIVEN** `Claims` verificados
- **WHEN** se invoca `set_tenant_guc(conn, claims)`
- **THEN** `current_setting('app.current_user_id', true)` devuelve el valor de `claims.sub`
- _Verificación pytest:_ `test_set_tenant_guc_sets_current_user_id_as_set_local`

#### Scenario: el GUC de usuario no se filtra entre conexiones de pool

- **GIVEN** una transacción que setea `app.current_user_id` para A y termina
- **WHEN** una transacción siguiente reusa la conexión sin setear el GUC
- **THEN** no devuelve el valor de A, y una consulta de conversaciones devuelve 0 filas
- _Verificación pytest:_ `test_user_sub_guc_does_not_leak_across_pooled_connections`

#### Scenario: el GUC renombrado no queda decorativo

- **GIVEN** el catálogo de políticas tras la migración
- **WHEN** se buscan políticas que referencien `app.current_user_id`
- **THEN** hay al menos una, y cubre las dos tablas de conversación
- _Verificación pytest:_ `test_current_user_id_guc_is_consumed_by_at_least_one_policy`

## ADDED Requirements

### Requirement: compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal

El `INSERT … SELECT` que copia los turnos al compartir MUST preservar `turn_index` verbatim, y
MUST NOT reusar el cálculo `COALESCE(MAX(turn_index) + 1, 0)` del writer de turno normal —
renumeraría la copia y rompería la paginación por cursor. `created_at`/`updated_at` de la copia
MUST dejarse a la BD (DEFAULT/trigger), igual que el writer existente.

#### Scenario: la copia preserva la secuencia exacta de turn_index

- **GIVEN** una conversación original con turnos `turn_index` 0, 1, 2
- **WHEN** se comparte y se copia
- **THEN** la copia tiene turnos con `turn_index` 0, 1, 2 — en esa secuencia, no renumerados
- _Verificación pytest (integración):_ `test_shared_conversation_copy_preserves_turn_index_sequence`

#### Scenario: un turno con answer NULL se copia como tal

- **GIVEN** un turno original con `answer = NULL`
- **WHEN** se copia
- **THEN** el turno copiado también tiene `answer = NULL`
- _Verificación pytest:_ `test_shared_conversation_copy_preserves_null_answer_turn`

---

### Requirement: shared-by-user-id-columna-de-procedencia-en-la-copia

`conversations` MUST ganar `shared_by_user_id uuid NULL` con
`FOREIGN KEY (shared_by_user_id, org_id) REFERENCES users(id, org_id)`. `NULL` significa "mía, no
compartida". La copia de una conversación compartida MUST poblar esta columna con el id del dueño
original. MUST NOT agregarse una columna `copied_from` apuntando a la conversación original (sería
permanentemente illegible para su portador bajo RLS — la columna decorativa que este repo evita).

#### Scenario: la copia registra quién la compartió

- **GIVEN** el dueño A comparte una conversación con el destinatario B
- **WHEN** se lee la copia de B
- **THEN** `shared_by_user_id` es el id de A
- _Verificación pytest:_ `test_shared_conversation_copy_records_shared_by_user_id`

#### Scenario: una conversación propia nunca compartida tiene shared_by_user_id nulo

- **GIVEN** una conversación creada directamente por su dueño
- **WHEN** se lee
- **THEN** `shared_by_user_id` es `NULL`
- _Verificación pytest:_ `test_own_never_shared_conversation_has_null_shared_by_user_id`
