# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Cambio: `rebrand-tekiio-ui`. Frames Figma `1873:18619`
(vacío), `1873:18676`/`1873:18677` (conversación), `909:22129` (variante por área); medidas en
`openspec/changes/rebrand-tekiio-ui/exploration.md` ("Chat").

Este cambio **aterriza el selector "Área de consulta"** que los specs vigentes difieren a "PR6a".
Sin cambio de backend: `/query` ya acepta `scope_kind` + `area_id`
(`api-endpoints §post-query`), `chat/page.tsx` ya resuelve el scope de la URL
(`resolveScopeFromUrl`) y `ChatPanel` ya lee el scope de una conversación existente de su propia
fila (`resolvedConversationRow`). Lo que falta es el control, y que los specs dejen de afirmar que
no existe.

**Por qué cambiar de área en una conversación existente abre una conversación nueva.** La
conversación persiste un único par `(scope_kind, area_id)` y `/query` autoriza y recupera con el
scope **del request**: para una conversación existente el router no compara ese scope con el
persistido (`apps/backend/src/mobeats_kb/api/routers/query.py:352-366`). Un seguimiento con otro
scope respondería desde otra área bajo una fila que dice lo contrario — la "fila mentirosa" que
ADR-040 rechaza. Por eso el cliente MUST mandar siempre el scope persistido en un seguimiento, y
elegir otra área MUST abrir una conversación nueva.

**Rótulo del modo General en el chat: `Todas` (decisión del usuario, 2026-10-01).** En la UI del
chat —la opción del selector "Área de consulta" y la etiqueta de área del historial— el modo
`scope_kind: "general"` se rotula **`Todas`**, como en Figma. El usuario lo decidió el 2026-10-01
apartándose del vocabulario de `docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`
§6.5.5 (`:610`, fila *"`Todas` … → El modo se llama **General**"*). La correspondencia es exacta en
las dos direcciones: `Todas` ⇔ `scope_kind: "general"` (sin `area_id`). La tarjeta de inicio
**conserva** el título `General` (Figma `1868:2726`); el nombre del modo en el dominio y en la API
sigue siendo General. Esta es la única diferencia de rótulo entre las dos pantallas y es deliberada.

- **MODIFIED** `sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`: la fila General pasa
  a rotularse `Todas`; se registra la decisión.
- **MODIFIED** `selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`: retira la
  frase "PR6a NO entra acá" y ubica el selector junto a "Área de consulta".
- **MODIFIED** `use-query-knowledge-mutation-solo-en-lib-api`: el body declara el scope elegido, con
  `area_id` si y solo si es de área (el árbol ya lo hace; el spec decía "siempre General").
- **MODIFIED** `render-answer-y-sources-como-citaciones (modificado por `figma-conversation-domain`)`:
  la cita inline deja de ser "superíndice teal".
- **MODIFIED** `user-question-bubble-uses-accent-token-pair (agregado por `figma-support-agent-migration`)`:
  la burbuja pasa al par Secondary Container.
- **ADDED** `selector-area-de-consulta-single-select`, `selector-area-de-consulta-en-una-consulta-nueva`,
  `selector-area-de-consulta-en-una-conversacion-existente`, `chat-contrato-visual-del-rebrand`.

## MODIFIED Requirements

### Requirement: selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat

El componente `CollectionSelector` MUST ser puro: recibe `collectionIds: string[]`,
`activeCollectionId: string | null` y `onSelect: (id: string) => void` por props. MUST NOT leer el store
ni hacer fetch internamente.

**La lista MUST salir del conjunto RESUELTO en el servidor** —`GET /collections`, vía
`lib/api/useCollections`— y MUST NOT salir de `claims.project_ids`, que ya no existe. Es la misma fuente
de la que ya salían los NOMBRES en esa misma página, así que desaparece la posibilidad de que la
lista de ids y la de nombres discrepen.

El `collectionStore` MUST persistir el `activeCollectionId` entre renders (Zustand).

**SIN COLECCIÓN ELEGIDA, EL SELECTOR MUST MOSTRAR UNA OPCIÓN VACÍA DE PLACEHOLDER** con el texto
**"Elegí una colección"**, y **MUST NOT** mostrar como elegida a ninguna colección. "Sin colección
elegida" incluye dos casos: `activeCollectionId` nulo, y un `activeCollectionId` que **no está** en
la lista recibida (por ejemplo, una colección persistida en el store que la pantalla filtra).

