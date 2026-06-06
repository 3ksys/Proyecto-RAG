# Diseño Técnico — Bloque 3: API skeleton + Ingesta

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-3-api-ingesta` |
| Documento | Technical Design |
| Estado | Draft (design) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-04 |
| Branch | `3_api_ingesta` |
| Basado en | `proposal.md` (B3), `bloque-2-auth-rbac/design.md` (formato/profundidad), código heredado B0/B1/B2 |
| Depende de | **B1** (Postgres+pgvector `mobeats-kb-postgres-rw`/`mobeats_kb`, Valkey `mobeats-kb-valkey`, MinIO `mobeats-kb-minio`/`mobeats-kb-raw`) y **B2** (OIDCAuthAdapter, `get_current_claims`, `RbacService.authorize`, RLS de orgs/users/projects/project_roles, `set_tenant_guc`) |
| Habilita | **B4** (embeddings sobre los chunks persistidos), **B5** (RAG/generación reales cableados a los endpoints), **B6** (frontend que consume los 4 endpoints) |
| Principio rector | Hexagonal estricto (`import-linter`): el dominio/aplicación nunca conocen Arq/boto3/SQLAlchemy. La **cadena claims→GUC→RLS** se cierra en runtime (gate B3.0). Swap MinIO↔S3 / Valkey↔ElastiCache = values, cero código. |

> Este design materializa el **CÓMO** del proposal de B3. B1 dejó el sustrato (Postgres/Valkey/MinIO) y B2 la auth/RBAC, pero **la cadena claims→GUC→RLS quedó NO cableada en runtime** y **ningún endpoint de negocio existe**. B3 cierra el pipeline de ingesta de texto punta a punta (PDF → chunks en Postgres con RLS aplicada sobre el path HTTP real). Las 7 decisiones-gate del proposal (G1–G7) **ya están confirmadas por el equipo** — este documento las materializa, propone **ADR-019 (Arq config)** y **ADR-020 (parsers de texto)**, y formaliza **AD-007** (re-ingesta versioning+soft-delete) como **ADR-021**.

---

## 0. Resumen del enfoque + GATE B3.0 (el primer entregable, BLOQUEANTE)

A diferencia de B1 (infra declarativa) y al igual que B2, **B3 es CÓDIGO de aplicación Python** → **Strict TDD ACTIVO en sentido pleno** (§9). El test se escribe ANTES del código (RED → GREEN → REFACTOR), runner `pytest` (config en `pyproject.toml`: `asyncio_mode=auto`, `pythonpath=["src"]`, coverage branch).

El diseño se ordena alrededor de **una precondición no negociable**: cerrar la cadena `claims → GUC → RLS` en el ciclo de transacción HTTP **antes** de persistir o leer cualquier dato de negocio. Sin esto, B3.11/B3.12 son imposibles o silenciosamente inseguros (R1/R2/R3 del proposal).

```mermaid
graph TB
    subgraph k8s["ns: mobeats-kb-local"]
        PG["Postgres+pgvector (B1)<br/>mobeats-kb-postgres-rw / mobeats_kb<br/>RLS B2 + tablas sources/chunks (B3.11)"]
        VK["Valkey (B1)<br/>mobeats-kb-valkey<br/>cola Arq + dead-letter"]
        MINIO["MinIO (B1)<br/>mobeats-kb-minio<br/>bucket mobeats-kb-raw"]
    end
    subgraph api["FastAPI backend (request HTTP)"]
        MW["get_current_claims (B2)<br/>Bearer → AuthPort.verify_token<br/>→ request.state.claims"]
        REQDB["db_session dependency (B3.0)<br/>AsyncSession rol mobeats_app<br/>BEGIN → set_tenant_guc(conn, claims) → yield → COMMIT/ROLLBACK"]
        AUTHZ["require(Action) dependency (B3.2/G6)<br/>get_current_claims + RbacService.authorize"]
        EP["4 endpoints (B3.2)<br/>/sources /query /documents/generate /validate/test-case"]
        QADAP["ArqQueueAdapter (B3.4)<br/>QueuePort sobre Valkey"]
    end
    subgraph worker["Arq worker (FUERA del request HTTP)"]
        WJOB["ingest_source job (B3.7)<br/>set_tenant_guc(conn, job_claims) en su PROPIA txn"]
        PARSE["Parser PDF/DOCX/TXT (B3.8)"]
        CHUNK["ChunkingService.chunk (B3.9)<br/>TokenCounter inyectable"]
        SADAP["S3StorageAdapter (B3.5)<br/>StoragePort sobre aioboto3"]
    end
    Client["Cliente (Bearer JWT)"] -->|POST /projects/{id}/sources| MW
    MW --> AUTHZ
    AUTHZ --> EP
    EP -->|persist Source| REQDB
    REQDB --> PG
    EP -->|enqueue ingest_source + tenant ctx| QADAP
    QADAP --> VK
    VK -.dispara.-> WJOB
    WJOB --> SADAP
    SADAP -->|raw| MINIO
    WJOB --> PARSE --> CHUNK
    WJOB -->|persist chunks bajo RLS| PG
    style REQDB fill:#5c1a1a,color:#fff
    style WJOB fill:#5c4a1a,color:#fff
    style AUTHZ fill:#2d5016,color:#fff
```

### 0.1 El cableado GUC runtime — capa de sesión async (B3.0, la pieza crítica)

B2 dejó `set_tenant_guc(connection, claims)` (`infrastructure/persistence/postgres/tenant_guc.py`) — verificado: toma un `AsyncConnection`, ejecuta `set_config('app.current_org_id', :org, true)` y `set_config('app.current_project_ids', :pids, true)` (SET LOCAL, sin leak en pool). **Pero NADIE lo llama en el ciclo de transacción HTTP** — solo los tests. B3.0 crea esa capa.

**Nuevo archivo `infrastructure/persistence/postgres/session.py`** (el package existe, vacío):

```python
# infrastructure/persistence/postgres/session.py (esquemático)
from functools import lru_cache
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    # Runtime engine como mobeats_app (NO el owner mobeats_kb, que se usa solo en
    # migraciones). mobeats_app NO tiene BYPASSRLS → RLS siempre aplica.
    s = get_settings()
    return create_async_engine(s.app_database_url, pool_pre_ping=True)

@lru_cache(maxsize=1)
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)
```

> **Decisión de rol (G1/R1/R3):** el runtime conecta SIEMPRE como `mobeats_app` (sin BYPASSRLS). Se agrega `Settings.app_database_url` (`postgresql+asyncpg://mobeats_app:<secret>@mobeats-kb-postgres-rw:5432/mobeats_kb`). El `Settings.database_url` heredado (rol owner `mobeats_kb`) queda RESERVADO a Alembic (`env.py`), nunca al runtime. Son roles distintos, misma base — exactamente la separación que documenta `settings.py` de B2.

**Nueva dependency de transacción por request `api/dependencies.py` → `get_db_session`:**

```python
# api/dependencies.py (añadido B3.0)
async def get_db_session(
    request: Request,
    sessionmaker: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> AsyncIterator[AsyncSession]:
    """Una transacción por request, con el GUC del tenant seteado ANTES de toda query.

    Orden NO negociable:
      1. abrir AsyncSession + BEGIN
      2. leer request.state.claims (lo inyectó get_current_claims de B2)
      3. set_tenant_guc(conn, claims)  ← SET LOCAL, antes de cualquier query de negocio
      4. yield session  (el endpoint corre sus queries DENTRO de esta txn)
      5. COMMIT en éxito / ROLLBACK en excepción → el SET LOCAL se descarta solo
    """
    claims = getattr(request.state, "claims", None)
    async with sessionmaker() as session:
        async with session.begin():               # BEGIN
            if claims is not None:
                conn = await session.connection()
                await set_tenant_guc(conn, claims)  # SET LOCAL antes de las queries
            yield session                           # COMMIT/ROLLBACK al salir del with
```

