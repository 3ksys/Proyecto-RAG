# ADR-032 — OIDC Authorization Code + PKCE: token en memoria + sessionStorage, NUNCA localStorage

| Campo | Valor |
|-------|-------|
| ID | ADR-032 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El frontend necesita autenticarse contra Keycloak con el client público `mobeats-frontend` (sin client_secret). El token de acceso (JWT RS256 con las claims `Claims`: sub, org_id, project_ids, roles, jti, exp) debe estar disponible para adjuntarlo como `Authorization: Bearer` en los requests a la API. El vector de ataque principal es XSS: si el token está en `localStorage`, cualquier script malicioso inyectado puede leerlo (ataque CSRF + token theft). La respuesta canónica de la industria para SPAs es almacenar el token en memoria con `sessionStorage` como respaldo para sobrevivir reloads, y NUNCA en `localStorage`.

## Decisión

- **Flujo OIDC**: Authorization Code + PKCE (cliente público, sin `client_secret`). El `code_verifier` se genera en el browser antes del redirect y el `code_challenge` (SHA-256) se envía al endpoint `/authorize`.
- **Librería**: `oidc-client-ts` v3. Configura automáticamente PKCE, maneja el callback, valida firma JWKS y claims estándar. `UserManager` con `userStore: new WebStorageStateStore({ store: sessionStorage })` y `stateStore: new WebStorageStateStore({ store: sessionStorage })` — AMBOS almacenados en `sessionStorage`, no en `localStorage` (el `stateStore` guarda el `code_verifier` durante el redirect; si estuviera en `localStorage`, otro origin podría leerlo en combinación con XSS).
- **Token en memoria**: `authStore` (Zustand vanilla) guarda `accessToken: string | null` en memoria. El store es el ÚNICO lugar que lee y escribe el token. `lib/api/client.ts` lee `authStore.getState().accessToken` para adjuntar el header; ningún componente toca el token directamente.
- **Rehidratación**: `sessionStorage["mobeats_kb.access_token"]` persiste el token para sobrevivir reloads. La rehidratación ocurre en dos fases: (1) ejecución síncrona del módulo `authStore.ts` al cargar el bundle (`typeof window !== "undefined"` — evita SSR crash); (2) `useEffect` en `Providers` como respaldo. Esta doble rehidratación resuelve la race condition con `AuthGuard` en production builds de Next.js App Router.
- **Silent renew**: `oidc-client-ts` usa `prompt=none` en un iframe oculto (~60s antes del `exp`) para renovar el token sin interrupción al usuario.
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
