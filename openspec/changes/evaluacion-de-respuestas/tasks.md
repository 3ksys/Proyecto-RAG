# Tasks — `evaluacion-de-respuestas`

Carril **Medio** (capability reemplazada + un módulo de operador nuevo; sin migración, sin auth/RLS
nuevas, sin tocar el chokepoint `api/query_turn.py`). Sin `proposal` ni `design`: fuentes
autoritativas `explore.md` y `specs/` (`rag-evaluation`, `query-answering`, `custom-spans-llm-rag`).

- Decisiones aceptadas (no se reabren): `--collection-id` obligatorio; sin `--llm-mock`; umbrales de
  context precision/recall `unmapped`; juez activo por defecto con el modelo primario
  (`get_llm_adapter`), generador en el rápido (`get_fast_llm_adapter`, vía `fast_llm` →
  `generator_llm`, `query_knowledge.py:111-144`); exit 0/1/2 con 2 ganando. Export de feedback FUERA;
  golden real fuera de Git; sin job de CI de evaluación.
- **Strict TDD**: cada unidad arranca con los tests nombrados por la spec en RED **observado** (fallo
  por aserción, no por colección ni import) y recién después GREEN. Los nombres de test son los de la
  spec, literales y greppables.
- **Escritor único**, dos lotes secuenciales; **checkpoint del orquestador + fila `task metrics:row`**
  entre lotes. Pedir en cada brief que el agente **reporte contradicciones con este archivo o la spec**.
- EOL: preservar el final de línea de cada archivo editado (`io.open(..., newline="")`, nunca
  `sed -i` ni `cat >>`); verificar con `git diff --stat` que el conteo sea proporcional.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas estimadas | ~2.300-3.000 (prod ~700, tests ~1.100, docs/runbook ~250, borrado `eval/` + `ragas` en `uv.lock` ~300-600) |
| Riesgo de presupuesto 400 líneas | High |
| Entrega | **PR único con `size:exception`** (preferencia registrada del usuario; nunca PRs encadenados) |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

### Lotes

| Lote | Meta | Unidades | Tokens est. | Test dirigido | Arnés runtime | Rollback |
|---|---|---|---|---|---|---|
| B1 | Seam + núcleo del runner | 1.1-1.4 (4) | ~150k | `uv run pytest tests/unit/use_cases/test_query_knowledge_use_case.py tests/unit/test_evaluate_answers_*.py` + `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_query_turn.py` | `/query` y `/query/stream` reales en testcontainer (unidad 1) | revert de `query_knowledge.py` + `infrastructure/ops/evaluate_answers/` |
| B2 | Juez, reporte/CLI, retiro de ragas, docs | 2.1-2.5 (5) | ~170k | `uv run pytest tests/unit/test_evaluate_answers_*.py tests/unit/test_rag_evaluation_cleanup.py` | `python -m mobeats_kb.infrastructure.ops.evaluate_answers --help` y una corrida con `--out` dentro del repo (exit 2) | revert del lote; `uv lock` se regenera desde el `pyproject` revertido |

**Por qué este corte.** B1 junta lo que el resto consume: la clave `retrieval_question` (la lee el
reporte), el cargador del dataset, las métricas puras y el runner compuesto como T1. B2 junta lo que
cuelga del runner (juez, reporte, exit codes, CLI) más el retiro de `ragas`, que es independiente pero
no alcanza el piso de ~4 unidades solo. Ambos lotes cumplen el piso. Un solo lote (~320k) excede el
techo. **No se paraleliza escritura** (dos agentes de <4 unidades cuestan más que uno de 4).

Dependencias: 1.4 ← {1.1, 1.2, 1.3}; 2.1 ← 1.4; 2.2 ← {1.4, 2.1}; 2.3 ← 2.2; 2.5 ← 2.3 (flags
estables). 2.4 es independiente pero va en B2. Fase 3 (mutación) y Fase 4 (gates) corren al final,
contra el código que se embarca.

## Fase 1 — B1: seam y núcleo del runner

