# Cotización AWS — Costo de Consumo Mensual (PROD)

| Campo | Valor |
|-------|-------|
| Versión | 2.0.0 |
| Fecha | 2026-07-01 |
| Entorno | **prod únicamente** (Multi-AZ, SLA 99.9%) |
| Región | `us-east-1` |
| Tipo de costo | **Consumo recurrente mensual** (NO incluye horas de implementación) |
| Usuarios activos | **~50** |
| IA | **Amazon Bedrock** — LLM (Haiku 4.5 + Sonnet 4.6) + embeddings (Cohere Embed v3). Sin cómputo IA self-hosted |
| Modelo de precios | **On-Demand** (lista) como baseline; se muestra ahorro con Savings Plans |
| Basado en | Arquitectura **post-B8** (deploy AWS real). Ver [`../architecture/aws-architecture-dev.md`](../architecture/aws-architecture-dev.md) |

> 🔄 **v2.0.0 — actualización post-B8.** El deploy de B8 movió los **embeddings a Amazon Bedrock** (Cohere Embed v3) y **eliminó el node group de IA self-hosted** (Ollama/BGE-m3 + Whisper CPU, ~$497/mes en la v1.1.0). Esta versión refleja la arquitectura realmente desplegada. Los números se validaron contra el gasto **real de dev** (jun-2026, AWS Cost Explorer) escalado a prod Multi-AZ.

