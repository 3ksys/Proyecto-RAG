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
| Decisiones resueltas | ADR-038 (Google como IdP en producción, Keycloak local para desarrollo; revocación por estado de `users`, sin blacklist) |
| ADR relacionados | ADR-001 (FastAPI Python), ADR-038 (supersede ADR-002 — ver `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md`), ADR-011 (NO deps externas de IdP en dominio) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/adapters/auth/oidc_adapter.py`, `ports/auth_port.py` |
| Habilita | `POST /auth/session` (valida el id_token del IdP una vez por login; el middleware NO lo usa — ver §alcance-de-la-validacion-del-id-token-del-idp) |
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

The adapter MUST decode custom JWT claims into `Claims`; only `sub` is mandatory (unchanged).
For Google: `email_verified` MUST be `true` unconditionally, and `iss` MUST accept both
`"accounts.google.com"` and `"https://accounts.google.com"` (unchanged).

`hd` MUST be checked against the set of allowed Workspace domains derived from
`google_workspace_hd` by splitting on commas, stripping whitespace, and dropping blank entries.
When that filtered set is non-empty, `hd` MUST equal EXACTLY one member — MUST NOT be matched by
suffix, subdomain, or wildcard. If `hd` is absent, or present but not an exact member, the token
MUST be rejected with a message that enumerates EVERY domain in the configured set and MUST NOT
contain "missing required claim". When the filtered set is empty, the check is skipped
(Keycloak/Cognito, unchanged).

**(Previously: `hd` compared for equality against ONE configured domain; the rejection message
named only that one domain.)**

#### Scenario: claims custom presentes son mapeados (unchanged)
- **GIVEN** un token válido con `sub="user-123"`
- **WHEN** se llama `verify_token`
- **THEN** retorna `Claims` sin exigir `org_id` ni `jti`
- _pytest:_ `test_custom_claims_mapped_correctly_without_org_id_or_jti`

#### Scenario: sin org_id / sin jti ya no rechaza (unchanged)
- **GIVEN** un token sin `org_id` o sin `jti`
- **WHEN** se llama `verify_token`
- **THEN** no lanza por ese motivo; `jti` cae a `""`
- _pytest:_ `test_missing_org_id_no_longer_rejected`, `test_missing_jti_no_longer_rejected_and_defaults_to_empty_string`

#### Scenario: email_verified false rechaza (unchanged)
- **GIVEN** token Google con `email_verified: false`
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError`
- _pytest:_ `test_google_email_not_verified_rejected`

#### Scenario: iss acepta ambas formas de Google (unchanged)
- **GIVEN** dos tokens iguales salvo `iss` bare/`https://`
- **WHEN** se validan
- **THEN** ambos pasan
- _pytest:_ `test_google_issuer_accepts_bare_and_https_forms`

#### Scenario: dominio sin configurar salta el check (unchanged)
- **GIVEN** `google_workspace_hd=""` y token sin `hd`
- **WHEN** se llama `verify_token`
- **THEN** se acepta — el check se salta por completo
- _pytest:_ `test_no_hd_claim_accepted_when_google_workspace_hd_is_unconfigured`

#### Scenario: hd que coincide con CUALQUIER dominio configurado es aceptado
- **GIVEN** `GOOGLE_WORKSPACE_HD="tekiio.com.ar,tekiio.com"` y token con `hd="tekiio.com"`
- **WHEN** se llama `verify_token`
- **THEN** se acepta — una implementación de igualdad-contra-un-solo-dominio rechazaría esto
- _pytest:_ `test_google_hosted_domain_accepted_for_any_configured_domain`

