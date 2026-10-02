# Delta for rls-multitenancy

Base: `openspec/specs/rls-multitenancy/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril
Grande: migración + RLS nueva). Los nombres de tabla los fija `design.md`; lo normativo es la
**propiedad**, igual que en `rls-en-las-tablas-nuevas-del-mvp1`.

`rls-en-las-tablas-nuevas-del-mvp1` y `rls-en-las-tablas-nuevas-del-sync-de-drive` **no cambian**:
cada uno enumera las tablas de **su** cambio.

C3 de la propuesta, declarado: la RLS **no** impone la revocación retroactiva de §5.6 —chunks y
sources sólo filtran por org (`b3c4d5e6f7a8:116-136`) y la RLS de conversaciones es por dueño—. El
ocultamiento de turnos es de aplicación, en lectura
(`conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`),
por decisión de `design.md` D8 (filtro de repositorio, no RLS).

## ADDED Requirements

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
