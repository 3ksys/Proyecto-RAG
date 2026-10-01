# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`. Cambio: `rebrand-tekiio-ui`. Medidas exactas en
`openspec/changes/rebrand-tekiio-ui/exploration.md` ("Shell"); sidebar Figma `1873:18574`.

Las dos variantes del sidebar fijaban el control `+ Nueva consulta` "en color accent". El rebrand lo
pasa a On Surface, igual que `Proyectos`, así que las dos frases normativas cambian y los dos
requirements se copian enteros. Además, por decisión del usuario del 2026-10-01, el subtítulo de una
fila de modo General pasa de `General` a `Todas` (`chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`).
Nada más de su comportamiento cambia.

- **MODIFIED** `sidebar-consultas-shell (modificado por Bloque C de `areas-niveles-proyectos-mvp1`)`.
- **MODIFIED** `sidebar-agente-de-soporte-variant-renders-conversation-list (agregado por `figma-conversation-chrome`)`.
- **ADDED** `shell-contrato-visual-del-rebrand`.

## MODIFIED Requirements

### Requirement: sidebar-consultas-shell (modificado por Bloque C de `areas-niveles-proyectos-mvp1`)

> **Reemplaza la variante `tipo=inicio` de `openspec/specs/frontend-app-shell/spec.md`.** La base
> renderiza EXCLUSIVAMENTE la lista de módulos acotada por rol (`visibleModules`) en rutas fuera de
> `/chat`. El Figma V2 (`1080:21062`) rediseñó esa variante por completo: ya no es una lista de
> módulos, es `+ Nueva consulta`, un link `Proyectos`, una sección `PROYECTOS` y una sección
> `CONSULTAS` con subtítulo de área por ítem.

En rutas fuera de `/chat`, `AppSidebarClient` MUST renderizar: un control `+ Nueva consulta` con
texto e ícono en On Surface (`text-foreground`), 14 Medium, enlazando a `/chat?new=1` (mismo
tratamiento que la variante `tipo=Agente de Soporte`,
`sidebar-agente-de-soporte-variant-renders-conversation-list`); un link `Proyectos` hacia el módulo
de Proyectos, con el mismo tratamiento; una sección `PROYECTOS` que MUST ser el listado de proyectos **fijados** del usuario
— es el mismo listado que `fijar-proyecto-es-personal-y-observable` (`personal-projects`) ya fija,
consumido acá; y una sección `CONSULTAS` que MUST ser el historial por persona (idéntico origen y
alcance a `sidebar-agente-de-soporte-variant-renders-conversation-list`: sin filtrar por proyecto
activo), donde **cada fila MUST mostrar el subtítulo de área** de esa conversación —`Todas` para
el modo General (decisión del usuario, 2026-10-01) o el `area_name` de la fila, gobernado por
`sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve` (`chat-query`)—.

**Sin filtro de rol.** El invariante que sobrevive de la base no es "lista de módulos por rol": es
que ningún destino de backoffice (gestión de fuentes, usuarios, roles y permisos) vive en el
sidebar — siguen siendo responsabilidad del menú de usuario.
(Previously: `+ Nueva consulta` se pintaba "en color accent" (`text-accent`), y el subtítulo de
una fila General era `General`. Antes de eso, la
variante `tipo=inicio` renderizaba EXCLUSIVAMENTE la lista de módulos acotada por rol.)

#### Scenario: fuera de /chat, el sidebar muestra Nueva consulta, Proyectos, y las dos secciones

- **GIVEN** una ruta activa fuera de `/chat`
- **WHEN** `AppSidebarClient` renderiza
- **THEN** muestra `+ Nueva consulta` enlazando a `/chat?new=1`, un link `Proyectos`, una sección
  `PROYECTOS` y una sección `CONSULTAS`
- _Verificación vitest:_ `test_sidebar_consultas_renders_the_redesigned_inicio_variant`

#### Scenario: Nueva consulta y Proyectos usan On Surface, no accent

- **GIVEN** el sidebar renderizado fuera de `/chat`
- **WHEN** se inspeccionan las clases de `+ Nueva consulta` y de `Proyectos`
- **THEN** ambos llevan `text-foreground` y ninguno lleva `text-accent`
- _Verificación vitest:_ `test_sidebar_primary_items_use_on_surface_not_accent` — **a crear**

#### Scenario: la sección PROYECTOS lista exactamente los proyectos fijados

