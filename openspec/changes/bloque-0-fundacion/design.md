# Diseño Técnico — Bloque 0: Fundación del repositorio y tooling

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-0-fundacion` |
| Documento | Technical Design |
| Estado | Draft (design) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-01 |
| Basado en | `proposal.md`, roadmap v0.1.0 §1+§4, arquitectura v0.1.0 (en pivote a v0.2.0) |
| Principio rector | Kubernetes-native, cloud-agnostic, AWS-first — protocolos estándar, NO vendor SDKs |

> Este documento es el **estándar fundacional** del proyecto. Lo que se decide acá rige B1–B8. Donde el roadmap o la arquitectura v0.1.0 contradicen el pivote cloud-agnostic (Cognito-only, BullMQ, EKS-only, docker-compose local), este diseño **supersede** esas decisiones y la arquitectura se actualiza a v0.2.0 durante el apply.

---

## 0. Resumen del enfoque

B0 no entrega features de usuario: entrega el **esqueleto ejecutable y las convenciones** sobre las que se construye todo. El diseño se apoya en una idea central que repito en cada sección:

> **El acoplamiento a un proveedor vive en UN solo lugar — detrás de un puerto.** El dominio nunca importa un SDK. La única diferencia entre local y AWS es un archivo de values de Helm.

Esto se materializa en cinco capas que diseñamos acá:

```mermaid
graph TB
    subgraph Repo["Monorepo (topología §1)"]
        BE["apps/backend — hexagonal (§2)"]
        FE["apps/frontend — placeholder"]
        CH["charts/ — Helm umbrella (§3)"]
        IN["infra/terraform — scaffold"]
        CI[".gitlab-ci.yml — pipeline (§7)"]
        TK["Taskfile.yml — dev tooling (§5)"]
    end
    BE -->|empaquetado por| CH
    FE -->|empaquetado por| CH
    CH -->|deploy local| K8S["Docker Desktop K8s + Lens (§4)"]
    CH -->|deploy AWS| EKS["EKS (B8)"]
    CI -->|build/test/deploy| CH
    TK -->|orquesta| K8S
    TK -->|orquesta| BE
```

La regla de oro de portabilidad — protocolos, no SDKs — se enforcea en DOS niveles independientes:
1. **En el código** (§2): `import-linter` prohíbe que el dominio o la aplicación importen adaptadores o SDKs.
2. **En el packaging** (§3): el swap `enabled:false` + `external<Service>.*` hace que el mismo chart hable Postgres-wire / Redis-protocol / S3-API contra un servicio in-cluster (local) o gestionado (AWS) sin tocar una línea de Python.

---

## 1. Topología del repo — Monorepo

### 1.1 Decisión

**Monorepo.** Un solo repositorio Git (`git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase`) contiene backend, frontend, charts, infra y docs. La justificación formal está en **ADR-CloudAgnostic-Monorepo** (§8).

### 1.2 Árbol completo

```
ai-knowledgebase/
├── apps/
│   ├── backend/                  # Python + FastAPI, hexagonal (detalle en §2)
│   │   ├── src/mobeats_kb/
│   │   ├── tests/
│   │   ├── pyproject.toml         # uv + ruff + mypy + pytest + import-linter
│   │   ├── Dockerfile             # multi-stage, imagen API+worker compartida
│   │   ├── Taskfile.yml           # tareas locales del backend (include desde raíz)
│   │   └── .python-version        # pin de versión (uv)
│   └── frontend/                 # Next.js 14 — PLACEHOLDER en B0 (se llena en B6)
│       ├── package.json           # mínimo, scaffold
│       └── Dockerfile             # placeholder
├── charts/
│   └── mobeats-kb/               # Helm umbrella (detalle en §3)
│       ├── Chart.yaml             # dependencies: CloudNativePG, OpenSearch, Redis, MinIO
│       ├── values.yaml            # defaults comunes
│       ├── values-local.yaml      # Docker Desktop K8s (in-cluster, enabled:true)
│       ├── values-local-minimal.yaml  # perfil RAM-restringido (R2) — sin SigNoz/Keycloak
│       ├── values-aws.yaml        # EKS (servicios gestionados, external*.* )
│       └── templates/
│           ├── _helpers.tpl       # labels estándar (§6), nombres
│           ├── api-deployment.yaml
│           ├── api-service.yaml
│           ├── worker-deployment.yaml
│           ├── rag-deployment.yaml
│           ├── ingress.yaml
│           └── NOTES.txt
├── infra/
│   └── terraform/                # SCAFFOLD vacío en B0 (se aplica en B8)
│       ├── modules/              # módulos reutilizables por capacidad
│       │   ├── network/          # VPC, subnets, SG
│       │   ├── eks/              # cluster + node groups
│       │   ├── data/             # RDS+pgvector, ElastiCache, OpenSearch Service
│       │   └── registry/         # ECR (espejo del registry GitLab si aplica)
│       └── environments/         # composición por entorno
│           ├── staging/
│           └── prod/
├── docs/
│   ├── adr/                       # ADR-NNN-slug.md (materializados en apply, §8)
│   ├── architecture/
│   │   └── mobeats-knowledgebase-architecture.md   # → actualizar a v0.2.0
│   ├── planning/
│   │   └── implementation-roadmap-v0.1.0.md
│   └── requirements/
│       ├── prd-knowledge-platform-v1.0.0.md
│       └── rfc-001-knowledge-mcp.md
├── .gitlab/
│   └── ci/                        # jobs incluidos por .gitlab-ci.yml (§7)
│       ├── lint.yml
│       ├── test.yml
│       ├── build.yml
│       └── deploy.yml
├── openspec/                      # artefactos SDD (ya existe)
├── scripts/                       # scripts auxiliares (verificación de cluster, bootstrap)
├── .gitlab-ci.yml                 # pipeline raíz: lint → test → build → deploy-* → qa-gate
├── Taskfile.yml                   # task runner raíz (§5)
├── .gitignore
├── .editorconfig
└── README.md
```

### 1.3 Rationale

| Decisión | Por qué |
|----------|---------|
| **Monorepo** | El backend, los charts y el frontend evolucionan acoplados por contrato (OpenAPI, values). Un solo PR puede cambiar un endpoint + su template Helm + el cliente del frontend de forma atómica. Versionado y trazabilidad únicos. Greenfield + equipo chico = el costo de coordinación de multi-repo no se justifica. |
| **`apps/` plural** | Anticipa más de un deployable (backend, frontend, y mañana el MCP server o el Mattermost bot del PRD). Cada uno con su `Dockerfile` y su `Taskfile.yml` incluible. |
| **`charts/` separado de `apps/`** | El packaging es transversal a los apps. El chart umbrella referencia las imágenes producidas por `apps/`, no vive dentro de ninguna. |
| **`infra/terraform/` con `modules/` + `environments/`** | Terraform modular por capacidad (regla §1.1.5 del roadmap). En B0 es scaffold vacío; B8 lo llena. Separar `modules` (reutilizables) de `environments` (composición) evita copy-paste entre staging/prod. |
| **`.gitlab/ci/` con includes** | Mantener `.gitlab-ci.yml` raíz delgado y los jobs por responsabilidad. GitLab CI soporta `include:` nativo. |
| **`docs/adr/`** | Las decisiones arquitectónicas se versionan como código, al lado del código que rigen. |

> **Cambio respecto de la arquitectura v0.1.0:** §6.3 de la arquitectura propone `docker compose up` para local. Eso queda **derogado** — el local es Kubernetes (Docker Desktop K8s), igual que prod. Eso es lo que garantiza paridad local↔AWS (regla no negociable §1.1.2 del roadmap).

---

## 2. Arquitectura hexagonal del backend

### 2.1 Árbol concreto (el esqueleto acordado)

```
apps/backend/src/mobeats_kb/
├── domain/                      # CERO dependencias externas. Solo stdlib + pydantic (value objects)
│   ├── entities/               # Organization, Project, Source, Chunk, User, ProjectRole
│   ├── value_objects/          # OrgId, ProjectId, SourceType, Role, Embedding
│   └── exceptions/             # DomainError, ForbiddenError, NotFoundError, ValidationError
├── ports/                      # ABCs puras — interfaces, sin implementación
│   ├── storage_port.py          # StoragePort  (S3 API)
│   ├── auth_port.py             # AuthPort     (OIDC: verify_token, get_claims)
│   ├── llm_port.py              # LLMPort      (generate, stream)
│   ├── queue_port.py            # QueuePort    (enqueue, status)
│   ├── search_port.py           # SearchPort   (index, lexical_search — OpenSearch API)
│   └── embedding_port.py        # EmbeddingPort (embed — Ollama HTTP)
├── application/
│   ├── use_cases/              # orquestación de negocio, depende solo de ports + domain
│   │   ├── ingest_document.py
│   │   ├── query_knowledge.py
│   │   ├── generate_document.py
│   │   └── validate_test_case.py
│   └── services/
│       ├── chunking.py          # 512 tokens, 10% overlap (lógica pura)
│       └── rbac.py              # autorización por recurso (usa AuthPort + reglas de dominio)
├── infrastructure/             # ÚNICO lugar que importa SDKs externos
│   ├── adapters/
│   │   ├── storage/            # S3Adapter (boto3 o aioboto3 / minio — S3 API)
│   │   ├── auth/               # OIDCAuthAdapter (python-jose + JWKS)
│   │   ├── llm/                # ClaudeAdapter (anthropic SDK) — swappable a Bedrock
│   │   ├── queue/              # ArqAdapter (arq)
│   │   ├── search/             # OpenSearchAdapter (opensearch-py)
│   │   └── embedding/          # OllamaAdapter (httpx contra Ollama API)
│   ├── persistence/
│   │   ├── postgres/           # asyncpg / SQLAlchemy + Alembic (migraciones)
│   │   └── redis/              # cliente Redis (cache + blacklist JWT, AD-002)
│   └── workers/                # entrypoints de Arq (ingestion, embedding, doc-gen)
├── api/
│   ├── main.py                  # app FastAPI, lifespan, OpenAPI
│   ├── routers/                 # query, documents, sources, validation
│   ├── middleware/              # auth (valida JWT), otel (tracing)
│   └── dependencies.py          # composition root — wiring de DI (puerto → adaptador)
└── rag/
    ├── graph.py                 # LangGraph StateGraph
    └── nodes/                   # query_analyzer, retriever, reranker, generator, validator
