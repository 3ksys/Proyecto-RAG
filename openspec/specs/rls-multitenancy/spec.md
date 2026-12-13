# Spec: rls-multitenancy

> **Capability:** `rls-multitenancy`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/rls-multitenancy/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Renombro 3**: `tablas-usuarios-roles-proyectos` -> `tablas-usuarios-y-colecciones`; `politicas-rls-por-org-y-proyecto` -> `politicas-rls-por-org-y-coleccion`; `areas-y-projects-area-id-con-rls` -> `areas-y-collections-area-id-con-rls`. **Modifico 5**: `tablas-usuarios-y-colecciones`, `politicas-rls-por-org-y-coleccion`, `app-conecta-sin-bypassrls`, `aislamiento-cross-tenant`, `areas-y-collections-area-id-con-rls`. **Agrego 1**: `rls-en-las-tablas-nuevas-del-mvp1`. **Removio 1** (con Reason y Migration en el delta): `role-grants-alcance-polimorfico-org-area-collection-con-rls`.
> Dos requirements pierden un escenario cada uno y los dos casos estan verificados contra el codigo: `politica RLS filtra projects por org_id` y `filtra project_roles por org_id` (verificadores `test_rls_projects_filtered_by_org_id` y `test_rls_project_roles_filtered_by_org`, **ninguno existe**) y `un grant de area no puede tener tambien collection_id` (verificador `test_area_grant_with_collection_id_also_set_is_rejected`, **no existe**; su tabla `role_grants` es la que este mismo delta retira con Reason/Migration).
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/rls-multitenancy/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).

| Campo | Valor |
|-------|-------|
| Capability | `rls-multitenancy` |
| Change | `bloque-2-auth-rbac` |
| Tarea roadmap | B2 (sustrato de persistencia — §"Multi-tenancy y RLS") |
| Trazabilidad proposal | §What Changes §"Multi-tenancy y RLS" + §Riesgos R7 (RLS mal configurada → fuga entre tenants) |
| Decisiones resueltas | G3 (RLS por `org_id`/`project_id`; app conecta sin BYPASSRLS; GUC session para propagar tenant) |
| ADR relacionados | ADR-002 (defensa en profundidad: RBAC app + RLS Postgres), ADR-011 (CNPG) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/persistence/migrations/` (nuevas), tablas `users`, `projects`, `project_roles` |
| Depende de | B1 (Postgres+pgvector corriendo con base `mobeats_kb`) |
| Habilita | B3 (queries de negocio aisladas por tenant), persistencia de usuarios/roles/proyectos |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/integration/test_rls_multitenancy.py` con Postgres real (testcontainer o CNPG local) |

---

## Nota de testing (Strict TDD)

Los tests de RLS son **tests de integración** (requieren Postgres real con RLS activo). El approach es:
- Usar un Postgres de test (testcontainer o fixture que conecta al CNPG local de B1)
- Crear dos orgs/proyectos de test y sus rows correspondientes
- Conectar con el rol de app (sin BYPASSRLS) y verificar que las queries cross-tenant retornan 0 filas
- Los tests MUST escribirse ANTES de la migración (RED → GREEN: migración hace pasar el test)

---

## Requirements

### Requirement: tablas-usuarios-y-colecciones

MUST existir las tablas `users` y `collections` en la base `mobeats_kb`. El schema MUST mapear las
entidades del dominio: `User` (`id`, `org_id`, `email`, `display_name`, `created_at`) y
`Collection` (`id`, `org_id`, nombre, `area_id`). Las tablas `projects` y `project_roles` MUST NOT
existir con esa semántica: `projects` se renombra a `collections` y `project_roles` se retira. El
nombre `projects` MUST quedar libre para el agrupador personal del MVP1 (ver capability
`personal-projects`). Las migraciones MUST ser reproducibles y versionadas (Alembic). El rename
MUST ir en **una sola migración**, sin expand-contract ni vistas de compatibilidad, porque no hay
datos productivos.
(Previously: exigía `users`, `projects` y `project_roles`, con un scenario que contaba exactamente
3 filas en `pg_tables` para esos tres nombres.)

#### Scenario: tablas existen tras ejecutar las migraciones

- **GIVEN** la base `mobeats_kb` con las migraciones aplicadas (`uv run alembic upgrade head`)
- **WHEN** se consulta el catálogo de tablas
- **THEN** `SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename IN ('users','collections')` retorna exactamente 2 filas
- _Verificación pytest:_ `test_tables_exist_after_migration` — test EXISTENTE en `apps/backend/tests/integration/test_rls_multitenancy.py`, **a modificar** (hoy asevera 3 filas con los nombres viejos)

#### Scenario: los nombres viejos ya no existen

