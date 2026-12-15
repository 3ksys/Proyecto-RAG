# Arquitectura del Sistema — Mobeats Knowledge Platform

| Campo | Valor |
|-------|-------|
| Versión | 0.2.0 |
| Fecha | 2026-06-01 |
| Estado | Activo |
| Basado en | PRD v1.0.0, Design Técnico B0 (bloque-0-fundacion) |

> Este documento describe la arquitectura del sistema desde una perspectiva de alto nivel. Es un documento vivo — se actualiza a medida que las decisiones de implementación se concretan.
>
> ⚠️ **La capa de identidad y auth de este documento quedó SUPERADA (auditoría del 2026-09-02).**
> El resto (hexagonal, RAG, datos, cola, observabilidad, equivalencias local↔AWS) sigue vigente.
> Lo que cambió y ya no vale como destino:
>
> - El IdP de la nube **no es Cognito**, es **Google Workspace**; Keycloak sigue siendo el IdP
>   **local** y eso no cambió.
> - El JWT del IdP **ya no es el portador de la autorización**. No hay claims
>   `{org_id, project_ids[], roles}` que leer: el backend valida el ID token, resuelve la persona
>   contra Postgres (`users` + `role_grants`) y emite **su propio token de sesión RS256** que prueba
>   **quién**, no **qué puede**.
> - **`AD-002` está invalidado**: no hay blacklist de `jti` en Redis. Google no emite un `jti`
>   estable, así que no había clave que blacklistear; la revocación es por `users.status` /
>   `users.tokens_valid_from`, leídos en cada request.
>
> **La fuente normativa es `openspec/specs/`** — en particular `backend-session-tokens`,
> `identity-provisioning`, `jwt-middleware` y `rbac-authorization`. Este documento **no** se
> reescribió a un destino nuevo: definir cuál es el IdP objetivo de producción es una decisión de
> arquitectura pendiente, no un arreglo de redacción.
>
> **v0.2.0 — Cambios respecto de v0.1.0:** pivote a arquitectura cloud-agnostic y Kubernetes-native. El entorno local basado en `docker-compose` queda **DEROGADO** (ver ADR-015). El RBAC Service en Node.js queda **DEROGADO** (ver ADR-001 y ADR-008). La cola BullMQ queda **DEROGADA** (ver ADR-008). Se incorpora la arquitectura hexagonal Python/FastAPI, Arq como cola, GitLab CI con 6 stages, y la tabla de equivalencias local↔AWS.

---

## 1. Visión General

La Mobeats Knowledge Platform es un sistema distribuido que centraliza documentación dispersa de múltiples proyectos y la hace consultable mediante lenguaje natural, usando AI.

El sistema tiene tres responsabilidades principales:

1. **Ingestar** documentos desde múltiples fuentes (Google Drive, OpenProject, transcripts, video)
2. **Indexar** el contenido de forma que sea recuperable semántica y léxicamente
3. **Responder** preguntas en lenguaje natural con respuestas fundamentadas en fuentes citadas

---

## 2. Diagrama de Componentes — Vista General

