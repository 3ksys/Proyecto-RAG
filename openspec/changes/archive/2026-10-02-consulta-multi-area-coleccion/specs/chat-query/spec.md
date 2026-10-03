# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril Grande).
Decisiones finales: P1–P9 y Q3 de spec/design (`exploration.md`). Notación y contrato del cable:
`query-scope-selection` (encabezado) — `scope_kind: "general" | "selection"`,
`entries[{area_id, sensitivities: string[] | null}]`, `scope_notice`. Contratos de lectura:
`conversation-endpoints` — `scope_entries`, `access_state: "ok" | "partial" | "blocked"`,
`scope.entries[].available`, turno oculto `hidden: true`. Modelo de cliente y componente:
`design.md` D12–D14 (`AreaFolderScopeSelector`, borrador de consulta nueva con `draftId`).

**Qué pierde el usuario que hoy tiene** (propuesta, pregunta 1):

- Cambiar el área dentro de una conversación existente: hoy navega a un chat nuevo
  (`lib/chat/scopeSelection.ts:67-80`); pasa a **solo lectura** y para otro alcance se abre
  "Nueva consulta" (P5).
- Una selección múltiple armada antes de preguntar se pierde al recargar: no viaja en la URL (P9).
- Turnos que antes veía y cuyas citas vienen de carpetas que su Nivel ya no habilita: se ocultan con
  aviso (Q1, `conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`).

Resumen:

- **MODIFIED** `types-api-espeja-contrato-backend-frozen`, `use-query-knowledge-mutation-solo-en-lib-api`,
  `types-api-includes-conversation-and-query-identity-fields`,
  `sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve` (P7),
  `selector-area-de-consulta-en-una-consulta-nueva`,
  `selector-area-de-consulta-en-una-conversacion-existente` (de navegar a solo lectura),
  `el-chat-no-ofrece-ningun-control-de-coleccion`.
- **REMOVED** `selector-area-de-consulta-single-select`, reemplazado por el **ADDED**
  `selector-area-de-consulta-multiseleccion`.
- **ADDED** `la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion` (pregunta 3),
  `la-respuesta-del-primer-turno-no-escribe-la-seleccion-de-otra-pantalla` (pregunta 2),
  `el-chat-muestra-los-avisos-de-acceso`,
  `una-conversacion-bloqueada-se-lista-con-su-titulo-y-la-marca-de-no-disponible` (Q3, decisión del
  usuario del 2026-10-02).

`new-chat-url-is-canonicalized-after-first-answer` **no cambia**: su bullet "Proyecto cambiado"
decía que el destino de la guarda inerte "lo decide el diseño posterior de área + múltiples
colecciones". Este es ese diseño, y no vuelve cambiable `activeCollectionId` desde el chat
(`§el-chat-no-ofrece-ningun-control-de-coleccion` sigue prohibiendo escribirla), así que el MUST se
conserva inerte y verdadero. La guarda nueva para la selección es un requirement aparte (ADDED).

## ADDED Requirements

### Requirement: selector-area-de-consulta-multiseleccion

Las rutas de chat MUST mostrar en la barra superior el rótulo `Área de consulta:` (title-md, color
Outline) seguido del valor elegido (title-md Semibold, On Surface) y un chevron. El valor elegido
MUST rotularse con las reglas de
`§sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve` (P7), de modo que encabezado e
historial nombren igual el mismo alcance.

Activarlo MUST abrir un panel de **selección múltiple** con:

- una opción `Todas`, **primera**, que equivale a General (`scope_kind: "general"`);
- una opción por cada elemento de `claims.area_access`, en el mismo orden que las tarjetas de
  inicio, que elige el **área completa**;
- dentro de cada área, una opción por cada carpeta de su `sensitivities` y **sólo** ésas, rotuladas
  `Público interno` (`publico_interno`), `Restringido` (`restringido`) y `Confidencial`
  (`confidencial`), en ese orden.

El componente es `AreaFolderScopeSelector` (`design.md` D12), nuevo; MUST NOT generalizarse
`CollectionMultiSelector`, cuyo modelo es plano y por ids de colección. `AreaScopeSelector` se retira.

`Todas` MUST ser **excluyente** (P6): elegirla MUST desmarcar toda área y toda carpeta, y marcar
cualquier área o carpeta MUST desmarcar `Todas`. Marcar el área completa y marcar carpetas sueltas de
esa misma área MUST ser excluyentes entre sí: el resultado nunca es una entrada de los dos tipos a la
vez. Desmarcar la última área o carpeta MUST dejar una selección **vacía**, que MUST deshabilitar el
envío con el mensaje "Elegí al menos un área"; MUST NOT volver sola a `Todas` (un General no elegido
sería un alcance más ancho que el pretendido). Ninguna opción MUST rotularse `General`. MUST NOT
ofrecer áreas ajenas a `area_access` ni carpetas ajenas a su `sensitivities`, MUST NOT pedir
`GET /areas` ni `GET /collections`. Con `area_access` vacío el panel MUST ofrecer solo `Todas`.

El control MUST ser un botón con `aria-haspopup="listbox"`, `aria-expanded` y `aria-controls`; el
panel MUST ser `role="listbox"` **con** `aria-multiselectable="true"`, con `role="option"` +
`aria-selected` por opción —el mismo contrato de accesibilidad que `CollectionMultiSelector`: foco
itinerante, marcas decorativas y no `<input type="checkbox">`, sujeto al guard
`native-control-themed-background`—. Teclado: flechas, `Home`/`End`, `Enter`/`Espacio` alternan la
opción enfocada, `Escape` cierra y devuelve el foco al disparador; un click afuera cierra. Estilo del panel:
el del menú de usuario (radio 16, elevación 3, ítems de 44px, 14 Medium); el resaltado MUST ser una
state layer de token, no un color fijo. Solo clases de token.

#### Scenario: el panel lista Todas, las áreas concedidas y sólo sus carpetas habilitadas

- **GIVEN** `area_access` con `Tecnología` (`['publico_interno','confidencial']`) y `Marketing`
  (`['restringido']`), y una organización con 5 áreas
- **WHEN** se abre el selector
- **THEN** las opciones son `Todas`, `Tecnología` con `Público interno` y `Confidencial`, y
  `Marketing` con `Restringido` — ninguna más, y ninguna dice `General`
- _Verificación vitest:_ `test_area_selector_lists_todas_plus_granted_areas_and_enabled_folders_only` (`AreaFolderScopeSelector.test.tsx`) — **a crear**

