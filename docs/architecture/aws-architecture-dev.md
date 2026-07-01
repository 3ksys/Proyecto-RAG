# Arquitectura AWS — Mobeats Knowledge Base (dev)

| Campo | Valor |
|-------|-------|
| Versión | 1.0.0 |
| Fecha | 2026-07-01 |
| Entorno | **dev** (single-AZ) |
| Cuenta AWS | `828876761290` |
| Región | `us-east-1` |
| Cluster | `mobeats-kb-dev` (EKS 1.34, endpoint privado) |
| Bloque | B8 — Deploy AWS |

> 🖱️ **Diagrama interactivo** (servicios clickeables con detalle funcional + desglose de costos):
> - Local (repo): [`../interactives/aws-architecture-dev.html`](../interactives/aws-architecture-dev.html) — descargar y abrir en el browser.
> - Hosteado: <https://claude.ai/code/artifact/69a93141-e454-47d4-83e8-b3ffb169702b>
>
> Este documento (`.md`) es la fuente de verdad versionada; el HTML es la vista interactiva.

---

## 1. Visión general

RAG multi-tenant desplegado en **Amazon EKS con endpoint privado** sobre servicios **managed** (in-cluster OFF).
El acceso operativo y el deploy del CI entran por un **túnel SSM** — el API server no está expuesto a internet.
La arquitectura hexagonal permite swapear proveedores (Bedrock, Cognito, RDS) sin tocar el dominio ni el RAG.

```mermaid
flowchart TB
    user([Usuario])
    subgraph edge["Edge / Red"]
      r53["Route 53<br/>DNS + ALIAS A"]
      acm["ACM<br/>cert wildcard *.tekiio.mobeats.io"]
      alb["ALB compartido<br/>HTTPS + redirect + filtro IP"]
    end
    subgraph eksg["EKS privado — mobeats-kb-dev (1× m7g.large Graviton)"]
      fe["frontend<br/>Next.js 14"]
      api["api<br/>FastAPI + RAG in-process"]
      wk["worker<br/>Arq (ingesta)"]
    end
    subgraph aig["Amazon Bedrock"]
      gen["Generación<br/>Haiku 4.5 + Sonnet 4.6"]
      emb["Embeddings<br/>Cohere Embed v3 (1024d)"]
    end
    subgraph datag["Datos managed"]
      rds[("RDS PostgreSQL 16<br/>+ pgvector (RLS)")]
      os[("OpenSearch<br/>BM25")]
      vk[("ElastiCache<br/>Valkey")]
      s3[("S3<br/>raw docs")]
    end
    cog["Cognito<br/>OIDC + PKCE"]
    sm["Secrets Manager<br/>(+ External Secrets)"]

    user --> r53 --> alb
    acm -. TLS .-> alb
    alb -->|host rag-kb-dev| fe
    alb -->|host api-rag-kb-dev| api
    fe -. login/logout OIDC .-> cog
    api -. valida ID token .-> cog
    api --> gen
    api --> emb
    api --> rds
    api --> os
    api --> vk
    wk --> s3
    wk --> emb
    wk --> rds
    wk --> os
    sm -. sync a K8s Secrets .-> eksg
```

**Principios de diseño**

- **Managed-first:** los 4 servicios de datos locales (CloudNativePG, Valkey, OpenSearch, MinIO) se reemplazan por RDS / ElastiCache / OpenSearch Service / S3. In-cluster OFF en `values-dev.yaml`.
- **Endpoint privado + túnel SSM:** sin bastion ni API server público. El runner del CI abre un port-forward SSM al endpoint privado para el `helm upgrade`.
- **IRSA en todo:** auth de AWS a nivel de pod (sin claves estáticas).
- **Modelo LLM por nodo:** los nodos de alto volumen (`query_analyzer` + `generator`) corren en Haiku 4.5; el `validator` en Sonnet 4.6.

---

## 2. Servicios por capa

### 2.1 Edge / Red

| Servicio | Sizing / tipo | Función | Notas |
|----------|---------------|---------|-------|
| **Route 53** | Hosted zone `tekiio.mobeats.io` | DNS. Registros ALIAS A `rag-kb-dev` y `api-rag-kb-dev` → ALB | Zona en esta cuenta |
| **ACM** | Cert wildcard `*.tekiio.mobeats.io` | Termina TLS en el ALB; cubre frontend + api | Validado por DNS, auto-renovado |
| **ALB** | 1 ALB internet-facing (IngressGroup `mobeats-kb-dev`) | Host-based routing: `rag-kb-dev`→frontend, `api-rag-kb-dev`→api. HTTPS, redirect 80→443, filtro por IP (`inbound-cidrs`) | Lo provisiona el AWS Load Balancer Controller desde los Ingress |