```mermaid
graph TB
    subgraph Clients["Clientes"]
        UI["Next.js 14\nWeb App"]
        BOT["Mattermost Bot\nNode.js"]
        MCP["knowledge-mcp\nMCP Server"]
    end

    subgraph Edge["Edge Layer"]
        CF["CloudFront\n+ WAF"]
        ALB["Application\nLoad Balancer"]
    end

    subgraph Auth["Auth & RBAC"]
        IDP["OIDC IdP\n(Keycloak local / Google Workspace cloud)"]
        RBAC["RbacService\napplication/services/rbac.py\n(Python — hexagonal)"]
    end

    subgraph API["API Layer"]
        APIGW["API Gateway\n/api/v1/*"]
    end

    subgraph Processing["Procesamiento"]
        QUEUE["Arq\n+ Redis"]
        INGEST["Ingestion Workers\n(Python/Arq)"]
        EMBED["Embedding Service\nBGE-m3 + Ollama"]
        RAG["RAG Engine\nLangGraph"]
        LLM["Claude API\n/ Bedrock"]
    end

    subgraph Storage["Almacenamiento"]
        PG["PostgreSQL\n+ pgvector"]
        OS["OpenSearch\nBM25"]
        S3["S3\nRaw Docs"]
    end

    subgraph Sources["Fuentes Externas"]
        DRIVE["Google Drive\nAPI v3"]
        OP["OpenProject\nREST API"]
        UPLOAD["Upload Manual\nTranscripts / Video"]
        WHISPER["Whisper STT\nAudio → Transcript"]
    end

    subgraph Observability["Observabilidad"]
        OTEL["OpenTelemetry\nSDK"]
        SIGNOZ["SigNoz\nAPM"]
        CW["CloudWatch\nInfra Metrics"]
    end

    UI & BOT & MCP --> CF --> ALB
    ALB --> RBAC
    RBAC --> IDP
    RBAC --> APIGW

    APIGW --> QUEUE
    APIGW --> RAG

    QUEUE --> INGEST
    INGEST --> DRIVE & OP & UPLOAD
    UPLOAD --> WHISPER --> INGEST
    INGEST --> S3
    INGEST --> EMBED
    EMBED --> PG & OS

    RAG --> PG & OS
    RAG --> LLM

    OTEL --> SIGNOZ & CW
```

---

## 3. Capas del Sistema

### 3.1 Capa de Clientes

| Componente | Tecnología | Responsabilidad |
|-----------|-----------|----------------|
| Web App | Next.js 14 + TailwindCSS | UI principal — chat, gestión de proyectos, generación de docs |
| Mattermost Bot | Node.js | Interface conversacional en el canal de equipo ya adoptado |
| MCP Server | Node.js (TypeScript) | Integración nativa para AI assistants (Claude Code, Claude Desktop) |

### 3.2 Capa de Edge

| Componente | Tecnología | Responsabilidad |
|-----------|-----------|----------------|
| CDN + WAF | CloudFront + WAF | Cache de assets estáticos, protección DDoS, geo-filtering |
| Load Balancer | ALB | Terminación TLS, routing por path hacia los servicios |

### 3.3 Capa de Auth y RBAC

> **v0.2.0 — RBAC Service en Node.js: DEROGADO** (ADR-001). El RBAC es ahora un `application/service` dentro del backend Python, no un proceso separado.

| Componente | Tecnología | Responsabilidad |
|-----------|-----------|----------------|
| Identity Provider | OIDC: Keycloak (local) / **Google Workspace** (cloud) | Autenticación. ⚠️ **Ya NO emite los claims de autorización**: `{org_id, project_ids[], roles}` era el modelo Cognito y quedó atrás |
| AuthPort + OIDCAuthAdapter | Python (`python-jose` + JWKS) | Valida la firma del ID token + el `hd` de Workspace. ⚠️ **Sin blacklist Redis** — retirada con `AD-002` |
| SessionTokenIssuerPort + `RS256SessionTokenAdapter` | Python (`python-jose`) | Emite y verifica el **token de sesión propio** (8 h, claims `iss/aud/sub/jti/iat/exp`, `sub` = `users.id`, resolución por `kid`) |
| IdentityResolverPort + `PostgresIdentityAdapter` | SQLAlchemy | **Donde vive hoy la autorización**: resuelve `users` + `role_grants`, aplica el piso de revocación y setea el GUC de tenant, en cada request |
| RbacService | `application/services/rbac.py` (Python) | Decide permitir/denegar por recurso antes de ejecutar el use case |

