# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Cambio: `hide-chat-collection-selector` (carril Chico: sin migración, sin
capability nueva, sin auth/RLS).

El selector "Colección" del chat no afecta la recuperación: `collection_id` nunca sale del cliente (`apps/frontend/lib/api/useQueryKnowledge.ts:70-71`) y `POST /query` recibe sólo `scope_kind` + `area_id`, así que la respuesta sale de todas las carpetas del scope elegido sea cual sea la colección del desplegable. Mostrarlo junto a "Área de consulta" hacía creer que filtraba. Decisión del usuario, 2026-10-01: se **retira** el control; el filtrado por área + múltiples colecciones se diseña más adelante, en un cambio Grande junto con la selección de varias áreas.

**Qué pierde el usuario que hoy tiene: nada que funcione.** El desplegable no cambiaba la respuesta.
Lo único que cambiaba era el rótulo "Proyecto: {nombre}" de la barra superior de
`/project-assistant`, que nombraba la colección activa en una pantalla mock
(`ProjectAssistantPanel`, sin llamadas a la API); se retira en el mismo cambio
(`frontend-app-shell §la-barra-superior-del-asistente-de-proyecto-no-nombra-una-coleccion`).

**La autoselección de la primera colección también se retira.** Sólo alimentaba al desplegable, y
su único efecto restante era dañino: una pregunta emitida con la selección todavía en `null`
resolvía DESPUÉS de que la autoselección escribiera un id, la verificación de contexto emisor veía
`null !== "<primera>"` y la pestaña `?new=1` no se canonicalizaba nunca.

- **REMOVED** `selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`.
- **ADDED** `el-chat-no-ofrece-ningun-control-de-coleccion`.
- **MODIFIED** `new-chat-url-is-canonicalized-after-first-answer`: el bullet "Proyecto cambiado" deja
  de nombrar `CollectionSelector` y registra que su disparador es hoy inalcanzable; el MUST se
  conserva.
- **MODIFIED** `e2e-flujo-chat-completo-analyst`: el flujo deja de pasar por "resolver/seleccionar
  colección".

`las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada` **no cambia**: ya decía que lo que
`ChatPanel` conserve de `collectionId` es identidad de cliente y no precondición, y eso sigue siendo
cierto con el valor leído y nunca escrito por el chat.

## ADDED Requirements

### Requirement: el-chat-no-ofrece-ningun-control-de-coleccion

`app/(app)/chat/page.tsx` y `app/(app)/chat/[conversationId]/page.tsx` **MUST NOT** renderizar
ningún control ni rótulo de colección: ni un selector (`<select>`/combobox) ni el texto
"Colección: {nombre}" que se mostraba con una sola colección. La barra superior del chat
(`ChatScopeBar`) **MUST** contener sólo el selector "Área de consulta"
(`§selector-area-de-consulta-single-select`).

Las dos rutas **MUST NOT** escribir la colección activa (`collectionStore.setActiveCollectionId`):
ni por elección del usuario ni por autoselección de la primera colección. **MAY** leer
`activeCollectionId` como identidad de cliente del contexto emisor de una consulta
(`§new-chat-url-is-canonicalized-after-first-answer`); ese valor no viaja en el body de `/query`
(`§use-query-knowledge-mutation-solo-en-lib-api`).

Las dos rutas **MUST NOT** llamar `GET /collections` para el chat: no queda nada en pantalla que
dependa de esa lista.

**Por qué.** El selector "Colección" del chat no afecta la recuperación: `collection_id` nunca sale del cliente (`apps/frontend/lib/api/useQueryKnowledge.ts:70-71`) y `POST /query` recibe sólo `scope_kind` + `area_id`, así que la respuesta sale de todas las carpetas del scope elegido sea cual sea la colección del desplegable. Mostrarlo junto a "Área de consulta" hacía creer que filtraba. Decisión del usuario, 2026-10-01: se **retira** el control; el filtrado por área + múltiples colecciones se diseña más adelante, en un cambio Grande junto con la selección de varias áreas.

#### Scenario: el chat no renderiza ningún control de colección

- **GIVEN** un usuario con dos colecciones, y por separado con una sola, y una colección activa
- **WHEN** se renderizan `/chat` y `/chat/{id}`
- **THEN** la barra superior muestra el selector "Área de consulta"
- **AND** no hay ningún combobox cuyo nombre accesible diga "colección", ningún texto "Colección" y
  ningún nombre de colección en pantalla
