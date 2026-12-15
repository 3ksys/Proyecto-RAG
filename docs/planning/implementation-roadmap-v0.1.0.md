# Roadmap de Implementación — Mobeats Knowledge Platform

> **Documento histórico** (plan de la v0.1.0). Backlog vigente: [`pendientes.md`](pendientes.md).

| Campo | Valor |
|-------|-------|
| Versión | 0.1.0 |
| Fecha | 1 de junio de 2026 |
| Estado | Draft — pendiente confirmación de decisiones-gate |
| Basado en | PRD v1.0.0, arquitectura v0.1.0 |
| Supersede | Plan local docker-compose (engram `ai-knowledgebase/local-implementation-order`) |

> Este documento es el **plan maestro de ejecución**: define la arquitectura objetivo (cloud-agnostic sobre Kubernetes), el desglose de bloques de trabajo, las tareas dentro de cada bloque, las dependencias entre ellos, y las decisiones que actúan como compuertas (gates).
>
> Cada **bloque** se convierte en un **change SDD** independiente (`/sdd-new`). Este roadmap vive por encima del nivel de cada change.

---

## 1. Principio Arquitectónico Rector

**Kubernetes-native, cloud-agnostic, AWS-first.**

El sistema corre sobre Kubernetes en todos los entornos. La portabilidad entre nubes se logra hablando **protocolos estándar** en lugar de SDKs propietarios. AWS es el **primer target de deploy**, no un acoplamiento.

### 1.1 Reglas no negociables

1. **Protocolos estándar, no vendor SDKs.** Toda dependencia externa se consume por su protocolo abierto (OIDC, Postgres wire, Redis protocol, S3 API, OpenSearch API).
2. **Kubernetes en todos lados.** Local (Docker Desktop K8s / kind), cloud (EKS hoy; portable a GKE/AKS/on-prem).
3. **Helm empaqueta todo.** Un chart umbrella + `values-{env}.yaml` por entorno. La única diferencia local↔AWS es el archivo de values.
4. **Hexagonal en el código.** Puertos y adaptadores: `StoragePort`, `AuthPort`, `LLMPort`, `QueuePort`, `SearchPort`. El dominio nunca importa un SDK de nube.
5. **Infra como código.** Terraform para provisioning de nube (modular, por proveedor); Helm para workloads. Local no necesita Terraform.

### 1.2 Equivalencias por entorno

| Capacidad | Protocolo | Local (in-cluster) | AWS (managed, vía values-aws) |
|-----------|-----------|--------------------|-----------------------------|
| Orquestación | Kubernetes API | Docker Desktop K8s / kind | EKS |
| Identidad | OIDC / OAuth2 | Keycloak (Helm) | Cognito (también OIDC) |
| Base de datos | Postgres wire | Postgres+pgvector (StatefulSet) | RDS Postgres + pgvector |
| Cache / Cola | Redis protocol | Redis (Helm) | ElastiCache |
| Búsqueda léxica | OpenSearch API | OpenSearch (Helm) | AWS OpenSearch Service |
| Object storage | S3 API | MinIO (Helm) | AWS S3 |
| LLM | abstracción `LLMPort` | Claude API | Claude API o Bedrock |
| Embeddings | HTTP (Ollama API) | Ollama + BGE-m3 (Helm) | Ollama en node group (o servicio gestionado) |
| Ingress | K8s Ingress | nginx-ingress | nginx-ingress sobre ALB |
| Observabilidad | OTLP (OpenTelemetry) | SigNoz (Helm) | SigNoz / managed APM |
| Secrets | K8s Secrets | secrets planos (dev) | External Secrets Operator → AWS Secrets Manager |

> Regla de oro: **si el código importa `boto3` o `@aws-sdk/*` fuera de un adaptador, está mal.** El acoplamiento vive en un solo lugar, detrás de un puerto.

---

## 2. Decisiones-Gate (compuertas)

Estas decisiones **bloquean** bloques concretos. Deben resolverse antes (o al inicio) del bloque que dependen. Las marcadas 🔴 bloquean trabajo; 🟡 son ajustables sobre la marcha.