#### Scenario: Todas es excluyente en las dos direcciones

- **GIVEN** el selector con `Tecnología` y `Marketing · Restringido` marcadas
- **WHEN** se elige `Todas`
- **THEN** sólo `Todas` tiene `aria-selected="true"`
- **AND** al marcar después `Tecnología`, `Todas` queda con `aria-selected="false"`
- _Verificación vitest:_ `test_area_selector_todas_is_exclusive_both_ways` — **a crear**

#### Scenario: se combinan un área completa y una carpeta suelta de otra área

- **GIVEN** el selector abierto en una consulta nueva
- **WHEN** se marca `Tecnología` y la carpeta `Restringido` de `Marketing`
- **THEN** el listbox declara `aria-multiselectable="true"` y las dos opciones quedan seleccionadas
- **AND** la primera pregunta viaja con `[Tecnología:toda, Marketing:{R}]`
- _Verificación vitest:_ `test_area_selector_combines_a_whole_area_and_a_loose_folder` — **a crear**

#### Scenario: área completa y carpetas de la misma área son excluyentes

- **GIVEN** `Tecnología` marcada como área completa
- **WHEN** se marca su carpeta `Confidencial`
- **THEN** la entrada de `Tecnología` pasa a carpetas explícitas `{C}` y el área completa queda desmarcada
- _Verificación vitest:_ `test_whole_area_and_its_folders_are_mutually_exclusive` — **a crear**

#### Scenario: desmarcar lo último deja una selección vacía que deshabilita el envío

- **GIVEN** sólo `Tecnología` marcada en una consulta nueva
- **WHEN** se la desmarca
- **THEN** ninguna opción queda seleccionada —tampoco `Todas`—, aparece "Elegí al menos un área" y el
  botón `Enviar` está deshabilitado
- **AND** no se emite ningún `POST /query`
- _Verificación vitest:_ `test_unchecking_the_last_entry_leaves_an_empty_selection_that_disables_send`
  (`querySelection.test.ts` y `ChatPage.test.tsx`) — **a crear**

#### Scenario: sin accesos, solo Todas

- **GIVEN** `area_access: []`
- **WHEN** se abre el selector
- **THEN** hay una única opción, `Todas`
- _Verificación vitest:_ `test_area_selector_with_empty_access_offers_only_todas` — **a crear**

#### Scenario: teclado y cierre

- **GIVEN** el selector abierto con foco en una opción
- **WHEN** se pulsa `Escape`
- **THEN** el panel se cierra y el foco vuelve al disparador
- _Verificación vitest:_ `test_area_selector_escape_closes_and_returns_focus` — **a crear**

---

### Requirement: la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion

La selección armada en una consulta nueva vive en el cliente y no en la URL (P9), así que su
reinicio MUST colgar de la **intención de navegación**, no de un cambio de URL. Cada activación de
`+ Nueva consulta` (sidebar) y de las barras de nueva consulta en proyecto (`SidebarPinnedProjects`,
`PersonalProjectDetailPanel`) MUST dejar la selección en `Todas`, y cada activación de una tarjeta
de inicio MUST dejar la selección en el alcance de esa tarjeta, **aunque la URL de destino sea
idéntica a la actual**: un `<Link>` a la URL vigente no produce cambio de estado, y ése es el defecto
de "Nueva consulta" ya reportado dos veces en este repo. Cada una de esas activaciones MUST abrir un
**borrador nuevo** de consulta, con identidad propia (`draftId`, `design.md` D13), y el panel del
borrador anterior MUST descartarse.

El borrador vive en memoria. Recargar, llegar por marcador o navegar con atrás/adelante a una
pestaña de consulta nueva MUST restaurar sólo el alcance de la URL (el área de entrada, o `Todas`);
las áreas y carpetas sumadas antes de la primera pregunta se pierden (P9, declarado).

#### Scenario: Nueva consulta sobre la misma URL reinicia la selección

- **GIVEN** `/chat?new=1` con `Tecnología` y `Marketing · Confidencial` marcadas y ninguna pregunta enviada
- **WHEN** el usuario activa `+ Nueva consulta`, cuyo destino es la URL actual
- **THEN** el selector muestra `Todas`
- **AND** la siguiente pregunta viaja con `scope_kind: "general"`
- _Verificación vitest:_ `test_new_query_on_the_same_url_resets_the_selection_to_todas` (`ChatPage.test.tsx`) — **a crear**

#### Scenario: una tarjeta de área sobre la misma URL reinicia a su área

- **GIVEN** `/chat?new=1&scope=area&area_id=a-1` con `Marketing` sumada a `Tecnología` (`a-1`)
- **WHEN** el usuario vuelve al inicio y activa la tarjeta `Tecnología`
- **THEN** el selector muestra sólo `Tecnología` y la primera pregunta viaja con `[a-1:toda]`
- _Verificación vitest:_ `test_home_card_resets_the_selection_to_its_area_even_on_the_same_url` — **a crear**

#### Scenario: recargar pierde lo sumado y conserva el área de entrada

- **GIVEN** `/chat?new=1&scope=area&area_id=a-1` con `Marketing` sumada
- **WHEN** la página se recarga
- **THEN** el selector muestra sólo `Tecnología`
- _Verificación vitest:_ `test_reload_restores_only_the_entry_area_from_the_url` — **a crear**

---

### Requirement: la-respuesta-del-primer-turno-no-escribe-la-seleccion-de-otra-pantalla

El `POST /query` del primer turno de una consulta nueva corre un pipeline LLM de segundos. Si cuando
resuelve el usuario ya abrió otra conversación, activó `+ Nueva consulta` o una tarjeta de inicio, o
desmontó la página, su resolución MUST NOT agregar el turno, adoptar el `conversation_id`, escribir
ni reemplazar la selección ni el estado de solo lectura de la pantalla vigente, ni navegar. La
vigencia MUST verificarse **al resolver**, comparando el borrador que emitió la consulta
(`issuing_draft_id`, entrada de la mutación que sólo vive en el cliente, como `collection_id`) con el
borrador **vigente en ese momento** —nunca con un valor capturado en el closure del callback—, y
MUST repetirse a los dos lados del `await` del prefetch de la canonicalización
(`§new-chat-url-is-canonicalized-after-first-answer`). La invalidación de `["conversations"]` MUST
seguir corriendo, así que la conversación igual aparece en el sidebar.

Lo mismo MUST valer para la lectura del detalle de una conversación (propia o recibida) que resuelve
**bloqueada** después de que el usuario navegó a otra: MUST NOT reemplazar la pantalla vigente.

