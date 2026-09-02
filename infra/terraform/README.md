# infra/terraform — Stack Terraform del RAG (mobeats-kb)

| Campo | Valor |
|-------|-------|
| Bloque | **B8 — AWS / producción** (entorno inicial: **dev**) |
| Estrategia | Stack aislado dentro del monorepo, alineado a la convención de Tekiio. Ver [ADR-037](../../docs/adr/ADR-037-iac-terraform-stack-strategy.md) |
| Estado | ✅ Stack completo (6 módulos) y validado (`terraform validate` + `tflint` + `trivy`, 0 hallazgos HIGH/CRITICAL) |
| Fecha | 2026-06-23 |

> Este stack provisiona la **infraestructura AWS** del RAG. **NO** despliega la aplicación
> (eso es Helm, ver `charts/mobeats-kb/`) **ni** crea la red (la provee el stack `vpcs` de Tekiio,
> se consume read-only). La separación local↔AWS de la app se hace por *values* de Helm.

---

## 1. Qué crea este stack (y qué NO)

| Crea ✅ | NO crea (externo) ❌ |
|---------|----------------------|
| ECR (registry) · IAM/IRSA · EKS (node group CPU app) | **VPC / subnets / NAT** → stack `vpcs` de Tekiio (read-only) |
| RDS PostgreSQL+pgvector · ElastiCache (Valkey) · OpenSearch · S3 | **State backend** (bucket S3 + lock) → lo provee DevOps (Fede) |
| Cognito (user pool) | **Deploy de la app** → Helm (`charts/mobeats-kb/`) |

## 2. Esquema de carpetas

```
infra/terraform/                  # raíz del stack (un solo stack, entornos por workspace)
├── backend.tf                    # state: bucket tekiio-terraform-state, key terraform-mobeats-kb/, use_lockfile
├── versions.tf                   # Terraform >= 1.14 · AWS provider >= 6.42 · random
├── providers.tf                  # provider aws (region + default_tags)
├── variables.tf                  # project · environment · kubernetes_version · …
├── remote-state.tf               # consume la VPC de Tekiio (terraform_remote_state, read-only) + locals
├── main.tf                       # composición de los módulos
├── outputs.tf                    # endpoints → values-<env>.yaml de Helm
├── envs/
│   ├── dev.tfvars            # valores de dev
│   └── prod.tfvars               # (⏳) todavía no existe — solo hay workspace `dev`
└── modules/
    ├── registry/                 # ECR — autónomo, no depende de la red
    ├── security/                 # Security Groups propios (NO crea VPC)
    ├── eks/                      # cluster + node group CPU app + OIDC/IRSA (embeddings por Bedrock, sin node group Ollama)
    ├── data/                     # RDS pgvector · ElastiCache · OpenSearch · S3
    ├── cognito/                  # user pool + app client — provisionado como rollback; el IdP activo en `dev` es Google Workspace (ver `infra/secrets/README.md` §6.3/§7)
    └── iam/                      # IRSA: S3 · Bedrock · External Secrets · ALB Controller
```

## 3. Convención (alineada a Tekiio — ver ADR-037)

- **Stack único** en esta raíz; los módulos se componen desde `main.tf`.
- **Entornos por WORKSPACE** de Terraform (`dev`, `prod`) con `envs/<env>.tfvars`. **No** por carpetas.
- **State**: bucket compartido `tekiio-terraform-state`, key propia `terraform-mobeats-kb/terraform.tfstate`,
  **lock nativo de S3** (`use_lockfile`, sin DynamoDB), `encrypt`.
- **Red externa**: se consume con `terraform_remote_state` read-only del stack `vpcs`.
- **Naming**: `${project}-${environment}-*` (igual que `vpcs`).

## 4. Prerrequisitos

- Terraform `>= 1.14.0`, AWS provider `>= 6.42` (lo exige el módulo eks v21).
- Credenciales AWS con permisos para los servicios del stack + lectura del backend S3.
- Bucket de state `tekiio-terraform-state` existente (lo gestiona DevOps).
- Outputs de la red publicados por el stack `vpcs` (ver §8 / gaps con Infra).

## 5. Validación local (sin AWS, sin credenciales)

```bash
cd infra/terraform
terraform fmt -recursive -check        # formato
terraform init -backend=false          # baja providers, NO conecta el backend S3
terraform validate                     # sintaxis + tipos + referencias entre módulos
```

## 6. Operación (workspace + plan + apply)

```bash
cd infra/terraform
terraform init                                                   # conecta backend S3 (creds + bucket)
terraform workspace select dev || terraform workspace new dev
terraform plan  -input=false -var-file="envs/dev.tfvars" -out="plan-dev.tfplan"
terraform apply -input=false "plan-dev.tfplan"
terraform output                                                 # endpoints → values-dev.yaml (Helm)
```

> Coherencia obligatoria: el `environment` del `.tfvars` debe coincidir con el `workspace` seleccionado.
> Evitar `apply` concurrente sobre el mismo workspace.

