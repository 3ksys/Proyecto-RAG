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

### Requirement: sidebar-consultas-shell (modificado por `figma-conversation-chrome`)

El componente estructural `sidebar-consultas` (`AppSidebar.tsx` / `AppSidebarClient.tsx`) MUST
renderizar una de dos variantes, seleccionada por pathname dentro de `AppSidebarClient` (que ya
lee `usePathname()`): `tipo=inicio` (Figma `1868:17121`, 309x916), la default, o
`tipo=Agente de Soporte` (Figma `1873:18636`/`1080:21062`) cuando la ruta activa está bajo `/chat`
— especificada por `sidebar-agente-de-soporte-variant-renders-conversation-list` en el delta de
esta slice. En la variante `tipo=inicio`, el sidebar MUST renderizar EXCLUSIVAMENTE la lista de
módulos acotada por rol (`visibleModules`), reutilizando `DocumentsSidebar` solo como plantilla
estructural — no extendido en su lugar. Independientemente de variante, ningún destino de
backoffice (gestión de fuentes, usuarios, roles y permisos) MUST vivir en el sidebar — ese
invariant, no la exclusividad de lista de módulos por sí misma, es lo que este requirement
protege; esos destinos siguen siendo responsabilidad del menú de usuario
(`user-menu-navigation-surface`).

(Previously: exclusivity applied unconditionally, before a second sidebar variant existed. The
invariant that actually matters — no backoffice destinations in the sidebar — is restated so it
survives independently of which variant renders.)

#### Scenario: el sidebar renderiza la variante "inicio" de navegación de módulos

- GIVEN el home layout, en una ruta no bajo `/chat`
- WHEN renderiza
- THEN `sidebar-consultas` muestra el wordmark, el header "TUS MÓDULOS" y un link por
  módulo visible
- _Verificacion vitest:_ `test_sidebar_consultas_renders_inicio_variant`

#### Scenario: la variante "inicio" renderiza solo módulos visibles por rol, sin destinos de backoffice

- GIVEN un usuario autenticado con un rol reconocido, en una ruta no bajo `/chat`
- WHEN el sidebar renderiza
- THEN muestra únicamente los dos links de módulo — cero links de gestión de fuentes,
  usuarios o roles y permisos
- _Verificacion vitest:_ `test_sidebar_module_links_render_for_recognized_role`
  (`AppSidebarClient.test.tsx`)

#### Scenario: un rol no reconocido no ve ningún módulo (fail-closed)

- GIVEN una sesión con memberships pero sin rol reconocido
- WHEN el sidebar renderiza
- THEN no muestra ningún link de módulo
- _Verificacion vitest:_ `test_sidebar_module_links_fail_closed_for_unrecognized_role`
  (`AppSidebarClient.test.tsx`)

#### Scenario: la variante Agente de Soporte también muestra cero destinos de backoffice

- GIVEN un usuario autenticado en una ruta bajo `/chat`
- WHEN el sidebar renderiza su variante `tipo=Agente de Soporte`
- THEN muestra la lista de conversaciones, y cero links de gestión de fuentes, usuarios o roles
  y permisos
- _Verificacion vitest:_ `test_sidebar_agente_de_soporte_variant_shows_no_backoffice_destinations`

### Requirement: navbar-topbar-presentation (modificado por `figma-conversation-chrome`)

El navbar (`AppTopBar`) MUST NOT tener superficie propia (sin `bg-card`/`border-b`):
en Figma es transparente sobre el fondo de página, no una banda separada. MUST medir
54px de alto. El área de contenido bajo el navbar MUST tener gutters laterales de 24px
y un inset superior de 16px (el navbar flota, no es edge-to-edge) — medidas tomadas del
frame Figma `1868:2726` (instancia de navbar en x=24,y=16 dentro de un área de 1612px
de ancho). Desviación deliberada: la instancia real del navbar mide 1572px de ancho,
dejando 24px a la izquierda pero solo 16px a la derecha, mientras que la región de
contenido debajo es simétrica 24/24; esa asimetría de 8px se trata como drift del
archivo de diseño, no como intención, y ambos lados se alinean a 24px aquí — a
revisar si una medición futura de Figma confirma lo contrario.

