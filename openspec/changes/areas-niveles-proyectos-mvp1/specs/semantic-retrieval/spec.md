# Delta: semantic-retrieval

> **Cambio:** `areas-niveles-proyectos-mvp1`.
> **Este delta es obligatorio y está verificado, no es una candidata.** `openspec/specs/semantic-retrieval/spec.md`
> nombra `project_id` normativamente en `:60` (firma del puerto), `:108-119` (el SQL exacto),
> `:138` y `:211-215` (`MUST filtrar por project_id`). El rename `projects → collections` y el eje
> de sensibilidad hacen falsos esos MUST.
> **Hueco de seguridad que este delta cierra:** hoy `retrieval_adapter.py:44-53` filtra solo
> `deleted_at`, `project_id` y `embedding IS NOT NULL`. No hay eje de sensibilidad en ninguna parte
> del backend (grep de `sensitivity|confidential` sobre `apps/backend/src`: 2 coincidencias, ambas
> ajenas — `xlsx_parser.py` y `settings.py`). Cualquier usuario con acceso a una colección lee
> **todos** sus chunks, incluidos los Confidenciales.
> **Supuesto explícito** (la decisión técnica es de `sdd-design`, que corre en paralelo): este delta
> asume que `chunks` gana una columna de sensibilidad con dominio `{P, R, C}` y que el scope de
> consulta viaja como un conjunto de colecciones más un conjunto de sensibilidades permitidas. Si
> `sdd-design` elige otra representación, lo normativo es la **propiedad** verificable de cada
> escenario, no el nombre de la columna ni el parámetro.

## RENAMED Requirements

### Requirement: filtra-project-id-explicito → filtra-colecciones-y-sensibilidad-explicito