> **Por qué el GUC va DENTRO de `session.begin()` y no en un middleware ASGI global:** el `SET LOCAL` solo vive dentro de una transacción; debe setearse en la MISMA txn donde corren las queries de negocio. Una dependency garantiza ese acoplamiento (misma sesión, misma txn) y se compone con `get_current_claims` (que ya corrió y dejó los claims en `request.state`). Un middleware ASGI tendría que gestionar la txn fuera del ciclo de la sesión del endpoint → frágil. La regla de oro de B2 (§6.4) se respeta: `SET LOCAL`/`is_local=true` SIEMPRE, NUNCA `SET` global (el pool reusa conexiones → fuga entre orgs, R7).

> **Orden de dependencies:** `get_current_claims` (B2) DEBE ejecutarse antes que `get_db_session` para que `request.state.claims` exista. Se garantiza componiéndolas: la dependency `require(Action)` (§3) depende de `get_current_claims`, y los endpoints declaran AMBAS — FastAPI resuelve `get_current_claims` primero porque `require` lo encadena. Para endpoints que tocan DB, `get_db_session` lee `request.state.claims` ya poblado. Si por orden de declaración `claims` fuese `None`, la dependency NO setea GUC → las queries ven `app.current_org_id` vacío → `NULLIF(...)::uuid` → 0 filas (fail-safe, nunca otra org, nunca 500).

### 0.2 Validación de `org_id`/`project_ids` como uuid en el borde (G1, pre-cast → 401, R2)

`Claims.org_id` es **`str` libre** y `project_ids: tuple[str, ...]` (verificado en `ports/auth_port.py`). La RLS de B2 castea `::uuid`. Si un claim trae un `org_id` no-uuid, el cast SQL revienta → **500**. G1 (opción A confirmada) exige que **los claims lleven uuid** y que el backend lo **valide en el borde, rechazando 401 ANTES de que el valor llegue al cast SQL**.

**Dónde validar:** en el `OIDCAuthAdapter` (B2), al construir los `Claims` desde el JWT decodificado — es el único punto que mapea JWT→dominio. Se agrega validación post-decode:

```python
# infrastructure/adapters/auth/oidc_adapter.py — al mapear a Claims (B3.0)
import uuid
def _require_uuid(value: str, field: str) -> str:
    try:
        uuid.UUID(value)            # valida formato; NO transforma el string
    except (ValueError, AttributeError, TypeError) as exc:
        raise AuthError(f"claim {field} is not a valid uuid") from exc  # → 401
    return value
# ... org_id = _require_uuid(payload["org_id"], "org_id")
#     project_ids = tuple(_require_uuid(p, "project_ids[]") for p in payload.get("project_ids", []))
```

> **Decisión de tipo del dataclass (G1):** `Claims.org_id` se mantiene como `str` (el dataclass es un value object OIDC-agnóstico; un uuid es un string válido). NO se cambia a `uuid.UUID` para no acoplar el contrato del puerto a un tipo de Postgres y porque `set_tenant_guc` bindea el string tal cual. La **garantía** la da la validación en el borde: si el adapter aceptó el token, `org_id`/`project_ids` SON uuids válidos. Así `set_tenant_guc` nunca pasa basura al cast `::uuid`. Esto convierte el 500 potencial (R2) en un 401 limpio en el borde de auth. **Test obligatorio (§9):** token con `org_id="org-abc"` → 401, NUNCA 500, NUNCA llega a una query.

### 0.3 El worker setea el GUC en su PROPIA transacción (fuera del request HTTP)

El ingestion worker (B3.7) corre **fuera de un request HTTP** → no hay `request.state.claims`. El tenant viaja en el **payload del job** (§4.3). El worker reconstruye un `Claims` mínimo (solo `org_id`/`project_ids`, lo que la RLS necesita) y llama `set_tenant_guc` en la transacción donde persiste los chunks:

```python
# infrastructure/workers/ingest.py (esquemático)
async def ingest_source(ctx, *, org_id, project_ids, source_id, storage_key, ...):
    sessionmaker = ctx["sessionmaker"]      # inyectado en el worker startup
    tenant = Claims(sub="worker", org_id=org_id, project_ids=tuple(project_ids),
                    roles={}, jti="", exp=0)
    async with sessionmaker() as session:
        async with session.begin():
            await set_tenant_guc(await session.connection(), tenant)  # mismo helper, misma garantía
            # ... persistir chunks bajo RLS (WITH CHECK valida org_id == GUC)
```

> **Mismo helper, mismo invariante:** el worker conecta también como `mobeats_app` (sin BYPASSRLS) y usa el MISMO `set_tenant_guc`. La RLS aplica idéntico en el path HTTP y en el path del worker. El `org_id` del job ya fue validado como uuid en el borde (el endpoint que encoló lo tomó de `claims` verificados, §0.2). Si el worker persistiera con un `org_id` que no matchea el GUC, el `WITH CHECK` de la policy lo rechaza (defensa en profundidad).

---

## 1. FastAPI scaffold + RFC 7807 (B3.1) — G5 → ADR/decisión de formato único

### 1.1 App structure y registro de routers

`api/main.py` ya existe (`/health` + `register_exception_handlers` + lifespan placeholder). B3.1 lo extiende:

- **Lifespan:** abre el `AsyncEngine` (warm-up `pool_pre_ping`) en startup y lo cierra (`engine.dispose()`) en shutdown. Reemplaza el `# B3+` actual.
- **Routers:** `app.include_router(...)` para los 4 routers de `api/routers/` (nuevo package), con `tags`/`summary` para que OpenAPI quede autodocumentado.
- **OpenAPI:** los response models Pydantic (§2) generan el schema automáticamente; cada endpoint declara `responses={...}` para documentar los códigos de error (401/403/422 con el media type `application/problem+json`).

### 1.2 RFC 7807 como formato ÚNICO de error (G5)

B2 emite `{"detail": ...}` plano (`error_handlers.py`, verificado: `_GENERIC_401`/`_GENERIC_403`). G5 (confirmado) manda **migrar a RFC 7807** (`application/problem+json`) como formato único end-to-end, manteniendo los cuerpos genéricos que B2 ya cuida (no-leak de motivo/rol/acción).

**Modelo `ProblemDetail` (Pydantic, en `api/schemas/problem.py`):**

```python
class ProblemDetail(BaseModel):
    type: str = "about:blank"     # URI del tipo de problema (o about:blank)
    title: str                    # resumen legible y ESTABLE del tipo (no del caso)
    status: int                   # código HTTP (espejo del status line)
    detail: str | None = None     # explicación del caso concreto (genérica en auth)
    instance: str | None = None   # URI/ruta del request que falló
```

**Migración de los handlers de B2** (`error_handlers.py`): los dos handlers existentes (`_auth_error_handler` → 401, `_forbidden_error_handler` → 403) cambian el `content` plano por un `ProblemDetail` serializado con `media_type="application/problem+json"`. Se mantiene:
- el `WWW-Authenticate: Bearer` en los 401 (RFC 6750),
- los cuerpos genéricos (`title: "Unauthorized"` / `"Forbidden"`, sin filtrar el motivo — el detalle real sigue yendo SOLO al log).

