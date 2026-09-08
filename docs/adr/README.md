# docs/adr — Architecture Decision Records

Este directorio contiene los ADRs del proyecto Mobeats Knowledge Base.

## Formato

Cada ADR sigue el patrón: `ADR-NNN-slug.md`

Las secciones obligatorias son:
- `## Estado`
- `## Contexto`
- `## Decisión`
- `## Consecuencias`
- `## Alternativas descartadas`

### Valores válidos de `## Estado`

Los define normativamente `openspec/specs/adrs-docs/spec.md` (requirement
`adr-estado-decidido`), y son **solamente** tres:

- `Decidido` — el valor por defecto de este repo.
- `Accepted` — admitido como sinónimo por la spec; hoy no lo usa ningún ADR.
- `Obsoleto (superseded by ADR-NNN)` — estado terminal, y el `ADR-NNN` citado MUST existir
  como archivo en este mismo directorio.

`Propuesto`, `En revisión` y `Deprecado` están **prohibidos**: una decisión no se documenta
como propuesta, se documenta cuando ya está decidida, y se retira marcándola `Obsoleto`.

## Un ADR es un registro, no un documento de estado

**No se reescribe una decisión porque después se haya revertido** — eso destruye el registro.
Cuando un cambio posterior invalida o modifica una decisión:

1. Se agrega una fila de metadata (`Supersede`, `Superseded por`, o `Enmendado por`) con la fecha
   y el cambio responsable.
2. Se agrega una **nota fechada** dentro de la cláusula afectada, apuntando hacia adelante.
3. **El texto original de la `## Decisión` se deja intacto.**

Ejemplos de referencia en este directorio: `ADR-038` (nota de enmienda a nivel cláusula),
`ADR-002` (supersesión completa) y `ADR-010` (una parte de la decisión que nunca se implementó).

## Numeración

Se conservan los IDs del roadmap donde existen (ADR-001, 002, 003, 008, 010) y se numeran las
nuevas decisiones desde ADR-011 en adelante.

Por eso **los huecos 004–007 y 009 son deliberados**, no ADRs perdidos: esos IDs de roadmap
nunca se convirtieron en un ADR de este directorio. La secuencia 011–038 es contigua y sin
duplicados.

## Índice

