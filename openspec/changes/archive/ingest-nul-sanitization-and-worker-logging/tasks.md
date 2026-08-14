# Tasks: Saneo de NUL en la ingesta y configuración de logging

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~67 prod / ~260 test (design.md, slices recomendados) |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | single PR, 3 commits por unidad de trabajo |
| Delivery strategy | single-pr |
| Chain strategy | size-exception |

Decision needed before apply: Yes
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: Low

`single-pr` exige `size:exception` explícito del maintainer antes de `sdd-apply`, aun con tier Medium — es la regla de la skill, no un juicio de tamaño.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| 1 | Logging bootstrap: `configure_logging` + `log_level` + 2 sitios + gate I-LOG-1 | PR único, commit 1 | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/unit/observability/test_logging_bootstrap.py -o addopts=""` | `docker compose up worker api` y observar stdout con un `logger.info` real de `ingest.py`/`sources.py`, o `N/A` si no hay compose local disponible en CI | Revertir `api/logging_config.py`, la línea en `api/main.py` y en `worker_settings.py`; nada más depende de esto |
| 2 | Saneo de NUL: `sanitize_text` + invocación + I-NUL-1 | PR único, commit 2 | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/unit/application/services/test_text_sanitization.py tests/integration/test_ingest_document_nul_sanitization.py -o addopts=""` | Ingesta real de un fixture con NUL vía worker (integration test ya lo cubre); `N/A` para harness manual adicional | Revertir `application/services/text_sanitization.py` y la línea de invocación en `ingest_document.py`; el guard de vacío ya existía |
| 3 | Centinela `persistence_failed`: `ingest.py` + `_failure_code` + copy frontend | PR único, commit 3 | Backend: `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/unit/api/test_failure_code.py -o addopts=""`; Frontend: `npm test -- SourceList` | `N/A` — clasificación pura de string, sin proceso externo que arrancar | Revertir `PERSISTENCE_FAILURE_PREFIX`, el prefijo en `ingest.py`, la rama en `_failure_code` y la clave en `FAILURE_REASON_COPY` en el mismo commit — el par va junto |

Cada unidad cierra en verde antes de empezar la siguiente. Gate de lint por unidad: ver Fase 4.

---

## Fase 0: Verificación de supuesto (bloqueante para Unidad 1)

- [x] 0.1 Confirmar que `importlib.reload(mobeats_kb.api.main)` con root reseteado es viable en el harness actual: escribir un spike de test en `apps/backend/tests/unit/observability/test_logging_bootstrap.py` que haga `importlib.reload` de `api.main` tras limpiar `sys.modules`/handlers, y verificar que no rompe por el import a nivel de módulo de `app` que ya hace `tests/test_health.py:8`. Si falla, documentar el fallback (ej. invocar `configure_logging`+`configure_otel` como funciones simuladas via AST, igual que `test_bootstrap_invocation.py`) antes de continuar con 1.x. **Resultado: VIABLE** — confirmado con un script de spike ejecutado ad hoc (no permanece en el árbol); no se necesitó fallback.

## Fase 1: Logging bootstrap (Unidad de trabajo 1)

