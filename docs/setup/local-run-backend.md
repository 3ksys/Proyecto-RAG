# Correr el backend en local (Path A — uvicorn + data-services)

Esta guía levanta los **data-services en K8s** (Docker Desktop) y corre el **backend
con `uvicorn` en local** contra ellos vía `port-forward`. Es el camino rápido para
iterar y probar el flujo RAG sin buildear imágenes ni desplegar las app-pods del chart.

> Path A es el bucle de desarrollo del backend. Para ver la plataforma completa (api, worker y
> frontend DENTRO del cluster, con login) usar la demo: `task demo:bootstrap` (ver el `README.md`
> raíz y `docs/setup/local-demo-runbook.md`). En Path A las app-pods del chart sobran: se apagan
> en el paso 2 y el api/worker corren en el host.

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
task pf:minio        # localhost:9000 (solo API S3)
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
lo inyectan con `uv run --env-file .env`. La plantilla es `apps/backend/.env.example`
(`cp apps/backend/.env.example apps/backend/.env`), que trae las tres opciones de LLM
(Anthropic, Vertex Gemini, Ollama) comentadas. Referencia del contenido
(valores dev = `charts/mobeats-kb/values-local.yaml` → `secrets.*`; solo cambiá la credencial del LLM):

```dotenv
# LLM — requerido según LLM_PROVIDER (default: claude). Alternativas en .env.example
ANTHROPIC_API_KEY=sk-ant-REEMPLAZAR
LLM_MODEL=claude-sonnet-4-6

# Postgres (task pf:postgres)
DATABASE_URL=postgresql+asyncpg://mobeats_kb:postgres-dev-password@localhost:5432/mobeats_kb
APP_DATABASE_URL=postgresql+asyncpg://mobeats_app:mobeats_app_local@localhost:5432/mobeats_kb
# REQUERIDO — sin default y el vacío se rechaza (design identity-authz-and-areas §8 R3).
# ESTA VARIABLE ES LA AUTORIDAD DE LA PASSWORD, no al revés: la migración 20260824_0002 crea
# el rol `mobeats_identity` con la password que encuentre ACÁ (antes traía un literal en el
# fuente, que terminaba siendo la credencial de producción). Si la cambiás, cambiala ANTES de
# migrar por primera vez; con el rol ya creado hay que rotarla a mano
# (`ALTER ROLE mobeats_identity PASSWORD ...`). Sin password en el DSN, la migración aborta.
# La API abre una conexión con este rol en el arranque y NO arranca si falla: un
# `mobeats_identity` mal cableado antes pasaba el deploy y aparecía como 401 en cada request.
IDENTITY_DATABASE_URL=postgresql+asyncpg://mobeats_identity:mobeats_identity_dev@localhost:5432/mobeats_kb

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
`alembic upgrade head` corre TODAS las migraciones pendientes (27 al 2026-11-24 — empiezan en
B2 RLS multi-tenant / B3 sources-chunks / B4 embedding HNSW, e incluyen el schema de identidad
`users`/`areas`, el rename `projects` → `collections` y el modelo de acceso MVP1). Crea los roles `mobeats_app` y
`mobeats_identity` (ver `IDENTITY_DATABASE_URL` arriba).

## 7. Correr el backend
```
task backend:dev       # uv run --env-file .env uvicorn mobeats_kb.api.main:app --reload --port 8000
```
API en `http://localhost:8000` · OpenAPI en `/docs`.

## 8. Auth / obtener un token
El realm local ya trae un **user de test sembrado** + `directAccessGrants` habilitado en
`mobeats-frontend` (SOLO local; AWS/dev usa Google Workspace como IdP, ver
`docs/setup/auth-access.md`) → sacás token con un curl. Credenciales:
- user **`analyst-local`** / pass **`analyst-local-dev`** · email `analyst-local@mobeats.test`
- `org_id` = `00000000-0000-0000-0000-0000000000a1`
- La autorización NO viaja en el token: se resuelve en Postgres por email. Antes del primer
  login hay que sembrar la matriz y dar de alta al usuario como Admin (sin eso, `/me` da 401):
  ```
  task backend:seed:tenant
  task backend:seed:matrix
  task backend:admin:bootstrap
  ```

> ⚠️ Requiere que Keycloak importe el realm ACTUALIZADO. Si tu cluster ya estaba arriba con el
> realm viejo: `task down && task up`, o borrá el realm `mobeats` en la consola y reiniciá el
> pod (`kubectl rollout restart deploy/mobeats-kb-keycloak -n mobeats-kb-local`).

```
TOKEN=$(curl -s \
  -d "client_id=mobeats-frontend" -d "grant_type=password" \
  -d "username=analyst-local" -d "password=analyst-local-dev" \
  http://localhost:8080/realms/mobeats/protocol/openid-connect/token | jq -r .access_token)
echo "$TOKEN"   # pegalo en /docs (Authorize) o usalo en curl con -H "Authorization: Bearer $TOKEN"
```

(El login PKCE real desde el frontend —`cd apps/frontend && npm run dev`— hoy falla en local: el
intercambio en `POST /auth/session` responde `401 unauthorized_client`. Ver T-10 en
[`docs/planning/pendientes.md`](../planning/pendientes.md). El token por password grant de arriba
sí funciona contra la API.)

> **Gotcha del issuer:** si el token trae `iss` con el hostname in-cluster
> (`http://mobeats-kb-keycloak:8080/...`), la validación contra `OIDC_ISSUER=localhost:8080`
> falla. Alineá `OIDC_ISSUER` con el `iss` real del token, o seteá `KC_HOSTNAME`/frontendUrl
> del Keycloak a `localhost:8080`.

## 9. Ejercitar el flujo
Primer smoke de `/query` (con `$TOKEN` del §8; sin `scope_kind` la consulta es General, o sea
todo lo que el usuario alcanza):
```
curl -s -X POST http://localhost:8000/query \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"question":"hola","top_k":10}' | jq
```
Sin documentos ingestados no hay fuentes que citar. Para datos reales, con el worker corriendo
(`task backend:worker`), subir documentos por la API:
```
task backend:seed:source -- demo-docs/guia-de-bienvenida.md demo-docs/politica-de-viajes.md
```
(rutas relativas a `apps/backend`; usa `POST /collections/{id}/sources/upload`) y volver a consultar.

---

### Pendientes conocidos del local-run (Path B / B8)
Inyección de env + secret de Anthropic en las deployments, gate `rag.enabled` + `rag/__main__.py`,
Job de migración Alembic, build/push de imagen, fix del `livenessProbe` de OpenSearch en minimal,
y un user de test sembrado + `directAccessGrants` para CI. Ver `discovery/local-run-wiring-gap` en engram.
