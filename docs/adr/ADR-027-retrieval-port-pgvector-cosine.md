# ADR-027 — `RetrievalPort` + `PgVectorRetrievalAdapter` (cosine pgvector)

| Campo | Valor |
|-------|-------|
| ID | ADR-027 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

B4 introdujo `ChunkRepositoryPort` (escritura: `persist_chunks`, `has_active_chunks`) y `SearchPort` (búsqueda léxica BM25 en OpenSearch). Para B5 se necesita búsqueda semántica cosine sobre los vectores `chunks.embedding` almacenados en pgvector. Se evalúa si extender uno de los puertos existentes o crear uno nuevo.

Además, el aislamiento multi-tenant (RLS) es un requisito bloqueante: las queries de retrieval deben operar bajo el GUC `app.current_org_id` seteado por el caller (el router), y la ausencia del GUC debe resultar en 0 filas (fail-closed).

## Decisión

- **Puerto nuevo `RetrievalPort`** (`ports/retrieval_port.py`) — NO extiende `ChunkRepositoryPort` (que es de escritura) ni `SearchPort` (que es BM25, sin cosine pgvector). Principio de Segregación de Interfaces (ISP): cada puerto tiene una responsabilidad cohesiva.
- **`RetrievedChunk`** frozen dataclass en `ports/retrieval_port.py`: `chunk_id: str`, `text: str`, `source_url: str`, `chunk_index: int`, `score: float` (cosine similarity ∈ [0,1]).
- **`PgVectorRetrievalAdapter`** (`infrastructure/persistence/postgres/retrieval_adapter.py`): ejecuta la query cosine SQL con el operador `<=>` de pgvector, convirtiendo la distancia a similitud via `score = 1 - distance`. El vector de query se pasa como literal pgvector con `CAST(:qvec AS vector)`.
- **Filtros obligatorios**: `WHERE embedding IS NOT NULL AND deleted_at IS NULL AND project_id = :pid` — excluye chunks sin vector y chunks soft-deleted. El `ORDER BY embedding <=> ... LIMIT :k` toma los top-k por similitud cosine.
- **RLS vía GUC del caller**: el adapter no setea el GUC — eso es responsabilidad del router (composition root). Sin GUC → la política RLS de PostgreSQL filtra todo → 0 filas (fail-closed, nunca fail-open).
- `sqlalchemy` y `asyncpg` confinados a `infrastructure` — el contrato `import-linter` lo verifica.

## Consecuencias

- `ChunkRepositoryPort` y `SearchPort` permanecen inalterados (B3/B4 sin regresión).
- Los nodos del grafo LangGraph (`retriever`) dependen del `RetrievalPort` inyectado; el SQL de pgvector es invisible para ellos.
- El adapter puede usarse en tests de integración con un Postgres real (testcontainers) sin necesidad de un servidor externo adicional.
- La columna `embedding IS NOT NULL` en el filtro evita errores de tipo en pgvector cuando hay chunks sin vector (B3 legacy).

## Alternativas descartadas

- **Extender `ChunkRepositoryPort`**: viola ISP — mezcla escritura (persist) con lectura semántica (retrieve); complica los mocks en tests.
- **Extender `SearchPort`**: `SearchPort` es un contrato para BM25 (OpenSearch); añadir cosine pgvector crearía una abstracción que miente sobre su implementación real.
- **Cosine en OpenSearch**: pgvector ya almacena los embeddings y tiene índice HNSW cosine (ADR-022); duplicar en OpenSearch añade complejidad sin beneficio para el retrieval semántico.
