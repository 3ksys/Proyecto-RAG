# Tasks: citas-antes-del-markdown

**Carril**: Chico (sin migración, sin capability nueva, sin auth/RLS; solo frontend). Sin `proposal` ni
`design`: el diseño viene RESUELTO en el brief del orquestador del 2026-10-07 y está fijado en
`specs/chat-query/spec.md` (MODIFIED `render-answer-y-sources-como-citaciones`, copia entera).
**Modo TDD estricto**: cada unidad lleva su RED **observado** (fallo por aserción, nunca por
colección/sintaxis) antes del GREEN. Frontend: `npx vitest run <archivos>` desde `apps/frontend` (cwd con
`C:/` en MAYÚSCULA).

**Contradicción con el brief (resuelta en el spec):** el brief pedía delimitadores del área de uso privado
(U+E000/U+E001). Medido con `remark-parse` + `remark-gfm` del propio repo: un carácter de uso privado NO es
puntuación para CommonMark, así que `_importante_` pegado a un token deja de ser énfasis
(`_italica_\uE0001\uE001` → texto plano), cuando con el marcador original (`[`…`]`, puntuación) sí lo era.
Se usan **U+2E00 / U+2E01** (categoría `Po`, sin significado markdown): el énfasis contiguo se interpreta
igual que con el marcador original.

**Decisión fijada por test:** un token dentro de código (en línea o bloque) se renderiza como chip. Hoy el
código en línea ya lo hacía (la recursión de `p` entra en `code`); el bloque de nivel superior no, porque
`pre` no inyectaba. Ahora `pre` inyecta.

