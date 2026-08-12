# Spec: minio-object-storage

> **Capability:** `minio-object-storage`
> **Origen:** `openspec/changes/bloque-1-infraestructura-k8s/specs/minio-object-storage/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-1-infraestructura-k8s`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

| Campo | Valor |
|-------|-------|
| Capability | `minio-object-storage` |
| Change | `bloque-1-infraestructura-k8s` |
| Tarea roadmap | B1.4 |
| Trazabilidad proposal | §What Changes §4 — "MinIO standalone + bucket de bootstrap" + §Riesgos R2 |
| Contexto crítico | MinIO defaultea a `distributed` (16 pods) si no se fuerza `mode: standalone`; ya corregido en B0 pero MUST mantenerse en B1 (R2) |
| ADR relacionado | ADR-011 (chart oficial `minio/minio`; sin Bitnami) |
| Habilita | B3 (almacenamiento de chunks raw), B8 (swap a AWS S3 via values) |

---

## Requirements

### Requirement: minio-standalone-single-pod

MinIO MUST estar desplegado en modo **standalone** con exactamente **1 pod** en estado `Running`. Los values MUST tener `mode: standalone` y `replicas: 1` en ambos perfiles (`values-local.yaml` y `values-local-minimal.yaml`). Un deploy en modo `distributed` bloquea el release (R2: `context deadline exceeded` con 16 pods), lo cual MUST NO ocurrir.

#### Scenario: pod MinIO en Running modo standalone

- **GIVEN** `values-local.yaml` con `minio.mode: standalone` y `minio.replicas: 1`
- **WHEN** se hace `helm upgrade --install` con ese perfil
- **THEN** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=minio` muestra exactamente 1 pod en `Running` con `READY = 1/1`
- _Verificación:_ `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=minio -o jsonpath='{.items[0].status.phase}'` retorna `Running`; `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=minio --no-headers | wc -l` retorna `1`

#### Scenario: modo standalone explícito en valores minimal

- **GIVEN** `values-local-minimal.yaml`
- **WHEN** se parsea la clave `minio.mode`
- **THEN** su valor es `standalone` (no `distributed`, no ausente)
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml | grep -A5 "kind: StatefulSet" | grep "replicas"` muestra `replicas: 1`

---

### Requirement: bucket-bootstrap-creado

El bucket `mobeats-kb-raw` MUST existir al finalizar el deploy de Helm. El chart MUST usar la sección `buckets:` del chart oficial de MinIO para crear el bucket como parte del release (no vía job externo que pueda bloquear el release por timeout, lección de B0).

#### Scenario: bucket mobeats-kb-raw presente tras el deploy

- **GIVEN** MinIO en `Running` con el bucket de bootstrap configurado en `values.yaml`
- **WHEN** se consulta la API S3 de MinIO o se usa el cliente `mc`
- **THEN** el bucket `mobeats-kb-raw` existe y está accesible: `mc alias set local http://mobeats-kb-minio:9000 <rootUser> <rootPassword> && mc ls local/` muestra `mobeats-kb-raw/`
- _Verificación (smoke test B1.7):_ `mc ls local/mobeats-kb-raw` retorna código 0; o `curl -sf -u <user>:<password> http://mobeats-kb-minio:9000/mobeats-kb-raw` con código HTTP 200/404 (bucket accesible — 404 significa vacío, que es válido)

#### Scenario: bucket bootstrap no bloquea el release de Helm

- **GIVEN** el chart con `buckets:` configurado para crear `mobeats-kb-raw`
- **WHEN** se ejecuta `helm upgrade --install` con timeout estándar (5 minutos)
- **THEN** el release termina en estado `deployed` sin `context deadline exceeded`; `helm status mobeats-kb -n mobeats-kb-local` muestra `STATUS: deployed`
- _Verificación:_ `helm status mobeats-kb -n mobeats-kb-local -o json | python3 -c "import sys,json; d=json.load(sys.stdin); assert d['info']['status'] == 'deployed'"` ejecuta con código 0

---

### Requirement: minio-s3-api-accesible

La API S3 de MinIO MUST estar accesible desde pods in-cluster en el puerto 9000. La API de consola web SHOULD estar accesible en el puerto 9001 (para port-forward local, ver spec `local-access`).

#### Scenario: API S3 responde en puerto 9000

- **GIVEN** MinIO en `Running`
- **WHEN** se hace una petición HTTP al endpoint de salud de MinIO desde un pod in-cluster
- **THEN** `curl -sf http://mobeats-kb-minio:9000/minio/health/live` retorna código HTTP 200
- _Verificación (smoke test B1.7):_ incluido en `scripts/smoke-test.sh`; falla con código no-cero si MinIO no responde

#### Scenario: bucket accesible vía S3 API con credenciales dev

- **GIVEN** el Secret `mobeats-kb-minio-secret` con `rootUser` y `rootPassword`
- **WHEN** se hace `HEAD` al bucket `mobeats-kb-raw` usando las credenciales del Secret
- **THEN** la petición retorna código HTTP 200 o 403 (pero no 404 de "bucket not found" ni 503 de "service unavailable")
- _Verificación:_ el smoke test extrae credenciales del Secret vía `kubectl get secret` y hace `mc ls` al bucket

---

### Requirement: minio-credenciales-en-secret

Las credenciales de MinIO (`rootUser` y `rootPassword`) MUST estar almacenadas en un Kubernetes Secret (`mobeats-kb-minio-secret`), no expuestas como texto plano en los values renderizados. Ver spec `secrets-config` para los requisitos de Secret.

#### Scenario: credenciales no presentes en manifiesto renderizado en texto plano

- **GIVEN** el chart con credenciales referenciadas desde un Secret
- **WHEN** se ejecuta `helm template` y se inspecciona el resultado
- **THEN** `helm template charts/mobeats-kb/ -f values-local.yaml | grep -i "minio-secret-dev"` NO retorna ninguna línea (la password dev no aparece en texto plano en el manifiesto del StatefulSet)
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "minio-secret-dev" | wc -l` retorna `0`

---

### Requirement: minio-persistencia

Los objetos almacenados en MinIO MUST persistir ante un reinicio del pod. El chart MUST configurar un PVC con `storageClass: hostpath` y tamaño mínimo de `2Gi` (perfil minimal) o `5Gi` (perfil full).

#### Scenario: PVC MinIO creado y Bound

- **GIVEN** MinIO desplegado con `persistence.storageClass: hostpath`
- **WHEN** se listan los PVCs del namespace
- **THEN** `kubectl get pvc -n mobeats-kb-local -l app.kubernetes.io/name=minio` muestra un PVC en estado `Bound` con `STORAGECLASS = hostpath`
- _Verificación:_ `kubectl get pvc -n mobeats-kb-local -l app.kubernetes.io/name=minio -o jsonpath='{.items[0].status.phase}'` retorna `Bound`
