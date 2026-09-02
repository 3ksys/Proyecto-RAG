# Delta for oidc-jwks-validation

> Trazabilidad: `design.md` D1, D6, D10.
>
> Esta capability NO cambia de reglas. Cambia de ALCANCE: pasa de validar el Bearer de
> cada request a validar el id_token del IdP **una vez por login**, dentro del endpoint de
> intercambio. Todo su contenido —allowlist de algoritmos, JWKS con caché y rotación,
> `require_*`, el chequeo de `hd`— sigue vigente sin una sola modificación.
>
> Se escribe el delta igual, y no es burocracia: un requirement que sigue diciendo "cada
> request protegido" describiría un camino que ya no existe, y es exactamente la clase de
> referencia colgada que este repo rastrea.

## MODIFIED Requirements

### Requirement: alcance-de-la-validacion-del-id-token-del-idp

`OIDCAuthAdapter` MUST validar el id_token del IdP **únicamente** dentro de
`POST /auth/session`, una vez por login. MUST NOT estar cableado como el validador del
middleware.

El middleware valida el token que el backend firma (`backend-session-tokens`). Un id_token
del IdP presentado como Bearer MUST ser RECHAZADO — ver
`jwt-middleware` §validacion-de-token-y-blacklist y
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

## ADDED Requirements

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