- **GIVEN** las migraciones aplicadas
- **WHEN** se consulta el catálogo de tablas
- **THEN** `SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename IN ('project_roles','projects')` retorna `0`
- _Verificación pytest:_ `test_legacy_project_tables_are_gone` (`test_rls_multitenancy.py`) — test EXISTENTE

#### Scenario: estructura de users coincide con la entidad User del dominio

- **GIVEN** la tabla `users` creada
- **WHEN** se inspecciona su DDL
- **THEN** tiene columnas: `id UUID PRIMARY KEY`, `org_id UUID NOT NULL`, `email TEXT NOT NULL UNIQUE`, `display_name TEXT NOT NULL`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
- _Verificación pytest:_ `test_users_table_schema` — test EXISTENTE, sin cambios

#### Scenario: collections conserva la forma que tenía projects

- **GIVEN** la tabla `collections` creada por la migración de rename
- **WHEN** se inspecciona su DDL
- **THEN** tiene `id UUID`, `org_id UUID NOT NULL`, `area_id UUID NULL` con FK compuesta `(area_id, org_id)`, y la clave compuesta `(id, org_id)` que sostiene las FKs compuestas de las tablas hijas
- _Verificación pytest:_ `test_collections_table_schema` (`test_rls_multitenancy.py`) — test EXISTENTE (hereda la intención de `test_project_roles_table_schema`, que se retira)

### Requirement: politicas-rls-por-org-y-coleccion

MUST habilitarse Row-Level Security (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) en las tablas
`users` y `collections`. MUST existir políticas RLS que filtren por `org_id` usando el GUC de
sesión (`current_setting('app.current_org_id', true)`). Las políticas MUST NOT cambiar de
predicado respecto de las que protegían `projects`: solo cambian el nombre de la tabla y el de la
policy (`tenant_isolation_projects` → `tenant_isolation_collections`).
(Previously: exigía RLS en `users`, `projects` y `project_roles`, con una política adicional por
`project_id`/`org_id` sobre `project_roles`.)

#### Scenario: RLS está habilitado en las dos tablas

- **GIVEN** las migraciones aplicadas
- **WHEN** se consulta `pg_tables`
- **THEN** `SELECT tablename, rowsecurity FROM pg_tables WHERE tablename IN ('users','collections')` muestra `rowsecurity = t` para las 2 tablas
- _Verificación pytest:_ `test_rls_enabled_on_tenant_tables` — test EXISTENTE, **a modificar** (hoy asevera 3 tablas)

#### Scenario: política RLS filtra users por org_id

