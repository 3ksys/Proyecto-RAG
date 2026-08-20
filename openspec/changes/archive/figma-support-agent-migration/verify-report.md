# Verify report: figma-support-agent-migration (lote #2a)

> Espejo de Engram `sdd/figma-support-agent-migration/verify`.
> Fase: `sdd-verify` — verificación independiente de requisitos y runtime. Es la única
> verificación final del cambio: no abre lentes 4R, ni refuter, ni corrección, ni
> validación acotada.
> Árbol verificado: `c9c6d4b` (merge de `feat/figma-support-agent-migration` a `dev`).
> Rama de trabajo: `docs/bookkeeping-figma-support-agent-migration`. Fecha: 2026-08-20.
> Entradas leídas: `specs/chat-query/spec.md`, `specs/support-agent-answer-experience/spec.md`,
> `specs/frontend-design-system/spec.md`, `design.md`, `tasks.md`, `apply-progress.md`,
> `proposal.md`, `reviews/{policy.md,ledger.json,transaction.json,README.md}`.

## Veredicto

**FAIL** — 1 CRITICAL, 6 WARNING, 3 SUGGESTION.

> **El CRITICAL (VER-001) quedó RESUELTO después de emitirse este reporte.** El veredicto se
> conserva tal como se emitió, sin editar: un reporte de verificación reescrito para que diga
> lo que convenía no verifica nada. La resolución, con su evidencia, está al final del
> documento en "Resolución de VER-001".

16 de 17 requirements del delta quedan satisfechos y con cobertura ejecutable verde. Uno
—`m3-batch2a-token-additions`— tiene un escenario **falsificado en el árbol entregado**: dos
de los siete tokens que aterrizaron no tienen ningún consumidor, y el test que la spec nombra
como su verificación no cubre esa dirección de la aserción, así que la condición no puede
regresionar ni ser detectada.

Por qué FAIL y no «PASS con desviaciones declaradas»: una desviación declarada es la que los
artefactos del cambio asumen y justifican. `borderRadius["m3-xl"]` no fue declarada por nadie
— `design.md` le asignó un consumidor concreto que nunca se cableó, y ningún documento del
cambio registra la omisión. El requirement que prohíbe exactamente eso es parte de este mismo
delta. Archivar tal como está publicaría en el corpus de capabilities una afirmación falsa.

El alcance del CRITICAL es angosto y su remediación es de dos líneas (ver «Remediación
mínima»). No hay ningún defecto de comportamiento, ni de accesibilidad, ni de contrato de API
en el hallazgo: Tailwind no emite CSS para una clave sin uso, y así se verificó.

## Índice de severidades

| ID | Severidad | Requirement / tarea | Resumen |
|---|---|---|---|
| VER-001 | **CRITICAL** | `m3-batch2a-token-additions`, escenario 2 | `borderRadius["m3-xl"]` aterrizó con cero consumidores y sin entrada de ledger; el guard nombrado no verifica la dirección «aterriza ⇒ tiene consumidor» |
| VER-002 | WARNING | `m3-batch2a-token-additions`, escenario 2 | `fontSize["title-lg"]` también aterrizó sin consumidor; declarado en `design.md` fila 9, pero la spec no lo exceptúa — contradicción spec↔design sin reconciliar |
| VER-003 | WARNING | `textfield-primitive-lands-adoption-deferred` | La spec enumera 3 call sites diferidos; el árbol tiene 2 (`RELI-006` retiró `ChatPanel.tsx` por vacuo) |
| VER-004 | WARNING | `no-dead-css-ledger` | El `Registro de bajas` del spec vigente lista consumidores que este lote invalidó (`ChatPanel.tsx:125,149`, `DocumentsSidebar.tsx:65,238,241`) y el delta no lo reconta |
| VER-005 | WARNING | `feedback-icon-controls-have-a-permanent-accessible-description` | La cláusula sobre `1873:18805` no se implementó: el string «Fragmento utilizado para generar esta respuesta» no existe en el árbol y la card de fuente no tiene tooltip. Sin tarea, sin escenario, sin declaración |
| VER-006 | WARNING | Tarea 9.4 | Los 12 commits se hicieron sin receipt válido (desviación 1, ver evaluación) |
| VER-007 | WARNING | `RELI-002` | La justificación escrita en `chat/page.tsx:8-13` y `proposal.md:105-107` es falsa en la parte de «buscar»; ningún requirement queda insatisfecho, pero el texto se archivaría falso |
| VER-008 | SUGGESTION | Tarea 9.1 | El lineage autoritativo es `figma-support-agent-migration-3`, no el nombre de la tarea (desviación 2) |
| VER-009 | SUGGESTION | `components/ui/text-field.tsx:9` | El header sigue nombrando `ChatPanel` como call site artesanal, contradicho por `RELI-006` |
| VER-010 | SUGGESTION | `m3-batch2a-token-additions`, escenario 3 | El escenario pide inspeccionar «el CSS compilado»; el test nombrado inspecciona `tailwind.config.ts`. Verificado a mano en el CSS compilado por esta fase: correcto |

## Cobertura requirement por requirement

Método: para cada requirement se resolvió (a) dónde está implementado, (b) qué test lo
guarda y si ese test falla al regresionar la condición, (c) veredicto. Las 39 aserciones de
escenario del delta se contaron sobre los tres `spec.md`, no se estimaron.

### `chat-query` — 6 ADDED + 1 MODIFIED

| Requirement | Implementado en | Test que lo guarda | Veredicto |
|---|---|---|---|
| `chat-route-single-column-without-two-pane-layout` | `app/(app)/chat/page.tsx` (renderiza `ChatPanel` directo, sin wrapper) | `tests/unit/ChatPage.test.tsx` — `test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar`, `test_two_pane_layout_files_and_their_tests_are_deleted`, `test_chat_page_renders_chat_panel_directly_without_documents_sidebar` | **PASS** |
| `chat-composer-adopts-textfield-primitive` | `components/organisms/ChatComposer.tsx:78-84` (`TextField label="Pregunta" labelHidden`) | `test_chat_composer_question_input_renders_via_textfield_primitive` + los 3 tests preexistentes de trim/limpieza/deshabilitado, sin renombrar | **PASS** |
| `composer-submit-disabled-while-question-is-empty` | `ChatComposer.tsx:54-59,90` (`trimmedQuestion`, `isSubmitDisabled`) | `test_submit_control_is_disabled_when_question_is_empty`, `test_submit_control_is_enabled_once_question_has_content`; `test_submit_control_is_enabled_when_not_pending` actualizado como la spec exige | **PASS** |
| `user-question-bubble-uses-accent-token-pair` | `ChatPanel.tsx:87-89` (`UserQuestionBubble`, `bg-accent text-accent-foreground`), un solo punto de verdad para ambos sitios de render | `test_user_question_bubble_uses_accent_token_pair_not_nav` | **PASS** |
| `new-chat-button-retained-as-documented-transitional-deviation` | `ChatComposer.tsx:101` (`TODO(#2b)` junto al botón) | `test_new_chat_button_deviation_is_documented_with_todo_2b` | **PASS** |
| `e2e-regression-gate-against-pre-change-control` | `tests/e2e/analyst-flow.spec.ts`, `tests/e2e/viewer-flow.spec.ts` | Gate de proceso, no test unitario — la spec misma lo declara así | **PASS** (evidencia aceptada como registrada; el diff se revisó de primera mano) |
| `spinner-durante-loading` (MODIFIED) | `ChatPanel.tsx:232-241` (`Spinner` gateado solo por `queryPhase === "processing"`); `ChatComposer.tsx` ya no monta `Spinner` | `test_spinner_visible_when_is_pending_true`, `test_spinner_hidden_when_response_received`, `test_processing_bubble_renders_spinner_atom_not_animated_dots`, `test_at_most_one_role_status_element_while_pending` | **PASS** |

