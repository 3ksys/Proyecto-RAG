# Proposal — Bloque 1: Infraestructura base en Kubernetes

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-1-infraestructura-k8s` |
| Estado | Draft (proposal) |
| Fase del roadmap | Bloque 1 de 9 (B0–B8) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-02 |
| Branch | `1_infrastructure_k8s` |
| Depende de | **B0** (fundación: chart umbrella scaffold + K8s local + Taskfile) |
| Habilita | **B2** (Redis → blacklist JWT), **B3** (Postgres + MinIO → ingesta), **B4** (pgvector + OpenSearch → embeddings) |

---

## Why

B0 dejó el **chart umbrella como scaffold**: declaró las dependencias (CloudNativePG, OpenSearch, MinIO) y los `values-{local,aws}.yaml`, pero **no desplegó ningún servicio de datos persistente**. Concretamente, B0 dejó:

- El **operator CloudNativePG instalado** (la dependencia del `Chart.yaml`) pero **NO el cluster Postgres** — `templates/postgres-cluster.yaml` es un placeholder vacío con TODO explícito a B1.
- El **slot de Redis comentado** en `Chart.yaml` (decisión Q3 diferida).
- La **imagen de Postgres con pgvector sin decidir** (decisión Q4 diferida).
- OpenSearch y MinIO declarados, pero el deploy de prueba de B0 reveló **dos problemas reales** (ver Riesgos): MinIO defaulteaba a `distributed` (16 pods) — ya corregido a `standalone` en B0 — y **OpenSearch quedó en CrashLoopBackOff** por config single-node / JVM insuficiente.

Sin B1, los bloques del camino crítico no pueden arrancar: B2 necesita Redis para la blacklist de JWT, B3 necesita Postgres (chunks + RLS) y MinIO (raw storage), y B4 necesita pgvector y OpenSearch para indexar embeddings. **B1 convierte el scaffold de B0 en infraestructura real, persistente y verificable, corriendo en el cluster local.**

B1 NO entrega funcionalidad de usuario ni lógica de aplicación. Entrega los **cuatro servicios de datos vivos**, con persistencia, secrets, health probes y un smoke test que confirma conectividad a cada uno.

---

## What Changes

B1 **activa de verdad** lo que B0 dejó como scaffold, materializando las 8 tareas del roadmap §4 (B1.1–B1.8):

### 1. PostgreSQL 16 + pgvector vía CloudNativePG (B1.1)
Materializar `templates/postgres-cluster.yaml`: definir el recurso **`Cluster` CRD** de CloudNativePG (el operator ya está instalado por B0). Imagen con pgvector (decisión **Q4**, ver gates) + bootstrap de la extensión `vector` (`CREATE EXTENSION IF NOT EXISTS vector`) vía `postInitSQL` / `bootstrap.initdb`. PVC persistente con `storageClass: hostpath` en local. Recordar la distinción operator vs Cluster CR documentada en ADR-011.

### 2. Redis 7 (B1.2)
**Resolver Q3** (vendor del chart, ver gates) y descomentar/activar el slot en `Chart.yaml` + sección de values. Redis cubre tres usos posteriores: cache, cola (Arq, AD-008) y blacklist de JWT (AD-002, B2). PVC persistente para no perder la blacklist en reinicios.

### 3. OpenSearch 2 single-node estable (B1.3)
**Estabilizar** el servicio que quedó en CrashLoopBackOff en el deploy de prueba de B0. Asegurar config single-node correcta: `discovery.type=single-node`, `OPENSEARCH_JAVA_OPTS` con heap acotado (ej. `-Xms512m -Xmx512m` en minimal), `vm.max_map_count` (sysctl / initContainer), y manejo explícito del security plugin (deshabilitado o con credenciales dev). Índice BM25 listo para B4.

### 4. MinIO standalone + bucket de bootstrap (B1.4)
Mantener `mode: standalone` (corregido en B0 — ver R1) y agregar el **bucket de bootstrap** (`mobeats-kb-raw` u equivalente) vía el `buckets:` del chart oficial, evitando que el post-install hook bloquee el release (lección de B0).

### 5. Secrets y ConfigMaps por servicio (B1.5)
Credenciales dev por servicio (Postgres user/password, MinIO root, Redis password si aplica, OpenSearch admin). En local: K8s Secrets planos. Patrón preparado para swap a External Secrets Operator → AWS Secrets Manager en B8 (sin tocar consumidores).

### 6. Resource limits/requests + health probes (B1.6)
`requests`/`limits` de CPU y memoria por servicio (perfil full en `values-local.yaml`, perfil reducido en `values-local-minimal.yaml` por R3/RAM Windows) y `readinessProbe`/`livenessProbe` por servicio, alineadas a los endpoints de salud reales de cada uno.

### 7. Smoke test de conectividad (B1.7)
Script (`scripts/`) + tarea de Taskfile que despliega un **pod de prueba** y verifica conectividad a los 4 servicios: `pg_isready`/`SELECT 1` + `SELECT extversion FROM pg_extension WHERE extname='vector'` en Postgres, `PING` en Redis, `GET /_cluster/health` en OpenSearch, y `mc`/HTTP HEAD del bucket en MinIO. Falla con código distinto de 0 si algún servicio no responde.

### 8. Documentar acceso local + Lens (B1.8)
Documentar port-forwards (o ingress) por servicio y cómo visualizar los pods/PVCs/CRDs en Lens. Actualizar la guía de setup local de B0.

### Entregable
`task up` (full) o `task up:minimal` levanta los 4 servicios con persistencia, y `task smoke` (B1.7) confirma conectividad a cada uno con el release Helm en estado `deployed`.

---

## Out of Scope

Para mantener B1 acotado y verificable, **NO** entra:

- **Lógica de aplicación / endpoints reales** (FastAPI, ingesta, parsers) → **B3+**.
- **Auth funcional / Keycloak desplegado** → **B2**. B1 solo deja Redis listo para la blacklist.
- **Embeddings / Ollama / escritura de vectores** → **B4**. B1 deja pgvector y OpenSearch instalados, NO indexa nada.
- **RAG / LangGraph** → **B5**. **Frontend** → **B6**. **Observabilidad / SigNoz** → **B7**.
- **Deploy AWS / Terraform / values-aws real** → **B8**. B1 mantiene el patrón de swap `external*` pero solo valida el camino **local**.
- **RLS y schema de datos de aplicación** → **B3** (B1 solo deja Postgres+pgvector corriendo; las tablas y políticas RLS las define B3).
- **Backups / PITR de CloudNativePG a S3** → infraestructura futura; B1 solo deja el cluster corriendo con persistencia local.

---

## Módulos y servicios afectados

B1 **activa y completa** el scaffold de B0 (no crea el chart de cero):

| Artefacto | Acción |
|-----------|--------|
| `charts/mobeats-kb/templates/postgres-cluster.yaml` | Materializar el recurso `Cluster` CRD (hoy placeholder vacío) |
| `charts/mobeats-kb/Chart.yaml` | Activar dependencia de Redis (resolver Q3, descomentar slot) |
| `charts/mobeats-kb/values-local.yaml` | Completar secciones postgres-cluster, redis, opensearch (heap/JVM), minio (bucket) |
| `charts/mobeats-kb/values-local-minimal.yaml` | Idem perfil reducido (RAM Windows) |
| `charts/mobeats-kb/templates/` (secrets/configmaps) | Crear Secrets/ConfigMaps por servicio (B1.5) |
| `scripts/` | Crear smoke test de conectividad (B1.7) |
| `Taskfile.yml` | Tarea `smoke` (y ajustes a `up`/`up:minimal` si aplica) |
| `docs/setup/local-k8s.md` | Documentar acceso local + Lens (B1.8) |
| `docs/adr/` | Registrar ADRs de Q3 (Redis) y Q4 (imagen pgvector) una vez resueltos |

---

## Trazabilidad al PRD

B1 es **infraestructura habilitante** del camino crítico:

- **Arquitectura §6 (Infra) + §1.2 roadmap (equivalencias por entorno)** → los 4 servicios in-cluster (Postgres-wire, Redis protocol, OpenSearch API, S3 API) materializan la capa de datos cloud-agnostic; el swap a managed (RDS/ElastiCache/AWS OpenSearch/S3) en B8 es solo values.
- **PRD §multi-tenancy + RLS** → Postgres+pgvector corriendo es el sustrato sobre el que B3 implementa el aislamiento por `org_id`/`project_id` con Row-Level Security.
- **AD-002 (revocación JWT, blacklist Redis)** → B1 entrega el Redis persistente que B2 usa para la blacklist.
- **AD-008 (cola Arq sobre Redis)** → mismo Redis sirve a la cola de workers en B3.
- **Embeddings (B4)** → pgvector (índice ivfflat/hnsw) + OpenSearch (BM25) instalados y estables.

---

## Plan de rollback

A diferencia de B0, **B1 SÍ despliega infraestructura stateful** — el blast radius incluye datos persistentes:

- **Rollback de manifiestos/charts**: `helm rollback mobeats-kb <rev>` o `git revert` de los commits + `helm upgrade`. Como B1 es local y dev, no hay datos de producción que migrar.
- **Cuidado con PVCs y CRDs**: `helm uninstall` **no borra** los PVCs ni las CRDs de CloudNativePG (resource-policy `keep`) — comportamiento esperado, documentado en B0. Para un reset limpio en local hay que borrar PVCs y el recurso `Cluster` a mano.
- **Sin estado crítico que perder**: al ser entorno local de dev, los datos son recreables; el smoke test (B1.7) reverifica el estado tras cualquier rollback.
- **Aditivo respecto a B0**: si B1 falla, se vuelve al scaffold de B0 (chart sin servicios desplegados) sin afectar nada productivo.

---

## Nota sobre Strict TDD en B1 (infraestructura, no código de app)

**Strict TDD está activo a nivel proyecto**, pero B1 es **infraestructura declarativa (Helm/K8s), sin lógica de aplicación**. Por lo tanto, el sub-agente de `sdd-apply` NO debe interpretar Strict TDD como "escribir unit tests de código antes del manifiesto". En B1, "testear" significa:

1. **`helm lint` + `helm template`** sobre el chart (validación estática de los manifiestos antes de desplegar).
2. **Smoke tests de conectividad (B1.7)** como criterio de aceptación end-to-end: pod de prueba → conexión exitosa a los 4 servicios.
3. **Verificación de estado del release** (`helm status` = `deployed`) y de los pods (`Running`/`Ready`, sin CrashLoopBackOff).

No hay unit tests de código de aplicación en B1 porque no hay código de aplicación. Esto debe quedar explícito en `design.md` y `tasks.md` para que `sdd-apply` no fuerce un ciclo TDD inaplicable.

---

## Riesgos

| # | Riesgo | Severidad | Mitigación |
|---|--------|-----------|------------|
| R1 | **OpenSearch en CrashLoopBackOff** (160 restarts en el deploy de prueba de B0) por config single-node/JVM/`vm.max_map_count` insuficiente | **Alta** | `discovery.type=single-node`, `OPENSEARCH_JAVA_OPTS` heap acotado, `vm.max_map_count=262144` (initContainer/sysctl), security plugin explícito; validar con `GET /_cluster/health` en el smoke test antes de dar B1 por cerrado |
| R2 | **MinIO regresión a distributed** (16 pods) si se pierde el override → post-install hook bloquea el release (`context deadline exceeded`) | Media | Mantener `mode: standalone` + `replicas: 1` en ambos values (ya corregido en B0, engram #476); el smoke test detecta el bucket |
| R3 | **Contención de RAM en Docker Desktop (Windows)** con los 4 servicios stateful + JVM de OpenSearch | Media | Perfil `values-local-minimal.yaml` con resources reducidos; documentar ≥8 GB asignados a Docker Desktop; OpenSearch heap mínimo |
| R4 | **Bootstrap de la extensión `vector` no se ejecuta** o la imagen pgvector elegida (Q4) no la trae | **Alta** | `postInitSQL`/`initdb` con `CREATE EXTENSION IF NOT EXISTS vector`; smoke test verifica `SELECT extversion FROM pg_extension WHERE extname='vector'` |
| R5 | **PVCs `hostpath` huérfanos** tras `helm uninstall` → reinstalación reusa datos viejos o falla por permisos | Media | Documentar el procedimiento de reset limpio (borrar PVCs + recurso `Cluster`); gotcha ya conocido de B0 |
| R6 | **Decisiones-gate Q3/Q4 sin resolver** bloquean B1.1 (Postgres) y B1.2 (Redis) | **Alta** | Resolver Q3 y Q4 al inicio de B1 (ver sección Decisiones); recomendaciones provistas abajo |
| R7 | **Confusión operator vs Cluster CR**: instalar el chart de CNPG NO crea la DB; falta el recurso `Cluster` | Media | Documentado en ADR-011 §Consecuencias; el `tasks.md` debe ser explícito sobre los dos pasos separados |

---

## Decisiones incorporadas y decisiones-gate a resolver

### Ya decidido (heredado de B0)
| ADR | Decisión |
|-----|----------|
| ADR-011 | Postgres+pgvector vía operator CloudNativePG; charts oficiales para OpenSearch y MinIO; sin Bitnami |
| — | MinIO `mode: standalone` en local (engram #476) |
| — | StorageClass `hostpath` en Docker Desktop local |

### Decisiones-gate que B1 DEBE resolver (input del equipo)

**Q3 — Vendor del chart de Redis** (diferido de B0, slot comentado en `Chart.yaml`)
- Opciones: (A) **Valkey** — fork OSS de Redis liderado por la Linux Foundation, drop-in compatible con el protocolo Redis, gobernanza abierta y updates de seguridad activos; (B) chart comunitario de Redis; (C) operator de Redis (Spotahome/OT-Container-Kit).
- **Recomendación: Valkey (A)**. Razones: (1) protocolo Redis idéntico → el código de B2/B3 no cambia (habla "Redis protocol", regla de oro del roadmap §1.2); (2) consistente con el criterio "sin Bitnami / fuentes con seguridad activa" de ADR-011 — Valkey tiene gobernanza Linux Foundation; (3) más liviano que un operator para un single-node local. Si el equipo prefiere minimizar sorpresas de compatibilidad, (B) chart comunitario de Redis es el fallback directo. Un operator (C) es over-engineering para B1 local.

**Q4 — Imagen de Postgres con pgvector para CloudNativePG** (diferido de B0)
- Opciones: (A) **`ghcr.io/cloudnative-pg/postgresql:16` con pgvector** (imagen community de CNPG que ya incluye extensiones, incluida `vector`); (B) **imagen custom** construida en `infra/docker/postgres-pgvector/` (FROM imagen base CNPG + instalar pgvector).
- **Recomendación: (A) imagen community CNPG con pgvector**. Razones: (1) menos superficie de mantenimiento — no hay imagen custom que parchear ni publicar; (2) actualizaciones de seguridad provistas por el proyecto CNPG (alineado con ADR-011); (3) `appVersion`/`imageName` se setea en el `Cluster` CR sin pipeline de build extra. La opción (B) custom solo se justifica si CNPG no publica una variante con pgvector para la versión de Postgres requerida (verificar disponibilidad de `:16` con pgvector al inicio de B1 vía context7/docs). **Acción de gate**: confirmar el tag exacto disponible antes de materializar el `Cluster` CR.

> Ambas decisiones (Q3, Q4) deben quedar registradas como ADRs nuevos una vez resueltas, antes de cerrar B1.

---

## Próximo paso

`/sdd-spec` y `/sdd-design` para `bloque-1-infraestructura-k8s`:
- **Spec**: requisitos Given/When/Then (RFC 2119) por servicio — persistencia, conectividad, extensión `vector` presente, OpenSearch `green/yellow`, bucket MinIO existente, Redis `PONG`.
- **Design**: resolver formalmente Q3 (Redis) y Q4 (imagen pgvector) con ADRs, definir la estructura del `Cluster` CR, secrets/configmaps, perfiles de recursos y el contrato del smoke test. Aclarar explícitamente el modo de "testing" de infraestructura (helm lint/template + smoke, no unit tests).
Luego `/sdd-tasks` para el checklist B1.1–B1.8.
