# Spec: semantic-retrieval

> **Capability:** `semantic-retrieval`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/semantic-retrieval/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `semantic-retrieval` |
| Change | `bloque-5-rag-engine` |
| Tarea roadmap | B5.3-sem |
| Trazabilidad proposal | §What Changes §2 "RetrievalPort + PgVectorRetrievalAdapter (B5.3 — semántico)"; §Decisiones cerradas D-retrieval; §Riesgos R2 (RLS sin set_tenant_guc → 0 filas o fuga) |
| Decisiones resueltas | D-retrieval (RetrievalPort nuevo, ISP — ChunkRepositoryPort queda puro de escritura, SearchPort no hace cosine); AD-005 (score = 1 - cosine_distance ∈ [0,1], campo confidence derivado en runtime); D-citas (source_url + chunk_index del chunk recuperado, sin JOIN) |
| ADR relacionados | ADR-027 (RetrievalPort/pgvector cosine); ADR-028 (RRF/AD-004 — esta spec solo provee la lista semántica input de RRF) |
| Archivos afectados | `apps/backend/src/mobeats_kb/ports/retrieval_port.py` (nuevo); `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/retrieval_adapter.py` (nuevo); `apps/backend/tests/unit/ports/test_retrieval_port.py` (nuevo); `apps/backend/tests/integration/persistence/test_pgvector_retrieval_adapter.py` (nuevo) |
| Depende de | B2 (RLS `tenant_isolation_chunks` por `org_id` via GUC `app.current_org_id`; `set_tenant_guc` utilitario); B4 (`chunks.embedding vector(1024)` + índice HNSW cosine parcial `WHERE deleted_at IS NULL AND embedding IS NOT NULL`; `ChunkRepositoryPort` ABC existente) |
| Habilita | B5.3+B5.4 (`hybrid-search-fusion` — nodo retriever usa `RetrievalPort.semantic_search` en paralelo con `SearchPort.lexical_search`); B5.8 (`query-answering` — composition root inyecta `PgVectorRetrievalAdapter` en `QueryKnowledgeUseCase`) |
| Modo testing | **Strict TDD — pytest** — unit sin DB (issubclass, frozen dataclass, contrato del puerto); integration con **testcontainers** (Postgres + pgvector real, GUC seteado, aislamiento RLS org A/B) — `uv run pytest apps/backend/tests/unit/ports/test_retrieval_port.py apps/backend/tests/integration/persistence/test_pgvector_retrieval_adapter.py -v --tb=short` |

---

## Nota de testing (Strict TDD)

Esta capability introduce un puerto puro de dominio (`RetrievalPort` + `RetrievedChunk`) y
su adaptador de infraestructura (`PgVectorRetrievalAdapter`). Los tests DEBEN:

- **Unit** (sin DB): verificar el contrato del puerto (issubclass, frozen dataclass,
  firma de `semantic_search`), sin instanciar Postgres ni ninguna conexion real.
- **Integration** (testcontainers Postgres + pgvector): levantar un contenedor con la
  extension `pgvector` habilitada, crear la tabla `chunks` con columna `embedding vector(1024)`
  e indice HNSW cosine, insertar fixtures de dos orgs (org-A y org-B) y dos projects,
  setear el GUC `app.current_org_id` via `set_tenant_guc` antes de cada query, y verificar
  cosine ordering, aislamiento RLS, filtro `project_id`, exclusion de `embedding IS NULL`
  y exclusion de `deleted_at IS NOT NULL`.
- Los tests de integration MUST existir y fallar (RED) antes de que
  `PgVectorRetrievalAdapter` exista; la implementacion los hace pasar (GREEN).
- MUST NOT importar `asyncpg`, `psycopg` ni ningun driver Postgres fuera de
  `infrastructure/persistence/postgres/` — `import-linter` lo verifica.
- El caller (router o fixture de test) es SIEMPRE responsable de llamar
  `set_tenant_guc` antes de invocar `semantic_search`; el adaptador MUST NOT llamarlo
  internamente.

