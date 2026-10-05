# Delta for frontend-auth

Base: `openspec/specs/frontend-auth/spec.md`. Fuente de las decisiones: `design.md` D1, D2, D3.b, D4
(cerradas; este delta las transcribe, no las reabre).

- **ADDED** `la-sesion-se-entrega-entre-pestanas-del-mismo-origen` (handoff, D1 + D2 + D4).
- **MODIFIED** `token-en-memoria-nunca-localStorage`: el handoff no persiste nada nuevo; la cita por
  número de línea `authStore.ts:207-214` (derivada, hoy `:215-218`) se reemplaza por símbolo.
- **MODIFIED** `logout-limpia-token-y-revoca-sesion`: se **invierte** — de "MUST NOT llamar a ningún
  endpoint de revocación" a "MUST llamar a `DELETE /auth/session`" (D3).
- **MODIFIED** `auth-guard-redirige-no-autenticados`: `authenticating` ahora lo pone el handoff, y la
  redirección relee el estado al disparar (design V7).
- **MODIFIED** `use-can-consulta-permisos-nombrados-resueltos-por-el-backend`: una aclaración. Sin
  ella, `canCreatePersonalProject = canDo(...) || isAdminSubject(...)` se lee como una violación de
  "MUST NOT re-derivar permisos a partir de un rol". `useCan`/`canDo` no cambian.

Re-leídos **sin cambio**: `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla` (el 401 sigue
local: el handoff no lo difunde), `dev-auto-login-gateado-al-perfil-local` (`/login` está excluida
del handoff), `api-client-adjunta-bearer-y-maneja-errores-http` (el revoke NO pasa por `apiClient`).

> **Desviación de tamaño declarada:** los bloques MODIFIED se copian enteros (regla del skill) y el
> requirement ADDED transcribe un protocolo completo; el presupuesto de 650 palabras no alcanza.

## ADDED Requirements

### Requirement: la-sesion-se-entrega-entre-pestanas-del-mismo-origen

`lib/auth/sessionHandoff.ts` MUST exportar `startSessionHandoff(deps)`, que devuelve `stop()`.
Importar el módulo MUST NOT construir ningún canal ni cambiar el estado del store: el arranque MUST
ser explícito, desde un `useEffect` de montaje de `app/providers.tsx`. El canal MUST salir de
`deps.createChannel`; si `BroadcastChannel` no existe, `start` MUST NOT hacer nada y la pestaña se
comporta como antes de este cambio.

**Mensajes.** Solo tres formas, todas con `v: 1`: `{v,type:"session-request",nonce}`,
`{v,type:"session-offer",nonce,token}` y `{v,type:"logout"}`. Todo mensaje MUST pasar por
`parseSessionMessage`: objeto, `v === 1`, `type` conocido, `nonce` que cumple
`/^[A-Za-z0-9-]{16,64}$/` y `token` de tres segmentos base64url de hasta 8192 caracteres. Cualquier
otra cosa MUST ignorarse en silencio. El nonce MUST salir de `crypto.randomUUID()` (respaldo: 16 bytes
de `getRandomValues` en hex); correlaciona, no es un control de seguridad.

**Quien pide.** `start` MUST pedir solo si no hay token en `sessionStorage`, el estado es `anon` y la
ruta actual no está en `HANDOFF_EXCLUDED_PATHS` (`/login`, `/logout`, `/auth/callback`: toda página
de `app/(auth)/`). Al pedir MUST poner `authenticating` y esperar `HANDOFF_WAIT_MS = 400`
(inyectable). La primera oferta cuyo nonce coincide con el pendiente MUST adoptarse con
`setSession(token)` —que revalida `exp` y llama a `GET /me`— anulando el pendiente y el timer; toda
oferta posterior o con otro nonce MUST ignorarse. Al vencer la espera, MUST llamar `clear()` **solo
si** el estado sigue en `authenticating` (CAS). Si `setSession` falla (D4), MUST quedar
`console.warn("[auth] session handoff refused:", reason)` y MUST NOT agregarse mensaje en la UI.
Si `setSession` **rechaza** (p. ej. `sessionStorage` lanza por cuota, antes de su primer cambio de
estado), MUST aplicarse el mismo CAS que al vencer la espera: `clear()` solo si el estado sigue en
`authenticating`, porque el timer ya se canceló al adoptar y nada más sacaría al store de ahí.

