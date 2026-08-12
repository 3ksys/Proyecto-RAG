# Spec: rbac-authorization

> **Capability:** `rbac-authorization`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/rbac-authorization/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `rbac-authorization` |
| Change | `bloque-2-auth-rbac` |
| Tarea roadmap | B2.5 |
| Trazabilidad proposal | §What Changes §5 — "RBAC service: chequeo por recurso" |
| Decisiones resueltas | G3 (roles scoped a proyecto, `roles{}` mapa `project_id → role` en Claims) |
| ADR relacionados | ADR-001 (lógica pura sin I/O), ADR-002 (defensa en profundidad: RBAC app + RLS Postgres) |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/services/rbac.py` (completar `pass`), `domain/value_objects/enums.py` (sin cambios) |
| Depende de | B2.4 (Claims inyectado en contexto) |
| Habilita | B3 (todos los endpoints protegidos usan `RbacService.authorize()`) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_rbac_service.py` |

---

## Nota de testing (Strict TDD)

`RbacService` es **lógica pura sin I/O**. Es el candidato ideal para Strict TDD: no necesita mocks, no necesita fixtures de red, corre en microsegundos. Los tests MUST cubrir la matriz completa `rol × acción × membresía` (5 roles × 4 acciones = 20 combinaciones + casos de no-membresía). Se espera cobertura del 100% de las ramas de `authorize()`.

---

## Requirements

### Requirement: verificacion-de-membresia-al-proyecto

`RbacService.authorize()` MUST verificar que el `project_id` solicitado está en `claims.project_ids` (el usuario es miembro del proyecto). Si el usuario NO es miembro del proyecto, MUST lanzar `ForbiddenError` (HTTP 403) independientemente del rol. La pertenencia al proyecto es verificación previa a la verificación del rol.

#### Scenario: usuario sin membresía al proyecto recibe 403

- **GIVEN** `claims = Claims(sub="user-1", org_id="org-1", project_ids=("proj-A",), roles={"proj-A": "analyst"}, jti="jti-1", exp=9999999999)`
- **AND** se solicita acceso al `project_id = "proj-B"` (proyecto al que el usuario NO pertenece)
- **WHEN** se llama `rbac.authorize(claims, Action.READ, ProjectId("proj-B"))`
- **THEN** lanza `ForbiddenError` con mensaje **genérico** (`"Forbidden"`) — NO revela si el motivo es falta de membresía o falta de rol (alineado con `forbidden-error-bien-definido`: el motivo exacto va a logs, nunca a la response). El mensaje MUST NOT contener el `project_id` solicitado ni el nombre del rol.
- _Verificación pytest:_ `test_non_member_raises_forbidden` (assert `pytest.raises(ForbiddenError)`) y `test_non_member_message_does_not_leak` (assert que el mensaje no contiene `"proj-B"`)

#### Scenario: usuario miembro del proyecto con rol adecuado recibe 200

- **GIVEN** `claims` con `project_ids=("proj-A",)` y `roles={"proj-A": "analyst"}`
- **WHEN** se llama `rbac.authorize(claims, Action.READ, ProjectId("proj-A"))`
- **THEN** NO lanza ninguna excepción (retorna `None`)
- _Verificación pytest:_ `test_member_with_sufficient_role_no_exception` — assert no exception raised

#### Scenario: usuario con proyecto en project_ids pero sin entrada en roles recibe 403

- **GIVEN** `claims` con `project_ids=("proj-A",)` pero `roles={}` (sin rol asignado en el proyecto)
- **WHEN** se llama `rbac.authorize(claims, Action.READ, ProjectId("proj-A"))`
- **THEN** lanza `ForbiddenError` (rol efectivo es `Role.NONE`, que no tiene permisos)
- _Verificación pytest:_ `test_member_without_role_entry_raises_forbidden`

---

### Requirement: matriz-de-permisos-rol-accion

`RbacService.authorize()` MUST aplicar la matriz `_PERMISSIONS` definida en `rbac.py` para verificar si el rol del usuario en el proyecto habilita la acción solicitada. La matriz es:

| Rol | READ | WRITE | DELETE | ADMIN |
|-----|------|-------|--------|-------|
| `org_admin` | ✓ | ✓ | ✓ | ✓ |
| `project_manager` | ✓ | ✓ | ✓ | ✗ |
| `analyst` | ✓ | ✓ | ✗ | ✗ |
| `qa` | ✓ | ✓ | ✗ | ✗ |
| `viewer` | ✓ | ✗ | ✗ | ✗ |
| `none` | ✗ | ✗ | ✗ | ✗ |

#### Scenario: org_admin puede ejecutar todas las acciones

- **GIVEN** `claims` con `roles={"proj-A": "org_admin"}` y miembro de `proj-A`
- **WHEN** se llama `rbac.authorize(claims, action, ProjectId("proj-A"))` para cada acción en `[READ, WRITE, DELETE, ADMIN]`
- **THEN** NONE de las llamadas lanza excepción
- _Verificación pytest:_ `test_org_admin_all_actions_allowed` — parametrize con las 4 acciones

#### Scenario: viewer solo puede READ

- **GIVEN** `claims` con `roles={"proj-A": "viewer"}` y miembro de `proj-A`
- **WHEN** se llama `rbac.authorize(claims, Action.READ, ProjectId("proj-A"))`
- **THEN** NO lanza excepción
- **WHEN** se llama `rbac.authorize(claims, action, ProjectId("proj-A"))` para `action` en `[WRITE, DELETE, ADMIN]`
- **THEN** lanza `ForbiddenError` para cada una
- _Verificación pytest:_ `test_viewer_read_allowed` y `test_viewer_write_delete_admin_forbidden` — parametrize