**Flujo de auth v0.2.0:**
```
SUPERADO — este era el flujo v0.2.0 (modelo Cognito). El vigente:

Cliente → Login OIDC (Auth Code + PKCE) contra el IdP → authorization code
        → POST /auth/session: canjea el code → valida el ID token (firma, aud, hd, exp)
                            → resuelve la persona contra Postgres (users + role_grants)
                            → recién entonces emite el token de sesión propio (RS256, 8 h)
        → Cada request: Authorization: Bearer {token de sesión}
        → middleware/auth: verifica el token propio por `kid`
                         → resuelve identidad y revocación (users.status / tokens_valid_from)
                         → set_tenant_guc(org_id)
        → RbacService.authorize() — verifica rol sobre project_id
        → use case ejecuta si autorizado, ForbiddenError (403) si no

El orden «validar antes de resolver, resolver antes de emitir» es una propiedad de seguridad:
resolver primero buscaría por un `email` de un token cuya firma nunca se verificó, y emitir antes
de resolver le daría 8 h de sesión a alguien que la base rechaza.
```

### 3.4 Capa de API

Punto de entrada unificado para todas las operaciones de la plataforma. Implementa los 4 endpoints del PRD v1.0.0 (`/query`, `/documents/generate`, `/collections/{collection_id}/sources`, `/validate/test-case`). Tecnología: **FastAPI** (Python 3.12, arquitectura hexagonal — ADR-001).

- Errores en formato RFC 7807 (Problem Details)
- Todas las operaciones costosas son asincrónicas (**Arq** — ADR-008, reemplaza BullMQ)
- Stateless — no almacena sesión, todo el estado viaja en el JWT
- OpenAPI generado automáticamente por FastAPI (cumple PRD DoD §10.1)

### 3.5 Capa de Procesamiento

> **v0.2.0 — BullMQ: DEROGADO** (ADR-008). Reemplazado por Arq (async-native Python, Redis broker).

| Componente | Tecnología | Responsabilidad |
|-----------|-----------|----------------|
| Queue | **Arq** + Redis | Cola de jobs async con retry y dead-letter (Celery como fallback — ADR-008) |
| Ingestion Workers | Python / Arq workers | Descarga, parseo, chunking, coordinación del pipeline de ingesta |
| Embedding Service | BGE-m3 vía Ollama (HTTP) | Vectorización de chunks en 768 dimensiones (multilingüe ES+EN) |
| RAG Engine | LangGraph (Python) | Grafo de estados para retrieval híbrido + generación |
| LLM | Claude API / Bedrock | Generación de respuestas y documentos |

### 3.6 Capa de Almacenamiento

| Componente | Tecnología | Qué almacena |
|-----------|-----------|-------------|
| Vector DB | PostgreSQL + pgvector | Chunks de texto + vectores de embedding + metadata |
| Full-text | OpenSearch | Índice BM25 para búsqueda léxica de los mismos chunks |
| Object Storage | S3 + versionado | Documentos originales (raw), audio, video, chunks procesados |

**Regla crítica**: S3 almacena los originales sin modificación. El sistema solo indexa, nunca altera las fuentes.

---

## 4. Flujos de Comunicación

### 4.1 Flujo de Ingesta de Documentos

```mermaid
sequenceDiagram
    participant Connector as Conector<br/>(Drive / OpenProject)
    participant API as API Gateway
    participant Queue as BullMQ
    participant Worker as Ingestion Worker
    participant S3
    participant Parser as Parser / Cleaner
    participant Whisper as Whisper STT<br/>(solo audio/video)
    participant Embed as Embedding Service
    participant PG as PostgreSQL<br/>+ pgvector
    participant OS as OpenSearch
    participant MM as Mattermost

    Connector->>API: POST /collections/{collection_id}/sources
    API->>Queue: Encola job {source_id, type, config}
    API-->>Connector: 202 Accepted {source_id, status: "queued"}

    Queue->>Worker: Procesa job
    Worker->>Connector: Descarga documento
    Worker->>S3: Almacena original (raw)

    alt Documento de texto (pdf, docx, txt)
        Worker->>Parser: Extrae texto plano
    else Audio / Video (mp4, mp3, wav)
        Worker->>Whisper: Transcribe audio → texto
        Whisper-->>Worker: Transcript generado
        Worker->>Parser: Limpia transcript
    end

    Parser-->>Worker: Texto limpio en chunks<br/>(512 tokens, 10% overlap)

    Worker->>Embed: Vectorizá estos chunks
    Embed-->>Worker: Vectores BGE-m3 (768 dims)

    Worker->>PG: INSERT chunks + vectores + metadata
    Worker->>OS: INDEX chunks para BM25
    Worker->>MM: Notifica ingesta completada
```

