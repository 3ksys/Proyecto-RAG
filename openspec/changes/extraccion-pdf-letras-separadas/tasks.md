# Tasks — `extraccion-pdf-letras-separadas`

Carril **Medio** (capability nueva de ops + arreglo de parser; sin migración, sin auth, sin RLS
nueva). Sin proposal ni design: el diseño resuelto está en los specs del cambio.

- Specs: `specs/text-parsers/spec.md` (MODIFIED pdf-parser), `specs/pdf-letter-spaced-reingest/spec.md` (nueva).
- Evidencia: Engram #3098 (explore), #3099 (causa raíz medida).
- **NUNCA** usar, stagear ni citar los dos PDF untracked de la raíz del repo (datos personales).
- Strict TDD: cada unidad arranca con el test en RED **observado** y recién después GREEN.
- `Decision needed before apply: No` · `Chained PRs recommended: No` · `400-line budget risk: Medium` (PR único, `size:exception` si pasa de 400).

## Fase 1 — Batch A: parser + fixture (sin dependencias)

- [x] 1.1 Fixture sintético en memoria (precedente `tests/unit/test_parsers_do_not_sanitize_nul_themselves.py:20`; NO `tests/fixtures/`: `ingestion-pipeline:82` rige los tests de pipeline, y un binario oculta la construcción que ES la especificación del defecto). Probar primero fpdf2 `set_char_spacing`; si la extracción con pypdf 6.13.0 no da "letras 1 espacio / palabras 2", escribir un content stream crudo con posicionamiento por glifo (Td/TJ). **Verificar por extracción**, no suponer. Texto ASCII.
- [x] 1.2 RED: `test_pdf_parser_rejoins_letter_spaced_line_keeping_word_boundaries` contra el parser actual — registrar la salida fallida.
- [x] 1.3 RED: tests puros del helper — `test_rejoin_leaves_normal_spanish_line_with_single_letter_words_untouched`, `test_rejoin_thresholds_are_strict`, `test_rejoin_changes_only_letter_spaced_lines_in_mixed_page`, `test_rejoin_counts_digits_and_punctuation_in_denominator_only`, `test_rejoin_counts_accented_letters_as_letters`, `test_rejoin_is_idempotent`.
- [x] 1.4 GREEN: en `infrastructure/parsers/pdf_parser.py`, helper privado puro + predicado público único, dos constantes con nombre (`> 5` tokens, `> 0.7`), aplicado por página tras `extract_text()`. Corrida dirigida de `test_text_parsers.py` + los nuevos + `test_parsers_do_not_sanitize_nul_themselves.py`. Dependencia: 1.1-1.3.
- [x] 1.5 Grepear `text-parsers` y `text-sanitization` por MUSTs que el cambio contradiga; `text-sanitization` NO se toca.

**Checkpoint del orquestador** (fila de métricas) antes de la Fase 2.

## Fase 2 — Batch B: ops reingest (depende de 1.4: importa el predicado)

- [x] 2.0 `docker version` antes de empezar. Sin daemon, no se escriben tests de integración: se declara y se difiere.
- [x] 2.1 RED (integración, testcontainers, `KB_REQUIRE_INTEGRATION=1`): `test_reingest_requires_explicit_org_ids`, `test_reingest_dry_run_ignores_other_orgs` (MUST fallar si se quita el `WHERE org_id`), `test_reingest_dry_run_lists_only_letter_spaced_pdf_sources_and_enqueues_nothing`, `test_reingest_apply_enqueues_stored_payload_respecting_max_in_flight`, `test_reingest_report_flags_opensearch_count_mismatch`, `test_conversation_turn_sources_survive_reingest`. Unit: `test_reingest_predicate_is_the_parser_predicate`.
- [x] 2.2 GREEN: módulo en `infrastructure/ops/` (junto a `reset_dev.py`), reutilizando el patrón de `chunk_index_reader.py` (GUC LOCAL por transacción + filtro explícito) y el payload de `api/routers/sources.py:1138`. Span OpenTelemetry por corrida (regla `apply` de `openspec/config.yaml`). **Si algo exige rol, grant, policy o BYPASSRLS nuevo: PARAR y escalar a Grande.**
- [x] 2.3 Runbook nuevo `docs/setup/reingest-letter-spaced-pdfs-runbook.md` (no existe un runbook de ops genérico; convención `docs/setup/*-runbook.md`): dry-run → revisar lista → apply → verificar conteos → backfill si hay discrepancia.