**Handlers nuevos de B3.1:**
- `RequestValidationError` (Pydantic/FastAPI, p.ej. `config` inválido por `source.type`) → **422** `application/problem+json` con `title: "Unprocessable Entity"` y `detail` con los errores de validación (esto SÍ puede ser específico — es input del cliente, no un oracle de seguridad).
- Un handler catch-all `Exception` → **500** `ProblemDetail` genérico (sin stack trace al cliente; trace al log). Cierra el riesgo de que un error no mapeado filtre internals.

> **Por qué un formato único (G5):** dos esquemas de error obligarían al frontend (B6) a manejar `{"detail"}` y `problem+json`. Un solo `application/problem+json` es estándar, autodescriptivo (`type`/`title`/`status`/`instance`) y mantiene el no-leak de auth. La migración del handler de B2 es de bajo riesgo (los tests de B2 que asertan `{"detail": ...}` se actualizan al nuevo shape — se documenta en `tasks.md` como cambio de contrato consciente).

---

## 2. Los 4 endpoints — contrato + RBAC, sin lógica pesada (B3.2)

Routers en `api/routers/` (nuevo package), schemas Pydantic en `api/schemas/` (nuevo package). Cada endpoint compone `require(Action)` (§3, auth+RBAC en una línea) y, los que tocan DB, `get_db_session` (§0.1).

### 2.1 Contratos (request/response Pydantic)

| Endpoint | Action (G6) | project_id de | Comportamiento B3 | Response |
|----------|-------------|---------------|-------------------|----------|
| `POST /projects/{project_id}/sources` | **WRITE** | path | valida `config` por `source.type` (§5), persiste `Source` (DB, bajo RLS), **encola** `ingest_source` | `201` `{ source_id, job_id, status }` |
| `POST /query` | **READ** | body | valida payload, autoriza READ; **NO** corre RAG (B5) | `200` contrato `{ answer: null, sources: [], status: "not_implemented_until_b5" }` |
| `POST /documents/generate` | **WRITE** | body | valida, autoriza WRITE, **encola** un job stub; generación real es B5 | `202` `{ job_id, status_url }` |
| `POST /validate/test-case` | **WRITE** | body | valida, autoriza WRITE; validador real es B5 | `200` contrato `{ is_valid: null, issues: [], status: "not_implemented_until_b5" }` |

> **Matriz acción↔endpoint (G6 confirmada):** `/sources`=WRITE (ingiere → escribe), `/query`=READ (consulta → lee), `/documents/generate`=WRITE (produce artefacto), `/validate/test-case`=WRITE (operación de evaluación que el roadmap clasifica como escritura). La matriz es DATO del design — `sdd-tasks`/`sdd-apply` no la re-litigan.

**Esquemas (esquemático, `api/schemas/`):**

```python
# sources.py
class CreateSourceRequest(BaseModel):
    name: str
    config: SourceConfig          # discriminated union por type (§5)
class CreateSourceResponse(BaseModel):
    source_id: str
    job_id: str
    status: str = "queued"

# query.py
class QueryRequest(BaseModel):
    project_id: str
    question: str
    top_k: int = 10
class QueryResponse(BaseModel):       # contrato; relleno real en B5
    answer: str | None = None
    sources: list[dict] = []
    status: str = "not_implemented_until_b5"
```

> **`/query`/`/validate` devuelven contrato, NO 501:** responden `200` con la **forma** definitiva (campos nulos + `status` explícito) para que B6 desarrolle contra el contrato estable y B5 solo cablee la lógica sin cambiar el schema. `/documents/generate` SÍ encola (devuelve `202 + job_id`) porque el patrón de generación asíncrona ya queda fijado.

### 2.2 El endpoint que cierra el entregable — `POST /sources`

```python
# api/routers/sources.py (esquemático)
@router.post("/projects/{project_id}/sources", status_code=201,
             response_model=CreateSourceResponse,
             responses={401: {"model": ProblemDetail}, 403: {"model": ProblemDetail},
                        422: {"model": ProblemDetail}})
async def create_source(
    project_id: str,
    body: CreateSourceRequest,
    claims: Claims = Depends(require(Action.WRITE)),     # auth + RBAC (§3)
    session: AsyncSession = Depends(get_db_session),     # txn + GUC ya seteado (§0.1)
    queue: QueuePort = Depends(get_queue_port),          # §4
) -> CreateSourceResponse:
    # 1. construir la Source (id generado, org_id de claims, project_id del path)
    # 2. persistir vía el repositorio (INSERT bajo RLS — WITH CHECK valida org_id==GUC)
    # 3. encolar ingest_source con el tenant context (§4.3)
    # 4. devolver source_id + job_id
```

> **`org_id` del endpoint:** NUNCA del body/path del cliente — SIEMPRE de `claims.org_id` (verificado + validado uuid en §0.2). El `project_id` viene del path y `require(Action.WRITE)` ya validó que el usuario es miembro de ese proyecto (RbacService). El INSERT corre bajo RLS: aunque alguien forjara el body, el `WITH CHECK` rechaza un `org_id` que no matchee el GUC.

---

## 3. RBAC en endpoints — dependency `require(Action)` (B3.2, G6)

`RbacService.authorize(claims, action, project_id)` ya está implementado y es puro (verificado: membresía vía `project_ids` + matriz `_PERMISSIONS`, lanza `ForbiddenError`). `Action` ya define `READ/WRITE/DELETE/ADMIN`. Falta la **composición** en los endpoints. G6 (confirmado) → **dependency parametrizada por acción**.

**Nuevo: `api/dependencies/rbac.py` (o función en `api/dependencies.py`) → `require`:**

```python
def require(action: str) -> Callable[..., Awaitable[Claims]]:
    """Dependency factory: compone auth (B2) + RBAC (B2) en una línea por endpoint.

        claims: Claims = Depends(require(Action.WRITE))
    """
    async def _dep(
        request: Request,
        claims: Claims = Depends(get_current_claims),       # auth (B2) → 401
        rbac: RbacService = Depends(get_rbac_service),
    ) -> Claims:
        project_id = _resolve_project_id(request)           # del path o del body
        rbac.authorize(claims, action, ProjectId(project_id))  # → ForbiddenError → 403
        return claims
    return _dep
```

> **De dónde sale el `project_id` (G6):** para `/sources` viene del **path** (`/projects/{project_id}/sources`) — fácil y seguro. Para `/query`/`/documents/generate`/`/validate/test-case` viene del **body** (`project_id` en el payload Pydantic). `_resolve_project_id` lo extrae del path param si existe, si no del body parseado. **Decisión:** los endpoints de body declaran el `project_id` como campo Pydantic obligatorio; `require` lo lee tras la validación del body. Si falta → 422 (validación) antes que el RBAC.

> **Fail-closed:** cualquier fallo en la cadena → excepción → 401/403 vía los handlers RFC 7807. NUNCA un endpoint protegido responde 200 sin pasar auth+RBAC. `get_rbac_service` se agrega al composition root (`RbacService` es puro, sin estado → singleton trivial).

---

## 4. Cola Arq (B3.3) + QueuePort adapter (B3.4) — ADR-019

### 4.1 Configuración Arq (ADR-008 ya decidió Arq; ADR-019 fija el cómo)

