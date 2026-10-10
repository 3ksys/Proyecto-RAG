# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Fuente: `proposal.md` (§Las tres preguntas del repo,
§Scope "Frontend"), `design.md` D1, D8 y D9. Decisiones: Engram #3137 (corte → el servidor termina y
persiste; falla del LLM descarta el parcial) y #3141 (interruptor del lado del servidor con flag de
build de respaldo; sin pulgares en turnos fallidos).

**Qué cambia para el usuario.** La respuesta aparece mientras se genera; el texto final reemplaza al
streameado; el voto sobrevive a la recarga. Lo que pierde (declarado en la propuesta): si el stream
se corta ve texto parcial seguido de un aviso, en vez de sólo un toast.

**No se modifican, y por qué:** `new-chat-url-is-canonicalized-after-first-answer` ya cuelga la
canonicalización del `onSuccess` de `useQueryKnowledge`, que con streaming corre sólo al recibir
`final`; la condición nueva (que `meta` NO canonicaliza) entra como ADDED. Sus guardas de "Abandono
del contexto emisor" se conservan tal cual. `turn-conflict-shows-generic-toast-and-refetches`,
`api-error-rfc7807-dispara-toast` y `la-respuesta-del-primer-turno-no-escribe-la-seleccion-de-otra-pantalla`
siguen valiendo porque un evento `error` se convierte en el mismo `ApiError`
(`§un-evento-error-se-maneja-igual-que-el-error-http-equivalente`).

## MODIFIED Requirements

### Requirement: use-query-knowledge-mutation-solo-en-lib-api

El hook `useQueryKnowledge` MUST vivir exclusivamente en `lib/api/useQueryKnowledge.ts`. MUST usar
`useMutation` de TanStack Query. Su `mutationFn` MUST hacer un `POST` a `/query/stream` y resolver
con el `QueryResponse` del evento `final`; MUST hacer un `POST` a `/query` en su lugar cuando el
streaming está apagado (`§el-cliente-consume-el-stream-con-timeout-de-inactividad-y-cae-a-json`). El
**body** es el mismo en los dos endpoints. Para una **consulta nueva**
(`conversation_id: null`) el **body** MUST ser exactamente
`{ scope_kind: "general", question, top_k: 10, conversation_id }` o
`{ scope_kind: "selection", entries, question, top_k: 10, conversation_id }`
(`query-scope-selection §la-seleccion-viaja-como-pares-area-sensibilidad-y-nunca-como-colecciones`).
Con una selección vacía en el cliente el hook MUST NOT emitir la request (el envío está
deshabilitado, `§selector-area-de-consulta-multiseleccion`).
Para una **repregunta** (`conversation_id` no nulo) el body MUST ser exactamente `{ question, top_k:
10, conversation_id }`, **sin** ningún campo de alcance: el servidor usa el alcance persistido e
ignora el del cliente (`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`),
y un campo que parece decidir algo y no decide nada es peor que uno ausente. MUST NO hardcodear la
URL base — la capa `lib/api` prepende `NEXT_PUBLIC_API_URL`. El `top_k` por defecto MUST ser 10
(consistente con el backend schema). MUST exponer `{ mutate, isPending, data, error, streaming,
abort }`, donde `streaming` es `{ text, sources } | null` (lo recibido del stream en vuelo) y `abort()`
cancela la mutación en vuelo.

**El body MUST NOT transportar `collection_id`.** El eje de `/query` es el scope autorizado, no una
colección escalar (`api-endpoints` → `post-query`).

**El scope de una consulta nueva MUST declararse, no quedar implícito.** Lo eligen el selector "Área
de consulta" o la URL de una tarjeta de inicio. Cuando el llamador no declara ninguno, el hook MUST
enviar `scope_kind: "general"` **explícitamente**. Un `scope_kind` ausente resuelve a General del
lado del servidor, así que omitirlo daría el mismo resultado observable —y ésa es justamente la
razón para no omitirlo: un General accidental y uno elegido MUST ser distinguibles en la request
misma. MUST NOT enviarse entradas junto a `scope_kind: "general"`.

**`collection_id` sobrevive como entrada de la MUTACIÓN, y sólo eso.** `QueryInput` MUST conservar
`collection_id: string` como valor **de cliente**: identifica la colección emisora de una respuesta
tardía para `new-chat-url-is-canonicalized-after-first-answer`. MUST NOT viajar en el body y MUST NOT
decidir nada sobre autorización ni retrieval. La entrada de la mutación y el body de la request son
**dos contratos distintos**; tratarlos como uno es lo que reintroduce el campo en el payload.

Ningún componente (`atoms/`, `molecules/`, `organisms/`, `app/`) MUST importar
`lib/api/client.ts` ni el lector de stream directamente. Si un test de componente tiene que mockear
la red para que el componente funcione, ese componente violó la frontera — el apply MUST corregirlo.
(Previously, `streaming-e-hilo-de-conversacion`: la `mutationFn` hacía siempre `POST /query` y
resolvía con el JSON; el hook exponía `{ mutate, isPending, data, error }`.)
(Previously: el body era siempre `{ scope_kind, question, top_k: 10, conversation_id }`, más
`area_id` si y solo si `scope_kind === "area"`, y una repregunta MUST viajar con el scope persistido
de la fila. Antes de eso: *"Mientras no exista el selector 'Área de consulta' (PR6a), el hook MUST
enviar `scope_kind: "general"` explícitamente"*, y el body era exactamente las cuatro claves, sin
`area_id`.)