## Fase 3 — Gates (una vez, en orden)

- [x] 3.1 Desde `apps/backend`, verbatim de `.gitlab/ci/lint.yml`: `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy src` · `uv run lint-imports`.
- [x] 3.2 Suite backend completa UNA vez: `--no-cov`, `KB_REQUIRE_INTEGRATION=1`, partida por lista ordenada de archivos; `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py` y `test_json_time_ceiling.py` en su propio chunk **sin** filtro `-m "not memory"`. Contar archivos y tests que reportaron; no pipear el exit code. Frontend intacto: sin suite frontend.
- [x] 3.3 `python scripts/check-spec-citations.py`.

## Fase 2b — Corrección (una transacción; ledger en `reviews/ledger.md`)

- [x] 2b.1 RESILIENCE-001 (`813c8314`): terminada = estado terminal con `updated_at` posterior al encolado (reloj de la DB); FAILED / TIMEOUT por source / BORRADA sin frenar el resto; `--exclude-source-id`; cola falsa fiel al worker real (versión solo en el éxito, `failed` aparte con la versión vieja). RED por aserción observado.
- [x] 2b.2 RESILIENCE-003 (`60dd550d`): `STILL_SPACED` si los chunks nuevos conservan una corrida de más de 5 tokens de una letra. RED por aserción observado.
- [x] 2b.3 RESILIENCE-002 (`ae501621`): detección por re-extracción del archivo guardado con la extracción y el arreglo del parser (públicos), FLAGGED / UNCHANGED / UNREADABLE, `--limit`; pre-filtro por la corrida en los chunks para que una nueva corrida converja (desvío reportado). RED por aserción observado.
- [x] 2b.4 Spec delta `pdf-letter-spaced-reingest` y runbook (`b51a814e`).
- [x] 2b.5 Gates: ruff check, ruff format --check, mypy, lint-imports, citas de spec, `task ci:validate`; tests dirigidos con `KB_REQUIRE_INTEGRATION=1` (102 passed) + `test_ingestion_pipeline.py` y `test_reingestion.py` (31 passed). Sin suite completa (la corre verify).

## Fase 4 — Review, mutación, verify, archive

- [x] 4.1 Un lente: **`review-resilience`** — el riesgo dominante es el camino de ops (fallas parciales de encolado, sources que no terminan, escritura best-effort en OpenSearch, recuperación).
- [x] 4.2 Si hubo corrección: validador acotado (siempre). Resultado: **approve**. SCOPED-001 y SCOPED-002 quedan como `info`, limitaciones conocidas documentadas en el runbook.
- [x] 4.3 Mutación al final, sobre el código que se embarca (backup re-tomado y verificado por hash): `> 5`→`>= 5`; `> 0.7`→`>= 0.7`; denominador = solo tokens alfabéticos; colapsar espacios simples antes que dobles; dry-run que encola; predicado copiado en el módulo de ops en vez de importado; quitar el `WHERE org_id`. Cada mutante MUST morir por fallo real (exit 1), no por colección (exit 2). **Resultado: 15/15 muertos por aserción (rc=1).** M09 (`updated_at > encolado`) y M12 (listado sin `deleted_at`) sobrevivieron en la primera pasada y se cerraron con dos tests nuevos, sin tocar el código de producción. La tabla completa está en `reviews/ledger.md`.
- [ ] 4.4 Verify contra cada escenario; 4.5 archive.

## Fase 5 — Pasos manuales en dev (usuario)

- [ ] 5.1 Dry-run en el pod de dev con las orgs afectadas; revisar la lista.
- [ ] 5.2 `--apply`; revisar el reporte; si hay discrepancia, correr el Job de `backfill_search_index`.
- [ ] 5.3 Repreguntar "Listame las ultimas propuestas comerciales" y confirmar que los reportes DNA ya no copan las fuentes.
