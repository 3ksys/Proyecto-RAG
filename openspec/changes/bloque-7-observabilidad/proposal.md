# Proposal — Bloque 7: Observabilidad (MVP traza E2E — SigNoz + OTel backend)

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-7-observabilidad` |
| Documento | Proposal (SDD — capa de planning) |
| Estado | Draft — pendiente de specs + design + tasks |
| Fecha | 2026-06-08 |
| Branch destino | `7_observabilidad` (desde `dev`) |
| Modo SDD | hybrid (openspec + engram) · Interactive |
| Depende de | **B1** (cluster K8s local + chart `mobeats-kb` + perfiles de values), **B3** (contrato HTTP `/query`, `/validate`, `/sources` — congelado, B7 es aditivo), **B5** (pipeline RAG real: nodos `query_analyzer/retriever/reranker/generator/validator` + `ClaudeAdapter`) |
| Habilita | **B7.4** (OTel en frontend — Web Vitals + propagación de traza), **B7.5** (dashboards base + alertas P1/P2/P3 del PRD §7.3), debugging de latencia/costos por traza, B8 (export a SigNoz Cloud / CloudWatch en AWS) |

---

## Why

El motor RAG (B5) y el contrato HTTP (B3) están completos y verificados, pero **son una caja negra**: cuando una `/query` tarda 4 segundos o gasta tokens de más, no hay forma de saber **qué nodo del pipeline** se comió el tiempo, **cuántos tokens** consumió Claude, ni **cuántos chunks** recuperó el retriever. El PRD §2.2 es explícito: *"Observabilidad first: OpenTelemetry instrumentado desde el día 1, no como afterthought"*. Hoy esa promesa está **incumplida**: los paquetes `opentelemetry-sdk` y `opentelemetry-instrumentation-fastapi` están en `pyproject.toml` (líneas 22-23) pero **completamente sin cablear** — cero `TracerProvider`, cero exporter, cero `FastAPIInstrumentor.instrument_app()`. El único rastro de OTel en el código es un docstring placeholder en `api/middleware/__init__.py` que dice `"otel tracing (B7)"`.

B7 (MVP) cierra esa brecha con la **traza distribuida end-to-end**: una `/query` genera una traza visible en SigNoz que muestra el span HTTP de FastAPI, los spans de DB/Redis/httpx/OpenSearch auto-instrumentados, un span por nodo RAG (con hit counts, RRF, confidence, veredicto de validación) y un span LLM con `model`, `input_tokens`, `output_tokens` y latencia. Es el **entregable del roadmap B7**: *"una query genera una traza distribuida visible en SigNoz, con spans de RAG y LLM."*

El alcance se acota a **B7.1 + B7.2 + B7.3** (decisión del usuario): la traza E2E del backend. B7.4 (frontend) y B7.5 (dashboards + alertas) se **difieren** como trabajo futuro (ver "Diferido").

---

## What Changes

Alcance **MVP traza E2E** (decisión del usuario): solo B7.1 + B7.2 + B7.3. El contrato del backend (`/query`, `/validate`, `/sources`) está **congelado** — B7 es **puramente aditivo**: instrumentación + un slot nuevo de Helm + un flag de bootstrap. Fases F0..F3, cada una cierra con un **gate verificable**:

### F0 — SigNoz en Helm + OTel Collector + cableado OTLP (B7.1)
Desplegar SigNoz en el cluster local vía Helm y cablear las env vars OTLP hacia los workloads. Diseño de **doble toggle** (recomendación de la exploración):
- `otelCollector.enabled` — OTel Collector standalone liviano (~256 Mi, imagen `otel/opentelemetry-collector-contrib` con tag pineado, **`:latest` PROHIBIDO** por convención del chart). Es **aditivo** ~256 Mi sobre los ~2 Gi de los 4 data-services (~2.3 Gi total), dentro de los 8 GB de Docker Desktop — entra incluso en el perfil **minimal**.
- `signoz.enabled` — stack SigNoz completo (ClickHouse + query-service + frontend) como **subchart oficial** (`https://charts.signoz.io`, `condition: signoz.enabled`, siguiendo el patrón de los cuatro subcharts existentes en `Chart.yaml`). Solo viable en el perfil **full** (≥16 GB Docker Desktop) por el footprint de ClickHouse (~2-4 Gi).

