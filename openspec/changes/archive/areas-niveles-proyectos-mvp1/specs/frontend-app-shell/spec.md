# Delta: frontend-app-shell

> **Cambio:** `areas-niveles-proyectos-mvp1`, **PR3c**, mitad frontend. **Ampliado en la pasada de
> PR6 (Bloque C).**
>
> Acompaña al delta de `chat-query`. El sidebar es el **único** consumidor de `useConversations`, y
> su requirement lo llama normativamente como `useConversations(activeProjectId)`. Sin este delta,
> cambiar la firma del hook dejaría el MUST colgado — sería la duodécima instancia de esa clase en
> este repo.
>
> **Bloque C agrega una segunda cosa, independiente de lo anterior.** El Home (`1868:2726`) y el
> sidebar (`1080:21062`) fueron **rediseñados** en el Figma V2, y lo que este mismo cambio migró en
> `openspec/specs/frontend-app-shell/spec.md` (la variante `tipo=inicio` del sidebar) y en
> `openspec/specs/frontend-home/spec.md` (las cards de módulo) quedó **obsoleto por diseño**, y
> además **una de esas dos specs cita el vocabulario del enum `Role`** que este mismo cambio retira
> (`module-visibility-role-scoped` en `frontend-home`, ver ese delta) — una octava instancia de
> MUST colgado, encontrada al re-grepear mientras se escribía este bloque.
>
> **Secciones NO normativas:** `Alcance`.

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

**Bloque C agrega dos requirements más, tocados por el rediseño de Home/sidebar del Figma V2:**
`sidebar-consultas-shell` (la variante `tipo=inicio` deja de ser una lista de módulos) y
`user-menu-navigation-surface` (agrega las dos entradas que la nota de `Bloque` #5 dejó pendientes
desde `figma-conversation-chrome`, y que este cambio es el que finalmente las habilita: los
endpoints de `Áreas` y `Roles y permisos` ya existen en `api-endpoints` de este mismo cambio).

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
- _Verificacion vitest:_ `test_sidebar_distinguishes_an_unresolved_session_from_an_empty_conversation_list`
  (`apps/frontend/tests/unit/components/AppSidebarClient.test.tsx:271`) - cita reapuntada:
  el test existe con ese nombre, no con el que este delta escribio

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
- _Verificacion vitest:_ `test_navbar_rename_commits_with_no_active_project`

---

### Requirement: sidebar-consultas-shell (modificado por Bloque C de `areas-niveles-proyectos-mvp1`)

> **Reemplaza la variante `tipo=inicio` de `openspec/specs/frontend-app-shell/spec.md`.** La base
> renderiza EXCLUSIVAMENTE la lista de módulos acotada por rol (`visibleModules`) en rutas fuera de
> `/chat`. El Figma V2 (`1080:21062`) rediseñó esa variante por completo: ya no es una lista de
> módulos, es `+ Nueva consulta`, un link `Proyectos`, una sección `PROYECTOS` y una sección
> `CONSULTAS` con subtítulo de área por ítem.

En rutas fuera de `/chat`, `AppSidebarClient` MUST renderizar: un control `+ Nueva consulta` en
color accent enlazando a `/chat?new=1` (mismo tratamiento que la variante `tipo=Agente de Soporte`,
`sidebar-agente-de-soporte-variant-renders-conversation-list`); un link `Proyectos` hacia el módulo
de Proyectos; una sección `PROYECTOS` que MUST ser el listado de proyectos **fijados** del usuario
— es el mismo listado que `fijar-proyecto-es-personal-y-observable` (`personal-projects`) ya fija,
consumido acá; y una sección `CONSULTAS` que MUST ser el historial por persona (idéntico origen y
alcance a `sidebar-agente-de-soporte-variant-renders-conversation-list`: sin filtrar por proyecto
activo), donde **cada fila MUST mostrar el subtítulo de área** de esa conversación —`General` o el
`area_name` de la fila, gobernado por
`sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve` (`chat-query`)—.

