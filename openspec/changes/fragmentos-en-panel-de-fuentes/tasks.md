# Tasks: fragmentos-en-panel-de-fuentes

**Carril**: Medio (contrato que cruza backend y frontend, 5 deltas; sin migración, sin auth ni RLS).
Sin `proposal` ni `design`: el diseño vive en `specs/` y `exploration.md`, más las resoluciones del
orquestador de abajo. **Modo TDD estricto**: cada unidad lleva su RED **observado** antes del GREEN.
Backend: `uv run pytest ... -m "not memory" --no-cov` desde `apps/backend`, con `KB_REQUIRE_INTEGRATION=1`.
Frontend: `npm run test -- ...` y `npm run typecheck` desde `apps/frontend` (unidad en **mayúscula** en el cwd).

> **Nota de tamaño — desviación declarada.** Excede las 530 palabras del skill por la misma razón que
> los `tasks.md` archivados: `openspec/config.yaml` §rules.tasks exige fases, numeración y
> dependencias explícitas, y cada test citado por los deltas tiene que tener su tarea.

**Set dirigido transversal — va SIEMPRE en toda corrida de frontend** (`$GUARDS`):
`token-ledger token-contrast text-field no-light-mode-tokens no-viewport-height-in-app-shell-pages
no-app-shell-page-gutter native-control-themed-background`.

**Docker**: `docker version` (nunca los puertos) antes de la unidad B2 y del clúster 2. Solo B2
tiene tests de integración nuevos; las unidades que lo necesitan llevan **[docker]**.

**Resoluciones del orquestador (normativas para apply):**
- Chip con panel: `<button type="button" aria-label="Ver fragmento {n} en Fuentes">`. Sin panel: badge inerte (`<span>`, sin rol de botón, sin `tabIndex`).
- Toggle en **todo** fragmento con `text` (determinístico, sin medir desborde): "Ver más"/"Ver menos", `aria-expanded`, `aria-controls` al id del contenedor del texto.
- Texto del fragmento como nodo de texto de React: nunca `dangerouslySetInnerHTML`, nunca markdown.
- `frontend-auth` sin delta, pero `types/api.ts` MUST nombrar `text?: string` en `QuerySource`.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **750 – 1.000** autoradas (los tests son ~60%) |
| 400-line budget risk | **High** |
| Chained PRs recommended | No |
| Suggested split | Un solo PR |
| Delivery strategy | single-pr, `size:exception` aceptado por el usuario si hace falta |
| Chain strategy | **size-exception** (preferencia vigente: un PR por cambio, nunca encadenado) |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

**De dónde sale el número**: `generator.py` (~3) y tests de generator (~60); tests de `/query` y
persistencia (~150); `types/api.ts` + `citations.ts` (~15) y sus tests (~40); `SourceGroupList.tsx`
(~90) y tests (~180); `MessageBubble.tsx` (~30) y tests (~60); `SourcesDrawer.tsx` + `ChatPanel.tsx`
(~50) y tests (~150); e2e y fixture (~20).

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| B1 | El generator cita con `text` | PR 1 | `uv run pytest tests/unit/rag/test_generator_node.py -m "not memory" --no-cov` | N/A: nodo puro con `LLMPort` falso | Revertir `generator.py:96` |
| B2 | `/query` y el turno persistido llevan `text` tal cual | PR 1 | `uv run pytest tests/unit/test_query_router_conversation.py tests/integration/test_query_persists_turn.py tests/unit/test_conversation_repository_port.py -m "not memory" --no-cov` | [docker] Postgres de testcontainers, lectura real del detalle | Borrar los tests nuevos (sin código de producción) |
| T1 | `QuerySource.text?` y `groupSources` lo conserva | PR 1 | `npm run test -- citation-helpers render-answer-citations $GUARDS` + `npm run typecheck` | N/A: puro | Revertir `types/api.ts` y `lib/citations.ts` |
| S1 | Tarjeta con fragmentos, toggle, fallback, sin enlace | PR 1 | `npm run test -- SourceGroupList MessageBubble $GUARDS` | N/A: jsdom | Revertir `SourceGroupList.tsx` |
| C1 | Chip `<button>`/badge inerte, sin `href` | PR 1 | `npm run test -- MessageBubble $GUARDS` | N/A: jsdom | Revertir `CitationChip` en `MessageBubble.tsx` |
| D1 | El chip abre el panel en su grupo; foco de ida y vuelta | PR 1 | `npm run test -- SourcesDrawer ChatPanel MessageBubble $GUARDS` | N/A: jsdom + `fetch` espiado | Revertir `SourcesDrawer.tsx` y el wiring de `ChatPanel.tsx` |
| E1 | e2e del analyst sin enlace y con texto | PR 1 | `npx playwright test analyst-flow` | Playwright con mock OIDC + mock backend | Revertir `analyst-flow.spec.ts` y `mock-backend.ts` |

