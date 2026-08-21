# Delta for chat-query (slice b — server-loaded conversation history)

> **Archive-step note, not a requirement (mirrors the existing preamble convention in
> `openspec/specs/chat-query/spec.md`).** The main spec's non-normative "Nota de testing"
> section (line ~79) still says the E2E flow verifies "al menos una `SourceCitation`". That
> sentence MUST be corrected to name `CitationChip`/`SourceGroupList` when this delta merges,
> for the same reason the `MODIFIED` blocks below correct the normative text — it is prose, not
> a requirement, so it carries no `ADDED`/`MODIFIED` marker, but leaving it uncorrected would
> re-introduce the exact staleness this delta closes elsewhere.
>
> **`e2e-regression-gate-against-pre-change-control` (SourceCitation mentions at lines ~675 and
> ~693) is intentionally left untouched.** It is a historical Phase-0/Phase-8 gate for the
> `figma-support-agent-migration` change (#2a), already closed with a "Resultado registrado al
> archivar" note appended below it (lines 701-709) that documents the exact final state (4
> pre-existing E2E failures, same set, cause reconciled by relocating the assertion into the
> drawer/tooltip). Rewriting a closed historical gate's own record would falsify that record, not
> fix staleness — the two live requirements this delta does modify are enough to make the
> *current* spec text accurate for anyone testing today's tree.

## MODIFIED Requirements

### Requirement: render-answer-y-sources-como-citaciones

Cuando `useQueryKnowledge` (o la carga de historial del servidor) provee una respuesta,
`MessageBubble` MUST renderizar `answer` como markdown, con las citas inline resueltas por el
chip local `CitationChip` (superíndice teal `[n]`, `<a href={source_url} target="_blank"
rel="noopener noreferrer">`, `data-testid="cite-chip-{n}"`). Además, por cada fuente deduplicada
por `source_url`, MUST renderizar una tarjeta numerada de `SourceGroupList`
(`data-testid="source-group"`, también `<a target="_blank" rel="noopener noreferrer">`) — inline
cuando no hay drawer conectado (`onOpenSources` ausente), o suprimida ahí y movida a
`SourcesDrawer` cuando sí lo está. El texto visible de una tarjeta MUST ser el índice numerado y
el conteo de fragmentos ("N fragmentos"/"1 fragmento"), no el literal "Fuente #N".

`MessageBubble` y `SourceGroupList` son PUROS: reciben datos por props, no leen store ni llaman
API. `MessageBubble` recibe `answer: string | null`, `sources: QuerySource[]`, `confidence:
number | null`, `usage?`, `onOpenSources?`, `actions?`.

(Previously: nombraba `SourceCitation` como el componente por-fuente con un `<a>` y label
"Fuente #N"; ese componente y su test fueron eliminados sin consumidores de producción — el árbol
shipeado usa `CitationChip` inline + `SourceGroupList` en tarjetas, sin el texto "Fuente #N".)

#### Scenario: MessageBubble renderiza el answer como markdown

- GIVEN `<MessageBubble answer="Un acorde es..." sources={[]} confidence={0.82} />`
- WHEN se renderiza
- THEN el texto "Un acorde es..." está visible en el DOM
- _Verificación vitest:_ `MessageBubble.test.tsx`

#### Scenario: cada fuente deduplicada produce una tarjeta de SourceGroupList enlazada, sin "Fuente #N"

- GIVEN `sources={[{source_url:'s3://b/a.pdf', chunk_index:1}, {source_url:'s3://b/b.pdf', chunk_index:3}]}` sin `onOpenSources`
- WHEN se renderiza `MessageBubble`
- THEN existen exactamente dos elementos `data-testid="source-group"`, cada uno un `<a>` con
  `target="_blank"` y `rel` incluyendo `noopener`/`noreferrer`
- AND ningún nodo del DOM contiene el texto literal "Fuente #1" ni "Fuente #3"
- _Verificación vitest:_ `SourceGroupList.test.tsx`

#### Scenario: con onOpenSources provisto, las tarjetas no se duplican inline

