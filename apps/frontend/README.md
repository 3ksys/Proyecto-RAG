# Mobeats KB — Frontend

Frontend de Mobeats Knowledge Base: Next.js 14 (App Router) + TypeScript, login OIDC y
consultas RAG contra el backend FastAPI.

## Stack

- **Next.js 14.2** (App Router) + React 18 + TypeScript
- **Tailwind CSS** + Radix UI (`@radix-ui/react-*`) + `class-variance-authority`
- **TanStack Query** (`@tanstack/react-query`) para el estado de servidor
- **Zustand** (`stores/`) para estado de cliente (p. ej. sesión de auth)
- **next-intl** — `es`/`en` (`messages/es.json`, `messages/en.json`)
- **oidc-client-ts** — login OIDC contra el IdP (ver `lib/auth/oidc.ts`)
- **react-markdown** + `remark-gfm` para renderizar respuestas del RAG

## Estructura

```
app/            # App Router — (app), (auth), api/
components/     # Componentes de UI
lib/            # Cliente HTTP, auth OIDC, hooks de datos
stores/         # Zustand (authStore, …)
messages/       # Traducciones next-intl
tests/          # Unit (Vitest) + fixtures
```

## Desarrollo local

Este frontend normalmente se levanta como parte del stack completo (ver el `README.md` de
la raíz del repo → `task demo:bootstrap` / `task demo:resume`), porque necesita el backend,
el IdP local (Keycloak) y Postgres/OpenSearch/MinIO corriendo para funcionar de punta a punta.

Para trabajar solo en el frontend (contra un backend ya levantado):

```bash
npm run dev          # next dev — http://localhost:3000
npm run build        # next build
npm run start         # next start (build de producción)
npm run lint          # next lint
npm run typecheck     # tsc --noEmit
npm run test          # vitest run
npm run test:watch    # vitest (watch)
npm run test:coverage # vitest run --coverage --no-file-parallelism
npm run test:e2e      # playwright test
```

## Variables de entorno

Las `NEXT_PUBLIC_*` se hornean en **build time** (Next.js standalone) — cambiar una exige
un rebuild de la imagen, no alcanza con reiniciar el pod:

| Variable | Para qué |
|---|---|
| `NEXT_PUBLIC_API_URL` | Base URL del backend |
| `NEXT_PUBLIC_OIDC_ISSUER` | Issuer del IdP (Keycloak local / Google en dev) |
| `NEXT_PUBLIC_OIDC_CLIENT_ID` | Client ID OIDC (mismo valor que `auth.audience` del backend) |
| `NEXT_PUBLIC_OIDC_REDIRECT_URI` | Callback de login |
| `NEXT_PUBLIC_QUERY_STREAMING` | Opcional. `false` apaga el streaming de respuestas (kill switch); cualquier otro valor lo deja activo |
| `NEXT_PUBLIC_E2E_TEST` | Opcional. Lo pone Playwright (`playwright.config.ts`): expone `authStore` en `window` para los tests e2e |
| `NEXT_PUBLIC_DEV_AUTOLOGIN` | Opcional, **solo demo**. `true` hace auto-login con password grant contra Keycloak (S-03 en `docs/planning/pendientes.md`) |
| `NEXT_PUBLIC_DEV_USERNAME` / `NEXT_PUBLIC_DEV_PASSWORD` | Opcionales, **solo demo**. Usuario del auto-login; por defecto el usuario local `analyst-local` |

Plantilla con los valores del cluster local: [`.env.example`](.env.example) (copiar a `.env.local`
para `npm run dev`). Ver `.gitlab/ci/build.yml` para los valores de `dev` y `Dockerfile` para cómo
se inyectan como `build-arg`.

## Local vs dev — el IdP cambia

En local el IdP es **Keycloak** (`values-local.yaml`); en el entorno `dev` en AWS es
**Google Workspace** (`values-dev.yaml`, dominios `tekiio.com.ar`/`tekiio.com`/`tekiio.com.uy`). El código de
`lib/auth/oidc.ts` es agnóstico al IdP — lo que cambia son las `NEXT_PUBLIC_OIDC_*` de arriba.
