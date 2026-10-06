# Tasks: query-latency-baseline

**Carril**: Chico (sin migración, sin capability nueva, sin auth/RLS). Sin `proposal` ni `design`: el
diseño viene resuelto en el brief del orquestador del 2026-10-06 y está fijado en `specs/` (6 deltas).
**Modo TDD estricto**: cada unidad lleva su RED **observado** (fallo por aserción, `rc == 1`) antes del
GREEN. Backend: `uv run pytest <archivos> -m "not memory" --no-cov` desde `apps/backend`.

> **Nota de tamaño — desviación declarada.** Los deltas exceden las 650 palabras del skill: varios
> MODIFIED copian el bloque entero (regla del skill) y hay que nombrar el test de cada escenario.

**Qué es este cambio**: "medir primero" + palancas baratas. Mide: trazas de dev a signoz-dev con un span
por paso. Acelera: el `query_analyzer` (LLM) y el embedding de la pregunta corren concurrentes. **Fuera**: compilar el grafo una vez (los ports
`retrieval`/`source_format_reader` son por request — ver `specs/rag-graph`), streaming, historial,
`top_k`/tamaño de prompt, cachés, valores de prod/aws.

**Fuera de alcance — decidido por el usuario el 2026-10-06: `max_tokens` del `query_analyzer`.** `max_tokens` es solo un
techo: no compra latencia salvo que el modelo efectivamente emita salidas largas (no medido), y agrega un modo de falla
503 nuevo. Se decide después, con el atributo `llm.output_tokens` en SigNoz (tarea 3.3). Se retiraron el delta
`llm-generation`, la validación de `intent` del delta `rag-graph`, y las unidades 1.5–1.8.

**Set dirigido transversal — va en TODA corrida de backend** (`$GUARDS`):
`tests/unit/test_otel_purity.py` y `uv run lint-imports`.

**Docker**: `docker version` (nunca los puertos) antes del clúster 2. Este cambio no agrega tests de
integración; la suite completa sí los corre, con `KB_REQUIRE_INTEGRATION=1`.

**Resoluciones del orquestador (normativas para apply; reportar cualquier contradicción):**
- Fan-out/fan-in: `add_edge(START, "query_analyzer")`, `add_edge(START, "embedder")`,
  `add_edge(["query_analyzer", "embedder"], "retriever")`. Se borra `route_by_intent` y su arista condicional.
- El span del embedding es de nodo (`rag.embedder`), no del adapter.
- Timeout del exporter: constante explícita `10` en `api/telemetry.py`; no se agrega un campo a Settings.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **850 – 1.100** autoradas (tests ~65%) |
| 400-line budget risk | **High** |
| Chained PRs recommended | No |
| Delivery strategy | single-pr, `size:exception` aceptado por el usuario |
| Chain strategy | size-exception |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

### Suggested Work Units

| Unit | Goal | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| A | Export OTLP acotado + perfil dev a signoz-dev | `uv run pytest tests/unit/observability/ tests/unit/test_values_dev_observability.py $GUARDS -m "not memory" --no-cov` | Exporter real contra puerto cerrado + blackhole local (servidor TCP mudo; era `10.255.255.1`, ver corrección RELIABILITY-003) | Revertir `telemetry.py` y `values-dev.yaml` |
| C | Nodo `embedder`, fan-out/fan-in, retriever lee el state | `uv run pytest tests/unit/rag/ $GUARDS -m "not memory" --no-cov` | N/A: ports falsos con `asyncio.Event` | Revertir `graph.py`, `state.py`, `retriever.py`, borrar `embedder.py` |
| D | Spans `rag.embedder`, `rag.semantic_search`, `rag.lexical_search` | `uv run pytest tests/unit/observability/ tests/unit/rag/test_retriever_node.py $GUARDS -m "not memory" --no-cov` | `span_exporter` (SimpleSpanProcessor) | Revertir los `start_as_current_span` nuevos |

**Paralelismo**: un solo escritor, secuencial. A es independiente; C antes de D (el span vive en el nodo nuevo).

---

## Clúster 1 — Apply  *(un batch, 3 unidades; techo ~250k)*

**Unidad A — export resiliente y perfil dev** (`otel-bootstrap`, `signoz-helm-deploy`)
- [x] 1.1 RED `tests/unit/observability/test_configure_otel.py`: `test_configure_otel_creates_exporter_with_explicit_bounded_timeout`
      (env `OTEL_EXPORTER_OTLP_TIMEOUT=999`, kwargs capturados: `timeout == 10`).
- [x] 1.2 RED nuevo `tests/unit/observability/test_otlp_export_resilience.py`: `test_span_emission_does_not_block_with_unreachable_otlp_endpoint`
      (parametrizado: puerto local cerrado y `10.255.255.1:4317`), `test_provider_shutdown_is_bounded_with_unreachable_otlp_endpoint`
      (< 12 s), `test_post_query_answers_normally_with_unreachable_otlp_endpoint` (harness de `/query` con grafo falso; capturar el
      provider espiando `trace.set_tracer_provider` y resetear `_TRACER_PROVIDER` como en `observability/conftest.py`).
      Pin: `test_otlp_exporter_treats_http_endpoint_as_insecure_grpc`. **Si 1.2 nace verde (esperable: el SDK ya no bloquea),
      registrarlo como hallazgo** — refuta la hipótesis de `values-local.yaml:328-333` — y obtener el rojo por mutación en 2.4.
