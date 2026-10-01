# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Cambio: `chat-shell-unificado` (carril Chico: sin
migración, sin capability nueva, sin auth/RLS). Origen: QA del deploy de dev, decisiones del
usuario del 2026-10-01.

**Qué pierde el usuario que hoy tiene.** Los tres chips de seguimiento bajo cada respuesta. No
salían de la conversación: eran un conjunto fijo (tres preguntas sobre "conciliación bancaria"
copiadas de Figma) que aparecía igual bajo cualquier respuesta, y el propio código lo admitía. Ni
`QueryResponse` ni `ConversationTurn` traen un campo de sugerencias (el único `suggestions` del
contrato es de `ValidateResponse`, `POST /validate/test-case`), así que no hay nada real que mostrar.
Los chips del **estado vacío** (`support-agent-answer-experience §empty-state-renders-icon-copy-and-suggestion-chips`)
se conservan: son puntos de entrada intencionales, no seguimientos.

- **ADDED** `la-pregunta-de-cada-turno-queda-fija-mientras-se-lee-su-respuesta`.
- **MODIFIED** `chat-contrato-visual-del-rebrand` (sin follow-ups).
- **MODIFIED** `chat-composer-drops-new-chat-button` (referencia al requirement retirado).

`support-agent-answer-experience` no se toca: ningún requirement suyo norma los chips posteriores a
una respuesta (sólo los nombra en su tabla de archivos afectados y en un comando de verificación).

## ADDED Requirements

### Requirement: la-pregunta-de-cada-turno-queda-fija-mientras-se-lee-su-respuesta

En la transcripción de `ChatPanel`, cada turno (pregunta + lo que la responde: la respuesta, el
reintento de un turno fallido o la fila "Procesando" de una pregunta en vuelo) MUST renderizar
dentro de su propio contenedor, y la pregunta MUST quedar **fija en el borde superior de la
transcripción** mientras el lector está dentro de ese turno; al entrar en el turno siguiente, la
pregunta fija MUST pasar a ser la de ese turno. El fijado MUST ser CSS y MUST NOT depender de
listeners de scroll: una **barra fijada** `position: sticky; top: 0` dentro de una **pista
superpuesta** (`absolute inset-0`) que abarca el turno y es su bloque contenedor, de modo que el
borde inferior del propio turno la libera.

- **Superpuesta, sin ocupar lugar en el flujo.** Fijar o liberar un turno MUST NOT cambiar nada del
  flujo de la transcripción: la burbuja de la pregunta en el flujo MUST ser siempre el mismo
  elemento, con las mismas clases y el texto completo, y la barra fijada MUST montarse dentro de la
  pista absoluta, marcada `[overflow-anchor:none]`. (Antes la propia fila sticky se recortaba al
  fijarse; ese cambio de alto en el flujo disparaba el scroll anchoring de Chromium, que volvía a
  exponer el centinela y la liberaba, en un bucle en cada frame sin ninguna entrada.)
- **Respaldo opaco.** La barra fijada MUST ocupar el ancho de la transcripción con el fondo de la
  página (`bg-background`) y la burbuja compacta alineada a la derecha, por encima del contenido
  del turno (`z-10`), de modo que el texto de la respuesta nunca se vea a través. La pista es
  `pointer-events-none`: sólo la barra recibe el puntero. Los popovers y tooltips (portaleados)
  quedan por encima.
- **Estado "fijada".** MUST detectarse con un `IntersectionObserver` sobre un centinela en el
  borde superior del turno, con la transcripción como raíz: la pregunta está fijada cuando el
  centinela salió de la raíz **por arriba** (no intersecta y su borde está sobre el de la raíz). Un
  turno debajo del viewport no está fijado; sin `IntersectionObserver` ningún turno se fija.
- **Preguntas largas.** La burbuja compacta de la barra MUST recortarse a dos líneas
  (`line-clamp-2`); la del flujo MUST mostrar siempre el texto completo.