**Arq** (async, Redis-native) sobre el Valkey de B1 (`redis_url` ya en `Settings`). `arq` ya está en deps. Adaptador en `infrastructure/adapters/queue/` (package vacío existe). `arq` jamás se importa fuera de ese package (contrato `import-linter`).

```python
# infrastructure/adapters/queue/settings.py — WorkerSettings de Arq (ADR-019)
class WorkerSettings:
    functions = [ingest_source, generate_document_stub]   # tasks registradas
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_tries = 4                  # reintentos antes de dead-letter
    retry_jobs = True
    job_timeout = 300              # 5 min por job de ingesta
    keep_result = 3600             # status consultable 1h
    on_startup = _worker_startup   # construye sessionmaker/adapters en ctx
    on_shutdown = _worker_shutdown
```

### 4.2 Retry + dead-letter (R4)

Arq reintenta hasta `max_tries` con backoff exponencial nativo (`Retry`/`defer_by`). Al agotar intentos, Arq marca el job como `failed` (no lo pierde — `keep_result` lo deja consultable). **Dead-letter explícito:** una `on_job_failure`/wrapper que, al agotar `max_tries`, persiste el job fallido en una lista Valkey dedicada (`arq:dead-letter`) con el payload + el último error, y marca la `Source` como `status="failed"` (§7.4). Así no hay fail-open: un job que falla NUNCA se da por exitoso (R4).

> **Anti-patrón prohibido (R4):** un `try/except` en el job que se trague el error y retorne normal → el job aparecería como exitoso con 0 chunks. La excepción del parser/chunking DEBE propagar para que Arq cuente el intento y, al agotarse, mande a dead-letter. **Test obligatorio (§9):** job que falla `max_tries` veces → aterriza en dead-letter, la `Source` queda `failed`, NO `completed`.

### 4.3 Contrato del job — tenant context incluido (la decisión clave)

El job de la cola corre fuera del request → **debe llevar el tenant en el payload** (§0.3). El `enqueue` serializa:

```python
# payload de ingest_source (serializable por Arq → msgpack)
{
    "org_id": str,              # de claims.org_id (uuid validado en el borde, §0.2)
    "project_ids": list[str],   # de claims.project_ids (uuids validados)
    "source_id": str,
    "source_type": str,         # SourceType.value
    "config": dict,             # config ya validado por la discriminated union (§5)
    "storage_key": str | None,  # key del raw en S3 (si aplica al tipo)
}
```

**QueuePort adapter (`ArqQueueAdapter`)** implementa el ABC (`enqueue(task_name, payload, queue) -> job_id`, `get_status(job_id) -> dict`):

```python
class ArqQueueAdapter(QueuePort):
    def __init__(self, pool: ArqRedis) -> None: self._pool = pool
    async def enqueue(self, task_name, payload, queue="default") -> str:
        job = await self._pool.enqueue_job(task_name, **payload, _queue_name=queue)
        return job.job_id
    async def get_status(self, job_id) -> dict:
        # JobStatus de Arq → dict {status, result, error}
        ...
```

> **El tenant NUNCA se infiere en el worker** — viaja explícito en el payload, tomado de `claims` ya verificados en el endpoint. Esto cierra el agujero de "worker sin contexto de tenant" y permite que `set_tenant_guc` (§0.3) aplique RLS idéntica al path HTTP. Los `project_ids` van por si una query del worker necesitara scope de proyecto (la RLS actual filtra por `org_id`, pero el payload deja la puerta abierta sin re-trabajo).

---

## 5. StoragePort adapter S3 (B3.5)

`StoragePort` ABC ya existe (`put_object`/`get_object`/`delete_object`, async, verificado). `aioboto3` ya está en deps. Adaptador en `infrastructure/adapters/storage/` (package vacío existe). `aioboto3`/`boto3` jamás fuera de ahí (`import-linter` — `boto3`/`aioboto3` ya están en la lista `forbidden_modules`).

```python
# infrastructure/adapters/storage/s3_adapter.py (esquemático)
class S3StorageAdapter(StoragePort):
    def __init__(self, *, endpoint_url, access_key, secret_key, region) -> None:
        self._session = aioboto3.Session()
        self._kwargs = {"endpoint_url": endpoint_url, "aws_access_key_id": access_key,
                        "aws_secret_access_key": secret_key, "region_name": region}
    async def put_object(self, bucket, key, data, content_type="application/octet-stream"):
        async with self._session.client("s3", **self._kwargs) as s3:
            await s3.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)
    # get_object / delete_object análogos
```

### 5.1 Config MinIO (local) / S3 (AWS) — swap por values (regla de oro §1.1)

| Setting | Local (MinIO) | AWS (S3) |
|---------|---------------|----------|
| `storage_endpoint_url` | `http://mobeats-kb-minio:9000` | `None` (S3 real, endpoint default) |
| `storage_access_key` / `storage_secret_key` | del Secret `mobeats-kb-minio-secret` | IAM role / IRSA (sin keys en values) |
| `storage_bucket_raw` | `mobeats-kb-raw` | `mobeats-kb-raw` (mismo nombre lógico) |
| `storage_region` | `us-east-1` (MinIO ignora) | región real |

> **Cero código en el swap:** `endpoint_url=None` hace que `aioboto3` apunte a S3 real; con MinIO se setea el endpoint del Service. El bucket `mobeats-kb-raw` es el mismo nombre lógico en ambos. En AWS las credenciales vienen por IAM (IRSA) — el adapter no las hardcodea. Settings nuevos: `storage_endpoint_url`, `storage_access_key`, `storage_secret_key`, `storage_region`, `storage_bucket_raw`.

---

## 6. AD-003 — config schema por `source.type` (B3.6)

`SourceType` (verificado): `google_drive`, `openproject`, `transcript`, `video`, `manual`. La entidad `Source.config` queda `dict[str, object]` opaco (su docstring lo dice). La validación vive en la **capa API** vía **Pydantic discriminated unions** (`Field(discriminator="type")`).

```python
# api/schemas/source_config.py (esquemático)
class GoogleDriveConfig(BaseModel):
    type: Literal["google_drive"]
    folder_id: str
class OpenProjectConfig(BaseModel):
    type: Literal["openproject"]
    project_identifier: str
    api_url: str
class TranscriptConfig(BaseModel):      # B3: se valida y ENCOLA; Whisper es B4+ (G7)
    type: Literal["transcript"]
    meeting_id: str
class VideoConfig(BaseModel):           # idem transcript (G7)
    type: Literal["video"]
    video_url: str
class ManualConfig(BaseModel):
    type: Literal["manual"]
    filename: str
    content_type: str                   # application/pdf | .../vnd...docx | text/plain

SourceConfig = Annotated[
    GoogleDriveConfig | OpenProjectConfig | TranscriptConfig | VideoConfig | ManualConfig,
    Field(discriminator="type"),
]
```

> **`type` inválido o `config` mal formado → 422** (`RequestValidationError` → handler RFC 7807, §1.2). Cada tipo válido/ inválido se cubre con unit tests del schema (§9). **Whisper diferido (G7):** `transcript`/`video` se VALIDAN a nivel config y se aceptan/encolan, pero el worker, al ver esos tipos en B3, los marca `status="pending_transcription"` (stub) — la transcripción Whisper es B4+ cuando cierre AD-006. NO se rechazan (no romper el contrato), NO se parsean en B3.

---

## 7. Ingestion worker (B3.7) + parsers (B3.8) + chunking (B3.9)