- **GIVEN** dos orgs: `org-1` y `org-2`, cada una con un usuario
- **AND** la conexión de la app configurada con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT id FROM users` con el rol de app (sin BYPASSRLS)
- **THEN** retorna SOLO el usuario de `org-1` (el de `org-2` NO aparece)
- _Verificación pytest:_ `test_rls_users_filtered_by_org_id` — test EXISTENTE, sin cambios

#### Scenario: política RLS filtra collections por org_id

- **GIVEN** dos collections en `org-1` y una en `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT id FROM collections` con el rol de app
- **THEN** retorna las 2 collections de `org-1` y NO la de `org-2`
- _Verificación pytest:_ `test_rls_collections_filtered_by_org_id` (`test_rls_multitenancy.py`) — test EXISTENTE (reapuntado desde `test_rls_projects_filtered_by_org_id`)

### Requirement: app-conecta-sin-bypassrls

El rol de base de datos con el que se conecta la aplicación (distinto del owner de las tablas)
MUST tener `NOINHERIT` y MUST NOT tener `BYPASSRLS`. Esto garantiza que las políticas RLS se
aplican a todas las queries de la app, cerrando el vector de fuga de R7.
(Previously: el scenario de ownership consultaba `('users','projects','project_roles')`.)

#### Scenario: el rol de app no tiene BYPASSRLS

- **GIVEN** el rol `mobeats_app` (o el nombre configurado) creado por las migraciones
- **WHEN** se consulta los atributos del rol
- **THEN** `SELECT rolbypassrls FROM pg_roles WHERE rolname = 'mobeats_app'` retorna `f` (false)
- _Verificación pytest:_ `test_app_role_has_no_bypassrls` — test EXISTENTE, sin cambios

#### Scenario: el owner de las tablas NO es el rol de app

- **GIVEN** el esquema de base de datos creado
- **WHEN** se consulta el owner de las tablas
- **THEN** `SELECT tableowner FROM pg_tables WHERE tablename IN ('orgs','users','collections','level_area_access')` retorna, para las 4, un owner diferente al rol de app `mobeats_app`
- _Verificación pytest:_ `test_table_owner_is_not_app_role` (`test_rls_multitenancy.py`) — test EXISTENTE, ya modificado. El conjunto NO puede incluir `role_grants`: la unidad 2b.4 dropea esa tabla en este mismo delta, y una aserción de conjunto sobre una tabla inexistente se pone roja sin que nada esté mal. El tercer nombre lo hereda `level_area_access`, y `orgs` entra porque es la otra tabla de tenant que este módulo cubre

### Requirement: propagacion-de-tenant-desde-claims

El middleware o la capa de persistencia MUST propagar el `org_id` y opcionalmente los `project_ids` desde los `Claims` del JWT a los GUC de sesión de Postgres (`SET LOCAL app.current_org_id = ...`) al inicio de cada transacción. Este mecanismo conecta el JWT middleware con las políticas RLS.

#### Scenario: GUC app.current_org_id se setea antes de la query

- **GIVEN** un request con `Claims(org_id="org-1", ...)`
- **WHEN** la capa de persistencia ejecuta una query contra `users`
- **THEN** dentro de la transacción se ejecuta `SET LOCAL app.current_org_id = 'org-1'` antes de la query
- _Verificación pytest:_ `test_org_id_guc_set_before_query` — spy sobre el cursor de la conexión; assert que el statement `SET LOCAL app.current_org_id` es ejecutado en la misma transacción

#### Scenario: query sin GUC seteado retorna 0 filas (no hay default que filtre todo)

- **GIVEN** la conexión sin haber seteado `app.current_org_id`
- **AND** `current_setting('app.current_org_id', true)` retorna NULL o vacío
- **WHEN** se ejecuta `SELECT id FROM users` con el rol de app
- **THEN** la política RLS retorna 0 filas (la política evalúa `org_id = NULL` como false para todas las filas)
- _Verificación pytest:_ `test_query_without_guc_returns_zero_rows` — conexión sin SET; assert `len(rows) == 0`

---

### Requirement: aislamiento-cross-tenant

El comportamiento más crítico de RLS es que un usuario de `org-A` MUST NOT poder ver datos de
`org-B` bajo ninguna circunstancia cuando se conecta con el rol de app. Este requirement es el
test de regresión fundamental de seguridad multi-tenant. El vector de integridad que se verificaba
sobre `project_roles` MUST preservarse sobre `level_area_access`, que tiene **dos** FKs compuestas
—`(subject_level_id, org_id) → area_levels (id, org_id)` y `(area_id, org_id) → areas (id, org_id)`—
con la MISMA propiedad: la que se prueba es la de la FK compuesta, no la de la tabla. **Van dos
saltos** (Decisión 4): `project_roles → role_grants` en PR1 y `role_grants → level_area_access` en
PR2b, porque la tabla intermedia se dropea. Los tests CRITICAL MUST NOT borrarse sin reemplazo
equivalente, y el reemplazo MUST verificarse: cada FK compuesta MUST tener al menos un test que se
ponga rojo al relajarla a una FK simple.
(Previously: el scenario de JOIN usaba `users JOIN project_roles`, y este párrafo declaraba
`role_grants` como destino final del vector.)

#### Scenario: query cross-tenant no devuelve filas de otra org

- **GIVEN** `org-1` con 3 usuarios y `org-2` con 2 usuarios en la tabla `users`
- **AND** la app conectada con el rol `mobeats_app` (sin BYPASSRLS) y `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT count(*) FROM users`
- **THEN** retorna `3` (solo los usuarios de `org-1`, no los 2 de `org-2`)
- _Verificación pytest:_ `test_cross_tenant_isolation_users` — test EXISTENTE, sin cambios

#### Scenario: un JOIN entre dos tablas de tenant no filtra datos de otra org

- **GIVEN** un usuario de `org-1` con su Nivel de `org-1` **y** un usuario de `org-2` con su Nivel de `org-2` (la fila negativa: existe, satisface el JOIN, y lo único que la excluye es la política)
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se hace JOIN de `users` con `area_levels` por `users.level_id = area_levels.id`
- **THEN** el resultado incluye SOLO la fila de `org-1` y NO la de `org-2`
- **AND** el sembrado de la fila negativa MUST correr bajo el GUC de `org-2` y MUST aseverar que afectó exactamente 1 fila: bajo el GUC de `org-1` la propia RLS lo filtraría en silencio, y el escenario volvería a pasar por correlación del fixture (todos los usuarios sin Nivel salvo el de `org-1`) en vez de por aislamiento
- _Verificación pytest:_ `test_cross_tenant_join_isolation` (`test_rls_multitenancy.py`) — test EXISTENTE. Su segundo salto NO va a `level_area_access`: esa tabla no tiene `user_id` (su sujeto es un Nivel o la marca Admin), así que el JOIN por `user_id` no es expresable sobre ella. El eje que el modelo nuevo SÍ tiene es `users.level_id → area_levels.id`, que son dos tablas de tenant con dos políticas independientes: la misma propiedad, expresable

#### Scenario: un grant no puede referenciar el sujeto de otra org (vector CRITICAL)

- **GIVEN** un Nivel de `org-B` y un área de `org-A`
- **WHEN** se intenta `INSERT INTO level_area_access (org_id, subject_kind, subject_level_id, area_id, sensitivity)` con `org_id='org-A'` (que coincide con el GUC), el Nivel de `org-B` y el área propia
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(subject_level_id, org_id)`
- **AND** el mensaje de error MUST nombrar la constraint compuesta
  (`level_area_access_subject_level_id_org_id_fkey`), no "hubo una excepción":
  `level_area_access` tiene `level_area_access_subject_shape`, un CHECK de `subject_kind`, un
  `sensitivity NOT NULL` con su CHECK y dos índices únicos parciales, así que un INSERT mal armado
  tiene al menos cinco maneras de ser rechazado sin tocar el eje de organización
