# Spec: guc-runtime-wiring

> **Capability:** `guc-runtime-wiring`
> **Origen:** `openspec/changes/bloque-3-api-ingesta/specs/guc-runtime-wiring/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-3-api-ingesta`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `guc-runtime-wiring` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | **B3.0 (GATE — BLOQUEANTE)** |
| Trazabilidad proposal | §"PRIMER ENTREGABLE / GATE DE INICIO" + §Riesgos R1 (GUC no cableado), R2 (org_id string↔uuid) |
| Decisiones resueltas | G1 (org_id MUST ser uuid válido en los claims; validado en el borde → 401, nunca llega al cast SQL); `set_tenant_guc` llamado en el ciclo de transacción por request |
| ADR relacionados | ADR-002 (defensa en profundidad), ADR-011 (CNPG async) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/session.py` (nuevo), `apps/backend/src/mobeats_kb/api/dependencies.py` (extensión) |
| Depende de | B2 (middleware `get_current_claims`, `set_tenant_guc`, RLS activo en `orgs`/`users`/`projects`) |
| Habilita | B3.11/B3.12 (persistencia de chunks/sources con RLS efectiva en el path HTTP real) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/integration/test_guc_runtime_wiring.py` con Postgres real (testcontainers) |

---

## Nota de testing (Strict TDD)

Este gate SE CIERRA con tests de integración sobre el **path HTTP real** (TestClient + Postgres con RLS activo). El test MUST existir y fallar (RED) antes de que se escriba una sola línea de `session.py` o de la dependency de transacción. La secuencia de desarrollo es:

1. Escribir `test_guc_set_before_query_via_http` — FALLA porque el GUC nunca se setea hoy.
2. Implementar `session.py` + dependency de transacción → test pasa (GREEN).
3. Escribir `test_org_a_cannot_see_org_b_data_via_http` — FALLA porque aún no existe `sources`.
4. Implementar migración y endpoint mínimo de test → pasa (GREEN).
5. Escribir `test_invalid_org_id_returns_401_not_500` — FALLA porque hoy Claims.org_id es str libre.
6. Implementar validación de uuid en el borde → pasa (GREEN).

Runner: `uv run pytest apps/backend/tests/integration/test_guc_runtime_wiring.py -v --tb=short`

---

## Requirements

### Requirement: capa-sesion-async-con-rol-app

MUST existir una capa de sesión async (`AsyncEngine` + `AsyncSession`) que conecte a Postgres **siempre** con el rol `mobeats_app` (sin `BYPASSRLS`). MUST NOT conectar con el owner de las tablas ni con un superuser en el path de requests de aplicación. El engine MUST ser inicializado en el lifespan de la app y cerrado al teardown.

#### Scenario: engine conecta con mobeats_app en el path de requests

- **GIVEN** el `AsyncEngine` configurado con `database_url` de `Settings` (usuario `mobeats_app`)
- **WHEN** se abre una `AsyncSession` para una request
- **THEN** `SELECT current_user` dentro de la sesión retorna `'mobeats_app'`
- _Verificación pytest:_ `test_session_connects_as_app_role` — fixture que abre sesión + assert `current_user == 'mobeats_app'`

#### Scenario: engine se inicializa en lifespan y se cierra al teardown

- **GIVEN** la app FastAPI con `lifespan` configurado
- **WHEN** la app arranca (startup) y luego termina (shutdown)
- **THEN** no se producen `ResourceWarning` de conexiones sin cerrar
- _Verificación pytest:_ `test_engine_lifecycle_no_resource_warnings` — arranca/para la app en el fixture; assert sin warnings

---

### Requirement: dependency-de-transaccion-con-set-tenant-guc

MUST existir una FastAPI dependency (`get_db_session`) que, para cada request:
1. Abre una `AsyncSession`.
2. Llama `set_tenant_guc(connection, request.state.claims)` con `SET LOCAL` **antes de cualquier query de negocio** dentro de la misma transacción.
3. Hace commit si la request termina sin excepción; rollback si falla.
4. Cierra la sesión al final del ciclo de vida de la request.

La dependency MUST ser `Depends`-able desde cualquier endpoint sin lógica extra en el handler.

#### Scenario: GUC app.current_org_id se setea antes de la primera query

