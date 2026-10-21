# ADR-028 — RRF (Reciprocal Rank Fusion) para reranking híbrido (AD-004)

| Campo | Valor |
|-------|-------|
| ID | ADR-028 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El retrieval híbrido de B5 combina dos fuentes heterogéneas: búsqueda semántica cosine (pgvector, scores ∈ [0,1]) y búsqueda léxica BM25 (OpenSearch, scores positivos de magnitud variable). Fusionar estas listas requiere un algoritmo que no asuma escala comparable entre los scores de ambas fuentes.

El reranker es el nodo central del pipeline RAG: ordena los chunks antes de pasarlos al generador, por lo que su correctitud y determinismo son críticos para la calidad y reproducibilidad de las respuestas.

## Decisión

- **Reciprocal Rank Fusion puro** (`rag/nodes/reranker.py`): `score(doc) = Σ_listas 1 / (k + rank_doc)`, con `k = 60` y rank base 1 (el primer resultado de cada lista tiene rank=1). Un documento que aparece en ambas listas acumula ambos términos.
- **Sin normalización de scores heterogéneos**: RRF opera sobre la posición ordinal, descartando los scores numéricos originales de pgvector y BM25. Esto lo hace robusto a diferencias de escala.
- **Función estable `rerank(semantic_ids: list[str], lexical_ids: list[str], k=60, top_n=10) -> list[tuple[str, float]]`**: opera sobre listas de IDs ordinales y devuelve `(chunk_id, rrf_score)` ordenado desc, truncado a `top_n`. La reconstrucción de los `RetrievedChunk` (con su `text`/`source_url`/`chunk_index`) ocurre en el NODO (`make_reranker`), NO en `rerank` — así la función de fusión queda pura (sin acoplarse a los objetos de dominio) y permite un swap futuro a cross-encoder (si RAGAS `context_precision < 0.75` lo justifica) sin tocar el nodo que la invoca.
- **RRF sigue descartando el `_score` de OpenSearch**: el adapter de B4 ya lo descartaba y RRF confirma que es correcto (solo necesita el orden ordinal). El único cambio al `OpenSearchSearchAdapter` en B5 F3 fue **aditivo**: exponer `id` por hit (para correlacionar chunks en la fusión) e indexar `source_url` (para poder citar hits lexical-only).
- **Determinismo**: dados los mismos inputs en el mismo orden, `rerank` produce siempre el mismo output. Esto permite tests unitarios determinísticos sin mocks del LLM.

## Consecuencias

- El reranker es puro (sin I/O, sin red, sin SDK) y testeable con fixtures de Python puro.
- k=60 es un valor estándar de la literatura RRF que suaviza el efecto de posición sin sesgar excesivamente hacia el top-1. No requiere tuning inicial.
- Si RAGAS offline reporta `context_precision < 0.75`, el swap a cross-encoder es el próximo paso — la función `rerank()` está diseñada para ese cambio.
  **Actualizado por `evaluacion-de-respuestas`: este disparador quedó SIN INSTRUMENTO.** RAGAS y
  `context_precision` se retiraron; la herramienta que los reemplaza (`mobeats_kb.infrastructure.ops.evaluate_answers`) publica hit@k, MRR y
  recall@k por archivo, que NO son context precision y no tienen umbral (`unmapped`). La decisión
  de AD-004 la toma una persona comparando corridas (`rag-evaluation §thresholds-objetivo-prd-6-1`).
- Los scores RRF resultantes alimentan directamente el cálculo de `confidence` (ADR-029).

## Alternativas descartadas

- **Cross-encoder**: requiere un modelo en infraestructura (descarga HuggingFace o llamada externa), aumenta la latencia y complejidad. Diferido hasta que RAGAS justifique el costo.
- **Fusión por score ponderado**: requiere normalizar las escalas de cosine y BM25 — no hay una normalización canónica y la elección afecta el ranking. RRF evita este problema por completo.
- **Solo búsqueda semántica (sin BM25)**: pierde el recall léxico para términos exactos (nombres propios, IDs de proyecto, términos técnicos).
