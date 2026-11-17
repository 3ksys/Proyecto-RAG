# Delta for ingestion-pipeline

Base: `openspec/specs/ingestion-pipeline/spec.md`. Carril **Medio**. Fuente: brief resuelto del orquestador.

**Hueco latente que este delta cierra.** El comando de operación re-encola hoy **cualquier** fuente
`failed` seleccionada, incluidas las que fallaron en el motor de sync de Drive. Esas pueden no tener
objeto crudo (`storage_key` nulo: el worker deriva una clave legada y termina en `storage_failed`) o
conservar el `storage_key` de una versión **anterior** del archivo (el worker re-indexa bytes viejos y
marca `completed`). El endpoint de reintento y el comando comparten ahora una sola regla de
elegibilidad.

## ADDED Requirements

### Requirement: reintento-de-fuente-fallida-con-lista-cerrada-de-codigos

El reintento de una fuente `failed` MUST vivir en la capa de aplicación como **un** caso de uso,
usado tanto por `POST /collections/{collection_id}/sources/{source_id}/retry`
(`api-endpoints §post-retry-reencola-una-fuente-fallida-reintentable`) como por el comando de
operación (§comando-de-reencolado-de-fuentes-fallidas). La capa de aplicación MUST NOT importar
infraestructura ni la capa `api` (contratos de `lint-imports`).

El clasificador de códigos de fallo (hoy `_failure_code()` en `api/routers/sources.py`) y la lista de
códigos reintentables MUST vivir en `application/services/`; ni el router ni el comando de operación
MUST definir su propia copia, y el comando MUST NOT importar desde `api/` el router, sus schemas ni
el clasificador. La única excepción es `get_settings` de `api/settings.py`, que es la fuente de
configuración que usa toda la capa `infrastructure/` (17 importadores al 2026-11-17).

**Lista cerrada de reintentables**, propiedad del backend: `embedding_throttled`, `orphaned`,
`persistence_failed`, `enqueue_failed`, `storage_failed`, `timeout_failed`. **Todo otro código del
conjunto cerrado** (`sources-management §failed-source-shows-reason-and-correlation-id`) MUST ser no
reintentable: `parse_failed` y `no_text_extracted` (deterministas), `drive_fetch_failed`,
`drive_too_large` (fallos del motor de Drive: objeto crudo ausente o desactualizado),
`invalid_job_payload` y `unknown`. Un código nuevo del conjunto MUST entrar como no reintentable
hasta que un cambio lo agregue a la lista.

El reintento MUST:

1. Pasar la fuente de `failed` a `queued` **condicionado** a que siga `failed`, no borrada y en la
   colección pedida al momento de escribir, quitando su diagnóstico; y obtener en la misma operación
   el diagnóstico previo y los datos para reconstruir el payload de ingesta.
2. Confirmar esa transición en su propia transacción **antes** de encolar.
3. Encolar el job con el payload reconstruido desde la fila, igual al de su alta.
4. Si el encolado falla, devolver la fuente a `failed` con su diagnóstico **previo** y reportar el
   fallo al llamante.
5. Rechazar sin encolar —y sin dejar la fuente en `queued`— una fuente cuyo código no sea
   reintentable.

#### Scenario: la lista de reintentables es exactamente la cerrada y particiona el conjunto

- **GIVEN** el conjunto cerrado de códigos de fallo
- **WHEN** se lee la lista de reintentables
- **THEN** es exactamente `{embedding_throttled, orphaned, persistence_failed, enqueue_failed, storage_failed, timeout_failed}`, y todo otro código del conjunto, `unknown` incluido, es no reintentable
- _Verificación pytest:_ `test_retryable_failure_codes_are_exactly_the_closed_allowlist` — a crear (`tests/unit/test_retry_failed_source_use_case.py`)

#### Scenario: la transición se confirma antes de encolar

- **GIVEN** un repositorio y una cola dobles que registran el orden de las llamadas
- **WHEN** el caso de uso reintenta una fuente reintentable
- **THEN** la transición condicional se confirma antes de la llamada de encolado
- _Verificación pytest:_ `test_retry_use_case_commits_the_flip_before_enqueueing` — a crear

#### Scenario: un código no reintentable se rechaza sin encolar

- **GIVEN** una fuente `failed` con código `drive_fetch_failed`
- **WHEN** el caso de uso la reintenta
- **THEN** la rechaza como no reintentable, no llama a la cola y la fuente sigue `failed` con el mismo diagnóstico
- _Verificación pytest:_ `test_retry_use_case_refuses_a_non_retryable_code_without_enqueueing` — a crear

#### Scenario: un encolado fallido restaura el diagnóstico previo

- **GIVEN** una fuente reintentable y una cola que lanza al encolar
- **WHEN** el caso de uso la reintenta
- **THEN** se restaura `failed` con el diagnóstico previo y el llamante recibe el fallo de encolado
- _Verificación pytest:_ `test_retry_use_case_restores_the_previous_diagnostic_when_enqueue_fails` — a crear

