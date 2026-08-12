# Spec: vector-persistence-pgvector

> **Capability:** `vector-persistence-pgvector`
> **Origen:** `openspec/changes/bloque-4-embeddings/specs/vector-persistence-pgvector/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-4-embeddings`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `vector-persistence-pgvector` |
| Change | `bloque-4-embeddings` |
| Tarea roadmap | B4.3 (migración Alembic: columna + índice HNSW) + B4.4 (escritura del vector en `persist_chunks`) |
| Trazabilidad proposal | §What Changes §3 "Migración pgvector: columna + índice HNSW (B4.3)" + §4 "Escritura del vector en `persist_chunks` (B4.4)"; §Riesgos R1 (dimensión), R3 (casteo pgvector), R6 (RLS en el write) |
| Decisiones resueltas | **D1**: `vector(1024)` (BGE-m3 real; roadmap dice 768 por error — B4.0 lo corrige); **D2**: índice HNSW (`m=16`, `ef_construction=64`, `vector_cosine_ops`, parcial `WHERE deleted_at IS NULL`); **D4**: embedding persistido en el INSERT de `persist_chunks` (no UPDATE); **D5**: write-only — esta capability NO extiende `SearchPort` con `vector_search`; alcance limitado a columna + índice + escritura |
| ADR relacionados | ADR-002 (defensa en profundidad / RLS), ADR-011 (CNPG), ADR-021 (versioning + soft-delete), ADR-017 (pgvector habilitado vía `postInitApplicationSQL`); ADR B4 (dimensión 1024 / índice HNSW — a crear en `sdd-design` del bloque 4) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/<rev>_b4_add_embedding_hnsw.py` (nuevo); `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/chunk_repository.py` (`persist_chunks` + casteo pgvector) |
| Depende de | B4.2 (`OllamaEmbeddingAdapter` implementado y validando `dim == 1024`; B4.4 recibe `Chunk.embedding: Embedding` ya construido por el use case); B3.11 (migración B3 `down_revision = 'b3c4d5e6f7a8'`; tabla `chunks` y RLS ya existentes) |
| Habilita | B4.7 (integración del pipeline end-to-end: el use case puede persistir chunks con embedding real); B4.8 (test E2E: chunk con `embedding vector(1024)` en pgvector + índice HNSW usable); B5 (retrieval híbrido: la columna y el índice HNSW quedan disponibles para cosine queries) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/integration/test_vector_persistence_pgvector.py -v --tb=short` con Postgres real (testcontainers, pgvector habilitado) |

---

## Nota de testing (Strict TDD)

Esta capability replica el patrón de `chunks-persistence-rls` de B3 para los nuevos requisitos de vectorización. Los tests de integración DEBEN:

- Usar Postgres real con pgvector habilitado (testcontainer `postgres:16` con extensión `vector`; pgvector ya está habilitado en el cluster via `postInitApplicationSQL` / ADR-017).
- Aplicar `alembic upgrade head` (migraciones B2 + B3 + la nueva migración B4) antes de ejecutar assertions.
- Conectar con el rol `mobeats_app` (sin `BYPASSRLS`) para que RLS sea efectiva.
- Verificar que el INSERT del vector usa el literal pgvector correcto (`'[v1,v2,...]'::vector`) y que la columna acepta únicamente `vector(1024)`.

Los tests DEBEN existir y fallar (RED) antes de que la migración Alembic B4 y el cambio en `persist_chunks` existan. La migración y el cambio al repositorio los hacen pasar (GREEN).

Runner: `uv run pytest apps/backend/tests/integration/test_vector_persistence_pgvector.py -v --tb=short`

---

## Requirements

### Requirement: migracion-columna-embedding-vector-1024

MUST existir una migración Alembic nueva con `down_revision = 'b3c4d5e6f7a8'` (la migración B3) que agregue la columna `embedding vector(1024) NULL` a la tabla `chunks` ya existente. La columna MUST ser nullable (los chunks de B3 persistidos antes de B4 quedan con `embedding = NULL` sin invalidar filas existentes). La migración MUST NOT modificar la migración B3 ni re-crear la tabla `chunks`. El `downgrade()` MUST hacer DROP de la columna y del índice en orden inverso.