Cableado: nuevo ConfigMap `mobeats-kb-otel-config` en `configmaps.yaml` (patrón `envFrom.configMapRef`, igual que `mobeats-kb-ollama-config`) con `OTEL_EXPORTER_OTLP_ENDPOINT` y `OTEL_RESOURCE_ATTRIBUTES`. Los tres deployments (`api`, `worker`, **`rag`** — que hoy NO tiene `envFrom` y lo recibe en este pass) montan el ConfigMap. `OTEL_SERVICE_NAME` va como `env:` inline por workload (`mobeats-kb-api` / `-worker` / `-rag`) porque difiere por deployment. Claves nuevas `observability.*` y `otelCollector.*` en `values.yaml` + overrides en `values-local.yaml` y `values-local-minimal.yaml` (que ya tiene el stub `signoz.enabled: false` en línea 208).

**Gate F0:** `helm template` + `helm lint` verdes; SigNoz UI alcanzable (port-forward); el OTel Collector recibe en el puerto OTLP (log del collector muestra el receiver activo). Aún sin tráfico de la app.

### F1 — Bootstrap OTel backend + auto-instrumentación HTTP/DB/Redis/httpx/OpenSearch (B7.2)
Crear `mobeats_kb/api/telemetry.py` con `configure_otel(app)` que: construye un `Resource` (`service.name`/`service.version`/`deployment.environment` desde Settings), arma un `OTLPSpanExporter` apuntando a `settings.otel_otlp_endpoint`, lo cablea en un `BatchSpanProcessor` → `TracerProvider` → `trace.set_tracer_provider()`, y llama `FastAPIInstrumentor.instrument_app(app)`. Se invoca **antes** de construir los adapters: en `api/main.py` (deployment api/rag) y en `_worker_startup(ctx)` de `worker_settings.py` (deployment worker — hook que arq ya llama). Campos nuevos en `Settings` (patrón existente, `env_prefix=""`): `otel_otlp_endpoint`, `otel_service_name`, `otel_enabled: bool`, `environment`. El flag `otel_enabled=false` desactiva todo el bootstrap (rollback + tests sin colector).

Auto-instrumentación vía instrumentors que se agregan a `pyproject.toml`: `opentelemetry-exporter-otlp-proto-grpc` (exporter OTLP gRPC, puerto 4317 — ver AD-B7-4), `opentelemetry-instrumentation-sqlalchemy` (engine async, evita doble conteo vs asyncpg crudo — todas las queries pasan por `async_sessionmaker`), `opentelemetry-instrumentation-redis` (blacklist auth + pool arq), `opentelemetry-instrumentation-httpx` (Ollama embeddings en `ollama_adapter.py`), `opentelemetry-instrumentation-opensearch-py` (`AsyncOpenSearch`). Span manual del job arq dentro de `_make_job_wrapper` en `worker_settings.py` (no existe contrib package de arq; el wrapper ya intercepta todos los jobs = punto de inyección central).

**Gate F1:** un `POST /query` real genera en SigNoz una traza con el span HTTP de FastAPI como root y spans hijos auto-instrumentados (SQLAlchemy, Redis, httpx, OpenSearch). Test: bootstrap con `otel_enabled=true` exporta a un colector de test (o exporter en memoria) y se asserta la existencia de spans.

### F2 — Spans custom LLM + RAG (B7.3)
Los atributos custom del PRD §7.2 se emiten desde **tres puntos de anclaje no solapados** (decisión AD-B7-1/AD-B7-2). Los nodos RAG se instrumentan **inline** con `opentelemetry-api` (concern cross-cutting, no-op si no hay `TracerProvider`):
1. **Span LLM en `ClaudeAdapter`** (`infrastructure/` — sin restricción de imports): envolver `generate()`/`generate_tool()`/`stream()` alrededor del `await self._client.messages.create(...)` para capturar `llm.model` (de `self._model`), `llm.input_tokens`/`llm.output_tokens` (de `resp.usage`, hoy descartado), `llm.cache_read_input_tokens` (prompt caching), y `llm.latency_ms` (duración del span / `perf_counter`).
2. **Spans por nodo RAG inline en `rag/nodes/*`** con `opentelemetry-api`: cada nodo abre su span con `with trace.get_tracer(__name__).start_as_current_span("rag.<nodo>")` y setea los atributos por nodo: `rag.node`, `rag.intent`, `rag.semantic_hits_count`/`rag.lexical_hits_count`, `rag.embed_model`, `rag.rrf_k=60`, `rag.fused_unique_count`, `rag.confidence`, `rag.is_valid`, `rag.issues_count`. Como el span se abre **dentro** del contexto de ejecución del nodo, los spans auto-instrumentados (SQLAlchemy/httpx/OpenSearch) que ocurren ahí dentro **anidan correctamente** bajo el span del nodo → jerarquía real + timing exacto. Los use cases NO cambian (siguen con `ainvoke`).
3. **Span raíz `rag.pipeline`** en `api/routers/query.py` (y `validate.py`) alrededor de `uc.execute()`, con los atributos finales del PRD §7.2 que sobreviven en el state: `rag.chunks_retrieved`, `rag.retrieval_latency_ms`, `project.id`, `org.id` (de los `Claims`). `rag.faithfulness_score` se emite **null/0.0 en runtime** (RAGAS es offline-only hoy — `eval/ragas_eval.py`; ver Diferido).

