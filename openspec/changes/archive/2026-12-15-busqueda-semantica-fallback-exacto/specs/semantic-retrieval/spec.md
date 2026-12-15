# Delta: semantic-retrieval

> **Capability:** `semantic-retrieval`
> **Change:** `busqueda-semantica-fallback-exacto` (carril Chico: sin migración, sin capability nueva, sin auth/RLS)
> **Origen:** ticket Tekiio #55910 — las respuestas dependían de cómo se formulaba la pregunta.
> **Causa medida:** el índice HNSW (`ix_chunks_embedding_hnsw`, pgvector 0.8.1, `ef_search` = 40,
> `iterative_scan` apagado) devuelve ~40 candidatos y el filtro `collection_id = ANY(...)` se aplica
> DESPUÉS. Los embeddings se agrupan por colección (35-40 de los 40 vecinos más cercanos de un vector
> son de su propia colección), así que con un scope de 2-3 colecciones la rama semántica devolvía 0
> filas (13 de 16 consultas de producción con scope de 2-3 colecciones tuvieron
> `rag.semantic_hits_count = 0`) y el RAG respondía solo con BM25.
> **Alternativas rechazadas:** `hnsw.iterative_scan` (más lento que el escaneo exacto en scopes medios
> y aun así incompleto), subir `ef_search`, índice sobre `chunks.collection_id` (exige migración).

## MODIFIED Requirements

### Requirement: pgvector-retrieval-adapter-implementa-retrieval-port

`PgVectorRetrievalAdapter` MUST implementar `RetrievalPort` y vivir en
`mobeats_kb/infrastructure/persistence/postgres/retrieval_adapter.py`. El constructor
MUST aceptar un unico parametro `conn: AsyncConnection` (la conexion ya abierta y con GUC
seteado por el caller). El adaptador MUST NOT abrir ni cerrar la conexion internamente
— esa responsabilidad pertenece al router (composition root).

`semantic_search` MUST ejecutar el siguiente SQL (o equivalente funcional):

```sql
SELECT id, text, source_url, chunk_index, source_id,
       1 - (embedding <=> CAST(:qvec AS vector)) AS score
FROM chunks
WHERE deleted_at IS NULL
  AND collection_id = ANY(:cids)
  AND embedding IS NOT NULL
ORDER BY embedding <=> CAST(:qvec AS vector)
LIMIT :k
```

La cláusula de scope es **UNA**, y MUST ser una cláusula de **conjunto**. MUST NOT existir una
cláusula de sensibilidad: `chunks` MUST NOT ganar una columna de sensibilidad (D1), porque la
sensibilidad de un chunk **es** la de su colección y denormalizarla crearía una segunda fuente de
verdad que habría que rebackfillear cada vez que un documento cambia de carpeta.

Un conjunto vacío MUST producir 0 filas sin error (degradación fail-closed) y MUST NOT
interpretarse como "sin filtro". La implementación MUST NOT ramificar sobre el conjunto vacío para
lograrlo: `= ANY` sobre un array vacío ya es falso para toda fila. Una rama `if not collection_ids`
que saltee la cláusula es exactamente cómo un filtro fail-closed se convierte en fail-open, y la
forma de no equivocarse es que no exista la rama.

Lo que esta regla prohíbe es una rama que **omita o reemplace la cláusula de scope**. Toda consulta
que el adaptador ejecute MUST llevar la cláusula `= ANY` completa. La condición sobre el scope
vacío que decide si corre la consulta exacta de
`semantic-search-retorna-el-top-k-real-dentro-del-scope` está permitida: no altera ninguna
cláusula, solo evita una segunda consulta que tampoco podría devolver filas.
(Previously: la regla decía solo "MUST NOT ramificar sobre el conjunto vacío", sin distinguir una
rama que saltea la cláusula de una que decide si se ejecuta una consulta adicional con la misma
cláusula.)

El scope MUST viajar como **un solo parámetro ligado** (un array), no como una lista interpolada en
el texto del SQL: interpolar abre una superficie de inyección y produce un plan de consulta
distinto por cada tamaño de scope.

El parametro `:qvec` MUST formatearse como literal pgvector `'[v1,v2,...,vN]'` antes de
pasarlo al driver (mismo patron que `persist_chunks` de B4). El resultado MUST construirse
como `list[RetrievedChunk]` con `score = 1 - distance`, ordenado de mayor a menor score
(cosine similarity desc — ORDER BY distance ASC equivale a similarity DESC).
(Previously: el SQL exigido era `AND project_id = :pid`, con un solo identificador de colección.
La primera redacción de este delta exigía **dos** cláusulas, `collection_id = ANY(:cids)` **y**
`sensitivity = ANY(:sens)`; la segunda no puede existir — ver D1.)

#### Scenario: PgVectorRetrievalAdapter satisface el contrato del puerto

- **GIVEN** una instancia de `PgVectorRetrievalAdapter` con una conexion mock/stub
- **WHEN** se evalua `issubclass(PgVectorRetrievalAdapter, RetrievalPort)`
- **THEN** retorna `True` sin lanzar excepcion
- _Verificacion pytest:_ `test_pgvector_adapter_is_subclass_of_retrieval_port` — test EXISTENTE, sin cambios

#### Scenario: el SQL filtra por el conjunto de colecciones y no nombra `project_id`

