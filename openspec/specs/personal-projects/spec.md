# Spec: personal-projects

> **Capability nueva.** Spec completo, no delta. Trazabilidad: §2 (definición y reglas), UC-P1 a
> UC-P4, §6.5.3 (pin observado en el Figma), §6.5.6 resolución 4 (el pin entra en el MVP1) y §7.4
> (las reglas del pin no existen).
> **Nota de schema:** hoy `conversations.project_id` es `NOT NULL` con FK compuesta
> (`20260820_0001:126,132`) y el índice de actividad lo lleva adentro
> (`ON conversations (org_id, owner_sub, project_id, updated_at DESC)`, `:179`). Tras el rename esa
> columna es `collection_id`; el agrupador personal es un eje **nuevo y opcional**.
>
> **Producido al archivar `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07).
> Copia literal del delta de origen `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/personal-projects/spec.md`:
> no se reescribio, reordeno ni tradujo nada. Evidencia completa, alcance del review y trabajo
> abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `sesion-multipestana-y-proyectos-admin`** (carril Grande, archivado el 2026-10-05). **Modifico 1**: `crear-proyecto-nace-personal-y-esta-gateado-por-permiso`.
> Delta de origen: `openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/personal-projects/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/sesion-multipestana-y-proyectos-admin/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

## Purpose

El Proyecto del MVP1 es un agrupador **estrictamente personal** de conversaciones, análogo a
"Proyectos" en Claude. No representa un cliente ni una entidad de negocio, no se comparte, y su
eliminación no borra contenido.

## Requirements

### Requirement: el-proyecto-es-estrictamente-personal-y-no-compartible

Un proyecto MUST ser visible, editable y gestionable **solo** por el usuario que lo creó. MUST NOT
existir ningún camino —API, UI ni criterio de área o nivel— para compartirlo. El agrupamiento MUST
ser **opcional**: una conversación MUST poder existir sin pertenecer a ningún proyecto. Un
proyecto MUST poder agrupar conversaciones de **distintas áreas**, incluidas conversaciones en
modo General.

#### Scenario: otro usuario no ve el proyecto ni por API directa

- **GIVEN** un proyecto de la usuaria A
- **AND** un usuario B de la misma área y el mismo Nivel
- **WHEN** B pide ese proyecto por su identificador vía API directa
- **THEN** la respuesta es 403 o 404, nunca el contenido del proyecto
- _Verificación pytest:_ `test_project_is_not_readable_by_another_user_same_area_and_level` — **contradicción con el brief**: no era "a crear". Test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), verificado por su docstring propio ("Spec §Scenario: ...") y ejecución

#### Scenario: no existe endpoint ni campo de compartición de proyectos

- **GIVEN** el esquema OpenAPI generado
- **WHEN** se buscan operaciones o campos de compartición sobre el recurso de proyectos
- **THEN** no existe ninguna
- _Verificación pytest:_ `test_openapi_has_no_project_sharing_surface` — **contradicción con el brief**: test EXISTENTE (`tests/unit/test_personal_projects_endpoint.py`), verificado por su docstring propio y ejecución

#### Scenario: un proyecto agrupa conversaciones de áreas distintas y de General

- **GIVEN** un proyecto de la usuaria A
- **AND** una conversación de `Tecnología`, una de `Marketing` y una en General, todas de A
- **WHEN** A las asocia al proyecto
- **THEN** las tres quedan agrupadas
- _Verificación pytest:_ `test_project_groups_conversations_across_areas_and_general` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), verificado por su docstring propio y ejecución

---

### Requirement: quitar-o-eliminar-no-destruye-conversaciones

Quitar una conversación de un proyecto (UC-P3) MUST deshacer solo el agrupamiento: la conversación
MUST persistir intacta en el historial general del usuario. Eliminar un proyecto (UC-P4) MUST
eliminar solo el agrupamiento: **todas** sus conversaciones MUST volver al historial general,
intactas. Las dos acciones MUST pedir confirmación explícita en la UI.

#### Scenario: quitar una conversación la deja en el historial general

