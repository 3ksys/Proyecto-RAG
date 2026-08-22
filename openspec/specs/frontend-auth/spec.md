# Spec: frontend-auth

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de tres cambios,
> aplicados en este orden:
>
> ```
> bloque-6-frontend  →  sources-debt-paydown  →  figma-shell-home-migration
> ```
>
> `bloque-6-frontend` aportó 10 requirements (`ADDED`). `sources-debt-paydown` aportó 1 bloque
> `MODIFIED` sobre `api-client-adjunta-bearer-y-maneja-errores-http`. `figma-shell-home-migration` aportó un segundo bloque
> `MODIFIED` sobre el mismo `auth-callback-intercambia-code-por-token` para cambiar el redirect de `/chat` a `/` (pantalla de inicio).
> No hay bloques `REMOVED`. Los otros 9 requirements de la base se transcriben **verbatim** — ningún cambio de agosto los toca.
>
> **AVISO DE DELTA DESTRUCTIVO** (regla `openspec/config.yaml:66` — "Advertir antes de mergear
> deltas destructivos"): ese bloque `MODIFIED` conserva los 4 scenarios de la base y agrega 2, pero
> **degradó contenido**: eliminó las 4 líneas `_Verificacion vitest:_` que nombraban los tests y
> amputó la mitad positiva de una cláusula normativa. Por decisión explícita del usuario al
> archivar, ese contenido fue **restaurado** — ver
> [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar). Esta spec es, deliberadamente, **más completa
> que la suma literal de los deltas**.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez mergeado — todo requirement que sobrevive es
> simplemente un requirement. Los encabezados `## ADDED Requirements` / `## MODIFIED Requirements`
> de los deltas se colapsan por lo tanto en un único **`## Requirements`**; qué requirement llegó por
> un bloque `MODIFIED` queda registrado en el mapa de procedencia y en
> [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar), no en el encabezado.
>
> Nota de ortografía preservada: en `bloque-6-frontend` las líneas de verificación de esta
> capability se escriben **sin tilde** (`_Verificacion vitest:_`), a diferencia de otras capabilities
> que usan `_Verificación_`. Se transcriben tal como están en el origen — incluidas las 4
> restauradas.
>
> **Cuarto change, agregado al archivar 2026-08-22:** `frontend-claims-shape-guard` aportó un
> tercer bloque `MODIFIED`, esta vez sobre `jwt-decodificado-a-claims` (agrega validación de FORMA
> de `project_ids`, no solo presencia). A diferencia de los dos anteriores, este delta llegó
> **completo y sin degradación** — las 2 scenarios base se conservan verbatim y se agregan 5 nuevas
> (total 7) — así que no hizo falta ninguna restauración. Ver fila 4 del mapa de abajo.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Aporte |
|---|---|---|---|
| `bloque-6-frontend` | base | §F1 "Auth OIDC PKCE"; AD-B6-1..5; Riesgos R1, R6 | 10 `ADDED` |
| `sources-debt-paydown` | 2.º | `design.md` — D1, D2, D3, D4 | 1 `MODIFIED` |
| `figma-shell-home-migration` | 3.º | `design.md` — Decisión 4 (aterrizaje a `/` en lugar de `/chat`) | 1 `MODIFIED` (aplicado al mismo `auth-callback-intercambia-code-por-token`) |
| | | **Total** | **10 requirements** |

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `oidc-login-redirecta-a-keycloak` | `openspec/changes/bloque-6-frontend/specs/frontend-auth/spec.md:49` | intacto |
| 2 | `auth-callback-intercambia-code-por-token` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:79` → `MODIFIED` por `openspec/changes/figma-shell-home-migration/specs/frontend-auth/spec.md:10` | redirect cambiado: `/chat` → `/` (aterrizaje a pantalla de inicio con lanzador de módulos) |
| 3 | `token-en-memoria-nunca-localStorage` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:118` | intacto |
| 4 | `jwt-decodificado-a-claims` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:163` → `MODIFIED` por `openspec/changes/frontend-claims-shape-guard/specs/frontend-auth/spec.md:12` | `project_ids` ahora valida FORMA, no solo presencia: normaliza string único a array de 1, rechaza forma inesperada/array con no-string/elemento en blanco; 2 scenarios base conservados + 5 nuevos (7 total) |
| 5 | `silent-renew-antes-del-vencimiento` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:195` | intacto |
| 6 | `logout-limpia-token-y-revoca-sesion` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:229` | intacto |
| 7 | `auth-guard-redirige-no-autenticados` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:257` | intacto |
| 8 | `api-client-adjunta-bearer-y-maneja-errores-http` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:292` → `MODIFIED` por `openspec/changes/sources-debt-paydown/specs/frontend-auth/spec.md:12` | delta = autoridad sobre lo que cambió; contenido degradado restaurado desde la base |
| 9 | `use-can-mapea-rol-a-permisos-espejando-el-backend` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:345` | intacto |
| 10 | `tipos-ts-espejan-contrato-backend-frozen` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:402` | intacto |

### Metadatos heredados de `bloque-6-frontend`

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

### Metadatos heredados de `sources-debt-paydown`

| Field | Value |
|---|---|
| Capability | `frontend-auth` |
| Base spec | `openspec/changes/bloque-6-frontend/specs/frontend-auth/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D1, D2, D3, D4 |

---

## Nota de testing — heredada de `bloque-6-frontend`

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

## Requirements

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

`app/auth/callback/page.tsx` MUST invocar `lib/auth/oidc.handleCallback()` al
montarse. `handleCallback()` MUST llamar `UserManager.signinRedirectCallback()`
para intercambiar el `code` por el `access_token` usando el `code_verifier` PKCE
almacenado en `sessionStorage` por `oidc-client-ts`. MUST extraer el
`access_token` del `User` retornado y llamar
`authStore.setSession(token)`. Una vez completado el intercambio, MUST redirigir
al usuario a `/` (la pantalla de inicio) usando `router.push('/')`
(Next.js App Router) — no a `/chat`. MUST NOT exponer el `access_token` en
la URL ni en `localStorage`. Si `signinRedirectCallback` lanza, MUST
limpiar el store (`authStore.clear()`) y redirigir a
`/login?error=callback_failed`.

(Previously: redirigía a `/chat` via `router.push('/chat')`. Cambiado
porque `figma-shell-home-migration` convierte `/` en la pantalla de aterrizaje
con el lanzador de módulos; el flujo de entrada principal debe aterrizar ahí, no
a mitad del flujo de trabajo en el chat.)

#### Scenario: handleCallback extrae el token y llama setSession

- GIVEN `UserManager.signinRedirectCallback` mockeado para resolver con
  `{ id_token: 'tok-abc123', profile: { sub: 'u1' } }`
- AND `authStore.setSession` espiado
- WHEN `await handleCallback()`
- THEN `authStore.setSession` es llamado con `'tok-abc123'` (el `id_token`, no el
  `access_token` — el backend valida `aud` + custom claims que solo trae el ID token
  de Cognito; ver comentario en `lib/auth/oidc.ts::handleCallback`)
- _Verificacion vitest:_ `test_handle_callback_calls_set_session_with_id_token`
  (preexistente en `dev`, sin tocar por este cambio — ver `tasks.md` 8.1, "quedan sin
  cambios"; esta prosa se corrige aquí porque este delta reescribe el requirement
  completo y no debe perpetuar el nombre de verificación desactualizado)

#### Scenario: handleCallback redirige a / tras exito

- GIVEN un callback exitoso (`signinRedirectCallback` resuelve)
- AND `router.push` espiado
- WHEN `await handleCallback()`
- THEN `router.push` es llamado con `'/'`
- _Verificacion vitest:_ `test_handle_callback_redirects_to_home_on_success`

#### Scenario: handleCallback limpia el store y redirige a /login en error

- GIVEN `UserManager.signinRedirectCallback` mockeado para rechazar con
  `new Error('invalid_grant')`
- AND `authStore.clear` espiado
- WHEN `await handleCallback()`
- THEN `authStore.clear` es llamado
- AND `router.push` es llamado con `'/login?error=callback_failed'`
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

`project_ids` MUST además validarse por FORMA en este mismo límite, no solo por
presencia — nunca vía un cast (`decoded.project_ids as string[]` es compile-time only y
deja pasar cualquier forma). Si el valor decodificado es un string no vacío, `setSession`
MUST envolverlo en un array de un elemento — mismo criterio que `_parse_project_ids` del
backend (`oidc_adapter.py:353-366`): un claim de un solo valor puede serializar como
escalar, y rechazarlo penalizaría a un usuario legítimo de un solo proyecto. Si el valor
no es ni string ni array de strings, `setSession` MUST rechazar el token por el mismo
camino estructurado que `missing_claims`, sin marcar `status: 'authed'`.

Este chequeo MUST vivir únicamente en este límite — nunca como guard agregado en un
consumidor — porque cerrar solo el síntoma más ruidoso deja vivo el otro:

| Síntoma | Sitio verificado | Efecto sin este guard |
|---|---|---|
| Crash | `useCan.ts:99` (`canDoAnywhere`, `.some`) — vía `AppSidebarClient.tsx:75`→`modules.ts:76`, montado en TODA ruta autenticada | `TypeError`: cae el shell completo |
| Crash | `roleLabel.ts:65-67` (`.filter`/`.map`) | `TypeError` |
| Crash | `ProjectSelector.tsx:48` (`.map`) | `TypeError` |
| Silencioso | `useCan.ts:56`, `roleLabel.ts:56` (`.includes`) | Substring, no membresía — permiso o rol incorrecto, SIN crash |
| Silencioso | `chat/page.tsx:57,67`, `chat/[conversationId]/page.tsx:53,63` (`projectIds[0]`) | `project_id` de 1 carácter, persistido en `sessionStorage` y enviado al backend |

(Previously: `project_ids: decoded.project_ids as string[]` era un cast sin validar
forma; cualquier valor pasaba. Este bloque agrega la normalización/rechazo de arriba;
las 2 scenarios base se conservan.)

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

#### Scenario: project_ids como string único se normaliza a un array de un elemento

- **GIVEN** un JWT válido salvo `project_ids: 'proj-1'` (string, no array)
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.claims.project_ids` es `['proj-1']`
- **AND** `authStore.status` es `'authed'`
- **AND** `useCan`, `canDoAnywhere`, `roleLabel` y `ProjectSelector` operan sobre un array
  real: ni lanzan `TypeError` ni hacen matching por substring vía `.includes`
- _Verificacion vitest:_ `test_project_ids_single_string_normalized_to_array`

#### Scenario: project_ids con forma inesperada rechaza el token

- **GIVEN** un JWT válido salvo `project_ids: 42` (ni string ni array de strings)
- **AND** `authStore.clear` espiado
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `setSession` DEBE devolver `{ ok: false, reason: 'malformed_token' }`
- **AND** `authStore.clear` es llamado
- **AND** `authStore.status` NO es `'authed'`
- _Verificacion vitest:_ `test_project_ids_invalid_shape_rejects_token`

La razon devuelta es parte del contrato observable, no un detalle interno: `oidc.ts`
rutea `malformed_token` a `invalid_token` ("reintentar puede funcionar") y
`missing_claims` a `no_access` ("un operador tiene que corregir tus atributos"). Un
escenario que solo exigiera que `clear` fuera llamado no podria fallar ante una
regresion que reclasificara la razon, y cada usuario afectado veria el mensaje
equivocado.

#### Scenario: project_ids como array con elementos no-string rechaza el token

La regla normativa exige un array cuyos elementos sean TODOS strings, y un array de
elementos no-string es una clase de entrada DISTINTA de "no es un array": pasa un
`Array.isArray` y falla igual. Sin escenario propio la regla queda cubierta solo en
prosa, y ningun test podria fallar por ella.

- **GIVEN** un JWT verificado cuyo `project_ids` es `[1, 2]`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** la sesion se rechaza por la misma via estructurada que una forma inesperada
- **AND** `setSession` DEBE devolver `{ ok: false, reason: 'malformed_token' }`
- **AND** `claims` NO queda populado, asi que ningun consumidor recibe elementos que
  rompan la comparacion por identidad de `.includes` ni produzcan un `project_id`
  no-string aguas abajo
- _Verificacion vitest:_ `test_project_ids_array_with_non_string_elements_rejects_token`

#### Scenario: project_ids como array con un elemento en blanco rechaza el token completo

Un array puede pasar `Array.isArray` y tener todos sus elementos de tipo string y aun
asi contener uno vacio o de solo espacios. Es una clase de entrada TERCERA, distinta de
"no es array" y de "elementos no-string": la guarda de presencia tampoco la atrapa,
porque para arrays solo evalua `length === 0`. La regla DEBE aplicar la misma exigencia
por valor en la rama escalar y en la rama de array; una rama mas permisiva que la otra,
dentro de la funcion cuyo unico trabajo es cerrar una brecha de forma, es la brecha.

Un elemento en blanco no es cosmetico: `chat/page.tsx` autoselecciona `projectIds[0]`,
asi que un blanco a la cabeza se vuelve el `project_id` activo, se persiste, y toda
consulta posterior recibe 403 — una sesion que se auto-bloquea, construida desde un
token que el backend habria rechazado de plano (valida cada elemento como UUID canonico
en `oidc_adapter.py`).

- **GIVEN** un JWT verificado cuyo `project_ids` es `['proj-1', '   ']`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `setSession` DEBE devolver `{ ok: false, reason: 'malformed_token' }`
- **AND** el claim se rechaza COMPLETO: un elemento invalido detras de uno valido NO se
  tolera ni se filtra
- **AND** `claims` queda en `null`
- _Verificacion vitest:_ `test_project_ids_array_with_blank_string_element_rejects_token`

#### Scenario: project_ids escalar en blanco pertenece a la guarda de presencia

Frontera explicita entre las dos guardas, porque no esta donde parece. Un valor escalar
en blanco NUNCA llega a la guarda de forma: `isClaimAbsent` corre primero y para un
string evalua `trim() === ''`, de modo que `'   '` es un claim AUSENTE. La razon
resultante es `missing_claims`, y es la mejor de las dos: un atributo del IdP con solo
espacios es precisamente algo que un operador debe corregir, no algo que el usuario
pueda resolver reintentando.

- **GIVEN** un JWT verificado cuyo `project_ids` es `'   '`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `setSession` DEBE devolver
  `{ ok: false, reason: 'missing_claims', missing: ['project_ids'] }`
- **AND** `authStore.status` NO es `'authed'`
- _Verificacion vitest:_ `test_project_ids_blank_scalar_is_owned_by_the_presence_guard`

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

Además, cada request MUST estar acotado por un límite de tiempo. Si el servidor
no responde antes de ese límite, el cliente MUST reportar la condición como un
tiempo agotado — distinguible, de forma estructural (no por texto libre), de
cualquier rechazo efectivo del servidor. MUST NOT sintetizar un código de estado
HTTP que nunca existió para esa condición. Si la request dispara un reintento
interno (p. ej. tras un 401), ese reintento MUST consumir el tiempo restante del
límite original, no uno nuevo — el límite total percibido por quien llama nunca
se duplica en silencio.

(Previously: ninguna request tenía límite de tiempo; una request colgada
esperaba indefinidamente, sin producir jamás un error observable. Ver design.md D1-D4.)

> **Cláusula restaurada al archivar.** La frase *"— los componentes usan hooks de
> `lib/api/hooks.ts`"* del párrafo de arriba proviene de
> `openspec/changes/bloque-6-frontend/specs/frontend-auth/spec.md:303-304`. El bloque `MODIFIED`
> de `sources-debt-paydown` (`.../sources-debt-paydown/specs/frontend-auth/spec.md:23`) conservó
> solo la prohibición (*"Ningun componente MUST importar `client.ts` directamente."*) y perdió la
> mitad positiva, que es la que dice **por dónde sí** debe pasar un componente. Ver
> [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar).
>
> Las 4 líneas `_Verificacion vitest:_` de los primeros 4 scenarios también fueron restauradas
> desde la base; los 2 scenarios de tiempo agotado son aporte nuevo del delta y no traen test
> nombrado — **no se inventa ninguno al archivar**.

#### Scenario: client adjunta Authorization Bearer en cada request

- GIVEN `authStore` con `accessToken: 'my-token'`
- WHEN se hace una request vía `apiClient`
- THEN el `fetch` subyacente incluye `Authorization: Bearer my-token`
- _Verificacion vitest:_ `test_api_client_attaches_bearer_token`

#### Scenario: client lanza ApiError con status 403 sin redirigir

- GIVEN una respuesta 403 en `application/problem+json`
- WHEN se hace la request
- THEN se lanza `ApiError` con `status: 403` y no hay redirección
- _Verificacion vitest:_ `test_api_client_throws_403_without_redirect`

#### Scenario: client llama clear y silentRenew ante 401

- GIVEN una respuesta 401
- WHEN se hace la request
- THEN `authStore.clear()` y `silentRenew()` son invocados
- _Verificacion vitest:_ `test_api_client_calls_clear_and_silent_renew_on_401`

#### Scenario: client no adjunta Bearer si el token es null

- GIVEN `authStore.accessToken: null`
- WHEN se hace la request
- THEN el `fetch` no incluye el header `Authorization`
- _Verificacion vitest:_ `test_api_client_omits_bearer_when_no_token`

#### Scenario: una request que excede su límite de tiempo se reporta como tiempo agotado, no como rechazo del servidor

- GIVEN una request cuyo servidor nunca responde
- WHEN transcurre el límite de tiempo de esa llamada
- THEN el llamador recibe una condición de tiempo agotado identificable sin parsear texto de error, y nunca un `status` HTTP sintético

#### Scenario: un reintento interno tras un 401 no reinicia el límite de tiempo

- GIVEN una request que dispara el reintento interno de renovación de sesión
- WHEN el reintento también tarda en resolver
- THEN el tiempo agotado se reporta a más tardar cuando vence el límite original de la request, nunca el doble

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

## RESTAURADO AL ARCHIVAR

El bloque `MODIFIED` de `sources-debt-paydown`
(`openspec/changes/sources-debt-paydown/specs/frontend-auth/spec.md:12-72`) llegó
**completo en scenarios** (los 4 de la base + 2 nuevos) pero **degradado en contenido**. Se tomó su
texto como autoridad sobre lo que cambió (el límite de tiempo por request) y se re-adjuntó lo que
simplemente omitió.

| # | Restaurado | Origen (`file:line`) | Por qué |
|---|---|---|---|
| 1 | `_Verificacion vitest:_ test_api_client_attaches_bearer_token` | `openspec/changes/bloque-6-frontend/specs/frontend-auth/spec.md:313` | El delta eliminó las 4 líneas de verificación. `openspec/config.yaml:47` exige que cada spec mapee a al menos un caso de prueba; estos tests ya existen nombrados en la base. |
| 2 | `_Verificacion vitest:_ test_api_client_throws_403_without_redirect` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:323` | Ídem. |
| 3 | `_Verificacion vitest:_ test_api_client_calls_clear_and_silent_renew_on_401` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:333` | Ídem. |
| 4 | `_Verificacion vitest:_ test_api_client_omits_bearer_when_no_token` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:341` | Ídem. |
| 5 | Mitad positiva de la cláusula de frontera: *"— los componentes usan hooks de `lib/api/hooks.ts`"* | `.../bloque-6-frontend/specs/frontend-auth/spec.md:303-304` | El delta (`:23`) conservó solo la prohibición. Sin la mitad positiva, la spec dice qué **no** hacer pero no por dónde **sí** pasa un componente; la frontera arquitectónica deja de ser accionable. |

### Conservado del delta — NO revertido

- Los 2 párrafos normativos nuevos (límite de tiempo por request; el reintento interno consume el
  tiempo restante, no uno nuevo) y la nota `(Previously: …)`.
- Los 2 scenarios nuevos (`:62`, `:68`): tiempo agotado reportado como tal sin `status` HTTP
  sintético, y reintento que no reinicia el límite. **Sin test nombrado en el origen — no se
  inventa ninguno al archivar.**
- La prosa condensada de los 4 scenarios de la base. El delta la reescribió más breve
  (p. ej. sin el detalle del mock de `fetch` ni la llamada exacta a `apiClient`) pero **conserva las
  mismas aserciones observables**; se toma la versión del delta y solo se le re-adjunta la línea de
  verificación. El detalle de setup de los mocks de la base (`:309-312`, `:317-320`, `:327-332`,
  `:337-340`) **no se re-adjuntó**: es detalle de implementación del test, no criterio de aceptación.

---

## Observaciones registradas al archivar

> **1. `lib/api/hooks.ts` no está especificado en ningún requirement.**
>
> La cláusula restaurada obliga a los componentes a consumir el backend *"via hooks de
> `lib/api/hooks.ts`"*, pero ningún requirement del repositorio define ese módulo. En la práctica
> los hooks viven en archivos propios por caso de uso — `lib/api/useCreateSource.ts` (requirement
> `use-create-source-mutation-http` de `openspec/specs/sources-management/spec.md`),
> `useUploadSource`, `useSupportedFormats`, `useDeleteSource`. Se registra la discrepancia de
> nomenclatura entre la cláusula heredada de B6 y la organización real de archivos; **no se
> reconcilia al archivar** (haría falta un cambio que decida si `hooks.ts` es un barrel o si la
> cláusula debe hablar de `lib/api/`).

> **2. `Action.DELETE` en el frontend ya estaba previsto por la base.**
>
> `use-can-mapea-rol-a-permisos-espejando-el-backend` ya incluye `DELETE` en la firma de `useCan` y
> en la tabla de permisos (`org_admin`, `project_manager`), decisión documentada en el punto 3 de la
> nota de reconciliación de abajo. Por eso el requirement `delete-affordance-gated-by-delete-tier`
> de `openspec/specs/sources-management/spec.md` puede apoyarse en `useCan("DELETE", projectId)`
> sin necesidad de modificar esta capability.

---

## Nota de reconciliacion design-vs-contrato-backend — heredada de `bloque-6-frontend`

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
