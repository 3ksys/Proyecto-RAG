# infra/terraform/modules — Módulos del stack mobeats-kb (RAG)

> Stack del RAG (B8). **La red es EXTERNA**: la VPC/subnets/NAT las provee el stack
> `vpcs` de Tekiio y se consumen **read-only** vía `terraform_remote_state`
> (ver `../remote-state.tf`). **NO hay módulo `network`** — este stack no crea red.
> Estrategia y rationale en [ADR-037](../../../docs/adr/ADR-037-iac-terraform-stack-strategy.md).

## Módulos planificados

| Módulo | Descripción |
|--------|-------------|
| `registry/` | ECR (repos `api`/`frontend`). Autónomo — no depende de la red. |
| `security/` | Security Groups propios del RAG (EKS↔RDS/cache/OpenSearch). **Reemplaza al `network` del scaffold B0** — la red no se crea acá. |
| `eks/` | Cluster EKS + node group CPU (app-pods) + OIDC/IRSA. El node group Ollama queda definido pero scaled-to-zero (B8): los embeddings en AWS van por Bedrock, no por Ollama. |
| `data/` | RDS PostgreSQL+pgvector · ElastiCache (Valkey) · OpenSearch Service · S3. |
| `cognito/` | User pool + app client (`clientId = mobeats-backend`). |
| `iam/` | Roles IRSA: `api`→S3 + `bedrock:InvokeModel` · External Secrets→Secrets Manager · ALB Controller. |

## Convención

- **Stack único** en `infra/terraform/` (raíz). Los módulos se componen desde el `main.tf` raíz.
- **Entornos por WORKSPACE** de Terraform (`dev`/`prod`) con `../envs/<env>.tfvars`.
  **NO** por carpetas `environments/` (derogado por ADR-037 — alinea con la convención de Tekiio).
- State en el bucket compartido `tekiio-terraform-state`, key propia `terraform-mobeats-kb/`,
  lock nativo S3 (`use_lockfile`). El deploy de la app (Helm) es **separado** del Terraform.

## Referencias

- [`docs/adr/ADR-037-iac-terraform-stack-strategy.md`](../../../docs/adr/ADR-037-iac-terraform-stack-strategy.md) — estrategia IaC
- [`docs/adr/ADR-014-monorepo-structure.md`](../../../docs/adr/ADR-014-monorepo-structure.md) — monorepo
- [`docs/architecture/b8-network-design.md`](../../../docs/architecture/b8-network-design.md) — diseño de red / requisitos a Infra