El test de RED canonico es
`test_semantic_search_returns_chunks_ordered_by_cosine_similarity_desc`: falla porque
`retrieval_adapter.py` no existe todavia.

Runner: `uv run pytest apps/backend/tests/integration/persistence/test_pgvector_retrieval_adapter.py -v --tb=short`

---

## Requirements

### Requirement: retrieval-port-abc-y-retrieved-chunk-frozen

`RetrievalPort` MUST ser un ABC con un metodo abstracto
`semantic_search(query_vector: Sequence[float], project_id: str, top_k: int = 10) -> list[RetrievedChunk]`.
`RetrievedChunk` MUST ser un `dataclass(frozen=True)` con los campos
`chunk_id: str`, `text: str`, `source_url: str`, `chunk_index: int`, `score: float`
(cosine similarity ∈ [0,1]).

Ambos MUST vivir en `mobeats_kb/ports/retrieval_port.py`. MUST NOT importar ningun
modulo de `infrastructure` ni de `application` (capas `api > rag > application > ports > domain`
— `ports` no puede importar capas superiores). El campo `score` representa
`1 - cosine_distance` segun la formula del adaptador; su rango esperado es [0,1].

`ChunkRepositoryPort` MUST NOT ser modificado: queda puro de escritura (ISP — Decision
D-retrieval). `SearchPort` MUST NOT ganar un metodo cosine (ISP — Decision D-retrieval).

#### Scenario: RetrievalPort es un ABC con semantic_search abstracto

- **GIVEN** la clase `RetrievalPort` importada desde `mobeats_kb.ports.retrieval_port`
- **WHEN** se inspecciona con `inspect.isabstract(RetrievalPort)`
- **THEN** retorna `True`
- **AND** `"semantic_search"` esta en `RetrievalPort.__abstractmethods__`
- _Verificacion pytest:_ `test_retrieval_port_is_abstract_with_semantic_search`

#### Scenario: RetrievedChunk es un frozen dataclass con los campos correctos

- **GIVEN** la clase `RetrievedChunk` importada desde `mobeats_kb.ports.retrieval_port`
- **WHEN** se intenta asignar `chunk.chunk_id = "otro"` sobre una instancia
- **THEN** lanza `FrozenInstanceError` (dataclass frozen)
- **AND** los campos `chunk_id`, `text`, `source_url`, `chunk_index`, `score` existen
  con los tipos `str`, `str`, `str`, `int`, `float` respectivamente
- _Verificacion pytest:_ `test_retrieved_chunk_is_frozen_dataclass_with_correct_fields`

#### Scenario: ports/retrieval_port.py no importa infrastructure

- **GIVEN** el codebase con `import-linter` configurado
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ningun modulo en `ports/` importa `infrastructure`)
- _Verificacion pytest:_ `test_lint_imports_ports_do_not_import_infrastructure`
  (o como parte del gate CI — no requiere pytest separado si lint-imports corre en el suite)

---

### Requirement: pgvector-retrieval-adapter-implementa-retrieval-port

`PgVectorRetrievalAdapter` MUST implementar `RetrievalPort` y vivir en
`mobeats_kb/infrastructure/persistence/postgres/retrieval_adapter.py`. El constructor
MUST aceptar un unico parametro `conn: AsyncConnection` (la conexion ya abierta y con GUC
seteado por el caller). El adaptador MUST NOT abrir ni cerrar la conexion internamente
— esa responsabilidad pertenece al router (composition root).

`semantic_search` MUST ejecutar exactamente el siguiente SQL (o equivalente funcional):

```sql
SELECT id, text, source_url, chunk_index,
       1 - (embedding <=> CAST(:qvec AS vector)) AS score
FROM chunks
WHERE deleted_at IS NULL
  AND project_id = :pid
  AND embedding IS NOT NULL
ORDER BY embedding <=> CAST(:qvec AS vector)
LIMIT :k
```

