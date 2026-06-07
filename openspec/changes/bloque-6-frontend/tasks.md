# Tasks — Bloque 6: Frontend

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-6-frontend` |
| Documento | Task Checklist |
| Estado | Ready for implementation |
| Fases | 5 (F0 andamiaje + F1–F4) |
| Fecha | 2026-06-07 |
| Branch | `6_frontend` (desde `dev`) |
| Modo SDD | hybrid (openspec + engram) · Interactive |
| Depende de | **B2** (Keycloak OIDC + RBAC + `Claims`), **B3** (contrato HTTP + RFC 7807), **B5** (`/query` real) |
| Habilita | Demo end-to-end; B7 (OTel del frontend) |
| "Done" significa | `npm run lint` (ESLint) + `npm run typecheck` (tsc strict) exit 0; `npm run test` (Vitest+RTL) verde con **cobertura ≥ 80%** en `components/`, `lib/`, `stores/`; `npm run test:e2e` (Playwright) verde (3 escenarios por rol: analyst/viewer/sin-token); el backend con CORS NO rompe su gate (**667 tests siguen verdes**); `docker build` del frontend OK; ADR-031..034 escritos; CHANGELOG `[Unreleased]` con B6 |

---

> **STACK:** Next.js 14 (App Router) + TailwindCSS + shadcn/ui + Zustand + TanStack Query + Vitest+RTL (unit) + Playwright (E2E) + next-intl (es/en). TypeScript `strict`. Gestor: **npm** (decidir pnpm en 0.1 si se prefiere). NO es Python — NO usar `uv`/`pytest` aquí.
>
> **FRONTERA ARQUITECTÓNICA (design §0, BLOQUEANTE).** Componentes = presentación PURA (props in, eventos out). **SOLO `lib/api/` hace HTTP**; **SOLO `lib/auth/` toca el token**. Un componente que hace `fetch` o lee el token crudo ROMPE la frontera. Verificable con ESLint `no-restricted-imports` (componentes no importan `lib/api/client` ni `lib/auth/oidc`).
>
> **TOKEN:** en memoria (Zustand) + `sessionStorage`. **NUNCA `localStorage`** (XSS) — hay tests que asertan `localStorage.setItem` NO llamado.
>
> **STRICT TDD (adaptado a frontend).** Test ANTES del componente/hook (RED → GREEN → REFACTOR). RTL para componentes (render + interacción), Vitest para hooks/lib (mocks), Playwright para E2E. La **Fase 0 (andamiaje)** NO es ciclo TDD (salvo 0.4 tipos y 0.5 CORS, que sí tienen test).
>
> **CONTRATO BACKEND CONGELADO.** Los tipos en `types/api.ts` espejan los schemas Pydantic frozen — NO inventar shapes. `project_id` va en la URL de `/sources` (no en el body); el discriminador `type` vive dentro de `config`. RBAC: viewer=READ; org_admin/project_manager/analyst/qa=WRITE (+ DELETE org_admin/project_manager) — espeja `rbac.py`.
>
> **CORS (toque a B0-B5).** F0.5 agrega `CORSMiddleware` al backend — aditivo. El gate del backend (667 tests) DEBE seguir verde tras el cambio.

---

## Fase 0 — Andamiaje: scaffold + tooling + CORS [NO es ciclo TDD salvo 0.4/0.5]

- [ ] **0.1** Scaffold Next.js 14 (App Router) en `apps/frontend/`: `package.json`, `tsconfig.json` (strict), `next.config.mjs`, TailwindCSS + PostCSS, shadcn/ui init (`components.json`). Estructura de carpetas del design §0 (`app/`, `components/{atoms,molecules,organisms}/`, `lib/{api,auth,i18n}/`, `stores/`, `types/`). Reemplaza el placeholder `apps/frontend/README.md`.
  _impl: design §0 (estructura), §1 (AD-B6-1 stack)_
  _verif: `cd apps/frontend && npm install && npm run build` exit 0; el árbol de carpetas existe_

- [ ] **0.2** Tooling de calidad y test: ESLint (+ `no-restricted-imports` para la frontera) + Prettier + scripts npm (`lint`, `typecheck`, `test`, `test:e2e`, `build`); Vitest + React Testing Library + jsdom config; Playwright config (`playwright.config.ts`).
  _impl: design §8 (testing), §0 (frontera vía ESLint)_
  _verif: `npm run lint` y `npm run typecheck` exit 0 sobre el scaffold; `npm run test` corre (0 tests aún OK); `npx playwright --version` OK_

- [ ] **0.3** i18n con next-intl: provider + `messages/{es,en}.json` (scaffold de claves), locale default `es`.
  _impl: design §6 (i18n), AD-B6-6_
  _verif: un componente smoke con `useTranslations` renderiza la clave en es; test Vitest pasa_

- [ ] **0.4** **[TEST RED→GREEN]** `types/api.ts`: tipos TS que espejan el contrato frozen (QueryRequest/Response con `QuerySource`, ValidateRequest/Response, CreateSourceRequest/Response, `SourceConfig` discriminada por los 5 tipos, `Claims`, `ProblemDetail`). Test de typecheck (`tsc --noEmit` sobre fixtures que construyen cada tipo con el shape del backend).
  _impl: spec `frontend-auth` (tipos-ts-espejan-contrato), `chat-query` (types-api-espeja-contrato), `sources-management` (tipos-api-ts-espejan); design §1 (AD-B6-5)_
  _verif: `npm run typecheck` exit 0; los fixtures con shapes correctos compilan y con shapes erróneos fallan_
  _(depende de 0.1)_

- [ ] **0.5** **[TEST RED→GREEN — backend]** CORS: agregar `frontend_origin` a `api/settings.py` (default `http://localhost:3000`) + `CORSMiddleware` en `api/main.py` (allow_origins=[frontend_origin], allow_credentials, methods/headers incl. Authorization). Test de integración: preflight `OPTIONS /query` retorna los headers CORS y el origin permitido.
  _impl: design §7 (CORS), AD-B6-6; spec — riesgo R2 del proposal_
  _verif: `cd apps/backend && uv run pytest tests/ -o addopts="" -q` 667+ verde (el nuevo test de CORS incluido); `uv run lint-imports` 3/3_
  _(toque aditivo a B0-B5; no cambia ningún contrato)_

