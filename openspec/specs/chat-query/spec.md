# Spec: chat-query

> **Capability:** `chat-query`
> **Origen:** `openspec/changes/bloque-6-frontend/specs/chat-query/spec.md` — fuente original de
> esta capability; su único bloque de operación era `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-6-frontend`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD — frontend)` (antes de los requirements)
>
> **Segundo change que modificó esta capability:**
> `openspec/changes/tabular-aggregation-guard/specs/chat-query/spec.md`, archivado el
> 2026-08-18. Agregó el requirement `aggregate-refusal-renderiza-rechazo-con-badge-neutral`
> (nuevo) y modificó `confidence-badge-mapea-float-a-color-y-label` (relabel: el badge ya no
> dice "Alta/Media/Baja confianza" sino que nombra acuerdo de retrieval/búsqueda; umbrales
> numéricos y mapeo de color sin cambios). Pre-existing debt registrada: `ConfidenceBadge` no
> lee `useTranslations`, sigue con copy hardcodeado. Ver
> `sdd/tabular-aggregation-guard/archive-report` (Engram) para evidencia completa.
>
> **Tercer change que modificó esta capability:**
> `openspec/changes/figma-support-agent-migration/specs/chat-query/spec.md` (lote #2a de la
> migración Figma), archivado el 2026-08-20. Agregó 6 requirements
> (`chat-route-single-column-without-two-pane-layout`,
> `chat-composer-adopts-textfield-primitive`,
> `composer-submit-disabled-while-question-is-empty`,
> `user-question-bubble-uses-accent-token-pair`,
> `new-chat-button-retained-as-documented-transitional-deviation` (renombrado después por
> `figma-conversation-domain` a `new-chat-button-detaches-conversation-transitional-deviation`),
> `e2e-regression-gate-against-pre-change-control`) y modificó `spinner-durante-loading` (la
> burbuja "Procesando" de `ChatPanel` adopta el átomo `Spinner`, y se fija el invariante de un
> único `role="status"` simultáneo mientras `isPending`). Ver
> `sdd/figma-support-agent-migration/archive-report` (Engram) para evidencia completa.
>
> **Cuarto change que modificó esta capability:**
> `openspec/changes/figma-conversation-chrome/specs/chat-query/spec.md` (slice (a) de la
> migración Figma — diálogos y navegación de conversaciones), archivado el 2026-08-21. REMOVIÓ
> `new-chat-button-detaches-conversation-transitional-deviation` (razón: la slice (b) había
> añadido el botón "＋ Nuevo chat" como desviación transitoria hasta que el sidebar tuviera su
> equivalente "Nueva consulta"; esta slice ship esa acción de sidebar, cerrando la condición
> transitoria) — anotado en este preamble para preservar la historia (la línea anterior ya
> registraba su adición y rename; esta nota registra su remoción). Agregó 5 requirements
> (`conversation-route-intent-resolves-panel-state`,
> `chat-composer-drops-new-chat-button`,
> `use-conversations-list-hook-for-sidebar`,
> `use-rename-conversation-hook-commits-title-patch`,
> `conversation-mutations-invalidate-sidebar-list-query`) y modificó
> `chat-route-single-column-without-two-pane-layout` (amplía scope de una a dos rutas),
> `e2e-mock-backend-stubs-conversation-routes` (agrega stub PATCH), y
> `e2e-flujo-chat-completo-analyst` (especifica que QueryResponse porta conversation_id y
> message_id). Ver `sdd/figma-conversation-chrome/archive-report` (Engram) para evidencia
> completa.
>
> **Quinto change que modificó esta capability:**
> `openspec/changes/chat-url-canonicalization/specs/chat-query/spec.md`, archivado el
> 2026-09-02. Modificó `conversation-route-intent-resolves-panel-state` (retira el texto
> normativo que declaraba el URL de una pestaña `?new=1` como no-canonicalizable y su scenario
> de recarga que lo verificaba; el URL ahora MUST pasar a `/chat/{id}` tras la primera respuesta,
> per el nuevo requirement) y agregó `new-chat-url-is-canonicalized-after-first-answer`
> (canonicalización acotada a `?new=1`, prefetch de turnos antes de `router.replace`,
> degradación si el prefetch falla, y guardas contra desmontaje de página o cambio de proyecto a
> mitad de consulta). Ver `sdd/chat-url-canonicalization/archive-report` (Engram) para evidencia
> completa.
>
> **Nota de staleness detectada al archivar el lote #2a (no la resuelve este merge).** El lote
> #2a eliminó `components/molecules/SourceCitation.tsx` y su test —código muerto heredado del
> baseline, sin consumidores de producción— pero su delta NO declaró `MODIFIED` ni `REMOVED`
> sobre `render-answer-y-sources-como-citaciones`, que sigue abajo describiendo ese componente
> por nombre. Estado real del árbol entregado: `MessageBubble` renderiza las citas inline con su
> propio `CitationChip` interno, y las fuentes completas de la respuesta viven en el drawer
> especificado por `support-agent-answer-experience`
> (`answer-sources-drawer-opens-without-new-fetch`). El requirement se conserva literal porque
> el delta no autorizó tocarlo; reconciliarlo requiere un delta propio. Registrado como ítem
> abierto en `sdd/figma-support-agent-migration/archive-report`.

| Campo | Valor |
|-------|-------|
| Capability | `chat-query` |
| Change | `bloque-6-frontend` |
| Tarea roadmap | B6.3 |
| Trazabilidad proposal | §What Changes F2 "Chat UI (B6.3) — el núcleo"; §Decisiones AD-B6-1 (stack), AD-B6-4 (RBAC doble defensa), AD-B6-5 (type-safety), AD-B6-7 (sin streaming MVP); §Riesgos R1 (refresh/401), R6 (token storage XSS) |
| Decisiones resueltas | AD-B6-1 (Next.js 14 App Router + Zustand + TanStack Query + Vitest/RTL + Playwright); AD-B6-4 (viewer ve la UI pero tiene READ — useCan oculta WRITE controls, no OCULTA el chat en sí); AD-B6-5 (tipos TS en types/api.ts espejan QueryRequest/QueryResponse frozen); AD-B6-7 (sin streaming — /query responde completo, loading con Spinner); D-frontera (solo lib/api/ hace POST, componentes son puros); D-confidence-cero (confidence===0.0 y sources===[] renderiza el answer del backend + badge gris, NO oculta la respuesta); D-project-selector (project_ids vienen de claims, se persisten en projectStore) |
| ADR relacionados | ADR-031 (stack frontend — por emitir al gate B6); AD-B6-1; AD-B6-4; AD-B6-5; AD-B6-7 |
| Archivos afectados | `apps/frontend/app/(app)/chat/page.tsx`; `apps/frontend/components/atoms/ConfidenceBadge.tsx`; `apps/frontend/components/atoms/Spinner.tsx`; `apps/frontend/components/molecules/MessageBubble.tsx`; `apps/frontend/components/molecules/SourceCitation.tsx`; `apps/frontend/components/molecules/ProjectSelector.tsx`; `apps/frontend/components/organisms/ChatPanel.tsx`; `apps/frontend/components/organisms/ChatComposer.tsx`; `apps/frontend/lib/api/useQueryKnowledge.ts` (`useQueryKnowledge`); `apps/frontend/types/api.ts` (`QueryRequest`, `QueryResponse`); `apps/frontend/stores/projectStore.ts` |
| Depende de | B6.1 (scaffold: Next.js 14, Vitest+RTL, Playwright, TailwindCSS, shadcn/ui, TypeScript strict configurados); B6.2 (AuthProvider + authStore: claims.project_ids disponibles, Bearer adjuntado por client.ts); B5 (POST /query con answer/sources/confidence/status reales); B3 (contrato HTTP frozen: QueryRequest/QueryResponse, RFC 7807 errors) |
| Habilita | B6.4 (sources-management — comparte project selector y useCan); B6.6 (E2E Playwright — flujo chat es el escenario central); B7 (OTel del frontend — traza desde el submit) |
| Modo testing | **Strict TDD — Vitest + React Testing Library (unit); Playwright (E2E)**. Tests unit: componentes puros con props mockeados; hooks con `useQueryKnowledge` mockeado via `vi.mock`. Tests E2E: contra backend de test + mock OIDC. |

---

## Nota de testing (Strict TDD — frontend)

Esta capability es el núcleo del producto visible. Los tests DEBEN:

- **Existir y fallar (RED)** antes de que el componente o hook exista; la implementación
  los hace pasar (GREEN). El ciclo RED → GREEN → REFACTOR se aplica a cada componente,
  hook y función utilitaria.
- **Unit (Vitest + RTL)**: los componentes reciben props directamente — NO se mockea el
  store ni la red dentro de un componente puro. `useQueryKnowledge` se mockea con
  `vi.mock('../../lib/api/hooks')` para los tests de `ChatPanel`/`ChatComposer`. El
  `ConfidenceBadge` es puro (recibe `confidence: number | null`) — se prueba con
  `render(<ConfidenceBadge confidence={0.82} />)` sin ningún mock. La regla es: si un
  test necesita mockear el store para renderizar un componente, ese componente rompió la
  frontera arquitectónica (componente PURO = props in, events out).
- **`useQueryKnowledge`**: hook de TanStack Query (`useMutation`). El test unit mockea
  `lib/api/client.ts` (el fetch real) con `vi.mock`, no TanStack internamente. Verifica
  que el hook llama `POST /query` con el body correcto y que mapea la respuesta al tipo
  `QueryResponse`.
- **E2E (Playwright)**: flujo completo → login mock OIDC → seleccionar proyecto → escribir
  pregunta → submit → esperar respuesta → verificar `MessageBubble` con answer + al menos
  una tarjeta enlazada de fuente (producida por `SourceGroupList` o accesible vía el pill
  "Fundamentado en N fuentes" que abre el drawer) + `ConfidenceBadge` visible.
- **NEVER** llamar a la API real de Anthropic ni al Keycloak de producción en los tests.
- **NEVER** hacer `fetch` directo dentro de un componente — si el test de un componente
  necesita interceptar red, ese componente ya violó la frontera. El componente es puro;
  el hook está en `lib/api/`.

Coverage objetivo: ≥ 80% en `components/` y `lib/api/useQueryKnowledge.ts` (gate de DONE B6.11).

Runners:
```
npm run test -- --coverage                  # Vitest unit
npm run test:e2e -- --project=chat          # Playwright E2E
```

---

## Requirements

### Requirement: types-api-espeja-contrato-backend-frozen

`types/api.ts` MUST definir las interfaces TypeScript `QueryRequest` y `QueryResponse`
que espejan exactamente los schemas Pydantic frozen del backend. `QueryRequest` MUST
contener `project_id: string`, `question: string` y `top_k: number`. `QueryResponse`
MUST contener `answer: string | null`, `sources: QuerySource[]`, `status: string` y
`confidence: number | null`. La interfaz auxiliar `QuerySource` MUST contener al menos
`source_url: string` y `chunk_index: number` (D-citas del backend). `ProblemDetail`
(RFC 7807) MUST también definirse en `types/api.ts` con al menos `type: string`,
`title: string`, `status: number` y `detail: string`.

MUST NOT inventar campos que no existan en el schema Pydantic frozen (por ejemplo, NO
agregar `org_id` a `QueryResponse` — el backend no lo expone). MUST NOT omitir `confidence`
ni `sources`. TypeScript `strict` MUST estar habilitado; el typecheck (`tsc --noEmit`)
MUST pasar sin errores sobre este archivo.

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

> **El instrumento de estos escenarios es el typecheck, NO vitest.** Sus cláusulas `THEN` afirman la forma de una interfaz de TypeScript, y las interfaces se borran en compilación: un test de vitest no puede leerlas en runtime. Las citas anteriores nombraban tres tests de vitest que nunca existieron — no por un olvido, sino porque no podían hacer el trabajo. Este repo no usa `expectTypeOf` ni `assertType` en ninguna parte. Los requirements SÍ están verificados: `tsc --noEmit` corre en cada pipeline. Si alguna vez hace falta afirmar una forma de tipo desde la suite, eso exige adoptar el testeo de tipos de vitest primero, y esa es una decisión aparte.


---

### Requirement: project-selector-populado-desde-claims

El componente `ProjectSelector` MUST ser puro: recibe `projectIds: string[]`,
`activeProjectId: string | null` y `onSelect: (id: string) => void` por props. MUST NOT
leer el store ni hacer fetch internamente. La página `chat/page.tsx` (client component)
MUST leer `claims.project_ids` del `authStore` y pasarlos al `ProjectSelector`. El
`projectStore` MUST persistir el `activeProjectId` entre renders (Zustand). Cuando
`claims.project_ids` está vacío, `ProjectSelector` MUST renderizar un mensaje informativo
("No hay proyectos asignados" o equivalente i18n) y deshabilitar el submit de la pregunta.

MUST NOT hacer ningún fetch para obtener la lista de proyectos — los project IDs provienen
exclusivamente de `claims.project_ids` decodificados del JWT (design §2).

#### Scenario: ProjectSelector renderiza los proyectos del claim

- **GIVEN** `<ProjectSelector projectIds={['proj-1', 'proj-2']} activeProjectId="proj-1" onSelect={vi.fn()} />`
- **WHEN** se renderiza el componente
- **THEN** aparecen exactamente dos opciones: "proj-1" y "proj-2"
- **AND** "proj-1" está marcado como seleccionado (aria-selected o valor del select)
- _Verificación vitest:_ `test_project_selector_renders_claims_project_ids`

#### Scenario: ProjectSelector llama onSelect al cambiar la selección

- **GIVEN** `<ProjectSelector projectIds={['p1', 'p2']} activeProjectId="p1" onSelect={spy} />`
- **WHEN** el usuario selecciona "p2"
- **THEN** `spy` es llamado con `"p2"`
- _Verificación vitest:_ `test_project_selector_calls_on_select_with_new_id`

#### Scenario: ProjectSelector con lista vacía deshabilita el submit

- **GIVEN** `<ProjectSelector projectIds={[]} activeProjectId={null} onSelect={vi.fn()} />`
- **WHEN** se renderiza
- **THEN** el componente muestra el mensaje de "sin proyectos"
- **AND** el botón de submit del chat está deshabilitado (o no existe en el DOM)
- _Verificación vitest:_ `test_project_selector_empty_disables_submit`

---

### Requirement: use-query-knowledge-mutation-solo-en-lib-api

El hook `useQueryKnowledge` MUST vivir exclusivamente en `lib/api/useQueryKnowledge.ts`. MUST usar
`useMutation` de TanStack Query. MUST llamar `client.post<QueryResponse>('/query', body)`
donde `body` es `{ project_id, question, top_k: 10 }`. MUST NO hardcodear la URL base —
el `client.ts` prepende `NEXT_PUBLIC_API_URL`. El `top_k` por defecto MUST ser 10
(consistent con el backend schema). MUST exponer `{ mutate, isPending, data, error }`.

Ningún componente (`atoms/`, `molecules/`, `organisms/`, `app/`) MUST importar
`lib/api/client.ts` directamente. Si un test de componente tiene que mockear `client.ts`
para que el componente funcione, ese componente violó la frontera — el apply MUST corregirlo.

#### Scenario: useQueryKnowledge envía POST /query con el body correcto

- **GIVEN** `vi.mock('../../lib/api/client')` que captura el cuerpo de la request
- **AND** el hook montado con `renderHook(() => useQueryKnowledge())`
- **WHEN** `result.current.mutate({ project_id: 'p1', question: '¿qué es un acorde?' })`
- **THEN** `client.post` es llamado con `/query` y body
  `{ project_id: 'p1', question: '¿qué es un acorde?', top_k: 10 }`
- _Verificación vitest:_ `test_use_query_knowledge_posts_to_query_with_correct_body`

#### Scenario: useQueryKnowledge retorna isPending=true durante la request

- **GIVEN** el hook montado y `client.post` bloqueado (Promise pendiente)
- **WHEN** `result.current.mutate({ project_id: 'p1', question: 'q' })`
- **THEN** `result.current.isPending === true`
- _Verificación vitest:_ `test_use_query_knowledge_is_pending_during_request`

#### Scenario: ningún componente importa client.ts directamente

- **GIVEN** el grafo de imports del proyecto (verificado con `tsc --noEmit` + análisis estático)
- **WHEN** se busca importaciones de `lib/api/client` en `components/` y `app/`
- **THEN** no se encuentra ninguna (solo `lib/api/useQueryKnowledge.ts` y `lib/api/useCreateSource.ts` importan `client.ts`)
- _Verificación vitest:_ `test_no_component_imports_api_client_directly`

---

### Requirement: spinner-durante-loading

Durante la ejecución de la mutation (`isPending === true`), la UI MUST mostrar un componente
`Spinner` accesible. El `Spinner` MUST tener `role="status"` y un texto accesible
(`aria-label` o `aria-live` region) que indique que se está procesando la consulta. El
botón de submit MUST estar deshabilitado mientras `isPending === true` para evitar envíos
duplicados. El `Spinner` MUST desaparecer del DOM cuando `isPending === false`.

El `Spinner` es un átomo puro: recibe props opcionales (`label?: string`) y no tiene
lógica interna más allá de la presentación.

Además, la burbuja de "Procesando" que `ChatPanel` renderiza en el historial mientras espera
respuesta MUST usar el átomo `Spinner` existente — los tres puntos animados (`animate-bounce`)
que hoy renderiza ese bloque MUST NOT seguir shipeándose. En TODO momento MUST existir como
máximo un único elemento `role="status"` en el DOM durante `isPending === true` — no dos: si el
`Spinner` se agrega al bloque de "Procesando" del transcript, MUST retirarse del botón de envío
de `ChatComposer` (donde vive hoy), para no duplicar el rol y romper cualquier consulta que
espere un único `role="status"` (`getByRole` lanza excepción con más de una coincidencia).

(Previamente: el bloque "Procesando" de `ChatPanel` renderizaba tres `<span>` con
`animate-bounce`, sin relación con el átomo `Spinner`, que solo se usaba dentro del botón de
envío de `ChatComposer` — dos indicadores de carga distintos y sin invariante de unicidad entre
ellos.)

#### Scenario: Spinner aparece al enviar la pregunta

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado en estado `isPending=true`
- **WHEN** se renderiza el componente
- **THEN** existe un elemento con `role="status"` en el DOM
- **AND** el botón de submit está deshabilitado (`disabled` attribute)
- _Verificación vitest:_ `test_spinner_visible_when_is_pending_true`

#### Scenario: Spinner desaparece cuando llega la respuesta

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado pasando a `isPending=false` y `data` definido
- **WHEN** se renderiza el componente
- **THEN** no existe ningún elemento con `role="status"` en el DOM
- **AND** el botón de submit está habilitado
- _Verificación vitest:_ `test_spinner_hidden_when_response_received`

#### Scenario: la burbuja de Procesando usa el átomo Spinner, no puntos animados

- **GIVEN** `ChatPanel` con `isPending=true` y una `pendingQuestion`
- **WHEN** se renderiza el bloque de "Procesando"
- **THEN** ese bloque contiene el átomo `Spinner` (role="status")
- **AND** no existe ningún elemento con la clase `animate-bounce` en ese bloque
- _Verificación vitest:_ `test_processing_bubble_renders_spinner_atom_not_animated_dots`

#### Scenario: nunca hay más de un role="status" simultáneo mientras isPending

- **GIVEN** `ChatPanel` con `isPending=true` (con o sin `pendingQuestion`)
- **WHEN** se cuentan los elementos `role="status"` en el DOM
- **THEN** hay como máximo uno — `ChatComposer` ya no monta su propio `Spinner` en el botón de
  envío una vez que el transcript lo muestra
- _Verificación vitest:_ `test_at_most_one_role_status_element_while_pending`

---

### Requirement: render-answer-y-sources-como-citaciones (modificado por `figma-conversation-domain`)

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

### Requirement: confidence-badge-mapea-float-a-color-y-label

El componente `ConfidenceBadge` MUST ser un átomo puro que recibe `confidence: number | null`
y mapea el valor a un color visual y una etiqueta textual, manteniendo los mismos umbrales
numéricos que antes (`>= 0.7`, `>= 0.4`, `< 0.4`, `null`):

- `confidence >= 0.7` → color verde
- `confidence >= 0.4 && confidence < 0.7` → color amarillo
- `confidence < 0.4 && confidence !== null` → color rojo
- `confidence === null` → label "Sin dato", color gris

El wording de la etiqueta MUST revelar lo que el número realmente mide — el acuerdo de
retrieval entre los resultados de búsqueda semántica y lexical — y MUST NOT leerse como una
evaluación de la calidad o corrección de la respuesta (por ejemplo, MUST NOT tener el
wording "Alta/Media/Baja confianza"). El caso `confidence === 0.0` MUST seguir mapeando a la
misma rama que cualquier otro valor por debajo de 0.4 (no a la rama `null`); `confidence ===
null` MUST seguir mapeando a "Sin dato" gris. El valor numérico MUST mostrarse también en el
badge. El componente MUST NOT leer ningún store ni hacer ningún side effect
(`tabular-aggregation-guard`).

(Previamente: los labels decían "Alta/Media/Baja confianza", presentando el número de
acuerdo de retrieval como una evaluación de la confianza/calidad de la respuesta.)

#### Scenario: confidence >= 0.7 muestra el label superior en verde, con wording de acuerdo de retrieval

- **GIVEN** `<ConfidenceBadge confidence={0.82} />`
- **WHEN** se renderiza
- **THEN** el wording del label nombra acuerdo de retrieval/búsqueda, no "confianza" en el
  sentido de calidad de la respuesta
- **AND** el elemento badge tiene una clase o atributo que indica color verde (por ejemplo `data-variant="high"` o clase Tailwind `bg-green-*`)
- **AND** el valor "0.82" está visible
- _Verificación vitest:_ `test_confidence_badge_high_shows_alta_green`

#### Scenario: confidence >= 0.4 y < 0.7 muestra el label medio en amarillo (mapeo sin cambios)

- **GIVEN** `<ConfidenceBadge confidence={0.55} />`
- **WHEN** se renderiza
- **THEN** el badge tiene indicador de color amarillo y muestra "0.55"
- _Verificación vitest:_ `test_confidence_badge_mid_shows_media_yellow`

#### Scenario: confidence < 0.4 (no null) muestra el label bajo en rojo (mapeo sin cambios)

- **GIVEN** `<ConfidenceBadge confidence={0.25} />`
- **WHEN** se renderiza
- **THEN** el badge tiene indicador de color rojo
- _Verificación vitest:_ `test_confidence_badge_low_shows_baja_red`

#### Scenario: confidence === 0.0 mapea a la rama de valor bajo, no a "Sin dato" (unchanged)

- **GIVEN** `<ConfidenceBadge confidence={0.0} />`
- **WHEN** se renderiza
- **THEN** el texto "Baja" está en el DOM (NO "Sin dato")
- **AND** el badge tiene indicador de color rojo (NO gris)
- _Verificación vitest:_ `test_confidence_badge_zero_is_baja_not_sin_dato`

#### Scenario: confidence === null muestra label "Sin dato" en gris (unchanged)

- **GIVEN** `<ConfidenceBadge confidence={null} />`
- **WHEN** se renderiza
- **THEN** el texto "Sin dato" está en el DOM
- **AND** el badge tiene indicador de color gris
- _Verificación vitest:_ `test_confidence_badge_null_shows_sin_dato_gray`

---

### Requirement: aggregate-refusal-renderiza-rechazo-con-badge-neutral (agregado por `tabular-aggregation-guard`, modificado por `figma-conversation-domain`)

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

### Requirement: caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo (modificado por `figma-conversation-domain`)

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

### Requirement: api-error-rfc7807-dispara-toast

Cuando `useQueryKnowledge` falla con un `ApiError` (error HTTP del backend en formato
RFC 7807 con campos `type`, `title`, `status`, `detail`), la UI MUST mostrar un toast
con el `detail` del error. El toast MUST ser temporal (desaparece solo) y accesible
(`role="alert"` o equivalente de shadcn/ui). MUST NOT mostrar el stack trace ni datos
técnicos internos al usuario.

Los errores 401 son manejados por el interceptor de `lib/api/client.ts` (redirige al
login) BEFORE llegar al hook — no generan toast en el chat. Los errores 403 generan toast
"sin permisos". Los errores 422 y 500 generan toast con el `detail` del `ProblemDetail`.
Los errores de red (sin respuesta HTTP) MUST generar toast con mensaje genérico i18n
("Error de conexión. Intentá de nuevo.").

El componente que muestra el toast MUST recibirlo como evento — MUST NOT leer directamente
el estado del store de errores desde dentro de un `atom` o `molecule`.

#### Scenario: error 422 del backend muestra toast con el detail

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado en estado `error` con
  `ApiError { status: 422, detail: 'project_id es requerido' }`
- **WHEN** se renderiza
- **THEN** existe un elemento con `role="alert"` en el DOM
- **AND** el texto "project_id es requerido" está en ese elemento
- _Verificación vitest:_ `test_api_error_422_shows_toast_with_detail`

#### Scenario: error 500 muestra toast con el detail del ProblemDetail

- **GIVEN** error mockeado `ApiError { status: 500, detail: 'Error interno del servidor' }`
- **WHEN** se renderiza `ChatPanel`
- **THEN** existe un `role="alert"` con "Error interno del servidor"
- _Verificación vitest:_ `test_api_error_500_shows_toast_with_detail`

#### Scenario: error de red (sin respuesta HTTP) muestra toast genérico

- **GIVEN** `useQueryKnowledge` mockeado lanzando `TypeError` (fetch falló, sin respuesta)
- **WHEN** se renderiza `ChatPanel`
- **THEN** existe un `role="alert"` con texto de error de conexión genérico (i18n)
- _Verificación vitest:_ `test_network_error_shows_generic_toast`

---

### Requirement: frontera-arquitectonica-componentes-puros

Ningún componente en `components/atoms/`, `components/molecules/` ni
`components/organisms/` MUST hacer `fetch` o llamar a `lib/api/client.ts` directamente.
Ningún átomo ni molécula MUST importar desde `stores/` (los organismos conectados como
`ChatPanel` MAY leer el store via hook, pero átomos y moléculas MUST ser puramente
proposicionales). El token MUST NOT estar accesible desde ningún componente —
`lib/auth/` es el único módulo que lo toca; `lib/api/client.ts` lo lee desde `authStore`
de forma encapsulada.

Esta frontera es verificable estáticamente. Un análisis de imports que encuentre
`import ... from '../../lib/api/client'` dentro de `components/` es un FAIL de gate.

#### Scenario: análisis estático no encuentra imports de client.ts en components/

- **GIVEN** el directorio `apps/frontend/components/`
- **WHEN** se analiza el grafo de imports (eslint-plugin-import o equivalente)
- **THEN** ningún archivo en `components/` importa `lib/api/client`
- _Verificación vitest:_ `test_no_component_file_imports_lib_api_client`

#### Scenario: MessageBubble renderiza correctamente con solo props (sin store)

- **GIVEN** `<MessageBubble answer="resp" sources={[]} confidence={0.5} />`
- **WHEN** se renderiza en un test sin ningún Provider de store ni QueryClient
- **THEN** el componente no lanza error y muestra el answer
- _Verificación vitest:_ `test_message_bubble_renders_without_store_providers`

#### Scenario: ConfidenceBadge renderiza correctamente con solo props (sin store)

- **GIVEN** `<ConfidenceBadge confidence={0.7} />` sin ningún Provider
- **WHEN** se renderiza
- **THEN** el componente no lanza error y muestra "Alta"
- _Verificación vitest:_ `test_confidence_badge_renders_without_any_provider`

---

### Requirement: e2e-flujo-chat-completo-analyst (modificado por `figma-conversation-domain`)

El test E2E MUST verificar el flujo completo del chat para `analyst`: login mock OIDC → `/chat`
resuelve un `activeProjectId` → el usuario escribe y envía una pregunta → aparece el `Spinner` →
aparece la respuesta con `answer`, al menos una tarjeta enlazada de fuente (producida por
`SourceGroupList` o, si el drawer está conectado, accesible al abrir el pill "Fundamentado en N
fuentes") y el `ConfidenceBadge`. El test MUST usar un backend de test que responda `POST /query`
con `conversation_id` y `message_id` (además de `answer`/`sources`/`confidence`) para que
`ChatPanel` pueda adoptar la identidad de turno para seguimiento.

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

### Requirement: chat-route-single-column-without-two-pane-layout (agregado por `figma-support-agent-migration`, modificado por `figma-conversation-chrome`)

Ambas rutas `app/(app)/chat/page.tsx` y `app/(app)/chat/[conversationId]/page.tsx` MUST
renderizar una sola columna centrada en la respuesta. Ninguna ruta MUST importar ni renderizar
`ChatTwoPaneLayout`, y el panel fijo `DocumentsSidebar` (con `DocSearchInput`/`SourceFilterChips`)
MUST NOT existir en estas rutas — la exploración de fuentes completas del proyecto vive en
`/sources`. Los cuatro archivos (`ChatTwoPaneLayout.tsx`, `DocumentsSidebar.tsx`,
`DocSearchInput.tsx`, `SourceFilterChips.tsx`) y sus cuatro tests (`ChatPageLayout.test.tsx`,
`DocumentsSidebar.test.tsx`, `DocSearchInput.test.tsx`, `SourceFilterChips.test.tsx`) MUST
eliminarse del repositorio, no solo quedar sin referencia.

(Previously: solo nombraba `app/(app)/chat/page.tsx`; una segunda ruta bajo `chat/` habría dejado
el requirement literalmente verdadero y materialmente incompleto una vez que
`chat/[conversationId]/page.tsx` existiera.)

#### Scenario: la ruta de chat no importa el layout de dos paneles

- **GIVEN** `chat/page.tsx` y `chat/[conversationId]/page.tsx` después de este cambio
- **WHEN** se analiza su grafo de imports
- **THEN** ninguna importa `ChatTwoPaneLayout`, `DocumentsSidebar`, `DocSearchInput` ni
  `SourceFilterChips`
- _Verificación vitest:_ `test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar`,
  `test_chat_detail_page_does_not_import_two_pane_layout_or_documents_sidebar`

#### Scenario: las ocho rutas retiradas ya no existen

- **GIVEN** el repositorio después de este cambio
- **WHEN** se verifica la existencia de las ocho rutas enumeradas arriba
- **THEN** ninguna existe en disco
- _Verificación vitest:_ `test_two_pane_layout_files_and_their_tests_are_deleted`

> **Precisión sobre el mapeo componente↔test.** No son "cuatro componentes y sus cuatro
> tests": `ChatTwoPaneLayout.tsx` NO tiene test propio, y `ChatPageLayout.test.tsx` es de
> hecho el test del layout de dos paneles — nombrado por la página en vez de por el
> componente, y afirma que rendericen `DocumentsSidebar` y `ChatPanel` a la vez. Las ocho
> rutas son entonces 4 componentes + 3 tests homónimos + ese test de layout.
>
> **La cobertura de layout de la página NO se pierde.** `design.md` proponía reescribir
> `ChatPageLayout.test.tsx` en su mismo path para afirmar una columna en vez de dos paneles,
> lo que contradecía este requirement. Resolución: se retira ese path y la cobertura pasa a
> `tests/unit/ChatPage.test.tsx`, afirmando el layout de una columna.
>
> El nombre importa: un archivo llamado `ChatPageLayout` que afirmara una sola columna
> después de existir para afirmar dos paneles sería un nombre que ya no describe su
> contenido — la clase de defecto que este proyecto viene corrigiendo. Path nuevo, nombre
> honesto.

---

### Requirement: chat-composer-adopts-textfield-primitive (agregado por `figma-support-agent-migration`)

El input de pregunta de `ChatComposer` MUST implementarse con la primitiva compartida
`components/ui/text-field.tsx` (con su label visualmente oculto — ver
`textfield-supports-visually-hidden-label` en `frontend-design-system`), reemplazando el
`<input>` artesanal actual. El comportamiento externo existente (trim antes de enviar, limpieza
tras el submit, deshabilitado mientras `isPending`/`disabled`, nombre accesible "Pregunta") MUST
preservarse sin cambios observables desde afuera del componente.

#### Scenario: el input del composer se produce vía TextField

- **GIVEN** `ChatComposer` después de este cambio
- **WHEN** se inspecciona el input renderizado
- **THEN** proviene de la primitiva `TextField` y conserva el nombre accesible "Pregunta"
- _Verificación vitest:_ `test_chat_composer_question_input_renders_via_textfield_primitive`

#### Scenario: el comportamiento previo del composer no cambia

- **GIVEN** la suite existente de `ChatComposer.test.tsx`
- **WHEN** corre después de la adopción de `TextField`
- **THEN** los escenarios de trim/limpieza y de deshabilitado siguen pasando sin modificarse
- _Verificación vitest (existentes, sin renombrar):_
  `test_typing_and_submit_calls_onSubmit_with_trimmed_value_and_clears_input`,
  `test_submit_control_is_disabled_while_isPending`, `test_disabled_prop_prevents_submit`

---

### Requirement: composer-submit-disabled-while-question-is-empty (agregado por `figma-support-agent-migration`)

El botón de envío MUST estar deshabilitado cuando la pregunta (recortada) está vacía, además de
las condiciones existentes de `isPending`/`disabled` — es lo que distingue visualmente los
estados de Figma "vacío" (`1873:18619`, botón deshabilitado) y "escribiendo" (`1873:18637`,
botón habilitado). Esto MODIFICA el comportamiento del test existente
`test_submit_control_is_enabled_when_not_pending`, que hoy renderiza el composer SIN texto y
afirma que el botón NO está deshabilitado; ese test MUST actualizarse para tipear una pregunta
no vacía antes de la aserción, porque un composer vacío ahora también deshabilita el envío.

#### Scenario: el envío está deshabilitado con la pregunta vacía o solo espacios

- **GIVEN** `ChatComposer` con `isPending={false}` y el input vacío
- **WHEN** se inspecciona el botón de envío
- **THEN** está deshabilitado
- _Verificación vitest:_ `test_submit_control_is_disabled_when_question_is_empty`

#### Scenario: el envío se habilita al escribir contenido no vacío

- **GIVEN** `ChatComposer` con el input vacío
- **WHEN** el usuario tipea un carácter no-espacio
- **THEN** el botón de envío pasa a estar habilitado
- _Verificación vitest:_ `test_submit_control_is_enabled_once_question_has_content`

---

### Requirement: user-question-bubble-uses-accent-token-pair (agregado por `figma-support-agent-migration`)

La burbuja tipo pill de la pregunta del usuario en `ChatPanel` (tanto pendiente como en
historial) MUST resolver a `bg-accent`/`text-accent-foreground`, no a
`bg-nav`/`text-nav-foreground`. Resuelto por hex contra `figma-context.md`: la burbuja
"Procesando" es fondo celeste con texto oscuro (`#9fcbf2`/`#09293b`, exactamente
`--accent`/`--accent-foreground` ya existentes en `globals.css`), mientras que `--nav`/
`--nav-foreground` alias a Surface/On Surface (fondo oscuro, texto claro) — el par opuesto.