- [x] 1.0 `docker version` (sin daemon no se escriben tests de integración: se declara y se difiere).
- [x] 1.1 **Seam `retrieval_question`.** RED: `test_use_case_result_carries_the_retrieval_question`
  (`tests/unit/use_cases/test_query_knowledge_use_case.py`); `test_query_response_never_carries_the_retrieval_question`
  y `test_query_stream_events_never_carry_the_retrieval_question` (`tests/integration/test_query_turn.py`,
  centinela `REESCRITURA-CENTINELA` buscado en todo el cuerpo/evento y en la fila de
  `conversation_messages`). Los dos de API pasan en verde desde el inicio si `query_turn.py` arma la
  respuesta campo por campo: **registrar ese verde y confirmarlo por mutación (3.1)**, no por el nombre.
  GREEN: agregar `retrieval_question` a `_shape_result` (`application/use_cases/query_knowledge.py:225`).
  `api/query_turn.py` NO se toca.
- [x] 1.2 **Formato del dataset.** RED: `test_synthetic_dataset_example_matches_the_format`,
  `test_synthetic_dataset_example_uses_only_synthetic_sources`. GREEN:
  `src/mobeats_kb/infrastructure/ops/evaluate_answers/dataset.py` (cargador validado:
  `format_version == 1`, `id` único, `turns` no vacía, `question` no vacía, `expected_sources: list[str]`,
  `reference_answer` opcional; error tipado ante cualquier violación) +
  `tests/fixtures/eval/synthetic_conversations.json` (≥1 caso de un turno, ≥1 de dos o más; fuentes
  `synthetic-*`).
- [x] 1.3 **Métricas determinísticas (puras).** RED: `test_retrieval_metrics_rank_distinct_source_urls_in_order`,
  `test_citation_validity_counts_only_cited_sources_in_the_retrieved_set`,
  `test_declined_and_unexpected_source_turns_are_handled`. GREEN: `evaluate_answers/metrics.py`
  (`hit_at_k`, `mrr`, `recall_at_k` sobre `source_url` distintos en orden de aparición; `citation_validity`
  reutilizando la regex de marcadores de `rag/history.py`; `declined`; `null` con `expected_sources`
  vacío).
- [x] 1.4 **Runner.** RED: `test_evaluate_answers_builds_the_use_case_like_the_query_turn` (espía sobre
  `QueryKnowledgeUseCase.__init__`: mismos nombres de kwargs, tipos y `aggregate_guard_enabled` que un
  turno de T1 con dependencias falsas), `test_evaluate_answers_arms_the_tenant_guc_before_retrieval`,
  `test_evaluate_answers_never_writes_to_the_database`,
  `test_evaluate_answers_feeds_the_generated_answer_as_history_of_the_next_turn`,
  `test_evaluate_answers_honors_history_turns_and_answer_max_chars`,
  `test_ttft_and_total_latency_are_measured_from_the_stream` (reloj inyectable). GREEN:
  `evaluate_answers/runner.py`: sesión+transacción propias → `set_tenant_guc(conn, Claims(org_id, sub="eval-runner"))`
  → `PgVectorRetrievalAdapter(conn)` + `PostgresSourceFormatReader(conn)` → `uc.stream(...)`;
  `QueryTuningPort.for_org` una vez por ejecución; historial con `rag.history.build_history`; cada
  corrida empieza cada caso desde cero; turno fallido no entra al historial.
- [x] 1.5 Gates del lote (desde `apps/backend`): `uv run ruff check .` · `uv run ruff format --check .` ·
  `uv run mypy src` · `uv run lint-imports`; pytest dirigido del lote con `KB_REQUIRE_INTEGRATION=1`
  **+ grep de `_shape_result`/claves del resultado y de fakes de `QueryKnowledgeUseCase` en `tests/`**
  (un test que compare el dict completo rompe en otro archivo). Contar tests reportados; no pipear el
  exit code.

**Checkpoint del orquestador** (fila de métricas) antes de B2.

## Fase 2 — B2: juez, reporte, CLI y retiro de ragas

- [x] 2.1 **Juez.** RED: `test_judge_scores_faithfulness_against_the_retrieved_source_texts`,
  `test_judge_model_defaults_to_the_primary_model_and_flags_self_grading`,
  `test_invalid_judge_output_is_recorded_as_a_judge_error`, `test_no_judge_makes_no_judge_calls`.
  GREEN: `evaluate_answers/judge.py` (tres puntajes por `LLMPort.generate_tool`; puntaje ausente o fuera
  de [0, 1] → `judge_error`, sin redondear; `judge_is_generator_model` + aviso por stderr). La
  construcción del juez recibe settings explícitos (no depende del `lru_cache` de `get_llm_adapter`).
