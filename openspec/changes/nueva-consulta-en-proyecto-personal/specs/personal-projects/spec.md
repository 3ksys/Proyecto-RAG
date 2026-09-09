# Delta for personal-projects

## ADDED Requirements

### Requirement: bar-de-nueva-consulta-en-el-detalle-de-proyecto-agrupa-la-conversacion-resultante

La pantalla de detalle de un proyecto personal MUST renderizar una barra "Nueva consulta para
este proyecto" (Figma `2400:26376`, UC-P2). Al activarse MUST iniciar un chat nuevo y, una vez que
la conversación resultante recibe un id de servidor, MUST agruparla a este proyecto usando el
endpoint ya existente `PUT /personal-projects/{project_id}/conversations/{conversation_id}`
(`attach_conversation`), idempotente por construcción.

Esta barra MUST NOT extender `POST /query`: `QueryRequest.scope_kind` conserva exactamente sus dos
valores, `area` y `general`. Los proyectos personales solo **agrupan** conversaciones existentes;
MUST NOT filtrar generación ni recuperación.

Una activación repetida de la barra MUST iniciar un chat nuevo **siempre**, incluso si el
navegador ya está en la URL que la barra apunta. Un `<Link>` a la URL en la que el usuario ya está
no produce evento de navegación y por lo tanto ningún chat nuevo — el mismo defecto que este
repositorio ya reportó dos veces sobre la barra "Nueva consulta" del sidebar.

Si el usuario navega fuera del chat resultante antes de que el agrupamiento resuelva, el
agrupamiento MUST saltearse en silencio — misma degradación aceptada que la guarda de montaje
existente alrededor de la canonicalización de URL
(`chat-query §new-chat-url-is-canonicalized-after-first-answer`) — y queda declarada acá
explícitamente en vez de dejarse como silencio no documentado.

#### Scenario: activar la barra agrupa la conversación resultante al proyecto

- GIVEN un proyecto personal sin conversaciones abierto en su detalle
- WHEN la usuaria activa "Nueva consulta para este proyecto", escribe una pregunta y la respuesta
  resuelve con un `conversation_id` de servidor
- THEN la conversación queda agrupada a ese proyecto
- _Verificación pytest:_ `test_project_groups_conversations_across_areas_and_general` cubre el PUT
  de agrupamiento subyacente. El disparo desde esta barra:
  _Verificación vitest:_ `test_activating_the_bar_groups_the_resulting_conversation_to_the_project`
  (`PersonalProjectDetailPanel.test.tsx`, asserta el href que la barra produce) +
  `test_query_variables_capture_attach_project_id_at_issue_time_not_at_resolve_time`
  (`ChatPage.test.tsx`, asserta el `PUT` de agrupamiento emitido con ese `attach_project_id`).

#### Scenario: activar la barra dos veces sobre la misma URL inicia dos chats distintos

- GIVEN la usuaria ya está en `/chat?new=1&attach_project_id={id}` tras una primera activación
- WHEN activa la barra otra vez sin haber navegado
- THEN se inicia un chat nuevo (composer vacío, sin turnos), no una navegación no-op
- _Verificación vitest:_ `test_activating_the_bar_twice_on_the_same_url_starts_two_distinct_chats`
  (`PersonalProjectDetailPanel.test.tsx`).

#### Scenario: navegar fuera antes de resolver saltea el agrupamiento sin error

- GIVEN la usuaria activó la barra e hizo una pregunta
- WHEN navega a otra pantalla antes de que `/query` resuelva
- THEN al resolver, ningún `PUT` de agrupamiento se emite y no se muestra ningún error
- _Verificación vitest:_ `test_grouping_is_skipped_silently_when_page_unmounts_before_resolve`
  (`ChatPage.test.tsx` — la navegación fuera de `/chat` es el mismo desmontaje que ese test
  ejercita; el agrupamiento comparte la guarda `isMountedRef` con la canonicalización de URL).

Distinto del caso anterior: si la usuaria NO navega fuera y el `PUT` de agrupamiento rechaza
mientras la página sigue montada (el proyecto se borró en otra pestaña, error de red, un 500), el
agrupamiento MUST hacerse visible con un toast de error — MUST NOT desaparecer sin ningún indicio,
que es la degradación que esta barra tenía hasta esta corrección.

#### Scenario: el PUT de agrupamiento falla mientras la página sigue montada

- GIVEN la usuaria activó la barra, hizo una pregunta y la página sigue montada cuando la
  respuesta resuelve
- WHEN el `PUT` de agrupamiento (`useAssignConversationToProject`) rechaza
- THEN se muestra un toast de error y la conversación queda sin agrupar de forma visible, nunca en
  silencio
- _Verificación vitest:_ `test_assign_conversation_to_project_error_shows_toast` (`ChatPage.test.tsx`).

## Affected Files (non-normative note for apply)

`components/organisms/PersonalProjectDetailPanel.tsx:57-66` documenta hoy, en mayúsculas, que esta
barra es "not buildable end to end" porque `POST /query` no puede asociar la conversación al
proyecto. Cada hecho que enumera es cierto; su conclusión ya no lo es, porque la asociación no
viaja dentro de `POST /query` — ocurre después, vía el `PUT` ya existente. Este cambio MUST
reescribir ese bloque (no borrarlo) para que registre qué cambió y por qué, o el próximo lector
creerá que el código declara imposible lo que este cambio acaba de construir.
