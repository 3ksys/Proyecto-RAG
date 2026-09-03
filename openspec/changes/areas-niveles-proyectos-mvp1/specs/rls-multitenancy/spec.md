# Delta: rls-multitenancy

> **Cambio:** `areas-niveles-proyectos-mvp1`. **Este delta no es opcional ni condicional: lo
> obliga el rename por sí solo.** El scenario de `openspec/specs/rls-multitenancy/spec.md:46`
> exige que `SELECT tablename FROM pg_tables WHERE tablename IN ('users','projects','project_roles')`
> retorne **exactamente 3 filas**; con `projects → collections` retorna 1 y el requirement queda
> falso de forma verificable (ADR-040 Enmienda 1).
> **Secciones NO normativas de este delta:** `Notas de migración de tests`.
>
> **Para quien archive este delta:** la tabla de cabecera del spec vivo
> (`openspec/specs/rls-multitenancy/spec.md:19`) nombra `projects` y `project_roles` en su fila
> "Archivos afectados". No es un requirement, así que ningún bloque `MODIFIED` la alcanza, y por eso
> se deja dicho acá: al mergear, esa fila pasa a `tablas users`, `collections`, `role_grants`. Un
> encabezado que nombra dos tablas inexistentes es la misma clase de defecto que este delta arregla,
> sólo que fuera del alcance del mecanismo.

## RENAMED Requirements

### Requirement: tablas-usuarios-roles-proyectos → tablas-usuarios-y-colecciones

(Reason: `projects` pasa a `collections` y `project_roles` se retira — ADR-040 dec. 1 y 3. El
nombre viejo nombra dos tablas que dejan de existir.)
(Migration: el bloque completo reescrito vive en `## MODIFIED Requirements` bajo el nombre nuevo.
Los tests se reapuntan según `Notas de migración de tests`; ninguno se borra.)

### Requirement: politicas-rls-por-org-y-proyecto → politicas-rls-por-org-y-coleccion

(Reason: la palabra "proyecto" pasa a significar el agrupador personal del MVP1; la tabla que este
requirement protege es `collections`.)
(Migration: bloque completo en `## MODIFIED Requirements` bajo el nombre nuevo.)

### Requirement: areas-y-projects-area-id-con-rls → areas-y-collections-area-id-con-rls

(Reason: la columna `area_id` que este requirement exige vive en la tabla renombrada.)
(Migration: bloque completo en `## MODIFIED Requirements` bajo el nombre nuevo.)

---

## MODIFIED Requirements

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
- _Verificación pytest:_ `test_legacy_project_tables_are_gone` — **a crear**

#### Scenario: estructura de users coincide con la entidad User del dominio

- **GIVEN** la tabla `users` creada
- **WHEN** se inspecciona su DDL
- **THEN** tiene columnas: `id UUID PRIMARY KEY`, `org_id UUID NOT NULL`, `email TEXT NOT NULL UNIQUE`, `display_name TEXT NOT NULL`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
- _Verificación pytest:_ `test_users_table_schema` — test EXISTENTE, sin cambios

#### Scenario: collections conserva la forma que tenía projects

- **GIVEN** la tabla `collections` creada por la migración de rename
- **WHEN** se inspecciona su DDL
- **THEN** tiene `id UUID`, `org_id UUID NOT NULL`, `area_id UUID NULL` con FK compuesta `(area_id, org_id)`, y la clave compuesta `(id, org_id)` que sostiene las FKs compuestas de las tablas hijas
- _Verificación pytest:_ `test_collections_table_schema` — **a crear** (hereda la intención de `test_project_roles_table_schema`, que se retira)

---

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
- _Verificación pytest:_ `test_rls_collections_filtered_by_org_id` — **a crear** (reapuntado desde `test_rls_projects_filtered_by_org_id`)

#### Scenario: política RLS filtra role_grants por org_id

- **GIVEN** grants para usuarios de `org-1` y `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT * FROM role_grants` con el rol de app
- **THEN** retorna SOLO los grants de `org-1`
- _Verificación pytest:_ `test_rls_role_grants_filtered_by_org` — **a crear**, reapuntado desde `test_rls_project_roles_filtered_by_org` (`test_rls_multitenancy.py:421`)

---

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
- **THEN** `SELECT tableowner FROM pg_tables WHERE tablename IN ('users','collections','role_grants')` retorna, para las 3, un owner diferente al rol de app `mobeats_app`
- _Verificación pytest:_ `test_table_owner_is_not_app_role` — test EXISTENTE, **a modificar** (hoy consulta los nombres viejos)

