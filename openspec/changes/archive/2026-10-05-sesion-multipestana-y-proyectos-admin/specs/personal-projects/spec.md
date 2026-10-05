# Delta for personal-projects

Base: `openspec/specs/personal-projects/spec.md`. Fuente: `design.md` D5 (backend) y D6 (frontend).
**Desvío deliberado del PRD** (UC-P1, `docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:113-117`
limita el actor a "Miembro de área… con «Crear proyectos»"): el usuario lo extiende al Admin el
2026-10-05, de forma **incondicional** (no configurable en UC-R2b).

- **MODIFIED** `crear-proyecto-nace-personal-y-esta-gateado-por-permiso`.

Re-leídos **sin cambio**:
- `level-access-grants §gating-transversal-permiso-apagado-accion-ausente`: rige las acciones "de un
  Miembro de área"; el Admin no es Miembro, así que la excepción no lo contradice. Sus dos escenarios
  (control ausente y 403 con `crear_proyectos` apagado) siguen valiendo tal cual.
- `rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado` **se modifica en este mismo
  cambio**: la función `(sujeto, permiso) → bool` no cambia, y se agrega una lista cerrada de
  excepciones que nombra a `POST /personal-projects`. Este requirement es el "spec que nombra la
  excepción" que esa lista exige.
- `frontend-auth §use-can-consulta-permisos-nombrados-resueltos-por-el-backend` **se modifica en este
  mismo cambio** con una aclaración: `canCreatePersonalProject` es un predicado de acción, no un
  permiso re-derivado. `useCan`/`canDo` no cambian.

## MODIFIED Requirements

### Requirement: crear-proyecto-nace-personal-y-esta-gateado-por-permiso

Crear un proyecto MUST requerir únicamente un nombre y MUST NOT tener paso de configuración de
compartido (UC-P1). La acción MUST estar disponible, en UI **y** en API, **si y solo si** el sujeto
es Admin **o** el Nivel del usuario tiene `crear_proyectos` (ver `level-access-grants`). Un Miembro
sin la clave MUST recibir 403 sin que se cree nada, y MUST NOT ver el control.

**La excepción del Admin es local y no generaliza.** Es una de las excepciones enumeradas en
`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`, y este requirement es el que la
nombra. MUST expresarse como un predicado propio de esta
acción, en las dos capas, y MUST NOT expresarse como un permiso: `is_permission_granted` y
`canDo("crear_proyectos")` MUST seguir devolviendo `false` para el Admin, y la regla "el Admin no
tiene permisos de plataforma" no cambia. En el backend, la ruta de creación MUST autorizar el alcance
sin permiso nombrado y decidir con `profile.is_admin or is_permission_granted("crear_proyectos")`
antes de abrir la sesión de base, devolviendo el mismo 403 en Problem Details que antes. En el
frontend, la decisión MUST salir de `canCreatePersonalProject(claims) = canDo("crear_proyectos", claims) || isAdminSubject(claims)`,
en un archivo propio (no en `useCan.ts`). El selector de proyecto de una conversación MUST recibir
`canCreate` como prop **requerida**.

**El copy de estado vacío depende de `canCreate`.** Sin `canCreate` MUST NOT invitar a crear (la
pantalla de Proyectos no tiene botón para ese usuario):

| Lugar | Con `canCreate` (sin cambio) | Sin `canCreate` |
|---|---|---|
| Pantalla de Proyectos | "Todavía no tenés proyectos. Creá uno para agrupar tus conversaciones." | "Todavía no tenés proyectos." |
| Selector de proyecto de la conversación | "Todavía no tenés proyectos. Creá uno desde la pantalla de Proyectos para poder agrupar esta conversación." | "Todavía no tenés proyectos para agrupar esta conversación." |

Un proyecto creado por un Admin MUST quedar bajo la misma propiedad RLS (`org_id` + `owner_user_id`)
que el de cualquier usuario.
(Previously: la acción estaba gateada solo por `crear_proyectos`, que el Admin nunca tiene, así que
el Admin recibía 403; el copy de estado vacío invitaba a crear sin mirar el permiso.)

#### Scenario: crear un proyecto no ofrece opciones de compartido

- **GIVEN** un usuario con `crear_proyectos` habilitado
- **WHEN** abre el formulario de nuevo proyecto
- **THEN** el único campo requerido es el nombre
- **AND** no hay ningún control de compartición
- _Verificación vitest:_ `new project form has no sharing configuration` — test EXISTENTE (`tests/unit/app/projects-page.test.tsx`), sin cambios

#### Scenario: sin el permiso, la acción no está disponible ni por API

- **GIVEN** un Miembro con `crear_proyectos` en `false`
- **WHEN** se renderiza la pantalla de Proyectos y luego se llama al endpoint por API directa
- **THEN** el control "Nuevo proyecto" no está en el árbol renderizado
- **AND** el endpoint responde 403 sin crear nada
- _Verificación pytest:_ `test_create_project_forbidden_when_permission_is_off` — test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), sin cambios (compartido con `level-access-grants`)

#### Scenario: un Miembro con la clave crea un proyecto

- **GIVEN** un Miembro cuyo Nivel tiene `crear_proyectos`
- **WHEN** hace `POST` de creación con un nombre
- **THEN** 201 y el proyecto es suyo
- _Verificación pytest:_ `test_a_member_holding_crear_proyectos_can_create_one` — test EXISTENTE (`test_personal_projects_endpoints.py`), sin cambios

#### Scenario: un Admin sin ninguna clave de plataforma crea un proyecto

- **GIVEN** un sujeto `is_admin=True` sin claves de plataforma
- **WHEN** hace `POST` de creación con un nombre
- **THEN** 201, y el proyecto queda con `owner_user_id` igual al del Admin
- _Verificación pytest:_ `test_an_admin_subject_without_platform_keys_can_create_one` (`test_personal_projects_endpoints.py`, a crear)

#### Scenario: el predicado del frontend combina permiso y sujeto Admin con OR

- **GIVEN** claims de un Miembro con la clave, un Miembro sin ella, un Admin y `null`
- **WHEN** se evalúa `canCreatePersonalProject`
- **THEN** devuelve `true`, `false`, `true` y `false`
- **AND** `canDo("crear_proyectos")` sigue en `false` para el Admin
- _Verificación vitest:_ `test_can_create_personal_project_is_permission_or_admin` (`tests/unit/lib/auth/canCreatePersonalProject.test.ts`, a crear)

#### Scenario: el Admin ve "Nuevo proyecto" en la pantalla de Proyectos

- **GIVEN** un Admin autenticado
- **WHEN** se renderiza la pantalla de Proyectos
- **THEN** el control "Nuevo proyecto" está en el árbol renderizado
- _Verificación vitest:_ `renders 'Nuevo proyecto' for an admin subject` (`tests/unit/app/projects-page.test.tsx`, a crear)

#### Scenario: el estado vacío no invita a crear sin canCreate

- **GIVEN** un usuario sin proyectos, con y sin `canCreate`
- **WHEN** se renderizan la pantalla de Proyectos y el selector de proyecto de la conversación
- **THEN** cada lugar muestra exactamente el texto de la tabla para su caso
- _Verificación vitest:_ `empty state copy invites creating only with canCreate` (`tests/unit/app/projects-page.test.tsx`, a crear)
- _Verificación vitest:_ `picker empty state copy invites creating only with canCreate` (`tests/unit/components/ConversationProjectPickerFlow.test.tsx`, a crear)