> **Nota de reconciliación design-vs-proposal (D1):** El proposal §3 y el design B3 §8 coinciden en `vector(1024)`. La tabla `chunks` en el design B3 incluye el comentario `-- embedding  vector(1024)  ← B4`. El roadmap (`docs/planning/implementation-roadmap-v0.1.0.md`) dice "BGE-m3 (768 dims)" — ese valor es INCORRECTO (error de copy-paste; BGE-m3 real es 1024 dims per model card BAAI/bge-m3). La corrección del roadmap es tarea B4.0 y precede a esta migración. Esta spec usa `vector(1024)` como la dimensión autoritativa.

#### Scenario: migración agrega la columna embedding a chunks

- **GIVEN** la migración B3 aplicada (tabla `chunks` existente sin columna `embedding`)
- **WHEN** se aplica `alembic upgrade head` (incluyendo la migración B4)
- **THEN** `SELECT column_name, data_type, udt_name, is_nullable FROM information_schema.columns WHERE table_name = 'chunks' AND column_name = 'embedding'` retorna una fila con `is_nullable = 'YES'` y `udt_name = 'vector'`
- _Verificacion pytest:_ `test_migration_adds_embedding_column_nullable`

#### Scenario: la columna embedding es vector(1024) y rechaza dimension distinta

- **GIVEN** la migración B4 aplicada
- **WHEN** se intenta `INSERT INTO chunks (..., embedding) VALUES (..., '[0.1, 0.2]'::vector)` (vector de dimension 2)
- **THEN** Postgres lanza un error de tipo (`ERROR: expected 1024 dimensions, not 2`) y la fila NO se inserta
- _Verificacion pytest:_ `test_embedding_column_rejects_wrong_dimension`

#### Scenario: downgrade elimina la columna y el indice

- **GIVEN** la migración B4 aplicada (columna + índice HNSW presentes)
- **WHEN** se ejecuta `alembic downgrade -1`
- **THEN** la columna `embedding` ya no existe en `chunks` y el índice `ix_chunks_embedding_hnsw` ya no existe en `pg_indexes`
- _Verificacion pytest:_ `test_migration_downgrade_removes_column_and_index`

---

### Requirement: indice-hnsw-parcial-sobre-embedding

MUST existir un índice `ix_chunks_embedding_hnsw` de tipo `hnsw` sobre la columna `embedding` con opciones `WITH (m=16, ef_construction=64)`, operador `vector_cosine_ops`, y condición `WHERE deleted_at IS NULL` (índice parcial). El índice MUST ser parcial para no indexar chunks soft-deleted, replicando el patrón de `ix_chunks_source_active` de B3 (§8 design B3). El índice SHOULD NOT indexar filas con `deleted_at IS NOT NULL` porque esos chunks ya no participan en búsquedas activas (B5).

> **Nota de reconciliación design-vs-proposal (D2):** el proposal §3 especifica `WHERE deleted_at IS NULL` en el índice HNSW. El design B3 §8 introduce el patrón de índice parcial con `ix_chunks_source_active ON chunks(source_id) WHERE deleted_at IS NULL`. Esta spec aplica ese mismo patrón al índice HNSW de B4. El índice también omite filas con `embedding IS NULL` implícitamente — HNSW no puede indexar NULLs — por lo que el `WHERE deleted_at IS NULL` es la condición correcta y suficiente.

#### Scenario: el indice HNSW existe en pg_indexes tras la migración

- **GIVEN** la migración B4 aplicada
- **WHEN** se consulta `SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'chunks' AND indexname = 'ix_chunks_embedding_hnsw'`
- **THEN** retorna exactamente 1 fila; `indexdef` contiene `USING hnsw` y `WHERE (deleted_at IS NULL)`
- _Verificacion pytest:_ `test_hnsw_index_exists_with_partial_condition`

#### Scenario: el indice HNSW usa vector_cosine_ops y parametros correctos

- **GIVEN** la migración B4 aplicada
- **WHEN** se consulta `pg_indexes.indexdef` para `ix_chunks_embedding_hnsw`
- **THEN** `indexdef` contiene `vector_cosine_ops` (no `vector_l2_ops` ni `vector_ip_ops`) y la definición DDL incluye `m=16` y `ef_construction=64`
- _Verificacion pytest:_ `test_hnsw_index_uses_cosine_ops_and_correct_params`

#### Scenario: el indice HNSW no indexa chunks soft-deleted

