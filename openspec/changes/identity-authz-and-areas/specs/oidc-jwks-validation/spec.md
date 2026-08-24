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

Adicionalmente, para Google: `email_verified` MUST ser `true`, si no, el token MUST ser rechazado.
`hd` MUST igualar el dominio de Workspace configurado; si no coincide, el token MUST ser
rechazado. `iss` MUST aceptar tanto `"accounts.google.com"` como
`"https://accounts.google.com"`.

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

- **GIVEN** un token de Google con `hd` distinto del dominio de Workspace configurado
- **WHEN** se llama `verify_token`
- **THEN** lanza `AuthenticationError`
- _Verificación pytest:_ `test_google_hosted_domain_mismatch_rejected`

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
