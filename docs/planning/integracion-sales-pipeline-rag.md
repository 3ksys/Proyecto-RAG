# Integración del Sales Pipeline con el RAG del Knowledge Base

> Fuente: documento técnico interno "Pipeline de ingesta y retrieval RAG" del **Mobeats Proposal
> Engine** (snapshot junio 2026) + diagrama de secuencia de ingesta, analizados 2026-08-11.
> Todas las afirmaciones sobre **este** repo fueron verificadas contra el código en la release
> **v0.11.0** y están citadas con path. Las afirmaciones sobre el Sales Pipeline provienen del
> documento compartido y están citadas por sección (§).
>
> **Aclaración de alcance:** el documento fuente describe **otro sistema**, no este repo.
> Ver §1.

## 0. Resumen ejecutivo

El **Sales Pipeline** (Mobeats Proposal Engine) es un producto separado cuyo RAG propio no escala.
La jugada comercial es vendérselo a **Tekiio**, que ya usa el RAG de este repo, reutilizando el
Knowledge Base como **único backend de retrieval** y dando de baja el RAG propio del Sales Pipeline.

**Veredicto: viable, pero no en la capa vectorial.** La integración tiene que ocurrir en la capa de
API/tool: entra texto, salen chunks, y cada sistema embebe con su propio modelo. Hay **11 ítems de
código** y **3 decisiones** pendientes; el camino crítico es `SP-1 → SP-2 → SP-3 → SP-4`.

El ítem `SP-1` no es de esfuerzo sino de **confidencialidad**: sin filtro por documento, los chunks
del RFP de un cliente de Tekiio se mezclan en la propuesta de otro.

## 1. Los dos sistemas no son el mismo

| | Sales Pipeline (Proposal Engine) | Knowledge Base (este repo) |
| --- | --- | --- |
| Stack | Node/Fastify 4 + `agents-py` (13 agentes) | Python hexagonal (FastAPI + LangGraph) |
| Store vectorial | Qdrant `mobeats_chunks` (ECS Fargate) | **pgvector** (columna de `chunks`) |
| Búsqueda léxica | ✗ no tiene | OpenSearch BM25, fusión **RRF** |
| Embeddings | Voyage `voyage-3` → fallback Titan v2 (1024) | bge-m3 / Cohere Embed Multilingual v3 (1024) |
| Cola | BullMQ / Redis ElastiCache | Arq / Valkey |
| Auth | Cognito **M2M** (`client_credentials`) vía MCP Gateway | Cognito **ID token** de usuario (Pre-Token Lambda) |
| Scoping | `opportunity_id` (filtro obligatorio en toda query) | `org_id` (RLS por GUC) + `project_id` |
| Source of truth | PostgreSQL (ADR-017 de ese repo); Qdrant es índice reconstruible | PostgreSQL; el vector vive en la misma fila |

**Los vectores NO son intercambiables.** Que ambos usen 1024 dimensiones es coincidencia:
bge-m3/Cohere y voyage-3/Titan producen **espacios vectoriales distintos**. Un vector de Voyage
consultado contra el índice HNSW de pgvector devuelve ruido, no resultados degradados. Cualquier
diseño que proponga compartir la colección o "apuntar Qdrant a pgvector" es inviable por definición.

**Los corpus son complementarios, no solapados**: el Sales Pipeline indexa documentos del cliente por
oportunidad (RFPs, pliegos); el KB indexa conocimiento corporativo. Federarlos suma señal real.

## 2. Forma de integración recomendada

El KB **no debe aprender qué es una "oportunidad"**. El Sales Pipeline ya sabe qué documentos
pertenecen a cada oportunidad, así que le pasa al KB una **lista de `source_ids`** como filtro. El KB
sigue siendo un KB genérico y no incorpora conceptos de dominio ajenos.

