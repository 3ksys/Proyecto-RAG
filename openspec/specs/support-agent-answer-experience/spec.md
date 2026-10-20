# support-agent-answer-experience Specification

> **Producido al archivar.** Esta spec proviene enteramente del delta de
> `figma-support-agent-migration` (lote #2a de la migración Figma), archivado el 2026-08-20.
> Era una capability **nueva**: el delta no era un delta sino la spec completa, así que se copia
> literal, sin reescribir, reordenar ni traducir nada.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez integrada. El delta ya venía con un único
> `## Requirements`, que se conserva tal cual.
>
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Purpose`,
> `Open Assumptions`, y todo bloque marcado como nota de cierre al archivar.
>
> **Modificado por `fragmentos-en-panel-de-fuentes`** (carril Medio, archivado el 2026-10-06). **Modifico 2**: `source-drawer-card-exposes-rest-and-hover-focus-states` (el estado sólido se dispara con foco **dentro** de la card, que deja de ser enlace), `panel-de-fuentes-contrato-visual-del-rebrand` (sin ícono de enlace). **Agrego 2**: `el-panel-muestra-el-texto-de-cada-fragmento`, `la-cita-inline-abre-el-panel-en-su-grupo` (al final de los requirements).
> Delta de origen: `openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/specs/support-agent-answer-experience/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/fragmentos-en-panel-de-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen. La tabla de Procedencia suma además la fila de `rebrand-tekiio-ui`, que agregó un requirement sin actualizarla (el total decía 5 con 6 en el archivo).
>
> **Modificado por `paralelo-retrieval-y-conteo-fuentes`** (carril Chico, archivado el 2026-10-07). **Modifico 1**: `answer-sources-drawer-opens-without-new-fetch` (N = documentos, no fragmentos; escenario nuevo con `MessageBubble` real).
> Delta de origen: `openspec/changes/archive/2026-10-07-paralelo-retrieval-y-conteo-fuentes/specs/support-agent-answer-experience/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-07-paralelo-retrieval-y-conteo-fuentes/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/paralelo-retrieval-y-conteo-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 1**: `feedback-confirmation-is-an-announced-live-region-not-a-tooltip` (aplicado antes de gates en `6077f5be`). **Agregó 2**: `el-voto-se-cambia-se-borra-y-admite-comentario-en-down`, `un-turno-fallido-no-ofrece-pulgares`.
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/support-agent-answer-experience/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Aporte |
|---|---|---|---|
| `figma-support-agent-migration` | base (lote #2a) | design.md — Decisiones 3, 6, 7; tareas Fase 2, 3, 5, 6, 7 | 5 requirements |
| `rebrand-tekiio-ui` | ADDED 1, MODIFIED 1 (archivado el 2026-10-01) | delta `openspec/changes/archive/2026-10-01-rebrand-tekiio-ui/specs/support-agent-answer-experience/spec.md` | +1 (`panel-de-fuentes-contrato-visual-del-rebrand`); modificó `empty-state-renders-icon-copy-and-suggestion-chips` |
| `fragmentos-en-panel-de-fuentes` | ADDED 2, MODIFIED 2 (archivado el 2026-10-06) | delta `openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/specs/support-agent-answer-experience/spec.md`; `exploration.md` | +2 (`el-panel-muestra-el-texto-de-cada-fragmento`, `la-cita-inline-abre-el-panel-en-su-grupo`); modificó `source-drawer-card-exposes-rest-and-hover-focus-states` y `panel-de-fuentes-contrato-visual-del-rebrand` |
| | | **Total** | **8 requirements** |

### Metadatos heredados de `figma-support-agent-migration`

| Campo | Valor |
|-------|-------|
| Capability | `support-agent-answer-experience` |
| Change | `figma-support-agent-migration` (lote #2a de 5) |
| Fuente de diseño | Archivo Figma `7325bmdNoMfqj4s4vtkvyV`, sección `1873:18618` («Agente de Soporte») |
| Decisiones resueltas | Decisión 3 (props aditivas: sin props = DOM de hoy); Decisión 6 (confianza y consumo se consolidan detrás del control ⓘ); Decisión 7 (el feedback es solo visual en #2a, sin persistencia) |
| Archivos afectados | `components/molecules/EmptyQueryState.tsx`; `components/molecules/FeedbackConfirmation.tsx`; `components/molecules/AnswerFeedbackControls.tsx`; `components/molecules/IconTooltipButton.tsx`; `components/molecules/SourceGroupList.tsx`; `components/molecules/MessageBubble.tsx`; `components/molecules/FollowUpChips.tsx`; `components/organisms/SourcesDrawer.tsx`; `components/organisms/ChatPanel.tsx`; `components/ui/tooltip.tsx`; `lib/chat/queryPhase.ts` |
| Depende de | `chat-query` (el `query` sin estado ya existente, `POST /query` stateless); `frontend-design-system` (tokens del lote #1 y del #2a, primitiva `TextField`, `components/ui/sheet.tsx`) |
| Habilita | Lote #2b (entidad conversación, sidebar de dos columnas, persistencia del feedback) |
| Dependencia npm nueva | `@radix-ui/react-tooltip` (Decisión D2 del proposal) |
| Modo testing | **Strict TDD — Vitest + React Testing Library**. Componentes puros con props; `ChatPanel` con `useQueryKnowledge` mockeado vía `vi.mock`. El drawer verifica «cero fetch» con un spy sobre `fetch` |

---

## Nota de testing

Esta capability convierte el estado «Respondido» en una experiencia explicable. Los tests DEBEN:

- Existir y fallar (RED) antes del componente; la implementación los hace pasar (GREEN).
- Afirmar **comportamiento observable**, no internals de Radix: nombre accesible, apertura por
  foco de teclado, cierre con `Escape`.
- Verificar la ausencia de red donde la spec la prohíbe (drawer y click de feedback), con spy
  sobre `fetch`, no por inspección de código.
- Implementar el par reposo/hover de la card con `onMouseEnter`/`onMouseLeave` (estado de React),
  porque `jsdom` no simula el pseudo-selector `:hover`.

**No automatizable, declarado (no fingido):** `jsdom` no tiene motor de layout ni de pintura, así
que la disposición visual real 2-sobre-1 del estado vacío y la geometría absoluta de los frames de
Figma NO se verifican con ningún test. Lo que sí se verifica es el hecho **estructural** de DOM —
dos agrupaciones, una con 2 chips y otra con 1 — que es exactamente lo que el escenario pide
literalmente. Tampoco se verifica el comportamiento táctil del tooltip Radix.

Runner:
```
npm run test -- EmptyQueryState FollowUpChips tooltip IconTooltipButton FeedbackConfirmation AnswerFeedbackControls SourceGroupList SourcesDrawer ChatPanel MessageBubble
npm run typecheck
npm run lint
```

---

## Purpose

Convertir el estado "Respondido" y sus estados vecinos de `tus consultas` en una experiencia
explicable: 4 estados de ciclo de vida distinguibles, un drawer de fuentes por respuesta (sin
fetch nuevo), controles de feedback con confirmación anunciada, y la primitiva `Plain Tooltip`
que describe cada control solo-icono. Todo sobre el `query` sin estado ya existente
(`chat-query`). Fuente de diseño: Figma `7325bmdNoMfqj4s4vtkvyV`, sección `1873:18618`.

## Requirements

### Requirement: empty-state-renders-icon-copy-and-suggestion-chips

Cuando `ChatPanel` no tiene historial ni pregunta pendiente (estado vacío, `1873:18619`), MUST
renderizar: el chip de ícono `manage_search` (tile de 44px, fondo On Secondary, radio 12), las dos
líneas de copy verbatim ("Escribí tu consulta para empezar" / "Preguntá lo que quieras sobre la
información a la que tenés acceso.") —la primera en `title-lg` display, la segunda 14 Medium—, y
exactamente 3 chips de sugerencia con el copy capturado ("¿Tenemos algo armado sobre conciliación
bancaria?", "¿Qué documentación tenemos del proyecto Ripio?", "¿Cuál es el proceso de onboarding de
un nuevo cliente?"), dentro de **un único** grupo DOM que envuelve sus líneas y se centra
horizontalmente. (Corrección de apply, 2026-10-01: el borrador de este delta copiaba el copy
"NetSuite" del spec base, que ya estaba desactualizado — el árbol renderiza el copy V2 del frame
`2402:26727` desde PR6-D — y contradecía su propia introducción, que dice que la copy no cambia.) Cada chip MUST usar el par Secondary Container / On Secondary Container
(`bg-secondary`/`text-on-secondary-container`), alto 32 y radio 20. Al hacer click en un chip, MUST
enviarse como la pregunta por el mismo camino que el submit normal.
(Previously: los chips se agrupaban en dos filas DOM, dos en la primera y uno centrado en la
segunda, y no se normaba su par de tokens.)

#### Scenario: el estado vacío muestra ícono, copy y 3 chips en un grupo que envuelve

- **GIVEN** `ChatPanel` sin historial y sin pregunta pendiente
- **WHEN** se renderiza
- **THEN** el ícono, las dos líneas de copy y los 3 chips (verbatim) están en el DOM
- **AND** los 3 chips son hijos de un mismo contenedor con `flex-wrap` y `justify-center`
- _Verificación vitest:_ `test_empty_state_renders_icon_copy_and_three_suggestion_chips_in_one_wrapping_group`
  — reemplaza a `test_empty_state_renders_icon_copy_and_three_suggestion_chips_two_over_one`

#### Scenario: los chips usan el par Secondary Container

- **GIVEN** el estado vacío renderizado
- **WHEN** se inspecciona cada chip
- **THEN** lleva `bg-secondary` y `text-on-secondary-container`
- _Verificación vitest:_ `test_suggestion_chips_use_secondary_container_pair` — **a crear**

#### Scenario: click en un chip de sugerencia envía la pregunta

- **GIVEN** el estado vacío renderizado
- **WHEN** el usuario hace click en un chip
- **THEN** se dispara el submit con el texto exacto del chip como pregunta
- _Verificación vitest:_ `test_clicking_suggestion_chip_submits_it_as_the_question`

> **Nota de implementación registrada al archivar, CORREGIDA despues.** El chip de ícono se
> implementó originalmente con `SearchCheck` de `lucide-react`, descrito aqui como "el análogo
> visual más cercano a `manage_search`". Eso era falso en los dos extremos: `manage_search` de
> Material es una lupa sobre LINEAS horizontales, no una lupa con un checkmark, y lucide sí trae
> ese glyph exacto como `TextSearch` (tres paths de linea horizontal mas una lupa superpuesta,
> confirmado comparando el path data de los dos iconos). `SearchCheck` es un checkmark dentro de
> un circulo: otro dibujo. Se corrigio a `TextSearch` al migrar el estado vacio del asistente de
> proyecto, que renderiza el MISMO glyph de Figma — dejarlo como estaba habria shipeado dos
> iconos distintos para un solo elemento de diseño. La justificacion original no la desmintio
> ningun test porque nada fijaba el icono; lo que la desmintio fue construir el mismo glyph una
> segunda vez y ver que no coincidian. La cobertura de integración la agregó `RELI-004`
> (`test_clicking_an_empty_state_suggestion_chip_reaches_mutate_with_that_question`): el test del
> molecule ejercitaba `onSubmit` con un `vi.fn`, así que un cableado inerte en `ChatPanel` habría
> dejado los 3 chips sin efecto con la suite entera verde.

### Requirement: answer-sources-drawer-opens-without-new-fetch

La affordance "Fundamentado en N fuentes ›" (pill existente en `MessageBubble`, extendida) MUST
abrir un drawer (`1873:18764`, reusando `components/ui/sheet.tsx`) que liste únicamente las
fuentes de ESA respuesta, leyendo `msg.response.sources` ya presente en memoria — MUST NOT
disparar ningún fetch nuevo. N es la cantidad de documentos (grupos por `source_url`), y el drawer
MUST listar exactamente N grupos, con todos los fragmentos de la respuesta repartidos entre ellos.
El drawer MUST tener título "Fuentes", el subtítulo capturado
("Estos son los fragmentos que la IA utilizó para construir la respuesta") y un botón de cierre.

(Previously, `paralelo-retrieval-y-conteo-fuentes`: N era la cantidad de elementos de
`msg.response.sources` —fragmentos— y el drawer "listaba exactamente esas N fuentes", lo que solo
coincidía con un fragmento por documento.)

#### Scenario: la affordance abre el drawer con las fuentes de esa respuesta

- **GIVEN** un mensaje respondido con fuentes de N documentos en `msg.response.sources`
- **WHEN** el usuario hace click en "Fundamentado en N fuentes ›"
- **THEN** el drawer abre y lista exactamente esos N grupos, sin ninguna llamada de red nueva
- _Verificación vitest:_ `test_fundamentado_affordance_opens_drawer_with_current_answer_sources_no_fetch`

#### Scenario: con varios fragmentos por documento, el pill y el drawer dan el mismo N

- **GIVEN** un `MessageBubble` real con `onOpenSources` que abre un `SourcesDrawer` con las mismas `sources`: 7 fragmentos de 3 documentos (3+3+1)
- **WHEN** el usuario hace click en el pill
- **THEN** el pill dice "Fundamentado en 3 fuentes", el drawer muestra 3 `source-group` y sus metadatos dicen "3 fragmentos", "3 fragmentos", "1 fragmento"
- _Verificación vitest:_ `test_pill_and_drawer_agree_on_document_count_with_several_fragments_per_document` (`SourcesDrawer.test.tsx`)

#### Scenario: el drawer cierra con el botón X o Escape

- **GIVEN** el drawer abierto
- **WHEN** el usuario presiona Escape o el botón de cierre
- **THEN** el drawer se cierra y el foco vuelve al control que lo abrió
- _Verificación vitest:_ `test_source_drawer_closes_on_escape_or_close_button_and_returns_focus`

> **Decisión de reuso registrada al archivar.** `SourcesDrawer` reusa `groupSources`/
> `SourceGroupList` con la prop aditiva `showHeading={false}` en vez de construir una card
> paralela: la lógica de deduplicación ya vivía ahí y una segunda implementación habría violado
> el criterio de no-código-muerto del proyecto. `ChatPanel` monta **un único** `SourcesDrawer` en
> su raíz, con estado `openSourcesForMessageId: number | null`. La supresión del rótulo quedó
> cubierta por `RELI-005`: la aserción original del drawer (`getByText("Fuentes")`) pasaba
> idéntica con `showHeading` en `true` o en `false`, así que no guardaba nada.

### Requirement: source-drawer-card-exposes-rest-and-hover-focus-states

La card de fuente del drawer (`1873:18782`) MUST exponer, para cada fuente de la respuesta
actual, un estado de reposo (borde visible, texto atenuado) y un estado hover/focus (fondo
sólido, texto legible, badge numerado) — la lectura elegida para el par `Default`/`Property
1=Variant2` de Figma en este lote, ya que no hay ningún dato del modelo que justifique una
tercera condición (p.ej. `dimmed` por carga) sin caer en una prop muerta. Esta lectura queda
como assumption abierta (ver Open Assumptions) hasta que la diseñadora confirme qué representa
la variante. Como la card ya no es un enlace, el estado sólido MUST dispararse con hover sobre la card
o con foco de teclado en cualquier control **dentro** de ella (p. ej. su "Ver más"); la card misma
MUST NOT entrar en el orden de tabulación sólo para mostrar el estado.

(Previously, `fragmentos-en-panel-de-fuentes`: la card era un `<a>` y recibía el foco de teclado ella
misma.)

#### Scenario: toda fuente renderiza en estado de reposo por defecto

- **GIVEN** un drawer abierto con N fuentes
- **WHEN** se inspeccionan las cards renderizadas sin interacción
- **THEN** las N cards muestran el estado de reposo (borde visible, texto atenuado)
- _Verificación vitest:_ `test_source_drawer_card_renders_rest_state_by_default`

#### Scenario: hover o foco dentro de la card muestra el estado sólido

- **GIVEN** una card de fuente en estado de reposo con al menos un fragmento con texto
- **WHEN** recibe hover, o su botón "Ver más" recibe foco de teclado
- **THEN** pasa a fondo sólido + texto legible + badge numerado visible
- _Verificación vitest:_ `test_source_drawer_card_shows_solid_state_on_hover_or_focus` — test EXISTENTE, **cuerpo modificado** (el foco va al botón interno, no a la card)

> **Precisión registrada al archivar.** El badge numerado permanece visible en AMBOS estados. La
> spec solo describe el hover/focus como "+ badge numerado visible" y no afirma su ausencia en
> reposo; leerlo como "el badge desaparece en reposo" produciría una UI rota sin base de diseño.
> El número del badge es la posición de deduplicación del grupo, no el `chunk_index` original.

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

> **Cláusula NO implementada, registrada al archivar (VER-005, WARNING abierto).** La última
> cláusula del requirement — los 2 `Plain Tooltip` capturados `1873:18805` y `1873:18809` usan el
> string verbatim en ambos — no se implementó para `1873:18805` y nadie la declaró diferida. El
> string «Fragmento utilizado para generar esta respuesta» **no existe en ningún archivo del
> repositorio**, y `components/molecules/SourceGroupList.tsx` no monta ningún tooltip. Matiz que
> baja la severidad: **ningún requirement obliga a que la card de fuente tenga tooltip** —
> `source-drawer-card-exposes-rest-and-hover-focus-states` solo exige el par reposo/hover-focus, y
> ninguna tarea asignó ese tooltip. La cláusula es por lo tanto vacua para `1873:18805` en este
> lote: prohíbe inventar copy, y no se inventó ninguna. Para `1873:18809` el control ⓘ usa el
> nombre interino «Confianza y consumo», que el propio escenario autoriza. Acción pendiente:
> diferirla explícitamente al lote #2b o retirar la cláusula.

### Requirement: feedback-confirmation-is-an-announced-live-region-not-a-tooltip

Al hacer click en thumb-up o thumb-down MUST aparecer una confirmación con `role="status"` y el
copy verbatim "Gracias, tu feedback nos ayuda a mejorar las respuestas" (visual de `Rich
Tooltip`, tokens `bg-accent`/`text-accent-foreground` ya existentes) — MUST NOT implementarse
con la primitiva `Plain Tooltip`: MUST NOT requerir hover/foco para permanecer visible y MUST
NOT cerrarse por blur. El click MUST persistir el voto con **exactamente una** request
`PUT /conversations/{id}/messages/{mid}/feedback` a través de `useAnswerFeedback`
(`chat-query §use-answer-feedback-persiste-el-voto-desde-lib-api`); el componente MUST NOT llamar a
la red por su cuenta. Si el `PUT` falla, la confirmación MUST retirarse junto con el voto optimista.
(Previously: "El feedback es únicamente visual en este lote (sin persistencia): el click MUST NOT
disparar ninguna llamada de red", verificado por `test_thumb_click_makes_no_network_request`.)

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

#### Scenario: el click de feedback envía exactamente un PUT con el voto

- **GIVEN** un turno respondido con `message_id = "m-1"` en la conversación `c-1`, y un spy sobre la red
- **WHEN** el usuario hace click en thumb-up
- **THEN** se emite exactamente una request `PUT /conversations/c-1/messages/m-1/feedback` con body `{value: "up"}`, y ninguna otra request
- _Verificación vitest:_ `test_thumb_click_sends_exactly_one_feedback_put`; **reemplaza** a `test_thumb_click_makes_no_network_request`, que MUST borrarse en el mismo commit (afirma la conducta que este cambio revierte)

#### Scenario: un PUT fallido retira la confirmación

- **GIVEN** un `PUT` de feedback que responde 404
- **WHEN** el usuario hace click en thumb-down
- **THEN** la confirmación no queda en el DOM y el pulgar no queda marcado
- _Verificación vitest:_ `test_feedback_confirmation_is_withdrawn_when_the_put_fails`

> **Interacción con el invariante de un único `role="status"`, descubierta al cablear.** Esta
> confirmación y el `Spinner` de la fila «Procesando» de `ChatPanel` (ver `spinner-durante-loading`
> en `chat-query`) SÍ pueden coexistir una vez que un mensaje ya respondido con feedback convive con
> una pregunta de seguimiento en curso. Se resolvió con la prop aditiva `suppressConfirmation?` en
> `AnswerFeedbackControls`, que oculta solo la confirmación y deja los controles de pulgar/info
> interactivos; `ChatPanel` la pasa como `queryPhase === "processing"`. El test de integración
> `test_feedback_confirmation_and_processing_spinner_together_never_exceed_one_role_status`
> prueba la composición completa — algo que ningún test unitario de los componentes por separado
> podía ver. Con streaming la fase `processing` dura hasta el terminal, también cuando ya se ve
> texto parcial.

### Requirement: panel-de-fuentes-contrato-visual-del-rebrand

El drawer de fuentes MUST medir 489px de ancho sobre Surface, con borde izquierdo Surface Variant y
la sombra lateral de `exploration.md`. Su título `Fuentes` MUST ir en `headline-sm` display junto al
botón de cierre. Cada ítem MUST llevar borde de 1px Outline y radio 8, el badge numerado, el nombre
de archivo en body-md y el conteo `N fragmento(s)` en body-sm On Surface Variant, seguidos del texto
de sus fragmentos (`§el-panel-muestra-el-texto-de-cada-fragmento`). Ningún ítem MUST llevar ícono de
enlace ni ser un enlace. El par reposo/hover-focus de
`source-drawer-card-exposes-rest-and-hover-focus-states` y el cierre por `Escape` no cambian.

(Previously, `fragmentos-en-panel-de-fuentes`: cada ítem llevaba además "un ícono de enlace" y era un
enlace al `source_url`.)

#### Scenario: el título del panel usa headline-sm display

- **GIVEN** el drawer abierto
- **WHEN** se inspecciona su título
- **THEN** el texto es `Fuentes` y lleva la clase de `headline-sm` con la familia display
- _Verificación vitest:_ `test_sources_drawer_title_uses_headline_sm_display`

#### Scenario: cada ítem lleva borde Outline y su conteo de fragmentos

- **GIVEN** el drawer con 2 fuentes, una de 1 fragmento y otra de 3
- **WHEN** se renderizan los ítems
- **THEN** cada uno lleva borde Outline y radio 8, y muestran `1 fragmento` y `3 fragmentos`
- _Verificación vitest:_ `test_sources_drawer_items_have_outline_border_and_fragment_count`

#### Scenario: ningún ítem del panel es enlace ni lleva ícono de enlace

- **GIVEN** el drawer abierto con 2 fuentes
- **WHEN** se inspeccionan los ítems
- **THEN** ninguno es `<a>`, ninguno contiene un elemento con `href` ni `target="_blank"`, y ninguno contiene el ícono de enlace
- _Verificación vitest:_ `test_sources_drawer_items_are_not_links` (`SourcesDrawer.test.tsx`)

### Requirement: el-panel-muestra-el-texto-de-cada-fragmento

Cada grupo del panel de fuentes MUST listar, debajo de su encabezado (badge, nombre de archivo y conteo),
el texto de cada uno de sus fragmentos en el orden de aparición en `sources`. Cada texto MUST mostrarse
recortado a **3 líneas** con un control "Ver más" que lo expande completo y pasa a decir "Ver menos";
"Ver menos" lo vuelve a recortar. El control MUST ser un `<button type="button">` alcanzable con
teclado, con `aria-expanded` en `false` recortado y `true` expandido, y cada fragmento MUST
expandirse y recortarse de forma independiente. Un fragmento sin `text` (turno anterior al cambio)
MUST mostrar exactamente "Texto no disponible para respuestas anteriores", sin control "Ver más". El
texto MUST renderizarse como texto plano (sin interpretar markdown ni HTML).

#### Scenario: cada fragmento muestra su texto recortado a 3 líneas

- **GIVEN** el panel abierto con un grupo de 2 fragmentos con `text` "uno" y "dos"
- **WHEN** se renderiza el grupo
- **THEN** se ven "uno" y "dos" en ese orden, cada uno en un contenedor con recorte de 3 líneas (`line-clamp-3`)
- _Verificación vitest:_ `test_source_group_lists_each_fragment_text_clamped_to_three_lines` (`SourceGroupList.test.tsx`)

#### Scenario: Ver más expande y Ver menos recorta, con aria-expanded

- **GIVEN** un fragmento con texto, recortado
- **WHEN** el usuario activa "Ver más" con el teclado (Tab + Enter)
- **THEN** el texto deja de estar recortado, el botón dice "Ver menos" y tiene `aria-expanded="true"`
- **AND** al activarlo de nuevo vuelve a "Ver más", `aria-expanded="false"` y el recorte
- _Verificación vitest:_ `test_fragment_toggle_expands_and_collapses_with_aria_expanded`

#### Scenario: expandir un fragmento no expande los demás

- **GIVEN** un grupo con 2 fragmentos recortados
- **WHEN** se activa "Ver más" del primero
- **THEN** el segundo sigue recortado con `aria-expanded="false"`
- _Verificación vitest:_ `test_fragment_toggles_are_independent`

#### Scenario: un turno anterior al cambio muestra el texto de reemplazo

- **GIVEN** el panel abierto con `sources=[{source_url:'a.pdf', chunk_index:1}]` (sin `text`)
- **WHEN** se renderiza el grupo
- **THEN** el fragmento muestra exactamente "Texto no disponible para respuestas anteriores"
- **AND** no hay ningún botón "Ver más" en ese grupo
- **AND** un fragmento con `text: ""` (campo presente pero vacío) NO es un turno anterior: sigue el camino normal (párrafo vacío con su "Ver más") y no muestra el texto de reemplazo
- _Verificación vitest:_ `test_fragment_without_text_shows_the_legacy_fallback_copy`
- _Verificación vitest:_ `test_fragment_with_empty_text_is_not_the_legacy_fallback` (`SourceGroupList.test.tsx`)

#### Scenario: el texto del fragmento no se interpreta como markup

- **GIVEN** un fragmento con `text` `"**negrita** <b>x</b>"`
- **WHEN** se renderiza
- **THEN** el texto visible es literal y no existe ningún `<strong>` ni `<b>` dentro del fragmento
- _Verificación vitest:_ `test_fragment_text_renders_as_plain_text`

### Requirement: la-cita-inline-abre-el-panel-en-su-grupo

Activar el chip de cita `[n]` de una respuesta (click, Enter o Espacio) MUST abrir el panel de fuentes
de **esa** respuesta —sin fetch nuevo, igual que el pill— con el grupo `n` desplazado a la vista y con
el foco dentro de ese grupo. `n` es el mismo índice que el badge del grupo (posición de deduplicación
por `source_url`). Al cerrar el panel, el foco MUST volver al chip que lo abrió
(`§answer-sources-drawer-opens-without-new-fetch`).

#### Scenario: el chip [2] abre el panel en el grupo 2

- **GIVEN** una respuesta con 3 fuentes distintas y la cita `[2]` en el texto
- **WHEN** el usuario hace click en `cite-chip-2`
- **THEN** el panel abre con las fuentes de esa respuesta, el grupo con badge `2` recibe `scrollIntoView` y el foco queda dentro de ese grupo
- **AND** no se dispara ninguna llamada de red
- _Verificación vitest:_ `test_citation_chip_opens_sources_drawer_focused_on_its_group` (`ChatPanel`)

#### Scenario: cerrar el panel devuelve el foco al chip

- **GIVEN** el panel abierto desde `cite-chip-2`
- **WHEN** el usuario presiona Escape
- **THEN** el panel se cierra y el foco vuelve a `cite-chip-2`
- _Verificación vitest:_ `test_closing_drawer_opened_from_a_chip_returns_focus_to_that_chip`

---

### Requirement: el-voto-se-cambia-se-borra-y-admite-comentario-en-down

Los pulgares de un turno MUST reflejar el voto persistido (`turn.feedback`). Click en el pulgar no
marcado MUST cambiar el voto a ése (`up` → `down` o viceversa); click en el pulgar ya marcado MUST
borrar el voto (`value: null`). Con `down` marcado, la UI MUST ofrecer un campo de comentario
opcional (primitiva `TextField`, a lo sumo 1000 caracteres) cuyo envío persiste
`{value: "down", comment}`; el campo MUST NOT ofrecerse con `up` ni sin voto. Pasar a `up` MUST
dejar de mostrar el comentario previo, porque el servidor lo borra.

#### Scenario: click en el pulgar marcado borra el voto

- **GIVEN** un turno con `feedback: {value: "up", comment: null}`
- **WHEN** el usuario hace click en thumb-up
- **THEN** se envía `{value: null}` y ningún pulgar queda marcado
- _Verificación vitest:_ `test_clicking_the_active_thumb_clears_the_vote`

#### Scenario: down ofrece el comentario y up lo retira

- **GIVEN** un turno sin voto
- **WHEN** el usuario marca `down`, escribe "faltó el paso 3" y lo envía, y luego marca `up`
- **THEN** el primer envío es `{value: "down", comment: "faltó el paso 3"}`; tras marcar `up` se envía `{value: "up"}` y el campo de comentario ya no está en el DOM
- _Verificación vitest:_ `test_down_offers_an_optional_comment_and_up_removes_it`

#### Scenario: un comentario de más de 1000 caracteres no se envía

- **GIVEN** `down` marcado y el campo de comentario con 1001 caracteres
- **WHEN** el usuario intenta enviarlo
- **THEN** el envío está deshabilitado y no hay `PUT`
- _Verificación vitest:_ `test_feedback_comment_over_1000_chars_cannot_be_sent`

---

### Requirement: un-turno-fallido-no-ofrece-pulgares

Un turno con `answer === null` (`chat-query §null-answer-turn-renders-retry-affordance`) MUST NOT
renderizar los controles thumb-up ni thumb-down: el servidor no acepta votos sobre un turno fallido
(`answer-feedback §un-turno-no-votable-responde-404-indistinguible`). Un turno oculto tampoco MUST
ofrecerlos. Mientras la respuesta se está streameando, los pulgares MUST NOT ofrecerse hasta `final`
(el turno aún no tiene `message_id` canónico).

#### Scenario: los turnos fallidos, ocultos y en vuelo no tienen pulgares

- **GIVEN** un historial con un turno respondido, uno con `answer: null`, uno `hidden: true` y una respuesta en streaming
- **WHEN** se renderiza
- **THEN** sólo el turno respondido tiene controles con nombre accesible "Marcar como útil" y "Marcar como no relevante"
- _Verificación vitest:_ `test_vote_buttons_are_hidden_on_failed_hidden_and_streaming_turns`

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

### Supuesto adicional registrado al archivar

3. **Color del badge numerado de la card de fuente (Supuesto A del lote #2a).** El badge usa
   `bg-on-secondary-container`/`text-accent-foreground` (`#c7e1f1`), por Decisión 2 fila 1 del
   `design.md`. Podría ser `--accent` (`#9fcbf2`): ninguna lectura de Figma de `1873:18782` lo
   dirime, y el lote no tuvo herramientas MCP de Figma para confirmarlo. Documentado en el header
   de `SourceGroupList.tsx`. Bloquea la fidelidad final, no el contrato.

## Preguntas abiertas al usuario (heredadas del lote #2a, sin respuesta)

Ninguna bloquea el contrato de esta capability; se registran para que un lote posterior no las
redescubra como hallazgo tardío.

1. **El feedback no se persiste** (Decisión 7). No hay endpoint ni tabla; vive en `useState` de
   `ChatPanel`, con la misma vida que `history`. `localStorage` se rechazó con razón explícita. La
   persistencia es propiedad del lote #2b, junto con la entidad conversación.
2. **Desvío del label largo de confianza** en el tooltip ⓘ respecto de lo que muestra Figma.
