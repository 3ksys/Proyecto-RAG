# Estado de Implementación — Bloque 3 (API + Ingesta)

> **Documento histórico.** Describe el Bloque 3 tal como era: las rutas `/projects/{id}/sources` hoy son
> `/collections/{collection_id}/sources` (ADR-040) y `BlacklistPort` / `ValkeyBlacklistAdapter` ya no
> existen (ADR-038). Estado vigente: [`estado-actual.md`](estado-actual.md) y
> [`mobeats-knowledgebase-architecture.md`](mobeats-knowledgebase-architecture.md).

| Campo | Valor |
|-------|-------|
| Versión API | 0.3.1 |
| Fecha | 2026-06-05 |
| Rama | `3_api_ingesta` |
| Estado | En progreso (B3.0 → B3.2) |
| Complementa a | `mobeats-knowledgebase-architecture.md` (v0.2.0 — arquitectura objetivo) |

> Este documento describe **lo que existe HOY en el código**, no la arquitectura objetivo.
> El documento `mobeats-knowledgebase-architecture.md` describe el destino final; éste
> describe el avance real del Bloque 3.
>
> **Leyenda de estado:** ✅ real y funcionando · 🟡 stub (contrato cumplido, lógica
> diferida) · ⏳ vacío / scaffold (llega en una fase posterior).

---

## 1. Diagrama de componentes — estado real

```mermaid
graph TB
    Client["Cliente<br/>(curl / pytest)"]

    subgraph API["api/ — FastAPI · driving adapter"]
        Main["main.py<br/>app · lifespan · /health · include_router×4"]
        EH["error_handlers.py<br/>RFC 7807 problem+json"]
        Mw["middleware/auth.py<br/>get_current_claims"]
        Rbac["dependencies/rbac.py<br/>require(Action)"]
        QDep["dependencies/__init__<br/>get_queue_port"]
        R1["routers/sources<br/>POST /projects/{id}/sources"]
        R2["routers/query<br/>POST /query"]
        R3["routers/generate<br/>POST /documents/generate"]
        R4["routers/validate<br/>POST /validate/test-case"]
    end

    subgraph APP["application/ — orquestación"]
        RbacSvc["services/rbac.py<br/>RbacService.authorize()"]
    end

    subgraph PORTS["ports/ — contratos"]
        AuthPort["AuthPort"]
        QueuePort["QueuePort"]
        BlPort["BlacklistPort"]
    end

    subgraph INFRA["infrastructure/ — adapters"]
        OIDC["adapters/auth<br/>OIDCAuthAdapter"]
        Valkey["adapters/auth<br/>ValkeyBlacklistAdapter"]
        Stub["_StubQueuePort"]
        PG["persistence/postgres<br/>session · tenant_guc · RLS"]
    end

    subgraph STORE["storage"]
        VK[("Valkey<br/>jti blacklist")]
        PGDB[("PostgreSQL<br/>+ pgvector · RLS")]
    end

    Client --> Main
    Main --> R1 & R2 & R3 & R4
    Main -.-> EH
    R1 & R2 & R3 & R4 --> Rbac
    Rbac --> Mw
    Rbac --> RbacSvc
    Mw --> AuthPort
    AuthPort --> OIDC
    OIDC --> BlPort --> Valkey --> VK
    R1 & R3 --> QDep --> QueuePort --> Stub
    PG --> PGDB

    classDef real fill:#d4edda,stroke:#28a745,color:#000
    classDef stub fill:#fff3cd,stroke:#ffc107,color:#000
    classDef deferred fill:#f8d7da,stroke:#dc3545,color:#000

    class Main,EH,Mw,Rbac,R1,R2,R3,R4,RbacSvc,AuthPort,QueuePort,BlPort,OIDC,Valkey,PG,VK,PGDB real
    class QDep,Stub stub
```

🟢 verde = real y funcionando · 🟡 amarillo = stub (el `ArqQueueAdapter` real llega en B3.4).

---

## 2. Arquitectura hexagonal — dirección de dependencias