```
Sales Pipeline (MCP Gateway)                  Knowledge Base (este repo)
  Extractor        ──full-text──►   GET  /projects/{id}/sources/text?source_ids=...
  8 agentes RAG    ──chunks────►    POST /retrieve  {q, source_ids[], top_k}
  upload de docs   ──proxy─────►    POST /projects/{id}/sources  (worker Arq existente)
```

Del Sales Pipeline se **dan de baja**: la tabla `document_chunks`, Qdrant, el worker
`document-processor`, `qdrant.service`, los 3 endpoints `/admin/qdrant/*` y el panel `/admin/rag`.
Su tabla `documents` sobrevive solo como metadata de negocio (`opportunity_id ↔ source_id`).
Eso es lo que se vende: **menos superficie operativa**, no más.

### Tenancy: por qué no mapear oportunidad → project

| Opción | Veredicto |
| --- | --- |
| Cada oportunidad es un `project` del KB | **Descartada.** Los `project_ids` viven en los claims del JWT de Cognito: cada oportunidad nueva exigiría tocar claims y el token crece sin techo. Es exactamente el tipo de no-escalabilidad del que se quiere salir |
| Un `project` `sales-pipeline` + filtro por `source_ids` | **Elegida.** Requiere `SP-1`, y ese cambio se paga una vez y también habilita el Grounding-scope (Phase 4) pendiente |

## 3. Comparativa de ingesta

### 3.1 Flujo paso a paso

| Etapa | Sales Pipeline | Knowledge Base |
| --- | --- | --- |
| Entrada | `POST /opportunities/:id/documents` — **multipart**, allowlist de 11 MIME, guard 100 MiB, sanitize NFD del filename (§2.1) | `POST /projects/{id}/sources` — **JSON**; el objeto ya debe estar en S3/MinIO (`storage_key`) — `api/routers/sources.py:70-90` |
| Auth | `verifyToken` (JWT usuario) + `checkOpportunityAccess` (RBAC team-scoped, ADR-026) | `require(Action.WRITE)` sobre claims + **RLS por GUC**; `org_id` **siempre** de los claims, nunca del body |
| Storage | Supabase bucket `documents`, path `opportunities/<id>/<ts>-<file>`, `ensureBucketExists` self-heal | S3/MinIO `mobeats-kb-raw`; reescribe copia canónica en `{org_id}/{source_id}/{filename}` **antes** de parsear — `ingest_document.py:136-143` |
| Fila DB | `INSERT documents status='pending'` y encola | `INSERT sources` en **transacción propia commiteada** antes de encolar, por el FK `chunks(source_id, org_id) → sources` |
| Parse | pdf-parse · mammoth · jszip+regex (PPTX) · SheetJS (XLSX, cap 10K filas) · **Bedrock vision** (imágenes) | pypdf · python-docx · charset-normalizer. `transcript`/`video` → `pending_transcription`, sin parsear |
| Chunking | 512 tokens / **64** overlap · js-tiktoken (gpt-4o) · recursive char splitter | 512 tokens / **~51 (10 %)** overlap · `BgeTokenCounter` · snapping por palabra — `application/services/chunking.py:90-104` |
| Embeddings | Voyage v3 (batch 64) → fallback Titan v2 (batch 1) | `embed_batch` con `zip(..., strict=True)`: si un adapter rompe el 1:1 falla explícito en vez de truncar |
| Persistencia | `DELETE chunks WHERE document_id` → `INSERT` batches 500 → **Qdrant upsert** batches 100 | soft-delete + `bump_source_version` → `persist_chunks(version=N)`; **el vector es una columna de la misma fila** |
| Índice léxico | ✗ | OpenSearch BM25 con `doc_id = chunk.id` + `delete_by_term(source_id)` previo |
| Cierre | `UPDATE processed, chunk_count=N` | `UPDATE status='completed'` |

### 3.2 Config del worker