#### Scenario: la burbuja de usuario usa el par de tokens accent

- **GIVEN** `ChatPanel` con al menos una pregunta pendiente o en historial
- **WHEN** se inspecciona su burbuja
- **THEN** lleva las clases `bg-accent` y `text-accent-foreground`, y NO lleva `bg-nav` ni
  `text-nav-foreground`
- _Verificación vitest:_ `test_user_question_bubble_uses_accent_token_pair_not_nav`

---

### Requirement: e2e-regression-gate-against-pre-change-control (agregado por `figma-support-agent-migration`)

`app/(app)/chat/page.tsx` tiene 4 fallos E2E preexistentes en `analyst-flow.spec.ts`
(`projectIds.length > 1`, los 4 empiezan en `getByRole("combobox")`) desde el lote #1. Antes de
tocar esta ruta, `npm run test:e2e` MUST correrse como control, y su salida exacta — incluido el
motivo de cada fallo, no solo el conteo — MUST quedar registrada: al menos uno de los 4 tests
(`analyst-flow.spec.ts:70-77`) tiene una SEGUNDA causa de fallo hoy inalcanzable (espera un
enlace con nombre accesible que solo produce `SourceCitation.tsx`, componente sin consumidores
de producción); si este lote reubica esos datos sin actualizar esa aserción, deja una trampa
para el lote que arregle la primera causa. Después del cambio, el conteo de fallos para las
specs de `/chat` MUST ser ≤ el del control, y MUST NOT aparecer ningún fallo nuevo ausente del
control.

