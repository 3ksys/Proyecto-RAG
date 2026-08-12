# Spec: resource-probes

> **Capability:** `resource-probes`
> **Origen:** `openspec/changes/bloque-1-infraestructura-k8s/specs/resource-probes/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-1-infraestructura-k8s`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

| Campo | Valor |
|-------|-------|
| Capability | `resource-probes` |
| Change | `bloque-1-infraestructura-k8s` |
| Tarea roadmap | B1.6 |
| Trazabilidad proposal | §What Changes §6 — "Resource limits/requests + health probes" + §Riesgos R3 (contención RAM Windows) |
| Perfil full | `values-local.yaml` (≥16 GB RAM recomendados) |
| Perfil minimal | `values-local-minimal.yaml` (≥8 GB RAM requeridos) |
| Habilita | Estabilidad del cluster; prerequisito implícito de todos los bloques B2–B8 |

---

## Requirements

### Requirement: liveness-readiness-probes-todos-servicios

Cada uno de los 4 servicios de datos MUST tener configurados tanto `livenessProbe` como `readinessProbe` en su pod/StatefulSet. Las probes MUST apuntar a los endpoints de salud reales de cada servicio — no MUST usarse `tcpSocket` como fallback si el servicio expone un endpoint HTTP o comando de health.

| Servicio | livenessProbe recomendada | readinessProbe recomendada |
|----------|--------------------------|---------------------------|
| PostgreSQL (CNPG) | Gestionada por el operator (CNPG maneja probes internamente) | Ídem — CNPG gestiona la readiness |
| Valkey | `exec: redis-cli -a $REDIS_PASSWORD ping` | Ídem |
| OpenSearch | `httpGet: GET /_cluster/health?wait_for_status=yellow` en puerto 9200 | `httpGet: GET /_cluster/health` |
| MinIO | `httpGet: GET /minio/health/live` en puerto 9000 | `httpGet: GET /minio/health/ready` en puerto 9000 |

#### Scenario: readinessProbe de Valkey responde correctamente

- **GIVEN** el pod Valkey con `readinessProbe` configurada como `exec: redis-cli ping`
- **WHEN** el pod está en estado `Running`
- **THEN** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=valkey -o jsonpath='{.items[0].status.containerStatuses[0].ready}'` retorna `true`
- _Verificación:_ `kubectl describe pod -n mobeats-kb-local -l app.kubernetes.io/name=valkey | grep -A3 "Readiness:"` muestra una probe configurada (no ausente)

#### Scenario: readinessProbe de OpenSearch apunta al endpoint HTTP real

- **GIVEN** el pod OpenSearch con `readinessProbe.httpGet.path: /_cluster/health`
- **WHEN** OpenSearch alcanza estado `yellow` o `green`
- **THEN** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=opensearch -o jsonpath='{.items[0].status.containerStatuses[0].ready}'` retorna `true`; `kubectl describe pod ... | grep -A3 "Readiness:"` muestra `GET /_cluster/health` o equivalente
- _Verificación:_ inspección del manifiesto renderizado: `helm template ... | grep -A10 "readinessProbe"`

#### Scenario: readinessProbe de MinIO apunta al endpoint /minio/health/ready