- _Verificación vitest:_ `test_chat_renders_no_collection_selector` (`ChatPage.test.tsx`)

#### Scenario: el chat no escribe la colección activa

- **GIVEN** un usuario con dos colecciones y ninguna colección activa
- **WHEN** se renderizan `/chat` y `/chat/{id}`
- **THEN** `setActiveCollectionId` no es llamado
- _Verificación vitest:_ `test_chat_pages_never_write_the_active_collection` (`ChatPage.test.tsx`)

## MODIFIED Requirements

### Requirement: new-chat-url-is-canonicalized-after-first-answer (agregado por `chat-url-canonicalization`)

`app/(app)/chat/page.tsx` MUST canonicalizar el URL de una pestaña `?new=1` a `/chat/{id}` cuando
`ChatPanel` adopta su primer `conversation_id` asignado por el servidor.

**Costura entre página y panel.** `ChatPanel` MUST exponer una prop opcional
`onConversationAdopted?: (conversationId: string, collectionId: string | null) => void` y MUST invocarla desde
el `onSuccess` de `useQueryKnowledge`, inmediatamente después de
`setActiveConversationId(data.conversation_id)`, **solo cuando el id recibido difiere del
`activeConversationId` vigente**. El segundo argumento es el proyecto con el que la mutación fue
EMITIDA, y existe para que la página pueda verificar la vigencia del contexto emisor (ver
**Abandono del contexto emisor** más abajo) en vez de adivinarla. Un turno de seguimiento
devuelve el MISMO `conversation_id`, y re-anunciarlo haría que la página prefetcheara y volviera a
navegar en cada respuesta. La prop MUST ser opcional para que los callers existentes —incluida la
ruta `/chat/{id}`, que ya es canónica— sigan funcionando sin cambios.

**Alcance acotado.** La canonicalización MUST aplicar SOLO a la pestaña `?new=1`. `/chat` sin
parámetro (resume-latest) MUST conservar su URL: canonicalizarlo cambiaría como efecto colateral el
comportamiento observable de `bare-chat-resumes-latest-conversation`, que este requirement no
modifica, y su "Nueva consulta" ya funciona (`/chat` → `/chat?new=1` es un cambio de parámetro en el
MISMO archivo de página, la prop pasa de `undefined` a `null` y la guarda de fase de render del
panel dispara). La guarda `isDetachedNewChat` de la página es **portante, no defensiva**: en un
proyecto sin conversaciones, `/chat` sin parámetro también adopta su primer id desde la respuesta de
la mutación, así que la guarda del panel por sí sola no alcanzaría.

**Prefetch antes de navegar.** `/chat?new=1` y `/chat/{id}` son dos archivos de página DISTINTOS, de
modo que `router.replace` **desmonta** el panel y remonta el de la ruta de detalle. Ese remontaje
llama a `useConversationTurns`; contra una caché fría `turnsQuery.isLoading` es `true`, lo que
alimenta `isHistoryLoading` y reemplazaría la respuesta que el usuario está leyendo por un estado de
carga. La página MUST por lo tanto esperar (`await`) un `queryClient.prefetchQuery` de los turnos de
esa conversación ANTES de `router.replace`. La clave prefetcheada MUST ser la MISMA entrada de caché
que lee `useConversationTurns`: `lib/api/useConversationTurns.ts` MUST exportar
`conversationTurnsQueryOptions(conversationId)` —clave `['conversation', conversationId]` más su
fetcher— y el hook MUST construirse a partir de esa misma factory, de forma que un literal de clave
copiado no pueda derivar hacia una entrada vecina. **La clave MUST NOT llevar ningún eje de
colección**: una conversación se direcciona por su `id` bajo la RLS de propietario
(`conversation-endpoints §compuerta-de-identidad…`), y un segmento de proyecto en la clave partiría
la caché de una misma fila en tantas entradas como proyectos tenga el usuario.
(Corrección A5: este párrafo exigía `conversationTurnsQueryOptions(projectId, conversationId)` con
clave `['conversation', projectId, conversationId]`. Era falso contra el código que este mismo
cambio embarcó —`useConversationTurns.ts:16,49-66` exporta la firma de un solo argumento— y por lo
tanto un MUST colgado escrito dentro del bloque que este delta reescribió justamente para descolgar
otros.)

La página MUST usar el `QueryClient` raíz vía `useQueryClient()` (`single-query-client-for-app`) y
MUST NOT instanciar uno propio.