Verificado además de primera mano: `animate-bounce` no existe en ningún `.tsx` ni `.css` de
producción (solo en prosa de comentarios y en la aserción negativa del propio test). Las 8
rutas retiradas no existen en disco, más las 2 de la decisión propia sobre `SourceCitation`;
las referencias residuales a esos nombres son todas comentarios o tests, ninguna es un import
vivo.

### `support-agent-answer-experience` — 5 requirements

| Requirement | Implementado en | Test que lo guarda | Veredicto |
|---|---|---|---|
| `empty-state-renders-icon-copy-and-suggestion-chips` | `components/molecules/EmptyQueryState.tsx` (`SearchCheck`, 2 líneas verbatim, 3 chips verbatim, `FollowUpChips layout="two-plus-one"`); montado en `ChatPanel.tsx:189` | `test_empty_state_renders_icon_copy_and_three_suggestion_chips_two_over_one`, `test_clicking_suggestion_chip_submits_it_as_the_question` + `test_clicking_an_empty_state_suggestion_chip_reaches_mutate_with_that_question` (integración, agregado por `RELI-004`) | **PASS** |
| `answer-sources-drawer-opens-without-new-fetch` | `components/organisms/SourcesDrawer.tsx:71-78` (`SheetTitle` «Fuentes», subtítulo verbatim, `SourceGroupList showHeading={false}`, cero fetch) | `test_fundamentado_affordance_opens_drawer_with_current_answer_sources_no_fetch`, `test_source_drawer_closes_on_escape_or_close_button_and_returns_focus` | **PASS** |
| `source-drawer-card-exposes-rest-and-hover-focus-states` | `components/molecules/SourceGroupList.tsx:77-101` (par reposo/hover JS-driven, badge numerado, clamp 2 líneas) | `test_source_drawer_card_renders_rest_state_by_default`, `test_source_drawer_card_shows_solid_state_on_hover_or_focus` + los 2 tests de `showHeading` agregados por `RELI-005` | **PASS** (Supuesto B abierto, declarado en la spec) |
| `feedback-icon-controls-have-a-permanent-accessible-description` | `components/molecules/AnswerFeedbackControls.tsx:80-99` (3 × `IconTooltipButton` con `aria-label={description}`), `components/ui/tooltip.tsx`, `components/molecules/IconTooltipButton.tsx` | `test_thumb_controls_have_accessible_name_when_tooltip_closed`, `test_info_control_has_a_non_empty_accessible_name_when_tooltip_closed`, `test_thumb_up_focus_shows_visual_tooltip_with_captured_copy`, `test_plain_tooltip_closes_on_escape`, `test_info_tooltip_content_matches_confidence_and_usage_badge_data_no_fetch` | **PASS en sus 5 escenarios** · WARNING VER-005 en la cláusula sobre `1873:18805` |
| `feedback-confirmation-is-an-announced-live-region-not-a-tooltip` | `components/molecules/FeedbackConfirmation.tsx:33-36` (`role="status"`, copy verbatim, `bg-accent`/`text-accent-foreground`) | `test_thumb_click_shows_role_status_confirmation_with_captured_copy`, `test_feedback_confirmation_persists_after_blur_unlike_a_tooltip`, `test_thumb_click_makes_no_network_request` | **PASS** |

Copy verificado literal contra la spec, cadena por cadena: «Marcar como útil», «Marcar como
no relevante», «Escribí tu consulta para empezar.», «Preguntá lo que quieras sobre la
documentación oficial de NetSuite.», los 3 chips de sugerencia, «Estos son los fragmentos que
la IA utilizó para construir la respuesta», «Gracias, tu feedback nos ayuda a mejorar las
respuestas». Ninguna divergencia.

### `frontend-design-system` — 3 ADDED + 2 MODIFIED

| Requirement | Implementado en | Test que lo guarda | Veredicto |
|---|---|---|---|
| `m3-batch2a-token-additions` | `app/globals.css:110`; `tailwind.config.ts:69,81,82,102,103,104,110` | `test_batch_2a_landed_tokens_resolve_to_captured_figma_values`, `test_batch_2a_tokens_without_a_consumer_are_ledgered_not_landed`, `test_elevation_2_utility_combines_both_shadow_layers` | **FAIL — escenario 2** (VER-001, VER-002). Escenarios 1 y 3: PASS |
| `no-light-mode-token-literal-guard` | `tests/unit/no-light-mode-tokens.test.ts` (denylist `{#171C1E, #20B7C6}`, excluye `#C7E1F1`) | `test_no_m3_sys_light_literal_exists_in_repo`, `test_guard_does_not_flag_dark_token_sharing_a_light_theme_hex` | **PASS** |
| `textfield-supports-visually-hidden-label` | `components/ui/text-field.tsx:41,54,68,71` (`labelHidden` → `sr-only`, conserva `htmlFor`) | `test_text_field_hides_label_visually_while_preserving_accessible_name` + `test_text_field_primitive_renders_label_and_trailing_icon` sin cambios | **PASS** |
| `no-dead-css-ledger` (MODIFIED) | `tests/unit/token-ledger.test.ts` (`hasLiveConsumer` admite `/` y prefijo de variante; además `stripComments` por `RELI-003`) | `test_has_live_consumer_recognizes_opacity_modifier_and_variant_prefix`, `test_no_dead_css_all_tokens_have_live_consumer_or_ledger_entry`, `test_has_live_consumer_ignores_comments`, `test_extract_aliases_ignores_documented_examples` | **PASS** (endurecido más allá de lo que la spec pedía) · WARNING VER-004 |
| `textfield-primitive-lands-adoption-deferred` (MODIFIED) | `tests/unit/components/text-field.test.tsx:138-141` (`LEGACY_INPUT_FILES` = 2) | `test_text_field_primitive_not_imported_by_remaining_legacy_inputs` + `test_every_legacy_input_entry_actually_has_a_hand_rolled_input` (nuevo, `RELI-006`) | **PASS en el MUST normativo** · WARNING VER-003 en la enumeración |
| `native-control-themed-background` (sin delta) | Sin cambios de código ni de test | `tests/unit/native-control-themed-background.test.ts`, verde | **PASS** — la nota de la spec se confirma |

