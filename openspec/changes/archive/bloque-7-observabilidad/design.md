# Design — Bloque 7: Observabilidad (traza E2E — SigNoz + OTel backend)

> AUTORITATIVO. El proposal define el "qué" y el "porqué" (AD-B7-1..AD-B7-8, decisiones BLOQUEADAS).
> Este design define el "cómo" — elabora esas decisiones, nunca las contradice.
> Las specs (`otel-bootstrap`, `auto-instrumentation`, `custom-spans-llm-rag`, `signoz-helm-deploy`) derivan de aquí. Ante conflicto, gana el design; ante conflicto con una decisión BLOQUEADA del proposal, gana el proposal.

---

## 0. Frontera arquitectónica: el boundary OTel-api-inline (la restricción que ordena todo)

El backend tiene una frontera hexagonal estricta enforced por **import-linter** (`uv run lint-imports`) para los vendor SDKs top-level. Las capas son `api > application > rag > ports > domain` (contrato `layers`), y dos contratos `forbidden` que mantienen `domain/application/ports/rag` PUROS de SDKs vendor e infraestructura. B7 introduce OTel — una librería de telemetría — y la pregunta central es: **¿dónde puede importarse qué?** El boundary específico de OTel (sub-paquetes `opentelemetry.sdk`/`.exporter`) NO se puede expresar con import-linter (ver §0.2) → se enforce con un test de pureza custom; import-linter queda SIN CAMBIOS para OTel.

La respuesta (AD-B7-1 + AD-B7-3, BLOQUEADAS) parte de una distinción que `opentelemetry` hace explícita en su propio diseño:

- **`opentelemetry-api`** (`opentelemetry.trace`, `opentelemetry.context`) = la cara cross-cutting. Es **no-op por defecto** (sin `TracerProvider` registrado, `get_tracer(...).start_as_current_span(...)` devuelve un span inerte que no hace nada). Es vendor-neutral. Su diseño explícito es que **las librerías la importen en cualquier capa** — igual que `logging` de la stdlib. NO es acoplamiento a un vendor.
- **`opentelemetry-sdk`** (`opentelemetry.sdk.*`: `TracerProvider`, `BatchSpanProcessor`, `Resource`) + **exporters** (`opentelemetry.exporter.*`: `OTLPSpanExporter`) = la cara pesada/acoplante. Es la pieza que decide A DÓNDE se exportan los spans, con qué batching, con qué recursos. Esta SÍ es infraestructura.

### 0.1. Quién importa qué (matriz de la frontera)

| Módulo | Capa import-linter | Puede importar `opentelemetry-api`? | Puede importar `opentelemetry-sdk` / `.exporter`? |
|--------|--------------------|--------------------------------------|---------------------------------------------------|
| `api/telemetry.py` (NUEVO) | `api` (NO source_module del contrato puro) | ✅ | ✅ — es el bootstrap, ARMA el provider |
| `api/main.py`, `api/routers/query.py`, `validate.py` | `api` | ✅ (spans `rag.pipeline`) | (no lo necesitan; solo `trace`) |
| `infrastructure/adapters/llm/claude_adapter.py` | `infrastructure` (NO source_module de ningún contrato puro) | ✅ (span LLM) | ✅ si hiciera falta (no hace falta) |
| `infrastructure/adapters/queue/worker_settings.py` | `infrastructure` | ✅ (span del job arq) | ✅ — el worker bootstrappea su propio provider |
| `rag/nodes/*.py` | `rag` (source_module del contrato puro) | ✅ **PERMITIDO** (AD-B7-1) | ❌ **PROHIBIDO** (AD-B7-3) |
| `application/`, `ports/`, `domain/` | source_modules del contrato puro | ✅ (no lo usan hoy, pero la api no rompe pureza) | ❌ PROHIBIDO |

El punto clave: **`api/telemetry.py` y `worker_settings.py` NO son `source_modules` del contrato "Domain/application/ports/rag are pure"**. Ese contrato lista exactamente `mobeats_kb.domain`, `mobeats_kb.application`, `mobeats_kb.ports`, `mobeats_kb.rag`. `api/` e `infrastructure/` están AUSENTES de esa lista → pueden importar el SDK pesado libremente. Por eso el bootstrap vive en `api/` (deployment api/rag) y el bootstrap del worker en `infrastructure/adapters/queue/` (deployment worker): ambos están fuera del contrato puro **por construcción**, sin necesidad de excepción alguna.

### 0.2. El enforcement del boundary OTel (AD-B7-3) — test de pureza custom, NO import-linter

El boundary del SDK de OTel se enforce con un **TEST DE PUREZA CUSTOM**, NO con import-linter.

**Por qué import-linter NO sirve**: con `include_external_packages=true`, los contratos `forbidden` de import-linter solo aceptan nombres TOP-LEVEL de paquetes externos, no subpaquetes (verificado empíricamente por el panel: `uv run lint-imports` aborta con `"Invalid forbidden module opentelemetry.exporter: subpackages of external packages are not valid"`). Y forbidear el top-level `opentelemetry` completo rompe AD-B7-1, que necesita `opentelemetry.trace` en `rag/` (verificado: contrato BROKEN al plantar `from opentelemetry import trace` en un nodo). No existe ninguna config `forbidden` que bloquee el SDK y permita la api a la vez.

**Solución**: un test pytest (`tests/unit/test_otel_purity.py`) que recorre los imports (AST-walk) de los módulos de `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain` y asserta que ninguno importa `opentelemetry.sdk` ni `opentelemetry.exporter` (permitiendo `opentelemetry.trace` / `opentelemetry.context`). Enforcement real en CI (parte de la suite Strict TDD) que expresa EXACTO la frontera que import-linter no puede.

`import-linter` queda **SIN CAMBIOS** (sigue cubriendo los vendor SDKs top-level: `anthropic`/`sqlalchemy`/`jose`/etc.). AD-B7-1 se mantiene intacto: los nodos importan `opentelemetry.trace` inline.

**Confirmación del enforcement tras el cambio** (gate F2):

