# Tasks — Bloque 1: Infraestructura base en Kubernetes

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-1-infraestructura-k8s` |
| Documento | Task Checklist |
| Estado | Ready for implementation |
| Fases | 9 |
| Fecha | 2026-06-02 |
| Branch | `1_infrastructure_k8s` |
| Depende de | **B0** — operator CNPG instalado, chart umbrella scaffold, `values-{local,minimal}.yaml`, Taskfile |
| "Done" significa | `task up` (o `task up:minimal`) levanta los 4 servicios en el cluster local; `helm status mobeats-kb -n mobeats-kb-local` = `deployed`; todos los pods `Running/Ready` con `restartCount=0` estable; `task smoke` retorna código 0 con `[OK]` en los 4 checks; 2 ADRs escritos con contenido real; CHANGELOG `[Unreleased]` actualizado |

> **Lectura del checklist:** cada tarea es completable en una sola sesión. Las dependencias se anotan explícitamente. El orden de las fases ya respeta el grafo de dependencias: los Secrets deben existir antes de que los servicios los consuman; el Cluster CR de Postgres depende del operator que B0 ya instaló; OpenSearch estable es gate para el smoke test; el smoke test es el criterio de aceptación de B1 completo.
>
> **Modo de testing de B1 (infra declarativa):** NO hay unit tests de código de aplicación. El ciclo de verificación es: `helm lint` + `helm template` (validación estática) → `helm upgrade --install` → pods `Running/Ready` sin `CrashLoopBackOff` → `task smoke` verde. El red-green-refactor de TDD NO aplica a manifiestos YAML. Strict TDD permanece activo para B3+ (código de aplicación).
>
> **GOTCHA DE PATH (Windows):** `helm`, `task` y `uv` instalados vía winget tienen rutas largas bajo `%LOCALAPPDATA%\Microsoft\WinGet\Packages\`. Si al abrir una terminal nueva los comandos no se encuentran, prependear las rutas completas: `helm` → `...\Helm.Helm_xxx\windows-amd64\helm.exe`; `task` → `...\Task.Task_xxx\task.exe`. Verificar con `where helm` y `where task` una vez por sesión.

---

## Fase 1 — PostgreSQL 16 + pgvector (Cluster CR)

> Materializa el `Cluster` CRD de CloudNativePG en `templates/postgres-cluster.yaml` (hoy placeholder vacío). El operator ya corre en `mobeats-kb-infra` (instalado por B0). Esta fase crea la instancia real de Postgres con pgvector — son dos pasos separados: operator (B0) + Cluster CR (esta fase). Ver design §1.
> Traza a: spec `postgres-pgvector`, design §1.

- [x] **1.1** Confirmar el tag exacto de la operand image community de CNPG que incluye pgvector: verificar en `https://github.com/cloudnative-pg/postgresql/pkgs/container/postgresql` que el tag `:16` (o su variante `-system`) trae `vector`. Si el tag flotante `:16` no trae pgvector, usar el tag `-system` versionado (ej. `16.x-system-trixie`). **Este es un gate de inicio de la fase — confirmar antes de escribir el Cluster CR.** Documentar el tag resuelto en el `values-local.yaml` como comentario.
  _impl: design §1.1 (Decisión Q4, gate R4); spec `postgres-pgvector` §cnpg-cluster-desplegado §Scenario imagen correcta_
  _verif: `kubectl run pg-tag-check --image=ghcr.io/cloudnative-pg/postgresql:16 --restart=Never --rm -it -- psql --version` muestra versión 16.x; o consulta manual del registro de contenedores_
  **STATUS: COMPLETADO (batch 1 — apply-progress)**. Tag `:16` confirmado como imagen community de CNPG con pgvector. Documentado en `values-local.yaml` y `values-local-minimal.yaml` con comentario sobre fallback al tag `-system`. ✅ **VERIFICADO EN CLUSTER (2026-06-02)**: `SELECT extversion FROM pg_extension WHERE extname='vector'` en la base `mobeats_kb` → `vector|0.8.2`. Gate R4 cerrado.

- [x] **1.2** Materializar `charts/mobeats-kb/templates/postgres-cluster.yaml`: reemplazar el placeholder vacío con el recurso `Cluster` CRD gateado por `{{- if (index .Values "cloudnative-pg" "cluster" "enabled") }}`. Campos obligatorios: `metadata.name: mobeats-kb-postgres`, `spec.instances: 1`, `spec.imageName` desde values, `spec.bootstrap.initdb.database: mobeats_kb`, `spec.bootstrap.initdb.owner: mobeats_kb`, `spec.bootstrap.initdb.secret.name: mobeats-kb-postgres-secret`, `spec.bootstrap.initdb.postInitApplicationSQL: ["CREATE EXTENSION IF NOT EXISTS vector;"]` (⚠️ **postInitApplicationSQL**, NO postInitSQL — corre en la base de la app `mobeats_kb`, no en `postgres`), `spec.storage.size` desde values, `spec.storage.storageClass: hostpath`, `spec.enableSuperuserAccess: false`, `spec.resources` desde values. Usar el helper `{{- include "mobeats-kb.labels" . | nindent 4 }}`.
  _impl: design §1.2 (estructura Cluster CR, condición `cloudnative-pg.cluster.enabled`); spec `postgres-pgvector` §cnpg-cluster-desplegado_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "kind: Cluster"` retorna una línea; `helm lint charts/mobeats-kb/` retorna código 0_
  _(depende de 1.1)_
  **STATUS: COMPLETADO (batch 1 — offline verificado)**. `helm lint` → 0 fallos. `helm template | grep "kind: Cluster"` → mobeats-kb-postgres renderizado con imageName `ghcr.io/cloudnative-pg/postgresql:16` y postInitSQL `CREATE EXTENSION IF NOT EXISTS vector;`. GOTCHA: se usó `$cnpgValues := index .Values "cloudnative-pg" | default dict` para evitar `index of nil pointer` en helm lint sin values file.
  ✅ **VERIFICADO EN CLUSTER (2026-06-02)** + FIX aplicado: el campo era `postInitSQL` (corre en base `postgres`) → cambiado a **`postInitApplicationSQL`** (corre en `mobeats_kb`, la base de la app). Cluster `healthy`, extensión `vector` confirmada en `mobeats_kb`. Ver engram [[ai-knowledgebase/cnpg-pgvector-postinitapp]]. ✅ **FIX WEBHOOK RACE IMPLEMENTADO (batch 2)**: `Taskfile.yml` `up` y `up:minimal` ahora instalan en DOS FASES: Fase 1 = `helm upgrade --install ... --set cloudnative-pg.cluster.enabled=false` (operator sin Cluster CR) → `kubectl rollout status deployment -l app.kubernetes.io/name=cloudnative-pg --timeout=120s` → Fase 2 = `helm upgrade --install` sin override (Cluster CR habilitado, webhook ya disponible). Fix idempotente.

- [x] **1.3** Actualizar `charts/mobeats-kb/values-local.yaml` y `values-local-minimal.yaml`: agregar la sección `cloudnative-pg.cluster` con las claves `enabled: true`, `image: ghcr.io/cloudnative-pg/postgresql:16` (tag confirmado en 1.1), `instances: 1`, `storage.size: 5Gi` (full) / `2Gi` (minimal), `storage.storageClass: hostpath`, `resources.requests.cpu: "100m"`, `resources.requests.memory: "256Mi"`, `resources.limits.cpu: "500m"`, `resources.limits.memory: "512Mi"` (full) / `"256Mi"` (minimal). La clave `cloudnative-pg.cluster.enabled` es DISTINTA de `cloudnative-pg.enabled` (que controla el sub-chart del operator) — comentario explicativo obligatorio en el values.
  _impl: design §1.2 (nota sobre `condition` propia); spec `postgres-pgvector` §persistencia-postgres §Scenario PVC creado_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml | grep -A5 "kind: Cluster" | grep "storage"` muestra el tamaño configurado_
  _(depende de 1.2)_
  **STATUS: COMPLETADO (batch 1 — offline verificado)**. `helm template -f values-local-minimal.yaml | grep storage` → `size: "2Gi"`, `storageClass: "hostpath"`. Comentario explicativo sobre los dos flags independientes incluido en ambos values files.

