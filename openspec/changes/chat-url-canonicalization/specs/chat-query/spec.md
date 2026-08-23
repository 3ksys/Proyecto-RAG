# Delta: chat-query — chat-url-canonicalization

> **Idioma.** Español neutro, igual que `openspec/specs/chat-query/spec.md`: los bloques de abajo
> reemplazan y agregan texto normativo español dentro de un archivo español al archivar. Keywords
> RFC 2119, encabezados de sección, `GIVEN/WHEN/THEN`, slugs y nombres de test quedan en inglés.
> El resto de los artefactos de este cambio (código, comentarios, docstrings, nombres de test) va en
> inglés per el contrato del repo.
>
> **Carril CHICO.** Frontend únicamente, sin migración, sin capability de backend, sin auth/RLS.
>
> **Por qué hay un `MODIFIED` y no solo un `ADDED`:** el texto que congela el URL vive DENTRO de
> `conversation-route-intent-resolves-panel-state`, con su propio escenario ratificado. Un `ADDED`
> suelto dejaría dos bloques normativos contradiciéndose en el mismo archivo — un MUST colgado, que
> este repo cuenta como defecto (van cuatro casos). OpenSpec `MODIFIED` reemplaza el bloque
> completo, así que se copia entero y editado, no como parche.
>
> **Por qué el comportamiento nuevo es un requirement APARTE y no más párrafos del MODIFIED:** la
> canonicalización trae tres garantías propias y verificables por separado (el orden
> prefetch→navegar, la degradación ante fallo, y el límite de alcance a `?new=1`). Meterlas en el
> requirement de resolución de intent de ruta lo haría cargar dos concerns y volvería ilegible qué
> test verifica qué.
>
> **Modo testing: vitest/jsdom, sin backend.** No hay tests de integración ni testcontainers en este
> cambio, así que no aplica `KB_REQUIRE_INTEGRATION`. Los tests que verifican la costura montan la
> página REAL con `ChatPanel` real y mockean solo la frontera de red (`useQueryKnowledge`) — mockear
> el panel dejaría la costura sin probar.
>
> **Test retirado, con reemplazo:** `test_new_param_url_is_not_canonicalized_after_first_answer` se
> retira y se reemplaza por tests que afirman el comportamiento INVERSO, no se borra sin más. Lo que
> quedaba vivo de su intención (una pestaña `?new=1` está DESPRENDIDA hasta la primera respuesta)
> sobrevive en `test_new_param_tab_renders_a_blank_composer_before_any_answer`.
>
> **Aserción de test narrowed, declarado:**
> `test_chat_page_does_not_mount_a_nested_query_client_provider` prohibía el MÓDULO
> `@tanstack/react-query` entero, más estricto que el texto ratificado de
> `single-query-client-for-app` ("no importa ni renderiza `QueryClientProvider`"). Esa tercera
> aserción prohibía `useQueryClient` — la única API que LEE el client raíz y por lo tanto el
> mecanismo del propio requirement, no una violación suya. Se vuelve al texto ratificado y se
> agrega una aserción POSITIVA de que la página alcanza el client raíz. Las dos aserciones que fijan
> el defecto real (un provider anidado, una segunda instancia) quedan intactas y
> `single-query-client-for-app` no se modifica.

## MODIFIED Requirements

### Requirement: conversation-route-intent-resolves-panel-state (agregado por `figma-conversation-chrome`)

`app/(app)/chat/[conversationId]/page.tsx` MUST leer el segmento dinámico de ruta y pasarlo como
prop `conversationId` de `ChatPanel` (`ChatPanel.tsx:185,188`), para que `/chat/{id}` renderice el
transcript de esa conversación. `app/(app)/chat/page.tsx` MUST leer el search param `new`: cuando
`new=1` está presente, MUST pasar `conversationId={null}` a `ChatPanel` (el estado de composer en
blanco ya existente de `ChatPanel`) en vez de resolver la conversación más reciente. `/chat` sin
parámetro (sin `new`) sigue siendo unchanged — continúa resumiendo la conversación más reciente per
`bare-chat-resumes-latest-conversation`, que este requirement no modifica.