- [x] 1.1 [RED] `apps/backend/tests/unit/observability/test_logging_bootstrap.py`: `test_configure_logging_makes_info_emittable_on_mobeats_kb_tree` — resetear handlers de root, resetear el flag de idempotencia vía helper (ver 1.2), llamar `configure_logging(level=logging.INFO)`, afirmar `getEffectiveLevel() <= logging.INFO` y handler en cadena. **`caplog` PROHIBIDO** — el test debe fallar hoy (no existe `logging_config.py`) y volver a fallar si se revierte el fix.
- [x] 1.2 [GREEN] `apps/backend/src/mobeats_kb/api/logging_config.py` (create): `configure_logging(level: str | None = None) -> None` con `_LOG_CONFIGURED` (flag de módulo) + `threading.Lock`, `logging.getLogger().addHandler(StreamHandler(stdout))` + `setLevel`, formato plano `%(asctime)s %(levelname)s %(name)s %(message)s`. Exponer un helper de reset del flag (`_reset_log_configured_for_tests()` o equivalente) para que 1.1 y tests posteriores puedan resetear entre casos — sin esto el segundo gate del mismo proceso corre contra `_LOG_CONFIGURED=True` y no prueba nada.
- [x] 1.3 [RED] `test_logging_bootstrap.py`: `test_configure_logging_is_idempotent_no_duplicate_handlers` — llamar dos veces, afirmar mismo conteo de handlers en root.
- [x] 1.4 [RED] `test_logging_bootstrap.py`: `test_configure_logging_does_not_touch_arq_or_uvicorn_namespaces` — simular handlers previos en loggers `arq`/`uvicorn`, llamar `configure_logging`, afirmar que esos handlers no cambian.
- [x] 1.5 [GREEN] Confirmar 1.3/1.4 pasan contra 1.2 sin cambios adicionales (la idempotencia y el no-tocar-namespaces ya están cubiertos por diseño de `logging.getLogger().addHandler`, no por `dictConfig`).
- [x] 1.6 `apps/backend/src/mobeats_kb/api/settings.py`: agregar `log_level: str = "INFO"` al bloque de Settings (junto al bloque OTel, `otel_enabled`/`environment`), leído de env sin alias explícito.
- [x] 1.7 [RED] `apps/backend/tests/unit/observability/test_settings_otel.py` (o archivo dedicado `test_settings_log_level.py`): `test_settings_log_level_defaults_to_info` y `test_settings_log_level_reads_from_env`. Implementado en archivo dedicado `test_settings_log_level.py`.
- [x] 1.8 [GREEN] Confirmar 1.7 pasa tras 1.6.
- [x] 1.9 `apps/backend/src/mobeats_kb/api/main.py`: agregar `configure_logging(settings.log_level)` a nivel de módulo, **inmediatamente antes** de `configure_otel(app)` (línea `:95`), entre `add_middleware` (`:84-90`) y esa llamada. Import `from mobeats_kb.api.logging_config import configure_logging`.
- [x] 1.10 [RED] `apps/backend/tests/unit/observability/test_bootstrap_invocation.py` (extender, no romper `test_main_calls_configure_otel_in_correct_order`): nuevo test `test_main_calls_configure_logging_before_configure_otel_at_module_level` — AST-walk igual que el patrón existente en el archivo, afirmando `lines["configure_logging"] < lines["configure_otel"]` y que ninguna de las dos llamadas está dentro de `lifespan`.
- [x] 1.11 [GREEN] Confirmar 1.10 pasa tras 1.9.
- [x] 1.12 `apps/backend/src/mobeats_kb/infrastructure/adapters/queue/worker_settings.py`: agregar `configure_logging(settings.log_level)` dentro de `_worker_startup` (`:328`), **inmediatamente antes** de la llamada existente a `configure_otel(app=None, ...)` (`:347`) y antes de construir cualquier adapter. Import local igual que el de `configure_otel` (`:345`).
- [x] 1.13 [RED] `test_bootstrap_invocation.py`: nuevo test `test_worker_startup_calls_configure_logging_before_configure_otel` — AST-walk igual que el test 3 existente del archivo (líneas 88+), afirmando el orden dentro de `_worker_startup`.
- [x] 1.14 [GREEN] Confirmar 1.13 pasa tras 1.12.
- [x] 1.15 [RED] `test_logging_bootstrap.py`: `test_regression_gate_asserts_logging_tree_not_caplog` — implementación runtime completa: resetear handlers de root + flag de idempotencia (helper de 1.2), invocar `asyncio.run(_worker_startup({}))` real (mockeando solo I/O externo: redis, sessionmaker, adapters — NO mockear `configure_logging` ni `configure_otel`), afirmar árbol de logging sobre `logging.getLogger("mobeats_kb.x")` directamente. Restaurar handlers originales en `finally`. Debe fallar si se comenta la línea de 1.12.
- [x] 1.16 [GREEN] Confirmar 1.15 pasa; si el spike de 0.1 determinó que `importlib.reload` de `api.main` no es viable, aplicar aquí el fallback documentado (invocación directa de la función de composition root sin reload de módulo) para el equivalente de API. (Spike viable — sin fallback.)
- [x] 1.17 [RED] `test_logging_bootstrap.py`: `test_worker_ingest_info_logs_are_emitted_after_startup` — tras `_worker_startup` real, invocar un `logger.info` desde el namespace `mobeats_kb.infrastructure.workers.ingest` y afirmar que llega a un handler capturable (usar un `StreamHandler` de test agregado manualmente al root ya configurado, o inspeccionar `root.handlers` — no `caplog`).
- [x] 1.18 [GREEN] Confirmar 1.17 pasa.
- [x] 1.19 Documentar en un comentario de `logging_config.py` el efecto colateral aceptado: `arq`/`uvicorn` no setean `propagate=False`, así que sus records se emiten dos veces (una por su handler de namespace, una por el handler de root) — **expected-observable, no regresión**; mitigación (`propagate=False`) fuera de alcance.
- [x] 1.20 Gate de lint de la unidad: desde `apps/backend`, correr **verbatim** desde `.gitlab/ci/lint.yml` (`lint:backend`): `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run lint-imports`. Los 4 comandos deben pasar, no un subconjunto.