**Quien responde.** MUST responder solo una pestaña con `status === "authed"`, `accessToken` y
`exp*1000 - now >= OFFER_MIN_REMAINING_MS = 60_000`. La oferta MUST llevar exactamente
`{v,type,nonce,token}`. MUST NOT viajar el refresh token de dev: `sessionHandoff.ts` MUST NOT importar
`oidc.ts`.

**Logout recibido.** Si el estado no es `anon`: anular el pendiente, cancelar el timer y llamar
`clear()`. Si la pestaña estaba `resolving`, la respuesta tardía de `GET /me` MUST NOT devolverla a
`authed`: `setSession` resuelve `{ ok: false, reason: 'superseded' }` sin escribir nada cuando el
store dejó de tener su token (limpiado o reemplazado por otro `setSession`).
MUST NOT reenviar el aviso ni llamar a `logout()`. Los `clear()` por 401 o por falla de
`setSession` MUST quedar locales: `authStore.ts` y `lib/api/client.ts` MUST NOT importar
`sessionHandoff`.

**`stop()`** MUST cerrar el canal, cancelar el timer y, si quedó un pedido pendiente, devolver
`authenticating → anon`. `start → stop → start` (Strict Mode) MUST volver a pedir.

**Pérdidas aceptadas (MUST cumplirse así):** dos cuentas distintas no conviven en dos pestañas; una
carga anónima en frío espera hasta 400 ms antes de `/login`; si el handoff falla, la URL pedida se
pierde, como hoy (no existe `redirect=`).

#### Scenario: una pestaña nueva adopta la sesión de una pestaña autenticada

- **GIVEN** un bus falso con una pestaña `authed` cuyo token vence en más de 60 s
- **WHEN** otra pestaña sin token arranca el handoff en `/chat`
- **THEN** pasa a `authenticating`, recibe la oferta con su nonce y llama `setSession(token)` una vez
- _Verificación vitest:_ `test_handoff_adopts_the_first_offer_matching_the_pending_nonce` (`tests/unit/lib/auth/sessionHandoff.test.ts`, a crear)

#### Scenario: ofertas ajenas, tardías o mal formadas se ignoran

- **GIVEN** un pedido pendiente
- **WHEN** llega una oferta con otro nonce, una después de adoptar, o cada forma inválida de la tabla
- **THEN** `setSession` no se llama por ninguna de ellas
- _Verificación vitest:_ `test_handoff_ignores_foreign_late_and_malformed_messages` (`sessionHandoff.test.ts`, a crear)

#### Scenario: la espera es exactamente de 400 ms y el timeout respeta el CAS

- **GIVEN** timers falsos y ninguna pestaña que responda
- **WHEN** transcurren 399 ms y luego 400 ms
- **THEN** a los 399 ms el estado sigue en `authenticating` y a los 400 ms es `anon`
- **AND** si el estado ya era `resolving` o `authed` al vencer, `clear()` no se llama
- _Verificación vitest:_ `test_handoff_times_out_at_400ms_and_clears_only_while_authenticating` (`sessionHandoff.test.ts`, a crear)

#### Scenario: una adopción que rechaza no deja la pestaña en authenticating

- **GIVEN** una oferta adoptada cuyo `setSession` rechaza mientras el estado sigue en `authenticating`
- **WHEN** se resuelve el rechazo
- **THEN** el estado es `anon`; y si otro camino ya lo había llevado a `authed`, `clear()` no se llama
- _Verificación vitest:_ `test_handoff_adoption_rejection_clears_only_while_authenticating` (`sessionHandoff.test.ts`, a crear)

