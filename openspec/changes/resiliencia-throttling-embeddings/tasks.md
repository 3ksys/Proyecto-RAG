# Tasks — `resiliencia-throttling-embeddings`

Carril **Medio** (varios módulos y una dependencia nueva; sin migración ni auth/RLS nueva): spec +
tasks, sin `design.md`; el diseño está resuelto en `proposal.md` y en los 8 deltas de `specs/`.
Escritor único, **dos lotes por clúster de dependencias**, con checkpoint del orquestador entre ambos.
Rama `feat/resiliencia-throttling-embeddings`.

- **Strict TDD**: cada unidad arranca con su test en RED observado (fallo por aserción o por símbolo
  ausente, nunca por error de colección no buscado) y recién después GREEN. Los tests se nombran
  **exactamente** como los citan los escenarios del spec.
- **Prohibido** `git stash` y `git checkout --` sobre el árbol. No se commitea dentro de apply.
- EOL por archivo: los archivos nuevos son LF; antes de editar uno existente, mirar su EOL y editar
  preservándolo. Verificar con `git diff --stat` que el conteo sea proporcional al cambio.
- **Borrar o reemplazar comportamiento** exige grepear `openspec/specs/**` por el símbolo o el texto
  reemplazado antes de editar (marcado abajo con «Check normativo»).
- Integración: Docker arriba (`docker version`), y correr con `KB_REQUIRE_INTEGRATION=1` para que un
  salteo sea fallo.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas (estimadas) | ~2000-2600 (lote 1 ~1200-1500, lote 2 ~800-1100, sin contar `uv.lock`); ~65% tests |
| Riesgo de presupuesto 400 líneas | High — aceptado: PR único (`size:exception`, preferencia del usuario) |
| PRs encadenados | No |
| División sugerida | PR único sobre `dev` |
| Estrategia de entrega | single-pr |
| Estrategia de cadena | size-exception |

Decision needed before apply: Yes
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

`Decision needed before apply: Yes` porque `single-pr` exige confirmar `size:exception` antes de
apply; es la preferencia vigente del usuario, así que el orquestador solo la registra.

### Unidades de trabajo sugeridas

| Unidad | Objetivo | PR | Test dirigido | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|---|
| Lote 1 | Resiliencia backend: backoff, reintento de job, código, concurrencia, comando de operación | único | Fase 1.12 | `test_throttled_ingest_succeeds_on_retry_without_duplicate_chunks` (Postgres real) + `--dry-run` del comando contra el stack local | adapter de embeddings, `workers/ingest.py`, `worker_settings.py`, `sources.py`, `values-aws.yaml`, `ops/reenqueue_failed_sources.py` |
| Lote 2 | Logs a SigNoz + collector + motivo de fallo en la tabla real | único | Fase 2.9 | `test_log_emission_does_not_block_with_unreachable_otlp_endpoint` (puerto cerrado y blackhole reales); render de `/sources` en el stack local | `api/telemetry.py`, `pyproject.toml`/`uv.lock`, `otel-collector.yaml`, `values-dev.yaml`, `SourceList.tsx`, `SourceTableRow.tsx`, `types/api.ts` |

| Lote | Unidades | Tamaño estimado | Por qué este corte |
|---|---|---|---|
| 1 | 10 (1.1-1.10) | ~200-240k tokens: cerca del techo | Todo depende de `EmbeddingThrottledError` (1.1) y del prefijo `embedding_throttled: ` (1.4). Si se acerca al techo, **1.9 (comando) es la unidad que se mueve al inicio del lote 2**: solo comparte con el resto el literal del prefijo |
| 2 | 7 (2.1-2.7) | ~170-210k tokens | Logs (`otel-bootstrap`, `logging-bootstrap`, collector) no dependen del lote 1; el frontend depende del código `embedding_throttled` del backend (1.5) |

## Fase 1 — Lote 1: resiliencia del backend

- [x] 1.1 **Excepción + mapeo** (`bedrock-embedding-adapter` §errores-botocore-mapeados). RED en
  `tests/unit/test_bedrock_embedding_adapter.py`: `test_exhausted_throttling_raises_embedding_throttled_error`
  (parametrizado `ThrottlingException`/`TooManyRequestsException`), `test_non_throttling_client_error_is_not_retried`.
  GREEN: `EmbeddingThrottledError(EmbeddingAdapterError)` en `infrastructure/adapters/embedding/exceptions.py`;
  clasificador de códigos de throttling en `bedrock_embedding_adapter.py`. Los existentes
  `test_client_error_maps_to_adapter_error` y `test_endpoint_connection_error_maps_to_connection_error`
  siguen verdes. Check normativo: grepear `ClientError` en `openspec/specs/**`.
