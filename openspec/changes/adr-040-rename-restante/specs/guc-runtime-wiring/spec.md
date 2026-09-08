# Delta for guc-runtime-wiring

## MODIFIED Requirements

### Requirement: validacion-org-id-uuid-en-el-borde

El `org_id` de los `Claims` MUST ser validado como UUID v4 válido en el borde antes del cast
`::uuid` de la política RLS. Si no parsea, la dependency MUST rechazar con HTTP 401. MUST NOT dejar
que un `org_id` inválido llegue al SQL.
(Previously: el escenario ilustraba con `POST /projects/{id}/sources`.)

#### Scenario: org_id no-uuid en el token retorna 401 (no 500)

- **GIVEN** un JWT válido (firma OK, exp futuro, RBAC OK) con `org_id = "org-abc-no-uuid"`
- **WHEN** se hace `POST /collections/{id}/sources` con ese token
- **THEN** HTTP 401, body `application/problem+json` con `"status": 401`
- **AND** Postgres NEVER recibe un statement con `org-abc-no-uuid` como parámetro
- _Verificación pytest:_ `test_invalid_org_id_returns_401_not_500`