**Prohibido sembrar la caché desde la respuesta de la mutación.** `setQueryData` con el
`QueryResponse` es imposible de hacer fielmente: `ConversationTurn` exige `turn_index` y
`created_at`, y `ConversationDetail` exige `title` y `updated_at` (`types/api.ts:126-144`), campos
que `QueryResponse` no transporta. Fabricarlos metería un `title` inventado en la misma caché que
alimenta el sidebar, mientras el servidor deriva títulos con sus propias reglas de truncado. El
prefetch mantiene al servidor como autoridad y no fabrica nada.

**Degradación.** Si el prefetch falla, la página MUST navegar igual y degradar al fetch ordinario
(un estado de carga breve). Dejar al usuario en un URL obsoleto cuyo control primario está muerto es
precisamente el defecto reportado. El rechazo MUST manejarse explícitamente, sin dejar escapar una
promesa rechazada sin atender.

**Abandono del contexto emisor.** La canonicalización MUST NOT ocurrir si, en el momento en que
`/query` resuelve, el contexto que emitió la consulta ya no está vigente. `/query` corre un pipeline
LLM, así que la ventana entre el envío y la respuesta es de segundos y el usuario puede irse o
cambiar de proyecto dentro de ella. La página MUST por lo tanto verificar AL RESOLVER, no al emitir:

- **Página desmontada.** Si `app/(app)/chat/page.tsx` ya no está montada, MUST NOT prefetchear ni
  navegar. El `onSuccess` de nivel de hook que `useQueryKnowledge` reenvía corre dentro de
  `Mutation.execute` **sin** chequeo de observer ni de listeners (`mutation.js:123`) —a diferencia
  del `onSuccess` por llamada que se pasa a `mutate(vars, {...})`, que sí está gateado por
  `hasListeners()` (`mutationObserver.js:77`)—, así que dispara igual después del desmontaje. Antes
  de la canonicalización esa resolución abandonada era un `setState` no-op inofensivo; convertida en
  `router.replace` arrastra al usuario de vuelta desde donde haya navegado. La verificación MUST
  repetirse a AMBOS lados del `await` del prefetch: el `await` es un punto de suspensión y el usuario
  puede irse durante él, así que un solo chequeo previo no alcanza.
- **Proyecto cambiado.** Si el usuario tiene un proyecto seleccionado y el que emitió la consulta ya
  no es el `activeCollectionId` vigente, MUST NOT prefetchear ni navegar. `ChatPanel` se RE-RENDERIZA
  (no se remonta) cuando solo cambia `collectionId`, de modo que una consulta emitida antes de un cambio
  de colección resuelve después, y arrastrar el URL a una conversación que el usuario emitió
  bajo otro contexto es la misma clase de tirón que la guarda de desmontaje impide.
  (`hide-chat-collection-selector`: hoy **ningún** camino de producción cambia la colección activa
  —se retiraron el desplegable y la autoselección, y `collectionStore.clear()` no tiene llamador—, así
  que esta guarda no puede dispararse desde la UI. El MUST se **conserva**: es gratis mientras esté
  inerte, y su destino lo decide el diseño posterior de área + múltiples colecciones, que es el que
  puede volver a hacer cambiable el contexto.)
  (Corrección A5: este bullet justificaba la guarda diciendo que sin ella la página prefetchearía
  `['conversation', <proyecto nuevo>, <conversación del proyecto viejo>]`. **Esa clave cruzada no
  existe** — la clave es `['conversation', conversationId]` y no lleva proyecto, así que el prefetch
  cruzado que el párrafo describía es inconstruible. El MUST se conserva; lo que se retira es una
  justificación falsa, que es peor que ninguna porque induce a re-agregar el proyecto a la clave.)
- **NO tener ningún proyecto seleccionado NO es un contexto abandonado, y MUST NOT bloquear la
  canonicalización.** Sin proyecto no hay contexto emisor que haya cambiado: no hay nada de qué
  cambiar. Una guarda escrita como *"hay `activeCollectionId` vigente **y** coincide"* deja al titular
  de conjunto vacío —cuyo `GET /collections` devuelve `[]` para siempre
  (`conversation-endpoints §el-titular-de-conjunto-vacio-alcanza-su-propio-historial`)— con una
  pestaña `?new=1` que responde y **nunca** canonicaliza, o sea exactamente el URL obsoleto de
  control primario muerto que este requirement existe para cerrar. La verificación de contexto emisor
  MUST por lo tanto no aplicarse cuando no hay ningún proyecto seleccionado.

