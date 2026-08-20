# Especificación frontend-home

> **Producido al archivar.** Esta spec proviene enteramente del delta de `figma-shell-home-migration`.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez integrada — todo requirement que sobrevive es
> simplemente un requirement. El encabezado `## ADDED Requirements` del delta se colapsa
> en un único **`## Requirements`**.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Aporte |
|---|---|---|---|
| `figma-shell-home-migration` | base | design.md — Decisiones 4-5; tareas Fase 7-8 | 5 `ADDED` |
| | | **Total** | **5 requirements** |

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `root-route-renders-inicio` | `openspec/changes/figma-shell-home-migration/specs/frontend-home/spec.md:11` | intacto |
| 2 | `home-greeting-and-module-grid` | ídem:43 | intacto |
| 3 | `module-visibility-role-scoped` | ídem:78 | intacto |
| 4 | `module-card-navigates-to-chat` | ídem:128 | intacto |
| 5 | `avatar-reuses-module-card-chip-pair` | ídem:163 | intacto |

### Metadatos heredados de `figma-shell-home-migration`

| Campo | Valor |
|-------|-------|
| Capability | `frontend-home` |
| Change | `figma-shell-home-migration` |
| Fuente de diseño | Figma `1868:2726` (layout general), `1885:21495` (cards de módulo) |
| Decisiones resueltas | Decisión 4 (pantalla de inicio como lanzador de módulos, no redirect a `/chat`); Decisión 5 (reutilización de par Secondary Container para avatar y chip de módulo — consistencia visual) |
| Archivos afectados | `app/(app)/page.tsx` (nuevo, renderiza inicio); `app/page.tsx` (eliminado — evita colisión de rutas, habilita AuthGuard); `components/organisms/HomeClient.tsx` (nuevo, integración store → visibleModules → contenido); `components/molecules/GreetingHeader.tsx` (nuevo, saludo con nombre interpolado); `components/molecules/ModuleCardList.tsx` (nuevo, lista de cards); `components/atoms/ModuleCard.tsx` (nuevo, card de módulo con chip + flecha); `lib/navigation/modules.ts` (nuevo, registro + `visibleModules`); `lib/auth/displayName.ts` (nuevo, derivación de nombre); `lib/auth/roleLabel.ts` (nuevo, mapeo de 5 roles a etiquetas); `lib/auth/useCan.ts` (actualización: `canDoAnywhere` + `useCanAnywhere`); `lib/auth/oidc.ts` (actualización: redirect a `/` en lugar de `/chat`) |
| Depende de | `frontend-design-system` (tokens M3, escala tipográfica); `frontend-app-shell` (shell = navbar + sidebar) |
| Habilita | lotes #2-#5 (usarán esta pantalla como punto de entrada para flujos de módulos específicos) |
| Decisiones de producto | El nombre de display usa el LOCAL PART del email (antes del `@`) cuando no hay `name`, nunca la dirección completa — corrige duplicidad de identidad en menú. Aterrizaje post-login a `/` en lugar de `/chat` — los dos módulos de este lote salen de aquí. |
| Modo testing | **Strict TDD — Vitest + React Testing Library** — mocks de stores (authStore, projectStore), router (next/navigation), selector puro de módulos (`visibleModules`), RBAC sin dependencias de backend |

---

## Nota de testing

Esta capability define la pantalla de aterrizaje autenticada. Los tests DEBEN:

- Verificar que `/` sin autenticación redirige a `/login` (frontera AuthGuard).
- Renderizar con un rol reconocido de los 5 del PRD y verificar que ambos módulos se muestran (el PRD §3.1 otorga READ a los cinco).
- Fallar cerrado: un rol ausente o no reconocido muestra cero cards de módulo, no "renderizar todo de todas formas".
- Mostrar un estado vacío explícito cuando no hay módulos visibles (con `role="status"`), no solo una pantalla en blanco.
- Verificar que el saludo interpola el nombre y el footer invita a elegir un módulo (o trata el caso vacío si no hay módulos).
- No verificar centrado/geometría mediante assertion — esos detalles son de diff, no comportamiento testeable en jsdom.
- Verificar que la navegación desde una card de módulo va a `/chat` (por ahora; los lotes #2/#3 cambiarán esto por cada módulo).

Runner:
```
npm run test -- root-layout home-page GreetingHeader ModuleCardList ModuleCard modules displayName roleLabel
npm run test:e2e -- shell-and-home unauthenticated
```

---

## Requirements

### Requirement: root-route-renders-inicio

La pantalla `inicio` (Figma `1868:2726`) MUST servirse desde `app/(app)/page.tsx` —
DENTRO del grupo de rutas `(app)` — y `app/page.tsx` MUST eliminarse en el mismo commit.
El borrado no es estético: dos páginas resolviendo a `/` es error de build en Next.

**La ubicación es la frontera de seguridad, no un detalle de organización.** `app/page.tsx`
vivía FUERA del grupo `(app)`, así que nunca pasaba por el `AuthGuard` montado en
`app/(app)/layout.tsx`, pese a que su propio comentario afirmaba lo contrario. Era
inofensivo mientras solo hacía `redirect("/chat")` — la ruta destino sí está protegida —
pero habría expuesto `/` en el momento en que renderizara contenido real. Mover el archivo
dentro del grupo es lo que pone `/` detrás del guard por primera vez, y por eso el
requisito nombra la ubicación y no solo el contenido.

En consecuencia, las visitas no autenticadas a `/` MUST redirigir a `/login`. Esa garantía
es NUEVA en este cambio; antes no existía para `/`.

#### Scenario: la visita autenticada a / renderiza la pantalla de inicio

- GIVEN un usuario autenticado
- WHEN navega a `/`
- THEN el titular de inicio y las cards de módulo renderizan desde `app/(app)/page.tsx`,
  y `app/page.tsx` ya no existe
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
de módulo según `1885:21495`. El bloque completo (saludo + fila de cards) MUST
centrarse tanto horizontal como verticalmente en la región bajo el navbar — evidencia
Figma: el saludo (x=597.5, ancho 369) y las cards (x=366, ancho 832) centran ambos en
782 (mitad de 1564); el bloque abarca y=175.5→542.5, centrando en 359 (mitad de 718).
El nombre de display MUST caer al LOCAL PART del email (`email.split("@")[0]`) cuando
no hay `name`, nunca la dirección completa — mostrar el email completo duplicaba la
identidad en las dos líneas del menú de usuario (línea primaria y línea secundaria
mostrando la misma cadena).

#### Scenario: el saludo interpola el nombre del usuario autenticado

- GIVEN un usuario autenticado con nombre de display "Mara"
- WHEN la pantalla de inicio renderiza
- THEN el titular dice "¡Hola, Mara!" seguido de "¿Qué necesitás hacer hoy?"
- _Verificacion vitest:_ `test_home_greeting_interpolates_authenticated_user_name`

#### Scenario: el centrado del bloque se verifica por inspección de diff, no por test automatizado

- GIVEN que `jsdom` no calcula layout real
- WHEN se revisa el diff de `HomeClient.tsx` (`items-center justify-center`)
- THEN se confirma el centrado horizontal y vertical contra la geometría Figma citada
  arriba — sin aserción de vitest posible, documentado así explícitamente

#### Scenario: sin nombre, el saludo usa el local part del email, nunca la dirección completa

- GIVEN una sesión sin `name`, con `email: "sbenitez@mobeats.io"`
- WHEN se deriva el nombre de display
- THEN resuelve a `"sbenitez"`, no a `"sbenitez@mobeats.io"`
- _Verificacion vitest:_ `test_display_name_email_fallback_strips_domain (D2): local part only, never the full address` (`displayName.test.ts`)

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

#### Scenario: una sesión sin rol reconocido ve un estado vacío explícito, no una pantalla en blanco

- GIVEN una sesión con memberships pero sin ningún rol reconocido
- WHEN la pantalla de inicio renderiza
- THEN la lista de cards MUST mostrar un mensaje explícito con `role="status"` en vez
  de no renderizar nada, y el saludo MUST NOT invitar a "elegir un módulo" cuando no
  hay ninguno para elegir — el copy de ambos mensajes es funcional/neutral, pendiente
  de revisión de diseño/producto
- _Verificacion vitest:_ `test_empty_module_list_renders_explicit_empty_state (C3): shows a discoverable message instead of nothing` (`ModuleCardList.test.tsx`) y `test_greeting_subtitle_reflects_empty_module_set (C3): swaps the call-to-action for an explicit empty-state message when hasModules is false` (`GreetingHeader.test.tsx`)

### Requirement: module-card-navigates-to-chat

Ambas cards de módulo (Agente de Soporte, Asistente de Proyecto) MUST navegar a
`/chat` cuando se las activa en este lote. Los lotes #2 y #3 son dueños de cambiar ese
destino. El contenido de cada card MUST centrarse y MUST llevar una afordancia de
flecha hacia la derecha al pie; el chip de icono MUST ser un cuadrado redondeado oscuro
(`rounded-xl bg-secondary text-secondary-foreground`, no un círculo claro) — el radio de
12px es M3 Medium, una elección dentro de la escala existente, no una medida confirmada
en Figma (`get_metadata` no devuelve radios de esquina). Las cards MUST medir 400px de
ancho con un gap de 32px entre ellas.

#### Scenario: activar cualquiera de las cards de módulo navega a /chat

- GIVEN la pantalla de inicio con ambas cards de módulo renderizadas
- WHEN se hace clic en cualquiera de las cards o se la activa por teclado
- THEN la aplicación navega a `/chat`
- _Verificacion vitest:_ `test_module_card_navigates_to_chat`

#### Scenario: cada card lleva una afordancia de flecha hacia la derecha

- GIVEN la lista de cards de módulo renderizada
- WHEN se inspecciona cada card
- THEN cada una contiene un ícono de flecha (`data-testid="module-card-arrow"`) pineado
  al pie
- _Verificacion vitest:_ `renders a right-arrow affordance (Figma bottom-of-card affordance, absent before this batch)` (`ModuleCard.test.tsx`) y `renders the arrow affordance in every card, one per module` (`ModuleCardList.test.tsx`)

#### Scenario: el centrado, el chip cuadrado y el ancho de 400px se verifican por inspección de diff

- GIVEN que `jsdom` no calcula layout real
- WHEN se revisa el diff de `ModuleCard.tsx` y `ModuleCardList.tsx`
- THEN se confirma `items-center text-center`, `rounded-xl bg-secondary
  text-secondary-foreground` y `w-[400px]`/`gap-8` — sin aserción de vitest posible
  para la geometría; el par de color sí se verifica
  (`secondary-foreground / secondary is >= 4.5:1`, `token-contrast.test.ts`)

### Requirement: avatar-reuses-module-card-chip-pair

El avatar del menú de usuario MUST reutilizar el MISMO par de contenedor M3 que usa el
chip de icono de la card de módulo (`bg-secondary`/`text-secondary-foreground`) — dos
tratamientos consistentes en vez de un tercero ad-hoc, reemplazando el círculo claro
anterior (`bg-accent`/`text-accent-foreground`, invertido respecto de Figma). Se
especifica el PAR de tokens, no el hex: contraste medido en `token-contrast.test.ts`
(`secondary-foreground / secondary is >= 4.5:1`, ratio real 7.45:1).

#### Scenario: el avatar usa el par Secondary Container, no el círculo claro anterior

- GIVEN el menú de usuario cerrado (avatar visible)
- WHEN se inspecciona su clase
- THEN contiene `bg-secondary`/`text-secondary-foreground` y NO `bg-accent`/`text-accent-foreground`
- _Verificacion vitest:_ `test_avatar_uses_secondary_container_pair: bg-secondary/text-secondary-foreground, not the previous light bg-accent fill` (`UserMenuClient.test.tsx`)
