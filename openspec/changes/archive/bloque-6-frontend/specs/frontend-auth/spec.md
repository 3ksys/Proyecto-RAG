# Spec: frontend-auth (delta — bloque-6-frontend)

| Campo | Valor |
|-------|-------|
| Capability | `frontend-auth` |
| Change | `bloque-6-frontend` |
| Tarea roadmap | B6.2 |
| Trazabilidad proposal | §F1 "Auth OIDC PKCE — login contra Keycloak vía Authorization Code + PKCE; token en memoria; AuthProvider (Zustand); adjunta Authorization: Bearer; maneja 401/403; logout"; §Decisiones AD-B6-2 (OIDC PKCE sin BFF), AD-B6-4 (RBAC doble defensa), AD-B6-5 (type-safety contrato frozen), AD-B6-1 (stack), AD-B6-3 (scope MVP); §Riesgos R1 (expiry/refresh), R6 (token storage XSS) |
| Decisiones resueltas | AD-B6-2 (Authorization Code + PKCE, cliente público `mobeats-frontend`, sin BFF — estándar SPA, no sobre-ingeniería MVP); AD-B6-4 (RBAC frontend = doble defensa: `useCan` oculta controles, backend sigue siendo la autoridad con 403); AD-B6-5 (tipos TS en `types/api.ts` espejando schemas Pydantic frozen); AD-B6-1 (stack: Next.js 14 App Router + Zustand + oidc-client-ts + Vitest + RTL) |
| ADR relacionados | ADR-018 (Keycloak/OIDC — B2 configuró el realm y el cliente público); ADR-002 (JWT blacklist — el backend revoca jti; el frontend pasa el token); ADR-031..034 (se promueven en el gate de B6) |
| Archivos afectados | `apps/frontend/lib/auth/oidc.ts` (UserManager — login, handleCallback, silentRenew, logout); `apps/frontend/stores/authStore.ts` (Zustand — accessToken en memoria + sessionStorage, claims, status); `apps/frontend/lib/auth/useAuth.ts` (hook público — claims, isAuthed, login, logout); `apps/frontend/lib/auth/useCan.ts` (hook RBAC — mapeo rol→permisos espejando `rbac.py`); `apps/frontend/lib/api/client.ts` (fetch wrapper — adjunta Bearer, maneja 401/403); `apps/frontend/app/(auth)/login/page.tsx`; `apps/frontend/app/auth/callback/page.tsx`; `apps/frontend/app/(app)/layout.tsx` (AuthGuard); `apps/frontend/types/api.ts` (Claims + contratos frozen); `apps/frontend/tests/unit/lib/auth/` (unit tests); `apps/frontend/tests/unit/lib/api/` (unit tests del cliente) |
| Depende de | B2 (Keycloak realm `mobeats`, cliente público `mobeats-frontend` configurado con PKCE + redirect_uri; Claims: sub/org_id/project_ids/roles/jti/exp); B3 (headers CORS en el backend — F0 de B6 agrega CORSMiddleware); F0 de B6 (scaffold Next.js 14, Zustand, oidc-client-ts, Vitest+RTL instalados) |
| Habilita | B6.3 (`chat-query` — `useQueryKnowledge` usa el `client.ts` que adjunta Bearer; `useCan('WRITE')` oculta controls de sources); B6.4 (`sources-management`); B6.6 (`frontend-e2e` — los 3 escenarios por rol dependen de que auth funcione); B7 (OTel frontend — el Bearer ya adjunto por `client.ts`) |
| Modo testing | **Strict TDD — Vitest + React Testing Library** — unit con `oidc-client-ts` mockeado (`vi.mock`) y store inicializado en estado conocido; NO se llama a Keycloak real en unit; Playwright E2E cubierto en B6.6 (mock OIDC provider o Keycloak testcontainer) |

---

## Nota de testing

Esta capability es la frontera de seguridad del frontend. Los tests DEBEN:

- Existir y fallar (RED) antes de que `lib/auth/oidc.ts`, `authStore.ts`, `useAuth.ts` y
  `useCan.ts` tengan implementacion real; la implementacion los hace pasar (GREEN).
