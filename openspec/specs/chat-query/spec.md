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
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Renombro 1**: `project-selector-populado-desde-claims` -> `selector-de-proyecto-se-pobla-del-conjunto-resuelto-y-no-gatea-el-chat`. **Modifico 11**: `use-conversations-list-hook-for-sidebar`, `bare-chat-resumes-latest-conversation`, `conversation-mutations-invalidate-sidebar-list-query`, `e2e-mock-backend-stubs-conversation-routes`, `types-api-espeja-contrato-backend-frozen`, `use-query-knowledge-mutation-solo-en-lib-api`, `new-chat-url-is-canonicalized-after-first-answer`, `types-api-includes-conversation-and-query-identity-fields`, `use-rename-conversation-hook-commits-title-patch`, `conversation-turns-load-from-server-on-mount`, `selector-de-proyecto-se-pobla-del-conjunto-resuelto-y-no-gatea-el-chat`. **Agrego 3**: `project-scoped-conversations-hook-is-a-separate-hook`, `sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`, `las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/chat-query/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `fragmentos-en-panel-de-fuentes`** (carril Medio, archivado el 2026-10-06). **Modifico 2**: `render-answer-y-sources-como-citaciones` (ni el chip ni la tarjeta son enlaces; el chip abre el panel en su grupo), `e2e-flujo-chat-completo-analyst` (la fuente se ve con su texto, no como enlace). **Agrego 1**: `query-source-transporta-el-texto-opcional-y-la-agrupacion-lo-conserva` (al final del archivo).
> Delta de origen: `openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/specs/chat-query/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/fragmentos-en-panel-de-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen. Ajustes de archivado: la "Nota de testing" deja de pedir una "tarjeta enlazada"; el escenario de tarjetas que no son enlace cita por nombre a sus verificadores (verify S-2).
>
> **Modificado por `paralelo-retrieval-y-conteo-fuentes`** (carril Chico, archivado el 2026-10-07). **Agrego 1**: `el-pill-de-fuentes-cuenta-documentos` (al final del archivo).
> Delta de origen: `openspec/changes/archive/2026-10-07-paralelo-retrieval-y-conteo-fuentes/specs/chat-query/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-07-paralelo-retrieval-y-conteo-fuentes/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/paralelo-retrieval-y-conteo-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `citas-con-parentesis`** (carril Chico, archivado el 2026-10-07). **Agrego 1**: `las-citas-inline-aceptan-corchetes-y-parentesis-resueltos` (al final del archivo: red de paréntesis resueltos para respuestas ya persistidas, un `X` vacío nunca resuelve, y un título exacto le gana a un acierto laxo de un grupo anterior).
> Delta de origen: `openspec/changes/archive/2026-10-07-citas-con-parentesis/specs/chat-query/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-07-citas-con-parentesis/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/citas-con-parentesis/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `citas-antes-del-markdown`** (carril Chico, archivado el 2026-10-07). **Modifico 1**: `render-answer-y-sources-como-citaciones` (reemplazo del bloque entero: las citas se resuelven ANTES de interpretar el markdown con un token de puntuación U+2E00/U+2E01; un corchete no resuelto deja un token no resuelto que conserva el énfasis vecino y se muestra tal cual dentro de código; un token ajeno queda como texto).
> Delta de origen: `openspec/changes/archive/2026-10-07-citas-antes-del-markdown/specs/chat-query/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-07-citas-antes-del-markdown/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/citas-antes-del-markdown/archive-report` (Engram).
> Se quitó la marca "a crear" de los 8 verificadores fusionados: los tests existen (incluidos los cinco `it.each`).
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 4**: `use-query-knowledge-mutation-solo-en-lib-api`, `spinner-durante-loading`, `types-api-includes-conversation-and-query-identity-fields`, `e2e-mock-backend-stubs-conversation-routes`. **Agregó 8**: `post-query-en-este-spec-designa-la-request-de-consulta`, `el-cliente-consume-el-stream-con-timeout-de-inactividad-y-cae-a-json`, `el-texto-streameado-se-muestra-y-el-final-lo-reemplaza`, `la-canonicalizacion-ocurre-solo-con-el-evento-final`, `nueva-consulta-y-desmontaje-abortan-el-stream-en-vuelo`, `un-corte-del-stream-avisa-y-recarga-sin-navegar`, `un-evento-error-se-maneja-igual-que-el-error-http-equivalente`, `use-answer-feedback-persiste-el-voto-desde-lib-api`. **Retiró 1**: `answer-feedback-persists-in-memory-only-declared-deviation` (aplicado antes de gates en `6077f5be`).
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/chat-query/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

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
  una tarjeta de fuente con el texto de su fragmento, que no es enlace (producida por
  `SourceGroupList` o accesible vía el pill "Fundamentado en N fuentes" que abre el drawer) +
  `ConfidenceBadge` visible.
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
- _Verificación vitest:_ `test_use_query_knowledge_posts_to_json_query_when_streaming_is_off`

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
- _Verificación vitest:_ `test_partial_text_replaces_the_spinner_and_submit_stays_disabled`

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

---

### Requirement: render-answer-y-sources-como-citaciones (modificado por `figma-conversation-domain`)

