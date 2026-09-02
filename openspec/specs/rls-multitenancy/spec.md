# Spec: rls-multitenancy

> **Capability:** `rls-multitenancy`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/rls-multitenancy/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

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

### Requirement: tablas-usuarios-roles-proyectos

MUST existir las tablas `users`, `projects`, y `project_roles` en la base de datos `mobeats_kb`. El schema MUST mapear las entidades del dominio: `User` (`id`, `org_id`, `email`, `display_name`, `created_at`), `Project` (`id`, `org_id`, nombre), `ProjectRole` (`user_id`, `project_id`, `role`). Las migraciones MUST ser reproducibles y versionadas (Alembic o equivalente).

#### Scenario: tablas existen tras ejecutar las migraciones

- **GIVEN** la base de datos `mobeats_kb` con las migraciones aplicadas (`uv run alembic upgrade head` o equivalente)
- **WHEN** se consulta el catálogo de tablas
- **THEN** `SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename IN ('users','projects','project_roles')` retorna exactamente 3 filas
- _Verificación pytest:_ `test_tables_exist_after_migration` — conectar a Postgres de test, apply migration, assert 3 tablas presentes

#### Scenario: estructura de users coincide con la entidad User del dominio

- **GIVEN** la tabla `users` creada
- **WHEN** se inspecciona su DDL
- **THEN** tiene columnas: `id UUID PRIMARY KEY`, `org_id UUID NOT NULL`, `email TEXT NOT NULL UNIQUE`, `display_name TEXT NOT NULL`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
- _Verificación pytest:_ `test_users_table_schema` — `SELECT column_name, data_type FROM information_schema.columns WHERE table_name='users'`; assert columnas y tipos

#### Scenario: estructura de project_roles mapea la entidad ProjectRole

- **GIVEN** la tabla `project_roles` creada
- **WHEN** se inspecciona su DDL
- **THEN** tiene columnas: `user_id UUID REFERENCES users(id)`, `project_id UUID REFERENCES projects(id)`, `role TEXT NOT NULL CHECK(role IN ('org_admin','project_manager','analyst','qa','viewer','none'))`, y PK compuesta `(user_id, project_id)`
- _Verificación pytest:_ `test_project_roles_table_schema` — assert columnas, FK y CHECK constraint presentes

---

### Requirement: politicas-rls-por-org-y-proyecto

MUST habilitarse Row-Level Security (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) en las tablas `users`, `projects`, y `project_roles`. MUST existir políticas RLS que filtren por `org_id` (para `users` y `projects`) y por `project_id`/`org_id` (para `project_roles`). Las políticas MUST usar GUC de sesión (`current_setting('app.current_org_id', true)`) para obtener el tenant actual.

#### Scenario: RLS está habilitado en las tres tablas

- **GIVEN** las migraciones aplicadas
- **WHEN** se consulta `pg_tables` o `pg_class`
- **THEN** `SELECT tablename, rowsecurity FROM pg_tables WHERE tablename IN ('users','projects','project_roles')` muestra `rowsecurity = t` para las 3 tablas
- _Verificación pytest:_ `test_rls_enabled_on_tenant_tables` — assert `rowsecurity` es `true` para las 3 tablas

#### Scenario: política RLS filtra users por org_id

- **GIVEN** dos orgs: `org-1` y `org-2`, cada una con un usuario
- **AND** la conexión de la app configurada con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT id FROM users` con el rol de app (sin BYPASSRLS)
- **THEN** retorna SOLO el usuario de `org-1` (el de `org-2` NO aparece)
- _Verificación pytest:_ `test_rls_users_filtered_by_org_id`

#### Scenario: política RLS filtra projects por org_id

- **GIVEN** dos proyectos en `org-1` y un proyecto en `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT id FROM projects` con el rol de app
- **THEN** retorna los 2 proyectos de `org-1` y NO el de `org-2`
- _Verificación pytest:_ `test_rls_projects_filtered_by_org_id`

#### Scenario: política RLS filtra project_roles por org_id del proyecto

- **GIVEN** roles de proyecto para usuarios de `org-1` y `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT * FROM project_roles` con el rol de app
- **THEN** retorna SOLO los `project_roles` de proyectos que pertenecen a `org-1`
- _Verificación pytest:_ `test_rls_project_roles_filtered_by_org`

---

### Requirement: app-conecta-sin-bypassrls

El rol de base de datos con el que se conecta la aplicación (distinto del owner de las tablas) MUST tener `NOINHERIT` y MUST NOT tener `BYPASSRLS`. Esto garantiza que las políticas RLS se aplican a todas las queries de la app, cerrando el vector de fuga de R7.

#### Scenario: el rol de app no tiene BYPASSRLS

- **GIVEN** el rol `mobeats_app` (o el nombre configurado) creado por las migraciones
- **WHEN** se consulta los atributos del rol
- **THEN** `SELECT rolbypassrls FROM pg_roles WHERE rolname = 'mobeats_app'` retorna `f` (false)
- _Verificación pytest:_ `test_app_role_has_no_bypassrls` — assert `rolbypassrls == False`

#### Scenario: el owner de las tablas (superuser o migration role) NO es el rol de app

- **GIVEN** el esquema de base de datos creado
- **WHEN** se consulta el owner de las tablas
- **THEN** `SELECT tableowner FROM pg_tables WHERE tablename IN ('users','projects','project_roles')` retorna un owner diferente al rol de app `mobeats_app`
- _Verificación pytest:_ `test_table_owner_is_not_app_role`

---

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

El comportamiento más crítico de RLS es que un usuario de `org-A` MUST NOT poder ver datos de `org-B` bajo ninguna circunstancia cuando se conecta con el rol de app. Este requirement es el test de regresión fundamental de seguridad multi-tenant.

#### Scenario: query cross-tenant no devuelve filas de otra org

- **GIVEN** `org-1` con 3 usuarios y `org-2` con 2 usuarios en la tabla `users`
- **AND** la app conectada con el rol `mobeats_app` (sin BYPASSRLS) y `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta `SELECT count(*) FROM users`
- **THEN** retorna `3` (solo los usuarios de `org-1`, no los 2 de `org-2`)
- _Verificación pytest:_ `test_cross_tenant_isolation_users` — insert rows de 2 orgs; assert count = 3, no 5

