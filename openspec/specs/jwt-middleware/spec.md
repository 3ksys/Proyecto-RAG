# Spec: jwt-middleware

> **Capability:** `jwt-middleware`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/jwt-middleware/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `jwt-middleware` |
| Change | `bloque-2-auth-rbac` |
| Tarea roadmap | B2.4 |
| Trazabilidad proposal | §What Changes §4 — "Middleware de validación de JWT" |
| Decisiones resueltas | ADR-001 (FastAPI / ASGI); ADR-002 (fail-closed con blacklist Valkey) |
| ADR relacionados | ADR-001, ADR-002 |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/http/auth_middleware.py` (nuevo) |
| Depende de | B2.3 (`verify_token()` del adaptador OIDC), B2.6 (blacklist Valkey consultada dentro de `verify_token`) |
| Habilita | B2.5 (RBAC recibe `Claims` del contexto), B3 (endpoints protegidos) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_auth_middleware.py` |

---

## Nota de testing (Strict TDD)

Esta capability es **código de aplicación Python**. Los tests MUST escribirse ANTES de la implementación. Se testea con `TestClient` de FastAPI (o `httpx.AsyncClient` + app de test) + un mock de `AuthPort` que controla el comportamiento de `verify_token()`. No se requiere Keycloak real para los unit tests del middleware.

---

## Requirements

### Requirement: extraccion-del-bearer-token

El middleware MUST extraer el token JWT del header `Authorization: Bearer <token>`. Si el header `Authorization` está ausente, o el formato no es `Bearer <token>`, el middleware MUST retornar HTTP 401 inmediatamente, sin llamar a `AuthPort`.

#### Scenario: header Authorization Bearer presente y bien formado

- **GIVEN** una request HTTP con header `Authorization: Bearer eyJ...`
- **WHEN** el middleware procesa la request
- **THEN** extrae el token `eyJ...` y lo pasa a `AuthPort.verify_token(token)`
- _Verificación pytest:_ `test_bearer_token_extracted_and_passed_to_auth_port` — mock de `AuthPort.verify_token` que captura el argumento; assert que recibe exactamente el token del header

#### Scenario: header Authorization ausente retorna 401

- **GIVEN** una request HTTP sin header `Authorization`
- **WHEN** el middleware procesa la request
- **THEN** retorna HTTP 401 con body JSON `{"detail": "Authorization header missing"}` (o equivalente)
- **AND** NO llama a `AuthPort.verify_token()`
- _Verificación pytest:_ `test_missing_authorization_header_returns_401` — `TestClient.get("/protected")` sin headers; assert `response.status_code == 401` y mock de `AuthPort` no fue llamado

#### Scenario: header con esquema incorrecto retorna 401

- **GIVEN** una request HTTP con header `Authorization: Basic dXNlcjpwYXNz` (esquema Basic, no Bearer)
- **WHEN** el middleware procesa la request
- **THEN** retorna HTTP 401 con body JSON indicando esquema inválido
- _Verificación pytest:_ `test_non_bearer_scheme_returns_401`

#### Scenario: header Bearer vacío retorna 401

- **GIVEN** una request HTTP con header `Authorization: Bearer ` (token vacío o solo espacios)
- **WHEN** el middleware procesa la request
- **THEN** retorna HTTP 401
- _Verificación pytest:_ `test_empty_bearer_token_returns_401`

---

### Requirement: validacion-de-token-y-blacklist

El middleware MUST llamar a `AuthPort.verify_token(token)` para validar firma, claims y verificar que el `jti` no esté en la blacklist Valkey. Si `verify_token()` lanza cualquier excepción (firma inválida, expirado, revocado, Valkey caído — todos resultan en `AuthenticationError` del adaptador), el middleware MUST retornar HTTP 401. El middleware MUST NOT capturar excepciones de `verify_token()` de forma genérica para transformarlas en 200.

#### Scenario: token válido no revocado pasa al handler

- **GIVEN** una request con header `Authorization: Bearer <valid_token>`
- **AND** `AuthPort.verify_token()` retorna `Claims(sub="user-1", org_id="org-1", ...)`
- **WHEN** el middleware procesa la request
- **THEN** la request llega al handler con código HTTP 200 (o el que retorne el handler)
- **AND** el objeto `Claims` está inyectado en el contexto del request
- _Verificación pytest:_ `test_valid_token_reaches_handler` — app de test con endpoint protegido que retorna los claims del contexto; assert `response.status_code == 200`

