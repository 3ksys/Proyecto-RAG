# Delta for rls-multitenancy

Base: `openspec/specs/rls-multitenancy/spec.md`. El requirement
`rls-en-las-tablas-nuevas-del-sync-de-drive` **enumera** las tablas del sync, así que dos tablas
nuevas obligan a tocarlo: dejarlo como está sería un MUST que no alcanza a las tablas que este ciclo
introduce. El bloque `MODIFIED` se copia **completo** desde la spec viva y luego se edita; ningún
scenario se pierde.

> **Dos correcciones de estado, no de contenido, dentro del bloque copiado.** La spec viva marca sus
> cuatro verificadores como **a crear** y los cuatro **ya existen**, vivos en
> `apps/backend/tests/integration/test_drive_sync_rls.py`
> (`test_new_drive_sync_tables_have_rls_enabled_and_forced`,
> `test_new_drive_sync_tables_fail_closed_without_guc`,
> `test_rls_drive_file_state_filtered_by_org`,
> `test_new_drive_sync_foreign_keys_are_composite_with_org_id`). Se corrigen las marcas: un "a crear"
> sobre un test que existe es la misma familia de mentira que una cita rancia, en la otra dirección.

## MODIFIED Requirements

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

## ADDED Requirements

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