1. **`"Hexagonal layers are respected"`** (layers, import-linter) → KEPT, SIN CAMBIOS. `api/telemetry.py` está en la capa `api` (la más alta), puede depender de todo hacia abajo; nadie nuevo importa hacia arriba.
2. **`"Domain/application/ports/rag are pure (no external SDKs)"`** (forbidden, import-linter) → KEPT, SIN CAMBIOS para OTel. Sigue cubriendo los vendor SDKs top-level (`anthropic`/`sqlalchemy`/`jose`/etc.). El boundary específico de OTel lo cubre `tests/unit/test_otel_purity.py`: si un nodo importara `opentelemetry.sdk.trace.export`, el test de pureza FALLARÍA — exactamente la red de seguridad que queremos (R2).
3. **`"Only adapters touch infrastructure SDKs"`** (forbidden, `mobeats_kb.infrastructure`, import-linter) → KEPT, SIN CAMBIOS. `rag/` sigue sin importar `infrastructure`; el span LLM vive DENTRO de `infrastructure/adapters/llm/`, no al revés.

`include_external_packages = true` ya está activo → import-linter resuelve los vendor SDKs top-level. El boundary de OTel (sub-paquetes `opentelemetry.sdk`/`opentelemetry.exporter`) NO se puede expresar acá (límite de import-linter, ver arriba) → lo cubre el test de pureza.

---

## 1. Decisiones (ADRs en miniatura → se promueven a ADR-035/036 en el gate F3)

> Las decisiones AD-B7-1..AD-B7-8 ya están BLOQUEADAS en el proposal. Acá se elaboran los detalles de implementación que el proposal delega al design. NO se re-litiga ninguna.

### AD-B7-1 (elaboración) — `opentelemetry-api` inline en `rag/` como concern cross-cutting
Los nodos abren su span con `with trace.get_tracer(__name__).start_as_current_span("rag.<nodo>") as span:`. El `tracer` se obtiene por módulo (`__name__`), no se guarda como estado. Sin `TracerProvider` registrado (tests, `OTEL_ENABLED=false`) el span es inerte y `span.set_attribute(...)` es no-op → los nodos siguen siendo testeables sin setup OTel (R3). Los use cases NO cambian (siguen con `ainvoke`); `astream_events` queda RECHAZADO (rompía la anidación de spans auto bajo el nodo).

### AD-B7-2 (elaboración) — Tres puntos de anclaje no solapados
(1) span LLM en `ClaudeAdapter` [`infrastructure/`] — tokens/model/latency; (2) spans por nodo inline en `rag/nodes/*` — atributos del delta de cada nodo; (3) span raíz `rag.pipeline` en `query.py`/`validate.py` — atributos del state final + `project.id`/`org.id` de los `Claims`. Detalle de qué atributo sale de dónde: §4.

### AD-B7-3 (elaboración) — El boundary OTel se enforce con un test de pureza custom, NO con import-linter
Ver §0.2. `import-linter` NO sirve: con `include_external_packages=true`, los contratos `forbidden` solo aceptan nombres TOP-LEVEL de paquetes externos, no subpaquetes (`uv run lint-imports` aborta con `"Invalid forbidden module opentelemetry.exporter: subpackages of external packages are not valid"`); y forbidear el top-level `opentelemetry` completo rompe AD-B7-1 (`opentelemetry.trace` en `rag/`). Solución: `tests/unit/test_otel_purity.py` (AST-walk de `mobeats_kb.rag/application/ports/domain`) asserta que ninguno importa `opentelemetry.sdk` ni `opentelemetry.exporter`, permitiendo `opentelemetry.trace`/`opentelemetry.context`. `import-linter` queda SIN CAMBIOS para OTel.

### AD-B7-4 (elaboración) — Exporter OTLP gRPC :4317
`OTLPSpanExporter` de `opentelemetry.exporter.otlp.proto.grpc.trace_exporter`, endpoint desde `settings.otel_otlp_endpoint` (default apunta al collector :4317). gRPC es el transporte por defecto del Collector.

### AD-B7-5 (elaboración) — SQLAlchemy instrumentor, NO asyncpg
`SQLAlchemyInstrumentor().instrument(engine=get_engine().sync_engine)`. Todas las queries pasan por el `async_sessionmaker` (confirmado: `query.py`/`validate.py` abren la sesión vía `get_sessionmaker()`). NO se agrega `opentelemetry-instrumentation-asyncpg` (evita doble conteo, R5). El acceso crudo en `tenant_guc.py` (`set_tenant_guc(conn, claims)`) viaja sobre la misma conexión SQLAlchemy → queda bajo el span de SQLAlchemy.

### AD-B7-6/7/8 (elaboración) — Helm doble toggle + service.name por workload
Ver §5. `signoz.enabled` (subchart completo, solo full), `otelCollector.enabled` (colector liviano, entra en minimal), `OTEL_SERVICE_NAME` inline por deployment, resto vía `envFrom`. El código RAG corre HOY DENTRO del proceso `api` (hereda su `TracerProvider`). `charts/mobeats-kb/templates/rag-deployment.yaml` es un Deployment standalone, pero su entrypoint `["uv","run","python","-m","mobeats_kb.rag"]` NO tiene `__main__.py` → CrashLoopBackOff (stub no funcional hoy). El `OTEL_SERVICE_NAME=mobeats-kb-rag` del rag-deployment es COSMÉTICO hasta que exista un entrypoint real.

---

## 2. Settings — campos nuevos (F1)

Se agregan a `mobeats_kb/api/settings.py` (clase `Settings`, `BaseSettings`, `env_prefix=""`, `case_sensitive=False`). El nombre del env var deriva del nombre del campo en mayúsculas (`otel_otlp_endpoint` → `OTEL_OTLP_ENDPOINT`), idéntico al patrón existente (`oidc_issuer` → `OIDC_ISSUER`). Bloque nuevo, ubicado tras la sección OpenSearch:

```python
    # --- OpenTelemetry / observabilidad (B7) --------------------------------- #
    # OTEL_ENABLED=false desactiva TODO el bootstrap (rollback nivel 1 + tests sin
    # colector). configure_otel() hace short-circuit en la primera línea (§1).
    otel_enabled: bool = False
    # Endpoint OTLP gRPC del collector (puerto 4317, AD-B7-4). En K8s viene del
    # ConfigMap mobeats-kb-otel-config (OTEL_EXPORTER_OTLP_ENDPOINT mapea acá vía
    # alias; ver nota abajo). Default local: el collector in-cluster.
    otel_otlp_endpoint: str = "http://mobeats-kb-otel-collector:4317"
    # service.name del Resource. DIFIERE por deployment (api/worker/rag) → en K8s
    # llega como env inline OTEL_SERVICE_NAME por workload (AD-B7-7), NO del ConfigMap.
    otel_service_name: str = "mobeats-kb-api"
    # deployment.environment del Resource (local / aws / test). Reusa global.env.
    environment: str = "local"
```

