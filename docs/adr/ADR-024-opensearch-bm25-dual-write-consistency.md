# ADR-024 — Indexado BM25 en OpenSearch + consistencia del dual-write PG↔OpenSearch

| Campo | Valor |
|-------|-------|
| ID | ADR-024 |
| Fecha | 2026-06-06 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El retrieval híbrido del PRD combina búsqueda semántica (pgvector) y léxica (OpenSearch BM25). B4 (write-only) debe **indexar cada chunk en OpenSearch** además de persistir su vector en Postgres. Esto crea un **dual-write a dos sistemas no transaccionales entre sí**: pgvector (dentro de la txn del worker) y OpenSearch (HTTP, fuera de toda txn). Hay que decidir el alcance del adapter y, sobre todo, **cómo mantener OpenSearch consistente con Postgres** — en particular en la **re-ingestión** (ADR-021), donde los chunks viejos se soft-deletean y se crean nuevos.

## Decisión

- **`OpenSearchSearchAdapter`** (`SearchPort`) **write-only en B4**: `index` / `delete` / `delete_by_term`; `lexical_search` se implementa pero su uso (query/RRF) es B5 (D5).
- **Índice compartido `mobeats-kb-chunks`**, multi-tenant por **filtro keyword** (`org_id`/`project_id`/`source_id`/`language` como `keyword`, `text` analizado BM25, `chunk_index` integer). El aislamiento en lectura (B5) lo impone el filtro de query sobre estos keywords (OpenSearch no tiene RLS de Postgres).
- **Orden `embed → persist → index` dentro de la txn del worker** (D7/D8). Postgres es la **fuente de verdad**; OpenSearch es un índice **derivado reconstruible**.
- **Consistencia en re-ingestión (la decisión clave)**: antes de re-indexar, el use case llama `delete_by_term(source_id)` para **borrar todos los docs previos de esa source** en OpenSearch. Los `chunk.id` son UUIDs **frescos por versión**, así que la idempotencia por `doc_id` NO basta entre versiones — sin el `delete_by_term`, la re-ingestión dejaría los docs de la versión vieja **huérfanos** (ruido BM25 para B5). Es idempotente: la ingesta inicial borra 0 docs. `delete_by_term` **refresca el índice antes** del `delete_by_query` para no dejar docs recién indexados (en buffer) sin borrar.

## Consecuencias

- OpenSearch refleja **exactamente** los chunks activos de la última ingesta (test endurecido a `indexed_ids == active_ids`, no subset).
- La ventana de fallo post-index (index OK + commit PG falla) se **cierra en el reproceso**: el `delete_by_term` del reproceso limpia cualquier huérfano de la corrida fallida antes de re-indexar. Consistencia **eventual** vía reproceso idempotente (no se intenta 2PC — sobredimensionado para un índice derivado).
- B5 puede filtrar por `org_id`/`project_id`/`source_id` con seguridad de que solo verá la versión activa.

## Alternativas descartadas

- **Indexar sin limpiar** (lo que tenía la primera implementación): deja docs huérfanos de versiones viejas → ruido BM25. Es el bug que cazó la revisión adversarial; descartado.
- **`doc_id` estable por `(source_id, chunk_index)`**: frágil — si la cantidad de chunks cambia entre versiones, quedan índices viejos sin sobrescribir.
- **Outbox / 2PC**: sobredimensionado. OpenSearch es derivado y reconstruible desde PG (la fuente de verdad); la consistencia eventual vía reproceso es suficiente.
- **Un índice por tenant**: innecesario para el volumen; el filtro keyword sobre un índice compartido escala y simplifica la operación.