- **AND** un control POSITIVO con la misma forma de fila dentro de UNA sola org MUST insertar bien
  (y se revierte), o el rechazo no prueba nada sobre el cruce de organización
- **AND** el positivo y el negativo MUST diferir en **exactamente un campo** —el `subject_level_id`—
  para que ninguna otra FK pueda ser la que rechaza
- _Verificación pytest:_ `test_level_area_access_cross_org_subject_level_rejected` — **reapuntado dos veces** (Decisión 4): desde `test_project_roles_cross_tenant_project_id_rejected` a `test_role_grants_cross_tenant_collection_id_rejected` (PR1) y de ahí a `level_area_access` (PR2b, unidad 2b.2). El negativo cruza **solo** el eje de sujeto para que la FK compuesta `(subject_level_id, org_id)` sea la única que puede rechazarlo

#### Scenario: un sujeto de org-A no puede recibir un grant sobre el objeto de otra org (vector CRITICAL)

- **GIVEN** un Nivel de `org-A` y un área de `org-B`
- **WHEN** se intenta insertar la fila con `org_id = 'org-A'`, el Nivel propio y el área de `org-B`
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(area_id, org_id)`
- **AND** el control positivo y el negativo MUST diferir en **exactamente un campo** —el
  `area_id`— y el mensaje MUST nombrar `level_area_access_area_id_org_id_fkey`
- _Verificación pytest:_ `test_level_area_access_cross_org_area_rejected` — **reapuntado dos veces** (Decisión 4), último salto en la unidad 2b.2. Cubre la OTRA FK compuesta de la misma tabla, `(area_id, org_id)`, para que cada FK tenga su propio matador y la ronda de mutación de 2b.3 sea informativa

### Requirement: areas-y-collections-area-id-con-rls

MUST existir `areas (id, org_id, name, created_at)` con RLS habilitada y forzada, política por
`org_id`, y `UNIQUE (org_id, name)`. `collections` MUST tener `area_id uuid NULL` con FK compuesta
`(area_id, org_id)`.

(Previously: la columna `area_id` se exigía sobre `projects`, y el requirement exigía ADEMÁS que
`role_grants` tuviera `area_id uuid NULL` con FK compuesta y una constraint de forma que cubriera
las tres formas válidas `org`/`area`/`collection`. **Esa segunda mitad se retira**: este mismo
cambio **dropea `role_grants`** (`20260903_0003_c6d7e8f9a0b1_drop_role_grants.py`, guardado por
`test_role_grants_table_is_gone`), así que exigir la forma de sus columnas es un MUST colgado sobre
una tabla que ya no existe — exactamente la contradicción interna que el bloque `REMOVED` de más
abajo existe para evitar, y que aquí había sobrevivido por estar escrita en OTRO requirement.)

(**Escenario retirado, y por qué se retira en vez de reencuadrarse**: "un grant de área no puede
tener también `collection_id`" — verificado por
`test_area_grant_with_collection_id_also_set_is_rejected`, uno de los ocho tests que la unidad 2b.4
retiró junto con `_insert_role_grant` (`tests/integration/test_areas_provisioning.py`). La regla del
repo es que un escenario que fija un PELIGRO se reencuadra y no se borra; acá no aplica porque lo
que desapareció es el **mecanismo** del peligro, no su tabla. `level_area_access` **no tiene columna
`collection_id`**: una colección se identifica por la pareja `(area_id, sensitivity)`, así que la
forma que ese escenario prohibía no es rechazada en runtime — es **inescribible**, no hay columna
donde ponerla. Reencuadrarlo daría una de dos cosas malas: un escenario que **no puede fallar**,
que es el defecto que este ciclo ya midió tres veces y el mismo motivo por el que
`test_role_grants_has_no_role_column` se retiró; o un duplicado, porque el ÚNICO peligro de FORMA
que el esquema nuevo sí admite es el del SUJETO, y ese ya está fijado por
`test_level_area_access_rejects_a_row_whose_subject_shape_is_wrong`, citado en el bloque `REMOVED`
de este mismo delta. La prohibición normativa no se pierde: sobrevive como la forma de sujeto y
como la ausencia estructural de la columna.)

#### Scenario: un área no puede referenciarse desde otra organización

- **GIVEN** un área de `org-1`
- **WHEN** se intenta `UPDATE collections SET area_id = <área de org-1> WHERE org_id = 'org-2'`
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(area_id, org_id)`
- _Verificación pytest:_ `test_collection_area_id_cannot_cross_org` — ya CREADO (unidad 2b,
  `tests/integration/test_areas_provisioning.py`), reapuntado desde
  `test_project_area_id_cannot_cross_org`

