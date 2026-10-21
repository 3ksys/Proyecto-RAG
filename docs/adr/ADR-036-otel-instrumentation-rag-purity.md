# ADR-036 — Frontera de instrumentación OTel: spans inline + pureza hexagonal con test de pureza custom

| Campo | Valor |
|-------|-------|
| ID | ADR-036 |
| Fecha | 2026-06-08 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El Bloque 7 (observabilidad, traza E2E con SigNoz + OTel) introdujo OpenTelemetry en un backend que tiene una **frontera hexagonal estricta** enforced por `import-linter` (`uv run lint-imports`). Las capas son `api > application > rag > ports > domain` (contrato `layers`), más dos contratos `forbidden` que mantienen `domain/application/ports/rag` puros de SDKs vendor e infraestructura (`anthropic`/`sqlalchemy`/`jose`/`opensearchpy`/etc.).

La promesa del PRD §2.2 ("Observabilidad first: OTel desde el día 1, no como afterthought") y el entregable del roadmap B7 ("una query genera una traza distribuida visible en SigNoz, con spans de RAG y LLM") exigían instrumentar el pipeline RAG: un span por nodo (`query_analyzer/retriever/reranker/generator/validator`), un span LLM con `model`/tokens/latency, y un span raíz por request. Eso planteó dos preguntas que esta ADR resuelve:

1. **¿Dónde se abre cada span y con qué API?** Si los nodos RAG (`mobeats_kb.rag`, una capa pura) importan OpenTelemetry, ¿se rompe la pureza hexagonal? ¿Y cómo se obtiene la jerarquía padre-hijo correcta (spans auto de DB/httpx/OpenSearch anidados bajo el span del nodo que los origina) con timing exacto?

2. **¿Cómo se enforça la frontera de OTel?** OTel NO es una sola dependencia: `opentelemetry-api` (`opentelemetry.trace`, `opentelemetry.context`) es cross-cutting y vendor-neutral, mientras que `opentelemetry-sdk` (`TracerProvider`, `BatchSpanProcessor`, `Resource`) + exporters (`opentelemetry.exporter.*`) son infraestructura pesada que decide A DÓNDE se exportan los spans. La capa pura puede tocar la primera pero NUNCA la segunda — y resultó que `import-linter` **no puede expresar esa frontera**.

## Decisión

### AD-B7-1 — `opentelemetry-api` permitido inline en `rag/` como concern cross-cutting

Los nodos RAG abren su span **inline, dentro del cuerpo del nodo**, con la API de OTel:

```python
# rag/nodes/retriever.py
from opentelemetry import trace

_TRACER_NAME = __name__

async def retriever(state: RAGState) -> dict[str, Any]:
    with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.retriever") as span:
        span.set_attribute("rag.node", "retriever")
        embedding_result = await embedding.embed(state["question"])      # span httpx anida acá
        semantic_hits, lexical_hits = await asyncio.gather(...)          # spans SQLAlchemy + OpenSearch anidan acá
        span.set_attribute("rag.semantic_hits_count", len(semantic_hits))
        span.set_attribute("rag.lexical_hits_count", len(lexical_hits))
        span.set_attribute("rag.embed_model", getattr(embedding, "_model", "bge-m3"))
        return {"semantic_hits": semantic_hits, "lexical_hits": lexical_hits}
```

`opentelemetry-api` NO es un acoplamiento a un vendor. Por diseño explícito de OTel es **no-op por defecto**: sin un `TracerProvider` registrado, `get_tracer(...).start_as_current_span(...)` devuelve un span inerte y `set_attribute(...)` no hace nada. Es vendor-neutral, y su diseño deliberado es que **las librerías la importen en cualquier capa** — exactamente como `logging` de la stdlib. Importarla en `rag/` no rompe la pureza hexagonal conceptual: no introduce un detalle de infraestructura, introduce un punto de observación neutral.

El SDK pesado (`opentelemetry.sdk` + exporters) queda **confinado al borde**: `api/telemetry.py` (bootstrap del proceso api/rag) y el bootstrap del worker (`infrastructure/`). Esos dos módulos están **fuera del contrato puro por construcción** — no figuran como `source_modules` del contrato forbidden, que lista exactamente `mobeats_kb.domain/application/ports/rag`. Por eso pueden armar el provider libremente sin necesidad de excepción alguna.

Los use cases **NO cambian**: el grafo sigue ejecutándose con `ainvoke`. Cada nodo abre su propio span inline.