#### Scenario: la respuesta tardía no pisa la selección de la consulta nueva

- **GIVEN** `/chat?new=1` con `[Tecnología:toda]` y una pregunta en vuelo
- **WHEN** el usuario activa `+ Nueva consulta`, marca `Marketing`, y recién entonces la primera mutación resuelve
- **THEN** el selector sigue mostrando `Marketing`, editable, el panel no muestra el turno tardío, y
  la URL no cambia
- **AND** el sidebar sí lista la conversación que creó la consulta tardía
- _Verificación vitest:_ `test_a_late_first_turn_answer_does_not_overwrite_the_new_screen_selection` (`ChatPage.test.tsx`) — **a crear**; mata al mutante que compara contra el closure o quita el `key` del panel

#### Scenario: la respuesta tardía no navega desde otra conversación

- **GIVEN** una pregunta en vuelo desde `/chat?new=1`
- **WHEN** el usuario abre `/chat/c-2` desde el historial antes de que resuelva
- **THEN** al resolver, la ruta sigue siendo `/chat/c-2` y su selector muestra el alcance de `c-2`
- _Verificación vitest:_ `test_a_late_first_turn_answer_does_not_navigate_away_from_another_conversation` — **a crear**

#### Scenario: una lectura bloqueada tardía no reemplaza la pantalla vigente

- **GIVEN** el usuario abre una conversación cuya lectura resolverá bloqueada, y navega a otra antes
- **WHEN** la lectura bloqueada resuelve
- **THEN** la pantalla vigente no muestra el aviso de conversación bloqueada
- _Verificación vitest:_ `test_a_late_blocked_detail_does_not_replace_the_current_screen` — **a crear**

---

### Requirement: el-chat-muestra-los-avisos-de-acceso

`ChatPanel` MUST hacer visibles, sin requerir ninguna interacción, los tres estados de acceso que
produce el backend:

1. **Turno oculto** (`hidden: true`, `conversation-endpoints
   §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`): en su posición de la
   transcripción MUST renderizarse el aviso "Contenido no disponible con tu acceso actual", sin
   pregunta, respuesta, citas ni controles de feedback o reintento.
2. **Conversación bloqueada** (`access_state: "blocked"`): la transcripción MUST reemplazarse por ese
   mismo aviso, aplicado a la conversación entera. MUST NOT mostrarse el estado vacío de conversación
   nueva.
3. **Degradación** (`scope_notice` no nulo, `query-scope-selection
   §revocacion-entre-turnos-degrada-y-avisa`): junto a la respuesta MUST mostrarse un aviso con
   `unavailable_folder_count` y `unavailable_area_count`. Como el aviso no se persiste, sólo
   acompaña a la respuesta recién recibida. El **rechazo** por ninguna parte disponible —el 403 con el
   `type` propio de revocación de alcance— MUST mostrarse con un mensaje propio que lo explique,
   distinto del toast genérico de error, y MUST NOT dejar en la transcripción una fila "Procesando"
   ni un turno vacío con forma de respuesta.

#### Scenario: un turno oculto se rinde como aviso en su lugar

- **GIVEN** un detalle con tres turnos, el del medio oculto
- **WHEN** `ChatPanel` renderiza
- **THEN** el primero y el tercero muestran pregunta y respuesta, y el del medio muestra sólo el aviso
- **AND** el del medio no tiene botón de reintento ni de feedback
- _Verificación vitest:_ `test_a_hidden_turn_renders_the_access_notice_in_place` (`ChatPanel.test.tsx`) — **a crear**

#### Scenario: una conversación bloqueada no se confunde con una vacía

- **GIVEN** un detalle bloqueado
- **WHEN** `ChatPanel` renderiza
- **THEN** aparece el aviso de contenido no disponible y no aparece el estado vacío de consulta nueva
- _Verificación vitest:_ `test_a_blocked_conversation_renders_the_notice_not_the_empty_state` — **a crear**

#### Scenario: la degradación se avisa con su cantidad

- **GIVEN** una respuesta de repregunta con
  `scope_notice: {unavailable_folder_count: 1, unavailable_area_count: 0}`
- **WHEN** se renderiza el turno
- **THEN** junto a la respuesta aparece un aviso que menciona 1 carpeta no disponible
- _Verificación vitest:_ `test_a_degraded_answer_shows_the_unavailable_count` — **a crear**

#### Scenario: el rechazo sin carpetas disponibles tiene mensaje propio

- **GIVEN** una repregunta que el backend rechaza con 403 y el `type` propio de revocación de alcance
- **WHEN** la mutación falla
- **THEN** se muestra el mensaje propio del rechazo, no el toast genérico, y no queda fila "Procesando"
- _Verificación vitest:_ `test_the_no_available_folder_rejection_has_its_own_message` — **a crear**

---

### Requirement: una-conversacion-bloqueada-se-lista-con-su-titulo-y-la-marca-de-no-disponible

Decisión del usuario del 2026-10-02 (`exploration.md`, Q3 de spec/design): una conversación con
`access_state: "blocked"` MUST seguir listada —se puede abrir para ver el aviso, renombrar y borrar—,
y su fila (`ConversationListItem`, en el historial del sidebar y en el detalle de proyecto) MUST
mostrar el **título original** seguido de la marca `(Conversación no disponible)`. Vale igual para
conversaciones propias y recibidas por compartir.

La marca MUST derivarse **sólo** de `access_state` de la propia fila: MUST NOT costar una request y
MUST NOT aparecer con `access_state: "ok"` ni `"partial"`. El servidor devuelve el título sin
modificar (`conversation-endpoints
§listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`); la marca es del cliente. El
menú de acciones de la fila MUST conservarse. El renombrado edita el título original, nunca el texto
de la marca.

**Trade-off aceptado por el usuario, declarado.** El título por defecto se deriva de la primera
pregunta, y esa pregunta puede estar oculta: el título original queda visible aunque la conversación
esté bloqueada. El usuario lo eligió de forma informada frente al título neutro recomendado.

#### Scenario: una fila bloqueada muestra su título y la marca

- **GIVEN** una fila con `title: "Contrato Arcor 2025"` y `access_state: "blocked"`
- **WHEN** la fila renderiza
- **THEN** aparece `Contrato Arcor 2025 (Conversación no disponible)` y el menú de acciones sigue presente
- _Verificación vitest:_ `test_conversation_list_item_marks_a_blocked_conversation_after_its_original_title`
  (`ConversationListItem.test.tsx`) — **a crear**

