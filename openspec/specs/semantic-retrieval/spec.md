# Spec: semantic-retrieval

> **Capability:** `semantic-retrieval`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/semantic-retrieval/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Renombro 1**: `filtra-project-id-explicito` -> `filtra-conjunto-de-colecciones-explicito`. **Modifico 5**: `retrieval-port-abc-y-retrieved-chunk-frozen`, `pgvector-retrieval-adapter-implementa-retrieval-port`, `semantic-search-retorna-chunks-ordenados-por-cosine-similarity-desc`, `rls-aisla-org-a-de-org-b`, `filtra-conjunto-de-colecciones-explicito`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/semantic-retrieval/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).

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

`RetrievalPort` MUST ser un ABC con un metodo abstracto `semantic_search` que reciba el vector de
la query, el **scope de recuperación** y `top_k`, y retorne `list[RetrievedChunk]`. El scope MUST
expresar un **conjunto de colecciones** y MUST NOT ser un identificador escalar de colección.

El scope MUST NOT llevar un segundo eje de sensibilidad: la sensibilidad es una propiedad de la
colección, así que ya está codificada en **cuáles** colecciones integran el conjunto (D1/D2).

El parámetro de scope MUST estar anotado como una **secuencia de identificadores**, y MUST NOT
aceptar un `str`. La razón no es de estilo: un `str` es iterable, así que un scope escalar que se
colara viajaría al SQL como la lista de sus **caracteres**, no matchearía ninguna fila, y el
retrieval devolvería 0 chunks para todo el mundo **sin lanzar ninguna excepción**. Es fail-closed y
mudo, que es el modo de falla más caro de encontrar.
`RetrievedChunk` MUST ser un `dataclass(frozen=True)` con los campos
`chunk_id: str`, `text: str`, `source_url: str`, `chunk_index: int`, `score: float`
(cosine similarity ∈ [0,1]). `RetrievedChunk` MUST NOT exponer la sensibilidad del chunk, porque
la resolución 6 de §6.5.6 del requerimiento decide que la clasificación **no** se le muestra al
usuario.

Ambos MUST vivir en `mobeats_kb/ports/retrieval_port.py`. MUST NOT importar ningun
modulo de `infrastructure` ni de `application` (capas `api > rag > application > ports > domain`
— `ports` no puede importar capas superiores). El campo `score` representa
`1 - cosine_distance` segun la formula del adaptador; su rango esperado es [0,1].

`ChunkRepositoryPort` MUST NOT ser modificado: queda puro de escritura (ISP — Decision
D-retrieval). `SearchPort` MUST NOT ganar un metodo cosine (ISP — Decision D-retrieval).
(Previously: la firma era `semantic_search(query_vector, project_id: str, top_k=10)`, con un
`project_id` escalar.)

#### Scenario: RetrievalPort es un ABC con semantic_search abstracto

- **GIVEN** la clase `RetrievalPort` importada desde `mobeats_kb.ports.retrieval_port`
- **WHEN** se inspecciona con `inspect.isabstract(RetrievalPort)`
- **THEN** retorna `True`
- **AND** `"semantic_search"` esta en `RetrievalPort.__abstractmethods__`
- _Verificacion pytest:_ `test_retrieval_port_is_abstract_with_semantic_search` — test EXISTENTE, sin cambios

#### Scenario: la firma del puerto ya no acepta una colección escalar

- **GIVEN** la firma de `RetrievalPort.semantic_search` obtenida con `inspect.signature`
- **WHEN** se enumeran sus parámetros y se resuelven sus anotaciones
- **THEN** no existe un parámetro llamado `project_id`
- **AND** el parámetro de scope (`collection_ids`) está anotado como una **secuencia**
- **AND** su anotación **NO** es `str`
- _Verificacion pytest:_ `test_retrieval_port_scope_is_not_a_scalar_collection_id` (`tests/unit/test_retrieval_port.py:75`) — test EXISTENTE.
  Las dos últimas aserciones no son redundantes: renombrar el parámetro y seguir pasando un `str`
  satisface la primera y deja el defecto mudo descrito arriba.

#### Scenario: RetrievedChunk es un frozen dataclass con los campos correctos

- **GIVEN** la clase `RetrievedChunk` importada desde `mobeats_kb.ports.retrieval_port`
- **WHEN** se intenta asignar `chunk.chunk_id = "otro"` sobre una instancia
- **THEN** lanza `FrozenInstanceError` (dataclass frozen)
- **AND** los campos `chunk_id`, `text`, `source_url`, `chunk_index`, `score` existen
  con los tipos `str`, `str`, `str`, `int`, `float` respectivamente
