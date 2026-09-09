# Spec: fastapi-rfc7807

> **Capability:** `fastapi-rfc7807`
> **Origen:** `openspec/changes/bloque-3-api-ingesta/specs/fastapi-rfc7807/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-3-api-ingesta`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `fastapi-rfc7807` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.1 |
| Trazabilidad proposal | §What Changes §1 "Scaffold FastAPI + OpenAPI + RFC 7807"; §Decisiones G5 (RFC 7807 como formato único de error) |
| Decisiones resueltas | G5: RFC 7807 (`application/problem+json`) es el formato ÚNICO de error de la API; los handlers de B2 (`AuthError` → 401, `ForbiddenError` → 403) se migran a este formato; un único formato evita que B6 (frontend) maneje dos schemas |
| ADR relacionados | ADR-001 (FastAPI), RFC 7807 |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/error_handlers.py` (refactor), `apps/backend/src/mobeats_kb/api/main.py` (lifespan + routers) |
| Depende de | B2 (error_handlers.py existente), B3.0 (gate) |
| Habilita | B3.2 (endpoints usan error handlers unificados), B6 (frontend consume un único schema de error) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_rfc7807_handlers.py` + `tests/integration/test_openapi_contract.py` |

---

## Nota de testing (Strict TDD)

Los tests de esta capability son una combinación de:
- **Unit tests**: verifican que los handlers retornan el body correcto en formato `problem+json` para cada tipo de error.
- **Integration tests**: verifican el OpenAPI generado (schema accesible en `/openapi.json`) y que los errores reales del flujo HTTP retornan el formato correcto.

El handler de B2 hoy retorna `{"detail": "..."}` plano. El test MUST existir primero (RED) y fallar porque el handler aún no usa RFC 7807, luego la migración lo hace pasar (GREEN).

Runner: `uv run pytest apps/backend/tests/unit/test_rfc7807_handlers.py apps/backend/tests/integration/test_openapi_contract.py -v --tb=short`

---

## Requirements

### Requirement: scaffold-fastapi-openapi

MUST existir la app FastAPI con OpenAPI autogenerado accesible en `/openapi.json`. Los endpoints MUST tener `tags` y `summary` en su definición. El lifespan MUST inicializar el engine de Postgres (B3.0) y la cola Arq (B3.3) al startup, y cerrarlos al shutdown. Los routers de B3.2 MUST estar registrados en `main.py`.

#### Scenario: OpenAPI accesible y válido en /openapi.json

- **GIVEN** la app FastAPI corriendo
- **WHEN** se hace `GET /openapi.json`
- **THEN** la response es HTTP 200 con `Content-Type: application/json`
- **AND** el body es un objeto JSON válido con `"openapi": "3.1.0"` (o 3.0.x)
- **AND** contiene los 4 endpoints del PRD bajo sus paths correspondientes
- _Verificación pytest:_ `test_openapi_schema_valid` — `client.get("/openapi.json")`; assert `response.status_code == 200`; assert `"openapi" in schema`

#### Scenario: los endpoints tienen tags y summary

- **GIVEN** el schema OpenAPI generado
- **WHEN** se inspeccionan los paths de los 4 endpoints
- **THEN** cada uno tiene al menos un `tag` y un `summary` no vacío
- _Verificación pytest:_ `test_endpoints_have_tags_and_summary` — iterar paths del schema; assert `tags` y `summary` presentes

---

### Requirement: errores-formato-rfc7807

Todos los errores de la API (auth, autorización, validación, errores de negocio) MUST retornar `Content-Type: application/problem+json` con un body que incluye los campos `type`, `title`, `status`, `detail`, e `instance`. El campo `instance` MUST ser el path de la request. MUST NOT incluir stack traces ni información interna en el body de error.

#### Scenario: AuthError retorna problem+json con status 401

- **GIVEN** una request a un endpoint protegido con un JWT inválido (firma mala)
- **WHEN** el middleware detecta el error de autenticación y el handler lo captura
- **THEN** la response es HTTP 401
- **AND** `Content-Type` contiene `application/problem+json`
- **AND** el body contiene `{"type": "...", "title": "Unauthorized", "status": 401, "detail": "Invalid or missing credentials", "instance": "/collections/.../sources"}`
- **AND** el body NO contiene `traceback` ni `stack_trace` ni el nombre del claim
- _Verificación pytest:_ `test_401_returns_problem_json` — request con JWT de firma inválida; assert `content_type` + body structure

#### Scenario: ForbiddenError retorna problem+json con status 403

- **GIVEN** una request con JWT válido pero rol insuficiente (viewer en endpoint WRITE)
- **WHEN** el handler de autorización rechaza la request
- **THEN** la response es HTTP 403
- **AND** `Content-Type` contiene `application/problem+json`
- **AND** el body contiene `{"type": "...", "title": "Forbidden", "status": 403, "detail": "Forbidden", "instance": "..."}`
- **AND** el body NO contiene el nombre del rol ni de la acción requerida
- _Verificación pytest:_ `test_403_returns_problem_json` — request con token viewer + endpoint WRITE; assert formato

#### Scenario: ValidationError (422) retorna problem+json

- **GIVEN** una request con body inválido (campo requerido faltante)
- **WHEN** la validación de Pydantic falla
- **THEN** la response es HTTP 422
- **AND** `Content-Type` contiene `application/problem+json`
- **AND** el body contiene `{"status": 422, "title": "Unprocessable Entity", "detail": "...", "instance": "..."}`
- _Verificación pytest:_ `test_422_returns_problem_json` — POST con body vacío; assert formato 422

#### Scenario: error 404 retorna problem+json

- **GIVEN** una request a un path que no existe
- **WHEN** FastAPI no encuentra el handler
- **THEN** la response es HTTP 404
- **AND** `Content-Type` contiene `application/problem+json`
- _Verificación pytest:_ `test_404_returns_problem_json` — GET a path inexistente; assert formato

---

### Requirement: compatibilidad-handlers-b2

La migración a RFC 7807 MUST mantener el contrato de seguridad de B2: los bodies de 401 y 403 MUST NOT filtrar información sensible (roles, acciones, claims internos). Los handlers migrados MUST pasar los mismos tests de seguridad que verificaron los handlers de B2.

#### Scenario: body de 401 sigue siendo genérico tras la migración a RFC 7807

- **GIVEN** el handler `AuthError` migrado a RFC 7807
- **WHEN** se genera cualquier AuthError (token expirado, revocado, firma inválida)
- **THEN** el campo `detail` del problem+json es `"Invalid or missing credentials"` (idéntico al de B2, sin revelar razón)
- **AND** el header `WWW-Authenticate: Bearer` sigue presente
- _Verificación pytest:_ `test_auth_401_body_does_not_leak_reason` — probar múltiples tipos de AuthError; assert que todos retornan el mismo `detail` genérico

#### Scenario: body de 403 sigue sin nombrar el rol ni la acción

- **GIVEN** el handler `ForbiddenError` migrado
- **WHEN** RBAC rechaza (sin rol, sin membresía, acción insuficiente)
- **THEN** el campo `detail` del problem+json es `"Forbidden"` sin mención de rol/acción/project_id interno
- _Verificación pytest:_ `test_forbidden_403_body_no_role_leak` — assert `detail == "Forbidden"`