- **GIVEN** el SQL que el adaptador ejecuta
- **WHEN** se inspecciona su texto
- **THEN** contiene una cláusula de **conjunto** sobre `collection_id`
- **AND** no contiene `project_id`
- **AND** no contiene ninguna cláusula sobre una columna de sensibilidad de `chunks`
- _Verificacion pytest:_ `test_semantic_search_filters_by_collection_set` (integración) cubre la
  propiedad **observable**; la ausencia de `project_id` en el esquema la cubre
  `test_chunks_and_sources_name_the_collection_axis_collection_id`.
  (El escenario anterior pedía
  `test_semantic_search_sql_filters_collection_set_and_sensitivity_set`, que aseveraba **dos**
  cláusulas: **ese test no se crea**, porque la segunda cláusula no existe y un test que la exija
  no puede pasar. Se retira nombrado, no en silencio.)

## ADDED Requirements

### Requirement: semantic-search-retorna-el-top-k-real-dentro-del-scope

`semantic_search` MUST retornar los `top_k` chunks más cercanos **dentro del scope resuelto**, aun
cuando el índice vectorial, al aplicar el filtro de colección después de recorrer sus candidatos,
descarte todos o parte de ellos.

Para lograrlo, el adaptador MUST ejecutar primero la consulta con índice (el SQL de
`pgvector-retrieval-adapter-implementa-retrieval-port`, sin cambios). Si esa consulta devuelve
**menos de `top_k` filas** Y el scope **no está vacío**, el adaptador MUST re-ejecutar una consulta
**exacta**: mismo `SELECT`, mismo `WHERE` y mismo `LIMIT`, con un `ORDER BY` que el índice HNSW no
puede servir, de modo que el planner recorra las filas del scope y ordene. El resultado exacto
reemplaza al parcial; el orden sigue siendo similitud descendente y `score` sigue siendo
`1 - cosine_distance`.

El adaptador MUST NOT modificar parámetros de sesión ni de transacción (`SET LOCAL enable_indexscan`,
`hnsw.*`) para forzar el plan: no es dueño de la conexión ni de la transacción, y un `SET LOCAL`
sobreviviría en el resto de la transacción del caller.

Un scope vacío MUST seguir devolviendo `[]` y MUST NOT disparar la consulta exacta. Esa condición
está permitida explícitamente por la versión modificada de
`pgvector-retrieval-adapter-implementa-retrieval-port` (arriba).

Límite conocido: el índice entrega a lo sumo ~`ef_search` (40) candidatos, así que con `top_k`
mayor a 40 la consulta exacta corre siempre. El valor por defecto de `top_k` en todos los caminos
es 10.

Un resultado de HNSW con `top_k` filas MUST devolverse tal cual, sin consulta adicional.

#### Scenario: un scope angosto lejos del cúmulo del query devuelve su top-k real

- **GIVEN** una colección A con miles de chunks agrupados alrededor de un mismo vector y una colección B con 5 chunks lejanos
- **AND** `ANALYZE` ejecutado y el plan de la primera consulta usa `ix_chunks_embedding_hnsw`
- **WHEN** se invoca `semantic_search` con un query vector cercano a A, scope `[B]` y `top_k=5`
- **THEN** retorna los 5 chunks de B, ordenados por similitud descendente
- **AND** la consulta con índice sola devolvería 0 filas en esa escena
- _Verificacion pytest:_ `test_narrow_scope_far_from_query_still_returns_its_top_k` (`tests/integration/test_pgvector_semantic_exact_fallback.py`)

#### Scenario: la consulta exacta no puede ser servida por el índice HNSW

- **GIVEN** la misma escena
- **WHEN** se ejecuta `EXPLAIN` de la primera consulta y de la consulta exacta con el mismo scope
- **THEN** el plan de la primera referencia `ix_chunks_embedding_hnsw`
- **AND** el plan de la exacta NO lo referencia
- _Verificacion pytest:_ `test_hnsw_query_uses_the_index_and_exact_query_does_not` (misma ruta).
  La primera aserción es normativa: sin ella, una tabla donde el planner elige seq scan haría pasar
  el código viejo y el test no probaría nada.

#### Scenario: un resultado completo de HNSW no dispara consulta adicional

- **GIVEN** una consulta con índice que devuelve `top_k` filas
- **WHEN** se invoca `semantic_search`
- **THEN** se ejecuta una sola consulta y el resultado se devuelve tal cual
- _Verificacion pytest:_ `test_full_hnsw_result_does_not_rerun` (`tests/unit/adapters/test_pgvector_exact_fallback.py`) y, contra una base real, `test_full_hnsw_result_is_returned_as_is`

#### Scenario: un resultado parcial dispara exactamente una consulta exacta

- **GIVEN** una consulta con índice que devuelve menos de `top_k` filas y un scope no vacío
- **WHEN** se invoca `semantic_search`
- **THEN** se ejecuta exactamente una segunda consulta, distinta de la primera
- **AND** el resultado es el de la segunda
- _Verificacion pytest:_ `test_partial_hnsw_result_reruns_exact_query_and_returns_its_rows`

#### Scenario: un scope vacío no dispara la consulta exacta

- **GIVEN** un scope vacío
- **WHEN** se invoca `semantic_search`
- **THEN** retorna `[]` con una sola consulta ejecutada
- _Verificacion pytest:_ `test_empty_scope_returns_empty_without_exact_fallback`; la propiedad de fondo
  (el vacío NO es "sin filtro") sigue cubierta por `test_semantic_search_returns_empty_for_empty_scope`