El parametro `:qvec` MUST formatearse como literal pgvector `'[v1,v2,...,vN]'` antes de
pasarlo al driver (mismo patron que `persist_chunks` de B4). El resultado MUST construirse
como `list[RetrievedChunk]` con `score = 1 - distance`, ordenado de mayor a menor score
(cosine similarity desc — ORDER BY distance ASC equivale a similarity DESC).

#### Scenario: PgVectorRetrievalAdapter satisface el contrato del puerto

- **GIVEN** una instancia de `PgVectorRetrievalAdapter` con una conexion mock/stub
- **WHEN** se evalua `issubclass(PgVectorRetrievalAdapter, RetrievalPort)`
- **THEN** retorna `True` sin lanzar excepcion
- _Verificacion pytest:_ `test_pgvector_adapter_is_subclass_of_retrieval_port`

---

### Requirement: semantic-search-retorna-chunks-ordenados-por-cosine-similarity-desc

`semantic_search` MUST retornar los chunks cuyo `embedding IS NOT NULL` y
`deleted_at IS NULL` y `project_id = :pid`, ordenados por cosine similarity descendente
(el chunk mas cercano al query vector primero). El campo `score` de cada `RetrievedChunk`
MUST ser `1 - cosine_distance` y estar en el rango [0,1]. El metodo MUST respetar el
parametro `top_k` y retornar como maximo `top_k` resultados.

#### Scenario: semantic_search retorna chunks ordenados por cosine similarity desc

- **GIVEN** un testcontainer Postgres con pgvector habilitado
- **AND** la tabla `chunks` con columna `embedding vector(1024)` e indice HNSW cosine
- **AND** tres chunks del mismo `project_id` y `org_id`, con embeddings conocidos:
  `chunk_A` con embedding muy cercano al query vector,
  `chunk_B` con embedding moderadamente cercano,
  `chunk_C` con embedding lejano
- **AND** GUC `app.current_org_id` seteado al `org_id` de los chunks via `set_tenant_guc`
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=3)`
- **THEN** retorna lista de 3 `RetrievedChunk`
- **AND** el orden es `[chunk_A, chunk_B, chunk_C]` (similarity desc)
- **AND** `result[0].score >= result[1].score >= result[2].score`
- **AND** cada `score` esta en el rango [0.0, 1.0]
- _Verificacion pytest:_ `test_semantic_search_returns_chunks_ordered_by_cosine_similarity_desc`

#### Scenario: semantic_search respeta el parametro top_k

- **GIVEN** el mismo testcontainer con 5 chunks del mismo project/org con embeddings validos
- **AND** GUC seteado correctamente
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=2)`
- **THEN** retorna exactamente 2 `RetrievedChunk`
- **AND** los 2 retornados son los de mayor score (los mas cercanos al query vector)
- _Verificacion pytest:_ `test_semantic_search_respects_top_k_parameter`

#### Scenario: semantic_search con top_k mayor que el total de chunks retorna todos

- **GIVEN** el testcontainer con exactamente 3 chunks validos en el project
- **AND** GUC seteado correctamente
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=10)`
- **THEN** retorna exactamente 3 `RetrievedChunk` (todos los disponibles, no mas)
- _Verificacion pytest:_ `test_semantic_search_returns_all_when_top_k_exceeds_count`

---

### Requirement: rls-aisla-org-a-de-org-b

La policy RLS `tenant_isolation_chunks` filtra filas por `org_id` usando el GUC
`app.current_org_id`. `semantic_search` MUST retornar SOLO los chunks cuyo `org_id`
coincide con el GUC activo. Los chunks de una org distinta MUST NOT aparecer en el
resultado, aunque tengan el mismo `project_id` o embeddings cercanos al query vector.

El caller (router o test) MUST llamar `set_tenant_guc(conn, org_id)` antes de invocar
`semantic_search`. El adaptador MUST NOT llamar `set_tenant_guc` internamente.

#### Scenario: RLS aisla org-A de org-B via GUC

- **GIVEN** el testcontainer con chunks de org-A y chunks de org-B, todos con
  embeddings validos y `project_id` identico
- **AND** GUC `app.current_org_id` seteado al `org_id` de org-A via `set_tenant_guc`
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=10)`
- **THEN** retorna SOLO chunks cuyo `org_id == org-A`
- **AND** ningun chunk de org-B aparece en el resultado
- _Verificacion pytest:_ `test_rls_isolates_org_a_from_org_b`

