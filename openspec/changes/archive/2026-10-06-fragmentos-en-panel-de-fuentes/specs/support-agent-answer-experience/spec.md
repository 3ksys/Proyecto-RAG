# Delta for support-agent-answer-experience

Base: `openspec/specs/support-agent-answer-experience/spec.md`. Fuente: decisiones del usuario del
2026-10-06 (brief del carril Medio) y `exploration.md`.

**Capability no listada en la exploración.** Se agrega porque dos MUST de este archivo dependen del
enlace que el cambio retira: `panel-de-fuentes-contrato-visual-del-rebrand` exige "un ícono de enlace"
en cada ítem (`:304-305`), y `source-drawer-card-exposes-rest-and-hover-focus-states` exige que la card
**reciba** foco de teclado (`:182`), cosa que una card que deja de ser `<a>` ya no puede hacer.

- **ADDED** `el-panel-muestra-el-texto-de-cada-fragmento`.
- **ADDED** `la-cita-inline-abre-el-panel-en-su-grupo`.
- **MODIFIED** `panel-de-fuentes-contrato-visual-del-rebrand`: sin ícono de enlace; la card no es enlace.
- **MODIFIED** `source-drawer-card-exposes-rest-and-hover-focus-states`: el estado sólido se dispara
  con hover o con foco **dentro** de la card.

`answer-sources-drawer-opens-without-new-fetch` se re-leyó **sin cambio**: el pill sigue abriendo el
panel sin fetch, y el subtítulo ("los fragmentos que la IA utilizó") pasa a ser literal.

## ADDED Requirements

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
- _Verificación vitest:_ `test_source_group_lists_each_fragment_text_clamped_to_three_lines` (`SourceGroupList.test.tsx`) — **a crear**

#### Scenario: Ver más expande y Ver menos recorta, con aria-expanded

- **GIVEN** un fragmento con texto, recortado
- **WHEN** el usuario activa "Ver más" con el teclado (Tab + Enter)
- **THEN** el texto deja de estar recortado, el botón dice "Ver menos" y tiene `aria-expanded="true"`
- **AND** al activarlo de nuevo vuelve a "Ver más", `aria-expanded="false"` y el recorte
- _Verificación vitest:_ `test_fragment_toggle_expands_and_collapses_with_aria_expanded` — **a crear**

#### Scenario: expandir un fragmento no expande los demás

- **GIVEN** un grupo con 2 fragmentos recortados
- **WHEN** se activa "Ver más" del primero
- **THEN** el segundo sigue recortado con `aria-expanded="false"`
- _Verificación vitest:_ `test_fragment_toggles_are_independent` — **a crear**

#### Scenario: un turno anterior al cambio muestra el texto de reemplazo

- **GIVEN** el panel abierto con `sources=[{source_url:'a.pdf', chunk_index:1}]` (sin `text`)
- **WHEN** se renderiza el grupo
- **THEN** el fragmento muestra exactamente "Texto no disponible para respuestas anteriores"
- **AND** no hay ningún botón "Ver más" en ese grupo
- **AND** un fragmento con `text: ""` (campo presente pero vacío) NO es un turno anterior: sigue el camino normal (párrafo vacío con su "Ver más") y no muestra el texto de reemplazo
- _Verificación vitest:_ `test_fragment_without_text_shows_the_legacy_fallback_copy` — **a crear**
- _Verificación vitest:_ `test_fragment_with_empty_text_is_not_the_legacy_fallback` (`SourceGroupList.test.tsx`)

#### Scenario: el texto del fragmento no se interpreta como markup

- **GIVEN** un fragmento con `text` `"**negrita** <b>x</b>"`
- **WHEN** se renderiza
- **THEN** el texto visible es literal y no existe ningún `<strong>` ni `<b>` dentro del fragmento
- _Verificación vitest:_ `test_fragment_text_renders_as_plain_text` — **a crear**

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
- _Verificación vitest:_ `test_citation_chip_opens_sources_drawer_focused_on_its_group` (`ChatPanel`) — **a crear**

#### Scenario: cerrar el panel devuelve el foco al chip

- **GIVEN** el panel abierto desde `cite-chip-2`
- **WHEN** el usuario presiona Escape
- **THEN** el panel se cierra y el foco vuelve a `cite-chip-2`
- _Verificación vitest:_ `test_closing_drawer_opened_from_a_chip_returns_focus_to_that_chip` — **a crear**

## MODIFIED Requirements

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
- _Verificación vitest:_ `test_sources_drawer_title_uses_headline_sm_display` — **a crear**

#### Scenario: cada ítem lleva borde Outline y su conteo de fragmentos

- **GIVEN** el drawer con 2 fuentes, una de 1 fragmento y otra de 3
- **WHEN** se renderizan los ítems
- **THEN** cada uno lleva borde Outline y radio 8, y muestran `1 fragmento` y `3 fragmentos`
- _Verificación vitest:_ `test_sources_drawer_items_have_outline_border_and_fragment_count` — **a crear**

#### Scenario: ningún ítem del panel es enlace ni lleva ícono de enlace

- **GIVEN** el drawer abierto con 2 fuentes
- **WHEN** se inspeccionan los ítems
- **THEN** ninguno es `<a>`, ninguno contiene un elemento con `href` ni `target="_blank"`, y ninguno contiene el ícono de enlace
- _Verificación vitest:_ `test_sources_drawer_items_are_not_links` (`SourcesDrawer.test.tsx`) — **a crear**
