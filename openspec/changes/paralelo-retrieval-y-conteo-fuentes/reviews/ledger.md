# Ledger congelado — paralelo-retrieval-y-conteo-fuentes

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito por el actor de
> corrección. No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics
> `sdd/paralelo-retrieval-y-conteo-fuentes/review/*` en Engram. Los lineages de este repo nunca pasan
> de la génesis, y un receipt escrito a mano está prohibido. Ningún gate (pre-PR, release) puede
> validar contra este archivo.
> Fuente: el brief del orquestador para la transacción de corrección, contrastado con el commit de
> corrección listado abajo.

- Operación: review posterior al apply y anterior a la mutación (tarea 2.5), carril Chico.
- Lentes iniciales: **reliability** — una pasada, Opus, effort `high`.
- Hallazgos severos: **cero**. La única fila es WARNING (`info`).
- Refuter: ninguno. Sin hallazgos severos inferenciales no hay lote que refutar.
- Transacción de corrección: **una**, de una sola unidad de trabajo (`590b9eb5`), con su propio
  límite de rollback.
- Validador acotado del fix-delta: **no se corrió**. El fix solo toca un fixture de test y agrega
  una aserción (12 líneas); no cambia código de producción. La evidencia es el RED observado de la
  aserción nueva (rc=1, `got {'rag.hits_count': 1}`) antes de tocar el fixture, y el GREEN después.
  Los mutantes B1-B4 de la tarea 2.6 NO re-verifican este fix: mutan `OpenSearchAdapter`, que el
  fake de `test_rag_node_spans.py` nunca llama (corregido tras la observación de verify).

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RELIABILITY-001 | WARNING (`info`) | El escenario "ningún span del pipeline lleva la pregunta ni un id de colección" exige un adapter léxico que fija `opensearch.took_ms`, pero el fake `_lexical` de `_slow_search_ports` nunca lo fijaba: el test citado no podía ejercitar el escenario | fixed (`590b9eb5`: el fake escribe `opensearch.took_ms` como int en el span actual, solo en éxito, igual que `OpenSearchAdapter.lexical_search`; `test_no_pipeline_span_carries_the_question_or_a_collection_id` afirma su presencia en `rag.lexical_search`. RED observado por aserción, rc=1, antes de tocar el fake) |

## Mutación

La mutación de la tarea 2.6 corrió contra el código que se embarca: 8 muertos y 2 equivalentes
(A3, el join de LangGraph; C2, el conteo por `Set` de `source_url`), con el razonamiento en
`tasks.md` 2.6.
Evidencia por unidad de trabajo: Engram `sdd/paralelo-retrieval-y-conteo-fuentes/apply-progress`.
