# Delta for chat-query

> **Distinción normativa que este delta introduce**: `chat-query` usa la palabra "proyecto" para DOS
> conceptos frontend distintos hasta hoy. (1) La selección de COLECCIÓN — `ProjectSelector`,
> `projectStore.ts`, `activeProjectId`, `GET /projects` — que este delta renombra. (2) El "proyecto
> activo" personal referenciado por los guards de historial del sidebar (UC-P3/UC-P4,
> `personal-projects`) — que NO se renombra, porque nombra el agrupador personal. Donde un
> requirement de este archivo mezclaba los dos bajo el mismo término, se aclara cuál es cuál abajo.

## MODIFIED Requirements

### Requirement: selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat

El componente `CollectionSelector` (antes `ProjectSelector`) MUST ser puro: recibe
`collectionIds: string[]`, `activeCollectionId: string | null` y `onSelect: (id: string) => void`
por props. MUST NOT leer el store ni hacer fetch internamente.

**La lista MUST salir del conjunto RESUELTO en el servidor** — `GET /collections`, vía
`lib/api/useCollections` (antes `useProjects`) — y MUST NOT salir de ningún claim de token.

El `collectionStore` (antes `projectStore`, mismo archivo `stores/projectStore.ts` → renombrado a
`stores/collectionStore.ts`) MUST persistir el `activeCollectionId` entre renders (Zustand), bajo
la clave de sessionStorage `mobeats_kb.active_collection` (antes `mobeats_kb.active_project`).
**Costo aceptado, ya decidido**: toda pestaña abierta pierde su colección seleccionada una vez, en
el despliegue de este cambio (no hay migración de sessionStorage entre claves).

Cuando se lo renderiza con una lista vacía, `CollectionSelector` MUST mostrar un mensaje informativo.
Con la lista vacía, ni el selector ni la página que lo monta MUST deshabilitar el submit de la
pregunta ni ocultar la conversación.
(Previously: `ProjectSelector`/`projectStore`/`activeProjectId`/`GET /projects`/`useProjects`/clave
`mobeats_kb.active_project`. El rediseño hacia "Área de consulta" sigue siendo un cambio de producto
propio y NO entra acá.)

#### Scenario: CollectionSelector renderiza las colecciones del conjunto resuelto

- **GIVEN** `<CollectionSelector collectionIds={['col-1', 'col-2']} activeCollectionId="col-1" onSelect={vi.fn()} />`
- **WHEN** se renderiza el componente
- **THEN** aparecen exactamente dos opciones: "col-1" y "col-2", "col-1" seleccionado
- _Verificación vitest:_ `test_collection_selector_renders_the_resolved_collection_ids` — **a
  renombrar** desde `test_project_selector_renders_the_resolved_project_ids`

#### Scenario: CollectionSelector llama onSelect al cambiar la selección

- **GIVEN** `<CollectionSelector collectionIds={['c1', 'c2']} activeCollectionId="c1" onSelect={spy} />`
- **WHEN** el usuario selecciona "c2"
- **THEN** `spy` es llamado con `"c2"`
- _Verificación vitest:_ `test_collection_selector_calls_on_select_with_new_id` — **a renombrar**
  desde `test_project_selector_calls_on_select_with_new_id`

#### Scenario: CollectionSelector con lista vacía informa, y NO deshabilita nada (A5)

- **GIVEN** `<CollectionSelector collectionIds={[]} activeCollectionId={null} onSelect={vi.fn()} />`
- **WHEN** se renderiza
- **THEN** muestra el mensaje de "sin colecciones", no deshabilita ni oculta ningún control ajeno
- _Verificación vitest:_ `test_collection_selector_empty_informs_without_disabling_submit` — **a
  renombrar** desde `test_project_selector_empty_informs_without_disabling_submit`

---

### Requirement: la-url-de-conversaciones-nunca-lleva-segmento-de-coleccion

