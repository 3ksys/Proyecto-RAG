# ADR-034 — CORS en el backend: CORSMiddleware + NEXT_PUBLIC_* como build-args

| Campo | Valor |
|-------|-------|
| ID | ADR-034 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El frontend (Next.js en `localhost:3000` o `app.kb.local`) llama a la API FastAPI (en `localhost:8000` o `api.kb.local`) desde el browser. Sin CORS, el browser bloquea los requests cross-origin. La API necesita declarar explícitamente qué origins están autorizados. Además, los endpoints de configuración del frontend (`NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_OIDC_*`) deben ser build-time args (no runtime env vars) porque Next.js inlinea las variables `NEXT_PUBLIC_*` en el bundle estático durante el build.

## Decisión

### AD-B6-6: CORSMiddleware en api/main.py

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

`settings.frontend_origin` (campo `str`, default `"http://localhost:3000"`) en `api/settings.py`. Configurable por variable de entorno `FRONTEND_ORIGIN` sin cambiar código.

Este cambio es **aditivo**: no modifica ningún endpoint ni contrato existente de B0-B5. La suite de 667 tests de B0-B5 sigue verde tras el cambio (+ 5 tests nuevos de CORS: preflight OPTIONS + GET/POST con headers CORS verificados).

### AD-B6-6: `NEXT_PUBLIC_*` como build-args

Las variables de configuración del frontend se pasan como `ARG` en el Dockerfile del builder stage y se inlinean en el bundle estático durante `next build`:

```dockerfile
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_OIDC_ISSUER=http://localhost:8080/realms/mobeats
ARG NEXT_PUBLIC_OIDC_CLIENT_ID=mobeats-frontend
ARG NEXT_PUBLIC_OIDC_REDIRECT_URI=http://localhost:3000/auth/callback

ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
# ...
RUN npm run build
```

En CI/deploy, los build-args se pasan via `docker build --build-arg NEXT_PUBLIC_API_URL=https://api.kb.mobeats.com`. No existen en el proceso de runtime (el container runner solo ve `NODE_ENV=production`).

## Consecuencias

- Un cambio de origen del frontend (e.g., nuevo dominio en prod) requiere actualizar `FRONTEND_ORIGIN` en el entorno del backend — no un re-deploy del código backend.
- Un cambio de URL de la API requiere reconstruir la imagen Docker del frontend (re-build, no solo restart) porque el URL está inlineado en el bundle.
- `allow_credentials=True` + `allow_origins=["*"]` no es válido (CORS spec prohíbe wildcard con credentials). Por eso se usa un origen específico. En multi-tenant multi-domain, necesitaría una lista de origins o una función de validación.
- Los tests E2E de Playwright no dependen del CORS porque corren en el mismo proceso con `page.route()` mocks — no hay requests cross-origin reales.

## Alternativas descartadas

- **Proxy en Next.js (`next.config.mjs` rewrites)**: el browser llama a `/api/...` en el mismo origin (Next.js), que reenvía internamente a la API. Evita CORS completamente. Rechazado porque añade una capa de infraestructura innecesaria y complica el trazado de requests end-to-end (OTel, logging).
- **CORS wildcard `allow_origins=["*"]`**: válido para APIs públicas sin autenticación. Incompatible con `allow_credentials=True` (la spec CORS prohíbe wildcard + credentials). Nota: el header `Authorization` es un **header explícito de request** gobernado por `Access-Control-Allow-Headers` (configurado como `["*"]`), no por el modo `credentials`. `allow_credentials=True` controla cookies, HTTP-auth y TLS-client-certs — ninguno de los cuales usa esta SPA (el token viaja como Bearer header seteado por JS). Por tanto `allow_credentials=True` no es estrictamente necesario para el flujo Bearer actual; se mantiene de forma precautoria para habilitar cookies en un uso futuro y como hardening (fuerza un origen específico en lugar de wildcard).
- **Variables de entorno runtime para `NEXT_PUBLIC_*`**: `NEXT_PUBLIC_*` son solo para client-side JS. Next.js las inlinea en el build; no son accesibles en runtime desde el servidor. Usar variables de entorno puras (sin `NEXT_PUBLIC_`) para runtime es posible pero requiere una ruta API de Next.js que sirva la config — más complejidad para el MVP.