#### Scenario: RLS aísla areas por organización

- **GIVEN** áreas de `org-1` y `org-2`
- **AND** el GUC de org seteado en `org-1`
- **WHEN** se hace `SELECT` sobre `areas`
- **THEN** solo aparecen las de `org-1`
- _Verificación pytest:_ `test_areas_isolated_by_org_guc` — test EXISTENTE, sin cambios

### Requirement: rls-en-las-tablas-nuevas-del-mvp1

Toda tabla nueva que este cambio introduzca y que contenga datos de tenant MUST tener
`ENABLE ROW LEVEL SECURITY` **y** `FORCE ROW LEVEL SECURITY`, y una política de aislamiento por
`org_id` con el mismo predicado que las existentes. Toda FK que cruce tablas de tenant MUST ser
**compuesta** con `org_id`. El conjunto mínimo de tablas alcanzadas es: `area_subareas`,
`area_folders`, `area_levels`, `level_access_grants`, `admin_permissions`, `projects` (agrupador
personal), `project_conversations` y `conversation_shares`.

> Supuesto explícito: los nombres de tabla son los que este spec usa para poder escribir escenarios
> verificables. `sdd-design` puede cambiarlos; lo normativo es la **propiedad** (RLS habilitada y
> forzada, política por `org_id`, FKs compuestas), no el identificador.

#### Scenario: toda tabla de tenant nueva tiene RLS habilitada y forzada

- **GIVEN** las migraciones del cambio aplicadas
- **WHEN** se consulta `relrowsecurity` y `relforcerowsecurity` en `pg_class` para cada tabla nueva de tenant
- **THEN** ambas columnas son `true` para **todas** las tablas de la lista
- _Verificación pytest:_ `test_new_mvp1_tables_have_rls_enabled_and_forced` (`test_mvp1_access_model.py:145`) — test EXISTENTE

#### Scenario: sin GUC de org, las tablas nuevas devuelven 0 filas (fail-closed)

- **GIVEN** filas sembradas en `level_access_grants` para `org-1`
- **AND** una conexión con el rol de app **sin** `app.current_org_id` seteado
- **WHEN** se ejecuta `SELECT count(*) FROM level_access_grants`
- **THEN** retorna `0` y no lanza excepción
- _Verificación pytest:_ `test_new_mvp1_tables_fail_closed_without_guc` (`test_mvp1_access_model.py:167`) — test EXISTENTE

#### Scenario: política RLS filtra level_area_access por org_id

- **GIVEN** filas de `level_area_access` para `org-1` y `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT * FROM level_area_access` con el rol de app
- **THEN** retorna SOLO las filas de `org-1`
- _Verificación pytest:_ `test_rls_level_area_access_filtered_by_org` (`test_rls_multitenancy.py`) — test EXISTENTE. Es el SEGUNDO salto del reapuntado (Decisión 4): `test_rls_project_roles_filtered_by_org` → `test_rls_role_grants_filtered_by_org` (PR1) → este nombre en PR2b, cuando la unidad 2b.4 **dropea `role_grants`**. El escenario no podía quedarse en `role_grants`: este mismo delta borra la tabla, así que un MUST sobre ella sería un contrato vivo sobre un sujeto inexistente

#### Scenario: ninguna FK nueva hacia una tabla de tenant es simple

- **GIVEN** el catálogo de constraints tras las migraciones
- **WHEN** se enumeran las FKs de las tablas nuevas hacia `users`, `areas`, `collections` o `conversations`
- **THEN** todas son compuestas e incluyen `org_id` en ambos lados
- _Verificación pytest:_ `test_new_mvp1_foreign_keys_are_composite_with_org_id` (`test_mvp1_access_model.py:209`) — test EXISTENTE