---

### Requirement: aislamiento-cross-tenant

El comportamiento más crítico de RLS es que un usuario de `org-A` MUST NOT poder ver datos de
`org-B` bajo ninguna circunstancia cuando se conecta con el rol de app. Este requirement es el
test de regresión fundamental de seguridad multi-tenant. El vector de integridad que hoy se
verifica sobre `project_roles` MUST preservarse sobre `role_grants`, que tiene las **mismas FKs
compuestas** (`20260824_0003:113-119`): la propiedad probada es la de la FK compuesta, no la de la
tabla. Los tests CRITICAL MUST NOT borrarse sin reemplazo equivalente.
(Previously: el scenario de JOIN usaba `users JOIN project_roles`.)

#### Scenario: query cross-tenant no devuelve filas de otra org

- **GIVEN** `org-1` con 3 usuarios y `org-2` con 2 usuarios en la tabla `users`
- **AND** la app conectada con el rol `mobeats_app` (sin BYPASSRLS) y `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT count(*) FROM users`
- **THEN** retorna `3` (solo los usuarios de `org-1`, no los 2 de `org-2`)
- _Verificación pytest:_ `test_cross_tenant_isolation_users` — test EXISTENTE, sin cambios

#### Scenario: JOIN entre users y role_grants no filtra datos de otra org

- **GIVEN** registros en `role_grants` para `org-1` y `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se hace JOIN `users JOIN role_grants ON users.id = role_grants.user_id`
- **THEN** el resultado NO incluye ninguna fila de `org-2`
- _Verificación pytest:_ `test_cross_tenant_join_isolation` — test EXISTENTE (`test_rls_multitenancy.py:459`), **a reapuntar** de `project_roles` a `role_grants`

#### Scenario: un grant no puede referenciar una collection de otra org (vector CRITICAL)

- **GIVEN** un usuario de `org-1` y una collection de `org-2`
- **WHEN** se intenta `INSERT INTO role_grants (user_id, org_id, scope_type, collection_id)` con el usuario de `org-1`, `org_id='org-1'` y la collection de `org-2`
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(collection_id, org_id)`
- **AND** el mensaje de error MUST nombrar la constraint compuesta (`role_grants_user_id_org_id_fkey`
  o `role_grants_collection_id_org_id_fkey`), no "hubo una excepción": `role_grants` tiene un CHECK
  de forma, un CHECK de `scope_type`, un CHECK de `role` y dos índices únicos parciales, así que un
  INSERT mal armado tiene al menos cinco maneras de ser rechazado sin tocar el eje de organización
- **AND** un control POSITIVO con la misma forma de fila dentro de UNA sola org MUST insertar bien
  (y se revierte), o el rechazo no prueba nada sobre el cruce de organización
- _Verificación pytest:_ `test_role_grants_cross_tenant_collection_id_rejected` — **a crear**, reapuntado desde `test_project_roles_cross_tenant_project_id_rejected` (`test_rls_multitenancy.py:516`, rotulado CRITICAL integrity vector)

#### Scenario: un usuario de org-A no puede recibir un grant en el org de otra collection (vector CRITICAL)

- **GIVEN** un usuario de `org-A` y una collection de `org-B`
- **WHEN** se intenta insertar el grant con `org_id = 'org-B'`
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(collection_id, org_id)`
- **AND** el control positivo y el negativo MUST diferir en **exactamente un campo** —el
  `collection_id`— y el mensaje MUST nombrar `role_grants_collection_id_org_id_fkey`
- _Verificación pytest:_ `test_role_grants_org_a_user_cross_org_collection_rejected` — **a crear**, reapuntado desde `test_project_roles_org_a_user_cross_org_project_rejected` (`test_rls_multitenancy.py:564`, CRITICAL)

---

### Requirement: areas-y-collections-area-id-con-rls

MUST existir `areas (id, org_id, name, created_at)` con RLS habilitada y forzada, política por
`org_id`, y `UNIQUE (org_id, name)`. `collections` MUST tener `area_id uuid NULL` con FK compuesta
`(area_id, org_id)`. `role_grants` MUST tener `area_id uuid NULL` con FK compuesta y su constraint
de forma MUST cubrir las tres formas válidas (`org`/`area`/`collection`).
(Previously: la columna `area_id` se exigía sobre `projects`.)

#### Scenario: un área no puede referenciarse desde otra organización

- **GIVEN** un área de `org-1`
- **WHEN** se intenta `UPDATE collections SET area_id = <área de org-1> WHERE org_id = 'org-2'`
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(area_id, org_id)`
- _Verificación pytest:_ `test_collection_area_id_cannot_cross_org` — **a crear**, reapuntado desde `test_project_area_id_cannot_cross_org`