| ADR | Título | Estado |
|-----|--------|--------|
| [001](ADR-001-python-fastapi-backend.md) | Backend: Python + FastAPI | Decidido |
| [002](ADR-002-jwt-revocation-redis-blacklist.md) | Revocación de JWT: blacklist en Redis + tokens de vida corta | Obsoleto (superseded by ADR-038) |
| [003](ADR-003-source-config-json-schema.md) | Schema de configuración por tipo de fuente: JSON Schema | Decidido |
| [008](ADR-008-queue-arq.md) | Cola de tareas: Arq | Decidido |
| [010](ADR-010-cicd-gitlab-ci.md) | CI/CD: GitLab CI | Decidido — con una parte NO implementada |
| [011](ADR-011-cloudnativepg-official-charts.md) | Postgres+pgvector con CloudNativePG y charts oficiales | Decidido |
| [012](ADR-012-package-manager-uv.md) | Gestor de paquetes Python: uv | Decidido |
| [013](ADR-013-task-runner-taskfile.md) | Task runner: Taskfile (go-task) | Decidido |
| [014](ADR-014-monorepo-structure.md) | Topología del repositorio: Monorepo | Decidido |
| [015](ADR-015-local-k8s-docker-desktop-lens.md) | Kubernetes local: Docker Desktop K8s + Lens | Decidido |
| [016](ADR-016-valkey-redis-protocol-store.md) | Redis-compatible store: Valkey (no Bitnami Redis) | Decidido |
| [017](ADR-017-operand-image-pgvector-postinitsql.md) | Imagen Postgres+pgvector: operand image community CNPG + postInitApplicationSQL | Decidido |
| [018](ADR-018-keycloak-official-chart.md) | Keycloak vía imagen oficial (no Bitnami, no codecentric, no Operator) | Decidido |
| [019](ADR-019-arq-worker-config-deadletter.md) | Worker Arq: retry, dead-letter explícito y tenant en el payload | Decidido |
| [020](ADR-020-document-parsers-interface.md) | Parsers de documentos: interfaz `Parser` por formato + `ParserFactory` | Decidido |
| [021](ADR-021-reingestion-versioning-soft-delete.md) | Re-ingesta: versioning de chunks + soft-delete | Decidido |
| [022](ADR-022-embedding-model-bge-m3-1024-hnsw.md) | Embeddings: BGE-m3 (1024 dims) + columna `vector(1024)` + índice HNSW | Decidido |
| [023](ADR-023-ollama-embedding-adapter.md) | Embeddings vía Ollama HTTP (`/api/embed`) detrás de `EmbeddingPort` | Decidido |
| [024](ADR-024-opensearch-bm25-dual-write-consistency.md) | Indexado BM25 en OpenSearch + consistencia del dual-write PG↔OpenSearch | Decidido |
| [025](ADR-025-bge-token-counter-infra.md) | `BgeTokenCounter` (tokenizer real de BGE-m3) en infraestructura | Decidido |
| [026](ADR-026-llm-port-claude-adapter.md) | `LLMPort` + `ClaudeAdapter` en infraestructura | Decidido |
| [027](ADR-027-retrieval-port-pgvector-cosine.md) | `RetrievalPort` + `PgVectorRetrievalAdapter` (cosine pgvector) | Decidido |
| [028](ADR-028-rrf-reranking.md) | RRF (Reciprocal Rank Fusion) para reranking híbrido (AD-004) | Decidido |
| [029](ADR-029-confidence-rrf-heuristic.md) | Confidence: heurística derivada de scores RRF (AD-005) | Decidido |
| [030](ADR-030-langgraph-rag-graph.md) | LangGraph `StateGraph` para orquestar el pipeline RAG | Decidido |
| [031](ADR-031-frontend-stack-nextjs14.md) | Stack frontend: Next.js 14 App Router + TailwindCSS + Zustand + TanStack Query + Vitest+RTL + Playwright + next-intl | Decidido |
| [032](ADR-032-oidc-pkce-token-in-memory.md) | OIDC Authorization Code + PKCE: token en memoria + sessionStorage, NUNCA localStorage | Decidido |
| [033](ADR-033-frontend-architectural-boundary.md) | Frontera arquitectónica del frontend: atomic design + lib/api + lib/auth + ESLint no-restricted-imports + useCan | Decidido |
| [034](ADR-034-cors-backend-for-frontend.md) | CORS en el backend: CORSMiddleware + NEXT_PUBLIC_* como build-args | Decidido |
| [035](ADR-035-signoz-otel-collector-local-deploy.md) | Deploy local de SigNoz (subchart) + OTel Collector standalone con doble toggle | Decidido |
| [036](ADR-036-otel-instrumentation-rag-purity.md) | Frontera de instrumentación OTel: spans inline + pureza hexagonal con test de pureza custom | Decidido |
| [037](ADR-037-iac-terraform-stack-strategy.md) | Organización del Terraform (B8): stacks aislados en monorepo, entornos por workspace, red por remote_state | Decidido |
| [038](ADR-038-google-idp-and-revocation-by-user-status.md) | Google como IdP y revocación por estado de usuario (supersede ADR-002) | Decidido |
| [039](ADR-039-bedrock-como-proveedor-de-llm-y-embeddings-en-dev.md) | Amazon Bedrock como proveedor de LLM y embeddings en dev/cloud (enmienda 022/023/026 en su cláusula de despliegue) | Decidido |
| [040](ADR-040-rename-projects-a-collections-y-role-a-level.md) | `projects` pasa a `collections` y `role` pasa a `level`, para liberar los dos nombres que el requerimiento MVP1 necesita | Decidido — con Enmiendas 1 y 2. **La mitad de base de datos ya se ejecuto**: lo que queda (identificador Python y ruta HTTP) NO es carril Grande |

Total: **35 ADRs**.

> Este índice se mantiene a mano. Si agregás un ADR, agregalo también acá — un índice
> incompleto es peor que ninguno, porque se lee como si fuera exhaustivo.