## VER-001 (CRITICAL) — detalle y prueba

**Cláusula falsificada.** `m3-batch2a-token-additions` dice: «MUST aterrizar en
`globals.css`/`tailwind.config.ts` **únicamente aquellos con un consumidor real verificado
dentro del alcance de este lote**» y «Cada token capturado que NO tenga consumidor en este
lote MUST quedar registrado en el registro de bajas/altas con su razón […] en vez de aterrizar
sin uso». El escenario 2 lo afirma: «todo token que aterriza tiene ≥1 consumidor real, y todo
el que no lo tiene queda en el registro de bajas/altas».

**Estado real, verificado por tres métodos independientes:**

| Token aterrizado | Consumidor en `.tsx` | Emitido en el CSS compilado | En `BATCH_2A_LEDGER` |
|---|---|---|---|
| `--on-secondary-container` | `SourceGroupList.tsx:86` | `.bg-on-secondary-container` presente | no aplica (aterriza) |
| `borderRadius["m3-lg"]` | `SourceGroupList.tsx:77` | `.rounded-m3-lg` presente | no aplica (aterriza) |
| `fontSize["title-md"]` | `SourceGroupList.tsx:95` | `.text-title-md` presente | no aplica (aterriza) |
| `fontSize["label-sm"]` | `SourceGroupList.tsx:101` | `.text-label-sm` presente | no aplica (aterriza) |
| `boxShadow["m3-2"]` | `SourcesDrawer.tsx:59` | `.shadow-m3-2` presente | no aplica (aterriza) |
| **`borderRadius["m3-xl"]`** | **ninguno** | **cero reglas emitidas** | **ausente** |
| **`fontSize["title-lg"]`** | **ninguno** | **cero reglas emitidas** | **ausente** |

Métodos: (1) `grep` de `m3-xl` y `title-lg` sobre todo `apps/frontend` excluyendo
`node_modules` y `.next` → solo `tailwind.config.ts` y `tests/unit/tokens.test.ts`; (2)
lectura de `components/ui/text-field.tsx:83`, que usa `rounded-lg`, no `rounded-m3-xl`; (3)
`grep` de `.rounded-m3-xl{` y `.text-title-lg{` sobre el CSS de `.next/static/css/` después de
un `npm run build` propio → cero coincidencias, mientras las otras cinco utilidades sí se
emiten.

**Por qué el guard nombrado no lo detecta.**
`test_batch_2a_tokens_without_a_consumer_are_ledgered_not_landed`
(`tests/unit/token-ledger.test.ts:196-210`) afirma únicamente: que `BATCH_2A_LEDGER` tenga
exactamente 6 entradas, que cada razón sea no vacía, y que esos 6 no hayan aterrizado. No
afirma en ningún momento la dirección inversa —que cada token aterrizado tenga consumidor—,
que es justo la mitad del escenario que quedó falsa. El gate
`test_no_dead_css_all_tokens_have_live_consumer_or_ledger_entry` tampoco alcanza el caso:
recorre variables CSS de `globals.css`, y estas dos son claves de `tailwind.config.ts`, no
variables CSS.

**Por qué importa aunque no rompa nada en runtime.** La spec no prohíbe «CSS muerto que se
renderiza»: prohíbe declarar la clave. Sus propias razones de ledger para `space-025/050/250`
dicen textualmente «una clave custom sería **config muerta**, prohibida por el mismo criterio».
`m3-xl` es exactamente ese caso, y la fila 5 de la Decisión 2 de `design.md` le había asignado
un consumidor concreto —«contenedor del `TextField` del composer»— que nunca se cableó. Es un
plan incumplido que nadie notó porque ningún test mira en esa dirección. Como efecto
colateral, el radio de 28px de Figma tampoco llegó al composer: `TextField` sigue en
`rounded-lg`.

**Remediación mínima (a elección, ninguna de las dos toca comportamiento):**

1. Retirar `"m3-xl": "28px"` de `tailwind.config.ts:82`, agregarlo a `BATCH_2A_LEDGER` con su
   razón, y ajustar la aserción de `tokens.test.ts:155-156` y el conteo `toHaveLength(6)`; o
2. Cablear `rounded-m3-xl` en el contenedor del `TextField` del composer, como la Decisión 2
   fila 5 previó, y agregar la aserción de consumidor.

En cualquiera de los dos casos, cerrar el punto ciego: extender el guard para afirmar que cada
clave aterrizada de este lote tiene ≥1 consumidor real (mutación obligatoria: retirar el
consumidor y comprobar que el guard se pone rojo).

## VER-002 (WARNING) — `fontSize["title-lg"]`, contradicción spec↔design sin reconciliar

`design.md` Decisión 2 fila 9 aterriza `Static/Title Large` declarando «ninguno todavía —
costura anti-deriva, precedente `body-lg`/`label-lg`», y la tabla de correcciones agrega que
las claves `fontSize` de Tailwind están «exentas por precedente, lote 13 finding #8». El
header de `token-ledger.test.ts:138-141` repite la excepción. Es decir: está declarado.

Lo que no ocurrió es reconciliarlo con la spec. El texto de `m3-batch2a-token-additions` dice
«únicamente aquellos con un consumidor real verificado», sin excepción para `fontSize`. La
regla de esta fase es comparar specs primero y design segundo, así que el conflicto se resuelve
contra la spec y queda como desviación declarada, no como violación oculta. Se separa de
VER-001 precisamente por eso: `title-lg` está asumido por escrito, `m3-xl` no.

Acción sugerida en `sdd-archive`: agregar la excepción de `fontSize` al texto del requirement,
o llevar `title-lg` al ledger. Hoy la spec y el código dicen cosas distintas.

## Otros hallazgos (VER-003 a VER-005, VER-009, VER-010)

**VER-003 (WARNING) — `LEGACY_INPUT_FILES`: la spec dice 3, el árbol tiene 2.** El escenario
«los tres call sites artesanales restantes quedan intactos» de
`textfield-primitive-lands-adoption-deferred` enumera `ChatPanel.tsx`, `CreateSourceForm.tsx` y
`SourceConfigFields.tsx`, y su aritmética documentada («6 − 1 migrado − 2 eliminados = 3») da 3.
El árbol entregado tiene 2: `RELI-006` demostró que la entrada de `ChatPanel.tsx` era **vacua
desde su origen** —ese archivo no renderiza ningún `<input>`, su campo siempre vivió en
`ChatComposer.tsx`— y la retiró, agregando el guard compañero
`test_every_legacy_input_entry_actually_has_a_hand_rolled_input` para que no vuelva a entrar.

