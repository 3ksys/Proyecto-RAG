# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Fuente: decisiones del usuario del 2026-10-06 (brief del
carril Medio) y `exploration.md`.

- **ADDED** `query-source-transporta-el-texto-opcional-y-la-agrupacion-lo-conserva`.
- **MODIFIED** `render-answer-y-sources-como-citaciones`: ni la cita inline ni las tarjetas son
  enlaces; la cita abre el panel en su grupo.
- **MODIFIED** `e2e-flujo-chat-completo-analyst`: "tarjeta enlazada"/"fuente enlazada" pasa a
  "fuente con su texto".

**`types-api-espeja-contrato-backend-frozen` no se modifica**: exige que `QuerySource` contenga
**al menos** `source_url` y `chunk_index` (`:146-147`), y un `text` opcional no contradice ese MUST.
El campo nuevo se norma en el ADDED de abajo.

**Prosa no normativa que queda rancia y este delta no puede tocar:** la "Nota de testing" (`:113-115`)
dice "al menos una tarjeta enlazada de fuente". No es un requirement; se reconcilia al archivar.

## ADDED Requirements

### Requirement: query-source-transporta-el-texto-opcional-y-la-agrupacion-lo-conserva

`QuerySource` en `types/api.ts` MUST declarar `text?: string`: opcional, porque los turnos anteriores
a este cambio no lo traen (`query-answering §las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual`).
`groupSources` (`lib/citations.ts`) MUST conservar, para cada fragmento de cada grupo, su `text` tal
como llegó (incluida su ausencia), en el mismo orden de aparición; MUST NOT reconstruir el fragmento
con sólo `source_url` y `chunk_index`. La deduplicación por `source_url` y la numeración por primera
aparición no cambian.

#### Scenario: groupSources conserva el texto de cada fragmento

- **GIVEN** `[{source_url:'a.pdf', chunk_index:1, text:'uno'}, {source_url:'b.pdf', chunk_index:0, text:'dos'}, {source_url:'a.pdf', chunk_index:4, text:'tres'}]`
- **WHEN** se llama `groupSources`
- **THEN** el grupo 1 (`a.pdf`) tiene fragmentos con textos `['uno', 'tres']` en ese orden y el grupo 2 (`b.pdf`) `['dos']`
- _Verificación vitest:_ `test_group_sources_preserves_fragment_text_per_chunk` (tests de `lib/citations`) — **a crear**

#### Scenario: un fragmento sin texto sigue sin texto después de agrupar

- **GIVEN** `[{source_url:'a.pdf', chunk_index:1}]` (turno anterior al cambio)
- **WHEN** se llama `groupSources`
- **THEN** el único fragmento del grupo no trae `text` (ni cadena vacía inventada) y el grupo se numera `1`
- _Verificación vitest:_ `test_group_sources_keeps_text_absent_for_legacy_chunks` — **a crear**

#### Scenario: QuerySource acepta citas con y sin texto

- **GIVEN** `types/api.ts` con `QuerySource`
- **WHEN** se asignan `{ source_url: 'a.pdf', chunk_index: 2, text: 'x' }` y `{ source_url: 'a.pdf', chunk_index: 2 }`
- **THEN** ambos compilan (`tsc --noEmit` exit 0)
- _Verificación:_ `tsc --noEmit` (`npm run typecheck`, gate de CI en `.gitlab/ci/lint.yml`) — la forma de una interfaz no es observable desde vitest

## MODIFIED Requirements

### Requirement: render-answer-y-sources-como-citaciones (modificado por `figma-conversation-domain`)

