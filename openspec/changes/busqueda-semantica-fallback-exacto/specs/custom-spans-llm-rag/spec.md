# Delta: custom-spans-llm-rag

> **Change:** `busqueda-semantica-fallback-exacto`. Aditivo: no contradice ningún MUST existente de
> `spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever` (que exige `rag.hits_count` y prohíbe ids
> y pregunta; un booleano no es ninguna de las dos cosas).

## ADDED Requirements

### Requirement: span-semantico-informa-si-corrio-el-fallback-exacto

`PgVectorRetrievalAdapter.semantic_search` MUST fijar el atributo booleano
`rag.semantic_exact_fallback` sobre el span **actual** (el `rag.semantic_search` que abre el retriever):
`true` si ejecutó la consulta exacta, `false` en caso contrario. El atributo se fija desde el adaptador
con `trace.get_current_span()` (mismo mecanismo que `opensearch.took_ms`), de modo que el puerto
`RetrievalPort` no cambia de firma. MUST NOT llevar ids de colección, de organización ni la pregunta.

#### Scenario: el span refleja si el fallback corrió

- **GIVEN** un span actual y una conexión con resultados guionados
- **WHEN** el resultado con índice es parcial y el scope no está vacío
- **THEN** `rag.semantic_exact_fallback` es `true`
- **WHEN** el resultado con índice es completo, o el scope es vacío
- **THEN** `rag.semantic_exact_fallback` es `false`
- _Verificacion pytest:_ `test_partial_hnsw_result_reruns_exact_query_and_returns_its_rows`,
  `test_full_hnsw_result_does_not_rerun`, `test_empty_scope_returns_empty_without_exact_fallback`
  (`tests/unit/adapters/test_pgvector_exact_fallback.py`)