- [ ] **0.6** Helm + Docker: `apps/frontend/Dockerfile` (multi-stage, Next.js standalone, puerto 3000, `/api/health`); `charts/mobeats-kb/templates/frontend-{deployment,service}.yaml` + `frontend.*` en `values.yaml` (replicaCount/resources/image/ingress.host `app.kb.local`/env `NEXT_PUBLIC_*`). Naming `mobeats-kb-frontend` (ADR-014).
  _impl: design §9 (Helm/Docker)_
  _verif: `helm template charts/mobeats-kb` renderiza el frontend sin error; `docker build apps/frontend` OK (o diferir el build pesado al gate F4.3)_
  _(depende de 0.1)_

---

## Fase 1 (F1) — Auth OIDC PKCE — `frontend-auth` (B6.2)

- [ ] **1.1** **[TEST RED]** `stores/authStore.test.ts` (token en memoria + sessionStorage, **`localStorage.setItem` NUNCA llamado**, `setSession` decodifica JWT → `Claims`, `clear` limpia ambos) + `lib/auth/useCan.test.ts` (mapeo rol→permisos espejando `rbac.py`: org_admin=READ/WRITE/DELETE/ADMIN, project_manager=READ/WRITE/DELETE, analyst/qa=READ/WRITE, viewer=READ, ausente=nada). FALLAN (RED).
  _impl: spec `frontend-auth` (token-en-memoria, jwt-decodificado-a-claims, use-can-mapea-rol)_
  _verif: `npm run test -- authStore useCan` FALLA (módulos no existen)_
  _(depende de Fase 0)_

