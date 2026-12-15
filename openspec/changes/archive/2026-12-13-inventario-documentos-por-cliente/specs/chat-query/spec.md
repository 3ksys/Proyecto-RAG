# Delta: chat-query

> **Change:** `inventario-documentos-por-cliente` (diseño D14 enmendado). El inventario persiste cada
> documento como `[nombre](#kb-source/<source_id>)`: un **token interno**, no una URL del API, para que
> la ruta de descarga pueda cambiar sin romper respuestas ya persistidas. `MessageBubble` intercepta
> ese `href` y lo vuelve un botón de descarga; todo otro enlace del markdown queda exactamente como
> hoy. El renderer `a` decía que los enlaces del markdown "no cambian"; se acota a esta única forma.
> Copy de UI en voseo.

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
enlaces que el propio markdown de `answer` contenga no son citas y no cambian, **salvo una única
forma**: un enlace cuyo `href` coincide **completo** con `^#kb-source/[0-9a-f-]{36}$` (el token de
descarga de `client-document-inventory`). Ese enlace MUST NOT renderizarse como `<a>`: con la prop
`onDownloadSource` presente MUST renderizarse como `<button type="button">` con el mismo estilo de
enlace, el texto del enlace como contenido y `aria-label="Descargar {texto}"`, y activarlo MUST llamar
a `onDownloadSource(sourceId)` con el id del token; sin la prop MUST renderizarse como texto inerte
(`<span>`, sin `href`, fuera del orden de tabulación). Cualquier otro `href` —incluido un fragmento
`#kb-source/` que no cumpla el patrón completo— MUST renderizarse exactamente como hoy.

`MessageBubble` y `SourceGroupList` son PUROS: reciben datos por props, no leen store ni llaman
API. `MessageBubble` recibe `answer: string | null`, `sources: QuerySource[]`, `confidence:
number | null`, `usage?`, `onOpenSources?`, `onDownloadSource?: (sourceId: string) => void`,
`actions?`.

**Jerarquía tipográfica del markdown.** La respuesta MUST conservar la jerarquía del markdown sin
depender de `@tailwindcss/typography` (no instalado: `prose` era un no-op y el preflight de Tailwind
borraba tamaños de título y viñetas). Cada elemento MUST declarar su estilo en el mapa `components`
de react-markdown de `MessageBubble`: títulos `h1`–`h6` en `text-body-lg font-bold` (negrita al tamaño
del cuerpo, Inter) con margen superior salvo el primero; párrafos con margen inferior salvo el
último; `ul` con `list-disc` y `ol` con `list-decimal`, ambos con sangría `pl-6` (también anidados);
`strong` en negrita y `em` en itálica; código en línea con fondo `bg-muted`; bloques `pre` con
`overflow-x-auto`; tablas envueltas en un contenedor `overflow-x-auto` con celdas `border-border`;
`blockquote` con regla izquierda y texto `text-muted-foreground`; enlaces con `text-primary underline`,
conservando el `urlTransform` por defecto (un `javascript:` sigue vaciado; el `href` de fragmento
`#kb-source/<uuid>` MUST llegar intacto al renderer `a`). Sólo tokens del sistema,
sin colores literales. Las citas inline MUST seguir resolviéndose dentro de cualquiera de esos
elementos (título, ítem de lista, celda, cita, negrita, itálica, texto de un enlace, código en
línea y bloque de código).

**Las citas se resuelven ANTES de interpretar el markdown.** `MessageBubble` MUST pasar `answer`
CRUDO por `renderAnswerWithCitations` (`§las-citas-inline-aceptan-corchetes-y-parentesis-resueltos`) y
entregarle a react-markdown un texto donde cada segmento `cite` se reemplazó por un token que lleva el
índice `n` de su grupo, mientras cada segmento `text` queda byte a byte idéntico (un paréntesis no
resuelto queda como texto, igual que en ese requirement).
Después, en cada nodo de texto renderizado, cada token MUST reemplazarse por el mismo `CitationChip` con
el mismo `n` y el mismo comportamiento al activarlo.