### 4.2 Flujo de Query RAG

Este es el flujo central del sistema — el que ejecuta cada vez que un usuario hace una pregunta en lenguaje natural.

```mermaid
sequenceDiagram
    participant User as Usuario
    participant API as API Gateway
    participant RBAC as RBAC Service
    participant RAG as RAG Engine<br/>(LangGraph)
    participant Embed as Embedding Service
    participant PG as PostgreSQL<br/>+ pgvector
    participant OS as OpenSearch
    participant LLM as Claude API

    User->>API: POST /api/v1/query<br/>{question, project_id, filters}
    API->>RBAC: ¿Puede este JWT consultar project_id?
    RBAC-->>API: 200 OK / 403 Forbidden

    API->>RAG: query(question, project_id, filters)

    note over RAG: Nodo 1: query_analyzer
    RAG->>RAG: Clasifica intención<br/>Extrae filtros (fecha, source_type)

    note over RAG: Nodo 2: retriever
    RAG->>Embed: Vectorizá la query
    Embed-->>RAG: Vector de query

    par Búsqueda semántica
        RAG->>PG: cosine similarity top-K<br/>filtrado por project_id + filters
        PG-->>RAG: top-K chunks semánticos
    and Búsqueda léxica
        RAG->>OS: BM25 query<br/>filtrado por project_id + filters
        OS-->>RAG: top-K chunks léxicos
    end

    note over RAG: Nodo 3: reranker
    RAG->>RAG: Reciprocal Rank Fusion (RRF)<br/>Fusiona y reordena ambas listas

    note over RAG: Nodo 4: generator
    RAG->>LLM: prompt(question + chunks_contexto)
    LLM-->>RAG: Respuesta con citas de fuente

    RAG-->>API: {answer, sources[], confidence}
    API-->>User: 200 OK {answer, sources[], confidence}
```

### 4.3 Flujo de Generación de Documentos

La generación es **asincrónica** porque puede requerir múltiples retrieval cycles y tomar tiempo considerable.

```mermaid
sequenceDiagram
    participant User as Usuario
    participant API as API Gateway
    participant Queue as BullMQ
    participant Worker as Doc Gen Worker
    participant RAG as RAG Engine
    participant LLM as Claude API
    participant S3

    User->>API: POST /api/v1/documents/generate<br/>{project_id, type, context_query, format}
    API->>Queue: Encola job de generación
    API-->>User: 202 Accepted {job_id, status_url}

    note over User: Polling en status_url

    Queue->>Worker: Procesa job
    Worker->>RAG: retrieve(context_query, project_id)
    RAG-->>Worker: Chunks relevantes con fuentes

    Worker->>LLM: Genera documento estructurado<br/>según type (functional_spec, meeting_summary...)
    LLM-->>Worker: Documento en texto estructurado

    Worker->>Worker: Convierte a DOCX / PDF
    Worker->>S3: Almacena documento generado
    Worker->>Queue: Actualiza status = "completed"

    User->>API: GET /api/v1/documents/{job_id}/status
    API-->>User: {status: "completed", download_url: "..."}
    User->>S3: Descarga documento
```

### 4.4 Flujo de Autenticación y RBAC

> ⚠️ **Diagrama SUPERADO** (auditoría del 2026-09-02). Se conserva porque documenta el modelo de
> autorización-por-claims que el proyecto **efectivamente tuvo** hasta el flip de IdP, y varias
> decisiones posteriores sólo se entienden contra él. **No describe el flujo actual**: hoy el IdP es
> Google Workspace, no hay login por email+password, los claims `roles{}` no existen, y la
> autorización se lee de Postgres en cada request. El flujo vigente está en el bloque de arriba.