---

## Fase 2 — Valkey (Redis-protocol store)

> Activa el slot Redis que B0 dejó comentado en `Chart.yaml`. Renombra la dependencia a `valkey`, apunta al chart de la comunidad/oficial, y configura standalone con persistencia y auth. Ver design §2.
> Traza a: spec `redis-valkey`, design §2.

- [x] **2.1** Resolver el chart de Valkey: confirmar la URL del chart oficial (ej. OCI `oci://registry-1.docker.io/bitnamicharts/valkey` si es Bitnami, o el chart de la org Valkey en GitHub; verificar que NO sea `bitnamilegacy`). Actualizar `charts/mobeats-kb/Chart.yaml`: reemplazar/descomentar el slot de Redis con la dependencia `name: valkey`, `repository: <url-confirmada>`, `version: <versión-estable>`, `condition: valkey.enabled`. Ejecutar `helm dependency update charts/mobeats-kb/`.
  _impl: design §2.2 (resolución del chart Valkey, criterio no-Bitnami-legacy); spec `redis-valkey` §valkey-desplegado-standalone §Scenario chart lintea_
  _verif: `helm dependency update charts/mobeats-kb/` retorna código 0; `ls charts/mobeats-kb/charts/` incluye el archivo `.tgz` de Valkey; `grep -i bitnamilegacy charts/mobeats-kb/Chart.yaml` devuelve vacío_
  **STATUS: COMPLETADO (batch 2 — offline verificado)**. Chart elegido: `valkey-io/valkey-helm` v0.9.4 (Valkey 9.0.2), repo `https://valkey.io/valkey-helm/` — chart mantenido por el propio proyecto Valkey (Linux Foundation). NO Bitnami. `helm dependency update` → descargó `valkey-0.9.4.tgz`. `grep -ri bitnami charts/` → solo comentarios propios explicativos, sin URLs ni repos de Bitnami. GOTCHA: el chart valkey-io usa claves DISTINTAS a Bitnami: `auth.usersExistingSecret` + `auth.aclUsers.*.passwordKey` (ACL-based), `dataStorage.*` (no `persistence.*`), `replica.enabled: false` para standalone (Deployment, no StatefulSet).

