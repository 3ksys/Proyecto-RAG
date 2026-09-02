# B8 — Plan de ejecución: deploy de la APP sobre la infra (fases B–F)

| Campo | Valor |
|-------|-------|
| Entorno | **dev** (cuenta `828876761290`, `us-east-1`, ns `mobeats-kb-dev`) |
| Estado infra | ✅ **Terraform `apply:dev` aplicado** (EKS, RDS, OpenSearch, ElastiCache, S3, ECR, Cognito, IAM/IRSA) |
| Modelo de deploy | **Todo por CI** (el job asume el rol OIDC; coherente con `apply:dev`) |
| Alcance de este plan | Las fases **B–F** del [runbook](b8-deploy-runbook.md) — poner el RAG a correr sobre la infra |

> Este plan **resuelve las 2 decisiones grandes**, detalla cada fase (quién / qué / verificación),
> separa **lo que se prepara como código** de **lo que requiere AWS/Fede**, y lista las
> **decisiones abiertas** que hay que cerrar antes de avanzar.

---

## ✅ Decisiones resueltas

1. **Acceso al cluster → TODO POR CI.** El rol `TerraformGitMobeatsRole` ya es **admin del EKS**
   (`cluster_creator` + `AmazonEKSClusterAdminPolicy`, visto en el `apply`). El deploy de Helm y
   los add-ons van en **jobs de CI** que asumen ese rol (`aws eks update-kubeconfig` + `helm`).
   **No** se crean access entries para identidades de devs.
2. **`values-dev.yaml`** = archivo nuevo, derivado de `values-aws.yaml`, con los endpoints reales
   inyectados desde `terraform output` (sustitución en el job de CI con `envsubst`, no a mano).
3. **LLM de chat → `anthropic.claude-sonnet-4-6` (Bedrock).** Sweet spot calidad/precio para RAG
   ($3/$15 + ~10% premium regional us-east-1); excelente en español y citado fiel; el `BedrockAdapter`
   ya lo soporta (formato Anthropic Messages → swap por config, solo cambia `BEDROCK_MODEL_ID`). Opus 4.8
   si la calidad lo exige, Haiku 4.5 para dev barato — ambos son cambio de config, no de adapter.
   **FUTURO (próximas releases):** evaluar modelos Z.ai/GLM en Bedrock (`zai.glm-5`, ~5x más baratos,
   open-weights líderes en Intelligence Index) — requiere un adapter NUEVO (GLM usa el formato Converse,
   no el Anthropic Messages) + A/B de calidad en español y citado sobre BRDs reales antes de adoptar.
4. **Embeddings → Bedrock a demanda (Cohere Embed Multilingual).** En vez de un node group Ollama
   prendido 24/7 (`m6i.large` ≈ $70-80/mes en dev, uso esporádico = desperdicio), los embeddings van por
   API (`InvokeModel`, pay-per-use, centavos/mes). Cohere Multilingual = mejor calidad en español sobre los
   BRDs; **1024 dims** (NO toca el índice `pgvector vector(1024)`); el IAM backend ya tiene `bedrock:InvokeModel`.
   Ya implementado y testeado: `BedrockEmbeddingAdapter` (vía `boto3 invoke_model`, modelo
   `cohere.embed-multilingual-v3`) + el switch `EMBEDDING_PROVIDER` en `get_embedding_adapter()` y en
   `_worker_startup`; el node group `ollama` del EKS se **eliminó** (el módulo eks ignora `desired_size`, así que un scaled-to-zero no apagaba el nodo; reversible vía git).
   Falta solo setear `EMBEDDING_PROVIDER=bedrock` en `values-dev`/configmap (Fase E) y el model access de
   Cohere en Bedrock (ya habilitado). El corpus en AWS se ingesta fresco → sin re-indexar datos previos.
   Local sigue con Ollama bge-m3 (gratis).

---

## 🔴 Prerequisitos BLOQUEANTES (antes de las fases)

