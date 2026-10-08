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
- Validador acotado del fix-delta: **approve** — una pasada, Opus, effort `high`, sobre
  `c661747f..1be56f86` (excluidos los commits que solo agregan filas de métricas). Agregó dos filas
  causadas por el fix, ambas WARNING (`info`): se aceptan como limitaciones conocidas, documentadas
  en el runbook. No abren otra transacción de corrección: el contrato permite una sola.

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RESILIENCE-001 | CRITICAL | `_finished` (`ops/reingest_letter_spaced_pdfs.py`) exigía `version > antes` Y estado terminal, pero el worker real no sube la versión cuando falla: un `failed` se reportaba `timeout` a los 1800 s, marcaba timeout a todo lo que estaba en vuelo, dejaba de encolar el resto, y como la source fallida conserva sus chunks viejos trababa cada nueva corrida. Una source borrada en vuelo se trababa igual (`_SOURCE_STATE` ignoraba `deleted_at`). La cola falsa subía la versión al encolar, así que los tests no podían verlo | fixed (`813c8314`: terminada = estado terminal con `updated_at` —trigger `sources_set_updated_at`— posterior a `clock_timestamp()` de la DB tomado antes de encolar; `failed` → FAILED, timeout por source que libera el lugar, `deleted_at IS NULL` → BORRADA, `--exclude-source-id`; la cola falsa sube la versión solo en el éxito y escribe `failed` aparte con la versión vieja. RED observado por aserción contra `c661747f` con la cola corregida, rc=1, 3 failed / 6 passed: `assert '[FAILED]' in "[DISCREPANCIA] ... resultado=timeout"`, `a stuck source stopped the run` (las otras dos `not_enqueued`), `assert '[BORRADA]' in "... resultado=timeout"`) |
| RESILIENCE-002 | CRITICAL | Los chunks guardados no tienen saltos de línea y tienen espacios simples (`ChunkingService` hace `split()` + `join`), así que el predicado por línea evaluaba el chunk entero: el texto letra-espaciado que era minoría de su chunk se perdía en silencio | fixed (`ae501621`: se baja el archivo con el `S3StorageAdapter` y el bucket raw del worker, se re-extrae con `extract_page_texts` y se marca si `rejoin_letter_spaced_lines` cambia alguna página; FLAGGED / UNCHANGED / UNREADABLE no fatal; `--limit`. RED observado por aserción, rc=1, en `test_reingest_detects_letter_spaced_file_whose_chunks_are_mostly_ordinary`: `a letter-spaced file was not detected: DRY-RUN — 0 source(s) afectada(s)`) |
| RESILIENCE-003 | WARNING (`info`) | Nada verificaba el contenido después de `--apply`: un worker sin el arreglo del parser reportaba `[OK]` sin haber cambiado nada | fixed (`60dd550d`: tras cada source completada se leen sus chunks activos y una corrida de más de 5 tokens de una letra seguidos la marca `STILL_SPACED`, exit ≠ 0. RED observado por aserción, rc=1: `assert '[STILL_SPACED]' in "[OK] ... resultado=completed pgvector=2 opensearch=2"`) |
| SCOPED-001 | WARNING (`info`) | El predicado de la corrida (pre-filtro y `STILL_SPACED`: más de 5 tokens de una letra seguidos) es más estricto que el predicado por proporción del parser. Una línea letra-espaciada con muchos dígitos (p. ej. `T e l é f o n o :  5 5 1 2 3 4 5 6 7 8`, proporción 0,42) no la reúne el parser pero conserva una corrida: esa source sale FLAGGED y STILL_SPACED en cada nueva corrida | info — limitación conocida aceptada; escape `--exclude-source-id` (runbook, "Limitaciones conocidas") |
| SCOPED-002 | WARNING (`info`) | Un UPDATE ajeno (p. ej. un renombre de drive-sync) entre el encolado y la toma del worker sube `updated_at` con el estado todavía en `completed`: la source se cuenta terminada antes de tiempo y da un STILL_SPACED engañoso con exit 1. Nunca un OK falso | info — limitación conocida aceptada; remedio: volver a correr (runbook, "Limitaciones conocidas") |