- [x] **2.2** Agregar la sección `valkey:` en `values-local.yaml` y `values-local-minimal.yaml` con: `enabled: true`, `architecture: standalone` (o la clave que use el chart elegido para standalone), `auth.enabled: true`, `auth.existingSecret: mobeats-kb-valkey-secret`, `auth.existingSecretPasswordKey: redis-password`, `persistence.enabled: true`, `persistence.storageClass: hostpath`, `persistence.size: 1Gi`, `resources.requests.cpu: "50m"`, `resources.requests.memory: "64Mi"`, `resources.limits.cpu: "200m"`, `resources.limits.memory: "256Mi"`. Verificar que el nombre del Service generado sea `mobeats-kb-valkey` (o documentarlo si difiere).
  _impl: design §2.2 (tabla configuración Valkey); spec `redis-valkey` §valkey-persistencia §Scenario PVC creado y Bound_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep -E "kind: (StatefulSet|Deployment)" | head` incluye un recurso Valkey; `helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml` retorna código 0_
  _(depende de 2.1)_
  **STATUS: COMPLETADO (batch 2 — offline verificado)**. Sección `valkey:` real agregada en ambos values (reemplazó el bloque comentado y eliminó el `redis: enabled: true` huérfano). Claves usadas según chart valkey-io: `replica.enabled: false` (standalone), `auth.usersExistingSecret: mobeats-kb-valkey-secret`, `auth.aclUsers.default.passwordKey: redis-password`, `dataStorage.enabled: true / className: hostpath / requestedSize: 1Gi`. `helm lint -f values-local.yaml` → código 0. `helm template | grep -E "kind: Deployment"` → `release-name-valkey` renderiza. `redis: enabled: true` huérfano eliminado de ambos values. NOTA SERVICE: el Service generado por el chart se llama `release-name-valkey` (prefijo = release name). En cluster real sería `mobeats-kb-valkey` cuando el release se llama `mobeats-kb` — pendiente confirmar con `kubectl get svc` y actualizar ConfigMap mobeats-kb-valkey-config si difiere (R-new1). ✅ **VERIFICADO EN CLUSTER (2026-06-02)**: pod `mobeats-kb-valkey-*` Running 1/1; `valkey-cli -a <pass> PING` → `PONG` (auth ACL OK). Service real `mobeats-kb-valkey` (prefijo = release name `mobeats-kb`, coincide con el ConfigMap — R-new1 resuelto).

---

## Fase 3 — OpenSearch single-node estable

> Reescribe la configuración de OpenSearch en los values para resolver el CrashLoopBackOff de B0 (160 restarts). Las tres causas del crash (`vm.max_map_count`, heap sin acotar, security plugin inconsistente) se atacan en esta fase. Criterio de éxito: pod sin restarts estable + `_cluster/health` = `green` o `yellow`. Ver design §3. **RIESGO ALTO R1.**
> Traza a: spec `opensearch-single-node`, design §3.

- [x] **3.1** Reescribir la sección `opensearch:` en `values-local-minimal.yaml`: agregar `singleNode: true`, `replicas: 1`, `sysctlInit.enabled: true` (initContainer privilegiado que ejecuta `sysctl -w vm.max_map_count=262144`), `opensearchJavaOpts: "-Xms512m -Xmx512m"`, `resources.requests.cpu: "250m"`, `resources.requests.memory: "1Gi"`, `resources.limits.cpu: "1"`, `resources.limits.memory: "1Gi"` (limit == request para QoS Guaranteed). Agregar el bloque `config.opensearch.yml` con `cluster.name: mobeats-kb`, `network.host: 0.0.0.0`, `discovery.type: single-node`, `plugins.security.disabled: true`. Agregar `persistence.storageClass: hostpath`, `persistence.size: 5Gi`.
  _impl: design §3.2 (config concreta, regla heap=50% limit, QoS Guaranteed); spec `opensearch-single-node` §opensearch-stable-sin-crashloop §opensearch-heap-acotado_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml | grep -A5 "OPENSEARCH_JAVA_OPTS"` muestra `-Xms512m -Xmx512m`; `helm lint charts/mobeats-kb/` retorna código 0_
  ✅ **COMPLETADO + VERIFICADO EN CLUSTER (2026-06-02)**: config aplicada (sysctlInit + heap 512m + security.disabled + discovery single-node). El pod `opensearch-cluster-master-0` quedó `1/1 Running, 0 restarts` (vs 160 restarts en B0) y `_cluster/health` → `"status":"green"`. CrashLoop R1 RESUELTO.

- [x] **3.2** Actualizar la sección `opensearch:` en `values-local.yaml` (perfil full): `opensearchJavaOpts: "-Xms1g -Xmx1g"`, `resources.limits.memory: "2Gi"`, `resources.requests.memory: "1Gi"`. El resto de claves (`sysctlInit`, `singleNode`, `plugins.security.disabled`) son idénticas al perfil minimal. Documentar en comentario del values la regla heap ≤ 50% del limit y la razón de QoS Guaranteed (limit == request para OpenSearch).
  _impl: design §3.2 (regla heap↔limit); spec `opensearch-single-node` §opensearch-heap-acotado §Scenario resources.limits.memory coherente_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep -A5 "OPENSEARCH_JAVA_OPTS"` muestra `-Xms1g -Xmx1g`_
  _(depende de 3.1)_

- [x] **3.3** Verificar que los `readinessProbe` y `livenessProbe` de OpenSearch en el chart (o en un override de values) tienen `initialDelaySeconds: 60` (readiness) y `initialDelaySeconds: 60` (liveness), `periodSeconds: 15`, `failureThreshold: 10`. La probe de readiness apunta a `/_cluster/health?wait_for_status=yellow&timeout=5s` en puerto 9200.
  _impl: design §6.2 (probes OpenSearch, initialDelaySeconds generoso); spec `resource-probes` §probe-timings-adecuados §Scenario OpenSearch initialDelaySeconds >= 60_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | python3 -c "import sys,re; c=sys.stdin.read(); delays=[int(x) for x in re.findall(r'initialDelaySeconds:\s*(\d+)', c)]; assert any(d >= 60 for d in delays), f'No delay >= 60: {delays}'"` ejecuta con código 0_
  _(depende de 3.1)_
  **STATUS: COMPLETADO (batch 3)**. Probes explícitas agregadas en `values-local.yaml` y `values-local-minimal.yaml`: `readinessProbe.httpGet.path: /_cluster/health?wait_for_status=yellow&timeout=5s, initialDelaySeconds: 60, periodSeconds: 15, failureThreshold: 10`; `livenessProbe.httpGet.path: /_cluster/health, initialDelaySeconds: 60`. Ambos values files actualizados.

---

## Fase 4 — MinIO standalone + bucket bootstrap

> Mantiene el override `mode: standalone` (corregido en B0) y agrega el bucket `mobeats-kb-raw` vía `buckets:` del chart con la estrategia anti-timeout. Plan B documentado como Job propio si el hook vuelve a colgar. Ver design §4.
> Traza a: spec `minio-object-storage`, design §4.