- **Volver al inicio.** La burbuja compacta MUST ser un `<button>` con nombre accesible
  `Ir al inicio de la consulta: {pregunta}`, operable con teclado, que desplaza **sólo la
  transcripción** (`Element.scrollTo`, nunca `scrollIntoView`) hasta el inicio de ese turno —
  suave, o instantáneo con `prefers-reduced-motion: reduce`— y mueve el foco al turno. Sin fijar no
  hay barra ni botón.
- **Foco.** Si el turno se libera por cualquier camino (el click, PageUp, flechas, el
  desplazamiento automático, un turno de arriba que cambia de alto) mientras el foco está dentro de
  la barra, el foco MUST pasar al turno antes de que la barra se desmonte, nunca caer a `<body>`;
  un foco fuera de la barra MUST NOT moverse.
- **Sin duplicar.** El texto de la pregunta MUST existir una sola vez en el DOM (la burbuja del
  flujo): la barra lo pinta con contenido generado por CSS (`attr(data-question)`) sobre un `span`
  `aria-hidden`, y lo anuncia por su nombre accesible, de modo que ni la búsqueda en la página ni
  un lector de pantalla lo encuentran dos veces.
- **Un solo scroller.** Ni el turno, ni la fila, ni la pista MUST scrollear: la transcripción sigue
  siendo el único scroller (`frontend-app-shell §el-chat-tiene-un-solo-scroller`), y el
  desplazamiento al final ante una respuesta nueva no cambia.

#### Scenario: cada turno superpone su pregunta fijada sin ocupar lugar en el flujo

- **GIVEN** `ChatPanel` con una conversación de dos turnos
- **WHEN** se inspecciona la transcripción
- **THEN** cada pregunta aparece una sola vez, en una fila `flex justify-end` no sticky cuyo padre
  es el contenedor de su turno, hijo directo de la transcripción, que contiene su respuesta y no la
  del otro turno; el turno tiene como hijo una pista `pointer-events-none absolute inset-0 z-10
  [overflow-anchor:none]`; ni el turno, ni la fila, ni la pista scrollean
- _Verificación vitest:_ `test_each_turn_overlays_its_pinned_question_without_taking_in_flow_space`
  (`ChatPanel.test.tsx`)

#### Scenario: sin fijar, la pregunta es texto completo

- **GIVEN** el centinela del turno dentro de la transcripción
- **WHEN** se inspecciona la burbuja
- **THEN** no es un botón, no lleva `line-clamp-2` y no hay barra fijada
- _Verificación vitest:_ `test_an_unstuck_question_is_plain_text_shown_in_full`

#### Scenario: un turno debajo del viewport no queda fijado

- **GIVEN** el centinela de un turno no intersecta porque está **debajo** de la transcripción
- **WHEN** llega la observación
- **THEN** no hay barra fijada ni botón
- _Verificación vitest:_ `test_a_sentinel_below_the_viewport_does_not_stick_the_question`

#### Scenario: fijado, el turno muestra una barra opaca con la pregunta recortada a dos líneas

- **GIVEN** el centinela del turno salió de la transcripción por arriba
- **WHEN** llega la observación
- **THEN** la pista del turno contiene una barra `pointer-events-auto sticky top-0 bg-background
  justify-end` con un botón nombrado con la pregunta cuyo contenido `line-clamp-2` la pinta desde
  `data-question` y es `aria-hidden`; el texto sigue una sola vez en el DOM, el otro turno no tiene
  barra, y volver a entrar el centinela la retira
- **AND** el observador usa la transcripción como raíz
- _Verificación vitest:_ `test_a_stuck_turn_shows_an_opaque_pinned_bar_with_its_question_clamped_to_two_lines`

#### Scenario: fijar el turno no cambia la burbuja del flujo

- **GIVEN** la burbuja de un turno sin fijar
- **WHEN** el turno se fija y después se libera
- **THEN** la burbuja es el mismo elemento, con la misma etiqueta y las mismas clases (sin
  `line-clamp-2`), y su fila conserva sus clases
- _Verificación vitest:_ `test_the_in_flow_bubble_never_changes_when_the_turn_sticks`

#### Scenario: el nombre accesible de la barra lleva su propia pregunta

