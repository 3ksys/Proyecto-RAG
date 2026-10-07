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
- Validador acotado del fix-delta: **PENDIENTE**. Lo corre el orquestador; este archivo no afirma que
  haya corrido.

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RELIABILITY-001 | CRITICAL | `tokenizeCitations` (`apps/frontend/lib/citations.ts`) BORRABA del texto crudo los corchetes no resueltos antes del markdown, así que el delimitador de énfasis vecino perdía su vecino de puntuación y dejaba de flanquear: `**firmado [source: ghost.pdf]**` quedaba como texto plano con `**` visibles y `_importante_[source: ghost.pdf]x` perdía la itálica, cuando en `dev` los dos eran énfasis | fixed (`1f294e82`: el corchete no resuelto se reemplaza por un token no resuelto `⸀u{k}⸁`, con los mismos delimitadores de puntuación U+2E00/U+2E01, que referencia una tabla lateral con el texto original; en la prosa se renderiza como nada. RED observado por aserción contra `3a380244`, rc=1: `strong: expected null not to be null` y `em: expected null not to be null` en `test_emphasis_next_to_an_unresolved_marker_still_renders_as_markdown`) |
| RELIABILITY-002 | WARNING (`info`) | Tokenizar sobre la respuesta cruda entera eliminaba en silencio un `[source: X]` no resuelto de un bloque de código cercado o indentado; en `dev` el `pre` de nivel superior mostraba el código tal cual | fixed (`9f2faa23`: dentro de un elemento `code` —en línea o de un bloque— el token no resuelto se renderiza con el texto original del marcador; una cita resuelta en código sigue siendo chip. RED observado por aserción contra `1f294e82`, rc=1, en las tres filas de `test_unresolved_marker_inside_code_renders_verbatim`: `expected 'firmado 1\npendiente \n' to contain 'pendiente [source: ghost.pdf]'`) |

## Mutación

Pendiente (tarea 3.2), contra el código que se embarca. Se agregan **M8** (borrar los marcadores no
resueltos antes del markdown → MUST morir el test de énfasis) y **M9** (el token no resuelto en código
se renderiza como nada → MUST morir el test de código), con el detalle en `tasks.md` 3.2.
Evidencia por unidad de trabajo: Engram `sdd/citas-antes-del-markdown/apply-progress`.