- **Unit**: mockear `UserManager` de `oidc-client-ts` con `vi.mock('oidc-client-ts')`;
  construir el `authStore` con `zustand/vanilla` en cada test (estado limpio);
  verificar que el token NUNCA toca `localStorage` (`expect(localStorage.setItem).not.toHaveBeenCalled()`);
  verificar que `sessionStorage` recibe el token (respaldo para reload) y lo limpia en logout.
- **Boundary del API client**: mockear `fetch` con `vi.fn()` o `msw`; verificar que
  `client.ts` adjunta `Authorization: Bearer <token>`, parsea RFC 7807 en errores, y
  ante 401 llama `authStore.clear()` + `oidc.silentRenew()`.
- **RBAC unit**: `useCan` es pura logica de mapeo — testear sin render, pasando
  directamente el estado del store; verificar todos los roles contra READ/WRITE/ADMIN/DELETE.
- Los tests DEBEN correr con `vitest run` sin levantar Keycloak ni el backend real.
- Strict TDD: el test RED canonico es
  `test_login_redirects_to_keycloak_authorization_endpoint` — falla porque `oidc.ts`
  aun no existe; la implementacion lo hace pasar.

Runner:
```
npm run test -- apps/frontend/tests/unit/lib/auth/
npm run test -- apps/frontend/tests/unit/lib/api/
npm run test -- apps/frontend/tests/unit/stores/
```

---

## ADDED Requirements

### Requirement: oidc-login-redirecta-a-keycloak

`lib/auth/oidc.ts` MUST exportar una funcion `login()` que invoque
`UserManager.signinRedirect()` de `oidc-client-ts` con los parametros de configuracion
leidos exclusivamente de variables de entorno `NEXT_PUBLIC_OIDC_*`
(`authority`, `client_id`, `redirect_uri`, `scope`). MUST configurar el `UserManager`
con `response_type: 'code'` y `pkce_method: 'S256'` (Authorization Code + PKCE).
MUST NOT hardcodear el issuer, client_id ni redirect_uri; esos valores MUST venir de
`process.env.NEXT_PUBLIC_OIDC_*`. La funcion MUST NOT almacenar nada en `localStorage`
antes de redirigir; el `code_verifier` PKCE lo maneja `oidc-client-ts` internamente
en `sessionStorage`.

#### Scenario: login() invoca signinRedirect del UserManager

- **GIVEN** `oidc-client-ts` mockeado con `vi.mock`
- **AND** variables de entorno `NEXT_PUBLIC_OIDC_ISSUER` (mapea al setting `authority` de oidc-client-ts), `NEXT_PUBLIC_OIDC_CLIENT_ID`,
  `NEXT_PUBLIC_OIDC_REDIRECT_URI` configuradas con valores de test
- **WHEN** `await login()` es invocado
- **THEN** `UserManager.prototype.signinRedirect` es llamado exactamente una vez
- _Verificacion vitest:_ `test_login_redirects_to_keycloak_authorization_endpoint`

#### Scenario: UserManager se configura con PKCE S256

- **GIVEN** `oidc-client-ts` mockeado
- **WHEN** se importa `lib/auth/oidc.ts` (instanciacion del modulo)
- **THEN** el `UserManager` es construido con `{ response_type: 'code', pkce_method: 'S256' }`
- _Verificacion vitest:_ `test_user_manager_configured_with_pkce_s256`

---

### Requirement: auth-callback-intercambia-code-por-token

`app/auth/callback/page.tsx` MUST invocar `lib/auth/oidc.handleCallback()` al montarse.
`handleCallback()` MUST llamar `UserManager.signinRedirectCallback()` para intercambiar
el `code` por el `access_token` usando el `code_verifier` PKCE almacenado en
`sessionStorage` por `oidc-client-ts`. MUST extraer el `access_token` del `User` retornado
y llamar `authStore.setSession(token)`. Una vez completado el intercambio, MUST redirigir
al usuario a `/chat` usando `router.push('/chat')` (Next.js App Router). MUST NOT exponer
el `access_token` en la URL ni en `localStorage`. Si `signinRedirectCallback` lanza,
MUST limpiar el store (`authStore.clear()`) y redirigir a `/login?error=callback_failed`.