#### Scenario: no pide en rutas excluidas, con token guardado ni sin BroadcastChannel

- **GIVEN** la ruta `/login`, `/logout` o `/auth/callback`; o un token en `sessionStorage`; o `createChannel` que devuelve `null`
- **WHEN** se llama `start`
- **THEN** no se envía ningún `session-request` y el estado no cambia
- **AND** cada `page.tsx` de `app/(auth)/` figura en `HANDOFF_EXCLUDED_PATHS`
- _Verificación vitest:_ `test_handoff_does_not_request_on_excluded_routes_stored_token_or_missing_channel` (`sessionHandoff.test.ts`, a crear)
- _Verificación vitest:_ `test_every_auth_group_page_is_in_handoff_excluded_paths` (`sessionHandoff.test.ts`, estructural, a crear)

#### Scenario: solo responde una pestaña authed con al menos 60 s de vida

- **GIVEN** una pestaña que recibe un `session-request`
- **WHEN** está `authed` con `exp` en +60 s exactos, en +59,999 s, o está `resolving`
- **THEN** responde solo en el primer caso, con una oferta de claves exactamente `{v,type,nonce,token}`
- _Verificación vitest:_ `test_handoff_responder_requires_authed_and_60s_margin_and_sends_only_the_access_token` (`sessionHandoff.test.ts`, a crear)

#### Scenario: el refresh de dev no es alcanzable y un 401 no avisa a otras pestañas

- **GIVEN** el árbol de `apps/frontend`
- **WHEN** se leen los imports de `sessionHandoff.ts`, `authStore.ts` y `lib/api/client.ts`
- **THEN** `sessionHandoff.ts` no importa `oidc`, y ni `authStore.ts` ni `client.ts` importan `sessionHandoff`
- _Verificación vitest:_ `test_session_handoff_import_boundaries` (`sessionHandoff.test.ts`, estructural, a crear)

#### Scenario: un logout recibido limpia sin reenviar

- **GIVEN** una pestaña `authed` y otra con un pedido pendiente
- **WHEN** llega `{v:1,type:"logout"}`
- **THEN** las dos llaman `clear()` y ninguna llama `postMessage` ni `logout()`
- **AND** una pestaña `resolving` que recibe el aviso termina `anon`, sin claims ni token, aunque `GET /me` responda después
- _Verificación vitest:_ `test_handoff_received_logout_clears_without_rebroadcast` (`sessionHandoff.test.ts`, a crear)
- _Verificación vitest:_ `test_a_resolving_tab_that_receives_logout_ends_anon_even_if_me_answers_late` (`sessionHandoff.test.ts`)
- _Verificación vitest:_ `test_set_session_cleared_while_me_is_pending_ends_anon` (`authStore.test.ts`)
- _Verificación vitest:_ `test_set_session_superseded_by_a_newer_token_is_not_overwritten_by_the_older_me` (`authStore.test.ts`)

#### Scenario: importar no arranca nada, y start/stop/start vuelve a pedir

- **GIVEN** el módulo importado sin llamar a `start`
- **WHEN** se observa `createChannel`, y luego se ejecuta `start → stop → start`
- **THEN** importar no construye canal; `stop` devuelve `authenticating → anon`; el segundo `start` envía un pedido nuevo
- _Verificación vitest:_ `test_handoff_has_no_import_side_effects_and_survives_strict_mode_restart` (`sessionHandoff.test.ts`, a crear)

## MODIFIED Requirements

### Requirement: token-en-memoria-nunca-localStorage

`authStore.setSession(token: string)` MUST almacenar el `access_token` exclusivamente en:
1. El estado Zustand en memoria (`authStore.accessToken`), y
2. `sessionStorage` bajo la clave `'mobeats_kb.access_token'` (respaldo para sobrevivir
   un reload de pagina).