- **GIVEN** un proyecto con 3 conversaciones
- **WHEN** la dueña quita una
- **THEN** el proyecto queda con 2
- **AND** la quitada sigue existiendo y aparece en el historial general
- _Verificación pytest:_ `test_removing_conversation_from_project_keeps_it_in_history` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), verificado por su docstring propio y ejecución

#### Scenario: eliminar el proyecto no borra ninguna conversación

- **GIVEN** un proyecto con 3 conversaciones
- **WHEN** la dueña elimina el proyecto
- **THEN** el proyecto no existe
- **AND** las 3 conversaciones siguen existiendo, sin proyecto asociado
- _Verificación pytest:_ `test_deleting_project_preserves_its_conversations` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_migration.py`), verificado por su docstring propio y ejecución

#### Scenario: la eliminación pide confirmación explicando el alcance

- **GIVEN** la card de un proyecto
- **WHEN** se dispara la acción de eliminar
- **THEN** aparece un modal que aclara que solo se elimina el agrupamiento
- **AND** sin confirmar, no se emite ninguna petición de borrado
- _Verificación vitest:_ `delete project asks for confirmation before issuing the request` — **contradicción con el brief**: test EXISTENTE (`tests/unit/app/projects-page.test.tsx`), ya citado por su propio comentario de puente

---

### Requirement: el-par-que-uc-p3-necesita-viaja-en-la-respuesta

UC-P3 exige ofrecer "quitar del proyecto" sobre una conversación, y esa acción necesita **dos**
identificadores: el de la conversación y el del proyecto que la agrupa. Los dos MUST ser derivables
de datos que la API ya devolvió, sin fabricarlos ni adivinarlos. Concretamente:

1. **Desde el historial general.** Cada elemento del listado de conversaciones MUST transportar el
   proyecto que lo agrupa, o la ausencia de agrupamiento
   (`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
   La UI MUST ofrecer "quitar" **sólo** sobre una conversación agrupada, y MUST NOT ofrecerla sobre
   una que no lo está.
2. **Desde el detalle de un proyecto.** El conjunto de conversaciones de un proyecto MUST ser
   obtenible en **una** petición acotada por ese proyecto, y MUST NOT depender de pedir el historial
   completo y filtrarlo en el cliente. El listado tiene un máximo duro de página y no tiene
   paginación por cursor, así que un filtrado en cliente omitiría conversaciones **en silencio** —y
   una pantalla que omite sin decirlo es peor que una ausente.

La UI MUST NOT derivar el proyecto de una conversación del "proyecto activo" del cliente. Es el
mismo defecto de fila mentirosa que la etiqueta de área también rechaza
(`chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`): un valor de contexto
del cliente presentado como si fuera un dato de la fila.

**El nombre del proyecto SÍ se resuelve en el cliente, y no es una excepción a lo anterior.** Lo que
se prohíbe es tomar el *proyecto activo* como si fuera el de la fila; resolver el **nombre** del
`project_id` que la fila trae contra el catálogo de proyectos personales es otra cosa. Ese catálogo
es completo **por construcción** —los proyectos personales son del propio solicitante— así que no
puede quedar corto ni exige un permiso que un Miembro no tenga. Es la asimetría con `area_name`, que
viaja resuelto desde el servidor porque su catálogo (`GET /areas`) es de Admin.

**Un MUST sin este requirement es un MUST inconstruible.** Antes de este cambio la proyección del
listado tenía exactamente cuatro campos y el único filtro era por colección —otro eje—, de modo que
`quitar-o-eliminar-no-destruye-conversaciones` exigía una acción que ninguna pantalla podía ofrecer.

#### Scenario: una conversación agrupada ofrece quitar y una no agrupada no

- **GIVEN** un historial con una conversación agrupada en un proyecto propio y otra sin agrupar
- **WHEN** se abren las acciones de cada fila
- **THEN** la agrupada ofrece "quitar del proyecto" y la no agrupada no la ofrece
- **AND** la acción de la agrupada se emite con el par (proyecto, conversación) leído de la fila, sin
  usar el proyecto activo del cliente
- _Verificación vitest:_ `remove from project is offered only for a grouped conversation` — **contradicción con el brief**: test EXISTENTE (`tests/unit/components/ConversationRowMenu.test.tsx`)

