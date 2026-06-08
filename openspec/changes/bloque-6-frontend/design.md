# Design — Bloque 6: Frontend (Next.js 14 + chat sobre /query)

> AUTORITATIVO. El proposal define el "qué" y el "porqué"; este design define el "cómo".
> Las specs (auth, chat-query, sources-management, e2e) derivan de aquí. Ante conflicto, gana el design.

---

## 0. Frontera arquitectónica del frontend (la restricción que ordena todo)

El frontend NO tiene la frontera hexagonal del backend, pero SÍ una separación de responsabilidades estricta (atomic design + capas). Regla rectora:

- **`app/`** (App Router) = routing + server/client components de página. NO contiene lógica de negocio ni llamadas HTTP directas.
- **`components/`** (atomic design) = `atoms/` → `molecules/` → `organisms/`. Componentes PUROS de presentación; reciben datos por props, emiten eventos. NO llaman a la API ni leen stores globales directamente (salvo organisms conectados explícitos).
- **`lib/api/`** = el ÚNICO lugar que habla HTTP con el backend (TanStack Query hooks + cliente fetch tipado). Ningún componente hace `fetch` directo.
- **`lib/auth/`** = el ÚNICO lugar que maneja el token OIDC (PKCE, storage en memoria, refresh, attach del Bearer). El token NUNCA sale de aquí hacia un componente.
- **`stores/`** = estado global (Zustand): `authStore` (claims, token-en-memoria), `projectStore` (proyecto activo).
- **`lib/i18n/`** = next-intl (es/en).

**Análogo al backend**: `lib/api` + `lib/auth` son los "adapters" (tocan IO/HTTP/token); los componentes son el "dominio" puro de UI. Un componente que hace `fetch` o lee el token crudo rompe la frontera — igual que un nodo `rag/` importando `infrastructure`.

```
apps/frontend/
  app/                      # App Router (routes)
    (auth)/login, auth/callback, logout
    (app)/chat, sources     # rutas protegidas
    layout.tsx, providers.tsx
  components/{atoms,molecules,organisms}/
  lib/
    api/                    # TanStack Query hooks + cliente tipado (ÚNICO HTTP)
    auth/                   # OIDC PKCE + token en memoria (ÚNICO token)
    i18n/
  stores/                   # Zustand (authStore, projectStore)
  types/                    # tipos del contrato backend (frozen)
  tests/ (unit junto a src; e2e/ Playwright)
```

---

## 1. Decisiones (ADRs en miniatura → se promueven a ADR-031..034 en el gate)

### AD-B6-1 — Stack
Next.js 14 (App Router, RSC donde aplique pero el chat/auth son client components), TailwindCSS, shadcn/ui (Radix + Tailwind, atomic), Zustand (estado), TanStack Query (server-state/cache), Vitest + React Testing Library (unit), Playwright (E2E), next-intl (es/en). TypeScript `strict`.

### AD-B6-2 — OIDC Authorization Code + PKCE (cliente público)
El SPA habla directo con Keycloak (`mobeats-frontend`, público, sin secret). PKCE (code_verifier/challenge). Token en **memoria** (Zustand) + `sessionStorage` como respaldo para sobrevivir reload (NUNCA localStorage). Refresh silencioso vía `prompt=none` en un iframe oculto o redirect, antes del expiry. Librería: `oidc-client-ts` (maneja PKCE + refresh + JWKS) — no reinventar el flujo OIDC.

### AD-B6-3 — Scope MVP
Diferir B6.5 (gen docs) y el polling de `/jobs`. El frontend solo consume endpoints completos: `/query`, `/projects/{id}/sources` (create), `/health`. `/validate/test-case` queda como capability opcional dentro de chat (si entra en el MVP) — el contrato existe pero no es el flujo demo central.

### AD-B6-4 — RBAC en UI (doble defensa)
El `authStore` deriva, del JWT, el rol del usuario en el proyecto activo (`claims.roles[project_id]`). Componentes leen un hook `useCan(action)` que oculta/deshabilita controles (viewer no ve "alta de source"). El backend sigue siendo la autoridad (403 si se saltea).

### AD-B6-5 — Type-safety del contrato
Tipos TS en `types/api.ts` que espejan los schemas Pydantic frozen (QueryRequest/Response, ValidateRequest/Response, CreateSourceRequest/Response, SourceConfig discriminada, ProblemDetail). Idealmente generados del OpenAPI del backend (`/openapi.json`); si no, manuales con un test que verifica que no driftearon.

