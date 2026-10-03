# Delta for frontend-home

Base: `openspec/specs/frontend-home/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril
Grande). **P9: las tarjetas de inicio no cambian**: cada una abre una consulta nueva con su única
área preseleccionada (`General` → `Todas`) y la URL sigue llevando sólo el área de entrada. Lo que
cambia es lo que la tarjeta preselecciona en términos del alcance nuevo —una entrada de área
completa— y que antes de la primera pregunta se pueden sumar áreas o carpetas.

- **MODIFIED** `module-card-navigates-to-chat → area-card-navigates-to-chat-with-scope-preselected`.

## MODIFIED Requirements

### Requirement: module-card-navigates-to-chat → area-card-navigates-to-chat-with-scope-preselected

> **Reescrito.** Las cards dejan de navegar todas al mismo `/chat` genérico: cada una preselecciona
> el scope de la consulta que abre.

La tarjeta `General` MUST navegar a `/chat?new=1&scope=general`. Cada tarjeta de Área MUST navegar
a `/chat?new=1&scope=area&area_id={id}`. Esas URLs MUST NOT cambiar con la selección múltiple: la URL
lleva sólo el área de entrada (P9). La primera pregunta que el usuario haga en esa pestaña MUST usar
el alcance preseleccionado sin que el usuario tenga que volver a elegirlo —General para la tarjeta
`General`, o **una** entrada de área completa sobre el área de la tarjeta (`api-endpoints
§post-query`, `chat-query`)—, salvo que antes de preguntar el usuario sume o quite áreas o carpetas
en el selector, en cuyo caso viaja la selección vigente (`chat-query
§selector-area-de-consulta-en-una-consulta-nueva`). El selector "Área de consulta" del chat MUST
mostrar el alcance de la tarjeta como elegido al llegar. Activar una tarjeta MUST dejar la selección
en el alcance de esa tarjeta aunque la URL de destino coincida con la actual (`chat-query
§la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion`). Cada card MUST llevar
la afordancia de flecha **al final de la fila** (trailing). Solo la tarjeta `General` MUST llevar el
chip de ícono: un cuadrado redondeado (radio 12) pintado con la state layer del rol Secondary al
16% (`bg-accent/16` o equivalente de token), con el ícono de búsqueda. Las tarjetas de Área MUST
NOT llevar chip.
(Previously: la primera pregunta MUST usar el mismo `scope_kind`/`area_id` que `QueryRequest`
transportaba —un único área— y no se podía sumar nada antes de preguntar; no se normaba el reinicio
sobre la misma URL. Antes, el contenido de cada card se centraba con la flecha al pie, y toda card
llevaba el chip `rounded-xl bg-secondary text-secondary-foreground`.)

#### Scenario: activar la tarjeta General navega con el scope general preseleccionado

- **GIVEN** la pantalla de inicio con la tarjeta `General` renderizada
- **WHEN** se hace clic o se la activa por teclado
- **THEN** la aplicación navega a `/chat?new=1&scope=general`
- _Verificación vitest:_ `test_general_card_navigates_to_chat_with_scope_general`

#### Scenario: activar una tarjeta de Área navega con esa área preseleccionada

- **GIVEN** una tarjeta de Área `Tecnología` (id `a-1`)
- **WHEN** se la activa
- **THEN** la aplicación navega a `/chat?new=1&scope=area&area_id=a-1`
- _Verificación vitest:_ `test_area_card_navigates_to_chat_with_its_area_preselected`

#### Scenario: la primera pregunta de la pestaña usa el scope preseleccionado sin reelegirlo

- **GIVEN** una pestaña abierta desde una tarjeta de Área `a-1`
- **WHEN** el usuario hace su primera pregunta sin tocar ningún selector
- **THEN** el `POST /query` resultante lleva una selección de exactamente una entrada: `a-1` como
  área completa
- _Verificación vitest:_ `test_first_query_from_a_scoped_card_carries_the_preselected_scope` —
  **a crear**

#### Scenario: la URL de una tarjeta no cambia al sumar áreas

- **GIVEN** una pestaña abierta desde la tarjeta `a-1`
- **WHEN** el usuario suma el área `a-2` en el selector
- **THEN** la URL sigue siendo `/chat?new=1&scope=area&area_id=a-1`
- _Verificación vitest:_ `test_home_card_url_stays_on_the_entry_area_after_adding_areas` — **a crear**

#### Scenario: toda card lleva la flecha trailing y solo General lleva el chip

- **GIVEN** la fila de tarjetas de scope con `General` y dos áreas
- **WHEN** se inspecciona cada una
- **THEN** las tres llevan `data-testid="module-card-arrow"` como último hijo de la fila
- **AND** solo `General` contiene el chip de ícono, y su fondo es la state layer de Secondary al 16%
- _Verificación vitest:_ `test_scope_cards_have_trailing_arrow_and_only_general_has_icon_tile` —
  **a crear**; reemplaza la herencia de `renders a right-arrow affordance` y del chip
  `bg-secondary`