- [ ] **1.2** **[GREEN]** `stores/authStore.ts` (Zustand) + `lib/auth/oidc.ts` (`oidc-client-ts`: login/handleCallback PKCE/silentRenew/logout) + `lib/auth/useAuth.ts` + `lib/auth/useCan.ts`.
  _impl: design §2 (auth); spec `frontend-auth`_
  _verif: `npm run test -- authStore useCan` verde; `npm run typecheck` 0_
  _(depende de 1.1)_

- [ ] **1.3** **[TEST RED]** `lib/api/client.test.ts` (adjunta `Authorization: Bearer` del authStore; parsea RFC 7807 → `ApiError`; 401 → `clear()` + `silentRenew`; 403 → no redirige) + `AuthGuard.test.tsx` (redirige a `/login` si no-auth). FALLAN.
  _impl: spec `frontend-auth` (api-client-adjunta-bearer, auth-guard-redirige)_
  _verif: `npm run test -- client AuthGuard` FALLA_
  _(depende de 1.2)_

- [ ] **1.4** **[GREEN]** `lib/api/client.ts` (fetch wrapper + interceptor 401/403) + `components/.../AuthGuard.tsx` + rutas `app/(auth)/login`, `app/auth/callback`, `app/logout`. `app/(app)/layout.tsx` envuelve con AuthGuard.
  _impl: design §2/§3; spec `frontend-auth`_
  _verif: `npm run test -- client AuthGuard` verde; `npm run lint` (frontera: componentes no importan client/oidc) 0_
  _(depende de 1.3)_

---

## Fase 2 (F2) — Chat UI — `chat-query` (B6.3) — el núcleo. Depende de F1.

- [ ] **2.1** **[TEST RED]** Tests de presentación: `ConfidenceBadge.test.tsx` (confidence→color/label: `null`→gris "sin dato", `0.0`→rojo "baja", `≥0.4`→amarillo, `≥0.7`→verde) + `SourceCitation.test.tsx` (`source_url` como link + `chunk_index`) + `MessageBubble.test.tsx` (`answer` string|null + lista de sources). FALLAN.
  _impl: spec `chat-query` (confidence-badge-mapea, render-answer-y-sources)_
  _verif: `npm run test -- ConfidenceBadge SourceCitation MessageBubble` FALLA_
  _(depende de Fase 1)_

- [ ] **2.2** **[GREEN]** atoms/molecules: `ConfidenceBadge`, `SourceCitation`, `MessageBubble`, `Spinner` (shadcn/ui + Tailwind, puros).
  _impl: design §4 (chat UI); spec `chat-query`_
  _verif: `npm run test -- ConfidenceBadge SourceCitation MessageBubble` verde_
  _(depende de 2.1)_

- [ ] **2.3** **[TEST RED]** `lib/api/hooks.test.ts` (`useQueryKnowledge` → POST `/query` con `{project_id, question, top_k:10}`, sólo en lib/api) + `ProjectSelector.test.tsx` (poblado de `claims.project_ids`) + `ChatPanel.test.tsx` (submit→Spinner→render respuesta; caso sin-contexto confidence 0.0/sources []→answer del backend + badge; `ApiError`→toast). FALLAN.
  _impl: spec `chat-query` (use-query-knowledge, project-selector, spinner, caso-sin-contexto, api-error-toast)_
  _verif: `npm run test -- hooks ProjectSelector ChatPanel` FALLA_
  _(depende de 2.2)_

- [ ] **2.4** **[GREEN]** `lib/api/hooks.ts` (`useQueryKnowledge`) + `stores/projectStore.ts` + organisms `ChatPanel`/`ChatComposer` + `app/(app)/chat/page.tsx`.
  _impl: design §3/§4; spec `chat-query`_
  _verif: `npm run test -- hooks ProjectSelector ChatPanel` verde; `npm run lint` 0 (frontera); `npm run typecheck` 0_
  _(depende de 2.3)_

---

## Fase 3 (F3) — Sources management — `sources-management` (B6.4). Depende de F1.

