# Delta for otel-bootstrap

Base: `openspec/specs/otel-bootstrap/spec.md`. Fuente: brief del orquestador del 2026-10-06 (carril
Chico, sin `proposal` ni `design`): "medir primero" la latencia del generador de respuestas exportando
trazas de dev a la instancia SigNoz de la empresa.

- **MODIFIED** `configure-otel-construye-provider-y-resource-cuando-enabled`: el exporter se construye
  con un timeout explícito y acotado; se fija que un endpoint `http://` exporta por gRPC sin TLS; y la
  prohibición de cambiar la firma del `LLMPort` se acota a ESTA capability (era una restricción de B7,
  legible como congelamiento global). El punto 8 pasa a depender de `instrument_redis`.
- **MODIFIED** `configure-otel-invocado-en-worker-startup-antes-de-adapters`: el worker pasa
  `instrument_redis=False` (hallazgo RESILIENCE-002 del review 4R).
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
8. Instalar los auto-instrumentors (ver capability `auto-instrumentation`): SQLAlchemy, httpx,
   OpenSearch y —solo si el parámetro `instrument_redis` es `True`, su default— Redis. La firma es
   `configure_otel(app=None, *, service_name=None, instrument_redis=True)`.
9. Si `app` no es `None`, llamar `FastAPIInstrumentor.instrument_app(app)`.

El `service.version` MUST provenir de `mobeats_kb.__version__` (única fuente de verdad — no hardcodeado; el apply RECONCILIA este valor, no lo introduce desde cero: `src/mobeats_kb/__init__.py` ya define `__version__` y DEBE actualizarse al valor canónico único). Esta capability MUST NOT cambiar por sí misma la firma del `LLMPort` ni los schemas de `/query`/`/validate`/`/sources`; los cambios a esos contratos los fijan sus propias capabilities.

