# Delta: chat-query

> **Cambio:** `areas-niveles-proyectos-mvp1`, **PR3c** (el eje de identidad de `conversations`),
> mitad frontend.
>
> **Este delta no estaba en el plan y es obligatorio.** El delta de `conversation-endpoints` de este
> mismo cambio movió el listado a `GET /conversations` **por persona**, y el requirement `ADDED`
> `conversation-persistence` dice que *"el historial del MVP1 es por persona"*. Cuatro requirements
> vigentes de esta capability siguen exigiendo el listado **por colección**. Hoy los dos specs se
> contradicen, y el código sigue al viejo: **ninguna conversación creada desde la UI vuelve a
> aparecer en el sidebar, ni recargando**.
>
> **Secciones NO normativas:** `Nota de detección`, `Por qué el eje se mueve`, `La decisión sobre
> projectId y la query key`, `Lo que este delta NO toca`.

## Nota de detección (NO normativo)

Tres hechos verificados por ejecución, no inferidos:

1. `api/routers/query.py:95` — una conversación nacida ahí no recibe **ningún** `collection_id`. Es
   **toda** conversación nueva, modo Área **y** modo General (Addendum 2: un área abarca N carpetas y
   elegir una sería la fila mentirosa).
2. `useConversations.ts:34` y `useLatestConversation.ts:31` piden
   `GET /projects/{projectId}/conversations`, que filtra por esa columna. `collection_id = :cid`
   contra `NULL` **nunca** es verdadero.
3. `grep '"/conversations"'` sobre todo el frontend: **nadie** llama al listado por persona, que
   existe en el backend desde el delta de `conversation-endpoints`.

El defecto no es de invalidación de caché. Es que la lista que el sidebar lee **no puede contener**
la fila que se acaba de crear, con caché o sin ella.

## Por qué el eje se mueve (NO normativo — fundamento, no re-decisión)

No es una decisión de producto abierta; ya está escrita.
`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`:

- `:610` — el cruce con Figma V2 fija *"`Todas` (etiqueta de área **en el historial del sidebar**)"*.
  El sidebar muestra **una etiqueta de área por conversación**, y una opción cruza todas.
  **Un listado por colección no puede producir eso.**
- `:99` — *"Un proyecto puede agrupar conversaciones de **distintas áreas**."*
- `:106-107` (UC-P4) y `:131-132` (UC-P3) — al borrar un proyecto o quitar una conversación,
  *"vuelven al **historial general del usuario**"*. Ese historial general **es** el del sidebar, y es
  por persona.

## La decisión sobre `projectId` y la query key (NO normativo — argumento de los MUST de abajo)

**Decisión: los dos hooks del sidebar pierden el parámetro `projectId`. No queda opcional: se va.**
El filtro por colección sobrevive como **hook aparte**, `useCollectionConversations(collectionId)`.

Tres razones, en orden de peso:

1. **Una query key MUST contener exactamente los ejes sobre los que el dato varía.** El historial por
   persona no varía por colección: `["conversations", projectId]` produce N entradas de caché para
   **un solo** recurso, y cada entrada es una respuesta distinta a la misma pregunta. Con
   `activeProjectId` cambiando —o resolviéndose tarde a `undefined`— el sidebar lee una entrada
   vacía mientras la poblada queda en otra clave.
2. **La mutación no puede saber la colección de la fila que acaba de crear.** `/query` crea
   conversaciones **sin** `collection_id`. Por lo tanto **cualquier** clave de invalidación más
   angosta que `["conversations"]` es insensata por construcción, no por descuido. Ese es el
   mecanismo exacto del defecto observado.
3. **Quitar el parámetro convierte cada call site viejo en un error de compilación; dejarlo opcional
   no.** `useConversations(activeProjectId)` —el call site que `frontend-app-shell` fija hoy—
   seguiría compilando contra una firma opcional y seguiría filtrando. El arreglo sobreviviría al
   defecto. Un tipo que no puede expresar el error viejo es la única garantía barata que hay acá.

Forma de clave adoptada, con discriminadores literales para que un `collectionId` no pueda colisionar
con el historial por persona y para que `["conversations"]` siga siendo **un** prefijo de
invalidación:

| Consumidor | Clave |
|---|---|
| Historial por persona (sidebar) | `["conversations", "me"]` |
| Conversación más reciente | `["conversations", "me", "latest"]` |
| Listado filtrado por colección (pantalla de proyecto) | `["conversations", "collection", collectionId]` |
| Invalidación tras cualquier mutación | `["conversations"]` (prefijo) |

## Lo que este delta NO toca (NO normativo)

- **`QueryRequest.project_id`.** `chat-query:133`, `:209`, `:867` y `:909` siguen exigiendo que el
  payload de `/query` transporte `project_id`, y el delta de `api-endpoints` de este mismo cambio dice
  que **MUST NOT** transportarlo. Es una contradicción viva, de otra unidad (el eje de scope de
  `/query`, modo General). **Se reporta, no se arregla acá.**
- **`chat-query:869-872`** contiene la frase *"La conversación nueva llega igual al sidebar por la
  invalidación `["conversations", projectId]`"*, dentro del requirement de canonicalización de URL.
  Esa frase es **falsa hoy** y queda desactualizada por este delta. Es justificación, no un MUST, y
  corregirla exige copiar entero un requirement grande y ajeno: **queda anotada para PR6a**.
- **La etiqueta de área por fila** que Figma pide: ver el requirement
  `sidebar-area-label-requires-a-contract-that-today-does-not-exist`, que fija lo único fijable hoy
  —que no se fabrique— y nombra el cambio de contrato que falta.

---

## MODIFIED Requirements

### Requirement: use-conversations-list-hook-for-sidebar (agregado por `figma-conversation-chrome`)

`lib/api/useConversations.ts` MUST exportar un hook `useConversations()` **sin parámetros**, usando
`useQuery` de TanStack Query con clave `["conversations", "me"]`. MUST llamar
`apiClient<ListConversationsResponse>('/conversations')` (`Conversation` desde `types/api.ts`) — la
URL MUST NOT contener ningún segmento de colección. MUST exponer `{ data, isLoading, error }`.

El hook MUST NOT fetchear hasta que haya una sesión autenticada (`enabled` atado a la presencia del
token en `authStore`, el mismo eje que el `Bearer` que `client.ts` adjunta). Una sesión sin resolver
es un tercer estado, distinto de una lista resuelta-y-vacía.

`projectId` MUST NOT ser parámetro de este hook, **ni siquiera opcional**: el historial es por
persona y no varía por colección, así que un parámetro de filtro acá produce N entradas de caché para
un solo recurso. El listado filtrado por colección MUST vivir en un hook aparte
(`collection-scoped-conversations-hook-is-a-separate-hook`).
(Previously: el hook tomaba `useConversations(projectId: string | null)`, keyeaba
`["conversations", projectId]`, llamaba `/projects/{projectId}/conversations` y se gateaba con
`enabled: !!projectId`.)

#### Scenario: el hook fetcha el historial por persona

- GIVEN `vi.mock('../../lib/api/client')` capturando la request
- AND una sesión autenticada
- AND el hook montado con `renderHook(() => useConversations())`
- WHEN la query se resuelve
- THEN `apiClient` fue llamado exactamente con `/conversations`
- _Verificación vitest:_ `test_use_conversations_fetches_the_person_scoped_history`

#### Scenario: la URL nunca lleva un segmento de colección

Control negativo del anterior: sin él, una implementación que arme
`/projects/undefined/conversations` pasa "se llamó a apiClient" y falla en producción exactamente
como hoy.

- GIVEN el hook montado como arriba, con y sin un proyecto activo en el store
- WHEN la query se resuelve
- THEN ninguna URL pasada a `apiClient` contiene la subcadena `/projects/`
- _Verificación vitest:_ `test_use_conversations_never_requests_a_collection_scoped_url`

#### Scenario: la clave de query no lleva el proyecto activo

- GIVEN el hook montado con dos proyectos activos distintos en renders sucesivos
- WHEN se inspeccionan las claves del `QueryClient`
- THEN existe una sola entrada, `["conversations", "me"]`, y su contenido no cambia al cambiar el
  proyecto activo
- _Verificación vitest:_ `test_use_conversations_key_is_person_scoped_not_project_scoped`

#### Scenario: el hook no fetcha sin sesión autenticada

