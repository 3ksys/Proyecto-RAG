# ADR-032 — OIDC Authorization Code + PKCE: token en memoria + sessionStorage, NUNCA localStorage

| Campo | Valor |
|-------|-------|
| ID | ADR-032 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |
| Enmendado por | `identity-authz-and-areas` / `google-idp-and-backend-session` (2026-08-24, design D8) — SÓLO la cláusula de **Silent renew** (RETIRADA) y la lista de claims de §Contexto (la autorización salió del token). **PKCE, token en memoria + `sessionStorage`, y NUNCA `localStorage` siguen plenamente vigentes** — verificado. |

## Estado: Decidido

## Contexto

El frontend necesita autenticarse contra Keycloak con el client público `mobeats-frontend` (sin client_secret). El token de acceso (JWT RS256 con las claims `Claims`: sub, org_id, project_ids, roles, jti, exp) debe estar disponible para adjuntarlo como `Authorization: Bearer` en los requests a la API. El vector de ataque principal es XSS: si el token está en `localStorage`, cualquier script malicioso inyectado puede leerlo (ataque CSRF + token theft). La respuesta canónica de la industria para SPAs es almacenar el token en memoria con `sessionStorage` como respaldo para sobrevivir reloads, y NUNCA en `localStorage`.

> **2026-08-24 (`identity-authz-and-areas` / ADR-038):** la **lista de claims** de arriba
> —"sub, org_id, project_ids, roles, jti, exp"— quedó **histórica**, y se conserva sin editar
> a propósito: describe el token de Keycloak tal como era cuando se tomó esta decisión. Hoy el
> frontend no sostiene un token del IdP: sostiene un **token de sesión emitido por el backend**
> (RS256, ADR-038 y `openspec/specs/backend-session-tokens/spec.md`) que lleva **solamente**
> `iss/aud/sub/jti/iat/exp`, con `sub` = `users.id`.
>
> Consecuencia que importa para quien lea este ADR buscando de dónde salen los permisos:
> **`org_id`, `project_ids` y `roles` ya NO viajan en el token** —
> `apps/frontend/lib/auth/oidc.ts:90` lo dice explícitamente ("no longer live on the token at
> all"). Ahora llegan de `GET /me` y `authStore` los arma desde esa respuesta
> (`apps/frontend/stores/authStore.ts:194,301`). El requirement normativo se llama
> `el-token-de-sesion-no-lleva-autorizacion`. La frontera de `useCan` de ADR-033 no cambia de
> forma —sigue leyendo `claims.roles[projectId]`— pero **cambió su fuente de datos**: del JWT
> a un endpoint del backend.
>
> Lo que esta cláusula decidía y **sigue vigente** es la parte de almacenamiento: token en
> memoria con `sessionStorage` de respaldo y NUNCA `localStorage`.

## Decisión

- **Flujo OIDC**: Authorization Code + PKCE (cliente público, sin `client_secret`). El `code_verifier` se genera en el browser antes del redirect y el `code_challenge` (SHA-256) se envía al endpoint `/authorize`.
- **Librería**: `oidc-client-ts` v3. Configura automáticamente PKCE, maneja el callback, valida firma JWKS y claims estándar. `UserManager` con `userStore: new WebStorageStateStore({ store: sessionStorage })` y `stateStore: new WebStorageStateStore({ store: sessionStorage })` — AMBOS almacenados en `sessionStorage`, no en `localStorage` (el `stateStore` guarda el `code_verifier` durante el redirect; si estuviera en `localStorage`, otro origin podría leerlo en combinación con XSS).
- **Token en memoria**: `authStore` (Zustand vanilla) guarda `accessToken: string | null` en memoria. El store es el ÚNICO lugar que lee y escribe el token. `lib/api/client.ts` lee `authStore.getState().accessToken` para adjuntar el header; ningún componente toca el token directamente.
- **Rehidratación**: `sessionStorage["mobeats_kb.access_token"]` persiste el token para sobrevivir reloads. La rehidratación ocurre en dos fases: (1) ejecución síncrona del módulo `authStore.ts` al cargar el bundle (`typeof window !== "undefined"` — evita SSR crash); (2) `useEffect` en `Providers` como respaldo. Esta doble rehidratación resuelve la race condition con `AuthGuard` en production builds de Next.js App Router.
- **Silent renew**: `oidc-client-ts` usa `prompt=none` en un iframe oculto (~60s antes del `exp`) para renovar el token sin interrupción al usuario.

  > **2026-08-24 (design D8) — esta cláusula está RETIRADA.** Se conserva sin editar porque un
  > ADR es el registro de qué se decidió y cuándo. **Ya no hay silent renew ni timer proactivo
  > de renovación**: no queda ningún identificador `silentRenew` vivo en `apps/frontend` — todas
  > las apariciones son prosa en comentarios que documentan el retiro
  > (`apps/frontend/lib/auth/oidc.ts:10` "silentRenew is GONE (design D8)";
  > `apps/frontend/app/providers.tsx:23` "NO proactive renew timer, and NO silent renew").
  >
  > **El contrato nuevo es que un 401 TERMINA la sesión**, sin intentar recuperarla:
  > `apps/frontend/lib/api/client.ts:216` detecta el 401, `client.ts:243` llama
  > `authStore.getState().clear()` y `client.ts:245` propaga `ApiError(401, …)`. El propio
  > código marca que es un cambio de comportamiento deliberado, no un bug
  > (`client.ts:237-242`).
  >
  > Única excepción, y es **sólo de desarrollo**: con `NEXT_PUBLIC_DEV_AUTOLOGIN === "true"` hay
  > un `devRenew()` que reintenta una vez antes de limpiar (`client.ts:224`,
  > `lib/auth/oidc.ts::devRenew`). Está apagado en cualquier build normal.
  >
  > Por lo mismo, la línea de §Consecuencias que habla de que el `silentRenew` "fallará" en
  > CI/E2E también es histórica: no hay nada que falle porque no hay renovación que intentar.
  > Y el logout es ahora puramente client-side (`lib/auth/oidc.ts::logout`), coherente con la
  > eliminación de `POST /auth/logout` en ADR-038.
  >
  > **2026-10-05 (`sesion-multipestana-y-proyectos-admin`):** la última frase ya no es
  > cierta. `logout()` inicia `DELETE /auth/session`, que sube `users.tokens_valid_from` del
  > propio usuario, y avisa a las otras pestañas del origen; `POST /auth/logout` sigue
  > retirado. Ver el addendum D3 de ADR-038. El token sigue viviendo en memoria y
  > `sessionStorage`: lo único nuevo es que otra pestaña puede entregarlo por
  > `BroadcastChannel` (`lib/auth/sessionHandoff.ts`), que no persiste nada.
- **Validación de `exp`**: `authStore.setSession(token)` decodifica el JWT via `jwt-decode` y rechaza tokens expirados. No se reusan tokens cuya `exp * 1000 <= Date.now()`.
- **NUNCA localStorage**: tests E2E verifican `Object.keys(localStorage)` post-login y post-reload — ninguna clave relacionada con el token debe aparecer.

## Consecuencias

- El token sobrevive reloads pero NO survives el cierre de la pestaña (comportamiento deseado: sesión ligada al contexto del browser, no persistente entre tabs).
- El `stateStore` en `sessionStorage` implica que el flujo PKCE no puede completarse si el usuario abre el callback en una nueva pestaña diferente a la que inició el login. Es un tradeoff aceptado (el flujo normal completa en la misma pestaña).
- `silent renew` requiere un endpoint OIDC accesible desde el browser. En CI/E2E sin Keycloak real, el `silentRenew` fallará (el mock OIDC no lo implementa), pero el token de test tiene `exp` muy lejano, por lo que no se activa durante la suite.

## Alternativas descartadas

- **Token en `localStorage`**: rechazado por vulnerabilidad XSS. Cualquier script con acceso al DOM puede leer `localStorage`. No existe defensa efectiva contra esto si el atacante puede inyectar JS.
- **Cookie HttpOnly**: válida para SPAs con BFF (Backend-for-Frontend). No aplica aquí porque el frontend es una SPA pura (no hay BFF) y la API del backend no emite cookies.
- **Implicit Flow**: deprecado en OAuth 2.1 por exposición del token en el fragmento de URL (visible en el historial del browser y en `Referer` headers). PKCE es el reemplazo estándar.
