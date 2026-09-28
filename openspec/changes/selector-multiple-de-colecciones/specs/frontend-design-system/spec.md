# Delta for frontend-design-system

Base: `openspec/specs/frontend-design-system/spec.md`.

El selector múltiple de `/sources` es un control nuevo y propio: no hay primitiva de Radix para un
listbox múltiple en `package.json` (sólo `dialog`, `hover-card`, `slot` y `tooltip`), y este cambio no
agrega dependencias. Por ser un control compuesto hecho a mano, su contrato de accesibilidad y de
tokens se norma acá, igual que los guards transversales que ya gobiernan a los controles nativos.

- **ADDED** `selector-multiple-de-colecciones-accesible`

## ADDED Requirements

### Requirement: selector-multiple-de-colecciones-accesible

`components/molecules/CollectionMultiSelector.tsx` MUST ser una molécula **pura** (sin hooks de datos,
sin stores, sin HTTP; sólo estado local de apertura y foco) que recibe el conjunto de colecciones, la
selección y un callback de cambio. MUST NOT agregar dependencias.

- **Disparador**: un `<button>` con `aria-haspopup="listbox"`, `aria-expanded` y `aria-controls`
  apuntando al panel. Su rótulo visible MUST ser "Todas las colecciones" cuando están todas, el
  **nombre** cuando hay una, "N colecciones" cuando hay varias, y "Ninguna colección" cuando no hay
  ninguna; su nombre accesible MUST incluir ese rótulo.
- **Panel**: `role="listbox"` con `aria-multiselectable="true"`. Cada colección es un
  `role="option"` con `aria-selected`. La primera opción es "Todas las colecciones", con
  `aria-checked` **tri-estado**: `true` si están todas, `false` si no hay ninguna, `mixed` si hay
  algunas. Activarla con todas elegidas deja la selección vacía; activarla en cualquier otro estado
  elige todas.
- **Teclado**: al abrir, el foco va a la primera opción. Flecha abajo/arriba mueven el foco,
  `Home`/`End` van a la primera/última, `Espacio` alterna la opción enfocada, `Escape` cierra y
  **devuelve el foco al disparador**. Flecha abajo sobre el disparador cerrado lo abre.
- **Click afuera** cierra el panel, con el mismo patrón `mousedown` sobre `document` que
  `ConversationListItemClient`/`UserMenuClient`.
- **Tokens**: sólo clases de token (`bg-popover`, `bg-background`, `border-input`, `text-foreground`,
  …), nunca literales de color ni tokens de modo claro; los checks visuales son `span` decorativos
  (`aria-hidden`), no `<input type="checkbox">`, así que no hay control nativo que pueda heredar la
  caja blanca del agente de usuario. Rigen `no-hardcoded-colors`, `no-light-mode-tokens`,
  `token-contrast`, `token-ledger` y `native-control-themed-background`.

#### Scenario: el disparador anuncia un listbox y su estado

- **GIVEN** el selector cerrado
- **WHEN** se lo activa
- **THEN** `aria-expanded` pasa de `false` a `true` y aparece un `listbox` multiselección
- _Verificación vitest:_ `test_multi_selector_trigger_exposes_listbox_popup_and_expanded_state`
  (`CollectionMultiSelector.test.tsx`)

#### Scenario: el rótulo dice todas, el nombre, o cuántas

- **GIVEN** tres colecciones
- **WHEN** la selección es todas, una, dos o ninguna
- **THEN** el rótulo es "Todas las colecciones", el nombre de la única, "2 colecciones" o
  "Ninguna colección"
- _Verificación vitest:_ `test_multi_selector_trigger_label_reflects_all_one_or_many`

#### Scenario: las opciones exponen su selección

- **GIVEN** el panel abierto con una colección elegida de dos
- **WHEN** se leen las opciones
- **THEN** la elegida tiene `aria-selected="true"` y la otra `"false"`, dentro de un listbox con
  `aria-multiselectable="true"`
- _Verificación vitest:_ `test_multi_selector_listbox_is_multiselectable_with_aria_selected_options`

#### Scenario: la fila Todas es tri-estado

- **GIVEN** tres colecciones
- **WHEN** están todas, algunas o ninguna elegidas
- **THEN** la opción "Todas las colecciones" tiene `aria-checked` `true`, `mixed` o `false`
- **AND** activarla con todas elegidas deja la selección vacía, y con algunas elige todas
- _Verificación vitest:_ `test_multi_selector_all_row_is_tri_state`,
  `test_multi_selector_clicking_all_from_all_clears_and_from_mixed_selects_all`

#### Scenario: se opera con teclado

- **GIVEN** el panel abierto
- **WHEN** se usan flechas, `Home`, `End` y `Espacio`
- **THEN** el foco se mueve entre opciones y `Espacio` alterna la enfocada
- _Verificación vitest:_ `test_multi_selector_arrows_home_end_move_focus_and_space_toggles`

#### Scenario: Escape cierra y devuelve el foco

- **GIVEN** el panel abierto con el foco en una opción
- **WHEN** se pulsa `Escape`
- **THEN** el panel se cierra y el foco vuelve al disparador
- _Verificación vitest:_ `test_multi_selector_escape_closes_and_returns_focus_to_the_trigger`

#### Scenario: un click afuera cierra el panel

- **GIVEN** el panel abierto
- **WHEN** se hace click fuera del selector
- **THEN** el panel se cierra
- _Verificación vitest:_ `test_multi_selector_click_outside_closes`