MUST NOT llamar `localStorage.setItem` en ninguna ruta de codigo de `authStore`, `oidc.ts`,
`useAuth.ts` ni `sessionHandoff.ts`. `authStore.clear()` MUST eliminar el token del estado Zustand Y de
`sessionStorage`. Al montar el `AuthProvider` (en `app/providers.tsx`), MUST rehidratar
el store leyendo `sessionStorage` si existe un token previo, para sobrevivir reload
sin forzar re-login; sin embargo, MUST validar la expiracion (`claims.exp`) antes de
marcar `status: 'authed'` — si el token expiró, MUST llamar `authStore.clear()` y MUST NOT
intentar renovación alguna.

**El handoff entre pestañas no agrega almacenamiento.** Un token recibido de otra pestaña
(`la-sesion-se-entrega-entre-pestanas-del-mismo-origen`) MUST entrar solo por `setSession`, y por lo
tanto queda en la memoria y el `sessionStorage` **de la pestaña que lo adoptó**. `BroadcastChannel`
no persiste nada. El `sessionStorage` sigue siendo por pestaña.

La validación de `exp` MUST ocurrir en `setSession`, no solo en la rehidratación: tanto
`handleCallback()` como la rehidratación eager —y ahora la adopción por handoff— pasan por ahí, así
que un token con reloj desfasado, replayado o recién vencido no puede dejar la UI en `authed`
(`apps/frontend/stores/authStore.ts::setSession` — un `exp` pasado llama `get().clear()` y
resuelve `{ ok: false, reason: 'expired' }`, sin ninguna llamada de renovación).

