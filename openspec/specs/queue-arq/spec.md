# Spec: queue-arq

> **Capability:** `queue-arq`
> **Origen:** `openspec/changes/bloque-3-api-ingesta/specs/queue-arq/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-3-api-ingesta`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `queue-arq` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.3 + B3.4 |
| Trazabilidad proposal | §What Changes §3 "Cola Arq sobre Valkey + dead-letter" + §4 "QueuePort + adaptador de cola"; §Riesgos R4 (fail-open en la cola) |
| Decisiones resueltas | AD-008: Arq (async, Redis-native) sobre Valkey; dead-letter explícito tras N reintentos; `QueuePort` es el único contrato que el dominio/aplicación conoce; `ArqQueueAdapter` vive en `infrastructure/adapters/queue/`; el job lleva `org_id` + `project_ids` (lista) como tenant context |
| ADR relacionados | ADR-008 (Arq sobre Valkey), ADR-016 (Valkey protocolo Redis) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/adapters/queue/arq_adapter.py` (nuevo), `apps/backend/src/mobeats_kb/infrastructure/workers/` (nuevo) |
| Depende de | B1 (Valkey corriendo en `mobeats-kb-valkey`), B3.0 (gate) |
| Habilita | B3.2 (`POST /sources` encola), B3.7 (ingestion worker) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_arq_adapter.py apps/backend/tests/integration/test_queue_arq.py -v --tb=short` |

---

## Nota de testing (Strict TDD)

- **Unit tests** (`test_arq_adapter.py`): `ArqQueueAdapter` con Valkey fake (fakeredis async) — verifican enqueue, get_status, y que el adaptador no exporta Arq fuera de la capa infra.
- **Integration tests** (`test_queue_arq.py`): testcontainer con Valkey real — verifican retry, dead-letter, y que el tenant context llega al worker.

Los tests de dead-letter MUST existir antes de implementar el worker. El test que verifica que `job_agota_reintentos → dead-letter` DEBE fallar (RED) si no hay dead-letter configurado.

Runner: `uv run pytest apps/backend/tests/ -k "queue or arq" -v --tb=short`

---

## Requirements

### Requirement: queueport-adaptador-arq

MUST existir `ArqQueueAdapter` que implementa `QueuePort` (`enqueue`, `get_status`) sobre Arq/Valkey. El adaptador MUST ser el único lugar en la codebase donde se importa `arq`. El dominio/aplicación MUST depender solo del `QueuePort` ABC — nunca de Arq directamente.

#### Scenario: enqueue retorna un job_id string

- **GIVEN** un `ArqQueueAdapter` conectado a Valkey (fakeredis async)
- **WHEN** se llama `await adapter.enqueue("ingest_document", {"source_id": "abc", "org_id": "...", "project_id": "..."}, queue="default")`
- **THEN** retorna un `str` no vacío (job_id de Arq)
- _Verificación pytest:_ `test_enqueue_returns_job_id` — assert `isinstance(job_id, str)` y `len(job_id) > 0`

#### Scenario: get_status retorna el estado del job

- **GIVEN** un job encolado con `enqueue(...)`
- **WHEN** se llama `await adapter.get_status(job_id)`
- **THEN** retorna un dict con al menos `{"status": "queued" | "in_progress" | "complete" | "failed"}`
- _Verificación pytest:_ `test_get_status_returns_dict_with_status`

#### Scenario: arq no se importa fuera del adaptador

- **GIVEN** el codebase completo
- **WHEN** se buscan imports de `arq` en archivos fuera de `infrastructure/adapters/queue/`
- **THEN** no se encuentra ningún `import arq` ni `from arq` en el dominio, aplicación, ni en otros adaptadores
- _Verificación pytest:_ `test_arq_not_imported_outside_adapter` — `grep`/`ast.parse` sobre el tree; assert 0 hits fuera del directorio del adaptador

---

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
- _Verificación pytest (unit):_ `test_client_extraction_retries_only_on_llm_unavailable`