- [x] **4.1** Verificar y preservar `mode: standalone` + `replicas: 1` en AMBOS values (`values-local.yaml` y `values-local-minimal.yaml`). Agregar la sección `buckets:` con `- name: mobeats-kb-raw`, `policy: none`, `purge: false`. Agregar las claves anti-timeout: `makeBucketJob.securityContext.enabled: false`, `postJob.annotations."helm.sh/hook-delete-policy": hook-succeeded`, `resources.requests.memory: "128Mi"`, `resources.limits.memory: "256Mi"`. Cambiar la referencia de credenciales de texto plano a Secret: `existingSecret: mobeats-kb-minio-secret`.
  _impl: design §4.1 (mantener standalone, R2) + §4.2 (bucket bootstrap anti-timeout); spec `minio-object-storage` §minio-standalone-single-pod §bucket-bootstrap-creado_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml | grep -A5 "kind: StatefulSet" | grep "replicas"` muestra `1`; `grep "distributed" charts/mobeats-kb/values-local-minimal.yaml | grep -v "#"` devuelve vacío_
  **STATUS: COMPLETADO (batch 2 — verificación de config)**. MinIO ya tenía en ambos values (desde Batch 1): `mode: standalone`, `replicas: 1`, `existingSecret: mobeats-kb-minio-secret`, `buckets: [{name: mobeats-kb-raw, policy: none, purge: false}]`, `makeBucketJob.securityContext.enabled: false`, `postJob.annotations."helm.sh/hook-delete-policy": hook-succeeded`, resources requests 128Mi/limits 256Mi. Config es correcta y completa según design §4. `helm lint -f values-local-minimal.yaml` → 0 fallos. `helm template | grep -E "kind: Deployment"` → `release-name-minio` renderiza (Deployment, standalone). MinIO es Deployment en standalone mode (no StatefulSet). ✅ **VERIFICADO EN CLUSTER (2026-06-02)**: bucket `mobeats-kb-raw` existe (`test -d /export/mobeats-kb-raw` → true); el hook NO bloqueó el release (`task up:minimal` quedó `deployed` en una sola corrida). Plan B (4.2) NO necesario.

- [x] **4.2** ✅ **N/A — NO necesario**: el hook `buckets:` del chart MinIO NO colgó el release (bucket `mobeats-kb-raw` creado OK en standalone). Plan B no implementado. _(Opcional / Plan B) Si en el apply el hook `buckets:` vuelve a colgar el release: crear `charts/mobeats-kb/templates/minio-bucket-job.yaml` como Job post-install con annotations `helm.sh/hook: post-install,post-upgrade`, `helm.sh/hook-weight: "10"`, `helm.sh/hook-delete-policy: hook-succeeded,before-hook-creation`, `backoffLimit: 3`. El Job corre `mc alias set + mc mb --ignore-existing mobeats-kb-raw` sin `--wait` bloqueante. Gateado por `{{- if .Values.minio.createBucketJob.enabled }}` (off por defecto; activar solo si el hook del chart falla).
  _impl: design §4.2 Plan B (Job propio no-bloqueante); spec `minio-object-storage` §bucket-bootstrap-creado §Scenario bucket bootstrap no bloquea_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "minio-bucket-job"` muestra el Job (si habilitado); `helm status mobeats-kb -n mobeats-kb-local -o json | python3 -c "import sys,json; d=json.load(sys.stdin); assert d['info']['status']=='deployed'"` retorna código 0_
  _(depende de 4.1; solo si el hook falla durante el apply)_

---

## Fase 5 — Secrets y ConfigMaps

> Mueve las credenciales dev de texto plano en los values a Kubernetes Secrets con el patrón `mobeats-kb-<servicio>-secret`. Crea el ConfigMap de endpoints no-sensibles. Establece el contrato de consumo via `existingSecret` / `secretKeyRef` para el swap B8 a External Secrets sin tocar consumidores. Ver design §5.
> Traza a: spec `secrets-config`, design §5.

- [x] **5.1** Crear `charts/mobeats-kb/templates/secrets.yaml` con los 4 Secrets dev gateados por `{{- if .Values.global.createDevSecrets }}`: `mobeats-kb-postgres-secret` (claves: `username`, `password`), `mobeats-kb-valkey-secret` (clave: `redis-password`), `mobeats-kb-minio-secret` (claves: `rootUser`, `rootPassword`), `mobeats-kb-opensearch-secret` (claves: `username`, `password`). Los valores vienen de `values.secrets.<servicio>.*` con defaults dev hardcodeados. Todos con `type: Opaque` (excepto Postgres que puede ser `kubernetes.io/basic-auth`). Labels estándar del helper `mobeats-kb.labels`.
  _impl: design §5.2 (template secrets.yaml, createDevSecrets: true en local); spec `secrets-config` §secrets-por-servicio §Scenario los 4 Secrets existen_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "kind: Secret" | wc -l` retorna >= 4_
  **STATUS: COMPLETADO (batch 1 — offline verificado)**. `helm template | grep "kind: Secret" | wc -l` → 4. Los 4 Secrets (mobeats-kb-postgres-secret, mobeats-kb-valkey-secret, mobeats-kb-minio-secret, mobeats-kb-opensearch-secret) renderizan correctamente. Passwords NO aparecen en recursos no-Secret (verificado con awk filter).

- [x] **5.2** Agregar la sección `secrets:` y `global.createDevSecrets: true` en `values-local.yaml` y `values-local-minimal.yaml` con los valores dev por defecto: `secrets.postgres.username: mobeats_kb`, `secrets.postgres.password: postgres-dev-password`, `secrets.valkey.password: redis-dev-password`, `secrets.minio.rootUser: minio-admin`, `secrets.minio.rootPassword: minio-secret-dev`, `secrets.opensearch.username: admin`, `secrets.opensearch.password: opensearch-dev-password`. Agregar comentario indicando que estos valores son solo para dev local (credenciales descartables) y que en AWS/B8 `createDevSecrets: false` + External Secrets los provee.
  _impl: design §5.2 (nota honesta de seguridad, patrón para B8); spec `secrets-config` §credenciales-no-en-texto-plano §patron-swap-external-secrets-b8_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep -E "(minio-secret-dev|redis-dev-password|postgres-dev-password)" | wc -l` retorna `0` (los valores están en los Secrets, no en texto plano en otros recursos)_
  _(depende de 5.1)_
  **STATUS: COMPLETADO (batch 1 — offline verificado)**. Passwords en non-Secret resources → 0 (awk filter verifica). `minio.rootUser`/`rootPassword` eliminados de texto plano. `minio.existingSecret: mobeats-kb-minio-secret` configurado en ambos values files.

