# Spec: oidc-jwks-validation

> **Capability:** `oidc-jwks-validation`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/oidc-jwks-validation/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `oidc-jwks-validation` |
| Change | `bloque-2-auth-rbac` |
| Tarea roadmap | B2.3 |
| Trazabilidad proposal | §What Changes §3 — "AuthPort + adaptador OIDC" |
| Decisiones resueltas | G1 (Keycloak local / Cognito AWS vía OIDC); ADR-002 (tokens de vida corta, validación estricta) |
| ADR relacionados | ADR-001 (FastAPI Python), ADR-002 (JWT blacklist fail-closed), ADR-011 (NO deps externas de IdP en dominio) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/auth/oidc_adapter.py` (nuevo), `ports/auth_port.py` (existente — sin cambios) |
| Habilita | B2.4 (middleware consume `verify_token()`), B2.6 (blacklist consulta el adaptador) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_oidc_adapter.py` |

---

## Nota de testing (Strict TDD)

Esta capability es **código de aplicación Python**. Los tests MUST escribirse ANTES de la implementación (RED → GREEN → REFACTOR). Los escenarios se verifican con `uv run pytest`. El adaptador MUST ser testeable con:
- Un JWKS fake (dict en memoria con una clave RSA de test generada con `cryptography` o `python-jose`)
- Tokens firmados con la clave de test (generados en los fixtures)
- Sin necesidad de levantar Keycloak para los unit tests

---

## Requirements

### Requirement: descarga-y-cacheo-de-jwks

El adaptador OIDC MUST descargar las claves públicas del IdP desde el endpoint JWKS (`{issuer}/.well-known/jwks.json` o la URL configurada) en el primer uso y cachearlas en memoria. El adaptador MUST soportar rotación de claves: si el `kid` del token no se encuentra en el cache, MUST intentar un refresh del JWKS antes de rechazar el token. El endpoint JWKS MUST ser configurable vía parámetro de construcción del adaptador (no hardcodeado).

#### Scenario: JWKS se descarga y cachea en el primer verify_token

- **GIVEN** un adaptador OIDC instanciado con `jwks_uri` apuntando a un servidor fake
- **AND** el servidor JWKS fake retorna una clave pública RSA válida
- **WHEN** se llama `await adapter.verify_token(valid_token)` por primera vez
- **THEN** el adaptador realiza exactamente 1 request HTTP al endpoint JWKS
- **AND** en llamadas subsecuentes con el mismo `kid`, NO realiza requests adicionales al JWKS
- _Verificación pytest:_ `test_jwks_cached_after_first_call` — usa `httpx.MockTransport` o `respx` para contar requests al JWKS endpoint; assert que el contador de requests es 1 tras dos llamadas `verify_token` con mismo `kid`

#### Scenario: kid desconocido dispara refresh del JWKS

- **GIVEN** un adaptador con el JWKS cacheado (clave `kid=A`)
- **WHEN** llega un token con `kid=B` (clave nueva, no en cache)
- **THEN** el adaptador realiza un nuevo request al endpoint JWKS para refrescar el cache
- **AND** si `kid=B` está en el JWKS refrescado, la validación continúa normalmente
- _Verificación pytest:_ `test_unknown_kid_triggers_jwks_refresh` — fixture de JWKS que en segundo request retorna clave `kid=B`; assert que el token con `kid=B` es validado exitosamente tras el refresh

#### Scenario: JWKS refresh falla y el token es rechazado

- **GIVEN** un adaptador con cache de un `kid` conocido
- **WHEN** llega un token con `kid` desconocido Y el servidor JWKS no responde (timeout / error)
- **THEN** `verify_token()` lanza `AuthenticationError` (o equivalente) con mensaje indicando fallo de JWKS
- _Verificación pytest:_ `test_jwks_refresh_failure_raises_auth_error` — mock del JWKS endpoint que lanza `httpx.ConnectError`; assert `pytest.raises(AuthenticationError)`

---

### Requirement: validacion-de-firma-jwt

El adaptador MUST validar la firma criptográfica del JWT usando la clave pública del JWKS. Un token con firma inválida (firmado con una clave distinta, o manipulado después de firmarse) MUST ser rechazado con una excepción que resulte en HTTP 401 en el middleware.

#### Scenario: token con firma válida es aceptado

- **GIVEN** un token JWT firmado con la clave privada RSA de test (`RS256`)
- **AND** el JWKS contiene la clave pública correspondiente
- **WHEN** se llama `await adapter.verify_token(valid_token)`
- **THEN** retorna un objeto `Claims` con los campos `sub`, `org_id`, `project_ids`, `roles`, `jti`, `exp` correctamente populados
- _Verificación pytest:_ `test_valid_token_returns_claims` — fixture `valid_jwt_token`; assert `isinstance(claims, Claims)` y `claims.sub == expected_sub`

#### Scenario: token con firma inválida es rechazado con 401

