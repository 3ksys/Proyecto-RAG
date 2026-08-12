# Proposal — Bloque 3: API skeleton + Ingesta

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-3-api-ingesta` |
| Estado | Draft (proposal) |
| Fase del roadmap | Bloque 3 de 9 (B0–B8) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-04 |
| Branch | `3_api_ingesta` |
| Depende de | **B1** (Postgres+pgvector, Valkey, MinIO corriendo) y **B2** (AuthPort/OIDCAuthAdapter, middleware `get_current_claims`, RbacService, RLS multi-tenant + `set_tenant_guc`) |
| Habilita | **B4** (embeddings sobre los chunks persistidos), **B5** (RAG sobre los chunks), **B6** (frontend que consume los 4 endpoints) |

---

## Why

El PRD define una plataforma de conocimiento cuyo corazón es **ingestar documentos → trocearlos → dejarlos buscables, con aislamiento estricto por organización y proyecto**. Hasta B2 tenemos identidad (OIDC), autorización (RbacService) y la infraestructura de datos viva (B1), pero **ningún endpoint de negocio existe** y **ningún documento entra al sistema**. B3 es el bloque donde la plataforma empieza a hacer su trabajo: expone los 4 endpoints del PRD y cierra el pipeline de ingesta de texto **punta a punta** (subir un PDF → chunks en Postgres con RLS).

B0/B1/B2 dejaron los contratos y el sustrato, pero **inertes para ingesta**:

- B0 dejó los puertos ABC (`QueuePort`, `StoragePort`, `SearchPort`, `EmbeddingPort` en `ports/`) y los use cases placeholder (`application/use_cases/ingest_document.py`, `generate_document.py`, `query_knowledge.py`, `validate_test_case.py`) todos con `pass # Implementation in B3`. El `ChunkingService` tiene firma (`chunk_size=512`, `overlap_ratio=0.10`) pero `chunk()` devuelve `[]`.
- B1 dejó Postgres+pgvector (`mobeats-kb-postgres-rw`, base `mobeats_kb`), Valkey (`mobeats-kb-valkey`) y MinIO (`mobeats-kb-minio`, bucket `mobeats-kb-raw`) — sustrato listo, sin adaptadores que lo usen desde el backend.
- B2 dejó el `OIDCAuthAdapter`, el middleware `get_current_claims` (inyecta `Claims` en `request.state`), `RbacService.authorize(claims, action, project_id)` (implementado, puro), la migración RLS (`orgs`/`users`/`projects`/`project_roles` con `ENABLE`+`FORCE RLS`, rol `mobeats_app` sin `BYPASSRLS`), `tenant_guc.set_tenant_guc()` y `api/error_handlers.py` (mapea `AuthError`→401, `ForbiddenError`→403).

**B3 convierte estos contratos vacíos en una API y un pipeline de ingesta funcionales**: scaffolding FastAPI con OpenAPI + RFC 7807, los 4 endpoints (contrato), la cola Arq sobre Valkey con dead-letter, los adaptadores de `QueuePort` y `StoragePort`, los parsers de texto, el chunking real, y la persistencia de chunks en Postgres bajo RLS por org/project.

A diferencia de B1 (infra declarativa) y al igual que B2, **B3 es CÓDIGO de aplicación** y se desarrolla con **Strict TDD real** (ver sección dedicada).

---

## ⚠️ PRIMER ENTREGABLE / GATE DE INICIO — Deuda heredada de B2 (BLOQUEANTE)

> Esto NO es un "nice to have": es la **precondición** sin la cual B3.11 (persistencia de chunks con RLS) es directamente imposible o, peor, **silenciosamente inseguro**. Debe ser el **primer entregable de B3**, antes que cualquier endpoint que persista o lea datos de aplicación.

### El problema concreto (verificado en código)

B2 dejó la cadena **claims → GUC → RLS NO cableada en runtime**:

1. El middleware `get_current_claims` (`api/middleware/auth.py`) inyecta los `Claims` verificados en `request.state.claims`, y **explícitamente declara** (líneas 19-21) que la propagación del GUC "is NOT done here — wiring it into the HTTP flow is a later integration concern, intentionally out of scope for B2.4".
2. `set_tenant_guc(connection, claims)` (`infrastructure/persistence/postgres/tenant_guc.py`) ejecuta `set_config('app.current_org_id', :org, true)` (SET LOCAL, correcto, sin leak entre conexiones pooled) — **pero NADIE lo llama en el ciclo de transacción de la request**. Hoy solo lo invocan los tests.
3. No existe todavía una capa de sesión async (`engine`/`AsyncSession`) cableada por request: `Settings.database_url` está definido (`postgresql+asyncpg://...`, runtime como `mobeats_app`), `main.py` lifespan dice "initialize connections (B3+)", pero no hay `session.py`/dependency de DB ni ciclo de transacción HTTP.