```mermaid
sequenceDiagram
    participant User as Usuario
    participant App as Web App / Cliente
    participant Cognito as AWS Cognito (SUPERADO)
    participant RBAC as RBAC Service
    participant API as API Gateway

    User->>App: Login (email + password)
    App->>Cognito: Autenticar usuario
    Cognito-->>App: JWT (RS256)<br/>{org_id, project_ids[], roles{}}

    note over App: JWT almacenado en memoria<br/>(nunca en localStorage)

    User->>App: Hace una acción (ej: consultar proyecto X)
    App->>RBAC: Request + Authorization: Bearer {jwt}

    RBAC->>RBAC: Verifica firma JWT (clave pública Cognito)
    RBAC->>RBAC: Extrae claims: roles["proyecto-x"]
    RBAC->>RBAC: ¿Tiene permiso para esta operación?

    alt Autorizado
        RBAC->>API: Forwarding del request
        API-->>App: Respuesta
    else No autorizado
        RBAC-->>App: 403 Forbidden
    end
```

### 4.5 Flujo de Validación de Casos de Prueba (QA)

```mermaid
sequenceDiagram
    participant QA as QA Analyst
    participant API as API Gateway
    participant RAG as RAG Engine
    participant PG as PostgreSQL<br/>+ pgvector
    participant OS as OpenSearch
    participant LLM as Claude API

    QA->>API: POST /api/v1/validate/test-case<br/>{project_id, test_case}

    API->>RAG: validate(test_case, project_id)

    note over RAG: Nodo: query_analyzer
    RAG->>RAG: Clasifica intención = "validación"
    RAG->>RAG: Extrae entidades del test case

    note over RAG: Nodo: retriever
    RAG->>PG: Busca specs relacionadas
    RAG->>OS: Busca tickets relacionados
    PG & OS-->>RAG: Specs y tickets relevantes

    note over RAG: Nodo: validator
    RAG->>LLM: ¿Este test case está cubierto<br/>por las specs recuperadas?<br/>¿Qué gaps hay?

    LLM-->>RAG: {validated, related_specs[], gaps[]}
    RAG-->>API: Resultado de validación
    API-->>QA: {validated, related_specs[], gaps[]}
```

---

## 5. Modelo de Datos — Alto Nivel

### 5.1 Entidades principales

```
Organization
  ├── id (UUID)
  ├── name
  └── Projects[]
        ├── id (UUID)
        ├── org_id (FK)
        ├── name
        └── Sources[]
              ├── id (UUID)
              ├── project_id (FK)
              ├── type (google_drive | openproject | transcript | video)
              ├── config (JSON, source-specific)
              └── Chunks[]
                    ├── id (UUID)
                    ├── source_id (FK)
                    ├── project_id (FK)   ← para Row-Level Security
                    ├── org_id (FK)       ← para Row-Level Security
                    ├── text (TEXT)
                    ├── embedding (vector(768))  ← pgvector
                    ├── source_type
                    ├── source_url
                    ├── chunk_index
                    ├── language
                    ├── author
                    └── created_at / updated_at

User
  ├── id (UUID)
  ├── org_id (FK)
  ├── email
  └── ProjectRoles[]
        ├── user_id (FK)
        ├── project_id (FK)
        └── role (org_admin | project_manager | analyst | qa | viewer)
```

### 5.2 Aislamiento multi-tenant

Cada chunk lleva `org_id` + `project_id`. PostgreSQL aplica Row-Level Security (RLS) — una query de un usuario del org A nunca puede ver datos del org B, incluso con un bug en la capa de aplicación.

```sql
-- RLS policy en la tabla chunks
CREATE POLICY chunks_isolation ON chunks
  USING (org_id = current_setting('app.current_org_id')::uuid);
```

---

## 6. Infraestructura

### 6.1 Vista de infraestructura AWS