- **GIVEN** un token JWT con payload válido pero firmado con una clave RSA diferente
- **WHEN** se llama `await adapter.verify_token(tampered_token)`
- **THEN** lanza `AuthenticationError` con código HTTP 401
- _Verificación pytest:_ `test_invalid_signature_raises_401` — genera token firmado con clave 2, JWKS tiene clave 1; assert `pytest.raises(AuthenticationError)`

#### Scenario: alg=none es rechazado explícitamente

- **GIVEN** un token JWT con header `{"alg": "none"}` y sin firma
- **WHEN** se llama `await adapter.verify_token(alg_none_token)`
- **THEN** lanza `AuthenticationError` con mensaje que indica algoritmo no permitido
- **AND** el adaptador MUST NOT aceptar ningún algoritmo simétrico (`HS256`, `HS384`, `HS512`) como válido
- _Verificación pytest:_ `test_alg_none_rejected` y `test_symmetric_alg_rejected` — tokens con `alg=none` y `alg=HS256`; assert `pytest.raises(AuthenticationError)` en ambos casos

---

### Requirement: validacion-de-claims-estandar

El adaptador MUST validar los claims estándar del JWT: `iss` (issuer), `aud` (audience), `exp` (expiración) y `nbf` (not-before, si presente). Un token con cualquiera de estos claims inválidos MUST ser rechazado.

#### Scenario: token expirado es rechazado

- **GIVEN** un token JWT válido en firma pero con `exp` en el pasado (timestamp Unix < now)
- **WHEN** se llama `await adapter.verify_token(expired_token)`
- **THEN** lanza `AuthenticationError` indicando token expirado
- _Verificación pytest:_ `test_expired_token_raises_auth_error` — fixture `expired_jwt_token` con `exp = int(time.time()) - 3600`; assert `pytest.raises(AuthenticationError)`

#### Scenario: issuer incorrecto es rechazado

- **GIVEN** un token JWT con firma válida pero `iss` diferente al configurado en el adaptador
- **WHEN** se llama `await adapter.verify_token(wrong_issuer_token)`
- **THEN** lanza `AuthenticationError` indicando issuer inválido
- _Verificación pytest:_ `test_wrong_issuer_rejected` — adaptador configurado con `expected_issuer="https://keycloak.local/realms/mobeats"`, token con `iss="https://evil.com"`; assert raises

#### Scenario: audience incorrecto es rechazado

- **GIVEN** un token JWT con firma válida y `iss` correcto pero `aud` diferente al client ID configurado
- **WHEN** se llama `await adapter.verify_token(wrong_aud_token)`
- **THEN** lanza `AuthenticationError` indicando audience inválido
- _Verificación pytest:_ `test_wrong_audience_rejected` — adaptador configurado con `expected_audience="mobeats-backend"`, token con `aud="other-service"`; assert raises

#### Scenario: token con nbf en el futuro es rechazado

- **GIVEN** un token JWT con `nbf` = `now + 300` (válido recién en 5 minutos)
- **WHEN** se llama `await adapter.verify_token(not_yet_valid_token)`
- **THEN** lanza `AuthenticationError` indicando token no válido aún
- _Verificación pytest:_ `test_nbf_future_rejected` — fixture `not_yet_valid_token`; assert raises

---

### Requirement: claims-custom-decodificados

El adaptador MUST decodificar los claims custom del JWT (`org_id`, `project_ids`, `roles`) y mapearlos al dataclass `Claims`. Si alguno de los claims obligatorios (`sub`, `org_id`, `jti`) está ausente, el token MUST ser rechazado.

#### Scenario: claims custom presentes son mapeados a Claims

- **GIVEN** un token JWT válido con claims: `sub="user-123"`, `org_id="org-abc"`, `project_ids=["proj-1","proj-2"]`, `roles={"proj-1":"analyst","proj-2":"viewer"}`, `jti="tok-xyz"`, `exp=<future>`
- **WHEN** se llama `await adapter.verify_token(full_claims_token)`
- **THEN** retorna `Claims(sub="user-123", org_id="org-abc", project_ids=("proj-1","proj-2"), roles={"proj-1":"analyst","proj-2":"viewer"}, jti="tok-xyz", exp=<future>)`
- _Verificación pytest:_ `test_custom_claims_mapped_correctly` — fixture con todos los claims; assert campo a campo del objeto `Claims` retornado

#### Scenario: token sin org_id es rechazado

- **GIVEN** un token JWT con firma válida pero sin el claim `org_id`
- **WHEN** se llama `await adapter.verify_token(token_without_org_id)`
- **THEN** lanza `AuthenticationError` indicando claim obligatorio ausente
- _Verificación pytest:_ `test_missing_org_id_rejected` — token sin campo `org_id`; assert raises

#### Scenario: token sin jti es rechazado

- **GIVEN** un token JWT con firma válida pero sin el claim `jti`
- **WHEN** se llama `await adapter.verify_token(token_without_jti)`
- **THEN** lanza `AuthenticationError` indicando claim obligatorio ausente
- _Verificación pytest:_ `test_missing_jti_rejected` — token sin `jti`; assert raises
