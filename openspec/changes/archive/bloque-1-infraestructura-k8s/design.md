# Diseño Técnico — Bloque 1: Infraestructura base en Kubernetes

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-1-infraestructura-k8s` |
| Documento | Technical Design |
| Estado | Draft (design) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-02 |
| Branch | `1_infrastructure_k8s` |
| Basado en | `proposal.md` (B1), `bloque-0-fundacion/design.md` (estándar fundacional), ADR-011 |
| Depende de | **B0** — operator CNPG instalado, charts declarados, `values-{local,minimal}.yaml`, Taskfile |
| Principio rector | Kubernetes-native, cloud-agnostic — el código habla **protocolos** (Postgres-wire, Redis protocol, OpenSearch API, S3 API); el swap a managed (B8) es solo values |

> Este design materializa el **CÓMO** del proposal de B1. B0 entregó el scaffold (operator instalado, dependencias declaradas, slots y values escritos). B1 convierte ese scaffold en **cuatro servicios de datos vivos, persistentes y verificables** corriendo en el cluster local. Las decisiones-gate Q3 (Valkey) y Q4 (imagen pgvector) **ya están confirmadas por el equipo** — este documento las materializa y propone ADR-016 y ADR-017.

---

## 0. Resumen del enfoque

B1 no agrega lógica de aplicación: levanta la **capa de datos**. El diseño se apoya en una idea central:

> **Cada servicio de datos habla un protocolo estándar, no un SDK.** El backend (B2+) se conecta vía `DATABASE_URL`/`REDIS_URL`/endpoint de OpenSearch/endpoint S3, todos inyectados como env vars desde Secrets. La diferencia entre local y AWS es un archivo de values — exactamente como diseñó B0 (§3.4).

Las cuatro piezas que activamos, y la distinción crítica heredada de B0:

```mermaid
graph TB
    subgraph infra["ns: mobeats-kb-infra (B0)"]
        OP["CloudNativePG OPERATOR<br/>(ya instalado en B0)"]
    end
    subgraph local["ns: mobeats-kb-local (B1 activa esto)"]
        CR["Cluster CR (CNPG)<br/>Postgres 16 + pgvector"]
        VK["Valkey standalone<br/>(Redis protocol)"]
        OS["OpenSearch single-node<br/>(estabilizado)"]
        MN["MinIO standalone<br/>+ bucket bootstrap"]
        SEC["Secrets/ConfigMaps<br/>mobeats-kb-*"]
        SMOKE["Job/pod smoke test<br/>(B1.7)"]
    end
    OP -->|reconcilia / gestiona| CR
    SEC -.credenciales.-> CR
    SEC -.credenciales.-> VK
    SEC -.credenciales.-> OS
    SEC -.credenciales.-> MN
    SMOKE -->|psql + SELECT vector| CR
    SMOKE -->|PING| VK
    SMOKE -->|_cluster/health| OS
    SMOKE -->|S3 HEAD bucket| MN
    style OP fill:#1a3a5c,color:#fff
    style CR fill:#2d5016,color:#fff
    style OS fill:#5c4a1a,color:#fff
    style SMOKE fill:#5c1a1a,color:#fff