Cuando `useQueryKnowledge` (o la carga de historial del servidor) provee una respuesta,
`MessageBubble` MUST renderizar `answer` como markdown, **sin card de fondo** (texto en body-lg
directamente sobre el fondo de la página), con las citas inline resueltas por el chip local
`CitationChip`: un badge redondo con fondo del rol Secondary y texto On Secondary (label-sm, ancho
mínimo 16px), `data-testid="cite-chip-{n}"`. Cuando hay panel de fuentes conectado
(`onOpenSources` presente), el chip MUST ser un `<button type="button">` con nombre accesible que
incluye `n`, y activarlo (click, Enter o Espacio) MUST abrir el panel posicionado en el grupo `n`
(`support-agent-answer-experience §la-cita-inline-abre-el-panel-en-su-grupo`). Sin panel conectado,
el chip MUST ser un badge no interactivo. Además, por cada fuente deduplicada por `source_url`, MUST
renderizar una tarjeta numerada de `SourceGroupList` (`data-testid="source-group"`) — inline cuando
no hay drawer conectado (`onOpenSources` ausente), o suprimida ahí y movida a `SourcesDrawer` cuando sí
lo está. El texto visible de una tarjeta MUST ser el índice numerado y el conteo de fragmentos ("N
fragmentos"/"1 fragmento"), no el literal "Fuente #N", seguido del texto de sus fragmentos
(`support-agent-answer-experience §el-panel-muestra-el-texto-de-cada-fragmento`).

**Nada en el chat enlaza a `source_url`.** `source_url` es un nombre de archivo, no una URL navegable
(la ingesta lo puebla con el nombre del archivo), así que ni el chip ni la tarjeta MUST ser un `<a>`,
llevar `href` ni `target="_blank"`, y ningún elemento renderizado por `MessageBubble`,
`SourceGroupList` o `SourcesDrawer` MUST tener un `href` igual a un `source_url` de la respuesta. Los
enlaces que el propio markdown de `answer` contenga no son citas y no cambian, **salvo una única
forma**: un enlace cuyo `href` coincide **completo** con `^#kb-source/[0-9a-f-]{36}$` (el token de
descarga de `client-document-inventory`). Ese enlace MUST NOT renderizarse como `<a>`: con la prop
`onDownloadSource` presente MUST renderizarse como `<button type="button">` con el mismo estilo de
enlace, el texto del enlace como contenido y `aria-label="Descargar {texto}"`, y activarlo MUST llamar
a `onDownloadSource(sourceId)` con el id del token; sin la prop MUST renderizarse como texto inerte
(`<span>`, sin `href`, fuera del orden de tabulación). Cualquier otro `href` —incluido un fragmento
`#kb-source/` que no cumpla el patrón completo— MUST renderizarse exactamente como hoy.

`MessageBubble` y `SourceGroupList` son PUROS: reciben datos por props, no leen store ni llaman
API. `MessageBubble` recibe `answer: string | null`, `sources: QuerySource[]`, `confidence:
number | null`, `usage?`, `onOpenSources?`, `onDownloadSource?: (sourceId: string) => void`,
`actions?`.

**Jerarquía tipográfica del markdown.** La respuesta MUST conservar la jerarquía del markdown sin
depender de `@tailwindcss/typography` (no instalado: `prose` era un no-op y el preflight de Tailwind
borraba tamaños de título y viñetas). Cada elemento MUST declarar su estilo en el mapa `components`
de react-markdown de `MessageBubble`: títulos `h1`–`h6` en `text-body-lg font-bold` (negrita al tamaño
del cuerpo, Inter) con margen superior salvo el primero; párrafos con margen inferior salvo el
último; `ul` con `list-disc` y `ol` con `list-decimal`, ambos con sangría `pl-6` (también anidados);
`strong` en negrita y `em` en itálica; código en línea con fondo `bg-muted`; bloques `pre` con
`overflow-x-auto`; tablas envueltas en un contenedor `overflow-x-auto` con celdas `border-border`;
`blockquote` con regla izquierda y texto `text-muted-foreground`; enlaces con `text-primary underline`,
conservando el `urlTransform` por defecto (un `javascript:` sigue vaciado; el `href` de fragmento
`#kb-source/<uuid>` MUST llegar intacto al renderer `a`). Sólo tokens del sistema,
sin colores literales. Las citas inline MUST seguir resolviéndose dentro de cualquiera de esos
elementos (título, ítem de lista, celda, cita, negrita, itálica, texto de un enlace, código en
línea y bloque de código).

**Las citas se resuelven ANTES de interpretar el markdown.** `MessageBubble` MUST pasar `answer`
CRUDO por `renderAnswerWithCitations` (`§las-citas-inline-aceptan-corchetes-y-parentesis-resueltos`) y
entregarle a react-markdown un texto donde cada segmento `cite` se reemplazó por un token que lleva el
índice `n` de su grupo, mientras cada segmento `text` queda byte a byte idéntico (un paréntesis no
resuelto queda como texto, igual que en ese requirement).
Después, en cada nodo de texto renderizado, cada token MUST reemplazarse por el mismo `CitationChip` con
el mismo `n` y el mismo comportamiento al activarlo.

**Un corchete no resuelto NO se borra del texto crudo.** Borrarlo antes del markdown le quitaba al
delimitador de énfasis vecino su puntuación (`[`/`]`), y CommonMark dejaba de interpretarlo:
`**firmado [source: ghost.pdf]**` pasaba a texto plano con los `**` visibles, y `_importante_[source:
ghost.pdf]x` perdía la itálica. Cada corchete no resuelto MUST reemplazarse por un **token no resuelto**,
con los mismos dos delimitadores de puntuación que el token resuelto, que referencia una tabla lateral
con el texto ORIGINAL del marcador. En un nodo de texto de la prosa el token no resuelto MUST
renderizarse como nada (el corchete se descarta, como en
`§las-citas-inline-aceptan-corchetes-y-parentesis-resueltos`); dentro de código en línea o de un bloque
de código MUST renderizarse como el texto original del marcador, tal cual, porque el código muestra lo
que la respuesta dijo. Un token no resuelto que no referencia la tabla de esta respuesta MUST
renderizarse como texto, igual que un token ajeno.

El token MUST NOT contener ningún carácter con
significado markdown (`` _ * [ ] ( ) \ ` ~ # | < > ``), y sus dos delimitadores MUST ser puntuación
Unicode (categoría `P`, nunca de uso privado), de modo que el énfasis de la prosa pegada a una cita se
interprete igual que con el marcador original, que también abre y cierra con puntuación (`[`/`]`). Un
delimitador suelto, o un token cuyo `n` no nombra un grupo de la respuesta, MUST renderizarse como
texto sin romper el render. Un token dentro de código en línea o de un bloque de código MUST
renderizarse como chip, igual que en cualquier otro elemento. El render de una respuesta recién
generada y el de una persistida que se reabre MUST ser el mismo.

Motivo: el `X` de un marcador es un nombre de archivo de Drive
(`Copia_de_Tekiio_-_Contrato_firmado_-_Propuesta_Comercial_Lopez_Hnos_1.pdf`) cuyos pares `_…_` el
markdown interpretaba como énfasis: el marcador quedaba partido entre un nodo de texto y un `<em>`, los
guiones bajos se consumían y la cita se veía como texto crudo con fragmentos en itálica.

**Un token largo no ensancha la respuesta.** El contenedor de la respuesta y la raíz de
`MessageBubble` MUST llevar `min-w-0`, y el contenedor `break-words`, de modo que un nombre de archivo
sin espacios se parta en vez de empujar el ancho; el código largo y las tablas anchas scrollean dentro
de su propio contenedor (`frontend-app-shell §el-documento-nunca-desborda-en-horizontal`).

(Previously, `inventario-documentos-por-cliente`: todo enlace del markdown de `answer` se renderizaba
como `<a>` sin excepción y `MessageBubble` no recibía `onDownloadSource`.)

(Previously, `citas-antes-del-markdown`: las citas se resolvían DESPUÉS del markdown, sobre cada nodo
de texto ya renderizado; un `X` con un par `_…_` quedaba partido por el énfasis y no se volvía chip.)

(Previously, `fragmentos-en-panel-de-fuentes`: el chip era `<a href={source_url} target="_blank"
rel="noopener noreferrer">` y cada tarjeta de `SourceGroupList` también era un `<a target="_blank">`
al `source_url`; esos enlaces apuntaban a un nombre de archivo relativo y estaban rotos.)

(Previously: no se normaba la jerarquía del markdown — el contenedor declaraba `prose prose-sm` sin el plugin que lo implementa. Antes: la cita inline era un "superíndice teal `[n]`" y no se normaba la superficie de la
respuesta. Antes de eso nombraba `SourceCitation` con label "Fuente #N".)

#### Scenario: MessageBubble renderiza el answer como markdown

- **GIVEN** `<MessageBubble answer="Un acorde es..." sources={[]} confidence={0.82} />`
- **WHEN** se renderiza
- **THEN** el texto "Un acorde es..." está visible en el DOM
- _Verificación vitest:_ `MessageBubble.test.tsx`

#### Scenario: la cita inline es un badge Secondary que no es enlace, sin superíndice

- **GIVEN** un `answer` con la cita `[1]`, una fuente y `onOpenSources` provisto
- **WHEN** se renderiza `MessageBubble`
- **THEN** `cite-chip-1` es un `<button>` sin `href` ni `target`, lleva `bg-accent`/`text-accent-foreground`
  y no está envuelto en `<sup>`
- **AND** el contenedor de la respuesta no lleva `bg-card` ni `bg-secondary`
- _Verificación vitest:_ `test_citation_chip_is_a_secondary_badge_and_answer_has_no_card`
  (`MessageBubble.test.tsx`) — test EXISTENTE, **cuerpo modificado** (`<a>`/`target` → `<button>` sin `href`)

#### Scenario: sin panel conectado la cita inline no es interactiva

- **GIVEN** un `answer` con la cita `[1]` y una fuente, sin `onOpenSources`
- **WHEN** se renderiza `MessageBubble`
- **THEN** `cite-chip-1` no es `<a>` ni `<button>`, no tiene `href` y no está en el orden de tabulación
- _Verificación vitest:_ `test_citation_chip_is_inert_without_a_sources_panel`

#### Scenario: cada fuente deduplicada produce una tarjeta de SourceGroupList que no es enlace, sin "Fuente #N"

- **GIVEN** `sources={[{source_url:'s3://b/a.pdf', chunk_index:1}, {source_url:'s3://b/b.pdf', chunk_index:3}]}` sin `onOpenSources`
- **WHEN** se renderiza `MessageBubble`
- **THEN** existen exactamente dos elementos `data-testid="source-group"`, ninguno es `<a>` ni contiene un
  `href` o `target="_blank"`
- **AND** ningún nodo del DOM contiene el texto literal "Fuente #1" ni "Fuente #3"
- _Verificación vitest:_ `test_message_bubble_renders_one_citation_per_source` (`MessageBubble.test.tsx`,
  renderiza el `MessageBubble` del GIVEN) y `test_renders_correct_number_of_groups`
  (`SourceGroupList.test.tsx`) — ambos **cuerpo modificado** (la aserción de enlace se invierte)

#### Scenario: ningún elemento de la superficie de citas enlaza a un source_url

- **GIVEN** un `MessageBubble` con citas `[1]` y `[2]` y el `SourcesDrawer` abierto con esas dos fuentes
- **WHEN** se recorren todos los elementos con atributo `href`
- **THEN** ninguno tiene como valor un `source_url` de la respuesta y ninguno lleva `target="_blank"`
- _Verificación vitest:_ `test_no_citation_surface_links_to_a_source_url` (`ChatPanel` con drawer)

#### Scenario: con onOpenSources provisto, las tarjetas no se duplican inline

- **GIVEN** `<MessageBubble ... onOpenSources={fn} />` con al menos una fuente
- **WHEN** se renderiza
- **THEN** no existe ningún `data-testid="source-group"` dentro de `MessageBubble` (las tarjetas
  viven en `SourcesDrawer`, no en el bubble)
- _Verificación vitest:_ `MessageBubble.test.tsx`

#### Scenario: la respuesta conserva la jerarquía tipográfica del markdown

- **GIVEN** un `answer` con `## Técnicas`, una lista `- **Consultar**: …`, una lista numerada, un
  bloque de código, una tabla y una cita `>`
- **WHEN** se renderiza `MessageBubble`
- **THEN** el `h2` lleva `text-body-lg` y `font-bold`; el `ul` lleva `list-disc pl-6`; el `ol`
  `list-decimal pl-6`; el `pre` `overflow-x-auto`; la tabla está envuelta en un `overflow-x-auto`
- **AND** una cita `[source: X]` dentro de un ítem de lista y dentro de un título sigue siendo un
  `cite-chip-{n}` inline
- _Verificación vitest:_ `test_headings_render_bold_at_body_size`,
  `test_unordered_list_has_disc_bullets`, `test_ordered_list_has_decimal_numbers`,
  `test_nested_list_keeps_its_own_indent`, `test_code_block_scrolls_in_place_and_inline_code_is_tinted`,
  `test_table_is_wrapped_in_a_horizontal_scroller`, `test_blockquote_has_a_left_rule_and_muted_text`,
  `test_links_keep_href_get_link_styling_and_unsafe_protocols_stay_stripped`,
  `test_citations_stay_inline_inside_a_list_item_and_a_heading` (`MessageBubble-markdown.test.tsx`)

#### Scenario: un token largo no ensancha la respuesta

- **GIVEN** un `answer` con un nombre de archivo de más de 50 caracteres sin espacios
- **WHEN** se renderiza `MessageBubble`
- **THEN** el contenedor de la respuesta lleva `min-w-0` y `break-words` y no lleva ninguna clase `prose`
- _Verificación vitest:_ `test_answer_column_shrinks_and_wraps_long_tokens_without_dead_prose`
  (`MessageBubble-markdown.test.tsx`)

#### Scenario: un nombre de archivo de Drive con pares de guiones bajos se vuelve chip

- **GIVEN** las fuentes `Copia_de_Tekiio_-_Contrato_firmado_-_Propuesta_Comercial_Lopez_Hnos_1.pdf` y
  `Copia_de_Tekiio_-_Solicitud_de_firma_-_Propuesta_Comercial_Grupo_Cordeiro-ecordeiro_grupocordeiro.com.ar.pdf`
- **AND** un `answer` con una lista numerada con negritas que cita la primera y la segunda con el
  marcador `KW` en `[source: X]` o en `(source: X)`
- **WHEN** se renderiza `MessageBubble`
- **THEN** cada ítem contiene su `cite-chip-{n}` (1 y 2), las negritas siguen siendo `strong`
- **AND** el DOM no contiene `[source:` ni `(source:`, no hay ningún `em`, y ningún fragmento del nombre
  de archivo (`Tekiio`, `Propuesta`) aparece como texto
- _Verificación vitest:_ `test_drive_filenames_with_underscore_pairs_become_chips_in_a_bold_numbered_list`
  (`it.each`, `MessageBubble-citations-before-markdown.test.tsx`)

#### Scenario: el énfasis real de la prosa se conserva junto a una cita

- **GIVEN** una fuente `Copia_de_Tekiio_-_Contrato_firmado_-_Propuesta_Comercial_Lopez_Hnos_1.pdf`
- **WHEN** se renderiza `"Es _importante_[source: X] y *clave* (source: X)."`
- **THEN** `importante` y `clave` están en un `em`, y hay dos `cite-chip-1`
- _Verificación vitest:_ `test_real_emphasis_next_to_a_citation_still_renders_as_markdown`

#### Scenario: la cita se resuelve en cualquier elemento del markdown

- **GIVEN** una fuente con nombre de Drive
- **WHEN** el marcador aparece dentro de un título, una celda de tabla, el texto de un enlace, una negrita,
  una itálica, una cita `>`, código en línea o un bloque de código
- **THEN** ese elemento contiene `cite-chip-1` y ningún delimitador del token queda visible
- _Verificación vitest:_ `test_citation_token_becomes_a_chip_in_every_markdown_context` (`it.each`)

#### Scenario: un delimitador suelto o un token ajeno se renderiza como texto

- **GIVEN** un `answer` que contiene un delimitador de token sin su par, o un token completo cuyo `n` no
  es un grupo de la respuesta
- **WHEN** se renderiza `MessageBubble`
- **THEN** el render no falla, ese texto aparece tal cual y no hay ningún chip para él
- _Verificación vitest:_ `test_stray_delimiter_or_foreign_token_renders_as_text` (`it.each`)

#### Scenario: un marcador no resuelto sigue su regla de siempre

- **GIVEN** una fuente `a.pdf`
- **WHEN** se renderiza `"Ver (fuente: el manual del proveedor) y [source: ghost.pdf]."`
- **THEN** `(fuente: el manual del proveedor)` aparece intacto, `[source: ghost.pdf]` no aparece y no
  hay ningún chip
- _Verificación vitest:_ `test_unresolved_markers_keep_their_rule_before_markdown`

#### Scenario: el énfasis pegado a un marcador no resuelto se conserva

- **GIVEN** una fuente con nombre de Drive y ninguna fuente `ghost.pdf`
- **WHEN** se renderiza `"Contrato **firmado [source: ghost.pdf]** ayer."` o
  `"Es _importante_[source: ghost.pdf]x fin."`
- **THEN** `firmado` está en un `strong` e `importante` en un `em`, respectivamente
- **AND** la columna de la respuesta no contiene `**` ni `_`, ni `ghost.pdf`, ni ningún delimitador de
  token, y no hay ningún chip
- _Verificación vitest:_ `test_emphasis_next_to_an_unresolved_marker_still_renders_as_markdown`
  (`it.each`, `MessageBubble-citations-before-markdown.test.tsx`)

#### Scenario: un marcador no resuelto dentro de código se muestra tal cual

- **GIVEN** una fuente con nombre de Drive y ninguna fuente `ghost.pdf`
- **WHEN** un bloque de código cercado, un bloque indentado o un código en línea contiene
  `firmado [source: X]` y `pendiente [source: ghost.pdf]`
- **THEN** ese código contiene el texto `pendiente [source: ghost.pdf]` tal cual
- **AND** la cita resuelta del mismo código sigue siendo `cite-chip-1`, y ningún delimitador de token
  queda visible
- _Verificación vitest:_ `test_unresolved_marker_inside_code_renders_verbatim` (`it.each`)

#### Scenario: reabrir una conversación persistida con nombres de Drive muestra chips que abren su grupo

- **GIVEN** un turno persistido cuyo `answer` cita dos nombres de Drive con pares `_…_`
- **WHEN** `ChatPanel` lo carga del servidor y se activa `cite-chip-2`
- **THEN** el panel de fuentes se abre con foco en el grupo 2, cuyo nombre es el del segundo documento
- _Verificación vitest:_ `test_persisted_turn_with_drive_filenames_opens_the_right_group`
  (`ChatPanel.test.tsx`)

#### Scenario: el token de descarga se vuelve un botón con onDownloadSource

- **GIVEN** `answer = "- [BRD Ripio.pdf](#kb-source/3f2c1a9e-0b1d-4c2e-9f00-123456789abc)"` y `onDownloadSource = fn`
- **WHEN** se renderiza `MessageBubble` y se activa el control con click, con Enter y con Espacio
- **THEN** es un `<button type="button">` sin `href`, con `aria-label="Descargar BRD Ripio.pdf"`, no hay ningún `<a>` en el DOM, y `fn` se llamó tres veces con `"3f2c1a9e-0b1d-4c2e-9f00-123456789abc"`
- _Verificación vitest:_ `test_kb_source_link_renders_a_download_button_with_the_prop` (`MessageBubble-markdown.test.tsx`)

#### Scenario: sin onDownloadSource el token es texto inerte

- **GIVEN** el mismo `answer` sin `onDownloadSource`
- **WHEN** se renderiza `MessageBubble`
- **THEN** el nombre se ve como texto en un `<span>`, sin `href`, no es `<a>` ni `<button>` y no está en el orden de tabulación
- _Verificación vitest:_ `test_kb_source_link_is_inert_text_without_the_prop`

#### Scenario: cualquier otro href queda como hoy

- **GIVEN** enlaces `https://ejemplo.com`, `#seccion`, `#kb-source/no-es-uuid` y `#kb-source/<uuid>/extra`, con `onDownloadSource` presente
- **WHEN** se renderiza `MessageBubble`
- **THEN** los cuatro son `<a>` con su `href` original y el estilo de enlace, y `onDownloadSource` nunca se llama
- _Verificación vitest (mutación obligatoria del anclaje `^…$` del patrón):_ `test_only_the_exact_kb_source_pattern_is_intercepted`

#### Scenario: el urlTransform por defecto conserva el href de fragmento

- **GIVEN** react-markdown con el `urlTransform` por defecto
- **WHEN** se renderiza `[x](#kb-source/<uuid>)` con un renderer `a` espía
- **THEN** el renderer recibe `href === "#kb-source/<uuid>"` sin alteraciones
- _Verificación vitest:_ `test_default_url_transform_keeps_the_kb_source_fragment`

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
→ el usuario escribe y envía una pregunta → aparece el `Spinner` →
aparece la respuesta con `answer`, al menos una tarjeta de fuente con el texto de su fragmento
(producida por `SourceGroupList` o, si el drawer está conectado, accesible al abrir el pill
"Fundamentado en N fuentes") y el `ConfidenceBadge`. La tarjeta MUST NOT ser un enlace. El test MUST
usar un backend de test que responda `POST /query` con `conversation_id` y `message_id` (además de
`answer`/`sources`/`confidence`), y cuyas `sources` lleven `text`, para que `ChatPanel` pueda adoptar
la identidad de turno para seguimiento.

(Previously, `fragmentos-en-panel-de-fuentes`: exigía "al menos una tarjeta enlazada de fuente" y que
"una fuente enlazada" fuera alcanzable; el mock no llevaba `text`.)

(Previously, `hide-chat-collection-selector`: el flujo incluía *"`/chat` resuelve un `activeCollectionId`"* y el WHEN
*"selecciona proyecto"*; el chat ya no ofrece ni autoselecciona colección.)

(Previously: exigía "al menos una `SourceCitation`" y un `<a>` verificado directamente en el
bubble; el componente no existe y la fuente puede vivir detrás del drawer.)

#### Scenario: analyst pregunta y ve respuesta con el texto de la fuente y confidence

- GIVEN mock OIDC con `roles: {'proj-test': 'analyst'}`, `project_ids: ['proj-test']`
- AND mock backend que retorna `{ answer: '...', sources: [{source_url:'teoria-musical.pdf', chunk_index:1, text:'Un acorde mayor...'}], confidence: 0.75, conversation_id: 'c-1', message_id: 'm-1', status: 'ok' }`
- WHEN el usuario navega, escribe y envía una pregunta (no hay ningún control de colección que elegir)
- THEN aparece el `Spinner`, luego la respuesta, y la tarjeta de la fuente muestra "Un acorde mayor..." (inline o vía
  el pill "Fundamentado en N fuentes" que abre el drawer), sin ningún `link` a `teoria-musical.pdf`
- AND el `ConfidenceBadge` muestra "Alta"
- _Verificación playwright:_ `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`
  (`analyst-flow.spec.ts`) — **cuerpo modificado** (antes buscaba `getByRole("link", { name: /teoria-musical\.pdf/ })`;
  ahora afirma que ese link no existe)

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

La burbuja de la pregunta del usuario en `ChatPanel` (tanto pendiente como en historial) MUST
alinearse a la derecha y resolver al par Secondary Container — `bg-secondary` con texto
`text-on-secondary-container` —, radio 28 y body-lg regular. MUST NOT resolver a
`bg-nav`/`text-nav-foreground` (Surface/On Surface, el par opuesto) ni al relleno Secondary
`bg-accent`/`text-accent-foreground`. El nombre del requirement se conserva por trazabilidad; ya no
describe el par.
(Previously: la burbuja MUST resolver a `bg-accent`/`text-accent-foreground`, fondo celeste
`#9fcbf2` con texto `#09293b`.)

#### Scenario: la burbuja de usuario usa el par Secondary Container

- **GIVEN** `ChatPanel` con al menos una pregunta pendiente o en historial
- **WHEN** se inspecciona su burbuja
- **THEN** lleva `bg-secondary` y `text-on-secondary-container`, y NO lleva `bg-accent`, `bg-nav`
  ni `text-nav-foreground`
- _Verificación vitest:_ `test_user_question_bubble_uses_secondary_container_pair` — reemplaza a
  `test_user_question_bubble_uses_accent_token_pair_not_nav`

---

### Requirement: e2e-regression-gate-against-pre-change-control (agregado por `figma-support-agent-migration`)

`app/(app)/chat/page.tsx` tiene 4 fallos E2E preexistentes en `analyst-flow.spec.ts`
(`collectionIds.length > 1`, los 4 empiezan en `getByRole("combobox")`) desde el lote #1. Antes de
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
`onConversationAdopted?: (conversationId: string, collectionId: string | null) => void` y MUST invocarla desde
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
  no es el `activeCollectionId` vigente, MUST NOT prefetchear ni navegar. `ChatPanel` se RE-RENDERIZA
  (no se remonta) cuando solo cambia `collectionId`, de modo que una consulta emitida antes de un cambio
  de colección resuelve después, y arrastrar el URL a una conversación que el usuario emitió
  bajo otro contexto es la misma clase de tirón que la guarda de desmontaje impide.
  (`hide-chat-collection-selector`: hoy **ningún** camino de producción cambia la colección activa
  —se retiraron el desplegable y la autoselección, y `collectionStore.clear()` no tiene llamador—, así
  que esta guarda no puede dispararse desde la UI. El MUST se **conserva**: es gratis mientras esté
  inerte, y su destino lo decide el diseño posterior de área + múltiples colecciones, que es el que
  puede volver a hacer cambiable el contexto.)
  (Corrección A5: este bullet justificaba la guarda diciendo que sin ella la página prefetchearía
  `['conversation', <proyecto nuevo>, <conversación del proyecto viejo>]`. **Esa clave cruzada no
  existe** — la clave es `['conversation', conversationId]` y no lleva proyecto, así que el prefetch
  cruzado que el párrafo describía es inconstruible. El MUST se conserva; lo que se retira es una
  justificación falsa, que es peor que ninguna porque induce a re-agregar el proyecto a la clave.)
- **NO tener ningún proyecto seleccionado NO es un contexto abandonado, y MUST NOT bloquear la
  canonicalización.** Sin proyecto no hay contexto emisor que haya cambiado: no hay nada de qué
  cambiar. Una guarda escrita como *"hay `activeCollectionId` vigente **y** coincide"* deja al titular
  de conjunto vacío —cuyo `GET /collections` devuelve `[]` para siempre
  (`conversation-endpoints §el-titular-de-conjunto-vacio-alcanza-su-propio-historial`)— con una
  pestaña `?new=1` que responde y **nunca** canonicaliza, o sea exactamente el URL obsoleto de
  control primario muerto que este requirement existe para cerrar. La verificación de contexto emisor
  MUST por lo tanto no aplicarse cuando no hay ningún proyecto seleccionado.

`ChatPanel` MUST anunciar el proyecto con el que la mutación fue EMITIDA, y MUST NOT leerlo de su
prop `collectionId` vigente: mientras la mutación está pendiente TanStack re-lee `onSuccess` del ÚLTIMO
render (`useMutation.js:20-21` -> `mutationObserver.js:34-35` -> `mutation.js:123`), así que después
de un switch esa prop ya es el proyecto al que el usuario cambió y la comparación de la página sería
una tautología. `lib/api/useQueryKnowledge.ts` MUST por lo tanto reenviar a su caller las `variables`
de la mutación —que TanStack captura una vez por mutación y nunca reescribe— y `ChatPanel` MUST leer
`variables.collection_id`.

**`variables.collection_id` es la entrada de la MUTACIÓN, no un campo del body.** `variables` es
`QueryInput`, no `QueryRequest`: el payload de `/query` MUST NOT transportar `collection_id`
(`use-query-knowledge-mutation-solo-en-lib-api`; `api-endpoints` → `post-query`). Se dice acá porque
la cláusula de arriba es el único lugar del spec donde `collection_id` sigue siendo legítimo, y leerla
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

- GIVEN un usuario cuyo catálogo de proyectos es vacío —`GET /collections` devuelve `[]`— en
  `/chat?new=1`
- WHEN hace una pregunta y `/query` responde con un `conversation_id` nuevo
- THEN los turnos se prefetchean y el URL pasa a `/chat/{conversation_id}`
- _Verificación vitest:_ `test_new_param_url_is_canonicalized_with_no_project_selected`

#### Scenario: el panel anuncia el proyecto con el que se emitió la mutación

- GIVEN `ChatPanel` montado con `collectionId="p-issuing"` y una consulta en vuelo
- WHEN el panel es re-renderizado con `collectionId="p-switched"` y solo entonces la mutación resuelve
- THEN `onConversationAdopted` es invocada con `"p-issuing"`, no con `"p-switched"`
- _Verificación vitest:_ `test_adoption_announces_the_project_the_mutation_was_issued_with`

#### Scenario: `useQueryKnowledge` reenvía a su caller las variables emisoras

- GIVEN un `useQueryKnowledge` real con una mutación en vuelo emitida con `collection_id: "p-issuing"`
- WHEN el componente se re-renderiza antes de que la mutación resuelva
- THEN el `onSuccess` que corre es el del ÚLTIMO render y recibe igual las `variables` con
  `collection_id: "p-issuing"` — las dos mitades del mecanismo en las que se apoya la guarda
- _Verificación vitest:_ `test_caller_on_success_receives_the_variables_the_mutation_was_issued_with`

#### Scenario: el URL de una pestaña `?new=1` se canonicaliza después de la primera respuesta

- GIVEN el usuario está en `/chat?new=1` y hace una pregunta
- WHEN el servidor responde con `conversation_id: "conv-adopted-1"`
- THEN la página llama `router.replace("/chat/conv-adopted-1")` exactamente una vez
- _Verificación vitest:_ `test_new_param_url_is_canonicalized_after_first_answer`

#### Scenario: los turnos se prefetchean ANTES de la navegación que canonicaliza

- GIVEN el usuario está en `/chat?new=1` y hace una pregunta
- WHEN el servidor responde y el prefetch de los turnos está todavía en vuelo
- THEN `prefetchQuery` fue llamado con la clave `['conversation', conversationId]` y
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

(Previously: el bullet "Proyecto cambiado" decía *"una consulta emitida antes de un switch del `CollectionSelector` resuelve después"*; el componente se borró en `hide-chat-collection-selector`.)

### Requirement: chat-composer-drops-new-chat-button (agregado por `figma-conversation-chrome`)

`ChatComposer` MUST NOT renderizar un control "＋ Nuevo chat". La acción equivalente es
`+ Nueva consulta` en el sidebar (`sidebar-consultas-shell`, `frontend-app-shell`), alcanzada vía
`/chat?new=1`.

(Previously, `chat-shell-unificado`: la referencia era
`sidebar-agente-de-soporte-variant-renders-conversation-list`, retirado con la variante de `/chat`.)

#### Scenario: ChatComposer no renderiza control de nuevo chat

- GIVEN `ChatComposer` renderizado con cualquier prop
- WHEN el DOM es inspeccionado
- THEN no existe ningún elemento con el nombre accesible o texto "＋ Nuevo chat"
- _Verificación vitest:_ `test_chat_composer_does_not_render_new_chat_button`

---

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
`/collections/undefined/conversations` pasa "se llamó a apiClient" y falla en producción
exactamente como hoy.
(Previously: el requirement y su verificador ya decían "collection" en el nombre, pero la
aserción seguía comparando contra la subcadena literal `/projects/`, que dejó de ser la ruta de
colección real tras `adr-040-rename-restante`.)

- GIVEN el hook montado como arriba, con y sin una colección activa en el store
- WHEN la query se resuelve
- THEN ninguna URL pasada a `apiClient` contiene la subcadena `/collections/`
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

### Requirement: conversation-turns-load-from-server-on-mount (agregado por `figma-conversation-domain`)

`ChatPanel` MUST aceptar un `conversationId?: string | null` opcional. Al montar (o cuando
`conversationId` resuelto cambia), MUST cargar los turnos vía `GET /conversations/{conversationId}` y
usarlos como historial inicial en lugar de `useState<ChatMessage[]>([])`. Cada turno persistido MUST
mapearse a un `ChatMessage` con `id: string` (el `id` de turno del servidor, ya NO
`Date.now(): number`); `openSourcesForMessageId` y las claves de `feedback` MUST ser
`string | null` / `Record<string, ...>` consistentemente.

**El `projectId` requerido se retira de la carga de turnos.** La ruta ya no lo lleva y no hay valor
que pasarle: para el titular de conjunto vacío (`conversation-endpoints` A3.2) no existe ninguno. Si
`ChatPanel` conserva un `collectionId` por otra razón —clave de caché de la mutación, identidad del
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
  `a visible turn carries its feedback`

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
- _Verificación playwright:_ `feedback_vote_survives_a_reload`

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

### Requirement: las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada

**`app/(app)/chat/page.tsx` y `app/(app)/chat/[conversationId]/page.tsx` MUST montar `ChatPanel` —con
su transcript y su composer— exista o no un `activeCollectionId`.** Ninguna de las dos MUST renderizar
*"Seleccioná un proyecto para comenzar."* ni ningún mensaje equivalente en su lugar.

**La precondición de las rutas de chat es la SESIÓN**, el mismo eje que el sidebar ya aplica al
historial por persona (`AppSidebarClient.tsx:128`, `isPreconditionResolved={isAuthed}`). Hoy las dos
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

---

### Requirement: attach-project-id-se-captura-al-emitir-la-consulta-no-al-resolverla (agregado por `nueva-consulta-en-proyecto-personal`)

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

### Requirement: un-put-de-agrupamiento-fallido-mientras-la-pagina-sigue-montada-MUST-mostrar-un-toast-de-error (agregado por `nueva-consulta-en-proyecto-personal`)

Distinto del salteo silencioso de arriba: si la página `/chat?new=1` SIGUE montada cuando el `PUT`
de `useAssignConversationToProject` rechaza (el proyecto se borró en otra pestaña, error de red, un
500), el agrupamiento MUST hacerse visible — un toast de error — y MUST NOT desaparecer sin ningún
indicio, que es lo que ocurría antes de esta corrección: la conversación quedaba sin agrupar y nada
en pantalla lo decía. El propio docblock de `useAssignConversationToProject.ts` documenta que un 404
se RELAYA porque "the caller must say so"; este requirement es esa obligación desde el lado de quien
llama.

No lleva toast de ÉXITO: a diferencia de `ConversationProjectPickerFlow` (donde el usuario elige un
proyecto de un menú y espera confirmación), acá el agrupamiento es un efecto colateral de hacer una
pregunta — un toast en cada respuesta sería ruido no pedido, mientras que el silencio en el fallo es
el defecto real.

#### Scenario: el PUT de agrupamiento falla mientras la página sigue montada

- GIVEN la usuaria activó la barra del proyecto A, hizo una pregunta y la página sigue montada
  cuando la respuesta resuelve
- WHEN el `PUT` de agrupamiento (`useAssignConversationToProject`) rechaza
- THEN se muestra un toast de error ("No se pudo agregar la conversación al proyecto.") y la
  conversación queda sin agrupar de forma visible, nunca en silencio
- _Verificación vitest:_ `test_assign_conversation_to_project_error_shows_toast` (`ChatPage.test.tsx`).

### Requirement: los-controles-negativos-de-copy-cubren-tambien-el-texto-renombrado

Un control negativo escrito contra una cadena **literal** queda ciego cuando esa cadena se renombra,
y eso **MUST** tratarse en el mismo commit que la renombra.

El caso concreto: `las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada` incluye el scenario
*"el mensaje de 'seleccioná un proyecto' no queda en ninguna de las dos rutas"*, y su verificador
`test_neither_chat_route_asks_the_user_to_select_a_project` busca el texto **"Seleccioná un
proyecto"**. Con la copy renombrada, ese test seguiría **verde** aunque una ruta de chat volviera a
renderizar *"Seleccioná una colección"*: pasaría a proteger una cadena muerta.

El control **MUST** cubrir las dos formas —la vieja y la renombrada—, y el requirement que lo contiene
**MUST NOT** debilitarse: las dos rutas de chat siguen montando `ChatPanel` exista o no colección
activa, y ninguna precondición de colección o de área MUST ocupar el lugar de la compuerta retirada.

Este requirement es **general para este ciclo**, no una excepción: cualquier otro control negativo
que dependa de una cadena renombrada por este cambio MUST actualizarse igual.

#### Scenario: el control negativo de las rutas de chat cubre las dos formas de la copy

- **GIVEN** las dos rutas de chat con `GET /collections` devolviendo `[]`
- **WHEN** cada una renderiza
- **THEN** no aparece ni "Seleccioná un proyecto" ni "Seleccioná una colección" ni equivalente
- _Verificación vitest:_ `test_neither_chat_route_asks_the_user_to_select_a_project` — **EXISTENTE**
  (mata al mutante que restituye el cartel con la copy nueva, que hoy sobrevive)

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

### Requirement: chat-contrato-visual-del-rebrand

El composer MUST ser un campo outlined de 50px de alto, radio 4, con el placeholder al 50% de
opacidad, y un botón `Enviar` de 102×48 y radio 12; deshabilitado, el botón MUST pintar la state
layer On Surface al 10% con el contenido al 38%. La affordance `Fundamentado en N fuentes` MUST
llevar ícono `manage_search` de 20, texto 14 Medium en color Secondary y chevron. Los controles de
feedback MUST ser íconos de 20 separados 16. Debajo de una respuesta MUST NOT renderizarse chips de
seguimiento mientras el contrato no traiga sugerencias generadas para esa conversación. Ninguna de
estas reglas cambia el comportamiento normado del composer ni de las respuestas.

(Previously, `chat-shell-unificado`: decía *"Los follow-ups MUST usar el mismo estilo de chip de
sugerencia del estado vacío (`support-agent-answer-experience`)"*, sobre un conjunto fijo de tres
preguntas que se mostraba bajo toda respuesta sin derivarse de la conversación.)

#### Scenario: el botón Enviar deshabilitado usa la state layer, no opacidad del botón entero

- **GIVEN** `ChatComposer` con la pregunta vacía
- **WHEN** se inspecciona el botón
- **THEN** está deshabilitado, su texto es `Enviar`, y su fondo es la state layer On Surface al 10%
- _Verificación vitest:_ `test_disabled_send_button_uses_on_surface_state_layer` (`ChatComposer.test.tsx`)

#### Scenario: la affordance de fuentes usa el color Secondary

- **GIVEN** una respuesta con 3 fuentes
- **WHEN** se inspecciona `Fundamentado en 3 fuentes`
- **THEN** lleva `text-accent` (rol Secondary) y conserva su comportamiento de abrir el drawer
- _Verificación vitest:_ `test_fundamentado_affordance_uses_secondary_color` (`MessageBubble.test.tsx`)

#### Scenario: una respuesta no muestra chips de seguimiento fijos

- **GIVEN** `ChatPanel` con una pregunta respondida
- **WHEN** se inspecciona la transcripción
- **THEN** la respuesta está en el DOM y no hay ninguno de los tres textos fijos de "conciliación
  bancaria" ni ningún botón con forma de chip (`rounded-[20px]`) en la transcripción
- _Verificación vitest:_ `test_an_answered_turn_renders_no_static_follow_up_chips` (`ChatPanel.test.tsx`;
  reemplaza a `test_follow_up_chips_use_captured_design_copy_not_the_t3_09_placeholder`, que fijaba
  la copia de los chips retirados)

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

### Requirement: la-pregunta-de-cada-turno-queda-fija-mientras-se-lee-su-respuesta

En la transcripción de `ChatPanel`, cada turno (pregunta + lo que la responde: la respuesta, el
reintento de un turno fallido o la fila "Procesando" de una pregunta en vuelo) MUST renderizar
dentro de su propio contenedor, y la pregunta MUST quedar **fija en el borde superior de la
transcripción** mientras el lector está dentro de ese turno; al entrar en el turno siguiente, la
pregunta fija MUST pasar a ser la de ese turno. El fijado MUST ser CSS y MUST NOT depender de
listeners de scroll: una **barra fijada** `position: sticky; top: 0` dentro de una **pista
superpuesta** (`absolute inset-0`) que abarca el turno y es su bloque contenedor, de modo que el
borde inferior del propio turno la libera.

- **Superpuesta, sin ocupar lugar en el flujo.** Fijar o liberar un turno MUST NOT cambiar nada del
  flujo de la transcripción: la burbuja de la pregunta en el flujo MUST ser siempre el mismo
  elemento, con las mismas clases y el texto completo, y la barra fijada MUST montarse dentro de la
  pista absoluta, marcada `[overflow-anchor:none]`. (Antes la propia fila sticky se recortaba al
  fijarse; ese cambio de alto en el flujo disparaba el scroll anchoring de Chromium, que volvía a
  exponer el centinela y la liberaba, en un bucle en cada frame sin ninguna entrada.)
- **Respaldo opaco.** La barra fijada MUST ocupar el ancho de la transcripción con el fondo de la
  página (`bg-background`) y la burbuja compacta alineada a la derecha, por encima del contenido
  del turno (`z-10`), de modo que el texto de la respuesta nunca se vea a través. La pista es
  `pointer-events-none`: sólo la barra recibe el puntero. Los popovers y tooltips (portaleados)
  quedan por encima.
- **Estado "fijada".** MUST detectarse con un `IntersectionObserver` sobre un centinela en el
  borde superior del turno, con la transcripción como raíz: la pregunta está fijada cuando el
  centinela salió de la raíz **por arriba** (no intersecta y su borde está sobre el de la raíz). Un
  turno debajo del viewport no está fijado; sin `IntersectionObserver` ningún turno se fija.
- **Preguntas largas.** La burbuja compacta de la barra MUST recortarse a dos líneas
  (`line-clamp-2`); la del flujo MUST mostrar siempre el texto completo.
- **Volver al inicio.** La burbuja compacta MUST ser un `<button>` con nombre accesible
  `Ir al inicio de la consulta: {pregunta}`, operable con teclado, que desplaza **sólo la
  transcripción** (`Element.scrollTo`, nunca `scrollIntoView`) hasta el inicio de ese turno —
  suave, o instantáneo con `prefers-reduced-motion: reduce`— y mueve el foco al turno. Sin fijar no
  hay barra ni botón.
- **Foco.** Si el turno se libera por cualquier camino (el click, PageUp, flechas, el
  desplazamiento automático, un turno de arriba que cambia de alto) mientras el foco está dentro de
  la barra, el foco MUST pasar al turno antes de que la barra se desmonte, nunca caer a `<body>`;
  un foco fuera de la barra MUST NOT moverse.
- **Sin duplicar.** El texto de la pregunta MUST existir una sola vez en el DOM (la burbuja del
  flujo): la barra lo pinta con contenido generado por CSS (`attr(data-question)`) sobre un `span`
  `aria-hidden`, y lo anuncia por su nombre accesible, de modo que ni la búsqueda en la página ni
  un lector de pantalla lo encuentran dos veces.
- **Un solo scroller.** Ni el turno, ni la fila, ni la pista MUST scrollear: la transcripción sigue
  siendo el único scroller (`frontend-app-shell §el-chat-tiene-un-solo-scroller`), y el
  desplazamiento al final ante una respuesta nueva no cambia.

#### Scenario: cada turno superpone su pregunta fijada sin ocupar lugar en el flujo

- **GIVEN** `ChatPanel` con una conversación de dos turnos
- **WHEN** se inspecciona la transcripción
- **THEN** cada pregunta aparece una sola vez, en una fila `flex justify-end` no sticky cuyo padre
  es el contenedor de su turno, hijo directo de la transcripción, que contiene su respuesta y no la
  del otro turno; el turno tiene como hijo una pista `pointer-events-none absolute inset-0 z-10
  [overflow-anchor:none]`; ni el turno, ni la fila, ni la pista scrollean
- _Verificación vitest:_ `test_each_turn_overlays_its_pinned_question_without_taking_in_flow_space`
  (`ChatPanel.test.tsx`)

#### Scenario: sin fijar, la pregunta es texto completo

- **GIVEN** el centinela del turno dentro de la transcripción
- **WHEN** se inspecciona la burbuja
- **THEN** no es un botón, no lleva `line-clamp-2` y no hay barra fijada
- _Verificación vitest:_ `test_an_unstuck_question_is_plain_text_shown_in_full`

#### Scenario: un turno debajo del viewport no queda fijado

- **GIVEN** el centinela de un turno no intersecta porque está **debajo** de la transcripción
- **WHEN** llega la observación
- **THEN** no hay barra fijada ni botón
- _Verificación vitest:_ `test_a_sentinel_below_the_viewport_does_not_stick_the_question`

#### Scenario: fijado, el turno muestra una barra opaca con la pregunta recortada a dos líneas

- **GIVEN** el centinela del turno salió de la transcripción por arriba
- **WHEN** llega la observación
- **THEN** la pista del turno contiene una barra `pointer-events-auto sticky top-0 bg-background
  justify-end` con un botón nombrado con la pregunta cuyo contenido `line-clamp-2` la pinta desde
  `data-question` y es `aria-hidden`; el texto sigue una sola vez en el DOM, el otro turno no tiene
  barra, y volver a entrar el centinela la retira
- **AND** el observador usa la transcripción como raíz
- _Verificación vitest:_ `test_a_stuck_turn_shows_an_opaque_pinned_bar_with_its_question_clamped_to_two_lines`

#### Scenario: fijar el turno no cambia la burbuja del flujo

- **GIVEN** la burbuja de un turno sin fijar
- **WHEN** el turno se fija y después se libera
- **THEN** la burbuja es el mismo elemento, con la misma etiqueta y las mismas clases (sin
  `line-clamp-2`), y su fila conserva sus clases
- _Verificación vitest:_ `test_the_in_flow_bubble_never_changes_when_the_turn_sticks`

#### Scenario: el nombre accesible de la barra lleva su propia pregunta

- **GIVEN** el turno dos fijado
- **WHEN** se busca el botón de la barra por rol
- **THEN** su nombre accesible es `Ir al inicio de la consulta: pregunta fijada dos`, y no existe uno
  con la pregunta del otro turno
- _Verificación vitest:_ `test_the_pinned_bar_accessible_name_carries_its_own_question`

#### Scenario: el botón lleva al inicio del turno

- **GIVEN** la pregunta fijada de un turno
- **WHEN** se hace click (o Enter con el foco en ella)
- **THEN** la transcripción recibe `scrollTo({ top: <inicio del turno>, behavior: "smooth" })` —o
  `"auto"` con `prefers-reduced-motion: reduce`— y el foco pasa al turno
- _Verificación vitest:_ `test_clicking_the_stuck_question_scrolls_the_transcript_to_its_turn_start`,
  `test_the_stuck_question_is_keyboard_operable_and_honours_reduced_motion`

#### Scenario: liberar el turno con el foco en la barra no pierde el foco

- **GIVEN** el botón de la barra fijada con el foco
- **WHEN** el turno se libera sin pasar por el click
- **THEN** la barra desaparece y el foco está en el turno; con el foco en el composer, el foco no
  se mueve
- _Verificación vitest:_ `test_unsticking_while_the_pinned_bar_has_focus_moves_focus_to_the_turn`,
  `test_unsticking_never_steals_focus_from_outside_the_pinned_bar`

#### Scenario: la pregunta en vuelo también se fija

- **GIVEN** una pregunta enviada y todavía sin respuesta
- **WHEN** se inspecciona su turno y su centinela sale por arriba
- **THEN** el turno contiene el spinner y la pista superpuesta, y muestra el botón de la barra
  nombrado con la pregunta en vuelo
- _Verificación vitest:_ `test_the_pending_question_is_pinned_like_any_other_turn`

#### Scenario: en un navegador real la pregunta queda pegada al borde y cambia al siguiente turno

- **GIVEN** `/chat/conv-pin-001` en 1280×720 con cuatro turnos más altos que la transcripción
- **WHEN** se desplaza la transcripción 300px dentro del turno 2, y después dentro del turno 3
- **THEN** el borde superior de la barra fijada del turno 2 coincide con el de la transcripción
  (±1px), su botón está recortado, la barra pinta un fondo no transparente del ancho de la
  transcripción; dentro del turno 3 la que coincide es la del turno 3 y la del turno 2 quedó por
  encima; el documento y el `<main>` no se movieron
- _Verificación Playwright:_ `test_the_question_of_the_turn_being_read_is_pinned_to_the_top_of_the_transcript`
  (`tests/e2e/chat-pinned-question.spec.ts`)

#### Scenario: el final del propio turno empuja la barra fijada

- **GIVEN** la transcripción con sólo 20px del turno 2 bajo su borde superior
- **WHEN** se mide la barra fijada del turno 2
- **THEN** su borde inferior no pasa del borde inferior del turno (±1px) y su borde superior quedó
  por encima del de la transcripción: no se superpone al comienzo del turno 3
- _Verificación Playwright:_ `test_the_pinned_bar_is_pushed_away_by_the_end_of_its_own_turn`

#### Scenario: click en la pregunta fijada vuelve al inicio del turno en el navegador

- **GIVEN** la transcripción 400px dentro del turno 2
- **WHEN** se hace click en el botón de la barra fijada
- **THEN** el borde superior del turno coincide con el de la transcripción (±1px), la barra
  desaparece y el turno tiene el foco
- _Verificación Playwright:_ `test_clicking_the_pinned_question_returns_to_the_start_of_its_turn`

#### Scenario: una pregunta larga en reposo dentro de la banda del recorte no oscila

- **GIVEN** `/chat/conv-osc-001` en 1280×720 con una pregunta de nueve líneas (más de 120px más
  alta que dos líneas) en el turno 2, sin fijar
- **WHEN** la transcripción salta a 8px, 60px y `delta − 8`px por debajo del inicio del turno y no
  recibe ninguna entrada durante 1500ms
- **THEN** el estado fijado cambia como mucho una vez, termina fijado, y el `scrollTop` queda quieto
  (±1px) pasados los primeros 500ms; la burbuja compacta mide más de 120px menos que la del flujo
- _Verificación Playwright:_ `test_a_long_pinned_question_does_not_oscillate_when_the_scroller_rests_inside_the_clamp_band`
  (`tests/e2e/chat-pinned-question-no-oscillation.spec.ts`; rojo medido con la burbuja del flujo
  recortada al fijarse: 91 transiciones en 1500ms)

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

---

### Requirement: query-source-transporta-el-texto-opcional-y-la-agrupacion-lo-conserva

`QuerySource` en `types/api.ts` MUST declarar `text?: string`: opcional, porque los turnos anteriores
a este cambio no lo traen (`query-answering §las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual`).
`groupSources` (`lib/citations.ts`) MUST conservar, para cada fragmento de cada grupo, su `text` tal
como llegó (incluida su ausencia), en el mismo orden de aparición; MUST NOT reconstruir el fragmento
con sólo `source_url` y `chunk_index`. La deduplicación por `source_url` y la numeración por primera
aparición no cambian.

#### Scenario: groupSources conserva el texto de cada fragmento

- **GIVEN** `[{source_url:'a.pdf', chunk_index:1, text:'uno'}, {source_url:'b.pdf', chunk_index:0, text:'dos'}, {source_url:'a.pdf', chunk_index:4, text:'tres'}]`
- **WHEN** se llama `groupSources`
- **THEN** el grupo 1 (`a.pdf`) tiene fragmentos con textos `['uno', 'tres']` en ese orden y el grupo 2 (`b.pdf`) `['dos']`
- _Verificación vitest:_ `test_group_sources_preserves_fragment_text_per_chunk` (tests de `lib/citations`)

#### Scenario: un fragmento sin texto sigue sin texto después de agrupar

- **GIVEN** `[{source_url:'a.pdf', chunk_index:1}]` (turno anterior al cambio)
- **WHEN** se llama `groupSources`
- **THEN** el único fragmento del grupo no trae `text` (ni cadena vacía inventada) y el grupo se numera `1`
- _Verificación vitest:_ `test_group_sources_keeps_text_absent_for_legacy_chunks`

#### Scenario: QuerySource acepta citas con y sin texto

- **GIVEN** `types/api.ts` con `QuerySource`
- **WHEN** se asignan `{ source_url: 'a.pdf', chunk_index: 2, text: 'x' }` y `{ source_url: 'a.pdf', chunk_index: 2 }`
- **THEN** ambos compilan (`tsc --noEmit` exit 0)
- _Verificación:_ `tsc --noEmit` (`npm run typecheck`, gate de CI en `.gitlab/ci/lint.yml`) — la forma de una interfaz no es observable desde vitest

---

### Requirement: el-pill-de-fuentes-cuenta-documentos

El N de "Fundamentado en N fuentes" en `MessageBubble` MUST ser la cantidad de **grupos por
documento** de `sources`, calculada con la MISMA función de agrupación que usa el panel de fuentes
(`groupSources`, `lib/citations.ts`). MUST NOT reimplementar la agrupación ni contar
`sources.length`: dos implementaciones son las que permitieron que los dos conteos divergieran.
Con un solo grupo, el texto MUST ser exactamente "Fundamentado en 1 fuente" (singular); con más,
"Fundamentado en N fuentes". Sin fuentes el pill no se renderiza (sin cambios). El nombre accesible
del pill-botón (con `onOpenSources`) MUST llevar el mismo N.

#### Scenario: varios fragmentos por documento cuentan como un documento cada uno

- **GIVEN** `sources` con 10 fragmentos de 4 `source_url` distintos (3+3+3+1)
- **WHEN** se renderiza `MessageBubble`
- **THEN** el pill dice "Fundamentado en 4 fuentes" y no contiene "10"
- _Verificación vitest:_ `test_pill_counts_documents_not_fragments` (`MessageBubble-citations.test.tsx`)

#### Scenario: un solo documento con varios fragmentos usa singular

- **GIVEN** `sources` con 3 fragmentos del mismo `source_url`
- **WHEN** se renderiza `MessageBubble`
- **THEN** el texto del pill es exactamente "Fundamentado en 1 fuente" (no "1 fuentes", no "3 fuentes")
- _Verificación vitest:_ `test_pill_singular_when_all_fragments_come_from_one_document` (aserción exacta: el regex `/Fundamentado en 1 fuente/` de `test_pill_singular_one_fuente` también matchea "1 fuentes")

#### Scenario: el N del pill coincide con las tarjetas que se muestran

- **GIVEN** `sources` con varios fragmentos por documento y sin `onOpenSources` (tarjetas inline)
- **WHEN** se renderiza `MessageBubble`
- **THEN** la cantidad de `data-testid="source-group"` es igual al N del pill
- _Verificación vitest:_ `test_pill_count_matches_the_rendered_source_groups`

#### Scenario: los tests existentes con un fragmento por documento siguen verdes

- **GIVEN** los fixtures actuales (un fragmento por `source_url`)
- **WHEN** se corren contra el pill nuevo
- **THEN** pasan sin cambios — y por eso no verifican este contrato: con fragmentos = documentos, contar uno u otro da lo mismo
- _Verificación vitest:_ `test_pill_shown_when_sources_present`, `test_pill_singular_one_fuente` (`MessageBubble-citations.test.tsx`), `test_pill_becomes_a_button_and_calls_onOpenSources_when_provided`, `test_fundamentado_affordance_uses_secondary_color` (`MessageBubble.test.tsx`) — EXISTENTES, sin cambios

---

### Requirement: las-citas-inline-aceptan-corchetes-y-parentesis-resueltos

`renderAnswerWithCitations(answer, sources)` MUST reconocer como cita inline:

| Forma | Palabra clave (sin distinguir mayúsculas, espacios tolerados) | Si X resuelve | Si X no resuelve |
|---|---|---|---|
| Corchetes `[kw: X]` | `source`, `source_url` | chip `cite` con el índice del grupo | se **descarta** (como hoy) |
| Paréntesis `(kw: X)` | `source`, `source_url`, `fuente` | chip `cite` con el índice del grupo | queda **como texto**, intacto |

"Resuelve" significa que `X` identifica un grupo de `groupSources(sources)` con las reglas de
resolución vigentes, aplicadas por **prioridad** sobre TODOS los grupos (sin distinguir mayúsculas):
1) el título derivado es igual a `X`; 2) `source_url` contiene `X`; 3) `X` contiene el título. Gana la
primera regla con algún acierto, y dentro de ella el primer grupo: un título exacto en un grupo
posterior MUST ganarle a un acierto laxo en uno anterior. Un `X` vacío o compuesto solo por espacios MUST NOT resolver nunca, en ninguna
de las dos formas. En la forma con paréntesis, `X` MAY contener un nivel de paréntesis balanceados
(p. ej. `informe (1).pdf`), y el marcador termina en el paréntesis que cierra al de apertura. El
comportamiento de los corchetes MUST NOT cambiar salvo por la regla de `X` vacío.