#### Scenario: useQueryKnowledge envía POST /query/stream con el body correcto

- **GIVEN** un mock de la red que captura la request y responde un stream completo
- **AND** el hook montado con `renderHook(() => useQueryKnowledge())`
- **WHEN** `result.current.mutate({ collection_id: 'p1', question: '¿qué es un acorde?', conversation_id: null })`
- **THEN** la request es un `POST` a `/query/stream` con body
  `{ scope_kind: 'general', question: '¿qué es un acorde?', top_k: 10, conversation_id: null }`
- **AND** `data` termina siendo el `QueryResponse` del evento `final`
- _Verificación vitest:_ `test_use_query_knowledge_posts_to_query_with_correct_body` — test EXISTENTE, **cuerpo modificado** (endpoint de stream; el nombre se conserva)

#### Scenario: con el streaming apagado el mismo body va a /query

- **GIVEN** el flag de build `NEXT_PUBLIC_QUERY_STREAMING=false`
- **WHEN** se emite la misma mutación
- **THEN** la request es un `POST` a `/query` con el mismo body y `data` es el JSON de la respuesta
- _Verificación vitest:_ `test_use_query_knowledge_posts_to_json_query_when_streaming_is_off` — **a crear**

#### Scenario: el body declara General explícitamente

- **GIVEN** el hook montado y una mutación de consulta nueva emitida sin ninguna elección de scope del usuario
- **WHEN** la request se resuelve
- **THEN** el body parseado tiene `scope_kind === "general"` — presente, no ausente — y no lleva entradas
- _Verificación vitest:_ `test_query_body_declares_general_scope_explicitly`

#### Scenario: una selección viaja como entradas por área y carpeta

- **GIVEN** una mutación de consulta nueva emitida con `[a-1:toda, a-2:{R,C}]`
- **WHEN** la request se resuelve
- **THEN** el body lleva `scope_kind: "selection"` y
  `entries: [{area_id: "a-1", sensitivities: null}, {area_id: "a-2", sensitivities: ["restringido", "confidencial"]}]`,
  en ese orden, y ningún id de colección
- _Verificación vitest:_ `test_query_body_sends_the_selection_as_area_entries`

#### Scenario: una repregunta no envía ningún alcance

- **GIVEN** una mutación emitida con `conversation_id: "c-1"` y una selección presente en la entrada
  de la mutación
- **WHEN** la request se resuelve
- **THEN** las claves del body son exactamente `["conversation_id", "question", "top_k"]`
- _Verificación vitest:_ `test_follow_up_body_carries_no_scope`

#### Scenario: el body no lleva ningún id de colección escalar

Par deliberado con el anterior: el primero afirma el valor que SÍ se manda, éste la clave que NO. Sin
él, un `collection_id` dejado al lado de `scope_kind` pasaría igual.

- **GIVEN** el hook montado y una mutación de consulta nueva emitida con `collection_id: 'p1'` y scope General
- **WHEN** la request se resuelve
- **THEN** las claves del body son exactamente
  `["conversation_id", "question", "scope_kind", "top_k"]` — sin `collection_id`
- _Verificación vitest:_ `test_query_body_does_not_carry_a_scalar_collection_id`

#### Scenario: useQueryKnowledge retorna isPending=true durante la request

- **GIVEN** el hook montado y un stream que entregó `meta` y un `delta` pero no su terminal
- **WHEN** `result.current.mutate({ collection_id: 'p1', question: 'q', conversation_id: null })`
- **THEN** `result.current.isPending === true` y `result.current.streaming.text` es el texto del `delta`
- _Verificación vitest:_ `test_use_query_knowledge_is_pending_during_request` — test EXISTENTE, **cuerpo modificado**

#### Scenario: ningún componente importa client.ts directamente

- **GIVEN** el grafo de imports del proyecto (verificado con `tsc --noEmit` + análisis estático)
- **WHEN** se busca importaciones de `lib/api/client` y del lector de stream en `components/` y `app/`
- **THEN** no se encuentra ninguna: sólo módulos de `lib/api/` los importan
- _Verificación vitest:_ `test_no_component_imports_api_client_directly` — test EXISTENTE, **cuerpo modificado** (cubre también el lector de stream)

### Requirement: spinner-durante-loading

Durante la ejecución de la mutation (`isPending === true`) y **mientras todavía no llegó texto del
stream**, la UI MUST mostrar un componente `Spinner` accesible. El `Spinner` MUST tener
`role="status"` y un texto accesible (`aria-label` o `aria-live` region) que indique que se está
procesando la consulta. Cuando llega el primer texto, la burbuja de "Procesando" MUST reemplazar el
`Spinner` por el texto parcial (`§el-texto-streameado-se-muestra-y-el-final-lo-reemplaza`). El botón
de submit MUST estar deshabilitado mientras `isPending === true` —hasta el evento terminal, no hasta
el primer texto— para evitar envíos duplicados. El `Spinner` MUST desaparecer del DOM cuando
`isPending === false`.