### 7.1 Flujo del worker (`infrastructure/workers/ingest.py`)

```
ingest_source(job):
  1. (si el tipo trae archivo) descargar el contenido de la fuente
  2. guardar el RAW en S3/MinIO vía StoragePort.put_object(bucket=raw, key=...)   [B3.5]
  3. parsear el raw → texto limpio vía el Parser del content_type                  [B3.8]
  4. chunkear el texto vía ChunkingService.chunk (TokenCounter inyectable)         [B3.9]
  5. materializar Chunks (org_id, project_id, source_id, source_url, chunk_index,
     language, embedding=None) y persistirlos bajo RLS (set_tenant_guc, §0.3)      [B3.11]
  6. marcar la Source status="completed" (o "failed" → dead-letter, §4.2)
```

`IngestDocumentUseCase` (hoy `pass`, depende solo de puertos) materializa los pasos 1-5; el worker es el adaptador que lo dispara y le inyecta los puertos concretos + el sessionmaker. La rama embedding/search queda **diferida** (chunks SIN embedding — B4).

### 7.2 Parsers (B3.8) — interfaz `Parser` por formato (G3) → ADR-020

```python
# infrastructure/parsers/base.py
class Parser(abc.ABC):
    @abc.abstractmethod
    def parse(self, raw: bytes) -> str: ...   # bytes → texto limpio

# pdf_parser.py   → pypdf.PdfReader, concatena páginas
# docx_parser.py  → python-docx, concatena párrafos
# txt_parser.py   → charset-normalizer detecta encoding → decode nativo
```

| Formato | content_type | Librería (G3) | Nota |
|---------|--------------|---------------|------|
| PDF | `application/pdf` | **`pypdf`** | puro Python, liviano; `pdfplumber` se reserva si aparecen PDFs con tablas/columnas |
| DOCX | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | **`python-docx`** | estándar de facto |
| TXT | `text/plain` | lectura nativa + **`charset-normalizer`** | detección de encoding |

> **Selección por content_type (no por extensión):** una `ParserRegistry` mapea `content_type → Parser`. El worker resuelve el parser por el `content_type` de la Source/objeto. Un tipo no soportado → `Source` marcada `failed` con motivo claro, NUNCA crash del worker (R5). **Manejo de error por parser (R5):** PDF escaneado/sin texto → el parser devuelve texto vacío → el worker marca `failed` ("no extractable text"), no produce chunks vacíos. DOCX corrupto → excepción del parser → capturada por el worker → `failed` + dead-letter. **Deps nuevas:** `pypdf`, `python-docx`, `charset-normalizer`.

### 7.3 Chunking (B3.9) — TokenCounter INYECTABLE (G4, la decisión de extensibilidad)

`ChunkingService` hoy aproxima ~4 chars/token y `chunk()` devuelve `[]` (verificado). G4 (confirmado) → el contador de tokens es una **dependencia inyectable** (estrategia), de modo que B4 enchufe el tokenizer real de BGE-m3 sin reescribir el pipeline.

```python
# application/services/chunking.py — TokenCounter como protocolo inyectable
class TokenCounter(Protocol):
    def count(self, text: str) -> int: ...      # tokens en un texto

class CharTokenCounter:                          # default B3 (proxy ~4 chars/token)
    def __init__(self, chars_per_token: int = 4) -> None: self._cpt = chars_per_token
    def count(self, text: str) -> int: return max(1, len(text) // self._cpt)

# (B4 enchufa un BgeTokenCounter que envuelve el tokenizer de BGE-m3 — MISMO Protocol)

class ChunkingService:
    def __init__(self, chunk_size=512, overlap_ratio=0.10,
                 token_counter: TokenCounter | None = None) -> None:
        self._chunk_size = chunk_size
        self._overlap = int(chunk_size * overlap_ratio)
        self._counter = token_counter or CharTokenCounter()   # default proxy
    def chunk(self, text: str, language: str = "en") -> list[str]:
        # divide en chunks de ~512 tokens (medidos por self._counter), 10% overlap,
        # preservando límites de oración cuando se pueda. Devuelve list[str].
```

> **Por qué inyectable y NO `tiktoken` hardcodeado (G4):** el "512 tokens" SOLO importa de verdad cuando los chunks pasan por el modelo de embeddings (B4), y ese límite lo define el tokenizer de BGE-m3 — que NO es ni `tiktoken` ni chars. En B3 (sin embeddings) un contador por caracteres es proxy suficiente; lo crítico es que el `TokenCounter` sea un **Protocol inyectable**, así B4 pasa un `BgeTokenCounter` al constructor sin tocar la lógica de chunking (R6). `CharTokenCounter` es el default de B3. `ChunkingService` queda PURO (sin import de infra — vive en `application/`, lo verifica `import-linter`). **Test obligatorio (§9):** chunk_size/overlap/boundaries con un `TokenCounter` fake determinístico (no dependés de la heurística real).

### 7.4 Persistencia de chunks bajo RLS

Los Chunks se persisten en la txn del worker con `set_tenant_guc` ya seteado (§0.3). El INSERT corre como `mobeats_app` (sin BYPASSRLS); el `WITH CHECK` de la policy de `chunks` (§8) valida `org_id == GUC`. La `Source` se actualiza a `completed`/`failed` en la misma o en una txn subsiguiente con el mismo tenant.

---

## 8. Modelo de datos `sources` + `chunks` + RLS (B3.11) — migración Alembic

Migración hand-written DDL (NO autogenerate, igual que B2 — el `target_metadata=None` del `env.py` lo confirma). Nueva revisión con `down_revision = "a1b2c3d4e5f6"` (la de B2). Replica EXACTAMENTE el patrón endurecido de B2 (verificado en la migración RLS): `UNIQUE(id, org_id)` para FKs compuestas, `NULLIF(current_setting('app.current_org_id', true), '')::uuid`, USING+WITH CHECK, ENABLE+FORCE, grants DML a `mobeats_app`.

```sql
-- sources: una fuente de ingesta por proyecto
CREATE TABLE sources (
    id          uuid PRIMARY KEY,
    org_id      uuid NOT NULL REFERENCES orgs(id),
    project_id  uuid NOT NULL,
    name        text NOT NULL,
    source_type text NOT NULL CHECK (source_type IN
                  ('google_drive','openproject','transcript','video','manual')),
    config      jsonb NOT NULL DEFAULT '{}'::jsonb,
    source_url  text,
    status      text NOT NULL DEFAULT 'queued'   -- queued|processing|completed|failed|pending_transcription
                  CHECK (status IN ('queued','processing','completed','failed','pending_transcription')),
    version     integer NOT NULL DEFAULT 1,       -- re-ingesta (§8.1 / ADR-021)
    created_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,                      -- soft-delete (NULL = activa)
    UNIQUE (id, org_id),                          -- para la FK compuesta de chunks
    FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)  -- cross-tenant integrity (R3)
);

-- chunks: fragmentos de texto de una source (SIN embedding en B3 — B4)
CREATE TABLE chunks (
    id          uuid PRIMARY KEY,
    org_id      uuid NOT NULL REFERENCES orgs(id),
    project_id  uuid NOT NULL,
    source_id   uuid NOT NULL,
    text        text NOT NULL,
    source_type text NOT NULL,
    source_url  text NOT NULL DEFAULT '',
    chunk_index integer NOT NULL,
    language    text NOT NULL DEFAULT 'en',
    version     integer NOT NULL DEFAULT 1,       -- coincide con la version de la source
    -- embedding  vector(1024)  ← B4 (columna + índice ivfflat/hnsw NO en B3)
    created_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,                      -- soft-delete (§8.1)
    FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id),  -- composite FK (R3)
    FOREIGN KEY (source_id, org_id)  REFERENCES sources(id, org_id)    -- chunk atado a su source EN el tenant
);
CREATE INDEX ix_chunks_source_active ON chunks (source_id) WHERE deleted_at IS NULL;
```

