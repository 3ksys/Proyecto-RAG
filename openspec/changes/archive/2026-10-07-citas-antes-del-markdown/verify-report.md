# Verify report — citas-antes-del-markdown

**Veredicto: PASS WITH WARNINGS** (`pass-with-pending`) — 0 CRITICAL, 2 WARNING, 1 SUGGESTION.
Verificación final independiente, carril Chico, solo frontend, modo TDD estricto. Target `dev..fd404283`.
No inicia review, corrección ni mutación.

## Completitud de tareas

| Clúster | Estado |
|---|---|
| 1 Apply (1.1–1.8) | [x] 8/8 |
| 2 Gates y suite (2.1–2.4) | [x] 4/4 |
| 2b Corrección (2b.1–2b.4) | [x] 4/4, RED observado por aserción (rc=1) en `1f294e82` y `9f2faa23` |
| 3.1 Review / 3.2 Mutación | [x] con evidencia en `reviews/ledger.md` (10/10 muertos, 0 sobrevivientes) |
| 3.3 Verify y archive | [ ] lo cierra esta fase y el archive |
| 4 Verificación manual en dev | [ ] abierta, esperada (post-deploy) |

Los sha256 de mutación del ledger (`citations.ts` `f73279773785…`, `MessageBubble.tsx` `03a5793bf46e…`)
coinciden con el árbol en HEAD: la evidencia de mutación cubre el código que se embarca.

## Evidencia de ejecución actual

| Comando | rc | Resultado |
|---|---|---|
| `git diff --stat dev..HEAD -- apps/backend` | — | vacío → sin suite backend |
| `npm run test:coverage` (cwd `C:/…/apps/frontend`, background) | 0 | **203/203 archivos** reportados = 203 en disco; 2179 passed / 2 skipped; 579 s; log sha256 `1d3ca50244330dc1…` |
| Coverage | — | statements 94.03%, branches 88.84%, functions 93.76%, lines 95.48% (gate 80%) |
| `npm run lint` | 0 | sin warnings |
| `npm run typecheck` | 0 | — |
| `npm run typecheck:e2e` | 0 | — |
| `task ci:validate` | 0 | metrics health OK; citas: ninguna nueva sin resolver |

## Matriz de cumplimiento (delta `specs/chat-query/spec.md`)

1 requirement MODIFIED (`render-answer-y-sources-como-citaciones`), 15 escenarios. Las **23 citas únicas**
`test_*` del delta resuelven a un test definido (`it`, `it.each`, `test`, `test.each`); los cinco `it.each`
(`…_in_every_markdown_context`, `…_bold_numbered_list`, `…_next_to_an_unresolved_marker_…`,
`…_renders_as_text`, `…_inside_code_renders_verbatim`) están en
`MessageBubble-citations-before-markdown.test.tsx` y corrieron verdes en la suite completa. Ningún `.skip`/`.only`.
Cero citas colgantes nuevas.

## Review

`reviews/ledger.md`: RELIABILITY-001 (CRITICAL) fixed `1f294e82`; RELIABILITY-002 (WARNING) fixed `9f2faa23`;
validador acotado **approve**, 0 filas SCOPED, sobre `bc889a5d..455f9f7c`.

## Hallazgos

- **WARNING** — No existe receipt nativo: no hay lineage en `gentle-ai/review-transactions/v1/` ni topics
  `sdd/citas-antes-del-markdown/review/*`. El ledger es espejo no autoritativo; ningún gate pre-PR puede
  validarlo.
- **WARNING** — Verificación manual en dev (4.1, 4.2) pendiente; es post-deploy.
- **SUGGESTION** — El delta conserva 8 marcadores **"a crear"** (líneas 200, 207, 216, 224, 232, 243, 253,
  261) sobre tests que ya existen y pasan. Quitarlos al archivar.