- [x] 2.2 **Reporte y exit codes.** RED: `test_report_contains_config_models_dataset_hash_and_per_turn_metrics`,
  `test_report_aggregates_mean_and_spread_and_flags_anecdotal_runs`,
  `test_report_records_the_retrieval_question_of_each_turn`,
  `test_report_metric_names_are_not_ragas_names_and_carry_definitions`,
  `test_exit_code_is_0_when_mapped_thresholds_pass` (agregar un caso en el umbral exacto 0.85 para
  matar el mutante `>=`→`>`), `test_exit_code_is_1_when_a_mapped_threshold_fails`,
  `test_unmapped_metrics_never_fail_the_run`, `test_exit_code_is_2_on_runner_error_and_report_is_still_written`,
  `test_no_judge_reports_mapped_metrics_as_not_evaluated`. GREEN: `evaluate_answers/report.py`
  (`dataset_sha256`, sin ruta del dataset; agregados `mean/min/max/stdev/n`, `anecdotal` con `n < 3`;
  estados `pass/fail/not_evaluated/unmapped`; 2 gana sobre 1; `complete: false` ante error).
- [x] 2.3 **CLI y guardas.** RED: `test_evaluate_answers_requires_org_dataset_collection_and_out`,
  `test_evaluate_answers_rejects_out_of_range_runs_and_top_k`, `test_invalid_dataset_fails_before_any_llm_call`,
  `test_evaluate_answers_refuses_an_out_path_inside_a_git_work_tree` (`--out` en un **subdirectorio
  anidado** del repo temporal, no en su raíz, para matar el mutante 3.2b),
  `test_evaluate_answers_is_not_imported_by_any_request_path`, `test_no_ci_job_runs_the_answer_evaluation`
  (barrer `.gitlab-ci.yml`, **`.gitlab/ci/*.yml`** y `Taskfile.yml`). GREEN:
  `evaluate_answers/__main__.py` + `cli.py` (argparse; validación y rechazo de `--out` antes de abrir
  sesión o invocar un LLM).
  - [x] 2.3a **Techo por turno** (decisión del orquestador en B2): cada turno corre bajo
    `asyncio.timeout(tuning.turn_max_duration_s)`, el mismo tunable que respeta T1; pasado el techo el
    turno queda con `error = "TimeoutError: ..."`, el caso sigue y la corrida sale 2. RED:
    `test_a_turn_that_exceeds_the_turn_ceiling_is_recorded_as_an_error` (`test_evaluate_answers_runner.py`).
  - [x] 2.3b `--judge-model`: **retirado de la spec** (decisión del usuario, 2026-10-21): juzgar con otro
    model id exige duplicar la composición del adaptador de `api/dependencies`. El juez corre sobre el
    adaptador primario (`RunnerPorts.llm` = `get_llm_adapter()`); otro juez = otro `BEDROCK_MODEL_ID`.
- [x] 2.4 **Retiro de ragas y del script heredado.** RED: `test_ragas_is_not_a_backend_dependency`,
  `test_legacy_ragas_eval_directory_is_gone` (`tests/unit/test_rag_evaluation_cleanup.py`). GREEN:
  borrar `apps/backend/eval/`; quitar `ragas` de `pyproject.toml:91` y regenerar con `uv lock` (verificar
  que salen `ragas`, y `langchain-openai`/`openai`/`instructor` solo si nada más los requiere).
  Limpieza de referencias en el mismo commit: `custom-spans-llm-rag/spec.md:760`, `otel-bootstrap:463`,
  `auto-instrumentation:601`, `llm-generation:22`, `rag-graph:56`, `test-case-validation:23`,
  `query-answering:55`; `docs/adr/ADR-039:74` (reapuntar a `evaluate_answers`), ADR-028 AD-004
  (disparador sin instrumento), **y además** `ADR-029:30`, `ADR-036:79`, `api/routers/validate.py:131`
  (comentario), `tests/unit/observability/test_pipeline_span.py:7,408` (docstrings),
  `docs/architecture/estado-actual.md:720`. `CHANGELOG.md` histórico NO se reescribe: entrada nueva.
  Después: `rg -i ragas` y `rg ragas_eval` en todo el repo, **sin `head`**, y clasificar cada resto
  (histórico/archivo vs. colgado).