**Gate F2:** la traza E2E de un `/query` muestra, además de los spans auto, los spans custom anidados: `rag.pipeline` → spans por nodo (`query_analyzer`, `retriever`, `reranker`, `generator`) → con los spans de DB/httpx/OpenSearch **bajo el nodo que los origina** → span LLM con `model`/`input_tokens`/`output_tokens`/`latency`. `lint-imports` (`uv run lint-imports`) **verde** con los 3 contratos KEPT SIN cambios + `test_otel_purity` verde — confirma que el SDK pesado quedó confinado a `api/`+`infrastructure/` (ver AD-B7-3).

### F3 — Gate E2E + ADRs + CHANGELOG (cierre)
Verificación del entregable del roadmap: una query real produce la traza distribuida completa en SigNoz con spans de RAG y LLM y sus atributos. Escribir **ADR-035** (deploy SigNoz/OTel Collector local — doble toggle, footprint ClickHouse, gRPC vs HTTP) y **ADR-036** (frontera de instrumentación OTel + pureza hexagonal — auto vs custom spans, `astream_events`, test de pureza custom en lugar de import-linter). Entry de CHANGELOG `[0.8.0]` (acotado a B7.1-B7.3, con sección "Known limitations" para los diferidos).

**Gate F3 (DONE):** entregable verificado end-to-end + ADR-035 + ADR-036 + CHANGELOG `[0.8.0]` + `lint-imports` (3 contratos KEPT SIN cambios) + `test_otel_purity` verde + `pytest` verde (cobertura módulos B7 ≥ 80%).

**Diferido (NO en B7 — trabajo futuro explícito):**
- **B7.4** — OTel en frontend (Web Vitals + propagación de traza del browser al backend). Depende del frontend (B6) y de la propagación de contexto W3C TraceContext cross-origin. Change separado.
- **B7.5** — Dashboards base + alertas P1/P2/P3 del **PRD §7.3** (latencia RAG P95>3s, error rate 5xx>1%, DLQ>50, costo LLM anómalo, RAGAS<0.80). Requiere SigNoz estable con datos + canales (PagerDuty/Mattermost). Change separado.
- **CloudWatch** (PRD §7.1) — métricas de infra AWS. Diferido a **B8** (deploy AWS).
- **PagerDuty on-call routing** (PRD §7.1) — requiere infra prod. Diferido a B8.
- **`rag.faithfulness_score` en runtime** (PRD §7.2) — RAGAS es offline-only (`eval/ragas_eval.py`); el atributo se emite null hasta que exista scoring en runtime.

---

## Decisiones