**Paralelismo.** Backend (B1-B2) y frontend (T1-E1) no comparten archivos, pero cada lado queda
por debajo del piso de ~4 unidades: **un solo escritor, secuencial**. Dentro del frontend la
dependencia es estricta: T1 → S1 → C1 → D1 → E1.

---

## Clúster 1 — Apply  *(un batch, 7 unidades; techo ~250k)*

**Corte de emergencia**: si el batch se acerca al techo, cortar después de S1 (4 unidades) y seguir
C1-E1 en un segundo batch (3 unidades, por debajo del piso, aceptado porque es bloqueante).
**Checkpoint del orquestador al cerrar.**

**Unidad B1 — generator** (`rag-graph §generator-grounding-estricto-cita-fuentes`, `§ragstate-typeddict-…`)
- [ ] 1.1 RED `tests/unit/rag/test_generator_node.py`: cuerpo de `test_generator_returns_answer_and_sources` (`:87`, igualdad exacta con `text`)
      y de `test_generator_sources_include_source_url_and_chunk_index` (`:132`, 3 chunks, claves y orden).
- [ ] 1.2 RED nuevos: `test_generator_source_text_is_exactly_the_chunk_text_sent_to_the_model` (saltos, espacios
      finales, acentos; captura del user message) y `test_generator_sources_carry_no_internal_ids_or_path_metadata`
      (`chunk_id`/`collection_id`/`source_id` no vacíos; conjunto de claves exacto; ningún valor igual a un id).
- [ ] 1.3 GREEN `rag/nodes/generator.py:96`: `{"source_url", "chunk_index", "text": c.text}` de la **misma**
      `c` que entra al prompt (`:80`). Docstring del nodo y comentario de `sources` en `rag/state.py`.
      *Commit*: `feat(rag): las citas llevan el texto del fragmento que vio el modelo`

**Unidad B2 — `/query` y persistencia** (`query-answering §las-citas-transportan-…`) [docker]
- [ ] 1.4 `test_post_query_returns_fragment_text_in_sources` en `tests/unit/test_query_router_conversation.py`
      (grafo falso; sin Docker). Nace verde: el schema es `list[dict]`. Rojo por mutación en 2.3.
- [ ] 1.5 [docker] `tests/integration/test_query_persists_turn.py`: `test_turn_sources_persist_fragment_text_verbatim`
      (multilínea + acentos; detalle releído idéntico), `test_persisted_sources_carry_no_internal_ids`,
      `test_a_legacy_turn_without_fragment_text_reads_back_unchanged` (fila insertada sin `text`; 200 y `sources` intacto).
      Nacen verdes (jsonb opaco); rojo por mutación en 2.3. Si 1.5 sale rojo, es un hallazgo: parar y reportar.
- [ ] 1.6 Pin sin edición, en el set dirigido: `test_list_turns_sql_nulls_every_content_column_of_a_hidden_turn_in_sql`
      (`test_conversation_repository_port.py:879`), [docker] `test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read`
      (`test_conversation_endpoints.py:3145`), `test_shared_conversation_hides_turns_after_recipient_level_change`
      (`test_conversation_sharing.py:2097`). *Commit*: `test(query): el texto del fragmento persiste tal cual y sin ids`

**Unidad T1 — tipo y agrupación** (`chat-query §query-source-transporta-…`)
- [ ] 1.7 RED `tests/unit/citation-helpers.test.ts`: `test_group_sources_preserves_fragment_text_per_chunk` (MUST fallar
      si `groupSources` re-proyecta a `{source_url, chunk_index}`, `lib/citations.ts:191`) y
      `test_group_sources_keeps_text_absent_for_legacy_chunks` (`"text" in chunk === false`, no `""`).