- [x] 2.5 **Runbook y formato.** `docs/setup/evaluate-answers-runbook.md` (patrón
  `reingest-letter-spaced-pdfs-runbook.md`): ejecución desde el pod, flags, lectura del reporte,
  `n < 3` es anécdota, **regla PII**: dataset y `--out` fuera del repo y fuera de volúmenes compartidos;
  los `source_url` también pueden ser datos personales. Documentar el formato del dataset y la
  advertencia "métricas propias, no RAGAS". Entrada en `CHANGELOG.md`.
- [x] 2.6 Gates del lote: los cuatro estáticos + pytest dirigido de B2 + `uv run python -m
  mobeats_kb.infrastructure.ops.evaluate_answers --help` (exit 0).

**Checkpoint del orquestador** antes de mutación y gates.

## Fase 3 — Mutación (OBLIGATORIA, al final, contra el código que se embarca)

Backup con `cp` tomado **inmediatamente antes** de cada mutante y verificado por hash antes de mutar y
después de revertir; nunca `git checkout --`. Verificar que el mutante se aplicó (conteo OK/MISS).
Distinguir rojo por aserción (exit 1) de error de colección (exit 2): este último no prueba nada.

- [x] 3.1 (a) `retrieval_question` nunca sale: 3.1a agregar la clave a la respuesta JSON de `/query`
  en `query_turn.py`; 3.1b incluirla en el evento `sources` o `final` del stream; 3.1c persistirla en
  la fila del turno; 3.1d quitarla de `_shape_result`. Cada uno MUST poner en rojo su test.
- [x] 3.2 (b) `--out` dentro de un repo: 3.2a guarda que siempre acepta; 3.2b mirar solo `.git` en el
  directorio inmediato (sin subir por los padres); 3.2c chequear después de ejecutar el use case.
- [x] 3.3 (c) nunca escribe: 3.3a ejecutar un `INSERT` o instanciar el repositorio de conversación en
  el runner; 3.3b mover `set_tenant_guc` después del retrieval; 3.3c `sub` distinto de `"eval-runner"`;
  3.3d omitir `aggregate_guard_enabled` o pasar otro valor en la construcción del use case.
- [x] 3.4 (d) exit codes: 3.4a devolver 1 cuando concurren error y FAIL; 3.4b `>=` → `>` en el umbral;
  3.4c tratar `not_evaluated` como PASS; 3.4d incluir métricas `unmapped` en la decisión; 3.4e
  redondear (clamp) un puntaje del juez fuera de rango en vez de `judge_error`.
- [x] 3.5 Registrar mutante → test que lo mató → exit code. Un sobreviviente se reporta y bloquea.
  **Resultado (2026-10-21): 26 mutantes, 26 muertos, 0 sobrevivientes, 0 inválidos.** Además de
  3.1-3.4: `aggregate_guard_enabled=True` (3.3d-value), `rollback`→`commit` (3.3a-commit), `sub` en
  la construcción de `Claims` (3.3c-claims), techo ×100 y sin `ceiling.expired()` (C1/C2), import del
  tool en `api` (top-level y diferido, G1) y línea `evaluate_answers` en `.gitlab/ci/test.yml` (G2).
  Todos exit 1 por aserción en el test esperado; tabla completa en `apply-progress` de Engram.

## Fase 4 — Gates (una vez por cambio)

- [x] 4.1 `docker version`. Estáticos desde `apps/backend`: `ruff check .`, `ruff format --check .`,
  `mypy src`, `lint-imports`. Frontend: confirmar con `git diff --stat dev -- apps/frontend` que no hay
  cambios (no corre suite de frontend).
- [x] 4.2 Dirigido + guards transversales del backend (`test_lint_imports_*`,
  `test_require_scope_routes_declare_a_scope_or_are_allowlisted`,
  `test_conversation_handlers_set_guc_before_any_conversation_sql`).
- [x] 4.3 **Suite completa del backend UNA vez**, `--no-cov`, `KB_REQUIRE_INTEGRATION=1`, partida por
  lista ordenada de archivos en llamadas <10 min; `test_xlsx_memory_ceiling.py` y
  `test_json_memory_ceiling.py` aislados y pagados una vez. Sin pipear el exit code; contar tests.