`AppTopBar` MUST aceptar un opcional prop `leftSlot?: React.ReactNode`, renderizado con `mr-auto`
en el slot (`AppTopBar.tsx`). El bloque de identidad (nombre + rol) y el avatar MUST permanecer
agrupados juntos en el extremo derecho del navbar vía `justify-end` en el flex container del
navbar — MUST NOT cambiar a `justify-between`, nombre antes que rol. `justify-between` regresaría
la corrección del Lote 9 contra Figma `1868:2726` documentada en `AppTopBar.tsx:13-17`: empujaría
`leftSlot` e el bloque de identidad a extremos opuestos, lo que es exactamente el layout
"distribuido en extremos opuestos" que este requirement forbids. `mr-auto` en `leftSlot`, combinado
con `justify-end` en el container, es el mecanismo que permite que exista un left slot mientras el
bloque de identidad y avatar permanecen agrupados a la derecha.

(Previously: did not mention `leftSlot`; the grouped-at-the-right invariant held because no
left-side content existed. This slice adds the conversation-title `leftSlot`, so the mechanism
that keeps the invariant true is now named explicitly.)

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

#### Scenario: un populated leftSlot mantiene el bloque de identidad y avatar agrupados a la derecha

- GIVEN `<AppTopBar leftSlot={<span>Conversation title</span>} />` con un usuario autenticado
- WHEN el navbar renderiza
- THEN el bloque de identidad y avatar permanecen adjacent al extremo derecho, y el flex
  container del navbar lleva `justify-end`, nunca `justify-between`
- _Verificacion vitest:_ `test_app_top_bar_left_slot_does_not_regress_justify_end_grouping`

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

---

### Requirement: sidebar-agente-de-soporte-variant-renders-conversation-list (agregado por `figma-conversation-chrome`)

