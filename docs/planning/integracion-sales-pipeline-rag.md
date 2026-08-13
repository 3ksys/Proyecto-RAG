# Integración del Sales Pipeline con el RAG del Knowledge Base

> Fuente: documento técnico interno "Pipeline de ingesta y retrieval RAG" del **Mobeats Proposal
> Engine** (snapshot junio 2026) + diagrama de secuencia de ingesta, analizados 2026-08-11.
> Todas las afirmaciones sobre **este** repo fueron **reverificadas contra la rama `dev`** el
> 2026-08-13 (por delante del tag `v0.11.0`) y están citadas con `path:línea`. Las afirmaciones
> sobre el Sales Pipeline provienen del documento compartido y están citadas por sección (§).
>
> **Aclaración de alcance:** el documento fuente describe **otro sistema**, no este repo.
> Ver §1.

## 0. Resumen ejecutivo

El **Sales Pipeline** (Mobeats Proposal Engine) es un producto separado cuyo RAG propio no escala.
La jugada comercial es vendérselo a **Tekiio**, que ya usa el RAG de este repo, reutilizando el
Knowledge Base como **único backend de retrieval** y dando de baja el RAG propio del Sales Pipeline.

**Premisa de dirección (§2.0): el que se adapta es el Sales Pipeline, no el Knowledge Base.** El KB
es el sistema que Tekiio ya tiene en producción; el SP es el que se acopla. Toda la orquestación,
el mapeo de oportunidades, los reintentos y el upload quedan del lado del SP.

**Veredicto: viable, pero no en la capa vectorial, y no con cero cambios en el KB.** La integración
ocurre en la capa de API/tool: entra texto, salen chunks, y cada sistema embebe con su propio modelo.
Quedan **4 bloqueantes** que —por definición— sólo puede resolver el KB (§2.0), más **7 ítems** de
robustez. El camino crítico es `SP-4 → SP-1 → SP-2 → SP-3`.

El ítem `SP-1` no es de esfuerzo sino de **confidencialidad**: sin filtro por documento, los chunks
del RFP de un cliente de Tekiio se mezclan en la propuesta de otro.

**Novedad desde la v0.11.0:** el endpoint de **upload multipart ya existe** en `dev`
(`sources.py:488-540`). La decisión "quién hace el upload" quedó cerrada por los hechos, y a favor
de la premisa: el SP sube y el KB no crece nada para eso. Ver §3.0 y §4.3.

## 1. Los dos sistemas no son el mismo

| | Sales Pipeline (Proposal Engine) | Knowledge Base (este repo) |
| --- | --- | --- |
| Stack | Node/Fastify 4 + `agents-py` (13 agentes) | Python hexagonal (FastAPI + LangGraph) |
| Store vectorial | Qdrant `mobeats_chunks` (ECS Fargate) | **pgvector** (columna de `chunks`) |
| Búsqueda léxica | ✗ no tiene | OpenSearch BM25, fusión **RRF** |
| Embeddings | Voyage `voyage-3` → fallback Titan v2 (1024) | bge-m3 / Cohere Embed Multilingual v3 (1024) |
| Cola | BullMQ / Redis ElastiCache | Arq / Valkey |
| Auth | Cognito **M2M** (`client_credentials`) vía MCP Gateway | OIDC **token de usuario**: exige `org_id` + `project_ids` + `roles` en claims, sin lookup en base (`oidc_adapter.py:67`, `rbac.py:69`). **No acepta M2M hoy** → `SP-4` |
| Scoping | `opportunity_id` (filtro obligatorio en toda query) | `org_id` (RLS por GUC) + `project_id` |
| Source of truth | PostgreSQL (ADR-017 de ese repo); Qdrant es índice reconstruible | PostgreSQL; el vector vive en la misma fila |

**Los vectores NO son intercambiables.** Que ambos usen 1024 dimensiones es coincidencia:
bge-m3/Cohere y voyage-3/Titan producen **espacios vectoriales distintos**. Un vector de Voyage
consultado contra el índice HNSW de pgvector devuelve ruido, no resultados degradados. Cualquier
diseño que proponga compartir la colección o "apuntar Qdrant a pgvector" es inviable por definición.

**Los corpus son complementarios, no solapados**: el Sales Pipeline indexa documentos del cliente por
oportunidad (RFPs, pliegos); el KB indexa conocimiento corporativo. Federarlos suma señal real.

## 2. Forma de integración recomendada

### 2.0 Premisa: la responsabilidad del cambio recae en el Sales Pipeline

El KB es el sistema que Tekiio ya tiene en producción y con usuarios interactivos encima. El SP es
el que se acopla. Eso fija el reparto:

| Responsabilidad | Dueño | Por qué |
| --- | --- | --- |
| Mapa `opportunity_id → source_ids[]` | **SP** | El KB no aprende qué es una oportunidad |
| Subir el archivo (multipart) | **SP** | El endpoint ya existe (§3.0); el SP llama, el KB no cambia |
| Reintentos, backoff, DAG de agentes | **SP** | Es su orquestación, no la del KB |
| Esperar a que la ingesta termine (polling) | **SP** | Con `GET /sources` hoy; mejor con `SP-5` |
| Elegir `top_k`, armar la query de texto | **SP** | El KB expone retrieval genérico |
| Dar de baja Qdrant, `document_chunks`, worker, panel admin | **SP** | Es la superficie que se elimina |
| Embeber con su propio modelo | cada uno | Los espacios vectoriales no son compatibles (§1) |

**Pero hay un piso que el SP no puede cubrir por sí solo.** Cuatro capacidades viven dentro del KB y
ningún cambio del lado SP las puede sustituir: no se puede filtrar por `source_ids` un SQL que no
controlás, ni saltear una generación LLM en un grafo ajeno, ni emitirte a vos mismo un token que
otro sistema va a validar. Ese piso es exactamente `SP-1`..`SP-4` (§4.1).

> **Al hablar con Tekiio, la frase correcta no es "cero cambios en el KB" sino "el KB agrega 4
> endpoints/adapters acotados y no toca su núcleo".** El código no sostiene la primera. Lo que sí es
> cierto —y es el argumento fuerte— es que **nada del núcleo se toca**: grafo, embeddings, RRF,
> chunking, worker, RLS y RBAC quedan intactos (§6).

Los cuatro bloqueantes son además **inversión reutilizable**, no deuda dedicada a un cliente: `SP-1`
habilita el Grounding-scope pendiente y se solapa con BB7, y `SP-3` es la mitad de BB8 (§5).

### 2.1 Topología

El KB **no debe aprender qué es una "oportunidad"**. El Sales Pipeline ya sabe qué documentos
pertenecen a cada oportunidad, así que le pasa al KB una **lista de `source_ids`** como filtro. El KB
sigue siendo un KB genérico y no incorpora conceptos de dominio ajenos.