**Tipos/defaults**: `otel_enabled: bool = False` (apagado por defecto — fail-safe, la app corre idéntica sin OTel); `otel_otlp_endpoint: str`; `otel_service_name: str = "mobeats-kb-api"`; `environment: str = "local"`.

**Nota de mapeo de env var (alias)**: el estándar OTel usa `OTEL_EXPORTER_OTLP_ENDPOINT` y `OTEL_SERVICE_NAME` (los auto-instrumentors y el SDK los leen directo del entorno). Para que `Settings` los capture sin renombrar, se usan dos alias pydantic en estos dos campos (no en `otel_enabled`/`environment`, que son nuestros):

```python
    from pydantic import Field
    otel_otlp_endpoint: str = Field(
        default="http://mobeats-kb-otel-collector:4317",
        validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )
    otel_service_name: str = Field(
        default="mobeats-kb-api",
        validation_alias="OTEL_SERVICE_NAME",
    )
```

Así el ConfigMap setea `OTEL_EXPORTER_OTLP_ENDPOINT` (nombre estándar, también consumido por cualquier auto-instrumentation que lea env directo) y `Settings.otel_otlp_endpoint` lo recibe igual. `environment` se alimenta de `APP_ENV` (que los deployments ya inyectan, ver §5) vía `validation_alias="APP_ENV"`.

**Nota (W10) sobre `validation_alias`**: un campo de `Settings` con `validation_alias` explícito se puebla SOLO por ese alias, no por el nombre del campo. Concretamente: `otel_otlp_endpoint` se puebla SOLO por `OTEL_EXPORTER_OTLP_ENDPOINT` (no por `OTEL_OTLP_ENDPOINT`); `otel_service_name` SOLO por `OTEL_SERVICE_NAME`; y `environment` SOLO por `APP_ENV` (`ENVIRONMENT` ya NO funcionaría una vez agregado el alias). Tenerlo presente al overridear en tests.

Los tests overridean estos campos vía env var + `get_settings.cache_clear()` (patrón existente documentado en el docstring de `get_settings`).

---

## 3. Bootstrap — `api/telemetry.py` (F1)

Módulo NUEVO `mobeats_kb/api/telemetry.py`. Está en la capa `api` → puede importar el SDK (§0.1). Responsabilidad ÚNICA: construir y registrar el pipeline de tracing del proceso, e instrumentar el `app` de FastAPI.

### 3.1. Firma e idempotencia

```python
def configure_otel(app: FastAPI | None = None, *, service_name: str | None = None) -> None:
    """Bootstrap OTel para el proceso actual. Idempotente. No-op si OTEL_ENABLED=false.

    - app=None → modo worker (sin FastAPIInstrumentor; solo provider + auto-instrumentation).
    - service_name override → permite que el worker pase 'mobeats-kb-worker' sin depender
      del Settings (AD-B7-7: el service.name difiere por workload).
    """
```

Estructura interna (orden estricto):

```python
from __future__ import annotations

import threading
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

from mobeats_kb import __version__          # reconciliado a la única fuente de verdad (W1)
from mobeats_kb.api.settings import get_settings

_CONFIGURED = False
_LOCK = threading.Lock()


def configure_otel(app: Any = None, *, service_name: str | None = None) -> None:
    global _CONFIGURED
    settings = get_settings()

    # (1) short-circuit del flag — rollback nivel 1 (proposal §rollback)
    if not settings.otel_enabled:
        return

    # (2) idempotencia — se llama desde lifespan/_worker_startup; nunca duplicar provider
    with _LOCK:
        if not _CONFIGURED:
            resource = Resource.create({
                "service.name": service_name or settings.otel_service_name,
                "service.version": __version__,              # de mobeats_kb.__version__ — reconciliado (ver nota)
                "deployment.environment": settings.environment,
            })
            provider = TracerProvider(resource=resource)
            exporter = OTLPSpanExporter(endpoint=settings.otel_otlp_endpoint)
            provider.add_span_processor(BatchSpanProcessor(exporter))
            trace.set_tracer_provider(provider)
            _CONFIGURED = True
            _install_auto_instrumentation()   # §4 (DB/Redis/httpx/OpenSearch)

    # (3) FastAPIInstrumentor — fuera del lock de provider; idempotente por app
    if app is not None:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        FastAPIInstrumentor.instrument_app(app)
```

**Idempotencia (doble guarda)**: `_CONFIGURED` + `_LOCK` evitan registrar dos `TracerProvider` (OTel emite un warning y descarta el segundo `set_tracer_provider`, pero no queremos depender de ese comportamiento). `FastAPIInstrumentor.instrument_app(app)` es por-instancia y ya es idempotente del lado de OTel. El gate F1 incluye un test que llama `configure_otel(app)` dos veces y asserta UN solo provider.

**`service.version`**: `src/mobeats_kb/__init__.py` YA define `__version__ = "0.1.0"`. Hay 3+ fuentes divergentes hoy: `__init__.py=0.1.0`, `main.py` línea 66=`0.3.1`, `pyproject.toml=0.7.0`, target del CHANGELOG=`0.8.0`. NO se "introduce" `__version__` — se RECONCILIA: se actualiza la constante existente `mobeats_kb.__version__` (a `0.8.0`), se actualiza el hardcode de `main.py` para consumir `mobeats_kb.__version__`, y `telemetry.py` consume el mismo `__version__` en `Resource(service.version)`. Una sola fuente de verdad. (Detalle de la reconciliación: ver §7.)

### 3.2. Orden de invocación

**Deployment api/rag (`api/main.py`)**: `configure_otel(app)` se invoca **después** de construir `app = FastAPI(...)` y **antes** de `register_exception_handlers(app)` / `include_router(...)`. Razón: `FastAPIInstrumentor.instrument_app` debe envolver el app antes de que se agreguen middlewares/routers que el span HTTP debe abarcar. Ubicación exacta: justo después del bloque CORS (líneas 81-88), antes de `register_exception_handlers(app)` (línea 96). El `BatchSpanProcessor` exporta async → no bloquea el arranque ni el request (R8).

```python
# api/main.py — tras el add_middleware(CORS...), antes de register_exception_handlers:
from mobeats_kb.api.telemetry import configure_otel  # noqa: E402
configure_otel(app)   # no-op si OTEL_ENABLED=false
```

