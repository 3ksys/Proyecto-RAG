# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`.

El requirement que retiró la compuerta de colección del chat fija, como alcance, que `/sources`
conserva **su** prompt porque ahí la colección elegida sí decide qué se pide. Eso sigue siendo cierto,
pero la colección de `/sources` deja de ser el `activeCollectionId` compartido con el chat
(`sources-management §seleccion-multiple-de-colecciones-en-fuentes`), así que el párrafo de alcance y
el control positivo de `/sources` —que partía de "sin proyecto activo"— tienen que decir de dónde sale
ahora. El chat no cambia: `CollectionSelector`, `activeCollectionId` y las dos rutas quedan igual.

- **MODIFIED** `las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`: se copia entero.

## MODIFIED Requirements

### Requirement: las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada

**`app/(app)/chat/page.tsx` y `app/(app)/chat/[conversationId]/page.tsx` MUST montar `ChatPanel` —con
su transcript y su composer— exista o no un `activeCollectionId`.** Ninguna de las dos MUST renderizar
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

**Lo que `ChatPanel` conserve de `collectionId` MUST NOT expresarse como precondición de montaje.** Ese
valor es identidad **de cliente** del contexto que emitió una consulta
(`§new-chat-url-is-canonicalized-after-first-answer`) y no decide nada de la request: el body de
`/query` no lo transporta (`§use-query-knowledge-mutation-solo-en-lib-api`), la carga de turnos se
direcciona por `['conversation', conversationId]` y la invalidación es el prefijo completo
`["conversations"]`. Un valor que no decide nada MUST NOT decidir si la pantalla existe.

**Alcance, explícito para que el arreglo no se desborde:** este requirement gobierna **sólo** las dos
rutas de chat. `/sources` y `CreateSourceForm` MUST conservar su propio prompt de colección — las
fuentes son contenido bajo `/collections/{collection_id}/sources`, ruta que sigue anidada y sigue
exigiendo membresía, así que ahí la colección elegida sí decide qué se pide. En `/sources` la
colección elegida sale de su **propia** selección de fuentes
(`sources-management §seleccion-multiple-de-colecciones-en-fuentes`), no de `activeCollectionId`, y
el prompt aparece cuando esa selección queda vacía.

(Previously: *"`/sources` y `CreateSourceForm` MUST conservar su propio prompt de proyecto sin cambios
[...] ahí el proyecto seleccionado sí decide qué se pide"*, con `/sources` leyendo el
`activeCollectionId` compartido con el chat.)

#### Scenario: `/chat` sin ningún proyecto ofrece el composer

- **GIVEN** un usuario autenticado cuyo `GET /collections` devuelve `[]`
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

- **GIVEN** las dos rutas de chat con `GET /collections` devolviendo `[]`
- **WHEN** cada una renderiza
- **THEN** el texto "Seleccioná un proyecto" no aparece en ninguna de las dos
- _Verificación vitest:_ `test_neither_chat_route_asks_the_user_to_select_a_project`

#### Scenario: control positivo del alcance — `/sources` sigue pidiendo un proyecto

Sin él, el arreglo más barato es borrar la cadena de todo el árbol, y `/sources` quedaría
renderizando una tabla vacía sin explicar por qué.

- **GIVEN** el sujeto Admin con la selección de fuentes vacía —el único que llega a `/sources`
  (`sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`)—
- **WHEN** navega a `/sources`
- **THEN** sigue apareciendo el prompt propio de `SourcesPanel`
- _Verificación vitest:_ `test_sources_page_empty_project_variant_renders_sourcespanels_own_prompt` —
  test EXISTENTE; cambia sólo su preparación (vacía la selección de fuentes en vez de dejar
  `activeCollectionId` nulo), no su aserción

#### Scenario: control positivo — con proyecto seleccionado las dos rutas siguen montando el panel

Sin él, invertir la condición —montar sólo cuando NO hay proyecto— pasa los tres primeros escenarios.

- **GIVEN** un usuario con dos proyectos y uno activo
- **WHEN** navega a `/chat` y a `/chat/{id}`
- **THEN** las dos rutas montan `ChatPanel` con su transcript y su composer
- _Verificación vitest:_ `test_chat_page_renders_chat_panel_directly_without_documents_sidebar` —
  test EXISTENTE, sin cambios (ya corre con un proyecto activo)