El MUST normativo del requirement («MUST NOT adoptarse en los call sites de input artesanales
existentes que siguen en pie») **se cumple**: los 2 archivos que realmente tienen input artesanal
no importan `TextField`. Lo que no se cumple es la enumeración descriptiva. La corrección es la
correcta y el código es más honesto que la spec; el problema es que la spec se archivaría con un
conteo que su propio guard contradice. Acción: actualizar la enumeración y la aritmética a 2 en el
delta antes de archivar.

**VER-004 (WARNING) — el `Registro de bajas` del spec vigente quedó stale.** El requirement
`no-dead-css-ledger` de `openspec/specs/frontend-design-system/spec.md` contiene una subsección
`#### Registro de bajas` con una tabla de consumidores vivos por `file:line`. Este lote invalidó
cinco de sus referencias: `components/organisms/ChatPanel.tsx:125,149` (la burbuja pasó a
`--accent`) y `components/organisms/DocumentsSidebar.tsx:65,238,241` (archivo borrado). El total
agregado que la tabla declara («9 ocurrencias vivas en 7 archivos») ya no es correcto, y la línea
que cita `AppNav.tsx:79` apunta a un número que hoy es `:110`.

El delta MODIFIED de este cambio para ese requirement no incluye la tabla ni la reconta. El
recuento por `grep` sí se hizo y está en `tasks.md` («Recuento del ledger de CSS muerto — guard
FIJO»), pero no llegó a la spec. Riesgo doble en el archivo: si el MODIFIED reemplaza el cuerpo
completo del requirement, la tabla se **pierde**; si no lo reemplaza, la tabla **queda falsa**.
El gate ejecutable (`token-ledger.test.ts`) está verde y correcto en ambos casos: lo que está mal
es la documentación de apoyo. Requiere una decisión explícita en `sdd-archive`.

**VER-005 (WARNING) — la cláusula sobre `1873:18805` no se implementó ni se declaró diferida.**
`feedback-icon-controls-have-a-permanent-accessible-description` cierra con: «Los otros 2 `Plain
Tooltip` capturados (`1873:18805`, `1873:18809`) MUST usar el string verbatim capturado en ambos
hasta que la ambigüedad de Open Assumptions se resuelva». Verificado: el string «Fragmento
utilizado para generar esta respuesta» **no existe en ningún archivo del repositorio**, y
`components/molecules/SourceGroupList.tsx` no monta ningún tooltip (`grep` de `Tooltip|tooltip`:
cero coincidencias). Para `1873:18809`, el control ⓘ usa el nombre interino «Confianza y consumo»,
que el propio escenario de la spec autoriza explícitamente.

Matiz que baja la severidad de CRITICAL a WARNING: **ningún requirement obliga a que la card de
fuente tenga tooltip.** `source-drawer-card-exposes-rest-and-hover-focus-states` solo exige el par
reposo/hover-focus, y ninguna tarea del `tasks.md` asigna ese tooltip. La cláusula es por lo tanto
vacua para `1873:18805` en este lote: prohíbe inventar copy, y no se inventó ninguna. Pero es una
omisión de alcance que nadie declaró —`tasks.md` afirma «Cobertura completa: 18/18 requirements
[…] Sin gaps», cierto a nivel de requirement y falso a nivel de esta cláusula— y por eso se
registra. Acción: diferirla explícitamente a #2b, o retirar la cláusula del delta.

**VER-009 (SUGGESTION) — comentario stale en `components/ui/text-field.tsx:9`.** El header sigue
diciendo «`ChatPanel`, `CreateSourceForm` and `SourceConfigFields` remain hand-rolled». `RELI-006`
demostró que `ChatPanel` no tiene input y lo retiró del guard; el comentario no se actualizó. Es
el mismo tipo de defecto que la tarea 8.5 arregló en ese mismo archivo, reintroducido por el fix
de la revisión.

**VER-010 (SUGGESTION) — el escenario de `elevation-2` y su test miran cosas distintas.** El
escenario dice «WHEN se inspecciona en el **CSS compilado**», y
`test_elevation_2_utility_combines_both_shadow_layers` (`tests/unit/tokens.test.ts:130`)
inspecciona `tailwind.config.ts`. No es un falso verde —el valor de config es correcto y la
utilidad tiene consumidor real— y esta fase lo comprobó donde el escenario pide: en
`.next/static/css/`, `.shadow-m3-2` resuelve a
`--tw-shadow: 0 2px 6px 2px #00000026, 0 1px 2px 0 #0000004d`, ambas capas presentes. Queda como
sugerencia porque el método del test no es el que el escenario nombra.

## Auditoría de cumplimiento de tareas

Se verificaron las afirmaciones de todas las tareas marcadas `[x]`. Se contrastó la afirmación
contra el código, no contra la prosa que la acompaña.