### 2.2 Cómputo — EKS

| Servicio | Sizing / tipo | Función | Notas |
|----------|---------------|---------|-------|
| **Amazon EKS** | Control plane, K8s 1.34, endpoint **privado** | Orquestación. Acceso por túnel SSM | `endpoint_public_access=false` |
| **Managed Node Group** | 1× `m7g.large` (Graviton arm64, 2 vCPU/8 GiB), desired 1 / min 1 / max 3 | Corre todos los pods + add-ons. SSM habilitado (jump host al endpoint privado) | arm64 debe matchear la imagen arm64 del runner |
| **api** (FastAPI) | pod · 1 réplica | Sirve `/query`, `/validate`, `/sources`. RAG in-process (query_analyzer → retriever → reranker → generator/validator). Valida JWT de Cognito | IRSA → Bedrock/S3/OpenSearch |
| **worker** (Arq) | pod · 1 réplica | Ingesta async: S3 → parse (PDF/DOCX/TXT) → chunk → embed (Cohere) → persist (pgvector) → index (OpenSearch). Cola vía Valkey | Retry + dead-letter |
| **frontend** (Next.js 14) | pod · 1 réplica | SPA del chat. OIDC Auth Code + PKCE, respuestas citadas, badge de confianza y tokens/costo | `NEXT_PUBLIC_*` horneadas en build |
| **Add-ons** | ALB Controller · EBS CSI · External Secrets | Provisionan el ALB, volúmenes EBS gp3 y sincronizan Secrets Manager → K8s Secrets | Los 3 con IRSA |

### 2.3 IA — Amazon Bedrock

| Servicio | Modelo | Función | Precio (1M tok) |
|----------|--------|---------|-----------------|
| **Generación** | Haiku 4.5 (`generator` + `query_analyzer`) + Sonnet 4.6 (`validator`) | Síntesis con grounding + citas; análisis de intent; validación de test-cases | Haiku $1/$5 · Sonnet $3/$15 |
| **Embeddings** | Cohere Embed Multilingual v3 (1024d) | Vectoriza queries e ingesta; matchea el índice `pgvector(1024)` | $0.10 |

> Modelo por nodo configurable por `BEDROCK_FAST_MODEL_ID` (Haiku = `us.anthropic.claude-haiku-4-5-20251001-v1:0`). El `validator` (red de seguridad) se queda en Sonnet.

### 2.4 Datos (managed)

| Servicio | Sizing (dev) | Función | Notas |
|----------|--------------|---------|-------|
| **RDS PostgreSQL 16 + pgvector** | `db.t4g.medium`, 20 GB gp3 (autoscale 100), **single-AZ** | Fuente de verdad: orgs/users/projects/sources/chunks + `embedding vector(1024)` HNSW. RLS multi-tenant por `org_id` | Multi-AZ en prod. Secreto en Secrets Manager |
| **Amazon OpenSearch 2.17** | `t3.small.search` ×1, 20 GB EBS | Índice léxico BM25 (`mobeats-kb-chunks`) para retrieval híbrido | **Best-effort:** si SigV4 falla, degrada a semantic-only (pgvector). Re-habilitar BM25 es deuda |
| **ElastiCache (Valkey 7.2)** | `cache.t4g.micro` ×1 | Cola Arq + cache + blacklist de JWT (fail-closed) | single node en dev |
| **Amazon S3** | `mobeats-kb-dev-raw` | Documentos raw. Key `{org_id}/{source_id}/{filename}` | IRSA; `force_destroy=true` en dev |

### 2.5 Identidad

| Servicio | Tipo | Función | Notas |
|----------|------|---------|-------|
| **Amazon Cognito** | User pool `us-east-1_D5LYBnwE9`, OIDC + PKCE | IdP en AWS (reemplaza Keycloak). Hosted UI para login/logout | Logout por `/logout` del hosted UI (Cognito no expone `end_session_endpoint`) |
| **Lambda (Pre-Token-Gen)** | Trigger V2_0 | Inyecta custom claims (`org_id`, `project_ids`, `roles_json`) en el ID token | Sustrato del RBAC + RLS |

### 2.6 Secrets · IAM · CI · Soporte