- [x] 1.2 **Backoff con política inyectada** (§reintento-acotado-ante-throttling). RED:
  `test_transient_throttling_recovers_within_policy`, `test_each_throttling_retry_logs_a_warning_without_texts`
  (logger raíz real, **no** `caplog`), `test_throttling_backoff_wait_is_cancellable`. GREEN: política
  (reintentos + esperas + jitter) por constructor; espera con `asyncio.sleep` (cancelable), nunca
  `time.sleep` dentro de `to_thread`.
- [x] 1.3 **botocore acotado + wiring** (§reintentos-de-botocore-acotados). RED:
  `test_lazy_client_uses_standard_retries_with_two_attempts`, y
  `test_worker_and_api_inject_distinct_bounded_retry_policies` en `tests/unit/test_embedding_retry_policy_wiring.py`
  (nuevo). GREEN: `Config(retries={"mode": "standard", "max_attempts": 2})` en el cliente lazy;
  política paciente en `worker_settings.py:452` y fail-fast en `api/dependencies/__init__.py:608`.
  Constructor sigue I/O-free.
- [x] 1.4 **Rama de throttling en el worker** (`ingestion-pipeline` §saturacion-de-embeddings). RED en
  `tests/unit/test_run_ingest_source_throttling_retry.py` (nuevo):
  `test_embedding_throttling_requeues_with_increasing_defer` (parametrizado `job_try` 1/2/3 → 120/300/600),
  `test_last_try_of_embedding_throttling_marks_failed_with_its_own_prefix`,
  `test_embedding_throttling_does_not_requeue_a_deleted_source`,
  `test_non_throttling_ingest_failure_runs_exactly_once`; y en
  `test_run_ingest_source_failure_classification.py`:
  `test_non_throttling_embedding_error_still_classifies_as_persistence_failed`. GREEN en
  `infrastructure/workers/ingest.py`: `except EmbeddingThrottledError` **antes** del `except Exception`
  genérico (`:411`); escribe `queued` sin diagnóstico en transacción nueva; lanza una **señal propia del
  worker** (p. ej. `IngestRetryRequested(defer_seconds)`, definida en `workers/`), nunca `arq.Retry`.
  `run_ingest_source` recibe `job_try`/`max_tries` como argumentos.
  **Nota de frontera**: `arq` solo se importa en `infrastructure/adapters/queue/`
  (`test_arq_not_imported_outside_adapter`, `tests/unit/test_arq_adapter.py:128`). El worker decide y
  escribe estado; `_ingest_source_impl` (`worker_settings.py:210`) traduce la señal a
  `arq.Retry(defer=...)`. Check normativo: grepear `persistence_failed` en `openspec/specs/**`.
- [x] 1.5 **Código `embedding_throttled`** (`sources-management`). RED en
  `tests/unit/test_list_sources_endpoint.py`: `test_failure_code_classifies_embedding_throttling_as_its_own_sentinel`,
  `test_source_summary_schema_description_names_every_failure_code`, y ampliar la parametrización de
  `test_failure_code_classifies_the_closed_set` (`:579`). GREEN: `_failure_code` (`api/routers/sources.py:351`)
  y la descripción de `SourceSummary` (`api/schemas/sources.py:217`) con el conjunto cerrado completo.
- [x] 1.6 **Span del reintento** (`auto-instrumentation`). RED en `tests/unit/observability/test_arq_job_span.py`:
  `test_arq_span_marks_a_deferred_retry_without_error_status`. GREEN en `_make_job_wrapper`: si la excepción es
  `arq.Retry`, sin `record_exception` ni `ERROR`, con `arq.job.retry_deferred`/`arq.job.retry_defer_seconds`,
  re-lanza y no escribe dead-letter. `test_arq_span_records_exception_and_reraises` sigue verde.
- [x] 1.7 **Concurrencia** (`queue-arq` §un-solo-consumidor). RED en
  `tests/unit/test_worker_concurrency_invariant.py` (nuevo): `test_worker_processes_one_job_at_a_time`,
  `test_values_aws_runs_a_single_worker_replica`. GREEN: `worker.replicaCount: 1` en
  `charts/mobeats-kb/values-aws.yaml:163` (`api` y `rag` no cambian); `max_jobs = 1` ya vale.
- [x] 1.8 **Integración del reintento.** RED/GREEN: `test_throttled_ingest_succeeds_on_retry_without_duplicate_chunks`
  en `tests/integration/test_ingestion_throttling_retry.py` (nuevo), con `KB_REQUIRE_INTEGRATION=1`.