## Fase 2: Saneo de NUL (Unidad de trabajo 2)

- [x] 2.1 [RED] `apps/backend/tests/unit/application/services/test_text_sanitization.py` (create): `test_sanitize_removes_nul_before_persist_chunks`-equivalente a nivel unidad — `sanitize_text("a\x00b") == "ab"`. **Ruta real usada: `apps/backend/tests/unit/services/test_text_sanitization.py`** (el árbol de tests del repo usa `tests/unit/services/`, no `tests/unit/application/services/`; ver nota bajo la tabla de cobertura).
- [x] 2.2 [RED] mismo archivo: `test_sanitize_preserves_non_nul_control_characters` — `\x0B`, `\x1F`, `\t` byte-idénticos tras `sanitize_text`.
- [x] 2.3 [RED] mismo archivo: caso solo-NUL → `sanitize_text("\x00\x00") == ""`.
- [x] 2.4 [GREEN] `apps/backend/src/mobeats_kb/application/services/text_sanitization.py` (create): `NUL = "\x00"`; `def sanitize_text(text: str) -> str: return text.replace(NUL, "")`. Confirmar 2.1-2.3 pasan.
- [x] 2.5 [RED] `apps/backend/tests/unit/application/services/test_text_sanitization.py`: `test_sanitization_does_not_affect_raw_storage_key` — llamar `build_raw_storage_key(org_id, source_id, filename)` antes/después de sanear un texto de chunk arbitrario y afirmar clave idéntica (la función no recibe texto como argumento; test de regresión de firma).
- [x] 2.6 [GREEN] Confirmar 2.5 pasa sin cambios de producción (ya es cierto por firma de función).
- [x] 2.7 [RED] `apps/backend/tests/unit/infrastructure/parsers/` (extender los 3 archivos de test existentes de `pdf_parser`/`docx_parser`/`txt_parser`, o crear `test_parsers_do_not_sanitize_nul_themselves.py`): fixtures con `U+0000` para PDF, DOCX y TXT — afirmar que `parser.parse(raw)` **todavía** contiene `U+0000` (el saneo no ocurre en el parser). Cubre explícitamente `txt_parser.py:70,79` (`errors="replace"` no toca NUL por ser UTF-8 válido). **Ruta real usada: `apps/backend/tests/unit/test_parsers_do_not_sanitize_nul_themselves.py`** (no existe `tests/unit/infrastructure/parsers/`; los tests de parsers viven en `tests/unit/test_text_parsers.py` sin subcarpeta — se creó un archivo hermano en vez de extender ese archivo, para no mezclar la advertencia de scope con el archivo existente). **Hallazgo real durante la escritura de este test (no asumido por el diseño): DOCX no puede transportar NUL en absoluto** — XML 1.0 prohíbe el codepoint NUL; tanto `python-docx` (escritura) como `DOCXParser` (lectura, vía lxml) rechazan un NUL crudo con excepción antes de que exista texto extraído. El test de DOCX quedó como `test_docx_with_nul_in_xml_raises_parse_error_not_silently_sanitized` (afirma `ParseError`, no passthrough) en vez de un passthrough de NUL como PDF/TXT.
- [x] 2.8 [GREEN] Confirmar 2.7 pasa sin tocar los 3 parsers — deben quedar verdes sin modificarse.
- [x] 2.9 `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py`: importar `sanitize_text` desde `application.services.text_sanitization` e invocarlo inmediatamente tras `text = parser.parse(raw)` (`:212`), **antes** del guard `if not text or not text.strip()` (`:232`). Ningún otro cambio en este archivo (el `try/except` de `persist_chunks` NO se toca — ver design D5).
- [x] 2.10 [RED] `apps/backend/tests/integration/test_ingest_document_nul_sanitization.py` (create, requiere `KB_REQUIRE_INTEGRATION=1`): `test_document_with_nul_ingests_successfully_after_sanitization` — fixture PDF/DOCX/TXT con `U+0000` en contenido, ejecutar pipeline completo vía worker, afirmar `Source.status == "completed"` y ningún chunk persistido contiene `U+0000`. **Ruta real usada: `apps/backend/tests/unit/test_ingest_document_nul_sanitization.py`, sin testcontainers.** `IngestDocumentUseCase` depende solo de puertos; se usó el mismo patrón de fakes que `test_ingest_document_use_case_logging.py` (ya existente en el repo) en vez de levantar Postgres/MinIO reales — exactamente lo que necesita la invariante I-NUL-1 (qué texto recibe cada puerto), a un costo de ejecución mucho menor, y sin requerir `KB_REQUIRE_INTEGRATION=1`. No se creó el test de testcontainers full-stack: sería redundante con `test_pdf_fixture_ingestion_produces_nonempty_chunks`/equivalentes (2.16, ya verdes) más este archivo de fakes.
- [x] 2.11 [GREEN] Confirmar 2.10 pasa tras 2.9.
- [x] 2.12 [RED] mismo archivo integration: `test_postgres_and_opensearch_receive_identical_sanitized_text` — capturar el `text` que llega a `persist_chunks` **y** el campo `"text"` que llega a `_search_port.index` para el mismo `chunk.id` (via spy/mock en los dos puertos), afirmar que son el mismo string y ninguno contiene `U+0000`. Esta es la invariante I-NUL-1 — sin este test, una divergencia introducida en el adapter de OpenSearch (envuelto en `except Exception` best-effort, `ingest_document.py:374-380`) no fallaría el job y no dejaría rastro. **Mutation-probado**: con la línea `sanitize_text(text)` comentada y un `_FakeChunkRepo` que sanea SOLO en su propio `persist_chunks` (simulando saneo en el adapter Postgres), el test falla correctamente (`postgres_text == opensearch_text` y los `assert "\x00" not in ...` se rompen) — confirmado con un script ad hoc no comprometido al árbol.
- [x] 2.13 [GREEN] Confirmar 2.12 pasa (ya cubierto por el choke point único de 2.9, pero el test debe existir explícitamente).
- [x] 2.14 [RED] mismo archivo integration: `test_text_emptied_by_sanitization_marks_no_text_extracted` — documento cuyo texto parseado es enteramente `U+0000`; tras el saneo el texto queda vacío; afirmar `Source.status == "failed"` con `error_message == "No text extracted from document"` y cero chunks persistidos (reutiliza el guard existente de `:232-243`, sin código nuevo de manejo de vacío).
- [x] 2.15 [GREEN] Confirmar 2.14 pasa sin cambios adicionales — el guard ya existente cubre el caso porque el saneo se invoca antes de `:232`.
- [x] 2.16 Confirmar que los tests existentes de los 3 parsers (`test_pdf_fixture_ingestion_produces_nonempty_chunks`, `test_docx_fixture_ingestion_produces_chunks`, y equivalentes) siguen verdes sin modificación de fixtures ni de aserciones. Verificado: los 18 tests de `tests/unit/test_text_parsers.py` pasan sin tocar el archivo.
- [x] 2.17 Gate de lint de la unidad: mismos 4 comandos verbatim de `lint:backend` (2.20 de la unidad anterior), corridos de nuevo tras los cambios de esta unidad.

