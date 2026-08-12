# Spec: api-endpoints (delta — bloque-3-api-ingesta)

| Campo | Valor |
|-------|-------|
| Capability | `api-endpoints` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.2 |
| Trazabilidad proposal | §What Changes §2 "Endpoints (contrato, sin lógica pesada)"; §Decisiones G6 (dependency de autorización parametrizada por acción) |
| Decisiones resueltas | G6: dependency `require(Action)` combina `get_current_claims` + `RbacService.authorize`; fail-closed (cualquier fallo → 401/403); matriz acción↔endpoint: `POST /sources`=WRITE, `POST /query`=READ, `POST /documents/generate`=WRITE, `POST /validate/test-case`=WRITE; `project_id` del path/body según endpoint |
| ADR relacionados | ADR-001 (FastAPI), ADR-002 (defensa en profundidad) |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/routers/` (nuevo), `apps/backend/src/mobeats_kb/api/schemas/` (nuevo) |
| Depende de | B3.0 (gate GUC), B3.1 (RFC 7807), B2 (RbacService, get_current_claims) |
| Habilita | B3.4 (sources encola job), B5 (lógica RAG/generación cableada), B6 (frontend consume la API) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_rbac_endpoints.py apps/backend/tests/integration/test_api_endpoints.py -v --tb=short` |

---

## Nota de testing (Strict TDD)

Tests en dos capas:
- **Unit tests** (`test_rbac_endpoints.py`): verifican la lógica de `require(Action)` con mocks de `RbacService` y `Claims` — sin HTTP, solo la dependency.
- **Integration tests** (`test_api_endpoints.py`): TestClient con JWT real (fixture de B2) + app completa; verifican que los 4 endpoints responden el contrato correcto y que RBAC opera en el path HTTP real.

El test MUST escribirse ANTES de crear el router. El test de `POST /projects/{id}/sources` sin auth MUST fallar (RED) porque el endpoint no existe aún; luego el router lo hace pasar (GREEN).

Runner: `uv run pytest apps/backend/tests/ -k "endpoint" -v --tb=short`

---

## ADDED Requirements

### Requirement: dependency-require-action

MUST existir una dependency de autorización parametrizada `require(action: Action)` que:
1. Extrae los `Claims` via `Depends(get_current_claims)` (B2 middleware).
2. Extrae `project_id` del path o body de la request.
3. Llama `RbacService.authorize(claims, action, project_id)` (puro, B2).
4. Si autorizado: retorna los `Claims` al handler.
5. Si no autenticado: propaga `AuthError` → 401.
6. Si no autorizado: propaga `ForbiddenError` → 403.

La dependency MUST ser fail-closed: cualquier excepción interna también resulta en 401 (nunca 200 por defecto).

#### Scenario: dependency require(WRITE) con rol suficiente retorna claims

- **GIVEN** `Claims` con `roles = {"proj-1": "analyst"}` y `project_id = "proj-1"`
- **AND** `RbacService` que autoriza `Action.WRITE` para `analyst` (según la matriz de B2)
- **WHEN** se invoca `require(Action.WRITE)` con esos claims
- **THEN** la dependency retorna los `Claims` sin lanzar excepción
- _Verificación pytest:_ `test_require_write_authorized_returns_claims` — unit test con mock de RbacService; assert retorno == claims

#### Scenario: dependency require(WRITE) con rol insuficiente lanza ForbiddenError

- **GIVEN** `Claims` con `roles = {"proj-1": "viewer"}`
- **WHEN** se invoca `require(Action.WRITE)` para `proj-1`
- **THEN** se lanza `ForbiddenError`
- _Verificación pytest:_ `test_require_write_viewer_raises_forbidden`

#### Scenario: dependency require sin Claims (no auth header) lanza AuthError

- **GIVEN** una request sin header `Authorization`
- **WHEN** `get_current_claims` no puede extraer un token
- **THEN** se lanza `AuthError`; la dependency NO retorna 200 por defecto
- _Verificación pytest:_ `test_require_no_auth_header_raises_auth_error`

---

### Requirement: post-projects-sources

`POST /projects/{project_id}/sources` MUST validar el payload (nombre, `config`), autorizar con `Action.WRITE`, persistir la `Source`, encolar el job de ingesta, y retornar HTTP 201 con `{"source_id": "...", "job_id": "...", "status": "queued"}`. El endpoint es el **entregable central de B3**.

> **Reconciliado con design §2.1 (B3.2):** el código devuelve **201** (no 202) con `{source_id, job_id, status}` (no `status_url`). El planning original decía 202/status_url; la decisión-gate G materializada en el design fija 201/status. La persistencia real de la `Source` y el encolado real se cablean en Fase 6 (cola) y Fase 9/10 (tabla); en B3.2 el endpoint fija el contrato con `QueuePort` (stub) inyectado.

#### Scenario: POST /projects/{id}/sources con payload válido retorna 201

- **GIVEN** un JWT válido con rol `analyst` en `proj-1`
- **AND** body `{"name": "Test Doc", "config": {...}}`
- **WHEN** se hace `POST /projects/proj-1/sources`
- **THEN** la response es HTTP 201
- **AND** el body contiene `source_id` (UUID), `job_id` (str), `status` (str)
- _Verificación pytest:_ `test_post_sources_valid_returns_201` — assert `status_code == 201`; assert `"source_id" in body`