- **GIVEN** el turno dos fijado
- **WHEN** se busca el botón de la barra por rol
- **THEN** su nombre accesible es `Ir al inicio de la consulta: pregunta fijada dos`, y no existe uno
  con la pregunta del otro turno
- _Verificación vitest:_ `test_the_pinned_bar_accessible_name_carries_its_own_question`

#### Scenario: el botón lleva al inicio del turno

- **GIVEN** la pregunta fijada de un turno
- **WHEN** se hace click (o Enter con el foco en ella)
- **THEN** la transcripción recibe `scrollTo({ top: <inicio del turno>, behavior: "smooth" })` —o
  `"auto"` con `prefers-reduced-motion: reduce`— y el foco pasa al turno
- _Verificación vitest:_ `test_clicking_the_stuck_question_scrolls_the_transcript_to_its_turn_start`,
  `test_the_stuck_question_is_keyboard_operable_and_honours_reduced_motion`

#### Scenario: liberar el turno con el foco en la barra no pierde el foco

- **GIVEN** el botón de la barra fijada con el foco
- **WHEN** el turno se libera sin pasar por el click
- **THEN** la barra desaparece y el foco está en el turno; con el foco en el composer, el foco no
  se mueve
- _Verificación vitest:_ `test_unsticking_while_the_pinned_bar_has_focus_moves_focus_to_the_turn`,
  `test_unsticking_never_steals_focus_from_outside_the_pinned_bar`

#### Scenario: la pregunta en vuelo también se fija

- **GIVEN** una pregunta enviada y todavía sin respuesta
- **WHEN** se inspecciona su turno y su centinela sale por arriba
- **THEN** el turno contiene el spinner y la pista superpuesta, y muestra el botón de la barra
  nombrado con la pregunta en vuelo
- _Verificación vitest:_ `test_the_pending_question_is_pinned_like_any_other_turn`

#### Scenario: en un navegador real la pregunta queda pegada al borde y cambia al siguiente turno

- **GIVEN** `/chat/conv-pin-001` en 1280×720 con cuatro turnos más altos que la transcripción
- **WHEN** se desplaza la transcripción 300px dentro del turno 2, y después dentro del turno 3
- **THEN** el borde superior de la barra fijada del turno 2 coincide con el de la transcripción
  (±1px), su botón está recortado, la barra pinta un fondo no transparente del ancho de la
  transcripción; dentro del turno 3 la que coincide es la del turno 3 y la del turno 2 quedó por
  encima; el documento y el `<main>` no se movieron
- _Verificación Playwright:_ `test_the_question_of_the_turn_being_read_is_pinned_to_the_top_of_the_transcript`
  (`tests/e2e/chat-pinned-question.spec.ts`)

#### Scenario: el final del propio turno empuja la barra fijada

- **GIVEN** la transcripción con sólo 20px del turno 2 bajo su borde superior
- **WHEN** se mide la barra fijada del turno 2
- **THEN** su borde inferior no pasa del borde inferior del turno (±1px) y su borde superior quedó
  por encima del de la transcripción: no se superpone al comienzo del turno 3
- _Verificación Playwright:_ `test_the_pinned_bar_is_pushed_away_by_the_end_of_its_own_turn`

#### Scenario: click en la pregunta fijada vuelve al inicio del turno en el navegador

- **GIVEN** la transcripción 400px dentro del turno 2
- **WHEN** se hace click en el botón de la barra fijada
- **THEN** el borde superior del turno coincide con el de la transcripción (±1px), la barra
  desaparece y el turno tiene el foco
- _Verificación Playwright:_ `test_clicking_the_pinned_question_returns_to_the_start_of_its_turn`

#### Scenario: una pregunta larga en reposo dentro de la banda del recorte no oscila

- **GIVEN** `/chat/conv-osc-001` en 1280×720 con una pregunta de nueve líneas (más de 120px más
  alta que dos líneas) en el turno 2, sin fijar
- **WHEN** la transcripción salta a 8px, 60px y `delta − 8`px por debajo del inicio del turno y no
  recibe ninguna entrada durante 1500ms
