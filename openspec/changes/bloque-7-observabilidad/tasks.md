# Tasks — Bloque 7: Observabilidad (MVP traza E2E — SigNoz + OTel backend)

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-7-observabilidad` |
| Documento | Task Checklist |
| Estado | Ready for implementation |
| Fases | 4 (F0 Helm + F1 Bootstrap + F2 Custom spans + F3 Cierre) |
| Fecha | 2026-06-08 |
| Branch | `7_observabilidad` (desde `dev`) |
| Modo SDD | hybrid (openspec + engram) · Interactive |
| Depende de | **B1** (cluster K8s local + chart `mobeats-kb` + perfiles de values), **B3** (contrato HTTP frozen), **B5** (pipeline RAG real: nodos + `ClaudeAdapter`) |
| Habilita | B7.4 (OTel frontend), B7.5 (dashboards + alertas), B8 (export AWS) |
| "Done" significa | Gate F3 verde: query real → traza distribuida completa en SigNoz con spans RAG + LLM y atributos del PRD §7.2; `helm lint`/`template` verdes (todos los perfiles); `uv run pytest` verde (cobertura módulos B7 ≥ 80%); `uv run lint-imports` 3 contratos KEPT SIN CAMBIOS; `test_otel_purity` verde; ADR-035 + ADR-036 escritos; CHANGELOG `[0.8.0]` |

---

> **STACK:** Python/FastAPI (backend) + Helm (K8s) + OpenTelemetry SDK. Test runner: `uv run pytest` (`TESTCONTAINERS_RYUK_DISABLED=true` en Windows). Gate de cobertura por módulo: `-o addopts="" --cov=<módulo> --cov-branch --cov-fail-under=80` (el `-o addopts=""` neutraliza el `--cov=mobeats_kb` global). Fixture clave: `InMemorySpanExporter` + `TracerProvider` de test con `SimpleSpanProcessor` (síncrono).
>
> **FRONTERA ARQUITECTÓNICA (design §0, AD-B7-1/AD-B7-3, BLOQUEANTE).** `opentelemetry-api` (`opentelemetry.trace`) es cross-cutting: PUEDE importarse en cualquier capa, incluida `rag/`. `opentelemetry-sdk` y `opentelemetry.exporter` son infraestructura: SOLO en `api/` e `infrastructure/`. Enforcement: `tests/unit/test_otel_purity.py` (AST-walk). **import-linter queda SIN CAMBIOS para OTel** (no puede forbidear subpaquetes externos, verificado empíricamente).
>
> **STRICT TDD.** Cada implementación está precedida por su test RED (falla porque el código no existe) y seguida por GREEN (implementación que lo hace pasar). Los tests de nodos y adapters existentes NO se tocan (los spans son no-op sin `TracerProvider`).
>
> **CONTRATO BACKEND CONGELADO.** `/query`, `/validate`, `/sources` NO cambian. B7 es puramente aditivo: instrumentación + un slot Helm + un flag de bootstrap. Ningún schema, path ni método HTTP cambia.
>
> **RUTAS CORRECTAS.** `apps/backend/src/mobeats_kb/...` para el código Python. `charts/mobeats-kb/...` para el chart. NUNCA `apps/backend/mobeats_kb/` ni `apps/backend/chart/`.

---

## Fase 0 (F0) — SigNoz en Helm + OTel Collector + doble toggle — `signoz-helm-deploy`

> Entregable: Helm chart con SigNoz subchart + OTel Collector standalone + ConfigMap `mobeats-kb-otel-config` + `envFrom`/`OTEL_SERVICE_NAME` en los 3 deployments + doble toggle en los 4 perfiles de values. Sin tráfico de app aún.

- [x] **0.1** Verificar la versión real del subchart SigNoz: `helm repo add signoz https://charts.signoz.io && helm repo update && helm search repo signoz/signoz --versions`. Anotar la versión estable vigente (las versiones reales en 2026 rondan `~0.67`/`~0.126` — el placeholder `~0.50.x` casi seguro NO resuelve). Usar esa versión en la tarea 0.2.
  _impl: design §5.1, spec `signoz-helm-deploy` requirement `imagenes-siempre-pineadas-never-latest` (W7)_
  _verif: versión real anotada y disponible para las tareas siguientes; `helm search repo signoz/signoz` exit 0_

- [x] **0.2** Agregar la dependencia SigNoz a `charts/mobeats-kb/Chart.yaml` siguiendo el patrón exacto de los 4 subcharts existentes (`cloudnative-pg`, `opensearch`, `valkey`, `minio`): campo `condition: signoz.enabled`, `repository: https://charts.signoz.io`, versión pineada real (verificada en 0.1).
  _impl: design §5.1, spec `signoz-helm-deploy` requirement `signoz-subchart-en-chart-yaml-con-version-pineada`_
  _verif: `helm dependency list charts/mobeats-kb/` muestra `signoz` con versión pineada; `grep -i "version.*latest" charts/mobeats-kb/Chart.yaml` devuelve vacío_

- [x] **0.3** Agregar las claves nuevas a `charts/mobeats-kb/values.yaml` con defaults fail-safe (todo OFF): bloques `observability` (`enabled: false`, `otlpEndpoint`), `otelCollector` (`enabled: false`, `image.repository`, `image.tag` pineado —confirmado en 0.1—, `image.pullPolicy: IfNotPresent`, `resources.requests/limits`), `signoz` (`enabled: false`). `:latest` PROHIBIDO en `image.tag`.
  _impl: design §5.5, spec `signoz-helm-deploy` requirement `values-yaml-claves-nuevas-con-defaults-fail-safe`_
  _verif: `helm lint charts/mobeats-kb/` (sin `-f`) exit 0; `grep "tag:" charts/mobeats-kb/values.yaml` no muestra `latest`_

- [x] **0.4** Crear `charts/mobeats-kb/templates/otel-collector.yaml`: `Deployment` + `Service` del OTel Collector standalone, todo envuelto en `{{- if .Values.otelCollector.enabled }}`. Nombre `mobeats-kb-otel-collector` (ADR-014). Imagen desde `otelCollector.image.*`. `Service` expone puerto OTLP gRPC `4317` (`name: otlp-grpc`). Namespace `{{ .Values.global.namespace | default "mobeats-kb-local" }}`. Incluir el `ConfigMap` de configuración del collector (`config.yaml`) con receiver OTLP gRPC habilitado y exporter hacia SigNoz in-cluster.
  _impl: design §5.2, spec `signoz-helm-deploy` requirement `otel-collector-deployment-gated-por-toggle`_
  _verif: `helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "mobeats-kb-otel-collector"` tiene salida; la imagen no contiene `:latest`_

