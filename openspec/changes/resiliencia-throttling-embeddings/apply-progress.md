# Apply progress — `resiliencia-throttling-embeddings`

Mode: **Strict TDD**. Delivery: single PR, `size:exception` (user preference, recorded in tasks.md).
Artifact store: openspec. Writer: single, uncommitted tree on `feat/resiliencia-throttling-embeddings`.

## Status

| Lote | Tasks | State |
|---|---|---|
| 1 — backend resilience | 1.1-1.12 | **done** (12/12) |
| 2 — logs to SigNoz + table reason | 2.1-2.9 | **done** (9/9) |
| 3 — mutation | 3.1-3.7 | **done** (7/7) |
| 4 — closing | 4.1-4.3 | 4.1-4.2 done; 4.3 pending (gates phase) |

## TDD Cycle Evidence (Lote 1)

| Task | RED (observed) | GREEN | Triangulate / Refactor |
|---|---|---|---|
| 1.1 | 2 exhausted-throttling cases failed: base `EmbeddingAdapterError` raised instead of `EmbeddingThrottledError` (assertion via `pytest.raises`). `test_non_throttling_client_error_is_not_retried` was green at RED: it pins pre-existing single-call behaviour against an over-broad classifier (M1 kills it). | 30 passed | Skeleton (exception class, policy type, constructor kwargs) added first so RED failed on behaviour, not import |
| 1.2 | transient-recovery, warning-log (real root logger), cancellable-wait failed by behaviour | 30 passed | Added `test_backoff_wait_is_scaled_by_the_injected_jitter` (pins `_jittered`) |
| 1.3 | `KeyError: 'config'` (no botocore Config); wiring `assert 0 == 5` (default empty policy) | 47 passed (adapter, wiring, provider switch, bootstrap) | — |
| 1.4 | requeue x3 + deleted: `EmbeddingThrottledError` escaped (no `Retry`); last try: prefix `persistence_failed:` asserted against `embedding_throttled:`; classification: `job_try` kwarg absent. `test_non_throttling_ingest_failure_runs_exactly_once` green at RED (regression pin). | 24 passed | Final-try test also asserts producer→classifier (`_failure_code == "embedding_throttled"`) |
| 1.5 | `'unknown' == 'embedding_throttled'` x2; schema description missing all 12 codes | 37 passed | — |
| 1.6 | `StatusCode.ERROR != StatusCode.ERROR` (span auto-status) | 21 passed | Added `test_arq_span_marks_a_cancelled_job_as_error_without_dead_letter` (CancelledError path now handled by hand) |
| 1.7 | replica `assert 2 == 1`; `max_jobs` test green at RED (value already 1; M6 proves it) | 2 passed | — |
| 1.8 | Production code already existed (1.4), so RED was observed by MUTATION: `if job_try < max_tries` -> `if False`, exit 1 by test failure; reverted with `cp`, sha256 identical before/after (`85a999e1a155adb6`) | 1 passed (real Postgres, `KB_REQUIRE_INTEGRATION=1`) | — |
| 1.9 | **Deviation**: implementation was drafted BEFORE its tests. To still observe RED, the implementation was backed up, replaced by a behaviour-less stub with the same API, tests written and run: the 4 spec-named integration tests failed by assertion; the unit `--org-id` test failed by behaviour (stubbed guard let `main` reach Valkey). Implementation restored by `cp`, sha256 identical (`4a07a835d25426bb`). | 11 passed (4 integration on real Postgres + 7 unit) | `S608` fix (inlined SQL column list) re-verified in the focused set |
| 1.10 | N/A (docstrings/comments only) | — | — |
| 1.11 | — | ruff check 0, ruff format --check 0, mypy 0 (252 files), lint-imports 0 (3 kept) | — |
| 1.12 | — | see Work Unit Evidence | — |

## Work Unit Evidence (Lote 1)