**Consecuencia:** cualquier endpoint de B3 que persista o lea chunks bajo el rol `mobeats_app` (sin `BYPASSRLS`) con el GUC sin setear verá `app.current_org_id` = empty string → las políticas RLS (`NULLIF(current_setting(...), '')::uuid`) hacen `org_id = NULL` → **0 filas** (en el mejor caso) o, si en algún punto se conecta sin rol RLS, **fuga entre tenants**. La ingesta "funciona" en tests pero el path HTTP real **no aplica el aislamiento que el PRD exige**.

### La inconsistencia `org_id` string ↔ uuid (sub-problema, también bloqueante)

- `Claims.org_id` es **`str` libre** (`ports/auth_port.py`) — un IdP puede emitir `"org-abc"`.
- La migración RLS castea **`::uuid`**: `id = NULLIF(current_setting('app.current_org_id', true), '')::uuid` (líneas 179/188), y las columnas `org_id`/`project_id` son `uuid NOT NULL`.
- `set_tenant_guc` bindea `claims.org_id` (string) directo al GUC.

**Si el claim trae un `org_id` que no es un UUID válido, el cast `::uuid` revienta** (error en Postgres → 500) o, si es un UUID que no matchea ninguna fila, devuelve 0 filas. Hay que **reconciliar esto** antes de persistir nada.

### Qué exige el proposal como PRIMER entregable de B3 (gate)

1. **Cablear `set_tenant_guc` en el ciclo de transacción de cada request**: crear la capa de sesión async (`AsyncEngine` con el rol `mobeats_app`, `AsyncSession` por request) y una dependency/transacción que, leyendo `request.state.claims` (que ya inyecta el middleware de B2), invoque `set_tenant_guc(conn, claims)` **al inicio de la transacción, antes de cualquier query de negocio**.
2. **Resolver la reconciliación `org_id` string↔uuid** (decisión-gate G1, recomendación abajo).
3. **Test HTTP end-to-end de aislamiento sobre el path REAL**: dos orgs, request con JWT de org A → solo ve datos de org A; request de org B no ve nada de A; un `org_id` inválido/ausente → 0 filas, nunca otra org ni un 500 por cast. NO sobre el helper aislado (eso ya lo cubre B2), sino sobre el endpoint vía HTTP.

Sin (1)+(2)+(3), **B3.11 y B3.12 NO pueden cerrarse**.

---

## What Changes

B3 materializa las 12 tareas del roadmap §4 (B3.1–B3.12), **precedidas por el gate de deuda B2** (B3.0).

### 0. (GATE) Cableado GUC runtime + reconciliación org_id (deuda B2)
Ver sección anterior. Capa de sesión async (`mobeats_app`) + dependency de transacción por request que llama `set_tenant_guc(conn, request.state.claims)` antes de toda query; reconciliación del tipo de `org_id`; test HTTP de aislamiento. **Bloquea B3.11/B3.12.**

### 1. Scaffold FastAPI + OpenAPI + RFC 7807 (B3.1)
La app FastAPI ya existe (`api/main.py` con `/health` y `register_exception_handlers`). B3.1 la extiende: registro de routers, OpenAPI autogenerado con tags/summary, y **errores RFC 7807** (`application/problem+json` con `type`/`title`/`status`/`detail`/`instance`). Reconciliar con el handler de B2 (que hoy emite `{"detail": ...}` plano) — decidir si RFC 7807 reemplaza o envuelve el formato actual (ver decisión-gate G5).

