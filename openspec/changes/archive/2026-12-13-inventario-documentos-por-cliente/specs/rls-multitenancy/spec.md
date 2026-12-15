# Delta: rls-multitenancy

> **Change:** `inventario-documentos-por-cliente` (diseño D5). Cuatro tablas nuevas de tenant:
> catálogo de clientes, alias, vínculo fuente↔cliente y estado de extracción. Mismo patrón que
> `rls-en-las-tablas-nuevas-del-sync-de-drive`.

## ADDED Requirements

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
- _Verificación pytest (integración):_ `test_client_catalog_tables_have_rls_enabled_and_forced` — **a crear**

#### Scenario: sin GUC o con GUC vacío devuelven 0 filas

- **GIVEN** filas sembradas en las cuatro tablas para `org-1`, y una conexión con el rol de app sin GUC y otra con `app.current_org_id = ''`
- **WHEN** se ejecuta `SELECT count(*)` sobre cada tabla
- **THEN** retorna `0` y no lanza excepción
- _Verificación pytest (integración):_ `test_client_catalog_tables_fail_closed_without_guc` — **a crear**

#### Scenario: la política filtra por org y el WITH CHECK rechaza una org ajena

- **GIVEN** filas para `org-1` y `org-2`, y sesión con el GUC de `org-1`
- **WHEN** se lee cada tabla y se intenta insertar un vínculo con `org_id = org-2`
- **THEN** la lectura devuelve solo `org-1` y el `INSERT` falla
- _Verificación pytest (integración, mutación obligatoria `WITH CHECK (true)`):_ `test_client_catalog_rls_filters_by_org_and_rejects_foreign_inserts` — **a crear**

#### Scenario: ninguna FK nueva hacia una tabla de tenant es simple

- **GIVEN** el catálogo de constraints tras la migración
- **WHEN** se enumeran las FKs de las cuatro tablas hacia `sources` y `clients`
- **THEN** todas son compuestas e incluyen `org_id`
- _Verificación pytest (integración):_ `test_client_catalog_foreign_keys_are_composite_with_org_id` — **a crear**