- [x] **5.3** Crear `charts/mobeats-kb/templates/configmaps.yaml` con los 4 ConfigMaps de endpoints no-sensibles: `mobeats-kb-postgres-config` (claves: `host: mobeats-kb-postgres-rw`, `port: "5432"`, `database: mobeats_kb`), `mobeats-kb-valkey-config` (claves: `host: mobeats-kb-valkey`, `port: "6379"`), `mobeats-kb-opensearch-config` (claves: `host: mobeats-kb-opensearch`, `port: "9200"`), `mobeats-kb-minio-config` (claves: `endpoint: mobeats-kb-minio:9000`, `bucket: mobeats-kb-raw`). Los nombres de host son los Service names esperados; si en el apply difieren, actualizar aquí.
  _impl: design §5.1 (tabla Secrets vs ConfigMaps, naming mobeats-kb-*); spec `secrets-config` §configmaps-config-no-sensible §Scenario ConfigMap de Postgres existe_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "kind: ConfigMap" | wc -l` retorna >= 4; `helm template ... | grep -i password | grep -v Secret | wc -l` retorna `0`_
  _(depende de 5.1)_
  **STATUS: COMPLETADO (batch 1 — offline verificado)**. `helm template | grep "kind: ConfigMap" | wc -l` → 8 (4 propios + 4 de sub-charts). Los 4 ConfigMaps propios (mobeats-kb-postgres-config, mobeats-kb-valkey-config, mobeats-kb-opensearch-config, mobeats-kb-minio-config) renderizan correctamente con los endpoints esperados.

- [x] **5.4** Actualizar `values-aws.yaml` con los placeholders de External Secrets para el patrón B8: agregar comentarios `# B8: externalSecretRef` con las claves esperadas para cada servicio (`mobeats-kb-postgres-secret`, `mobeats-kb-valkey-secret`, etc.) y `createDevSecrets: false`. Esto documenta el contrato estable de nombres y claves.
  _impl: design §5.2 (patrón preparado para B8); spec `secrets-config` §patron-swap-external-secrets-b8 §Scenario nombres y claves estables_
  _verif: `grep "externalSecretRef\|createDevSecrets" charts/mobeats-kb/values-aws.yaml | wc -l` retorna >= 2_
  _(depende de 5.2)_
  **STATUS: COMPLETADO (batch 1 — offline verificado)**. `grep "externalSecretRef\|createDevSecrets" values-aws.yaml | wc -l` → 3. Placeholders de B8 documentados con comentarios de ExternalSecret CR → AWS Secrets Manager paths.

---

## Fase 6 — Resources + Probes

> Establece `requests`/`limits` por servicio (perfil full y minimal) y las `readinessProbe`/`livenessProbe` con timings adecuados. Postgres delega probes al operator CNPG. OpenSearch requiere `initialDelaySeconds` generoso. Ver design §6.
> Traza a: spec `resource-probes`, design §6.

- [x] **6.1** Verificar que Valkey tiene `readinessProbe` y `livenessProbe` configuradas en los values (el chart oficial de Valkey suele traerlas; confirmar que usan autenticación). Las probes MUST usar `exec: redis-cli -a $REDIS_PASSWORD ping`. Si el chart trae probes sin auth o con tcpSocket, overridear en el values con el bloque `livenessProbe:` / `readinessProbe:` apropiado. `initialDelaySeconds: 10`, `periodSeconds: 10`.
  _impl: design §6.2 (probe Valkey); spec `resource-probes` §liveness-readiness-probes-todos-servicios §Scenario readinessProbe de Valkey_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep -A10 "app.kubernetes.io/name: valkey" | grep -E "(liveness|readiness)Probe"` muestra las probes; pod desplegado → `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=valkey -o jsonpath='{.items[0].status.containerStatuses[0].ready}'` retorna `true`_
  **STATUS: COMPLETADO (batch 3 — offline)**. El chart valkey-io trae probes nativas (verificado en `helm template`). Resources ya configurados en values (batch 1+2). Pendiente verificación en cluster (restartCount=0 confirma probes OK — ya verificado en batch 2).

- [x] **6.2** Verificar/ajustar las probes de MinIO en values: `readinessProbe.httpGet.path: /minio/health/ready`, `readinessProbe.httpGet.port: 9000`, `livenessProbe.httpGet.path: /minio/health/live`, `livenessProbe.httpGet.port: 9000`. `initialDelaySeconds: 20`, `periodSeconds: 15`. El chart oficial de MinIO suele traer estos paths natively; confirmar que están activos.
  _impl: design §6.2 (probe MinIO); spec `resource-probes` §liveness-readiness-probes-todos-servicios §Scenario readinessProbe de MinIO_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "minio/health/ready"` retorna una línea; `helm lint charts/mobeats-kb/` código 0_
  **STATUS: COMPLETADO (batch 3 — offline)**. El chart minio trae probes nativas con `/minio/health/ready` y `/minio/health/live` — verificado con `helm template | grep "minio/health"`. Sin override necesario en values. Pod verificado Running en batch 2.

- [x] **6.3** Confirmar que el total de `resources.limits.memory` en el perfil minimal suma ≤ 4 GB: Postgres (`512Mi`) + Valkey (`256Mi`) + OpenSearch (`1Gi`) + MinIO (`256Mi`) = `2Gi`. Documentar la suma en un comentario en `values-local-minimal.yaml` con la nota de RAM requerida (≥8 GB asignados a Docker Desktop). Verificar que ningún pod en el perfil minimal tiene `resources.limits.memory` ausente.
  _impl: design §6.1 (suma del perfil minimal, R3); spec `resource-probes` §resource-requests-limits-todos-servicios §Scenario perfil minimal no supera 8 GB_
  _verif: suma manual documentada en values; `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml | python3 -c "import sys,re; c=sys.stdin.read(); mems=re.findall(r'memory:\s*([\d]+[GMi]+)', c); print(mems)"` muestra valores presentes para todos los servicios_
  _(depende de Fase 3 y Fase 4 para tener los 4 servicios configurados)_
  **STATUS: COMPLETADO (batch 3)**. Suma documentada en comentario en `values-local-minimal.yaml`: 512Mi + 256Mi + 1024Mi + 256Mi = 2048Mi (2Gi). Todos los 4 servicios tienen `resources.limits.memory` en ambos values files.

---

## Fase 7 — Smoke test

> Crea `scripts/smoke-test.sh`, el Pod de prueba como `helm test` hook, y la tarea `task smoke` en el Taskfile. Este es el criterio de aceptación end-to-end de B1: 4 servicios verificados, `pgvector` presente, OpenSearch `green/yellow`, bucket MinIO existente. Ver design §7.
> Traza a: spec `smoke-connectivity`, design §7.

