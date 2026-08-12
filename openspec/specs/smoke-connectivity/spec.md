# Spec: smoke-connectivity

> **Capability:** `smoke-connectivity`
> **Origen:** `openspec/changes/bloque-1-infraestructura-k8s/specs/smoke-connectivity/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-1-infraestructura-k8s`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

| Campo | Valor |
|-------|-------|
| Capability | `smoke-connectivity` |
| Change | `bloque-1-infraestructura-k8s` |
| Tarea roadmap | B1.7 |
| Trazabilidad proposal | §What Changes §7 — "Smoke test de conectividad" |
| Nota de testing | B1 es infra declarativa — los "tests" son smoke tests de conectividad in-cluster, no unit tests de código. `helm lint`/`helm template` es la validación estática; el smoke test es la validación end-to-end. |
| Habilita | Criterio de done de B1; corre en CI o manualmente vía `task smoke` |

---

## Requirements

### Requirement: smoke-script-existente-e-invocable

MUST existir un script `scripts/smoke-test.sh` (o `scripts/smoke_test.py`) que sea invocable vía `task smoke` (tarea en `Taskfile.yml`). El script MUST correr dentro del cluster desplegando un pod de prueba temporal en el namespace `mobeats-kb-local` y ejecutar verificaciones de conectividad a los 4 servicios. El pod MUST ser eliminado al finalizar (cleanup).

#### Scenario: task smoke existe en Taskfile

- **GIVEN** `Taskfile.yml` en la raíz del repo
- **WHEN** se lista las tareas disponibles
- **THEN** `task --list` incluye la tarea `smoke` (o `smoke:run`) con descripción
- _Verificación:_ `task --list | grep smoke` retorna al menos una línea

#### Scenario: script smoke-test.sh existe y es ejecutable

- **GIVEN** el repositorio en el branch `1_infrastructure_k8s`
- **WHEN** se verifica la existencia del script
- **THEN** `ls -la scripts/smoke-test.sh` (o `.py`) muestra el archivo con permisos de ejecución
- _Verificación:_ `test -x scripts/smoke-test.sh` retorna código 0

#### Scenario: pod de prueba se limpia después del smoke test

- **GIVEN** el smoke test ejecutado (exitoso o fallido)
- **WHEN** finaliza la ejecución del script
- **THEN** `kubectl get pod smoke-test-runner -n mobeats-kb-local` retorna `Error from server (NotFound)` (el pod fue eliminado)
- _Verificación:_ el script incluye `kubectl delete pod smoke-test-runner --ignore-not-found` en el bloque de cleanup (trap EXIT o equivalente)

---

### Requirement: smoke-postgres-conectividad

El smoke test MUST verificar conectividad a PostgreSQL ejecutando dos checks: (1) `pg_isready` o `SELECT 1` y (2) presencia de la extensión `vector`. Falla con código no-cero si cualquiera de los dos checks falla.

#### Scenario: smoke verifica que Postgres acepta conexiones

- **GIVEN** el pod de prueba con `psql` o `pg_isready` disponible
- **WHEN** el script ejecuta el check de Postgres
- **THEN** `psql $POSTGRES_URL -c "SELECT 1;"` retorna `1` con código 0; si Postgres no responde, el script retorna código no-cero con mensaje de error explícito
- _Verificación:_ `task smoke` completa con código 0 cuando Postgres está `Ready`; el mensaje de log incluye `[OK] postgres: SELECT 1` o equivalente

#### Scenario: smoke verifica que la extensión vector existe

- **GIVEN** el pod de prueba conectado a Postgres
- **WHEN** el script ejecuta el check de extensión
- **THEN** `psql $POSTGRES_URL -c "SELECT extname FROM pg_extension WHERE extname='vector';"` retorna exactamente 1 fila; si la extensión no existe, el script falla con código no-cero y mensaje `[FAIL] postgres: vector extension not found`
- _Verificación:_ incluido en `scripts/smoke-test.sh` como check separado con salida clara

---

### Requirement: smoke-valkey-conectividad

El smoke test MUST verificar que Valkey responde al comando `PING` con `PONG` usando las credenciales del Secret `mobeats-kb-valkey-secret`.

#### Scenario: smoke verifica PING/PONG a Valkey