tests/
├── unit/                        # domain + application + rag nodes (sin I/O)
├── integration/                 # adapters contra servicios reales (testcontainers / cluster)
└── e2e/                         # flujo punta a punta vía API
pyproject.toml · Dockerfile · Taskfile.yml · .python-version
```

### 2.2 Regla de dependencia y cómo se enforcea

La regla unidireccional: **`api → application → domain`**, con `ports` como interfaces puras y solo `infrastructure/adapters` autorizado a importar SDKs externos.

```mermaid
graph LR
    API["api/"] --> APP["application/"]
    APP --> DOM["domain/"]
    APP -.depende de.-> PORTS["ports/ (ABCs)"]
    INFRA["infrastructure/adapters/"] -.implementa.-> PORTS
    RAG["rag/"] --> APP
    API -.wiring DI.-> INFRA
    style DOM fill:#2d5016,color:#fff
    style PORTS fill:#1a3a5c,color:#fff
    style INFRA fill:#5c1a1a,color:#fff
```

Reglas explícitas:
- `domain/` no importa NADA del proyecto fuera de sí mismo. No conoce `ports`, ni `application`, ni `infrastructure`.
- `application/` importa `domain` y `ports`. **Nunca** importa `infrastructure`.
- `infrastructure/adapters/` implementa los ABCs de `ports`. Es el único que importa `anthropic`, `arq`, `opensearch-py`, `boto3`, etc.
- `api/dependencies.py` es el **composition root**: el único lugar donde se instancian adaptadores concretos y se inyectan donde los use cases esperan un puerto.
- `rag/` consume `application`/`ports`; sus nodos reciben puertos por inyección, no instancian adaptadores.

#### Enforcement automático con `import-linter`

No alcanza con la convención: se enforcea en CI (§7) y localmente (`task lint`). `pyproject.toml` declara contratos:

```toml
[tool.importlinter]
root_package = "mobeats_kb"

[[tool.importlinter.contracts]]
name = "Hexagonal layers are respected"
type = "layers"
layers = [
    "mobeats_kb.api",
    "mobeats_kb.rag",
    "mobeats_kb.application",
    "mobeats_kb.ports",
    "mobeats_kb.domain",
]

[[tool.importlinter.contracts]]
name = "Domain is pure (no external SDKs)"
type = "forbidden"
source_modules = ["mobeats_kb.domain", "mobeats_kb.application"]
forbidden_modules = ["anthropic", "arq", "boto3", "aioboto3", "opensearch_py", "sqlalchemy", "asyncpg", "redis", "httpx"]

[[tool.importlinter.contracts]]
name = "Only adapters touch infrastructure SDKs"
type = "forbidden"
source_modules = ["mobeats_kb.domain", "mobeats_kb.application", "mobeats_kb.ports"]
forbidden_modules = ["mobeats_kb.infrastructure"]
```

Si alguien mete un `import boto3` en un use case, **el pipeline falla**. Así de fácil. La arquitectura deja de ser un PDF y pasa a ser un invariante verificable.

### 2.3 Mapeo de los 6 puertos a adaptadores

| Puerto (interfaz) | Protocolo estándar | Adaptador local | Adaptador AWS | SDK permitido (solo en adapter) |
|-------------------|-------------------|-----------------|---------------|----------------------------------|
| `StoragePort` | S3 API | MinIO | AWS S3 | `aioboto3` (o `minio`) |
| `AuthPort` | OIDC / OAuth2 | Keycloak | Cognito | `python-jose` + JWKS |
| `LLMPort` | HTTP (Messages API) | Claude API | Claude API o Bedrock | `anthropic` |
| `QueuePort` | Redis protocol | Redis | ElastiCache | `arq` (AD-008) |
| `SearchPort` | OpenSearch API | OpenSearch | AWS OpenSearch Service | `opensearch-py` |
| `EmbeddingPort` | HTTP (Ollama API) | Ollama + BGE-m3 | Ollama (node group) | `httpx` |

**El patrón clave:** cada puerto define el contrato en términos del protocolo, no del proveedor. `StoragePort.put_object(bucket, key, data)` es idéntico contra MinIO o S3 porque ambos hablan S3 API. El adapter elige el endpoint vía config; el use case no se entera.

### 2.4 Cómo este layout sirve a multi-tenancy

El aislamiento multi-tenant **nace en el dominio**, no en la capa de infra. Las entidades llevan `org_id` y `project_id` como ciudadanos de primera clase:

```python
# domain/entities/chunk.py  (esquemático)
@dataclass(frozen=True)
class Chunk:
    id: ChunkId
    source_id: SourceId
    project_id: ProjectId   # ← multi-tenancy a nivel dominio
    org_id: OrgId           # ← multi-tenancy a nivel dominio
    text: str
    embedding: Embedding | None
    source_type: SourceType
    source_url: str
    chunk_index: int
    language: str
    created_at: datetime