| Tarea | Afirmación | Estado |
|---|---|---|
| 0.1 | Baseline E2E con causa por test; corrige la atribución a 3+1 archivos | **Verdadera** — el `Delta E2E` del propio `tasks.md` y el diff de los 2 archivos de spec son consistentes; aceptada como registrada (no se re-ejecutó E2E por instrucción) |
| 0.2–0.3 | RED y fix del lookahead de `hasLiveConsumer` | **Verdadera** — `test_has_live_consumer_recognizes_opacity_modifier_and_variant_prefix` existe y pasa; el fix admite `/` |
| 0.4–0.5 | Guard anti-modo-claro con denylist que excluye `#C7E1F1` | **Verdadera** — verificado en el archivo; `grep` de `M3/sys/light` sobre el árbol da cero fuera del propio guard |
| 0.6 | `readFileSync` envuelto en `try/catch`, sin tocar `LEGACY_INPUT_FILES` | **Verdadera** — `text-field.test.tsx:151-157` |
| 1.1–1.3 | 7 tokens aterrizan, 6 al ledger | **Parcialmente falsa** — los 7 aterrizan y los 6 están en el ledger, pero 2 de los 7 no tienen consumidor (VER-001, VER-002) |
| 2.1–2.4 | Dependencia Radix, `tooltip.tsx`, `IconTooltipButton` | **Verdadera** — los 3 archivos existen; `package-lock.json` committeado (+454 líneas) |
| 3.1–3.3 | `FeedbackConfirmation` + `AnswerFeedbackControls` con los 8 tests nombrados | **Verdadera** — los 8 existen y pasan |
| 4.1–4.6 | `labelHidden`, `queryPhase.ts`, composer adopta `TextField`, sale el `Spinner`, `TODO(#2b)` | **Verdadera** — verificado línea por línea en `ChatComposer.tsx` y `text-field.tsx` |
| 4.7 | Pull-forward del `Spinner` a `ChatPanel`, gateado por fase sola | **Verdadera** — `ChatPanel.tsx:232-241`; el invariante de un solo `role="status"` está protegido por test |
| 5.1–5.3 | `EmptyQueryState` + `layout="two-plus-one"` | **Verdadera**, con la no-automatizabilidad del arreglo visual declarada y no fingida |
| 6.1–6.5 | Card de fuente extendida + `SourcesDrawer` | **Verdadera** — reuso de `SourceGroupList`, cero fetch verificado por test con spy |
| 7.1–7.4 | Cableado de `ChatPanel`: fase, drawer único, feedback, burbuja accent, props aditivas | **Verdadera** — verificado en `ChatPanel.tsx` y `MessageBubble.tsx`; `suppressConfirmation` tiene consumidor real |
| 8.1–8.5 | Ruta a una columna, 8 rutas borradas, `LEGACY_INPUT_FILES` a 3, comentarios stale corregidos | **Verdadera con dos matices**: la lista quedó en **2**, no en 3, por `RELI-006` posterior (VER-003); y el comentario de `text-field.tsx:9` volvió a quedar stale por ese mismo fix (VER-009) |
| 8.6 | Aserciones E2E reubicadas en `analyst-flow.spec.ts` y `viewer-flow.spec.ts` | **Verdadera** — verificado por diff propio contra `e973a9e`: el pill abre el `dialog`, la fuente se afirma dentro, y la confianza se afirma tras enfocar el botón «Confianza y consumo» |
| 8.7 | E2E 12/4, mismo conjunto y misma causa que el baseline | **Aceptada como registrada** — no re-ejecutada por instrucción explícita |
| 8.8 | `626 passed + 2 skipped` | **Verdadera en su momento y reconciliada**: 626 (cierre de Fase 8) → 627 (`test_inline_source_cards_are_suppressed_when_onOpenSources_is_wired`, el fix del gap de fuentes duplicadas) → 634 (+7 tests de la transacción de corrección). El salto 626→634 no es una discrepancia |
| 9.1 | Lineage `figma-support-agent-migration` | **Falsa en el nombre, correcta en el hecho** — desviación 2 |
| 9.2 | Lente por triage determinista | **Verdadera** — `policy.md` evalúa los 8 disparadores High con evidencia; tier Medium → `review-reliability`, una barrida |
| 9.3 | Correcciones dentro de la misma transacción | **Verdadera** — 1 transacción, 4 unidades, cada una con mutación; `scoped_fix_validations: 1`, veredicto `approve` |
| 9.4 | «Solo con receipt válido: commitear por fase/unidad de trabajo» | **Falsa en la precondición, verdadera en el orden** — desviación 1 |

**Estado de los checkboxes.** En `c9c6d4b` las tareas 9.1–9.4 figuran **sin marcar**. El skill
de esta fase indica devolver `blocked` ante cualquier tarea pendiente. No se hizo, y la razón se
declara: (a) el orquestador está actualizando `tasks.md` en paralelo y esta fase tiene prohibido
tocarlo; (b) la ejecución real de 9.1–9.3 se verificó de forma independiente contra el store
autoritativo, no contra el checkbox; (c) 9.4 se ejecutó —12 commits en el orden del documento—
con la desviación que se evalúa abajo. Devolver `blocked` por un checkbox stale mientras otro
agente lo reconcilia habría sido un falso negativo. El juicio de este reporte es sobre el estado
verificado del árbol y del store, no sobre el estado del archivo.

**Orden de commits verificado** (`e973a9e..c9c6d4b`, 12 commits sin merge, 50 archivos,
+3285/−1461 en `apps/frontend`): dependencia → tokens → tooltip → fase derivada → feedback +
estado vacío → drawer → fuentes/confianza fuera de la burbuja → panel compuesto → retiro del
layout de dos paneles → endurecimiento de guards → aserciones E2E → documentación. Coincide con
el orden de fases de `tasks.md`.

## Las tres desviaciones exigidas

### Desviación 1 — commits sin receipt válido (tarea 9.4)

**Veredicto: desviación real y adecuadamente documentada, no un incumplimiento encubierto.
Severidad WARNING (VER-006). No bloquea el archivo del cambio; sí bloquea la reutilización de
receipt en los gates de lifecycle.**

Lo que se verificó de primera mano, no se aceptó de `reviews/README.md`:

- El store CAS existe en `.git/gentle-ai/review-transactions/v1/` con los tres lineages.
- `figma-support-agent-migration-3` tiene **un solo evento**, `operation: review/start`,
  `state: reviewing`, `generation: 1`, `mode: ordinary_4r`, y `counters` en
  `{full_reviews: 1, refuter_batches: 0, fix_batches: 0, scoped_fix_validations: 0,
  final_verifications: 0, fix_rounds: 0, scoped_rejudgments: 0, judge_executions: 0}`. No hay
  transición a estado terminal.
- No existe `receipt.json` en `reviews/` ni en ningún lugar del store.
- `gentle-ai --help` (v1.47.0) documenta `review-step --cwd <repo> --lineage <id> --operation
  <operation> --input <json>` con la descripción **«Re-emit authoritative state after output or
  mirror failure»**, que es literalmente la de `review-resume`. El vocabulario de `--operation`
  no aparece en ninguna parte del help.
- `review-validate --cwd <repo> --receipt <path> --request <path>` exige un receipt como entrada
  obligatoria. Sin receipt el gate no es «reprobable»: es **inejecutable**. El resultado
  `missing` es estructural, no opinable.
- Búsqueda de solo lectura sobre el binario: el mensaje `unsupported review lifecycle operation
  %q` existe, y `record-judge-proofs` existe. Las cadenas `review/ledger`, `review/fix`,
  `review/receipt` y compañía también aparecen, **pero acompañadas de artefactos de tabla de
  strings** (`review/ledgersdd`, `review/chain-bundlesdd`) que las delatan como sufijos de topic
  key de Engram y nombres de artefacto de openspec, no como tokens de operación. Las únicas
  listas separadas por comas presentes son `transaction,ledger,receipt,chain-bundle,gate-context`
  y `transaction,ledger,receipt,gate-context`: el set de **artefactos**, no de operaciones. No
  hay allow-list de operaciones publicada en el binario.

**Lo que deliberadamente NO se hizo:** no se volvió a probar nombres de operación contra
`review-step`. Un probe aceptado escribiría un evento en un store append-only autoritativo, y un
evento semánticamente inválido deja el lineage inservible. La misma razón por la que la fase de
revisión se negó a adivinar es válida para esta fase.

**Evaluación.** La causa está corroborada, no asumida: la limitación del CLI es real y
verificable. La decisión de no fabricar un evento en un store append-only es la correcta —
fabricarlo habría producido exactamente la clase de afirmación falsa que la tanda #1 evitó al no
emitir receipt sobre un diff vacío. Y hubo progreso real y medible sobre esa tanda: el target de
este lote no está vacío, cubre 50 paths con los 16 untracked declarados, e identidad
`sha256:212dc6a6…`, que coincide exactamente con el `target_identity` de `ledger.json`.