| Evidence | Value |
|---|---|
| Focused unit set | `KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -q -p no:cacheprovider -m "not memory" <21 unit files>` -> rc=0, 276 passed |
| Focused integration set | `KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -q -p no:cacheprovider -m "not memory" <12 integration files>` -> rc=0, 95 passed, 1 skipped (pre-existing static `@pytest.mark.skip` at `test_e2e_auto_instrumentation.py:495`, file untouched by this change, exempt from the integration gate) |
| Focused set construction | grep of `run_ingest_source`, `_make_job_wrapper`, `_failure_code`, `BedrockEmbeddingAdapter`, `persistence_failed`, `PERSISTENCE_FAILURE_PREFIX`, `EmbeddingAdapterError`, `max_tries`, `worker_settings`, `ingest_document import`, `reenqueue_failed_sources`, `EmbeddingThrottledError`, `values-aws` across `tests/` -> 33 files, none `memory`-marked |
| Runtime harness | `test_throttled_ingest_succeeds_on_retry_without_duplicate_chunks` (real Postgres, real wrapper + worker + use case) and the 4 reenqueue integration tests (real Postgres, app role). The `--dry-run` against the local stack was NOT run (no local stack started in this batch). |
| Rollback boundary | adapter (`bedrock_embedding_adapter.py`, `exceptions.py`), `workers/ingest.py`, `worker_settings.py`, `api/dependencies/__init__.py`, `api/routers/sources.py`, `api/schemas/sources.py`, `ingest_document.py` (one constant + comment), `values-aws.yaml`, `ops/reenqueue_failed_sources.py`, plus their tests |

## TDD Cycle Evidence (Lote 2)

