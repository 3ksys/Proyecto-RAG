# Delta for jwt-middleware

> Trazabilidad: `design.md` D1, D5, D6 y PRD :122.
>
> El middleware **casi no cambia**, y eso es un resultado del diseño anterior, no una
> casualidad: `get_current_claims` ya llama `AuthPort.verify_token` y después
> `IdentityResolverPort` para resolver estado y permisos contra Postgres en cada request. Lo
> que cambia es QUIÉN implementa `AuthPort` (el firmante propio, no el validador de Google) y
> por qué clave se resuelve la identidad (`sub` = id de usuario de la app, no `email`).
>
> El requirement de revocación se agrega como MUST explícito porque hoy la propiedad existe
> en el código pero no está enunciada en ningún spec, y es la que sostiene la decisión de
> tener sesiones de 8 h.

## MODIFIED Requirements

### Requirement: validacion-de-token-y-blacklist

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

## ADDED Requirements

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