#### Scenario: hd fuera del set rechaza y el mensaje enumera TODOS los dominios
- **GIVEN** el set anterior y token con `hd="evil.com"`
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError` cuyo mensaje nombra `tekiio.com.ar` Y, de forma
  INDEPENDIENTE, `tekiio.com` — es decir: `tekiio.com` sigue apareciendo después de borrar del
  mensaje todas las ocurrencias de `tekiio.com.ar`. La condición ingenua ("el mensaje contiene
  `tekiio.com.ar` Y contiene `tekiio.com`") NO sirve como criterio normativo y quedó descartada:
  `tekiio.com` es SUBSTRING de `tekiio.com.ar`, así que la segunda mitad está implicada por la
  primera y un mensaje que renderice sólo el primer dominio la satisface. Medido el 2026-09-02
  mutando el mensaje a `self._google_workspace_hds[0]!r`: el test seguía pasando. El solape se
  conserva a propósito porque el escenario de sufijo de abajo lo necesita
- _pytest:_ `test_google_hosted_domain_mismatch_message_enumerates_all_configured_domains`

#### Scenario: subdominio de un dominio permitido rechaza (sin match por sufijo)
- **GIVEN** el set anterior y token con `hd="sub.tekiio.com"`
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError` — membership exacto, nunca por sufijo
- _pytest:_ `test_google_hosted_domain_subdomain_not_matched_by_suffix`

#### Scenario: cuenta personal sin claim hd rechaza con mensaje de Workspace
- **GIVEN** el set configurado (no vacío) y token SIN claim `hd`
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError` con "workspace", sin "missing required claim"
- _pytest:_ `test_google_personal_account_with_no_hd_claim_rejected_with_workspace_message`

---

### Requirement: require-iat-obligatorio-para-la-revocacion-por-tokens-valid-from

El adaptador MUST exigir el claim `iat` (`require_iat: True`), porque la revocación por
`tokens_valid_from` (`identity-provisioning`) compara `iat` contra la fila de usuario.

#### Scenario: un token sin iat es rechazado

- **GIVEN** un token JWT válido salvo la ausencia del claim `iat`
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError`
- _Verificación pytest:_ `test_missing_iat_rejected`

---

### Requirement: arranque-rechaza-issuer-google-sin-dominio-de-workspace

`Settings` MUST refuse to boot when `oidc_issuer` names Google and the FILTERED domain set
(comma-split, stripped, blanks dropped) is empty — never when the raw string or the unfiltered
split is merely truthy. A value holding only commas and/or whitespace MUST be treated identically
to an empty value.

**(Previously: guard tested `google_workspace_hd.strip()` truthiness on a single-domain string;
no comma-list existed to filter.)**

#### Scenario: valor vacío sigue rechazando el arranque (unchanged)
- **GIVEN** issuer Google y `GOOGLE_WORKSPACE_HD=""`
- **WHEN** se construye `Settings()`
- **THEN** lanza `ValidationError` mencionando `GOOGLE_WORKSPACE_HD`
- _pytest:_ `test_google_issuer_with_empty_workspace_hd_is_rejected`

#### Scenario: solo comas y/o espacios también rechaza el arranque
- **GIVEN** issuer Google y `GOOGLE_WORKSPACE_HD=" , , "`
- **WHEN** se construye `Settings()`
- **THEN** lanza `ValidationError` mencionando `GOOGLE_WORKSPACE_HD` — un string truthy pero
  vacío-tras-filtrar NO cuenta como configurado
- _pytest:_ `test_google_issuer_with_blank_only_workspace_hd_is_rejected`

#### Scenario: dos dominios separados por coma arrancan normalmente
- **GIVEN** issuer Google y `GOOGLE_WORKSPACE_HD="tekiio.com.ar,tekiio.com"`
- **WHEN** se construye `Settings()`
- **THEN** construye sin excepción
- _pytest:_ `test_google_issuer_with_multiple_workspace_hd_domains_is_accepted`

#### Scenario: el espacio alrededor de cada entrada se strippea del VALOR, no solo del predicado
- **GIVEN** issuer Google y `GOOGLE_WORKSPACE_HD=" tekiio.com.ar ,\ttekiio.com , "`
- **WHEN** se lee `settings.google_workspace_hds`
- **THEN** vale exactamente `("tekiio.com.ar", "tekiio.com")` — sin espacios adentro de ninguna
  entrada y sin la entrada vacía del final. El MUST de arriba dice "stripping whitespace" y no
  tenía escenario propio: el `.strip()` corre DOS veces (en el predicado que descarta blancos y en
  el valor que se emite) y solo el predicado estaba pineado. Medido el 2026-09-02: borrar el
  `.strip()` del VALOR dejaba el mutante vivo contra los 55 tests de los tres archivos que tocan
  dominios. Consecuencia viva: `"tekiio.com.ar, tekiio.com"` —una coma seguida de espacio, como
  una persona escribe una lista en YAML— produciría `" tekiio.com"`, y como el membership es
  igualdad EXACTA, rechazaría todos los logins de `tekiio.com` con la guarda de arranque callada
