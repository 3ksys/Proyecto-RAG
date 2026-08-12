# Proposal — Bloque 8: Deploy AWS (slice de embeddings por Bedrock)

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-8-deploy-aws` |
| Estado | Draft (proposal) — documentación RETROACTIVA (código ya implementado, commiteado y verificado) |
| Fase del roadmap | Bloque 8 de 9 (B0–B8) — "Deploy AWS / prod" |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-25 |
| Branch | `8_DeployAWS` |
| Depende de | **B4** (`EmbeddingPort`, VO `Embedding` no fuerza dim, `OllamaEmbeddingAdapter`, índice `pgvector(1024)` + HNSW, `get_embedding_adapter`/`_worker_startup` como composition roots) y **B5** (retrieval híbrido que consume los vectores 1024) |
| Habilita | El **flujo RAG en AWS** sin Ollama self-hosted: embeddings on-demand por Bedrock → ingesta + query del corpus productivo corriendo sobre EKS |

---

## Why

B8 es **"Deploy AWS / prod"** — el bloque más grande del roadmap (`docs/planning/implementation-roadmap-v0.1.0.md`): llevar la plataforma a AWS punta a punta (imágenes en ECR, add-ons del cluster, secrets, Helm sobre EKS, DNS). **Este change documenta UN SLICE de B8: la estrategia de embeddings en AWS.** El deploy de la app en sí (fases B–F del bloque: imágenes ECR, add-ons, secrets, Helm, DNS) está **EN PROGRESO y se trackea aparte** — NO se documenta como hecho acá (ver §Out of Scope).

**El problema concreto que este slice resuelve:** B4 dejó el embedding resuelto con **Ollama + BGE-m3 self-hosted** (PRD §3 stack). En local/dev eso es ideal — gratis, sin red externa, corre in-cluster sobre Docker Desktop. **En AWS NO:** Ollama self-hosted exige un **node group dedicado prendido 24/7** (`m6i.large`, ~$70–80/mes) para un workload **esporádico y bursty** — la ingesta llega en lotes y cada query embebe un solo texto corto. Un servidor de inferencia CPU prendido todo el día para uso intermitente es **desperdicio puro** de recursos.

La realidad de B8 reveló que la afirmación de B4 — *"el swap de embeddings local↔AWS sería por values (Helm), confinando el cliente HTTP a `OllamaEmbeddingAdapter`"* (`bloque-4-embeddings/proposal.md:111`) — **no aplica** para Bedrock. Cohere en Bedrock no es un Ollama con otra URL: es otro **transporte** (boto3 `invoke_model`, no HTTP `/api/embed`), otro **contrato de request/response**, otra **auth** (AWS credential chain, no key). Eso es **un segundo adaptador del `EmbeddingPort`**, no un swap de values. Y acá está la enseñanza: **el patrón de ports/adapters hace que esto sea BARATO y CORRECTO** — el `EmbeddingPort` ya existía desde B4, así que "agregar un adapter AWS-native" es exactamente lo que la arquitectura hexagonal te regala. El cliente AWS (`boto3`) queda **confinado al adaptador**, igual que `httpx` quedó confinado a Ollama (PRD §1.1: protocolos estándar / SDKs detrás de puertos).

A diferencia de B4 (código + Helm + migración), **este slice es CÓDIGO de aplicación puro + una vuelta de tuerca de infra (eliminación del node group Ollama)** — y se desarrolló con **Strict TDD real** (615 unit tests verdes; ver sección dedicada). No toca el índice `pgvector(1024)` ni el dominio.

---

## What Changes

Este slice agrega el camino **`EMBEDDING_PROVIDER=bedrock`** sin romper nada de B4/B5: el default sigue siendo `ollama` (local/dev 100% backward-compatible).

### 1. `BedrockEmbeddingAdapter` — segundo adaptador del `EmbeddingPort`
Nuevo `infrastructure/adapters/embedding/bedrock_embedding_adapter.py` — **sibling AWS-native de `OllamaEmbeddingAdapter`**, mismo contrato (`embed`/`embed_batch` → `Embedding`), misma jerarquía de excepciones, mismo guard de **1024 dims** (D1 de B4). Solo cambia el transporte:
- **Cohere Embed Multilingual v3** en Amazon Bedrock vía `boto3` `bedrock-runtime` `invoke_model` (request crudo). **NO** se usa `AsyncAnthropicBedrock` — eso es Claude-specific; Cohere necesita `invoke_model` crudo.
- `boto3` es **síncrono** → el `invoke_model` se envuelve en **`asyncio.to_thread`** para no bloquear el event loop.
- Cliente boto3 **inyectable** (para tests) + **lazy** (no toca AWS hasta el primer invoke; construir el adaptador es I/O-free).
- Request body Cohere: `{"texts":[...], "input_type": "search_query"|"search_document", "truncate":"END"}`; response `{"embeddings":[[...1024 floats...]]}`.
- **`input_type` por heurística del método:** `embed()` (la pregunta del usuario) → `"search_query"`; `embed_batch()` (chunks del corpus) → `"search_document"`. Cohere mejora el retrieval distinguiéndolos; como el `EmbeddingPort` NO pasa `input_type`, se **infiere del método** (no se cambia la firma del puerto).
- **Validación defensiva:** key `embeddings` presente, `len(embeddings) == len(texts)`, cada vector `dim == 1024` (= bge-m3 → **NO toca el índice `pgvector(1024)`**). Errores → `EmbeddingResponseError` / `EmbeddingDimensionError`.
- **Errores botocore mapeados a la jerarquía del dominio** (botocore NO se filtra al dominio): `ClientError → EmbeddingAdapterError`; `ConnectTimeout/ReadTimeout → EmbeddingTimeoutError`; `EndpointConnectionError → EmbeddingConnectionError`; `BotoCoreError → EmbeddingConnectionError`.
- **Auth por la AWS credential chain** (IRSA en EKS / instance profile / `AWS_PROFILE` local) — **NO API key**. El IAM del backend ya tiene `bedrock:InvokeModel`.
- `batch_size` clamp a **96** (máximo de textos/request de Cohere); `embed_batch` parte en sub-lotes preservando el orden.

### 2. Switch `EMBEDDING_PROVIDER` en los DOS composition roots
El `EmbeddingPort` se inyecta desde **dos lugares** (query y ingesta) — ambos branchean por provider:
- **`get_embedding_adapter()`** (`api/dependencies/__init__.py`, query path): branch `bedrock` → `BedrockEmbeddingAdapter(region=settings.bedrock_region, model=settings.bedrock_embedding_model)`.
- **`_worker_startup`** (`infrastructure/adapters/queue/worker_settings.py`, ingesta): branch `bedrock` con **import LAZY** del adaptador — el path local/Ollama **nunca carga boto3**.
- **Settings nuevas** (`api/settings.py`): `embedding_provider` (default `"ollama"`), `bedrock_embedding_model` (default `"cohere.embed-multilingual-v3"`). `bedrock_region` **ya existía** (compartida con el adaptador LLM de Bedrock).

### 3. Guardrail AST de boto3 ampliado
El guardrail `test_boto_not_imported_outside_adapter` (`tests/unit/test_s3_adapter.py`) que confina `boto3`/`aioboto3`/`botocore` a los adaptadores AWS-facing se amplía: `allowed_dirs` ahora incluye **`infrastructure/adapters/embedding/`** (antes solo `storage/` y `search/`). El SDK AWS sigue **prohibido** en dominio/application/ports/adaptadores no-AWS (frontera hexagonal, PRD §1.1).

### 4. Infra: node group Ollama del EKS eliminado
Con embeddings por Bedrock no se necesita Ollama self-hosted en AWS, así que el node group `ollama` se **elimina** de `eks_managed_node_groups` (+ sus variables `ollama_*`) en `infra/terraform/modules/eks/`. El intento previo de scaled-to-zero (`min=desired=0`, `d2011a1`) NO apagaba el nodo: el módulo eks ignora `desired_size` (`ignore_changes`, lo gestiona el autoscaler), así que el ASG quedaba `min=0` pero `desired=1`. **Reversible vía git** (el bloque queda en el historial).

### 5. Operativo: Bedrock model access habilitado en `us-east-1`
`cohere.embed-multilingual-v3` + `anthropic.claude-sonnet-4-6` habilitados en la consola de Bedrock (ambos `agreementAvailability = AVAILABLE`).

### Entregable
En AWS, ingestar y consultar el corpus dispara los embeddings por **Cohere en Bedrock a demanda** (centavos/mes, sin node group prendido 24/7), produciendo vectores **1024-dim** que entran al **mismo índice `pgvector(1024)`** sin re-indexar. Local/dev sigue **idéntico** con Ollama bge-m3 (default `EMBEDDING_PROVIDER=ollama`). El gate de B4/B5 sigue verde.

---

## Out of Scope

Para acotar este slice a **la estrategia de embeddings de B8** y mantenerlo verificable, **NO** entra (se trackea aparte — el deploy AWS en sí está EN PROGRESO):

- **Deploy de la app en AWS (fases B–F de B8)** → **EN PROGRESO, NO documentado como hecho acá.** Imágenes en **ECR**, **add-ons** del cluster (EBS CSI, load balancer controller, external-dns, etc.), **secrets** (Secrets Manager / External Secrets), **Helm** desplegando el umbrella chart sobre **EKS**, **DNS** (Route 53 / ingress). Este change documenta el slice de embeddings, NO ese deploy.
- **Migración de embeddings existentes / backfill** → no aplica: el corpus en AWS se **ingesta fresco**. Ambos providers producen 1024 dims → mismo índice, sin re-embedding.
- **Cambiar el `EmbeddingPort` para pasar `input_type`** → fuera de scope: el `input_type` (`search_query`/`search_document`) se **infiere del método** (`embed` vs `embed_batch`) dentro del adaptador, sin tocar la firma del puerto ni los demás adaptadores.
- **OpenSearch en AWS (SigV4) y el adaptador LLM Bedrock** → ya existían antes de este slice (este change NO los crea); solo el `BedrockEmbeddingAdapter` es nuevo.
- **RDS / CloudNativePG, OIDC Cognito, observabilidad SigNoz en AWS** → parte del deploy general de B8 (EN PROGRESO), no de este slice.

---

## Módulos y servicios afectados

| Artefacto | Acción |
|-----------|--------|
| `apps/backend/src/mobeats_kb/infrastructure/adapters/embedding/bedrock_embedding_adapter.py` (nuevo) | `BedrockEmbeddingAdapter` (EmbeddingPort, Cohere v3 vía boto3 `invoke_model` en `asyncio.to_thread`, guard 1024, mapeo de errores botocore) |
| `apps/backend/src/mobeats_kb/api/dependencies/__init__.py` | `get_embedding_adapter()`: branch `EMBEDDING_PROVIDER=bedrock` → `BedrockEmbeddingAdapter` (query path) |
| `apps/backend/src/mobeats_kb/infrastructure/adapters/queue/worker_settings.py` | `_worker_startup`: branch `bedrock` con import LAZY del adaptador (ingesta; el path Ollama no carga boto3) |
| `apps/backend/src/mobeats_kb/api/settings.py` | Nuevas keys `embedding_provider` (default `"ollama"`), `bedrock_embedding_model` (default `"cohere.embed-multilingual-v3"`); `bedrock_region` ya existía |
| `apps/backend/tests/unit/test_bedrock_embedding_adapter.py` (nuevo) | 12 tests: `TestContract`, `TestEmbed`, `TestEmbedBatch`, `TestValidation`, `TestErrorMapping` (boto3 mockeado con client inyectado + `_FakeBody.read()`; NO toca AWS) |
| `apps/backend/tests/unit/test_embedding_provider_switch.py` (nuevo) | 5 tests: `TestEmbeddingSettings` (defaults + override por env), `TestGetEmbeddingAdapterSwitch` (ollama default, bedrock) |
| `apps/backend/tests/unit/observability/test_bootstrap_invocation.py` | + `test_worker_startup_uses_bedrock_embedding_when_provider_bedrock` |
| `apps/backend/tests/unit/test_s3_adapter.py` | Guardrail AST `test_boto_not_imported_outside_adapter`: `allowed_dirs` += `infrastructure/adapters/embedding/` |
| `infra/terraform/modules/eks/{main,variables}.tf` | node group `ollama` eliminado de `eks_managed_node_groups` + vars `ollama_*` quitadas |
| (operativo, AWS console) | Bedrock model access en `us-east-1`: `cohere.embed-multilingual-v3` + `anthropic.claude-sonnet-4-6` (ambos AVAILABLE) |

---

## Trazabilidad al PRD

- **Stack** (PRD §3): *Embeddings → BGE-m3 vía Ollama*. Este slice **NO contradice** el stack — lo mantiene como **default** (local/dev) y agrega Bedrock como **provider AWS** alternativo, detrás del mismo `EmbeddingPort`. La distinción multilingüe (ES+EN) que el PRD pide la cumple Cohere Embed Multilingual v3 (fuerte en español sobre BRDs).
- **Protocolos estándar, NO vendor SDKs** (PRD §1.1): Bedrock **CUMPLE** — `boto3` queda **confinado al adaptador** (frontera hexagonal verificada por el guardrail AST de boto3); el dominio/application/ports nunca lo importan. El `EmbeddingPort` aísla al core de saber si es Ollama o Bedrock.
- **Retrieval híbrido** (PRD §retrieval) y **multi-tenancy** (PRD §seguridad): intactos. Cohere produce **1024 dims** = bge-m3 → mismo índice `pgvector(1024)`, misma RLS por `org_id`, sin re-indexar; B5 sigue combinando cosine + BM25 + RRF sin enterarse del cambio de provider.
- **Roadmap** (`docs/planning/implementation-roadmap-v0.1.0.md`): B8 = "AWS / prod". Este slice materializa la **estrategia de embeddings** de ese bloque; el deploy de la app (ECR/add-ons/secrets/Helm/DNS) es el resto de B8 (EN PROGRESO).

---

## Plan de rollback

Este slice es **código de aplicación + una vuelta de infra reversible**, sin migración de datos:

- **Provider switch:** `EMBEDDING_PROVIDER=ollama` (el **default**) revierte al comportamiento de B4 al instante, sin tocar código. Local/dev no se entera porque nunca dejó de ser `ollama`.
- **Código (`BedrockEmbeddingAdapter` + branches):** `git revert` de los commits del branch `8_DeployAWS` (`159fc8b`, `552505b`, `d2011a1`, `e480e63`). Como el branch `bedrock` es aditivo y el default es `ollama`, revertir no rompe el path local.
- **Infra (node group Ollama eliminado):** **reversible vía git** — el bloque del node group queda en el historial; volver a Ollama self-hosted = revertir el commit `e962b42` + `apply`.
- **Sin migración de datos / sin re-indexar:** ambos providers son 1024-dim sobre el mismo índice `pgvector(1024)`. El corpus en AWS se ingesta fresco; no hay backfill que deshacer.
- **Bedrock model access:** habilitar acceso a un modelo es no destructivo y reversible desde la consola; no afecta a otros entornos.

---

## Strict TDD en este slice (CÓDIGO de aplicación)

Igual que B2/B3/B4, este slice es **código de aplicación Python** → **Strict TDD ACTIVO** (RED → GREEN → REFACTOR). Verificado: **615 unit tests verdes**.

1. **Unit tests del adaptador** (`test_bedrock_embedding_adapter.py`, 12): boto3 **mockeado** (client inyectado + `_FakeBody` con `.read()`) — **NO toca AWS**. Cubren: contrato `EmbeddingPort` (`TestContract`), `embed`/`search_query` y `embed_batch`/`search_document` con sub-lotes y orden (`TestEmbed`/`TestEmbedBatch`), validación defensiva 1024-dim + shape (`TestValidation`), y el mapeo botocore → jerarquía del dominio (`TestErrorMapping`).
2. **Unit tests del switch** (`test_embedding_provider_switch.py`, 5 + 1 en `test_bootstrap_invocation.py`): defaults y override por env de las settings, `get_embedding_adapter()` retornando Ollama por default y Bedrock con `EMBEDDING_PROVIDER=bedrock`, y `_worker_startup` usando Bedrock en la ingesta.
3. **Guardrail hexagonal:** el guardrail AST de boto3 (`test_s3_adapter.py`) confina el SDK AWS a los adaptadores AWS-facing — al agregar `embedding/` a `allowed_dirs` se mantiene la frontera (`boto3` confinado, dominio puro).

---

## Riesgos

| # | Riesgo | Severidad | Mitigación |
|---|--------|-----------|------------|
| R1 | **`boto3` síncrono bloquea el event loop** del backend async (FastAPI/Arq) → starvation bajo carga | **Alta** | `invoke_model` corre en `asyncio.to_thread` (worker thread); el event loop nunca se bloquea; cubierto por los tests del adaptador |
| R2 | **Dimensión equivocada** de Cohere → INSERT en `pgvector(1024)` falla / corrompe el retrieval | **Alta** | Cohere Embed Multilingual v3 = 1024 dims (= bge-m3); guard defensivo `dim == 1024` en el adaptador → `EmbeddingDimensionError`; mismo índice sin re-indexar |
| R3 | **`boto3` se filtra fuera del adaptador** (importado en dominio/application/ports) → rompe hexagonal | **Alta** | Guardrail AST `test_boto_not_imported_outside_adapter` con `allowed_dirs` explícito; import LAZY en `_worker_startup` para que el path Ollama nunca cargue boto3 |
| R4 | **Error botocore se filtra al dominio** (`ClientError`/`BotoCoreError` cruzando la frontera) | Media | Mapeo completo a la jerarquía `EmbeddingAdapterError` (`ClientError`/`ConnectTimeout`/`ReadTimeout`/`EndpointConnectionError`/`BotoCoreError`); el core solo ve excepciones del dominio |
| R5 | **`input_type` mal inferido** (query embebida como `search_document` o viceversa) → retrieval degradado en Cohere | Media | Heurística por método: `embed()`→`search_query`, `embed_batch()`→`search_document`; tests `TestEmbed`/`TestEmbedBatch` verifican el `input_type` enviado |
| R6 | **`batch_size` > 96** (cap de Cohere) → `invoke_model` rechaza el request | Media | Clamp a 96 en el constructor; `embed_batch` parte en sub-lotes ≤96 preservando el orden |
| R7 | **Auth AWS mal configurada** (IRSA sin `bedrock:InvokeModel`, región sin model access) → `AccessDenied`/`ValidationException` | Media | IAM del backend ya tiene `bedrock:InvokeModel`; model access habilitado en `us-east-1` (AVAILABLE); errores mapeados a `EmbeddingAdapterError` con mensaje claro |
| R8 | **Regresión en local/dev** (el cambio rompe Ollama) | Media | Default `EMBEDDING_PROVIDER=ollama` → path local idéntico a B4; el branch Bedrock es aditivo; 615 tests verdes |
| R9 | **Scaled-to-zero NO apaga el nodo** (el módulo eks ignora `desired_size`) | Detectado en `plan:dev` | Resuelto: se **ELIMINA** el node group (commit `e962b42`) en vez de scaled-to-zero; el `apply` destruye el `m6i.large`; reversible vía git |

---

## Decisiones cerradas

| ID | Decisión | Resolución | Evidencia / razón |
|----|----------|-----------|-------------------|
| **D1** | **SUPERSEDE a B4: swap-por-values → segundo adapter + switch en código** | B4 (`bloque-4-embeddings/proposal.md:81` y `:111`) declaró: (a) "Deploy AWS / Terraform → B8" fuera de scope; (b) el swap de embeddings local↔AWS sería **por values (Helm)**, confinando el cliente HTTP a `OllamaEmbeddingAdapter` (regla de oro: swap solo por values, zero code). **La realidad de B8 NO es swap-por-values:** agrega un **SEGUNDO adaptador del `EmbeddingPort`** (Bedrock, boto3 `invoke_model`) + un **switch por provider EN CÓDIGO** (`get_embedding_adapter` + `_worker_startup`). Es scope de código adicional. Este change **SUPERSEDE explícitamente** esa afirmación de B4. | Cohere en Bedrock no es Ollama con otra URL: otro transporte (boto3, no HTTP), otro contrato, otra auth (credential chain, no key) → un swap de values no alcanza. Justificación: Ollama bge-m3 self-hosted en AWS = node group `m6i.large` 24/7 (~$70–80/mes) desperdiciado para un workload bursty; **el patrón ports/adapters hace que "agregar un adapter" sea barato y correcto** (el `EmbeddingPort` ya existía desde B4). |
| **D2** | Modelo de embeddings en AWS | **Cohere Embed Multilingual v3** en Amazon Bedrock | Mejor en español sobre BRDs; **1024 dims = bge-m3** → mismo índice `pgvector(1024)`, sin re-indexar; pay-per-use (centavos/mes) vs node group 24/7 |
| **D3** | Transporte | **boto3 `bedrock-runtime` `invoke_model` crudo** en `asyncio.to_thread` | Cohere necesita `invoke_model` crudo; **NO** `AsyncAnthropicBedrock` (Claude-specific); boto3 es síncrono → `to_thread` para no bloquear el event loop |
| **D4** | Default del provider | **`embedding_provider = "ollama"`** | 100% backward-compatible: local/dev sigue con Ollama bge-m3 (gratis). El cambio aplica SOLO a AWS (`EMBEDDING_PROVIDER=bedrock`) |
| **D5** | `input_type` de Cohere | **Inferido del método** (`embed`→`search_query`, `embed_batch`→`search_document`) | Cohere mejora el retrieval distinguiéndolos; el `EmbeddingPort` no pasa `input_type` → se infiere sin tocar la firma del puerto |
| **D6** | Confinamiento de boto3 | **`boto3` solo en `infrastructure/adapters/embedding/`** + import LAZY en el worker | PRD §1.1 (SDKs detrás de puertos); guardrail AST extendido; el path Ollama nunca carga boto3 |
| **D7** | Auth a Bedrock | **AWS credential chain** (IRSA en EKS / instance profile / `AWS_PROFILE`) — sin API key | El IAM del backend ya tiene `bedrock:InvokeModel`; mismo patrón que el adaptador LLM Bedrock |
| **D8** | Ollama en AWS | **Node group ELIMINADO** (el scaled-to-zero no apagaba: el módulo eks ignora `desired_size`) | Embeddings por Bedrock → no se necesita Ollama self-hosted; el `apply` destruye el nodo; reversible vía git (`e962b42` corrige `d2011a1`) |

---

## Próximo paso

`/sdd-spec` y `/sdd-design` para `bloque-8-deploy-aws` (slice de embeddings). **Capabilities (specs delta) propuestas**:
- `bedrock-embedding-adapter` (BedrockEmbeddingAdapter: contrato `EmbeddingPort`, Cohere v3 vía `invoke_model`, guard 1024, mapeo de errores botocore, `input_type` por método)
- `embedding-provider-switch` (switch `EMBEDDING_PROVIDER` en `get_embedding_adapter` + `_worker_startup`, settings, guardrail boto3)
- `ollama-node-group-removed` (node group Ollama del EKS eliminado, reversible vía git)

- **Spec**: requisitos Given/When/Then (RFC 2119) — `EMBEDDING_PROVIDER=bedrock` → `BedrockEmbeddingAdapter`; `embed`/`embed_batch` → `Embedding` 1024-dim por Cohere; `input_type` correcto por método; errores botocore mapeados a la jerarquía del dominio; `EMBEDDING_PROVIDER=ollama` (default) → pipeline B4 idéntico (regresión); boto3 confinado al adaptador.
- **Design**: ADRs de D1–D8, con el **supersede a B4** (citar `bloque-4-embeddings/proposal.md:81,111`) como el ADR central; la estructura del adaptador (boto3 lazy/inyectable, `asyncio.to_thread`, sub-lotes ≤96); el mapeo botocore → `EmbeddingAdapterError`; el switch en los dos composition roots (import lazy en el worker); el guardrail AST; la eliminación del node group Ollama.
- Luego `/sdd-tasks` para el checklist (todas marcadas HECHAS — documentación retroactiva).