| # | Decisión | Recomendación | Bloquea | Estado |
|---|----------|---------------|---------|--------|
| AD-001 | 🔴 Lenguaje del backend (API + workers) | **Python + FastAPI** | B3 en adelante | ✅ Decidido 2026-06-01 |
| AD-008 | 🔴 Tecnología de cola (BullMQ es Node, no Python) | **Arq** (Celery como fallback) | B3 (workers) | ✅ Decidido 2026-06-01 |
| AD-002 | 🔴 Revocación de JWT en tiempo real | Blacklist en Redis + tokens de vida corta | B2 | ✅ Decidido 2026-06-01 |
| AD-003 | 🔴 Schema `config` por tipo de fuente | JSON Schema por `source.type` | B3 (sources) | ✅ Decidido 2026-06-01 |
| AD-009 | 🟡 Managed vs self-hosted en prod + IaC tool | Self-hosted en cluster por defecto; Terraform | B8 | ⏳ Confirmar — nueva |
| AD-010 | 🟡 Plataforma CI/CD (doc dice GitLab; repo es git) | Definir: GitHub Actions / GitLab CI | CI (transversal) | ⏳ Confirmar — nueva |
| AD-004 | 🟡 Modelo de reranking | RRF primero; cross-encoder si hace falta | B5 | ⏳ Confirmar |
| AD-006 | 🟡 Deploy de Whisper (CPU vs GPU) | CPU local; GPU node group en AWS | B3/B4 (audio) | ⏳ Confirmar |
| AD-007 | 🟡 Re-ingesta (replace vs versioning) | Versioning con soft-delete | B3 (ingesta) | ⏳ Confirmar |
| AD-005 | 🟡 Cálculo de `confidence` | Derivado de scores de retrieval + faithfulness | B5 | ⏳ Confirmar |

---

## 3. Mapa de Bloques y Dependencias

```mermaid
graph TD
    B0["B0 · Fundación<br/>repo + tooling + hexagonal skeleton<br/>+ Helm umbrella + K8s local"]
    B1["B1 · Infra base en K8s<br/>Postgres+pgvector, Redis,<br/>OpenSearch, MinIO (Helm)"]
    B2["B2 · Auth & RBAC<br/>Keycloak (OIDC) + RBAC service<br/>· gate AD-002"]
    B3["B3 · API skeleton + Ingesta<br/>FastAPI 4 endpoints + cola + parsers<br/>· gate AD-001, AD-008, AD-003, AD-007"]
    B4["B4 · Embeddings<br/>Ollama+BGE-m3 → pgvector + OpenSearch"]
    B5["B5 · RAG Engine<br/>LangGraph 5 nodos + LLMPort<br/>· gate AD-004, AD-005"]
    B6["B6 · Frontend<br/>Next.js 14 + login OIDC + chat"]
    B7["B7 · Observabilidad<br/>SigNoz + OTel SDK (transversal)"]
    B8["B8 · Deploy AWS<br/>Terraform EKS/RDS/... + values-aws<br/>· gate AD-009, AD-010"]

    B0 --> B1
    B1 --> B2
    B1 --> B3
    B2 --> B3
    B3 --> B4
    B4 --> B5
    B3 --> B6
    B2 --> B6
    B1 --> B7
    B1 --> B8
    B5 -.valida stack.-> B8
    B7 -.instrumenta.-> B3
    B7 -.instrumenta.-> B5
```

### 3.1 Camino crítico

```
B0 → B1 → B3 → B4 → B5
```

Ese es el camino más largo hasta tener el **flujo RAG funcionando end-to-end**. Todo lo demás (B2, B6, B7, B8) cuelga de ahí y se puede paralelizar parcialmente.

### 3.2 Oportunidades de paralelización

- **B2 (Auth)** puede correr en paralelo con el arranque de **B3**, ya que solo comparten dependencia de B1.
- **B7 (Observabilidad)** se levanta apenas exista B1; la instrumentación OTel se teje a medida que se construyen B3–B6.
- **B8 (AWS/Terraform)** puede empezar a escribirse en paralelo una vez que existen los Helm charts (post-B1), aunque solo se valida de verdad con el stack completo (post-B5).