**(Previamente esta cláusula decía "MUST llamar `silentRenew()` o limpiar". `silentRenew`
está RETIRADO — ver [RETIRADO](#retirado-silent-renew-antes-del-vencimiento) — así que la
única rama que queda es limpiar.)**
(Previously: el token solo podía llegar por login o rehidratación, la prohibición de `localStorage` no
nombraba `sessionHandoff.ts`, y la cita apuntaba a `authStore.ts:207-214`, que había derivado.)

#### Scenario: setSession guarda en sessionStorage pero no en localStorage

- **GIVEN** `authStore` con estado inicial limpio
- **AND** `localStorage.setItem` espiado
- **AND** `sessionStorage.setItem` espiado
- **WHEN** `authStore.setSession('test-token')`
- **THEN** `sessionStorage.setItem` es llamado con `('mobeats_kb.access_token', 'test-token')`
- **AND** `localStorage.setItem` NO es llamado en ningún momento
- _Verificacion vitest:_ `test_set_session_stores_in_session_storage_not_local_storage`

#### Scenario: clear elimina el token de sessionStorage

- **GIVEN** `authStore` con token activo en estado y sessionStorage
- **WHEN** `authStore.clear()`
- **THEN** `sessionStorage.removeItem` es llamado con `'mobeats_kb.access_token'`
- **AND** `authStore.accessToken` es `null`
- **AND** `authStore.status` es `'anon'`
- _Verificacion vitest:_ `test_clear_removes_token_from_session_storage`

#### Scenario: rehidratacion en mount no usa localStorage

- **GIVEN** `sessionStorage` con `'mobeats_kb.access_token'` = un JWT valido no expirado
- **AND** `localStorage.getItem` espiado
- **WHEN** se llama `rehydrateFromSessionStorage(store)` directamente (no vía mount de
  `AuthProvider`/`providers.tsx`)
- **THEN** `authStore.accessToken` es igual al token de sessionStorage
- **AND** `authStore.status` es `'authed'`
- **AND** `localStorage.getItem` NO es llamado
- _Verificacion vitest:_ `test_rehydrates_from_session_storage_and_never_writes_local_storage`
  (`authStore.test.ts:792`) — reapuntado desde
  test_auth_provider_rehydrates_from_session_storage_not_local_storage

#### Scenario: un token adoptado por handoff no toca localStorage

- **GIVEN** un bus falso con una oferta válida y `localStorage.setItem` espiado
- **WHEN** la pestaña adopta la oferta
- **THEN** el token queda en el `sessionStorage` de esta pestaña y `localStorage.setItem` NO es llamado
- _Verificación vitest:_ `test_handoff_adoption_writes_only_session_storage` (`sessionHandoff.test.ts`, a crear)

---

### Requirement: logout-limpia-token-y-revoca-sesion

`lib/auth/oidc.ts` MUST exportar `logout()` que, **en este orden**: (1) capture el `accessToken`
vigente **antes** de limpiar; (2) si había token, **inicie** sin esperar `DELETE /auth/session` con
ese token (`backend-session-tokens §delete-auth-session-revoca-las-sesiones-del-propio-llamante`);
(3) llame `authStore.clear()` para limpiar token y claims del estado y de `sessionStorage`;
(4) difunda `{v:1,type:"logout"}` a las otras pestañas
(`la-sesion-se-entrega-entre-pestanas-del-mismo-origen`; sin handoff corriendo —una carga completa de
`/logout`— por un canal de un solo uso; no-op solo sin `BroadcastChannel`); y (5) redirija a la
pantalla de logout del IdP SOLO cuando el issuer configurado tiene forma de Keycloak
(`NEXT_PUBLIC_OIDC_ISSUER` contiene `/realms/`), esperando antes el revoke. Contra cualquier otro
issuer (Google en producción) `logout()` MUST NOT esperar el revoke ni intentar `signoutRedirect()`.

La limpieza local (3) y el aviso (4) MUST ocurrir **siempre**, aunque el revoke falle, cuelgue o no
haya token. El revoke MUST ir por `fetch` directo —MUST NOT pasar por `apiClient`, cuyo 401 en dev
vuelve a loguear— con `Authorization: Bearer`, `keepalive: true` y un timeout de
`REVOKE_REQUEST_TIMEOUT_MS = 5_000`, y MUST NOT rechazar: un 401 se ignora en silencio; un error de
red, un timeout o un 5xx dejan `console.warn("[auth] server-side revocation failed; local session cleared", …)`.
MUST NOT mostrarse nada en la UI. MUST NOT llamarse `/auth/logout` en ninguna circunstancia. MUST NOT
dejar restos del token en `sessionStorage` ni en `localStorage`.

**Por qué ahora sí hay llamada al backend (D3):** con el handoff, una pestaña congelada que no recibe
el aviso conserva un token válido (TTL 8 h) y podría volver a entregarlo. El revoke sube
`users.tokens_valid_from` del propio usuario. **Pérdida aceptada por el usuario:** el logout cierra
también sus sesiones en otros dispositivos y navegadores. `POST /auth/logout` y la blacklist de
`jti` siguen RETIRADOS (ADR-038): la ruta nueva es otra.

**Por qué no hay redirect de IdP contra Google:** Google no publica `end_session_endpoint`
(verificado contra `https://accounts.google.com/.well-known/openid-configuration`), y
`UserManager.signoutRedirect()` resuelve ese endpoint del discovery de OIDC — no puede funcionar
sin uno.

**Decisión de implementación resuelta (`oidc.ts::_isLocalKeycloakProfile`):** el gate de SLO es
estático: `NEXT_PUBLIC_OIDC_ISSUER` con forma de URL de Keycloak (`/realms/` en la ruta), la misma
señal que gatea `devAutoLogin` (`dev-auto-login-gateado-al-perfil-local`).

**Huecos declarados, no cubiertos:** una pestaña que abre `/logout` sin token avisa pero no puede
revocar (design V11); en dev con Keycloak, el `_devRenewTimer` de una pestaña que recibió el aviso
puede re-loguearla (design V10).
(Previously: `logout()` MUST NOT llamaba a ningún endpoint de revocación propio — "revocar es
exclusivamente una acción de ADMIN, nunca algo que el botón de logout dispare" — y no avisaba a otras
pestañas.)

#### Scenario: logout contra Keycloak local espera el revoke y sigue usando signoutRedirect

- **GIVEN** `NEXT_PUBLIC_OIDC_ISSUER` con forma de Keycloak, `UserManager.signoutRedirect` mockeado
- **WHEN** `await logout()`, con el revoke exitoso o fallido
- **THEN** `authStore.clear` es llamado, el `DELETE` se resuelve antes, y `signoutRedirect` se llama exactamente una vez en los dos casos
- _Verificación vitest:_ `test_logout_calls_clear_then_signout_redirect` (`describe("logout — local Keycloak (SLO still applies)")`), ampliado

#### Scenario: logout revoca con el token previo a clear y nunca llama a /auth/logout

- **GIVEN** un usuario autenticado y `fetch` espiado, en cualquier configuración de IdP
- **WHEN** `await logout()`
- **THEN** hay exactamente un `DELETE …/auth/session` con el Bearer del token capturado antes de `clear()` y `keepalive: true`
- **AND** ningún `fetch` va a `/auth/logout`
- _Verificación vitest:_ `revokes the server session with the pre-clear token and never calls /auth/logout` (`oidc.test.ts`), reemplaza a `never calls fetch, regardless of outcome`

#### Scenario: si el revoke falla o cuelga, la sesión local se limpia y se avisa igual

- **GIVEN** `fetch` que rechaza, o que nunca resuelve, con issuer de Google
- **WHEN** `await logout()`
- **THEN** `logout()` resuelve sin lanzar, `clear()` y el aviso ocurren, y queda un `console.warn`
- _Verificación vitest:_ `clears and broadcasts even when the revocation fails or hangs` (`oidc.test.ts`, a crear)

#### Scenario: sin token no hay revoke pero sí aviso

- **GIVEN** `authStore` sin `accessToken`
- **WHEN** `await logout()`
- **THEN** no hay ningún `fetch` y el aviso `logout` se difunde igual
- _Verificación vitest:_ `broadcasts logout without a fetch when there is no token` (`oidc.test.ts`, a crear)
- _Verificación vitest:_ `test_full_load_of_logout_page_broadcasts_logout_to_other_tabs_exactly_once` (`tests/unit/app/logout-page-broadcast.test.tsx`)
- _Verificación vitest:_ `test_broadcast_logout_without_a_running_handoff_posts_on_a_one_shot_channel` (`sessionHandoff.test.ts`)
- _Verificación playwright:_ `abrir_logout_en_otra_pestana_cierra_las_demas` (`tests/e2e/session-handoff.spec.ts`)

#### Scenario: logout contra un IdP sin end_session_endpoint no revienta (Google/producción)

- **GIVEN** `NEXT_PUBLIC_OIDC_ISSUER` SIN forma de Keycloak, y `authStore.clear` espiado
- **WHEN** `await logout()`
- **THEN** `authStore.clear` es llamado, `getUser()`/`signoutRedirect()` NUNCA se invocan, y `logout()` no lanza ni cuelga
- _Verificación vitest:_ `clears the session and does not attempt signoutRedirect`, `removes the token from sessionStorage` (`describe("logout — Google/production (no end_session_endpoint)")`)

---

### Requirement: auth-guard-redirige-no-autenticados

El `AuthGuard` implementado en `app/(app)/layout.tsx` MUST redirigir a `/login`
usando `router.replace('/login')` si `authStore.status` es `'anon'` al disparar la redirección.
La redirección MUST ir diferida y MUST **releer** el estado al disparar: el efecto del guard corre
antes que el de `Providers`, que es el que arranca el handoff entre pestañas
(`la-sesion-se-entrega-entre-pestanas-del-mismo-origen`) y pone `authenticating`.
Las rutas bajo `(app)/` (`/chat`, `/sources`) MUST estar protegidas por este guard.
Las rutas de `app/(auth)/` (`/login`, `/logout`, `/auth/callback`) MUST ser publicas (sin guard).
El guard MUST renderizar `null` (o un spinner) mientras `status === 'authenticating'`
para evitar un flash de contenido protegido durante la rehidratacion del store o la espera del
handoff (hasta `HANDOFF_WAIT_MS`). MUST NOT redirigir si `status === 'authenticating'` — esperar a
que el estado resuelva. La redirección MUST NOT llevar un parámetro `redirect=`: si el handoff falla,
la URL pedida se pierde, como antes de este cambio.
(Previously: nada en producción ponía `authenticating`, y la redirección no estaba atada a releer el
estado diferido.)

#### Scenario: AuthGuard redirige a /login si el usuario no esta autenticado

- **GIVEN** `authStore` con `status: 'anon'`
- **WHEN** `AuthGuard` renderiza (RTL `render(<AuthGuard><Page /></AuthGuard>)`)
- **THEN** `router.replace` es llamado con `'/login'`
- **AND** el contenido protegido `<Page />` NO es renderizado
- _Verificacion vitest:_ `test_auth_guard_redirects_to_login_when_anon`

#### Scenario: AuthGuard renderiza el children si el usuario esta autenticado

- **GIVEN** `authStore` con `status: 'authed'` y `claims` validos
- **WHEN** `AuthGuard` renderiza con `<Page />`
- **THEN** `<Page />` es renderizado sin redireccion
- _Verificacion vitest:_ `test_auth_guard_renders_children_when_authed`

#### Scenario: AuthGuard muestra spinner mientras status es authenticating

- **GIVEN** `authStore` con `status: 'authenticating'`
- **WHEN** `AuthGuard` renderiza
- **THEN** NO redirige a `/login`
- **AND** el contenido protegido NO es renderizado (o se muestra el spinner)
- _Verificacion vitest:_ `test_auth_guard_shows_spinner_while_authenticating`

#### Scenario: con Providers y sin token, el guard no redirige antes de vencer la espera del handoff

- **GIVEN** `Providers` + `AuthGuard` montados sin token, con un canal falso que no responde
- **WHEN** transcurren menos de 400 ms y luego 400 ms
- **THEN** no hay `router.replace` antes de los 400 ms, y sí `router.replace('/login')` después
- _Verificación vitest:_ `test_providers_and_guard_wait_for_the_handoff_before_redirecting` (`tests/unit/providers.test.tsx`, a crear)

---

### Requirement: use-can-consulta-permisos-nombrados-resueltos-por-el-backend

`lib/auth/useCan.ts` MUST exportar un hook que responda **por permiso nombrado**, no por tier de
acción: recibe el identificador de uno de los 5 permisos de plataforma o de los 6 de
administración y retorna `boolean`.

MUST leer los permisos **ya resueltos** que llegan en la respuesta de identidad
(`la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad`, `level-access-grants`), que es la
única fuente de permisos del frontend. MUST NOT re-derivar permisos a partir de un rol, un nivel ni
ninguna tabla local: MUST NOT existir en el frontend ninguna tabla que mapee sujeto → permisos. Un
espejo local de la tabla del backend es precisamente lo que este delta retira.

**Un predicado de acción no es un permiso re-derivado.** Un punto de decisión enumerado en
`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado` MAY combinar `canDo(permiso)` con
`isAdminSubject` en un predicado propio, en un archivo propio que no sea `useCan.ts`. Hoy existe uno
solo: `lib/auth/canCreatePersonalProject.ts`. Ese predicado MUST NOT cambiar lo que devuelve `canDo`:
`canDo("crear_proyectos")` sigue en `false` para el Admin.

MUST retornar `false` cuando la identidad es `null` (usuario no autenticado) y cuando el permiso
consultado no está en el conjunto resuelto — la ausencia significa denegado, igual que en el
backend. MUST ser lógica pura (sin efectos ni llamadas HTTP), testeable sin render de componentes,
y MUST NOT usar `any`.

Esta sigue siendo la implementación de la "doble defensa" de AD-B6-4: el backend es la autoridad
final (403), el frontend oculta los controles por UX.
(Previously: el texto no distinguía un predicado de acción, propio de un punto de decisión, de un
permiso re-derivado a partir del sujeto.)

#### Scenario: un permiso concedido retorna true y uno ausente retorna false

- **GIVEN** una identidad cuyo conjunto resuelto contiene `compartir_conversaciones` y no `crear_proyectos`
- **WHEN** se consulta cada uno de los dos permisos
- **THEN** `compartir_conversaciones` retorna `true`
- **AND** `crear_proyectos` retorna `false`
- _Verificación vitest:_ reapuntado desde test_use_can_returns_true_only_for_granted_named_permissions,
  nombre retirado — comparte propiedad con el par `it("devuelve true con el permiso concedido")`
  (`useCan.hook.test.tsx:66`) / `it("devuelve false para OTRO permiso del mismo sujeto")`
  (`useCan.hook.test.tsx:76`): juntos verifican que el permiso concedido resuelve `true` y uno
  ausente resuelve `false` para el mismo sujeto. Hereda la intención de
  `test_use_can_viewer_can_only_read`

#### Scenario: ningún permiso implica otro en el frontend

- **GIVEN** una identidad con un único permiso concedido
- **WHEN** se consultan los otros 10
- **THEN** los 10 retornan `false`
- _Verificación vitest:_ `test_use_can_does_not_infer_permissions`. Es la contraparte de `test_named_permissions_do_not_imply_each_other` del backend

#### Scenario: sin identidad, todo retorna false

- **GIVEN** la identidad en `null` (usuario no autenticado)
- **WHEN** se consulta cualquier permiso
- **THEN** retorna `false`
- _Verificación vitest:_ `it("sin claims deniega todo")` (`useCan.test.ts:62`) — test EXISTENTE,
  reapuntado desde test_use_can_returns_false_when_no_claims (la propiedad es idéntica; cambia el
  argumento)

#### Scenario: un permiso desconocido retorna false, no lanza

- **GIVEN** una identidad con su conjunto resuelto
- **WHEN** se consulta un identificador de permiso que no existe en el modelo
- **THEN** retorna `false` sin lanzar excepción
- _Verificación vitest:_ `it("ausencia de la clave = denegado, no default permisivo")`
  (`useCan.test.ts:82`) — test EXISTENTE, reapuntado desde
  test_use_can_returns_false_for_missing_role (probaba lo mismo: ausencia → false)

#### Scenario: no existe una tabla de permisos en el frontend

- **GIVEN** el árbol de `apps/frontend`
- **WHEN** se busca un mapa literal de sujeto a permisos, o los literales del enum retirado
- **THEN** no aparece ninguno
- _Verificación vitest:_ `test_frontend_has_no_local_permission_table`. Sin este escenario, el espejo puede reaparecer sin que nada lo señale, que es cómo llegó a existir la primera vez

#### Scenario: el Admin sigue sin permisos de plataforma en canDo aunque pueda crear proyectos

- **GIVEN** claims de un Admin
- **WHEN** se evalúan `canDo("crear_proyectos")` y `canCreatePersonalProject`
- **THEN** `canDo` devuelve `false` y `canCreatePersonalProject` devuelve `true`
- _Verificación vitest:_ `it("el sujeto Admin NO obtiene permisos de plataforma por serlo")` (`useCan.test.ts:107`) — EXISTENTE, sin cambios; el lado `true` lo fija `test_can_create_personal_project_is_permission_or_admin`