```

Esto habilita la estrategia de defensa en profundidad que ya prevé la arquitectura (§5.2):

```mermaid
graph TB
    REQ["Request con JWT<br/>{org_id, project_ids[], roles}"]
    MW["middleware/auth<br/>valida JWT + extrae claims"]
    RBAC["application/services/rbac<br/>¿puede operar sobre project_id?"]
    UC["use_case<br/>filtra por org_id/project_id"]
    PG["persistence/postgres<br/>SET app.current_org_id + RLS"]
    REQ --> MW --> RBAC --> UC --> PG
    PG -->|RLS policy| DB[("chunks<br/>USING org_id = current_setting")]
    style RBAC fill:#1a3a5c,color:#fff
    style DB fill:#2d5016,color:#fff
```

- **Capa 1 (aplicación):** el use case SIEMPRE filtra por `org_id`/`project_id` derivados del contexto autenticado.
- **Capa 2 (base de datos, RLS-ready):** el adaptador Postgres setea `app.current_org_id` por sesión/transacción, y B3 activará la RLS policy. Aunque un bug en la app olvide el filtro, la RLS de Postgres corta el acceso cross-tenant. B0 deja el layout y el contrato del adaptador listos para esto; la policy se materializa en B3.11.

> **Por qué importa que esté en el dominio:** si `org_id` viviera solo en una tabla o en un middleware, sería trivial filtrarlo accidentalmente en una refactor. Al ser parte de la entidad, el sistema de tipos y los tests de dominio lo protegen desde el centro.

### 2.5 Cómo este layout sirve a RBAC

RBAC = dos piezas hexagonales colaborando:

1. **`ports/auth_port.py` (`AuthPort`)** — abstrae la identidad. Define `verify_token(token) -> Claims` y `revoke(jti)`. El adaptador OIDC valida la firma contra el JWKS del IdP (Keycloak o Cognito, ambos OIDC) y consulta la blacklist Redis (AD-002). El dominio nunca sabe si atrás hay Keycloak o Cognito.

2. **`application/services/rbac.py`** — el servicio de autorización. Recibe los `Claims` (org_id, project_ids[], roles{}) y el recurso solicitado, y decide permitir/denegar **antes** de ejecutar el use case. Las reglas (qué puede hacer cada rol del PRD: `org_admin`, `project_manager`, `analyst`, `qa`, `viewer`) viven acá como lógica de aplicación pura — testeable sin red.

```python
# application/services/rbac.py  (esquemático)
class RbacService:
    def authorize(self, claims: Claims, action: Action, project_id: ProjectId) -> None:
        if project_id not in claims.project_ids:
            raise ForbiddenError(...)                      # no pertenece al proyecto
        role = claims.roles.get(project_id, Role.NONE)
        if not _PERMISSIONS[role].allows(action):
            raise ForbiddenError(...)                      # rol insuficiente
```

> **Cambio respecto de la arquitectura v0.1.0:** la arquitectura describe un "RBAC Service en Node.js" como componente separado. En el pivote **no hay un servicio RBAC aparte**: RBAC es un `application/service` dentro del backend Python, invocado por el middleware antes de cada operación. Menos red, menos latencia, una sola codebase. La validación de JWT y la autorización ocurren en proceso.

### 2.6 Setup uv / ruff / mypy / pytest

`pyproject.toml` único en `apps/backend/`, gestionado con **uv** (AD-uv, §8):

```toml
[project]
name = "mobeats-kb"
requires-python = ">=3.12"
dependencies = [
    "fastapi", "uvicorn[standard]", "pydantic", "pydantic-settings",
    "arq", "anthropic", "opensearch-py", "aioboto3",
    "sqlalchemy[asyncio]", "asyncpg", "alembic", "redis",
    "python-jose[cryptography]", "httpx", "langgraph",
    "opentelemetry-sdk", "opentelemetry-instrumentation-fastapi",
]

[dependency-groups]   # uv dependency groups (dev)
dev = ["ruff", "mypy", "pytest", "pytest-asyncio", "pytest-cov", "import-linter", "testcontainers"]

[tool.ruff]
target-version = "py312"
line-length = 100
[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "ASYNC", "S", "C4"]   # incl. isort, bugbear, async, security