- [x] 1.3 RED nuevo `tests/unit/test_values_dev_observability.py`: `test_values_dev_exports_directly_to_signoz_dev`,
      `test_values_dev_does_not_deploy_collector_or_signoz` (lee el YAML; `api-deployment.yaml` por texto).
- [x] 1.4 GREEN `api/telemetry.py:87` (`timeout=10` explícito; docstring). `values-dev.yaml:261-267`: bloque y comentario
      nuevos (export directo, sin collector). Comentarios rancios: `rag/nodes/retriever.py:124-127` ("OTel is OFF … in dev")
      y docstring de `test_logging_bootstrap.py:343-346`. *Commit*: `feat(observabilidad): dev exporta trazas a signoz-dev con export acotado`

**Unidad C — embedder concurrente** (`rag-graph`, `hybrid-search-fusion`)
- [x] 1.9 RED nuevo `tests/unit/rag/test_embedder_node.py`: `test_embedder_returns_question_embedding_as_partial_update`,
      `test_embedder_propagates_embedding_errors`.
- [x] 1.10 RED `tests/unit/rag/test_build_graph.py`: `test_build_graph_runs_query_analyzer_and_embedder_concurrently`
      (dos `asyncio.Event` cruzados, `wait_for(..., 2)`), `test_build_graph_retriever_waits_for_both_query_analyzer_and_embedder`
      (dos órdenes), `test_build_graph_propagates_the_failing_branch_error`, `test_route_by_intent_is_gone`; cuerpo de
      `test_build_graph_returns_compiled_graph` (conjunto de 8 nodos). Borrar `test_route_by_intent_always_goes_to_retriever_query`/`_validate` (`:23`, `:30`).
- [x] 1.11 RED `test_ragstate_has_all_required_fields` (22 campos); `test_query_use_case_result_never_carries_the_query_embedding`;
      `tests/unit/rag/test_retriever_node.py:115` (`embed` NO se llama; vector del state) y fixtures de los 6 tests del archivo
      con `query_embedding`.
- [x] 1.12 GREEN `rag/nodes/embedder.py` (nuevo), `rag/state.py`, `rag/graph.py:38-50,208-224` (docstrings incluidos),
      `rag/nodes/retriever.py:80-83`, docstring de `query_knowledge.py:22-31`. Los 5 tests de paths existentes MUST pasar sin
      tocar sus aserciones. *Commit*: `perf(rag): el analyzer y el embedding de la pregunta corren en paralelo`

**Unidad D — spans por paso** (`custom-spans-llm-rag`, `auto-instrumentation`)
- [x] 1.13 RED `tests/unit/observability/test_rag_node_spans.py`: `test_embedder_works_without_tracer_provider`,
      `test_retriever_emits_search_spans_parented_and_overlapping` (fakes de 50 ms), `test_lexical_search_span_is_exported_when_lexical_degrades`,
      `test_search_spans_never_carry_a_collection_id`; fixtures de `make_retriever(` (5 usos) con `query_embedding`.
      Cuerpo de `test_rag_pipeline_span_nesting_all_spans_share_trace_id` (`test_span_nesting.py:190`): agregar `rag.embedder`.
- [x] 1.14 GREEN: span `rag.embedder` en el nodo; `rag.semantic_search`/`rag.lexical_search` DENTRO de cada rama del `gather`
      (`retriever.py:101-143`), con `rag.hits_count`. *Commit*: `feat(observabilidad): un span por paso del retrieval`

## Clúster 2 — Gates, suite completa, review y mutación  *(último, contra el código que se embarca)* [docker]

- [x] 2.1 `docker version`; `KB_REQUIRE_INTEGRATION=1`. Gates verbatim del CI: `ruff check`, `ruff format --check`, `mypy`,
      `uv run lint-imports`. Mirar dónde quedó cada `# type: ignore[call-overload]` de `graph.py` tras formatear.
- [x] 2.2 **Suite completa backend UNA vez**, `--no-cov`, partida por lista ordenada de archivos, con `test_xlsx_memory_ceiling.py`,
      `test_json_memory_ceiling.py` y `test_json_time_ceiling.py` aparte, sin pipear (leer el exit code real). Frontend no se toca.
- [x] 2.3 Review: 1 lente (`review-reliability`: concurrencia, orden, determinismo) **antes** de mutar. Corrió 4R: 0 severos,
      12 filas `info`. Ledger espejo en `reviews/ledger.md`; corrección en el clúster 2b.
