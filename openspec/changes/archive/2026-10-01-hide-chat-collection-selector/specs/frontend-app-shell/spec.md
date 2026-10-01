# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`. Cambio: `hide-chat-collection-selector`.

La barra superior de `/project-assistant` mostraba "Proyecto: {nombre}" (`ProjectTitleClient`,
variante de navbar "tipo=solo proyecto", lote B.8 de `figma-migration-ledger.json`), con el nombre
de la colección activa del chat. Se retira junto con el componente y su test:

- nombraba una colección que no cambia nada en esa pantalla: `ProjectAssistantPanel` es un mock,
  sin llamadas a la API;
- el único control que podía cambiarla era el selector "Colección" del chat, que este cambio
  retira (`chat-query §el-chat-no-ofrece-ningun-control-de-coleccion`), así que el rótulo quedaba
  clavado en la primera colección — o ausente si la pestaña nunca pasó por el chat.

Ningún requirement vigente nombraba `ProjectTitleClient` ni la variante "tipo=solo proyecto", así
que no hay MUST que retirar; se agrega el inverso para que no vuelva por accidente.

`roleLabel` sigue recibiendo `activeCollectionId` y lo ignora por diseño (ver
`§navbar-replaces-legacy-header`); no cambia.

Además, `§el-chat-tiene-un-solo-scroller` describía el encabezado del chat como "(selector de
colección)"; pasa a nombrar el selector "Área de consulta".

## ADDED Requirements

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

## MODIFIED Requirements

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