> ⚠️ **Naturaleza de la estimación.** AWS es 100% pay-as-you-go: el número final depende del tráfico real, el volumen del corpus y la cantidad de queries. Estos son **precios de lista aproximados de `us-east-1` (jul 2026)**. Para un número firme, validar con el [AWS Pricing Calculator](https://calculator.aws/) con los volúmenes reales. Las líneas marcadas 🎚️ son las que más mueven la aguja.

> 📌 **Sobre los 50 usuarios.** El piso de infraestructura de prod está dimensionado por el **SLA 99.9% + Multi-AZ**, no por el usuario marginal: RDS Multi-AZ, 3 nodos (uno por AZ), OpenSearch en 3 AZ se pagan igual con 50 o 100 usuarios. **Lo que sí escala lineal con los usuarios es el consumo de Bedrock** (LLM + embeddings, por token) — ver §3.

---

## 1. Inventario de servicios cotizados

Derivado de [`values-aws.yaml`](../../charts/mobeats-kb/values-aws.yaml) + la arquitectura post-B8:

| Capa | Servicio AWS | Reemplaza (local) |
|------|-------------|-------------------|
| Orquestación | EKS (control plane + 1 node group `app`) | Docker Desktop K8s |
| Base de datos | RDS PostgreSQL + pgvector (Multi-AZ) | CloudNativePG |
| Cache / Cola | ElastiCache (Valkey/Redis) | Valkey in-cluster |
| Búsqueda léxica | AWS OpenSearch Service (Multi-AZ) | OpenSearch in-cluster |
| Object storage | S3 (versionado) | MinIO |
| Identidad | Cognito (OIDC) | Keycloak |
| Edge | CloudFront + WAF + ALB | nginx-ingress |
| Red | NAT Gateway, VPC | — |
| Registro | ECR | registry :5050 |
| Secrets | Secrets Manager (+ External Secrets Operator) | K8s Secrets planos |
| Observabilidad | CloudWatch (+ SigNoz Cloud opcional) | SigNoz in-cluster |
| State IaC | S3 + DynamoDB (lock) | — |
| **LLM + Embeddings** | **Amazon Bedrock** (Haiku/Sonnet + Cohere, token-based) | Claude API + Ollama/BGE-m3 |

> **Cambio post-B8:** ya NO hay node group de IA ni Ollama/BGE-m3 self-hosted. Tanto la generación (LLM) como los embeddings van por Bedrock a demanda.

---

## 2. Desglose de costos — Infraestructura (mensual, On-Demand)

### 2.1 Cómputo EKS

| Ítem | Sizing | $/mes (aprox) |
|------|--------|--------------:|
| EKS control plane | 1 cluster ($0.10/hr) | $73 |
| Node group **app** (API, RAG, workers, frontend, ingress, system) | 3× `m7g.xlarge` Graviton (4 vCPU / 16 GB), 1/AZ | $360 |
| EBS (root nodes + PVCs) | ~150 GB gp3 | $20 |
| **Subtotal EKS** | | **$453** |

> **Post-B8:** los embeddings van por **Amazon Bedrock** (Cohere) a demanda → se eliminó el node group de IA self-hosted (Ollama/BGE-m3 + Whisper, ~$497/mes). El node group `app` mantiene 3 nodos (1/AZ) por HA del SLA 99.9%. Graviton (`m7g`) es ~20% más barato que `m5` a igual capacidad.

### 2.2 Datos managed

| Ítem | Sizing | $/mes (aprox) |
|------|--------|--------------:|
| RDS PostgreSQL + pgvector 🎚️ | `db.r6g.large` Multi-AZ (2 vCPU / 16 GB) + 100 GB gp3 | $375 |
| ElastiCache (Valkey) | 2× `cache.m6g.large` (primary + réplica, Multi-AZ) | $215 |
| AWS OpenSearch Service | 3× `m6g.large.search` (Multi-AZ) + 300 GB EBS | $310 |
| S3 (raw + generados + versionado) 🎚️ | ~1 TB Standard + requests | $40 |
| **Subtotal datos** | | **$940** |

> 🎚️ RDS escala con el volumen de vectores. Si el corpus crece mucho, `db.r6g.xlarge` Multi-AZ (~$700/mes) da más RAM para los índices HNSW. S3 escala lineal con el tamaño del corpus.

### 2.3 Edge, red y soporte

| Ítem | Sizing | $/mes (aprox) |
|------|--------|--------------:|
| ALB | 1 ALB + LCUs | $35 |
| CloudFront | ~300 GB out + requests | $30 |
| WAF | 1 web ACL + managed rule groups | $30 |
| NAT Gateway 🎚️ | 2× NAT GW (Multi-AZ) + ~600 GB procesados | $100 |
| Cognito | 50 usuarios → free tier | $0 |
| ECR | ~15 GB imágenes | $2 |
| CloudWatch | métricas infra + logs | $40 |
| Secrets Manager | ~7 secrets | $5 |
| KMS | claves de cifrado (RDS/Secrets/EBS/OpenSearch) | $2 |
| DynamoDB + S3 (Terraform state) | uso mínimo | $2 |
| Data transfer (misc) | egress directo | $30 |
| **Subtotal edge/red** | | **$276** |

> 🎚️ **NAT Gateway** es el costo silencioso clásico: 2 GW por HA + transferencia. Si se acepta single-AZ NAT (menos HA), baja a ~$50/mes.

### 2.4 Total infraestructura

| Modelo de precios | $/mes | $/año |
|-------------------|------:|------:|
| **On-Demand** (lista) | **~$1.700** | ~$20.400 |
| **Savings Plan / RI 1 año** (no upfront, ~30% en compute+RDS+cache+OpenSearch) | **~$1.250** | ~$15.000 |

> El total de infra es **independiente de 50 vs 100 usuarios** — es el piso Multi-AZ para SLA 99.9%.

---

## 3. Consumo Bedrock (LLM + embeddings) — 50 usuarios 🎚️🎚️

> **Es la mayor variable del sistema** y NO es infraestructura fija — es por token, dentro de la factura de AWS. Post-B8 **los embeddings también van por Bedrock** (Cohere Embed v3, $0.10/1M) — chico, pero ya no es cero como cuando BGE-m3 corría local. **Esta es la parte que SÍ escala con los usuarios.**

**Model-per-node (B8):** `query_analyzer` + `generator` en **Claude Haiku 4.5**; `validator` en **Claude Sonnet 4.6** (la red de seguridad).

**Supuestos de volumen** (ajustables — validar con negocio):

| Variable | Supuesto (50 usuarios) |
|----------|------------------------|
| Usuarios activos | ~50 |
| Queries RAG / mes | ~22.000 (50 users × 20/día × 22 días) |
| Tokens por query | ~4.000–6.000 input (chunks de contexto) + ~500–700 output |
| Generación de docs / mes | ~375 (≈20K input + 4K output c/u) |
| Embeddings / mes | queries (~1M tok) + re-ingesta del corpus (variable) |

**Costo según modelo de generación (incluye ~$15/mes de embeddings Cohere):**

| Modelo de generación | Precio (in/out por 1M) | Queries RAG | Doc gen | Embeddings | **Total Bedrock/mes** |
|--------|---------------------------:|------------:|--------:|-----------:|------------------:|
| Todo Haiku 4.5 | $1 / $5 | ~$210 | ~$15 | ~$15 | **~$240** |
| **Model routing** (Haiku + Sonnet validator) 🎚️ | mixto | ~$320 | ~$30 | ~$15 | **~$365** |
| Todo Sonnet 4.6 | $3 / $15 | ~$630 | ~$45 | ~$15 | **~$690** |

> Recomendación: **model routing** (ya implementado en B8: Haiku en generator+analyzer, Sonnet en validator) + **prompt caching** del system prompt → **~$365/mes** a este volumen, manteniendo Faithfulness ≥ 0.85.

---

## 4. Resumen ejecutivo (50 usuarios)

| Escenario | Infra/mes | Bedrock/mes | **Total/mes** | **Total/año** |
|-----------|----------:|------------:|--------------:|--------------:|
| **Recomendado** (On-Demand, model routing) | $1.700 | $365 | **~$2.065** | ~$24.800 |
| **Optimizado** (Savings Plan + palancas, routing) | $1.250 | $365 | **~$1.615** | ~$19.400 |
| **Alta calidad** (On-Demand, Sonnet en todo) | $1.700 | $690 | **~$2.390** | ~$28.700 |

> **Número de referencia para presentar: ~$2.050–2.400 USD/mes** (On-Demand) para prod con 50 usuarios, según modelo LLM. Optimizado con Savings Plans + palancas: **~$1.600/mes**.

---

## 5. Palancas para optimizar el costo

1. **Savings Plans / Reserved Instances (1–3 años):** −30 a −50% en compute estable (EKS nodes, RDS, ElastiCache, OpenSearch). La palanca #1.
2. **Graviton (ARM) en todo:** ya usamos `m7g`/`r6g`/`m6g` — el stack ya está en Graviton (~10–20% vs Intel/AMD).
3. **Scale-down del node group `app` fuera de horario (dev/staging):** Karpenter/Cluster Autoscaler apaga nodos cuando no hay tráfico. En prod 24/7 no aplica, pero sí en entornos no productivos.
4. **Model routing Bedrock (Haiku ↔ Sonnet) + prompt caching:** ya implementado en B8 — el mayor ahorro en la parte variable.
5. **S3 lifecycle policies:** raw docs viejos → S3 IA/Glacier. Versionado con expiración de versiones antiguas.
6. **Single-NAT vs Multi-NAT:** aceptar 1 NAT GW si el RTO de red lo permite → −$50/mes.
7. **Fargate Spot para workers de ingesta:** jobs async tolerantes a interrupción (Arq tiene retry + dead-letter, ADR-008) → −70% en ese compute.

---

## 6. Qué NO incluye esta cotización

- ❌ Horas de ingeniería / implementación (Terraform, Helm, setup Cognito, CI/CD) — excluido por scope.
- ❌ Entornos `dev` y `staging` — solo prod. (Dev real ≈ **~$300/mes**, ver [`../architecture/aws-architecture-dev.md`](../architecture/aws-architecture-dev.md).)
- ❌ Costos de soporte AWS Business/Enterprise (si se contrata: Business = mayor de $100/mes o % del gasto).
- ❌ Transferencia inter-región o egress masivo no previsto.
- ❌ SigNoz Cloud u otro APM externo (si se usa en vez de CloudWatch).

---

## 7. Riesgos / supuestos a validar

| # | Supuesto | Si cambia... |
|---|----------|-------------|
| R1 | ~22.000 queries/mes, ~50 usuarios | Bedrock escala lineal con queries — es el driver dominante. Cada +50 usuarios ≈ +$240–690/mes según modelo. |
| R2 | Corpus ~1 TB en S3 | S3 + RDS (vectores) + OpenSearch escalan con el corpus. |
| R3 | Volumen de embeddings por Bedrock | Cohere en Bedrock es por token; a alto volumen de ingesta el costo sube (aunque es barato, $0.10/1M). Ya no depende de cómputo CPU self-hosted. |
| R4 | Observabilidad por CloudWatch (o SigNoz Cloud) | Si se self-hostea SigNoz en EKS, sumar ClickHouse (nodo dedicado + EBS). |
| R5 | Precios de lista us-east-1 jul-2026 | Validar con AWS Pricing Calculator antes de comprometer cifras. |
| R6 | Calidad de Haiku en español (model routing) | Si Haiku no alcanza en el generator, subir a Sonnet sube el costo LLM (ver §3). |

---

## 8. Comparativa: Opción A (Actual) vs Opción B (Optimizada) — 50 usuarios

Dos configuraciones del **mismo prod post-B8**, mismo stack, mismas capacidades. La diferencia es el modelo de compra y la postura de optimización. **Ningún ahorro es gratis** — la columna "Palanca" dice qué se aplica.

### 8.1 Desglose línea por línea

| Ítem | **A · Actual** | **B · Optimizada** | Palanca aplicada |
|------|---------------:|-------------------:|------------------|
| EKS control plane | $73 | $73 | — (no optimizable) |
| Nodos **app** | $360 (3× `m7g.xlarge`, OD) | $243 (3× `m7g.xlarge` + Savings Plan) | SP 1 año |
| EBS | $20 | $18 | lifecycle |
| RDS Postgres + pgvector | $375 (Multi-AZ, OD) | $256 (Multi-AZ + RI 1 año) | Reserved Instance |
| ElastiCache (Valkey) | $215 (OD) | $142 (RI 1 año) | Reserved Instance |
| AWS OpenSearch | $310 (OD) | $226 (RI 1 año) | Reserved Instance |
| S3 | $40 | $30 | lifecycle → IA/Glacier |
| CloudFront | $30 | $30 | — |
| WAF | $30 | $30 | — (NO se recorta seguridad) |
| ALB | $35 | $35 | — |
| NAT Gateway | $100 (2× GW, Multi-AZ) | $50 (1× GW) | single-NAT |
| ECR | $2 | $2 | — |
| CloudWatch | $40 | $30 | retención de logs ajustada |
| Secrets Manager + KMS | $7 | $7 | — |
| DynamoDB + S3 state | $2 | $2 | — |
| Data transfer (misc) | $30 | $25 | — |
| **Subtotal Infra** | **~$1.700** | **~$1.230** | **−28%** |
| Consumo Bedrock (50 usuarios) | $690 (Sonnet en todo) | $365 (routing Haiku↔Sonnet + prompt caching + embeddings) | model routing |
| **TOTAL / mes** | **~$2.390** | **~$1.600** | **−33%** |
| **TOTAL / año** | **~$28.700** | **~$19.200** | **−$9.500/año** |

### 8.2 Resumen de la comparativa

| | **A · Actual** | **B · Optimizada** |
|---|:---:|:---:|
| Total mensual | **~$2.390** | **~$1.600** |
| Total anual | **~$28.700** | **~$19.200** |
| Ahorro vs A | — | **~$790/mes · ~$9.500/año (−33%)** |
| Modelo de compra | On-Demand puro | Savings Plans / RI 1 año |
| Flexibilidad | Total (escalás/apagás cuando quieras) | Comprometida 1 año |
| HA de red | Multi-AZ NAT | Single-NAT (degradada) |
| Mejor para | Validar producto, tráfico incierto, primeros meses | Carga estable y predecible, post-validación |

### 8.3 Tradeoffs de la Opción B (lo que resignás)

1. **Savings Plans / RI = compromiso de 1 año (lock-in).** Si bajás de escala o cambiás de instancia antes, pagás igual el commitment. Es la palanca más fuerte pero la menos flexible. **No la actives hasta tener la carga validada** — por eso A es la correcta para arrancar.
2. **Single-NAT (−$50/mes).** Si se cae la AZ del NAT Gateway, se corta el egress de las subnets privadas de las OTRAS AZ. Resignás HA de red a cambio de plata. Con SLA 99.9% comprometido, pensarlo bien.
3. **Model routing LLM.** Haiku en generator+analyzer (ya en B8) baja el costo, pero hay que monitorear que la calidad en español + Faithfulness no caiga de 0.85 (PRD §6). Si Haiku no alcanza, subir el generator a Sonnet sube el costo variable.
4. **Fargate Spot en workers de ingesta.** Los jobs async pueden ser interrumpidos por AWS. Es tolerable **solo porque** Arq tiene retry + dead-letter (ADR-008).

### 8.4 Recomendación

**Empezá con A (On-Demand) y migrá a B cuando tengas 2–3 meses de tráfico real medido.** Comprometerte a un Savings Plan de 1 año sobre un sizing que NO validaste es la forma más cara de "ahorrar". Primero medís, después comprometés.

> Migración inteligente: las palancas sin lock-in (Graviton — ya aplicada —, single-NAT, S3 lifecycle, model routing — ya aplicado en B8) bajan el costo **desde el día uno**. Los Savings Plans / RI (el otro ~20%) se dejan para cuando la carga esté estable.