| Servicio | Tipo | Función | Notas |
|----------|------|---------|-------|
| **Secrets Manager** | postgres · valkey · opensearch · app | Secretos de app y datos; sincronizados a K8s por External Secrets | ~$0.40/secreto |
| **IAM / IRSA** | 4 roles | Auth de AWS a nivel de pod: backend (Bedrock/S3/OpenSearch), external-secrets, ALB Controller, EBS CSI | Wildcards de foundation-model us-east-1/2/west-2 + inference-profile → cubren Sonnet y Haiku |
| **Amazon ECR** | api + frontend images | Registry privado (repos immutable); build BuildKit + push OIDC | — |
| **GitLab CI + SSM** | externo | OIDC → AssumeRole. Build a ECR, Terraform (plan/apply), `deploy:dev` por túnel SSM al endpoint privado | Runner en cuenta Tekiio (no factura acá) |
| **Terraform state** | S3 + DynamoDB lock | Estado de IaC; workspaces por entorno | — |
| **CloudWatch** | Logs + métricas | Logs de pods + métricas de infra | Ajustable con retención |
| **KMS** | Claves de cifrado | Cifra RDS, Secrets, EBS, OpenSearch at-rest | — |
| **NAT Gateway** | VPC (stack `vpcs`) | Egress de subnets privadas (pull de imágenes, APIs de AWS) | Factura en esta cuenta; VPC read-only con tags k8s |

---

## 3. Flujos

### 3.1 Consulta (RAG)

```mermaid
sequenceDiagram
    participant U as Usuario
    participant A as ALB
    participant API as api (FastAPI)
    participant AN as query_analyzer (Haiku)
    participant R as retriever
    participant RR as reranker
    participant G as generator (Haiku)
    U->>A: GET https://rag-kb-dev... (login Cognito)
    U->>A: POST /query (Bearer ID token)
    A->>API: host api-rag-kb-dev
    API->>AN: intent + filtros (tool use)
    AN->>R: retriever
    R->>R: pgvector (semántico) + OpenSearch (BM25, best-effort)
    R->>RR: RRF + confidence
    RR->>G: generación con grounding + citas
    G-->>API: respuesta + usage (tokens/costo Haiku)
    API-->>U: answer + sources + badge
```

### 3.2 Ingesta (worker)

`POST /sources` (alta + encola) → upload a **S3** `{org_id}/{source_id}/{filename}` → el **worker** baja el raw → parsea (PDF/DOCX/TXT) → chunkea (≤2048 chars, límite de Cohere) → embebe (**Cohere**) → persiste en **pgvector** → indexa en **OpenSearch** → marca la source `completed`/`failed`. Cola y estado vía **Valkey**.

---

## 4. Costos (dev)

> ⚠️ AWS es pay-as-you-go. La tabla es el **run-rate de un mes completo** (24/7, precios de lista `us-east-1` on-demand, single-AZ). Reconciliado con el gasto **real** de junio 2026 (§4.2).

### 4.1 Run-rate mensual estimado

| Servicio | Sizing | ~US$/mes |
|----------|--------|---------:|
| EKS control plane | 1 cluster @ $0.10/hr | 73 |
| Nodo EKS | 1× `m7g.large` (Graviton) | 60 |
| RDS PostgreSQL + pgvector | `db.t4g.medium` + 20 GB, single-AZ | 47 |
| NAT Gateway + EBS + transfer | VPC compartido | ~45 |
| OpenSearch | `t3.small.search` ×1 + 20 GB | 28 |
| ALB | 1 ALB + LCUs | 20 |
| ElastiCache (Valkey) | `cache.t4g.micro` ×1 | 12 |
| CloudWatch | logs + métricas | 7 |
| Bedrock (LLM + embeddings) | por uso (volumen dev) | ~10 |
| S3 · ECR · Secrets · KMS · Route53 · TF state | varios chicos | ~8 |
| **Total run-rate (dev)** | | **~$300** |

### 4.2 Gasto real — junio 2026 (AWS Cost Explorer)

**Total junio: US$74.20** — pero junio fue el **mes del deploy**, un mes **parcial**: la infra se levantó progresivamente (EKS ~25-jun, RDS ~26-jun, ALB 30-jun).

| Servicio | Real jun-2026 (parcial) | Lectura |
|----------|------------------------:|---------|
| EC2-Other (EBS + NAT + transfer) | $22.87 | costo "silencioso" de red/discos |
| EC2 Compute (nodo) | $16.51 | ~8 días |
| EKS control plane | $13.54 | ~5.6 días → cluster ~25-jun |
| RDS | $7.90 | ~5 días |
| OpenSearch | $5.37 | ~5.75 días |
| VPC | $2.71 | endpoints / NAT |
| CloudWatch | $2.57 | — |
| ElastiCache | $1.72 | ~4.3 días |
| ALB | $0.54 | **~1 día → Fase F fue 30-jun** |
| KMS · Secrets | $0.18 · $0.14 | — |
| **Bedrock (Sonnet + Cohere)** | **$0.13 + $0.003** | **el LLM es marginal** ✅ |

**Conclusiones:**
1. La estimación por sizing (~$300 run-rate) es correcta — el $74 es bajo solo por ser mes parcial; anualizar los parciales da el run-rate.
2. **Bedrock es marginal** a volumen dev ($0.13 total) — el costo del RAG en dev es infra fija, no el LLM.
3. Los actuals revelaron **CloudWatch** (~$7/mes) y **KMS** (~$1), ya incluidos en §4.1.
4. Julio será el primer mes completo de referencia.

