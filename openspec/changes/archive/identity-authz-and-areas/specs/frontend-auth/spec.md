# Delta for frontend-auth

> Trazabilidad: `design.md` §7 refinamiento 2 (GET /me adelantado a S1), §7 S2 (copy de login).
> D2/D3: el IdP ya no es fuente de permisos; `org_id`/`project_ids`/`roles` se leen de `GET /me`.
> tasks.md 4.5 (S2, frontend): implementación real de logout puramente client-side, copy de
> login/D6 y gate de `devAutoLogin` al perfil local — esta revisión del delta reemplaza las
> notas "pendiente de implementación" de la versión anterior por el contrato ya implementado.

## MODIFIED Requirements

### Requirement: jwt-decodificado-a-claims

`authStore` MUST dejar de derivar `org_id`, `project_ids` y `roles` del payload decodificado del
JWT. En su lugar, tras `setSession(token)`, MUST llamar `GET /me` y poblar
`authStore.claims.org_id`/`project_ids`/`roles` con la respuesta del backend. `sub`, `jti` y `exp`
siguen decodificándose del token (identidad y expiración), pero MUST NOT considerarse fuente de
permisos.

(Previamente: los cuatro campos —`org_id`, `project_ids`, `roles`, y el resto— se leían todos del
JWT decodificado con `jwt-decode`, con la validación de forma de `project_ids` descrita en el
requirement base. Tras D3, el token solo prueba identidad; los permisos vienen de la BD vía
`GET /me`.)

Si `GET /me` falla (401/403/network), MUST llamar `authStore.clear()` y NO marcar
`status: 'authed'` — el mismo criterio fail-closed que el guard de claims ausentes.

La llamada a `GET /me` MUST tener un **timeout acotado** vía `AbortController`. Un `fetch` pelado no
tiene cota propia: si el backend acepta la conexión y no responde nunca, la promesa nunca resuelve,
el store queda en `resolving` para siempre y `AuthGuard` —que trata `resolving` como
`authenticating`— muestra un spinner sin cota ni reintento. Al expirar, el timeout MUST tratarse
como el fallo de `/me` que ya está manejado (limpiar sesión, fail-closed), **nunca** como un
`authed` optimista. El timer MUST limpiarse en el camino feliz, para que un timeout viejo no
desarme una sesión sana.

#### Scenario: un GET /me colgado se aborta y falla cerrado

- **GIVEN** un JWT válido y un `GET /me` que acepta la conexión y no responde nunca
- **WHEN** `authStore.setSession(jwt)` y transcurre `ME_REQUEST_TIMEOUT_MS`
- **THEN** la promesa resuelve `{ ok: false, reason: 'me_request_failed' }`, `status` es `'anon'`,
  y `accessToken`/`claims`/`sessionStorage` quedan limpios
- **AND** antes de que expire, `status` MUST seguir siendo `'resolving'` (la cota no dispara antes)
- **AND** una resolución exitosa MUST NOT ser abortada por un timer viejo
- _Verificación vitest (fake timers, sin temporizadores reales):_
  `aborts a hung GET /me and fails closed instead of pending forever`,
  `passes an AbortSignal to fetch`,
  `does not abort a request that already succeeded`

#### Scenario: setSession decodifica identidad y puebla permisos desde GET /me

- **GIVEN** un JWT válido con `sub`
- **AND** `GET /me` responde `{org_id, project_ids: ["p-1","p-2"], roles: {...}}`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.claims.org_id`/`project_ids`/`roles` reflejan la respuesta de `/me`, no el
  payload del JWT
- _Verificación vitest:_ `test_set_session_populates_permissions_from_get_me_not_jwt_payload`

#### Scenario: GET /me fallando limpia la sesión

- **GIVEN** un JWT válido pero `GET /me` responde 401
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.clear()` es llamado y `status` no es `'authed'`
- _Verificación vitest:_ `test_set_session_clears_store_when_get_me_fails`

### Requirement: logout-limpia-token-y-revoca-sesion

`lib/auth/oidc.ts` MUST exportar `logout()` que (1) llame `authStore.clear()` para limpiar token y
claims del estado y de `sessionStorage`, y (2) redirija a la pantalla de logout del IdP SOLO cuando
el issuer configurado tiene forma de Keycloak (`NEXT_PUBLIC_OIDC_ISSUER` contiene `/realms/`) — el
único IdP de este código que publica `end_session_endpoint`. Contra cualquier otro issuer
configurado (Google en producción; Cognito, mientras existió) `logout()` MUST limitarse a
`clear()`, sin intentar `signoutRedirect()` ni llamar a ningún endpoint propio. MUST NOT dejar
restos del token en `sessionStorage` ni en `localStorage` tras el logout. MUST NOT llamar a ningún
endpoint de revocación server-side propio del backend — no existe uno (ver más abajo).

