# Delta: queue-arq

> **Change:** `inventario-documentos-por-cliente` (diseño D11). El job nuevo `extract_source_clients`
> es el segundo usuario del reintento opt-in: lo usa ante la indisponibilidad del LLM. Su payload no
> lleva colección, así que `la-clave-de-payload-de-coleccion-no-se-renombra-en-la-cola` no aplica.

## MODIFIED Requirements

### Requirement: worker-base-con-retry

MUST existir un worker base Arq que procese jobs con retry con espera, gatillado por la señal de
reintento de arq. El número máximo de intentos MUST ser configurable (`WorkerSettings.max_tries`,
vigente: 4). El reintento es **opt-in por clase de fallo**: hoy lo usan únicamente el job de ingesta
ante la saturación de embeddings (ver `ingestion-pipeline`
§saturacion-de-embeddings-reintenta-el-job-con-espera-creciente) y el job `extract_source_clients`
ante la indisponibilidad del LLM (`LLMUnavailableError`; ver `client-catalog-extraction`
§fallas-de-extraccion-reintentables-y-terminales). Toda otra excepción de un job MUST conservar su
comportamiento actual de **un solo intento**. La señal de reintento MUST construirse solo dentro de
`infrastructure/adapters/queue/` (requirement `queueport-adaptador-arq`). El reintento MUST quedar
registrado en logs y en el span del job (ver `auto-instrumentation`). El worker MUST registrar
`extract_source_clients` y MUST poner el `fast_llm` a disposición de los jobs.

(Previously, `inventario-documentos-por-cliente`: el único usuario del reintento era el job de
ingesta; no existía `extract_source_clients`.)

(Previously: "retry automático con backoff exponencial", default 3, y "registrar el error en logs en
cada retry" — afirmado para cualquier fallo, sin que ningún job de producción lo ejerciera.)

#### Scenario: job que falla una vez se reintenta

- **GIVEN** un job handler que falla en el primer intento y tiene éxito en el segundo
- **AND** `max_tries = 3`
- **WHEN** el worker procesa el job
- **THEN** el job se ejecuta 2 veces en total; la segunda ejecución tiene éxito
- **AND** el estado final del job es `complete`
- _Verificación pytest:_ `test_job_retried_once_on_failure` — handler con contador de llamadas; assert `call_count == 2`; assert `status == "complete"`

#### Scenario: job que falla N veces se envía a dead-letter

- **GIVEN** un job handler que lanza excepción en cada intento
- **AND** `max_tries = 3`
- **WHEN** el worker procesa el job hasta agotar reintentos
- **THEN** el job NO queda como `in_progress` ni como `queued`
- **AND** existe un registro en el dead-letter (key dedicada en Valkey o flag en el job)
- **AND** el estado final del job es `failed`
- _Verificación pytest:_ `test_job_exhausted_retries_goes_to_dead_letter` — assert `status == "failed"`; assert dead-letter key existe en Valkey

#### Scenario: dead-letter no se pierde silenciosamente

- **GIVEN** un job en dead-letter
- **WHEN** se consulta el estado con `get_status(job_id)`
- **THEN** retorna `{"status": "failed", "dead_letter": true, "error": "..."}` (o equivalente)
- **AND** el job NO aparece como `queued` ni `complete`
- _Verificación pytest:_ `test_dead_letter_job_status_is_failed`

#### Scenario: un fallo que no es saturación de embeddings no se reintenta

- **GIVEN** el job de ingesta real y una excepción genérica (no saturación de embeddings) en el pipeline
- **WHEN** el worker lo procesa
- **THEN** el handler se ejecuta exactamente una vez y la fuente queda `failed`
- _Verificación pytest:_ `test_non_throttling_ingest_failure_runs_exactly_once` (`tests/unit/test_run_ingest_source_throttling_retry.py`)

#### Scenario: la extracción solo reintenta ante indisponibilidad del LLM

- **GIVEN** el job `extract_source_clients` y, por separado, un `LLMUnavailableError` y una excepción genérica
- **WHEN** el worker lo procesa
- **THEN** el primero se reintenta con espera creciente y el segundo se ejecuta exactamente una vez
- _Verificación pytest (unit):_ `test_client_extraction_retries_only_on_llm_unavailable` — **a crear**

#### Scenario: el worker registra el job de extracción

- **GIVEN** `WorkerSettings`
- **WHEN** se inspeccionan sus funciones
- **THEN** incluyen `extract_source_clients`
- _Verificación pytest (unit):_ `test_worker_settings_register_extract_source_clients` — **a crear**

#### Scenario: la frontera de arq sigue cerrada

- **GIVEN** el código del reintento por saturación y el de la extracción
- **WHEN** se buscan imports de `arq` fuera de `infrastructure/adapters/queue/`
- **THEN** no hay ninguno
- _Verificación pytest:_ `test_arq_not_imported_outside_adapter` (existente, `tests/unit/test_arq_adapter.py:128`)
