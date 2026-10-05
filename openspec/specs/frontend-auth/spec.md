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
>
> **Quinto y sexto change — y RECONCILIACIÓN 2026-09-02.** La cabecera de arriba habla de "tres
> cambios" más un cuarto, pero después llegaron dos más: `google-idp-and-backend-session` (flip de
> IdP a Google, intercambio de código mudado al backend, **retiro de `silentRenew`** por design D8)
> e `identity-authz-and-areas` (permisos resueltos desde Postgres por request, retiro de la
> blacklist de `jti`). Ninguno de los dos actualizó la cabecera ni el mapa de procedencia, así que
> esta spec quedó **contradiciéndose a sí misma**: tres lugares seguían mandando `silentRenew()`
> mientras el requirement `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla` —el que
> shippeó— manda lo contrario.
>
> Esta reconciliación NO cambia ningún comportamiento: alinea el texto con el código ya embarcado.
> Cada enunciado reescrito lleva su cita `file:line`. Lo reconciliado: la nota de testing, la
> cláusula de expiración de `token-en-memoria-nunca-localStorage`, la cláusula de 401 y su scenario
> en `api-client-adjunta-bearer-y-maneja-errores-http`, dos citas de test colgadas, el mapa de
> procedencia, y el registro de retiro que faltaba. Ver [RETIRADO](#retirado-silent-renew-antes-del-vencimiento).
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Modifico 3**: `jwt-decodificado-a-claims`, `copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1`, `tipos-ts-espejan-contrato-backend-frozen`. **Agrego 2**: `use-can-consulta-permisos-nombrados-resueltos-por-el-backend`, `el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto`. **Removio 1** (con Reason y Migration en el delta): `use-can-mapea-rol-a-permisos-espejando-el-backend`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/frontend-auth/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `sesion-multipestana-y-proyectos-admin`** (carril Grande, archivado el 2026-10-05). **Modifico 4**: `token-en-memoria-nunca-localStorage`, `logout-limpia-token-y-revoca-sesion`, `auth-guard-redirige-no-autenticados`, `use-can-consulta-permisos-nombrados-resueltos-por-el-backend`. **Agrego 1**: `la-sesion-se-entrega-entre-pestanas-del-mismo-origen`.
> Delta de origen: `openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/frontend-auth/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/sesion-multipestana-y-proyectos-admin/archive-report` (Engram).
> Ajustes de archivado: se quitó la marca "a crear" de los verificadores fusionados (los tests existen);
> la cita por número de línea del escenario de rehidratación hacia `authStore.test.ts` había derivado 103 líneas
> y pasa a citar por nombre; la fila 6 del mapa de procedencia, que decía que no había revocación server-side, se refrescó.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Aporte |
|---|---|---|---|
| `bloque-6-frontend` | base | §F1 "Auth OIDC PKCE"; AD-B6-1..5; Riesgos R1, R6 | 10 `ADDED` |
| `sources-debt-paydown` | 2.º | `design.md` — D1, D2, D3, D4 | 1 `MODIFIED` |
| `figma-shell-home-migration` | 3.º | `design.md` — Decisión 4 (aterrizaje a `/` en lugar de `/chat`) | 1 `MODIFIED` (aplicado al mismo `auth-callback-intercambia-code-por-token`) |
| `frontend-claims-shape-guard` | 4.º | validación de FORMA de `project_ids` | 1 `MODIFIED` |
| `google-idp-and-backend-session` | 5.º | design D6, D7, **D8**; el flip de IdP a Google | 2 `ADDED`, 2 `MODIFIED` (renombres), **1 `REMOVED`** |
| `identity-authz-and-areas` | 6.º | design D3, D4; §5 (retiro de la blacklist de `jti`) | 1 `ADDED`, 3 `MODIFIED` |
| `sesion-multipestana-y-proyectos-admin` | posterior | design D1, D2, D3.b, D4 (handoff entre pestañas, logout que revoca en el servidor) | 1 `ADDED`, 4 `MODIFIED` |
| | | **Total** | **15 requirements, 70 scenarios** — recontado sobre el cuerpo al archivar `sesion-multipestana-y-proyectos-admin` (2026-10-05; antes de ese merge eran 14 y 56, no 12 y 40: la tabla no tiene filas para `areas-niveles-proyectos-mvp1` ni `asignar-rol-administrador`) |

### Mapa requirement → origen

> **Reconciliado 2026-09-02.** Este mapa describía el estado tras los primeros cuatro cambios y
> quedó atrasado: dos cambios posteriores (`google-idp-and-backend-session`,
> `identity-authz-and-areas`) renombraron requirements, retiraron uno y agregaron tres, y el mapa
> seguía diciendo "intacto" para filas que ya no lo estaban. Las filas de abajo reflejan el estado
> **actual** del cuerpo de esta spec; la columna "Resolución" dice qué le pasó al requirement de la
> base, no qué decía el delta que lo tocó por última vez.

| # | Requirement (nombre actual) | Origen final | Resolución |
|---|---|---|---|
| 1 | `oidc-login-redirecta-al-idp` | `openspec/changes/bloque-6-frontend/specs/frontend-auth/spec.md:49` → `MODIFIED` por `openspec/changes/archive/google-idp-and-backend-session/specs/frontend-auth/spec.md` | **renombrado y reescrito** (era `oidc-login-redirecta-a-keycloak`): el intercambio de código se mudó al backend y el frontend genera PKCE él mismo. NO intacto |
| 2 | `auth-callback-cambia-el-code-por-la-sesion-del-backend` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:79` → `MODIFIED` por `openspec/changes/figma-shell-home-migration/specs/frontend-auth/spec.md:10` → `MODIFIED` por `.../archive/google-idp-and-backend-session/specs/frontend-auth/spec.md` | **renombrado y reescrito** (era `auth-callback-intercambia-code-por-token`): el intercambio se mudó al backend (`POST /auth/session`) y el `id_token` del IdP ya no vuelve al browser. El redirect `/chat` → `/` de `figma-shell-home-migration` se conserva. NO intacto |
| 3 | `token-en-memoria-nunca-localStorage` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:118` | nombre intacto; **cuerpo reconciliado 2026-09-02**: la rama `silentRenew()` ante un token expirado se reemplazó por `clear()` (ver fila 5). **MODIFIED** por `.../archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/frontend-auth/spec.md`: el token adoptado por handoff entra solo por `setSession`, y la cita `authStore.ts:207-214` pasó a símbolo |
| 4 | `jwt-decodificado-a-claims` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:163` → `MODIFIED` por `openspec/changes/frontend-claims-shape-guard/specs/frontend-auth/spec.md:12` → `MODIFIED` por `.../archive/identity-authz-and-areas/specs/frontend-auth/spec.md` | **reescrito**: `org_id`/`project_ids`/`roles` ya NO se derivan del JWT — vienen de `GET /me`, porque el token de sesión del backend solo lleva `iss/aud/sub/jti/iat/exp` (`apps/backend/src/mobeats_kb/infrastructure/adapters/auth/session_token_adapter.py:107-114`). La validación de FORMA de `project_ids` que aportó `frontend-claims-shape-guard` quedó absorbida. NO intacto |
| 5 | ~~`silent-renew-antes-del-vencimiento`~~ | `.../bloque-6-frontend/specs/frontend-auth/spec.md:195` → `REMOVED` por `openspec/changes/archive/google-idp-and-backend-session/specs/frontend-auth/spec.md:144` | **RETIRADO.** El mapa decía "intacto" y era falso: el requirement no está en el cuerpo de esta spec desde `google-idp-and-backend-session`, y su retiro no tenía registro acá. Registro agregado en [RETIRADO](#retirado-silent-renew-antes-del-vencimiento). Reemplazado por el requirement 13 |
| 6 | `logout-limpia-token-y-revoca-sesion` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:229` → `MODIFIED` por `.../archive/identity-authz-and-areas/specs/frontend-auth/spec.md` → `MODIFIED` por `.../archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/frontend-auth/spec.md` | **reescrito dos veces.** `identity-authz-and-areas` retiró la revocación server-side (`POST /auth/logout` y la blacklist de `jti`, tombstone en `apps/backend/src/mobeats_kb/api/main.py`). `sesion-multipestana-y-proyectos-admin` (2026-10-05) la **reinstaló por otra ruta**: `logout()` inicia `DELETE /auth/session` con el token previo a `clear()` (`backend-session-tokens §delete-auth-session-revoca-las-sesiones-del-propio-llamante`), que sube `tokens_valid_from` del propio usuario, y avisa el logout a las otras pestañas. `POST /auth/logout` sigue retirado. El nombre "revoca-sesion" vuelve a describir el cuerpo. NO intacto |
| 7 | `auth-guard-redirige-no-autenticados` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:257` → `MODIFIED` por `.../archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/frontend-auth/spec.md` | **modificado**: la redirección se difiere y relee el estado al disparar, espera el handoff y no lleva `redirect=`. NO intacto |
| 8 | `api-client-adjunta-bearer-y-maneja-errores-http` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:292` → `MODIFIED` por `openspec/changes/sources-debt-paydown/specs/frontend-auth/spec.md:12` | delta = autoridad sobre lo que cambió; contenido degradado restaurado desde la base. **Cuerpo reconciliado 2026-09-02**: la cláusula de 401 mandaba `silentRenew()` y contradecía al requirement 13 |
| 9 | `use-can-mapea-rol-a-permisos-espejando-el-backend` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:345` | intacto |
| 10 | `tipos-ts-espejan-contrato-backend-frozen` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:402` | intacto |
| 11 | `copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1` | `ADDED` por `.../archive/google-idp-and-backend-session/specs/frontend-auth/spec.md:122` → `MODIFIED` por `.../archive/identity-authz-and-areas/specs/frontend-auth/spec.md` | agregado después de que se escribió este mapa; faltaba la fila |
| 12 | `dev-auto-login-gateado-al-perfil-local` | `ADDED` por `.../archive/identity-authz-and-areas/specs/frontend-auth/spec.md` | ídem |
| 13 | `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla` | `ADDED` por `.../archive/google-idp-and-backend-session/specs/frontend-auth/spec.md` | ídem. Es el reemplazo declarado del requirement 5 |
| 14 | `la-sesion-se-entrega-entre-pestanas-del-mismo-origen` | `ADDED` por `.../archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/frontend-auth/spec.md` | nuevo. `use-can-consulta-permisos-nombrados-resueltos-por-el-backend`, que tampoco tiene fila en este mapa, recibió en el mismo cambio un bloque `MODIFIED` (aclaración del predicado de acción) |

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

### Deriva de los metadatos heredados (registrada 2026-09-02, NO reescrita)

Las dos tablas de arriba son **registro histórico de lo que declaró cada change en su momento**, no
una descripción del estado actual. Reescribirlas falsificaría ese registro, así que se dejan
verbatim y la deriva se anota acá. Cuatro puntos donde ya no describen el código embarcado:

1. **`silentRenew` en "Archivos afectados"** — la entrada dice `oidc.ts` *(UserManager — login,
   handleCallback, silentRenew, logout)*. `silentRenew` está retirado; los métodos exportados hoy
   son `login`, `handleCallback`, `logout` (`apps/frontend/lib/auth/oidc.ts:8`), más `devAutoLogin`
   / `devRenew`. Ver [RETIRADO](#retirado-silent-renew-antes-del-vencimiento).
2. **ADR-002 (JWT blacklist)** — dice *"el backend revoca jti; el frontend pasa el token"*. La
   blacklist de `jti` en Valkey está **retirada**: Google no emite un `jti` estable, así que no hay
   clave que blacklistear (`apps/backend/src/mobeats_kb/api/middleware/auth.py:15-17`). La
   revocación vive ahora en `users.status` / `users.tokens_valid_from`, leídos en cada request.
   Registro completo en `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md` (la
   capability `jwt-revocation` se borro el 2026-09-07 al quedarse sin requirements).
   **Ojo:** Valkey/Redis SIGUE vivo,
   pero para la cola `arq`, no para auth
   (`apps/backend/src/mobeats_kb/api/settings.py:270-275`) — "la blacklist se retiró" no es
   "Valkey se retiró".
3. **ADR-018 y "Depende de B2 (Keycloak realm `mobeats`)"** — Keycloak dejó de ser el ÚNICO IdP,
   pero **sigue vivo como el IdP LOCAL** (`charts/mobeats-kb/values-local.yaml`, bloque `keycloak:`,
   `charts/mobeats-kb/templates/keycloak-deployment.yaml:27-28`). El IdP de dev/cloud es Google
   (`charts/mobeats-kb/values-dev.yaml:80-86`, `.gitlab/ci/build.yml:101`). Los dos son actuales:
   el gate estático `/realms/` en el issuer es lo que separa las dos ramas
   (`oidc.ts::_isLocalKeycloakProfile`), y por eso los requirements de logout y de dev-auto-login
   hablan de "perfil Keycloak local" en lugar de dar a Keycloak por retirado.
4. **"Claims: sub/org_id/project_ids/roles/jti/exp" en "Depende de"** — describía claims que
   viajaban EN el token. El token de sesión que emite el backend lleva únicamente
   `iss/aud/sub/jti/iat/exp`
   (`apps/backend/src/mobeats_kb/infrastructure/adapters/auth/session_token_adapter.py:107-114`);
   `org_id`/`project_ids`/`roles` se resuelven desde Postgres en cada request
   (`apps/backend/src/mobeats_kb/api/middleware/auth.py:128-143`) y llegan al frontend por
   `GET /me`. El requirement `jwt-decodificado-a-claims` ya refleja esto correctamente.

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
  ante 401 llama `authStore.clear()` y **NO intenta renovación alguna**
  (`apps/frontend/lib/api/client.ts:8-9`). El requirement autoritativo es
  `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla`.
- **RBAC unit**: `useCan` es pura logica de mapeo — testear sin render, pasando
  directamente el estado del store; verificar todos los roles contra READ/WRITE/ADMIN/DELETE.
- Los tests DEBEN correr con `vitest run` sin levantar Keycloak ni el backend real.
- Strict TDD: el test RED canonico es
  `test_login_redirects_to_the_idp_authorization_endpoint`
  (`apps/frontend/tests/unit/lib/auth/oidc.test.ts:106`) — falla porque `oidc.ts`
  aun no existe; la implementacion lo hace pasar. (Se llamaba
  `test_login_redirects_to_keycloak_authorization_endpoint`; fue renombrado con el
  requirement cuando el IdP dejó de ser solo Keycloak, y esta cita quedó colgada
  hasta esta reconciliación.)

Runner:
```
npm run test -- apps/frontend/tests/unit/lib/auth/
npm run test -- apps/frontend/tests/unit/lib/api/
npm run test -- apps/frontend/tests/unit/stores/
```

---

## Requirements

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

**(Previamente, requirement `oidc-login-redirecta-a-keycloak`: `login()` invocaba
`UserManager.signinRedirect()` de oidc-client-ts, que manejaba el `code_verifier`
internamente en `sessionStorage`. Renombrado además de reescrito porque el IdP dejó de ser
Keycloak.)**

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

---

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

**(Previamente, requirement `auth-callback-intercambia-code-por-token`: `handleCallback()`
llamaba `UserManager.signinRedirectCallback()` para intercambiar el `code` contra el IdP
en el browser y guardaba el `id_token` del IdP. Renombrado además de reescrito porque el
intercambio se mudó al backend. El aterrizaje en `/` tras un login exitoso se conserva —
ver el scenario de éxito.)**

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

---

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
  (`apps/frontend/tests/unit/stores/authStore.test.ts`, citado por nombre) — reapuntado desde
  test_auth_provider_rehydrates_from_session_storage_not_local_storage

#### Scenario: un token adoptado por handoff no toca localStorage

- **GIVEN** un bus falso con una oferta válida y `localStorage.setItem` espiado
- **WHEN** la pestaña adopta la oferta
- **THEN** el token queda en el `sessionStorage` de esta pestaña y `localStorage.setItem` NO es llamado
- _Verificación vitest:_ `test_handoff_adoption_writes_only_session_storage` (`sessionHandoff.test.ts`)

---

### Requirement: jwt-decodificado-a-claims

> **Agregado en la pasada de specs del bloque 5.** Ningun delta de este cambio tocaba este
> requirement, y la unidad 2b.4 lo falsifico de frente: exigia poblar
> `authStore.claims.project_ids`/`roles` desde `GET /me`, y los dos campos se retiraron de la
> respuesta de identidad Y del tipo `Claims` (`apps/frontend/types/api.ts`, `export interface Claims`, verificado por
> lectura). Sin este bloque, al archivar queda un MUST que ningun codigo puede satisfacer — la
> septima instancia de la clase MUST-colgado que `CLAUDE.md` cuenta.

`authStore` MUST dejar de derivar del payload decodificado del JWT cualquier campo que no sea
identidad. En su lugar, tras `setSession(token)`, MUST llamar `GET /me` y poblar `authStore.claims`
con la respuesta del backend: `org_id`, el **sujeto** (`is_admin`) y los **conjuntos de permisos
nombrados** ya resueltos (plataforma y administracion), mas el Nivel como dato de DISPLAY. `sub`,
`jti` y `exp` siguen decodificandose del token (identidad y expiracion), pero MUST NOT considerarse
fuente de permisos.

MUST NOT poblar —ni tipar— un conjunto de colecciones del sujeto ni un mapa de sujeto a rol en
`claims`: los dos se retiraron con `role_grants` y volver a leerlos seria reabrir el eje que este
cambio cierra. El conjunto de colecciones accesibles vive en el backend, es lo que filtra el
retrieval, y deliberadamente NO viaja al frontend (design D7).

(Previously: exigia poblar `authStore.claims.org_id`/`project_ids`/`roles` con la respuesta de `/me`,
y su escenario de camino feliz aseveraba que los tres reflejaban `/me` y no el payload del JWT. Antes
de eso, los campos se leian todos del JWT decodificado con `jwt-decode`, con validacion de forma del
conjunto de colecciones.)

Si `GET /me` falla (401/403/network), MUST llamar `authStore.clear()` y NO marcar
`status: 'authed'` — el mismo criterio fail-closed que el guard de claims ausentes.

La llamada a `GET /me` MUST tener un **timeout acotado** via `AbortController`. Un `fetch` pelado no
tiene cota propia: si el backend acepta la conexion y no responde nunca, la promesa nunca resuelve,
el store queda en `resolving` para siempre y `AuthGuard` —que trata `resolving` como
`authenticating`— muestra un spinner sin cota ni reintento. Al expirar, el timeout MUST tratarse
como el fallo de `/me` que ya esta manejado (limpiar sesion, fail-closed), **nunca** como un
`authed` optimista. El timer MUST limpiarse en el camino feliz, para que un timeout viejo no
desarme una sesion sana.

#### Scenario: un GET /me colgado se aborta y falla cerrado

- **GIVEN** un JWT valido y un `GET /me` que acepta la conexion y no responde nunca
- **WHEN** `authStore.setSession(jwt)` y transcurre `ME_REQUEST_TIMEOUT_MS`
- **THEN** la promesa resuelve `{ ok: false, reason: 'me_request_failed' }`, `status` es `'anon'`,
  y `accessToken`/`claims`/`sessionStorage` quedan limpios
- **AND** antes de que expire, `status` MUST seguir siendo `'resolving'` (la cota no dispara antes)
- **AND** una resolucion exitosa MUST NOT ser abortada por un timer viejo
- _Verificacion vitest (fake timers, sin temporizadores reales):_
  `aborts a hung GET /me and fails closed instead of pending forever` (`:460`),
  `passes an AbortSignal to fetch` (`:483`),
  `does not abort a request that already succeeded` (`:495`) — los tres EXISTENTES, sin cambios

#### Scenario: setSession decodifica identidad y puebla el sujeto desde GET /me

- **GIVEN** un JWT valido con `sub`, `jti` y `exp`, cuyo payload ademas trae un `org_id` senuelo y un
  mapa de roles senuelo (los campos que la version anterior de este requirement mandaba leer)
- **AND** `GET /me` que responde `status: 'active'` con otro `org_id`, el sujeto y sus permisos
  nombrados
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.claims.org_id` refleja la respuesta de `/me`, no el senuelo del JWT
- **AND** `sub`, `jti` y `exp` salen del token
- **AND** `claims` NO expone un conjunto de colecciones ni un mapa de roles — el senuelo del JWT no
  aparece por ninguna via
- _Verificacion vitest:_ `test_set_session_populates_permissions_from_get_me_not_jwt_payload` — test
  EXISTENTE (`:131`), sin cambios; su token senuelo es lo que hace que la asercion no pueda pasar por
  coincidencia

#### Scenario: un token sin org_id ni conjunto de colecciones se acepta igual

Control positivo del parrafo de MUST NOT: sin el, una implementacion que siguiera exigiendo esos
campos en el payload pasaria el escenario de arriba (donde el senuelo SI los trae) y rechazaria en
produccion todo token real, que ya no los lleva.

- **GIVEN** un JWT valido que trae unicamente `sub`, `jti` y `exp`
- **AND** `GET /me` que resuelve con acceso
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `accepts a token WITHOUT org_id or project_ids at all` — test EXISTENTE
  (`:156`), sin cambios

#### Scenario: GET /me fallando limpia la sesion

- **GIVEN** un JWT valido pero `GET /me` responde 401
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.clear()` es llamado y `status` no es `'authed'`
- _Verificacion vitest:_ `test_set_session_clears_store_when_get_me_fails` — test EXISTENTE, en sus
  tres variantes (`network error` `:330`, `HTTP 401` `:342`, `HTTP 403` `:351`), sin cambios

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
- _Verificación vitest:_ `revokes the server session with the pre-clear token and never calls /auth/logout` (`oidc.test.ts`), reemplaza al test anterior que asertaba que el logout no hacía ningún `fetch` (su nombre se retiró del spec al archivar; ver el delta de origen)

#### Scenario: si el revoke falla o cuelga, la sesión local se limpia y se avisa igual

- **GIVEN** `fetch` que rechaza, o que nunca resuelve, con issuer de Google
- **WHEN** `await logout()`
- **THEN** `logout()` resuelve sin lanzar, `clear()` y el aviso ocurren, y queda un `console.warn`
- _Verificación vitest:_ `clears and broadcasts even when the revocation fails or hangs` (`oidc.test.ts`)

#### Scenario: sin token no hay revoke pero sí aviso

- **GIVEN** `authStore` sin `accessToken`
- **WHEN** `await logout()`
- **THEN** no hay ningún `fetch` y el aviso `logout` se difunde igual
- _Verificación vitest:_ `broadcasts logout without a fetch when there is no token` (`oidc.test.ts`)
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
- _Verificación vitest:_ `test_providers_and_guard_wait_for_the_handoff_before_redirecting` (`tests/unit/providers.test.tsx`)

---

### Requirement: api-client-adjunta-bearer-y-maneja-errores-http

`lib/api/client.ts` MUST ser el UNICO modulo que hace `fetch` al backend.
MUST leer `authStore.accessToken` (via el store de Zustand, NO via prop ni parametro)
y adjuntar el header `Authorization: Bearer <token>` a cada request saliente.
MUST prepender `process.env.NEXT_PUBLIC_API_URL` a cada path relativo.
MUST parsear respuestas de error con `Content-Type: application/problem+json`
(RFC 7807) y lanzar un `ApiError` con `{ status: number, detail: string, type: string }`.
Ante HTTP 401: MUST llamar `authStore.clear()` y MUST NOT intentar renovación alguna en el
camino de producción; la sesión termina y `AuthGuard`, que observa el estado `anon`, lleva a
`/login` (`apps/frontend/lib/api/client.ts:8-9`). El requirement autoritativo de esa
conducta, con su excepción acotada de dev, es
`un-401-termina-la-sesion-en-vez-de-intentar-recuperarla`. MUST NOT redirigir ante 403;
MUST lanzar `ApiError` con `status: 403` para que la capa de UI muestre un toast.
Ningun componente MUST importar `client.ts` directamente — los componentes usan hooks
de `lib/api/hooks.ts`. Ningun hook MUST leer `accessToken` directamente del store —
`client.ts` lo toma solo.

Además, cada request MUST estar acotado por un límite de tiempo. Si el servidor
no responde antes de ese límite, el cliente MUST reportar la condición como un
tiempo agotado — distinguible, de forma estructural (no por texto libre), de
cualquier rechazo efectivo del servidor. MUST NOT sintetizar un código de estado
HTTP que nunca existió para esa condición. Si la request dispara un reintento
interno, ese reintento MUST consumir el tiempo restante del
límite original, no uno nuevo — el límite total percibido por quien llama nunca
se duplica en silencio. El ÚNICO reintento interno que queda es el de `devRenew()` tras un
401, gateado a `NEXT_PUBLIC_DEV_AUTOLOGIN === "true"`
(`apps/frontend/lib/api/client.ts:223`); el reintento de `silentRenew()` que existía antes
está retirado.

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
>
> **Reconciliado 2026-09-02.** De esas 4 líneas restauradas, **una citaba un test que ya no
> existía** (`test_api_client_calls_clear_and_silent_renew_on_401`): se restauró desde la base sin
> revisarla contra el código, y el archivado la dio por buena. Es el modo de falla del propio
> control de restauración — restaurar es copiar, no verificar. Las otras 3 sí resuelven. Los 2
> scenarios de tiempo agotado ya tienen test y quedaron citados.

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

#### Scenario: client limpia y no renueva ante 401

- GIVEN una respuesta 401
- WHEN se hace la request
- THEN `authStore.clear()` es invocado
- **AND** NINGUNA renovación se intenta — `devRenew` (el único mecanismo que queda) no es
  llamado, porque `NEXT_PUBLIC_DEV_AUTOLOGIN` no está puesto en el camino de producción
- _Verificacion vitest:_ `test_api_client_clears_and_attempts_no_renewal_on_401`
  (`apps/frontend/tests/unit/lib/api/client.test.ts:159`, dentro de
  `describe("apiClient — 401 handling")`)

> **Scenario reapuntado, no borrado.** Decía *"client llama clear y silentRenew ante 401"* y
> citaba `test_api_client_calls_clear_and_silent_renew_on_401`, un test que no existe. La
> mitad que sobrevivió al retiro de `silentRenew` es la llamada a `clear()`, y la mitad que
> se invirtió (renovar → no renovar) es la que ahora se asevera explícitamente. Se conserva
> acá porque es la vista de la propiedad **desde la frontera del API client**; el requirement
> autoritativo, con la excepción acotada de dev, es
> `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla`.

#### Scenario: client no adjunta Bearer si el token es null

- GIVEN `authStore.accessToken: null`
- WHEN se hace la request
- THEN el `fetch` no incluye el header `Authorization`
- _Verificacion vitest:_ `test_api_client_omits_bearer_when_no_token`

#### Scenario: una request que excede su límite de tiempo se reporta como tiempo agotado, no como rechazo del servidor

- GIVEN una request cuyo servidor nunca responde
- WHEN transcurre el límite de tiempo de esa llamada
- THEN el llamador recibe una condición de tiempo agotado identificable sin parsear texto de error, y nunca un `status` HTTP sintético
- _Verificacion vitest:_ `test_api_client_rejects_with_ApiTimeoutError_after_default_timeout`
  (`apps/frontend/tests/unit/lib/api/client.test.ts:355`). **Al archivar no había test nombrado y
  deliberadamente no se inventó uno; ya existe, así que la cita se agrega al reconciliar
  (2026-09-02) en vez de dejar el scenario sin mapear —`openspec/config.yaml:47` exige al menos un
  caso de prueba por spec.**

#### Scenario: un reintento interno tras un 401 no reinicia el límite de tiempo

- GIVEN una request que dispara el reintento interno de renovación de sesión (hoy `devRenew()`, el
  único que queda — ver [RETIRADO](#retirado-silent-renew-antes-del-vencimiento))
- WHEN el reintento también tarda en resolver
- THEN el tiempo agotado se reporta a más tardar cuando vence el límite original de la request, nunca el doble
- _Verificacion vitest:_ `test_401_retry_consumes_the_remaining_budget_not_a_fresh_one`
  (`apps/frontend/tests/unit/lib/api/client.test.ts:527`). Misma nota que el scenario anterior: cita
  agregada al reconciliar, no inventada al archivar.

---

### Requirement: tipos-ts-espejan-contrato-backend-frozen

> **Reescrito en la pasada de PR6 (bloque de escritura de Áreas/Roles).** El `MODIFIED` anterior de
> este requirement (este mismo cambio) era **parcial**: reemplazaba el requirement entero de
> `openspec/specs/frontend-auth/spec.md:701-800` conservando solo la prosa del enum retirado y
> perdiendo el bloque de tipos (`QueryRequest`/`QueryResponse`/`QuerySource`/`SourceConfigType`/
> `CreateSourceRequest`/`CreateSourceResponse`/`ProblemDetail`), el MUST del test de drift, los tres
> scenarios de tipo y la nota del hueco de verificación conocido. Este bloque los conserva **todos**
> y además reconcilia `QueryRequest`/`QueryResponse` contra el `MODIFIED Requirements: post-query` de
> `api-endpoints` de este mismo cambio (payload por scope en vez de `project_id`; `conversation_id`,
> `message_id` y `retrieval_agreement` en la respuesta) — sin esta reconciliación el mirror describiría
> un contrato que este mismo cambio ya reemplazó en el backend.

`types/api.ts` MUST definir las interfaces TypeScript que espejan exactamente los schemas Pydantic
frozen del backend y el contrato ya resuelto de identidad. MUST NOT usar `any` en estos tipos. Los
tipos obligatorios son:

```typescript
// Espeja authStore.claims, poblado desde GET /me (jwt-decodificado-a-claims). NO es el payload del
// JWT: sub/jti/exp salen del token; org_id, is_admin, level y los permisos nombrados salen de /me.
interface Claims {
  sub: string;
  org_id: string;
  jti: string;
  exp: number;
  is_admin: boolean;
  level: { number: 1 | 2 | 3; alias: string | null } | null;
  platform_permissions: PlatformPermissionKey[];
  admin_permissions: AdminPermissionKey[];
}

type PlatformPermissionKey =
  | 'crear_proyectos'
  | 'compartir_conversaciones'
  | 'gestionar_fuentes_propias'
  | 'marcar_no_relevante'
  | 'ver_consumo';

type AdminPermissionKey =
  | 'crear_editar_eliminar_areas'
  | 'crear_editar_subareas'
  | 'vincular_carpetas_drive'
  | 'configurar_roles_y_permisos'
  | 'crear_editar_desactivar_usuarios'
  | 'asignar_area_subarea_nivel';

// Espeja el conjunto de accesos por (área, sensibilidad) que viaja en GET /me
// (la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad, level-access-grants). Ausencia de
// fila para un área ⇒ esa área no aparece en el arreglo (fail-closed, no un booleano en false).
// `sensitivities` lleva los literales del DDL (`publico_interno`, `restringido`, `confidencial`) y se
// tipa `string[]` a propósito: el catálogo de sensibilidades es del backend (CHECK del DDL y enum de
// dominio), como ya documenta `types/api.ts`.
interface AreaAccess { area_id: string; area_name: string; sensitivities: string[]; is_own_area: boolean; }

// Espeja QueryRequest / QueryResponse (api/schemas/query.py), reconciliado contra
// api-endpoints §post-query y query-scope-selection (design.md D2, D10): el payload declara General
// o una selección de entradas por área —nunca ids de colección (D7)—, y la respuesta agrega
// conversation_id, message_id, los dos campos de confianza y scope_notice.
interface ScopeEntryIn {
  area_id: string;
  sensitivities: string[] | null; // null = toda el área (dinámica); si no, no vacío, valores de AreaAccess.sensitivities
}
type QueryRequest =
  | { question: string; scope_kind: 'general'; entries?: never; top_k?: number; conversation_id: null }
  | { question: string; scope_kind: 'selection'; entries: [ScopeEntryIn, ...ScopeEntryIn[]]; top_k?: number; conversation_id: null }
  | { question: string; scope_kind?: never; entries?: never; top_k?: number; conversation_id: string }; // repregunta: sin alcance
interface ScopeNotice { unavailable_folder_count: number; unavailable_area_count: number; }
interface QueryResponse {
  answer: string | null;
  sources: QuerySource[];
  status: string;
  confidence: number | null;
  retrieval_agreement: number | null;
  conversation_id: string;
  message_id: string;
  scope_notice: ScopeNotice | null;
}
interface QuerySource { source_url: string; chunk_index: number; [key: string]: unknown; }

// Espeja CreateSourceRequest / CreateSourceResponse (api/schemas/sources.py + source_config.py)
type SourceConfigType = 'google_drive' | 'openproject' | 'transcript' | 'video' | 'manual';
// (un tipo discriminado por SourceConfigType con los campos exactos de cada modelo)
interface CreateSourceRequest { name: string; config: SourceConfig; }
interface CreateSourceResponse { source_id: string; job_id: string; status: string; }

// Espeja ProblemDetail RFC 7807 (para ApiError)
interface ProblemDetail { type: string; status: number; detail: string; title?: string; }
```

General y entradas MUST ser excluyentes en el tipo, una repregunta MUST NOT llevar alcance, y ningún
tipo de request o respuesta MUST admitir un identificador de colección.

MUST NOT existir un tipo, unión de literales ni constante que enumere los valores del enum `Role`
retirado (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`, `none`). El mapa
`claims.roles: Record<string, string>` MUST retirarse del contrato de identidad, **y con él el campo
que tipaba el conjunto de colecciones del sujeto**: los dos se retiraron juntos con `role_grants` en
la unidad 2b.4, y dejar uno tipado mientras el otro se va deja un campo que ninguna respuesta puebla
y que el próximo lector va a tomar por vigente. `AreaAccess` no es ese campo: tipa accesos por
`(área, sensibilidad)`, no un identificador de colección — `jwt-decodificado-a-claims` retira el
segundo, no el primero, y `level-access-grants` exige tipar el primero.
(Previously: `QueryRequest` era una interfaz con `scope_kind: 'area' | 'general'` y `area_id?:
string`, obligatorio cuando `scope_kind === 'area'`; `QueryResponse` no tenía `scope_notice`; y
`AreaAccess.sensitivities` se declaraba `Array<'P' | 'R' | 'C'>`, que nunca coincidió con el código
—`types/api.ts` lo tipa `string[]` y `/me` emite los literales del DDL—.
Antes: la nota de reconciliación declaraba que los valores posibles de `Claims.roles` eran los
literales de `Role`; el bloque de tipos listaba `Claims` con seis campos, dos de ellos el mapa de
roles y el conjunto de colecciones; `QueryRequest` transportaba `project_id`; `QueryResponse` no
tenía `conversation_id`/`message_id`/`retrieval_agreement`.)

> Las notas de reconciliación 2, 3 y 4 del archivo original quedan **obsoletas** con este delta:
> las tres razonan sobre la tabla de tiers. Se retiran junto con el requirement que las sostenía.

MUST existir un test de tipo (compile-time via `tsc --noEmit`) o un test de runtime que construya un
objeto de cada tipo y verifique que TypeScript lo acepta sin errores. El test de drift (AD-B6-5)
MUST fallar si alguien cambia los campos del contrato sin actualizar `types/api.ts`.

#### Scenario: el contrato de identidad no menciona el enum retirado

- **GIVEN** los tipos TS del contrato de identidad
- **WHEN** se buscan los literales del enum retirado
- **THEN** no aparece ninguno
- **AND** no existe el campo `roles` ni `project_ids` en `Claims`
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` en `apps/frontend`
  (`apps/frontend/package.json:10`, gate de CI en `.gitlab/ci/lint.yml:53`) más
  `test_frontend_has_no_local_permission_table` — test EXISTENTE, sin cambios

#### Scenario: Claims acepta todos los campos del backend y rechaza campos extra sin indice

> **Restaurado del requirement base** (`openspec/specs/frontend-auth/spec.md:752`). El encabezado de
> este bloque declara conservar "los tres scenarios de tipo" y este faltaba, asi que el `MODIFIED` lo
> habria borrado. El literal del **WHEN** se actualiza al `Claims` de arriba -sin `roles` ni
> `project_ids`, con `is_admin`, `level`, `platform_permissions` y `admin_permissions`- porque
> copiarlo verbatim contradiria al primer scenario de este mismo requirement, que exige que esos dos
> campos NO existan. La propiedad verificada es la misma: la forma de `Claims` es exacta.

- **GIVEN** `types/api.ts` con la interfaz `Claims`
- **WHEN** `const c: Claims = { sub: 'u', org_id: 'o', jti: 'j', exp: 1, is_admin: false, level: { number: 1, alias: null }, platform_permissions: [], admin_permissions: [] }`
- **THEN** TypeScript compila sin error (`tsc --noEmit` exit 0)
- **AND** agregarle a ese literal un campo que `Claims` no declara MUST NOT compilar - `Claims` no
  tiene firma de indice
- _Verificacion (typecheck, NO vitest):_ **el verificador de este scenario ES `npm run typecheck`**
  (`tsc --noEmit`, `apps/frontend/package.json:10`), con gate de CI en `.gitlab/ci/lint.yml:53`. No
  existe ni debe citarse un test de vitest: la forma de una interfaz TypeScript se borra en
  compilacion, asi que un test de runtime no puede verificarla. La forma se ejercita de verdad
  porque `apps/frontend/stores/authStore.ts:343` construye un literal `const claims: Claims = { ... }`:
  si a `Claims` le falta o le sobra un campo requerido, ese literal deja de compilar. (El base cita
  `:301` para ese literal; hoy esta en `:343`.)

#### Scenario: QueryResponse acepta los dos campos de confianza junto a los ids de conversación

Reemplaza al escenario `QueryResponse acepta confidence null y float`: la propiedad —`confidence`
admite `null` y `float`— se conserva íntegra; lo que se agrega es que el mismo objeto también deba
llevar `retrieval_agreement`, `conversation_id`, `message_id` y `scope_notice`, que es lo que el
`post-query` reescrito de `api-endpoints` exige emitir siempre.

- **GIVEN** `types/api.ts` con `QueryResponse`
- **WHEN** `const r: QueryResponse = { answer: 'resp', sources: [], status: 'ok', confidence: null, retrieval_agreement: null, conversation_id: 'c-1', message_id: 'm-1', scope_notice: null }`
- **AND** `const r2: QueryResponse = { ..., confidence: 0.82, retrieval_agreement: 0.82, scope_notice: { unavailable_folder_count: 1, unavailable_area_count: 0 } }`
- **THEN** ambos compilan sin error (`tsc --noEmit` exit 0)
- **AND** un literal que omite `conversation_id`, `message_id` o `scope_notice` MUST NOT compilar
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` / `.gitlab/ci/lint.yml:53`.
  `QueryResponse` se consume tipado en `apps/frontend/lib/api/useQueryKnowledge.ts:74` y
  `apps/frontend/components/organisms/ChatPanel.tsx:164` — test EXISTENTE
  `test_query_response_type_requires_conversation_and_message_ids`, **a crear** (compile-time)

#### Scenario: QueryRequest vuelve irrepresentable General con entradas

- **GIVEN** `types/api.ts` con `QueryRequest`
- **WHEN** se escribe un literal con `scope_kind: 'general'` y `entries`, otro con
  `scope_kind: 'selection'` y `entries: []`, y otro de repregunta (`conversation_id: 'c-1'`) con
  `scope_kind`
- **THEN** los tres `@ts-expect-error` se cumplen, y
  `{ scope_kind: 'selection', entries: [{ area_id: 'a-1', sensitivities: null }, { area_id: 'a-2', sensitivities: ['confidencial'] }], ... }`
  compila
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` / `.gitlab/ci/lint.yml:53`
  (`types/api.test-types.ts`)

#### Scenario: SourceConfig es un union discriminado por type con los 5 tipos del backend

- **GIVEN** `types/api.ts` con `SourceConfig`
- **WHEN** se construyen objetos para los 5 tipos: `google_drive`, `openproject`, `transcript`, `video`, `manual`
- **THEN** TypeScript acepta cada uno con sus campos propios y rechaza campos invalidos
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` / `.gitlab/ci/lint.yml:53`.
  `SourceConfig` se consume tipado en
  `apps/frontend/components/molecules/SourceConfigFields.tsx:37` — test EXISTENTE, sin cambios

#### Scenario: el conjunto de accesos por área y sensibilidad y los permisos nombrados están tipados

- **GIVEN** la respuesta de identidad y `Claims`
- **WHEN** se inspecciona su tipo
- **THEN** expone `AreaAccess[]`, `platform_permissions: PlatformPermissionKey[]` y
  `admin_permissions: AdminPermissionKey[]`, sin `any`
- **AND** un literal de `AreaAccess` que omite `sensitivities` MUST NOT compilar
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` en `apps/frontend` — test EXISTENTE
  `test_frontend_has_no_local_permission_table`, más `test_area_access_type_requires_sensitivities`,
  **a crear** (compile-time)

> **Hueco de verificación conocido, heredado sin cambios de la versión anterior de este requirement
> y NO cerrado por esta reescritura.** `tsc --noEmit` valida que el frontend sea coherente
> **consigo mismo**, no contra los schemas Pydantic del backend ni contra el `MODIFIED Requirements:
> post-query` de `api-endpoints`. Nada automatizado compara las dos definiciones hoy, así que un
> cambio de contrato en el backend —incluido el que este propio cambio introduce en `post-query`—
> puede embarcar con el typecheck verde si el mirror de arriba no se actualiza a mano. Se registra
> como hueco de verificación conocido; cerrarlo (por ejemplo generando los tipos desde los schemas
> Pydantic, o un test de contrato compartido) es un cambio propio, no una reconciliación, y por eso
> no se resuelve acá.

### Requirement: copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1

La clausula de los tres mensajes de "sin acceso" se conserva entera. Cambia SOLO la segunda
vinieta: `errorNoProjectAccess` MUST corresponder a la causa `no_access_grants` (antes
`empty_project_ids`) y MUST nombrar la accion del operador del modelo NUEVO —**asignar un Area y
un Nivel**—, no "otorgar acceso a una coleccion".

(Previously: la vinieta decia *"`errorNoProjectAccess` — causa `empty_project_ids`. MUST nombrar la
accion del operador (otorgar acceso a una coleccion)"*.)

Otorgar acceso a una coleccion es una fila de `role_grants`, o sea el eje que el modelo de Areas y
Niveles **no puebla**: la copy le indicaba al operador una accion que no desbloquea al usuario. Un
mensaje que nombra el remedio equivocado es peor que uno generico, porque manda a hacer trabajo que
no arregla nada.

El identificador del codigo de error (`no_project_access`) se CONSERVA: renombrarlo arrastraria las
claves de mensaje y los dos locales sin ningun cambio de conducta. Lo que estaba mal era la accion
que nombraba, no la etiqueta.

> **Los dos scenarios restaurados** (`la copy nombra Google...` y `el generico honesto...`) se
> copian **verbatim** del requirement base (`openspec/specs/frontend-auth/spec.md:846` y `:864`).
> No cambian con este delta: la prosa de arriba dice que la clausula de los tres mensajes se
> conserva entera, y un bloque `MODIFIED` reemplaza el requirement completo, asi que omitirlos los
> borraria. Sus verificadores estan vivos: `test_login_copy_names_google_as_the_real_idp`
> (`apps/frontend/tests/unit/messages/login-copy.test.ts:50`),
> `test_login_copy_no_longer_mentions_keycloak` (idem `:45`) y
> `the honest-generic message does not promise a specific fix` (idem `:86`).

#### Scenario: la copy nombra Google y no nombra un IdP retirado

- **GIVEN** los dos locales
- **WHEN** se lee `auth.loginWith`
- **THEN** contiene "google"
- **AND** no contiene "keycloak" ni "cognito"
- _Verificación vitest:_ `test_login_copy_names_google_as_the_real_idp`,
  `test_login_copy_no_longer_mentions_keycloak`

#### Scenario: cada causa distinguible nombra la accion del operador

- **GIVEN** los dos locales
- **WHEN** se leen `errorInactiveAccount` y `errorNoProjectAccess`
- **THEN** el primero nombra reactivar y el segundo nombra **asignar** (Area y Nivel)
- **AND** ninguno de los dos afirma que se asigna "una organizacion"
- _Verificacion vitest:_ `names the operator action for each distinguishable cause`,
  `test_error_no_access_copy_reflects_post_s1_access_model`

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

---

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

### Requirement: el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto

`authStore.setSession` MUST decidir si la identidad resuelta por `GET /me` puede usar la
aplicacion mirando **el eje de Areas y el sujeto Admin**, y nada mas.

**Definicion de "tiene acceso".** La cuenta MUST estar `active`, Y ADEMAS el sujeto MUST caer en uno
de estos **dos** casos:

1. **Admin** (`is_admin` verdadero). Siempre. El Admin no tiene Area ni Nivel por definicion, y en
   el arranque en frio existe ANTES de que exista cualquier configuracion de accesos: exigirle
   `area_access` no vacio dejaria afuera a la unica persona que puede otorgarselo a los demas.
2. **Sujeto Area+Nivel**: `area_access` presente y no vacio.

Formalmente: `active AND (is_admin OR area_access no vacio)`. La conjuncion con `active` MUST
evaluarse en los dos casos: `is_admin` MUST NOT pasar por encima del ciclo de vida de la cuenta.
Un `area_access` **ausente** de la respuesta MUST tratarse como vacio (denegado), no como
desconocido: fail-closed es la unica lectura segura de un campo que no llego.

**No hay un tercer disyunto, y su retiro es la unidad 2b.5 de este mismo cambio.** Existio uno
—"sujeto del eje viejo", con el conjunto de colecciones del token no vacio— y era deuda con fecha:
sobrevivio solo para que nadie perdiera el login mientras `role_grants` seguia siendo la autoridad de
los endpoints con `require()`. Con `role_grants` dropeada (2b.4) ese conjunto dejo de poblarse y de
viajar en la respuesta de identidad, asi que el disyunto se habria vuelto un **eje muerto decidiendo
el login**: su modo de falla no es un error sino un `[]` que el gate lee como "sin acceso", o sea la
misma expulsion total que el disyunto se agrego para evitar, esta vez sin que nada lo diga. Por eso
el gate MUST NOT leer ningun conjunto de colecciones del sujeto para decidir el acceso, ni siquiera
como disyunto adicional.

Que queden dos disyuntos y no tres NO abre un agujero: este gate no es una decision de autorizacion
—el backend sigue siendo la autoridad final por endpoint, con 403— sino la respuesta a "esta persona
puede usar la aplicacion".

La causa de `no_access` para "sin grant en ningun eje" MUST llamarse `no_access_grants`.
`empty_project_ids` MUST considerarse retirada: nombraba un solo eje y describia un remedio
(`role_grants`) que el modelo nuevo no puebla.

**Los claims se refrescan por re-login, no por un mecanismo nuevo.** Los claims salen de `GET /me`
solo en `setSession`. Un cambio de tipo (`api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`)
sube el piso de revocación del afectado **en los dos sentidos**, así que su próxima request recibe
401, el cliente limpia la sesión y el login siguiente vuelve a pasar por este gate con el tipo nuevo.
Por eso el frontend MUST NOT agregar un refetch de `GET /me` al recuperar el foco, ante un 403 ni por
temporizador para cubrir este caso: sería un mecanismo nuevo, corriendo para todos los usuarios, para
un evento que la revocación ya cubre. Consecuencias que MUST cumplirse:

- El **promovido** entra como Admin en su login siguiente (disyunto 1), sin Área ni Nivel.
- Aquel a quien se le **quitó el rol** queda sin áreas, así que su login siguiente MUST resolver
  `no_access` con causa `no_access_grants` hasta que se le asigne Área y Nivel.
- Quien se **quita el rol a sí mismo** no espera a una próxima request: su sesión MUST limpiarse
  (`authStore.clear()`) al confirmarse el cambio
  (`frontend-app-shell §el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`).
(Previously: el requirement no decía cómo se refrescan los claims porque el tipo de sujeto no podía
cambiar mientras la sesión vivía.)

#### Scenario: un Admin sin areas entra igual (control positivo del disyunto 1)

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: true`, `level: null` y `area_access: []`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_admits_an_admin_without_areas_or_projects` — test
  EXISTENTE (`apps/frontend/tests/unit/stores/authStore.test.ts:237`), sin cambios. Es también el
  login siguiente de un promovido

#### Scenario: asignar Area y Nivel desbloquea al sujeto (control positivo del disyunto 2)

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: false` y `area_access` con al menos un area
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_admits_a_level_subject_with_area_access_and_no_projects` —
  test EXISTENTE (`:256`), sin cambios. El nombre conserva `_and_no_projects` a proposito: nombra el
  caso de negocio —"el sujeto no tiene ninguna coleccion asignada"— que es exactamente el que el gate
  viejo expulsaba

#### Scenario: un Miembro sin `area_access` y que no es Admin NO tiene acceso

Este escenario **invierte** al que decia "un usuario del eje viejo no pierde el login". La inversion
es el punto de la unidad 2b.5: dejar el escenario viejo verde habria exigido conservar un eje muerto
decidiendo el login. Es también el login siguiente de alguien a quien se le quitó el rol.

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: false`, `level: null` y `area_access: []`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: false, reason: 'no_access', cause: 'no_access_grants' }`
- **AND** `status` es `'anon'` y `claims` queda en `null` (la sesion se limpia, no se degrada)
- _Verificacion vitest:_ `test_set_session_denies_a_member_without_area_access` — test EXISTENTE
  (`:273`), **reapuntado** desde
  `test_set_session_still_admits_a_legacy_role_grants_user_without_area_access`, cuya asercion es
  exactamente la que se invierte

#### Scenario: `is_admin` ausente en la respuesta se lee como denegado, no como desconocido

Control del fail-closed del campo faltante, y distinto del anterior: ahi `is_admin` llega en `false`
explicito; aca **no llega**. Sin este escenario, una lectura truthy laxa (`me.is_admin` en vez de
`me.is_admin === true`) o un default optimista pasan el escenario de arriba y dejan entrar a
cualquiera contra una api que todavia no emite el campo.

- **GIVEN** `GET /me` que responde `status: 'active'` y `area_access: []`, **sin** la clave `is_admin`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: false, reason: 'no_access', cause: 'no_access_grants' }` y `status` es `'anon'`
- _Verificacion vitest:_ `test_set_session_no_access_when_no_axis_grants_anything` — test EXISTENTE
  (`:213`), sin cambios

#### Scenario: `is_admin` no pasa por encima del ciclo de vida de la cuenta

- **GIVEN** `GET /me` que responde `status: 'inactive'` con `is_admin: true`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: false, reason: 'no_access', cause: 'inactive_status' }`
- _Verificacion vitest:_ `test_set_session_denies_an_inactive_admin`

#### Scenario: la sesión revocada por un cambio de tipo se limpia en la próxima request

- **GIVEN** una sesión cuyo token quedó por debajo del piso de revocación por un cambio de tipo
- **WHEN** el cliente de API hace cualquier request y recibe 401
- **THEN** la sesión se limpia y no se intenta ninguna renovación
- _Verificacion vitest:_ comparte propiedad con `test_api_client_clears_and_attempts_no_renewal_on_401`
  (`tests/unit/lib/api/client.test.ts:159`) — test EXISTENTE, sin cambios. Del lado del backend, el 401
  lo fija `test_put_admin_role_revokes_older_tokens_on_promote_and_on_demote` (`api-endpoints`)

#### Scenario: quitarse el rol a uno mismo limpia la sesión sin esperar otra request

- **GIVEN** un Admin que se quita el rol a sí mismo y el backend responde 200
- **WHEN** la mutación resuelve, con o sin el modal todavía montado
- **THEN** `authStore.clear()` se llama y `status` deja de ser `'authed'`
- _Verificacion vitest:_ comparte propiedad con
  `test_use_set_admin_role_self_demotion_clears_the_session_even_after_unmount` (`frontend-app-shell`)

### Requirement: login-contrato-visual-del-rebrand-solo-google

`app/(auth)/login/page.tsx` MUST renderizar una card de 611px de ancho sobre Surface, radio 20,
con el wordmark a 105×30, el título en `headline-lg` display, el subtítulo en `title-lg` display
regular color Outline, un divisor, el botón de Google y el pie
`Acceso restringido - solo personal Tekiio` (14 Medium, Outline) precedido por un ícono de candado.
El halo de fondo MUST ser un círculo centrado del rol Secondary al 50% de opacidad con desenfoque, y
MUST reemplazar al halo `bg-cta/10`; MUST expresarse con un token, no con el literal `#a8bebb`. El
botón MUST ocupar el ancho de la card, con fondo del rol Secondary, texto On Secondary 16 Medium,
radio 8 e ícono leading, y su texto MUST seguir saliendo de `auth.loginWith` (nombra a Google).
La página MUST NOT renderizar campos de email ni contraseña, ni "Mantener sesión", ni "¿Olvidaste
tu contraseña?". Los mensajes de error de acceso existentes MUST seguir renderizándose en la card.

#### Scenario: el login ofrece solo el ingreso con Google

- **GIVEN** la página de login sin sesión
- **WHEN** renderiza
- **THEN** existe un único botón de ingreso, cuyo nombre accesible contiene "Google"
- **AND** no existe ningún `input` de tipo `email` o `password`, ni los textos "Mantener sesión" u
  "¿Olvidaste tu contraseña?"
- _Verificación vitest:_ `test_login_renders_only_the_google_sign_in_button` — **a crear**

#### Scenario: el botón conserva el flujo OIDC existente

- **GIVEN** la página de login
- **WHEN** se activa el botón de Google
- **THEN** se invoca el mismo inicio de login OIDC que antes del rebrand, sin parámetros nuevos
- _Verificación vitest:_ `test_login_button_still_starts_the_oidc_flow` — **a crear** (o el test
  existente de `oidc-login-redirecta-al-idp`, si ya cubre el click)

#### Scenario: el botón usa el par Secondary y el halo no usa literales

- **GIVEN** `login/page.tsx`
- **WHEN** se inspeccionan las clases del botón y del halo
- **THEN** el botón lleva `bg-accent`/`text-accent-foreground` (rol Secondary), el halo usa el token
  Secondary con opacidad, y el archivo no contiene `bg-cta/10` ni `#a8bebb`
- _Verificación vitest:_ `test_login_button_and_glow_use_secondary_tokens` — **a crear**

#### Scenario: el pie de acceso restringido se renderiza verbatim

- **GIVEN** la página de login
- **WHEN** renderiza
- **THEN** aparece el texto exacto `Acceso restringido - solo personal Tekiio`
- _Verificación vitest:_ `test_login_footer_renders_restricted_access_copy` — **a crear**

#### Scenario: un error de acceso sigue visible con el nuevo layout

- **GIVEN** la página de login con un error `no_project_access` en la sesión
- **WHEN** renderiza
- **THEN** el mensaje `errorNoProjectAccess` aparece dentro de la card
- _Verificación vitest:_ `test_login_still_renders_access_error_inside_card` — **a crear**

---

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
- _Verificación vitest:_ `test_handoff_adopts_the_first_offer_matching_the_pending_nonce` (`tests/unit/lib/auth/sessionHandoff.test.ts`)

#### Scenario: ofertas ajenas, tardías o mal formadas se ignoran

- **GIVEN** un pedido pendiente
- **WHEN** llega una oferta con otro nonce, una después de adoptar, o cada forma inválida de la tabla
- **THEN** `setSession` no se llama por ninguna de ellas
- _Verificación vitest:_ `test_handoff_ignores_foreign_late_and_malformed_messages` (`sessionHandoff.test.ts`)

#### Scenario: la espera es exactamente de 400 ms y el timeout respeta el CAS

- **GIVEN** timers falsos y ninguna pestaña que responda
- **WHEN** transcurren 399 ms y luego 400 ms
- **THEN** a los 399 ms el estado sigue en `authenticating` y a los 400 ms es `anon`
- **AND** si el estado ya era `resolving` o `authed` al vencer, `clear()` no se llama
- _Verificación vitest:_ `test_handoff_times_out_at_400ms_and_clears_only_while_authenticating` (`sessionHandoff.test.ts`)

#### Scenario: una adopción que rechaza no deja la pestaña en authenticating

- **GIVEN** una oferta adoptada cuyo `setSession` rechaza mientras el estado sigue en `authenticating`
- **WHEN** se resuelve el rechazo
- **THEN** el estado es `anon`; y si otro camino ya lo había llevado a `authed`, `clear()` no se llama
- _Verificación vitest:_ `test_handoff_adoption_rejection_clears_only_while_authenticating` (`sessionHandoff.test.ts`)

#### Scenario: no pide en rutas excluidas, con token guardado ni sin BroadcastChannel

- **GIVEN** la ruta `/login`, `/logout` o `/auth/callback`; o un token en `sessionStorage`; o `createChannel` que devuelve `null`
- **WHEN** se llama `start`
- **THEN** no se envía ningún `session-request` y el estado no cambia
- **AND** cada `page.tsx` de `app/(auth)/` figura en `HANDOFF_EXCLUDED_PATHS`
- _Verificación vitest:_ `test_handoff_does_not_request_on_excluded_routes_stored_token_or_missing_channel` (`sessionHandoff.test.ts`)
- _Verificación vitest:_ `test_every_auth_group_page_is_in_handoff_excluded_paths` (`sessionHandoff.test.ts`, estructural)

#### Scenario: solo responde una pestaña authed con al menos 60 s de vida

- **GIVEN** una pestaña que recibe un `session-request`
- **WHEN** está `authed` con `exp` en +60 s exactos, en +59,999 s, o está `resolving`
- **THEN** responde solo en el primer caso, con una oferta de claves exactamente `{v,type,nonce,token}`
- _Verificación vitest:_ `test_handoff_responder_requires_authed_and_60s_margin_and_sends_only_the_access_token` (`sessionHandoff.test.ts`)

#### Scenario: el refresh de dev no es alcanzable y un 401 no avisa a otras pestañas

- **GIVEN** el árbol de `apps/frontend`
- **WHEN** se leen los imports de `sessionHandoff.ts`, `authStore.ts` y `lib/api/client.ts`
- **THEN** `sessionHandoff.ts` no importa `oidc`, y ni `authStore.ts` ni `client.ts` importan `sessionHandoff`
- _Verificación vitest:_ `test_session_handoff_import_boundaries` (`sessionHandoff.test.ts`, estructural)

#### Scenario: un logout recibido limpia sin reenviar

- **GIVEN** una pestaña `authed` y otra con un pedido pendiente
- **WHEN** llega `{v:1,type:"logout"}`
- **THEN** las dos llaman `clear()` y ninguna llama `postMessage` ni `logout()`
- **AND** una pestaña `resolving` que recibe el aviso termina `anon`, sin claims ni token, aunque `GET /me` responda después
- _Verificación vitest:_ `test_handoff_received_logout_clears_without_rebroadcast` (`sessionHandoff.test.ts`)
- _Verificación vitest:_ `test_a_resolving_tab_that_receives_logout_ends_anon_even_if_me_answers_late` (`sessionHandoff.test.ts`)
- _Verificación vitest:_ `test_set_session_cleared_while_me_is_pending_ends_anon` (`authStore.test.ts`)
- _Verificación vitest:_ `test_set_session_superseded_by_a_newer_token_is_not_overwritten_by_the_older_me` (`authStore.test.ts`)

#### Scenario: importar no arranca nada, y start/stop/start vuelve a pedir

- **GIVEN** el módulo importado sin llamar a `start`
- **WHEN** se observa `createChannel`, y luego se ejecuta `start → stop → start`
- **THEN** importar no construye canal; `stop` devuelve `authenticating → anon`; el segundo `start` envía un pedido nuevo
- _Verificación vitest:_ `test_handoff_has_no_import_side_effects_and_survives_strict_mode_restart` (`sessionHandoff.test.ts`)

## RETIRADO (registro histórico, NO normativo)

`google-idp-and-backend-session` retiró este requirement con un bloque
`## REMOVED Requirements` (`openspec/changes/archive/google-idp-and-backend-session/specs/frontend-auth/spec.md:144`),
pero **el retiro nunca se registró en esta spec principal**: el requirement desapareció del cuerpo y
el mapa de procedencia siguió diciendo "intacto". El registro se agrega acá el 2026-09-02, con el
mismo formato no normativo que usaba `openspec/specs/jwt-revocation/spec.md`, spec que se
borro el 2026-09-07 por quedarse sin un solo requirement.

**Es registro histórico NO normativo**: nada de lo que sigue es un requirement vigente.

### Retirado: `silent-renew-antes-del-vencimiento`

- **Reason:** el mecanismo no puede existir contra Google, y está MEDIDO, no inferido.
  `silentRenew` usaba `signinSilent({ prompt: 'none' })`, que oidc-client-ts implementa con un
  **iframe oculto**, y Google responde su authorize endpoint con `X-Frame-Options: DENY` (medido con
  `curl`). El transporte no existe, así que retirarlo borra código que sería muerto — no es una
  función que se decidió no soportar. Ver `apps/frontend/lib/auth/oidc.ts:10-14`.
- **Migration:** reemplazado por `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla`. Un 401
  limpia `authStore` y termina la sesión; `AuthGuard` observa `anon` y lleva a `/login`
  (`apps/frontend/lib/api/client.ts:8-9`). El timer proactivo que disparaba ~60 s antes del `exp`
  desapareció y NO se convirtió en un logout anticipado. La única renovación que sobrevive es
  `devRenew()`, que es **otra cosa**: auto-login de dev, con doble gate —
  `NEXT_PUBLIC_DEV_AUTOLOGIN === "true"` **y** un issuer con forma de realm de Keycloak
  (`_isDevAutoLogin()` compone los dos en `apps/frontend/lib/auth/oidc.ts:241-243`, y `devRenew()`
  lo consulta antes de cualquier request en `oidc.ts:325`; el sitio de reintento del 401 está en
  `apps/frontend/lib/api/client.ts:223`). Ver el requirement
  `dev-auto-login-gateado-al-perfil-local`. **Retirar `silentRenew` NO retiró `devRenew`**, y
  confundirlos sería leer este registro como si hubiera borrado el auto-login de dev.
- **Verificación de que el retiro está completo:** `silentRenew` tiene **cero ocurrencias como
  identificador** en `apps/frontend/` — los 8 hits que quedan son prosa en comentarios
  (`app/(auth)/login/page.tsx:23`, `app/providers.tsx:34`, `lib/api/client.ts:120`,
  `lib/auth/oidc.ts:10`, `tests/unit/lib/api/client.test.ts:6,23,468,478`). El test que dependía de
  él fue **reapuntado, no borrado**: `tests/unit/lib/api/client.test.ts:478` lo documenta.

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
| 3 | ~~`_Verificacion vitest:_ test_api_client_calls_clear_and_silent_renew_on_401`~~ → `test_api_client_clears_and_attempts_no_renewal_on_401` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:333`; reapuntado a `apps/frontend/tests/unit/lib/api/client.test.ts:159` | Ídem en su momento, pero **el test restaurado dejó de existir**: `silentRenew` se retiró en `google-idp-and-backend-session` y el test fue renombrado, no borrado. Restaurar una cita en 2026-08 y no revisarla contra el código es exactamente cómo una cita colgada sobrevive a un archivado. Reconciliado 2026-09-02. |
| 4 | `_Verificacion vitest:_ test_api_client_omits_bearer_when_no_token` | `.../bloque-6-frontend/specs/frontend-auth/spec.md:341` | Ídem. |
| 5 | Mitad positiva de la cláusula de frontera: *"— los componentes usan hooks de `lib/api/hooks.ts`"* | `.../bloque-6-frontend/specs/frontend-auth/spec.md:303-304` | El delta (`:23`) conservó solo la prohibición. Sin la mitad positiva, la spec dice qué **no** hacer pero no por dónde **sí** pasa un componente; la frontera arquitectónica deja de ser accionable. |

### Conservado del delta — NO revertido

- Los 2 párrafos normativos nuevos (límite de tiempo por request; el reintento interno consume el
  tiempo restante, no uno nuevo) y la nota `(Previously: …)`.
- Los 2 scenarios nuevos (`:62`, `:68`): tiempo agotado reportado como tal sin `status` HTTP
  sintético, y reintento que no reinicia el límite. **Sin test nombrado en el origen — no se
  inventa ninguno al archivar.** _(Actualizado 2026-09-02: los tests ya existen, así que la cita se
  agregó al reconciliar. No se inventó nada entonces ni ahora — se citó lo que se pudo verificar
  con un grep.)_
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

> **2. RETIRADA el 2026-09-08 — *"`Action.DELETE` en el frontend ya estaba previsto por la
> base"*.**
>
> Autorizaba a `sources-management` a apoyarse en `useCan("DELETE", projectId)`. Era la **única**
> mención de este barrido que apuntaba hacia AFUERA del archivo, y sus tres piezas están muertas:
> la firma de dos argumentos (hoy `useCan(permission: PermissionKey)` — `lib/auth/useCan.ts:133`),
> la clave `"DELETE"` (no es un `PermissionKey`), y el requirement destino, que ya se corrigió en
> el sentido contrario — `sources-management §delete-affordance-gated-by-delete-tier` lo registra como `(Previously: …)` y
> `components/organisms/SourcesPanel.tsx:40` usa `useIsAdminSubject`. También citaba
> `use-can-mapea-rol-a-permisos-espejando-el-backend`, requirement retirado con la tabla de tiers.
> Se deja esta lápida en vez de borrar a secas para no perder el porqué.

---

## Nota de reconciliacion design-vs-contrato-backend — heredada de `bloque-6-frontend`

> 1. **Claims.project_ids**: el backend define `project_ids: tuple[str, ...]` (Python tuple).
>    En el JWT serializado esto llega como un array JSON. El tipo TS DEBE ser `string[]`.
>    No hay conflicto funcional — solo el mapeo de tipo Python a TS.
>
> *(Puntos **2, 3 y 4** —`Claims.roles` como espejo del enum `Role`, el permiso `DELETE` en
> `useCan`, y "qa tiene WRITE"— **retirados el 2026-09-08**. No es una decisión nueva: es la
> ejecución del retiro que este mismo archivo ya declaraba y no había ejecutado (ver más arriba,
> *"Las notas de reconciliación 2, 3 y 4 del archivo original quedan **obsoletas** con este delta:
> las tres razonan sobre la tabla de tiers. Se retiran junto con el requirement que las sostenía"*).
> Su contenido queda registrado en el `(Previously: …)` de
> `§tipos-ts-espejan-contrato-backend-frozen` (`:772-777`), así que el porqué no se pierde. La numeración de los puntos
> restantes se conserva para no re-apuntar el punto 5.)*
>
> 5. **ValidateRequest/Response**: el contrato de `/validate/test-case` existe en el backend
>    frozen (`validate.py`). Esta spec no incluye un requirement especifico para ese endpoint
>    ya que el design §3 lo marca como "capability opcional dentro de chat". El tipo
>    `ValidateRequest/Response` DEBE incluirse en `types/api.ts` para completitud de contrato,
>    pero los hooks de TanStack Query para `/validate` son opcionales en el MVP de B6.2.