#### Scenario: JOIN entre users y project_roles no filtra datos de otra org

- **GIVEN** registros en `project_roles` para `org-1` y `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se hace JOIN `users JOIN project_roles ON users.id = project_roles.user_id`
- **THEN** el resultado NO incluye ninguna fila de `org-2`
- _Verificación pytest:_ `test_cross_tenant_join_isolation` — assert que ninguna fila del resultado tiene `org_id != 'org-1'`

---

### Requirement: role-grants-alcance-polimorfico-org-area-collection-con-rls

MUST existir `role_grants (id, org_id, user_id, scope_type, collection_id, area_id, role,
granted_at, granted_by)` con `scope_type IN ('org','area','collection')`, FKs compuestas
`(user_id, org_id)`, `(collection_id, org_id)`, `(area_id, org_id)`, `(granted_by, org_id)`, y la
constraint `role_grants_scope_shape` que exige exactamente una de las tres columnas de alcance
poblada según `scope_type`. MUST tener RLS habilitada y forzada, con política por `org_id` igual al
patrón existente. MUST existir a lo sumo un grant de alcance `org` por usuario y a lo sumo un grant
por `(usuario, collection)` y por `(usuario, area)`, vía índices únicos parciales — no
`NULLS NOT DISTINCT`.

#### Scenario: un grant de collection no puede cruzar de org

- **GIVEN** un usuario de `org-1` y una collection de `org-2`
- **WHEN** se intenta insertar `role_grants(user_id, org_id=org-1, scope_type='collection',
  collection_id=<de org-2>)`
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(collection_id, org_id)`
- _Verificación pytest (integración):_ `test_role_grant_collection_cannot_cross_org`

#### Scenario: un segundo grant de alcance org para el mismo usuario es rechazado

- **GIVEN** un usuario con un grant `('org', NULL, NULL, 'org_admin')`
- **WHEN** se intenta insertar un segundo grant `('org', NULL, NULL, 'viewer')` para el mismo
  usuario
- **THEN** PostgreSQL rechaza por el índice único parcial `role_grants_org_uq`
- _Verificación pytest:_ `test_second_org_scope_grant_for_same_user_rejected`

#### Scenario: RLS aísla role_grants por organización

- **GIVEN** grants de `org-1` y `org-2`
- **AND** el GUC de org seteado en `org-1`
- **WHEN** se hace `SELECT` sobre `role_grants`
- **THEN** solo aparecen los de `org-1`
- _Verificación pytest:_ `test_role_grants_isolated_by_org_guc`

---

### Requirement: areas-y-projects-area-id-con-rls

MUST existir `areas (id, org_id, name, created_at)` con RLS habilitada y forzada, política por
`org_id`, y `UNIQUE (org_id, name)`. `projects` MUST ganar `area_id uuid NULL` con FK compuesta
`(area_id, org_id)`. `role_grants` MUST ganar `area_id uuid NULL` con FK compuesta y su constraint
de forma MUST extenderse a las tres formas válidas (`org`/`area`/`collection`).

#### Scenario: un área no puede referenciarse desde otra organización

- **GIVEN** un área de `org-1`
- **WHEN** se intenta `UPDATE projects SET area_id = <área de org-1> WHERE org_id = 'org-2'`
- **THEN** PostgreSQL rechaza por violación de la FK compuesta `(area_id, org_id)`
- _Verificación pytest:_ `test_project_area_id_cannot_cross_org`

#### Scenario: un grant de área no puede tener también collection_id

- **GIVEN** un intento de insertar `role_grants(scope_type='area', area_id=<x>, collection_id=<y>)`
- **WHEN** se ejecuta el INSERT
- **THEN** PostgreSQL rechaza por `role_grants_scope_shape`
- _Verificación pytest:_ `test_area_grant_with_collection_id_also_set_is_rejected`

#### Scenario: RLS aísla areas por organización

- **GIVEN** áreas de `org-1` y `org-2`
- **AND** el GUC de org seteado en `org-1`
- **WHEN** se hace `SELECT` sobre `areas`
- **THEN** solo aparecen las de `org-1`
- _Verificación pytest:_ `test_areas_isolated_by_org_guc`
