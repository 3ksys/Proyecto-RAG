# Proposal — Bloque 0: Fundación del repositorio y tooling

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-0-fundacion` |
| Estado | Draft (proposal) |
| Fase del roadmap | Bloque 0 de 9 (B0–B8) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-01 |
| Depende de | — (es la fundación; no tiene predecesores) |
| Habilita | B1–B8 (todos los bloques posteriores) |

---

## Why

El proyecto es **greenfield total**: hoy solo hay documentación (PRD, arquitectura, roadmap), cero código. Antes de implementar una sola feature funcional necesitamos una **fundación sólida** que materialice las decisiones arquitectónicas ya tomadas y fije las convenciones que regirán TODO el proyecto.

Construir features sin esta fundación sería construir sobre arena: cada bloque posterior (auth, ingesta, RAG, frontend) asume una estructura de repo, un layout hexagonal, un sistema de packaging Helm, un task runner y un pipeline CI/CD. Si esos cimientos no existen o son inconsistentes, la deuda técnica se multiplica en cada bloque.

Este bloque NO entrega funcionalidad de usuario. Entrega el **esqueleto ejecutable y las convenciones** sobre las que se apoyan B1–B8.

---

## What Changes

Se establece la fundación en 8 áreas, materializando las decisiones confirmadas:

### 1. Topología del repo — Monorepo
Estructura de directorios única para backend, frontend, charts e infra:
```
apps/{backend,frontend}/  ·  charts/  ·  infra/terraform/  ·  docs/  ·  .gitlab/  ·  scripts/  ·  Taskfile.yml
```

### 2. Esqueleto hexagonal del backend (Python + FastAPI, gestor `uv`)
`apps/backend/src/mobeats_kb/` con capas `domain/`, `ports/` (6 interfaces ABC: Storage, Auth, LLM, Queue, Search, Embedding), `application/`, `infrastructure/adapters/`, `api/` y `rag/`. Regla de dependencia unidireccional `api → application → domain`. `pyproject.toml` con uv + ruff + mypy + pytest configurados.

### 3. Scaffold Helm umbrella (charts cloud-agnostic)
Chart `charts/mobeats-kb/` con `Chart.yaml` declarando dependencias a **CloudNativePG** (Postgres+pgvector), chart oficial de OpenSearch, y charts oficiales de Redis y MinIO — **sin Bitnami**. `values.yaml` base + `values-local.yaml` + `values-aws.yaml` con el patrón de swap `enabled:false` + `external*`.

### 4. Setup de Kubernetes local documentado
Guía para activar Docker Desktop K8s, instalar Lens, crear el namespace `mobeats-kb-local` e instalar nginx-ingress. Documentar el gotcha de PVC `hostpath`.

### 5. Task runner — Taskfile (go-task)
`Taskfile.yml` raíz + includes por subdirectorio, con tareas de dev (`up`, `down`, `logs`, `lint`, `test`, `context`). Cross-platform (Windows 11 first).

### 6. Convenciones de naming documentadas
Prefijo `mobeats-kb-*` para servicios, namespaces `mobeats-kb-{local,staging,prod,infra}`, labels K8s estándar, tags de imagen SemVer + branch-shortSHA, ADRs en `docs/adr/ADR-NNN-slug.md`.

### 7. Scaffold CI/CD — GitLab CI
`.gitlab-ci.yml` con el esqueleto de stages (`lint → test → build → deploy-staging → qa-gate → deploy-prod`) y jobs placeholder de lint/test funcionando.

### 8. ADRs y actualización de documentación
Registrar como ADRs las decisiones ya tomadas (AD-001 Python/FastAPI, AD-002 revocación JWT, AD-003 config schema, AD-008 Arq, AD-010 GitLab CI, + CloudNativePG, uv, Taskfile, monorepo). Actualizar `docs/architecture/mobeats-knowledgebase-architecture.md` a v0.2.0 reflejando el pivote cloud-agnostic + K8s.

---

## Out of Scope

Para mantener el bloque acotado y verificable, **NO** entra en B0:

- **Deploy real de infraestructura** (levantar Postgres/Redis/OpenSearch/MinIO en el cluster) → eso es **B1**. B0 solo deja el chart *scaffold* con las dependencias declaradas.
- **Lógica de aplicación** (endpoints con comportamiento real, ingesta, RAG) → B3+.
- **Auth funcional** (Keycloak desplegado, validación de JWT real) → **B2**.
- **Provisioning AWS** (Terraform aplicado sobre EKS) → **B8**. B0 solo crea el árbol `infra/terraform/` vacío con la estructura de módulos.
- **CI ejecutándose end-to-end** (depende de runners configurados en la instancia GitLab) → se verifica en B0 pero el pipeline completo madura con los bloques.

---

## Módulos y servicios afectados

Al ser greenfield, B0 **crea** (no modifica) la estructura. Artefactos tocados:

| Artefacto | Acción |
|-----------|--------|
| `apps/backend/` | Crear esqueleto hexagonal + pyproject (uv) |
| `apps/frontend/` | Crear placeholder (se llena en B6) |
| `charts/mobeats-kb/` | Crear scaffold umbrella + values |
| `infra/terraform/` | Crear estructura de módulos vacía |
| `docs/adr/` | Crear ADRs de decisiones tomadas |
| `docs/architecture/...md` | Actualizar a v0.2.0 (pivote) |
| `.gitlab-ci.yml` + `.gitlab/ci/` | Crear scaffold del pipeline |
| `Taskfile.yml` | Crear task runner raíz |
| `openspec/config.yaml` | Actualizado (context al pivote) ✅ ya hecho |
| `.gitignore`, `README.md` | Crear/actualizar |

---

## Trazabilidad al PRD

B0 es **fundación habilitante** — no implementa un requisito funcional del PRD, sino que crea la base sobre la que se implementan todos. Trazabilidad específica:

- **PRD §multi-tenancy + RLS** → el layout hexagonal (`domain/entities` con `org_id`/`project_id`) y las convenciones de namespace preparan el aislamiento multi-tenant.
- **Arquitectura §8 (CI/CD)** → el scaffold `.gitlab-ci.yml` materializa el pipeline de 6 stages descrito.
- **Arquitectura §6 (Infra) + §6.3 (equivalencias local)** → el chart umbrella + values-{local,aws} materializan la portabilidad cloud-agnostic.
- **PRD DoD §10.1 (OpenAPI actualizado)** → el scaffold FastAPI habilita OpenAPI autogenerado desde el día uno.

---

## Plan de rollback

B0 tiene **riesgo de rollback mínimo** porque **no despliega infraestructura stateful**: todo lo que produce es estructura de repo, archivos de configuración y scaffolds.

- **Rollback de código/estructura**: `git revert` del/los commits del change. No hay datos ni servicios desplegados que migrar.
- **Rollback de CI/CD**: el `.gitlab-ci.yml` es aditivo; si rompe, se desactiva el pipeline o se revierte el archivo sin afectar nada desplegado.
- **Sin estado que perder**: a diferencia de B1+ (que desplegará bases de datos), B0 no toca recursos persistentes. El blast radius es el repositorio mismo.

---

## Riesgos

| # | Riesgo | Severidad | Mitigación |
|---|--------|-----------|------------|
| R1 | Runners de GitLab no configurados en la instancia self-hosted → CI no ejecuta | Alta | Verificar runners activos como primera tarea de CI; si faltan, instalar GitLab Runner en el cluster |
| R2 | Contención de RAM en Docker Desktop (Windows) con stack completo | Media | Documentar perfil `values-local-minimal.yaml` (sin SigNoz/Keycloak) para dev diario |
| R3 | Over-engineering del scaffold (crear estructura que después cambia) | Media | Mantener B0 como esqueleto mínimo ejecutable; no anticipar lo que B1+ definirá |
| R4 | Strict TDD deshabilitado (greenfield sin runner) | Baja | B0 instala pytest → re-correr `sdd-init` al cerrar B0 para activar Strict TDD en B3+ |

---

## Decisiones incorporadas

Este bloque materializa y documenta como ADRs:

| ADR | Decisión |
|-----|----------|
| AD-001 | Backend: Python + FastAPI |
| AD-008 | Cola: Arq (Celery fallback) |
| AD-002 | Revocación JWT: blacklist Redis + tokens vida corta |
| AD-003 | Config schema por `source.type`: JSON Schema |
| AD-010 | CI/CD: GitLab CI (host confirmado) |
| — | Infra: CloudNativePG + charts oficiales (no Bitnami) |
| — | Package manager: uv |
| — | Task runner: Taskfile |
| — | Repo: monorepo |
| — | K8s local: Docker Desktop + Lens |

---

## Próximo paso

`/sdd-spec` y `/sdd-design` para `bloque-0-fundacion` — escribir los requisitos precisos (formato Given/When/Then, RFC 2119) de cada área y el diseño técnico que documenta las convenciones como estándares. Luego `/sdd-tasks` para el checklist de implementación.