### AD-B7-2 — Tres puntos de anclaje no solapados

Cada observable se captura donde realmente vive. Construido y verificado:

1. **Span `llm.generate` dentro de `ClaudeAdapter`** (`infrastructure/adapters/llm/claude_adapter.py`, capa infra — sin restricción de imports). Envuelve el `try/except` existente alrededor de `await self._client.messages.create(...)` y captura desde `resp.usage` (que hoy se descartaba): `llm.model` (de `self._model`), `llm.input_tokens`, `llm.output_tokens`, `llm.cache_read_input_tokens` (vía `getattr` defensivo — prompt caching puede no devolverlo) y `llm.latency_ms` (con `time.perf_counter()`, seteado **siempre**, también en el path de error vía `finally`). La firma del `LLMPort` NO cambia: el span consume `usage` in-situ, la aplicación no lo ve.

2. **Spans `rag.<nodo>` inline en los 5 nodos** (`rag/nodes/{query_analyzer,retriever,reranker,generator,validator}.py`) con `opentelemetry-api`. Como el span se abre **dentro del contexto de ejecución del nodo**, los spans auto-instrumentados que ocurren ahí dentro (httpx del embedding, SQLAlchemy del retrieval, OpenSearch del léxico) **anidan correctamente bajo el span del nodo** mediante propagación de contexto por contextvars de OTel — incluso a través de `asyncio.gather`. Esto da la jerarquía real + timing exacto. La anidación está verificada por `tests/unit/observability/test_span_nesting.py` (usa un `SimpleSpanProcessor` síncrono + `InMemorySpanExporter` y asserta la cadena `rag.pipeline → rag.<nodo> → llm.generate`).

3. **Span raíz `rag.pipeline`** en `api/routers/query.py` (y `validate.py`, capa api). Envuelve `uc.execute()` y captura los atributos que solo viven en el router: `project.id` (de `body.project_id`), `org.id` (de `claims.org_id` — **NUNCA del body**, invariante de seguridad existente), `rag.chunks_retrieved` (`len(result.get("sources", []))`) y `rag.retrieval_latency_ms` (con `perf_counter`). Es el root del request bajo el span HTTP de FastAPI.

### AD-B7-3 — El boundary del SDK de OTel se enforça con un test de pureza custom, NO con import-linter

La frontera específica de OTel (prohibir `opentelemetry.sdk` + `opentelemetry.exporter` en las capas puras, permitiendo `opentelemetry.trace`) se enforça con un **test pytest de pureza custom** (`tests/unit/test_otel_purity.py`) que hace AST-walk de los imports de todos los módulos `.py` bajo `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain` y asserta que ninguno importa los prefijos prohibidos:

```python
_FORBIDDEN_PREFIXES = ("opentelemetry.sdk", "opentelemetry.exporter")
_ALLOWED_OTEL_PREFIXES = ("opentelemetry.trace", "opentelemetry.context")
```

El AST-walk también registra cada alias calificado (`from opentelemetry import sdk` → `"opentelemetry.sdk"`) para cerrar la brecha de evasión donde un import naïve solo registraría `"opentelemetry"` (no prohibido). El test incluye un caso adversarial que planta `import opentelemetry.sdk.trace` + `from opentelemetry.exporter.otlp...` y verifica que el walker los detecta como violación — la red de seguridad real (R2).

**`import-linter` queda SIN CAMBIOS para OTel: los 3 contratos siguen KEPT.** Sigue cubriendo los vendor SDKs top-level (`anthropic`/`sqlalchemy`/`jose`/`opensearchpy`/etc.) y la jerarquía de capas. Ninguna línea de la sección `[tool.importlinter]` se tocó por B7.

## Consecuencias

