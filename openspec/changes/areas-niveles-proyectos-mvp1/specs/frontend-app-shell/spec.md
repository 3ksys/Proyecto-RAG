# Delta: frontend-app-shell

> **Cambio:** `areas-niveles-proyectos-mvp1`, **PR3c**, mitad frontend.
>
> Acompaña al delta de `chat-query`. El sidebar es el **único** consumidor de `useConversations`, y
> su requirement lo llama normativamente como `useConversations(activeProjectId)`. Sin este delta,
> cambiar la firma del hook dejaría el MUST colgado — sería la duodécima instancia de esa clase en
> este repo.
>
> **Sección NO normativa:** `Alcance`.

## Alcance (NO normativo)

**Actualizado por el Addendum 3 de `conversation-endpoints`: este delta toca DOS requirements.** El
segundo, `navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape`, cita normativamente
`PATCH /projects/{pid}/conversations/{cid}` — una ruta que A3 retira. Entra porque la unidad es el
requirement, y porque el barrido de `openspec/specs/**` lo encontró como la única cita viva de ruta
anidada de conversación fuera de `chat-query` y `conversation-endpoints` (el inventario completo, por
requirement, está en el delta de `chat-query`). Dejarlo sería otra instancia de MUST colgado.

El primero se toca sólo en lo que respecta al origen de la lista y al tercer
estado previo. La variante de sidebar, el layout, el truncado, el estado selected y los tokens de
contraste quedan **exactamente** como están: este delta no introduce ningún token nuevo ni ningún
caso de contraste nuevo. La etiqueta de área por fila que Figma pide está gobernada por
`sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve` (`chat-query`), que fija su regla de
render ahora que la proyección del listado transporta el eje de scope.

---

## MODIFIED Requirements

### Requirement: sidebar-agente-de-soporte-variant-renders-conversation-list (agregado por `figma-conversation-chrome`)