- **GIVEN** dos proyectos fijados y un tercero sin fijar
- **WHEN** el sidebar renderiza fuera de `/chat`
- **THEN** la sección `PROYECTOS` lista exactamente los dos fijados, y el tercero no aparece
- _Verificación vitest:_ comparte propiedad con `sidebar lists only pinned projects`
  (`personal-projects`)

#### Scenario: cada fila de CONSULTAS lleva el subtítulo de área

- **GIVEN** un historial con una conversación de `Tecnología` y una de modo General
- **WHEN** el sidebar renderiza fuera de `/chat`
- **THEN** la fila de `Tecnología` lleva el subtítulo `Tecnología` y la de modo General lleva `Todas`
- _Verificación vitest:_ `test_sidebar_inicio_conversation_rows_show_area_subtitle` — **a crear**

#### Scenario: sigue sin haber ningún destino de backoffice en esta variante

- **GIVEN** la variante `tipo=inicio` renderizada
- **WHEN** se inspeccionan sus links
- **THEN** cero enlazan a gestión de fuentes, usuarios o roles y permisos
- _Verificación vitest:_ `test_sidebar_inicio_shows_no_backoffice_destinations`

### Requirement: sidebar-agente-de-soporte-variant-renders-conversation-list (agregado por `figma-conversation-chrome`)