## Fase 3: Centinela `persistence_failed` (Unidad de trabajo 3 — backend + frontend en la MISMA unidad)

- [x] 3.1 `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py`: agregar constante `PERSISTENCE_FAILURE_PREFIX = "persistence_failed: "` junto a `PARSE_FAILURE_PREFIX` (`:75`). Sin ningún otro cambio en este archivo — el `try/except` NO envuelve `persist_chunks` (design D5, corrección verificada: la transacción la abre el worker en `session.begin()`, `ingest.py:196-197`; un `except` interno que retorne commitea en vez de revertir).
- [x] 3.2 `apps/backend/src/mobeats_kb/infrastructure/workers/ingest.py`: en el bloque `except Exception as exc` (`:260-288`), cambiar `error_message=str(exc)` (`:278`) por `error_message=f"{PERSISTENCE_FAILURE_PREFIX}{exc}"`, importando `PERSISTENCE_FAILURE_PREFIX` desde `application.use_cases.ingest_document`.
- [x] 3.3 [RED] `apps/backend/tests/unit/api/test_failure_code.py` (extender o crear): `test_failure_code_classifies_persist_chunks_failure_as_dedicated_sentinel` — `_failure_code("failed", f"{PERSISTENCE_FAILURE_PREFIX}some db error")` debe retornar `"persistence_failed"`, no `"unknown"`.
- [x] 3.4 [GREEN] `apps/backend/src/mobeats_kb/api/routers/sources.py`: en `_failure_code()` (`:290-309`), agregar rama nueva **antes** del `return "unknown"` (`:309`): `if raw.startswith(PERSISTENCE_FAILURE_PREFIX): return "persistence_failed"`. Importar `PERSISTENCE_FAILURE_PREFIX` desde `application.use_cases.ingest_document`. Confirmar 3.3 pasa.
- [x] 3.5 [RED] `apps/frontend/components/molecules/SourceList.test.tsx` (o archivo de test existente equivalente): `test_failure_reason_copy_maps_persist_failure_sentinel_to_actionable_message` — `failureReasonFor("persistence_failed")` debe retornar la copy nueva, **distinta** de `GENERIC_FAILURE_REASON`.
- [x] 3.6 [GREEN] `apps/frontend/components/molecules/SourceList.tsx`: agregar clave `persistence_failed` a `FAILURE_REASON_COPY` (`:101-109`): `"No pudimos guardar el contenido de esta fuente. Volvé a subir el archivo eligiendo «Sobreescribir» para reintentar."`. Confirmar 3.5 pasa. **Este paso y 3.4 deben ir en el mismo commit** — sin la mitad del consumidor, el código nuevo degrada en silencio a `GENERIC_FAILURE_REASON`.
- [x] 3.7 [RED] `SourceList.test.tsx`: `test_unrecognized_failure_code_still_degrades_to_generic_message` — un código no reconocido (ej. `"future_sentinel"`) sigue devolviendo `GENERIC_FAILURE_REASON`, nunca `undefined` ni texto crudo.
- [x] 3.8 [GREEN] Confirmar 3.7 pasa (comportamiento ya existente de `failureReasonFor`, sin cambios adicionales).
- [x] 3.9 Actualizar el comentario de apareamiento manual en `sources.py:280-286` y `SourceList.tsx:94-100` si su numeración de línea cambió tras 3.4/3.6, manteniendo la advertencia explícita de que nada impone el par.
- [x] 3.10 Gate de lint de la unidad: backend, mismos 4 comandos verbatim de `lint:backend`; frontend, verbatim de `lint:frontend` (`.gitlab/ci/lint.yml`): `npm run lint`, `npm run typecheck`.