```mermaid
flowchart LR
    subgraph driving["Driving (entrada)"]
        API["api/<br/>FastAPI"]
    end

    subgraph core["Núcleo (no conoce el mundo exterior)"]
        APP["application/<br/>use_cases · services"]
        DOM["domain/<br/>entities · value_objects"]
        PORTS["ports/<br/>interfaces"]
    end

    subgraph driven["Driven (salida)"]
        INFRA["infrastructure/<br/>adapters · persistence · workers"]
    end

    API --> APP
    APP --> PORTS
    APP --> DOM
    INFRA -->|implementa| PORTS
    INFRA --> DOM

    classDef hot fill:#cfe2ff,stroke:#0d6efd,color:#000
    classDef purecore fill:#e2e3e5,stroke:#6c757d,color:#000
    class API,INFRA hot
    class APP,DOM,PORTS purecore
```

Flecha clave: **`infrastructure --|implementa|--> ports`**. La infraestructura apunta HACIA
ADENTRO, hacia el núcleo. Es la Inversión de Dependencias (la **D** de SOLID): el dominio no
sabe en qué nube corre. Por eso `MinIO ↔ S3`, `Valkey ↔ ElastiCache` o `Arq ↔ Celery` son un
cambio de adapter, no una reescritura.

---

## 3. Flujo detallado de un request — `POST /projects/{project_id}/sources`

El endpoint más completo: atraviesa TODAS las capas de defensa.

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente
    participant F as FastAPI router
    participant M as get_current_claims<br/>(middleware/auth)
    participant O as OIDCAuthAdapter
    participant V as ValkeyBlacklistAdapter
    participant R as require(Action.WRITE)<br/>(dependencies/rbac)
    participant S as RbacService
    participant H as create_source<br/>(handler)
    participant Q as _StubQueuePort
    participant E as error_handlers<br/>(RFC 7807)

    C->>F: POST /projects/{id}/sources<br/>Authorization: Bearer JWT + body{name,config}

    Note over F,R: Dependencias se resuelven ANTES del handler
    F->>R: resolver require(Action.WRITE)
    R->>M: Depends(get_current_claims)
    M->>M: _extract_bearer()
    alt header ausente / no-Bearer / vacío
        M-->>E: HTTPException 401
        E-->>C: 401 problem+json (WWW-Authenticate: Bearer)
    end
    M->>O: await verify_token(token)
    O->>O: verifica firma JWT (JWKS) + claims
    O->>V: ¿jti en blacklist?
    V-->>O: ok / revocado
    alt firma inválida / expirado / revocado / Valkey caído
        O-->>E: AuthError (fail-closed)
        E-->>C: 401 problem+json
    end
    O-->>M: Claims{org_id, project_ids, roles}
    M->>M: request.state.claims = claims
    M-->>R: Claims

    R->>R: _resolve_project_id() (del path)
    R->>S: authorize(claims, WRITE, ProjectId)
    alt no es miembro / rol insuficiente
        S-->>E: ForbiddenError
        E-->>C: 403 problem+json
    end
    S-->>R: ok
    R-->>F: Claims

    Note over F: Pydantic valida CreateSourceRequest
    alt body inválido
        F-->>E: RequestValidationError
        E-->>C: 422 problem+json
    end

    F->>H: create_source(project_id, body, claims, queue)
    H->>H: source_id = uuid4()
    H->>Q: enqueue("ingest_source", payload+tenant ctx)
    Q-->>H: job_id (falso — B3.4 lo hace real)
    H-->>C: 201 Created {source_id, job_id, status:"queued"}
