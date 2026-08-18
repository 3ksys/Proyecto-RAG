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
  una `SourceCitation` + `ConfidenceBadge` visible.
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
- _Verificación vitest:_ `test_query_response_type_has_all_backend_fields`

#### Scenario: QuerySource contiene source_url y chunk_index

- **GIVEN** un objeto `{ source_url: 's3://bucket/doc.pdf', chunk_index: 2 }` asignado
  a una variable de tipo `QuerySource`
- **WHEN** `tsc --noEmit`
- **THEN** exit code 0 (la asignación es válida — los campos requeridos están presentes)
- _Verificación vitest:_ `test_query_source_type_requires_source_url_and_chunk_index`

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

---

### Requirement: render-answer-y-sources-como-citaciones

Cuando `useQueryKnowledge` retorna una respuesta exitosa, el componente `MessageBubble`
MUST renderizar el campo `answer` como texto visible. Por cada elemento en `sources`,
MUST renderizar un componente `SourceCitation` que muestre un enlace (`<a>` o `Link`)
con `href={source_url}` que abra en una nueva pestaña (`target="_blank"`) y una etiqueta
con el `chunk_index` (por ejemplo: "Fuente #2"). El enlace MUST tener `rel="noopener noreferrer"`
por seguridad.

`MessageBubble` y `SourceCitation` son componentes PUROS: reciben sus datos por props,
no leen ningún store ni llaman a ninguna API. `MessageBubble` recibe
`answer: string`, `sources: QuerySource[]` y `confidence: number | null`.
`SourceCitation` recibe `sourceUrl: string` y `chunkIndex: number`.

#### Scenario: MessageBubble renderiza el answer

- **GIVEN** `<MessageBubble answer="Un acorde es..." sources={[]} confidence={0.82} />`
- **WHEN** se renderiza
- **THEN** el texto "Un acorde es..." está visible en el DOM
- _Verificación vitest:_ `test_message_bubble_renders_answer_text`

#### Scenario: MessageBubble renderiza un SourceCitation por cada source

- **GIVEN** `<MessageBubble answer="resp" sources={[{source_url:'s3://b/a.pdf', chunk_index:1}, {source_url:'s3://b/b.pdf', chunk_index:3}]} confidence={0.7} />`
- **WHEN** se renderiza
- **THEN** existen exactamente dos enlaces en el DOM
- **AND** el primero tiene `href="s3://b/a.pdf"` y muestra "1" (o "Fuente #1")
- **AND** el segundo tiene `href="s3://b/b.pdf"` y muestra "3"
- _Verificación vitest:_ `test_message_bubble_renders_one_citation_per_source`

#### Scenario: SourceCitation abre en nueva pestaña con rel seguro

- **GIVEN** `<SourceCitation sourceUrl="https://drive.google.com/file/abc" chunkIndex={5} />`
- **WHEN** se renderiza
- **THEN** el enlace tiene `target="_blank"` y `rel` que incluye `"noopener"` y `"noreferrer"`
- _Verificación vitest:_ `test_source_citation_link_opens_in_new_tab_with_rel_noreferrer`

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

### Requirement: aggregate-refusal-renderiza-rechazo-con-badge-neutral (agregado por `tabular-aggregation-guard`)

Cuando el backend retorna la forma de rechazo de agregación sobre fuente tabular (`answer` =
rechazo explícito, `sources == []`, `confidence === null`), la UI MUST renderizar el texto de
`answer` sin modificar (el rechazo y su reformulación sugerida), MUST renderizar cero
elementos `SourceCitation`, y MUST renderizar `ConfidenceBadge` con `confidence={null}` — el
mismo path del badge gris "Sin dato" ya existente. La UI MUST NOT mostrar un toast ni un
estado de error para esta respuesta: es un rechazo explícito y válido del backend, no un
error HTTP. Este es el mismo path de badge ya definido para `confidence === null`
(`confidence-badge-mapea-float-a-color-y-label`); este requirement fija que el caso de
rechazo por agregación renderiza correctamente a través de ese path y no recibe un
tratamiento especial que pudiera reintroducir un badge numérico engañoso.

#### Scenario: el rechazo de agregación renderiza el decline del backend con badge neutral

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado retornando `{ answer: 'Esta pregunta
  requeriría sumar todas las filas del período; no puedo calcular un total confiable con los
  fragmentos recuperados. Probá preguntando por una fila o un período acotado.', sources: [],
  confidence: null, status: 'ok' }`
