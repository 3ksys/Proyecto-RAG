# Delta for jwt-middleware

> Trazabilidad: `design.md` §5. El middleware en sí NO cambia — sigue llamando
> `AuthPort.verify_token(token)` y mapeando cualquier excepción a 401, sin capturar nada
> genéricamente. Lo que cambia es la FUENTE de una de las excepciones que puede lanzar
> `verify_token`: ya no hay blacklist Valkey que consultar, así que el requirement se reescribe
> para no nombrar un mecanismo que ya no existe, sin tocar el contrato del middleware mismo.

## MODIFIED Requirements

### Requirement: validacion-de-token-y-blacklist

El middleware MUST llamar a `AuthPort.verify_token(token)` para validar firma y claims. Si
`verify_token()` lanza cualquier excepción (firma inválida, expirado, revocado — todos resultan en
`AuthenticationError` del adaptador o, más abajo en la cadena, en `IdentityResolutionError` de la
resolución de identidad), el middleware MUST retornar HTTP 401. El middleware MUST NOT capturar
excepciones de `verify_token()` de forma genérica para transformarlas en 200.

**(Previamente: "verificar que el `jti` no esté en la blacklist Valkey" — la blacklist fue retirada,
`jwt-revocation` §insercion-en-blacklist-con-ttl. El middleware nunca dependió DIRECTAMENTE de la
blacklist — solo de que `verify_token()` lance una excepción por la razón que sea — así que este
requirement no cambia de comportamiento, solo deja de nombrar un mecanismo que ya no existe.)**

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

#### Scenario: token revocado retorna 401 (mecanismo de revocación agnóstico al middleware)

- **GIVEN** una request con `Authorization: Bearer <revoked_token>`
- **AND** `AuthPort.verify_token()` lanza `AuthenticationError` (la razón concreta — persona
  desactivada, `tokens_valid_from` — vive en `identity-provisioning`, no en este middleware)
- **WHEN** el middleware procesa la request
- **THEN** retorna HTTP 401
- **(Previamente: el GIVEN atribuía la excepción a "el adaptador consultó Valkey y encontró el
  `jti`" — ya no hay Valkey en esta ruta; el middleware sigue sin necesitar saber POR QUÉ
  `verify_token` lanzó, que es precisamente lo que este escenario demuestra.)**
- _Verificación pytest:_ `test_revoked_token_returns_401` — mock `verify_token` que lanza `AuthenticationError("Token revoked")`; assert `response.status_code == 401`

**Escenario retirado (no un requirement propio — era un `#### Scenario` anidado bajo este mismo
requirement en la spec origen, no una entrada de nivel `### Requirement`, así que no le corresponde
su propio bloque `## REMOVED Requirements`):** "Valkey caído retorna 401 (fail-closed)", que citaba
`test_valkey_unavailable_fail_closed_returns_401` — el test y el escenario se retiran junto con la
blacklist; ya no aparece en el requirement MODIFICADO de arriba. La propiedad fail-closed se
conserva y cambia de sujeto (Postgres, no Valkey) — ver `identity-provisioning` y la nota del mismo
gap en el delta de `auth-integration-tests`, §escenario-valkey-caido-fail-closed.
