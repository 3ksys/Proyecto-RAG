# Delta for queue-arq

Base: `openspec/specs/queue-arq/spec.md`. Carril **Medio**. Fuente: brief resuelto, puntos 2 y 4.

`worker-base-con-retry` describía un reintento automático que ningún job de producción ejercía: arq
solo re-encola un job que lanza su señal de reintento (`arq.Retry`), y ningún job la lanzaba; los
tres tests la simulan lanzándola a mano (`tests/integration/test_queue_arq.py:53-87`). Este delta
cierra la brecha **parcialmente**: agrega el reintento real solo para la saturación de embeddings.
Corrige además el default declarado (3) contra el valor vigente (`WorkerSettings.max_tries = 4`).

## MODIFIED Requirements

### Requirement: worker-base-con-retry

MUST existir un worker base Arq que procese jobs con retry con espera, gatillado por la señal de
reintento de arq. El número máximo de intentos MUST ser configurable (`WorkerSettings.max_tries`,
vigente: 4). El reintento es **opt-in por clase de fallo**: hoy lo usa únicamente el job de ingesta
ante la saturación de embeddings (ver `ingestion-pipeline`
§saturacion-de-embeddings-reintenta-el-job-con-espera-creciente). Toda otra excepción de un job
MUST conservar su comportamiento actual de **un solo intento**. La señal de reintento MUST
construirse solo dentro de `infrastructure/adapters/queue/` (requirement `queueport-adaptador-arq`).
El reintento MUST quedar registrado en logs y en el span del job (ver `auto-instrumentation`).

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
- _Verificación pytest:_ `test_non_throttling_ingest_failure_runs_exactly_once` — a crear (`tests/unit/test_run_ingest_source_throttling_retry.py`)

#### Scenario: la frontera de arq sigue cerrada

- **GIVEN** el código del reintento por saturación
- **WHEN** se buscan imports de `arq` fuera de `infrastructure/adapters/queue/`
- **THEN** no hay ninguno
- _Verificación pytest:_ `test_arq_not_imported_outside_adapter` (existente, `tests/unit/test_arq_adapter.py:128`)

## ADDED Requirements

### Requirement: un-solo-consumidor-de-la-cuota-de-embeddings

El worker MUST procesar un job a la vez (`WorkerSettings.max_jobs = 1`) y el perfil
`values-aws.yaml` MUST desplegar **una** réplica del worker. Ingesta y consultas comparten una sola
cuota de tokens de Bedrock; el throughput de ingesta no es requisito y la pérdida de redundancia del
worker es aceptada (decisión del usuario). Un cambio de cualquiera de los dos valores MUST romper un
test.

#### Scenario: max_jobs está fijado en 1

- **GIVEN** `WorkerSettings`
- **WHEN** se lee `max_jobs`
- **THEN** vale `1`
- _Verificación pytest:_ `test_worker_processes_one_job_at_a_time` — a crear (`tests/unit/test_worker_concurrency_invariant.py`)

#### Scenario: el perfil AWS despliega una sola réplica del worker

- **GIVEN** `charts/mobeats-kb/values-aws.yaml`
- **WHEN** se lee `worker.replicaCount`
- **THEN** vale `1`
- _Verificación pytest:_ `test_values_aws_runs_a_single_worker_replica` — a crear (mismo archivo)