```
Sales Pipeline (MCP Gateway)                  Knowledge Base (este repo)          Estado
  ① token M2M      ──────────►   Cognito (pool del KB) → Bearer            SP-4  ✗ falta
  ② upload de docs ──multipart─►  POST /projects/{id}/sources/upload            ✅ YA EXISTE
  ③ esperar fin    ──poll──────►  GET  /projects/{id}/sources             SP-5  ⚠ parcial
  ④ Extractor      ──full-text─►  GET  /projects/{id}/sources/text?source_ids=  SP-3  ✗ falta
  ⑤ 8 agentes RAG  ──chunks────►  POST /retrieve {q, source_ids[], top_k}  SP-1+2 ✗ falta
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

## 3. El recorrido del Sales Pipeline: autenticar → ingestar → recuperar

### 3.0 Estado verificado de cada paso (rama `dev`, 2026-08-13)

Éste es el orden real en que el SP toca el KB. Cada paso está verificado contra el código actual.

#### Paso ① — Autenticación: **hoy es imposible. Es el primer bloqueante real.**

No existe **ningún** camino de autenticación máquina-a-máquina en el backend. Verificado por
búsqueda exhaustiva: cero ocurrencias de `client_credentials`, de esquema API-key entrante o de
service account de autenticación. Los únicos `api_key` del repo son credenciales **salientes**
(Anthropic, y el `config` de las fuentes OpenProject), nunca de autenticación entrante.

Lo que el KB exige hoy, sin ninguna rama que lo saltee:

| Requisito | Evidencia |
| --- | --- |
| Claims estándar `exp, iss, aud, sub, jti` | `oidc_adapter.py:66` |
| Claim custom **`org_id`**, y además UUID válido | `oidc_adapter.py:67`, `:304-306`, `:319` |
| `iss` y `aud` validados contra config, `require_*` en `True` | `oidc_adapter.py:146-152` |
| Sólo `RS256` | `oidc_adapter.py:57` |
| `project_id` ∈ `claims.project_ids`, y rol por proyecto en `claims.roles` | `rbac.py:69`, `:72-78` |

El punto decisivo: **la autorización es 100 % dirigida por claims del JWT, sin lookup en base**
(`rbac.py:67-79`). El KB no tiene dónde consultar "qué puede hacer este cliente"; lo único que mira
es el token. Un token `client_credentials` de Cognito no trae ninguno de los claims custom —el
Pre-Token Lambda V2_0 no se dispara en ese flow— así que **hoy un token M2M es rechazado con 401
antes de llegar a cualquier endpoint**.

**Decisión tomada: app client M2M en el pool del KB** (no federar el pool del SP). El SP pide su
token al pool que el KB ya controla. Se descarta aceptar el issuer ajeno (ADR-029 del SP): confiar
en claims emitidos por un pool que no controlamos ensancha la frontera de seguridad sin necesidad,
justo en el sistema que tiene los datos de Tekiio.

Eso deja `SP-4` con una forma concreta: un adapter detrás de `AuthPort` —interfaz mínima, sólo
`verify_token` y `revoke` (`auth_port.py:31,36`)— más un **registro de service accounts**
(`client_id → org_id + project_ids + rol`) que provea los claims que el token M2M no trae. El
`Claims` que hay que producir ya está definido y es cerrado: `sub, org_id, project_ids, roles, jti,
exp, raw` (`auth_port.py:14-24`).

#### Paso ② — Ingesta: **ya resuelto. El SP no necesita nada nuevo del KB.**

Contra lo que decía la versión anterior de este documento, `POST /projects/{id}/sources/upload`
**existe hoy** (`sources.py:488-540`): multipart, partes `name` / `content_type` / `file`, con
`413` por tamaño y `415` por formato no soportado. Rutas disponibles hoy en `sources.py`:

| Método | Ruta | Acción RBAC | Línea |
| --- | --- | --- | --- |
| POST | `/projects/{id}/sources` | WRITE | `:106-130` |
| GET | `/projects/{id}/sources` | READ | `:312-327` |
| GET | `/projects/{id}/sources/formats` | READ | `:397-412` |
| **POST** | **`/projects/{id}/sources/upload`** (multipart) | WRITE | `:488-540` |
| DELETE | `/projects/{id}/sources/{source_id}` | DELETE | `:984-1005` |

Dos avisos para el diseño del lado SP:

- **No hay idempotency key ni `external_id`.** `CreateSourceRequest` tiene exactamente `name` y
  `config` (`api/schemas/sources.py:37-38`). Lo único que deduplica es el chequeo de nombre, que es
  **de aplicación y sin constraint única en la base** —limitación aceptada y documentada en
  `source_repository_port.py:215-219`, con test que la fija—. Un consumidor máquina reintenta por
  definición: **el SP debe derivar un `name` determinístico por documento** (p. ej. desde su
  `document_id`) para que el reintento choque contra el 409 en vez de crear una fuente duplicada.
  Es la mitigación barata mientras `SP-6` no exista, y recae en el SP, como corresponde.
- **Formatos: siguen siendo 3.** `application/pdf`, DOCX y `text/plain`
  (`parser_factory.py:57-61`). El SP parsea 11. Sigue siendo la mayor incógnita de esfuerzo (§4.3).

#### Paso ③ — Saber que la ingesta terminó: **parcial.**

`GET /projects/{id}/sources/{source_id}` **no existe**: la única ruta con `{source_id}` es el DELETE.
El SP puede pollear el listado completo (que sí expone `id`, `status` y `chunk_count`), pero es
O(n) por cada documento y su DAG no arranca el Extractor hasta que la fuente esté `completed`.
Mitigable del lado SP; `SP-5` lo vuelve sano.

#### Paso ④⑤ — Retrieval: **el bloqueante de confidencialidad, más el de costo.**

Tres hechos verificados:

1. **No hay filtro por fuente en el vector.** El SQL de pgvector filtra `deleted_at IS NULL`,
   `project_id` y `embedding IS NOT NULL`, nada más (`retrieval_adapter.py:44-52`). El puerto tiene
   una sola operación, `semantic_search(query_vector, project_id, top_k)`
   (`retrieval_port.py:58-64`).
2. **`RetrievedChunk` no tiene `source_id`.** Sus campos son exactamente `chunk_id, text,
   source_url, chunk_index, score` (`retrieval_port.py:40-44`); la decisión de diseño D-citas evitó
   deliberadamente el JOIN a `sources` (`retrieval_port.py:33`). O sea que hoy el SP **ni siquiera
   puede saber de qué documento vino un chunk**, más allá de la URL.
3. **La generación no se puede saltear.** El grafo es
   `START → query_analyzer → retriever → reranker → (generator | validator) → END`
   (`graph.py:146-155`), y `route_after_rerank` **lanza `ValueError`** ante cualquier intención que
   no sea `query` o `validate` (`graph.py:63-71`): no hay arista de salida temprana ni flag en
   `QueryRequest` (`api/schemas/query.py:44-58`). Los 8 agentes del SP pagarían una generación con
   Haiku por cada búsqueda que sólo necesita chunks.

**Hallazgo nuevo que abarata `SP-1`:** OpenSearch **ya indexa `source_id` como `keyword`**
(`opensearch_adapter.py:51`) y el adapter convierte cualquier clave de `filters` en una cláusula
`term` (`opensearch_adapter.py:321-331`). La mitad léxica del filtro es casi gratis: hoy el
retriever simplemente no lo pasa —manda exactamente `{org_id, project_id}` y el docstring lo fija
como invariante (`retriever.py:7`, `:80-83`)—. **El trabajo caro de `SP-1` es la mitad vectorial**:
firma del puerto, SQL y forma de `RetrievedChunk`.

### 3.1 Flujo paso a paso

| Etapa | Sales Pipeline | Knowledge Base |
| --- | --- | --- |
| Entrada | `POST /opportunities/:id/documents` — **multipart**, allowlist de 11 MIME, guard 100 MiB, sanitize NFD del filename (§2.1) | **Dos vías hoy:** `POST /projects/{id}/sources` (JSON, el objeto ya debe estar en S3/MinIO) — `sources.py:106-130`; y `POST /projects/{id}/sources/upload` (**multipart**, cap de tamaño → 413, formato → 415) — `sources.py:488-540` |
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

Los cuatro son, por definición, **del lado KB**: son las capacidades que ningún cambio en el Sales
Pipeline puede sustituir (§2.0). Orden del camino crítico: `SP-4 → SP-1 → SP-2 → SP-3`.

| ID | Ítem | Esf. | Dónde cae |
| --- | --- | --- | --- |
| **SP-4** | **Auth M2M** (primero: sin esto no se prueba nada) | M | Adapter nuevo detrás de `AuthPort` (interfaz mínima: `verify_token` + `revoke`, `auth_port.py:31,36`) + registro de service accounts (`client_id → org_id + project_ids + rol`) que provea los claims que el token M2M no trae. App client M2M **en el pool del KB** — decidido, ver §4.3 |
| **SP-1** | **Filtro por `source_ids` en el retrieval** | M | **Mitad vectorial (cara):** firma de `RetrievalPort.semantic_search` (`retrieval_port.py:58-64`) + SQL de pgvector (`retrieval_adapter.py:44-52`) + agregar `source_id` a `RetrievedChunk` (hoy no lo tiene, `retrieval_port.py:40-44`). **Mitad léxica (casi gratis):** OpenSearch ya indexa `source_id` como keyword y el adapter ya filtra por `term` (`opensearch_adapter.py:51`, `:321-331`); sólo falta que el retriever lo pase (`retriever.py:80-83`) |
| **SP-2** | **`POST /retrieve` retrieve-only** | S | Use case + router. Hoy el grafo **siempre** genera: `route_after_rerank` sólo enruta a `generator`/`validator` y lanza `ValueError` para cualquier otra cosa (`graph.py:63-71`). Corta después de `retriever` + RRF, sin pagar Haiku. Cero adapters nuevos |
| **SP-3** | **Texto completo por `source_ids`** | S | Método de lectura de chunks ordenados por `chunk_index` (hoy `ChunkRepositoryPort` es deliberadamente pure-write por ISP; evaluar extender `ChunkIndexReaderPort` de v0.11.0) + router. **Es la mitad de lectura de BB8** — ver §5 |

**Por qué `SP-4` va primero.** No es el más riesgoso, pero es el que **bloquea la verificación de
todos los demás**: hasta que un token M2M pase el 401, el SP no puede ejercer ningún endpoint del KB
ni en un entorno de prueba. Además su forma condiciona a `SP-1`: el filtro por `source_ids` tiene que
validarse contra la identidad del llamador, y esa identidad la define `SP-4`.

**Por qué `SP-1` es de confidencialidad, no de calidad.** El Sales Pipeline exige `opportunity_id`
como filtro en **toda** query a Qdrant. El KB hoy filtra solo `project_id` (más `org_id` por RLS).
Sin `SP-1`, los chunks del RFP del cliente A aparecen en la propuesta del cliente B. No se puede
diferir a una fase 2, y `SP-2`/`SP-3` dependen de él.

> **Advertencia de diseño (`SP-1` × RBAC).** Hoy la autorización es enteramente por claims, sin
> lookup en base (`rbac.py:67-79`). Si `source_ids` llega en el body de la request, **es input no
> confiable**: hay que validar que cada `source_id` pertenezca al `project_id` autorizado, o el
> filtro se convierte en un vector para leer fuentes de otro proyecto. El precedente del propio repo
> es explícito: `org_id`/`project_id` **siempre** salen de los claims, nunca del body. Coordinar con
> BB7 (§5) para no tocar la firma de `semantic_search` dos veces.

### 4.2 Necesarios para no romperse en producción

| ID | Ítem | Esf. | Detalle |
| --- | --- | --- | --- |
| **SP-5** | Señal de fin de ingesta | S | **Verificado: `GET /projects/{id}/sources/{source_id}` NO existe**; la única ruta con `{source_id}` es el DELETE (`sources.py:984-985`). El listado sí expone `id`/`status`/`chunk_count`, así que se puede pollear O(n) — pero el DAG del SP no arranca el Extractor hasta `completed`. Mínimo: `GET /sources/{id}`. Correcto: webhook/callback |
| **SP-6** | Idempotencia en el alta de source | S | `source_id = str(uuid.uuid4())` server-side y **sin idempotency key ni `external_id`**: `CreateSourceRequest` tiene exactamente `name` + `config` (`api/schemas/sources.py:37-38`). El único dedup es el chequeo de nombre, **de aplicación y sin constraint única** (limitación aceptada y con test que la fija, `source_repository_port.py:215-219`). **Mitigación del lado SP mientras tanto:** derivar un `name` determinístico por documento para que el reintento choque contra el 409 (§3.0 ②) |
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
| **Formatos: 11 → 3** | ⏳ **abierta** — pregunta hecha al equipo, sin responder | El Sales Pipeline parsea 11 MIME (incl. PPTX, XLSX/XLS, MD, JSON, imágenes con OCR vía Bedrock vision); el KB parsea **3**: `application/pdf`, DOCX, `text/plain` (verificado en `parser_factory.py:57-61`), y no hay OCR de PDFs escaneados. Si Tekiio sube un PPTX o un XLSX —formatos normales en un pliego— hoy se rechaza con **415**. O se portan los parsers (son adapters detrás de la misma interfaz `Parser`: trabajo, no arquitectura) o se acuerda el recorte por escrito. **Es la mayor incógnita de esfuerzo del backlog, y la única decisión que sigue abierta** |
| **Auth M2M: pool propio vs. federar** | ✅ **decidida (2026-08-13)** | **App client M2M en el pool del KB.** El SP pide su token al pool que el KB ya controla; **no** se acepta el issuer del pool del SP (su ADR-029). Confiar en claims emitidos por un pool ajeno ensancha la frontera de seguridad justo en el sistema que tiene los datos de Tekiio. Fija la forma de `SP-4`: adapter tras `AuthPort` + registro de service accounts |
| **Quién hace el upload multipart** | ✅ **cerrada por los hechos** | `POST /projects/{id}/sources/upload` **ya existe** (`sources.py:488-540`), con 413/415 y detección de duplicados. El SP sube directo y **el KB no crece nada** para este paso. La alternativa "el SP sube a S3 y sólo llama al KB" queda como camino B si se necesita evitar el doble hop |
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
**Verificado contra:** rama `dev` al 2026-08-13 (por delante del tag `v0.11.0`).

**Cambios de esta revisión (2026-08-13)**

- Se fija la **premisa de dirección**: se adapta el SP, no el KB (§2.0), con reparto explícito de
  responsabilidades y el piso de 4 bloqueantes que el SP no puede cubrir por sí solo.
- Nueva §3.0 con el recorrido **autenticar → ingestar → recuperar** verificado línea por línea.
- **Corregido:** el upload multipart ya existe; el doc anterior lo daba como decisión abierta.
- **Confirmado vigente:** no hay auth M2M, ni `GET /sources/{id}`, ni `/retrieve`, ni filtro por
  fuente en pgvector, ni `source_id` en `RetrievedChunk`, ni idempotency key.
- **Hallazgo nuevo:** OpenSearch ya indexa `source_id` como keyword y el adapter ya sabe filtrar por
  él — abarata la mitad léxica de `SP-1`.
- **Decisión cerrada:** auth M2M contra el pool del KB, sin federar el pool del SP.
- Camino crítico reordenado a `SP-4 → SP-1 → SP-2 → SP-3` (antes arrancaba por `SP-1`).

**Próximos pasos**

1. Cerrar la decisión de **formatos** (§4.3) — es la única abierta y la mayor incógnita de esfuerzo.
2. Diseñar `SP-1` **junto con BB7** (§5), no por separado.
3. Confirmar con el equipo del SP que asume los ítems del lado SP de §2.0 (naming determinístico,
   polling, baja de Qdrant y su worker).