#### Scenario: el detalle del proyecto pide sus conversaciones acotadas, no el historial entero

Control del punto 2: sin él, una implementación que pida todo y filtre en cliente se ve idéntica en
pantalla mientras el usuario tenga pocas conversaciones, y empieza a omitir recién en producción.

- **GIVEN** la pantalla de detalle de un proyecto propio
- **WHEN** se monta y sus datos resuelven
- **THEN** la petición del listado va acotada a ese proyecto
- **AND** ninguna petición del listado se emite sin ese acotamiento
- _Verificación vitest:_ `project detail requests the project-scoped list, not the whole history` —
  **contradicción con el brief**: test EXISTENTE (`tests/unit/app/project-detail-page.test.tsx`)

#### Scenario: quitar desde el historial deja la fila sin proyecto en la misma pantalla

- **GIVEN** una conversación agrupada visible en el historial
- **WHEN** la dueña confirma "quitar del proyecto"
- **THEN** tras refrescarse el historial, esa fila sigue presente y ya no está agrupada
- **AND** deja de ofrecer la acción de quitar
- _Verificación vitest:_ `removing from a project leaves the row ungrouped in the history` — **contradicción con el brief**: test EXISTENTE (`tests/unit/components/sidebar-person-scoped-history.test.tsx`)

---

### Requirement: crear-proyecto-nace-personal-y-esta-gateado-por-permiso

Crear un proyecto MUST requerir únicamente un nombre y MUST NOT tener paso de configuración de
compartido (UC-P1). La acción MUST estar disponible, en UI **y** en API, **si y solo si** el sujeto
es Admin **o** el Nivel del usuario tiene `crear_proyectos` (ver `level-access-grants`). Un Miembro
sin la clave MUST recibir 403 sin que se cree nada, y MUST NOT ver el control.

**La excepción del Admin es local y no generaliza.** Es una de las excepciones enumeradas en
`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`, y este requirement es el que la
nombra. MUST expresarse como un predicado propio de esta
acción, en las dos capas, y MUST NOT expresarse como un permiso: `is_permission_granted` y
`canDo("crear_proyectos")` MUST seguir devolviendo `false` para el Admin, y la regla "el Admin no
tiene permisos de plataforma" no cambia. En el backend, la ruta de creación MUST autorizar el alcance
sin permiso nombrado y decidir con `profile.is_admin or is_permission_granted("crear_proyectos")`
antes de abrir la sesión de base, devolviendo el mismo 403 en Problem Details que antes. En el
frontend, la decisión MUST salir de `canCreatePersonalProject(claims) = canDo("crear_proyectos", claims) || isAdminSubject(claims)`,
en un archivo propio (no en `useCan.ts`). El selector de proyecto de una conversación MUST recibir
`canCreate` como prop **requerida**.

**El copy de estado vacío depende de `canCreate`.** Sin `canCreate` MUST NOT invitar a crear (la
pantalla de Proyectos no tiene botón para ese usuario):

| Lugar | Con `canCreate` (sin cambio) | Sin `canCreate` |
|---|---|---|
| Pantalla de Proyectos | "Todavía no tenés proyectos. Creá uno para agrupar tus conversaciones." | "Todavía no tenés proyectos." |
| Selector de proyecto de la conversación | "Todavía no tenés proyectos. Creá uno desde la pantalla de Proyectos para poder agrupar esta conversación." | "Todavía no tenés proyectos para agrupar esta conversación." |

Un proyecto creado por un Admin MUST quedar bajo la misma propiedad RLS (`org_id` + `owner_user_id`)
que el de cualquier usuario.
(Previously: la acción estaba gateada solo por `crear_proyectos`, que el Admin nunca tiene, así que
el Admin recibía 403; el copy de estado vacío invitaba a crear sin mirar el permiso.)

#### Scenario: crear un proyecto no ofrece opciones de compartido

- **GIVEN** un usuario con `crear_proyectos` habilitado
- **WHEN** abre el formulario de nuevo proyecto
- **THEN** el único campo requerido es el nombre
- **AND** no hay ningún control de compartición
- _Verificación vitest:_ `new project form has no sharing configuration` — test EXISTENTE (`tests/unit/app/projects-page.test.tsx`), sin cambios

