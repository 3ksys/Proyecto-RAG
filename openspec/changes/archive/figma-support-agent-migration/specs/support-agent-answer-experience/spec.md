# support-agent-answer-experience Specification

## Purpose

Convertir el estado "Respondido" y sus estados vecinos de `tus consultas` en una experiencia
explicable: 4 estados de ciclo de vida distinguibles, un drawer de fuentes por respuesta (sin
fetch nuevo), controles de feedback con confirmación anunciada, y la primitiva `Plain Tooltip`
que describe cada control solo-icono. Todo sobre el `query` sin estado ya existente
(`chat-query`). Fuente de diseño: Figma `7325bmdNoMfqj4s4vtkvyV`, sección `1873:18618`.

## Requirements

### Requirement: empty-state-renders-icon-copy-and-suggestion-chips

Cuando `ChatPanel` no tiene historial ni pregunta pendiente (estado vacío, `1873:18619`), MUST
renderizar: el chip de ícono `manage_search`, las dos líneas de copy verbatim ("Escribí tu
consulta para empezar." / "Preguntá lo que quieras sobre la documentación oficial de
NetSuite."), y exactamente 3 chips de sugerencia con el copy capturado ("¿Cómo configuro una
nota de crédito en NetSuite?", "¿Qué pasos sigo para dar de alta un nuevo usuario?", "¿NetSuite
tiene una función de conciliación bancaria?"), agrupados en dos filas DOM: dos chips en la
primera, uno centrado en la segunda. Al hacer click en un chip, MUST enviarse como la pregunta
por el mismo camino que el submit normal.

#### Scenario: el estado vacío muestra ícono, copy y 3 chips en 2 filas

- **GIVEN** `ChatPanel` sin historial y sin pregunta pendiente
- **WHEN** se renderiza
- **THEN** el ícono, las dos líneas de copy y los 3 chips (verbatim) están en el DOM
- **AND** existen dos agrupaciones DOM: una con 2 chips y otra con 1 chip centrado
- _Verificación vitest:_ `test_empty_state_renders_icon_copy_and_three_suggestion_chips_two_over_one`

#### Scenario: click en un chip de sugerencia envía la pregunta

- **GIVEN** el estado vacío renderizado
- **WHEN** el usuario hace click en un chip
- **THEN** se dispara el submit con el texto exacto del chip como pregunta
- _Verificación vitest:_ `test_clicking_suggestion_chip_submits_it_as_the_question`

### Requirement: answer-sources-drawer-opens-without-new-fetch

La affordance "Fundamentado en N fuentes ›" (pill existente en `MessageBubble`, extendida) MUST
abrir un drawer (`1873:18764`, reusando `components/ui/sheet.tsx`) que liste únicamente las
fuentes de ESA respuesta, leyendo `msg.response.sources` ya presente en memoria — MUST NOT
disparar ningún fetch nuevo. El drawer MUST tener título "Fuentes", el subtítulo capturado
("Estos son los fragmentos que la IA utilizó para construir la respuesta") y un botón de cierre.

#### Scenario: la affordance abre el drawer con las fuentes de esa respuesta

- **GIVEN** un mensaje respondido con N fuentes en `msg.response.sources`
- **WHEN** el usuario hace click en "Fundamentado en N fuentes ›"
- **THEN** el drawer abre y lista exactamente esas N fuentes, sin ninguna llamada de red nueva
- _Verificación vitest:_ `test_fundamentado_affordance_opens_drawer_with_current_answer_sources_no_fetch`

#### Scenario: el drawer cierra con el botón X o Escape

- **GIVEN** el drawer abierto
- **WHEN** el usuario presiona Escape o el botón de cierre
- **THEN** el drawer se cierra y el foco vuelve al control que lo abrió
- _Verificación vitest:_ `test_source_drawer_closes_on_escape_or_close_button_and_returns_focus`

### Requirement: source-drawer-card-exposes-rest-and-hover-focus-states

La card de fuente del drawer (`1873:18782`) MUST exponer, para cada fuente de la respuesta
actual, un estado de reposo (borde visible, texto atenuado) y un estado hover/focus (fondo
sólido, texto legible, badge numerado) — la lectura elegida para el par `Default`/`Property
1=Variant2` de Figma en este lote, ya que no hay ningún dato del modelo que justifique una
tercera condición (p.ej. `dimmed` por carga) sin caer en una prop muerta. Esta lectura queda
como assumption abierta (ver Open Assumptions) hasta que la diseñadora confirme qué representa
la variante.

#### Scenario: toda fuente renderiza en estado de reposo por defecto

- **GIVEN** un drawer abierto con N fuentes
- **WHEN** se inspeccionan las cards renderizadas sin interacción
- **THEN** las N cards muestran el estado de reposo (borde visible, texto atenuado)
- _Verificación vitest:_ `test_source_drawer_card_renders_rest_state_by_default`

#### Scenario: hover o foco muestra el estado sólido de la card

- **GIVEN** una card de fuente en estado de reposo
- **WHEN** recibe hover o foco de teclado
- **THEN** pasa a fondo sólido + texto legible + badge numerado visible
- _Verificación vitest:_ `test_source_drawer_card_shows_solid_state_on_hover_or_focus`

### Requirement: feedback-icon-controls-have-a-permanent-accessible-description

Los controles solo-icono `thumb_up`, `thumb_down` e info de feedback (20×20, sin label visible)
MUST tener un nombre/descripción accesible permanente — anunciado por cualquier lector de
pantalla al recibir foco, independientemente de si el tooltip visual está abierto o cerrado — y
MUST además mostrar el mismo texto como tooltip visual (`Plain Tooltip`,
`@radix-ui/react-tooltip`) que se abre con foco de teclado o hover y cierra con Escape, para
fidelidad con Figma. El mecanismo concreto (p.ej. `aria-label` fijo en el control en vez de
depender únicamente de `aria-describedby`, que Radix solo cablea mientras el tooltip está
abierto) es decisión de diseño; el contrato de spec es el resultado observable: el nombre
accesible existe SIEMPRE, no solo mientras el tooltip está montado. Copy verbatim: thumb up →
"Marcar como útil" (`1873:18807`); thumb down → "Marcar como no relevante" (`1873:18811`); info →
el contenido que ya expone `ConfidenceBadge` + `UsageBadge` (confianza, tokens de entrada/salida,
costo, model id) consolidado en un solo control — re-presentación de datos existentes, sin fetch
nuevo. Los otros 2 `Plain Tooltip` capturados (`1873:18805`, `1873:18809`) MUST usar el string
verbatim capturado en ambos hasta que la ambigüedad de Open Assumptions se resuelva.

#### Scenario: thumb-up y thumb-down tienen su copy verbatim como nombre accesible permanente

- **GIVEN** los controles thumb-up y thumb-down, con su tooltip cerrado
- **WHEN** se consulta su nombre accesible (`toHaveAccessibleName`)
- **THEN** thumb-up expone "Marcar como útil" y thumb-down "Marcar como no relevante", sin
  depender de que el tooltip esté abierto
- _Verificación vitest:_ `test_thumb_controls_have_accessible_name_when_tooltip_closed`

#### Scenario: el control de info tiene un nombre accesible permanente y no vacío

- **GIVEN** el control de info, con su tooltip cerrado
- **WHEN** se consulta su nombre accesible
- **THEN** expone un nombre accesible no vacío (el texto exacto es decisión de diseño — Open
  Assumptions documenta el string de Figma duplicado que no se usa tal cual), sin depender de
  que el tooltip esté abierto
- _Verificación vitest:_ `test_info_control_has_a_non_empty_accessible_name_when_tooltip_closed`

#### Scenario: el foco de teclado en thumb-up muestra su tooltip visual

- **GIVEN** el control thumb-up renderizado
- **WHEN** recibe foco de teclado (Tab)
- **THEN** aparece el tooltip visual con el texto "Marcar como útil"
- _Verificación vitest:_ `test_thumb_up_focus_shows_visual_tooltip_with_captured_copy`

#### Scenario: Escape cierra un tooltip abierto

- **GIVEN** un tooltip abierto por foco
- **WHEN** el usuario presiona Escape
- **THEN** el tooltip desaparece del DOM
- _Verificación vitest:_ `test_plain_tooltip_closes_on_escape`

#### Scenario: el tooltip de info re-presenta confianza y consumo ya existentes

- **GIVEN** una respuesta con `confidence` y `usage` ya cableados a `ConfidenceBadge`/`UsageBadge`
- **WHEN** el control de info recibe foco
- **THEN** su tooltip muestra esos mismos datos, sin ninguna llamada de red adicional
- _Verificación vitest:_ `test_info_tooltip_content_matches_confidence_and_usage_badge_data_no_fetch`

### Requirement: feedback-confirmation-is-an-announced-live-region-not-a-tooltip

Al hacer click en thumb-up o thumb-down MUST aparecer una confirmación con `role="status"` y el
copy verbatim "Gracias, tu feedback nos ayuda a mejorar las respuestas" (visual de `Rich
Tooltip`, tokens `bg-accent`/`text-accent-foreground` ya existentes) — MUST NOT implementarse
con la primitiva `Plain Tooltip`: MUST NOT requerir hover/foco para permanecer visible y MUST
NOT cerrarse por blur. El feedback es únicamente visual en este lote (sin persistencia): el
click MUST NOT disparar ninguna llamada de red.

#### Scenario: click en un thumb muestra la confirmación anunciada

- **GIVEN** un control thumb-up o thumb-down
- **WHEN** el usuario hace click
- **THEN** aparece un elemento `role="status"` con el copy exacto de confirmación
- _Verificación vitest:_ `test_thumb_click_shows_role_status_confirmation_with_captured_copy`

#### Scenario: la confirmación persiste al perder el foco

- **GIVEN** la confirmación visible tras un click
- **WHEN** el foco se mueve a otro elemento de la página
- **THEN** la confirmación sigue en el DOM (no se comporta como un tooltip)
- _Verificación vitest:_ `test_feedback_confirmation_persists_after_blur_unlike_a_tooltip`

#### Scenario: el click de feedback no hace ninguna llamada de red

- **GIVEN** un control thumb-up o thumb-down
- **WHEN** el usuario hace click
- **THEN** no se invoca ningún cliente HTTP ni mutation — el efecto es puramente visual
- _Verificación vitest:_ `test_thumb_click_makes_no_network_request`

## Open Assumptions

Estas dos preguntas MUST resolverse con la diseñadora antes de tratarlas como definitivas; el
código actual NO debe inventar una respuesta:

1. **Copy duplicado entre `fragmento tooltip` (`1873:18805`) e `info consumo tooltip`
   (`1873:18809`).** Ambos son `Plain Tooltip` de 348px con el string idéntico "Fragmento
   utilizado para generar esta respuesta". Por el nombre del segundo frame, debería describir
   consumo (tokens/costo), no el fragmento — se lee como un descuido del archivo de diseño (una
   variante duplicada sin actualizar). Resolución: preguntar a la diseñadora qué string
   corresponde a `info consumo`. Hasta entonces, ambos controles MUST mostrar el mismo string
   capturado; MUST NOT inventarse un texto distinto para ninguno de los dos.
2. **Semántica de `Property 1=Variant2` en la card de fuente.** Mismo patrón sin resolver que en
   `ModuleCard` del lote #1: el diff entre `Default` y `Variant2` es una capa de estado
   (`rgba` de state layer), y qué interacción la dispara (hover/pressed/dragged) no es deducible
   del archivo. Este lote lo lee como el par reposo/hover-focus (ver
   `source-drawer-card-exposes-rest-and-hover-focus-states`) porque en #2a el drawer siempre
   recibe datos completos sin latencia — no existe ningún dato del modelo que justifique
   `dimmed=true`, y una prop orientada a datos nacería muerta. Resolución: preguntar a la
   diseñadora qué representa la variante; si resulta ser un estado de datos, #2a no tiene el
   dato que lo dispararía y la lectura reposo/hover-focus deberá revisarse.