#### Scenario: el marcador exacto que emite el generator se vuelve chip (contrato, lado frontend)

- **GIVEN** `sources=[{source_url:'Copia_de_PRIMERO_PASOS_TEKIIO.pdf', chunk_index:0}]`
- **WHEN** se parsea `"Paso uno [source: Copia_de_PRIMERO_PASOS_TEKIIO.pdf]."`
- **THEN** los segmentos son `text "Paso uno "`, `cite 1`, `text "."`
- _Verificación vitest:_ `test_parses_the_exact_marker_the_generator_is_told_to_emit` (`render-answer-citations.test.ts`). Contraparte backend: `test_system_prompt_states_the_exact_citation_marker_the_frontend_parses`

#### Scenario: un paréntesis que resuelve se vuelve chip

- **GIVEN** una fuente `Copia_de_PRIMERO_PASOS_TEKIIO.pdf`
- **WHEN** se parsea `"Paso uno (KW: Copia_de_PRIMERO_PASOS_TEKIIO.pdf)."` para KW en `source`, `source_url`, `fuente`
- **THEN** los segmentos son `text "Paso uno "`, `cite 1`, `text "."`
- _Verificación vitest:_ `test_parenthesized_marker_that_resolves_becomes_a_cite` (`it.each`)

#### Scenario: un paréntesis que no resuelve queda como texto