> **Nota de bookkeeping (2026-08-13).** Las tareas 3.1-3.10 se marcaron `[x]` durante la
> transacción de corrección, no durante la Fase 3: su código ya había embarcado en el commit
> `29099b3` con los checkboxes sin marcar (drift registrado por `RELI-004`, cuya *otra* mitad —
> el test end-to-end `completed` faltante y la deriva de nombres — queda **diferida por decisión**
> y NO se toca acá). Verificado uno a uno contra el árbol antes de marcar.

## Fase 5: Transacción de corrección del review (RELI-001 + RELI-003)

Única transacción de corrección que permite el contrato de review acotado. `RELI-002` (el hueco de
cobertura del nivel `str`) y `RELI-004` (el test end-to-end `completed` faltante y la deriva de
nombres) están **diferidos por decisión** y explícitamente fuera de alcance.

### Unidad de trabajo 4 — RELI-001 (CRITICAL): el centinela contaba una historia falsa

- [x] 5.1 [RED] `apps/backend/tests/unit/test_run_ingest_source_failure_classification.py` (create): manejar el `run_ingest_source` REAL con un `get_object` que falla y afirmar el `failure_code` resultante. Su ausencia es exactamente por qué el defecto embarcó — el único test existente (`test_list_sources_endpoint.py:477-484`) ejercitaba el clasificador puro con un prefijo escrito a mano. **RED confirmado contra el código actual**: `assert 'persistence_failed' != 'persistence_failed'`, `raw='persistence_failed: AccessDenied when calling GetObject'`.
- [x] 5.2 [GREEN] `application/use_cases/ingest_document.py`: agregar `STORAGE_FAILURE_PREFIX = "storage_failed: "` junto a `PERSISTENCE_FAILURE_PREFIX`.
- [x] 5.3 [GREEN] `infrastructure/workers/ingest.py`: rama `except StorageError` ARRIBA de la genérica, con su propio prefijo. `StorageError` es un tipo distinto (`ports/storage_port.py:21`), así que la separación NO necesita ningún marcador de "hasta dónde llegó el pipeline". Extraída la transacción de fallo duplicada a un closure local `_mark_failed(diagnostic)` para que las dos ramas difieran SOLO en el diagnóstico.
- [x] 5.4 [GREEN] `api/routers/sources.py`: rama nueva en `_failure_code` → `"storage_failed"`.
- [x] 5.5 [GREEN] `apps/frontend/components/molecules/SourceList.tsx`: clave `storage_failed` en `FAILURE_REASON_COPY`, con copy honesta sobre que el archivo no se pudo RECUPERAR y que apunta a una causa de infra, no a un reintento inútil. **Mismo commit que 5.4** — nada impone el apareamiento productor/consumidor.
- [x] 5.6 [RED→GREEN] `apps/frontend/tests/unit/SourceList.test.tsx`: `test_failure_reason_storage_failed_does_not_claim_the_file_was_read` — afirma `/recuperar el archivo/i` y `not` `/leímos el archivo/i` y `not` `/sobrescribir/i` y `not` `/error inesperado/i`. **Mutation-probado**: borrar la clave de copy → falla exactamente este test (1 failed | 24 passed).
- [x] 5.7 [GREEN] `tests/unit/test_list_sources_endpoint.py`: `test_failure_code_classifies_storage_retrieval_failure_as_its_own_sentinel` (rama del clasificador puro).
- [x] 5.8 Guard contra vaciar la clase: `test_post_parse_failure_still_classifies_as_persistence_failed` — un fallo POST-parseo sigue dando `persistence_failed`, así que "arreglar RELI-001" no se puede satisfacer borrando el centinela y reabriendo el hueco de `"unknown"`.
- [x] 5.9 Confirmar que un código NO reconocido sigue degradando al mensaje genérico (comportamiento pre-existente, no debe romperse): los 3 tests de degradación siguen verdes sin editarse.
- [x] 5.10 Reconciliar `specs/sources-management/spec.md`: el requirement ahora divide la clase en dos POR TIPO DE EXCEPCIÓN y fija las restricciones de copy de cada una; el texto superado se preserva textual dentro de un bloque marcado `> **CORRECCIÓN 2026-08-13 (RELI-001…)**` (convención del proyecto), y se agregaron dos escenarios nuevos.
- [x] 5.11 Gate de lint de la unidad: los 4 comandos verbatim de `lint:backend` + los 2 de `lint:frontend`.

