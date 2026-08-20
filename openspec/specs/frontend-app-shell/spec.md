# Especificación frontend-app-shell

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
| `figma-shell-home-migration` | base | design.md — Decisiones 3-4; tareas Fase 6 | 4 `ADDED` |
| | | **Total** | **4 requirements** |

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `navbar-replaces-legacy-header` | `openspec/changes/figma-shell-home-migration/specs/frontend-app-shell/spec.md:22` | intacto |
| 2 | `sidebar-consultas-shell` | ídem:46 | intacto |
| 3 | `navbar-topbar-presentation` | ídem:80 | intacto |
| 4 | `user-menu-navigation-surface` | ídem:110 | intacto |

### Metadatos heredados de `figma-shell-home-migration`

| Campo | Valor |
|-------|-------|
| Capability | `frontend-app-shell` |
| Change | `figma-shell-home-migration` |
| Fuente de diseño | Figma `1873:17359` (navbar), `1868:17121` (sidebar-consultas), `1868:2726` (layout general) |
| Decisiones resueltas | Decisión 3 (eliminación del header navy de 56px, reemplazo por navbar transparente M3); Decisión 4 (sidebar reutiliza plantilla de DocumentsSidebar, solo para navegación de módulos) |
| Archivos afectados | `app/(app)/layout.tsx` (reescritura para flex layout navbar + sidebar); `components/organisms/AppSidebar.tsx` + `AppSidebarClient.tsx` (navegación módulos); `components/organisms/AppTopBar.tsx` + `AppTopBarClient.tsx` (navbar); `components/molecules/UserIdentityBlock.tsx` (bloque nombre + rol); `components/molecules/AppNav.tsx` (actualización: icon + orientation props); `components/organisms/UserMenuClient.tsx` (actualización: gestion de fuentes link, rol en menú); `components/molecules/AppNavClient.tsx` (eliminación — superado por registro de módulos) |
| Depende de | `frontend-design-system` (tokens M3, escala tipográfica) |
| Habilita | `frontend-home` (renderiza dentro del shell); lotes #2-#5 (reutilizan shell) |
| Diferimientos deliberados | Toast host `1873:18817`, share-chat modal `1873:18821`/`1873:18841`, blocked-project tooltip `1873:18802` quedan fuera — se disparan solo desde contextos de conversación/proyecto que esta pantalla no presenta. Especificar en lote #2. |
| Modo testing | **Strict TDD — Vitest + React Testing Library** — mocks de stores (authStore), router (next/navigation), componentes puros sin dependencias de datos remotos |

---

## Nota de testing

Esta capability define el chrome compartido por toda ruta autenticada. Los tests DEBEN:

- Renderizar el shell de forma aislada bajo `AuthGuard`, verificando que sin autenticación no renderiza nada (border de amenaza).
- Mockeary `authStore.claims` con roles reconocidos (los 5 del PRD) para verificar que el shell renderiza según rol.
- Verificar la invariante C2 (el shell MUST mantener siempre una ruta viva a `/sources`, actualmente en `UserMenuClient`).
- Fallar cerrado cuando un rol no reconocido se presenta (cero modules visibles, no "renderizar todo de todas formas").
- No verificar geometría (navbar 54px, sidebar 309px) mediante assertion — esos son detalles de diff, no comportamiento testeable en jsdom.

Runner:
```
npm run test -- AppNav AppSidebar AppTopBar UserIdentityBlock UserMenuClient app-layout
```

---

## Requirements

### Requirement: navbar-replaces-legacy-header

El header azul marino de 56px hardcodeado en `app/(app)/layout.tsx` MUST eliminarse en
el mismo commit que aterriza el nuevo navbar, estructurado según el Figma `1873:17359`.
El navbar MUST renderizar un bloque de identidad que muestre el nombre del usuario
autenticado y una línea `Rol: <role>`, usando el vocabulario de roles ya expuesto por
`authStore.claims.roles`/`useCan` (`org_admin`, `project_manager`, `analyst`,
`qa`, `viewer` — PRD §3.1); no se introduce ningún vocabulario de roles nuevo. MUST usarse
únicamente clases basadas en tokens — ningún literal de color.

