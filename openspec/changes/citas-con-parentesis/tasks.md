# Tasks: citas-con-parentesis

**Carril**: Chico (sin migración, sin capability nueva, sin auth/RLS). Sin `proposal` ni `design`: el
diseño viene del brief del orquestador del 2026-10-07 y está fijado en `specs/` (2 deltas:
`rag-graph` MODIFIED, `chat-query` ADDED).
**Modo TDD estricto**: cada unidad lleva su RED **observado** (fallo por aserción, `rc == 1`, nunca por
colección/sintaxis) antes del GREEN. Backend: `uv run pytest <archivos> -m "not memory" --no-cov` desde
`apps/backend`. Frontend: `npx vitest run <archivos>` desde `apps/frontend` (cwd con `C:/` en MAYÚSCULA).

**Fuera de alcance**: el contexto del `validator` (`validator.py:101`, `(source: …)`): su salida es un
tool call que no se renderiza con citas. Corchetes con `fuente` (`[fuente: X]`): el brief congela los
corchetes tal como están.

**Set transversal backend** (`$GUARDS`): `tests/unit/test_otel_purity.py` y `uv run lint-imports`.
**Set transversal frontend** (`$FE_GUARDS`): `tests/unit/token-ledger.test.ts`,
`tests/unit/components/text-field.test.tsx`, `tests/unit/token-contrast.test.ts`,
`tests/unit/no-light-mode-tokens.test.ts`, `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **150 – 250** autoradas (tests ~70%) |
| 400-line budget risk | **Low** |
| Chained PRs recommended | No |
| Delivery strategy | single-pr |
| Chain strategy | none |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: none
400-line budget risk: Low

### Suggested Work Units

| Unit | Goal | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| A | Prompt y contexto con `[source: X]` | `uv run pytest tests/unit/rag/test_generator_node.py tests/unit/rag/ $GUARDS -m "not memory" --no-cov` | N/A: `LLMPort` mock que captura argumentos | Revertir `generator.py` |
| B | Red de paréntesis resueltos | `npx vitest run tests/unit/render-answer-citations.test.ts tests/unit/MessageBubble-citations.test.tsx tests/unit/MessageBubble.test.tsx tests/unit/MessageBubble-markdown.test.tsx tests/unit/ChatPanel.test.tsx $FE_GUARDS` | N/A: función pura + render RTL | Revertir `lib/citations.ts` |
| C | `X` vacío nunca resuelve | igual que B | N/A | Revertir `resolveSourceIndex` |
| D | Prosa y citas | grep sin `head` (1.7) | N/A | Revertir prosa |

**Paralelismo**: un escritor, secuencial (A, B, C, D). B y C tocan el mismo archivo.

---

## Clúster 1 — Apply  *(un batch, 4 unidades)*

**Unidad A — el generator nombra el marcador** (`rag-graph`)
- [x] 1.1 RED `tests/unit/rag/test_generator_node.py`: `test_system_prompt_states_the_exact_citation_marker_the_frontend_parses`
      (system contiene `[source: `; no contiene `(fuente:` ni `(source:`) y
      `test_context_labels_each_chunk_with_the_literal_citation_marker` (user message contiene
      `[source: Copia_de_PRIMERO_PASOS_TEKIIO.pdf]` y `[source: /docs/b]`; sin `(fuente:`). Ambos MUST fallar por aserción.
- [x] 1.2 GREEN `generator.py:29-35` (prompt) y `:81-83` (rótulo `[{i}] [source: {c.source_url}]`). Los 7 tests
      existentes MUST seguir verdes sin tocar sus aserciones (`SOLO`, `NUNCA inventes`, texto literal en el user message).
      Actualizar el docstring de cabecera (`:11-13`) y la del test (`:6-8`) para nombrar el marcador.
      *Commit*: `fix(rag): el generator cita con el marcador que parsea el chat`

**Unidad B — red de paréntesis** (`chat-query`)
- [x] 1.3 RED `render-answer-citations.test.ts`: `test_parses_the_exact_marker_the_generator_is_told_to_emit` (nace
      verde: es el contrato; registrarlo), `test_parenthesized_marker_that_resolves_becomes_a_cite` (`it.each` sobre
      `source`/`source_url`/`fuente`), `test_unresolved_parenthesized_marker_stays_as_plain_text`,
      `test_parenthesized_marker_with_balanced_parentheses_in_the_name`. `MessageBubble-citations.test.tsx`:
      `test_persisted_answer_with_parenthesized_source_renders_a_chip`.
- [x] 1.4 GREEN `lib/citations.ts`: segundo patrón para paréntesis cuyo no-resuelto se emite como `text` con el
      marcador original intacto; el de corchetes queda idéntico. Actualizar docstrings (`:75-81`, `:113-125`) y la
      cabecera del test (`:5-17`). Los 10 tests existentes de `render-answer-citations.test.ts` MUST pasar sin cambios.
      *Commit*: `fix(chat): las citas entre paréntesis resueltas se vuelven chip`

**Unidad C — `X` vacío** (`chat-query`)
- [x] 1.5 RED `test_empty_marker_value_never_resolves` (`it.each`: `[source: ]`, `[source:    ]`, `(source: )`). RED
      esperado en los corchetes (hoy `"".includes` resuelve al grupo 1).
- [x] 1.6 GREEN en `resolveSourceIndex`. *Commit*: `fix(chat): una cita con valor vacío no resuelve`

**Unidad D — prosa y citas**
- [x] 1.7 Re-grepear, **sin `head`**, en `openspec/specs/` y en estos deltas: `Cita la fuente`, `(fuente:`, y las citas por
      línea a `generator.py` y `lib/citations.ts`. Corregir las corridas. Grepear cada test nombrado en los deltas
      contra el código (patrón con `it`, `it.each`, `test`, `test.each`).

## Clúster 2 — Gates, suite, review, mutación  *(último, contra el código que se embarca)* [docker]

- [x] 2.1 `docker version`; `KB_REQUIRE_INTEGRATION=1`. Backend, verbatim de `.gitlab/ci/lint.yml`: `uv run ruff check .`,
      `uv run ruff format --check .`, `uv run mypy src`, `uv run lint-imports`.
- [x] 2.2 Frontend, verbatim de `.gitlab/ci/lint.yml`/`test.yml`: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`;
      `$FE_GUARDS` dirigidos.
- [x] 2.3 **Suite backend UNA vez**, `--no-cov`, `-m "not memory"`, partida por lista ordenada de archivos, con
      `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py` y `test_json_time_ceiling.py` aparte; sin pipear.
- [x] 2.4 **Suite frontend UNA vez**, `npm run test:coverage` en background desde cwd `C:/…`, **nunca en paralelo con 2.3**.
      Contar archivos que reportaron aserciones contra el total, no solo el exit code.
- [x] 2.5 Review (orquestador): 1 lente `review-reliability` **antes** de mutar. Un WARNING (RELIABILITY-001:
      un acierto laxo de un grupo anterior le ganaba a un título exacto posterior), corregido en `134d429a` con RED
      observado (`test_exact_title_match_beats_an_earlier_substring_match`, rc=1, n 1≠2). Espejo: `reviews/ledger.md`.
- [x] 2.6 Mutación (orquestador). Backup re-tomado antes de cada ronda, hash antes y después, revertir con `cp`:
      - M1: prompt sin el literal `[source: ` → MUST morir `…_frontend_parses`.
      - M2: rótulo de contexto vuelve a `(fuente: …)` → MUST morir `…_literal_citation_marker`.
      - M3: paréntesis no resuelto se descarta en vez de quedar como texto → MUST morir `…_stays_as_plain_text`.
      - M4: quitar `fuente` del patrón de paréntesis → MUST morir `…_resolves_becomes_a_cite[fuente]`.
      - M5: quitar la guarda de `X` vacío → MUST morir `…_never_resolves` en las tres filas.
      - M6: paréntesis sin anidamiento (`[^)]*`) → MUST morir `…_balanced_parentheses_in_the_name`.
      - M7: colapsar las tres pasadas de `resolveSourceIndex` en un solo `||` por grupo → MUST morir
        `…_exact_title_match_beats_an_earlier_substring_match` en las dos filas.
      **Resultado (contra `134d429a`): 7 de 7 muertos, cero equivalentes.** Cada uno por aserción (rc=1, sin error de
      colección), aplicado verificado por sha256 + conteo del patrón, revertido con copia y sha256 igual al original.
      M1 y M2 mataron solo su test en `test_generator_node.py` (1 failed / 11 passed). M3-M7 en vitest: los 2 archivos
      reportaron (1 failed | 1 passed); M3 → `…_stays_as_plain_text`; M4 → `…_becomes_a_cite [fuente]`; M5 → las tres
      filas de `…_never_resolves`, incluida `(source: )`; M6 → `…_balanced_parentheses_in_the_name`; M7 → las dos filas
      de `…_exact_title_match_beats_an_earlier_substring_match`.
- [ ] 2.7 Verify, `task ci:validate`, archive. Commits convencionales en español, sin atribución de IA. Push/PR/merge son del usuario.

## Clúster 3 — Verificación manual post-deploy (dev)

- [ ] 3.1 Hacer una pregunta en dev: los chips se renderizan y abren el panel de fuentes en su grupo.
- [ ] 3.2 Reabrir una conversación vieja que mostraba `(source: X)`: ahora muestra chips.