El placeholder **MUST NOT** poder elegirse como colección: elegirlo **MUST NOT** invocar `onSelect`,
y en particular **MUST NOT** invocarlo con la cadena vacía. **Con una colección elegida** que está en
la lista, el placeholder **MUST NOT** ofrecerse y las opciones son exactamente las colecciones.

**Elegir la primera colección de la lista MUST invocar `onSelect` con su id**, igual que cualquier
otra.

**LA COPY VISIBLE DEL SELECTOR MUST DECIR "COLECCIÓN", NO "PROYECTO".** Alcanza a su rótulo, a su
`aria-label`, a su mensaje de lista vacía y a su placeholder. Es deriva de nomenclatura del renombre
ADR-040, no una decisión.

**Y "proyecto" NO se borra del producto.** `personal-projects` es una capability distinta y viva —el
agrupador **estrictamente personal** de conversaciones—, con su propia pantalla, su propio endpoint y
su propio rótulo "Proyectos". Este requirement alcanza **sólo** al selector de colección y a la copy
que lo acompaña; tocar los textos de proyectos personales sería un renombre semánticamente falso.
Lo mismo vale para el nombre del módulo `projects.py` y para las rutas de API: **MUST NOT**
renombrarse en este cambio.

Cuando se lo renderiza con una lista vacía, `CollectionSelector` MUST mostrar un mensaje informativo
que nombre **colecciones** (o su equivalente i18n).

**Y con la lista vacía, ni el selector ni la página que lo monta MUST deshabilitar el submit de la
pregunta ni ocultar la conversación (A5).** El conjunto vacío es una configuración **legal**
(`general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`,
`conversation-endpoints §el-titular-de-conjunto-vacio-alcanza-su-propio-historial`), no un estado de
error, y la consulta en modo General no necesita ninguna colección. La regla de pantalla completa
está en `§las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`.

**Ubicación y coexistencia.** En las rutas de chat, el selector de colección MUST mostrarse en la
barra superior **junto a** "Área de consulta" (`§selector-area-de-consulta-single-select`), y solo
cuando el usuario tiene más de una colección. Los dos controles son independientes: cambiar uno
MUST NOT cambiar el valor del otro. El selector de colección MUST adoptar los tokens y la escala
tipográfica del rebrand sin cambiar su comportamiento.

El selector **es un `<select>` nativo**, así que MUST conservar su clase `bg-*` **incondicional en su
propio tag**: el escaneo de `native-control-themed-background` es textual y un `bg-*` movido a una
constante o a una condición es invisible para el guard. Agregar el placeholder o reestilizarlo no es
excusa para tocar esa propiedad.
(Previously: el requirement declaraba *"El rediseño del selector de scope hacia 'Área de consulta'
sigue siendo PR6a y NO entra acá"*, y el selector vivía en una fila de encabezado propia de la
página con el título "Chat".)

#### Scenario: CollectionSelector renderiza las colecciones del conjunto resuelto

- **GIVEN** `<CollectionSelector collectionIds={['proj-1', 'proj-2']} activeCollectionId="proj-1" onSelect={vi.fn()} />`
- **WHEN** se renderiza el componente
- **THEN** aparecen exactamente dos opciones: "proj-1" y "proj-2", sin placeholder
- **AND** "proj-1" está marcado como seleccionado (aria-selected o valor del select)
- _Verificación vitest:_ `test_collection_selector_renders_the_resolved_collection_ids` — **EXISTENTE**

#### Scenario: CollectionSelector llama onSelect al cambiar la selección

- **GIVEN** `<CollectionSelector collectionIds={['p1', 'p2']} activeCollectionId="p1" onSelect={spy} />`
- **WHEN** el usuario selecciona "p2"
- **THEN** `spy` es llamado con `"p2"`
- _Verificación vitest:_ `test_collection_selector_calls_on_select_with_new_id` — **EXISTENTE**

#### Scenario: sin colección elegida, el selector muestra el placeholder y ninguna colección

- **GIVEN** `<CollectionSelector collectionIds={['p1', 'p2']} activeCollectionId={null} onSelect={spy} />`,
  y por separado el mismo con `activeCollectionId="p9"` (ausente de la lista)
- **WHEN** se renderiza
- **THEN** la opción mostrada es "Elegí una colección", y ni "p1" ni "p2" figura como seleccionada
- _Verificación vitest:_ `test_collection_selector_without_a_selection_shows_the_placeholder`

#### Scenario: sin colección elegida, elegir la primera colección dispara onSelect