#### Scenario: sin GUC seteado semantic_search retorna 0 filas (fail-closed)

- **GIVEN** el testcontainer con chunks de org-A
- **AND** GUC `app.current_org_id` NO seteado (o seteado a un valor que no coincide
  con ningun org activo — segun el comportamiento de la policy RLS del tenant)
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=10)`
- **THEN** retorna lista vacia `[]` (la policy RLS filtra todo — fail-closed)
- **AND** NO lanza excepcion (el resultado vacio es valido — el grafo luego computa
  `confidence = 0.0` y el generator declara falta de contexto)
- _Verificacion pytest:_ `test_semantic_search_returns_empty_without_guc`

---

### Requirement: filtra-project-id-explicito

Ademas de RLS por `org_id`, `semantic_search` MUST filtrar por `project_id` en el SQL
(`WHERE project_id = :pid`). Una org puede tener multiples projects; solo los chunks del
project solicitado MUST aparecer en el resultado.

#### Scenario: filtro project_id excluye chunks de otro project de la misma org

- **GIVEN** el testcontainer con dos projects (`project-X` y `project-Y`) bajo la misma
  org, cada uno con chunks de embeddings validos
- **AND** GUC seteado al `org_id` de esa org
- **WHEN** `await adapter.semantic_search(query_vector, project_id="project-X", top_k=10)`
- **THEN** retorna SOLO chunks cuyo `project_id == "project-X"`
- **AND** ningun chunk de `project-Y` aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_filters_by_project_id`

#### Scenario: project sin chunks retorna lista vacia

- **GIVEN** el testcontainer con un `project_id` que no tiene ningun chunk registrado
- **AND** GUC seteado correctamente
- **WHEN** `await adapter.semantic_search(query_vector, project_id="project-empty", top_k=10)`
- **THEN** retorna `[]` sin lanzar excepcion
- _Verificacion pytest:_ `test_semantic_search_returns_empty_for_project_without_chunks`

---

### Requirement: excluye-chunks-pre-b4-sin-embedding

Los chunks ingresados antes de B4 pueden tener `embedding IS NULL` (no vectorizados).
`semantic_search` MUST excluirlos via `WHERE embedding IS NOT NULL`. El indice HNSW
parcial de B4 ya es `WHERE deleted_at IS NULL AND embedding IS NOT NULL`, por lo que
este filtro es consistente con el indice.

Chunks con `embedding IS NULL` MUST NOT aparecer en ninguna circunstancia en el resultado
de `semantic_search`, incluso si hay otros campos (`text`, `source_url`) validos.

#### Scenario: chunks con embedding NULL no aparecen en el resultado

- **GIVEN** el testcontainer con tres chunks del mismo project/org:
  `chunk_with_embedding` (embedding valido), `chunk_null_1` y `chunk_null_2`
  (ambos con `embedding IS NULL`)
- **AND** GUC seteado correctamente
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=10)`
- **THEN** retorna exactamente 1 `RetrievedChunk` (solo `chunk_with_embedding`)
- **AND** ningun chunk con `embedding IS NULL` aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_excludes_null_embedding_chunks`

---

### Requirement: excluye-chunks-soft-deleted

Los chunks con `deleted_at IS NOT NULL` estan soft-deleted y MUST NOT aparecer en el
resultado de `semantic_search`. El filtro `WHERE deleted_at IS NULL` MUST aplicarse
siempre, independientemente de si el chunk tiene embedding valido o no.

#### Scenario: chunks con deleted_at no nulo son excluidos del resultado

- **GIVEN** el testcontainer con dos chunks del mismo project/org:
  `chunk_active` (embedding valido, `deleted_at IS NULL`) y
  `chunk_deleted` (embedding valido, `deleted_at = NOW()`)