Cuando la ruta activa está bajo `/chat`, `AppSidebarClient` MUST renderizar la variante
`tipo=Agente de Soporte` del sidebar (Figma `1873:18636`/`1080:21062`, layout width 309,
`AppSidebar.tsx:34`'s existing `w-[309px]`): un icon rail, un separador vertical, y un panel. El
panel MUST mostrar una etiqueta de sección "AGENTE DE SOPORTE" (uppercase, letter-tracking,
muted — mismo tratamiento que el header existente "TUS MÓDULOS", `AppSidebar.tsx:43-45`), seguido
por un control `+ Nueva consulta` en color accent con icono leading plus, enlazando a
`/chat?new=1`, seguido por **el historial por persona** originado de `useConversations()`
(`chat-query`), llamado **sin argumentos**.

La lista MUST ser el historial general del usuario: MUST contener sus conversaciones de cualquier
área y las del modo General, y MUST NOT estar filtrada por el proyecto activo. Es el lugar al que
UC-P3 y UC-P4 dicen que una conversación **vuelve** cuando sale de un proyecto
(`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:106-107`, `:131-132`).
(Previously: la lista se originaba de `useConversations(activeProjectId)` y estaba particionada por
el proyecto activo, y el tercer estado previo era `activeProjectId` sin resolver.)

Cada fila de conversación (`ConversationListItem.tsx`, nueva molecule) MUST renderizar el título
de la conversación truncado a exactamente una línea con ellipsis. La fila cuyo id matching el
`conversationId` de la ruta actual MUST renderizar como selected, usando el par active existente
de `AppNav` `bg-accent/20 text-foreground` sobre `bg-card` — el mismo composite ya pinned por el
live contrast test (`frontend-design-system:116-120`); este requirement introduce ningún token
nuevo y ningún nuevo caso de contraste.

El panel MUST renderizar su empty state (reutilizando el muted section-label treatment y
`EmptyQueryState`'s copy register) solo una vez que la lista ha resuelto AND está vacía. MUST NOT
renderizar el empty state mientras la lista esté loading, y MUST NOT renderizarla antes de que **la
sesión** esté resuelta — una sesión sin resolver es un tercer, distinto state de una lista
resolved-and-empty.

#### Scenario: la variante Agente de Soporte renderiza en una ruta /chat

- GIVEN la ruta activa es `/chat`
- WHEN `AppSidebarClient` renderiza
- THEN muestra el icon rail, el separator, la etiqueta "AGENTE DE SOPORTE", y el control
  `+ Nueva consulta` enlazando a `/chat?new=1`
- _Verificacion vitest:_ `test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route`

#### Scenario: la lista es el historial por persona, no la del proyecto activo

- GIVEN un historial que contiene conversaciones de dos áreas distintas y una de modo General
- WHEN el sidebar renderiza con un proyecto activo cualquiera
- THEN las tres filas están presentes, y ninguna request del sidebar lleva un segmento `/projects/`
- _Verificacion vitest:_ `test_sidebar_renders_the_person_scoped_history_not_the_active_project_list`

#### Scenario: cambiar de proyecto activo no cambia el historial

Control negativo del anterior: sin él, una implementación que siga pasando el proyecto pasa el
escenario de arriba si el mock devuelve todo igual.

- GIVEN el sidebar montado y el historial resuelto
- WHEN el proyecto activo cambia
- THEN la lista mostrada es la misma y no se dispara un refetch keyeado por el proyecto nuevo
- _Verificacion vitest:_ `test_sidebar_history_is_unaffected_by_an_active_project_change`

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

- GIVEN `useConversations()` ha resuelto con cero conversaciones
- WHEN el sidebar renderiza
- THEN el empty state muestra, sin error toast
- _Verificacion vitest:_ `test_sidebar_renders_empty_state_when_list_resolved_and_empty`

#### Scenario: una lista loading nunca renderiza el empty state

- GIVEN `useConversations()` aún está loading (`isLoading: true`)
- WHEN el sidebar renderiza
- THEN el empty state no renderiza
- _Verificacion vitest:_ `test_sidebar_does_not_render_empty_state_while_loading`

#### Scenario: una sesión unresolved es distinta de una lista vacía

Reencuadre de `test_sidebar_distinguishes_unresolved_project_from_empty_conversation_list`. La
propiedad —**que existe un tercer estado previo que no se debe pintar como resolved-and-empty**— se
conserva; lo que cambia es cuál es ese estado, porque el proyecto activo dejó de gobernar la lista.
Reencuadrado, no borrado.

- GIVEN la sesión aún no está resuelta (sin token en `authStore`)
- WHEN el sidebar renderiza
- THEN ni la lista de conversaciones ni el empty state de "cero conversaciones" renderiza como si la
  lista estuviera resolved-and-empty
- _Verificacion vitest:_ `test_sidebar_distinguishes_unresolved_session_from_empty_conversation_list`

---

### Requirement: navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape (agregado por `figma-conversation-chrome`)

La variante `tipo=editar nombre` del navbar (Figma `1875:20292`, 1572×54: un bordered input con
text cursor, sin confirm/cancel buttons) MUST ser built en la shared `components/ui/text-field.tsx`
primitive. Presionando `Enter` o blur del input MUST commit la edit vía `useRenameConversation`
(`PATCH /conversations/{cid}`, `chat-query`). Presionando `Escape` MUST cancelar
la edit y revert a `tipo=solo nombre` con el pre-edit title, sin mandar una request. Submitting
un empty o whitespace-only title MUST cancelar la edit el same way Escape lo hace — MUST NOT ser
mandado al servidor (el endpoint responde 422 para ello, `schemas/conversations.py:153-158`, y un
422 el usuario no puede interpretar es peor que un silent no-op). El input MUST cap a 80
caracteres, mirroring `CONVERSATION_TITLE_MAX_LEN` (`conversation_title.py:41`), así un pasted
long title nunca puede producir una request el endpoint itself rechazaría.

**El navbar MUST NOT necesitar ningún proyecto activo para renombrar.** `useRenameConversation()` ya
no recibe un `projectId` (`chat-query §use-rename-conversation-hook-commits-title-patch`), y el
navbar MUST NOT reintroducirlo por su cuenta: para el titular cuyo conjunto autorizado es vacío
(`conversation-endpoints` A3.2) no existe ningún valor que pasar, y exigirlo dejaría el renombrado de
lo propio detrás de un proyecto que ese usuario no tiene.
(Previously: la cita normativa de la ruta era `PATCH /projects/{pid}/conversations/{cid}`, que A3
retira.)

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
- _Verificacion vitest:_ `test_navbar_rename_enter_commits_new_title` — test EXISTENTE, sin cambios

#### Scenario: blur commitea el rename

- GIVEN el navbar en `tipo=editar nombre` con texto editado
- WHEN el input pierde focus sin presionar `Enter` o `Escape`
- THEN `useRenameConversation` es llamado con el edited title
- _Verificacion vitest:_ `test_navbar_rename_blur_commits_edited_title` — test EXISTENTE, sin cambios

#### Scenario: Escape cancelea sin mandar una request

- GIVEN el navbar en `tipo=editar nombre` con texto editado
- WHEN el usuario presiona `Escape`
- THEN `useRenameConversation` nunca es llamado, y el navbar reverts a `tipo=solo nombre` con el
  título original
- _Verificacion vitest:_ `test_navbar_rename_escape_cancels_without_request` — test EXISTENTE, sin
  cambios

#### Scenario: un empty title cancelea en vez de ser mandado

- GIVEN el navbar en `tipo=editar nombre` con el input cleared a solo whitespace
- WHEN el usuario presiona `Enter` o blur del input
- THEN `useRenameConversation` nunca es llamado, y el navbar reverts a `tipo=solo nombre` con el
  título original
- _Verificacion vitest:_ `test_navbar_rename_empty_title_cancels_instead_of_erroring` — test
  EXISTENTE, sin cambios

#### Scenario: el input capea a 80 caracteres

- GIVEN el navbar en `tipo=editar nombre`
- WHEN el usuario pasta una string más larga que 80 caracteres
- THEN el input's value capea a 80 caracteres
- _Verificacion vitest:_ `test_navbar_rename_input_caps_at_eighty_characters` — test EXISTENTE, sin
  cambios

#### Scenario: un committed rename mueve la conversación's row al top del sidebar list

- GIVEN una conversación ranked tercera en el sidebar list antes de renaming
- WHEN el usuario lo renombra y el rename commitea successfully
- THEN, una vez la invalidated list query refetch, esa conversación's row es ahora primero, y el
  UI no intenta preservar su prior position
- _Verificacion vitest:_ `test_committed_rename_reorders_conversation_to_top_of_sidebar_list` — test
  EXISTENTE, sin cambios

#### Scenario: el rename funciona sin ningún proyecto activo (A3)

Sin este escenario el desanidado del navbar no tiene matador: con un proyecto activo disponible, una
implementación que lo siga leyendo pasa los seis escenarios de arriba.

- GIVEN un usuario cuyo catálogo de proyectos está vacío, con el navbar en `tipo=editar nombre` sobre
  una conversación propia
- WHEN el usuario presiona `Enter` con un título válido
- THEN `useRenameConversation` es llamado y el navbar retorna a `tipo=solo nombre` con el nuevo título
- _Verificacion vitest:_ `test_navbar_rename_commits_with_no_active_project` — **a crear**