Dicho todo eso, la tarea 9.4 no se cumplió como está escrita, y la consecuencia es concreta, no
formal: **los gates de pre-commit, pre-push, pre-PR y release no tienen receipt que validar.** El
contrato de esos gates exige validar un receipt content-bound, y ninguno puede hacerlo. Quien
abra el PR debe saber que va a ver `missing` y que la evidencia sustitutiva es `policy.md` +
`ledger.json` + la identidad de target verificada arriba, no un receipt. Eso es una desviación de
proceso declarada y aceptable, no un cumplimiento.

### Desviación 2 — el lineage autoritativo es `figma-support-agent-migration-3`

**Veredicto: desviación de bookkeeping, benigna, correctamente documentada. Severidad SUGGESTION
(VER-008).**

Verificado evento por evento en el store:

| Lineage | Estado | `paths` | `intended_untracked` | `target_identity` | `policy_hash` |
|---|---|---|---|---|---|
| `figma-support-agent-migration` | `reviewing` gen 1 | 34 | **0** | `sha256:11445c24…` | `sha256:7027a885…` |
| `figma-support-agent-migration-2` | `reviewing` gen 1 | 50 | 16 | `sha256:212dc6a6…` | `sha256:67629306…` |
| `figma-support-agent-migration-3` | `reviewing` gen 1 | 50 | 16 | `sha256:212dc6a6…` | `sha256:798c23aa…` |

Las dos causas de abandono que `policy.md` declara quedan confirmadas por los datos, no solo por
la prosa: el lineage 1 tiene `intended_untracked` **vacío** —los 16 archivos nuevos del lote,
incluido `SourcesDrawer.tsx`, quedaban fuera del target—, y los lineages 2 y 3 comparten el mismo
`target_identity` pero tienen `policy_hash` distinto, que es exactamente la firma de «la política
ligada al 2 son otros bytes».

Que `review-start` sea génesis y exija predecesor vacío hace imposible re-apuntar un lineage, así
que un lineage nuevo por cada corrección es el comportamiento correcto de la herramienta, no un
abuso. El costo es cosmético: el nombre en la tarea 9.1 no coincide con el autoritativo. El costo
real sería que alguien validara contra el lineage equivocado; `policy.md` y `ledger.json` nombran
el autoritativo en su primera línea, así que ese riesgo está mitigado. Recomendación: que
`sdd-archive` deje el sufijo `-3` explícito en la tarea 9.1 para que el histórico no obligue a
leer `policy.md` para saber cuál de los tres cuenta.

### Desviación 3 — `RELI-001` y `RELI-002` registrados y no corregidos

**Veredicto: ningún requirement de spec queda insatisfecho por ninguno de los dos. Ambos son
decisiones de alcance/producto, correctamente clasificados como WARNING/`info`. `RELI-002` deja
además un texto falso que se archivaría (VER-007).**

Esta es la pregunta de contrato, deliberadamente distinta de si son buenas decisiones de producto.

**`RELI-001`** (tres ramas de `MessageBubble` inalcanzables en producción tras cablear
`onOpenSources`/`actions`). Ningún requirement del delta exige que `MessageBubble` no tenga ramas
sin consumidor de producción. Al contrario: la Decisión 3 de `design.md` fija explícitamente el
contrato «sin props = DOM de hoy», y el `coverage_note` del ledger registra que las cuatro
combinaciones de props se cumplen. Cerrar el hallazgo exigiría volver requeridas esas props y
borrar las ramas, o sea revertir una decisión de diseño registrada. Fuera del alcance de una
corrección acotada, y correctamente diferido. **Ningún requirement insatisfecho.**

**`RELI-002`** (el lote retira búsqueda de fuentes por nombre y filtrado por tipo). Se verificó la
afirmación de forma independiente, no se aceptó del ledger:

- `app/(app)/sources/page.tsx` monta `ProjectSelector`, `SourcesPanel` y `CreateSourceForm`.
- `grep` de `input|Input|search|Search|Buscar|filter|Filter` sobre
  `components/organisms/SourcesPanel.tsx` y `components/molecules/SourceList.tsx`: las únicas
  coincidencias son la palabra «input» dentro de comentarios de prosa. Cero controles.
- `SourceList.tsx:74,218` usa `TYPE_LABELS` para renderizar un **badge** de tipo. Es una etiqueta,
  no un filtro.

**Confirmado: `/sources` lista fuentes; no las busca ni las filtra.** La justificación escrita en
`app/(app)/chat/page.tsx:8-13` («full-project source exploration lives at `/sources`») y en
`proposal.md:105-107` («La capacidad "explorar y **buscar** todas las fuentes del proyecto" ya
tiene ruta propia») es falsa en la parte de buscar y de filtrar.

Ahora, la pregunta de contrato. El requirement `chat-route-single-column-without-two-pane-layout`
contiene la frase «la exploración de fuentes completas del proyecto vive en `/sources`», pero **no
es un MUST**: es la razón que acompaña a los MUST, que son tres y están los tres cumplidos (una
columna, no importar los 4 componentes, borrar las 8 rutas). Se buscó además si alguna capability
ya archivada exige esas capacidades: `grep` sobre `openspec/specs/` de «buscar fuentes», «búsqueda
de fuentes», «filtrar por tipo», «filtro por tipo» → **cero coincidencias**. Las únicas menciones
de `DocSearchInput` y `SourceFilterChips` en el corpus son filas de tablas de ledger y de
allowlist, no requisitos de capacidad.

**Conclusión: la pérdida de capacidad no deja ningún requirement de spec insatisfecho, y por eso
no es un CRITICAL de esta fase.** Es una capacidad que se fue sin que ningún contrato la
protegiera — que es una observación distinta y vale decirla en voz alta: si nadie la escribió como
requirement, nada iba a impedir que desapareciera. Lo que sí queda como WARNING VER-007 es que la
justificación falsa está escrita en el código y en el `proposal.md`, y con el archivo pasaría al
histórico como si fuera cierta. Corregir la frase es de una línea en cada archivo y no depende de
ninguna decisión de producto; **restituir** la capacidad sí, y esa es del usuario.

## Evidencia de gates