`?new=1` es el estado **transitorio** de esa pestaña: describe una pestaña sin conversación todavía.
En cuanto el panel adopta su primer `conversation_id` asignado por el servidor, el URL MUST pasar a
`/chat/{id}` per `new-chat-url-is-canonicalized-after-first-answer`. `ChatPanel` sigue siendo el
dueño del ESTADO de conversación y MUST NOT conocer formas de ruta: no construye ningún URL
`/chat/{id}` ni importa `next/navigation`; anuncia la adopción a la página que lo montó y la página
decide si eso implica un cambio de URL.

(Previamente: este requirement declaraba que el URL **NO** se canonicaliza —el panel adoptaba el
`conversation_id` solo en memoria y recargar la pestaña `?new=1` volvía a mostrar un composer en
blanco a propósito, decisión D4 de `figma-conversation-chrome`. Ese texto normativo y su escenario
de recarga quedan retirados por `chat-url-canonicalization`: el contabilizado de costos de D4 estaba
incompleto —solo valoró la recarga y no vio que el control primario de la pantalla queda muerto. El
`href` de "Nueva consulta" en el sidebar es fijo (`/chat?new=1`, `AppSidebar.tsx:140`), así que en
una pestaña `?new=1` que ya respondió apuntaba al URL en el que el usuario **ya estaba**: la prop no
cambiaba, la guarda de fase de render de `ChatPanel` comparaba `null !== null`, y la conversación se
quedaba en pantalla.)

#### Scenario: una ruta de conversación renderiza esa conversación

- GIVEN una conversación con id `c-1` que tiene turnos persistidos
- WHEN el usuario navega a `/chat/c-1`
- THEN `ChatPanel` recibe `conversationId="c-1"` y renderiza el transcript de `c-1`
- _Verificación vitest:_ `test_conversation_detail_page_passes_route_param_as_conversation_id`

#### Scenario: `?new=1` abre un composer en blanco, no la conversación más reciente

- GIVEN un proyecto con al menos una conversación existente
- WHEN el usuario navega a `/chat?new=1`
- THEN `ChatPanel` recibe `conversationId={null}` y renderiza un composer en blanco, no el
  transcript de la conversación más reciente
- _Verificación vitest:_ `test_chat_page_new_param_passes_null_conversation_id_to_chat_panel`

#### Scenario: una pestaña `?new=1` sin responder todavía no navega ni prefetchea

- GIVEN el usuario está en `/chat?new=1` y no ha hecho ninguna pregunta
- WHEN la página monta
- THEN el composer está en blanco, `router.replace` no fue llamado y no se prefetcheó ninguna
  conversación — no hay nada a lo que canonicalizar hasta que la primera respuesta cree algo
- _Verificación vitest:_ `test_new_param_tab_renders_a_blank_composer_before_any_answer`

#### Scenario: `ChatPanel` no conoce formas de ruta

- GIVEN el código de `components/organisms/ChatPanel.tsx`
- WHEN se inspeccionan sus imports y su cuerpo
- THEN no importa `next/navigation`, no usa `router.replace`/`router.push` y no construye ningún
  URL de ruta `/chat/` por interpolación — el routing vive en las páginas que lo montan
- _Verificación vitest:_ `test_chat_panel_contains_no_chat_route_literal`

## ADDED Requirements

### Requirement: new-chat-url-is-canonicalized-after-first-answer

`app/(app)/chat/page.tsx` MUST canonicalizar el URL de una pestaña `?new=1` a `/chat/{id}` cuando
`ChatPanel` adopta su primer `conversation_id` asignado por el servidor.

**Costura entre página y panel.** `ChatPanel` MUST exponer una prop opcional
`onConversationAdopted?: (conversationId: string, projectId: string) => void` y MUST invocarla desde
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
`conversationTurnsQueryOptions(projectId, conversationId)` —clave `['conversation', projectId,
conversationId]` más su fetcher— y el hook MUST construirse a partir de esa misma factory, de forma
que un literal de clave copiado no pueda derivar hacia una entrada vecina.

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
- **Proyecto cambiado.** Si el proyecto que emitió la consulta ya no es el `activeProjectId`
  vigente, MUST NOT prefetchear ni navegar. `ChatPanel` se RE-RENDERIZA (no se remonta) cuando solo
  cambia `projectId`, de modo que una consulta emitida antes de un switch del `ProjectSelector`
  resuelve después. Sin esa verificación la página prefetchearía
  `['conversation', <proyecto nuevo>, <conversación del proyecto viejo>]` —una consulta cruzada entre
  proyectos cuyo fallo `prefetchQuery` se traga en silencio— y después navegaría a una conversación
  bajo el contexto de proyecto equivocado.

