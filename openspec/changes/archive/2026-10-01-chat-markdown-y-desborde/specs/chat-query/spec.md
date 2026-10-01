# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Cambio: `chat-markdown-y-desborde` (carril Chico: sin
migración, sin capability nueva, sin auth/RLS). Origen: QA del deploy de dev, 2026-10-01 — dos
defectos contra los criterios del ticket del rebrand ("mantener jerarquía tipográfica y legibilidad
en respuestas", "no rompe el layout").

**Qué pierde el usuario que hoy tiene: nada.** Las citas siguen inline y enlazadas, los enlaces
conservan su `href` y su saneamiento, y el código largo pasa de desbordar la página a scrollear en su
propio bloque.

- **MODIFIED** `render-answer-y-sources-como-citaciones`.

## MODIFIED Requirements

### Requirement: render-answer-y-sources-como-citaciones (modificado por `figma-conversation-domain`)

Cuando `useQueryKnowledge` (o la carga de historial del servidor) provee una respuesta,
`MessageBubble` MUST renderizar `answer` como markdown, **sin card de fondo** (texto en body-lg
directamente sobre el fondo de la página), con las citas inline resueltas por el chip local
`CitationChip`: un badge redondo con fondo del rol Secondary y texto On Secondary (label-sm, ancho
mínimo 16px), `<a href={source_url} target="_blank" rel="noopener noreferrer">`,
`data-testid="cite-chip-{n}"`. Además, por cada fuente deduplicada por `source_url`, MUST renderizar
una tarjeta numerada de `SourceGroupList` (`data-testid="source-group"`, también
`<a target="_blank" rel="noopener noreferrer">`) — inline cuando no hay drawer conectado
(`onOpenSources` ausente), o suprimida ahí y movida a `SourcesDrawer` cuando sí lo está. El texto
visible de una tarjeta MUST ser el índice numerado y el conteo de fragmentos ("N fragmentos"/"1
fragmento"), no el literal "Fuente #N".

`MessageBubble` y `SourceGroupList` son PUROS: reciben datos por props, no leen store ni llaman
API. `MessageBubble` recibe `answer: string | null`, `sources: QuerySource[]`, `confidence:
number | null`, `usage?`, `onOpenSources?`, `actions?`.

**Jerarquía tipográfica del markdown.** La respuesta MUST conservar la jerarquía del markdown sin
depender de `@tailwindcss/typography` (no instalado: `prose` era un no-op y el preflight de Tailwind
borraba tamaños de título y viñetas). Cada elemento MUST declarar su estilo en el mapa `components`
de react-markdown de `MessageBubble`: títulos `h1`–`h6` en `text-body-lg font-bold` (negrita al tamaño
del cuerpo, Inter) con margen superior salvo el primero; párrafos con margen inferior salvo el
último; `ul` con `list-disc` y `ol` con `list-decimal`, ambos con sangría `pl-6` (también anidados);
`strong` en negrita y `em` en itálica; código en línea con fondo `bg-muted`; bloques `pre` con
`overflow-x-auto`; tablas envueltas en un contenedor `overflow-x-auto` con celdas `border-border`;
`blockquote` con regla izquierda y texto `text-muted-foreground`; enlaces con `text-primary underline`,
conservando el `urlTransform` por defecto (un `javascript:` sigue vaciado). Sólo tokens del sistema,
sin colores literales. Las citas inline MUST seguir resolviéndose dentro de cualquiera de esos
elementos (título, ítem de lista, celda, cita).

**Un token largo no ensancha la respuesta.** El contenedor de la respuesta y la raíz de
`MessageBubble` MUST llevar `min-w-0`, y el contenedor `break-words`, de modo que un nombre de archivo
sin espacios se parta en vez de empujar el ancho; el código largo y las tablas anchas scrollean dentro
de su propio contenedor (`frontend-app-shell §el-documento-nunca-desborda-en-horizontal`).

(Previously: no se normaba la jerarquía del markdown — el contenedor declaraba `prose prose-sm` sin el plugin que lo implementa. Antes: la cita inline era un "superíndice teal `[n]`" y no se normaba la superficie de la
respuesta. Antes de eso nombraba `SourceCitation` con label "Fuente #N".)

#### Scenario: MessageBubble renderiza el answer como markdown

- **GIVEN** `<MessageBubble answer="Un acorde es..." sources={[]} confidence={0.82} />`
- **WHEN** se renderiza
- **THEN** el texto "Un acorde es..." está visible en el DOM
- _Verificación vitest:_ `MessageBubble.test.tsx`

#### Scenario: la cita inline es un badge Secondary enlazado, sin superíndice

- **GIVEN** un `answer` con la cita `[1]` y una fuente
- **WHEN** se renderiza `MessageBubble`
- **THEN** `cite-chip-1` es un `<a>` con `target="_blank"`, lleva `bg-accent`/`text-accent-foreground`
  y no está envuelto en `<sup>`
- **AND** el contenedor de la respuesta no lleva `bg-card` ni `bg-secondary`
- _Verificación vitest:_ `test_citation_chip_is_a_secondary_badge_and_answer_has_no_card`
  (`MessageBubble.test.tsx`)

#### Scenario: cada fuente deduplicada produce una tarjeta de SourceGroupList enlazada, sin "Fuente #N"

- **GIVEN** `sources={[{source_url:'s3://b/a.pdf', chunk_index:1}, {source_url:'s3://b/b.pdf', chunk_index:3}]}` sin `onOpenSources`
- **WHEN** se renderiza `MessageBubble`
- **THEN** existen exactamente dos elementos `data-testid="source-group"`, cada uno un `<a>` con
  `target="_blank"` y `rel` incluyendo `noopener`/`noreferrer`
- **AND** ningún nodo del DOM contiene el texto literal "Fuente #1" ni "Fuente #3"
- _Verificación vitest:_ `SourceGroupList.test.tsx`

#### Scenario: con onOpenSources provisto, las tarjetas no se duplican inline

- **GIVEN** `<MessageBubble ... onOpenSources={fn} />` con al menos una fuente
- **WHEN** se renderiza
- **THEN** no existe ningún `data-testid="source-group"` dentro de `MessageBubble` (las tarjetas
  viven en `SourcesDrawer`, no en el bubble)
- _Verificación vitest:_ `MessageBubble.test.tsx`

#### Scenario: la respuesta conserva la jerarquía tipográfica del markdown

- **GIVEN** un `answer` con `## Técnicas`, una lista `- **Consultar**: …`, una lista numerada, un
  bloque de código, una tabla y una cita `>`
- **WHEN** se renderiza `MessageBubble`
- **THEN** el `h2` lleva `text-body-lg` y `font-bold`; el `ul` lleva `list-disc pl-6`; el `ol`
  `list-decimal pl-6`; el `pre` `overflow-x-auto`; la tabla está envuelta en un `overflow-x-auto`
- **AND** una cita `[source: X]` dentro de un ítem de lista y dentro de un título sigue siendo un
  `cite-chip-{n}` inline
- _Verificación vitest:_ `test_headings_render_bold_at_body_size`,
  `test_unordered_list_has_disc_bullets`, `test_ordered_list_has_decimal_numbers`,
  `test_nested_list_keeps_its_own_indent`, `test_code_block_scrolls_in_place_and_inline_code_is_tinted`,
  `test_table_is_wrapped_in_a_horizontal_scroller`, `test_blockquote_has_a_left_rule_and_muted_text`,
  `test_links_keep_href_get_link_styling_and_unsafe_protocols_stay_stripped`,
  `test_citations_stay_inline_inside_a_list_item_and_a_heading` (`MessageBubble-markdown.test.tsx`)

#### Scenario: un token largo no ensancha la respuesta

- **GIVEN** un `answer` con un nombre de archivo de más de 50 caracteres sin espacios
- **WHEN** se renderiza `MessageBubble`
- **THEN** el contenedor de la respuesta lleva `min-w-0` y `break-words` y no lleva ninguna clase `prose`
- _Verificación vitest:_ `test_answer_column_shrinks_and_wraps_long_tokens_without_dead_prose`
  (`MessageBubble-markdown.test.tsx`)
