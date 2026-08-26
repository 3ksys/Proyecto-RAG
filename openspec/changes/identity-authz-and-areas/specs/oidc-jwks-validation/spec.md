# Delta for oidc-jwks-validation

> Trazabilidad: `design.md` §5 (rediseño de revocación), §1.1 (S2). Corrige PRD §3.2 `:117-118`
> (claims `org_id`/`project_ids[]`/`roles[]` y "RBAC Service Node.js"), invalidado por D3/ADR-001.

## MODIFIED Requirements

### Requirement: claims-custom-decodificados

El adaptador OIDC MUST decodificar los claims custom del JWT y mapearlos al dataclass `Claims`. Si
alguno de los claims obligatorios (`sub`) está ausente, el token MUST ser rechazado.

**`org_id` y `jti` dejan de ser obligatorios (Previamente: `sub`, `org_id`, `jti` eran obligatorios;
D3 mueve la fuente de verdad de permisos a la BD, y Google no emite `org_id` ni `jti`).**
`org_id`/`project_ids`/`roles` ya NO se leen del token — la resolución de identidad
(`identity-provisioning`) los resuelve desde la BD. `jti` MUST llenarse con
`payload.get("jti", "")` y queda como dato de log, nunca como guard.

Adicionalmente, para Google: `email_verified` MUST ser `true`, si no, el token MUST ser rechazado
— este chequeo es INCONDICIONAL (Keycloak y Cognito ya emiten `email_verified` los dos, así que no
cuesta nada aplicarlo siempre). `hd` MUST igualar el dominio de Workspace configurado
(`google_workspace_hd`) **SOLO cuando ese setting está configurado (no vacío)**; si no coincide, o
si el token no trae `hd` en absoluto mientras el dominio SÍ está configurado, el token MUST ser
rechazado. `iss` MUST aceptar tanto `"accounts.google.com"` como `"https://accounts.google.com"`.

**Corrección post-apply (2026-08-24):** la primera versión de este requirement no contemplaba el
caso `google_workspace_hd` vacío — hacía el chequeo de `hd` incondicional, lo cual habría rechazado
CADA login de Keycloak/Cognito (ninguno de los dos emite `hd`) en cuanto la rama llegara a `dev`.
Corregido: `google_workspace_hd` vacío SALTA el chequeo de `hd` por completo (el estado veraz para
Keycloak/Cognito), y `Settings` (`api/settings.py`,
`_require_google_workspace_hd_when_google_is_the_issuer`) rechaza el ARRANQUE del proceso si
`oidc_issuer` es Google y el dominio sigue vacío — así el salto nunca es un agujero silencioso en el
único despliegue donde importaría.

#### Scenario: claims custom presentes son mapeados a Claims

- **GIVEN** un token JWT válido con `sub="user-123"`
- **WHEN** se llama `await adapter.verify_token(token)`
- **THEN** retorna `Claims(sub="user-123", ...)` sin exigir `org_id` ni `jti` en el payload
- _Verificación pytest:_ `test_custom_claims_mapped_correctly_without_org_id_or_jti`

#### Scenario: token sin org_id ya NO es rechazado

- **GIVEN** un token JWT con firma válida sin el claim `org_id`
- **WHEN** se llama `await adapter.verify_token(token)`
- **THEN** NO lanza excepción por ese motivo
- _Verificación pytest:_ `test_missing_org_id_no_longer_rejected`

#### Scenario: token sin jti ya NO es rechazado, y jti queda como cadena vacía

- **GIVEN** un token JWT con firma válida sin el claim `jti`
- **WHEN** se llama `await adapter.verify_token(token)`
- **THEN** retorna `Claims` con `jti == ""`, sin excepción
- _Verificación pytest:_ `test_missing_jti_no_longer_rejected_and_defaults_to_empty_string`

#### Scenario: email_verified false es rechazado