| Task | RED (observed) | GREEN | Triangulate / Refactor |
|---|---|---|---|
| 2.1 | N/A (dependency). Verified BEFORE any RED, in the installed package: `opentelemetry.instrumentation.logging.handler.LoggingHandler(level, logger_provider, log_code_attributes)` exports stdlib records through the `LoggerProvider` it receives (`emit` -> `get_logger(name, logger_provider=...)` -> `logger.emit(LogRecord(context=get_current(), ...))`). `uv lock --check` rc=0 | — | Line moved next to the other `opentelemetry-*` deps with a comment; `uv` rewrote `pyproject.toml`/`uv.lock` to LF, restored to CRLF in binary mode |
| 2.2 | 7 of 8 failed by assertion (`configure_otel built no LoggerProvider`, `assert 0 == 1` handler count). A skeleton (imports + `_LOGGER_PROVIDER`/`_LOG_HANDLER` + test reset helper) went in first so RED failed on behaviour. `test_configure_otel_survives_a_log_pipeline_failure_and_keeps_traces` (extra, not spec-cited) was green at RED: it pins "never raises" — listed for mutation | 8 passed | `test_exporter_own_loggers_are_not_exported` parametrized x3 (`opentelemetry.exporter.otlp`, `grpc`, `grpc._channel`) with a control record so an empty export cannot pass vacuously; level test runs with root at DEBUG so only the handler level filters |
| 2.3 | Born green after 2.2 (the property is the batch processor's). RED observed by MUTATION: `BatchLogRecordProcessor` -> `SimpleLogRecordProcessor` made `logger.warning` block on the export; the run never returned (>30 min against a 1 s budget), so the kill is "cannot pass", NOT an observed assertion exit — see risks | 9 passed (whole file, incl. `test_post_query_answers_normally_with_unreachable_otlp_endpoint`, whose helper now asserts the log handler is attached and whose fake use case logs a WARNING per request) | Shutdown of both providers measured 11.1 s against the 24 s bound |
| 2.4 | Born green after 2.2. RED observed by MUTATION: `addHandler(handler)` -> `handlers[:] = [handler]` -> both tests exit 1 by assertion (`assert 0 == 1` stdout handlers; stdout line absent). Restored by `cp`, sha256 identical (`234071640e9105ee`). The closed-port run also logged `Failed to export logs ... UNAVAILABLE`, so the export really failed | 2 passed | First GREEN run failed on my own over-tight `len(root.handlers) == 2` (pytest's `LogCaptureHandler`s live on root); now counts non-pytest handlers |
| 2.5 | 4 failed by assertion (`'logs' in {'traces': ...}` x3 profiles; `'logs' in <comment>`) | 6 passed; `helm template` cross-check: aws -> logs/traces `[debug]`; local + `--set otelCollector.enabled=true` -> `[otlp, debug]` | — |
| 2.6 | 1 failed by assertion (`toHaveTextContent`: generic copy rendered) | SourceList.test.tsx 30 passed | — |
| 2.7 | 17 failed (`Unable to find an accessible element with the role "button"`). `test_non_failed_row_status_chip_is_not_interactive` green at RED (pins existing behaviour) — listed for mutation | SourceTableRow.test.tsx 52 passed | Listener-cleanup test re-typed (`vi.spyOn` call-through) after `tsc` rejected the first spy shape. Mutant "drop the keydown removeEventListener" -> exit 1 by assertion (`expected [['mousedown', ...]] to deep equally contain ['keydown', handleKeyDown]`), restored by `cp`, sha256 identical (`f0ff2be3d0b1c314`) |
| 2.8 | — | see Work Unit Evidence | — |
| 2.9 | — | see Work Unit Evidence | — |

## Work Unit Evidence (Lote 2)

| Evidence | Value |
|---|---|
| Backend focused unit set | `KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -q -p no:cacheprovider -m "not memory" tests/unit/observability/ test_otel_collector_logs_pipeline.py test_values_dev_observability.py test_embedding_retry_policy_wiring.py test_iam_ses_wiring.py test_invitation_chart_wiring.py test_invitation_logging_pii.py test_query_tuning.py test_reset_dev_guards.py services/test_admin_role_audit.py` -> rc=0, 204 passed |
| Backend focused integration set | `KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -q -p no:cacheprovider -m "not memory" <9 integration files: observability/test_e2e_auto_instrumentation, test_auth_session_revocation, test_bootstrap_admin_cli, test_conversation_endpoints, test_identity_provisioning, test_query_turn, test_users_admin_role, test_users_invitation, test_users_lifecycle>` -> rc=0, 240 passed, 1 skipped (the pre-existing static `@pytest.mark.skip` of the e2e file, now at `:500` instead of `:495` because the fixture grew 5 lines; exempt as in Lote 1) |
| Backend focused set construction | grep of `configure_otel`, `configure_logging`, `api.telemetry`, `logging_config`, `otel-collector`, `values-dev`, `_reset_otel_logs_for_tests` across `tests/` (no `memory`-marked file) |
| Frontend focused set | `npx vitest run <19 files> --reporter=json` from `C:/...` (uppercase drive) -> rc=0, 19 files / 19 with assertions, 299 tests passed. Files: SourceList, SourceTableRow, SourceSyncStateRefresh, SourcesTable, SourcesTableSection, table, sources-page, SourcesPanel, SourcesPanel.retry-integration, lib/sourcesFilter, lib/sourcesSort, lib/sourcesView + guards token-ledger, components/text-field, token-contrast, no-light-mode-tokens, no-viewport-height-in-app-shell-pages, no-hardcoded-colors, native-control-themed-background |
| Static gates | backend `ruff check .` 0, `ruff format --check .` 0, `mypy src` 0 (252 files), `lint-imports` 0 (3 kept); `uv lock --check` 0. Frontend `npm run lint` 0, `npm run typecheck` 0, `npm run typecheck:e2e` 0 |
| Runtime harness | `test_log_emission_does_not_block_with_unreachable_otlp_endpoint` (real exporter, closed port + local blackhole) and `test_log_and_trace_provider_shutdown_is_bounded_with_unreachable_endpoint`; `helm template` render of the collector per profile. `/sources` render in the local stack was NOT run (no local stack started) |
| Rollback boundary | `api/telemetry.py` (+ `pyproject.toml`/`uv.lock` line), `tests/unit/observability/conftest.py` teardown, `templates/otel-collector.yaml` logs block, `values-dev.yaml` comment, `SourceList.tsx` (one map entry + `export`), new `FailureReasonDisclosure.tsx`, the failed-branch of the Estado cell in `SourceTableRow.tsx`, `types/api.ts` comment, plus their tests |

## Lote 2 — design choices and deviations

1. **Handler, not instrumentor.** `_install_log_export` builds `LoggingHandler(logger_provider=...)`
   directly. `LoggingInstrumentor` was rejected: it reads the GLOBAL logger provider, replaces the
   log-record factory and monkey-patches `logging.config`/`basicConfig`. No global
   `set_logger_provider` either: the provider is held in `telemetry._LOGGER_PROVIDER`.
2. **Never raises.** The log pipeline build is wrapped; on failure it logs a WARNING (stdout) and
   tracing stays up. Pinned by an extra test (green at RED, for mutation).
3. **Test isolation.** The handler lives on the ROOT logger and outlives a test, so
   `tests/unit/observability/conftest.py` gained an autouse teardown and the e2e fixture
   (`tests/integration/observability/test_e2e_auto_instrumentation.py`) now patches
   `OTLPLogExporter` and calls `_reset_otel_logs_for_tests()`. The helper removes EVERY
   instrumentation `LoggingHandler` from root, because that fixture configures twice (import of
   `main` + explicit call after resetting `_CONFIGURED`).
4. **Purity of `SourceTableRow`.** No test or requirement enforces "no hooks" on the row: the only
   normative purity rule (`frontera-arquitectonica-componentes-puros`) forbids fetch, the API client
   and global stores, not local state. The row's own docstring declares it hook-free, so the state
   went into a dedicated child, `components/molecules/FailureReasonDisclosure.tsx`, mounted only for
   `status === "failed"`. The row stays hook-free and non-failed rows render exactly as before.
5. **Positioning: in-flow disclosure, not a floating popover.** The sidebar "⋮" menu
   (`ConversationRowMenu` + `ConversationListItemClient`) positions an `absolute` panel inside a
   `relative` wrapper; inside `/sources` that panel would be clipped by `SourcesTable`'s
   `overflow-hidden` and `components/ui/table`'s `overflow-auto`. No existing click-driven primitive
   escapes overflow (Radix hover-card/tooltip are hover/focus surfaces; `@radix-ui/react-popover` is
   not a dependency). The panel therefore renders in normal flow inside the Estado cell: it cannot be
   clipped and needs no positioning code. The interaction model (document `mousedown` outside +
   `keydown` Escape, removed in the effect cleanup) IS reused from `ConversationListItemClient`.
   Cost: the row grows while open and the panel is as wide as the Estado cell (150 px).
6. **Spec citation fix.** `specs/ingestion-pipeline/spec.md` now cites
   `tests/integration/test_reenqueue_failed_sources.py` for the four re-enqueue behaviour tests (all
   four names resolve there). `tasks.md` task 1.9 (already `[x]`) still names the unit path; left as
   the historical record.
7. **Contradiction in `signoz-helm-deploy` delta.** The scenario "con SigNoz in-cluster los logs van
   a SigNoz" is GIVEN `values-local.yaml`, but that profile ships `otelCollector.enabled: false`
   (and `observability.enabled: false`), so `helm template -f values-local.yaml` renders no collector
   at all. The test exercises the SigNoz-on branch with the profile's own `signoz.enabled`, i.e. what
   `--set otelCollector.enabled=true` renders, and says so in its docstring. The delta's header line
   "Logs en SigNoz llegan ... en `values-local.yaml`" is likewise false as shipped.

8. **Orphan mutant process.** The 2.3 mutant run (synchronous log processor) never returned and
   could not be stopped from inside apply (background task `brjteh62q`; process inspection was
   denied). Its command ends with `cp apply2-telemetry.bak -> api/telemetry.py`. That backup was
   re-synced to the CURRENT `telemetry.py` (sha256 prefix `fb5cd31153c4525d`) so the late `cp` is a
   no-op — but ANY later edit to `telemetry.py` must re-sync that backup, or the orphan must be
   stopped first. It also holds a Python process doing blocking gRPC exports.

## Deviations and notes for the orchestrator (Lote 1)

1. **1.9 test location**: the spec cites `tests/unit/test_reenqueue_failed_sources.py` for the four
   behaviour tests. They live in `tests/integration/test_reenqueue_failed_sources.py` (same names),
   because the conditional flip must run against real Postgres (M4); `tests/unit/` keeps the CLI
   contract tests, mirroring `reingest_letter_spaced_pdfs`. The spec delta's file citation needs updating.
2. Span wrapper: for non-retry exceptions the exception event is now recorded ONCE (`escaped=True`)
   instead of twice (manual + automatic). Status ERROR and its description format are unchanged.
3. A source deleted mid-flight is fenced on the FINAL throttled try as well (no write, no
   dead-letter, returns the aborted status) — the requirement states it generally; the scenario
   only covers an intermediate try.
4. `run_ingest_source(job_try=1, max_tries=1)` defaults: any caller not passing them gets no job
   retry. The only production caller (`_ingest_source_impl`) passes `ctx["job_try"]` and `_MAX_TRIES`.
5. New `@pytest.mark.anyio`-free adapter tests: the file's existing anyio tests also run under trio;
   the new ones are asyncio-only (`asyncio_mode = "auto"`) because the cancellation property is
   asyncio's.
6. Worker policy worst case with max jitter is 148.5 s against the 150 s bound — little headroom if
   anyone raises a wait or the jitter ratio.
7. The ops command imports `_failure_code` from `api.routers.sources` (allowed by import-linter) so
   `--failure-code` uses the exact classifier the API serves.

## Fase 3 — Mutation evidence (2026-11-13)

Protocol: one mutant at a time; fresh `cp` backup + sha256 immediately before each; mutation by
script asserting exactly 1 match (binary mode, EOL preserved); focused run with output to file and
a hard `timeout` (backend through `.venv/Scripts/python.exe -m pytest --no-cov` so the timeout kills
the real process, `KB_REQUIRE_INTEGRATION=1`); revert by `cp` and sha256 compared. Harness:
`scratchpad/mut-apply.py`, `scratchpad/mut-run.sh`; per-mutant logs `scratchpad/mut-<id>.log`.
Baseline before mutating: 9 files, rc=0, 112 passed. All FAILED rows below are assertion
failures (no collection errors).

| Id | File | Mutation | Killing test(s) | rc | Result | Hash restored |
|---|---|---|---|---|---|---|
| M1a | `bedrock_embedding_adapter.py` | drop `TooManyRequestsException` from the throttling set | `test_exhausted_throttling_raises_embedding_throttled_error[TooManyRequestsException]` (+ warning-log test) | 1 | killed | yes |
| M1b | `bedrock_embedding_adapter.py` | `_is_throttling` returns `True` (every `ClientError`) | `test_non_throttling_client_error_is_not_retried` | 1 | killed | yes |
| M2 | `workers/ingest.py` | `job_try < max_tries` -> `<=` | `test_last_try_of_embedding_throttling_marks_failed_with_its_own_prefix` | 1 | killed | yes |
| M3 | `workers/ingest.py` | `except EmbeddingThrottledError` -> `except ()` (equivalent to placing it below the generic branch) | requeue x3, deleted-source, last-try tests (5) | 1 | killed | yes |
| M3b | `workers/ingest.py` | `except EmbeddingThrottledError` -> `except Exception` (over-broad retry) | `test_non_throttling_ingest_failure_runs_exactly_once` + 2 classification tests | 1 | killed | yes |
| M4 | `ops/reenqueue_failed_sources.py` | flip without `status = 'failed'` | `test_reenqueue_skips_sources_that_are_not_failed_at_write_time` (real Postgres) | 1 | killed | yes |
| M5 | `api/telemetry.py` | exporter-own-loggers filter not attached | `test_exporter_own_loggers_are_not_exported` x3 | 1 | killed | yes |
| M5b | `api/telemetry.py` | never-raises guard `except Exception` -> `except ZeroDivisionError` | `test_configure_otel_survives_a_log_pipeline_failure_and_keeps_traces` | 1 | killed | yes |
| M5c | `api/telemetry.py` | `BatchLogRecordProcessor` -> `SimpleLogRecordProcessor` | `test_log_emission_does_not_block_with_unreachable_otlp_endpoint` (ORIGINAL test) | 124 | **not bounded** (timeout, not a kill) | yes |
| M5c | `api/telemetry.py` | same | same test, STRENGTHENED (see below) | 1 | killed (both params, ~13 s) | yes |
| M6 | `worker_settings.py` | `max_jobs = 2` | `test_worker_processes_one_job_at_a_time` | 1 | killed | yes |
| M7 | `values-aws.yaml` | `worker.replicaCount: 2` | `test_values_aws_runs_a_single_worker_replica` | 1 | killed | yes |
| M8 | `api/routers/sources.py` | `embedding_throttled` branch -> `if False` | `test_failure_code_classifies_embedding_throttling_as_its_own_sentinel` + closed-set param | 1 | killed | yes |
| M9 | `worker_settings.py` | `isinstance(exc, Retry)` -> `False` (retry span gets ERROR) | `test_arq_span_marks_a_deferred_retry_without_error_status` | 1 | killed | yes |
| M10 | `workers/ingest.py` | soft-delete fence in `_write_status_unless_deleted` -> `if False` | `test_embedding_throttling_does_not_requeue_a_deleted_source` | 1 | killed | yes |
| F1 | `SourceList.tsx` | `embedding_throttled` copy key renamed (falls to generic) | `test_failure_reason_embedding_throttled_never_sends_to_overwrite_or_claims_the_file_was_read` (1 file reported, 1 failed / 29 passed) | 1 | killed | yes |
| F2 | `SourceList.tsx` | throttled copy gains "Elegí «Sobrescribir»." | same test (`not.toHaveTextContent`) | 1 | killed | yes |

Skipped by instruction: mutants on `FailureReasonDisclosure.tsx` / `SourceTableRow.tsx` (design
under review), so `test_non_failed_row_status_chip_is_not_interactive` remains proven only by its
green-at-RED pin, not by mutation.

**Test strengthened (test-only).** `test_log_emission_does_not_block_with_unreachable_otlp_endpoint`
could not kill a blocking pipeline: with a synchronous processor each `logger.warning` waits up to the
exporter's 10 s deadline, so 500 logs take ~83 min before `elapsed` is compared (rc=124 under a 120 s
timeout; >30 min in Lote 2). The emission now runs in a daemon thread joined with a 5 s bound
(`_emit_logs_bounded`), and the test asserts that it finished and did not raise before comparing
against the 1 s budget. Unmutated: 9 passed (whole file). Mutated: killed by assertion.

Mapping note: the brief mapped `test_non_throttling_ingest_failure_runs_exactly_once` to M3. The
literal M3 (branch order) cannot affect a non-throttling failure; that test is killed by M3b
(over-broad throttling branch).

Final state: every mutated file has its pre-mutation sha256; no Python process left running.
Backend static gates after the test edit: `ruff check .` 0, `ruff format --check .` 0, `mypy src` 0,
`lint-imports` 0 (3 kept).

## Fase 4 — Docs (2026-11-13)

- `docs/planning/pendientes.md` (CRLF preserved, +23): I-09 «Reintentar» button (endpoint with
  permission check, Grande), I-10 proactive tokens-per-minute budget (Medio), I-11 throttled job with
  many sub-batches ending as `timeout_failed` without retry (inferred from code, not observed).
- `CHANGELOG.md` `[Unreleased]` (CRLF preserved, +36): block under `Added` and bullet under `Fixed`.
  States that with `values-aws.yaml` the collector's logs pipeline exports to `debug` only.
- `specs/signoz-helm-deploy/spec.md`: removed the false claim that logs reach SigNoz with
  `values-local.yaml`; scenario reworded to the `signoz.enabled` branch rendered only with the
  collector enabled; verifier test name unchanged and consistent (its docstring already said so).
- `tasks.md`: dated note on 1.9 pointing to `tests/integration/test_reenqueue_failed_sources.py`.
- 4.3 (`check-spec-citations.py`, `task ci:validate`) NOT run here: belongs to the gates phase.

## Popover para el motivo de falla (2026-11-16)

Decisión del usuario: el panel en flujo dentro de la celda `Estado` (150 px) convertía la copia en
una columna alta y estiraba la fila. Se reemplazó por un popover de Radix renderizado en portal.

- Dependencia: `@radix-ui/react-popover@^1.1.18` (resuelta 1.1.18). Se eligió 1.1.18 y no la
  `latest` 1.3.1 porque comparte exactamente las versiones internas de `react-hover-card@1.1.18`
  (`primitive 1.1.4`, `popper 1.3.2`, `dismissable-layer 1.1.14`, `slot 1.3.0`): el lockfile solo
  agrega la entrada del paquete (+38 líneas), sin duplicar internos. CRLF preservado.
- `components/ui/popover.tsx` (nuevo): wrapper con la forma de `hover-card.tsx`, contenido en
  `PopoverPrimitive.Portal`.
- `FailureReasonDisclosure.tsx` reescrito: el chip «Fallido» es `PopoverTrigger asChild` sobre un
  `<button>`; contenido `side="bottom"`, `align="start"`, `collisionPadding={16}`, `w-80` con
  `max-w-[var(--radix-popover-content-available-width)]` (sin `vw`, por el guard
  `no-viewport-width-in-app`). Se borraron los listeners manuales de `document`: Radix maneja
  Escape, clic fuera, retorno de foco y `aria-expanded`/`aria-controls`.
- `SourceTableRow.tsx`: solo comentarios; sigue sin hooks.
- Tests (TDD): RED por aserción en dos tests (panel dentro de la fila; sin wrapper de popper).
  `test_failed_row_reason_panel_removes_its_document_listeners_on_unmount` se reemplazó por
  `test_failed_row_reason_popover_disappears_when_the_row_unmounts_while_open` (comportamiento, no
  espías); el nombre viejo no estaba citado en ningún spec.
- Spec delta `sources-management`: requirement aclara que el disparador vive en `Estado` y el panel
  es flotante; escenario nuevo de clic fuera / desmontaje. CHANGELOG: una línea.
- Dirigidos: 19 archivos esperados, 19 con aserciones, 320/320. `lint`, `typecheck`,
  `typecheck:e2e`: 0.
- Mutación (7 mutantes, todos muertos por aserción, hash restaurado): trigger en filas no fallidas;
  sin los 8 caracteres del id; sin `title` con el id completo; `failureReasonFor(null)`; popover
  siempre abierto; nunca abierto; sin portal.
