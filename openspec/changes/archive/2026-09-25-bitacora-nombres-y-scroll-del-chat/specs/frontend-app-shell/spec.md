# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`.

Grep de `scroll`, `scrollIntoView`, `overflow-y` y "único scroller" en `openspec/specs/`: el único
texto normativo sobre el modelo de scroll es
`la-barra-de-scroll-del-area-de-contenido-queda-en-el-borde-de-la-ventana` (`:774-778`), que dice
que el `<main>` es "el único scroller". Las rutas de chat ya lo contradecían (su transcripción tiene
`overflow-y-auto` propio desde que se quitó `min-h-screen`), así que:

- **MODIFIED** ese requirement: declara la excepción de las páginas **acotadas** con `h-full`. Se copia entero.
- **ADDED** `el-chat-tiene-un-solo-scroller`: el comportamiento del chat, con su verificación geométrica.

## ADDED Requirements

### Requirement: el-chat-tiene-un-solo-scroller

En `/chat` y `/chat/[conversationId]` MUST existir **un solo** elemento que scrollea: la
**transcripción** de `ChatPanel` (mensajes, estados de carga y error, y el ancla del final). El
compositor MUST quedar **fuera** de la transcripción, siempre visible debajo de ella, y el
encabezado de la página (selector de colección) MUST quedar fijo arriba. **Ni el documento ni el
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
- _Verificación vitest:_ `test_chat_panel_scrolls_its_transcript_without_scroll_into_view` — **a crear** (`ChatPanel.test.tsx`)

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
- _Verificación vitest:_ `test_project_assistant_panel_content_starts_at_the_top_when_it_overflows` — **a crear** (textual: jsdom no calcula layout)

## MODIFIED Requirements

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
- _Verificación vitest:_ `test_gutter_detector_catches_a_page_root_component_that_redeclares_the_gutter` — **a crear**
  (anti-vacuidad: sin él, un guard que no encuentra los componentes pasa siempre. Evidencia de
  mutación exigida: reintroducir `p-8` en cada uno y confirmar el rojo)

#### Scenario: el gutter del contenido vive en el scroller, no en su contenedor

- **GIVEN** el layout del shell renderizado
- **WHEN** se inspecciona qué elemento declara el gutter lateral de 24px
- **THEN** lo declara el `<main>` scroller, su contenedor no declara padding lateral, y el
  encabezado declara su propio margen horizontal de 24px
- _Verificación vitest:_ `test_the_content_gutter_lives_on_the_scroller_not_on_its_container` — **a crear**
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
