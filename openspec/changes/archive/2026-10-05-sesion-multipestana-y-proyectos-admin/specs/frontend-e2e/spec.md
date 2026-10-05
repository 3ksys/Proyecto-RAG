# Delta for frontend-e2e

Base: `openspec/specs/frontend-e2e/spec.md`. Fuente: `design.md` D2 (handoff) y la fila E2E de la
estrategia de testing.

- **MODIFIED** `ruta-protegida-redirige-a-login-sin-token`: el GIVEN agrega "sin otra pestaña
  autenticada en el mismo contexto", y la URL final es `/login` **sin** `redirect=` (design V2: el
  frontend no tiene ese parámetro; el texto viejo dejaba elegirlo al apply).
- **ADDED** `una-pestana-nueva-entra-con-la-sesion-de-otra-del-mismo-contexto` (dos páginas en un
  contexto de Playwright).

`token-nunca-en-localstorage` se re-leyó **sin cambio**: el escenario nuevo agrega su propia
aserción de `localStorage` vacío en las dos páginas.

## ADDED Requirements

### Requirement: una-pestana-nueva-entra-con-la-sesion-de-otra-del-mismo-contexto

En un mismo contexto de navegador, una página nueva que navega a una ruta protegida mientras otra
página del contexto está autenticada MUST entrar sin pasar por `/login`, recibiendo la sesión por
`BroadcastChannel` (`frontend-auth §la-sesion-se-entrega-entre-pestanas-del-mismo-origen`). Un
logout explícito en una página MUST llevar a `/login` a las demás. Ninguna página MUST tener el token
en `localStorage`. La sesión de la página A MUST sembrarse con `page.addInitScript` (que es por
página), de modo que la página B no lo reciba por la siembra. Este e2e es además la primera medición
real de la latencia contra `HANDOFF_WAIT_MS = 400`, que el design declara hipótesis.

#### Scenario: la página B entra sin login gracias a la página A

- **GIVEN** la página A autenticada en `/chat` y la página B en el mismo contexto, sin token propio
- **WHEN** B navega directamente a `/chat`
- **THEN** B queda en `/chat` sin pasar por `/login`
- **AND** `localStorage` no contiene el token en ninguna de las dos
- _Verificación playwright:_ `pestana_nueva_entra_con_la_sesion_de_otra_pestana` (`tests/e2e/session-handoff.spec.ts`, a crear)

#### Scenario: el logout en A lleva a B a /login

- **GIVEN** A y B autenticadas en el mismo contexto
- **WHEN** A cierra sesión desde el menú de usuario
- **THEN** B termina en `/login`
- _Verificación playwright:_ `logout_en_una_pestana_cierra_las_demas` (`tests/e2e/session-handoff.spec.ts`, a crear)

## MODIFIED Requirements

### Requirement: ruta-protegida-redirige-a-login-sin-token

Una visita sin token de autenticacion a cualquier ruta protegida (bajo `(app)/`, ej. `/chat`,
`/sources`), **sin otra pestaña autenticada abierta en el mismo contexto de navegador**, MUST
resultar en una redireccion automatica a `/login`, después de la espera acotada del handoff entre
pestañas. El `AuthGuard` en `(app)/layout.tsx` es el responsable de esta redireccion. MUST NOT
exponer el contenido de la ruta protegida a un usuario no autenticado (ni siquiera un flash breve de
contenido). MUST NOT retornar 401 ni 403 HTTP (es una redireccion del lado del cliente, no del
servidor). La URL final MUST ser `/login` sin parámetro `redirect`. La ruta `/login` MUST ser
accesible sin autenticacion (no redirige nuevamente).
(Previously: el GIVEN no consideraba otras pestañas —no había handoff— y la URL final podía ser
`/login?redirect=/chat` a elección del apply.)

#### Scenario: visita sin token a /chat redirige a /login

- **GIVEN** un contexto de browser nuevo, sin sesion activa (sin token en sessionStorage ni en memoria)
- **AND** sin otra pestaña autenticada en ese contexto
- **AND** ningun token previo en el `authStore` (estado inicial `status: "anon"`)
- **WHEN** el browser navega directamente a `/chat`
- **THEN** la URL final es `/login`, sin parámetro `redirect`
- **AND** la pagina muestra el boton de inicio de sesion
- **AND** el contenido del `ChatPanel` NO es visible en ningun momento (sin flash de contenido)
- _Verificacion playwright:_ `ruta_protegida_sin_token_redirige_a_login`

#### Scenario: visita sin token a /sources redirige a /login

- **GIVEN** un contexto de browser nuevo, sin sesion activa y sin otra pestaña autenticada
- **WHEN** el browser navega directamente a `/sources`
- **THEN** la URL final es `/login`, sin parámetro `redirect`
- **AND** el formulario de sources NO es visible
- _Verificacion playwright:_ `ruta_sources_sin_token_redirige_a_login`

#### Scenario: /login es accesible sin autenticacion

- **GIVEN** el browser sin sesion activa
- **WHEN** el browser navega a `/login`
- **THEN** HTTP 200 (o la pagina carga correctamente en Next.js App Router)
- **AND** la URL permanece en `/login` (no redirige en loop)
- **AND** el elemento de accion de login (boton "Iniciar sesion" o similar) es visible
- _Verificacion playwright:_ `login_page_accesible_sin_autenticacion`
