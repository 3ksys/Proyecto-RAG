# Tasks: busqueda-semantica-fallback-exacto

Carril Chico: 1 batch. Strict TDD.

- [x] 1. RED unit: `tests/unit/adapters/test_pgvector_exact_fallback.py` (3 tests: parcial -> exacta, completo -> sin rerun, scope vacio -> sin rerun; atributo de span)
- [x] 2. RED integration: `tests/integration/test_pgvector_semantic_exact_fallback.py` (escena HNSW + EXPLAIN de ambos planes + resultado completo tal cual)
- [x] 3. GREEN: `_SQL_SEMANTIC_SEARCH_EXACT` (`ORDER BY (distancia) + 0`) + fallback en `PgVectorRetrievalAdapter.semantic_search` + atributo `rag.semantic_exact_fallback`
- [x] 4. Gates dirigidos: `ruff check`, `ruff format --check`, `mypy` sobre lo tocado, tests de retrieval existentes
- [x] 5. Mutacion (guard): quitar fallback, invertir condicion, quitar guarda de scope vacio, exacta con ORDER BY indexable — los 4 mutantes mueren
- [x] 6. Spec deltas (`semantic-retrieval`, `custom-spans-llm-rag`)