- **GIVEN** una fuente `a.pdf`
- **WHEN** se parsea `"Ver el manual (fuente: el manual del proveedor) y [source: ghost.pdf]."`
- **THEN** el texto `(fuente: el manual del proveedor)` aparece intacto en un segmento `text`
- **AND** el corchete `[source: ghost.pdf]` se descarta, como hoy, y no hay ningún `cite`
- _Verificación vitest:_ `test_unresolved_parenthesized_marker_stays_as_plain_text`

#### Scenario: un X vacío nunca resuelve

- **GIVEN** una fuente `a.pdf`
- **WHEN** se parsea cada uno de `"x [source: ] y"`, `"x [source:    ] y"`, `"x (source: ) y"`
- **THEN** ningún resultado contiene un segmento `cite`
- _Verificación vitest:_ `test_empty_marker_value_never_resolves` (`it.each`)

#### Scenario: un título exacto le gana a un acierto laxo anterior

- **GIVEN** `sources=[{source_url:'Copia_de_manual.pdf'}, {source_url:'manual.pdf'}]` (grupos 1 y 2)
- **WHEN** se parsea `"Ver [source: manual.pdf]."` y también `"Ver (source: manual.pdf)."`
- **THEN** los segmentos son `text "Ver "`, `cite 2`, `text "."` — no `cite 1`, aunque
  `copia_de_manual.pdf` contenga `manual.pdf`
