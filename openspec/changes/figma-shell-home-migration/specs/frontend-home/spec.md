# Especificación frontend-home

## Purpose

Define la pantalla de aterrizaje `/`: un lanzador de módulos acotado por rol que reemplaza el
`redirect("/chat")` anterior. Depende de los tokens de `frontend-design-system`
y del chrome de `frontend-app-shell`.

## Requirements

### Requirement: root-route-renders-inicio

`app/page.tsx` MUST renderizar la pantalla `inicio` (Figma `1868:2726`) en lugar de
`redirect("/chat")`; el redirect MUST eliminarse, no comentarse.
La autenticación no se ve afectada: las visitas no autenticadas a `/` MUST seguir siendo
redirigidas a `/login` por el `AuthGuard` existente.

#### Scenario: la visita autenticada a / renderiza la pantalla de inicio

- GIVEN un usuario autenticado
- WHEN navega a `/`
- THEN el titular de inicio y las cards de módulo renderizan, y no existe ninguna llamada
  `redirect("/chat")` en `app/page.tsx`
- _Verificacion vitest:_ `test_root_route_renders_inicio_not_redirect`

#### Scenario: la visita no autenticada a / sigue redirigiendo a /login

- GIVEN un usuario no autenticado (`authStore.status !== 'authed'`)
- WHEN navega a `/`
- THEN `AuthGuard` redirige a `/login`, sin cambios respecto del comportamiento actual
- _Verificacion vitest:_ `test_unauthenticated_root_visit_redirects_to_login`

### Requirement: home-greeting-and-module-grid

La pantalla de inicio MUST renderizar un titular de saludo de dos líneas que interpole el
nombre de display del usuario autenticado (`¡Hola, [user]!` / `¿Qué necesitás hacer
hoy?`), un subtítulo ("Elegí un módulo para empezar") y una fila de cards
de módulo según `1885:21495`.

#### Scenario: el saludo interpola el nombre del usuario autenticado

- GIVEN un usuario autenticado con nombre de display "Mara"
- WHEN la pantalla de inicio renderiza
- THEN el titular dice "¡Hola, Mara!" seguido de "¿Qué necesitás hacer hoy?"
- _Verificacion vitest:_ `test_home_greeting_interpolates_authenticated_user_name`

### Requirement: module-visibility-role-scoped

La visibilidad de las cards de módulo MUST derivarse del rol del usuario autenticado
usando el vocabulario RBAC existente (`org_admin`, `project_manager`,
`analyst`, `qa`, `viewer`). Para los dos módulos que entrega este lote (Agente
de Soporte, Asistente de Proyecto), cada uno de los cinco roles MUST ver ambas
cards — el PRD §3.1 otorga "Consultar conocimiento" a los cinco roles sin
restricción. El gate MUST fallar cerrado: un rol ausente o no reconocido ve
cero cards de módulo en lugar de quedar visible por defecto. Este gate no tiene efecto
visible hasta que aterrice un módulo restringido por rol (gestión de fuentes/usuarios) en un
lote posterior.

#### Scenario: viewer y org_admin ven las mismas dos cards de módulo

- GIVEN una sesión autenticada como `viewer` y otra como `org_admin`
- WHEN cada una renderiza la pantalla de inicio
- THEN ambas ven exactamente las mismas dos cards de módulo
- _Verificacion vitest:_ `test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships`
  (`tests/unit/lib/navigation/modules.test.ts`, selector puro sobre `Claims` reales con
  rol `viewer`, el rol PRD de menor privilegio y por lo tanto el caso vinculante — los
  cinco roles PRD otorgan READ sin excepción) y
  `renders both module cards for an authenticated session with a recognized role`
  (`tests/unit/components/HomeClient.test.tsx`, integración real
  `authStore.setSession` → `visibleModules` → `ModuleCardList`, vía JWT con
  `roles_json`). `tests/unit/components/ModuleCardList.test.tsx` NO verifica este
  escenario — sus tests renderizan un array de módulos fijo, sin claims ni rol.

#### Scenario: un rol ausente no ve ninguna card de módulo

- GIVEN `authStore.claims.roles` no tiene entrada para el proyecto activo
- WHEN la pantalla de inicio renderiza
- THEN renderizan cero cards de módulo, consistente con el comportamiento fail-closed de
  `useCan` ante claims ausentes
- _Verificacion vitest:_ `test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships`
  (`tests/unit/lib/navigation/modules.test.ts`, caso de memberships múltiples sin ningún
  rol reconocido) y
  `renders zero module cards when the session has memberships but no recognized role`
  (`tests/unit/components/HomeClient.test.tsx`, misma integración real que el escenario
  anterior).

### Requirement: module-card-navigates-to-chat

Ambas cards de módulo (Agente de Soporte, Asistente de Proyecto) MUST navegar a
`/chat` cuando se las activa en este lote. Los lotes #2 y #3 son dueños de cambiar ese
destino.

#### Scenario: activar cualquiera de las cards de módulo navega a /chat

- GIVEN la pantalla de inicio con ambas cards de módulo renderizadas
- WHEN se hace clic en cualquiera de las cards o se la activa por teclado
- THEN la aplicación navega a `/chat`
- _Verificacion vitest:_ `test_module_card_navigates_to_chat`