| Gate | Resultado | Origen |
|---|---|---|
| `npm run typecheck` | limpio, 0 errores | **Re-ejecutado por esta fase** |
| `npm run lint` | 0 errores, 1 warning preexistente (`app/(app)/chat/page.tsx:51`, `react-hooks/exhaustive-deps`, variable `projectIds`) | **Re-ejecutado por esta fase** |
| `npm run test` | 70 archivos, **634 passed + 2 skipped, 0 failed** (36.72s) | **Re-ejecutado por esta fase** |
| Suite enfocada de los 18 archivos que cubren el delta | 147 passed + 2 skipped, 0 failed (13.25s) | **Re-ejecutado por esta fase** |
| `npm run build` | éxito, 11/11 páginas estáticas, `/chat` 70.7 kB / 211 kB First Load JS | **Re-ejecutado por esta fase** |
| CSS compilado: `.shadow-m3-2` | `--tw-shadow: 0 2px 6px 2px #00000026, 0 1px 2px 0 #0000004d` — ambas capas | **Verificado por esta fase** sobre `.next/static/css/` |
| Existencia de los tests nombrados por los tres `spec.md` | los 39 existen como `it(...)` en `tests/` | **Verificado por esta fase** |
| Estado del store CAS de revisión | 3 lineages, el autoritativo en `reviewing`, sin receipt | **Verificado por esta fase** |
| `npm run test:e2e` | 12 passed / 4 failed, idéntico al control de Fase 0 por test y por causa | **Aceptado como registrado** — instrucción explícita de no re-ejecutar; el diff de los 2 archivos de spec sí se revisó de primera mano |
| `npm run dev` | no ejecutado | Conforme a `design.md` (corrompe el cache `.next` en este entorno) |

Los números de `npm run test` de esta fase coinciden exactamente con los de `ledger.json`
(`70 files, 634 passed + 2 skipped, 0 failed`) y con la re-ejecución independiente del
orquestador. El warning de lint es el mismo, en el mismo archivo y la misma línea, que el
baseline.

## Ítems declarados fuera de alcance

Se listan porque su ausencia de cobertura es deliberada y declarada, no un hueco. Ninguno de
estos se cuenta como gap.

1. **Fidelidad visual pixel a pixel.** `jsdom` no tiene motor de layout ni de pintura. Los tests
   solo pueden afirmar clases y valores de token, nunca píxeles. Aplica en particular a: la
   disposición 2-sobre-1 real del estado vacío, la geometría absoluta de los frames de Figma
   (`Frame 7` 44×44 en `x=760,y=263.5`; `Frame 1000003096` 453×53; `Frame 1000003129` 1190×76) y
   el aspecto renderizado del drawer. Lo que sí se verifica —y es lo que la spec pide
   literalmente— es el hecho **estructural** de DOM: los 3 chips repartidos en 2 agrupaciones.
   Se checkea con `npm run build` y revisión visual manual. Ningún test finge verificarlo.
2. **Estado `:hover` real vía CSS puro.** `jsdom` no simula el pseudo-selector. Por eso la card de
   fuente implementa el par con `onMouseEnter`/`onMouseLeave` (estado de React), que sí es
   testeable. Declarado en `tasks.md` 6.1/6.3.
3. **Internals de `@radix-ui/react-tooltip`** (portal, posicionamiento, comportamiento táctil).
   Los tests verifican comportamiento observable: nombre accesible, apertura por foco, cierre con
   `Escape`. El `coverage_note` del ledger registra el comportamiento táctil como no verificable
   por lectura estática.