## 7. Etapas CI/CD (GitLab self-hosted — ADR-010)

| Stage / Job | Cuándo | Qué hace |
|-------------|--------|----------|
| `tf:validate` | push/MR que toca `infra/terraform/**` | fmt + `init -backend=false` + validate |
| `apply:dev` | **manual**, rama `develop` | init → workspace `dev` → plan → apply |
| `apply:prod` | **manual**, rama `main` | init → workspace `prod` → plan → apply |

- Auth **OIDC** (sin claves estáticas), `rules:changes: ['infra/terraform/**']` (no se dispara con cambios de app).
- ⚠️ El issuer de `git.mobeats.com.ar` es **distinto** al de Tekiio → requiere un **2do OIDC provider en IAM** + trust policy del rol del RAG (coordinar con DevOps).
- ⚠️ **Bootstrap huevo-gallina**: los runners K8s del CI viven en el EKS que crea este stack → **el PRIMER `apply` corre local/manual**. El CI toma la posta recién después de que el cluster existe.

## 8. Plan de instalación en AWS — paso a paso

```
FASE 0 · Coordinar con DevOps (BLOQUEANTE, en paralelo)
  - Confirmar key/workspace real del state de vpcs + tipos de outputs
  - Tags k8s en subnets (elb/internal-elb/cluster) en el stack vpcs
  - Ampliar outputs de vpcs (app_subnets, data_subnets, endpoints) — o aceptar 4 subnets + SG
  - 2do OIDC provider en IAM (git.mobeats.com.ar) + rol OIDC del RAG (least-privilege)
  - VPC endpoints (ECR/S3/Bedrock/Secrets/STS) y/o NAT por AZ

FASE 1 · Escribir módulos (orden por dependencia)
  registry -> security -> eks -> data -> cognito -> iam  +  main.tf + outputs.tf
  (iam AL FINAL: IRSA depende del OIDC del cluster (eks) y del bucket S3 (data))

FASE 2 · Validar local
  terraform fmt + init -backend=false + validate

FASE 3 · PRIMER APPLY (LOCAL/manual — por el huevo-gallina)
  aws sso login -> terraform init -> workspace dev
  terraform plan -var-file=envs/dev.tfvars -out=plan
  terraform apply plan            # crea ECR, IAM, EKS, RDS, ElastiCache, OpenSearch, Cognito
  terraform output                # guardar endpoints

FASE 4 · Imágenes
  docker build + push api/frontend -> ECR

FASE 5 · Cluster + add-ons
  aws eks update-kubeconfig --name mobeats-kb-dev
  helm install: AWS Load Balancer Controller + External Secrets Operator
  (a partir de aca los runners K8s del CI ya pueden correr -> CI toma la posta)

FASE 6 · Secrets + migraciones
  ExternalSecret CRs -> Secrets Manager
  job: alembic upgrade head       # incluye CREATE EXTENSION vector

FASE 7 · Deploy de la app (HELM — separado del Terraform)
  helm upgrade --install -f values-dev.yaml
    - LLM_PROVIDER=bedrock + BEDROCK_MODEL_ID
    - endpoints de `terraform output` (RDS/ElastiCache/OpenSearch/Cognito)
    - image tags de ECR

FASE 8 · DNS + verificación
  Route53 -> ALB  ·  smoke: GET /health, POST /query
```

## 9. La línea divisoria: Terraform vs Helm

- **Terraform** (este stack) crea la **infra AWS** (fases 1-3). Estado en S3.
- **Helm** (`charts/mobeats-kb/`) despliega la **app** sobre esa infra (fase 7).
- Son herramientas y states distintos. **Nunca** se mezcla el provider `helm`/`kubernetes` en este
  stack (evita el problema huevo-gallina del provider).

## 10. Supuestos a confirmar con Infra (DevOps)

Marcados como `SUPUESTO a confirmar` en `remote-state.tf` y `envs/dev.tfvars`:

- Key real del state de `vpcs` + que exista el workspace `dev` (el RAG deriva el workspace de `terraform.workspace`, así consume `vpcs` en el mismo workspace).
- Nombres y **tipos exactos** de los outputs de `vpcs`.
- Ampliación del contrato de outputs (`app_subnets`, `data_subnets`, `vpc_endpoint_ids`).
- Tags de Kubernetes en subnets, VPC endpoints, NAT por AZ, rol OIDC dedicado.

Detalle completo de requisitos de red: [b8-network-design.md](../../docs/architecture/b8-network-design.md).

## Referencias

- [ADR-037 — Estrategia IaC](../../docs/adr/ADR-037-iac-terraform-stack-strategy.md)
- [ADR-014 — Monorepo](../../docs/adr/ADR-014-monorepo-structure.md)
- [ADR-010 — CI/CD GitLab](../../docs/adr/ADR-010-cicd-gitlab-ci.md)
- [b8-network-design.md — Diseño de red / requisitos a Infra](../../docs/architecture/b8-network-design.md)
- [modules/README.md](modules/README.md)
