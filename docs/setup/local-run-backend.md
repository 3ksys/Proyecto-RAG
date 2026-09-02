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
`alembic upgrade head` corre TODAS las migraciones pendientes (12 al momento de escribir
esto — empiezan en B2 RLS multi-tenant / B3 sources-chunks / B4 embedding HNSW, e incluyen
el schema de identidad `users`/`role_grants`/`areas`). Crea los roles `mobeats_app` y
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
- user **`analyst-local`** / pass **`analyst-local-dev`** · rol `analyst` (READ + WRITE)
- `org_id` = `00000000-0000-0000-0000-0000000000a1`
- `project_id` = `00000000-0000-0000-0000-0000000000b1` (usalo en el body de `/query`, `/sources`)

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

(Alternativa PKCE real: `cd apps/frontend && npm run dev` → login con `analyst-local` en localhost:3000.)

> **Gotcha del issuer:** si el token trae `iss` con el hostname in-cluster
> (`http://mobeats-kb-keycloak:8080/...`), la validación contra `OIDC_ISSUER=localhost:8080`
> falla. Alineá `OIDC_ISSUER` con el `iss` real del token, o seteá `KC_HOSTNAME`/frontendUrl
> del Keycloak a `localhost:8080`.

## 9. Ejercitar el flujo
Primer smoke de `/query` (con `$TOKEN` del §8 y el `project_id` sembrado):
```
curl -s -X POST http://localhost:8000/query \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"project_id":"00000000-0000-0000-0000-0000000000b1","question":"hola","top_k":10}' | jq
```
Con la DB vacía responde 200 con `confidence: 0.0` y `sources: []` (no-hits) — confirma que auth +
RBAC + el grafo RAG + Ollama/OpenSearch/Postgres están cableados. Para datos reales: `POST
/projects/00000000-0000-0000-0000-0000000000b1/sources` (alta de fuente) o ingestá un doc, y volvé a consultar.

---

### Pendientes conocidos del local-run (Path B / B8)
Inyección de env + secret de Anthropic en las deployments, gate `rag.enabled` + `rag/__main__.py`,
Job de migración Alembic, build/push de imagen, fix del `livenessProbe` de OpenSearch en minimal,
y un user de test sembrado + `directAccessGrants` para CI. Ver `discovery/local-run-wiring-gap` en engram.