- **THEN** el estado fijado cambia como mucho una vez, termina fijado, y el `scrollTop` queda quieto
  (±1px) pasados los primeros 500ms; la burbuja compacta mide más de 120px menos que la del flujo
- _Verificación Playwright:_ `test_a_long_pinned_question_does_not_oscillate_when_the_scroller_rests_inside_the_clamp_band`
  (`tests/e2e/chat-pinned-question-no-oscillation.spec.ts`; rojo medido con la burbuja del flujo
  recortada al fijarse: 91 transiciones en 1500ms)

## MODIFIED Requirements

### Requirement: chat-contrato-visual-del-rebrand

El composer MUST ser un campo outlined de 50px de alto, radio 4, con el placeholder al 50% de
opacidad, y un botón `Enviar` de 102×48 y radio 12; deshabilitado, el botón MUST pintar la state
layer On Surface al 10% con el contenido al 38%. La affordance `Fundamentado en N fuentes` MUST
llevar ícono `manage_search` de 20, texto 14 Medium en color Secondary y chevron. Los controles de
feedback MUST ser íconos de 20 separados 16. Debajo de una respuesta MUST NOT renderizarse chips de
seguimiento mientras el contrato no traiga sugerencias generadas para esa conversación. Ninguna de
estas reglas cambia el comportamiento normado del composer ni de las respuestas.

(Previously, `chat-shell-unificado`: decía *"Los follow-ups MUST usar el mismo estilo de chip de
sugerencia del estado vacío (`support-agent-answer-experience`)"*, sobre un conjunto fijo de tres
preguntas que se mostraba bajo toda respuesta sin derivarse de la conversación.)

#### Scenario: el botón Enviar deshabilitado usa la state layer, no opacidad del botón entero

- **GIVEN** `ChatComposer` con la pregunta vacía
- **WHEN** se inspecciona el botón
- **THEN** está deshabilitado, su texto es `Enviar`, y su fondo es la state layer On Surface al 10%
- _Verificación vitest:_ `test_disabled_send_button_uses_on_surface_state_layer` (`ChatComposer.test.tsx`)

#### Scenario: la affordance de fuentes usa el color Secondary

- **GIVEN** una respuesta con 3 fuentes
- **WHEN** se inspecciona `Fundamentado en 3 fuentes`
- **THEN** lleva `text-accent` (rol Secondary) y conserva su comportamiento de abrir el drawer
- _Verificación vitest:_ `test_fundamentado_affordance_uses_secondary_color` (`MessageBubble.test.tsx`)

#### Scenario: una respuesta no muestra chips de seguimiento fijos

- **GIVEN** `ChatPanel` con una pregunta respondida
- **WHEN** se inspecciona la transcripción
- **THEN** la respuesta está en el DOM y no hay ninguno de los tres textos fijos de "conciliación
  bancaria" ni ningún botón con forma de chip (`rounded-[20px]`) en la transcripción
- _Verificación vitest:_ `test_an_answered_turn_renders_no_static_follow_up_chips` (`ChatPanel.test.tsx`;
  reemplaza a `test_follow_up_chips_use_captured_design_copy_not_the_t3_09_placeholder`, que fijaba
  la copia de los chips retirados)

### Requirement: chat-composer-drops-new-chat-button (agregado por `figma-conversation-chrome`)

`ChatComposer` MUST NOT renderizar un control "＋ Nuevo chat". La acción equivalente es
`+ Nueva consulta` en el sidebar (`sidebar-consultas-shell`, `frontend-app-shell`), alcanzada vía
`/chat?new=1`.

(Previously, `chat-shell-unificado`: la referencia era
`sidebar-agente-de-soporte-variant-renders-conversation-list`, retirado con la variante de `/chat`.)

#### Scenario: ChatComposer no renderiza control de nuevo chat

- GIVEN `ChatComposer` renderizado con cualquier prop
- WHEN el DOM es inspeccionado
- THEN no existe ningún elemento con el nombre accesible o texto "＋ Nuevo chat"
- _Verificación vitest:_ `test_chat_composer_does_not_render_new_chat_button`
