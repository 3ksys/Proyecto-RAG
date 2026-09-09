# Delta for chat-query

## ADDED Requirements

### Requirement: attach-project-id-se-captura-al-emitir-la-consulta-no-al-resolverla

Cuando `/chat` se abre con `?new=1&attach_project_id={id}` (originado en la barra de
`personal-projects §bar-de-nueva-consulta-en-el-detalle-de-proyecto-agrupa-la-conversacion-resultante`),
la intención de agrupar la conversación resultante a ese proyecto MUST capturarse en las
`variables` con las que la mutación de `/query` fue EMITIDA — el mismo mecanismo que
`variables.collection_id` ya usa (`new-chat-url-is-canonicalized-after-first-answer`) — y MUST NOT
releerse de `searchParams` dentro de `handleConversationAdopted`, que corre cuando la mutación
RESUELVE. `attach_project_id` es un dato client-side de `QueryInput`, igual que `collection_id`:
`POST /query` (`QueryRequest`) MUST NOT transportarlo.

La ventana entre emitir y resolver es de segundos (`/query` corre un pipeline LLM), y el usuario
puede activar la barra de otro proyecto en ese lapso. Sin captura al emitir, `handleConversationAdopted`
leería el `attach_project_id` VIGENTE al resolver — el del segundo proyecto — y agruparía la
conversación de la primera consulta al proyecto equivocado.

Si la página `app/(app)/chat/page.tsx` ya no está montada cuando la consulta resuelve, el
agrupamiento MUST saltearse en silencio, reusando la misma guarda de montaje
(`isMountedRef`) que ya gatea la canonicalización de URL — declarado acá explícitamente y no como
silencio no documentado.

#### Scenario: activar el proyecto B antes de que la consulta del proyecto A resuelva no cruza el agrupamiento

- GIVEN la usuaria activa la barra del proyecto A e hizo una pregunta
- AND antes de que `/query` resuelva, activa la barra del proyecto B (nueva navegación a
  `/chat?new=1&attach_project_id=B`)
- WHEN la respuesta de la consulta emitida bajo A resuelve
- THEN la conversación resultante se agrupa al proyecto A, nunca al B
- _Verificación vitest:_ `test_query_variables_capture_attach_project_id_at_issue_time_not_at_resolve_time`
  (`ChatPage.test.tsx`).

#### Scenario: sin proyecto en la URL, ninguna consulta se agrupa

- GIVEN la usuaria abre `/chat?new=1` sin `attach_project_id`
- WHEN hace una pregunta y resuelve
- THEN no se emite ningún `PUT` de agrupamiento
- _Verificación vitest:_ `test_no_attach_project_id_in_url_emits_no_grouping_put`
  (`ChatPage.test.tsx`).

#### Scenario: página desmontada antes de resolver saltea el agrupamiento sin error

- GIVEN la usuaria activó la barra del proyecto A e hizo una pregunta
- WHEN navega fuera de `/chat` antes de que la respuesta resuelva
- THEN al resolver, ningún `PUT` de agrupamiento se emite y no aparece ningún error visible
- _Verificación vitest:_ `test_grouping_is_skipped_silently_when_page_unmounts_before_resolve`
  (`ChatPage.test.tsx`).