### 2. Endpoints (contrato, sin lógica pesada) (B3.2)
Cuatro endpoints del PRD, **solo contrato + validación + RBAC + encolado**, sin la lógica RAG/generación real:
- `POST /query` — valida payload, autoriza (READ sobre el project), responde el contrato (el grafo RAG es B5).
- `POST /documents/generate` — valida, autoriza (WRITE), encola y devuelve un `job_id` + status URL (la generación DOCX/PDF real es B5).
- `POST /projects/{id}/sources` — valida `config` por `source.type` (AD-003), autoriza (WRITE), persiste la `Source`, encola la ingesta. **Este es el endpoint que cierra el entregable.**
- `POST /validate/test-case` — valida, autoriza, responde contrato (el validador real es B5).
Cada endpoint compone: `Depends(get_current_claims)` (auth, B2) → `RbacService.authorize(claims, action, project_id)` (autorización, B2) → use case. Ver decisión-gate G6 (forma de combinar middleware + RBAC).

### 3. Cola Arq sobre Valkey + dead-letter (B3.3)
**Ya decidido (AD-008)**: **Arq** (async, Redis-native) sobre el Valkey de B1, NO Celery (fallback). Configurar el pool de Arq apuntando al `redis_url` ya en `Settings`, con **dead-letter** para jobs que agotan reintentos. B3 lo implementa, no lo re-litiga.

### 4. QueuePort + adaptador de cola; worker base con retry (B3.4)
Implementar el adaptador concreto de `QueuePort` (ABC ya existe: `enqueue(task_name, payload, queue)` → `job_id`, `get_status(job_id)`) sobre Arq. Worker base con **retry** (backoff) y ruteo a dead-letter al agotar intentos. El dominio/aplicación solo conoce `QueuePort` — Arq vive en `infrastructure/adapters/queue/`.

### 5. StoragePort + adaptador S3 (MinIO local / S3 AWS) (B3.5)
Implementar el adaptador concreto de `StoragePort` (ABC ya existe: `put_object`/`get_object`/`delete_object`) sobre la **S3 API** (aioboto3/boto3 detrás del puerto), apuntando a MinIO local (`mobeats-kb-minio`, bucket `mobeats-kb-raw`) y a S3 en AWS — **solo cambia config, no código** (regla de oro §1.1). `boto3` jamás se importa fuera del adaptador.

### 6. AD-003 — JSON Schema de `config` por `source.type` (B3.6)
**Ya decidido (AD-003)**: validación del `config` de cada `Source` según su `source.type` mediante **Pydantic discriminated unions** (`Field(discriminator="type")`). Los tipos son los de `SourceType` (`google_drive`, `openproject`, `transcript`, `video`, `manual`). Cada tipo define su propio schema (p.ej. `google_drive` → `folder_id`; `transcript` → `meeting_id`). Validación en la capa API (la entidad `Source.config` queda `dict` opaco, como documenta su docstring).

### 7. Ingestion worker: descarga → raw en S3/MinIO → parseo (B3.7)
El worker (disparado por la cola) materializa `IngestDocumentUseCase` (hoy `pass`): obtiene el contenido de la fuente, guarda el **raw** en S3/MinIO vía `StoragePort`, y lo pasa al parser. El use case depende solo de puertos (ya está firmado así: `storage`, `embedding`, `search`, `queue`). En B3 la rama de embedding/search queda **encolada/diferida** (los chunks se persisten SIN embedding — B4).

### 8. Parsers de texto: PDF, DOCX, TXT → texto limpio (B3.8)
Parsers que convierten el raw en texto limpio. Librerías: ver decisión-gate G3 (recomendación: `pypdf` para PDF, `python-docx` para DOCX, lectura nativa para TXT). Diseñados detrás de una interfaz/estrategia por formato para extender a otros tipos.

### 9. Chunking: 512 tokens, 10% overlap, con metadata (B3.9)
Implementar `ChunkingService.chunk()` (hoy `[]`). 512 tokens objetivo, 10% overlap, preservando límites de oración cuando se pueda. Cada chunk producido se materializa como `Chunk` (entidad ya existe) con metadata multi-tenant first-class: `project_id`, `org_id`, `source_id`, `source_type`, `source_url`, `chunk_index`, `language`, `embedding=None` (B4). Tokenizer: ver decisión-gate G4.

### 10. AD-007 — re-ingesta: versioning + soft-delete (B3.10)
**🟡 A confirmar (AD-007)**. Recomendación: **versioning con soft-delete** (ver decisión-gate G2). Re-ingestar una fuente no borra los chunks viejos: los marca `deleted_at`/`version` y crea la nueva tanda. Permite rollback y auditoría; el costo es un filtro `WHERE deleted_at IS NULL` en las lecturas.

