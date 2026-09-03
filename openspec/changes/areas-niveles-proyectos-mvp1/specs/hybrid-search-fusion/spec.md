# Delta: hybrid-search-fusion

> **Cambio:** `areas-niveles-proyectos-mvp1`.
> **Delta obligatorio y verificado.** `openspec/specs/hybrid-search-fusion/spec.md` exige en `:74-77`
> que los filtros lleven `project_id` y que a `lexical_search` se le pase
> `filters={"org_id": ..., "project_id": ...}`, y en `:109` que `filters` **NO contenga claves
> adicionales**. `:317` repite el MUST. El docstring del código lo refuerza:
> `rag/nodes/retriever.py:7` declara *"Filters for lexical search contain EXACTLY {org_id,
> project_id} (no extras)"*, y `:80-83` lo implementa. Ese invariante deja de valer: el filtro
> léxico pasa a llevar un conjunto de colecciones y un conjunto de sensibilidades.
> **Supuesto explícito** (`sdd-design` decide la forma concreta): el filtro léxico expresa conjuntos
> (`terms` en el DSL de OpenSearch) en vez de valores escalares, y los chunks indexados llevan su
> sensibilidad. Lo normativo es la propiedad de cada escenario, no el nombre de la clave.

## MODIFIED Requirements

### Requirement: retriever-embeddea-query-y-lanza-busquedas-en-paralelo

El nodo `retriever` MUST leer `state["question"]` y llamar `await embedding_port.embed(question)`
para obtener el vector de la query. Con ese vector, MUST invocar `RetrievalPort.semantic_search`
y `SearchPort.lexical_search` EN PARALELO mediante `asyncio.gather` — MUST NOT secuenciar
las dos llamadas (RED si se hace `await sem(); await lex()` en lugar de `gather`).

Los filtros de ambas llamadas MUST expresar el **mismo** scope: el `org_id` (de `state["org_id"]`),
el **conjunto de colecciones** autorizadas y el **conjunto de sensibilidades** permitidas. Para
`semantic_search`, el `org_id` viaja implicito via el GUC seteado por el router; el conjunto de
colecciones y el de sensibilidades MUST pasarse explicitamente como argumentos. Para
`lexical_search`, MUST pasarse un `filters` que contenga `org_id`, el conjunto de colecciones y el
conjunto de sensibilidades, y **ninguna clave adicional no documentada**. Las dos ramas MUST
recibir scopes equivalentes: si divergen, la rama léxica puede devolver material que la semántica
excluyó, y viceversa.

El nodo MUST retornar un dict con `{"semantic_hits": list[RetrievedChunk], "lexical_hits": list[dict]}`
que actualiza `RAGState` parcialmente (patron LangGraph). MUST NOT retornar el estado
completo; solo los campos que modifica.

El nodo MUST vivir en `rag/nodes/retriever.py` y MUST NOT importar ningun modulo de
`mobeats_kb.infrastructure` (frontera de capas: `rag` > `application` > `ports`; infra
queda fuera). La funcion de fabrica `make_retriever(embedding, retrieval, search)` MUST
retornar una corrutina `async def retriever(state: RAGState) -> dict` que captura los
ports por closure.
(Previously: los filtros eran `{org_id, project_id}` escalares, y el invariante documentado era
que `filters` contenía EXACTAMENTE esas dos claves.)

#### Scenario: retriever embeddea la query y lanza ambas busquedas en paralelo

- **GIVEN** `EmbeddingPort` mockeado que retorna un vector fake de 1024 floats
- **AND** `RetrievalPort` mockeado que retorna una lista vacia de `RetrievedChunk`
- **AND** `SearchPort` mockeado que retorna una lista vacia de dicts
- **AND** `state` con `question="como configurar autenticacion"`, `org_id="org-a"`, `top_k=5`, y un scope de `{colecciones: [col-1], sensibilidades: [P]}`
- **WHEN** `await retriever_node(state)`
- **THEN** `embedding_port.embed` fue llamado exactamente una vez con `"como configurar autenticacion"`
- **AND** `retrieval_port.semantic_search` fue llamado exactamente una vez con el vector retornado y ese scope
- **AND** `search_port.lexical_search` fue llamado exactamente una vez con `filters` conteniendo `org_id="org-a"`, el conjunto `[col-1]` y el conjunto `[P]`
- **AND** el resultado contiene las claves `"semantic_hits"` y `"lexical_hits"`
- _Verificacion pytest:_ `test_retriever_calls_both_searches_in_parallel` — test EXISTENTE, **a modificar**

#### Scenario: retriever pasa el mismo scope a las dos busquedas

- **GIVEN** `state` con `org_id="org-b"`, `top_k=10` y scope `{colecciones: [col-2, col-3], sensibilidades: [R, C]}`
- **AND** mocks para los tres ports
- **WHEN** `await retriever_node(state)`
- **THEN** `retrieval_port.semantic_search` recibe ese mismo conjunto de colecciones, ese mismo conjunto de sensibilidades y `top_k=10`
- **AND** `search_port.lexical_search` recibe un `filters` con `org_id="org-b"` y los dos mismos conjuntos
- **AND** `filters` NO contiene claves adicionales no documentadas
- _Verificacion pytest:_ `test_retriever_passes_same_scope_to_both_searches` — **a crear**, reapuntado desde `test_retriever_passes_multitenant_filters_to_both_searches`