- **GIVEN** la migración B4 aplicada
- **AND** un chunk con `embedding = <vector(1024)>` y `deleted_at IS NOT NULL` insertado directamente (owner o bypass RLS en el test)
- **WHEN** se consulta `SELECT count(*) FROM pg_stat_user_indexes WHERE indexrelname = 'ix_chunks_embedding_hnsw'` (o se verifica via `EXPLAIN` que el chunk soft-deleted no es candidato del índice)
- **THEN** el chunk con `deleted_at IS NOT NULL` no aparece en una búsqueda por índice vectorial (la condición parcial del índice lo excluye)
- _Verificacion pytest:_ `test_hnsw_index_excludes_soft_deleted_chunks`

---

### Requirement: persist-chunks-escribe-embedding-en-insert

MUST modificarse `SQLAChunkRepository.persist_chunks` para incluir la columna `embedding` en el INSERT. Cuando `chunk.embedding` es un `Embedding` con `values: tuple[float, ...]`, el INSERT MUST formatear los valores como el literal pgvector `'[v1,v2,...,v1024]'` (string con corchetes y comas, casteado a `::vector` o reconocido por pgvector como literal de tipo). Cuando `chunk.embedding is None`, el INSERT MUST persistir `NULL` en la columna. El método MUST NOT emitir un segundo UPDATE para el embedding (decisión D4: persistencia en el INSERT, no UPDATE). El INSERT MUST correr dentro de la transacción ya abierta por el caller (el worker), bajo el GUC del tenant (RLS activa sobre el write).

> **Nota de implementación (R3):** el casteo `Embedding.values` → literal pgvector es no-trivial en SQLAlchemy con `sa.text`. El formato aceptado por pgvector es el string `'[v1,v2,...]'` pasado como parámetro `text`, que pgvector convierte al tipo `vector`. Alternativamente se puede usar el tipo registrado de `pgvector-python`. Esta spec no prescribe cuál, pero la decisión DEBE validarse con un test de integración real (R3 del proposal).

#### Scenario: persist_chunks con embedding poblado escribe el vector correcto

- **GIVEN** la migración B4 aplicada, una conexión con `mobeats_app` y GUC `app.current_org_id = <uuid-org-A>` seteado
- **AND** un `Chunk` con `embedding = Embedding(values=tuple([0.1] * 1024), model='bge-m3')`
- **WHEN** `SQLAChunkRepository(conn).persist_chunks([chunk])` es invocado
- **THEN** `SELECT embedding IS NOT NULL, vector_dims(embedding) FROM chunks WHERE id = :chunk_id` retorna `(True, 1024)`
- _Verificacion pytest:_ `test_persist_chunks_writes_embedding_vector_1024`

#### Scenario: persist_chunks con embedding None persiste NULL

- **GIVEN** la migración B4 aplicada, GUC seteado a `org-A`
- **AND** un `Chunk` con `embedding = None`
- **WHEN** `SQLAChunkRepository(conn).persist_chunks([chunk])` es invocado
- **THEN** `SELECT embedding IS NULL FROM chunks WHERE id = :chunk_id` retorna `True`
- _Verificacion pytest:_ `test_persist_chunks_with_none_embedding_persists_null`

#### Scenario: persist_chunks en lote mixto (con y sin embedding)

- **GIVEN** la migración B4 aplicada, GUC seteado a `org-A`
- **AND** una lista de 3 chunks: el primero con `embedding = Embedding(values=tuple([0.5] * 1024), model='bge-m3')`, el segundo con `embedding = None`, el tercero con `embedding = Embedding(values=tuple([0.9] * 1024), model='bge-m3')`
- **WHEN** `SQLAChunkRepository(conn).persist_chunks(chunks)` es invocado con los 3 chunks en un solo call
- **THEN** el primer y tercer chunk tienen `vector_dims(embedding) = 1024`; el segundo tiene `embedding IS NULL`; los 3 existen en la tabla
- _Verificacion pytest:_ `test_persist_chunks_batch_mixed_embedding_and_null`

#### Scenario: persist_chunks no emite UPDATE separado para el embedding

- **GIVEN** la migración B4 aplicada, GUC seteado
- **AND** un `Chunk` con embedding poblado
- **WHEN** `SQLAChunkRepository(conn).persist_chunks([chunk])` es invocado
- **THEN** el estado de la fila en DB es correcto sin ningún UPDATE posterior; si se fuerza un ROLLBACK inmediatamente después del INSERT (sin COMMIT), la fila no existe (no hay un UPDATE separado que podría haber quedado fuera de la txn)
- _Verificacion pytest:_ `test_persist_chunks_embedding_in_insert_not_update`

