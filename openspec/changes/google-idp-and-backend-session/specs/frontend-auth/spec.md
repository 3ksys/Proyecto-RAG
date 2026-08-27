# Delta for frontend-auth

> Trazabilidad: `design.md` D1, D7, D8, D9, D11.
>
> Tres requirements se reescriben y uno se retira, y el que se retira NO es una
> simplificación: el silent renew usaba un iframe oculto, y Google responde su authorize
> endpoint con `X-Frame-Options: DENY` (medido con `curl`). El transporte no existe, así
> que retirarlo borra código que sería muerto — pero la CONSECUENCIA es observable y por
> eso queda enunciada como requirement, no como nota.

## MODIFIED Requirements

### Requirement: oidc-login-redirecta-al-idp

`login()` MUST construir la URL de autorización del IdP y navegar a ella, y MUST generar
y persistir el `code_verifier` y el `state` de PKCE **él mismo**, no delegarlos a
oidc-client-ts.

El motivo es mecánico, no de gusto: el intercambio de código ocurre en el BACKEND —medido,
Google lo rechaza sin `client_secret`, así que no puede ocurrir en el browser sin publicar
el secret en el bundle— y el backend necesita el `code_verifier`. oidc-client-ts lo guarda
en claves internas de su `stateStore`, así que leerlo de ahí ataría el login a una
disposición privada que una versión menor puede cambiar.

El challenge MUST ser **S256**. El verifier y el `state` MUST ir a `sessionStorage` y MUST
NOT ir a `localStorage` (riesgo R6), y MUST escribirse ANTES del redirect, porque el
browser abandona el documento.

La request de autorización MUST NOT pedir `access_type=offline` (design D7): no se quiere
refresh token del proveedor, y no pedirlo es lo que garantiza que no exista uno que
filtrar.

#### Scenario: login redirige al authorize endpoint del IdP con el challenge

- **GIVEN** issuer, client id y redirect uri configurados
- **WHEN** se llama `login()`
- **THEN** el browser navega al authorize endpoint del IdP
- **AND** la URL lleva `code_challenge` y `code_challenge_method=S256`
- **AND** lleva `response_type=code` y el `state`
- _Verificación vitest:_ `test_login_redirects_to_the_idp_authorization_endpoint`,
  `test_user_manager_configured_with_pkce_s256`

#### Scenario: el secreto del flow va a sessionStorage y nada a localStorage

- **GIVEN** un login que arranca
- **WHEN** se persiste el flow
- **THEN** el `code_verifier` está en `sessionStorage`
- **AND** `localStorage` queda vacío
- _Verificación vitest:_ "stores the flow secret in sessionStorage and NOTHING in
  localStorage" (`tests/unit/lib/auth/oidc.test.ts`), más la batería de
  `tests/unit/lib/auth/pkce.test.ts`, que incluye el **vector de referencia del RFC 7636**
  — el challenge se compara contra el par verifier/challenge que publica la propia
  especificación, así que un verde significa que coincide con el estándar y no solo
  consigo mismo

#### Scenario: no se pide offline access

- **GIVEN** un login que arranca
- **WHEN** se arma la URL de autorización
- **THEN** no lleva `access_type` ni `prompt`
- _Verificación vitest:_ "does not ask the IdP for offline access"

### Requirement: auth-callback-cambia-el-code-por-la-sesion-del-backend

`handleCallback()` MUST leer `code` y `state` de la URL, MUST verificar el `state` contra
el flow que ESTE browser inició, y MUST postear `code` + `code_verifier` a
`POST /auth/session`. MUST NOT intercambiar el código contra el IdP.

El verifier MUST consumirse de una sola vez: el flow guardado MUST borrarse pase lo que
pase, **incluido un `state` que no coincide**. Un verifier que sobrevive a un callback
fallido puede reusarse contra un segundo código, que es exactamente la reutilización que
PKCE existe para impedir.

Un `state` que no coincide, o la ausencia de flow guardado, MUST ser un fallo de login y
MUST NOT llegar al backend: es un callback que este browser no inició.

El token que se guarda en `authStore` MUST ser el del backend. El id_token del IdP MUST
NOT volver al browser.

#### Scenario: el callback guarda el token de sesión del backend

- **GIVEN** un callback con `code` y un `state` que coincide
- **AND** `POST /auth/session` responde con `session_token`
- **WHEN** corre `handleCallback`
- **THEN** `authStore.setSession` recibe ESE token
- **AND** el body posteado lleva el `code` y el `code_verifier` guardado
- _Verificación vitest:_ `test_handle_callback_calls_set_session_with_the_backend_session_token`,
  `test_handle_callback_redirects_to_home_on_success`

#### Scenario: un state que no coincide no llega al backend

- **GIVEN** un callback cuyo `state` no es el que este browser emitió
- **WHEN** corre `handleCallback`
- **THEN** no se hace ninguna request al backend
- **AND** redirige a `/login?error=callback_failed`
- **AND** el verifier guardado queda BORRADO
- _Verificación vitest:_ "refuses a callback whose state does not match — the CSRF case",
  "clears the stored verifier even when the callback fails — single use"

#### Scenario: el motivo del backend se propaga, y uno desconocido no