`ChatPanel` MUST anunciar el proyecto con el que la mutación fue EMITIDA, y MUST NOT leerlo de su
prop `collectionId` vigente: mientras la mutación está pendiente TanStack re-lee `onSuccess` del ÚLTIMO
render (`useMutation.js:20-21` -> `mutationObserver.js:34-35` -> `mutation.js:123`), así que después
de un switch esa prop ya es el proyecto al que el usuario cambió y la comparación de la página sería
una tautología. `lib/api/useQueryKnowledge.ts` MUST por lo tanto reenviar a su caller las `variables`
de la mutación —que TanStack captura una vez por mutación y nunca reescribe— y `ChatPanel` MUST leer
`variables.collection_id`.

**`variables.collection_id` es la entrada de la MUTACIÓN, no un campo del body.** `variables` es
`QueryInput`, no `QueryRequest`: el payload de `/query` MUST NOT transportar `collection_id`
(`use-query-knowledge-mutation-solo-en-lib-api`; `api-endpoints` → `post-query`). Se dice acá porque
la cláusula de arriba es el único lugar del spec donde `collection_id` sigue siendo legítimo, y leerla
como si autorizara el campo en el payload es exactamente cómo se reintroduce.

**Descartar no pierde nada que el usuario necesite.** La conversación nueva llega igual al sidebar
por la invalidación de prefijo `["conversations"]` —**sin** ningún segundo segmento— que
`useQueryKnowledge` hace, independiente de esta navegación
(`conversation-mutations-invalidate-sidebar-list-query`). Lo único que se saltea es reescribir el URL
de una pantalla que ya nadie mira, así que restaurar la navegación "porque algo se perdió"
reintroduce el defecto sin recuperar nada.
(Previously: esta última justificación citaba la invalidación `["conversations", projectId]`, clave
que el mismo delta declara ilegal — `/query` crea la conversación sin colección, así que ninguna
clave más angosta que el prefijo puede cubrir el caso que la motiva.)

#### Scenario: una página desmontada antes de la respuesta no navega

- GIVEN el usuario está en `/chat?new=1`, hace una pregunta y navega a otra pantalla antes de que
  `/query` responda
- WHEN la mutación resuelve
- THEN no se prefetchea nada y `router.replace` nunca es llamado — el usuario se queda donde está
- _Verificación vitest:_ `test_no_canonicalizing_navigation_after_the_page_unmounts_before_the_answer`

#### Scenario: una página desmontada DURANTE el prefetch tampoco navega

- GIVEN el usuario está en `/chat?new=1`, la respuesta llegó y el prefetch de los turnos está en
  vuelo
- WHEN el usuario navega a otra pantalla y recién después el prefetch resuelve
- THEN `router.replace` nunca es llamado — el `await` es un punto de suspensión, así que la
  verificación de montaje corre también después de él
- _Verificación vitest:_ `test_no_canonicalizing_navigation_when_the_page_unmounts_during_the_prefetch`

#### Scenario: un cambio de proyecto a mitad de la consulta no navega

- GIVEN el usuario está en `/chat?new=1` **con un proyecto seleccionado**, hace una pregunta y cambia
  de proyecto antes de que `/query` responda
- WHEN la mutación resuelve con un `conversation_id` emitido bajo el proyecto ORIGINAL
- THEN no se prefetchea nada y `router.replace` nunca es llamado
- _Verificación vitest:_ `test_no_canonicalizing_navigation_when_the_project_changed_mid_query` —
  test EXISTENTE, **aserción corregida** (afirmaba que no se prefetcheaba *"el par cruzado
  `[<proyecto nuevo>, <conversación vieja>]`"*, una clave que no existe: `['conversation', id]` no
  lleva proyecto)

#### Scenario: sin ningún proyecto seleccionado, la pestaña `?new=1` SÍ canonicaliza (A5)

Es la mitad de canonicalización del CRITICAL del titular de conjunto vacío, y **no la ve ninguno de
los tres escenarios de arriba**: los tres corren con un proyecto vigente, así que una guarda escrita
como *"hay proyecto y coincide"* los pasa a los tres y falla sólo acá.

- GIVEN un usuario cuyo catálogo de proyectos es vacío —`GET /collections` devuelve `[]`— en
  `/chat?new=1`
- WHEN hace una pregunta y `/query` responde con un `conversation_id` nuevo
- THEN los turnos se prefetchean y el URL pasa a `/chat/{conversation_id}`
- _Verificación vitest:_ `test_new_param_url_is_canonicalized_with_no_project_selected`

#### Scenario: el panel anuncia el proyecto con el que se emitió la mutación

