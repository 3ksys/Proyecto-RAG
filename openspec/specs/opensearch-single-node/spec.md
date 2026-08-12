# Spec: opensearch-single-node

> **Capability:** `opensearch-single-node`
> **Origen:** `openspec/changes/bloque-1-infraestructura-k8s/specs/opensearch-single-node/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-1-infraestructura-k8s`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

| Campo | Valor |
|-------|-------|
| Capability | `opensearch-single-node` |
| Change | `bloque-1-infraestructura-k8s` |
| Tarea roadmap | B1.3 |
| Trazabilidad proposal | §What Changes §3 — "OpenSearch 2 single-node estable" + §Riesgos R1, R3 |
| Contexto crítico | OpenSearch tuvo 160 CrashLoopBackOff restarts en el deploy de prueba de B0 — este requirement corrige ese fallo |
| ADR relacionado | ADR-011 (chart oficial opensearch-project; sin Bitnami) |
| Habilita | B4 (BM25 + embeddings, búsqueda híbrida) |

---

## Requirements

### Requirement: opensearch-stable-sin-crashloop

OpenSearch MUST estar en estado `Running` sin `CrashLoopBackOff`. Las causas conocidas del crash de B0 MUST estar mitigadas en la configuración:
- `discovery.type: single-node` (sin election)
- `OPENSEARCH_JAVA_OPTS` con heap acotado (`-Xms512m -Xmx512m` en perfil minimal; `-Xms1g -Xmx1g` en perfil full)
- `vm.max_map_count=262144` aplicado vía initContainer o sysctl privilegiado
- Security plugin explícitamente configurado (deshabilitado para dev o con credenciales dev)

#### Scenario: pod OpenSearch en Running sin restarts excesivos

- **GIVEN** los values con `discovery.type: single-node`, heap acotado y `vm.max_map_count` configurado
- **WHEN** se despliega el chart y se espera hasta `kubectl rollout status`
- **THEN** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=opensearch` muestra 1 pod en `Running` con `READY = 1/1`; el contador `RESTARTS` es 0 después de 2 minutos de haber alcanzado `Running`
- _Verificación:_ `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=opensearch -o jsonpath='{.items[0].status.containerStatuses[0].restartCount}'` retorna `0` luego de 2 min estable

#### Scenario: vm.max_map_count aplicado antes del arranque

- **GIVEN** el chart con un initContainer o DaemonSet sysctl que ejecuta `sysctl -w vm.max_map_count=262144`
- **WHEN** el pod OpenSearch arranca
- **THEN** el initContainer completa con código 0 antes de que el contenedor principal inicie; `kubectl describe pod <opensearch-pod>` muestra `Init Containers: ... State: Terminated (Reason: Completed)`
- _Verificación:_ `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=opensearch -o jsonpath='{.items[0].status.initContainerStatuses[0].state.terminated.reason}'` retorna `Completed`

---

### Requirement: opensearch-cluster-health-green-yellow

La API de OpenSearch MUST responder y el estado del cluster MUST ser `green` o `yellow` (nunca `red`). Un estado `yellow` es aceptable en single-node (sin réplicas). Un estado `red` indica un problema crítico que bloquea B4.

#### Scenario: _cluster/health retorna green o yellow

- **GIVEN** OpenSearch en estado `Running` estable
- **WHEN** se hace una petición HTTP al endpoint de salud del cluster
- **THEN** `curl -s http://mobeats-kb-opensearch:9200/_cluster/health` retorna un JSON con `"status": "green"` o `"status": "yellow"`; código HTTP 200
- _Verificación (smoke test B1.7):_ `curl -sf http://mobeats-kb-opensearch:9200/_cluster/health | grep -E '"status":"(green|yellow)"'` retorna código 0

#### Scenario: API OpenSearch accesible sin autenticación en modo dev

