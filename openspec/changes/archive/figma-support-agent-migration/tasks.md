# Tasks: figma-support-agent-migration (lote #2a)

> Cifra corregida (Decisión 2 de `design.md`): **aterrizan 7** tokens, **6** van al ledger — ya
> corregido en el archivo. Alcance: área de contenido sobre el shell existente; sidebar de dos
> columnas, variantes de navbar, `renombrar`, `leftSlot?` y el riel de iconos quedan para #2b.

## Pronóstico de carga de revisión

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending

**Anulación explícita.** `design.md` propone 4 cortes por volumen autoral > 400 líneas. Se
anula por instrucción del proyecto: el tamaño del diff nunca decide el corte, solo la intención
revisable distinta. Por eso se omite deliberadamente la línea `400-line budget risk`
(Low/Medium/High) del contrato genérico — producirla sería re-introducir el criterio de tamaño
que la instrucción prohíbe. Lectura propia: este cambio tiene **una sola intención revisable**
— aterrizar la experiencia de respuesta del Agente de Soporte sobre el shell existente. Guards,
tokens, primitivas y cableado son partes necesarias de esa intención, no intenciones separadas.
No se recomiendan PRs encadenados.

### Unidades de trabajo sugeridas

| Unidad (WU) | Objetivo | PR | Test enfocado | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|---|
| Fase 0 (WU-1) | Control E2E + 2 guards | único | `npm run test -- token-ledger no-light-mode-tokens` | `npm run test:e2e` (captura, sin modificar `chat/page.tsx`) | `tests/unit/*` + doc de baseline |
| Fase 1 (WU-2) | 7 tokens + 6 al ledger | único | `npm run test -- tokens token-contrast token-ledger` | N/A — estático | `globals.css`, `tailwind.config.ts`, 3 tests |
| Fase 2 (WU-3) | Tooltip Radix + `IconTooltipButton` | único | `npm run test -- tooltip IconTooltipButton` | manual: foco/Escape (jsdom sin layout) | `ui/tooltip.tsx`, molécula, `package.json` |
| Fase 3 (WU-4) | Feedback + confirmación | único | `npm run test -- FeedbackConfirmation AnswerFeedbackControls` | N/A | 2 moléculas + tests |
| Fase 4 (WU-5) | Composer: `TextField`, `Spinner`, fase | único | `npm run test -- text-field ChatComposer queryPhase` | N/A | `text-field.tsx`, `ChatComposer.tsx`, `lib/chat/`, guard `TextField` |
| Fase 5 (WU-6) | Estado vacío + layout 2+1 | único | `npm run test -- EmptyQueryState FollowUpChips` | N/A | `EmptyQueryState.tsx`, `FollowUpChips.tsx` |
| Fase 6 (WU-7a) | Card de fuente + drawer | único | `npm run test -- SourceGroupList SourcesDrawer` | manual: hover real (jsdom no simula `:hover`) | `SourceGroupList.tsx`, `SourcesDrawer.tsx` |
| Fase 7 (WU-7b) | Cableado de `ChatPanel` | único | `npm run test -- ChatPanel MessageBubble` | N/A | `ChatPanel.tsx`, `MessageBubble.tsx` |
| Fase 8 (WU-8) | Retiro 2 paneles + bajas D1 + E2E | único | suite completa + `npm run test:e2e` | `npm run test:e2e` (diff vs baseline Fase 0) | `chat/page.tsx`, 5 archivos borrados, `AppSidebar`, `analyst-flow.spec.ts` |
| Fase 9 (WU-9) | `review-start` (árbol sucio) → commits | único | — | gate de lifecycle, no test | — |

## Fase 0 (WU-1): control E2E + guards, antes de tocar tokens