- GIVEN `ChatPanel` montado con `collectionId="p-issuing"` y una consulta en vuelo
- WHEN el panel es re-renderizado con `collectionId="p-switched"` y solo entonces la mutación resuelve
- THEN `onConversationAdopted` es invocada con `"p-issuing"`, no con `"p-switched"`
- _Verificación vitest:_ `test_adoption_announces_the_project_the_mutation_was_issued_with`

#### Scenario: `useQueryKnowledge` reenvía a su caller las variables emisoras

- GIVEN un `useQueryKnowledge` real con una mutación en vuelo emitida con `collection_id: "p-issuing"`
- WHEN el componente se re-renderiza antes de que la mutación resuelva
- THEN el `onSuccess` que corre es el del ÚLTIMO render y recibe igual las `variables` con
  `collection_id: "p-issuing"` — las dos mitades del mecanismo en las que se apoya la guarda
- _Verificación vitest:_ `test_caller_on_success_receives_the_variables_the_mutation_was_issued_with`

#### Scenario: el URL de una pestaña `?new=1` se canonicaliza después de la primera respuesta

- GIVEN el usuario está en `/chat?new=1` y hace una pregunta
- WHEN el servidor responde con `conversation_id: "conv-adopted-1"`
- THEN la página llama `router.replace("/chat/conv-adopted-1")` exactamente una vez
- _Verificación vitest:_ `test_new_param_url_is_canonicalized_after_first_answer`

#### Scenario: los turnos se prefetchean ANTES de la navegación que canonicaliza

- GIVEN el usuario está en `/chat?new=1` y hace una pregunta
- WHEN el servidor responde y el prefetch de los turnos está todavía en vuelo
- THEN `prefetchQuery` fue llamado con la clave `['conversation', conversationId]` y
  `router.replace` **no** fue llamado todavía; recién cuando el prefetch resuelve, la página navega
- _Verificación vitest:_ `test_turns_are_prefetched_before_the_canonicalizing_navigation`

#### Scenario: la clave prefetcheada es la misma entrada que lee el hook

- GIVEN un `prefetchQuery` con `conversationTurnsQueryOptions('proj-1', 'conv-1')` ya resuelto
- WHEN `useConversationTurns('proj-1', 'conv-1')` monta contra esa misma caché
- THEN `isLoading` es `false` en el primer render y `data` ya está poblado — la garantía anti-flash
- _Verificación vitest:_ `test_prefetching_with_the_query_options_warms_the_exact_entry_the_hook_reads`

#### Scenario: un prefetch que falla no impide la navegación

- GIVEN el usuario está en `/chat?new=1` y hace una pregunta
- WHEN el prefetch de los turnos rechaza
- THEN la página igual llama `router.replace("/chat/{id}")` y degrada al fetch ordinario
- _Verificación vitest:_ `test_canonicalizing_navigation_still_happens_when_the_prefetch_rejects`

#### Scenario: `/chat` sin parámetro NO se canonicaliza

- GIVEN el usuario está en `/chat` sin parámetro (resume-latest) en un proyecto sin conversaciones
- WHEN hace una pregunta y el servidor asigna un `conversation_id` nuevo
- THEN el URL no cambia: ni `router.replace` ni `router.push` ni `prefetchQuery` fueron llamados
- _Verificación vitest:_ `test_bare_chat_does_not_canonicalize_after_first_answer`

#### Scenario: un turno de seguimiento no vuelve a anunciar la adopción

- GIVEN una pestaña `?new=1` que ya respondió y adoptó `conv-1`
- WHEN el usuario hace una segunda pregunta y el servidor devuelve el MISMO `conversation_id`
- THEN `onConversationAdopted` sigue habiendo sido invocada exactamente una vez
- _Verificación vitest:_ `test_follow_up_turn_on_the_same_conversation_is_not_announced_again`

#### Scenario: una conversación ya fijada nunca anuncia una adopción

- GIVEN `ChatPanel` montado con `conversationId="conv-1"` (la ruta `/chat/conv-1`, ya canónica)
- WHEN el usuario pregunta y el servidor responde con ese mismo `conversation_id`
- THEN `onConversationAdopted` nunca es invocada — no hay URL que reescribir
- _Verificación vitest:_ `test_an_already_pinned_conversation_never_announces_an_adoption`

#### Scenario: "Nueva consulta" desde un URL canonicalizado deja el panel limpio