#### Scenario: el header legacy se elimina junto con el nuevo navbar en un solo commit

- GIVEN el diff que introduce el nuevo navbar
- WHEN se lo inspecciona
- THEN el componente de header hardcodeado antiguo y sus tests colocados junto a él se eliminan
  en ese mismo commit

#### Scenario: el navbar renderiza el literal de rol existente del usuario autenticado

- GIVEN `authStore.claims.roles` resuelve a `analyst` para el proyecto activo
- WHEN el navbar renderiza
- THEN muestra `Rol: analyst` (o su etiqueta de display), nunca un rol inventado
- _Verificacion vitest:_ `test_navbar_renders_existing_role_literal`

### Requirement: sidebar-consultas-shell

Un componente estructural `sidebar-consultas` MUST renderizar la variante "inicio"
del Figma `1868:17121` (309x916) dentro del layout de inicio, reutilizando
`DocumentsSidebar` solo como plantilla estructural — no extendido en su lugar.
El sidebar MUST renderizar EXCLUSIVAMENTE la lista de módulos acotada por rol
(`visibleModules`): ningún destino de backoffice (gestión de fuentes, usuarios,
roles y permisos) vive aquí — es lo que muestra el Figma y lo que el código hace
hoy. Esos destinos son responsabilidad del menú de usuario
(`user-menu-navigation-surface`).

#### Scenario: el sidebar renderiza la navegación de módulos "inicio"

- GIVEN el layout de inicio
- WHEN renderiza
- THEN `sidebar-consultas` muestra el wordmark, el header "TUS MÓDULOS" y un link por
  módulo visible
- _Verificacion vitest:_ `test_sidebar_consultas_renders_inicio_variant`

#### Scenario: el sidebar renderiza solo los módulos visibles por rol, sin destinos de backoffice

- GIVEN un usuario autenticado con un rol reconocido
- WHEN el sidebar renderiza
- THEN muestra únicamente los dos links de módulo — cero links de gestión de fuentes,
  usuarios o roles y permisos
- _Verificacion vitest:_ `test_sidebar_module_links_render_for_recognized_role: both module links render, and ONLY the two modules (D1: no /sources entry)` (`AppSidebarClient.test.tsx`)

#### Scenario: un rol no reconocido no ve ningún módulo (fail-closed)

- GIVEN una sesión con memberships pero sin rol reconocido
- WHEN el sidebar renderiza
- THEN no muestra ningún link de módulo
- _Verificacion vitest:_ `test_sidebar_module_links_fail_closed_for_unrecognized_role` (`AppSidebarClient.test.tsx`)

### Requirement: navbar-topbar-presentation

El navbar (`AppTopBar`) MUST NOT tener superficie propia (sin `bg-card`/`border-b`):
en Figma es transparente sobre el fondo de página, no una banda separada. MUST medir
54px de alto. El área de contenido bajo el navbar MUST tener gutters laterales de 24px
y un inset superior de 16px (el navbar flota, no es edge-to-edge) — medidas tomadas del
frame Figma `1868:2726` (instancia de navbar en x=24,y=16 dentro de un área de 1612px
de ancho). Desviación deliberada: la instancia real del navbar mide 1572px de ancho,
dejando 24px a la izquierda pero solo 16px a la derecha, mientras que la región de
contenido debajo es simétrica 24/24; esa asimetría de 8px se trata como drift del
archivo de diseño, no como intención, y ambos lados se alinean a 24px aquí — a
revisar si una medición futura de Figma confirma lo contrario. El bloque de identidad
(nombre + rol) y el avatar MUST agruparse juntos en el extremo derecho del navbar (no
distribuidos en extremos opuestos), con el nombre por encima de la línea de rol.

#### Scenario: la geometría del navbar se verifica por inspección de diff, no por test automatizado