Reencuadre de `test_use_conversations_disabled_without_active_project_id`. La propiedad que ese
escenario fijaba —**que existe un estado previo en el que no se debe fetchear ni declarar la lista
vacía**— se conserva; lo que cambia es cuál es ese estado. Reencuadrado, no borrado.

- GIVEN `authStore` sin token
- WHEN `renderHook(() => useConversations())` monta
- THEN `apiClient` nunca es llamado, y `isLoading` no se resuelve a una lista vacía
- _Verificación vitest:_ `test_use_conversations_does_not_fetch_without_an_authenticated_session`

---

### Requirement: bare-chat-resumes-latest-conversation (agregado por `figma-conversation-domain`)

Cuando `/chat` se visita sin un `conversationId` explícito, `ChatPanel` (o el hook que lo alimenta)
MUST resolver la conversación más reciente vía `GET /conversations?limit=1` (ordenado
`updated_at DESC` por la base, `conversation-endpoints`), keyeada `["conversations", "me", "latest"]`.
`useLatestConversation()` MUST NOT tomar `projectId`, por la misma razón que el listado: la
conversación más reciente de la persona puede ser de otra área o del modo General, y un listado
filtrado por la colección activa la vuelve irresoluble. Si la lista está vacía, MUST entrar en la
fase `empty` (D2) sin error.
(Previously: resolvía vía `GET /projects/{projectId}/conversations?limit=1` con clave
`["conversations", projectId, "latest"]` y `enabled: !!projectId`.)

#### Scenario: /chat sin id resume la conversación más reciente

- GIVEN dos conversaciones propias existentes, C1 más vieja que C2
- WHEN se monta `ChatPanel` sin `conversationId`
- THEN `apiClient` fue llamado con `/conversations?limit=1` y el historial mostrado es el de C2
- _Verificación vitest:_ `test_bare_chat_resumes_the_latest_person_scoped_conversation`
  (`useLatestConversation.test.ts`)

#### Scenario: la más reciente puede ser del modo General

Es el escenario que hoy falla en silencio: con el listado filtrado, una conversación General nunca
es candidata y `/chat` cae en `empty` teniendo historial.

- GIVEN que la conversación propia más reciente es de modo General (sin colección)
- WHEN se monta `ChatPanel` sin `conversationId`
- THEN esa conversación es la resuelta, y la fase NO es `empty`
- _Verificación vitest:_ `test_latest_conversation_can_be_a_general_mode_conversation`

#### Scenario: sin conversaciones previas, /chat entra en fase empty

- GIVEN una persona sin ninguna conversación
- WHEN se monta `ChatPanel` sin `conversationId`
- THEN la fase derivada es `empty` y se renderiza `EmptyQueryState`, sin toast de error
- _Verificación vitest:_ `test_bare_chat_with_no_conversations_renders_empty_state`

---

### Requirement: conversation-mutations-invalidate-sidebar-list-query (agregado por `figma-conversation-chrome`)

En success, ambos `useQueryKnowledge` (`lib/api/useQueryKnowledge.ts`) y `useRenameConversation`
MUST llamar `queryClient.invalidateQueries({ queryKey: ["conversations"] })` — el prefijo **completo**,
sin ningún segundo segmento. Bajo el default key matching no-exact de TanStack Query, esa única
llamada MUST alcanzar `["conversations", "me"]`, `["conversations", "me", "latest"]` y cualquier
`["conversations", "collection", ...]` cacheada.

La clave MUST NOT llevar `projectId` ni ningún identificador de colección: `/query` crea la
conversación **sin** `collection_id`, así que la mutación no tiene forma de saber a qué listas
filtradas afecta. Una clave más angosta no es una optimización, es una invalidación que
demostrablemente no cubre el caso que la motiva.
(Previously: la clave era `["conversations", projectId]`, y la nota decía que ese único prefijo
alcanzaba también a `["conversations", projectId, "latest"]`.)

#### Scenario: una conversación recién creada aparece en el historial

**El escenario que hoy no existe y es el que fallaba.**

- GIVEN un sidebar montado con `useConversations()` ya resuelto y sin la conversación `c-new`
- WHEN una mutación de `useQueryKnowledge` resuelve devolviendo `conversation_id: 'c-new'` y el
  servidor la incluye en `GET /conversations`
