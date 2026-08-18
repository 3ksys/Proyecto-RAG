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

El nodo `retriever` MUST leer `state["question"]` y llamar `await embedding_port.embed(question)`
para obtener el vector de la query. Con ese vector, MUST invocar `RetrievalPort.semantic_search`
y `SearchPort.lexical_search` EN PARALELO mediante `asyncio.gather` — MUST NOT secuenciar
las dos llamadas (RED si se hace `await sem(); await lex()` en lugar de `gather`).

Los filtros de ambas llamadas MUST incluir `project_id` (de `state["project_id"]`) y
`org_id` (de `state["org_id"]`). Para `semantic_search`, el `org_id` viaja implicito via
el GUC seteado por el router; `project_id` MUST pasarse explicitamente como argumento.
Para `lexical_search`, MUST pasarse `filters={"org_id": state["org_id"], "project_id": state["project_id"]}`.

El nodo MUST retornar un dict con `{"semantic_hits": list[RetrievedChunk], "lexical_hits": list[dict]}`
que actualiza `RAGState` parcialmente (patron LangGraph). MUST NOT retornar el estado
completo; solo los campos que modifica.

El nodo MUST vivir en `rag/nodes/retriever.py` y MUST NOT importar ningun modulo de
`mobeats_kb.infrastructure` (frontera de capas: `rag` > `application` > `ports`; infra
queda fuera). La funcion de fabrica `make_retriever(embedding, retrieval, search)` MUST
retornar una corrutina `async def retriever(state: RAGState) -> dict` que captura los
ports por closure.

#### Scenario: retriever embeddea la query y lanza ambas busquedas en paralelo

- **GIVEN** `EmbeddingPort` mockeado que retorna un vector fake de 1024 floats
- **AND** `RetrievalPort` mockeado que retorna una lista vacia de `RetrievedChunk`
- **AND** `SearchPort` mockeado que retorna una lista vacia de dicts
- **AND** `state = {"question": "como configurar autenticacion", "project_id": "proj-1", "org_id": "org-a", "top_k": 5}`
- **WHEN** `await retriever_node(state)`
- **THEN** `embedding_port.embed` fue llamado exactamente una vez con `"como configurar autenticacion"`
- **AND** `retrieval_port.semantic_search` fue llamado exactamente una vez con el vector retornado y `project_id="proj-1"`
- **AND** `search_port.lexical_search` fue llamado exactamente una vez con `filters` conteniendo `org_id="org-a"` y `project_id="proj-1"`
- **AND** el resultado contiene las claves `"semantic_hits"` y `"lexical_hits"`
- _Verificacion pytest:_ `test_retriever_calls_both_searches_in_parallel`

#### Scenario: retriever pasa los filtros multi-tenant en ambas busquedas

- **GIVEN** `state` con `org_id="org-b"` y `project_id="proj-2"` y `top_k=10`
- **AND** mocks para los tres ports
- **WHEN** `await retriever_node(state)`
- **THEN** `retrieval_port.semantic_search` recibe `project_id="proj-2"` y `top_k=10`
- **AND** la llamada a `search_port.lexical_search` recibe `filters={"org_id": "org-b", "project_id": "proj-2"}`
- **AND** `filters` NO contiene claves adicionales no documentadas
- _Verificacion pytest:_ `test_retriever_passes_multitenant_filters_to_both_searches`

#### Scenario: retriever retorna solo los campos que modifica (actualizacion parcial)

- **GIVEN** un `state` completo con campos preexistentes (`intent`, `answer`, etc.)
- **WHEN** `await retriever_node(state)`
- **THEN** el dict retornado contiene SOLO las claves `"semantic_hits"` y `"lexical_hits"`
- **AND** NOT contiene ni sobreescribe `"intent"`, `"answer"`, `"confidence"` ni otros campos previos
- _Verificacion pytest:_ `test_retriever_returns_partial_state_update`

#### Scenario: nodo retriever no importa infrastructure (frontera de capas)

- **GIVEN** el modulo `mobeats_kb.rag.nodes.retriever`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 — ningun import de `mobeats_kb.infrastructure` aparece en `rag/nodes/retriever.py`
- _Verificacion pytest:_ `test_lint_imports_retriever_does_not_import_infrastructure` (verificable como parte del gate CI)

---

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

Ambas busquedas (semantica y lexical) MUST filtrar por `org_id` y `project_id`. Ningun
chunk de un tenant diferente MUST aparecer en `semantic_hits` ni en `lexical_hits` del
nodo `retriever`. Este requisito protege contra fugas de datos entre organizaciones.

Para la busqueda semantica (pgvector): el RLS `tenant_isolation_chunks` filtra por `org_id`
via el GUC `app.current_org_id` (seteado por el router antes de invocar el grafo); el
`project_id` se filtra explicitamente en la query SQL. El nodo `retriever` MUST NOT
asumir que el filtro de org esta implicito sin verificar.

Para la busqueda lexical (OpenSearch): el nodo `retriever` MUST pasar
`filters={"org_id": ..., "project_id": ...}` a `lexical_search`. El adapter de B4 ya
incorpora esos filtros como `bool.filter` en el query DSL.

#### Scenario: org A no ve chunks de org B en la busqueda semantica (integration RLS)

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** dos organizaciones: `org-a` y `org-b`, cada una con un proyecto y 3 chunks embeddeados
- **AND** `set_tenant_guc(conn, org_id="org-a")` ejecutado antes de la query
- **WHEN** `await PgVectorRetrievalAdapter(conn).semantic_search(query_vector, project_id="proj-a", top_k=10)`
- **THEN** todos los `RetrievedChunk` retornados tienen `chunk_id` perteneciente a `org-a`
- **AND** ningun chunk de `org-b` aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_rls_org_a_cannot_see_org_b_chunks`

#### Scenario: filtro project_id excluye chunks de otro proyecto del mismo org

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** `org-a` con dos proyectos: `proj-1` (2 chunks) y `proj-2` (2 chunks)
- **AND** GUC seteado para `org-a`
- **WHEN** `await adapter.semantic_search(query_vector, project_id="proj-1", top_k=10)`
- **THEN** solo se retornan chunks cuyo `project_id` es `"proj-1"`
- **AND** los chunks de `proj-2` no aparecen
- _Verificacion pytest:_ `test_semantic_search_filters_by_project_id`

#### Scenario: chunks con embedding NULL quedan excluidos de la busqueda semantica

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** `org-a` con 2 chunks embeddeados y 1 chunk con `embedding = NULL` (pre-B4)
- **AND** GUC seteado para `org-a`
- **WHEN** `await adapter.semantic_search(query_vector, project_id="proj-1", top_k=10)`
- **THEN** retorna a lo sumo 2 chunks (los embeddeados)
- **AND** el chunk con `embedding = NULL` NOT aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_excludes_null_embedding_chunks`

---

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