- **AND** GUC seteado correctamente
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=10)`
- **THEN** retorna exactamente 1 `RetrievedChunk` (solo `chunk_active`)
- **AND** `chunk_deleted` no aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_excludes_soft_deleted_chunks`

#### Scenario: query con todos los chunks deleted retorna lista vacia

- **GIVEN** el testcontainer con chunks del project todos con `deleted_at IS NOT NULL`
- **AND** GUC seteado correctamente
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=10)`
- **THEN** retorna `[]` sin lanzar excepcion
- _Verificacion pytest:_ `test_semantic_search_returns_empty_when_all_chunks_deleted`

---

### Requirement: cast-de-query-vector-a-tipo-vector-pgvector

El query vector (`query_vector: Sequence[float]`) MUST formatearse como literal pgvector
`'[v1,v2,...,vN]'` y pasarse al SQL con `CAST(:qvec AS vector)`. MUST NOT intentar
pasar el vector como lista Python directa sin castear — el operador `<=>` de pgvector
requiere el tipo `vector` de Postgres.

El formato del literal MUST ser compatible con la convencion ya establecida en
`persist_chunks` de B4 (mismo patron de serializacion).

#### Scenario: el query vector se castea correctamente a tipo vector pgvector

- **GIVEN** el testcontainer con al menos un chunk de embedding valido
- **AND** GUC seteado correctamente
- **AND** un `query_vector` de 1024 floats
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=1)`
- **THEN** la query se ejecuta sin error de tipo Postgres (no `ERROR: invalid input syntax for type vector`)
- **AND** retorna al menos 1 `RetrievedChunk` con `score` en [0,1]
- _Verificacion pytest:_ `test_semantic_search_casts_query_vector_correctly`

#### Scenario: RetrievedChunk incluye source_url y chunk_index del chunk recuperado

- **GIVEN** el testcontainer con un chunk insertado con `source_url="https://example.com/doc.pdf"`
  y `chunk_index=3`
- **AND** GUC seteado correctamente
- **WHEN** `await adapter.semantic_search(query_vector, project_id, top_k=1)`
- **THEN** el `RetrievedChunk` retornado tiene `source_url == "https://example.com/doc.pdf"`
  y `chunk_index == 3`
- **AND** ninguna query adicional a tabla `sources` se realiza (D-citas: sin JOIN)
- _Verificacion pytest:_ `test_retrieved_chunk_includes_source_url_and_chunk_index`

---

> **Nota de reconciliacion design-vs-proposal:**
>
> 1. **Nombre del archivo del adaptador**: el proposal dice
>    `infrastructure/persistence/postgres/retrieval_adapter.py`; el design §3 confirma
>    exactamente `infrastructure/persistence/postgres/retrieval_adapter.py`. Sin conflicto.
>
> 2. **Firma de semantic_search**: el design §3 especifica
>    `semantic_search(query_vector: Sequence[float], project_id: str, top_k: int = 10) -> list[RetrievedChunk]`.
>    El proposal coincide. Sin conflicto.
>
> 3. **score = 1 - distance**: el design §3 es explícito (`score = 1 - distance` ∈ [0,1]).
>    El proposal menciona "cosine bajo RLS" sin detallar la formula. Gana el design:
>    `score = 1 - (embedding <=> CAST(:qvec AS vector))`.
>
> 4. **Responsabilidad de set_tenant_guc**: el design §0 y §3 establece que el caller
>    (router) setea el GUC ANTES de invocar el grafo/adaptador. Esta spec formaliza ese
>    contrato en el Requirement rls-aisla-org-a-de-org-b — el adaptador MUST NOT llamarlo
>    internamente. No hay conflicto; es una decision del design.
>
> 5. **ChunkRepositoryPort sin tocar**: tanto design (D-retrieval) como proposal (D-retrieval)
>    coinciden en que `ChunkRepositoryPort` queda puro de escritura. Sin conflicto.
>
> 6. **Tests de integration con testcontainers**: el design §9 especifica explícitamente
>    "testcontainers Postgres+pgvector" para el adaptador. Esta spec alinea el modo de
>    testing con esa decision.