| | Sales Pipeline (§2.2) | Knowledge Base (`queue/worker_settings.py`) |
| --- | --- | --- |
| Concurrencia | **3** simultáneos + limiter 10 jobs/min | **`max_jobs=1`** — un documento a la vez, deliberado (CPU completo para bge-m3) |
| Reintentos | `attempts: 3`, backoff exponencial 5 s | `max_tries=4`, `retry_jobs=True` |
| Timeout | — | `job_timeout=1800` (30 min) |
| Fallo terminal | `removeOnFail: 5000` en Redis | dead-letter a la lista `arq:dead-letter`, deduplicado, con log ERROR si la propia escritura del dead-letter falla |
| Prefix obligatorio | `{mobeats}` (hash slot de cluster) | — |

> Deuda menor detectada: el docstring de `WorkerSettings` dice `job_timeout = 300`, el campo real es
> `1800`. Corregir el docstring.

### 3.3 Las cinco diferencias que importan

1. **Idempotencia — gana el KB, claro.** En el Sales Pipeline el point ID de Qdrant es
   `randomUUID()`: un job que falla *después* del upsert y reintenta **duplica puntos** (§8.3, pain
   point admitido en el documento fuente). En el KB el vector es una columna de `chunks`, en la misma
   transacción que el texto: no existe store vectorial separado que pueda duplicarse. Lo único que
   puede desincronizarse es BM25, y ahí el `doc_id` es determinístico más un barrido
   `delete_by_term(source_id)`.

2. **Versionado — gana el KB, y no es un detalle.** El Sales Pipeline hace `DELETE` duro de los
   chunks antes de reinsertar: si una re-ingesta sale peor que la anterior **no hay vuelta atrás**
   (solo sobrevive el archivo crudo en Storage). El KB hace soft-delete (`deleted_at`) +
   `bump_source_version` en la misma transacción — queda trazabilidad y la versión anterior es
   recuperable (`ingest_document.py:208-223`).

3. **Throughput — pierde el KB, hoy.** `max_jobs=1` contra 3 concurrentes. Con 50 documentos, el KB
   los procesa de uno en uno con techo de 30 min cada uno. La razón está documentada (embeddings con
   bge-m3 en CPU) y en AWS con Bedrock se cae casi entera, pero el valor sigue en 1.
   Es `SP-8`: config + medición, no arquitectura.

4. **Degradación — gana el KB en diseño, pierde en visibilidad.** Con Qdrant caído, el Sales Pipeline
   reintenta 3 veces y marca el documento `failed`, dejando chunks en PG sin índice (§8.1). El KB
   trata BM25 como **best-effort**: loguea warning, la source queda `completed` y el retrieval degrada
   a semantic-only (`ingest_document.py:236-267`). Mejor comportamiento — salvo que con **OTel apagado
   en todos los entornos** nadie se entera: un corpus indexado a medias se ve idéntico a uno sano.
   Es `SP-9`.

5. **Tooling de reconciliación — la regresión operativa más grande.** El Sales Pipeline trae 4
   endpoints admin (`status` con `pgCount` vs `qdrantCount`, `reindex-all`, `purge`, reindex por
   oportunidad) **más panel de UI** (§7). El KB tiene solo un backfill por CLI, y su manifiesto de Job
   de K8s fue borrado en el commit de release `0.11.0`. Atenuante fuerte: el KB necesita muchísima
   menos reconciliación porque los vectores no se dual-escriben. Es `SP-10`.

## 4. Backlog de integración

Numeración `SP-n` propia para no colisionar con los `BB-n` del relevamiento de casos de uso
(ver §5). Esfuerzo en la misma escala que el resto de `docs/planning`: S / M / L.

### 4.1 Bloqueantes — sin esto no hay integración

