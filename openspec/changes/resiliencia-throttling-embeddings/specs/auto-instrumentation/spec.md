# Delta for auto-instrumentation

Base: `openspec/specs/auto-instrumentation/spec.md`. Carril **Medio**. Fuente: brief resuelto, punto 2.

Hoy toda excepción que sale del job —la señal de reintento de arq incluida, que es una excepción—
termina en un span con estado `ERROR` y evento `exception` (`_make_job_wrapper`,
`worker_settings.py:178-200`). Un reintento diferido no es un fallo: pintarlo de rojo haría ilegible
el tablero justo en el incidente que este cambio ataca.

## MODIFIED Requirements

### Requirement: span-manual-arq-job-envuelve-cada-job

`infrastructure/adapters/queue/worker_settings.py` MUST modificar `_make_job_wrapper` para que cada job arq sea envuelto en un span manual. No existe `opentelemetry-instrumentation-arq` (el worker arq no tiene contrib package OTel) — el punto de inyeccion central es `_make_job_wrapper` que ya intercepta TODOS los jobs.

El span DEBE:
- Nombre: `arq.job.<nombre_funcion>` donde `<nombre_funcion>` es `getattr(fn, '__name__', 'unknown')`.
- Atributo `arq.job_id`: `ctx.get("job_id", "unknown")`.
- Atributo `arq.job_try`: `ctx.get("job_try", 0)` (numero de reintento).
- Abrirse ANTES de `await fn(ctx, **kwargs)` y cerrarse DESPUES (con/sin excepcion).
- En caso de excepcion: llamar `span.record_exception(exc)` ANTES de re-raise. La dead-letter logic existente DEBE permanecer intacta.
- **Excepción a la regla anterior**: si lo que sale del job es la señal de reintento de arq, el span
  MUST NOT quedar en estado `ERROR` ni llevar un evento `exception`; MUST llevar el atributo
  `arq.job.retry_deferred = true` y `arq.job.retry_defer_seconds` con la espera pedida. La señal
  MUST re-lanzarse igual (arq la necesita para re-encolar).

El tracer DEBE obtenerse a nivel de modulo: `_tracer = trace.get_tracer("mobeats_kb.worker")`. El span es no-op si `configure_otel` no fue llamado (worker con `OTEL_ENABLED=false`).

(Previously: toda excepción, la señal de reintento incluida, se registraba como excepción y dejaba
el span en `ERROR`.)

#### Scenario: _make_job_wrapper abre un span arq.job.<nombre> por cada job ejecutado

- **GIVEN** `OTEL_ENABLED=true` y `TracerProvider` con `InMemorySpanExporter` configurado
- **AND** una funcion de job fake `async def my_job(ctx, **kwargs): return "ok"` registrada en `_make_job_wrapper`
- **WHEN** el wrapper ejecuta `my_job`
- **THEN** `exporter.get_finished_spans()` contiene exactamente un span con `name == "arq.job.my_job"`
- **AND** ese span tiene `attributes["arq.job_id"]` y `attributes["arq.job_try"]`
- _Verificacion pytest:_ `test_make_job_wrapper_creates_arq_job_span`

#### Scenario: el span del job tiene arq.job_id y arq.job_try como atributos

- **GIVEN** las mismas condiciones
- **AND** `ctx = { "job_id": "test-job-123", "job_try": 2 }`
- **WHEN** el wrapper ejecuta el job
- **THEN** el span tiene `attributes["arq.job_id"] == "test-job-123"`
- **AND** `attributes["arq.job_try"] == 2`
- _Verificacion pytest:_ `test_arq_span_attributes_job_id_and_try`

#### Scenario: el span registra la excepcion si el job falla y re-raise ocurre

- **GIVEN** una funcion de job que lanza `RuntimeError("fallo de prueba")`
- **AND** `InMemorySpanExporter` activo
- **WHEN** el wrapper ejecuta el job (que fallara)
- **THEN** el span en `get_finished_spans()` tiene `status.StatusCode == ERROR` (o `span.status.status_code == StatusCode.ERROR`)
- **AND** los eventos del span contienen un evento de tipo `"exception"` con el mensaje `"fallo de prueba"`
- **AND** la excepcion se re-raise (el wrapper no la suprime)
- _Verificacion pytest:_ `test_arq_span_records_exception_and_reraises`

#### Scenario: el span del job es no-op si otel_enabled es False

- **GIVEN** `OTEL_ENABLED=false` (sin configure_otel — no hay TracerProvider registrado)
- **AND** `InMemorySpanExporter` NO instalado
- **WHEN** el wrapper ejecuta un job
- **THEN** el job se ejecuta correctamente sin ningun error relacionado con OTel
- **AND** `trace.get_tracer("mobeats_kb.worker").start_as_current_span(...)` devuelve un span inerte (no-op) sin lanzar excepciones
- _Verificacion pytest:_ `test_arq_span_is_noop_without_tracer_provider`

#### Scenario: un reintento diferido no es un span de error

- **GIVEN** `InMemorySpanExporter` activo y un job que lanza la señal de reintento con espera de 120 s, con `job_try = 1` y `max_tries = 4`
- **WHEN** el wrapper ejecuta el job
- **THEN** el span no está en `ERROR`, no tiene evento `exception`, tiene `arq.job.retry_deferred == True` y `arq.job.retry_defer_seconds == 120`
- **AND** la señal se re-lanza y no se escribe dead-letter
- _Verificacion pytest:_ `test_arq_span_marks_a_deferred_retry_without_error_status` — a crear (`tests/unit/observability/test_arq_job_span.py`)
