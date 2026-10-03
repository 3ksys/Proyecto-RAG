# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril
Grande). El subtítulo de cada fila de `CONSULTAS` pasa a las reglas de P7 (una área, área con
carpetas, varias entradas), y `+ Nueva consulta` reinicia la selección por intención aunque su URL
coincida con la actual (propuesta, pregunta 3).

- **MODIFIED** `sidebar-consultas-shell (modificado por Bloque C de areas-niveles-proyectos-mvp1 y por chat-shell-unificado)`.

## MODIFIED Requirements

### Requirement: sidebar-consultas-shell (modificado por Bloque C de `areas-niveles-proyectos-mvp1` y por `chat-shell-unificado`)

En **toda** ruta del shell `(app)` —incluidas `/chat` y `/chat/[conversationId]`— `AppSidebarClient`
MUST renderizar el mismo sidebar, sin variantes por ruta: el wordmark enlazando a `/`; un control
`+ Nueva consulta` con texto e ícono en On Surface (`text-foreground`), 14 Medium, enlazando a
`/chat?new=1`; un link `Proyectos` hacia el módulo de Proyectos, con el mismo tratamiento; una
sección `PROYECTOS` que MUST ser el listado de proyectos **fijados** del usuario —es el mismo listado
que `fijar-proyecto-es-personal-y-observable` (`personal-projects`) ya fija, consumido acá—; y una
sección `CONSULTAS` que MUST ser el historial por persona, donde **cada fila MUST mostrar el
subtítulo de alcance** de esa conversación con las reglas de
`sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve` (`chat-query`, P7): `Todas` para el
modo General, el `area_name` de una única área completa, `Área · Carpeta[, Carpeta]` para una única
área con carpetas sueltas, y `Primera + N` para varias entradas, con el detalle en un tooltip. Una
fila con `access_state: "blocked"` MUST mostrar su título original seguido de
`(Conversación no disponible)` y conservar su menú de acciones (`chat-query
§una-conversacion-bloqueada-se-lista-con-su-titulo-y-la-marca-de-no-disponible`, decisión del
usuario del 2026-10-02).

**Activar `+ Nueva consulta` MUST reiniciar la selección a `Todas` en cada activación**, incluida la
que ocurre estando ya en `/chat?new=1` (`chat-query
§la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion`): el reinicio cuelga de
la intención, no del cambio de URL.

**El historial de `CONSULTAS`** (absorbido de `sidebar-agente-de-soporte-variant-renders-conversation-list`,
retirado por este cambio) MUST originarse de `useConversations()` (`chat-query`), llamado **sin
argumentos**. MUST ser el historial general del usuario: MUST contener sus conversaciones de
cualquier alcance —incluidas las bloqueadas por revocación— y las del modo General, y MUST NOT estar
filtrado por la colección activa (`activeCollectionId`). Es el lugar al que UC-P3 y UC-P4 dicen que
una conversación **vuelve** cuando sale de un proyecto personal
(`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:106-107`, `:131-132`).
Cada fila (`ConversationListItemClient`) MUST renderizar el título truncado a una línea con
ellipsis y conservar su menú de acciones. La fila cuyo id coincide con el `conversationId` de la
ruta actual MUST renderizar como seleccionada. El empty state MUST renderizar solo una vez que la
lista resolvió Y está vacía; MUST NOT renderizar mientras la lista está cargando, ni antes de que
**la sesión** esté resuelta —una sesión sin resolver es un tercer estado, distinto de una lista
resuelta y vacía—.

**Sin filtro de rol y sin módulos.** Ningún destino de backoffice (gestión de fuentes, usuarios,
roles y permisos) vive en el sidebar —siguen siendo responsabilidad del menú de usuario—, y el
sidebar MUST NOT renderizar un riel de módulos (`AppNav`) en ninguna ruta.