| ID | Ítem | Esf. | Dónde cae |
| --- | --- | --- | --- |
| **SP-1** | **Filtro por `source_ids` en el retrieval** | M | Firma de `RetrievalPort.semantic_search` + SQL de pgvector (hoy filtra solo `project_id`, `retrieval_adapter.py:44-52`) + `filters` de OpenSearch (ya lo soporta) + `RetrievedChunk` (hoy expone `source_url` pero **no** `source_id`, `retrieval_port.py:26-44`) |
| **SP-2** | **`POST /retrieve` retrieve-only** | S | Use case + router. Corta el grafo después de `retriever` + RRF, sin pagar la generación con Haiku. Cero adapters nuevos |
| **SP-3** | **Texto completo por `source_ids`** | S | Método de lectura de chunks ordenados por `chunk_index` (hoy `ChunkRepositoryPort` es deliberadamente pure-write por ISP; evaluar extender `ChunkIndexReaderPort` de v0.11.0) + router. **Es la mitad de lectura de BB8** — ver §5 |
| **SP-4** | **Auth M2M** | M | Adapter nuevo detrás de `AuthPort` + registro de service accounts (`client_id → org_id + project_ids + rol`), con app client M2M **en el pool del KB** |

**Por qué `SP-1` es primero y es de confidencialidad, no de calidad.** El Sales Pipeline exige
`opportunity_id` como filtro en **toda** query a Qdrant. El KB hoy filtra solo `project_id` (más
`org_id` por RLS). Sin `SP-1`, los chunks del RFP del cliente A aparecen en la propuesta del cliente
B. No se puede diferir a una fase 2, y `SP-2`/`SP-3` dependen de él.

**Por qué `SP-4` no se resuelve con el token que ya existe.** `oidc_adapter.py:66-67` exige los
claims estándar `(exp, iss, aud, sub, jti)` más el custom `org_id`, y `application/services/rbac.py:69`
exige que el `project_id` esté dentro de `claims.project_ids`. Un token `client_credentials` **no trae
ningún custom claim** (el Pre-Token Lambda no se dispara en ese flow) y el Sales Pipeline vive en
**otro user pool** (su ADR-029), o sea otro `iss` y otro `aud`. Recomendación: app client M2M en el
pool del KB, **no** aceptar el issuer ajeno — confiar en claims emitidos por un pool que no
controlamos es una frontera de seguridad que no conviene cruzar.

### 4.2 Necesarios para no romperse en producción

| ID | Ítem | Esf. | Detalle |
| --- | --- | --- | --- |
| **SP-5** | Señal de fin de ingesta | S | Hay 7 endpoints y **ninguno es `GET /sources/{id}`**. `SourceSummary` sí trae `status` + `chunk_count`, así que se puede pollear la lista completa — pero el DAG del Sales Pipeline no arranca el Extractor hasta que la source esté `completed`. Mínimo: `GET /sources/{id}`. Correcto: webhook/callback |
| **SP-6** | Idempotencia en el alta de source | S | `source_id = str(uuid.uuid4())` server-side, sin idempotency key (`sources.py:118`). **Un consumidor máquina reintenta por definición**: un timeout de red sobre una request que sí se procesó deja una source duplicada y chunks duplicados que después contaminan el retrieval. Aceptar `external_id` / `Idempotency-Key` |
| **SP-7** | Rate limiting por service account | S | No hay middleware de rate limit, solo CORS (`api/main.py:84`). Ocho agentes × 3 queries, concurrentes, sin techo, contra el mismo embedder y el mismo pgvector que usa Tekiio interactivo desde el chat |
| **SP-8** | `max_jobs > 1` | S | Throughput de ingesta batch. Ver §3.3 punto 3 |
| **SP-9** | Observabilidad del consumidor máquina | M | OTel apagado en todos los entornos y la degradación de BM25 es solo un warning en log. Mínimo: exponer `lexical_degraded` en la respuesta de `/retrieve` para que el llamador lo vea |
| **SP-10** | Superficie de estado/reindex del índice | M | Reemplazo del panel admin del Sales Pipeline + recrear el manifiesto del Job de backfill borrado en el release `0.11.0` |
| **SP-11** | Cost tracking de embeddings en ingesta | S | El KB cobra solo generación (`application/services/pricing`). El Sales Pipeline persiste `embedding_costs` por ingesta (su ADR-022). Si el corpus de Tekiio crece con documentos del Sales Pipeline, hoy nadie ve ese costo |