#### Scenario: retriever retorna solo los campos que modifica (actualizacion parcial)

- **GIVEN** un `state` completo con campos preexistentes (`intent`, `answer`, etc.)
- **WHEN** `await retriever_node(state)`
- **THEN** el dict retornado contiene SOLO las claves `"semantic_hits"` y `"lexical_hits"`
- **AND** NOT contiene ni sobreescribe `"intent"`, `"answer"`, `"confidence"` ni otros campos previos
- _Verificacion pytest:_ `test_retriever_returns_partial_state_update` — test EXISTENTE, sin cambios

#### Scenario: nodo retriever no importa infrastructure (frontera de capas)

- **GIVEN** el modulo `mobeats_kb.rag.nodes.retriever`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 — ningun import de `mobeats_kb.infrastructure` aparece en `rag/nodes/retriever.py`
- _Verificacion pytest:_ `test_lint_imports_retriever_does_not_import_infrastructure` — test EXISTENTE, sin cambios

---

### Requirement: aislamiento-multitenant-en-retrieval-hibrido

Ambas busquedas (semantica y lexical) MUST filtrar por `org_id`, por el conjunto de colecciones
autorizadas y por el conjunto de sensibilidades permitidas. Ningun chunk de un tenant diferente, de
una colección fuera del scope, ni de una sensibilidad no otorgada MUST aparecer en `semantic_hits`
ni en `lexical_hits` del nodo `retriever`. Este requisito protege contra fugas de datos entre
organizaciones **y** contra la fuga de clasificación dentro de una misma organización.

Para la busqueda semantica (pgvector): el RLS `tenant_isolation_chunks` filtra por `org_id`
via el GUC `app.current_org_id` (seteado por el router antes de invocar el grafo); la colección y
la sensibilidad se filtran explicitamente en la query SQL. El nodo `retriever` MUST NOT
asumir que el filtro de org esta implicito sin verificar.

Para la busqueda lexical (OpenSearch): el nodo `retriever` MUST pasar el `org_id`, el conjunto de
colecciones y el conjunto de sensibilidades a `lexical_search`, y el adapter MUST incorporarlos
como cláusulas `bool.filter` del query DSL.
(Previously: el MUST era filtrar por `org_id` y `project_id`, sin eje de sensibilidad.)

#### Scenario: org A no ve chunks de org B en la busqueda semantica (integration RLS)

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** dos organizaciones: `org-a` y `org-b`, cada una con una colección y 3 chunks embeddeados
- **AND** `set_tenant_guc(conn, org_id="org-a")` ejecutado antes de la query
- **WHEN** se invoca `semantic_search` con el scope de `org-a`
- **THEN** todos los `RetrievedChunk` retornados tienen `chunk_id` perteneciente a `org-a`
- **AND** ningun chunk de `org-b` aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_rls_org_a_cannot_see_org_b_chunks` — test EXISTENTE, **a modificar**

#### Scenario: el filtro de colección excluye chunks de otra colección del mismo org

- **GIVEN** `org-a` con dos colecciones: `col-1` (2 chunks) y `col-2` (2 chunks)
- **AND** GUC seteado para `org-a`
- **WHEN** se invoca `semantic_search` con `{colecciones: [col-1], sensibilidades: [P,R,C]}`
- **THEN** solo se retornan chunks de `col-1`
- **AND** los chunks de `col-2` no aparecen
- _Verificacion pytest:_ `test_semantic_search_filters_by_collection_set` — **a crear**, reapuntado desde `test_semantic_search_filters_by_project_id`

#### Scenario: la rama léxica aplica el mismo filtro de sensibilidad que la semántica

- **GIVEN** OpenSearch con chunks indexados de `col-1` en sensibilidades `P`, `R` y `C`
- **AND** un scope `{colecciones: [col-1], sensibilidades: [P]}`
- **WHEN** se ejecuta `lexical_search` con los filtros que el nodo construye
- **THEN** ningun hit devuelto tiene sensibilidad `R` ni `C`
- _Verificacion pytest:_ `test_lexical_search_applies_sensitivity_filter` — **a crear**. Sin este escenario la rama léxica es un bypass del eje de sensibilidad.

#### Scenario: chunks con embedding NULL quedan excluidos de la busqueda semantica

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** `org-a` con 2 chunks embeddeados y 1 chunk con `embedding = NULL` (pre-B4)
- **AND** GUC seteado para `org-a`
- **WHEN** se invoca `semantic_search` con el scope que cubre esos chunks
- **THEN** retorna a lo sumo 2 chunks (los embeddeados)
- **AND** el chunk con `embedding = NULL` NOT aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_excludes_null_embedding_chunks` — test EXISTENTE, **a modificar**