## Desvío del diseño resuelto, reportado

La detección por re-extracción sola **no converge**: el archivo guardado no cambia al re-ingerir, así
que una source ya corregida se volvería a marcar en cada corrida, y con `--limit` las primeras N por
nombre se re-ingerirían para siempre sin llegar nunca al resto. Se agregó un pre-filtro: solo se baja
el archivo de las sources cuyos chunks activos contienen la corrida de `STILL_SPACED`. Ese filtro no
depende de la proporción del chunk, así que no reintroduce RESILIENCE-002. Lo prueba
`test_reingest_rerun_after_a_fixed_apply_flags_nothing`.

Mutación (tarea 4.3): corrida sobre el código final (`884010ff`, código de producción sin cambios).
Son **15 mutantes y mueren los 15**, todos por aserción (rc=1). En la primera pasada sobrevivieron
dos, y los dos eran brechas reales contra MUSTs del spec delta. Por decisión del orquestador, se
cerraron con tests y no se aceptaron como limitaciones:

- **M09**: se quitó la condición `updated_at > encolado` (§terminación). La cola falsa escribía
  `processing` dentro del propio `enqueue`, así que la ventana entre el encolado y la toma del
  worker no existía en los tests. Ahora hay un modo `deferred_pickup`, opcional: los demás tests
  conservan la cola de siempre. Con ese modo, el test nuevo
  `test_reingest_apply_does_not_count_a_queued_source_finished_before_pickup` mata al mutante con
  `in_flight_at_enqueue [0, 1] != [0, 0]`.
- **M12**: se quitó `s.deleted_at IS NULL` del listado de candidatas (§candidatas). Borrar una
  source no borra sus chunks. Lo mata
  `test_reingest_dry_run_does_not_list_soft_deleted_source_whose_chunks_remain`.

| mutante | test que lo mata |
|---|---|
| M01 `> 5` tokens → `>= 5` | `test_rejoin_thresholds_are_strict` |
| M02 corrida `> 5` → `>= 5` | `test_letter_spaced_run_threshold_is_strict` |
| M03 `> 0.7` → `>= 0.7` | `test_rejoin_thresholds_are_strict` |
| M04 proporción sobre tokens alfabéticos | `test_rejoin_counts_digits_and_punctuation_in_denominator_only` |
| M05 orden del colapso | `test_pdf_parser_rejoins_letter_spaced_line_keeping_word_boundaries` |
| M06 dry-run que encola | `test_reingest_dry_run_lists_only_letter_spaced_pdf_sources_and_enqueues_nothing` |
| M07 predicado copiado en ops | `test_reingest_detection_uses_the_parser_extraction_and_rejoin` |
| M08 sin `WHERE s.org_id` | `test_reingest_dry_run_ignores_other_orgs` |
| M09 sin `updated_at > encolado` | `test_reingest_apply_does_not_count_a_queued_source_finished_before_pickup` |
| M10 timeout global | `test_reingest_apply_times_out_per_source_and_keeps_enqueuing` |
| M11 estado sin `deleted_at` | `test_reingest_apply_reports_source_deleted_mid_flight_without_stalling` |
| M12 listado sin `deleted_at` | `test_reingest_dry_run_does_not_list_soft_deleted_source_whose_chunks_remain` |
| M13 sin chequeo `STILL_SPACED` | `test_reingest_apply_flags_source_still_letter_spaced_after_completing` |
| M14 comparación de re-extracción invertida | `test_file_is_letter_spaced_only_when_the_parser_fix_changes_it` |
| M15 sin pre-filtro | `test_reingest_dry_run_lists_only_..._enqueues_nothing` y `test_reingest_rerun_after_a_fixed_apply_flags_nothing` (corrida sin `-x`) |
Evidencia por unidad de trabajo: Engram `sdd/extraccion-pdf-letras-separadas/apply-progress`.