- [ ] 1.8 GREEN `types/api.ts:112-115` (`text?: string`) y `lib/citations.ts`: conservar el objeto del fragmento
      (spread o `text` condicional), sin tocar dedup ni numeración. `npm run typecheck` verde con y sin `text`.

**Unidad S1 — tarjeta** (`support-agent-answer-experience §el-panel-muestra-…`, `§source-drawer-card-…`, `§panel-de-fuentes-…`; `chat-query §render-answer-…`)
- [ ] 1.9 RED `tests/unit/SourceGroupList.test.tsx`: `test_source_group_lists_each_fragment_text_clamped_to_three_lines`,
      `test_fragment_toggle_expands_and_collapses_with_aria_expanded` (Tab + Enter), `test_fragment_toggles_are_independent`,
      `test_fragment_without_text_shows_the_legacy_fallback_copy` (copy exacto, cero "Ver más"),
      `test_fragment_text_renders_as_plain_text` (sin `<strong>`/`<b>`). Agregar al archivo la aserción de "no es `<a>`, sin `href`/`target`".
- [ ] 1.10 RED cuerpo modificado de `test_source_drawer_card_shows_solid_state_on_hover_or_focus` (`:112`): fixture con
      `text`; el foco va a "Ver más" (`user.tab()`), la card **no** tiene foco ni `tabIndex >= 0`.
- [ ] 1.11 RED `tests/unit/MessageBubble.test.tsx:46` (`test_message_bubble_renders_one_citation_per_source`): invertir
      `toHaveAttribute("href", …)` a "ninguna tarjeta es `<a>` ni tiene `href`/`target`" (ver Contradicciones).
- [ ] 1.12 GREEN `components/molecules/SourceGroupList.tsx`: `<div>` en lugar de `<a>` (`:67-71`), quitar `ExternalLink`
      (`:41`, `:107`); estado sólido por hover o `onFocus`/`onBlur` dentro de la card; lista de fragmentos con
      `line-clamp-3`, toggle por fragmento (estado por índice), fallback "Texto no disponible para respuestas anteriores".
      Docstring `:16-17`. *Commit*: `feat(chat): el panel de fuentes muestra el texto de cada fragmento`

**Unidad C1 — chip** (`chat-query §render-answer-y-sources-como-citaciones`)
- [ ] 1.13 RED `MessageBubble.test.tsx`: cuerpo de `test_citation_chip_is_a_secondary_badge_and_answer_has_no_card`
      (`:240-250`, `<button>` sin `href`/`target`, `aria-label` con `n`) y nuevo `test_citation_chip_is_inert_without_a_sources_panel`.
- [ ] 1.14 GREEN `MessageBubble.tsx:66-79`: `CitationChip` recibe `onOpen?: (n) => void`; `onOpenSources?: (group?: number) => void`
      (el pill sigue llamando sin argumento). Header `:16-35`.

**Unidad D1 — chip → panel** (`support-agent-answer-experience §la-cita-inline-abre-el-panel-en-su-grupo`, `§panel-de-fuentes-…`)
- [ ] 1.15 RED `tests/unit/SourcesDrawer.test.tsx`: `test_sources_drawer_title_uses_headline_sm_display`,
      `test_sources_drawer_items_have_outline_border_and_fragment_count`, `test_sources_drawer_items_are_not_links`
      (los dos primeros pueden nacer verdes: pin, rojo por mutación en 2.5).
- [ ] 1.16 RED `tests/unit/ChatPanel.test.tsx`: `test_citation_chip_opens_sources_drawer_focused_on_its_group` (`scrollIntoView`
      espiado sobre el grupo 2, foco dentro, `fetch` sin llamadas), `test_closing_drawer_opened_from_a_chip_returns_focus_to_that_chip`,
      `test_no_citation_surface_links_to_a_source_url` (recorrer todo `[href]`).
- [ ] 1.17 GREEN `SourcesDrawer.tsx`: prop `focusGroup?: number`; en `onOpenAutoFocus` guardar el disparador y, con
      `focusGroup`, `preventDefault` + `scrollIntoView` + foco al grupo (`tabIndex={-1}`, fuera del orden de tabulación).
      Clase display del título si falta. `ChatPanel.tsx:1151`: guardar `{messageId, group}`.
      *Commit*: `feat(chat): la cita inline abre el panel en su fuente y ya no enlaza al archivo`