Control negativo sobre `useConversations()`: ninguna URL construida por el hook de historial por
persona MUST contener el prefijo `/collections/`. Sin este control, una implementación que arme
`/collections/undefined/conversations` pasa "se llamó a apiClient" y falla recién en producción.
(Previously: el requirement y su verificador ya decían "collection" en el nombre —
`test_use_conversations_never_requests_a_collection_scoped_url`— pero la aserción seguía comparando
contra la subcadena literal `/projects/`, que deja de ser la ruta de colección real tras este
cambio.)

#### Scenario: la URL nunca lleva un segmento de colección

- **GIVEN** el hook montado como `useConversations()`, con y sin una colección activa en el store
- **WHEN** la query se resuelve
- **THEN** ninguna URL pasada a `apiClient` contiene la subcadena `/collections/`
- _Verificación vitest:_ `test_use_conversations_never_requests_a_collection_scoped_url` — cuerpo de
  la aserción **a actualizar** en tasks (compara contra `/projects/` hoy, debe comparar contra
  `/collections/`)

---

### Requirement: use-rename-conversation-hook-commits-title-patch

`lib/api/useRenameConversation.ts` MUST exportar `useRenameConversation()` sin parámetros. MUST
llamar `apiClient('/conversations/{conversationId}', { method: 'PATCH', body: { title } })`. El
parámetro de colección MUST NOT existir en la firma.
(Previously: el "Previously" propio de este requirement decía que el hook viejo construía
`/projects/{projectId}/conversations/{conversationId}` — cita histórica, sin cambio de acción; el
escenario con la aserción de URL sí cambia, ver abajo.)

#### Scenario: el hook envía un PATCH con el título trimmed

- **GIVEN** `vi.mock('../../lib/api/client')` capturando la request, hook montado sin argumentos
- **WHEN** `result.current.mutate({ conversationId: 'c-1', title: '  New title  ' })`
- **THEN** `apiClient` es llamado con `PATCH /conversations/c-1` y body `{ title: 'New title' }`
- **AND** la URL no contiene el segmento `collections`
- _Verificación vitest:_ `test_use_rename_conversation_sends_patch_with_trimmed_title` — aserción de
  URL **a actualizar** en tasks (decía `projects`)

---

### Requirement: conversation-turns-load-from-server-on-mount

`ChatPanel` MUST aceptar `conversationId?: string | null` opcional y cargar los turnos vía
`GET /conversations/{conversationId}`. Ningún parámetro de colección requerido para esta carga.

#### Scenario: recargar la página mantiene el mismo transcript

- **GIVEN** una conversación con dos turnos persistidos
- **WHEN** `ChatPanel` se monta con el `conversationId`
- **THEN** el historial muestra los dos turnos con `id` string
- **AND** la request de carga fue a `/conversations/{id}`, sin segmento `collections`
- _Verificación vitest:_ `ChatPanel.test.tsx` — `test_chat_panel_loads_turns_from_the_unnested_conversation_route`, aserción de URL **a actualizar** en tasks (decía `projects`)

---

### Requirement: playwright-msw-stub-glob-no-sobre-ancho

El stub MSW/Playwright que intercepta `**/query` y `**/collections/*/sources` MUST usar un glob
acotado al recurso de colección real; un glob como `**/projects/*/` quedaría huérfano tras el rename
y uno demasiado ancho (`**/collections/*/`) sin distinguir listado de detalle produce el mismo modo
de falla ya documentado (el stub del detalle atiende el listado y devuelve la forma equivocada).
(Previously: interceptaba `**/projects/*/sources`; el rename mueve el recurso real a
`/collections/*/sources` y este requirement lo hace explícito para que tasks no lo pase por alto —
es el quinto candidato de "guard con /projects/ literal" del brief, encontrado en la sección de
mocks E2E, no en una aserción `toContain`.)

#### Scenario: el stub de detalle no atiende el listado

- **GIVEN** los stubs de listado (`GET /collections/*/sources`) y detalle configurados por separado
- **WHEN** un test dispara ambas requests
- **THEN** cada una recibe la forma de respuesta de su propio stub, nunca la del otro
- _Verificación:_ suite E2E existente, sin verificador nombrado nuevo — a confirmar en tasks