---

### Requirement: rls-cubre-el-write-del-embedding

El INSERT con embedding MUST correr bajo la RLS de la tabla `chunks` ya establecida en B3 (políticas `tenant_isolation_chunks`, `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`). El GUC `app.current_org_id` MUST estar seteado antes del INSERT (el worker lo setea con `set_tenant_guc`, §0.3 del design B3). Con GUC ausente, el INSERT MUST ser rechazado por el `WITH CHECK` de la política (0 rows insertadas o error), garantizando que ningún embedding queda persistido sin tenant (fail-closed, patrón B2/B3). Un chunk de org-A con embedding NO MUST ser visible para org-B.

#### Scenario: INSERT con embedding bajo GUC correcto corre exitosamente (RLS pasa)

- **GIVEN** la migración B4 aplicada, conexión como `mobeats_app`
- **AND** GUC `app.current_org_id = <uuid-org-A>` seteado en la misma transacción
- **AND** un `Chunk` con `org_id = <uuid-org-A>` y `embedding = Embedding(values=tuple([0.1] * 1024), model='bge-m3')`
- **WHEN** `persist_chunks([chunk])` es llamado
- **THEN** la fila se inserta correctamente (`SELECT count(*) FROM chunks WHERE id = :id` retorna `1` dentro del tenant de org-A)
- _Verificacion pytest:_ `test_persist_embedding_with_correct_guc_succeeds`

#### Scenario: sin GUC seteado, persist_chunks con embedding retorna 0 filas insertadas (fail-closed)

- **GIVEN** la migración B4 aplicada, conexión como `mobeats_app`
- **AND** GUC `app.current_org_id` NO seteado (o vacío)
- **AND** un `Chunk` con embedding poblado
- **WHEN** `persist_chunks([chunk])` es invocado (o el INSERT se ejecuta directamente)
- **THEN** el `WITH CHECK` de la política `tenant_isolation_chunks` rechaza el INSERT (0 rows insertadas, o excepción de RLS); NUNCA un embedding se persiste sin tenant
- _Verificacion pytest:_ `test_persist_embedding_without_guc_fails_closed`

#### Scenario: chunk con embedding de org-A no visible para org-B

- **GIVEN** la migración B4 aplicada
- **AND** un chunk con embedding insertado bajo GUC `org-A`
- **WHEN** se abre una nueva sesión con GUC `app.current_org_id = <uuid-org-B>` y se ejecuta `SELECT count(*) FROM chunks WHERE id = :chunk_id`
- **THEN** retorna `0` (RLS oculta el chunk de org-A al tenant de org-B)
- _Verificacion pytest:_ `test_embedding_chunk_invisible_to_other_org`

---

### Requirement: validacion-dimension-del-embedding-en-la-columna

La columna `vector(1024)` de Postgres MUST rechazar cualquier vector con dimensión distinta de 1024. Esto actúa como defensa en profundidad (D1): aunque el `OllamaEmbeddingAdapter` ya valide `dim == 1024` (B4.2), el esquema de la columna MUST ser la última barrera. Un `Embedding` construido con 768 valores (dimesión incorrecta del roadmap) MUST causar un error de Postgres al intentar persistirlo, NUNCA silenciosamente truncar o rellenar el vector.

#### Scenario: embedding con dimension 768 es rechazado por la columna vector(1024)

- **GIVEN** la migración B4 aplicada
- **AND** un `Chunk` con `embedding = Embedding(values=tuple([0.1] * 768), model='bge-m3')` (768 dimensiones, la dimensión errónea del roadmap)
- **WHEN** se intenta `persist_chunks([chunk])` o un INSERT directo con ese vector
- **THEN** Postgres lanza un error de dimensión; la fila NO se inserta; la excepción llega al caller
- _Verificacion pytest:_ `test_persist_embedding_768_dims_rejected_by_postgres`

#### Scenario: embedding con dimension 1025 es rechazado por la columna vector(1024)

- **GIVEN** la migración B4 aplicada
- **AND** un vector de 1025 floats
- **WHEN** se intenta insertar ese vector en la columna `embedding`
- **THEN** Postgres lanza error de dimensión; la fila NO se inserta
- _Verificacion pytest:_ `test_persist_embedding_1025_dims_rejected_by_postgres`
