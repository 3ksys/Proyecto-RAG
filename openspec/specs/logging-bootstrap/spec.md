# Spec: logging-bootstrap

## Purpose

Bootstrap de logging estándar de Python compartido entre los dos composition roots del backend
(API y worker), que hoy descartan todo `INFO` por ausencia de handler en la cadena de ancestros de
`mobeats_kb.*`. Espeja el patrón ya establecido por `otel-bootstrap`
(`otel-bootstrap/spec.md:206` idempotencia, `:237` invocación API, `:267` invocación worker).
Nueva capability — no existe spec previo.

## Requirements

### Requirement: configure-logging-idempotent-root-handler

El sistema MUST exponer una función `configure_logging(level)` que configure un `StreamHandler`
a stdout sobre el logger root (no sobre `mobeats_kb` específicamente), de modo que los loggers
`mobeats_kb.*` reciban el handler por propagación sin requerir configuración individual, y
cualquier librería de terceros que loguee vía el logger root quede igualmente cubierta.
`configure_logging` MUST NOT modificar los loggers `arq` ni `uvicorn*`/`uvicorn.*`: ambos declaran
sus propios handlers vía `dictConfig` con `disable_existing_loggers: False`
(`arq/logs.py:12-20`, `uvicorn/config.py:69-100`), y `configure_logging` MUST dejarlos intactos.

`configure_logging` MUST ser idempotente: invocarla más de una vez en el mismo proceso MUST NOT
agregar un segundo handler al logger root ni duplicar líneas de log. El nivel efectivo resultante
MUST ser `<= level` para los loggers bajo `mobeats_kb.*`.

#### Scenario: configure_logging deja INFO emitible en mobeats_kb tras una sola llamada

- GIVEN los handlers del logger root reseteados (sin configuración previa)
- WHEN se llama `configure_logging(level=logging.INFO)`
- THEN `logging.getLogger("mobeats_kb.cualquier_modulo").getEffectiveLevel() <= logging.INFO`
- AND existe un handler en el logger root o en algún ancestro de `mobeats_kb.*`
- _Verificación pytest:_ `test_configure_logging_makes_info_emittable_on_mobeats_kb_tree`

#### Scenario: llamar configure_logging dos veces no duplica handlers

- GIVEN `configure_logging(level=logging.INFO)` ya invocada una vez en el proceso
- WHEN se llama `configure_logging(level=logging.INFO)` una segunda vez
- THEN el número de handlers en el logger root es el mismo que tras la primera llamada
- _Verificación pytest:_ `test_configure_logging_is_idempotent_no_duplicate_handlers`

#### Scenario: configure_logging no toca los namespaces de arq ni uvicorn

- GIVEN `arq` y `uvicorn` ya configuraron sus propios handlers vía `dictConfig`
- WHEN se llama `configure_logging(level=logging.INFO)`
- THEN los handlers existentes de los loggers `arq` y `uvicorn` permanecen sin cambios
- _Verificación pytest:_ `test_configure_logging_does_not_touch_arq_or_uvicorn_namespaces`

#### Scenario: el gate de regresión NO usa caplog — afirma sobre el árbol de logging real

- GIVEN los handlers del logger root reseteados explícitamente al inicio del test
- WHEN se llama a la función de composition root bajo prueba (API o worker) sin usar el fixture
  `caplog` de pytest
- THEN el test verifica `logging.getLogger("mobeats_kb.x").getEffectiveLevel() <= logging.INFO`
  Y la presencia de un handler en el logger o en un ancestro, directamente sobre el módulo
  `logging` — nunca a través de un handler adjuntado por `caplog`
- AND ese test falla si se elimina la llamada a `configure_logging` del composition root, y
  vuelve a fallar si el fix se revierte tras haber pasado
- _Verificación pytest:_ `test_regression_gate_asserts_logging_tree_not_caplog`

### Requirement: log-level-from-env-default-info

El sistema MUST agregar un campo `log_level: str` a `Settings` (`api/settings.py`), leído de una
env var, con default `"INFO"` — coincidiendo con el default de `arq` y de `uvicorn`, de modo que
el comportamiento sea consistente entre los tres namespaces sin configuración adicional. El campo
MUST NOT alterar ningún campo existente de `Settings` ni el contrato de los endpoints.

#### Scenario: log_level toma el default INFO sin configuración

- GIVEN ninguna env var de nivel de log seteada
- AND `get_settings.cache_clear()` llamado
- WHEN `settings = get_settings()`
- THEN `settings.log_level` es `"INFO"`
- _Verificación pytest:_ `test_settings_log_level_defaults_to_info`

#### Scenario: log_level se puede subir por env sin redeploy de código

- GIVEN una env var de nivel de log seteada a `"WARNING"`
- AND `get_settings.cache_clear()` llamado
- WHEN `settings = get_settings()`
- THEN `settings.log_level` es `"WARNING"`
- _Verificación pytest:_ `test_settings_log_level_reads_from_env`

### Requirement: configure-logging-invoked-at-api-module-level