```
Internet
    │
    ▼
CloudFront (CDN + WAF)
    │
    ▼
ALB (Application Load Balancer)
    │
    ├──────────────────────────────────────────┐
    ▼                                          ▼
EKS Cluster (Multi-AZ)               OIDC IdP
  ├── Node Group: API                  └── Google Workspace (hoy en dev)
  │     └── mobeats-kb-api pods              [el IdP de PROD sigue sin decidir]
  ├── Node Group: Workers
  │     ├── mobeats-kb-worker pods (Arq)
  │     ├── Embedding Service pods (BGE-m3 + Ollama)
  │     └── Doc Gen Worker pods
  └── Node Group: AI / RAG
        └── mobeats-kb-rag pods (LangGraph)
              │
    ┌─────────┼─────────────────────────┐
    ▼         ▼                         ▼
RDS           ElastiCache               OpenSearch
PostgreSQL    Redis                     Domain (Multi-AZ)
+ pgvector    (Arq Queue + Cache)       (BM25 Index)
(Multi-AZ)
    │
    └── S3 (Raw Docs + Generated Docs)

Infra K8s (namespace mobeats-kb-infra):
  CloudNativePG operator (CNCF) — gestiona el Cluster de Postgres
  ingress-nginx — terminación TLS, routing

Observabilidad:
  OpenTelemetry SDK (en todos los pods)
    ├──> SigNoz (APM — trazas, métricas, logs)
    └──> CloudWatch (métricas infra AWS)
```

### 6.2 Entornos

| Entorno | Namespace K8s | Escala | Propósito |
|---------|--------------|--------|-----------|
| `local` | `mobeats-kb-local` | Mínima (single-node Docker Desktop K8s) | Desarrollo local con paridad real de chart — ADR-015 |
| `staging` | `mobeats-kb-staging` | Media (Multi-AZ, t3.large) | QA automatizado, RAGAS + Playwright + k6, demos a cliente |
| `prod` | `mobeats-kb-prod` | Completa (Multi-AZ, m5.xlarge+, auto-scaling) | Producción. SLA 99.9%. Deploy blue-green |

> **Nota (2026-10-21):** "RAGAS" en la fila `staging` es arquitectura objetivo; la evaluación de respuestas vigente es `python -m mobeats_kb.infrastructure.ops.evaluate_answers` (`evaluacion-de-respuestas`), que corre a mano desde el pod de `dev`.

> El entorno `dev` de la tabla v0.1.0 se reemplaza por `local` (Docker Desktop K8s). El mismo chart Helm corre en local y en staging/prod — solo cambia el archivo de values.

### 6.3 Equivalencias local↔AWS

> **v0.2.0 — `docker compose up`: DEROGADO** (ADR-015). El entorno local usa **Kubernetes** (Docker Desktop K8s) con el mismo chart Helm que staging/prod. La única diferencia es el archivo de values. `docker-compose` queda documentado solo como referencia histórica — no es el mecanismo de desarrollo de este proyecto.

| AWS (values-aws.yaml) | Kubernetes local (values-local.yaml) | Protocolo |
|-----------------------|--------------------------------------|-----------|
| RDS PostgreSQL + pgvector | CloudNativePG operator + imagen pgvector | Postgres-wire |
| ElastiCache Redis | Redis (chart oficial in-cluster) | Redis protocol |
| AWS OpenSearch Service | OpenSearch (chart oficial in-cluster) | OpenSearch API |
| S3 | MinIO (chart oficial in-cluster, modo standalone) | S3 API |
| **Google Workspace** (antes AWS Cognito) | Keycloak (in-cluster) | OIDC / OAuth2 |
| SigNoz en EKS | SigNoz in-cluster (perfil completo) | OTLP |

**Cómo funciona el swap:** el mismo chart Helm, con distinto values file:

```bash
# Local (in-cluster, todo prendido)
task up
# → helm upgrade --install mobeats-kb charts/mobeats-kb -f values-local.yaml

# Local mínimo (sin SigNoz/Keycloak/Ollama — perfil RAM-restringido)
task up:minimal
# → helm upgrade --install mobeats-kb charts/mobeats-kb -f values-local-minimal.yaml
```

El backend nunca sabe si atrás hay MinIO o S3: habla S3 API vía `StoragePort`. El chart resuelve el endpoint vía values. Ese es el significado real de cloud-agnostic — no en el PowerPoint, sino en el código y el packaging.

---

## 7. Observabilidad

