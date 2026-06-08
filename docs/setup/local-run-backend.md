# Correr el backend en local (Path A — uvicorn + data-services)

Esta guía levanta los **data-services en K8s** (Docker Desktop) y corre el **backend
con `uvicorn` en local** contra ellos vía `port-forward`. Es el camino rápido para
iterar y probar el flujo RAG sin buildear imágenes ni desplegar las app-pods del chart.

> Por qué no las app-pods del chart: las deployments `api`/`worker`/`rag`/`frontend`
> hoy quedan en `ImagePullBackOff` (imagen no buildeada) y `rag` en `CrashLoopBackOff`
> (`mobeats_kb.rag` no tiene `__main__.py`). Para Path A las **ignoramos** y corremos
> el backend localmente. (Cerrar eso es el "local-run wiring" de Path B / prerequisito B8.)

---

## 0. Prerequisitos
- Docker Desktop con Kubernetes habilitado (≥16 GB asignados para el perfil full).
- `kubectl`, `helm` ≥3.14, `task` (Taskfile), `uv` ≥0.5. (Ver `docs/setup/local-k8s.md`.)
- `task context` → cambia al contexto `docker-desktop`.

## 1. Levantar el stack (perfil full — incluye Keycloak + Ollama)
```
task up        # full: Postgres+pgvector, Valkey, OpenSearch, MinIO, Keycloak, Ollama, OTel Collector
```
> Usá `task up` (NO `up:minimal`): el flujo RAG necesita **Ollama** (embeddings) y el
> auth necesita **Keycloak**, que el perfil minimal no incluye. Verificá data-services:
> `kubectl get pods -n mobeats-kb-local` y `task smoke`.

## 2. (Opcional) Apagar las app-pods que no usamos en Path A
```
kubectl scale deploy mobeats-kb-api mobeats-kb-worker mobeats-kb-rag mobeats-kb-frontend --replicas=0 -n mobeats-kb-local
```
Esto evita el ruido de `ImagePullBackOff`/`CrashLoop` y libera RAM. Corremos el api/worker localmente.

## 3. Port-forwards (una terminal por servicio, o en background)
```
task pf:postgres     # localhost:5432
task pf:opensearch   # localhost:9200
task pf:valkey       # localhost:6379
task pf:minio        # localhost:9000 (+ 9001 consola)
task pf:keycloak     # localhost:8080   (target nuevo)
task pf:ollama       # localhost:11434  (target nuevo)
```

## 4. Pull del modelo de embeddings en Ollama (una vez)
El pipeline usa **bge-m3** (1024 dims). Pulearlo dentro del pod:
```
kubectl exec -it deploy/mobeats-kb-ollama -n mobeats-kb-local -- ollama pull bge-m3
```

## 5. Crear el `.env` del backend
`pydantic-settings` no auto-carga `.env`; los targets `backend:migrate`/`backend:dev`
lo inyectan con `uv run --env-file .env`. Creá `apps/backend/.env` con esto
(valores dev = `charts/mobeats-kb/values-local.yaml` → `secrets.*`; solo cambiá la API key):

```dotenv
# LLM (REQUERIDO — único sin default)
ANTHROPIC_API_KEY=sk-ant-REEMPLAZAR
LLM_MODEL=claude-sonnet-4-6

# Postgres (task pf:postgres)
DATABASE_URL=postgresql+asyncpg://mobeats_kb:postgres-dev-password@localhost:5432/mobeats_kb
APP_DATABASE_URL=postgresql+asyncpg://mobeats_app:mobeats_app_local@localhost:5432/mobeats_kb

# OpenSearch (security off en local)
OPENSEARCH_URL=http://localhost:9200

# Valkey/Redis
REDIS_URL=redis://:redis-dev-password@localhost:6379/0

# Ollama (modelo bge-m3 del paso 4)
OLLAMA_BASE_URL=http://localhost:11434
EMBEDDING_MODEL=bge-m3

# MinIO / S3
STORAGE_ENDPOINT_URL=http://localhost:9000
STORAGE_ACCESS_KEY=minio-admin
STORAGE_SECRET_KEY=minio-secret-dev
STORAGE_BUCKET_RAW=mobeats-kb-raw

# OIDC / Keycloak (ver §6 — el iss del token DEBE igualar OIDC_ISSUER)
OIDC_ISSUER=http://localhost:8080/realms/mobeats
OIDC_JWKS_URI=http://localhost:8080/realms/mobeats/protocol/openid-connect/certs
OIDC_AUDIENCE=mobeats-backend

FRONTEND_ORIGIN=http://localhost:3000
OTEL_ENABLED=false
APP_ENV=local
```

