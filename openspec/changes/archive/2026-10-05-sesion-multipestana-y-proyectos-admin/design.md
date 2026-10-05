# Design: sesion-multipestana-y-proyectos-admin

**Carril**: Grande (autenticación del frontend, autorización de una ruta y revocación de sesión;
sin migración). **Insumos**: `proposal.md` (Engram #3001, enmendado con D3) y `exploration.md`
(Engram #2999). Este documento resuelve D1, D2 y D3 del proposal. No los reabre.

> **Nota de tamaño**: el skill fija 800 palabras. Se excede a propósito, igual que los designs
> anteriores: `openspec/config.yaml` §rules.design exige ADRs con justificación, diagramas e impacto
> en multi-tenancy y RBAC. Desviación declarada.

---

## Enfoque técnico en una frase

Un módulo `lib/auth/sessionHandoff.ts`, arrancado desde `app/providers.tsx`, abre un
`BroadcastChannel`. Una pestaña que arranca sin token pide la sesión y espera 400 ms en
`authenticating`. Una pestaña `authed` le responde con su token, y la que pidió lo adopta con
`setSession`. `logout()` hace cuatro cosas: captura el token, **inicia** `DELETE /auth/session`
(que sube `tokens_valid_from` del propio usuario con `revocation_floor()`), limpia local y avisa a
las otras pestañas, sin esperar la respuesta. `POST /personal-projects` pasa a `require_scope()`
más un predicado local `is_admin or crear_proyectos`.

## Verificaciones y contradicciones contra el brief, el proposal y el árbol

| # | Afirmación | Veredicto |
|---|---|---|
| **V1** | Proposal: `lib/auth/authHandoff.ts`. Brief: `sessionHandoff.ts` | Se usa **`sessionHandoff.ts`**. El proposal se alineó |
| **V2** | Proposal, pregunta 3: "si el handoff falla, se conserva `/login?redirect=`" | **Falso.** El frontend no tiene ningún `redirect=` (grep: 0 resultados). `AuthGuard` hace `router.replace("/login")` (`AuthGuard.tsx:43`) y el callback aterriza en `/` (`oidc.ts:440`). Si el handoff falla, la URL pedida **se pierde, igual que hoy**. No se agrega (fuera de alcance). El delta lo dice. No se editó el proposal: el brief pidió "keep the rest" |
| **V3** | Brief: "no migration expected — VERIFY" | **Verificado, sin migración.** La columna existe (`20260824_0002:196`, `NOT NULL DEFAULT now()`). `mobeats_app` tiene `UPDATE` sobre `users` (`20260603_0001:158`) y ya la escribe en `PUT /users/{id}/admin` (`users.py:285-288`) |
| **V4** | Brief: ¿el piso al segundo mata también un re-login concurrente en el mismo segundo? | **Sí.** La guarda es `iat < int(tokens_valid_from.timestamp())` (`identity_adapter.py:666`), con `iat` entero (`int(time.time())`), y `revocation_floor()` = `floor(t)+1` (`admin_role_audit.py:55`). Muere todo token con `iat ≤ floor(t)`. **Lo que el brief no dice:** el **login** también compara el `iat` del ID token de Google contra el piso (`_resolve_existing`, `identity_adapter.py:425-447`). Un re-login que termina en el mismo segundo recibe 401 en `POST /auth/session`. Ver D3.c |
| **V5** | El repo dice que el logout "nunca" revoca en el servidor | Lo dicen cuatro textos, y D3 los invierte. Se enmiendan: ADR-038, `frontend-auth:468-483`, el docstring de `oidc.ts:497-518` y `docs/architecture/estado-actual.md:536,561`. El test `never calls fetch, regardless of outcome` (`oidc.test.ts:473-489`) se **reemplaza**, no se borra. El nuevo afirma la ruta nueva y que `/auth/logout` **nunca** se llama, que es el riesgo que el spec advertía |
| **V6** | Brief: "call revoke, then `clear()` + broadcast" | Esperar la respuesta antes de limpiar choca con "la limpieza local MUST ocurrir igual". Con una red colgada, el usuario quedaría logueado hasta el timeout. Se **inicia** la llamada antes de `clear()` (así captura el token) y no se la espera. Ver D3.b |
| **V7** | Exploración: `AuthGuard` no necesita cambios | **Confirmado, con una razón que hay que fijar.** El efecto del hijo (`AuthGuard`) corre **antes** que el del padre (`Providers`), así que ve `anon` primero. No redirige porque el redirect va diferido con `setTimeout(0)` y **relee** el estado al disparar (`AuthGuard.tsx:41-45`). Para entonces el handoff ya puso `authenticating`. Hay un test de integración que lo fija |
| **V8** | Proposal: `_PERSONAL_PROJECT_REASON` dice "an Admin can never hold crear_proyectos" | **La frase sigue siendo verdadera**: explica por qué `require_org` está mal. Pero se lee como "el Admin no crea". El texto es compartido por 7 rutas (`test_require_dependency.py:2141-2154`), así que se edita **una vez** y no se parte |
| **V9** | Riesgo no listado: el revoke por `apiClient` | En dev, un 401 en `apiClient` dispara `devRenew()` y **vuelve a loguear** (`client.ts:223`). El revoke va por `fetch` directo, igual que `exchangeCodeForSession` |
| **V10** | Riesgo no listado: el timer de renovación de dev | Una pestaña que recibe el aviso hace `clear()`, pero su `_devRenewTimer` (`oidc.ts:289-295`) sigue vivo y la re-loguearía en silencio. **Pasa solo en dev con Keycloak.** Se declara y no se arregla |
| **V11** | `/logout` abierto en una pestaña nueva | Esa pestaña no tiene token. Avisa a las otras, pero **no puede revocar**. Se declara |

---

## Decisiones arquitectónicas (ADR)

### D1 — Módulo `sessionHandoff`: inyectable, sin efectos al importarse, arrancado por `Providers`

| Opción | Decisión |
|---|---|
| Arrancar al importar, como la rehidratación ansiosa (`authStore.ts:424-426`) | **Rechazada.** Abriría un canal y pondría `authenticating` en cada archivo de vitest que importe el store |
| **`startSessionHandoff(deps)` desde un `useEffect([])` de `Providers`, que devuelve `stop()`** | **Elegida.** `Providers` monta una vez por carga completa (la navegación SPA no lo remonta), así que el pedido ocurre solo en la carga inicial |
| Lógica dentro de `authStore` | Rechazada: el store no conoce rutas ni canales, y no se cambia su interfaz |

- El canal sale de `deps.createChannel`. Por default devuelve `new BroadcastChannel(name)` o `null`
  si no existe. Con `null`, `start` no hace nada y la pestaña se comporta como hoy.
- Las transiciones usan `store.setState` y `store.getState().clear()`. **`AuthStore` no cambia de
  interfaz**, así que los `vi.mock` del store no se tocan.
- **Strict Mode** (Next no lo configura y el App Router lo activa en dev) hace
  `start → stop → start`. `stop()` cierra el canal y cancela el timer. Si quedó un pedido
  pendiente, devuelve el estado `authenticating → anon`. El segundo `start` vuelve a pedir. El
  `setTimeout(0)` de `AuthGuard` relee el estado y no redirige (V7).
- `authStore.ts` **no importa** `sessionHandoff`. Así, los 401 y las fallas de `setSession` no
  pueden avisar a otras pestañas. Hay un test estructural que lo fija.

### D2 — Protocolo: mensajes, nonce, espera, CAS, rutas y quién responde

| Aspecto | Decisión | Por qué |
|---|---|---|
| Mensajes | `{v:1,type:"session-request",nonce}`, `{v:1,type:"session-offer",nonce,token}`, `{v:1,type:"logout"}` | `v` permite cambiar la forma sin que un bundle viejo malinterprete |
| Validación | `parseSessionMessage(unknown)`. Exige objeto, `v===1` y un `type` conocido. El nonce cumple `/^[A-Za-z0-9-]{16,64}$/`. El token es un string de 3 segmentos base64url, ≤ 8192 caracteres. Cualquier otra cosa se **ignora en silencio** | El canal es de mismo origen, pero un bundle de otra versión también habla por él |
| Nonce | `crypto.randomUUID()`. Si no existe, 16 bytes de `getRandomValues` en hex | **Sirve para correlacionar, no como control de seguridad.** Un script del mismo origen ya lee `sessionStorage`. Lo que evita es adoptar una oferta tardía o ajena |
| Espera | **`HANDOFF_WAIT_MS = 400`**, constante e inyectable | Una pestaña viva responde en milisegundos: los mensajes no se frenan como los timers. Una pestaña congelada no responde con ninguna espera. 400 ms cubren una tarea larga de ~350 ms en quien responde. El costo lo paga una sola vez cada carga anónima en frío. **Es una hipótesis**: el e2e de dos páginas mide la latencia real |
| Adopción | Gana la primera oferta con el nonce pendiente. Se anula el pendiente, se cancela el timer y se llama `setSession(token)`, que revalida `exp` y llama a `GET /me` | Las ofertas que llegan después ya no matchean y se ignoran |
| CAS | `start` pide solo si **no hay token en `sessionStorage`** y el estado es `anon`, y en ese caso pone `authenticating`. Al vencer la espera hace `clear()` **solo si** el estado sigue en `authenticating` | Si otro camino ya autenticó (`setSession` por e2e, callback), el timeout no lo pisa |
| Rutas que **no** piden | Las de `app/(auth)/`: `/login`, `/logout`, `/auth/callback`, en la constante `HANDOFF_EXCLUDED_PATHS` | `/auth/callback` crea una sesión nueva desde un `code`, y adoptar otra competiría con ella. `/logout` existe para terminar la sesión. `/login` es donde se inicia un login explícito, y ahí el dev auto-login (`login/page.tsx:63-78`) correría contra el handoff. Además, a `/login` se llega después de que el handoff ya falló. Hay un test estructural que enumera `app/(auth)/**/page.tsx` y exige que cada ruta esté en la lista |
| Quién responde | Solo `status === "authed"`, con `accessToken` y `exp*1000 - now ≥ OFFER_MIN_REMAINING_MS = 60_000` | Un token con menos de 60 s se adoptaría para recibir un 401 enseguida. Es el mismo margen que la renovación de dev (`oidc.ts:291`) |
| Lo que viaja | **Solo** el access token | `sessionHandoff.ts` **no importa `oidc.ts`**, así que el refresh de dev no le es alcanzable. Lo fijan un test estructural y otro sobre las claves exactas de la oferta |
| Logout recibido | Si el estado no es `anon`: anula el pendiente, cancela el timer y llama `clear()`. **Nunca** vuelve a avisar ni llama a `logout()` | Así no hay bucle ni un segundo revoke |

### D3 — El logout revoca en el servidor

**D3.a — Contrato de la ruta**

| Opción | Decisión |
|---|---|
| **`DELETE /auth/session`** | **Elegida.** Es simétrica con `POST /auth/session`, vive en el mismo router y no revive un nombre retirado |
| `POST /auth/logout` | Rechazada. Es el nombre de la blacklist de `jti`, retirada (ADR-038), y el spec y los tests afirman que **nunca** se llama |
| `POST /auth/session/revoke` | Rechazada. Es un verbo en la URL, sin precedente en el repo |

| Aspecto | Contrato |
|---|---|
| Auth | `Depends(get_current_claims)`. Un token vencido, revocado o ausente recibe **401** de la dependencia y el handler no corre. Entra en `_NO_AUTHORIZATION_DECISION` con un motivo que cita los tests: "actúa solo sobre la fila del propio llamante, como `GET /me`" |
| Escritura | `UPDATE users SET tokens_valid_from = GREATEST(tokens_valid_from, :floor) WHERE id = :sub`, con `set_tenant_guc(conn, claims)` y `:floor = revocation_floor()`. `GREATEST` evita que un pod con el reloj atrasado **baje** un piso que subió otro |
| 204 | Sin cuerpo. También con `rowcount = 0`, pero entonces sin log |
| Idempotencia | Desde el cliente, sí: el segundo `DELETE` con el mismo token recibe 401, que el cliente trata igual. No hay 403, 404, 409 ni 422: la ruta no tiene cuerpo ni parámetros |
| Auditoría | Una línea en `mobeats_kb.audit` **después del commit**: `session_revoked: org_id=%s user_id=%s via=logout`. Solo ids, nivel `INFO`, misma convención que `log_admin_role_change` |
| Límite de tasa | No hay rate limiting HTTP en el backend (grep). No se agrega: la ruta solo puede dañar la sesión del propio llamante |
| Docstring | Se reescribe el de `auth.py` ("the ONLY endpoint…", "No authentication dependency"): pasan a ser dos rutas, y solo `POST` va sin autenticación |

**D3.b — Orden en el cliente (`oidc.ts::logout`)**

```ts
export async function logout(): Promise<void> {
  const token = authStore.getState().accessToken;              // 1. ANTES de clear()
  const revocation = token ? revokeServerSession(token) : Promise.resolve(); // 2. inicia, no espera
  authStore.getState().clear();                                  // 3. siempre
  broadcastLogout();                                             // 4. siempre (sin handoff activo, canal descartable)
  if (!_isLocalKeycloakProfile()) return;                        // 5. el revoke termina solo
  await revocation;                                              // 6. acotado; sigue una navegación completa
  /* signoutRedirect como hoy */
}
```

- `revokeServerSession` usa `fetch` directo (V9), `DELETE ${API}/auth/session` con `Bearer`,
  `keepalive: true` y un `AbortController` de `REVOKE_REQUEST_TIMEOUT_MS = 5_000`. **Nunca
  rechaza.** Si responde 401, no dice nada (la sesión ya no valía). Ante un error de red, un
  timeout o un 5xx, deja `console.warn("[auth] server-side revocation failed; local session cleared", …)`.
- **No se muestra nada en la UI.** El usuario ya está en `/login` y no tiene nada que hacer. La
  ventana que queda abierta es la de hoy.
- `keepalive` es una ayuda, **no algo de lo que dependa la corrección**. En el menú y en `/logout`
  la página sigue viva (la navegación es SPA). En Keycloak se espera el revoke (paso 6).
- **Async con el componente desmontado.** El `fetch` es de módulo y no depende de
  `UserMenuClient` (que se desmonta cuando `AuthGuard` redirige) ni de `LogoutPage`. Cuando
  resuelve no hay ningún `setState`. Como `logout()` no espera el revoke fuera de Keycloak, el
  `router.replace("/login")` de `LogoutPage` (`logout/page.tsx:26-27`) corre tan rápido como hoy.

**D3.c — El piso y el mismo segundo.** Se reusa `revocation_floor()` tal cual: es una sola
implementación, el reloj de la app y el segundo siguiente. Consecuencias que se fijan con un test
de reloj congelado:

- Muere todo token con `iat ≤ floor(t)`, incluido uno que se emitió en el mismo segundo en otro
  dispositivo.
- Un login que termina en ese mismo segundo recibe 401, porque el `iat` del ID token de Google se
  compara contra el piso (V4). Pasar por Google tarda más de 1 s, y si pasara, reintentar
  funciona.
- Se descartó `floor(t)`: dejaría vivo un token emitido antes del logout dentro del mismo segundo,
  y tendría dos definiciones de piso.

### D4 — Un token entregado que ya estaba revocado: sin manejo nuevo

`setSession` falla con `me_request_failed`, limpia y `AuthGuard` manda a un `/login` sin mensaje.
El handoff deja `console.warn("[auth] session handoff refused:", reason)`. **No se agrega mensaje
en la UI:** lo que ve el usuario es exactamente lo que hoy ve al abrir una pestaña nueva, así que
no pierde nada. Con D3, este caso queda reducido a una pestaña que estuvo congelada durante un
logout y respondió antes de hacer su propio request.

### D5 — D2 backend: predicado local, mismo molde que `_can_view_usage`

```python
def _can_create_personal_project(profile: AccessProfile) -> bool:
    """``crear_proyectos`` OR Admin. THIS DOES NOT GENERALIZE (see _can_view_usage)."""
    return profile.is_admin or is_permission_granted(
        permission="crear_proyectos", platform_permissions=profile.platform_permissions,
        admin_permissions=profile.admin_permissions, is_admin=profile.is_admin)
```

- `create_personal_project` pasa a `Depends(require_scope())`. En la **primera línea**, antes de
  abrir la sesión, hace `if not _can_create_personal_project(authorized.profile): raise ForbiddenError("Forbidden")`.
  Es el mismo 403 en Problem Details que ya devolvía la factory.
- Se actualizan el docstring del módulo (`personal_projects.py:33-58`), el del handler (`:233-237`)
  y el de los tests (`test_personal_projects_endpoints.py:32-47`). La eliminación de cuatro vías
  agrega una quinta: "`require_scope("crear_proyectos")` mata al Admin, y lo atrapa el control
  positivo del Admin". `_PERSONAL_PROJECT_REASON` se edita una sola vez (V8).

### D6 — D2 frontend: una función pura y el copy según `canCreate`

- Archivo nuevo, `lib/auth/canCreatePersonalProject.ts`, con
  `canCreatePersonalProject(claims) = canDo("crear_proyectos", claims) || isAdminSubject(claims)` y
  el hook `useCanCreatePersonalProject()`. Va en archivo aparte, y no en `useCan.ts`, por dos
  razones. `test_frontend_has_no_local_permission_table` audita el AST de ese archivo. Y la
  excepción tiene que poder grepearse como local, igual que `_can_view_usage`.
- `PersonalProjectsPanel` y `ConversationProjectPickerFlow` usan el hook. `ConversationProjectPickerMenu`
  sigue siendo puro y recibe una prop `canCreate: boolean` **requerida**: si alguien se la olvida
  en un call site, el typecheck falla.

| Lugar | `canCreate` | Sin `canCreate` |
|---|---|---|
| `PersonalProjectsPanel.tsx:194` | (sin cambio) "Todavía no tenés proyectos. Creá uno para agrupar tus conversaciones." | "Todavía no tenés proyectos." |
| `ConversationProjectPickerMenu.tsx:73` | (sin cambio) "Todavía no tenés proyectos. Creá uno desde la pantalla de Proyectos para poder agrupar esta conversación." | "Todavía no tenés proyectos para agrupar esta conversación." |

### D7 — Despliegue: un PR, todas las ventanas fallan cerrado

| Ventana | Qué pasa |
|---|---|
| Frontend nuevo, backend viejo | El `DELETE` recibe 405, queda un `console.warn` y el logout local y el aviso funcionan |
| Frontend viejo, backend nuevo | Nadie llama a la ruta. Se comporta como hoy |
| Pestañas con bundles distintos | Un bundle viejo no habla por el canal. Esa pestaña se comporta como hoy |

---

## Flujo de datos

```
Pestaña B (sin token, /chat/123)          Pestaña A (authed)
 Providers.useEffect → start()
  status anon → authenticating
  post {session-request, n} ───────────▶ ¿authed y exp−now ≥ 60 s?
                                    ◀──── post {session-offer, n, token}
  nonce == pendiente → setSession(token)
   → resolving → GET /me → authed | clear → /login
  (400 ms sin oferta → CAS: clear() solo si authenticating → /login)

logout() en A: token=capturar → DELETE /auth/session (sin await)
               → clear() → post {logout} ─▶ B: clear() (sin re-aviso)
backend: get_current_claims → UPDATE users SET tokens_valid_from=GREATEST(…, floor(t)+1)
         WHERE id=sub (GUC) → COMMIT → log session_revoked → 204
```

## Multi-tenancy y RBAC (obligatorio por `config.yaml` §rules.design)

| Aspecto | Cómo lo cumple |
|---|---|
| RLS (D3) | Escribe como `mobeats_app` bajo `set_tenant_guc`, y `WHERE id = claims.sub` toca solo la fila propia. Un test con dos usuarios de la misma org y uno de otra org lo fija |
| RBAC (D2) | No hay clave nueva. `is_permission_granted`, `canDo` y "el Admin no tiene permisos de plataforma" no cambian. La excepción es local y grepeable en las dos capas |
| Escalada | D2 solo agrega un 201 para el sujeto Admin en una ruta cuya frontera es RLS por `owner_user_id`. D3 solo puede revocar al propio llamante |
| Token en el cliente | Memoria más `sessionStorage` por pestaña. **Nunca `localStorage`.** `BroadcastChannel` no persiste nada |

## Cambios de archivos

| Archivo | Acción | Decisión |
|---|---|---|
| `apps/frontend/lib/auth/sessionHandoff.ts` | Crear | D1, D2 |
| `apps/frontend/app/providers.tsx` | Modificar | `useEffect` que llama a `start` y devuelve `stop`; docstring — D1 |
| `apps/frontend/lib/auth/oidc.ts` | Modificar | `logout()` en el orden de D3.b, `revokeServerSession`, docstring `:493-518` — D3 |
| `apps/frontend/lib/auth/canCreatePersonalProject.ts` | Crear | D6 |
| `apps/frontend/components/organisms/PersonalProjectsPanel.tsx`, `molecules/ConversationProjectPickerFlow.tsx`, `molecules/ConversationProjectPickerMenu.tsx` | Modificar | Hook, prop `canCreate`, copy y docstrings `:9-21` — D6 |
| `apps/backend/src/mobeats_kb/api/routers/auth.py` | Modificar | `DELETE /auth/session`, log y docstring — D3.a |
| `apps/backend/src/mobeats_kb/api/routers/personal_projects.py` | Modificar | D5 |
| `apps/backend/tests/unit/test_require_dependency.py` | Modificar | Entrada `("DELETE","/auth/session")`; `_PERSONAL_PROJECT_REASON` — D3.a, V8 |
| `apps/backend/tests/integration/test_auth_session_revocation.py` | Crear | D3 |
| `apps/backend/tests/integration/test_personal_projects_endpoints.py` | Modificar | Claims de Admin, control positivo y docstring — D5 |
| `apps/frontend/tests/unit/lib/auth/sessionHandoff.test.ts`, `canCreatePersonalProject.test.ts` | Crear | — |
| `apps/frontend/tests/unit/lib/auth/oidc.test.ts` | Modificar | Reemplaza `:464-489` (V5) y agrega el orden — D3.b |
| `apps/frontend/tests/unit/` de Panel, Picker y `providers` | Modificar | — |
| `apps/frontend/tests/e2e/session-handoff.spec.ts` | Crear | Dos páginas en un contexto |
| `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md`, `docs/architecture/estado-actual.md` | Modificar | Addendum D3 (V5) |

## Estrategia de testing: qué mata qué mutante

| Capa | Qué verifica | Mutante que muere |
|---|---|---|
| Integ. (D3) | `DELETE` → 204. Con el reloj congelado en `1_800_000_000.4`, `resolve_by_user_id(iat=…000)` falla y `iat=…001` pasa. Un `iat` viejo también falla | Quitar el `UPDATE`; usar `floor(t)`; usar `now()` de Postgres |
| Integ. (D3) | Otro usuario de la misma org y uno de otra org conservan su piso | **`WHERE id = :sub` quitado o cambiado** (seguridad) |
| Integ. (D3) | Un piso sembrado en el futuro no baja | Quitar `GREATEST` |
| Integ. (D3) | Sin bearer → 401 y la fila no cambia | Ruta sin `get_current_claims` |
| Integ. (D3) | Logger raíz real con `capsys` (nunca `caplog`): una línea en el 204 y ninguna con `rowcount 0` | `.info`→`.debug`; loguear antes del commit |
| Unit (D3) | La ruta figura en `_NO_AUTHORIZATION_DECISION` | Lo fija el guardián que ya existe |
| Integ. (D2) | Admin (`is_admin=True`, sin claves de plataforma) → 201. Miembro con la clave → 201. Miembro sin la clave → 403 y no se crea nada | **`or`→`and`; quitar la rama del Admin; quitar la rama del permiso; volver a `require_scope("crear_proyectos")`; borrar el chequeo** |
| Unit ts (D3) | Una sola llamada `DELETE …/auth/session` con el Bearer **del token previo a `clear()`** y `keepalive`. Nunca `/auth/logout`. Si `fetch` rechaza, igual hay `clear` y aviso. Si `fetch` nunca resuelve, `logout()` (Google) resuelve igual. Sin token: no hay `fetch` pero hay aviso. En Keycloak, el revoke va antes de `signoutRedirect`, que se llama aunque el revoke falle | **Capturar el token después de `clear`; `await` fuera de Keycloak; quitar el aviso; propagar el error** |
| Unit ts (D1) | Con un bus falso y timers falsos: adopta con el nonce correcto. Ignora nonce ajeno, oferta tardía y cada forma inválida (tabla). A los 399 ms sigue en `authenticating` y a los 400 pasa a `anon`. El CAS no limpia si el estado ya es `resolving`/`authed`. Rutas excluidas. Token guardado → no pide. Sin `BroadcastChannel` → no hace nada. Quien responde: `authed` con exp exactamente en +60 s responde y en +59,999 no; `resolving` no responde. La oferta tiene exactamente `{v,type,nonce,token}`. Logout recibido → `clear`, sin `postMessage`. `start/stop/start`. Importar el módulo no construye ningún canal | **Quitar el chequeo de nonce; timeout con `clear` incondicional; invertir el margen; quitar una ruta excluida; aceptar sin `parse`; reenviar el logout** |
| Unit ts (estructural) | `sessionHandoff.ts` no importa `oidc`. `authStore.ts` y `client.ts` no importan `sessionHandoff`. Cada página de `app/(auth)` está en `HANDOFF_EXCLUDED_PATHS` | Que el refresh de dev llegue al canal; que un 401 avise a las otras pestañas |
| Unit ts (integración) | `Providers` + `AuthGuard` sin token y con un canal falso: no hay `router.replace` antes de 400 ms y sí después | Iniciar el handoff después del redirect (V7) |
| Unit ts (D2) | `canCreatePersonalProject` con Miembro con y sin la clave, Admin y `null`. El Panel con Admin muestra "Nuevo proyecto". El copy de los dos lugares según `canCreate` | `||`→`&&`; usar `useCan` solo |
| E2E | Página A logueada (`page.addInitScript`, que es por página) y página B en el mismo contexto en `/chat` → entra sin `/login`. `localStorage` vacío en las dos. Logout en A → B va a `/login`. Un contexto nuevo → `/login`, el escenario existente con el GIVEN ampliado | — |
| Guards transversales | `token-ledger`, `text-field`, contraste, `no-light-mode`, `no-viewport-height-in-app-shell-pages` | Van **siempre** en el set dirigido |

**Mutación obligatoria, al final y contra el código que se embarca:** los mutantes en **negrita**
de arriba. Son las fronteras de seguridad de D2, D3 (backend y cliente) y el handoff. Para cada
uno: backup tomado de nuevo antes de cada ronda y verificado por hash, revertir con `cp`, y
distinguir exit 1 de exit 2. **Docker es obligatorio** para los dos archivos de integración
(testcontainers, `KB_REQUIRE_INTEGRATION=1`, como `mobeats_app`).

## Threat matrix

**N/A**: no hay shell, subprocesos, automatización de VCS/PR ni clasificación de ejecutables. Las
fronteras de autorización y de sesión se tratan en "Multi-tenancy y RBAC" y en la tabla de tests.

## Migración, despliegue y rollback

Sin migración (V3). Un solo PR (D7). **Rollback**: revertir el commit. Un piso ya subido no se
revierte: solo obliga a volver a loguearse. Los proyectos que crearon Admins siguen siendo válidos.

## Las tres preguntas que el repo exige, para D3

1. **¿Qué pierde el usuario que hoy tiene?** Las sesiones abiertas en **otros dispositivos y
   navegadores** (pérdida aceptada). Si en algún lado termina un login dentro del mismo segundo del
   logout, ese login recibe 401 y hay que reintentar. No pierde datos, conversaciones ni proyectos.
2. **¿Qué pasa si la operación async resuelve con el componente ya desmontado?** No tiene a quién
   afectar. El revoke es un `fetch` de módulo que se inicia antes de `clear()`, no tiene
   continuación con estado y solo puede dejar un `console.warn`. No depende de `UserMenuClient` ni
   de `LogoutPage`. Fuera de Keycloak no se espera, así que el `router.replace` de `LogoutPage`
   corre como hoy.
3. **¿Qué controles navegan a la URL que este cambio congela?** D3 no cambia ninguna URL. Entra
   por dos lugares, "Cerrar sesión" (`UserMenuClient.tsx:351`) y `/logout`, y los dos pasan por
   `logout()`. En otro dispositivo, una pestaña abierta o un marcador reciben 401 en el request
   siguiente y caen en `/login`. Eso falla cerrado, y la URL pedida se pierde (V2). `/auth/logout`
   sigue sin registrarse.

## Lo que `sdd-spec` necesita escribir

| Capability | Requirement | Qué |
|---|---|---|
| `frontend-auth` | MODIFIED `logout-limpia-token-y-revoca-sesion` | D3.b. Reemplaza "MUST NOT llamar a ningún endpoint" y el escenario `:509-519` |
| `frontend-auth` | MODIFIED `token-en-memoria-nunca-localStorage`, `auth-guard-redirige-no-autenticados` | El handoff no persiste nada. `authenticating` y la espera de 400 ms |
| `frontend-auth` | ADDED handoff entre pestañas | D1 y D2 completos, incluidas las rutas excluidas y D4 |
| `backend-session-tokens` | ADDED `DELETE /auth/session` | D3.a y D3.c |
| `frontend-e2e` | MODIFIED `ruta-protegida-redirige-a-login-sin-token` | GIVEN "sin otra pestaña abierta", y que la redirección es a un `/login` sin `redirect` |
| `personal-projects` | MODIFIED `crear-proyecto-nace-personal-y-esta-gateado-por-permiso` | D5, D6 y el copy neutro |

## Riesgos

- **El reloj de Google contra el de la app (V4):** si el de Google atrasa más de lo que tarda el
  re-login, el login recibe 401. No se observó y falla cerrado.
- **V10 y V11**, declarados. Se agregan si alguien los pide.
- **Los 400 ms son una hipótesis.** El e2e de dos páginas da la primera medición.
- **El CAS depende del `setTimeout(0)` de `AuthGuard` (V7).** Si alguien lo saca, el test de
  integración `Providers` + `AuthGuard` da rojo.

## Preguntas abiertas

- Ninguna bloqueante.