### 4.3 Comparación con prod (post-B8, Multi-AZ)

> Alineado con [`aws-cost-estimate-prod.md`](../planning/aws-cost-estimate-prod.md) **v2.0.0 (post-B8)**: B8 eliminó el node group de Ollama/embeddings (~$497/mes) — los embeddings ahora van por Bedrock a demanda.

| Ítem | dev ~$/mes | prod ~$/mes (Multi-AZ, ~50 usuarios) |
|------|-----------:|-------------------------------------:|
| EKS control plane | $73 | $73 |
| Nodos EKS (app) | $60 | $360 (3× `m7g.xlarge`) |
| RDS Postgres + pgvector | $47 | $375 (`r6g.large` Multi-AZ) |
| OpenSearch | $28 | $310 (×3 Multi-AZ) |
| ElastiCache (Valkey) | $12 | $215 (primary + réplica) |
| NAT + EBS + transfer | ~$45 | ~$174 (2× NAT) |
| ALB | $20 | $35 |
| CloudFront + WAF | — | $60 (edge prod) |
| CloudWatch | $7 | $40 |
| S3 | $2 | $40 (~1 TB) |
| Secrets · KMS · ECR · state | ~$5 | ~$11 |
| **Subtotal infra** | **~$300** | **~$1.700** |
| Bedrock (LLM + embeddings) | ~$10 (uso) | ~$350–700 (routing → Sonnet) |
| **TOTAL / mes** | **~$300** | **~$2.050–2.400** |

Dev es ~1/8 de prod por ser single-AZ, instancias chicas y 1 nodo.

**Palancas de prod** (sin lock-in, desde el día 1): Graviton (ya usado), single-NAT, S3 lifecycle, model-routing Haiku↔Sonnet + prompt caching → ~−20%. Con Savings Plans / RI 1 año (tras validar carga) → otro ~−20% → prod **~$1.600/mes** (ver §8 del doc de prod).

### 4.4 Alertas de costo (AWS Budgets)

Ahora que arranca el primer mes completo, conviene un budget mensual con alertas por email (Budgets es gratis, los primeros 2). Correr en CloudShell (reemplazar el email):

```bash
ACCOUNT_ID=828876761290
EMAIL="TU_EMAIL@dominio.com"   # email de alerta (ops / vos)

aws budgets create-budget \
  --account-id "$ACCOUNT_ID" \
  --budget '{"BudgetName":"mobeats-kb-dev-monthly","BudgetLimit":{"Amount":"400","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST"}' \
  --notifications-with-subscribers '[
    {"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":80,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"'"$EMAIL"'"}]},
    {"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":100,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"'"$EMAIL"'"}]},
    {"Notification":{"NotificationType":"FORECASTED","ComparisonOperator":"GREATER_THAN","Threshold":100,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"'"$EMAIL"'"}]}
  ]'
```

- **Límite $400/mes** (run-rate ~$300 + headroom). Alertas: **80% real** ($320, drift temprano), **100% real**, y **100% proyectado** (forecast). Las alertas de Budgets van por email directo (sin confirmar SNS).
- Ajustar `Amount` por entorno. Para prod, un budget aparte (~$2.500) con los mismos umbrales.

---

## 5. Deuda / notas post-B8

- **Retrieval híbrido OpenSearch (SigV4)** deshabilitado en AWS → corre semantic-only. Re-habilitar BM25 + RRF es deuda.
- **Connector de Google Drive** pendiente (la ingesta en AWS fue por script batch).
- **Rotar el secret master de RDS**.
- **Observabilidad OFF** en dev (imagen del collector migró a GHCR) — reactivar con backend OTLP.
- **Calidad de Haiku en español**: validar con más queries variadas del corpus antes de darlo por definitivo (revertir = cambiar `bedrockFastModelId`).

---

## 6. Referencias

- Estimación de costos de **prod**: [`docs/planning/aws-cost-estimate-prod.md`](../planning/aws-cost-estimate-prod.md)
- Diseño de red B8: [`docs/architecture/b8-network-design.md`](./b8-network-design.md)
- Runbook de deploy: [`docs/setup/b8-deploy-runbook.md`](../setup/b8-deploy-runbook.md)
- Arquitectura general (cloud-agnostic): [`docs/architecture/mobeats-knowledgebase-architecture.md`](./mobeats-knowledgebase-architecture.md)
- ADRs relevantes: ADR-037 (IaC Terraform), ADR-018 (Cognito/Keycloak), ADR-026 (LLMPort), ADR-030 (LangGraph RAG)