#### Scenario: POST /projects/{id}/sources sin auth retorna 401

- **GIVEN** una request sin header `Authorization`
- **WHEN** se hace `POST /projects/proj-1/sources`
- **THEN** la response es HTTP 401 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_no_auth_returns_401`

#### Scenario: POST /projects/{id}/sources con viewer retorna 403

- **GIVEN** un JWT con rol `viewer` en `proj-1`
- **WHEN** se hace `POST /projects/proj-1/sources`
- **THEN** la response es HTTP 403 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_viewer_returns_403`

#### Scenario: POST /projects/{id}/sources con config inválida retorna 422

- **GIVEN** un JWT con rol `analyst` y body con `config` inválido para el `source_type` (ver spec `source-config-schema`)
- **WHEN** se hace el POST
- **THEN** la response es HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_invalid_config_returns_422`

---

### Requirement: post-query

`POST /query` MUST validar el payload (`question`, `project_id`, `top_k`), autorizar con `Action.READ`, y retornar HTTP 200 con el contrato (`{"answer": null, "sources": [], "status": "not_implemented_until_b5"}`). La lógica RAG real es B5; en B3 el endpoint responde la forma del contrato.

> **Reconciliado con design §2.1 (B3.2):** campo `question` (no `query_text`); respuesta con `status: "not_implemented_until_b5"` (no `job_id: null`). El status explícito le da a B6 una forma estable contra la cual desarrollar.

#### Scenario: POST /query con rol READ retorna 200 con contrato

- **GIVEN** un JWT con rol `viewer` en `proj-1` (viewer puede leer)
- **AND** body `{"question": "¿qué es X?", "project_id": "proj-1"}`
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 200
- **AND** el body tiene la forma `{"answer": null, "sources": [], "status": "not_implemented_until_b5"}`
- _Verificación pytest:_ `test_post_query_valid_returns_200_contract`

#### Scenario: POST /query sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest:_ `test_post_query_no_auth_returns_401`

---

### Requirement: post-documents-generate

`POST /documents/generate` MUST validar el payload, autorizar con `Action.WRITE`, encolar el job de generación, y retornar HTTP 202 con `{"job_id": "...", "status_url": "/jobs/{job_id}"}`. La generación real de DOCX/PDF es B5.

#### Scenario: POST /documents/generate con WRITE retorna 202 con job_id

- **GIVEN** un JWT con rol `project_manager` en `proj-1`
- **AND** body `{"project_id": "proj-1", "template": "report", "parameters": {}}`
- **WHEN** se hace `POST /documents/generate`
- **THEN** la response es HTTP 202
- **AND** el body contiene `job_id` y `status_url`
- _Verificación pytest:_ `test_post_documents_generate_returns_202`

#### Scenario: POST /documents/generate sin permiso WRITE retorna 403

- **GIVEN** un JWT con rol `viewer`
- **WHEN** se hace `POST /documents/generate`
- **THEN** la response es HTTP 403 problem+json
- _Verificación pytest:_ `test_post_documents_generate_viewer_returns_403`

---

### Requirement: post-validate-test-case

`POST /validate/test-case` MUST validar el payload, autorizar con `Action.WRITE`, y retornar HTTP 200 con el contrato (`{"is_valid": null, "issues": [], "status": "not_implemented_until_b5"}`). El validador real es B5.

> **Reconciliado con design §2.1 (B3.2):** campo `is_valid` (no `valid`) y valor `null` con `status: "not_implemented_until_b5"` — el validador real es B5; en B3 el endpoint solo fija el contrato.

#### Scenario: POST /validate/test-case con WRITE retorna 200 con contrato

- **GIVEN** un JWT con rol `qa` en `proj-1`
- **AND** body `{"project_id": "proj-1", "test_case": {"steps": []}}`
- **WHEN** se hace `POST /validate/test-case`
- **THEN** la response es HTTP 200
- **AND** el body tiene la forma `{"is_valid": null, "issues": [], "status": "not_implemented_until_b5"}`
- _Verificación pytest:_ `test_post_validate_test_case_returns_200_contract`

#### Scenario: POST /validate/test-case sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /validate/test-case`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest:_ `test_post_validate_no_auth_returns_401`

---

### Requirement: proyecto-invisible-retorna-403

Un `project_id` que no corresponde a ningún proyecto del que el usuario sea miembro MUST retornar HTTP 403 en formato problem+json. **Decisión de seguridad confirmada en B3.2 (no existence oracle):** se unifica en 403 — NO se distingue "el proyecto no existe" de "existe pero no sos miembro". Devolver 404 para uno y 403 para otro filtraría la existencia de proyectos de otra org. El `RbacService.authorize` ya lanza `ForbiddenError` (→ 403) ante un `project_id` ausente de `claims.project_ids`, sin consultar si el proyecto existe.

#### Scenario: POST /projects/{id}/sources con project_id no visible retorna 403

- **GIVEN** un JWT con rol `analyst` en `proj-1`
- **AND** `proj-2` existe pero pertenece a otra org
- **WHEN** se hace `POST /projects/proj-2/sources`
- **THEN** la response es HTTP 403 en formato problem+json (sin revelar si `proj-2` existe)
- _Verificación pytest:_ `test_post_sources_invisible_project_returns_403`