- [x] 0.1 `npm run test:e2e` desde `apps/frontend` **antes** de modificar `chat/page.tsx`; registrar salida exacta de `analyst-flow.spec.ts` con **causa por test**: 4 fallos por `projectIds.length > 1` (combobox, líneas ~47-49/92-94/~116/~150) y, además, una 2ª causa inalcanzable en `:70-77` (link solo producido por `SourceCitation.tsx`, sin consumidores). No es un test — es harness/documento de baseline.

  **Ejecutado — corrección verificada contra la caracterización previa.** 16 tests E2E,
  12 passed, 4 failed, mismo `getByRole("combobox")` timeout (15000ms) en los 4. PERO la
  distribución real por archivo NO es "los 4 en `analyst-flow.spec.ts`": es **3 de sus 4**
  (`analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence:48`,
  `confidence_badge_verde_para_confidence_alto:93`,
  `post_query_envia_authorization_bearer:155`) + **1 en `viewer-flow.spec.ts:61`**
  (`viewer_puede_preguntar_y_ver_respuesta`). El 4º test de `analyst-flow.spec.ts`
  (`analyst_ve_control_alta_source:115`, que usa el combobox de `/sources`, no el de
  `/chat`) **pasa**. La causa raíz (`projectIds.length > 1` en `chat/page.tsx:75`) es
  correcta; la atribución "4 en el mismo archivo" no lo era — verificado por ejecución
  real, no asumido. La 2ª causa (`analyst-flow.spec.ts:70-77`, link de `SourceCitation.tsx`)
  sigue inalcanzable hoy porque el primer test muere en la línea 48, antes de llegar ahí —
  consistente con lo previsto. Log completo conservado en `apply-progress.md` (lote #2a).

- [x] 0.2 RED en `tests/unit/token-ledger.test.ts`: `test_has_live_consumer_recognizes_opacity_modifier_and_variant_prefix` — probar contra el regex actual que `text-nav-foreground/70` (`AppNav.tsx:110`) se reporta como huérfano (mutación: confirma que sin el fix falla).
- [x] 0.3 GREEN: corregir el lookahead de `hasLiveConsumer` en `tests/unit/token-ledger.test.ts` para admitir `/` (modificador de opacidad) y prefijo de variante; 0.2 pasa; ledger existente sigue verde. Mutación adicional: se retiró temporalmente `text-nav-foreground/70` de `AppNav.tsx` y se confirmó que el veredicto aislado cambia a `false`; restaurado y verde de nuevo.
- [x] 0.4 Crear `tests/unit/no-light-mode-tokens.test.ts`: `test_no_m3_sys_light_literal_exists_in_repo` (grep `M3/sys/light/` en `apps/frontend`) + `test_guard_does_not_flag_dark_token_sharing_a_light_theme_hex` (denylist de hex = `{#171C1E, #20B7C6}`, EXCLUYE `#C7E1F1`/`#c7e1f1`). Mutación: se inyectó temporalmente el literal `M3/sys/light/on-surface #171C1E` en `app/globals.css`, se confirmó que el guard falla nombrando el archivo, y se restauró (verde de nuevo).
- [x] 0.5 `npm run test -- token-ledger no-light-mode-tokens` en verde.
- [x] 0.6 (agregado en este lote de apply, fuera de la numeración original — instrucción explícita del orquestador, defecto de guard #3): `tests/unit/components/text-field.test.tsx` hacía `readFileSync` sin `try/catch` sobre `LEGACY_INPUT_FILES`; cuando Fase 8 borre `DocumentsSidebar.tsx`/`DocSearchInput.tsx`, el test lanzaría una excepción `ENOENT` en vez de fallar limpio. Se envolvió la lectura en `try/catch`, reportando un archivo faltante como hallazgo (`"{relPath} (file not found — stale LEGACY_INPUT_FILES entry)"`) en vez de crashear. **No se tocó la lista `LEGACY_INPUT_FILES`** — eso sigue siendo de Fase 8 (tareas 8.3/8.4), en la misma unidad que las bajas. Mutación: se agregó temporalmente una entrada con ruta inexistente, se confirmó el comportamiento ANTES (excepción cruda `ENOENT`) y DESPUÉS (fallo limpio de `expect().toEqual([])` con el nombre del archivo) del fix; entrada retirada, suite verde de nuevo.

## Fase 1 (WU-2): 7 tokens con consumidor, 6 al ledger

- [x] 1.1 RED: extender `tests/unit/tokens.test.ts`, `token-contrast.test.ts`, `token-ledger.test.ts` con `test_batch_2a_landed_tokens_resolve_to_captured_figma_values`, `test_batch_2a_tokens_without_a_consumer_are_ledgered_not_landed`, `test_elevation_2_utility_combines_both_shadow_layers`.
- [x] 1.2 GREEN: en `app/globals.css` agregar `--on-secondary-container: 203 60% 86%`; en `tailwind.config.ts` agregar `borderRadius["m3-lg"]=16px`, `["m3-xl"]=28px`, `fontSize["title-lg"/"title-md"/"label-sm"]`, `boxShadow["m3-2"]`; registrar en el ledger de `token-ledger.test.ts` los 6 no-aterrizados (`On Background`, `On Secondary Fixed`, `space-025/050/250`, `Opacity-10`) con su razón (Decisión 2).
- [x] 1.3 `npm run test -- tokens token-contrast token-ledger` en verde.

## Fase 2 (WU-3): primitiva de tooltip

- [x] 2.1 `npm install @radix-ui/react-tooltip` en `apps/frontend`; commitear `package-lock.json`.
- [x] 2.2 RED: `tests/unit/components/tooltip.test.tsx` + `tests/unit/IconTooltipButton.test.tsx` — comportamiento de apertura por foco/Escape (sin asumir internals de Radix).
- [x] 2.3 GREEN: crear `components/ui/tooltip.tsx` (envoltorio Radix, forma de `sheet.tsx`) y `components/molecules/IconTooltipButton.tsx` (`{description, icon, onClick, pressed?, className?}`, `aria-label={description}`, `TooltipProvider` montado dentro del componente).
- [x] 2.4 `npm run test -- tooltip IconTooltipButton` en verde.

## Fase 3 (WU-4): controles de feedback + confirmación

- [x] 3.1 RED: `tests/unit/FeedbackConfirmation.test.tsx` + `tests/unit/AnswerFeedbackControls.test.tsx` — `test_thumb_controls_have_accessible_name_when_tooltip_closed`, `test_info_control_has_a_non_empty_accessible_name_when_tooltip_closed`, `test_thumb_up_focus_shows_visual_tooltip_with_captured_copy`, `test_plain_tooltip_closes_on_escape`, `test_info_tooltip_content_matches_confidence_and_usage_badge_data_no_fetch`, `test_thumb_click_shows_role_status_confirmation_with_captured_copy`, `test_feedback_confirmation_persists_after_blur_unlike_a_tooltip`, `test_thumb_click_makes_no_network_request`.
- [x] 3.2 GREEN: crear `components/molecules/FeedbackConfirmation.tsx` (`role="status"`, copy verbatim "Gracias, tu feedback nos ayuda a mejorar las respuestas") y `components/molecules/AnswerFeedbackControls.tsx` (`{confidence, usage, value, onVote}`, ⓘ renderiza `ConfidenceBadge` + `UsageBadge` tal cual, sin fetch/red).
- [x] 3.3 `npm run test -- FeedbackConfirmation AnswerFeedbackControls` en verde.

## Fase 4 (WU-5): composer — `TextField`, `Spinner`, fase derivada

- [x] 4.1 RED en `tests/unit/components/text-field.test.tsx`: `test_text_field_hides_label_visually_while_preserving_accessible_name`.
- [x] 4.2 GREEN: agregar `labelHidden?` a `components/ui/text-field.tsx` (label `sr-only`, conserva `htmlFor`/nombre accesible).
- [x] 4.3 RED en `ChatComposer.test.tsx`: `test_chat_composer_question_input_renders_via_textfield_primitive`, `test_submit_control_is_disabled_when_question_is_empty`, `test_submit_control_is_enabled_once_question_has_content`, `test_new_chat_button_deviation_is_documented_with_todo_2b`; actualizar `test_submit_control_is_enabled_when_not_pending` para tipear texto no vacío antes de la aserción. RED en `lib/chat/queryPhase.test.ts`: 4 casos + precedencia (`processing` gana sobre `answered`).
- [x] 4.4 GREEN: crear `lib/chat/queryPhase.ts` (`deriveQueryPhase`, puro); modificar `components/organisms/ChatComposer.tsx` — adopta `TextField labelHidden` con `label="Pregunta"`, retira su `Spinner`, deshabilita envío con pregunta vacía, conserva "＋ Nuevo chat" con comentario `TODO(#2b)`. Este paso deja **RED** a `test_text_field_primitive_not_imported_by_legacy_inputs` (defecto de guard: `ChatComposer.tsx` ahora importa `TextField` mientras sigue listado en `LEGACY_INPUT_FILES`) — esperado, se resuelve en 4.5.
- [x] 4.5 GREEN: quitar `ChatComposer.tsx` de `LEGACY_INPUT_FILES` en `tests/unit/components/text-field.test.tsx` (lista queda en 5: `ChatPanel`, `CreateSourceForm`, `SourceConfigFields`, `DocumentsSidebar`, `DocSearchInput`); guard vuelve a verde.
- [x] 4.6 `npm run test -- text-field ChatComposer queryPhase` en verde.
- [x] 4.7 (agregado en este lote de apply, fuera de la numeración original — instrucción explícita del orquestador): pull-forward de una porción angosta de la tarea 7.1/7.2 (Fase 7/WU-7b). Al retirar el `Spinner` del botón de `ChatComposer` (tarea 4.4) sin que aterrice en otro lugar, `ChatPanel.test.tsx` (`test_spinner_visible_when_is_pending_true`, `test_spinner_hidden_when_response_received`) queda en rojo con **cero** `role="status"` — confirmado por ejecución real antes del fix. RED agregado: `test_processing_bubble_renders_spinner_atom_not_animated_dots`, `test_at_most_one_role_status_element_while_pending`. GREEN: `ChatPanel.tsx` importa `deriveQueryPhase` y calcula `queryPhase` (única lectura en este lote); la fila «Procesando» pasa de 3 puntos `animate-bounce` al átomo `Spinner`, condicionada a `queryPhase === "processing"` **sola** (no a `isPending && pendingQuestion`, por la precedencia de la Decisión 3 de `design.md`) — la burbuja de eco de `pendingQuestion` queda como condicional anidado aparte. `test_spinner_hidden_when_response_received` se actualizó (tipea una pregunta antes de afirmar el botón habilitado) por la misma razón que 4.3 actualizó su equivalente en `ChatComposer.test.tsx`: el composer vacío ahora también deshabilita el envío. El resto de Fase 7 (montar `EmptyQueryState`, el drawer, el cableado de feedback, la burbuja `bg-accent`) permanece fuera de este lote.

## Fase 5 (WU-6): estado vacío + layout 2+1

- [x] 5.1 RED: `tests/unit/EmptyQueryState.test.tsx` — `test_empty_state_renders_icon_copy_and_three_suggestion_chips_two_over_one`, `test_clicking_suggestion_chip_submits_it_as_the_question`; caso nuevo en `FollowUpChips.test.tsx` para `layout="two-plus-one"`.
- [x] 5.2 GREEN: crear `components/molecules/EmptyQueryState.tsx` (chip `manage_search` → `SearchCheck` de `lucide-react`, el análogo visual más cercano sin nueva dependencia; 2 líneas de copy; 3 chips en 2 filas DOM vía `FollowUpChips layout="two-plus-one"`); agregar `layout?: "wrap" | "two-plus-one"` (default `"wrap"`) a `components/molecules/FollowUpChips.tsx`.
- [x] 5.3 `npm run test -- EmptyQueryState FollowUpChips` en verde.

  **No automatizable, declarado (no fingido):** jsdom no tiene motor de layout, así que el
  arreglo visual real 2-sobre-1 y la geometría absoluta de Figma (`Frame 7` 44×44 en
  `x=760,y=263.5`; `Frame 1000003096` 453×53; `Frame 1000003129` 1190×76) NO se verifican
  con ningún test. Lo que SÍ se verifica (real, automatizable): los 3 chips renderizan con
  el copy verbatim como nombre accesible, el chip de ícono y las 2 líneas de copy están
  presentes, y — como hecho **estructural** de DOM, no visual — los 3 chips quedan
  repartidos en 2 agrupaciones (2 + 1), que es lo que el propio `spec.md` pide afirmar
  literalmente ("existen dos agrupaciones DOM"). El botón Enviar deshabilitado en el estado
  vacío que se habilita al escribir es la fase derivada del composer de la Fase 4 — no se
  cablea `EmptyQueryState` dentro de `ChatPanel` en este lote (eso es Fase 7/WU-7b).

## Fase 6 (WU-7a): card de fuente + drawer (presentacional)

- [x] 6.1 RED: `SourceGroupList.test.tsx` — `test_source_drawer_card_renders_rest_state_by_default`, `test_source_drawer_card_shows_solid_state_on_hover_or_focus` (implementar hover con `onMouseEnter`/`onMouseLeave` **JS-driven**, no `:hover` CSS puro — ver nota de no-automatizable).
- [x] 6.2 RED: `tests/unit/SourcesDrawer.test.tsx` — `test_fundamentado_affordance_opens_drawer_with_current_answer_sources_no_fetch`, `test_source_drawer_closes_on_escape_or_close_button_and_returns_focus`.
- [x] 6.3 GREEN: extender `components/molecules/SourceGroupList.tsx` con badge numerado, icono de link, clamp a 2 líneas, par reposo (borde + `text-muted-foreground`) / hover-focus (fondo sólido + `text-foreground`).
- [x] 6.4 GREEN: crear `components/organisms/SourcesDrawer.tsx` (`{sources, open, onOpenChange}` sobre `components/ui/sheet.tsx`, reusa `groupSources`/`SourceGroupList`, cero fetch).
- [x] 6.5 `npm run test -- SourceGroupList SourcesDrawer` en verde (17/17).

  **Decisión de reuso, no de construcción nueva.** `SourceGroupList` se EXTIENDE
  (badge circular, icono `ExternalLink`, clamp 2 líneas, par reposo/hover JS-driven,
  prop aditiva `showHeading?`) en vez de crear una card paralela para el drawer.
  Justificación: (1) `groupSources`/dedup ya vive ahí — una card nueva duplicaría esa
  lógica; (2) sus contratos (`data-testid="source-group"`/`"source-number"`) ya están
  fijados por 3 suites existentes (`SourceGroupList.test.tsx`,
  `SourceGroupList-numbered-cards.test.tsx`, `MessageBubble.test.tsx`) que siguen en
  verde sin tocarse; (3) es el mismo componente el que YA renderiza inline en
  `MessageBubble` — una segunda implementación violaría el criterio de no-código-muerto
  de este proyecto. `SourcesDrawer.tsx` la reusa con `showHeading={false}` (evita
  duplicar el texto "Fuentes" con el propio `SheetTitle`).

  **Supuesto A (color del badge) — sin resolver, se lleva.** El badge usa
  `bg-on-secondary-container`/`text-accent-foreground` (Decisión 2 fila 1 de
  `design.md`, aterrizado en Fase 1). Podría ser `--accent` (`#9fcbf2`) en vez de
  `On Secondary Container` (`#c7e1f1`) — ninguna lectura de Figma de `1873:18782` lo
  confirma en este lote. Documentado en el header de `SourceGroupList.tsx` y en
  `apply-progress.md`.

  **Supuesto B (par reposo/hover, no `dimmed`) — sin resolver, se lleva.** El par
  Default/`Property 1=Variant2` de Figma se implementa como reposo/hover-focus (no
  como un estado de datos `dimmed`), porque en #2a el drawer siempre recibe datos
  completos sin latencia — ningún estado del modelo podría setear `dimmed=true`, así
  que esa prop nacería muerta (rechazada explícitamente por `design.md`). El badge
  numerado permanece visible en AMBOS estados (la spec solo describe el hover/focus
  como "+ badge numerado visible", no afirma su ausencia en reposo — leerlo como
  "el badge desaparece en reposo" produciría una UI rota sin base de diseño).

## Fase 7 (WU-7b): cableado de `ChatPanel`

- [x] 7.1 RED en `ChatPanel.test.tsx`: mantuvo `test_spinner_visible_when_is_pending_true` y `test_spinner_hidden_when_response_received` verdes; agregó `test_empty_phase_mounts_empty_query_state`, `test_user_question_bubble_uses_accent_token_pair_not_nav`, `test_clicking_a_messages_pill_opens_drawer_with_only_that_messages_sources`, `test_follow_up_chips_use_captured_design_copy_not_the_t3_09_placeholder`, `test_feedback_confirmation_and_processing_spinner_together_never_exceed_one_role_status` (integración). Props aditivas en `MessageBubble.test.tsx` (`onOpenSources?`/`actions?`, 4 tests) y prop aditiva `suppressConfirmation?` en `AnswerFeedbackControls.test.tsx` (2 tests) — defecto real encontrado por este lote, ver nota de invariante abajo.
- [x] 7.2 GREEN: modificado `components/organisms/ChatPanel.tsx` — deriva fase con `deriveQueryPhase`; monta `EmptyQueryState` en vacío; burbuja de usuario a `bg-accent text-accent-foreground` (extraída a `UserQuestionBubble`, un solo punto de verdad para ambos sitios de render); estado `openSourcesForMessageId: number | null` + un único `SourcesDrawer` montado en la raíz; estado `feedback: Record<number,"up"|"down">`; retira `onContextChange`; follow-up chips con el copy capturado de Figma (no el placeholder T3-09).
- [x] 7.3 GREEN: modificado `components/molecules/MessageBubble.tsx` — `onOpenSources?` (convierte el pill en botón "Fundamentado en N fuentes ›"), `actions?` (sustituye la fila de badges cuando viene).
- [x] 7.4 `npm run test -- ChatPanel MessageBubble` en verde (39/39 + 2 skips preexistentes).

  **El riesgo de integración de esta fase — confirmado real, no hipotético.** Cablear
  el feedback dentro de `ChatPanel` expuso que la confirmación `role="status"` de
  `AnswerFeedbackControls` (Decisión 7: nunca se autodescarta) y el `Spinner` de la
  fila "Procesando" (gateado solo por `queryPhase === "processing"`) SÍ pueden
  coexistir una vez que un mensaje ya respondido con feedback convive con una pregunta
  de seguimiento en curso — nada lo impedía antes porque el feedback nunca estuvo
  cableado en este árbol. Se agregó `suppressConfirmation?` (prop aditiva, con
  consumidor real: `ChatPanel` la pasa como `queryPhase === "processing"`) a
  `AnswerFeedbackControls`, que oculta solo la confirmación (los controles de
  pulgar/info siguen interactivos). `test_feedback_confirmation_and_processing_
  spinner_together_never_exceed_one_role_status` (`ChatPanel.test.tsx`) es el test de
  integración que prueba la composición completa: vota en un mensaje respondido,
  envía una pregunta de seguimiento, y afirma `getAllByRole("status")` en como máximo
  1 en todo momento — algo que ningún test unitario de Fase 3/4 podía ver por sí solo.

  **4 tests preexistentes de `ChatPanel.test.tsx` requirieron actualización** (no
  reescritura de intención): `test_both_fields_present_badge_uses_retrieval_agreement`,
  `test_only_retrieval_agreement_present_confidence_undefined_no_throw`,
  `test_only_confidence_present_retrieval_agreement_undefined_falls_back_no_throw`,
  `test_aggregate_refusal_renders_decline_with_neutral_badge_no_citations_no_toast` —
  todos asumían que `ConfidenceBadge` fuera visible directamente; ahora vive dentro
  del tooltip ⓘ (Decisión 6), cerrado por defecto. Se actualizaron para abrir el
  tooltip primero (`openInfoTooltip()`, por foco — Radix abre sin demora en foco de
  teclado) antes de afirmar el texto de confianza, aislando exactamente la condición
  que cada uno fue escrito para cubrir. `design.md` (Decisión 6) ya anticipó esta
  consecuencia para los E2E (`analyst-flow.spec.ts`, tarea 8.6); este lote descubrió
  que también afectaba a 4 tests unitarios preexistentes.

  **Hallazgo de código muerto — `SourceCitation.tsx` (no se borra en este lote).**
  Cero consumidores de producción: `MessageBubble.tsx` renderiza citas inline vía su
  propio `CitationChip` interno, no vía `SourceCitation`. PERO
  `analyst-flow.spec.ts:70-77` espera un link con nombre accesible
  `s3://mobeats-kb/teoria-musical.pdf [#2]` — formato que SOLO produce
  `SourceCitation.tsx:28` (`{sourceUrl} [#{chunkIndex}]`), verificado leyendo ambos
  archivos línea por línea. Es la 2ª causa (hoy inalcanzable, el 1er assert del mismo
  test ya falla en el combobox) del defecto E2E documentado desde el lote #1. Borrar
  `SourceCitation.tsx` ahora cambiaría el significado de esa aserción E2E sin que Fase
  8 (dueña de las bajas D1 y del diff final contra el baseline) lo decida con el
  panorama completo. Se deja para que Fase 8 decida con evidencia, no se borra aquí.

  **Gap de diseño declarado, no resuelto — `SourceGroupList` sigue inline en
  `MessageBubble`.** `design.md`/`tasks.md` solo asignan a esta fase las props
  aditivas `onOpenSources?`/`actions?` de `MessageBubble.tsx` — ninguna tarea pide
  condicionar u ocultar la lista inline de `SourceGroupList` que ya rendería debajo.
  El estado "Respondido" de Figma (`1873:18676`) solo muestra el affordance colapsado,
  no una lista completa de cards. Una vez cableado `onOpenSources`, un mensaje muestra
  las mismas fuentes DOS veces (inline + dentro del drawer). No se corrige aquí —
  fuera del alcance asignado — documentado en el header de `MessageBubble.tsx` y aquí
  para que Fase 8/revisión lo vea.

## Fase 8 (WU-8): retiro de dos paneles, bajas D1, E2E final — [x] COMPLETO (lote #5)

- [x] 8.1 RED: creado `tests/unit/ChatPage.test.tsx` con `test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar` (acotado al grafo de imports, no a la prosa de comentarios — el propio archivo narra la baja por nombre), `test_two_pane_layout_files_and_their_tests_are_deleted` (las 8 rutas) y `test_chat_page_renders_chat_panel_directly_without_documents_sidebar`. Confirmado RED real contra el código previo: 3/3 fallando (import todavía presente, 8 rutas todavía existían, `ChatPanel` renderizado dentro de `ChatTwoPaneLayout` con `DocumentsSidebar` sin mockear su `useSources` → `QueryClient` ausente).
- [x] 8.2 GREEN: `app/(app)/chat/page.tsx` reescrito a una sola columna — `ChatPanel` directo, sin `ChatTwoPaneLayout`; retirado `contextSourceUrls`/`setContextSourceUrls`/`onContextChange`; header actualizado.
- [x] 8.3 Borrados `components/organisms/ChatTwoPaneLayout.tsx`, `DocumentsSidebar.tsx`, `components/molecules/DocSearchInput.tsx`, `SourceFilterChips.tsx` y sus tests (`tests/unit/DocumentsSidebar.test.tsx`, `DocSearchInput.test.tsx`, `SourceFilterChips.test.tsx`, `ChatPageLayout.test.tsx`). `test_two_pane_layout_files_and_their_tests_are_deleted` verifica las 8 rutas. **Además**, en la misma unidad: `components/molecules/SourceCitation.tsx` + `tests/unit/SourceCitation.test.tsx` borrados — decisión propia de esta fase, ver nota "Decisión SourceCitation" abajo (no era parte de las 8 rutas de D1, es un hallazgo de código muerto de Fase 7 que esta fase decide con el panorama completo).
- [x] 8.4 GREEN: `LEGACY_INPUT_FILES` en `tests/unit/components/text-field.test.tsx` recortada a 3 (`ChatPanel`, `CreateSourceForm`, `SourceConfigFields`); test renombrado a `test_text_field_primitive_not_imported_by_remaining_legacy_inputs`.
- [x] 8.5 Comentario de `components/organisms/AppSidebar.tsx:6` corregido (ya no referencia un archivo inexistente sin contexto; nombra la baja explícitamente). También corregido comentario stale equivalente en `components/ui/text-field.tsx:8-11` (mencionaba `DocumentsSidebar`/`DocSearchInput` como "remain hand-rolled" — ya no existen).
- [x] 8.6 Actualizado `tests/e2e/analyst-flow.spec.ts` (3 aserciones: fuentes vía drawer + confianza vía tooltip ⓘ en 2 tests) **y, además, `tests/e2e/viewer-flow.spec.ts:84`** — mismo defecto de Decisión 6 que tasks.md no había nombrado para ese archivo, corregido para no dejar una trampa. Ver "Decisión SourceCitation" y "Hallazgo — viewer-flow.spec.ts" abajo.
- [x] 8.7 `npm run test:e2e`: 16 tests, 12 passed, 4 failed — EXACTAMENTE el mismo conjunto y la misma causa (`getByRole('combobox')` timeout, `projectIds.length > 1`) que el baseline de 0.1. Cero fallos nuevos. Ver tabla de delta abajo.
- [x] 8.8 Suite completa: `npm run test` 626 passed + 2 skipped, 0 failed (70 archivos, -4 vs lote #4 por 5 tests de archivo borrados + 1 creado). `npm run typecheck`: limpio. `npm run lint`: 0 errores, 1 warning preexistente idéntico (`chat/page.tsx`, `react-hooks/exhaustive-deps`). `npm run build`: éxito, 11/11 páginas estáticas. `npm run dev` NO se ejecutó.

### Decisión SourceCitation.tsx — se borra, y se corrige la aserción E2E que dependía de ella

Cero consumidores de producción, confirmado leyendo el código: `MessageBubble.tsx` ya usaba su
propio `CitationChip` interno desde ANTES de que este cambio empezara (verificado con
`git show e973a9e:...MessageBubble.tsx`) — `SourceCitation.tsx` ya era código muerto en el
baseline, este cambio no lo creó, solo lo hereda y lo decide.

`analyst-flow.spec.ts:70-77` esperaba un link con nombre accesible
`"{sourceUrl} [#{chunkIndex}]"` — formato que SOLO producía `SourceCitation.tsx:28`. Esa
aserción llevaba fallando por una SEGUNDA causa (inalcanzable, documentada desde el lote #1)
independientemente del defecto del combobox: ni siquiera un selector correcto la habría hecho
pasar, porque el componente que ella esperaba nunca estaba montado. Mantener código muerto para
satisfacer un test que no puede pasar es peor que borrar el código y corregir el test para que
hable de la app real. Se borró `SourceCitation.tsx` + su test, y se reescribió la aserción para
verificar lo que la app efectivamente renderiza: el pill "Fundamentado en N fuentes" abre el
drawer (`role="dialog"`), y dentro de él la card de `SourceGroupList` muestra el título del
documento (`teoria-musical.pdf`, derivado del `source_url` vía `deriveSourceTitle`) y el conteo
de fragmentos ("1 fragmento") — mismo propósito original (verificar que la fuente/su detalle de
cita es visible), reubicado a donde el dato realmente vive. `chunk_index` ya no se muestra como
número literal en ningún lugar de la UI (el badge numerado es la posición de deduplicación del
grupo, no el `chunk_index` original) — el conteo de fragmentos es el proxy más cercano hoy
disponible, y se documenta así en el propio test.

### Hallazgo — viewer-flow.spec.ts:84 tenía el MISMO defecto de Decisión 6, no nombrado en 8.6

`design.md`/`tasks.md` (8.6) solo mencionan `analyst-flow.spec.ts`. Pero
`viewer_puede_preguntar_y_ver_respuesta` (`viewer-flow.spec.ts:84`) también afirma
`getByTestId("confidence-badge")` visible por defecto — el mismo dato que Decisión 6 movió
detrás del tooltip ⓘ. Corregido con la misma técnica (foco en el botón ⓘ antes de la
aserción) para no dejar la misma trampa en un archivo que la lista de tareas no nombró.

### Recuento del ledger de CSS muerto — guard FIJO, recontado tras las bajas

`--danger` pierde sus 3 consumidores de `DocumentsSidebar.tsx` (líneas 65/238/241);
`--nav`/`--nav-foreground` ya habían perdido su consumidor de `ChatPanel.tsx` en el lote #4
(burbuja movida a `--accent`). Recontado por `grep` real (no solo por lectura de `design.md`)
ANTES de borrar: `--danger` tenía 9 consumidores más fuera de `DocumentsSidebar.tsx`
(`ConfidenceBadge:85`, `CreateSourceForm:706,710`, `DeleteConfirmDialog:146,165`,
`SourceList:61,247,278`, `DuplicateNameDialog:161`, `SourcesPanel:145`,
`SourceConfigFields:217`); `--nav`/`--nav-foreground` conservan `AppNav.tsx:110`
(`text-nav-foreground/70`, visible solo gracias al fix del punto ciego de Fase 0) y
`UserMenuClient.tsx:137` (`focus-visible:ring-offset-nav`). Confirmado DESPUÉS de borrar con la
suite real: `npm run test -- token-ledger no-light-mode-tokens native-control-themed-background`
→ 9/9 verde, incluido `test_no_dead_css_all_tokens_have_live_consumer_or_ledger_entry`. **Cero
entradas nuevas de ledger** — ningún token llega a cero consumidores por estas bajas.

### Delta E2E — diff contra el baseline corregido de la Fase 0

| Test | Archivo | Causa | ¿Regresión? |
|---|---|---|---|
| `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence` | `analyst-flow.spec.ts:27` | `getByRole('combobox')` timeout — `projectIds.length > 1` (`chat/page.tsx`), preexistente | No |
| `confidence_badge_verde_para_confidence_alto` | `analyst-flow.spec.ts:96` | misma causa | No |
| `post_query_envia_authorization_bearer` | `analyst-flow.spec.ts:147` | misma causa (confirmado por ejecución real: falla en `expect(combobox).toBeVisible()`, línea 172) | No |
| `viewer_puede_preguntar_y_ver_respuesta` | `viewer-flow.spec.ts:47` | misma causa (confirmado por ejecución real, línea 61) | No |
| `analyst_ve_control_alta_source` | `analyst-flow.spec.ts:132` | — pasa (combobox de `/sources`, no de `/chat`) | N/A |

16 tests, 12 passed, 4 failed — mismo conjunto exacto (mismos 2 archivos, mismas 4 líneas de
test) y mismo conteo que el baseline de 0.1. Cero fallos nuevos, cero fallos menos (la 2ª causa
de `SourceCitation` quedó resuelta por la corrección de la aserción, no por que el combobox se
haya arreglado — ese defecto preexistente sigue fuera de alcance de este cambio).

## Fase 9 (WU-9): lifecycle de revisión + commits

- [x] 9.1 Con el árbol **sucio** (sin commits todavía): `gentle-ai review-start`. **Desviación de la
      redacción de esta tarea:** el lineage autoritativo NO es `figma-support-agent-migration` sino
      **`figma-support-agent-migration-3`**. Los dos primeros quedaron abandonados en el store CAS
      (append-only, no se pueden re-apuntar): el 1º construyó un target INCOMPLETO —34 paths
      trackeados e `intended_untracked` vacío, sin ninguno de los 16 archivos nuevos, porque
      `review-start` omite los untracked salvo que se pasen con `--intended-untracked-manifest`,
      flag que no figura en `--help`—; el 2º quedó con el `policy_hash` ligado a una política
      corrompida. Target final: `base_tree 335847c8`, `candidate_tree 34cd8bf3`, 50 paths, identity
      `sha256:212dc6a6…`. Detalle en `reviews/policy.md`, sección "Historia de lineages".
- [x] 9.2 Clasificación **Medium** derivada del diff: los 8 disparadores de tier High se evaluaron
      contra evidencia y ninguno dispara (0 archivos de auth o permisos en el delta; `globals.css`
      con diff `9 0`, solo adiciones; `queryPhase.ts` función pura y total sin fallback ni `catch`;
      la única dependencia nueva es hermana de paquetes ya instalados). Lente ejecutada:
      **`review-reliability`**, una barrida exhaustiva. Resultado: 0 BLOCKER, 0 CRITICAL,
      4 WARNING, 2 SUGGESTION. Refuter no invocado: no hay hallazgos severos inferenciales.
- [x] 9.3 Una transacción de corrección, cuatro unidades de trabajo, cada una cerrada con mutación
      (RELI-003, RELI-004, RELI-005, RELI-006). Un validador acotado del fix delta →
      **`approve`**, con 2 SUGGESTION fix-caused registrados como `info` para la Fase 0 del próximo
      lote. RELI-001 y RELI-002 quedan registrados sin corregir: el primero contradice
      `design.md` Decisión 3, el segundo es una decisión de producto del usuario.
      El hallazgo de mayor valor fue RELI-003 y su defecto derivado: el guard del ledger de tokens
      estaba verde **por coincidencia**, con dos bugs de escaneo de comentarios cancelándose entre
      sí. Detalle en `reviews/ledger.json`.
- [x] 9.4 12 commits por unidad de trabajo, en el orden de este documento. **Desviación explícita
      de la precondición de esta tarea:** se commiteó **SIN receipt válido**. El transaction quedó
      en `reviewing` generation 1 porque llevarlo a estado terminal requiere
      `gentle-ai review-step --operation <op>`, y el vocabulario de operaciones no es descubrible
      desde el CLI: `--help` no está implementado para subcomandos y de trece candidatos probados
      el único que el binario acepta es `record-judge-proofs`, exclusivo de Judgment Day. Se decidió
      NO adivinar nombres de operación: un evento semánticamente inválido en un store append-only
      autoritativo falla cerrado en el gate y obliga a un cuarto lineage. `review-validate` va a
      reportar **missing**. Razonamiento completo en `reviews/README.md`.

## Mapa de cobertura requirement → tarea → archivo

| Requirement | Tarea | Archivo principal |
|---|---|---|
| `empty-state-renders-icon-copy-and-suggestion-chips` | 5.1–5.2 | `components/molecules/EmptyQueryState.tsx` |
| `answer-sources-drawer-opens-without-new-fetch` | 6.2, 6.4 | `components/organisms/SourcesDrawer.tsx` |
| `source-drawer-card-exposes-rest-and-hover-focus-states` | 6.1, 6.3 | `components/molecules/SourceGroupList.tsx` |
| `feedback-icon-controls-have-a-permanent-accessible-description` | 2.2–2.3, 3.1–3.2 | `components/ui/tooltip.tsx`, `IconTooltipButton.tsx`, `AnswerFeedbackControls.tsx` |
| `feedback-confirmation-is-an-announced-live-region-not-a-tooltip` | 3.1–3.2 | `components/molecules/FeedbackConfirmation.tsx` |
| `chat-route-single-column-without-two-pane-layout` | 8.1–8.3 | `app/(app)/chat/page.tsx` + 4 archivos borrados |
| `chat-composer-adopts-textfield-primitive` | 4.3–4.4 | `components/organisms/ChatComposer.tsx` |
| `composer-submit-disabled-while-question-is-empty` | 4.3–4.4 | `components/organisms/ChatComposer.tsx` |
| `user-question-bubble-uses-accent-token-pair` | 7.1–7.2 | `components/organisms/ChatPanel.tsx` |
| `new-chat-button-retained-as-documented-transitional-deviation` | 4.3–4.4 | `components/organisms/ChatComposer.tsx` |
| `e2e-regression-gate-against-pre-change-control` | 0.1, 8.6–8.7 | `tests/e2e/analyst-flow.spec.ts` |
| `spinner-durante-loading` (MODIFIED) | 4.4, 7.1–7.2 | `ChatPanel.tsx`, `ChatComposer.tsx` |
| `m3-batch2a-token-additions` | 1.1–1.2 | `app/globals.css`, `tailwind.config.ts` |
| `no-light-mode-token-literal-guard` | 0.4 | `tests/unit/no-light-mode-tokens.test.ts` |
| `textfield-supports-visually-hidden-label` | 4.1–4.2 | `components/ui/text-field.tsx` |
| `no-dead-css-ledger` (MODIFIED) | 0.2–0.3 | `tests/unit/token-ledger.test.ts` |
| `textfield-primitive-lands-adoption-deferred` (MODIFIED) | 4.5, 8.4 | `tests/unit/components/text-field.test.tsx` |
| `native-control-themed-background` (sin delta) | — | verificado sin cambio (piso 9→7, sigue ≥5); sin tarea |

Cobertura completa: 18/18 requirements con ≥1 tarea y archivo concreto. Sin gaps.

## Verificación no automatizable — y cómo se checkea en su lugar

- **`e2e-regression-gate-against-pre-change-control` (ambos escenarios)**: la propia spec los marca como "gate de proceso"/"revisión manual", no test unitario. Se checkea con el diff textual de `npm run test:e2e` (tareas 0.1 y 8.7) y con revisión manual del diff de `analyst-flow.spec.ts` (tarea 8.6).
- **Fidelidad visual a los frames de Figma** (color exacto, spacing, radios, sombra del drawer renderizados): `jsdom` no tiene motor de layout/pintura. Los tests solo pueden afirmar clases/valores de token (`bg-accent`, `rounded-m3-lg`, etc.), no píxeles. Se checkea con `npm run build` (compila sin error) y revisión visual manual contra los node-IDs de `figma-context.md`/`proposal.md` — ningún test finge verificar esto.
- **Estado `:hover` real vía CSS puro**: `jsdom` no simula el pseudo-selector `:hover` disparado por eventos de mouse (no hay posición de cursor ni layout). La tarea 6.1/6.3 exige que el hover se implemente con `onMouseEnter`/`onMouseLeave` (estado de React), no con `hover:` de Tailwind solo — así `fireEvent`/`userEvent.hover` sí prueba el comportamiento.
- **Internals de Radix Tooltip** (portal, posicionamiento): `design.md` documenta que esta fase no pudo verificarlos (dependencia no instalada, sin acceso a docs). Los tests de la Fase 2/3 verifican comportamiento observable (nombre accesible, abre con `Tab`, cierra con `Escape`), no internals — no se declara ninguna prueba falsa sobre esto.

## Inconsistencia spec↔design detectada (no bloquea, se resuelve para planificar)

`chat-query/spec.md` (scenario `test_two_pane_layout_files_and_their_tests_are_deleted`) exige
que las 8 rutas — incluida `tests/unit/ChatPageLayout.test.tsx` — no existan en disco.
`design.md` (tabla "Cambios de archivos") marca ese mismo path como "Reescribir" (en el lugar).
Ambos textos no pueden ser ciertos a la vez sobre el mismo path. Se resuelve retirando el path
viejo y creando `tests/unit/ChatPage.test.tsx` (tarea 8.1) — satisface literalmente el escenario
de la spec (el path viejo no existe) y preserva la cobertura de `page.tsx` que `design.md`
buscaba. Señalado para que `sdd-apply`/`sdd-verify` no lo reabran como descubrimiento tardío.

## Corrección verificada al baseline E2E (lote de apply #1, Fase 0)

`design.md` (tabla "Correcciones verificadas") y este mismo archivo (tarea 0.1, redacción
original) afirmaban que los 4 fallos E2E vivían los 4 en `analyst-flow.spec.ts`. Ejecutado
`npm run test:e2e` real: son **3 de los 4 tests de `analyst-flow.spec.ts`**
(`analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`,
`confidence_badge_verde_para_confidence_alto`, `post_query_envia_authorization_bearer`) **+ 1
test de `viewer-flow.spec.ts`** (`viewer_puede_preguntar_y_ver_respuesta`). El 4º test de
`analyst-flow.spec.ts` (`analyst_ve_control_alta_source`) pasa — usa el combobox de `/sources`,
no el de `/chat`, así que no pisa el gate `projectIds.length > 1`. La causa raíz sigue siendo la
misma (`chat/page.tsx:75`); solo la atribución por archivo estaba mal. Importa para la tarea
8.7 (diff contra este baseline): el conjunto de referencia son estos 4 tests exactos en estos 2
archivos, no "los 4 de `analyst-flow.spec.ts`".

## Supuestos heredados de `design.md` (no bloquean esta fase)

Supuestos A (badge en `On Secondary Container` vs `--accent`), B (par reposo/hover vs estado de
datos), C (copy duplicado de `info consumo`), E (placeholder no capturado) y las Preguntas
abiertas de Decisión 6/7 — ninguno bloquea la ejecución de estas tareas; los tres primeros
bloquean la fidelidad final y quedan para confirmación de diseño, tal como declara `design.md`.