#### Scenario: handleCallback extrae el token y llama setSession

- **GIVEN** `UserManager.signinRedirectCallback` mockeado para resolver con
  `{ access_token: 'tok-abc123', profile: { sub: 'u1' } }`
- **AND** `authStore.setSession` espiado
- **WHEN** `await handleCallback()`
- **THEN** `authStore.setSession` es llamado con `'tok-abc123'`
- _Verificacion vitest:_ `test_handle_callback_calls_set_session_with_access_token`

#### Scenario: handleCallback redirige a /chat tras exito

- **GIVEN** callback exitoso (signinRedirectCallback resuelve)
- **AND** `router.push` espiado
- **WHEN** `await handleCallback()`
- **THEN** `router.push` es llamado con `'/chat'`
- _Verificacion vitest:_ `test_handle_callback_redirects_to_chat_on_success`

#### Scenario: handleCallback limpia el store y redirige a /login en error

- **GIVEN** `UserManager.signinRedirectCallback` mockeado para rechazar con `new Error('invalid_grant')`
- **AND** `authStore.clear` espiado
- **WHEN** `await handleCallback()`
- **THEN** `authStore.clear` es llamado
- **AND** `router.push` es llamado con `'/login?error=callback_failed'`
- _Verificacion vitest:_ `test_handle_callback_clears_store_and_redirects_on_error`

---

### Requirement: token-en-memoria-nunca-localStorage

`authStore.setSession(token: string)` MUST almacenar el `access_token` exclusivamente en:
1. El estado Zustand en memoria (`authStore.accessToken`), y
2. `sessionStorage` bajo la clave `'mobeats_kb.access_token'` (respaldo para sobrevivir
   un reload de pagina).

MUST NOT llamar `localStorage.setItem` en ninguna ruta de codigo de `authStore`, `oidc.ts`,
ni `useAuth.ts`. `authStore.clear()` MUST eliminar el token del estado Zustand Y de
`sessionStorage`. Al montar el `AuthProvider` (en `app/providers.tsx`), MUST rehidratar
el store leyendo `sessionStorage` si existe un token previo, para sobrevivir reload
sin forzar re-login; sin embargo, MUST validar la expiracion (`claims.exp`) antes de
marcar `status: 'authed'` — si el token expiró, MUST llamar `silentRenew()` o limpiar.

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
- **WHEN** `AuthProvider` monta (render del componente `providers.tsx`)
- **THEN** `authStore.accessToken` es igual al token de sessionStorage
- **AND** `authStore.status` es `'authed'`
- **AND** `localStorage.getItem` NO es llamado
- _Verificacion vitest:_ `test_auth_provider_rehydrates_from_session_storage_not_local_storage`

---

### Requirement: jwt-decodificado-a-claims

`authStore.setSession(token)` MUST decodificar el JWT sin verificar firma
(la verificacion la hizo `oidc-client-ts` via JWKS antes de retornar el token)
usando `jwt-decode` (o equivalente). MUST mapear el payload a la interfaz `Claims`
definida en `types/api.ts` con los campos exactos del backend frozen:
`sub: string`, `org_id: string`, `project_ids: string[]`, `roles: Record<string, string>`,
`jti: string`, `exp: number`. MUST almacenar las `claims` en el store
(`authStore.claims`). Si el JWT no contiene alguno de los campos obligatorios
(`sub`, `org_id`, `project_ids`, `jti`, `exp`), MUST llamar `authStore.clear()`
y NO marcar `status: 'authed'`. MUST NOT usar `any` en el tipo de retorno del decode.

#### Scenario: setSession decodifica el token y popula claims

- **GIVEN** un JWT firmado con payload
  `{ sub: 'u-1', org_id: 'org-1', project_ids: ['p-1', 'p-2'], roles: { 'p-1': 'analyst', 'p-2': 'viewer' }, jti: 'jti-xyz', exp: 9999999999 }`
- **WHEN** `authStore.setSession(jwtString)`
- **THEN** `authStore.claims` contiene exactamente esos campos
- **AND** `authStore.status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_decodes_jwt_to_claims`