**Por qué no hay llamada al backend:** `POST /auth/logout` y la blacklist de `jti` que revocaba
fueron RETIRADOS por identity-authz-and-areas §5 [`jwt-revocation` §insercion-en-blacklist-con-ttl,
`auth-integration-tests` §escenario-token-revocado-401]: los ID tokens de Google no traen `jti`
estable, así que no hay clave de blacklist que insertar. Revocar una sesión server-side sigue
siendo posible, pero ahora es exclusivamente una acción de ADMIN (`users.status='inactive'`,
`users.tokens_valid_from`) — nunca algo que el botón de logout del propio usuario dispare. Llamar
a la ruta vieja acá pegaría contra un 404.

**Por qué no hay redirect de IdP contra Google:** Google no publica `end_session_endpoint`
(verificado contra `https://accounts.google.com/.well-known/openid-configuration`), y
`UserManager.signoutRedirect()` resuelve ese endpoint del discovery de OIDC — no puede funcionar
sin uno. Intentarlo igual lanzaría una excepción tratando de construir una URL para un endpoint que
no existe. Cognito tenía el mismo hueco (la rama específica de su hosted-UI que este delta
reemplaza existía solo por eso) y ya está retirado.

**Decisión de implementación resuelta (`oidc.ts::_isLocalKeycloakProfile`):** en vez de sondear el
discovery document en tiempo de ejecución para decidir si el IdP soporta SLO, el gate es estático:
`NEXT_PUBLIC_OIDC_ISSUER` con forma de URL de Keycloak (`/realms/` en la ruta) es la única señal
usada, la misma que gatea `devAutoLogin` (ver el nuevo requirement más abajo). Es el mismo criterio
por el que la revisión anterior de este delta dejaba la forma exacta de la rama sin resolver.

#### Scenario: logout contra Keycloak local sigue usando signoutRedirect

- **GIVEN** `NEXT_PUBLIC_OIDC_ISSUER` con forma de Keycloak (contiene `/realms/`), que SÍ publica
  `end_session_endpoint`
- **AND** `UserManager.signoutRedirect` mockeado, `authStore.clear` espiado
- **WHEN** `await logout()`
- **THEN** `authStore.clear` es llamado, y luego `UserManager.signoutRedirect` exactamente una vez
- _Verificación vitest:_ `test_logout_calls_clear_then_signout_redirect`
  (`describe("logout — local Keycloak (SLO still applies)")`)

#### Scenario: logout ya no llama a POST /auth/logout (endpoint retirado)

- **GIVEN** un usuario autenticado con un `accessToken` válido, en cualquier configuración de IdP
- **WHEN** `await logout()`
- **THEN** ningún `fetch` se dispara contra `/auth/logout` — `revokeAccessTokenServerSide()` y su
  invocación fueron eliminadas del código
- _Verificación vitest:_ `never calls fetch, regardless of outcome`
  (`describe("logout — no server-side revocation call exists anymore")`). El
  `describe("logout — revocación server-side del JTI")` que asertaba la llamada vieja fue
  eliminado en este mismo batch (una aserción de un `fetch` que ya no ocurre es peor que ningún
  test — invita a que alguien la "arregle" reintroduciendo la llamada).

#### Scenario: logout contra un IdP sin end_session_endpoint no revienta (Google/producción)

- **GIVEN** `NEXT_PUBLIC_OIDC_ISSUER` SIN forma de Keycloak (p. ej. `https://accounts.google.com`,
  o no configurado)
- **AND** `authStore.clear` espiado
- **WHEN** `await logout()`
- **THEN** `authStore.clear` es llamado igual, `manager.getUser()`/`signoutRedirect()` NUNCA se
  invocan, y `logout()` no lanza ni cuelga esperando una redirección que el IdP no puede servir
- _Verificación vitest:_ `clears the session and does not attempt signoutRedirect`,
  `removes the token from sessionStorage`
  (`describe("logout — Google/production (no end_session_endpoint)")`)

## ADDED Requirements

### Requirement: copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1

`messages/{es,en}.json` MUST actualizar `loginWith` para referirse al IdP real (Google), en vez de
Keycloak.