Cuando la ruta activa está bajo `/chat`, `AppSidebarClient` MUST renderizar la variante
`tipo=Agente de Soporte` del sidebar (Figma `1873:18636`/`1080:21062`, layout width 309,
`AppSidebar.tsx:34`'s existing `w-[309px]`): un icon rail, un separador vertical, y un panel. El
panel MUST mostrar una etiqueta de sección "AGENTE DE SOPORTE" (uppercase, letter-tracking,
color Outline, 12 Semibold — el mismo tratamiento de encabezado de sección que fija
`shell-contrato-visual-del-rebrand`), seguido por un control `+ Nueva consulta` con texto e ícono
leading plus en On Surface (`text-foreground`), enlazando a `/chat?new=1`, seguido por **el
historial por persona** originado de `useConversations()` (`chat-query`), llamado **sin argumentos**.

La lista MUST ser el historial general del usuario: MUST contener sus conversaciones de cualquier
área y las del modo General, y MUST NOT estar filtrada por la colección activa
(`activeCollectionId`, antes `activeProjectId` del `projectStore`/`collectionStore`). Es el lugar
al que UC-P3 y UC-P4 dicen que una conversación **vuelve** cuando sale de un proyecto personal —
esa referencia a UC-P3/UC-P4 es al agrupador personal y NO cambia con `adr-040-rename-restante`
(`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:106-107`, `:131-132`).

Cada fila de conversación (`ConversationListItem.tsx`, nueva molecule) MUST renderizar el título
de la conversación truncado a exactamente una línea con ellipsis. La fila cuyo id matching el
`conversationId` de la ruta actual MUST renderizar como selected, usando el par active existente
de `AppNav` `bg-accent/20 text-foreground` sobre `bg-card` — el mismo composite ya pinned por el
live contrast test (`frontend-design-system §m3-dark-root-tokens`), recomputado con los valores del
rebrand; este requirement no introduce ningún token nuevo.

El panel MUST renderizar su empty state (reutilizando el muted section-label treatment y
`EmptyQueryState`'s copy register) solo una vez que la lista ha resuelto AND está vacía. MUST NOT
renderizar el empty state mientras la lista esté loading, y MUST NOT renderizarla antes de que **la
sesión** esté resuelta — una sesión sin resolver es un tercer, distinto state de una lista
resolved-and-empty.
(Previously: `+ Nueva consulta` se pintaba "en color accent", y la etiqueta de sección se describía
como "muted — mismo tratamiento que el header existente 'TUS MÓDULOS'". Antes de eso, la lista se
originaba de `useConversations(activeProjectId)` y estaba particionada por el proyecto activo.)

#### Scenario: la variante Agente de Soporte renderiza en una ruta /chat

- **GIVEN** la ruta activa es `/chat`
- **WHEN** `AppSidebarClient` renderiza
- **THEN** muestra el icon rail, el separator, la etiqueta "AGENTE DE SOPORTE", y el control
  `+ Nueva consulta` enlazando a `/chat?new=1`, con `text-foreground` y sin `text-accent`
- _Verificación vitest:_ `test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route`
  — EXISTENTE, se amplía a la clase de color

#### Scenario: la lista es el historial por persona, no la del proyecto activo

- **GIVEN** un historial que contiene conversaciones de dos áreas distintas y una de modo General
- **WHEN** el sidebar renderiza con una colección activa cualquiera
- **THEN** las tres filas están presentes, y ninguna request del sidebar lleva un segmento
  `/collections/`
- _Verificación vitest:_ `test_sidebar_renders_the_person_scoped_history_not_the_active_project_list`

#### Scenario: cambiar de colección activa no cambia el historial

Control negativo del anterior: sin él, una implementación que siga pasando la colección pasa el
escenario de arriba si el mock devuelve todo igual.

- **GIVEN** el sidebar montado y el historial resuelto
- **WHEN** la colección activa cambia
- **THEN** la lista mostrada es la misma y no se dispara un refetch keyeado por la colección nueva
- _Verificación vitest:_ `test_sidebar_history_is_unaffected_by_an_active_collection_change`

#### Scenario: filas de conversación se truncan a una línea

- **GIVEN** una conversación con título más largo que el ancho del panel
- **WHEN** su fila renderiza
- **THEN** el título es una sola línea con ellipsis, nunca wrapping a segunda línea
- _Verificación vitest:_ `test_conversation_list_item_truncates_title_to_one_line`
  (`ConversationListItem.test.tsx`)

#### Scenario: la fila de la conversación activa renderiza como selected

- **GIVEN** la ruta es `/chat/c-1` y la lista contiene una conversación con id `c-1`
- **WHEN** el sidebar renderiza
- **THEN** la fila para `c-1` lleva `bg-accent/20 text-foreground` sobre `bg-card`, y ninguna otra
  fila lo hace
- _Verificación vitest:_ `test_conversation_list_item_selected_state_matches_active_conversation_id`

#### Scenario: una lista vacía, resuelta renderiza el empty state

- **GIVEN** `useConversations()` ha resuelto con cero conversaciones
- **WHEN** el sidebar renderiza
- **THEN** el empty state muestra, sin error toast
- _Verificación vitest:_ `test_sidebar_renders_empty_state_when_list_resolved_and_empty`

#### Scenario: una lista loading nunca renderiza el empty state

- **GIVEN** `useConversations()` aún está loading (`isLoading: true`)
- **WHEN** el sidebar renderiza
- **THEN** el empty state no renderiza
- _Verificación vitest:_ `test_sidebar_does_not_render_empty_state_while_loading`

#### Scenario: una sesión unresolved es distinta de una lista vacía

- **GIVEN** la sesión aún no está resuelta (sin token en `authStore`)
- **WHEN** el sidebar renderiza
- **THEN** ni la lista de conversaciones ni el empty state de "cero conversaciones" renderiza como si la
  lista estuviera resolved-and-empty
- _Verificación vitest:_ `test_sidebar_distinguishes_an_unresolved_session_from_an_empty_conversation_list`
  (`apps/frontend/tests/unit/components/AppSidebarClient.test.tsx`)

## ADDED Requirements

### Requirement: shell-contrato-visual-del-rebrand

El sidebar MUST conservar su ancho de 309px sobre Surface y renderizar el wordmark a 87×25. Los
encabezados de sección (`PROYECTOS`, `CONSULTAS`, `AGENTE DE SOPORTE`) MUST ser 12 Semibold
uppercase en color Outline. Las filas de proyecto y de consulta MUST ser 14 Medium en On Surface
Variant; la meta de cada consulta (`Área · [carpeta] Proyecto`) MUST ser 12 Regular en Outline. En
el navbar, el nombre del usuario MUST ser 14 Semibold y la línea de rol 12 Medium en On Surface
Variant. Ninguna de estas reglas cambia qué se lista ni a dónde navega.

#### Scenario: los encabezados de sección usan el tratamiento Outline uppercase

- **GIVEN** el sidebar renderizado en cualquier variante
- **WHEN** se inspeccionan sus encabezados de sección
- **THEN** cada uno lleva la clase de color Outline (`text-input` o el alias de Outline vigente),
  uppercase y `label-md`/12 Semibold
- _Verificación vitest:_ `test_sidebar_section_headers_use_outline_uppercase_treatment` — **a crear**

#### Scenario: el wordmark del sidebar mide 87×25

- **GIVEN** el sidebar renderizado
- **WHEN** se inspecciona el `svg` de `TekiioWordmark`
- **THEN** su ancho y alto declarados son 87 y 25
- _Verificación vitest:_ `test_sidebar_wordmark_renders_at_87_by_25` — **a crear**
