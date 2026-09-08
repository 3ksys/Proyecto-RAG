# Delta for fastapi-rfc7807

## MODIFIED Requirements

### Requirement: errores-formato-rfc7807

Todos los errores de la API MUST retornar `Content-Type: application/problem+json` con `type`,
`title`, `status`, `detail`, `instance`. `instance` MUST ser el path de la request. MUST NOT incluir
stack traces ni información interna.
(Previously: el ejemplo de `instance` era `"/projects/.../sources"`.)

#### Scenario: AuthError retorna problem+json con status 401

- **GIVEN** una request a un endpoint protegido con un JWT inválido
- **WHEN** el middleware detecta el error y el handler lo captura
- **THEN** HTTP 401, `Content-Type: application/problem+json`
- **AND** el body contiene `{"type": "...", "title": "Unauthorized", "status": 401, "detail": "Invalid or missing credentials", "instance": "/collections/.../sources"}`
- **AND** el body NO contiene `traceback`, `stack_trace` ni el nombre del claim
- _Verificación pytest:_ `test_401_returns_problem_json`

---

### Requirement: compatibilidad-handlers-b2

La migración a RFC 7807 MUST mantener el contrato de seguridad de B2: 401/403 MUST NOT filtrar
roles, acciones ni claims internos.

#### Scenario: body de 403 sigue sin nombrar el rol ni la acción

- **GIVEN** el handler `ForbiddenError` migrado
- **WHEN** RBAC rechaza (sin rol, sin membresía, acción insuficiente)
- **THEN** `detail == "Forbidden"` sin mención de rol/acción/**collection_id** interno
- _Verificación pytest:_ `test_forbidden_403_body_no_role_leak`
(Previously: "sin mención de rol/acción/project_id interno".)
