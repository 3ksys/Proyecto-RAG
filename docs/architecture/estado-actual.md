# Estado actual del proyecto — Mobeats Knowledge Base

| Campo | Valor |
|-------|-------|
| Versión | **0.8.0** (canónica: `apps/backend/pyproject.toml`) |
| Fecha | 2026-06-09 |
| Rama | `chore/local-run-backend` |
| Bloques entregados | **B0 → B6** (releases `v0.1.0`–`v0.7.0`) |
| Bloque en curso | **B7 — Observabilidad** (`[Unreleased]` en el CHANGELOG) |
| Próximo | **B8 — AWS / producción** (no iniciado) |

> Este documento describe **lo que existe y corre HOY**. La arquitectura objetivo (destino
> final cloud-agnostic) vive en [`mobeats-knowledgebase-architecture.md`](mobeats-knowledgebase-architecture.md).
> El detalle profundo del Bloque 3 (capas de defensa de un request) está en
> [`estado-actual-b3.md`](estado-actual-b3.md) y sigue siendo válido para esa capa.
>
> **Leyenda de estado:** ✅ real y funcionando · 🟡 en progreso / parcial · ⏳ no iniciado.

---

## 1. Resumen por bloque

| Bloque | Release | Estado | Qué entrega |
|--------|---------|--------|-------------|
| **B0 — Fundación** | `v0.1.0` | ✅ | Monorepo, esqueleto hexagonal, `uv` + `ruff` + `mypy` + `import-linter`, scaffold Helm umbrella, ADRs, roadmap |
| **B1 — Infra K8s** | `v0.2.0` | ✅ | Postgres 16 + pgvector (CloudNativePG), Valkey, OpenSearch single-node, MinIO + smoke test de conectividad |
| **B2 — Auth & RBAC** | `v0.3.0` | ✅ | Keycloak (OIDC), validación JWT/JWKS, RBAC por proyecto (5 roles), revocación JWT (Valkey, fail-closed), RLS multi-tenant |
| **B3 — API + Ingesta** | `v0.4.0` | ✅ | 4 endpoints REST con RFC 7807, cola **Arq** real, parsers PDF/DOCX/TXT, chunking, `StoragePort` (S3/MinIO), tablas `sources`/`chunks` con RLS, re-ingesta versionada |
| **B4 — Embeddings** | `v0.5.0` | ✅ | Embeddings **BGE-m3** vía Ollama (1024 dims), columna `vector(1024)` + índice HNSW, indexado **BM25** en OpenSearch (dual-write), `BgeTokenCounter` |
| **B5 — RAG Engine** | `v0.6.0` | ✅ | Grafo **LangGraph** de 5 nodos, retrieval híbrido (pgvector cosine + BM25) fusionado con **RRF**, generación con grounding vía **Claude**, `/query` + `/validate` reales, eval RAGAS offline |
| **B6 — Frontend** | `v0.7.0` | ✅ | SPA **Next.js 14**, OIDC PKCE (token en memoria), chat sobre `/query` con citas + confidence badge, gestión de fuentes, RBAC doble defensa, i18n es/en, E2E Playwright |
| **B7 — Observabilidad** | `Unreleased` | 🟡 | OTel Collector + **SigNoz** vía Helm, auto-instrumentación FastAPI/SQLAlchemy/Redis/httpx, spans custom en `ClaudeAdapter` y nodos RAG, gate de pureza OTel |
| **B8 — AWS / prod** | — | ⏳ | Provisioning Terraform, External Secrets, build/push de imágenes, deploy de app-pods, dashboards/alertas |

---

## 2. Qué corre hoy en local (Path A)

El camino de desarrollo actual es **Path A** ([`docs/setup/local-run-backend.md`](../setup/local-run-backend.md)):
los **data-services corren en Kubernetes** (Docker Desktop) y el **backend corre con `uvicorn` en
local** contra ellos vía `port-forward`.

> **Por qué Path A y no las app-pods del chart:** las deployments `api`/`worker`/`rag`/`frontend`
> del chart hoy quedan en `ImagePullBackOff` (imagen no buildeada) y `rag` en `CrashLoopBackOff`
> (`mobeats_kb.rag` no tiene `__main__.py`). Cerrar eso es el "local-run wiring" de **Path B / B8**.

### 2.1 Diagrama de runtime — Path A