#### Scenario: sin el permiso, la acción no está disponible ni por API

- **GIVEN** un Miembro con `crear_proyectos` en `false`
- **WHEN** se renderiza la pantalla de Proyectos y luego se llama al endpoint por API directa
- **THEN** el control "Nuevo proyecto" no está en el árbol renderizado
- **AND** el endpoint responde 403 sin crear nada
- _Verificación pytest:_ `test_create_project_forbidden_when_permission_is_off` — test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), sin cambios (compartido con `level-access-grants`)

#### Scenario: un Miembro con la clave crea un proyecto

- **GIVEN** un Miembro cuyo Nivel tiene `crear_proyectos`
- **WHEN** hace `POST` de creación con un nombre
- **THEN** 201 y el proyecto es suyo
- _Verificación pytest:_ `test_a_member_holding_crear_proyectos_can_create_one` — test EXISTENTE (`test_personal_projects_endpoints.py`), sin cambios

#### Scenario: un Admin sin ninguna clave de plataforma crea un proyecto

- **GIVEN** un sujeto `is_admin=True` sin claves de plataforma
- **WHEN** hace `POST` de creación con un nombre
- **THEN** 201, y el proyecto queda con `owner_user_id` igual al del Admin
- _Verificación pytest:_ `test_an_admin_subject_without_platform_keys_can_create_one` (`test_personal_projects_endpoints.py`)

#### Scenario: el predicado del frontend combina permiso y sujeto Admin con OR

- **GIVEN** claims de un Miembro con la clave, un Miembro sin ella, un Admin y `null`
- **WHEN** se evalúa `canCreatePersonalProject`
- **THEN** devuelve `true`, `false`, `true` y `false`
- **AND** `canDo("crear_proyectos")` sigue en `false` para el Admin
- _Verificación vitest:_ `test_can_create_personal_project_is_permission_or_admin` (`tests/unit/lib/auth/canCreatePersonalProject.test.ts`)

#### Scenario: el Admin ve "Nuevo proyecto" en la pantalla de Proyectos

- **GIVEN** un Admin autenticado
- **WHEN** se renderiza la pantalla de Proyectos
- **THEN** el control "Nuevo proyecto" está en el árbol renderizado
- _Verificación vitest:_ `renders 'Nuevo proyecto' for an admin subject` (`tests/unit/app/projects-page.test.tsx`)

#### Scenario: el estado vacío no invita a crear sin canCreate

- **GIVEN** un usuario sin proyectos, con y sin `canCreate`
- **WHEN** se renderizan la pantalla de Proyectos y el selector de proyecto de la conversación
- **THEN** cada lugar muestra exactamente el texto de la tabla para su caso
- _Verificación vitest:_ `empty state copy invites creating only with canCreate` (`tests/unit/app/projects-page.test.tsx`)
- _Verificación vitest:_ `picker empty state copy invites creating only with canCreate` (`tests/unit/components/ConversationProjectPickerFlow.test.tsx`)

---

### Requirement: fijar-proyecto-es-personal-y-observable

Fijar un proyecto MUST ser una capacidad libre del dueño: MUST NOT ser un permiso de plataforma y
MUST NOT tocar el eje de acceso de contenido. Un proyecto fijado MUST aparecer en el sidebar; uno
no fijado MUST NOT. El estado de fijado MUST ser personal y persistido.

> **Reglas sin definir (§7.4):** máximo de proyectos fijados y criterio de orden entre fijados. La
> propuesta los declara fuera de alcance. Este spec fija **solo el comportamiento observado en el
> Figma**; cualquier límite u orden MUST definirse en un requirement propio antes de
> implementarse, y hasta entonces MUST NOT inventarse en apply.

#### Scenario: fijar un proyecto lo muestra en el sidebar

