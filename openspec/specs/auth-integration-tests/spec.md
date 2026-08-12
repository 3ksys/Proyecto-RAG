# Spec: auth-integration-tests

> **Capability:** `auth-integration-tests`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/auth-integration-tests/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `auth-integration-tests` |
| Change | `bloque-2-auth-rbac` |
| Tarea roadmap | B2.7 |
| Trazabilidad proposal | §What Changes §7 — "Tests (B2.7) — Strict TDD"; §Strict TDD en B2 |
| Decisiones resueltas | Strict TDD ACTIVO: test primero (RED → GREEN → REFACTOR) con pytest |
| ADR relacionados | ADR-001, ADR-002 |
| Archivos afectados | `apps/backend/tests/integration/test_auth_e2e.py` (nuevo), `tests/conftest.py` (fixtures compartidos) |
| Depende de | B2.3 (adaptador OIDC), B2.4 (middleware), B2.5 (RBAC), B2.6 (blacklist) |
| Habilita | Criterio de done de B2; corre en CI con `uv run pytest apps/backend/tests/integration/` |
| Modo testing | **Strict TDD — pytest** — tests de integración end-to-end del stack auth completo |

---

## Nota de testing (Strict TDD)

Esta capability define los **tests de integración end-to-end** del bloque B2. A diferencia de los unit tests de B2.3–B2.6 (que usan mocks/fakes), estos tests levantan el stack completo (o un subconjunto mínimo real):

- **Token firmado con clave de test** (RSA key pair generado en `conftest.py`, JWKS fake servido por `httpx.MockTransport` o un servidor ASGI de test)
- **Valkey real** vía `fakeredis` (async) o testcontainer (para TTL real)
- **FastAPI app de test** con el middleware y endpoints de test protegidos
- **Sin Keycloak real**: los tokens se generan directamente en los fixtures

Los tests MUST existir y fallar (RED) ANTES de que se implemente cada capability. El criterio de done de B2 requiere que `uv run pytest apps/backend/tests/` corra verde.

---

## Requirements

### Requirement: fixture-de-tokens-de-test

MUST existir un fixture de pytest en `apps/backend/tests/conftest.py` que genere tokens JWT firmados con una clave RSA de test, exponiendo el JWKS correspondiente. Este fixture es el contrato de test que permite a todos los integration tests de B2 operar sin Keycloak real.

#### Scenario: fixture genera token válido verificable con JWKS de test

- **GIVEN** el fixture `test_rsa_key_pair` que genera un par RSA de 2048 bits
- **AND** el fixture `jwks_server` que sirve el JWKS con la clave pública vía `httpx.MockTransport`
- **AND** el fixture `make_jwt_token(claims_dict)` que firma un JWT con la clave privada
- **WHEN** se genera un token con `make_jwt_token({"sub": "user-1", "org_id": "org-1", ...})`
- **THEN** el adaptador OIDC configurado con `jwks_uri` apuntando al `jwks_server` puede verificarlo exitosamente
- _Verificación pytest:_ `test_fixture_token_verifiable` — assert `isinstance(claims, Claims)` tras `await adapter.verify_token(token)`

#### Scenario: fixture expone make_jwt_token como función reutilizable

- **GIVEN** cualquier test de integración de B2
- **WHEN** el test usa el fixture `make_jwt_token`
- **THEN** puede generar tokens con claims custom, expiración custom, y firma con la clave de test, sin repetir la lógica de generación de tokens en cada test
- _Verificación:_ `make_jwt_token` acepta kwargs y genera tokens válidos; documentado en `conftest.py`

---

### Requirement: escenario-happy-path-200

Una request con token válido, no revocado, con el rol adecuado para la acción solicitada MUST llegar al handler y retornar HTTP 200.

#### Scenario: request con token válido y rol suficiente retorna 200

- **GIVEN** un token JWT válido: firma OK, `exp` futuro, `iss`/`aud` correctos, `jti` no en blacklist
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

---

### Requirement: escenario-token-expirado-401

Un token con `exp` en el pasado MUST resultar en HTTP 401 antes de llegar al handler.

#### Scenario: token expirado retorna 401

- **GIVEN** un token JWT con firma válida pero `exp = int(time.time()) - 3600` (expiró hace 1 hora)
- **WHEN** se hace `GET /protected/proj-test/resource` con el token expirado
- **THEN** la response es HTTP 401 con header `WWW-Authenticate: Bearer`
- **AND** el body JSON contiene `{"detail": "..."}` sin exponer stack trace
- **AND** el handler NO es invocado
- _Verificación pytest:_ `test_expired_token_returns_401` — fixture `expired_jwt_token`; assert `response.status_code == 401`

---

### Requirement: escenario-token-revocado-401