- **GIVEN** `<CollectionSelector collectionIds={['p1', 'p2']} activeCollectionId={null} onSelect={spy} />`
- **WHEN** el usuario selecciona "p1"
- **THEN** `spy` es llamado exactamente una vez con `"p1"`
- _Verificación vitest:_ `test_collection_selector_selecting_the_first_collection_calls_on_select`

#### Scenario: el placeholder no se puede elegir como colección

- **GIVEN** el selector sin colección elegida
- **WHEN** se intenta elegir el placeholder
- **THEN** `onSelect` no es llamado, ni con `""` ni con ningún otro valor
- _Verificación vitest:_ `test_collection_selector_placeholder_never_calls_on_select`

#### Scenario: CollectionSelector con lista vacía informa, y NO deshabilita nada (A5)

- **GIVEN** `<CollectionSelector collectionIds={[]} activeCollectionId={null} onSelect={vi.fn()} />`
- **WHEN** se renderiza
- **THEN** el componente muestra el mensaje de "sin colecciones"
- **AND** no deshabilita ni oculta ningún control ajeno a él mismo
- _Verificación vitest:_ `test_collection_selector_empty_informs_without_disabling_submit` — **EXISTENTE**

#### Scenario: la copy visible del selector no dice "proyecto"

- **GIVEN** el selector renderizado con lista poblada, con lista vacía y sin colección elegida
- **WHEN** se inspeccionan su `aria-label`, su rótulo, su mensaje de vacío y su placeholder
- **THEN** ninguno contiene "proyecto" ni "proyectos"
- **AND** el control sigue siendo alcanzable por un `aria-label` que nombra colección
- _Verificación vitest:_ `test_collection_selector_copy_says_collection_not_project` — **EXISTENTE**

#### Scenario: los dos selectores coexisten y son independientes

- **GIVEN** un usuario con dos colecciones y dos áreas, en `/chat?new=1`
- **WHEN** elige otra colección y después otra área
- **THEN** los dos controles están en la barra superior a la vez
- **AND** cambiar la colección no altera el área elegida, ni viceversa
- _Verificación vitest:_ `test_chat_collection_and_area_selectors_coexist_independently` (`ChatPage.test.tsx`) — **a crear**

### Requirement: use-query-knowledge-mutation-solo-en-lib-api

El hook `useQueryKnowledge` MUST vivir exclusivamente en `lib/api/useQueryKnowledge.ts`. MUST usar
`useMutation` de TanStack Query. MUST hacer un `POST` a `/query` cuyo **body** sea exactamente
`{ scope_kind, question, top_k: 10, conversation_id }`, más `area_id` **si y solo si**
`scope_kind === "area"`. MUST NO hardcodear la URL base — el `client.ts` prepende
`NEXT_PUBLIC_API_URL`. El `top_k` por defecto MUST ser 10 (consistente con el backend schema). MUST
exponer `{ mutate, isPending, data, error }`.

**El body MUST NOT transportar `collection_id`.** El eje de `/query` es el scope autorizado, no una
colección escalar (`api-endpoints` → `post-query`).

**El scope MUST declararse, no quedar implícito.** El scope lo eligen el selector "Área de consulta"
o la URL de una tarjeta de inicio para una consulta nueva, o la fila persistida para una
conversación existente (`§selector-area-de-consulta-en-una-conversacion-existente`). Cuando el
llamador no declara ninguno, el hook MUST enviar `scope_kind: "general"` **explícitamente**. Un
`scope_kind` ausente resuelve a General del lado del servidor, así que omitirlo daría el mismo
resultado observable —y ésa es justamente la razón para no omitirlo: un General accidental y uno
elegido MUST ser distinguibles en la request misma. MUST NOT enviarse `area_id` junto a
`scope_kind: "general"`.

**`collection_id` sobrevive como entrada de la MUTACIÓN, y sólo eso.** `QueryInput` MUST conservar
`collection_id: string` como valor **de cliente**: identifica la colección emisora de una respuesta
tardía para `new-chat-url-is-canonicalized-after-first-answer`. MUST NOT viajar en el body y MUST NOT
decidir nada sobre autorización ni retrieval. La entrada de la mutación y el body de la request son
**dos contratos distintos**; tratarlos como uno es lo que reintroduce el campo en el payload.