`SP-5`, `SP-6` y `SP-7` son los que se suelen dejar para después y son exactamente los que fallan el
primer día de producción con un cliente pago.

### 4.3 Decisiones previas a estimar

| Decisión | Estado | Impacto |
| --- | --- | --- |
| **Formatos: 11 → 3** | ⏳ **abierta** — pregunta hecha al equipo, sin responder | El Sales Pipeline parsea 11 MIME (incl. PPTX, XLSX/XLS, MD, JSON, imágenes con OCR vía Bedrock vision); el KB parsea **3**: `application/pdf`, DOCX, `text/plain` (`parsers/parser_factory.py:53-58`), y no hay OCR de PDFs escaneados. Si Tekiio sube un PPTX o un XLSX —formatos normales en un pliego— hoy se rechaza. O se portan los parsers (son adapters detrás de la misma interfaz `Parser`: trabajo, no arquitectura) o se acuerda el recorte por escrito. **Es la mayor incógnita de esfuerzo del backlog** |
| **Quién hace el upload multipart** | ⏳ abierta | Recomendado: el Sales Pipeline sube a S3 y solo llama al KB → **cero cambios en el KB**. Alternativa: el KB crece un endpoint multipart con guard de tamaño |
| **Dónde vive `opportunity_id → source_ids`** | ✅ decidida | En el Sales Pipeline. El KB no aprende qué es una oportunidad |

## 5. Cruce con el relevamiento de casos de uso

Este trabajo **se solapa con bloqueantes ya identificados** en
[`use-cases/02-comercial-preventa-marketing.md`](./use-cases/02-comercial-preventa-marketing.md).
No hay que resolverlos dos veces:

| Bloqueante existente | Relación con este backlog |
| --- | --- |
| **BB8** — procesamiento de documento COMPLETO (método de lectura para traer todos los chunks de un `source_id` ordenados + nodo de resumen map-reduce) | **`SP-3` es su mitad de lectura.** El Extractor necesita el método de lectura, **no** el resumen map-reduce. Implementar `SP-3` adelanta BB8 a mitad de costo, y BB8 después solo suma el nodo de resumen |
| **BB7** — retrieval cross-project (`/query` y `RetrievalPort.semantic_search` aceptan UN `project_id`) | **Toca la MISMA firma de puerto que `SP-1`.** El relevamiento ya advierte que BB7 debe diseñarse **una vez, con la validación RBAC correcta, no bolted-on**. Hacer `SP-1` sin coordinar con BB7 significa tocar la firma de `semantic_search` dos veces y arriesgar que la segunda pase por encima del RBAC de la primera. **Diseñarlos juntos** |

El caso de uso "Responder RFPs y cuestionarios técnicos" (grupo 2, caso 1) es funcionalmente **el
producto que hace el Sales Pipeline**. Vale evaluar si integrar el Sales Pipeline vuelve innecesario
construir BB6 (`/documents/generate` real) para ese caso, o si son caminos que compiten.

## 6. Lo que NO hay que tocar

El grafo LangGraph, los adapters de embedding, el RRF, el chunking, los parsers existentes, el worker
Arq, RLS y el RBAC quedan **intactos**. Casi todo el trabajo son endpoints nuevos, un adapter de auth
y una firma de puerto.

Eso es exactamente lo que compra la arquitectura hexagonal, y es medible con precedente propio: en
`v0.9.0` mover el RAG entero a AWS costó **dos adapters** y **cero líneas** en `domain/`,
`application/` y `rag/` (ver [`../architecture/estado-actual.md`](../architecture/estado-actual.md) §4).

---

**Estado:** análisis. No hay código implementado para esta integración.
**Verificado contra:** release `v0.11.0`.
**Próximo paso:** cerrar la decisión de formatos (§4.3) para poder estimar `SP-1` → `SP-4`.