- **GIVEN** un endpoint de test que registra los statements SQL ejecutados (via spy/event listener)
- **AND** una request con JWT válido con `org_id = "<uuid-org-1>"`
- **WHEN** el handler ejecuta `SELECT 1` (cualquier query)
- **THEN** el statement `SET LOCAL app.current_org_id = '<uuid-org-1>'` aparece en el log ANTES del SELECT
- _Verificación pytest:_ `test_guc_set_before_first_query` — SQLAlchemy event listener `before_cursor_execute`; assert orden de statements

#### Scenario: transacción hace rollback si el handler lanza excepción

- **GIVEN** un endpoint de test que inserta una fila y luego lanza `RuntimeError`
- **WHEN** se hace la request
- **THEN** la fila NO persiste en la base de datos (rollback efectivo)
- _Verificación pytest:_ `test_transaction_rollback_on_exception` — assert que la fila no existe post-request

---

### Requirement: validacion-org-id-uuid-en-el-borde

El `org_id` de los `Claims` MUST ser validado como UUID v4 válido en el borde (antes de que llegue al cast `::uuid` de la política RLS). Si `org_id` no parsea como UUID, la dependency MUST rechazar la request con HTTP 401. MUST NOT dejar que un `org_id` inválido llegue al SQL y cause un error de cast de Postgres (que generaría HTTP 500).

#### Scenario: org_id no-uuid en el token retorna 401 (no 500)

- **GIVEN** un JWT válido (firma OK, exp futuro, RBAC OK) con `org_id = "org-abc-no-uuid"`
- **WHEN** se hace `POST /collections/{id}/sources` con ese token
- **THEN** la response es HTTP 401
- **AND** el body es `application/problem+json` con `"status": 401`
- **AND** Postgres NEVER recibe un statement con `org-abc-no-uuid` como parámetro
- _Verificación pytest:_ `test_invalid_org_id_returns_401_not_500` — fixture de JWT con org_id inválido; assert `status_code == 401`; spy SQL verifica que no hay queries de negocio ejecutadas

#### Scenario: org_id uuid válido pasa la validación

- **GIVEN** un JWT válido con `org_id = "550e8400-e29b-41d4-a716-446655440000"` (UUID v4)
- **WHEN** se hace una request a cualquier endpoint protegido
- **THEN** la validación de org_id pasa sin error; la request continúa normalmente
- _Verificación pytest:_ `test_valid_uuid_org_id_passes_gate` — assert `status_code != 401` por causa de org_id

#### Scenario: org_id ausente en el token retorna 401

- **GIVEN** un JWT válido con `org_id` omitido del payload (el claim no existe)
- **WHEN** se hace una request a un endpoint protegido
- **THEN** la response es HTTP 401
- _Verificación pytest:_ `test_missing_org_id_returns_401`

---

### Requirement: aislamiento-http-cross-tenant

Las requests con JWT de org A MUST NOT retornar datos de org B cuando ambas orgs tienen datos en las mismas tablas. El aislamiento MUST operar en el path HTTP REAL (TestClient → endpoint → session con GUC → RLS), no solo sobre el helper `set_tenant_guc` en aislamiento.

#### Scenario: request de org A no ve datos de org B en el path HTTP real

- **GIVEN** dos orgs: `org-A` (uuid válido) y `org-B` (uuid válido)
- **AND** datos en tabla `sources` para ambas orgs
- **AND** un endpoint de test `GET /test/sources` que devuelve todas las fuentes visibles para la sesión
- **WHEN** se hace la request con JWT de `org-A`
- **THEN** la response contiene SOLO fuentes de `org-A` (0 fuentes de `org-B`)
- _Verificación pytest:_ `test_org_a_cannot_see_org_b_sources_via_http` — insert 2 fuentes org-A + 2 fuentes org-B; assert `len(response.json()) == 2` y todos con `org_id == str(org_a_id)`

#### Scenario: query sin GUC (sesión fuera de request) retorna 0 filas

- **GIVEN** datos en tabla `sources` para `org-A`
- **AND** una conexión directa con rol `mobeats_app` sin haber ejecutado `SET app.current_org_id`
- **WHEN** se ejecuta `SELECT * FROM sources`
- **THEN** retorna 0 filas (la política RLS evalúa `org_id = NULL` como false)
- _Verificación pytest:_ `test_session_without_guc_sees_no_rows` — conexión directa, sin SET; assert `count == 0`
