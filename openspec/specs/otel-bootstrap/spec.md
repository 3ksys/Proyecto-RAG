# Spec: otel-bootstrap

> **Capability:** `otel-bootstrap`
> **Origen:** `openspec/changes/bloque-7-observabilidad/specs/otel-bootstrap/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-7-observabilidad`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing` (antes de los requirements); `Comportamiento diferido (NO en esta capability)` (DESPUÉS de los requirements)
>
> **Modificado por `query-latency-baseline`** (carril Chico, archivado el 2026-10-06). **Modifico 2**: `configure-otel-construye-provider-y-resource-cuando-enabled` (timeout de export explicito y acotado; `http://` exporta por gRPC sin TLS), `configure-otel-invocado-en-worker-startup-antes-de-adapters` (`instrument_redis=False`). **Agrego 1**: `export-otlp-inalcanzable-no-degrada-la-api`.
> Delta de origen: `openspec/changes/archive/2026-10-06-query-latency-baseline/specs/otel-bootstrap/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-query-latency-baseline/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/query-latency-baseline/archive-report` (Engram).

| Campo | Valor |
|-------|-------|
| Capability | `otel-bootstrap` |
| Change | `bloque-7-observabilidad` |
| Fase | **F1** |
| Trazabilidad proposal | §F1 "Bootstrap OTel backend + auto-instrumentación HTTP/DB/Redis/httpx/OpenSearch"; AD-B7-1 (api inline en rag/), AD-B7-3 (test de pureza custom que prohibe opentelemetry.sdk/exporter en capas puras), AD-B7-4 (OTLP gRPC :4317), AD-B7-7 (service.name inline por workload), AD-B7-8 (rag comparte proceso con api) |
| Trazabilidad design | §2 (Settings nuevos), §3 (bootstrap `api/telemetry.py`), §3.1 (firma + idempotencia), §3.2 (orden de invocación en main.py y _worker_startup), §6.2 (tests de bootstrap) |
| PRD | §7.1 (OpenTelemetry SDK en todos los servicios), §2.2 (Observabilidad first — no afterthought), §10.1 DoD item 5 |
| Decisiones resueltas | AD-B7-1 (opentelemetry-api cross-cutting, no-op sin provider), AD-B7-3 (test de pureza custom pytest/AST que prohibe opentelemetry.sdk + opentelemetry.exporter en capas puras; import-linter sin cambios), AD-B7-4 (OTLP gRPC :4317), AD-B7-7 (OTEL_SERVICE_NAME inline por workload, resto envFrom ConfigMap), AD-B7-8 (rag comparte proceso api hoy) |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/telemetry.py` (NUEVO — `configure_otel()`), `apps/backend/src/mobeats_kb/api/settings.py` (4 campos nuevos), `apps/backend/src/mobeats_kb/api/main.py` (invocación configure_otel), `apps/backend/infrastructure/adapters/queue/worker_settings.py` (invocación en _worker_startup), `apps/backend/pyproject.toml` (deps nuevas OTel), `apps/backend/tests/unit/test_otel_purity.py` (NUEVO — test de pureza AST/AD-B7-3), `apps/backend/tests/unit/observability/` (tests nuevos bootstrap) |
| Depende de | B1 (cluster + chart), B3 (contrato HTTP frozen), B5 (pipeline RAG + ClaudeAdapter) |
| Habilita | `auto-instrumentation` (F1 — los instrumentors se instalan desde configure_otel), `custom-spans-llm-rag` (F2 — los spans de nodos/LLM/pipeline son no-op hasta que configure_otel registre el provider), `signoz-helm-deploy` (F0 — el ConfigMap K8s inyecta las Settings acá definidas) |
| Modo testing | **Strict TDD — pytest + InMemorySpanExporter + TracerProvider de test** — bootstrap con otel_enabled=true apunta a InMemorySpanExporter (no colector real); fixture en tests/unit/observability/conftest.py; tests corren con `uv run pytest` (TESTCONTAINERS_RYUK_DISABLED=true en Windows); cobertura telemetry.py ≥ 80% via `-o addopts="" --cov=mobeats_kb.api.telemetry --cov-branch --cov-fail-under=80` |

---

## Nota de testing

Esta capability define la frontera de instrumentación del proceso. Los tests DEBEN:

- Existir y fallar (RED) antes de que `api/telemetry.py` tenga implementación real; la implementación los hace pasar (GREEN).
- **Bootstrap**: patchear `trace.set_tracer_provider` + `get_settings` para controlar `otel_enabled`; assertar llamadas exactas.
- **Idempotencia**: llamar `configure_otel(app)` dos veces → assertar UN solo `set_tracer_provider`.
- **Short-circuit**: `otel_enabled=false` → assertar que `set_tracer_provider` NO es llamado.
- **Resource**: `otel_enabled=true` → assertar que el `Resource` contiene `service.name`, `service.version`, `deployment.environment` correctos.
- **Worker path**: `configure_otel(app=None, service_name="mobeats-kb-worker")` → assertar resource con ese `service.name`, sin `FastAPIInstrumentor.instrument_app`.
- Los tests DEBEN correr sin colector OTel real ni Kubernetes.
- Strict TDD: el test RED canónico es `test_configure_otel_does_not_register_provider_when_disabled` — falla porque `telemetry.py` aún no existe; la implementación lo hace pasar.

Runner:
```
uv run pytest tests/unit/observability/ -o addopts="" --cov=mobeats_kb.api.telemetry --cov-branch --cov-fail-under=80
```

---

## Requirements

### Requirement: settings-otel-campos-nuevos

`mobeats_kb/api/settings.py` MUST agregar 4 campos al bloque OTel de la clase `Settings`
(`BaseSettings`, `env_prefix=""`):

1. `otel_enabled: bool = False` — apagado por defecto (fail-safe; la app corre idéntica sin OTel). NO usa alias: su env var es `OTEL_ENABLED`.
2. `otel_otlp_endpoint: str` con `Field(default="http://mobeats-kb-otel-collector:4317", validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")` — el alias permite que el ConfigMap K8s use el nombre estándar OTel que los auto-instrumentors también leen del entorno.
3. `otel_service_name: str` con `Field(default="mobeats-kb-api", validation_alias="OTEL_SERVICE_NAME")` — difiere por deployment (api/worker/rag); llega como env inline por workload (AD-B7-7), NO del ConfigMap compartido.
4. `environment: str = "local"` con `Field(default="local", validation_alias="APP_ENV")` — alimenta `deployment.environment` del Resource OTel; reutiliza la env var `APP_ENV` que los deployments ya inyectan.

**Nota validation_alias (W10):** Un campo con `validation_alias` explícito se puebla ÚNICAMENTE por ese alias. Por ejemplo `environment` con `validation_alias="APP_ENV"` solo se popula con `APP_ENV=...` — settear `ENVIRONMENT=...` NO lo puebla. Lo mismo aplica a `otel_otlp_endpoint` (solo `OTEL_EXPORTER_OTLP_ENDPOINT`) y `otel_service_name` (solo `OTEL_SERVICE_NAME`). Tenerlo en cuenta al escribir tests y al configurar los deployments K8s.

Los tests MUST overridear estos campos vía env var + `get_settings.cache_clear()` (patrón existente).
MUST NOT cambiar ningún campo existente ni el comportamiento de Settings fuera de este bloque.
El contrato del backend (`/query`, `/validate`, `/sources`) MUST permanecer intacto — B7 es puramente aditivo.

#### Scenario: settings carga otel_enabled desde env var OTEL_ENABLED

- **GIVEN** env var `OTEL_ENABLED=true` seteada
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.otel_enabled` es `True`
- _Verificación pytest:_ `test_settings_loads_otel_enabled_from_env`

#### Scenario: settings usa OTEL_EXPORTER_OTLP_ENDPOINT como alias para otel_otlp_endpoint

- **GIVEN** env var `OTEL_EXPORTER_OTLP_ENDPOINT=http://custom-collector:4317`
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.otel_otlp_endpoint` es `"http://custom-collector:4317"`
- _Verificación pytest:_ `test_settings_otel_endpoint_alias_from_standard_env`

#### Scenario: settings usa OTEL_SERVICE_NAME como alias para otel_service_name

- **GIVEN** env var `OTEL_SERVICE_NAME=mobeats-kb-worker`
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.otel_service_name` es `"mobeats-kb-worker"`
- _Verificación pytest:_ `test_settings_service_name_alias_from_otel_env`

#### Scenario: settings usa APP_ENV como alias para environment

- **GIVEN** env var `APP_ENV=production`
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.environment` es `"production"`
- _Verificación pytest:_ `test_settings_environment_alias_from_app_env`

#### Scenario: defaults son fail-safe (otel_enabled=false, endpoint al collector in-cluster)

- **GIVEN** ninguna env var OTel seteada
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.otel_enabled` es `False`
- **AND** `settings.otel_otlp_endpoint` es `"http://mobeats-kb-otel-collector:4317"`
- **AND** `settings.otel_service_name` es `"mobeats-kb-api"`
- **AND** `settings.environment` es `"local"`
- _Verificación pytest:_ `test_settings_otel_defaults_are_fail_safe`

---

### Requirement: configure-otel-short-circuit-cuando-disabled

`mobeats_kb/api/telemetry.py` MUST exportar la función `configure_otel(app=None, *, service_name=None) -> None`.
Cuando `settings.otel_enabled` es `False`, MUST retornar inmediatamente sin ejecutar
ninguna operación de OTel: sin crear `TracerProvider`, sin registrar `BatchSpanProcessor`,
sin instanciar `OTLPSpanExporter`, sin llamar `trace.set_tracer_provider()`, y sin
invocar `FastAPIInstrumentor.instrument_app()` ni ningún otro instrumentor.
Esta es la ruta de rollback nivel 1 (proposal §rollback): con `OTEL_ENABLED=false`
la app corre idéntica a antes de B7 sin ningún overhead de telemetría.
El short-circuit MUST estar en la primera línea ejecutable de la función (antes de
construir cualquier objeto OTel), y MUST ser verificable sin mocks complejos.

#### Scenario: configure_otel no registra provider cuando otel_enabled es false

- **GIVEN** `settings.otel_enabled = False` (via monkeypatch o env + cache_clear)
- **AND** `trace.set_tracer_provider` espiado
- **WHEN** `configure_otel(app=MagicMock())`
- **THEN** `trace.set_tracer_provider` NO es llamado
- _Verificación pytest:_ `test_configure_otel_does_not_register_provider_when_disabled`

#### Scenario: configure_otel no instala FastAPIInstrumentor cuando otel_enabled es false

- **GIVEN** `settings.otel_enabled = False`
- **AND** `FastAPIInstrumentor.instrument_app` espiado
- **WHEN** `configure_otel(app=MagicMock())`
- **THEN** `FastAPIInstrumentor.instrument_app` NO es llamado
- _Verificación pytest:_ `test_configure_otel_skips_fastapi_instrumentor_when_disabled`

#### Scenario: configure_otel no instala instrumentors de DB/Redis/httpx/OpenSearch cuando disabled

- **GIVEN** `settings.otel_enabled = False`
- **AND** `SQLAlchemyInstrumentor`, `RedisInstrumentor`, `HTTPXClientInstrumentor`, `OpenSearchInstrumentor` espiados
- **WHEN** `configure_otel()`
- **THEN** ninguno de los 4 instrumentors llama `.instrument()`
- _Verificación pytest:_ `test_configure_otel_skips_all_instrumentors_when_disabled`

---

### Requirement: configure-otel-construye-provider-y-resource-cuando-enabled

Cuando `settings.otel_enabled` es `True`, `configure_otel()` MUST:
1. Crear un `Resource` con exactamente los atributos `service.name`, `service.version`, y `deployment.environment`.
2. `service.name` MUST ser `service_name` si fue pasado como parámetro; de lo contrario `settings.otel_service_name`.
3. `deployment.environment` MUST ser `settings.environment`.
4. Crear un `TracerProvider` con ese `Resource`.
5. Crear un `OTLPSpanExporter` con `endpoint=settings.otel_otlp_endpoint` y un **timeout explícito de
   10 segundos** (el deadline total de un export, reintentos incluidos). El valor MUST pasarse
   explícitamente al constructor y NO depender de la variable de entorno `OTEL_EXPORTER_OTLP_TIMEOUT`
   ni del default del SDK. Un endpoint con esquema `http://` MUST exportar por gRPC **sin TLS**; uno
   `https://`, con TLS.
6. Agregar un `BatchSpanProcessor` con ese exporter al provider.
7. Llamar `trace.set_tracer_provider(provider)` para registrar el provider globalmente.
8. Instalar los auto-instrumentors (ver capability `auto-instrumentation`): SQLAlchemy, httpx,
   OpenSearch y —solo si el parámetro `instrument_redis` es `True`, su default— Redis. La firma es
   `configure_otel(app=None, *, service_name=None, instrument_redis=True)`.
9. Si `app` no es `None`, llamar `FastAPIInstrumentor.instrument_app(app)`.

El `service.version` MUST provenir de `mobeats_kb.__version__` (única fuente de verdad — no hardcodeado; el apply RECONCILIA este valor, no lo introduce desde cero: `src/mobeats_kb/__init__.py` ya define `__version__` y DEBE actualizarse al valor canónico único). Esta capability MUST NOT cambiar por sí misma la firma del `LLMPort` ni los schemas de `/query`/`/validate`/`/sources`; los cambios a esos contratos los fijan sus propias capabilities.

(Previously: el punto 5 decía solo "Crear un `OTLPSpanExporter` con `endpoint=settings.otel_otlp_endpoint`"
— timeout implícito vía env/default del SDK y transporte sin especificar —, el punto 8 instalaba
Redis siempre, y la última oración era
"MUST NOT cambiar la firma del `LLMPort` ni los schemas", sin sujeto explícito.)

#### Scenario: configure_otel registra un TracerProvider con el Resource correcto cuando enabled

- **GIVEN** `settings.otel_enabled = True`, `settings.otel_service_name = "mobeats-kb-api"`, `settings.environment = "test"`
- **AND** `trace.set_tracer_provider` espiado para capturar el argumento
- **WHEN** `configure_otel()`
- **THEN** `trace.set_tracer_provider` es llamado exactamente una vez
- **AND** el `TracerProvider` pasado tiene un `Resource` con `service.name = "mobeats-kb-api"` y `deployment.environment = "test"`
- _Verificación pytest:_ `test_configure_otel_registers_provider_with_correct_resource`

#### Scenario: configure_otel usa service_name override cuando se pasa explícitamente

- **GIVEN** `settings.otel_enabled = True`, `settings.otel_service_name = "mobeats-kb-api"`
- **WHEN** `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **THEN** el Resource del provider tiene `service.name = "mobeats-kb-worker"` (no el de Settings)
- _Verificación pytest:_ `test_configure_otel_uses_service_name_override`

#### Scenario: configure_otel crea OTLPSpanExporter con el endpoint de Settings

- **GIVEN** `settings.otel_enabled = True`, `settings.otel_otlp_endpoint = "http://test-collector:4317"`
- **AND** `OTLPSpanExporter` espiado/mockeado para capturar kwargs
- **WHEN** `configure_otel()`
- **THEN** `OTLPSpanExporter` es instanciado con `endpoint="http://test-collector:4317"`
- _Verificación pytest:_ `test_configure_otel_creates_exporter_with_correct_endpoint`

#### Scenario: configure_otel pasa un timeout explícito de 10 s al exporter (new)

- **GIVEN** `settings.otel_enabled = True` y `OTEL_EXPORTER_OTLP_TIMEOUT=999` en el entorno
- **AND** `OTLPSpanExporter` espiado para capturar kwargs
- **WHEN** `configure_otel()`
- **THEN** `OTLPSpanExporter` recibe `timeout=10` (el env no lo gobierna)
- _Verificación pytest:_ `test_configure_otel_creates_exporter_with_explicit_bounded_timeout`

#### Scenario: un endpoint http:// exporta por gRPC sin TLS (new)

- **GIVEN** `settings.otel_otlp_endpoint = "http://signoz-dev.mobeats.io:4317"` y ninguna variable `OTEL_EXPORTER_OTLP_INSECURE`
- **WHEN** `configure_otel()` construye el exporter REAL (sin mock)
- **THEN** el exporter usa un canal gRPC inseguro (sin credenciales TLS)
- _Verificación pytest:_ `test_otlp_exporter_treats_http_endpoint_as_insecure_grpc` — nació verde
  (el SDK deriva `insecure` del esquema): es un pin contra una actualización del SDK, rojo por mutación
  pasando `insecure=False`

#### Scenario: configure_otel instala FastAPIInstrumentor cuando se pasa app

- **GIVEN** `settings.otel_enabled = True`
- **AND** `FastAPIInstrumentor.instrument_app` espiado
- **AND** `app = MagicMock()` (instancia fake de FastAPI)
- **WHEN** `configure_otel(app=app)`
- **THEN** `FastAPIInstrumentor.instrument_app` es llamado con `app`
- _Verificación pytest:_ `test_configure_otel_installs_fastapi_instrumentor_with_app`

#### Scenario: configure_otel NO instala FastAPIInstrumentor cuando app es None (modo worker)

- **GIVEN** `settings.otel_enabled = True`
- **AND** `FastAPIInstrumentor.instrument_app` espiado
- **WHEN** `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **THEN** `FastAPIInstrumentor.instrument_app` NO es llamado
- _Verificación pytest:_ `test_configure_otel_skips_fastapi_instrumentor_when_app_is_none`

---

### Requirement: configure-otel-es-idempotente

`configure_otel()` MUST ser idempotente: llamarla múltiples veces en el mismo proceso
MUST registrar el `TracerProvider` exactamente UNA vez. Una segunda llamada con
`otel_enabled=True` MUST ser no-op respecto al provider (no registrar un segundo provider,
no agregar un segundo `BatchSpanProcessor`). La idempotencia MUST implementarse con
una variable de módulo `_CONFIGURED: bool` protegida por un `threading.Lock` (`_LOCK`).
`FastAPIInstrumentor.instrument_app(app)` es idempotente por diseño del instrumentor OTel
(segunda llamada no duplica la instrumentación) — MUST delegarse al comportamiento nativo.
Esta garantía es crítica porque `configure_otel` puede ser llamada en el lifespan de FastAPI
y en tests que reutilizan el proceso.

#### Scenario: configure_otel llamada dos veces registra el provider solo una vez

- **GIVEN** `settings.otel_enabled = True`
- **AND** `trace.set_tracer_provider` espiado para contar llamadas
- **WHEN** `configure_otel(app=MagicMock())` es llamado dos veces consecutivas
- **THEN** `trace.set_tracer_provider` es llamado exactamente UNA vez (no dos)
- _Verificación pytest:_ `test_configure_otel_is_idempotent_registers_provider_once`

#### Scenario: configure_otel idempotencia se mantiene tras un reset del flag (test isolation)

- **GIVEN** `_CONFIGURED` reseteado a `False` (para aislar el test — via monkeypatch del módulo)
- **AND** `settings.otel_enabled = True`
- **WHEN** `configure_otel()` llamado una vez → `_CONFIGURED` es `True`
- **AND** `configure_otel()` llamado una segunda vez
- **THEN** `trace.set_tracer_provider` fue llamado exactamente UNA vez en total
- _Verificación pytest:_ `test_configure_otel_idempotency_with_module_flag_reset`

---

### Requirement: configure-otel-invocado-en-api-main-antes-de-routers

`mobeats_kb/api/main.py` MUST invocar `configure_otel(app)` después de construir
`app = FastAPI(...)` y DESPUÉS de `app.add_middleware(CORSMiddleware, ...)`,
pero ANTES de `register_exception_handlers(app)` y ANTES de cualquier `include_router(...)`.
Esta secuencia garantiza que `FastAPIInstrumentor` envuelva el app antes de que se
agreguen middlewares y routers que el span HTTP debe abarcar.
MUST importar `configure_otel` desde `mobeats_kb.api.telemetry`.
MUST NOT agregar ningún parámetro condicional ni try/except alrededor de la llamada —
`configure_otel` maneja su propio short-circuit internamente.
El contrato de los endpoints (`/query`, `/validate`, `/sources`, `/health`) MUST
permanecer idéntico — ningún schema, path ni método HTTP cambia.

#### Scenario: main.py llama configure_otel después de add_middleware y antes de include_router

- **GIVEN** `configure_otel` mockeado para no ejecutar nada
- **WHEN** se importa `mobeats_kb.api.main` (o se ejecuta el startup)
- **THEN** `configure_otel` es llamado con el objeto `app` de FastAPI
- **AND** el orden de llamadas es: `FastAPI(...)` → `add_middleware(CORS)` → `configure_otel(app)` → `register_exception_handlers` → `include_router`
- _Verificación pytest:_ `test_main_calls_configure_otel_in_correct_order`

#### Scenario: main.py importa configure_otel desde api.telemetry

- **GIVEN** `mobeats_kb/api/main.py`
- **WHEN** se analiza el árbol de imports del módulo
- **THEN** `from mobeats_kb.api.telemetry import configure_otel` está presente
- _Verificación pytest:_ `test_main_imports_configure_otel_from_telemetry` (import estático o grep en AST)

---

### Requirement: configure-otel-invocado-en-worker-startup-antes-de-adapters

`infrastructure/adapters/queue/worker_settings.py` MUST invocar `configure_otel`
como PRIMERA acción en `_worker_startup(ctx)`, antes de construir cualquier adapter
(redis_pool, sessionmaker, LLMAdapter, EmbeddingAdapter, etc.).
MUST pasar `app=None`, `service_name="mobeats-kb-worker"` e `instrument_redis=False` — de este
modo el Resource tiene `service.name = "mobeats-kb-worker"` (AD-B7-7), NO se instala
`FastAPIInstrumentor` (innecesario en el worker) y NO se instala `RedisInstrumentor` (el polling
ocioso de arq corre fuera de todo span de job; ver `auto-instrumentation`
§instrumentors-se-instalan-una-unica-vez-tras-el-provider).
MUST importar `configure_otel` desde `mobeats_kb.api.telemetry` dentro del cuerpo
de `_worker_startup` (import local, evita ciclos de import en el nivel de módulo).
MUST NOT modificar la lógica existente del startup (adapters, health checks, DLQ) —
solo agregar la llamada al inicio.

(Previously: MUST pasar `app=None` y `service_name="mobeats-kb-worker"`, sin `instrument_redis`:
el worker instalaba `RedisInstrumentor` como el api. Hallazgo RESILIENCE-002 del review 4R.)

#### Scenario: _worker_startup llama configure_otel como primera acción

- **GIVEN** `configure_otel` mockeado para capturar invocaciones
- **AND** `_redis_pool_factory`, `get_sessionmaker`, adaptadores mockeados
- **WHEN** `await _worker_startup(ctx={})`
- **THEN** `configure_otel` es llamado con `app=None` y `service_name="mobeats-kb-worker"`
- **AND** la llamada a `configure_otel` ocurre ANTES de cualquier operación sobre el context `ctx`
- _Verificación pytest:_ `test_worker_startup_calls_configure_otel_first`

#### Scenario: _worker_startup pasa service_name mobeats-kb-worker (no el default de Settings)

- **GIVEN** `settings.otel_service_name = "mobeats-kb-api"` (default de Settings)
- **AND** `configure_otel` espiado para capturar kwargs
- **WHEN** `await _worker_startup(ctx={})`
- **THEN** `configure_otel` es llamado con `service_name="mobeats-kb-worker"` (override explícito)
- _Verificación pytest:_ `test_worker_startup_passes_worker_service_name_to_configure_otel`

#### Scenario: _worker_startup no instala RedisInstrumentor (new)

- **GIVEN** `OTEL_ENABLED=true` y el `configure_otel` REAL, con los instrumentors mockeados
- **WHEN** `await _worker_startup(ctx={})`
- **THEN** `RedisInstrumentor().instrument` NO es llamado, y SQLAlchemy, httpx y aiohttp-client sí
- _Verificación pytest:_ `test_worker_startup_does_not_instrument_redis`

---

### Requirement: test-pureza-otel-prohibe-sdk-en-capas-puras

El boundary del SDK de OTel se enforce con un **test de pureza custom** (pytest + AST-walk),
NO con import-linter. Razón: con `include_external_packages=true`, los contratos `forbidden`
de import-linter solo aceptan nombres top-level de paquetes externos, no subpaquetes
(verificado empíricamente: `uv run lint-imports` aborta con "Invalid forbidden module
opentelemetry.exporter: subpackages of external packages are not valid"). Y forbidear el
top-level `opentelemetry` completo rompe AD-B7-1, que necesita `opentelemetry.trace` en `rag/`
(verificado: contrato BROKEN al plantar `from opentelemetry import trace` en un nodo). No existe
ninguna config `forbidden` que bloquee el SDK y permita la api a la vez.

**Solución:** un test pytest en `apps/backend/tests/unit/test_otel_purity.py` que recorre los
imports (AST-walk) de los módulos de `mobeats_kb.rag`, `mobeats_kb.application`,
`mobeats_kb.ports` y `mobeats_kb.domain` y asserta que ninguno importa `opentelemetry.sdk`
ni `opentelemetry.exporter` (permitiendo `opentelemetry.trace` / `opentelemetry.context`).
Enforcement real en CI (parte de la suite Strict TDD) que expresa EXACTO la frontera que
import-linter no puede.

**import-linter queda SIN CAMBIOS** (sigue cubriendo los vendor SDKs top-level:
anthropic/sqlalchemy/jose/etc.). AD-B7-1 se mantiene intacto: los nodos importan
`opentelemetry.trace` inline.

MUST NOT agregar `opentelemetry.sdk` ni `opentelemetry.exporter` a `forbidden_modules` de
`pyproject.toml` — ese approach falla técnicamente (verificado).

#### Scenario: test-pureza-otel-prohibe-sdk en rag/application/ports/domain sin SDK imports

- **GIVEN** ningún archivo en `apps/backend/src/mobeats_kb/rag/`, `apps/backend/src/mobeats_kb/application/`, `apps/backend/src/mobeats_kb/ports/`, `apps/backend/src/mobeats_kb/domain/` importa `opentelemetry.sdk.*` ni `opentelemetry.exporter.*`
- **WHEN** `uv run pytest tests/unit/test_otel_purity.py`
- **THEN** exit code 0 — todas las capas puras pasan la verificación AST
- _Verificación pytest:_ `test_rag_layers_do_not_import_otel_sdk`

#### Scenario: test-pureza-otel-prohibe-sdk FALLA si un nodo rag importa opentelemetry.sdk (test adversarial)

- **GIVEN** un archivo en `apps/backend/src/mobeats_kb/rag/nodes/` que contiene `import opentelemetry.sdk.trace`
- **WHEN** `uv run pytest tests/unit/test_otel_purity.py`
- **THEN** exit code != 0 — el test de pureza reporta la violación con el path del archivo
- _Verificación pytest:_ `test_rag_layers_do_not_import_otel_sdk` (falla con AssertionError indicando el archivo infractor)

#### Scenario: test-pureza-otel-prohibe-sdk permite opentelemetry.trace en rag/ (AD-B7-1 intacto)

- **GIVEN** un nodo en `apps/backend/src/mobeats_kb/rag/nodes/` que importa `from opentelemetry import trace`
- **WHEN** `uv run pytest tests/unit/test_otel_purity.py`
- **THEN** el test pasa (el AST-walk permite `opentelemetry.trace` y `opentelemetry.context` explícitamente)
- _Verificación pytest:_ `test_rag_layers_otel_trace_is_allowed`

---

### Requirement: export-otlp-inalcanzable-no-degrada-la-api

Con `OTEL_ENABLED=true`, un endpoint OTLP **inalcanzable** —conexión rechazada, host que no
resuelve, o IP que descarta paquetes en silencio (blackhole)— MUST NOT:

- impedir ni demorar el arranque de la app (`configure_otel` MUST retornar sin intentar conectar);
- bloquear el camino del request: abrir y cerrar spans MUST ser inmediato, porque el export ocurre
  fuera del hilo del event loop;
- cambiar la respuesta de `POST /query`: mismo status y mismo body que con OTel apagado;
- demorar el apagado del proceso más allá de lo que acota el SDK. Con a lo sumo un lote pendiente
  (≤ 512 spans, el `max_export_batch_size` del `BatchSpanProcessor`) y ningún export en curso, el
  apagado MUST terminar dentro del deadline del exporter (10 s) más un margen de 2 s.
  **Peor caso general: ~30 s.** Varios lotes pendientes, o un export en curso al llegar el apagado,
  encadenan un deadline de 10 s por export, y lo único que los corta es el join del hilo del
  procesador, fijo en 30 s (`BatchProcessor.shutdown(timeout_millis=30000)` del SDK 1.42.1). Tras
  el join el procesador deja de exportar y cierra el canal gRPC, lo que termina el export en curso.
  No se acota más por código: ni `BatchSpanProcessor.shutdown()` ni `TracerProvider.shutdown()`
  exponen ese valor, y pasarlo exigiría tocar un atributo privado del procesador. El chart no fija
  `terminationGracePeriodSeconds`, así que rige el default de Kubernetes, 30 s desde el SIGTERM: si
  el apagado del servidor más el del provider lo agotan, el kubelet manda SIGKILL y los spans
  pendientes se pierden, que es la pérdida aceptada abajo. No hace falta un grace period mayor: el
  provider se apaga en su `atexit`, después de que el servidor dejó de atender, así que ese SIGKILL
  solo interrumpe el export.

Los spans que no se pudieron exportar MAY perderse; perderlos es el comportamiento aceptado.

#### Scenario: emitir spans con el endpoint inalcanzable no bloquea

- **GIVEN** el pipeline de export que construye `configure_otel` (provider capturado espiando `trace.set_tracer_provider`), apuntando a un puerto local cerrado y, en una segunda parametrización, a un blackhole local: un servidor TCP del test que acepta la conexión y nunca responde
- **WHEN** se abren y cierran 500 spans
- **THEN** las 500 aperturas y cierres toman en total menos de 1 s
- _Verificación pytest:_ `test_span_emission_does_not_block_with_unreachable_otlp_endpoint` (`tests/unit/observability/test_otlp_export_resilience.py`)

#### Scenario: el apagado del provider está acotado con el endpoint inalcanzable

- **GIVEN** el mismo pipeline con UN lote pendiente (500 spans) hacia el blackhole local, y `OTEL_EXPORTER_OTLP_TIMEOUT=999` en el entorno
- **WHEN** se llama `provider.shutdown()`
- **THEN** retorna en menos de 12 s
- **AND** el servidor aceptó al menos una conexión: el export realmente colgó, no falló rápido
- _Verificación pytest:_ `test_provider_shutdown_is_bounded_with_unreachable_otlp_endpoint`. Rojo por
  mutación sin el `timeout=` explícito: el apagado tarda 30,0 s, el join del procesador. Antes usaba
  la IP `10.255.255.1`, que en un runner que la rechaza rápido pasaba sin medir el deadline
  (hallazgo RELIABILITY-003 del review)

#### Scenario: el peor caso declarado sigue siendo el del SDK

- **GIVEN** el SDK instalado
- **WHEN** se inspecciona la firma de `BatchProcessor.shutdown` y de `BatchSpanProcessor.shutdown`
- **THEN** el join por defecto es de 30.000 ms y `BatchSpanProcessor.shutdown()` no acepta un timeout
- _Verificación pytest:_ `test_sdk_caps_the_processor_shutdown_join_at_30_s` — pin: si una actualización
  del SDK cambia cualquiera de los dos, el peor caso de este requirement deja de ser cierto

#### Scenario: POST /query responde igual con el endpoint inalcanzable

- **GIVEN** la app con `OTEL_ENABLED=true` y el endpoint en un puerto local cerrado, con el grafo y los adapters falsos del harness de `/query`
- **WHEN** se hace `POST /query` diez veces
- **THEN** cada respuesta es 200 con el mismo body que la misma request con OTel apagado
- **AND** la mediana de latencia no supera la de OTel apagado en más de 100 ms
- _Verificación pytest:_ `test_post_query_answers_normally_with_unreachable_otlp_endpoint`

---

### Requirement: configure-otel-exporta-logs-correlacionados

Cuando `settings.otel_enabled` es `True`, `configure_otel()` MUST además construir un
`LoggerProvider` con el **mismo** `Resource` que el `TracerProvider`, un exportador OTLP de logs
(gRPC) con el mismo endpoint y el mismo timeout explícito de 10 s que el de trazas, y un procesador
por lotes; y MUST adjuntar al logger raíz un handler que exporte por ese provider, usando el paquete
`opentelemetry-instrumentation-logging` (dependencia nueva, versión alineada con el set de
instrumentaciones instalado, 0.63b1). MUST NOT usarse el `LoggingHandler` del SDK, deprecado en la
versión instalada (1.42.1). El handler MUST respetar el nivel de `LOG_LEVEL`. Los registros MUST
llevar `trace_id`/`span_id` cuando se emiten dentro de un span. Los loggers del propio exportador
(`opentelemetry.*`, `grpc`) MUST NOT exportarse, para no realimentar un fallo de export. Con
`otel_enabled = False` no se construye nada de esto. Aplica a API (`mobeats-kb-api`) y worker
(`mobeats-kb-worker`); la idempotencia de `configure_otel` MUST cubrir también el provider y el
handler de logs (uno solo por proceso).

#### Scenario: con OTel encendido se registra un LoggerProvider con el mismo Resource

- **GIVEN** `otel_enabled = True`, `service_name = "mobeats-kb-worker"` y el exportador de logs mockeado
- **WHEN** `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **THEN** existe un `LoggerProvider` cuyo `Resource` es igual al del `TracerProvider`, y el exportador recibió el endpoint de Settings y `timeout=10`
- _Verificación pytest:_ `test_configure_otel_registers_logger_provider_with_the_same_resource` — a crear (`tests/unit/observability/test_configure_otel_logs.py`)

#### Scenario: un log dentro de un span se exporta con su correlación

- **GIVEN** `configure_otel` real con exportadores en memoria de spans y de logs
- **WHEN** `logging.getLogger("mobeats_kb.x").warning("hola")` se emite dentro de un span
- **THEN** el registro exportado tiene el `trace_id` y `span_id` de ese span y `service.name` en su Resource
- _Verificación pytest:_ `test_log_record_emitted_inside_a_span_carries_trace_correlation` — a crear

#### Scenario: los loggers del exportador no se exportan

- **GIVEN** el mismo pipeline en memoria
- **WHEN** se loguea un `WARNING` en `opentelemetry.exporter.otlp` y en `grpc`
- **THEN** ninguno de los dos llega al exportador de logs
- _Verificación pytest:_ `test_exporter_own_loggers_are_not_exported` — a crear

#### Scenario: el nivel sigue a LOG_LEVEL

- **GIVEN** `LOG_LEVEL=WARNING` y el pipeline en memoria
- **WHEN** se emiten un `INFO` y un `WARNING` en `mobeats_kb.x`
- **THEN** solo se exporta el `WARNING`
- _Verificación pytest:_ `test_exported_log_level_follows_log_level_setting` — a crear

#### Scenario: idempotencia y apagado

- **GIVEN** `otel_enabled = True`
- **WHEN** `configure_otel()` se llama dos veces, y en otra corrida con `otel_enabled = False`
- **THEN** con OTel encendido hay un solo handler OTLP de logs en el logger raíz; apagado, ninguno y ningún `LoggerProvider`
- _Verificación pytest:_ `test_configure_otel_attaches_a_single_log_handler_and_none_when_disabled` — a crear

---

### Requirement: export-de-logs-inalcanzable-no-degrada-api-ni-worker

Con el endpoint OTLP inalcanzable (conexión rechazada o blackhole), el export de logs MUST NOT:
bloquear la emisión de un log (`logger.info` MUST retornar de inmediato), lanzar excepción al
código que loguea, impedir el arranque, ni cambiar la respuesta de `POST /query` ni el resultado de
un job. Con a lo sumo un lote pendiente por pipeline, el apagado de los dos providers MUST terminar
en menos de 24 s (2 × (10 s + 2 s)). El peor caso general queda por encima del grace period de 30 s
de Kubernetes; los logs y spans pendientes MAY perderse, que es la pérdida aceptada en
`export-otlp-inalcanzable-no-degrada-la-api`.

#### Scenario: emitir logs con el endpoint inalcanzable no bloquea

- **GIVEN** el pipeline real de logs hacia un puerto cerrado y, parametrizado, hacia un blackhole local
- **WHEN** se emiten 500 logs `WARNING`
- **THEN** tardan en total menos de 1 s y ninguno lanza
- _Verificación pytest:_ `test_log_emission_does_not_block_with_unreachable_otlp_endpoint` — a crear (`tests/unit/observability/test_otlp_export_resilience.py`)

#### Scenario: el apagado de los dos providers está acotado

- **GIVEN** un lote pendiente de spans y uno de logs hacia el blackhole local
- **WHEN** se apagan ambos providers
- **THEN** retorna en menos de 24 s
- _Verificación pytest:_ `test_log_and_trace_provider_shutdown_is_bounded_with_unreachable_endpoint` — a crear

#### Scenario: POST /query responde igual con logs encendidos y endpoint inalcanzable

- **GIVEN** la app con `OTEL_ENABLED=true` y el endpoint en un puerto local cerrado
- **WHEN** se hace `POST /query` diez veces
- **THEN** cada respuesta es 200 con el mismo body que con OTel apagado
- _Verificación pytest:_ `test_post_query_answers_normally_with_unreachable_otlp_endpoint` (existente, mismo archivo; con el pipeline de logs activo pasa a cubrir también este requirement)

---

## Comportamiento diferido (NO en esta capability)

| Comportamiento | Razón | Deferido a |
|---------------|-------|-----------|
| Auto-instrumentación SQLAlchemy/Redis/httpx/OpenSearch (`_install_auto_instrumentation()`) | Parte de F1 pero scope de la capability `auto-instrumentation` | Spec `auto-instrumentation` |
| Span manual del job arq en `_make_job_wrapper` | Worker instrumentation scope de `auto-instrumentation` | Spec `auto-instrumentation` |
| Spans por nodo RAG inline (`rag.query_analyzer`, `rag.retriever`, etc.) | F2, scope de `custom-spans-llm-rag` | Spec `custom-spans-llm-rag` |
| Span LLM en `ClaudeAdapter` (`llm.generate`) | F2, scope de `custom-spans-llm-rag` | Spec `custom-spans-llm-rag` |
| Span raíz `rag.pipeline` en `query.py`/`validate.py` | F2, scope de `custom-spans-llm-rag` | Spec `custom-spans-llm-rag` |
| SigNoz en Helm + doble toggle + ConfigMap K8s | F0, scope de `signoz-helm-deploy` | Spec `signoz-helm-deploy` |
| `rag.faithfulness_score` en runtime | La faithfulness es offline-only (`faithfulness_judged` de `mobeats_kb.infrastructure.ops.evaluate_answers`) | Trabajo futuro (post-B7, R6) |
| B7.4 OTel en frontend (Web Vitals + propagación W3C TraceContext) | Depende de B6 + cambio separado | B7.4 (change separado) |
| B7.5 Dashboards SigNoz + alertas P1/P2/P3 del PRD §7.3 | Requiere SigNoz estable con datos | B7.5 (change separado) |
| `service.version` reconciliada | `src/mobeats_kb/__init__.py` ya define `__version__ = "0.1.0"`; hay fuentes divergentes (init, main.py línea 66=0.3.1, pyproject=0.7.0). Apply DEBE reconciliar: actualizar `__version__` al valor canónico, corregir `main.py`, y consumir `mobeats_kb.__version__` en `Resource(service.version)`. No "introducir" — actualizar fuente existente. (design §7 decisión 1) |