| # | Qué | Quién | Bloquea |
|---|-----|-------|---------|
| P1 | **Tags k8s en subnets de `vpcs`** (`kubernetes.io/role/internal-elb=1` priv, `/role/elb=1` púb) | **Fede** | el ALB (Fase E/F) |
| P2 | ✅ **RESUELTO** → embeddings por Bedrock a demanda (Cohere Multilingual; ver resueltas #4). Model access de Cohere Embed ✅ habilitado; node group `ollama` eliminado en código (el `apply:dev` lo destruye) | Vos/Fede | — |
| P3 | (recom.) **VPC endpoints** ECR/S3/Bedrock/Secrets/STS, o NAT por AZ | Fede | costo/SPOF, no funcional |

---

## Fases

### 🅑 Fase B — Imágenes a ECR · *preparo código*
- **Qué:** build + push de `api` y `frontend` a ECR, tag versionado (NO `:latest`).
- **Cómo:** reemplazar el `echo` del job `build:api` por **kaniko** (build sin Docker privilegiado), OIDC → `aws ecr get-login-password`. Agregar `build:frontend`.
- **Permisos:** el rol de CI tiene `AdministratorAccess` → push a ECR OK.
- **Verificación:** imágenes visibles en los repos ECR (`mobeats-kb-dev/api`, `/frontend`).

### 🅒 Fase C — Add-ons del cluster · *preparo código · ejecuta CI*
Instalar (job CI con `helm`), **en orden**:
1. **aws-ebs-csi-driver** (+ IRSA) → PVCs.
2. **AWS Load Balancer Controller** (+ IRSA propio, policy oficial) → crea el ALB desde el Ingress. **Depende de P1 (tags).**
3. **External Secrets Operator** (+ IRSA = `terraform output iam_external_secrets_role_arn`).

### 🅓 Fase D — SA + Secrets + migración · *preparo código · ejecuta CI*
1. **ServiceAccount `mobeats-kb-backend`** (en el chart) anotado con `eks.amazonaws.com/role-arn = iam_backend_role_arn` (#12).
2. **SecretStore + ExternalSecret CRs** → leen de Secrets Manager (`mobeats-kb/dev/valkey` + el secret dinámico del RDS por `manage_master_user_password`) → generan las K8s Secrets `mobeats-kb-postgres-secret` / `-valkey-secret` (nombres del contrato de swap).
3. **Migración** (Job con la imagen del backend): `alembic upgrade head` → schema + `CREATE EXTENSION vector` (pgvector, #16). **Orden:** RDS ✅ → ExternalSecrets → migración → app.

### 🅔 Fase E — Deploy de la app (Helm) · *preparo código · ejecuta CI*
`values-dev.yaml` con (de `terraform output`):
- `externalPostgres.host` = `data_rds_host`; `externalRedis.host` = `data_elasticache_endpoint`
- `externalOpenSearch.host` = `data_opensearch_endpoint` + `OPENSEARCH_USE_SSL=true` / `AUTH_MODE=sigv4` / `AWS_REGION=us-east-1`
- `externalS3.bucket` = `data_s3_bucket` (**omitir** `STORAGE_ACCESS_KEY/SECRET` → IRSA)
- `auth.issuer/jwksUri/audience/googleWorkspaceHd` = valores de **Google Workspace** (`accounts.google.com` + Client ID + dominios aceptados) — **corrección (2026-09-02, ADR-038): NO `cognito_*`.** Cognito quedó retirado como IdP; Terraform sigue creándolo solo como rollback (ver `values-dev.yaml`, bloque comentado).
- `image.repository` = `ecr_image_repository_prefix`
- `LLM_PROVIDER=bedrock` + `BEDROCK_MODEL_ID=anthropic.claude-sonnet-4-6` (model access ✅; 4.x puede requerir el inference profile `us.anthropic.claude-sonnet-4-6`)
- `keycloak.enabled=false`, `ollama.enabled=false` + `EMBEDDING_PROVIDER=bedrock` (+ opcional `bedrock_embedding_model`; embeddings por Bedrock, **sin** `OLLAMA_BASE_URL`)

`helm upgrade --install mobeats-kb ./charts/mobeats-kb -f values-dev.yaml -n mobeats-kb-dev` → pods Running.

### 🅕 Fase F — DNS + verificación · *Fede + vos*
- **Route53**: A/ALIAS al hostname del ALB. Depende del **dominio dev** (#17 → registrar el
  redirect URI en el **cliente OAuth de Google** — consola de Google Cloud, NO Terraform.
  `callback_urls` de Cognito solo importa para el rollback).
- **Reloader** (stakater): reinicia pods al rotar la password de RDS (cada 7 días, #15).
- **Smoke:** `GET /health` (200) + `POST /query` (RAG end-to-end).

---

## 🟢 Lo que preparo YO (código, sin tocar AWS)
Job CI build+push ECR (kaniko) · jobs/manifiestos de add-ons + IRSA · `SecretStore`+`ExternalSecret` CRs · Job de migración · `values-dev.yaml` (con `envsubst`) · SA backend en el chart · job `deploy-staging` real (helm por CI).

## 🔵 Lo que requiere AWS / Fede / decisiones (NO lo hago yo)
Tags subnets (P1, Fede) · ejecutar los jobs/helm en AWS (CI con OIDC) · `terraform output` (vos) · Route53/dominio (#17) · verificación en la nube.

---

## ⚠️ Decisiones ABIERTAS (cerrar antes de codear cada fase)

1. **Embeddings / Ollama — ✅ RESUELTO.** El RAG en AWS NO usa Ollama: los embeddings van por **Bedrock a
   demanda (Cohere Embed Multilingual)** — ver Decisiones resueltas #4. El node group `ollama` del EKS se **eliminó**
   (el módulo eks ignora `desired_size` → un scaled-to-zero no apagaba el nodo; reversible vía git). Implementación **ya hecha y testeada**:
   `BedrockEmbeddingAdapter` (`boto3 invoke_model`) + switch `EMBEDDING_PROVIDER` en `get_embedding_adapter()`
   y `_worker_startup` (default `ollama` local | `bedrock` AWS; ambos 1024 dims). Falta solo setear
   `EMBEDDING_PROVIDER=bedrock` en `values-dev`/configmap (Fase E) y el model access de Cohere en Bedrock (ya
   habilitado). Local sigue con el pod Ollama bge-m3 (gratis).
2. **LLM de chat: ✅ RESUELTO** → `anthropic.claude-sonnet-4-6` (ver Decisiones resueltas #3; GLM/Z.ai a evaluar
   en próximas releases). Queda solo el prerequisito operativo: **habilitar el model access de Claude en Bedrock**
   (consola → Bedrock → Model access), sino `InvokeModel` da `AccessDenied`. — *Vos/Fede*
3. **Dominio de dev** para el frontend + registrar su redirect URI en el cliente OAuth de
   Google (#17; `callback_urls` de Cognito es solo el rollback, no el camino activo).
4. **Build en CI:** confirmar que el runner ARM64 permite **kaniko** (lo más probable) vs dind.

---

## Orden de ejecución sugerido
```
0. Fede: tags subnets (P1)         +  Vos/equipo: resolver Ollama (P2) y Bedrock model id
1. (yo) preparo el código B–E      →  commits por fase, revisás cada uno
2. (CI) Fase B  → imágenes en ECR
3. (CI) Fase C  → add-ons (EBS CSI, ALB Controller, External Secrets)
4. (CI) Fase D  → ExternalSecrets + migración (alembic + pgvector)
5. (CI) Fase E  → helm upgrade de la app → pods Running
6. (Fede/vos) Fase F → DNS + smoke (GET /health, POST /query)
```

## Referencias
- [b8-deploy-runbook.md](b8-deploy-runbook.md) — el flujo conceptual A–F
- [b8-pre-deploy-checklist.md](b8-pre-deploy-checklist.md) — gates 1/2/3 + responsables