```

### Capas de defensa (todas *fail-closed*)

1. **Transporte (401 temprano)** — `middleware/auth.py::_extract_bearer`. Si no hay header
   `Bearer`, corta **sin tocar el verificador**. No hay nada que verificar y no se le dan
   pistas al atacante.
2. **Autenticación (401)** — `OIDCAuthAdapter.verify_token`: firma JWT contra JWKS + chequeo
   de `jti` revocado en Valkey. Si Valkey está caído → **también 401** (fail-closed).
3. **Autorización (403)** — `dependencies/rbac.py::require` → `RbacService.authorize(claims,
   action, project_id)`.
4. **Validación (422)** — Pydantic valida el body, sólo después de pasar auth + RBAC.
5. **Handler** — genera `source_id`, encola con el **contexto de tenant** y devuelve `201`.

> **Regla de seguridad:** en el payload del enqueue (`routers/sources.py`), el `org_id`
> SIEMPRE sale de `claims`, **NUNCA del body**. El tenant viaja en el JWT firmado, no en datos
> que el cliente controla.

> **Estado de RLS:** `get_db_session` (con `SET LOCAL app.current_org_id`) está cableado en
> `dependencies/__init__.py`, pero **ninguno de los 4 endpoints lo usa aún** — la persistencia
> en DB está diferida a **B3.11**. La cañería RLS existe y está testeada por integración, pero
> estos endpoints todavía no tocan Postgres.

---

## 4. Tipos de solicitudes

| Endpoint | Método | Status OK | RBAC | Request body | Response body | Estado |
|----------|--------|-----------|------|--------------|---------------|--------|
| `/projects/{project_id}/sources` | POST | **201** | `WRITE` | `{ name, config }` | `{ source_id, job_id, status:"queued" }` | contrato ✅ · cola 🟡 |
| `/query` | POST | **200** | `READ` | `{ project_id, question, top_k=10 }` | `{ answer:null, sources:[], status:"not_implemented_until_b5" }` | 🟡 hasta B5 |
| `/documents/generate` | POST | **202** | `WRITE` | `{ project_id, template="report", parameters }` | `{ job_id, status_url:"/jobs/{id}" }` | contrato ✅ · cola 🟡 |
| `/validate/test-case` | POST | **200** | `WRITE` | `{ project_id, test_case }` | `{ is_valid:null, issues:[], status:"not_implemented_until_b5" }` | 🟡 hasta B5 |
| `/health` | GET | **200** | — (público) | — | `{ status:"ok" }` | ✅ |

### Síncrono vs Asíncrono

- **Síncronos** (`200`): `/query`, `/validate/test-case` — devuelven el resultado al instante
  (cuando B5 los implemente).
- **Asíncronos** (`201` / `202`): `/sources`, `/documents/generate` — encolan un job y
  devuelven un `id` para polling. Ingestar o generar un documento puede tardar minutos; el
  `202 Accepted` significa "lo recibí, lo estoy procesando".

### Contract-first

`/query` y `/validate` devuelven `200` con `status:"not_implemented_until_b5"` en vez de `501`.
El **schema ya está congelado**, así el frontend (B6) desarrolla contra la forma definitiva de
la respuesta sin esperar al motor RAG (B5).

---

## 5. Errores — RFC 7807 `application/problem+json`

Un único formato para TODO error (`api/error_handlers.py`).

| Código | Cuándo | Body |
|--------|--------|------|
| `401` | Sin token / inválido / expirado / revocado | genérico + `WWW-Authenticate: Bearer` |
| `403` | No es miembro / rol insuficiente | genérico (no revela el RBAC) |
| `422` | Body no cumple el schema Pydantic | detalle Pydantic (seguro de exponer) |
| `404` / `405` | Ruta / método inexistente | RFC 7807 |
| `500` | Error inesperado | genérico (nunca stack trace al cliente) |

---

## 6. Qué falta para cerrar B3

| Fase | Pendiente | Convierte en real |
|------|-----------|-------------------|
| B3.4 | `ArqQueueAdapter` (Valkey) | `get_queue_port` → reemplaza `_StubQueuePort` |
| B3.6 | `SourceConfig` discriminated union | `config: dict` → tipado por `source.type` |
| B3.11 | Persistencia de `Source` (INSERT + RLS) | los endpoints empiezan a tocar Postgres |
| B5 | Motor RAG (LangGraph) + generación de docs | `/query`, `/validate`, `/documents/generate` |