### 7.1 Qué se mide

```
Cada servicio tiene OpenTelemetry SDK instrumentado → emite:
  ├── Trazas distribuidas (request end-to-end entre servicios)
  ├── Métricas (latencia, error rate, throughput)
  └── Logs correlacionados (con trace_id para cruzar con trazas)

Spans custom en operaciones LLM:
  ├── llm.model, llm.input_tokens, llm.output_tokens
  ├── llm.latency_ms
  ├── rag.chunks_retrieved, rag.retrieval_latency_ms
  ├── rag.faithfulness_score
  └── project.id, org.id
```

### 7.2 Alertas críticas

| Severidad | Condición | Canal |
|-----------|-----------|-------|
| P1 | Latencia RAG P95 > 3s en ventana 5 min | PagerDuty + Mattermost |
| P1 | Error rate > 1% de requests con 5xx | PagerDuty + Mattermost |
| P2 | DLQ con > 50 mensajes (ingesta bloqueada) | Mattermost |
| P2 | Costo LLM diario > 120% del promedio semanal | Mattermost |
| P3 | RAGAS Faithfulness < 0.80 en run semanal | Mattermost |

> **Nota (2026-10-21):** la alerta P3 de RAGAS no tiene fuente: no hay run semanal y RAGAS ya no es el instrumento. La faithfulness se mide offline como `faithfulness_judged` con `python -m mobeats_kb.infrastructure.ops.evaluate_answers` (`evaluacion-de-respuestas`), manual y sin exportar métricas a alertas.

---

## 8. Pipeline CI/CD

> **v0.2.0 — Pipeline actualizado:** 6 stages, GitLab CI con includes modularizados (ADR-010). Jobs `lint` y `test` funcionales desde B0. `build`, `deploy-staging`, `qa-gate` y `deploy-prod` son placeholders que se implementan en B3 y B8.

```
git push → GitLab CI (git.mobeats.com.ar — ADR-010)

Stage 1: LINT
  ├── lint:backend — ruff check + ruff format --check + mypy + lint-imports
  └── (frontend lint — B6)
  Imagen: ghcr.io/astral-sh/uv:python3.12-bookworm-slim
  Regla: solo corre si cambia apps/backend/**

Stage 2: TEST
  ├── test:backend — pytest -v (needs: lint:backend)
  └── Cobertura objetivo ≥ 80% (enforzado desde B3)

Stage 3: BUILD
  └── build:api — docker build multi-stage + push al registry :5050
      Tag: ${CI_COMMIT_REF_SLUG}-${CI_COMMIT_SHORT_SHA}
      (placeholder en B0 — implementar en B3)

Stage 4: DEPLOY STAGING
  └── helm upgrade en EKS staging -f values-aws.yaml
      Smoke test: GET /health → 200
      (placeholder en B0 — implementar en B8)

Stage 5: QA GATE (paralelo — cualquier falla bloquea)
  ├── RAGAS: Faithfulness ≥ 0.85, Relevancy ≥ 0.80 (B5)
  ├── Playwright E2E: un flujo crítico por rol (B6)
  └── k6 load: P95 RAG < 2s @ 200 VUs, error rate < 1% (B8)

Stage 6: DEPLOY PROD (blue-green)
  ├── 10% tráfico → green
  ├── Health check OK → 50% → green → 100%
  └── Health check FAIL → rollback automático a blue (< 2 min)
      (placeholder en B0 — implementar en B8)
```

> **Nota (2026-10-21):** la línea RAGAS del Stage 5 es arquitectura objetivo y no existe: no hay staging ni gate de evaluación en CI (decisión de `evaluacion-de-respuestas`). La evaluación de respuestas es manual, con `python -m mobeats_kb.infrastructure.ops.evaluate_answers` (runbook en `docs/setup/evaluate-answers-runbook.md`), y sus métricas no son métricas RAGAS.

---

## 9. Decisiones Arquitecturales

### 9.1 Resueltas en v0.2.0 (B0)