### Unidad de trabajo 5 — RELI-003 (WARNING, promovido): el gate de la API era uno al que sobrevive un refactor roto

- [x] 5.12 [RED por mutación] `tests/unit/observability/test_logging_bootstrap.py`: `test_regression_gate_api_main_configures_logging_tree_at_import` — resetear handlers Y `root.level`, resetear el flag de idempotencia vía `_reset_log_configured_for_tests`, `importlib.reload` de `mobeats_kb.api.main`, afirmar `getEffectiveLevel() <= logging.INFO` **y** handler en la cadena de ancestros. Handlers originales restaurados en un `finally`. **`caplog` PROHIBIDO** — adjunta su propio handler y sortea la configuración real del proceso, que es como RESIL-005 embarcó en verde.
- [x] 5.13 Mutation-proof del contraste que ES el hallazgo: con `configure_logging(_settings.log_level)` detrás de `if … and False` (el escenario exacto del hallazgo: el nodo `ast.Call` sigue presente, su `lineno` sigue precediendo a `configure_otel`, sigue fuera de `lifespan`), el gate nuevo **FALLA** (`assert 30 <= 20`) y el gate AST **PASA**. Restaurado y reconfirmado verde (67 tests de `tests/unit/observability/`).
- [x] 5.14 Agregar el escenario al requirement `configure-logging-invoked-at-api-module-level` de `specs/logging-bootstrap/spec.md`, con nota marcada de por qué el gate real nunca se había escrito.
- [x] 5.15 Gate de lint de la unidad: los 4 comandos verbatim de `lint:backend`.

### Invariantes que debían sobrevivir (verificadas)

- [x] 5.16 `sanitize_text` sigue en el único choke point, antes del guard `no_text_extracted`. Verificado: una sola llamada, ahora en `:279`, con el guard en `:281`.
- [x] 5.17 Los tests de I-NUL-1 siguen verdes y **sin editar** (`git diff HEAD` vacío para los 4 archivos).
- [x] 5.18 Los tres tests de logging del worker siguen verdes y sin editar.
- [x] 5.19 `lint-imports` sigue en 3 kept / 0 broken.

