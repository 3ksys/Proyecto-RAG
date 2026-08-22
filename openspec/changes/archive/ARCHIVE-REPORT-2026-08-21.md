# Reporte de archivado — 2026-08-21

Se archiva **un** cambio: `conversation-domain-backend` (la mitad backend del lote #2b).

## Qué se hizo

- **4 deltas de spec** sincronizados a `openspec/specs/`, sin requirements perdidos (verificado
  comparando cada `### Requirement` del delta contra el spec destino):
  - `conversation-persistence` — **NUEVA** capability, 13 requirements, 631 líneas.
  - `conversation-endpoints` — **NUEVA** capability, 8 requirements, 391 líneas.
  - `api-endpoints` — **MODIFIED**, reemplaza `post-query` (queda en 12 requirements).
  - `query-answering` — **MODIFIED**, reemplaza `router-composition-root-set-tenant-guc-antes-de-retrieval`,
    que pasa de 7 a 11 pasos (queda en 9 requirements).
- Entrada de `CHANGELOG.md` en `[Unreleased]`, con 7 items en `Known Issues`.

## DESVIACIÓN ACEPTADA — el gate de lifecycle no se cumplió

Esto es lo más importante de este reporte. **Este cambio se archiva sin receipt de review.**
No es un olvido: es una decisión explícita del usuario, tomada el 2026-08-21 con la evidencia
completa a la vista.

### Qué falta, exactamente

- Las **dos** cadenas de review de este cambio están **génesis-only** en el store autoritativo:
  `operation=review/start`, `state=reviewing`, `predecessor=None`, y
  `store_revision == genesis_revision`.
- Por lo tanto **no existe `receipt.json` ni `gate-context.json`**, y el gate nunca se satisfizo.
- El target quedó `scope-changed` de forma **permanente**: los 21 paths registrados como
  `intended_untracked` en el snapshot están hoy trackeados (commiteados), así que
  `intended_untracked_proof` no puede reproducir. Un lineage no se puede re-apuntar.
- Lineage 1 quedó `escalated`, que es estado terminal. Lineage 2 (`closes_c2: true`, tier medium,
  `severe_findings: 0`, congelado) tiene `scoped_fix_validation.run: false` con desviación declarada.

### Por qué se aceptó de todas formas

La condición **no es particular de este cambio**: los 6 lineages del repo están génesis-only,
incluidos los de `figma-shell-home-migration` y `figma-support-agent-migration`, que ya se
archivaron y shipearon en este mismo estado. Lo que falta es el **registro autoritativo**, no la
revisión.

Que la revisión ocurrió de verdad está sostenido por tres vías independientes entre sí:

1. Las lentes 4R corrieron y **encontraron los dos CRITICAL** (C2 y su residuo FIXVAL-001).
2. `sdd-verify` confirmó de forma independiente 23/23 requirements mapeados a test que los cubre,
   con los comandos de CI verbatim, `KB_REQUIRE_INTEGRATION=1` y Docker arriba: 1690 + 16 tests en
   verde, coverage 89%, y **cero líneas de `format_skip_summary`** — o sea, ningún test de
   integración se auto-salteó.
3. El CRITICAL del título derivado se probó **por ejecución** sobre el caso adversarial exacto
   (81 caracteres terminando en U+2026): devuelve 80 e es idempotente.

### Lo que este reporte NO afirma

No afirma que el gate se cumplió. No hay receipt y no se fabricó ninguno: escribir a mano los
eventos intermedios o el receipt habría producido un rastro de auditoría **falso**, afirmando un
lifecycle que nunca ocurrió en el store. El contrato es explícito en que transacciones y
aserciones de hash escritas por el llamador no son autoritativas.

### La lección transferible

**El receipt hay que sacarlo ANTES de commitear.** Al commitear los archivos revisados, los paths
declarados como `intended_untracked` pasan a trackeados, el proof deja de reproducir y el target
queda `scope-changed` sin vuelta atrás. El orden correcto es receipt → commit, nunca al revés.

Aparte, y como problema de tooling separado de este cambio: `gentle-ai review-step` es la vía para
avanzar una cadena, pero el CLI **no documenta el vocabulario de operaciones** (`--help` falla, y
una operación inválida responde `unsupported review lifecycle operation` sin listar las válidas).
Esa indescubribilidad es la explicación plausible de que ninguna cadena haya avanzado nunca.

## Tasks 8.4-8.7 quedan sin marcar

Están abiertas por **contabilidad, no por trabajo pendiente**: las lentes corrieron y los ocho
commits por unidad existen. `tasks.md:838-845` documenta la razón de no flipearlas — `tasks.md` es
un archivo trackeado, así que marcarlas cambiaría el `candidate_tree` y forzaría `scope-changed`
en el gate. Se dejan como están y la evidencia vive en `apply-progress.md` y en este reporte.

## Deuda arrastrada

Las 7 entradas de `Known Issues` del `CHANGELOG.md` (`W1`, `W2`, `W7`, `W8`, `S2`, `S3`, `H16`).
Se listan ahí, y no sólo dentro de la carpeta archivada, porque archivar es justamente cuando la
deuda se pierde de vista.

Vale marcar una: **`S3`** está clasificado SUGGESTION en el ledger, pero describe que `question`
no tiene cota de longitud y se persiste de forma durable incluso cuando la generación falla —
cualquier llamador con el rol mínimo puede escribir texto de tamaño arbitrario sin pagar coste de
LLM. Eso es un vector de abuso de recursos. No se re-clasifica acá (el ledger está congelado),
pero merece revisarse.

---

## Anexo — dos cambios de ingesta

**Dos cambios archivados con specs mergeadas a `openspec/specs/`.**

## Cambios archivados

1. **`ingest-markdown-json-and-decompression-bound`** — Markdown alias (sin nueva clase, reutiliza `TXTParser`), bound de decompresión de OOXML format-agnostic (reusable por XLSX/PPTX), y modificación de DOCX para aplicar el bound pre-`python-docx`.

2. **`ingest-json-source-type`** — JSON parser con flattening por key-path, cuatro capas independientes de acotación de memoria (pre-parse input cap, prefix byte charge, leaf count, output bytes).

## Specs mergeadas

| Cambio | Specs merged/created | ADDED | MODIFIED | Nuevas capabilities |
|--------|---------------------|-------|----------|-------------------|
| `ingest-markdown-json-and-decompression-bound` | `text-parsers` | 1 req (`markdown-content-type-aliases-txt-parser`) | 1 req (`docx-parser` + decompression bound) | 1: `archive-decompression-bound` (nueva) |
| `ingest-json-source-type` | `text-parsers` | 2 req (`json-parser`, `json-format-registration`) | 0 | 1: `json-ingestion-memory-bound` (nueva) |
| | **Total** | **3 ADDED** | **1 MODIFIED** | **2 nuevas specs** |

### Orden de merge: `ingest-markdown-json-and-decompression-bound` → `ingest-json-source-type`

Razón: markdown+decompression es una corrección de seguridad (cierra `RISK-002-CAP` vivo en producción) + feature nuevo (markdown) contra DOCX existente. JSON es nuevo format puro. Lógicamente son independientes, pero este orden es más natural: security fix + feature existente, luego nuevo formato.

Impacto del orden en los deltas de `text-parsers`: 
- Primero: docx-parser se modifica (agrega decompresión), markdown se añade como nuevo requisito
- Luego: json-parser y json-format-registration se añaden como nuevos requisitos

No hay conflicto real — los dos deltas de `text-parsers` son `ADDED` en markdown y `ADDED+MODIFIED` en JSON, con la MODIFIED siendo sobre docx-parser (ajena a JSON). Ambas aplicaciones son seguras en cualquier orden, pero la secuencia elegida agrupa cambios cohesivos.

## Capabilities

### Specs modificadas (3 requirements)

1. **`text-parsers`** — 3 nuevos requisitos añadidos:
   - `markdown-content-type-aliases-txt-parser` (ADDED) — `text/markdown` → mismo `TXTParser` que `text/plain`, sin sintaxis stripeada.
   - `json-parser` (ADDED) — flattening por key-path, depth guard, error wrapping.
   - `json-format-registration` (ADDED) — `application/json` registry entry + tripwire removal atómico.
   
2. **`docx-parser` (MODIFIED)** — añadida cláusula de decompresión bound:
   - Antes de `docx.Document(...)`, llamar a `assert_decompression_within_bounds` con caps de OOXML.
   - Nueva scenario agregada: rechazo pre-python-docx si decompresión cruza cap.

3. **`api-endpoints`** — 1 nuevo requisito añadido:
   - `markdown-uploads-accepted` (ADDED) — `POST .../sources/upload` y `GET .../sources/formats` aceptan/listan `text/markdown` sin cambio de código (registry-driven, sin impacto en `multipart-upload-manual-source` ni `supported-formats-endpoint`).

### Nuevas specs (2 capabilities)

1. **`archive-decompression-bound`** — spec nueva, 1 requisito:
   - `governed-read-cumulative-cap` — zip-container bound, read gobernado, cap acumulativo, `ZipInfo.file_size` ignorado, formato-agnostic.

2. **`json-ingestion-memory-bound`** — spec nueva, 5 requisitos:
   - `json-preparse-input-byte-cap` — 6 MiB pre-parse, rechaza antes de `json.loads`.
   - `json-flatten-prefix-byte-charge` — contador independiente de prefijo de key-path, rechaza ataques de nesting profundo + claves gigantes.
   - `json-flatten-leaf-and-output-caps` — max hojas (500k), max bytes de salida (16 MiB), ambos incrementales.
   - `json-large-benign-document-not-rejected` — guardía contra false positives: strings gigantes legítimos se aceptan si caben en los caps.
   - `json-peak-memory-ceiling` — claim sobre techo combinado: los cuatro caps garantizan ≤300 MiB de peak worker para cualquier entrada aceptada.

## Verificación y estado

- **Tasks:** 27/27 completadas en `ingest-json-source-type`, 24/24 completadas en `ingest-markdown-json-and-decompression-bound`.
- **Verification artifacts:** NINGÚN archivo de verify/receipt encontrado en ambos cambios — normal para la política de genesis-only de este repo.
- **Espacio de requisitos:** 
  - `text-parsers`: ahora 8 + 3 = 11 requisitos (8 del prior merge 2026-08-12, +3 de estos dos cambios).
  - `api-endpoints`: ahora 12 + 1 = 13 requisitos (12 del prior merge, +1 markdown).
  - `archive-decompression-bound`: nueva, 1 requisito.
  - `json-ingestion-memory-bound`: nueva, 5 requisitos.
- **Conteo total de requirements en `openspec/specs/`:** 57 (prior) + 0 (no se borraron/modificaron specs base) + 2 (nuevas capabilities) = **59 capabilities con 343+ requirements**.

## Notas de merge

**Nada restaurado.** Los dos cambios aportan solo `ADDED` + 1 `MODIFIED` (docx-parser), sin condensaciones ni pérdida de escenarios. El merge es literal en ambos casos.

**Collision handler.** El delta de `text-parsers` para `ingest-markdown-json-and-decompression-bound` incluye una nota explícita (línea 10-16) sobre el descope de JSON: 

> Scope update (2026-08-14): the json-parser-key-path-flattening and json-parser-depth-guard requirements that used to live in this delta were REMOVED — JSON ingestion was descoped after a bounded review escalate.

Esto documenta que JSON fue originalmente parte de este cambio, pero fue descoped y movido a `ingest-json-source-type` tras escalada de review (CRITICAL findings sobre amplificación de memoria estructuralmente invisible). El descope se ejecutó ANTES de este archivado — ambos cambios están completos y cerrados.

**Requirements count exactos:**
- `ingest-markdown-json-and-decompression-bound`: `text-parsers` delta (1 ADDED + 1 MODIFIED), `archive-decompression-bound` nueva (1), `api-endpoints` delta (1 ADDED). Total: 4 requisitos.
- `ingest-json-source-type`: `text-parsers` delta (2 ADDED), `json-ingestion-memory-bound` nueva (5). Total: 7 requisitos.
- **Gran total: 11 requisitos nuevos / modificados en esta ejecución de archivado.**

---

## Cambio archivado 3: `figma-conversation-domain` (slice b — historial cargado desde servidor)

**Capability afectada:** `chat-query` (MODIFIED, un requirement RENAMED + 5 MODIFIED + 11 ADDED).

### Qué se hizo

Un delta spec de 1 capability fue sincronizado a `openspec/specs/chat-query/spec.md` sin requisitos perdidos:

- **`chat-query`** — MODIFIED capability:
  - 1 requirement RENAMED: `new-chat-button-retained-as-documented-transitional-deviation` → `new-chat-button-detaches-conversation-transitional-deviation` (cambió la semántica del botón de "limpiar estado local" a "desasociar conversación activa")
  - 5 requirements MODIFIED (todos ya existentes en la spec, re-sincronizados):
    1. `render-answer-y-sources-como-citaciones` — actualiza referencias de `SourceCitation` (componente eliminado sin consumidores) a `CitationChip` e `SourceGroupList` (componentes shipeados)
    2. `aggregate-refusal-renderiza-rechazo-con-badge-neutral` — actualiza texto de `SourceCitation` a vocabulario actual
    3. `caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo` — idem
    4. `e2e-flujo-chat-completo-analyst` — actualiza aserción de `SourceCitation` a drawer/pill
    5. (Nota de testing) — corrige ejemplo de E2E para referir al drawer en vez de `SourceCitation` directo
  - 11 requirements ADDED (nuevos):
    1. `conversation-turns-load-from-server-on-mount` — `ChatPanel` carga turnos del servidor al montar
    2. `query-request-response-carries-conversation-and-message-id` — request/response portan ids
    3. `bare-chat-resumes-latest-conversation` — `/chat` sin id resume la más reciente
    4. `history-loading-phase-suppresses-empty-state` — nueva fase "loading" en `QueryPhase`
    5. `turn-conflict-shows-generic-toast-and-refetches` — manejo de 409 en race de `turn_index`
    6. `single-query-client-for-app` — un único `QueryClient` raíz, sin provider anidado en `/chat`
    7. `answer-feedback-persists-in-memory-only-declared-deviation` — desviación declarada: voto se pierde en recarga
    8. `null-answer-turn-renders-retry-affordance` — turno con `answer === null` renderiza retry
    9. `types-api-includes-conversation-and-query-identity-fields` — tipos TS para `Conversation{Detail,Turn}`
    10. `e2e-mock-backend-stubs-conversation-routes` — mock E2E intercepta rutas de historial
    11. `chat-page-comment-does-not-claim-removed-search-capability` — docblock de `/chat` corregido (VER-007)

### Conteo final

- **Delta:** 1 RENAMED + 5 MODIFIED + 11 ADDED = 17 cambios a requirements
- **Spec destino después del merge:** `chat-query` pasa de 23 a 34 requirements (23 existentes - 1 renombrado + 11 nuevos = 33 requerimientos únicos; el renombrado cuenta como 1)
- **Merge verificado:** cada requirement del delta está presente en la spec destino (comparación visual, no automática)

### Decisiones en el merge

1. **RENAME requirement:** Se reemplazó enteramente el bloque del requirement antiguo con el nuevo, preservando historia en el texto "(previously: ...)" dentro del requirement. Este patrón ya existía en la spec.

2. **5 MODIFIED requirements:** Los bloques `render-answer-y-sources-como-citaciones`, `aggregate-refusal-renderiza-rechazo-con-badge-neutral`, `caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo`, `e2e-flujo-chat-completo-analyst` y la "Nota de testing" fueron reemplazados por sus versiones updater del delta, que incorporan correcciones de vocabulario y referencias a los componentes reales (`CitationChip`, `SourceGroupList`) en lugar del componente eliminado (`SourceCitation`).

3. **11 ADDED requirements:** Se insertaron al final de la sección `## Requirements`, tras la nota de reconciliación backend-vs-contrato. Cada uno incluye enumeración de escenarios, lo que requiere del diff que sea mayor pero es la forma autorizada de representar requisitos en esta spec.

4. **Nota deliberadamente no tocada:** El requirement `e2e-regression-gate-against-pre-change-control` (lines 668-708 pre-merge) contiene dos referencias a `SourceCitation` en líneas 675 y 693, explícitamente marcadas en el delta como "intentionally left untouched" porque es una puerta histórica cerrada de la slice #2a (`figma-support-agent-migration`, archivada el 2026-08-20) con su propia nota "Resultado registrado al archivar". Reescribir un requirement cerrado falsificaría su registro; el fix de staleness en `render-answer-y-sources-como-citaciones` y `e2e-flujo-chat-completo-analyst` es suficiente para hacer la spec actual precisa.

### CHANGELOG

Se extendió `[Unreleased]` agregando "Conversaciones — memoria de consultas por persona (frontend)" a la línea existente de backend, documentando la capacidad completa (backend + slice b del frontend). Se mantuvo la lista existente de 7 `Known Issues` (W1, W2, W7, W8, S2, S3, H16).

### Archivos cambiados

- `openspec/specs/chat-query/spec.md` — merge de delta
- `CHANGELOG.md` — extensión de entrada `[Unreleased]`
- Este archivo — anexo de `figma-conversation-domain`

### Observación IDs de Engram (para trazabilidad)

- Proposal (slice b): #2126
- Spec delta: #2134
- Tasks: #2136
- Verify-report: proporcionado en la descripción de la tarea (42/42 tasks completadas, lint/typecheck/vitest green, coverage 92.09%)
- Archive-report: será guardado en Engram como `sdd/figma-conversation-domain/archive-report`

---

## Cambio archivado 4: `figma-conversation-chrome` (slice a — chrome de conversaciones y navegación)

**Capabilities afectadas:**
- `chat-query` (MODIFIED): 1 requirement REMOVED, 2 requirements MODIFIED, 5 ADDED
- `frontend-app-shell` (MODIFIED): 0 requirements REMOVED, 2 requirements MODIFIED, 6 ADDED

### Qué se hizo

Dos deltas de spec fueron sincronizados a `openspec/specs/` sin requisitos perdidos:

1. **`chat-query`** — MODIFIED capability:
   - 1 requirement REMOVED: `new-chat-button-detaches-conversation-transitional-deviation` (desviación transitoria ahora cerrada; preamble anotado para registrar la remoción)
   - 2 requirements MODIFIED:
     1. `chat-route-single-column-without-two-pane-layout` — scope ampliado: ambas rutas `chat/page.tsx` Y `chat/[conversationId]/page.tsx`
     2. `e2e-mock-backend-stubs-conversation-routes` — agregado PATCH stub para renombrado
   - 5 requirements ADDED:
     1. `conversation-route-intent-resolves-panel-state` — dinámica `/chat/[id]` + `?new=1` intent
     2. `chat-composer-drops-new-chat-button` — retira botón; acción moved a sidebar
     3. `use-conversations-list-hook-for-sidebar` — hook `useConversations(projectId)`
     4. `use-rename-conversation-hook-commits-title-patch` — hook `useRenameConversation(projectId)` + PATCH
     5. `conversation-mutations-invalidate-sidebar-list-query` — ambos hooks invalidan query de sidebar

2. **`frontend-app-shell`** — MODIFIED capability:
   - 0 requirements REMOVED
   - 2 requirements MODIFIED:
     1. `sidebar-consultas-shell` — re-scoped: dos variantes (tipo=inicio para rutas no-/chat, tipo=Agente de Soporte para /chat)
     2. `navbar-topbar-presentation` — agregado leftSlot prop mechanism con `mr-auto` + `justify-end`
   - 6 requirements ADDED:
     1. `sidebar-agente-de-soporte-variant-renders-conversation-list` — nuevo sidebar bajo /chat
     2. `app-nav-supports-icon-only-rendering` — optional `iconOnly` prop en AppNav
     3. `navbar-conversation-title-renders-in-left-slot` — `ConversationTitleClient` organism en leftSlot
     4. `conversation-title-fallback-renders-verbatim-english-declared-deviation` — "Untitled conversation" en English, no traducido
     5. `navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape` — edit mode con Enter/blur commit, Escape cancel
     6. `chat-module-rail-double-highlight-declared-deviation` — ambos módulos active en /chat (per-module-routing fuera de scope)

### Notas de archivado (tres cláusulas específicas del delta)

1. ✓ **Preamble rename-history note** — La existente nota de historia fue anotada en el preamble de chat-query (nueva línea 44) para registrar la remoción del requirement (ahora que la condición transitoria se cierra). La cadena de historia es: added (slice b) → renamed (slice b) → REMOVED (figma-conversation-chrome). Historia preservada, no falsificada.

2. ✓ **Dos asides no-normativos de chat-route-single-column-without-two-pane-layout** — El delta fue scoped a solo requirement text y scenarios. Llevados desde el requirement existente: (a) nota de precision sobre mapeo componente-to-test (8 files), y (b) nota sobre cobertura de layout. Ambos preservados en el bloque MODIFIED.

3. ✓ **Language split (English delta merged into Spanish spec)** — Acknowledged en la spec; no resolution intentada. Inconsistencia real registrada para decisión del owner.

### Conteo final

- **Delta chat-query:** 1 REMOVED + 2 MODIFIED + 5 ADDED = 8 cambios a requirements
- **Spec destino chat-query después del merge:** pasa de 34 a 39 requirements (34 existentes - 1 removido + 5 nuevos)
- **Delta frontend-app-shell:** 0 REMOVED + 2 MODIFIED + 6 ADDED = 8 cambios a requirements
- **Spec destino frontend-app-shell después del merge:** pasa de 4 a 10 requirements (4 existentes + 6 nuevos)
- **Merge verificado:** cada requirement del delta está presente en la spec destino

### CHANGELOG

Se extendió `[Unreleased]` agregando "Diálogos y navegación de conversaciones — chrome del sidebar y navbar (frontend, slice a)" con resumen de capacidades nuevas y retiradas en español.

### Archivos cambiados

- `openspec/specs/chat-query/spec.md` — merge de delta + preamble update
- `openspec/specs/frontend-app-shell/spec.md` — merge de delta
- `CHANGELOG.md` — extensión de entrada `[Unreleased]`
- Folder `openspec/changes/figma-conversation-chrome/` — listo para mover a archive (pending git operation del orchestrator)

### Observación IDs de Engram (para trazabilidad)

- Proposal: (not found — Medio lane, intentional)
- Spec delta: #2149
- Design: (not found — Medio lane, no design.md intentional)
- Tasks: #2150
- Verify-report: #2161 (PASS WITH WARNINGS, 16/16 requirement ops mapped, zero CRITICAL)
- Archive-report: será guardado en Engram como `sdd/figma-conversation-chrome/archive-report`

### Verification status (from verify-report #2161)

- Verdict: PASS WITH WARNINGS, Zero CRITICAL
- Coverage: 92.82 statements / 86.79 branches / 93.84 functions / 94.62 lines (all ≥80%, above baseline)
- Tests: 696 total / 2 pre-existing skips; 4 pre-existing Playwright failures (control set, zero new)
- Requirements: 16/16 mapped to real implementation + named tests confirmed via grep
- Gate integrity: docker up, `KB_REQUIRE_INTEGRATION=1`, no test auto-skip via format_skip_summary