#### Scenario: el worker registra el job de extracción

- **GIVEN** `WorkerSettings`
- **WHEN** se inspeccionan sus funciones
- **THEN** incluyen `extract_source_clients`
- _Verificación pytest (unit):_ `test_worker_settings_register_extract_source_clients`

#### Scenario: la frontera de arq sigue cerrada

- **GIVEN** el código del reintento por saturación y el de la extracción
- **WHEN** se buscan imports de `arq` fuera de `infrastructure/adapters/queue/`
- **THEN** no hay ninguno
- _Verificación pytest:_ `test_arq_not_imported_outside_adapter` (existente, `tests/unit/test_arq_adapter.py:128`)

---

### Requirement: tenant-context-en-el-job

Cada job encolado por B3 (específicamente el job de ingesta) MUST llevar el tenant context (`org_id`, `project_ids`) como parte del payload. `project_ids` MUST ser una lista de strings UUID (no un string singular) — el payload real siempre encola exactamente una colección hoy (`[collection_id]`), pero la forma de la clave es plural desde su introducción y no se renombra: hacerlo rompería jobs ya encolados en Valkey al momento del deploy. El worker MUST recibir y poder usar ese context (para invocar la capa de persistencia con RLS correcto en el worker).

#### Scenario: payload del job incluye org_id y project_ids

- **GIVEN** un endpoint `POST /collections/{id}/sources` que encola un job de ingesta
- **WHEN** se hace la request y se inspecciona el payload del job en Valkey
- **THEN** el payload contiene `org_id` (string UUID) y `project_ids` (lista de strings UUID)
- _Verificación pytest:_ `test_ingestion_job_payload_has_tenant_context` — enqueue + inspect Valkey key; assert keys presentes

#### Scenario: worker de ingesta recibe org_id y project_ids del payload

- **GIVEN** un job con payload `{"source_id": "...", "org_id": "<uuid>", "project_ids": ["<uuid>"]}`
- **WHEN** el worker procesa el job
- **THEN** el handler del worker puede acceder a `ctx["job_payload"]["org_id"]` y `ctx["job_payload"]["project_ids"]`
- _Verificación pytest:_ `test_worker_receives_tenant_context_from_payload`

---

### Requirement: la-clave-de-payload-de-coleccion-no-se-renombra-en-la-cola

(Agregado por `adr-040-rename-restante`.)

El payload del job de ingesta MUST seguir llevando el/los identificador(es) de colección de tenant
bajo la clave literal `project_id`/`project_ids` — el nombre de campo NO sigue el rename
HTTP/código de ADR-040. El worker MUST seguir leyendo esa clave sin cambio. Ningún handler ni test
posterior a este cambio MUST introducir `collection_id`/`collection_ids` como clave del payload de
cola: jobs ya encolados en Valkey al momento del deploy dejarían de parsear.

#### Scenario: un job encolado antes de este cambio sigue parseando después de desplegarlo

- **GIVEN** un job en Valkey con payload `{"source_id": "...", "org_id": "...", "project_ids": [...]}`
  encolado con el código previo a ADR-040
- **WHEN** el worker actualizado por este cambio lo procesa
- **THEN** el worker lee `project_id`/`project_ids` exactamente igual que antes y completa el job
- _Verificación pytest:_ `test_worker_still_parses_pre_rename_job_payload_key`
  (`tests/integration/test_queue_arq.py:512`) — verifica por firma que `ingest_source` y
  `run_ingest_source` siguen aceptando `project_ids` y que ninguna introdujo
  `collection_id`/`collection_ids`, y que un payload pre-rename bindea de verdad. Confirmado en las
  dos direcciones: verde sobre el código real, rojo al renombrar el kwarg a `collection_ids`.

---

### Requirement: cron-de-sync-de-drive-apagado-por-defecto-y-sin-solapamiento

MUST registrarse un cron job de sincronización de Drive en la configuración del worker. El cron MUST
nacer **apagado por configuración**: apagarlo MUST devolver el sistema al comportamiento actual
(ingesta manual) sin revertir código ni migración.

