# Delta for support-agent-answer-experience

Base: `openspec/specs/support-agent-answer-experience/spec.md`. Fuente: brief del orquestador del
2026-10-07 (carril Chico). El escenario decía "N fuentes en `msg.response.sources`" y "lista
exactamente esas N fuentes": con N = elementos de `sources` (fragmentos) y el panel listando grupos
por documento, la frase solo era cierta con un fragmento por documento. Ahora N = documentos
(`chat-query §el-pill-de-fuentes-cuenta-documentos`).

Su verificador, además, no ejercitaba el pill real: el `Harness` de `SourcesDrawer.test.tsx:45-54`
arma su propio botón con `sources.length`. Se agrega un verificador con `MessageBubble` real.

## MODIFIED Requirements

### Requirement: answer-sources-drawer-opens-without-new-fetch

La affordance "Fundamentado en N fuentes ›" (pill existente en `MessageBubble`, extendida) MUST
abrir un drawer (`1873:18764`, reusando `components/ui/sheet.tsx`) que liste únicamente las
fuentes de ESA respuesta, leyendo `msg.response.sources` ya presente en memoria — MUST NOT
disparar ningún fetch nuevo. N es la cantidad de documentos (grupos por `source_url`), y el drawer
MUST listar exactamente N grupos, con todos los fragmentos de la respuesta repartidos entre ellos.
El drawer MUST tener título "Fuentes", el subtítulo capturado
("Estos son los fragmentos que la IA utilizó para construir la respuesta") y un botón de cierre.

(Previously, `paralelo-retrieval-y-conteo-fuentes`: N era la cantidad de elementos de
`msg.response.sources` —fragmentos— y el drawer "listaba exactamente esas N fuentes", lo que solo
coincidía con un fragmento por documento.)

#### Scenario: la affordance abre el drawer con las fuentes de esa respuesta

- **GIVEN** un mensaje respondido con fuentes de N documentos en `msg.response.sources`
- **WHEN** el usuario hace click en "Fundamentado en N fuentes ›"
- **THEN** el drawer abre y lista exactamente esos N grupos, sin ninguna llamada de red nueva
- _Verificación vitest:_ `test_fundamentado_affordance_opens_drawer_with_current_answer_sources_no_fetch`

#### Scenario: con varios fragmentos por documento, el pill y el drawer dan el mismo N

- **GIVEN** un `MessageBubble` real con `onOpenSources` que abre un `SourcesDrawer` con las mismas `sources`: 7 fragmentos de 3 documentos (3+3+1)
- **WHEN** el usuario hace click en el pill
- **THEN** el pill dice "Fundamentado en 3 fuentes", el drawer muestra 3 `source-group` y sus metadatos dicen "3 fragmentos", "3 fragmentos", "1 fragmento"
- _Verificación vitest:_ `test_pill_and_drawer_agree_on_document_count_with_several_fragments_per_document` (`SourcesDrawer.test.tsx`) — **a crear**

#### Scenario: el drawer cierra con el botón X o Escape

- **GIVEN** el drawer abierto
- **WHEN** el usuario presiona Escape o el botón de cierre
- **THEN** el drawer se cierra y el foco vuelve al control que lo abrió
- _Verificación vitest:_ `test_source_drawer_closes_on_escape_or_close_button_and_returns_focus`

> **Decisión de reuso registrada al archivar.** `SourcesDrawer` reusa `groupSources`/
> `SourceGroupList` con la prop aditiva `showHeading={false}` en vez de construir una card
> paralela: la lógica de deduplicación ya vivía ahí y una segunda implementación habría violado
> el criterio de no-código-muerto del proyecto. `ChatPanel` monta **un único** `SourcesDrawer` en
> su raíz, con estado `openSourcesForMessageId: number | null`. La supresión del rótulo quedó
> cubierta por `RELI-005`: la aserción original del drawer (`getByText("Fuentes")`) pasaba
> idéntica con `showHeading` en `true` o en `false`, así que no guardaba nada.
