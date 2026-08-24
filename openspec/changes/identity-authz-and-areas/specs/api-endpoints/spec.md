# Delta for api-endpoints

> Trazabilidad: `design.md` §7 S3, §7 S3b, R10. El guardián existente
> `tests/unit/test_require_dependency.py` MUST seguir en verde y su piso de sanidad sube.

## MODIFIED Requirements

### Requirement: dependency-require-action

MUST existir una dependency de autorización parametrizada `require(action: Action)` que:
1. Extrae los `Claims` via `Depends(get_current_claims)`.
2. Extrae `project_id` del path o body de la request.
3. Llama `RbacService.authorize(claims, action, project_id)` (puro).
4. Si autorizado: retorna los `Claims` al handler.
5. Si no autenticado: propaga `AuthError` → 401.
6. Si no autorizado: propaga `ForbiddenError` → 403.

**`project_id is None` MUST lanzar `ForbiddenError` incondicionalmente (Previamente: un
`project_id` ausente hacía que `require()` devolviera los claims sin autorizar — fail-open
alcanzable en teoría, cerrado hoy solo por el guardián de endpoints). Esta rama era inalcanzable
antes de este cambio, así que cerrarla no altera el comportamiento de ningún endpoint existente.**

La dependency MUST ser fail-closed: cualquier excepción interna también resulta en 401 (nunca 200
por defecto).

#### Scenario: dependency require(WRITE) con rol suficiente retorna claims

- **GIVEN** `Claims` con `roles = {"proj-1": "analyst"}` y `project_id = "proj-1"`
- **WHEN** se invoca `require(Action.WRITE)` con esos claims
- **THEN** la dependency retorna los `Claims` sin lanzar excepción
- _Verificación pytest:_ `test_require_write_authorized_returns_claims`

#### Scenario: dependency require(WRITE) con rol insuficiente lanza ForbiddenError

- **GIVEN** `Claims` con `roles = {"proj-1": "viewer"}`
- **WHEN** se invoca `require(Action.WRITE)` para `proj-1`
- **THEN** se lanza `ForbiddenError`
- _Verificación pytest:_ `test_require_write_viewer_raises_forbidden`

#### Scenario: dependency require sin Claims lanza AuthError

- **GIVEN** una request sin header `Authorization`
- **WHEN** `get_current_claims` no puede extraer un token
- **THEN** se lanza `AuthError`
- _Verificación pytest:_ `test_require_no_auth_header_raises_auth_error`

#### Scenario: require con project_id ausente rechaza incondicionalmente

- **GIVEN** un `project_id` que resuelve a `None` (path ausente y sin campo requerido en el body)
- **WHEN** se invoca `require(Action.READ)`
- **THEN** se lanza `ForbiddenError`, nunca los claims sin autorizar
- _Verificación pytest:_ `test_require_with_project_id_none_raises_forbidden_unconditionally`

## ADDED Requirements

### Requirement: require-org-para-endpoints-de-alcance-organizacion

MUST existir `require_org(action: Action)`, que autoriza contra el grant de alcance `org` del
llamante y MUST NOT resolver ni exigir `project_id`. Todo endpoint protegido de este cambio MUST
usar `require()` **o** `require_org()`; el guardián existente se generaliza a ese invariante y su
piso de sanidad (`>= 4`) sube.

#### Scenario: require_org autoriza sin mirar project_id

- **GIVEN** un usuario con grant de alcance `org` y rol `org_admin`
- **WHEN** se invoca `require_org(Action.ADMIN)`
- **THEN** retorna los claims sin exigir `project_id` en ningún lado de la request
- _Verificación pytest:_ `test_require_org_authorizes_without_project_id`

#### Scenario: el guardián acepta require_org como decisión de autorización válida

- **GIVEN** un endpoint protegido que usa `require_org()` en vez de `require()`
- **WHEN** corre el guardián generalizado
- **THEN** no lo marca como bypass, y sigue exigiendo `project_id` en los que usan `require()`
- _Verificación pytest:_ `test_guard_accepts_require_org_as_valid_authorization_decision`

---

### Requirement: get-users-gestion-de-org-admin

`GET /users` MUST autorizar con `require_org(Action.ADMIN)` y devolver, por usuario: fila completa
(email, `status`, `display_name`) + sus grants + estado.

#### Scenario: viewer no puede listar la gestión de usuarios

- **GIVEN** un token de rol `viewer`
- **WHEN** `GET /users`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_users_management_viewer_returns_403`

#### Scenario: org_admin lista usuarios con rol y estado

- **GIVEN** un token con grant de alcance org y rol `org_admin`
- **WHEN** `GET /users`
- **THEN** HTTP 200 y cada item incluye `role` y `status`
- _Verificación pytest:_ `test_get_users_management_admin_returns_role_and_status`

---

### Requirement: get-users-directory-solo-autenticado-sin-datos-sensibles

`GET /users/directory` MUST autorizar solo con `Depends(get_current_claims)` (sin `require()` ni
`require_org()`) y devolver `{id, display_name, email}` de usuarios `status='active'` — y **nada
más**: NUNCA `role`, `status` ni `idp_subject`.

#### Scenario: un viewer puede leer el directorio para elegir destinatario

- **GIVEN** un token de rol `viewer`
- **WHEN** `GET /users/directory`
- **THEN** HTTP 200
- _Verificación pytest:_ `test_get_users_directory_viewer_returns_200`

#### Scenario: el directorio no expone role, status ni idp_subject

- **GIVEN** un token válido cualquiera
- **WHEN** `GET /users/directory`
- **THEN** ningún item del body contiene las claves `role`, `status` ni `idp_subject`
  (aserción sobre claves ausentes, no solo sobre las presentes)
- _Verificación pytest:_ `test_get_users_directory_payload_omits_role_status_idp_subject`

---

### Requirement: post-users-crea-usuario-pending-con-rol

`POST /users` MUST autorizar con `require_org(Action.ADMIN)`, validar `{email, role}`, y crear la
fila `status='pending'` más su grant. Un email ya existente MUST responder 409, no 500.

#### Scenario: crear usuario nuevo devuelve 201 en pending

- **GIVEN** un admin y un email sin fila previa
- **WHEN** `POST /users` con `{email, role: "viewer"}`
- **THEN** HTTP 201, la fila queda `status='pending'`
- _Verificación pytest:_ `test_post_users_creates_pending_user_with_grant`

#### Scenario: crear usuario con email ya existente responde 409

- **GIVEN** un email con fila existente
- **WHEN** `POST /users` con ese email
- **THEN** HTTP 409, no 500
- _Verificación pytest:_ `test_post_users_duplicate_email_returns_409_not_500`