- _Verificación vitest:_ `test_exact_title_match_beats_an_earlier_substring_match` (`it.each`, `render-answer-citations.test.ts`) (review RELIABILITY-001)

#### Scenario: un nombre con paréntesis se consume entero

- **GIVEN** una fuente `informe (1).pdf`
- **WHEN** se parsea `"Dato (source: informe (1).pdf)."`
- **THEN** los segmentos son `text "Dato "`, `cite 1`, `text "."`, sin `.pdf)` residual
- _Verificación vitest:_ `test_parenthesized_marker_with_balanced_parentheses_in_the_name`

#### Scenario: reabrir una respuesta persistida con paréntesis muestra el chip

- **GIVEN** un `MessageBubble` con `answer="Primero, instalá la app (source: a.pdf)."`, una fuente `a.pdf` y `onOpenSources`
- **WHEN** se renderiza
- **THEN** existe `cite-chip-1` y el texto del DOM no contiene `(source:`
- _Verificación vitest:_ `test_persisted_answer_with_parenthesized_source_renders_a_chip` (`MessageBubble-citations.test.tsx`)

#### Scenario: los corchetes siguen como hoy

- **GIVEN** los casos existentes de `render-answer-citations.test.ts`
- **WHEN** se corren sin modificar
- **THEN** todos pasan (incluido el descarte de un corchete no resuelto)
- _Verificación vitest:_ `test_unmatched_marker_dropped`, `test_source_url_variant_matched`, `test_spaces_tolerant_marker` — EXISTENTES, sin cambios