- [x] 4.4 `python scripts/check-spec-citations.py` y `task ci:validate` antes de entregar para push.
  **Resultado (2026-10-21, HEAD 287083d3):** ruff check/format (518), mypy (230), lint-imports (3 kept)
  OK; sin diff de frontend contra `origin/dev`. Suite completa `--no-cov`, `KB_REQUIRE_INTEGRATION=1`,
  10 chunks por lista ordenada: **3701 passed, 1 skipped, 0 failed** = 3702 colectados. El skip es el
  exento declarado (`test_e2e_auto_instrumentation.py:495`, sin instrumentor OTel de OpenSearch).
  `test_xlsx_memory_ceiling.py` 11,5 min aislado. Citas: 41 no resueltas, ninguna nueva. `ci:validate` OK.

## Plan de commits (tests con su código; asuntos en español; sin atribución de IA)

1. `feat(query): exponer retrieval_question como clave solo de servidor del use case` — 1.1.
2. `feat(eval): herramienta de operador evaluate_answers con métricas de retrieval y citas` — 1.2-1.4.
3. `feat(eval): juez LLM opcional, reporte comparable y exit codes de evaluate_answers` — 2.1-2.3.
4. `chore(eval): retirar ragas y el script eval/ heredado` — 2.4 (incluye `uv.lock` y referencias).
5. `docs(setup): runbook de evaluate_answers y formato del dataset` — 2.5.
6. Archivado: reescritura de `openspec/specs/rag-evaluation/spec.md` (encabezado incluido) y retiro de
   `.citation-baseline.json:25-38` **en el mismo commit** (ver nota).

Fila de métricas solo en su propio commit `chore(metrics)`. Nunca stagear `bash.exe.stackdump` ni PDFs
personales.

**Nota sobre el baseline de citas.** `check-spec-citations.py` solo recorre `openspec/specs/`, y
el spec principal de `rag-evaluation` sigue citando esos 14 tests hasta el archivado. Quitar las 14
entradas en el commit 4 haría fallar el gate (citas no resueltas fuera del baseline). Por eso salen
en el commit de archivado, junto con la reescritura del spec que deja de citarlas.

## Puntos a vigilar

- `get_llm_adapter`/`get_settings` viven en `mobeats_kb.api`; el módulo de operador los importa
  (import-linter no cubre `infrastructure` en su contrato de capas). Si `--judge-model` exige construir
  un adaptador con otro model id, eso duplica la composición del adaptador: reportar antes de hacerlo.
- `test_evaluate_answers_builds_the_use_case_like_the_query_turn` necesita ejecutar T1 con fakes; si
  T1 no es construible sin base, reportar en vez de debilitar la comparación.
- `.gitlab/ci/deploy.yml:854` tiene un `echo` placeholder que menciona RAGAS: no ejecuta nada; se deja.

## Corrección post-review (lente reliability, una transacción)

Tres hallazgos no bloqueantes, todos huecos de test: el código de producción no cambió
(`apps/backend/src` idéntico byte a byte). Cada mutante se aplicó a `runner.py`, murió con exit 1
por aserción y el archivo se restauró con `cp` verificando sha256.

- [x] RELIABILITY-001 — `test_evaluate_answers_streams_with_the_operator_org_collections_and_top_k`
  (runner) y `test_the_report_config_is_the_scope_the_use_case_streamed_with` (CLI): el scope que
  recibe `uc.stream()` es el del operador y el que declara el reporte. Mutantes `top_k=10`,
  `org_id=EVAL_RUNNER_SUB` y `collection_ids[:1]`: los tres muertos en ambos tests.
- [x] RELIABILITY-002 — `test_evaluate_answers_generates_on_the_fast_llm_not_on_the_judge_model`:
  dobles distintos para `llm` y `fast_llm`, identidad en los kwargs del constructor. Mutante de
  intercambio: muerto.
- [x] RELIABILITY-003 — `test_ttft_and_total_latency_are_measured_from_the_stream`: abrir la sesión
  (2 s) y armar el GUC (3 s) avanzan el reloj. Mutantes con `started` antes de `sessionmaker()`
  (5300 ms) y antes del GUC (3300 ms): muertos.