- GIVEN el usuario está en `/chat/{id}` con un transcript en pantalla
- WHEN activa "Nueva consulta" (`href` fijo `/chat?new=1`), lo que cruza dos archivos de página y
  remonta el panel con `conversationId={null}`
- THEN el transcript anterior desaparece y el composer queda vacío
- _Verificación vitest:_ `test_new_conversation_intent_after_a_canonicalized_url_yields_a_clean_panel`

(Previously: el bullet "Proyecto cambiado" decía *"una consulta emitida antes de un switch del `CollectionSelector` resuelve después"*; el componente se borró en `hide-chat-collection-selector`.)

### Requirement: e2e-flujo-chat-completo-analyst (modificado por `figma-conversation-domain`)

El test E2E MUST verificar el flujo completo del chat para `analyst`: login mock OIDC → `/chat`
→ el usuario escribe y envía una pregunta → aparece el `Spinner` →
aparece la respuesta con `answer`, al menos una tarjeta enlazada de fuente (producida por
`SourceGroupList` o, si el drawer está conectado, accesible al abrir el pill "Fundamentado en N
fuentes") y el `ConfidenceBadge`. El test MUST usar un backend de test que responda `POST /query`
con `conversation_id` y `message_id` (además de `answer`/`sources`/`confidence`) para que
`ChatPanel` pueda adoptar la identidad de turno para seguimiento.

(Previously, `hide-chat-collection-selector`: el flujo incluía *"`/chat` resuelve un `activeCollectionId`"* y el WHEN
*"selecciona proyecto"*; el chat ya no ofrece ni autoselecciona colección.)

(Previously: exigía "al menos una `SourceCitation`" y un `<a>` verificado directamente en el
bubble; el componente no existe y la fuente puede vivir detrás del drawer.)

#### Scenario: analyst pregunta y ve respuesta con fuente accesible y confidence

- GIVEN mock OIDC con `roles: {'proj-test': 'analyst'}`, `project_ids: ['proj-test']`
- AND mock backend que retorna `{ answer: '...', sources: [{source_url:'https://...', chunk_index:1}], confidence: 0.75, conversation_id: 'c-1', message_id: 'm-1', status: 'ok' }`
- WHEN el usuario navega, escribe y envía una pregunta (no hay ningún control de colección que elegir)
- THEN aparece el `Spinner`, luego la respuesta, y una fuente enlazada es alcanzable (inline o vía
  el pill "Fundamentado en N fuentes" que abre el drawer)
- AND el `ConfidenceBadge` muestra "Alta"
- _Verificación playwright:_ `analyst-flow.spec.ts`

## REMOVED Requirements

### Requirement: selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat

(Reason: El selector "Colección" del chat no afecta la recuperación: `collection_id` nunca sale del cliente (`apps/frontend/lib/api/useQueryKnowledge.ts:70-71`) y `POST /query` recibe sólo `scope_kind` + `area_id`, así que la respuesta sale de todas las carpetas del scope elegido sea cual sea la colección del desplegable. Mostrarlo junto a "Área de consulta" hacía creer que filtraba. Decisión del usuario, 2026-10-01: se **retira** el control; el filtrado por área + múltiples colecciones se diseña más adelante, en un cambio Grande junto con la selección de varias áreas. El componente `components/molecules/CollectionSelector.tsx` se borra junto con su
test (`tests/unit/CollectionSelector.test.tsx`): no le queda ningún consumidor de producción.
`CollectionMultiSelector` —el selector con checks de `/sources` y de la bitácora— es otro
componente y no se toca.)
(Migration: la regla A5 que este requirement también enunciaba —con la lista vacía nada se
deshabilita ni se oculta— vive completa en
`§las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`, que no cambia. La nota de
nomenclatura "proyecto NO se borra del producto" sigue valiendo para `personal-projects` y no
dependía de este selector. Sus verificadores se borran con él:
`test_collection_selector_renders_the_resolved_collection_ids`,
`test_collection_selector_calls_on_select_with_new_id`,
`test_collection_selector_without_a_selection_shows_the_placeholder`,
`test_collection_selector_selecting_the_first_collection_calls_on_select`,
`test_collection_selector_placeholder_never_calls_on_select`,
`test_collection_selector_empty_informs_without_disabling_submit`,
`test_collection_selector_copy_says_collection_not_project` (`CollectionSelector.test.tsx`),
`test_chat_collection_and_area_selectors_coexist_independently` y
`test_chat_pages_populate_the_selector_from_the_projects_endpoint` (`ChatPage.test.tsx`). Su
inverso es `test_chat_renders_no_collection_selector`.)