[tool.mypy]
python_version = "3.12"
strict = true
plugins = ["pydantic.mypy"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
addopts = "--cov=mobeats_kb --cov-report=term-missing"
```

- **uv** maneja venv + lockfile (`uv.lock`, commiteado) + sync reproducible. Comandos: `uv sync`, `uv run`.
- **ruff** = linter + formatter (reemplaza black + isort + flake8). Un solo tool, rapidísimo.
- **mypy `strict = true`** desde el día uno — greenfield, no hay deuda de tipos que migrar.
- **pytest** con tres capas (`unit`/`integration`/`e2e`). Cobertura objetivo ≥80% (arquitectura §8 stage 2), aún no enforzada en B0 (no hay código).

> **Nota sobre Strict TDD (R4):** hoy `strict_tdd: false` porque no hay runner. B0 instala pytest. Al cerrar B0 hay que **re-correr `sdd-init`** para que detecte pytest y active Strict TDD en B3+. Esto está flagueado en el proposal (R4) y lo repetimos en Preguntas abiertas.

---

## 3. Diseño del Helm umbrella

### 3.1 Estructura del chart

Un único chart umbrella `charts/mobeats-kb/` que (a) declara como **dependencias** los servicios de datos de terceros y (b) define en `templates/` los workloads propios (api, worker, rag, frontend).

```yaml
# charts/mobeats-kb/Chart.yaml  (esquemático)
apiVersion: v2
name: mobeats-kb
version: 0.1.0           # versión del chart (SemVer)
appVersion: "0.2.0"      # versión de la app
dependencies:
  - name: cloudnative-pg          # OPERATOR para Postgres+pgvector
    repository: https://cloudnative-pg.github.io/charts
    version: "~0.x"
    condition: cloudnative-pg.enabled
  - name: opensearch              # chart oficial OpenSearch
    repository: https://opensearch-project.github.io/helm-charts
    version: "~2.x"
    condition: opensearch.enabled
  - name: redis                   # chart oficial (ver Pregunta abierta Q3)
    repository: <redis-official>
    version: "~x"
    condition: redis.enabled
  - name: minio                   # chart oficial MinIO
    repository: https://charts.min.io
    version: "~x"
    condition: minio.enabled
```

> **Matiz importante sobre CloudNativePG:** CloudNativePG es un **operator**, no un chart de "una base de datos". Su chart instala el operator (CRDs + controller). El recurso `Cluster` de Postgres se declara como un manifiesto propio en `templates/postgres-cluster.yaml`, apuntando a una imagen con pgvector. Esto es distinto del modelo Bitnami (chart = instancia directa). Lo dejamos explícito acá para que B1 no se confunda.

### 3.2 Por qué CloudNativePG y no Bitnami

**ADR-CloudNativePG (§8).** Resumen del rationale:

- **Bitnami se autodestruyó como opción gratuita en 2025:** movió su catálogo libre a `bitnamilegacy` **sin actualizaciones de seguridad**. Construir la fundación sobre imágenes sin parches de seguridad es inaceptable para una plataforma enterprise.
- **CloudNativePG es un operator CNCF maduro, cloud-agnostic por diseño:** maneja primarios/réplicas, failover, backups (a S3/MinIO vía S3 API — encaja con nuestro `StoragePort`), y point-in-time recovery, todo declarativo. Corre idéntico en Docker Desktop K8s y en EKS.
- **pgvector:** se habilita con una imagen Postgres que incluya la extensión + `CREATE EXTENSION vector` en el bootstrap del `Cluster`. CloudNativePG soporta imágenes custom.
- **Alineado con el principio:** Postgres-wire es el protocolo; CloudNativePG es solo el operator que lo levanta. En AWS, `values-aws.yaml` apaga el operator y apunta a RDS — el código no cambia.

### 3.3 Charts oficiales para OpenSearch / Redis / MinIO

Misma lógica: **charts oficiales del proyecto upstream**, no de un repackager que pueda discontinuar el soporte gratuito.

- **OpenSearch:** chart oficial de `opensearch-project`. Single-node en local, multi-node en AWS (o AWS OpenSearch Service vía values-aws).
- **MinIO:** chart oficial de `min.io`. Habla S3 API → en AWS se reemplaza por S3 real sin tocar el `StoragePort`.
- **Redis:** acá hay una **pregunta abierta (Q3)** — el chart "oficial" de Redis más usado históricamente ERA el de Bitnami, que cae en el mismo problema. Alternativas: Redis chart de la comunidad, Valkey (fork open-source de Redis tras el cambio de licencia), o el operator de Redis. Lo flageo en §9 en lugar de inventar.

### 3.4 Patrón de swap local ↔ AWS

La **única** diferencia entre entornos es el archivo de values. El mecanismo: cada dependencia tiene una `condition: <svc>.enabled` y, cuando se apaga, los workloads leen un endpoint externo desde `external<Service>.*`.

```yaml
# values-local.yaml  (in-cluster: todo prendido)
cloudnative-pg: { enabled: true }
opensearch:      { enabled: true }
redis:           { enabled: true }
minio:           { enabled: true }
externalPostgres:   { enabled: false }
externalRedis:      { enabled: false }
externalOpenSearch: { enabled: false }
externalS3:         { enabled: false }
```

```yaml
# values-aws.yaml  (servicios gestionados: todo apagado in-cluster)
cloudnative-pg: { enabled: false }
opensearch:      { enabled: false }
redis:           { enabled: false }
minio:           { enabled: false }
externalPostgres:   { enabled: true, host: <rds-endpoint>,        secretRef: pg-creds }
externalRedis:      { enabled: true, host: <elasticache-endpoint>, secretRef: redis-creds }
externalOpenSearch: { enabled: true, host: <aws-os-endpoint>,      secretRef: os-creds }
externalS3:         { enabled: true, endpoint: <s3-or-regional>,    secretRef: s3-creds, bucket: <bucket> }
```

```mermaid
graph LR
    subgraph local["values-local.yaml"]
        APIl["api pod"] -->|in-cluster svc| PGl[("CloudNativePG")]
        APIl --> OSl[("OpenSearch")]
        APIl --> Rl[("Redis")]
        APIl --> Ml[("MinIO")]
    end
    subgraph aws["values-aws.yaml"]
        APIa["api pod"] -->|externalPostgres.host| RDS[("RDS+pgvector")]
        APIa -->|externalOpenSearch.host| AOS[("AWS OpenSearch")]
        APIa -->|externalRedis.host| EC[("ElastiCache")]
        APIa -->|externalS3.endpoint| S3[("S3")]
    end
    style local fill:#0d1b2a,color:#fff
    style aws fill:#1b2a0d,color:#fff
```

Los `templates/` resuelven el endpoint con un helper: si `<svc>.enabled` → usar el service in-cluster; si `external<svc>.enabled` → inyectar `external<svc>.host` como env var del pod. El pod siempre recibe un `DATABASE_URL`/`REDIS_URL`/etc.; no sabe ni le importa de dónde salió.

> **Esto cierra el círculo con §2:** el código habla protocolos (§2.3), el chart resuelve endpoints (§3.4). Ninguna de las dos capas conoce el proveedor. Eso ES cloud-agnostic, de verdad, no en el PowerPoint.

---

## 4. Kubernetes local — Docker Desktop K8s + Lens

### 4.1 Decisión

**Docker Desktop con Kubernetes habilitado** como cluster local + **Lens** como IDE de observación del cluster. **ADR-DockerDesktopK8s (§8).**

Rationale: el equipo es Windows 11 first. Docker Desktop ya está instalado para builds; activar su K8s integrado es un checkbox, sin instalar otra herramienta (vs kind/minikube que requieren setup adicional). Lens da visibilidad gráfica de pods/logs/recursos sin memorizar `kubectl`. Para CI y para quien prefiera CLI, `kind` queda documentado como alternativa equivalente.

### 4.2 Setup documentado (va en `docs/` durante apply)

```bash
# 1. Habilitar Kubernetes en Docker Desktop:
#    Settings → Kubernetes → Enable Kubernetes → Apply & Restart

# 2. Verificar contexto
kubectl config use-context docker-desktop
kubectl cluster-info

# 3. Crear namespaces (§6)
kubectl create namespace mobeats-kb-local
kubectl create namespace mobeats-kb-infra      # operators (CloudNativePG, ingress)

# 4. Instalar nginx-ingress
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm install ingress-nginx ingress-nginx/ingress-nginx -n mobeats-kb-infra

# 5. (Lens) Conectar al contexto docker-desktop → ver pods/logs/eventos
```

### 4.3 Namespaces

| Namespace | Contenido |
|-----------|-----------|
| `mobeats-kb-local` | workloads de la app + servicios de datos (dev local) |
| `mobeats-kb-infra` | operators y componentes de plataforma (CloudNativePG operator, nginx-ingress) |
| `mobeats-kb-staging` / `mobeats-kb-prod` | reservados para AWS (B8) |

### 4.4 El gotcha del PVC `hostpath`

**Problema:** el provisioner de storage por defecto de Docker Desktop K8s (`docker.io/hostpath`) crea PVs en el filesystem de la VM de Docker Desktop. Esto tiene tres trampas que hay que documentar para que B1 no pierda horas:

1. **Los datos NO sobreviven a "Reset Kubernetes Cluster"** ni a un reset de la VM de Docker Desktop. Un `Cluster` de CloudNativePG con datos se puede perder si reseteás el cluster local. En dev no es crítico (los datos son de prueba), pero hay que SABERLO.
2. **`ReadWriteMany` no está garantizado** con hostpath — solo `ReadWriteOnce`. Diseñar los charts para no asumir RWX en local.
3. **El binding es inmediato/local-node** — en single-node no hay drama, pero los `StatefulSet` deben tolerar el `storageClassName: hostpath` por defecto. Documentar que en `values-local.yaml` el `storageClass` se deja vacío o `hostpath`, mientras que `values-aws.yaml` usa `gp3`/`ebs-csi`.

### 4.5 Perfil minimal para contención de RAM en Windows (R2)

**Problema (R2):** el stack completo (CloudNativePG + OpenSearch + Redis + MinIO + Keycloak + SigNoz + Ollama) en Docker Desktop sobre Windows compite por RAM y puede ahogar la máquina de dev. OpenSearch y SigNoz son los más pesados; Ollama carga el modelo en memoria.

**Mitigación — `values-local-minimal.yaml`:** un perfil reducido para el desarrollo diario que apaga lo no esencial:

```yaml
# values-local-minimal.yaml  (dev diario, RAM-restringido)
signoz:    { enabled: false }   # observabilidad: prender solo cuando se trabaja B7
keycloak:  { enabled: false }   # auth: usar un JWT stub/mock en dev de features no-auth
opensearch:
  enabled: true
  resources: { requests: { memory: "512Mi" }, limits: { memory: "1Gi" } }
  replicas: 1
ollama:
  enabled: false                # prender solo cuando se trabaja embeddings (B4)
```

Recomendación operativa documentada: asignarle a Docker Desktop **al menos 8 GB de RAM** (Settings → Resources), y usar `values-local-minimal.yaml` salvo cuando se esté trabajando específicamente la pieza pesada (B4 embeddings, B7 observabilidad). El `values-local.yaml` "full" queda para integración completa.

> **Estos charts NO se instalan en B0.** B0 solo deja el scaffold con las dependencias declaradas y los values escritos. El deploy real de servicios stateful es B1 (está explícito en Out of Scope del proposal). `values-local-minimal.yaml` se crea acá como artefacto, se ejercita en B1.

---

## 5. Dev tooling — Taskfile (go-task)

### 5.1 Decisión

**[Taskfile](https://taskfile.dev) (go-task)** como task runner único. **ADR-Taskfile (§8).**

Rationale vs Makefile: `make` es frágil en Windows (requiere instalar make, sintaxis de tabs, mal soporte de variables). Taskfile es un binario Go cross-platform (un `task` y listo en Win/Mac/Linux), YAML legible, soporta includes por subdirectorio, dependencias entre tareas y variables nativas. Windows 11 first → Taskfile gana.

### 5.2 Diseño: raíz + includes

`Taskfile.yml` raíz orquesta y delega; cada app tiene su `Taskfile.yml` incluible.

```yaml
# Taskfile.yml (raíz)  — esquemático
version: '3'

includes:
  backend:  { taskfile: ./apps/backend/Taskfile.yml,  dir: ./apps/backend }
  frontend: { taskfile: ./apps/frontend/Taskfile.yml, dir: ./apps/frontend, optional: true }

vars:
  NAMESPACE: mobeats-kb-local
  RELEASE:   mobeats-kb
  CHART:     ./charts/mobeats-kb

tasks:
  context:
    desc: "Show & switch to the local K8s context, list namespaces"
    cmds:
      - kubectl config use-context docker-desktop
      - kubectl get namespaces

  up:
    desc: "Deploy the umbrella chart into the local cluster (local profile)"
    cmds:
      - kubectl get namespace {{.NAMESPACE}} || kubectl create namespace {{.NAMESPACE}}
      - helm dependency update {{.CHART}}
      - helm upgrade --install {{.RELEASE}} {{.CHART}} -n {{.NAMESPACE}} -f {{.CHART}}/values-local.yaml

  up:minimal:
    desc: "Deploy with the RAM-restricted profile (R2 mitigation)"
    cmds:
      - helm upgrade --install {{.RELEASE}} {{.CHART}} -n {{.NAMESPACE}} -f {{.CHART}}/values-local-minimal.yaml

  down:
    desc: "Uninstall the release from the local cluster"
    cmds:
      - helm uninstall {{.RELEASE}} -n {{.NAMESPACE}}

  logs:
    desc: "Tail logs of a component. Usage: task logs -- api"
    cmds:
      - kubectl logs -n {{.NAMESPACE}} -l app.kubernetes.io/component={{.CLI_ARGS}} -f --tail=200

  lint:
    desc: "Lint everything (delegates to apps)"
    cmds:
      - task: backend:lint

  test:
    desc: "Run all tests (delegates to apps)"
    cmds:
      - task: backend:test
```

```yaml
# apps/backend/Taskfile.yml  — esquemático
version: '3'
tasks:
  install: { desc: "Sync deps with uv",     cmds: ["uv sync"] }
  lint:
    desc: "ruff + mypy + import-linter (enforces hexagonal boundaries, §2.2)"
    cmds:
      - uv run ruff check .
      - uv run ruff format --check .
      - uv run mypy src
      - uv run lint-imports         # import-linter
  test:    { desc: "pytest with coverage",  cmds: ["uv run pytest"] }
```

### 5.3 Tareas mínimas que B0 debe entregar

| Tarea | Qué hace | Nota |
|-------|----------|------|
| `task context` | Conmuta a `docker-desktop`, lista namespaces | Verificación de §4 |
| `task up` | `helm upgrade --install` con `values-local.yaml` | En B0 instala scaffold (chart sin servicios) |
| `task up:minimal` | Idem con `values-local-minimal.yaml` | Mitigación R2 |
| `task down` | `helm uninstall` | Limpieza |
| `task logs -- <component>` | Tail de logs por label `component` | Usa labels de §6 |
| `task lint` | ruff + mypy + import-linter | Mismo comando que corre CI (§7) |
| `task test` | pytest | Aún sin tests reales en B0 |

> **Entregable de B0 (del roadmap):** "`task up` levanta un namespace vacío en el cluster local, Lens muestra el contexto". El chart en B0 puede tener cero o mínimos workloads — lo que importa es que la maquinaria (`task` → `helm` → cluster) funcione punta a punta.

---

## 6. Convenciones de naming

Convención completa, con ejemplos. Esto rige TODO el proyecto y se documenta en `docs/` durante apply.

### 6.1 Servicios (workloads)

Prefijo `mobeats-kb-{rol}`:

| Servicio | Nombre |
|----------|--------|
| API FastAPI | `mobeats-kb-api` |
| Workers (Arq) | `mobeats-kb-worker` |
| RAG Engine | `mobeats-kb-rag` |
| Frontend | `mobeats-kb-frontend` |

### 6.2 Namespaces

`mobeats-kb-{entorno}`:

`mobeats-kb-local` · `mobeats-kb-staging` · `mobeats-kb-prod` · `mobeats-kb-infra` (operators/plataforma)

### 6.3 Labels Kubernetes

Labels estándar `app.kubernetes.io/*` + label propio de entorno. Ejemplo en un Deployment de la API:

```yaml
metadata:
  labels:
    app.kubernetes.io/name: mobeats-kb-api
    app.kubernetes.io/part-of: mobeats-kb
    app.kubernetes.io/version: "0.2.0"
    app.kubernetes.io/managed-by: Helm
    app.kubernetes.io/component: api        # api | worker | rag | frontend
    mobeats.io/env: local                   # local | staging | prod
```

> El label `app.kubernetes.io/component` es el que usa `task logs -- <component>` (§5) para seleccionar pods. Coherencia entre tooling y convención.

### 6.4 Imágenes de contenedor

Registry: GitLab Container Registry en `git.mobeats.com.ar:5050`.

```
git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase/{api,worker,frontend}:<tag>
```

Política de tags:
- **Releases:** SemVer — `:0.2.0`, `:1.0.0`.
- **CI (builds de rama):** `branch-shortSHA` — p.ej. `:main-a1b2c3d`, `:feature-auth-9f8e7d6`.

> `api` y `worker` pueden compartir imagen (mismo backend, distinto entrypoint) — el `worker` arranca el runtime de Arq, la `api` arranca uvicorn. Una imagen, dos comandos. Reduce build time y superficie.

### 6.5 ADRs

`docs/adr/ADR-NNN-slug.md` — numeración secuencial, slug en kebab-case. Ejemplos: `docs/adr/ADR-001-backend-python-fastapi.md`, `docs/adr/ADR-008-queue-arq.md`.

> **Nota de numeración:** los IDs de decisión del roadmap (AD-001, AD-008, …) NO son secuenciales ni contiguos. Hay que mapearlos a ADR-NNN. Propongo conservar el número del roadmap cuando existe (AD-001 → ADR-001, AD-002 → ADR-002, AD-003 → ADR-003, AD-008 → ADR-008, AD-010 → ADR-010) y asignar números nuevos a las decisiones de fundación que el roadmap no numeró (CloudNativePG, uv, Taskfile, monorepo, Docker Desktop K8s) — sugiero ADR-011 en adelante. Esto se cierra en §9 (Q1) por si el equipo prefiere renumerar todo secuencialmente.

---

## 7. CI/CD — GitLab CI

### 7.1 Decisión

**GitLab CI**, host confirmado `git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase`, Container Registry en `:5050`. **ADR-010 (§8).**

### 7.2 Stages del pipeline

```
lint → test → build → deploy-staging → qa-gate → deploy-prod
```

```mermaid
graph LR
    L["lint<br/>ruff + mypy<br/>+ import-linter"] --> T["test<br/>pytest + cov ≥80%"]
    T --> B["build<br/>docker build<br/>→ push registry :5050"]
    B --> DS["deploy-staging<br/>helm upgrade -f values-aws.yaml<br/>(EKS staging) + smoke /health"]
    DS --> QA["qa-gate<br/>RAGAS · Playwright · k6<br/>(paralelo, cualquiera bloquea)"]
    QA --> DP["deploy-prod<br/>blue-green"]
    style L fill:#1a3a5c,color:#fff
    style QA fill:#5c4a1a,color:#fff
```

### 7.3 Qué entrega B0 vs qué madura después

| Stage | B0 | Madura en |
|-------|-----|-----------|
| `lint` | ✅ funcional — corre `task backend:lint` (ruff + mypy + import-linter) | — |
| `test` | ✅ funcional — corre `task backend:test` (pytest; sin tests reales aún, pero el job existe y pasa) | B3+ con tests reales |
| `build` | scaffold — job que hace `docker build` + push al registry (puede activarse ya) | B3+ |
| `deploy-staging` | placeholder | B8 (necesita EKS) |
| `qa-gate` | placeholder | B5 (RAGAS) / B6 (Playwright) / B8 |
| `deploy-prod` | placeholder | B8 |

> El objetivo de B0 es **lint + test funcionando** en el pipeline (es lo que pide el proposal §7 y B0.8 del roadmap). El resto es scaffold que se llena bloque a bloque.

### 7.4 `.gitlab-ci.yml` con includes

```yaml
# .gitlab-ci.yml  (raíz) — esquemático
stages: [lint, test, build, deploy-staging, qa-gate, deploy-prod]

include:
  - local: .gitlab/ci/lint.yml
  - local: .gitlab/ci/test.yml
  - local: .gitlab/ci/build.yml
  - local: .gitlab/ci/deploy.yml

variables:
  IMAGE_REGISTRY: git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase
  IMAGE_TAG: ${CI_COMMIT_REF_SLUG}-${CI_COMMIT_SHORT_SHA}   # branch-shortSHA (§6.4)
```

```yaml
# .gitlab/ci/lint.yml — esquemático
lint:backend:
  stage: lint
  image: ghcr.io/astral-sh/uv:python3.12-bookworm
  script:
    - cd apps/backend
    - uv sync
    - uv run ruff check .
    - uv run mypy src
    - uv run lint-imports           # enforcea hexagonal (§2.2) en CI
```

### 7.5 Estrategia de runners: K8s-native

**Recomendación:** GitLab Runner con el **Kubernetes executor**, corriendo dentro del cluster (en `mobeats-kb-infra` o un cluster de CI dedicado). Cada job spawnea un pod efímero. Coherente con el principio "Kubernetes en todos lados" y escala solo. Para build de imágenes se usa **Kaniko** o **BuildKit rootless** (build de contenedores sin Docker daemon, requisito en K8s executor).

### 7.6 Riesgo R1 — verificar que existan runners

**R1 (severidad Alta):** si la instancia self-hosted de GitLab no tiene runners configurados/activos, el pipeline no ejecuta — y B0 no puede validar lint+test en CI.

Mitigación (primera tarea de la fase CI):
1. Verificar runners activos: `GET /projects/:id/runners` vía API GitLab, o en la UI Settings → CI/CD → Runners.
2. Si no hay → instalar **GitLab Runner con Kubernetes executor** en el cluster (Helm chart oficial de GitLab Runner), registrarlo contra el proyecto.
3. Confirmar con un pipeline trivial (un job `echo`) antes de cablear lint/test reales.

> Esto está en Preguntas abiertas (Q2) porque depende de acceso a la instancia GitLab que B0 no controla directamente.

---

## 8. ADRs (Architecture Decision Records)

Formato: **Context / Decision / Consequences / Alternatives considered**. Se materializan en `docs/adr/ADR-NNN-slug.md` durante el apply. El contenido es el siguiente.

---

### ADR-001 — Backend: Python + FastAPI

- **Status:** Accepted (2026-06-01)
- **Context:** El backend cubre API HTTP + workers async + orquestación RAG. El roadmap exigía resolver el lenguaje (AD-001 🔴, bloquea B3+). El ecosistema de AI/RAG (LangGraph, embeddings, clientes LLM) es nativo de Python; mezclar lenguajes (p.ej. API en Node, RAG en Python) duplica modelos, serialización y deuda.
- **Decision:** **Python ≥3.12 + FastAPI** como único lenguaje del backend (API y workers comparten codebase y modelos de dominio). Arquitectura hexagonal (ports & adapters).
- **Consequences:**
  - (+) Un solo lenguaje, un solo conjunto de tipos/entidades de dominio compartido entre API y workers.
  - (+) FastAPI genera OpenAPI automáticamente (cumple PRD DoD §10.1 desde el día uno) y es async-first (encaja con Arq y httpx).
  - (+) Acceso directo y de primera clase a LangGraph, `anthropic`, `opensearch-py`, etc.
  - (−) Python async exige disciplina (no mezclar sync/async I/O); se mitiga con ruff regla `ASYNC` y mypy strict.
  - (−) Menor performance bruta que Go/Rust; irrelevante porque el cuello de botella es LLM/IO, no CPU.
- **Alternatives considered:**
  - *Node.js/TypeScript:* lo asumía la arquitectura v0.1.0 (RBAC y bot en Node, BullMQ). Rechazado: el core RAG es Python; tener el LLM/RAG en un lenguaje y la API en otro fragmenta el dominio.
  - *Go:* excelente para la API, pobre para RAG/ML (ecosistema inmaduro). Rechazado por el costo de integrar el stack de AI.

---

### ADR-008 — Cola de tareas: Arq

- **Status:** Accepted (2026-06-01)
- **Context:** Operaciones costosas (ingesta, embeddings, generación de documentos) deben ser asíncronas con retry y dead-letter (arquitectura §3.5, §4.1, §4.3). La arquitectura v0.1.0 nombraba **BullMQ**, que es **Node.js** — incompatible con la decisión ADR-001 (backend Python).
- **Decision:** **Arq** (async, Redis-backed) como sistema de cola. **Celery** queda documentado como fallback si Arq se queda corto (p.ej. routing complejo, broker no-Redis).
- **Consequences:**
  - (+) Async-native (asyncio), encaja perfecto con FastAPI async sin thread pools.
  - (+) Redis-backed → reutiliza el mismo Redis del cache y de la blacklist JWT (AD-002). Un servicio menos.
  - (+) Ligero, simple de operar; el `QueuePort` lo abstrae (el dominio no conoce Arq).
  - (−) Ecosistema más chico que Celery (menos integraciones, menos features de routing). Mitigado: el puerto permite cambiar a Celery sin tocar use cases.
  - (−) DLQ no es first-class como en BullMQ; se implementa en el adapter (retry + cola de fallidos).
- **Alternatives considered:**
  - *BullMQ:* descartado por ser Node — rompería ADR-001.
  - *Celery:* más maduro pero más pesado y con sintaxis sync-first; queda como fallback explícito.
  - *RQ / Dramatiq:* RQ es sync; Dramatiq viable pero Arq tiene mejor integración asyncio. 

---

### ADR-002 — Revocación de JWT: blacklist en Redis + tokens de vida corta

- **Status:** Accepted (2026-06-01)
- **Context:** RBAC requiere poder **revocar** un token en tiempo real (logout, baja de usuario, cambio de permisos) — AD-002 🔴, bloquea B2. Los JWT son stateless por diseño: una vez firmados, valen hasta expirar. Sin mecanismo de revocación, un token comprometido sigue siendo válido hasta su `exp`.
- **Decision:** **Tokens de vida corta** (access token ~15 min) + **blacklist en Redis** indexada por `jti` (JWT ID). En cada request, el `AuthPort` valida firma (JWKS) Y consulta si el `jti` está en la blacklist. El refresh token (vida más larga) permite renovar sin re-login. La entrada en blacklist expira (TTL) cuando el token original habría expirado igual — la blacklist nunca crece sin límite.
- **Consequences:**
  - (+) Revocación efectiva en < 1 request, sin esperar al `exp`.
  - (+) Reutiliza el Redis ya presente (cache + cola Arq). Cero infra nueva.
  - (+) Funciona idéntico con Keycloak (local) y Cognito (AWS) — la blacklist es nuestra, el IdP solo firma.
  - (−) Cada request consulta Redis (latencia ~sub-ms; aceptable). Mitigable con cache local de corta vida si hiciera falta.
  - (−) Si Redis cae, hay que decidir fail-open vs fail-closed (recomendación: fail-closed para revocaciones críticas). Se diseña en B2.
- **Alternatives considered:**
  - *Solo tokens de vida corta (sin blacklist):* simple, pero deja una ventana de hasta 15 min donde un token revocado sigue válido. Insuficiente para "revocación en tiempo real".
  - *Introspección OAuth2 contra el IdP en cada request:* mueve la verdad al IdP, pero acopla cada request a Keycloak/Cognito (latencia + disponibilidad del IdP). Rechazado por acoplamiento.
  - *Tokens opacos + sesión server-side:* tira el beneficio stateless del JWT. Rechazado.

---

### ADR-003 — Schema de `config` por `source.type`: JSON Schema

- **Status:** Accepted (2026-06-01)
- **Context:** El endpoint `POST /projects/{id}/sources` recibe un `config` que es **distinto según el `type`** de la fuente (`google_drive`, `openproject`, `transcript`, `video`) — arquitectura §5.1. Sin un contrato por tipo, el `config` es un JSON arbitrario imposible de validar, documentar o versionar. AD-003 🔴, bloquea B3 (sources).
- **Decision:** Definir un **JSON Schema por cada `source.type`**. La validación se hace en la capa de API (Pydantic puede generar/consumir JSON Schema), seleccionando el schema según el `type` recibido. Los schemas se versionan en el repo y se referencian desde la OpenAPI.
- **Consequences:**
  - (+) Validación declarativa y temprana — un `config` mal formado se rechaza con 422 antes de encolar nada.
  - (+) Auto-documentación: el JSON Schema alimenta la OpenAPI; el frontend sabe qué campos pedir por tipo.
  - (+) Extensible: agregar un `source.type` nuevo = agregar un schema, sin tocar el resto.
  - (+) Estándar interoperable (JSON Schema), no un formato casero.
  - (−) Hay que mantener un schema por tipo en sync con el connector correspondiente. Mitigado: viven juntos en el repo.
- **Alternatives considered:**
  - *`config` libre (dict sin validar):* máximo acoplamiento implícito, rompe en runtime. Rechazado.
  - *Una sola clase Pydantic con todos los campos opcionales:* pierde la validación por tipo (un campo de Drive aceptado en una fuente de video). Rechazado.
  - *Discriminated unions de Pydantic puras (sin exponer JSON Schema):* válido internamente, pero JSON Schema es más portable para documentación/frontend. Se usa Pydantic con `discriminator` Y se expone su JSON Schema — lo mejor de ambos.

---

### ADR-010 — CI/CD: GitLab CI

- **Status:** Accepted (2026-06-01)
- **Context:** El proyecto necesita pipeline de integración/deploy. La arquitectura v0.1.0 mencionaba GitLab CI pero el roadmap lo dejó abierto (AD-010 🟡: "doc dice GitLab; repo es git"). Se confirmó el host: `git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase`, con Container Registry en `:5050`.
- **Decision:** **GitLab CI** como plataforma CI/CD. Pipeline de 6 stages (lint → test → build → deploy-staging → qa-gate → deploy-prod). Runners con **Kubernetes executor** in-cluster (coherente con K8s-everywhere). Imágenes al Container Registry de GitLab.
- **Consequences:**
  - (+) Integrado al mismo GitLab donde vive el código y el registry — un solo sistema, un solo login.
  - (+) `include:` permite modularizar el pipeline (`.gitlab/ci/*.yml`).
  - (+) K8s executor = runners efímeros que escalan solos, alineado al principio arquitectónico.
  - (−) Self-hosted: requiere que existan runners configurados (riesgo R1). Mitigación en §7.6.
  - (−) Acopla el flujo a GitLab; aceptable porque el repo ya vive ahí (no introduce dependencia nueva).
- **Alternatives considered:**
  - *GitHub Actions:* el repo no está en GitHub. Rechazado.
  - *Jenkins:* más pesado de operar, sin integración nativa con el registry de GitLab. Rechazado.

---

### ADR-011 — Postgres+pgvector vía CloudNativePG (no Bitnami)

- **Status:** Accepted (2026-06-01)
- **Context:** Necesitamos Postgres con pgvector en K8s, idéntico local y en AWS. El camino "default" histórico (chart de Bitnami) dejó de ser viable: en 2025 Bitnami movió su catálogo gratuito a `bitnamilegacy` **sin actualizaciones de seguridad**.
- **Decision:** Usar el **operator CloudNativePG** (CNCF) para Postgres+pgvector. El chart instala el operator; el `Cluster` de Postgres se declara como manifiesto propio con imagen que incluye pgvector. En AWS, `values-aws.yaml` apaga el operator y apunta a RDS (Postgres-wire).
- **Consequences:**
  - (+) Imágenes con soporte de seguridad activo (no `bitnamilegacy`).
  - (+) Operator maduro: failover, réplicas, backups a S3/MinIO (vía S3 API), PITR, todo declarativo.
  - (+) Cloud-agnostic: corre igual en Docker Desktop K8s y EKS; swap a RDS sin tocar código.
  - (−) Modelo mental distinto (operator + CRD `Cluster`, no "un chart = una DB"). Documentado en §3.1 para que B1 no se confunda.
  - (−) Una pieza más de plataforma (el operator) en `mobeats-kb-infra`. Aceptable.
- **Alternatives considered:**
  - *Bitnami PostgreSQL chart:* descartado por falta de updates de seguridad en la versión gratuita (`bitnamilegacy`).
  - *StatefulSet manual de Postgres:* simple pero sin failover/backups/PITR; reinventar lo que CloudNativePG ya resuelve. Rechazado.
  - *Zalando postgres-operator / Crunchy PGO:* alternativas válidas; CloudNativePG elegido por ser CNCF, simple y con backups S3 nativos. (Reevaluable; ver Q3 si surge fricción.)

---

### ADR-012 — Package manager: uv

- **Status:** Accepted (2026-06-01)
- **Context:** Python necesita gestor de dependencias + entornos reproducibles. Opciones: pip+venv, Poetry, PDM, uv.
- **Decision:** **uv** (de Astral, los de ruff) como gestor de paquetes y entornos. Lockfile `uv.lock` commiteado.
- **Consequences:**
  - (+) Extremadamente rápido (resolución e instalación en Rust); mejora CI y dev loop.
  - (+) Reemplaza pip + virtualenv + pip-tools en una herramienta; `pyproject.toml` + `uv.lock` reproducibles.
  - (+) Mismo fabricante que ruff → tooling coherente y bien mantenido.
  - (−) Herramienta joven (menos años en producción que Poetry). Riesgo bajo: respaldada por Astral, adopción masiva, y el `pyproject.toml` es estándar (migrable si hiciera falta).
- **Alternatives considered:**
  - *Poetry:* maduro pero más lento y con un modelo de resolución propio histórico. Aceptable, pero uv lo supera en velocidad.
  - *pip + venv + requirements.txt:* sin lock real ni grupos de dependencias declarativos. Rechazado para un proyecto serio.

---

### ADR-013 — Task runner: Taskfile (go-task)

- **Status:** Accepted (2026-06-01)
- **Context:** Necesitamos un runner de comandos de dev (up/down/logs/lint/test) cross-platform, con el equipo en **Windows 11 first**.
- **Decision:** **Taskfile (go-task)**. `Taskfile.yml` raíz + includes por app.
- **Consequences:**
  - (+) Binario Go cross-platform — funciona igual en Windows/Mac/Linux sin instalar toolchain extra.
  - (+) YAML legible, includes, dependencias entre tareas, variables nativas, paso de args (`-- <arg>`).
  - (+) Un solo punto de entrada para dev y CI (CI llama las mismas tasks → paridad).
  - (−) Hay que instalar el binario `task` (vs make que a veces ya está en Linux/Mac). Trivial en Windows con scoop/choco.
- **Alternatives considered:**
  - *Makefile:* frágil en Windows (tabs, requiere make, variables incómodas). Rechazado por el target Windows-first.
  - *npm scripts / just:* `just` es buena alternativa; Taskfile elegido por includes por subdirectorio y madurez en monorepos.

---

### ADR-014 — Topología del repositorio: Monorepo

- **Status:** Accepted (2026-06-01)
- **Context:** ¿Un repo con todo (backend, frontend, charts, infra) o múltiples repos? Equipo chico, greenfield, componentes acoplados por contrato (OpenAPI, values de Helm).
- **Decision:** **Monorepo** en `git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase`.
- **Consequences:**
  - (+) Cambios atómicos cross-cutting (endpoint + template Helm + cliente frontend en un PR).
  - (+) Una sola fuente de verdad, un solo versionado, una sola pipeline.
  - (+) Refactors globales sin coordinar N repos.
  - (−) El repo crece; la pipeline debe ser selectiva (correr lint/test del backend solo si cambió `apps/backend/`). Mitigable con `rules:changes` de GitLab CI más adelante.
  - (−) Permisos granulares por componente son más difíciles que con repos separados. Irrelevante para un equipo chico.
- **Alternatives considered:**
  - *Multi-repo (un repo por servicio):* aísla pero impone coordinación de versiones y PRs cruzados. Sobra-ingeniería para greenfield + equipo chico. Rechazado.

---

### ADR-015 — Kubernetes local: Docker Desktop K8s + Lens

- **Status:** Accepted (2026-06-01)
- **Context:** El principio exige Kubernetes en TODOS los entornos, incluido local (deroga el `docker compose` de la arquitectura v0.1.0 §6.3). Equipo Windows 11 first.
- **Decision:** **Docker Desktop con Kubernetes habilitado** como cluster local + **Lens** como IDE de cluster. `kind` documentado como alternativa equivalente (CI / preferencia CLI).
- **Consequences:**
  - (+) Paridad real local↔AWS: el mismo Helm chart corre en ambos, solo cambia el values. Es la prueba viva de que el sistema es cloud-agnostic.
  - (+) Cero instalación extra: Docker Desktop ya está; K8s es un checkbox. Lens da visibilidad gráfica sin dominar `kubectl`.
  - (−) Consumo de RAM en Windows con el stack completo (riesgo R2). Mitigación: `values-local-minimal.yaml` (§4.5) + ≥8 GB a Docker Desktop.
  - (−) El provisioner `hostpath` tiene gotchas (datos no persisten a reset, sin RWX) — §4.4. Documentado.
- **Alternatives considered:**
  - *docker-compose (arquitectura v0.1.0):* rompe la paridad local↔prod (compose ≠ K8s). Rechazado por el principio rector.
  - *kind / minikube:* válidos, pero requieren setup adicional sobre Docker Desktop que ya está. `kind` queda como alternativa documentada para CI.

---

## 9. Preguntas abiertas

Cosas que requieren una decisión humana y que NO invento:

| # | Pregunta | Por qué bloquea / impacto | Recomendación tentativa |
|---|----------|---------------------------|--------------------------|
| **Q1** | **Numeración de ADRs:** ¿conservamos los IDs del roadmap (AD-001, AD-008, …) mapeados a ADR-NNN con huecos, o renumeramos TODO secuencialmente (ADR-001, 002, 003…)? | Afecta nombres de archivo y trazabilidad con el roadmap. | Conservar el número del roadmap donde existe (ADR-001/002/003/008/010) y numerar las nuevas desde ADR-011. Trazable y sin renombrar lo ya referenciado. (§6.5) |
| **Q2** | **Runners de GitLab (R1):** ¿hay runners activos en `git.mobeats.com.ar` para este proyecto? ¿Tenemos acceso para instalar un GitLab Runner con K8s executor si no los hay? | Sin runners, el pipeline (lint+test, entregable de B0) no corre. | Verificar como PRIMERA tarea de CI; si faltan, instalar GitLab Runner (chart oficial) con K8s executor. (§7.6) |
| **Q3** | **Chart de Redis:** el chart "oficial" más usado era de Bitnami (mismo problema de `bitnamilegacy`). ¿Redis community chart, **Valkey** (fork OSS), o Redis operator? | Define la dependencia de Redis del umbrella (cache + cola Arq + blacklist JWT). | Evaluar Valkey (drop-in, OSS, habla Redis protocol → el `QueuePort`/cache no se enteran) vs operator. Decidir en B1; B0 deja el slot declarado. (§3.3) |
| **Q4** | **Imagen pgvector para CloudNativePG:** ¿usamos una imagen comunitaria con pgvector preinstalado o construimos una propia (Dockerfile en `infra/` o `charts/`)? | Afecta el bootstrap del `Cluster` de CloudNativePG en B1. | Empezar con imagen comunitaria pgvector; si hay dudas de soporte, construir una propia desde la imagen base de CloudNativePG. Decidir en B1. |
| **Q5** | **Re-habilitar Strict TDD (R4):** confirmar que al cerrar B0 se re-corre `sdd-init` para que detecte pytest y active Strict TDD en B3+. | Sin esto, B3+ arranca sin la disciplina TDD que el proyecto quiere. | Agendar `sdd-init` como última tarea de B0 (post-pytest instalado). (proposal R4 / §2.6) |

---

## 10. Trazabilidad y alineación

- **Principio rector (roadmap §1):** cumplido en §2 (puertos hablan protocolos) + §3 (swap de values, no de código).
- **Arquitectura v0.1.0 → v0.2.0:** este diseño deroga explícitamente Cognito-only (→ OIDC genérico, §2.5), BullMQ (→ Arq, ADR-008), docker-compose local (→ Docker Desktop K8s, ADR-015), RBAC en Node (→ `application/service` Python, §2.5). La actualización del doc de arquitectura a v0.2.0 es parte del apply (proposal §8).
- **Multi-tenancy + RBAC (regla `design` del openspec config):** cubierto explícitamente en §2.4 (org_id/project_id en dominio, RLS-ready) y §2.5 (AuthPort + RbacService).
- **PRD DoD §10.1 (OpenAPI):** habilitado por FastAPI desde el día uno (ADR-001).
- **Diagramas:** mermaid en §0, §2.2, §2.4, §3.4, §7.2 donde clarifican estructura/flujo (regla `design` del config).

---

RESULT CONTRACT
- status: complete
- executive_summary: Diseño técnico fundacional de B0 — monorepo, backend hexagonal Python/FastAPI con enforcement por import-linter, Helm umbrella cloud-agnostic (CloudNativePG + charts oficiales, swap values-{local,aws}), K8s local Docker Desktop+Lens, Taskfile, naming, GitLab CI K8s-native y 11 ADRs formales; multi-tenancy/RBAC cubiertos.
- artifacts: openspec/changes/bloque-0-fundacion/design.md
- next_recommended: sdd-tasks for bloque-0-fundacion
- risks: R1 GitLab runners may not exist (Q2), R2 Windows RAM contention mitigated via values-local-minimal, Redis chart vendor TBD (Q3), pgvector image source TBD (Q4), Strict TDD re-enable pending (Q5/R4)
- skill_resolution: none
