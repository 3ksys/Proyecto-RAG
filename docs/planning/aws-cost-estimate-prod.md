# Cotización AWS — Costo de Consumo Mensual (PROD)

| Campo | Valor |
|-------|-------|
| Versión | 1.1.0 |
| Fecha | 2026-06-04 |
| Entorno | **prod únicamente** (Multi-AZ, SLA 99.9%) |
| Región | `us-east-1` (de `values-aws.yaml`) |
| Tipo de costo | **Consumo recurrente mensual** (NO incluye horas de implementación) |
| Usuarios activos | **~50** |
| Compute IA | **CPU** (embeddings BGE-m3 + Whisper STT — sin GPU) |
| Modelo de precios | **On-Demand** (precios de lista) como baseline; se muestra ahorro con Savings Plans |
| Basado en | `values-aws.yaml`, arquitectura v0.2.0 §6, PRD v1.0.0 §6.3/§8.2 |

> ⚠️ **Naturaleza de la estimación.** AWS es 100% pay-as-you-go: el número final depende del tráfico real, el volumen del corpus y la cantidad de queries. Estos son **precios de lista aproximados de `us-east-1` (junio 2026)**. Para un número firme, validar con el [AWS Pricing Calculator](https://calculator.aws/) con los volúmenes reales. Las líneas marcadas 🎚️ son las que más mueven la aguja.

> 📌 **Sobre los 50 usuarios.** El piso de infraestructura de prod está dimensionado por el **SLA 99.9% + Multi-AZ**, no por el usuario marginal: RDS Multi-AZ, 3 nodos (uno por AZ), OpenSearch en 3 AZ se pagan igual con 50 o 100 usuarios. Con 50 usuarios el auto-scaling **burstea menos** (rara vez sube del piso), pero el piso es el mismo. **Lo que sí escala lineal con los usuarios es el consumo LLM** (por token) — ver §3.

---

## 1. Inventario de servicios cotizados

Derivado de [`values-aws.yaml`](../../charts/mobeats-kb/values-aws.yaml) (servicios managed habilitados) + [arquitectura §6.1](../architecture/mobeats-knowledgebase-architecture.md):

| Capa | Servicio AWS | Reemplaza (local) |
|------|-------------|-------------------|
| Orquestación | EKS (control plane + node groups) | Docker Desktop K8s |
| Base de datos | RDS PostgreSQL + pgvector (Multi-AZ) | CloudNativePG |
| Cache / Cola | ElastiCache (Valkey/Redis) | Valkey in-cluster |
| Búsqueda léxica | AWS OpenSearch Service (Multi-AZ) | OpenSearch in-cluster |
| Object storage | S3 (versionado) | MinIO |
| Identidad | Cognito (OIDC) | Keycloak |
| Edge | CloudFront + WAF + ALB | nginx-ingress |
| Red | NAT Gateway, VPC | — |
| Registro | ECR | registry :5050 |
| Secrets | Secrets Manager (+ External Secrets Operator) | K8s Secrets planos |
| Observabilidad | SigNoz en EKS + CloudWatch | SigNoz in-cluster |
| State IaC | S3 + DynamoDB (lock) | — |
| LLM | Claude API / Bedrock (token-based) | Claude API |

---

## 2. Desglose de costos — Infraestructura (mensual, On-Demand)

### 2.1 Cómputo EKS

| Ítem | Sizing | $/mes (aprox) |
|------|--------|--------------:|
| EKS control plane | 1 cluster ($0.10/hr) | $73 |
| Node group **General** (API, RAG, workers, ingress, system) | 3× `m5.xlarge` (4 vCPU / 16 GB) | $420 |
| Node group **IA/Embeddings** 🎚️ | 2× `c5.2xlarge` (8 vCPU / 16 GB) — Ollama+BGE-m3 + Whisper CPU | $497 |
| EBS (root nodes + ClickHouse de SigNoz) | ~550 GB gp3 | $44 |
| **Subtotal EKS** | | **$1.034** |

> 🎚️ El node group de IA mantiene 2 nodos porque **el embedding de la query está en el camino crítico del RAG** (el retriever vectoriza cada pregunta) → necesita HA aunque haya pocos usuarios. A volumen muy bajo se puede bajar a 1 nodo + autoscaler, asumiendo un gap breve si el nodo cae.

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
| DynamoDB + S3 (Terraform state) | uso mínimo | $2 |
| Data transfer (misc) | egress directo | $30 |
| **Subtotal edge/red** | | **$274** |

> 🎚️ **NAT Gateway** es el costo silencioso clásico: 2 GW por HA + transferencia. Si se acepta single-AZ NAT (menos HA), baja a ~$50/mes.

### 2.4 Total infraestructura

| Modelo de precios | $/mes | $/año |
|-------------------|------:|------:|
| **On-Demand** (lista) | **~$2.250** | ~$27.000 |
| **Savings Plan / RI 1 año** (no upfront, ~32% en compute+RDS+cache+OpenSearch) | **~$1.700** | ~$20.400 |

> El total de infra es **independiente de 50 vs 100 usuarios** — es el piso Multi-AZ para SLA 99.9%.

---

## 3. Consumo LLM (Claude API / Bedrock) — 50 usuarios 🎚️🎚️

> **Esto es el mayor variable de todo el sistema** y NO es infraestructura fija — es por token. Si va por **Bedrock**, entra en la factura de AWS; si es **Claude API directo**, es un proveedor aparte. Los embeddings NO tienen costo de API (BGE-m3 corre local en CPU). **Este es el ítem que SÍ baja a la mitad con 50 usuarios en lugar de 100.**

**Supuestos de volumen** (ajustables — son los que hay que validar con negocio):

| Variable | Supuesto (50 usuarios) |
|----------|------------------------|
| Usuarios activos | ~50 |
| Queries RAG / mes | ~22.000 (50 users × 20/día × 22 días) |
| Tokens por query | ~6.000 input (8–12 chunks de contexto) + ~700 output |
| Generación de docs / mes | ~375 (≈20K input + 4K output c/u) |

**Costo según modelo de generación:**

| Modelo | Precio (in/out por 1M tok) | Queries RAG | Doc gen | **Total LLM/mes** |
|--------|---------------------------:|------------:|--------:|------------------:|
| Claude Haiku 4.5 | $1 / $5 | ~$210 | ~$15 | **~$225** |
| Claude Sonnet 4.6 | $3 / $15 | ~$630 | ~$45 | **~$675** |
| Claude Opus 4.x | $15 / $75 | ~$3.135 | ~$225 | **~$3.360** |

> Recomendación: **Haiku para queries simples + Sonnet para queries complejas** (model routing), más **prompt caching** del system prompt. Eso ubica el LLM en torno a **~$350/mes** a este volumen, manteniendo Faithfulness ≥ 0.85.

---

## 4. Resumen ejecutivo (50 usuarios)

| Escenario | Infra/mes | LLM/mes | **Total/mes** | **Total/año** |
|-----------|----------:|--------:|--------------:|--------------:|
| **Mínimo viable** (On-Demand, Haiku) | $2.250 | $225 | **~$2.500** | ~$30.000 |
| **Recomendado** (Savings Plan, model routing) | $1.700 | $350 | **~$2.050** | ~$24.600 |
| **Alta calidad** (On-Demand, Sonnet) | $2.250 | $675 | **~$2.925** | ~$35.100 |

> **Número de referencia para presentar: ~$2.050–2.925 USD/mes** para prod con 50 usuarios, según modelo LLM y compromiso de precios.

---

## 5. Palancas para optimizar el costo

1. **Savings Plans / Reserved Instances (1–3 años):** −30 a −50% en compute estable (EKS nodes, RDS, ElastiCache, OpenSearch). La palanca #1.
2. **Graviton (ARM) en todo:** ya usamos `r6g`/`m6g` — extender a `m7g`/`c7g` en los nodos EKS baja ~10–20% más.
3. **Scale-to-zero del node group IA fuera de horario:** embeddings/Whisper no corren de noche → Karpenter/Cluster Autoscaler apaga nodos.
4. **Model routing LLM (Haiku ↔ Sonnet) + prompt caching:** el mayor ahorro en la parte variable.
5. **S3 lifecycle policies:** raw docs viejos → S3 IA/Glacier. Versionado con expiración de versiones antiguas.
6. **Single-NAT vs Multi-NAT:** aceptar 1 NAT GW si el RTO de red lo permite → −$50/mes.
7. **Fargate Spot para workers de ingesta:** jobs async tolerantes a interrupción → −70% en ese compute.

---

## 6. Qué NO incluye esta cotización

- ❌ Horas de ingeniería / implementación (Terraform, Helm, setup Cognito, CI/CD) — excluido por scope.
- ❌ Entornos `dev` y `staging` — solo prod.
- ❌ GPU (decisión AD-006 resuelta como CPU).
- ❌ Costos de soporte AWS Business/Enterprise (si se contrata: Business = mayor de $100/mes o % del gasto).
- ❌ Transferencia inter-región o egress masivo no previsto.

---

## 7. Riesgos / supuestos a validar

| # | Supuesto | Si cambia... |
|---|----------|-------------|
| R1 | ~22.000 queries/mes, ~50 usuarios | El LLM escala lineal con queries — es el driver dominante. Cada +50 usuarios ≈ +$225–675/mes de LLM según modelo. |
| R2 | Corpus ~1 TB en S3 | S3 + RDS (vectores) + OpenSearch escalan con el corpus. |
| R3 | BGE-m3 en CPU aguanta el throughput | Si no, hay que sumar nodos IA o pasar a GPU (AD-006). |
| R4 | SigNoz self-hosted en EKS | A alto volumen de trazas, ClickHouse puede requerir nodo dedicado. |
| R5 | Precios de lista us-east-1 jun-2026 | Validar con AWS Pricing Calculator antes de comprometer cifras. |

---

## 8. Comparativa: Opción A (Actual) vs Opción B (Optimizada) — 50 usuarios

Dos configuraciones del **mismo prod**, mismo stack, mismas capacidades. La diferencia es el modelo de compra y la postura de optimización. **Ningún ahorro es gratis** — la columna "Tradeoff" dice qué se resigna.

### 8.1 Desglose línea por línea

| Ítem | **A · Actual** | **B · Optimizada** | Palanca aplicada |
|------|---------------:|-------------------:|------------------|
| EKS control plane | $73 | $73 | — (no optimizable) |
| Nodos **General** | $420 (3× `m5.xlarge`, OD) | $243 (3× `m7g.xlarge` + Savings Plan) | Graviton3 + SP 1 año |
| Nodos **IA/Embeddings** | $497 (2× `c5.2xlarge`, 24/7) | $215 (`c7g` + scale-to-zero + Spot) | Graviton + apagado off-hours |
| EBS | $44 | $40 | lifecycle |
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
| Secrets Manager | $5 | $5 | — |
| DynamoDB + S3 state | $2 | $2 | — |
| Data transfer (misc) | $30 | $25 | — |
| **Subtotal Infra** | **~$2.250** | **~$1.450** | **−36%** |
| Consumo LLM (50 usuarios) | $675 (Sonnet, todo) | $350 (routing Haiku↔Sonnet + prompt caching) | model routing |
| **TOTAL / mes** | **~$2.925** | **~$1.800** | **−38%** |
| **TOTAL / año** | **~$35.100** | **~$21.600** | **−$13.500/año** |

### 8.2 Resumen de la comparativa

| | **A · Actual** | **B · Optimizada** |
|---|:---:|:---:|
| Total mensual | **~$2.925** | **~$1.800** |
| Total anual | **~$35.100** | **~$21.600** |
| Ahorro vs A | — | **~$1.125/mes · ~$13.500/año (−38%)** |
| Modelo de compra | On-Demand puro | Savings Plans / RI 1 año |
| Flexibilidad | Total (escalás/apagás cuando quieras) | Comprometida 1 año |
| HA de red | Multi-AZ NAT | Single-NAT (degradada) |
| Latencia 1ª query del día | Sin cold start | Cold start ~1–2 min (scale-to-zero IA) |
| Mejor para | Validar producto, tráfico incierto, primeros meses | Carga estable y predecible, post-validación |

### 8.3 Tradeoffs de la Opción B (lo que resignás)

1. **Savings Plans / RI = compromiso de 1 año (lock-in).** Si bajás de escala o cambiás de instancia antes, pagás igual el commitment. Es la palanca más fuerte (−32% en compute) pero la menos flexible. **No la actives hasta tener la carga validada** — por eso A es la correcta para arrancar.
2. **Single-NAT (−$50/mes).** Si se cae la AZ donde vive el NAT Gateway, se corta el egress de las subnets privadas de las OTRAS AZ. Resignás HA de red a cambio de plata. Con SLA 99.9% comprometido, esto hay que pensarlo bien.
3. **Scale-to-zero del node group IA.** La primera query o ingesta del día espera ~1–2 min a que Karpenter levante el nodo (cold start). Aceptable si el tráfico es horario; molesto si hay tráfico 24/7.
4. **Fargate Spot en workers de ingesta.** Los jobs async pueden ser interrumpidos por AWS. Es tolerable **solo porque** Arq tiene retry + dead-letter (ADR-008) — sin eso, ni lo intentes.
5. **Model routing LLM.** Haiku para queries simples baja el costo, pero hay que tener un clasificador de complejidad y monitorear que Faithfulness no caiga de 0.85 (PRD §6). Es ingeniería extra, no un switch.

### 8.4 Recomendación

**Empezá con A (On-Demand) y migrá a B cuando tengas 2–3 meses de tráfico real medido.** ¿Y por qué? Porque comprometerte a un Savings Plan de 1 año sobre un sizing que NO validaste es la forma más cara de "ahorrar" — terminás pagando capacidad que no usás. Primero medís, después comprometés. Es así de fácil.

> Migración inteligente: las palancas sin lock-in (Graviton, single-NAT, S3 lifecycle, model routing) las podés aplicar **desde el día uno** — bajan el costo ~20% sin comprometerte a nada. Los Savings Plans / RI (el otro ~20%) los dejás para cuando la carga esté estable.
