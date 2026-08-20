# Delta para frontend-e2e

## ADDED Requirements

### Requirement: shell-and-home-smoke

Un usuario autenticado de cualquiera de los roles del PRD §3.1 MUST poder cargar `/`, ver el
nuevo navbar, el `sidebar-consultas` y ambas cards de módulo, y navegar a
`/chat` activando una card de módulo. Esto cierra el hueco que dejó el
suite anterior, donde ningún escenario verificaba la ruta raíz. El wordmark del
sidebar MUST afirmarse por NOMBRE ACCESIBLE (`getByRole("img", { name: "Tekiio" })`),
nunca por el texto literal que renderizaba antes de existir el asset SVG — el nombre
accesible es el contrato; el tratamiento visual del wordmark no lo es.

#### Scenario: el usuario autenticado carga / y ve el nuevo shell y el contenido de inicio

- GIVEN `auth.loginAs('analyst', 'proj-1')` ejecutado
- WHEN el navegador navega a `/`
- THEN el navbar, el wordmark (por nombre accesible "Tekiio"), el `sidebar-consultas`,
  el titular de saludo y ambas cards de módulo son visibles
- _Verificacion playwright:_ `authenticated_user_sees_shell_and_home_on_root_route`

#### Scenario: activar una card de módulo navega a /chat

- GIVEN la pantalla de inicio autenticada del escenario anterior
- WHEN se activa la card "Agente de Soporte"
- THEN el navegador navega a `/chat`
- _Verificacion playwright:_ `module_card_activation_navigates_to_chat`

### Requirement: unauthenticated-root-redirects-to-login

Un navegador no autenticado que visita `/` MUST ser redirigido a `/login`,
igual que el comportamiento vigente de rutas protegidas ahora que `/` renderiza
`inicio` en lugar de un redirect pelado.

#### Scenario: la visita no autenticada a / redirige a /login

- GIVEN ninguna sesión OIDC establecida
- WHEN el navegador navega a `/`
- THEN es redirigido a `/login`
- _Verificacion playwright:_ `unauthenticated_root_visit_redirects_to_login`