**Un corchete no resuelto NO se borra del texto crudo.** Borrarlo antes del markdown le quitaba al
delimitador de énfasis vecino su puntuación (`[`/`]`), y CommonMark dejaba de interpretarlo:
`**firmado [source: ghost.pdf]**` pasaba a texto plano con los `**` visibles, y `_importante_[source:
ghost.pdf]x` perdía la itálica. Cada corchete no resuelto MUST reemplazarse por un **token no resuelto**,
con los mismos dos delimitadores de puntuación que el token resuelto, que referencia una tabla lateral
con el texto ORIGINAL del marcador. En un nodo de texto de la prosa el token no resuelto MUST
renderizarse como nada (el corchete se descarta, como en
`§las-citas-inline-aceptan-corchetes-y-parentesis-resueltos`); dentro de código en línea o de un bloque
de código MUST renderizarse como el texto original del marcador, tal cual, porque el código muestra lo
que la respuesta dijo. Un token no resuelto que no referencia la tabla de esta respuesta MUST
renderizarse como texto, igual que un token ajeno.

El token MUST NOT contener ningún carácter con
significado markdown (`` _ * [ ] ( ) \ ` ~ # | < > ``), y sus dos delimitadores MUST ser puntuación
Unicode (categoría `P`, nunca de uso privado), de modo que el énfasis de la prosa pegada a una cita se
interprete igual que con el marcador original, que también abre y cierra con puntuación (`[`/`]`). Un
delimitador suelto, o un token cuyo `n` no nombra un grupo de la respuesta, MUST renderizarse como
texto sin romper el render. Un token dentro de código en línea o de un bloque de código MUST
renderizarse como chip, igual que en cualquier otro elemento. El render de una respuesta recién
generada y el de una persistida que se reabre MUST ser el mismo.

Motivo: el `X` de un marcador es un nombre de archivo de Drive
(`Copia_de_Tekiio_-_Contrato_firmado_-_Propuesta_Comercial_Lopez_Hnos_1.pdf`) cuyos pares `_…_` el
markdown interpretaba como énfasis: el marcador quedaba partido entre un nodo de texto y un `<em>`, los
guiones bajos se consumían y la cita se veía como texto crudo con fragmentos en itálica.

**Un token largo no ensancha la respuesta.** El contenedor de la respuesta y la raíz de
`MessageBubble` MUST llevar `min-w-0`, y el contenedor `break-words`, de modo que un nombre de archivo
sin espacios se parta en vez de empujar el ancho; el código largo y las tablas anchas scrollean dentro
de su propio contenedor (`frontend-app-shell §el-documento-nunca-desborda-en-horizontal`).

(Previously, `inventario-documentos-por-cliente`: todo enlace del markdown de `answer` se renderizaba
como `<a>` sin excepción y `MessageBubble` no recibía `onDownloadSource`.)

(Previously, `citas-antes-del-markdown`: las citas se resolvían DESPUÉS del markdown, sobre cada nodo
de texto ya renderizado; un `X` con un par `_…_` quedaba partido por el énfasis y no se volvía chip.)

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
- _Verificación vitest:_ `test_citation_chip_is_inert_without_a_sources_panel`

#### Scenario: cada fuente deduplicada produce una tarjeta de SourceGroupList que no es enlace, sin "Fuente #N"

- **GIVEN** `sources={[{source_url:'s3://b/a.pdf', chunk_index:1}, {source_url:'s3://b/b.pdf', chunk_index:3}]}` sin `onOpenSources`
- **WHEN** se renderiza `MessageBubble`
- **THEN** existen exactamente dos elementos `data-testid="source-group"`, ninguno es `<a>` ni contiene un
  `href` o `target="_blank"`
- **AND** ningún nodo del DOM contiene el texto literal "Fuente #1" ni "Fuente #3"
- _Verificación vitest:_ `test_message_bubble_renders_one_citation_per_source` (`MessageBubble.test.tsx`,
  renderiza el `MessageBubble` del GIVEN) y `test_renders_correct_number_of_groups`
  (`SourceGroupList.test.tsx`) — ambos **cuerpo modificado** (la aserción de enlace se invierte)

#### Scenario: ningún elemento de la superficie de citas enlaza a un source_url

- **GIVEN** un `MessageBubble` con citas `[1]` y `[2]` y el `SourcesDrawer` abierto con esas dos fuentes
- **WHEN** se recorren todos los elementos con atributo `href`
- **THEN** ninguno tiene como valor un `source_url` de la respuesta y ninguno lleva `target="_blank"`
- _Verificación vitest:_ `test_no_citation_surface_links_to_a_source_url` (`ChatPanel` con drawer)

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

#### Scenario: un nombre de archivo de Drive con pares de guiones bajos se vuelve chip

- **GIVEN** las fuentes `Copia_de_Tekiio_-_Contrato_firmado_-_Propuesta_Comercial_Lopez_Hnos_1.pdf` y
  `Copia_de_Tekiio_-_Solicitud_de_firma_-_Propuesta_Comercial_Grupo_Cordeiro-ecordeiro_grupocordeiro.com.ar.pdf`
- **AND** un `answer` con una lista numerada con negritas que cita la primera y la segunda con el
  marcador `KW` en `[source: X]` o en `(source: X)`
- **WHEN** se renderiza `MessageBubble`
- **THEN** cada ítem contiene su `cite-chip-{n}` (1 y 2), las negritas siguen siendo `strong`
- **AND** el DOM no contiene `[source:` ni `(source:`, no hay ningún `em`, y ningún fragmento del nombre
  de archivo (`Tekiio`, `Propuesta`) aparece como texto
- _Verificación vitest:_ `test_drive_filenames_with_underscore_pairs_become_chips_in_a_bold_numbered_list`
  (`it.each`, `MessageBubble-citations-before-markdown.test.tsx`)

#### Scenario: el énfasis real de la prosa se conserva junto a una cita

- **GIVEN** una fuente `Copia_de_Tekiio_-_Contrato_firmado_-_Propuesta_Comercial_Lopez_Hnos_1.pdf`
- **WHEN** se renderiza `"Es _importante_[source: X] y *clave* (source: X)."`
- **THEN** `importante` y `clave` están en un `em`, y hay dos `cite-chip-1`
- _Verificación vitest:_ `test_real_emphasis_next_to_a_citation_still_renders_as_markdown`

#### Scenario: la cita se resuelve en cualquier elemento del markdown

- **GIVEN** una fuente con nombre de Drive
- **WHEN** el marcador aparece dentro de un título, una celda de tabla, el texto de un enlace, una negrita,
  una itálica, una cita `>`, código en línea o un bloque de código
- **THEN** ese elemento contiene `cite-chip-1` y ningún delimitador del token queda visible
- _Verificación vitest:_ `test_citation_token_becomes_a_chip_in_every_markdown_context` (`it.each`)

#### Scenario: un delimitador suelto o un token ajeno se renderiza como texto

- **GIVEN** un `answer` que contiene un delimitador de token sin su par, o un token completo cuyo `n` no
  es un grupo de la respuesta
- **WHEN** se renderiza `MessageBubble`
- **THEN** el render no falla, ese texto aparece tal cual y no hay ningún chip para él
- _Verificación vitest:_ `test_stray_delimiter_or_foreign_token_renders_as_text` (`it.each`)

#### Scenario: un marcador no resuelto sigue su regla de siempre

- **GIVEN** una fuente `a.pdf`
- **WHEN** se renderiza `"Ver (fuente: el manual del proveedor) y [source: ghost.pdf]."`
- **THEN** `(fuente: el manual del proveedor)` aparece intacto, `[source: ghost.pdf]` no aparece y no
  hay ningún chip
- _Verificación vitest:_ `test_unresolved_markers_keep_their_rule_before_markdown`

#### Scenario: el énfasis pegado a un marcador no resuelto se conserva

- **GIVEN** una fuente con nombre de Drive y ninguna fuente `ghost.pdf`
- **WHEN** se renderiza `"Contrato **firmado [source: ghost.pdf]** ayer."` o
  `"Es _importante_[source: ghost.pdf]x fin."`
- **THEN** `firmado` está en un `strong` e `importante` en un `em`, respectivamente
- **AND** la columna de la respuesta no contiene `**` ni `_`, ni `ghost.pdf`, ni ningún delimitador de
  token, y no hay ningún chip
- _Verificación vitest:_ `test_emphasis_next_to_an_unresolved_marker_still_renders_as_markdown`
  (`it.each`, `MessageBubble-citations-before-markdown.test.tsx`)

#### Scenario: un marcador no resuelto dentro de código se muestra tal cual

- **GIVEN** una fuente con nombre de Drive y ninguna fuente `ghost.pdf`
- **WHEN** un bloque de código cercado, un bloque indentado o un código en línea contiene
  `firmado [source: X]` y `pendiente [source: ghost.pdf]`
- **THEN** ese código contiene el texto `pendiente [source: ghost.pdf]` tal cual
- **AND** la cita resuelta del mismo código sigue siendo `cite-chip-1`, y ningún delimitador de token
  queda visible
- _Verificación vitest:_ `test_unresolved_marker_inside_code_renders_verbatim` (`it.each`)

#### Scenario: reabrir una conversación persistida con nombres de Drive muestra chips que abren su grupo

- **GIVEN** un turno persistido cuyo `answer` cita dos nombres de Drive con pares `_…_`
- **WHEN** `ChatPanel` lo carga del servidor y se activa `cite-chip-2`
- **THEN** el panel de fuentes se abre con foco en el grupo 2, cuyo nombre es el del segundo documento
- _Verificación vitest:_ `test_persisted_turn_with_drive_filenames_opens_the_right_group`
  (`ChatPanel.test.tsx`)

#### Scenario: el token de descarga se vuelve un botón con onDownloadSource

- **GIVEN** `answer = "- [BRD Ripio.pdf](#kb-source/3f2c1a9e-0b1d-4c2e-9f00-123456789abc)"` y `onDownloadSource = fn`
- **WHEN** se renderiza `MessageBubble` y se activa el control con click, con Enter y con Espacio
- **THEN** es un `<button type="button">` sin `href`, con `aria-label="Descargar BRD Ripio.pdf"`, no hay ningún `<a>` en el DOM, y `fn` se llamó tres veces con `"3f2c1a9e-0b1d-4c2e-9f00-123456789abc"`
- _Verificación vitest:_ `test_kb_source_link_renders_a_download_button_with_the_prop` (`MessageBubble-markdown.test.tsx`) — **a crear**

#### Scenario: sin onDownloadSource el token es texto inerte

- **GIVEN** el mismo `answer` sin `onDownloadSource`
- **WHEN** se renderiza `MessageBubble`
- **THEN** el nombre se ve como texto en un `<span>`, sin `href`, no es `<a>` ni `<button>` y no está en el orden de tabulación
- _Verificación vitest:_ `test_kb_source_link_is_inert_text_without_the_prop` — **a crear**

#### Scenario: cualquier otro href queda como hoy

- **GIVEN** enlaces `https://ejemplo.com`, `#seccion`, `#kb-source/no-es-uuid` y `#kb-source/<uuid>/extra`, con `onDownloadSource` presente
- **WHEN** se renderiza `MessageBubble`
- **THEN** los cuatro son `<a>` con su `href` original y el estilo de enlace, y `onDownloadSource` nunca se llama
- _Verificación vitest (mutación obligatoria del anclaje `^…$` del patrón):_ `test_only_the_exact_kb_source_pattern_is_intercepted` — **a crear**

#### Scenario: el urlTransform por defecto conserva el href de fragmento

- **GIVEN** react-markdown con el `urlTransform` por defecto
- **WHEN** se renderiza `[x](#kb-source/<uuid>)` con un renderer `a` espía
- **THEN** el renderer recibe `href === "#kb-source/<uuid>"` sin alteraciones
- _Verificación vitest:_ `test_default_url_transform_keeps_the_kb_source_fragment` — **a crear**

## ADDED Requirements

### Requirement: la-descarga-desde-el-chat-se-cancela-al-desmontar

`ChatPanel` MUST cablear `onDownloadSource` de cada `MessageBubble` (mismo patrón que `onOpenSources`).
La descarga MUST vivir en `lib/api` (`downloadSource`): `authorizedFetch` a
`GET /sources/{source_id}/download`, lectura del cuerpo como blob, nombre tomado de
`Content-Disposition` (`filename*` con preferencia sobre `filename`), object URL y un `<a download>`
efímero que se activa y se descarta, y `revokeObjectURL` después. MUST NOT usar `useMutation`: cada
descarga MUST tener su propio `AbortController`, guardado en un `ref` y abortado en el cleanup del
efecto al desmontar; antes de crear el object URL MUST chequearse `signal.aborted`, y si está abortada
no se crea el object URL ni se dispara la descarga. Errores (voseo):

| Status | Mensaje |
|---|---|
| 404 | "No tenés acceso a este documento o ya no está disponible." |
| 429 | "Hiciste muchas descargas seguidas. Probá de nuevo en N segundos." (con `Retry-After`; sin la cabecera, "…en un rato.") |
| 503 | "No pudimos traer el documento ahora. Probá de nuevo en unos minutos." (el almacenamiento falló después de autorizar; el `detail` del servidor está en inglés y no se muestra) |
| otro | toast RFC 7807 existente (`§api-error-rfc7807-dispara-toast`) |

> Supuesto de spec: los textos de 404, 429 y 503 son propuesta de diseño en voseo, sin confirmación de
> producto; se pueden ajustar sin cambiar el comportamiento.

#### Scenario: una descarga exitosa usa el nombre del servidor y libera el object URL

- **GIVEN** un `fetch` falso que responde 200 con `Content-Disposition: attachment; filename="BRD.pdf"; filename*=UTF-8''BRD%20L%C3%B3pez.pdf`
- **WHEN** se activa la descarga desde un `MessageBubble` dentro de `ChatPanel`
- **THEN** se creó un `<a download="BRD López.pdf">`, se activó una vez y se llamó a `revokeObjectURL` con el mismo URL
- _Verificación vitest:_ `test_download_source_uses_the_server_filename_and_revokes_the_object_url` — **a crear**

#### Scenario: desmontar durante la descarga no crea el object URL

- **GIVEN** un `fetch` falso que resuelve después de que `ChatPanel` se desmonta
- **WHEN** la promesa resuelve
- **THEN** `createObjectURL` nunca se llamó, no se activó ningún `<a download>` y la señal quedó abortada
- _Verificación vitest (mutación obligatoria: quitar el chequeo de `signal.aborted`):_ `test_unmount_during_download_never_creates_the_object_url` — **a crear**

#### Scenario: 404 y 429 muestran su mensaje en voseo

- **GIVEN** un `fetch` falso que responde 404, y en otra corrida 429
- **WHEN** se activa la descarga
- **THEN** el toast muestra "No tenés acceso a este documento o ya no está disponible." y "Hiciste muchas descargas seguidas. Probá de nuevo en N segundos." respectivamente, sin crear object URL
- _Verificación vitest:_ `test_download_errors_show_voseo_toasts_for_404_and_429` — **a crear**

#### Scenario: una respuesta de inventario llegada solo por final se renderiza

- **GIVEN** un stream `meta, final` cuyo `final.answer` es un inventario con un token de descarga
- **WHEN** `ChatPanel` lo consume
- **THEN** el inventario se ve con su botón de descarga, sin chips ni tarjetas de fuentes
- _Verificación vitest:_ `test_final_only_inventory_answer_renders_with_download_buttons` — **a crear**
