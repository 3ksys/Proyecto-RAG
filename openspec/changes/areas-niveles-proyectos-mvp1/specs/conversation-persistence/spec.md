# Delta: conversation-persistence

> **Cambio:** `areas-niveles-proyectos-mvp1`, PR1, **PR2a** (la Migración 2 agrega el eje de
> scope; ver los tres escenarios del final) **y PR3c** (el eje de identidad de `conversations` pasa a
> `(id)`; ver la segunda modificación de
> `el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene`). **Este delta no estaba en el plan y es
> obligatorio**: sin él, la Migración 1 deja un MUST vivo que es verificablemente falso, que sería
> la **séptima** instancia de la clase MUST-colgado que `CLAUDE.md` lleva contando.
>
> Lo detectó el control de la unidad 1.5 —grepear lo que un requirement afirma contra lo que el
> código hace— y NO lo habría detectado el otro control de la misma unidad, el grep de nombres de
> test citados: `test_conversations_activity_index_covers_org_owner_project_updated_at` seguía
> existiendo mientras su aserción pasaba a ser otra. **Un nombre de test que resuelve no dice nada
> sobre lo que el test asevera.**
>
> **Secciones NO normativas de este delta:** `Nota de detección`.

## Nota de detección (NO normativo)

`openspec/specs/conversation-persistence/spec.md:220-229` exige el índice
`(org_id, owner_user_id, project_id, updated_at DESC)`. La Migración 1 lo recrea como
`(org_id, owner_user_id, updated_at DESC)` — no por el rename (Postgres reescribe un índice solo
cuando se renombra la columna), sino porque su **clave** cambia: el historial del MVP1 es por
PERSONA. El requirement queda falso de forma verificable, exactamente como el escenario de
`rls-multitenancy:46` que contaba 3 filas en `pg_tables`.

---

## RENAMED Requirements

### Requirement: el-eje-de-proyecto-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene → el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene

(Reason: la palabra "proyecto" cambia de referente. El eje que este requirement describe —el
agrupador de contenido que la compuerta del borrado cierra— se llama ahora **colección**. Dejar el
nombre viejo sería peor que en los otros renombres de este ciclo, porque `conversations` **recupera**
una columna `project_id` que significa otra cosa: el agrupador personal. Dos ejes con el mismo
nombre en el mismo requirement es el defecto, no el nombre stale.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo.)

---

## MODIFIED Requirements

### Requirement: dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion

La migración de S1 MUST renombrar `conversations.owner_sub` a `owner_user_id` y las dos políticas
MUST comparar contra `app.current_user_id` en vez de `app.current_user_sub`, con el mismo `NULLIF`.
`conversation_messages` MUST llevar `owner_user_id text NOT NULL` desnormalizado.
`conversations` MUST llevar `CHECK (owner_user_id <> '')`.

La cláusula del índice se retira de este requirement y pasa a
`indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal`, porque la clave del
índice dejó de ser una consecuencia de esta migración: la fija el modelo de historial del MVP1.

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

#### Scenario: el grant compuesto de las dos tablas incluye DELETE

- **GIVEN** las migraciones aplicadas
- **WHEN** se consulta `has_table_privilege('mobeats_app', <tabla>, <privilegio>)` para `SELECT`,
  `INSERT`, `UPDATE`, `DELETE`
- **THEN** los cuatro son `true` en las dos tablas
- _Verificación pytest:_ `test_conversation_select_insert_update_are_granted` — test EXISTENTE, sin cambios

---

### Requirement: el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene

`conversation_messages` MUST NOT tener columna `collection_id` **ni** columna `project_id`. El
aislamiento por colección no es un problema que RLS deba resolver: el eje de colección no es un
atributo de la fila hija (cada turno pertenece a UNA conversación, y esa conversación pertenece a a
lo sumo UNA colección), así que no hay proyección de
(`org_id`, `owner_user_id`, `collection_id`) en la tabla hija. Un `DELETE` de turnos por sólo
`conversation_id` nunca puede aplicar el filtro de colección.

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
(Previously: el requirement hablaba del "eje de proyecto" cuando ese nombre designaba el agrupador
de contenido, y su escenario prohibía únicamente la columna `project_id`. Segunda modificación en
este mismo cambio, por **PR3c**: decía "El eje de colección se cierra en la compuerta del borrado, no
en la política", y desde que el eje de identidad de `conversations` pasa a `(id)` eso es falso.)

#### Scenario: un turno sin eje de colección es imposible por la FK compuesta

- **GIVEN** la definición de FK en `conversation_messages`
- **WHEN** se inspeccionan sus columnas
- **THEN** son exactamente `(conversation_id, org_id, owner_user_id)` — **no incluye `collection_id` ni `project_id`**
- _Verificación pytest:_ `test_conversation_messages_still_has_no_project_id_column` — test EXISTENTE, **modificado**: ahora asevera la ausencia de los dos nombres

#### Scenario: borrado de turnos por conversation_id errada no es acotado por RLS

- **GIVEN** una conversación en `col-1` con un turno
- **AND** otra conversación en `col-2` con el mismo `conversation_id` en otro ciclo de UUID
  (imposible bajo UUID v4 + guarded, pero conceptualmente: "¿qué pasa si...?")
- **AND** una conexión intentando borrar por `conversation_id` solo
- **WHEN** se ejecuta un `DELETE FROM conversation_messages WHERE conversation_id = :id` bajo los
  GUC de `col-2`
- **THEN** puede afectar filas de ambas colecciones si no hay una compuerta
- **AND** un **ROLLBACK explícito** cierra la transacción
- **Precisión:** es una caracterización de la arquitectura bajo el supuesto de que `UUID v4` genera
  IDs únicos globales con probabilidad ~1, así que nunca se manifiesta en vivo. Persiste como MUST
  porque la ausencia del eje en la hija es deliberada.
- **Reencuadre (PR3c), no retiro:** el escenario NO se borra —borrarlo sería perder la propiedad que
  verifica— pero lo que se concluye de él cambia. Sigue siendo cierto que la hija no puede acotarse por
  colección; lo que ya no se sigue es que la compuerta deba llevar el eje. La conclusión correcta es la
  simétrica: **si la hija no puede llevarlo, la compuerta tampoco debe llevarlo.**
- _Verificación pytest:_ `test_child_delete_by_conversation_id_is_not_project_scoped` — test EXISTENTE, sin cambios

#### Scenario: la ausencia del eje en la hija obliga a su ausencia en la compuerta

Es el escenario que convierte el reencuadre de arriba en algo verificable. Sin él, la asimetría —la
forma exacta que tenía el bug de pérdida de datos— puede volver sin que nada se ponga rojo.

- **GIVEN** los tres statements del borrado de conversación
- **WHEN** se inspecciona su texto SQL
- **THEN** la compuerta y el `DELETE` del padre identifican la fila por `id`, y ninguno nombra
  `collection_id` ni `project_id`
- **AND** el `DELETE` de turnos identifica por `conversation_id` solo
- _Verificación pytest:_ `test_delete_gate_and_parent_delete_share_the_same_identity_predicate` — **a crear**

---

### Requirement: proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion

Las lecturas del puerto MUST devolver **dataclasses frozen angostas de proyección**, nunca la
entidad. Aplicado a una conversación, la proyección de listado MUST exponer exactamente `id`,
`title`, `updated_at`, `message_count`, `project_id` —el agrupador personal, **nullable**—,
`scope_kind`, `area_id` y `area_name` —los tres del eje de scope, los dos últimos **nullables**—, y
MUST NOT exponer `owner_user_id` (el identificador de usuario de la KB; publicarlo en un listado no
tiene necesidad de producto), `org_id`, ni `question`/`answer`. La proyección de detalle MUST exponer
el turno y MUST NOT exponer `owner_user_id` ni `org_id` tampoco.

**Por qué el eje de scope entra, y por qué el `area_name` se resuelve en la LECTURA.** El historial
del sidebar y el detalle de proyecto muestran el área de **cada fila** (Figma `2395:20846`), y hasta
este cambio la proyección no transportaba con qué construirla. Los tres campos salen de la propia
fila más **un `LEFT JOIN` contra `areas`** en la consulta del listado: `scope_kind` y `area_id` son
columnas de `conversations` (`§las-conversaciones-declaran-su-scope-con-la-forma-atada`), y
`area_name` es el `name` del área unida.

**Resolver el nombre en el join NO es denormalizar.** Denormalizar sería *persistir* el nombre en la
fila de la conversación, y eso sí dejaría nombres rancios tras un rename. Un join se evalúa en cada
lectura: renombrar un área se ve en el fetch siguiente, sin backfill ni invalidación. La alternativa
—que el cliente resuelva el nombre contra un catálogo— **no es construible**: el único catálogo de
Áreas es `GET /areas`, que `api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas`
gatea contra `asignar_area_subarea_nivel` (permiso de Admin) con la razón escrita —*"la lista de
Áreas y Sub-áreas de una organización es su organigrama"*—, y el sidebar lo usa **todo** usuario.

**El JOIN MUST ser `LEFT`, y esto es normativo, no una preferencia de implementación.** Una
conversación en modo General no nombra área (`area_id IS NULL`), así que un `INNER JOIN` la
**haría desaparecer del historial**: la fila no se rompe ni avisa, simplemente no viaja. Es omisión
silenciosa —la misma clase de defecto que el techo de `limit` con filtrado en cliente— y el escenario
de abajo la cierra.

**Por qué `project_id` entra y `owner_user_id` sigue afuera — el criterio es el mismo, no una
excepción.** Lo que la exclusión protege es identidad ajena y transcripción, no "campos de más". El
`project_id` de una fila del listado es **del propio solicitante**: la RLS de propietario ya garantiza
que toda fila devuelta es suya, y un proyecto personal no es compartible
(`personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible`), así que el valor no
puede referirse a nada que el llamante no posea. `collection_id` **NO** entra: nada de este ciclo lo
necesita en el listado, y agregarlo por simetría sería estructura inerte.

**Sin este campo, UC-P3 no es construible, y hay un escenario de este mismo cambio que ya lo asume.**
`conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` afirma,
en su escenario de desagrupar, que la conversación *"aparece en `GET /conversations`, el historial
general de su dueño, **con `project_id` nulo**"*. Ese `THEN` es hoy inverificable: la proyección no
transporta el campo que la aserción lee. Es la clase de defecto que este repo ya registró con el
orden `created_at DESC` —un dato que el cliente no puede reconstruir porque no viaja— y cerrarla acá
es lo que evita el MUST colgado.
(Previamente: la proyección de listado exponía **exactamente cinco** campos —`id`, `title`,
`updated_at`, `message_count`, `project_id`— y transportaba el agrupador personal pero **ningún eje
de scope**, de modo que la etiqueta de área por fila que Figma pide no era construible. Antes de eso
eran cuatro, sin ningún agrupador. Y antes, la columna excluida se llamaba `owner_sub`; tras D9
guarda el id de usuario de la KB — el nombre y la razón de exclusión cambiaron, la exclusión en sí
no.)

#### Scenario: la proyección de listado expone exactamente ocho campos

- **GIVEN** la dataclass de proyección de listado del puerto
- **WHEN** se enumeran sus campos
- **THEN** el conjunto es exactamente
  `{id, title, updated_at, message_count, project_id, scope_kind, area_id, area_name}`
- **AND** no incluye `collection_id`
- _Verificación pytest:_ `test_conversation_list_item_exposes_exactly_the_eight_projection_fields` —
  **reapuntado** desde `test_conversation_list_item_exposes_exactly_the_five_projection_fields`

#### Scenario: una conversación General aparece en el listado, con area_name nulo

Control del `LEFT`: es el único escenario que un `INNER JOIN` **no** puede pasar, y su modo de falla
es que la fila no aparezca — no que aparezca mal.

- **GIVEN** dos conversaciones del mismo dueño, una con `scope_kind = 'area'` sobre un área con
  nombre y otra con `scope_kind = 'general'` y `area_id IS NULL`
- **WHEN** se lee el listado del puerto
- **THEN** vienen **las dos** filas
- **AND** la de área trae `area_id` poblado y `area_name` con el nombre real del área
- **AND** la General trae `scope_kind == 'general'`, `area_id is None` y `area_name is None`
- _Verificación pytest:_ `test_list_projection_keeps_general_conversations_with_a_null_area_name` —
  **a crear** (integración, Postgres real)

#### Scenario: renombrar un área se ve en la lectura siguiente, sin backfill

Control positivo de que el nombre se resuelve en el join y no está persistido en la fila: una
implementación que copie el nombre al crear la conversación pasa el escenario de arriba idéntico.

- **GIVEN** una conversación con `scope_kind = 'area'` cuyo área se llama `Tecnología`
- **WHEN** se renombra el área a `Tecnología y Datos` y se vuelve a leer el listado
- **THEN** la misma fila trae `area_name == 'Tecnología y Datos'`
- **AND** no se ejecutó ninguna escritura sobre `conversations`
- _Verificación pytest:_ `test_list_projection_area_name_follows_the_area_rename_without_backfill` —
  **a crear** (integración, Postgres real)

#### Scenario: project_id es nullable y refleja la fila, no un default

Control positivo del anterior: un campo declarado pero siempre nulo —o siempre poblado— pasa la
enumeración de campos exactamente igual que la implementación correcta.

- **GIVEN** una conversación agrupada en un proyecto personal y otra sin agrupar, ambas del mismo dueño
- **WHEN** se leen las dos proyecciones de listado
- **THEN** la agrupada trae el `project_id` de su proyecto y la otra lo trae en `None`
- _Verificación pytest:_ `test_list_projection_project_id_is_null_when_ungrouped_and_set_when_grouped`
  — **a crear**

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

## ADDED Requirements

### Requirement: indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal

`conversations` MUST llevar **dos** índices de actividad, y MUST crearse en su forma final en la
misma migración que renombra la tabla:

1. `ix_conversations_owner_activity` sobre `(org_id, owner_user_id, updated_at DESC)`. La clave
   MUST NOT incluir ningún eje de agrupamiento: el historial del MVP1 es por **persona** y abarca
   todas las áreas y el modo General, así que un índice keyeado por colección no puede servirlo.
2. `ix_conversations_project_activity` sobre
   `(org_id, owner_user_id, project_id, updated_at DESC)`, **parcial** con
   `WHERE project_id IS NOT NULL`. Sirve el detalle de un Proyecto personal, que es una consulta
   distinta.

El predicado parcial es normativo, no una optimización: sin él el índice cubriría **todas** las
conversaciones —hoy la totalidad, porque ninguna fila lleva proyecto hasta PR4— y dejaría de
distinguir el conjunto que dice cubrir.

Los dos MUST crearse en la migración del rename y MUST NOT recrearse en PR4: recrear dos veces el
mismo índice sobre la misma tabla es precisamente lo que la restricción de "forma final, una sola
vez" existe para evitar.

#### Scenario: el índice de actividad es por persona, sin eje de agrupamiento

- **GIVEN** los índices de `conversations` tras `alembic upgrade head`
- **WHEN** se inspecciona la definición de `ix_conversations_owner_activity`
- **THEN** cubre `(org_id, owner_user_id, updated_at DESC)` en ese orden, y **no** nombra
  `collection_id` ni `project_id`
- _Verificación pytest:_ `test_conversations_activity_index_covers_org_owner_updated_at` — **reapuntado** desde `test_conversations_activity_index_covers_org_owner_project_updated_at`

#### Scenario: el índice del proyecto personal existe y es parcial

- **GIVEN** los índices de `conversations`
- **WHEN** se inspecciona la definición de `ix_conversations_project_activity`
- **THEN** cubre `(org_id, owner_user_id, project_id, updated_at DESC)` en ese orden
- **AND** su definición incluye `WHERE (project_id IS NOT NULL)`
- _Verificación pytest:_ `test_conversations_project_activity_index_is_partial_on_project_id` — **a crear**

#### Scenario: el listado sigue leyéndose caminando el índice, sin nodo de agregación

- **GIVEN** al menos 200 conversaciones sembradas de una misma persona y `ANALYZE` corrido
- **AND** `SET LOCAL enable_seqscan = off`
- **WHEN** se pide el `EXPLAIN (FORMAT JSON)` de la consulta de listado
- **THEN** la cadena externa del plan es `Limit → … → Index Scan` sobre
  `ix_conversations_owner_activity`, sin ningún nodo `Aggregate`/`HashAggregate` en el medio
- _Verificación pytest:_ `test_list_conversations_plan_scans_activity_index_without_aggregate_node` — test EXISTENTE, sin cambios

---

### Requirement: conversations-admite-conversacion-sin-coleccion-y-agrupador-personal-opcional

Tras la Migración 1, `conversations.collection_id` MUST ser **nullable** —una conversación en modo
General (PR3) no pertenece a ninguna colección— y `conversations` MUST llevar
`project_id uuid NULL` sin clave foránea hasta que exista la tabla `projects` del agrupador
personal (PR4), momento en el que la FK compuesta `(project_id, org_id)` MUST agregarse.

La ausencia de FK en PR1 es deliberada y acotada: la columna existe únicamente para que
`ix_conversations_project_activity` pueda crearse en forma final, y hasta PR4 MUST ser `NULL` en
todas las filas. Ningún camino de escritura MUST poblarla antes de que exista su tabla destino.

#### Scenario: collection_id acepta NULL

- **GIVEN** las migraciones aplicadas
- **WHEN** se inspecciona `information_schema.columns` para `conversations.collection_id`
- **THEN** `is_nullable` es `YES`
- _Verificación pytest:_ `test_conversation_tables_have_no_soft_delete_column` cubre el conjunto de
  columnas; la nulabilidad se verifica en `test_collections_table_schema` para el lado de
  `collections`. **A crear** un escenario propio si PR3 no lo cubre antes.

#### Scenario: el conjunto de columnas de conversations declara los dos ejes

- **GIVEN** las migraciones aplicadas
- **WHEN** se enumeran las columnas de `conversations`
- **THEN** el conjunto incluye **ambos** `collection_id` y `project_id`, y ninguna columna de
  borrado lógico
- _Verificación pytest:_ `test_conversation_tables_have_no_soft_delete_column` — test EXISTENTE, **modificado** (su conjunto exacto declara los dos nombres)


#### Scenario: el eje de scope de la consulta entra con default General

Agregado en **PR2a** (Migración 2), no en PR1.

- **GIVEN** las migraciones aplicadas
- **WHEN** se enumeran las columnas de `conversations`
- **THEN** el conjunto incluye también `scope_kind` y `area_id`
- **AND** `scope_kind` tiene `DEFAULT 'general'` y un CHECK `IN ('area','general')`
- **AND** `conversations_scope_shape` exige `area_id NOT NULL` cuando `scope_kind = 'area'`, y
  `area_id IS NULL` cuando es `'general'`
- **AND** `area_id` lleva FK **compuesta** `(area_id, org_id) → areas(id, org_id)`
- _Verificación pytest:_ `test_conversation_tables_have_no_soft_delete_column` (conjunto exacto de
  columnas, test EXISTENTE modificado) y `test_conversations_scope_shape_ties_area_id_to_scope_kind`
  — **creado** en `tests/integration/test_mvp1_access_model.py`

#### Scenario: una conversación creada sin declarar scope nace General

El default es `'general'` y **no** `'area'` como escribe `design.md`. Con `'area'`, el CHECK de
forma exige `area_id NOT NULL` y rechaza todo INSERT que no nombre las dos columnas nuevas — o sea
el único camino de creación que existe hasta la unidad 3.5, tanto en producción
(`conversation_repository.py`) como en 56 tests de integración. Medido: esa versión de la migración
los puso a los 56 en rojo.

`'general'` es además la dirección segura de forma permanente: una conversación cuyo scope nadie
declaró MUST NOT reclamar en silencio un área que no tiene. En General el conjunto puede ser vacío
y eso degrada a 0 chunks sin error, que es lo que `general-query-scope` fija.

- **GIVEN** las migraciones aplicadas
- **WHEN** se inserta una conversación sin nombrar `scope_kind` ni `area_id`
- **THEN** la fila queda con `scope_kind = 'general'` y `area_id IS NULL`
- **AND** el INSERT no es rechazado
- _Verificación pytest:_ `test_a_conversation_created_without_declaring_a_scope_defaults_to_general`
  — **creado**

#### Scenario: las conversaciones anteriores al cambio quedan General, no Área

- **GIVEN** conversaciones existentes antes de la Migración 2
- **WHEN** se aplica la migración
- **THEN** todas quedan con `scope_kind = 'general'`
- **AND** la migración no falla por el CHECK de forma
- _Verificación pytest:_ `test_mvp1_migration_downgrade_removes_everything_and_upgrade_restores`
  ejercita el par `downgrade`/`upgrade head` sobre una base con datos; el backfill corre en el
  `upgrade`. **A crear** un escenario propio con filas preexistentes si PR3 no lo cubre antes.