---

## 4. Desglose de Tareas por Bloque

> Convención de IDs: `B{n}.{m}`. Cada tarea es candidata a ítem de `tasks.md` del change SDD correspondiente.

### Bloque 0 — Fundación del repositorio y tooling

**Objetivo:** dejar el esqueleto del repo, las convenciones y el entorno local de K8s listos. Sin esto, todo lo demás se construye sobre arena.

- **B0.1** — Definir estructura del repo (monorepo vs multi-repo) y layout de carpetas.
- **B0.2** — 🔴 Resolver **AD-001** (lenguaje backend) y documentar como ADR.
- **B0.3** — Esqueleto de arquitectura hexagonal del backend (domain / application / infrastructure / ports).
- **B0.4** — Estructura del chart umbrella de Helm + `values-local.yaml` / `values-aws.yaml` (vacíos, scaffold).
- **B0.5** — Documentar setup de K8s local: activar Docker Desktop K8s + instalar Lens + verificar `kubectl` contra el contexto local.
- **B0.6** — Taskfile/Makefile con comandos de dev (`up`, `down`, `logs`, `deploy-local`).
- **B0.7** — Definir convenciones de naming de servicios, namespaces y labels K8s.
- **B0.8** — 🟡 Resolver **AD-010** (CI/CD) y scaffold del pipeline (lint + test placeholders).

**Entregable:** repo navegable, `task up` levanta un namespace vacío en el cluster local, Lens muestra el contexto.

---

### Bloque 1 — Infraestructura base en Kubernetes

**Objetivo:** los cuatro servicios de datos corriendo en el cluster local, accesibles, persistentes y visibles en Lens.

- **B1.1** — Helm: PostgreSQL 16 + extensión **pgvector** (StatefulSet + PVC + init de extensión).
- **B1.2** — Helm: Redis 7 (para cache y cola).
- **B1.3** — Helm: OpenSearch 2 (single-node en local; índice BM25).
- **B1.4** — Helm: MinIO (S3-compatible) + bucket de bootstrap.
- **B1.5** — Secrets y ConfigMaps por servicio (credenciales dev).
- **B1.6** — Resource limits/requests y health probes en cada servicio.
- **B1.7** — Script de verificación: conectividad a los 4 servicios desde un pod de prueba.
- **B1.8** — Documentar acceso local (port-forwards / ingress) y visualización en Lens.

**Entregable:** `task deploy-local` levanta los 4 servicios; un smoke test confirma conectividad a cada uno.

---

### Bloque 2 — Auth & RBAC

**Objetivo:** identidad OIDC agnóstica y validación de permisos por proyecto.

- **B2.1** — Helm: Keycloak + realm de bootstrap (clients, roles del PRD: org_admin, project_manager, analyst, qa, viewer).
- **B2.2** — 🔴 Resolver **AD-002** (revocación JWT) y documentar como ADR.
- **B2.3** — `AuthPort` (interfaz) + adaptador OIDC (validación de firma con JWKS).
- **B2.4** — Middleware de validación de JWT (claims: org_id, project_ids[], roles{}).
- **B2.5** — RBAC service: chequeo de permiso por recurso antes de cada operación.
- **B2.6** — Mecanismo de revocación según AD-002 (blacklist Redis).
- **B2.7** — Tests: token válido/expirado/revocado, autorización por rol y por proyecto.

**Entregable:** un request con JWT válido pasa; sin permiso de proyecto → 403; token revocado → 401.

---

### Bloque 3 — API skeleton + Ingesta

**Objetivo:** los 4 endpoints del PRD vivos, y el pipeline de ingesta de documentos de texto funcionando punta a punta.

> ⚠️ Gate **AD-001** (lenguaje) y **AD-008** (cola). Asumiendo Python/FastAPI + Arq/Celery.

