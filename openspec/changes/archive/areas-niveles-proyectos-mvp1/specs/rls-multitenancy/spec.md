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
> se deja dicho acá: al mergear, esa fila pasa a `tablas users`, `collections`, `level_area_access`
> (**no** `role_grants`: la unidad 2b.4 la dropea en este mismo delta). Un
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
- _Verificación pytest:_ `test_legacy_project_tables_are_gone` (`test_rls_multitenancy.py:312`) — test EXISTENTE

#### Scenario: estructura de users coincide con la entidad User del dominio

- **GIVEN** la tabla `users` creada
- **WHEN** se inspecciona su DDL
- **THEN** tiene columnas: `id UUID PRIMARY KEY`, `org_id UUID NOT NULL`, `email TEXT NOT NULL UNIQUE`, `display_name TEXT NOT NULL`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
- _Verificación pytest:_ `test_users_table_schema` — test EXISTENTE, sin cambios

#### Scenario: collections conserva la forma que tenía projects

- **GIVEN** la tabla `collections` creada por la migración de rename
- **WHEN** se inspecciona su DDL
- **THEN** tiene `id UUID`, `org_id UUID NOT NULL`, `area_id UUID NULL` con FK compuesta `(area_id, org_id)`, y la clave compuesta `(id, org_id)` que sostiene las FKs compuestas de las tablas hijas
- _Verificación pytest:_ `test_collections_table_schema` (`test_rls_multitenancy.py:394`) — test EXISTENTE (hereda la intención de `test_project_roles_table_schema`, que se retira)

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
- _Verificación pytest:_ `test_rls_collections_filtered_by_org_id` (`test_rls_multitenancy.py:734`) — test EXISTENTE (reapuntado desde `test_rls_projects_filtered_by_org_id`)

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
- **THEN** `SELECT tableowner FROM pg_tables WHERE tablename IN ('orgs','users','collections','level_area_access')` retorna, para las 4, un owner diferente al rol de app `mobeats_app`
- _Verificación pytest:_ `test_table_owner_is_not_app_role` (`test_rls_multitenancy.py:691`) — test EXISTENTE, ya modificado. El conjunto NO puede incluir `role_grants`: la unidad 2b.4 dropea esa tabla en este mismo delta, y una aserción de conjunto sobre una tabla inexistente se pone roja sin que nada esté mal. El tercer nombre lo hereda `level_area_access`, y `orgs` entra porque es la otra tabla de tenant que este módulo cubre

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
- _Verificación pytest:_ `test_cross_tenant_join_isolation` (`test_rls_multitenancy.py:802`) — test EXISTENTE. Su segundo salto NO va a `level_area_access`: esa tabla no tiene `user_id` (su sujeto es un Nivel o la marca Admin), así que el JOIN por `user_id` no es expresable sobre ella. El eje que el modelo nuevo SÍ tiene es `users.level_id → area_levels.id`, que son dos tablas de tenant con dos políticas independientes: la misma propiedad, expresable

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

---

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

---

## REMOVED Requirements

### Requirement: role-grants-alcance-polimorfico-org-area-collection-con-rls

(Reason: PR2b **dropea la tabla `role_grants`** (`design.md:223-224`, Decisión 4 de `tasks.md`).
Este bloque estaba escrito como `MODIFIED` —retirar la columna `role` y conservar la tabla como
vínculo de alcance—, y ese supuesto quedó superado: el acceso de contenido se mudó ENTERO a la
tabla dispersa `level_area_access`, exactamente la primera de las dos ramas que el propio
"Supuesto explícito" de este requirement dejaba abierta. Un requirement que exige la forma de una
tabla inexistente es un MUST colgado, y un `MODIFIED` que describe su DDL mientras la migración la
borra es la contradicción interna que este delta existe para evitar.)