### 11. Persistencia de chunks en Postgres + RLS por org/project (B3.11)
Migración Alembic que crea la tabla `chunks` (mapeo de la entidad `Chunk`, **sin** columna de embedding poblada — vector es B4; columna nullable o tabla aparte según design) con `org_id`/`project_id` como `uuid NOT NULL FK`, **`ENABLE` + `FORCE ROW LEVEL SECURITY`**, políticas `tenant_isolation_chunks` por `org_id` (mismo patrón `NULLIF(current_setting('app.current_org_id', true), '')::uuid` que B2), y grants DML al rol `mobeats_app` (sin `BYPASSRLS`). También la tabla `sources` con el mismo tratamiento RLS. **Depende del gate B3.0** (sin el GUC cableado en runtime, escribir/leer estas tablas falla o filtra mal).

### 12. Tests de integración: PDF → chunks en DB con metadata + RLS (B3.12)
Test end-to-end: `POST /projects/{id}/sources` con un PDF (vía el path HTTP real, JWT válido) → la ingesta corre → los chunks quedan en Postgres con la metadata correcta (`org_id`, `project_id`, `source_url`, `chunk_index`...) **y bajo RLS** (una org no ve los chunks de otra). Cubre el gate B3.0 sobre el path real.

### Entregable
`POST /projects/{id}/sources` con un PDF deja **chunks en Postgres con RLS aplicada en el path HTTP real**; los 4 endpoints responden su contrato (OpenAPI + RFC 7807); la cola Arq procesa la ingesta con retry/dead-letter; el storage raw vive en MinIO. Adaptadores `QueuePort`/`StoragePort` agnósticos (MinIO↔S3, sin tocar código).

---

## Out of Scope

Para mantener B3 acotado y verificable, **NO** entra:

- **Embeddings / vectorización** → **B4**. Los chunks se persisten **SIN embedding** (`Chunk.embedding = None`); la columna vector y su índice ivfflat/hnsw son de B4.
- **Búsqueda semántica / RAG** (LangGraph, retriever híbrido, reranking, generación de respuestas) → **B5**. `POST /query` y `POST /validate/test-case` en B3 son **solo contrato** (validan, autorizan, responden la forma) — el grafo real los cablea B5.8.
- **Generación real de documentos** (DOCX/PDF) → **B5** (B5.9 Doc Gen Worker). `POST /documents/generate` en B3 es **solo contrato + encolado** (devuelve `job_id`/status); la generación efectiva es B5.
- **Audio/video parsing pesado (Whisper)** → **diferido**. El roadmap ubica Whisper en B3/B4 con AD-006 (🟡 sin confirmar: CPU vs GPU). **Recomendación: queda FUERA de B3** — B3 entrega parsers de TEXTO (PDF/DOCX/TXT). Los `source.type` `transcript`/`video` se validan a nivel `config` (AD-003) y se **encolan/aceptan**, pero la transcripción Whisper se resuelve cuando se cierre AD-006 (candidato a B4 junto con embeddings). El proposal lo deja explícito para no bloquear B3 con una decisión-gate ajena (ver decisión-gate G7).
- **Frontend** → **B6**. **Observabilidad / SigNoz** → **B7** (la instrumentación OTel se entreteje, pero no es entregable de B3). **Deploy AWS / Terraform** → **B8**.
- **Modelo de claims OIDC / realm Keycloak** → ya cerrado en **B2**. B3 los consume tal como vienen; lo único que toca de auth es el **cableado del GUC** (gate B3.0) y la reconciliación de tipo de `org_id`.

---

## Módulos y servicios afectados