```mermaid
graph TB
    Dev["👤 Dev (Windows 11)"]

    subgraph local["Procesos locales (uvicorn / node)"]
        API["FastAPI<br/>uvicorn :8000<br/>(task backend:dev)"]
        Worker["Arq worker<br/>(ingesta async)"]
        FE["Next.js dev :3000<br/>(opcional)"]
    end

    subgraph cluster["Docker Desktop K8s — ns mobeats-kb-local"]
        direction TB
        PG[("Postgres 16 + pgvector<br/>:5432 · CloudNativePG")]
        VK[("Valkey<br/>:6379 · blacklist + cola Arq")]
        OS[("OpenSearch<br/>:9200 · BM25")]
        MIN[("MinIO<br/>:9000/:9001 · S3 raw")]
        KC["Keycloak<br/>:8080 · OIDC IdP"]
        OL["Ollama<br/>:11434 · bge-m3"]
        OTC["OTel Collector :4317<br/>+ SigNoz (ClickHouse)"]
    end

    Dev --> API
    Dev --> FE
    FE --> API
    API -.->|"port-forward 5432"| PG
    API -.->|"6379"| VK
    API -.->|"9200"| OS
    API -.->|"9000"| MIN
    API -.->|"8080 (JWKS)"| KC
    API -.->|"11434 (embed)"| OL
    API -.->|"4317 (OTLP)"| OTC
    Worker -.-> PG & VK & OS & MIN & OL
    API -->|"LLM HTTPS"| Claude["Anthropic Claude<br/>(API externa)"]

    classDef proc fill:#cfe2ff,stroke:#0d6efd,color:#000
    classDef store fill:#d4edda,stroke:#28a745,color:#000
    classDef ext fill:#fff3cd,stroke:#ffc107,color:#000
    class API,Worker,FE proc
    class PG,VK,OS,MIN,KC,OL,OTC store
    class Claude ext
```

- **Único servicio externo a la red local:** la API de **Anthropic Claude** (generación LLM).
  Todo lo demás corre en el cluster local.
- **`task up`** levanta el perfil **full** (incluye Keycloak + Ollama + SigNoz). `task up:minimal`
  es el perfil RAM-restringido (sin Keycloak, sin Ollama, sin SigNoz) → no sirve para el flujo RAG.

### 2.2 Componentes del cluster local (perfil `full` — `values-local.yaml`)

| Servicio | Chart / imagen | Service in-cluster | Estado | Bloque |
|----------|----------------|--------------------|--------|--------|
| Postgres 16 + pgvector | CloudNativePG `ghcr.io/cloudnative-pg/postgresql:16` | `mobeats-kb-postgres-rw:5432` | ✅ | B1 |
| Valkey (Redis-protocol) | `valkey-io/valkey-helm` | `mobeats-kb-valkey:6379` | ✅ | B1 |
| OpenSearch (single-node) | chart oficial OpenSearch | `opensearch-cluster-master:9200` | ✅ | B1 |
| MinIO (standalone) | chart oficial MinIO | `mobeats-kb-minio:9000/9001` | ✅ | B1 |
| Keycloak (IdP) | imagen oficial `quay.io/keycloak/keycloak:26.5.0` | `mobeats-kb-keycloak:8080` | ✅ | B2 |
| Ollama (embeddings) | `ollama/ollama:0.6.5` (bge-m3) | `mobeats-kb-ollama:11434` | ✅ | B4 |
| OTel Collector | `otel/opentelemetry-collector-contrib:0.115.0` | `mobeats-kb-otel-collector:4317` | 🟡 B7 | B7 |
| SigNoz (APM) | subchart SigNoz `v0.127.1` (ClickHouse) | UI vía port-forward | 🟡 B7 | B7 |
| **app-pods** (`api`/`worker`/`rag`/`frontend`) | imagen propia (no buildeada) | — | ⏳ Path B/B8 | — |

> **Swap local↔AWS:** se hace **solo cambiando el archivo de values de Helm**. `values-local.yaml`
> usa servicios in-cluster; `values-aws.yaml` apunta a servicios gestionados (RDS, ElastiCache,
> OpenSearch Service, S3, Cognito). Los nombres de Secret y los puertos son idénticos → los
> workloads no cambian.

---

## 3. Arquitectura hexagonal — capas reales