## 6. Migraciones Alembic (rol owner, contra el Postgres port-forwardeado)
```
task backend:migrate   # uv run --env-file .env alembic upgrade head
```
Corre las 3: B2 RLS multi-tenant, B3 sources/chunks, B4 embedding HNSW. Crea el rol `mobeats_app`.

## 7. Correr el backend
```
task backend:dev       # uv run --env-file .env uvicorn mobeats_kb.api.main:app --reload --port 8000
```
API en `http://localhost:8000` · OpenAPI en `/docs`.

## 8. Auth / obtener un token ⚠️ (la parte fiddly)
Los endpoints (`/query`, `/validate`, `/sources`) exigen un JWT válido. **Estado actual del realm:**
- `charts/mobeats-kb/realm/mobeats-realm.json` **NO tiene users sembrados**.
- Los clients `mobeats-frontend` (público) y `mobeats-backend` tienen
  `directAccessGrantsEnabled: false` → **no se puede sacar token por password-grant (curl)**.

Dos caminos para tener un token local:

**(A) Vía el frontend (flujo PKCE real — recomendado para probar end-to-end):**
1. En la consola de Keycloak (`http://localhost:8080`, admin / `keycloak-admin-dev-password`),
   realm `mobeats`, creá un user con password y **atributos** `org_id` (string) y
   `project_ids` (lista) — los mappers del realm los inyectan como claims que el RBAC necesita.
2. `cd apps/frontend && npm install && npm run dev` (localhost:3000) → login → el front
   adjunta el `Authorization: Bearer` a las llamadas al backend.

**(B) Solo backend (curl) — habilitar grants temporalmente para dev:**
1. Creá el user de test (paso A.1).
2. En Keycloak, client `mobeats-frontend` → activá *Direct access grants* (solo local).
3. Token: `curl -s -d "client_id=mobeats-frontend" -d "username=<u>" -d "password=<p>" -d "grant_type=password" http://localhost:8080/realms/mobeats/protocol/openid-connect/token | jq -r .access_token`
4. `curl -H "Authorization: Bearer <token>" http://localhost:8000/...`

> **Gotcha del issuer:** si el token trae `iss` con el hostname in-cluster
> (`http://mobeats-kb-keycloak:8080/...`), la validación contra `OIDC_ISSUER=localhost:8080`
> falla. Alineá `OIDC_ISSUER` con el `iss` real del token, o seteá `KC_HOSTNAME`/frontendUrl
> del Keycloak a `localhost:8080`.

## 9. Ejercitar el flujo
Con token: `POST /sources` para dar de alta una fuente (o ingestá un doc), luego `POST /query`.
Con la DB vacía, `/query` responde 200 con `confidence: 0.0` y sin fuentes (no-hits) — útil como primer smoke.

---

### Pendientes conocidos del local-run (Path B / B8)
Inyección de env + secret de Anthropic en las deployments, gate `rag.enabled` + `rag/__main__.py`,
Job de migración Alembic, build/push de imagen, fix del `livenessProbe` de OpenSearch en minimal,
y un user de test sembrado + `directAccessGrants` para CI. Ver `discovery/local-run-wiring-gap` en engram.
