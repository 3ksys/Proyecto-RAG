# Delta for reingestion

Base: `openspec/specs/reingestion/spec.md`. Este delta es puramente aditivo — ningún
requirement existente cambia; `reingesta-soft-deletes-chunks-viejos` gana su primer camino de
producción que lo dispara.

## ADDED Requirements

### Requirement: overwrite-es-primer-disparador-de-produccion

El flujo de sobrescritura de `api-endpoints` (confirmación de overwrite sobre una fuente
`manual`, capability `source-duplicate-detection`) MUST ser el primer camino de producción que
encola `ingest_source` con un `source_id` ya existente y con chunks activos, disparando el
comportamiento ya definido por `reingesta-soft-deletes-chunks-viejos`. Hasta este cambio, esa
lógica solo se ejercitaba desde `tests/integration/test_reingestion.py`; ningún caller de
producción reutilizaba un `source_id`.

#### Scenario: una sobrescritura confirmada dispara el soft-delete de chunks viejos vía el pipeline real

- GIVEN una fuente `manual` con 5 chunks activos y `source_id = S`
- WHEN se confirma sobrescritura vía `POST .../sources/upload` y el job `ingest_source` corre para `S`
- THEN los 5 chunks viejos quedan con `deleted_at` no nulo, se insertan chunks nuevos activos, y `sources.version` se incrementa
- _Verificación pytest:_ `test_upload_overwrite_end_to_end_triggers_reingestion_soft_delete` (integration, Postgres real)