### AD-B6-6 — CORS en el backend (el único toque a B0-B5)
`CORSMiddleware` en `api/main.py`, con `allow_origins` desde settings (`frontend_origin`, default `http://localhost:3000`), `allow_credentials`, métodos/headers necesarios (Authorization). Aditivo; no cambia ningún contrato existente.

### AD-B6-7 — Sin streaming en el MVP
`/query` responde completo (no SSE en el backend). El chat muestra loading → respuesta completa. Streaming = mejora futura (requiere endpoint SSE en el backend).

---

## 2. Auth — OIDC PKCE (F1)

`lib/auth/oidc.ts`: configura `oidc-client-ts` `UserManager` con issuer/jwksUri/clientId/redirectUri desde env (`NEXT_PUBLIC_OIDC_*`). Métodos: `login()` (redirect a Keycloak), `handleCallback()` (intercambia code→token con PKCE), `silentRenew()`, `logout()`.

`stores/authStore.ts` (Zustand): `{ accessToken: string|null, claims: Claims|null, status: 'anon'|'authenticating'|'authed' }`. `setSession(token)` decodifica el JWT (jwt-decode) → claims (sub, org_id, project_ids, roles, exp, jti). Token también en `sessionStorage` (rehidrata al montar). `clear()` limpia ambos.

`lib/auth/useAuth.ts`: hook que expone `claims`, `isAuthed`, `login`, `logout`. `lib/auth/useCan.ts`: `useCan(action: 'READ'|'WRITE'|'ADMIN', projectId)` → bool (mapea rol→permisos, mismo mapeo que el backend RBAC).

Rutas protegidas: un `AuthGuard` (en `(app)/layout.tsx`) redirige a `/login` si `status !== 'authed'`. El callback `/auth/callback` procesa el code y redirige a `/chat`.

Manejo de errores HTTP (en el cliente API): 401 → `authStore.clear()` + intento de `silentRenew()`; si falla → redirect `/login`. 403 → toast "sin permisos" (no redirige).

---

## 3. API client (F0/F2/F3)

`lib/api/client.ts`: `fetch` wrapper que (1) prepende `NEXT_PUBLIC_API_URL`, (2) adjunta `Authorization: Bearer ${authStore.accessToken}`, (3) parsea RFC 7807 en errores (lanza `ApiError` con status+detail), (4) dispara el manejo 401/403.

`lib/api/` hooks (TanStack Query — one hook per file, accepted layout from parallel F2/F3 phase):
- `lib/api/useQueryKnowledge.ts`: `useQueryKnowledge()` (mutation → POST /query)
- `lib/api/useCreateSource.ts`: `useCreateSource()` (mutation → POST /sources)
- `useValidateTestCase()` (opcional — por emitir)

Tipos de `types/api.ts`. Las mutations invalidan/actualizan cache según corresponda.

**Ningún componente** importa `client.ts` directo — usan los hooks. **Ningún hook** lee el token crudo — el `client.ts` lo toma del `authStore`.

---

## 4. Chat UI (F2) — el núcleo

`app/(app)/chat/page.tsx` (client component): selector de proyecto (de `claims.project_ids` vía `projectStore`), input de pregunta, lista de mensajes.

Componentes (atomic): `atoms/` (Button, Input, Spinner, ConfidenceBadge), `molecules/` (MessageBubble, SourceCitation, ProjectSelector), `organisms/` (ChatPanel, ChatComposer).

Flujo: submit → `useQueryKnowledge.mutate({project_id, question, top_k:10})` → loading (Spinner) → render `MessageBubble` con `answer` + `sources.map(SourceCitation)` (source_url como link + chunk_index) + `ConfidenceBadge(confidence)`. Caso `confidence===0.0`/`sources===[]` → render del mensaje de "sin contexto" del answer (el backend ya lo declara) + badge en gris. Errores (ApiError) → toast.

`ConfidenceBadge`: mapea `confidence` (float|null) → color/label (alta ≥0.7 verde, media ≥0.4 amarillo, baja/0 rojo, null = sin dato). El número visible (PRD §5.3).

---

## 5. Sources management (F3)