- GIVEN `<MessageBubble ... onOpenSources={fn} />` con al menos una fuente
- WHEN se renderiza
- THEN no existe ningún `data-testid="source-group"` dentro de `MessageBubble` (las tarjetas
  viven en `SourcesDrawer`, no en el bubble)
- _Verificación vitest:_ `MessageBubble.test.tsx`

---

### Requirement: aggregate-refusal-renderiza-rechazo-con-badge-neutral

Cuando el backend retorna la forma de rechazo de agregación sobre fuente tabular (`answer` =
rechazo explícito, `sources == []`, `confidence === null`), la UI MUST renderizar el texto de
`answer` sin modificar, MUST renderizar cero tarjetas `SourceGroupList` y cero `CitationChip`, y
MUST renderizar `ConfidenceBadge` con `confidence={null}`. La UI MUST NOT mostrar un toast ni un
estado de error para esta respuesta.

(Previously: decía "cero elementos `SourceCitation`"; el componente nombrado no existe en el
árbol shipeado.)

#### Scenario: el rechazo de agregación renderiza el decline del backend con badge neutral

- GIVEN `ChatPanel` con una respuesta `{ answer: 'Esta pregunta requeriría sumar...', sources: [],
  confidence: null, status: 'ok' }`
- WHEN se renderiza
- THEN el texto del rechazo está visible, `ConfidenceBadge` muestra "Sin dato" en gris, no hay
  ningún `data-testid="source-group"` ni `data-testid^="cite-chip-"`, y no hay toast/error
- _Verificación vitest:_ `ChatPanel.test.tsx`

---

### Requirement: caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo

Cuando el backend retorna `confidence === 0.0` y `sources === []`, la UI MUST renderizar el
`answer` sin ocultarlo, `ConfidenceBadge` con `confidence={0.0}` (badge "Baja" rojo), cero
tarjetas `SourceGroupList` y cero `CitationChip`, y MUST NOT mostrar toast ni error. El caso
`confidence === null` también MUST renderizar el answer con badge "Sin dato" gris, sin citas.

(Previously: decía "lista de `SourceCitation` vacía"; corregido al vocabulario shipeado.)

#### Scenario: confidence=0.0 y sources=[] renderiza answer sin citas ni error

- GIVEN `{ answer: 'No hay información suficiente...', sources: [], confidence: 0.0, status: 'ok' }`
- WHEN se renderiza `ChatPanel`
- THEN el texto está visible, `ConfidenceBadge` en rojo, sin `source-group` ni `cite-chip-*`, sin
  toast
- _Verificación vitest:_ `test_no_context_case_renders_backend_answer_and_zero_confidence_badge`

#### Scenario: confidence=null renderiza answer con badge "Sin dato" gris

- GIVEN `{ answer: 'resp', sources: [], confidence: null, status: 'ok' }`
- WHEN se renderiza
- THEN el texto "resp" está visible y el badge muestra "Sin dato" gris
- _Verificación vitest:_ `test_null_confidence_renders_sin_dato_badge`

---

### Requirement: e2e-flujo-chat-completo-analyst