**Sin filtro de rol.** El invariante que sobrevive de la base no es "lista de módulos por rol": es
que ningún destino de backoffice (gestión de fuentes, usuarios, roles y permisos) vive en el
sidebar — siguen siendo responsabilidad del menú de usuario.
(Previously: la variante `tipo=inicio` renderizaba EXCLUSIVAMENTE la lista de módulos acotada por
rol, reutilizando `DocumentsSidebar` como plantilla estructural; los escenarios verificaban que un
rol reconocido ve sus módulos y que un rol no reconocido no ve ninguno.)

#### Scenario: fuera de /chat, el sidebar muestra Nueva consulta, Proyectos, y las dos secciones

- GIVEN una ruta activa fuera de `/chat`
- WHEN `AppSidebarClient` renderiza
- THEN muestra `+ Nueva consulta` enlazando a `/chat?new=1`, un link `Proyectos`, una sección
  `PROYECTOS` y una sección `CONSULTAS`
- _Verificacion vitest:_ `test_sidebar_consultas_renders_the_redesigned_inicio_variant` —
  reemplaza a `test_sidebar_consultas_renders_inicio_variant`

#### Scenario: la sección PROYECTOS lista exactamente los proyectos fijados

- GIVEN dos proyectos fijados y un tercero sin fijar
- WHEN el sidebar renderiza fuera de `/chat`
- THEN la sección `PROYECTOS` lista exactamente los dos fijados, y el tercero no aparece
- _Verificacion vitest:_ comparte propiedad con `sidebar lists only pinned projects`
  (`personal-projects`)

#### Scenario: cada fila de CONSULTAS lleva el subtítulo de área

- GIVEN un historial con una conversación de `Tecnología` y una de modo General
- WHEN el sidebar renderiza fuera de `/chat`
- THEN la fila de `Tecnología` lleva el subtítulo `Tecnología` y la de General lleva `General`
- _Verificacion vitest:_ `test_sidebar_inicio_conversation_rows_show_area_subtitle` — **a crear**

#### Scenario: sigue sin haber ningún destino de backoffice en esta variante

- GIVEN la variante `tipo=inicio` renderizada
- WHEN se inspeccionan sus links
- THEN cero enlazan a gestión de fuentes, usuarios o roles y permisos
- _Verificacion vitest:_ `test_sidebar_inicio_shows_no_backoffice_destinations` — reemplaza a `test_sidebar_module_links_render_for_recognized_role` y
  `test_sidebar_module_links_fail_closed_for_unrecognized_role` (esos dos verificaban un eje —el
  rol— que esta variante ya no tiene)

---

### Requirement: user-menu-navigation-surface (ampliado por Bloque C de `areas-niveles-proyectos-mvp1`)

