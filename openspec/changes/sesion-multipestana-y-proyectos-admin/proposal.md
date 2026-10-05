# Proposal: sesion-multipestana-y-proyectos-admin

> Carril **Grande**: toca autenticación del frontend (dónde vive y cómo se propaga el token),
> autorización de una ruta (`POST /personal-projects`) y agrega una revocación server-side en el
> logout (D3). Sin migración: `users.tokens_valid_from` ya existe y `mobeats_app` ya la escribe
> (`users.py:285-288`). Ciclo completo + 4R.
> Exploración: `exploration.md` (espejo de Engram #2999).
>
> **Trazabilidad al PRD** (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`):
>
> | Parte | Sección | Cobertura |
> |---|---|---|
> | D1 — sesión entre pestañas | — | **No cubierta.** Decisión del usuario |
> | D2 — el Admin crea proyectos personales | UC-P1 (`:113-117`), actor "Miembro de área… con «Crear proyectos»" | **DESVÍO DELIBERADO.** El PRD limita UC-P1 a Miembros; el usuario lo extiende al Admin (2026-10-05) |
> | D3 — el logout revoca en el servidor | — | **No cubierta.** Decisión del usuario (2026-10-05). Contradice la frase de ADR-038 "nunca algo que el botón de logout dispare"; se enmienda |

## Intent

1. Abrir una pestaña nueva obliga a loguearse otra vez: el token vive en `sessionStorage`, que es
   por pestaña (R6 prohíbe `localStorage`).
2. El Admin no puede crear proyectos personales: `is_permission_granted` niega toda clave de
   plataforma al Admin, y `POST /personal-projects` exige `crear_proyectos`. Las otras 6 rutas ya
   lo dejan pasar.
3. El logout no revoca nada en el servidor (`frontend-auth:473-483`). Con el handoff de D1, una
   pestaña congelada que no recibe el aviso de logout conserva un token válido (TTL 8 h) y puede
   volver a entregarlo a una pestaña nueva.

**Decisiones del usuario (cerradas, 2026-10-05):** D1 por `BroadcastChannel`; D2 opción (a),
excepción local a la ruta, incondicional; D3 el logout explícito revoca en el servidor subiendo
`tokens_valid_from` del usuario, el mismo mecanismo de la autodegradación del Admin.

## Scope

### In Scope

- **D1.** Una pestaña sin token pide la sesión con un nonce y espera un tiempo acotado (~400 ms;
  `design` fija el valor) en `authenticating`. Adopta la primera respuesta válida vía `setSession`
  (revalida `exp` y llama a `GET /me`: un token falso o vencido cierra en falso). Si no llega
  ninguna, va a `/login` como hoy.
- Solo responde una pestaña `authed` con `exp` futuro (con margen). **Nunca** viaja el refresh
  token de dev.
- Un `logout()` explícito se difunde y cierra **todas** las pestañas. El 401 y las fallas de
  `setSession` quedan **locales**.
- El token sigue en memoria + `sessionStorage` por pestaña. **MUST NOT** `localStorage`.
- **D2.** `POST /personal-projects`: `require_scope()` + `profile.is_admin or
  is_permission_granted("crear_proyectos")` (precedente `_can_view_usage`,
  `conversations.py:355-381`). En el frontend, `canCreate = useCan("crear_proyectos") || isAdminSubject`.
- El copy de estado vacío (`PersonalProjectsPanel.tsx:194`, `ConversationProjectPickerMenu.tsx:73`)
  invita a crear solo con `canCreate`. Si no, va un copy neutro.
- **D3.** El `logout()` explícito llama a una ruta autenticada nueva que sube
  `users.tokens_valid_from` del propio usuario al piso de revocación (`revocation_floor()`,
  `admin_role_audit.py:42`). Limpieza local y aviso a las otras pestañas ocurren **siempre**,
  aunque la llamada falle. El 401 y las fallas de `setSession` siguen sin revocar ni avisar.
  **Pérdida aceptada:** el logout cierra también las sesiones del usuario en otros dispositivos y
  navegadores.

### Out of Scope

Cookie HttpOnly o sesión en el backend · `localStorage` · toggle del Admin en UC-R2b ·
cambiar `is_permission_granted`, `canDo` o la regla rbac "el Admin no tiene permisos de
plataforma" · sobrevivir al cierre de todas las pestañas.

## Las tres preguntas del repo

1. **¿Qué pierde el usuario?** Dos cuentas distintas ya no conviven en dos pestañas. El logout
   cierra todas, y con D3 también las sesiones en otros dispositivos. Una carga en frío anónima
   espera el tope antes de `/login`. D2 no le quita nada a nadie.
2. **¿Async con el componente desmontado?** El handoff es de módulo, no de componente. El riesgo es
   el **timeout** que limpia después de que un callback o login ya autenticó. Por eso se limpia
   con un CAS (solo si el estado sigue en `authenticating`) y se ignoran las respuestas tardías.
   El canal se cierra explícitamente.
3. **¿Controles que navegan a una URL congelada?** Abrir en pestaña nueva, el clic medio en el
   menú y el pegado de URL son justamente el caso objetivo. Si el handoff falla, la URL pedida
   **se pierde, igual que hoy**: no existe `redirect=` (`AuthGuard.tsx:43` va a `/login` y el
   callback aterriza en `/`); conservarla queda fuera de alcance (design V2). En D2, el picker manda a "la pantalla de Proyectos", que no tiene botón sin
   `canCreate`, y por eso cambia ese copy.

## Capabilities

### New Capabilities
- Ninguna (el requirement de handoff se agrega a `frontend-auth`).

### Modified Capabilities
- `frontend-auth`: MODIFIED `token-en-memoria-nunca-localStorage`, `auth-guard-redirige-no-autenticados`
  y `logout-limpia-token-y-revoca-sesion`. ADDED: handoff entre pestañas.
- `frontend-e2e`: MODIFIED `ruta-protegida-redirige-a-login-sin-token` (el GIVEN agrega "sin otra
  pestaña abierta").
- `personal-projects`: MODIFIED `crear-proyecto-nace-personal-y-esta-gateado-por-permiso`.
- `backend-session-tokens`: ADDED la ruta de revocación del logout (D3). `frontend-auth`
  `logout-limpia-token-y-revoca-sesion` cambia de "MUST NOT llamar a ningún endpoint de
  revocación" a "MUST llamarlo".
- Releer, probablemente sin cambio: `level-access-grants` (gating en dos capas, `:325-345`),
  `rbac-authorization`.

## Approach

D1: un módulo `lib/auth/sessionHandoff` **inyectable y arrancado explícitamente** desde `providers`,
no por efecto de import, con validación de forma del mensaje. D2: un predicado local a la ruta y
un test positivo del Admin. La entrada de `POST` sigue en `_REQUIRE_SCOPE_WITHOUT_A_DECLARED_SCOPE`.
D3: una ruta de revocación en `api/routers/auth.py` que reutiliza `revocation_floor()`; `design`
fija método, ruta y orden en el cliente.

## Affected Areas

| Área | Impacto |
|---|---|
| `apps/frontend/lib/auth/sessionHandoff.ts` | New |
| `apps/backend/src/mobeats_kb/api/routers/auth.py`, `tests/unit/test_require_dependency.py` (`_NO_AUTHORIZATION_DECISION`) | Modified (D3) |
| `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md` | Modified (addendum D3) |
| `apps/frontend/stores/authStore.ts`, `lib/auth/oidc.ts` (logout), `app/providers.tsx` | Modified |
| `apps/frontend/components/organisms/PersonalProjectsPanel.tsx`, `molecules/ConversationProjectPickerMenu.tsx` | Modified |
| `apps/backend/src/mobeats_kb/api/routers/personal_projects.py` | Modified (gate + docstring `:40-55`) |
| `apps/backend/tests/unit/test_require_dependency.py:2129-2140` | Modified (el motivo dice "an Admin can never hold crear_proyectos") |
| `apps/backend/tests/integration/test_personal_projects_endpoints.py` | Modified (docstring `:40-42` + test del Admin) |

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| El handoff de módulo se dispara en cada archivo de vitest/jsdom | Alta | Arranque explícito e inyectable |
| Token revocado entregado: cierra en falso vía `/me`, pero se ve un `/login` pelado | Media | Aceptado; `design` decide si muestra un mensaje |
| Las pestañas congeladas en segundo plano no responden | Media | Cae a login, como hoy |
| D3 cierra las sesiones del usuario en otros dispositivos | Alta (es el efecto) | Aceptado por el usuario; se dice en el delta de logout |
| La llamada de revocación falla (red): el token sigue vivo en una pestaña congelada o en otro dispositivo | Baja | Limpieza local y aviso igual; se registra en consola. Queda la ventana que hoy existe siempre |
| Un login que termina en el mismo segundo que el logout recibe 401 (el piso es el segundo siguiente) | Baja | Falla cerrado; reintentar funciona. `design` lo fija con un test de reloj congelado |
| Carrera con el dev auto-login de `/login` y con `/callback` | Media | CAS sobre el estado; `design` define en qué rutas se pide el handoff |
| La excepción del Admin se generaliza por copia | Baja | Predicado local, con mutación sobre el `or` |

## Rollback Plan

Revertir el commit. No hay migración ni datos nuevos. Los proyectos que crearon Admins quedan
válidos bajo RLS y siguen accesibles por las otras 6 rutas. Un piso de revocación ya subido no se
revierte: solo obliga a volver a loguearse.

## Success Criteria

- [ ] Una pestaña nueva con otra `authed` abierta entra sin login, y sin ninguna se ve `/login`
      como hoy.
- [ ] Ningún token en `localStorage`. El refresh de dev nunca viaja por el canal.
- [ ] El logout cierra todas las pestañas, y un 401 cierra solo la propia.
- [ ] Un Admin crea un proyecto (201), un Miembro sin la clave recibe 403, y la mutación del `or`
      da rojo.
- [ ] El copy de estado vacío es neutro sin `canCreate`.
- [ ] Después del logout, el token que tenía la pestaña recibe 401 en cualquier pestaña o
      dispositivo. Si la llamada de revocación falla, la pestaña igual queda deslogueada y las
      otras igual reciben el aviso.

## Proposal question round

Decisiones de producto cerradas por el usuario (D1, D2 y las pérdidas aceptadas). No quedan
preguntas de producto. El valor del tope y las rutas que piden el handoff son de `design`.