- **Jerarquía y timing correctos.** Instrumentar inline dentro del cuerpo del nodo es lo ÚNICO que produce la anidación real: los spans auto de DB/httpx/OpenSearch quedan bajo el nodo que los origina, con timing exacto. Esto es el objetivo mismo de B7 (saber qué nodo se comió el tiempo).
- **Los nodos siguen testeables sin OTel.** Como `opentelemetry-api` es no-op sin `TracerProvider`, los tests existentes de nodos corren sin tocar nada — el span es un objeto inerte. Solo se añadió un test por punto de anclaje (con `InMemorySpanExporter` + `TracerProvider` de test) para verificar los atributos.
- **El SDK pesado nunca se cuela en la capa pura.** `test_otel_purity.py` falla CI si algún módulo de `rag/application/ports/domain` importa `opentelemetry.sdk` o `opentelemetry.exporter`. Es parte de la suite Strict TDD; corre en cada CI junto a `lint-imports`.
- **Doble red de enforcement.** `lint-imports` cubre los vendor SDKs top-level (lo que SÍ puede expresar); `test_otel_purity.py` cubre el sub-paquete OTel (lo que import-linter NO puede). No se solapan ni se contradicen.
- **`rag.faithfulness_score` se emite null en runtime.** El atributo del PRD §7.2 NO se setea en el span (`set_attribute(None)` es inválido en OTel): la faithfulness es offline-only hoy (`mobeats_kb.infrastructure.ops.evaluate_answers`, `faithfulness_judged`; ver R6 — antes `eval/ragas_eval.py`, borrado por `evaluacion-de-respuestas`). El span existe pero queda sin ese atributo hasta que exista scoring en runtime (diferido). Documentado también en "Known limitations" del CHANGELOG.
- **OpenSearch auto-instrumentado vía `opentelemetry-instrumentation-aiohttp-client`.** `AsyncOpenSearch(hosts=[...])` sin `connection_class` usa `AIOHttpConnection` (aiohttp) por defecto. El instrumentor `opentelemetry-instrumentation-aiohttp-client` parchea `aiohttp.ClientSession` globalmente y captura todas las llamadas HTTP de OpenSearch. No existe `opentelemetry-instrumentation-opensearch-py` en PyPI. Se instalan **4 auto-instrumentors**: SQLAlchemy vía `sync_engine`, Redis, httpx, y aiohttp-client.
- **`stream()` no captura tokens.** El span `llm.generate` en `stream()` captura `model` y `latency_ms` pero no tokens (el `usage` llega en el evento `message_delta`, fuera del wrap). Como `/query` y `/validate` usan `generate`/`generate_tool` (no `stream`), queda fuera del hot path del MVP.

## Alternativas descartadas

- **`astream_events` para construir los spans por nodo.** Consumir los eventos del grafo en un loop externo y abrir un span por evento `on_chain_start`/`on_chain_end`. **Rechazado**: el span se abriría en el contexto del loop consumidor, FUERA del contexto de ejecución del nodo → los spans auto-instrumentados (SQLAlchemy/httpx/OpenSearch) NO anidarían bajo el span del nodo (romperían la jerarquía padre-hijo) y el timing sería impreciso (mide cuándo el evento llega al consumidor, no cuándo el nodo ejecuta). Instrumentar inline dentro del cuerpo del nodo es la única forma de obtener la jerarquía anidada correcta.

- **Contrato `forbidden` de import-linter para el sub-paquete OTel.** Plan original: agregar `opentelemetry.sdk` + `opentelemetry.exporter` a un contrato `forbidden`. **Imposible, verificado empíricamente por el panel adversarial de specs/design**: con `include_external_packages = true` (que ya está activo), los contratos `forbidden` de import-linter solo aceptan nombres TOP-LEVEL de paquetes externos, no subpaquetes — `uv run lint-imports` aborta con `"Invalid forbidden module opentelemetry.exporter: subpackages of external packages are not valid"`. Y forbidear el top-level `opentelemetry` completo rompería AD-B7-1 (verificado BROKEN al plantar `from opentelemetry import trace` en un nodo). No existe NINGUNA config `forbidden` que bloquee el SDK y permita la api a la vez → el enforcement DEBE ser el test de pureza custom.

- **Módulo wrapper de tracing de primera mano** (e.g. `rag/observability/tracing.py` que envuelva `opentelemetry.trace`). **Rechazado**: cambia la ergonomía del import inline (los nodos importarían un wrapper propio en vez de la API estándar), añade una capa de indirección sin valor — `opentelemetry.trace` ya ES la abstracción vendor-neutral — y haría que el test de pureza tuviera que rastrear el wrapper en vez del import directo. La API de OTel ya cumple el rol del wrapper.

- **Convención + code review solamente.** Documentar "no importar el SDK en capas puras" y confiar en la revisión. **Rechazado**: sin enforcement en CI, la frontera se erosiona en silencio (mismo patrón que el `jose`/`botocore` faltantes en `import-linter`, que pasaron CI verde durante bloques previos hasta que se detectaron). La frontera tiene que fallar el build, no depender de la atención del revisor.
