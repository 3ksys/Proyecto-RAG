# B8 — Checklist de pre-deploy (Terraform → AWS)

| Campo | Valor |
|-------|-------|
| Bloque | **B8 — AWS / staging** |
| Estado del stack Terraform | ✅ Escrito y validado (`terraform validate` + `tflint` + `trivy`, 0 hallazgos HIGH/CRITICAL) |
| Qué falta | Lo de este checklist — **nada de esto se resuelve con `terraform apply` solo** |
| Fecha | 2026-06-23 |

> El stack Terraform está listo. El deploy depende de **3 frentes que NO son Terraform**:
> **DevOps/Fede** (red), **código del backend** (adapter OpenSearch) y **el chart/Helm** (SAs + values).
> Ver [ADR-037](../adr/ADR-037-iac-terraform-stack-strategy.md), [b8-network-design.md](../architecture/b8-network-design.md), [infra/terraform/README.md](../../infra/terraform/README.md).

---

## 🚦 Gate 1 — Para que corra `terraform plan`

- [ ] **1. Credenciales AWS** (SSO/perfil) con permisos sobre ECR/EKS/RDS/ElastiCache/OpenSearch/S3/IAM/Cognito + lectura del backend S3 — *Vos / DevOps*
- [ ] **2. Acceso de lectura al state de `vpcs`** (`s3:GetObject` sobre el state en `tekiio-terraform-state`) — *Fede*
- [ ] **3. Workspace real de `vpcs`** que consume staging (hoy `vpcs_workspace = "dev"` en `envs/staging.tfvars`) — *Fede*
- [ ] **4. Contrato de outputs de `vpcs`** — confirmar nombres/tipos (`vpc_id`, `private_subnets`…) coinciden con lo asumido en `remote-state.tf` — *Fede*

## 🚦 Gate 2 — Para que `terraform apply` no falle

- [ ] **5. Tags k8s en subnets** (`kubernetes.io/role/internal-elb`=1 privadas, `kubernetes.io/role/elb`=1 públicas) — los aplica `vpcs`, NO este stack (read-only) — *Fede*
- [ ] **6. 2 subnets privadas en 2 AZ distintas** (el `check` block aborta el plan si no se cumple) — *Fede*
- [ ] **7. Verificar versiones disponibles en us-east-1** — *Vos*:
  - `aws eks describe-addon-versions` / consola → K8s **1.34** en standard support
  - `aws rds describe-db-engine-versions --engine postgres` → PG **16.8**
  - `aws elasticache describe-cache-engine-versions --engine valkey` → Valkey **7.2**
  - `aws opensearch list-versions` → **OpenSearch_2.17**
- [ ] **8. Service-linked role de OpenSearch** — si la cuenta no lo tiene, setear `create_opensearch_service_linked_role = true` — *Vos*
- [ ] **9. Primer apply LOCAL/manual** (huevo-gallina: los runners CI viven en el EKS que se crea) — *Vos*

## 🚦 Gate 3 — Para que la app DESPLIEGUE y funcione (post-Terraform)

- [ ] **10. 🔴 Adapter OpenSearch del backend**: refactor SigV4 + TLS (hoy `opensearch_adapter.py` está hardcodeado a `use_ssl=False, http_auth=None`) — *Código backend*
- [ ] **11. Chart**: crear ServiceAccounts (`backend`, `external-secrets`) anotados con `eks.amazonaws.com/role-arn` = `terraform output iam_backend_role_arn` / `iam_external_secrets_role_arn` — *Helm*
- [ ] **12. `values-staging.yaml`**: rellenar endpoints (`terraform output`) + **omitir** `STORAGE_ACCESS_KEY/SECRET` (para que boto use IRSA) + `audience` = `terraform output cognito_audience` — *Helm*
- [ ] **13. Add-ons después de `iam/`**: instalar `aws-ebs-csi-driver` y AWS Load Balancer Controller (con su IRSA) en orden eks→iam→addons — *Add-ons*
- [ ] **14. Rotación RDS** (cada 7 días por `manage_master_user_password`): instalar stakater/Reloader o reconexión en el backend — *Deploy*
- [ ] **15. pgvector**: `CREATE EXTENSION vector` en la migración Alembic post-apply — *Migración*
- [ ] **16. `callback_urls` de Cognito**: setear el dominio real del frontend de staging (hoy `http://localhost:3000/...`) — *Decisión*

## 🟡 Transversal / recomendado (no bloquea staging, sí antes de prod)

- [ ] **NAT por AZ** y/o **VPC endpoints** (ECR/S3/Bedrock/Secrets/STS) — el single NAT de `vpcs` es SPOF y cobra data processing — *Fede*
- [ ] **OIDC provider del GitLab self-hosted** (`git.mobeats.com.ar`) en IAM — para que el CI haga `apply` (2do provider, distinto al de Tekiio SaaS) — *Fede*

---

## Mapa de responsables

| Frente | Ítems | Quién |
|--------|-------|-------|
| **Red / IAM federation** | 2, 3, 4, 5, 6, NAT, OIDC | DevOps (Fede) |
| **Código backend** | 10 (adapter OpenSearch) | Equipo backend |
| **Chart / Helm** | 11, 12, 13, 14 | Quien despliega |
| **Operación / decisiones** | 1, 7, 8, 9, 15, 16 | Vos |

## Secuencia recomendada

```
1. Cerrar Gate 1 con Fede (acceso + outputs)  →  terraform plan (revisar)
2. Cerrar Gate 2 (tags, AZ, versiones)        →  terraform apply LOCAL (1ra vez)
3. terraform output → poblar values-staging   →  add-ons (LB Controller, ESO, ebs-csi)
4. Resolver Gate 3 código/chart (#10, #11, #12, #14)
5. Migración Alembic (pgvector)               →  helm upgrade --install
6. Smoke test (/health, /query)
```
