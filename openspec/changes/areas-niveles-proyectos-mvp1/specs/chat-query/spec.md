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
> **Segunda unidad, agregada después:** el **espejo de tipos del contrato de `/query`**. El commit
> `9c493c4` ya sacó `project_id` del payload y de `types/api.ts`, y dejó vivos dos requirements que lo
> exigen. No es un MUST colgado que se caza antes de ejecutarlo: **ya está embarcado**, y hoy
> `chat-query:133` y el delta de `api-endpoints` de este mismo cambio se contradicen dentro del
> repositorio.
>
> **Tercera unidad, agregada después:** el **espejo de `Conversation`**. La proyección del listado
> deja de tener cuatro campos y gana `project_id`, sin lo cual UC-P3 no es construible desde el
> historial (ver `conversation-persistence §proyecciones-frozen-angostas…`). El espejo de tipos entra
> en el mismo delta que el contrato, por la regla de este repo: si se toca el schema, el espejo entra.
>
> **Secciones NO normativas:** `Nota de detección`, `Por qué el eje se mueve`, `La decisión sobre
> projectId y la query key`, `Inventario del eje project_id en el contrato de /query`,
> `Lo que este delta NO toca`.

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
~~El filtro por colección sobrevive como hook aparte~~ — **corregido por el Addendum 3 de
`conversation-endpoints`**: el filtro por colección se **retira del contrato**, así que no hay hook
que lo consuma. El control positivo que ese hook iba a dar lo da `useProjectConversations`, el filtro
por proyecto personal, que sí tiene consumidor (UC-P3). Ver `conversation-endpoints` A3.4.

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
| Listado filtrado por proyecto personal (detalle de proyecto, UC-P3) | `["conversations", "project", projectId]` |
| Invalidación tras cualquier mutación | `["conversations"]` (prefijo) |

## Inventario del eje `project_id` en el contrato de `/query` (NO normativo)

**La unidad es el requirement, no la capability.** El barrido cubre `openspec/specs/**` entero, no
sólo `chat-query`, porque una de las instancias vive dentro de una capability que **ya tenía delta**
en este cambio.

**Dos clases, y sólo una es de este delta.**