Un token que fue revocado (su `jti` está en la blacklist Valkey) MUST resultar en HTTP 401 incluso si la firma y el `exp` son válidos.

#### Scenario: token revocado retorna 401

- **GIVEN** un token JWT con firma válida y `exp` futuro
- **AND** su `jti` ya fue insertado en la blacklist via `await auth_port.revoke(jti, exp)` (flujo de logout)
- **WHEN** se hace `GET /protected/proj-test/resource` con el token revocado
- **THEN** la response es HTTP 401
- **AND** el body JSON contiene `{"detail": "..."}` (token revocado, sin revelar el jti)
- _Verificación pytest:_ `test_revoked_token_returns_401` — secuencia: `revoke(jti, future_exp)` → request con mismo token; assert `response.status_code == 401`

---

### Requirement: escenario-sin-permiso-403

Un token válido y no revocado, pero con rol insuficiente para la acción solicitada, MUST resultar en HTTP 403.

#### Scenario: viewer intentando WRITE retorna 403

- **GIVEN** un token JWT válido con `claims.roles = {"proj-test": "viewer"}`
- **WHEN** se hace `POST /protected/proj-test/resource` (acción WRITE) con ese token
- **THEN** la response es HTTP 403 con body `{"detail": "Forbidden"}`
- **AND** el body NO contiene el nombre del rol ni de la acción
- _Verificación pytest:_ `test_viewer_write_returns_403` — assert `response.status_code == 403`

#### Scenario: usuario sin membresía al proyecto retorna 403

- **GIVEN** un token JWT válido con `claims.project_ids = ("proj-A",)` (no incluye `proj-B`)
- **WHEN** se hace `GET /protected/proj-B/resource` con ese token
- **THEN** la response es HTTP 403
- _Verificación pytest:_ `test_non_member_project_returns_403` — assert `response.status_code == 403`

---

### Requirement: escenario-valkey-caido-fail-closed

Cuando Valkey no está disponible durante el procesamiento de una request, el sistema MUST rechazar la request con HTTP 401 (fail-closed, AD-002). MUST NOT retornar 200 asumiendo que el token no está revocado.

#### Scenario: Valkey caído retorna 401 (fail-closed)

- **GIVEN** un token JWT con firma válida y claims válidos (sería un 200 en condiciones normales)
- **AND** Valkey no disponible (la blacklist no puede consultarse)
- **WHEN** se hace `GET /protected/proj-test/resource` con ese token
- **THEN** la response es HTTP 401 (NO 200, NO 503)
- **AND** el body JSON contiene `{"detail": "..."}` indicando error de autenticación
- _Verificación pytest:_ `test_valkey_down_fail_closed_returns_401` — `fakeredis` configurado para lanzar `ConnectionError` en reads; assert `response.status_code == 401`

---

### Requirement: escenario-sin-header-authorization-401

Una request a un endpoint protegido sin header `Authorization` MUST retornar HTTP 401 antes de cualquier llamada a `AuthPort`.

#### Scenario: request sin Authorization a endpoint protegido retorna 401

- **GIVEN** un endpoint protegido `/protected/proj-test/resource`
- **WHEN** se hace `GET /protected/proj-test/resource` sin ningún header
- **THEN** la response es HTTP 401 con header `WWW-Authenticate: Bearer`
- _Verificación pytest:_ `test_no_auth_header_protected_endpoint_returns_401`

---

### Requirement: cobertura-de-tests-b2

Los tests de B2 (unit + integración) MUST lograr cobertura mínima del **90%** en los módulos de auth (`infrastructure/auth/`, `application/services/rbac.py`, `infrastructure/http/auth_middleware.py`). La cobertura se mide con `pytest-cov` y MUST reportarse en CI.

#### Scenario: uv run pytest corre verde en el stack de B2

- **GIVEN** todos los adaptadores, middleware, RBAC y blacklist implementados (B2.3–B2.6)
- **WHEN** se ejecuta `uv run pytest apps/backend/tests/ -v --tb=short`
- **THEN** todos los tests pasan con código 0
- **AND** no hay warnings de tests skipped por falta de fixtures
- _Verificación:_ `uv run pytest apps/backend/tests/ && echo "B2 TESTS PASSED"` muestra `B2 TESTS PASSED`

#### Scenario: cobertura mínima 90% en módulos de auth

- **GIVEN** los tests corriendo
- **WHEN** se ejecuta `uv run pytest apps/backend/tests/ --cov=mobeats_kb.infrastructure.auth --cov=mobeats_kb.application.services.rbac --cov=mobeats_kb.infrastructure.http --cov-fail-under=90`
- **THEN** retorna código 0 (cobertura >= 90%)
- _Verificación:_ incluido en el pipeline de CI como gate de calidad de B2
