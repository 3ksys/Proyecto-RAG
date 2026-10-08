# Ledger congelado — extraccion-pdf-letras-separadas

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito por el actor de
> corrección. No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics
> `sdd/extraccion-pdf-letras-separadas/review/*` en Engram. Los lineages de este repo nunca pasan de
> la génesis, y un receipt escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar
> contra este archivo.
> Fuente: el brief del orquestador para la transacción de corrección, contrastado con los commits de
> corrección listados abajo.

- Operación: review posterior al apply y anterior a la mutación (tarea 4.1), carril Medio. Target
  `dev..c661747f`.
- Lentes iniciales: **resilience** — una pasada, Opus, effort `high`.
- Hallazgos severos: **dos** (RESILIENCE-001 y RESILIENCE-002, CRITICAL). La tercera fila es WARNING
  (`info`), corregida igual por pedido del orquestador.
- Refuter: ninguno. RESILIENCE-001 quedó **corroborado de forma determinística por el lente** (lectura
  de `ingest_document.py` y `workers/ingest.py`: la versión solo sube dentro de la transacción de
  datos, y `_mark_failed` escribe `failed` con la versión vieja). RESILIENCE-002 quedó **corroborado
  por ejecución del orquestador**: `ChunkingService` sobre un PDF real afectado guarda chunks sin
  saltos de línea y con espacios simples. Un hallazgo determinístico no pasa por refuter.
- Transacción de corrección: **una**, de cuatro unidades de trabajo, cada una con su propio límite de
  rollback:
  1. `813c8314` — terminación por `updated_at` posterior al encolado, resolución por source (FAILED,
     TIMEOUT, BORRADA), `--exclude-source-id`, y la cola falsa que reproduce al worker real.
  2. `60dd550d` — chequeo `STILL_SPACED` sobre los chunks nuevos (`has_letter_spaced_run`).
  3. `ae501621` — detección por re-extracción del archivo guardado (`extract_page_texts` +
     `rejoin_letter_spaced_lines`, públicas en `pdf_parser.py`), `--limit`, fixture en
     `tests/support/letter_spaced_pdf.py`.
  4. `b51a814e` — spec delta `pdf-letter-spaced-reingest` y runbook.
- Validador acotado del fix-delta: **PENDIENTE** — lo corre el orquestador sobre el delta
  `c661747f..b51a814e`.

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RESILIENCE-001 | CRITICAL | `_finished` (`ops/reingest_letter_spaced_pdfs.py`) exigía `version > antes` Y estado terminal, pero el worker real no sube la versión cuando falla: un `failed` se reportaba `timeout` a los 1800 s, marcaba timeout a todo lo que estaba en vuelo, dejaba de encolar el resto, y como la source fallida conserva sus chunks viejos trababa cada nueva corrida. Una source borrada en vuelo se trababa igual (`_SOURCE_STATE` ignoraba `deleted_at`). La cola falsa subía la versión al encolar, así que los tests no podían verlo | fixed (`813c8314`: terminada = estado terminal con `updated_at` —trigger `sources_set_updated_at`— posterior a `clock_timestamp()` de la DB tomado antes de encolar; `failed` → FAILED, timeout por source que libera el lugar, `deleted_at IS NULL` → BORRADA, `--exclude-source-id`; la cola falsa sube la versión solo en el éxito y escribe `failed` aparte con la versión vieja. RED observado por aserción contra `c661747f` con la cola corregida, rc=1, 3 failed / 6 passed: `assert '[FAILED]' in "[DISCREPANCIA] ... resultado=timeout"`, `a stuck source stopped the run` (las otras dos `not_enqueued`), `assert '[BORRADA]' in "... resultado=timeout"`) |
| RESILIENCE-002 | CRITICAL | Los chunks guardados no tienen saltos de línea y tienen espacios simples (`ChunkingService` hace `split()` + `join`), así que el predicado por línea evaluaba el chunk entero: el texto letra-espaciado que era minoría de su chunk se perdía en silencio | fixed (`ae501621`: se baja el archivo con el `S3StorageAdapter` y el bucket raw del worker, se re-extrae con `extract_page_texts` y se marca si `rejoin_letter_spaced_lines` cambia alguna página; FLAGGED / UNCHANGED / UNREADABLE no fatal; `--limit`. RED observado por aserción, rc=1, en `test_reingest_detects_letter_spaced_file_whose_chunks_are_mostly_ordinary`: `a letter-spaced file was not detected: DRY-RUN — 0 source(s) afectada(s)`) |
| RESILIENCE-003 | WARNING (`info`) | Nada verificaba el contenido después de `--apply`: un worker sin el arreglo del parser reportaba `[OK]` sin haber cambiado nada | fixed (`60dd550d`: tras cada source completada se leen sus chunks activos y una corrida de más de 5 tokens de una letra seguidos la marca `STILL_SPACED`, exit ≠ 0. RED observado por aserción, rc=1: `assert '[STILL_SPACED]' in "[OK] ... resultado=completed pgvector=2 opensearch=2"`) |

## Desvío del diseño resuelto, reportado

La detección por re-extracción sola **no converge**: el archivo guardado no cambia al re-ingerir, así
que una source ya corregida se volvería a marcar en cada corrida, y con `--limit` las primeras N por
nombre se re-ingerirían para siempre sin llegar nunca al resto. Se agregó un pre-filtro: solo se baja
el archivo de las sources cuyos chunks activos contienen la corrida de `STILL_SPACED`. Ese filtro no
depende de la proporción del chunk, así que no reintroduce RESILIENCE-002. Lo prueba
`test_reingest_rerun_after_a_fixed_apply_flags_nothing`.

Mutación (tarea 4.3): **no corrida** en esta transacción, por instrucción del orquestador.
Evidencia por unidad de trabajo: Engram `sdd/extraccion-pdf-letras-separadas/apply-progress`.
