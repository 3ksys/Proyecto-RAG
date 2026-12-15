# Spec: custom-spans-llm-rag

> **Capability:** `custom-spans-llm-rag`
> **Origen:** `openspec/changes/bloque-7-observabilidad/specs/custom-spans-llm-rag/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-7-observabilidad`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing` (antes de los requirements); `Comportamiento DIFERIDO (fuera del scope de esta capability — explícito)` (DESPUÉS de los requirements)
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Modifico 1**: `span-raiz-rag-pipeline-en-query-router`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/custom-spans-llm-rag/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `query-latency-baseline`** (carril Chico, archivado el 2026-10-06). **Modifico 1**: `span-rag-retriever-emite-hit-counts-y-embed-model` (el retriever ya no embebe). **Agrego 2**: `span-rag-embedder-mide-el-embedding-de-la-pregunta`, `spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever`.
> Delta de origen: `openspec/changes/archive/2026-10-06-query-latency-baseline/specs/custom-spans-llm-rag/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-query-latency-baseline/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/query-latency-baseline/archive-report` (Engram).
>
> **Modificado por `paralelo-retrieval-y-conteo-fuentes`** (carril Chico, archivado el 2026-10-07). **Agrego 1**: `lexical-search-expone-el-took-del-servidor` (`opensearch.took_ms` en `rag.lexical_search`; al final de los requirements, antes de `Comportamiento DIFERIDO`).
> Delta de origen: `openspec/changes/archive/2026-10-07-paralelo-retrieval-y-conteo-fuentes/specs/custom-spans-llm-rag/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-07-paralelo-retrieval-y-conteo-fuentes/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/paralelo-retrieval-y-conteo-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 3**: `span-llm-en-claude-adapter-captura-tokens-model-latency`, `span-rag-generator-anida-span-llm`, `span-raiz-rag-pipeline-en-query-router`. **Agregó 1**: `el-span-del-turno-mide-hilo-streaming-y-desenlace`.
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/custom-spans-llm-rag/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen. Ajustes de archivado: la fila "Tokens en `stream()`" de *Comportamiento DIFERIDO* se marca resuelta y la nota "(los use cases siguen con `ainvoke`)" de `span-rag-query-analyzer-emite-atributos-de-intent` se marca superada (no normativas).
>
> **Modificado por `evaluacion-de-respuestas`** (carril Medio, archivado el 2026-10-21). **Modificó 1**: `span-raiz-rag-pipeline-en-query-router` (solo la justificación de `rag.faithfulness_score` —el script `eval/ragas_eval.py` se retiró; el MUST de no emitir el atributo no cambia— y el título de un escenario).
> Delta de origen: `openspec/changes/archive/2026-10-21-evaluacion-de-respuestas/specs/custom-spans-llm-rag/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-21-evaluacion-de-respuestas/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/evaluacion-de-respuestas/archive-report` (Engram).
> Ajuste de archivado: dos citas por número de línea rancias de `tests/unit/observability/test_pipeline_span.py`, heredadas del spec principal, se re-midieron (`:132` → `:215`, `:253` → `:304`).
>
> **Modificado por `bm25-terminos-de-busqueda`** (carril Medio, archivado el 2026-12-09; Tekiio #55910). **Modificó 3**: `span-rag-retriever-emite-hit-counts-y-embed-model`, `spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever`, `lexical-search-expone-el-took-del-servidor`. **Agregó 1**: `span-query-analyzer-marca-los-terminos-de-busqueda`.
> Delta de origen: `openspec/changes/archive/2026-12-09-bm25-terminos-de-busqueda/specs/custom-spans-llm-rag/spec.md`. Evidencia: review de 1 lente (reliability, 0 severos) registrado en
> `openspec/metrics/sdd-cycle-times.jsonl` (el cambio no tiene carpeta `reviews/`) y `sdd/bm25-terminos-de-busqueda/archive-report` (Engram).
> Archivado con las tareas 5 y 10 abiertas (arnés de integración y suite completa, a cargo del pipeline de CI) para destrabar `check-spec-citations.py`.

| Campo | Valor |
|-------|-------|
| Capability | `custom-spans-llm-rag` |
| Change | `bloque-7-observabilidad` |
| Tarea roadmap | B7.3 (spans custom LLM `model/tokens/latency` + RAG `chunks/faithfulness`) |
| Trazabilidad proposal | §F2 "Spans custom LLM + RAG"; AD-B7-1 (`opentelemetry-api` permitido inline en `rag/`); AD-B7-2 (tres puntos de anclaje no solapados); AD-B7-3 (boundary SDK enforced con test de pureza custom — import-linter NO puede forbidear subpaquetes externos); §PRD §7.2 (tabla de atributos de spans custom); R3 (testabilidad sin provider), R4 (token counts), R6 (`rag.faithfulness_score` null en runtime) |
| Decisiones resueltas | AD-B7-1 (BLOQUEADA — `opentelemetry-api` inline en `rag/` como concern cross-cutting, no-op sin provider, `astream_events` RECHAZADO); AD-B7-2 (BLOQUEADA — tres puntos de anclaje: ClaudeAdapter, nodos inline, span raíz en router); AD-B7-3 (BLOQUEADA — boundary SDK enforced con `tests/unit/test_otel_purity.py` (AST-walk); import-linter sin cambios — subpaquetes externos inválidos en forbidden) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/adapters/llm/claude_adapter.py` (span LLM); `apps/backend/src/mobeats_kb/rag/nodes/query_analyzer.py`; `apps/backend/src/mobeats_kb/rag/nodes/embedder.py` (span `rag.embedder`, agregado por `query-latency-baseline`); `apps/backend/src/mobeats_kb/rag/nodes/retriever.py` (spans `rag.semantic_search`/`rag.lexical_search`); `apps/backend/src/mobeats_kb/rag/nodes/reranker.py`; `apps/backend/src/mobeats_kb/rag/nodes/generator.py`; `apps/backend/src/mobeats_kb/rag/nodes/validator.py` (spans inline); `apps/backend/src/mobeats_kb/api/routers/query.py`; `apps/backend/src/mobeats_kb/api/routers/validate.py` (span raíz `rag.pipeline`); `apps/backend/tests/unit/test_otel_purity.py` (test de pureza custom — nuevo); `apps/backend/tests/unit/observability/` (tests por punto de anclaje) |
| Depende de | **F1** (`otel-bootstrap` + `auto-instrumentation` — el `TracerProvider` debe estar registrado antes de que los spans custom tengan efecto; sin provider los spans son no-op, que es el comportamiento correcto en tests que no usan el fixture); **B5** (pipeline RAG real: nodos + `ClaudeAdapter` ya implementados) |
| Habilita | **F3** (gate E2E: la traza distribuida completa con spans RAG + LLM visible en SigNoz; ADR-036); **B7.4** (OTel frontend — propagación de traza del browser al backend ya tiene la traza del backend completa) |
| Modo testing | **Strict TDD — pytest con `InMemorySpanExporter` + `TracerProvider` de test** — fixture `span_exporter` en `tests/unit/observability/conftest.py`; cada punto de anclaje tiene tests RED→GREEN independientes; los tests existentes de nodos RAG corren SIN el fixture (no-op); sin testcontainers (spans unitarios, no integración) |

---

## Nota de testing

Esta capability produce spans de observabilidad — código transversal que no modifica el contrato funcional del backend. Los tests DEBEN:

- Existir y fallar (RED) antes de que los nodos, el adapter y los routers abran el span correspondiente; la instrumentación los hace pasar (GREEN).
- **Fixture compartido**: `span_exporter` en `tests/unit/observability/conftest.py` arma un `TracerProvider` con `SimpleSpanProcessor` (sync) + `InMemorySpanExporter`. `SimpleSpanProcessor` garantiza que los spans ya estén en `exporter.get_finished_spans()` al salir del `with` — no hay batch delay.
- **Nodos RAG**: instanciar el nodo con mocks de ports; ejecutar `await node(state_mock)`; assertar `exporter.get_finished_spans()` contiene el span correcto con los atributos esperados.
- **Span LLM**: mock de `AsyncAnthropic` devolviendo un `resp` con `usage` fake (tokens conocidos); assertar el span `llm.generate` con atributos exactos.
- **Span `rag.pipeline`**: test de router con `uc.execute` mockeado; assertar `project.id`/`org.id`/`rag.chunks_retrieved`.
- **Pureza hexagonal (test de pureza custom)**: `tests/unit/test_otel_purity.py` — AST-walk sobre los módulos de `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain`; asserta que ninguno importa `opentelemetry.sdk` ni `opentelemetry.exporter` (permitiendo `opentelemetry.trace` / `opentelemetry.context`). Este test corre en CI como parte de la suite Strict TDD. **Por qué NO import-linter**: con `include_external_packages=true`, los contratos `forbidden` de import-linter solo aceptan nombres top-level de paquetes externos — subpaquetes como `opentelemetry.exporter` son inválidos (aborta con error); y forbidear `opentelemetry` completo rompe AD-B7-1 (los nodos necesitan `opentelemetry.trace`). import-linter queda SIN CAMBIOS (sigue cubriendo vendor SDKs top-level: anthropic/sqlalchemy/jose/etc.).
- **Testabilidad sin provider (R3)**: los tests existentes de nodos que NO usan el fixture `span_exporter` deben seguir verdes — sin `TracerProvider`, `start_as_current_span` es no-op, `set_attribute` no lanza.
- Los tests DEBEN correr con `uv run pytest` sin levantar ningún colector real.
- Strict TDD: el test RED canónico es `test_retriever_emits_rag_retriever_span_with_hit_counts` — falla porque `apps/backend/src/mobeats_kb/rag/nodes/retriever.py` aún no abre el span; la instrumentación lo hace pasar.

Runner:
```
uv run pytest tests/unit/observability/ -o addopts="" --cov=mobeats_kb.rag.nodes --cov=mobeats_kb.infrastructure.adapters.llm --cov=mobeats_kb.api.routers --cov-branch --cov-fail-under=80
```

---

## Requirements

### Requirement: span-llm-en-claude-adapter-captura-tokens-model-latency

`apps/backend/src/mobeats_kb/infrastructure/adapters/llm/claude_adapter.py` MUST abrir un span `llm.generate` (y equivalentes para `generate_tool`/`generate_with_usage`/`stream_with_usage`) usando `trace.get_tracer("mobeats_kb.llm.claude")` declarado a nivel módulo. Para los métodos que retornan un valor, el span MUST abrirse COMO CONTEXT MANAGER que envuelve el bloque try/except existente. La estructura correcta es:

```python
with _tracer.start_as_current_span("llm.generate") as span:
    span.set_attribute("llm.model", self._model)
    t0 = time.perf_counter()
    try:
        resp = await self._client.messages.create(...)
        # setear tokens aquí
    except SomeError as exc:
        span.record_exception(exc)
        span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
        raise MappedError(...) from exc
    span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
```

El span MUST setear los siguientes atributos **antes o al momento de cerrarse**, todos del PRD §7.2:

- `llm.model` — string, de `self._model` (seteado al inicio del span, antes del await)
- `llm.input_tokens` — int, de `resp.usage.input_tokens`
- `llm.output_tokens` — int, de `resp.usage.output_tokens`
- `llm.cache_read_input_tokens` — int, de `resp.usage.cache_read_input_tokens` (MUST setearse solo si el campo está presente en `resp.usage`; usar `getattr` defensivo)
- `llm.latency_ms` — float, duración del span en milisegundos (calculada con `time.perf_counter()`, seteada tanto en el path de éxito como en el path de error dentro del except — antes del re-raise — para garantizar emisión en ambos casos)

MUST NOT cambiar la firma de `LLMPort` ni del valor de retorno de `generate()` — el span consume `resp.usage` in-situ antes de descartar el objeto (R4). MUST registrar la excepción en el span (`span.record_exception(exc)`) si `self._client.messages.create` lanza, y luego re-raise con la excepción mapeada (`LLMUnavailableError`/`LLMResponseError`).

**Para `stream_with_usage`** (iterador asíncrono), el span `llm.generate` MUST abrirse con
`start_span` —**no** como span actual— y cerrarse en un `finally` del iterador: un span hecho actual a
través de un `yield` queda adjunto al contexto mientras corre el consumidor y falla al desadjuntarse
si el cierre llega desde otro contexto. El span MUST setear `llm.model`, `llm.input_tokens`,
`llm.output_tokens` y `llm.cache_read_input_tokens` (si presente) del `usage` final del stream,
`llm.latency_ms` hasta el cierre, y `llm.ttft_ms` (float, desde la apertura hasta el primer
fragmento de texto; ausente si no hubo ninguno). Un error a mitad MUST registrarse en el span y
dejarlo con estado de error; un consumidor que abandona la iteración MUST igual cerrar el span.
(Previously: `stream()` usaba `async with self._client.messages.stream(...)`, seteaba sólo
`llm.model` y `llm.latency_ms` y MUST NOT setear tokens — diferido explícito porque ningún hot path
lo usaba.)

#### Scenario: generate() emite span llm.generate con model y tokens correctos

- **GIVEN** el fixture `span_exporter` activo (TracerProvider de test registrado)
- **AND** `AsyncAnthropic` mockeado para resolver con `resp.usage = { input_tokens: 150, output_tokens: 42, cache_read_input_tokens: 30 }` y `resp.content = [Block(type='text', text='ok')]`
- **AND** `self._model = 'claude-sonnet-4-6'`
- **WHEN** `await adapter.generate(system='sys', messages=[...])`
- **THEN** `exporter.get_finished_spans()` contiene exactamente un span con `name == 'llm.generate'`
- **AND** `span.attributes['llm.model'] == 'claude-sonnet-4-6'`
- **AND** `span.attributes['llm.input_tokens'] == 150`
- **AND** `span.attributes['llm.output_tokens'] == 42`
- **AND** `span.attributes['llm.cache_read_input_tokens'] == 30`
- **AND** `span.attributes['llm.latency_ms']` es un float mayor que 0
- _Verificacion pytest:_ `test_generate_emits_llm_span_with_tokens_and_model`

#### Scenario: generate() setea llm.latency_ms incluso si messages.create lanza

- **GIVEN** el fixture `span_exporter` activo
- **AND** `AsyncAnthropic` mockeado para lanzar `anthropic.RateLimitError`
- **WHEN** `await adapter.generate(...)` (capturar la excepción en el test)
- **THEN** el span `llm.generate` está en `get_finished_spans()` (cerrado aunque haya excepción)
- **AND** `span.attributes['llm.latency_ms']` es un float mayor que 0
- **AND** `span.status.status_code` indica error (o `span.events` contiene un evento de excepción)
- _Verificacion pytest:_ `test_generate_emits_latency_even_on_error`

#### Scenario: generate() NO setea cache_read_input_tokens si el campo no viene en usage

- **GIVEN** el fixture `span_exporter` activo
- **AND** `resp.usage` sin el campo `cache_read_input_tokens` (solo `input_tokens`/`output_tokens`)
- **WHEN** `await adapter.generate(...)`
- **THEN** `'llm.cache_read_input_tokens'` NO está en `span.attributes`
- _Verificacion pytest:_ `test_generate_skips_cache_tokens_when_absent`

#### Scenario: generate_tool() emite span llm.generate con los mismos atributos de tokens

- **GIVEN** el fixture `span_exporter` activo
- **AND** `AsyncAnthropic` mockeado para `generate_tool` con `resp.usage = { input_tokens: 200, output_tokens: 10 }` y respuesta de tool call válida
- **WHEN** `await adapter.generate_tool(system='sys', messages=[...], tools=[...])`
- **THEN** el span `llm.generate` tiene `llm.input_tokens == 200`, `llm.output_tokens == 10`, `llm.model` presente
- _Verificacion pytest:_ `test_generate_tool_emits_llm_span_with_tokens`

#### Scenario: generate() sin TracerProvider registrado no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado (sin fixture `span_exporter`)
- **WHEN** `await adapter.generate(system='sys', messages=[...])` (con AsyncAnthropic mockeado)
- **THEN** la función retorna el resultado correctamente sin lanzar excepción
- **AND** `exporter.get_finished_spans()` no aplica (no hay exporter); el test verifica solo que no lanza
- _Verificacion pytest:_ `test_generate_works_without_tracer_provider`

#### Scenario: stream_with_usage() emite tokens, latencia y TTFT

- **GIVEN** el fixture `span_exporter` activo y un stream falso del SDK que tarda 20 ms antes del primer fragmento y termina con `usage = {input_tokens: 300, output_tokens: 50}`
- **WHEN** se consume `adapter.stream_with_usage(...)` completo (Claude y Bedrock, parametrizado)
- **THEN** hay un span `llm.generate` cerrado con `llm.input_tokens == 300`, `llm.output_tokens == 50`, `llm.ttft_ms >= 20` y `llm.latency_ms >= llm.ttft_ms`
- _Verificacion pytest:_ `test_stream_with_usage_emits_llm_span_with_tokens_and_ttft`

#### Scenario: un consumidor que abandona el stream igual cierra el span sin error de contexto

- **GIVEN** el fixture `span_exporter` activo
- **WHEN** el consumidor toma un fragmento y cierra el iterador desde otra tarea
- **THEN** el span `llm.generate` está en `get_finished_spans()` y no se registró ningún error de desadjuntar contexto
- _Verificacion pytest:_ `test_stream_with_usage_span_closes_when_the_consumer_abandons_it`

---

### Requirement: span-rag-query-analyzer-emite-atributos-de-intent

`apps/backend/src/mobeats_kb/rag/nodes/query_analyzer.py` MUST importar `from opentelemetry import trace` y declarar `_tracer = trace.get_tracer(__name__)` a nivel módulo. El cuerpo de la función del nodo MUST abrir un span `rag.query_analyzer` con `with _tracer.start_as_current_span("rag.query_analyzer") as span:` y setear:

- `rag.node` — string literal `"query_analyzer"`
- `rag.intent` — string, de `result["intent"]` (o `state["intent"]` según el delta del nodo)

MUST NOT modificar la firma ni el valor de retorno del nodo (nota superada por `streaming-e-hilo-de-conversacion`, 2026-10-10: el use case de consulta pasa a `astream`; la firma y el retorno del nodo no cambian). El span MUST abrirse DENTRO del cuerpo de la función, no en el factory, para que los spans auto-instrumentados que ocurran dentro aniden correctamente bajo él.

#### Scenario: query_analyzer emite span rag.query_analyzer con rag.intent

- **GIVEN** el fixture `span_exporter` activo
- **AND** el nodo `query_analyzer` instanciado con mocks de ports (LLM mockeado retorna `intent = "query"`)
- **AND** un `RAGState` de entrada válido con `question = "¿Cuál es la política de reembolso?"`
- **WHEN** `await node(state)`
- **THEN** `exporter.get_finished_spans()` contiene un span con `name == 'rag.query_analyzer'`
- **AND** `span.attributes['rag.node'] == 'query_analyzer'`
- **AND** `span.attributes['rag.intent'] == 'query'`
- _Verificacion pytest:_ `test_query_analyzer_emits_rag_query_analyzer_span_with_intent`

#### Scenario: query_analyzer sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **AND** el nodo instanciado con LLM mockeado
- **WHEN** `await node(state)`
- **THEN** el nodo retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_query_analyzer_works_without_tracer_provider`

---

### Requirement: span-rag-retriever-emite-hit-counts-y-embed-model

`apps/backend/src/mobeats_kb/rag/nodes/retriever.py` MUST importar `from opentelemetry import trace` y abrir un span `rag.retriever` DENTRO del cuerpo del nodo semántico (`make_semantic_retriever`). El span MUST setear:

- `rag.node` — string literal `"retriever"`
- `rag.semantic_hits_count` — int, `len(semantic_hits)` tras la búsqueda semántica
- `rag.collection_scope_size` — int, tamaño del conjunto de colecciones del scope
- `rag.embed_model` — string, de `getattr(embedding, "_model", "bge-m3")` o equivalente según cómo el nodo accede al modelo del embedding adapter

Como el span se abre DENTRO del contexto del nodo, el span `rag.semantic_search` (ver `§spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever`) MUST ser su hijo directo, y los spans auto-instrumentados de SQLAlchemy (búsqueda vectorial) MUST descender de `rag.retriever`. `rag.retriever` MUST NOT llevar `rag.lexical_hits_count` ni los atributos `rag.lexical_degraded*`: la rama léxica es otro nodo y su span propio es `rag.lexical_search` — la jerarquía de los auto-instrumentados se verifica en el test de integración de F1 (§6.3 del design), no en el unit test de esta capability. El retriever MUST NOT emitir el span del embedding: ese paso ocurre antes, en el nodo `embedder`.

(Previously, `bm25-terminos-de-busqueda`: el nodo corría las dos búsquedas, `rag.retriever` llevaba
`rag.lexical_hits_count` y los dos spans de búsqueda eran sus hijos.)

(Previously: el escenario feliz mockeaba el embedding adapter para devolver el vector, porque el
retriever embebía la pregunta; los auto-instrumentados "anidaban bajo" `rag.retriever` sin spans de
búsqueda intermedios.)

#### Scenario: retriever emite span rag.retriever con hit counts correctos

- **GIVEN** el fixture `span_exporter` activo
- **AND** los nodos semántico y léxico instanciados con mocks: semantic search devuelve 5 chunks; lexical search devuelve 3 chunks
- **AND** un `RAGState` válido con `question = "¿Cómo configuro el SSO?"` y `query_embedding` ya calculado
- **WHEN** `await node(state)`
- **THEN** el span `rag.retriever` está en `get_finished_spans()`
- **AND** `span.attributes['rag.semantic_hits_count'] == 5`
- **AND** `'rag.lexical_hits_count' not in span.attributes`, y el span `rag.lexical_search` lleva `rag.node == "lexical_retriever"` y `rag.hits_count == 3`
- **AND** `span.attributes['rag.embed_model']` es un string no vacío
- _Verificacion pytest:_ `test_retriever_emits_rag_retriever_span_with_hit_counts` — test EXISTENTE, **cuerpo modificado** (dos nodos)

#### Scenario: retriever sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **AND** el nodo con mocks de búsqueda
- **WHEN** `await node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_retriever_works_without_tracer_provider`

---

### Requirement: span-rag-reranker-emite-rrf-k-y-fused-count

`apps/backend/src/mobeats_kb/rag/nodes/reranker.py` MUST importar `from opentelemetry import trace` y abrir un span `rag.reranker` DENTRO del cuerpo del nodo. El span MUST setear:

- `rag.node` — string literal `"reranker"`
- `rag.rrf_k` — int, la constante `_K = 60` (Reciprocal Rank Fusion k, fija en el nodo)
- `rag.fused_unique_count` — int, `len(reranked_chunks)` tras el reranking
- `rag.confidence` — float, el valor de `confidence` calculado por el nodo

**CRITICAL (W9 — early-return)**: el nodo retorna temprano cuando no hay ranked results (`return {"reranked_chunks": [], "confidence": 0.0}`). Los atributos `rag.fused_unique_count` (= 0) y `rag.confidence` (= 0.0) MUST setearse DENTRO del `with` ANTES del early-return — el path sin resultados DEBE emitir atributos igualmente.

#### Scenario: reranker emite span rag.reranker con rrf_k=60 y fused_count

- **GIVEN** el fixture `span_exporter` activo
- **AND** el nodo `reranker` instanciado con mocks: state con `semantic_hits` (4 chunks) + `lexical_hits` (3 chunks) — 2 solapados → 5 únicos tras fusión
- **WHEN** `await node(state)`
- **THEN** el span `rag.reranker` está en `get_finished_spans()`
- **AND** `span.attributes['rag.rrf_k'] == 60`
- **AND** `span.attributes['rag.fused_unique_count'] == 5`
- **AND** `span.attributes['rag.confidence']` es un float entre 0.0 y 1.0
- _Verificacion pytest:_ `test_reranker_emits_rag_reranker_span_with_rrf_and_confidence`

#### Scenario: reranker sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **WHEN** `await node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_reranker_works_without_tracer_provider`

---

### Requirement: span-rag-generator-anida-span-llm

`apps/backend/src/mobeats_kb/rag/nodes/generator.py` MUST importar `from opentelemetry import trace` y abrir un span `rag.generator` DENTRO del cuerpo del nodo. El span MUST setear:

- `rag.node` — string literal `"generator"`

El span `llm.generate` del adaptador (requirement anterior) MUST anidar como hijo bajo el span `rag.generator`, dado que el nodo invoca `llm.stream_with_usage(...)` y lo consume dentro del `with _tracer.start_as_current_span("rag.generator")` — el span del adaptador toma como padre el span actual al abrirse, aunque él mismo no se haga actual. Esta anidación se verifica en el test de integración E2E (gate F3), no en el unit test de esta capability; el unit test solo verifica que el span `rag.generator` se emite.

MUST NOT cambiar la firma ni el retorno del nodo.
(Previously: la anidación se justificaba con "el nodo llama `await llm.generate(...)`".)

#### Scenario: generator emite span rag.generator con rag.node

- **GIVEN** el fixture `span_exporter` activo
- **AND** el nodo `generator` instanciado con LLM mockeado (entrega texto fake)
- **AND** un `RAGState` con `reranked_chunks` y `question`
- **WHEN** `await node(state)`
- **THEN** el span `rag.generator` está en `get_finished_spans()`
- **AND** `span.attributes['rag.node'] == 'generator'`
- _Verificacion pytest:_ `test_generator_emits_rag_generator_span`

#### Scenario: el span del LLM es hijo de rag.generator

- **GIVEN** el fixture `span_exporter` activo y un adaptador falso que abre su span con `start_span`
- **WHEN** `await node(state)`
- **THEN** el `parent` del span `llm.generate` es el span `rag.generator`
- _Verificacion pytest:_ `test_llm_span_opened_with_start_span_nests_under_rag_generator`

#### Scenario: generator sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **AND** LLM mockeado
- **WHEN** `await node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_generator_works_without_tracer_provider`

---

### Requirement: span-rag-validator-emite-is-valid-e-issues-count

`apps/backend/src/mobeats_kb/rag/nodes/validator.py` MUST importar `from opentelemetry import trace` y abrir un span `rag.validator` DENTRO del cuerpo del nodo. El span MUST setear:

- `rag.node` — string literal `"validator"`
- `rag.is_valid` — bool, de `result.get("is_valid")` — MUST setearse solo si el valor no es `None` (OTel no acepta `set_attribute(key, None)`)
- `rag.issues_count` — int, `len(issues)` donde `issues` es la lista de issues retornada por el nodo

**CRITICAL (W9 — early-return)**: el nodo tiene paths de early-return. Los atributos `rag.is_valid` y `rag.issues_count` MUST setearse DENTRO del `with` ANTES de cualquier early-return — todos los paths de salida deben emitir los atributos disponibles en ese punto.

#### Scenario: validator emite span rag.validator con is_valid=True y issues_count=0

- **GIVEN** el fixture `span_exporter` activo
- **AND** el nodo `validator` instanciado con LLM mockeado devolviendo validación positiva (`is_valid=True`, `issues=[]`)
- **AND** un `RAGState` con `answer` generada y `reranked_chunks`
- **WHEN** `await node(state)`
- **THEN** el span `rag.validator` está en `get_finished_spans()`
- **AND** `span.attributes['rag.is_valid'] == True`
- **AND** `span.attributes['rag.issues_count'] == 0`
- _Verificacion pytest:_ `test_validator_emits_rag_validator_span_valid_no_issues`

#### Scenario: validator emite is_valid=False e issues_count > 0 cuando hay problemas

- **GIVEN** el fixture `span_exporter` activo
- **AND** LLM mockeado devolviendo validación negativa (`is_valid=False`, `issues=["hallucination detected", "source missing"]`)
- **WHEN** `await node(state)`
- **THEN** `span.attributes['rag.is_valid'] == False`
- **AND** `span.attributes['rag.issues_count'] == 2`
- _Verificacion pytest:_ `test_validator_emits_rag_validator_span_invalid_with_issues`

#### Scenario: validator NO setea rag.is_valid si el resultado retorna None

- **GIVEN** el fixture `span_exporter` activo
- **AND** el nodo retornando `is_valid=None` en el delta (estado transitorio)
- **WHEN** `await node(state)`
- **THEN** `'rag.is_valid'` NO está en `span.attributes` (evitar `set_attribute(key, None)`)
- _Verificacion pytest:_ `test_validator_skips_is_valid_when_none`

#### Scenario: validator sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **WHEN** `await node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_validator_works_without_tracer_provider`

---

### Requirement: span-raiz-rag-pipeline-en-query-router

El orquestador de turno compartido por `POST /query` y `POST /query/stream`
(`query-answering §router-composition-root-set-tenant-guc-antes-de-retrieval`) MUST importar
`from opentelemetry import trace` y declarar `_tracer = trace.get_tracer("mobeats_kb.rag.pipeline")`
a nivel módulo, y MUST abrir **un** span `rag.pipeline` por turno que cubra desde la autorización del
turno hasta el fin de la escritura (T2) o la falla terminal, incluida la ejecución del pipeline. El
span MUST cerrarse aunque el cliente se haya desconectado. El span MUST setear:

- `scope.kind` — string, `'general'` o `'selection'`, del **alcance que rige esta pregunta**: el que
  devolvió `require_scope()` para una consulta nueva, o el persistido para una repregunta
- `scope.area_ids` — **lista de strings**, ordenada y sin repetidos, con el `area_id` de las entradas
  **disponibles** del alcance que rige, **sólo cuando es una selección**. En modo General el atributo
  **MUST NOT emitirse** (no se setea en `None` ni como lista vacía). Reemplaza a `scope.area_id`, que
  MUST NOT emitirse más
- `scope.entry_count` — int, cantidad de entradas de la selección; sólo cuando es una selección
- `scope.reauthorized` — bool, `true` en una repregunta (el alcance se re-autorizó), `false` en una
  consulta nueva
- `scope.unavailable_count` — int, carpetas explícitas más áreas completas no disponibles, **sólo
  cuando es mayor que 0**
- `scope.revoked` — bool `true`, **sólo** cuando la repregunta se rechaza porque no queda ninguna
  parte disponible; en ese caso el span MUST quedar con estado de error
- `org.id` — string, de `claims.org_id` (NEVER del body — invariante de seguridad existente)
- `rag.chunks_retrieved` — int, `len(result.get("sources", []))` tras la ejecución del use case
- `rag.retrieval_latency_ms` — float, duración de la ejecución del pipeline (`execute` o el consumo
  de `stream` hasta `Completed`) en milisegundos, medida con `time.perf_counter()`
- `rag.faithfulness_score` — **DIFERIDO: NO se setea en runtime** (la faithfulness solo se mide
  offline, juzgada por un LLM en la herramienta de operador `mobeats_kb.infrastructure.ops.evaluate_answers`
  —`rag-evaluation §metricas-juzgadas-por-llm-opcionales`—, que no corre en ningún camino de request;
  el atributo no se emite — `set_attribute(key, None)` es inválido en OTel — hasta que exista scoring
  en runtime; documentado en ADR-036 + "Known limitations" del CHANGELOG)

**Ningún atributo del span MUST llevar un identificador de colección** —ni de la selección ni de
`source_collection_ids`— **ni `owner_user_id`**: los spans salen del servidor, y D7 prohíbe que esos
ids salgan. Las entradas se describen por `area_id` y por contadores.

**`project.id` MUST NOT emitirse en el span de `/query` ni de `/query/stream`.** Un área completa
abarca N colecciones, así que no existe un identificador de colección único que el atributo pueda
nombrar sin elegir arbitrariamente uno de N. El atributo se **retira**, no se rellena con un valor
elegido: emitirlo con una colección cualquiera produciría telemetría falsa que ninguna suite puede
detectar. El precedente de emisión-ausente ya está fijado en este mismo requirement por
`rag.faithfulness_score`.

**El invariante de procedencia se conserva, con su fuente actualizada.** Los atributos `scope.*` MUST
salir del alcance **autorizado** —resuelto contra la base— y
**NEVER de un claim del token** ni del alcance que el cliente envía en una repregunta (que se ignora,
`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`). El atributo debe reflejar
lo que se usó para recuperar, y ya pasó por la autorización.
(Previously, `evaluacion-de-respuestas`: la justificación de `rag.faithfulness_score` decía "RAGAS es
offline-only en `eval/ragas_eval.py`", script retirado; el MUST no cambió.)
(Previously, `streaming-e-hilo-de-conversacion`: el span lo abría el handler `query_knowledge_base`
alrededor del bloque que incluía `await uc.execute(...)`, y `rag.retrieval_latency_ms` era la
duración de `uc.execute()`.)
(Previously: `scope.kind` era `'area'` o `'general'` y `scope.area_id` era un **string** con el único
área, ambos del `AuthorizedScope` del body; no existían los contadores. Antes: `project.id` — string,
de `body.project_id`.)

**El handler `validate_knowledge_base` de `api/routers/validate.py` NO cambia**: su body conserva
`project_id`, así que su span `rag.pipeline` MUST seguir seteando `project.id` desde `body.project_id`
y `org.id` desde `claims.org_id`. La cláusula del atributo de identidad es **por handler**, no global.

**Esta capacidad MUST NOT cambiar el contrato del endpoint `/query` por su cuenta: agregar,
renombrar o quitar spans y atributos es aditivo y no autoriza a tocar el schema de request/response.**
El contrato de `/query` lo fijan `api-endpoints §post-query` y `query-answering
§contrato-completo-post-query-json-schema`, y cuando **esos** requirements lo cambian, esta capacidad
**MUST seguirlos**, no bloquearlos. (Previously: *"MUST NOT cambiar el
contrato del endpoint `/query` (schema de request/response congelado — B7 es aditivo)"*, redactado sin
sujeto explícito y por lo tanto legible como un freeze permanente del endpoint que nunca fue su
intención: el contrato ya cambió después de B7 —`conversation_id`, `message_id`,
`retrieval_agreement`— sin que esta cláusula lo objetara.)

El span `rag.pipeline` MUST quedar como hijo del span HTTP de FastAPI del request que originó el turno
(padre automático por propagación de contexto), también cuando la generación sigue después de que esa
respuesta HTTP terminó.

#### Scenario: query_knowledge_base emite span rag.pipeline con la selección y org.id

- **GIVEN** el fixture `span_exporter` activo
- **AND** el orquestador con el use case mockeado para retornar `{ "sources": [s1, s2, s3], "answer": "resp", "confidence": 0.9, "is_valid": True }`
- **AND** una consulta nueva con el alcance autorizado `[area-def:{C}, area-abc:toda]` y
  `claims.org_id = 'org-xyz'`
- **WHEN** se ejecuta el turno por `/query`
- **THEN** el span `rag.pipeline` está en `get_finished_spans()`
- **AND** `span.attributes['scope.kind'] == 'selection'`
- **AND** `span.attributes['scope.area_ids'] == ('area-abc', 'area-def')` — ordenada, no en el orden
  de las entradas
- **AND** `span.attributes['scope.entry_count'] == 2` y `span.attributes['scope.reauthorized'] is False`
- **AND** `'scope.area_id'` y `'scope.unavailable_count'` NO están en `span.attributes`
- **AND** `span.attributes['org.id'] == 'org-xyz'`
- **AND** `span.attributes['rag.chunks_retrieved'] == 3`
- **AND** `span.attributes['rag.retrieval_latency_ms']` es un float mayor o igual que 0
- **AND** `'project.id'` NO está en `span.attributes`
- _Verificación pytest:_ `test_query_router_emits_rag_pipeline_span_with_scope_and_org` — test
  EXISTENTE (`tests/unit/observability/test_pipeline_span.py:215`), **cuerpo modificado** (se invoca
  el orquestador)

#### Scenario: ningún atributo del span lleva un id de colección

- **GIVEN** el fixture `span_exporter` activo y un alcance autorizado cuyas carpetas resuelven a
  colecciones de ids conocidos
- **WHEN** se ejecuta el turno
- **THEN** ningún valor de ningún atributo del span `rag.pipeline` contiene uno de esos ids
- _Verificación pytest:_ `test_query_router_span_never_carries_a_collection_id`
  (`tests/unit/observability/test_pipeline_span.py`)

#### Scenario: una repregunta degradada emite sólo las entradas disponibles

- **GIVEN** una repregunta cuyo alcance persistido es `[area-abc:toda, area-def:{C}]` y cuyo usuario
  perdió `area-abc` entera
- **WHEN** se ejecuta el turno
- **THEN** `span.attributes['scope.area_ids'] == ('area-def',)`, `scope.reauthorized` es `True` y
  `span.attributes['scope.unavailable_count'] == 1`
- _Verificación pytest:_ `test_query_router_span_emits_only_the_available_entries_on_a_degraded_follow_up`

#### Scenario: un rechazo por revocación marca el span

- **GIVEN** una repregunta cuyo alcance persistido no conserva ninguna parte disponible
- **WHEN** se ejecuta el turno y el handler responde el 403 de revocación
- **THEN** el span `rag.pipeline` lleva `scope.revoked == True` y estado de error
- _Verificación pytest:_ `test_query_router_span_marks_a_scope_revocation`

#### Scenario: en modo General el span no emite scope.area_ids, y tampoco lo emite en None

Control del anterior. El SDK de OTel NO lanza ante un `None`: loguea `Invalid type NoneType for
attribute` y **descarta** el atributo, así que `'scope.area_ids' NOT IN span.attributes` es verdadero
**con la guarda y sin ella** y una verificación escrita contra los atributos NO PUEDE FALLAR. Por eso
lo normativo acá es la **llamada**: `set_attribute` MUST NOT invocarse con las claves
`scope.area_ids`, `scope.entry_count` ni `scope.area_id` en modo General.

- **GIVEN** el fixture `span_exporter` activo y el use case mockeado con resultado válido
- **AND** un alcance autorizado General
- **WHEN** se ejecuta el turno
- **THEN** `span.attributes['scope.kind'] == 'general'`
- **AND** `set_attribute` NO fue invocado con las claves `'scope.area_ids'`, `'scope.entry_count'` ni `'scope.area_id'` (ésta es la aserción que discrimina; la de abajo no)
- **AND** `'scope.area_ids'` NO está en `span.attributes` — se conserva como documentación de la forma observable, NO como guarda: es verdadera con la implementación correcta y con la incorrecta
- **AND** el turno terminó sin lanzar excepción
- _Verificación pytest:_ `test_query_router_omits_scope_area_ids_in_general_mode` (`tests/unit/observability/test_pipeline_span.py:304`)

#### Scenario: rag.faithfulness_score NO se setea en el span (diferido, faithfulness solo offline)

- **GIVEN** el fixture `span_exporter` activo
- **AND** el use case mockeado con resultado válido
- **WHEN** se ejecuta el turno
- **THEN** `'rag.faithfulness_score'` NO está en `span.attributes`
- _Verificacion pytest:_ `test_query_router_does_not_emit_faithfulness_score` — test EXISTENTE, sin cambios

#### Scenario: span rag.pipeline también se emite en validate.py, y ahí project.id NO cambia

`POST /validate/test-case` no está en el alcance de este cambio, su body sigue teniendo `project_id`,
y su span sigue emitiendo `project.id`.

- **GIVEN** el fixture `span_exporter` activo
- **AND** `apps/backend/src/mobeats_kb/api/routers/validate.py` con el mismo patrón de span `rag.pipeline`
- **AND** el handler de validate con `uc.execute` mockeado
- **WHEN** `await validate_knowledge_base(body, claims, ...)`
- **THEN** el span `rag.pipeline` está en `get_finished_spans()`
- **AND** `span.attributes['project.id']` y `span.attributes['org.id']` presentes
- **AND** `span.attributes['project.id']` es el `body.project_id` enviado
- _Verificacion pytest:_ `test_validate_router_emits_rag_pipeline_span` — test EXISTENTE, sin cambios

#### Scenario: rag.pipeline sin TracerProvider registrado no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **AND** el use case mockeado
- **WHEN** se ejecuta el turno por `/query`
- **THEN** retorna `QueryResponse` válido sin lanzar excepción
- _Verificacion pytest:_ `test_query_router_works_without_tracer_provider` — test EXISTENTE, sin cambios

#### Scenario: el span se cierra aunque el cliente del stream se desconecte

- **GIVEN** el fixture `span_exporter` activo y un LLM falso con compuerta
- **WHEN** el cliente de `/query/stream` se desconecta tras el primer `delta` y luego se libera la compuerta
- **THEN** al terminar T2 hay exactamente un span `rag.pipeline` cerrado para ese turno
- _Verificación pytest (integración):_ `test_rag_pipeline_span_closes_after_a_client_disconnect`

### Requirement: pureza-hexagonal-test-otel-purity-custom

El boundary del SDK de OTel se enforce con un **test de pureza custom**, NO con import-linter. Por qué import-linter NO sirve: con `include_external_packages=true`, los contratos `forbidden` de import-linter solo aceptan nombres top-level de paquetes externos, no subpaquetes (verificado empíricamente: `uv run lint-imports` aborta con "Invalid forbidden module opentelemetry.exporter: subpackages of external packages are not valid"). Y forbidear el top-level `opentelemetry` completo rompe AD-B7-1, que necesita `opentelemetry.trace` en `rag/`. No existe ninguna config forbidden que bloquee el SDK y permita la api a la vez. **import-linter queda SIN CAMBIOS** (sigue cubriendo los vendor SDKs top-level: anthropic/sqlalchemy/jose/etc.).

MUST existir `apps/backend/tests/unit/test_otel_purity.py` que:
- Recorre los imports (AST-walk) de los módulos de `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain`
- Asserta que ninguno importa `opentelemetry.sdk` ni `opentelemetry.exporter`
- Permite `opentelemetry.trace` y `opentelemetry.context` (requeridos por AD-B7-1)
- Corre con `uv run pytest tests/unit/test_otel_purity.py` como parte de la suite Strict TDD en CI

#### Scenario: test_otel_purity pasa con los nodos instrumentados con opentelemetry.trace

- **GIVEN** `apps/backend/src/mobeats_kb/rag/nodes/*.py` importando solo `from opentelemetry import trace`
- **AND** `apps/backend/src/mobeats_kb/api/telemetry.py` importando `opentelemetry.sdk.*` y `opentelemetry.exporter.*` (fuera del scope del AST-walk — `api/` no forma parte del contrato puro)
- **WHEN** `uv run pytest tests/unit/test_otel_purity.py`
- **THEN** el test PASA — ningún módulo puro contiene `opentelemetry.sdk` ni `opentelemetry.exporter`
- _Verificacion pytest:_ `TestOtelPurity::test_rag_layers_do_not_import_otel_sdk` (`test_otel_purity.py:89`) — reapuntado desde test_otel_purity_rag_nodes_do_not_import_sdk, nombre retirado

#### Scenario: test_otel_purity FALLA si un nodo rag importa opentelemetry.sdk (red de seguridad)

- **GIVEN** un nodo `apps/backend/src/mobeats_kb/rag/nodes/retriever.py` con `import opentelemetry.sdk.trace` (plantado para el test adversarial)
- **WHEN** `uv run pytest tests/unit/test_otel_purity.py`
- **THEN** el test FALLA con AssertionError indicando el módulo y el import prohibido
- _Verificacion:_ test adversarial documentado en tasks (manual o fixture temporal — NO commitear el import prohibido)

#### Scenario: opentelemetry.trace en rag/ NO es bloqueado por test_otel_purity

- **GIVEN** `apps/backend/src/mobeats_kb/rag/nodes/*.py` con `from opentelemetry import trace` (el import real de la instrumentación)
- **WHEN** `uv run pytest tests/unit/test_otel_purity.py`
- **THEN** el test PASA — `opentelemetry.trace` está en la lista de permitidos; solo `opentelemetry.sdk` y `opentelemetry.exporter` están en la lista de prohibidos
- _Verificacion pytest:_ incluido en `TestOtelPurity::test_rag_layers_otel_trace_is_allowed` (`test_otel_purity.py:106`) — reapuntado desde test_otel_purity_rag_nodes_do_not_import_sdk, nombre retirado

#### Scenario: lint-imports sigue reportando contratos existentes KEPT sin cambios

- **GIVEN** `apps/backend/pyproject.toml` sin modificaciones en los forbidden_modules de import-linter (contratos top-level anthropic/sqlalchemy/jose/etc. inalterados)
- **WHEN** `uv run lint-imports`
- **THEN** exit code 0
- **AND** todos los contratos existentes reportan estado `KEPT`
- _Verificacion CI:_ gate F2 como comando CI separado de `test_otel_purity`

---

### Requirement: ruteo-condicional-generator-vs-validator-exclusivo

El grafo RAG (`graph.py`, función `route_after_rerank`) rutea exclusivamente: un turno con intent
`query` activa el nodo `generator` y NO el nodo `validator`; una request `/validate` activa el nodo
`validator` y NO el nodo `generator`; un turno con intent `inventory` e inventario habilitado activa
`client_inventory` y NI `generator` NI `validator`. Los spans emitidos DEBEN reflejar esta
exclusividad — un span `rag.generator` y un span `rag.validator` nunca deben coexistir en la misma
traza, y un span `rag.client_inventory` nunca debe coexistir con ninguno de los dos.

(Previously, `inventario-documentos-por-cliente`: la exclusividad se enunciaba por endpoint —"una
request `/query` activa el nodo `generator`"— y no existía `client_inventory`.)

#### Scenario: una request /query produce span rag.generator y NO span rag.validator

- **GIVEN** el fixture `span_exporter` activo
- **AND** el pipeline RAG completo instanciado con mocks (LLM mockeado, chunks fake)
- **AND** un `RAGState` de entrada con `intent = "query"` (path de generación)
- **WHEN** el grafo ejecuta con `route_after_rerank` eligiendo el nodo `generator`
- **THEN** `exporter.get_finished_spans()` contiene un span con `name == 'rag.generator'`
- **AND** NO existe ningún span con `name == 'rag.validator'` en `get_finished_spans()`
- _Verificacion pytest:_ `test_query_intent_produces_generator_span_not_validator`

#### Scenario: una request /validate produce span rag.validator y NO span rag.generator

- **GIVEN** el fixture `span_exporter` activo
- **AND** el pipeline RAG completo instanciado con mocks
- **AND** un `RAGState` de entrada con `intent = "validate"` (path de validación)
- **WHEN** el grafo ejecuta con `route_after_rerank` eligiendo el nodo `validator`
- **THEN** `exporter.get_finished_spans()` contiene un span con `name == 'rag.validator'`
- **AND** NO existe ningún span con `name == 'rag.generator'` en `get_finished_spans()`
- _Verificacion pytest:_ `test_validate_intent_produces_validator_span_not_generator`

#### Scenario: un inventario produce span rag.client_inventory y ningún span de generación ni validación

- **GIVEN** el fixture `span_exporter`, el grafo con `inventory_enabled=True` y un analyzer que clasifica `inventory`
- **WHEN** el grafo ejecuta
- **THEN** existe un span `rag.client_inventory` y no existe ningún `rag.generator` ni `rag.validator`
- _Verificacion pytest:_ `test_inventory_intent_produces_client_inventory_span_only`

---

### Requirement: span-rag-embedder-mide-el-embedding-de-la-pregunta

El nodo `embedder` MUST abrir un span `rag.embedder` DENTRO del cuerpo del nodo, alrededor de la
llamada `embedding.embed(question)`, con `rag.node = "embedder"`. Su duración es la latencia del
embedding de la pregunta. El span MUST ser hijo del span activo al invocar el grafo (`rag.pipeline`
en `/query`), **hermano** de `rag.query_analyzer` aunque los dos corran concurrentes. MUST NOT llevar
el texto de la pregunta ni el vector.

#### Scenario: embedder emite rag.embedder hermano de rag.query_analyzer

- **GIVEN** el fixture `span_exporter` y el grafo invocado dentro de un span `rag.pipeline`, con ports falsos
- **WHEN** `await graph.ainvoke(state)`
- **THEN** existe un span `rag.embedder` con `rag.node == "embedder"`
- **AND** su padre y el de `rag.query_analyzer` son el span `rag.pipeline`
- **AND** ningún atributo contiene la pregunta
- _Verificacion pytest:_ `test_rag_pipeline_span_nesting_all_spans_share_trace_id` (`tests/unit/observability/test_span_nesting.py:118`) — test EXISTENTE, cuerpo modificado por `query-latency-baseline` (agrega `rag.embedder` a la lista de nodos hijos de `rag.pipeline`)

#### Scenario: embedder sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **WHEN** `await embedder_node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_embedder_works_without_tracer_provider` (`tests/unit/observability/test_rag_node_spans.py`)

---

### Requirement: spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever

El nodo semántico MUST abrir un span `rag.semantic_search` alrededor de
`RetrievalPort.semantic_search`, hijo directo de `rag.retriever`. El nodo léxico
(`make_lexical_retriever`) MUST abrir `rag.lexical_search` como **su propio span de nodo**, alrededor
de `SearchPort.lexical_search`, de modo que:

- `rag.lexical_search` sea hermano de `rag.retriever` bajo el span activo del grafo (`rag.pipeline`),
  no su hijo: la rama léxica es otro nodo del grafo;
- en una repregunta, donde las dos búsquedas comparten superstep, los intervalos de
  `rag.semantic_search` y `rag.lexical_search` se **solapen**;
- `rag.lexical_search` lleve `rag.node = "lexical_retriever"`, `rag.hits_count` (int) y
  `rag.collection_scope_size` (int), y se exporte también cuando la rama léxica degrada, con
  `rag.lexical_degraded = true` y `rag.lexical_degraded_reason` **en este mismo span**;
- `rag.semantic_search` lleve `rag.hits_count` (int);
- ninguno lleve un atributo con un identificador de colección, de organización, el texto de la
  pregunta ni la `lexical_query` (misma regla que `§span-raiz-rag-pipeline-en-query-router`).

El nombre `rag.lexical_search` se conserva: los paneles y consultas de trazas que lo leen siguen
valiendo.

(Previously, `bm25-terminos-de-busqueda`: los dos spans eran hijos directos de `rag.retriever`, que
corría las dos búsquedas en un `asyncio.gather`, y los atributos `rag.lexical_degraded*` iban en
`rag.retriever`.)

#### Scenario: en una repregunta los spans de búsqueda se solapan con la jerarquía nueva

- **GIVEN** el fixture `span_exporter`, ports de búsqueda falsos que tardan 50 ms cada uno, y el grafo real con `followup=True` invocado dentro de un span `rag.pipeline`
- **WHEN** `await graph.ainvoke(state)`
- **THEN** `rag.semantic_search` tiene como padre `rag.retriever`, y `rag.retriever` y `rag.lexical_search` tienen como padre `rag.pipeline`
- **AND** el inicio de cada búsqueda es anterior al fin de la otra
- **AND** `rag.hits_count` coincide con lo que devolvió cada port
- _Verificacion pytest:_ `test_retriever_emits_search_spans_parented_and_overlapping` — test EXISTENTE, **cuerpo modificado** (grafo real); y `test_rag_pipeline_span_nesting_all_spans_share_trace_id` (`tests/unit/observability/test_span_nesting.py`) agrega `rag.lexical_search` a los hijos de `rag.pipeline`

#### Scenario: la rama léxica degradada igual exporta su span, con la degradación en él

- **GIVEN** `SearchPort.lexical_search` lanza una excepción
- **WHEN** `await lexical_retriever(state)`
- **THEN** `rag.lexical_search` está en `get_finished_spans()` con `rag.lexical_degraded == true`, `rag.lexical_degraded_reason == "RuntimeError"` y sin `opensearch.took_ms`
- **AND** el nodo retorna `lexical_hits == []`, como hoy
- _Verificacion pytest:_ `test_lexical_search_span_is_exported_when_lexical_degrades` — test EXISTENTE, **cuerpo modificado**

#### Scenario: ningún span de búsqueda lleva ids de colección, la pregunta ni los términos

- **GIVEN** un scope de colecciones con ids conocidos, una pregunta conocida y una `lexical_query` conocida
- **WHEN** corren los dos nodos de búsqueda
- **THEN** ningún valor de atributo de `rag.retriever`, `rag.semantic_search` ni `rag.lexical_search` contiene esos ids, el `org_id`, la pregunta ni la `lexical_query` (que sí llegó a `lexical_search`)
- _Verificacion pytest:_ `test_search_spans_never_carry_a_collection_id` — test EXISTENTE, **cuerpo modificado**

#### Scenario: spans de búsqueda sin TracerProvider no fallan (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **WHEN** corren los dos nodos de búsqueda
- **THEN** retornan su delta sin lanzar excepción
- _Verificacion pytest:_ `test_retriever_works_without_tracer_provider` — test EXISTENTE, **cuerpo modificado** (dos nodos)

---

### Requirement: lexical-search-expone-el-took-del-servidor

Cuando `OpenSearchAdapter.lexical_search` recibe una respuesta de búsqueda y termina con éxito,
MUST fijar en el span actual el atributo `opensearch.took_ms` (int) igual al campo `took` de esa
respuesta. Cuando la llamada falla —excepción del cliente, índice que no puede responder
(`StaleSearchIndexError`) o cualquier otra causa que haga degradar la rama léxica— el atributo MUST
quedar **ausente** (nunca `0`). Si la respuesta no trae un `took` entero, MUST quedar ausente. Sin
`TracerProvider` MUST ser un no-op sin excepción. Ningún atributo nuevo MUST llevar ids de
colección, `org_id` ni la pregunta. `rag.hits_count` ya existe en `rag.lexical_search`
(`§spans-de-busqueda-semantica-y-lexica-bajo-rag-retriever`) y no cambia.

#### Scenario: el took de la respuesta llega al span rag.lexical_search

- **GIVEN** el fixture `span_exporter` y un cliente OpenSearch falso cuya respuesta trae `took: 1873` y dos hits
- **WHEN** el nodo `lexical_retriever` ejecuta la búsqueda con ese adapter
- **THEN** `rag.lexical_search` lleva `opensearch.took_ms == 1873` y `rag.hits_count == 2`
- _Verificacion pytest:_ `test_lexical_search_span_carries_opensearch_took_ms` (`tests/unit/adapters/test_opensearch_took_attribute.py`)

#### Scenario: rama léxica degradada no lleva took

- **GIVEN** un cliente falso que lanza, y en otra parametrización una respuesta con 0 hits que dispara `StaleSearchIndexError`
- **WHEN** el nodo `lexical_retriever` ejecuta la búsqueda
- **THEN** `rag.lexical_search` se exporta con `rag.lexical_degraded == true` y sin la clave `opensearch.took_ms` (ausente, no `0`)
- _Verificacion pytest:_ `test_lexical_search_span_has_no_took_when_lexical_degrades`

#### Scenario: respuesta sin took

- **GIVEN** una respuesta falsa sin el campo `took`
- **WHEN** `await adapter.lexical_search(...)` dentro de un span
- **THEN** retorna los hits normalmente y el span no lleva `opensearch.took_ms`
- _Verificacion pytest:_ `test_lexical_search_without_took_sets_no_attribute`

#### Scenario: ningún span del pipeline lleva la pregunta ni un id de colección

- **GIVEN** el grafo real con ports falsos, un adapter léxico que fija `opensearch.took_ms` y un analyzer que devuelve `search_terms` que sobreviven a la guarda
- **WHEN** `await graph.ainvoke(state)` dentro de `rag.pipeline`
- **THEN** ningún atributo de ningún span `rag.*` contiene la pregunta, un id de colección ni la `lexical_query`, y `rag.query_analyzer` lleva `rag.search_terms.applied == true`
- _Verificacion pytest:_ `test_no_pipeline_span_carries_the_question_or_a_collection_id` (`tests/unit/observability/test_rag_node_spans.py`) — test EXISTENTE, **cuerpo modificado** (términos de búsqueda)

---

### Requirement: el-span-del-turno-mide-hilo-streaming-y-desenlace

El span `rag.pipeline` de un turno de `/query` o `/query/stream` MUST setear además:

- `query.transport` — `"json"` o `"stream"`, para separar TTFT y tiempo total por endpoint
- `rag.history.turns` — int, turnos de historial que entraron al prompt (0 en una consulta nueva)
- `rag.history.chars` — int, suma de caracteres de pregunta y respuesta de esos turnos, después del
  truncado (el costo en tokens se deriva contra `llm.input_tokens`; no hay tokenizador en proceso y
  MUST NOT inventarse una cifra de tokens)
- `rag.stream.ttft_ms` — float, sólo en `"stream"`: desde la apertura del span hasta el envío del
  primer `delta`; ausente si no hubo ninguno
- `rag.stream.outcome` — sólo en `"stream"`: `"completed"` (se envió `final`), `"error"` (se envió
  `error`), `"disconnected"` (el cliente se fue antes del terminal; el turno igual se persiste) o
  `"shutdown"` (el drain del apagado canceló el turno antes de T2: se pierde, y además se loguea —
  `query-streaming §una-desconexion-del-cliente-no-pierde-el-turno`)

El span `rag.query_analyzer` MUST setear `rag.rewrite.applied` (bool): `true` sólo si el analyzer
escribió una `retrieval_question` distinta de la original; y `rag.rewrite.too_long` (bool): `true`
sólo si el modelo devolvió una reescritura de más de 1000 caracteres, que el nodo ignoró
(`rag-graph §query-analyzer-clasifica-intent-y-extrae-filtros`). Ningún atributo MUST llevar el texto
de la pregunta reescrita.

#### Scenario: una repregunta por stream reporta historial, TTFT y desenlace

- **GIVEN** el fixture `span_exporter`, una conversación con dos turnos visibles y un LLM falso con tres deltas
- **WHEN** se consume `/query/stream` completo
- **THEN** `rag.pipeline` tiene `query.transport == "stream"`, `rag.history.turns == 2`, `rag.history.chars > 0`, `rag.stream.ttft_ms >= 0` y `rag.stream.outcome == "completed"`
- _Verificación pytest (integración):_ `test_stream_turn_span_reports_history_ttft_and_outcome`

#### Scenario: una desconexión se reporta como disconnected

- **GIVEN** un cliente que se desconecta tras el primer `delta`
- **WHEN** el turno termina
- **THEN** `rag.stream.outcome == "disconnected"`
- _Verificación pytest (integración):_ `test_stream_turn_span_reports_a_disconnect`

#### Scenario: la reescritura se marca sin exponer su texto

- **GIVEN** un analyzer falso que reescribe `"¿y el segundo?"` a `"segundo paso del alta"`
- **WHEN** corre el nodo con el fixture `span_exporter`
- **THEN** `rag.query_analyzer` tiene `rag.rewrite.applied is True` y ningún atributo contiene `"segundo paso del alta"`
- _Verificación pytest (unit):_ `test_query_analyzer_span_marks_the_rewrite_without_its_text`

#### Scenario: una primera pregunta por JSON no emite atributos de stream

- **GIVEN** una consulta nueva por `/query`
- **WHEN** termina el turno
- **THEN** `query.transport == "json"`, `rag.history.turns == 0`, y `rag.stream.ttft_ms` y `rag.stream.outcome` no se invocaron con `set_attribute`
- _Verificación pytest (unit):_ `test_json_turn_span_sets_no_stream_attributes`

---

### Requirement: span-query-analyzer-marca-los-terminos-de-busqueda

El span `rag.query_analyzer` MUST setear:

- `rag.search_terms.applied` (bool): `true` sólo si el nodo escribió `lexical_query`;
- `rag.search_terms.dropped` (int): cuántos tokens de `search_terms` rechazó la guarda por no aparecer
  en el texto recuperado;
- `rag.search_terms.filtered` (int): cuántos tokens quitó la guarda por pertenecer a la lista de
  palabras de pedido (cada repetición cuenta, igual que en `dropped`; un token ausente del texto
  cuenta en `dropped`, no acá);
- `rag.search_terms.count` (int): cuántos tokens tiene la `lexical_query` escrita, `0` cuando no se
  escribió.

Los tres contadores son `0` cuando el campo falta o se ignoró entero. Ningún atributo MUST llevar el
texto de `search_terms`, de `lexical_query` ni de la pregunta: solo tamaños y flags, como el resto de
este span.

#### Scenario: el span marca los términos sin su texto

- **GIVEN** el fixture `span_exporter` y `question = "¿Qué documentación tenemos del proyecto Ripio?"`
- **WHEN** el analyzer devuelve `search_terms` = `"ripio wallet cripto"`, `"wallet"`, ninguno, uno en blanco, `"documentación proyecto Ripio"`, `"documentación ripio wallet DOCUMENTACION"`, `"info Ripio"` o `"documentación proyecto"`
- **THEN** (`applied`, `dropped`, `count`, `filtered`) es, respectivamente: (`true`, 2, 1, 0), (`false`, 1, 0, 0), (`false`, 0, 0, 0), (`false`, 0, 0, 0), (`true`, 0, 1, 2), (`true`, 1, 1, 2), (`true`, 1, 1, 0) y (`false`, 0, 0, 2)
- **AND** ningún atributo contiene `ripio`, `wallet`, `documentación`, `documentacion`, `proyecto` ni `info`, sin importar mayúsculas
- _Verificacion pytest (mutaciones: no contar los descartados; `count` siempre 0; intercambiar `filtered` y `dropped`):_ `test_query_analyzer_span_marks_the_search_terms_without_their_text` (`tests/unit/observability/test_rag_node_spans.py`)

---

## Comportamiento DIFERIDO (fuera del scope de esta capability — explícito)

| Comportamiento | Razón | Dónde se implementa |
|----------------|-------|---------------------|
| `rag.faithfulness_score` en runtime | La faithfulness es offline-only: la juzga un LLM en la herramienta de operador `mobeats_kb.infrastructure.ops.evaluate_answers` (`faithfulness_judged`); el atributo no es computable en el hot path de una request (R6) | Change separado (scoring en runtime) |
| ~~Tokens en `stream()` de `ClaudeAdapter`~~ **Resuelto por `streaming-e-hilo-de-conversacion` (2026-10-10):** `stream()` se retiró del puerto y `stream_with_usage` emite tokens en el span `llm.generate` (`span-llm-en-claude-adapter-captura-tokens-model-latency`) | El `usage` de stream llega en `message_delta`; los routers `/query`/`/validate` usan `generate`/`generate_tool`, no `stream` — fuera del hot path MVP | Trabajo futuro en B7 |
| Anidación verificada E2E (spans auto bajo nodo) | Requiere testcontainers + TracerProvider real — es el gate F3, no un unit test de esta capability | Gate F3 (verificación E2E en SigNoz) |
| OTel en frontend (Web Vitals + propagación W3C TraceContext) | Depende de B6 completado; change separado | B7.4 |
| Dashboards base + alertas P1/P2/P3 (PRD §7.3) | Requiere SigNoz estable con datos históricos | B7.5 |

### Requirement: spans-del-catalogo-del-inventario-y-de-la-descarga

MUST existir estos spans, abiertos dentro del cuerpo de la función que miden, con estos atributos y
**ningún** nombre de cliente, mención, evidencia, nombre de archivo, ruta relativa ni sensibilidad:

| Span | Atributos permitidos |
|---|---|
| `rag.client_inventory` | conteo de clientes listados, conteo de documentos contados, `partial` (bool), `filtered` (bool), `matched` (conteo de clientes que coincidieron con la mención) |
| `client_extraction.run` | desenlace (`done`, `retryable`, `failed`, `skipped`), ítems aceptados, ítems rechazados (sin tokens: `LLMPort.generate_tool` no reporta uso; el costo lo informa el backfill como estimación) |
| `source.download` | `outcome`, bytes, `source.download.denied` (bool), `source.download.ratelimit_degraded` (bool) |

`source.download` MUST NOT llevar ids de actor ni de colección (misma regla que `query_turn.py`), y
una denegación MUST NOT llevar su motivo. El span `rag.query_analyzer` MUST NOT llevar el texto de
`client_mention`.

#### Scenario: el span del inventario no nombra clientes

- **GIVEN** el fixture `span_exporter` y un inventario que lista "López Hermanos" filtrado por la mención "lopez"
- **WHEN** corre el nodo
- **THEN** el span `rag.client_inventory` tiene `filtered = true` y `matched = 1`, y ningún atributo de ningún span contiene "López", "lopez" ni el nombre de un documento
- _Verificacion pytest:_ `test_client_inventory_span_carries_counts_never_names`

#### Scenario: el span de descarga no lleva actor, colección ni motivo

- **GIVEN** el fixture `span_exporter`
- **WHEN** se completa una descarga y se deniega otra
- **THEN** los dos spans `source.download` tienen solo los atributos permitidos, la denegada con `denied = true`, y ninguno contiene el `sub`, un `collection_id` ni un motivo
- _Verificacion pytest:_ `test_source_download_span_has_only_allowed_attributes`

#### Scenario: la mención de cliente no llega al span del analyzer

- **GIVEN** el fixture `span_exporter` y un analyzer que devuelve `intent = "inventory"` con `client_mention = "Ripio"`
- **WHEN** corre el nodo
- **THEN** ningún atributo de `rag.query_analyzer` contiene "Ripio"
- _Verificacion pytest:_ `test_query_analyzer_span_never_carries_the_client_mention`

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