### Requirement: rls-en-las-tablas-nuevas-del-sync-de-drive

Toda tabla nueva que el sync de Drive introduzca y que contenga datos de tenant MUST tener
`ENABLE ROW LEVEL SECURITY` **y** `FORCE ROW LEVEL SECURITY`, y una política de aislamiento por
`org_id` con el mismo predicado que las existentes. Toda FK que cruce tablas de tenant MUST ser
**compuesta** con `org_id`. El conjunto mínimo de tablas alcanzadas es: el cursor por corpus de
Drive, el estado por archivo de Drive, **la tabla de eventos de archivo de la bitácora y la tabla de
corridas de la bitácora**.

Las columnas nuevas sobre tablas existentes (`driveId`/`folderId` de la carpeta vinculada, identidad
de archivo de la fuente) MUST heredar la política de su tabla y MUST NOT requerir una política
propia.

Las tablas nuevas MUST ser **fail-closed**: sin `app.current_org_id` seteado, MUST devolver 0 filas
en vez de lanzar excepción o devolver todo. El predicado MUST tolerar la **cadena vacía** que el GUC
devuelve en conexión de pool después del COMMIT: convertirla directamente a `uuid` da error de
servidor, que es fallar abierto hacia un 500, no fail-closed.

Las tablas de bitácora MUST admitir **columnas de FK nulas por diseño** —un evento sin colección
atribuida es el caso `unattributed`, normado en `drive-sync-event-log`— y esas filas MUST persistir
sin violar ninguna FK compuesta ni ninguna política.

(Previously: el conjunto mínimo enumeraba sólo el cursor por corpus y el estado por archivo; no
mencionaba la tolerancia del predicado a la cadena vacía del GUC ni el caso de FK nula por diseño.)

> Supuesto explícito: los nombres de tabla no se fijan acá. `design.md` los define; lo normativo es
> la **propiedad** (RLS habilitada y forzada, política por `org_id`, FKs compuestas, fail-closed),
> no el identificador.

#### Scenario: toda tabla nueva de Drive tiene RLS habilitada y forzada

- **GIVEN** las migraciones del cambio aplicadas
- **WHEN** se consulta `relrowsecurity` y `relforcerowsecurity` en `pg_class` para cada tabla nueva del sync
- **THEN** ambas columnas son `true` para todas
- _Verificación pytest:_ `test_new_drive_sync_tables_have_rls_enabled_and_forced`
  (`test_drive_sync_rls.py`) — test **EXISTENTE**. MUST extenderse para cubrir las dos tablas nuevas
  de bitácora; su lista de tablas es el objeto que este delta amplía

#### Scenario: sin GUC de org, las tablas nuevas devuelven 0 filas

- **GIVEN** filas sembradas de estado por archivo y de eventos de bitácora para `org-1`
- **AND** una conexión con el rol de app **sin** `app.current_org_id` seteado
- **WHEN** se ejecuta un `SELECT count(*)` sobre esas tablas
- **THEN** retorna `0` y no lanza excepción
- _Verificación pytest:_ `test_new_drive_sync_tables_fail_closed_without_guc`
  (`test_drive_sync_rls.py`) — test **EXISTENTE**, MUST extenderse a las dos tablas nuevas

#### Scenario: la política filtra el estado por archivo por org_id

- **GIVEN** filas de estado por archivo para `org-1` y `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta un `SELECT` con el rol de app
- **THEN** retorna SOLO las filas de `org-1`
- _Verificación pytest:_ `test_rls_drive_file_state_filtered_by_org` (`test_drive_sync_rls.py`) —
  test **EXISTENTE**

#### Scenario: la bitácora no se lee cross-tenant

- **GIVEN** eventos de bitácora sembrados para `org-1` y `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se lista la bitácora con el rol de app
- **THEN** retorna SOLO los eventos de `org-1`
- _Verificación pytest:_ `test_rls_drive_sync_event_log_filtered_by_org` — **EXISTENTE**

#### Scenario: un INSERT con org ajena es rechazado por el WITH CHECK

- **GIVEN** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se intenta insertar un evento con `org_id = 'org-2'`
- **THEN** el `INSERT` falla
- _Verificación pytest:_ `test_event_log_insert_with_a_foreign_org_is_rejected` — **EXISTENTE**
  (mata al mutante `WITH CHECK (true)`; un test que sólo lea no lo vería).
  **NO mata al mutante que QUITA el `WITH CHECK`, y eso está medido**: la policy es
  `FOR ALL USING (P) WITH CHECK (P)`, y en una policy `FOR ALL` Postgres usa el `USING`
  también como control de filas nuevas cuando falta el `WITH CHECK`, así que quitarlo es un
  no-op semántico. El mutante sobrevivió con `rc=0` / `24 passed`. La propiedad SÍ queda
  verificada — por `WITH CHECK (true)` —; lo que era falso es la afirmación sobre cuál
  mutante la verifica.

