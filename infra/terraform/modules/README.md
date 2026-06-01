# infra/terraform/modules — Scaffold (B0)

> Este directorio es un scaffold vacío. El contenido se completa en **B8** (EKS + AWS infra).

## Módulos planificados

| Módulo | Descripción |
|--------|-------------|
| `network/` | VPC, subnets, security groups |
| `eks/` | Cluster EKS + node groups |
| `data/` | RDS+pgvector, ElastiCache, OpenSearch Service |
| `registry/` | ECR (espejo del Container Registry de GitLab si aplica) |

## Convención

Cada módulo es reutilizable por entorno (`environments/staging/`, `environments/prod/`).
El patrón "módulos reutilizables + composición por entorno" evita copy-paste entre staging y prod.

## Referencias

- `docs/adr/ADR-014-monorepo-structure.md`
- `openspec/changes/` — roadmap de implementación