#### Scenario: setSession llama clear si el JWT carece de org_id

- **GIVEN** un JWT cuyo payload NO contiene `org_id`
- **AND** `authStore.clear` espiado
- **WHEN** `authStore.setSession(malformedJwt)`
- **THEN** `authStore.clear` es llamado
- **AND** `authStore.status` NO es `'authed'`
- _Verificacion vitest:_ `test_set_session_clears_on_missing_org_id`

---

### Requirement: silent-renew-antes-del-vencimiento

`lib/auth/oidc.ts` MUST exportar `silentRenew()` que invoque
`UserManager.signinSilent({ prompt: 'none' })` para obtener un nuevo token
sin interaccion del usuario (via iframe oculto o redirect silencioso).
Si `signinSilent` resuelve, MUST llamar `authStore.setSession(newToken)`.
Si `signinSilent` rechaza (por ejemplo, la sesion SSO expiro o el usuario
fue deslogueado de Keycloak), MUST llamar `authStore.clear()` y redirigir
a `/login`. El `AuthProvider` MUST registrar un timer (o `setInterval`) que
invoque `silentRenew()` aprox. 60 segundos antes de `claims.exp` para renovar
proactivamente; el timer MUST limpiarse en `authStore.clear()` (evitar re-renew
tras logout).

#### Scenario: silentRenew actualiza el token en el store

- **GIVEN** `UserManager.signinSilent` mockeado para resolver con
  `{ access_token: 'new-tok-456' }`
- **AND** `authStore.setSession` espiado
- **WHEN** `await silentRenew()`
- **THEN** `authStore.setSession` es llamado con `'new-tok-456'`
- _Verificacion vitest:_ `test_silent_renew_calls_set_session_with_new_token`

#### Scenario: silentRenew limpia el store y redirige a login si signinSilent falla

- **GIVEN** `UserManager.signinSilent` mockeado para rechazar con
  `new Error('login_required')`
- **AND** `authStore.clear` espiado
- **WHEN** `await silentRenew()`
- **THEN** `authStore.clear` es llamado
- **AND** el usuario es redirigido a `/login`
- _Verificacion vitest:_ `test_silent_renew_clears_and_redirects_on_failure`

---

### Requirement: logout-limpia-token-y-revoca-sesion

`lib/auth/oidc.ts` MUST exportar `logout()` que (1) llame `authStore.clear()`
para limpiar token y claims del estado y de `sessionStorage`, y (2) invoque
`UserManager.signoutRedirect()` para cerrar la sesion en Keycloak (SLO — Single Logout).
El `signoutRedirect` MUST pasar `id_token_hint` si esta disponible en el `User` de
`oidc-client-ts`. MUST NOT dejar restos del token en `sessionStorage` ni en `localStorage`
tras el logout. No se requiere llamar al endpoint `POST /logout` del backend en el MVP
(la revocacion del jti es best-effort; el backend maneja la expiracion del JWT).

#### Scenario: logout llama clear y signoutRedirect

- **GIVEN** `UserManager.signoutRedirect` mockeado
- **AND** `authStore.clear` espiado
- **WHEN** `await logout()`
- **THEN** `authStore.clear` es llamado antes de `signoutRedirect`
- **AND** `UserManager.signoutRedirect` es llamado exactamente una vez
- _Verificacion vitest:_ `test_logout_calls_clear_then_signout_redirect`

#### Scenario: logout no deja token en sessionStorage

- **GIVEN** `authStore` con token activo y `sessionStorage` poblado
- **WHEN** `await logout()`
- **THEN** `sessionStorage.getItem('mobeats_kb.access_token')` retorna `null`
- _Verificacion vitest:_ `test_logout_removes_token_from_session_storage`

---

### Requirement: auth-guard-redirige-no-autenticados