> **Cumple la deuda que `figma-conversation-chrome` dejó pendiente a propósito** (base:
> *"'Usuarios' y 'Roles y permisos' aparecen en el frame de Figma del menú, pero sus rutas llegan
> con el lote #5"*). Este cambio agrega los endpoints y las pantallas de Áreas y de Roles y
> permisos, así que las rutas ya existen.

El menú de usuario MUST agregar dos entradas más, con los mismos iconos ya verificados
(`lucide-react`): "Áreas" → `/areas`, y "Roles y permisos" → `/roles-permissions`. Las dos MUST
gatearse por el permiso de administración que sus pantallas exigen —"Áreas" requiere alguno de
`crear_editar_eliminar_areas`/`crear_editar_subareas`/`vincular_carpetas_drive`; "Roles y permisos"
requiere `configurar_roles_y_permisos`—, consistente con que el menú YA deja de mostrar
"Gestión de fuentes" sin importar el rol (base, decisión de producto temporal) — esa laxitud
NUNCA se extendió a estas dos, que son destinos de administración de organización, no de módulo.
Un usuario sin ninguno de los permisos relevantes MUST NOT ver la entrada correspondiente.

> **Ruta corregida el 2026-09-06.** Este requirement decia `/roles-y-permisos`, que **no existe**:
> la ruta real es `/roles-permissions` (`apps/frontend/app/(app)/roles-permissions/`, commit
> `9f899ae`). Lo detecto el agente de `PR6-C` al implementar el menu, y lo reporto en vez de
> ajustar el codigo al spec — que habria dejado una entrada de menu apuntando al vacio. Una ruta
> colgada en un requirement es la misma clase de defecto que un test colgado, y este spec la
> introdujo en la misma fase que existe para prevenirla.
(Previously: "Usuarios" y "Roles y permisos" aparecían en el Figma pero MUST NOT existir todavía en
el menú — diferido explícitamente al lote #5.)

#### Scenario: un administrador con el permiso ve las dos entradas nuevas

- GIVEN un administrador con `crear_editar_eliminar_areas` y `configurar_roles_y_permisos`
- WHEN abre el menú de usuario
- THEN existen los `menuitem` "Áreas" (`href="/areas"`) y "Roles y permisos"
  (`href="/roles-permissions"`)
- _Verificacion vitest:_ `test_user_menu_renders_areas_and_roles_links_for_a_permitted_admin`

#### Scenario: un Miembro de área sin ninguno de los dos permisos no ve ninguna de las dos entradas

- GIVEN un sujeto Área+Nivel sin permisos de administración
- WHEN abre el menú de usuario
- THEN ninguno de los dos `menuitem` existe
- _Verificacion vitest:_ `test_user_menu_hides_areas_and_roles_links_without_the_permission`

#### Scenario: el menú mantiene una ruta viva a gestión de fuentes (invariante relocalizada)

> **Restaurado del requirement base** (`openspec/specs/frontend-app-shell/spec.md:216`). Este bloque
> `MODIFIED` reemplaza el requirement entero, asi que omitirlo borraba la invariante 4R C2 sin que
> nada lo dijera. Su verificador esta vivo en
> `apps/frontend/tests/unit/components/UserMenuClient.test.tsx:262`.

- GIVEN un usuario autenticado, cualquier rol
- WHEN abre el menú de usuario
- THEN existe un `menuitem` "Gestión de fuentes" con `href="/sources"`
- _Verificacion vitest:_ `test_user_menu_renders_gestion_de_fuentes_link: the shell always keeps a live route to /sources — relocated from AppSidebarClient` (`UserMenuClient.test.tsx`)

#### Scenario: cerrar sesión es neutral, no destructivo

> **Restaurado del requirement base** (`openspec/specs/frontend-app-shell/spec.md:230`), por la misma
> razon. Verificador vivo en `apps/frontend/tests/unit/components/UserMenuClient.test.tsx:240`.

- GIVEN el menú de usuario abierto
- WHEN se inspecciona el botón "Cerrar sesión"
- THEN su clase no contiene `text-destructive` y lleva un icono de salida al final
- _Verificacion vitest:_ `test_cerrar_sesion_is_neutral_not_destructive (D4): logging out is not a destructive action — neutral colour, trailing exit icon` (`UserMenuClient.test.tsx`)

> **Scenario RETIRADO a proposito, no perdido:** `el menu no enlaza todavia a rutas que no existen`
> (base `openspec/specs/frontend-app-shell/spec.md:223`) queda **superado** por los dos scenarios
> nuevos de este bloque. Afirmaba que "Usuarios" y "Roles y permisos" MUST NOT existir todavia porque
> sus rutas llegaban con el lote #5; este cambio crea esas rutas y exige las entradas gateadas por
> permiso, asi que el scenario viejo es directamente falso ahora. Su verificador
> `test_user_menu_does_not_render_usuarios_or_roles_entries_yet` ya no existe en
> `UserMenuClient.test.tsx`, y lo reemplazan
> `test_user_menu_renders_areas_and_roles_links_for_a_permitted_admin` (`:317`) y
> `test_user_menu_hides_areas_and_roles_links_without_the_permission` (`:368`). Se deja escrito para
> que la proxima lectura no lo cuente como una perdida silenciosa.