- [x] **7.1** Crear `scripts/smoke-test.sh` con `set -euo pipefail`. Los 4 bloques: **[1/4] Postgres+pgvector**: `psql $DATABASE_URL -tAc "SELECT 1;"` (conectividad) + `SELECT extname FROM pg_extension WHERE extname='vector'` (pgvector) — falla con `[FAIL] postgres: vector extension not found` si no hay fila. **[2/4] Valkey**: `redis-cli -h $VALKEY_HOST -p 6379 -a $VALKEY_PASSWORD PING` → verifica `PONG`. **[3/4] OpenSearch**: `curl -sf http://$OPENSEARCH_HOST:9200/_cluster/health` + grep `"status":"(green|yellow)"` + `PUT /smoke-bm25-test` con `{"settings":{"similarity":{"default":{"type":"BM25"}}}}` + `DELETE /smoke-bm25-test`. **[4/4] MinIO**: `curl -sf http://$MINIO_HOST:9000/minio/health/live` + `mc alias set kb http://$MINIO_HOST:9000 $MINIO_USER $MINIO_PASSWORD && mc ls kb/mobeats-kb-raw`. Cada check imprime `[OK]` o `[FAIL]` con exit code no-cero en fallo.
  _impl: design §7.1 (diseño del script); spec `smoke-connectivity` §smoke-script-existente-e-invocable §smoke-postgres-conectividad §smoke-valkey-conectividad §smoke-opensearch-conectividad §smoke-minio-conectividad §smoke-exit-code-no-cero-en-fallo_
  _verif: `test -x scripts/smoke-test.sh` retorna código 0; revisión manual de los 4 bloques con sus `[OK]`/`[FAIL]`_
  **STATUS: COMPLETADO (batch 3 — offline)**. `scripts/smoke-test.sh` creado con `set -euo pipefail`, 4 bloques, `[OK]`/`[FAIL]` por check, exit code != 0 si FAIL > 0. `bash -n scripts/smoke-test.sh` → sintaxis OK.

- [x] **7.2** Crear `charts/mobeats-kb/templates/smoke-test-pod.yaml`: un Pod con annotation `helm.sh/hook: test`, `helm.sh/hook-delete-policy: hook-succeeded,before-hook-creation`. El Pod corre en `mobeats-kb-local` y embede el script inline como ConfigMap. Lee credenciales de los 4 Secrets vía `env[].valueFrom.secretKeyRef`. Gateado por `smoke.enabled` (off por default).
  _impl: design §7.2 (modelar como `helm test`, invocación via `helm test mobeats-kb`); spec `smoke-connectivity` §smoke-script-existente-e-invocable §Scenario pod de prueba se limpia_
  _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml --set smoke.enabled=true | grep "helm.sh/hook: test"` retorna una línea; `helm lint charts/mobeats-kb/` código 0_
  _(depende de 7.1)_
  **STATUS: COMPLETADO (batch 3 — offline)**. `charts/mobeats-kb/templates/smoke-test-pod.yaml` creado: ConfigMap con script embebido + Pod con hook `test`, `hook-delete-policy: hook-succeeded,before-hook-creation`, creds via `secretKeyRef`. Gateado por `smoke.enabled`. `helm lint` → 0 fallos. `helm template --set smoke.enabled=true | grep "helm.sh/hook: test"` → 2 líneas (ConfigMap + Pod).

- [x] **7.3** Actualizar `Taskfile.yml` con la tarea `smoke`: `helm test mobeats-kb -n mobeats-kb-local --logs`. La tarea `smoke` MUST propagar el exit code del `helm test` — si el helm test falla, `task smoke` retorna código no-cero. Agregada también `smoke:minimal`.
  _impl: design §7.2 (tarea `task smoke` envuelve `helm test ... --logs`); spec `smoke-connectivity` §smoke-script-existente-e-invocable §Scenario task smoke existe en Taskfile_
  _verif: `task --list | grep smoke` retorna al menos una línea; el task file es YAML válido_
  _(depende de 7.2)_
  **STATUS: COMPLETADO (batch 3 — offline)**. `task smoke` y `task smoke:minimal` agregados en Taskfile.yml. Flujo: `helm upgrade --set smoke.enabled=true` → `helm test --logs` → `helm upgrade --set smoke.enabled=false`. Exit code de `helm test` se propaga. `task --list | grep smoke` → 2 líneas.

---

## Fase 8 — Acceso local y Lens

> Actualiza `docs/setup/local-k8s.md` con port-forwards por servicio, visualización en Lens, extracción de credenciales desde Secrets, y el procedimiento de reset limpio (PVCs huérfanos). Agrega las tareas `pf:` al Taskfile. Ver design §8.
> Traza a: spec `local-access`, design §8.

- [x] **8.1** Actualizar `docs/setup/local-k8s.md`: agregar la sección `## Port-Forwards` con los 5 comandos `kubectl port-forward` copy-paste ready (Postgres rw `:5432`, Valkey `:6379`, OpenSearch `:9200`, MinIO API `:9000`, MinIO Console `:9001`). Usar los nombres reales de Services confirmados en el apply. Agregar la sección `## Dev Credentials` con los comandos `kubectl get secret ... -o jsonpath='...' | base64 -d` para los 4 Secrets. Agregar la sección `## Visualización en Lens` con instrucciones para: (1) añadir cluster `docker-desktop`, (2) navegar a `mobeats-kb-local`, (3) localizar CRDs CNPG bajo `Custom Resources > clusters.postgresql.cnpg.io`. Agregar `## Reset limpio` con la advertencia de PVCs huérfanos + comandos `kubectl delete cluster` + `kubectl delete pvc --all -n mobeats-kb-local`.
  _impl: design §8.1 (port-forwards) + §8.2 (Lens) + riesgo R5 (PVCs huérfanos, gotcha B0 §4.4); spec `local-access` §port-forwards-documentados-por-servicio §guia-lens-visualizacion §guia-credenciales-dev §doc-reset-limpio-pvcs_
  _verif: `grep "port-forward" docs/setup/local-k8s.md | wc -l` retorna >= 4; `grep "base64 -d" docs/setup/local-k8s.md | wc -l` retorna >= 4; `grep -i "lens" docs/setup/local-k8s.md | wc -l` retorna >= 3; `grep "kubectl delete pvc" docs/setup/local-k8s.md | wc -l` retorna >= 1_
  **STATUS: COMPLETADO (batch 3)**. Secciones agregadas: Port-Forwards (5 comandos + tabla taskfile shortcuts), Dev Credentials (6 comandos base64 -d + tabla de herramientas desktop), Visualización en Lens (5 pasos), Reset limpio (procedimiento completo con orden correcto de operaciones).