El `AuthGuard` implementado en `app/(app)/layout.tsx` MUST redirigir a `/login`
usando `router.replace('/login')` si `authStore.status !== 'authed'` al montar.
Las rutas bajo `(app)/` (`/chat`, `/sources`) MUST estar protegidas por este guard.
Las rutas `(auth)/login` y `auth/callback` MUST ser publicas (sin guard).
El guard MUST renderizar `null` (o un spinner) mientras `status === 'authenticating'`
para evitar un flash de contenido protegido durante la rehidratacion del store.
MUST NOT redirigir si `status === 'authenticating'` — esperar a que el estado resuelva.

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

---

### Requirement: api-client-adjunta-bearer-y-maneja-errores-http

`lib/api/client.ts` MUST ser el UNICO modulo que hace `fetch` al backend.
MUST leer `authStore.accessToken` (via el store de Zustand, NO via prop ni parametro)
y adjuntar el header `Authorization: Bearer <token>` a cada request saliente.
MUST prepender `process.env.NEXT_PUBLIC_API_URL` a cada path relativo.
MUST parsear respuestas de error con `Content-Type: application/problem+json`
(RFC 7807) y lanzar un `ApiError` con `{ status: number, detail: string, type: string }`.
Ante HTTP 401: MUST llamar `authStore.clear()` y luego intentar `silentRenew()`;
si `silentRenew` falla, MUST redirigir a `/login`. MUST NOT redirigir ante 403;
MUST lanzar `ApiError` con `status: 403` para que la capa de UI muestre un toast.
Ningun componente MUST importar `client.ts` directamente — los componentes usan hooks
de `lib/api/hooks.ts`. Ningun hook MUST leer `accessToken` directamente del store —
`client.ts` lo toma solo.

#### Scenario: client adjunta Authorization Bearer en cada request

- **GIVEN** `authStore` con `accessToken: 'my-token'`
- **AND** `fetch` mockeado para resolver con `{ status: 200, json: () => ({}) }`
- **WHEN** `await apiClient('/query', { method: 'POST', body: JSON.stringify({}) })`
- **THEN** `fetch` es llamado con un `Request` que contiene `Authorization: 'Bearer my-token'`
- _Verificacion vitest:_ `test_api_client_attaches_bearer_token`

#### Scenario: client lanza ApiError con status 403 sin redirigir

- **GIVEN** `fetch` mockeado para resolver con
  `{ status: 403, headers: { 'Content-Type': 'application/problem+json' }, json: () => ({ type: 'about:blank', status: 403, detail: 'Forbidden' }) }`
- **AND** `router.push` espiado
- **WHEN** `await apiClient('/sources', { method: 'POST', body: '{}' })`
- **THEN** se lanza `ApiError` con `{ status: 403, detail: 'Forbidden' }`
- **AND** `router.push` NO es llamado
- _Verificacion vitest:_ `test_api_client_throws_403_without_redirect`

#### Scenario: client llama clear y silentRenew ante 401

- **GIVEN** `fetch` mockeado para resolver con `{ status: 401, ... }`
- **AND** `authStore.clear` espiado
- **AND** `silentRenew` espiado (resuelve OK)
- **WHEN** `await apiClient('/query', { method: 'POST', body: '{}' })`
- **THEN** `authStore.clear` es llamado
- **AND** `silentRenew` es llamado
- _Verificacion vitest:_ `test_api_client_calls_clear_and_silent_renew_on_401`

#### Scenario: client no adjunta Bearer si el token es null

- **GIVEN** `authStore` con `accessToken: null` (usuario no autenticado)
- **AND** `fetch` mockeado para resolver con `{ status: 401, ... }`
- **WHEN** `await apiClient('/query', { method: 'POST', body: '{}' })`
- **THEN** `fetch` es llamado SIN el header `Authorization`
- _Verificacion vitest:_ `test_api_client_omits_bearer_when_no_token`

---

### Requirement: use-can-mapea-rol-a-permisos-espejando-el-backend

`lib/auth/useCan.ts` MUST exportar `useCan(action: 'READ' | 'WRITE' | 'ADMIN' | 'DELETE', projectId?: string): boolean`.
El `projectId` por defecto es el proyecto activo de `projectStore.activeProjectId`.
MUST leer `authStore.claims.roles[projectId]` para obtener el rol del usuario en ese proyecto.
MUST implementar la MISMA tabla de permisos que `application/services/rbac.py`:
- `org_admin`: READ + WRITE + DELETE + ADMIN
- `project_manager`: READ + WRITE + DELETE
- `analyst`: READ + WRITE
- `qa`: READ + WRITE
- `viewer`: READ (solo READ — MUST NOT tener WRITE, DELETE ni ADMIN)
- `none` o ausente: ningun permiso