| ID | Decisión | Razón |
|----|----------|-------|
| **AD-B7-1** | **`opentelemetry-api` permitido inline en `rag/` como concern cross-cutting**: los nodos abren su span con `trace.get_tracer(...).start_as_current_span(...)` — los nodos importan `opentelemetry.trace` inline. El SDK pesado (`opentelemetry.sdk` + exporters) NO entra a `rag/` (queda en `api/`+`infrastructure/`). Los use cases NO cambian (siguen con `ainvoke`) | Es la decisión arquitectónica central del bloque (resuelta con el usuario). `opentelemetry-api` NO es un vendor SDK de acoplamiento: es no-op por defecto, vendor-neutral, y su diseño explícito es que las librerías lo importen en cualquier capa (como `logging` de la stdlib). Instrumentar **dentro** del contexto del nodo es lo único que produce la jerarquía correcta (spans auto de DB/httpx anidados bajo el nodo) y timing exacto — el objetivo mismo de B7. La alternativa `astream_events` rompía la anidación (spans en el loop consumidor, fuera del contexto del nodo) y daba timing impreciso |
| **AD-B7-2** | Instrumentación en **tres puntos de anclaje**: (1) span LLM dentro de `ClaudeAdapter` [`infrastructure/`, sin restricción] para tokens/model/latency; (2) spans por nodo **inline en `rag/nodes/*`** con `opentelemetry-api`; (3) span raíz `rag.pipeline` en `api/routers/query.py` para atributos del state final + `project.id`/`org.id` | Cada observable se captura donde realmente vive: los tokens solo existen en `resp.usage` dentro del adapter; los atributos por nodo solo en los deltas del grafo; los Claims solo en el router. Cero solapamiento, cobertura completa del PRD §7.2 |
| **AD-B7-3** | **El boundary del SDK de OTel se enforce con un TEST DE PUREZA CUSTOM, NO con import-linter.** Un test pytest (`tests/unit/test_otel_purity.py`) recorre los imports (AST-walk) de los módulos de `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain` y asserta que ninguno importa `opentelemetry.sdk` ni `opentelemetry.exporter` (permitiendo `opentelemetry.trace` / `opentelemetry.context`). Enforcement real en CI (parte de la suite Strict TDD) que expresa EXACTO la frontera que import-linter no puede | Por qué import-linter NO sirve: con `include_external_packages=true`, los contratos `forbidden` de import-linter solo aceptan nombres TOP-LEVEL de paquetes externos, no subpaquetes (verificado empíricamente: `uv run lint-imports` aborta con *"Invalid forbidden module opentelemetry.exporter: subpackages of external packages are not valid"*). Y forbidear el top-level `opentelemetry` completo rompe AD-B7-1, que necesita `opentelemetry.trace` en `rag/`. No existe ninguna config forbidden que bloquee el SDK y permita la api a la vez. **import-linter queda SIN CAMBIOS** (sigue cubriendo los vendor SDKs top-level: `anthropic`/`sqlalchemy`/`jose`/etc.). AD-B7-1 se mantiene intacto: los nodos importan `opentelemetry.trace` inline |
| **AD-B7-4** | Exporter **OTLP gRPC** (`opentelemetry-exporter-otlp-proto-grpc`, puerto **4317**) | gRPC es el transporte por defecto/recomendado de OTel y el OTel Collector lo expone nativamente; `FastAPIInstrumentor` funciona con ambos. La elección se documenta explícitamente en ADR-035 y en el ConfigMap |
| **AD-B7-5** | Auto-instrumentación de DB vía **SQLAlchemy instrumentor** (no asyncpg crudo) | Todas las queries pasan por el `async_sessionmaker`; instrumentar SQLAlchemy evita doble conteo de spans que daría agregar también `opentelemetry-instrumentation-asyncpg`. El acceso crudo en `tenant_guc.py` queda cubierto por el span padre de SQLAlchemy |
| **AD-B7-6** | **Doble toggle** en Helm: `otelCollector.enabled` (colector liviano, entra en perfil minimal) + `signoz.enabled` (subchart completo con ClickHouse, solo perfil full ≥16 GB). SigNoz/OTel Collector mantienen sus nombres de chart (regla third-party de naming.md §1); ConfigMaps propios usan prefijo `mobeats-kb-otel-config` | Replica el patrón Keycloak (pieza pesada off en minimal, pieza liviana funcional). ClickHouse (~2-4 Gi) no entra en el presupuesto 2 Gi del minimal; el colector standalone (~256 Mi) es aditivo sobre los ~2 Gi de data-services (dentro de los 8 GB de Docker Desktop) y puede exportar a un SigNoz externo |
| **AD-B7-7** | `OTEL_SERVICE_NAME` como `env:` inline por workload; el resto de config OTEL vía `envFrom.configMapRef` (ConfigMap `mobeats-kb-otel-config`) | `service.name` difiere por deployment (`api`/`worker`/`rag`) → no puede ir en el ConfigMap compartido. El resto (endpoint, resource attrs) es común → `envFrom` siguiendo el patrón de `mobeats-kb-ollama-config` |
| **AD-B7-8** | `rag` comparte el proceso `api` (no es deployment standalone hoy); hereda el `TracerProvider` del api. Los spans de nodos RAG se anotan con `mobeats-kb-rag` como atributo (no como `service.name` separado) | El paquete `rag/` se compone dentro del request path del api (`query.py`/`validate.py`). Un `service.name` separado solo aplicaría si `rag` fuese un pod aparte (futuro). El deployment `rag` del chart recibe igual el wiring OTEL por consistencia |

