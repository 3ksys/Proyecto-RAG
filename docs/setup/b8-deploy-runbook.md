# B8 — Runbook de deploy (AWS, entorno dev)

| Campo | Valor |
|-------|-------|
| Entorno | **dev** (cuenta de infra `828876761290`, región `us-east-1`) |
| Modelo | Infra por **CI** (Terraform/OIDC) · app por **Helm** |
| Prerequisito | **Cerrar Gate 1 y 2** del [checklist](b8-pre-deploy-checklist.md) con Fede ANTES de empezar |
| Fecha | 2026-06-24 |

> Orden mental: **A** Terraform crea la infra → **B** imágenes a ECR → **C** cluster + add-ons →
> **D** SAs + secrets + migración → **E** Helm despliega la app → **F** DNS + smoke.
> La **A** es un botón; **B–F** es el laburo fino. Ver el flujo completo abajo.

---

## 🅐 Fase A — Infra (Terraform, por CI) · ~20-25 min

Prerequisitos: trust del rol ampliado a `mobeatsproducts/ai-knowledgebase/*` + variable CI `AWS_OIDC_ROLE_ARN` (checklist #1, #2).

1. `git push` a la rama **`develop`** (tocando `infra/terraform/**`, o disparar el pipeline manual).
2. En GitLab → pipeline → job **`apply:dev`** (aparece en pausa, `when: manual`) → clickear **▶️**.
3. El job: OIDC → asume `TerraformGitMobeatsRole` → `init` → `workspace dev` → `plan` → `apply`.
4. Crea (Terraform resuelve el orden): ECR · IAM/IRSA · EKS (~12 min) · RDS+pgvector (~10 min) · ElastiCache · OpenSearch (~15 min) · Cognito · S3.
5. Guardar los **outputs** (de los logs del job o `terraform output`):

| Output | Para qué |
|--------|----------|
| `ecr_image_repository_prefix` | `image.repository` del chart (Fase B/E) |
| `eks_cluster_name` | `update-kubeconfig` (Fase C) |
| `data_rds_host` / `data_elasticache_endpoint` / `data_opensearch_endpoint` / `data_s3_bucket` | endpoints para `values-dev` (Fase E) |
| `cognito_issuer` / `cognito_jwks_uri` / `cognito_audience` | bloque `auth` (Fase E) |
| `iam_backend_role_arn` / `iam_external_secrets_role_arn` | anotar los SA (Fase D) |

> ⚠️ Si el `check` de "2 AZ distintas" aborta el plan → las subnets de `vpcs` no están en 2 AZ (volver a Fede, checklist #7).

## 🅑 Fase B — Imágenes a ECR

```bash
aws ecr get-login-password --region us-east-1 \
  | docker login --username AWS --password-stdin <ecr_image_repository_prefix>

# por cada imagen (api, frontend):
docker build -t <ecr_image_repository_prefix>/api:<tag> -f apps/backend/Dockerfile .
docker push  <ecr_image_repository_prefix>/api:<tag>
# idem frontend
```
> Puede ir por el **stage `build` del CI** apuntado a ECR. NO usar `:latest` (ADR-011/016/018) — tag versionado.

## 🅒 Fase C — Conectar al cluster + add-ons

```bash
aws eks update-kubeconfig --name mobeats-kb-dev --region us-east-1
kubectl get nodes   # solo el node group app (el de Ollama está scaled-to-zero, 0 nodos)
```
> ⚠️ **Decisión de acceso**: el admin del cluster es el rol de CI (creator). Para correr `kubectl`/`helm` con tu identidad necesitás un **access entry** en el EKS — o hacer el deploy de Helm **también por CI** (job que asume el rol). Definir antes de la Fase C.

Add-ons (Helm), en este orden:
- [ ] **AWS Load Balancer Controller** (chart `eks/aws-load-balancer-controller`) + su IRSA → crea el ALB desde el Ingress.
- [ ] **External Secrets Operator** (chart `external-secrets/external-secrets`) + su IRSA (anotar su SA con `iam_external_secrets_role_arn`).
- [ ] **aws-ebs-csi-driver** + su IRSA → PVCs. *(Difierido de `iam/` a propósito: instalar acá, no antes.)*

## 🅓 Fase D — ServiceAccounts + Secrets + Migración

1. **ServiceAccount del backend** (chart): `mobeats-kb-backend` anotado con
   `eks.amazonaws.com/role-arn: <iam_backend_role_arn>`. Los deployments api/worker/rag lo referencian.
2. **ExternalSecret CRs** → apuntan a Secrets Manager (`mobeats-kb/dev/valkey` + el secret dinámico de RDS) → ESO crea las K8s Secrets (`mobeats-kb-valkey-secret`, `mobeats-kb-postgres-secret`).
3. **Migración** (job/pod con la imagen del backend):
   ```bash
   alembic upgrade head   # crea el schema + CREATE EXTENSION vector (pgvector)
   ```
   > Orden obligatorio: RDS listo (Fase A) → migración → app (Fase E).

## 🅔 Fase E — Deploy de la app (Helm)

Crear **`values-dev.yaml`** con los outputs de la Fase A:

| Clave del chart | Valor |
|-----------------|-------|
| `externalPostgres.host` / `.port` / `.database` | `<data_rds_host>` / `5432` / `mobeats_kb` |
| `externalRedis.host` / `.port` | `<data_elasticache_endpoint>` / `6379` |
| `externalOpenSearch.host` + `OPENSEARCH_USE_SSL=true` / `OPENSEARCH_AUTH_MODE=sigv4` / `OPENSEARCH_AWS_REGION=us-east-1` | `<data_opensearch_endpoint>` |
| `externalS3.bucket` (**OMITIR** `STORAGE_ACCESS_KEY/SECRET` → IRSA) | `<data_s3_bucket>` |
| `auth.issuer` / `.jwksUri` / `.audience` | `<cognito_issuer>` / `<cognito_jwks_uri>` / `<cognito_audience>` |
| `image.repository` | `<ecr_image_repository_prefix>` |
| `LLM_PROVIDER` + `BEDROCK_MODEL_ID` | `bedrock` + el model id |
| `EMBEDDING_PROVIDER` + `bedrock_embedding_model` | `bedrock` + `cohere.embed-multilingual-v3` (embeddings por Bedrock a demanda) |
| `keycloak.enabled` | `false` (en AWS el IdP es Cognito) |

```bash
helm upgrade --install mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-dev.yaml -n mobeats-kb-dev
kubectl get pods -n mobeats-kb-dev   # api/worker/rag/frontend → Running
```
> El Ingress + el LB Controller crean el **ALB** y **su propio SG** (default, aislado). Requiere
> los tags k8s en subnets (checklist #6). DECISIÓN: NO se reutiliza el `web_security_group_id`
> de `vpcs` (no hay política de SG compartido en Tekiio) → no agregar la annotation
> `alb.ingress.kubernetes.io/security-groups`; el controller lo gestiona solo.

## 🅕 Fase F — DNS + verificación

1. **Route53**: registro (A/ALIAS) apuntando al hostname del ALB (`kubectl get ingress -n mobeats-kb-dev`).
2. **Reloader** (stakater): instalar para que la rotación de password de RDS (cada 7 días) reinicie los pods → sin conexiones rotas.
3. **Smoke test**:
   ```bash
   curl https://<dominio-dev>/health           # 200
   curl -X POST https://<dominio-dev>/query ... # respuesta del RAG end-to-end
   ```

---

## Las 2 decisiones grandes (resolver antes del deploy)

1. **Acceso al cluster** — ¿`kubectl`/`helm` local (con access entry para tu identidad) o todo por CI (job que asume el rol)? Recomendado: por CI, coherente con el modelo.
2. **`values-dev.yaml`** — es el corazón del Gate 3. Se arma con los `terraform output` (tabla de la Fase E). Hoy hay `values-aws.yaml` como referencia; `values-dev` es el específico de este entorno.

## Referencias
- [b8-pre-deploy-checklist.md](b8-pre-deploy-checklist.md) — gates 1/2 (cerrar ANTES) + responsables
- [infra/terraform/README.md](../../infra/terraform/README.md) — operar el stack (workspace/plan/apply)
- [ADR-037](../adr/ADR-037-iac-terraform-stack-strategy.md) · [b8-network-design.md](../architecture/b8-network-design.md)