Si `claims` es `null` (usuario no autenticado), MUST retornar `false` para cualquier accion.
MUST ser pura logica (sin efectos ni llamadas HTTP) — testeable sin render de componentes.
MUST NOT usar `any` en los tipos. Esta es la implementacion del "doble defensa" de AD-B6-4:
el backend es la autoridad final (403), pero el frontend oculta los controles por UX.

#### Scenario: viewer solo puede READ, no puede WRITE ni ADMIN

- **GIVEN** `authStore.claims.roles = { 'p-1': 'viewer' }` y `projectStore.activeProjectId = 'p-1'`
- **WHEN** `useCan('READ', 'p-1')`, `useCan('WRITE', 'p-1')`, `useCan('ADMIN', 'p-1')`
- **THEN** `useCan('READ')` retorna `true`
- **AND** `useCan('WRITE')` retorna `false`
- **AND** `useCan('ADMIN')` retorna `false`
- _Verificacion vitest:_ `test_use_can_viewer_can_only_read`

#### Scenario: analyst puede READ y WRITE pero no ADMIN ni DELETE

- **GIVEN** `authStore.claims.roles = { 'p-1': 'analyst' }` y `projectStore.activeProjectId = 'p-1'`
- **WHEN** se evaluan READ, WRITE, ADMIN, DELETE para `'p-1'`
- **THEN** READ = `true`, WRITE = `true`, ADMIN = `false`, DELETE = `false`
- _Verificacion vitest:_ `test_use_can_analyst_can_read_and_write_not_admin`

#### Scenario: org_admin puede todas las acciones

- **GIVEN** `authStore.claims.roles = { 'p-1': 'org_admin' }`
- **WHEN** se evaluan READ, WRITE, ADMIN, DELETE para `'p-1'`
- **THEN** todos retornan `true`
- _Verificacion vitest:_ `test_use_can_org_admin_can_all_actions`

#### Scenario: useCan retorna false para claims null

- **GIVEN** `authStore.claims = null` (usuario no autenticado)
- **WHEN** `useCan('READ', 'p-1')`
- **THEN** retorna `false`
- _Verificacion vitest:_ `test_use_can_returns_false_when_no_claims`

#### Scenario: useCan retorna false para rol desconocido o ausente

- **GIVEN** `authStore.claims.roles = {}` (usuario sin rol en el proyecto)
- **WHEN** `useCan('READ', 'p-1')`
- **THEN** retorna `false`
- _Verificacion vitest:_ `test_use_can_returns_false_for_missing_role`

---

### Requirement: tipos-ts-espejan-contrato-backend-frozen

`types/api.ts` MUST definir las interfaces TypeScript que espejan exactamente los
schemas Pydantic frozen del backend. MUST NOT usar `any` en estos tipos.
Los tipos obligatorios son:

```typescript
// Espeja Claims (ports/auth_port.py)
interface Claims {
  sub: string;
  org_id: string;
  project_ids: string[];
  roles: Record<string, string>;
  jti: string;
  exp: number;
}

// Espeja QueryRequest / QueryResponse (api/schemas/query.py)
interface QueryRequest { project_id: string; question: string; top_k?: number; }
interface QueryResponse { answer: string | null; sources: QuerySource[]; status: string; confidence: number | null; }
interface QuerySource { source_url: string; chunk_index: number; [key: string]: unknown; }

// Espeja CreateSourceRequest / CreateSourceResponse (api/schemas/sources.py + source_config.py)
type SourceConfigType = 'google_drive' | 'openproject' | 'transcript' | 'video' | 'manual';
// (un tipo discriminado por SourceConfigType con los campos exactos de cada modelo)
interface CreateSourceRequest { name: string; config: SourceConfig; }
interface CreateSourceResponse { source_id: string; job_id: string; status: string; }

// Espeja ProblemDetail RFC 7807 (para ApiError)
interface ProblemDetail { type: string; status: number; detail: string; title?: string; }
```