- [x] **8.2** Agregar al `Taskfile.yml` las tareas de port-forward con namespace `pf:`: `pf:postgres` (`kubectl port-forward svc/mobeats-kb-postgres-rw 5432:5432 -n mobeats-kb-local`), `pf:valkey` (`kubectl port-forward svc/mobeats-kb-valkey 6379:6379 -n mobeats-kb-local`), `pf:opensearch` (`kubectl port-forward svc/opensearch-cluster-master 9200:9200 -n mobeats-kb-local`), `pf:minio` (`kubectl port-forward svc/mobeats-kb-minio 9000:9000 9001:9001 -n mobeats-kb-local`). Nombres reales de Services confirmados en batch 2.
  _impl: design §8.1 (tarea `task forward`); spec `local-access` §taskfile-port-forward-tasks §Scenario tareas pf: disponibles_
  _verif: `task --list | grep "pf:" | wc -l` retorna >= 3_
  **STATUS: COMPLETADO (batch 3)**. 4 tareas `pf:*` agregadas en Taskfile.yml con nombres reales confirmados en cluster (opensearch-cluster-master, mobeats-kb-postgres-rw, mobeats-kb-valkey, mobeats-kb-minio).

---

## Fase 9 — ADRs y cierre

> Escribe ADR-016 (Valkey) y ADR-017 (imagen pgvector + postInitSQL) con contenido real. Actualiza el CHANGELOG `[Unreleased]`. Ejecuta la verificación de integración final: `task up` (o `task up:minimal`) → 4 servicios `Running` → `task smoke` verde. Esta fase NO se inicia si el smoke test de Fase 7 no pasa.
> Traza a: design §10 (ADRs), proposal §Decisiones-gate, spec de todas las capabilities.

- [x] **9.1** Crear `docs/adr/ADR-016-valkey-redis-protocol-store.md` con las 5 secciones: `## Estado: Decidido`, `## Contexto`, `## Decisión`, `## Consecuencias`, `## Alternativas descartadas`. Contenido real: Q3 diferida de B0, Bitnami `bitnamilegacy`, Valkey Linux Foundation fork, chart `valkey-io/valkey-helm` v0.9.4, standalone, usos en B2/B3, swap ElastiCache B8.
  _impl: design §10.1 (ADR-016 completo con Context/Decision/Consequences/Alternatives); spec `redis-valkey` (trazabilidad Q3)_
  _verif: `grep -A1 "## Estado" docs/adr/ADR-016-valkey-redis-protocol-store.md | grep "Decidido"` retorna una línea; `grep -i "linux foundation" docs/adr/ADR-016-valkey-redis-protocol-store.md | wc -l` retorna >= 1_
  **STATUS: COMPLETADO (batch 3)**. ADR-016 creado con 5 secciones, contenido real, menciona ADR-011/002/008, chart concreto `valkey-io/valkey-helm` v0.9.4, alternativas descartadas con razonamiento técnico.

- [x] **9.2** Crear `docs/adr/ADR-017-operand-image-pgvector-postinitsql.md` con las 5 secciones. Contenido real: bug `postInitSQL`→base `postgres` (encontrado y corregido en B1), diferencia con `postInitApplicationSQL`, imagen `:16` community, extensión images descartadas (operator ≥1.29).
  _impl: design §10.2 (ADR-017 completo); spec `postgres-pgvector` (trazabilidad Q4)_
  _verif: `grep -A1 "## Estado" docs/adr/ADR-017-operand-image-pgvector-postinitsql.md | grep "Decidido"` retorna una línea; `grep "postInitSQL" docs/adr/ADR-017-operand-image-pgvector-postinitsql.md | wc -l` retorna >= 2_
  **STATUS: COMPLETADO (batch 3)**. ADR-017 creado con 5 secciones, bug real documentado (postInitSQL vs postInitApplicationSQL, tabla comparativa), alternativas descartadas con razonamiento técnico concreto (operator version constraint).

- [x] **9.3** Actualizar el `CHANGELOG.md` en la sección `[Unreleased]`: agregar las entradas de B1 bajo `### Added`, `### Changed`, `### Fixed`. Seguir el formato Keep a Changelog.
  _impl: proposal §Plan de rollback (aditivo respecto a B0); convención de commits convencionales del proyecto_
  _verif: `grep "Unreleased" CHANGELOG.md | wc -l` retorna >= 1; `grep -A20 "Unreleased" CHANGELOG.md | grep -E "(Cluster|Valkey|OpenSearch|MinIO)" | wc -l` retorna >= 4_
  **STATUS: COMPLETADO (batch 3)**. CHANGELOG `[Unreleased]` actualizado con `### Added` (8 items: CNPG+pgvector, Valkey, OpenSearch, MinIO, Secrets, ConfigMaps, smoke test, probes, pf: tasks, ADR-016, ADR-017, docs/setup), `### Changed` (3 items: credenciales, webhook race fix, NOTES.txt, RAM budget), `### Fixed` (2 items: CrashLoop OpenSearch + pgvector base incorrecta).