#### Scenario: la transición condicional solo toca una fuente fallida viva de esa colección

- **GIVEN** Postgres real con una fuente `failed`, una `completed`, una `failed` soft-deleteada y una `failed` de otra colección
- **WHEN** se pide la transición para cada una con la colección de la primera
- **THEN** solo la primera pasa a `queued` sin diagnóstico, se devuelve su diagnóstico previo, y las otras tres quedan intactas
- _Verificación pytest:_ `test_conditional_requeue_flips_only_a_live_failed_source_of_that_collection` — a crear (`tests/integration/test_source_repository_retry.py`)

#### Scenario: el clasificador vive en la capa de aplicación

- **GIVEN** el árbol después del cambio
- **WHEN** corren los contratos de `lint-imports` y se busca `_failure_code` bajo `infrastructure/ops/`
- **THEN** los contratos pasan y el único import del comando desde `api/` es `get_settings`
- _Verificación pytest:_ `test_failure_code_classifies_the_closed_set` — **EXISTENTE, cambia**: importa el clasificador desde `application/services/` (`tests/unit/test_list_sources_endpoint.py`)
- _Y verificación:_ `lint-imports` en la fase de gates, sin test propio

## MODIFIED Requirements

### Requirement: comando-de-reencolado-de-fuentes-fallidas

MUST existir `python -m mobeats_kb.infrastructure.ops.reenqueue_failed_sources` que re-encola
fuentes `failed`, con `--org-id` obligatorio y uno de dos selectores: `--source-id` (repetible) o
`--collection-id` más `--failure-code` opcional; y `--dry-run`. Corre con el rol de la app
(NOBYPASSRLS), fijando el contexto de tenant por organización, como
`infrastructure/ops/reingest_letter_spaced_pdfs.py`. Solo una fuente `failed`, no borrada **y con un
código de fallo reintentable** es elegible (§reintento-de-fuente-fallida-con-lista-cerrada-de-codigos),
y la transición a `queued` MUST ser condicional a que siga `failed` al escribir. El job
MUST encolarse con el payload reconstruido desde la fila. Si el encolado falla, la fuente MUST volver
a `failed` con su diagnóstico previo y el comando MUST reportarlo. El comando MUST reutilizar el caso
de uso de reintento y su lista de reintentables, sin SQL ni clasificador propios. Con cualquier
selector, una fuente `failed` cuyo código no es reintentable MUST reportarse como no elegible y MUST
NOT encolarse.
(Previously: era elegible toda fuente `failed` no borrada, cualquiera fuese su código; el comando
tenía su propio SQL de transición y restauración e importaba `_failure_code` desde
`api/routers/sources.py`.)

#### Scenario: dry-run lista y no toca nada

- **GIVEN** fuentes `failed` y `completed` en una colección
- **WHEN** se corre con `--collection-id` y `--dry-run`
- **THEN** lista solo las `failed`, no escribe estado y no encola
- _Verificación pytest:_ `test_reenqueue_dry_run_lists_only_failed_and_writes_nothing` (`tests/integration/test_reenqueue_failed_sources.py`; los escenarios de este requirement viven ahí porque el predicado condicional de SQL solo se ejerce contra Postgres real)

#### Scenario: el filtro por código de fallo restringe la selección

- **GIVEN** fuentes `failed` con códigos `embedding_throttled` y `parse_failed`
- **WHEN** se corre con `--failure-code embedding_throttled`
- **THEN** solo se re-encolan las de ese código, en `queued`, con payload igual al de su alta
- _Verificación pytest:_ `test_reenqueue_filters_by_failure_code_and_rebuilds_payload`

#### Scenario: una fuente no fallida no se re-encola

- **GIVEN** `--source-id` de una fuente `completed`, y otra que pasa a `processing` entre la lectura y la escritura
- **WHEN** se corre el comando
- **THEN** ninguna de las dos se encola y el comando las reporta como no elegibles
- _Verificación pytest:_ `test_reenqueue_skips_sources_that_are_not_failed_at_write_time`

#### Scenario: un encolado fallido no deja la fuente en cola

- **GIVEN** una fuente `failed` y una cola que rechaza el encolado
- **WHEN** se corre el comando
- **THEN** la fuente vuelve a `failed` con su diagnóstico previo y el comando sale con error
- _Verificación pytest:_ `test_reenqueue_restores_failed_when_enqueue_fails`

#### Scenario: un código no reintentable se reporta como no elegible

- **GIVEN** `--source-id` de una fuente `failed` con código `drive_fetch_failed`, y por separado `--collection-id` sobre una colección con una fuente `parse_failed` y otra `orphaned`
- **WHEN** se corre el comando
- **THEN** la `drive_fetch_failed` y la `parse_failed` se reportan como no elegibles y siguen `failed` con su diagnóstico; solo la `orphaned` se re-encola
- _Verificación pytest:_ `test_reenqueue_reports_a_non_retryable_failure_code_as_not_eligible` — a crear (`tests/integration/test_reenqueue_failed_sources.py`)