- **GIVEN** un usuario con 3 proyectos, ninguno fijado
- **WHEN** fija dos de ellos
- **THEN** el sidebar lista exactamente esos dos
- **AND** el tercero no aparece en el sidebar
- _Verificación vitest:_ `sidebar lists only pinned projects` — **contradicción con el brief**: test EXISTENTE (`tests/unit/components/sidebar-pinned-projects.test.tsx`), ya citado por su propio comentario de puente

#### Scenario: el estado de fijado es personal y sobrevive a la recarga

- **GIVEN** una usuaria que fijó un proyecto
- **WHEN** vuelve a cargar la aplicación
- **THEN** el proyecto sigue fijado
- **AND** ningún otro usuario ve ese estado (los proyectos no son visibles para terceros)
- _Verificación pytest:_ `test_pin_state_is_persisted_and_personal` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`)

---

### Requirement: el-orden-de-la-lista-viaja-en-la-respuesta

La lista de proyectos se ordena por "última actualización" (§6.5.3). El campo que sostiene ese
orden MUST viajar en la respuesta de la API. Un orden que el cliente no puede reproducir con los
datos recibidos MUST NOT considerarse implementado.

#### Scenario: el campo de orden está en el payload

- **GIVEN** una petición al listado de proyectos
- **WHEN** se inspecciona cada elemento de la respuesta
- **THEN** todos llevan el campo de última actualización
- **AND** el orden devuelto es reproducible ordenando por ese campo
- _Verificación pytest:_ `test_project_list_exposes_the_ordering_field` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`)

---

### Requirement: bar-de-nueva-consulta-en-el-detalle-de-proyecto-agrupa-la-conversacion-resultante (agregado por `nueva-consulta-en-proyecto-personal`)

La pantalla de detalle de un proyecto personal MUST renderizar una barra "Nueva consulta para
este proyecto" (Figma `2400:26376`, UC-P2). Al activarse MUST iniciar un chat nuevo y, una vez que
la conversación resultante recibe un id de servidor, MUST agruparla a este proyecto usando el
endpoint ya existente `PUT /personal-projects/{project_id}/conversations/{conversation_id}`
(`attach_conversation`), idempotente por construcción.

Esta barra MUST NOT extender el alcance de `POST /query`: un proyecto personal MUST NOT ser una
entrada de la selección ni un valor de `scope_kind`, y el body MUST NOT llevar el `project_id`. El
alcance de la consulta que la barra abre es el que el usuario elija en el selector "Área de consulta"
(`Todas` por defecto). Los proyectos personales solo **agrupan** conversaciones existentes; MUST NOT
filtrar generación ni recuperación.

Una activación repetida de la barra MUST iniciar un chat nuevo **siempre**, incluso si el
navegador ya está en la URL que la barra apunta. Un `<Link>` a la URL en la que el usuario ya está
no produce evento de navegación y por lo tanto ningún chat nuevo — el mismo defecto que este
repositorio ya reportó dos veces sobre la barra "Nueva consulta" del sidebar.