#### Scenario: una fila parcial o normal no lleva la marca

- **GIVEN** dos filas con el mismo título, una con `access_state: "partial"` y otra con `"ok"`
- **WHEN** las filas renderizan
- **THEN** ninguna muestra `(Conversación no disponible)`
- _Verificación vitest:_ `test_conversation_list_item_does_not_mark_partial_or_ok_conversations` — **a crear**

#### Scenario: una compartida bloqueada lleva la misma marca

- **GIVEN** una fila recibida por compartir con `access_state: "blocked"`
- **WHEN** la fila renderiza
- **THEN** muestra su título original seguido de `(Conversación no disponible)`
- _Verificación vitest:_ `test_conversation_list_item_marks_a_blocked_shared_conversation` — **a crear**

#### Scenario: renombrar una bloqueada edita el título, no la marca

- **GIVEN** una fila bloqueada con título `Contrato Arcor 2025`
- **WHEN** el usuario abre el renombrado
- **THEN** el campo viene precargado con `Contrato Arcor 2025`, sin la marca
- _Verificación vitest:_ `test_renaming_a_blocked_conversation_prefills_the_original_title` — **a crear**

## MODIFIED Requirements

### Requirement: types-api-espeja-contrato-backend-frozen

`types/api.ts` MUST definir las interfaces TypeScript `QueryRequest` y `QueryResponse`
que espejan exactamente los schemas Pydantic frozen del backend. `QueryRequest` MUST
contener `question: string`, el **alcance declarado** —`scope_kind: "general"` o
`scope_kind: "selection"` con `entries: [{area_id: string, sensitivities: string[] | null}]` no
vacío (`query-scope-selection §el-alcance-es-general-o-una-seleccion-de-entradas-por-area`)— y
`top_k?: number`. El tipo MUST ser una unión discriminada por `scope_kind` que vuelva
**irrepresentable** General combinado con entradas, y una entrada MUST tiparse por `area_id` más
`sensitivities` nulo (área completa) o una lista de literales de `AreaAccess.sensitivities`, nunca
por identificador de colección. `QueryRequest` MUST NOT contener `project_id`. `QueryResponse`
MUST contener `answer: string | null`, `sources: QuerySource[]`, `status: string`,
`confidence: number | null` y `scope_notice: {unavailable_folder_count: number,
unavailable_area_count: number} | null`. La interfaz auxiliar `QuerySource` MUST contener al menos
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
(Previously: el scope declarado era `scope_kind?: "area" | "general"` y `area_id?: string`,
requerido si y sólo si `scope_kind === "area"`; `QueryResponse` no traía `scope_notice`. Antes
de eso, `QueryRequest` MUST contener `project_id: string`, `question: string` y `top_k: number`, sin
ninguna cláusula de scope.)

#### Scenario: QueryResponse incluye todos los campos del contrato backend

- **GIVEN** el archivo `types/api.ts` con la interfaz `QueryResponse`
- **WHEN** `tsc --noEmit` se ejecuta sobre el proyecto
- **THEN** exit code 0 (sin errores de tipos)
- **AND** la interfaz contiene `answer: string | null`, `sources: QuerySource[]`,
  `confidence: number | null`, `status: string` y `scope_notice` nullable
- _Verificación:_ `tsc --noEmit` (`npm run typecheck`, gate de CI en `.gitlab/ci/lint.yml`)

#### Scenario: QuerySource contiene source_url y chunk_index

- **GIVEN** un objeto `{ source_url: 's3://bucket/doc.pdf', chunk_index: 2 }` asignado
  a una variable de tipo `QuerySource`
- **WHEN** `tsc --noEmit`
- **THEN** exit code 0 (la asignación es válida — los campos requeridos están presentes)
- _Verificación:_ `tsc --noEmit` (`npm run typecheck`, gate de CI en `.gitlab/ci/lint.yml`)

#### Scenario: QueryRequest declara el alcance y no acepta project_id

Control negativo, y **es la mitad que hace falta**: sin él, una interfaz que agregue el alcance
**y además** deje `project_id` satisface los dos escenarios de arriba exactamente igual que la
correcta.

- **GIVEN** un literal `QueryRequest` con `scope_kind: "general"`, `question` y `project_id`, y otro
  que combina `scope_kind: "general"` con entradas
- **WHEN** `tsc --noEmit` corre sobre `types/api.test-types.ts`
- **THEN** los dos `@ts-expect-error` **se cumplen**, y un literal con `scope_kind: "selection"` y
  `entries: [{area_id: "a-1", sensitivities: null}, {area_id: "a-2", sensitivities: ["confidencial"]}]`
  compila sin error
- _Verificación:_ `tsc --noEmit` sobre `types/api.test-types.ts` (`@ts-expect-error project_id must
  not be a QueryRequest body field`, `@ts-expect-error general cannot carry entries`)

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

### Requirement: use-query-knowledge-mutation-solo-en-lib-api

El hook `useQueryKnowledge` MUST vivir exclusivamente en `lib/api/useQueryKnowledge.ts`. MUST usar
`useMutation` de TanStack Query. MUST hacer un `POST` a `/query`. Para una **consulta nueva**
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
URL base — el `client.ts` prepende `NEXT_PUBLIC_API_URL`. El `top_k` por defecto MUST ser 10
(consistente con el backend schema). MUST exponer `{ mutate, isPending, data, error }`.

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
`lib/api/client.ts` directamente. Si un test de componente tiene que mockear `client.ts`
para que el componente funcione, ese componente violó la frontera — el apply MUST corregirlo.
(Previously: el body era siempre `{ scope_kind, question, top_k: 10, conversation_id }`, más
`area_id` si y solo si `scope_kind === "area"`, y una repregunta MUST viajar con el scope persistido
de la fila. Antes de eso: *"Mientras no exista el selector 'Área de consulta' (PR6a), el hook MUST
enviar `scope_kind: "general"` explícitamente"*, y el body era exactamente las cuatro claves, sin
`area_id`.)

#### Scenario: useQueryKnowledge envía POST /query con el body correcto

- **GIVEN** un mock del cliente HTTP que captura el cuerpo de la request
- **AND** el hook montado con `renderHook(() => useQueryKnowledge())`
- **WHEN** `result.current.mutate({ collection_id: 'p1', question: '¿qué es un acorde?', conversation_id: null })`
- **THEN** la request es un `POST` a `/query` con body
  `{ scope_kind: 'general', question: '¿qué es un acorde?', top_k: 10, conversation_id: null }`