- **B3.1** — Scaffold FastAPI con OpenAPI autogenerado y errores RFC 7807.
- **B3.2** — Endpoints (contrato, sin lógica pesada): `POST /query`, `POST /documents/generate`, `POST /projects/{id}/sources`, `POST /validate/test-case`.
- **B3.3** — 🔴 Resolver **AD-008**: integrar cola Python-native (Arq/Celery) sobre Redis + dead-letter.
- **B3.4** — `QueuePort` + adaptador de cola; worker base con retry.
- **B3.5** — `StoragePort` + adaptador S3 (apunta a MinIO local, S3 en AWS).
- **B3.6** — 🔴 Resolver **AD-003**: JSON Schema de `config` por `source.type` (google_drive, openproject, transcript, video).
- **B3.7** — Ingestion worker: descarga → guarda raw en S3/MinIO → parseo.
- **B3.8** — Parsers de texto (PDF, DOCX, TXT) → texto limpio.
- **B3.9** — Chunking (512 tokens, 10% overlap) con metadata (project_id, org_id, source_url, etc.).
- **B3.10** — 🟡 Resolver **AD-007**: estrategia de re-ingesta (versioning + soft-delete).
- **B3.11** — Persistencia de chunks en Postgres (sin embedding aún) + Row-Level Security por org/project.
- **B3.12** — Tests de integración: ingestar un PDF → chunks en DB con metadata correcta.

**Entregable:** `POST /sources` con un PDF deja chunks en Postgres con RLS; los 4 endpoints responden su contrato.

---

### Bloque 4 — Embeddings

**Objetivo:** vectorizar chunks y dejarlos buscables semántica y léxicamente.

- **B4.1** — Helm: Ollama con modelo **BGE-m3** (1024 dims, multilingüe ES+EN). _(Corregido en B4: BGE-m3 produce 1024 dims densas — verificado contra el model card oficial de BAAI/bge-m3; el 768 previo era de BGE-base/large.)_
- **B4.2** — `EmbeddingPort` + adaptador HTTP a Ollama.
- **B4.3** — Embedding service: consume chunks → genera vectores.
- **B4.4** — Escritura de vectores en pgvector (índice ivfflat/hnsw).
- **B4.5** — Indexado de los mismos chunks en OpenSearch (BM25).
- **B4.6** — Integrar embeddings en el ingestion worker (B3.7) post-chunking.
- **B4.7** — Tests: chunk → vector 1024d en pgvector + documento en OpenSearch.

**Entregable:** ingestar un doc deja chunks vectorizados en pgvector e indexados en OpenSearch.

---

### Bloque 5 — RAG Engine

**Objetivo:** el flujo central — pregunta en lenguaje natural → respuesta con fuentes citadas.

> Gate **AD-004** (reranking), **AD-005** (confidence).

- **B5.1** — `LLMPort` + adaptador Claude API (swappable a Bedrock).
- **B5.2** — LangGraph: nodo `query_analyzer` (intención + filtros).
- **B5.3** — Nodo `retriever`: búsqueda híbrida paralela (pgvector cosine + OpenSearch BM25), filtrada por project_id.
- **B5.4** — Nodo `reranker`: Reciprocal Rank Fusion (RRF). 🟡 AD-004.
- **B5.5** — Nodo `generator`: prompt con contexto → respuesta con citas.
- **B5.6** — Nodo `validator` (para `/validate/test-case`).
- **B5.7** — 🟡 AD-005: cálculo de `confidence`.
- **B5.8** — Cablear `/query` y `/validate/test-case` (B3.2) al grafo real.
- **B5.9** — Doc Gen Worker: generación async DOCX/PDF (flujo §4.3).
- **B5.10** — Tests: query conocida → respuesta con fuentes correctas; eval básica con RAGAS.

**Entregable:** `POST /query` devuelve respuesta fundamentada con `sources[]` y `confidence`.

---

### Bloque 6 — Frontend

**Objetivo:** UI de chat funcional sobre la API local.

- **B6.1** — Scaffold Next.js 14 + TailwindCSS (atomic design).
- **B6.2** — Login OIDC contra Keycloak (token en memoria, nunca localStorage).
- **B6.3** — UI de chat: pregunta → respuesta con fuentes citadas renderizadas.
- **B6.4** — Gestión de proyectos y fuentes (alta de sources).
- **B6.5** — UI de generación de documentos (con polling de status).
- **B6.6** — Tests E2E (Playwright) de un flujo crítico por rol.