- **AND** NO existe ningún campo que exponga la sensibilidad del chunk
- _Verificacion pytest:_ `test_retrieved_chunk_is_frozen_dataclass_with_correct_fields` — test EXISTENTE, **a modificar** (agregar la aserción negativa de sensibilidad)

#### Scenario: ports/retrieval_port.py no importa infrastructure

- **GIVEN** el codebase con `import-linter` configurado
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ningun modulo en `ports/` importa `infrastructure`)
- _Verificacion pytest:_ el gate `uv run lint-imports` (contrato *Hexagonal layers are respected*),
  que es la ACEPTACION que el propio escenario declara.
  (Corregido en PR3 unidad 3.6: citaba `test_lint_imports_ports_do_not_import_infrastructure`, un
  nombre que **no existe**. Y no deberia: un test de pytest no puede aseverar la ausencia de un
  import mejor que el analizador que corre sobre todo el arbol. Es la clase de falso positivo del
  grep en la que el requirement esta verificado por OTRO instrumento — se nombra el instrumento en
  vez de inventar el test.)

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

### Requirement: semantic-search-retorna-chunks-ordenados-por-cosine-similarity-desc

`semantic_search` MUST retornar los chunks cuyo `embedding IS NOT NULL` y
`deleted_at IS NULL` y que pertenezcan a alguna de las colecciones del scope, ordenados por
cosine similarity descendente
(el chunk mas cercano al query vector primero). El campo `score` de cada `RetrievedChunk`
MUST ser `1 - cosine_distance` y estar en el rango [0,1]. El metodo MUST respetar el
parametro `top_k` y retornar como maximo `top_k` resultados.
(Previously: la condición de pertenencia era `project_id = :pid`. La primera redacción de este
delta agregaba *"y cuya sensibilidad esté en el conjunto permitido"*; esa conjunción es redundante
con la pertenencia a la colección, no adicional a ella.)

#### Scenario: semantic_search retorna chunks ordenados por cosine similarity desc

- **GIVEN** un testcontainer Postgres con pgvector habilitado
- **AND** la tabla `chunks` con columna `embedding vector(1024)` e indice HNSW cosine
- **AND** tres chunks de la misma colección y el mismo `org_id`, con embeddings conocidos:
  `chunk_A` muy cercano al query vector, `chunk_B` moderadamente cercano, `chunk_C` lejano
- **AND** GUC `app.current_org_id` seteado al `org_id` de los chunks via `set_tenant_guc`
- **WHEN** se invoca `semantic_search` con un scope que contiene esa colección, `top_k=3`
- **THEN** retorna lista de 3 `RetrievedChunk`
- **AND** el orden es `[chunk_A, chunk_B, chunk_C]` (similarity desc)
- **AND** `result[0].score >= result[1].score >= result[2].score`
- **AND** cada `score` esta en el rango [0.0, 1.0]
- _Verificacion pytest:_ `test_semantic_search_returns_chunks_ordered_by_cosine_similarity_desc` — test EXISTENTE, **a modificar** (cambia la construcción del scope)

#### Scenario: semantic_search respeta el parametro top_k

- **GIVEN** el mismo testcontainer con 5 chunks de la misma colección, con embeddings validos
- **AND** GUC seteado correctamente
- **WHEN** se invoca `semantic_search` con `top_k=2`
- **THEN** retorna exactamente 2 `RetrievedChunk`
- **AND** los 2 retornados son los de mayor score (los mas cercanos al query vector)
- _Verificacion pytest:_ `test_semantic_search_respects_top_k_parameter` — test EXISTENTE, **a modificar**

#### Scenario: semantic_search con top_k mayor que el total de chunks retorna todos

- **GIVEN** el testcontainer con exactamente 3 chunks validos dentro del scope
- **AND** GUC seteado correctamente
- **WHEN** se invoca `semantic_search` con `top_k=10`
- **THEN** retorna exactamente 3 `RetrievedChunk` (todos los disponibles, no mas)
- _Verificacion pytest:_ `test_semantic_search_returns_all_when_top_k_exceeds_count` — test EXISTENTE, **a modificar**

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

### Requirement: rls-aisla-org-a-de-org-b

