# Demo local con frontend — Docker Desktop K8s

> Guía REPETIBLE para levantar el stack completo en Docker Desktop K8s (namespace `mobeats-kb-local`)
> con el **frontend funcional**: login OIDC (Keycloak) + consultas RAG, accedido por **port-forward** a
> `localhost`. Pensada para una demo de equipo.
>
> Complementa `docs/setup/local-k8s.md` (preparación del cluster) y `docs/setup/local-run-backend.md`.
> Acá el frontend, el api y el worker corren **dentro** del cluster (Path B) y el browser los alcanza por
> port-forward.

---

## 1. Objetivo y prerequisitos

Dejar accesible en el browser:

- `http://localhost:3000` — frontend Next.js (login + chat RAG; hoy el login falla en local, ver T-10
  en [`docs/planning/pendientes.md`](../planning/pendientes.md))
- `http://localhost:8080` — Keycloak (OIDC + admin)
- `http://localhost:8000` — API FastAPI (health + `/query`)

Prerequisitos:

| Requisito | Detalle |
|-----------|---------|
| Docker Desktop con **Kubernetes enabled** | Settings → Kubernetes → Enable. Contexto `docker-desktop`. Ver `docs/setup/local-k8s.md` §1. |
| `kubectl` | Apuntando al contexto `docker-desktop` (`kubectl config use-context docker-desktop`). |
| `helm` | v3.x. |
| `task` ([Taskfile](https://taskfile.dev)) | Para los comandos de orquestación. |
| RAM a Docker Desktop | **~16 GB** para el perfil full (incluye Ollama + OpenSearch JVM). Con menos, mirá `task up:minimal` en `local-k8s.md`. |

> El cluster ya debe tener el namespace `mobeats-kb-local` y, si querés ingress, `ingress-nginx`.
> Para esta demo NO hace falta ingress: todo va por port-forward. Si es la primera vez, seguí
> `docs/setup/local-k8s.md` §1–§5.

---

## 2. Quick start

Hay **dos comandos** según el estado del cluster:

| Caso | Comando | Qué hace |
|------|---------|----------|
| **Instalación fresca** (Docker Desktop limpio / tras reset / primera vez) | `task demo:bootstrap` | build frontend + deploy two-phase + **migraciones + seed** (crea `mobeats_app`, tablas, RLS y el tenant) + app-pods + port-forwards |
| **Día a día** (data-services ya levantados, con la DB ya migrada/sembrada) | `task demo:up` | build frontend + `helm upgrade` (single) + rollout restart de app-pods + port-forwards |

> **Importante**: si es la primera vez o reiniciaste/reseteaste el cluster, usá **`task demo:bootstrap`** —
> `demo:up` NO corre las migraciones ni el seed, así que sobre una DB vacía el `api` daría 500
> (`mobeats_app` no existe). El `bootstrap` deja la DB lista.

```bash
task demo:bootstrap   # instalación fresca (un comando, ~10-15 min)
```

La primera vez tarda (~10-15 min): build del frontend + Ollama bajando el modelo + bootstrap de postgres.

Abrí **http://localhost:3000** y logueate con `analyst-local` / `analyst-local-dev`.

Para bajar la demo (libera RAM, **datos intactos**):

```bash
task demo:down
```

> **Por qué los 4 `--build-arg` son obligatorios.** Las `NEXT_PUBLIC_*` se **hornean en build-time**
> (`RUN npm run build` en `apps/frontend/Dockerfile`). Cambiar la env del pod en runtime NO afecta el
> bundle ya compilado. Los defaults del Dockerfile YA son localhost (líneas 32-35), así que técnicamente
> podrías omitir los `--build-arg`; los dejamos explícitos para que la demo sea auto-documentada y a prueba
> de cambios futuros en los defaults.

> **Qué hace `task demo:up` por dentro** (`Taskfile.yml`): (1) `docker build` del frontend con los 4
> `--build-arg` localhost; (2) `helm upgrade` **single** con `--set signoz.enabled=false
> --set observability.enabled=false --set auth.issuer=http://localhost:8080/realms/mobeats`; (3) `rollout restart`
> de los app-pods (toma la imagen `:local` + el ConfigMap OIDC nuevos); (4) `scripts/pathb.ps1 pf` (port-forwards).
>
> **IMPORTANTE — instalación fresca:** si es la PRIMERA vez (cluster sin los data-services), corré **`task up`
> UNA vez** antes de `demo:up`. `task up` hace el **two-phase** (necesario por el webhook race de CloudNativePG).
> `demo:up` deliberadamente NO hace el two-phase: `--set cloudnative-pg.cluster.enabled=false` **recrearía el
> postgres existente** (lo tumba y rompe la conexión de Keycloak), así que `demo:up` reconcilia **sin tocar la DB**.

---

## 3. Paso a paso manual (si falla el task)

Por si `task pathb:*` falla o querés entender qué hace por debajo (`scripts/pathb.ps1`).

### 3.1 Build de la imagen del frontend (`:local`)

```bash
docker build \
  --build-arg NEXT_PUBLIC_OIDC_ISSUER=http://localhost:8080/realms/mobeats \
  --build-arg NEXT_PUBLIC_API_URL=http://localhost:8000 \
  --build-arg NEXT_PUBLIC_OIDC_REDIRECT_URI=http://localhost:3000/auth/callback \
  --build-arg NEXT_PUBLIC_OIDC_CLIENT_ID=mobeats-frontend \
  -t git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase/frontend:local \
  apps/frontend
```

El chart referencia esa imagen con `pullPolicy: Never` (`charts/mobeats-kb/values-local.yaml` L375-378),
así que **debe existir local** — no se baja de ningún registry.

### 3.2 Helm upgrade (two-phase + los `--set` de la demo)

El deploy usa **two-phase** por el race del webhook de CloudNativePG (igual que `task up` — ver el comentario
en `Taskfile.yml`). Fase 1 instala el operador con el Cluster CR deshabilitado; se espera el rollout del
operador; Fase 2 aplica el Cluster CR.

```bash
NS=mobeats-kb-local
CHART=./charts/mobeats-kb
VALUES=$CHART/values-local.yaml

kubectl get namespace $NS || kubectl create namespace $NS
helm dependency update $CHART

# Fase 1 — operador + servicios, Cluster CR off (evita el race del webhook)
helm upgrade --install mobeats-kb $CHART -n $NS -f $VALUES \
  --set cloudnative-pg.cluster.enabled=false \
  --set signoz.enabled=false \
  --set observability.enabled=false \
  --set auth.issuer=http://localhost:8080/realms/mobeats

# Esperar a que el operador CNPG quede Ready (el webhook se levanta)
kubectl rollout status deployment -n $NS -l app.kubernetes.io/name=cloudnative-pg --timeout=120s

# Fase 2 — Cluster CR on (el webhook ya admite el CR)
helm upgrade --install mobeats-kb $CHART -n $NS -f $VALUES \
  --set signoz.enabled=false \
  --set observability.enabled=false \
  --set auth.issuer=http://localhost:8080/realms/mobeats
```

Los tres `--set` que importan para la demo:

| `--set` | Por qué |
|---------|---------|
| `signoz.enabled=false` | El migrator de ClickHouse de SigNoz cuelga el helm upgrade (pre-upgrade hook timeout). |
| `observability.enabled=false` | En local NO hay OTel collector. Con observability ON el api exporta traces a `mobeats-kb-otel-collector:4317` (inexistente) y se degrada hasta **CrashLoop**. |
| `auth.issuer=http://localhost:8080/realms/mobeats` | El token traerá `iss=localhost:8080` (ver §5). El api lo valida contra este valor. |

> **Wiring del issuer (clave).** `auth.issuer`/`jwksUri`/`audience` se inyectan al pod del `api` vía el
> ConfigMap `mobeats-kb-app-config` (`charts/mobeats-kb/templates/configmaps.yaml` → `OIDC_ISSUER` / `OIDC_JWKS_URI` /
> `OIDC_AUDIENCE`), que `settings.py` lee (`env_prefix=""`). **Sin ese wiring el `--set auth.issuer` sería inerte**
> y el api validaría contra su default interno (`mobeats-kb-keycloak:8080`) → **401 tras un login exitoso**.
> `values-local.yaml` ya trae `auth.issuer=localhost` y `observability.enabled=false`; el `--set` que **sigue
> siendo imprescindible** es `signoz.enabled=false` (en disco está en `true`). `auth.jwksUri`/`auth.audience` NO se tocan.

### 3.3 Escalar app-pods y levantar port-forwards

```bash
NS=mobeats-kb-local

# Escalar api/worker/frontend a 1 réplica
kubectl scale deployment mobeats-kb-api mobeats-kb-worker mobeats-kb-frontend --replicas=1 -n $NS
kubectl rollout status deployment/mobeats-kb-api -n $NS --timeout=120s

# Los 3 port-forwards que necesita el browser (cada uno en su terminal, corren en foreground)
kubectl port-forward svc/mobeats-kb-frontend 3000:3000 -n $NS
kubectl port-forward svc/mobeats-kb-api      8000:8000 -n $NS
kubectl port-forward svc/mobeats-kb-keycloak 8080:8080 -n $NS
```

> En Windows, `scripts/pathb.ps1` (que ejecuta `task pathb:up`) levanta los 3 port-forwards en background
> con `Start-Process -WindowStyle Hidden`, así no ocupás 3 terminales. `task pathb:down` los baja.
> Los pods se hablan entre sí por DNS interno del cluster — los port-forwards son SOLO para el browser.

---

## 4. Acceso

| URL | Qué es | Credenciales |
|-----|--------|--------------|
| `http://localhost:3000` | Frontend (login + chat RAG) | Usuario demo: `analyst-local` / `analyst-local-dev` (el login falla hoy en local: T-10) |
| `http://localhost:8080` | Keycloak admin console | `admin` / `keycloak-admin-dev-password` |
| `http://localhost:8000/health` | Health del API | — (público) |

El usuario `analyst-local` está definido en el realm (`charts/mobeats-kb/realm/mobeats-realm.json` L196-210).
Son credenciales **dev-only descartables** — nunca en producción.

---

## 5. Cómo funciona el auth en local

La clave es que el **browser accede por `localhost`** y Keycloak corre con `KC_HOSTNAME_STRICT=false`
(`charts/mobeats-kb/templates/keycloak-deployment.yaml` L114). Eso hace que Keycloak emita el `issuer`
(y los endpoints del discovery) según el **host del request**:

```
Browser → localhost:8080 (port-forward) → Keycloak emite iss = http://localhost:8080/realms/mobeats
```

Por eso el setup separa dos cosas que el `OIDCAuthAdapter` valida **por separado**
(`apps/backend/src/mobeats_kb/infrastructure/adapters/auth/oidc_adapter.py`):

| Setting | Valor en local | Quién lo usa |
|---------|----------------|--------------|
| `auth.issuer` | `http://localhost:8080/realms/mobeats` | El api compara contra el claim `iss` del token. El token lo emitió Keycloak vía port-forward → trae `localhost:8080`. Si acá pusieras el DNS interno, el api rechazaría el token (issuer mismatch → 401 tras login exitoso). |
| `auth.jwksUri` | `http://mobeats-kb-keycloak:8080/realms/mobeats/protocol/openid-connect/certs` | El **pod** del api descarga las claves públicas por DNS interno del cluster. `localhost` dentro del pod sería el propio pod, no Keycloak — por eso acá SÍ va el Service name. |

Flujo completo:

1. El frontend (bundle horneado con `NEXT_PUBLIC_OIDC_ISSUER=localhost:8080`) hace el discovery contra
   `localhost:8080/.../.well-known/openid-configuration`. El `issuer` del discovery coincide con el authority → valida.
2. Login PKCE → redirect a `localhost:8080/.../auth` → el realm permite `http://localhost:3000/*` en
   `redirectUris` y `webOrigins` (`mobeats-realm.json`). **El realm NO se toca.**
3. Callback en `localhost:3000/auth/callback` intercambia el code por el token contra `localhost:8080`.
4. El frontend manda el token al api (`localhost:8000`); el api valida `iss=localhost:8080` y baja el JWKS
   por DNS interno. CORS ya permite `localhost:3000` (default + ConfigMap, sin cambios).

---

## 6. Troubleshooting

### (a) Redirect loop `/login ↔ /chat`

**Síntoma:** después de loguear, el browser rebota entre `/login` y `/chat` sin entrar.

**Causa:** el bundle del frontend se buildeó con URLs **internas** del cluster (`mobeats-kb-keycloak`,
`mobeats-kb-api`, `app.kb.local`) en vez de `localhost`. Las `NEXT_PUBLIC_*` están horneadas en build-time;
el discovery apunta a un host que el browser no alcanza.

**Fix:** re-buildear la imagen con los 4 `--build-arg` localhost (§2 paso 1 / §3.1) y volver a deployar.
El quick start ya lo hace.

### (b) Api en `CrashLoopBackOff` con "exporting traces ... mobeats-kb-otel-collector"

**Síntoma:** el pod `mobeats-kb-api` reinicia en loop; en los logs aparece error exportando traces a
`mobeats-kb-otel-collector:4317`.

**Causa:** `observability.enabled=true` sin collector en el cluster. El api intenta exportar al endpoint OTel
inexistente y se degrada.

**Fix:** `observability.enabled=false` (ya está así en `values-local.yaml`; si lo overrideaste, volvé a false
o pasá `--set observability.enabled=false`).

```bash
kubectl logs -n mobeats-kb-local deployment/mobeats-kb-api --tail=50
```

### (c) Valkey "zombie" / api colgado en startup tras Docker Desktop dormido por días

**Síntoma:** después de tener Docker Desktop sin usar por días, el api no termina de arrancar o Valkey responde
raro, aunque los manifiestos no cambiaron.

**Causa:** el VM de Docker Desktop quedó en un estado inconsistente (conexiones/sockets stale).

**Fix:** reiniciar Docker Desktop completo (**Quit** desde la bandeja y volver a abrir, no solo restart del
engine). Los **PVCs y Secrets sobreviven** — no perdés datos. Luego `task pathb:up`.

### (d) Helm upgrade colgado en `signoz-telemetrystore-migrator`

**Síntoma:** el `helm upgrade` se queda esperando indefinidamente; el pod colgado es el migrator de ClickHouse
de SigNoz (pre-upgrade hook timeout).

**Causa:** SigNoz habilitado en local (`signoz.enabled=true` en disco, L340).

**Fix:** deployar con `--set signoz.enabled=false` (lo hace `task pathb:deploy`). Si ya está colgado,
cancelá (`Ctrl+C`), borrá el hook colgado si quedó (`kubectl delete pod -n mobeats-kb-local -l <migrator>`)
y reintentá con el `--set`.

---

### (e) `500` en `/collections` o `/query` con `password authentication failed for user "mobeats_app"`

**Síntoma:** el login entra bien, pero las llamadas del frontend a la API dan 500 (el browser lo muestra
como "CORS blocked" — un 500 no lleva los headers CORS, por eso despista).

**Causa:** la migración (`task backend:migrate`, corrida desde el host con `apps/backend/.env`) crea el rol
`mobeats_app` con `mobeats_app_local` (literal de la migración B2), que es también la que el `api` usa desde el
`app-secret` del cluster (`APP_DATABASE_URL`). El 500 aparece cuando una base vieja quedó con otra
password (versiones anteriores de los scripts de demo forzaban `n_dev`).

**Fix:** sincronizar la password del rol con la del `app-secret`:
```bash
kubectl exec -n mobeats-kb-local mobeats-kb-postgres-1 -c postgres -- \
  psql -U postgres -c "ALTER ROLE mobeats_app WITH PASSWORD 'mobeats_app_local';"
```
> `task demo:bootstrap` ya lo hace automáticamente (paso 5), así que en el flujo repetible no aparece.

---

## 7. Quick reference

```bash
# Build imagen frontend con localhost horneado
docker build \
  --build-arg NEXT_PUBLIC_OIDC_ISSUER=http://localhost:8080/realms/mobeats \
  --build-arg NEXT_PUBLIC_API_URL=http://localhost:8000 \
  --build-arg NEXT_PUBLIC_OIDC_REDIRECT_URI=http://localhost:3000/auth/callback \
  --build-arg NEXT_PUBLIC_OIDC_CLIENT_ID=mobeats-frontend \
  -t git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase/frontend:local apps/frontend

task demo:up        # TODO en uno: build frontend localhost + deploy two-phase + port-forwards
task demo:down      # baja port-forwards + escala app-pods a 0 (datos intactos)
task pathb:status   # estado de pods + port-forwards activos

# Acceso:  http://localhost:3000  (analyst-local / analyst-local-dev)
#          http://localhost:8080  (admin / keycloak-admin-dev-password)
#          http://localhost:8000/health
```
