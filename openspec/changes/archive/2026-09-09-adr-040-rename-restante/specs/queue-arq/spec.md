# Delta for queue-arq

> **Decisión explícita, ya tomada (no se reabre acá):** la clave de payload de la cola ARQ que
> transporta identificadores de colección de tenant MUST NOT renombrarse — jobs ya encolados
> dejarían de parsear. Este delta hace esa exención NORMATIVA para que apply/tasks no la
> "complete" por inercia del resto del rename.
>
> **Discrepancia encontrada, no corregida acá:** el texto de este spec (`tenant-context-en-el-job`)
> describe la clave en singular, `project_id: str`. El código real
> (`infrastructure/workers/ingest.py:52,163`) usa **`project_ids: list[str]`** (plural, ya migrado a
> lista en algún cambio posterior a este spec). Es un defecto de spec desactualizado independiente
> de ADR-040 — no se resuelve en este cambio, se deja anotado para que tasks decida si abre un delta
> aparte.

## ADDED Requirements

### Requirement: la-clave-de-payload-de-coleccion-no-se-renombra-en-la-cola

El payload del job de ingesta MUST seguir llevando el/los identificador(es) de colección de tenant
bajo la clave literal `project_id`/`project_ids` — el nombre de campo NO sigue el rename HTTP/código
de este cambio. El worker MUST seguir leyendo esa clave sin cambio. Ningún handler ni test de este
cambio MUST introducir `collection_id`/`collection_ids` como clave del payload de cola.

#### Scenario: un job encolado antes de este cambio sigue parseando después de desplegarlo

- **GIVEN** un job en Valkey con payload `{"source_id": "...", "org_id": "...", "project_id": "..."}`
  encolado con el código previo a este cambio
- **WHEN** el worker actualizado por este cambio lo procesa
- **THEN** el worker lee `project_id`/`project_ids` exactamente igual que antes y completa el job
- _Verificación pytest:_ `test_worker_still_parses_pre_rename_job_payload_key` — test a escribir en
  este cambio