(Previously, `consulta-multi-area-coleccion`: el subtítulo era `Todas` para General o el
`area_name` de la fila —una sola área—, y no se normaba el reinicio de la selección por
`+ Nueva consulta`. Antes, `chat-shell-unificado`: el requirement regía sólo "en rutas fuera de
`/chat`"; bajo `/chat` regía `sidebar-agente-de-soporte-variant-renders-conversation-list`, con un
icon rail de módulos y una etiqueta "AGENTE DE SOPORTE". Antes de eso, `+ Nueva consulta` se pintaba
"en color accent" (`text-accent`), el subtítulo de una fila General era `General`, y la variante
`tipo=inicio` renderizaba EXCLUSIVAMENTE la lista de módulos acotada por rol.)

#### Scenario: fuera de /chat, el sidebar muestra Nueva consulta, Proyectos, y las dos secciones

- **GIVEN** una ruta activa fuera de `/chat`
- **WHEN** `AppSidebarClient` renderiza
- **THEN** muestra `+ Nueva consulta` enlazando a `/chat?new=1`, un link `Proyectos`, una sección
  `PROYECTOS` y una sección `CONSULTAS`
- _Verificación vitest:_ `test_sidebar_consultas_renders_the_redesigned_inicio_variant`

#### Scenario: bajo /chat el sidebar es el mismo, sin riel ni "AGENTE DE SOPORTE"

- **GIVEN** la ruta activa es `/chat` o `/chat/c-1`
- **WHEN** `AppSidebarClient` renderiza
- **THEN** muestra el wordmark, `+ Nueva consulta` (`/chat?new=1`, `text-foreground`, sin
  `text-accent`), `Proyectos`, `PROYECTOS`, `CONSULTAS` y las filas del historial
- **AND** no hay etiqueta "AGENTE DE SOPORTE", ni enlaces de módulo "Agente de Soporte"/"Asistente
  de Proyecto", ni separador vertical, ni destinos de backoffice
- _Verificación vitest:_ `test_sidebar_renders_the_same_inicio_shell_under_chat_routes`
  (`it.each` sobre las dos rutas, `AppSidebarClient.test.tsx`; rojo medido contra la variante
  anterior: `Unable to find … link … /^Proyectos$/i`)

#### Scenario: la fila de una conversación conserva su menú bajo /chat

- **GIVEN** la ruta `/chat/c-1` y una conversación en el historial
- **WHEN** el sidebar renderiza
- **THEN** su fila expone el disparador `Más opciones para "{título}"`
- _Verificación vitest:_ `test_sidebar_inicio_conversation_row_under_chat_keeps_its_kebab_menu`
  (nació verde: las dos variantes usaban la misma fila; es red de regresión)

#### Scenario: Nueva consulta y Proyectos usan On Surface, no accent

- **GIVEN** el sidebar renderizado
- **WHEN** se inspeccionan las clases de `+ Nueva consulta` y de `Proyectos`
- **THEN** ambos llevan `text-foreground` y ninguno lleva `text-accent`
- _Verificación vitest:_ `test_sidebar_primary_items_use_on_surface_not_accent`

#### Scenario: la sección PROYECTOS lista exactamente los proyectos fijados

- **GIVEN** dos proyectos fijados y un tercero sin fijar
- **WHEN** el sidebar renderiza
- **THEN** la sección `PROYECTOS` lista exactamente los dos fijados, y el tercero no aparece
- _Verificación vitest:_ comparte propiedad con `sidebar lists only pinned projects`
  (`personal-projects`)

#### Scenario: cada fila de CONSULTAS lleva el subtítulo de alcance

- **GIVEN** un historial con una conversación de `Tecnología`, una de `Customer Success · Confidencial`,
  una con tres entradas cuya primera es `Tecnología`, y una de modo General