- THEN el sidebar refetcha y termina mostrando una fila para `c-new`
- _Verificación vitest:_ `test_a_newly_created_conversation_appears_in_the_sidebar_history`

#### Scenario: una conversación creada en modo General también aparece

- GIVEN las mismas condiciones, con la conversación nueva sin colección
- WHEN la mutación resuelve
- THEN la fila aparece igual — el hook no filtra por colección, así que no hay caso en que se pierda
- _Verificación vitest:_ `test_a_general_mode_conversation_appears_in_the_sidebar_history`

#### Scenario: una query exitosa invalida el prefijo completo

- GIVEN un `QueryClient` montado con un spy en `invalidateQueries`
- WHEN la mutation de `useQueryKnowledge` se resuelve exitosamente
- THEN `invalidateQueries` es llamado con `queryKey: ["conversations"]`, sin segundo segmento
- _Verificación vitest:_ `test_query_knowledge_success_invalidates_the_whole_conversations_prefix`

#### Scenario: un renombrado exitoso invalida el prefijo completo

- GIVEN un `QueryClient` montado con un spy en `invalidateQueries`
- WHEN la mutation de `useRenameConversation` se resuelve exitosamente
- THEN `invalidateQueries` es llamado con `queryKey: ["conversations"]`
- _Verificación vitest:_ `test_rename_conversation_success_invalidates_the_whole_conversations_prefix`

#### Scenario: la invalidación del prefix alcanza latest y las listas filtradas

Conserva la propiedad del escenario `la invalidación del prefix también llega a la query de
latest-conversation`, extendida al tercer consumidor que la nueva forma de clave habilita.

- GIVEN un `QueryClient` con datos cacheados bajo `["conversations", "me"]`,
  `["conversations", "me", "latest"]` y `["conversations", "collection", "col-1"]`
- WHEN `invalidateQueries({ queryKey: ["conversations"] })` corre
- THEN las tres quedan marcadas como stale
- _Verificación vitest:_ `test_conversations_prefix_invalidation_reaches_latest_and_filtered_lists`

---

### Requirement: e2e-mock-backend-stubs-conversation-routes (agregado por `figma-conversation-domain`)

`tests/e2e/fixtures/mock-backend.ts` MUST interceptar `GET **/conversations` (la ruta no anidada,
con y sin query string), `GET **/projects/*/conversations/*`, y
`PATCH **/projects/*/conversations/*` (además de las rutas ya stubeadas `**/query` y
`**/projects/*/sources`), devolviendo respuestas fijas consistentes con el contrato de
`conversation-endpoints`, para que los E2E de `/chat` no dependan de un backend real para el
historial o el renombrado.

El stub de `GET **/conversations` MUST NOT exigir un segmento de proyecto en la URL. Si el mock deja
de interceptar el listado por persona, los E2E de `/chat` pasan a pegarle a un backend inexistente y
el sidebar queda vacío en E2E por una razón distinta a la del producto.
(Previously: interceptaba `GET **/projects/*/conversations`, la ruta anidada.)

#### Scenario: el mock intercepta el listado por persona y el detalle

- GIVEN `mock-backend.ts` configurado para un test E2E de `/chat`
- WHEN el navegador hace `GET /conversations` y luego `GET /projects/proj-1/conversations/{id}`
- THEN ambas requests son interceptadas por el mock, sin llegar a un backend real
- _Verificación playwright:_ `mock-backend.ts` (fixture, verificado por los specs de `/chat` que lo
  usan)

#### Scenario: el mock intercepta el listado con query string

- GIVEN el mismo mock
- WHEN el navegador hace `GET /conversations?limit=1` (el resume de `/chat` sin id)
- THEN la request es interceptada y devuelve a lo sumo una conversación
- _Verificación playwright:_ `mock-backend.ts`

#### Scenario: el mock intercepta la ruta PATCH de renombrado

- GIVEN `mock-backend.ts` configurado para un test E2E de `/chat` que renombra una conversación
- WHEN el navegador hace `PATCH /projects/proj-1/conversations/{id}` con un body `title`
- THEN la request es interceptada por el mock y devuelve una respuesta fija de conversación con el
  nuevo título