#### Scenario: token inválido (firma o expiración) retorna 401

- **GIVEN** una request con header `Authorization: Bearer <invalid_token>`
- **AND** `AuthPort.verify_token()` lanza `AuthenticationError`
- **WHEN** el middleware procesa la request
- **THEN** retorna HTTP 401 con body JSON `{"detail": "Invalid or expired token"}` (o equivalente)
- **AND** el handler NO es invocado
- _Verificación pytest:_ `test_invalid_token_returns_401` — mock `verify_token` que lanza `AuthenticationError`; assert `response.status_code == 401` y handler mock no llamado

#### Scenario: token revocado (jti en blacklist) retorna 401

- **GIVEN** una request con `Authorization: Bearer <revoked_token>`
- **AND** `AuthPort.verify_token()` lanza `AuthenticationError` (porque el adaptador consultó Valkey y encontró el `jti`)
- **WHEN** el middleware procesa la request
- **THEN** retorna HTTP 401
- _Verificación pytest:_ `test_revoked_token_returns_401` — mock `verify_token` que lanza `AuthenticationError("Token revoked")`; assert `response.status_code == 401`

#### Scenario: Valkey caído retorna 401 (fail-closed)

- **GIVEN** una request con token válido en firma
- **AND** Valkey no está disponible — `AuthPort.verify_token()` lanza `AuthenticationError` (fail-closed, AD-002)
- **WHEN** el middleware procesa la request
- **THEN** retorna HTTP 401 (NO retorna 200 asumiendo que el token no está revocado)
- _Verificación pytest:_ `test_valkey_unavailable_fail_closed_returns_401` — mock `verify_token` que lanza `AuthenticationError("Blacklist unavailable")`; assert `response.status_code == 401`

---

### Requirement: inyeccion-de-claims-en-contexto

El middleware MUST inyectar el objeto `Claims` retornado por `AuthPort.verify_token()` en el contexto del request (via FastAPI `Request.state` o como dependency injectable), de modo que los handlers y `RbacService` downstream puedan acceder a `org_id`, `project_ids`, `roles` sin volver a parsear el token.

#### Scenario: Claims inyectado en request.state accesible desde el handler

- **GIVEN** una request con token válido
- **AND** `verify_token()` retorna `Claims(sub="user-1", org_id="org-1", project_ids=("proj-A",), roles={"proj-A": "analyst"}, jti="jti-1", exp=9999999999)`
- **WHEN** el handler accede a `request.state.claims`
- **THEN** `request.state.claims.org_id == "org-1"` y `request.state.claims.roles == {"proj-A": "analyst"}`
- _Verificación pytest:_ `test_claims_injected_into_request_state` — endpoint de test que retorna `request.state.claims` como JSON; assert campos del claims en la response

#### Scenario: endpoint no protegido no requiere Authorization

- **GIVEN** un endpoint marcado como público (excluido del middleware, ej: `/health`, `/docs`)
- **WHEN** se hace una request sin header `Authorization`
- **THEN** retorna su código HTTP normal (200) sin que el middleware interfiera
- _Verificación pytest:_ `test_public_endpoint_bypasses_middleware` — endpoint `/health` sin auth; assert `response.status_code == 200`

---

### Requirement: respuesta-401-bien-formada

Todas las respuestas 401 del middleware MUST retornar el header `WWW-Authenticate: Bearer` y un body JSON con la clave `detail` describiendo el error. MUST NOT exponer detalles internos (stack traces, claves criptográficas, mensajes de excepción raw de librerías).

#### Scenario: 401 incluye header WWW-Authenticate y body JSON

- **GIVEN** una request con token expirado
- **WHEN** el middleware retorna 401
- **THEN** la response tiene header `WWW-Authenticate: Bearer` y body JSON `{"detail": "<mensaje>"}` donde el mensaje NO contiene stack trace ni información interna
- _Verificación pytest:_ `test_401_response_format` — assert `response.headers.get("WWW-Authenticate") == "Bearer"` y `"detail" in response.json()`