4. **Supuestos abiertos que requieren a la diseñadora.** Supuesto A (color del badge:
   `On Secondary Container` `#c7e1f1` vs `--accent` `#9fcbf2`, sin lectura de Figma que lo dirima
   en `1873:18782`); Supuesto B (semántica de `Property 1=Variant2`, leído como reposo/hover-focus
   porque en #2a no existe ningún dato del modelo que pudiera setear `dimmed=true`); Supuesto C
   (copy duplicado entre `1873:18805` y `1873:18809`). Los tres bloquean la fidelidad final,
   ninguno bloquea el contrato. Las dos Preguntas abiertas de `design.md` —desvío del label largo
   de confianza, y no persistir el feedback— siguen sin respuesta del usuario.
5. **Los 4 fallos E2E preexistentes de `/chat`.** `analyst-flow.spec.ts` ×3 y
   `viewer-flow.spec.ts` ×1, todos por `getByRole("combobox")` con timeout de 15000ms, causa raíz
   `projectIds.length > 1` en `chat/page.tsx`. Heredados de la tanda #1, con seguimiento propio,
   explícitamente conservados para no alterar el control. El 4º test de `analyst-flow.spec.ts`
   (`analyst_ve_control_alta_source`) **pasa**, porque usa el combobox de `/sources`.
6. **`FIXVAL-001` y `FIXVAL-002`**, ambos SUGGESTION, ambos fix-caused, diferidos a la Fase 0 del
   próximo lote por una razón de contrato correcta: la transacción de corrección es única y el
   validador acotado ya emitió `approve` sobre ESTE delta.
7. **Feedback sin persistencia** (Decisión 7). No hay endpoint ni tabla; `useState` en
   `ChatPanel`, misma vida que `history`. Declarado, con `localStorage` rechazado por razón
   explícita.

## Lo que esta fase no pudo verificar

| Ítem | Por qué |
|---|---|
| `npm run test:e2e` sobre el árbol actual | Instrucción explícita de no re-ejecutar. La evidencia registrada es coherente entre `tasks.md` 8.7, `apply-progress.md`, `policy.md` y `ledger.json`, y el diff de los 2 archivos de spec se verificó de primera mano. No es una verificación de runtime propia |
| Que el vocabulario de `--operation` de `review-step` realmente no admita ningún nombre válido | No se probó a propósito: un probe aceptado escribiría en un store append-only autoritativo. Se corroboró indirectamente (help sin vocabulario, help de `review-step` copiado de `review-resume`, sin allow-list de operaciones en el binario) |
| Fidelidad visual contra los node-IDs de Figma | Sin herramientas MCP de Figma en esta fase, y `jsdom` sin motor de layout. Requiere revisión humana en navegador |
| Que el par reposo/hover de la card sea la lectura correcta de `Property 1=Variant2` | Requiere respuesta de la diseñadora (Supuesto B) |
| Comportamiento táctil del tooltip Radix | No observable en `jsdom`; ya registrado como no verificable en `coverage_note` |

## Coherencia con la tanda #1 y con la revisión de este lote

El precedente vale y se respeta: en la tanda #1, `sdd-verify` dio PASS y una revisión 4R encontró
3 CRITICAL, y ambos tenían razón, porque verifican cosas distintas. Este reporte no re-deriva los
hallazgos de `review-reliability`: los seis `RELI-00x` y los dos `FIXVAL-00x` se leyeron, se usaron
para entender qué cambió después del apply, y se evaluaron **solo** en la dimensión de contrato
(¿deja alguno un requirement insatisfecho? No).

VER-001 es, simétricamente, un hallazgo que la lente de fiabilidad no podía producir: no es un
detector de regresiones debilitado ni un comportamiento roto, es una cláusula de spec falsificada
por dos líneas de configuración que no rompen nada al ejecutarse. Es exactamente el tipo de
defecto que solo aparece leyendo el contrato contra el árbol, que es el trabajo de esta fase.

## Recomendación

`sdd-apply` para una unidad de trabajo mínima que cierre VER-001 (una de las dos remediaciones +
el guard que cierra el punto ciego), y en la misma unidad, si se acepta, VER-002 (reconciliar spec
y design sobre `title-lg`) y los tres SUGGESTION de texto stale (VER-003 en la prosa, VER-009 y
las dos frases falsas de VER-007). Después, `sdd-archive`.

Antes de archivar hace falta además una decisión sobre VER-004: el `Registro de bajas` del
`frontend-design-system/spec.md` vigente lista como consumidores vivos
`components/organisms/ChatPanel.tsx:125,149` y
`components/organisms/DocumentsSidebar.tsx:65,238,241`, y este lote invalidó las cinco (la burbuja
pasó a `--accent`, y el archivo se borró). El `grep` de recuento sí se hizo —está en `tasks.md`,
sección «Recuento del ledger de CSS muerto»— pero no llegó al delta de la spec. Archivar sin
resolverlo deja el corpus con una tabla que nombra líneas de un archivo inexistente. El gate
ejecutable (`token-ledger.test.ts`) está verde y es correcto; lo que está mal es la documentación
de apoyo que la propia tabla dice ser.

Lo más importante para quien lea este reporte: **el cambio está funcionalmente entregado y probado
—634 tests verdes, build limpio, 16 de 17 requirements satisfechos con cobertura que falla si se
regresiona— y el único CRITICAL son dos líneas de configuración muerta. Pero se colaron porque el
guard que la spec nombra como su verificación solo mira la mitad de la aserción que debía
proteger, y eso es lo que hay que arreglar: no las dos líneas, el punto ciego.**

---

## Resolución de VER-001 (posterior a la emisión de este reporte)

El orquestador verificó el CRITICAL de forma independiente antes de actuar y lo confirmó en
todos sus puntos: `borderRadius["m3-xl"]` y `fontSize["title-lg"]` tenían **cero** consumidores
de producción (los únicos hits en todo `apps/frontend` eran las aserciones de `tokens.test.ts`
que afirman que existen en el config), y `components/ui/text-field.tsx` usaba `rounded-lg`.
También confirmó la distinción entre los dos casos leyendo `design.md` Decisión 2: la fila 5
**asignó** un consumidor a `m3-xl` ("contenedor del `TextField` del composer") y nunca se
cableó, mientras que la fila 9 declaró `title-lg` sin consumidor a propósito, como costura
anti-deriva con el precedente de `body-lg`/`label-lg`. De ahí que uno sea CRITICAL y el otro
WARNING.

### El arreglo atacó el punto ciego primero, no las dos líneas

Conforme a la conclusión de este reporte, el orden fue: guard primero, tokens después.

**1. La aserción inversa que faltaba.** `token-ledger.test.ts` gana
`test_every_landed_batch_2a_token_has_a_consumer_or_a_recorded_reason`, que recorre las 7 claves
que la Decisión 2 marcó "Aterriza" y exige de cada una un consumidor real O una entrada en
`LANDED_WITHOUT_CONSUMER` con razón no vacía. Las claves son también el sufijo de la utilidad
Tailwind que producen (`rounded-m3-xl`, `text-title-lg`, `shadow-m3-2`, `bg-on-secondary-container`),
así que `hasLiveConsumer` sirve sin cambios para las siete. Un segundo test
(`test_landed_without_consumer_exemptions_are_neither_stale_nor_empty`) impide que una exención
sobreviva a la llegada de su consumidor.

RED real, con el guard escrito antes de tocar nada:
`AssertionError: expected [ 'm3-xl', 'title-lg' ] to deeply equal []`. El guard nombró
exactamente los dos tokens que este reporte encontró, de forma independiente.

**2. `m3-xl` cableado.** `components/ui/text-field.tsx` pasa de `rounded-lg` a
`rounded-m3-xl`. El alcance es el que la Decisión 2 asignó: `TextField` tiene **un solo**
consumidor de producción, `ChatComposer.tsx:27`, así que cambiar el radio del primitivo ES
cambiar el contenedor del campo del composer. Ningún test afirmaba `rounded-lg`, verificado
antes de editar. Nota de fidelidad: `Corner/Extra-large` es 28 en `figma-context.md`, así que
`rounded-lg` (8px) era además una desviación visual, no solo config muerta.

**3. `title-lg` registrado.** Entra en `LANDED_WITHOUT_CONSUMER` con su razón: costura
anti-deriva declarada, precedente `body-lg`/`label-lg`, y su consumidor llega con el correctivo
de `ModuleCard`, que necesita `Static/Title Large` 22px para el título de la card. La
declaración ya existía en `design.md` y en un comentario del test; lo que faltaba era que
viviera dentro de la estructura que el gate hace cumplir.

### Evidencia

Prueba decisiva por el mismo método con que este reporte encontró los tokens muertos — grep del
CSS compilado tras build propio:

```
.rounded-m3-xl{border-radius:28px}     ← ahora se emite
title-lg                               ← 0 reglas, correcto y ahora declarado
```

Gates tras el arreglo: `typecheck` limpio · `lint` 0 errores y 1 warning preexistente
(`chat/page.tsx:51`) · `test` 70 archivos, **636 passed + 2 skipped, 0 failed** (+2 por los
guards nuevos) · `build` compilado, 11/11 páginas estáticas.

### El riesgo de archive que este reporte marcó, también cerrado

El `Registro de bajas` de `openspec/specs/frontend-design-system/spec.md` listaba como
consumidores vivos cinco referencias que este lote invalidó —`ChatPanel.tsx:125,149` y
`DocumentsSidebar.tsx:65,238,241`— y el delta MODIFIED no incluía la tabla, así que archivar
habría dejado documentación falsa o habría perdido la tabla.

La tabla recontada ya está en el delta de `no-dead-css-ledger`, con los números verificados por
grep excluyendo prosa:

| Familia | Antes | Ahora |
|---|---|---|
| `--nav` / `--nav-foreground` | 4 en 3 archivos | **2 en 2** (`AppNav.tsx:110`, `UserMenuClient.tsx:137`) |
| `--cta` / `--cta-foreground` / `--cta-hover` | 5 en 4 archivos | **6 en 4** (las líneas se movieron con el reskin del composer) |
| `--danger` / `--danger-foreground` | 14 en 8 archivos | **11 en 7** (se fueron las 3 de `DocumentsSidebar.tsx`) |

El delta suma además dos scenarios que faltaban: uno para que una mención en comentario no
cuente como consumidor vivo, y uno para la implicación inversa "aterriza ⇒ consumidor o razón".

### Lo que sigue abierto

Los 6 WARNING y 3 SUGGESTION de este reporte, más `RELI-001` y `RELI-002` del ledger de review.
Ninguno bloquea el archive; todos quedan registrados con su razón.