D6 tiene TRES formas de denegar acceso (no existe fila de `users` para el email, `inactive`, cero
`project_ids`), pero el frontend solo puede distinguir DOS: `GET /me` que resuelve con éxito y dice
`inactive` o `project_ids: []` (dos causas en `SetSessionResult.no_access.cause`, ver
`authStore.ts`); la tercera causa (sin fila de `users`) se manifiesta como un 401 de `GET /me` en
sí mismo — indistinguible desde el frontend de una falla transitoria de red/5xx/timeout, porque el
401 no trae un discriminador en el cuerpo.

En consecuencia, `messages/{es,en}.json` MUST tener TRES mensajes de "sin acceso", no uno
colapsado y no tres específicos:
- `errorInactiveAccount` — causa `inactive_status`. MUST nombrar la acción del operador
  (reactivar la cuenta).
- `errorNoProjectAccess` — causa `empty_project_ids`. MUST nombrar la acción del operador
  (otorgar acceso a una colección).
- `errorAccessCheckFailed` — cubre `me_request_failed` (red/5xx/timeout O la tercera causa de D6,
  indistinguibles entre sí). MUST ser un genérico HONESTO: no debe prometer que reintentar
  resolverá el problema (cierto solo para una de las dos causas que cubre) ni inventar una causa
  específica que el frontend no puede confirmar.

Escribir tres mensajes específicos (uno por causa real de D6) sería una MENTIRA DE COBERTURA: el
tercero nunca podría mostrarse tal cual, porque el frontend no tiene forma de armarlo a partir de
un 401 sin cuerpo.

`errorNoAccess`, la clave única previa a este batch, MUST considerarse retirada — describía un
modelo ("una organización y un proyecto") que dejó de ser cierto tras D4/S1, y colapsaba las dos
causas distinguibles en un mensaje que no le decía al operador cuál de las dos acciones tomar. Los
dos locales MUST actualizarse en el mismo cambio; una clave sin traducción degrada a next-intl
mostrando la clave cruda en runtime.

#### Scenario: loginWith ya no menciona Keycloak

- **GIVEN** los dos locales `es.json`/`en.json`
- **WHEN** se lee la clave `loginWith`
- **THEN** ninguno de los dos menciona "Keycloak"
- _Verificación vitest:_ `test_login_copy_no_longer_mentions_keycloak`

#### Scenario: cada causa distinguible nombra la acción del operador

- **GIVEN** los dos locales
- **WHEN** se leen `errorInactiveAccount` y `errorNoProjectAccess`
- **THEN** ninguno de los dos afirma que se asigna "una organización" (falso tras D4/S1), y cada
  uno nombra una acción distinta (reactivar vs. otorgar acceso)
- _Verificación vitest:_ `test_error_no_access_copy_reflects_post_s1_access_model`,
  `names the operator action for each distinguishable cause`

#### Scenario: el genérico honesto no promete un arreglo específico

- **GIVEN** los dos locales
- **WHEN** se lee `errorAccessCheckFailed`
- **THEN** el texto no afirma que reintentar/volver a iniciar sesión resolverá el problema
- _Verificación vitest:_ `the honest-generic message does not promise a specific fix`

### Requirement: dev-auto-login-gateado-al-perfil-local

`devAutoLogin()` (y su renovación, `devRenew()`) MUST negarse a ejecutar el password grant cuando
el issuer configurado (`NEXT_PUBLIC_OIDC_ISSUER`) no tiene forma de Keycloak (`/realms/` en la
URL), incluso si `NEXT_PUBLIC_DEV_AUTOLOGIN === "true"`. El gate MUST basarse en la forma del
issuer, NO en `NODE_ENV` ni en un flag aislado: un build con el flag encendido por error mientras
apunta a Google MUST seguir negándose, en cualquier entorno, no solo en los que `NODE_ENV` llama
"production".

#### Scenario: DEV_AUTOLOGIN=true no alcanza contra Google

- **GIVEN** `NEXT_PUBLIC_DEV_AUTOLOGIN=true` y `NEXT_PUBLIC_OIDC_ISSUER` apuntando a Google
- **WHEN** `devAutoLogin()`
- **THEN** resuelve `false` SIN disparar ningún `fetch`
- _Verificación vitest:_ `refuses to run — and never makes a network request — when pointed at Google`

#### Scenario: DEV_AUTOLOGIN=true funciona contra Keycloak local

- **GIVEN** `NEXT_PUBLIC_DEV_AUTOLOGIN=true` y `NEXT_PUBLIC_OIDC_ISSUER` con forma de Keycloak
- **WHEN** `devAutoLogin()`
- **THEN** intenta el password grant contra `${issuer}/protocol/openid-connect/token`
- _Verificación vitest:_ `attempts the password grant when enabled against a Keycloak-shaped issuer`