Cuando la ruta activa está bajo `/chat`, `AppSidebarClient` MUST renderizar la variante
`tipo=Agente de Soporte` del sidebar (Figma `1873:18636`/`1080:21062`, layout width 309,
`AppSidebar.tsx:34`'s existing `w-[309px]`): un icon rail, un separador vertical, y un panel. El
panel MUST mostrar una etiqueta de sección "AGENTE DE SOPORTE" (uppercase, letter-tracking,
muted — mismo tratamiento que el header existente "TUS MÓDULOS", `AppSidebar.tsx:43-45`), seguido
por un control `+ Nueva consulta` en color accent con icono leading plus, enlazando a
`/chat?new=1`, seguido por la lista de conversaciones originada de `useConversations(activeProjectId)`
(`chat-query`).

Cada fila de conversación (`ConversationListItem.tsx`, nueva molecule) MUST renderizar el título
de la conversación truncado a exactamente una línea con ellipsis. La fila cuyo id matching el
`conversationId` de la ruta actual MUST renderizar como selected, usando el par active existente
de `AppNav` `bg-accent/20 text-foreground` sobre `bg-card` — el mismo composite ya pinned por el
live contrast test (`frontend-design-system:116-120`); este requirement introduce ningún token
nuevo y ningún nuevo caso de contraste.

El panel MUST renderizar su empty state (reutilizando el muted section-label treatment y
`EmptyQueryState`'s copy register) solo una vez que la lista ha resuelto AND está vacía. MUST NOT
renderizar el empty state mientras la lista esté loading, y MUST NOT renderizarla antes de que
`activeProjectId` esté resuelto — un proyecto unresolved es un tercer, distinto state de una
lista resolved-and-empty.

#### Scenario: la variante Agente de Soporte renderiza en una ruta /chat

- GIVEN la ruta activa es `/chat`
- WHEN `AppSidebarClient` renderiza
- THEN muestra el icon rail, el separator, la etiqueta "AGENTE DE SOPORTE", y el control
  `+ Nueva consulta` enlazando a `/chat?new=1`
- _Verificacion vitest:_ `test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route`

#### Scenario: filas de conversación se truncan a una línea

- GIVEN una conversación con título más largo que el ancho del panel
- WHEN su fila renderiza
- THEN el título es una sola línea con ellipsis, nunca wrapping a segunda línea
- _Verificacion vitest:_ `test_conversation_list_item_truncates_title_to_one_line`
  (`ConversationListItem.test.tsx`)

#### Scenario: la fila de la conversación activa renderiza como selected

- GIVEN la ruta es `/chat/c-1` y la lista contiene una conversación con id `c-1`
- WHEN el sidebar renderiza
- THEN la fila para `c-1` lleva `bg-accent/20 text-foreground` sobre `bg-card`, y ninguna otra
  fila lo hace
- _Verificacion vitest:_ `test_conversation_list_item_selected_state_matches_active_conversation_id`

#### Scenario: una lista vacía, resuelta renderiza el empty state

- GIVEN `useConversations` ha resuelto con cero conversaciones para el proyecto activo
- WHEN el sidebar renderiza
- THEN el empty state muestra, sin error toast
- _Verificacion vitest:_ `test_sidebar_renders_empty_state_when_list_resolved_and_empty`

#### Scenario: una lista loading nunca renderiza el empty state

- GIVEN `useConversations` aún está loading (`isLoading: true`)
- WHEN el sidebar renderiza
- THEN el empty state no renderiza
- _Verificacion vitest:_ `test_sidebar_does_not_render_empty_state_while_loading`

#### Scenario: un proyecto activo unresolved es distinto de una lista vacía

- GIVEN `activeProjectId` aún no está resuelto
- WHEN el sidebar renderiza
- THEN ni la lista de conversaciones ni el empty state de "cero conversaciones" renderiza como
  si el proyecto estuviera resolved-and-empty
- _Verificacion vitest:_ `test_sidebar_distinguishes_unresolved_project_from_empty_conversation_list`

---

### Requirement: app-nav-supports-icon-only-rendering (agregado por `figma-conversation-chrome`)

`AppNav` MUST aceptar un optional icon-only rendering mode (a boolean prop, e.g.
`iconOnly?: boolean`, defaulting a `false` — el exact behavior de hoy), siguiendo el precedent
que el archivo ya documenta para sí mismo para los existing `icon` y `orientation` props
(`AppNav.tsx:7-9`). Cuando esté enabled, `AppNav` MUST ocultar la visible label de cada item
mientras preserva el item's accessible name, derivado de `NavItem.label` (e.g. vía `aria-label` o
un visually-hidden label element). La existing `aria-current` exclusivity logic
(`AppNav.tsx:77-80,96`) MUST ser reutilizada unchanged — este mode MUST NOT duplicarla en un nuevo
component.

#### Scenario: icon-only mode oculta visible labels pero mantiene el accessible name

- GIVEN `<AppNav items={[{ href: '/chat', label: 'Chat', icon: ChatIcon }]} iconOnly />`
- WHEN renderiza
- THEN no hay visible text node que lea "Chat", pero el accessible name del item (queryable vía
  `getByRole('link', { name: 'Chat' })`) aún resuelve
- _Verificacion vitest:_ `test_app_nav_icon_only_hides_label_text_but_keeps_accessible_name`

#### Scenario: default rendering es unchanged cuando iconOnly se omite

- GIVEN `<AppNav items={[...]} />` sin el prop `iconOnly`
- WHEN renderiza
- THEN visible labels renderan exactamente como antes de este cambio
- _Verificacion vitest:_ `test_app_nav_default_rendering_unchanged_without_icon_only_prop`

---

### Requirement: navbar-conversation-title-renders-in-left-slot (agregado por `figma-conversation-chrome`)

Cuando la ruta activa es un conversation context (`/chat`, `/chat?new=1`, o `/chat/{id}`),
`AppTopBarClient` MUST componer un nuevo client organism (e.g. `ConversationTitleClient.tsx`) en
`AppTopBar.leftSlot`, renderizando la variante `tipo=solo nombre` del navbar (Figma `1873:17397`,
1572×54): el título de la conversación activa, truncado a una línea. Activando el título (click,
u `Enter`/`Space` mientras focused — MUST ser keyboard-reachable y MUST exponer un accessible
name describiendo la rename action) MUST cambiar el navbar a la variante `tipo=editar nombre`,
especificada por `navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape` en este delta.
En una pestaña `?new=1` sin conversación adoptada aún, no renderiza título (nada para renombrar
hasta que la primer respuesta cree una).

#### Scenario: el título de conversación renderiza en el left slot del navbar

- GIVEN la ruta es `/chat/c-1` y la conversación `c-1` tiene el título "Acordes de guitarra"
- WHEN el navbar renderiza
- THEN `AppTopBar.leftSlot` contiene el texto "Acordes de guitarra", truncado a una línea
- _Verificacion vitest:_ `test_navbar_renders_active_conversation_title_in_left_slot`

#### Scenario: activando el título cambia a edit mode

- GIVEN el navbar mostrando un conversation title en `tipo=solo nombre`
- WHEN el usuario activa el título (click, o `Enter`/`Space` mientras focused)
- THEN el navbar cambia a `tipo=editar nombre`, renderizando un editable input pre-filled con el
  título actual
- _Verificacion vitest:_ `test_activating_navbar_title_switches_to_edit_mode`

#### Scenario: una conversación fresca, not-yet-created muestra no title

- GIVEN la ruta es `/chat?new=1` y ninguna pregunta ha sido hecha aún
- WHEN el navbar renderiza
- THEN `AppTopBar.leftSlot` renderiza ningún conversation title
- _Verificacion vitest:_ `test_navbar_renders_no_title_before_first_conversation_is_created`

---

### Requirement: conversation-title-fallback-renders-verbatim-english-declared-deviation (agregado por `figma-conversation-chrome`)

**Declared deviation, not a discovered limitation.** Cuando un conversation `title` equals el
backend's literal fallback string `"Untitled conversation"` (`CONVERSATION_TITLE_FALLBACK`,
`conversation_title.py:57` — emitted cuando la primer pregunta fue blank o whitespace-only,
reachable porque `/query` declara `question: str` sin `min_length`), ambas la sidebar row
(`ConversationListItem`) y el navbar title (`ConversationTitleClient`) MUST renderizar ese string
verbatim, English word order included, en vez de mirroring it como una translated o re-coined
Spanish string.