`app/(app)/sources/page.tsx`: form de alta. `SourceTypeSelector` (atom) → 5 tipos; según el tipo, render condicional de los campos de la config discriminada (google_drive: folder_id; openproject: project_identifier+api_url; transcript: meeting_id; video: video_url; manual: filename+content_type). Submit → `useCreateSource.mutate({name, config})` → 201 → muestra `source_id`/`status:"queued"` (sin pollear /jobs). Validación cliente espejando el discriminador; el backend valida (422 RFC 7807) como autoridad.

Visibilidad: `useCan('WRITE')` oculta el form para viewer.

---

## 6. RBAC en UI + i18n

**RBAC**: `useCan` mapea rol→{READ,WRITE,ADMIN} (mismo mapeo que `application/services/rbac.py`: org_admin/project_manager/analyst/qa = WRITE; viewer = READ). Controles WRITE (alta source, validate) ocultos/deshabilitados para viewer. El proyecto activo determina el rol (`claims.roles[activeProjectId]`).

**i18n**: next-intl, `lib/i18n/`, mensajes en `messages/{es,en}.json`. Locale default `es`. Todos los labels/errores/toasts via `useTranslations`. El contenido del backend (answer) NO se traduce (viene en el idioma del LLM).

---

## 7. CORS en el backend (F0 — el toque a B0-B5)

`api/main.py`: agregar `from fastapi.middleware.cors import CORSMiddleware` + `app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])`. `settings.frontend_origin` (default `http://localhost:3000`) en `api/settings.py`. Test de integración: preflight OPTIONS a `/query` retorna los headers CORS. Es aditivo — no cambia ningún endpoint ni el contrato.

---

## 8. Testing (F0 configura, todas las fases aplican)

- **Unit (Vitest + React Testing Library)**: componentes (render + interacción), hooks (`useCan`, `useAuth` con mocks del store), el API client (mock fetch → verifica Bearer + parseo RFC 7807 + manejo 401/403), `ConfidenceBadge` (mapeo confidence→color), el discriminador de sources. Strict TDD adaptado: test RED del componente/hook → impl GREEN. Coverage ≥ 80% (umbral del proyecto, DoD).
- **E2E (Playwright)**: flujo por rol contra un backend de test (testcontainer o mock) + Keycloak de test o mock OIDC. Escenarios: (1) analyst loguea → pregunta → ve respuesta con fuentes + confidence; (2) viewer loguea → NO ve el botón de alta de source; (3) sin token → redirige a login.
- **Mock OIDC para E2E**: un proveedor OIDC de test (Keycloak testcontainer con realm pre-cargado, o un mock que emite JWT RS256 con las claims) — evita depender de un Keycloak real en CI.

---

## 9. Helm + Docker (F0)

`apps/frontend/Dockerfile`: multi-stage (deps → build `next build` standalone → runner node alpine, puerto 3000). `charts/mobeats-kb/templates/frontend-{deployment,service}.yaml` + `frontend.*` en `values.yaml` (replicaCount, resources, image, ingress.host `app.kb.local`, env: `NEXT_PUBLIC_API_URL`/`NEXT_PUBLIC_OIDC_*`). Naming `mobeats-kb-frontend` (ADR-014). Healthcheck: `GET /api/health` (route handler de Next que retorna 200). Imagen: `:{semver}-{branch}-{sha}` (nunca latest).

---

## 10. Mapeo capability ↔ fase ↔ spec

| Fase | Capability (spec) | Roadmap |
|------|-------------------|---------|
| F0 | (design/tooling — sin spec de comportamiento; cubierto por el gate) | B6.1 |
| F1 | `frontend-auth` | B6.2 |
| F2 | `chat-query` | B6.3 |
| F3 | `sources-management` | B6.4 |
| F4 | `frontend-e2e` | B6.6 |

---

## 11. Gate de DONE (B6)

`npm run lint` (ESLint) + `npm run typecheck` (tsc strict) exit 0; `npm run test` (Vitest) verde con cobertura ≥ 80% en componentes/hooks/lib; `npm run test:e2e` (Playwright) verde (los 3 escenarios por rol); el backend con CORS no rompe su gate (667 tests siguen verdes); `docker build` del frontend OK; ADR-031..034 escritos; CHANGELOG `[Unreleased]` con B6.

---

## Próximo paso
4 specs (frontend-auth, chat-query, sources-management, frontend-e2e) con requirements + scenarios verificables (Vitest/Playwright). Luego tasks por fase (F0-F4).