- [x] **0.5** Agregar bloque nuevo `mobeats-kb-otel-config` al final de `charts/mobeats-kb/templates/configmaps.yaml` (patrón idéntico a `mobeats-kb-ollama-config`). Tres claves: `OTEL_ENABLED`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_RESOURCE_ATTRIBUTES`. `OTEL_SERVICE_NAME` NO va en este ConfigMap (difiere por workload, AD-B7-7). ConfigMap NO gateado por toggle (siempre presente; `OTEL_ENABLED` controla el short-circuit del backend).
  _impl: design §5.3, spec `signoz-helm-deploy` requirement `configmap-mobeats-kb-otel-config`_
  _verif: `helm template mobeats-kb charts/mobeats-kb/ | grep "mobeats-kb-otel-config"` retorna una coincidencia; el output no contiene `OTEL_SERVICE_NAME` dentro del bloque de ese ConfigMap_

- [x] **0.6** Modificar `charts/mobeats-kb/templates/api-deployment.yaml`: agregar `configMapRef: mobeats-kb-otel-config` al bloque `envFrom` existente + inyectar `env:` inline `OTEL_SERVICE_NAME: "mobeats-kb-api"`. Modificar `charts/mobeats-kb/templates/worker-deployment.yaml`: ídem con `OTEL_SERVICE_NAME: "mobeats-kb-worker"`. Modificar `charts/mobeats-kb/templates/rag-deployment.yaml`: agregar `envFrom` completo (hoy no tiene ninguno) montando `mobeats-kb-ollama-config` + `mobeats-kb-otel-config` + `OTEL_SERVICE_NAME: "mobeats-kb-rag"` inline (cosmético — el entrypoint del pod rag es un stub no funcional, W5).
  _impl: design §5.4, spec `signoz-helm-deploy` requirement `envfrom-y-otel-service-name-en-tres-deployments`_
  _verif: `helm template ... | grep -A30 "mobeats-kb-api"` muestra `mobeats-kb-otel-config` en `envFrom` y `OTEL_SERVICE_NAME: mobeats-kb-api` en `env`; ídem para worker y rag_

- [x] **0.7** Actualizar los 3 perfiles de values con el doble toggle correcto (AD-B7-6): **`values-local.yaml`** (full, ≥16 GB): `observability.enabled: true`, `otelCollector.enabled: true`, `signoz.enabled: true`, config SigNoz con ClickHouse en single-shard + límites agresivos para dev local. **`values-local-minimal.yaml`**: mantener el stub `signoz.enabled: false` existente (línea ~208) + agregar `observability.*` y `otelCollector.enabled: true` (collector liviano ~256 Mi aditivo sobre los ~2 Gi de data-services). **`values-aws.yaml`**: `observability.enabled: true`, `otelCollector.enabled: true`, `signoz.enabled: false` (SigNoz Cloud/CloudWatch en B8).
  _impl: design §5.5, spec `signoz-helm-deploy` requirement `doble-toggle-por-perfil-correcto`_
  _verif: cada perfil tiene `signoz.enabled` explícito; `helm lint -f values-local-minimal.yaml` exit 0; ningún perfil omite la clave_

- [x] **0.8** **[GATE F0]** Ejecutar la batería completa de gates de Helm:
  ```
  helm lint charts/mobeats-kb/
  helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml
  helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml
  helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-aws.yaml
  helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml
  helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml
  ```
  Asserción del perfil full: output contiene recursos SigNoz (`app.kubernetes.io/name: signoz`) Y `mobeats-kb-otel-collector`. Asserción del perfil minimal: output contiene `mobeats-kb-otel-collector` Y NO contiene `clickhouse` (case-insensitive) en metadata. Asserción de defaults (sin `-f`): output NO contiene `mobeats-kb-otel-collector`. `helm template ... | grep ":latest"` devuelve vacío (sin tags latest en ninguna imagen). SigNoz UI alcanzable (port-forward, verificación manual). OTel Collector receiver OTLP activo en el log del collector.
  _impl: design §6.4, spec `signoz-helm-deploy` requirements `doble-toggle-por-perfil-correcto`, `imagenes-siempre-pineadas-never-latest`, `values-yaml-claves-nuevas-con-defaults-fail-safe`_
  _verif: todos los `helm lint` exit 0; aserciones de presencia/ausencia de recursos por perfil verificadas; sin `:latest`_
  _(depende de 0.1–0.7)_

---

## Fase 1 (F1) — Bootstrap OTel + auto-instrumentación — `otel-bootstrap` + `auto-instrumentation`

> Entregable: `api/telemetry.py` (`configure_otel`) + campos Settings + invocación en `main.py` y `_worker_startup` + instrumentors SQLAlchemy/Redis/httpx/OpenSearch + span manual del job arq + deps nuevas en `pyproject.toml`. Gate: `POST /query` genera traza con span HTTP root + hijos auto vía `InMemorySpanExporter`.

### 1-A. Settings y dependencias

- [ ] **1.1** **[TEST RED]** Crear `apps/backend/tests/unit/observability/conftest.py` con el fixture compartido `span_exporter` (fixture de sesión/función — `InMemorySpanExporter` + `TracerProvider` con `SimpleSpanProcessor` síncrono + `trace.set_tracer_provider(provider)` + `yield exporter` + `exporter.clear()` en teardown). Crear `apps/backend/tests/unit/observability/test_settings_otel.py` con los 5 tests RED de Settings: `test_settings_loads_otel_enabled_from_env`, `test_settings_otel_endpoint_alias_from_standard_env`, `test_settings_service_name_alias_from_otel_env`, `test_settings_environment_alias_from_app_env`, `test_settings_otel_defaults_are_fail_safe`. TODOS FALLAN (los campos no existen aún).
  _impl: spec `otel-bootstrap` requirement `settings-otel-campos-nuevos` (todos los scenarios)_
  _verif: `uv run pytest tests/unit/observability/test_settings_otel.py -o addopts=""` FALLA (5 errores de ImportError o AttributeError)_
  _(depende de F0)_

- [ ] **1.2** **[GREEN]** Agregar los 4 campos OTel al bloque `Settings` en `apps/backend/src/mobeats_kb/api/settings.py` (ubicar tras la sección OpenSearch): `otel_enabled: bool = False`, `otel_otlp_endpoint` con `Field(default="http://mobeats-kb-otel-collector:4317", validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")`, `otel_service_name` con `Field(default="mobeats-kb-api", validation_alias="OTEL_SERVICE_NAME")`, `environment` con `Field(default="local", validation_alias="APP_ENV")`. Nota W10: cada campo con `validation_alias` se puebla SOLO por ese alias. MUST NOT tocar ningún campo existente.
  _impl: design §2, spec `otel-bootstrap` requirement `settings-otel-campos-nuevos`_
  _verif: `uv run pytest tests/unit/observability/test_settings_otel.py -o addopts=""` VERDE (5 passing)_
  _(depende de 1.1)_

- [ ] **1.3** Agregar las 5 dependencias nuevas a `apps/backend/pyproject.toml` (sección `[project.dependencies]`): `opentelemetry-exporter-otlp-proto-grpc` (exporter gRPC AD-B7-4), `opentelemetry-instrumentation-sqlalchemy`, `opentelemetry-instrumentation-redis`, `opentelemetry-instrumentation-httpx`, `opentelemetry-instrumentation-opensearch-py`. MUST NOT agregar `opentelemetry-instrumentation-asyncpg` (AD-B7-5 — doble conteo, R5). Ejecutar `uv sync` para actualizar el lockfile.
  _impl: design §4.1, spec `auto-instrumentation` requirement `instrumentors-se-instalan-una-unica-vez-tras-el-provider`_
  _verif: `uv sync` exit 0; `python -c "import opentelemetry.exporter.otlp.proto.grpc; import opentelemetry.instrumentation.sqlalchemy; import opentelemetry.instrumentation.redis; import opentelemetry.instrumentation.httpx; import opentelemetry.instrumentation.opensearch"` sin error_
  _(depende de 1.2)_

### 1-B. Bootstrap `configure_otel` — short-circuit e idempotencia

- [ ] **1.4** **[TEST RED]** Crear `apps/backend/tests/unit/observability/test_configure_otel.py` con los tests RED del bootstrap: `test_configure_otel_does_not_register_provider_when_disabled` (test canónico Strict TDD — falla porque `telemetry.py` no existe), `test_configure_otel_skips_fastapi_instrumentor_when_disabled`, `test_configure_otel_skips_all_instrumentors_when_disabled`, `test_configure_otel_registers_provider_with_correct_resource`, `test_configure_otel_uses_service_name_override`, `test_configure_otel_creates_exporter_with_correct_endpoint`, `test_configure_otel_installs_fastapi_instrumentor_with_app`, `test_configure_otel_skips_fastapi_instrumentor_when_app_is_none`, `test_configure_otel_is_idempotent_registers_provider_once`, `test_configure_otel_idempotency_with_module_flag_reset`. TODOS FALLAN.
  _impl: spec `otel-bootstrap` requirements `configure-otel-short-circuit-cuando-disabled`, `configure-otel-construye-provider-y-resource-cuando-enabled`, `configure-otel-es-idempotente`_
  _verif: `uv run pytest tests/unit/observability/test_configure_otel.py -o addopts=""` FALLA (ImportError o ModuleNotFoundError en todos)_
  _(depende de 1.3)_

- [ ] **1.5** **[GREEN]** Crear `apps/backend/src/mobeats_kb/api/telemetry.py` con la función `configure_otel(app=None, *, service_name=None) -> None`. Estructura: (1) short-circuit si `not settings.otel_enabled` (primera línea ejecutable — rollback nivel 1); (2) guard `with _LOCK: if not _CONFIGURED:` para idempotencia; (3) `Resource.create({"service.name": ..., "service.version": __version__, "deployment.environment": ...})`; (4) `TracerProvider(resource=resource)` + `BatchSpanProcessor(OTLPSpanExporter(endpoint=...))` + `trace.set_tracer_provider(provider)`; (5) `_install_auto_instrumentation()`; (6) `FastAPIInstrumentor.instrument_app(app)` si `app is not None`. Variables de módulo: `_CONFIGURED = False` + `_LOCK = threading.Lock()`. `service.version` desde `mobeats_kb.__version__` (W1 — no hardcodear).
  _impl: design §3, §3.1, spec `otel-bootstrap` requirements `configure-otel-short-circuit-cuando-disabled`, `configure-otel-construye-provider-y-resource-cuando-enabled`, `configure-otel-es-idempotente`_
  _verif: `uv run pytest tests/unit/observability/test_configure_otel.py -o addopts=""` VERDE (10 passing)_
  _(depende de 1.4)_

### 1-C. Auto-instrumentación `_install_auto_instrumentation`

- [ ] **1.6** **[TEST RED]** Agregar a `test_configure_otel.py` (o crear `test_auto_instrumentation.py`) los tests RED: `test_install_auto_instrumentation_calls_all_four_instrumentors`, `test_asyncpg_instrumentor_is_never_installed`, `test_instrumentors_not_installed_when_otel_disabled`, `test_instrumentors_not_reinstalled_when_already_configured`. TODOS FALLAN (`_install_auto_instrumentation` aún no tiene implementación real o `telemetry.py` no tiene esa función).
  _impl: spec `auto-instrumentation` requirement `instrumentors-se-instalan-una-unica-vez-tras-el-provider` (todos los scenarios)_
  _verif: `uv run pytest tests/unit/observability/test_auto_instrumentation.py -o addopts=""` FALLA_
  _(depende de 1.5)_

- [ ] **1.7** **[GREEN]** Implementar `_install_auto_instrumentation()` dentro de `telemetry.py` (se llama desde el guard `_CONFIGURED`): `SQLAlchemyInstrumentor().instrument(engine=get_engine().sync_engine)`, `RedisInstrumentor().instrument()`, `HTTPXClientInstrumentor().instrument()`, `OpenSearchInstrumentor().instrument()`. MUST NOT instalar asyncpg. Importar `get_engine` desde `infrastructure/persistence/postgres/session.py` (válido: `api/` puede importar `infrastructure`).
  _impl: design §4.1, spec `auto-instrumentation` requirement `instrumentors-se-instalan-una-unica-vez-tras-el-provider`_
  _verif: `uv run pytest tests/unit/observability/test_auto_instrumentation.py -o addopts=""` VERDE_
  _(depende de 1.6)_

### 1-D. Invocación en `main.py` y `worker_settings.py`

- [ ] **1.8** **[TEST RED]** Agregar tests RED en `tests/unit/observability/test_bootstrap_invocation.py`: `test_main_calls_configure_otel_in_correct_order` (el orden es: `FastAPI(...)` → `add_middleware(CORS)` → `configure_otel(app)` → `register_exception_handlers` → `include_router`), `test_main_imports_configure_otel_from_telemetry` (AST-walk o import inspection), `test_worker_startup_calls_configure_otel_first`, `test_worker_startup_passes_worker_service_name_to_configure_otel`. TODOS FALLAN.
  _impl: spec `otel-bootstrap` requirements `configure-otel-invocado-en-api-main-antes-de-routers`, `configure-otel-invocado-en-worker-startup-antes-de-adapters`_
  _verif: `uv run pytest tests/unit/observability/test_bootstrap_invocation.py -o addopts=""` FALLA_
  _(depende de 1.5)_

- [ ] **1.9** **[GREEN]** Modificar `apps/backend/src/mobeats_kb/api/main.py`: agregar `from mobeats_kb.api.telemetry import configure_otel` y llamar `configure_otel(app)` DESPUÉS de `app.add_middleware(CORSMiddleware, ...)` y ANTES de `register_exception_handlers(app)` y cualquier `include_router(...)` (línea exacta: tras el bloque CORS, antes de `register_exception_handlers`). MUST NOT agregar try/except alrededor de la llamada. Modificar `apps/backend/infrastructure/adapters/queue/worker_settings.py`: en `_worker_startup(ctx)`, agregar como PRIMERA acción un import local `from mobeats_kb.api.telemetry import configure_otel` seguido de `configure_otel(app=None, service_name="mobeats-kb-worker")` ANTES de cualquier construcción de adapters.
  _impl: design §3.2, spec `otel-bootstrap` requirements `configure-otel-invocado-en-api-main-antes-de-routers`, `configure-otel-invocado-en-worker-startup-antes-de-adapters`_
  _verif: `uv run pytest tests/unit/observability/test_bootstrap_invocation.py -o addopts=""` VERDE_
  _(depende de 1.8)_

### 1-E. Span manual del job arq

- [ ] **1.10** **[TEST RED]** Crear `apps/backend/tests/unit/observability/test_arq_job_span.py` con los tests RED: `test_make_job_wrapper_creates_arq_job_span`, `test_arq_span_attributes_job_id_and_try`, `test_arq_span_records_exception_and_reraises`, `test_arq_span_is_noop_without_tracer_provider`. TODOS FALLAN (`_make_job_wrapper` aún no abre ningún span).
  _impl: spec `auto-instrumentation` requirement `span-manual-arq-job-envuelve-cada-job` (todos los scenarios)_
  _verif: `uv run pytest tests/unit/observability/test_arq_job_span.py -o addopts=""` FALLA_
  _(depende de 1.9)_

- [ ] **1.11** **[GREEN]** Modificar `_make_job_wrapper` en `apps/backend/infrastructure/adapters/queue/worker_settings.py`: agregar `_tracer = trace.get_tracer("mobeats_kb.worker")` a nivel módulo (junto a las importaciones del módulo). Dentro del `_wrapper`, envolver `await fn(ctx, **kwargs)` con `with _tracer.start_as_current_span(f"arq.job.{getattr(fn, '__name__', 'unknown')}") as span:`. Setear `span.set_attribute("arq.job_id", ctx.get("job_id", "unknown"))` y `span.set_attribute("arq.job_try", ctx.get("job_try", 0))`. En el `except`, llamar `span.record_exception(exc)` ANTES del re-raise. La dead-letter logic existente DEBE permanecer intacta. El span es no-op sin provider (R3).
  _impl: design §4.1, spec `auto-instrumentation` requirement `span-manual-arq-job-envuelve-cada-job`_
  _verif: `uv run pytest tests/unit/observability/test_arq_job_span.py -o addopts=""` VERDE_
  _(depende de 1.10)_

### 1-F. Service name por workload y reconciliación `service.version`

- [ ] **1.12** **[TEST RED]** Agregar tests RED de `service.name` diferenciado: `test_resource_has_service_name_api`, `test_resource_has_service_name_worker_with_override`. FALLAN si `telemetry.py` no construye el Resource con el override correcto.
  _impl: spec `auto-instrumentation` requirement `service-name-diferenciado-por-workload` (scenarios 1 y 2)_
  _verif: `uv run pytest tests/unit/observability/test_service_name.py -o addopts=""` FALLA_
  _(depende de 1.5)_

- [ ] **1.13** **[GREEN]** Verificar que `configure_otel` usa `service_name or settings.otel_service_name` en el `Resource`. Reconciliar la única fuente de verdad de `service.version` (W1): actualizar `apps/backend/src/mobeats_kb/__init__.py` con `__version__ = "0.8.0"` (la versión canónica del CHANGELOG target). Modificar `apps/backend/src/mobeats_kb/api/main.py` para consumir `from mobeats_kb import __version__` en lugar del hardcode `"0.3.1"` de la línea 66. `telemetry.py` ya importa `from mobeats_kb import __version__` (§3.1 del design). Una sola fuente de verdad.
  _impl: design §3.1 (nota service.version), §7 (decisión menor W1), spec `auto-instrumentation` requirement `service-name-diferenciado-por-workload`_
  _verif: `uv run pytest tests/unit/observability/test_service_name.py -o addopts=""` VERDE; `python -c "from mobeats_kb import __version__; assert __version__ == '0.8.0'"` exit 0_
  _(depende de 1.12)_

### 1-G. Test de integración E2E auto-instrumentación + gate F1

- [ ] **1.14** **[TEST RED]** Crear `apps/backend/tests/integration/observability/test_e2e_auto_instrumentation.py` con los tests de integración RED (requieren testcontainers): `test_e2e_post_query_generates_http_root_with_auto_instrumented_children`, `test_all_spans_traceable_to_http_root`, `test_sqlalchemy_span_appears_as_child_under_http_root`, `test_sqlalchemy_span_has_db_system_attribute`, `test_redis_span_appears_as_child_for_blacklist_check`, `test_httpx_span_appears_for_ollama_embeddings_call` (Ollama mockeado), `test_opensearch_span_appears_for_lexical_search`, `test_arq_job_executes_with_redis_child_span_under_arq_job_span` (**WORKER PATH** — invoca un job vía el wrapper de `_make_job_wrapper` con Redis de testcontainer + provider seteado, y asserta que el span Redis anida bajo `arq.job.<nombre>`; NO usa `POST /query`). Usar fixture que monkeypatchea `OTLPSpanExporter` con `InMemorySpanExporter` y setea `OTEL_ENABLED=true`. TODOS FALLAN (la app aún no tiene provider levantado en tests de integración).
  _impl: spec `auto-instrumentation` requirements `traza-e2e-muestra-span-http-root-con-hijos-auto`, `sqlalchemy-instrumentor-cubre-todas-las-queries-del-sessionmaker`, `redis-instrumentor-cubre-blacklist-y-pool-arq`, `httpx-instrumentor-cubre-embeddings-ollama`, `opensearch-instrumentor-cubre-async-open-search`_
  _verif: `uv run pytest tests/integration/observability/ -o addopts="" -m integration` FALLA_
  _(depende de 1.11)_

- [ ] **1.15** **[GREEN]** Hacer pasar los tests de integración: ajustar el fixture de la app de tests para que llame `configure_otel(app, ...)` con `InMemorySpanExporter` inyectado (monkeypatch de `OTLPSpanExporter` antes de inicializar el provider). Verificar que los 4 instrumentors están activos en el proceso de test. Asegurar que los spans auto aparecen en `exporter.get_finished_spans()` con el `parent_id` correcto. Para el caso worker-path: ejecutar un job a través del wrapper de `_make_job_wrapper` (con provider seteado + Redis de testcontainer) y verificar que el span Redis anida bajo `arq.job.<nombre>` — cubre el escenario `test_arq_job_has_redis_child_spans` de la spec `auto-instrumentation` (worker-side nesting, distinto del api-path de `POST /query`).
  _impl: design §6.3, spec `auto-instrumentation` requirement `traza-e2e-muestra-span-http-root-con-hijos-auto`_
  _verif: `uv run pytest tests/integration/observability/ -o addopts="" -m integration` VERDE_
  _(depende de 1.14)_

- [ ] **1.16** **[GATE F1]** Ejecutar la batería completa del gate F1:
  ```
  uv run pytest tests/unit/observability/ -o addopts="" --cov=mobeats_kb.api.telemetry --cov-branch --cov-fail-under=80
  uv run pytest tests/integration/observability/ -o addopts="" -m integration
  uv run lint-imports
  ```
  Confirmar: cobertura `mobeats_kb.api.telemetry` ≥ 80%; tests de idempotencia + short-circuit verdes; tests de integración (traza E2E con span HTTP root + hijos auto) verdes; `lint-imports` 3 contratos KEPT (ningún cambio para OTel). El gateway de la app responde con tráfico real y genera la traza en SigNoz (port-forward + verificación visual, si SigNoz está levantado del F0).
  _impl: design §6.1, §6.2, §6.3, §7 (gate F1)_
  _verif: todos los comandos exit 0; cobertura ≥ 80%; lint-imports KEPT_
  _(depende de 1.15)_

---

## Fase 2 (F2) — Spans custom LLM + RAG — `custom-spans-llm-rag`

> Entregable: span LLM en `ClaudeAdapter` + spans inline `rag.<nodo>` en los 5 nodos + span raíz `rag.pipeline` en `query.py`/`validate.py` + `tests/unit/test_otel_purity.py`. Gate: traza E2E con jerarquía completa + `test_otel_purity` verde + `lint-imports` KEPT.

### 2-A. Test de pureza OTel (crear ANTES de instrumentar los nodos)

- [ ] **2.1** **[TEST RED — adversarial first]** Crear `apps/backend/tests/unit/test_otel_purity.py` con la función de AST-walk sobre los módulos de `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain`. Tests: `test_rag_layers_do_not_import_otel_sdk` (asserta que ningún módulo en esas capas importa `opentelemetry.sdk` ni `opentelemetry.exporter`; PERMITE `opentelemetry.trace`/`opentelemetry.context`), `test_rag_layers_otel_trace_is_allowed` (un nodo con `from opentelemetry import trace` → test PASA), `test_purity_fails_if_rag_imports_otel_sdk` (test adversarial: plantar `import opentelemetry.sdk.trace` en un fixture temporal → el AST-walk lo detecta). El test `test_rag_layers_do_not_import_otel_sdk` PASA incluso antes de instrumentar (los nodos aún no importan OTel); el test adversarial documenta la red de seguridad (R2).
  _impl: design §0.2, §6.5, spec `otel-bootstrap` requirement `test-pureza-otel-prohibe-sdk-en-capas-puras`, spec `custom-spans-llm-rag` requirement `pureza-hexagonal-test-otel-purity-custom`_
  _verif: `uv run pytest tests/unit/test_otel_purity.py -o addopts=""` VERDE (el estado inicial es puro porque los nodos aún no importan nada OTel; el test adversarial confirma que la red de seguridad funciona)_
  _(depende de F1)_

### 2-B. Span LLM en `ClaudeAdapter`

- [ ] **2.2** **[TEST RED]** Crear `apps/backend/tests/unit/observability/test_llm_span.py` con los tests RED: `test_generate_emits_llm_span_with_tokens_and_model` (mock `AsyncAnthropic` con `resp.usage = {input_tokens: 150, output_tokens: 42, cache_read_input_tokens: 30}`, assertar span `llm.generate` con todos los atributos), `test_generate_emits_latency_even_on_error` (mock que lanza `RateLimitError`, assertar span cerrado con `llm.latency_ms`), `test_generate_skips_cache_tokens_when_absent` (`resp.usage` sin `cache_read_input_tokens`, assertar ausencia del atributo), `test_generate_tool_emits_llm_span_with_tokens`, `test_generate_works_without_tracer_provider` (sin fixture, assertar que no lanza). Usar fixture `span_exporter`. TODOS FALLAN (el adapter aún no abre span).
  _impl: spec `custom-spans-llm-rag` requirement `span-llm-en-claude-adapter-captura-tokens-model-latency` (todos los scenarios). Usar model `claude-sonnet-4-6` en los mocks (W11)_
  _verif: `uv run pytest tests/unit/observability/test_llm_span.py -o addopts=""` FALLA_
  _(depende de 2.1)_

- [ ] **2.3** **[GREEN]** Modificar `apps/backend/src/mobeats_kb/infrastructure/adapters/llm/claude_adapter.py`: agregar `_tracer = trace.get_tracer("mobeats_kb.llm.claude")` a nivel módulo + `import time`. En `generate()`: envolver el bloque `try/except` existente con `with _tracer.start_as_current_span("llm.generate") as span:`. Setear `span.set_attribute("llm.model", self._model)` y `t0 = time.perf_counter()` al inicio del `with`. En el path de éxito (tras el `await`): setear `llm.input_tokens`, `llm.output_tokens`, y `llm.cache_read_input_tokens` con `getattr` defensivo. En el `finally` (NUEVO): setear `span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)`. En cada `except` que re-lanza: `span.record_exception(exc)`. MUST NOT cambiar la firma de `LLMPort` ni el valor de retorno. Ídem para `generate_tool()`. Para `stream()`: solo `llm.model` y `llm.latency_ms` (sin tokens — diferido, W3).
  _impl: design §4.2 (incluyendo W2 y W3), spec `custom-spans-llm-rag` requirement `span-llm-en-claude-adapter-captura-tokens-model-latency`_
  _verif: `uv run pytest tests/unit/observability/test_llm_span.py -o addopts=""` VERDE_
  _(depende de 2.2)_

### 2-C. Spans inline por nodo RAG

- [ ] **2.4** **[TEST RED]** Crear `apps/backend/tests/unit/observability/test_rag_node_spans.py` con los tests RED de todos los nodos: `test_query_analyzer_emits_rag_query_analyzer_span_with_intent`, `test_query_analyzer_works_without_tracer_provider`, `test_retriever_emits_rag_retriever_span_with_hit_counts` (test RED canónico del spec), `test_retriever_works_without_tracer_provider`, `test_reranker_emits_rag_reranker_span_with_rrf_and_confidence`, `test_reranker_works_without_tracer_provider`, `test_generator_emits_rag_generator_span`, `test_generator_works_without_tracer_provider`, `test_validator_emits_rag_validator_span_valid_no_issues`, `test_validator_emits_rag_validator_span_invalid_with_issues`, `test_validator_skips_is_valid_when_none`, `test_validator_works_without_tracer_provider`. TODOS FALLAN (los nodos aún no abren span).
  _impl: spec `custom-spans-llm-rag` requirements `span-rag-query-analyzer-emite-atributos-de-intent`, `span-rag-retriever-emite-hit-counts-y-embed-model`, `span-rag-reranker-emite-rrf-k-y-fused-count`, `span-rag-generator-anida-span-llm`, `span-rag-validator-emite-is-valid-e-issues-count`_
  _verif: `uv run pytest tests/unit/observability/test_rag_node_spans.py -o addopts=""` FALLA_
  _(depende de 2.1)_

- [ ] **2.5** **[GREEN]** Instrumentar `apps/backend/src/mobeats_kb/rag/nodes/query_analyzer.py`: agregar `from opentelemetry import trace` + `_tracer = trace.get_tracer(__name__)` a nivel módulo. Dentro del cuerpo de la función del nodo, abrir `with _tracer.start_as_current_span("rag.query_analyzer") as span:` y setear `rag.node = "query_analyzer"`, `rag.intent` desde el delta. MUST NOT modificar firma ni retorno.
  _impl: design §4.3, spec `custom-spans-llm-rag` requirement `span-rag-query-analyzer-emite-atributos-de-intent`_
  _verif: `uv run pytest tests/unit/observability/test_rag_node_spans.py::test_query_analyzer_emits_rag_query_analyzer_span_with_intent -o addopts=""` VERDE_
  _(depende de 2.4)_

- [ ] **2.6** **[GREEN]** Instrumentar `apps/backend/src/mobeats_kb/rag/nodes/retriever.py`: `_tracer = trace.get_tracer(__name__)`. Dentro del cuerpo del nodo, abrir `with _tracer.start_as_current_span("rag.retriever") as span:`. Setear `rag.node`, `rag.semantic_hits_count` (`len(semantic_hits)`), `rag.lexical_hits_count` (`len(lexical_hits)`), `rag.embed_model` (`getattr(embedding, "_model", "bge-m3")`). El span se abre DENTRO del nodo: los spans auto (SQLAlchemy, OpenSearch, httpx) que ocurran en el `asyncio.gather` anidan correctamente bajo él.
  _impl: design §4.3 (tabla de atributos por nodo), spec `custom-spans-llm-rag` requirement `span-rag-retriever-emite-hit-counts-y-embed-model`_
  _verif: `uv run pytest tests/unit/observability/test_rag_node_spans.py::test_retriever_emits_rag_retriever_span_with_hit_counts -o addopts=""` VERDE_
  _(depende de 2.4)_

- [ ] **2.7** **[GREEN]** Instrumentar `apps/backend/src/mobeats_kb/rag/nodes/reranker.py`: `_tracer = trace.get_tracer(__name__)`. Dentro del cuerpo del nodo, abrir `with _tracer.start_as_current_span("rag.reranker") as span:`. Setear `rag.node`, `rag.rrf_k` (constante `_K = 60`), `rag.fused_unique_count` (`len(reranked_chunks)`), `rag.confidence`. **CRITICAL W9 (early-return)**: los atributos `rag.fused_unique_count = 0` y `rag.confidence = 0.0` DEBEN setearse DENTRO del `with` ANTES del `return` temprano (el path sin resultados TAMBIÉN debe emitir atributos).
  _impl: design §4.3 (W9 early-return), spec `custom-spans-llm-rag` requirement `span-rag-reranker-emite-rrf-k-y-fused-count`_
  _verif: `uv run pytest tests/unit/observability/test_rag_node_spans.py::test_reranker_emits_rag_reranker_span_with_rrf_and_confidence -o addopts=""` VERDE_
  _(depende de 2.4)_

- [ ] **2.8** **[GREEN]** Instrumentar `apps/backend/src/mobeats_kb/rag/nodes/generator.py`: `_tracer = trace.get_tracer(__name__)`. Dentro del nodo, abrir `with _tracer.start_as_current_span("rag.generator") as span:`. Setear `rag.node = "generator"`. El span LLM de `ClaudeAdapter` anidará automáticamente bajo este span por propagación de contexto OTel (la llamada `await llm.generate(...)` ocurre dentro del `with`).
  _impl: design §4.3, spec `custom-spans-llm-rag` requirement `span-rag-generator-anida-span-llm`_
  _verif: `uv run pytest tests/unit/observability/test_rag_node_spans.py::test_generator_emits_rag_generator_span -o addopts=""` VERDE_
  _(depende de 2.4)_

- [ ] **2.9** **[GREEN]** Instrumentar `apps/backend/src/mobeats_kb/rag/nodes/validator.py`: `_tracer = trace.get_tracer(__name__)`. Dentro del nodo, abrir `with _tracer.start_as_current_span("rag.validator") as span:`. Setear `rag.node = "validator"`. Setear `rag.is_valid` SOLO si el valor no es `None` (`set_attribute(key, None)` es inválido en OTel). Setear `rag.issues_count` (`len(issues)`). **CRITICAL W9 (early-return)**: los atributos deben setearse DENTRO del `with` ANTES de cualquier `return` temprano.
  _impl: design §4.3 (W9 early-return), spec `custom-spans-llm-rag` requirement `span-rag-validator-emite-is-valid-e-issues-count`_
  _verif: `uv run pytest tests/unit/observability/test_rag_node_spans.py -o addopts=""` VERDE (todos los tests de validator)_
  _(depende de 2.4)_

- [ ] **2.10** Verificar que el test de pureza sigue VERDE tras instrumentar los 5 nodos (todos importan solo `opentelemetry.trace`, no `opentelemetry.sdk` ni `opentelemetry.exporter`):
  ```
  uv run pytest tests/unit/test_otel_purity.py -o addopts=""
  ```
  Si algún nodo cometió el error de importar el SDK, el test de pureza lo detecta (R2).
  _impl: design §0.2, AD-B7-3_
  _verif: `uv run pytest tests/unit/test_otel_purity.py -o addopts=""` VERDE_
  _(depende de 2.5–2.9)_

### 2-D. Span raíz `rag.pipeline` en los routers

- [ ] **2.11** **[TEST RED]** Crear `apps/backend/tests/unit/observability/test_pipeline_span.py` con los tests RED: `test_query_router_emits_rag_pipeline_span_with_project_and_org` (`body.project_id='proj-abc'`, `claims.org_id='org-xyz'`, assertar span `rag.pipeline` con `project.id`, `org.id`, `rag.chunks_retrieved`, `rag.retrieval_latency_ms`), `test_query_router_does_not_emit_faithfulness_score` (`rag.faithfulness_score` NO en `span.attributes` — diferido, R6), `test_validate_router_emits_rag_pipeline_span`, `test_query_router_works_without_tracer_provider`. TODOS FALLAN.
  _impl: spec `custom-spans-llm-rag` requirement `span-raiz-rag-pipeline-en-query-router` (todos los scenarios)_
  _verif: `uv run pytest tests/unit/observability/test_pipeline_span.py -o addopts=""` FALLA_
  _(depende de 2.1)_

- [ ] **2.12** **[GREEN]** Modificar `apps/backend/src/mobeats_kb/api/routers/query.py`: agregar `from opentelemetry import trace` + `import time` + `_tracer = trace.get_tracer("mobeats_kb.rag.pipeline")` a nivel módulo. En `query_knowledge_base`, abrir `with _tracer.start_as_current_span("rag.pipeline") as span:` envolviendo el bloque completo que incluye `await uc.execute(...)`. Setear `project.id` (de `body.project_id`), `org.id` (de `claims.org_id` — NUNCA del body), `rag.retrieval_latency_ms` (con `time.perf_counter()` alrededor de `uc.execute`), `rag.chunks_retrieved` (`len(result.get("sources", []))` DESPUÉS del `execute`). `rag.faithfulness_score` NO se setea (RAGAS offline-only, R6 — documentado en ADR-036). MUST NOT cambiar el contrato del endpoint.
  _impl: design §4.4, spec `custom-spans-llm-rag` requirement `span-raiz-rag-pipeline-en-query-router`_
  _verif: `uv run pytest tests/unit/observability/test_pipeline_span.py::test_query_router_emits_rag_pipeline_span_with_project_and_org -o addopts=""` VERDE_
  _(depende de 2.11)_

- [ ] **2.13** **[GREEN]** Modificar `apps/backend/src/mobeats_kb/api/routers/validate.py`: aplicar el mismo patrón que `query.py` para el span `rag.pipeline`. `rag.chunks_retrieved` usa `len(state.reranked_chunks)` o el valor disponible en el result; `rag.faithfulness_score` NO se setea.
  _impl: design §4.4, spec `custom-spans-llm-rag` requirement `span-raiz-rag-pipeline-en-query-router` (scenario validate)_
  _verif: `uv run pytest tests/unit/observability/test_pipeline_span.py::test_validate_router_emits_rag_pipeline_span -o addopts=""` VERDE_
  _(depende de 2.12)_

### 2-E. Ruteo condicional generator vs validator

- [ ] **2.14** **[TEST RED]** Agregar a `test_rag_node_spans.py` (o crear `test_conditional_routing_spans.py`) los tests de exclusividad: `test_query_intent_produces_generator_span_not_validator` (intent=`"query"`, assertar presencia de `rag.generator` Y AUSENCIA de `rag.validator`), `test_validate_intent_produces_validator_span_not_generator` (intent=`"validate"`, assertar presencia de `rag.validator` Y AUSENCIA de `rag.generator`). Usar el pipeline completo con mocks (W6: intent en `{"query", "validate"}`). FALLAN.
  _impl: design §6.1 (W6), spec `custom-spans-llm-rag` requirement `ruteo-condicional-generator-vs-validator-exclusivo`_
  _verif: `uv run pytest tests/unit/observability/test_conditional_routing_spans.py -o addopts=""` FALLA_
  _(depende de 2.5–2.9)_

- [ ] **2.15** **[GREEN]** Los nodos ya están instrumentados (2.5–2.9) y el grafo ya implementa `route_after_rerank`. El test debería pasar con los cambios anteriores. Si no pasa, ajustar los fixtures del test (asegurarse de que el `RAGState` tiene `intent` correcto y que el grafo realmente excluye el nodo contrario).
  _impl: design §6.1 (W6), spec `custom-spans-llm-rag` requirement `ruteo-condicional-generator-vs-validator-exclusivo`_
  _verif: `uv run pytest tests/unit/observability/test_conditional_routing_spans.py -o addopts=""` VERDE_
  _(depende de 2.14)_

- [ ] **2.16** **[GATE F2]** Ejecutar la batería completa del gate F2:
  ```
  uv run pytest tests/unit/observability/ -o addopts="" --cov=mobeats_kb.rag.nodes --cov=mobeats_kb.infrastructure.adapters.llm --cov=mobeats_kb.api.routers --cov-branch --cov-fail-under=80
  uv run pytest tests/unit/test_otel_purity.py -o addopts=""
  uv run lint-imports
  ```
  Aserciones: cobertura de los puntos de span ≥ 80%; `test_otel_purity` VERDE (ningún módulo de `rag/application/ports/domain` importa `opentelemetry.sdk` ni `opentelemetry.exporter`); `lint-imports` 3 contratos KEPT SIN CAMBIOS (no se agregó `opentelemetry.sdk` ni `opentelemetry.exporter` a ningún `forbidden_modules`). Verificación de la traza E2E en SigNoz (visual, si el stack está levantado): `rag.pipeline` → spans por nodo (`query_analyzer`, `retriever`, `reranker`, `generator`) → spans auto de DB/httpx/OpenSearch BAJO el nodo que los origina → span LLM con `model`/`input_tokens`/`output_tokens`/`latency`.
  _impl: design §6.5, §7 (gate F2)_
  _verif: todos los comandos exit 0; cobertura ≥ 80%; lint-imports KEPT; test_otel_purity verde_
  _(depende de 2.1–2.15)_

---

## Fase 3 (F3) — Gate E2E + ADRs + CHANGELOG — cierre

> Entregable: verificación del entregable E2E del roadmap B7 + reconciliación final + ADR-035 + ADR-036 + CHANGELOG `[0.8.0]`. Gate DONE del bloque.

### 3-A. ADR-035 — Deploy SigNoz/OTel Collector local

- [ ] **3.1** Escribir `docs/adr/ADR-035-signoz-otel-collector-local-deploy.md` siguiendo el formato ADR-014/naming §5. Cubrir: contexto (footprint ClickHouse, doble toggle, gRPC vs HTTP AD-B7-4), decisión (AD-B7-6: otelCollector liviano en minimal + SigNoz completo solo full), consecuencias (ClickHouse ~2-4 Gi, collector ~256 Mi aditivo sobre 2 Gi de data-services, R1), versión del subchart pineada (la verificada en F0/0.1), tag del collector pineado, plan de rollback (toggles desactivables, no destructivo).
  _impl: design §1 (AD-B7-4, AD-B7-6), proposal §F0, §Plan de rollback_
  _verif: el archivo existe en `docs/adr/`; formato ADR completo (contexto/decisión/consecuencias); sin placeholders sin resolver_

### 3-B. ADR-036 — Frontera OTel + pureza hexagonal

- [ ] **3.2** Escribir `docs/adr/ADR-036-otel-instrumentation-rag-purity.md`. Cubrir: frontera OTel-api vs OTel-sdk (AD-B7-1/AD-B7-3), por qué `opentelemetry-api` es cross-cutting (no-op sin provider, diseño explícito OTel), por qué import-linter NO puede forbidear subpaquetes externos (verificación empírica: `"Invalid forbidden module opentelemetry.exporter: subpackages of external packages are not valid"`), la solución: `tests/unit/test_otel_purity.py` (AST-walk), tres puntos de anclaje (AD-B7-2), `astream_events` rechazado (rompe anidación), `rag.faithfulness_score` null en runtime (R6, RAGAS offline-only — diferido a trabajo futuro). Mencionar que import-linter queda SIN CAMBIOS.
  _impl: design §0, §0.2, proposal AD-B7-1..AD-B7-3, R6_
  _verif: el archivo existe en `docs/adr/`; menciona explícitamente el error empírico de import-linter + la solución AST-walk; cubre `rag.faithfulness_score` diferido_

### 3-C. CHANGELOG y verificación final

- [ ] **3.3** Actualizar `CHANGELOG.md`: agregar entry `[0.8.0]` con sección de cambios B7.1-B7.3 (SigNoz subchart + OTel Collector + bootstrap `configure_otel` + auto-instrumentación HTTP/DB/Redis/httpx/OpenSearch + spans custom LLM+RAG + test de pureza). Agregar sección "Known limitations": `rag.faithfulness_score` null en runtime (RAGAS offline-only, diferido); B7.4 (OTel frontend) y B7.5 (dashboards+alertas) diferidos; CloudWatch/PagerDuty diferidos a B8; tokens de `stream()` diferidos.
  _impl: proposal §F3 (Gate F3), §Diferido_
  _verif: `CHANGELOG.md` tiene entry `[0.8.0]` con sección "Known limitations"; las limitaciones diferidas están documentadas_

- [ ] **3.4** **[GATE F3 — DONE]** Ejecutar la batería completa del gate DONE:
  ```
  uv run pytest tests/unit/observability/ tests/unit/test_otel_purity.py -o addopts="" --cov=mobeats_kb.api.telemetry --cov=mobeats_kb.rag.nodes --cov=mobeats_kb.infrastructure.adapters.llm --cov=mobeats_kb.api.routers --cov-branch --cov-fail-under=80
  uv run pytest tests/integration/observability/ -o addopts="" -m integration
  uv run lint-imports
  helm lint charts/mobeats-kb/
  helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml
  helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml
  helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep ":latest"
  ```
  Verificar en SigNoz (query real, port-forward): una `/query` genera traza distribuida completa visible en SigNoz — `HTTP POST /query` (root) → `rag.pipeline` → `rag.query_analyzer` + `rag.retriever` (con spans DB/httpx/OpenSearch anidados) + `rag.reranker` + `rag.generator` (con `llm.generate` anidado con `model`/`input_tokens`/`output_tokens`/`latency_ms`). Confirmar: ADR-035 + ADR-036 escritos; CHANGELOG `[0.8.0]` presente; `lint-imports` 3 contratos KEPT SIN CAMBIOS; `test_otel_purity` VERDE; `pytest` VERDE (cobertura módulos B7 ≥ 80%); `helm lint` sin errores en todos los perfiles; sin `:latest` en ninguna imagen del template.
  _impl: design §7 (gate F3), proposal §Gate F3 (DONE)_
  _verif: todos los comandos exit 0; entregable E2E verificado en SigNoz; todos los artefactos de cierre presentes_
  _(depende de 3.1–3.3)_

---

## Resumen de dependencias

```
F0 (Helm: SigNoz subchart + collector + ConfigMap + doble toggle)
  └─> F1 (Bootstrap OTel: Settings + configure_otel + auto-instrumentors + arq span)
        └─> F2 (Custom spans: LLM adapter + nodos RAG inline + rag.pipeline + test_otel_purity)
              └─> F3 (Gate E2E + ADR-035 + ADR-036 + CHANGELOG [0.8.0])
```

F1 depende de F0 (los deployments K8s ya tienen `OTEL_EXPORTER_OTLP_ENDPOINT` disponible vía ConfigMap; sin F0 el bootstrap es funcional pero sin destino real).
F2 depende de F1 (los spans custom son no-op sin `TracerProvider`; F1 lo registra).
F3 depende de F2 completo (la traza E2E requiere todos los spans).

## Próximo paso

`/sdd-apply` por fases (Strict TDD RED→GREEN, comenzando por F0). `/sdd-verify` contra cada spec antes de cerrar la fase. El contrato del backend (B3) DEBE seguir VERDE tras cada fase — B7 es puramente aditivo.