El test E2E MUST verificar el flujo completo del chat para `analyst`: login mock OIDC → `/chat`
resuelve un `activeProjectId` → el usuario escribe y envía una pregunta → aparece el `Spinner` →
aparece la respuesta con `answer`, al menos una tarjeta enlazada de fuente (producida por
`SourceGroupList` o, si el drawer está conectado, accesible al abrir el pill "Fundamentado en N
fuentes") y el `ConfidenceBadge`. El test MUST usar un backend de test que responda `POST /query`
con `conversation_id`/`message_id` además de `answer`/`sources`/`confidence`.

(Previously: exigía "al menos una `SourceCitation`" y un `<a>` verificado directamente en el
bubble; el componente no existe y la fuente puede vivir detrás del drawer.)

#### Scenario: analyst pregunta y ve respuesta con fuente accesible y confidence

- GIVEN mock OIDC con `roles: {'proj-test': 'analyst'}`, `project_ids: ['proj-test']`
- AND mock backend que retorna `{ answer: '...', sources: [{source_url:'https://...', chunk_index:1}], confidence: 0.75, conversation_id: 'c-1', message_id: 'm-1', status: 'ok' }`
- WHEN el usuario navega, selecciona proyecto, escribe y envía una pregunta
- THEN aparece el `Spinner`, luego la respuesta, y una fuente enlazada es alcanzable (inline o vía
  el pill "Fundamentado en N fuentes" que abre el drawer)
- AND el `ConfidenceBadge` muestra "Alta"
- _Verificación playwright:_ `analyst-flow.spec.ts`

---

### Requirement: new-chat-button-detaches-conversation-transitional-deviation

(Renamed from `new-chat-button-retained-as-documented-transitional-deviation`.)

"＋ Nuevo chat" MUST conservarse en `ChatComposer` en este lote — la acción equivalente ("+ Nueva
consulta") vive en el sidebar de la slice (a) (`openspec/specs/chat-query/spec.md:654-657` en el
árbol pre-delta), que no existe todavía. `handleNewChat` MUST NOT seguir limpiando únicamente
estado local (`history`, `feedback`, `openSourcesForMessageId`); en su lugar MUST desasociar la
conversación activa (equivalente a `conversationId = null` / invalidar el hook de turnos), de modo
que la siguiente pregunta enviada por `/query` con `conversation_id: null` cree una conversación
nueva en el servidor. El comentario `TODO(#2b)` junto al botón MUST retirarse (esta slice cierra
la semántica que documentaba); el placement deviation (el botón sigue en el composer y no en un
sidebar) se re-declara con un comentario que apunta a la slice (a) como su reemplazo de ubicación.

#### Scenario: Nuevo chat desasocia la conversación en vez de solo limpiar estado local

- GIVEN `ChatPanel` con una conversación activa e historial cargado
- WHEN el usuario hace click en "＋ Nuevo chat"
- THEN la próxima llamada a `useQueryKnowledge` envía `conversation_id: null`
- AND el historial visible se vacía (misma UX observable que antes)
- _Verificación vitest:_ `ChatPanel.test.tsx`

#### Scenario: el TODO(#2b) ya no existe y el comentario apunta a la slice (a)

- GIVEN `ChatComposer.tsx` después de este cambio
- WHEN se inspecciona el comentario junto al botón
- THEN no contiene `TODO(#2b)`, y contiene una referencia explícita a que el reemplazo de
  ubicación ("+ Nueva consulta" en el sidebar) es responsabilidad de la slice (a)
- _Verificación vitest:_ `test_new_chat_button_placement_deviation_reanchored_to_slice_a`

---

## RENAMED Requirements

### Requirement: new-chat-button-retained-as-documented-transitional-deviation → new-chat-button-detaches-conversation-transitional-deviation

(Reason: la semántica del botón cambió de "limpiar estado local" a "desasociar la conversación
activa"; el nombre anterior describía solo la deviation de ubicación, que ahora es un aspecto
secundario del requirement en vez de su totalidad.)
(Migration: ningún test existente afirma el nombre del requirement por string; actualizar
referencias en comentarios de código (`Spec:` docblocks en `ChatPanel.tsx`/`ChatComposer.tsx`) al
nuevo nombre.)

## ADDED Requirements

### Requirement: conversation-turns-load-from-server-on-mount

`ChatPanel` MUST aceptar un `projectId` requerido y un `conversationId?: string | null` opcional.
Al montar (o cuando `conversationId` resuelto cambia), MUST cargar los turnos vía `GET
/projects/{projectId}/conversations/{conversationId}` y usarlos como historial inicial en lugar de
`useState<ChatMessage[]>([])`. Cada turno persistido MUST mapearse a un `ChatMessage` con `id:
string` (el `id` de turno del servidor, ya NO `Date.now(): number`); `openSourcesForMessageId` y
las claves de `feedback` MUST ser `string | null` / `Record<string, ...>` consistentemente.

#### Scenario: recargar la página mantiene el mismo transcript

- GIVEN una conversación con dos turnos persistidos en el servidor
- WHEN `ChatPanel` se monta con el `conversationId` de esa conversación
- THEN el historial mostrado contiene los dos turnos, con `id` de tipo string igual al `id` del
  servidor
- _Verificación vitest:_ `ChatPanel.test.tsx`

#### Scenario: abrir el drawer de una fuente usa el id string del turno

- GIVEN un turno cargado del servidor con `id: 'turn-uuid-1'`
- WHEN el usuario abre su pill "Fundamentado en N fuentes"
- THEN `openSourcesForMessageId === 'turn-uuid-1'` y el drawer muestra las fuentes de ese turno
- _Verificación vitest:_ `ChatPanel.test.tsx`

---

### Requirement: query-request-response-carries-conversation-and-message-id

`QueryRequest` (`types/api.ts`) MUST incluir `conversation_id: string | null`. `QueryResponse`
MUST incluir `conversation_id: string` y `message_id: string`. `useQueryKnowledge` MUST enviar el
`conversation_id` activo de `ChatPanel` (o `null` para crear una conversación nueva) y `ChatPanel`
MUST adoptar el `conversation_id`/`message_id` de la respuesta como la identidad activa para el
siguiente turno y para el nuevo `ChatMessage` agregado al historial.

#### Scenario: la primera pregunta sin conversación crea una y adopta su id

- GIVEN `ChatPanel` sin `conversationId` (conversación nueva)
- WHEN el usuario envía una pregunta
- THEN `useQueryKnowledge` es llamado con `conversation_id: null`
- AND al recibir la respuesta, `ChatPanel` usa el `conversation_id` de la respuesta para toda
  pregunta subsiguiente en la misma sesión de panel
- _Verificación vitest:_ `test_use_query_knowledge_sends_conversation_id_null_for_new_conversation`

#### Scenario: una pregunta de seguimiento reusa el conversation_id activo

- GIVEN `ChatPanel` con un `conversation_id` ya adoptado tras el primer turno
- WHEN el usuario envía una segunda pregunta
- THEN `useQueryKnowledge` es llamado con ese mismo `conversation_id`
- _Verificación vitest:_ `test_follow_up_question_reuses_active_conversation_id`

---

### Requirement: bare-chat-resumes-latest-conversation

Cuando `/chat` se visita sin un `conversationId` explícito, `ChatPanel` (o el hook que lo alimenta)
MUST resolver la conversación más reciente vía `GET /projects/{projectId}/conversations?limit=1`
(ordenado `updated_at DESC`) y cargar sus turnos. Si la lista está vacía, MUST entrar en la fase
`empty` (D2) sin error.

#### Scenario: /chat sin id resume la conversación más reciente

- GIVEN dos conversaciones existentes para el proyecto activo, C1 más vieja que C2
- WHEN se monta `ChatPanel` sin `conversationId`
- THEN el historial mostrado es el de C2
- _Verificación vitest:_ `useLatestConversation.test.ts`

#### Scenario: sin conversaciones previas, /chat entra en fase empty

- GIVEN un proyecto sin conversaciones
- WHEN se monta `ChatPanel` sin `conversationId`
- THEN la fase derivada es `empty` y se renderiza `EmptyQueryState`, sin toast de error
- _Verificación vitest:_ `test_bare_chat_with_no_conversations_renders_empty_state`

---

### Requirement: history-loading-phase-suppresses-empty-state

`QueryPhase` (`lib/chat/queryPhase.ts`) MUST ganar un miembro `"loading"`, distinto de `"empty"`,
`"processing"` y `"answered"`. `deriveQueryPhase` MUST recibir además si la carga inicial de
historial está en curso (p. ej. `isHistoryLoading: boolean`) y MUST devolver `"loading"` mientras
esa carga esté pendiente, incluso con `historyLength === 0`. El invariante de un único
`role="status"` simultáneo MUST seguir cumpliéndose para la fase `"loading"`.

#### Scenario: mientras se cargan los turnos, no aparece EmptyQueryState

- GIVEN `ChatPanel` con la carga de historial en curso (`isHistoryLoading: true`) y
  `historyLength === 0`
- WHEN se renderiza
- THEN la fase derivada es `"loading"`, no `"empty"`, y `EmptyQueryState` no está en el DOM
- _Verificación vitest:_ `queryPhase.test.ts`

#### Scenario: sigue habiendo como máximo un role="status" en la fase loading

- GIVEN `ChatPanel` en fase `"loading"`
- WHEN se cuentan los elementos `role="status"` en el DOM
- THEN hay como máximo uno
- _Verificación vitest:_ `test_at_most_one_role_status_element_while_pending` (re-verificado para
  `"loading"`)

---

### Requirement: turn-conflict-shows-generic-toast-and-refetches

Si `POST /query` responde un error de conflicto (`ApiError` con `status: 409`, race de
`turn_index` entre dos escritores concurrentes sobre la misma conversación — D3), la UI MUST
mostrar el mismo toast genérico `role="alert"` que usa para otros errores RFC 7807 (con el
`detail` del `ProblemDetail`) y MUST refetchear los turnos de la conversación activa para que el
turno del otro escritor aparezca. La UI MUST NOT intentar discriminar este caso con una UI
distinta a la de cualquier otro error HTTP.

#### Scenario: un 409 de conflicto muestra toast y refetchea los turnos

- GIVEN `ChatPanel` con una conversación activa y `useQueryKnowledge` mockeado fallando con
  `ApiError { status: 409, detail: 'Conflict.' }`
- WHEN se envía una pregunta
- THEN aparece un `role="alert"` con el detail
- AND se dispara un refetch de `GET .../conversations/{id}` para esa conversación
- _Verificación vitest:_ `ChatPanel.test.tsx`

---

### Requirement: single-query-client-for-app

La aplicación MUST usar un único `QueryClient` (montado en `app/providers.tsx`, raíz de `(app)`).
`app/(app)/chat/page.tsx` MUST NOT instanciar ni montar un `QueryClientProvider` anidado. Los
defaults `mutations: { retry: false }` que vivían en el provider anidado MUST moverse a los
`defaultOptions` del `QueryClient` raíz, junto al `staleTime: 60_000` ya existente.

#### Scenario: no existe un segundo QueryClientProvider en la ruta de chat

- GIVEN `app/(app)/chat/page.tsx` después de este cambio
- WHEN se inspecciona su árbol de componentes
- THEN no importa ni renderiza `QueryClientProvider`
- _Verificación vitest:_ `test_chat_page_does_not_mount_a_nested_query_client_provider`

#### Scenario: mutations.retry sigue siendo false desde el provider raíz

- GIVEN el `QueryClient` raíz de `app/providers.tsx`
- WHEN se inspeccionan sus `defaultOptions`
- THEN `mutations.retry === false` y `queries.staleTime === 60_000`
- _Verificación vitest:_ `providers.test.tsx`

---

### Requirement: answer-feedback-persists-in-memory-only-declared-deviation

**Desviación declarada (D6), no un descubrimiento.** El voto de feedback por turno (`up`/`down`)
MUST permanecer en estado de componente (`Record<string, "up" | "down">` en `ChatPanel`, llaveado
por el `id` string del turno) para esta slice. `localStorage` MUST NOT usarse (rechazado ya por la
slice (a)). Persistencia durable del feedback (columna + endpoint) queda explícitamente fuera de
esta slice y se abre como un change de backend propio.

**Consecuencia conocida y aceptada, no un bug:** al recargar la página con historial cargado del
servidor, el `answer` de un turno sobrevive pero su voto de feedback vuelve a `null` — una
inconsistencia real entre respuesta y voto que no existía cuando todo el historial era efímero.

#### Scenario: recargar la página conserva el answer pero pierde el voto de feedback

- GIVEN un turno con un voto `"up"` registrado en `feedback`
- WHEN la página se recarga y `ChatPanel` vuelve a montar cargando el historial del servidor
- THEN el `answer` de ese turno sigue visible
- AND `feedback[turnId]` es `null` (sin voto), no `"up"`
- _Verificación vitest:_ `test_reload_preserves_answer_but_loses_feedback_vote_declared_deviation`

---

### Requirement: null-answer-turn-renders-retry-affordance

Un turno persistido con `answer === null` (el pipeline RAG falló al generar respuesta) MUST
renderizarse en el historial sin ocultar el turno: MUST mostrar la pregunta del usuario y, en
lugar del `answer`, un texto que indique que la respuesta falló, junto con una afordancia para
reintentar esa misma pregunta (reenviar por `useQueryKnowledge`). MUST NOT tratarse como el caso
"sin contexto" (`confidence=0.0`) ni como un error HTTP con toast — es un estado de dato distinto.

#### Scenario: un turno con answer nulo muestra la pregunta y una acción de reintentar

- GIVEN un turno cargado del historial con `{ answer: null, question: '¿qué es un acorde?', sources: [], confidence: null }`
- WHEN se renderiza el historial
- THEN la pregunta está visible, aparece un indicador de que la respuesta falló, y existe un
  control para reintentar esa pregunta
- AND no aparece ningún toast ni `role="alert"` solo por este turno
- _Verificación vitest:_ `ChatPanel.test.tsx`

---

### Requirement: types-api-includes-conversation-and-query-identity-fields

`types/api.ts` MUST definir (a mano, sin generación desde OpenAPI, per AD-B6-5) las interfaces
`Conversation` (`id`, `title`, `updated_at`, `message_count`), `ConversationDetail` (`id`, `title`,
`updated_at`, `turns: ConversationTurn[]`), y `ConversationTurn` (`id`, `turn_index`, `question`,
`answer: string | null`, `confidence: number | null`, `retrieval_agreement: number | null`,
`sources: QuerySource[]`, `usage`, `created_at`). `QueryRequest` MUST ganar `conversation_id:
string | null`; `QueryResponse` MUST ganar `conversation_id: string` y `message_id: string`. MUST
NOT omitir `confidence` ni `retrieval_agreement` de `ConversationTurn` (el turno persistido emite
ambos).

#### Scenario: ConversationTurn tipa los dos campos de confianza y el answer nullable

- GIVEN la interfaz `ConversationTurn` en `types/api.ts`
- WHEN `tsc --noEmit` corre sobre el proyecto
- THEN exit code 0 y la interfaz contiene `answer: string | null`, `confidence: number | null`,
  `retrieval_agreement: number | null`
- _Verificación vitest:_ `test_conversation_turn_type_has_nullable_answer_and_both_confidence_fields`

---

### Requirement: e2e-mock-backend-stubs-conversation-routes

`tests/e2e/fixtures/mock-backend.ts` MUST interceptar `GET
**/projects/*/conversations` y `GET **/projects/*/conversations/*` (además de las rutas ya
stubeadas `**/query` y `**/projects/*/sources`), devolviendo respuestas fijas consistentes con el
contrato de `conversation-endpoints`, para que los E2E de `/chat` no dependan de un backend real
para el historial.

#### Scenario: el mock intercepta las dos rutas GET de conversación

- GIVEN `mock-backend.ts` configurado para un test E2E de `/chat`
- WHEN el navegador hace `GET /projects/proj-1/conversations` y luego `GET
  /projects/proj-1/conversations/{id}`
- THEN ambas requests son interceptadas por el mock, sin llegar a un backend real
- _Verificación playwright:_ `mock-backend.ts` (fixture, verificado por los specs de `/chat` que
  lo usan)

---

### Requirement: chat-page-comment-does-not-claim-removed-search-capability

El docblock de `app/(app)/chat/page.tsx` (líneas ~8-13 en el árbol pre-delta) afirma que "full-
project source exploration lives at `/sources`" en un contexto que originalmente describía
`DocumentsSidebar` con "search/filter controls" propios. `/sources` MUST NOT describirse, en ese
comentario ni en ningún comentario de este archivo, como si tuviera capacidad de búsqueda o
filtrado (`RELI-002` la retiró; VER-007). El comentario corregido MUST describir únicamente lo que
existe: exploración de fuentes completas del proyecto en `/sources` (sin búsqueda/filtro) y las
fuentes de una respuesta puntual accesibles vía `SourcesDrawer`.

#### Scenario: el docblock de chat/page.tsx no menciona buscar ni filtrar en /sources

- GIVEN el archivo `app/(app)/chat/page.tsx` después de este cambio
- WHEN se inspecciona su comentario de cabecera
- THEN no contiene las palabras "search" ni "filter" (ni sus equivalentes en español "buscar"/
  "filtrar") asociadas a `/sources`
- _Verificación vitest:_ `test_chat_page_docblock_does_not_claim_search_capability_at_sources`