#### Scenario: project_manager NO puede ejecutar ADMIN

- **GIVEN** `claims` con `roles={"proj-A": "project_manager"}` y miembro de `proj-A`
- **WHEN** se llama `rbac.authorize(claims, Action.ADMIN, ProjectId("proj-A"))`
- **THEN** lanza `ForbiddenError`
- _Verificación pytest:_ `test_project_manager_admin_forbidden`

#### Scenario: analyst puede READ y WRITE pero NO DELETE ni ADMIN

- **GIVEN** `claims` con `roles={"proj-A": "analyst"}` y miembro de `proj-A`
- **WHEN** se llama `rbac.authorize(claims, Action.READ, ProjectId("proj-A"))` y `rbac.authorize(claims, Action.WRITE, ProjectId("proj-A"))`
- **THEN** NO lanzan excepción
- **WHEN** se llama para `Action.DELETE` o `Action.ADMIN`
- **THEN** lanza `ForbiddenError`
- _Verificación pytest:_ `test_analyst_permissions` — parametrize

#### Scenario: qa puede READ y WRITE pero NO DELETE ni ADMIN

- **GIVEN** `claims` con `roles={"proj-A": "qa"}` y miembro de `proj-A`
- **WHEN** se llama `rbac.authorize(claims, Action.READ, ProjectId("proj-A"))` y `rbac.authorize(claims, Action.WRITE, ProjectId("proj-A"))`
- **THEN** NO lanzan excepción
- **WHEN** se llama para `Action.DELETE` o `Action.ADMIN`
- **THEN** lanza `ForbiddenError`
- _Verificación pytest:_ `test_qa_permissions` — parametrize

#### Scenario: rol none en ninguna acción tiene acceso

- **GIVEN** `claims` con `roles={"proj-A": "none"}` y miembro de `proj-A`
- **WHEN** se llama `rbac.authorize(claims, action, ProjectId("proj-A"))` para cualquier acción
- **THEN** lanza `ForbiddenError`
- _Verificación pytest:_ `test_role_none_all_actions_forbidden` — parametrize las 4 acciones

---

### Requirement: cobertura-de-matriz-completa

Los tests de `RbacService` MUST cubrir la **matriz completa** de combinaciones `rol × acción × resultado_esperado`. Esto garantiza que ningún cambio futuro en `_PERMISSIONS` pase desapercibido. Un test parametrizado con la matriz explícita es el mecanismo recomendado.

#### Scenario: test parametrizado cubre todas las combinaciones de la matriz

- **GIVEN** la matriz `_PERMISSIONS` en `rbac.py`
- **WHEN** se corre `uv run pytest apps/backend/tests/unit/test_rbac_service.py -v`
- **THEN** el output muestra tests para las 20 combinaciones (5 roles × 4 acciones) + escenarios de no-membresía
- **AND** la cobertura de `rbac.py` es del 100% de ramas (`--cov=mobeats_kb.application.services.rbac --cov-report=term-missing`)
- _Verificación:_ `uv run pytest apps/backend/tests/unit/test_rbac_service.py --cov=mobeats_kb.application.services.rbac --cov-fail-under=100` retorna código 0

---

### Requirement: forbidden-error-bien-definido

`ForbiddenError` MUST ser una excepción del dominio de aplicación (no una excepción de FastAPI ni de una librería externa). MUST ser catcheable en el middleware para retornar HTTP 403 con body JSON `{"detail": "Forbidden"}`. MUST NOT exponer detalles internos del usuario ni del rol en la response HTTP.

> **FASE DE VERIFICACIÓN (NO confundir con B2.5).** Los dos escenarios HTTP de abajo (`test_forbidden_error_returns_403`, `test_403_body_does_not_leak_role_info`) ejercitan el **exception handler del middleware**, que es código de la **Fase 5 / B2.4** (`jwt-middleware`), NO de la Fase 1 / B2.5 (`RbacService` puro). En la Fase 1 NO existe app FastAPI ni handler — `RbacService.authorize` es lógica pura sin I/O. Estos escenarios están anclados en **tasks 5.2 (RED) y 5.3b (GREEN)** y MUST verificarse allí. El test de la Fase 1 que cubre la **no-fuga a nivel de dominio** es `test_forbidden_error_does_not_leak_role_or_action` (sobre `str(exc)`), que NO sustituye a los dos tests HTTP. Un verify de B2.5 NO debe declarar estos dos escenarios cubiertos.

#### Scenario: ForbiddenError se captura en el middleware como 403

- **GIVEN** un handler que llama `rbac.authorize(claims, Action.WRITE, project_id)` con un rol insuficiente
- **WHEN** el middleware captura `ForbiddenError`
- **THEN** retorna HTTP 403 con body `{"detail": "Forbidden"}` (o mensaje equivalente, sin revelar el rol ni el recurso)
- _Verificación pytest:_ `test_forbidden_error_returns_403` — app de test con endpoint que llama a `rbac.authorize` con mock que lanza `ForbiddenError`; assert `response.status_code == 403`

#### Scenario: ForbiddenError no expone información del rol en la response

- **GIVEN** un usuario `viewer` intentando `Action.DELETE`
- **WHEN** el middleware retorna HTTP 403
- **THEN** el body JSON NO contiene el nombre del rol (`"viewer"`) ni el nombre de la acción denegada (`"delete"`)
- _Verificación pytest:_ `test_403_body_does_not_leak_role_info` — assert `"viewer" not in response.json().get("detail","")` y `"delete" not in response.json().get("detail","")`