#### Scenario: los fallos E2E de /chat no aumentan respecto del control

- **GIVEN** la salida registrada de `npm run test:e2e` (con motivo por test) tomada ANTES de
  modificar `chat/page.tsx`
- **WHEN** la suite corre después de aplicar este cambio
- **THEN** el conjunto de specs de `/chat` que fallan es un subconjunto del control (mismo
  conteo o menor, ningún fallo nuevo)
- _Verificación:_ diff de la salida de `npm run test:e2e` contra el control registrado (gate de
  proceso, no un test unitario nuevo)

#### Scenario: la aserción hoy inalcanzable de analyst-flow no queda como trampa

- **GIVEN** `analyst-flow.spec.ts:70-77`, que espera un enlace producido por `SourceCitation`
  (sin consumidores de producción hoy)
- **WHEN** este lote reubica los datos de fuentes/confianza dentro del drawer y del tooltip ⓘ
- **THEN** esa aserción se actualiza para reflejar la nueva ubicación de los datos, con la misma
  intención original (verificar que la fuente/confianza es visible), aunque siga inalcanzable
  por la causa preexistente del combobox
- _Verificación:_ diff de `analyst-flow.spec.ts` en el PR (revisión manual, no un test nuevo)

> **Resultado registrado al archivar (evidencia del lote #2a).** Control de Fase 0 y corrida
> final de Fase 8: 16 tests, 12 passed / 4 failed, **mismo conjunto exacto** (mismos 2 archivos
> y mismas 4 líneas de test) y misma causa raíz (`getByRole("combobox")` timeout por
> `projectIds.length > 1`). Cero fallos nuevos. Corrección verificada al baseline: los 4 fallos
> NO viven los 4 en `analyst-flow.spec.ts` — son 3 de sus 4 tests más
> `viewer_puede_preguntar_y_ver_respuesta` de `viewer-flow.spec.ts`. La segunda causa quedó
> cerrada reubicando la aserción (el pill abre el `dialog` y la fuente se afirma dentro), no por
> arreglar el combobox, que sigue fuera de alcance.

---

### Requirement: conversation-route-intent-resolves-panel-state (agregado por `figma-conversation-chrome`, modificado por `chat-url-canonicalization`)

`app/(app)/chat/[conversationId]/page.tsx` MUST leer el segmento dinámico de ruta y pasarlo como
prop `conversationId` de `ChatPanel` (`ChatPanel.tsx:185,188`), para que `/chat/{id}` renderice el
transcript de esa conversación. `app/(app)/chat/page.tsx` MUST leer el search param `new`: cuando
`new=1` está presente, MUST pasar `conversationId={null}` a `ChatPanel` (el estado de composer en
blanco ya existente de `ChatPanel`, `ChatPanel.tsx:212-213,241,312`) en vez de resolver la
conversación más reciente. `/chat` sin parámetro (sin `new`) sigue siendo unchanged — continúa
resumiendo la conversación más reciente per `bare-chat-resumes-latest-conversation`, que este
requirement no modifica.

`?new=1` es el estado **transitorio** de esa pestaña: describe una pestaña sin conversación todavía.
En cuanto el panel adopta su primer `conversation_id` asignado por el servidor, el URL MUST pasar a
`/chat/{id}` per `new-chat-url-is-canonicalized-after-first-answer`. `ChatPanel` sigue siendo el
dueño del ESTADO de conversación y MUST NOT conocer formas de ruta: no construye ningún URL
`/chat/{id}` ni importa `next/navigation`; anuncia la adopción a la página que lo montó y la página
decide si eso implica un cambio de URL.

(Previamente: este requirement declaraba que el URL **NO** se canonicaliza —el panel adoptaba el
`conversation_id` solo en memoria y recargar la pestaña `?new=1` volvía a mostrar un composer en
blanco a propósito, decisión D4 de `figma-conversation-chrome`. Ese texto normativo y su escenario
de recarga quedan retirados por `chat-url-canonicalization`: el contabilizado de costos de D4 estaba
incompleto —solo valoró la recarga y no vio que el control primario de la pantalla queda muerto. El
`href` de "Nueva consulta" en el sidebar es fijo (`/chat?new=1`, `AppSidebar.tsx:140`), así que en
una pestaña `?new=1` que ya respondió apuntaba al URL en el que el usuario **ya estaba**: la prop no
cambiaba, la guarda de fase de render de `ChatPanel` comparaba `null !== null`, y la conversación se
quedaba en pantalla.)

#### Scenario: una ruta de conversación renderiza esa conversación

- GIVEN una conversación con id `c-1` que tiene turnos persistidos
- WHEN el usuario navega a `/chat/c-1`
- THEN `ChatPanel` recibe `conversationId="c-1"` y renderiza el transcript de `c-1`
- _Verificación vitest:_ `test_conversation_detail_page_passes_route_param_as_conversation_id`

#### Scenario: `?new=1` abre un composer en blanco, no la conversación más reciente

- GIVEN un proyecto con al menos una conversación existente
- WHEN el usuario navega a `/chat?new=1`
- THEN `ChatPanel` recibe `conversationId={null}` y renderiza un composer en blanco, no el
  transcript de la conversación más reciente
- _Verificación vitest:_ `test_chat_page_new_param_passes_null_conversation_id_to_chat_panel`

#### Scenario: una pestaña `?new=1` sin responder todavía no navega ni prefetchea

- GIVEN el usuario está en `/chat?new=1` y no ha hecho ninguna pregunta
- WHEN la página monta
- THEN el composer está en blanco, `router.replace` no fue llamado y no se prefetcheó ninguna
  conversación — no hay nada a lo que canonicalizar hasta que la primera respuesta cree algo
- _Verificación vitest:_ `test_new_param_tab_renders_a_blank_composer_before_any_answer`

#### Scenario: `ChatPanel` no conoce formas de ruta

- GIVEN el código de `components/organisms/ChatPanel.tsx`
- WHEN se inspeccionan sus imports y su cuerpo
- THEN no importa `next/navigation`, no usa `router.replace`/`router.push` y no construye ningún
  URL de ruta `/chat/` por interpolación — el routing vive en las páginas que lo montan
- _Verificación vitest:_ `test_chat_panel_contains_no_chat_route_literal`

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
`conversationTurnsQueryOptions(projectId, conversationId)` —clave `['conversation', projectId,
conversationId]` más su fetcher— y el hook MUST construirse a partir de esa misma factory, de forma
que un literal de clave copiado no pueda derivar hacia una entrada vecina.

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
- **Proyecto cambiado.** Si el proyecto que emitió la consulta ya no es el `activeProjectId`
  vigente, MUST NOT prefetchear ni navegar. `ChatPanel` se RE-RENDERIZA (no se remonta) cuando solo
  cambia `projectId`, de modo que una consulta emitida antes de un switch del `ProjectSelector`
  resuelve después. Sin esa verificación la página prefetchearía
  `['conversation', <proyecto nuevo>, <conversación del proyecto viejo>]` —una consulta cruzada entre
  proyectos cuyo fallo `prefetchQuery` se traga en silencio— y después navegaría a una conversación
  bajo el contexto de proyecto equivocado.

`ChatPanel` MUST anunciar el proyecto con el que la mutación fue EMITIDA, y MUST NOT leerlo de su
prop `projectId` vigente: mientras la mutación está pendiente TanStack re-lee `onSuccess` del ÚLTIMO
render (`useMutation.js:20-21` -> `mutationObserver.js:34-35` -> `mutation.js:123`), así que después
de un switch esa prop ya es el proyecto al que el usuario cambió y la comparación de la página sería
una tautología. `lib/api/useQueryKnowledge.ts` MUST por lo tanto reenviar a su caller las `variables`
de la mutación —que TanStack captura una vez por mutación y nunca reescribe— y `ChatPanel` MUST leer
`variables.project_id`.

**Descartar no pierde nada que el usuario necesite.** La conversación nueva llega igual al sidebar
por la invalidación `["conversations", projectId]` que `useQueryKnowledge` ya hace, independiente de
esta navegación. Lo único que se saltea es reescribir el URL de una pantalla que ya nadie mira, así
que restaurar la navegación "porque algo se perdió" reintroduce el defecto sin recuperar nada.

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

#### Scenario: un cambio de proyecto a mitad de la consulta no navega ni prefetchea cruzado

- GIVEN el usuario está en `/chat?new=1`, hace una pregunta y cambia de proyecto antes de que
  `/query` responda
- WHEN la mutación resuelve con un `conversation_id` del proyecto ORIGINAL
- THEN no se prefetchea el par cruzado `[<proyecto nuevo>, <conversación vieja>]` y `router.replace`
  nunca es llamado
- _Verificación vitest:_ `test_no_canonicalizing_navigation_when_the_project_changed_mid_query`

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

### Requirement: chat-composer-drops-new-chat-button (agregado por `figma-conversation-chrome`)

`ChatComposer` MUST NOT renderizar un control "＋ Nuevo chat". La acción equivalente es
`+ Nueva consulta` en el sidebar (`sidebar-agente-de-soporte-variant-renders-conversation-list`,
`frontend-app-shell`), alcanzada vía `/chat?new=1`.

#### Scenario: ChatComposer no renderiza control de nuevo chat

- GIVEN `ChatComposer` renderizado con cualquier prop
- WHEN el DOM es inspeccionado
- THEN no existe ningún elemento con el nombre accesible o texto "＋ Nuevo chat"
- _Verificación vitest:_ `test_chat_composer_does_not_render_new_chat_button`

---

### Requirement: use-conversations-list-hook-for-sidebar (agregado por `figma-conversation-chrome`)

`lib/api/useConversations.ts` MUST exportar un hook `useConversations(projectId: string | null)`,
modelado en `useSources.ts:24-36`, usando `useQuery` de TanStack Query con clave
`["conversations", projectId]`. MUST llamar `apiClient<ListConversationsResponse>('/projects/{projectId}/conversations')`
(`Conversation` desde `types/api.ts`) cuando `projectId` sea no-null, y MUST NOT fetchear cuando
`projectId` es `null` (`enabled: !!projectId`). MUST exponer `{ data, isLoading, error }`.

#### Scenario: el hook fetcha la lista de conversaciones del proyecto activo

- GIVEN `vi.mock('../../lib/api/client')` capturando la request
- AND el hook montado con `renderHook(() => useConversations('proj-1'))`
- WHEN la query se resuelve
- THEN `apiClient` fue llamado con `/projects/proj-1/conversations`
- _Verificación vitest:_ `test_use_conversations_fetches_list_for_active_project`

#### Scenario: el hook no fetcha cuando no hay proyecto activo

- GIVEN `renderHook(() => useConversations(null))`
- WHEN el hook monta
- THEN `apiClient` nunca es llamado
- _Verificación vitest:_ `test_use_conversations_disabled_without_active_project_id`

---

### Requirement: use-rename-conversation-hook-commits-title-patch (agregado por `figma-conversation-chrome`)

`lib/api/useRenameConversation.ts` MUST exportar un hook `useRenameConversation(projectId: string)`,
modelado en `useDeleteSource.ts:69-89`, usando `useMutation` de TanStack Query. MUST llamar
`apiClient('/projects/{projectId}/conversations/{conversationId}', { method: 'PATCH', body: { title } })`
(`PATCH /projects/{pid}/conversations/{cid}`, `api/routers/conversations.py:277-330`). El
argumento `title` MUST ser trimmed y acotado a 1..80 caracteres antes de que la request sea
enviada (bound en server: `api/schemas/conversations.py:153`,
`application/services/conversation_title.py:41`); el hook MUST NOT enviar una request para un
title que sea vacío o whitespace-only después de trimming.

#### Scenario: el hook envía un PATCH con el título trimmed

- GIVEN `vi.mock('../../lib/api/client')` capturando la request
- AND el hook montado con `renderHook(() => useRenameConversation('proj-1'))`
- WHEN `result.current.mutate({ conversationId: 'c-1', title: '  New title  ' })`
- THEN `apiClient` es llamado con method `PATCH` con `/projects/proj-1/conversations/c-1` y body
  `{ title: 'New title' }`
- _Verificación vitest:_ `test_use_rename_conversation_sends_patch_with_trimmed_title`

#### Scenario: el hook rechaza un title vacío

- GIVEN el hook montado como arriba
- WHEN `result.current.mutate({ conversationId: 'c-1', title: '   ' })`
- THEN `apiClient` nunca es llamado
- _Verificación vitest:_ `test_use_rename_conversation_rejects_blank_title_without_a_request`

---

### Requirement: conversation-mutations-invalidate-sidebar-list-query (agregado por `figma-conversation-chrome`)

En success, ambos `useQueryKnowledge` (`lib/api/useQueryKnowledge.ts`) y `useRenameConversation`
MUST llamar `queryClient.invalidateQueries({ queryKey: ["conversations", projectId] })`.
Bajo el default key matching no-exact de TanStack Query, esta única llamada MUST también invalidar
`["conversations", projectId, "latest"]` (`useLatestConversation.ts:28`). Antes de este
requirement, `invalidateQueries` existía solo para claves `["sources", ...]`
(`useDeleteSource.ts:81,85`, `useUploadSource.ts:107,111`); ninguna invalidación relacionada
a conversaciones existía en ningún lado del árbol.

#### Scenario: una query exitosa invalida la lista de conversaciones del sidebar

- GIVEN un `QueryClient` montado con un spy en `invalidateQueries`
- WHEN la mutation de `useQueryKnowledge` se resuelve exitosamente para `project_id: 'p1'`
- THEN `invalidateQueries` es llamado con una clave de query matching `["conversations", "p1"]`
- _Verificación vitest:_ `test_query_knowledge_success_invalidates_conversations_query`

#### Scenario: un renombrado exitoso invalida la lista de conversaciones del sidebar

- GIVEN un `QueryClient` montado con un spy en `invalidateQueries`
- WHEN la mutation de `useRenameConversation` se resuelve exitosamente para `projectId: 'p1'`
- THEN `invalidateQueries` es llamado con una clave de query matching `["conversations", "p1"]`
- _Verificación vitest:_ `test_rename_conversation_success_invalidates_conversations_query`

#### Scenario: la invalidación del prefix también llega a la query de latest-conversation

- GIVEN un `QueryClient` con datos cached bajo `["conversations", "p1", "latest"]`
- WHEN `invalidateQueries({ queryKey: ["conversations", "p1"] })` corre
- THEN la query `["conversations", "p1", "latest"]` es también marcada como stale
- _Verificación vitest:_ `test_conversations_prefix_invalidation_reaches_latest_query`

---

> **Nota de reconciliación design-vs-contrato backend:**
>
> 1. **`confidence === 0.0` vs `confidence === null`**: el backend (query.py) documenta
>    que `0.0` significa "no se encontró contexto" y `None` significa "el pipeline no
>    calculó el score". La spec adopta esta distinción exacta del schema frozen:
>    `confidence=0.0` → ConfidenceBadge "Baja" rojo; `confidence=null` → "Sin dato" gris.
>    El design §4 dice "'null' = sin dato" y "baja/0 → rojo" — coincide.
>
> 2. **`answer: string | null` en QueryResponse**: el schema Pydantic tiene `answer: str | None = None`
>    (None hasta que B5 esté completo). La interfaz TS MUST reflejar `string | null`.
>    El `MessageBubble` MUST manejar `answer === null` (render vacío o placeholder)
>    aunque en el MVP B6 el backend siempre retorna un string real.
>
> 3. **`top_k` default**: el schema Pydantic define `top_k: int = Field(default=10)`.
>    El hook `useQueryKnowledge` hardcodea `top_k: 10` en el body (sin exponerlo al usuario
>    en el MVP). Consistent con el design §4: "top_k:10".
>
> 4. **`sources` como `list[dict]` en el backend**: el schema Pydantic usa
>    `sources: list[dict[str, Any]]`. Los elementos contienen `source_url: str` y
>    `chunk_index: int` (garantizado por el pipeline B5, D-citas). La interfaz TS
>    `QuerySource` refleja estos campos como requeridos porque el frontend los necesita
>    para renderizar — cualquier elemento de `sources` sin `source_url` es un bug del
>    backend, no algo que el frontend deba tolerar silenciosamente.
>
> 5. **Roles desde Claims**: `Claims.roles` es `dict[str, str]` (project_id → role string).
>    El frontend decodifica el JWT y mapea `roles[activeProjectId]` al enum `Role`
>    (`org_admin | project_manager | analyst | qa | viewer | none`). `useCan('WRITE')`
>    retorna `true` para todos los roles excepto `viewer` y `none` — mismo mapeo que
>    `application/services/rbac.py`. Para la capability `chat-query`, todos los roles
>    con `READ` (incluyendo `viewer`) pueden consultar — el submit MUST estar habilitado
>    para viewer.

---

### Requirement: conversation-turns-load-from-server-on-mount (agregado por `figma-conversation-domain`)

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

### Requirement: query-request-response-carries-conversation-and-message-id (agregado por `figma-conversation-domain`)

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

### Requirement: bare-chat-resumes-latest-conversation (agregado por `figma-conversation-domain`)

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

### Requirement: history-loading-phase-suppresses-empty-state (agregado por `figma-conversation-domain`)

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

### Requirement: turn-conflict-shows-generic-toast-and-refetches (agregado por `figma-conversation-domain`)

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

### Requirement: single-query-client-for-app (agregado por `figma-conversation-domain`)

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

### Requirement: answer-feedback-persists-in-memory-only-declared-deviation (agregado por `figma-conversation-domain`)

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

### Requirement: null-answer-turn-renders-retry-affordance (agregado por `figma-conversation-domain`)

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

### Requirement: types-api-includes-conversation-and-query-identity-fields (agregado por `figma-conversation-domain`)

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
- _Verificación:_ `tsc --noEmit` (`npm run typecheck`, gate de CI en `.gitlab/ci/lint.yml`)

> **El instrumento de estos escenarios es el typecheck, NO vitest.** Sus cláusulas `THEN` afirman la forma de una interfaz de TypeScript, y las interfaces se borran en compilación: un test de vitest no puede leerlas en runtime. Las citas anteriores nombraban tres tests de vitest que nunca existieron — no por un olvido, sino porque no podían hacer el trabajo. Este repo no usa `expectTypeOf` ni `assertType` en ninguna parte. Los requirements SÍ están verificados: `tsc --noEmit` corre en cada pipeline. Si alguna vez hace falta afirmar una forma de tipo desde la suite, eso exige adoptar el testeo de tipos de vitest primero, y esa es una decisión aparte.


---

### Requirement: e2e-mock-backend-stubs-conversation-routes (agregado por `figma-conversation-domain`)

`tests/e2e/fixtures/mock-backend.ts` MUST interceptar `GET **/projects/*/conversations`, `GET
**/projects/*/conversations/*`, y `PATCH **/projects/*/conversations/*` (además de las rutas ya
stubeadas `**/query` y `**/projects/*/sources`), devolviendo respuestas fijas consistentes con el
contrato de `conversation-endpoints`, para que los E2E de `/chat` no dependan de un backend real
para el historial o el renombrado.

(Previously: stubeaba solo las dos GET routes; esta slice agrega renombrado inline, que requiere la
ruta PATCH.)

#### Scenario: el mock intercepta las dos rutas GET de conversación

- GIVEN `mock-backend.ts` configurado para un test E2E de `/chat`
- WHEN el navegador hace `GET /projects/proj-1/conversations` y luego `GET
  /projects/proj-1/conversations/{id}`
- THEN ambas requests son interceptadas por el mock, sin llegar a un backend real
- _Verificación playwright:_ `mock-backend.ts` (fixture, verificado por los specs de `/chat` que
  lo usan)

#### Scenario: el mock intercepta la ruta PATCH de renombrado

- GIVEN `mock-backend.ts` configurado para un test E2E de `/chat` que renombra una conversación
- WHEN el navegador hace `PATCH /projects/proj-1/conversations/{id}` con un body `title`
- THEN la request es interceptada por el mock y devuelve una respuesta fija de conversación con
  el nuevo título
- _Verificación playwright:_ `mock-backend.ts` (fixture, verificado por el spec de renombrado de `/chat`
  que lo usa)

---

### Requirement: chat-page-comment-does-not-claim-removed-search-capability (agregado por `figma-conversation-domain`)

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
