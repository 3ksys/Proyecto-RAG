# Delta for frontend-auth

> Trazabilidad: `design.md` §7 refinamiento 2 (GET /me adelantado a S1), §7 S2 (copy de login).
> D2/D3: el IdP ya no es fuente de permisos; `org_id`/`project_ids`/`roles` se leen de `GET /me`.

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
el IdP la publica/soporta. MUST NOT dejar restos del token en `sessionStorage` ni en
`localStorage` tras el logout. MUST NOT llamar a ningún endpoint de revocación server-side propio
del backend — no existe uno (ver más abajo).

**(Previamente: "invoque `UserManager.signoutRedirect()` para cerrar la sesión en Keycloak (SLO —
Single Logout)". La implementación real de `logout()` (`lib/auth/oidc.ts:366-389`) ya era más
matizada que ese enunciado — tiene una rama `NEXT_PUBLIC_COGNITO_DOMAIN` porque Cognito TAMPOCO
publica `end_session_endpoint`, y llama a `manager.signoutRedirect()` únicamente en la rama
"ninguno de los anteriores" (hoy, Keycloak local). Google, verificado contra
`https://accounts.google.com/.well-known/openid-configuration` (identity-authz-and-areas §5),
tampoco publica `end_session_endpoint` — el mismo problema que motivó la rama de Cognito. La forma
EXACTA de la rama para Google (¿un tercer `if`? ¿colapsar las dos ramas de "IdP sin SLO propio" en
una?) es una decisión de implementación que se toma en el batch de frontend (tasks.md 4.5,
bloqueado sin el proyecto de Google Cloud del usuario) — este requirement fija el comportamiento
OBSERVABLE (`clear()` siempre corre; nunca se cuelga ni revienta esperando una redirección que el
IdP no puede servir), no la forma del código.)**

**(Previamente, además: "No se requiere llamar al endpoint `POST /logout` del backend en el MVP (la
revocación del `jti` es best-effort...)" — la implementación real SÍ llama a ese endpoint hoy
(`revokeAccessTokenServerSide()`, `lib/auth/oidc.ts:349-364`, best-effort, antes de `clear()`). Ese
endpoint, `POST /auth/logout`, fue RETIRADO por identity-authz-and-areas §5 [`jwt-revocation`
§insercion-en-blacklist-con-ttl, `auth-integration-tests` §escenario-token-revocado-401]: Google no
emite `jti` estable, así que no hay clave de blacklist que insertar, y la revocación real ahora es
una acción de ADMIN —`status`/`tokens_valid_from`— nunca algo que el botón de logout del propio
usuario dispare. `revokeAccessTokenServerSide()` y su llamada deben ELIMINARSE en el batch de
frontend — dejarla haría un `fetch` a una ruta 404, silenciada por el propio contrato best-effort de
la función (no rompería nada visible), pero sería código muerto llamando a un endpoint que ya no
existe.)**

#### Scenario: logout contra Keycloak local sigue usando signoutRedirect

- **GIVEN** ningún dominio Cognito configurado (`NEXT_PUBLIC_COGNITO_DOMAIN` vacío) y el IdP
  configurado es Keycloak local, que SÍ publica `end_session_endpoint`
- **AND** `UserManager.signoutRedirect` mockeado, `authStore.clear` espiado
- **WHEN** `await logout()`
- **THEN** `authStore.clear` es llamado, y luego `UserManager.signoutRedirect` exactamente una vez
- _Verificación vitest:_ `test_logout_calls_clear_then_signout_redirect` (test YA EXISTENTE, sin
  cambios — sigue siendo el comportamiento correcto contra Keycloak local)

#### Scenario: logout ya no llama a POST /auth/logout (endpoint retirado)

- **GIVEN** un usuario autenticado con un `accessToken` válido
- **WHEN** `await logout()`
- **THEN** ningún `fetch` se dispara contra `/auth/logout` — la función
  `revokeAccessTokenServerSide()` y su invocación fueron eliminadas
- _Verificación vitest:_ pendiente de implementación en el batch de frontend (tasks.md 4.5,
  bloqueado sin credencial de Google Cloud); el test existente
  `describe("logout — revocación server-side del JTI")` (`oidc.test.ts:316`) queda OBSOLETO y debe
  eliminarse en ese mismo batch, no antes — este delta lo señala para que no se pierda.

#### Scenario: logout contra un IdP sin end_session_endpoint no revienta (Google)

- **GIVEN** el IdP configurado no publica `end_session_endpoint` (el caso real de Google — mismo
  síntoma que ya motivó la rama de Cognito hoy)
- **AND** `authStore.clear` espiado
- **WHEN** `await logout()`
- **THEN** `authStore.clear` es llamado igual, y `logout()` no lanza ni cuelga esperando una
  redirección que el IdP no puede servir
- _Verificación vitest:_ pendiente de implementación en el batch de frontend (tasks.md 4.5,
  bloqueado sin credencial de Google Cloud)

## ADDED Requirements

### Requirement: copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1

`messages/{es,en}.json` MUST actualizar `loginWith` para referirse al IdP real (Google), en vez de
Keycloak. `errorNoAccess` MUST describir el modelo post-S1: un admin crea la fila de usuario y le
asigna un rol — no "una organización y un proyecto" (hay un solo org, D4). Los dos locales MUST
actualizarse en el mismo cambio; una clave sin traducción degrada a next-intl mostrando la clave
cruda en runtime.

#### Scenario: loginWith ya no menciona Keycloak

- **GIVEN** los dos locales `es.json`/`en.json`
- **WHEN** se lee la clave `loginWith`
- **THEN** ninguno de los dos menciona "Keycloak"
- _Verificación vitest:_ `test_login_copy_no_longer_mentions_keycloak`

#### Scenario: errorNoAccess describe el modelo de acceso post-S1

- **GIVEN** los dos locales
- **WHEN** se lee `errorNoAccess`
- **THEN** el texto no afirma que se asigna "una organización" (falso tras D4/S1)
- _Verificación vitest:_ `test_error_no_access_copy_reflects_post_s1_access_model`