Cuando `useQueryKnowledge` (o la carga de historial del servidor) provee una respuesta,
`MessageBubble` MUST renderizar `answer` como markdown, **sin card de fondo** (texto en body-lg
directamente sobre el fondo de la página), con las citas inline resueltas por el chip local
`CitationChip`: un badge redondo con fondo del rol Secondary y texto On Secondary (label-sm, ancho
mínimo 16px), `data-testid="cite-chip-{n}"`. Cuando hay panel de fuentes conectado
(`onOpenSources` presente), el chip MUST ser un `<button type="button">` con nombre accesible que
incluye `n`, y activarlo (click, Enter o Espacio) MUST abrir el panel posicionado en el grupo `n`
(`support-agent-answer-experience §la-cita-inline-abre-el-panel-en-su-grupo`). Sin panel conectado,
el chip MUST ser un badge no interactivo. Además, por cada fuente deduplicada por `source_url`, MUST
renderizar una tarjeta numerada de `SourceGroupList` (`data-testid="source-group"`) — inline cuando
no hay drawer conectado (`onOpenSources` ausente), o suprimida ahí y movida a `SourcesDrawer` cuando sí
lo está. El texto visible de una tarjeta MUST ser el índice numerado y el conteo de fragmentos ("N
fragmentos"/"1 fragmento"), no el literal "Fuente #N", seguido del texto de sus fragmentos
(`support-agent-answer-experience §el-panel-muestra-el-texto-de-cada-fragmento`).

**Nada en el chat enlaza a `source_url`.** `source_url` es un nombre de archivo, no una URL navegable
(la ingesta lo puebla con el nombre del archivo), así que ni el chip ni la tarjeta MUST ser un `<a>`,
llevar `href` ni `target="_blank"`, y ningún elemento renderizado por `MessageBubble`,
`SourceGroupList` o `SourcesDrawer` MUST tener un `href` igual a un `source_url` de la respuesta. Los
enlaces que el propio markdown de `answer` contenga no son citas y no cambian.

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

(Previously, `fragmentos-en-panel-de-fuentes`: el chip era `<a href={source_url} target="_blank"
rel="noopener noreferrer">` y cada tarjeta de `SourceGroupList` también era un `<a target="_blank">`
al `source_url`; esos enlaces apuntaban a un nombre de archivo relativo y estaban rotos.)

(Previously: no se normaba la jerarquía del markdown — el contenedor declaraba `prose prose-sm` sin el plugin que lo implementa. Antes: la cita inline era un "superíndice teal `[n]`" y no se normaba la superficie de la
respuesta. Antes de eso nombraba `SourceCitation` con label "Fuente #N".)

#### Scenario: MessageBubble renderiza el answer como markdown

- **GIVEN** `<MessageBubble answer="Un acorde es..." sources={[]} confidence={0.82} />`
- **WHEN** se renderiza
- **THEN** el texto "Un acorde es..." está visible en el DOM
- _Verificación vitest:_ `MessageBubble.test.tsx`

#### Scenario: la cita inline es un badge Secondary que no es enlace, sin superíndice

- **GIVEN** un `answer` con la cita `[1]`, una fuente y `onOpenSources` provisto
- **WHEN** se renderiza `MessageBubble`
- **THEN** `cite-chip-1` es un `<button>` sin `href` ni `target`, lleva `bg-accent`/`text-accent-foreground`
  y no está envuelto en `<sup>`
- **AND** el contenedor de la respuesta no lleva `bg-card` ni `bg-secondary`
- _Verificación vitest:_ `test_citation_chip_is_a_secondary_badge_and_answer_has_no_card`
  (`MessageBubble.test.tsx`) — test EXISTENTE, **cuerpo modificado** (`<a>`/`target` → `<button>` sin `href`)

#### Scenario: sin panel conectado la cita inline no es interactiva

- **GIVEN** un `answer` con la cita `[1]` y una fuente, sin `onOpenSources`
- **WHEN** se renderiza `MessageBubble`
- **THEN** `cite-chip-1` no es `<a>` ni `<button>`, no tiene `href` y no está en el orden de tabulación
- _Verificación vitest:_ `test_citation_chip_is_inert_without_a_sources_panel` — **a crear**

#### Scenario: cada fuente deduplicada produce una tarjeta de SourceGroupList que no es enlace, sin "Fuente #N"

- **GIVEN** `sources={[{source_url:'s3://b/a.pdf', chunk_index:1}, {source_url:'s3://b/b.pdf', chunk_index:3}]}` sin `onOpenSources`
- **WHEN** se renderiza `MessageBubble`
- **THEN** existen exactamente dos elementos `data-testid="source-group"`, ninguno es `<a>` ni contiene un
  `href` o `target="_blank"`
- **AND** ningún nodo del DOM contiene el texto literal "Fuente #1" ni "Fuente #3"
- _Verificación vitest:_ `SourceGroupList.test.tsx` — **cuerpo modificado** (la aserción de `<a target="_blank">` se invierte)

#### Scenario: ningún elemento de la superficie de citas enlaza a un source_url

- **GIVEN** un `MessageBubble` con citas `[1]` y `[2]` y el `SourcesDrawer` abierto con esas dos fuentes
- **WHEN** se recorren todos los elementos con atributo `href`
- **THEN** ninguno tiene como valor un `source_url` de la respuesta y ninguno lleva `target="_blank"`
- _Verificación vitest:_ `test_no_citation_surface_links_to_a_source_url` (`ChatPanel` con drawer) — **a crear**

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

---

### Requirement: e2e-flujo-chat-completo-analyst (modificado por `figma-conversation-domain`)

El test E2E MUST verificar el flujo completo del chat para `analyst`: login mock OIDC → `/chat`
→ el usuario escribe y envía una pregunta → aparece el `Spinner` →
aparece la respuesta con `answer`, al menos una tarjeta de fuente con el texto de su fragmento
(producida por `SourceGroupList` o, si el drawer está conectado, accesible al abrir el pill
"Fundamentado en N fuentes") y el `ConfidenceBadge`. La tarjeta MUST NOT ser un enlace. El test MUST
usar un backend de test que responda `POST /query` con `conversation_id` y `message_id` (además de
`answer`/`sources`/`confidence`), y cuyas `sources` lleven `text`, para que `ChatPanel` pueda adoptar
la identidad de turno para seguimiento.

(Previously, `fragmentos-en-panel-de-fuentes`: exigía "al menos una tarjeta enlazada de fuente" y que
"una fuente enlazada" fuera alcanzable; el mock no llevaba `text`.)

(Previously, `hide-chat-collection-selector`: el flujo incluía *"`/chat` resuelve un `activeCollectionId`"* y el WHEN
*"selecciona proyecto"*; el chat ya no ofrece ni autoselecciona colección.)

(Previously: exigía "al menos una `SourceCitation`" y un `<a>` verificado directamente en el
bubble; el componente no existe y la fuente puede vivir detrás del drawer.)

#### Scenario: analyst pregunta y ve respuesta con el texto de la fuente y confidence

- GIVEN mock OIDC con `roles: {'proj-test': 'analyst'}`, `project_ids: ['proj-test']`
- AND mock backend que retorna `{ answer: '...', sources: [{source_url:'teoria-musical.pdf', chunk_index:1, text:'Un acorde mayor...'}], confidence: 0.75, conversation_id: 'c-1', message_id: 'm-1', status: 'ok' }`
- WHEN el usuario navega, escribe y envía una pregunta (no hay ningún control de colección que elegir)
- THEN aparece el `Spinner`, luego la respuesta, y la tarjeta de la fuente muestra "Un acorde mayor..." (inline o vía
  el pill "Fundamentado en N fuentes" que abre el drawer), sin ningún `link` a `teoria-musical.pdf`
- AND el `ConfidenceBadge` muestra "Alta"
- _Verificación playwright:_ `analyst-flow.spec.ts` — **cuerpo modificado** (hoy busca `getByRole("link", { name: /teoria-musical\.pdf/ })`, `:88`)