(Migration: el eje de **contenido** lo reemplaza
`grants-de-contenido-dispersos-por-sujeto-area-sensibilidad` (`level-access-grants`); el eje de
**capacidad** lo reemplaza `autorizacion-por-sujeto-y-permiso-nombrado` (`rbac-authorization`); las
propiedades de RLS y de FK compuesta las hereda `rls-en-las-tablas-nuevas-del-mvp1`, en este mismo
delta, que las exige para las 4 tablas nuevas — entre ellas `level_area_access`. Ningún escenario
pierde su verificación:

| Escenario retirado | Destino |
|---|---|
| la columna `role` ya no existe | **Subsumido, y su test se rebautiza.** Con la tabla borrada, `test_role_grants_has_no_role_column` sería VACUO —"la columna no existe" es trivialmente cierto cuando la tabla no existe, y un test que no puede fallar es la clase de defecto que este ciclo ya midió tres veces. Lo reemplaza `test_role_grants_table_is_gone` (unidad 2b.4), que asevera la ausencia de la TABLA y sí puede fallar |
| un grant de collection no puede cruzar de org | **Reapuntado** a `level_area_access` como `test_level_area_access_cross_org_area_rejected` (unidad 2b.2) |
| un segundo grant de alcance org para el mismo usuario es rechazado | **Retirado con su sujeto.** No hay alcance `org` en el modelo nuevo: el sujeto Admin es una fila de `level_area_access` con `subject_kind='admin'`, y su unicidad la garantiza `level_area_access_admin_uq`, cubierto por `test_new_mvp1_tables_have_rls_enabled_and_forced` y por el CHECK de forma (`test_level_area_access_rejects_a_row_whose_subject_shape_is_wrong`) |
| RLS aísla `role_grants` por organización | **Subsumido** por `rls-en-las-tablas-nuevas-del-mvp1` §"toda tabla de tenant nueva tiene RLS habilitada y forzada" y §"sin GUC de org, las tablas nuevas devuelven 0 filas", que cubren `level_area_access` |

La prohibición normativa **sobrevive y se endurece**: el reemplazo MUST NOT reintroducir ninguna
columna que nombre un tier ordenado. `level_area_access.sensitivity` es un literal de carpeta, no
un rango: `P`, `R` y `C` son booleanos independientes y el resolver los UNE sin compararlos.)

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
- _Verificación pytest:_ `test_rls_level_area_access_filtered_by_org` (`test_rls_multitenancy.py:746`) — test EXISTENTE. Es el SEGUNDO salto del reapuntado (Decisión 4): `test_rls_project_roles_filtered_by_org` → `test_rls_role_grants_filtered_by_org` (PR1) → este nombre en PR2b, cuando la unidad 2b.4 **dropea `role_grants`**. El escenario no podía quedarse en `role_grants`: este mismo delta borra la tabla, así que un MUST sobre ella sería un contrato vivo sobre un sujeto inexistente

#### Scenario: ninguna FK nueva hacia una tabla de tenant es simple

- **GIVEN** el catálogo de constraints tras las migraciones
- **WHEN** se enumeran las FKs de las tablas nuevas hacia `users`, `areas`, `collections` o `conversations`
- **THEN** todas son compuestas e incluyen `org_id` en ambos lados
- _Verificación pytest:_ `test_new_mvp1_foreign_keys_are_composite_with_org_id` (`test_mvp1_access_model.py:209`) — test EXISTENTE

---

## Notas de migración de tests (NO normativo)

Los 6 tests dedicados de `apps/backend/tests/integration/test_rls_multitenancy.py` **se reapuntan,
no se borran** (ADR-040 Enmienda 1, punto 2):

| Test actual | Línea | Destino |
|---|---|---|
| `test_project_roles_table_schema` | `:267` | `test_collections_table_schema` — verifica la forma de `collections` y sus FKs compuestas |
| `test_rls_project_roles_filtered_by_org` | `:421` | PR1: `test_rls_role_grants_filtered_by_org` → **PR2b (2b.4)**: `test_rls_level_area_access_filtered_by_org` (`:746`). El primer destino murió con la tabla: la unidad 2b.4 dropea `role_grants` |
| `test_project_roles_cross_tenant_project_id_rejected` (**CRITICAL**) | `:516` | PR1: `test_role_grants_cross_tenant_collection_id_rejected` → **PR2b (2b.2)**: `test_level_area_access_cross_org_subject_level_rejected` |
| `test_project_roles_org_a_user_cross_org_project_rejected` (**CRITICAL**) | `:564` | PR1: `test_role_grants_org_a_user_cross_org_collection_rejected` → **PR2b (2b.2)**: `test_level_area_access_cross_org_area_rejected` |
| `test_cross_tenant_join_isolation` | `:459-464` | mismo nombre (`:802`), JOIN sobre `users.level_id → area_levels.id`. NO sobre `role_grants` (dropeada) ni sobre `level_area_access` (no tiene `user_id`) |
| Aserciones de conjunto de tablas | `:246`, `:322`, `:339`, `:376` | actualizar la lista de nombres |
| `test_project_area_id_cannot_cross_org` | — | `test_collection_area_id_cannot_cross_org` (`test_areas_provisioning.py:281`), mismo cuerpo sobre `collections` |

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