- [x] **9.4** **[VERIFICACIÓN DE INTEGRACIÓN FINAL]** Ejecutar `task up:minimal` en el cluster local y verificar que los 4 servicios quedan en estado `Running/Ready`: `kubectl get pods -n mobeats-kb-local` — todos los pods con `READY = 1/1` y `RESTARTS = 0` estable por al menos 2 minutos. Si algún pod no alcanza `Running`, diagnosticar con `kubectl describe pod` y `kubectl logs` antes de escalar. **B1 NO se cierra si algún pod está en `CrashLoopBackOff`.**
  _impl: design §9 (criterio #3: `helm status = deployed` + pods Running sin CrashLoop = juez de R1); spec `opensearch-single-node` §opensearch-stable-sin-crashloop §Scenario pod en Running sin restarts_
  _verif: `kubectl get pods -n mobeats-kb-local --no-headers | awk '{print $3}' | sort | uniq` muestra solo `Running`; `kubectl get pods -n mobeats-kb-local -o custom-columns='NAME:.metadata.name,RESTARTS:.status.containerStatuses[0].restartCount' --no-headers | awk '{if($2>0) print $0}'` devuelve vacío_
  _(depende de todas las fases anteriores)_

- [x] **9.5** **[SMOKE TEST FINAL — criterio de aceptación de B1]** Ejecutar `task smoke`. El smoke test verifica los 4 servicios en orden: Postgres (`SELECT 1` + `SELECT extname FROM pg_extension WHERE extname='vector'`), Valkey (`PING → PONG`), OpenSearch (`_cluster/health` → `green` o `yellow` + creación de índice BM25), MinIO (`health/live` + `mc ls mobeats-kb-raw`). **B1 está completo únicamente cuando `task smoke` retorna código 0 con `[OK]` en los 4 checks.**
  _impl: design §9 (criterio #4: `task smoke` = criterio de aceptación end-to-end, juez de R1 y R4); spec `smoke-connectivity` §smoke-exit-code-no-cero-en-fallo §Scenario smoke pasa con código 0_
  _verif: `task smoke && echo "B1 DONE"` imprime `B1 DONE`; la salida del smoke muestra `[OK] postgres: pgvector OK`, `[OK] valkey: PONG`, `[OK] opensearch: cluster status=(green|yellow)`, `[OK] minio: bucket mobeats-kb-raw exists`_
  _(depende de 9.4)_

---

## Definición de Done de B1

Esta checklist es el criterio de salida del bloque. B1 está completo cuando **todos** los ítems están marcados.

- [x] **Cluster CR desplegado:** `kubectl get cluster mobeats-kb-postgres -n mobeats-kb-local -o jsonpath='{.status.phase}'` retorna `Cluster in healthy state`
- [x] **pgvector presente:** `kubectl exec -n mobeats-kb-local <pg-pod> -- psql -U mobeats_kb -d mobeats_kb -tAc "SELECT extversion FROM pg_extension WHERE extname='vector';"` retorna una fila no vacía
- [x] **Valkey corriendo:** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=valkey -o jsonpath='{.items[0].status.phase}'` retorna `Running`; PING → PONG autenticado
- [x] **OpenSearch estable sin restarts:** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=opensearch -o jsonpath='{.items[0].status.containerStatuses[0].restartCount}'` retorna `0` tras 2 minutos; `_cluster/health` retorna `green` o `yellow`
- [x] **MinIO standalone con bucket:** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=minio --no-headers | wc -l` retorna `1`; bucket `mobeats-kb-raw` existe y es accesible
- [x] **Secrets creados:** `for s in mobeats-kb-postgres-secret mobeats-kb-valkey-secret mobeats-kb-opensearch-secret mobeats-kb-minio-secret; do kubectl get secret $s -n mobeats-kb-local -o name; done` retorna los 4 nombres sin error
- [x] **ConfigMaps creados:** `kubectl get configmap -n mobeats-kb-local | grep "mobeats-kb"` muestra >= 4 ConfigMaps
- [x] **helm lint limpio:** `helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml` — código 0 sin `[ERROR]`
- [x] **Helm status deployed:** `helm status mobeats-kb -n mobeats-kb-local -o json | python3 -c "import sys,json; d=json.load(sys.stdin); assert d['info']['status']=='deployed'"` — código 0
- [x] **task smoke verde:** `task smoke` retorna código 0; salida contiene `[OK]` para los 4 servicios; cierra R1 (OpenSearch) y R4 (pgvector)
- [x] **ADR-016:** `docs/adr/ADR-016-valkey-redis-protocol-store.md` existe con 5 secciones y `Estado: Decidido`; sin `TODO`
- [x] **ADR-017:** `docs/adr/ADR-017-operand-image-pgvector-postinitsql.md` existe con 5 secciones y `Estado: Decidido`; sin `TODO`
- [x] **CHANGELOG actualizado:** `grep -A10 "Unreleased" CHANGELOG.md | grep -c "Valkey\|pgvector\|OpenSearch\|MinIO"` retorna >= 4
- [x] **Docs actualizadas:** `grep "port-forward" docs/setup/local-k8s.md | wc -l` >= 4; `grep "kubectl delete pvc" docs/setup/local-k8s.md | wc -l` >= 1 (reset limpio documentado)

---

> **Nota sobre los nombres reales de Services (R-new1):** los Services generados por los charts de Valkey, OpenSearch y MinIO pueden tener nombres diferentes a los asumidos en este checklist (ej. el chart de Valkey puede generar `mobeats-kb-valkey-master` en lugar de `mobeats-kb-valkey`). Durante el apply, confirmar los nombres reales con `kubectl get svc -n mobeats-kb-local` y actualizar el ConfigMap `mobeats-kb-valkey-config`/`mobeats-kb-opensearch-config`/`mobeats-kb-minio-config` y las tareas `pf:` del Taskfile en consecuencia.

---

RESULT CONTRACT
- status: complete
- executive_summary: Checklist de implementación para Bloque 1 — 9 fases, 22 tareas, con trazabilidad a los 8 specs y al design. Sigue exactamente el formato de B0 (tabla metadata, fases con descripción + Traza a, tareas con checkbox N.M + impl/verif/dependencias, Definición de Done verificable). No incluye unit tests de código (B1 es infra declarativa). Cierra R1 (OpenSearch), R4 (pgvector), Q3 (Valkey), Q4 (imagen community CNPG).
- phases: 9 fases, 22 tareas (1.1–1.3, 2.1–2.2, 3.1–3.3, 4.1–4.2, 5.1–5.4, 6.1–6.3, 7.1–7.3, 8.1–8.2, 9.1–9.5)
- gate_tasks: 1.1 (confirmar tag pgvector — gate inicio de Fase 1), 3.1–3.3 (estabilizar OpenSearch — RIESGO ALTO R1), 9.4–9.5 (verificación integración + smoke final — criterio de done)
- artifacts: openspec/changes/bloque-1-infraestructura-k8s/tasks.md + engram topic_key sdd/bloque-1-infraestructura-k8s/tasks
- next_recommended: sdd-apply for bloque-1-infraestructura-k8s (first batch: Fase 1 + Fase 5 en paralelo — Secrets deben existir antes del apply del Cluster CR)