La policy RLS `tenant_isolation_chunks` filtra filas por `org_id` usando el GUC
`app.current_org_id`. `semantic_search` MUST retornar SOLO los chunks cuyo `org_id`
coincide con el GUC activo. Los chunks de una org distinta MUST NOT aparecer en el
resultado, aunque pertenezcan a una colección homónima del scope o tengan embeddings cercanos al
query vector.

El caller (router o test) MUST llamar `set_tenant_guc(conn, org_id)` antes de invocar
`semantic_search`. El adaptador MUST NOT llamar `set_tenant_guc` internamente.
(Previously: el scenario decía "aunque tengan el mismo `project_id`".)

#### Scenario: RLS aisla org-A de org-B via GUC

- **GIVEN** el testcontainer con chunks de org-A y chunks de org-B, todos con embeddings validos
- **AND** GUC `app.current_org_id` seteado al `org_id` de org-A via `set_tenant_guc`
- **WHEN** se invoca `semantic_search` con un scope que nombra colecciones de ambas orgs
  (el conjunto es un dato de entrada; nada impide construir uno que cruce orgs, y de eso se trata)
- **THEN** retorna SOLO chunks cuyo `org_id == org-A`
- **AND** ningun chunk de org-B aparece en el resultado
- _Verificacion pytest:_ `test_rls_isolates_org_a_from_org_b` — test EXISTENTE, **a modificar**

#### Scenario: sin GUC seteado semantic_search retorna 0 filas (fail-closed)

- **GIVEN** el testcontainer con chunks de org-A
- **AND** GUC `app.current_org_id` NO seteado
- **WHEN** se invoca `semantic_search` con un scope válido
- **THEN** retorna lista vacia `[]` (la policy RLS filtra todo — fail-closed)
- **AND** NO lanza excepcion (el resultado vacio es valido — el grafo luego computa
  `confidence = 0.0` y el generator declara falta de contexto)
- _Verificacion pytest:_ `test_semantic_search_returns_empty_without_guc` — test EXISTENTE, sin cambios

### Requirement: filtra-conjunto-de-colecciones-explicito

Ademas de RLS por `org_id`, `semantic_search` MUST filtrar por el **conjunto de colecciones** del
scope. Un chunk que pertenece a una colección que NO está en el conjunto MUST NOT aparecer en el
resultado, sin importar qué permisos nombrados tenga el sujeto.

**El eje de sensibilidad se aplica por construcción del conjunto, no por una segunda cláusula.** El
conjunto se resuelve desde los grants `(sujeto, área, sensibilidad)` y contiene únicamente las
colecciones cuya sensibilidad el sujeto tiene concedida en esa área. Destildar una sensibilidad
saca su colección del conjunto, y por lo tanto sus chunks del resultado.

La resolución del conjunto MUST NOT derivar sensibilidades por jerarquía: `R` no implica `P` y `C`
no implica `R` (§5.2 del requerimiento; la matriz tiene 25 celdas que otorgan `R`/`C` sin `P`).

**La misma función MUST resolver el conjunto para las dos ramas del retrieval y para el payload de
`/me`.** Es la garantía estructural contra el riesgo R1: con dos fuentes, `/me` podría mostrar una
sensibilidad que el filtro SQL no aplica, y las dos estarían verdes.
(Previously: el único filtro explícito era `WHERE project_id = :pid`. La primera redacción de este
delta exigía **dos** filtros independientes; colapsan en uno — ver D1/D2.)

#### Scenario: el filtro de colección excluye chunks de otra colección de la misma org