```mermaid
flowchart LR
    subgraph driving["Driving (entrada)"]
        API["api/<br/>FastAPI · routers · middleware"]
        FE2["apps/frontend/<br/>Next.js 14 SPA"]
    end

    subgraph core["Núcleo (puro — sin SDKs externos)"]
        APP["application/<br/>use_cases · services (rbac, chunking)"]
        RAG["rag/<br/>grafo LangGraph · 5 nodos"]
        PORTS["ports/<br/>11 interfaces ABC"]
        DOM["domain/<br/>entities · value_objects"]
    end

    subgraph driven["Driven (salida) — infrastructure/adapters"]
        AUTH["OIDCAuthAdapter · ValkeyBlacklistAdapter"]
        QUEUE["ArqQueueAdapter"]
        STORE["S3Adapter (MinIO/S3)"]
        EMB["OllamaEmbeddingAdapter"]
        SRCH["OpenSearchSearchAdapter (BM25)"]
        RET["PgVectorRetrievalAdapter (cosine)"]
        LLM["ClaudeAdapter"]
        PERS["persistence/postgres · RLS · GUC"]
    end

    FE2 -->|HTTPS + CORS| API
    API --> APP
    API --> RAG
    APP --> PORTS
    RAG --> PORTS
    APP --> DOM
    AUTH & QUEUE & STORE & EMB & SRCH & RET & LLM & PERS -->|implementan| PORTS

    classDef hot fill:#cfe2ff,stroke:#0d6efd,color:#000
    classDef pure fill:#e2e3e5,stroke:#6c757d,color:#000
    class API,FE2,AUTH,QUEUE,STORE,EMB,SRCH,RET,LLM,PERS hot
    class APP,RAG,PORTS,DOM pure
```

Flecha clave: **`adapters --|implementan|--> ports`**. La infraestructura apunta HACIA ADENTRO.
Es la **D** de SOLID (Inversión de Dependencias): el núcleo no sabe en qué nube corre, por eso
`MinIO ↔ S3`, `Valkey ↔ ElastiCache`, `Keycloak ↔ Cognito` o `Ollama local ↔ Ollama gestionado`
son un cambio de adapter/config, no una reescritura. Tres contratos `import-linter` (KEPT) y un
test AST de pureza OTel custodian esta frontera.

### Puertos y adapters (B0 → B7)

| Puerto | Adapter real | SDK confinado | Bloque |
|--------|--------------|---------------|--------|
| `AuthPort` | `OIDCAuthAdapter` (JWKS, allowlist RS256) | `python-jose` | B2 |
| `BlacklistPort` | `ValkeyBlacklistAdapter` (TTL, fail-closed) | `redis` | B2 |
| `QueuePort` | `ArqQueueAdapter` (retry, dead-letter, tenant en payload) | `arq` | B3 |
| `StoragePort` | `S3Adapter` (`put/get/delete`) | `aioboto3` | B3 |
| `EmbeddingPort` | `OllamaEmbeddingAdapter` (bge-m3, dim 1024) | `httpx` | B4 |
| `SearchPort` | `OpenSearchSearchAdapter` (BM25, dual-write) | `opensearch-py` | B4 |
| `RetrievalPort` | `PgVectorRetrievalAdapter` (cosine `<=>`) | SQLAlchemy | B5 |
| `LLMPort` | `ClaudeAdapter` (`generate` + `generate_tool`, prompt caching) | `anthropic` | B5 |
| `ChunkRepositoryPort` / `SourceRepositoryPort` | adapters SQLAlchemy (RLS vía GUC) | SQLAlchemy | B3 |

---

## 4. Flujo RAG end-to-end — `POST /query` (B5, funcionando)

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente (FE / curl)
    participant API as FastAPI router /query
    participant Auth as OIDC + RBAC (B2)
    participant Graph as Grafo LangGraph (rag/)
    participant Emb as Ollama (bge-m3)
    participant PG as pgvector (cosine)
    participant OS as OpenSearch (BM25)
    participant LLM as Claude

    C->>API: POST /query {project_id, question, top_k} + Bearer JWT
    API->>Auth: verify_token + authorize(READ, project_id)
    Note over Auth: 401 sin token · 403 sin permiso · set_tenant_guc(org_id)
    API->>Graph: build_graph(...).ainvoke(state)
    Graph->>Graph: query_analyzer (intent + filtros, generate_tool)
    Graph->>Emb: embed(question) → vector(1024)
    par Retrieval híbrido (asyncio.gather)
        Graph->>PG: cosine top_k (RLS por GUC)
        Graph->>OS: BM25 top_k
    end
    Graph->>Graph: reranker RRF (k=60) + confidence
    Graph->>LLM: generator (grounding estricto, citas)
    LLM-->>Graph: answer + sources[]
    Graph-->>API: {answer, sources, confidence, status:"ok"}
    API-->>C: 200 OK