Ningún componente (`atoms/`, `molecules/`, `organisms/`, `app/`) MUST importar
`lib/api/client.ts` directamente. Si un test de componente tiene que mockear `client.ts`
para que el componente funcione, ese componente violó la frontera — el apply MUST corregirlo.
(Previously: *"Mientras no exista el selector 'Área de consulta' (PR6a), el hook MUST enviar
`scope_kind: "general"` explícitamente"*, y el body era exactamente las cuatro claves, sin `area_id`.
El árbol ya enviaba `area_id` para el scope de área desde PR6-C; el spec no lo reflejaba.)

#### Scenario: useQueryKnowledge envía POST /query con el body correcto

- **GIVEN** un mock del cliente HTTP que captura el cuerpo de la request
- **AND** el hook montado con `renderHook(() => useQueryKnowledge())`
- **WHEN** `result.current.mutate({ collection_id: 'p1', question: '¿qué es un acorde?', conversation_id: null })`
- **THEN** la request es un `POST` a `/query` con body
  `{ scope_kind: 'general', question: '¿qué es un acorde?', top_k: 10, conversation_id: null }`
- _Verificación vitest:_ `test_use_query_knowledge_posts_to_query_with_correct_body`

#### Scenario: el body declara General explícitamente

- **GIVEN** el hook montado y una mutación emitida sin ninguna elección de scope del usuario
- **WHEN** la request se resuelve
- **THEN** el body parseado tiene `scope_kind === "general"` — presente, no ausente — y no tiene `area_id`
- _Verificación vitest:_ `test_query_body_declares_general_scope_explicitly`

#### Scenario: un scope de área lleva su area_id

- **GIVEN** una mutación emitida con `scope_kind: "area"` y `area_id: "a-1"`
- **WHEN** la request se resuelve
- **THEN** el body lleva `scope_kind: "area"` y `area_id: "a-1"`
- _Verificación vitest:_ `test_query_body_sends_area_id_when_scope_kind_is_area` y
  `test_query_body_omits_area_id_for_general_scope_even_if_the_caller_passed_one`
  (`tests/unit/lib/api/useQueryKnowledge.test.ts`) — EXISTENTES (par de RELI-001, contra el
  `mutationFn` real). Cubren las dos direcciones del "si y solo si", así que no se crea un
  `test_query_body_carries_area_id_iff_scope_is_area` duplicado (decisión de apply, 2026-10-01).

#### Scenario: el body no lleva ningún id de colección escalar

Par deliberado con el anterior: el primero afirma el valor que SÍ se manda, éste la clave que NO. Sin
él, un `collection_id` dejado al lado de `scope_kind` pasaría igual.

- **GIVEN** el hook montado y una mutación emitida con `collection_id: 'p1'` y scope General
- **WHEN** la request se resuelve
- **THEN** las claves del body son exactamente
  `["conversation_id", "question", "scope_kind", "top_k"]` — sin `collection_id`
- _Verificación vitest:_ `test_query_body_does_not_carry_a_scalar_collection_id`

#### Scenario: useQueryKnowledge retorna isPending=true durante la request

- **GIVEN** el hook montado y el cliente HTTP bloqueado (Promise pendiente)
- **WHEN** `result.current.mutate({ collection_id: 'p1', question: 'q', conversation_id: null })`
- **THEN** `result.current.isPending === true`
- _Verificación vitest:_ `test_use_query_knowledge_is_pending_during_request`

#### Scenario: ningún componente importa client.ts directamente

- **GIVEN** el grafo de imports del proyecto (verificado con `tsc --noEmit` + análisis estático)
- **WHEN** se busca importaciones de `lib/api/client` en `components/` y `app/`
- **THEN** no se encuentra ninguna (solo `lib/api/useQueryKnowledge.ts` y `lib/api/useCreateSource.ts` importan `client.ts`)
- _Verificación vitest:_ `test_no_component_imports_api_client_directly`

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

