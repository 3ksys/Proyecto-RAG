# Arquitectura del Sistema — Mobeats Knowledge Platform

| Campo | Valor |
|-------|-------|
| Versión | 0.1.0 |
| Fecha | 16 de abril de 2026 |
| Estado | Draft |
| Basado en | PRD v1.0.0 |

> Este documento describe la arquitectura del sistema desde una perspectiva de alto nivel. Es un documento vivo — se actualiza a medida que las decisiones de implementación se concretan.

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
        COGNITO["AWS Cognito\nUser Pools"]
        RBAC["RBAC Service\nNode.js"]
    end

    subgraph API["API Layer"]
        APIGW["API Gateway\n/api/v1/*"]
    end

    subgraph Processing["Procesamiento"]
        QUEUE["BullMQ\n+ Redis"]
        INGEST["Ingestion Workers"]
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
    RBAC --> COGNITO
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

| Componente | Tecnología | Responsabilidad |
|-----------|-----------|----------------|
| Identity Provider | AWS Cognito | Autenticación, user pools por organización, emisión de JWT |
| RBAC Service | Node.js | Validación de permisos por recurso antes de cada operación |

**Flujo de auth resumido:**
```
Cliente → Login con Cognito → JWT (RS256) con claims {org_id, project_ids[], roles}
        → Cada request incluye JWT en Authorization: Bearer
        → RBAC Service valida claims → autoriza o rechaza (403)
```

### 3.4 Capa de API

Punto de entrada unificado para todas las operaciones de la plataforma. Implementa los 4 endpoints del PRD v1.0.0 (`/query`, `/documents/generate`, `/projects/{id}/sources`, `/validate/test-case`).

- Errores en formato RFC 7807 (Problem Details)
- Todas las operaciones costosas son asincrónicas (BullMQ)
- Stateless — no almacena sesión, todo el estado viaja en el JWT

### 3.5 Capa de Procesamiento

| Componente | Tecnología | Responsabilidad |
|-----------|-----------|----------------|
| Queue | BullMQ + Redis | Cola de jobs async con retry automático y dead-letter queue |
| Ingestion Workers | — (*) | Descarga, parseo, chunking, coordinación del pipeline |
| Embedding Service | BGE-m3 vía Ollama | Vectorización de chunks en 768 dimensiones (multilingüe ES+EN) |
| RAG Engine | LangGraph | Grafo de estados para retrieval híbrido + generación |
| LLM | Claude API / Bedrock | Generación de respuestas y documentos |

> (*) El lenguaje de los workers no está definido — ver gaps del PRD.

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

    Connector->>API: POST /api/v1/projects/{id}/sources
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

```mermaid
sequenceDiagram
    participant User as Usuario
    participant App as Web App / Cliente
    participant Cognito as AWS Cognito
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
EKS Cluster (Multi-AZ)               AWS Cognito
  ├── Node Group: API                  └── User Pools por org
  │     └── API Gateway pods
  ├── Node Group: Workers
  │     ├── Ingestion Worker pods
  │     ├── Embedding Service pods (BGE-m3 + Ollama)
  │     └── Doc Gen Worker pods
  └── Node Group: AI / RAG
        └── RAG Engine pods (LangGraph)
              │
    ┌─────────┼─────────────────────────┐
    ▼         ▼                         ▼
RDS           ElastiCache               OpenSearch
PostgreSQL    Redis                     Domain (Multi-AZ)
+ pgvector    (BullMQ Queue)            (BM25 Index)
(Multi-AZ)    (Query Cache)
    │
    └── S3 (Raw Docs + Generated Docs)

Observabilidad:
  OpenTelemetry SDK (en todos los pods)
    ├──> SigNoz (APM — trazas, métricas, logs)
    └──> CloudWatch (métricas infra AWS)
```

### 6.2 Entornos

| Entorno | Escala | Propósito |
|---------|--------|-----------|
| `dev` | Mínima (Single-AZ, t3.medium) | Desarrollo local del equipo, feature branches. Auto-destroy fuera de horario. |
| `staging` | Media (Multi-AZ, t3.large) | QA automatizado, RAGAS + Playwright + k6, demos a cliente. |
| `prod` | Completa (Multi-AZ, m5.xlarge+, auto-scaling) | Producción. SLA 99.9%. Deploy blue-green. |

### 6.3 Equivalencias para desarrollo local

| AWS | Docker local |
|-----|-------------|
| RDS PostgreSQL + pgvector | `postgres:16` + extensión pgvector |
| ElastiCache Redis | `redis:7` |
| OpenSearch | `opensearchproject/opensearch:2` |
| S3 | MinIO (S3-compatible) |
| AWS Cognito | Keycloak |
| SigNoz (en EKS) | SigNoz Docker Compose |

```bash
# Levantar todo el stack local
docker compose up
# → PostgreSQL :5432, Redis :6379, OpenSearch :9200,
#   MinIO :9000, Keycloak :8080, SigNoz :3301
```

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

---

## 8. Pipeline CI/CD

```
git push → GitLab CI

Stage 1: BUILD
  ├── Docker build (multi-stage, imagen optimizada)
  └── Lint (sin warnings críticos)

Stage 2: UNIT TESTS
  └── Cobertura ≥ 80% en todos los servicios

Stage 3: INTEGRATION TESTS
  └── API contracts + connector tests

Stage 4: DEPLOY STAGING
  └── Helm upgrade en EKS staging
      └── Smoke test: GET /health de cada servicio → 200

Stage 5: QA GATE (los 3 en paralelo — cualquier falla bloquea)
  ├── RAGAS: Faithfulness ≥ 0.85, Relevancy ≥ 0.80,
  │          Precision ≥ 0.75, Recall ≥ 0.70
  ├── Playwright E2E: un flujo crítico por rol
  └── k6 load: P95 RAG < 2s @ 200 VUs, error rate < 1%

Stage 6: DEPLOY PROD (blue-green)
  ├── 10% tráfico → green
  ├── Health check OK → 50% tráfico → green
  ├── Health check OK → 100% tráfico → green
  └── Health check FAIL → rollback automático a blue (< 2 min)
```

---

## 9. Decisiones Arquitecturales Pendientes

Las siguientes decisiones estaban abiertas al momento de redactar este documento. Se resolverán antes de la implementación de cada fase.

| # | Decisión | Impacto | Estado |
|---|----------|---------|--------|
| AD-001 | Lenguaje del backend principal (API + workers) | Alto — define toda la codebase | ⏳ Pendiente |
| AD-002 | Mecanismo de revocación JWT en tiempo real | Alto — crítico para RBAC | ⏳ Pendiente |
| AD-003 | Schema `config` por tipo de fuente en `/sources` | Medio — bloquea conectores | ⏳ Pendiente |
| AD-004 | Modelo de reranking (cross-encoder vs re-scoring) | Medio — afecta calidad RAG | ⏳ Pendiente |
| AD-005 | Cálculo del campo `confidence` en respuesta query | Bajo — UX solamente | ⏳ Pendiente |
| AD-006 | Deployment de Whisper (CPU vs GPU node group) | Medio — afecta infra y costos | ⏳ Pendiente |
| AD-007 | Mecanismo de re-ingesta (replace vs versioning) | Medio — afecta integridad de datos | ⏳ Pendiente |

---

## 10. Referencias

| Documento | Ubicación |
|-----------|-----------|
| PRD v1.0.0 | `docs/requirements/prd-knowledge-platform-v1.0.0.md` |
| RFC-001 MCP Server | `docs/requirements/rfc-001-knowledge-mcp.md` |
| SDD Config | `openspec/config.yaml` |