- [x] 1.9 **Comando de operación** (§comando-de-reencolado). RED en `tests/unit/test_reenqueue_failed_sources.py`
  (nuevo): `test_reenqueue_dry_run_lists_only_failed_and_writes_nothing`,
  `test_reenqueue_filters_by_failure_code_and_rebuilds_payload`,
  `test_reenqueue_skips_sources_that_are_not_failed_at_write_time`,
  `test_reenqueue_restores_failed_when_enqueue_fails`. GREEN:
  `infrastructure/ops/reenqueue_failed_sources.py`. **Notas**: `--org-id` obligatorio, rol de la app
  (NOBYPASSRLS) con contexto de tenant como `infrastructure/ops/reingest_letter_spaced_pdfs.py`;
  `failed`→`queued` **condicional** (`WHERE status = 'failed'`, se cuenta la fila afectada); encolado
  fallido devuelve `failed` con el diagnóstico previo y sale con error.
  **Nota 2026-11-13**: los cuatro tests de comportamiento citados arriba viven en
  `tests/integration/test_reenqueue_failed_sources.py` (mismos nombres, contra Postgres real, que es
  lo que hace morir a M4); `tests/unit/test_reenqueue_failed_sources.py` conserva solo el contrato
  de la CLI.
- [x] 1.10 **Docstrings rancios.** `worker_settings.py` (cabecera: `ingest_source` "STUB", reintento
  descrito como genérico), comentarios de la rama genérica de `ingest.py` que atribuyen la saturación a
  `persistence_failed`.
- [x] 1.11 **Estáticos backend** (desde `apps/backend`, verbatim de `.gitlab/ci/lint.yml`):
  `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run lint-imports`.
- [x] 1.12 **Set dirigido**: `uv run pytest --no-cov` sobre `test_bedrock_embedding_adapter.py`,
  `test_embedding_retry_policy_wiring.py`, `test_run_ingest_source_throttling_retry.py`,
  `test_run_ingest_source_failure_classification.py`, `test_list_sources_endpoint.py`,
  `observability/test_arq_job_span.py`, `test_worker_concurrency_invariant.py`,
  `test_reenqueue_failed_sources.py`, `test_arq_adapter.py`, `tests/integration/test_queue_arq.py`,
  `tests/integration/test_ingestion_throttling_retry.py`, más todo archivo de `tests/` que grepee
  `run_ingest_source`, `_make_job_wrapper`, `_failure_code` o `BedrockEmbeddingAdapter` (un set dirigido
  es ciego donde está el cambio). No pipear: leer el exit code real.

**Checkpoint del orquestador** antes del lote 2.

## Fase 2 — Lote 2: logs a SigNoz y motivo en la tabla real

- [x] 2.1 **Dependencia.** `uv add "opentelemetry-instrumentation-logging==0.63b1"` (alineada al set
  instalado). Antes del RED, confirmar en el paquete instalado la clase de handler que exporta por un
  `LoggerProvider`; si 0.63b1 no la trae, **parar y escalar** (el spec prohíbe el `LoggingHandler` del SDK).
- [x] 2.2 **Logs en `configure_otel`** (`otel-bootstrap` §configure-otel-exporta-logs). RED en
  `tests/unit/observability/test_configure_otel_logs.py` (nuevo):
  `test_configure_otel_registers_logger_provider_with_the_same_resource`,
  `test_log_record_emitted_inside_a_span_carries_trace_correlation`,
  `test_exporter_own_loggers_are_not_exported`, `test_exported_log_level_follows_log_level_setting`,
  `test_configure_otel_attaches_a_single_log_handler_and_none_when_disabled`. GREEN en `api/telemetry.py`
  dentro del guard `_CONFIGURED`: mismo `Resource`, exportador gRPC con `timeout=10`, lote, filtro de
  `opentelemetry.*`/`grpc`.
- [x] 2.3 **Resiliencia del export** (§export-de-logs-inalcanzable). RED en
  `tests/unit/observability/test_otlp_export_resilience.py`: `test_log_emission_does_not_block_with_unreachable_otlp_endpoint`
  (puerto cerrado + blackhole), `test_log_and_trace_provider_shutdown_is_bounded_with_unreachable_endpoint`.
  `test_post_query_answers_normally_with_unreachable_otlp_endpoint` sigue verde con logs activos.
- [x] 2.4 **Convivencia con stdout** (`logging-bootstrap`). RED en `tests/unit/observability/test_logging_bootstrap.py`:
  `test_stdout_and_otlp_log_handlers_coexist_without_duplicates` (sobre `logging.getLogger()`, nunca
  `caplog`), `test_stdout_still_receives_logs_when_otlp_export_fails`.
- [x] 2.5 **Collector y perfil dev** (`signoz-helm-deploy`). RED: `test_otel_collector_logs_pipeline_mirrors_traces_per_profile`
  en `tests/unit/test_otel_collector_logs_pipeline.py` (nuevo, por perfil), y
  `test_values_dev_observability_comment_names_traces_and_logs` en `test_values_dev_observability.py`.
  GREEN: pipeline `logs` en `templates/otel-collector.yaml` espejando `traces`; comentario de
  `values-dev.yaml`. **Nota**: en `values-aws.yaml` el collector exporta solo a `debug`; el pipeline
  solo evita `Unimplemented`. Ningún test, comentario ni entrada de CHANGELOG afirma que los logs de
  ese perfil llegan a SigNoz.
