# ADR-022 — Embeddings: BGE-m3 (1024 dims) + columna `vector(1024)` + índice HNSW

| Campo | Valor |
|-------|-------|
| ID | ADR-022 |
| Fecha | 2026-06-06 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

B4 vectoriza los chunks (que B3 persistió sin embedding) para habilitar el retrieval semántico de B5. Hay que fijar tres cosas que definen el esquema y el índice: el **modelo** de embeddings, su **dimensión**, y el **tipo de índice** vectorial en pgvector. El roadmap (v0.1.0) decía "BGE-m3 (768 dims)", pero ese número era inconsistente con el design de B3 (que ya reservaba `vector(1024)`).

## Decisión

- **Modelo: BGE-m3** (BAAI), multilingüe (ES + EN), servido vía Ollama (ver ADR-023).
- **Dimensión: 1024.** Verificado contra el model card oficial de `BAAI/bge-m3` (dense = 1024). El "768" del roadmap era un error de copy-paste (768 es BGE-base/large) — corregido en B4.0.
- **Columna `chunks.embedding vector(1024)` NULLABLE.** La columna actúa como última barrera de dimensión (pgvector rechaza cualquier vector ≠ 1024 en el INSERT). Nullable para que los chunks de B3 (sin embedding) sigan válidos.
- **Índice HNSW parcial**: `USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64) WHERE deleted_at IS NULL`. Cosine es la métrica que B5 usará. Parcial (igual que `ix_chunks_source_active`) para no indexar chunks soft-deleted.
- La migración ejecuta `CREATE EXTENSION IF NOT EXISTS vector` (idempotente: en prod B1 ya la crea vía `postInitApplicationSQL`/ADR-017; hace la migración autocontenida para testcontainers).

## Consecuencias

- La dimensión queda blindada en tres capas: el model card, la validación del adapter (ADR-023) y la columna `vector(1024)`.
- HNSW da recall alto out-of-the-box para inserts incrementales (la ingesta es continua), sin reindex.
- La columna nullable preserva la compatibilidad con los chunks de B3 (no requiere backfill).
- La imagen de Postgres debe traer los binarios de pgvector (`pgvector/pgvector:pg16` en tests; imagen CNPG en prod).

## Alternativas descartadas

- **768 dims**: es BGE-base/large, no BGE-m3. Habría hecho fallar todo INSERT de embedding real contra `vector(768)`. Descartado (error del roadmap).
- **IVFFlat**: no se puede crear sobre tabla vacía y requiere REINDEX periódico al crecer; peor para un dataset dinámico con inserts continuos. HNSW gana para este caso.
- **Distancia L2 / inner product**: el retrieval semántico de BGE-m3 usa cosine; `vector_cosine_ops` es coherente con B5.