| # | Decisión | Resolución | ADR |
|---|----------|-----------|-----|
| AD-001 | Lenguaje del backend principal | Python ≥3.12 + FastAPI, arquitectura hexagonal | ADR-001 |
| AD-002 | Mecanismo de revocación JWT | ~~Tokens cortos (~15 min) + blacklist Redis por `jti`~~ → **INVALIDADO**: Google no emite un `jti` estable. Revocación por `users.status` / `users.tokens_valid_from`, leídos en cada request. La capability `jwt-revocation` quedó **vacía** | ADR-002 (superado) |
| AD-003 | Schema `config` por tipo de fuente | JSON Schema por `source.type`, discriminated unions Pydantic | ADR-003 |
| AD-008 | Cola de tareas async | Arq (async-native, Redis broker); Celery como fallback | ADR-008 |
| AD-010 | Plataforma CI/CD | GitLab CI, 6 stages, registry :5050. Runner real: `docker+machine` externo y privilegiado (el K8s executor que decidió el ADR nunca se implementó) | ADR-010 |
| — | Postgres+pgvector en K8s | CloudNativePG operator (CNCF) + charts oficiales | ADR-011 |
| — | Package manager Python | uv | ADR-012 |
| — | Task runner | Taskfile (go-task) | ADR-013 |
| — | Topología del repo | Monorepo en git.mobeats.com.ar | ADR-014 |
| — | Kubernetes local | Docker Desktop K8s + Lens; kind como alternativa | ADR-015 |

### 9.2 Pendientes (B1+)

| # | Decisión | Impacto | Estado |
|---|----------|---------|--------|
| AD-004 | Modelo de reranking (cross-encoder vs RRF) | Medio — afecta calidad RAG | ⏳ Pendiente B4 |
| AD-005 | Cálculo del campo `confidence` en respuesta query | Bajo — UX | ⏳ Pendiente B4 |
| AD-006 | Deployment de Whisper (CPU vs GPU node group) | Medio — afecta infra y costos | ⏳ Pendiente B4 |
| AD-007 | Mecanismo de re-ingesta (replace vs versioning) | Medio — integridad de datos | ⏳ Pendiente B3 |
| Q3 | Chart de Redis (Valkey vs community chart vs operator) | Medio — broker Arq + cache | ⏳ Pendiente B1 |
| Q4 | Imagen pgvector para CloudNativePG | Medio — bootstrap del Cluster | ⏳ Pendiente B1 |

---

## 10. Referencias

| Documento | Ubicación |
|-----------|-----------|
| PRD v1.0.0 | `docs/requirements/prd-knowledge-platform-v1.0.0.md` |
| RFC-001 MCP Server | `docs/requirements/rfc-001-knowledge-mcp.md` |
| Design Técnico B0 | `openspec/changes/archive/bloque-0-fundacion/design.md` |
| SDD Config | `openspec/config.yaml` |
| ADR-001 — Python+FastAPI | `docs/adr/ADR-001-python-fastapi-backend.md` |
| ADR-002 — JWT Redis blacklist (**superado**, ver el banner del encabezado) | `docs/adr/ADR-002-jwt-revocation-redis-blacklist.md` |
| ADR-003 — Config JSON Schema | `docs/adr/ADR-003-source-config-json-schema.md` |
| ADR-008 — Cola Arq | `docs/adr/ADR-008-queue-arq.md` |
| ADR-010 — GitLab CI | `docs/adr/ADR-010-cicd-gitlab-ci.md` |
| ADR-011 — CloudNativePG | `docs/adr/ADR-011-cloudnativepg-official-charts.md` |
| ADR-012 — uv | `docs/adr/ADR-012-package-manager-uv.md` |
| ADR-013 — Taskfile | `docs/adr/ADR-013-task-runner-taskfile.md` |
| ADR-014 — Monorepo | `docs/adr/ADR-014-monorepo-structure.md` |
| ADR-015 — K8s local | `docs/adr/ADR-015-local-k8s-docker-desktop-lens.md` |
| Convenciones de naming | `docs/conventions/naming.md` |
| Setup K8s local | `docs/setup/local-k8s.md` |
