# Delta for frontend-home

Base: `openspec/specs/frontend-home/spec.md`. Cambio: `rebrand-tekiio-ui`. Frame Figma `1868:2726`;
medidas exactas en `openspec/changes/rebrand-tekiio-ui/exploration.md` ("Inicio"). Los colores se
nombran por rol M3 (ver la convención de roles del delta de `frontend-design-system`).

La tarjeta del modo General **conserva el título `General`** (Figma `1868:2726`), aunque el chat
rotule ese mismo scope `Todas` (decisión del usuario del 2026-10-01,
`chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`). La diferencia es
deliberada; no se debe "unificar" ninguno de los dos rótulos.

- **MODIFIED** `module-card-navigates-to-chat → area-card-navigates-to-chat-with-scope-preselected`:
  la navegación no cambia; cambian el chip y la disposición de la card.
- **MODIFIED** `avatar-reuses-module-card-chip-pair`: la card ya no tiene chip compartible; el avatar
  conserva su par de clases y cambia de valores.
- **ADDED** `home-contrato-visual-del-rebrand`.

## MODIFIED Requirements

### Requirement: module-card-navigates-to-chat → area-card-navigates-to-chat-with-scope-preselected

> **Reescrito.** Las cards dejan de navegar todas al mismo `/chat` genérico: cada una preselecciona
> el scope de la consulta que abre.

La tarjeta `General` MUST navegar a `/chat?new=1&scope=general`. Cada tarjeta de Área MUST navegar
a `/chat?new=1&scope=area&area_id={id}`. La primera pregunta que el usuario haga en esa pestaña
MUST usar el scope preseleccionado sin que el usuario tenga que volver a elegirlo — mismo
`scope_kind`/`area_id` que `QueryRequest` ya transporta (`api-endpoints §post-query`,
`chat-query`), y el selector "Área de consulta" del chat MUST mostrar ese scope como elegido
(`chat-query §selector-area-de-consulta-en-una-consulta-nueva`). Cada card MUST llevar la
afordancia de flecha **al final de la fila** (trailing). Solo la tarjeta `General` MUST llevar el
chip de ícono: un cuadrado redondeado (radio 12) pintado con la state layer del rol Secondary al
16% (`bg-accent/16` o equivalente de token), con el ícono de búsqueda. Las tarjetas de Área MUST
NOT llevar chip.
(Previously: el contenido de cada card se centraba con la flecha al pie, y toda card llevaba el chip
`rounded-xl bg-secondary text-secondary-foreground`.)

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

- **GIVEN** una pestaña abierta desde una tarjeta de Área
- **WHEN** el usuario hace su primera pregunta sin tocar ningún selector de scope
- **THEN** el `POST /query` resultante lleva `scope_kind: "area"` y el `area_id` de esa tarjeta
- _Verificación vitest:_ `test_first_query_from_a_scoped_card_carries_the_preselected_scope` —
  **a crear**

#### Scenario: toda card lleva la flecha trailing y solo General lleva el chip

- **GIVEN** la fila de tarjetas de scope con `General` y dos áreas
- **WHEN** se inspecciona cada una
- **THEN** las tres llevan `data-testid="module-card-arrow"` como último hijo de la fila
- **AND** solo `General` contiene el chip de ícono, y su fondo es la state layer de Secondary al 16%
- _Verificación vitest:_ `test_scope_cards_have_trailing_arrow_and_only_general_has_icon_tile` —
  **a crear**; reemplaza la herencia de `renders a right-arrow affordance` y del chip
  `bg-secondary`

### Requirement: avatar-reuses-module-card-chip-pair

El avatar del menú de usuario MUST ser un círculo de 36px con fondo del rol Secondary Container
(`bg-secondary`) e iniciales en el color Secondary (`text-secondary-foreground`), 14 Semibold. El
par de clases no cambia respecto de la base; cambian sus valores (`#1f3331` / `#a8bebb`). El avatar
MUST NOT volver al círculo claro relleno (`bg-accent`/`text-accent-foreground`). Se especifica el
PAR de tokens, no el hex: contraste medido en `token-contrast.test.ts`
(`secondary-foreground / secondary is >= 4.5:1`, ≈6.8:1 con los valores nuevos).
(Previously: el avatar reutilizaba el MISMO par que el chip de icono de la card de módulo; con el
rebrand la card ya no tiene ese chip, así que el acople se retira y el par queda fijado por sí mismo.)

#### Scenario: el avatar usa el par Secondary Container, no el círculo claro

- **GIVEN** el menú de usuario cerrado (avatar visible)
- **WHEN** se inspecciona su clase
- **THEN** contiene `bg-secondary`/`text-secondary-foreground` y NO `bg-accent`/`text-accent-foreground`
- _Verificación vitest:_ `test_avatar_uses_secondary_container_pair: bg-secondary/text-secondary-foreground, not the previous light bg-accent fill` (`UserMenuClient.test.tsx`) — EXISTENTE

#### Scenario: el par del avatar cumple contraste con los valores nuevos

- **GIVEN** `globals.css` después del rebrand
- **WHEN** se computa `secondary-foreground / secondary`
- **THEN** es ≥4.5:1
- _Verificación vitest:_ `secondary-foreground / secondary is >= 4.5:1` (`token-contrast.test.ts`) — EXISTENTE

## ADDED Requirements

### Requirement: home-contrato-visual-del-rebrand

La pantalla de inicio MUST renderizar, debajo del saludo (headline-lg display de dos líneas, con el
subtítulo en `title-lg` display regular), una grilla de 3 columnas en la que la tarjeta `General`
**ocupa las 3 columnas**. La tarjeta `General` MUST llevar fondo On Secondary Fixed, borde de 1,5px
en On Primary, título en `title-lg` display y la descripción en `title-md`/body. Cada tarjeta de Área
MUST ser horizontal (título + flecha), con fondo Surface y borde de 1px en On Secondary. La tarjeta
del área propia (`is_own_area: true`) MUST llevar borde de 1px en On Primary Container y el chip
"Tu área" con la state layer de On Primary Container al 16% y texto On Primary Container. El texto
del chip MUST ser exactamente `Tu área` (el `Tú area` de Figma es un error de copy).

#### Scenario: General ocupa la fila completa

- **GIVEN** un sujeto con dos áreas concedidas
- **WHEN** la pantalla renderiza
- **THEN** la tarjeta `General` lleva la clase de span de 3 columnas y las de Área no
- _Verificación vitest:_ `test_general_card_spans_the_full_grid_row` — **a crear**

#### Scenario: la tarjeta del área propia lleva borde y chip On Primary Container

- **GIVEN** una tarjeta con `is_own_area: true` y otra con `false`
- **WHEN** se inspeccionan
- **THEN** solo la primera lleva el borde On Primary Container y el chip con texto exacto `Tu área`
- **AND** ningún nodo contiene `Tú area`
- _Verificación vitest:_ `test_own_area_card_has_on_primary_container_border_and_tu_area_chip` — **a crear**

#### Scenario: la geometría se verifica por inspección visual

- **GIVEN** que `jsdom` no calcula layout
- **WHEN** se compara la pantalla con el frame `1868:2726`
- **THEN** columnas de 400px, gap 32 y el centrado vertical coinciden
- _Verificación:_ QA visual documentada en la fase de verify; sin aserción de vitest posible
