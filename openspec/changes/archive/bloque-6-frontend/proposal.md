# Proposal — Bloque 6: Frontend (Next.js 14 + chat sobre /query)

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-6-frontend` |
| Documento | Proposal (SDD — capa de planning) |
| Estado | Draft — pendiente de specs + design + tasks |
| Fecha | 2026-06-07 |
| Branch destino | `6_frontend` (desde `dev`) |
| Modo SDD | hybrid (openspec + engram) · Interactive |
| Depende de | **B2** (Keycloak OIDC + RBAC + `Claims`), **B3** (contrato HTTP: `/query`, `/validate`, `/sources`, RFC 7807), **B5** (`/query` con pipeline RAG real: `answer/sources/confidence/status`) |
| Habilita | Demo end-to-end del producto (usuario loguea → pregunta → respuesta con fuentes); B7 (instrumentación OTel del frontend); B8 (deploy del stack completo) |

---

## Why

El motor RAG (B5) está completo y verificado, pero **es invisible**: solo se puede ejercer con un cliente HTTP + un JWT minteado a mano. No hay forma de que un usuario real (Project Manager, Analista, QA) lo use. B6 convierte `POST /query` en un **producto demo-able**: el usuario se loguea contra Keycloak, elige un proyecto, escribe una pregunta y ve la respuesta **con las fuentes citadas y el nivel de confianza** en el navegador.

El contrato del backend está **congelado** (B3 lo estabilizó, B5 lo cableó al pipeline real), así que el frontend construye sobre una API estable sin riesgo de breaking changes.

---

## What Changes

Alcance **MVP alineado al backend** (decisión del usuario): construimos lo que el backend realmente entrega hoy. Fases:

### F0 — Scaffold + tooling (B6.1)
Next.js 14 (App Router) + TailwindCSS + shadcn/ui (atomic design) en `apps/frontend/`. Configurar Vitest (unit + React Testing Library), Playwright (E2E), ESLint + Prettier + TypeScript strict, next-intl (es/en). Helm chart slot (`charts/mobeats-kb/templates/frontend-*.yaml`) + `frontend.*` en `values.yaml` (siguiendo ADR-014/naming). Dockerfile multi-stage (Next.js standalone). **Tarea transversal al backend**: habilitar `CORSMiddleware` en `api/main.py` para el origin del frontend (sin esto el browser bloquea las requests).

### F1 — Auth OIDC PKCE (B6.2)
Login contra Keycloak vía **Authorization Code + PKCE** (cliente público `mobeats-frontend`). Flujo: `/login` → Keycloak → `/auth/callback` → token. **Token en memoria** (sessionStorage, NUNCA localStorage — vector XSS). `AuthProvider` (Zustand) que expone `claims` (org_id, project_ids, roles), adjunta `Authorization: Bearer` a cada request (TanStack Query), maneja 401 (refresh silencioso o re-login) y 403 (toast). Logout → revoca el `jti` (POST /logout si existe, o limpia el token).

### F2 — Chat UI (B6.3) — el núcleo
Selector de proyecto (de `claims.project_ids`). Input de pregunta → `POST /query` → render de la respuesta con: el `answer`, las `sources` como **enlaces citados** (source_url + chunk_index), y el `confidence` visible. Estado de carga, manejo de "sin contexto" (confidence 0.0 → mensaje claro). Sin streaming en el MVP (el backend `/query` responde completo; streaming queda como mejora futura).

### F3 — Gestión de sources (B6.4)
Formulario de alta de fuente: selector de tipo (`google_drive` / `openproject` / `transcript` / `video` / `manual`) con **campos condicionales por tipo** (config discriminada del backend) → `POST /projects/{id}/sources` → 201 con `source_id`/`job_id`/`status:"queued"`. Muestra el estado inicial "queued". (El polling de `/jobs/{id}` queda fuera del MVP: ese endpoint está incompleto en el backend.)

### F4 — E2E Playwright + gate de DONE (B6.6)
Tests E2E de un flujo crítico por rol (viewer: solo consulta; analyst: consulta + sources): login OIDC (Keycloak de test o mock) → pregunta → respuesta con fuentes; viewer NO ve el botón de sources. Gate: lint + typecheck + Vitest unit (cobertura ≥ umbral) + Playwright verde.

**Diferido (NO en B6):** B6.5 (UI de generación de documentos) — depende del Doc Gen Worker, diferido desde B5. El endpoint `/documents/generate` es un stub sin worker real y `/jobs/{id}` está incompleto. Se retoma cuando exista el worker (change separado).

---

## Decisiones

| ID | Decisión | Razón |
|----|----------|-------|
| **AD-B6-1** | Stack: Next.js 14 (App Router) + TailwindCSS + shadcn/ui + Zustand + TanStack Query + Vitest + Playwright + next-intl | App Router fijado por PRD §2.1; shadcn/ui = atomic design accesible; Zustand liviano para auth/proyecto/estado; TanStack Query para data-fetching/cache type-safe; Vitest+Playwright = stack de test moderno |
| **AD-B6-2** | OIDC **Authorization Code + PKCE**, cliente público `mobeats-frontend`; token en memoria (sessionStorage); refresh silencioso (`prompt=none`) | Estándar SPA, sin componente backend nuevo (BFF descartado por sobre-ingeniería para el MVP); cumple "token en memoria, nunca localStorage" (B6.2) |
| **AD-B6-3** | Scope MVP: scaffold + auth + chat + sources + E2E. Diferir B6.5 (gen docs) y el polling de `/jobs` | No cablear UI contra endpoints stub (Doc Gen Worker + /jobs incompletos en el backend) |
| **AD-B6-4** | RBAC en UI = **doble defensa**: el backend enforce (`require(Action)`), el frontend OCULTA botones por rol (viewer no ve sources/validate) | UX correcta + defensa en profundidad; el backend sigue siendo la autoridad (403 si se saltea la UI) |
| **AD-B6-5** | Type-safety contra el contrato del backend: tipos TS derivados del OpenAPI del backend (o tipos manuales espejando los schemas Pydantic frozen) | El contrato está congelado; los tipos evitan drift frontend-backend |
| **AD-B6-6** | i18n es/en con next-intl desde el día 1 | Costo front-loaded mínimo; evita deuda; backend/PRD en español rioplatense |

---

## Trazabilidad

- **PRD** `docs/requirements/prd-knowledge-platform-v1.0.0.md`: §2.1 (stack Next.js 14 + App Router), §5.3 (chat con grounding + confidence + fuentes citadas), §3.1 (roles RBAC), §4 (alta de sources).
- **Roadmap** `docs/planning/implementation-roadmap-v0.1.0.md` §4: B6.1 (scaffold), B6.2 (login OIDC), B6.3 (chat), B6.4 (sources), B6.6 (E2E Playwright). B6.5 (gen docs) diferido.
- **Contrato backend (frozen)**: `apps/backend/src/mobeats_kb/api/schemas/{query,validate,sources,source_config}.py`; auth en `ports/auth_port.py` (`Claims`) + `api/dependencies/rbac.py`.
- **Convenciones**: ADR-014 (monorepo), `docs/conventions/naming.md` (`mobeats-kb-frontend`), ADR-018 (Keycloak/OIDC).

---

## Plan de rollback

B6 es **aditivo y aislado**: vive en `apps/frontend/` (greenfield) + un slot de Helm nuevo + un único toque al backend (CORSMiddleware, aditivo y reversible). Rollback = no desplegar el frontend (el backend sigue intacto). El CORS se puede restringir/quitar sin afectar el contrato. Ningún cambio destructivo a B0-B5.

---

## Riesgos

| ID | Riesgo | Mitigación |
|----|--------|------------|
| **R1** | OIDC en SPA: expiry/refresh del token, manejo de 401 | Refresh silencioso (`prompt=none`); interceptor que ante 401 limpia el token y re-loguea; token de vida corta (ya en B2) |
| **R2** | **CORS**: el browser (`localhost:3000`) bloquea requests al backend (`localhost:8000`) sin CORS | `CORSMiddleware` en `api/main.py` con el origin del frontend por settings (F0); test de integración del preflight |
| **R3** | Gaps del backend para flujos async (`/jobs/{id}` incompleto, Doc Gen Worker diferido) | Scope MVP NO depende de polling; sources muestra "queued" sin pollear; gen docs diferido |
| **R4** | Stack de test nuevo en el monorepo (Vitest/Playwright vs pytest) | Configurar en F0; el SDD-init de B6 detecta el runner JS; Strict TDD adaptado a RTL (componentes/hooks) |
| **R5** | Keycloak `mobeats-frontend` (cliente público) no configurado en el realm | F1 incluye la config del client público + redirect_uri en el realm JSON; test con Keycloak de testcontainer o mock OIDC |
| **R6** | Token storage XSS | sessionStorage/memoria (nunca localStorage); CSP headers; shadcn/ui sanitiza render |

---

## Próximo paso

Specs (por capability: auth, chat-query, sources-management, e2e) + Design (arquitectura de carpetas atomic design, AuthProvider, API client, estrategia de testing, Helm/Docker, CORS en backend). Luego Tasks por fase. Modo Interactive: reviso cada artefacto antes de avanzar.