- _pytest:_ `test_workspace_hd_entries_are_stripped_of_surrounding_whitespace`

#### Scenario: issuer no-Google con valor vacío arranca normalmente (unchanged)
- **GIVEN** issuer no-Google y `GOOGLE_WORKSPACE_HD=""`
- **WHEN** se construye `Settings()`
- **THEN** construye sin excepción
- _pytest:_ `test_non_google_issuer_with_empty_workspace_hd_is_accepted`

---

### Requirement: alcance-de-la-validacion-del-id-token-del-idp

`OIDCAuthAdapter` MUST validar el id_token del IdP **únicamente** dentro de
`POST /auth/session`, una vez por login. MUST NOT estar cableado como el validador del
middleware.

El middleware valida el token que el backend firma (`backend-session-tokens`). Un id_token
del IdP presentado como Bearer MUST ser RECHAZADO — ver
`jwt-middleware` §validacion-de-token-de-sesion y
`backend-session-tokens` §un-id-token-de-google-nunca-autentica-contra-la-api.

**Todas las reglas de validación se conservan sin cambio**: allowlist de algoritmos de un
elemento con rechazo ANTES de resolver la clave, JWKS con caché y refresh por `kid`
desconocido, `require_exp`/`require_iat`/`require_iss`/`require_aud`/`require_sub`,
`verify_at_hash: False`, y el chequeo condicional de `hd` contra
`google_workspace_hd`. Lo único que cambia es CUÁNTAS VECES corre y desde dónde.

**(Previamente: el requirement describía la validación como el paso de autenticación de
cada request protegido. Ese camino ya no existe: entre `verify_token` y el handler ahora
está el token propio.)**

#### Scenario: el validador del IdP corre una vez por login, no por request

- **GIVEN** el firmante de sesión configurado
- **WHEN** llega una request protegida con un Bearer
- **THEN** el validador del IdP NO se invoca
- **AND** el que valida es el del token propio
- _Verificación pytest:_ `test_session_token_reaches_handler`,
  `test_google_id_token_as_bearer_is_rejected_by_the_middleware`

#### Scenario: el id_token se valida ANTES de resolver identidad

- **GIVEN** un intercambio de código que devolvió un id_token
- **WHEN** ese id_token no valida
- **THEN** no se resuelve ninguna identidad
- **AND** no se emite ningún token de sesión
- **AND** el orden es una propiedad de seguridad: resolver primero buscaría una persona
  por un claim `email` leído de un token cuya firma nadie chequeó, o sea un email que
  eligió el llamador
- _Verificación pytest:_ `test_identity_is_not_resolved_when_the_id_token_is_invalid`

---

### Requirement: la-validacion-no-depende-del-proveedor-configurado

El adaptador de intercambio MUST recibir su token endpoint desde configuración, y el
validador MUST aceptar los issuers configurados, de modo que **el mismo código** sirva a
Google y al Keycloak local (design D10).

Hardcodear el proveedor dejaría el desarrollo local sin camino por este flujo y forzaría
un SEGUNDO validador de tokens a sobrevivir en entornos locales — lo que D6 prohíbe, y en
el entorno que menos se audita.

#### Scenario: el intercambio postea al endpoint configurado

- **GIVEN** un token endpoint configurado
- **WHEN** se intercambia un código
- **THEN** el POST va a ESE endpoint
- _Verificación pytest:_ `test_posts_to_the_configured_token_endpoint`

#### Scenario: el error del proveedor no llega al cliente

- **GIVEN** el proveedor responde con un error que describe NUESTRA configuración
- **WHEN** el intercambio falla
- **THEN** el mensaje al cliente es genérico
- **AND** el detalle queda en el log, porque sin él el operador no puede diagnosticar
- _Verificación pytest:_ `test_provider_error_detail_is_not_returned_to_the_caller`