- **GIVEN** el pod de prueba con `redis-cli` disponible
- **AND** la password extraída del Secret `mobeats-kb-valkey-secret` (clave `redis-password`)
- **WHEN** el script ejecuta `redis-cli -h mobeats-kb-valkey -p 6379 -a $REDIS_PASSWORD PING`
- **THEN** el output es `PONG` con código 0; si no recibe `PONG`, el script falla con código no-cero y mensaje `[FAIL] valkey: PING did not return PONG`
- _Verificación:_ `task smoke` con Valkey corriendo muestra `[OK] valkey: PONG` en la salida

---

### Requirement: smoke-opensearch-conectividad

El smoke test MUST verificar que OpenSearch responde con estado `green` o `yellow` en `_cluster/health`. Un estado `red` MUST causar falla del smoke test.

#### Scenario: smoke verifica cluster health de OpenSearch

- **GIVEN** el pod de prueba con `curl` disponible
- **WHEN** el script ejecuta `curl -sf http://mobeats-kb-opensearch:9200/_cluster/health`
- **THEN** el JSON retornado contiene `"status": "green"` o `"status": "yellow"`; si retorna `"status": "red"` o falla el `curl`, el script retorna código no-cero con mensaje `[FAIL] opensearch: cluster status is <value>`
- _Verificación:_ `task smoke` con OpenSearch en `yellow` muestra `[OK] opensearch: cluster status=yellow`

#### Scenario: smoke crea y elimina índice BM25 de prueba

- **GIVEN** OpenSearch en estado `green` o `yellow`
- **WHEN** el script ejecuta `PUT /smoke-bm25-test` seguido de `DELETE /smoke-bm25-test`
- **THEN** ambas operaciones retornan código HTTP 200 con `"acknowledged": true`; si el PUT falla, el script falla con código no-cero
- _Verificación:_ incluido en el smoke como check de capacidad de indexación (no solo conectividad)

---

### Requirement: smoke-minio-conectividad

El smoke test MUST verificar que MinIO responde en el endpoint de health y que el bucket `mobeats-kb-raw` existe.

#### Scenario: smoke verifica health de MinIO

- **GIVEN** el pod de prueba con `curl` disponible
- **WHEN** el script ejecuta `curl -sf http://mobeats-kb-minio:9000/minio/health/live`
- **THEN** la respuesta es código HTTP 200; si no responde, el script falla con código no-cero y mensaje `[FAIL] minio: health endpoint not reachable`
- _Verificación:_ `task smoke` muestra `[OK] minio: health=live`

#### Scenario: smoke verifica que el bucket bootstrap existe

- **GIVEN** el pod de prueba con `mc` (MinIO client) o equivalente `curl` S3
- **AND** credenciales extraídas del Secret `mobeats-kb-minio-secret`
- **WHEN** el script lista los buckets en MinIO
- **THEN** `mc ls local/` incluye `mobeats-kb-raw/`; si el bucket no existe, el script falla con código no-cero y mensaje `[FAIL] minio: bucket mobeats-kb-raw not found`
- _Verificación:_ `task smoke` muestra `[OK] minio: bucket mobeats-kb-raw exists`

---

### Requirement: smoke-exit-code-no-cero-en-fallo

El script de smoke test MUST retornar código de salida no-cero si **cualquiera** de los 4 checks (Postgres, Valkey, OpenSearch, MinIO) falla. MUST NOT silenciar errores. La tarea `task smoke` MUST propagar el código de salida del script.

#### Scenario: smoke falla con código != 0 cuando un servicio no responde

- **GIVEN** el smoke test ejecutándose con MinIO apagado (simulado con `kubectl scale statefulset ... --replicas=0`)
- **WHEN** se ejecuta `task smoke`
- **THEN** `task smoke` retorna código de salida no-cero (distinto de 0) y la salida incluye `[FAIL] minio:` en el log
- _Verificación:_ `task smoke; echo "Exit code: $?"` muestra `Exit code: 1` (o distinto de 0) con MinIO apagado

#### Scenario: smoke pasa con código 0 cuando todos los servicios responden

- **GIVEN** los 4 servicios en estado `Running`/`Ready` y el cluster Helm en estado `deployed`
- **WHEN** se ejecuta `task smoke`
- **THEN** `task smoke` retorna código 0 y la salida muestra `[OK]` para cada uno de los 4 servicios
- _Verificación:_ `task smoke && echo "ALL CHECKS PASSED"` muestra `ALL CHECKS PASSED`