**RLS (idéntico patrón a B2):**

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON sources TO mobeats_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON chunks  TO mobeats_app;
ALTER TABLE sources ENABLE ROW LEVEL SECURITY;  ALTER TABLE sources FORCE ROW LEVEL SECURITY;
ALTER TABLE chunks  ENABLE ROW LEVEL SECURITY;  ALTER TABLE chunks  FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation_sources ON sources FOR ALL
    USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
CREATE POLICY tenant_isolation_chunks ON chunks FOR ALL
    USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
```

> **Por qué FKs compuestas `(project_id, org_id)` y `(source_id, org_id)` (R3):** mismo cierre de integridad cross-tenant que B2 en `project_roles`. La FK se valida como owner de la constraint y NO está sujeta a la RLS de la tabla referida — sin el `org_id` en la FK, un atacante con GUC=org A podría crear un chunk con `org_id=A` apuntando a una `source` de org B. Atando `(source_id, org_id)` y `(project_id, org_id)`, el chunk solo puede referenciar recursos del MISMO tenant. **`source_url` en chunks** captura la metadata multi-tenant first-class del proposal. **Sin columna embedding en B3** — la agrega B4 (columna `vector(1024)` + índice). **Test obligatorio (§9):** aislamiento entre 2 orgs sobre `sources`/`chunks` (org A no ve los de B), WITH CHECK rechaza INSERT con org_id != GUC.

---

## 9 → 8.1. Re-ingesta: versioning + soft-delete (B3.10, G2) — ADR-021

G2 (opción A confirmada): re-ingestar una fuente **no borra** los chunks viejos — los marca `deleted_at` y crea la nueva tanda con `version+1`. Las lecturas filtran `WHERE deleted_at IS NULL`.

**Flujo de re-ingesta (en el worker, atómico en una txn):**

```
re-ingest(source_id):
  1. leer la source → version_actual = N
  2. UPDATE chunks SET deleted_at = now() WHERE source_id = :sid AND deleted_at IS NULL  -- soft-delete tanda N
  3. UPDATE sources SET version = N+1, status = 'processing' WHERE id = :sid
  4. INSERT de los nuevos chunks con version = N+1, deleted_at = NULL                     -- tanda N+1 activa
  5. UPDATE sources SET status = 'completed'
  (todo bajo set_tenant_guc → RLS aplica; la txn garantiza que no hay ventana sin chunks)