---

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
- _Verificación vitest:_ `test_no_query_request_reaches_either_endpoint_when_submit_is_blocked`

---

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
- _Verificación vitest:_ `test_stream_reader_reassembles_utf8_split_across_chunks`

#### Scenario: los pings mantienen viva la lectura y el silencio la corta

- **GIVEN** fake timers, `heartbeat_interval_s = 15` y un stream que envía `meta`, pings cada 15 s durante 120 s y luego calla
- **WHEN** corre el lector
- **THEN** no hay timeout mientras llegan pings, y 45 s después del último byte la lectura falla con un error de inactividad identificable
- _Verificación vitest:_ `test_stream_reader_idle_timeout_resets_on_any_byte_including_pings`

#### Scenario: un 503 streaming-disabled cae a /query y se recuerda

- **GIVEN** `/query/stream` responde 503 `…/streaming-disabled` y `/query` responde 200
- **WHEN** el usuario hace dos preguntas seguidas
- **THEN** la primera emite `/query/stream` y luego `/query` con el mismo body y se resuelve; la segunda va directo a `/query`
- _Verificación vitest:_ `test_streaming_disabled_falls_back_to_json_and_is_remembered_for_the_session`

#### Scenario: abortar deja de entregar eventos

- **GIVEN** un stream en vuelo que entregó un `delta`
- **WHEN** se aborta la señal y luego el stream falso entrega otro `delta` y un `final`
- **THEN** ninguno de los dos llega al consumidor
- _Verificación vitest:_ `test_aborted_stream_delivers_no_late_events`