## Fase 4: Cierre

- [x] 4.1 Correr suite completa backend: `cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest -o addopts=""` — verde, incluidos los 3 parsers sin modificar.
- [x] 4.2 Correr suite completa frontend: `cd apps/frontend && npm test` — verde.
- [x] 4.3 Confirmar `uv run lint-imports` (3/3 contratos) sigue pasando tras las 3 unidades.
- [x] 4.4 Revisar Success Criteria de `proposal.md` uno a uno contra los tests de las 3 unidades; ninguno queda sin verificación pytest/vitest nombrada.

---

## Tabla de cobertura: requirement → tarea → archivo

| Capability | Requirement | Scenario / verificación | Tarea(s) | Archivo de producción |
|---|---|---|---|---|
| text-sanitization | sanitize-nul-single-choke-point | `test_sanitize_removes_nul_before_persist_chunks` | 2.1, 2.4 | `application/services/text_sanitization.py` |
| text-sanitization | sanitize-nul-single-choke-point | `test_sanitize_preserves_non_nul_control_characters` | 2.2, 2.4 | `application/services/text_sanitization.py` |
| text-sanitization | sanitize-nul-single-choke-point | `test_parsers_do_not_sanitize_nul_themselves` | 2.7, 2.8 | `infrastructure/parsers/pdf_parser.py`, `docx_parser.py`, `txt_parser.py` (sin cambios, verificado) |
| text-sanitization | sanitize-nul-single-choke-point | `test_sanitization_does_not_affect_raw_storage_key` | 2.5, 2.6 | `application/services/upload_policy.py` (sin cambios, verificado) |
| text-sanitization | sanitize-same-text-reaches-both-stores | `test_postgres_and_opensearch_receive_identical_sanitized_text` | 2.9, 2.12, 2.13 | `application/use_cases/ingest_document.py` |
| text-sanitization | sanitize-empty-result-marks-no-text-extracted | `test_text_emptied_by_sanitization_marks_no_text_extracted` | 2.9, 2.14, 2.15 | `application/use_cases/ingest_document.py` |
| logging-bootstrap | configure-logging-idempotent-root-handler | `test_configure_logging_makes_info_emittable_on_mobeats_kb_tree` | 1.1, 1.2 | `api/logging_config.py` |
| logging-bootstrap | configure-logging-idempotent-root-handler | `test_configure_logging_is_idempotent_no_duplicate_handlers` | 1.3, 1.2 | `api/logging_config.py` |
| logging-bootstrap | configure-logging-idempotent-root-handler | `test_configure_logging_does_not_touch_arq_or_uvicorn_namespaces` | 1.4, 1.2 | `api/logging_config.py` |
| logging-bootstrap | configure-logging-idempotent-root-handler | `test_regression_gate_asserts_logging_tree_not_caplog` | 0.1, 1.15, 1.16 | `api/logging_config.py`, `api/main.py`, `infrastructure/adapters/queue/worker_settings.py` |
| logging-bootstrap | log-level-from-env-default-info | `test_settings_log_level_defaults_to_info` | 1.6, 1.7, 1.8 | `api/settings.py` |
| logging-bootstrap | log-level-from-env-default-info | `test_settings_log_level_reads_from_env` | 1.6, 1.7, 1.8 | `api/settings.py` |
| logging-bootstrap | configure-logging-invoked-at-api-module-level | `test_main_calls_configure_logging_before_configure_otel_at_module_level` | 1.9, 1.10, 1.11 | `api/main.py` |
| logging-bootstrap | configure-logging-invoked-at-worker-startup-before-adapters | `test_worker_startup_calls_configure_logging_before_configure_otel` | 1.12, 1.13, 1.14 | `infrastructure/adapters/queue/worker_settings.py` |
| logging-bootstrap | configure-logging-invoked-at-worker-startup-before-adapters | `test_worker_ingest_info_logs_are_emitted_after_startup` | 1.17, 1.18 | `infrastructure/workers/ingest.py` (consumidor, sin cambios), `worker_settings.py` |
| ingestion-pipeline (MODIFIED) | pipeline-descarga-raw-parsea-chunk-persiste, paso 3b/4b | `test_nul_in_parsed_text_never_reaches_persist_chunks` + `test_postgres_and_opensearch_receive_identical_sanitized_text` (unit, con fakes) — el nombre anterior era de un test de testcontainers que la tarea 2.10 decidió NO crear; ver `RELI-004` | 2.9, 2.10, 2.11 | `application/use_cases/ingest_document.py` |
| otel-bootstrap (MODIFIED) | settings-otel-campos-nuevos (cláusula `log_level`) | `test_settings_log_level_defaults_to_info` | 1.6, 1.7, 1.8 | `api/settings.py` |
| sources-management (MODIFIED) | failed-source-shows-reason-and-correlation-id (centinela nuevo) | `test_failure_code_classifies_persist_chunks_failure_as_dedicated_sentinel` | 3.1, 3.2, 3.3, 3.4 | `infrastructure/workers/ingest.py`, `api/routers/sources.py` |
| sources-management (MODIFIED) | failed-source-shows-reason-and-correlation-id (centinela nuevo) | `test_failure_reason_copy_maps_persist_failure_sentinel_to_actionable_message` | 3.5, 3.6 | `apps/frontend/components/molecules/SourceList.tsx` |
| sources-management (MODIFIED) | failed-source-shows-reason-and-correlation-id (degradación) | `test_unrecognized_failure_code_still_degrades_to_generic_message` | 3.7, 3.8 | `apps/frontend/components/molecules/SourceList.tsx` |