Esto es deliberate: mirroring la constant client-side (matching en la exact string, then swapping
in Spanish copy) se vería correcto hoy y entonces fallaría silenciosamente el momento en que la
backend constant cambia, porque el frontend no puede importar una Python constant, así que no
test puede pintar los dos juntos — una coupling por string equality sin compiler o test
enforcing it. Renderizar verbatim mantiene una única source of truth, al declared cost de un
English string surfaceando en una otherwise Spanish UI, en el rare case una blank primer pregunta
fue nunca mandada — un caso el usuario puede immediately corregir con un rename.

#### Scenario: una conversación con el fallback title renderiza verbatim en el sidebar

- GIVEN una conversación con `title: "Untitled conversation"`
- WHEN su fila renderiza en `ConversationListItem`
- THEN el visible text es exactamente "Untitled conversation", no una translated o reworded string
- _Verificacion vitest:_ `test_conversation_list_item_renders_fallback_title_verbatim_in_english`

#### Scenario: una conversación con el fallback title renderiza verbatim en el navbar

- GIVEN la conversación activa tiene `title: "Untitled conversation"`
- WHEN el navbar's `tipo=solo nombre` variant renderiza
- THEN el visible text es exactamente "Untitled conversation"
- _Verificacion vitest:_ `test_navbar_conversation_title_renders_fallback_title_verbatim_in_english`

---

### Requirement: navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape (agregado por `figma-conversation-chrome`)

La variante `tipo=editar nombre` del navbar (Figma `1875:20292`, 1572×54: un bordered input con
text cursor, sin confirm/cancel buttons) MUST ser built en la shared `components/ui/text-field.tsx`
primitive. Presionando `Enter` o blur del input MUST commit la edit vía `useRenameConversation`
(`PATCH /projects/{pid}/conversations/{cid}`, `chat-query`). Presionando `Escape` MUST cancelar
la edit y revert a `tipo=solo nombre` con el pre-edit title, sin mandar una request. Submitting
un empty o whitespace-only title MUST cancelar la edit el same way Escape lo hace — MUST NOT ser
mandado al servidor (el endpoint responde 422 para ello, `schemas/conversations.py:153-158`, y un
422 el usuario no puede interpretar es peor que un silent no-op). El input MUST cap a 80
caracteres, mirroring `CONVERSATION_TITLE_MAX_LEN` (`conversation_title.py:41`), así un pasted
long title nunca puede producir una request el endpoint itself rechazaría.

**Declared consequence, not a bug to fix.** Un committed rename executa `UPDATE conversations SET
title = :title` (`conversation_repository.py:255`); la tabla `conversations` lleva un `updated_at`
trigger (migration `20260820_0001`), y el sidebar list ordena por `updated_at DESC`. Un rename
por lo tanto cuenta como activity a nivel base de datos, y la renamed conversation's row MUST
mover al top del sidebar list una vez `conversation-mutations-invalidate-sidebar-list-query`
(`chat-query`) refetch lo. El UI MUST NOT compensar por u suppress ese reordering.

#### Scenario: Enter commitea el rename

- GIVEN el navbar en `tipo=editar nombre` con el input conteniendo "New title"
- WHEN el usuario presiona `Enter`
- THEN `useRenameConversation` es llamado con `title: "New title"`, y el navbar retorna a
  `tipo=solo nombre` mostrando el nuevo título
- _Verificacion vitest:_ `test_navbar_rename_enter_commits_new_title`

#### Scenario: blur commitea el rename

- GIVEN el navbar en `tipo=editar nombre` con texto editado
- WHEN el input pierde focus sin presionar `Enter` o `Escape`
- THEN `useRenameConversation` es llamado con el edited title
- _Verificacion vitest:_ `test_navbar_rename_blur_commits_edited_title`

