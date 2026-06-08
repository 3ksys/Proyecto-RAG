# ADR-031 — Stack frontend: Next.js 14 App Router + TailwindCSS + Zustand + TanStack Query + Vitest+RTL + Playwright + next-intl

| Campo | Valor |
|-------|-------|
| ID | ADR-031 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El frontend de Mobeats Knowledge Base necesita una SPA moderna que consuma los endpoints `/query` y `/projects/{id}/sources` del backend (B3/B5), se integre con el OIDC PKCE de Keycloak (B2), y sea desplegable como imagen Docker en el cluster Kubernetes del B1. El equipo tiene experiencia con React. La arquitectura hexagonal del backend impone un análogo del lado del frontend: separación estricta entre presentación, estado y acceso HTTP.

## Decisión

- **Framework**: Next.js 14 (App Router). RSC donde aplique; componentes de chat/auth como client components. Produce una imagen Docker standalone (`output: "standalone"` en `next.config.mjs`).
- **Estilos**: TailwindCSS + utilidades estilo shadcn (`class-variance-authority` / `clsx` / `tailwind-merge`), atoms hand-rolled; shadcn CLI inicializado (`components.json`) pero SIN primitivos Radix en el bundle. Consistencia visual sin CSS custom ni dependencias `@radix-ui/*`.
- **Estado global**: Zustand (vanilla store + hooks). `authStore` (token + claims en memoria) y `projectStore` (proyecto activo) como singletons.
- **Server state / cache**: TanStack Query v5 (`useMutation` para `/query` y `/sources`). No polleo de `/jobs` (diferido al MVP — AD-B6-3).
- **Testing unitario**: Vitest + React Testing Library + jsdom. Strict TDD adaptado: test RED antes del componente/hook.
- **Testing E2E**: Playwright. Flujos por rol contra una build de producción con mock OIDC (sessionStorage injection) y backend mock (`page.route`). No depende de Keycloak real en CI.
- **i18n**: next-intl v4 (es/en). Locale por cookie `NEXT_LOCALE`, default `es`.
- **TypeScript**: `strict: true` en `tsconfig.json`. Tipos en `types/api.ts` espejan los schemas Pydantic frozen del backend (AD-B6-5).

## Consecuencias

- La frontera arquitectónica (design §0) se impone vía ESLint `no-restricted-imports`: componentes bajo `components/` no pueden importar `lib/api/client` ni `lib/auth/oidc`. El token nunca sale de `lib/auth/`; el HTTP nunca sale de `lib/api/`.
- Next.js 14 App Router impone RSC por defecto. Las rutas protegidas (`(app)/`) necesitan `"use client"` explícito para poder usar hooks de estado.
- El modo standalone de Next.js requiere que el Dockerfile copie `.next/standalone` + `.next/static` pero NO `public/` si no existe — la ausencia del directorio es válida.
- Playwright en producción build (no dev) evita la inestabilidad por HMR que ocurre en el modo dev al correr múltiples tests secuencialmente.

## Alternativas descartadas

- **CRA / Vite SPA pura**: sin SSR, sin App Router, sin standalone Docker. La madurez del ecosistema Next.js y la integración con RSC pesan más que la simplicidad de una SPA pura para este caso de uso.
- **Remix**: curva de aprendizaje mayor y menor adopción del equipo. Next.js cubre los mismos patrones de data fetching.
- **Redux Toolkit**: más boilerplate que Zustand para el estado de auth simple que necesitamos. Zustand vanilla es testeable sin React.
- **React Query v4**: se elige v5 por soporte a TypeScript strict mejorado y las nuevas APIs de mutation.
