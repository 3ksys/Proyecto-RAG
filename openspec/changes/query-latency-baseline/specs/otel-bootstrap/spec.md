# Delta for otel-bootstrap

Base: `openspec/specs/otel-bootstrap/spec.md`. Fuente: brief del orquestador del 2026-10-06 (carril
Chico, sin `proposal` ni `design`): "medir primero" la latencia del generador de respuestas exportando
trazas de dev a la instancia SigNoz de la empresa.

- **MODIFIED** `configure-otel-construye-provider-y-resource-cuando-enabled`: el exporter se construye
  con un timeout explícito y acotado; se fija que un endpoint `http://` exporta por gRPC sin TLS; y la
  prohibición de cambiar la firma del `LLMPort` se acota a ESTA capability (era una restricción de B7,
  legible como congelamiento global).
- **ADDED** `export-otlp-inalcanzable-no-degrada-la-api`.

**Hallazgo que motiva el ADDED (no normativo).** `values-local.yaml:328-333` atribuye a un endpoint
OTLP inexistente que el api "se degrade hasta CrashLoop". El código no sostiene ese mecanismo:
`configure_otel` no abre conexiones al arrancar (el canal gRPC conecta en forma perezosa), el
`BatchSpanProcessor` exporta desde un hilo propio, la cola descarta spans al llenarse en vez de
bloquear, y cada export está acotado por el deadline del exporter (10 s por defecto, reintentos
incluidos: `opentelemetry/exporter/otlp/proto/grpc/exporter.py:461-511`). La investigación de esa
noche (Engram `local-k8s/stack-up-debugging`) registra como causa raíz un cluster Docker Desktop
degradado, con un Valkey zombie que sí colgaba el startup. Este delta convierte la hipótesis en
escenarios ejecutables, en vez de heredarla.

## MODIFIED Requirements

### Requirement: configure-otel-construye-provider-y-resource-cuando-enabled

Cuando `settings.otel_enabled` es `True`, `configure_otel()` MUST:
1. Crear un `Resource` con exactamente los atributos `service.name`, `service.version`, y `deployment.environment`.
2. `service.name` MUST ser `service_name` si fue pasado como parámetro; de lo contrario `settings.otel_service_name`.
3. `deployment.environment` MUST ser `settings.environment`.
4. Crear un `TracerProvider` con ese `Resource`.
5. Crear un `OTLPSpanExporter` con `endpoint=settings.otel_otlp_endpoint` y un **timeout explícito de
   10 segundos** (el deadline total de un export, reintentos incluidos). El valor MUST pasarse
   explícitamente al constructor y NO depender de la variable de entorno `OTEL_EXPORTER_OTLP_TIMEOUT`
   ni del default del SDK. Un endpoint con esquema `http://` MUST exportar por gRPC **sin TLS**; uno
   `https://`, con TLS.
6. Agregar un `BatchSpanProcessor` con ese exporter al provider.
7. Llamar `trace.set_tracer_provider(provider)` para registrar el provider globalmente.
8. Instalar los 4 auto-instrumentors: SQLAlchemy, Redis, httpx, OpenSearch (ver capability `auto-instrumentation`).
9. Si `app` no es `None`, llamar `FastAPIInstrumentor.instrument_app(app)`.

El `service.version` MUST provenir de `mobeats_kb.__version__` (única fuente de verdad — no hardcodeado; el apply RECONCILIA este valor, no lo introduce desde cero: `src/mobeats_kb/__init__.py` ya define `__version__` y DEBE actualizarse al valor canónico único). Esta capability MUST NOT cambiar por sí misma la firma del `LLMPort` ni los schemas de `/query`/`/validate`/`/sources`; los cambios a esos contratos los fijan sus propias capabilities.

(Previously: el punto 5 decía solo "Crear un `OTLPSpanExporter` con `endpoint=settings.otel_otlp_endpoint`"
— timeout implícito vía env/default del SDK y transporte sin especificar — y la última oración era
"MUST NOT cambiar la firma del `LLMPort` ni los schemas", sin sujeto explícito.)

#### Scenario: configure_otel registra un TracerProvider con el Resource correcto cuando enabled

- **GIVEN** `settings.otel_enabled = True`, `settings.otel_service_name = "mobeats-kb-api"`, `settings.environment = "test"`
- **AND** `trace.set_tracer_provider` espiado para capturar el argumento
- **WHEN** `configure_otel()`
- **THEN** `trace.set_tracer_provider` es llamado exactamente una vez
- **AND** el `TracerProvider` pasado tiene un `Resource` con `service.name = "mobeats-kb-api"` y `deployment.environment = "test"`
- _Verificación pytest:_ `test_configure_otel_registers_provider_with_correct_resource`

#### Scenario: configure_otel usa service_name override cuando se pasa explícitamente