#### Scenario: Escape cancelea sin mandar una request

- GIVEN el navbar en `tipo=editar nombre` con texto editado
- WHEN el usuario presiona `Escape`
- THEN `useRenameConversation` nunca es llamado, y el navbar reverts a `tipo=solo nombre` con el
  título original
- _Verificacion vitest:_ `test_navbar_rename_escape_cancels_without_request`

#### Scenario: un empty title cancelea en vez de ser mandado

- GIVEN el navbar en `tipo=editar nombre` con el input cleared a solo whitespace
- WHEN el usuario presiona `Enter` o blur del input
- THEN `useRenameConversation` nunca es llamado, y el navbar reverts a `tipo=solo nombre` con el
  título original
- _Verificacion vitest:_ `test_navbar_rename_empty_title_cancels_instead_of_erroring`

#### Scenario: el input capea a 80 caracteres

- GIVEN el navbar en `tipo=editar nombre`
- WHEN el usuario pasta una string más larga que 80 caracteres
- THEN el input's value capea a 80 caracteres
- _Verificacion vitest:_ `test_navbar_rename_input_caps_at_eighty_characters`

#### Scenario: un committed rename mueve la conversación's row al top del sidebar list

- GIVEN una conversación ranked tercera en el sidebar list antes de renaming
- WHEN el usuario lo renombra y el rename commitea successfully
- THEN, una vez la invalidated list query refetch, esa conversación's row es ahora primero, y el
  UI no intenta preservar su prior position
- _Verificacion vitest:_ `test_committed_rename_reorders_conversation_to_top_of_sidebar_list`

---

### Requirement: chat-module-rail-double-highlight-declared-deviation (agregado por `figma-conversation-chrome`, RESUELTO por el chrome del asistente de proyecto)

**DESVIACION RESUELTA.** Este requirement documentaba una divergencia deliberada de Figma: en
cualquier ruta bajo `/chat`, el icon rail mostraba DOS module icons en estado activo donde Figma
muestra exactamente uno. La causa era que el modulo "Agente de Soporte" y el modulo "Asistente de
Proyecto" compartian `href: "/chat"`, y `aria-current-exclusivity`
(`frontend-design-system:396-404`) — un requirement vivo derivado de un 4R — manda que el estilo
visual activo siga marcando cada item que matchea mientras el destino sea ambiguo, con
`aria-current="page"` ausente de todos ellos.

El requirement nombraba su propio unico fix admisible: "per-module routing (distinct hrefs para
distinct modules)", declarandolo fuera del alcance de aquel slice de chrome. Ese fix ya aterrizo:
`modules.ts` apunta el modulo de asistente de proyecto a `/project-assistant`, su propia ruta. Los
hrefs ya no colisionan, el match dejo de ser ambiguo, y el rail marca exactamente un modulo por
ruta — coincidiendo con Figma.

`aria-current-exclusivity` NO se modifico, ni tampoco la logica de active-match de `AppNav`, y vale
entender por que: la exclusividad nunca fue el problema. Estaba haciendo exactamente su trabajo,
suprimiendo `aria-current` ante un destino ambiguo. Lo que cambio es que el destino dejo de ser
ambiguo, asi que el Agente de Soporte ahora reclama legitimamente el `aria-current="page"` que la
exclusividad le suprimia a ambos. Un fix que hubiera tocado la exclusividad para forzar un solo
icono habria revertido en silencio un requirement producido por un review 4R previo — exactamente
lo que el texto original prohibia.

Se conserva el requirement con su ID original en vez de borrarlo, para que cualquier referencia
siga resolviendo y para que la desviacion quede trazable: existio, estuvo declarada, y se cerro por
la via que ella misma sanciono.

#### Scenario: exactamente un module icon activo en /chat, ahora que los hrefs difieren

- GIVEN el rail renderizado en ruta `/chat`, con el modulo de soporte en `href: "/chat"` y el de
  asistente de proyecto en `href: "/project-assistant"`
- WHEN el rail renderiza
- THEN el module icon de Agente de Soporte lleva el estilo visual activo Y lleva
  `aria-current="page"`
- AND el module icon de Asistente de Proyecto NO lleva el estilo visual activo ni
  `aria-current="page"`
- _Verificacion vitest:_ `test_chat_module_rail_highlights_exactly_one_module_now_that_hrefs_differ`
  (reemplaza `test_chat_module_rail_shows_both_icons_active_when_hrefs_collide`, cuya premisa —la
  colision de hrefs— ya no existe)
