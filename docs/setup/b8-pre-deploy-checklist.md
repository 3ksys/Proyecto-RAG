# B8 — Checklist de pre-deploy (Terraform → AWS)

| Campo | Valor |
|-------|-------|
| Bloque | **B8 — AWS / dev** |
| Cuenta AWS de infra | **`828876761290`** (ahí viven `vpcs`, el state y el rol de Terraform) |
| Estado del stack Terraform | ✅ Escrito y validado (`terraform validate` + `tflint` + `trivy`, 0 hallazgos HIGH/CRITICAL) |
| Modelo de deploy | **CI-driven** vía OIDC (el pipeline asume el rol; NO apply local) |
| Fecha | 2026-06-24 |

> El stack Terraform está listo. El deploy depende de **3 frentes que NO son Terraform**:
> **DevOps/Fede** (red + habilitar el rol), **código del backend** (adapter OpenSearch ✅) y **chart/Helm** (SAs + values).
> Ver [ADR-037](../adr/ADR-037-iac-terraform-stack-strategy.md), [b8-network-design.md](../architecture/b8-network-design.md), [infra/terraform/README.md](../../infra/terraform/README.md).

## Contexto del entorno AWS (verificado)

- **Cuenta de infra `828876761290`** — ahí están `vpcs`, el bucket `tekiio-terraform-state`, el OIDC provider y el rol de Terraform. *(El SSO del dev entra a `802307542024`, otra cuenta.)*
- **`TerraformGitMobeatsRole`** (en `828876761290`): rol con `AdministratorAccess`, asumible vía OIDC `git.mobeats.com.ar` desde el CI. Su trust HOY solo permite `project_path:tekiio/terraform/*` (main/develop).
- **OIDC provider `git.mobeats.com.ar`**: ✅ ya existe.
- ⚠️ El permission set SSO `TekiioAdministratorAccess` está **capado** (deniega hasta `s3:ListAllMyBuckets`) → no sirve para operar el stack.
- **Deploy = por pipeline** (igual que `vpcs`): el job `apply:dev`/`apply:prod` (manual) asume el rol y corre `plan`+`apply`.

---

## 🚦 Gate 1 — Habilitar el acceso (para que el pipeline/plan funcione)

- [ ] **1. Ampliar el trust del `TerraformGitMobeatsRole`** → agregar al `StringLike sub`: `project_path:mobeatsproducts/ai-knowledgebase/*:ref_type:branch:ref:main` y `...:ref:dev`. ⚠️ La rama es **`dev`** (NO `develop`, a diferencia de tekiio/terraform). — *Fede*
- [ ] **2. Variable CI/CD `AWS_OIDC_ROLE_ARN`** = `arn:aws:iam::828876761290:role/TerraformGitMobeatsRole`, en *Settings → CI/CD → Variables* del repo — *Vos / Fede*
- [x] **3. ✅ KEY del state de `vpcs`** = `terraform-vpcs/terraform.tfstate` en `tekiio-terraform-state` (verificado en S3) — coincide con `vpcs_state_key` — *verificado*
- [x] **4. ✅ Workspace `dev`** — confirmado: el state vive en `env:/dev/terraform-vpcs/terraform.tfstate` (patrón de workspace). El RAG deriva el workspace de `terraform.workspace` — *verificado*
- [x] **5. ✅ Contrato de outputs de `vpcs`** — VERIFICADO contra su `outputs.tf`: expone `vpc_id` + `private_subnets` (+ `vpc_cidr_block`/`public_subnets`/`web_security_group_id`). El RAG consume los 2 que necesita, con nombres/tipos exactos — *verificado*
- [ ] *(opcional)* **Rol admin propio** para el dev en `828876761290`, si se quiere `terraform plan` LOCAL (el SSO actual no sirve; el rol de CI es OIDC-only) — *Fede*

## 🚦 Gate 2 — Para que el `apply` no falle