`api/main.py` MUST invocar `configure_logging(settings.log_level)` a nivel de módulo — el mismo
sitio donde ya se invoca `configure_otel(app)` (`main.py:95`) — y NO dentro de `lifespan`
(`main.py:29-63`, que solo construye engine/sessionmaker/pool de arq y nunca invoca
`configure_otel`). `configure_logging` MUST ejecutarse ANTES de `configure_otel(app)` en el orden
de llamadas del módulo, de modo que cualquier `logger.info` de import-time o de arranque quede
cubierto por el handler antes de que corra. Esta es una asimetría deliberada respecto del worker
(ver `configure-logging-invoked-at-worker-startup-before-adapters`): la API configura logging a
nivel de módulo porque `configure_otel` también vive ahí, no dentro de un hook de ciclo de vida.

#### Scenario: main.py invoca configure_logging antes de configure_otel, a nivel de módulo

- GIVEN `configure_logging` y `configure_otel` mockeados para capturar el orden de invocación
- WHEN se importa `mobeats_kb.api.main`
- THEN `configure_logging` es llamado antes que `configure_otel`, y ambas llamadas ocurren a nivel
  de módulo — ninguna dentro de `lifespan`
- _Verificación pytest:_ `test_main_calls_configure_logging_before_configure_otel_at_module_level`

#### Scenario: importar api.main deja el árbol de logging realmente configurado

- GIVEN los handlers y el nivel del logger root reseteados, y el guard de idempotencia
  `_LOG_CONFIGURED` reseteado vía `_reset_log_configured_for_tests()`
- AND `configure_logging` **NO** mockeado (es lo que se prueba); sólo `configure_otel` mockeado
- WHEN se recarga `mobeats_kb.api.main` con `importlib.reload`
- THEN un logger del namespace de la API tiene `getEffectiveLevel() <= logging.INFO`
- AND existe un handler en ese logger o en algún ancestro
- AND la aserción se hace sobre `logging.getLogger(...)`, **nunca** sobre `caplog` (I-LOG-1: `caplog`
  adjunta su propio handler y sortea la configuración real del proceso, que es cómo RESIL-005
  embarcó en verde con un log ausente en producción)
- _Verificación pytest:_ `test_regression_gate_api_main_configures_logging_tree_at_import`

### Requirement: configure-logging-invoked-at-worker-startup-before-adapters

`infrastructure/adapters/queue/worker_settings.py` MUST invocar `configure_logging(settings.log_level)`
dentro de `_worker_startup(ctx)`, ANTES de la invocación existente a `configure_otel`
(en `_worker_startup`, `worker_settings.py`) y antes de construir cualquier adapter (redis_pool, sessionmaker,
LLMAdapter, EmbeddingAdapter, etc.). MUST NOT modificar la lógica existente del startup —
solo agregar la llamada al inicio, por delante de `configure_otel`.

#### Scenario: _worker_startup invoca configure_logging antes que configure_otel

- GIVEN `configure_logging` y `configure_otel` mockeados para capturar el orden de invocación
- WHEN `await _worker_startup(ctx={})`
- THEN `configure_logging` es llamado antes que `configure_otel`, y ambas llamadas ocurren antes de
  construir cualquier adapter
- _Verificación pytest:_ `test_worker_startup_calls_configure_logging_before_configure_otel`

#### Scenario: tras el startup del worker, los logs de ingesta se emiten

- GIVEN el worker arrancado con `_worker_startup` ya ejecutado
- WHEN `infrastructure/workers/ingest.py` ejecuta un `logger.info` de confirmación terminal
- THEN ese registro es emitido por al menos un handler (no descartado por `logging.lastResort`)
- _Verificación pytest:_ `test_worker_ingest_info_logs_are_emitted_after_startup`

### Requirement: el-handler-de-stdout-coexiste-con-el-export-de-logs

Con OTel encendido, el logger raíz MUST tener a la vez el handler de stdout de `configure_logging` y
el handler OTLP de `configure_otel`; ninguno MUST reemplazar ni remover al otro, y llamar a
cualquiera de las dos funciones de nuevo MUST NOT duplicar ninguno. Un registro de `mobeats_kb.*`
MUST salir por stdout aunque el export falle. Los loggers `arq` y `uvicorn*` MUST seguir intactos.

#### Scenario: los dos handlers conviven sin duplicarse

- **GIVEN** el logger raíz reseteado, `otel_enabled = True` y el exportador de logs en memoria
- **WHEN** se llaman `configure_logging` y `configure_otel` en el orden del worker, cada una dos veces
- **THEN** el logger raíz tiene exactamente un handler de stdout y exactamente un handler OTLP
- _Verificación pytest:_ `test_stdout_and_otlp_log_handlers_coexist_without_duplicates` — a crear (`tests/unit/observability/test_logging_bootstrap.py`; asserta sobre `logging.getLogger()`, nunca `caplog`)

#### Scenario: stdout sigue recibiendo con el endpoint inalcanzable

- **GIVEN** los dos handlers y el endpoint OTLP en un puerto cerrado
- **WHEN** `mobeats_kb.infrastructure.workers.ingest` emite un `WARNING`
- **THEN** la línea aparece en stdout
- _Verificación pytest:_ `test_stdout_still_receives_logs_when_otlp_export_fails` — a crear