#### Scenario: un grant de área no puede tener también collection_id

- **GIVEN** un intento de insertar `role_grants(scope_type='area', area_id=<x>, collection_id=<y>)`
- **WHEN** se ejecuta el INSERT
- **THEN** PostgreSQL rechaza por `role_grants_scope_shape`
- _Verificación pytest:_ `test_area_grant_with_collection_id_also_set_is_rejected` — test EXISTENTE, sin cambios

#### Scenario: RLS aísla areas por organización

- **GIVEN** áreas de `org-1` y `org-2`
- **AND** el GUC de org seteado en `org-1`
- **WHEN** se hace `SELECT` sobre `areas`
- **THEN** solo aparecen las de `org-1`
- _Verificación pytest:_ `test_areas_isolated_by_org_guc` — test EXISTENTE, sin cambios

---

### Requirement: role-grants-alcance-polimorfico-org-area-collection-con-rls

MUST existir `role_grants (id, org_id, user_id, scope_type, collection_id, area_id, granted_at,
granted_by)` con `scope_type IN ('org','area','collection')`, FKs compuestas
`(user_id, org_id)`, `(collection_id, org_id)`, `(area_id, org_id)`, `(granted_by, org_id)`, y la
constraint `role_grants_scope_shape` que exige exactamente una de las tres columnas de alcance
poblada según `scope_type`. MUST tener RLS habilitada y forzada, con política por `org_id` igual al
patrón existente. MUST existir a lo sumo un grant de alcance `org` por usuario y a lo sumo un grant
por `(usuario, collection)` y por `(usuario, area)`, vía índices únicos parciales — no
`NULLS NOT DISTINCT`.

**La columna `role` MUST retirarse.** Es la persistencia del enum `Role` que ADR-040 dec. 3 retira,
y es el último lugar donde los 5 valores viven en el schema. Su `CHECK` sobre
`('org_admin','project_manager','analyst','qa','viewer','none')` MUST eliminarse con ella. Lo que
un grant otorga MUST expresarse en el eje nuevo —la sensibilidad concedida— y MUST NOT reintroducir
un valor de tier: una columna que vuelva a nombrar un rol ordenado recrearía la jerarquía que
§5.2 prohíbe.
(Previously: la tupla incluía la columna `role`, que persistía el enum de 5 valores.)

> **Supuesto explícito** (`sdd-design` decide la forma): dejo abierto si la sensibilidad concedida
> viaja como columna de `role_grants` o si el acceso de contenido se muda entero a la tabla dispersa
> de `level-access-grants` y `role_grants` queda solo como vínculo de alcance. Lo normativo acá es
> que **la columna `role` no sobrevive** y que su reemplazo no puede ser un tier.

#### Scenario: la columna role ya no existe

- **GIVEN** las migraciones aplicadas
- **WHEN** se inspecciona el DDL de `role_grants`
- **THEN** no existe una columna `role`
- **AND** no existe ningún `CHECK` que enumere `'org_admin'`, `'project_manager'`, `'analyst'`, `'qa'` o `'viewer'`
- _Verificación pytest:_ `test_role_grants_has_no_role_column` — **a crear**

#### Scenario: un grant de collection no puede cruzar de org