- _Verificación vitest:_ `test_use_query_knowledge_posts_to_query_with_correct_body`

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
- _Verificación vitest:_ `test_query_body_sends_the_selection_as_area_entries` — **a crear**;
  reemplaza a `test_query_body_sends_area_id_when_scope_kind_is_area`, y
  `test_query_body_omits_area_id_for_general_scope_even_if_the_caller_passed_one` se reapunta a
  `test_query_body_omits_entries_for_general_scope_even_if_the_caller_passed_them`

#### Scenario: una repregunta no envía ningún alcance

- **GIVEN** una mutación emitida con `conversation_id: "c-1"` y una selección presente en la entrada
  de la mutación
- **WHEN** la request se resuelve
- **THEN** las claves del body son exactamente `["conversation_id", "question", "top_k"]`
- _Verificación vitest:_ `test_follow_up_body_carries_no_scope` — **a crear**

#### Scenario: el body no lleva ningún id de colección escalar

Par deliberado con el anterior: el primero afirma el valor que SÍ se manda, éste la clave que NO. Sin
él, un `collection_id` dejado al lado de `scope_kind` pasaría igual.

- **GIVEN** el hook montado y una mutación de consulta nueva emitida con `collection_id: 'p1'` y scope General
- **WHEN** la request se resuelve
- **THEN** las claves del body son exactamente
  `["conversation_id", "question", "scope_kind", "top_k"]` — sin `collection_id`
- _Verificación vitest:_ `test_query_body_does_not_carry_a_scalar_collection_id`

#### Scenario: useQueryKnowledge retorna isPending=true durante la request

- **GIVEN** el hook montado y el cliente HTTP bloqueado (Promise pendiente)
- **WHEN** `result.current.mutate({ collection_id: 'p1', question: 'q', conversation_id: null })`
- **THEN** `result.current.isPending === true`
- _Verificación vitest:_ `test_use_query_knowledge_is_pending_during_request`

#### Scenario: ningún componente importa client.ts directamente

- **GIVEN** el grafo de imports del proyecto (verificado con `tsc --noEmit` + análisis estático)
- **WHEN** se busca importaciones de `lib/api/client` en `components/` y `app/`
- **THEN** no se encuentra ninguna (solo `lib/api/useQueryKnowledge.ts` y `lib/api/useCreateSource.ts` importan `client.ts`)
- _Verificación vitest:_ `test_no_component_imports_api_client_directly`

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
`sources: QuerySource[]`, `usage`, `created_at`) y el **turno oculto** (`hidden: true`, `id`,
`turn_index`, `created_at`, y `question`, `answer`, `sources`, `usage`, `confidence` y
`retrieval_agreement` tipados `null`)
(`conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`).
Un literal de turno oculto con contenido MUST NOT compilar.
`QueryRequest` MUST ganar `conversation_id: string | null`; `QueryResponse` MUST ganar
`conversation_id: string` y `message_id: string`. MUST NOT omitir `confidence` ni
`retrieval_agreement` de `ConversationTurn` (el turno persistido emite ambos).

