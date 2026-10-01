# Delta for support-agent-answer-experience

Base: `openspec/specs/support-agent-answer-experience/spec.md`. Cambio: `rebrand-tekiio-ui`. Frames
Figma `1873:18619` (vacío) y `1873:18764` (panel de fuentes); medidas en
`openspec/changes/rebrand-tekiio-ui/exploration.md` ("Chat").

El estado vacío fijaba los 3 chips "en dos filas DOM: dos en la primera, uno centrado en la
segunda". El rebrand los pasa a un único grupo que **envuelve** (wrap) y se centra, así que esa
cláusula y su escenario cambian. La copy y el comportamiento de click no cambian.

- **MODIFIED** `empty-state-renders-icon-copy-and-suggestion-chips`.
- **ADDED** `panel-de-fuentes-contrato-visual-del-rebrand`.

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: panel-de-fuentes-contrato-visual-del-rebrand

El drawer de fuentes MUST medir 489px de ancho sobre Surface, con borde izquierdo Surface Variant y
la sombra lateral de `exploration.md`. Su título `Fuentes` MUST ir en `headline-sm` display junto al
botón de cierre. Cada ítem MUST llevar borde de 1px Outline y radio 8, el badge numerado, el nombre
de archivo en body-md, el conteo `N fragmento(s)` en body-sm On Surface Variant y un ícono de
enlace. El par reposo/hover-focus de `source-drawer-card-exposes-rest-and-hover-focus-states` y el
cierre por `Escape` no cambian.

#### Scenario: el título del panel usa headline-sm display

- **GIVEN** el drawer abierto
- **WHEN** se inspecciona su título
- **THEN** el texto es `Fuentes` y lleva la clase de `headline-sm` con la familia display
- _Verificación vitest:_ `test_sources_drawer_title_uses_headline_sm_display` — **a crear**

#### Scenario: cada ítem lleva borde Outline y su conteo de fragmentos

- **GIVEN** el drawer con 2 fuentes, una de 1 fragmento y otra de 3
- **WHEN** se renderizan los ítems
- **THEN** cada uno lleva borde Outline y radio 8, y muestran `1 fragmento` y `3 fragmentos`
- _Verificación vitest:_ `test_sources_drawer_items_have_outline_border_and_fragment_count` — **a crear**