**Set transversal frontend** (`$FE_GUARDS`): `tests/unit/token-ledger.test.ts`,
`tests/unit/components/text-field.test.tsx`, `tests/unit/token-contrast.test.ts`,
`tests/unit/no-light-mode-tokens.test.ts`, `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
**Set de citas** (`$CITES`): `tests/unit/render-answer-citations.test.ts`,
`tests/unit/MessageBubble-citations.test.tsx`, `tests/unit/MessageBubble-citations-before-markdown.test.tsx`,
`tests/unit/MessageBubble.test.tsx`, `tests/unit/MessageBubble-markdown.test.tsx`,
`tests/unit/ChatPanel.test.tsx`, `tests/unit/SourcesDrawer.test.tsx`.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **200 – 300** autoradas (tests ~65%) |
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
| A | Tokenizar antes del markdown | `npx vitest run $CITES $FE_GUARDS` | N/A: render RTL de un componente puro | Revertir `MessageBubble.tsx` y los helpers de `lib/citations.ts` |
| B | Token en todo elemento, incluido `pre` | igual que A | N/A | Revertir el `pre` del mapa `components` |
| C | Robustez y reglas previas | igual que A | N/A | Revertir la validación de `n` |
| D | Persistido en `ChatPanel` + prosa | igual que A; grep sin `head` | N/A | Revertir el test |

**Paralelismo**: un escritor, secuencial (A, B, C, D). Todas tocan `MessageBubble.tsx`.

---

## Clúster 1 — Apply  *(un batch, 4 unidades)*

**Unidad A — tokenizar antes del markdown**
- [x] 1.1 RED `MessageBubble-citations-before-markdown.test.tsx`:
      `test_drive_filenames_with_underscore_pairs_become_chips_in_a_bold_numbered_list` (`it.each` corchetes /
      paréntesis): chips 1 y 2 en cada `li`, `strong` intacto, sin `[source:`/`(source:`, sin `em`, sin `Tekiio`.
      MUST fallar por aserción contra el código actual.
- [x] 1.2 GREEN `lib/citations.ts`: `tokenizeCitations(answer, sources)` (segmentos → texto con token
      `U+2E00 n U+2E01`; los `text` byte a byte) y `splitCitationTokens(text, groupCount)`.
      `MessageBubble.tsx`: react-markdown recibe el texto tokenizado; `injectCitations` reemplaza tokens.
      Se conserva el atajo de un solo texto sin tokens.
      *Commit*: `fix(chat): las citas se resuelven antes de interpretar el markdown`

**Unidad B — el token en cualquier elemento**
- [x] 1.3 RED `test_citation_token_becomes_a_chip_in_every_markdown_context` (`it.each`: título, celda, texto
      de enlace, negrita, itálica, cita `>`, código en línea, bloque de código). RED esperado en el bloque de
      código (`pre` no inyecta).
- [x] 1.4 GREEN: `pre` pasa a `cite(...)`. *Commit*: `fix(chat): un token de cita en un bloque de código es chip`

**Unidad C — robustez y reglas previas**
- [x] 1.5 `test_real_emphasis_next_to_a_citation_still_renders_as_markdown`,
      `test_stray_delimiter_or_foreign_token_renders_as_text` (`it.each`),
      `test_unresolved_markers_keep_their_rule_before_markdown`. RED esperado en el token ajeno (fuera de rango).
- [x] 1.6 GREEN: un token cuyo `n` no está en `1..grupos` queda como texto.
      *Commit*: `fix(chat): un token de cita ajeno queda como texto`

**Unidad D — persistido y prosa**
- [x] 1.7 `ChatPanel.test.tsx`: `test_persisted_turn_with_drive_filenames_opens_the_right_group`.
- [x] 1.8 Docstrings de `MessageBubble.tsx` y `lib/citations.ts`; grepear, **sin `head`**, cada test nombrado en
      el delta contra el código (patrón con `it`, `it.each`, `test`, `test.each`).

## Clúster 2 — Gates y suite

- [x] 2.1 Frontend, verbatim de `.gitlab/ci/`: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`;
      `$CITES` + `$FE_GUARDS` dirigidos.
- [x] 2.2 **Suite frontend UNA vez**, `npm run test:coverage` en background desde cwd `C:/…`. Contar archivos que
      reportaron contra los archivos en disco, no solo el exit code.
- [x] 2.3 Backend sin tocar: `git diff --stat dev..HEAD -- apps/backend` vacío → sin suite backend.
- [x] 2.4 `task ci:validate`.

## Clúster 2b — Corrección del review (una transacción, ledger en `reviews/ledger.md`)

- [x] 2b.1 RELIABILITY-001 (CRITICAL): RED `test_emphasis_next_to_an_unresolved_marker_still_renders_as_markdown`
      (`it.each` negrita / itálica) contra `3a380244`: `strong`/`em` `expected null not to be null`, rc=1.
      GREEN: el corchete no resuelto deja un token no resuelto (`⸀u{k}⸁`) con tabla lateral del texto
      original; en la prosa se renderiza como nada. *Commit*: `1f294e82`.
- [x] 2b.2 RELIABILITY-002 (WARNING): RED `test_unresolved_marker_inside_code_renders_verbatim` (`it.each`
      bloque cercado / indentado / código en línea) contra `1f294e82`: `expected 'firmado 1\npendiente \n' to
      contain 'pendiente [source: ghost.pdf]'`, rc=1. GREEN: dentro de un elemento `code` el token no resuelto
      es el texto original. *Commit*: `9f2faa23`.
- [x] 2b.3 Spec delta: regla del token no resuelto y sus dos escenarios.
- [x] 2b.4 Gates: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e` rc=0; dirigido (consumidores +
      `$FE_GUARDS`) 31/31 archivos, 411 passed / 2 skipped; `task ci:validate`.

## Clúster 3 — Orquestador (después de apply)

- [x] 3.1 Review: 1 lente `review-reliability`. Si hay corrección, exactamente un validador acotado del delta.
- [x] 3.2 Mutación (backup re-tomado antes de cada ronda, hash antes y después, revertir con `cp`):
      - M1: tokenizar DESPUÉS del markdown (react-markdown recibe `answer` crudo) → MUST morir
        `…_become_chips_in_a_bold_numbered_list` en las dos filas.
      - M2: quitar el mapeo token → chip en `injectCitations` → MUST morir `…_in_every_markdown_context`.
      - M3: romper la regla del no resuelto (un paréntesis no resuelto se descarta) → MUST morir
        `…_keep_their_rule_before_markdown`.
      - M4: índice del chip corrido en uno (`n + 1`) → MUST morir `…_bold_numbered_list` y
        `…_opens_the_right_group`.
      - M5: delimitadores de uso privado (U+E000/U+E001) → MUST morir
        `…_still_renders_as_markdown`.
      - M6: aceptar cualquier `n` del token → MUST morir `…_renders_as_text` (fila del token ajeno).
      - M7: `pre` sin inyectar → MUST morir `…_in_every_markdown_context` (fila del bloque de código).
      - M8: borrar los marcadores no resueltos antes del markdown (`tokenizeCitations` devuelve `""` para el
        segmento `unresolved`) → MUST morir `…_next_to_an_unresolved_marker_still_renders_as_markdown` en
        las dos filas.
      - M9: el token no resuelto dentro de código se renderiza como nada (`verbatim` ignorado en
        `splitCitationTokens`) → MUST morir `…_inside_code_renders_verbatim` en las tres filas.
- [x] 3.3 Verify y archive. Commits convencionales en español, sin atribución de IA. Push/PR/merge son del
      usuario.

## Clúster 4 — Verificación manual post-deploy (dev)

- [ ] 4.1 Preguntar en dev "Listame las ultimas propuestas comerciales": cada fuente citada se ve como chip, sin
      texto crudo `[source:` ni fragmentos en itálica, y cada chip abre el panel en el documento correcto.
- [ ] 4.2 Reabrir esa conversación: mismo render.