---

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
- _Verificación vitest:_ `test_a_partial_citation_marker_is_held_back_until_complete`

#### Scenario: un corchete suelto largo se libera como texto

- **GIVEN** un delta con `"[" + 301 caracteres sin "]"`
- **WHEN** se renderiza
- **THEN** el texto completo es visible
- _Verificación vitest:_ `test_an_unclosed_bracket_longer_than_the_limit_is_released`

#### Scenario: final reemplaza al texto streameado

- **GIVEN** deltas que suman `"borrador"` y un `final` con `answer: "respuesta final [source: a.pdf]"`
- **WHEN** llega `final`
- **THEN** el turno muestra `"respuesta final"` con su cita y no queda `"borrador"` en el DOM
- _Verificación vitest:_ `test_final_event_replaces_the_streamed_text`

#### Scenario: un error descarta el parcial

- **GIVEN** deltas mostrados y luego un `error` 503
- **WHEN** se procesa el `error`
- **THEN** el texto parcial desaparece y aparece el toast del `detail`
- _Verificación vitest:_ `test_error_event_discards_the_partial_text`

---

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
- _Verificación vitest (mutación obligatoria):_ `test_canonicalization_happens_only_on_the_final_event`

---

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
- _Verificación vitest (mutación obligatoria):_ `test_new_query_mid_stream_aborts_and_renders_no_old_tokens`