```

> **La distinción operator vs Cluster CR (ADR-011 §Consecuencias, R7 del proposal) es el corazón de B1.1.** Instalar el chart de CNPG NO crea una base de datos: instala el **controller + CRDs** en `mobeats-kb-infra`. El recurso `Cluster` —la instancia real de Postgres con pgvector— es un manifiesto propio que B1 materializa en `templates/postgres-cluster.yaml`. Son dos pasos separados. El `tasks.md` debe reflejar esto explícitamente.

**Modo de testing de B1 (cerramos esto de entrada, §9):** Strict TDD está activo a nivel proyecto, pero B1 es **infraestructura declarativa Helm/K8s sin código de aplicación**. "Testear" en B1 significa: `helm lint` + `helm template` (validación estática), smoke test de conectividad (B1.7) como criterio de aceptación end-to-end, y `helm status = deployed` + pods `Running/Ready` sin CrashLoopBackOff. **No hay unit tests de código** porque no hay código. `sdd-apply` NO debe forzar un ciclo red-green-refactor sobre manifiestos YAML.

---

## 1. PostgreSQL 16 + pgvector vía CloudNativePG (B1.1)

### 1.1 Decisión de imagen (Q4 → ADR-017)

**Confirmado:** imagen **community CNPG** con Postgres 16 + pgvector preinstalado. El proyecto CNPG publica operand images en `ghcr.io/cloudnative-pg/postgresql`. Dos rutas técnicas viables para pgvector, decididas así:

| Ruta | Mecanismo | Cuándo |
|------|-----------|--------|
| **A — operand image + `postInitSQL` (ELEGIDA para B1)** | `imageName: ghcr.io/cloudnative-pg/postgresql:16` (la operand image community incluye el binario de pgvector) + `bootstrap.initdb.postInitSQL: CREATE EXTENSION IF NOT EXISTS vector` | B1: simple, sin pipeline de build, sin depender de CRDs de extension images (1.29+) que el operator de B0 (`~0.23.x` chart) podría no soportar |
| B — extension images (`postgresql.extensions`) | `imageName: :16-minimal-trixie` + `postgresql.extensions: [{name: pgvector, image: {reference: ghcr.io/cloudnative-pg/pgvector:<tag>}}]` | Mecanismo moderno (operator ≥1.29). Más limpio pero requiere verificar versión del operator. **Fallback documentado**, no la ruta de B1. |

> **Acción de gate al inicio del apply (R4):** confirmar el tag exacto disponible. El tag flotante `:16` resuelve a la última minor de Postgres 16 con el sistema de extensiones community. Si por reproducibilidad se quiere pin, usar el tag versionado tipo `ghcr.io/cloudnative-pg/postgresql:16.x-system-trixie` (el sufijo `-system` trae el set completo de extensiones, incluida la que da pgvector; el `-minimal` NO). **Para B1 fijamos `:16` con fallback a pin versionado `-system` si el tag flotante no trae pgvector.** El smoke test (B1.7) es el juez final: `SELECT extversion FROM pg_extension WHERE extname='vector'` debe devolver una fila.

La decisión y su rationale se formalizan en **ADR-017** (§10.2).

### 1.2 Estructura del recurso `Cluster` CR

`templates/postgres-cluster.yaml` (hoy placeholder vacío) se materializa con el CRD `postgresql.cnpg.io/v1/Cluster`. Estructura concreta para local:

```yaml
# charts/mobeats-kb/templates/postgres-cluster.yaml (esquemático, gateado por condition)
{{- if (index .Values "cloudnative-pg" "cluster" "enabled") }}
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: mobeats-kb-pg          # genera services mobeats-kb-pg-rw / -ro / -r
  labels: {{- include "mobeats-kb.labels" . | nindent 4 }}
spec:
  instances: {{ .Values "cloudnative-pg" "cluster" "instances" | default 1 }}  # 1 en local
  imageName: {{ .Values "cloudnative-pg" "cluster" "image" | quote }}          # ghcr.io/cloudnative-pg/postgresql:16

  bootstrap:
    initdb:
      database: mobeats_kb
      owner: mobeats_kb
      secret:
        name: mobeats-kb-postgres-app    # credenciales de la app (ver §5)
      postInitSQL:
        - CREATE EXTENSION IF NOT EXISTS vector;   # ← bootstrap pgvector (R4)

  storage:
    size: {{ .Values "cloudnative-pg" "cluster" "storage" "size" | default "5Gi" }}
    storageClass: {{ .Values "cloudnative-pg" "cluster" "storage" "storageClass" | default "hostpath" }}

  # enableSuperuserAccess: false  → no se expone el superuser; la app usa el owner
  # B1 local: dejamos enableSuperuserAccess:true SOLO si el smoke test necesita superuser
  # para verificar pg_extension; con owner alcanza, así que false.
  enableSuperuserAccess: false

  resources:
    requests: { cpu: "100m", memory: "256Mi" }
    limits:   { cpu: "500m", memory: "512Mi" }   # perfil minimal; full sube a 1Gi
{{- end }}
```

Notas de diseño:

- **`instances: 1` en local.** Sin réplicas/failover en Docker Desktop (single-node, RAM acotada — R3). En AWS, `values-aws.yaml` apaga el operator y apunta a RDS (ADR-011).
- **Bootstrap de pgvector.** `postInitSQL` corre **una sola vez** al crear el PGDATA (en el primer arranque del Cluster). Es idempotente por el `IF NOT EXISTS`. Si el Cluster ya existe y se quiere re-asegurar, el smoke test lo verifica (no lo re-crea).
- **`storageClass: hostpath`** en local (gotcha de B0 §4.4: datos no sobreviven a "Reset Kubernetes Cluster", solo RWO). En AWS sería `gp3`.
- **`condition` propia.** El Cluster CR se gatea con un flag NUEVO `cloudnative-pg.cluster.enabled` (no reusamos `cloudnative-pg.enabled`, que controla el sub-chart del operator). Así `values-aws.yaml` puede tener `cloudnative-pg.enabled:false` Y `cloudnative-pg.cluster.enabled:false` sin ambigüedad.

### 1.3 Conexión del backend (contrato para B2+)

CNPG genera automáticamente:

| Recurso generado por CNPG | Nombre | Uso |
|---------------------------|--------|-----|
| Service read-write (primario) | `mobeats-kb-pg-rw` | escrituras de la app (B3) |
| Service read-only (réplicas) | `mobeats-kb-pg-ro` | lecturas escalables (no aplica en local, instances:1) |
| Service read (cualquier instancia) | `mobeats-kb-pg-r` | lecturas best-effort |
| Secret de credenciales del owner | `mobeats-kb-postgres-app` | `username`/`password`/`uri`/`jdbc-uri` (basic-auth + claves de conexión) |

> El backend de B2+ recibe `DATABASE_URL` apuntando a `mobeats-kb-pg-rw.mobeats-kb-local.svc.cluster.local:5432/mobeats_kb`, leído del Secret. **El código no conoce CNPG** — habla Postgres-wire (regla de oro). El swap a RDS en B8 cambia solo el host del Secret.

---

## 2. Valkey (B1.2) — Q3 → ADR-016

### 2.1 Decisión

**Confirmado: Valkey.** Fork OSS de Redis 7.2 liderado por la **Linux Foundation**, drop-in del protocolo Redis (mismo wire protocol, mismos comandos). Resuelve Q3 (slot comentado en `Chart.yaml`). Se usa un **chart de Valkey de la comunidad/oficial, NO Bitnami** — coherente con el criterio de ADR-011 (fuentes con seguridad activa, sin `bitnamilegacy`).

Por qué Valkey y no las otras opciones del proposal:
- **(B) Redis community chart:** el chart histórico más usado era de Bitnami (mismo problema de seguridad). Valkey tiene gobernanza Linux Foundation y updates activos.
- **(C) Redis/Valkey operator (SAP valkey-operator, OT-Container-Kit):** over-engineering para un single-node local. Un operator se justifica para HA/sentinel/clustering en prod — no para dev.

> **Regla de oro:** el código de B2/B3 habla "Redis protocol" (cache + cola Arq AD-008 + blacklist JWT AD-002). Valkey responde idéntico a `PING`, `SET`, `BLPOP`, etc. El `QueuePort`/cliente Redis del backend **no se entera** de que atrás hay Valkey y no Redis. Rationale completo en **ADR-016** (§10.1).

### 2.2 Configuración

| Aspecto | Decisión local |
|---------|----------------|
| Chart | Valkey upstream/community (resolver el repo exacto en apply; ej. `oci://...` o repo de la org Valkey). Se **descomenta y reescribe** el slot Redis del `Chart.yaml` (renombrado a `valkey`, `condition: valkey.enabled`) |
| Modo | **standalone** (1 réplica, sin sentinel/cluster) |
| Persistencia | PVC `hostpath`, `size: 1Gi` — **importante:** la blacklist de JWT (B2) y la cola Arq deben sobrevivir reinicios del pod; sin persistencia se perderían tokens revocados |
| Auth | password dev en Secret `mobeats-kb-valkey` (clave `valkey-password`). `requirepass` habilitado |
| Service | `mobeats-kb-valkey` (o el nombre que genere el chart; se documenta) puerto 6379 |
| Recursos | requests `64Mi`/`50m`, limits `256Mi`/`200m` (liviano) |