- **GIVEN** `settings.otel_enabled = True`, `settings.otel_service_name = "mobeats-kb-api"`
- **WHEN** `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **THEN** el Resource del provider tiene `service.name = "mobeats-kb-worker"` (no el de Settings)
- _Verificación pytest:_ `test_configure_otel_uses_service_name_override`

#### Scenario: configure_otel crea OTLPSpanExporter con el endpoint de Settings

- **GIVEN** `settings.otel_enabled = True`, `settings.otel_otlp_endpoint = "http://test-collector:4317"`
- **AND** `OTLPSpanExporter` espiado/mockeado para capturar kwargs
- **WHEN** `configure_otel()`
- **THEN** `OTLPSpanExporter` es instanciado con `endpoint="http://test-collector:4317"`
- _Verificación pytest:_ `test_configure_otel_creates_exporter_with_correct_endpoint`

#### Scenario: configure_otel pasa un timeout explícito de 10 s al exporter (new)

- **GIVEN** `settings.otel_enabled = True` y `OTEL_EXPORTER_OTLP_TIMEOUT=999` en el entorno
- **AND** `OTLPSpanExporter` espiado para capturar kwargs
- **WHEN** `configure_otel()`
- **THEN** `OTLPSpanExporter` recibe `timeout=10` (el env no lo gobierna)
- _Verificación pytest:_ `test_configure_otel_creates_exporter_with_explicit_bounded_timeout` — **a crear**

#### Scenario: un endpoint http:// exporta por gRPC sin TLS (new)

- **GIVEN** `settings.otel_otlp_endpoint = "http://signoz-dev.mobeats.io:4317"` y ninguna variable `OTEL_EXPORTER_OTLP_INSECURE`
- **WHEN** `configure_otel()` construye el exporter REAL (sin mock)
- **THEN** el exporter usa un canal gRPC inseguro (sin credenciales TLS)
- _Verificación pytest:_ `test_otlp_exporter_treats_http_endpoint_as_insecure_grpc` — **a crear**; nace verde
  (el SDK deriva `insecure` del esquema): es un pin contra una actualización del SDK, rojo por mutación
  pasando `insecure=False`

#### Scenario: configure_otel instala FastAPIInstrumentor cuando se pasa app

- **GIVEN** `settings.otel_enabled = True`
- **AND** `FastAPIInstrumentor.instrument_app` espiado
- **AND** `app = MagicMock()` (instancia fake de FastAPI)
- **WHEN** `configure_otel(app=app)`
- **THEN** `FastAPIInstrumentor.instrument_app` es llamado con `app`
- _Verificación pytest:_ `test_configure_otel_installs_fastapi_instrumentor_with_app`

#### Scenario: configure_otel NO instala FastAPIInstrumentor cuando app es None (modo worker)

- **GIVEN** `settings.otel_enabled = True`
- **AND** `FastAPIInstrumentor.instrument_app` espiado
- **WHEN** `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **THEN** `FastAPIInstrumentor.instrument_app` NO es llamado
- _Verificación pytest:_ `test_configure_otel_skips_fastapi_instrumentor_when_app_is_none`

## ADDED Requirements

### Requirement: export-otlp-inalcanzable-no-degrada-la-api

Con `OTEL_ENABLED=true`, un endpoint OTLP **inalcanzable** —conexión rechazada, host que no
resuelve, o IP que descarta paquetes en silencio (blackhole)— MUST NOT:

- impedir ni demorar el arranque de la app (`configure_otel` MUST retornar sin intentar conectar);
- bloquear el camino del request: abrir y cerrar spans MUST ser inmediato, porque el export ocurre
  fuera del hilo del event loop;
- cambiar la respuesta de `POST /query`: mismo status y mismo body que con OTel apagado;
- demorar el apagado del proceso más allá del timeout del exporter (10 s) más un margen de 2 s.

Los spans que no se pudieron exportar MAY perderse; perderlos es el comportamiento aceptado.

#### Scenario: emitir spans con el endpoint inalcanzable no bloquea

- **GIVEN** el pipeline de export que construye `configure_otel` (provider capturado espiando `trace.set_tracer_provider`), apuntando a un puerto local cerrado y, en una segunda parametrización, a una IP blackhole
- **WHEN** se abren y cierran 500 spans
- **THEN** las 500 aperturas y cierres toman en total menos de 1 s
- _Verificación pytest:_ `test_span_emission_does_not_block_with_unreachable_otlp_endpoint` — **a crear** (`tests/unit/observability/test_otlp_export_resilience.py`)

#### Scenario: el apagado del provider está acotado con el endpoint inalcanzable

- **GIVEN** el mismo pipeline con spans pendientes de export hacia la IP blackhole
- **WHEN** se llama `provider.shutdown()`
- **THEN** retorna en menos de 12 s
- _Verificación pytest:_ `test_provider_shutdown_is_bounded_with_unreachable_otlp_endpoint` — **a crear**

#### Scenario: POST /query responde igual con el endpoint inalcanzable

- **GIVEN** la app con `OTEL_ENABLED=true` y el endpoint en un puerto local cerrado, con el grafo y los adapters falsos del harness de `/query`
- **WHEN** se hace `POST /query` diez veces
- **THEN** cada respuesta es 200 con el mismo body que la misma request con OTel apagado
- **AND** la mediana de latencia no supera la de OTel apagado en más de 100 ms
- _Verificación pytest:_ `test_post_query_answers_normally_with_unreachable_otlp_endpoint` — **a crear**