```

- Con la **DB vacía** responde `200` con `confidence: 0.0` y `sources: []` (no-hits) — confirma que
  auth + RBAC + grafo RAG + Ollama/OpenSearch/Postgres están cableados.
- El `org_id`/`project_id` para RLS y spans **siempre sale de los Claims del JWT**, nunca del body.

---

## 5. Endpoints disponibles

| Endpoint | Método | OK | RBAC | Estado |
|----------|--------|----|------|--------|
| `/health` | GET | 200 | público | ✅ |
| `/projects/{id}/sources` | POST | 201 | `WRITE` | ✅ (persiste `Source` + encola ingesta Arq real) |
| `/query` | POST | 200 | `READ` | ✅ (grafo RAG completo) |
| `/validate/test-case` | POST | 200 | `WRITE` | ✅ (validación vía LLM) |
| `/documents/generate` | POST | 202 | `WRITE` | 🟡 contrato OK (202 + `job_id`); generación diferida |

Todos los errores en formato **RFC 7807** (`application/problem+json`) con whitelist anti-leak.

---

## 6. Calidad y testing

- **Strict TDD** en todos los bloques. Cobertura de módulos por bloque ≥ 90% (frontend Vitest ≥ 80%).
- Tests de integración con **testcontainers** (Postgres+pgvector, OpenSearch, Ollama fake, MinIO).
- **E2E backend**: flujo HTTP real → RBAC → cola → worker → chunks bajo RLS, con aislamiento cross-tenant.
- **E2E frontend**: 13 escenarios Playwright (prod build, OIDC mock).
- **Gates de arquitectura**: `import-linter` (3 contratos KEPT) + `test_otel_purity.py` (AST-walk
  que confina el SDK de OTel fuera de las capas puras).
- **36 ADRs** documentando cada decisión ([`docs/adr/`](../adr/)).

---

## 7. Qué NO funciona / pendiente

| Ítem | Estado | Dónde se cierra |
|------|--------|-----------------|
| App-pods del chart (`api`/`worker`/`rag`/`frontend`) en cluster | ⏳ `ImagePullBackOff` / `CrashLoop` | Path B / B8 (build+push de imagen, `rag/__main__.py`, inyección de env/secret) |
| Generación de documentos (`/documents/generate` real + UI) | 🟡 solo contrato | B6.5 diferido |
| `rag.faithfulness_score` en runtime | 🟡 null | RAGAS es offline-only; eval async en B8 |
| OTel en el frontend + dashboards/alertas SigNoz | ⏳ | B7.4 / B7.5 diferido a B8 |
| Upload del raw a storage (conectores google_drive/openproject) | ⏳ | asume raw ya en `mobeats-kb-raw` |
| Transcripción `transcript`/`video` (Whisper) | ⏳ `pending_transcription` | G7 |
| Provisioning AWS (Terraform, External Secrets, EKS) | ⏳ | B8 |

---

## 8. Cómo levantarlo (resumen)

```bash
task context          # contexto docker-desktop
task up               # perfil full: data-services + Keycloak + Ollama + SigNoz
task pf:postgres      # + pf:valkey pf:opensearch pf:minio pf:keycloak pf:ollama
kubectl exec -it deploy/mobeats-kb-ollama -n mobeats-kb-local -- ollama pull bge-m3
# crear apps/backend/.env (ver docs/setup/local-run-backend.md §5)
task backend:migrate  # alembic upgrade head (B2 RLS + B3 sources/chunks + B4 HNSW)
task backend:dev      # uvicorn :8000 — OpenAPI en /docs
```

Guía completa: [`docs/setup/local-run-backend.md`](../setup/local-run-backend.md) ·
cluster local: [`docs/setup/local-k8s.md`](../setup/local-k8s.md).
