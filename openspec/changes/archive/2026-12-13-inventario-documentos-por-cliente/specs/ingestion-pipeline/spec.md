# Delta: ingestion-pipeline

> **Change:** `inventario-documentos-por-cliente` (diseño D6). La extracción de clientes es un paso
> **posterior y no fatal**: el pipeline de `pipeline-descarga-raw-parsea-chunk-persiste` no cambia; el
> worker encola la extracción después de que la ingesta terminó con éxito.

## ADDED Requirements

### Requirement: el-exito-de-la-ingesta-encola-la-extraccion-de-clientes-best-effort

Cuando `ingest_source` termina con éxito (la fuente quedó `completed` y la transacción de ingesta
commiteó), el worker MUST encolar el job `extract_source_clients` con `org_id` y `source_id`, salvo
que `CLIENT_EXTRACTION_ENABLED` esté apagado. El encolado MUST ocurrir **después** del commit y del
log de éxito, y cualquier excepción al encolar MUST capturarse, registrarse como WARNING y **no**
propagarse: el resultado de la ingesta MUST seguir siendo éxito. Una ingesta que falla, que aborta por
borrado o que queda `pending_parser` MUST NOT encolar la extracción.

#### Scenario: una falla al encolar no hace fallar la ingesta

- **GIVEN** una ingesta exitosa y un `ctx["redis"]` falso cuyo encolado lanza excepción
- **WHEN** termina `ingest_source`
- **THEN** el job reporta éxito, la fuente queda `completed` y hay un WARNING
- _Verificación pytest (unit):_ `test_ingest_success_survives_a_failing_extraction_enqueue` — **a crear**

#### Scenario: una ingesta exitosa encola exactamente una extracción

- **GIVEN** una ingesta exitosa con el switch encendido
- **WHEN** termina `ingest_source`
- **THEN** se encoló exactamente un `extract_source_clients` con ese `org_id` y `source_id`
- _Verificación pytest (unit):_ `test_ingest_success_enqueues_one_client_extraction` — **a crear**

#### Scenario: una ingesta fallida o abortada no encola

- **GIVEN** una ingesta que termina `failed`, y otra que aborta porque la fuente fue borrada
- **WHEN** terminan
- **THEN** ninguna encoló `extract_source_clients`
- _Verificación pytest (unit):_ `test_failed_or_aborted_ingest_does_not_enqueue_extraction` — **a crear**

#### Scenario: con el switch apagado no se encola

- **GIVEN** `CLIENT_EXTRACTION_ENABLED=false` y una ingesta exitosa
- **WHEN** termina `ingest_source`
- **THEN** no se encoló nada
- _Verificación pytest (unit):_ `test_ingest_does_not_enqueue_extraction_when_disabled` — **a crear**