- _Verificación playwright:_ `mock-backend.ts` (fixture, verificado por el spec de renombrado de
  `/chat` que lo usa)

---

## ADDED Requirements

### Requirement: collection-scoped-conversations-hook-is-a-separate-hook

El listado filtrado por colección MUST vivir en un hook propio,
`useCollectionConversations(collectionId: string)`, con clave
`["conversations", "collection", collectionId]`, llamando al listado con el filtro de colección del
contrato de `conversation-endpoints`. MUST NOT fetchear con `collectionId` nulo o vacío.

MUST NOT compartir implementación de clave con `useConversations()`: el discriminador literal
`"collection"` existe para que un `collectionId` no pueda ocupar la posición del historial por
persona.

Este hook no tiene consumidor en este cambio — la pantalla de proyecto llega después. Se especifica
igual porque el filtro es la mitad que **acota**, y sin fijarla ahora la implementación del listado
por persona no tiene control positivo: un hook que ignore el filtro satisface el escenario de "la
conversación nueva aparece" exactamente igual que el correcto.

#### Scenario: el hook filtrado devuelve sólo las de esa colección

**Control positivo del historial por persona.**

- GIVEN un backend mockeado con conversaciones en `col-1`, en `col-2` y una de modo General
- WHEN `renderHook(() => useCollectionConversations('col-1'))` resuelve
- THEN la request lleva el filtro por `col-1`, y el resultado contiene sólo las de `col-1`, sin la
  General
- _Verificación vitest:_ `test_use_collection_conversations_returns_only_that_collection`

#### Scenario: el historial por persona es superconjunto estricto del filtrado

- GIVEN el mismo backend mockeado
- WHEN se resuelven `useConversations()` y `useCollectionConversations('col-1')`
- THEN el primero contiene todas, incluida la General, y el segundo es un subconjunto propio
- _Verificación vitest:_ `test_person_history_is_a_strict_superset_of_the_collection_filtered_list`

#### Scenario: las dos claves no colisionan

- GIVEN los dos hooks montados en el mismo `QueryClient`
- WHEN se inspeccionan las claves cacheadas
- THEN existen `["conversations", "me"]` y `["conversations", "collection", "col-1"]` como entradas
  distintas, y ninguna sobrescribe a la otra
- _Verificación vitest:_ `test_person_and_collection_conversation_keys_do_not_collide`

---

### Requirement: sidebar-area-label-requires-a-contract-that-today-does-not-exist

Figma V2 (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:610`) pide **una
etiqueta de área por fila** en el historial del sidebar, con `Todas` como opción que cruza todas.

**El payload de hoy no alcanza, y la carencia es cerrada, no accidental.** El delta de
`conversation-endpoints` fija que cada elemento del listado tiene *"exactamente `id`, `title`,
`updated_at` y `message_count`"*, y `types/api.ts:129-134` declara la misma forma. No hay
`collection_id`, ni `scope_kind`, ni nombre de área.

Hasta que el contrato transporte ese dato, `ConversationListItem` MUST NOT renderizar ninguna
etiqueta de área. En particular MUST NOT derivarla del proyecto activo del cliente (sería la fila
mentirosa que Addendum 2 rechaza), MUST NOT inferirla de un valor por defecto, y MUST NOT emitir una
request por fila para averiguarla.

Habilitarla exige un cambio de contrato en `conversation-endpoints` —ampliar la proyección angosta
con el eje de scope y el nombre del área, `null` para modo General— y ese cambio **no está en este
delta**. Es un requirement de contrato, no de UI.

#### Scenario: ninguna fila renderiza una etiqueta de área fabricada

- GIVEN una fila renderizada con un `Conversation` del contrato vigente y un proyecto activo en el
  store
- WHEN la fila renderiza
- THEN no aparece ningún texto de nombre de área ni la etiqueta `Todas` en la fila
- _Verificación vitest:_ `test_conversation_list_item_renders_no_area_label_without_contract_support`

#### Scenario: el historial no dispara una request por fila

- GIVEN un historial resuelto con veinte conversaciones
- WHEN el sidebar renderiza
- THEN `apiClient` fue llamado una sola vez para el historial, y ninguna vez por fila
- _Verificación vitest:_ `test_sidebar_history_does_not_fetch_per_row`