- **GIVEN** un usuario de `org-1` y una collection de `org-2`
- **WHEN** se intenta insertar `role_grants(user_id, org_id=org-1, scope_type='collection',
  collection_id=<de org-2>)`
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(collection_id, org_id)`
- _Verificación pytest (integración):_ `test_role_grant_collection_cannot_cross_org` — test EXISTENTE, sin cambios

#### Scenario: un segundo grant de alcance org para el mismo usuario es rechazado

- **GIVEN** un usuario con un grant de alcance `org`
- **WHEN** se intenta insertar un segundo grant de alcance `org` para el mismo usuario
- **THEN** PostgreSQL rechaza por el índice único parcial `role_grants_org_uq`
- _Verificación pytest:_ `test_second_org_scope_grant_for_same_user_rejected` — test EXISTENTE, **a modificar** (hoy distingue los dos grants por su `role`, `'org_admin'` vs `'viewer'`; sin esa columna la unicidad se prueba con dos inserts del mismo alcance)

#### Scenario: RLS aísla role_grants por organización

- **GIVEN** grants de `org-1` y `org-2`
- **AND** el GUC de org seteado en `org-1`
- **WHEN** se hace `SELECT` sobre `role_grants`
- **THEN** solo aparecen los de `org-1`
- _Verificación pytest:_ `test_role_grants_isolated_by_org_guc` — test EXISTENTE, sin cambios

---

## ADDED Requirements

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
- _Verificación pytest:_ `test_new_mvp1_tables_have_rls_enabled_and_forced` — **a crear**

#### Scenario: sin GUC de org, las tablas nuevas devuelven 0 filas (fail-closed)

- **GIVEN** filas sembradas en `level_access_grants` para `org-1`
- **AND** una conexión con el rol de app **sin** `app.current_org_id` seteado
- **WHEN** se ejecuta `SELECT count(*) FROM level_access_grants`
- **THEN** retorna `0` y no lanza excepción
- _Verificación pytest:_ `test_new_mvp1_tables_fail_closed_without_guc` — **a crear**

#### Scenario: ninguna FK nueva hacia una tabla de tenant es simple

- **GIVEN** el catálogo de constraints tras las migraciones
- **WHEN** se enumeran las FKs de las tablas nuevas hacia `users`, `areas`, `collections` o `conversations`
- **THEN** todas son compuestas e incluyen `org_id` en ambos lados
- _Verificación pytest:_ `test_new_mvp1_foreign_keys_are_composite_with_org_id` — **a crear**

---

## Notas de migración de tests (NO normativo)

Los 6 tests dedicados de `apps/backend/tests/integration/test_rls_multitenancy.py` **se reapuntan,
no se borran** (ADR-040 Enmienda 1, punto 2):

| Test actual | Línea | Destino |
|---|---|---|
| `test_project_roles_table_schema` | `:267` | `test_collections_table_schema` — verifica la forma de `collections` y sus FKs compuestas |
| `test_rls_project_roles_filtered_by_org` | `:421` | `test_rls_role_grants_filtered_by_org` |
| `test_project_roles_cross_tenant_project_id_rejected` (**CRITICAL**) | `:516` | `test_role_grants_cross_tenant_collection_id_rejected` |
| `test_project_roles_org_a_user_cross_org_project_rejected` (**CRITICAL**) | `:564` | `test_role_grants_org_a_user_cross_org_collection_rejected` |
| `test_cross_tenant_join_isolation` | `:459-464` | mismo nombre, JOIN sobre `role_grants` |
| Aserciones de conjunto de tablas | `:246`, `:322`, `:339`, `:376` | actualizar la lista de nombres |
| `test_project_area_id_cannot_cross_org` (`test_areas_provisioning.py:381`) | — | `test_collection_area_id_cannot_cross_org`, mismo cuerpo sobre `collections` |

**Un séptimo test se RETIRA, y no es un reapuntado disfrazado.**
`test_persisted_role_none_grants_no_access` (`test_rls_multitenancy.py:792`) aseveraba que el CHECK
de `project_roles.role` **acepta** el literal `'none'` — la mitad de persistencia del sexto miembro
del value object `Role`. Esa propiedad es **irrepresentable** en `role_grants`: su CHECK es
`role IN ('org_admin','project_manager','analyst','qa','viewer')` y nunca admitió `'none'`
(`20260824_0002:226-227`). No hay fila a la que moverlo: lo que desaparece es el sujeto de la
aserción, no sólo su tabla. Ningún requirement vivo lo citaba (verificado por grep sobre
`openspec/specs/`), así que no deja ningún MUST colgado. La mitad de autorización de la misma
afirmación —que un grant sin permiso es indistinguible de la ausencia de grant— la reemplaza el
modelo de permiso nombrado en PR2b.

**Un octavo control no está en esta tabla porque no es de esta capability.** La Migración 1 también
falsifica `conversation-persistence:220-229` (el índice de actividad pierde el eje de contenido de
su clave). Ese MUST tiene su propio delta en
`openspec/changes/areas-niveles-proyectos-mvp1/specs/conversation-persistence/spec.md`; se anota acá
porque el control que lo encontró es el de esta unidad.
