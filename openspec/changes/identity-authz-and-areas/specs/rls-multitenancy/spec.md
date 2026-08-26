# Delta for rls-multitenancy

> Trazabilidad: `design.md` §1.1 (S1, `role_grants`), §1.2 (S4, `areas`). D4: **multitenancy no se
> toca** — ninguna política existente cambia, `Claims.org_id` sigue `str`. Estas tablas son nuevas,
> no reemplazan `project_roles`.

## ADDED Requirements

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