- [ ] **6. Tags k8s en subnets** — VERIFICADO que NO están (las subnets solo tienen `Environment`/`Project`/`Name`). Fede debe agregar en `vpcs`: privadas → `kubernetes.io/role/internal-elb`=`1`, públicas → `kubernetes.io/role/elb`=`1`. En el módulo vpc: `private_subnet_tags` / `public_subnet_tags`. (No bloquea el `apply`; sí el ALB en la Fase E.) — *Fede (cambio en vpcs)*
- [x] **7. ✅ 2 subnets privadas en 2 AZ distintas** — confirmado en consola: `tekiio-dev-vpc-private-us-east-1a` + `...-1b` (AZ `us-east-1a` y `us-east-1b`). VPC `vpc-01898f8e122dfe906`, cuenta `828876761290`, CIDR `10.0.0.0/16` — *verificado*
- [ ] **8. Verificar versiones en us-east-1** (cuando haya acceso): PG **16.8**, Valkey **7.2**, OpenSearch_**2.17**, K8s **1.34** — *Vos*
- [ ] **9. Service-linked role de OpenSearch** — si la cuenta no lo tiene, `create_opensearch_service_linked_role = true` — *Vos*
- [ ] **10. Primer `apply` por CI** (`apply:dev`, manual). Modelo CI-driven, **NO apply local** — sin huevo-gallina (el runner de GitLab no depende del EKS del RAG) — *Vos (botón ▶️)*

## 🚦 Gate 3 — Para que la app DESPLIEGUE (post-Terraform)

- [x] **11. ✅ Adapter OpenSearch** — SigV4 + TLS (modo dual `none`/`sigv4`). Falta activarlo en `values-dev` (#13) — *Código backend*
- [ ] **12. Chart**: ServiceAccount `mobeats-kb-backend` anotado con `eks.amazonaws.com/role-arn` = `terraform output iam_backend_role_arn` (el SA de External Secrets se anota en su add-on, no en este chart) — *Helm*
- [x] **13. ✅ `values-dev.yaml`**: endpoints (`terraform output`) + **omitir** `STORAGE_ACCESS_KEY/SECRET` (IRSA) + `OPENSEARCH_USE_SSL=true`/`AUTH_MODE=sigv4`/`AWS_REGION=us-east-1`. **Corrección (2026-09-02, ADR-038):** el `audience` del bloque `auth` ya NO es `cognito_audience` — el IdP es Google Workspace y `audience` es el Client ID de Google (Cognito quedó como rollback comentado). Ver `docs/setup/auth-access.md` — *Helm*
- [ ] **14. Add-ons después de `iam/`**: `aws-ebs-csi-driver` + AWS Load Balancer Controller (con IRSA) + External Secrets — *Add-ons*
- [ ] **15. Rotación RDS** (7 días por `manage_master_user_password`): Reloader o reconexión — *Deploy*
- [ ] **16. pgvector**: `CREATE EXTENSION vector` en la migración Alembic post-apply — *Migración*
- [x] **17. ✅ Redirect URI del frontend de dev**: dominio real (`rag-kb-dev.tekiio.mobeats.io`) registrado en el cliente OAuth de **Google** (consola de Google Cloud). `callback_urls` de Cognito solo importa para el rollback — *Decisión*

## 🟡 Transversal / recomendado (no bloquea dev)

- [x] **OIDC provider `git.mobeats.com.ar`** — ✅ ya existe en `828876761290`
- [ ] **NAT por AZ** y/o **VPC endpoints** (ECR/S3/Bedrock/Secrets/STS) — el single NAT de `vpcs` es SPOF + cobra data processing — *Fede*

---

## Mapa de responsables

| Frente | Ítems | Quién |
|--------|-------|-------|
| Habilitar el rol (trust + var) + red de `vpcs` | 1-7, NAT | DevOps (Fede) |
| Código backend | 11 ✅ | Equipo backend |
| Chart / Helm / add-ons | 12, 13, 14, 15 | Quien despliega |
| Operación / decisiones | 8, 9, 10, 16, 17 | Vos |

## Secuencia recomendada

```
1. Fede: ampliar trust del rol (#1) + var CI (#2) + state/workspace/outputs (#3-5) + tags/AZ (#6-7)
2. push a develop → job apply:dev (manual ▶️) → plan + apply en la cuenta 828876761290
3. terraform output → poblar values-dev.yaml (#13) → instalar add-ons (#14)
4. Resolver chart/migración (#12, #15, #16) → helm upgrade --install
5. Smoke test (GET /health, POST /query)
```