#### Scenario: desmontar el panel aborta y descarta eventos tardíos

- **GIVEN** un stream en vuelo en `/chat/c-1`
- **WHEN** el usuario navega a otra pantalla y luego llegan `delta` y `final`
- **THEN** la señal quedó abortada, no hubo `setState` sobre el panel desmontado (sin advertencia de React) ni toast
- _Verificación vitest (mutación obligatoria):_ `test_unmount_aborts_the_stream_and_drops_late_events`

---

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

---

### Requirement: un-evento-error-se-maneja-igual-que-el-error-http-equivalente

Un evento `error` del stream MUST rechazar la mutación con el mismo `ApiError` (mismos `status`,
`type` y `detail`) que produciría la respuesta HTTP equivalente de `POST /query`, de modo que el toast
de `§api-error-rfc7807-dispara-toast` y el refetch de `§turn-conflict-shows-generic-toast-and-refetches`
se apliquen sin código específico de stream.

#### Scenario: un error 409 en banda refetchea los turnos

- **GIVEN** `ChatPanel` con una conversación activa y un stream que termina en `error` con `status: 409`
- **WHEN** se procesa el evento
- **THEN** aparece un `role="alert"` con el `detail` y se refetchea `GET /conversations/{id}`
- _Verificación vitest:_ `test_in_band_409_error_event_shows_toast_and_refetches_turns`

---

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
- _Verificación vitest:_ `test_reload_restores_the_persisted_vote_from_the_turn`

#### Scenario: un PUT fallido revierte el voto optimista

- **GIVEN** un turno sin voto y un `PUT` que responde 404
- **WHEN** el usuario marca `up`
- **THEN** el pulgar vuelve a no marcado y aparece un toast de error
- _Verificación vitest:_ `test_failed_feedback_put_reverts_the_optimistic_vote`

#### Scenario: un PUT que resuelve después de desmontar no toca estado ni muestra toast

- **GIVEN** un `PUT` en vuelo
- **WHEN** el panel se desmonta y luego el `PUT` rechaza
- **THEN** no hay `setState` sobre el componente desmontado ni toast, y la invalidación de caché sí corre
- _Verificación vitest:_ `test_feedback_resolution_after_unmount_sets_no_state_and_shows_no_toast`

#### Scenario: los controles se deshabilitan mientras el voto viaja

- **GIVEN** un `PUT` de ese turno en vuelo
- **WHEN** se renderiza el turno
- **THEN** los pulgares de ese turno están deshabilitados y los de otros turnos no
- _Verificación vitest:_ `test_vote_controls_are_disabled_while_that_turns_put_is_in_flight`

### Requirement: la-descarga-desde-el-chat-se-cancela-al-desmontar

`ChatPanel` MUST cablear `onDownloadSource` de cada `MessageBubble` (mismo patrón que `onOpenSources`).
La descarga MUST vivir en `lib/api` (`downloadSource`): `authorizedFetch` a
`GET /sources/{source_id}/download`, lectura del cuerpo como blob, nombre tomado de
`Content-Disposition` (`filename*` con preferencia sobre `filename`), object URL y un `<a download>`
efímero que se activa y se descarta, y `revokeObjectURL` después. MUST NOT usar `useMutation`: cada
descarga MUST tener su propio `AbortController`, guardado en un `ref` y abortado en el cleanup del
efecto al desmontar; antes de crear el object URL MUST chequearse `signal.aborted`, y si está abortada
no se crea el object URL ni se dispara la descarga. Errores (voseo):

| Status | Mensaje |
|---|---|
| 404 | "No tenés acceso a este documento o ya no está disponible." |
| 429 | "Hiciste muchas descargas seguidas. Probá de nuevo en N segundos." (con `Retry-After`; sin la cabecera, "…en un rato.") |
| 503 | "No pudimos traer el documento ahora. Probá de nuevo en unos minutos." (el almacenamiento falló después de autorizar; el `detail` del servidor está en inglés y no se muestra) |
| otro | toast RFC 7807 existente (`§api-error-rfc7807-dispara-toast`) |

> Supuesto de spec: los textos de 404, 429 y 503 son propuesta de diseño en voseo, sin confirmación de
> producto; se pueden ajustar sin cambiar el comportamiento.

#### Scenario: una descarga exitosa usa el nombre del servidor y libera el object URL

- **GIVEN** un `fetch` falso que responde 200 con `Content-Disposition: attachment; filename="BRD.pdf"; filename*=UTF-8''BRD%20L%C3%B3pez.pdf`
- **WHEN** se activa la descarga desde un `MessageBubble` dentro de `ChatPanel`
- **THEN** se creó un `<a download="BRD López.pdf">`, se activó una vez y se llamó a `revokeObjectURL` con el mismo URL
- _Verificación vitest:_ `test_download_source_uses_the_server_filename_and_revokes_the_object_url`

#### Scenario: desmontar durante la descarga no crea el object URL

- **GIVEN** un `fetch` falso que resuelve después de que `ChatPanel` se desmonta
- **WHEN** la promesa resuelve
- **THEN** `createObjectURL` nunca se llamó, no se activó ningún `<a download>` y la señal quedó abortada
- _Verificación vitest (mutación obligatoria: quitar el chequeo de `signal.aborted`):_ `test_unmount_during_download_never_creates_the_object_url`

#### Scenario: 404 y 429 muestran su mensaje en voseo

- **GIVEN** un `fetch` falso que responde 404, y en otra corrida 429
- **WHEN** se activa la descarga
- **THEN** el toast muestra "No tenés acceso a este documento o ya no está disponible." y "Hiciste muchas descargas seguidas. Probá de nuevo en N segundos." respectivamente, sin crear object URL
- _Verificación vitest:_ `test_download_errors_show_voseo_toasts_for_404_and_429`

#### Scenario: una respuesta de inventario llegada solo por final se renderiza

- **GIVEN** un stream `meta, final` cuyo `final.answer` es un inventario con un token de descarga
- **WHEN** `ChatPanel` lo consume
- **THEN** el inventario se ve con su botón de descarga, sin chips ni tarjetas de fuentes
- _Verificación vitest:_ `test_final_only_inventory_answer_renders_with_download_buttons`