**Unidad E1 — e2e** (`frontend-e2e §flujo-oidc-completo-analyst`, `chat-query §e2e-flujo-chat-completo-analyst`)
- [ ] 1.18 `tests/e2e/fixtures/mock-backend.ts:54,62` y fixture inline `analyst-flow.spec.ts:34`: agregar `text`.
- [ ] 1.19 `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`: reemplazar `getByRole("link")` (`:88`)
      por `teoria-musical.pdf` + `1 fragmento` + el texto, y `link` con ese nombre `toHaveCount(0)`. *Commit*: `test(e2e): la fuente se ve como texto, no como enlace`

## Clúster 2 — Gates, suite completa, review y mutación  *(último, contra el código que se embarca)* [docker]

- [ ] 2.1 `docker version`, `KB_REQUIRE_INTEGRATION=1`. Gates estáticos verbatim del CI: `ruff check`, `ruff format --check`,
      `mypy`, import-linter, `npm run lint`, `npm run typecheck`.
- [ ] 2.2 **Suite completa UNA vez**: backend `--no-cov` partido por lista ordenada de archivos, con
      `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py` y `test_json_time_ceiling.py` aparte, sin pipear.
      Frontend sin coverage, nunca en paralelo con el backend; contar archivos con aserciones. Playwright completo.
- [ ] 2.3 Review 4R (exposición de datos: texto persistido y copiado al compartir) **antes** de mutar.
- [ ] 2.4 Mutación backend (obligatoria): `"text": c.text.strip()`; `c.text[:200]`; quitar la clave `text`;
      `text` de `chunks[0]` para todas; agregar `"chunk_id": c.chunk_id`; agregar `"collection_id"`; prompt con
      `c.text.strip()` y `sources` sin; proyectar `sources` a `{source_url, chunk_index}` en el router/use case
      antes de responder y antes de persistir (mata 1.4 y 1.5).
- [ ] 2.5 Mutación frontend (obligatoria): `groupSources` re-proyecta sin `text`; `text: c.text ?? ""`; card vuelve
      a `<a href>`; chip con `href`; solo `target="_blank"`; copy del fallback alterado; fallback con `text === ""`
      en vez de ausente; toggle visible en el fallback; `aria-expanded` fijo en `"false"`; un solo booleano para
      todos los fragmentos; texto por `dangerouslySetInnerHTML`; chip llama `onOpenSources()` sin `n`; `n - 1`;
      `onCloseAutoFocus` sin devolver el foco; chip `<button>` sin panel; título sin la clase display; borde sin Outline.
- [ ] 2.6 Higiene: backup re-tomado inmediatamente antes de cada ronda, hash antes y después; revertir con `cp`;
      muerte por **aserción** (pytest `rc == 1`; vitest: el test nombrado en rojo, no compilación).
- [ ] 2.7 `task ci:validate`. Commits convencionales en español, sin atribución de IA. Push, PR y merge son del usuario.

## Para el archive — prosa no normativa y citas (ajuste a mano)

- [ ] 3.1 `openspec/specs/chat-query/spec.md` "Nota de testing" (`:113-115`, "tarjeta enlazada").
- [ ] 3.2 `openspec/specs/frontend-e2e/spec.md` "Nota de testing" (`:90`) y "Nota de reconciliacion" (`:493-499`, fixture "no inventa campos").
- [ ] 3.3 Grepear en los specs principales el par congelado `{source_url, chunk_index}` y "enlace" de fuentes
      (lista de la exploración: `query-answering:744-749`, `chat-query:422`, entre otras) y re-grepear citas por línea.

## Contradicciones con los specs (para el orquestador)

- El escenario "tarjeta … que no es enlace" cita `SourceGroupList.test.tsx` "la aserción de `<a target=_blank>` se invierte",
  pero ese archivo **no** tiene esa aserción: la de `href` vive en `MessageBubble.test.tsx:46`
  (`test_message_bubble_renders_one_citation_per_source`, no citado). Ambas se tocan (1.9 y 1.11).
- `test_source_drawer_card_shows_solid_state_on_hover_or_focus` hoy afirma `expect(card).toHaveFocus()` (`:132`): el delta lo prohíbe; 1.10.