---

## Trazabilidad

- **PRD** `docs/requirements/prd-knowledge-platform-v1.0.0.md`:
  - **§7.1** (stack: OpenTelemetry SDK en todos los servicios + SigNoz como backend APM). CloudWatch/PagerDuty/Mattermost → diferidos a B8/B7.5.
  - **§7.2** (tabla de atributos de spans custom — nombres exactos a implementar): `llm.model`, `llm.input_tokens`, `llm.output_tokens`, `llm.latency_ms`, `rag.chunks_retrieved`, `rag.retrieval_latency_ms`, `rag.faithfulness_score` (null en runtime — diferido), `project.id`, `org.id`.
  - **§7.3** (tabla de alertas P1/P2/P3) → **diferida a B7.5** (la implementan los dashboards/alertas, no este MVP). *Nota: el roadmap B7.5 dice "alertas del PRD §7.2" pero la tabla de alertas está en §7.3; este MVP traza ambos: §7.2 para atributos, §7.3 para alertas futuras.*
  - **§2.2** ("Observabilidad first: OTel desde el día 1, no afterthought") y **§10.1** DoD item 5 ("OpenTelemetry instrumentado en el nuevo código con los spans requeridos").
- **Roadmap** `docs/planning/implementation-roadmap-v0.1.0.md` líneas 244-256: **B7.1** (SigNoz en cluster local), **B7.2** (OTel SDK backend, auto HTTP/DB), **B7.3** (spans custom LLM `model/tokens/latency` + RAG `chunks/faithfulness`). B7.4/B7.5 diferidos. Grafo de dependencias (líneas 72-97): `B1 --> B7`, `B7 -.instrumenta.-> B3`, `B7 -.instrumenta.-> B5`. Entregable: *"una query genera una traza distribuida visible en SigNoz, con spans de RAG y LLM."*
- **Contrato backend (frozen — B7 es aditivo)**: `api/schemas/{query,validate,sources}.py` NO cambian. Puntos de instrumentación: `api/main.py`, `api/telemetry.py` (nuevo), `api/routers/query.py`, `infrastructure/adapters/llm/claude_adapter.py`, `infrastructure/adapters/queue/worker_settings.py`, `rag/nodes/*.py` (spans inline con `opentelemetry-api`; los use cases NO cambian).
- **ADRs a producir**: `docs/adr/ADR-035-signoz-otel-collector-local-deploy.md`, `docs/adr/ADR-036-otel-instrumentation-rag-purity.md` (último ADR existente: ADR-034; ADR-035/036 son los siguientes libres).
- **Convenciones**: ADR-014 (prefijo `mobeats-kb-{rol}`), `docs/conventions/naming.md` §1 (third-party mantienen su nombre), §2 (namespace `mobeats-kb-infra` para operators de plataforma), §5 (formato ADR). Chart: `Chart.yaml` (subchart con `condition:`), `configmaps.yaml`, `values*.yaml`, `_helpers.tpl`.

---

## Plan de rollback

B7 es **aditivo y reversible** — instrumentación + un slot nuevo de Helm + un flag de bootstrap. Tres niveles de rollback, ninguno destructivo:

1. **Backend (instrumentación)**: `OTEL_ENABLED=false` (env / Settings) → `configure_otel()` no monta ni `TracerProvider` ni exporter ni instrumentors. La app corre idéntica sin ningún span. Es un short-circuit en una línea al inicio del bootstrap.
2. **Cluster (SigNoz/Collector)**: `signoz.enabled: false` + `otelCollector.enabled: false` en values → el subchart y el colector no se despliegan (`helm upgrade` los remueve). El contrato `/query` no se entera.
3. **Código**: los spans inline en `rag/` son **no-op** si no hay `TracerProvider` (con `OTEL_ENABLED=false` el bootstrap nunca lo setea) — el grafo corre idéntico. Quitar los spans de `rag/nodes/*` y eliminar `tests/unit/test_otel_purity.py` es mecánico y no toca el contrato HTTP ni `ainvoke`.