(Previously: la cita inline era un "superíndice teal `[n]`" y no se normaba la superficie de la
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
- _Verificación vitest:_ `test_citation_chip_is_a_secondary_badge_and_answer_has_no_card` — **a crear**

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

### Requirement: user-question-bubble-uses-accent-token-pair (agregado por `figma-support-agent-migration`)

La burbuja de la pregunta del usuario en `ChatPanel` (tanto pendiente como en historial) MUST
alinearse a la derecha y resolver al par Secondary Container — `bg-secondary` con texto
`text-on-secondary-container` —, radio 28 y body-lg regular. MUST NOT resolver a
`bg-nav`/`text-nav-foreground` (Surface/On Surface, el par opuesto) ni al relleno Secondary
`bg-accent`/`text-accent-foreground`. El nombre del requirement se conserva por trazabilidad; ya no
describe el par.
(Previously: la burbuja MUST resolver a `bg-accent`/`text-accent-foreground`, fondo celeste
`#9fcbf2` con texto `#09293b`.)

#### Scenario: la burbuja de usuario usa el par Secondary Container

- **GIVEN** `ChatPanel` con al menos una pregunta pendiente o en historial
- **WHEN** se inspecciona su burbuja
- **THEN** lleva `bg-secondary` y `text-on-secondary-container`, y NO lleva `bg-accent`, `bg-nav`
  ni `text-nav-foreground`
- _Verificación vitest:_ `test_user_question_bubble_uses_secondary_container_pair` — reemplaza a
  `test_user_question_bubble_uses_accent_token_pair_not_nav`

### Requirement: sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve

Figma V2 (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:610`, frames
`943:23176` y `2395:20846`) pide **una etiqueta de área por fila**, en **dos** pantallas: el historial
del sidebar (sección CONSULTAS) y el detalle de proyecto. `ConversationListItem` MUST renderizarla.

**La etiqueta MUST derivarse de los campos de la propia fila.** `Conversation` ahora transporta
`scope_kind`, `area_id` y `area_name`
(`§types-api-includes-conversation-and-query-identity-fields`,
`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`), así
que la regla es total y no necesita ninguna resolución externa:

| `scope_kind` | Etiqueta |
|---|---|
| `"general"` | el literal **`Todas`** |
| `"area"` | el `area_name` de la fila, tal cual viene |

**`Todas` MUST ser la etiqueta del modo General en la fila, y `General` MUST NOT usarse como
etiqueta de fila.** Decisión del usuario del 2026-10-01 (`rebrand-tekiio-ui`): la UI del chat sigue
al frame de Figma, que rotula esa fila `Todas`, y se aparta a sabiendas del §6.5.5 del documento de
requerimientos (`:610`), que fija que el modo se llama **General**. El modo sigue llamándose General
en el dominio, en la API (`scope_kind: "general"`) y en la tarjeta de inicio; solo cambia el rótulo
de la fila y del selector "Área de consulta" (`§selector-area-de-consulta-single-select`), que MUST
usar el mismo literal para que el historial y el selector no nombren distinto el mismo scope.

**Cero requests para rotular.** El nombre del área ya viene resuelto en el payload del listado, así
que la etiqueta MUST NOT costar ninguna petición: ni una por fila, ni una por pantalla. El cliente
MUST NOT intentar resolver `area_id` contra `GET /areas` — está gateado contra un permiso de Admin
(`api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas`) y el sidebar lo usa todo
usuario, así que ese camino da 403 para un Miembro.

**El `project_id` sigue sin ser el eje del área.** El proyecto personal es un agrupador del usuario;
el área es un eje de acceso al contenido. Una conversación puede estar agrupada sin área y un
proyecto puede cruzar áreas
(`personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible`). La etiqueta de área
MUST NOT derivarse del `project_id`, MUST NOT derivarse del proyecto activo del cliente (sería la
fila mentirosa que Addendum 2 rechaza) y MUST NOT caer a un valor por defecto cuando `area_name` es
`null`: con `scope_kind == "general"` la respuesta correcta es `Todas`, no el nombre de un área.

**El nombre del proyecto es una etiqueta SEPARADA, y sí se resuelve en el cliente.** La fila del
sidebar muestra `área · 📁 proyecto`. El nombre del proyecto MUST resolverse contra el catálogo de
proyectos personales que el cliente ya carga —completo **por construcción**, porque los proyectos
personales son del propio usuario—, indexado por el `project_id` de la fila. MUST NOT mostrarse el
nombre del proyecto **en lugar** de la etiqueta de área.
(Previously: la fila General se rotulaba **`General`** y `Todas` MUST NOT usarse, por el §6.5.5 del
documento de requerimientos; el frame de Figma se declaraba desactualizado. Antes de eso se llamaba
`sidebar-area-label-requires-a-contract-that-today-does-not-exist` y prohibía toda etiqueta de área.)

#### Scenario: una fila de área muestra su area_name

- **GIVEN** una fila con `scope_kind: "area"` y `area_name: "Service Delivery Management"`
- **WHEN** la fila renderiza
- **THEN** aparece el texto `Service Delivery Management`
- _Verificación vitest:_ `test_conversation_list_item_renders_the_area_name_from_the_row`

#### Scenario: una fila General muestra `Todas`, nunca `General`

- **GIVEN** una fila con `scope_kind: "general"`, `area_id: null` y `area_name: null`
- **WHEN** la fila renderiza
- **THEN** aparece el texto `Todas`
- **AND** **no** aparece el texto `General`
- **AND** no aparece ningún nombre de área ni una etiqueta vacía
- _Verificación vitest:_ `test_conversation_list_item_labels_general_scope_as_todas` — reemplaza a
  `test_conversation_list_item_labels_general_scope_as_general_not_todas` (aserción invertida)

#### Scenario: la etiqueta no se fabrica desde el project_id ni desde el proyecto activo

Control negativo de la regla: una implementación que rotule con el proyecto pasa los dos escenarios
de arriba en cuanto el `area_name` coincida, así que hace falta una fila donde los dos ejes difieran.

- **GIVEN** una fila con `scope_kind: "general"`, `project_id: "p-1"`, un proyecto `p-1` llamado `Arcor`
  en la caché del cliente, y un proyecto activo distinto en el store
- **WHEN** la fila renderiza
- **THEN** la etiqueta de área es `Todas`
- **AND** `Arcor` aparece **sólo** como etiqueta de proyecto, nunca como etiqueta de área
- **AND** el nombre del proyecto activo no aparece en la fila
- _Verificación vitest:_ `test_conversation_list_item_does_not_derive_an_area_label_from_project_id`
  — test EXISTENTE, su esperado pasa de `General` a `Todas`

#### Scenario: el historial no dispara una request por fila

- **GIVEN** un historial resuelto con veinte conversaciones, con áreas distintas entre ellas
- **WHEN** el sidebar renderiza
- **THEN** `apiClient` fue llamado una sola vez para el historial, y ninguna vez por fila
- _Verificación vitest:_ `test_sidebar_history_does_not_fetch_per_row`

#### Scenario: y las veinte filas están rotuladas

Control positivo del anterior, y **es la mitad que hace falta**: una pantalla que no pide nada
satisface "ninguna request por fila" trivialmente, incluida una que no renderice ninguna etiqueta.

- **GIVEN** el mismo historial de veinte conversaciones con áreas distintas
- **WHEN** el sidebar renderiza
- **THEN** las veinte filas muestran una etiqueta no vacía
- **AND** cada etiqueta es el `area_name` de su propia fila, o `Todas` si su `scope_kind` es `"general"`
- _Verificación vitest:_ `test_sidebar_history_labels_every_row_from_its_own_payload` — **a crear**

#### Scenario: el historial y el selector rotulan igual el scope General

- **GIVEN** una conversación General abierta en `/chat/c-1` y listada en el historial
- **WHEN** se renderizan la fila y el selector "Área de consulta"
- **THEN** los dos muestran `Todas`
- _Verificación vitest:_ `test_history_row_and_area_selector_share_the_todas_label` — **a crear**

## ADDED Requirements

### Requirement: selector-area-de-consulta-single-select

Las rutas de chat MUST mostrar en la barra superior el rótulo `Área de consulta:` (title-md, color
Outline) seguido del valor elegido (title-md Semibold, On Surface) y un chevron. Activarlo MUST abrir
un menú de **selección única** con exactamente: una opción `Todas`, primera, que equivale a
`scope_kind: "general"` sin `area_id`, y una opción por cada elemento de `claims.area_access`, en el
mismo orden que las tarjetas de inicio (→ `scope_kind: "area"` + `area_id`). Elegir `Todas` MUST
producir `scope_kind: "general"`, y un scope General MUST mostrarse siempre como `Todas`; ninguna
opción del selector MUST rotularse `General`. MUST NOT ofrecer áreas ajenas a `area_access`, MUST
NOT pedir `GET /areas` y MUST NOT permitir más de una opción elegida. Con `area_access` vacío, el
menú MUST ofrecer solo `Todas`.

El control MUST ser un botón con `aria-haspopup="listbox"`, `aria-expanded` y `aria-controls`; el
panel MUST ser `role="listbox"` **sin** `aria-multiselectable`, con `role="option"` +
`aria-selected` por opción. Teclado: flechas, `Home`/`End`, `Enter`/`Espacio` eligen, `Escape`
cierra y devuelve el foco al disparador; un click afuera cierra. Estilo del menú: el del menú de
usuario (radio 16, elevación 3, ítems de 44px, 14 Medium); el resaltado MUST ser una state layer de
token, no un color fijo. Solo clases de token.

#### Scenario: el menú lista Todas más las áreas concedidas, y nada más

- **GIVEN** `area_access` con `Tecnología` y `Marketing`, y una organización con 5 áreas
- **WHEN** se abre el selector
- **THEN** hay exactamente 3 `option`: `Todas`, `Tecnología`, `Marketing`, y ninguna dice `General`
- _Verificación vitest:_ `test_area_selector_lists_todas_plus_granted_areas_only` (`AreaScopeSelector.test.tsx`) — **a crear**

#### Scenario: Todas equivale a scope general

- **GIVEN** `/chat?new=1&scope=area&area_id=a-1`
- **WHEN** el usuario elige `Todas` y envía una pregunta
- **THEN** la URL pasa a `scope=general` y el `POST /query` lleva `scope_kind: "general"` sin `area_id`
- **AND** al volver a `/chat?new=1&scope=general` el selector muestra `Todas`
- _Verificación vitest:_ `test_area_selector_todas_maps_to_general_scope_both_ways` — **a crear**

#### Scenario: la selección es única

- **GIVEN** el selector abierto con `Tecnología` elegida
- **WHEN** se elige `Marketing`
- **THEN** solo `Marketing` tiene `aria-selected="true"` y el listbox no declara `aria-multiselectable`
- _Verificación vitest:_ `test_area_selector_is_single_select` — **a crear**

#### Scenario: sin accesos, solo Todas

- **GIVEN** `area_access: []`
- **WHEN** se abre el selector
- **THEN** hay una única opción, `Todas`
- _Verificación vitest:_ `test_area_selector_with_empty_access_offers_only_todas` — **a crear**

#### Scenario: teclado y cierre

- **GIVEN** el selector abierto con foco en una opción
- **WHEN** se pulsa `Escape`
- **THEN** el menú se cierra y el foco vuelve al disparador
- _Verificación vitest:_ `test_area_selector_escape_closes_and_returns_focus` — **a crear**

### Requirement: selector-area-de-consulta-en-una-consulta-nueva

En una consulta nueva (`/chat?new=1`, sin conversación adoptada), el valor inicial del selector MUST
ser el scope que resuelve `resolveScopeFromUrl` (el de la tarjeta de inicio; `Todas` —scope
General— si la URL no declara uno válido). Elegir otra opción MUST reemplazar en la URL `scope`/`area_id` conservando
`new=1` y cualquier `attach_project_id`, de modo que la URL siga siendo la única fuente del scope
preseleccionado; la primera pregunta MUST viajar con el scope elegido. Mientras haya una consulta en
vuelo, el selector MUST NOT poder cambiarse. Si la URL nombra un `area_id` que no está en
`area_access`, el selector MUST NOT rotularlo como `Todas`: MUST mostrar un rótulo neutro de área
no disponible, y la consulta conserva el comportamiento vigente (403 del servidor, toast genérico).

#### Scenario: la tarjeta de área llega preseleccionada

- **GIVEN** `/chat?new=1&scope=area&area_id=a-1` con `a-1` = `Tecnología` en `area_access`
- **WHEN** la página renderiza
- **THEN** el selector muestra `Tecnología`
- _Verificación vitest:_ `test_area_selector_reflects_the_scope_from_the_home_card_url` (`ChatPage.test.tsx`) — **a crear**

#### Scenario: elegir otra área en una consulta nueva reescribe la URL y la primera pregunta la usa

- **GIVEN** `/chat?new=1&scope=general`
- **WHEN** el usuario elige `Marketing` (`a-2`) y luego envía una pregunta
- **THEN** la URL pasa a `/chat?new=1&scope=area&area_id=a-2`
- **AND** el `POST /query` lleva `scope_kind: "area"` y `area_id: "a-2"`
- _Verificación vitest:_ `test_choosing_an_area_on_a_new_chat_rewrites_url_and_scopes_the_first_query` — **a crear**

#### Scenario: con una consulta en vuelo, el selector no cambia

- **GIVEN** una consulta nueva con `isPending=true`
- **WHEN** se intenta abrir el selector
- **THEN** el disparador está deshabilitado y la URL no cambia
- _Verificación vitest:_ `test_area_selector_is_disabled_while_a_query_is_in_flight` — **a crear**

#### Scenario: un area_id fuera de area_access no se rotula como Todas

- **GIVEN** `/chat?new=1&scope=area&area_id=a-9`, con `a-9` ausente de `area_access`
- **WHEN** la página renderiza
- **THEN** el selector no muestra `Todas` como valor elegido
- _Verificación vitest:_ `test_area_selector_does_not_label_an_unknown_area_as_todas` — **a crear**

### Requirement: selector-area-de-consulta-en-una-conversacion-existente

En una conversación existente (`/chat/{id}`, o `/chat` reanudando la última), el selector MUST
mostrar el scope **persistido** de la conversación (la fila que `ChatPanel` ya lee), con el valor en
color Outline. Toda pregunta de seguimiento MUST viajar con ese scope persistido, nunca con uno
derivado de la URL ni del selector. Elegir una opción **distinta** MUST abrir una conversación nueva
navegando a `/chat?new=1&scope=general` o `/chat?new=1&scope=area&area_id={id}` — el mismo contrato
de URL que las tarjetas de inicio — y MUST NOT modificar la conversación actual. Elegir la opción ya
vigente MUST NOT navegar. Si el área persistida ya no está en `area_access`, el selector MUST mostrar
un rótulo neutro de área no disponible, nunca `Todas`.

#### Scenario: el selector muestra el scope persistido

- **GIVEN** `/chat/c-1`, una conversación persistida con `scope_kind: "area"` y `area_id: "a-1"`
- **WHEN** la página renderiza
- **THEN** el selector muestra `Tecnología`, aunque la URL no tenga parámetro `scope`
- _Verificación vitest:_ `test_area_selector_shows_the_persisted_scope_of_an_existing_conversation` — **a crear**

#### Scenario: elegir otra área abre una conversación nueva y no toca la actual

- **GIVEN** `/chat/c-1` con scope `Tecnología`
- **WHEN** el usuario elige `Marketing` (`a-2`)
- **THEN** la aplicación navega a `/chat?new=1&scope=area&area_id=a-2`
- **AND** no se emite ningún `POST /query` con `conversation_id: "c-1"` y `area_id: "a-2"`
- _Verificación vitest:_ `test_changing_area_in_an_existing_conversation_starts_a_new_one` — **a crear**

#### Scenario: un seguimiento usa el scope persistido

- **GIVEN** `/chat/c-1` persistida como General
- **WHEN** el usuario envía una pregunta de seguimiento
- **THEN** el body lleva `conversation_id: "c-1"` y `scope_kind: "general"`, sin `area_id`
- _Verificación vitest:_ `test_follow_up_in_existing_conversation_uses_persisted_scope` — **a crear**
  (o el test existente de `resolvedConversationRow`, si ya lo afirma)

#### Scenario: elegir el scope vigente no navega

- **GIVEN** `/chat/c-1` con scope `Tecnología`
- **WHEN** el usuario vuelve a elegir `Tecnología`
- **THEN** la ruta sigue siendo `/chat/c-1`
- _Verificación vitest:_ `test_choosing_the_current_area_does_not_navigate` — **a crear**

### Requirement: chat-contrato-visual-del-rebrand

El composer MUST ser un campo outlined de 50px de alto, radio 4, con el placeholder al 50% de
opacidad, y un botón `Enviar` de 102×48 y radio 12; deshabilitado, el botón MUST pintar la state
layer On Surface al 10% con el contenido al 38%. La affordance `Fundamentado en N fuentes` MUST
llevar ícono `manage_search` de 20, texto 14 Medium en color Secondary y chevron. Los controles de
feedback MUST ser íconos de 20 separados 16. Los follow-ups MUST usar el mismo estilo de chip de
sugerencia del estado vacío (`support-agent-answer-experience`). Ninguna de estas reglas cambia el
comportamiento normado del composer ni de las respuestas.

#### Scenario: el botón Enviar deshabilitado usa la state layer, no opacidad del botón entero

- **GIVEN** `ChatComposer` con la pregunta vacía
- **WHEN** se inspecciona el botón
- **THEN** está deshabilitado, su texto es `Enviar`, y su fondo es la state layer On Surface al 10%
- _Verificación vitest:_ `test_disabled_send_button_uses_on_surface_state_layer` — **a crear**

#### Scenario: la affordance de fuentes usa el color Secondary

- **GIVEN** una respuesta con 3 fuentes
- **WHEN** se inspecciona `Fundamentado en 3 fuentes`
- **THEN** lleva `text-accent` (rol Secondary) y conserva su comportamiento de abrir el drawer
- _Verificación vitest:_ `test_fundamentado_affordance_uses_secondary_color` — **a crear**