**Deployment worker (`infrastructure/adapters/queue/worker_settings.py`)**: en `_worker_startup(ctx)` (hook que arq ya invoca), como **primera** acción del startup, ANTES de construir los adapters (líneas 332+). Pasa `service_name="mobeats-kb-worker"` y `app=None`:

```python
async def _worker_startup(ctx: dict[str, Any]) -> None:
    from mobeats_kb.api.telemetry import configure_otel
    configure_otel(app=None, service_name="mobeats-kb-worker")  # primero — instrumenta antes de adapters
    ...  # resto del startup existente (redis_pool, sessionmaker, adapters)
```

El worker importa `configure_otel` desde `api/` — válido: `infrastructure` puede depender de `api`? NO en el contrato de layers (`api` es la capa MÁS alta, `infrastructure` no está en el contrato de layers en absoluto). **Verificación**: `infrastructure` NO figura en el contrato `layers` (solo `api/application/rag/ports/domain`) → el import `infrastructure → api.telemetry` no viola el layers contract (infrastructure está fuera de la jerarquía declarada). Y `api.telemetry` no importa `infrastructure` → sin ciclo. Confirmado seguro. (Alternativa si se quisiera cero acoplamiento: duplicar el bootstrap en `infrastructure/observability/`; se DESCARTA por DRY — el bootstrap es idéntico salvo el `service_name`, que ya se parametriza.)

---

## 4. Auto-instrumentación + Spans custom

### 4.1. Auto-instrumentación (F1) — `_install_auto_instrumentation()` en `telemetry.py`

Lista de instrumentors (AD-B7-5: SQLAlchemy, NO asyncpg). Cada `instrument()` se llama UNA vez tras armar el provider, dentro del guard `_CONFIGURED`:

| Instrumentor | Paquete (a `pyproject.toml`) | Dónde/cómo |
|--------------|------------------------------|------------|
| SQLAlchemy | `opentelemetry-instrumentation-sqlalchemy` | `SQLAlchemyInstrumentor().instrument(engine=get_engine().sync_engine)` — instrumenta el engine async vía su `sync_engine`. Cubre todas las queries (sessionmaker) + el `set_tenant_guc` crudo (misma conexión). |
| Redis | `opentelemetry-instrumentation-redis` | `RedisInstrumentor().instrument()` — global; cubre el blacklist auth (`ValkeyBlacklistAdapter`) y el pool arq. |
| httpx | `opentelemetry-instrumentation-httpx` | `HTTPXClientInstrumentor().instrument()` — global; cubre los embeddings Ollama (`ollama_adapter.py`). |
| OpenSearch | `opentelemetry-instrumentation-opensearch-py` | `OpenSearchInstrumentor().instrument()` — global; cubre `AsyncOpenSearch` (`opensearch_adapter.py`). |
| FastAPI | `opentelemetry-instrumentation-fastapi` (ya en pyproject, línea 23) | `FastAPIInstrumentor.instrument_app(app)` — por-app, en `configure_otel` (§3.1). |
| OTLP gRPC exporter | `opentelemetry-exporter-otlp-proto-grpc` | no es instrumentor; provee `OTLPSpanExporter` (§3.1). |

`get_engine()` (de `infrastructure/persistence/postgres/session.py`) lo importa `telemetry.py` (capa api → puede importar infra). El engine es lazy (`create_async_engine` no abre conexión); instrumentar el `sync_engine` no fuerza conexión.

**Span manual del job arq** (no existe contrib package de arq). Se inyecta en `_make_job_wrapper` (`worker_settings.py`, líneas 133-179) — el wrapper YA intercepta TODOS los jobs = punto central. Se abre un span alrededor del `await fn(ctx, **kwargs)`:

```python
# dentro de _wrapper, envolviendo la llamada a fn:
from opentelemetry import trace
_tracer = trace.get_tracer("mobeats_kb.worker")
async def _wrapper(ctx, **kwargs):
    with _tracer.start_as_current_span(f"arq.job.{getattr(fn, '__name__', 'unknown')}") as span:
        span.set_attribute("arq.job_id", ctx.get("job_id", "unknown"))
        span.set_attribute("arq.job_try", ctx.get("job_try", 0))
        try:
            return await fn(ctx, **kwargs)
        except Exception as exc:
            span.record_exception(exc)
            ... # dead-letter logic existente intacta
            raise
```

No-op si no hay provider (worker con `OTEL_ENABLED=false`). El span del job es el root para ese job; los spans auto de DB/Redis/httpx/OpenSearch dentro del ingest anidan bajo él.

`service.name` inline por workload: lo resuelve `configure_otel(service_name=...)` (api→default `mobeats-kb-api`; worker→`mobeats-kb-worker`). NO se mezcla en un ConfigMap compartido (AD-B7-7).

### 4.2. Span LLM en `ClaudeAdapter` (F2)

`infrastructure/adapters/llm/claude_adapter.py` — capa infra, sin restricción de imports. Se importa `from opentelemetry import trace` y `import time`. Punto clave de estructura (W2): `generate()`/`generate_tool()` HOY usan un `try/except` SIN `finally` que mapea y **re-lanza** las excepciones (`LLMUnavailableError`/`LLMResponseError`) DESDE el `except`. El span LLM debe **ENVOLVER** ese `try/except` existente (context manager): la excepción se lanza DENTRO del `with` y se registra automáticamente en `__exit__` del span; el `llm.latency_ms` se setea IGUAL en el path de error. NO se lee `resp.usage` después de un `except` que ya re-lanzó (en el path de error no hay `resp`). Atributos del PRD §7.2 capturados de `resp.usage` solo en el path de éxito (hoy DESCARTADO — R4):

```python
_tracer = trace.get_tracer("mobeats_kb.llm.claude")  # módulo-level

async def generate(self, system, messages, max_tokens=None, temperature=0.0) -> str:
    with _tracer.start_as_current_span("llm.generate") as span:   # envuelve el try/except existente
        span.set_attribute("llm.model", self._model)
        t0 = time.perf_counter()
        try:
            resp = await self._client.messages.create(...)   # igual que hoy
            # --- path de éxito: hay resp, leemos usage ---
            usage = resp.usage
            span.set_attribute("llm.input_tokens", usage.input_tokens)
            span.set_attribute("llm.output_tokens", usage.output_tokens)
            if (cr := getattr(usage, "cache_read_input_tokens", None)) is not None:
                span.set_attribute("llm.cache_read_input_tokens", cr)
            return "".join(b.text for b in resp.content if b.type == "text")
        except _anthropic_errors.RateLimitError as exc:
            raise LLMUnavailableError(str(exc)) from exc       # re-lanza DENTRO del with → __exit__ registra
        ...  # resto del mapeo de errores intacto (LLMResponseError, etc.) — todos re-lanzan dentro del with
        finally:
            # latency se setea SIEMPRE — también en el path de error (W2)
            span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
```