- **Clase A — espejo de tipos y payload.** La cláusula afirma la forma del schema del backend.
  Actualizar el espejo **preserva la intención** del requirement (*"espeja exactamente el schema
  Pydantic frozen"*), no la rediseña: hoy no lo espeja.
- **Clase B — el `ProjectSelector` y el eje de claims.** Exige leer `claims.project_ids` y armar UI
  con eso. Es rediseño de pantalla, depende del selector "Área de consulta", y es **PR6a**.

| Requirement | Sitio | Clase | Destino |
|---|---|---|---|
| `types-api-espeja-contrato-backend-frozen` | `chat-query:129-162` | **A** | **MODIFIED acá** |
| `use-query-knowledge-mutation-solo-en-lib-api` | `chat-query:205-238` | **A** | **MODIFIED acá** |
| `new-chat-url-is-canonicalized-after-first-answer` | `chat-query:867`, `:869-872`, `:909` | **A** | **MODIFIED acá** (ver abajo: `:867`/`:909` NO estaban colgados) |
| `project-selector-populado-desde-claims` | `chat-query:167-201` | **B** | ~~PR6a~~ **ENTRA — ver Addendum 5**: su cláusula de conjunto vacío es la fuente normativa del CRITICAL de UI |
| `contrato-completo-post-query-json-schema` | `query-answering:487-502` | A (backend) | Ya cubierto por el delta de `query-answering` de este mismo cambio |
| `router-composition-root-set-tenant-guc-antes-de-retrieval` | `query-answering:287`, `:308` | A (backend) | Ya cubierto por el delta de `query-answering` |
| `post-query` | `api-endpoints:35-242` | A (backend) | Ya cubierto por el delta de `api-endpoints` |
| `tipos-ts-espejan-contrato-backend-frozen` | `frontend-auth:701-748` (bloque de código `:719`) | **A** | Ya cubierto: el MODIFIED del delta de `frontend-auth` **retira el bloque de código entero** |

**Dos cláusulas que el reporte previo dio por colgadas y NO lo están.** `:867` (*"`ChatPanel` MUST
leer `variables.project_id`"*) y `:909` siguen siendo **verdaderas**: `variables` es `QueryInput`, el
tipo de entrada de la **mutación**, no `QueryRequest`. `project_id` sobrevive ahí a propósito, como
valor **de cliente** —clave de caché e identidad del contexto emisor de una respuesta tardía— y
`useQueryKnowledge.ts:66,80-87` lo dice explícitamente. Confundir las dos capas es exactamente el
error que reintroduciría el campo en el body, así que este delta lo fija por escrito en vez de
dejarlo en un comentario del código.

**Lo que sí estaba falso ahí es `:869-872`**, que afirma haber verificado un mecanismo
(*"la invalidación `["conversations", projectId]`"*) que este mismo delta acaba de declarar ilegal en
`conversation-mutations-invalidate-sidebar-list-query`. **Entra.** Prosa que afirma haber verificado
algo y quedó falsa no es prosa obsoleta común: induce a reintroducir el defecto, y deja el spec
contradiciéndose consigo mismo sobre la clave que este cambio arregla. El costo —copiar entero un
requirement de 13 escenarios— es real y se paga; un delta parcial sobre él sería peor.

## Lo que este delta NO toca (NO normativo)

- ~~**`project-selector-populado-desde-claims` — Clase B, PENDIENTE DE PR6a**~~ **CORREGIDO por el
  Addendum 5, y el diferimiento era insostenible.** El párrafo original decía que el requirement
  estaba colgado por nombrar `claims.project_ids` —retirado de `MeResponse` y de `Claims` por PR2b,
  `types/api.ts:289-292`— pero que cerrarlo era rediseñar el selector hacia "Área de consulta"
  (`general-query-scope`), o sea PR6a. **Eso confundió dos cláusulas distintas del mismo
  requirement.** El rediseño del selector sigue siendo PR6a y sigue afuera; lo que entra es la
  cláusula *"cuando `claims.project_ids` está vacío … deshabilitar el submit de la pregunta"*, que es
  la **fuente normativa** de la mitad de UI del CRITICAL del titular de conjunto vacío: mientras esa
  frase esté viva, arreglar la pantalla contradice un MUST vigente. Ver Addendum 5.
- **`api-error-rfc7807-dispara-toast` (`chat-query:479-482`)** usa la cadena
  `detail: 'project_id es requerido'` como **fixture** de un `ProblemDetail`. No manda nada sobre el
  contrato de `/query` —cualquier `detail` sirve—, así que no es un MUST colgado. Queda anotado
  porque el ejemplo ya no es un error que el backend pueda emitir.
- **`frontend-e2e` no tiene delta en este cambio y tiene cuatro requirements colgados del eje de
  claims** (`mock-oidc-strategy:99-121`, `login-programatico-por-rol:136`,
  `flujo-oidc-completo-analyst:168-183`, más la tabla `:23`/`:82`): todos exigen que el mock OIDC
  emita `project_ids` y `roles`, que PR2b retiró. **Es otro eje (claims), no el contrato de
  `/query`**, así que no entra en este delta — pero es una brecha real de PR2b, sin delta que la
  cubra, y se reporta al orquestador.
- **La etiqueta de área por fila** que Figma pide: ver el requirement
  `sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`, que fija su regla de render
  —`General` para el modo General, el `area_name` de la fila para un área— ahora que la proyección
  del listado transporta el eje de scope.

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

`tests/e2e/fixtures/mock-backend.ts` MUST interceptar `GET **/conversations` (con y sin query
string), `GET **/conversations/*` y `PATCH **/conversations/*` (además de las rutas ya stubeadas
`**/query` y `**/projects/*/sources`), devolviendo respuestas fijas consistentes con el contrato de
`conversation-endpoints`, para que los E2E de `/chat` no dependan de un backend real para el
historial o el renombrado.

Ningún stub de conversación MUST llevar un segmento de proyecto en su patrón. Si el mock deja de
interceptar alguna de las tres, los E2E de `/chat` pasan a pegarle a un backend inexistente y el
sidebar —o el renombrado— falla en E2E por una razón distinta a la del producto.

**El patrón `**/conversations/*` MUST NOT solaparse con `**/conversations`.** Con las rutas
desanidadas los dos patrones comparten prefijo, cosa que no pasaba cuando el detalle vivía bajo
`/projects/*/`. Un glob demasiado ancho hace que el stub del detalle atienda el listado y devuelva la
forma equivocada, y el E2E falla con un error de render en vez de con un error de ruteo.
(Previously: interceptaba `GET **/projects/*/conversations` —la ruta anidada—, y luego
`GET **/conversations` para el listado pero `GET|PATCH **/projects/*/conversations/*` para el detalle
y el renombrado, rutas que A3 retira.)

#### Scenario: el mock intercepta el listado por persona y el detalle

- GIVEN `mock-backend.ts` configurado para un test E2E de `/chat`
- WHEN el navegador hace `GET /conversations` y luego `GET /conversations/{id}`
- THEN ambas requests son interceptadas por el mock, sin llegar a un backend real
- **AND** la primera devuelve una lista y la segunda un detalle — los patrones no se solapan
- _Verificación playwright:_ `mock-backend.ts` (fixture, verificado por los specs de `/chat` que lo
  usan)

#### Scenario: el mock intercepta el listado con query string

- GIVEN el mismo mock
- WHEN el navegador hace `GET /conversations?limit=1` (el resume de `/chat` sin id)
- THEN la request es interceptada y devuelve a lo sumo una conversación — la lista, no un detalle
- _Verificación playwright:_ `mock-backend.ts`

#### Scenario: el mock intercepta la ruta PATCH de renombrado

- GIVEN `mock-backend.ts` configurado para un test E2E de `/chat` que renombra una conversación
- WHEN el navegador hace `PATCH /conversations/{id}` con un body `title`
- THEN la request es interceptada por el mock y devuelve una respuesta fija de conversación con el
  nuevo título
- _Verificación playwright:_ `mock-backend.ts` (fixture, verificado por el spec de renombrado de
  `/chat` que lo usa)

---

### Requirement: types-api-espeja-contrato-backend-frozen

`types/api.ts` MUST definir las interfaces TypeScript `QueryRequest` y `QueryResponse`
que espejan exactamente los schemas Pydantic frozen del backend. `QueryRequest` MUST
contener `question: string`, el **scope declarado** —`scope_kind?: "area" | "general"` y
`area_id?: string`, requerido si y sólo si `scope_kind === "area"`— y `top_k?: number`.
`QueryRequest` MUST NOT contener `project_id`. `QueryResponse`
MUST contener `answer: string | null`, `sources: QuerySource[]`, `status: string` y
`confidence: number | null`. La interfaz auxiliar `QuerySource` MUST contener al menos
`source_url: string` y `chunk_index: number` (D-citas del backend). `ProblemDetail`
(RFC 7807) MUST también definirse en `types/api.ts` con al menos `type: string`,
`title: string`, `status: number` y `detail: string`.

El campo MUST retirarse en vez de conservarse-e-ignorarse. Pydantic descarta las claves
desconocidas, así que un cliente que lo siga enviando obtiene una request **válida** que resuelve
en silencio a General —un scope MÁS ANCHO que el pretendido, sin que nada lo diga—. Un campo que
parece decidir algo y no decide nada es peor que uno ausente.

MUST NOT inventar campos que no existan en el schema Pydantic frozen (por ejemplo, NO
agregar `org_id` a `QueryResponse` — el backend no lo expone). MUST NOT omitir `confidence`
ni `sources`. TypeScript `strict` MUST estar habilitado; el typecheck (`tsc --noEmit`)
MUST pasar sin errores sobre este archivo.
(Previously: `QueryRequest` MUST contener `project_id: string`, `question: string` y `top_k: number`,
sin ninguna cláusula de scope.)

#### Scenario: QueryResponse incluye todos los campos del contrato backend

- **GIVEN** el archivo `types/api.ts` con la interfaz `QueryResponse`
- **WHEN** `tsc --noEmit` se ejecuta sobre el proyecto
- **THEN** exit code 0 (sin errores de tipos)
- **AND** la interfaz contiene `answer: string | null`, `sources: QuerySource[]`,
  `confidence: number | null` y `status: string`
- _Verificación:_ `tsc --noEmit` (`npm run typecheck`, gate de CI en `.gitlab/ci/lint.yml`)

#### Scenario: QuerySource contiene source_url y chunk_index

- **GIVEN** un objeto `{ source_url: 's3://bucket/doc.pdf', chunk_index: 2 }` asignado
  a una variable de tipo `QuerySource`
- **WHEN** `tsc --noEmit`
- **THEN** exit code 0 (la asignación es válida — los campos requeridos están presentes)
- _Verificación:_ `tsc --noEmit` (`npm run typecheck`, gate de CI en `.gitlab/ci/lint.yml`)

#### Scenario: QueryRequest declara el scope y no acepta project_id

Control negativo, y **es la mitad que hace falta**: sin él, una interfaz que agregue `scope_kind`
**y además** deje `project_id` satisface los dos escenarios de arriba exactamente igual que la
correcta.

- **GIVEN** un literal `QueryRequest` con `scope_kind: "general"`, `question` y `project_id`
- **WHEN** `tsc --noEmit` corre sobre `types/api.test-types.ts`
- **THEN** el `@ts-expect-error` sobre `project_id` **se cumple** (asignarlo es un error de tipos), y
  un literal con `scope_kind: "area"` más `area_id` compila sin error
- _Verificación:_ `tsc --noEmit` sobre `types/api.test-types.ts` (`@ts-expect-error project_id must
  not be a QueryRequest body field`)

#### Scenario: el fixture del contrato dejó de transportar el id de colección

La mitad de runtime, no redundante con la anterior: `tsc` se borra en compilación, así que sólo un
`in` ejecutado prueba que el **fixture** —lo que este archivo existe para mantener honesto— dejó de
llevar el campo.

- **GIVEN** el fixture `queryReq` de `types/api.test-types.ts`
- **WHEN** se inspecciona en runtime
- **THEN** `queryReq.scope_kind === "general"` y `"project_id" in queryReq === false`
- _Verificación vitest:_ `types/api.test.ts`, caso
  `QueryRequest declares a scope and carries no scalar collection id`

> **El instrumento de los dos primeros escenarios es el typecheck, NO vitest.** Sus cláusulas `THEN` afirman la forma de una interfaz de TypeScript, y las interfaces se borran en compilación: un test de vitest no puede leerlas en runtime. Las citas anteriores nombraban tres tests de vitest que nunca existieron — no por un olvido, sino porque no podían hacer el trabajo. Este repo no usa `expectTypeOf` ni `assertType` en ninguna parte. Los requirements SÍ están verificados: `tsc --noEmit` corre en cada pipeline. Si alguna vez hace falta afirmar una forma de tipo desde la suite, eso exige adoptar el testeo de tipos de vitest primero, y esa es una decisión aparte.

---

### Requirement: use-query-knowledge-mutation-solo-en-lib-api

El hook `useQueryKnowledge` MUST vivir exclusivamente en `lib/api/useQueryKnowledge.ts`. MUST usar
`useMutation` de TanStack Query. MUST hacer un `POST` a `/query` cuyo **body** sea exactamente
`{ scope_kind, question, top_k: 10, conversation_id }`. MUST NO hardcodear la URL base —
el `client.ts` prepende `NEXT_PUBLIC_API_URL`. El `top_k` por defecto MUST ser 10
(consistente con el backend schema). MUST exponer `{ mutate, isPending, data, error }`.

**El body MUST NOT transportar `project_id`.** El eje de `/query` es el scope autorizado, no una
colección escalar (`api-endpoints` → `post-query`).

**El scope MUST declararse, no quedar implícito.** Mientras no exista el selector "Área de consulta"
(`general-query-scope`, PR6a), el hook MUST enviar `scope_kind: "general"` **explícitamente**. Un
`scope_kind` ausente resuelve a General del lado del servidor, así que omitirlo daría el mismo
resultado observable —y ésa es justamente la razón para no omitirlo: un General accidental y uno
elegido MUST ser distinguibles en la request misma.

**`project_id` sobrevive como entrada de la MUTACIÓN, y sólo eso.** `QueryInput` MUST conservar
`project_id: string` como valor **de cliente**: identifica el proyecto emisor de una respuesta tardía
para `new-chat-url-is-canonicalized-after-first-answer`. MUST NOT viajar en el body y MUST NOT
decidir nada sobre autorización ni retrieval. La entrada de la mutación y el body de la request son
**dos contratos distintos**; tratarlos como uno es lo que reintroduce el campo en el payload.

Ningún componente (`atoms/`, `molecules/`, `organisms/`, `app/`) MUST importar
`lib/api/client.ts` directamente. Si un test de componente tiene que mockear `client.ts`
para que el componente funcione, ese componente violó la frontera — el apply MUST corregirlo.
(Previously: el body era `{ project_id, question, top_k: 10 }`, sin scope declarado y con la
colección escalar como eje.)

#### Scenario: useQueryKnowledge envía POST /query con el body correcto

- **GIVEN** un mock del cliente HTTP que captura el cuerpo de la request
- **AND** el hook montado con `renderHook(() => useQueryKnowledge())`
- **WHEN** `result.current.mutate({ project_id: 'p1', question: '¿qué es un acorde?', conversation_id: null })`
- **THEN** la request es un `POST` a `/query` con body
  `{ scope_kind: 'general', question: '¿qué es un acorde?', top_k: 10, conversation_id: null }`
- _Verificación vitest:_ `test_use_query_knowledge_posts_to_query_with_correct_body`

#### Scenario: el body declara General explícitamente

- **GIVEN** el hook montado y una mutación emitida sin ninguna elección de scope del usuario
- **WHEN** la request se resuelve
- **THEN** el body parseado tiene `scope_kind === "general"` — presente, no ausente
- _Verificación vitest:_ `test_query_body_declares_general_scope_explicitly`

#### Scenario: el body no lleva ningún id de colección escalar

Par deliberado con el anterior: el primero afirma el valor que SÍ se manda, éste la clave que NO. Sin
él, un `project_id` dejado al lado de `scope_kind` pasaría igual.

- **GIVEN** el hook montado y una mutación emitida con `project_id: 'p1'`
- **WHEN** la request se resuelve
- **THEN** las claves del body son exactamente
  `["conversation_id", "question", "scope_kind", "top_k"]` — sin `project_id`
- _Verificación vitest:_ `test_query_body_does_not_carry_a_scalar_collection_id`

#### Scenario: useQueryKnowledge retorna isPending=true durante la request

- **GIVEN** el hook montado y el cliente HTTP bloqueado (Promise pendiente)
- **WHEN** `result.current.mutate({ project_id: 'p1', question: 'q', conversation_id: null })`
- **THEN** `result.current.isPending === true`
- _Verificación vitest:_ `test_use_query_knowledge_is_pending_during_request`

#### Scenario: ningún componente importa client.ts directamente

- **GIVEN** el grafo de imports del proyecto (verificado con `tsc --noEmit` + análisis estático)
- **WHEN** se busca importaciones de `lib/api/client` en `components/` y `app/`
- **THEN** no se encuentra ninguna (solo `lib/api/useQueryKnowledge.ts` y `lib/api/useCreateSource.ts` importan `client.ts`)
- _Verificación vitest:_ `test_no_component_imports_api_client_directly`

---

### Requirement: new-chat-url-is-canonicalized-after-first-answer (agregado por `chat-url-canonicalization`)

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
  no es el `activeProjectId` vigente, MUST NOT prefetchear ni navegar. `ChatPanel` se RE-RENDERIZA
  (no se remonta) cuando solo cambia `projectId`, de modo que una consulta emitida antes de un switch
  del `ProjectSelector` resuelve después, y arrastrar el URL a una conversación que el usuario emitió
  bajo otro contexto es la misma clase de tirón que la guarda de desmontaje impide.
  (Corrección A5: este bullet justificaba la guarda diciendo que sin ella la página prefetchearía
  `['conversation', <proyecto nuevo>, <conversación del proyecto viejo>]`. **Esa clave cruzada no
  existe** — la clave es `['conversation', conversationId]` y no lleva proyecto, así que el prefetch
  cruzado que el párrafo describía es inconstruible. El MUST se conserva; lo que se retira es una
  justificación falsa, que es peor que ninguna porque induce a re-agregar el proyecto a la clave.)
- **NO tener ningún proyecto seleccionado NO es un contexto abandonado, y MUST NOT bloquear la
  canonicalización.** Sin proyecto no hay contexto emisor que haya cambiado: no hay nada de qué
  cambiar. Una guarda escrita como *"hay `activeProjectId` vigente **y** coincide"* deja al titular
  de conjunto vacío —cuyo `GET /projects` devuelve `[]` para siempre
  (`conversation-endpoints §el-titular-de-conjunto-vacio-alcanza-su-propio-historial`)— con una
  pestaña `?new=1` que responde y **nunca** canonicaliza, o sea exactamente el URL obsoleto de
  control primario muerto que este requirement existe para cerrar. La verificación de contexto emisor
  MUST por lo tanto no aplicarse cuando no hay ningún proyecto seleccionado.

`ChatPanel` MUST anunciar el proyecto con el que la mutación fue EMITIDA, y MUST NOT leerlo de su
prop `projectId` vigente: mientras la mutación está pendiente TanStack re-lee `onSuccess` del ÚLTIMO
render (`useMutation.js:20-21` -> `mutationObserver.js:34-35` -> `mutation.js:123`), así que después
de un switch esa prop ya es el proyecto al que el usuario cambió y la comparación de la página sería
una tautología. `lib/api/useQueryKnowledge.ts` MUST por lo tanto reenviar a su caller las `variables`
de la mutación —que TanStack captura una vez por mutación y nunca reescribe— y `ChatPanel` MUST leer
`variables.project_id`.

**`variables.project_id` es la entrada de la MUTACIÓN, no un campo del body.** `variables` es
`QueryInput`, no `QueryRequest`: el payload de `/query` MUST NOT transportar `project_id`
(`use-query-knowledge-mutation-solo-en-lib-api`; `api-endpoints` → `post-query`). Se dice acá porque
la cláusula de arriba es el único lugar del spec donde `project_id` sigue siendo legítimo, y leerla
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

- GIVEN un usuario cuyo catálogo de proyectos es vacío —`GET /projects` devuelve `[]`— en
  `/chat?new=1`
- WHEN hace una pregunta y `/query` responde con un `conversation_id` nuevo
- THEN los turnos se prefetchean y el URL pasa a `/chat/{conversation_id}`
- _Verificación vitest:_ `test_new_param_url_is_canonicalized_with_no_project_selected`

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

---

### Requirement: types-api-includes-conversation-and-query-identity-fields (agregado por `figma-conversation-domain`)

`types/api.ts` MUST definir (a mano, sin generación desde OpenAPI, per AD-B6-5) las interfaces
`Conversation` (`id`, `title`, `updated_at`, `message_count`, `project_id: string | null`,
`scope_kind: "area" | "general"`, `area_id: string | null`, `area_name: string | null`),
`ConversationDetail` (`id`, `title`, `updated_at`, `turns: ConversationTurn[]`), y `ConversationTurn`
(`id`, `turn_index`, `question`, `answer: string | null`, `confidence: number | null`,
`retrieval_agreement: number | null`, `sources: QuerySource[]`, `usage`, `created_at`).
`QueryRequest` MUST ganar `conversation_id: string | null`; `QueryResponse` MUST ganar
`conversation_id: string` y `message_id: string`. MUST NOT omitir `confidence` ni
`retrieval_agreement` de `ConversationTurn` (el turno persistido emite ambos).

**`project_id` MUST ser `string | null`, no `string | undefined` ni opcional.** El backend lo emite
siempre, con `null` para una conversación no agrupada
(`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
Tipar el campo como opcional haría indistinguibles "no agrupada" de "el servidor no lo mandó", y esa
es exactamente la distinción sobre la que UC-P3 decide si ofrece la acción de quitar.

**`area_id` y `area_name` MUST ser `string | null` por la misma razón, y `scope_kind` MUST ser la
unión `"area" | "general"`, no `string`.** El backend emite las tres claves siempre, con `null` en
modo General (`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
Declarar `area_name` opcional volvería indistinguible "esta conversación no tiene área" de "el
servidor no mandó el campo", y la etiqueta de la fila se decide precisamente sobre esa distinción.
Y tipar `scope_kind` como `string` dejaría pasar cualquier literal: la unión cerrada es lo que hace
que el `switch` de la etiqueta sea exhaustivo en compilación.
(Previously: `Conversation` se declaraba con cinco campos —`id`, `title`, `updated_at`,
`message_count`, `project_id`— espejando la proyección angosta de cinco que el backend tenía antes
de este cambio, sin ningún campo del eje de scope. Antes de eso eran cuatro, sin `project_id`.)

#### Scenario: ConversationTurn tipa los dos campos de confianza y el answer nullable

- GIVEN la interfaz `ConversationTurn` en `types/api.ts`
- WHEN `tsc --noEmit` corre sobre el proyecto
- THEN exit code 0 y la interfaz contiene `answer: string | null`, `confidence: number | null`,
  `retrieval_agreement: number | null`
- _Verificación:_ `tsc --noEmit` (`npm run typecheck`, gate de CI en `.gitlab/ci/lint.yml`)

#### Scenario: `Conversation` exige `project_id` y admite `null`

- GIVEN un literal de `Conversation` **sin** `project_id` en `types/api.test-types.ts`
- WHEN `tsc --noEmit` corre
- THEN el `@ts-expect-error` sobre ese literal **se cumple** (falta una propiedad requerida), y un
  literal con `project_id: null` y otro con `project_id: "p-1"` compilan sin error
- _Verificación:_ `tsc --noEmit` sobre `types/api.test-types.ts` (`@ts-expect-error Conversation must
  carry project_id`)

#### Scenario: `Conversation` exige el eje de scope y cierra `scope_kind`

- GIVEN literales de `Conversation` en `types/api.test-types.ts`: uno **sin** `area_name`, uno con
  `scope_kind: "todas"` y uno con `area_name: undefined`
- WHEN `tsc --noEmit` corre
- THEN los tres `@ts-expect-error` **se cumplen** (propiedad requerida ausente, literal fuera de la
  unión, y `undefined` no asignable a `string | null`)
- AND un literal con `scope_kind: "general"`, `area_id: null`, `area_name: null` y otro con
  `scope_kind: "area"`, `area_id: "a-1"`, `area_name: "Tecnología"` compilan sin error
- _Verificación:_ `tsc --noEmit` sobre `types/api.test-types.ts` (`@ts-expect-error Conversation must
  carry the scope axis`)

#### Scenario: el fixture del contrato transporta el agrupador

La mitad de runtime, no redundante con la anterior: `tsc` se borra en compilación, así que sólo un
`in` ejecutado prueba que el **fixture** dejó de espejar la forma vieja de cuatro campos.

- GIVEN el fixture de `Conversation` de `types/api.test-types.ts`
- WHEN se inspecciona en runtime
- THEN `"project_id" in conversation === true`
- _Verificación vitest:_ `types/api.test.ts`, caso
  `Conversation carries the personal project grouping id`

> **El instrumento de los escenarios de forma es el typecheck, NO vitest.** Sus cláusulas `THEN` afirman la forma de una interfaz de TypeScript, y las interfaces se borran en compilación: un test de vitest no puede leerlas en runtime. Las citas anteriores nombraban tres tests de vitest que nunca existieron — no por un olvido, sino porque no podían hacer el trabajo. Este repo no usa `expectTypeOf` ni `assertType` en ninguna parte. Los requirements SÍ están verificados: `tsc --noEmit` corre en cada pipeline. Si alguna vez hace falta afirmar una forma de tipo desde la suite, eso exige adoptar el testeo de tipos de vitest primero, y esa es una decisión aparte.

---

## MODIFIED Requirements (Addendum 3 — las rutas de conversación pierden el segmento de proyecto)

Estos dos requirements **no estaban en este delta** y construyen a mano una URL que
`conversation-endpoints` A3 retira. Entran porque la unidad es el requirement.

**Barrido, para que se pueda auditar en vez de creer.** Se grepeó `/conversations` sobre
`openspec/specs/**` entero: matchean cinco capabilities —`conversation-endpoints`, `chat-query`,
`api-endpoints`, `query-answering` y `frontend-app-shell`—. Inventario **por requirement**, que es la
unidad:

| Requirement | Capability | Estado |
|---|---|---|
| `use-conversations-list-hook-for-sidebar` | `chat-query` | Ya MODIFIED en este delta |
| `bare-chat-resumes-latest-conversation` | `chat-query` | Ya MODIFIED en este delta |
| `e2e-mock-backend-stubs-conversation-routes` | `chat-query` | Ya MODIFIED, **actualizado por A3** |
| `use-rename-conversation-hook-commits-title-patch` | `chat-query` | **Entra acá** |
| `conversation-turns-load-from-server-on-mount` | `chat-query` | **Entra acá** |
| `navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape` | `frontend-app-shell` | **Entra en el delta de esa capability** |
| las que nombran ruta en `conversation-endpoints` | `conversation-endpoints` | Cubiertas por su propio delta y su Addendum 3 |
| `turn-conflict-shows-generic-toast-and-refetches` | `chat-query` | **NO** necesita cambio: cita `GET .../conversations/{id}` sin prefijo (texto verificado, no asumido) |
| `post-query` | `api-endpoints` | **NO** necesita cambio: su delta ya dice *"el listado de conversaciones del solicitante"*, sin nombrar ruta |
| `router-composition-root-set-tenant-guc-antes-de-retrieval` | `query-answering` | **NO** necesita cambio: el main spec cita `GET /projects/{project_id}/conversations/{conversation_id}` (`:351`) pero su MODIFIED en este mismo cambio ya lo reescribió a *"se consulta el detalle de esa conversación"* |

### Requirement: use-rename-conversation-hook-commits-title-patch (agregado por `figma-conversation-chrome`)

`lib/api/useRenameConversation.ts` MUST exportar un hook `useRenameConversation()` **sin
parámetros**, modelado en `useDeleteSource.ts:69-89`, usando `useMutation` de TanStack Query. MUST
llamar `apiClient('/conversations/{conversationId}', { method: 'PATCH', body: { title } })`
(`PATCH /conversations/{cid}`,
`conversation-endpoints §renombrado-de-conversacion-propia-no-exige-permiso-nombrado`). El argumento
`title` MUST ser trimmed y acotado a 1..80 caracteres antes de que la request sea enviada (bound en
server: `api/schemas/conversations.py:153`, `application/services/conversation_title.py:41`); el hook
MUST NOT enviar una request para un title que sea vacío o whitespace-only después de trimming.

**El parámetro `projectId` se va, no queda opcional**, por la misma razón que ya se aplicó a los dos
hooks del sidebar: quitarlo convierte cada call site viejo en un error de compilación, y dejarlo
opcional deja el arreglo sobreviviendo al defecto. Es la palanca más barata que hay acá.
(Previously: el hook era `useRenameConversation(projectId: string)` y construía
`/projects/{projectId}/conversations/{conversationId}`, una ruta que A3 retira.)

#### Scenario: el hook envía un PATCH con el título trimmed

- GIVEN `vi.mock('../../lib/api/client')` capturando la request
- AND el hook montado con `renderHook(() => useRenameConversation())`
- WHEN `result.current.mutate({ conversationId: 'c-1', title: '  New title  ' })`
- THEN `apiClient` es llamado con method `PATCH` con `/conversations/c-1` y body
  `{ title: 'New title' }`
- **AND** la URL no contiene el segmento `projects`
- _Verificación vitest:_ `test_use_rename_conversation_sends_patch_with_trimmed_title` — test
  EXISTENTE, **cuerpo modificado**

#### Scenario: el hook rechaza un title vacío

- GIVEN el hook montado como arriba
- WHEN `result.current.mutate({ conversationId: 'c-1', title: '   ' })`
- THEN `apiClient` nunca es llamado
- _Verificación vitest:_ `test_use_rename_conversation_rejects_blank_title_without_a_request` — test
  EXISTENTE, **cuerpo modificado** (misma propiedad, firma nueva)

#### Scenario: la firma del hook no acepta un projectId

Control negativo. Sin él, dejar el parámetro y **también** construir la URL nueva pasa los dos
escenarios de arriba, y el call site viejo sigue compilando.

- GIVEN el módulo `useRenameConversation.ts`
- WHEN se intenta invocar `useRenameConversation('proj-1')`
- THEN el typecheck falla
- _Verificación:_ `task typecheck:frontend` — la propiedad la impone el compilador, no un test de
  runtime; un test de vitest no puede verificar la ausencia de un parámetro de TypeScript porque el
  tipo se borra en compilación

---

### Requirement: conversation-turns-load-from-server-on-mount (agregado por `figma-conversation-domain`)

`ChatPanel` MUST aceptar un `conversationId?: string | null` opcional. Al montar (o cuando
`conversationId` resuelto cambia), MUST cargar los turnos vía `GET /conversations/{conversationId}` y
usarlos como historial inicial en lugar de `useState<ChatMessage[]>([])`. Cada turno persistido MUST
mapearse a un `ChatMessage` con `id: string` (el `id` de turno del servidor, ya NO
`Date.now(): number`); `openSourcesForMessageId` y las claves de `feedback` MUST ser
`string | null` / `Record<string, ...>` consistentemente.

**El `projectId` requerido se retira de la carga de turnos.** La ruta ya no lo lleva y no hay valor
que pasarle: para el titular de conjunto vacío (`conversation-endpoints` A3.2) no existe ninguno. Si
`ChatPanel` conserva un `projectId` por otra razón —clave de caché de la mutación, identidad del
contexto emisor de una respuesta tardía (`§new-chat-url-is-canonicalized-after-first-answer`
`:867`)— MUST NOT usarse para construir esta URL.
(Previously: `ChatPanel` MUST aceptaba un `projectId` **requerido** y cargaba los turnos vía
`GET /projects/{projectId}/conversations/{conversationId}`, una ruta que A3 retira.)

#### Scenario: recargar la página mantiene el mismo transcript

- GIVEN una conversación con dos turnos persistidos en el servidor
- WHEN `ChatPanel` se monta con el `conversationId` de esa conversación
- THEN el historial mostrado contiene los dos turnos, con `id` de tipo string igual al `id` del
  servidor
- **AND** la request de carga fue a `/conversations/{id}`, sin segmento `projects`
- _Verificación vitest:_ `ChatPanel.test.tsx` —
  `test_chat_panel_loads_turns_from_the_unnested_conversation_route`

#### Scenario: abrir el drawer de una fuente usa el id string del turno

- GIVEN un turno cargado del servidor con `id: 'turn-uuid-1'`
- WHEN el usuario abre su pill "Fundamentado en N fuentes"
- THEN `openSourcesForMessageId === 'turn-uuid-1'` y el drawer muestra las fuentes de ese turno
- _Verificación vitest:_ `ChatPanel.test.tsx` — escenario EXISTENTE, sin cambios

#### Scenario: el transcript carga sin ningún proyecto activo

Es el escenario del titular de conjunto vacío del lado del cliente, y sin él el desanidado del
frontend no tiene matador: con un `projectId` disponible, la ruta vieja y la nueva se comportan igual.

- GIVEN un usuario cuyo catálogo de proyectos está vacío y una conversación propia con dos turnos
- WHEN `ChatPanel` se monta con ese `conversationId`
- THEN el transcript muestra los dos turnos — no queda vacío ni muestra un error
- _Verificación vitest:_ `test_chat_panel_loads_the_transcript_with_no_active_project`

---

## ADDED Requirements

### Requirement: project-scoped-conversations-hook-is-a-separate-hook

El listado filtrado por **proyecto personal** MUST vivir en un hook propio,
`useProjectConversations(projectId: string)`, con clave `["conversations", "project", projectId]`,
llamando al listado con el filtro por proyecto personal del contrato de `conversation-endpoints`.
MUST NOT fetchear con `projectId` nulo o vacío.

MUST NOT compartir implementación de clave con `useConversations()`: el discriminador literal
`"project"` existe para que un `projectId` no pueda ocupar la posición del historial por persona.

**MUST NOT existir ningún hook de conversaciones filtrado por colección ni por área.** El contrato no
acepta esos filtros (`conversation-endpoints` A3.4), y un hook que los mande produce un listado
idéntico al sin filtrar — el modo de falla más caro, porque parece funcionar.

Este hook es además el **control positivo del historial por persona**: sin un filtro que acote, un
hook que ignore el filtrado satisface el escenario de "la conversación nueva aparece" exactamente
igual que el correcto. A diferencia del filtro por colección que reemplaza, éste tiene consumidor
—el detalle de proyecto de UC-P3— e índice que lo sirve.

#### Scenario: el hook filtrado devuelve sólo las de ese proyecto

**Control positivo del historial por persona.**

- GIVEN un backend mockeado con conversaciones agrupadas en `p-1`, en `p-2` y una sin agrupar
- WHEN `renderHook(() => useProjectConversations('p-1'))` resuelve
- THEN la request lleva el filtro por `p-1`, y el resultado contiene sólo las de `p-1`, sin la sin
  agrupar
- _Verificación vitest:_ `test_use_project_conversations_requests_the_project_scoped_list`
  (`apps/frontend/tests/unit/useProjectConversations.test.ts:116`) — cita reapuntada: ese test
  afirma exactamente este escenario (la request lleva `project_id=pp-1` y `data` es sólo
  `[IN_PROJECT]`), bajo otro nombre

#### Scenario: el historial por persona es superconjunto estricto del filtrado

- GIVEN el mismo backend mockeado
- WHEN se resuelven `useConversations()` y `useProjectConversations('p-1')`
- THEN el primero contiene todas, incluida la sin agrupar, y el segundo es un subconjunto propio
- _Verificación vitest:_ `test_person_history_is_a_strict_superset_of_the_project_filtered_list`

#### Scenario: las dos claves no colisionan

- GIVEN los dos hooks montados en el mismo `QueryClient`
- WHEN se inspeccionan las claves cacheadas
- THEN existen `["conversations", "me"]` y `["conversations", "project", "p-1"]` como entradas
  distintas, y ninguna sobrescribe a la otra
- _Verificación vitest:_ `test_project_collection_and_person_conversation_keys_do_not_collide`
  (`apps/frontend/tests/unit/useProjectConversations.test.ts:193`) — cita reapuntada: el test existe
  con ese nombre, no con el que este delta escribió

#### Scenario: ningún hook de conversaciones manda un filtro de colección o de área

Control negativo. Sin él, dejar el hook viejo en el árbol pasa los tres escenarios de arriba.

- GIVEN el módulo de hooks de conversación del frontend
- WHEN se enumeran las URLs que sus hooks construyen
- THEN ninguna lleva un parámetro de colección ni de área
- _Verificación vitest:_ `test_no_conversation_hook_sends_a_collection_or_area_filter`

---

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
| `"general"` | el literal **`General`** |
| `"area"` | el `area_name` de la fila, tal cual viene |

**`General` MUST ser la etiqueta del modo General, y `Todas` MUST NOT usarse.** El frame de Figma
rotula esa fila `Todas`, y **el frame está desactualizado**: §6.2 del documento de requerimientos
resolvió la contradicción fijando que el modo se llama **General**. Se deja escrito acá porque el
diseño dice lo contrario y quien lo mire después va a copiar el frame.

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
`null`: con `scope_kind == "general"` la respuesta correcta es `General`, no el nombre de un área.

**El nombre del proyecto es una etiqueta SEPARADA, y sí se resuelve en el cliente.** La fila del
sidebar muestra `área · 📁 proyecto`. El nombre del proyecto MUST resolverse contra el catálogo de
proyectos personales que el cliente ya carga —completo **por construcción**, porque los proyectos
personales son del propio usuario—, indexado por el `project_id` de la fila. MUST NOT mostrarse el
nombre del proyecto **en lugar** de la etiqueta de área.
(Previously: este requirement se llamaba
`sidebar-area-label-requires-a-contract-that-today-does-not-exist` y prohibía renderizar cualquier
etiqueta de área, porque la proyección del listado no transportaba el eje de scope. El contrato ya
lo transporta, así que la prohibición se reemplaza por la regla de render; los dos MUST NOT que
siguen vigentes —no derivar del `project_id`/proyecto activo, y no pedir por fila— se conservan.)

#### Scenario: una fila de área muestra su area_name

- GIVEN una fila con `scope_kind: "area"` y `area_name: "Service Delivery Management"`
- WHEN la fila renderiza
- THEN aparece el texto `Service Delivery Management`
- _Verificación vitest:_ `test_conversation_list_item_renders_the_area_name_from_the_row`

#### Scenario: una fila General muestra `General`, nunca `Todas`

- GIVEN una fila con `scope_kind: "general"`, `area_id: null` y `area_name: null`
- WHEN la fila renderiza
- THEN aparece el texto `General`
- AND **no** aparece el texto `Todas`
- AND no aparece ningún nombre de área ni una etiqueta vacía
- _Verificación vitest:_ `test_conversation_list_item_labels_general_scope_as_general_not_todas`

#### Scenario: la etiqueta no se fabrica desde el project_id ni desde el proyecto activo

Control negativo de la regla: una implementación que rotule con el proyecto pasa los dos escenarios
de arriba en cuanto el `area_name` coincida, así que hace falta una fila donde los dos ejes difieran.

- GIVEN una fila con `scope_kind: "general"`, `project_id: "p-1"`, un proyecto `p-1` llamado `Arcor`
  en la caché del cliente, y un proyecto activo distinto en el store
- WHEN la fila renderiza
- THEN la etiqueta de área es `General`
- AND `Arcor` aparece **sólo** como etiqueta de proyecto, nunca como etiqueta de área
- AND el nombre del proyecto activo no aparece en la fila
- _Verificación vitest:_ `test_conversation_list_item_does_not_derive_an_area_label_from_project_id`
  — test EXISTENTE, **cuerpo modificado** (antes afirmaba que no había etiqueta alguna; ahora afirma
  que la etiqueta es `General` y que el proyecto no la suplanta)

#### Scenario: el historial no dispara una request por fila

- GIVEN un historial resuelto con veinte conversaciones, con áreas distintas entre ellas
- WHEN el sidebar renderiza
- THEN `apiClient` fue llamado una sola vez para el historial, y ninguna vez por fila
- _Verificación vitest:_ `test_sidebar_history_does_not_fetch_per_row`

#### Scenario: y las veinte filas están rotuladas

Control positivo del anterior, y **es la mitad que hace falta**: una pantalla que no pide nada
satisface "ninguna request por fila" trivialmente, incluida una que no renderice ninguna etiqueta.

- GIVEN el mismo historial de veinte conversaciones con áreas distintas
- WHEN el sidebar renderiza
- THEN las veinte filas muestran una etiqueta no vacía
- AND cada etiqueta es el `area_name` de su propia fila, o `General` si su `scope_kind` lo es
- _Verificación vitest:_ `test_sidebar_history_labels_every_row_from_its_own_payload` — **a crear**

---

## Addendum 5 — la pantalla de chat deja de gatearse con una colección (NO normativo)

Fundamento de los bloques con la marca **(A5)**. El Addendum 3 desanidó las cinco rutas de
conversación propia y cerró el CRITICAL **del lado del servidor**: el titular de conjunto vacío ya
puede leer, renombrar, borrar y compartir lo suyo, con test de extremo a extremo sobre Postgres real.

**La pantalla, en cambio, sigue cerrada, y se verificó leyendo el código, no infiriéndolo.**
`app/(app)/chat/page.tsx:237` y `app/(app)/chat/[conversationId]/page.tsx:111` montan `ChatPanel`
sólo dentro de `{activeProjectId ? … : "Seleccioná un proyecto para comenzar."}`. Para el Miembro
cuyo Nivel no habilita ninguna carpeta, `GET /projects` devuelve `[]`, así que `activeProjectId` es
`null` para siempre y las dos rutas muestran ese mensaje. La segunda es la peor: el sidebar **lista**
la conversación y la página se niega a mostrarla.

### A5.1 — El mensaje pide una acción imposible, y eso es peor que no decir nada

*"Seleccioná un proyecto para comenzar"* nombra un control que para ese sujeto no tiene ninguna
opción: el `ProjectSelector` sólo se renderiza con `projectIds.length > 1`, y su lista está vacía. Un
mensaje que instruye una acción irrealizable le atribuye la falla al usuario y lo deja sin salida.

### A5.2 — El valor que gatea la pantalla no decide nada de la consulta

`activeProjectId` es una **colección**, o sea el eje que este cambio declaró legado. Verificado:

| Lo que se suponía que decidía | Lo que decide hoy |
|---|---|
| El scope de la consulta | Nada: el body de `/query` es `{scope_kind: "general", question, top_k, conversation_id}` y PR3c retiró `project_id` de `QueryRequest` (`useQueryKnowledge.ts:66,80-87,138-152`) |
| La carga de turnos | Nada: la clave es `['conversation', conversationId]` (`useConversationTurns.ts:16,49-66`) |
| La invalidación tras responder | Nada: es el prefijo COMPLETO `["conversations"]`, deliberadamente sin proyecto |
| Resolver la última conversación | Nada: `useLatestConversation()` no toma proyecto desde PR3c |

**Grep de `projectId` dentro de `ChatPanel`: un solo uso vivo**, `mutate({ project_id: projectId, … })`
(`ChatPanel.tsx:412`), y de ahí sale únicamente hacia `variables.project_id` →
`onConversationAdopted(id, projectId)` → la comprobación de contexto emisor de la página. Es un token
de identidad del contexto que emitió la consulta; no viaja en ninguna request y no es clave de
ninguna caché.

### A5.3 — La compuerta se retira SIN reemplazo, y el reemplazo tentador reproduce el defecto

No hay ninguna condición que el usuario deba satisfacer antes de preguntar en modo General. Y
gatear por **área** en vez de por colección no arregla nada para el mismo sujeto:
`general-query-scope` exige que el selector "Área de consulta" **no ofrezca áreas sin ninguna carpeta
habilitada**, así que para el Miembro de §5.3 ese selector también sale vacío y la pantalla vuelve a
cerrarse con otro nombre. Es la misma clase R1 —eje inerte reemplazado por otro eje inerte— que A3.4
ya rechazó para el filtro del listado.

**La app ya decidió este eje una pantalla más allá.** `AppSidebarClient.tsx:133` pasa
`isPreconditionResolved={isAuthed}` para el historial por persona, con el comentario *"The person
history's precondition is the SESSION"*. Las dos rutas de chat quedaron con la precondición vieja.

### A5.4 — Dónde SÍ se conserva la compuerta

`/sources` y `CreateSourceForm` la conservan sin cambios: las fuentes son **contenido**, viven bajo
`/projects/{project_id}/sources` —ruta que A3 dejó explícitamente anidada y con su 403 por
membresía— y ahí un proyecto seleccionado sí decide qué se pide. Este addendum MUST NOT leerse como
un permiso para borrar la cadena `"Seleccioná un proyecto"` de todo el árbol.

### A5.5 — La cobertura existente está un nivel demasiado abajo

`§conversation-turns-load-from-server-on-mount` ya trae el escenario *"el transcript carga sin ningún
proyecto activo"* (`test_chat_panel_loads_the_transcript_with_no_active_project`), pero monta
`ChatPanel` **a mano**. Un test que monta el panel por su cuenta no puede ver una página que nunca lo
monta, así que ese escenario quedaría verde con el defecto entero en pie. Los escenarios de abajo son
de PÁGINA a propósito.

---

## RENAMED Requirements (Addendum 5)

### Requirement: project-selector-populado-desde-claims → selector-de-proyecto-se-pobla-del-conjunto-resuelto-y-no-gatea-el-chat (A5)

(Reason: el slug afirma que el selector se pobla desde los **claims**, y `claims.project_ids` fue
retirado por PR2b de `MeResponse` y de `Claims` junto con `role_grants` (`types/api.ts:289-292`). Es
la misma clase de nombre stale que este ciclo ya corrigió cinco veces en `conversation-endpoints`: un
slug que contradice el cuerpo del requirement que titula. El nombre nuevo dice además la propiedad
que A5 fija —que el selector es una afordancia y no una compuerta—, porque es la que un lector va a
consultar antes de volver a cerrarle la pantalla a alguien.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements (Addendum 5)` bajo el nombre
nuevo. Las citas vivas del slug viejo están en `apps/frontend/components/molecules/ProjectSelector.tsx:8`
—más su docblock `:4` y `:10`, que también nombran `claims.project_ids`—,
`apps/frontend/tests/unit/ProjectSelector.test.tsx:4`, `apps/frontend/app/(app)/chat/page.tsx:35` y
`apps/frontend/app/(app)/sources/page.tsx:65`, verificadas por grep, y MUST actualizarse en el mismo
commit. Las citas en `openspec/changes/archive/**` son registro histórico y MUST NOT tocarse.)

---

## MODIFIED Requirements (Addendum 5)

### Requirement: selector-de-proyecto-se-pobla-del-conjunto-resuelto-y-no-gatea-el-chat

El componente `ProjectSelector` MUST ser puro: recibe `projectIds: string[]`,
`activeProjectId: string | null` y `onSelect: (id: string) => void` por props. MUST NOT leer el store
ni hacer fetch internamente.

**La lista MUST salir del conjunto RESUELTO en el servidor** —`GET /projects`, vía
`lib/api/useProjects`— y MUST NOT salir de `claims.project_ids`, que ya no existe. Es la misma fuente
de la que ya salían los NOMBRES en esa misma página, así que desaparece la posibilidad de que la
lista de ids y la de nombres discrepen.

El `projectStore` MUST persistir el `activeProjectId` entre renders (Zustand).

Cuando se lo renderiza con una lista vacía, `ProjectSelector` MUST mostrar un mensaje informativo
("No hay proyectos asignados" o equivalente i18n).

**Y con la lista vacía, ni el selector ni la página que lo monta MUST deshabilitar el submit de la
pregunta ni ocultar la conversación (A5).** Esta cláusula es la que se invierte, y es la mitad de UI
del CRITICAL: mientras exigiera deshabilitar el submit, arreglar la pantalla contradecía un MUST
vigente. El conjunto vacío es una configuración **legal**
(`general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`,
`conversation-endpoints §el-titular-de-conjunto-vacio-alcanza-su-propio-historial`), no un estado de
error, y la consulta en modo General no necesita ninguna colección. La regla de pantalla completa
está en `§las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`.

**El rediseño del selector de scope hacia "Área de consulta" sigue siendo PR6a y NO entra acá.** Lo
que entra es la fuente de datos —que ya estaba embarcada y sólo faltaba escribirla— y la cláusula de
conjunto vacío, que bloqueaba el arreglo. Sustituir este selector por el de área es un cambio de
producto con su propio delta.
(Previously: el requirement se llamaba `project-selector-populado-desde-claims`; exigía que
`chat/page.tsx` leyera `claims.project_ids` del `authStore`, prohibía explícitamente *"hacer ningún
fetch para obtener la lista de proyectos"* —dos cláusulas que el código contradice desde PR2b, que
retiró el claim— y exigía que con la lista vacía se **deshabilitara el submit de la pregunta**, que
es la fuente normativa de la pantalla cerrada que A5 abre.)

#### Scenario: ProjectSelector renderiza los proyectos del conjunto resuelto

- **GIVEN** `<ProjectSelector projectIds={['proj-1', 'proj-2']} activeProjectId="proj-1" onSelect={vi.fn()} />`
- **WHEN** se renderiza el componente
- **THEN** aparecen exactamente dos opciones: "proj-1" y "proj-2"
- **AND** "proj-1" está marcado como seleccionado (aria-selected o valor del select)
- _Verificación vitest:_ `test_project_selector_renders_the_resolved_project_ids` — **a renombrar**
  desde `test_project_selector_renders_claims_project_ids` (misma propiedad, mismo cuerpo; el nombre
  viejo nombra una fuente retirada)

#### Scenario: ProjectSelector llama onSelect al cambiar la selección

- **GIVEN** `<ProjectSelector projectIds={['p1', 'p2']} activeProjectId="p1" onSelect={spy} />`
- **WHEN** el usuario selecciona "p2"
- **THEN** `spy` es llamado con `"p2"`
- _Verificación vitest:_ `test_project_selector_calls_on_select_with_new_id` — test EXISTENTE, sin
  cambios

#### Scenario: ProjectSelector con lista vacía informa, y NO deshabilita nada (A5)

- **GIVEN** `<ProjectSelector projectIds={[]} activeProjectId={null} onSelect={vi.fn()} />`
- **WHEN** se renderiza
- **THEN** el componente muestra el mensaje de "sin proyectos"
- **AND** no deshabilita ni oculta ningún control ajeno a él mismo
- _Verificación vitest:_ `test_project_selector_empty_informs_without_disabling_submit` — **a
  reapuntar** desde `test_project_selector_empty_disables_submit`, cuya aserción es exactamente la
  que se invierte

#### Scenario: la página no lee ningún claim de proyectos (A5)

Control negativo de la fuente. Sin él, leer `claims.project_ids` —que hoy es `undefined`— y caer a
`[]` produce una pantalla que se ve idéntica a la correcta cuando el catálogo real también está
vacío, que es justo el caso que este addendum arregla.

- **GIVEN** las dos rutas de chat con un `authStore` cuyos claims no tienen `project_ids` y un
  `GET /projects` que devuelve dos proyectos
- **WHEN** la página renderiza
- **THEN** el selector ofrece los **dos** proyectos del servidor
- _Verificación vitest:_ `test_chat_pages_populate_the_selector_from_the_projects_endpoint` — **a
  crear**

---

## ADDED Requirements (Addendum 5)

### Requirement: las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada

**`app/(app)/chat/page.tsx` y `app/(app)/chat/[conversationId]/page.tsx` MUST montar `ChatPanel` —con
su transcript y su composer— exista o no un `activeProjectId`.** Ninguna de las dos MUST renderizar
*"Seleccioná un proyecto para comenzar."* ni ningún mensaje equivalente en su lugar.

**La precondición de las rutas de chat es la SESIÓN**, el mismo eje que el sidebar ya aplica al
historial por persona (`AppSidebarClient.tsx:133`, `isPreconditionResolved={isAuthed}`). Hoy las dos
mitades de la misma pantalla discrepan: el sidebar lista la conversación y la página se niega a
abrirla.

**La compuerta se retira SIN reemplazo, y ninguna otra precondición de colección o de área MUST
ocupar su lugar.** Gatear por área reproduce el defecto para el mismo sujeto —`general-query-scope`
exige que el selector "Área de consulta" no ofrezca áreas sin ninguna carpeta habilitada, así que
para el Miembro de §5.3 sale vacío también—, y sería reemplazar un eje inerte por otro con nombre
nuevo, la clase R1 que A3.4 ya rechazó.

**Lo que `ChatPanel` conserve de `projectId` MUST NOT expresarse como precondición de montaje.** Ese
valor es identidad **de cliente** del contexto que emitió una consulta
(`§new-chat-url-is-canonicalized-after-first-answer`) y no decide nada de la request: el body de
`/query` no lo transporta (`§use-query-knowledge-mutation-solo-en-lib-api`), la carga de turnos se
direcciona por `['conversation', conversationId]` y la invalidación es el prefijo completo
`["conversations"]`. Un valor que no decide nada MUST NOT decidir si la pantalla existe.

**Alcance, explícito para que el arreglo no se desborde:** este requirement gobierna **sólo** las dos
rutas de chat. `/sources` y `CreateSourceForm` MUST conservar su propio prompt de proyecto sin
cambios — las fuentes son contenido bajo `/projects/{project_id}/sources`, ruta que sigue anidada y
sigue exigiendo membresía, así que ahí el proyecto seleccionado sí decide qué se pide.

#### Scenario: `/chat` sin ningún proyecto ofrece el composer

- **GIVEN** un usuario autenticado cuyo `GET /projects` devuelve `[]`
- **WHEN** navega a `/chat`
- **THEN** el composer de pregunta está en el DOM y habilitado
- _Verificación vitest:_ `test_chat_page_renders_the_composer_with_an_empty_project_catalogue`

#### Scenario: `/chat/{id}` sin ningún proyecto muestra el transcript (A5)

Es el CRITICAL tal como lo vive el usuario: `POST /query` le persistió la conversación, el sidebar se
la lista, y hoy al abrirla ve un cartel en vez de sus turnos.

- **GIVEN** el mismo usuario y una conversación propia con dos turnos
- **WHEN** navega a `/chat/{conversation_id}`
- **THEN** los dos turnos se muestran
- **AND** el composer está en el DOM y habilitado
- _Verificación vitest:_ `test_chat_detail_page_renders_the_transcript_with_an_empty_project_catalogue`

#### Scenario: el mensaje de "seleccioná un proyecto" no queda en ninguna de las dos rutas

Control negativo. Sin él, montar el panel **y además** dejar el cartel en otro lugar de la página
pasa los dos escenarios de arriba, y el usuario sigue viendo una instrucción que no puede cumplir.

- **GIVEN** las dos rutas de chat con `GET /projects` devolviendo `[]`
- **WHEN** cada una renderiza
- **THEN** el texto "Seleccioná un proyecto" no aparece en ninguna de las dos
- _Verificación vitest:_ `test_neither_chat_route_asks_the_user_to_select_a_project`

#### Scenario: control positivo del alcance — `/sources` sigue pidiendo un proyecto

Sin él, el arreglo más barato es borrar la cadena de todo el árbol, y `/sources` quedaría
renderizando una tabla vacía sin explicar por qué.

- **GIVEN** un usuario sin proyecto activo
- **WHEN** navega a `/sources`
- **THEN** sigue apareciendo el prompt propio de `SourcesPanel`
- _Verificación vitest:_ `test_sources_page_empty_project_variant_renders_sourcespanels_own_prompt` —
  test EXISTENTE, sin cambios

#### Scenario: control positivo — con proyecto seleccionado las dos rutas siguen montando el panel

Sin él, invertir la condición —montar sólo cuando NO hay proyecto— pasa los tres primeros escenarios.

- **GIVEN** un usuario con dos proyectos y uno activo
- **WHEN** navega a `/chat` y a `/chat/{id}`
- **THEN** las dos rutas montan `ChatPanel` con su transcript y su composer
- _Verificación vitest:_ `test_chat_page_renders_chat_panel_directly_without_documents_sidebar` —
  test EXISTENTE, sin cambios (ya corre con un proyecto activo)