- **GIVEN** el security plugin deshabilitado (modo dev) o con credenciales dev configuradas
- **WHEN** se hace `GET /` a OpenSearch desde un pod in-cluster
- **THEN** `curl -s http://mobeats-kb-opensearch:9200/` retorna un JSON con `"name":` del nodo y código HTTP 200; NO retorna `401 Unauthorized`
- _Verificación:_ `curl -sf http://mobeats-kb-opensearch:9200/ | python3 -c "import sys,json; d=json.load(sys.stdin); assert 'name' in d"` ejecuta con código 0

---

### Requirement: opensearch-heap-acotado

El heap de la JVM de OpenSearch MUST estar acotado para no consumir toda la RAM disponible del nodo. El límite MUST ser consistente con el perfil de values usado:
- Perfil full (`values-local.yaml`): `OPENSEARCH_JAVA_OPTS=-Xms1g -Xmx1g`; `resources.limits.memory: 2Gi`
- Perfil minimal (`values-local-minimal.yaml`): `OPENSEARCH_JAVA_OPTS=-Xms512m -Xmx512m`; `resources.limits.memory: 1Gi`

La regla de thumbs de OpenSearch es que el heap NO debe superar el 50% del `resources.limits.memory` del contenedor.

#### Scenario: OPENSEARCH_JAVA_OPTS seteado correctamente en perfil minimal

- **GIVEN** el deploy con `values-local-minimal.yaml`
- **WHEN** se inspeccionan las variables de entorno del pod OpenSearch
- **THEN** `kubectl exec -n mobeats-kb-local <opensearch-pod> -- env | grep OPENSEARCH_JAVA_OPTS` muestra `-Xms512m -Xmx512m` (o valores menores o iguales)
- _Verificación:_ `kubectl exec -n mobeats-kb-local $(kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=opensearch -o name) -- env | grep OPENSEARCH_JAVA_OPTS`

#### Scenario: resources.limits.memory coherente con el heap

- **GIVEN** el deploy con cualquier perfil de values
- **WHEN** se obtiene la spec del pod
- **THEN** `kubectl get pod -n mobeats-kb-local <opensearch-pod> -o jsonpath='{.spec.containers[0].resources.limits.memory}'` retorna `2Gi` (full) o `1Gi` (minimal); el valor es al menos el doble del `-Xmx` configurado
- _Verificación:_ comprobación en el smoke test o checklist manual del design

---

### Requirement: opensearch-indice-bm25

OpenSearch MUST soportar la creación de índices con similitud BM25 para dejar lista la capacidad de búsqueda semántica que B4 necesita. Este requirement NO requiere datos indexados (eso es B4); solo verifica que el servicio acepta la creación de un índice con mapping BM25.

#### Scenario: índice con similitud BM25 creado exitosamente

- **GIVEN** OpenSearch corriendo y en estado `green/yellow`
- **WHEN** se hace `PUT` al índice de prueba con configuración BM25
- **THEN** `curl -s -X PUT http://mobeats-kb-opensearch:9200/smoke-bm25-test -H 'Content-Type: application/json' -d '{"settings":{"similarity":{"default":{"type":"BM25"}}}}'` retorna `{"acknowledged":true}` con código HTTP 200
- _Verificación (smoke test B1.7):_ incluido en el script de smoke con limpieza del índice de prueba al final (`DELETE /smoke-bm25-test`)

---

### Requirement: opensearch-persistencia

Los datos e índices de OpenSearch MUST persistir ante un reinicio del pod. El chart MUST configurar un PVC con `storageClass: hostpath` y tamaño mínimo `2Gi`.

#### Scenario: PVC creado y Bound

- **GIVEN** OpenSearch desplegado con `persistence.storageClass: hostpath`
- **WHEN** se listan los PVCs del namespace
- **THEN** `kubectl get pvc -n mobeats-kb-local -l app.kubernetes.io/name=opensearch` muestra un PVC en estado `Bound`
- _Verificación:_ `kubectl get pvc -n mobeats-kb-local -l app.kubernetes.io/name=opensearch -o jsonpath='{.items[0].status.phase}'` retorna `Bound`