Las excepciones mapeadas (`LLMUnavailableError`/`LLMResponseError`) se re-lanzan DENTRO del `with`, de modo que el `__exit__` del span las registra (status ERROR) antes de que propaguen; el `finally` garantiza `llm.latency_ms` en ambos paths. La lectura de `usage` vive en el bloque `try` tras el `await` exitoso — nunca después de un `except` que ya re-lanzó. `cache_read_input_tokens` se obtiene con `getattr` defensivo (prompt caching está activo — `_system_with_cache` setea `cache_control: ephemeral`; el campo puede no venir en respuestas no-cacheadas).

Para `stream()` la estructura es DISTINTA (W3): `stream()` NO llama `messages.create()`; usa `async with self._client.messages.stream(...)` (context manager). El wrap de `stream()` envuelve ese `async with` y captura SOLO `llm.model` y `llm.latency_ms` — sin tokens (el `usage` llega en el evento `message_delta`, fuera del alcance de este wrap). Como los routers `/query`/`/validate` usan `generate`/`generate_tool` (no `stream`), `stream` no está en el hot path del MVP → tokens en stream queda para trabajo futuro. **NO se cambia la firma de `LLMPort`**: el span consume `resp.usage` in-situ, la aplicación no lo ve (R4).

### 4.3. Spans por nodo RAG inline (F2)

Patrón único para `rag/nodes/{query_analyzer,retriever,reranker,generator,validator}.py`. Cada nodo importa `from opentelemetry import trace`, declara `_tracer = trace.get_tracer(__name__)` a nivel módulo, y abre su span DENTRO del cuerpo del nodo (no en el factory), de modo que los spans auto-instrumentados que ocurren ahí (embedding httpx, retrieval SQLAlchemy, lexical OpenSearch) anidan bajo él:

```python
# retriever.py — dentro de make_retriever, en el cuerpo de async def retriever(state):
from opentelemetry import trace
_tracer = trace.get_tracer(__name__)

async def retriever(state: RAGState) -> dict[str, Any]:
    with _tracer.start_as_current_span("rag.retriever") as span:
        span.set_attribute("rag.node", "retriever")
        embedding_result = await embedding.embed(state["question"])   # span httpx anida acá
        qvec = embedding_result.values
        semantic_hits, lexical_hits = await asyncio.gather(...)        # spans SQLAlchemy + OpenSearch anidan acá
        span.set_attribute("rag.semantic_hits_count", len(semantic_hits))
        span.set_attribute("rag.lexical_hits_count", len(lexical_hits))
        span.set_attribute("rag.embed_model", getattr(embedding, "_model", "bge-m3"))
        return {"semantic_hits": semantic_hits, "lexical_hits": lexical_hits}
```

Convención de nombres: `rag.<nodo>`. Atributos por nodo (del PRD §7.2 + observables del delta de cada nodo — todos verificados contra el código real del nodo):

| Nodo | Span | Atributos (origen en el código) |
|------|------|----------------------------------|
| `query_analyzer` | `rag.query_analyzer` | `rag.node`, `rag.intent` (de `result["intent"]`) |
| `retriever` | `rag.retriever` | `rag.node`, `rag.semantic_hits_count` (`len(semantic_hits)`), `rag.lexical_hits_count` (`len(lexical_hits)`), `rag.embed_model` |
| `reranker` | `rag.reranker` | `rag.node`, `rag.rrf_k=60` (`_K`), `rag.fused_unique_count` (`len(reranked_chunks)`), `rag.confidence` (`confidence` ya calculado) |
| `generator` | `rag.generator` | `rag.node` (el span LLM de `ClaudeAdapter` anida bajo este al llamar `llm.generate`) |
| `validator` | `rag.validator` | `rag.node`, `rag.is_valid` (`result.get("is_valid")`), `rag.issues_count` (`len(issues)`) |

`set_attribute` con `None` no se permite en OTel → para `is_valid` (que puede ser `None`) se setea solo si no es None, o se castea a string. El span es no-op sin provider → tests existentes de nodos NO cambian (R3).

**Early-return (W9)**: `reranker.py` retorna temprano (línea ~106: `return {"reranked_chunks": [], "confidence": 0.0}`) cuando no hay ranked results; el `validator` también tiene paths de salida temprana. Los atributos del span (`rag.fused_unique_count` / `rag.confidence` en el reranker; los del validator) se setean ANTES del early-return — o, equivalentemente, DENTRO del `with` antes de cualquier `return` — de modo que el path sin resultados IGUAL emita los atributos (un span sin atributos en el camino vacío sería un agujero de observabilidad). El `with ... as span:` debe abarcar TODOS los `return` del nodo, no solo el camino feliz.

### 4.4. Span raíz `rag.pipeline` (F2)

En `api/routers/query.py` y `validate.py` (capa api — puede importar `opentelemetry.trace`). Envuelve el bloque `async with sm() as session:` ... `result = await uc.execute(...)`. Captura los atributos que solo viven en el router (Claims) y el state final:

```python
# query.py
from opentelemetry import trace
_tracer = trace.get_tracer("mobeats_kb.rag.pipeline")

async def query_knowledge_base(body, claims, sm, llm, embedding, search):
    with _tracer.start_as_current_span("rag.pipeline") as span:
        span.set_attribute("project.id", body.project_id)
        span.set_attribute("org.id", claims.org_id)
        async with sm() as session:
            async with session.begin():
                ...
                result = await uc.execute(...)
        span.set_attribute("rag.chunks_retrieved", len(result.get("sources", [])))
        # rag.retrieval_latency_ms: medido con perf_counter alrededor de uc.execute
        # rag.faithfulness_score: NULL en runtime (RAGAS offline-only — R6). NO se setea
        #   el atributo (set_attribute(None) es inválido); se documenta en ADR-036.
    return QueryResponse(...)
```