```

> **Por qué versioning+soft-delete y NO replace (G2/R10):** (1) auditoría/rollback — la tanda vieja queda recuperable; (2) **no hay ventana sin chunks** — el replace (DELETE+INSERT) deja un hueco entre borrar e insertar; con soft-delete dentro de UNA txn, las lecturas SIEMPRE ven una tanda consistente. Costo: el filtro `WHERE deleted_at IS NULL` en toda lectura (B4/B5) + un job de purga futuro de versiones viejas. El índice parcial `ix_chunks_source_active ... WHERE deleted_at IS NULL` mantiene las lecturas activas eficientes. **Test obligatorio (§9):** re-ingestar → la tanda vieja queda `deleted_at` no-NULL (invisible al filtro), la nueva `version=2` activa; `version` de la source incrementa.

---

## 9. Estrategia Strict TDD (B3 = código de aplicación → TDD PLENO)

Runner `pytest` (config existente). Deps de test ya disponibles (verificado): `pytest`, `pytest-asyncio`, `pytest-cov`, `testcontainers`, `httpx`, `pytest-httpx`, `fakeredis`. Se reutiliza el `conftest.py` de B2 (par RSA + `make_jwt_token` + `fake_jwks`) para forjar JWTs en los tests HTTP. El test de RLS de B2 (`tests/integration/test_rls_multitenancy.py`) es el **molde** del test de aislamiento del gate B3.0 — misma infra (testcontainers Postgres `postgres:16`, `alembic upgrade head`, conexión como `mobeats_app`).

### 9.1 Unit tests (lógica pura, sin I/O)

| Test | Qué verifica |
|------|--------------|
| **Chunking** (size/overlap/boundaries) | con un `TokenCounter` fake determinístico: chunks de ~512 "tokens", 10% overlap, texto corto → 1 chunk, vacío → []; el contador es inyectado (no se depende de la heurística real) |
| **Config schema AD-003** | cada `source.type` válido parsea; `type` desconocido → error; campos faltantes por tipo → error; discriminated union enruta al modelo correcto |
| **Parsers (fixtures)** | PDF/DOCX/TXT de fixtures → texto esperado; PDF sin texto → vacío (worker marca failed); DOCX corrupto → excepción; TXT con encoding no-utf8 → decodifica vía charset-normalizer |
| **`require(Action)` × endpoint** | matriz acción↔endpoint: rol suficiente → claims devueltos; insuficiente → ForbiddenError(403); no-miembro → 403; resolución de project_id (path vs body) |
| **Validación uuid en el borde (G1)** | claim `org_id`/`project_ids[]` no-uuid → AuthError (401) ANTES de cualquier query; uuid válido → pasa |

### 9.2 Integration tests (flujo E2E + seguridad)

| Test | Setup | Esperado |
|------|-------|----------|
| **Gate B3.0 — aislamiento RLS por el path HTTP real** | TestClient + JWT de org A (fixtures B2) + testcontainers Postgres con migración B2+B3 aplicada; endpoint que lee `sources`/`chunks` | request de org A **solo** ve datos de org A; org B no ve nada de A |
| **Gate B3.0 — org_id inválido → 401, no 500** | JWT con `org_id="org-abc"` (no uuid) | **401** (validación en el borde), NUNCA 500 por el cast `::uuid` |
| **Gate B3.0 — sin GUC → 0 filas** | request sin claims / claims sin org_id válido | 0 filas (fail-safe), nunca otra org |
| **Ingesta E2E PDF → chunks** | testcontainers Postgres + MinIO; `POST /sources` con PDF (fixture) vía path HTTP real + JWT | chunks en Postgres con metadata correcta (org_id, project_id, source_url, chunk_index) bajo RLS |
| **RBAC por endpoint** | JWT rol `viewer` → `POST /sources` (WRITE) | **403** RFC 7807; rol `analyst` → 201 |
| **config inválido por type** | `POST /sources` con config que no matchea el type | **422** `application/problem+json` |
| **Cola: encola y procesa con retry** | Arq + fakeredis/Valkey; job que procesa OK | Source `completed`, chunks persistidos |
| **Cola: dead-letter (R4)** | job que falla `max_tries` veces | aterriza en `arq:dead-letter`, Source `failed`, NUNCA `completed` |
| **Re-ingesta versioning (G2)** | ingestar, luego re-ingestar la misma source | tanda vieja `deleted_at` no-NULL (invisible), nueva `version=2` activa |

> **`sdd-apply` NO debe caer a Standard Mode.** Orden TDD sugerido: (1) validación uuid en el borde + ChunkingService (puro, fácil de TDD), (2) config schema AD-003 (Pydantic puro), (3) parsers (fixtures), (4) **gate B3.0**: el test HTTP de aislamiento que FALLA primero (GUC no cableado) → cablear `session.py` + `get_db_session` → pasa, (5) endpoints + `require(Action)`, (6) adaptadores Arq/S3 (testcontainers/fakeredis), (7) migración sources/chunks + worker + persistencia (integration E2E). El **gate B3.0 se cierra cuando su test de aislamiento HTTP pasa** — bloquea B3.11/B3.12.

> **MinIO en tests:** testcontainers MinIO (imagen `minio/minio`) para el E2E de ingesta; el adapter S3 apunta al container. Para tests de la cola, `fakeredis` (ya en deps) evita levantar Valkey real donde el TTL/protocolo no es lo central; testcontainers Valkey/Redis para el path de retry/dead-letter real.

---

## 10. Swap AWS (B8) — cero código

| Pieza | Local | AWS | Cambio |
|-------|-------|-----|--------|
| Storage | MinIO (`mobeats-kb-minio`, endpoint seteado) | S3 (`endpoint_url=None`, IAM/IRSA) | values (`storage_*`) |
| Cola | Valkey (`mobeats-kb-valkey`) | ElastiCache (mismo protocolo Redis) | values (`redis_url`) |
| DB | Postgres CNPG (`mobeats-kb-postgres-rw`) | RDS/Aurora | values (`app_database_url`) |
| IdP (heredado B2) | Keycloak | Cognito | values (issuer/jwks) |

> `StoragePort`/`QueuePort` mantienen `aioboto3`/`arq` detrás del puerto (`import-linter` lo fuerza). El swap MinIO↔S3 y Valkey↔ElastiCache es de **values**, exactamente el patrón data-services de B1. El runtime conecta como `mobeats_app` en ambos entornos (RLS idéntica).

---

## 11. ADRs nuevos propuestos

Formato heredado (Estado / Contexto / Decisión / Consecuencias / Alternativas). Numeración secuencial siguiendo a B2 (último: ADR-018).

### 11.1 ADR-019 — Configuración de Arq (max_tries/dead-letter/timeouts)
- **Status:** Decidido (2026-06-04). **Contexto:** ADR-008 fijó Arq; faltaba la config operativa. **Decisión:** `max_tries=4` + retry con backoff nativo; al agotar → dead-letter explícito (lista Valkey `arq:dead-letter` + Source `failed`); `job_timeout=300s`, `keep_result=3600s`. **Consecuencias:** (+) no fail-open (R4); (+) jobs fallidos auditables; (−) requiere un worker process aparte del API. **Alternativas:** Celery (ADR-008 ya lo descartó como fallback); confiar solo en el retry de Arq sin dead-letter explícito (descartado: un job agotado quedaría solo como `failed` sin lista dedicada de inspección).

### 11.2 ADR-020 — Parsers de texto por formato (pypdf/python-docx/charset-normalizer)
- **Status:** Decidido (2026-06-04). **Contexto:** B3 entrega parsers de TEXTO (G7 difiere audio). **Decisión:** interfaz `Parser` por content_type; `pypdf` (PDF), `python-docx` (DOCX), lectura nativa + `charset-normalizer` (TXT). `pdfplumber` se reserva para PDFs con tablas. **Consecuencias:** (+) deps livianas, puro Python; (+) extensible sin tocar el worker (ParserRegistry); (−) `pypdf` no extrae layout de tablas (mitigado: `pdfplumber` opt-in si los PDFs reales lo exigen). **Alternativas:** `pdfplumber`/`pdfminer` por default (descartado: más pesado, innecesario si no hay tablas); `unstructured` (descartado: dependencia muy pesada para B3).

### 11.3 ADR-021 — Re-ingesta: versioning + soft-delete (AD-007)
- **Status:** Decidido (2026-06-04). **Contexto:** G2/AD-007. **Decisión:** re-ingesta = soft-delete (`deleted_at`) de la tanda vieja + nueva tanda `version+1`, en UNA txn; lecturas filtran `deleted_at IS NULL`. **Consecuencias:** (+) auditoría/rollback, (+) sin ventana sin chunks; (−) columna `deleted_at` + filtro en lecturas + job de purga futuro. **Alternativas:** replace (DELETE+INSERT) descartado (pierde historia, ventana de inconsistencia).

---

## 12. Riesgos técnicos residuales

| # | Riesgo residual | Severidad | Estado tras el design |
|---|-----------------|-----------|------------------------|
| R1 | GUC no cableado en runtime → endpoints sin RLS efectiva o 0 filas; peor caso fuga | **Crítica** | Mitigado: `session.py` + `get_db_session` que llama `set_tenant_guc(conn, claims)` en la txn antes de toda query; runtime SIEMPRE como `mobeats_app` (sin BYPASSRLS); test HTTP de aislamiento sobre el path real (§9.2, molde del test RLS de B2). |
| R2 | `org_id` string↔uuid → cast `::uuid` revienta (500) o 0 filas | **Alta** | Mitigado: validación uuid en el borde del OIDCAuthAdapter (G1-A) → 401 ANTES del cast; `Claims.org_id` queda `str` (uuid válido garantizado por el adapter); test `org_id` inválido → 401, nunca 500. |
| R3 | RLS de `sources`/`chunks` mal configurada → fuga entre tenants | **Alta** | Mitigado: replica el patrón B2 (ENABLE+FORCE, NULLIF(...)::uuid, USING+WITH CHECK, mobeats_app sin BYPASSRLS) + FKs compuestas `(project_id, org_id)`/`(source_id, org_id)`; test 2-orgs sobre las tablas nuevas. |
| R4 | Fail-open en la cola / pérdida de jobs | Media | Mitigado: `max_tries`+backoff → dead-letter explícito + Source `failed` (ADR-019); excepción del job PROPAGA (no se traga); test "job agota reintentos → dead-letter, no completed". |
| R5 | Parser frágil (PDF sin texto, DOCX corrupto) → crash o chunks vacíos | Media | Mitigado: manejo de error por parser (Source `failed`, no crash); PDF sin texto → "no extractable text", no chunk vacío; fixtures con casos borde. |
| R6 | Chunking con conteo aproximado divergente del tokenizer de BGE-m3 (B4) | Media | Mitigado: `TokenCounter` Protocol INYECTABLE (G4) — B3 usa `CharTokenCounter`, B4 enchufa `BgeTokenCounter` sin reescribir el pipeline. |
| R7 | Acoplamiento a vendor (`arq`/`aioboto3`/`sqlalchemy` fuera del adapter) | Media | Mitigado: todo detrás de `QueuePort`/`StoragePort`/persistence; `import-linter` ya lista `arq`/`boto3`/`aioboto3`/`sqlalchemy` en `forbidden_modules` para domain/application/ports. |
| R8 | RFC 7807 vs handler de B2 (inconsistencia de formato) | Baja | Mitigado: G5 — RFC 7807 ÚNICO; handlers de B2 migrados a `application/problem+json` (manteniendo no-leak); tests de B2 actualizados al nuevo shape (cambio de contrato consciente). |
| R9 | Scope creep de Whisper/audio (AD-006 sin confirmar) | Media | Mitigado: G7 — `transcript`/`video` se validan/encolan, worker los marca `pending_transcription` (stub); parsing de audio = B4+. |
| R-new1 | Endpoint/credenciales reales de MinIO y nombre del Service difieren de lo asumido | Baja | Confirmar `mobeats-kb-minio`/bucket `mobeats-kb-raw` + Secret al inicio del apply (mismo patrón R-new1 de B1/B2); settings `storage_*` env-driven. |
| R-new2 | El worker necesita su propio proceso/Deployment (no es parte del API pod) | Media | Documentar en `charts/`: un Deployment `mobeats-kb-worker` que corre `arq WorkerSettings`; comparte ConfigMap/Secret con el API; en AWS escala aparte. |

---

RESULT CONTRACT
- status: complete
- executive_summary: Design técnico de B3 — materializa la API + el pipeline de ingesta de texto sobre el sustrato de B1 y la auth de B2. PIEZA CRÍTICA (gate B3.0): se crea la capa de sesión async (infrastructure/persistence/postgres/session.py) con AsyncEngine como rol mobeats_app (sin BYPASSRLS) + una dependency get_db_session que abre UNA transacción por request, lee request.state.claims (de B2) y llama set_tenant_guc(conn, claims) (SET LOCAL) ANTES de toda query de negocio, commit/rollback al salir; el GUC va DENTRO de session.begin() (no en un middleware ASGI) para acoplar la txn de negocio con el SET LOCAL. G1: validación de org_id/project_ids como uuid en el borde del OIDCAuthAdapter (rechazo 401 ANTES del cast ::uuid, evita 500); Claims.org_id se mantiene str (uuid garantizado por el adapter). El worker setea el GUC en su PROPIA txn con un Claims reconstruido del payload del job. RFC 7807 (G5) como formato único: ProblemDetail Pydantic, handlers de B2 migrados a application/problem+json manteniendo no-leak. 4 endpoints (B3.2): /sources=WRITE (persiste Source bajo RLS + encola), /query=READ y /validate/test-case=WRITE devuelven contrato (200, campos null, status not_implemented_until_b5), /documents/generate=WRITE encola (202+job_id). RBAC vía dependency require(Action) (G6) que compone get_current_claims + RbacService.authorize, project_id del path (/sources) o body. Cola Arq (ADR-019): WorkerSettings, max_tries=4 + backoff → dead-letter explícito (lista Valkey + Source failed), job NUNCA fail-open. QueuePort adapter ArqQueueAdapter; el payload del job lleva el TENANT (org_id/project_ids/source_id/config) tomado de claims verificados — el worker nunca infiere el tenant. StoragePort adapter S3StorageAdapter (aioboto3) MinIO local/S3 AWS, swap por values (endpoint_url=None en AWS). AD-003 (B3.6): Pydantic discriminated unions por source.type; transcript/video se validan/encolan (G7 difiere Whisper a B4, worker marca pending_transcription). Ingestion worker (B3.7): descarga→raw S3→parse→chunk→persist; parsers (ADR-020) pypdf/python-docx/charset-normalizer detrás de interfaz Parser por content_type; ChunkingService con TokenCounter INYECTABLE (G4, Protocol) — CharTokenCounter default en B3, BgeTokenCounter en B4 sin reescribir. Modelo de datos (B3.11): migración Alembic hand-written (down_revision=B2) con tablas sources y chunks (org_id/project_id uuid NOT NULL, FKs compuestas (project_id,org_id)/(source_id,org_id) como B2, deleted_at+version para versioning/soft-delete, status, SIN columna embedding — B4), RLS ENABLE+FORCE + políticas USING+WITH CHECK NULLIF(...)::uuid, grants a mobeats_app. Re-ingesta (B3.10/ADR-021): soft-delete de la tanda vieja + nueva version en UNA txn, lecturas filtran deleted_at IS NULL. Strict TDD pleno: unit (chunking con TokenCounter fake, config schema, parsers con fixtures, require×endpoint, validación uuid borde) + integration (gate B3.0 aislamiento RLS por path HTTP real con TestClient+JWT de B2+testcontainers Postgres, org_id inválido→401 no 500, ingesta E2E PDF→chunks con testcontainers Postgres+MinIO, RBAC 403, config inválido 422, dead-letter, re-ingesta versioning). Swap AWS = values, cero código.
- key_decisions: (1) Cableado GUC runtime = session.py (AsyncEngine rol mobeats_app sin BYPASSRLS) + get_db_session que llama set_tenant_guc DENTRO de session.begin() antes de toda query; el SET LOCAL se descarta solo al commit/rollback (regla de oro B2 §6.4, no SET global por el pool); (2) G1 = validar org_id/project_ids como uuid EN EL BORDE del OIDCAuthAdapter → 401 antes del cast SQL (evita 500); Claims.org_id queda str; el worker reconstruye Claims del payload del job y usa el MISMO set_tenant_guc en su propia txn; (3) Contrato del job de la cola LLEVA el tenant explícito (org_id/project_ids/source_id/source_type/config) tomado de claims verificados — el worker NUNCA infiere el tenant; (4) TokenCounter como Protocol inyectable en ChunkingService (CharTokenCounter default B3, BgeTokenCounter B4) — el 512-tokens real lo define BGE-m3 que es B4, B3 usa proxy sin acoplar; (5) Modelo de datos sources/chunks replica el patrón endurecido de B2: UNIQUE(id,org_id) + FKs compuestas (project_id,org_id)/(source_id,org_id) (cierre de integridad cross-tenant R3), ENABLE+FORCE RLS, NULLIF(...)::uuid USING+WITH CHECK, mobeats_app sin BYPASSRLS, version+deleted_at para versioning/soft-delete, SIN columna embedding (B4); (6) require(Action) dependency compone get_current_claims+RbacService.authorize, project_id del path o body; (7) RFC 7807 formato único, handlers de B2 migrados.
- new_adrs: ADR-019 (Arq config: max_tries=4 + backoff → dead-letter explícito, timeouts), ADR-020 (parsers pypdf/python-docx/charset-normalizer detrás de interfaz Parser por content_type; pdfplumber/unstructured descartados), ADR-021 (re-ingesta versioning+soft-delete; replace descartado)
- artifacts: openspec/changes/bloque-3-api-ingesta/design.md + engram topic_key sdd/bloque-3-api-ingesta/design
- next_recommended: sdd-tasks for bloque-3-api-ingesta (checklist B3.0–B3.12 con orden TDD: validación uuid borde + ChunkingService → config schema → parsers → GATE B3.0 (test aislamiento HTTP RED→GREEN) → endpoints + require(Action) → adaptadores Arq/S3 → migración sources/chunks + worker + persistencia E2E)
- risks: R1 (GUC no cableado — mitigado session.py + get_db_session + test aislamiento HTTP), R2 (org_id string↔uuid — mitigado validación uuid en el borde → 401), R3 (RLS sources/chunks — mitigado patrón B2 + FKs compuestas + test 2-orgs), R4 (fail-open cola — mitigado dead-letter explícito + excepción que propaga), R5 (parser frágil — manejo de error por parser), R6 (chunking tokenizer — TokenCounter inyectable), R7 (acoplamiento vendor — import-linter ya cubre arq/aioboto3/sqlalchemy), R8 (RFC 7807 vs B2 — formato único, handlers migrados), R9 (Whisper scope — G7 difiere a B4), R-new1 (Service/credenciales MinIO a confirmar en apply), R-new2 (worker necesita Deployment propio mobeats-kb-worker)
- skill_resolution: none (orchestrator no inyectó compact rules en este launch; design doc, sin escritura de código de aplicación)