> El backend recibe `REDIS_URL=redis://:<password>@mobeats-kb-valkey:6379/0` desde el Secret. Protocolo Redis → URL scheme `redis://` aunque el servidor sea Valkey.

---

## 3. OpenSearch single-node ESTABLE (B1.3) — RIESGO ALTO R1

### 3.1 Por qué crasheaba en B0 (160 restarts, CrashLoopBackOff)

El `values-local.yaml` de B0 setea `discovery.type: single-node` pero **le faltan tres cosas que OpenSearch necesita para arrancar**, y cualquiera de las tres lo tira en loop:

1. **`vm.max_map_count` insuficiente.** OpenSearch (como Elasticsearch) exige `vm.max_map_count >= 262144` en el kernel del host. El default de Linux (65530) hace que el bootstrap check **falle y mate el proceso**. En Docker Desktop el kernel es el de la VM de Docker — el valor por defecto no alcanza. **Esta es la causa #1 del CrashLoopBackOff.**
2. **JVM heap sin acotar / mal dimensionado vs `resources.limits`.** B0 puso `limits.memory: 2Gi` pero **no fijó `OPENSEARCH_JAVA_OPTS`**. OpenSearch arranca con un heap default (puede pedir ~50% de la RAM visible o un default alto) que, contra un limit de 2Gi en una máquina ya presionada (R3), provoca **OOMKill** → restart → loop.
3. **Security plugin con demo config inconsistente.** El plugin de seguridad de OpenSearch, sin credenciales/certs válidos y sin deshabilitar, aborta el arranque o queda en estado inconsistente en single-node.

### 3.2 Cómo lo estabilizamos

Config concreta en ambos values (full y minimal):