- `project.id` ← `body.project_id`; `org.id` ← `claims.org_id` (NUNCA del body — invariante de seguridad existente).
- `rag.chunks_retrieved` ← `len(result["sources"])` (las sources del state final = chunks que sobrevivieron al rerank y citó el generator).
- `rag.retrieval_latency_ms` ← `perf_counter()` alrededor de `uc.execute()` (latencia del pipeline completo; el detalle por nodo ya está en los spans hijos).
- `rag.faithfulness_score` ← **null en runtime** (R6): NO se emite el atributo (RAGAS es offline-only, `eval/ragas_eval.py`). Documentado en ADR-036 + "Known limitations" del CHANGELOG.

`validate.py` es idéntico salvo que no hay `sources` para `chunks_retrieved`; usa `len(state.reranked_chunks)` si está disponible vía el result, o lo omite. El span `rag.pipeline` es el root del request bajo el span HTTP de FastAPI → jerarquía completa: `HTTP POST /query` → `rag.pipeline` → `rag.query_analyzer`/`rag.retriever`(→ SQLAlchemy/httpx/OpenSearch)/`rag.reranker`/`rag.generator`(→ `llm.generate`).

---

## 5. Helm — SigNoz subchart + OTel Collector + doble toggle (F0)

### 5.1. SigNoz como subchart (`Chart.yaml`)

Se agrega una quinta `dependency` siguiendo el patrón EXACTO de los cuatro subcharts existentes (`cloudnative-pg`, `opensearch`, `valkey`, `minio`) — `condition:` para gating, repo oficial, versión PINEADA (R7):

```yaml
  # SigNoz — APM/observability backend (ClickHouse + query-service + frontend).
  # Subchart oficial (https://charts.signoz.io). Gated por signoz.enabled — solo
  # perfil FULL (≥16 GB): ClickHouse pesa ~2-4 Gi, no entra en el budget 2 Gi del
  # minimal (AD-B7-6, R1). Versión pineada (verificar el chart vigente al implementar;
  # :latest PROHIBIDO por convención del chart — R7).
  - name: signoz
    repository: https://charts.signoz.io
    version: "~0.50.0"   # PLACEHOLDER — casi seguro NO resuelve (ver nota W7)
    condition: signoz.enabled
```

**Versión SigNoz (W7) — `~0.50.x` es PROVISORIO**: el pin `~0.50.x` es un PLACEHOLDER que casi seguro NO resuelve — las versiones reales del repo `charts.signoz.io` en 2026 están en `~0.67` / `~0.126`. En F0, ANTES de pinear: hacer `helm repo add signoz https://charts.signoz.io && helm repo update`, listar (`helm search repo signoz/signoz --versions`) y elegir una versión real verificada. El número `~0.50.x` queda como provisorio hasta esa verificación.

### 5.2. OTel Collector standalone (`otelCollector.enabled`)

Colector liviano (~256 Mi) que entra INCLUSO en minimal y exporta a un SigNoz externo o in-cluster. Imagen `otel/opentelemetry-collector-contrib` con tag PINEADO (`:latest` PROHIBIDO). Template NUEVO `templates/otel-collector.yaml` (first-party, patrón Keycloak/Ollama — Deployment + Service + ConfigMap del config del collector), gated por `if .Values.otelCollector.enabled`. Expone el receiver OTLP gRPC :4317 y exporta a SigNoz (`signoz.enabled`) o a un endpoint externo.

### 5.3. ConfigMap `mobeats-kb-otel-config` (`templates/configmaps.yaml`)

Bloque nuevo al final de `configmaps.yaml`, patrón IDÉNTICO a `mobeats-kb-ollama-config` (líneas 76-91). Solo config COMÚN (endpoint + resource attrs); `OTEL_SERVICE_NAME` NO va acá (difiere por workload — AD-B7-7):

```yaml
---
# ConfigMap: mobeats-kb-otel-config (B7, AD-B7-7)
# Config OTEL COMÚN a api/worker/rag. OTEL_SERVICE_NAME NO va acá (difiere por
# deployment → env inline por workload). Montado vía envFrom (patrón ollama-config).
apiVersion: v1
kind: ConfigMap
metadata:
  name: mobeats-kb-otel-config
  namespace: {{ .Values.global.namespace | default "mobeats-kb-local" }}
  labels:
    {{- include "mobeats-kb.labels" . | nindent 4 }}
    app.kubernetes.io/component: "otel"
data:
  OTEL_ENABLED: {{ .Values.observability.enabled | default false | quote }}
  OTEL_EXPORTER_OTLP_ENDPOINT: {{ .Values.observability.otlpEndpoint | default "http://mobeats-kb-otel-collector:4317" | quote }}
  OTEL_RESOURCE_ATTRIBUTES: "deployment.environment={{ .Values.global.env | default "local" }}"
```

`OTEL_ENABLED` se controla por `observability.enabled` → cuando está en false, el backend hace short-circuit (§3.1) aunque el ConfigMap exista. `OTEL_RESOURCE_ATTRIBUTES` es el mecanismo estándar OTel para resource attrs adicionales (el SDK lo lee del entorno).

### 5.4. Montaje en los 3 deployments

- **`api-deployment.yaml`**: agregar al bloque `envFrom` existente (líneas 52-54) un segundo `configMapRef: mobeats-kb-otel-config`, y un `env:` inline `OTEL_SERVICE_NAME: mobeats-kb-api`.
- **`worker-deployment.yaml`**: idéntico (envFrom + `OTEL_SERVICE_NAME: mobeats-kb-worker`).
- **`rag-deployment.yaml`**: HOY no tiene `envFrom` (líneas 18-34). En este pass RECIBE el `envFrom` (ollama-config + otel-config) por consistencia + `OTEL_SERVICE_NAME: mobeats-kb-rag`. (Nota W5: `charts/mobeats-kb/templates/rag-deployment.yaml` es un Deployment standalone, pero su entrypoint `["uv","run","python","-m","mobeats_kb.rag"]` NO tiene `__main__.py` → CrashLoopBackOff: es un stub NO funcional hoy. El código RAG corre DENTRO del proceso `api`. Por eso el `OTEL_SERVICE_NAME=mobeats-kb-rag` de este deployment es COSMÉTICO hasta que exista un entrypoint real; el wiring se agrega igual para cuando el pod standalone sea funcional.)

```yaml
# api-deployment.yaml — bloque env/envFrom resultante:
          env:
            - name: APP_ENV
              value: {{ .Values.global.env | default "local" | quote }}
            - name: OTEL_SERVICE_NAME
              value: "mobeats-kb-api"     # AD-B7-7: inline, difiere por workload
            ...  # external* existentes
          envFrom:
            - configMapRef:
                name: mobeats-kb-ollama-config
            - configMapRef:
                name: mobeats-kb-otel-config
```