**Verificación de cobertura**: las 10 requirements y las 27 referencias de test de los 5 spec files (`text-sanitization` ×4 scenarios/requirement 1 + 1 escenario/requirement 2 + 1/requirement 3 = 6; `logging-bootstrap` ×4+2+1+2 = 9; `ingestion-pipeline` MODIFIED ×1 escenario nuevo (los otros 6 escenarios del delta ya existían, sin test nuevo aquí); `otel-bootstrap` MODIFIED ×1 escenario nuevo; `sources-management` MODIFIED ×3 escenarios) están todas mapeadas arriba a una tarea con archivo de producción concreto. Ninguna fila queda sin `Archivo de producción` nombrado. El escenario de `sanitize-empty` y las 6 aserciones de `pipeline-descarga-raw-parsea-chunk-persiste` no reescritas (delete-race, storage-key) no requieren tarea nueva — ya están cubiertas por trabajo previo fuera de este cambio y no fueron tocadas.

> **Cierre de Fase 4 (2026-08-14).** 4.1 backend **1220 passed / 1 skipped** con
> `KB_REQUIRE_INTEGRATION=1`; 4.2 frontend **479 passed / 2 skipped**; 4.3 `lint-imports`
> **3 kept / 0 broken**.
>
> **4.4 — resultado, incluido lo que NO quedó cubierto.** De los 12 Success Criteria, 9 tienen
> test nombrado y verificado. Los huecos, explícitos para que el archivado no los entierre:
>
> - **SC-1 parcial.** El invariante NUL (un solo saneo, aguas arriba de ambos sumideros) está
>   probado y mutation-probado, pero nadie afirma `status == "completed"` end-to-end, y los tres
>   formatos reales no atraviesan el pipeline con NUL (el test usa un parser fake). Es la mitad
>   diferida de **`RELI-004`**, no un descubrimiento nuevo.
> - **SC-1 es insatisfacible para DOCX por construcción**, y eso es un defecto de REDACCIÓN del
>   criterio, no de la implementación: XML 1.0 prohíbe `U+0000`, así que lxml falla antes de que
>   exista texto que sanear. La tarea 2.7 lo documenta y el test afirma `ParseError`, que es el
>   comportamiento correcto.
> - **SC-11 sin test.** "El PDF del incidente se recupera con el overwrite existente" se verificó
>   LEYENDO el SQL, no ejecutándolo: ningún test de overwrite parte de una fuente en estado
>   `failed`. Afirmación no ejecutable; queda anotada como tal.
> - **SC-8 parcial** (se afirma sobre `len(root.handlers)`, no sobre líneas duplicadas — la
>   segunda propiedad se sigue de la primera).
>
> Se corrigió además la fila de la tabla de cobertura que nombraba
> `test_document_with_nul_ingests_successfully_after_sanitization`: **ese test no existe**. La
> tarea 2.10 decidió sustituirlo por los unit tests con fakes, pero la tabla siguió citándolo, así
> que afirmaba una cobertura inexistente — la deriva de nombres que `RELI-004` ya señalaba.