```yaml
# charts/mobeats-kb/values-local-minimal.yaml → opensearch (sección reescrita)
opensearch:
  enabled: true
  singleNode: true                 # el chart oficial setea discovery.type=single-node
  replicas: 1

  # (1) vm.max_map_count — initContainer privilegiado con sysctl (el chart oficial lo soporta)
  sysctlInit:
    enabled: true                  # ejecuta `sysctl -w vm.max_map_count=262144` en un initContainer
  # Alternativa documentada (si el initContainer privilegiado no está permitido):
  #   ajustar el setting en Docker Desktop / WSL2:  wsl -d docker-desktop sysctl -w vm.max_map_count=262144
  #   o vía ~/.wslconfig. Se documenta en docs/setup/local-k8s.md (B1.8).

  # (2) Heap acotado — COHERENTE con resources.limits (regla: heap ≈ 50% del limit, nunca > limit)
  opensearchJavaOpts: "-Xms512m -Xmx512m"   # min == max (best practice, evita resize del heap)
  resources:
    requests: { cpu: "250m", memory: "1Gi" }   # 512m heap + overhead JVM/off-heap ≈ 1Gi
    limits:   { cpu: "1",    memory: "1Gi" }    # limit == request para QoS Guaranteed, sin OOM por burst

  # (3) Security plugin — DESHABILITADO en local (dev). Sin TLS ni auth interna.
  #     B1 es local-only; el endpoint no se expone fuera del cluster.
  #     En AWS (B8) se usa AWS OpenSearch Service con su propia auth (IAM/fine-grained).
  config:
    opensearch.yml: |
      cluster.name: mobeats-kb
      network.host: 0.0.0.0
      discovery.type: single-node
      plugins.security.disabled: true     # ← clave: sin esto el plugin aborta el arranque single-node

  persistence:
    storageClass: "hostpath"
    size: 5Gi
```

> **Regla heap↔limit (la lección de R1):** `-Xmx` SIEMPRE ≤ ~50% del `resources.limits.memory`, y `limits == requests` para QoS `Guaranteed` (el pod no compite por memoria de burst y no lo matan por presión del nodo). Con `512m` de heap → `1Gi` de limit es el piso seguro (heap + metaspace + off-heap + buffers). El `values-local.yaml` full puede subir a `-Xmx1g`/`2Gi` limit; el minimal se queda en `512m`/`1Gi`.

> **`plugins.security.disabled: true`** es aceptable porque B1 es **local-only** y el servicio nunca se expone fuera del cluster (solo port-forward para Lens, §8). En AWS no usamos este chart: usamos AWS OpenSearch Service con su auth nativa (B8). Si el equipo prefiere credenciales dev en lugar de deshabilitar, se documenta como variante (admin/admin con el demo securityconfig), pero **deshabilitar es lo más simple y estable para dev**.

### 3.3 Verificación de estabilidad (criterio de cierre de R1)

El smoke test (B1.7) hace `GET /_cluster/health` y exige `status` en `green` o `yellow` (yellow es normal en single-node: réplicas no asignables, no es un error). Además: pod `Running/Ready`, `restartCount` estable (no creciente). **B1 NO se cierra hasta que OpenSearch corra sin restarts.**

---

## 4. MinIO standalone + bucket bootstrap (B1.4)

### 4.1 Mantener standalone (R2 — ya corregido en B0)