El `Spinner` es un átomo puro: recibe props opcionales (`label?: string`) y no tiene
lógica interna más allá de la presentación.

Además, la burbuja de "Procesando" que `ChatPanel` renderiza en el historial mientras espera
respuesta MUST usar el átomo `Spinner` existente — los tres puntos animados (`animate-bounce`)
MUST NOT shipearse. En TODO momento MUST existir como
máximo un único elemento `role="status"` en el DOM durante `isPending === true` — no dos: el
`Spinner` vive en el bloque de "Procesando" del transcript y no en el botón de envío de
`ChatComposer`, para no duplicar el rol y romper cualquier consulta que
espere un único `role="status"` (`getByRole` lanza excepción con más de una coincidencia). El texto
parcial MUST NOT ser una región `aria-live`: anunciar cada fragmento haría inutilizable un lector de
pantalla; la respuesta completa se anuncia una vez, al llegar `final`.
(Previously, `streaming-e-hilo-de-conversacion`: el `Spinner` se mostraba durante todo
`isPending`, porque la respuesta llegaba entera.)
(Previamente: el bloque "Procesando" de `ChatPanel` renderizaba tres `<span>` con
`animate-bounce`, sin relación con el átomo `Spinner`, que solo se usaba dentro del botón de
envío de `ChatComposer` — dos indicadores de carga distintos y sin invariante de unicidad entre
ellos.)

#### Scenario: Spinner aparece al enviar la pregunta

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado en estado `isPending=true` y `streaming=null`
- **WHEN** se renderiza el componente
- **THEN** existe un elemento con `role="status"` en el DOM
- **AND** el botón de submit está deshabilitado (`disabled` attribute)
- _Verificación vitest:_ `test_spinner_visible_when_is_pending_true` — test EXISTENTE, **cuerpo modificado** (`streaming=null`)

#### Scenario: con texto parcial el Spinner cede su lugar y el envío sigue deshabilitado

- **GIVEN** `ChatPanel` con `isPending=true` y `streaming.text = "Un acorde es"`
- **WHEN** se renderiza
- **THEN** la burbuja muestra `"Un acorde es"`, no hay ningún `role="status"` de carga en ella, el texto no está dentro de una región `aria-live`, y el botón de submit sigue deshabilitado
- _Verificación vitest:_ `test_partial_text_replaces_the_spinner_and_submit_stays_disabled` — **a crear**

#### Scenario: Spinner desaparece cuando llega la respuesta

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado pasando a `isPending=false` y `data` definido
- **WHEN** se renderiza el componente
- **THEN** no existe ningún elemento con `role="status"` en el DOM
- **AND** el botón de submit está habilitado
- _Verificación vitest:_ `test_spinner_hidden_when_response_received`

#### Scenario: la burbuja de Procesando usa el átomo Spinner, no puntos animados

- **GIVEN** `ChatPanel` con `isPending=true`, `streaming=null` y una `pendingQuestion`
- **WHEN** se renderiza el bloque de "Procesando"
- **THEN** ese bloque contiene el átomo `Spinner` (role="status")
- **AND** no existe ningún elemento con la clase `animate-bounce` en ese bloque
- _Verificación vitest:_ `test_processing_bubble_renders_spinner_atom_not_animated_dots`

#### Scenario: nunca hay más de un role="status" simultáneo mientras isPending

- **GIVEN** `ChatPanel` con `isPending=true` (con o sin `pendingQuestion`, con o sin texto parcial)
- **WHEN** se cuentan los elementos `role="status"` en el DOM
- **THEN** hay como máximo uno — `ChatComposer` no monta su propio `Spinner` en el botón de envío
- _Verificación vitest:_ `test_at_most_one_role_status_element_while_pending` — test EXISTENTE, **cuerpo modificado** (parametriza el texto parcial)

### Requirement: types-api-includes-conversation-and-query-identity-fields (agregado por `figma-conversation-domain`)

`types/api.ts` MUST definir (a mano, sin generación desde OpenAPI, per AD-B6-5) las interfaces
`Conversation` (`id`, `title`, `updated_at`, `message_count`, `project_id: string | null`,
`scope_kind: "general" | "selection"`, `scope_entries: {area_id: string; area_name: string;
sensitivities: string[] | null}[]` en el orden persistido, y `access_state: "ok" | "partial" |
"blocked"`), `ConversationDetail` (`id`, `title`, `updated_at`, `turns: ConversationTurn[]`,
`access_state` y `scope: {kind: "general" | "selection"; entries: {area_id; area_name;
sensitivities: string[] | null; available: boolean}[]}`), y `ConversationTurn` como unión
discriminada por `hidden`: el turno visible (`hidden: false`, `id`, `turn_index`, `question`,
`answer: string | null`, `confidence: number | null`, `retrieval_agreement: number | null`,
`sources: QuerySource[]`, `usage`, `created_at` y `feedback: {value: "up" | "down"; comment: string
| null} | null`) y el **turno oculto** (`hidden: true`, `id`, `turn_index`, `created_at`, y
`question`, `answer`, `sources`, `usage`, `confidence`, `retrieval_agreement` y `feedback` tipados
`null`) (`conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`,
`conversation-endpoints §el-turno-visible-expone-su-feedback`).
Un literal de turno oculto con contenido o con voto MUST NOT compilar.
`QueryRequest` MUST ganar `conversation_id: string | null`; `QueryResponse` MUST ganar
`conversation_id: string` y `message_id: string`. MUST NOT omitir `confidence` ni
`retrieval_agreement` de `ConversationTurn` (el turno persistido emite ambos).