- **GIVEN** un token de Google con `email_verified: false`
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError`
- _Verificación pytest:_ `test_google_email_not_verified_rejected`

#### Scenario: hd distinto al dominio configurado es rechazado

- **GIVEN** un token de Google con `hd` distinto del dominio de Workspace configurado (dominio
  configurado y no vacío)
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError`
- _Verificación pytest:_ `test_google_hosted_domain_mismatch_rejected`

#### Scenario: sin hd y google_workspace_hd sin configurar, el token se acepta (Keycloak/Cognito)

- **GIVEN** un adaptador construido con `google_workspace_hd=""` (Keycloak/Cognito: ninguno emite
  `hd`)
- **AND** un token válido sin claim `hd` en absoluto
- **WHEN** se llama `verify_token`
- **THEN** el token se acepta normalmente — el chequeo de `hd` se salta por completo
- _Verificación pytest:_ `test_no_hd_claim_accepted_when_google_workspace_hd_is_unconfigured`

#### Scenario: iss acepta las dos formas de Google

- **GIVEN** dos tokens idénticos salvo `iss`: uno `"accounts.google.com"`, otro
  `"https://accounts.google.com"`
- **WHEN** se valida cada uno contra el `oidc_issuer` configurado
- **THEN** los dos pasan la validación de issuer
- _Verificación pytest:_ `test_google_issuer_accepts_bare_and_https_forms`

## ADDED Requirements

### Requirement: require-iat-obligatorio-para-la-revocacion-por-tokens-valid-from

El adaptador MUST exigir el claim `iat` (`require_iat: True`), porque la revocación por
`tokens_valid_from` (`identity-provisioning`) compara `iat` contra la fila de usuario.

#### Scenario: un token sin iat es rechazado

- **GIVEN** un token JWT válido salvo la ausencia del claim `iat`
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError`
- _Verificación pytest:_ `test_missing_iat_rejected`

### Requirement: arranque-rechaza-issuer-google-sin-dominio-de-workspace

`Settings` MUST rechazar el arranque del proceso cuando `oidc_issuer` nombra a Google (contiene
`"accounts.google.com"`) y `google_workspace_hd` está vacío o en blanco. Esto es lo que hace seguro
que `OIDCAuthAdapter._require_workspace_domain` salte su propio chequeo de `hd` cuando el dominio
está vacío (ver requirement `claims-custom-decodificados` arriba): la combinación peligrosa —un
issuer real de Google sin dominio configurado, que aceptaría cualquier cuenta de Google— queda
irrepresentable como proceso corriendo.

#### Scenario: issuer de Google sin dominio configurado no arranca

- **GIVEN** `OIDC_ISSUER` con cualquiera de las dos formas de Google
- **AND** `GOOGLE_WORKSPACE_HD` vacío
- **WHEN** se construye `Settings()`
- **THEN** lanza `ValidationError` mencionando `GOOGLE_WORKSPACE_HD`
- _Verificación pytest:_ `test_google_issuer_with_empty_workspace_hd_is_rejected`,
  `test_google_issuer_bare_form_with_empty_workspace_hd_is_rejected`

#### Scenario: issuer de Google con dominio configurado arranca normalmente

- **GIVEN** `OIDC_ISSUER` de Google y `GOOGLE_WORKSPACE_HD` no vacío
- **WHEN** se construye `Settings()`
- **THEN** construye sin excepción
- _Verificación pytest:_ `test_google_issuer_with_workspace_hd_configured_is_accepted`

#### Scenario: issuer no-Google con dominio vacío arranca normalmente (Keycloak/Cognito)

- **GIVEN** `OIDC_ISSUER` que no nombra a Google (p. ej. el realm de Keycloak local)
- **AND** `GOOGLE_WORKSPACE_HD` vacío
- **WHEN** se construye `Settings()`
- **THEN** construye sin excepción — este validador está acotado a Google, no es una regla general
  de "el dominio siempre debe estar seteado"
- _Verificación pytest:_ `test_non_google_issuer_with_empty_workspace_hd_is_accepted`
