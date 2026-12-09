# Spec: hybrid-search-fusion

> **Capability:** `hybrid-search-fusion`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/hybrid-search-fusion/spec.md` — fuente
> original de esta capability; su único bloque de operación era `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)
>
> **Segundo change que modificó esta capability:**
> `openspec/changes/tabular-aggregation-guard/specs/hybrid-search-fusion/spec.md`, archivado el
> 2026-08-18. Modificó únicamente `reranker-node-fusiona-y-computa-confidence` para documentar
> la semántica declarada de `confidence` (acuerdo de fusión de retrieval, no completitud de
> contexto ni corrección de la respuesta). La fórmula RRF y los cinco escenarios originales se
> preservaron VERBATIM — sin cambio de fórmula, solo documentación. Ver
> `sdd/tabular-aggregation-guard/archive-report` (Engram) para evidencia completa.
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Modifico 2**: `retriever-embeddea-query-y-lanza-busquedas-en-paralelo`, `aislamiento-multitenant-en-retrieval-hibrido`. **Agrego 1**: `la-rama-lexica-rechaza-una-consulta-sin-filtro-de-coleccion`.
> `aislamiento-multitenant-en-retrieval-hibrido` queda con **0 escenarios** y aun asi **no hay perdida**: los tres se relocalizan textualmente al requirement de la rama lexica del mismo delta (`org A no ve chunks de org B`, `el filtro de coleccion excluye...`, `chunks con embedding NULL...`).
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/hybrid-search-fusion/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `query-latency-baseline`** (carril Chico, archivado el 2026-10-06). **Modifico 1**: `retriever-embeddea-query-y-lanza-busquedas-en-paralelo` (consume el vector del state y MUST NOT embeber; el id se conserva por trazabilidad).
> Delta de origen: `openspec/changes/archive/2026-10-06-query-latency-baseline/specs/hybrid-search-fusion/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-query-latency-baseline/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/query-latency-baseline/archive-report` (Engram).
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 1**: `retriever-embeddea-query-y-lanza-busquedas-en-paralelo`.
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/hybrid-search-fusion/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `bm25-terminos-de-busqueda`** (carril Medio, archivado el 2026-12-09; Tekiio #55910). **Modificó 3**: `retriever-embeddea-query-y-lanza-busquedas-en-paralelo`, `aislamiento-multitenant-en-retrieval-hibrido`, `la-rama-lexica-rechaza-una-consulta-sin-filtro-de-coleccion`.
> Delta de origen: `openspec/changes/archive/2026-12-09-bm25-terminos-de-busqueda/specs/hybrid-search-fusion/spec.md`. Evidencia: review de 1 lente (reliability, 0 severos) registrado en
> `openspec/metrics/sdd-cycle-times.jsonl` (el cambio no tiene carpeta `reviews/`) y `sdd/bm25-terminos-de-busqueda/archive-report` (Engram).
> Archivado con las tareas 5 y 10 abiertas (arnés de integración y suite completa, a cargo del pipeline de CI) para destrabar `check-spec-citations.py`.

| Campo | Valor |
|-------|-------|
| Capability | `hybrid-search-fusion` |
| Change | `bloque-5-rag-engine` |
| Tarea roadmap | B5.3 (retriever hibrido) + B5.4 (reranker RRF) |
| Trazabilidad proposal | §What Changes §3 "Nodos retriever + reranker — busqueda hibrida + RRF (B5.3 + B5.4 / AD-004)"; §Riesgos R1 (import-linter nodos vs infra), R2 (RLS sin GUC = 0 filas o fuga), R8 (asimetria sem/BM25 chunks pre-B4), R9 (OpenSearch descarta _score) |
| Decisiones resueltas | AD-004 (RRF puro k=60, ranking ordinal, cross-encoder diferido); AD-005 (confidence = min(1.0, top1_rrf / NORM) donde NORM = 2/(k+1)); D-retrieval (nuevo RetrievalPort, ChunkRepositoryPort puro escritura, SearchPort no hace cosine); ajuste aditivo lexical_search: incluye `id` en cada hit |
| ADR relacionados | ADR-027 (RetrievalPort/pgvector cosine, design §3); ADR-028 (RRF/AD-004, design §1 AD-004); ADR-029 (confidence/AD-005, design §1 AD-005) |
| Archivos afectados | `apps/backend/src/mobeats_kb/rag/nodes/retriever.py` (nuevo); `apps/backend/src/mobeats_kb/rag/nodes/reranker.py` (nuevo); `apps/backend/src/mobeats_kb/rag/state.py` (nuevo — `RAGState` adelantado de F4: los nodos lo anotan); `apps/backend/src/mobeats_kb/infrastructure/adapters/search/opensearch_adapter.py` (modificacion aditiva: exponer `id` por hit en `lexical_search` + indexar `source_url` en el mapping/doc para citar hits lexical-only); `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py` (aditivo: indexar `source_url`); `apps/backend/tests/unit/rag/test_retriever_node.py` (nuevo); `apps/backend/tests/unit/rag/test_reranker.py` (nuevo); `apps/backend/tests/integration/test_opensearch_adapter.py` (aditivo: tests de `id` + `source_url`). Nota: el aislamiento RLS de `semantic_search` ya esta cubierto por `tests/integration/test_pgvector_retrieval.py` (F2) — NO se duplica en un `test_retriever_integration.py` |
| Depende de | B5.3-semantico (`RetrievalPort` ABC + `RetrievedChunk` en `ports/retrieval_port.py`; `PgVectorRetrievalAdapter` en `infrastructure/persistence/postgres/retrieval_adapter.py`); B4 (`EmbeddingPort`/`OllamaEmbeddingAdapter` funcionales; `SearchPort.lexical_search` implementado en `OpenSearchSearchAdapter`; indice HNSW cosine en pgvector); B2 (`set_tenant_guc` disponible; RLS `tenant_isolation_chunks` por `org_id` activa) |
| Habilita | `rag-graph` (B5.2/B5.5/B5.6): `build_graph` conecta retriever → reranker como etapa previa a generator/validator; `query-answering` (B5.7/B5.8): el router invoca el grafo que contiene estos nodos |
| Modo testing | **Strict TDD — pytest** — unit sin IO real (ports como `AsyncMock`; `rerank()` pura sin mocks); integration con testcontainers para aislamiento RLS — `uv run pytest apps/backend/tests/unit/rag/ apps/backend/tests/integration/rag/test_retriever_integration.py -v --tb=short` |

---

## Nota de testing (Strict TDD)

Esta capability comprende dos nodos del grafo (`retriever`, `reranker`) y una funcion pura
de fusion (`rerank`). Los tests DEBEN:

- **Nodo `retriever`**: usar `AsyncMock` para `EmbeddingPort`, `RetrievalPort` y `SearchPort`.
  Verificar que `asyncio.gather` lanza ambas busquedas en paralelo (ambos mocks llamados
  exactamente una vez por invocacion del nodo) y que los filtros `org_id`/`project_id`
  estan presentes en AMBAS llamadas (sem y lexical). El test canónico RED es
  `test_retriever_calls_both_searches_in_parallel`: falla porque `retriever.py` no existe.

- **Funcion `rerank()`**: es deterministica y pura — NO requiere mocks. Se testea con dos
  rankings conocidos y se verifica el orden RRF esperado calculado a mano. Un chunk
  presente en ambas listas MUST acumular ambos terminos.

- **Nodo `reranker`**: testear con listas de `RetrievedChunk` conocidas; verificar que
  `reranked_chunks` sale ordenado desc por score RRF y que `confidence` se computa
  correctamente para el caso top1 presente en ambas listas y para el caso sin hits.

- **Integration**: testcontainers Postgres+pgvector — verificar aislamiento RLS (org A
  NO ve chunks de org B) y que `project_id` filtra correctamente dentro del mismo org.

- Los nodos MUST NOT importar nada de `mobeats_kb.infrastructure` — el import-linter lo
  verifica. Ningun test de esta capability puede instanciar un adapter concreto; solo usa
  ports mockeados o el `PgVectorRetrievalAdapter` en el contexto de integration con
  testcontainer.

Runner unitario: `uv run pytest apps/backend/tests/unit/rag/test_retriever_node.py apps/backend/tests/unit/rag/test_reranker.py -v --tb=short`

---

## Requirements

### Requirement: retriever-embeddea-query-y-lanza-busquedas-en-paralelo

La recuperación híbrida MUST correr en **dos nodos de búsqueda**, uno por rama, que el grafo ordena
(`rag-graph §build-graph-compila-un-grafo-invocable`):

- El nodo semántico (`make_semantic_retriever(embedding, retrieval)`, en `rag/nodes/retriever.py`)
  MUST leer el vector de la pregunta de `state["query_embedding"]` (lo calcula el `embedder`, que
  corre antes en el mismo nodo compuesto) y MUST NOT llamar `embedding_port.embed`. Con ese vector
  MUST invocar `RetrievalPort.semantic_search(vector, colecciones, top_k)` y retornar **solo**
  `{"semantic_hits": list[RetrievedChunk]}`. El `embedding` se conserva solo para el atributo
  `rag.embed_model` del span.
- El nodo léxico (`make_lexical_retriever(search)`, en `rag/nodes/lexical_retriever.py`) MUST invocar
  `SearchPort.lexical_search` con el texto `state["lexical_query"]` cuando está presente y no vacío
  y, si no, `retrieval_text(state)` —la `retrieval_question` que embebió el `embedder`, o
  `state["question"]` si falta—, y retornar **solo** `{"lexical_hits": list[dict]}`.

El embedding MUST seguir usando el texto recuperado completo; solo BM25 usa `lexical_query`. En una
repregunta las dos búsquedas MUST correr a la vez (el mismo superstep del grafo); en una primera
pregunta la semántica corre junto al analyzer y la léxica después de él
(`rag-graph §query-analyzer-y-embedder-corren-concurrentes`).

Los filtros de ambas búsquedas MUST expresar el **mismo** scope: el `org_id` (de `state["org_id"]`),
el **conjunto de colecciones** autorizadas. Para `semantic_search`, el `org_id` viaja implicito via
el GUC seteado por el router y el conjunto de colecciones MUST pasarse explicitamente como
argumento. Para `lexical_search`, MUST pasarse un `filters` que contenga **exactamente** `org_id` y
el conjunto de colecciones, y **ninguna clave adicional no documentada**. Ni el texto de búsqueda, ni
su reescritura, ni `lexical_query` MUST influir en esos filtros.

**Las dos ramas MUST recibir el MISMO conjunto.** Cada nodo MUST leer `state["collection_ids"]`
**una sola vez**, del mismo estado del grafo, y entregar ese valor a su búsqueda; ninguno MUST
derivar el scope de otra fuente. Si divergen, la léxica devuelve material que la semántica excluyó,
con la mitad semántica perfectamente correcta al lado para que parezca cubierto — y OpenSearch no
tiene RLS que lo contenga.

Si `lexical_search` lanza, el nodo léxico MUST degradar a `{"lexical_hits": []}` (B8) sin propagar;
un fallo de `semantic_search` MUST propagarse.

Ninguno de los dos nodos MUST importar módulos de `mobeats_kb.infrastructure`. Cada factory MUST
retornar una corrutina `async def (state: RAGState) -> dict` que captura los ports por closure.

(Previously, `bm25-terminos-de-busqueda`: un único nodo `retriever` (`make_retriever(embedding,
retrieval, search)`) lanzaba las dos búsquedas con `asyncio.gather`, leía el scope una vez para las
dos y retornaba `{"semantic_hits", "lexical_hits"}`; la búsqueda léxica usaba siempre
`retrieval_question` y, si faltaba, `question`.)

(Previously, `streaming-e-hilo-de-conversacion`: "La búsqueda léxica sigue usando
`state["question"]`" — no existía la pregunta de recuperación.)

(Previously, `query-latency-baseline`: el retriever llamaba `await embedding_port.embed(question)`
antes del `gather`, en serie con todo lo anterior del grafo.)

(Previously: los filtros eran `{org_id, project_id}` escalares, y el invariante documentado era
que `filters` contenía EXACTAMENTE esas dos claves. La primera redacción de este delta pedía además
un conjunto de sensibilidades; ese eje no existe como parámetro — ver D1.)

#### Scenario: el nodo semántico usa el vector del state y no embebe

- **GIVEN** `EmbeddingPort` mockeado (para detectar llamadas) y `state` con `query_embedding` = un vector conocido
- **WHEN** `await semantic_retriever(state)`
- **THEN** `embedding_port.embed` NO fue llamado, `lexical_search` tampoco, y `semantic_search` fue llamado una vez con el vector del state
- **AND** el resultado es exactamente `{"semantic_hits": [...]}`
- _Verificacion pytest:_ `test_semantic_retriever_reads_the_vector_from_the_state_and_never_embeds` (`tests/unit/rag/test_retriever_node.py`). Reemplaza a `test_retriever_calls_both_searches_in_parallel`: la concurrencia de las dos búsquedas es ahora una propiedad de la topología y la verifica `test_followup_runs_both_searches_concurrently` (`tests/unit/rag/test_build_graph.py`)

#### Scenario: la búsqueda léxica usa la pregunta de recuperación cuando no hay lexical_query

- **GIVEN** `question = "¿y el segundo?"` y `retrieval_question = "segundo paso del alta de usuario"`, sin `lexical_query`
- **WHEN** `await lexical_retriever(state)`
- **THEN** `lexical_search` recibe `query == "segundo paso del alta de usuario"`, y sus `filters` son idénticos a los de un state sin reescritura
- _Verificacion pytest:_ `test_lexical_search_uses_the_retrieval_question_and_same_filters` — test EXISTENTE, **cuerpo modificado** (nodo léxico)

#### Scenario: la búsqueda léxica usa lexical_query cuando está presente

- **GIVEN** un state con `retrieval_question = "documentación del segundo paso de Ripio"` y `lexical_query = "Ripio"`
- **WHEN** `await lexical_retriever(state)`
- **THEN** `lexical_search` recibe `query == "Ripio"`, con `filters` y `size` idénticos a los del mismo state sin `lexical_query`
- **AND** con `lexical_query = ""` busca el texto recuperado
- _Verificacion pytest (mutación: usar siempre `retrieval_text`):_ `test_lexical_search_uses_the_lexical_query_when_present_and_same_filters`, `test_lexical_search_falls_back_to_the_retrieval_text_on_an_empty_lexical_query`

#### Scenario: los filtros multitenant llegan a las dos búsquedas

- **GIVEN** `state` con `org_id="org-xyz"`, `top_k=7` y scope `[proj-abc]`
- **WHEN** corren los dos nodos sobre ese state
- **THEN** `semantic_search` recibe el vector, ese conjunto (no un `str`) y `top_k=7`
- **AND** `lexical_search` recibe el índice `mobeats-kb-chunks`, `size=7` y `filters` con exactamente `{org_id, collection_id}`
- _Verificacion pytest:_ `test_retriever_passes_multitenant_filters_to_both_searches` — test EXISTENTE, **cuerpo modificado** (los dos nodos)

#### Scenario: los dos nodos reciben el mismo scope

- **GIVEN** `state` con scope `[col-1, col-2, col-3]`
- **WHEN** corren los dos nodos sobre ese mismo state
- **THEN** el conjunto que recibió la rama semántica es **igual** al que recibió la léxica, comparados entre sí y no cada uno contra un literal del test
- _Verificacion pytest:_ `test_retriever_passes_the_same_scope_to_both_searches` (`tests/unit/rag/test_retriever_node.py`) — test EXISTENTE, **cuerpo modificado** (los dos nodos).
- _Por qué el scope tiene MÁS DE UN elemento:_ con un conjunto de un elemento, un código que leyera
  el scope de dos lugares distintos pasaría igual. `test_retriever_passes_multitenant_filters_to_both_searches`
  se conserva **además** de este: verifica cada rama contra el valor esperado.

#### Scenario: cada nodo retorna solo los campos que modifica

- **GIVEN** un `state` con campos preexistentes (`intent`, `answer`, `confidence`, `query_embedding`, `lexical_query`)
- **WHEN** corre cada nodo
- **THEN** el semántico retorna solo `{"semantic_hits"}` y el léxico solo `{"lexical_hits"}`
- _Verificacion pytest:_ `test_retriever_returns_partial_state_update` — test EXISTENTE, **cuerpo modificado**

#### Scenario: la rama léxica degrada sin tumbar la consulta

- **GIVEN** `lexical_search` lanza `RuntimeError`
- **WHEN** corren los dos nodos
- **THEN** `lexical_hits == []` y `semantic_hits` intactos
- _Verificacion pytest:_ `test_retriever_degrades_to_semantic_only_when_lexical_fails` — test EXISTENTE, **cuerpo modificado**

#### Scenario: los nodos de búsqueda no importan infrastructure (frontera de capas)

- **GIVEN** `rag/nodes/retriever.py` y `rag/nodes/lexical_retriever.py`
- **WHEN** se inspeccionan sus imports (y `uv run lint-imports`)
- **THEN** ninguno importa `mobeats_kb.infrastructure`
- _Verificacion pytest:_ `test_lint_imports_retriever_does_not_import_infrastructure` — test EXISTENTE, **parametrizado** por módulo

### Requirement: lexical-search-expone-chunk-id-en-cada-hit

El metodo `SearchPort.lexical_search` (implementado por `OpenSearchSearchAdapter`) MUST
incluir el campo `"id"` en cada dict retornado, donde `"id"` corresponde al `_id` del
documento en OpenSearch (que es igual a `chunk.id` segun el patron de indexacion de B4).

Este cambio MUST ser aditivo: el resto de los campos del dict (`_source` fields) MUST
permanecer identicos a la implementacion de B4. No MUST romper ningun consumidor existente
que no esperaba el campo `"id"` (es un campo nuevo, no reemplaza ninguno).

La razon es que el nodo `reranker` identifica los chunks por `chunk_id` para hacer la
fusion RRF; sin el `"id"` en los hits lexicales, el reranker no puede correlacionar
los resultados con los de la busqueda semantica.

#### Scenario: lexical_search incluye el campo id en cada hit retornado

- **GIVEN** `OpenSearchSearchAdapter` configurado contra un indice fake con al menos 2 documentos
- **AND** cada documento indexado tiene `_id = chunk.id` (ej. `"chunk-uuid-1"`)
- **WHEN** `await search_adapter.lexical_search(index="mobeats-kb-chunks", query="autenticacion", size=5, filters={"org_id": "org-a", "project_id": "proj-1"})`
- **THEN** cada elemento de la lista retornada contiene la clave `"id"` con el valor igual al `_id` del documento en OpenSearch
- **AND** los demas campos del `_source` siguen presentes (sin regresion)
- _Verificacion pytest:_ `test_lexical_search_includes_chunk_id_in_hits`

#### Scenario: lexical_search con cero resultados retorna lista vacia sin campo id

- **GIVEN** un indice sin documentos que coincidan con la query
- **WHEN** `await search_adapter.lexical_search(index="mobeats-kb-chunks", query="xyzzy-inexistente", size=5, filters={"org_id": "org-a", "project_id": "proj-1"})`
- **THEN** retorna `[]` sin lanzar excepcion
- _Verificacion pytest:_ `test_lexical_search_returns_empty_list_on_no_results`

---

### Requirement: rerank-rrf-puro-determinista

La funcion `rerank(semantic_ids: list[str], lexical_ids: list[str], k: int = 60, top_n: int = 10) -> list[tuple[str, float]]`
MUST implementar Reciprocal Rank Fusion puro con formula `score(cid) = sum(1/(k+rank))` donde
`rank` comienza en 1 (base 1) para cada lista. MUST fusionar los dos rankings ordinales
(posicion en la lista, no el score original del adaptador).

Un chunk presente en AMBAS listas MUST acumular el termino de ambas: su score final es
`1/(k+rank_sem) + 1/(k+rank_lex)`. Un chunk presente solo en una lista acumula un unico
termino.

La funcion MUST retornar la lista de `(chunk_id, rrf_score)` ordenada descendentemente
por `rrf_score`, truncada a los primeros `top_n` elementos. MUST ser determinista: dadas
las mismas entradas, MUST producir la misma salida en cada invocacion. MUST ser pura
(sin efectos secundarios, sin IO, sin estado global).

En caso de empate de score, el orden entre los empatados MUST ser estable (Python `sorted`
es estable; esto es suficiente — MUST NOT romper el invariante).

#### Scenario: chunk en ambas listas acumula ambos terminos RRF

- **GIVEN** `semantic_ids = ["A", "B", "C"]` (A en rank 1, B en rank 2, C en rank 3)
- **AND** `lexical_ids = ["B", "A", "D"]` (B en rank 1, A en rank 2, D en rank 3)
- **AND** `k=60`, `top_n=4`
- **WHEN** `rerank(semantic_ids, lexical_ids, k=60, top_n=4)`
- **THEN** el score de "A" == `1/(60+1) + 1/(60+2)` == `1/61 + 1/62` ≈ 0.032730
- **AND** el score de "B" == `1/(60+2) + 1/(60+1)` == `1/62 + 1/61` ≈ 0.032730
- **AND** el score de "C" == `1/(60+3)` == `1/63` ≈ 0.015873
- **AND** el score de "D" == `1/(60+3)` == `1/63` ≈ 0.015873
- **AND** la lista retornada tiene exactamente 4 elementos
- **AND** "A" y "B" aparecen antes que "C" y "D" (por score mayor)
- _Verificacion pytest:_ `test_rerank_chunk_in_both_lists_accumulates_both_rrf_terms`

#### Scenario: chunk solo en semantica recibe un unico termino RRF

- **GIVEN** `semantic_ids = ["X", "Y"]` y `lexical_ids = ["Z"]`
- **AND** `k=60`, `top_n=3`
- **WHEN** `rerank(semantic_ids, lexical_ids, k=60, top_n=3)`
- **THEN** score("X") == `1/61`, score("Y") == `1/62`, score("Z") == `1/61`
- **AND** "X" y "Z" empatan con score `1/61` y aparecen antes que "Y" (score `1/62`)
- _Verificacion pytest:_ `test_rerank_chunk_only_in_semantic_gets_single_term`

#### Scenario: rerank respeta top_n y descarta el resto

- **GIVEN** `semantic_ids = ["A", "B", "C", "D", "E"]` y `lexical_ids = []`
- **AND** `k=60`, `top_n=3`
- **WHEN** `rerank(semantic_ids, lexical_ids, k=60, top_n=3)`
- **THEN** la lista retornada tiene exactamente 3 elementos
- **AND** los 3 elementos son "A", "B", "C" en ese orden (mayor score = menor rank)
- **AND** "D" y "E" NO aparecen en el resultado
- _Verificacion pytest:_ `test_rerank_respects_top_n`

#### Scenario: rerank con ambas listas vacias retorna lista vacia

- **GIVEN** `semantic_ids = []` y `lexical_ids = []`
- **WHEN** `rerank([], [], k=60, top_n=10)`
- **THEN** retorna `[]` sin lanzar excepcion
- _Verificacion pytest:_ `test_rerank_empty_inputs_returns_empty_list`

#### Scenario: rerank es determinista — misma entrada produce misma salida

- **GIVEN** `semantic_ids = ["A", "B"]` y `lexical_ids = ["B", "C"]` y `k=60`, `top_n=3`
- **WHEN** se invoca `rerank(...)` dos veces con los mismos argumentos
- **THEN** ambas invocaciones retornan exactamente la misma lista en el mismo orden
- _Verificacion pytest:_ `test_rerank_is_deterministic`

---

### Requirement: reranker-node-fusiona-y-computa-confidence

El nodo `reranker` MUST leer `state["semantic_hits"]` (lista de `RetrievedChunk`) y
`state["lexical_hits"]` (lista de dicts con campo `"id"`) del `RAGState`.

MUST extraer los IDs de cada lista en orden posicional (sin alterar el orden original
de cada lista — ese orden ordinal es el ranking de entrada para RRF). Luego MUST llamar
`rerank(semantic_ids, lexical_ids, k=60, top_n=state["top_k"])`.

MUST reconstruir los `RetrievedChunk` rerankeados: para cada `(chunk_id, rrf_score)` en
el resultado de `rerank`:
- Si `chunk_id` esta en los `semantic_hits` → usar el `RetrievedChunk` original
  (que tiene `text`, `source_url`, `chunk_index`).
- Si `chunk_id` solo esta en `lexical_hits` → construir un `RetrievedChunk` con los
  campos del dict (`text` de `_source`, `source_url`, `chunk_index`, `score=0.0`
  como placeholder — el score cosine no existe para hits puramente lexicales).

MUST calcular `confidence` segun AD-005:
`confidence = min(1.0, top1_rrf_score / (2.0 / (k + 1)))` donde `k=60`, de modo que
`NORM = 2/61 ≈ 0.032787`. Si no hay hits (lista vacia), `confidence = 0.0`.

MUST retornar un dict con `{"reranked_chunks": list[RetrievedChunk], "confidence": float}`
como actualizacion parcial del estado.

Este requirement documenta explicitamente la semantica declarada de `confidence`: mide el
acuerdo de fusion de retrieval (retrieval-fusion agreement) entre el ranking semantico y
lexical de su chunk top-1. NO es una medida de completitud de contexto, correccion de la
respuesta, ni de ninguna aritmetica que el LLM realice downstream sobre los chunks
recuperados — un chunk incorrecto pero bien rankeado puntua exactamente igual que uno
correcto. Ningun cambio de formula acompaña este delta; cada escenario de abajo permanece
sin cambios (`tabular-aggregation-guard`).

(Previamente: ningun texto del requirement declaraba que mide `confidence` ni que NO mide.)

#### Scenario: reranker fusiona semantic y lexical y retorna chunks ordenados por score RRF

- **GIVEN** `state["semantic_hits"] = [RetrievedChunk(chunk_id="A", ...), RetrievedChunk(chunk_id="B", ...)]`
- **AND** `state["lexical_hits"] = [{"id": "B", "text": "...", "source_url": "...", "chunk_index": 0}, {"id": "C", "text": "...", "source_url": "...", "chunk_index": 1}]`
- **AND** `state["top_k"] = 3`
- **WHEN** `await reranker_node(state)`
- **THEN** `result["reranked_chunks"]` tiene a lo sumo 3 elementos
- **AND** "B" aparece primero (rank 2 semantico + rank 1 lexical = mayor score RRF)
- **AND** "A" aparece segundo (rank 1 semantico + ausente en lexical)
- **AND** "C" aparece tercero (solo rank 2 lexical)
- **AND** `result["confidence"]` es un float en [0.0, 1.0]
- _Verificacion pytest:_ `test_reranker_node_orders_chunks_by_rrf_score`

#### Scenario: confidence es max (1.0) cuando top1 tiene score igual al maximo teorico

- **GIVEN** un chunk que aparece en rank 1 de AMBAS listas (score teorico maximo = 2/(60+1))
- **AND** `k=60`
- **WHEN** el nodo `reranker` computa `confidence`
- **THEN** `confidence == 1.0` (min(1.0, NORM/NORM) == 1.0)
- _Verificacion pytest:_ `test_reranker_confidence_is_one_when_top1_in_both_lists`

#### Scenario: confidence es 0.0 cuando no hay hits en ninguna lista

- **GIVEN** `state["semantic_hits"] = []` y `state["lexical_hits"] = []`
- **AND** `state["top_k"] = 5`
- **WHEN** `await reranker_node(state)`
- **THEN** `result["reranked_chunks"] == []`
- **AND** `result["confidence"] == 0.0`
- _Verificacion pytest:_ `test_reranker_confidence_zero_when_no_hits`

#### Scenario: confidence para top1 solo en una lista es menor que 1.0

- **GIVEN** un chunk que aparece en rank 1 de la lista semantica pero NO en la lexical
- **AND** `k=60`
- **WHEN** el nodo `reranker` computa `confidence`
- **THEN** `confidence == min(1.0, (1/61) / (2/61))` == `min(1.0, 0.5)` == `0.5`
- _Verificacion pytest:_ `test_reranker_confidence_half_when_top1_in_single_list`

#### Scenario: reranker construye RetrievedChunk desde lexical-only hit usando campos del dict

- **GIVEN** `state["semantic_hits"] = []` (ninguno)
- **AND** `state["lexical_hits"] = [{"id": "chunk-lex-1", "text": "contenido lex", "source_url": "s3://bucket/doc.pdf", "chunk_index": 3}]`
- **AND** `state["top_k"] = 1`
- **WHEN** `await reranker_node(state)`
- **THEN** `result["reranked_chunks"][0].chunk_id == "chunk-lex-1"`
- **AND** `result["reranked_chunks"][0].text == "contenido lex"`
- **AND** `result["reranked_chunks"][0].source_url == "s3://bucket/doc.pdf"`
- **AND** `result["reranked_chunks"][0].chunk_index == 3`
- _Verificacion pytest:_ `test_reranker_builds_chunk_from_lexical_only_hit`

---

### Requirement: aislamiento-multitenant-en-retrieval-hibrido

Ambas busquedas (semantica y lexical) MUST filtrar por `org_id` y por el conjunto de colecciones
autorizadas. Ningun chunk de un tenant diferente ni de una colección fuera del scope MUST aparecer
en `semantic_hits` ni en `lexical_hits` de los nodos de búsqueda. Este requisito protege contra fugas
entre organizaciones **y** contra la fuga de clasificación dentro de una misma organización: la
sensibilidad de un chunk **es** la de su colección, así que excluir la colección excluye la
clasificación.

Para la busqueda semantica (pgvector): el RLS `tenant_isolation_chunks` filtra por `org_id`
via el GUC `app.current_org_id` (seteado por el router antes de invocar el grafo); la colección se
filtra explicitamente en la query SQL. El nodo semántico MUST NOT asumir que el filtro de org
esta implicito sin verificar.

Para la busqueda lexical (OpenSearch): el nodo léxico (`lexical_retriever`) MUST pasar el `org_id` y el conjunto de
colecciones a `lexical_search`, y el adapter MUST incorporarlos como cláusulas `bool.filter` del
query DSL, usando `terms` para los valores de conjunto y `term` para los escalares.

**La distinción `terms`/`term` MUST hacerse por TIPO DE VALOR, no por nombre de campo.** Keyed por
nombre, cada campo de conjunto que se agregue después tiene que acordarse de la regla. Y el clause
equivocado no es un error de sintaxis: `term` con un array matchea los documentos cuyo valor **sea
ese array**, o sea ninguno — fail-closed y mudo.
(Previously, `bm25-terminos-de-busqueda`: las dos búsquedas las hacía un único nodo `retriever`.)
(Previously: el MUST era filtrar por `org_id` y `project_id`, sin eje de conjunto. La primera
redacción de este delta agregaba un conjunto de sensibilidades; ver D1.)

### Requirement: reranker-abstraccion-estable-swap-futuro

La funcion `rerank` MUST estar definida como una funcion de nivel de modulo en
`rag/nodes/reranker.py` con la firma exacta:
`rerank(semantic_ids: list[str], lexical_ids: list[str], k: int = 60, top_n: int = 10) -> list[tuple[str, float]]`

Esta firma MUST permanecer estable para permitir el swap futuro a un cross-encoder (AD-004)
sin modificar el nodo `reranker` que la invoca. El nodo MUST llamar a `rerank` como funcion
regular (no como metodo de clase, no como port inyectado) — es logica de fusion pura, no
una abstraccion de infraestructura.

El nodo `reranker(state)` MUST ser la unica pieza que llama a `rerank` en produccion;
el resto del sistema (grafo, use cases) MUST interactuar solo con el nodo, no con la
funcion directamente. Esto preserva el punto de extension para cross-encoder (si en el
futuro se necesita, se reemplaza el cuerpo de `rerank` sin cambiar el nodo ni el grafo).

#### Scenario: rerank tiene la firma publica estable documentada

- **GIVEN** el modulo `mobeats_kb.rag.nodes.reranker`
- **WHEN** se inspecciona `reranker.rerank.__annotations__`
- **THEN** los parametros son `semantic_ids: list[str]`, `lexical_ids: list[str]`, `k: int`, `top_n: int`
- **AND** el tipo de retorno es `list[tuple[str, float]]`
- _Verificacion pytest:_ `test_rerank_has_stable_public_signature`

---

> **Nota de reconciliacion design-vs-proposal:**
>
> 1. **Rank base**: el design (§4) usa `enumerate(..., start=1)` (base 1) en el pseudocodigo
>    de `rerank`. El proposal §3 dice "ranking ordinal" sin especificar la base. **Gana el
>    design**: base 1. Los tests de esta spec usan base 1 en todos los calculos de score
>    esperado.
>
> 2. **Campo `id` en hits lexicales**: el design (§4, ultimo parrafo de "retriever") documenta
>    que el adapter de B4 retorna solo `_source` sin `_id`/`_score`, y decide que el ajuste
>    minimo es incluir `id` en el dict (identificacion del chunk por su `_id = chunk.id`).
>    El proposal no detalla este ajuste. **Gana el design**. Esta spec lo formaliza como el
>    Requirement `lexical-search-expone-chunk-id-en-cada-hit`.
>
> 3. **Score del RetrievedChunk para hits puramente lexicales**: ni el design ni el proposal
>    especifican que valor de `score` usar al construir un `RetrievedChunk` desde un hit
>    solo-lexical (que no tiene score cosine). Esta spec elige `score=0.0` como placeholder
>    explicito — valor que comunica "no hay similitud cosine medida" y no se usa downstream
>    (el score relevante para el usuario es el `confidence` RRF, no el cosine individual).
>    Si el design se actualiza con otro criterio, **gana el design** y esta spec DEBE
>    actualizarse.
>
> 4. **Ubicacion de `rerank` pura**: el design la describe como funcion en `rag/nodes/reranker.py`.
>    Esta spec lo confirma y agrega el requisito de firma estable para el swap futuro (AD-004),
>    que es coherente con la intencion del design pero no estaba explicitado como Requirement.

### Requirement: la-rama-lexica-rechaza-una-consulta-sin-filtro-de-coleccion

> **ADDED por PR3, unidad 3.2.** Ninguna redacción anterior de este delta lo pedía, y es la mitad
> que se olvida.

`lexical_search` MUST **rechazar** —lanzar, y MUST NOT ejecutar la consulta— cuando el `filters`
recibido está ausente, no contiene la clave del campo de colección, o la contiene con valor `None`.

La razón es una asimetría, no una preferencia: la rama semántica corre bajo RLS, así que un filtro
perdido allá sigue contenido dentro de la organización. **OpenSearch no tiene RLS** y el índice es
compartido por todos los tenants, así que una consulta sin filtro devuelve documentos de otras
organizaciones. Un mecanismo que cubre la mitad es **peor que ninguno**, porque parece cubierto.

**Un conjunto VACÍO MUST aceptarse** y MUST producir 0 resultados. *"No se pudo resolver un
alcance"* y *"el alcance resuelto es vacío"* son hechos distintos y MUST NOT colapsarse: colapsarlos
es exactamente el defecto que se cierra, porque si la cláusula "desaparece" cuando el conjunto es
vacío la búsqueda devuelve el índice entero.

La cláusula de colección MUST estar presente en el body **también** con el conjunto vacío.

El nombre del campo indexado MUST fijarse en **una** constante compartida entre el mapping, el
documento que escribe la ingesta y la consulta. Dos ortografías no lanzan: un `terms` sobre un campo
que el mapping no declara matchea **nada**, así que la rama léxica devolvería 0 hits y el
nodo léxico degradaría a semantic-only en silencio — el atributo `rag.lexical_degraded` no se
emitiría, porque el nodo léxico sólo lo pone cuando la llamada **lanza**.

Por la misma razón, si el mapping de un índice existente no declara ese campo, la creación
idempotente del índice MUST fallar con la remediación explícita en vez de continuar: aplicar el
mapping es un no-op sobre un índice que ya existe, así que un índice viejo no se corrige solo.

**Y el camino de escritura NO alcanza.** *(ADDED por la corrección del CRITICAL de R4: la redacción
anterior de este párrafo cerraba sólo la mitad de escritura y daba el problema por resuelto.)* La
creación idempotente del índice sólo corre en la ingesta, y la ingesta sólo corre cuando alguien
sube un documento. Un despliegue que actualiza y después únicamente responde consultas **nunca
ejecuta ese guard**, así que puede servir respuestas degradadas indefinidamente. Por eso
`lexical_search` MUST desambiguar **su propio resultado vacío**: cuando devuelve 0 hits y el
conjunto de colecciones pedido **no** era vacío, MUST verificar que el mapping declara el campo y
MUST lanzar —nombrando la remediación— si no lo declara.

Esa verificación MUST NOT ser la creación idempotente del índice. La creación **crea**, y en un
camino de lectura eso deja que una consulta de usuario haga nacer el índice compartido y contamine
la caché que el camino de escritura consulta para decidir si todavía tiene que crear algo. La
verificación MUST limitarse a **leer** el mapping.

Un conjunto de colecciones **vacío** MUST quedar excluido de esa verificación: su cero ya está
explicado por construcción, y lanzar ahí convertiría un resultado legítimo de autorización
fail-closed en un error de infraestructura.

**Un conteo léxico de 0 (`rag.hits_count = 0` en `rag.lexical_search`) MUST NOT seguir colapsando causas distintas.** Hoy vale para tres
hechos que exigen acciones opuestas —el índice no puede responder, BM25 no encontró nada, y el
sujeto no tiene ninguna carpeta habilitada—, así que el span `rag.lexical_search` (el propio del
nodo léxico) MUST emitir `rag.lexical_degraded_reason` (la familia del fallo, para distinguir
"no se arregla reintentando" de "esperá y reintentá") y `rag.collection_scope_size`; el span
`rag.retriever` MUST emitir también `rag.collection_scope_size` para la rama semántica.
(Previously, `bm25-terminos-de-busqueda`: estos atributos, y `rag.lexical_hits_count`, iban en
`rag.retriever`, que entonces corría las dos búsquedas.) La degradación por índice viejo MUST además
loguearse en nivel **ERROR**: OTel viene apagado por default en dev y en el chart, así que los
atributos del span son un no-op ahí y el log es la única señal que llega a un operador.

El procedimiento de remediación MUST existir como artefacto operativo —
`docs/setup/opensearch-index-mapping-drift-runbook.md`. Un paso operativo obligatorio sin artefacto
es un paso que no está.

#### Scenario: una consulta léxica sin filtro de colección se rechaza y no se ejecuta

- **GIVEN** un adapter de OpenSearch con el cliente mockeado
- **WHEN** se invoca `lexical_search` sin `filters`
- **THEN** lanza, nombrando el campo de colección que falta
- **AND** el cliente **NO** fue consultado
- _Verificacion pytest:_ `test_opensearch_rejects_missing_collection_filter` (`tests/unit/adapters/test_opensearch_collection_filter.py:80`) — test EXISTENTE (unit).
- _Por qué la segunda aserción no es decorativa:_ un `raise` que ocurre **después** de la llamada ya
  leyó el índice compartido completo hacia el proceso. Lo que se exige es que la consulta no salga.

#### Scenario: un filtro que trae org_id pero no la colección también se rechaza

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con `filters={"org_id": ...}` únicamente
- **THEN** lanza y no consulta
- _Verificacion pytest:_ `test_opensearch_rejects_filters_without_the_collection_key` (`tests/unit/adapters/test_opensearch_collection_filter.py:96`) — test EXISTENTE.
- _Por qué es su propio escenario:_ es el caso realmente peligroso. Filtrar sólo por `org_id` **se
  ve** como una consulta filtrada; contiene la fuga en el eje de organización y deja abierto el de
  carpeta, que es el eje que este cambio existe para cerrar.

#### Scenario: la clave presente con valor None se rechaza igual que ausente

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con la clave de colección en `None`
- **THEN** lanza y no consulta
- _Verificacion pytest:_ `test_opensearch_rejects_none_collection_filter` (`tests/unit/adapters/test_opensearch_collection_filter.py:113`) — test EXISTENTE.
- _Criterio:_ el mismo que `_resolve_collection_id` aplica a `collection_id=""` — un valor falsy no es
  "ausente", es **inválido**, y lo que hay que evitar es arrastrarlo a la consulta.

#### Scenario: el conjunto vacío consulta y no matchea nada

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con la clave de colección en `[]`
- **THEN** la consulta **sí** se ejecuta
- **AND** el body contiene la cláusula de conjunto sobre el campo de colección, con la lista vacía
- **AND** el resultado es `[]`
- _Verificacion pytest:_ `test_opensearch_empty_collection_set_queries_and_matches_nothing` (`tests/unit/adapters/test_opensearch_collection_filter.py:138`) — test EXISTENTE

#### Scenario: un valor de conjunto emite terms y un escalar emite term

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con `org_id` escalar y el campo de colección como lista de ids
- **THEN** el body lleva `terms` para la colección y `term` para `org_id`
- **AND** **no** lleva un `term` sobre el campo de colección
- _Verificacion pytest:_ `test_opensearch_emits_terms_for_a_list_valued_filter` (`tests/unit/adapters/test_opensearch_collection_filter.py:170`) y
  `test_opensearch_keeps_term_for_scalar_filters` (`tests/unit/adapters/test_opensearch_collection_filter.py:194`) — tests EXISTENTES

#### Scenario: el mapping del índice declara el campo de colección

- **GIVEN** un índice creado por la operación idempotente de creación
- **WHEN** se lee su mapping
- **THEN** el campo de colección existe y es de tipo `keyword`
- _Verificacion pytest:_ `test_index_creates_mapping_with_bm25_text_and_tenant_metadata` — test
  EXISTENTE, **a modificar**

#### Scenario: un terms sobre un campo no mapeado devuelve cero hits SIN excepción

- **GIVEN** un cluster real con un índice creado con el mapping anterior al rename
- **AND** un documento indexado en él
- **WHEN** se ejecuta la consulta con la cláusula de conjunto sobre el campo de colección
- **THEN** la respuesta es exitosa y trae **cero** hits
- **AND** un control con la cláusula sobre el campo VIEJO **sí** encuentra el documento
- _Verificacion pytest:_ `test_a_terms_clause_on_an_unmapped_field_matches_nothing_without_raising`
  (`tests/integration/test_opensearch_adapter.py:407`) — test EXISTENTE (integration).
- _Por qué el control no es decorativo:_ sin él el escenario pasa sobre un índice vacío y no prueba
  nada. Y este escenario asevera el **defecto**, no el arreglo: todo lo demás descansa en que
  OpenSearch conteste 200-con-cero en vez de un error, así que se mide en vez de suponerse. Si
  alguna versión futura empezara a fallar ahí, el `except` que ya existía bastaría y este
  requirement sobraría.

#### Scenario: una consulta léxica contra un índice viejo lanza en vez de contestar vacío

- **GIVEN** el mismo índice, sin haber llamado nunca a la creación idempotente
- **WHEN** se invoca `lexical_search` con un conjunto de colecciones NO vacío
- **THEN** lanza, y el mensaje nombra la remediación
- _Verificacion pytest:_
  `test_lexical_search_on_a_pre_rename_index_raises_instead_of_answering_empty`
  (`tests/integration/test_opensearch_adapter.py:484`) — test EXISTENTE (integration), y
  `test_zero_hits_on_an_unmapped_collection_field_raises_instead_of_looking_empty`
  (`tests/unit/adapters/test_opensearch_stale_index_detection.py:122`) — test EXISTENTE (unit).
- _Por qué la variante unit importa aparte:_ su cliente mockeado **no lanza** — devuelve la
  respuesta vacía tal cual. Un test que hiciera lanzar al cliente estaría ejercitando el camino que
  ya funcionaba.

#### Scenario: cero hits con el mapping sano sigue siendo un resultado vacío normal

- **GIVEN** un índice cuyo mapping declara el campo de colección
- **WHEN** una consulta léxica no matchea ningún documento
- **THEN** devuelve `[]` sin lanzar
- _Verificacion pytest:_ `test_zero_hits_with_a_healthy_mapping_returns_empty_without_raising` (`tests/unit/adapters/test_opensearch_stale_index_detection.py:147`) y
  `test_lexical_search_on_a_current_index_still_answers_empty_quietly` (`tests/integration/test_opensearch_adapter.py:530`) — tests EXISTENTES.
- _Por qué es su propio escenario:_ es el control que impide que el arreglo se coma el caso común.
  Sin él, convertir todo resultado vacío en error pasaría los otros escenarios.

#### Scenario: la verificación no corre cuando el resultado trae hits ni cuando el scope es vacío

- **GIVEN** el adapter con el cliente mockeado
- **WHEN** la consulta devuelve al menos un hit, o el conjunto de colecciones pedido es vacío
- **THEN** el mapping **NO** se consulta
- **AND** la creación del índice **NO** se invoca en ningún caso del camino de lectura
- _Verificacion pytest:_ `test_a_result_with_hits_never_costs_a_mapping_round_trip` (`tests/unit/adapters/test_opensearch_stale_index_detection.py:166`),
  `test_an_empty_collection_scope_is_not_ambiguous_so_it_is_not_checked` (`tests/unit/adapters/test_opensearch_stale_index_detection.py:182`) y
  `test_the_read_path_never_creates_the_index` (`tests/unit/adapters/test_opensearch_stale_index_detection.py:201`) — tests EXISTENTES.
- _Criterio:_ un hit **prueba** el mapping (no puede volver si la cláusula no matcheó), así que el
  cero es el único resultado ambiguo y el único que amerita un viaje extra.

#### Scenario: la traza distingue "el índice no puede responder" de "BM25 no encontró nada"

- **GIVEN** el nodo `lexical_retriever` con el exportador de spans de test
- **WHEN** la rama léxica falla por índice viejo
- **THEN** el span `rag.lexical_search` lleva `rag.lexical_degraded = true` y
  `rag.lexical_degraded_reason` con la familia del fallo
- **AND** cuando la rama léxica simplemente no encuentra nada, el span **no** lleva ninguno de esos
  dos atributos y `rag.hits_count` es 0 igual
- _Verificacion pytest:_ `test_retriever_names_the_cause_when_the_lexical_branch_degrades` y
  `test_retriever_reports_no_degradation_when_bm25_simply_found_nothing` (`tests/unit/observability/test_rag_node_spans.py`) — tests EXISTENTES, **cuerpo modificado** (span `rag.lexical_search`).
- _Por qué son un par:_ lo que se verifica es la DIFERENCIA. Cualquiera de los dos por separado
  pasa con un atributo puesto siempre o nunca.

#### Scenario: la traza publica el tamaño del scope de colecciones

- **GIVEN** el mismo nodo y un sujeto sin ninguna carpeta habilitada
- **WHEN** corren los dos nodos de búsqueda
- **THEN** los spans `rag.retriever` y `rag.lexical_search` llevan `rag.collection_scope_size = 0`
- _Verificacion pytest:_ `test_retriever_publishes_the_collection_scope_size` (`tests/unit/observability/test_rag_node_spans.py`) — test EXISTENTE, **cuerpo modificado** (los dos spans).
- _Criterio:_ es la tercera causa de un conteo léxico en 0, y es la única que no es ni un fallo ni
  una ausencia de match — es un resultado de autorización.

#### Scenario: org A no ve chunks de org B en la busqueda semantica (integration RLS)

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** dos organizaciones: `org-a` y `org-b`, cada una con una colección y 3 chunks embeddeados
- **AND** `set_tenant_guc(conn, org_id="org-a")` ejecutado antes de la query
- **WHEN** se invoca `semantic_search` con el scope de `org-a`
- **THEN** todos los `RetrievedChunk` retornados tienen `chunk_id` perteneciente a `org-a`
- **AND** ningun chunk de `org-b` aparece en el resultado
- _Verificacion pytest:_ `test_rls_isolates_org_a_from_org_b` — test EXISTENTE, **a modificar**.
  (Corregido en PR3 unidad 3.6: este escenario citaba
  `test_semantic_search_rls_org_a_cannot_see_org_b_chunks`, que **no existe en el codigo** — el
  test real vive en `test_pgvector_retrieval.py:468` con el otro nombre. Era un MUST colgado
  preexistente, y lo encontro el grep de cada nombre de test citado contra el codigo, no una
  revision.)

#### Scenario: el filtro de colección excluye chunks de otra colección del mismo org

- **GIVEN** `org-a` con dos colecciones: `col-1` (2 chunks) y `col-2` (2 chunks)
- **AND** GUC seteado para `org-a`
- **WHEN** se invoca `semantic_search` con el scope `[col-1]`
- **THEN** solo se retornan chunks de `col-1`
- **AND** los chunks de `col-2` no aparecen
- _Verificacion pytest:_ `test_semantic_search_filters_by_collection_set` (`tests/integration/test_pgvector_retrieval.py:589`) — test EXISTENTE, reapuntado desde `test_semantic_search_filters_by_project_id`

#### Scenario: la rama léxica aplica el mismo eje de carpeta que la semántica

> **REESCRITO (PR3, unidad 3.6).** La redacción anterior pedía *"chunks indexados de `col-1` en
> sensibilidades `P`, `R` y `C`"* y un scope `{colecciones: [col-1], sensibilidades: [P]}`. Es
> **inconstruible**: `col-1` tiene exactamente UNA sensibilidad, y el documento indexado no lleva
> un campo de sensibilidad (D1). El test `test_lexical_search_applies_sensitivity_filter` **no se
> crea**; se retira nombrado, no en silencio. Lo que sí se exige —y es la misma protección— es que
> la rama léxica reciba y aplique el mismo **conjunto de colecciones**, más el rechazo del
> requirement de arriba.

- **GIVEN** OpenSearch con chunks indexados de las 3 colecciones de un área (una `P`, una `R`, una `C`)
- **AND** un scope que contiene **solo** la colección `P`
- **WHEN** se ejecuta `lexical_search` con los filtros que el nodo construye
- **THEN** ningun hit devuelto pertenece a las colecciones `R` ni `C`
- _Verificacion pytest:_ cubierto por `test_opensearch_emits_terms_for_a_list_valued_filter` (la
  forma del clause) más `test_retriever_passes_the_same_scope_to_both_searches` (que la rama léxica
  recibe el mismo conjunto que la semántica). Un test de integración que siembre las 3 colecciones
  en OpenSearch queda **pendiente con destino**: no agrega una propiedad que estos dos no cubran ya,
  y sin él la rama léxica no es un bypass.

#### Scenario: chunks con embedding NULL quedan excluidos de la busqueda semantica

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** `org-a` con 2 chunks embeddeados y 1 chunk con `embedding = NULL` (pre-B4)
- **AND** GUC seteado para `org-a`
- **WHEN** se invoca `semantic_search` con el scope que cubre esos chunks
- **THEN** retorna a lo sumo 2 chunks (los embeddeados)
- **AND** el chunk con `embedding = NULL` NOT aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_excludes_null_embedding_chunks` — test EXISTENTE, **a modificar**