| Artefacto | Acción |
|-----------|--------|
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/session.py` (nuevo) | `AsyncEngine`/`AsyncSession` con rol `mobeats_app`; dependency de transacción por request (gate B3.0) |
| `apps/backend/src/mobeats_kb/api/dependencies.py` | Dependency de DB session + transacción que invoca `set_tenant_guc(conn, request.state.claims)` (gate B3.0) |
| `apps/backend/src/mobeats_kb/api/main.py` | Lifespan: init/cierre del engine; registro de routers |
| `apps/backend/src/mobeats_kb/ports/auth_port.py` **o** mapeo en gate | Reconciliación `org_id` string↔uuid (según G1) |
| `apps/backend/src/mobeats_kb/api/routers/` (nuevo) | Routers de los 4 endpoints (B3.2) |
| `apps/backend/src/mobeats_kb/api/schemas/` (nuevo) | Pydantic request/response + discriminated unions de `config` por `source.type` (AD-003, B3.6) |
| `apps/backend/src/mobeats_kb/api/error_handlers.py` | RFC 7807 (`application/problem+json`) reconciliado con el handler de B2 (B3.1, G5) |
| `apps/backend/src/mobeats_kb/infrastructure/adapters/queue/` | Adaptador Arq de `QueuePort` + worker base con retry/dead-letter (B3.3/B3.4) |
| `apps/backend/src/mobeats_kb/infrastructure/adapters/storage/` | Adaptador S3/MinIO de `StoragePort` (B3.5) |
| `apps/backend/src/mobeats_kb/infrastructure/workers/` | Ingestion worker (B3.7) |
| `apps/backend/src/mobeats_kb/infrastructure/parsers/` (nuevo) | Parsers PDF/DOCX/TXT (B3.8) |
| `apps/backend/src/mobeats_kb/application/services/chunking.py` | Implementar `chunk()` (hoy `[]`) (B3.9) |
| `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py` | Implementar `execute()` (hoy `pass`) (B3.7) |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/` | Migración `sources` + `chunks` con RLS por org/project (B3.11) |
| `charts/mobeats-kb/values-*.yaml` | Config del worker Arq + endpoint/bucket de storage (MinIO local / S3 AWS) |
| `apps/backend/tests/` | Unit (chunking, parsers, schemas/AD-003, RBAC×endpoint) + integration (PDF→chunks+RLS, GUC runtime) |
| `docs/adr/ADR-xxx-reingest-versioning.md` | ADR de AD-007 una vez confirmado (G2) |

---

## Trazabilidad al PRD

B3 implementa el **núcleo funcional de ingesta y la superficie de API** del PRD:

- **4 endpoints del PRD** (`/query`, `/documents/generate`, `/projects/{id}/sources`, `/validate/test-case`) → vivos en su contrato, con OpenAPI y errores estándar.
- **Pipeline de ingesta de texto** (PRD §ingesta) → descarga → raw en object storage → parseo → chunking → persistencia.
- **Multi-tenancy / aislamiento por org/project** (PRD seguridad) → RLS sobre `sources`/`chunks` + GUC propagado desde los claims verificados (cierra la cadena que B2 dejó a medias).
- **Fuentes tipadas** (`source.type` con `config` propio) → AD-003 vía discriminated unions.
- **Protocolos estándar, no vendor SDKs** (§1.1) → `StoragePort`/`QueuePort` mantienen `boto3`/Arq detrás de los puertos; swap MinIO↔S3 y Valkey↔ElastiCache por config.
- **Habilita B4** (embeddings sobre los chunks), **B5** (RAG/generación reales cableados a los endpoints) y **B6** (frontend consumiendo la API).

---

## Plan de rollback

B3 es **código de aplicación + dos migraciones aditivas** (sin infra nueva de B1):

- **Código (endpoints/adaptadores/worker/parsers/chunking)**: `git revert` de los commits del branch `3_api_ingesta`. Como B4/B5 aún no existen, nada downstream depende todavía de B3.
- **Migraciones (`sources`/`chunks` + RLS)**: aditivas → rollback = down-migration (`alembic downgrade`). Sin datos de producción (entorno local/dev). La migración de B2 (orgs/users/projects/project_roles) no se toca.
- **Gate B3.0 (cableado GUC + reconciliación org_id)**: si toca `ports/auth_port.py` (cambio de tipo de `org_id`), es un cambio acotado y revertible; el resto (session.py, dependency) es aditivo. Revertir B3 vuelve al estado de B2 (auth+RBAC vivos, sin endpoints de negocio) sin romper nada.
- **Cola Arq / worker**: si falla, se desactiva el worker (no se procesan jobs) sin afectar la API; los endpoints que solo encolan siguen respondiendo su contrato.

---

## Strict TDD en B3 (CÓDIGO de aplicación)

Igual que B2, **B3 es código de aplicación de Python** (endpoints, adaptadores, parsers, chunking, persistencia) → **Strict TDD ACTIVO en sentido pleno**:

1. **Unit tests primero (RED → GREEN → REFACTOR)** sobre lógica pura y aislable: chunking (tamaño/overlap/boundaries), validación de `config` por `source.type` (AD-003, cada tipo válido/ inválido), parsers (texto extraído de fixtures PDF/DOCX/TXT), composición RBAC×acción por endpoint (READ/WRITE/DELETE).
2. **Integration tests** (pytest) para el flujo end-to-end y la seguridad: ingesta de PDF → chunks en DB con metadata; **aislamiento RLS por el path HTTP real** (org A no ve org B; org_id inválido → 0 filas, no 500); cola encola y el worker procesa con retry; dead-letter al agotar intentos; storage raw aterriza en MinIO.
3. El test runner del proyecto (pytest) corre en cada ciclo. `sdd-apply` **NO** debe caer a Standard Mode. El **gate B3.0** se cierra con un test HTTP de aislamiento que FALLA primero (porque el GUC no está cableado) y pasa después.

Esto debe quedar explícito en `design.md` y `tasks.md` para que `sdd-apply` aplique TDD estricto.

---

## Riesgos

| # | Riesgo | Severidad | Mitigación |
|---|--------|-----------|------------|
| R1 | **GUC no cableado en runtime (deuda B2)** → endpoints sin RLS efectiva o 0 filas; en el peor caso, fuga entre tenants | **Crítica** | Gate B3.0: dependency de transacción que llama `set_tenant_guc` desde `request.state.claims`; test HTTP de aislamiento sobre el path real; conectar SIEMPRE como `mobeats_app` (sin BYPASSRLS) |
| R2 | **Inconsistencia `org_id` string↔uuid** → cast `::uuid` revienta (500) o 0 filas silenciosas | **Alta** | Resolver G1 al inicio (recomendación: org_id uuid en los claims / validar+mapear en el borde); test con org_id inválido → 0 filas, nunca 500 |
| R3 | **RLS de `chunks`/`sources` mal configurada** (sin FORCE, política que no filtra, grants de más) → fuga entre tenants | **Alta** | Replicar el patrón endurecido de B2 (ENABLE+FORCE, NULLIF(...)::uuid, mobeats_app sin BYPASSRLS); test de aislamiento entre dos orgs sobre las tablas nuevas |
| R4 | **Fail-open en la cola** (job que falla se da por exitoso) o pérdida de jobs sin dead-letter | Media | Retry con backoff + dead-letter explícito (AD-008); test "job agota reintentos → dead-letter, no silencioso" |
| R5 | **Parser frágil** (PDF escaneado/sin texto, DOCX corrupto) → worker crashea o chunks vacíos | Media | Manejo de error por parser (fuente marcada como fallida, no crash del worker); fixtures con casos borde; PDF sin texto → error claro, no chunk vacío |
| R6 | **Chunking con conteo de tokens aproximado** (~4 chars/token) divergente del tokenizer real de embeddings (BGE-m3, B4) → chunks que exceden el límite del modelo | Media | Resolver G4 (tokenizer); si se queda con aproximación, dejar el `ChunkingService` parametrizable para reemplazar el contador en B4 sin reescribir el pipeline |
| R7 | **Acoplamiento a vendor** (`boto3`/Arq importados fuera del adaptador) → rompe agnosticidad MinIO↔S3 / Valkey↔ElastiCache | Media | Todo lo específico vive detrás de `StoragePort`/`QueuePort`; revisar en `sdd-verify` |
| R8 | **RFC 7807 vs handler de B2** (B2 emite `{"detail":...}` plano) → inconsistencia de formato de error en la API | Baja | Resolver G5: definir un único formato de error (RFC 7807 envolviendo o reemplazando) y migrar el handler de B2 a él |
| R9 | **Scope creep de Whisper/audio** (AD-006 sin confirmar) bloquea B3 | Media | G7: dejar audio/video FUERA de B3 (solo validación de `config` + encolado); transcripción se resuelve con AD-006 (candidato B4) |
| R10 | **Re-ingesta sin estrategia (AD-007)** → duplicados o pérdida de datos al re-ingestar | Media | Resolver G2 (recomendación: versioning + soft-delete); test de re-ingesta (vieja versión soft-deleted, nueva activa) |

---

## Decisiones incorporadas y decisiones-gate a resolver

### Ya decidido (heredado)
| AD/ADR | Decisión |
|--------|----------|
| AD-001 | Backend Python + FastAPI. B3 construye sobre esto. |
| AD-008 | Cola **Arq** (async, Redis-native) sobre Valkey, Celery como fallback. B3 lo implementa, NO lo re-litiga. |
| AD-003 | Schema `config` por `source.type` vía JSON Schema / **Pydantic discriminated unions**. B3 lo implementa. |
| ADR-016 | Valkey (protocolo Redis, NO Bitnami) — la cola Arq corre sobre este Valkey. |
| B2 (RLS) | Patrón de aislamiento endurecido (ENABLE+FORCE RLS, NULLIF(...)::uuid, rol `mobeats_app` sin BYPASSRLS). B3 lo **replica** en `sources`/`chunks`. |