#### Scenario: ninguna FK nueva hacia una tabla de tenant es simple

- **GIVEN** el catálogo de constraints tras las migraciones
- **WHEN** se enumeran las FKs de las tablas nuevas hacia `collections`, `sources` o `area_folders`
- **THEN** todas son compuestas e incluyen `org_id`
- _Verificación pytest:_ `test_new_drive_sync_foreign_keys_are_composite_with_org_id`
  (`test_drive_sync_rls.py`) — test **EXISTENTE**, MUST extenderse a las dos tablas nuevas


### Requirement: la-politica-de-la-bitacora-no-lleva-clausula-TO-y-ata-al-rol-de-barrido-al-GUC

La política de aislamiento de las tablas de bitácora **MUST NOT** llevar cláusula `TO`.

Esto es contraintuitivo y por eso va normado en vez de comentado. Sin `TO`, la política alcanza
**también** al rol de barrido, y por lo tanto sus escrituras quedan **atadas al GUC de org**: el rol
de barrido puede escribir, pero **MUST NOT** poder escribir cross-tenant. Agregarle un `TO
<rol de aplicación>` "para ordenarla" tiene dos efectos, los dos malos: el rol de barrido deja de
estar alcanzado —y en una tabla nueva eso **reabre una fuga cross-tenant ya medida en este repo**— y
además su predicado deja de matchear, con lo cual el motor **deja de escribir la bitácora** sin que
ningún test de unidad con dobles lo note.

El scenario que lo fija MUST ser **ejecutable** y MUST matar **dos** mutantes distintos: el que
agrega `TO`, y el que olvida el `GRANT INSERT` sobre la tabla nueva. Una advertencia en prosa
**MUST NOT** considerarse cobertura de esta propiedad.

#### Scenario: el rol de barrido inserta con GUC y no inserta sin GUC

- **GIVEN** una conexión con el rol de barrido y `app.current_org_id = 'org-1'`
- **WHEN** inserta un evento de bitácora para `org-1`
- **THEN** la fila persiste
- **AND** la misma operación **sin** el GUC seteado falla o no persiste ninguna fila
- _Verificación pytest:_ `test_sweep_role_inserts_events_only_when_the_org_guc_is_set` — **EXISTENTE**
  (falla si la política recibe `TO`, y falla si falta el `GRANT INSERT`)

#### Scenario: el rol de barrido no puede escribir en otra org

- **GIVEN** una conexión con el rol de barrido y `app.current_org_id = 'org-1'`
- **WHEN** intenta insertar un evento con `org_id = 'org-2'`
- **THEN** el `INSERT` falla
- _Verificación pytest:_ `test_sweep_role_cannot_write_events_cross_tenant` — **EXISTENTE**

### Requirement: rls-en-las-tablas-nuevas-de-la-seleccion-de-consulta

La tabla nueva `conversation_scope_entries` (`design.md` D7) MUST tener `ENABLE ROW LEVEL
SECURITY` **y** `FORCE ROW LEVEL SECURITY`, y la política
`tenant_owner_isolation_conversation_scope_entries FOR ALL`, de aislamiento **de propietario**, con el
mismo predicado de dos ejes que `conversation_messages`: `org_id` **y** `owner_user_id` contra
`app.current_user_id`, con `USING` y `WITH CHECK`. El GRANT a `mobeats_app` MUST ser `SELECT,
INSERT, DELETE`, sin `UPDATE`: el alcance es inmutable (P5) y el GRANT lo impone.
Toda FK que cruce tablas de tenant MUST ser **compuesta** con `org_id`. La política MUST ser
**fail-closed**: sin los GUC seteados MUST devolver 0 filas, y MUST tolerar la cadena vacía que el GUC
devuelve en conexión de pool después del COMMIT (convertirla a `uuid` es fallar abierto hacia un 500).
La procedencia por turno es una columna de una tabla existente
(`conversation_messages.source_collection_ids`): MUST heredar la política de su tabla y MUST NOT
requerir una propia. La visibilidad de turnos **no** se impone por RLS (`design.md` D8: ocultar filas
por RLS rompería el borrado y la copia al compartir).

#### Scenario: la tabla de selección tiene RLS habilitada y forzada