Si el usuario navega fuera del chat resultante antes de que el agrupamiento resuelva, el
agrupamiento MUST saltearse en silencio — misma degradación aceptada que la guarda de montaje
existente alrededor de la canonicalización de URL
(`chat-query §new-chat-url-is-canonicalized-after-first-answer`) — y queda declarada acá
explícitamente en vez de dejarse como silencio no documentado.
(Previously: *"Esta barra MUST NOT extender `POST /query`: `QueryRequest.scope_kind` conserva
exactamente sus dos valores, `area` y `general`."*)

#### Scenario: activar la barra agrupa la conversación resultante al proyecto

- GIVEN un proyecto personal sin conversaciones abierto en su detalle
- WHEN la usuaria activa "Nueva consulta para este proyecto", escribe una pregunta y la respuesta
  resuelve con un `conversation_id` de servidor
- THEN la conversación queda agrupada a ese proyecto
- _Verificación pytest:_ `test_project_groups_conversations_across_areas_and_general` cubre el PUT
  de agrupamiento subyacente. El disparo desde esta barra:
  _Verificación vitest:_ `test_activating_the_bar_groups_the_resulting_conversation_to_the_project`
  (`PersonalProjectDetailPanel.test.tsx`, asserta el href que la barra produce) +
  `test_query_variables_capture_attach_project_id_at_issue_time_not_at_resolve_time`
  (`ChatPage.test.tsx`, asserta el `PUT` de agrupamiento emitido con ese `attach_project_id`).

#### Scenario: la consulta de la barra no lleva el proyecto en su alcance

- GIVEN la usuaria activó la barra, sumó `Tecnología` en el selector y escribió una pregunta
- WHEN se emite el `POST /query`
- THEN el body lleva la selección `[Tecnología:toda]` y ningún `project_id` ni identificador de proyecto
- _Verificación vitest:_ `test_project_bar_query_carries_no_project_in_its_scope` (`ChatPage.test.tsx`) — corre el
  `useQueryKnowledge` real sobre las variables que emitió la barra y asserta los bytes del `POST /query`

#### Scenario: activar la barra dos veces sobre la misma URL inicia dos chats distintos

- GIVEN la usuaria ya está en `/chat?new=1&attach_project_id={id}` tras una primera activación
- WHEN activa la barra otra vez sin haber navegado
- THEN se inicia un chat nuevo (composer vacío, sin turnos), no una navegación no-op
- _Verificación vitest:_ `test_activating_the_bar_twice_on_the_same_url_starts_two_distinct_chats`
  (`PersonalProjectDetailPanel.test.tsx`).

#### Scenario: navegar fuera antes de resolver saltea el agrupamiento sin error

- GIVEN la usuaria activó la barra e hizo una pregunta
- WHEN navega a otra pantalla antes de que `/query` resuelva
- THEN al resolver, ningún `PUT` de agrupamiento se emite y no se muestra ningún error
- _Verificación vitest:_ `test_grouping_is_skipped_silently_when_page_unmounts_before_resolve`
  (`ChatPage.test.tsx` — la navegación fuera de `/chat` es el mismo desmontaje que ese test
  ejercita; el agrupamiento comparte la guarda `isMountedRef` con la canonicalización de URL).

Distinto del caso anterior: si la usuaria NO navega fuera y el `PUT` de agrupamiento rechaza
mientras la página sigue montada (el proyecto se borró en otra pestaña, error de red, un 500), el
agrupamiento MUST hacerse visible con un toast de error — MUST NOT desaparecer sin ningún indicio,
que es la degradación que esta barra tenía hasta esta corrección.

#### Scenario: el PUT de agrupamiento falla mientras la página sigue montada

- GIVEN la usuaria activó la barra, hizo una pregunta y la página sigue montada cuando la
  respuesta resuelve
- WHEN el `PUT` de agrupamiento (`useAssignConversationToProject`) rechaza
- THEN se muestra un toast de error y la conversación queda sin agrupar de forma visible, nunca en
  silencio
- _Verificación vitest:_ `test_assign_conversation_to_project_error_shows_toast` (`ChatPage.test.tsx`).

### Requirement: pantalla-de-proyectos-contrato-visual-del-rebrand

La pantalla de Proyectos MUST renderizar el título en `headline-md` display, el select "Ordenar por"
existente y el botón "Nuevo proyecto" con el par Secondary. Las cards MUST disponerse en una grilla
de **4 columnas** en el ancho de escritorio, con menos columnas en anchos menores. Cada card MUST
ser Surface con borde de 1px On Secondary y radio 12, título en `title-lg` display, el ícono
`push_pin` solo cuando el proyecto está fijado, el menú `more_vert` y la fecha en body-lg color
Outline.

#### Scenario: la grilla usa 4 columnas en escritorio

- **GIVEN** la pantalla con 5 proyectos
- **WHEN** renderiza
- **THEN** el contenedor de la grilla declara 4 columnas en su breakpoint de escritorio y menos en
  los menores
- _Verificación vitest:_ `test_projects_grid_uses_four_columns_on_desktop` — **a crear**

#### Scenario: el pin aparece solo en proyectos fijados

- **GIVEN** un proyecto fijado y otro no
- **WHEN** la grilla renderiza
- **THEN** solo la card del fijado contiene el ícono `push_pin`
- _Verificación vitest:_ `test_project_card_shows_pin_only_when_pinned` — **a crear**
