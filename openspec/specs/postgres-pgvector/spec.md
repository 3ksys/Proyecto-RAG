# Spec: postgres-pgvector

> **Capability:** `postgres-pgvector`
> **Origen:** `openspec/changes/bloque-1-infraestructura-k8s/specs/postgres-pgvector/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-1-infraestructura-k8s`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

| Campo | Valor |
|-------|-------|
| Capability | `postgres-pgvector` |
| Change | `bloque-1-infraestructura-k8s` |
| Tarea roadmap | B1.1 |
| Trazabilidad proposal | §What Changes §1 — "PostgreSQL 16 + pgvector vía CloudNativePG" |
| Decisión gate resuelta | Q4 → imagen `ghcr.io/cloudnative-pg/postgresql:16` (CNPG community con pgvector incluido) |
| ADR relacionado | ADR-011 (operator CloudNativePG; sin Bitnami) |
| Habilita | B3 (chunks + RLS), B4 (embeddings pgvector) |

---

## Requirements

### Requirement: cnpg-cluster-desplegado

El recurso `Cluster` de CloudNativePG MUST existir en el namespace `mobeats-kb-local` con status `Ready`. La imagen MUST ser `ghcr.io/cloudnative-pg/postgresql:16` (variante community CNPG con la extensión `vector` incluida). El operator CloudNativePG (instalado por B0) es prerequisito; este requirement cubre únicamente el recurso `Cluster` CR.

#### Scenario: Cluster CR presente y Ready

- **GIVEN** el operator CloudNativePG corriendo en el cluster local (instalado por B0)
- **AND** `charts/mobeats-kb/templates/postgres-cluster.yaml` materializado con el recurso `Cluster`
- **WHEN** se ejecuta `kubectl get cluster mobeats-kb-postgres -n mobeats-kb-local`
- **THEN** la columna `READY` muestra `True` y `STATUS` muestra `Cluster in healthy state`
- _Verificación:_ `kubectl get cluster mobeats-kb-postgres -n mobeats-kb-local -o jsonpath='{.status.phase}'` retorna `Cluster in healthy state`

#### Scenario: imagen correcta en el Cluster CR

- **GIVEN** el recurso `Cluster` desplegado
- **WHEN** se inspecciona la spec del cluster
- **THEN** `spec.imageName` es `ghcr.io/cloudnative-pg/postgresql:16` (o el tag semver equivalente confirmado en B1 gate Q4)
- _Verificación:_ `kubectl get cluster mobeats-kb-postgres -n mobeats-kb-local -o jsonpath='{.spec.imageName}'` retorna la imagen esperada

---

### Requirement: extension-vector-presente

La extensión `vector` (pgvector) MUST existir en la base de datos `mobeats_kb` del cluster. El bootstrap MUST ejecutar `CREATE EXTENSION IF NOT EXISTS vector` vía `postInitSQL` o `bootstrap.initdb.postInitSQL` en el `Cluster` CR para garantizar su presencia en cada inicialización.

#### Scenario: extensión vector creada al inicializar el cluster

- **GIVEN** el cluster PostgreSQL en estado `Ready`
- **WHEN** se conecta a la base de datos vía `kubectl exec` o `psql`
- **THEN** la consulta `SELECT extname, extversion FROM pg_extension WHERE extname = 'vector'` retorna exactamente una fila con `extname = vector`
- _Verificación:_ `kubectl exec -n mobeats-kb-local deploy/mobeats-kb-postgres-rw -- psql -U app -d mobeats_kb -c "SELECT extname, extversion FROM pg_extension WHERE extname='vector';"` retorna 1 fila

#### Scenario: extensión vector sobrevive a reinicio del pod

- **GIVEN** el cluster corriendo con la extensión `vector` instalada
- **WHEN** se elimina el pod primario del cluster (`kubectl delete pod`) y CloudNativePG lo recrea
- **THEN** la consulta `SELECT extname FROM pg_extension WHERE extname='vector'` sigue retornando 1 fila sin necesidad de intervención manual
- _Verificación:_ secuencia `kubectl delete pod <primary-pod> -n mobeats-kb-local && sleep 30 && kubectl exec ... psql -c "SELECT extname FROM pg_extension WHERE extname='vector';"` retorna 1 fila

---

### Requirement: backend-conectividad-postgres

El backend MUST poder conectar a PostgreSQL vía el Service de tipo `ClusterIP` expuesto por CloudNativePG (`mobeats-kb-postgres-rw`). La conexión MUST funcionar usando las credenciales definidas en el Secret correspondiente (ver spec `secrets-config`).

#### Scenario: Service rw accesible in-cluster

- **GIVEN** el `Cluster` en estado `Ready`
- **WHEN** desde un pod in-cluster (namespace `mobeats-kb-local`) se intenta conectar al Service
- **THEN** `psql postgresql://<user>:<password>@mobeats-kb-postgres-rw:5432/mobeats_kb -c "SELECT 1;"` retorna `1` con código 0
- _Verificación (smoke test B1.7):_ el pod de prueba ejecuta `psql $POSTGRES_URL -c "SELECT 1;"` — falla con código no-cero si la conexión no responde

#### Scenario: pg_isready confirma disponibilidad

- **GIVEN** el Service `mobeats-kb-postgres-rw` en pie
- **WHEN** se ejecuta `pg_isready` apuntando al Service
- **THEN** `pg_isready -h mobeats-kb-postgres-rw -p 5432 -U app -d mobeats_kb` retorna `accepting connections` con código 0
- _Verificación:_ incluido en el script de smoke test `scripts/smoke-test.sh`

---

### Requirement: persistencia-postgres

Los datos de PostgreSQL MUST persistir ante un reinicio del pod. El `Cluster` CR MUST declarar un `PVC` con `storageClass: hostpath` (Docker Desktop local) y tamaño mínimo de `1Gi`.

#### Scenario: PVC creado con storageClass hostpath

- **GIVEN** el `Cluster` desplegado
- **WHEN** se listan los PVCs en el namespace
- **THEN** `kubectl get pvc -n mobeats-kb-local -l cnpg.io/cluster=mobeats-kb-postgres` muestra al menos un PVC en estado `Bound` con `STORAGECLASS = hostpath`
- _Verificación:_ `kubectl get pvc -n mobeats-kb-local -l cnpg.io/cluster=mobeats-kb-postgres -o jsonpath='{.items[0].status.phase}'` retorna `Bound`

#### Scenario: datos sobreviven a reinicio del pod primario

- **GIVEN** la base de datos con la extensión `vector` instalada y al menos una tabla de test creada
- **WHEN** se elimina el pod primario y CloudNativePG lo recrea (failover a réplica o recreación)
- **THEN** la tabla de test y la extensión `vector` siguen presentes tras la reconexión
- _Verificación:_ secuencia manual documentada en `docs/setup/local-k8s.md §Reset y persistencia`
