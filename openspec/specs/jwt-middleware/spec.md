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
| Decisiones resueltas | ADR-001 (FastAPI / ASGI); ADR-038 (revocación por estado de `users`, supersede ADR-002 y su blacklist Valkey — ver `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md`) |
| ADR relacionados | ADR-001, ADR-038 (supersede ADR-002) |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/middleware/auth.py` |
| Depende de | `backend-session-tokens` (`verify_token()` de `RS256SessionTokenAdapter`, el `AuthPort` que cablea el composition root), `identity-provisioning` (`resolve_by_user_id`, donde vive la revocación por estado del usuario). Sin blacklist |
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

### Requirement: validacion-de-token-de-sesion

(Previously: se llamaba `validacion-de-token-y-blacklist`; la blacklist Valkey se retiró con ADR-038 y el cuerpo ya no
la menciona.)

El middleware MUST llamar a `AuthPort.verify_token(token)` para validar firma y claims, y
MUST retornar HTTP 401 si esa llamada lanza cualquier excepción. El middleware MUST NOT
capturar esas excepciones de forma genérica para transformarlas en 200.

**Lo que cambia:** la implementación de `AuthPort` que el composition root cablea pasa a ser
la que valida el token que el backend firmó (`backend-session-tokens`), NO la que valida ID
tokens de Google. El validador de Google queda encerrado dentro del endpoint de intercambio
de código, que lo usa UNA vez por login.

El middleware MUST aceptar exactamente UNA forma de token. MUST NOT intentar validar contra
Google como alternativa cuando la validación del token propio falla. Un fallback así
convertiría cualquier ID token de Google emitido para nuestro `client_id` en una credencial
de API válida, salteando los chequeos de identidad — ver
`backend-session-tokens` §un-id-token-de-google-nunca-autentica-contra-la-api.

#### Scenario: token de sesión válido llega al handler

- **GIVEN** una request con `Authorization: Bearer <session_token>`
- **AND** `AuthPort.verify_token()` devuelve `Claims(sub="<user_id>", ...)`
- **AND** la resolución de identidad acepta a ese usuario
- **WHEN** el middleware procesa la request
- **THEN** la request llega al handler y los `Claims` quedan inyectados en el contexto
- _Verificación pytest:_ `test_session_token_reaches_handler`

#### Scenario: un ID token de Google presentado como Bearer da 401

- **GIVEN** una request con `Authorization: Bearer <google_id_token>` con firma VÁLIDA de
  Google y `aud` igual a nuestro `client_id`
- **WHEN** el middleware procesa la request
- **THEN** retorna HTTP 401
- **AND** el handler NO es invocado
- **AND** esto vale incluso si el usuario existe y está activo: el ID token de Google no es
  una credencial de esta API
- _Verificación pytest:_ `test_google_id_token_as_bearer_is_rejected_by_the_middleware`

---

### Requirement: inyeccion-de-claims-en-contexto

El middleware MUST inyectar el objeto `Claims` retornado por `AuthPort.verify_token()` en el contexto del request (via FastAPI `Request.state` o como dependency injectable), de modo que los handlers downstream puedan acceder a `org_id`, `project_ids`, `roles` sin volver a parsear el token.
(Previously: la oración decía *"los handlers **y `RbacService`** downstream"*. La parte de **transporte sigue siendo cierta** —`Claims.roles` existe en el contrato (`ports/auth_port.py:23`) y viaja intacto—, pero `RbacService` **ya no es consumidor de `roles`**: resuelve contra el `AccessProfile` (`application/services/rbac.py:78`), y leer `claims.roles` para autorizar está prohibido por un guard AST (`tests/unit/test_claims_are_not_an_authorization_input.py:95`). El escenario de abajo **se conserva tal cual**: su valor es que un `Claims` no se recorte al cruzar el middleware, que es una propiedad de transporte.)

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

---

### Requirement: revocacion-en-tiempo-real-por-request

En CADA request protegido, después de verificar el token y ANTES de dejar pasar la request, el
middleware MUST resolver el usuario contra Postgres y MUST rechazar con HTTP 401 cuando:

1. no existe usuario para el `sub` del token;
2. `users.status` no es `active`;
3. el `iat` del token es anterior a `users.tokens_valid_from`.

**Estos tres pasos son la razón por la que una sesión de 8 h es admisible.** PRD :122 exige
que el acceso sea revocable **en tiempo real, sin que el usuario haga logout**. Sin los pasos
2 y 3, un token de 8 h seguiría siendo aceptado durante horas después de que un administrador
desactivara la cuenta o invalidara sus tokens — y el requerimiento crítico del PRD quedaría
violado por una decisión de duración de sesión.

Estos pasos MUST NOT cachearse ni diferirse: cachear el resultado reintroduce exactamente la
ventana que el requerimiento prohíbe. Si el costo de la consulta llegara a ser un problema, la
respuesta MUST ser optimizar la consulta, no saltearla.

El rechazo MUST ser fail-closed: si la resolución de identidad no puede completarse (base
inaccesible), el resultado MUST ser 401, nunca dejar pasar la request.

#### Scenario: un usuario desactivado a mitad de sesión pierde el acceso en el request siguiente

- **GIVEN** un token de sesión válido y no expirado
- **AND** su usuario pasa a `status = 'inactive'` en la base
- **WHEN** se hace una request protegida con ese MISMO token
- **THEN** retorna HTTP 401
- **AND** no hizo falta que el usuario cerrara sesión ni que el token expirara
- _Verificación pytest:_ `test_inactive_user_is_rejected_on_the_next_request`

#### Scenario: tokens_valid_from invalida los tokens emitidos antes

- **GIVEN** un token de sesión válido con un `iat` conocido
- **AND** `users.tokens_valid_from` se adelanta a un instante posterior a ese `iat`
- **WHEN** se hace una request protegida con ese token
- **THEN** retorna HTTP 401
- _Verificación pytest:_ `test_token_issued_before_tokens_valid_from_is_rejected`

#### Scenario: un sub que no corresponde a ningún usuario da 401

- **GIVEN** un token de sesión con firma válida cuyo `sub` no existe en `users`
- **WHEN** se hace una request protegida
- **THEN** retorna HTTP 401
- **AND** el caso importa porque el token propio lo firmamos nosotros: un usuario borrado deja
  tokens perfectamente válidos circulando
- _Verificación pytest:_ `test_unknown_sub_is_rejected`

#### Scenario: la base inaccesible da 401, no acceso

- **GIVEN** un token de sesión válido
- **AND** la resolución de identidad falla por indisponibilidad de la base
- **WHEN** se hace una request protegida
- **THEN** retorna HTTP 401
- _Verificación pytest:_ `test_identity_resolution_failure_is_fail_closed`
