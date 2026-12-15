# Tasks: bm25-filtro-palabras-de-pedido

Ticket Tekiio #55910. Carril Chico: sin migración, sin capability nueva, sin auth/RLS. Strict TDD.
El LLM de dev desobedece el prompt de forma no determinística ("documentación proyecto Ripio" tres
de tres veces), así que la guarda filtra una lista fija de palabras de pedido. El prompt no cambia.

- [x] 1. RED unit: palabras de pedido filtradas, solo palabras de pedido sin `lexical_query`, filtro con plegado de mayúsculas y acentos (`test_query_analyzer_node.py`); `rag.search_terms.count` y `rag.search_terms.filtered` en el span (`test_rag_node_spans.py`)
- [x] 2. Conflicto conocido: el escenario de acentos usaba `"Documentación técnica API"`, y "Documentación" ahora se filtra; pasa a `"Técnica API"` (test y spec). Ningún otro escenario ni test espera una palabra filtrada en `lexical_query`
- [x] 3. GREEN: `_REQUEST_WORDS` (claves plegadas con `_fold`) y tercer valor `filtered` en `_lexical_query`; pertenencia antes que la lista; atributos `count` y `filtered` en `rag.query_analyzer` (`query_analyzer.py`)
- [x] 4. Mutación (guarda): saltear el chequeo de la lista, comparar sin plegar, `count` siempre 0, intercambiar `filtered` y `dropped` — los 4 mueren con rc=1
- [x] 5. Gates dirigidos: pytest de `tests/unit/rag` y `tests/unit/observability`, `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`, `scripts/check-spec-citations.py`
- [x] 6. Spec deltas (`rag-graph`, `custom-spans-llm-rag`)
- [x] 7. Suite completa una vez: job `test:backend` del pipeline sobre el commit de esta rama
  - Evidencia: el pipeline de GitLab del commit `86cbc4e0` pasó completo, incluido `test:backend`.
  - Validación en dev (2026-12-10), trazas de SigNoz: `6c747858` con `rag.search_terms.filtered=2` y
    `rag.search_terms.count=1`; `926566af` con `rag.search_terms.count=1`. La pregunta "¿Qué
    documentación tenemos del proyecto Ripio?" responde ahora con datos de Ripio.