- GIVEN que `jsdom` (entorno de Vitest) no calcula layout real — sin motor de caja
- WHEN se revisa el diff de `AppTopBar.tsx` y `app/(app)/layout.tsx`
- THEN se confirma la ausencia de `bg-card`/`border-b`, la altura `h-[54px]` y los
  gutters `px-6 pt-4` — sin aserción de vitest posible; documentado así explícitamente
  en vez de fabricar un test que solo repetiría el nombre de la clase

#### Scenario: el bloque de identidad se agrupa junto al avatar, nombre antes que rol

- GIVEN un usuario autenticado con nombre y rol reconocido
- WHEN el navbar renderiza
- THEN el nombre aparece antes que la línea "Rol: X", ambos alineados a la derecha
- _Verificacion vitest:_ `renders the name before the role line, in that order` (`UserIdentityBlock.test.tsx`)

### Requirement: user-menu-navigation-surface

El menú de usuario (dropdown del avatar, `UserMenuClient`) MUST comportarse como una
superficie de NAVEGACIÓN, no solo una tarjeta de identidad. MUST incluir una entrada
"Gestión de fuentes" → `/sources` con icono líder, y "Cerrar sesión" con un icono de
salida al final en color neutro (`text-popover-foreground`, nunca `text-destructive` —
cerrar sesión no es una acción destructiva).

**Invariante (relocalización del hallazgo 4R C2 — "el shell siempre debe tener una
ruta viva a `/sources`"):** el shell MUST mantener siempre al menos una ruta viva y
alcanzable hacia la gestión de fuentes, sin importar qué componente la aloje. Vivía en
el sidebar (`AppSidebarClient`); la Figma del menú de usuario mostró que ese no es su
lugar, así que se RELOCALIZÓ al menú, no se eliminó. Quien sea el próximo dueño hereda
la misma obligación — borrar el ítem de menú sin proveer una ruta viva equivalente
viola este requirement tanto como borrar el link del sidebar lo violaba antes.

Un ítem de menú MUST NOT enlazar a una ruta que no existe todavía: "Usuarios" y
"Roles y permisos" aparecen en el frame de Figma del menú, pero sus rutas llegan con
el lote #5 — no se agregan aquí. Registrado para que el lote #5 no redescubra que el
Figma ya los muestra; agregar esas dos entradas (iconos `Users`/`Lock` de lucide-react,
ya verificados como exports reales) es la continuación mecánica pendiente.

El menú MUST NOT filtrar por rol en este lote (decisión de producto temporal): todo
usuario autenticado ve "Gestión de fuentes" sin importar su rol PRD. Se revisará
explícitamente cuando los lotes #4/#5 introduzcan roles de backoffice de menor
privilegio — no asumir que sigue siendo correcto mostrarlo a todo rol una vez existan.

#### Scenario: el menú mantiene una ruta viva a gestión de fuentes (invariante relocalizada)

- GIVEN un usuario autenticado, cualquier rol
- WHEN abre el menú de usuario
- THEN existe un `menuitem` "Gestión de fuentes" con `href="/sources"`
- _Verificacion vitest:_ `test_user_menu_renders_gestion_de_fuentes_link: the shell always keeps a live route to /sources — relocated from AppSidebarClient` (`UserMenuClient.test.tsx`)

#### Scenario: el menú no enlaza todavía a rutas que no existen

- GIVEN el frame de Figma que muestra "Usuarios" y "Roles y permisos" en el menú
- WHEN el menú renderiza en este lote
- THEN ninguna de esas dos entradas existe todavía
- _Verificacion vitest:_ `test_user_menu_does_not_render_usuarios_or_roles_entries_yet: Usuarios/Roles y permisos are deferred to batch #5 (routes do not exist yet)` (`UserMenuClient.test.tsx`)

#### Scenario: cerrar sesión es neutral, no destructivo

- GIVEN el menú de usuario abierto
- WHEN se inspecciona el botón "Cerrar sesión"
- THEN su clase no contiene `text-destructive` y lleva un icono de salida al final
- _Verificacion vitest:_ `test_cerrar_sesion_is_neutral_not_destructive (D4): logging out is not a destructive action — neutral colour, trailing exit icon` (`UserMenuClient.test.tsx`)
