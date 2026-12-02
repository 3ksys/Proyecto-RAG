# Especificación frontend-app-shell

> **Producido al archivar.** Esta spec proviene enteramente del delta de `figma-shell-home-migration`.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez integrada — todo requirement que sobrevive es
> simplemente un requirement. El encabezado `## ADDED Requirements` del delta se colapsa
> en un único **`## Requirements`**.
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Modifico 4**: `sidebar-agente-de-soporte-variant-renders-conversation-list`, `navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape`, `sidebar-consultas-shell`, `user-menu-navigation-surface`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/frontend-app-shell/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `usuarios-buscador-orden-y-alta-honesta`** (carril Chico, solo frontend, P-10 y UAT-54779 parte U-02a, archivado el 2026-10-22). **Agregó 2**: `la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo` (9 escenarios: buscador general por celda sobre etiquetas visibles, filtro Estado por valor exacto, orden de tres estados por columna, filtrar → ordenar → paginar con vuelta a la página 1) y `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` (6 escenarios: "Crear usuario", estado de éxito con el link de la app, "Copiar link", "Listo", resolución y rechazo tardíos atados al intento). No modificó ni retiró ningún requirement.
> Delta de origen: `openspec/changes/archive/2026-10-22-usuarios-buscador-orden-y-alta-honesta/specs/frontend-app-shell/spec.md`. Evidencia, review (espejo `reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/usuarios-buscador-orden-y-alta-honesta/archive-report` (Engram).
>
> **Modificado por `usuarios-invitacion-y-borrado`** (carril Grande, UAT-54779 parte U-02b y P-11, archivado el 2026-10-23). **Agregó 2**: `el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado` (15 escenarios), `la-fila-de-un-pending-muestra-el-estado-de-su-invitacion` (3 escenarios). **Modificó 1**: `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` (texto de éxito según `invitation.status`, rechazo por dominio, timeout sin invitar a reintentar). El retiro de `DeactivateUserModal` no dejó ningún MUST que lo nombre.
> Delta de origen: `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/specs/frontend-app-shell/spec.md`. Evidencia, review (4R, espejo `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/usuarios-invitacion-y-borrado/archive-report` (Engram).
> Bloques copiados enteros del delta; sin ajustes de archivado (las marcas "a crear" se conservan como en el delta: los tests existen y el verify los corrió).
>
> **Modificado por `edit-user-display-name`** (carril Medio, OpenProject #55744, archivado el 2026-12-02). **Agregó 1**: `el-modal-de-usuario-edita-el-nombre-con-su-propio-guardado` (12 escenarios; después de `el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado`, que no cambia: su regla de cerrar el modal tras una acción exitosa rige solo las acciones de su tabla, y guardar el nombre no cierra el modal).
> Delta de origen: `openspec/changes/archive/2026-12-02-edit-user-display-name/specs/frontend-app-shell/spec.md`. Evidencia en `sdd/edit-user-display-name/apply-progress` (Engram) y `sdd/edit-user-display-name/archive-report`.
> Bloque copiado entero del delta; ajuste de archivado: las marcas "a crear" se quitaron (la ubicación del test ya estaba citada y el test existe).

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
- Mockear `authStore.claims` con un **sujeto** —`is_admin`, o `level` con `area_name` y `level_number`/`alias`— y con el conjunto de permisos nombrados resueltos, para verificar que el shell renderiza según el sujeto. (Previously: *"Mockeary `authStore.claims` con roles reconocidos (los 5 del PRD) … según rol"*; los 5 roles del PRD ya no existen.)
- Verificar la invariante C2 (el shell MUST mantener siempre una ruta viva a `/sources` **para el sujeto Admin**, actualmente en `UserMenuClient`; un Miembro de área no la ve). (Previously: la ruta viva era para cualquier sujeto; el archivado de `admin-acceso-completo-y-shell` la acota al Admin, ver `user-menu-navigation-surface`.)
- Fallar cerrado cuando el sujeto no concede el permiso nombrado que un módulo exige (cero modules visibles, no "renderizar todo de todas formas"). **La propiedad de fail-closed sobrevive; el eje no**: `visibleModules(registry, claims)` (`lib/navigation/modules.ts:106`) delega en `canDo` por `permission_key`, no en un rol. (Previously: *"cuando un rol no reconocido se presenta"*.)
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
autenticado y una línea `Rol: <sujeto>`, donde `<sujeto>` es lo que el usuario **ES** y no un rol
por colección: `ADMIN_SUBJECT_LABEL` si `claims.is_admin`, si no `<area_name> — <alias o Nivel N>`
(`lib/auth/roleLabel.ts:87-115`). Cuando el sujeto no resuelve, la línea MUST omitirse — nunca
inventarse. No se introduce ningún vocabulario nuevo: la etiqueta sale de la sesión real. MUST
usarse únicamente clases basadas en tokens — ningún literal de color.
(Previously: decía *"una línea `Rol: <role>`, usando el vocabulario de roles ya expuesto por
`authStore.claims.roles`/`useCan` (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer` —
PRD §3.1)"*. Ese enum se retiró; además `roleLabel` conserva `activeCollectionId` en la firma y lo
**ignora explícitamente** (`roleLabel.ts:70-77`), porque un Nivel es del ÁREA y no del proyecto.)

#### Scenario: el header legacy se elimina junto con el nuevo navbar en un solo commit

- GIVEN el diff que introduce el nuevo navbar
- WHEN se lo inspecciona
- THEN el componente de header hardcodeado antiguo y sus tests colocados junto a él se eliminan
  en ese mismo commit

#### Scenario: el navbar renderiza el SUJETO real del usuario autenticado

- GIVEN `authStore.claims` de un usuario con `is_admin: false` y `level = { area_name: "Tecnología", level_number: 2, alias: "Jefatura" }`
- WHEN el navbar renderiza
- THEN muestra `Rol: Tecnología — Jefatura`, y **no** una etiqueta de rol del enum retirado (`Analista`) ni la copy de mock del Figma (`Soporte técnico`)
- AND si el usuario es el sujeto Admin muestra `ADMIN_SUBJECT_LABEL`; si no tiene Nivel, la línea `Rol:` se **omite** en vez de inventarse (`lib/auth/roleLabel.ts:83-98`)
- _Verificacion vitest:_ `test_navbar_renders_existing_role_literal` (`tests/unit/components/AppTopBarClient.test.tsx:86`) — **el nombre viejo del test es deliberado**: su propio comentario documenta que conservó el NOMBRE porque conservó la propiedad —la etiqueta sale de la sesión real y nunca se inventa— y cambió sólo el literal. El test contradecía a este escenario palabra por palabra y **el que estaba mal era el escenario**.
  (Previously: el GIVEN decía *"`authStore.claims.roles` resuelve a `analyst` para el proyecto activo"* y el THEN *"muestra `Rol: analyst`"*.)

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

### Requirement: user-menu-navigation-surface (ampliado por Bloque C de `areas-niveles-proyectos-mvp1`)

> **Cumple la deuda que `figma-conversation-chrome` dejó pendiente a propósito** (base:
> *"'Usuarios' y 'Roles y permisos' aparecen en el frame de Figma del menú, pero sus rutas llegan
> con el lote #5"*). Este cambio agrega los endpoints y las pantallas de Áreas y de Roles y
> permisos, así que las rutas ya existen.

El menú de usuario MUST agregar dos entradas más, con los mismos iconos ya verificados
(`lucide-react`): "Áreas" → `/areas`, y "Roles y permisos" → `/roles-permissions`. Las dos MUST
gatearse por el permiso de administración que sus pantallas exigen —"Áreas" requiere alguno de
`crear_editar_eliminar_areas`/`crear_editar_subareas`/`vincular_carpetas_drive`; "Roles y permisos"
requiere `configurar_roles_y_permisos`—. Un usuario sin ninguno de los permisos relevantes MUST NOT
ver la entrada correspondiente.

"Gestión de fuentes" → `/sources` MUST mostrarse **únicamente al sujeto Admin**. El gate MUST ser
la **forma del sujeto** —el mismo criterio que el servidor aplica a esas rutas,
`api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`—, y **MUST NOT**
expresarse con un permiso nombrado: no existe ninguna clave de administración que la nombre, y
**MUST NOT** crearse una.
(Previously: *"consistente con que el menú YA deja de mostrar 'Gestión de fuentes' sin importar el
rol (base, decisión de producto temporal) — esa laxitud NUNCA se extendió a estas dos"*, y la
invariante 4R C2 mantenía una ruta viva a `/sources` para **cualquier** rol. La decisión temporal
se cierra: **un Miembro de área deja de ver Gestión de fuentes, y eso es deliberado**.)

**Ocultar la entrada no es autorizar.** La ruta del frontend y los endpoints llevan el mismo gate
por separado (`sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin` y el
requirement de `api-endpoints` citado arriba).

> **Ruta corregida el 2026-09-06.** Este requirement decia `/roles-y-permisos`, que **no existe**:
> la ruta real es `/roles-permissions` (`apps/frontend/app/(app)/roles-permissions/`, commit
> `9f899ae`). Lo detecto el agente de `PR6-C` al implementar el menu, y lo reporto en vez de
> ajustar el codigo al spec — que habria dejado una entrada de menu apuntando al vacio. Una ruta
> colgada en un requirement es la misma clase de defecto que un test colgado, y este spec la
> introdujo en la misma fase que existe para prevenirla.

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

#### Scenario: el menú del Admin mantiene una ruta viva a gestión de fuentes (invariante C2, acotada al Admin)

- GIVEN el sujeto Admin autenticado
- WHEN abre el menú de usuario
- THEN existe un `menuitem` "Gestión de fuentes" con `href="/sources"`
- _Verificacion vitest:_ `test_user_menu_renders_gestion_de_fuentes_link` (`UserMenuClient.test.tsx`) —
  **EXISTENTE, cambia de conducta**: MUST renderizar con claims de sujeto Admin, y su descripción
  (*"the shell always keeps a live route to /sources"*) MUST decir "for the Admin subject"
  (Previously: GIVEN *"un usuario autenticado, cualquier rol"*.)

#### Scenario: un Miembro de área no ve Gestión de fuentes

- GIVEN un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- WHEN abre el menú de usuario
- THEN no existe ningún `menuitem` con `href="/sources"`
- _Verificacion vitest:_ `test_user_menu_hides_sources_and_sync_entries_for_a_member` — **a crear**
  (con los 5 permisos concedidos: sin ellos, un gate por `gestionar_fuentes_propias` pasaría el test)

#### Scenario: cerrar sesión es neutral, no destructivo

> **Restaurado del requirement base** (`openspec/specs/frontend-app-shell/spec.md:230`), por la misma
> razon. Verificador vivo en `apps/frontend/tests/unit/components/UserMenuClient.test.tsx:240`.

- GIVEN el menú de usuario abierto
- WHEN se inspecciona el botón "Cerrar sesión"
- THEN su clase no contiene `text-destructive` y lleva un icono de salida al final
- _Verificacion vitest:_ `test_cerrar_sesion_is_neutral_not_destructive (D4): logging out is not a destructive action — neutral colour, trailing exit icon` (`UserMenuClient.test.tsx`)

> **Scenario RETIRADO a proposito, no perdido:** `el menu no enlaza todavia a rutas que no existen`
> (base `openspec/specs/frontend-app-shell/spec.md:223`) queda **superado** por los dos scenarios
> de Áreas y Roles de este bloque. Su verificador
> `test_user_menu_does_not_render_usuarios_or_roles_entries_yet` ya no existe en
> `UserMenuClient.test.tsx`, y lo reemplazan
> `test_user_menu_renders_areas_and_roles_links_for_a_permitted_admin` y
> `test_user_menu_hides_areas_and_roles_links_without_the_permission`.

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

### Requirement: entrada-de-menu-a-la-bitacora-de-sincronizacion

El menú de usuario MUST tener una entrada **"Sincronización de documentos"** que navegue a la ruta
de la bitácora, ubicada **al final** de la lista de destinos, y visible **únicamente para el sujeto
Admin**.

**La ruta NO cambia**: sigue siendo `/drive-sync-log`. Renombrar el rótulo **MUST NOT** tocar la
ruta, el nombre del directorio de la página ni ninguna clave de query.

**Y el título de la pantalla destino MUST decir lo mismo que la entrada.** El `<h1>` de
`app/(app)/drive-sync-log/page.tsx` decía "Bitácora de sincronización" mientras el menú pasaba a
decir otra cosa: un menú que nombra una cosa y lleva a una página que se llama distinto es la misma
clase de contradicción que este cambio viene a cerrar, sólo que entre dos superficies en vez de
entre el texto y los datos.

- **GIVEN** el menú de usuario del sujeto Admin y la pantalla de sincronización
- **WHEN** se compara el rótulo de la entrada con el `<h1>` de su destino
- **THEN** los dos dicen "Sincronización de documentos"
- **AND** no queda ninguna superficie visible rotulada "Bitácora de sincronización"
- _Verificación vitest:_ `test_user_menu_renders_the_drive_sync_log_link_for_the_admin_subject`
  — **renombrado** desde `test_user_menu_renders_the_drive_sync_log_link_for_any_authenticated_user`:
  con este cambio el nombre viejo mentiría. El mismo test cubre las dos superficies a propósito.
  Mutación que lo mata: revertir el `<h1>` al rótulo viejo dejando el menú como está.

La entrada MUST replicar exactamente el tratamiento de "Gestión de fuentes": gate por **forma del
sujeto** (Admin), **MUST NOT** gatearse por un permiso nombrado y **MUST NOT** requerir una clave
nueva. El endpoint de la bitácora y el de fuentes siguen teniendo el mismo alcance —ahora, el del
sujeto Admin—, así que las dos entradas siguen yendo juntas.
(Previously: *"La entrada MUST NOT gatearse por un permiso nombrado, y MUST replicar exactamente el
tratamiento de 'Gestión de fuentes', que hoy no lleva gate"*, con la justificación de que el endpoint
era de alcance por colección sin permiso nombrado. La justificación desaparece con el cambio de
alcance del endpoint; el paralelismo con "Gestión de fuentes" se conserva. El comentario de
`UserMenuClient.tsx:293-310` que reproduce la justificación vieja MUST reescribirse en el mismo
commit.)

El `onClick` que **cierra el menú** al navegar **no es opcional**: una transición dentro del shell no
remonta el menú, así que sin él el dropdown queda abierto tapando la página destino.

Hacer click en la entrada **estando ya en la ruta de la bitácora** **MUST NOT** ser el mecanismo de
frescura de la pantalla: navegar a la URL actual no produce cambio de estado. La frescura la norma
`drive-sync-event-log`, por polling y botón.

#### Scenario: el sujeto Admin ve la entrada

- **GIVEN** el sujeto Admin autenticado
- **WHEN** abre el menú de usuario
- **THEN** existe un `menuitem` "Sincronización de documentos" apuntando a `/drive-sync-log`
- **AND** no queda ningún `menuitem` rotulado "Bitácora de sincronización"
- _Verificación vitest:_ `test_user_menu_renders_the_drive_sync_log_link_for_the_admin_subject` — **renombrado, cambia de conducta**
  (Previously: *"cualquier usuario autenticado ve la entrada"*, GIVEN un usuario sin permisos de
  administración.)

#### Scenario: un Miembro de área no ve la entrada

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** abre el menú de usuario
- **THEN** no existe ningún `menuitem` con `href="/drive-sync-log"`
- _Verificación vitest:_ `test_user_menu_hides_sources_and_sync_entries_for_a_member` — **a crear**

#### Scenario: navegar desde el menú cierra el menú

- **GIVEN** el menú de usuario abierto, para el sujeto Admin
- **WHEN** se hace click en "Sincronización de documentos"
- **THEN** el menú queda cerrado
- _Verificación vitest:_ `test_user_menu_closes_when_navigating_to_the_drive_sync_log` — **EXISTENTE**
  (mata al mutante que borra el `onClick`; MUST renderizar como Admin, o la entrada no existe)

### Requirement: el-orden-de-las-entradas-del-menu-de-usuario-es-normativo

Las entradas de navegación del menú de usuario MUST aparecer **exactamente en este orden**, de
arriba a abajo:

| # | Entrada | Ruta | Gate |
|---|---|---|---|
| 1 | Áreas | `/areas` | `crear_editar_eliminar_areas` OR `crear_editar_subareas` OR `vincular_carpetas_drive` |
| 2 | Usuarios | `/users` | `crear_editar_desactivar_usuarios` |
| 3 | Roles y permisos | `/roles-permissions` | `configurar_roles_y_permisos` |
| 4 | Gestión de fuentes | `/sources` | **sujeto Admin** |
| 5 | Sincronización de documentos | `/drive-sync-log` | **sujeto Admin** |

(Previously: las entradas 4 y 5 iban **sin gate**.)

El orden MUST ser **estable ante los gates**: un sujeto que no ve una entrada gateada MUST ver las
restantes en el mismo orden relativo. O sea, el orden es una propiedad de la lista, no del subconjunto
que le tocó a un rol.

**Consecuencia declarada:** los permisos de administración son concedibles sólo al sujeto Admin
(`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`, punto 3), así que un sujeto
Área+Nivel **no ve ninguna entrada de navegación** en el menú: sólo "Cerrar sesión". Es deliberado.

Cada entrada MUST conservar su `onClick` que cierra el menú. Reordenar es mover bloques, y el modo de
falla de ese movimiento es perder un handler en el camino: `(app)` es un grupo de rutas compartido,
la transición no remonta el menú, y un `open === true` sobreviviente deja el dropdown tapando la
pantalla destino.

#### Scenario: un administrador con todos los permisos ve las cinco entradas en orden

- **GIVEN** el sujeto Admin con los seis permisos de administración
- **WHEN** abre el menú de usuario
- **THEN** los `menuitem` de navegación aparecen en el orden `/areas`, `/users`, `/roles-permissions`,
  `/sources`, `/drive-sync-log`
- _Verificación vitest:_ `test_user_menu_entries_follow_the_declared_order` — **EXISTENTE**
  (assertea la lista **completa** de `href` en orden: una aserción de pertenencia pasaría con
  cualquier permutación, que es justo el defecto que este requirement previene)

#### Scenario: un Admin sin algunos permisos de administración conserva el orden relativo

- **GIVEN** el sujeto Admin sin los tres permisos que gatean "Áreas" ni `crear_editar_desactivar_usuarios`
  (`configurar_roles_y_permisos` es el mínimo no destildable del Admin, `domain/value_objects/access.py:83`)
- **WHEN** abre el menú de usuario
- **THEN** los `menuitem` de navegación son exactamente `/roles-permissions`, `/sources` y `/drive-sync-log`, en ese orden
- _Verificación vitest:_ `test_user_menu_order_is_stable_when_gated_entries_are_hidden` — **EXISTENTE, cambia de conducta**
  (Previously: *"un usuario sin permisos ve las dos entradas sin gate en el mismo orden relativo"*,
  con `/sources` y `/drive-sync-log` como resultado para un usuario sin permisos. Ese resultado es
  ahora falso.)

#### Scenario: un Miembro de área no ve ninguna entrada de navegación

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** abre el menú de usuario
- **THEN** no existe ningún `menuitem` de navegación, y "Cerrar sesión" sigue presente
- _Verificación vitest:_ `test_user_menu_hides_sources_and_sync_entries_for_a_member` — **a crear**

#### Scenario: todas las entradas siguen cerrando el menú al navegar

- **GIVEN** el menú abierto, para un sujeto que ve las cinco entradas
- **WHEN** se hace click en cada una de ellas
- **THEN** en los cinco casos el menú queda cerrado
- _Verificación vitest:_ `test_every_user_menu_entry_closes_the_menu_on_navigation` — **EXISTENTE**
  (`it.each` sobre las cinco entradas; mata al mutante que pierde un `onClick` al mover el bloque)

### Requirement: la-barra-de-scroll-del-area-de-contenido-queda-en-el-borde-de-la-ventana

La barra de scroll vertical del área de contenido MUST quedar **en el borde derecho de la ventana**,
sin gutter entre la barra y ese borde.
(Previously: *"MUST quedar **adyacente al borde derecho del contenido**, no separada de él por un
segundo gutter"*.)

Para eso el gutter lateral de 24px del contenido MUST vivir **dentro** del scroller y no en su
contenedor, y el encabezado (`AppTopBar`) MUST recibir **su propio** margen horizontal de 24px. Las
dos medidas de `navbar-topbar-presentation` MUST seguir cumpliéndose: contenido con gutters laterales
de 24px, e inset superior de 16px.

**El modelo de scroll MUST NOT cambiar.** El shell sigue siendo dueño del alto y el `<main>` del
shell sigue siendo **el scroller de toda página que crece** (`min-h-full`); la barra lateral y el
encabezado siguen fijos. En particular **MUST NOT** introducirse `min-h-screen`, `h-screen` ni
ninguna unidad derivada de `100vh` en una pantalla bajo `app/(app)/`, y el guard
`no-viewport-height-in-app-shell-pages` MUST seguir verde.

**Excepción: páginas acotadas.** Una página que se acota al alto del `<main>` con `h-full` (hoy
`/chat` y `/chat/[conversationId]`) MUST tener **un único** scroller interno, y ni el documento ni el `<main>` MUST
desbordar en ella (`el-chat-tiene-un-solo-scroller`). Nunca hay dos scrollers verticales a la vez.
(Previously: *"el `<main>` del shell sigue siendo **el único scroller**"*, que las rutas de chat ya
contradecían con su transcripción propia.)

El gutter lateral del **contenido** MUST declararse **exactamente una vez**, en el shell. Ni una
página bajo `app/(app)/` **ni un componente que hace de raíz de página** MUST declarar su propio
padding lateral en su elemento raíz.

Un **componente que hace de raíz de página** es el que una página del shell devuelve como su único
contenido, de modo que su elemento raíz es el hijo directo del scroller. Hoy son `HomeClient`,
`AreasList`, `AreaDetail` (sus cuatro ramas), `RolesList`, `RoleAdminDetail` y `RoleAreaDetail`, y
los siete declaran `p-8` (`HomeClient.tsx:66`, `AreasList.tsx:72`, `AreaDetail.tsx:95,111,122,139`,
`RolesList.tsx:33`, `RoleAdminDetail.tsx:108`, `RoleAreaDetail.tsx:159`): 24px del shell más 32px
propios. El guard existente sólo escanea `app/(app)/`, y por eso el defecto pasó verde.
(Previously: el guard y el requirement alcanzaban sólo a las páginas bajo `app/(app)/`.)

El padding **de un control o de una celda** interna (por ejemplo, el `p-8` del estado vacío de
`SourcesTable`, `DriveSyncEventsTable` y `UsersTable`) **no** es un gutter de página y MUST NOT
contarse.

#### Scenario: ninguna página ni componente raíz de página declara su propio gutter lateral

- **GIVEN** las páginas bajo `apps/frontend/app/(app)/` y los componentes que hacen de raíz de página
- **WHEN** corre el guard de gutters del área de contenido
- **THEN** ninguno declara padding horizontal propio en su elemento raíz
- _Verificación vitest:_ `test_no_app_shell_page_declares_its_own_horizontal_gutter` — **EXISTENTE, se amplía**
  a los componentes raíz de página

#### Scenario: el guard reconoce el gutter reintroducido en un componente raíz de página

- **GIVEN** cada uno de los siete componentes raíz de página con `p-8` reintroducido en su raíz
- **WHEN** corre el detector del guard
- **THEN** lo reporta en los siete casos
- **AND** no reporta el `p-8` de una celda de estado vacío de tabla
- _Verificación vitest:_ `test_gutter_detector_catches_a_page_root_component_that_redeclares_the_gutter`
  (anti-vacuidad: sin él, un guard que no encuentra los componentes pasa siempre. Evidencia de
  mutación exigida: reintroducir `p-8` en cada uno y confirmar el rojo)

#### Scenario: el gutter del contenido vive en el scroller, no en su contenedor

- **GIVEN** el layout del shell renderizado
- **WHEN** se inspecciona qué elemento declara el gutter lateral de 24px
- **THEN** lo declara el `<main>` scroller, su contenedor no declara padding lateral, y el
  encabezado declara su propio margen horizontal de 24px
- _Verificación vitest:_ `test_the_content_gutter_lives_on_the_scroller_not_on_its_container`
  (mata al mutante que devuelve el `px-6` al contenedor, que es exactamente el defecto)
- _Y verificación vitest:_ `test_the_shell_still_owns_the_single_side_gutter` — **EXISTENTE**; MUST
  seguir verde con el gutter movido dentro de `layout.tsx`

#### Scenario: el guard de altura de viewport sigue verde

- **GIVEN** las páginas del shell después del cambio
- **WHEN** corre el guard de altura de viewport
- **THEN** pasa
- _Verificación vitest:_ `test_no_app_shell_page_declares_its_own_viewport_height`
  (`no-viewport-height-in-app-shell-pages.test.ts`) — **EXISTENTE**

#### Scenario: la geometría resultante se verifica por inspección de diff

- **GIVEN** que `jsdom` no calcula layout real —la posición de una barra de scroll no es asertable—
- **WHEN** se revisa el diff del layout del shell y de los componentes tocados
- **THEN** se confirma que la barra queda contra el borde de la ventana, que contenido y encabezado
  conservan 24px, y que el scroller no cambió
- _Verificación:_ **inspección de diff**, mismo instrumento que el scenario de geometría de
  `navbar-topbar-presentation`. La geometría del chat **no** se verifica así: tiene su e2e en
  `el-chat-tiene-un-solo-scroller`

#### Scenario: una página acotada no hace desbordar el main

- **GIVEN** `/chat` o `/chat/[conversationId]` con más contenido que el alto disponible, en un navegador real
- **WHEN** se miden el documento y el `<main>` del shell
- **THEN** ninguno desborda y el único scroller vertical es la transcripción
- _Verificación Playwright:_ comparte propiedad con `test_chat_has_a_single_scroller_and_the_main_never_moves`
  y `test_chat_conversation_route_has_a_single_scroller_and_the_main_never_moves`

---

### Requirement: las-pantallas-de-administracion-son-solo-del-admin

> **Ampliación de alcance agregada en la fase `tasks`** (decisión del usuario: *"sólo el
> administrador ve las cinco pantallas de administración"*). Verificado contra el árbol antes de
> escribirlo: `/areas`, `/areas/[areaId]` y la lista `/roles-permissions` **no tienen gate de
> ruta** —sólo se esconde la entrada del menú—; `/users` sólo muestra un aviso **después** de que
> `GET /users` respondió 403 (la consulta ya salió, y el encabezado, el filtro y el botón
> "Nuevo usuario" se ven); y las dos subpáginas de roles-permissions gatean por
> `canDo("configurar_roles_y_permisos")`. El backend de las cinco pantallas **ya** exige el sujeto
> Admin (`require_org(...)` en `GET /areas`, `GET /areas/{id}`, `GET /areas/{id}/levels/{n}` y
> `GET /users`; chequeo explícito de `is_admin` en `GET /admin/permissions`), así que este
> requirement cierra la capa de **ruta**, no una fuga de datos.

Las **cinco pantallas de administración** —Áreas, Usuarios, Roles y permisos, Gestión de fuentes y
Sincronización de documentos— MUST mostrar su contenido **únicamente al sujeto Admin**. Son ocho
rutas de página:

| Pantalla | Rutas |
|---|---|
| Áreas | `/areas`, `/areas/[areaId]` |
| Usuarios | `/users` |
| Roles y permisos | `/roles-permissions`, `/roles-permissions/admin`, `/roles-permissions/area/[areaId]` |
| Gestión de fuentes | `/sources` (normada en `sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`) |
| Sincronización de documentos | `/drive-sync-log` (normada en `drive-sync-event-log §la-pantalla-de-sincronizacion-es-solo-del-admin`) |

Las ocho MUST usar **un único mecanismo**: el organismo `AdminSubjectGate`
(`components/organisms/AdminSubjectGate.tsx`), que envuelve **todo** el contenido de la página, con
tres estados:

| `claims` | Render |
|---|---|
| sin resolver (`null`) | nada |
| resuelto, sujeto no Admin | `AccessDeniedNotice`, dentro del shell |
| resuelto, sujeto Admin | el contenido de la página |

El criterio MUST ser la **forma del sujeto** ya resuelta por el backend (`isAdminSubject(claims)` /
`useIsAdminSubject`) y **MUST NOT** expresarse con un permiso nombrado. Todo hook de datos de la
página MUST vivir **debajo** del gate: para un sujeto que no es Admin la página **MUST NOT** emitir
ninguna petición, ni mientras la identidad no resolvió. La ruta **MUST NOT** redirigir fuera del
shell ni romperse.

**Una sola regla, declarada.** Las dos subpáginas de roles-permissions dejan de gatear por
`canDo("configurar_roles_y_permisos")` y pasan al gate de sujeto. No se pierde ningún caso
alcanzable: los permisos de administración son concedibles sólo al sujeto Admin
(`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`, punto 3) y
`configurar_roles_y_permisos` es el mínimo no destildable del Admin
(`domain/value_objects/access.py`, `MINIMUM_ADMIN_PERMISSION_KEY`), así que las dos condiciones coinciden en todo estado real.
Dos mecanismos para la misma regla divergen con el tiempo; uno no.
(Previously: `/roles-permissions/admin` y `/roles-permissions/area/[areaId]` con
`canDo("configurar_roles_y_permisos")` y JSX de denegación duplicado; `/areas`, `/areas/[areaId]`
y `/roles-permissions` sin gate; `/users` con un aviso reactivo al 403.)

**El gate de sujeto no reemplaza la autorización por permiso dentro del Admin.** Un Admin al que le
falta un permiso de administración sigue recibiendo el 403 del backend (`require_org`) y la pantalla
lo muestra con su manejo existente —por ejemplo, el aviso de `/users` ante un 403 de `GET /users`—.
El gate decide *quién puede entrar a la pantalla*; el permiso, *qué puede hacer adentro*.

**Consecuencia declarada para el cambio de tipo.** El control de cambio de tipo vive en el modal de
una fila de `/users` (`el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`), y la lista
exige `crear_editar_desactivar_usuarios`. Un Admin con esa clave destildada ve el aviso de permiso y
**no llega al control**, aunque la API le permita cambiar tipos sin ninguna clave. No es un bloqueo:
las claves de administración son del rol y `/roles-permissions/admin` sigue alcanzable para volver a
tildarla.

**Quien pierde el rol, pierde las pantallas.** Un cambio de tipo cierra la sesión del afectado (sube
su piso de revocación), y su sesión siguiente trae claims nuevos. Mientras siga "Sin asignar", el
gate de acceso del frontend no lo deja entrar a la aplicación
(`frontend-auth §el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto`), así que no llega a
ninguna de las ocho rutas. Cuando se le asigne Área y Nivel y abra cualquiera de ellas —por un
marcador, una pestaña vieja o el retorno del login— MUST ver `AccessDeniedNotice` dentro del shell,
resuelto con los claims de su sesión nueva y nunca con los de la anterior.
(Previously: no había forma de que un Admin dejara de serlo, así que el requirement no cubría a
quien pierde el rol ni la dependencia del control con la lista.)

#### Scenario: el gate no renderiza nada mientras la identidad no resolvió

- **GIVEN** `claims === null`
- **WHEN** se renderiza `AdminSubjectGate` con un hijo
- **THEN** no se ve ni el hijo ni el mensaje de acceso denegado
- _Verificación vitest:_ `test_admin_subject_gate_renders_nothing_while_claims_are_unresolved`
  (`AdminSubjectGate.test.tsx`)

#### Scenario: el gate deniega a un Miembro aunque tenga todos los permisos de plataforma

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** se renderiza `AdminSubjectGate` con un hijo
- **THEN** se ve `AccessDeniedNotice` (`role="alert"`) y el hijo **no** se monta
- _Verificación vitest:_ `test_admin_subject_gate_denies_a_member_with_every_platform_permission`
  (el hijo es un componente que registra su montaje: afirmar sólo el texto pasaría con un gate que
  monta el hijo oculto)

#### Scenario: el gate monta el contenido para el sujeto Admin

- **GIVEN** el sujeto Admin **sin** ningún permiso de plataforma
- **WHEN** se renderiza `AdminSubjectGate` con un hijo
- **THEN** el hijo se ve y el mensaje de acceso denegado no
- _Verificación vitest:_ `test_admin_subject_gate_renders_children_for_the_admin_subject`

#### Scenario: un Miembro que entra por URL a Áreas ve acceso denegado y no se pide nada

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** navega directo a `/areas` y, por separado, a `/areas/[areaId]`
- **THEN** en los dos casos ve el mensaje de acceso denegado, sin lista ni detalle
- **AND** no se emite ninguna petición a `/areas` ni a `/areas/{id}`
- _Verificación vitest:_ `test_areas_pages_deny_a_member_without_requesting_areas`
  (`tests/unit/app/areas-pages.test.tsx`, `it.each` sobre las dos rutas)

#### Scenario: un Miembro que entra por URL a Usuarios ve acceso denegado y no se pide nada

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** navega directo a `/users`
- **THEN** ve el mensaje de acceso denegado, sin encabezado de tabla, sin filtro y sin "Nuevo usuario"
- **AND** no se emite ninguna petición a `/users` ni a `/areas`
- _Verificación vitest:_ `test_users_page_denies_a_member_without_requesting_users`
  (`users-page.test.tsx`; hoy la página dispara `useUsers` y `useAreas` y recién después muestra el aviso)

#### Scenario: un Admin sin el permiso de usuarios sigue viendo el aviso de permiso

- **GIVEN** el sujeto Admin sin `crear_editar_desactivar_usuarios`, y `GET /users` que responde 403
- **WHEN** abre `/users`
- **THEN** ve el aviso de permiso y ninguna tabla
- _Verificación vitest:_ `test_users_page_403_renders_a_forbidden_message_and_no_table` — **EXISTENTE,
  cambia de conducta**: MUST renderizar con claims de sujeto Admin (con claims de Miembro mediría el
  gate, no el manejo del 403). Todo test vigente de `users-page.test.tsx` MUST renderizar como Admin.

#### Scenario: un Miembro que entra por URL a Roles y permisos ve acceso denegado en las tres rutas

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos
- **WHEN** navega directo a `/roles-permissions`, `/roles-permissions/admin` y
  `/roles-permissions/area/[areaId]`
- **THEN** en los tres casos ve el mensaje de acceso denegado y no se emite ninguna petición
- _Verificación vitest:_ `test_roles_permissions_list_page_denies_a_member_without_requesting_areas`
  (`tests/unit/app/roles-permissions-page.test.tsx`)
- _Y verificación vitest:_ `test_role_admin_detail_page_shows_access_denied_to_a_non_admin_subject` y
  `test_role_area_detail_page_shows_access_denied_to_a_non_admin_subject` — **reemplazan** a
  `test_role_admin_detail_page_shows_a_permission_message_instead_of_crashing_without_the_permission`
  y `test_role_area_detail_page_shows_a_permission_message_instead_of_crashing_without_the_permission`,
  cuyo nombre afirma un gate por permiso que deja de existir. Los positivos
  (`test_role_*_detail_page_renders_the_screen_when_permitted`) siguen, con claims de sujeto Admin.

#### Scenario: ninguna de las ocho páginas de administración queda sin el gate

- **GIVEN** las ocho páginas de la tabla bajo `apps/frontend/app/(app)/`
- **WHEN** corre el guard textual de gate de administración
- **THEN** cada una importa `AdminSubjectGate` desde `@/components/organisms/AdminSubjectGate` y lo
  renderiza, y ninguna usa `canDo(` como gate de ruta
- _Verificación vitest:_ `test_every_admin_screen_page_is_wrapped_in_the_admin_subject_gate`
  (`tests/unit/admin-screens-subject-gate.test.ts`; anti-vacuidad: la lista es **exacta** y cada
  archivo MUST existir, porque un glob que no matchea nada pasa siempre. Evidencia de mutación
  exigida: quitar el gate de cada página y confirmar el rojo)

#### Scenario: quien perdió el rol ve acceso denegado en Usuarios con los claims de su sesión nueva

- **GIVEN** un usuario al que se le quitó el rol y después se le asignó Área y Nivel, con su sesión nueva resuelta como Miembro
- **WHEN** abre `/users`
- **THEN** ve el mensaje de acceso denegado y no se emite ninguna petición a `/users`
- _Verificación vitest:_ comparte propiedad con `test_users_page_denies_a_member_without_requesting_users`
  (los claims de la sesión nueva son los de un sujeto no Admin; no hay un estado del frontend que
  conserve los anteriores después de `clear()` y un login nuevo)

### Requirement: el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion

El modal de edición de la pantalla de Usuarios (`EditUserModal`) MUST ofrecer una sección "Tipo de
usuario" que permita a un Admin cambiar el tipo del usuario abierto por
`PUT /users/{user_id}/admin`:

| Usuario abierto | Acción ofrecida |
|---|---|
| Miembro, o sin asignar | "Convertir en administrador" |
| Administrador | "Quitar rol de administrador", en lugar del texto *"Cambiar de tipo de sujeto no está disponible todavía"* |

La sección MUST ser **independiente del catálogo de Áreas**: un `GET /areas` fallido o sin permiso
(el aviso del catálogo) MUST NOT ocultarla, porque cambiar el tipo no necesita el catálogo. A un
administrador MUST seguir sin ofrecérsele los selectores de Área, Sub-área y Nivel ni el envío de
asignación.

**Confirmación obligatoria.** Elegir la acción MUST NOT llamar al endpoint: MUST mostrar antes un
paso de confirmación dentro del mismo modal, que diga lo que pasa:

- **Promover**: gana toda la administración. Lo que pierde y lo que pasa con su sesión MUST depender
  del objetivo, sin afirmar pérdidas ni cierres que no ocurren:
  - **Miembro con Área y Nivel**: pierde su Área, Sub-área y Nivel, los permisos de plataforma de su
    Nivel y la capacidad de compartir conversaciones; deja de figurar como destinatario; y **se
    cierra su sesión**.
  - **Sin asignar**: no pierde ninguna asignación; si tiene una sesión abierta, se cierra (sin áreas,
    el gate de acceso lo deja afuera, así que puede no tener ninguna).
  - **`pending`**: nunca inició sesión, así que no hay sesión que cerrar; si tiene Área y Nivel, los
    pierde igual.
- **Quitar el rol a otro**: queda "Sin asignar" y **no va a poder entrar a la aplicación** hasta que
  se le asigne Área y Nivel (el gate de acceso del frontend deniega a un sujeto sin áreas); y se
  cierra su sesión, salvo que sea un administrador `pending`, que nunca inició sesión.
- **Quitarse el rol a uno mismo**: se cierra **tu** sesión, no vas a poder volver a entrar hasta que
  otro administrador te asigne Área y Nivel, y no vas a volver a ver esta pantalla.

"Cancelar" en la confirmación MUST NOT llamar al endpoint. "Confirmar" MUST llamarlo una vez, con el
valor opuesto al tipo actual.

**Autodegradación.** Si el usuario abierto es quien está usando la aplicación y el cambio le quitó
el rol, la sesión propia MUST cerrarse (`authStore.clear()`) **aunque el modal ya se haya desmontado**
cuando la respuesta llega. Ese efecto es de la sesión, no del componente, así que MUST NOT depender
de un callback por llamada (`mutate(v, { onSuccess })`), que se descarta con el siguiente `mutate`.
Quitarle el rol a **otro** MUST NOT cerrar la sesión propia. Todo cambio exitoso MUST refrescar la
lista de usuarios.

**Errores legibles.** Un 409 MUST mostrarse como *"No se puede quitar el rol: es el último
administrador activo de la organización."*; un 403, un 404 y cualquier otro fallo, con el mismo
criterio que la asignación de Área y Nivel. Tras un error, el modal MUST quedar abierto.

#### Scenario: a un Miembro se le ofrece convertirlo en administrador

- **GIVEN** el modal abierto sobre un Miembro
- **WHEN** se renderiza
- **THEN** se ve "Convertir en administrador" y no "Quitar rol de administrador"
- _Verificación vitest:_ `test_edit_user_modal_offers_convert_to_admin_for_a_member` (`EditUserModal.test.tsx`)

#### Scenario: a un administrador se le ofrece quitar el rol, sin selectores

- **GIVEN** el modal abierto sobre un administrador
- **WHEN** se renderiza
- **THEN** se ve "Quitar rol de administrador", no están los selectores de Área, Sub-área y Nivel, ni el envío de asignación
- _Verificación vitest:_ `test_edit_user_modal_offers_remove_admin_for_an_admin`
- _Y verificación vitest:_ `test_edit_user_modal_explains_why_instead_of_offering_the_three_fields` — **EXISTENTE, cambia** (`EditUserModal.test.tsx:229`): la consulta original `getByText(/administrador/i)` iba a encontrar varios nodos cuando exista el botón; la consulta MUST acotarse al texto explicativo, y la propiedad (sin selectores) se conserva
- _Y verificación vitest:_ `test_edit_user_modal_has_no_submit_for_an_administrator_target` — EXISTENTE, sin cambios (el botón nuevo MUST NOT usar el `data-testid` `edit-user-modal-submit-btn`)

#### Scenario: la sección de tipo se ve aunque el catálogo no esté disponible

- **GIVEN** el modal abierto sobre un Miembro, con el aviso del catálogo de Áreas puesto
- **WHEN** se renderiza
- **THEN** "Convertir en administrador" se ve igual
- _Verificación vitest:_ `test_edit_user_modal_role_section_shows_even_with_areas_notice`

#### Scenario: la confirmación lista lo que se pierde y Cancelar no llama

- **GIVEN** el modal abierto sobre un Miembro
- **WHEN** se elige "Convertir en administrador" y después "Cancelar"
- **THEN** la confirmación nombró Área, Nivel, permisos de plataforma, compartir y el cierre de sesión
- **AND** el endpoint no se llamó
- _Verificación vitest:_ `test_edit_user_modal_confirmation_lists_losses_and_cancel_does_not_call`

#### Scenario: Confirmar llama con el valor opuesto al tipo actual

- **GIVEN** el modal abierto sobre un administrador
- **WHEN** se elige "Quitar rol de administrador" y se confirma
- **THEN** el endpoint se llama una vez con `is_admin: false` para ese usuario
- _Verificación vitest:_ `test_edit_user_modal_confirm_calls_on_set_admin_role_with_the_opposite_value`

#### Scenario: los tres textos de confirmación son distintos

- **GIVEN** la función pura que arma el texto de la confirmación
- **WHEN** se pide para promover, para quitarle el rol a otro y para quitárselo a uno mismo
- **THEN** los tres textos difieren, y solo el último habla de la sesión propia
- **AND** los dos de quitar el rol dicen que no se podrá entrar hasta tener Área y Nivel
- _Verificación vitest:_ `test_admin_role_change_text_differs_for_promote_demote_and_self_demote` (`tests/unit/lib/users/adminRoleChange.test.ts`)

#### Scenario: el texto de promover depende del objetivo

- **GIVEN** la función pura que arma el texto de la confirmación
- **WHEN** se pide promover a un Miembro `active` con Área y Nivel, a uno `active` Sin asignar y a uno `pending`
- **THEN** el primero nombra las pérdidas y el cierre de sesión; el Sin asignar dice que no pierde ninguna asignación y que la sesión se cierra solo si tiene una; el `pending` dice que nunca inició sesión y no anuncia ningún cierre
- **AND** quitarle el rol a un administrador `pending` tampoco anuncia un cierre de sesión
- **AND** el modal le pasa al texto el `status` y el Nivel del usuario abierto
- _Verificación vitest:_ `test_admin_role_change_text_promote_member_with_level_names_every_loss_and_closes_the_session`
- _Y verificación vitest:_ `test_admin_role_change_text_promote_unassigned_names_no_losses_and_a_conditional_session_close`
- _Y verificación vitest:_ `test_admin_role_change_text_promote_pending_says_there_is_no_session_to_close`
- _Y verificación vitest:_ `test_admin_role_change_text_demote_pending_admin_says_there_is_no_session_to_close`
- _Y verificación vitest:_ `test_edit_user_modal_promote_confirmation_depends_on_the_target` (`EditUserModal.test.tsx`)

#### Scenario: autodegradarse cierra la sesión aunque el modal ya no esté

- **GIVEN** la mutación de cambio de rol sobre el propio usuario, con `is_admin: false`
- **WHEN** el componente que la lanzó se desmonta antes de que la respuesta llegue, y la respuesta es 200
- **THEN** `authStore.clear()` se llama
- _Verificación vitest:_ `test_use_set_admin_role_self_demotion_clears_the_session_even_after_unmount` (`tests/unit/lib/api/useSetAdminRole.test.ts`)

#### Scenario: quitarle el rol a otro no cierra la sesión propia y refresca la lista

- **GIVEN** la mutación de cambio de rol sobre otro usuario, con `is_admin: false`
- **WHEN** la respuesta es 200
- **THEN** `authStore.clear()` no se llama y la consulta `["users"]` se invalida
- _Verificación vitest:_ `test_use_set_admin_role_demoting_another_user_does_not_clear_the_session`
- _Y verificación vitest:_ `test_use_set_admin_role_puts_is_admin_to_the_admin_route` (método, ruta y cuerpo)

#### Scenario: el 409 del último administrador se muestra legible

- **GIVEN** la pantalla de Usuarios con el modal abierto sobre el último administrador activo
- **WHEN** se confirma quitar el rol y el backend responde 409
- **THEN** el modal sigue abierto y muestra el mensaje del último administrador activo
- _Verificación vitest:_ `test_users_page_maps_409_on_admin_role_to_the_last_admin_message` (`users-page.test.tsx`)

---

### Requirement: el-chat-tiene-un-solo-scroller

En `/chat` y `/chat/[conversationId]` MUST existir **un solo** elemento que scrollea: la
**transcripción** de `ChatPanel` (mensajes, estados de carga y error, y el ancla del final). El
compositor MUST quedar **fuera** de la transcripción, siempre visible debajo de ella, y el
encabezado de la página (selector "Área de consulta") MUST quedar fijo arriba. **Ni el documento ni el
`<main>` del shell** MUST desbordar ni moverse en esas rutas. El documento se nombra aparte porque es
lo que se movía: un descendiente `sr-only` (posición absoluta sin ancestro posicionado) escapaba del
scroller y estiraba el documento, y `scrollIntoView` lo desplazaba con el `<main>` quieto. Con el
compositor fuera de la transcripción ese descendiente ya no está adentro; la transcripción lleva
`relative` como defensa (contiene cualquier `sr-only` futuro), no como requisito verificable: la
mutación que lo quita sobrevive porque hoy no hay nada que contener.

**Bajar al final no mueve ancestros.** Cuando la historia crece o cambia el estado pendiente, la
transcripción MUST desplazarse a su final desplazando **sólo** la transcripción. MUST NOT usarse un
mecanismo que desplace todos los ancestros desplazables (`scrollIntoView`), que es el que movía el
documento y hacía "bajar la página y perder el chat". Si la transcripción ya no está montada cuando
llega la respuesta, MUST NOT desplazarse nada.

`ProjectAssistantPanel` MUST seguir el mismo modelo, y su contenido MUST quedar centrado cuando cabe
y **empezar desde arriba** cuando desborda (sin cortar el inicio).

#### Scenario: con respuestas largas el main no desborda y la transcripción sí scrollea

- **GIVEN** `/chat` en un navegador real con el backend mockeado y varias respuestas largas
- **WHEN** se envía la última pregunta y llega su respuesta
- **THEN** en el documento `scrollHeight <= clientHeight` y `window.scrollY === 0`
- **AND** en el `<main>` del shell `scrollHeight <= clientHeight` y `scrollTop === 0`
- **AND** la transcripción tiene `scrollHeight > clientHeight` y quedó en su final
- **AND** el compositor está dentro del viewport
- _Verificación Playwright:_ `test_chat_has_a_single_scroller_and_the_main_never_moves` (`tests/e2e/chat-single-scroller.spec.ts`; MUST verse rojo contra el código anterior al cambio)
- _Verificación Playwright (misma medición en `/chat/[conversationId]`):_
  `test_chat_conversation_route_has_a_single_scroller_and_the_main_never_moves` (mismo archivo;
  rojo medido contra el envoltorio sin `min-h-0`: `the document overflows`)

#### Scenario: bajar al final desplaza la transcripción, no con scrollIntoView

- **GIVEN** `ChatPanel` con historia
- **WHEN** llega una respuesta nueva
- **THEN** se desplaza el elemento de la transcripción y no se llama `scrollIntoView`
- **AND** el compositor no está dentro del elemento de la transcripción
- _Verificación vitest:_ `test_chat_panel_scrolls_its_transcript_without_scroll_into_view` (`ChatPanel.test.tsx`)

#### Scenario: una respuesta que llega con el panel desmontado no anuncia nada

- **GIVEN** una consulta pendiente en `ChatPanel`
- **WHEN** el panel se desmonta y después la respuesta resuelve
- **THEN** no hay error y la adopción de la conversación no se anuncia
- **AND** no se desplaza ningún elemento: el desplazamiento vive sólo en un efecto del panel, que
  desmontado no corre, y el panel nunca llama `scrollIntoView` (escenario anterior). Esta parte
  no se afirma en el test porque en jsdom no puede fallar (ledger RELIABILITY-003)
- _Verificación vitest:_ `test_chat_panel_does_not_announce_the_adoption_after_unmount`
  (`ChatPanel.test.tsx`); su contraparte montada,
  `test_chat_panel_still_announces_the_adoption_while_mounted`, impide que una guarda que siempre
  corta pase

#### Scenario: el asistente de proyecto no corta el inicio al desbordar

- **GIVEN** el `ProjectAssistantPanel` renderizado
- **WHEN** se inspecciona su región de contenido
- **THEN** no usa `justify-center` en el contenedor que scrollea, y el hijo se centra con márgenes automáticos
- _Verificación vitest:_ `test_project_assistant_panel_content_starts_at_the_top_when_it_overflows` (textual: jsdom no calcula layout)

(Previously, `hide-chat-collection-selector`: el encabezado se describía como *"(selector de colección)"*; el chat ya no tiene ese control y su encabezado es el selector "Área de consulta".)

### Requirement: shell-contrato-visual-del-rebrand

El sidebar MUST conservar su ancho de 309px sobre Surface y renderizar el wordmark a 87×25. Los
encabezados de sección (`PROYECTOS`, `CONSULTAS`) MUST ser 12 Semibold uppercase en color Outline.
Las filas de proyecto y de consulta MUST ser 14 Medium en On Surface Variant; la meta de cada
consulta (`Área · [carpeta] Proyecto`) MUST ser 12 Regular en Outline. En el navbar, el nombre del
usuario MUST ser 14 Semibold y la línea de rol 12 Medium en On Surface Variant. Ninguna de estas
reglas cambia qué se lista ni a dónde navega.

(Previously, `chat-shell-unificado`: la lista de encabezados incluía `AGENTE DE SOPORTE`, el de la
variante de `/chat` retirada.)

#### Scenario: los encabezados de sección usan el tratamiento Outline uppercase

- **GIVEN** el sidebar renderizado
- **WHEN** se inspeccionan sus encabezados de sección
- **THEN** cada uno lleva la clase de color Outline (`text-input` o el alias de Outline vigente),
  uppercase y `label-md`/12 Semibold
- _Verificación vitest:_ `test_sidebar_section_headers_use_outline_uppercase_treatment`

#### Scenario: el wordmark del sidebar mide 87×25

- **GIVEN** el sidebar renderizado
- **WHEN** se inspecciona el `svg` de `TekiioWordmark`
- **THEN** su ancho y alto declarados son 87 y 25
- _Verificación vitest:_ `test_sidebar_wordmark_renders_at_87_by_25`

### Requirement: la-barra-superior-del-asistente-de-proyecto-no-nombra-una-coleccion

En `/project-assistant`, `AppTopBarClient` **MUST NOT** componer en `AppTopBar.leftSlot` ningún
rótulo de proyecto ni de colección: ni "Proyecto: {nombre}", ni el nombre de la colección activa,
ni su id crudo. Fuera de `/chat`, `leftSlot` **MUST** quedar vacío.

**Por qué.** El rótulo nombraba la colección activa del chat en una pantalla mock que no la usa, y
con el selector del chat retirado nada podía cambiarla.

#### Scenario: la barra superior del asistente de proyecto no muestra ningún rótulo de colección

- **GIVEN** un usuario autenticado con una colección activa `p-1` llamada "Ripio"
- **WHEN** se renderiza la barra superior en `/project-assistant`
- **THEN** la barra se renderiza con el nombre del usuario
- **AND** no aparece "Proyecto:", ni "Ripio", ni "p-1"
- _Verificación vitest:_ `test_project_assistant_top_bar_renders_no_collection_label`
  (`tests/unit/components/AppTopBarClient.test.tsx`) — reemplaza a
  `test_navbar_left_slot_renders_project_title_on_the_project_assistant_route` y a
  "does not render a project title outside the project-assistant route", que afirmaban el rótulo
  retirado; `tests/unit/components/ProjectTitleClient.test.tsx` se borra con su componente.

### Requirement: el-documento-nunca-desborda-en-horizontal

En toda ruta del shell `(app)` el **documento** MUST NOT ser más ancho que la ventana, sea cual sea el
contenido de la página. La columna de contenido del shell MUST llevar `min-w-0` (puede encogerse por
debajo del ancho de su contenido) y el `<main>` también; el contenido que no puede partirse MUST
scrollear dentro de su propio contenedor, no en el documento. MUST NOT usarse `overflow-x-hidden` en
`html`/`body` como solución: oculta el síntoma y recorta anillos de foco y tooltips. Ningún archivo
bajo `app/` ni `components/` MUST dimensionar contra el ancho de la ventana (`w-screen`, `100vw` y
variantes `dvw`/`svw`/`lvw`): `100vw` incluye el ancho de la barra de scroll vertical y es la causa
clásica de un desborde horizontal de página.

#### Scenario: la columna de contenido del shell puede encogerse

- **GIVEN** el shell autenticado con cualquier contenido
- **WHEN** se renderiza `app/(app)/layout.tsx`
- **THEN** la columna que contiene al `<main>` lleva `flex-1` y `min-w-0`, y el `<main>` lleva `min-w-0`
- _Verificación vitest:_ `test_the_content_column_may_shrink_below_its_content_width`
  (`tests/unit/app/app-layout.test.tsx`)

#### Scenario: nada bajo el shell se dimensiona contra el ancho de la ventana

- **GIVEN** todos los `.ts`/`.tsx` bajo `app/` y `components/`
- **WHEN** se buscan `w-screen`, `min-w-screen`, `max-w-screen`, `100vw` y sus variantes de viewport dinámico
- **THEN** no hay ninguna ocurrencia fuera de comentarios
- _Verificación vitest:_ `test_no_element_under_the_shell_sizes_against_the_viewport_width`
  (`tests/unit/no-viewport-width-in-app.test.ts`)

#### Scenario: una respuesta con tokens largos no ensancha el documento

- **GIVEN** `/chat/conv-mock-001` en una ventana de 1280×720 con una respuesta que trae un nombre de
  archivo largo sin espacios, un bloque de código con una línea larga y una tabla de cinco columnas
- **WHEN** se mide la geometría
- **THEN** `document.documentElement.scrollWidth <= clientWidth`, el `<main>` empieza en x ≥ 309 y
  termina dentro de la ventana, y la transcripción no desborda en horizontal
- **AND** el bloque de código scrollea dentro de sí mismo
- _Verificación Playwright:_ `test_chat_answer_with_long_tokens_never_widens_the_document`
  (`tests/e2e/chat-no-horizontal-overflow.spec.ts`)

### Requirement: la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo

La pantalla `/users` MUST ofrecer un **buscador general** ("Buscar en todas las columnas", el mismo
texto, ubicación y forma que el de `/sources`) que filtre las filas cuyo texto **visible** contenga el
término en al menos una de estas columnas: Nombre (`display_name`), Email, Acceso (la etiqueta del
sujeto que dibuja la fila: "Administrador", "Sin asignar" o "Área — Nivel") y Estado (la etiqueta del
estado: "Activo", "Inactivo", "Pendiente"). La comparación MUST ignorar mayúsculas y acentos, y MUST
hacerse **por celda**: un término no puede matchear cruzando el borde entre dos columnas. Los valores
crudos del enum (`active`, `pending`, …) MUST NOT matchear, porque no aparecen en pantalla. Un término
vacío o solo de espacios MUST NOT filtrar nada. El buscador y el filtro por Acceso MUST combinarse con
AND.

La pantalla MUST ofrecer además un filtro **Estado**, junto al de Acceso y con la misma forma (un
`<select>` rotulado "Estado"), con un conjunto **cerrado** de opciones: "Todos los estados", "Activo",
"Pendiente" e "Inactivo". Las etiquetas MUST ser las mismas que dibuja el `UserStatusPill` de la fila
(`getUserStatusConfig`), no una lista escrita aparte. El filtro MUST comparar el **valor** del estado
(`active`, `pending`, `inactive`) por igualdad exacta: "Activo" MUST NOT devolver filas "Inactivo".
"Todos los estados" MUST NOT filtrar nada. Las opciones MUST ofrecerse todas aunque ninguna fila
cargada tenga ese estado. Buscador, Acceso y Estado MUST combinarse con AND.

El buscador sigue siendo texto libre por **subcadena**, y eso es deliberado: buscar "activo" también
devuelve las filas "Inactivo", porque "activo" está dentro de "Inactivo". Ese comportamiento MUST
mantenerse; la forma de aislar un estado es el filtro Estado (hallazgo RELIABILITY-002 del review).

Las columnas Nombre, Email, Acceso y Estado MUST exponer un control de orden (`SortHeaderButton`,
compartido con `/sources` y `/areas`) dentro de su `<th>`, que lleva `aria-sort` (`none`, `ascending`
o `descending`); la columna de acciones MUST NOT llevar `aria-sort`. El control alterna **tres
estados** sobre la misma columna —ascendente, descendente, sin orden— igual que `/sources`; elegir
otra columna arranca en ascendente. Sin orden es el **orden de llegada** de `GET /users`
(`ORDER BY u.email`): la tabla sin tocar MUST verse exactamente como antes de este cambio. Acceso y
Estado se ordenan por su **etiqueta visible**, no por el valor crudo, con el mismo collator `es`
numérico que `/sources`; los empates se desempatan por nombre ascendente, sin invertir.

El orden de operaciones MUST ser filtrar → ordenar → paginar, sobre la lista completa que trae
`useUsers()` (el endpoint no pagina ni filtra). Todo cambio de búsqueda, de Estado o de orden MUST
volver a la página 1; `clampPage` sigue como red de seguridad.

#### Scenario: la búsqueda matchea cada columna visible, sin acentos ni mayúsculas

- **GIVEN** usuarios con nombre "Lucía Fernández", email `martin.gomez@…`, Acceso "Tecnología — Nivel
  2" y Estado "Pendiente"
- **WHEN** se busca "lucia", "MARTIN.GOMEZ", "tecnologia" o "pendiente"
- **THEN** cada término devuelve la fila cuyo texto visible lo contiene, y solo esa
- _Verificación vitest:_ `test_filter_users_by_search_matches_every_visible_text_column`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_search_ignores_accents_and_case`
  (`tests/unit/lib/usersFilter.test.ts`)

#### Scenario: un término vacío no filtra y un valor crudo del enum no matchea

- **GIVEN** la lista completa
- **WHEN** se busca `""`, `"   "` o `"active"`
- **THEN** los dos primeros devuelven todas las filas, y `"active"` devuelve solo las filas cuyo texto
  visible lo contiene (ninguna, si no hay un email o nombre que lo lleve)
- _Verificación vitest:_ `test_filter_users_by_search_with_a_blank_query_returns_every_user`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_search_never_matches_raw_enum_values`
  (`tests/unit/lib/usersFilter.test.ts`)

#### Scenario: cada columna ordena ascendente y descendente, y sin orden respeta la llegada

- **GIVEN** cuatro usuarios en orden de llegada
- **WHEN** se ordena por Nombre, Email, Acceso o Estado en cada dirección, o sin clave de orden
- **THEN** el orden sigue el texto visible en esa dirección; sin clave, el orden es exactamente el de
  llegada; los empates quedan por nombre ascendente en las dos direcciones
- _Verificación vitest:_ `test_sort_users_orders_each_column_ascending_and_descending`
  (`tests/unit/lib/usersSort.test.ts`)
- _Verificación vitest:_ `test_sort_users_null_key_keeps_the_fetch_order`
  (`tests/unit/lib/usersSort.test.ts`)
- _Verificación vitest:_ `test_sort_users_breaks_ties_by_name_ascending_in_both_directions`
  (`tests/unit/lib/usersSort.test.ts`)
- _Verificación vitest:_ `test_toggle_users_sort_cycles_asc_desc_unsorted`
  (`tests/unit/lib/usersSort.test.ts`)

#### Scenario: escribir en el buscador filtra la tabla y vuelve a la página 1

- **GIVEN** `/users` con 12 usuarios, tamaño de página 10, en la página 2
- **WHEN** el administrador escribe un término en "Buscar en todas las columnas"
- **THEN** la tabla muestra solo las filas que matchean y la paginación vuelve a la página 1
- _Verificación vitest:_ `test_users_page_search_filters_rows_and_resets_to_page_1`
  (`tests/unit/app/users-page.test.tsx`)

#### Scenario: el buscador se combina con el filtro por Acceso

- **GIVEN** `/users` con el filtro Acceso en un Área
- **WHEN** se busca un término que matchea filas de esa Área y de otra
- **THEN** solo quedan las filas que cumplen las dos condiciones
- _Verificación vitest:_ `test_users_page_search_combines_with_the_subject_filter`
  (`tests/unit/app/users-page.test.tsx`)

#### Scenario: el filtro Estado aísla "Activo", que el buscador no puede separar de "Inactivo"

- **GIVEN** usuarios Activos, uno Inactivo y uno Pendiente
- **WHEN** se busca "activo" en el buscador, y después se limpia y se elige Estado "Activo"
- **THEN** la búsqueda devuelve las filas Activas **y** la Inactiva (subcadena, a propósito), y el
  filtro Estado devuelve solo las Activas
- _Verificación vitest:_ `test_users_page_estado_activo_isolates_the_active_users`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_filter_users_by_search_activo_also_matches_inactivo_by_design`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_status_activo_isolates_active_users_only`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_status_matches_each_status_exactly`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_status_todos_returns_every_user`
  (`tests/unit/lib/usersFilter.test.ts`)

#### Scenario: Estado se combina con Acceso y con el buscador, y vuelve a la página 1

- **GIVEN** `/users` con Acceso en un Área y un término de búsqueda
- **WHEN** se elige un Estado
- **THEN** solo quedan las filas que cumplen las tres condiciones, y elegir "Todos los estados"
  devuelve las que cumplen las otras dos
- **AND** con 12 usuarios en la página 2, cambiar el Estado vuelve a la página 1 aunque la 2 siga
  existiendo
- _Verificación vitest:_ `test_users_page_estado_combines_with_acceso_and_search`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_filter_users_by_status_combines_with_subject_and_search`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_users_table_section_filters_by_status_then_paginates_the_filtered_set`
  (`tests/unit/components/UsersTableSection.test.tsx`)
- _Verificación vitest:_ `test_users_page_estado_change_resets_to_page_1`
  (`tests/unit/app/users-page.test.tsx`)

#### Scenario: el filtro Estado ofrece el conjunto cerrado con las etiquetas de la fila

- **GIVEN** `/users` con usuarios que están todos Activos
- **WHEN** se abre el filtro Estado
- **THEN** ofrece "Todos los estados", "Activo", "Pendiente" e "Inactivo", en ese orden, y elegir una
  opción avisa el valor crudo (`active`, …)
- _Verificación vitest:_ `test_users_page_estado_offers_the_closed_set_even_without_rows_in_that_state`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_user_status_filter_options_are_the_closed_set_with_the_pill_labels`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_users_filter_bar_renders_the_estado_dropdown_with_the_given_options`
  (`tests/unit/components/UsersFilterBar.test.tsx`)
- _Verificación vitest:_ `test_users_filter_bar_selecting_activo_calls_on_status_filter_change_with_active`
  (`tests/unit/components/UsersFilterBar.test.tsx`)
- _Verificación vitest:_ `test_users_filter_bar_estado_reflects_the_controlled_value`
  (`tests/unit/components/UsersFilterBar.test.tsx`)

#### Scenario: tocar un encabezado ordena la lista entera y lo anuncia con aria-sort

- **GIVEN** `/users` sin tocar
- **WHEN** el administrador toca "Nombre" una vez y después otra
- **THEN** la tabla queda por nombre ascendente con `aria-sort="ascending"` en ese `<th>`, después
  descendente con `aria-sort="descending"`, y los demás encabezados ordenables dicen `none`
- **AND** sin tocar ningún encabezado, las filas están en el orden de llegada
- _Verificación vitest:_ `test_users_page_header_click_sorts_and_sets_aria_sort`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_users_page_untouched_table_keeps_the_fetch_order`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_users_table_sets_aria_sort_only_on_sortable_columns`
  (`tests/unit/components/UsersTable.test.tsx`)

### Requirement: el-alta-de-usuario-no-promete-un-mail-que-no-se-envia

El modal "Nuevo usuario" (`NewUserModal`) MUST NOT afirmar ni sugerir que se envió un mail o una
invitación salvo que el backend informe `invitation.status="sent"`. Mientras se completa el
formulario, ningún texto MUST mencionar una invitación ni un mail. El botón de envío MUST decir "Crear
usuario", y "Creando..." mientras la creación está en curso.

Cuando la creación resuelve, el modal MUST NOT cerrarse solo: MUST mostrar un estado de éxito según
el estado de la invitación que devuelve la creación (una creación que no informa estado se trata como
`disabled`):

| `invitation.status` | Texto |
|---|---|
| `disabled` | "Usuario creado. Todavía no enviamos invitaciones por mail: avisale que ingrese con su cuenta de Google en {link}." |
| `sent` | "Usuario creado. Le enviamos una invitación a {email}." |
| `failed` | "Usuario creado, pero no pudimos enviar la invitación. Podés reenviarla desde el detalle del usuario o pasarle este link: {url}" |

`{link}`/`{url}` es la URL de la aplicación (`window.location.origin`) y `{email}` el email creado. En
los **tres** estados la URL MUST verse seleccionable como texto y el modal MUST ofrecer "Copiar link",
que escribe esa URL en el portapapeles y confirma con "Copiado"; si el portapapeles falla, MUST NOT
mostrar "Copiado" y el link sigue visible y seleccionable. MUST ofrecer "Listo", que cierra el modal.

El camino de error no cambia: el modal queda abierto con el mensaje. Un 422 `email_domain_not_allowed`
MUST mostrarse en el formulario como "Solo se pueden dar de alta mails de {dominios}.", con
`{dominios}` armado desde `allowed_domains` (dos → "a o b"), nunca escrito a mano.

Una creación que resuelve **después** de que el modal se cerró (Escape, overlay) MUST NOT mostrar el
estado de éxito al reabrirlo ni reabrirlo: la resolución se ata al intento que la originó, no al
modal. Lo mismo vale si la creación abandonada **falla**: su error MUST NOT aparecer en el formulario
reabierto, que sigue vacío y usable (hallazgo RELIABILITY-001 del review). Esto vale en los tres
estados.
(Previously: afirmaba que el sistema no envía ningún mail y mostraba un único texto de éxito, el que
hoy corresponde a `disabled`; no había error de dominio.)

#### Scenario: el botón dice lo que hace

- **GIVEN** el modal abierto
- **WHEN** se lee el botón de envío, antes y durante la creación
- **THEN** dice "Crear usuario" y después "Creando...", y ningún texto del formulario menciona una
  invitación ni un mail enviado
- _Verificación vitest:_ `test_new_user_modal_submit_button_says_crear_usuario_and_never_promises_an_invitation`
  (`tests/unit/components/NewUserModal.test.tsx`)
- _Verificación vitest:_ `test_new_user_modal_submit_shows_pending_ui_and_disables_cancelar`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: el éxito muestra el link en vez de cerrar

- **GIVEN** el formulario completo y una creación que no informa estado de invitación
- **WHEN** la creación resuelve
- **THEN** el modal sigue abierto, muestra el texto de `disabled` con la URL de la aplicación, y no llamó a
  `onOpenChange(false)`
- _Verificación vitest:_ `test_new_user_modal_success_shows_the_google_login_link_instead_of_closing`
  (`tests/unit/components/NewUserModal.test.tsx`) — test EXISTENTE, sin cambios (cubre `void` → `disabled`)

#### Scenario: cada estado de invitación tiene su texto

- **GIVEN** el formulario completo
- **WHEN** la creación resuelve con `disabled`, `sent` y `failed`
- **THEN** se ve exactamente el texto de su fila; solo `sent` dice que se envió una invitación, y en los tres la URL está visible con "Copiar link" y "Listo"
- _Verificación vitest:_ `test_new_user_modal_success_text_follows_the_invitation_status` (`tests/unit/components/NewUserModal.test.tsx`) — a crear

#### Scenario: copiar el link, con y sin portapapeles

- **GIVEN** el estado de éxito
- **WHEN** se toca "Copiar link"
- **THEN** el portapapeles recibe la URL y el botón dice "Copiado"; si el portapapeles rechaza, no
  dice "Copiado" y la URL sigue en pantalla
- _Verificación vitest:_ `test_new_user_modal_copiar_link_writes_the_url_and_says_copiado`
  (`tests/unit/components/NewUserModal.test.tsx`)
- _Verificación vitest:_ `test_new_user_modal_copy_failure_keeps_the_link_visible`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: "Listo" cierra

- **GIVEN** el estado de éxito
- **WHEN** se toca "Listo"
- **THEN** se llama `onOpenChange(false)`
- _Verificación vitest:_ `test_new_user_modal_listo_closes_the_modal`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: el rechazo por dominio se muestra en el formulario

- **GIVEN** el formulario con `persona@gmail.com`
- **WHEN** la creación responde 422 `email_domain_not_allowed` con `allowed_domains=["tekiio.com", "tekiio.com.ar"]`
- **THEN** el modal sigue en el formulario y muestra "Solo se pueden dar de alta mails de tekiio.com o tekiio.com.ar."
- _Verificación vitest:_ `test_new_user_modal_shows_the_domain_rejection_built_from_allowed_domains` (`tests/unit/components/NewUserModal.test.tsx`) — a crear

#### Scenario: un alta cortada por tiempo no invita a reintentar

- **GIVEN** el formulario completo
- **WHEN** la creación no recibe respuesta dentro de `USER_INVITATION_TIMEOUT_MS` (20 s, misma derivación que el reenvío; review RESILIENCE-001)
- **THEN** el modal sigue en el formulario y muestra "La creación tardó demasiado. Puede que el usuario se haya creado igual: revisá la lista antes de volver a intentarlo." —nunca "Intentá de nuevo"— y `["users"]` se invalida; un rechazo del servidor no invalida
- _Verificación vitest:_ `test_users_page_new_user_modal_timeout_says_the_user_may_exist_and_never_invites_a_retry` (`users-page.test.tsx`), `test_use_create_user_bounds_the_call_by_the_invitation_tier_not_the_default`, `test_use_create_user_invalidates_users_when_the_creation_times_out`, `test_use_create_user_does_not_invalidate_users_on_a_server_rejection` (`useCreateUser.test.ts`)

#### Scenario: una creación tardía no contamina el modal reabierto

- **GIVEN** una creación en curso
- **WHEN** el modal se cierra, se reabre, y recién entonces la creación resuelve
- **THEN** el modal reabierto sigue en el formulario vacío, sin estado de éxito
- _Verificación vitest:_ `test_new_user_modal_late_resolution_after_close_does_not_show_success`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: un rechazo tardío no pinta error en el modal reabierto

- **GIVEN** una creación en curso
- **WHEN** el modal se cierra, se reabre, y recién entonces la creación falla (por ejemplo, email
  duplicado)
- **THEN** el modal reabierto no muestra ningún error, sigue en el formulario vacío con "Crear
  usuario", y se puede completar de nuevo
- _Verificación vitest:_ `test_new_user_modal_late_rejection_after_close_and_reopen_shows_no_error`
  (`tests/unit/components/NewUserModal.test.tsx`)

### Requirement: el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado

`EditUserModal` MUST ofrecer, además de la sección de tipo de usuario, estas acciones según el estado
del usuario abierto:

| Estado | Sección "Invitación" | Sección "Acceso" |
|---|---|---|
| `pending` | "Reenviar invitación", **solo** si `invitations_enabled` es verdadero; si no, **oculto** (no deshabilitado) | "Eliminar usuario" y "Desactivar usuario" |
| `active` | — | "Desactivar usuario"; si es el propio usuario, oculto y en su lugar la nota "No podés desactivar tu propio usuario." |
| `inactive` | — | "Reactivar usuario" |

- **Reenviar invitación** MUST llamar sin confirmación y mostrar el resultado dentro del modal:
  "Invitación enviada a {email}." si fue `sent`; "No pudimos enviar la invitación." si fue `failed`.
- **Eliminar, Desactivar y Reactivar** MUST pasar antes por un paso de confirmación dentro del mismo
  modal; "Cancelar" MUST NOT llamar al endpoint y "Confirmar" lo llama una vez.
  - La confirmación de **Eliminar** MUST nombrar el email y MUST incluir, literal, "Si esta persona
    tiene cuenta de Google de Tekiio, igual va a poder ingresar."
  - La de **Desactivar** MUST decir "Al desactivar al usuario {email} éste perderá el acceso a la
    plataforma de forma inmediata." y "Sus datos se conservan. Podés reactivarlo cuando quieras."
  - La de **Reactivar** MUST nombrar el email.
- Una acción exitosa MUST invalidar la consulta `["users"]` y cerrar el modal; tras **Eliminar**, MUST
  NOT pedirse nada por el id borrado.
- Un error MUST dejar el modal abierto con la copia de su `code` (tabla de abajo); un error sin `code`
  conocido usa el mismo criterio genérico que la asignación de Área y Nivel. La decisión MUST tomarse
  por `problem.code`, nunca por `detail`, por `status` solo ni por headers.

| `code` | Copia |
|---|---|
| `invitation_cooldown` | "Ya enviamos una invitación hace menos de un minuto." |
| `invitation_daily_limit` | "Ya se enviaron 5 invitaciones en las últimas 24 horas." |
| `user_not_pending` | "Este usuario ya no está pendiente. Actualizá la lista." |
| `last_active_admin` | "No se puede desactivar: es el último administrador activo de la organización." |
| `self_action_forbidden` | "No podés eliminar ni desactivar tu propio usuario." |
| `user_referenced` | "No se puede eliminar este usuario. Desactivalo en su lugar." |
| `invitations_disabled` | "El envío de invitaciones no está habilitado." |
| `email_domain_not_allowed` | "Solo se pueden invitar mails de {dominios}." |

`{dominios}` se arma desde `allowed_domains`: uno → "a"; dos → "a o b"; tres o más → "a, b o c".

**Resultados viejos se descartan.** Toda acción del modal —incluido el cambio de tipo— MUST atarse
al intento que la originó: un resultado o un error que llega después de que el modal se cerró, se
reabrió o se desmontó MUST NOT cambiar su estado ni mostrar nada. Los hooks de las tres mutaciones
nuevas MUST limitarse a invalidar `["users"]` a nivel hook, sin estado de componente ni avisos. El
efecto de sesión de la autodegradación (`el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`)
no cambia.

#### Scenario: cada estado ofrece sus acciones

- **GIVEN** el modal abierto sobre un `pending`, un `active` y un `inactive`, con el envío habilitado
- **WHEN** se renderiza cada uno
- **THEN** el `pending` ofrece Reenviar, Eliminar y Desactivar; el `active`, solo Desactivar; el `inactive`, solo Reactivar
- _Verificación vitest:_ `test_edit_user_modal_offers_lifecycle_actions_by_status` (`EditUserModal.test.tsx`) — a crear

#### Scenario: con el envío apagado, Reenviar no existe

- **GIVEN** el modal sobre un `pending` con `invitations_enabled` falso
- **WHEN** se renderiza
- **THEN** no hay ningún botón "Reenviar invitación" (ni deshabilitado)
- _Verificación vitest:_ `test_edit_user_modal_hides_resend_invitation_when_invitations_are_disabled` — a crear (mutante obligatorio: quitar el ocultamiento)

#### Scenario: no se ofrece desactivarse a uno mismo

- **GIVEN** el modal abierto sobre el propio usuario, `active`
- **WHEN** se renderiza
- **THEN** no está "Desactivar usuario" y se ve "No podés desactivar tu propio usuario."
- _Verificación vitest:_ `test_edit_user_modal_hides_deactivate_for_self_with_a_note` — a crear

#### Scenario: la confirmación de Eliminar advierte que el ingreso sigue abierto

- **GIVEN** el modal sobre un `pending`
- **WHEN** se elige "Eliminar usuario" y después "Cancelar"
- **THEN** la confirmación nombró el email e incluyó "Si esta persona tiene cuenta de Google de Tekiio, igual va a poder ingresar.", y el endpoint no se llamó
- _Verificación vitest:_ `test_edit_user_modal_delete_confirmation_warns_and_cancel_does_not_call` — a crear

#### Scenario: Confirmar Desactivar llama una vez con sus textos

- **GIVEN** el modal sobre un `active`
- **WHEN** se elige "Desactivar usuario" y se confirma
- **THEN** la confirmación mostró los dos textos de desactivación y la mutación se llamó una vez con `deactivated: true`
- _Verificación vitest:_ `test_edit_user_modal_deactivate_confirmation_calls_once_with_deactivated_true` — a crear

#### Scenario: Reactivar llama con deactivated false

- **GIVEN** el modal sobre un `inactive`
- **WHEN** se elige "Reactivar usuario" y se confirma
- **THEN** la mutación se llamó una vez con `deactivated: false`
- _Verificación vitest:_ `test_edit_user_modal_reactivate_calls_once_with_deactivated_false` — a crear

#### Scenario: tras eliminar, el modal se cierra sin pedir el id borrado

- **GIVEN** la pantalla de Usuarios con el modal sobre un `pending`
- **WHEN** se confirma Eliminar y la respuesta es 204
- **THEN** el modal se cierra, `["users"]` se invalida y no hay ninguna petición por ese id
- _Verificación vitest:_ `test_users_page_delete_closes_the_modal_without_refetching_the_deleted_id` (`users-page.test.tsx`) — a crear

#### Scenario: el resultado del reenvío se muestra en el modal

- **GIVEN** el modal sobre un `pending` con el envío habilitado
- **WHEN** se toca "Reenviar invitación" y la respuesta es `sent` y, en otro caso, `failed`
- **THEN** se ve "Invitación enviada a {email}." o "No pudimos enviar la invitación.", sin confirmación previa
- _Verificación vitest:_ `test_edit_user_modal_resend_shows_the_sent_or_failed_result_inline` — a crear

#### Scenario: un 429 se explica por su code

- **GIVEN** el modal sobre un `pending`
- **WHEN** el reenvío responde 429 con `invitation_cooldown` y, en otro caso, `invitation_daily_limit`
- **THEN** el modal sigue abierto con la copia de cada `code`
- _Verificación vitest:_ `test_user_action_error_maps_each_code_to_its_copy` (`tests/unit/lib/users/userActionErrors.test.ts`) — a crear; y `test_edit_user_modal_resend_429_shows_the_copy_of_its_code` — a crear

#### Scenario: la lista de dominios se arma con "o"

- **GIVEN** `allowed_domains` con uno, dos y tres dominios
- **WHEN** se arma la copia de `email_domain_not_allowed`
- **THEN** "a", "a o b" y "a, b o c" respectivamente
- _Verificación vitest:_ `test_user_action_error_joins_allowed_domains_with_o` — a crear

#### Scenario: un reenvío cortado por tiempo no invita a reintentar

- **GIVEN** el modal sobre un `pending` con el envío habilitado
- **WHEN** "Reenviar invitación" no recibe respuesta dentro de `USER_INVITATION_TIMEOUT_MS` (20 s: el techo de 8 s de SES del servidor más el presupuesto por defecto de 10 s y 2 s de margen; review RESILIENCE-001)
- **THEN** el modal muestra "El reenvío tardó demasiado. Puede que la invitación se haya enviado igual: revisá el detalle del usuario antes de reintentar." —nunca "Intentá de nuevo"— y `["users"]` se invalida; un rechazo del servidor (429, 409, 422) no invalida
- _Verificación vitest:_ `test_users_page_resend_timeout_says_the_invitation_may_have_left_and_never_invites_a_retry` (`users-page.test.tsx`), `test_use_resend_invitation_bounds_the_call_by_the_invitation_tier_not_the_default`, `test_use_resend_invitation_invalidates_users_when_the_resend_times_out`, `test_use_resend_invitation_does_not_invalidate_users_on_a_server_rejection` (`useResendInvitation.test.ts`), `test_user_action_timeout_copy_never_invites_a_retry_and_says_what_to_check`, `test_user_action_timeout_copy_is_null_for_anything_that_is_not_a_timeout` (`userActionErrors.test.ts`)

#### Scenario: un resultado tardío no toca el modal reabierto

- **GIVEN** una eliminación, una desactivación o un reenvío en curso
- **WHEN** el modal se cierra, se reabre sobre otro usuario, y recién entonces la acción resuelve o falla
- **THEN** el modal reabierto no muestra resultado, error ni confirmación de la acción vieja
- _Verificación vitest:_ `test_edit_user_modal_late_action_result_after_close_does_not_touch_the_reopened_modal` — a crear (mutante obligatorio: quitar el chequeo del intento)

#### Scenario: una asignación de acceso tardía no toca el modal reabierto

- **GIVEN** una asignación de área y nivel ("Guardar") en curso sobre un `pending`
- **WHEN** el modal se cierra, se reabre sobre otro usuario, y recién entonces el guardado resuelve o falla
- **THEN** el modal reabierto no se cierra ni muestra la alerta del guardado viejo, y sigue usable
- _Verificación vitest:_ `test_edit_user_modal_late_subject_assignment_after_close_does_not_touch_the_reopened_modal` (`EditUserModal.test.tsx`) — agregado por la mutación final (7.4): el test del escenario anterior no recorría `handleSubmit`

#### Scenario: los hooks nuevos solo invalidan la lista

- **GIVEN** cada uno de los tres hooks nuevos, con el componente ya desmontado
- **WHEN** la mutación resuelve con éxito
- **THEN** se invalida `["users"]` y no se llama ningún setter ni aviso; método, ruta y cuerpo son los de cada endpoint
- _Verificación vitest:_ `test_use_delete_user_deletes_the_user_route_and_only_invalidates_users`, `test_use_set_user_deactivation_puts_the_deactivation_route_and_only_invalidates_users`, `test_use_resend_invitation_posts_the_invitation_route_and_only_invalidates_users` — a crear

### Requirement: el-modal-de-usuario-edita-el-nombre-con-su-propio-guardado

`EditUserModal` MUST ofrecer una sección "Nombre" con un campo de texto (el primitivo `TextField`)
inicializado con el `display_name` del usuario abierto, de 200 caracteres como máximo, y un botón
propio **"Guardar nombre"**, que llama a `PUT /users/{user_id}/display-name` con el valor recortado.

- La sección MUST estar disponible para todo estado (`pending`, `active`, `inactive`), para un objetivo
  administrador y para el propio usuario.
- "Guardar nombre" MUST estar **deshabilitado** cuando el valor recortado está vacío o es idéntico al
  `display_name` vigente.
- La sección MUST ser **independiente del formulario del sujeto**: editar el nombre MUST NOT habilitar
  "Guardar cambios", MUST NOT contar como cambio sin guardar para `hasUnsavedChanges`
  (`lib/users/userEditDirtyCheck.ts`) y "Guardar cambios" MUST NOT enviar el nombre. Un nombre editado
  y no guardado se descarta al cerrar el modal (hoy el modal no pide confirmación de descarte para
  ningún campo; este cambio no la agrega).
- **Éxito:** el modal MUST quedar **abierto**, mostrar "Nombre actualizado.", mostrar el nombre nuevo
  en su encabezado y tomarlo como el vigente (el botón vuelve a deshabilitarse). El estado del
  formulario del sujeto MUST NOT cambiar.
- **Error:** el modal MUST quedar abierto, conservar el valor escrito y mostrar el error dentro de la
  sección "Nombre" (`role="alert"`), con el mismo criterio genérico que la asignación de Área y Nivel:
  ninguna respuesta de la ruta lleva `code`.
- **Resultados viejos se descartan:** un resultado o un error que llega después de que el modal se
  cerró, se reabrió o se desmontó MUST NOT cambiar su estado ni mostrar nada.
- La copia de usuario MUST ir en voseo.

**Hook `useRenameUser`.** Su `onSuccess` MUST declararse **a nivel hook**, nunca por llamada, porque
debe sobrevivir al desmontaje, y MUST limitarse a dos efectos sin estado de componente ni avisos:
invalidar `["users"]` y, **solo si el renombrado es el propio llamante** (`claims.sub`, leído del store
al resolver, no capturado al lanzar), escribir el `display_name` de la **respuesta del `PUT`**
(`UserManagementItem`) como nombre de la sesión, para que el topbar y el saludo muestren el nombre
nuevo. Esa escritura MUST hacerse con una acción del store que cambia **solo** `claims.name` y nunca
el estado de autenticación (ni `status`, ni el token, ni el resto de `claims`), y MUST NOT hacer una
segunda petición de red (no relee `GET /me`): no agrega ningún modo de falla nuevo. Si el `PUT` falla,
la sesión no cambia. El renombre de **otro** usuario MUST NOT tocar el nombre de la sesión. Como el
efecto es de la sesión —que pertenece a la aplicación, no al modal—, MUST aplicarse aun si el modal o
la pantalla que lanzó la mutación ya se desmontó.

#### Scenario: la sección arranca con el nombre vigente y el botón deshabilitado

- **GIVEN** el modal abierto sobre un `pending`, un `active`, un `inactive` y un administrador
- **WHEN** se renderiza cada uno
- **THEN** cada uno muestra la sección "Nombre" con su `display_name`, un máximo de 200 caracteres y "Guardar nombre" deshabilitado
- _Verificación vitest:_ `test_edit_user_modal_name_section_starts_with_the_current_name_and_save_disabled` (`tests/unit/components/EditUserModal.test.tsx`)

#### Scenario: un valor vacío o igual al vigente no se puede guardar

- **GIVEN** el modal sobre un usuario llamado "Ana"
- **WHEN** el campo queda en `"   "` y, en otro caso, en `"  Ana  "`
- **THEN** "Guardar nombre" sigue deshabilitado en los dos
- _Verificación vitest:_ `test_edit_user_modal_save_name_is_disabled_for_a_blank_or_unchanged_trimmed_value` (`tests/unit/components/EditUserModal.test.tsx`) (mutante obligatorio: comparar sin recortar)

#### Scenario: guardar el nombre llama una vez con el valor recortado

- **GIVEN** el modal sobre un usuario llamado "Ana"
- **WHEN** se escribe `"  Ana María  "` y se toca "Guardar nombre"
- **THEN** el renombre se llama una vez con `"Ana María"` y la asignación de sujeto no se llama
- _Verificación vitest:_ `test_edit_user_modal_save_name_calls_rename_once_with_the_trimmed_value` (`tests/unit/components/EditUserModal.test.tsx`)

#### Scenario: editar el nombre no ensucia el formulario del sujeto

- **GIVEN** el modal sobre un Miembro con el formulario del sujeto sin cambios
- **WHEN** se edita el nombre sin guardarlo
- **THEN** "Guardar cambios" sigue deshabilitado y `hasUnsavedChanges` sigue en falso
- _Verificación vitest:_ `test_edit_user_modal_name_edits_do_not_count_as_unsaved_subject_changes` (`tests/unit/components/EditUserModal.test.tsx`) (mutante obligatorio: incluir el nombre en `hasUnsavedChanges`)

#### Scenario: un guardado exitoso deja el modal abierto con el nombre nuevo

- **GIVEN** el modal sobre "Ana" con un cambio de Nivel sin guardar
- **WHEN** se guarda el nombre "Ana María" y la ruta responde 200
- **THEN** el modal sigue abierto, se ve "Nombre actualizado.", el encabezado dice "Ana María", "Guardar nombre" vuelve a deshabilitarse y el cambio de Nivel sigue sin guardar
- _Verificación vitest:_ `test_edit_user_modal_rename_success_keeps_the_modal_open_with_the_new_name` (`tests/unit/components/EditUserModal.test.tsx`)

#### Scenario: un error se muestra dentro del modal

- **GIVEN** el modal sobre un usuario
- **WHEN** el guardado del nombre falla con 404 y, en otro caso, con 422
- **THEN** el modal sigue abierto, el campo conserva lo escrito y la sección "Nombre" muestra el error con `role="alert"`
- _Verificación vitest:_ `test_edit_user_modal_rename_error_stays_inside_the_modal` (`tests/unit/components/EditUserModal.test.tsx`)

#### Scenario: un renombre tardío no toca el modal reabierto

- **GIVEN** un guardado del nombre en curso
- **WHEN** el modal se cierra, se reabre sobre otro usuario, y recién entonces el guardado resuelve o falla
- **THEN** el modal reabierto no muestra "Nombre actualizado.", ni el error, ni el nombre viejo en su encabezado
- _Verificación vitest:_ `test_edit_user_modal_late_rename_after_close_does_not_touch_the_reopened_modal` (`tests/unit/components/EditUserModal.test.tsx`) (mutante obligatorio: quitar el chequeo del intento)

#### Scenario: el hook pone la ruta e invalida la lista, y el renombre de otro no toca la sesión

- **GIVEN** `useRenameUser` con una sesión `authed` de nombre "Admin" y el componente ya desmontado
- **WHEN** la mutación resuelve con éxito para **otro** usuario
- **THEN** se hizo `PUT /users/{id}/display-name` con `{"display_name": …}`, se invalida `["users"]`, no se hace ninguna otra petición, el nombre de la sesión sigue siendo "Admin" y no se llama ningún setter de componente ni aviso
- _Verificación vitest:_ `test_use_rename_user_puts_the_display_name_route_and_invalidates_users` (`tests/unit/lib/api/useRenameUser.test.ts`) (mutante obligatorio: aplicar el nombre a la sesión sin comparar con `claims.sub`)

#### Scenario: renombrarse a uno mismo actualiza el nombre de la sesión desde la respuesta, aun desmontado

- **GIVEN** una sesión `authed` cuyo `claims.sub` es el id renombrado, y el modal que lanzó la mutación ya desmontado
- **WHEN** la mutación resuelve con éxito y la respuesta trae `display_name: "Ana María"`
- **THEN** el nombre de la sesión pasa a ser "Ana María" (el de la respuesta), se hizo una sola petición (el `PUT`), el token y el resto de `claims` no cambian y el estado nunca deja de ser `authed`
- _Verificación vitest:_ `test_use_rename_user_sets_the_session_name_from_the_response_only_for_the_caller` (`tests/unit/lib/api/useRenameUser.test.ts`) (mutante obligatorio: quitar la comparación con `claims.sub`)

#### Scenario: un renombre propio que falla no cambia la sesión

- **GIVEN** una sesión `authed` del propio renombrado
- **WHEN** el `PUT` falla
- **THEN** la sesión sigue `authed`, con su token y el nombre anterior
- _Verificación vitest:_ `test_use_rename_user_failure_leaves_the_session_untouched` (`tests/unit/lib/api/useRenameUser.test.ts`)

#### Scenario: la acción del store cambia solo el nombre

- **GIVEN** una sesión `authed`
- **WHEN** se llama a la acción que fija el nombre de la sesión
- **THEN** cambia `claims.name` y nada más: `status` sigue `authed` sin pasar por `resolving`, y el token y el resto de `claims` quedan iguales; sin sesión (`anon`) la acción no hace nada
- _Verificación vitest:_ `test_set_session_name_changes_only_the_name_and_never_the_auth_status` (`tests/unit/stores/authStore.test.ts`)

#### Scenario: la pantalla conecta el renombre real

- **GIVEN** la pantalla de Usuarios con el modal abierto sobre una fila
- **WHEN** se guarda un nombre nuevo y la respuesta es 200
- **THEN** se hizo la petición `PUT` a la ruta del renombre y, tras la invalidación, la fila de la tabla muestra el nombre nuevo
- _Verificación vitest:_ `test_users_page_rename_updates_the_row_after_invalidation` (`tests/unit/app/users-page.test.tsx`)

### Requirement: la-fila-de-un-pending-muestra-el-estado-de-su-invitacion

En la tabla de `/users`, debajo del `UserStatusPill`, la fila de un usuario `pending` MUST mostrar una
línea secundaria con el estado de su invitación:

- `invitation.last_error` no nulo → "Invitación no enviada".
- si no, `invitation.last_sent_at` no nulo → "Invitación enviada el {dd/mm}" (fecha local).
- ninguno de los dos → nada.

Un usuario que no está `pending` MUST NOT mostrar la línea. La línea es informativa: MUST NOT entrar
al buscador ni al orden de la columna Estado, que siguen usando solo la etiqueta del estado
(`la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo`).

#### Scenario: la línea sigue la precedencia error, envío, nada

- **GIVEN** tres `pending`: uno con `last_error`, uno solo con `last_sent_at` del 05/10, uno sin envíos; y un `active`
- **WHEN** se renderiza la tabla
- **THEN** se ven "Invitación no enviada", "Invitación enviada el 05/10", nada, y nada para el `active`
- _Verificación vitest:_ `test_user_table_row_shows_the_invitation_state_under_the_status_pill_only_for_pending` (`UserTableRow.test.tsx`) — a crear

#### Scenario: la fecha de envío es la local de quien mira

- **GIVEN** un `pending` con `last_sent_at` en `2026-10-06T01:00:00Z`, otro en `2026-10-05T20:00:00Z` y otro en `2026-11-01T01:00:00Z`
- **WHEN** se arma la línea en las zonas `UTC`, `America/Argentina/Buenos_Aires` y `Asia/Tokyo`
- **THEN** la fecha es la del calendario LOCAL: en Buenos Aires "05/10", "05/10" y "31/10"; en Tokio "06/10", "06/10" y "01/11"; en UTC "06/10", "05/10" y "01/11" (review RELIABILITY-003)
- _Verificación vitest:_ `test_invitation_line_uses_the_viewer_local_date` (`tests/unit/lib/users/invitationLine.test.ts`; cada caso fija `process.env.TZ` y afirma su offset antes de aseverar; mutantes: `getDate`→`getUTCDate`, `getMonth`→`getUTCMonth`)

#### Scenario: buscar el texto de la invitación no filtra filas

- **GIVEN** un `pending` con "Invitación no enviada"
- **WHEN** se busca "no enviada"
- **THEN** la fila no matchea por esa línea
- _Verificación vitest:_ `test_filter_users_by_search_ignores_the_invitation_line` (`tests/unit/lib/usersFilter.test.ts`) — a crear