- **WHEN** se renderiza
- **THEN** el texto del rechazo está visible
- **AND** `ConfidenceBadge` muestra "Sin dato" en gris
- **AND** no hay ningún enlace de citación en el DOM
- **AND** no hay ningún toast ni elemento de error en el DOM
- _Verificacion pytest:_ `apps/frontend/tests/unit/ChatPanel.test.tsx`

---

### Requirement: caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo

Cuando el backend retorna `confidence === 0.0` y `sources === []` (caso "sin contexto
suficiente" — el backend declara falta de información en el `answer`), la UI MUST:

1. Renderizar el `answer` del backend tal como viene (el backend ya dice "no hay información
   suficiente en la base de conocimiento"). MUST NOT reemplazar ni ocultar este answer.
2. Renderizar `ConfidenceBadge` con `confidence={0.0}` → badge "Baja" rojo.
3. Renderizar la lista de `SourceCitation` vacía (cero citaciones visibles).
4. MUST NOT mostrar un mensaje de error ni un toast para este caso — es una respuesta
   válida del backend, no un error HTTP.

El caso `confidence === null` (el pipeline no pudo calcular el score) también MUST
renderizar el answer y mostrar el badge "Sin dato" gris. Ninguno de los dos casos oculta
la respuesta.

#### Scenario: confidence=0.0 y sources=[] renderiza answer del backend sin ocultar

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado retornando
  `{ answer: 'No hay información suficiente en la base de conocimiento.', sources: [], confidence: 0.0, status: 'ok' }`
- **WHEN** se renderiza
- **THEN** el texto "No hay información suficiente en la base de conocimiento." está visible
- **AND** `ConfidenceBadge` con confidence=0.0 está en el DOM (badge "Baja" rojo)
- **AND** no hay ningún elemento `<a>` de citación en el DOM
- **AND** no hay ningún toast ni mensaje de error visible
- _Verificación vitest:_ `test_no_context_case_renders_backend_answer_and_zero_confidence_badge`

#### Scenario: confidence=null renderiza answer con badge "Sin dato" gris

- **GIVEN** `ChatPanel` con respuesta `{ answer: 'resp', sources: [], confidence: null, status: 'ok' }`
- **WHEN** se renderiza
- **THEN** el texto "resp" está visible
- **AND** el badge muestra "Sin dato" en gris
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

### Requirement: e2e-flujo-chat-completo-analyst

El test E2E de Playwright MUST verificar el flujo completo del chat para un usuario con
rol `analyst`: login vía mock OIDC (JWT RS256 con `roles: { 'proj-test': 'analyst' }` y
`project_ids: ['proj-test']`) → la página `/chat` carga el `ProjectSelector` con "proj-test"
→ el usuario escribe una pregunta → submit → aparece el `Spinner` → aparece la respuesta
con `answer`, al menos una `SourceCitation` y el `ConfidenceBadge`. El test MUST usar un
backend de test (testcontainer o mock HTTP) que responda `POST /query` con una respuesta
fija con `confidence=0.75`.

#### Scenario: analyst loguea, pregunta y ve respuesta con fuentes y confidence

- **GIVEN** mock OIDC que emite JWT con `roles: { 'proj-test': 'analyst' }` y `project_ids: ['proj-test']`
- **AND** mock backend que retorna `{ answer: '...', sources: [{ source_url: 'https://drive.google.com/file/xyz', chunk_index: 1 }], confidence: 0.75, status: 'ok' }`
- **WHEN** el usuario navega a `/login`, completa el flujo OIDC, llega a `/chat`
- **AND** selecciona "proj-test" en el `ProjectSelector`
- **AND** escribe "¿qué es un acorde?" y hace submit
- **THEN** aparece un `Spinner` (role="status") durante la carga
- **AND** el `Spinner` desaparece y aparece el texto de la respuesta
- **AND** existe un enlace con `href="https://drive.google.com/file/xyz"`
- **AND** el `ConfidenceBadge` muestra "Alta" (confidence=0.75 >= 0.7)
- _Verificación playwright:_ `test_analyst_full_chat_flow_with_sources_and_confidence_badge`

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
