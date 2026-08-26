# Delta for auth-integration-tests

> Trazabilidad: `design.md` §5 (rediseño de revocación, S2). Los dos requirements de esta capability
> que dependían de la blacklist Valkey/`jti` quedan sin mecanismo — se retiran. El resto de la
> capability (fixtures de tokens, happy path, 401 por token expirado, 403 por rol/membresía, sin
> header) sigue vigente sin cambios de fondo; solo se corrige la mención cosmética a "jti no en
> blacklist" que quedaba en el GIVEN del happy path.

## REMOVED Requirements

### Requirement: escenario-token-revocado-401

(Reason: dependía de `AuthPort.revoke(jti, exp)` + la blacklist Valkey, ambos retirados —
`jwt-revocation` §insercion-en-blacklist-con-ttl. Google no emite `jti` estable, y el logout ya no
tiene una llamada de revocación server-side por defecto que este escenario pueda ejercitar.)
(Migration: la propiedad "revocar invalida el próximo request" la cubre ahora
`identity-provisioning` §revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist —
`test_deactivating_user_blocks_next_request_without_logout` y
`test_tokens_valid_from_invalidates_older_iat_tokens` — vía `status`/`tokens_valid_from`, una acción
de ADMIN, no un endpoint de logout.)

### Requirement: escenario-valkey-caido-fail-closed

(Reason: no queda ninguna dependencia de Valkey en el camino de autenticación — la blacklist que
esta escaneario ejercitaba fue retirada.)
(Migration: la propiedad fail-closed se conserva y cambia de sujeto — "si Postgres no responde
durante la resolución de identidad, propaga y da 401" (`identity-provisioning`, `design.md` §5). Al
cierre de este batch **no existe un test que ejercite esa caída de Postgres específicamente sobre
HTTP** — es una brecha declarada, no una migración 1:1; ver el reporte de apply de
identity-authz-and-areas Fase 4 para el detalle.)

## MODIFIED Requirements

### Requirement: escenario-happy-path-200

Una request con token válido, no revocado, con el rol adecuado para la acción solicitada MUST
llegar al handler y retornar HTTP 200.

**(Previamente: el GIVEN citaba `jti` no en blacklist como parte de la condición de validez — ya no
aplica, `jti` es opcional y no hay blacklist que consultar.)**

#### Scenario: request con token válido y rol suficiente retorna 200

- **GIVEN** un token JWT válido: firma OK, `exp` futuro, `iat` presente, `iss`/`aud` correctos
- **AND** `claims.roles = {"proj-test": "analyst"}` y se accede a `proj-test` con `Action.READ`
- **WHEN** se hace `GET /protected/proj-test/resource` con `Authorization: Bearer <valid_token>`
- **THEN** la response es HTTP 200
- **AND** el handler recibe los `Claims` correctamente inyectados
- _Verificación pytest:_ `test_valid_token_with_sufficient_role_returns_200` — assert `response.status_code == 200`

#### Scenario: claims correctos están accesibles en el handler tras auth

- **GIVEN** el mismo token válido del escenario anterior
- **WHEN** el handler devuelve `request.state.claims` como JSON
- **THEN** el body de la response contiene `{"sub": "user-1", "org_id": "org-1", "roles": {"proj-test": "analyst"}, ...}`
- _Verificación pytest:_ `test_claims_accessible_in_handler` — endpoint de test que retorna claims; assert campos

### Requirement: cobertura-de-tests-b2

Los tests de B2 (unit + integración) MUST lograr cobertura mínima del **90%** en los módulos de auth
(`infrastructure/auth/`, `application/services/rbac.py`, `infrastructure/http/auth_middleware.py`).
La cobertura se mide con `pytest-cov` y MUST reportarse en CI.

**(Previamente: el escenario citaba "blacklist implementados (B2.3–B2.6)" entre las dependencias —
la blacklist ya no existe; la cobertura de auth ahora incluye la resolución de identidad en
Postgres, no la blacklist Valkey.)**

#### Scenario: uv run pytest corre verde en el stack de B2

- **GIVEN** todos los adaptadores, middleware y RBAC implementados
- **WHEN** se ejecuta `uv run pytest apps/backend/tests/ -v --tb=short`
- **THEN** todos los tests pasan con código 0
- **AND** no hay warnings de tests skipped por falta de fixtures
- _Verificación:_ `uv run pytest apps/backend/tests/ && echo "B2 TESTS PASSED"` muestra `B2 TESTS PASSED`

#### Scenario: cobertura mínima 90% en módulos de auth

- **GIVEN** los tests corriendo
- **WHEN** se ejecuta `uv run pytest apps/backend/tests/ --cov=mobeats_kb.infrastructure.auth --cov=mobeats_kb.application.services.rbac --cov=mobeats_kb.infrastructure.http --cov-fail-under=90`
- **THEN** retorna código 0 (cobertura >= 90%)