**`project_id` MUST ser `string | null`, no `string | undefined` ni opcional.** El backend lo emite
siempre, con `null` para una conversación no agrupada
(`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
Tipar el campo como opcional haría indistinguibles "no agrupada" de "el servidor no lo mandó", y esa
es exactamente la distinción sobre la que UC-P3 decide si ofrece la acción de quitar.

**`feedback` MUST ser requerido y nullable, por la misma razón**: opcional, "sin voto" y "el servidor
no lo mandó" serían indistinguibles, y el estado inicial de los pulgares se decide sobre esa
distinción.

**`scope_entries` MUST ser un arreglo requerido —vacío en modo General—, y `scope_kind` y
`access_state` MUST ser uniones cerradas, no `string`.** El backend emite el eje siempre
(`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
Declararlo opcional volvería indistinguible "esta conversación es General" de "el servidor no mandó
el campo", y la etiqueta de la fila se decide precisamente sobre esa distinción. Y tipar
`scope_kind` como `string` dejaría pasar cualquier literal: la unión cerrada es lo que hace que el
`switch` de la etiqueta sea exhaustivo en compilación.
(Previously, `streaming-e-hilo-de-conversacion`: `ConversationTurn` no tenía `feedback`.)
(Previously: `Conversation` llevaba `scope_kind: "area" | "general"`, `area_id: string | null` y
`area_name: string | null` —un único área—; no existían `access_state`, `scope` en el detalle ni la
forma de turno oculto. Antes de eso, `Conversation` se declaraba con cinco campos —`id`,
`title`, `updated_at`, `message_count`, `project_id`—, y antes con cuatro, sin `project_id`.)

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

#### Scenario: `Conversation` exige el eje de alcance y cierra `scope_kind`

- GIVEN literales de `Conversation` en `types/api.test-types.ts`: uno **sin** `scope_entries`, uno
  con `scope_kind: "area"`, uno con una entrada sin `area_name` y uno con `access_state: "hidden"`
- WHEN `tsc --noEmit` corre
- THEN los cuatro `@ts-expect-error` **se cumplen**
- AND un literal General con `scope_entries: []` y otro `selection` con
  `[{area_id: "a-1", area_name: "Tecnología", sensitivities: null}]` compilan sin error
- _Verificación:_ `tsc --noEmit` sobre `types/api.test-types.ts` (`@ts-expect-error Conversation must
  carry the scope axis`)

#### Scenario: un turno oculto no expone su contenido al tipo

- GIVEN un literal `ConversationTurn` con `hidden: true` y `answer: "texto"`, y otro con `hidden: true` y `feedback: {value: "up", comment: null}`
- WHEN `tsc --noEmit` corre
- THEN los dos `@ts-expect-error hidden turn carries no content` se cumplen, y un literal con `hidden: true`
  y los campos de contenido y `feedback` en `null` compila
- AND después de discriminar por `hidden === false`, `answer` se tipa `string | null`
- _Verificación:_ `tsc --noEmit` sobre `types/api.test-types.ts`

#### Scenario: un turno visible exige feedback y admite null

- GIVEN un literal de turno visible **sin** `feedback` y otro con `feedback: {value: "meh", comment: null}`
- WHEN `tsc --noEmit` corre
- THEN los dos `@ts-expect-error` se cumplen, y literales con `feedback: null` y con `{value: "down", comment: "x"}` compilan
- _Verificación:_ `tsc --noEmit` sobre `types/api.test-types.ts` (`@ts-expect-error visible turn must carry feedback`)

#### Scenario: el fixture del contrato transporta el agrupador y el voto

La mitad de runtime, no redundante con las anteriores: `tsc` se borra en compilación, así que sólo
un `in` ejecutado prueba que el **fixture** espeja la forma vigente.

- GIVEN los fixtures de `Conversation` y de un turno visible de `types/api.test-types.ts`
- WHEN se inspeccionan en runtime
- THEN `"project_id" in conversation === true` y `"feedback" in visibleTurn === true`
- _Verificación vitest:_ `types/api.test.ts`, casos
  `Conversation carries the personal project grouping id` (EXISTENTE) y
  `a visible turn carries its feedback` (**a crear**)

### Requirement: e2e-mock-backend-stubs-conversation-routes (agregado por `figma-conversation-domain`)

`tests/e2e/fixtures/mock-backend.ts` MUST interceptar `GET **/conversations` (con y sin query
string), `GET **/conversations/*`, `PATCH **/conversations/*` y
`PUT **/conversations/*/messages/*/feedback` (además de las rutas ya stubeadas `**/query`,
`**/query/stream` y `**/collections/*/sources`), devolviendo respuestas fijas consistentes con el
contrato de `conversation-endpoints` y de `answer-feedback`, para que los E2E de `/chat` no dependan
de un backend real para el historial, el renombrado o el voto.

`**/query/stream` MUST responder `text/event-stream` con el cuerpo SSE **completo** —`meta`,
`sources`, al menos un `delta` y un `final` cuyo `data` es exactamente el `QueryResponse` que el stub
de `**/query` devuelve para el mismo caso—. El stub entrega el cuerpo entero de una vez, así que los
E2E **no** prueban el render incremental (límite declarado; lo cubre vitest). El detalle de una
conversación MUST traer `feedback` en cada turno visible y MUST reflejar el último voto que el stub
de feedback recibió, para que el E2E de "el voto sobrevive a la recarga" pueda pasar.

Ningún stub de conversación MUST llevar un segmento de proyecto en su patrón. Si el mock deja de
interceptar alguna, los E2E de `/chat` pasan a pegarle a un backend inexistente y el
sidebar —o el renombrado, o el voto— falla en E2E por una razón distinta a la del producto.

**El patrón `**/conversations/*` MUST NOT solaparse con `**/conversations` ni con la ruta de
feedback.** Un glob demasiado ancho hace que el stub del detalle atienda el listado o el voto y
devuelva la forma equivocada, y el E2E falla con un error de render en vez de con un error de ruteo.
(Previously, `streaming-e-hilo-de-conversacion`: no se stubeaban `**/query/stream` ni la ruta de
feedback, y el detalle no traía `feedback`.)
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

#### Scenario: el mock sirve el stream completo con el mismo final que el JSON

- GIVEN el mock y el fixture de respuesta del analyst
- WHEN el navegador hace `POST /query/stream`
- THEN recibe `text/event-stream` con `meta, sources, delta, final` y el `final` es igual al JSON del stub de `/query`
- _Verificación playwright:_ `mock-backend.ts`, verificado por `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`

#### Scenario: el voto sobrevive a la recarga en E2E

- GIVEN `/chat/{id}` con un turno respondido
- WHEN el usuario vota `down`, recarga la página
- THEN el pulgar `down` sigue marcado
- _Verificación playwright:_ `feedback_vote_survives_a_reload` — **a crear**

## REMOVED Requirements

### Requirement: answer-feedback-persists-in-memory-only-declared-deviation (agregado por `figma-conversation-domain`)

(Reason: era una desviación **declarada** (D6) a la espera de un cambio de backend con columna y
endpoint; ese cambio es éste. Su MUST —el voto vive sólo en estado de componente y se pierde al
recargar— es exactamente lo que el usuario pidió revertir (proposal §Intent 3). Su escenario
`test_reload_preserves_answer_but_loses_feedback_vote_declared_deviation` afirma la pérdida como
conducta correcta y quedaría rojo contra la implementación nueva.)
(Migration: el voto se persiste con `PUT /conversations/{id}/messages/{mid}/feedback`
(`answer-feedback`) y se relee con el turno (`conversation-endpoints §el-turno-visible-expone-su-feedback`).
El test citado MUST borrarse en el mismo commit y lo reemplazan
`test_reload_restores_the_persisted_vote_from_the_turn` (vitest) y `feedback_vote_survives_a_reload`
(playwright). La prohibición de `localStorage` que el requirement repetía sigue vigente por
`§use-answer-feedback-persiste-el-voto-desde-lib-api`.)

## ADDED Requirements

### Requirement: post-query-en-este-spec-designa-la-request-de-consulta

En los requirements y escenarios vigentes de esta capacidad que nombran `POST /query` o `/query`
como la request que el chat emite para preguntar (selección, repregunta, abandono del contexto
emisor, conflicto 409, ausencia de request), ese nombre MUST leerse como **la request de consulta
del cliente**: `POST /query/stream` cuando el streaming está activo y `POST /query` cuando no. Los
dos llevan el mismo body y terminan en el mismo `QueryResponse`, así que cada aserción sobre el body,
sobre la emisión o sobre la ausencia de la request aplica a cualquiera de los dos. Un test que
intercepta la request de consulta MUST interceptar los dos endpoints, para no volverse vacuo cuando
el cliente usa el otro.

#### Scenario: un test de "no se emite la request" ve los dos endpoints

- **GIVEN** un `ChatPanel` con el composer deshabilitado por una conversación bloqueada
- **WHEN** el usuario intenta enviar
- **THEN** no hay ninguna request ni a `/query` ni a `/query/stream`
- _Verificación vitest:_ `test_no_query_request_reaches_either_endpoint_when_submit_is_blocked` — **a crear**

### Requirement: el-cliente-consume-el-stream-con-timeout-de-inactividad-y-cae-a-json

El lector de stream de `lib/api` MUST: enviar la request con el mismo bearer y el mismo manejo de
401 que `apiClient`; leer el cuerpo incrementalmente decodificando UTF-8 en modo streaming (un
carácter multibyte partido entre dos lecturas MUST reconstruirse); separar eventos por línea en
blanco; ignorar comentarios (`: ping`); y entregar `meta`, `sources`, `delta`, `final` y `error` en
orden. MUST NOT aplicar un límite de tiempo total: MUST aplicar un **timeout de inactividad** de
`3 × meta.heartbeat_interval_s`, reiniciado por **cualquier** byte recibido (incluidos los pings).
MUST aceptar un `AbortSignal`; abortado, MUST dejar de entregar eventos de inmediato.

**Caída a JSON.** Si `POST /query/stream` responde 503 con `type` terminado en `streaming-disabled`,
el hook MUST reemitir la misma consulta por `POST /query` y MUST recordar la caída por el resto de
la sesión de la pestaña (las consultas siguientes van directo a `/query`). Con
`NEXT_PUBLIC_QUERY_STREAMING=false` el cliente MUST usar `/query` sin intentar el stream (respaldo
para fallas que el servidor no ve, como un proxy que bufferea).

#### Scenario: un carácter multibyte partido entre lecturas se reconstruye

- **GIVEN** un `ReadableStream` falso que parte `"acción 🎵"` en bytes arbitrarios entre lecturas
- **WHEN** el lector consume el stream
- **THEN** el `delta` entregado es exactamente `"acción 🎵"`
- _Verificación vitest:_ `test_stream_reader_reassembles_utf8_split_across_chunks` — **a crear**

#### Scenario: los pings mantienen viva la lectura y el silencio la corta

- **GIVEN** fake timers, `heartbeat_interval_s = 15` y un stream que envía `meta`, pings cada 15 s durante 120 s y luego calla
- **WHEN** corre el lector
- **THEN** no hay timeout mientras llegan pings, y 45 s después del último byte la lectura falla con un error de inactividad identificable
- _Verificación vitest:_ `test_stream_reader_idle_timeout_resets_on_any_byte_including_pings` — **a crear**

#### Scenario: un 503 streaming-disabled cae a /query y se recuerda

- **GIVEN** `/query/stream` responde 503 `…/streaming-disabled` y `/query` responde 200
- **WHEN** el usuario hace dos preguntas seguidas
- **THEN** la primera emite `/query/stream` y luego `/query` con el mismo body y se resuelve; la segunda va directo a `/query`
- _Verificación vitest:_ `test_streaming_disabled_falls_back_to_json_and_is_remembered_for_the_session` — **a crear**

#### Scenario: abortar deja de entregar eventos

- **GIVEN** un stream en vuelo que entregó un `delta`
- **WHEN** se aborta la señal y luego el stream falso entrega otro `delta` y un `final`
- **THEN** ninguno de los dos llega al consumidor
- _Verificación vitest:_ `test_aborted_stream_delivers_no_late_events` — **a crear**

### Requirement: el-texto-streameado-se-muestra-y-el-final-lo-reemplaza

Mientras la consulta está en vuelo, `ChatPanel` MUST mostrar en la burbuja de respuesta el texto
acumulado de los `delta`, con el mismo renderer de respuesta (markdown y citas). Un marcador de cita
**incompleto** al final del texto (desde el último `[` sin su `]`) MUST retenerse y no mostrarse
hasta completarse; si lo retenido supera 300 caracteres MUST liberarse como texto. Un markdown
parcial MAY verse transitoriamente mal formado. Al llegar `final`, el turno MUST renderizarse con el
`answer` y las `sources` de `final`, reemplazando el texto streameado aunque difiera. Al llegar
`error`, el texto parcial MUST descartarse y aplicar el manejo de error vigente.

#### Scenario: un marcador de cita a medio llegar no se muestra

- **GIVEN** deltas `"Sí, se configura en el panel [sour"` y luego `"ce: guia.pdf]."`
- **WHEN** se renderiza después del primer delta y después del segundo
- **THEN** tras el primero el DOM muestra `"Sí, se configura en el panel"` sin `[sour`; tras el segundo muestra la cita resuelta como chip, sin texto crudo
- _Verificación vitest:_ `test_a_partial_citation_marker_is_held_back_until_complete` — **a crear**

#### Scenario: un corchete suelto largo se libera como texto

- **GIVEN** un delta con `"[" + 301 caracteres sin "]"`
- **WHEN** se renderiza
- **THEN** el texto completo es visible
- _Verificación vitest:_ `test_an_unclosed_bracket_longer_than_the_limit_is_released` — **a crear**

#### Scenario: final reemplaza al texto streameado

- **GIVEN** deltas que suman `"borrador"` y un `final` con `answer: "respuesta final [source: a.pdf]"`
- **WHEN** llega `final`
- **THEN** el turno muestra `"respuesta final"` con su cita y no queda `"borrador"` en el DOM
- _Verificación vitest:_ `test_final_event_replaces_the_streamed_text` — **a crear**

#### Scenario: un error descarta el parcial

- **GIVEN** deltas mostrados y luego un `error` 503
- **WHEN** se procesa el `error`
- **THEN** el texto parcial desaparece y aparece el toast del `detail`
- _Verificación vitest:_ `test_error_event_discards_the_partial_text` — **a crear**

### Requirement: la-canonicalizacion-ocurre-solo-con-el-evento-final

La adopción de `conversation_id` y la canonicalización `?new=1` → `/chat/{id}`
(`§new-chat-url-is-canonicalized-after-first-answer`) MUST ocurrir sólo al resolver la mutación con
`final`. Mientras el stream está **vivo**, `meta.conversation_id` MUST NOT adoptarse, anunciarse ni
usarse para navegar: `router.replace` cruza dos archivos de página, desmonta el panel y mataría el
stream en vuelo. Única excepción, cuando el stream ya terminó: el corte de una primera pregunta
después de `meta` (`§un-corte-del-stream-avisa-y-recarga-sin-navegar`).

#### Scenario: meta no canonicaliza y final sí

- **GIVEN** `/chat?new=1` y un stream que entregó `meta` con `conversation_id: "c-9"` y dos `delta`
- **WHEN** se inspecciona el router antes del terminal, y luego llega `final` con `conversation_id: "c-9"`
- **THEN** antes del terminal `router.replace` no fue llamado y `onConversationAdopted` no fue invocada; después de `final` la página canonicaliza a `/chat/c-9` exactamente una vez
- _Verificación vitest (mutación obligatoria):_ `test_canonicalization_happens_only_on_the_final_event` — **a crear**

### Requirement: nueva-consulta-y-desmontaje-abortan-el-stream-en-vuelo

Toda activación de reinicio por intención de navegación
(`§la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion`) —`+ Nueva consulta`,
las barras de nueva consulta en proyecto, una tarjeta de inicio, y el sidebar hacia la misma
conversación en vuelo— MUST abortar el stream en vuelo y reiniciar la mutación, **aunque la URL de
destino sea la actual**. El desmontaje del panel MUST abortar también. Un evento que llegue después
de abortar MUST NOT renderizarse, MUST NOT hacer `setState` ni mostrar un toast. Abortar MUST NOT
producir un toast de error. El servidor sigue y persiste el turno; la invalidación de
`["conversations"]` hace que aparezca en el sidebar.

#### Scenario: Nueva consulta a mitad del stream no deja tokens viejos en el chat vacío

- **GIVEN** `/chat?new=1` con un stream que ya mostró `"Primera parte"`
- **WHEN** el usuario activa `+ Nueva consulta` (misma URL) y después el stream falso entrega `"segunda parte"` y un `final`
- **THEN** el chat queda vacío: no aparece `"Primera parte"` ni `"segunda parte"` ni el turno del `final`, la URL no cambia y no hay toast
- _Verificación vitest (mutación obligatoria):_ `test_new_query_mid_stream_aborts_and_renders_no_old_tokens` — **a crear**

#### Scenario: desmontar el panel aborta y descarta eventos tardíos

- **GIVEN** un stream en vuelo en `/chat/c-1`
- **WHEN** el usuario navega a otra pantalla y luego llegan `delta` y `final`
- **THEN** la señal quedó abortada, no hubo `setState` sobre el panel desmontado (sin advertencia de React) ni toast
- _Verificación vitest (mutación obligatoria):_ `test_unmount_aborts_the_stream_and_drops_late_events` — **a crear**

### Requirement: un-corte-del-stream-avisa-y-recarga-sin-navegar

Si el stream termina sin evento terminal (corte de red —`reader.read()` rechaza a mitad del
cuerpo— , cierre sin terminal o timeout de inactividad), la UI MUST descartar el texto parcial,
mostrar un toast que diga que la respuesta se sigue generando, e invalidar `["conversations"]` y el
detalle de la conversación del turno para recargarlo cuando el servidor lo persista. Lo mismo vale
para `POST /query` (transporte JSON) cuando vence el límite propio del cliente (`ApiTimeoutError`):
el servidor sigue y persiste el turno. MUST NOT reintentar la consulta por su cuenta (un reintento
crea otro turno). Un abort NO es un corte: es silencioso.

MUST NOT navegar, con **una sola excepción**: una **primera** pregunta (`conversation_id: null`)
cortada **después** de `meta` adopta la conversación que `meta` anunció —la que el servidor sigue
escribiendo— y canonicaliza a `/chat/{id}` con el mismo mecanismo que el `final` (adopción anunciada
por el panel, la página navega). No contradice `§la-canonicalizacion-ocurre-solo-con-el-evento-final`,
que protege un stream **vivo**: acá el stream ya terminó y desmontar no corta nada. Sin esta
adopción la siguiente pregunta abriría una segunda conversación y partiría el hilo. Un corte
**antes** de `meta` no nombra conversación: no adopta ni navega. Una repregunta ya está en su
conversación: no navega.

#### Scenario: un corte invalida y avisa sin navegar ni reintentar

- **GIVEN** `/chat/c-1` y un stream que entrega dos `delta` y se corta
- **WHEN** el lector reporta el corte
- **THEN** el parcial desaparece, aparece el toast de "se sigue generando", se invalidan `["conversations"]` y `["conversation", "c-1"]`, `router.replace` no fue llamado y no se emitió otra request de consulta
- _Verificación vitest:_ `test_stream_cut_invalidates_and_warns_without_navigating_or_retrying`

#### Scenario: una caída de red a mitad del cuerpo es un corte, no un error de conexión

- **GIVEN** `/chat/c-1` y un cuerpo cuyo `reader.read()` rechaza (`TypeError`) después de `meta` y un `delta`
- **WHEN** el lector real procesa el rechazo
- **THEN** rechaza con `StreamInterruptedError` (`reason: "network"`, con el rechazo original como `cause` y la conversación de `meta` como `conversationId`), y la UI cumple el contrato del corte: toast de "se sigue generando" (nunca "Intentá de nuevo"), invalidaciones, una sola request
- _Verificación vitest:_ `test_a_network_drop_mid_body_is_an_interruption_that_keeps_its_cause`, `test_a_network_drop_mid_body_warns_refreshes_and_never_retries`, `test_a_body_failure_caused_by_the_abort_is_still_a_silent_abort`

#### Scenario: el timeout del cliente en `POST /query` se trata como un corte

- **GIVEN** el streaming apagado y `POST /query` que vence `QUERY_TIMEOUT_MS`
- **WHEN** la mutación rechaza con `ApiTimeoutError`
- **THEN** aparece el toast de "se sigue generando", se invalidan `["conversations"]` y el detalle de la conversación, y no se emite otra request
- _Verificación vitest:_ `test_a_json_query_that_times_out_warns_and_refreshes_like_a_cut`

#### Scenario: una primera pregunta cortada después de meta adopta su conversación

- **GIVEN** `/chat?new=1`, una primera pregunta y un stream que entrega `meta` con `conversation_id: "c-9"` y se corta
- **WHEN** el lector reporta el corte
- **THEN** se invalida `["conversation", "c-9"]`, el panel adopta `c-9` (la siguiente pregunta es una repregunta de `c-9`) y la página canonicaliza con `router.replace("/chat/c-9")`
- _Verificación vitest:_ `test_a_cut_after_meta_on_a_new_query_adopts_the_announced_conversation`, `test_a_stream_cut_after_meta_canonicalizes_the_new_query_url`

#### Scenario: un corte antes de meta no navega

- **GIVEN** `/chat?new=1` y un stream que se corta antes de `meta`
- **WHEN** el lector reporta el corte
- **THEN** el panel no adopta ninguna conversación y `router.replace` no es llamado
- _Verificación vitest:_ `test_a_cut_before_meta_on_a_new_query_adopts_nothing`, `test_a_stream_cut_before_meta_does_not_navigate`, `test_a_cut_before_meta_names_no_conversation`

### Requirement: un-evento-error-se-maneja-igual-que-el-error-http-equivalente

Un evento `error` del stream MUST rechazar la mutación con el mismo `ApiError` (mismos `status`,
`type` y `detail`) que produciría la respuesta HTTP equivalente de `POST /query`, de modo que el toast
de `§api-error-rfc7807-dispara-toast` y el refetch de `§turn-conflict-shows-generic-toast-and-refetches`
se apliquen sin código específico de stream.

#### Scenario: un error 409 en banda refetchea los turnos

- **GIVEN** `ChatPanel` con una conversación activa y un stream que termina en `error` con `status: 409`
- **WHEN** se procesa el evento
- **THEN** aparece un `role="alert"` con el `detail` y se refetchea `GET /conversations/{id}`
- _Verificación vitest:_ `test_in_band_409_error_event_shows_toast_and_refetches_turns` — **a crear**

### Requirement: use-answer-feedback-persiste-el-voto-desde-lib-api

El voto MUST enviarse con un hook `useAnswerFeedback` que vive en `lib/api/` y hace
`PUT /conversations/{id}/messages/{mid}/feedback` (`answer-feedback`). Su `onSuccess` MUST ser el de
**nivel hook** y sólo MUST invalidar el detalle de la conversación: MUST NOT depender de callbacks
pasados a `mutate(vars, {...})` (un segundo `mutate` los descarta) y MUST NOT hacer `setState` ni
mostrar un toast después del desmontaje. El estado mostrado MUST partir de `turn.feedback` y MAY ser
optimista por `message_id`, revirtiendo si el `PUT` falla; mientras un `PUT` de ese turno está en
vuelo, sus controles MUST estar deshabilitados (evita que dos votos lleguen en otro orden).
`localStorage` MUST NOT usarse para el voto.

#### Scenario: el voto se relee del turno al recargar

- **GIVEN** un turno cargado del servidor con `feedback: {value: "down", comment: "incompleta"}`
- **WHEN** `ChatPanel` monta
- **THEN** el pulgar `down` está marcado y el comentario disponible
- _Verificación vitest:_ `test_reload_restores_the_persisted_vote_from_the_turn` — **a crear**

#### Scenario: un PUT fallido revierte el voto optimista

- **GIVEN** un turno sin voto y un `PUT` que responde 404
- **WHEN** el usuario marca `up`
- **THEN** el pulgar vuelve a no marcado y aparece un toast de error
- _Verificación vitest:_ `test_failed_feedback_put_reverts_the_optimistic_vote` — **a crear**

#### Scenario: un PUT que resuelve después de desmontar no toca estado ni muestra toast

- **GIVEN** un `PUT` en vuelo
- **WHEN** el panel se desmonta y luego el `PUT` rechaza
- **THEN** no hay `setState` sobre el componente desmontado ni toast, y la invalidación de caché sí corre
- _Verificación vitest:_ `test_feedback_resolution_after_unmount_sets_no_state_and_shows_no_toast` — **a crear**

#### Scenario: los controles se deshabilitan mientras el voto viaja

- **GIVEN** un `PUT` de ese turno en vuelo
- **WHEN** se renderiza el turno
- **THEN** los pulgares de ese turno están deshabilitados y los de otros turnos no
- _Verificación vitest:_ `test_vote_controls_are_disabled_while_that_turns_put_is_in_flight` — **a crear**
