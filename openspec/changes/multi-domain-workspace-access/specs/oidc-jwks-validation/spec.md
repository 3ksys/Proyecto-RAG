# Delta for oidc-jwks-validation

> Stacks on `openspec/changes/identity-authz-and-areas/specs/oidc-jwks-validation/spec.md`
> (not yet archived) — its `claims-custom-decodificados` and
> `arranque-rechaza-issuer-google-sin-dominio-de-workspace` blocks are the current normative
> text; this delta further modifies both. Traceability: `explore.md` Q1-Q5.
> `self_service_org_id` and the `identity-provisioning` capability are OUT of scope — traced,
> unaffected (see explore.md Q5): the boot guard below already refuses to start before that
> path's own precondition would matter.

## MODIFIED Requirements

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
- **THEN** lanza `AuthenticationError` cuyo mensaje contiene `tekiio.com.ar` Y `tekiio.com`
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

#### Scenario: issuer no-Google con valor vacío arranca normalmente (unchanged)
- **GIVEN** issuer no-Google y `GOOGLE_WORKSPACE_HD=""`
- **WHEN** se construye `Settings()`
- **THEN** construye sin excepción
- _pytest:_ `test_non_google_issuer_with_empty_workspace_hd_is_accepted`
