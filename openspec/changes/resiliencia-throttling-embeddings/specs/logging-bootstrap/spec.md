# Delta for logging-bootstrap

Base: `openspec/specs/logging-bootstrap/spec.md`. Carril **Medio**. Fuente: brief resuelto, punto 5.

`configure-logging-idempotent-root-handler` sigue siendo verdadero: habla del handler de stdout que
instala `configure_logging`. El handler OTLP lo instala `configure_otel` (ver `otel-bootstrap`
§configure-otel-exporta-logs-correlacionados). Este delta fija cómo conviven.

## ADDED Requirements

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