### Decisiones-gate que B3 DEBE resolver (input del equipo)

**G1 — Reconciliación `org_id` string ↔ uuid (de la deuda B2) — BLOQUEANTE**
- Hoy: `Claims.org_id` es `str` libre; la RLS castea `::uuid` y las columnas son `uuid`. Tres opciones: (A) **los claims llevan SIEMPRE un uuid** (el realm de Keycloak/Cognito emite `org_id` como uuid; el backend valida en el borde); (B) **mapear** string→uuid en el borde (tabla `orgs` con un `external_id` text + `id` uuid; el middleware/gate resuelve el uuid a partir del claim); (C) **las tablas usan `text`** para `org_id` (se abandona el cast `::uuid`).
- **Recomendación: (A) — org_id uuid en los claims.** Razones: (1) es el camino más simple y el que la migración de B2 YA asume (`::uuid`, columnas uuid); (2) evita una tabla/lookup de mapeo en el hot path de cada request; (3) Keycloak puede emitir el `id` interno (uuid) de la org como claim vía protocol mapper. Como **defensa**, el gate B3.0 valida que `claims.org_id` parsea como uuid en el borde y, si no, rechaza con 401/403 (nunca dejar que un claim no-uuid llegue al cast SQL → eso causaría el 500). **(B)** se reserva si el negocio exige `org_id` legibles/externos. **(C)** se descarta: perdería integridad referencial uuid y rompería la migración de B2. **Acción de gate**: confirmar que el realm emite `org_id` uuid; decidir si se ajusta el tipo/validación en `Claims` o se valida solo en el gate.

**G2 — AD-007 re-ingesta: versioning + soft-delete vs replace**
- Opciones: (A) **versioning con soft-delete** (chunks viejos `deleted_at`/`version`, nueva tanda activa); (B) **replace** (borrar chunks de la fuente y reinsertar).
- **Recomendación: (A) versioning con soft-delete** (coincide con la recomendación del roadmap AD-007). Razones: (1) auditoría y rollback; (2) no hay ventana donde la fuente queda sin chunks (replace deja un hueco entre delete e insert); (3) las consultas filtran `deleted_at IS NULL`. Costo: una columna extra + el filtro en lecturas (y un job de purga futuro). **(B)** es más simple pero pierde historia y crea ventana de inconsistencia. **Acción de gate**: confirmar A; registrar como ADR. Si el volumen preocupa, A con purga programada de versiones viejas.

**G3 — Parsers (B3.8): librerías por formato**
- **Recomendación**: **PDF → `pypdf`** (puro Python, liviano, mantenido) como base; **`pdfplumber`** solo si hace falta extracción de tablas/layout fino (más pesado, trae dependencia de `pdfminer`). **DOCX → `python-docx`** (estándar de facto). **TXT → lectura nativa** con detección de encoding (`charset-normalizer`). Diseñar detrás de una interfaz `Parser` por `content_type`/extensión para extender sin tocar el worker. **Acción de gate**: confirmar `pypdf` como default (vs `pdfplumber`) según los PDFs reales del cliente (¿tienen tablas/columnas?).

**G4 — Chunking (B3.9): tokenizer para "512 tokens"**
- El `ChunkingService` hoy aproxima ~4 chars/token. Opciones: (A) **aproximación por caracteres** (lo actual, sin dependencia); (B) **`tiktoken`** (tokenizer de OpenAI, rápido, pero NO es el tokenizer del modelo de embeddings); (C) **el tokenizer real de BGE-m3** (vía `transformers`/`tokenizers`, el modelo de embeddings de B4).
- **Recomendación: (C) conceptualmente correcto pero diferido — en B3 usar (A)/(B) con el contador inyectable.** El "512 tokens" SOLO importa de verdad cuando los chunks pasan por el modelo de embeddings (B4), y ese límite lo define **el tokenizer de BGE-m3**. Como **los embeddings son B4**, en B3 alcanza con un contador aproximado, PERO el `ChunkingService` debe recibir el contador de tokens como **dependencia inyectable** (estrategia), de modo que B4 enchufe el tokenizer real de BGE-m3 sin reescribir el chunking. Recomendación operativa: en B3, contador por caracteres (A) o `tiktoken` (B) como proxy razonable, con la interfaz lista para (C). **Acción de gate**: confirmar que B4 reemplazará el contador por el de BGE-m3; decidir si en B3 alcanza la aproximación (recomendado) o ya se trae `tiktoken`.

