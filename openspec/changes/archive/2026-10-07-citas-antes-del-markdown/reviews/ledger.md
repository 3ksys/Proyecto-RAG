# Ledger congelado — citas-antes-del-markdown

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito por el actor de
> corrección. No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics
> `sdd/citas-antes-del-markdown/review/*` en Engram. Los lineages de este repo nunca pasan de la
> génesis, y un receipt escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar
> contra este archivo.
> Fuente: el brief del orquestador para la transacción de corrección, contrastado con los commits de
> corrección listados abajo.

- Operación: review posterior al apply y anterior a la mutación (tarea 3.1), carril Chico. Target
  `dev..3a380244`.
- Lentes iniciales: **reliability** — una pasada, Opus, effort `high`.
- Hallazgos severos: **uno** (RELIABILITY-001, CRITICAL). La otra fila es WARNING (`info`), corregida
  igual por pedido del orquestador.
- Refuter: ninguno. RELIABILITY-001 quedó **corroborado de forma determinística** por el orquestador,
  ejecutando `mdast-util-from-markdown`: `**firmado [source: ghost.pdf]**` → `strong` (dev), pero
  después del borrado previo al markdown `**firmado **` → texto plano; `_importante_[source: ghost.pdf]x`
  → `emphasis` (dev) contra `_importante_x` → texto. Un hallazgo determinístico no pasa por refuter.
- Transacción de corrección: **una**, de dos unidades de trabajo, cada una con su propio límite de
  rollback:
  1. `1f294e82` — `tokenizeCitations` / `splitCitationTokens` en `apps/frontend/lib/citations.ts` y el
     paso de la tabla lateral en `apps/frontend/components/molecules/MessageBubble.tsx`.
  2. `9f2faa23` — el parámetro `verbatim` de `splitCitationTokens` y la detección de `code` en
     `injectCitations`.
- Validador acotado del fix-delta: **corrió** — veredicto **approve**, **0 filas SCOPED**, una pasada,
  Opus, effort `high`, sobre el delta `bc889a5d..455f9f7c`. El orquestador además corroboró el fix
  ejecutando `mdast-util-from-markdown`: con el token no resuelto, `**firmado ⸀u0⸁**` → `strong` y
  `_importante_⸀u0⸁x` → `emphasis`, igual que en `dev`.

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RELIABILITY-001 | CRITICAL | `tokenizeCitations` (`apps/frontend/lib/citations.ts`) BORRABA del texto crudo los corchetes no resueltos antes del markdown, así que el delimitador de énfasis vecino perdía su vecino de puntuación y dejaba de flanquear: `**firmado [source: ghost.pdf]**` quedaba como texto plano con `**` visibles y `_importante_[source: ghost.pdf]x` perdía la itálica, cuando en `dev` los dos eran énfasis | fixed (`1f294e82`: el corchete no resuelto se reemplaza por un token no resuelto `⸀u{k}⸁`, con los mismos delimitadores de puntuación U+2E00/U+2E01, que referencia una tabla lateral con el texto original; en la prosa se renderiza como nada. RED observado por aserción contra `3a380244`, rc=1: `strong: expected null not to be null` y `em: expected null not to be null` en `test_emphasis_next_to_an_unresolved_marker_still_renders_as_markdown`) |
| RELIABILITY-002 | WARNING (`info`) | Tokenizar sobre la respuesta cruda entera eliminaba en silencio un `[source: X]` no resuelto de un bloque de código cercado o indentado; en `dev` el `pre` de nivel superior mostraba el código tal cual | fixed (`9f2faa23`: dentro de un elemento `code` —en línea o de un bloque— el token no resuelto se renderiza con el texto original del marcador; una cita resuelta en código sigue siendo chip. RED observado por aserción contra `1f294e82`, rc=1, en las tres filas de `test_unresolved_marker_inside_code_renders_verbatim`: `expected 'firmado 1\npendiente \n' to contain 'pendiente [source: ghost.pdf]'`) |

## Mutación

Tarea 3.2, contra el código que se embarca (`citations.ts` sha256 `f73279773785…`, `MessageBubble.tsx`
`03a5793bf46e…`). Por mutante: backup con `cp` inmediatamente antes, edición con conteo de match = 1 y
sha distinto verificado, los 8 archivos de citas (`$CITES` + `citation-helpers.test.ts`) desde cwd `C:\`,
**8/8 archivos reportados** en todos, revertido con `cp` y sha verificado. Línea base: 179 passed, rc=0.
Todas las muertes son por aserción dentro del test (rc=1), ninguna por colección.

| id | mutación | muere (test) | rc | resultado |
|---|---|---|---|---|
| M1 | react-markdown recibe `answer` crudo | `…_bold_numbered_list` (2 filas) y 30 más | 1 | killed |
| M2 | token resuelto → texto, sin chip | `…_in_every_markdown_context` (8 filas) y 21 más | 1 | killed |
| M3 | paréntesis no resuelto se descarta | `…_keep_their_rule_before_markdown`, `test_unresolved_parenthesized_marker_stays_as_plain_text` | 1 | killed |
| M4 | chip `n + 1` | `…_bold_numbered_list` (2), `…_opens_the_right_group` y 24 más | 1 | killed |
| M5 | delimitadores U+E000/U+E001 | `…_real_emphasis_next_to_a_citation_still_renders_as_markdown`, `…_next_to_an_unresolved_marker_…` (itálica) | 1 | killed |
| M6 | se acepta cualquier `n` | `…_renders_as_text` (token ajeno, token cero) | 1 | killed |
| M7 | `pre` sin inyectar | `…_in_every_markdown_context` (bloque de código), `…_inside_code_renders_verbatim` (cercado, indentado) | 1 | killed |
| M8 | no resuelto → `""` antes del markdown | `…_next_to_an_unresolved_marker_still_renders_as_markdown` (negrita, itálica) y las 3 de código | 1 | killed |
| M9 | `verbatim` ignorado | `…_inside_code_renders_verbatim` (3 filas) | 1 | killed |
| M10 | `injectCitations` no detecta `code` (`inCode` fijo) | `…_inside_code_renders_verbatim` (3 filas) | 1 | killed |

10/10 muertos, 0 sobrevivientes, 0 equivalentes.
Evidencia por unidad de trabajo: Engram `sdd/citas-antes-del-markdown/apply-progress`.
