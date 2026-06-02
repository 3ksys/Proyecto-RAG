# Changelog

Todos los cambios notables de **Mobeats Knowledge Platform** se documentan en este archivo.

El formato sigue [Keep a Changelog 1.1.0](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto adhiere a [Semantic Versioning 2.0.0](https://semver.org/lang/es/).

> **Manejo de versión.** La versión canónica del producto vive en
> [`apps/backend/pyproject.toml`](apps/backend/pyproject.toml) (`version`). Cada release etiquetado
> (`vX.Y.Z`) debe coincidir con esa versión y con el encabezado de sección correspondiente en este archivo.
> Mientras el producto sea pre-1.0.0, la API y el contrato de despliegue pueden cambiar entre versiones menores.

## [Unreleased]

<!-- Acumular acá los cambios mergeados a `main` que aún no forman parte de un release etiquetado. -->

## [0.1.0] - 2026-06-01

Fundación del repositorio y tooling (**Bloque 0** del roadmap de 9 bloques). Este release **no entrega
funcionalidad de usuario**: materializa las decisiones arquitectónicas y fija las convenciones sobre las
que se construyen los bloques B1–B8. Entrega el esqueleto ejecutable y las convenciones del proyecto.

### Added

- **Topología monorepo** — estructura raíz `apps/{backend,frontend}/`, `charts/`, `infra/terraform/`,
  `docs/`, `scripts/` y tooling cross-platform (Windows 11 first).
- **Esqueleto hexagonal del backend** (`apps/backend/src/mobeats_kb/`) con capas `domain/`, `ports/`,
  `application/`, `infrastructure/adapters/`, `api/` y `rag/`, respetando la regla de dependencia
  unidireccional `api → application → domain` (dominio puro: solo stdlib + pydantic).
  - 6 puertos (interfaces ABC): `StoragePort`, `AuthPort`, `LLMPort`, `QueuePort`, `SearchPort`,
    `EmbeddingPort`.
  - Entidades de dominio: `Organization`, `Project`, `ProjectRole`, `Source`, `User`, `Chunk`.
  - Value objects: `Embedding`, `enums`, `ids`; excepciones base de dominio.
  - Casos de uso placeholder: `ingest_document`, `query_knowledge`, `generate_document`,
    `validate_test_case`; servicios `chunking` y `rbac`.
  - Endpoint `/health` y test de imports que verifica el layout hexagonal.
- **Empaquetado Python con `uv`** — `pyproject.toml` con `ruff` + `mypy` + `pytest` + `import-linter`
  configurados, `uv.lock`, `.python-version` (3.12) y `Dockerfile` del backend.
- **Scaffold Helm umbrella** (`charts/mobeats-kb/`) cloud-agnostic, con el patrón de swap
  `values-local.yaml` ↔ `values-aws.yaml` (`enabled:false` + `external*`). Dependencias declaradas a
  CloudNativePG (Postgres+pgvector) y a los charts oficiales de OpenSearch, Redis y MinIO — **sin Bitnami**.
- **Scaffold de infraestructura** — árbol `infra/terraform/{modules,environments}/` (estructura vacía;
  el provisioning AWS real es B8).
- **ADRs** (`docs/adr/`) registrando las decisiones ya tomadas: AD-001 (Python + FastAPI),
  AD-008 (cola Arq, Celery fallback), AD-011 (CloudNativePG + charts oficiales), AD-012 (package manager
  `uv`), AD-013 (task runner Taskfile), AD-015 (K8s local Docker Desktop + Lens).
- **Documentación de convenciones y setup** — `docs/conventions/` (naming `mobeats-kb-*`, namespaces,
  labels K8s, tags de imagen SemVer + branch-shortSHA), `docs/setup/` (K8s local) y `scripts/`.
- **Roadmap de implementación** — `docs/planning/implementation-roadmap-v0.1.0.md`: plan maestro de 9
  bloques (B0–B8), decisiones-gate y mapa de dependencias.
- **Artefactos SDD del Bloque 0** — `openspec/changes/bloque-0-fundacion/` con proposal, design, tasks y
  8 specs delta (repo-structure, backend-skeleton, helm-scaffold, local-k8s, dev-tooling,
  naming-conventions, ci-cd-scaffold, adrs-docs).
- **Higiene de repo** — `.editorconfig` y `.gitignore`.

### Changed

- **README** reescrito: prerrequisitos (uv, task, kubectl, helm, docker, lens), instalación, flujo de
  desarrollo local sobre Kubernetes y resumen de la arquitectura hexagonal.
- **Documento de arquitectura** actualizado al pivote cloud-agnostic + Kubernetes
  (`docs/architecture/mobeats-knowledgebase-architecture.md`).
- **Configuración SDD** (`openspec/config.yaml`) alineada al pivote.

### Removed

- `docs/architecture/overview.md` — reemplazado por
  `docs/architecture/mobeats-knowledgebase-architecture.md`.

[Unreleased]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.1.0...main
[0.1.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/tags/v0.1.0