- **GIVEN** el testcontainer con dos colecciones (`col-X` y `col-Y`) bajo la misma org, cada una con chunks de embeddings validos
- **AND** GUC seteado al `org_id` de esa org
- **WHEN** se invoca `semantic_search` con el scope `[col-X]`
- **THEN** retorna SOLO chunks de `col-X`
- **AND** ningun chunk de `col-Y` aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_filters_by_collection_set` (`tests/integration/test_pgvector_retrieval.py:589`) — test EXISTENTE, reapuntado desde `test_semantic_search_filters_by_project_id`

#### Scenario: destildar una sensibilidad cambia el conjunto de chunks devuelto

> **REESCRITO (PR3, unidad 3.6).** La redacción anterior pedía *"una colección con 2 chunks `P`,
> 2 `R` y 2 `C`"*. Con la sensibilidad viviendo en `collections`, **una colección tiene
> exactamente UNA sensibilidad**, así que esa siembra no se puede construir: no es un escenario
> difícil, es un escenario **imposible**. Se reescribe con las **3 colecciones de una misma área**,
> que es lo que las 3 carpetas fijas de un área son. La propiedad verificada es la misma y sigue
> siendo el criterio de éxito nº 1 de la propuesta.

- **GIVEN** un área con sus 3 colecciones —una `P`, una `R`, una `C`— y un chunk en cada una
- **AND** las tres comparten `org_id`, área y embedding, y difieren **únicamente** en `sensitivity`
- **AND** GUC seteado correctamente
- **WHEN** el sujeto tiene concedida sólo `P` en esa área, se resuelve su conjunto de colecciones y
  se invoca `semantic_search` con él
- **THEN** el resultado es exactamente el chunk de la colección `P`
- **WHEN** un Admin le concede además `C` y se vuelve a resolver el conjunto
- **THEN** el resultado son los chunks de `P` y `C`, y **ninguno** de `R`
- _Verificacion pytest:_ `test_semantic_search_sensitivity_set_changes_returned_chunks` (`tests/integration/test_pgvector_retrieval.py:670`) — test EXISTENTE.
  MUST arrancar en los **grants** y pasar por el resolver, no recibir el conjunto ya armado: lo que
  el riesgo R1 nombra es que el checkbox llegue al payload de `/me` y **no** al filtro SQL, y un
  test que empieza en el conjunto ya resuelto no puede ver ese eslabón.
- _Nota de un solo eje:_ las 3 colecciones difieren en un único campo. Si el negativo cruzara dos
  ejes a la vez, relajar uno lo rescataría el otro y el test quedaría verde probando otra cosa.

#### Scenario: la sensibilidad no se resuelve por jerarquía

- **GIVEN** la misma área con sus 3 colecciones `P`/`R`/`C`, un chunk en cada una
- **WHEN** el sujeto tiene concedida **sólo** `C` y se resuelve su conjunto
- **THEN** el conjunto contiene únicamente la colección `C`
- **AND** el resultado contiene sólo el chunk `C`, y NO los de `P` ni `R` (no hay relleno hacia
  abajo, ni hacia arriba)
- _Verificacion pytest:_ cubierto por la **última aserción** de
  `test_semantic_search_sensitivity_set_changes_returned_chunks` — que `R` NO aparece con `{P, C}`
  concedidos es exactamente esta propiedad: si hubiera jerarquía, `C` habría arrastrado `R`.
- _Por qué no se nombra un test propio:_ la redacción anterior citaba
  `test_semantic_search_sensitivity_is_not_hierarchical` como "a crear **o** cubierto por". Un
  nombre citado que no existe en el código es deuda declarada como si fuera cobertura, y el grep de
  nombres citados no puede distinguir un "a crear" que se olvidó de uno que se resolvió en otro
  test. Se nombra la aserción que lo cubre.

#### Scenario: scope vacío retorna lista vacia sin error

- **GIVEN** el testcontainer con chunks **visibles bajo el GUC activo** y GUC seteado correctamente
- **AND** un control que confirma que ese scope no-vacío SÍ devuelve resultados
- **WHEN** se invoca `semantic_search` con el conjunto vacío `[]`
- **THEN** retorna `[]` sin lanzar excepcion ni producir un 500
- **AND** los chunks del control **NO** aparecen
- _Verificacion pytest:_ `test_semantic_search_returns_empty_for_empty_scope` (`tests/integration/test_pgvector_retrieval.py:841`) — test EXISTENTE.
- _Por qué el control es normativo y no una comodidad:_ el modo de falla que este escenario existe
  para atrapar **no** es "lanza una excepción", es que el conjunto vacío se interprete como
  **ausencia de filtro** y la consulta devuelva el índice entero de la organización. Sobre una base
  vacía, este escenario pasa con el filtro roto.

#### Scenario: una colección sin chunks retorna lista vacia

- **GIVEN** una colección real de la org, sin ningún chunk
- **WHEN** se invoca `semantic_search` con el scope `[esa colección]`
- **THEN** retorna `[]`
- _Verificacion pytest:_ `test_semantic_search_returns_empty_for_collection_without_chunks` —
  reapuntado desde `test_semantic_search_returns_empty_for_project_without_chunks`.
- _Por qué es un escenario aparte del anterior:_ **scope vacío** y **contenido vacío** dan el mismo
  `[]` por razones distintas, y MUST NOT colapsarse en un solo test. Colapsados, el que sobrevive
  deja de cubrir al otro.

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
