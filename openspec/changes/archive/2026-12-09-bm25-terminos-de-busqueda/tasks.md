# Tasks: bm25-terminos-de-busqueda

Ticket Tekiio #55910. Strict TDD. La rama léxica pasa a su propio nodo, después del analyzer
(opción 2 del orquestador: la semántica sigue solapándose con el analyzer en una primera pregunta).

- [x] 1. RED unit: `search_terms` + guarda (`test_query_analyzer_node.py`), `lexical_query` en `RAGState` (`test_rag_state.py`), nodos de búsqueda separados (`test_retriever_node.py`), topología y orden (`test_build_graph.py`), spans (`test_rag_node_spans.py`, `test_span_nesting.py`, `test_opensearch_took_attribute.py`)
- [x] 2. GREEN: `search_terms` en los dos tools + prompt + guarda determinística (`query_analyzer.py`); `lexical_query` en `RAGState` (sin inicializar en el use case: ausente ⇒ BM25 busca `retrieval_text`)
- [x] 3. GREEN: `make_semantic_retriever` (`retriever.py`), `make_lexical_retriever` con la degradación B8 y sus atributos en `rag.lexical_search` (`lexical_retriever.py`), nodo compuesto `semantic_retrieval` (`retrieval.py`)
- [x] 4. GREEN: topología (`graph.py`): léxica siempre después del analyzer, `reranker` como nodo y única barrera del ruteo; se retira `join_analysis_and_retrieval`
- [ ] 5. Arnés de integración `test_access_matrix_retrieval.py` reapuntado a los dos nodos — editado; su ejecución queda a cargo del job `test:backend` de CI (con `KB_REQUIRE_INTEGRATION=1`, un salteo es un fallo)
- [x] 6. Docs: runbook de drift del índice (atributos en `rag.lexical_search`), diagrama de `estado-actual.md`, actualización en ADR-030
- [x] 7. Gates dirigidos: `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`; pytest de `tests/unit/rag`, `tests/unit/observability`, `tests/unit/adapters`, `tests/unit/use_cases` y los que nombran los símbolos tocados
- [x] 8. Mutación (guarda y topología): pertenencia, validar contra `question`, sin quitar acentos, léxica con `retrieval_text` siempre, escribir `""` sin sobrevivientes, léxica desde `START`, `>=` en el límite, no contar descartados — los 8 mueren
- [x] 9. Spec deltas (`rag-graph`, `hybrid-search-fusion`, `custom-spans-llm-rag`)
- [ ] 10. Suite completa una vez: job `test:backend` + `test:backend:memory` del pipeline de GitLab sobre el commit de esta rama

> **Archivado el 2026-12-09 con las tareas 5 y 10 ABIERTAS**, para destrabar el gate
> `scripts/check-spec-citations.py` del pipeline de dev (dos citas de los specs principales nombraban
> tests que este cambio borró o renombró). La suite completa sigue pendiente en CI.
