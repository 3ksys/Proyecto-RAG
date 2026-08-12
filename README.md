# Mobeats Knowledge Base

Plataforma de gestión del conocimiento con capacidades RAG (Retrieval-Augmented Generation)
orientada a equipos de QA y producto. Arquitectura hexagonal Python/FastAPI, Kubernetes-native,
cloud-agnostic (Docker Desktop local ↔ AWS EKS en producción).

---

## Prerrequisitos

| Herramienta | Versión mínima | Instalación |
|-------------|----------------|-------------|
| [uv](https://docs.astral.sh/uv/) | ≥0.5 | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [task](https://taskfile.dev) | ≥3.0 | `scoop install task` / `brew install go-task` |
| [kubectl](https://kubernetes.io/docs/tasks/tools/) | ≥1.28 | Incluido con Docker Desktop |
| [helm](https://helm.sh/docs/intro/install/) | ≥3.14 | `scoop install helm` / `brew install helm` |
| [docker](https://www.docker.com/products/docker-desktop/) | Docker Desktop ≥4.x con K8s habilitado | Ver `docs/setup/local-k8s.md` |
| [lens](https://k8slens.dev/) | ≥2024 | Descarga desde k8slens.dev |

---

## Instalación

```bash
# 1. Clonar el repositorio
git clone https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase.git
cd ai-knowledgebase

# 2. Instalar dependencias del backend
uv sync --directory apps/backend

# 3. Ver tareas disponibles
task --list
```

---

## Desarrollo local

```bash
# Activar contexto de Kubernetes local (Docker Desktop)
task context

# Levantar el stack completo en el cluster local
task up

# Levantar con perfil RAM-restringido (recomendado para dev diario con <16GB RAM)
task up:minimal

# Correr linting (ruff + mypy + import-linter)
task lint

# Correr tests
task test

# Ver logs de un componente
task logs -- api

# Bajar el stack
task down
```

Ver `docs/setup/local-k8s.md` para la guía completa de configuración del cluster Kubernetes local.

---

## Demo local (RAG + web) — prender / apagar

Para levantar el stack **completo con frontend funcional** (login OIDC + consultas RAG), pensado
para demos del equipo, con **datos que persisten entre apagados** (no hay que re-ingestar).

### Prender

| Situación | Comando |
|-----------|---------|
| **Primera vez** / Docker reseteado | `task demo:bootstrap` → luego `task demo:ingest -- ./apps/backend/sample-docs/*` |
| **Día a día** (prendiste la PC o Docker Desktop) | `task demo:resume` |

Acceso: **http://localhost:3000** · login `analyst-local` / `analyst-local-dev`

### Apagar

| Situación | Comando | Datos |
|-----------|---------|-------|
| Pausa corta (liberar RAM, seguís el mismo día) | `task demo:down` | ✅ intactos |
| Fin del día / apagás la PC | Quit Docker Desktop | ✅ intactos |

### Cargar documentos al RAG

```bash
task demo:ingest -- ./apps/backend/sample-docs/*.pdf ./otros/*.docx
```

Tipos soportados: `.txt .md .pdf .docx`. El worker procesa de a uno (embedding en CPU): ~5-9 min
por documento grande, segundos los chicos. Un proyecto **sin documentos** hace que `/query` devuelva
500 — ingestá al menos uno antes de demostrar.

### Persistencia de datos

Los documentos ingestados (chunks en pgvector, índice en OpenSearch, archivos raw en MinIO) viven en
PVCs `hostpath` blindados con `helm.sh/resource-policy: keep`. **Sobreviven a apagar/prender Docker
Desktop y a `helm uninstall`.** Lo único que los borra es el **"Reset Kubernetes Cluster"** de Docker
Desktop.

Runbook completo (escenarios, troubleshooting, reset intencional de datos):
[`docs/setup/local-demo-runbook.md`](docs/setup/local-demo-runbook.md).

---

## Arquitectura

El backend sigue una arquitectura hexagonal estricta: el dominio es puro (cero SDKs externos),
los puertos definen contratos por protocolo (S3 API, OIDC, Redis protocol), y los adaptadores
son el único lugar donde viven los SDKs de terceros.

- Documentación: [`docs/architecture/mobeats-knowledgebase-architecture.md`](docs/architecture/mobeats-knowledgebase-architecture.md)
- Diseño técnico de fundación: [`openspec/changes/archive/bloque-0-fundacion/design.md`](openspec/changes/archive/bloque-0-fundacion/design.md)

```
api → application → ports ← infrastructure/adapters
               ↓
            domain  (puro: solo stdlib + pydantic)
```

El swap local↔AWS se hace únicamente cambiando el archivo de values de Helm:
- `values-local.yaml` → servicios in-cluster (CloudNativePG, OpenSearch, Redis, MinIO)
- `values-aws.yaml` → servicios gestionados de AWS (RDS, ElastiCache, OpenSearch Service, S3)

---

## ADRs

Las decisiones de arquitectura están documentadas en [`docs/adr/`](docs/adr/).

Decisiones clave de B0:
- [ADR-001](docs/adr/ADR-001-python-fastapi-backend.md) — Backend: Python + FastAPI
- [ADR-008](docs/adr/ADR-008-queue-arq.md) — Cola de tareas: Arq
- [ADR-011](docs/adr/ADR-011-cloudnativepg-official-charts.md) — Postgres+pgvector: CloudNativePG
- [ADR-012](docs/adr/ADR-012-package-manager-uv.md) — Package manager: uv
- [ADR-013](docs/adr/ADR-013-task-runner-taskfile.md) — Task runner: Taskfile
- [ADR-015](docs/adr/ADR-015-local-k8s-docker-desktop-lens.md) — K8s local: Docker Desktop + Lens