**`project_id` MUST ser `string | null`, no `string | undefined` ni opcional.** El backend lo emite
siempre, con `null` para una conversación no agrupada
(`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
Tipar el campo como opcional haría indistinguibles "no agrupada" de "el servidor no lo mandó", y esa
es exactamente la distinción sobre la que UC-P3 decide si ofrece la acción de quitar.

**`scope_entries` MUST ser un arreglo requerido —vacío en modo General—, y `scope_kind` y
`access_state` MUST ser uniones cerradas, no `string`.** El backend emite el eje siempre
(`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
Declararlo opcional volvería indistinguible "esta conversación es General" de "el servidor no mandó
el campo", y la etiqueta de la fila se decide precisamente sobre esa distinción. Y tipar
`scope_kind` como `string` dejaría pasar cualquier literal: la unión cerrada es lo que hace que el
`switch` de la etiqueta sea exhaustivo en compilación.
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

- GIVEN un literal `ConversationTurn` con `hidden: true` y `answer: "texto"`
- WHEN `tsc --noEmit` corre
- THEN el `@ts-expect-error hidden turn carries no content` se cumple, y un literal con `hidden: true`
  y los campos de contenido en `null` compila
- AND después de discriminar por `hidden === false`, `answer` se tipa `string | null`
- _Verificación:_ `tsc --noEmit` sobre `types/api.test-types.ts`

#### Scenario: el fixture del contrato transporta el agrupador

La mitad de runtime, no redundante con la anterior: `tsc` se borra en compilación, así que sólo un
`in` ejecutado prueba que el **fixture** dejó de espejar la forma vieja de cuatro campos.

- GIVEN el fixture de `Conversation` de `types/api.test-types.ts`
- WHEN se inspecciona en runtime
- THEN `"project_id" in conversation === true`
- _Verificación vitest:_ `types/api.test.ts`, caso
  `Conversation carries the personal project grouping id`

> **El instrumento de los escenarios de forma es el typecheck, NO vitest.** Sus cláusulas `THEN` afirman la forma de una interfaz de TypeScript, y las interfaces se borran en compilación: un test de vitest no puede leerlas en runtime. Las citas anteriores nombraban tres tests de vitest que nunca existieron — no por un olvido, sino porque no podían hacer el trabajo. Este repo no usa `expectTypeOf` ni `assertType` en ninguna parte. Los requirements SÍ están verificados: `tsc --noEmit` corre en cada pipeline. Si alguna vez hace falta afirmar una forma de tipo desde la suite, eso exige adoptar el testeo de tipos de vitest primero, y esa es una decisión aparte.

### Requirement: sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve

Figma V2 (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:610`, frames
`943:23176` y `2395:20846`) pide **una etiqueta de área por fila**, en **dos** pantallas: el historial
del sidebar (sección CONSULTAS) y el detalle de proyecto. `ConversationListItem` MUST renderizarla.

**La etiqueta MUST derivarse de los campos de la propia fila.** `Conversation` transporta el eje de
alcance con el `area_name` de cada entrada
(`§types-api-includes-conversation-and-query-identity-fields`,
`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`), así
que la regla es total y no necesita ninguna resolución externa (P7):

| Alcance de la fila | Etiqueta |
|---|---|
| General | el literal **`Todas`** |
| una entrada de área completa | el `area_name` de la entrada, tal cual viene |
| una entrada de carpetas explícitas | `{area_name} · {carpetas}`, con `publico_interno`, `restringido` y `confidencial` rotuladas `Público interno`, `Restringido` y `Confidencial`, en ese orden y separadas por `, ` (ej. `Customer Success · Confidencial`) |
| dos o más entradas | el `area_name` de la **primera** entrada en el orden persistido, seguido de ` + {N-1}` (ej. `Tecnología + 2`) |

La etiqueta la arma una función pura del cliente (`scopeLabel`, `design.md` D12) a partir de
`scope_kind` y `scope_entries`. Con dos o más entradas, el detalle completo —la etiqueta de cada
entrada, una por línea— MUST estar disponible en un tooltip de la fila y en el selector de solo
lectura del encabezado (`§selector-area-de-consulta-en-una-conversacion-existente`). Una fila con
`access_state: "blocked"` agrega además la marca de
`§una-conversacion-bloqueada-se-lista-con-su-titulo-y-la-marca-de-no-disponible` junto al título; la
etiqueta de alcance no cambia.

**`Todas` MUST ser la etiqueta del modo General en la fila, y `General` MUST NOT usarse como
etiqueta de fila.** Decisión del usuario del 2026-10-01 (`rebrand-tekiio-ui`): la UI del chat sigue
al frame de Figma, que rotula esa fila `Todas`, y se aparta a sabiendas del §6.5.5 del documento de
requerimientos (`:610`), que fija que el modo se llama **General**. El modo sigue llamándose General
en el dominio, en la API (`scope_kind: "general"`) y en la tarjeta de inicio; solo cambia el rótulo
de la fila y del selector "Área de consulta" (`§selector-area-de-consulta-multiseleccion`), que MUST
usar las mismas reglas para que el historial y el selector no nombren distinto el mismo alcance.

**Cero requests para rotular.** El nombre de cada área ya viene resuelto en el payload del listado,
así que la etiqueta MUST NOT costar ninguna petición: ni una por fila, ni una por pantalla. El cliente
MUST NOT intentar resolver un `area_id` contra `GET /areas` — está gateado contra un permiso de Admin
(`api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas`) y el sidebar lo usa todo
usuario, así que ese camino da 403 para un Miembro.

**El `project_id` sigue sin ser el eje del área.** El proyecto personal es un agrupador del usuario;
el área es un eje de acceso al contenido. Una conversación puede estar agrupada sin área y un
proyecto puede cruzar áreas
(`personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible`). La etiqueta de área
MUST NOT derivarse del `project_id`, MUST NOT derivarse del proyecto activo del cliente (sería la
fila mentirosa que Addendum 2 rechaza) y MUST NOT caer a un valor por defecto cuando la fila es
General: la respuesta correcta es `Todas`, no el nombre de un área.

**El nombre del proyecto es una etiqueta SEPARADA, y sí se resuelve en el cliente.** La fila del
sidebar muestra `área · 📁 proyecto`. El nombre del proyecto MUST resolverse contra el catálogo de
proyectos personales que el cliente ya carga —completo **por construcción**, porque los proyectos
personales son del propio usuario—, indexado por el `project_id` de la fila. MUST NOT mostrarse el
nombre del proyecto **en lugar** de la etiqueta de área.
(Previously: la etiqueta era `Todas` para General o el `area_name` de la fila para su única área;
no existían las formas de carpetas explícitas ni de varias entradas. Antes, la fila General se
rotulaba **`General`** y `Todas` MUST NOT usarse, por el §6.5.5 del documento de requerimientos; y
antes de eso se llamaba `sidebar-area-label-requires-a-contract-that-today-does-not-exist` y prohibía
toda etiqueta de área.)

#### Scenario: una fila de área completa muestra su area_name

- **GIVEN** una fila con una sola entrada de área completa y `area_name: "Service Delivery Management"`
- **WHEN** la fila renderiza
- **THEN** aparece el texto `Service Delivery Management`
- _Verificación vitest:_ `test_conversation_list_item_renders_the_area_name_from_the_row` — test
  EXISTENTE, **fixture modificado** (la fila lleva una entrada)

#### Scenario: una fila de carpetas explícitas muestra área y carpetas

- **GIVEN** una fila con una entrada de `Customer Success` limitada a `{R, C}`
- **WHEN** la fila renderiza
- **THEN** aparece exactamente `Customer Success · Restringido, Confidencial`
- _Verificación vitest:_ `test_conversation_list_item_labels_explicit_folders_with_area_and_folder_names` — **a crear**

#### Scenario: una fila de varias entradas muestra la primera más el contador

- **GIVEN** una fila con `[Tecnología:toda, Marketing:{C}, Ventas:toda]` en ese orden persistido
- **WHEN** la fila renderiza
- **THEN** aparece `Tecnología + 2`
- **AND** el tooltip de la fila lista `Tecnología`, `Marketing · Confidencial` y `Ventas`
- _Verificación vitest:_ `test_conversation_list_item_labels_several_entries_as_first_plus_count` — **a crear**

#### Scenario: una fila General muestra `Todas`, nunca `General`

- **GIVEN** una fila General, sin entradas
- **WHEN** la fila renderiza
- **THEN** aparece el texto `Todas`
- **AND** **no** aparece el texto `General`
- **AND** no aparece ningún nombre de área ni una etiqueta vacía
- _Verificación vitest:_ `test_conversation_list_item_labels_general_scope_as_todas` — test EXISTENTE

#### Scenario: la etiqueta no se fabrica desde el project_id ni desde el proyecto activo

Control negativo de la regla: una implementación que rotule con el proyecto pasa los escenarios
de arriba en cuanto el `area_name` coincida, así que hace falta una fila donde los dos ejes difieran.

- **GIVEN** una fila General con `project_id: "p-1"`, un proyecto `p-1` llamado `Arcor`
  en la caché del cliente, y un proyecto activo distinto en el store
- **WHEN** la fila renderiza
- **THEN** la etiqueta de área es `Todas`
- **AND** `Arcor` aparece **sólo** como etiqueta de proyecto, nunca como etiqueta de área
- **AND** el nombre del proyecto activo no aparece en la fila
- _Verificación vitest:_ `test_conversation_list_item_does_not_derive_an_area_label_from_project_id`
  — test EXISTENTE

#### Scenario: el historial no dispara una request por fila

- **GIVEN** un historial resuelto con veinte conversaciones, con alcances distintos entre ellas
- **WHEN** el sidebar renderiza
- **THEN** `apiClient` fue llamado una sola vez para el historial, y ninguna vez por fila
- _Verificación vitest:_ `test_sidebar_history_does_not_fetch_per_row`

#### Scenario: y las veinte filas están rotuladas

Control positivo del anterior, y **es la mitad que hace falta**: una pantalla que no pide nada
satisface "ninguna request por fila" trivialmente, incluida una que no renderice ninguna etiqueta.

- **GIVEN** el mismo historial de veinte conversaciones con alcances distintos
- **WHEN** el sidebar renderiza
- **THEN** las veinte filas muestran una etiqueta no vacía
- **AND** cada etiqueta es la que fija la tabla de arriba para el alcance de su propia fila
- _Verificación vitest:_ `test_sidebar_history_labels_every_row_from_its_own_payload` — **a crear**

#### Scenario: el historial y el selector rotulan igual el mismo alcance

- **GIVEN** una conversación General y otra con `[Tecnología:toda, Marketing:{C}]`, abiertas en
  `/chat/{id}` y listadas en el historial
- **WHEN** se renderizan la fila y el selector "Área de consulta" de cada una
- **THEN** la General muestra `Todas` en los dos y la otra `Tecnología + 1` en los dos
- _Verificación vitest:_ `test_history_row_and_area_selector_share_the_same_label` — **a crear**;
  reemplaza a `test_history_row_and_area_selector_share_the_todas_label`

### Requirement: selector-area-de-consulta-en-una-consulta-nueva

En una consulta nueva (`/chat?new=1`, sin conversación adoptada), el valor inicial del selector MUST
ser el alcance que resuelve `resolveScopeFromUrl`: el área de la tarjeta de inicio como **una**
entrada de área completa, o `Todas` —General— si la URL no declara uno válido (P9). Antes de la
primera pregunta el usuario MAY sumar o quitar áreas y carpetas en el selector
(`§selector-area-de-consulta-multiseleccion`); esos cambios MUST NOT escribirse en la URL, que sigue
llevando solo el área de entrada (`?scope=area&area_id=` o `?scope=general`) y conserva `new=1` y
cualquier `attach_project_id`. La primera pregunta MUST viajar con la selección vigente en el
selector. Mientras haya una consulta en vuelo, el selector MUST NOT poder cambiarse. Si la URL nombra
un `area_id` que no está en `area_access`, el selector MUST NOT rotularlo como `Todas`: MUST mostrar
un rótulo neutro de área no disponible, y la consulta conserva el comportamiento vigente (403 del
servidor, toast genérico).
(Previously: elegir otra opción MUST reemplazar en la URL `scope`/`area_id`, de modo que la URL
fuera la única fuente del scope preseleccionado; el selector era de selección única.)

#### Scenario: la tarjeta de área llega preseleccionada

- **GIVEN** `/chat?new=1&scope=area&area_id=a-1` con `a-1` = `Tecnología` en `area_access`
- **WHEN** la página renderiza
- **THEN** el selector muestra `Tecnología`, como una entrada de área completa
- _Verificación vitest:_ `test_area_selector_reflects_the_scope_from_the_home_card_url` (`ChatPage.test.tsx`) — **a crear**

#### Scenario: sumar áreas antes de preguntar no toca la URL y la primera pregunta las usa

- **GIVEN** `/chat?new=1&scope=area&area_id=a-1`
- **WHEN** el usuario suma `Marketing` (`a-2`) con la carpeta `Confidencial` y luego envía una pregunta
- **THEN** la URL sigue siendo `/chat?new=1&scope=area&area_id=a-1` hasta la canonicalización
- **AND** el `POST /query` lleva `[a-1:toda, a-2:{C}]`
- _Verificación vitest:_ `test_adding_areas_on_a_new_chat_keeps_the_url_and_scopes_the_first_query` — **a crear**;
  reemplaza a `test_choosing_an_area_on_a_new_chat_rewrites_url_and_scopes_the_first_query`

#### Scenario: con una consulta en vuelo, el selector no cambia

- **GIVEN** una consulta nueva con `isPending=true`
- **WHEN** se intenta abrir el selector
- **THEN** el disparador está deshabilitado y la selección no cambia
- _Verificación vitest:_ `test_area_selector_is_disabled_while_a_query_is_in_flight` — **a crear**

#### Scenario: un area_id fuera de area_access no se rotula como Todas

- **GIVEN** `/chat?new=1&scope=area&area_id=a-9`, con `a-9` ausente de `area_access`
- **WHEN** la página renderiza
- **THEN** el selector no muestra `Todas` como valor elegido
- _Verificación vitest:_ `test_area_selector_does_not_label_an_unknown_area_as_todas` — **a crear**

### Requirement: selector-area-de-consulta-en-una-conversacion-existente

En una conversación existente (`/chat/{id}`, o `/chat` reanudando la última), el selector MUST
mostrar el alcance **persistido** de la conversación, leído de `detail.scope` (`conversation-endpoints
§detalle-de-conversacion-con-turnos-acotados-por-limit`), con el valor en color Outline, y MUST ser de
**solo lectura** (P5, `AreaFolderScopeSelector` en modo `readOnly`): MUST permitir abrir el panel
para ver el detalle completo de la selección —cada entrada con su área y, si corresponde, sus
carpetas—, y MUST NOT permitir marcar ni desmarcar ninguna opción. El alcance de una conversación
existente no se puede modificar desde el cliente; para otro alcance el usuario abre
`+ Nueva consulta`. El panel de solo lectura MUST marcar como no disponibles las entradas con
`available: false`, y MUST NOT mostrar una entrada no disponible como `Todas`.

Si el alcance es una selección y **ninguna** entrada tiene `available: true`, el composer MUST
deshabilitarse con el mensaje claro de P4 (la repregunta sería rechazada); con al menos una
disponible, o en General, MUST quedar habilitado. Mientras la fila de la conversación no se resolvió,
el envío MUST seguir bloqueado (comportamiento vigente de `isConversationScopeUnresolved`). Ninguna
pregunta de seguimiento MUST enviar alcance (`§use-query-knowledge-mutation-solo-en-lib-api`).
(Previously: el selector era editable en una conversación existente; elegir una opción **distinta**
MUST abrir una conversación nueva navegando a `/chat?new=1&scope=…` sin modificar la actual, elegir
la vigente MUST NOT navegar, y toda pregunta de seguimiento MUST viajar con el scope persistido.)

#### Scenario: el selector muestra el alcance persistido

- **GIVEN** `/chat/c-1`, una conversación persistida con `[a-1:toda, a-2:{C}]`
- **WHEN** la página renderiza
- **THEN** el selector muestra `Tecnología + 1`, aunque la URL no tenga parámetro `scope`
- **AND** al abrirlo lista `Tecnología` y `Marketing · Confidencial`
- _Verificación vitest:_ `test_area_selector_shows_the_persisted_scope_of_an_existing_conversation` — **a crear**

#### Scenario: el selector de una conversación existente es de solo lectura

- **GIVEN** `/chat/c-1` con alcance `Tecnología`
- **WHEN** el usuario abre el selector e intenta marcar `Marketing`
- **THEN** la selección no cambia, la ruta sigue siendo `/chat/c-1` y no se emite ningún `POST /query`
- **AND** las opciones exponen `aria-disabled="true"`
- _Verificación vitest:_ `test_area_selector_is_read_only_in_an_existing_conversation` — **a crear**;
  reemplaza a `test_changing_area_in_an_existing_conversation_starts_a_new_one` y a
  `test_choosing_the_current_area_does_not_navigate`

#### Scenario: un seguimiento no envía alcance

- **GIVEN** `/chat/c-1` persistida como General
- **WHEN** el usuario envía una pregunta de seguimiento
- **THEN** el body lleva `conversation_id: "c-1"` y ningún campo de alcance
- _Verificación vitest:_ `test_follow_up_in_existing_conversation_sends_no_scope` — **a crear**;
  reemplaza a `test_follow_up_in_existing_conversation_uses_persisted_scope`

#### Scenario: una entrada no disponible se marca como tal

- **GIVEN** `/chat/c-1` con `detail.scope.entries` = `Tecnología` (`available: true`) y `Marketing`
  (`available: false`)
- **WHEN** se abre el selector
- **THEN** `Marketing` aparece marcada como no disponible, ninguna opción elegida dice `Todas`, y el
  composer está habilitado
- _Verificación vitest:_ `test_read_only_selector_marks_unavailable_entries_from_the_detail` — **a crear**

#### Scenario: sin ninguna entrada disponible el composer se deshabilita

- **GIVEN** `/chat/c-1` con una selección cuyas dos entradas traen `available: false`
- **WHEN** la página renderiza
- **THEN** el composer está deshabilitado y se muestra el mensaje de P4; no se puede emitir `POST /query`
- **AND** con una conversación General el composer está habilitado aunque `access_state` sea `"blocked"`
- _Verificación vitest:_ `test_composer_is_disabled_when_no_scope_entry_is_available` — **a crear**

### Requirement: el-chat-no-ofrece-ningun-control-de-coleccion

`app/(app)/chat/page.tsx` y `app/(app)/chat/[conversationId]/page.tsx` **MUST NOT** renderizar
ningún control ni rótulo de colección: ni un selector (`<select>`/combobox) ni el texto
"Colección: {nombre}" que se mostraba con una sola colección. La barra superior del chat
(`ChatScopeBar`) **MUST** contener sólo el selector "Área de consulta"
(`§selector-area-de-consulta-multiseleccion`). Las carpetas que ese selector ofrece dentro de cada
área se identifican por **sensibilidad** (`Público interno`, `Restringido`, `Confidencial`) y salen de
`claims.area_access`: MUST NOT rotularse con el nombre de una colección, MUST NOT identificarse por un
id de colección y MUST NOT ser un control de colección separado del selector de área.

Las dos rutas **MUST NOT** escribir la colección activa (`collectionStore.setActiveCollectionId`):
ni por elección del usuario ni por autoselección de la primera colección. **MAY** leer
`activeCollectionId` como identidad de cliente del contexto emisor de una consulta
(`§new-chat-url-is-canonicalized-after-first-answer`); ese valor no viaja en el body de `/query`
(`§use-query-knowledge-mutation-solo-en-lib-api`).

Las dos rutas **MUST NOT** llamar `GET /collections` para el chat: no queda nada en pantalla que
dependa de esa lista.

**Por qué.** El selector "Colección" del chat no afectaba la recuperación: `collection_id` nunca salía del cliente (`apps/frontend/lib/api/useQueryKnowledge.ts:70-71`) y `POST /query` recibía sólo `scope_kind` + `area_id`. Decisión del usuario, 2026-10-01: se **retiró** el control. El filtrado por carpeta que ese control aparentaba hacer llega con `consulta-multi-area-coleccion` **dentro** del selector de área, expresado por pares `(área, sensibilidad)` (D7), no como un control de colección.
(Previously: el párrafo "Por qué" diferia el filtrado por área + múltiples colecciones a "un cambio
Grande junto con la selección de varias áreas" —es éste—, y el requirement citaba
`§selector-area-de-consulta-single-select`.)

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

#### Scenario: las carpetas del selector no son nombres ni ids de colección

- **GIVEN** colecciones cuyos nombres difieren de los rótulos de sensibilidad
- **WHEN** se abre el selector y se emite una consulta con una carpeta suelta
- **THEN** las carpetas se rotulan por sensibilidad, ningún nombre de colección aparece en pantalla, y
  el body no lleva ningún id de colección
- _Verificación vitest:_ `test_selector_folders_are_sensitivities_not_collection_names_or_ids` — **a crear**

## REMOVED Requirements

### Requirement: selector-area-de-consulta-single-select

(Reason: P8/P6 — el selector pasa a selección múltiple de áreas y carpetas con `Todas` excluyente;
"MUST NOT permitir más de una opción elegida" y "`role="listbox"` **sin** `aria-multiselectable`"
pasan a ser falsos.)
(Migration: lo reemplaza `selector-area-de-consulta-multiseleccion` (ADDED arriba), que conserva el
rótulo, el orden de `area_access`, la exclusión de `General` como rótulo, la prohibición de
`GET /areas`, el caso de `area_access` vacío, el teclado y el estilo. Tests:
`test_area_selector_lists_todas_plus_granted_areas_only` se reapunta a
`test_area_selector_lists_todas_plus_granted_areas_and_enabled_folders_only`;
`test_area_selector_is_single_select` se borra y lo reemplaza
`test_area_selector_combines_a_whole_area_and_a_loose_folder`;
`test_area_selector_todas_maps_to_general_scope_both_ways` se reapunta a
`test_area_selector_todas_is_exclusive_both_ways`; los tests nuevos viven en
`AreaFolderScopeSelector.test.tsx`. `components/molecules/AreaScopeSelector.tsx` y su test se borran
(`design.md` D12). Citas en código a actualizar en el mismo commit (nota de tarea para apply):
`components/organisms/ChatScopeBar.tsx:15`, `tests/unit/ChatPage.test.tsx:1022`,
`tests/unit/messages/rebrand-copy.test.ts:8`.)