`ChatPanel` MUST anunciar el proyecto con el que la mutación fue EMITIDA, y MUST NOT leerlo de su
prop `projectId` vigente: mientras la mutación está pendiente TanStack re-lee `onSuccess` del ÚLTIMO
render (`useMutation.js:20-21` -> `mutationObserver.js:34-35` -> `mutation.js:123`), así que después
de un switch esa prop ya es el proyecto al que el usuario cambió y la comparación de la página sería
una tautología. `lib/api/useQueryKnowledge.ts` MUST por lo tanto reenviar a su caller las `variables`
de la mutación —que TanStack captura una vez por mutación y nunca reescribe— y `ChatPanel` MUST leer
`variables.project_id`.

**Descartar no pierde nada que el usuario necesite.** La conversación nueva llega igual al sidebar
por la invalidación `["conversations", projectId]` que `useQueryKnowledge` ya hace, independiente de
esta navegación. Lo único que se saltea es reescribir el URL de una pantalla que ya nadie mira, así
que restaurar la navegación "porque algo se perdió" reintroduce el defecto sin recuperar nada.

**Costo aceptado.** Un `GET /projects/{id}/conversations/{id}` extra por conversación nueva (una vez
por conversación, no por turno). Es la segunda razón que D4 declaró y que este cambio decide pagar.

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

#### Scenario: un cambio de proyecto a mitad de la consulta no navega ni prefetchea cruzado

- GIVEN el usuario está en `/chat?new=1`, hace una pregunta y cambia de proyecto antes de que
  `/query` responda
- WHEN la mutación resuelve con un `conversation_id` del proyecto ORIGINAL
- THEN no se prefetchea el par cruzado `[<proyecto nuevo>, <conversación vieja>]` y `router.replace`
  nunca es llamado
- _Verificación vitest:_ `test_no_canonicalizing_navigation_when_the_project_changed_mid_query`

#### Scenario: el panel anuncia el proyecto con el que se emitió la mutación

- GIVEN `ChatPanel` montado con `projectId="p-issuing"` y una consulta en vuelo
- WHEN el panel es re-renderizado con `projectId="p-switched"` y solo entonces la mutación resuelve
- THEN `onConversationAdopted` es invocada con `"p-issuing"`, no con `"p-switched"`
- _Verificación vitest:_ `test_adoption_announces_the_project_the_mutation_was_issued_with`

#### Scenario: `useQueryKnowledge` reenvía a su caller las variables emisoras

- GIVEN un `useQueryKnowledge` real con una mutación en vuelo emitida con `project_id: "p-issuing"`
- WHEN el componente se re-renderiza antes de que la mutación resuelva
- THEN el `onSuccess` que corre es el del ÚLTIMO render y recibe igual las `variables` con
  `project_id: "p-issuing"` — las dos mitades del mecanismo en las que se apoya la guarda
- _Verificación vitest:_ `test_caller_on_success_receives_the_variables_the_mutation_was_issued_with`

#### Scenario: el URL de una pestaña `?new=1` se canonicaliza después de la primera respuesta

- GIVEN el usuario está en `/chat?new=1` y hace una pregunta
- WHEN el servidor responde con `conversation_id: "conv-adopted-1"`
- THEN la página llama `router.replace("/chat/conv-adopted-1")` exactamente una vez
- _Verificación vitest:_ `test_new_param_url_is_canonicalized_after_first_answer`

#### Scenario: los turnos se prefetchean ANTES de la navegación que canonicaliza

- GIVEN el usuario está en `/chat?new=1` y hace una pregunta
- WHEN el servidor responde y el prefetch de los turnos está todavía en vuelo
- THEN `prefetchQuery` fue llamado con la clave `['conversation', projectId, conversationId]` y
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