Dos corridas del cron MUST NOT procesar el mismo corpus de forma solapada: la corrida MUST tomar un
lock por corpus y salir sin error si otra está en curso. Esa regla de "salir" aplica **sólo al
cron**, que vuelve a intentar en el tick siguiente. El job de **sincronización inicial** disparado
por el alta de un vínculo NO es una corrida de cron y MUST reintentar en vez de salir (ver
`drive-sync`): descartarlo dejaría la carpeta recién vinculada sin efecto observable, que es
justamente lo que ese encolado existe para evitar.

El flag que apaga el sync MUST apagar **los dos disparadores**, el cron y el encolado por alta de
vínculo. El plan de rollback del ciclo dice que apagar el flag devuelve el sistema al comportamiento
actual (ingesta manual) sin revertir código: si el alta de un vínculo siguiera encolando, ese flag
dejaría de ser una palanca de rollback y pasaría a ser media palanca. Con el sync apagado, el `PUT`
del link MUST seguir validando y persistiendo el vínculo, y la carpeta MUST quedar en estado
**pendiente**. El cron MUST acotar su trabajo al techo de
ítems por corrida definido en `drive-sync`, para no inundar la cola de ingesta (R4) ni cruzar el
umbral de staleness del janitor `reconcile_orphaned_sources` (R5).

Una excepción dentro de una corrida MUST NOT tumbar el worker: MUST registrarse, la corrida MUST
terminar marcada como fallida y el cursor MUST NOT avanzar.

#### Scenario: con el flag apagado el cron no hace nada

- **GIVEN** la configuración del worker con el sync de Drive deshabilitado
- **WHEN** se dispara el cron
- **THEN** no realiza ninguna llamada a Drive ni encola ningún job de ingesta
- _Verificación pytest:_ `test_drive_sync_cron_is_a_noop_when_disabled` — **a crear**

#### Scenario: con el flag apagado, vincular una carpeta no encola nada

- **GIVEN** la configuración con el sync de Drive deshabilitado
- **WHEN** `PUT /areas/{id}/folders/C/link` valida y persiste un link accesible
- **THEN** no se encola ningún job de sincronización inicial
- **AND** la carpeta queda vinculada y en estado **pendiente**
- _Verificación pytest:_ `test_disabled_sync_flag_also_disables_the_enqueue_on_link` — **a crear**

#### Scenario: el cron está registrado en la configuración del worker

- **GIVEN** `WorkerSettings`
- **WHEN** se enumeran sus cron jobs
- **THEN** el de sync de Drive está presente
- _Verificación pytest:_ `test_worker_settings_registers_the_drive_sync_cron` — **a crear**

#### Scenario: dos corridas concurrentes no se solapan sobre el mismo corpus

- **GIVEN** una corrida de sync en curso sobre un corpus
- **WHEN** se dispara otra corrida sobre el mismo corpus
- **THEN** la segunda termina sin procesar ítems y sin error
- _Verificación pytest:_ `test_drive_sync_cron_skips_when_another_run_holds_the_corpus_lock` — **a crear**

#### Scenario: una excepción en la corrida no tumba el worker

- **GIVEN** una corrida cuyo procesamiento lanza una excepción inesperada
- **WHEN** el cron la ejecuta
- **THEN** el worker sigue vivo y procesando otros jobs
- **AND** el cursor del corpus no avanzó
- _Verificación pytest:_ `test_drive_sync_cron_exception_does_not_crash_the_worker` — **a crear**

---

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
- _Verificación pytest:_ `test_worker_processes_one_job_at_a_time` (`tests/unit/test_worker_concurrency_invariant.py`)

#### Scenario: el perfil AWS despliega una sola réplica del worker

- **GIVEN** `charts/mobeats-kb/values-aws.yaml`
- **WHEN** se lee `worker.replicaCount`
- **THEN** vale `1`
- _Verificación pytest:_ `test_values_aws_runs_a_single_worker_replica` (mismo archivo)