Ningún cambio destructivo a B0-B6. El contrato del backend (`/query`, `/validate`, `/sources`) permanece intacto.

---

## Riesgos

| ID | Riesgo | Mitigación |
|----|--------|------------|
| **R1** | **Footprint de ClickHouse**: SigNoz completo (~4-5 Gi) no entra en el perfil minimal (2 Gi) | Doble toggle (AD-B7-6): `signoz.enabled` solo en perfil full (≥16 GB); el `otelCollector` liviano (~256 Mi) es **aditivo** sobre los ~2 Gi de los 4 data-services (suma ~2.3 Gi), dentro de los 8 GB de Docker Desktop — no compite con el presupuesto minimal. ClickHouse con single-shard, sin réplica, límites agresivos |
| **R2** | **Fuga del SDK pesado**: que `opentelemetry.sdk`/exporter se cuele en `rag/`/`application`/`ports` y rompa la frontera | AD-B7-3: la red de seguridad es el **test de pureza custom** (`tests/unit/test_otel_purity.py`) que hace AST-walk de `mobeats_kb.rag`/`.application`/`.ports`/`.domain` y falla CI si algún módulo importa `opentelemetry.sdk` o `opentelemetry.exporter`. La api (`opentelemetry.trace`) sí está permitida en `rag/` por AD-B7-1. import-linter queda SIN CAMBIOS (3 contratos KEPT). Gate F2 verifica ambos verdes |
| **R3** | **Testabilidad de los nodos**: que instrumentar inline obligue a setup de OTel en los unit tests de `rag/nodes/` | `opentelemetry-api` es no-op sin `TracerProvider` → los tests existentes de nodos corren sin tocar nada (el span es un objeto inerte). Cubrir con un test que verifique que un nodo emite el span esperado usando un `InMemorySpanExporter` + `TracerProvider` de test, sin acoplar el resto de la suite |
| **R4** | **Token counts descartados**: hoy `generate()`/`generate_tool()` tiran `resp.usage` antes de retornar | El span LLM se crea DENTRO del adapter, donde `resp.usage` (`input_tokens`/`output_tokens`/`cache_read_input_tokens`) sigue vivo. No requiere romper la firma del `LLMPort` (el span lo consume in-situ, no la aplicación) |
| **R5** | **Doble conteo de spans DB** si se instrumentan SQLAlchemy y asyncpg a la vez | AD-B7-5: solo SQLAlchemy instrumentor (todas las queries pasan por el sessionmaker); NO se agrega `opentelemetry-instrumentation-asyncpg` |
| **R6** | **`rag.faithfulness_score`** del PRD §7.2 no es computable en runtime (RAGAS offline-only) | Emitir null/0.0 en runtime y documentarlo en ADR-036 + "Known limitations" del CHANGELOG. El atributo existe en el span pero queda vacío hasta scoring runtime (diferido) |
| **R7** | **Versión del subchart SigNoz** sin pinear o `:latest` en imágenes | Pinear versión del subchart en `Chart.yaml` (`~0.50.x` es un PLACEHOLDER provisorio que casi seguro no resuelve — versiones reales del repo `charts.signoz.io` son ~0.67/~0.126 en 2026; en F0 hacer `helm repo add charts.signoz.io` y elegir una versión real verificada). Tag de imagen del colector pineado (`:latest` PROHIBIDO por convención del chart). Documentar el pin real en ADR-035 |
| **R8** | **Overhead de instrumentación** en el hot path (`/query`) | `BatchSpanProcessor` (export async, no bloquea el request); `otel_enabled` permite desactivar; muestreo configurable si la latencia sube. Gate F1 mide el delta de latencia |

---

## Próximo paso

Specs (por capability: `otel-bootstrap`, `auto-instrumentation`, `custom-spans-llm-rag`, `signoz-helm-deploy`) + Design (módulo `api/telemetry.py`, spans inline en `rag/nodes/*` con `opentelemetry-api`, span LLM en `ClaudeAdapter`, doble toggle Helm + ConfigMap, test de pureza custom `tests/unit/test_otel_purity.py` en lugar de cambio a import-linter, estrategia de test con `InMemorySpanExporter`). Luego Tasks por fase (F0..F3, cada una con su gate). Modo Interactive: reviso cada artefacto antes de avanzar. **AD-B7-1 ya resuelto** con el usuario: OTel-api inline en `rag/` (jerarquía + timing correctos), SDK confinado al borde.
