# Delta for otel-bootstrap

Base: `openspec/specs/otel-bootstrap/spec.md`. Carril **Medio**. Fuente: brief resuelto, punto 5.
PRD §7.1 (`docs/requirements/prd-knowledge-platform-v1.0.0.md:385`): "SigNoz como backend de APM
(trazas, métricas, logs correlacionados)". Hoy `configure_otel` construye solo un `TracerProvider`.

Los requirements de trazas (`configure-otel-construye-provider-y-resource-cuando-enabled`,
`configure-otel-es-idempotente`, `export-otlp-inalcanzable-no-degrada-la-api`) siguen siendo
verdaderos y no se modifican: este delta **agrega** el pipeline de logs al lado.

## ADDED Requirements

### Requirement: configure-otel-exporta-logs-correlacionados

Cuando `settings.otel_enabled` es `True`, `configure_otel()` MUST además construir un
`LoggerProvider` con el **mismo** `Resource` que el `TracerProvider`, un exportador OTLP de logs
(gRPC) con el mismo endpoint y el mismo timeout explícito de 10 s que el de trazas, y un procesador
por lotes; y MUST adjuntar al logger raíz un handler que exporte por ese provider, usando el paquete
`opentelemetry-instrumentation-logging` (dependencia nueva, versión alineada con el set de
instrumentaciones instalado, 0.63b1). MUST NOT usarse el `LoggingHandler` del SDK, deprecado en la
versión instalada (1.42.1). El handler MUST respetar el nivel de `LOG_LEVEL`. Los registros MUST
llevar `trace_id`/`span_id` cuando se emiten dentro de un span. Los loggers del propio exportador
(`opentelemetry.*`, `grpc`) MUST NOT exportarse, para no realimentar un fallo de export. Con
`otel_enabled = False` no se construye nada de esto. Aplica a API (`mobeats-kb-api`) y worker
(`mobeats-kb-worker`); la idempotencia de `configure_otel` MUST cubrir también el provider y el
handler de logs (uno solo por proceso).

#### Scenario: con OTel encendido se registra un LoggerProvider con el mismo Resource

- **GIVEN** `otel_enabled = True`, `service_name = "mobeats-kb-worker"` y el exportador de logs mockeado
- **WHEN** `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **THEN** existe un `LoggerProvider` cuyo `Resource` es igual al del `TracerProvider`, y el exportador recibió el endpoint de Settings y `timeout=10`
- _Verificación pytest:_ `test_configure_otel_registers_logger_provider_with_the_same_resource` — a crear (`tests/unit/observability/test_configure_otel_logs.py`)

#### Scenario: un log dentro de un span se exporta con su correlación

- **GIVEN** `configure_otel` real con exportadores en memoria de spans y de logs
- **WHEN** `logging.getLogger("mobeats_kb.x").warning("hola")` se emite dentro de un span
- **THEN** el registro exportado tiene el `trace_id` y `span_id` de ese span y `service.name` en su Resource
- _Verificación pytest:_ `test_log_record_emitted_inside_a_span_carries_trace_correlation` — a crear

#### Scenario: los loggers del exportador no se exportan

- **GIVEN** el mismo pipeline en memoria
- **WHEN** se loguea un `WARNING` en `opentelemetry.exporter.otlp` y en `grpc`
- **THEN** ninguno de los dos llega al exportador de logs
- _Verificación pytest:_ `test_exporter_own_loggers_are_not_exported` — a crear

#### Scenario: el nivel sigue a LOG_LEVEL

- **GIVEN** `LOG_LEVEL=WARNING` y el pipeline en memoria
- **WHEN** se emiten un `INFO` y un `WARNING` en `mobeats_kb.x`
- **THEN** solo se exporta el `WARNING`
- _Verificación pytest:_ `test_exported_log_level_follows_log_level_setting` — a crear

#### Scenario: idempotencia y apagado

- **GIVEN** `otel_enabled = True`
- **WHEN** `configure_otel()` se llama dos veces, y en otra corrida con `otel_enabled = False`
- **THEN** con OTel encendido hay un solo handler OTLP de logs en el logger raíz; apagado, ninguno y ningún `LoggerProvider`
- _Verificación pytest:_ `test_configure_otel_attaches_a_single_log_handler_and_none_when_disabled` — a crear

### Requirement: export-de-logs-inalcanzable-no-degrada-api-ni-worker

Con el endpoint OTLP inalcanzable (conexión rechazada o blackhole), el export de logs MUST NOT:
bloquear la emisión de un log (`logger.info` MUST retornar de inmediato), lanzar excepción al
código que loguea, impedir el arranque, ni cambiar la respuesta de `POST /query` ni el resultado de
un job. Con a lo sumo un lote pendiente por pipeline, el apagado de los dos providers MUST terminar
en menos de 24 s (2 × (10 s + 2 s)). El peor caso general queda por encima del grace period de 30 s
de Kubernetes; los logs y spans pendientes MAY perderse, que es la pérdida aceptada en
`export-otlp-inalcanzable-no-degrada-la-api`.

#### Scenario: emitir logs con el endpoint inalcanzable no bloquea

- **GIVEN** el pipeline real de logs hacia un puerto cerrado y, parametrizado, hacia un blackhole local
- **WHEN** se emiten 500 logs `WARNING`
- **THEN** tardan en total menos de 1 s y ninguno lanza
- _Verificación pytest:_ `test_log_emission_does_not_block_with_unreachable_otlp_endpoint` — a crear (`tests/unit/observability/test_otlp_export_resilience.py`)

#### Scenario: el apagado de los dos providers está acotado

- **GIVEN** un lote pendiente de spans y uno de logs hacia el blackhole local
- **WHEN** se apagan ambos providers
- **THEN** retorna en menos de 24 s
- _Verificación pytest:_ `test_log_and_trace_provider_shutdown_is_bounded_with_unreachable_endpoint` — a crear

#### Scenario: POST /query responde igual con logs encendidos y endpoint inalcanzable

- **GIVEN** la app con `OTEL_ENABLED=true` y el endpoint en un puerto local cerrado
- **WHEN** se hace `POST /query` diez veces
- **THEN** cada respuesta es 200 con el mismo body que con OTel apagado
- _Verificación pytest:_ `test_post_query_answers_normally_with_unreachable_otlp_endpoint` (existente, mismo archivo; con el pipeline de logs activo pasa a cubrir también este requirement)
