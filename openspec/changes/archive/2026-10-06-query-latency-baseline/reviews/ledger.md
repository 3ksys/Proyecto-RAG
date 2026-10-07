# Ledger congelado — query-latency-baseline

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito por el actor de
> corrección. No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics `sdd/query-latency-baseline/review/*`
> en Engram. Los lineages de este repo nunca pasan de la génesis, y un receipt escrito a mano está
> prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.
> Fuente: el brief del orquestador para la transacción de corrección, contrastado con los commits
> de corrección listados abajo.

- Operación: review 4R posterior al apply y anterior a la mutación (tarea 2.3), sobre el target
  `dev..bd029ee` (`9221aba` solo agrega una fila de métricas).
- Lentes iniciales: **risk, reliability, resilience, readability** — una pasada cada una. El brief no
  registra modelo ni effort de cada lente; no se infieren.
- Hallazgos severos: **cero**. Todas las filas son WARNING/SUGGESTION (`info`).
- Refuter: ninguno. Sin hallazgos severos inferenciales no hay lote que refutar.
- Transacción de corrección: **una**, con los commits listados abajo. Cada commit es un límite de
  rollback independiente.
- Validador acotado del fix-delta: **approve**, 0 filas `SCOPED` (una pasada, Opus, effort `high`,
  sobre `9221aba..3a87c11`).

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RISK-001 | WARNING/SUGGESTION (`info`) | dev exporta trazas en texto plano (gRPC sin TLS) al host público signoz-dev | **aceptado por el usuario** (solo dev); sin cambio de código |
| RELIABILITY-001 | WARNING/SUGGESTION (`info`) | El delta rag-graph tipaba `query_embedding: tuple[float, ...]`; el código es `Sequence[float]` (un `memoryview` sin copia) | fixed (`c6b16b9`: delta a `Sequence[float]` y `test_ragstate_query_embedding_is_a_read_only_float_sequence`; rojo por mutación anotando `tuple[float, ...]`) |
| READABILITY-004 | WARNING/SUGGESTION (`info`) | Mismo desacuerdo de tipo que RELIABILITY-001, visto como legibilidad | fixed (`c6b16b9`, ídem) |
| RELIABILITY-002 | WARNING/SUGGESTION (`info`) | El delta afirmaba que el dict final del grafo era idéntico al del grafo secuencial; ahora también carga `query_embedding` | fixed (`c6b16b9`: lo idéntico es el resultado del use case; el state del grafo además carga el vector. Lo fija `test_query_use_case_result_never_carries_the_query_embedding`, existente) |
| RESILIENCE-001 | WARNING/SUGGESTION (`info`) | La spec prometía apagado ≤ 10 s + 2 s; con más de un lote pendiente llega al join de 30 s del procesador | fixed (`40238bb`: la spec declara el peor caso real, ~30 s, y el grace period default de 30 s de Kubernetes; `test_sdk_caps_the_processor_shutdown_join_at_30_s` lo fija. El SDK 1.42.1 no expone un parámetro público para acotarlo más) |
| RESILIENCE-002 | WARNING/SUGGESTION (`info`) | El polling ocioso de arq en el worker generaba ~2 trazas de un span por segundo hacia el SigNoz compartido | fixed (`f799761`: `configure_otel(..., instrument_redis=False)` en el worker; RED observado por aserción en `test_worker_startup_does_not_instrument_redis`) |
| RELIABILITY-003 | WARNING/SUGGESTION (`info`) | `test_otlp_export_resilience.py` dependía de que `10.255.255.1` descartara paquetes; con un rechazo rápido pasaba vacuo | fixed (`40238bb`: servidor TCP local que acepta y nunca responde, y el test exige que el exporter haya conectado; rojo por mutación quitando `timeout=`: 30,0 s) |
| READABILITY-005 | WARNING/SUGGESTION (`info`) | Dos tests nuevos de `tests/unit/rag` importaban excepciones de infraestructura | fixed (`c6b16b9`: clases locales del test; el delta deja de llamarlas "errores del port") |
| READABILITY-001 | WARNING/SUGGESTION (`info`) | Prosa rancia "OTel apagado en dev" en código y docs | fixed (`92c9f1d`) |
| READABILITY-002 | WARNING/SUGGESTION (`info`) | Referencias a `_safe_lexical` donde el comportamiento citado vive en `_lexical_or_degrade` | fixed (`92c9f1d`) |
| READABILITY-003 | WARNING/SUGGESTION (`info`) | El diagrama de secuencia de `estado-actual.md` mostraba analyzer y embedding en serie | fixed (`92c9f1d`: bloque `par`) |
| READABILITY-006 | WARNING/SUGGESTION (`info`) | Cita por número de línea a `query_knowledge.py:103` en el delta rag-graph | fixed (`c6b16b9`: cita por símbolo, `QueryKnowledgeUseCase.execute`) |

## Mutación de la corrección

- `rag/state.py`: `query_embedding: tuple[float, ...]` → rojo por aserción, revertido con `cp`, hash
  verificado antes y después.
- `api/telemetry.py`: sin `timeout=_OTLP_EXPORT_TIMEOUT_S` → `test_provider_shutdown_is_bounded_...`
  rojo (30,0 s contra 12), revertido con `cp`, hash verificado.

La mutación de la tarea 2.4 corrió contra el código que se embarca: 17 muertos y 2 equivalentes
(M1b/M2, el join de LangGraph), con el razonamiento en `tasks.md` 2.4. Los dos huecos que encontró
(atributos sensibles en `rag.embedder` y `rag.retriever`) se cerraron en `2219fb9` con
`test_no_pipeline_span_carries_the_question_or_a_collection_id`.
Evidencia por unidad de trabajo: Engram `sdd/query-latency-baseline/apply-progress`.
