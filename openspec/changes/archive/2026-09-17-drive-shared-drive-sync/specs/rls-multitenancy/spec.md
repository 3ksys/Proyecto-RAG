# Delta for rls-multitenancy

Base: `openspec/specs/rls-multitenancy/spec.md`. El requirement `rls-en-las-tablas-nuevas-del-mvp1`
(`:263`) enumera las tablas de **ese** cambio y no se toca; este delta agrega el requirement
equivalente para las tablas que introduce el sync de Drive.

## ADDED Requirements

### Requirement: rls-en-las-tablas-nuevas-del-sync-de-drive

Toda tabla nueva que este cambio introduzca y que contenga datos de tenant MUST tener
`ENABLE ROW LEVEL SECURITY` **y** `FORCE ROW LEVEL SECURITY`, y una política de aislamiento por
`org_id` con el mismo predicado que las existentes. Toda FK que cruce tablas de tenant MUST ser
**compuesta** con `org_id`. El conjunto mínimo de tablas alcanzadas es: el cursor por corpus de
Drive y el estado por archivo de Drive.

Las columnas nuevas sobre tablas existentes (`driveId`/`folderId` de la carpeta vinculada, identidad
de archivo de la fuente) MUST heredar la política de su tabla y MUST NOT requerir una política
propia.

Las tablas nuevas MUST ser **fail-closed**: sin `app.current_org_id` seteado, MUST devolver 0 filas
en vez de lanzar excepción o devolver todo.

> Supuesto explícito: los nombres de tabla no se fijan acá. `sdd-design` los define; lo normativo es
> la **propiedad** (RLS habilitada y forzada, política por `org_id`, FKs compuestas, fail-closed),
> no el identificador.

#### Scenario: toda tabla nueva de Drive tiene RLS habilitada y forzada

- **GIVEN** las migraciones del cambio aplicadas
- **WHEN** se consulta `relrowsecurity` y `relforcerowsecurity` en `pg_class` para cada tabla nueva del sync
- **THEN** ambas columnas son `true` para todas
- _Verificación pytest:_ `test_new_drive_sync_tables_have_rls_enabled_and_forced` — **a crear**

#### Scenario: sin GUC de org, las tablas nuevas devuelven 0 filas

- **GIVEN** filas sembradas de estado por archivo para `org-1`
- **AND** una conexión con el rol de app **sin** `app.current_org_id` seteado
- **WHEN** se ejecuta un `SELECT count(*)` sobre esa tabla
- **THEN** retorna `0` y no lanza excepción
- _Verificación pytest:_ `test_new_drive_sync_tables_fail_closed_without_guc` — **a crear**

#### Scenario: la política filtra el estado por archivo por org_id

- **GIVEN** filas de estado por archivo para `org-1` y `org-2`
- **AND** sesión con `SET app.current_org_id = 'org-1'`
- **WHEN** se ejecuta un `SELECT` con el rol de app
- **THEN** retorna SOLO las filas de `org-1`
- _Verificación pytest:_ `test_rls_drive_file_state_filtered_by_org` — **a crear**

#### Scenario: ninguna FK nueva hacia una tabla de tenant es simple

- **GIVEN** el catálogo de constraints tras las migraciones
- **WHEN** se enumeran las FKs de las tablas nuevas hacia `collections`, `sources` o `area_folders`
- **THEN** todas son compuestas e incluyen `org_id`
- _Verificación pytest:_ `test_new_drive_sync_foreign_keys_are_composite_with_org_id` — **a crear**