- **GIVEN** el pod MinIO con `readinessProbe.httpGet.path: /minio/health/ready` y `port: 9000`
- **WHEN** MinIO está en `Running` y el bucket bootstrap fue creado
- **THEN** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=minio -o jsonpath='{.items[0].status.containerStatuses[0].ready}'` retorna `true`
- _Verificación:_ `helm template charts/mobeats-kb/ -f values-local.yaml | grep -A5 "readinessProbe" | grep "minio/health/ready"` retorna una línea

#### Scenario: livenessProbe configurada en todos los servicios gestionados por el chart

- **GIVEN** el chart con probes configuradas para Valkey, OpenSearch y MinIO
- **WHEN** se renderiza el template
- **THEN** `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "livenessProbe" | wc -l` retorna un valor mayor o igual a 3 (al menos una por servicio)
- _Verificación:_ comando anterior — código 0 con output >= 3

---

### Requirement: resource-requests-limits-todos-servicios

Cada servicio de datos MUST tener configurados `resources.requests` y `resources.limits` de CPU y memoria. Los valores MUST ser coherentes con el perfil de RAM del entorno (full vs minimal). MUST NOT haber pods sin limits (pods sin limits pueden consumir toda la RAM y provocar OOMKill de otros pods del nodo).

Valores de referencia (mínimos verificables):

| Servicio | Perfil full — memory limits | Perfil minimal — memory limits |
|----------|----------------------------|-------------------------------|
| PostgreSQL | `256Mi` request / `512Mi` limit | `128Mi` request / `256Mi` limit |
| Valkey | `64Mi` request / `128Mi` limit | `32Mi` request / `64Mi` limit |
| OpenSearch | `1Gi` request / `2Gi` limit | `512Mi` request / `1Gi` limit |
| MinIO | `256Mi` request / `512Mi` limit | `128Mi` request / `256Mi` limit |

#### Scenario: resources.limits.memory presentes en todos los pods de servicios

- **GIVEN** el deploy completo con cualquier perfil
- **WHEN** se listan los pods y se inspeccionan sus resources
- **THEN** `kubectl get pod -n mobeats-kb-local -o json | python3 -c "import sys,json; pods=json.load(sys.stdin)['items']; errors=[p['metadata']['name'] for p in pods for c in p['spec']['containers'] if not c.get('resources',{}).get('limits',{}).get('memory')]; print(errors); assert not errors"` no retorna nombres de pods (lista vacía)
- _Verificación:_ el comando anterior ejecuta con código 0 y output `[]`

#### Scenario: perfil minimal no supera 8 GB RAM total entre los 4 servicios

- **GIVEN** `values-local-minimal.yaml` con los 4 servicios habilitados
- **WHEN** se suman los `resources.limits.memory` de todos los pods de los 4 servicios
- **THEN** la suma total es ≤ 4 GB (dejando margen para el sistema y el control plane de K8s en una máquina con 8 GB asignados a Docker Desktop)
- _Verificación:_ suma manual de valores del values minimal: `256 + 64 + 1024 + 256 = 1600 Mi` (ejemplo) ≤ `4096 Mi`; documentado en `docs/setup/local-k8s.md §Requerimientos RAM`

---

### Requirement: probe-timings-adecuados

Los timings de las probes MUST ser suficientemente generosos para servicios con arranque lento (especialmente OpenSearch con JVM). Un `initialDelaySeconds` insuficiente causa que la probe falle antes de que el servicio arranque, generando un loop de reinicios que recrea el problema de B0.

| Servicio | initialDelaySeconds mínimo | periodSeconds recomendado |
|----------|---------------------------|--------------------------|
| OpenSearch | 60 | 15 |
| PostgreSQL | gestionado por CNPG | — |
| Valkey | 10 | 10 |
| MinIO | 20 | 15 |

#### Scenario: OpenSearch tiene initialDelaySeconds >= 60 en liveness y readiness

- **GIVEN** el chart de OpenSearch con probes configuradas
- **WHEN** se renderiza el template
- **THEN** `helm template charts/mobeats-kb/ -f values-local.yaml | grep -A15 "livenessProbe" | grep "initialDelaySeconds"` muestra un valor >= 60
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | python3 -c "import sys; content=sys.stdin.read(); import re; delays=[int(x) for x in re.findall(r'initialDelaySeconds:\s*(\d+)', content)]; print(delays)"` — el valor de OpenSearch en la lista es >= 60

#### Scenario: ningún servicio tiene probes con initialDelaySeconds = 0 (ausente o default)

- **GIVEN** el chart desplegado
- **WHEN** se inspeccionan los pods
- **THEN** todos los pods de los 4 servicios tienen `RESTARTS = 0` luego de 3 minutos de operación estable (criterio de evidencia indirecto de que los timings son correctos)
- _Verificación:_ `kubectl get pod -n mobeats-kb-local -o custom-columns='NAME:.metadata.name,RESTARTS:.status.containerStatuses[0].restartCount'` — todos los valores en la columna `RESTARTS` son `0` a los 3 min