- [x] 2.6 **Copia `embedding_throttled`** (`sources-management`). RED en `apps/frontend/tests/unit/SourceList.test.tsx`:
  `test_failure_reason_embedding_throttled_never_sends_to_overwrite_or_claims_the_file_was_read`.
  GREEN: entrada en `FAILURE_REASON_COPY` (`SourceList.tsx:107`), en **voseo**: proveedor saturado, ya se
  reintentó solo, nombra el código de correlación y al equipo; **no** dice «Sobrescribir», "Leímos" ni
  "subilo", ni promete un botón de reintento. Exportar `failureReasonFor` (`:204`). Actualizar el
  comentario de `SourceSummary` en `apps/frontend/types/api.ts`.
- [x] 2.7 **Disclosure en el chip** (§fila-fallida-de-la-tabla). RED en
  `apps/frontend/tests/unit/components/SourceTableRow.test.tsx`:
  `test_failed_row_status_chip_opens_reason_and_correlation_id_from_keyboard`,
  `test_failed_row_reason_panel_opens_on_click_and_closes_on_escape_returning_focus`,
  `test_failed_row_reason_trigger_has_accessible_name_and_never_shows_raw_text`,
  `test_non_failed_row_status_chip_is_not_interactive`,
  `test_table_reason_panel_uses_the_shared_failure_reason_copy` (`it.each`). GREEN en
  `components/molecules/SourceTableRow.tsx`, sin columna nueva, solo tokens del ledger.
- [x] 2.8 **Estáticos**: backend como 1.11; frontend desde `apps/frontend` (verbatim de
  `lint:frontend`): `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`.
- [x] 2.9 **Set dirigido**: backend `uv run pytest --no-cov` sobre los archivos de 2.2-2.5 más todo test
  que grepee `configure_otel` o `configure_logging`. Frontend `npm run test --` con `SourceList.test.tsx`,
  `components/SourceTableRow.test.tsx` y los guards transversales `token-ledger.test.ts`,
  `components/text-field.test.tsx`, `token-contrast.test.ts`, `no-light-mode-tokens.test.ts`,
  `no-viewport-height-in-app-shell-pages.test.ts`. Contar los archivos que reportaron aserciones (vitest
  sale 0 sin arrancar workers si la letra de unidad del cwd está en minúscula).

## Fase 3 — Mutación (al final, contra el código que se embarca)

Backup con `cp` re-tomado justo antes de cada mutante, hash antes de mutar y después de revertir. Un
mutante solo cuenta como muerto con **exit 1 por aserción**; exit 2 (colección/sintaxis) no prueba nada.
Si una corrección posterior toca el archivo mutado, se re-corre su mutante.

- [x] 3.1 M1 clasificador de throttling: quitar `TooManyRequestsException` / tratar todo `ClientError` como throttling.
- [x] 3.2 M2 frontera `job_try < max_tries` → `<=`.
- [x] 3.3 M3 orden de ramas: `except EmbeddingThrottledError` debajo del genérico.
- [x] 3.4 M4 flip condicional del comando: quitar `WHERE status = 'failed'`. Si el test de 1.9 usa un
  repositorio falso, este mutante no puede morir: el predicado SQL debe ejercerse contra Postgres real.
- [x] 3.5 M5 filtro de loggers del exportador: quitarlo.
- [x] 3.6 M6 `max_jobs = 2`; M7 `worker.replicaCount: 2`.
- [x] 3.7 M8 `_failure_code` sin la rama `embedding_throttled`; M9 span del reintento en `ERROR`; M10 sin cerco de soft-delete.

## Fase 4 — Cierre

- [x] 4.1 `docs/planning/pendientes.md`: ítems de backlog para el botón «Reintentar» (toca permisos) y
  el presupuesto proactivo de tokens por minuto (medirlo con los logs nuevos).
- [x] 4.2 `CHANGELOG.md` `[Unreleased]`: entrada en `Fixed` (throttling) y `Added` (logs, comando,
  motivo en la tabla), sin afirmar logs en SigNoz para `values-aws`.
- [ ] 4.3 `python scripts/check-spec-citations.py` y `task ci:validate`.

La **suite completa** corre una sola vez en la fase de gates, no en apply: backend
`uv run pytest --no-cov -m "not memory"` partido por lista ordenada de archivos, y
`uv run pytest -v -o addopts="" -m memory` aparte (verbatim de `.gitlab/ci/test.yml`; hoy marca 5
archivos, con `test_xlsx_memory_ceiling.py` y `test_json_memory_ceiling.py` como los pesados); frontend `npm run test` sin correr en paralelo con el backend.