**Entregable:** usuario loguea, hace una pregunta y ve la respuesta con fuentes en el navegador.

---

### Bloque 7 — Observabilidad (transversal)

**Objetivo:** trazas, métricas y logs correlacionados desde el día uno de cada servicio.

- **B7.1** — Helm: SigNoz en el cluster local.
- **B7.2** — OTel SDK en el backend (auto-instrumentación HTTP/DB).
- **B7.3** — Spans custom en operaciones LLM (model, tokens, latency) y RAG (chunks, faithfulness).
- **B7.4** — OTel en frontend (Web vitals + trazas de request).
- **B7.5** — Dashboards base y alertas del PRD §7.2 (P1/P2/P3).

**Entregable:** una query genera una traza distribuida visible en SigNoz, con spans de RAG y LLM.

> Nota: B7.2–B7.4 se ejecutan **entrelazados** con B3, B5 y B6, no al final.

---

### Bloque 8 — Deploy en AWS

**Objetivo:** mismo stack, mismos Helm charts, corriendo en EKS — cambiando solo values.

> Gate **AD-009** (managed vs self-hosted, Terraform), **AD-010** (CI/CD).

- **B8.1** — Terraform: VPC, subnets, security groups (módulos reutilizables).
- **B8.2** — Terraform: cluster EKS + node groups (API, workers, AI/GPU).
- **B8.3** — Terraform: ECR para imágenes.
- **B8.4** — 🟡 AD-009: managed services (RDS+pgvector, ElastiCache, AWS OpenSearch, S3) o self-hosted en cluster.
- **B8.5** — `values-aws.yaml`: swap de endpoints in-cluster → managed (sin tocar código de app).
- **B8.6** — Ingress sobre ALB + CloudFront + WAF.
- **B8.7** — External Secrets Operator → AWS Secrets Manager.
- **B8.8** — Pipeline CI/CD completo (build → test → deploy staging → QA gate → prod blue-green) según AD-010.
- **B8.9** — Smoke test post-deploy: `/health` de cada servicio → 200 en EKS.

**Entregable:** `helm upgrade -f values-aws.yaml` deja el sistema corriendo en EKS, idéntico al local.

---

## 5. Secuencia de Ejecución Recomendada

1. **B0** — Fundación (incluye resolver AD-001).
2. **B1** — Infra base K8s local.
3. **B2** ∥ inicio de **B3** — Auth en paralelo con el arranque de la API.
4. **B3** — API + ingesta completa (resolver AD-008, AD-003, AD-007).
5. **B7.1** — Levantar SigNoz (y empezar a instrumentar desde acá).
6. **B4** — Embeddings.
7. **B5** — RAG Engine (el hito: flujo RAG end-to-end local).
8. **B6** — Frontend.
9. **B8** — Deploy AWS (Terraform se puede ir escribiendo desde el paso 4).

**Hito mayor 1 (post-B5):** demo local del flujo RAG completo funcionando en tu cluster de Docker Desktop, visible en Lens.
**Hito mayor 2 (post-B8):** mismo sistema corriendo en AWS EKS sin cambios de código.

---

## 6. Próximos pasos

1. Confirmar/corregir las decisiones-gate 🔴 de la §2 (AD-001, AD-008, AD-002, AD-003).
2. Actualizar `docs/architecture/mobeats-knowledgebase-architecture.md` a v0.2.0 reflejando el pivote a cloud-agnostic + K8s (hoy describe una arquitectura AWS-acoplada).
3. Lanzar el primer change SDD: **`/sdd-new` → Bloque 0 (Fundación)**.

---

## 7. Referencias

| Documento | Ubicación |
|-----------|-----------|
| PRD v1.0.0 | `docs/requirements/prd-knowledge-platform-v1.0.0.md` |
| Arquitectura v0.1.0 | `docs/architecture/mobeats-knowledgebase-architecture.md` |
| RFC-001 MCP Server | `docs/requirements/rfc-001-knowledge-mcp.md` |
| SDD Config | `openspec/config.yaml` |