- **WHEN** el sidebar renderiza
- **THEN** los subtítulos son `Tecnología`, `Customer Success · Confidencial`, `Tecnología + 2` y `Todas`
- _Verificación vitest:_ `test_sidebar_inicio_conversation_rows_show_area_subtitle` — test EXISTENTE,
  **fixture ampliado** a las cuatro formas

#### Scenario: una conversación bloqueada sigue en CONSULTAS con la marca

- **GIVEN** un historial con una conversación `access_state: "blocked"` titulada `Contrato Arcor 2025`
- **WHEN** el sidebar renderiza
- **THEN** su fila muestra `Contrato Arcor 2025 (Conversación no disponible)` y expone su menú de acciones
- _Verificación vitest:_ `test_sidebar_lists_a_blocked_conversation_with_the_unavailable_marker`
  (`AppSidebarClient.test.tsx`) — **a crear**

#### Scenario: Nueva consulta reinicia la selección aunque la URL no cambie

- **GIVEN** la ruta `/chat?new=1` con dos áreas sumadas en el selector y ninguna pregunta enviada
- **WHEN** se activa `+ Nueva consulta`
- **THEN** el selector del chat muestra `Todas`
- _Verificación vitest:_ comparte propiedad con
  `test_new_query_on_the_same_url_resets_the_selection_to_todas` (`chat-query`)

#### Scenario: sigue sin haber ningún destino de backoffice

- **GIVEN** el sidebar renderizado
- **WHEN** se inspeccionan sus links
- **THEN** cero enlazan a gestión de fuentes, usuarios o roles y permisos
- _Verificación vitest:_ `test_sidebar_inicio_shows_no_backoffice_destinations`

#### Scenario: la lista es el historial por persona, no la del proyecto activo

- **GIVEN** un historial que contiene conversaciones de dos áreas distintas y una de modo General
- **WHEN** el sidebar renderiza con una colección activa cualquiera
- **THEN** las tres filas están presentes, y ninguna request del sidebar lleva un segmento
  `/collections/`
- _Verificación vitest:_ `test_sidebar_renders_the_person_scoped_history_not_the_active_project_list`

#### Scenario: cambiar de colección activa no cambia el historial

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

#### Scenario: la fila de la conversación activa renderiza como seleccionada

- **GIVEN** la ruta es `/chat/c-2` y la lista contiene `c-1` y `c-2`
- **WHEN** el sidebar renderiza
- **THEN** la fila de `c-2` lleva `aria-current="page"` y el par seleccionado, y la de `c-1` no
- _Verificación vitest:_ `test_conversation_list_item_selected_state_matches_active_conversation_id`
  (`ConversationListItem.test.tsx`) y, a nivel de `AppSidebarClient`, el test
  `highlights the conversation row matching the routes conversation id segment` (`AppSidebarClient.test.tsx`)

#### Scenario: una lista vacía, resuelta renderiza el empty state

- **GIVEN** `useConversations()` resolvió con cero conversaciones y la sesión está resuelta
- **WHEN** el sidebar renderiza
- **THEN** el empty state se muestra, sin error toast
- _Verificación vitest:_ `test_sidebar_renders_empty_state_when_list_resolved_and_empty` y su
  par sin colección activa `test_sidebar_renders_the_empty_state_with_a_resolved_session_and_no_active_project`

#### Scenario: una lista cargando nunca renderiza el empty state

- **GIVEN** `useConversations()` aún está cargando (`isLoading: true`)
- **WHEN** el sidebar renderiza
- **THEN** el empty state no renderiza
- _Verificación vitest:_ `test_sidebar_does_not_render_empty_state_while_loading`

#### Scenario: una sesión sin resolver es distinta de una lista vacía

- **GIVEN** la sesión aún no está resuelta
- **WHEN** el sidebar renderiza
- **THEN** ni la lista ni el empty state de "cero conversaciones" renderizan
- _Verificación vitest:_ `test_sidebar_distinguishes_an_unresolved_session_from_an_empty_conversation_list`
  (`AppSidebarClient.test.tsx`)