`mode: standalone` + `replicas: 1` ya está en ambos values (B0, engram #476). **Mantenerlo es no-negociable:** el default `distributed` del chart oficial levanta 16 pods → satura RAM (R3) y el post-install hook de creación de buckets bloquea el release con `context deadline exceeded` (lección de B0). El design preserva el override y lo verifica en el smoke test.

### 4.2 Bucket de bootstrap — estrategia anti-timeout

El chart oficial de MinIO soporta declarar buckets vía la clave `buckets:`, que internamente lanza un **post-install Job** (`make-bucket`) usando `mc`. El problema de B0 fue que ese mecanismo, combinado con `distributed`, **colgaba el hook** y bloqueaba el release.

**Decisión:** usar la clave `buckets:` del chart oficial (con `standalone` ya no hay 16 pods que esperar), pero **con tolerancia explícita a fallo del hook** para que NUNCA bloquee el release:

```yaml
# values-local-minimal.yaml → minio (sección ampliada)
minio:
  enabled: true
  mode: standalone
  replicas: 1
  # Credenciales desde Secret (ver §5) en lugar de plano (transición B0→B1)
  existingSecret: mobeats-kb-minio          # claves: rootUser / rootPassword
  buckets:
    - name: mobeats-kb-raw                  # raw storage (B3 ingesta)
      policy: none
      purge: false
  # Anti-timeout: el Job de creación de bucket no debe bloquear el release.
  # El chart lo corre como post-install; si el hook es lento, lo desacoplamos.
  makeBucketJob:
    securityContext: { enabled: false }
  postJob:
    annotations:
      "helm.sh/hook-delete-policy": hook-succeeded
  resources:
    requests: { memory: "128Mi" }
    limits:   { memory: "256Mi" }
  persistence:
    storageClass: "hostpath"
    size: 2Gi
```

> **Plan B documentado (si el hook `buckets:` vuelve a colgar):** un **Job post-install propio** en `templates/minio-bucket-job.yaml` con `helm.sh/hook: post-install,post-upgrade` + `hook-weight` alto + `backoffLimit` acotado + **sin `--wait` bloqueante**, que corre `mc alias set` + `mc mb --ignore-existing mobeats-kb-raw`. Controlado por nosotros, no por el chart. Esto evita repetir el `context deadline exceeded`. El smoke test verifica el bucket de todas formas, así que un fallo del hook no debe abortar el deploy — solo lo detecta el smoke.

El smoke test (B1.7) confirma el bucket con un `HEAD` S3 / `mc ls`.

---

## 5. Secrets / ConfigMaps (B1.5)

### 5.1 Qué va en Secret vs ConfigMap

| Dato | Tipo | Recurso | Clave(s) |
|------|------|---------|----------|
| Postgres owner user/password | **Secret** (`kubernetes.io/basic-auth`) | `mobeats-kb-postgres-app` | `username`, `password` (CNPG completa `uri`/`jdbc-uri`) |
| Valkey password | **Secret** | `mobeats-kb-valkey` | `valkey-password` |
| MinIO root user/password | **Secret** | `mobeats-kb-minio` | `rootUser`, `rootPassword` |
| OpenSearch admin (si NO se deshabilita security) | **Secret** | `mobeats-kb-opensearch` | `username`, `password` |
| Endpoints / hosts / puertos / nombres de bucket / db name | **ConfigMap** | `mobeats-kb-endpoints` | `DATABASE_HOST`, `REDIS_HOST`, `OPENSEARCH_HOST`, `S3_ENDPOINT`, `S3_BUCKET`, `DATABASE_NAME` |

Regla: **credenciales y tokens → Secret; topología (hosts, puertos, nombres) → ConfigMap.** El backend (B2+) monta el ConfigMap como env vars y referencia los Secrets vía `secretKeyRef`.

### 5.2 Transición B0 → B1: salir del plano

B0 dejó `rootUser`/`rootPassword` **en texto plano** dentro de `values-local.yaml` y `values-local-minimal.yaml` (líneas `minio.rootUser`/`rootPassword`). B1 **migra esto a Secrets**:

```yaml
# templates/secrets.yaml (esquemático) — generado por el chart, valores dev desde values
{{- if .Values.global.createDevSecrets }}
apiVersion: v1
kind: Secret
metadata:
  name: mobeats-kb-minio
  labels: {{- include "mobeats-kb.labels" . | nindent 4 }}
type: Opaque
stringData:
  rootUser:     {{ .Values.secrets.minio.rootUser     | default "minio-admin" }}
  rootPassword: {{ .Values.secrets.minio.rootPassword | default "minio-secret-dev" }}
---
# ... mobeats-kb-valkey, mobeats-kb-postgres-app (si no lo genera CNPG), etc.
{{- end }}
```

- En **local**: `createDevSecrets: true` → el chart genera Secrets con valores dev (siguen viniendo de values, pero ahora viven en Secrets, no inyectados en plano en cada sub-chart). Los sub-charts los consumen vía `existingSecret`.
- **Patrón preparado para B8:** en AWS, `createDevSecrets: false` y los Secrets los crea **External Secrets Operator → AWS Secrets Manager**. Los consumidores (`existingSecret: mobeats-kb-minio`) **no cambian** — solo cambia quién crea el Secret. Cero cambios en los workloads.

> **Naming:** todos los Secrets/ConfigMaps con prefijo `mobeats-kb-*`, coherente con `_helpers.tpl` y la convención de naming de B0 (§6).

> **Nota honesta de seguridad:** valores dev en plano en `values-local.yaml` siguen estando en el repo. Es **aceptable solo para local/dev** (credenciales descartables). Lo que B1 logra es el **patrón de consumo vía Secret** (`secretKeyRef`/`existingSecret`), que es lo que permite el swap a Secrets Manager en B8 sin tocar consumidores. No estamos resolviendo gestión de secretos de prod en B1 (eso es B8) — estamos dejando el contrato listo.

---

## 6. Resources + probes (B1.6)

### 6.1 Perfil de recursos (coherente con minimal / R3)

| Servicio | requests (min) | limits (min) | Nota |
|----------|----------------|--------------|------|
| Postgres (CNPG Cluster) | `100m` / `256Mi` | `500m` / `512Mi` | full: `1Gi` limit |
| Valkey | `50m` / `64Mi` | `200m` / `256Mi` | liviano |
| OpenSearch | `250m` / `1Gi` | `1` / `1Gi` | **limit == request** (QoS Guaranteed, anti-OOM R1); heap 512m |
| MinIO | — / `128Mi` | — / `256Mi` | standalone |

Suma del perfil minimal ≈ **~1.9 GB requests** de los 4 servicios → cabe en Docker Desktop con ≥8 GB asignados (R3), dejando margen para el sistema y kubelet. El full sube OpenSearch/Postgres.

### 6.2 Probes por servicio

| Servicio | Readiness | Liveness | Notas |
|----------|-----------|----------|-------|
| **Postgres** | gestionado por **CNPG** (el operator maneja probes del instance manager — no las definimos a mano) | idem | No tocar: CNPG sabe cuándo el primario está listo |
| **Valkey** | `redis-cli -a $pass PING` (exec) → `PONG` | mismo exec, period mayor | el chart suele traer probes; verificar que usen auth |
| **OpenSearch** | HTTP `GET /_cluster/health?wait_for_status=yellow&timeout=5s` en `:9200` | HTTP `GET /` en `:9200` | con security disabled, sin auth en la probe |
| **MinIO** | HTTP `GET /minio/health/ready` en `:9000` | `GET /minio/health/live` | endpoints nativos de MinIO |

> **`initialDelaySeconds` generoso en OpenSearch** (la JVM tarda en arrancar): readiness con `initialDelaySeconds: 30`, `failureThreshold: 10`. Si la probe es muy agresiva, K8s mata el pod antes de que la JVM levante → falso CrashLoop. Otra arista de R1 a cuidar.

---

## 7. Smoke test de conectividad (B1.7)

### 7.1 Diseño

Un **Job de Kubernetes** (NO un pod manual) que corre dentro del cluster, en `mobeats-kb-local`, con una imagen que tenga `psql`, `redis-cli`/`valkey-cli`, `curl` y `mc` (ej. una imagen mínima de toolbox, o pasos separados). Lee credenciales de los Secrets vía `secretKeyRef`. Verifica los 4 servicios y **falla con exit code ≠ 0** si alguno no responde.

```bash
# scripts/smoke.sh (esquemático — corre dentro del Job)
set -euo pipefail

echo "[1/4] Postgres + pgvector"
psql "$DATABASE_URL" -tAc "SELECT 1;"  # conectividad
EXT=$(psql "$DATABASE_URL" -tAc "SELECT extversion FROM pg_extension WHERE extname='vector';")
[ -n "$EXT" ] || { echo "FAIL: pgvector no instalada"; exit 1; }   # ← cierra R4
echo "  pgvector $EXT OK"

echo "[2/4] Valkey (Redis protocol)"
PONG=$(redis-cli -u "$REDIS_URL" PING)
[ "$PONG" = "PONG" ] || { echo "FAIL: Valkey no responde PING"; exit 1; }

echo "[3/4] OpenSearch"
HEALTH=$(curl -fsS "http://$OPENSEARCH_HOST:9200/_cluster/health" | grep -o '"status":"[a-z]*"')
echo "$HEALTH" | grep -Eq '"status":"(green|yellow)"' || { echo "FAIL: OpenSearch $HEALTH"; exit 1; }  # ← cierra R1

echo "[4/4] MinIO (S3 API)"
mc alias set kb "http://$S3_ENDPOINT:9000" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
mc ls "kb/$S3_BUCKET" >/dev/null || { echo "FAIL: bucket $S3_BUCKET inaccesible"; exit 1; }

echo "ALL SERVICES OK"
```

### 7.2 Invocación

- **Tarea Taskfile `task smoke`** (B1.7): aplica el Job (`kubectl apply` del manifiesto de smoke, o `helm test` si lo modelamos como `helm.sh/hook: test`), espera a que complete, y devuelve el exit code del Job.
- **Decisión: modelar el smoke como `helm test`** (Pod con annotation `helm.sh/hook: test`). Ventaja: `helm test mobeats-kb` es el invocador estándar, y queda atado al release. `task smoke` envuelve `helm test mobeats-kb -n mobeats-kb-local --logs`.
- Falla → exit ≠ 0 → `task smoke` falla → criterio de aceptación de B1 NO cumplido.

> El smoke test es el **criterio de aceptación end-to-end de B1** (reemplaza a los unit tests que no aplican, §0/§9). Es el juez de R1 (OpenSearch estable) y R4 (pgvector presente).

---

## 8. Acceso local + Lens (B1.8)

### 8.1 Port-forwards por servicio

Documentar en `docs/setup/local-k8s.md` (actualiza la guía de B0) y/o tareas Taskfile:

| Servicio | Comando | Acceso |
|----------|---------|--------|
| Postgres | `kubectl port-forward svc/mobeats-kb-pg-rw 5432:5432 -n mobeats-kb-local` | `psql` / DBeaver en `localhost:5432` |
| Valkey | `kubectl port-forward svc/mobeats-kb-valkey 6379:6379 -n mobeats-kb-local` | `redis-cli -p 6379` |
| OpenSearch | `kubectl port-forward svc/opensearch-cluster-master 9200:9200 -n mobeats-kb-local` | `curl localhost:9200/_cluster/health` / Dashboards |
| MinIO Console | `kubectl port-forward svc/mobeats-kb-minio-console 9001:9001 -n mobeats-kb-local` | UI en `localhost:9001` |

> Opcional: tarea `task forward -- <svc>` que envuelve el port-forward por nombre. Los nombres reales de service se confirman en apply (dependen de cómo nombre cada chart) y se documentan.

### 8.2 Lens

En Lens (conectado al contexto `docker-desktop`, ver B0 §4.2): namespace `mobeats-kb-local` muestra los pods de los 4 servicios, sus PVCs, y —clave para CNPG— el **CRD `Cluster`** bajo Custom Resources → `postgresql.cnpg.io`. El operator vive en `mobeats-kb-infra`. Lens permite ver logs/eventos sin `kubectl`, útil para diagnosticar el arranque de OpenSearch (R1) en tiempo real.

---

## 9. Modo de testing de B1 (explícito para sdd-apply)

Repetido acá para que `sdd-apply` y `sdd-verify` no fuercen un ciclo TDD inaplicable:

**B1 es infraestructura declarativa (Helm/K8s), sin lógica de aplicación. NO hay unit tests de código.** El "testing" de B1 es:

1. **`helm lint charts/mobeats-kb`** — validación de sintaxis/estructura del chart.
2. **`helm template ... -f values-local-minimal.yaml`** — render estático: confirma que los manifiestos (Cluster CR, Secrets, Job de smoke, etc.) se generan sin errores antes de tocar el cluster.
3. **`helm status mobeats-kb = deployed`** + `kubectl get pods` todos `Running/Ready`, `restartCount` estable (sin CrashLoopBackOff — juez de R1).
4. **`task smoke`** (helm test) — criterio de aceptación end-to-end: conectividad real a los 4 servicios + `pg_extension vector` presente + OpenSearch `green/yellow` + bucket MinIO accesible.

Strict TDD a nivel proyecto sigue activo para B3+ (código de aplicación). En B1 no aplica el red-green-refactor; el "test que falla primero" es el smoke test contra un cluster sin desplegar (falla) → se despliega → pasa. Eso ES el ciclo de B1.

---

## 10. ADRs nuevos propuestos

Formato heredado de B0: **Context / Decision / Consequences / Alternatives**. Numeración secuencial siguiendo a B0 (último: ADR-015). Contenido completo se materializa en `docs/adr/` durante el apply; acá queda definida la decisión y el rationale.

### 10.1 ADR-016 — Redis-compatible store: Valkey (no Bitnami Redis)

- **Status:** Accepted (2026-06-02)
- **Context:** B1 necesita un store compatible con el protocolo Redis para cache, cola Arq (AD-008/ADR-008) y blacklist de JWT (AD-002/ADR-002). El chart "default" histórico de Redis en K8s era el de Bitnami, que cayó en `bitnamilegacy` sin updates de seguridad (mismo problema que motivó ADR-011). Q3 quedó diferida de B0 con el slot comentado en `Chart.yaml`.
- **Decision:** **Valkey** — fork OSS de Redis 7.2 bajo la **Linux Foundation**, drop-in del protocolo Redis. Chart de la comunidad/oficial de Valkey (NO Bitnami). Modo standalone en local con persistencia.
- **Consequences:**
  - (+) Protocolo Redis idéntico → el código de B2/B3 (`QueuePort`, cliente cache, blacklist) no cambia; habla `redis://`.
  - (+) Gobernanza Linux Foundation + updates de seguridad activos → cumple el criterio no-negociable de ADR-011.
  - (+) Más liviano que un operator para single-node local.
  - (+) Swap a ElastiCache en AWS (B8) sin tocar código (Redis-wire).
  - (−) Valkey es un fork joven (post-2024); mitigado por respaldo Linux Foundation y compatibilidad de protocolo verificada por el smoke test (`PING`→`PONG`).
- **Alternatives considered:**
  - *Redis community chart:* el más usado era Bitnami (`bitnamilegacy`). Rechazado por seguridad.
  - *Redis/Valkey operator (SAP valkey-operator, OT-Container-Kit):* over-engineering para dev single-node; se justifica para HA/sentinel en prod, no en B1 local.

### 10.2 ADR-017 — Imagen Postgres+pgvector: operand image community CNPG

- **Status:** Accepted (2026-06-02)
- **Context:** El `Cluster` CR de CNPG (B1.1) necesita una imagen de Postgres 16 que incluya pgvector para los embeddings (B4). Q4 quedó diferida de B0. CNPG soporta operand images community y, en versiones recientes, extension images.
- **Decision:** **Operand image community de CNPG** `ghcr.io/cloudnative-pg/postgresql:16` (variante `-system` si se requiere pin versionado con extensiones), + `CREATE EXTENSION IF NOT EXISTS vector` vía `bootstrap.initdb.postInitSQL`. NO se construye imagen custom.
- **Consequences:**
  - (+) Cero superficie de build/mantenimiento — no hay imagen propia que parchear ni publicar.
  - (+) Updates de seguridad provistos por el proyecto CNPG (alineado con ADR-011).
  - (+) `imageName` se setea declarativamente en el Cluster CR; sin pipeline extra.
  - (−) Dependés del tag flotante `:16`; mitigado pineando al tag `-system` versionado si se requiere reproducibilidad, y el smoke test verifica `pg_extension`.
  - (−) Si la operand image no trajera el binario de pgvector, hay que caer al fallback (extension images `postgresql.extensions` con `ghcr.io/cloudnative-pg/pgvector`, operator ≥1.29) o imagen custom. Documentado como fallback, no como ruta primaria.
- **Alternatives considered:**
  - *Imagen custom (`infra/docker/postgres-pgvector/` FROM base CNPG + install pgvector):* solo se justifica si la community no publica `:16` con pgvector. Más superficie de mantenimiento. Rechazado salvo fallback.
  - *Extension images (`postgresql.extensions`):* mecanismo moderno y limpio, pero requiere operator ≥1.29 (verificar contra el chart `~0.23.x` de B0). Queda como fallback documentado.

---

## 11. Riesgos técnicos residuales

| # | Riesgo residual | Severidad | Estado tras el design |
|---|-----------------|-----------|------------------------|
| R1 | OpenSearch vuelve a CrashLoop si el initContainer de `vm.max_map_count` no tiene permisos privilegiados en Docker Desktop | Media | Mitigado: `sysctlInit.enabled:true` (initContainer); **fallback documentado** = setear `vm.max_map_count` en la VM de Docker Desktop/WSL2. El smoke test es el juez. |
| R4 | El tag `:16` no trae pgvector | Media | Mitigado: gate al inicio del apply (verificar tag) + fallback a `-system` pin / extension images; smoke test verifica `pg_extension`. |
| R-new1 | El nombre real de los Services de cada chart (Valkey, OpenSearch, MinIO) difiere del asumido → port-forwards y `REDIS_URL`/`OPENSEARCH_HOST` mal cableados | Media | Confirmar nombres reales con `helm template`/`kubectl get svc` en apply y cablear el ConfigMap `mobeats-kb-endpoints` desde ahí. |
| R-new2 | El hook `buckets:` de MinIO vuelve a colgar el release | Baja | Mitigado: standalone (sin 16 pods) + `hook-delete-policy` + **Plan B** (Job propio no-bloqueante). |
| R5 | PVCs `hostpath` huérfanos tras `helm uninstall` (CNPG `Cluster` y PVCs no se borran) | Media | Documentar reset limpio (borrar Cluster CR + PVCs a mano) en `docs/setup/local-k8s.md` (gotcha conocido de B0 §4.4). |
| R-new3 | Operator CNPG `~0.23.x` (chart de B0) no soporta `postgresql.extensions` (extension images) | Baja | Por eso B1 usa la ruta A (operand image + postInitSQL), que funciona en cualquier versión del operator. |

---

RESULT CONTRACT
- status: complete
- executive_summary: Design técnico de B1 — materializa los 4 servicios de datos sobre el scaffold de B0. Postgres 16+pgvector vía Cluster CR de CNPG (operand image community :16 + postInitSQL CREATE EXTENSION, instances:1, storage hostpath, Services -rw/-ro/-r + Secret auto-generado); Valkey standalone persistente (drop-in Redis protocol); OpenSearch single-node ESTABILIZADO (vm.max_map_count=262144 vía sysctlInit, heap -Xmx512m == 50% del limit 1Gi con QoS Guaranteed, security plugin disabled — resuelve el CrashLoop de B0); MinIO standalone + bucket mobeats-kb-raw vía buckets: con Plan B anti-timeout; Secrets/ConfigMaps mobeats-kb-* con transición del plano de B0 a Secrets (patrón listo para External Secrets→Secrets Manager en B8); probes y resources alineados al perfil minimal; smoke test como helm test (psql+SELECT vector, PING, _cluster/health, mc ls bucket) = criterio de aceptación; acceso local vía port-forward + Lens. Testing de B1 = helm lint/template + smoke + helm status=deployed, NO unit tests.
- key_decisions: (1) OpenSearch estable = vm.max_map_count + heap acotado coherente con limit (limit==request, QoS Guaranteed) + security disabled; (2) pgvector bootstrap = ruta A operand image :16 + postInitSQL (no extension images, no imagen custom) por compatibilidad con operator 0.23.x de B0.
- new_adrs: ADR-016 (Valkey, no Bitnami Redis), ADR-017 (operand image community CNPG :16 + postInitSQL para pgvector)
- artifacts: openspec/changes/bloque-1-infraestructura-k8s/design.md + engram topic_key sdd/bloque-1-infraestructura-k8s/design
- next_recommended: sdd-tasks for bloque-1-infraestructura-k8s
- risks: R1 (initContainer privilegiado para sysctl — fallback Docker Desktop), R4 (tag :16 con pgvector — gate + fallback), R-new1 (nombres reales de Services a confirmar en apply), R-new3 (extensions CRD no soportado por operator 0.23.x — por eso ruta A)
- skill_resolution: none (infra declarativa, sin skills de código aplicables)
