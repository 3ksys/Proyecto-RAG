# Apply progress: figma-support-agent-migration

> Espejo de Engram `sdd/figma-support-agent-migration/apply-progress`. Este archivo se
> fusiona (no se sobreescribe) en cada lote de apply subsecuente — ver protocolo de merge
> en `~/.claude/skills/sdd-apply/SKILL.md`.

## Regla crítica de todos los lotes — sin commits hasta Fase 9

Por instrucción explícita del orquestador: `gentle-ai review-start` modela su target como
`current-changes` (el árbol de trabajo sin commitear). El lote #1 de este proyecto commiteó de
forma incremental y revisó después, así que `review-start` vio un target vacío
(`base_tree == candidate_tree`, `paths: []`) y el cambio terminó sin ningún receipt. Fase 9
(WU-9, pendiente) corre `review-start` sobre el árbol acumulado sucio, y los commits vienen
DESPUÉS de la revisión. Se creó la rama `feat/figma-support-agent-migration` (desde `dev` en
`e973a9e`), pero no se commiteó nada sobre ella todavía. Confirmado en cada lote: `git status`
al cierre muestra únicamente archivos modificados/creados sin stage, sin ningún commit nuevo.

## Modo: Strict TDD (activo)

Runner: `npm run test` (Vitest) desde `apps/frontend`. Cada guard/token/componente nuevo
siguió RED → GREEN, con mutación adicional donde el orquestador la pidió explícitamente
(defectos de guard 1, 2 y 3 en el lote #1).

## Lotes de apply

| Lote | Fases cubiertas | Estado |
|---|---|---|
| #1 | Fase 0 (WU-1), Fase 1 (WU-2) | Completo |
| #2 | Fase 2 (WU-3), Fase 3 (WU-4) | Completo |
| #3 | Fase 4 (WU-5), Fase 5 (WU-6) | Completo |
| #4 | Fase 6 (WU-7a), Fase 7 (WU-7b) | Completo |
| #5 | Fase 8 (WU-8) | Completo (este lote) — última fase de implementación; Fase 9 (WU-9, review + commits) queda pendiente |

---

## LOTE #1 — Fase 0 (WU-1) + Fase 1 (WU-2)

### Tareas completadas

#### Fase 0 (WU-1) — control E2E + 3 defectos de guard

- [x] 0.1 — Baseline E2E ejecutado (`npm run test:e2e`, build+start real, sin `npm run dev`).
- [x] 0.2 — RED: `test_has_live_consumer_recognizes_opacity_modifier_and_variant_prefix`.
- [x] 0.3 — GREEN: lookahead de `hasLiveConsumer` corregido para admitir `/`; mutación
  confirmada (ver evidencia abajo).
- [x] 0.4 — `tests/unit/no-light-mode-tokens.test.ts` creado (2 tests); mutación confirmada.
- [x] 0.5 — `npm run test -- token-ledger no-light-mode-tokens` en verde.
- [x] 0.6 (agregado en este lote, instrucción explícita del orquestador — defecto de guard
  #3, no numerado en la versión original de `tasks.md`) — `text-field.test.tsx` ya no lanza
  una excepción `ENOENT` cruda si un archivo de `LEGACY_INPUT_FILES` no existe; ahora lo
  reporta como hallazgo legible. La lista NO se tocó (eso es de Fase 8). Mutación confirmada.

#### Fase 1 (WU-2) — 7 tokens con consumidor, 6 al ledger

- [x] 1.1 — RED: tests extendidos en `tokens.test.ts`, `token-contrast.test.ts`,
  `token-ledger.test.ts`.
- [x] 1.2 — GREEN: 7 tokens aterrizados en `globals.css`/`tailwind.config.ts`; 6 registrados
  en el ledger de `token-ledger.test.ts` con su razón.
- [x] 1.3 — `npm run test -- tokens token-contrast token-ledger` en verde (40/40).

### Baseline E2E — con causa por test, no solo conteo

`npm run test:e2e` desde `apps/frontend`, ejecutado ANTES de tocar cualquier archivo de
`chat/page.tsx` (que de hecho no se tocó en este lote — Fase 1 solo toca `globals.css` y
`tailwind.config.ts`). El webServer hace `npm run build && npm run start` real (no `npm run
dev`); duración total ~5.2 min.

**Resultado: 16 tests, 12 passed, 4 failed.**

| Test | Archivo:línea | Causa |
|---|---|---|
| `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence` | `analyst-flow.spec.ts:48` | `getByRole("combobox")` no visible (timeout 15000ms) — gate `projectIds.length > 1` en `chat/page.tsx:75` |
| `confidence_badge_verde_para_confidence_alto` | `analyst-flow.spec.ts:93` | misma causa (combobox) |
| `post_query_envia_authorization_bearer` | `analyst-flow.spec.ts:155` | misma causa (combobox) |
| `viewer_puede_preguntar_y_ver_respuesta` | `viewer-flow.spec.ts:61` | misma causa (combobox) |

**Corrección verificada contra la caracterización previa de `design.md`/`tasks.md`.** Ambos
artefactos afirmaban "los 4 fallos son los 4 tests de `analyst-flow.spec.ts`". La ejecución
real muestra que son **3 de los 4 de `analyst-flow.spec.ts`** más **1 de `viewer-flow.spec.ts`**
— el 4º test de `analyst-flow.spec.ts` (`analyst_ve_control_alta_source:115`, que usa el
combobox de `/sources`, no el de `/chat`) **pasa**. La causa raíz (`projectIds.length > 1`) es
correcta en los 4 casos; solo la atribución por archivo estaba mal. Corregido en `tasks.md` (no
bloquea Fase 0/1; importa para el diff de la tarea 8.7).

La 2ª causa documentada por `design.md` (`analyst-flow.spec.ts:70-77`, un link con formato que
solo produce `SourceCitation.tsx`, componente sin consumidores de producción) sigue **hoy
inalcanzable**: el primer test de ese archivo muere en la línea 48, antes de llegar a esas
aserciones — consistente con lo previsto, verificado por la traza real (no se alcanza ningún
`Error Context` más allá del combobox).

Pasan los 12 restantes: `shell-and-home.spec.ts` (2), `token-storage.spec.ts` (4),
`unauthenticated.spec.ts` (4), `viewer-flow.spec.ts:31` (1), `analyst-flow.spec.ts:115` (1).

### TDD Cycle Evidence — lote #1

| Tarea | RED | GREEN | REFACTOR | Mutación |
|---|---|---|---|---|
| 0.2/0.3 — regex `hasLiveConsumer` | Test aislado a `AppNav.tsx` con tokenName `nav-foreground` — `expected false to be true` | Lookahead extendido a `[\s"'\`)/]`; 4/4 verde | N/A | Se retiró `text-nav-foreground/70` de `AppNav.tsx`; el mismo test aislado pasó a fallar (`false`); restaurado, verde de nuevo |
| 0.4 — `no-light-mode-tokens.test.ts` | Archivo nuevo, sin producción previa que romper — ambos tests verdes al primer run (guard autocontenido que lee estado ya existente) | — | N/A | Se inyectó `M3/sys/light/on-surface #171C1E` en `globals.css`; el test falló nombrando el archivo (`app/globals.css`, `app/globals.css (light-only hex)`); revertido con `git checkout --`, verde de nuevo |
| 0.6 — `text-field.test.tsx` no debe lanzar | Se agregó una ruta inexistente a `LEGACY_INPUT_FILES`; ANTES del fix: `Error: ENOENT: no such file or directory` (crash, no fallo limpio) | Se envolvió la lectura en `try/catch`; el mismo escenario ahora produce `AssertionError: expected [Array(1)] to deeply equal []` con el nombre del archivo en el mensaje | N/A | Ruta bogus retirada; 8/8 verde |
| 1.1/1.2 — 7 tokens + ledger | 3 tests fallaron por la razón correcta (`--on-secondary-container`/`m3-lg`/`m3-xl`/`title-*`/`label-sm`/`m3-2` inexistentes) mientras el test del ledger ya pasaba (nada aterrizado aún) | Tokens agregados a `globals.css`/`tailwind.config.ts`; 40/40 verde | Un ajuste de regex (comillas alrededor de la clave `"on-secondary-container"`) tras la primera corrida GREEN | N/A — el "no aterriza sin consumidor" ya estaba cubierto por el diseño de la RED (el ledger no depende de landing previo) |

### Work Unit Evidence — lote #1

| WU | Comando de test enfocado | Resultado exacto | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|
| WU-1 (Fase 0) | `npm run test -- token-ledger no-light-mode-tokens` | 2 archivos, 6/6 tests pass | `npm run test:e2e` (16 tests, 12 passed / 4 failed, causas documentadas arriba) | `tests/unit/token-ledger.test.ts`, `tests/unit/no-light-mode-tokens.test.ts`, `tests/unit/helpers/tsxScan.ts`, `tests/unit/components/text-field.test.tsx` |
| WU-2 (Fase 1) | `npm run test -- tokens token-contrast token-ledger` | 4 archivos, 40/40 tests pass | N/A — cambio puramente estático (CSS/config), sin componente de runtime propio en esta fase; el drawer/badge/composer que consumirán estos tokens llegan en Fases 4-6 | `app/globals.css`, `tailwind.config.ts`, `tests/unit/tokens.test.ts`, `tests/unit/token-contrast.test.ts`, `tests/unit/token-ledger.test.ts` |

### Gates del lote #1

- `npm run test` (suite completa): **67 archivos, 603 passed + 2 skipped, 0 failed** (baseline
  `dev`: 66/596+2/0 → +1 archivo, +7 tests).
- `npm run typecheck`: limpio, 0 errores.
- `npm run lint`: 0 errores, 1 warning preexistente idéntico al baseline
  (`chat/page.tsx:50`, `react-hooks/exhaustive-deps`) — no tocado.
- `npm run build`: no se corrió explícitamente; cubierto indirectamente por el `webServer` de
  `npm run test:e2e` (build+start real).

### Archivos modificados/creados — lote #1

| Archivo | Acción | Qué se hizo |
|---|---|---|
| `apps/frontend/tests/unit/token-ledger.test.ts` | Modificado | Fix del lookahead de `hasLiveConsumer` (defecto 1); test RED/GREEN de la opacidad; ledger de los 6 tokens no-aterrizados |
| `apps/frontend/tests/unit/no-light-mode-tokens.test.ts` | Creado | Guard anti-modo-claro por nombre, con denylist de hex que excluye `#C7E1F1` (defecto 2) |
| `apps/frontend/tests/unit/helpers/tsxScan.ts` | Modificado | Agregado `collectFilesByExtensions` (genérico), `collectTsxFiles` ahora lo reusa |
| `apps/frontend/tests/unit/components/text-field.test.tsx` | Modificado | `try/catch` alrededor de `readFileSync` para fallar limpio en vez de lanzar (defecto 3) |
| `apps/frontend/app/globals.css` | Modificado | `--on-secondary-container: 203 60% 86%` |
| `apps/frontend/tailwind.config.ts` | Modificado | `on-secondary-container` (color), `m3-lg`/`m3-xl` (radio), `title-lg`/`title-md`/`label-sm` (tipografía), `m3-2` (sombra) |
| `apps/frontend/tests/unit/tokens.test.ts` | Modificado | Tests de los 7 tokens aterrizados + `test_elevation_2_utility_combines_both_shadow_layers` |
| `apps/frontend/tests/unit/token-contrast.test.ts` | Modificado | Fila de contraste `accent-foreground`/`on-secondary-container` |

### Desviaciones de `design.md` — lote #1

Ninguna. `design.md`'s propia tabla de la Decisión 2 (filas Aterriza: 1, 4, 5, 9, 10, 11, 12)
es la autoridad usada — la prosa introductoria de la Decisión 2 sigue sin corregirse en el
archivo original y NO se tocó (no es tarea de `sdd-apply` editar `design.md`).

### Supuestos heredados de `design.md` (no bloquean esta fase)

Supuestos A (badge en `On Secondary Container` vs `--accent`), B (par reposo/hover vs estado de
datos), C (copy duplicado de `info consumo`), E (placeholder no capturado) y las Preguntas
abiertas de Decisión 6/7 — ninguno bloquea la ejecución de estas tareas; los tres primeros
bloquean la fidelidad final y quedan para confirmación de diseño.

---

## LOTE #2 — Fase 2 (WU-3) + Fase 3 (WU-4)

### Tareas completadas

#### Fase 2 (WU-3) — la primitiva de tooltip

- [x] 2.1 — `npm install @radix-ui/react-tooltip` (`^1.2.16`) en `apps/frontend`. Los 9
  vulnerabilities `high` que reporta `npm audit` tras el install se verificaron
  **preexistentes**: `git stash` + `npm audit --json` sobre el árbol previo (sin este
  paquete) reporta el mismo total de 9 `high` (todos en `undici`, transitivo, no relacionado
  con `@radix-ui/react-tooltip`). `package-lock.json`/`package.json` quedan modificados en el
  árbol de trabajo — **no se commitea nada** (regla crítica de todos los lotes; el "commitear
  `package-lock.json`" que dice la redacción original de la tarea 2.1 se resuelve en Fase 9,
  junto con todo lo demás).
- [x] 2.2 — RED en `tests/unit/components/tooltip.test.tsx` (3 tests) y
  `tests/unit/IconTooltipButton.test.tsx` (7 tests): comportamiento por foco/Escape, sin
  asumir internals de Radix.
- [x] 2.3 — GREEN: `components/ui/tooltip.tsx` (envoltorio, forma de `hover-card.tsx`) y
  `components/molecules/IconTooltipButton.tsx` (`{description, icon, onClick, pressed?,
  className?}`, `aria-label={description}`, `TooltipProvider` montado dentro del
  componente).
- [x] 2.4 — `npm run test -- tooltip IconTooltipButton` en verde (10/10).

#### Fase 3 (WU-4) — controles de feedback + confirmación

- [x] 3.1 — RED en `tests/unit/FeedbackConfirmation.test.tsx` (2 tests) y
  `tests/unit/AnswerFeedbackControls.test.tsx` (8 tests, incluye 1 agregado sobre el
  invariante de `role="status"` único — ver abajo).
- [x] 3.2 — GREEN: `components/molecules/FeedbackConfirmation.tsx` (`role="status"`, copy
  verbatim) y `components/molecules/AnswerFeedbackControls.tsx` (`{confidence, usage, value,
  onVote}`; ⓘ consume `ConfidenceBadge` + `UsageBadge` tal cual, sin fetch).
- [x] 3.3 — `npm run test -- FeedbackConfirmation AnswerFeedbackControls` en verde (10/10).

### Radix `@radix-ui/react-tooltip` — lo que el paquete instalado hace realmente

`design.md` (Decisión 5) declaró explícitamente que su contrato de tooltip fue validado por
comportamiento INTENCIONADO, no por mecánica de `aria-describedby`, porque el paquete no estaba
instalado cuando se escribió. Este lote lo instaló y leyó el código fuente real en
`node_modules/@radix-ui/react-tooltip/dist/index.js` en vez de asumir. Hallazgos, verificados
contra el código, no contra documentación:

1. **`TooltipTrigger`** renderiza `aria-describedby={context.open ? context.contentId :
   undefined}` — la descripción vía `aria-describedby` **solo existe en el árbol de
   accesibilidad mientras el tooltip está abierto**. Cerrado (el estado por defecto y el más
   común), el control no tiene descripción alguna por ese mecanismo. Esto es EXACTAMENTE lo
   que `design.md` predijo sin poder verificarlo — confirmado, no contradicho.
2. **Foco de teclado abre sin demora.** `onFocus` llama `context.onOpen()` de forma
   incondicional (salvo que haya un `pointerdown` en curso) — `handleOpen()` limpia cualquier
   timer y abre inmediato. El delay de 700ms (`DEFAULT_DELAY_DURATION`) SOLO aplica al camino
   de `onPointerMove`/`onTriggerEnter` (hover de mouse), nunca al foco de teclado. Por eso los
   tests de foco no necesitan fake timers.
3. **`onClick` cierra el tooltip.** `TooltipTrigger` compone
   `composeEventHandlers(props.onClick, context.onClose)` — cualquier click en el trigger
   cierra su propio tooltip además de ejecutar el `onClick` del caller. Comportamiento natural
   y deseable acá (el click de un thumb no necesita dejar su propio tooltip abierto).
4. **Escape cierra vía `DismissableLayer`** (`onDismiss: onClose` en `TooltipContentImpl`) — el
   mismo mecanismo que ya ejercitan `DeleteConfirmDialog.test.tsx`/`DuplicateNameDialog.test.tsx`
   sobre `@radix-ui/react-dialog`. Verificado con `user.keyboard("{Escape}")`, no simulado.
5. **`TooltipContent` no tiene `role="tooltip"` propio** — Radix lo asigna dinámicamente
   (`role={ariaLabel ? undefined : "tooltip"}`); como este lote nunca pasa la prop `aria-label`
   AL CONTENIDO (solo al botón), `TooltipContent` siempre expone `role="tooltip"`. Los tests
   usan `getByRole("tooltip")`, no un selector de texto frágil.
6. **jsdom sí ejecuta el árbol completo** (Portal + Presence + los handlers de foco/Escape),
   aunque no calcule posición/layout real. `design.md`/`tasks.md` anticipaban un arnés
   "manual: foco/Escape (jsdom sin layout)" para WU-3 asumiendo que jsdom no podría probar
   esto — la ejecución real muestra que SÍ puede: los 6 tests de comportamiento (apertura por
   foco, cierre por Escape, en `tooltip.test.tsx` e `IconTooltipButton.test.tsx`) corren y
   pasan bajo `testing-library` sin ningún paso manual. La limitación real de jsdom (layout
   visual, posicionamiento del popper) sigue sin poder probarse — pero ESO nunca fue lo que la
   spec pide verificar; el contrato observable (nombre accesible, apertura, cierre) sí se
   verifica en automático. Corrección registrada para que `sdd-verify` no reabra el "manual"
   de `tasks.md`/`design.md` como brecha.

### El nombre accesible y la descripción — cómo quedan separados

Contrato de las 5 instancias solo-icono (20×20, sin label visible): el **nombre** accesible es
`aria-label={description}` en el `<button>` (siempre presente, verificado con
`toHaveAccessibleName`/`getAttribute("aria-label")` con el tooltip CERRADO, antes de cualquier
foco). La **descripción** visual (el tooltip de Radix) muestra el mismo `description` por
defecto — o, para el control ⓘ, contenido enriquecido vía la extensión aditiva
`tooltipContent?` (ver debajo). Ningún control depende de `aria-describedby` para tener nombre;
eso solo aporta fidelidad visual con Figma mientras está abierto.

### Extensión aditiva no prevista por el snippet de interfaz de `design.md`

El extracto de interfaces de `design.md` (`IconTooltipButtonProps`) documenta `description:
string; // aria-label Y contenido visible del tooltip` — un solo string para ambos usos. Eso es
cierto para thumb-up/thumb-down, pero la Decisión 6 exige que el tooltip ⓘ **renderice**
`ConfidenceBadge` + `UsageBadge` tal cual — contenido enriquecido, no un string. Se agregó
`tooltipContent?: React.ReactNode` a `IconTooltipButtonProps`, aditivo: si se omite, el
contenido visual sigue siendo `description` (contrato de Fase 2 sin cambios, verificado
re-corriendo `tooltip.test.tsx`/`IconTooltipButton.test.tsx` tras el cambio — 10/10 siguen en
verde). El `aria-label` NUNCA cambia con esta extensión: sigue siendo `description` sin importar
qué se pase en `tooltipContent`. No es una desviación de la Decisión 5 (el split
nombre/descripción se preserva); es una extensión necesaria para cumplir la Decisión 6 con el
contrato tal como está redactado.

### La confirmación NO es un tooltip

`1873:18815` ("toast feedback") renderiza como una pill celeste con el texto "Gracias, tu
feedback nos ayuda a mejorar las respuestas". Su frame se llama "toast feedback" y su instancia
interna es "Rich Tooltip", pero **dispara DESPUÉS del click del thumb**, no por hover/foco del
thumb — sus semánticas son las de una live region `role="status"`, con el visual de Figma
(`bg-accent`/`text-accent-foreground`, ambos tokens ya existentes). **Cero dependencia nueva.**
Implementada como tooltip habría quedado sin anunciar y se habría cerrado en el primer blur —
exactamente lo que `test_feedback_confirmation_persists_after_blur_unlike_a_tooltip` prueba: se
enfoca y se desenfoca OTRO control (no el thumb), y `FeedbackConfirmation` (que no está cableada
a ningún evento de foco/blur de ningún control) sigue en el DOM.

### El invariante de un solo `role="status"` — y el test que lo protege

`design.md` establece: **exactamente un `role="status"` por fase**. `ChatPanel.test.tsx:118`
usa `getByRole("status")`, que lanza si hay más de una coincidencia. El Spinner de "Procesando"
(Fase 7, fuera del alcance de este lote) y esta confirmación no deben estar vivos a la vez — el
del Spinner se condiciona SOLO a la fase de procesamiento, nunca simultáneo con una respuesta ya
votada. Este lote no puede reproducir el conflicto real (el Spinner vive en `ChatPanel`, que se
cablea en Fase 7), pero SÍ agrega un test propio que protege el invariante dentro de su propio
alcance:
`test_at_most_one_role_status_element_regardless_of_which_thumb_was_voted`
(`AnswerFeedbackControls.test.tsx`) — vota "up", `getAllByRole("status")` tiene longitud 1;
cambia el voto a "down" (`value` es un único campo `"up" | "down" | null`, nunca los dos a la
vez), `getAllByRole("status")` sigue en longitud 1. Este test queda como ancla explícita del
invariante para cuando Fase 7 cablee el Spinner junto a esta confirmación en `ChatPanel`.

### Qué pasa exactamente al hacer click en un thumb — persistencia declarada

El click SOLO llama `onVote(v)` (estado que vive en el caller — `ChatPanel`, Fase 7) y hace que
`AnswerFeedbackControls` monte `<FeedbackConfirmation />`. **No hay llamada de red, ni
`localStorage`, ni log de ningún tipo** — verificado con `vi.spyOn(globalThis, "fetch")` y
`expect(fetchSpy).not.toHaveBeenCalled()` en dos tests distintos
(`test_info_tooltip_content_matches_confidence_and_usage_badge_data_no_fetch`,
`test_thumb_click_makes_no_network_request`). Esto es una decisión explícita (`design.md`
Decisión 7), no un olvido: no existe endpoint de feedback en el backend (los routers son
`auth`, `generate`, `projects`, `query`, `sources`, `validate`) ni tabla para guardarlo. El copy
de la confirmación ("tu feedback nos ayuda a mejorar las respuestas") es el string verbatim
capturado de Figma — es una promesa de producto que el código actual **no puede** respaldar con
persistencia real. Se documenta como limitación DECLARADA, no silenciosa, en el comentario de
cabecera de `FeedbackConfirmation.tsx` y de `AnswerFeedbackControls.tsx`, y aquí. El endpoint
real y la política de retención quedan para el lote #2b, junto con la entidad conversación.

### El control ⓘ no necesita datos nuevos

Se verificó el shape real de los átomos antes de construir el control (no se asumió):
`components/atoms/ConfidenceBadge.tsx` expone `getConfidenceConfig(confidence: number | null)`
→ `{label, variant, classes}` y renderiza `<Badge data-testid="confidence-badge"
data-variant={variant}>{label} · {confidence.toFixed(2)}</Badge>`;
`components/atoms/UsageBadge.tsx` expone `{usage: QueryUsage | null}` y renderiza `null` si
`usage` es `null`, o `<Badge data-testid="usage-badge">{total} tokens (entrada {in} · salida
{out}) · ~US${cost} · {model}</Badge>` si no. `AnswerFeedbackControls` los consume TAL CUAL
(sin envoltorio de formato propio) dentro de `tooltipContent`, exactamente como pide la Decisión
6 — es una re-presentación de datos que la respuesta ya trae, no un requerimiento de datos
nuevo. Verificado sin mock de red: `test_info_tooltip_content_matches_confidence_and_usage_badge_data_no_fetch`
asienta contenido real (`0.99`, `3344 tokens`, `entrada 2854`, `salida 490`, `0.0053`, el
`model` de muestra) contra el tooltip renderizado.

### Copy verbatim — la ambigüedad heredada, sin resolver

Los 3 controles de este lote usan el copy exacto de `reference/figma-context.md`: thumb-up →
`Marcar como útil` (`1873:18807`); thumb-down → `Marcar como no relevante` (`1873:18811`); la
confirmación → `Gracias, tu feedback nos ayuda a mejorar las respuestas` (`1873:18816`).

**Supuesto/ambigüedad heredada, se lleva sin resolver (por instrucción explícita):**
`1873:18805` ("fragmento tooltip") y `1873:18809` ("info consumo tooltip") son ambos 348px y
comparten el string IDÉNTICO `Fragmento utilizado para generar esta respuesta`, aunque el
nombre del segundo frame dice que debería describir consumo. Se lee como un descuido del
archivo de diseño (variante duplicada sin actualizar el texto) — **no se inventa copy de
reemplazo**. `design.md` (Decisión 6) resolvió el nombre accesible INTERINO del control ⓘ como
`Confianza y consumo`, trazable a `confidence-badge` (`ConfidenceBadge.tsx`) y al nombre de
frame "info consumo tooltip", no a una invención de copy nueva. El test
`test_info_control_has_a_non_empty_accessible_name_when_tooltip_closed` verifica deliberadamente
solo que el nombre sea NO VACÍO (no el string exacto) — así queda alineado con lo que la spec
exige literalmente (`support-agent-answer-experience/spec.md:110-117`, que documenta la misma
ambigüedad como Open Assumption). Ninguno de los dos nodos `1873:18805`/`1873:18809` se
implementa en este lote — pertenecen a los chips de cita inline (`SourceCitation`), fuera del
alcance de Fase 2/3; su tarea de implementación no aparece en `tasks.md` Fase 2/3.
`us.anthropic.claude-haiku-4-5-20251001-v1:0` del `info tooltip` es dato de muestra de la
diseñadora (formato de model id esperado) — no se hardcodeó ningún model id; `UsageBadge` sigue
leyendo `usage.model` de la respuesta real.

### TDD Cycle Evidence — lote #2

| Tarea | Test File | Layer | Safety Net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 2.1 | — | Infra | N/A (dependencia nueva) | N/A | `npm install` exitoso; 9 `high` preexistentes verificados vía `git stash` + `npm audit` | N/A | N/A |
| 2.2/2.3 | `tests/unit/components/tooltip.test.tsx` | Componente | N/A (archivo nuevo) | ✅ Escrito — import a módulo inexistente, `Failed to resolve import` | ✅ 3/3 tras crear `components/ui/tooltip.tsx` | ✅ 3 casos (sin interacción / foco abre / Escape cierra) | ➖ Ninguno necesario — envoltorio mínimo, forma de `hover-card.tsx` |
| 2.2/2.3 | `tests/unit/IconTooltipButton.test.tsx` | Componente | N/A (archivo nuevo) | ✅ Escrito — mismo error de import | ✅ 7/7 tras crear `components/molecules/IconTooltipButton.tsx` | ✅ 7 casos (nombre accesible, click, `aria-pressed` true/omitido, foco abre, Escape cierra) | ➖ Ninguno necesario |
| 3.1/3.2 | `tests/unit/FeedbackConfirmation.test.tsx` | Componente | N/A (archivo nuevo) | ✅ Escrito — mismo error de import | ✅ 2/2 tras crear `components/molecules/FeedbackConfirmation.tsx` | ✅ 2 casos (copy verbatim, persiste tras blur de OTRO control) | ➖ Ninguno necesario |
| 3.1/3.2 | `tests/unit/AnswerFeedbackControls.test.tsx` | Componente | N/A (archivo nuevo) | ✅ Escrito — mismo error de import | ✅ 8/8 tras crear `components/molecules/AnswerFeedbackControls.tsx` (y extender `IconTooltipButton` con `tooltipContent?`) | ✅ 8 casos, incluye el invariante de `role="status"` único agregado por este lote | ➖ Ninguno necesario |
| 3.2 (extensión) | `tooltip.test.tsx` + `IconTooltipButton.test.tsx` (re-ejecutados) | Componente | ✅ 10/10 (verificado que la extensión aditiva `tooltipContent?` no rompe el contrato de Fase 2) | N/A (regresión, no nueva RED) | ✅ 10/10 sin cambios en las aserciones existentes | N/A | N/A |

### Test Summary — lote #2

- **Total tests escritos**: 20 (3 tooltip + 7 IconTooltipButton + 2 FeedbackConfirmation + 8
  AnswerFeedbackControls).
- **Total tests en verde**: 20/20.
- **Capas usadas**: Componente (20), Unit puro (0), E2E (0 — no aplica a este WU).
- **Approval tests**: Ninguno — no hubo tareas de refactor de código existente en este lote
  (la única modificación a código previo es la extensión aditiva de `IconTooltipButton`,
  cubierta por su propia suite re-ejecutada, no por approval tests).
- **Funciones puras creadas**: 0 (los 4 componentes son de presentación; la lógica pura
  (`deriveQueryPhase`) llega en Fase 4).

### Work Unit Evidence — lote #2

| WU | Comando de test enfocado | Resultado exacto | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|
| WU-3 (Fase 2) | `npm run test -- tooltip IconTooltipButton` | 2 archivos, 10/10 tests pass | Automatizado (no manual, ver hallazgo #6 arriba): `user.tab()` + `user.keyboard("{Escape}")` sobre jsdom ejercitan el foco/cierre real de Radix; sin arnés adicional | `components/ui/tooltip.tsx`, `components/molecules/IconTooltipButton.tsx`, `package.json`, `package-lock.json`, `tests/unit/components/tooltip.test.tsx`, `tests/unit/IconTooltipButton.test.tsx` |
| WU-4 (Fase 3) | `npm run test -- FeedbackConfirmation AnswerFeedbackControls` | 2 archivos, 10/10 tests pass | N/A — moléculas puras/controladas, sin fetch ni store; verificado explícitamente con spy de `fetch` no invocado | `components/molecules/FeedbackConfirmation.tsx`, `components/molecules/AnswerFeedbackControls.tsx`, `tests/unit/FeedbackConfirmation.test.tsx`, `tests/unit/AnswerFeedbackControls.test.tsx` |

### Gates de este lote (#2)

- `npm run test -- tooltip IconTooltipButton FeedbackConfirmation AnswerFeedbackControls`
  (**enfocado**, por instrucción explícita del orquestador para este lote — la suite completa
  se corre una sola vez al cierre del cambio, Fase 8): **4 archivos, 20/20 tests pass, 0
  failed**.
- `npm run typecheck`: limpio, 0 errores.
- `npm run lint`: 0 errores, 1 warning preexistente idéntico al baseline
  (`chat/page.tsx:50`, `react-hooks/exhaustive-deps`) — no tocado por este lote.
- `npm run build`/`npm run test:e2e`: no se corrieron en este lote (no forman parte del gate
  indicado por el orquestador para Fase 2/3; quedan para Fase 8, que es la única unidad capaz
  de producir fallos E2E nuevos según `design.md`). `npm run dev` no se ejecutó en ningún
  momento.

### Archivos modificados/creados — lote #2

| Archivo | Acción | Qué se hizo |
|---|---|---|
| `apps/frontend/package.json` | Modificado | `@radix-ui/react-tooltip: ^1.2.16` |
| `apps/frontend/package-lock.json` | Modificado | lockfile del install anterior |
| `apps/frontend/components/ui/tooltip.tsx` | Creado | Envoltorio Radix (`Tooltip`, `TooltipTrigger`, `TooltipContent`, `TooltipProvider`), forma de `hover-card.tsx` |
| `apps/frontend/components/molecules/IconTooltipButton.tsx` | Creado | `{description, icon, onClick, pressed?, className?, tooltipContent?}`; `aria-label` permanente; `TooltipProvider` propio |
| `apps/frontend/components/molecules/FeedbackConfirmation.tsx` | Creado | `role="status"`, copy verbatim, sin autodescarte |
| `apps/frontend/components/molecules/AnswerFeedbackControls.tsx` | Creado | `{confidence, usage, value, onVote}`; thumb-up/thumb-down/ⓘ; ⓘ consume `ConfidenceBadge`+`UsageBadge` vía `tooltipContent` |
| `apps/frontend/tests/unit/components/tooltip.test.tsx` | Creado | 3 tests de comportamiento del wrapper |
| `apps/frontend/tests/unit/IconTooltipButton.test.tsx` | Creado | 7 tests |
| `apps/frontend/tests/unit/FeedbackConfirmation.test.tsx` | Creado | 2 tests |
| `apps/frontend/tests/unit/AnswerFeedbackControls.test.tsx` | Creado | 8 tests, incluye el test del invariante `role="status"` único |
| `openspec/changes/figma-support-agent-migration/tasks.md` | Modificado | Fase 2 y Fase 3 marcadas `[x]` (2.1-2.4, 3.1-3.3) |
| `openspec/changes/figma-support-agent-migration/apply-progress.md` | Modificado | Reestructurado en secciones "LOTE #1"/"LOTE #2" (antes era un solo documento con subtítulo "(lote #2a)"); se agregó todo este lote |

### Desviaciones de `design.md` — lote #2

1. **Extensión aditiva `tooltipContent?` en `IconTooltipButtonProps`** — no aparece en el
   snippet de interfaces de `design.md`, que solo documenta `description` como contenido del
   tooltip. Necesaria para que la Decisión 6 (el ⓘ renderiza `ConfidenceBadge`+`UsageBadge`
   tal cual) sea posible sin romper la Decisión 5 (nombre accesible = `description` siempre).
   Documentada en el propio código (`IconTooltipButton.tsx`) y arriba.
2. **Arnés de runtime de WU-3 resultó automatizable**, no manual como anticipaban
   `tasks.md`/`design.md` — ver hallazgo #6 de la sección de Radix arriba. No es una desviación
   de alcance, es una mejora sobre lo previsto (más cobertura automatizada, no menos).

Ninguna otra desviación. El resto de las decisiones de `design.md` (5, 6, 7) se implementaron
tal como están redactadas.

### Supuestos y preguntas abiertas que este lote NO resuelve (se llevan, no se bloquean)

- **Copy duplicado `1873:18805`/`1873:18809`** (Supuesto C) — sin resolver, documentado arriba
  y en el código. No bloquea Fase 2/3 porque ninguno de esos dos nodos se implementa en este
  lote.
- **Nombre accesible interino del ⓘ** (`Confianza y consumo`) — interino por diseño, el test
  solo exige no-vacío, tal como pide la spec.
- **Persistencia del feedback** (Decisión 7) — declarada como NO implementada en este lote,
  registrada como limitación explícita, no silenciosa.
- **Preguntas abiertas de `design.md`** (¿se acepta el label largo de confianza? ¿se acepta que
  el feedback no persista?) — siguen abiertas para quien apruebe el cambio; no bloquean
  `sdd-apply`.

### Tareas restantes tras el lote #2 (histórico, ver LOTE #3 abajo para el estado actual)

- [ ] Fase 4 (WU-5) — Composer: `TextField`, `Spinner`, fase derivada
- [ ] Fase 5 (WU-6) — Estado vacío + layout 2+1
- [ ] Fase 6 (WU-7a) — Card de fuente + drawer
- [ ] Fase 7 (WU-7b) — Cableado de `ChatPanel` (aquí se integran `AnswerFeedbackControls` y
  `FeedbackConfirmation` de este lote dentro de `MessageBubble`/`ChatPanel`, y se vuelve
  observable en integración el invariante de `role="status"` único frente al Spinner)
- [ ] Fase 8 (WU-8) — Retiro de dos paneles + bajas D1 + E2E final
- [ ] Fase 9 (WU-9) — `review-start` (árbol sucio) → commits

### Rama y estado de git tras el lote #2 (histórico)

Rama `feat/figma-support-agent-migration`, creada desde `dev` (`e973a9e`). **Ningún commit
nuevo** — todo el trabajo de ambos lotes queda en el árbol de trabajo (working tree), sin stage
ni commit, tal como exige la regla crítica. `git status --short` al cierre de este lote (#2)
muestra, además de los 9 archivos que dejó el lote #1 (7 modificados + 1 nuevo test +
`openspec/changes/...` nuevo), los archivos nuevos/modificados del lote #2 listados en la tabla
de arriba: `package.json`, `package-lock.json`, 4 componentes nuevos, 4 archivos de test
nuevos, y `tasks.md`/`apply-progress.md` modificados. Ninguna de las dos listas se solapa.

---

## LOTE #3 — Fase 4 (WU-5) + Fase 5 (WU-6)

### Tareas completadas

#### Fase 4 (WU-5) — composer: `TextField`, `Spinner`, fase derivada

- [x] 4.1 — RED: `test_text_field_hides_label_visually_while_preserving_accessible_name` en
  `tests/unit/components/text-field.test.tsx` (más
  `test_text_field_label_stays_visible_by_default_when_labelHidden_is_omitted`, no listado en
  `tasks.md` pero necesario para probar el default sin cambios).
- [x] 4.2 — GREEN: `labelHidden?` en `components/ui/text-field.tsx` (label `sr-only` vía
  `cn`, conserva `htmlFor`/nombre accesible).
- [x] 4.3 — RED en `tests/unit/ChatComposer.test.tsx`:
  `test_chat_composer_question_input_renders_via_textfield_primitive`,
  `test_submit_control_is_disabled_when_question_is_empty`,
  `test_submit_control_is_enabled_once_question_has_content`,
  `test_new_chat_button_deviation_is_documented_with_todo_2b` (más
  `test_submit_control_is_disabled_when_question_is_only_whitespace` y un test que confirma
  que el botón ya no monta su propio `Spinner`, ninguno listado en `tasks.md` pero necesarios
  para cerrar los casos de espacios-en-blanco y el traslado del `Spinner`); se actualizó
  `test_submit_control_is_enabled_when_not_pending` para tipear texto no vacío antes de la
  aserción. RED en `lib/chat/queryPhase.test.ts`: los 4 casos + precedencia.
- [x] 4.4 — GREEN: `lib/chat/queryPhase.ts` (`deriveQueryPhase`, puro, sin DOM);
  `components/organisms/ChatComposer.tsx` adopta `TextField labelHidden label="Pregunta"`,
  retira su `Spinner`, deshabilita el envío con la pregunta (recortada) vacía vía una fase
  local `idle | typing | disabled`, conserva "＋ Nuevo chat" con comentario `TODO(#2b)`.
  Confirmado el defecto de guard esperado: `test_text_field_primitive_not_imported_by_legacy_inputs`
  quedó en rojo (`ChatComposer.tsx` ahora referencia `TextField`) — evidencia real capturada
  abajo.
- [x] 4.5 — GREEN: `ChatComposer.tsx` fuera de `LEGACY_INPUT_FILES` en
  `tests/unit/components/text-field.test.tsx` (lista queda en 5); guard verde de nuevo.
  Comentarios de cabecera de `text-field.tsx`/`text-field.test.tsx` actualizados (ya no dicen
  "seis call sites").
- [x] 4.6 — `npm run test -- text-field ChatComposer queryPhase` en verde: **26/26**.
- [x] 4.7 (agregado en este lote, fuera de la numeración original de `tasks.md` — instrucción
  explícita del orquestador para esta tanda de apply): pull-forward angosto de una porción de
  la tarea 7.1/7.2 (`design.md`/`tasks.md` la asignan a Fase 7/WU-7b). Ver sección dedicada
  abajo ("El Spinner: por qué se tocó `ChatPanel.tsx` en Fase 4, no en Fase 7").

#### Fase 5 (WU-6) — estado vacío + layout 2+1

- [x] 5.1 — RED: `tests/unit/EmptyQueryState.test.tsx` con
  `test_empty_state_renders_icon_copy_and_three_suggestion_chips_two_over_one` y
  `test_clicking_suggestion_chip_submits_it_as_the_question`; caso nuevo
  `test_layout_two_plus_one_splits_first_two_and_rest_into_separate_dom_groupings` en
  `FollowUpChips.test.tsx` (más `test_default_layout_is_a_single_wrap_grouping_unlike_two_plus_one`,
  no listado en `tasks.md`, agregado para fijar que el `layout` default sigue sin cambios).
- [x] 5.2 — GREEN: `components/molecules/EmptyQueryState.tsx` (chip `manage_search` →
  `SearchCheck` de `lucide-react`, ver sección de icono abajo; 2 líneas de copy verbatim; 3
  chips vía `FollowUpChips layout="two-plus-one"`, reusado, no un chip paralelo);
  `layout?: "wrap" | "two-plus-one"` agregado a `FollowUpChips.tsx` con un sub-componente
  `Chip` interno para no duplicar el markup del botón entre los dos layouts.
- [x] 5.3 — `npm run test -- EmptyQueryState FollowUpChips` en verde: **9/9**.

### El Spinner: por qué se tocó `ChatPanel.tsx` en Fase 4, no en Fase 7

`tasks.md` asigna literalmente "mueve `Spinner` a la fila «Procesando»" a la tarea 7.2
(Fase 7/WU-7b), y el rollback boundary documentado de WU-5 en `design.md`/`tasks.md` no incluye
`ChatPanel.tsx`. Sin embargo, la instrucción de esta tanda de apply pidió explícitamente
resolver el invariante de un solo `role="status"` dentro de Fase 4, y hay una razón técnica
real, no solo de instrucción: la tarea 4.4 (`tasks.md`, redacción original) exige "retira su
`Spinner`" del botón de `ChatComposer` — sin moverlo a otro lado, `ChatPanel.test.tsx` queda con
**cero** `role="status"` mientras `isPending`. Se confirmó por ejecución real, no se asumió:
antes del fix de `ChatPanel.tsx`, `npm run test -- ChatPanel` reportó
`test_spinner_visible_when_is_pending_true` fallando con
`Unable to find an accessible element with the role "status"` — exactamente la regresión que
`design.md` (Decisión 3) predice si se hace 4.4 sin el traslado.

Alcance del pull-forward, deliberadamente angosto:
- `ChatPanel.tsx` importa `deriveQueryPhase` y calcula `queryPhase` — su única lectura en este
  lote (no se monta `EmptyQueryState`, no hay drawer, no hay cableado de feedback: eso sigue
  siendo Fase 7).
- La fila «Procesando» pasa de 3 `<span>` con `animate-bounce` al átomo `Spinner` existente,
  sin cambios propios.
- La condición de esa fila pasa de `isPending && pendingQuestion` a `queryPhase === "processing"`
  **sola** — la precedencia exacta que `design.md` (Decisión 3) describe para que
  `test_spinner_visible_when_is_pending_true` (que nunca envía nada, `pendingQuestion === null`)
  siga en verde sin tocarse. El eco de `pendingQuestion` queda como condicional anidado
  independiente dentro del mismo bloque.
- La burbuja `bg-accent`/`text-accent-foreground` de usuario (Decisión 7, parte de 7.1/7.2) NO
  se tocó — sigue en `bg-nav`/`text-nav-foreground`, sin cambios; eso es explícitamente Fase 7.

### `ChatPanel.test.tsx` — lo que cambió y lo que no

**Lo que se agregó** (ambos con los nombres exactos que `tasks.md` reserva para la tarea 7.1,
adelantados aquí porque prueban justamente la porción de 7.1/7.2 que se adelantó):
`test_processing_bubble_renders_spinner_atom_not_animated_dots` (afirma que no queda ningún
`.animate-bounce` en el DOM y que el `Spinner` sí renderiza) y
`test_at_most_one_role_status_element_while_pending` (`getAllByRole("status")` tiene longitud
exactamente 1). Fase 7 no necesita re-agregarlos — puede asumir que ya existen.

**Lo que se modificó, y por qué**: `test_spinner_hidden_when_response_received` (existente,
`isPending: false, isSuccess: true, data: FULL_RESPONSE`) verificaba que el botón de envío
estuviera habilitado. Con la tarea 4.3/4.4 (`composer-submit-disabled-while-question-is-empty`)
el composer vacío deshabilita el envío incluso sin `isPending`, así que ese test —que nunca
tipea nada en el input— empezó a fallar con `submitBtn` deshabilitado. Se corrigió exactamente
igual que `tasks.md` ya pedía para el equivalente en `ChatComposer.test.tsx`: tipear una
pregunta antes de afirmar el botón habilitado, para que el test siga aislando la condición que
fue escrito para cubrir (`isPending`), no la nueva condición de vacío. Confirmado con ejecución
real: rojo con el mensaje `Received element is disabled` antes del fix; verde después.

**Lo que NO se tocó, contra lo que la instrucción de esta tanda anticipaba como posible**:
`test_spinner_visible_when_is_pending_true` (línea 118 de la redacción original, antes de
agregar el bloque de cabecera nuevo) **no necesitó actualizarse** — sigue con la misma
aserción `getByRole("status")` de siempre. La razón es la precedencia de Decisión 3
mencionada arriba: al gatear la fila «Procesando» por `queryPhase === "processing"` (que solo
depende de `isPending`), no por `pendingQuestion`, el mock de ese test (`isPending: true`, sin
submit real) sigue produciendo exactamente un `role="status"`. Se declara explícitamente
porque la instrucción de esta tanda decía "si rompe, es esperado, actualizarlo" — no rompió;
documentado en vez de asumido.

### El icono `manage_search` — sin match exacto en lucide-react

`reference/figma-context.md` nombra el ícono de Material Symbols `manage_search` (lupa con
checkmark). `lucide-react` (ya dependencia, cero paquete nuevo) no tiene un icono con ese nombre
exacto — se auditaron los ~60 exports que contienen "search"; el análogo visual más cercano
(lupa + checkmark) es `SearchCheck`. Elección razonada, no verificada pixel-a-pixel contra
Figma (esta fase no tiene herramientas MCP de Figma, igual que el resto de este cambio) — queda
como Supuesto heredado del mismo tipo que el Supuesto D de `design.md`.

### Honestidad de test en `EmptyQueryState`/`FollowUpChips` — qué es estructural y qué es visual

`support-agent-answer-experience/spec.md` pide literalmente afirmar "dos agrupaciones DOM: una
con 2 chips y otra con 1 chip centrado". Eso es un hecho **estructural** (qué elemento es
padre de cuál) — jsdom sí puede afirmarlo con `parentElement`/`children`, y así se hizo en
ambos archivos de test. Lo que jsdom **no puede** afirmar, y que ningún test de este lote
finge probar, es el arreglo **visual** real en pantalla: que ese `flex-wrap` efectivamente
pinte 2 chips en una fila y el tercero centrado debajo en el viewport real, con las coordenadas
de Figma (`Frame 1000003129` 1190×76, con cada `Input chip` en su `x/y` exacto). Esa distinción
—estructura de DOM (real, probada) vs. layout visual (no probado, declarado)— es la que separa
la instrucción de esta tanda ("declarar el arreglo visual como no verificado en vez de nombrar
un test falso") de simplemente no probar nada.

### TDD Cycle Evidence — lote #3

| Tarea | Test File | RED (motivo real) | GREEN | REFACTOR |
|---|---|---|---|---|
| 4.1/4.2 | `lib/chat/queryPhase.test.ts` | Import a módulo inexistente — `Failed to resolve import` | 4/4 tras crear `queryPhase.ts` | Ninguno necesario |
| 4.1/4.2 | `text-field.test.tsx` (`labelHidden`) | `expected 'text-sm font-medium text-foreground' to match /sr-only/` | 10/10 tras agregar `labelHidden?` con `cn(...)` | Ninguno necesario |
| 4.3/4.4 | `ChatComposer.test.tsx` (6 tests nuevos/modificados) | 6/12 fallando: `getByRole("textbox")` sin `<label for>` real, botón habilitado con pregunta vacía, sin comentario `TODO(#2b)`, `Spinner` aún presente | 12/12 tras adoptar `TextField`, deshabilitar por vacío, agregar el comentario y retirar el `Spinner` | Ninguno necesario |
| 4.4/4.5 | `text-field.test.tsx` (guard `LEGACY_INPUT_FILES`) | Defecto de guard esperado y confirmado: `expected [Array(1)] to deeply equal []` nombrando `ChatComposer.tsx` | 10/10 tras quitar la entrada de la lista | Comentarios de cabecera actualizados (ya no "seis call sites") |
| 4.7 (pull-forward) | `ChatPanel.test.tsx` (2 tests nuevos) | 4/4 fallando (los 2 nuevos + los 2 pre-existentes de Spinner, con `Unable to find an accessible element with the role "status"` en los pre-existentes) | 15/15 (13 pass + 2 skip pre-existentes) tras mover el `Spinner` a la fila «Procesando» y gatearla por `queryPhase` | `test_spinner_hidden_when_response_received` ajustado (tipear pregunta) por la misma razón que 4.3 |
| 5.1/5.2 | `FollowUpChips.test.tsx` (`layout="two-plus-one"`) | `expected <div> not to be <div>` — el layout nuevo no se distinguía del default | 7/7 tras el split en 2 agrupaciones | Extraído sub-componente `Chip` para no duplicar el botón |
| 5.1/5.2 | `EmptyQueryState.test.tsx` | Import a módulo inexistente | 2/2 tras crear el componente | Ninguno necesario |

### Test Summary — lote #3

- **Total tests escritos/modificados**: 4 (`queryPhase`) + 2 (`text-field` labelHidden) + 6
  (`ChatComposer`, incluye 1 modificado) + 2 (`ChatPanel`, más 1 modificado) + 2
  (`FollowUpChips`, nuevo layout) + 2 (`EmptyQueryState`) = **18 tests nuevos**, 3 modificados
  (`test_submit_control_is_enabled_when_not_pending`,
  `test_spinner_hidden_when_response_received`, y el guard `LEGACY_INPUT_FILES` que no cambió
  de nombre pero sí de contenido de lista).
- **Total tests en verde** (comando enfocado de Fase 4/5 + guards/tokens adyacentes
  verificados por colateral): **57 passed + 2 skipped, 0 failed** (ver Work Unit Evidence).
- **Capas usadas**: Unit puro (4, `deriveQueryPhase`), Unit estático (guard `LEGACY_INPUT_FILES`,
  sin cambio de capa), Componente (el resto).
- **Funciones puras creadas**: 1 (`deriveQueryPhase`, con sus 4 tests dedicados, escrita y
  verificada ANTES de cablearla en `ChatPanel.tsx`, tal como pedía la instrucción de esta
  tanda).

### Work Unit Evidence — lote #3

| WU | Comando de test enfocado | Resultado exacto | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|
| WU-5 (Fase 4, + pull-forward 4.7) | `npm run test -- text-field ChatComposer queryPhase` | 3 archivos, 26/26 tests pass | N/A directo, pero el pull-forward 4.7 se verificó también con `npm run test -- ChatPanel` (13 passed + 2 skipped, 0 failed) para confirmar que no rompió nada fuera del comando enfocado original | `components/ui/text-field.tsx`, `components/organisms/ChatComposer.tsx`, `lib/chat/queryPhase.ts`, `lib/chat/queryPhase.test.ts`, `tests/unit/components/text-field.test.tsx`, `tests/unit/ChatComposer.test.tsx`; adicional por 4.7: `components/organisms/ChatPanel.tsx`, `tests/unit/ChatPanel.test.tsx` |
| WU-6 (Fase 5) | `npm run test -- EmptyQueryState FollowUpChips` | 2 archivos, 9/9 tests pass | N/A — moléculas puras, sin fetch ni store, `EmptyQueryState` no cableada dentro de `ChatPanel` en este lote | `components/molecules/EmptyQueryState.tsx`, `components/molecules/FollowUpChips.tsx`, `tests/unit/EmptyQueryState.test.tsx`, `tests/unit/FollowUpChips.test.tsx` |

Verificación colateral adicional (no exigida por el comando enfocado, corrida para descartar
efectos cruzados de tocar `ChatComposer.tsx`/`ChatPanel.tsx`, primitivas ya consumidas por
otros guards): `npm run test -- ChatPageLayout native-control-themed-background
no-hardcoded-colors token-ledger` → 4 archivos, 13/13 tests pass, sin regresiones.

### Gates de este lote (#3)

- `npm run test -- text-field ChatComposer queryPhase EmptyQueryState FollowUpChips ChatPanel
  token-ledger no-hardcoded-colors native-control-themed-background` (**enfocado**, unión de
  los comandos de WU-5/WU-6 más los guards colaterales verificados): **9 archivos, 57 passed +
  2 skipped, 0 failed**. Los 2 skips son los mismos `it.skip` pre-existentes documentados en
  `ChatPanel.test.tsx` (deuda técnica no de este lote, ver comentario `TODO(deuda...)` en el
  archivo).
- `npm run typecheck`: encontró **1 error real** durante este lote —
  `Property 'labels' does not exist on type 'HTMLElement'` en
  `ChatComposer.test.tsx:130` (el `getByRole` devuelve `HTMLElement`, no
  `HTMLInputElement`). Corregido con un cast `as HTMLInputElement` en el propio test.
  Re-corrida: limpio, 0 errores.
- `npm run lint`: 0 errores, 1 warning preexistente idéntico al baseline
  (`chat/page.tsx:50`, `react-hooks/exhaustive-deps`) — no tocado por este lote.
- `npm run build`/`npm run test:e2e`: no se corrieron en este lote (mismo criterio que el lote
  #2 — quedan para Fase 8). `npm run dev` no se ejecutó en ningún momento.
- Suite completa (`npm run test` sin filtro): **no se corrió en este lote** — el orquestador
  pidió gates enfocados para esta tanda; la suite completa corre una sola vez al cierre en
  Fase 8 (8.8), como en los lotes anteriores.

### Archivos modificados/creados — lote #3

| Archivo | Acción | Qué se hizo |
|---|---|---|
| `apps/frontend/lib/chat/queryPhase.ts` | Creado | `deriveQueryPhase` puro, `empty\|processing\|answered` |
| `apps/frontend/lib/chat/queryPhase.test.ts` | Creado | 4 tests + precedencia |
| `apps/frontend/components/ui/text-field.tsx` | Modificado | `labelHidden?` (sr-only), comentario de cabecera actualizado |
| `apps/frontend/tests/unit/components/text-field.test.tsx` | Modificado | 2 tests de `labelHidden`; `ChatComposer.tsx` retirado de `LEGACY_INPUT_FILES`; comentarios de cabecera actualizados |
| `apps/frontend/components/organisms/ChatComposer.tsx` | Modificado | Adopta `TextField`; retira su `Spinner`; fase local `idle\|typing\|disabled`; comentario `TODO(#2b)` |
| `apps/frontend/tests/unit/ChatComposer.test.tsx` | Modificado | 6 tests nuevos/modificados (TextField, vacío/whitespace, TODO comment, ausencia de Spinner) |
| `apps/frontend/components/organisms/ChatPanel.tsx` | Modificado (pull-forward 4.7) | Importa `deriveQueryPhase`; fila «Procesando» usa `Spinner` gateado por `queryPhase`, ya no 3 puntos `animate-bounce` |
| `apps/frontend/tests/unit/ChatPanel.test.tsx` | Modificado (pull-forward 4.7) | 2 tests nuevos (`_spinner_atom_not_animated_dots`, `_at_most_one_role_status...`); 1 test ajustado (`test_spinner_hidden_when_response_received`, tipea pregunta) |
| `apps/frontend/components/molecules/FollowUpChips.tsx` | Modificado | `layout?: "wrap"\|"two-plus-one"`; sub-componente `Chip` interno |
| `apps/frontend/tests/unit/FollowUpChips.test.tsx` | Modificado | 2 tests nuevos para el layout |
| `apps/frontend/components/molecules/EmptyQueryState.tsx` | Creado | Chip `SearchCheck` + 2 líneas de copy + `FollowUpChips layout="two-plus-one"` |
| `apps/frontend/tests/unit/EmptyQueryState.test.tsx` | Creado | 2 tests |
| `openspec/changes/figma-support-agent-migration/tasks.md` | Modificado | Fase 4 (4.1-4.7) y Fase 5 (5.1-5.3) marcadas `[x]`; nota del pull-forward 4.7; nota de no-automatizable en Fase 5 |
| `openspec/changes/figma-support-agent-migration/apply-progress.md` | Modificado | Este lote (#3) agregado |

### Desviaciones de `design.md`/`tasks.md` — lote #3

1. **Pull-forward de una porción de la tarea 7.1/7.2 hacia Fase 4** — documentado en detalle
   arriba ("El Spinner: por qué se tocó `ChatPanel.tsx` en Fase 4, no en Fase 7"). Instrucción
   explícita del orquestador para esta tanda, con una razón técnica real detrás (sin el
   traslado, 4.4 por sí sola regresiona `ChatPanel.test.tsx` a cero `role="status"`). Fase 7
   NO necesita repetir `test_processing_bubble_renders_spinner_atom_not_animated_dots` ni
   `test_at_most_one_role_status_element_while_pending` — ya existen y están en verde; sí le
   queda todo lo demás (montar `EmptyQueryState`, el drawer, el cableado de feedback, la
   burbuja `bg-accent`).
2. **Icono `manage_search` sin match exacto** — se eligió `SearchCheck` de `lucide-react` (ver
   sección dedicada arriba). No es una invención de icono nuevo ni una dependencia nueva; es
   una elección razonada del mismo tipo que los Supuestos heredados de `design.md`.
3. **6 tests adicionales no listados literalmente en `tasks.md`** (whitespace-only en
   `ChatComposer`, ausencia de Spinner en el botón, default `labelHidden` sin cambios, default
   layout `wrap` sin cambios) — todos cubren un caso borde real y necesario del mismo
   requirement ya asignado a esa tarea, no una intención nueva. Ninguno contradice o reemplaza
   los tests que `tasks.md` sí nombra.

Ninguna otra desviación. El resto de las decisiones de `design.md` (2, 3, 8) se implementaron
tal como están redactadas.

### Tareas restantes (Fases 6-9)

- [ ] Fase 6 (WU-7a) — Card de fuente + drawer
- [ ] Fase 7 (WU-7b) — Cableado de `ChatPanel` (falta: montar `EmptyQueryState` en el vacío, el
  drawer de fuentes, el cableado de `AnswerFeedbackControls`/`FeedbackConfirmation` dentro de
  `MessageBubble`/`ChatPanel`, la burbuja de usuario `bg-accent`/`text-accent-foreground`)
- [ ] Fase 8 (WU-8) — Retiro de dos paneles + bajas D1 + E2E final
- [ ] Fase 9 (WU-9) — `review-start` (árbol sucio) → commits

### Rama y estado de git (acumulado, lotes #1 + #2 + #3)

Rama `feat/figma-support-agent-migration`, creada desde `dev` (`e973a9e`). **Ningún commit
nuevo** — todo el trabajo de los tres lotes queda en el árbol de trabajo (working tree), sin
stage ni commit, tal como exige la regla crítica. Además de los archivos que dejaron los lotes
#1 y #2, este lote agrega 4 archivos creados y 8 modificados (ver tabla arriba); ninguno se
superpone con las listas de los lotes anteriores salvo `tasks.md`/`apply-progress.md`, que se
actualizan de forma acumulativa en cada lote por diseño.

### Estado (histórico, ver LOTE #4 abajo para el estado actual)

6/9 fases completas (Fase 0, Fase 1, Fase 2, Fase 3, Fase 4, Fase 5). Listo para el siguiente
lote de apply (Fase 6 en adelante) sobre la misma rama, sin commitear.

---

## LOTE #4 — Fase 6 (WU-7a) + Fase 7 (WU-7b)

### Tareas completadas

#### Fase 6 (WU-7a) — card de fuente + drawer, presentacional

- [x] 6.1 — RED en `tests/unit/SourceGroupList.test.tsx`:
  `test_source_drawer_card_renders_rest_state_by_default`,
  `test_source_drawer_card_shows_solid_state_on_hover_or_focus` (hover JS-driven vía
  `onMouseEnter`/`onMouseLeave`, foco vía `user.tab()` — nunca `:hover` CSS puro).
- [x] 6.2 — RED en `tests/unit/SourcesDrawer.test.tsx` (archivo nuevo):
  `test_fundamentado_affordance_opens_drawer_with_current_answer_sources_no_fetch`,
  `test_source_drawer_closes_on_escape_or_close_button_and_returns_focus`.
- [x] 6.3 — GREEN: `components/molecules/SourceGroupList.tsx` extendido — badge circular
  (`bg-on-secondary-container`/`text-accent-foreground`), icono `ExternalLink`, título
  con `line-clamp-2`/`text-title-md`, contador con `text-label-sm`, contenedor
  `rounded-m3-lg`, par reposo (`border-border`/`text-muted-foreground`, sin relleno) /
  hover-focus (`bg-card`/`text-foreground`), prop aditiva `showHeading?` (default
  `true`).
- [x] 6.4 — GREEN: `components/organisms/SourcesDrawer.tsx` (archivo nuevo) —
  `{sources, open, onOpenChange}` puro sobre `components/ui/sheet.tsx`; reusa
  `SourceGroupList`/`groupSources`; retorno de foco propio vía
  `onOpenAutoFocus`/`onCloseAutoFocus` (ver sección dedicada abajo — Radix por sí solo
  no lo resuelve sin un `SheetTrigger`, que este componente deliberadamente no tiene).
- [x] 6.5 — `npm run test -- SourceGroupList SourcesDrawer` en verde: **17/17** (3
  archivos: `SourceGroupList.test.tsx`, `SourceGroupList-numbered-cards.test.tsx`,
  `SourcesDrawer.test.tsx`).

#### Fase 7 (WU-7b) — cableado de `ChatPanel`

- [x] 7.1 — RED en `tests/unit/ChatPanel.test.tsx`: 5 tests nuevos (ver lista en el
  header del archivo) + 4 tests preexistentes actualizados (ver sección dedicada). RED
  en `tests/unit/MessageBubble.test.tsx`: 4 tests nuevos para `onOpenSources?`/
  `actions?`. RED en `tests/unit/AnswerFeedbackControls.test.tsx`: 2 tests nuevos para
  `suppressConfirmation?` (prop no listada en `tasks.md`/`design.md` — defecto real
  encontrado por este lote, ver sección dedicada).
- [x] 7.2 — GREEN: `components/organisms/ChatPanel.tsx` reescrito — `EmptyQueryState`
  en la fase vacía; `openSourcesForMessageId`/`SourcesDrawer` único en la raíz;
  `feedback: Record<number,"up"|"down">`; `UserQuestionBubble` (`bg-accent`/
  `text-accent-foreground`) extraída como único punto de verdad para la burbuja de
  historial y el eco de `pendingQuestion`; `FOLLOW_UP_PROMPTS` reemplazado por el copy
  capturado de Figma; `onContextChange` retirado.
- [x] 7.3 — GREEN: `components/molecules/MessageBubble.tsx` — `onOpenSources?`
  (pill → botón), `actions?` (sustituye la fila de badges).
- [x] 7.4 — `npm run test -- ChatPanel MessageBubble` en verde: **39/39 + 2 skips
  preexistentes** (2 archivos: `ChatPanel.test.tsx`, `MessageBubble.test.tsx` +
  `MessageBubble-citations.test.tsx`, que el mismo glob captura).

### Reuso vs. construcción nueva — card de fuente y drawer

**`SourceGroupList` se extiende, no se duplica.** Antes de tocar nada se leyó el
componente y sus 3 suites existentes (`SourceGroupList.test.tsx`,
`SourceGroupList-numbered-cards.test.tsx`, `MessageBubble.test.tsx`) para confirmar el
contrato congelado (`data-testid="source-group"`/`"source-number"`, texto verbatim,
`groupSources` como única fuente de agrupación). Razones para extender en vez de crear
una card paralela para el drawer:

1. **`groupSources`/dedup por URL ya vive ahí.** Una card nueva para el drawer
   necesitaría la MISMA lógica de agrupación — duplicarla es exactamente el tipo de
   deriva que este proyecto viene corrigiendo (ver `token-ledger.test.ts`'s propio
   propósito).
2. **El contrato ya está fijado por 3 suites en verde.** Extender aditivamente
   (nuevas clases, un badge circular en vez de cuadrado, un ícono nuevo, una prop
   `showHeading?`) preserva las 15 aserciones existentes sin tocarlas — verificado
   corriendo las 3 suites después del cambio (32/32 antes de tocar `SourcesDrawer`,
   17/17 con el archivo nuevo incluido).
3. **Es el MISMO componente el que hoy renderiza inline dentro de `MessageBubble`.**
   Construir una segunda card violaría el criterio de no-código-muerto que este
   proyecto aplica en su propio `token-ledger.test.ts` — dos implementaciones para el
   mismo dato (una card de fuente) es la definición de deriva.

`SourcesDrawer.tsx` reusa `SourceGroupList` con `showHeading={false}` (prop aditiva,
consumidor real e inmediato — a diferencia de la prop `dimmed` que `design.md` rechazó
explícitamente por nacer sin consumidor) para no repetir el texto "Fuentes" que el
propio `SheetTitle` del drawer ya muestra.

### Dos supuestos abiertos que este lote lleva, no resuelve

- **Supuesto A — color del badge.** `design.md` (Decisión 2, fila 1) elige
  `On Secondary Container` (`#c7e1f1`, aterrizado en Fase 1 como
  `--on-secondary-container`) para el badge numerado. `figma-context.md` solo dice
  "badge numerado en azul claro", que también podría leerse como `--accent`
  (`#9fcbf2`). Ninguna lectura de `get_design_context` sobre `1873:18782` ocurrió en
  este lote (sin herramientas MCP de Figma). Implementado con la elección ya aterrizada
  de Fase 1 (`bg-on-secondary-container text-accent-foreground`, contraste ~11.1:1),
  documentado en el header de `SourceGroupList.tsx` como sin resolver.
- **Supuesto B — el par reposo/hover, no un estado de datos `dimmed`.** `design.md`
  (Decisión 4) leyó el par Default/`Property 1=Variant2` de Figma como reposo/hover-
  focus y RECHAZÓ explícitamente una prop `dimmed` orientada a datos porque, en este
  lote, el drawer siempre recibe fuentes completas y sin latencia — ningún estado del
  modelo podría setear `dimmed=true`, así que la prop nacería muerta. Esta decisión se
  mantiene tal cual (no se reabre). Implementación: el badge numerado permanece
  visible en AMBOS estados (reposo y hover/focus) — la redacción literal de la spec
  ("pasa a fondo sólido + texto legible + badge numerado visible" para hover/focus) se
  leyó como una enumeración de lo que caracteriza ese estado, no como una afirmación de
  que el badge esté AUSENTE en reposo (el escenario de reposo solo describe borde +
  texto atenuado, sin mencionar el badge en absoluto). Ocultar el badge en reposo no
  tiene respaldo de diseño y produciría una UI que parece rota; se declara la lectura
  elegida en vez de inventar un tercer estado.

### El retorno de foco del drawer — por qué necesitó código propio, no solo Radix

`tasks.md` (6.2) pide que el drawer "cierre con Escape o botón X y el foco vuelva al
control que lo abrió". Antes de escribir el test se leyó el código fuente real de
`@radix-ui/react-dialog` y `@radix-ui/react-focus-scope` (no la documentación — sin
herramientas MCP de Figma tampoco hay acceso a más docs de Radix en este entorno):

1. `DialogContentModal` (la variante que usa `SheetContent`, `modal` por defecto)
   SIEMPRE llama `event.preventDefault()` en su propio `onCloseAutoFocus` y luego
   `context.triggerRef.current?.focus()`.
2. `context.triggerRef` solo se puebla renderizando un `<DialogTrigger>`/`<SheetTrigger>`
   real como hijo del mismo `Dialog.Root`.
3. `SourcesDrawer` deliberadamente NO renderiza ningún `SheetTrigger` — el affordance
   "Fundamentado en N fuentes ›" vive en `MessageBubble`, y hay N mensajes por UN solo
   drawer compartido (Decisión 4), así que ningún trigger único le pertenece.
4. Consecuencia verificada por lectura de código, no asumida: sin
   `SheetTrigger`, `context.triggerRef.current` es `null` — `.focus()` sobre `null` es
   un no-op vía optional chaining, y como el paso 1 SIEMPRE hace
   `preventDefault()`, el fallback propio de `FocusScope`
   (`focus(previouslyFocusedElement ?? document.body)`) también queda bloqueado. Sin
   código propio, cerrar el drawer no devolvería el foco a ningún lado.

Solución: `SourcesDrawer` pasa sus propios `onOpenAutoFocus`/`onCloseAutoFocus` a
`SheetContent` (props públicas que Radix expone exactamente para este caso, no un hack
sobre internals) — captura `document.activeElement` en el mismo instante en que Radix
dispara su evento de mount-autofocus (antes de mover el foco al diálogo) y lo restaura
en el instante del evento de unmount-autofocus, vía `composeEventHandlers`
(`@radix-ui/primitive`): el handler del consumidor corre primero, y como llama
`preventDefault()`, el handler interno de Radix (el no-op sobre `triggerRef`) queda
correctamente suprimido. Verificado, no asumido: `test_source_drawer_closes_on_
escape_or_close_button_and_returns_focus` pasó a la primera corrida tras implementar
esto — ambos caminos de cierre (Escape y botón X).

### El invariante de un solo `role="status"` — se vuelve real, y era un defecto genuino

Confirmado, no hipotético: al cablear `AnswerFeedbackControls` dentro de `ChatPanel`
junto al `Spinner` de la fila "Procesando", nada impedía que la confirmación
`role="status"` de un mensaje YA votado (Decisión 7: nunca se autodescarta) y el
`Spinner` de una pregunta de seguimiento EN CURSO (gateado solo por
`queryPhase === "processing"`) coexistieran — viven en partes no relacionadas del
árbol y ninguna de las dos fases previas (3/4 y 4/pull-forward) pudo verlo, porque el
feedback nunca estuvo cableado en `ChatPanel` hasta este lote.

**Cómo se prueba.** `test_feedback_confirmation_and_processing_spinner_together_
never_exceed_one_role_status` (`ChatPanel.test.tsx`) es un test de INTEGRACIÓN, no
unitario: usa `mockHookWithManuallyResolvedPending` (mock nuevo — a diferencia de
`mockHookWithAsyncSubmit`, cuyo `isPending` es `false` fijo para siempre, este SÍ lo
vuelve `true` reactivamente al llamar `mutate()`, vía un `useState` real dentro de la
implementación del mock — un patrón válido: React no distingue qué función
textualmente contiene la llamada a `useState`, solo que corra en una posición estable
durante el render del componente que la posee, `ChatPanel`). Secuencia exacta:
1. Envía la primera pregunta, resuelve manualmente con `act(() => control.resolve(...))`
   — cero control de carrera por microtask, a diferencia de un mock que se
   autorresuelve.
2. Vota "útil" sobre el mensaje ya respondido → `getAllByRole("status")` = 1 (la
   confirmación).
3. Envía una segunda pregunta (sin resolver) → el `Spinner` se monta. Se afirma
   `getAllByRole("status")` = 1 TODAVÍA, y que el único `role="status"` que sobrevive
   tiene nombre accesible que matchea `/procesando/i` (es el Spinner, no la
   confirmación suprimida).

**El fix.** `AnswerFeedbackControls` gana `suppressConfirmation?: boolean` (prop
aditiva, default `false`, cero impacto en sus 10 tests preexistentes que no la pasan).
`ChatPanel` la pasa como `queryPhase === "processing"` para TODOS los mensajes del
historial — mientras se procesa una pregunta nueva, cualquier confirmación de feedback
persistida se oculta (los controles de pulgar/info siguen interactivos, con su
`aria-pressed` intacto — verificado en `AnswerFeedbackControls.test.tsx`). Es la MISMA
estrategia que la Decisión 3 de `design.md` ya usa para el propio Spinner (gatear por
fase, no por una condición ad-hoc) — no una solución nueva improvisada, una extensión
del mismo patrón a un segundo `role="status"` que el diseño no había anticipado
explícitamente.

### 4 tests preexistentes de `ChatPanel.test.tsx` requirieron actualización

Al cablear `actions` incondicionalmente (para que la Decisión 6 — el ⓘ consolida
confianza+consumo — funcione para TODO mensaje, no solo los votados), la fila
`ConfidenceBadge`/`UsageBadge` deja de ser visible por defecto para CUALQUIER mensaje,
no solo cuando se vota. Esto rompió 4 tests preexistentes que afirmaban el texto de
confianza directamente en el DOM sin abrir ningún tooltip:
`test_both_fields_present_badge_uses_retrieval_agreement`,
`test_only_retrieval_agreement_present_confidence_undefined_no_throw`,
`test_only_confidence_present_retrieval_agreement_undefined_falls_back_no_throw`,
`test_aggregate_refusal_renders_decline_with_neutral_badge_no_citations_no_toast`.

Confirmado por ejecución real (no asumido): los 4 fallaron con
`Unable to find an element with the text: /Alta|Media|Baja|Sin dato/` antes del
arreglo. Se agregó `openInfoTooltip()` (helper: `fireEvent.focus` sobre el botón
"Confianza y consumo" + `screen.findByRole("tooltip")`) y se envolvió la aserción de
confianza en cada uno. Ninguno cambió su INTENCIÓN (fallback `retrieval_agreement` ??
`confidence`, sin throw ante campos ausentes) — solo DÓNDE se lee el resultado.
`design.md` (Decisión 6) ya había anticipado esta consecuencia para
`analyst-flow.spec.ts` (tarea 8.6); este lote encontró que también alcanzaba a 4 tests
unitarios que `design.md`/`tasks.md` no habían nombrado.

### El mock que reveló un supuesto de test equivocado, no un bug de producción

Al escribir `test_clicking_a_messages_pill_opens_drawer_with_only_that_messages_sources`,
un primer intento reasignó `mockHookWithAsyncSubmit(...)` DOS VECES (una por pregunta)
entre dos envíos — y la segunda respuesta nunca aparecía. Diagnóstico verificado (no
asumido): `ChatPanel` solo vuelve a desestructurar `mutate` de `useQueryKnowledge(...)`
cuando SU PROPIO estado cambia; tipear en `ChatComposer` solo re-renderiza ESE hijo, no
`ChatPanel`. El segundo click de "Enviar" seguía cerrando sobre el `mutate` de la
PRIMERA llamada al mock (la primera respuesta), no la segunda. Esto refleja
correctamente cómo se comporta React (no es un defecto de `ChatPanel.tsx`) — el defecto
estaba en el mock, que asumía que reasignar la implementación bastaba. Se creó
`mockHookWithSequentialResponses([...])`: una función `mutate` ESTABLE que lee de un
índice mutable en el momento de la LLAMADA, no del momento del render — igual que el
`mutate` real de TanStack es estable pero cada llamada resuelve lo que el fetch real
devuelva. Documentado en el propio helper para que no se reabra como hallazgo.

### Hallazgo de código muerto — `SourceCitation.tsx`

**Cero consumidores de producción, confirmado por lectura de código.**
`MessageBubble.tsx` renderiza las citas inline vía su propio `CitationChip` interno
(líneas 41-55), no vía `SourceCitation.tsx`. Un `grep` de `SourceCitation` en todo
`apps/frontend` solo encuentra el propio archivo y su test
(`tests/unit/SourceCitation.test.tsx`) — ningún componente lo importa.

**Pero no se borra en este lote — hay una segunda causa E2E que depende de él.**
`analyst-flow.spec.ts:70-77` (código exacto):
```ts
await expect(
  page.getByRole("link", { name: /s3:\/\/mobeats-kb\/teoria-musical\.pdf/ })
).toBeVisible();
await expect(
  page.getByRole("link", { name: /#2/ })
).toBeVisible();
```
Este formato de link accesible (`"{sourceUrl} [#{chunkIndex}]"`, texto plano dentro de
un único `<a>`) es EXACTAMENTE lo que produce `SourceCitation.tsx:20-31`
(`{sourceUrl} [#{chunkIndex}]`) — y NO lo que produce ni `SourceGroupList` (badge +
título + contador, sin ese texto concatenado) ni `CitationChip` de `MessageBubble`
(un `<sup>` numérico corto, sin la URL). Verificado leyendo ambos archivos línea por
línea, no asumido por el nombre. Es la 2ª causa (documentada desde el lote #1, hoy
inalcanzable porque el 1er `expect` del mismo test ya muere en el combobox de
`chat/page.tsx:75`) del defecto E2E de este cambio.

**Consecuencia si se borrara ahora, sin que Fase 8 lo decida:** cambiaría el
significado de esa aserción E2E (dejaría de haber NINGÚN componente capaz de producir
ese formato de link) antes de que la fase que posee el diff final contra el baseline
(Fase 8, tarea 8.6/8.7) pueda decidir con el panorama completo si actualiza esa
aserción hacia el drawer/tooltip (como hace con las de confianza) o si preserva el
formato. Se deja el archivo intacto y se documenta la evidencia acá para que Fase 8
decida con información completa, no se re-descubra desde cero.

### Gap de diseño declarado — `SourceGroupList` sigue inline en `MessageBubble`

Ni `design.md` ni `tasks.md` asignan a esta fase la tarea de condicionar u ocultar la
lista inline `<SourceGroupList sources={sources} />` que `MessageBubble.tsx` ya
renderizaba debajo de la fila de acciones (líneas ~220 antes de este lote). Solo se
asignaron las dos props aditivas (`onOpenSources?`/`actions?`). El estado "Respondido"
de Figma (`1873:18676`) describe únicamente el affordance colapsado "Fundamentado en N
fuentes ›" — no una lista completa de cards visible siempre. Con `onOpenSources`
cableado, un mensaje respondido ahora muestra las mismas fuentes DOS veces: inline
(siempre) y dentro del drawer (al hacer click). No se corrige en este lote — está
fuera del alcance explícitamente asignado a Fase 7 — pero queda documentado en el
header de `MessageBubble.tsx` y aquí para que la revisión (Fase 9) o Fase 8 lo vean
antes de aprobar.

> **Actualización — RESUELTO al cierre de Fase 8.** Ver "Gap declarado — RESUELTO al
> cierre de Fase 8" más abajo. El header de `MessageBubble.tsx` ya no declara el gap:
> documenta el condicionamiento.

### TDD Cycle Evidence — lote #4

| Tarea | Test File | RED (motivo real) | GREEN | REFACTOR |
|---|---|---|---|---|
| 6.1/6.3 | `SourceGroupList.test.tsx` (2 tests nuevos) | `expected '...' to match /text-muted-foreground/` — clases de reposo/hover inexistentes | 15/15 tras extender el componente | Ajuste: `card.focus()` directo no disparaba el estado en jsdom sin `act`; se cambió a `user.tab()` |
| 6.2/6.4 | `SourcesDrawer.test.tsx` (archivo nuevo, 2 tests) | `Failed to resolve import "@/components/organisms/SourcesDrawer"` | 2/2 tras crear el organismo, incluido el retorno de foco a la primera corrida | Ninguno necesario |
| 7.1/7.3 | `MessageBubble.test.tsx` (4 tests nuevos) | 2/4 fallando: pill seguía siendo `<span>`, `custom-actions` no encontrado | 4/4 + los 10 preexistentes tras las props aditivas | Ninguno necesario |
| 7.1 (defecto encontrado) | `AnswerFeedbackControls.test.tsx` (2 tests nuevos) | `expected document not to contain element` — confirmación no suprimible | 2/2 + los 8 preexistentes tras `suppressConfirmation?` | Ninguno necesario |
| 7.1/7.2 | `ChatPanel.test.tsx` (5 tests nuevos + integración) | 5/5 fallando por las razones correctas (sin EmptyQueryState, burbuja `bg-nav`, sin drawer, placeholder viejo, `role="status"` doble no verificable aún) | 18/18 (13 preexistentes + 5 nuevos) + 2 skips preexistentes | Se corrigieron 4 tests preexistentes rotos por la fila de badges movida (ver sección dedicada); se creó `mockHookWithSequentialResponses` tras diagnosticar el mock equivocado del primer intento |

### Test Summary — lote #4

- **Total tests nuevos**: 2 (`SourceGroupList`) + 2 (`SourcesDrawer`, archivo nuevo) +
  4 (`MessageBubble`) + 2 (`AnswerFeedbackControls`) + 5 (`ChatPanel`) = **15 tests
  nuevos**.
- **Total tests modificados** (intención preservada, ubicación de la aserción
  corregida): 4 (`ChatPanel.test.tsx`, ver sección dedicada).
- **Total tests en verde**: suite completa **656 passed + 2 skipped, 0 failed**
  (baseline heredado del lote #3: 641 + 2 skips + 0 failed → +15 tests, +0 archivos
  rotos). Delta exacto = exactamente los 15 tests nuevos listados arriba — verificado
  contando, no estimado.
- **Capas usadas**: Componente (13: SourceGroupList×2, SourcesDrawer×2,
  MessageBubble×4, AnswerFeedbackControls×2, más 3 de los 5 de ChatPanel), Organismo/
  integración (2 de ChatPanel: la del drawer con 2 mensajes y la del invariante
  `role="status"`).
- **Funciones puras creadas**: 0 nuevas (este lote es puramente de cableado/
  presentación; `deriveQueryPhase` ya existía desde Fase 4).

### Work Unit Evidence — lote #4

| WU | Comando de test enfocado | Resultado exacto | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|
| WU-7a (Fase 6) | `npm run test -- SourceGroupList SourcesDrawer` | 3 archivos, 17/17 tests pass | Automatizado (no manual, contra lo que `tasks.md`/`design.md` anticipaban para el hover): `userEvent.hover`/`unhover`/`tab` ejercitan el estado JS-driven real; el retorno de foco del drawer se verificó con la secuencia real de Radix (Escape y botón X), no simulado | `components/molecules/SourceGroupList.tsx`, `components/organisms/SourcesDrawer.tsx`, `tests/unit/SourceGroupList.test.tsx`, `tests/unit/SourcesDrawer.test.tsx` |
| WU-7b (Fase 7) | `npm run test -- ChatPanel MessageBubble` | 2 archivos (+1 capturado por el mismo glob: `MessageBubble-citations.test.tsx`), 39/39 pass + 2 skips preexistentes | Integración real dentro de `ChatPanel.test.tsx`: round-trip completo de envío→respuesta→voto→segundo envío, con un mock que refleja el comportamiento reactivo real de `isPending` (no un mock estático) | `components/organisms/ChatPanel.tsx`, `components/molecules/MessageBubble.tsx`, `components/molecules/AnswerFeedbackControls.tsx` (prop aditiva), `components/organisms/ChatTwoPaneLayout.tsx` (edición mínima, ver nota abajo), `tests/unit/ChatPanel.test.tsx`, `tests/unit/MessageBubble.test.tsx`, `tests/unit/AnswerFeedbackControls.test.tsx` |

Verificación colateral adicional (no exigida por los comandos enfocados, corrida para
descartar efectos cruzados sobre primitivas/guards ya consumidos):
`npm run test -- ChatPanel MessageBubble AnswerFeedbackControls SourceGroupList
SourcesDrawer ChatComposer FollowUpChips EmptyQueryState ChatPageLayout
FeedbackConfirmation IconTooltipButton tooltip queryPhase text-field tokens
token-contrast token-ledger no-light-mode-tokens no-hardcoded-colors
native-control-themed-background` → **22 archivos, 161 passed + 2 skipped, 0 failed**.

### La edición de `ChatTwoPaneLayout.tsx` — por qué fue necesaria, y por qué es segura

`design.md` (Decisión 3) exige retirar `onContextChange` de `ChatPanelProps` en esta
fase. `ChatTwoPaneLayout.tsx` (que Fase 8 borra por completo, antes de cualquier
commit) todavía le pasaba esa prop a `<ChatPanel>` — retirarla de `ChatPanelProps` sin
tocar `ChatTwoPaneLayout.tsx` habría roto `npm run typecheck` (prop excedente/
desconocida en JSX). Se hizo la edición MÍNIMA posible: se dejó de desestructurar
`onContextChange` en la firma de la función (ya no se pasa a `<ChatPanel>`), pero se
CONSERVÓ la prop en `ChatTwoPaneLayoutProps` (para que `chat/page.tsx`, que sigue
pasándola, siga tipando limpio) — queda sin uso dentro del archivo, pero como
`ChatTwoPaneLayout.tsx` se borra íntegro en Fase 8 antes de que nada se commitee, ese
estado "prop sin uso" nunca llega a un commit ni a revisión de código real. Verificado:
`tests/unit/ChatPageLayout.test.tsx` (el único test que renderiza `ChatTwoPaneLayout`)
no afirma nada sobre el forwarding de `onContextChange` — sigue en verde sin cambios.

### Gates de este lote (#4)

- `npm run test -- ChatPanel MessageBubble` (**enfocado**, tarea 7.4): **39/39 pass +
  2 skips preexistentes, 0 failed**.
- `npm run test -- SourceGroupList SourcesDrawer` (**enfocado**, tarea 6.5): **17/17
  pass, 0 failed**.
- Verificación colateral (no exigida, ver arriba): **22 archivos, 161 passed + 2
  skipped, 0 failed**.
- Suite completa (`npm run test` sin filtro, corrida una vez por diligencia adicional
  de este lote, no exigida como gate de esta fase — Fase 8/8.8 la exige formalmente al
  cierre del cambio): **74 archivos, 656 passed + 2 skipped, 0 failed**. Delta exacto
  contra el baseline heredado del lote #3 (641 passed + 2 skipped, 0 failed): **+15
  tests, +0 fallos** — coincide exactamente con la cuenta de tests nuevos de este lote.
- `npm run typecheck`: limpio, **0 errores**.
- `npm run lint`: **0 errores**, 1 warning preexistente idéntico al baseline
  (`chat/page.tsx:50`, `react-hooks/exhaustive-deps`) — no tocado por este lote.
- `npm run build`/`npm run test:e2e`: no se corrieron en este lote (mismo criterio que
  los lotes #2/#3 — quedan para Fase 8). `npm run dev` no se ejecutó en ningún
  momento.

### Archivos modificados/creados — lote #4

| Archivo | Acción | Qué se hizo |
|---|---|---|
| `apps/frontend/components/molecules/SourceGroupList.tsx` | Modificado | Badge circular, icono `ExternalLink`, clamp 2 líneas, par reposo/hover JS-driven, `showHeading?` |
| `apps/frontend/tests/unit/SourceGroupList.test.tsx` | Modificado | 2 tests nuevos (reposo/hover) |
| `apps/frontend/components/organisms/SourcesDrawer.tsx` | Creado | Drawer puro/controlado sobre `sheet.tsx`, retorno de foco propio |
| `apps/frontend/tests/unit/SourcesDrawer.test.tsx` | Creado | 2 tests |
| `apps/frontend/components/molecules/MessageBubble.tsx` | Modificado | `onOpenSources?`, `actions?` (aditivas) |
| `apps/frontend/tests/unit/MessageBubble.test.tsx` | Modificado | 4 tests nuevos |
| `apps/frontend/components/molecules/AnswerFeedbackControls.tsx` | Modificado | `suppressConfirmation?` (aditiva, defecto real encontrado) |
| `apps/frontend/tests/unit/AnswerFeedbackControls.test.tsx` | Modificado | 2 tests nuevos |
| `apps/frontend/components/organisms/ChatPanel.tsx` | Modificado | Cableado completo: EmptyQueryState, drawer único, feedback, `UserQuestionBubble`, copy de follow-up capturado, retiro de `onContextChange` |
| `apps/frontend/tests/unit/ChatPanel.test.tsx` | Modificado | 5 tests nuevos + 2 mocks nuevos (`mockHookWithManuallyResolvedPending`, `mockHookWithSequentialResponses`) + 4 tests preexistentes corregidos |
| `apps/frontend/components/organisms/ChatTwoPaneLayout.tsx` | Modificado (edición mínima) | Deja de forwardear `onContextChange` a `ChatPanel`; prop conservada sin usar en la interfaz (ver nota dedicada) |
| `openspec/changes/figma-support-agent-migration/tasks.md` | Modificado | Fase 6 (6.1-6.5) y Fase 7 (7.1-7.4) marcadas `[x]`, con notas de reuso/supuestos/hallazgos |
| `openspec/changes/figma-support-agent-migration/apply-progress.md` | Modificado | Este lote (#4) agregado |

### Desviaciones de `design.md`/`tasks.md` — lote #4

1. **`suppressConfirmation?` en `AnswerFeedbackControls`** — no aparece en el snippet
   de interfaces de `design.md` ni en `tasks.md`. Necesaria porque cablear feedback +
   Spinner en la misma fase expuso un defecto real de composición (ver sección
   dedicada arriba) que ninguna fase anterior podía ver. Documentada en el propio
   componente.
2. **4 tests preexistentes de `ChatPanel.test.tsx` actualizados** (no listados en
   `tasks.md` como afectados) — consecuencia directa, verificada por ejecución, de
   que la fila de confianza/consumo se mueve dentro del ⓘ para TODO mensaje una vez
   `actions` se cablea incondicionalmente. Misma intención preservada.
3. **Edición mínima de `ChatTwoPaneLayout.tsx`** — forzada por la Decisión 3 de
   `design.md` (retirar `onContextChange` de `ChatPanel`) combinada con el hecho de
   que ese archivo, aunque destinado a Fase 8, sigue vivo y tipando hasta entonces.
   Ver sección dedicada arriba.
4. **`mockHookWithSequentialResponses` (test-only)** — necesario tras diagnosticar
   que un mock ingenuo con dos llamadas a `mockImplementation` no refleja
   correctamente el timing de render de React. No es una desviación de producción.

Ninguna otra desviación. El resto de las decisiones de `design.md` (Decisiones 3, 4, 6,
7) se implementaron tal como están redactadas, con los dos supuestos (A y B) llevados
sin resolver como el propio `design.md` ya anticipaba.

### Tareas restantes (Fase 9, tras el lote #5)

- [ ] Fase 9 (WU-9) — `review-start` (árbol sucio) → commits.

### Rama y estado de git (acumulado, lotes #1 + #2 + #3 + #4)

Rama `feat/figma-support-agent-migration`, creada desde `dev` (`e973a9e`). **Ningún
commit nuevo** — todo el trabajo de los cuatro lotes queda en el árbol de trabajo
(working tree), sin stage ni commit, tal como exige la regla crítica. Este lote (#4)
agrega 2 archivos creados (`SourcesDrawer.tsx`, `SourcesDrawer.test.tsx`) y modifica 9
más (ver tabla arriba); ninguno se superpone con las listas de los lotes anteriores
salvo `tasks.md`/`apply-progress.md` (acumulativos por diseño) y `ChatPanel.tsx`/
`ChatPanel.test.tsx` (que el lote #3 ya había tocado por el pull-forward 4.7 — este
lote continúa sobre esos mismos archivos, no los reintroduce).

### Estado (antes del lote #5)

8/9 fases completas (Fase 0 a Fase 7). Listo para el siguiente lote de apply (Fase 8 —
retiro de paneles, bajas D1, E2E final) sobre la misma rama, sin commitear.

---

## LOTE #5 (Fase 8/WU-8) — última fase de implementación

Rama `feat/figma-support-agent-migration`, HEAD sigue en `e973a9e` (0 commits nuevos, 4
lotes previos + este). Strict TDD: RED en `tests/unit/ChatPage.test.tsx` (3 tests)
confirmado contra el código previo (import todavía presente, 8 rutas todavía en disco,
`DocumentsSidebar` renderizando sin `useSources` mockeado → excepción de `QueryClient`
ausente), después GREEN.

### 8.1-8.4 — retiro del layout de dos paneles

`app/(app)/chat/page.tsx` reescrito a una sola columna: `ChatPanel` directo, sin
`ChatTwoPaneLayout`; retirados `contextSourceUrls`/`setContextSourceUrls`/
`onContextChange` (el `useState` que alimentaba el resaltado "EN CONTEXTO DE LA
RESPUESTA" de la sidebar borrada). Borrados los 8 archivos de D1 (`ChatTwoPaneLayout.tsx`,
`DocumentsSidebar.tsx`, `DocSearchInput.tsx`, `SourceFilterChips.tsx` + sus 4 tests
homónimos, incluido `ChatPageLayout.test.tsx`, superado por `ChatPage.test.tsx`).
`LEGACY_INPUT_FILES` (`tests/unit/components/text-field.test.tsx`) recortada a 3
(`ChatPanel`, `CreateSourceForm`, `SourceConfigFields`); test renombrado a
`test_text_field_primitive_not_imported_by_remaining_legacy_inputs` (nombre exacto de
`spec.md`). Comentario de `AppSidebar.tsx:6` corregido (ya no referencia
`DocumentsSidebar` como si existiera sin contexto de que fue borrado); mismo arreglo de
higiene aplicado a un comentario stale equivalente en `components/ui/text-field.tsx:8-11`.

### Decisión SourceCitation.tsx — borrado, no una de las 8 rutas de D1

Decisión propia de esta fase (no listada en las 8 rutas de D1, es el hallazgo de código
muerto que Fase 7 dejó documentado para que Fase 8 decidiera con el panorama completo).

Cero consumidores de producción, confirmado por lectura de código Y por control
histórico: `git show e973a9e:apps/frontend/components/molecules/MessageBubble.tsx` (el
HEAD ANTES de que este cambio tocara nada) ya muestra `MessageBubble` usando su propio
`CitationChip` interno, no `SourceCitation` — es decir, `SourceCitation.tsx` YA era
código muerto en el baseline, antes de que este cambio empezara. Este cambio no lo creó,
solo lo heredó y ahora lo decide.

`analyst-flow.spec.ts:70-77` esperaba un link con nombre accesible
`"{sourceUrl} [#{chunkIndex}]"` — formato que SOLO `SourceCitation.tsx:28` producía.
Esa aserción no solo estaba bloqueada por la 1ª causa (combobox): tenía una 2ª causa
propia e independiente, e inalcanzable incluso si el combobox se arreglara, porque el
componente que ella esperaba nunca estaba montado en la app real. Mantener código muerto
para poder seguir "satisfaciendo" un test que de todos modos no puede pasar es peor que
borrar el código y corregir el test para que hable de la app real — así que se borró
`SourceCitation.tsx` + `tests/unit/SourceCitation.test.tsx`, y se reescribió la aserción
E2E para verificar lo que la app efectivamente renderiza hoy: clic en el pill
"Fundamentado en N fuentes" abre el drawer (`role="dialog"`); dentro, la card de
`SourceGroupList` muestra el título del documento (`teoria-musical.pdf`, derivado de
`source_url` vía `deriveSourceTitle`) y el conteo de fragmentos ("1 fragmento"). Mismo
propósito original (verificar que el detalle de la cita es visible), reubicado a donde
el dato realmente vive. Nota honesta: `chunk_index` ya no se muestra como número literal
en ningún lugar de la UI actual (el badge numerado es la posición de deduplicación del
grupo de fuentes, no el `chunk_index` original) — el conteo de fragmentos es el proxy
más cercano hoy disponible, y el propio test lo documenta así en vez de fingir una
equivalencia exacta que no existe.

Se agregó también la apertura del tooltip ⓘ (`focus()` sobre el botón "Confianza y
consumo") antes de afirmar `confidence-badge`, en los 2 tests de `analyst-flow.spec.ts`
que lo necesitaban (Decisión 6 de `design.md` — el badge ya no es visible por defecto).

### Hallazgo — `viewer-flow.spec.ts:84` tenía el MISMO defecto, no nombrado por la tarea 8.6

`design.md`/`tasks.md` (tarea 8.6) solo nombran `analyst-flow.spec.ts`. Pero
`viewer_puede_preguntar_y_ver_respuesta` (`viewer-flow.spec.ts:84`) también afirmaba
`getByTestId("confidence-badge")` visible por defecto — el mismo dato que la Decisión 6
movió detrás del tooltip ⓘ. Corregido con la misma técnica (foco en el botón ⓘ antes de
la aserción), para no dejar la misma trampa documentada en un archivo que la lista de
tareas simplemente no nombró. Se agregó además la aserción de `data-variant="low"`
(confidence 0.0), ya que estaba a mano y hace la cobertura más honesta sobre lo que el
comentario del test decía verificar.

### Recuento del ledger de CSS muerto — con el guard FIJO, tras las bajas

Primera vez que el criterio de no-código-muerto se dispara por una BAJA, no por un alta.
`--danger` pierde los 3 consumidores de `DocumentsSidebar.tsx` (líneas 65/238/241);
`--nav`/`--nav-foreground` ya habían perdido el suyo de `ChatPanel.tsx` en el lote #4
(burbuja movida a `--accent`). Recontado por `grep` real ANTES de borrar (no solo
confiando en la prosa de `design.md`): `--danger` tiene 9 consumidores más fuera de
`DocumentsSidebar.tsx` (`ConfidenceBadge.tsx:85`, `CreateSourceForm.tsx:706,710`,
`DeleteConfirmDialog.tsx:146,165`, `SourceList.tsx:61,247,278`,
`DuplicateNameDialog.tsx:161`, `SourcesPanel.tsx:145`, `SourceConfigFields.tsx:217`);
`--nav`/`--nav-foreground` conservan `AppNav.tsx:110` (`text-nav-foreground/70`, visible
para el guard solo gracias al fix del punto ciego de Fase 0) y `UserMenuClient.tsx:137`
(`focus-visible:ring-offset-nav`). Confirmado DESPUÉS de borrar, con la suite real:
`npm run test -- token-ledger no-light-mode-tokens native-control-themed-background` →
9/9 verde, incluido `test_no_dead_css_all_tokens_have_live_consumer_or_ledger_entry`.
**Cero entradas nuevas de ledger** — ningún token cae a cero consumidores por estas
bajas; coincide con lo que `design.md`/`spec.md` ya habían anticipado, ahora verificado
contra el código real post-baja, no solo contra la prosa.

### Delta E2E final — diff contra el baseline corregido de la Fase 0

`npm run test:e2e`: 16 tests, 12 passed, 4 failed.

| Test | Archivo:línea | Causa | ¿Regresión? |
|---|---|---|---|
| `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence` | `analyst-flow.spec.ts:27` (assert en :48) | `getByRole('combobox')` timeout — `projectIds.length > 1` en `chat/page.tsx`, preexistente | No |
| `confidence_badge_verde_para_confidence_alto` | `analyst-flow.spec.ts:96` (assert en :105) | misma causa | No |
| `post_query_envia_authorization_bearer` | `analyst-flow.spec.ts:147` (assert en :172) | misma causa | No |
| `viewer_puede_preguntar_y_ver_respuesta` | `viewer-flow.spec.ts:47` (assert en :61) | misma causa | No |
| `analyst_ve_control_alta_source` | `analyst-flow.spec.ts:132` | pasa — usa el combobox de `/sources`, no el de `/chat` | N/A |

Confirmado por re-ejecución aislada de los 2 tests de `analyst-flow.spec.ts` que el lote
#1 no había mostrado en detalle (el resto del log se truncó en la corrida completa): los
4 fallos mueren en la MISMA línea/causa que el baseline, ANTES de llegar a cualquiera de
las aserciones nuevas de este lote (drawer, tooltip ⓘ). Mismo conjunto exacto de tests,
mismos 2 archivos, mismo conteo (12 passed/4 failed) que el baseline de la Fase 0. Cero
fallos nuevos, cero fallos resueltos por este lote (la 2ª causa de `SourceCitation` se
resolvió corrigiendo la aserción, no arreglando el combobox — ese defecto preexistente
sigue fuera de alcance).

Nota operativa: el primer intento de `npm run test:e2e` (con `tail -150` recortando la
salida) dejó un proceso `next start` huérfano escuchando en :3000 (el `webServer` de
Playwright con `reuseExistingServer: false`); la reejecución aislada de 2 tests falló
primero por el puerto ocupado (`http://localhost:3000 is already used`) — se identificó
el PID por `netstat` y se terminó antes de reintentar. No es un hallazgo de producto, es
higiene del entorno de ejecución de este lote.

### Gates finales — autoritativos, en orden, sobre el árbol completo (5 lotes)

1. `npm run typecheck` → limpio, 0 errores.
2. `npm run lint` → 0 errores, 1 warning preexistente idéntico al baseline
   (`chat/page.tsx`, regla `react-hooks/exhaustive-deps`, variable `projectIds` — mismo
   defecto ya documentado en lotes anteriores, no tocado).
3. `npm run test` (suite completa, sin filtro) → **626 passed + 2 skipped, 0 failed**,
   70 archivos. Delta exacto vs. el número de referencia del lote #4 (656 passed + 2
   skipped, 70 vs. 74 archivos): −4 archivos (5 tests borrados —
   `DocumentsSidebar.test.tsx`, `DocSearchInput.test.tsx`, `SourceFilterChips.test.tsx`,
   `ChatPageLayout.test.tsx`, `SourceCitation.test.tsx` — + 1 creado —
   `ChatPage.test.tsx`, 3 tests), consistente con las bajas de esta fase.
4. `npm run build` → éxito, compiló, typecheck/lint internos del build limpios (mismo 1
   warning), 11/11 páginas estáticas generadas, `/chat` 70.7 kB / 211 kB First Load JS.
5. `npm run test:e2e` → ver tabla de delta arriba. 12 passed/4 failed, mismo conjunto
   exacto que el baseline.

`npm run dev` NO se ejecutó en ningún momento de este lote.

### Archivos modificados/creados/borrados — lote #5

**Creados**: `tests/unit/ChatPage.test.tsx`.
**Modificados**: `app/(app)/chat/page.tsx`, `tests/unit/components/text-field.test.tsx`,
`components/organisms/AppSidebar.tsx`, `components/ui/text-field.tsx`,
`tests/e2e/analyst-flow.spec.ts`, `tests/e2e/viewer-flow.spec.ts`, `tasks.md`,
`apply-progress.md` (este lote).
**Borrados**: `components/organisms/ChatTwoPaneLayout.tsx`,
`components/organisms/DocumentsSidebar.tsx`, `components/molecules/DocSearchInput.tsx`,
`components/molecules/SourceFilterChips.tsx`, `components/molecules/SourceCitation.tsx`,
`tests/unit/DocumentsSidebar.test.tsx`, `tests/unit/DocSearchInput.test.tsx`,
`tests/unit/SourceFilterChips.test.tsx`, `tests/unit/ChatPageLayout.test.tsx`,
`tests/unit/SourceCitation.test.tsx` (10 archivos borrados en total: los 8 de D1 + 2 de
la decisión propia de `SourceCitation`).

### Gap declarado — RESUELTO al cierre de Fase 8 (fuera de la lista de tareas)

El gap que Fase 7 declaró y Fase 8 dejó abierto (`SourceGroupList` renderizando inline
en `MessageBubble` ADEMÁS del drawer, mostrando las mismas fuentes dos veces) se cerró
al verificar el reporte de Fase 8, antes de abrir Fase 9.

**Por qué se corrigió acá y no se dejó para la revisión:** el propio spec lo exige. El
escenario `la aserción hoy inalcanzable de analyst-flow no queda como trampa` dice
textualmente **"WHEN este lote reubica los datos de fuentes/confianza dentro del drawer
y del tooltip ⓘ"** — *reubica*, no duplica. Dejar la lista inline contradice la premisa
WHEN del spec, no solo el frame de Figma. Un defecto ya conocido no justifica gastar un
ciclo de corrección de la revisión.

**El arreglo:** `{!onOpenSources && <SourceGroupList sources={sources} />}`. Cablear
`onOpenSources` es exactamente la señal de que existe un drawer donde viven esas cards,
así que es lo que suprime la lista inline. Sin la prop las cards siguen renderizando
inline, con lo cual **"sin props = DOM de hoy" (Decisión 3) queda intacto** — los tests
de las líneas 43-44 y 98 de `MessageBubble.test.tsx`, que afirman `source-group` sin
pasar la prop, siguen verdes sin tocarlos.

**TDD:** `test_inline_source_cards_are_suppressed_when_onOpenSources_is_wired`
(`tests/unit/MessageBubble.test.tsx`). RED por el motivo real antes del fix —
`AssertionError: expected [ <a>, <a> ] to have a length of +0 but got 2`, o sea las dos
cards efectivamente presentes, no un error de render. GREEN después: 13/13 en el archivo.
La corrida RED previa al fix ES la evidencia de mutación: el test es el único que cambia
de estado al condicionar la lista.

**Gates después del fix:** typecheck limpio · lint 0 errores / 1 warning preexistente
(`chat/page.tsx:51`, `react-hooks/exhaustive-deps`) · suite 627 passed + 2 skipped /
0 failed en 70 archivos (626 → 627 por el test nuevo).

### Rama y estado de git (acumulado, 5 lotes)

Rama `feat/figma-support-agent-migration`, HEAD sigue en `e973a9e`. **Ningún commit
nuevo** en ningún lote. `git status --porcelain` al cierre de este lote: mismo conjunto
de archivos modificados de los lotes 1-4 (sin duplicados), menos los 10 archivos que
este lote borra (que pasan de `M`/sin listar a no existir — o, para los que este lote
creó por primera vez y no fueron tocados en lotes previos, simplemente no aparecen), más
los archivos nuevos/modificados de este lote listados arriba. Ningún archivo del `git
status` inicial de este lote (36 dirty files heredados) quedó sin explicar.

### Estado: 9/9 fases de implementación completas (Fase 0 a Fase 8). Fase 9 (WU-9 —
`review-start` sobre el árbol sucio acumulado, después commits) es el único trabajo
pendiente, y no es de este agente (fase de lifecycle/revisión, no de apply).