(Previously: el punto 5 decía solo "Crear un `OTLPSpanExporter` con `endpoint=settings.otel_otlp_endpoint`"
— timeout implícito vía env/default del SDK y transporte sin especificar —, el punto 8 instalaba
Redis siempre, y la última oración era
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

---

### Requirement: configure-otel-invocado-en-worker-startup-antes-de-adapters

`infrastructure/adapters/queue/worker_settings.py` MUST invocar `configure_otel`
como PRIMERA acción en `_worker_startup(ctx)`, antes de construir cualquier adapter
(redis_pool, sessionmaker, LLMAdapter, EmbeddingAdapter, etc.).
MUST pasar `app=None`, `service_name="mobeats-kb-worker"` e `instrument_redis=False` — de este
modo el Resource tiene `service.name = "mobeats-kb-worker"` (AD-B7-7), NO se instala
`FastAPIInstrumentor` (innecesario en el worker) y NO se instala `RedisInstrumentor` (el polling
ocioso de arq corre fuera de todo span de job; ver `auto-instrumentation`
§instrumentors-se-instalan-una-unica-vez-tras-el-provider).
MUST importar `configure_otel` desde `mobeats_kb.api.telemetry` dentro del cuerpo
de `_worker_startup` (import local, evita ciclos de import en el nivel de módulo).
MUST NOT modificar la lógica existente del startup (adapters, health checks, DLQ) —
solo agregar la llamada al inicio.

(Previously: MUST pasar `app=None` y `service_name="mobeats-kb-worker"`, sin `instrument_redis`:
el worker instalaba `RedisInstrumentor` como el api. Hallazgo RESILIENCE-002 del review 4R.)

#### Scenario: _worker_startup llama configure_otel como primera acción

- **GIVEN** `configure_otel` mockeado para capturar invocaciones
- **AND** `_redis_pool_factory`, `get_sessionmaker`, adaptadores mockeados
- **WHEN** `await _worker_startup(ctx={})`
- **THEN** `configure_otel` es llamado con `app=None` y `service_name="mobeats-kb-worker"`
- **AND** la llamada a `configure_otel` ocurre ANTES de cualquier operación sobre el context `ctx`
- _Verificación pytest:_ `test_worker_startup_calls_configure_otel_first`

#### Scenario: _worker_startup pasa service_name mobeats-kb-worker (no el default de Settings)

- **GIVEN** `settings.otel_service_name = "mobeats-kb-api"` (default de Settings)
- **AND** `configure_otel` espiado para capturar kwargs
- **WHEN** `await _worker_startup(ctx={})`
- **THEN** `configure_otel` es llamado con `service_name="mobeats-kb-worker"` (override explícito)
- _Verificación pytest:_ `test_worker_startup_passes_worker_service_name_to_configure_otel`

#### Scenario: _worker_startup no instala RedisInstrumentor (new)

- **GIVEN** `OTEL_ENABLED=true` y el `configure_otel` REAL, con los instrumentors mockeados
- **WHEN** `await _worker_startup(ctx={})`
- **THEN** `RedisInstrumentor().instrument` NO es llamado, y SQLAlchemy, httpx y aiohttp-client sí
- _Verificación pytest:_ `test_worker_startup_does_not_instrument_redis`

## ADDED Requirements

### Requirement: export-otlp-inalcanzable-no-degrada-la-api

Con `OTEL_ENABLED=true`, un endpoint OTLP **inalcanzable** —conexión rechazada, host que no
resuelve, o IP que descarta paquetes en silencio (blackhole)— MUST NOT:

- impedir ni demorar el arranque de la app (`configure_otel` MUST retornar sin intentar conectar);
- bloquear el camino del request: abrir y cerrar spans MUST ser inmediato, porque el export ocurre
  fuera del hilo del event loop;
- cambiar la respuesta de `POST /query`: mismo status y mismo body que con OTel apagado;
- demorar el apagado del proceso más allá de lo que acota el SDK. Con a lo sumo un lote pendiente
  (≤ 512 spans, el `max_export_batch_size` del `BatchSpanProcessor`) y ningún export en curso, el
  apagado MUST terminar dentro del deadline del exporter (10 s) más un margen de 2 s.
  **Peor caso general: ~30 s.** Varios lotes pendientes, o un export en curso al llegar el apagado,
  encadenan un deadline de 10 s por export, y lo único que los corta es el join del hilo del
  procesador, fijo en 30 s (`BatchProcessor.shutdown(timeout_millis=30000)` del SDK 1.42.1). Tras
  el join el procesador deja de exportar y cierra el canal gRPC, lo que termina el export en curso.
  No se acota más por código: ni `BatchSpanProcessor.shutdown()` ni `TracerProvider.shutdown()`
  exponen ese valor, y pasarlo exigiría tocar un atributo privado del procesador. El chart no fija
  `terminationGracePeriodSeconds`, así que rige el default de Kubernetes, 30 s desde el SIGTERM: si
  el apagado del servidor más el del provider lo agotan, el kubelet manda SIGKILL y los spans
  pendientes se pierden, que es la pérdida aceptada abajo. No hace falta un grace period mayor: el
  provider se apaga en su `atexit`, después de que el servidor dejó de atender, así que ese SIGKILL
  solo interrumpe el export.

Los spans que no se pudieron exportar MAY perderse; perderlos es el comportamiento aceptado.

#### Scenario: emitir spans con el endpoint inalcanzable no bloquea

- **GIVEN** el pipeline de export que construye `configure_otel` (provider capturado espiando `trace.set_tracer_provider`), apuntando a un puerto local cerrado y, en una segunda parametrización, a un blackhole local: un servidor TCP del test que acepta la conexión y nunca responde
- **WHEN** se abren y cierran 500 spans
- **THEN** las 500 aperturas y cierres toman en total menos de 1 s
- _Verificación pytest:_ `test_span_emission_does_not_block_with_unreachable_otlp_endpoint` — **a crear** (`tests/unit/observability/test_otlp_export_resilience.py`)

#### Scenario: el apagado del provider está acotado con el endpoint inalcanzable

- **GIVEN** el mismo pipeline con UN lote pendiente (500 spans) hacia el blackhole local, y `OTEL_EXPORTER_OTLP_TIMEOUT=999` en el entorno
- **WHEN** se llama `provider.shutdown()`
- **THEN** retorna en menos de 12 s
- **AND** el servidor aceptó al menos una conexión: el export realmente colgó, no falló rápido
- _Verificación pytest:_ `test_provider_shutdown_is_bounded_with_unreachable_otlp_endpoint`. Rojo por
  mutación sin el `timeout=` explícito: el apagado tarda 30,0 s, el join del procesador. Antes usaba
  la IP `10.255.255.1`, que en un runner que la rechaza rápido pasaba sin medir el deadline
  (hallazgo RELIABILITY-003 del review)

#### Scenario: el peor caso declarado sigue siendo el del SDK

- **GIVEN** el SDK instalado
- **WHEN** se inspecciona la firma de `BatchProcessor.shutdown` y de `BatchSpanProcessor.shutdown`
- **THEN** el join por defecto es de 30.000 ms y `BatchSpanProcessor.shutdown()` no acepta un timeout
- _Verificación pytest:_ `test_sdk_caps_the_processor_shutdown_join_at_30_s` — pin: si una actualización
  del SDK cambia cualquiera de los dos, el peor caso de este requirement deja de ser cierto

#### Scenario: POST /query responde igual con el endpoint inalcanzable

- **GIVEN** la app con `OTEL_ENABLED=true` y el endpoint en un puerto local cerrado, con el grafo y los adapters falsos del harness de `/query`
- **WHEN** se hace `POST /query` diez veces
- **THEN** cada respuesta es 200 con el mismo body que la misma request con OTel apagado
- **AND** la mediana de latencia no supera la de OTel apagado en más de 100 ms
- _Verificación pytest:_ `test_post_query_answers_normally_with_unreachable_otlp_endpoint` — **a crear**