### 5.5. Values nuevos + doble toggle en los 3 perfiles

Claves nuevas en `values.yaml` (defaults — todo OFF, fail-safe):

```yaml
# Observabilidad (B7) — backend OTel + collector + SigNoz. Default OFF.
observability:
  enabled: false                                          # → OTEL_ENABLED del ConfigMap
  otlpEndpoint: "http://mobeats-kb-otel-collector:4317"   # AD-B7-4

otelCollector:
  enabled: false
  image:
    repository: otel/opentelemetry-collector-contrib
    tag: "0.110.0"          # PIN — :latest PROHIBIDO (R7). Confirmar al implementar.
    pullPolicy: IfNotPresent
  resources:
    requests: { memory: "128Mi", cpu: "50m" }
    limits:   { memory: "256Mi", cpu: "200m" }   # ~256Mi ADITIVO sobre los 2Gi de data-services (W8)

signoz:
  enabled: false            # subchart completo (ClickHouse) — solo perfil full
```

Doble toggle por perfil:

| Perfil | `observability.enabled` | `otelCollector.enabled` | `signoz.enabled` | Racional |
|--------|-------------------------|--------------------------|-------------------|----------|
| `values.yaml` (defaults) | false | false | false | fail-safe; `helm lint` sin `-f` no nil-pointea |
| `values-local-minimal.yaml` | false (on para B7 dev) | true (puede prenderse) | **false** (ya existe stub línea 208) | collector ~256Mi ADITIVO sobre los 2Gi de data-services (suma ~2.3Gi), dentro de los 8GB de Docker Desktop; ClickHouse NO (~2-4Gi, R1) (W8) |
| `values-local.yaml` (full) | true | true | true | ≥16 GB: stack completo |
| `values-aws.yaml` | true | true (o export directo) | false | SigNoz Cloud/CloudWatch en B8 — collector exporta afuera |

El stub `signoz.enabled: false` ya presente en `values-local-minimal.yaml` (línea 208) se mantiene; se le agregan `observability.*` y `otelCollector.*`. `values-local.yaml` y `values-aws.yaml` reciben el bloque completo con los toggles de su perfil. Imágenes SIEMPRE pineadas (`:latest` PROHIBIDO — R7): collector `0.110.0` (confirmar vigente al implementar F0); subchart SigNoz `~0.50.0` es un PLACEHOLDER que casi seguro NO resuelve (versiones reales `~0.67`/`~0.126` en 2026, W7) → elegir una versión real verificada con `helm search repo signoz/signoz --versions` en F0.

---

## 6. Estrategia de test (Strict TDD)

Test runner: `uv run pytest` con testcontainers (`TESTCONTAINERS_RYUK_DISABLED=true` en Windows). Gate de cobertura por módulo B7: `-o addopts="" --cov=<módulo> --cov-branch --cov-fail-under=80` (patrón documentado en pyproject líneas 118-127; el `-o addopts=""` neutraliza el `--cov=mobeats_kb` global para medir SOLO el módulo bajo gate).

### 6.1. Spans unitarios — `InMemorySpanExporter` + TracerProvider de test

Fixture compartido (en `tests/conftest.py` o `tests/unit/observability/conftest.py`):

```python
import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

@pytest.fixture
def span_exporter():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))  # SimpleSpanProcessor = export síncrono (no Batch) → asserts inmediatos
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
```

Con este fixture, los tests RED→GREEN por punto de anclaje:
- **Nodos RAG**: instanciar el nodo (factory con mocks de ports), `await node(state)`, assertar `exporter.get_finished_spans()` contiene `rag.<nodo>` con los atributos esperados (`rag.semantic_hits_count`, etc.). RED: el nodo no abre span → 0 spans. GREEN: abre el span con los atributos.
- **Span LLM**: mock de `AsyncAnthropic` que devuelve un `resp` con `usage` fake (input/output/cache_read tokens), assertar el span `llm.generate` con `llm.input_tokens`/`llm.output_tokens`/`llm.model`. (Fixtures W11: usar el modelo default real `claude-sonnet-4-6` — NO `claude-3-7-sonnet-20250219` — en los mocks; son fixtures mockeados que no rompen, pero se alinean para evitar falsas alarmas.)
- **Span `rag.pipeline`**: test de router con `uc.execute` mockeado, assertar `project.id`/`org.id`/`rag.chunks_retrieved`.
- **Conditional-routing — exclusividad de ruteo (W6)**: UN escenario que asserte la exclusividad que `graph.py route_after_rerank` impone (query→generator, validate→validator). Una `/query` produce una traza con `rag.generator` y NO `rag.validator`; una `/validate` produce `rag.validator` y NO `rag.generator`. Assertar contra `exporter.get_finished_spans()` la presencia del span correcto y la AUSENCIA del otro. (Fixtures W11: `intent` en `{query, validate}` — NO `"factual"`.)

**Testabilidad sin provider (R3)**: los tests EXISTENTES de nodos (que NO usan el fixture) siguen verdes — sin `TracerProvider`, `trace.get_tracer(__name__).start_as_current_span(...)` es no-op, `set_attribute` no falla. Se agrega UN test por nodo que verifica el span; el resto de la suite no toca nada.

### 6.2. Bootstrap (`configure_otel`)
- Test idempotencia: `configure_otel(app)` dos veces → un solo provider registrado (patchear `trace.set_tracer_provider` y contar llamadas, o assertar `_CONFIGURED`).
- Test short-circuit: `OTEL_ENABLED=false` (env + `get_settings.cache_clear()`) → `configure_otel(app)` NO registra provider ni instrumenta (mock de `set_tracer_provider` no llamado).
- Test resource: `OTEL_ENABLED=true` → el `Resource` tiene `service.name`/`service.version`/`deployment.environment`.

### 6.3. Auto-instrumentación (F1 gate)
Test de integración: levantar `app` con `OTEL_ENABLED=true` apuntando a un `InMemorySpanExporter` (NO un colector real — el exporter en memoria reemplaza el `OTLPSpanExporter` vía fixture/monkeypatch del provider). Hacer un `POST /query` contra testcontainers (Postgres + OpenSearch) y assertar que `get_finished_spans()` contiene: span HTTP de FastAPI (root) + spans hijos SQLAlchemy + OpenSearch (+ httpx si Ollama mockeado). Verifica la anidación (parent span id).