- [ ] **3.1** **[TEST RED]** `SourceTypeSelector.test.tsx` (5 tipos) + `SourceConfigFields.test.tsx` (campos condicionales EXACTOS por tipo: google_drive=folder_id; openproject=project_identifier+api_url; transcript=meeting_id; video=video_url; manual=filename+content_type) + `CreateSourceForm.test.tsx` (validación cliente discriminada; payload `{name, config:{type,...}}`; **viewer no ve el form** vía `useCan('WRITE')`; **NO pollea `/jobs`**) + `useCreateSource.test.ts` (POST `/projects/{project_id}/sources`, project_id en URL). FALLAN.
  _impl: spec `sources-management` (todos los Requirements)_
  _verif: `npm run test -- SourceTypeSelector SourceConfigFields CreateSourceForm useCreateSource` FALLA_
  _(depende de Fase 1)_

- [ ] **3.2** **[GREEN]** `SourceTypeSelector` + `SourceConfigFields` + `CreateSourceForm` + `lib/api/hooks` (`useCreateSource`) + `app/(app)/sources/page.tsx` (con `useCan('WRITE')` para ocultar a viewer); render del `status:"queued"` sin polling.
  _impl: design §5; spec `sources-management`_
  _verif: `npm run test -- ...` verde; `npm run lint` 0 (frontera); `npm run typecheck` 0_
  _(depende de 3.1)_

---

## Fase 4 (F4) — E2E Playwright + gate de DONE — `frontend-e2e` (B6.6). Depende de F2 + F3.

- [ ] **4.1** **[TEST RED]** `tests/e2e/`: mock OIDC (provider que emite JWT RS256 con `Claims`, o Keycloak testcontainer con realm pre-cargado) + helper `loginAs(role)` + escenarios: (1) analyst loguea→pregunta→ve respuesta con fuentes+confidence; (2) viewer→NO ve control de alta de source; (3) sin token→redirige a `/login`; (4) token nunca en `localStorage` (post-login y post-reload). FALLAN (RED — la app/escenarios no existen aún o el mock no está).
  _impl: spec `frontend-e2e` (todos los Requirements)_
  _verif: `npm run test:e2e` FALLA (RED)_
  _(depende de 2.4, 3.2)_

- [ ] **4.2** **[GREEN]** Implementar el setup E2E: mock OIDC + fixtures por rol + apuntar a un backend de test (o mock de `/query` y `/sources`). Hacer pasar los 4 escenarios.
  _impl: design §8 (E2E, mock OIDC); spec `frontend-e2e`_
  _verif: `npm run test:e2e` verde (los 4 escenarios)_
  _(depende de 4.1)_

- [ ] **4.3** **[GATE DE DONE]** Cobertura ≥ 80% (Vitest) en components/lib/stores + lint + typecheck + Playwright verde + backend 667 verde + `docker build` frontend OK. Escribir ADR-031 (stack frontend/AD-B6-1), ADR-032 (OIDC PKCE token en memoria/AD-B6-2), ADR-033 (frontera atomic design + lib/api/lib/auth/AD-B6-4), ADR-034 (CORS backend/AD-B6-6) en `docs/adr/`. Actualizar `CHANGELOG.md` `[Unreleased]` con B6.
  _impl: design §11 (gate); proposal §rollback_
  _verif: `npm run lint && npm run typecheck && npm run test -- --coverage && npm run test:e2e` exit 0; cobertura ≥80%; `cd apps/backend && uv run pytest tests/ -o addopts="" -q` 667+ verde; los 4 ADRs existen; CHANGELOG actualizado_
  _(depende de 4.2)_

---

## Resumen de dependencias

```
F0 (scaffold + tooling + types + CORS + Helm)
  └─> F1 (auth OIDC + API client) ─┬─> F2 (chat UI — núcleo) ─┐
                                    └─> F3 (sources)           ├─> F4 (E2E + gate)
```

F1 depende de F0. F2 y F3 dependen de F1 (ambas necesitan auth + API client); paralelizables entre sí. F4 depende de F2 + F3.

## Próximo paso
`/sdd-apply` por fases (Strict TDD adaptado RED→GREEN, ultracode con verify + adversarial como B3/B4/B5), empezando por F0. `/sdd-verify` contra cada spec antes de cerrar. El gate del backend (667 tests) DEBE seguir verde tras el toque de CORS (F0.5).