- **GIVEN** `POST /auth/session` responde 401 con un `code` de Problem Detail
- **WHEN** ese código es uno de los que la pantalla de login sabe mostrar
- **THEN** redirige a `/login?error=<ese código>`
- **WHEN** el código es uno que no conoce
- **THEN** redirige a `/login?error=callback_failed`
- **AND** esa segunda mitad importa: el `code` cruza una frontera de confianza, y
  propagar un valor desconocido pondría lo que dijera la respuesta en la URL y
  renderizaría una clave cruda al usuario
- _Verificación vitest:_ "forwards the backend's %s code to the login page",
  "falls back to the generic code when the backend sends one it does not know"

#### Scenario: el store se limpia cuando el intercambio falla

- **GIVEN** un callback cuyo intercambio el backend rechaza
- **WHEN** corre `handleCallback`
- **THEN** `authStore.clear()` fue llamado
- **AND** esto no es simetría: una sesión anterior puede seguir sembrada, y dejarla
  mandaría a la persona a `/login` mientras `AuthGuard` todavía la cree autenticada
- _Verificación vitest:_ `test_handle_callback_clears_store_and_redirects_on_error`

### Requirement: copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1

`messages/{es,en}.json` MUST nombrar Google en `loginWith`, y MUST NOT nombrar ningún IdP
retirado (Keycloak, Cognito).

Hasta este cambio la copy era **deliberadamente neutra** y este requirement estaba
pendiente: nombrar Google mientras dev autenticaba contra Cognito fue la única pieza de la
migración anterior que se embarcó sin gate. Ahora es exacto, porque el frontend postea a
`POST /auth/session` y no puede funcionar hasta que exista la configuración de firma — o
sea que la copy viaja en el mismo despliegue que el flip, no antes.

#### Scenario: la copy nombra Google y no nombra un IdP retirado

- **GIVEN** los dos locales
- **WHEN** se lee `auth.loginWith`
- **THEN** contiene "google"
- **AND** no contiene "keycloak" ni "cognito"
- _Verificación vitest:_ `test_login_copy_names_google_as_the_real_idp`,
  `test_login_copy_no_longer_mentions_keycloak`

## REMOVED Requirements

### Requirement: silent-renew-antes-del-vencimiento

**Retirado.** El mecanismo no puede existir contra Google, y eso está MEDIDO, no inferido:

```
$ curl -D - "https://accounts.google.com/o/oauth2/v2/auth?..."
X-Frame-Options: DENY
```

`silentRenew` usaba `signinSilent({prompt:'none'})`, que oidc-client-ts implementa con un
**iframe oculto**. Google rehúsa ser embebido, así que el transporte no existe. Retirarlo
borra código que sería muerto; no es una función que se decidió no soportar.

**La consecuencia SÍ es observable y queda como requirement nuevo abajo**, porque un
cambio de comportamiento que no se enuncia es un cambio que alguien va a reportar como
bug.

## ADDED Requirements

### Requirement: un-401-termina-la-sesion-en-vez-de-intentar-recuperarla

Un HTTP 401 MUST limpiar `authStore` y MUST NOT intentar renovación alguna **en el
camino de producción**. La sesión termina y `AuthGuard`, que observa el estado `anon`, MUST
llevar a `/login`.

**Excepción acotada, declarada porque la primera versión de este requirement decía "MUST
NOT intentar renovación alguna" sin calificar, y el código la contradecía** (lo señaló la
lente de reliability del 4R): con `NEXT_PUBLIC_DEV_AUTOLOGIN === "true"` un 401 todavía
dispara UN reintento de `devRenew()`. Es un bypass de dev preexistente, gateado además a un
issuer con forma de realm de Keycloak, distinto del `silentRenew` retirado. Un MUST
incondicional que el código no cumple es peor que uno acotado: convierte el spec en algo
que nadie puede usar para verificar.

**Es un cambio de comportamiento, no una limpieza**: antes un 401 intentaba recuperarse.
Con una sesión de 8 h y sin mecanismo de renovación, un 401 significa vencida o revocada,
y ninguna de las dos se recupera sin volver a loguearse.

El timer proactivo que disparaba ~60 s antes del `exp` MUST desaparecer, no convertirse en
un logout anticipado: terminar la sesión ANTES de que expire es peor que dejar que el
próximo request reciba el 401.

#### Scenario: un 401 limpia y no renueva

- **GIVEN** una sesión sembrada
- **WHEN** una request recibe 401
- **THEN** `authStore.clear()` fue llamado
- **AND** no se intentó ninguna renovación
- _Verificación vitest:_ `test_api_client_clears_and_attempts_no_renewal_on_401`

#### Scenario: un 401 lento sigue reportándose como 401 y no como timeout

- **GIVEN** una llamada de renovación sin acotar por el `AbortSignal` (`devRenew`, el
  único que queda)
- **AND** el timer de timeout dispara mientras esa llamada está pendiente
- **WHEN** la request termina
- **THEN** el error es el 401 deliberado, no un timeout
- **AND** este escenario se CONSERVA reapuntado: la propiedad (RESIL-002/RISK-002) no
  cambió, cambió cuál es la llamada sin acotar que la demuestra. Borrarlo junto con
  `silentRenew` habría perdido la garantía
- _Verificación vitest:_ `test_a_slow_401_renewal_does_not_get_misreported_as_a_timeout`
