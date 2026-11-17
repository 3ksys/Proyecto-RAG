# Delta for ingestion-pipeline

Base: `openspec/specs/ingestion-pipeline/spec.md`. Carril **Medio**. Fuente: brief resuelto, puntos 2
y 6.

Re-ejecutar el job es seguro porque el pipeline corre en UNA transacción y el embedding precede a
toda escritura de chunks: un fallo de embedding no deja chunks
(`embedding-pipeline-integration` §integracion-embed-index-en-use-case, escenario "orden de
operaciones", `test_operation_order_embed_persist_index`). La copia canónica del raw se re-escribe
sobre la misma clave (§pipeline-descarga-raw-parsea-chunk-persiste), sin segundo objeto.

## ADDED Requirements

### Requirement: saturacion-de-embeddings-reintenta-el-job-con-espera-creciente

Cuando el pipeline de ingesta falla con `EmbeddingThrottledError`, el worker MUST tratarlo en una
rama propia, evaluada ANTES de la rama genérica que produce `persistence_failed`:

- Si quedan intentos (`job_try < max_tries`): MUST escribir la fuente en `queued`, sin diagnóstico de
  fallo, en una transacción nueva e independiente, y MUST re-encolar el job con una espera creciente
  por intento: 120 s tras el 1.º, 300 s tras el 2.º, 600 s tras el 3.º. MUST NOT escribir `failed`
  ni dead-letter en un intento intermedio.
- En el último intento: MUST escribir `failed` con el diagnóstico prefijado `embedding_throttled: `
  y re-lanzar, de modo que el dead-letter existente lo registre.
- Si la fuente fue soft-deleteada, MUST NOT escribir estado ni re-encolar (mismo cerco que el paso 0
  de §pipeline-descarga-raw-parsea-chunk-persiste).

Como cada intento escribe estado, `updated_at` se renueva y el reconciliador de huérfanos (7200 s)
MUST NOT marcar `orphaned` a una fuente que está esperando su reintento.

#### Scenario: un intento intermedio re-encola con la espera de su intento

- **GIVEN** un pipeline que lanza `EmbeddingThrottledError`, con `job_try` en 1, 2 y 3 y `max_tries = 4`
- **WHEN** corre `run_ingest_source`
- **THEN** la fuente queda `queued` sin diagnóstico, y el job pide re-encolado con 120, 300 y 600 s respectivamente
- **AND** no se escribió `failed` ni dead-letter
- _Verificación pytest:_ `test_embedding_throttling_requeues_with_increasing_defer` — a crear (`tests/unit/test_run_ingest_source_throttling_retry.py`, parametrizado por intento)

#### Scenario: el último intento falla con su propio prefijo

- **GIVEN** el mismo pipeline con `job_try == max_tries`
- **WHEN** corre `run_ingest_source`
- **THEN** la fuente queda `failed` con diagnóstico que empieza con `embedding_throttled: `, nunca `persistence_failed`, y la excepción se re-lanza
- _Verificación pytest:_ `test_last_try_of_embedding_throttling_marks_failed_with_its_own_prefix` — a crear

#### Scenario: la rama genérica conserva su clase

- **GIVEN** un pipeline que falla después del parseo con una excepción que no es `EmbeddingThrottledError` (genérica, o un `EmbeddingAdapterError` de otra clase)
- **WHEN** corre `run_ingest_source`
- **THEN** la fuente se clasifica `persistence_failed`, como hoy, en un solo intento
- _Verificación pytest:_ `test_post_parse_failure_still_classifies_as_persistence_failed` (existente, `tests/unit/test_run_ingest_source_failure_classification.py:241`) y `test_non_throttling_embedding_error_still_classifies_as_persistence_failed` — a crear (mismo archivo)

#### Scenario: una fuente borrada no se re-encola

- **GIVEN** una fuente soft-deleteada y un pipeline que lanza `EmbeddingThrottledError` en un intento intermedio
- **WHEN** corre `run_ingest_source`
- **THEN** no se escribe estado y no se pide re-encolado
- _Verificación pytest:_ `test_embedding_throttling_does_not_requeue_a_deleted_source` — a crear

#### Scenario: el reintento termina con chunks completos y sin duplicados

- **GIVEN** Postgres real y un embedding que hace throttling en el 1.er intento y responde bien en el 2.º
- **WHEN** el job corre sus dos intentos
- **THEN** la fuente queda `completed` con un juego único de chunks, todos con embedding
- _Verificación pytest:_ `test_throttled_ingest_succeeds_on_retry_without_duplicate_chunks` — a crear (`tests/integration/test_ingestion_throttling_retry.py`)

### Requirement: comando-de-reencolado-de-fuentes-fallidas

MUST existir `python -m mobeats_kb.infrastructure.ops.reenqueue_failed_sources` que re-encola
fuentes `failed`, con `--org-id` obligatorio y uno de dos selectores: `--source-id` (repetible) o
`--collection-id` más `--failure-code` opcional; y `--dry-run`. Corre con el rol de la app
(NOBYPASSRLS), fijando el contexto de tenant por organización, como
`infrastructure/ops/reingest_letter_spaced_pdfs.py`. Solo una fuente `failed` y no borrada es
elegible, y la transición a `queued` MUST ser condicional a que siga `failed` al escribir. El job
MUST encolarse con el payload reconstruido desde la fila. Si el encolado falla, la fuente MUST volver
a `failed` con su diagnóstico previo y el comando MUST reportarlo.

#### Scenario: dry-run lista y no toca nada

- **GIVEN** fuentes `failed` y `completed` en una colección
- **WHEN** se corre con `--collection-id` y `--dry-run`
- **THEN** lista solo las `failed`, no escribe estado y no encola
- _Verificación pytest:_ `test_reenqueue_dry_run_lists_only_failed_and_writes_nothing` — a crear (`tests/integration/test_reenqueue_failed_sources.py`; los cuatro escenarios de este requirement viven ahí porque el predicado condicional de SQL solo se ejerce contra Postgres real)

#### Scenario: el filtro por código de fallo restringe la selección

- **GIVEN** fuentes `failed` con códigos `embedding_throttled` y `parse_failed`
- **WHEN** se corre con `--failure-code embedding_throttled`
- **THEN** solo se re-encolan las de ese código, en `queued`, con payload igual al de su alta
- _Verificación pytest:_ `test_reenqueue_filters_by_failure_code_and_rebuilds_payload` — a crear

#### Scenario: una fuente no fallida no se re-encola

- **GIVEN** `--source-id` de una fuente `completed`, y otra que pasa a `processing` entre la lectura y la escritura
- **WHEN** se corre el comando
- **THEN** ninguna de las dos se encola y el comando las reporta como no elegibles
- _Verificación pytest:_ `test_reenqueue_skips_sources_that_are_not_failed_at_write_time` — a crear

#### Scenario: un encolado fallido no deja la fuente en cola

- **GIVEN** una fuente `failed` y una cola que rechaza el encolado
- **WHEN** se corre el comando
- **THEN** la fuente vuelve a `failed` con su diagnóstico previo y el comando sale con error
- _Verificación pytest:_ `test_reenqueue_restores_failed_when_enqueue_fails` — a crear