**G5 — Formato de error: RFC 7807 vs handler de B2**
- B2 dejó `error_handlers.py` emitiendo `{"detail": ...}` plano (401/403). B3.1 pide RFC 7807 (`application/problem+json`).
- **Recomendación: RFC 7807 como formato ÚNICO de error de la API**, migrando los handlers de B2 a ese formato (auth/forbidden incluidos), manteniendo los cuerpos genéricos que B2 ya cuida (no leak de rol/acción). Un solo formato evita que el frontend (B6) maneje dos esquemas. **Acción de gate**: confirmar adopción de RFC 7807 end-to-end y la migración del handler de B2.

**G6 — RBAC en los endpoints: cómo se combina middleware (auth) + RbacService (authorize)**
- Hoy: `get_current_claims` (dependency, B2) autentica e inyecta `Claims`; `RbacService.authorize(claims, action, project_id)` autoriza (puro). Falta el patrón de composición en cada endpoint.
- **Recomendación**: una **dependency de autorización parametrizada** por `action` (p.ej. `require(Action.WRITE)`) que toma `Depends(get_current_claims)` + el `project_id` del path/body y llama `RbacService.authorize`. Así cada endpoint declara `claims = Depends(require(Action.WRITE))` y obtiene auth+authz en una línea, fail-closed (cualquier fallo → 401/403 vía los handlers). Para `sources`/`query`/`validate` el `project_id` viene del path/body; mapear acción→endpoint: `POST /sources`=WRITE, `POST /query`=READ, `POST /documents/generate`=WRITE, `POST /validate/test-case`=WRITE (confirmar la matriz exacta). **Acción de gate**: confirmar la matriz acción↔endpoint y de dónde sale el `project_id` en cada uno. Se formaliza en `sdd-design`.

**G7 — Whisper / audio-video (AD-006): ¿scope de B3 o diferido?**
- El roadmap pone Whisper en "B3/B4" y AD-006 (CPU vs GPU) está 🟡 sin confirmar.
- **Recomendación: FUERA de B3.** B3 entrega parsers de TEXTO (PDF/DOCX/TXT). Los `source.type` `transcript`/`video` se aceptan/validan a nivel `config` (AD-003) y se **encolan**, pero la transcripción (Whisper) se resuelve cuando se cierre AD-006 — candidato a **B4** (junto con la infra de embeddings/GPU). Así B3 no queda bloqueado por una decisión de infra ajena. **Acción de gate**: confirmar diferir Whisper; decidir si `transcript`/`video` se rechazan con "no soportado aún" o se encolan a un worker stub en B3.

---

## Próximo paso

`/sdd-spec` y `/sdd-design` para `bloque-3-api-ingesta`:
- **Spec**: requisitos Given/When/Then (RFC 2119) — gate B3.0 (request con JWT de org A solo ve datos de A vía HTTP; org_id inválido → 0 filas, no 500); `POST /sources` con PDF → chunks en DB con metadata correcta; RBAC (acción permitida → 200, denegada → 403); `config` inválido por `source.type` → 422; job que agota reintentos → dead-letter; aislamiento RLS sobre `chunks`/`sources` entre orgs; los 4 endpoints responden su contrato OpenAPI.
- **Design**: resolver formalmente G1 (org_id uuid + validación en el borde), G2 (ADR re-ingesta versioning+soft-delete), G3 (parsers), G4 (tokenizer inyectable), G5 (RFC 7807 único), G6 (dependency de autorización parametrizada + matriz acción↔endpoint), G7 (Whisper diferido). Definir la **capa de sesión async + ciclo de transacción por request con `set_tenant_guc`** (gate B3.0), la estructura de los adaptadores Arq/S3, los schemas Pydantic con discriminated unions, las migraciones `sources`/`chunks` con RLS, y la estrategia Strict TDD (fixtures PDF/DOCX/TXT, Valkey/MinIO de test, dos orgs para aislamiento).
- Luego `/sdd-tasks` para el checklist B3.0–B3.12.