(Reason: el filtro deja de ser un escalar `project_id` y pasa a ser el par
`(conjunto de colecciones, conjunto de sensibilidades)`. El nombre viejo describe un filtro que ya
no existe.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements`. El test
`test_semantic_search_filters_by_project_id` se reapunta, no se borra.)

---

## MODIFIED Requirements

### Requirement: retrieval-port-abc-y-retrieved-chunk-frozen

`RetrievalPort` MUST ser un ABC con un metodo abstracto `semantic_search` que reciba el vector de
la query, el **scope de recuperación** y `top_k`, y retorne `list[RetrievedChunk]`. El scope MUST
expresar un **conjunto** de colecciones y el **conjunto de sensibilidades permitidas**; MUST NOT
ser un identificador escalar de colección.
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
`project_id` escalar y sin eje de sensibilidad.)

#### Scenario: RetrievalPort es un ABC con semantic_search abstracto

- **GIVEN** la clase `RetrievalPort` importada desde `mobeats_kb.ports.retrieval_port`
- **WHEN** se inspecciona con `inspect.isabstract(RetrievalPort)`
- **THEN** retorna `True`
- **AND** `"semantic_search"` esta en `RetrievalPort.__abstractmethods__`
- _Verificacion pytest:_ `test_retrieval_port_is_abstract_with_semantic_search` — test EXISTENTE, sin cambios

#### Scenario: la firma del puerto ya no acepta una colección escalar

- **GIVEN** la firma de `RetrievalPort.semantic_search` obtenida con `inspect.signature`
- **WHEN** se enumeran sus parámetros
- **THEN** no existe un parámetro llamado `project_id`
- **AND** el parámetro de scope acepta un conjunto de colecciones y un conjunto de sensibilidades
- _Verificacion pytest:_ `test_retrieval_port_scope_is_not_a_scalar_collection_id` — **a crear**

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
- _Verificacion pytest:_ `test_lint_imports_ports_do_not_import_infrastructure` — test EXISTENTE, sin cambios

---

### Requirement: pgvector-retrieval-adapter-implementa-retrieval-port

`PgVectorRetrievalAdapter` MUST implementar `RetrievalPort` y vivir en
`mobeats_kb/infrastructure/persistence/postgres/retrieval_adapter.py`. El constructor
MUST aceptar un unico parametro `conn: AsyncConnection` (la conexion ya abierta y con GUC
seteado por el caller). El adaptador MUST NOT abrir ni cerrar la conexion internamente
— esa responsabilidad pertenece al router (composition root).

`semantic_search` MUST ejecutar el siguiente SQL (o equivalente funcional):

```sql
SELECT id, text, source_url, chunk_index,
       1 - (embedding <=> CAST(:qvec AS vector)) AS score
FROM chunks
WHERE deleted_at IS NULL
  AND collection_id = ANY(:cids)
  AND sensitivity = ANY(:sens)
  AND embedding IS NOT NULL
ORDER BY embedding <=> CAST(:qvec AS vector)
LIMIT :k
```

Las dos cláusulas de scope MUST estar **ambas** presentes. Un conjunto vacío en cualquiera de las
dos MUST producir 0 filas sin error (degradación fail-closed), MUST NOT interpretarse como
"sin filtro".

El parametro `:qvec` MUST formatearse como literal pgvector `'[v1,v2,...,vN]'` antes de
pasarlo al driver (mismo patron que `persist_chunks` de B4). El resultado MUST construirse
como `list[RetrievedChunk]` con `score = 1 - distance`, ordenado de mayor a menor score
(cosine similarity desc — ORDER BY distance ASC equivale a similarity DESC).
(Previously: el SQL exigido era `AND project_id = :pid`, sin eje de sensibilidad y con un solo
identificador de colección.)

#### Scenario: PgVectorRetrievalAdapter satisface el contrato del puerto

- **GIVEN** una instancia de `PgVectorRetrievalAdapter` con una conexion mock/stub
- **WHEN** se evalua `issubclass(PgVectorRetrievalAdapter, RetrievalPort)`
- **THEN** retorna `True` sin lanzar excepcion
- _Verificacion pytest:_ `test_pgvector_adapter_is_subclass_of_retrieval_port` — test EXISTENTE, sin cambios

#### Scenario: el SQL contiene las dos cláusulas de scope

- **GIVEN** el SQL compilado que el adaptador ejecuta
- **WHEN** se inspecciona su texto
- **THEN** contiene una cláusula de conjunto sobre la colección **y** una cláusula de conjunto sobre la sensibilidad
- **AND** no contiene `project_id`
- _Verificacion pytest:_ `test_semantic_search_sql_filters_collection_set_and_sensitivity_set` — **a crear**

---

### Requirement: semantic-search-retorna-chunks-ordenados-por-cosine-similarity-desc

`semantic_search` MUST retornar los chunks cuyo `embedding IS NOT NULL` y
`deleted_at IS NULL`, que pertenezcan a alguna de las colecciones del scope **y** cuya
sensibilidad esté en el conjunto permitido, ordenados por cosine similarity descendente
(el chunk mas cercano al query vector primero). El campo `score` de cada `RetrievedChunk`
MUST ser `1 - cosine_distance` y estar en el rango [0,1]. El metodo MUST respetar el
parametro `top_k` y retornar como maximo `top_k` resultados.
(Previously: la condición de pertenencia era `project_id = :pid`.)

#### Scenario: semantic_search retorna chunks ordenados por cosine similarity desc

- **GIVEN** un testcontainer Postgres con pgvector habilitado
- **AND** la tabla `chunks` con columna `embedding vector(1024)` e indice HNSW cosine
- **AND** tres chunks de la misma colección, la misma sensibilidad y el mismo `org_id`, con embeddings conocidos:
  `chunk_A` muy cercano al query vector, `chunk_B` moderadamente cercano, `chunk_C` lejano
- **AND** GUC `app.current_org_id` seteado al `org_id` de los chunks via `set_tenant_guc`
- **WHEN** se invoca `semantic_search` con el scope que incluye esa colección y esa sensibilidad, `top_k=3`
- **THEN** retorna lista de 3 `RetrievedChunk`
- **AND** el orden es `[chunk_A, chunk_B, chunk_C]` (similarity desc)
- **AND** `result[0].score >= result[1].score >= result[2].score`
- **AND** cada `score` esta en el rango [0.0, 1.0]
- _Verificacion pytest:_ `test_semantic_search_returns_chunks_ordered_by_cosine_similarity_desc` — test EXISTENTE, **a modificar** (cambia la construcción del scope)

#### Scenario: semantic_search respeta el parametro top_k

- **GIVEN** el mismo testcontainer con 5 chunks de la misma colección y sensibilidad, con embeddings validos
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

---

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

---

### Requirement: filtra-colecciones-y-sensibilidad-explicito

Ademas de RLS por `org_id`, `semantic_search` MUST filtrar por el **conjunto de colecciones** del
scope **y** por el **conjunto de sensibilidades permitidas**. Los dos filtros son independientes y
los dos MUST aplicarse: un chunk de una colección autorizada cuya sensibilidad NO está en el
conjunto permitido MUST NOT aparecer en el resultado, y viceversa. El filtro de sensibilidad MUST
NOT derivarse por jerarquía: `R` no implica `P` y `C` no implica `R` (§5.2 del requerimiento; la
matriz tiene 25 celdas que otorgan `R`/`C` sin `P`).
(Previously: el único filtro explícito era `WHERE project_id = :pid`.)

#### Scenario: el filtro de colección excluye chunks de otra colección de la misma org

- **GIVEN** el testcontainer con dos colecciones (`col-X` y `col-Y`) bajo la misma org, cada una con chunks de embeddings validos
- **AND** GUC seteado al `org_id` de esa org
- **WHEN** se invoca `semantic_search` con el scope `{colecciones: [col-X], sensibilidades: [P,R,C]}`
- **THEN** retorna SOLO chunks de `col-X`
- **AND** ningun chunk de `col-Y` aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_filters_by_collection_set` — **a crear**, reapuntado desde `test_semantic_search_filters_by_project_id`

#### Scenario: destildar una sensibilidad cambia el conjunto de chunks devuelto

- **GIVEN** una colección con 2 chunks `P`, 2 chunks `R` y 2 chunks `C`
- **AND** GUC seteado correctamente
- **WHEN** se invoca `semantic_search` con `{colecciones: [col-X], sensibilidades: [P]}` y luego con `{colecciones: [col-X], sensibilidades: [P, C]}`
- **THEN** la primera llamada retorna solo los 2 chunks `P`
- **AND** la segunda retorna los 2 `P` y los 2 `C`, y ninguno `R`
- _Verificacion pytest:_ `test_semantic_search_sensitivity_set_changes_returned_chunks` — **a crear**. Es el criterio de éxito nº 1 de la propuesta: prueba que el checkbox llega al SQL, no solo al payload de `/me`.

#### Scenario: la sensibilidad no se resuelve por jerarquía

- **GIVEN** una colección con chunks `P`, `R` y `C`
- **WHEN** se invoca `semantic_search` con `{sensibilidades: [C]}` únicamente
- **THEN** retorna solo los chunks `C`
- **AND** NO retorna los `P` ni los `R` (no hay relleno hacia abajo)
- _Verificacion pytest:_ `test_semantic_search_sensitivity_is_not_hierarchical` — **a crear**

#### Scenario: scope vacío retorna lista vacia sin error

- **GIVEN** el testcontainer con chunks y GUC seteado correctamente
- **WHEN** se invoca `semantic_search` con `{colecciones: [], sensibilidades: []}`
- **THEN** retorna `[]` sin lanzar excepcion ni producir un 500
- _Verificacion pytest:_ `test_semantic_search_returns_empty_for_empty_scope` — **a crear**, reapuntado desde `test_semantic_search_returns_empty_for_project_without_chunks`

---

## Nota de mutación (NO normativo)

El riesgo R1 de la propuesta (checkbox que no llega al filtro SQL) MUST cubrirse con mutación sobre
la cláusula de sensibilidad de `retrieval_adapter.py`: quitarla debe matar al menos
`test_semantic_search_sensitivity_set_changes_returned_chunks`. Un test que sobrevive a esa
mutación no verifica el eje de sensibilidad, sin importar cómo se llame.
