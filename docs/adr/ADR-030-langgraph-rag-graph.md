# ADR-030 — LangGraph `StateGraph` para orquestar el pipeline RAG

| Campo | Valor |
|-------|-------|
| ID | ADR-030 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El pipeline RAG de B5 tiene 5 pasos ordenados con lógica condicional: análisis de intent, retrieval híbrido, reranking, generación y validación. El intent determina si se ejecuta el path de query o el de validación. Se evalúa si implementar esta orquestación a mano (async coroutines) o usar un framework de grafos.

La restricción hexagonal es clave: los nodos del grafo viven en `rag/` y NO pueden importar `infrastructure` ni SDKs de vendor (solo ports inyectados). `langgraph` es la excepción explícita — es el framework de orquestación de `rag/`, no un SDK de negocio.

## Decisión

- **`StateGraph(RAGState)` de LangGraph** en `rag/graph.py`: función `build_graph(*, llm, embedding, search, retrieval)` que recibe los 4 ports y devuelve el grafo compilado. Los ports se cierran sobre los nodos (closures) — los nodos nunca importan adapters.
- **`RAGState` TypedDict** (`rag/state.py`): el estado del grafo contiene `question`, `intent`, `filters`, `semantic_chunks`, `lexical_hits`, `reranked_chunks`, `confidence`, `answer`, `sources`, `is_valid`, `issues`.
- **5 nodos**: `query_analyzer` (classifica intent + extrae filtros vía `generate_tool`), `retriever` (búsqueda paralela semántica+léxica), `reranker` (RRF puro, ADR-028), `generator` (respuesta con grounding estricto), `validator` (valida test_case:dict vía `generate_tool`).
- **Conditional edges**: `route_by_intent` (después de `query_analyzer`) decide si el grafo va a `retriever` (intent=query) o directo a `validator` (intent=validate). `route_after_rerank` decide si continuar a `generator` o terminar.
  - *Actualización (`query-latency-baseline`, 2026-10-06):* `route_by_intent` se retiró. `query_analyzer` y el nodo `embedder` corren concurrentes desde `START` y el `retriever` hace join sobre ambos; el ruteo por intent ocurre solo después del reranker (`openspec/specs/rag-graph/spec.md`, `route-functions-son-puras-y-deterministas`).
  - *Actualización (`paralelo-retrieval-y-conteo-fuentes`, 2026-10-07):* embedder, retriever y reranker corren en serie dentro del nodo compuesto `retrieval`, que arranca desde `START` junto a `query_analyzer`, así que el analyzer se solapa con toda la recuperación (LangGraph ejecuta por supersteps: con nodos separados el `retriever` esperaba al analyzer). Las dos ramas hacen join en `join_analysis_and_retrieval`, de donde sale `route_after_rerank` (`openspec/specs/rag-graph/spec.md`, `build-graph-compila-un-grafo-invocable`).
  - *Actualización (`bm25-terminos-de-busqueda`, 2026-12-09):* BM25 busca los términos que extrae el analyzer (`lexical_query`), así que la búsqueda léxica pasó a su propio nodo `lexical_retrieval`, que corre SIEMPRE después de `query_analyzer`. El nodo compuesto se llama ahora `semantic_retrieval` (embedder → búsqueda semántica) y sigue solapándose con el analyzer en una primera pregunta. El `reranker` es un nodo propio detrás de una barrera sobre las dos ramas y es de donde sale `route_after_rerank`; `join_analysis_and_retrieval` se retiró (`openspec/changes/bm25-terminos-de-busqueda/`).
- **Orden de capas corregido (B5 F5)**: `api > application > rag > ports > domain`. El use case `QueryKnowledgeUseCase` (application) consume `build_graph` como herramienta — `application` está POR ENCIMA de `rag`. `rag` depende solo de `ports`.
- **Composition root en `api/routers/query.py`**: los adapters concretos se instancian allí y se pasan como ports a `build_graph`. `rag/` nunca importa `infrastructure`.
- `langgraph` **no** está en `forbidden_modules` del contrato `import-linter` — es el framework de `rag/`, análogo a `sqlalchemy` para `infrastructure/persistence/`.

## Consecuencias

- El grafo es declarativo: el routing condicional está en las edges, no en lógica inline dentro de los nodos.
- Los nodos son funciones puras sobre `RAGState` — testeables unitariamente con `fake_llm` y ports mock.
- `build_graph` puede llamarse una vez al startup y reutilizarse por request (el estado es por invocación, no compartido).
- `langgraph>=1.0,<2.0` pinado en `pyproject.toml`; no va a `forbidden_modules` (es el SDK de `rag/`).

## Alternativas descartadas

- **Orquestación async a mano**: más código boilerplate para el routing condicional; más difícil de visualizar y mantener. LangGraph aporta el patrón de grafo de estados sin vendor lock-in de LLM.
- **LangChain Chains**: las chains de LangChain son menos flexibles para routing condicional y arrastran más dependencias. LangGraph (mismo ecosistema) es más adecuado para grafos con estado.
- **`rag/` importando `application`**: viola el orden de capas — `application` consume `rag`, no al revés. Un import de `application` en `rag/` rompe el contrato `import-linter` de capas.