### 6.4. Helm (F0 gate)
`helm lint` (contra `values.yaml` y cada perfil con `-f`) exit 0; `helm template -f values-local.yaml` renderiza el subchart SigNoz, el Deployment/Service del collector, el ConfigMap `mobeats-kb-otel-config`, y los `envFrom`+`OTEL_SERVICE_NAME` en los 3 deployments; `helm template -f values-local-minimal.yaml` renderiza el collector pero NO el subchart SigNoz (assertar ausencia de recursos ClickHouse). Sin tráfico de app todavía.

### 6.5. Frontera (F2 gate)
El boundary OTel se enforce con `tests/unit/test_otel_purity.py` (NO con import-linter — ver §0.2). El test hace un AST-walk de los imports de los módulos de `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain` y asserta que ninguno importa `opentelemetry.sdk` ni `opentelemetry.exporter` (permitiendo `opentelemetry.trace` / `opentelemetry.context`). Parte de la suite Strict TDD en CI.

- `uv run lint-imports` → 3 contratos KEPT, SIN CAMBIOS para OTel (sigue cubriendo los vendor SDKs top-level: `anthropic`/`sqlalchemy`/`jose`/etc.).
- `uv run pytest tests/unit/test_otel_purity.py` → VERDE: ningún módulo puro importa el SDK/exporter.
- Test adversarial: plantar `import opentelemetry.sdk` (o `opentelemetry.exporter.*`) en un nodo `rag/` → `test_otel_purity` DEBE fallar (confirma la red de seguridad R2). NOTA: `lint-imports` NO detecta esto — import-linter no puede forbidear sub-paquetes externos; por eso el enforcement es el test de pureza.

---

## 7. Mapeo a fases F0..F3 (cada una con su gate)

| Fase | Capability (spec) | Entregable | Gate verificable |
|------|-------------------|------------|------------------|
| **F0** | `signoz-helm-deploy` | Subchart SigNoz en `Chart.yaml`; `templates/otel-collector.yaml`; ConfigMap `mobeats-kb-otel-config`; `envFrom`+`OTEL_SERVICE_NAME` en api/worker/rag deployments; `observability.*`/`otelCollector.*`/`signoz.*` en los 4 values. | `helm lint` + `helm template` (full y minimal) verdes; collector renderiza en ambos perfiles, SigNoz solo en full; SigNoz UI alcanzable (port-forward); receiver OTLP activo en el log del collector. Sin tráfico de app. |
| **F1** | `otel-bootstrap` + `auto-instrumentation` | `api/telemetry.py` (`configure_otel`); campos Settings; invocación en `main.py` + `_worker_startup`; instrumentors SQLAlchemy/Redis/httpx/OpenSearch; span del job arq en `_make_job_wrapper`; deps nuevas en `pyproject.toml`. | `POST /query` con `OTEL_ENABLED=true` genera traza con span HTTP root + hijos auto (SQLAlchemy/Redis/httpx/OpenSearch) — asserted vía `InMemorySpanExporter` (§6.3). Test idempotencia + short-circuit verdes. Cobertura `telemetry.py` ≥ 80%. |
| **F2** | `custom-spans-llm-rag` | Span LLM en `ClaudeAdapter` (tokens/model/latency); spans inline `rag.<nodo>` en los 5 nodos; span raíz `rag.pipeline` en `query.py`/`validate.py`; `tests/unit/test_otel_purity.py` (boundary OTel — §0.2). NINGÚN cambio a import-linter para OTel. | Traza E2E muestra `rag.pipeline` → spans por nodo → spans auto bajo el nodo → span LLM con tokens. `uv run lint-imports` 3 contratos KEPT SIN CAMBIOS (vendor SDKs top-level) + `test_otel_purity` VERDE (§6.5). Cobertura de los puntos de span ≥ 80%. |
| **F3** | (cierre — sin spec de comportamiento) | Verificación E2E del entregable; reconciliación de `service.version` a una sola fuente (`mobeats_kb.__version__` → `0.8.0`, consumido por `main.py` + `telemetry.py`, W1); ADR-035 (deploy SigNoz/collector — doble toggle, ClickHouse footprint, gRPC vs HTTP); ADR-036 (frontera OTel + pureza hexagonal — auto vs custom, `astream_events` rechazado, enforcement del boundary OTel vía test de pureza custom y NO import-linter, faithfulness null); CHANGELOG `[0.8.0]` + "Known limitations". | Query real → traza distribuida completa en SigNoz con spans RAG + LLM y atributos del PRD §7.2; ADR-035 + ADR-036 escritos (formato ADR-014/naming §5); CHANGELOG `[0.8.0]`; `lint-imports` (KEPT sin cambios) + `pytest` (incluido `test_otel_purity`) verdes (cobertura módulos B7 ≥ 80%). |

---

## Decisiones menores ABIERTAS (a resolver en apply / tasks)

1. **`service.version` single source of truth (W1 — RECONCILIAR, no introducir)**: `src/mobeats_kb/__init__.py` YA define `__version__ = "0.1.0"`. Hay 3+ fuentes divergentes hoy: `__init__.py=0.1.0`, `main.py` línea 66=`0.3.1`, `pyproject.toml=0.7.0`, target del CHANGELOG=`0.8.0`. NO se "introduce" la constante — se RECONCILIA: actualizar `mobeats_kb.__version__` a `0.8.0`, hacer que `main.py` consuma `mobeats_kb.__version__` (en vez del hardcode `0.3.1`), y que `telemetry.py` consuma el mismo `__version__` en `Resource(service.version)`. Alternativa (a evaluar en apply): leer de `importlib.metadata.version("mobeats-kb")` — requiere alinear también `pyproject.toml` (`0.7.0` → `0.8.0`). A confirmar en apply.
2. **Versiones pineadas exactas**: subchart SigNoz `~0.50.0` y collector `0.110.0` son placeholders — confirmar las versiones estables vigentes al ejecutar F0 (R7). El PIN es obligatorio; el número se valida al implementar.
3. **`stream()` tokens**: F2 captura model/latency en `stream()` pero NO tokens (el usage llega en `message_delta`). Como `/query` y `/validate` usan `generate`/`generate_tool` (no `stream`), se deja fuera del MVP; nota para trabajo futuro.

---

## Próximo paso
4 specs (`otel-bootstrap`, `auto-instrumentation`, `custom-spans-llm-rag`, `signoz-helm-deploy`) con requirements + scenarios verificables (pytest + `InMemorySpanExporter` + helm lint/template). Luego tasks por fase (F0-F3, cada una con su gate).