MUST existir un test de tipo (compile-time via `tsc --noEmit`) o un test de runtime
que construya un objeto de cada tipo y verifique que TypeScript lo acepta sin errores.
El test de drift (AD-B6-5) MUST fallar si alguien cambia los campos del contrato
sin actualizar `types/api.ts`.

#### Scenario: Claims acepta todos los campos del backend y rechaza campos extra sin indice

- **GIVEN** `types/api.ts` con la interfaz `Claims`
- **WHEN** `const c: Claims = { sub: 'u', org_id: 'o', project_ids: ['p'], roles: {}, jti: 'j', exp: 1 }`
- **THEN** TypeScript compila sin error (`tsc --noEmit` exit 0)
- _Verificacion vitest:_ `test_claims_type_accepts_valid_shape` (runtime assertion + `tsc` en CI)

#### Scenario: QueryResponse acepta confidence null y float

- **GIVEN** `types/api.ts` con `QueryResponse`
- **WHEN** `const r: QueryResponse = { answer: 'resp', sources: [], status: 'ok', confidence: null }`
- **AND** `const r2: QueryResponse = { ..., confidence: 0.82 }`
- **THEN** ambos compilan sin error
- _Verificacion vitest:_ `test_query_response_type_accepts_null_and_float_confidence`

#### Scenario: SourceConfig es un union discriminado por type con los 5 tipos del backend

- **GIVEN** `types/api.ts` con `SourceConfig`
- **WHEN** se construyen objetos para los 5 tipos: `google_drive`, `openproject`, `transcript`, `video`, `manual`
- **THEN** TypeScript acepta cada uno con sus campos propios y rechaza campos invalidos
- _Verificacion vitest:_ `test_source_config_discriminated_union_covers_all_five_types`

---

> **Nota de reconciliacion design-vs-contrato-backend:**
>
> 1. **Claims.project_ids**: el backend define `project_ids: tuple[str, ...]` (Python tuple).
>    En el JWT serializado esto llega como un array JSON. El tipo TS DEBE ser `string[]`.
>    No hay conflicto funcional — solo el mapeo de tipo Python a TS.
>
> 2. **Claims.roles**: el backend define `roles: dict[str, str]` mapeado como
>    `{ project_id: role_string }`. El tipo TS es `Record<string, string>`. Los valores
>    posibles son los literales de `Role` (`org_admin`, `project_manager`, `analyst`,
>    `qa`, `viewer`, `none`) pero el tipo es `string` para no acoplar el frontend al enum
>    del backend — `useCan` hace la normalizacion a los literales conocidos.
>
> 3. **Permiso DELETE en useCan**: el backend `rbac.py` define `Action.DELETE` para
>    `org_admin` y `project_manager`. El design de B6 (§6) solo menciona READ/WRITE/ADMIN
>    en el frontend, pero para alineacion correcta con el contrato del backend, `useCan`
>    DEBE soportar `DELETE` tambien. Ante conflicto design-vs-contrato, se toma el contrato
>    frozen del backend como fuente de verdad para la tabla de permisos.
>
> 4. **qa tiene WRITE**: el backend `rbac.py` otorga `READ + WRITE` al rol `qa`.
>    El design §6 de B6 solo menciona `analyst/qa = WRITE` de forma resumida. Esta spec
>    confirma que `qa` tiene los mismos permisos que `analyst` (READ + WRITE, sin DELETE
>    ni ADMIN) segun la tabla exhaustiva de `rbac.py`.
>
> 5. **ValidateRequest/Response**: el contrato de `/validate/test-case` existe en el backend
>    frozen (`validate.py`). Esta spec no incluye un requirement especifico para ese endpoint
>    ya que el design §3 lo marca como "capability opcional dentro de chat". El tipo
>    `ValidateRequest/Response` DEBE incluirse en `types/api.ts` para completitud de contrato,
>    pero los hooks de TanStack Query para `/validate` son opcionales en el MVP de B6.2.