- **GIVEN** las migraciones del cambio aplicadas
- **WHEN** se consulta `relrowsecurity` y `relforcerowsecurity` en `pg_class` para cada tabla nueva
- **THEN** ambas columnas son `true` para todas
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_query_scope_selection_tables_have_rls_enabled_and_forced`

#### Scenario: otro dueño de la misma organización no ve las entradas

- **GIVEN** dos personas de la misma organización, cada una con una conversación de selección
- **WHEN** cada una lee la tabla de entradas con el rol de app y sus propios GUC
- **THEN** cada una ve sólo las entradas de sus propias conversaciones
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación; requiere
  Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_selection_entries_are_isolated_by_owner_within_an_org`

#### Scenario: un INSERT con un dueño ajeno es rechazado por el WITH CHECK

- **GIVEN** una sesión con los GUC de la persona A
- **WHEN** se intenta insertar una entrada con `owner_user_id` de la persona B
- **THEN** el `INSERT` falla
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_selection_entry_insert_with_a_foreign_owner_is_rejected`

#### Scenario: el rol de app no tiene UPDATE sobre la tabla de selección

- **GIVEN** las migraciones aplicadas
- **WHEN** se consulta `has_table_privilege('mobeats_app', 'conversation_scope_entries', 'UPDATE')`
- **THEN** es `false`, y los privilegios `SELECT`, `INSERT` y `DELETE` son `true`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_app_role_grant_on_scope_entries_has_no_update`

#### Scenario: sin GUC, las tablas nuevas devuelven 0 filas

- **GIVEN** entradas sembradas para `org-1`
- **AND** una conexión con el rol de app sin `app.current_org_id` ni `app.current_user_id`, y luego
  con los dos en cadena vacía
- **WHEN** se ejecuta un `SELECT count(*)` sobre cada tabla nueva
- **THEN** retorna `0` en los dos casos y no lanza excepción
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_query_scope_selection_tables_fail_closed_without_guc`

#### Scenario: ninguna FK nueva hacia una tabla de tenant es simple

- **GIVEN** el catálogo de constraints tras las migraciones
- **WHEN** se enumeran las FKs de las tablas nuevas hacia `conversations`, `areas` o `collections`
- **THEN** todas son compuestas e incluyen `org_id` en ambos lados
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_query_scope_selection_foreign_keys_are_composite_with_org_id`

### Requirement: rls-en-las-tablas-del-catalogo-de-clientes

Las cuatro tablas nuevas de `client-catalog-extraction` MUST tener `ENABLE ROW LEVEL SECURITY` **y**
`FORCE ROW LEVEL SECURITY`, y una política `tenant_isolation_*` por `org_id` con el predicado
`org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid`, sin cláusula `TO`. Toda FK
hacia `sources` o `clients` MUST ser **compuesta** con `org_id` (la FK de `clients.org_id` a `orgs(id)`
es la propia clave de tenant y queda simple). El rol de app (`mobeats_app`)
MUST tener `GRANT` de DML sobre las cuatro y MUST NOT tener `BYPASSRLS`. Sin GUC, las tablas MUST
devolver 0 filas sin lanzar excepción, también con la cadena vacía que el GUC deja tras un COMMIT en
conexión de pool.

#### Scenario: las cuatro tablas tienen RLS habilitada y forzada

- **GIVEN** la migración del cambio aplicada
- **WHEN** se consulta `relrowsecurity` y `relforcerowsecurity` en `pg_class` para cada tabla
- **THEN** ambas son `true` para las cuatro
- _Verificación pytest (integración):_ `test_client_catalog_tables_have_rls_enabled_and_forced`

#### Scenario: sin GUC o con GUC vacío devuelven 0 filas

- **GIVEN** filas sembradas en las cuatro tablas para `org-1`, y una conexión con el rol de app sin GUC y otra con `app.current_org_id = ''`
- **WHEN** se ejecuta `SELECT count(*)` sobre cada tabla
- **THEN** retorna `0` y no lanza excepción
- _Verificación pytest (integración):_ `test_client_catalog_tables_fail_closed_without_guc`

#### Scenario: la política filtra por org y el WITH CHECK rechaza una org ajena

- **GIVEN** filas para `org-1` y `org-2`, y sesión con el GUC de `org-1`
- **WHEN** se lee cada tabla y se intenta insertar un vínculo con `org_id = org-2`
- **THEN** la lectura devuelve solo `org-1` y el `INSERT` falla
- _Verificación pytest (integración, mutación obligatoria `WITH CHECK (true)`):_ `test_client_catalog_rls_filters_by_org_and_rejects_foreign_inserts`

#### Scenario: ninguna FK nueva hacia una tabla de tenant es simple

- **GIVEN** el catálogo de constraints tras la migración
- **WHEN** se enumeran las FKs de las cuatro tablas hacia `sources` y `clients`
- **THEN** todas son compuestas e incluyen `org_id`
- _Verificación pytest (integración):_ `test_client_catalog_foreign_keys_are_composite_with_org_id`