- [x] 2.4 Mutación (obligatoria en guards): arista condicional analyzer→retriever en vez del join; `embedder` encadenado después del analyzer (el test
      de eventos MUST morir por timeout/aserción, no por sintaxis); retriever llama `embed` además del state; span de búsqueda
      envolviendo el `gather` entero; `timeout` sin pasar; `insecure=False`. Backup re-tomado antes de cada ronda, hash antes y después, revertir con `cp`.
      *Resultado sobre el código final (3a87c11 + test 2219fb9)*: 19 mutantes, 17 muertos por aserción/timeout (rc=1), 2 equivalentes.
      Muertos: grafo secuencial, retriever re-embebe, búsquedas en serie, span envolviendo el `gather`, atributos sensibles en
      `rag.embedder`/`rag.retriever`/spans de búsqueda, sin `timeout=`, `insecure=False`, `instrument_redis` ignorado / default
      invertido / worker en `True`, `query_embedding` en el resultado del use case, `values-dev.yaml` (endpoint al collector,
      `enabled: false`, collector encendido). M5a/M5d (pregunta en `rag.embedder` y `rag.retriever`) **sobrevivieron** a la primera
      ronda: hueco cerrado con `test_no_pipeline_span_carries_the_question_or_a_collection_id` (grafo real, todos los `rag.*`).
      **Equivalentes, aceptados**: arista condicional analyzer→retriever y join partido en dos aristas simples. Analyzer y embedder
      arrancan desde `START` en el mismo superstep de LangGraph y el paso termina solo cuando terminan los dos, así que el retriever
      corre una vez, después de ambos, con o sin la lista del join: hoy no hay diferencia observable. El join en lista solo pasa a
      importar si en el futuro las dos ramas tienen distinta longitud.
- [x] 2.5 `task ci:validate`. Commits convencionales en español, sin atribución de IA. Push, PR y merge son del usuario.
      Verde salvo la cita conocida `openspec/specs/rag-graph/spec.md:259`, que se resuelve al archivar.

## Clúster 2b — Transacción de corrección post-review  *(una; cada commit es un límite de rollback)*

- [x] 2b.1 RELIABILITY-001/002, READABILITY-004/005/006: tipo `Sequence[float]` fijado por test, resultado del use case vs state
      del grafo, excepciones locales en los tests de `tests/unit/rag`, cita por símbolo. *Commit* `c6b16b9`.
- [x] 2b.2 RESILIENCE-002: el worker no instala `RedisInstrumentor` (`instrument_redis=False`). RED observado por aserción.
      *Commit* `f799761`.
- [x] 2b.3 RELIABILITY-003/RESILIENCE-001: blackhole local en vez de `10.255.255.1`; la spec declara el peor caso real del
      apagado (~30 s, join del procesador). Rojo por mutación sin `timeout=`. *Commit* `40238bb`.
- [x] 2b.4 READABILITY-001/002/003: prosa "OTel apagado en dev", `_lexical_or_degrade`, diagrama con `par`. *Commit* `92c9f1d`.
- RISK-001 (export en texto plano a signoz-dev): aceptado por el usuario, solo dev. Sin cambio.

## Clúster 3 — Verificación manual post-deploy (dev)  *(la hace el usuario o el orquestador tras el deploy)*

- [ ] 3.1 Desde el pod del api: conexión TCP a `signoz-dev.mobeats.io:4317` (verificado solo desde una workstation). Si no
      conecta, el api MUST seguir sano (lo garantiza 1.2); abrir el security group antes de dar por medida la línea base.
- [ ] 3.2 En signoz-dev aparece el servicio `mobeats-kb-api` con la traza `rag.pipeline` > (`rag.query_analyzer` ∥ `rag.embedder`)
      > `rag.retriever` > (`rag.semantic_search` ∥ `rag.lexical_search`) > `rag.reranker` > `rag.generator` > `llm.generate`.
      `mobeats-kb-worker` también exporta (ConfigMap compartido) sus spans `arq.job.*`, pero **no** spans Redis: el worker no
      instala `RedisInstrumentor` (corrección RESILIENCE-002). Trazas `redis` de un solo span con `service.name` del worker
      son una regresión.
- [ ] 3.3 Línea base: p50/p95 de cada span sobre ≥ 20 consultas, y la distribución (p50/p99) de `llm.output_tokens` del
      `llm.generate` hijo de `rag.query_analyzer`. **Esta medición decide el ítem fuera de alcance** (`max_tokens` del analyzer):
      solo vale la pena si el analyzer emite salidas largas.

## Para el archive — prosa no normativa (ajuste a mano)

- [ ] 4.1 `openspec/specs/signoz-helm-deploy/spec.md` "DESVIACIÓN CONOCIDA" (`:330-347`) y `values-local.yaml:328-333`: reemplazar
      la hipótesis del CrashLoop por el resultado de 1.2.
- [ ] 4.2 `openspec/specs/rag-graph/spec.md` nota de reconciliación (`:678-680`, `route_by_intent`) y la "Nota de testing"
      (`:57`, "`route_by_intent` y `route_after_rerank` ... DEBEN tener tests": queda colgada al borrar la función); `custom-spans-llm-rag`
      fila "Archivos afectados" si nombra el embed del retriever. Re-grepear citas por línea de los archivos tocados, sin `head`.
